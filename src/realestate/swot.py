"""SWOT: Stärken, Schwächen, Chancen und Risiken eines Objekts – aus vorhandenen Bewertungen, ohne neue Formeln.

- **Stärken / Schwächen** (das Objekt selbst): gute bzw. schlechte Punkte aus *Stärken & Risiken* außer Lage.
- **Chancen** (was sich verbessern lässt): Lage-Stärken, Mietpotenzial bis zur SOLL-Miete, Kaufpreis unter dem
  Marktwertband, Mehrmiete aus dem Maßnahmenplan.
- **Risiken** (von außen): schlechte Lage-Punkte (inkl. Hochwasser) und ein negativer Cashflow nach der Zinsbindung
  beim angesetzten Anschlusszins.
- **Offen**: unbekannte Punkte. Fehlende Daten zählen nie als Schwäche oder Risiko.

Die Liste ist eine Zusammenfassung, keine Bewertung: Viele Stärken bedeuten keine Kaufempfehlung.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .finance import FinanceResult
from .formatting import eur, pct
from .marktwert import Marktwert
from .models import Assumptions, Property
from .risiken import GUT, SCHLECHT, UNBEKANNT, Punkt

LAGE = "Ort & Lage"


@dataclass
class Swot:
    staerken: list[str] = field(default_factory=list)
    schwaechen: list[str] = field(default_factory=list)
    chancen: list[str] = field(default_factory=list)
    risiken: list[str] = field(default_factory=list)
    offen: list[str] = field(default_factory=list)


def erstellen(
    punkte: list[Punkt],
    prop: Property,
    fin: FinanceResult,
    ass: Assumptions,
    projektion_kennzahlen: dict | None = None,
    marktwert: Marktwert | None = None,
) -> Swot:
    s = Swot()
    for p in punkte:
        if p.bewertung == UNBEKANNT:
            s.offen.append(f"{p.kategorie}: {p.text}")
        elif p.kategorie == LAGE:
            if p.bewertung == GUT:
                s.chancen.append(f"Lage: {p.text}")
            elif p.bewertung == SCHLECHT:
                s.risiken.append(f"Lage: {p.text}")
        elif p.chance:
            continue  # Potenzial, kein Ist-Zustand – steht unten ausführlicher unter Chancen (Mietpotenzial)
        elif p.bewertung == GUT:
            s.staerken.append(p.text)
        elif p.bewertung == SCHLECHT:
            s.schwaechen.append(p.text)

    m = fin.miete
    if m.R is not None and m.soll_gesamt is not None and m.soll_gesamt > m.R:
        s.chancen.append(
            f"Mietpotenzial: SOLL-Miete {eur(m.soll_gesamt, 0)} statt IST {eur(m.R, 0)} pro Monat "
            "(Annahme, rechtlich nur schrittweise erreichbar – § 558 BGB)."
        )
    if marktwert and marktwert.position == "unter dem Band" and marktwert.band_unten:
        s.chancen.append(
            f"Kaufpreis unter dem Marktwertband (ab {eur(marktwert.band_unten, 0)}) – Modell, kein Gutachten."
        )
    elif marktwert and marktwert.position == "über dem Band" and marktwert.band_oben:
        s.schwaechen.append(f"Kaufpreis über dem Marktwertband (bis {eur(marktwert.band_oben, 0)}).")
    mehr = sum(x.mietsteigerung_monat for x in prop.massnahmen)
    if mehr > 0:
        s.chancen.append(f"Maßnahmenplan: {eur(mehr, 0)} Mehrmiete pro Monat nach Umsetzung (Schätzung).")

    kz = projektion_kennzahlen or {}
    max_zins = kz.get("max_anschlusszins_cf0")
    f = ass.financing
    if max_zins is not None and max_zins < f.anschlusszins:
        s.risiken.append(
            f"Zinsänderung: Der Cashflow nach der Zinsbindung ist nur bis {pct(max_zins)} Anschlusszins "
            f"nicht negativ, angesetzt sind {pct(f.anschlusszins)}."
        )
    return s
