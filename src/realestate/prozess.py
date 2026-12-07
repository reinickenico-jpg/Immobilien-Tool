"""Gesamter Ablauf vom Suchen bis zum Bestand: Phasen, Suchprofil/Schnellcheck, Aufgaben je Phase,
Besichtigungsprotokoll, Finanzierungsangebote-Vergleich und Erinnerungen nach dem Kauf.

Reine Logik ohne Oberfläche; Speicherung über ``storage``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from pydantic import BaseModel, Field

from .finance import FinanceResult, amortization_schedule, annuity_payment
from .models import Property
from .rentcompare import add_months

# ---------------------------------------------------------------------------
# Phasen (Deal-Pipeline)
# ---------------------------------------------------------------------------

# Kaufprozess in der Reihenfolge der Bearbeitung; danach Bestand (Portfolio) und Abgelehnt.
KAUFPROZESS: list[str] = [
    "Neu",
    "Vorauswahl",
    "Besichtigung",
    "Prüfung",
    "Angebot",
    "Finanzierung",
    "Notartermin",
    "Gekauft",
]
PHASEN: list[str] = [*KAUFPROZESS, "Bestand", "Abgelehnt"]

# Phasen bis Version 0.12: gespeicherte Werte bleiben unverändert in der Datenbank und werden beim Lesen
# übersetzt (ältere Versionen können so weiter mit derselben Datenbank arbeiten).
ALTE_PHASEN: dict[str, str] = {
    "Suche/Eingang": "Neu",
    "Vorprüfung": "Vorauswahl",
    "Unterlagen angefragt": "Prüfung",
    "Angebot abgegeben": "Angebot",
    "Verhandlung": "Angebot",
    "Übergabe": "Gekauft",
}


def phase_normalisieren(status: str | None) -> str:
    """Aktueller Phasenname; unbekannte oder leere Werte gelten als „Neu“."""
    if not status:
        return PHASEN[0]
    status = ALTE_PHASEN.get(status, status)
    return status if status in PHASEN else PHASEN[0]


# Aufgaben, die beim Wechsel in eine Phase automatisch angelegt werden: (Titel, fällig in Tagen)
PHASEN_AUFGABEN: dict[str, list[tuple[str, int]]] = {
    "Vorauswahl": [
        ("Schnellcheck gegen Suchprofil prüfen", 1),
        ("IST-Mieten, Mietart und Hausgeldaufteilung im Exposé prüfen", 2),
        ("Live-Abgleich Standort (Einwohner, Umfeld, Mietspiegel) ausführen", 2),
        ("Makleranfrage mit Unterlagenliste senden (Text im Tool erzeugen)", 3),
    ],
    "Besichtigung": [
        ("Besichtigungstermin vereinbaren", 3),
        ("Besichtigungsprotokoll im Tool ausfüllen", 7),
        ("Mängel/Sanierungsbedarf in Kalkulation übernehmen", 8),
    ],
    "Prüfung": [
        ("Fehlende Unterlagen nachfordern (Objektakte → Unterlagen)", 2),
        ("WEG-Protokolle und Wirtschaftsplan auf Sonderumlagen prüfen", 7),
        ("Mietverträge, Energieausweis und Grundbuch prüfen", 7),
        ("Kalkulation mit belegten Werten aktualisieren", 10),
    ],
    "Angebot": [
        ("Schriftliches Kaufpreisangebot mit Vorbehalten senden (Text im Tool)", 1),
        ("Obergrenze aus Analyse einhalten – nicht darüber bieten", 1),
        ("Rückmeldung Makler/Verkäufer nachfassen", 5),
    ],
    "Finanzierung": [
        ("Selbstauskunft, Gehaltsnachweise, Steuerbescheide bereitlegen", 3),
        ("Mindestens 3 Finanzierungsangebote einholen und im Tool vergleichen", 14),
        ("Verbindliche Finanzierungszusage vor Notartermin einholen", 21),
    ],
    "Notartermin": [
        ("Kaufvertragsentwurf anfordern (14-Tage-Frist § 17 BeurkG)", 2),
        ("Kaufvertrag mit Checkliste „Kaufvertrag & Notar“ prüfen", 10),
        ("Finanzierungsbestätigung und Ausweis zum Termin", 14),
    ],
    "Gekauft": [
        ("Grunderwerbsteuer bezahlen (Unbedenklichkeitsbescheinigung)", 30),
        ("Übergabeprotokoll mit Zählerständen und Schlüsseln", 0),
        ("Mieter über Eigentümerwechsel und neue Bankverbindung informieren", 3),
        ("Hausverwaltung informieren, Hausgeld-Lastschrift einrichten", 7),
    ],
    "Bestand": [
        ("Belege für Anlage V sammeln (Kaufvertrag, Notar, Grundbuch, Finanzierung)", 30),
        ("Kaufpreisaufteilung Grund/Gebäude prüfen (BMF-Arbeitshilfe)", 60),
    ],
}


def aufgaben_fuer_phase(phase: str, heute: date | None = None) -> list[tuple[str, str]]:
    """(Titel, Fälligkeitsdatum ISO) für eine Phase."""
    heute = heute or date.today()
    return [(t, (heute + timedelta(days=d)).isoformat()) for t, d in PHASEN_AUFGABEN.get(phase, [])]


# ---------------------------------------------------------------------------
# Suchprofil und Schnellcheck
# ---------------------------------------------------------------------------


class Suchprofil(BaseModel):
    bundeslaender: list[str] = Field(default_factory=list)  # leer = alle
    orte: list[str] = Field(default_factory=list)  # Teilstrings, leer = alle
    max_kaufpreis: float | None = None
    min_bruttorendite: float = 0.09
    max_faktor: float | None = None
    min_wohnungen: int | None = None
    max_wohnungen: int | None = None
    min_baujahr: int | None = None
    min_vermietungsquote: float | None = 0.75
    ausschluss_energieklassen: list[str] = Field(default_factory=lambda: ["H"])
    ausschluss_erbbaurecht: bool = True
    min_cf_nach_steuern: float | None = None  # €/Monat
    min_dscr: float | None = 1.0


@dataclass
class CheckErgebnis:
    kriterium: str
    erfuellt: bool | None  # None = unbekannt
    detail: str


def schnellcheck(prop: Property, fin: FinanceResult, profil: Suchprofil, cf_nach: float | None) -> list[CheckErgebnis]:
    """Prüft ein Angebot gegen das Suchprofil – unbekannte Werte werden als unbekannt markiert, nie als erfüllt."""
    r: list[CheckErgebnis] = []

    def add(name: str, ok: bool | None, detail: str) -> None:
        r.append(CheckErgebnis(name, ok, detail))

    if profil.bundeslaender:
        add(
            "Bundesland",
            None if not prop.bundesland else prop.bundesland in profil.bundeslaender,
            prop.bundesland or "unbekannt",
        )
    if profil.orte:
        o = (prop.ort or "").lower()
        add("Ort", None if not o else any(x.lower() in o for x in profil.orte), prop.ort or "unbekannt")
    if profil.max_kaufpreis is not None:
        kp = prop.kaufpreis
        add(
            "Kaufpreis",
            None if kp is None else kp <= profil.max_kaufpreis,
            f"{kp:,.0f} €".replace(",", ".") if kp else "unbekannt",
        )
    br = fin.bruttorendite
    add(
        "Bruttorendite (IST)",
        None if br is None else br >= profil.min_bruttorendite,
        f"{br * 100:.2f} %".replace(".", ",") if br is not None else "Miete unbekannt",
    )
    if profil.max_faktor is not None:
        f = fin.kaufpreisfaktor
        add("Faktor", None if f is None else f <= profil.max_faktor, f"{f:.1f}".replace(".", ",") if f else "unbekannt")
    n = prop.anzahl_wohnungen
    if profil.min_wohnungen is not None:
        add("Mindestzahl WE", n >= profil.min_wohnungen, f"{n} WE")
    if profil.max_wohnungen is not None:
        add("Höchstzahl WE", n <= profil.max_wohnungen, f"{n} WE")
    if profil.min_baujahr is not None:
        add(
            "Baujahr",
            None if prop.baujahr is None else prop.baujahr >= profil.min_baujahr,
            str(prop.baujahr or "unbekannt"),
        )
    if profil.min_vermietungsquote is not None:
        q = fin.miete.vermietungsquote
        add(
            "Vermietungsquote",
            None if q is None else q >= profil.min_vermietungsquote,
            f"{q:.0%}" if q is not None else "unbekannt",
        )
    if profil.ausschluss_energieklassen:
        ek = (prop.energieklasse or "").upper()
        add("Energieklasse", None if not ek else ek not in profil.ausschluss_energieklassen, ek or "unbekannt")
    if profil.ausschluss_erbbaurecht:
        add(
            "Kein Erbbaurecht",
            None if prop.erbbaurecht is None else not prop.erbbaurecht,
            {True: "Erbbaurecht", False: "Eigentum", None: "unbekannt"}[prop.erbbaurecht],
        )
    if profil.min_dscr is not None:
        d = fin.dscr_vor
        add(
            "DSCR",
            None if d is None else d >= profil.min_dscr,
            f"{d:.2f}".replace(".", ",") if d is not None else "unbekannt",
        )
    if profil.min_cf_nach_steuern is not None:
        add(
            "CF nach Steuern",
            None if cf_nach is None else cf_nach >= profil.min_cf_nach_steuern,
            f"{cf_nach:,.0f} €/M".replace(",", ".") if cf_nach is not None else "unbekannt",
        )
    return r


def schnellcheck_urteil(ergebnisse: list[CheckErgebnis]) -> str:
    if any(e.erfuellt is False for e in ergebnisse):
        return "Passt nicht zum Suchprofil"
    if any(e.erfuellt is None for e in ergebnisse):
        return "Unvollständig – fehlende Angaben anfragen"
    return "Passt zum Suchprofil – vertieft prüfen"


# ---------------------------------------------------------------------------
# Besichtigungsprotokoll
# ---------------------------------------------------------------------------

BESICHTIGUNG_BAUTEILE: list[tuple[str, str]] = [
    ("dach", "Dach/Rinnen"),
    ("fassade", "Fassade/Dämmung"),
    ("fenster", "Fenster"),
    ("keller", "Keller/Feuchtigkeit"),
    ("heizung", "Heizung/Warmwasser"),
    ("leitungen", "Wasser-/Abwasserleitungen"),
    ("elektrik", "Elektrik"),
    ("treppenhaus", "Treppenhaus/Gemeinschaft"),
    ("bad", "Bad/Sanitär"),
    ("boeden", "Böden/Wände"),
    ("schimmel", "Schimmel/Feuchte Wohnung"),
    ("umfeld", "Umfeld/Nachbarschaft"),
]


class BauteilBewertung(BaseModel):
    note: int | None = None  # 1 (schlecht) .. 5 (sehr gut)
    kosten_schaetzung: float | None = None  # € für Behebung
    sofort: bool = False  # sofortiger Handlungsbedarf
    notiz: str = ""


class Besichtigung(BaseModel):
    datum: date | None = None
    teilnehmer: str = ""
    bauteile: dict[str, BauteilBewertung] = Field(default_factory=dict)
    gesamteindruck: str = ""


def besichtigung_auswertung(b: Besichtigung) -> dict:
    noten = [v.note for v in b.bauteile.values() if v.note]
    kosten_sofort = sum(v.kosten_schaetzung or 0 for v in b.bauteile.values() if v.sofort)
    kosten_gesamt = sum(v.kosten_schaetzung or 0 for v in b.bauteile.values())
    schlecht = [lbl for k, lbl in BESICHTIGUNG_BAUTEILE if (b.bauteile.get(k) and (b.bauteile[k].note or 5) <= 2)]
    avg = sum(noten) / len(noten) if noten else None
    return {
        "durchschnitt": avg,
        "gebaeudezustand_punkte": round(avg) if avg is not None else None,  # 1..5 für Gesamtbewertung
        "kosten_sofort": kosten_sofort,
        "kosten_gesamt": kosten_gesamt,
        "kritische_bauteile": schlecht,
        "bewertet": len(noten),
        "von": len(BESICHTIGUNG_BAUTEILE),
    }


# ---------------------------------------------------------------------------
# Finanzierungsangebote vergleichen
# ---------------------------------------------------------------------------


class Bankangebot(BaseModel):
    bank: str
    sollzins: float
    effektivzins: float | None = None
    anfangstilgung: float = 0.02
    zinsbindung_jahre: int = 10
    darlehen: float | None = None  # None = Darlehensbedarf aus Analyse
    gebuehren: float = 0.0  # Bearbeitung/Schätzung o. ä.
    sondertilgung_pct: float | None = None  # kostenfreie Sondertilgung p.a. in % des Darlehens
    bereitstellungszinsfrei_monate: int | None = None
    vollfinanzierung_moeglich: bool | None = None
    notiz: str = ""


def angebot_auswerten(a: Bankangebot, darlehensbedarf: float) -> dict:
    L = a.darlehen if a.darlehen is not None else darlehensbedarf
    months = a.zinsbindung_jahre * 12
    rows = amortization_schedule(L, a.sollzins, a.anfangstilgung, months)
    zinsen = sum(r.zins for r in rows)
    rest = rows[-1].restschuld_ende if rows else L
    return {
        "bank": a.bank,
        "darlehen": L,
        "deckt_bedarf": L >= darlehensbedarf - 1,
        "rate": annuity_payment(L, a.sollzins, a.anfangstilgung),
        "zinsen_zinsbindung": zinsen,
        "restschuld_ende": rest,
        "kosten_zinsbindung": zinsen + a.gebuehren,
        "sollzins": a.sollzins,
        "effektivzins": a.effektivzins,
        "zinsbindung": a.zinsbindung_jahre,
        "sondertilgung_pct": a.sondertilgung_pct,
        "bereitstellungszinsfrei_monate": a.bereitstellungszinsfrei_monate,
        "vollfinanzierung": a.vollfinanzierung_moeglich,
    }


def angebote_vergleichen(angebote: list[Bankangebot], darlehensbedarf: float) -> list[dict]:
    """Sortiert nach Kosten je Jahr Zinsbindung (unterschiedliche Laufzeiten vergleichbar), dann Restschuld."""
    erg = [angebot_auswerten(a, darlehensbedarf) for a in angebote]
    for e in erg:
        e["kosten_pro_jahr"] = e["kosten_zinsbindung"] / max(e["zinsbindung"], 1)
    return sorted(erg, key=lambda e: (not e["deckt_bedarf"], e["kosten_pro_jahr"], e["restschuld_ende"]))


# ---------------------------------------------------------------------------
# Erinnerungen im Bestand
# ---------------------------------------------------------------------------


def erinnerungen(
    prop: Property, kaufdatum: date | None, zinsbindung_jahre: int, heute: date | None = None
) -> list[tuple[str, date]]:
    """Wichtige Fristen nach dem Kauf (sortiert)."""
    heute = heute or date.today()
    out: list[tuple[str, date]] = []
    if kaufdatum:
        ende = add_months(kaufdatum, zinsbindung_jahre * 12)
        out.append(("Ende Zinsbindung – Anschlussfinanzierung", ende))
        out.append(("Anschlussfinanzierung anfragen (Forward, ca. 3 Jahre vorher)", add_months(ende, -36)))
        out.append(("15-%-Frist anschaffungsnaher Herstellungskosten endet", add_months(kaufdatum, 36)))
    jahr = heute.year
    out.append((f"Nebenkostenabrechnung {jahr - 1} an Mieter (Frist 31.12.)", date(jahr, 12, 31)))
    out.append((f"Steuererklärung mit Anlage V für {jahr - 1}", date(jahr, 7, 31)))
    for u in prop.wohnungen:
        ref = u.letzte_erhoehung or u.mietbeginn
        if ref and u.vermietet:
            out.append((f"{u.bezeichnung}: Mieterhöhung nach § 558 BGB frühestens wirksam", add_months(ref, 15)))
    return sorted(out, key=lambda x: x[1])
