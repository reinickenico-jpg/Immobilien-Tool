"""Objekt-Dashboard (Teil 2 der Anforderungen): sechs Kennzahlen oben, darunter Zusammenfassungen zu Finanzierung,
Einnahmen und Ausgaben, Rendite, Lage und Risiko sowie die Daten für die Diagramme.

Ohne Streamlit, damit testbar. Alle Werte kommen aus der vorhandenen Rechnung (``pipeline.run``); hier wird nichts
neu gerechnet, nur zusammengestellt. Fehlende Werte bleiben ``None`` und werden als „fehlt“ angezeigt, nie als 0.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import cockpit
from .finance import AcquisitionCosts, FinanceResult
from .formatting import eur, num, pct
from .models import Property, UnitType
from .pipeline import FullAnalysis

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


def einnahmen_ausgaben(f: FinanceResult) -> tuple[list[tuple[str, float | None]], list[tuple[str, float | None]]]:
    """Monatliche Einnahmen und Ausgaben im ersten Jahr (Ausgaben positiv). Zins und Tilgung getrennt, weil Tilgung
    Vermögen aufbaut; zusammen ergeben sie die Rate."""
    b = f.betrieb
    ausfall = f.miete.R - f.effektive_miete if f.miete.R is not None and f.effektive_miete is not None else None
    zins = f.zinsen_jahr1 / 12 if f.zinsen_jahr1 is not None else None
    tilgung = f.tilgung_jahr1 / 12 if f.tilgung_jahr1 is not None else None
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
    return einnahmen, ausgaben


def zusammenfassung(A: FullAnalysis) -> dict[str, list[Zeile]]:
    """Kurzfassung je Thema; Details stehen in den jeweiligen Bereichen der Analyse."""
    f, t, kz = A.fin, A.tax, A.projection.get("kennzahlen", {})
    zinsbindung = A.ass.financing.zinsbindung_jahre
    lage = A.lage
    fehler = sum(1 for b in A.befunde if b.get("schwere") == "fehler")
    return {
        "Finanzierung": [
            Zeile("Darlehen", eur((f.darlehen or 0) + f.darlehen2 if f.darlehen is not None else None, 0, FEHLT)),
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
            Zeile("Miete / m²", eur(f.miete_je_qm, 2, FEHLT)),
            Zeile("Preis / m²", eur(f.preis_je_qm, 0, FEHLT)),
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


def _bewirtschaftung(f: FinanceResult) -> float | None:
    """Nicht umlagefähige Kosten, Verwaltung, Leerstand, Sonstiges und private Rücklage je Monat."""
    b = f.betrieb
    if b.F is None:
        return None
    return b.H + b.M + b.U + b.S + b.F
