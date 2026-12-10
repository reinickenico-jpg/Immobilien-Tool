"""Stresstests und Sensitivitäten – alle über dieselbe Rechenfunktion ``analyze``."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from .config import load_defaults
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


# ---------------------------------------------------------------------------
# Sensitivität: welche Annahme bewegt den Cashflow am stärksten?
# ---------------------------------------------------------------------------


@dataclass
class Hebel:
    """Eine Annahme, ungünstig und günstig verschoben. Cashflows in €/Monat, ``None`` = nicht berechenbar."""

    name: str
    variation: str
    cf_unguenstig: float | None
    cf_guenstig: float | None

    @property
    def spanne(self) -> float | None:
        if self.cf_unguenstig is None or self.cf_guenstig is None:
            return None
        return abs(self.cf_guenstig - self.cf_unguenstig)


@dataclass
class Sensitivitaet:
    kennzahl: str  # "CF nach Steuern" oder "CF vor Steuern"
    basis: float | None
    hebel: list[Hebel] = field(default_factory=list)  # nach Spanne absteigend, nicht berechenbare zuletzt
    hinweise: list[str] = field(default_factory=list)


def _sens_cfg() -> dict:
    return load_defaults().get("sensitivitaet", {})


def _pct(x: float) -> str:
    return f"{x * 100:.0f}".replace(".", ",")


def _miete(prop: Property, faktor: float) -> Property:
    p = prop.model_copy(deep=True)
    for u in p.units:
        if u.ist_miete is not None:
            u.ist_miete *= faktor
            if u.nebenkosten_vorauszahlung is not None:
                u.nebenkosten_vorauszahlung *= faktor
    return p


def _hausgeld(prop: Property, ass: Assumptions, faktor: float) -> tuple[Property, Assumptions]:
    """Hausgeld je Einheit skaliert; Einheiten ohne Angabe über den Standardwert je WE."""
    p, a = prop.model_copy(deep=True), ass.model_copy(deep=True)
    for u in p.units:
        for feld in ("hausgeld_nicht_umlagefaehig", "weg_zufuehrung", "hausgeld_gesamt"):
            wert = getattr(u, feld)
            if wert is not None:
                setattr(u, feld, wert * faktor)
    a.operating.hausgeld_default_je_we *= faktor
    return p, a


def sensitivitaet(prop: Property, ass: Assumptions, cfg: dict | None = None) -> Sensitivitaet:
    """Verschiebt je eine Annahme ungünstig und günstig (Größen in ``config/defaults.json → sensitivitaet``).

    Alles läuft über dieselbe Rechenfunktion wie die Analyse. Kennzahl ist der Cashflow nach Steuern; ist er nicht
    berechenbar, der Cashflow vor Steuern. Fehlende Werte werden nie als 0 gerechnet: Hebel ohne Ergebnis stehen
    am Ende mit ``None``."""
    c = cfg if cfg is not None else _sens_cfg()
    basis = _cf(prop, ass)
    schluessel, kennzahl = (
        ("cf_nach", "CF nach Steuern") if basis["cf_nach"] is not None else ("cf_vor", "CF vor Steuern")
    )
    erg = Sensitivitaet(kennzahl, basis[schluessel])
    if erg.basis is None:
        erg.hinweise.append("Cashflow nicht berechenbar (Kaufpreis, Miete oder Kosten fehlen) – keine Sensitivität.")
        return erg
    if kennzahl == "CF vor Steuern":
        erg.hinweise.append("Steuer nicht berechenbar – Sensitivität auf den Cashflow vor Steuern.")

    def cf(p: Property, a: Assumptions) -> float | None:
        return _cf(p, a)[schluessel]

    def mit_ass(aendern: Callable[[Assumptions], None]) -> float | None:
        a = ass.model_copy(deep=True)
        aendern(a)
        return cf(prop, a)

    dz = float(c.get("sollzins_prozentpunkte", 0.01))
    zins = ass.financing.sollzins
    erg.hebel.append(
        Hebel(
            "Sollzins",
            f"± {_pct(dz)} Prozentpunkt(e)",
            mit_ass(lambda a: setattr(a.financing, "sollzins", zins + dz)),
            mit_ass(lambda a: setattr(a.financing, "sollzins", max(zins - dz, 0.0))),
        )
    )
    dm = float(c.get("miete_anteil", 0.10))
    erg.hebel.append(Hebel("Miete", f"± {_pct(dm)} %", cf(_miete(prop, 1 - dm), ass), cf(_miete(prop, 1 + dm), ass)))
    da = float(c.get("mietausfall_prozentpunkte", 0.02))
    quote = ass.operating.mietausfall_quote
    erg.hebel.append(
        Hebel(
            "Mietausfall",
            f"± {_pct(da)} Prozentpunkt(e)",
            mit_ass(lambda a: setattr(a.operating, "mietausfall_quote", min(quote + da, 1.0))),
            mit_ass(lambda a: setattr(a.operating, "mietausfall_quote", max(quote - da, 0.0))),
        )
    )
    dh = float(c.get("hausgeld_anteil", 0.20))
    erg.hebel.append(
        Hebel("Hausgeld", f"± {_pct(dh)} %", cf(*_hausgeld(prop, ass, 1 + dh)), cf(*_hausgeld(prop, ass, 1 - dh)))
    )
    dk = float(c.get("kaufpreis_anteil", 0.10))
    if prop.kaufpreis:
        hoch, tief = prop.model_copy(deep=True), prop.model_copy(deep=True)
        hoch.kaufpreis, tief.kaufpreis = prop.kaufpreis * (1 + dk), prop.kaufpreis * (1 - dk)
        erg.hebel.append(Hebel("Kaufpreis", f"± {_pct(dk)} %", cf(hoch, ass), cf(tief, ass)))
    erg.hebel.sort(key=lambda h: (h.spanne is None, -(h.spanne or 0.0)))
    return erg
