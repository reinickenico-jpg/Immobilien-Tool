"""Steuerliche Gestaltungsspielräume bei vermieteten Wohnungen: Rechenhilfe, keine Steuerberatung.

Die einzelnen Bausteine:

- **Kaufpreisaufteilung** Gebäude/Boden über den Bodenwert (Bodenrichtwert × Grundstücksanteil).
- **AfA-Varianten**, jeweils mit Prüfung der Voraussetzungen: regulär nach § 7 Abs. 4 EStG, kürzere
  Restnutzungsdauer per Gutachten, degressiv nach § 7 Abs. 5a EStG, Denkmal nach § 7i EStG.
- **15-%-Grenze** für anschaffungsnahe Herstellungskosten (§ 6 Abs. 1 Nr. 1a EStG). Zeigt, welcher Spielraum
  noch bleibt.
- **Verlustvortrag** nach § 10d EStG, einschließlich Mindestbesteuerung.
- **Finanzierungsnebenkosten**, zum Beispiel für die Grundschuld. Sie sind sofort abziehbare Werbungskosten und
  gehören nicht in die AfA-Basis.
- **Vereinfachter Vergleich** privat gegen vermögensverwaltende GmbH.

Die Parameter stehen in ``config/defaults.json → steueroptimierung``. Die Logik kommt ohne Streamlit aus.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from pydantic import BaseModel

from .config import load_defaults
from .models import Property, TaxProfile
from .tax import afa_satz, gesamtsteuer, grenzsteuersatz, zve_schaetzung


def _p(x: float, stellen: int = 1) -> str:
    """0.0333 → „3,33 %“ (deutsche Schreibweise)."""
    return f"{x * 100:.{stellen}f}".replace(".", ",") + " %"


def _e(x: float) -> str:
    return f"{x:,.0f}".replace(",", ".") + " €"


GRUNDLAGE = "Modellrechnung, keine Steuerberatung – Gestaltung vor dem Kauf mit Steuerberater abstimmen."


def einstellungen() -> dict:
    return load_defaults().get("steueroptimierung", {})


class SteuerEingaben(BaseModel):
    """Eingaben je Objekt (gespeichert unter ``steuer:<id>``). Leer bedeutet unbekannt, nicht 0."""

    rnd_gutachten_jahre: int | None = None  # Restnutzungsdauer laut Gutachten
    baubeginn: date | None = None  # für die degressive AfA (Bauantrag/Baubeginn)
    erwerb_im_fertigstellungsjahr: bool = False
    denkmal_bescheinigung: bool = False
    denkmal_massnahmen: float | None = None  # begünstigte Modernisierungskosten nach Kaufvertrag
    finanzierungsnebenkosten: float | None = None  # Grundschuld (Notar + Grundbuch), in den Erwerbskosten enthalten
    erhaltung_geplant_3j: float | None = None  # weitere geplante Erhaltung in den ersten 3 Jahren (brutto)


# --- Kaufpreisaufteilung -------------------------------------------------------


@dataclass
class Aufteilung:
    gebaeudeanteil: float | None
    bodenwert: float | None
    gebaeudeanteil_profil: float
    afa_basis_profil: float | None
    afa_basis_boden: float | None
    hinweise: list[str] = field(default_factory=list)

    @property
    def mehr_afa_basis(self) -> float | None:
        if self.afa_basis_boden is None or self.afa_basis_profil is None:
            return None
        return self.afa_basis_boden - self.afa_basis_profil


def kaufpreisaufteilung(
    kaufpreis: float | None,
    anschaffungskosten: float | None,
    inventar: float | None,
    bodenwert: float | None,
    gebaeudeanteil_profil: float,
) -> Aufteilung:
    """Restwertmethode: Gebäudeanteil = 1 − Bodenwert / (Kaufpreis − Inventar). Nebenkosten anteilig."""
    inv = inventar or 0.0
    hinweise: list[str] = []
    basis_profil = gebaeudeanteil_profil * (anschaffungskosten - inv) if anschaffungskosten is not None else None
    anteil = basis_boden = None
    if bodenwert is None:
        hinweise.append(
            "Bodenrichtwert und Grundstücksanteil fehlen (Reiter „Marktwert“) – Aufteilung nicht berechnet."
        )
    elif not kaufpreis or kaufpreis - inv <= 0:
        hinweise.append("Kaufpreis fehlt – Aufteilung nicht berechnet.")
    elif bodenwert >= kaufpreis - inv:
        hinweise.append("Bodenwert ≥ Kaufpreis – Eingaben prüfen (Grundstücksanteil = MEA × Grundstücksfläche?).")
    else:
        anteil = 1 - bodenwert / (kaufpreis - inv)
        if anschaffungskosten is not None:
            basis_boden = anteil * (anschaffungskosten - inv)
    hinweise.append(
        "Das Finanzamt prüft die Aufteilung oft mit der BMF-Arbeitshilfe (Sachwertverhältnis); eine Aufteilung im "
        "Kaufvertrag ist grundsätzlich maßgeblich, wenn sie die Werte nicht wirtschaftlich unhaltbar verschiebt."
    )
    return Aufteilung(anteil, bodenwert, gebaeudeanteil_profil, basis_profil, basis_boden, hinweise)


# --- AfA-Varianten ---------------------------------------------------------------


@dataclass
class AfaVariante:
    name: str
    rechtsgrundlage: str
    zulaessig: bool
    voraussetzung: str
    afa_jahre: list[float]  # AfA je Jahr im Vergleichszeitraum
    hinweis: str = ""

    @property
    def jahr1(self) -> float:
        return self.afa_jahre[0] if self.afa_jahre else 0.0

    @property
    def summe(self) -> float:
        return sum(self.afa_jahre)


def _linear(basis: float, satz: float, jahre: int) -> list[float]:
    rest, out = basis, []
    for _ in range(jahre):
        a = min(basis * satz, max(rest, 0.0))
        rest -= a
        out.append(a)
    return out


def _degressiv(basis: float, satz: float, jahre: int) -> list[float]:
    rest, out = basis, []
    for _ in range(jahre):
        a = rest * satz
        rest -= a
        out.append(a)
    return out


def afa_varianten(
    prop: Property,
    afa_basis: float | None,
    e: SteuerEingaben,
    cfg: dict | None = None,
    jahre: int | None = None,
) -> list[AfaVariante]:
    """Alle Varianten mit Voraussetzungsprüfung. Unzulässige Varianten bleiben sichtbar, werden aber nicht gerechnet."""
    c = cfg if cfg is not None else einstellungen()
    n = jahre or int(c.get("vergleich_jahre", 10))
    if afa_basis is None or afa_basis <= 0:
        return []
    satz, text = afa_satz(prop.baujahr)
    out = [
        AfaVariante(
            "Regulär linear",
            "§ 7 Abs. 4 EStG",
            True,
            text,
            _linear(afa_basis, satz, n),
        )
    ]

    rnd = e.rnd_gutachten_jahre
    if rnd and rnd > 0 and 1 / rnd > satz:
        out.append(
            AfaVariante(
                f"Kürzere Restnutzungsdauer ({rnd} J. → {_p(1 / rnd, 2)})",
                "§ 7 Abs. 4 Satz 2 EStG",
                True,
                "Gutachten eines Sachverständigen liegt vor bzw. ist beauftragt.",
                _linear(afa_basis, 1 / rnd, n),
                f"Gutachten kostet ca. {_e(c.get('rnd_gutachten_kosten', 0))} (Annahme, als Werbungskosten "
                "abziehbar). Das Finanzamt kann das Gutachten prüfen – Anerkennung nicht garantiert.",
            )
        )
    else:
        warum = (
            "kein Gutachten eingetragen"
            if not rnd
            else f"Restnutzungsdauer {rnd} J. ergibt keinen höheren Satz als {_p(satz)}"
        )
        out.append(
            AfaVariante(
                "Kürzere Restnutzungsdauer",
                "§ 7 Abs. 4 Satz 2 EStG",
                False,
                f"Nicht gerechnet – {warum}. Lohnt sich vor allem bei älteren, wenig sanierten Gebäuden.",
                [],
            )
        )

    dg = c.get("degressiv", {})
    von = date.fromisoformat(dg.get("baubeginn_von", "2023-10-01"))
    bis = date.fromisoformat(dg.get("baubeginn_bis", "2029-09-30"))
    fehlt = []
    if not e.baubeginn:
        fehlt.append("Baubeginn unbekannt")
    elif not von <= e.baubeginn <= bis:
        fehlt.append(f"Baubeginn außerhalb {von:%m/%Y}–{bis:%m/%Y}")
    if not e.erwerb_im_fertigstellungsjahr:
        fehlt.append("Erwerb nicht bis Ende des Fertigstellungsjahres")
    ok = not fehlt
    out.append(
        AfaVariante(
            f"Degressiv {_p(dg.get('satz', 0.05), 0)}",
            "§ 7 Abs. 5a EStG",
            ok,
            "Neubau-Wohngebäude, Baubeginn im begünstigten Zeitraum, Erwerb bis Ende des Fertigstellungsjahres."
            if ok
            else "Nicht zulässig – " + "; ".join(fehlt) + ".",
            _degressiv(afa_basis, dg.get("satz", 0.05), n) if ok else [],
            "Wechsel zur linearen AfA später möglich (lohnt, sobald linear höher ist)." if ok else "",
        )
    )

    dk = c.get("denkmal", {})
    if e.denkmal_bescheinigung and e.denkmal_massnahmen:
        m = e.denkmal_massnahmen
        j1, j2 = int(dk.get("jahre_1", 8)), int(dk.get("jahre_2", 4))
        sonder = [m * dk.get("satz_1", 0.09)] * j1 + [m * dk.get("satz_2", 0.07)] * j2
        sonder = (sonder + [0.0] * n)[:n]
        regular = _linear(afa_basis, satz, n)
        out.append(
            AfaVariante(
                "Denkmal-AfA (zusätzlich)",
                "§ 7i EStG",
                True,
                "Bescheinigung der Denkmalbehörde für Maßnahmen nach Abschluss des Kaufvertrags liegt vor.",
                [a + b for a, b in zip(regular, sonder, strict=True)],
                f"Regulär auf Altbausubstanz plus {_p(dk.get('satz_1', 0.09), 0)} × {j1} J. und "
                f"{_p(dk.get('satz_2', 0.07), 0)} × {j2} J. auf {_e(m)} begünstigte Maßnahmen.",
            )
        )
    else:
        out.append(
            AfaVariante(
                "Denkmal-AfA",
                "§ 7i EStG",
                False,
                "Nicht gerechnet – Bescheinigung und Betrag der begünstigten Maßnahmen fehlen. Denkmalschutz allein "
                "begründet keine Sonder-AfA.",
                [],
            )
        )
    return out


# --- 15-%-Grenze -------------------------------------------------------------------


@dataclass
class Anschaffungsnah:
    grenze_netto: float
    grenze_brutto: float
    verbraucht_brutto: float
    spielraum_brutto: float
    ueberschritten: bool
    hinweis: str


def anschaffungsnah(
    afa_basis: float | None, renovierung: float, weitere: float | None, cfg: dict | None = None
) -> Anschaffungsnah | None:
    """Wie viel Erhaltung in den ersten 3 Jahren noch sofort abziehbar bleibt (Grenze 15 % netto)."""
    if afa_basis is None or afa_basis <= 0:
        return None
    c = cfg if cfg is not None else einstellungen()
    netto = afa_basis * c.get("anschaffungsnah_quote", 0.15)
    brutto = netto * (1 + c.get("umsatzsteuer", 0.19))
    verbraucht = renovierung + (weitere or 0.0)
    ueber = verbraucht > brutto
    hinweis = (
        "Grenze überschritten: alle Maßnahmen der 3 Jahre werden aktiviert und nur über die AfA abgeschrieben."
        if ueber
        else "Schönheitsreparaturen zählen mit; laufende jährliche Erhaltung (z. B. Wartung) zählt nicht. "
        "Größere Maßnahmen nach Ablauf der 3 Jahre bleiben sofort abziehbar."
    )
    return Anschaffungsnah(netto, brutto, verbraucht, max(brutto - verbraucht, 0.0), ueber, hinweis)


# --- Verlustvortrag ----------------------------------------------------------------


def _quote(kalenderjahr: int, vv: dict) -> float:
    return vv.get("quote_bis_2027", 0.70) if kalenderjahr <= 2027 else vv.get("quote_ab_2028", 0.60)


def verlust_verrechnen(
    zve: float, ergebnis: float, vortrag: float, kalenderjahr: int, cfg: dict | None = None
) -> tuple[float, float, float]:
    """(zvE nach Verrechnung, neuer Vortrag, im Jahr genutzter Vortrag) nach § 10d EStG.

    Verluste aus V+V werden zuerst im selben Jahr mit anderen Einkünften verrechnet. Was dann noch übrig bleibt,
    wird vorgetragen. Der Vortrag mindert spätere Gewinne bis zum Sockelbetrag voll, darüber nur zur Quote
    (Mindestbesteuerung).
    """
    c = cfg if cfg is not None else einstellungen()
    vv = c.get("verlustvortrag", {})
    summe = zve + ergebnis
    if summe < 0:
        return 0.0, vortrag - summe, 0.0
    sockel = vv.get("sockel", 1_000_000)
    max_abzug = min(summe, sockel) + _quote(kalenderjahr, vv) * max(summe - sockel, 0.0)
    abzug = min(vortrag, max_abzug)
    return summe - abzug, vortrag - abzug, abzug


def verlustvortrag_verlauf(
    ergebnisse: list[float], profil: TaxProfile, startjahr: int, cfg: dict | None = None
) -> list[dict] | None:
    """Jahr für Jahr Steuerwirkung mit Verlustvortrag; zvE ohne Immobilie konstant laut Profil."""
    zve = zve_schaetzung(profil)
    if zve is None:
        return None
    vortrag = 0.0
    out = []
    steuer_ohne = gesamtsteuer(zve, profil)["gesamt"]
    for i, erg in enumerate(ergebnisse):
        zve_eff, vortrag, genutzt = verlust_verrechnen(zve, erg, vortrag, startjahr + i, cfg)
        ohne_vortrag = steuer_ohne - gesamtsteuer(max(zve + erg, 0.0), profil)["gesamt"]
        mit = steuer_ohne - gesamtsteuer(zve_eff, profil)["gesamt"]
        out.append(
            {
                "jahr": i + 1,
                "kalenderjahr": startjahr + i,
                "steuerergebnis": erg,
                "vortrag_genutzt": genutzt,
                "vortrag_ende": vortrag,
                "wirkung_ohne_vortrag": ohne_vortrag,
                "wirkung_mit_vortrag": mit,
            }
        )
    return out


# --- Finanzierungsnebenkosten --------------------------------------------------------


@dataclass
class Finanzierungskosten:
    betrag: float
    abzug_jahr1: float
    afa_minderung_jahr: float
    steuervorteil_jahr1: float
    hinweis: str


def finanzierungsnebenkosten(
    betrag: float | None, gebaeudeanteil: float, afa_satz_: float, steuersatz: float
) -> Finanzierungskosten | None:
    """Grundschuldkosten sind sofort abziehbar. Das Tool rechnet die Notarkosten pauschal in die Anschaffungskosten ein."""
    if not betrag:
        return None
    afa_minus = betrag * gebaeudeanteil * afa_satz_
    return Finanzierungskosten(
        betrag,
        betrag,
        afa_minus,
        (betrag - afa_minus) * steuersatz,
        "Notar- und Grundbuchkosten der Grundschuld getrennt von denen des Kaufs abrechnen lassen und als "
        "Werbungskosten im Jahr der Zahlung ansetzen (nicht über die AfA). Bankgebühren und Bereitstellungszinsen "
        "aus *Finanzierung* zieht das Tool bereits im ersten Jahr ab; ein Disagio im marktüblichen Rahmen ebenfalls "
        "sofort abziehbar.",
    )


# --- Privat vs. GmbH -----------------------------------------------------------------


@dataclass
class GmbhVergleich:
    steuer_privat_laufend: float  # + = Steuerlast, − = Erstattung (Summe über Zeitraum)
    steuer_gmbh_laufend: float
    kosten_gmbh: float
    verlust_gmbh_ende: float  # in der GmbH gefangene Verluste (nur dort vortragbar)
    steuer_privat_verkauf: float
    steuer_gmbh_verkauf: float  # KSt auf Gewinn, ohne Ausschüttung
    steuer_ausschuettung: float  # wenn der Erlös an den Gesellschafter ausgezahlt wird
    vorteil_gmbh: float  # + = GmbH günstiger (Thesaurierung), ohne Ausschüttung
    vorteil_gmbh_mit_ausschuettung: float
    hinweise: list[str] = field(default_factory=list)


def privat_vs_gmbh(
    ergebnisse: list[float],
    steuersatz_privat: float,
    gewinn_verkauf: float | None = None,
    verkauf_steuerfrei_privat: bool = True,
    cfg: dict | None = None,
) -> GmbhVergleich:
    """Stark vereinfachter Vergleich: gleiche Einkünfte, privat zum Grenzsteuersatz, GmbH mit erweiterter Kürzung."""
    c = cfg if cfg is not None else einstellungen()
    g = c.get("gmbh", {})
    kst = g.get("koerperschaftsteuer_soli", 0.15825)
    abg = g.get("ausschuettung_abgeltung", 0.26375)
    kosten = g.get("gruendung", 0.0) + g.get("kosten_jahr", 0.0) * len(ergebnisse)

    privat = sum(e * steuersatz_privat for e in ergebnisse)
    vortrag = gmbh = 0.0
    for i, e in enumerate(ergebnisse):
        e_g = e - g.get("kosten_jahr", 0.0) - (g.get("gruendung", 0.0) if i == 0 else 0.0)
        if e_g < 0:
            vortrag -= e_g
            continue
        abzug = min(vortrag, e_g)
        vortrag -= abzug
        gmbh += (e_g - abzug) * kst

    gv = gewinn_verkauf or 0.0
    st_priv_vk = 0.0 if verkauf_steuerfrei_privat else max(gv, 0.0) * steuersatz_privat
    gv_g = max(gv - vortrag, 0.0)
    st_gmbh_vk = gv_g * kst
    rest_vortrag = max(vortrag - max(gv, 0.0), 0.0)
    ausschuettung = max(gv - st_gmbh_vk, 0.0) * abg

    ohne = (privat + st_priv_vk) - (gmbh + st_gmbh_vk + kosten)
    hinweise = [
        "GmbH nur mit „erweiterter Kürzung“ ohne Gewerbesteuer – Voraussetzung: ausschließlich eigener Grundbesitz, "
        "kein gewerblicher Grundstückshandel.",
        "Verluste der GmbH mindern nicht die private Steuer (keine Erstattung); sie bleiben in der GmbH.",
        "Verkauf aus der GmbH ist immer steuerpflichtig – die 10-Jahres-Frist gilt nur privat.",
        "Einbringung bestehender Objekte löst i. d. R. Grunderwerbsteuer und ggf. private Veräußerungssteuer aus.",
        "Körperschaftsteuersatz sinkt laut Gesetzesplan ab 2028 schrittweise – hier konstant gerechnet.",
        "Kosten (Gründung, Buchhaltung, Jahresabschluss) sind Annahmen aus der Konfiguration.",
    ]
    return GmbhVergleich(
        steuer_privat_laufend=privat,
        steuer_gmbh_laufend=gmbh,
        kosten_gmbh=kosten,
        verlust_gmbh_ende=rest_vortrag,
        steuer_privat_verkauf=st_priv_vk,
        steuer_gmbh_verkauf=st_gmbh_vk,
        steuer_ausschuettung=ausschuettung,
        vorteil_gmbh=ohne,
        vorteil_gmbh_mit_ausschuettung=ohne - ausschuettung,
        hinweise=hinweise,
    )


def steuersatz_profil(profil: TaxProfile) -> float:
    """Grenzsteuersatz laut Profil (progressiv, wenn ein zvE vorliegt, sonst der vereinfachte Satz)."""
    if profil.methode == "progressiv":
        zve = zve_schaetzung(profil)
        if zve is not None:
            return grenzsteuersatz(zve, profil)
    return profil.grenzsteuersatz_vereinfacht
