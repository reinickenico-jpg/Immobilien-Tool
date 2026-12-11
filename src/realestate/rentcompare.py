"""Mietvergleich und Mietsteigerungspotenzial.

Angebotsmieten sind KEINE Vertragsmieten. Rechtsgrenzen (Modellstand, ohne Gewähr):
- § 558 BGB: Erhöhung bis zur ortsüblichen Vergleichsmiete; Miete seit 15 Monaten unverändert,
  Erhöhungsverlangen frühestens 12 Monate nach letzter Erhöhung; Wirksamkeit ab dem 3. Monat nach Zugang.
- Kappungsgrenze: 20 % in 3 Jahren, 15 % in Gebieten mit Kappungsgrenzenverordnung.
- Staffel-/Indexmiete: Erhöhung nach § 558 ausgeschlossen (§§ 557a, 557b BGB).
- Mietpreisbremse (§ 556d BGB) bei Neuvermietung in ausgewiesenen Gebieten: max. 10 % über Vergleichsmiete.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel

from .models import LeaseType, Unit

KAPPUNGSGRENZE_REGEL = 0.20  # § 558 Abs. 3 BGB: höchstens 20 % in drei Jahren (15 % per Landesverordnung)
KAPPUNG_ZEITRAUM_JAHRE = 3


class Comparable(BaseModel):
    quelle: str
    datum: date | None = None
    ort: str | None = None
    flaeche: float
    kaltmiete: float
    art: str = "Angebot"  # "Angebot" | "Mietspiegel" | "Vertrag" | "Gutachten"
    zimmer: float | None = None
    baujahr: int | None = None
    notiz: str | None = None

    @property
    def qm_miete(self) -> float:
        return self.kaltmiete / self.flaeche if self.flaeche else 0.0


def _quantile(vals: list[float], q: float) -> float:
    s = sorted(vals)
    if len(s) == 1:
        return s[0]
    pos = (len(s) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def comparable_stats(comps: list[Comparable], art: str | None = None) -> dict | None:
    vals = [c.qm_miete for c in comps if c.flaeche > 0 and (art is None or c.art == art)]
    if not vals:
        return None
    return {
        "anzahl": len(vals),
        "min": min(vals),
        "p25": _quantile(vals, 0.25),
        "median": statistics.median(vals),
        "mittel": statistics.fmean(vals),
        "p75": _quantile(vals, 0.75),
        "max": max(vals),
    }


def add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    day = min(
        d.day,
        [31, 29 if year % 4 == 0 and (year % 100 or year % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][
            month - 1
        ],
    )
    return date(year, month, day)


@dataclass
class IncreasePotential:
    bezeichnung: str
    ist_miete: float | None
    ist_qm: float | None
    vergleichsmiete_qm: float | None
    max_miete_vergleich: float | None
    max_miete_kappung: float | None
    moegliche_miete: float | None
    erhoehung_monat: float | None
    fruehestes_wirksamwerden: date | None
    zulaessig: bool
    hinweis: str


def rent_increase_potential(
    u: Unit,
    vergleichsmiete_qm: float | None,
    kappung: float = KAPPUNGSGRENZE_REGEL,
    stichtag: date | None = None,
    erhoehungen_3j: float = 0.0,
) -> IncreasePotential:
    """Theoretisches Erhöhungspotenzial nach § 558 BGB – keine garantierte Erhöhung.

    ``erhoehungen_3j``: Summe der Erhöhungen (EUR/Monat) in den letzten 3 Jahren (für Kappungsgrenze;
    Erhöhungen nach §§ 559, 560 BGB bleiben außer Betracht).
    """
    stichtag = stichtag or date.today()
    kalt = u.ist_kaltmiete if u.vermietet else None
    if kalt is None or not u.wohnflaeche:
        return IncreasePotential(
            u.bezeichnung,
            kalt,
            None,
            vergleichsmiete_qm,
            None,
            None,
            None,
            None,
            None,
            False,
            "IST-Kaltmiete oder Wohnfläche fehlt.",
        )
    ist_qm = kalt / u.wohnflaeche
    if u.vertragsart in (LeaseType.STAFFEL, LeaseType.INDEX):
        return IncreasePotential(
            u.bezeichnung,
            kalt,
            ist_qm,
            vergleichsmiete_qm,
            None,
            None,
            None,
            None,
            None,
            False,
            f"{u.vertragsart.value}: Erhöhung nach § 558 BGB ausgeschlossen – Vertrag maßgeblich.",
        )
    if vergleichsmiete_qm is None:
        return IncreasePotential(
            u.bezeichnung,
            kalt,
            ist_qm,
            None,
            None,
            None,
            None,
            None,
            None,
            False,
            "Ortsübliche Vergleichsmiete (Mietspiegel) fehlt.",
        )
    max_vgl = vergleichsmiete_qm * u.wohnflaeche
    basis_3j = kalt - erhoehungen_3j
    max_kapp = basis_3j * (1 + kappung)
    neu = min(max_vgl, max_kapp)
    # Fristen
    ref = u.letzte_erhoehung or u.mietbeginn
    if ref is None:
        frueh = add_months(stichtag, 3)
        hinweis = "Mietbeginn/letzte Erhöhung unbekannt – Fristen nicht prüfbar."
    else:
        verlangen_ab = max(add_months(ref, 12), stichtag)
        frueh = max(add_months(ref, 15), add_months(verlangen_ab, 3))
        hinweis = "Frist: 15 Monate unveränderte Miete, Zustimmung ab 3. Monat nach Zugang."
    erhoehung = max(neu - kalt, 0.0)
    if erhoehung <= 0.005:
        hinweis = "Miete liegt bereits auf/über Vergleichsmiete bzw. Kappungsgrenze ausgeschöpft."
    return IncreasePotential(
        u.bezeichnung,
        kalt,
        ist_qm,
        vergleichsmiete_qm,
        max_vgl,
        max_kapp,
        max(neu, kalt),
        erhoehung,
        frueh,
        erhoehung > 0.005,
        hinweis,
    )


def modernization_increase(kosten: float, flaeche: float, ist_qm: float) -> dict:
    """§ 559 BGB: 8 % der Modernisierungskosten p.a.; Kappung 3 €/m² in 6 Jahren (2 €/m² bei Miete < 7 €/m²)."""
    jahr = kosten * 0.08
    cap_qm = 2.0 if ist_qm < 7 else 3.0
    monat = min(jahr / 12, cap_qm * flaeche)
    return {
        "umlage_monat": monat,
        "kappung_qm": cap_qm,
        "hinweis": "Nur echte Modernisierung (nicht Instandhaltung); Instandhaltungsanteil abziehen; Ankündigung nach § 555c BGB.",
    }
