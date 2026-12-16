"""Objekt-Dashboard (Teil 2 der Anforderungen): sechs Kennzahlen oben, darunter Zusammenfassungen zu Finanzierung,
Einnahmen und Ausgaben, Rendite, Lage und Risiko sowie die Daten für die Diagramme.

Ohne Streamlit, damit testbar. Alle Werte kommen aus der vorhandenen Rechnung (``pipeline.run``); hier wird nichts
neu gerechnet, nur zusammengestellt. Fehlende Werte bleiben ``None`` und werden als „fehlt“ angezeigt, nie als 0.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import datetime

from . import cockpit
from .finance import AcquisitionCosts, FinanceResult
from .formatting import eur, num, pct
from .kennzahlen import eigenkapitalrendite_jahr1
from .marktwert import TRANSAKTION, MarktwertEingaben
from .models import Property, UnitType
from .pipeline import FullAnalysis
from .tax import TaxResult

FEHLT = "fehlt"


@dataclass(frozen=True)
class Kachel:
    titel: str
    wert: str  # fertig formatiert
    glossar: str | None = None  # Name in glossar.py für das Info-Symbol
    ampel: str | None = None  # Schlüssel in config/defaults.json → ampel
    rohwert: float | None = None  # für die Ampel
    zusatz: str = ""


@dataclass(frozen=True)
class Zeile:
    titel: str
    wert: str
    glossar: str | None = None


@dataclass(frozen=True)
class LageVergleich:
    """Vergleichswerte für die Lage-Kachel – nur, was erfasst oder abgerufen ist (nie geschätzt)."""

    miete_umfeld_qm: float | None = None  # Zensus 2022, Bestandsmiete im Umfeld
    miete_region_qm: float | None = None  # Zensus 2022, Bestandsmiete in der Region
    mietspiegel_qm: float | None = None  # ortsübliche Vergleichsmiete (Eingabe unter Marktwert)
    preis_qm: float | None = None  # Median der erfassten Vergleichspreise
    preis_art: str = ""  # „Kaufpreise“ oder „Angebote“
    preis_anzahl: int = 0
    abgleich_stand: str | None = None  # Zeitpunkt des letzten Live-Abgleichs (ISO)


def lage_vergleich(
    zensus: dict | None, eingaben: MarktwertEingaben | None, abgleich_stand: str | None
) -> LageVergleich:
    """Vergleichswerte aus Zensus-Umfeld, Mietspiegel und erfassten Vergleichspreisen (Kaufpreise vor Angeboten)."""
    z = zensus or {}
    e = eingaben or MarktwertEingaben()
    trans = [v.preis_qm for v in e.vergleiche if v.art == TRANSAKTION]
    basis, art = (trans, "Kaufpreise") if trans else ([v.preis_qm for v in e.vergleiche], "Angebote")
    return LageVergleich(
        miete_umfeld_qm=(z.get("miete_mikro") or {}).get("wert"),
        miete_region_qm=(z.get("miete_makro") or {}).get("wert"),
        mietspiegel_qm=e.mietspiegel_qm,
        preis_qm=statistics.median(basis) if basis else None,
        preis_art=art if basis else "",
        preis_anzahl=len(basis),
        abgleich_stand=abgleich_stand,
    )


def _abweichung(eigen: float | None, vergleich: float) -> str:
    if eigen is None or vergleich <= 0:
        return ""
    return f" ({(eigen / vergleich - 1) * 100:+.0f} %)".replace("-", "−")


def _vergleichstext(eigen: float | None, werte: list[tuple[str, float | None]], stellen: int) -> str:
    teile = [f"{name} {eur(w, stellen)}{_abweichung(eigen, w)}" for name, w in werte if w is not None]
    return " · ".join(teile) if teile else "keiner erfasst"


def objektart(prop: Property) -> str:
    """Kurzbeschreibung aus den Einheiten, z. B. „Wohnungspaket · 4 Wohnungen, 1 Stellplatz“."""
    if not prop.units:
        return "Einheiten fehlen"
    wohnungen = sum(1 for u in prop.units if u.typ == UnitType.WOHNUNG)
    andere = len(prop.units) - wohnungen
    art = "Eigentumswohnung" if wohnungen == 1 and not andere else "Wohnungspaket" if wohnungen > 1 else "Objekt"
    teile = [f"{wohnungen} Wohnung{'en' if wohnungen != 1 else ''}"] if wohnungen else []
    if andere:
        teile.append(f"{andere} weitere Einheit{'en' if andere != 1 else ''}")
    return f"{art} · {', '.join(teile)}"


def adresse(prop: Property) -> str:
    teile = [prop.adresse, " ".join(x for x in (prop.plz, prop.ort) if x)]
    return ", ".join(t for t in teile if t) or "Adresse fehlt"


def kopf_kacheln(A: FullAnalysis) -> list[Kachel]:
    """Die sechs Kennzahlen oben: Objekt, Kaufpreis, Gesamtinvestition, Cashflow, Nettomietrendite, Eigenkapital."""
    f, t = A.fin, A.tax
    kz = cockpit.kennzahlen(A.prop, f)
    return [
        Kachel("Objekt", objektart(A.prop), zusatz=adresse(A.prop)),
        Kachel("Kaufpreis", eur(f.kosten.kaufpreis, 0, FEHLT), zusatz=f"Faktor {num(f.kaufpreisfaktor, 1)}"),
        Kachel(
            "Gesamtinvestition",
            eur(kz["gesamtinvestition"], 0, FEHLT),
            "Gesamtinvestition",
            zusatz=f"davon Nebenkosten {eur(f.kosten.nebenkosten, 0, FEHLT)}",
        ),
        Kachel(
            "Cashflow / Monat",
            eur(f.cf_vor_steuern_monat, 0, FEHLT),
            "Cashflow monatlich (nach Finanzierung)",
            "cf_nach_steuern_monat",
            t.cf_nach_steuern_monat,
            f"nach Steuern {eur(t.cf_nach_steuern_monat, 0, FEHLT)}",
        ),
        Kachel(
            "Nettomietrendite",
            pct(f.nettorendite_nach_ruecklagen, 2, FEHLT),
            "Nettomietrendite",
            "nettorendite_nach_ruecklagen",
            f.nettorendite_nach_ruecklagen,
            f"brutto {pct(f.bruttorendite)}",
        ),
        Kachel(
            "Eigenkapitalbedarf",
            eur(kz["eigenkapitalbedarf"], 0, FEHLT),
            "Eigenkapitalbedarf",
            zusatz=f"Darlehen {eur(kz['darlehen'], 0, FEHLT)}",
        ),
    ]


def nebenkosten_teile(k: AcquisitionCosts) -> tuple[list[tuple[str, float]], list[str]]:
    """Zusammensetzung der Kaufnebenkosten: (bekannte Teile > 0, fehlende Teile). Fehlende Teile nie als 0 zeigen."""
    teile: list[tuple[str, float | None]] = [("Grunderwerbsteuer", k.grest)]
    if k.notar is not None and k.grundbuch is not None:
        teile += [("Notar", k.notar), ("Grundbuch", k.grundbuch)]
    else:
        teile.append(("Notar und Grundbuch", k.notar_grundbuch))
    teile.append(("Maklerprovision", None if k.provision_status == "unbekannt" else k.provision))
    teile.append(("Weitere Erwerbskosten", k.weitere))
    bekannt = [(n, float(w)) for n, w in teile if w is not None and w > 0]
    fehlend = [n for n, w in teile if w is None]
    return bekannt, fehlend


def gesamtinvestition_teile(f: FinanceResult) -> tuple[list[tuple[str, float]], list[str]]:
    """Zusammensetzung der Gesamtinvestition: Kaufpreis, Kaufnebenkosten, Renovierung (anfängliche Investitionen) und
    einmalige Finanzierungskosten. Teile mit 0 € entfallen; unbekannte Teile kommen in die zweite Liste (nie als 0)."""
    teile = [
        ("Kaufpreis", f.kosten.kaufpreis),
        ("Kaufnebenkosten", f.kosten.nebenkosten),
        ("Renovierung / anfängliche Investitionen", f.renovierung),
        ("Finanzierungskosten (einmalig)", f.finanzierungskosten_einmalig),
    ]
    bekannt = [(n, float(w)) for n, w in teile if w is not None and w > 0]
    fehlend = [n for n, w in teile if w is None]
    return bekannt, fehlend


def finanzierungsstruktur(f: FinanceResult) -> tuple[list[tuple[str, float]], str]:
    """Woher das Geld kommt: Hauptdarlehen, zweites Darlehen, Eigenkapital (Summe = Gesamtinvestition).

    Zweiter Wert: Hinweis, warum das Diagramm fehlt oder unvollständig ist (leer = vollständig)."""
    if f.darlehen is None:
        return [], "Darlehen nicht bestimmbar – Kaufpreis oder Erwerbskosten fehlen."
    teile = [("Hauptdarlehen", f.darlehen), ("Weiteres Darlehen", f.darlehen2), ("Eigenkapital", f.eigenkapital)]
    hinweis = "" if f.eigenkapital >= 0 else "Eigenkapital rechnerisch negativ – im Diagramm nicht darstellbar."
    return [(n, float(w)) for n, w in teile if w > 0], hinweis


def einnahmen_ausgaben(
    f: FinanceResult, t: TaxResult | None = None
) -> tuple[list[tuple[str, float | None]], list[tuple[str, float | None]]]:
    """Monatliche Einnahmen und Ausgaben im ersten Jahr (Ausgaben positiv). Zins und Tilgung getrennt, weil Tilgung
    Vermögen aufbaut; zusammen ergeben sie die Rate. Mit ``t`` kommt die Steuerwirkung dazu: Mehrsteuer als Ausgabe,
    Erstattung als Einnahme – Einnahmen − Ausgaben ergeben dann den Cashflow nach Steuern (laufend, ohne die
    einmalige Wirkung sofort abziehbarer Renovierung)."""
    b = f.betrieb
    ausfall = f.miete.R - f.effektive_miete if f.miete.R is not None and f.effektive_miete is not None else None
    zins = f.zinsen_jahr1 / 12 if f.zinsen_jahr1 is not None else None
    tilgung = (f.tilgung_jahr1 - f.sondertilgung_jahr1) / 12 if f.tilgung_jahr1 is not None else None  # planmäßig
    einnahmen: list[tuple[str, float | None]] = [("Kaltmiete (IST)", f.miete.R)]
    ausgaben: list[tuple[str, float | None]] = [
        ("Mietausfall-Reserve", ausfall),
        ("Hausgeld nicht umlagefähig", b.H - b.W),
        ("WEG-Rücklage", b.W),
        ("Verwaltung", b.M),
        ("Leerstandskosten", b.U),
        ("Sonstige Kosten", b.S),
        ("Private Rücklage", b.F),
        ("Zinsen", zins),
        ("Tilgung", tilgung),
    ]
    if t is not None:
        # laufende Wirkung wie im Cashflow nach Steuern: einmaliger Erhaltungsaufwand des Jahres 1 zählt nicht
        w = None if t.steuerwirkung_jahr is None else t.steuerwirkung_jahr - t.steuerwirkung_einmalig
        if w is None:
            ausgaben.append(("Steuern", None))
        elif w > 0:
            einnahmen.append(("Steuererstattung", w / 12))
        else:
            ausgaben.append(("Steuern", -w / 12))
    return einnahmen, ausgaben


def zusammenfassung(A: FullAnalysis, vergleich: LageVergleich | None = None) -> dict[str, list[Zeile]]:
    """Kurzfassung je Thema; Details stehen in den jeweiligen Bereichen der Analyse.

    ``vergleich``: Vergleichswerte für Miete und Preis je m²; Abweichung in Klammern (eigener Wert ÷ Vergleich − 1)."""
    f, t, kz = A.fin, A.tax, A.projection.get("kennzahlen", {})
    v = vergleich or LageVergleich()
    stand = f"{datetime.fromisoformat(v.abgleich_stand):%d.%m.%Y}" if v.abgleich_stand else "noch nicht abgefragt"
    zinsbindung = A.ass.financing.zinsbindung_jahre
    lage = A.lage
    fehler = sum(1 for b in A.befunde if b.get("schwere") == "fehler")
    return {
        "Finanzierung": [
            Zeile("Darlehen", eur(_schulden(f), 0, FEHLT)),
            Zeile("Finanzierungsquote", pct(f.finanzierungsquote, 1, FEHLT)),
            Zeile("Rate / Monat", eur(f.rate, 0, FEHLT), "Kreditrate"),
            Zeile(f"Restschuld nach {zinsbindung} Jahren", eur(f.restschuld_zinsbindung, 0, FEHLT)),
            Zeile("DSCR", num(f.dscr_vor), "Schuldendienstdeckungsgrad (DSCR)"),
        ],
        "Einnahmen & Ausgaben": [
            Zeile("Kaltmiete / Monat", eur(f.miete.R, 0, FEHLT)),
            Zeile("Bewirtschaftung / Monat", eur(_bewirtschaftung(f), 0, FEHLT)),
            Zeile("NOI / Monat", eur(f.noi_monat, 0, FEHLT), "Operatives Nettoergebnis (NOI)"),
            Zeile("Rate / Monat", eur(f.rate, 0, FEHLT), "Kreditrate"),
            Zeile("Cashflow nach Steuern", eur(t.cf_nach_steuern_monat, 0, FEHLT), "Cashflow nach Steuern"),
        ],
        "Rendite": [
            Zeile("Bruttomietrendite", pct(f.bruttorendite, 2, FEHLT), "Bruttomietrendite"),
            Zeile("Nettomietrendite", pct(f.nettorendite_nach_ruecklagen, 2, FEHLT), "Nettomietrendite"),
            Zeile("Eigenkapitalrendite Jahr 1", pct(f.coc, 1, "nicht definiert"), "Cash-on-Cash-Return"),
            Zeile(
                "IRR (Eigenkapital)",
                pct(kz.get("eigenkapitalrendite_irr"), 1, "nicht definiert"),
                "Interner Zinsfuß (IRR)",
            ),
            Zeile("Kaufpreisfaktor", num(f.kaufpreisfaktor, 1), "Kaufpreisfaktor"),
        ],
        "Lage": [
            Zeile("Ort", ", ".join(x for x in (A.prop.ort, A.prop.bundesland) if x) or FEHLT),
            Zeile(
                "Lage-Punkte",
                FEHLT
                if lage is None or lage.gesamt is None
                else f"{num(lage.gesamt, 0)} von {lage.erreichbar}" + (" (vorläufig)" if lage.vorlaeufig else ""),
            ),
            Zeile("Hochwasser", A.hochwasser_stufe or "nicht abgefragt"),
            Zeile("Live-Abgleich vom", stand),
            Zeile("Miete / m²", eur(f.miete_je_qm, 2, FEHLT)),
            Zeile(
                "Vergleich Miete",
                _vergleichstext(
                    f.miete_je_qm,
                    [
                        ("Zensus Umfeld", v.miete_umfeld_qm),
                        ("Zensus Region", v.miete_region_qm),
                        ("Mietspiegel", v.mietspiegel_qm),
                    ],
                    2,
                ),
            ),
            Zeile("Preis / m²", eur(f.preis_je_qm, 0, FEHLT)),
            Zeile(
                "Vergleich Preis",
                _vergleichstext(
                    f.preis_je_qm,
                    [(f"Median {v.preis_anzahl} {v.preis_art}", v.preis_qm)],
                    0,
                ),
            ),
        ],
        "Risiko": [
            Zeile("Erkannte Risiken", str(len(A.risiken))),
            Zeile("Plausibilitätsfehler", str(fehler)),
            Zeile("Gesamtnote (1–5)", num(A.bewertung.durchschnitt, 1)),
            Zeile(
                "Break-even-Kaufpreis",
                eur(A.strategie.get("break_even_preis"), 0, "kein positiver"),
                "Break-even-Kaufpreis",
            ),
        ],
    }


RISIKO_KURZ_ZEICHEN = 110  # Risiken in der Kachel gekürzt; voller Text unter „Risiken → Stärken & Risiken“


def risiken_kurz(risiken: list[str], max_zeichen: int = RISIKO_KURZ_ZEICHEN) -> list[str]:
    """Risiken für die Kachel: erster Satz, notfalls gekürzt – damit man sieht, *welche* es sind."""
    out = []
    for r in risiken:
        satz = r.split(". ")[0].rstrip(".")
        out.append(satz if len(satz) <= max_zeichen else satz[: max_zeichen - 1].rstrip() + "…")
    return out


def _bewirtschaftung(f: FinanceResult) -> float | None:
    """Nicht umlagefähige Kosten, Verwaltung, Leerstand, Sonstiges und private Rücklage je Monat."""
    b = f.betrieb
    if b.F is None:
        return None
    return b.H + b.M + b.U + b.S + b.F


# --- Investoren-Kennzahlen (Dashboard, gruppiert) ------------------------------------------------------------------
# Herkunft je Wert: belegte Eingabe, daraus berechnet oder Prognose mit Annahmen (Anforderung: Ist und Prognose trennen)
IST, BERECHNET, PROGNOSE = "IST-Daten", "berechnet", "Prognose"


@dataclass(frozen=True)
class Kennwert:
    titel: str
    wert: float | None
    einheit: str  # "eur" | "pct"
    zeitraum: str  # z. B. „€ / Monat · vor Steuern“ – steht immer am Wert
    herkunft: str  # IST / BERECHNET / PROGNOSE
    grundlage: str  # Rechenweg mit den eingesetzten Zahlen
    glossar: str | None = None
    wichtig: bool = False  # Kernkennzahl (hervorgehoben)
    vorzeichen: bool = False  # positiv/negativ farbig kennzeichnen (Cashflow)
    ampel: str | None = None  # Schlüssel in config/defaults.json → ampel (Statuszeichen am Titel)

    @property
    def text(self) -> str:
        if self.einheit == "pct":
            return pct(self.wert, 2, FEHLT)
        return eur(self.wert, 0, FEHLT)


def _schulden(f: FinanceResult) -> float | None:
    """Hauptdarlehen + zweites Darlehen; ``None``, wenn das Darlehen nicht bestimmbar ist."""
    return None if f.darlehen is None else f.darlehen + f.darlehen2


def _mit_renovierung(f: FinanceResult) -> str:
    """Zusatz zur Nettomietrendite: Wert mit Renovierung im Nenner (die Kennzahl selbst folgt der Spezifikation)."""
    if not f.renovierung or f.operativer_ueberschuss_nach_ruecklagen is None or f.kosten.gesamt is None:
        return ""
    mit = f.operativer_ueberschuss_nach_ruecklagen * 12 / (f.kosten.gesamt + f.renovierung)
    return f"; mit Renovierung ({eur(f.renovierung, 0)}) im Nenner: {pct(mit, 2)}"


def laufende_kosten_monat(f: FinanceResult) -> float | None:
    """Laufende Kosten ohne Kreditrate (Jahr 1, €/Monat): Mietausfall + Hausgeld n. u. inkl. WEG-Rücklage + Verwaltung
    + Leerstandskosten + Sonstiges + private Rücklage. Miete − laufende Kosten − Rate = Cashflow vor Steuern."""
    b = f.betrieb
    if b.F is None or f.miete.R is None or f.effektive_miete is None:
        return None
    return (f.miete.R - f.effektive_miete) + b.H + b.M + b.U + b.S + b.F


def _jahr(x: float | None) -> float | None:
    return None if x is None else x * 12


def investoren_kennzahlen(A: FullAnalysis) -> dict[str, list[Kennwert]]:
    """Die wichtigsten Kennzahlen, gruppiert: Investition & Finanzierung, laufender Cashflow (Jahr 1), Rendite &
    Vermögensaufbau. Jeder Wert trägt Zeitraum, Steuerstand, Herkunft und Rechenweg; fehlende Werte bleiben ``None``."""
    f, t = A.fin, A.tax
    kz = A.projection.get("kennzahlen", {})
    rows = A.projection.get("zeilen", [])
    miete, kosten, rate = f.miete.R, laufende_kosten_monat(f), f.rate
    cf_vor, cf_nach = f.cf_vor_steuern_monat, t.cf_nach_steuern_monat
    zb = A.ass.financing.zinsbindung_jahre
    r1 = rows[0] if rows else None
    wertzuwachs = r1["wert"] - r1["wert_beginn"] if r1 else None
    tilgung = f.tilgung_jahr1
    return {
        "Investition & Finanzierung": [
            Kennwert(
                "Investitionskosten",
                f.gesamtkapitalbedarf,
                "eur",
                "€ · einmalig",
                BERECHNET,
                f"Kaufpreis {eur(f.kosten.kaufpreis, 0, FEHLT)} + Nebenkosten {eur(f.kosten.nebenkosten, 0, FEHLT)}"
                f" + Renovierung {eur(f.renovierung, 0)} + Finanzierungskosten {eur(f.finanzierungskosten_einmalig, 0)}",
                "Gesamtinvestition",
                wichtig=True,
            ),
            Kennwert(
                "Eigenkapital",
                f.eigenkapital,
                "eur",
                "€ · einmalig",
                BERECHNET,
                f"Investitionskosten − Darlehen {eur(_schulden(f), 0, FEHLT)} (Finanzierungsmodus „{f.finanzierungsmodus}“)",
                "Eigenkapitalbedarf",
                wichtig=True,
            ),
            Kennwert(
                "Kreditrate",
                rate,
                "eur",
                "€ / Monat · Zins + Tilgung",
                BERECHNET,
                f"Zinsen {eur(_div12(f.zinsen_jahr1), 0, FEHLT)} + Tilgung {eur(_div12(tilgung), 0, FEHLT)} im "
                f"Schnitt von Jahr 1; Sollzins {pct(A.ass.financing.sollzins)}",
                "Kreditrate",
            ),
            Kennwert(
                f"Restschuld nach {zb} Jahren",
                f.restschuld_zinsbindung,
                "eur",
                "€ · Ende Zinsbindung",
                PROGNOSE,
                f"Darlehen {eur(_schulden(f), 0, FEHLT)} abzüglich Tilgung über {zb} Jahre (Tilgungsplan)",
            ),
        ],
        "Laufender Cashflow (Jahr 1)": [
            Kennwert(
                "Mieteinnahmen",
                miete,
                "eur",
                "€ / Monat · Kaltmiete IST",
                IST,
                "Summe der IST-Kaltmieten vermieteter Einheiten; Leerstand nicht als Einnahme",
                wichtig=True,
            ),
            Kennwert(
                "Laufende Kosten",
                kosten,
                "eur",
                "€ / Monat · ohne Kreditrate",
                BERECHNET,
                "Mietausfall + nicht umlagefähiges Hausgeld (inkl. WEG-Rücklage) + Verwaltung + Leerstandskosten + "
                "Sonstiges + private Rücklage",
            ),
            Kennwert(
                "Cashflow vor Steuern",
                cf_vor,
                "eur",
                "€ / Monat · vor Steuern",
                BERECHNET,
                f"Miete {eur(miete, 0, FEHLT)} − laufende Kosten {eur(kosten, 0, FEHLT)} − Rate {eur(rate, 0, FEHLT)}",
                "Cashflow monatlich (nach Finanzierung)",
                wichtig=True,
                vorzeichen=True,
                ampel="cf_vor_steuern_monat",
            ),
            Kennwert(
                "Cashflow vor Steuern",
                _jahr(cf_vor),
                "eur",
                "€ / Jahr · vor Steuern",
                BERECHNET,
                f"{eur(cf_vor, 0, FEHLT)} × 12",
                "Cashflow jährlich (nach Finanzierung)",
                vorzeichen=True,
            ),
            Kennwert(
                "Cashflow nach Steuern",
                cf_nach,
                "eur",
                "€ / Monat · nach Steuern",
                BERECHNET,
                "Cashflow vor Steuern + Steuerwirkung (Erstattung positiv); vereinfachte Schätzung, keine Steuerberatung",
                "Cashflow nach Steuern",
                wichtig=True,
                vorzeichen=True,
                ampel="cf_nach_steuern_monat",
            ),
            Kennwert(
                "Cashflow nach Steuern",
                _jahr(cf_nach),
                "eur",
                "€ / Jahr · nach Steuern",
                BERECHNET,
                f"{eur(cf_nach, 0, FEHLT)} × 12",
                vorzeichen=True,
            ),
        ],
        "Rendite & Vermögensaufbau": [
            Kennwert(
                "Bruttomietrendite",
                f.bruttorendite,
                "pct",
                "% p. a. · vor Kosten",
                BERECHNET,
                f"IST-Jahreskaltmiete {eur(_jahr(miete), 0, FEHLT)} ÷ Kaufpreis {eur(f.kosten.kaufpreis, 0, FEHLT)}",
                "Bruttomietrendite",
                ampel="bruttorendite",
            ),
            Kennwert(
                "Nettomietrendite",
                f.nettorendite_nach_ruecklagen,
                "pct",
                "% p. a. · vor Finanzierung und Steuern",
                BERECHNET,
                "(Jahresmiete nach Ausfall − Eigentümerkosten inkl. Rücklagen) ÷ Kaufpreis inkl. Nebenkosten"
                + _mit_renovierung(f),
                "Nettomietrendite",
                wichtig=True,
                ampel="nettorendite_nach_ruecklagen",
            ),
            Kennwert(
                "Eigenkapitalrendite (Jahr 1)",
                eigenkapitalrendite_jahr1(f, t),
                "pct",
                "% · Jahr 1, nach Steuern, mit Tilgung",
                BERECHNET,
                f"(Cashflow nach Steuern {eur(_jahr(cf_nach), 0, FEHLT)} + planmäßige Tilgung "
                f"{eur(None if tilgung is None else tilgung - f.sondertilgung_jahr1, 0, FEHLT)}) ÷ (Eigenkapital + "
                f"Reserve) {eur(f.coc_nenner, 0)}",
                "Eigenkapitalrendite (Jahr 1)",
                ampel="eigenkapitalrendite",
            ),
            Kennwert(
                "Eigenkapitalrendite (IRR)",
                kz.get("eigenkapitalrendite_irr"),
                "pct",
                f"% p. a. · nach Steuern, über {len(rows)} Jahre",
                PROGNOSE,
                "Zinsfuß aus −Eigenkapital, jährlichen Cashflows nach Steuern und Verkaufserlös am Ende",
                "Interner Zinsfuß (IRR)",
            ),
            Kennwert(
                "Tilgung",
                tilgung,
                "eur",
                "€ / Jahr · Vermögensaufbau Jahr 1",
                BERECHNET,
                "Entschuldung aus der Rate – baut Vermögen auf, ist aber kein frei verfügbarer Cashflow"
                + (
                    f"; enthält Sondertilgung {eur(f.sondertilgung_jahr1, 0)} aus eigenem Geld"
                    if f.sondertilgung_jahr1
                    else ""
                ),
            ),
            Kennwert(
                "Wertsteigerung",
                wertzuwachs,
                "eur",
                "€ / Jahr · Vermögensaufbau Jahr 1",
                PROGNOSE,
                f"(Kaufpreis + Renovierung) × Wertsteigerung {pct(A.ass.projection.wertsteigerung_pa)} (Annahme)",
            ),
        ],
    }


def _div12(x: float | None) -> float | None:
    return None if x is None else x / 12
