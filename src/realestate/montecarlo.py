"""Monte-Carlo-Simulation kombinierter Risiken (Roadmap #14).

Je Pfad und Jahr werden gezogen: Mietausfall, Mietsteigerung, Kostensteigerung, Wertentwicklung, einmal der
Anschlusszins nach der Zinsbindung und zufällige Sonderumlagen. Die Mittelwerte sind die Annahmen der Analyse,
Streuungen und Korrelationen stehen in ``config/defaults.json → montecarlo`` (editierbar).

**Korrelation:** Ein gemeinsamer Marktfaktor je Jahr (positiv = schlechtes Umfeld) wirkt mit einer Ladung auf
jede Größe: x = Mittel + Streuung × (Ladung × Markt + √(1 − Ladung²) × eigener Zufall). So steigen in schlechten
Jahren Leerstand und Zinsen, während Mieten und Werte schwächer wachsen.

Je Jahr: Cashflow vor Steuern = Miete × (1 − Mietausfall) − laufende Kosten (H, M, U, S, F) − Bankrate −
Sonderumlage. Bis zum Ende der Zinsbindung gelten Rate und Restschuld aus dem Tilgungsplan; danach eine neue
Annuität mit dem gezogenen Anschlusszins und der Anschlusstilgung.

Mit festem ``seed`` sind Ergebnisse reproduzierbar. Mit Streuung 0 und Sonderumlage-Wahrscheinlichkeit 0 liefert
jeder Pfad dasselbe deterministische Ergebnis (Abnahme #14).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .config import load_defaults
from .finance import FinanceResult, aenderungen_je_jahr, amortization_schedule, yearly_summary
from .formatting import pct as fpct
from .models import Assumptions, Property
from .projection import mittlere_mietsteigerung

GROESSEN = ("mietausfall", "mietsteigerung", "kostensteigerung", "wertsteigerung", "anschlusszins")
QUANTILE = (0.05, 0.5, 0.95)


def einstellungen() -> dict:
    return load_defaults().get("montecarlo", {})


@dataclass
class Ergebnis:
    pfade: int
    jahre: int
    seed: int
    cf_kumuliert: dict[float, float]  # Quantil -> kumulierter CF vor Steuern am Ende
    vermoegen_ende: dict[float, float]  # Quantil -> Wert − Restschuld + kumulierter CF
    liquiditaetsbedarf: dict[float, float]  # Quantil -> größter kumulierter Fehlbetrag (≥ 0)
    p_cf_negativ: float  # Anteil Pfade mit negativem kumuliertem CF am Ende
    p_vermoegen_negativ: float
    faecher: list[dict] = field(default_factory=list)  # je Jahr Quantile des kumulierten CF
    annahmen: list[str] = field(default_factory=list)
    hinweise: list[str] = field(default_factory=list)


def ziehungen(
    rng: np.random.Generator, pfade: int, jahre: int, mittel: dict[str, float], cfg: dict
) -> dict[str, np.ndarray]:
    """Korrelierte Ziehungen je Größe als Matrix (Pfade × Jahre)."""
    vt = cfg.get("verteilungen", {})
    ladung = cfg.get("korrelation_markt", {})
    markt = rng.standard_normal((pfade, jahre))
    out: dict[str, np.ndarray] = {}
    for g in GROESSEN:
        rho = float(np.clip(ladung.get(g, 0.0), -1.0, 1.0))
        eigen = rng.standard_normal((pfade, jahre))
        z = rho * markt + np.sqrt(1 - rho**2) * eigen
        x = mittel[g] + vt.get(g, {}).get("sd", 0.0) * z
        lo, hi = vt.get(g, {}).get("min"), vt.get(g, {}).get("max")
        out[g] = np.clip(x, lo if lo is not None else -np.inf, hi if hi is not None else np.inf)
    su = vt.get("sonderumlage", {})
    p = su.get("wahrscheinlichkeit_pa", 0.0)
    out["sonderumlage_qm"] = (rng.random((pfade, jahre)) < p) * rng.uniform(
        su.get("qm_von", 0.0), su.get("qm_bis", 0.0), (pfade, jahre)
    )
    return out


def simulieren(
    prop: Property,
    ass: Assumptions,
    fin: FinanceResult,
    pfade: int | None = None,
    jahre: int | None = None,
    seed: int | None = None,
    cfg: dict | None = None,
) -> Ergebnis | None:
    """``None``, wenn Miete, Kaufpreis oder Darlehen fehlen (keine Simulation auf erfundenen Werten)."""
    c = cfg if cfg is not None else einstellungen()
    if fin.miete.R is None or not prop.kaufpreis or fin.darlehen is None or fin.rate is None:
        return None
    n = int(pfade or c.get("pfade", 2000))
    h = int(jahre or c.get("jahre", 15))
    s = int(seed if seed is not None else c.get("seed", 42))
    rng = np.random.default_rng(s)
    f = ass.financing
    mittel = {
        "mietausfall": ass.operating.mietausfall_quote,
        # Stufen und eigener Mietpfad als gleichwertige jährliche Steigerung über den Simulationszeitraum
        "mietsteigerung": mittlere_mietsteigerung(ass, h),
        "kostensteigerung": ass.projection.kostensteigerung_pa,
        "wertsteigerung": ass.projection.wertsteigerung_pa,
        "anschlusszins": f.anschlusszins,
    }
    z = ziehungen(rng, n, h, mittel, c)
    b = fin.betrieb
    hinweise: list[str] = ["Cashflow vor Steuern; Steuerwirkung nicht simuliert."]
    if ass.projection.mietsteigerung_modus != "jaehrlich":
        mittel_pct = f"{mittel['mietsteigerung'] * 100:.2f}".replace(".", ",")
        hinweise.append(f"Mietsteigerung in Stufen bzw. eigener Pfad: gemittelt auf {mittel_pct} % pro Jahr simuliert.")
    if b.F is None:
        hinweise.append("Private Rücklage nicht berechenbar – mit 0 € angesetzt.")
    kosten0 = (b.H + b.M + b.U + b.S + (b.F or 0.0)) * 12
    miete0 = fin.miete.R * 12
    wfl = prop.wohnflaeche or 0.0
    if not wfl:
        hinweise.append("Wohnfläche unbekannt – Sonderumlagen je m² nicht simulierbar.")

    zb = min(f.zinsbindung_jahre, h)
    plan = yearly_summary(
        amortization_schedule(
            fin.darlehen,
            f.sollzins,
            fin.anfangstilgung,
            zb * 12,
            sondertilgung_pa=f.sondertilgung_pa,
            aenderungen=aenderungen_je_jahr(f, 1),
        )
    )
    rate_d2 = fin.rate_d2 * 12
    if fin.darlehen2:
        hinweise.append("2. Darlehen vereinfacht: konstante Rate, Restschuld nicht simuliert.")

    miete_f = np.ones(n)
    kosten_f = np.ones(n)
    wert = np.full(n, float(prop.kaufpreis))
    rs = np.full(n, float(fin.darlehen))
    cf_kum = np.zeros(n)
    tiefst = np.zeros(n)
    neue_rate = None
    faecher = []
    for t in range(h):
        if t > 0:
            miete_f *= 1 + z["mietsteigerung"][:, t]
            kosten_f *= 1 + z["kostensteigerung"][:, t]
        if t < zb:
            # wie im Cashflow der Analyse: Rate ohne Sondertilgung (die senkt nur die Restschuld)
            j = plan[t] if t < len(plan) else {"rate_summe": 0.0, "sondertilgung": 0.0, "restschuld_ende": 0.0}
            rate = j["rate_summe"] - j["sondertilgung"]
            rs = np.full(n, j["restschuld_ende"])
        else:
            i = z["anschlusszins"][:, zb]  # ein Zins je Pfad für die Anschlussfinanzierung
            if neue_rate is None:
                neue_rate = rs * (i + f.anschluss_tilgung)
            zins = rs * i
            rate = np.minimum(neue_rate, rs + zins)
            rs = np.maximum(rs + zins - rate, 0.0)
        cf = (
            miete0 * miete_f * (1 - z["mietausfall"][:, t])
            - kosten0 * kosten_f
            - rate
            - rate_d2
            - z["sonderumlage_qm"][:, t] * wfl
        )
        cf_kum = cf_kum + cf
        tiefst = np.minimum(tiefst, cf_kum)
        wert = wert * (1 + z["wertsteigerung"][:, t])
        zeile: dict[str | float, float] = {"jahr": t + 1}
        zeile.update({q: float(np.quantile(cf_kum, q)) for q in QUANTILE})
        faecher.append(zeile)
    vermoegen = wert - rs + cf_kum
    vt = c.get("verteilungen", {})
    annahmen = [
        f"{n} Pfade, {h} Jahre, Seed {s}",
        *(f"{g}: Mittel {fpct(mittel[g])}, Streuung {fpct(vt.get(g, {}).get('sd', 0))}" for g in GROESSEN),
        "Sonderumlage: {:.0%} p. a., {}–{} €/m²".format(
            vt.get("sonderumlage", {}).get("wahrscheinlichkeit_pa", 0),
            vt.get("sonderumlage", {}).get("qm_von", 0),
            vt.get("sonderumlage", {}).get("qm_bis", 0),
        ),
    ]
    return Ergebnis(
        n,
        h,
        s,
        {q: float(np.quantile(cf_kum, q)) for q in QUANTILE},
        {q: float(np.quantile(vermoegen, q)) for q in QUANTILE},
        {q: float(np.quantile(-tiefst, q)) for q in QUANTILE},
        float(np.mean(cf_kum < 0)),
        float(np.mean(vermoegen < 0)),
        faecher,
        annahmen,
        hinweise,
    )
