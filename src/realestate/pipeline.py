"""Bündelt alle Berechnungen einer Analyse – einzige Quelle für UI, Report und Speicherung."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from .finance import FinanceResult, analyze, price_table, strategic_prices
from .models import Assumptions, Property
from .projection import project
from .scoring import LocationScore, OverallRating, location_score, overall_rating, red_flags
from .tax import TaxResult, tax_analysis
from .validation import validate


@dataclass
class FullAnalysis:
    prop: Property
    ass: Assumptions
    fin: FinanceResult
    tax: TaxResult
    projection: dict
    preise: list[dict]
    strategie: dict
    lage: LocationScore | None
    bewertung: OverallRating
    risiken: list[str]
    befunde: list[dict]

    def summary(self) -> dict:
        f, t = self.fin, self.tax
        return {
            "name": self.prop.name,
            "ort": self.prop.ort,
            "bundesland": self.prop.bundesland,
            "kaufpreis": f.kosten.kaufpreis,
            "erwerbskosten": f.kosten.gesamt,
            "darlehen": f.darlehen,
            "finanzierungsquote": f.finanzierungsquote,
            "rate": f.rate,
            "ist_kaltmiete": f.miete.R,
            "miete_status": f.miete.status,
            "soll_miete": f.miete.soll_gesamt,
            "wohnungen": f.miete.anzahl_wohnungen,
            "wohnflaeche": self.prop.wohnflaeche,
            "bruttorendite": f.bruttorendite,
            "faktor": f.kaufpreisfaktor,
            "noi_monat": f.noi_monat,
            "dscr_vor": f.dscr_vor,
            "cf_vor_monat": f.cf_vor_steuern_monat,
            "cf_nach_monat": t.cf_nach_steuern_monat,
            "steuerergebnis": t.steuerergebnis,
            "break_even_preis": self.strategie.get("break_even_preis"),
            "lage_score": self.lage.gesamt if self.lage else None,
            "bewertung": self.bewertung.durchschnitt,
            "fazit": self.bewertung.fazit,
        }

    def to_dict(self) -> dict:
        return {
            "zusammenfassung": self.summary(),
            "finanzen": f_to_dict(self.fin),
            "steuer": self.tax.to_dict(),
            "prognose_kennzahlen": self.projection.get("kennzahlen", {}),
            "zielpreise": self.preise,
            "strategie": self.strategie,
            "lage": asdict(self.lage) if self.lage else None,
            "bewertung": asdict(self.bewertung),
            "risiken": self.risiken,
            "befunde": self.befunde,
        }


def f_to_dict(f: FinanceResult) -> dict:
    return asdict(f)


def run(
    prop: Property,
    ass: Assumptions,
    lage_punkte: dict | None = None,
    lage_begruendung: dict | None = None,
    bewertung_manuell: dict | None = None,
    mit_prognose: bool = True,
) -> FullAnalysis:
    fin = analyze(prop, ass)
    tax = tax_analysis(prop, fin, ass.tax)
    proj = project(prop, ass, fin) if mit_prognose else {"zeilen": [], "kennzahlen": {}, "warnungen": []}
    lage = None
    if lage_punkte:
        lage = location_score(lage_punkte, lage_begruendung or {}, adresse_bekannt=bool(prop.adresse))
    bewertung = overall_rating(prop, fin, tax, lage, bewertung_manuell)
    return FullAnalysis(
        prop,
        ass,
        fin,
        tax,
        proj,
        price_table(prop, ass),
        strategic_prices(prop, ass),
        lage,
        bewertung,
        red_flags(prop, fin),
        validate(prop, fin),
    )
