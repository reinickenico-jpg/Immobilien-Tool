"""Langfristvergleich der Szenarien: Cashflow, Restschuld, Equity, Vermögen und IRR über die Jahre.

Je Szenario (``cockpit.szenario_specs``) läuft dieselbe Prognose wie in der Analyse, dazu der Verkauf in jedem Jahr
(``verkauf.berechnen``). Die Meilensteine kommen aus ``kennzahlen.meilensteine`` – also dieselben Zahlen wie im
Reiter *Kennzahlen*. Alles sind Modellrechnungen mit Annahmen, keine Prognose der tatsächlichen Entwicklung.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import cockpit, kennzahlen, verkauf
from .finance import analyze
from .models import Assumptions, Property
from .projection import project


@dataclass
class Szenario:
    name: str
    spec: dict
    meilensteine: list[kennzahlen.Meilenstein]
    verlauf: list[tuple[int, float]]  # (Jahr, Nettoerlös + kumulierter CF nach Steuern − Eigenkapital)
    hinweise: list[str] = field(default_factory=list)


def vergleichen(prop: Property, ass: Assumptions, specs: dict[str, dict] | None = None) -> list[Szenario]:
    out = []
    for name, spec in (specs if specs is not None else cockpit.szenario_specs()).items():
        p, a, hinweise = cockpit.szenario_anwenden(prop, ass, spec)
        fin = analyze(p, a)
        proj = project(p, a, fin)
        rows = proj["zeilen"]
        ex = verkauf.berechnen(p, a, fin, zeilen=rows) if rows else None
        if not rows:
            hinweise = hinweise + proj["warnungen"]
        out.append(
            Szenario(
                name,
                spec,
                kennzahlen.meilensteine(rows, ex),
                [(v.jahr, v.vermoegen - ex.eigenkapital) for v in ex.verkaeufe] if ex else [],
                hinweise,
            )
        )
    return out
