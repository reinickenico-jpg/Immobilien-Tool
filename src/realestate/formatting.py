"""Deutsche Zahlen- und Währungsformatierung (Rundung erst bei Anzeige)."""

from __future__ import annotations

import math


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


def wert_text(spalte: str, wert: object) -> str:
    """Ein Tabellenwert als deutscher Text, Einheit aus der Spaltenbezeichnung (Roadmap #23).

    „%“-Spalten enthalten Prozentpunkte (8,4 statt 0,084). Fehlende Werte werden „unbekannt“, nie 0 oder „None“."""
    if wert is None or (isinstance(wert, float) and math.isnan(wert)):
        return "unbekannt"
    if isinstance(wert, bool) or not isinstance(wert, (int, float)):
        return str(wert)
    if "%" in spalte:
        return pct(wert / 100)
    if "€" in spalte:
        return eur(wert, 0)
    if "m²" in spalte:
        return qm(wert)
    if spalte in ("Wohnungen", "Lage-Score"):
        return num(wert, 0)
    return num(wert)
