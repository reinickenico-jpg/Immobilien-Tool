"""Sanierungsfahrplan (Roadmap #10): Bauteilregister, Zeitplan über 30 Jahre, Finanzierung aus Rücklagen.

Je Bauteil: Eigentum (Gemeinschafts- oder Sondereigentum), letzte Erneuerung, Zustand, Lebensdauer und ein
Kostenband (anteilig für dein Objekt, heutige Preise). Fälligkeit = letzte Erneuerung (sonst Baujahr) +
Lebensdauer; schlechter Zustand zieht sie auf spätestens in 2 Jahren vor, guter schiebt sie auf frühestens in
5 Jahren. Überfälliges wird im nächsten Jahr eingeplant. Kosten steigen mit der Kostensteigerung der Prognose.

Finanzierung ohne Doppelbelastung:

- **Gemeinschaftseigentum** zahlt zuerst die anteilige WEG-Erhaltungsrücklage (Bestand + jährliche Zuführung W).
  Was fehlt, ist eine **Sonderumlage**.
- **Sondereigentum** zahlt zuerst die private Rücklage (F). Was fehlt, sind **Eigenmittel**.
- W und F stecken schon im laufenden Cashflow. Als zusätzliche Cashflow-Belastung zählen deshalb nur
  Sonderumlage und Eigenmittel – nie die Rücklagen ein zweites Mal.

Lebensdauern: ``config/defaults.json → risiko.komponenten_zyklus_jahre``; Eigentum und Kostenband:
``→ sanierung``. Kostenbänder sind Faustwerte – Angebote, Wirtschaftsplan und Protokolle haben Vorrang.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from pydantic import BaseModel

from .config import load_defaults
from .finance import FinanceResult
from .models import Property

GEMEINSCHAFT, SONDER = "gemeinschaft", "sonder"
ZUSTAENDE = ("gut", "mittel", "schlecht")
FAUSTWERT = "Faustwert (config/defaults.json) – Angebot einholen"


def _cfg() -> dict:
    return load_defaults().get("sanierung", {})


def _zyklen() -> dict[str, list[int]]:
    return load_defaults().get("risiko", {}).get("komponenten_zyklus_jahre", {})


class Bauteil(BaseModel):
    name: str
    eigentum: str = GEMEINSCHAFT
    letzte_erneuerung: int | None = None  # Jahr; leer = Baujahr
    zustand: str | None = None  # "gut" | "mittel" | "schlecht"
    lebensdauer: int | None = None  # leer = Mitte des typischen Bands
    kosten_von: float | None = None  # anteilig für dein Objekt, € heute; leer = Faustwert × Wohnfläche
    kosten_bis: float | None = None
    kostenquelle: str | None = None


class SanierungsEingaben(BaseModel):
    """Gespeichert unter ``sanierung:<id>``. Leere Liste = Standardregister aus der Konfiguration."""

    bauteile: list[Bauteil] = []


def standard_register() -> list[Bauteil]:
    c = _cfg().get("bauteile", {})
    return [Bauteil(name=n, eigentum=c.get(n, {}).get("eigentum", GEMEINSCHAFT)) for n in _zyklen()]


@dataclass
class Massnahme:
    jahr: int
    bauteil: str
    eigentum: str
    kosten_von: float | None
    kosten_bis: float | None
    kosten: float | None  # Mitte, inflationiert
    quelle: str
    ueberfaellig: bool


@dataclass
class Jahr:
    jahr: int
    kosten: float
    aus_weg_ruecklage: float
    sonderumlage: float
    aus_privater_ruecklage: float
    eigenmittel: float
    weg_ruecklage_ende: float
    private_ruecklage_ende: float

    @property
    def cashflow_belastung(self) -> float:
        """Zusätzlich zum laufenden Cashflow (W und F sind dort schon enthalten)."""
        return self.sonderumlage + self.eigenmittel


@dataclass
class Fahrplan:
    massnahmen: list[Massnahme]
    jahre: list[Jahr]
    summe_von: float
    summe_bis: float
    summe_mitte: float
    summe_sonderumlage: float
    summe_eigenmittel: float
    erste_sonderumlage: int | None
    max_belastung_jahr: int | None
    max_belastung: float
    nicht_planbar: list[str] = field(default_factory=list)
    hinweise: list[str] = field(default_factory=list)


def _kosten(b: Bauteil, wfl: float | None) -> tuple[float | None, float | None, str]:
    if b.kosten_von is not None or b.kosten_bis is not None:
        von = b.kosten_von if b.kosten_von is not None else b.kosten_bis
        bis = b.kosten_bis if b.kosten_bis is not None else b.kosten_von
        return von, bis, b.kostenquelle or "eigene Angabe"
    band = _cfg().get("bauteile", {}).get(b.name, {}).get("kosten_qm")
    if not band or not wfl:
        return None, None, "Kosten unbekannt (Faustwert oder Wohnfläche fehlt)"
    return band[0] * wfl, band[1] * wfl, f"{FAUSTWERT}: {band[0]:.0f}–{band[1]:.0f} €/m²"


def faelligkeit(b: Bauteil, baujahr: int | None, heute: int) -> tuple[int | None, int | None, bool]:
    """(erstes Fälligkeitsjahr, Lebensdauer, überfällig) – None, wenn weder Erneuerung noch Baujahr bekannt."""
    basis = b.letzte_erneuerung or baujahr
    band = _zyklen().get(b.name)
    lebensdauer = b.lebensdauer or (round(sum(band) / 2) if band else None)
    if basis is None or not lebensdauer:
        return None, lebensdauer, False
    jahr = basis + lebensdauer
    if b.zustand == "schlecht":
        jahr = min(jahr, heute + 2)
    elif b.zustand == "gut":
        jahr = max(jahr, heute + 5)
    ueberfaellig = jahr <= heute
    return (heute + 1 if ueberfaellig else jahr), lebensdauer, ueberfaellig


def fahrplan(
    prop: Property,
    fin: FinanceResult,
    eingaben: SanierungsEingaben | None = None,
    heute: date | None = None,
    horizont: int | None = None,
    inflation: float | None = None,
) -> Fahrplan:
    c = _cfg()
    jetzt = (heute or date.today()).year
    h = horizont or int(c.get("horizont_jahre", 30))
    infl = inflation if inflation is not None else load_defaults().get("prognose", {}).get("kostensteigerung_pa", 0.02)
    bauteile = (eingaben.bauteile if eingaben and eingaben.bauteile else None) or standard_register()
    wfl = prop.wohnflaeche
    hinweise = ["Faustwerte ersetzen keine Begutachtung – Wirtschaftsplan, Protokolle und Angebote haben Vorrang."]
    nicht_planbar: list[str] = []

    massnahmen: list[Massnahme] = []
    for b in bauteile:
        erstes, lebensdauer, ueber = faelligkeit(b, prop.baujahr, jetzt)
        if erstes is None or lebensdauer is None:
            nicht_planbar.append(f"{b.name}: Baujahr bzw. letzte Erneuerung oder Lebensdauer fehlt")
            continue
        von, bis, quelle = _kosten(b, wfl)
        j = erstes
        while j <= jetzt + h:
            f = (1 + infl) ** (j - jetzt)
            massnahmen.append(
                Massnahme(
                    j,
                    b.name,
                    b.eigentum,
                    von * f if von is not None else None,
                    bis * f if bis is not None else None,
                    (von + bis) / 2 * f if von is not None and bis is not None else None,
                    quelle,
                    ueber and j == erstes,
                )
            )
            j += lebensdauer
    massnahmen.sort(key=lambda m: (m.jahr, m.bauteil))
    if any(m.kosten is None for m in massnahmen):
        hinweise.append("Für einzelne Maßnahmen fehlen Kosten – sie sind im Zeitplan, aber nicht in den Summen.")

    weg = prop.weg_ruecklage_bestand
    if weg is None:
        weg = 0.0
        hinweise.append("Stand der anteiligen WEG-Rücklage unbekannt – vorsichtig mit 0 € gerechnet.")
    b_ = fin.betrieb
    if not b_.W_bekannt:
        hinweise.append("WEG-Zuführung teilweise illustrativ (Hausgeld-Aufteilung fehlt).")
    privat = 0.0
    f_monat = b_.F
    if f_monat is None:
        f_monat = 0.0
        hinweise.append("Private Rücklage nicht berechenbar (Kaufpreis fehlt) – mit 0 € gerechnet.")
    jahre: list[Jahr] = []
    for j in range(jetzt + 1, jetzt + h + 1):
        weg += b_.W * 12
        privat += f_monat * 12
        kosten = aus_weg = su = aus_priv = eig = 0.0
        for m in massnahmen:
            if m.jahr != j or m.kosten is None:
                continue
            k = m.kosten
            kosten += k
            if m.eigentum == SONDER:
                t = min(k, privat)
                privat -= t
                aus_priv += t
                eig += k - t
            else:
                t = min(k, weg)
                weg -= t
                aus_weg += t
                su += k - t
        jahre.append(Jahr(j, kosten, aus_weg, su, aus_priv, eig, weg, privat))

    # (von, bis, Mitte) nur für Maßnahmen mit Kosten – die Mitte gibt es nur, wenn von und bis bekannt sind
    mit = [
        (m.kosten_von, m.kosten_bis, m.kosten)
        for m in massnahmen
        if m.kosten_von is not None and m.kosten_bis is not None and m.kosten is not None
    ]
    belastung = max(jahre, key=lambda x: x.cashflow_belastung, default=None)
    erste_su = next((x.jahr for x in jahre if x.sonderumlage > 0), None)
    return Fahrplan(
        massnahmen,
        jahre,
        sum(von for von, _, _ in mit),
        sum(bis for _, bis, _ in mit),
        sum(mitte for _, _, mitte in mit),
        sum(x.sonderumlage for x in jahre),
        sum(x.eigenmittel for x in jahre),
        erste_su,
        belastung.jahr if belastung and belastung.cashflow_belastung > 0 else None,
        belastung.cashflow_belastung if belastung else 0.0,
        nicht_planbar,
        hinweise,
    )
