"""Anlage-Cockpit: Objektakte, Objektkarten, Filter, Kennzahlen, Szenarien, maximaler Kaufpreis und gewichtete
Bewertung – reine Logik ohne Oberfläche (Dashboard, Investmentrechner, Vergleich und Objektakte rufen sie auf).

Grundsätze:
- Alle Rechnungen laufen über denselben Rechenkern (``finance.analyze``/``tax.tax_analysis``) wie die Analyse.
- Fehlende Werte bleiben ``None`` und werden nie als 0 gerechnet; Filter schließen sie aus und zählen sie.
- Objektakte (Favorit, Zustand, Kontakte, Notizen, Schritte, Preisverlauf) liegt ergänzend im kv-Speicher
  (``akte:<id>``) – keine Änderung am Datenbankschema.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from pydantic import BaseModel, Field

from . import design
from .config import load_defaults
from .finance import FinanceResult, analyze, annuity_payment, solve_monotone
from .formatting import eur, num, pct
from .models import Assumptions, MietSchritt, Property, RentType, Unit, UnitType
from .projection import mietpfad_text
from .prozess import KAUFPROZESS, phase_normalisieren
from .tax import tax_analysis
from .validation import energieklasse

BEISPIEL_PRAEFIX = "BEISPIEL – "
ZUSTAENDE = ["gut", "mittel", "renovierungsbedürftig"]
OBJEKTARTEN = ["Eigentumswohnung", "Mehrfamilienhaus/Paket", "unbekannt"]
UNBEKANNT = "unbekannt"


def _cfg() -> dict:
    return load_defaults().get("cockpit", {})


# ---------------------------------------------------------------------------
# Objektakte
# ---------------------------------------------------------------------------


class Kontakt(BaseModel):
    rolle: str = ""
    name: str = ""
    telefon: str = ""
    email: str = ""
    notiz: str = ""


class Notiz(BaseModel):
    datum: str
    text: str


class Schritt(BaseModel):
    verantwortlich: str = ""
    frist: str | None = None  # ISO-Datum
    offen: str = ""  # offene Punkte, frei


class Preis(BaseModel):
    datum: str
    preis: float
    notiz: str = ""


class Akte(BaseModel):
    favorit: bool = False
    zustand: str | None = None  # gut / mittel / renovierungsbedürftig / None = unbekannt
    objektart: str | None = None  # Eigentumswohnung / Mehrfamilienhaus/Paket / None = aus Daten ableiten
    beispiel: bool = False
    kontakte: list[Kontakt] = Field(default_factory=list)
    notizen: list[Notiz] = Field(default_factory=list)
    schritte: dict[str, Schritt] = Field(default_factory=dict)
    preise: list[Preis] = Field(default_factory=list)


def akte_laden(db: Any, pid: int) -> Akte:
    raw = db.kv_get(f"akte:{pid}")
    return Akte.model_validate(raw) if raw else Akte()


def akte_speichern(db: Any, pid: int, akte: Akte) -> None:
    db.kv_set(f"akte:{pid}", akte.model_dump())


def preis_erfassen(akte: Akte, preis: float | None, datum: str | None = None, notiz: str = "") -> bool:
    """Neuen Kaufpreis protokollieren, wenn er vom letzten abweicht. True = Änderung festgehalten."""
    if preis is None:
        return False
    if akte.preise and abs(akte.preise[-1].preis - preis) < 0.5:
        return False
    akte.preise.append(Preis(datum=datum or date.today().isoformat(), preis=float(preis), notiz=notiz))
    return True


def ist_wohnungseigentum(prop: Property, akte: Akte | None = None) -> bool:
    if akte and akte.objektart:
        return akte.objektart == "Eigentumswohnung"
    return any(u.hausgeld_gesamt is not None or u.hausgeld_nicht_umlagefaehig is not None for u in prop.units) or (
        prop.weg_ruecklage_bestand is not None
    )


def standard_verantwortlich(phase: str) -> str:
    return _cfg().get("verantwortliche", {}).get(phase, "ich")


# ---------------------------------------------------------------------------
# Objektkarten, Filter, Kennzahlen
# ---------------------------------------------------------------------------


@dataclass
class Karte:
    id: int
    name: str
    ort: str | None
    bundesland: str | None
    status: str
    favorit: bool
    zustand: str | None
    beispiel: bool
    kaufpreis: float | None
    gesamtinvestition: float | None  # Kaufpreis + Erwerbsnebenkosten + Renovierung
    eigenkapitalbedarf: float | None  # Gesamtinvestition − Darlehen
    bruttorendite: float | None
    nettorendite: float | None
    cf_monat: float | None  # vor Steuern, nach laufenden Kosten, Rücklage und Rate
    miete_status: str
    wohnflaeche: float | None
    preis_aenderung: float | None = None  # letzter Preis ggü. erstem protokollierten (Anteil)


def kennzahlen(prop: Property, fin: FinanceResult) -> dict[str, float | None]:
    """Gesamtinvestition und Eigenkapitalbedarf ohne Doppelzählung: Renovierung zählt einmal, egal ob finanziert;
    einmalige Finanzierungskosten (aus Eigenmitteln) gehören dazu."""
    gesamt = fin.gesamtkapitalbedarf
    darlehen = None if fin.darlehen is None else fin.darlehen + fin.darlehen2
    ek = None if gesamt is None or darlehen is None else max(gesamt - darlehen, 0.0)
    return {"gesamtinvestition": gesamt, "eigenkapitalbedarf": ek, "darlehen": darlehen}


def karte(pid: int, status: str | None, prop: Property, fin: FinanceResult, akte: Akte) -> Karte:
    kz = kennzahlen(prop, fin)
    aenderung = None
    if len(akte.preise) >= 2 and akte.preise[0].preis:
        aenderung = akte.preise[-1].preis / akte.preise[0].preis - 1
    return Karte(
        id=pid,
        name=prop.name,
        ort=prop.ort,
        bundesland=prop.bundesland,
        status=phase_normalisieren(status),
        favorit=akte.favorit,
        zustand=akte.zustand,
        beispiel=akte.beispiel or prop.name.startswith(BEISPIEL_PRAEFIX),
        kaufpreis=fin.kosten.kaufpreis,
        gesamtinvestition=kz["gesamtinvestition"],
        eigenkapitalbedarf=kz["eigenkapitalbedarf"],
        bruttorendite=fin.bruttorendite,
        nettorendite=fin.nettorendite_nach_ruecklagen,
        cf_monat=fin.cf_vor_steuern_monat,
        miete_status=fin.miete.status,
        wohnflaeche=prop.wohnflaeche,
        preis_aenderung=aenderung,
    )


@dataclass
class Filter:
    orte: list[str] = field(default_factory=list)  # Ort oder Bundesland, leer = alle
    max_budget: float | None = None  # Gesamtinvestition
    max_eigenkapital: float | None = None
    min_rendite: float | None = None  # Bruttorendite, Anteil
    min_cf: float | None = None  # €/Monat vor Steuern
    zustaende: list[str] = field(default_factory=list)  # inkl. "unbekannt"
    status: list[str] = field(default_factory=list)
    nur_favoriten: bool = False


def filtern(karten: list[Karte], f: Filter) -> tuple[list[Karte], dict[str, int]]:
    """Gefilterte Karten und je Filter die Zahl der Objekte, die wegen *fehlender* Werte herausfallen."""
    ohne: dict[str, int] = {}
    out = []

    def fehlt(name: str) -> bool:
        ohne[name] = ohne.get(name, 0) + 1
        return False

    for k in karten:
        ok = True
        if f.orte:
            ok = any(o in (k.ort, k.bundesland) for o in f.orte)
        if ok and f.status:
            ok = k.status in f.status
        if ok and f.nur_favoriten:
            ok = k.favorit
        if ok and f.zustaende:
            ok = (k.zustand or UNBEKANNT) in f.zustaende
        if ok and f.max_budget is not None:
            ok = k.gesamtinvestition <= f.max_budget if k.gesamtinvestition is not None else fehlt("Budget")
        if ok and f.max_eigenkapital is not None:
            ok = (
                k.eigenkapitalbedarf <= f.max_eigenkapital
                if k.eigenkapitalbedarf is not None
                else fehlt("Eigenkapital")
            )
        if ok and f.min_rendite is not None:
            ok = k.bruttorendite >= f.min_rendite if k.bruttorendite is not None else fehlt("Rendite")
        if ok and f.min_cf is not None:
            ok = k.cf_monat >= f.min_cf if k.cf_monat is not None else fehlt("Cashflow")
        if ok:
            out.append(k)
    return out, ohne


def aktive_phasen() -> set[str]:
    """Phasen, in denen Unterlagen vollständig sein sollten (Prüfung und Kauf)."""
    c = _cfg()
    return set(c.get("phasen_pruefung", [])) | set(c.get("phasen_kauf", []))


def uebersicht(karten: list[Karte]) -> dict[str, int]:
    c = _cfg()
    pruefung, kauf = set(c.get("phasen_pruefung", [])), set(c.get("phasen_kauf", []))
    return {
        "gespeichert": len(karten),
        "favoriten": sum(k.favorit for k in karten),
        "pruefung": sum(k.status in pruefung for k in karten),
        "kauf": sum(k.status in kauf for k in karten),
    }


# ---------------------------------------------------------------------------
# Aufgaben, Termine, fehlende Unterlagen
# ---------------------------------------------------------------------------


@dataclass
class Eintrag:
    prio: int  # 0 überfällig, 1 heute, 2 diese Woche, 3 später, 4 ohne Frist
    art: str  # Aufgabe / Frist / Unterlage
    text: str
    objekt: str | None
    datum: str | None
    pid: int | None = None
    task_id: int | None = None


PRIO_TEXT = {0: "überfällig", 1: "heute", 2: "diese Woche", 3: "später", 4: "ohne Frist"}
PRIO_STATUS = {0: design.RISIKO, 1: design.WARNUNG, 2: design.KNAPP, 3: design.OFFEN, 4: design.OFFEN}


def _prio(datum: str | None, heute: date) -> int:
    if not datum:
        return 4
    d = date.fromisoformat(datum[:10])
    if d < heute:
        return 0
    if d == heute:
        return 1
    if d <= heute + timedelta(days=7):
        return 2
    return 3


def aufgaben_priorisiert(tasks: list[dict], heute: date | None = None) -> list[Eintrag]:
    heute = heute or date.today()
    out = [
        Eintrag(
            _prio(t.get("faellig"), heute),
            "Aufgabe",
            t["titel"],
            t.get("name"),
            t.get("faellig"),
            t.get("property_id"),
            t.get("id"),
        )
        for t in tasks
        if not t.get("erledigt")
    ]
    return sorted(out, key=lambda e: (e.prio, e.datum or "9999"))


def fristen(akten: dict[int, tuple[str, str, Akte]], heute: date | None = None, tage: int = 30) -> list[Eintrag]:
    """Fristen der Prozessschritte (z. B. Notartermin) der nächsten ``tage`` Tage und überfällige."""
    heute = heute or date.today()
    out = []
    for pid, (name, status, akte) in akten.items():
        for phase, s in akte.schritte.items():
            if not s.frist or date.fromisoformat(s.frist) > heute + timedelta(days=tage):
                continue
            # erledigte Schritte (vor der aktuellen Phase) melden keine Frist mehr
            if phase in KAUFPROZESS and status in KAUFPROZESS and KAUFPROZESS.index(phase) < KAUFPROZESS.index(status):
                continue
            wer = f" – {s.verantwortlich}" if s.verantwortlich else ""
            out.append(Eintrag(_prio(s.frist, heute), "Frist", f"{phase}{wer}", name, s.frist, pid))
    return sorted(out, key=lambda e: (e.prio, e.datum or "9999"))


def pflicht_unterlagen(prop: Property, akte: Akte | None = None) -> list[str]:
    c = _cfg().get("unterlagen", {})
    liste = list(c.get("alle", []))
    if ist_wohnungseigentum(prop, akte):
        liste += c.get("wohnungseigentum", [])
    return liste


# Vergleich: welche Richtung „besser“ ist (True = größer ist besser)
BESSER_GROESSER = {
    "Kaufpreis": False,
    "Preis €/m²": False,
    "Bruttorendite": True,
    "Faktor": False,
    "CF vor St./M": True,
    "CF nach St./M": True,
    "DSCR": True,
    "Break-even-Preis": True,
    "Nettovermögen Ende Prognose": True,
    "Bewertung (1–5)": True,
    "IRR Eigenkapital": True,
}


# Zeilen der Vergleichstabelle → Kennzahl in ``glossar`` (Erklärung unter der Tabelle)
VERGLEICH_GLOSSAR = {
    "Bruttorendite": "Bruttomietrendite",
    "Faktor": "Kaufpreisfaktor",
    "Gesamtkapitalbedarf": "Gesamtinvestition",
    "Rate/M": "Kreditrate",
    "IRR Eigenkapital": "Interner Zinsfuß (IRR)",
    "CF vor St./M": "Cashflow monatlich (nach Finanzierung)",
    "CF nach St./M": "Cashflow nach Steuern",
    "DSCR": "Schuldendienstdeckungsgrad (DSCR)",
    "Break-even-Preis": "Break-even-Kaufpreis",
}


def bestwerte(werte: dict[str, dict[str, float | None]]) -> dict[str, set[str]]:
    """Je Kennzahl die Objekte mit dem besten Wert. Fehlende Werte zählen nie mit; sind alle bekannten Werte gleich
    oder ist nur ein Wert bekannt, wird nichts hervorgehoben (sonst wäre die Markierung ohne Aussage)."""
    ergebnis: dict[str, set[str]] = {}
    for zeile, je_objekt in werte.items():
        bekannt = {o: w for o, w in je_objekt.items() if w is not None}
        if len(bekannt) < 2 or len(set(bekannt.values())) < 2 or zeile not in BESSER_GROESSER:
            continue
        ziel = (max if BESSER_GROESSER[zeile] else min)(bekannt.values())
        ergebnis[zeile] = {o for o, w in bekannt.items() if w == ziel}
    return ergebnis


def kurzname(name: str) -> str:
    """Anzeigename ohne „BEISPIEL – “ (Beispieldaten werden einmal oben gekennzeichnet statt in jeder Zeile)."""
    return name.removeprefix(BEISPIEL_PRAEFIX)


def unterlagen_matrix(eintraege: list[tuple[str, list[str], list[str]]]) -> tuple[list[str], dict[str, dict[str, str]]]:
    """Objekte × Pflichtunterlagen. ``eintraege``: (Name, Pflichtliste, fehlende). Zelle: „✗“ fehlt, „✓“ liegt vor,
    leer = für dieses Objekt nicht verlangt. Spalten in der Reihenfolge der Konfiguration."""
    spalten: list[str] = []
    for _, pflicht, _ in eintraege:
        spalten += [u for u in pflicht if u not in spalten]
    zeilen = {
        name: {u: ("✗" if u in fehlend else "✓") if u in pflicht else "" for u in spalten}
        for name, pflicht, fehlend in eintraege
    }
    return spalten, zeilen


def fehlende_unterlagen(prop: Property, dokumente: list[dict], akte: Akte | None = None) -> list[str]:
    vorhanden = {d.get("typ") for d in dokumente}
    return [u for u in pflicht_unterlagen(prop, akte) if u not in vorhanden]


# ---------------------------------------------------------------------------
# Duplikate
# ---------------------------------------------------------------------------


def _norm(s: str | None) -> str:
    return "".join(ch for ch in (s or "").casefold() if ch.isalnum())


def moegliche_duplikate(
    prop: Property, vorhandene: list[tuple[int, Property]], eigene_id: int | None = None
) -> list[tuple[int, str, str]]:
    """(id, Name, Grund) gespeicherter Objekte, die dasselbe Inserat oder dieselbe Wohnung sein könnten."""
    tol = float(_cfg().get("duplikat_toleranz", 0.03))
    out = []
    for pid, p in vorhandene:
        if pid == eigene_id:
            continue
        grund = None
        if prop.listing_id and prop.listing_id == p.listing_id:
            grund = "gleiche Inserats-ID"
        elif prop.url and p.url and prop.url.split("?")[0] == p.url.split("?")[0]:
            grund = "gleicher Inseratslink"
        elif (
            prop.adresse
            and _norm(prop.adresse) == _norm(p.adresse)
            and _norm(prop.plz or prop.ort) == _norm(p.plz or p.ort)
        ):
            grund = "gleiche Adresse"
        elif (
            prop.ort
            and _norm(prop.ort) == _norm(p.ort)
            and prop.wohnflaeche
            and p.wohnflaeche
            and abs(prop.wohnflaeche - p.wohnflaeche) <= tol * p.wohnflaeche
            and prop.kaufpreis
            and p.kaufpreis
            and abs(prop.kaufpreis - p.kaufpreis) <= max(tol, 0.15) * p.kaufpreis
        ):
            grund = "gleicher Ort, fast gleiche Wohnfläche und ähnlicher Preis"
        if grund:
            out.append((pid, p.name, grund))
    return out


def sicheres_duplikat(
    prop: Property, vorhandene: list[tuple[int, Property]], eigene_id: int | None = None
) -> tuple[int, str, str] | None:
    """Gespeichertes Objekt, das sicher dasselbe ist: gleiche Inserats-ID, gleicher Link oder gleiche Adresse mit
    fast gleicher Wohnfläche. Ein Import ergänzt dann dieses Objekt, statt ein zweites anzulegen.

    Gleiche Adresse allein reicht nicht: in einem Haus kann es mehrere Wohnungen geben (Wohnungspakete)."""
    tol = float(_cfg().get("duplikat_toleranz", 0.03))
    for pid, name, grund in moegliche_duplikate(prop, vorhandene, eigene_id):
        if grund in ("gleiche Inserats-ID", "gleicher Inseratslink"):
            return pid, name, grund
        if grund == "gleiche Adresse":
            alt = next(p for i, p in vorhandene if i == pid)
            if (
                prop.wohnflaeche
                and alt.wohnflaeche
                and abs(prop.wohnflaeche - alt.wohnflaeche) <= tol * alt.wohnflaeche
            ):
                return pid, name, "gleiche Adresse und Wohnfläche"
    return None


# ---------------------------------------------------------------------------
# Investmentrechner, Szenarien, maximaler Kaufpreis
# ---------------------------------------------------------------------------


@dataclass
class RechnerEingaben:
    kaufpreis: float
    wohnflaeche: float | None
    ist_miete: float | None  # Kaltmiete €/Monat
    ziel_miete: float | None  # Annahme
    bundesland: str | None
    provision_quote: float  # Anteil, 0 = provisionsfrei
    notar_quote: float
    renovierung: float
    renovierung_finanziert: bool
    hausgeld_nicht_umlagefaehig: float | None  # €/Monat inkl. Zuführung WEG-Rücklage
    weg_zufuehrung: float | None  # davon €/Monat
    verwaltung: float  # zusätzliche Mietverwaltung €/Monat
    ruecklage_quote: float  # private Instandhaltungsrücklage p.a. vom Kaufpreis
    leerstand_quote: float  # Mietausfall
    sonstige: float  # sonstige nicht umlagefähige Kosten €/Monat
    eigenkapital: float
    zins: float
    tilgung: float
    zinsbindung: int = 10
    anschlusszins: float = 0.05


def rechner_objekt(e: RechnerEingaben, miete: float | None = None) -> Property:
    m = e.ist_miete if miete is None else miete
    u = Unit(
        bezeichnung="WE 1",
        wohnflaeche=e.wohnflaeche,
        vermietet=None if m is None else m > 0,
        ist_miete=m,
        mietart=RentType.KALT,
        soll_miete=e.ziel_miete,
        hausgeld_nicht_umlagefaehig=e.hausgeld_nicht_umlagefaehig,
        weg_zufuehrung=e.weg_zufuehrung,
    )
    return Property(
        name="Investmentrechner",
        kaufpreis=e.kaufpreis,
        bundesland=e.bundesland,
        provisionsfrei=e.provision_quote == 0,
        provision_quote=e.provision_quote or None,
        renovierung_sofort=e.renovierung,
        renovierung_finanziert=e.renovierung_finanziert,
        units=[u],
    )


def rechner_annahmen(e: RechnerEingaben, basis: Assumptions) -> Assumptions:
    a = basis.model_copy(deep=True)
    a.financing.finanzierungsmodus = "individuell"  # der Rechner nimmt das eingegebene Eigenkapital
    a.financing.eigenkapital = e.eigenkapital
    a.financing.sollzins = e.zins
    a.financing.tilgungsmodus = "prozent"
    a.financing.anfangstilgung = e.tilgung
    a.financing.zinsbindung_jahre = e.zinsbindung
    a.financing.anschlusszins = e.anschlusszins
    o = a.operating
    o.notar_grundbuch_quote = e.notar_quote
    o.verwaltung_je_we = e.verwaltung
    o.verwaltung_im_hausgeld_enthalten = False
    o.private_ruecklage_quote = e.ruecklage_quote
    o.mietausfall_quote = e.leerstand_quote
    o.sonstige_kosten_monat = e.sonstige
    return a


@dataclass
class Ergebnis:
    name: str
    gesamtinvestition: float | None
    eigenkapitalbedarf: float | None
    darlehen: float | None
    bruttorendite: float | None
    nettorendite: float | None
    miete_monat: float | None
    effektive_miete: float | None
    nicht_umlagefaehig: float
    verwaltung: float
    ruecklage: float | None  # private Rücklage €/Monat
    weg_zufuehrung: float
    sonstige: float
    rate: float | None
    cf_monat: float | None
    cf_jahr: float | None
    cf_nach_steuern_monat: float | None
    steuer_effekt_monat: float | None  # positiv = Erstattung
    restschuld_zinsbindung: float | None
    rate_anschluss: float | None
    cf_nach_zinsbindung_monat: float | None
    nebenkosten: float | None
    annahmen: dict[str, Any] = field(default_factory=dict)
    warnungen: list[str] = field(default_factory=list)
    steuer_einmalig: float = 0.0  # Steuerwirkung im Jahr 1 aus sofort abziehbarer Renovierung (nicht monatlich)
    mietpfad: str = ""  # angenommene Mietentwicklung in Worten (für die Szenario-Tabelle)


def rechnen(prop: Property, ass: Assumptions, name: str = "Basis") -> Ergebnis:
    fin = analyze(prop, ass)
    tax = tax_analysis(prop, fin, ass.tax)
    kz = kennzahlen(prop, fin)
    b = fin.betrieb
    rate_neu = cf_danach = None
    if fin.restschuld_zinsbindung is not None and fin.rate is not None:
        f = ass.financing
        # Anschlussrate auf die Restschuld mit Anschlusszins und Anschlusstilgung (unabhängig davon, ob in der
        # Langfristprognose die alte Rate beibehalten wird – hier zählt, was die Bank dann verlangen würde)
        rate_neu = annuity_payment(fin.restschuld_zinsbindung, f.anschlusszins, f.anschluss_tilgung) + fin.rate_d2
        if fin.cf_vor_steuern_monat is not None:
            cf_danach = fin.cf_vor_steuern_monat + fin.rate - rate_neu
    cf_n = tax.cf_nach_steuern_monat
    return Ergebnis(
        name=name,
        gesamtinvestition=kz["gesamtinvestition"],
        eigenkapitalbedarf=kz["eigenkapitalbedarf"],
        darlehen=kz["darlehen"],
        bruttorendite=fin.bruttorendite,
        nettorendite=fin.nettorendite_nach_ruecklagen,
        miete_monat=fin.miete.R,
        effektive_miete=fin.effektive_miete,
        nicht_umlagefaehig=b.H - b.W,
        verwaltung=b.M,
        ruecklage=b.F,
        weg_zufuehrung=b.W,
        sonstige=b.S + b.U,
        rate=fin.rate,
        cf_monat=fin.cf_vor_steuern_monat,
        cf_jahr=None if fin.cf_vor_steuern_monat is None else fin.cf_vor_steuern_monat * 12,
        cf_nach_steuern_monat=cf_n,
        steuer_effekt_monat=None
        if cf_n is None or fin.cf_vor_steuern_monat is None
        else cf_n - fin.cf_vor_steuern_monat,
        restschuld_zinsbindung=fin.restschuld_zinsbindung,
        rate_anschluss=rate_neu,
        cf_nach_zinsbindung_monat=cf_danach,
        nebenkosten=fin.kosten.nebenkosten,
        annahmen={
            "Zins": ass.financing.sollzins,
            "Anschlusszins": ass.financing.anschlusszins,
            "Leerstand": ass.operating.mietausfall_quote,
            "Rücklage p.a.": ass.operating.private_ruecklage_quote,
            "Renovierung/Reparatur": float(prop.renovierung_sofort or 0.0),
        },
        warnungen=list(fin.warnungen),
        steuer_einmalig=tax.steuerwirkung_einmalig,
        mietpfad=mietpfad_text(ass),
    )


# Stellschrauben je Szenario: Feld → (Beschriftung, Art). Art "faktor" = Multiplikator, "quote" = Anteil bzw. Satz
# (ersetzt die Annahme), "euro_qm" = € je m² Wohnfläche einmalig.
SZENARIO_FELDER: dict[str, tuple[str, str]] = {
    "miete_faktor": ("Miete (Faktor auf IST)", "faktor"),
    "mietausfall_quote": ("Mietausfall", "quote"),
    "ruecklage_faktor": ("Rücklage (Faktor)", "faktor"),
    "sollzins": ("Zins", "quote"),
    "anschlusszins": ("Anschlusszins", "quote"),
    "reparatur_je_qm": ("Reparatur einmalig €/m²", "euro_qm"),
    "mietsteigerung_pa": ("Mietsteigerung p. a.", "quote"),
    "kostensteigerung_pa": ("Kostensteigerung p. a.", "quote"),
    "wertsteigerung_pa": ("Wertsteigerung p. a.", "quote"),
}


# Zins-Änderungen in Prozentpunkten (Konfiguration und ältere gespeicherte Szenarien). Ein fester Zins je Szenario
# (``sollzins``/``anschlusszins``) hat Vorrang.
ZINS_DELTAS = {"sollzins": "zins_delta", "anschlusszins": "anschlusszins_delta"}

EIGENE_SZENARIEN_KEY = "szenarien_eigene"  # lokale Anpassungen im Key-Value-Speicher
MIETPFAD = "mietpfad"  # eigene Mieterhöhungen je Szenario: [[ab Jahr, Erhöhung], …] – ersetzt die Mietsteigerung


def szenario_specs(eigene: dict | None = None) -> dict[str, dict]:
    """Szenarien aus der Konfiguration, je Feld überschrieben durch eigene Werte (``None`` = Konfiguration)."""
    basis = {n: dict(v) for n, v in _cfg().get("szenarien", {}).items() if not n.startswith("_")}
    for name, werte in (eigene or {}).items():
        if name not in basis or not isinstance(werte, dict):
            continue
        for feld, wert in werte.items():
            if feld == MIETPFAD:
                if wert:
                    basis[name][MIETPFAD] = [[int(j), float(e)] for j, e in wert]
                else:
                    basis[name].pop(MIETPFAD, None)
                continue
            if feld not in SZENARIO_FELDER and feld not in ZINS_DELTAS.values():
                continue
            if wert is None:
                basis[name].pop(feld, None)
            else:
                basis[name][feld] = float(wert)
    return basis


def szenario_zinsen(ass: Assumptions, spec: dict) -> dict[str, float]:
    """Zins und Anschlusszins eines Szenarios: fester Satz, sonst Annahme ± Prozentpunkte (nie unter 0)."""
    out = {}
    for feld, delta in ZINS_DELTAS.items():
        if spec.get(feld) is not None:
            out[feld] = max(float(spec[feld]), 0.0)
        else:
            out[feld] = max(getattr(ass.financing, feld) + float(spec.get(delta, 0.0)), 0.0)
    return out


def zins_eingabe(ass: Assumptions, spec: dict, feld: str, wert: float | None) -> float | None:
    """Zins aus dem Editor → zu speichernder fester Satz; ``None``, wenn er dem Standard des Szenarios entspricht
    (dann folgt das Szenario weiter deiner Annahme bzw. der Änderung in Prozentpunkten)."""
    if wert is None:
        return None
    standard = szenario_zinsen(ass, {k: v for k, v in spec.items() if k not in ZINS_DELTAS})[feld]
    return None if abs(wert - standard) < 1e-9 else wert


def mietpfade_aus_zeilen(zeilen: list[dict], namen: list[str]) -> dict[str, list[list[float]]]:
    """Tabellenzeilen {"Ab Jahr": j, Szenario: Erhöhung %} → je Szenario sortierte [[Jahr, Anteil], …].

    Zeilen ohne gültiges Jahr (< 2) und leere Zellen fallen weg; doppelte Jahre werden zusammengerechnet."""
    out: dict[str, dict[int, float]] = {n: {} for n in namen}
    for z in zeilen:
        j = z.get("Ab Jahr")
        if j is None or j != j or int(j) < 2:  # j != j: NaN
            continue
        for n in namen:
            v = z.get(n)
            if v is None or v != v:
                continue
            alt = out[n].get(int(j), 0.0)
            out[n][int(j)] = (1 + alt) * (1 + float(v) / 100) - 1
    return {n: [[j, e] for j, e in sorted(d.items())] for n, d in out.items() if d}


def szenario_anwenden(prop: Property, ass: Assumptions, spec: dict) -> tuple[Property, Assumptions, list[str]]:
    """Szenario: Mietfaktor, Leerstand, Rücklage, Zins, Anschlusszins, Reparatur je m², Miet- und Wertsteigerung."""
    p, a = prop.model_copy(deep=True), ass.model_copy(deep=True)
    hinweise = []
    faktor = float(spec.get("miete_faktor", 1.0))
    for u in p.units:
        if u.ist_miete is not None:
            u.ist_miete = u.ist_miete * faktor
    if "mietausfall_quote" in spec:
        a.operating.mietausfall_quote = float(spec["mietausfall_quote"])
    a.operating.private_ruecklage_quote *= float(spec.get("ruecklage_faktor", 1.0))
    zinsen = szenario_zinsen(ass, spec)
    a.financing.sollzins, a.financing.anschlusszins = zinsen["sollzins"], zinsen["anschlusszins"]
    if spec.get(MIETPFAD):
        # eigener Mietpfad des Szenarios hat Vorrang vor einer pauschalen Steigerung
        a.projection.mietsteigerung_modus = "individuell"
        a.projection.mietschritte = [MietSchritt(jahr=int(j), erhoehung=float(e)) for j, e in spec[MIETPFAD]]
    elif "mietsteigerung_pa" in spec:
        if a.projection.mietsteigerung_modus == "individuell":
            hinweise.append(
                "Pauschale Mietsteigerung des Szenarios ersetzt deinen eigenen Mietpfad aus den Annahmen – "
                "eigenen Pfad je Szenario unter „Mietentwicklung je Szenario“ eintragen."
            )
        a.projection.mietsteigerung_pa = float(spec["mietsteigerung_pa"])
        a.projection.mietsteigerung_modus = "jaehrlich"  # eigene Steigerung ersetzt Stufen der Basis
    if "wertsteigerung_pa" in spec:
        a.projection.wertsteigerung_pa = float(spec["wertsteigerung_pa"])
    if "kostensteigerung_pa" in spec:
        a.projection.kostensteigerung_pa = float(spec["kostensteigerung_pa"])
    rep = float(spec.get("reparatur_je_qm", 0.0))
    if rep:
        if p.wohnflaeche:
            betrag = rep * p.wohnflaeche
            p.renovierung_sofort = float(p.renovierung_sofort or 0.0) + betrag
            hinweise += reparatur_hinweise(p, rep, betrag)
        else:
            hinweise.append("Reparaturpuffer nicht angesetzt: Wohnfläche fehlt.")
    return p, a, hinweise


def reparatur_hinweise(p: Property, je_qm: float, betrag: float) -> list[str]:
    """Reparaturpuffer eines Szenarios offenlegen; Warnung, wenn er im Verhältnis zum Kaufpreis unplausibel groß ist
    (meist eine falsche Wohnfläche, z. B. die der ganzen Anlage)."""
    wie = "mitfinanziert (erhöht das Darlehen)" if p.renovierung_finanziert else "aus Eigenkapital"
    text = [
        f"Reparaturpuffer: {eur(je_qm, 0)}/m² × {num(p.wohnflaeche or 0, 0)} m² = {eur(betrag, 0)} einmalig, {wie}."
    ]
    grenze = float(_cfg().get("szenario_reparatur_warnung_anteil", 0.25))
    if p.kaufpreis and betrag > grenze * p.kaufpreis:
        text.append(
            f"Achtung: Der Reparaturpuffer ({eur(betrag, 0)}) ist größer als {pct(grenze, 0)} des Kaufpreises "
            f"({eur(p.kaufpreis, 0)}) – Wohnfläche {num(p.wohnflaeche or 0, 0)} m² prüfen oder den Wert „Reparatur "
            "einmalig €/m²“ im Szenario anpassen. Dieses Szenario ist sonst stark verzerrt."
        )
    return text


def szenarien(prop: Property, ass: Assumptions, specs: dict[str, dict] | None = None) -> list[Ergebnis]:
    out = []
    for name, spec in (specs if specs is not None else szenario_specs()).items():
        p, a, hinweise = szenario_anwenden(prop, ass, spec)
        e = rechnen(p, a, name)
        e.warnungen += hinweise
        out.append(e)
    return out


# Einheitliche Szenario-Namen über alle Bereiche: Best/Base/Worst = optimistisch/Basis/vorsichtig
SZENARIO_KURZ = {"optimistisch": "Best", "Basis": "Base", "vorsichtig": "Worst"}
MIETBASEN = {"IST": "IST-Miete (heute gezahlt)", "SOLL": "SOLL-Miete (Ziel-/Marktmiete, Annahme)"}


def soll_objekt(prop: Property) -> tuple[Property, list[str]]:
    """Objekt mit SOLL- statt IST-Miete je Wohnung (auch Leerstand wird zur Zielmiete vermietet gerechnet).

    Fehlt die SOLL-Miete einer Einheit, bleibt deren IST-Stand – mit Hinweis, nie still als 0."""
    p = prop.model_copy(deep=True)
    hinweise = []
    for u in p.units:
        if u.soll_miete is None:
            if u.typ == UnitType.WOHNUNG:
                hinweise.append(f"{u.bezeichnung}: keine SOLL-Miete – IST-Stand übernommen.")
            continue
        u.ist_miete, u.vermietet, u.mietart = u.soll_miete, True, RentType.KALT
    return p, hinweise


def szenario_matrix(
    prop: Property, ass: Assumptions, specs: dict[str, dict] | None = None
) -> dict[str, list[Ergebnis]]:
    """IST und SOLL je Szenario (Best/Base/Worst) – dieselbe Rechnung wie ``szenarien``.

    SOLL fehlt im Ergebnis, wenn keine einzige Einheit eine SOLL-Miete hat (sonst wäre SOLL = IST irreführend)."""
    out = {"IST": szenarien(prop, ass, specs)}
    if any(u.soll_miete is not None for u in prop.units):
        p, hinweise = soll_objekt(prop)
        erg = szenarien(p, ass, specs)
        for e in erg:
            e.warnungen = hinweise + e.warnungen
        out["SOLL"] = erg
    return out


@dataclass
class PreisGrenze:
    kriterium: str
    preis: float | None  # höchster Kaufpreis, bei dem dieses Kriterium noch erfüllt ist
    status: str  # "grenze" | "unerreichbar" | "immer" | "unbekannt"
    hinweis: str


@dataclass
class MaxPreisKriterien:
    preis: float | None  # höchster Preis, der alle Kriterien erfüllt
    bindend: str | None  # Kriterium, das den Preis begrenzt
    erreichbar: bool
    grenzen: list[PreisGrenze]
    hinweis: str
    ergebnis: Ergebnis | None  # Rechnung beim Maximalpreis


def _preisgrenze(name: str, fn: Callable[[float], float | None], obergrenze: float, fehlt: str) -> PreisGrenze:
    """Höchster Preis mit ``fn(preis) ≥ 0``; ``fn`` fällt mit dem Preis (höherer Preis = schlechter)."""
    unten = fn(1.0)
    if unten is None:
        return PreisGrenze(name, None, "unbekannt", fehlt)
    if unten < 0:
        return PreisGrenze(name, None, "unerreichbar", "bei keinem Kaufpreis erfüllt")
    oben = fn(obergrenze)
    if oben is not None and oben >= 0:
        return PreisGrenze(name, None, "immer", "bei jedem plausiblen Kaufpreis erfüllt")
    preis = solve_monotone(fn, 1.0, obergrenze)
    if preis is None:
        return PreisGrenze(name, None, "unbekannt", "keine Lösung gefunden")
    return PreisGrenze(name, preis, "grenze", "")


def max_kaufpreis_kriterien(
    prop: Property,
    ass: Assumptions,
    eigenkapital: float,
    ziel_cf: float | None = None,
    ziel_nettorendite: float | None = None,
    ek_deckt_nebenkosten: bool = False,
) -> MaxPreisKriterien:
    """Höchster Kaufpreis, der alle gewählten Kriterien gleichzeitig erfüllt.

    Jedes Kriterium wird mit steigendem Preis schlechter und liefert daher eine Preisobergrenze; der Maximalpreis ist
    die kleinste davon. Ist ein Kriterium bei keinem Preis erfüllbar (z. B. Miete zu niedrig für den Ziel-Cashflow),
    sind die Kriterien nicht gleichzeitig erreichbar – das wird ausgewiesen statt einen Preis zu erfinden."""
    a = ass.model_copy(deep=True)
    a.financing.finanzierungsmodus = "individuell"  # „verfügbares Eigenkapital“ ist fest vorgegeben
    a.financing.eigenkapital = eigenkapital
    obergrenze = max(prop.kaufpreis or 100_000.0, 1.0) * 4

    def cf(preis: float) -> float | None:
        wert = analyze(prop, a, price=preis).cf_vor_steuern_monat
        return None if wert is None or ziel_cf is None else wert - ziel_cf

    def rendite(preis: float) -> float | None:
        wert = analyze(prop, a, price=preis).nettorendite_nach_ruecklagen
        return None if wert is None or ziel_nettorendite is None else wert - ziel_nettorendite

    def nebenkosten(preis: float) -> float | None:
        nk = analyze(prop, a, price=preis).kosten.nebenkosten
        return None if nk is None else eigenkapital - nk

    grenzen = []
    if ziel_cf is not None:
        grenzen.append(
            _preisgrenze(f"Cashflow ≥ {eur(ziel_cf, 0)} / Monat", cf, obergrenze, "Miete oder Kosten fehlen")
        )
    if ziel_nettorendite is not None:
        grenzen.append(_preisgrenze(f"Nettomietrendite ≥ {pct(ziel_nettorendite)}", rendite, obergrenze, "Miete fehlt"))
    if ek_deckt_nebenkosten:
        grenzen.append(_preisgrenze("Eigenkapital deckt die Nebenkosten", nebenkosten, obergrenze, "Bundesland fehlt"))
    if not grenzen:
        return MaxPreisKriterien(None, None, True, [], "Mindestens ein Kriterium wählen.", None)
    unerreichbar = [g.kriterium for g in grenzen if g.status == "unerreichbar"]
    if unerreichbar:
        return MaxPreisKriterien(
            None,
            None,
            False,
            grenzen,
            "Die Kriterien sind nicht gleichzeitig erreichbar: " + ", ".join(unerreichbar) + " – bei keinem Preis.",
            None,
        )
    mit_grenze = [g for g in grenzen if g.status == "grenze" and g.preis is not None]
    unbekannt = [g.kriterium for g in grenzen if g.status == "unbekannt"]
    if not mit_grenze:
        text = (
            "Nicht berechenbar: "
            + ", ".join(f"{g.kriterium} ({g.hinweis})" for g in grenzen if g.status == "unbekannt")
            if unbekannt
            else "Kein Kriterium begrenzt den Preis."
        )
        return MaxPreisKriterien(None, None, True, grenzen, text, None)
    bindend = min(mit_grenze, key=lambda g: g.preis or 0.0)
    preis = float(bindend.preis or 0.0)
    p = prop.model_copy(deep=True)
    p.kaufpreis = preis
    text = f"Begrenzt durch: {bindend.kriterium}."
    if unbekannt:
        text += " Nicht geprüft (Daten fehlen): " + ", ".join(unbekannt) + "."
    return MaxPreisKriterien(preis, bindend.kriterium, True, grenzen, text, rechnen(p, a, "Maximalpreis"))


# ---------------------------------------------------------------------------
# Gewichtete Bewertung
# ---------------------------------------------------------------------------


@dataclass
class Kriterium:
    name: str
    punkte: float | None  # 0..100, None = keine Daten
    gewicht: float
    erklaerung: str


@dataclass
class Bewertung:
    gesamt: float | None
    vollstaendigkeit: float  # Anteil des Gewichts mit Daten
    kriterien: list[Kriterium]


def _stufe(wert: float | None, stufen: list[list[float]]) -> float | None:
    if wert is None:
        return None
    for grenze, pkt in stufen:
        if wert >= grenze:
            return float(pkt)
    return 0.0


def _mittel(werte: list[float | None]) -> float | None:
    da = [w for w in werte if w is not None]
    return sum(da) / len(da) if da else None


def bewerten(
    prop: Property,
    fin: FinanceResult,
    akte: Akte,
    lage_punkte: float | None,
    risiko_punkte: list[tuple[str, str]],
    gewichte: dict[str, float] | None = None,
) -> Bewertung:
    """Wirtschaftlichkeit, Lage, Zustand, Risiken (je 0–100) gewichtet; ohne Daten zählt ein Kriterium nicht mit.

    ``risiko_punkte`` sind die Punkte aus *Stärken & Risiken* als (Kategorie, Bewertung) mit Bewertung
    gut/neutral/schlecht/unbekannt. Kategorien aus ``risiko_ohne_kategorien`` (Rendite & Finanzierung) zählen nicht,
    weil sie schon in der Wirtschaftlichkeit stecken – keine Doppelzählung."""
    c = _cfg().get("bewertung", {})
    g = {**c.get("gewichte", {}), **(gewichte or {})}
    st = c.get("stufen", {})
    br, cf, dscr = fin.bruttorendite, fin.cf_vor_steuern_monat, fin.dscr_vor
    w_teile = [
        _stufe(br, st.get("bruttorendite", [])),
        _stufe(cf, st.get("cf_monat", [])),
        _stufe(dscr, st.get("dscr", [])),
    ]
    fmt = lambda x, f: "fehlt" if x is None else f(x)  # noqa: E731
    w_text = (
        (
            f"Bruttorendite {fmt(br, lambda v: f'{v * 100:.1f} %')}, Cashflow {fmt(cf, lambda v: f'{v:,.0f} €/Monat')}, "
            f"DSCR {fmt(dscr, lambda v: f'{v:.2f}')}"
        )
        .replace(",", "X")
        .replace(".", ",")
        .replace("X", ".")
    )
    zk = c.get("zustand", {})
    klasse, abgeleitet = energieklasse(prop)
    z_teile = [zk.get(akte.zustand) if akte.zustand else None, c.get("energie", {}).get(klasse) if klasse else None]
    z_text = f"Zustand {akte.zustand or 'unbekannt'}, Energieklasse {klasse or 'unbekannt'}" + (
        " (aus Kennwert)" if abgeleitet else ""
    )
    ohne = set(c.get("risiko_ohne_kategorien", []))
    werte = c.get("risiko_werte", {"gut": 100, "neutral": 60, "schlecht": 0})
    bekannt = [b for k, b in risiko_punkte if k not in ohne and b in werte]
    schlecht, gut = bekannt.count("schlecht"), bekannt.count("gut")
    # Anteil statt Abzug je Punkt: viele Einzelhinweise (z. B. je Bauteil) drücken den Wert nicht automatisch auf 0
    r_punkte = sum(float(werte[b]) for b in bekannt) / len(bekannt) if bekannt else None
    kriterien = [
        Kriterium("Wirtschaftlichkeit", _mittel(w_teile), float(g.get("Wirtschaftlichkeit", 40)), w_text),
        Kriterium(
            "Lage",
            lage_punkte,
            float(g.get("Lage", 25)),
            "Standortbewertung (Makro, Mikro, Zukunft)" if lage_punkte is not None else "keine Standortbewertung",
        ),
        Kriterium("Zustand", _mittel(z_teile), float(g.get("Zustand", 15)), z_text),
        Kriterium(
            "Risiken",
            r_punkte,
            float(g.get("Risiken", 20)),
            f"{schlecht} Risiko(s), {gut} Stärke(n), {len(bekannt) - schlecht - gut} neutral aus Stärken & Risiken "
            "(ohne Rendite/Finanzierung)"
            if bekannt
            else "keine Risikoprüfung",
        ),
    ]
    summe = sum(k.gewicht for k in kriterien)
    mit = [k for k in kriterien if k.punkte is not None and k.gewicht > 0]
    gm = sum(k.gewicht for k in mit)
    gesamt = sum(k.punkte * k.gewicht for k in mit if k.punkte is not None) / gm if gm else None
    return Bewertung(gesamt, gm / summe if summe else 0.0, kriterien)


KEINE_DATEN = "keine Daten"


def stufe(punkte: float | None) -> str:
    """Punktzahl als Stufe (gut/mittel/schwach) – die Punkte sind Heuristik, eine Stufe täuscht keine Genauigkeit vor."""
    if punkte is None:
        return KEINE_DATEN
    for grenze, text in sorted(_cfg().get("bewertung", {}).get("stufen_anzeige", []), reverse=True):
        if punkte >= grenze:
            return str(text)
    return "schwach"


def gesamt_mit(b: Bewertung, gewichte: dict[str, float]) -> float | None:
    """Gesamtpunkte derselben Kriterien mit anderen Gewichten (ohne neu zu rechnen)."""
    mit = [(k.punkte, float(gewichte.get(k.name, 0.0))) for k in b.kriterien if k.punkte is not None]
    summe = sum(g for _, g in mit)
    return sum(p * g for p, g in mit) / summe if summe else None


def _rangfolge(bewertungen: dict[str, Bewertung], gewichte: dict[str, float]) -> list[str]:
    werte = {n: gesamt_mit(b, gewichte) for n, b in bewertungen.items()}
    return sorted((n for n, v in werte.items() if v is not None), key=lambda n: -werte[n])  # type: ignore[operator]


@dataclass
class Stabilitaet:
    stabil: bool
    knapp: list[tuple[str, str, float]]  # (vorne, dahinter, Abstand in Punkten)
    kippt: list[str]  # verständliche Sätze, bei welcher Verschiebung sich die Reihenfolge ändert


def empfindlichkeit(bewertungen: dict[str, Bewertung], gewichte: dict[str, float]) -> Stabilitaet:
    """Ändert sich die Reihenfolge, wenn ein Gewicht um ± ``empfindlichkeit_schritt`` verschoben wird?"""
    c = _cfg().get("bewertung", {})
    schritt = float(c.get("empfindlichkeit_schritt", 10))
    knapp_ab = float(c.get("knapp_abstand", 5))
    basis = _rangfolge(bewertungen, gewichte)
    werte = {n: gesamt_mit(bewertungen[n], gewichte) for n in basis}
    knapp = [
        (a, b, werte[a] - werte[b])  # type: ignore[operator]
        for a, b in zip(basis, basis[1:], strict=False)
        if werte[a] - werte[b] < knapp_ab  # type: ignore[operator]
    ]
    kippt: list[str] = []
    for name in gewichte:
        for richtung in (1, -1):
            g = {**gewichte, name: max(0.0, gewichte[name] + richtung * schritt)}
            if g == gewichte or not any(g.values()):
                continue
            neu = _rangfolge(bewertungen, g)
            if neu[:1] != basis[:1]:
                kippt.append(f"{name} {'+' if richtung > 0 else '−'}{schritt:.0f}: {neu[0]} läge vorn statt {basis[0]}")
            elif neu != basis:
                kippt.append(f"{name} {'+' if richtung > 0 else '−'}{schritt:.0f}: Reihenfolge dahinter ändert sich")
    return Stabilitaet(not kippt, knapp, kippt)


# ---------------------------------------------------------------------------
# Beispieldaten (fiktiv, eindeutig gekennzeichnet)
# ---------------------------------------------------------------------------


def _we(
    nr: int,
    qm: float,
    miete: float | None,
    soll: float,
    hg: float | None = None,
    hg_nu: float | None = None,
    zuf: float | None = None,
) -> Unit:
    return Unit(
        bezeichnung=f"WE {nr}",
        wohnflaeche=qm,
        vermietet=miete is not None,
        ist_miete=miete,
        mietart=RentType.KALT,
        soll_miete=soll,
        hausgeld_gesamt=hg,
        hausgeld_nicht_umlagefaehig=hg_nu,
        weg_zufuehrung=zuf,
    )


def beispiel_objekte() -> list[tuple[Property, str, Akte, list[tuple[str, int]]]]:
    """(Objekt, Phase, Akte, Aufgaben (Titel, fällig in Tagen)) – alle Angaben frei erfunden."""
    hinweis = "Fiktive Beispieldaten zum Ausprobieren – keine echten Inserate, Personen oder Preise."
    makler = Kontakt(
        rolle="Makler", name="Beispiel-Makler GmbH (fiktiv)", telefon="0000 000000", email="makler@example.org"
    )
    bank = Kontakt(rolle="Bank", name="Musterbank (fiktiv)", telefon="0000 000001", email="kredit@example.org")
    heute = date.today()

    def tage(n: int) -> str:
        return (heute + timedelta(days=n)).isoformat()

    return [
        (
            Property(
                name=BEISPIEL_PRAEFIX + "ETW Leipzig-Gohlis",
                ort="Leipzig",
                plz="04155",
                bundesland="Sachsen",
                kaufpreis=189_000,
                provision_quote=0.0357,
                baujahr=1910,
                sanierung="2015 saniert",
                energieklasse="C",
                erbbaurecht=False,
                weg_ruecklage_bestand=48_000,
                beschreibung=hinweis,
                units=[_we(1, 62, 590, 680, 260, 95, 45)],
            ),
            "Besichtigung",
            Akte(
                favorit=True,
                zustand="gut",
                objektart="Eigentumswohnung",
                beispiel=True,
                kontakte=[makler],
                notizen=[Notiz(datum=tage(-6), text="Altbau mit Balkon, Treppenhaus frisch gestrichen.")],
                schritte={
                    "Besichtigung": Schritt(
                        verantwortlich="ich + Makler", frist=tage(3), offen="Feuchte im Keller ansehen"
                    )
                },
                preise=[Preis(datum=tage(-30), preis=199_000), Preis(datum=tage(-5), preis=189_000, notiz="gesenkt")],
            ),
            [("Besichtigungstermin bestätigen", 1), ("WEG-Protokolle der letzten 3 Jahre anfordern", 4)],
        ),
        (
            Property(
                name=BEISPIEL_PRAEFIX + "MFH-Paket Chemnitz (6 WE)",
                ort="Chemnitz",
                plz="09130",
                bundesland="Sachsen",
                kaufpreis=280_000,
                provisionsfrei=True,
                baujahr=1928,
                energieklasse="E",
                erbbaurecht=False,
                beschreibung=hinweis,
                units=[
                    _we(i, q, m, s)
                    for i, (q, m, s) in enumerate(
                        [
                            (58, 330, 380),
                            (58, 325, 380),
                            (62, 350, 400),
                            (62, None, 400),
                            (71, 410, 460),
                            (71, 400, 460),
                        ],
                        start=1,
                    )
                ],
            ),
            "Prüfung",
            Akte(
                favorit=True,
                zustand="mittel",
                objektart="Mehrfamilienhaus/Paket",
                beispiel=True,
                kontakte=[makler, bank],
                schritte={
                    "Prüfung": Schritt(verantwortlich="ich", frist=tage(-1), offen="Mieterliste mit Mietbeginn fehlt"),
                    "Finanzierung": Schritt(verantwortlich="Bank", frist=tage(21)),
                },
            ),
            [
                ("Mieterliste mit Mietbeginn und Kaution anfordern", -1),
                ("Dach und Heizung vom Gutachter prüfen lassen", 6),
            ],
        ),
        (
            Property(
                name=BEISPIEL_PRAEFIX + "ETW Magdeburg-Stadtfeld",
                ort="Magdeburg",
                plz="39108",
                bundesland="Sachsen-Anhalt",
                kaufpreis=69_000,
                provision_quote=0.0595,
                baujahr=1965,
                energiekennwert=182,
                renovierung_sofort=12_000,
                beschreibung=hinweis,
                units=[_we(1, 48, 360, 430, 210, 80, 35)],
            ),
            "Neu",
            Akte(
                zustand="renovierungsbedürftig",
                objektart="Eigentumswohnung",
                beispiel=True,
                notizen=[Notiz(datum=tage(-1), text="Bad und Böden laut Exposé erneuerungsbedürftig.")],
            ),
            [],
        ),
        (
            Property(
                name=BEISPIEL_PRAEFIX + "ETW Dortmund-Kreuzviertel",
                ort="Dortmund",
                plz="44139",
                bundesland="Nordrhein-Westfalen",
                kaufpreis=239_000,
                provision_quote=0.0357,
                baujahr=1958,
                energieklasse="D",
                erbbaurecht=False,
                weg_ruecklage_bestand=95_000,
                beschreibung=hinweis,
                units=[_we(1, 71, 690, 780, 310, 120, 55)],
            ),
            "Angebot",
            Akte(
                zustand="gut",
                objektart="Eigentumswohnung",
                beispiel=True,
                kontakte=[makler],
                schritte={
                    "Angebot": Schritt(
                        verantwortlich="ich", frist=tage(2), offen="Angebot 225.000 € mit Finanzierungsvorbehalt"
                    )
                },
            ),
            [("Kaufpreisangebot schriftlich senden", 2)],
        ),
        (
            Property(
                name=BEISPIEL_PRAEFIX + "ETW Halle Paulusviertel (leer)",
                ort="Halle (Saale)",
                plz="06114",
                bundesland="Sachsen-Anhalt",
                kaufpreis=129_000,
                provision_quote=0.0595,
                baujahr=1905,
                beschreibung=hinweis,
                units=[_we(1, 55, None, 520, 230, 85, None)],
            ),
            "Vorauswahl",
            Akte(objektart="Eigentumswohnung", beispiel=True),
            [("Vergleichsmieten für 55 m² im Paulusviertel prüfen", 5)],
        ),
    ]


def beispieldaten_laden(db: Any) -> int:
    """Legt die Beispielobjekte an (ohne Dubletten nach Namen). Gibt die Zahl neu angelegter Objekte zurück."""
    vorhanden = {p["name"] for p in db.list_properties()}
    n = 0
    for prop, phase, akte, aufgaben in beispiel_objekte():
        if prop.name in vorhanden:
            continue
        pid = db.save_property(prop)
        db.set_status(pid, phase)
        if not akte.preise:
            preis_erfassen(akte, prop.kaufpreis)
        akte_speichern(db, pid, akte)
        for titel, tage in aufgaben:
            db.add_task(pid, titel, (date.today() + timedelta(days=tage)).isoformat(), phase, "beispiel")
        n += 1
    return n


def beispieldaten_ids(db: Any) -> list[int]:
    return [
        p["id"]
        for p in db.list_properties()
        if p["name"].startswith(BEISPIEL_PRAEFIX) or akte_laden(db, p["id"]).beispiel
    ]
