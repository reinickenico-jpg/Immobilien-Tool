"""Deutsche Zahlen- und Währungsformatierung (Rundung erst bei Anzeige)."""

from __future__ import annotations


def _de(s: str) -> str:
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def eur(x: float | None, nachkomma: int = 2, leer: str = "–") -> str:
    if x is None:
        return leer
    return _de(f"{x:,.{nachkomma}f}") + " €"


def num(x: float | None, nachkomma: int = 2, leer: str = "–") -> str:
    if x is None:
        return leer
    return _de(f"{x:,.{nachkomma}f}")


def pct(x: float | None, nachkomma: int = 2, leer: str = "–") -> str:
    if x is None:
        return leer
    return _de(f"{x * 100:,.{nachkomma}f}") + " %"


def qm(x: float | None, leer: str = "–") -> str:
    return leer if x is None else num(x, 2) + " m²"
