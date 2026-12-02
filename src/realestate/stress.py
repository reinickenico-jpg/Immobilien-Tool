"""Stresstests und Sensitivitäten – alle über dieselbe Rechenfunktion ``analyze``."""

from __future__ import annotations

from .finance import analyze
from .models import Assumptions, Property, UnitType
from .tax import tax_analysis


def _cf(prop: Property, ass: Assumptions) -> dict:
    fin = analyze(prop, ass)
    t = tax_analysis(prop, fin, ass.tax)
    return {
        "cf_vor": fin.cf_vor_steuern_monat,
        "cf_nach": t.cf_nach_steuern_monat,
        "dscr_vor": fin.dscr_vor,
        "rate": fin.rate,
        "noi": fin.noi_monat,
    }


def interest_stress(prop: Property, ass: Assumptions, rates: list[float] | None = None) -> list[dict]:
    rates = rates or [x / 1000 for x in range(20, 81, 5)]
    out = []
    for r in rates:
        a = ass.model_copy(deep=True)
        a.financing.sollzins = r
        out.append({"sollzins": r, **_cf(prop, a)})
    return out


def hausgeld_stress(prop: Property, ass: Assumptions, werte: tuple[float, ...] = (40, 60, 80, 100, 150)) -> list[dict]:
    """Nicht umlagefähiges Hausgeld je WE (inkl. Rücklage) einheitlich gesetzt."""
    out = []
    for w in werte:
        p = prop.model_copy(deep=True)
        a = ass.model_copy(deep=True)
        for u in p.units:
            if u.typ == UnitType.WOHNUNG:
                u.hausgeld_nicht_umlagefaehig = None
                u.weg_zufuehrung = None
        a.operating.hausgeld_default_je_we = w
        out.append({"hausgeld_je_we": w, **_cf(p, a)})
    return out


def vacancy_stress(prop: Property, ass: Assumptions) -> list[dict]:
    """Leerstand je einzelner vermieteter Einheit."""
    out = [{"szenario": "IST", **_cf(prop, ass)}]
    for idx, u in enumerate(prop.units):
        if u.vermietet is not True:
            continue
        p = prop.model_copy(deep=True)
        p.units[idx].vermietet = False
        hinweis = ""
        if p.units[idx].leerstand_zusatzkosten is None and (
            p.units[idx].hausgeld_gesamt is None or p.units[idx].hausgeld_nicht_umlagefaehig is None
        ):
            hinweis = "Leerstandskosten unbekannt (U unvollständig)"
        out.append({"szenario": f"Leerstand {u.bezeichnung}", "hinweis": hinweis, **_cf(p, ass)})
    return out


def rent_change_stress(
    prop: Property, ass: Assumptions, changes: tuple[float, ...] = (-0.2, -0.1, -0.05, 0, 0.05, 0.1, 0.2)
) -> list[dict]:
    out = []
    for c in changes:
        p = prop.model_copy(deep=True)
        for u in p.units:
            if u.ist_miete is not None:
                u.ist_miete *= 1 + c
                if u.nebenkosten_vorauszahlung is not None:
                    u.nebenkosten_vorauszahlung *= 1 + c  # Kaltmiete skaliert proportional
        out.append({"mietaenderung": c, **_cf(p, ass)})
    return out


def special_levy_impact(
    prop: Property, ass: Assumptions, betrag_objekt: float, finanziert_jahre: int = 0, hypothetisch: bool = True
) -> dict:
    """Sonderumlage (Anteil des Objekts laut Kostenverteilungsschlüssel oder ausdrücklich hypothetisch)."""
    base = _cf(prop, ass)
    zins = ass.financing.sollzins
    if finanziert_jahre > 0:
        n = finanziert_jahre * 12
        i = zins / 12
        rate = betrag_objekt / n if i == 0 else betrag_objekt * i / (1 - (1 + i) ** -n)
    else:
        rate = None
    return {
        "betrag": betrag_objekt,
        "hypothetisch": hypothetisch,
        "einmalig_liquiditaet": betrag_objekt,
        "monatsrate_finanziert": rate,
        "cf_vor_mit_finanzierung": (base["cf_vor"] - rate) if rate is not None and base["cf_vor"] is not None else None,
        "hinweis": "Hypothetisch – kein Beschluss bekannt." if hypothetisch else "Laut Beschluss/Verteilungsschlüssel.",
    }


def price_interest_grid(
    prop: Property,
    ass: Assumptions,
    price_steps: tuple[float, ...] = (-0.2, -0.15, -0.1, -0.05, 0.0, 0.05),
    rates: tuple[float, ...] = (0.035, 0.045, 0.0575, 0.065, 0.075),
) -> dict:
    if not prop.kaufpreis:
        return {"preise": [], "zinsen": [], "cf": []}
    prices = [prop.kaufpreis * (1 + s) for s in price_steps]
    grid = []
    for r in rates:
        a = ass.model_copy(deep=True)
        a.financing.sollzins = r
        grid.append([analyze(prop, a, price=p).cf_vor_steuern_monat for p in prices])
    return {"preise": prices, "zinsen": list(rates), "cf": grid}
