"""Trends und nächste Aktionen für das Dashboard (Roadmap #23) – ohne Streamlit.

- **Analyse-Verlauf:** jede gespeicherte Analyse eines Objekts ist ein Punkt. Die Werte stammen aus der Analyse zum
  jeweiligen Zeitpunkt, mit den damaligen Annahmen und Regeln. Sie zeigen, wie sich Preis, Cashflow und Rendite
  eines Objekts über die Verhandlung entwickelt haben. Fehlende Werte bleiben Lücken (``None``), nie 0.
- **Preisverlauf:** aus der Preisüberwachung (#15) die Veränderung je Inserat zwischen erstem und letztem Preis.
- **Nächste Aktionen:** fällige Aufgaben, neue Preis-Meldungen und Objekte mit unbelegten Mieten, nach Dringlichkeit
  sortiert. Nur Hinweise, das Tool führt nichts selbst aus.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date

KENNZAHLEN = {
    "kaufpreis": "Kaufpreis €",
    "cf_vor_monat": "CF vor Steuern €/Monat",
    "bruttorendite": "IST-Bruttorendite",
}

# Reihenfolge = Dringlichkeit
UEBERFAELLIG, HEUTE, MELDUNG, DATEN = "überfällig", "heute fällig", "Preis-Meldung", "Daten fehlen"
DRINGLICHKEIT = [UEBERFAELLIG, HEUTE, MELDUNG, DATEN]
ANZEIGE = {
    UEBERFAELLIG: ":red[:material/alarm:]",
    HEUTE: ":orange[:material/today:]",
    MELDUNG: ":blue[:material/notifications:]",
    DATEN: ":gray[:material/help:]",
}
MAX_AKTIONEN = 8


@dataclass
class VerlaufPunkt:
    datum: str  # JJJJ-MM-TT HH:MM
    label: str
    werte: dict[str, float | None]


def analyse_verlauf(analysen: list[dict], property_id: int) -> list[VerlaufPunkt]:
    """Gespeicherte Analysen eines Objekts, älteste zuerst. ``analysen`` wie ``Storage.list_analyses``."""
    punkte = []
    for a in sorted((x for x in analysen if x["property_id"] == property_id), key=lambda x: (x["created"], x["id"])):
        try:
            s = json.loads(a["results_json"]).get("zusammenfassung", {})
        except (TypeError, ValueError):
            continue  # beschädigte Zeile überspringen statt abbrechen
        werte = {k: (float(s[k]) if isinstance(s.get(k), (int, float)) else None) for k in KENNZAHLEN}
        punkte.append(VerlaufPunkt(a["created"][:16].replace("T", " "), a.get("label") or "", werte))
    return punkte


def mit_verlauf(analysen: list[dict]) -> dict[int, int]:
    """Objekt-ID → Anzahl gespeicherter Analysen (nur Objekte mit mindestens zwei Ständen)."""
    zaehler: dict[int, int] = {}
    for a in analysen:
        zaehler[a["property_id"]] = zaehler.get(a["property_id"], 0) + 1
    return {k: v for k, v in zaehler.items() if v >= 2}


@dataclass
class PreisTrend:
    key: str
    titel: str
    url: str | None
    erster: float
    letzter: float
    von: str
    bis: str
    punkte: int

    @property
    def aenderung(self) -> float:
        return self.letzter / self.erster - 1 if self.erster else 0.0


def preis_trends(verlauf: list[dict]) -> list[PreisTrend]:
    """Je Inserat erster und letzter beobachteter Preis; stärkste Senkung zuerst. ``verlauf`` = Storage.preisverlauf()."""
    je_key: dict[str, list[dict]] = {}
    for z in verlauf:
        if z.get("preis") is not None:
            je_key.setdefault(z["key"], []).append(z)
    trends = []
    for key, zeilen in je_key.items():
        zeilen.sort(key=lambda z: (z["datum"], z["id"]))
        a, b = zeilen[0], zeilen[-1]
        trends.append(
            PreisTrend(
                key, b.get("titel") or key, b.get("url"), a["preis"], b["preis"], a["datum"], b["datum"], len(zeilen)
            )
        )
    return sorted(trends, key=lambda t: (t.aenderung, t.titel))


@dataclass
class Aktion:
    art: str
    text: str
    property_id: int | None = None
    seite: str = ""  # Navigationsseite (design.NAVIGATION), auf der man die Aktion erledigt

    @property
    def symbol(self) -> str:
        return ANZEIGE[self.art]


def naechste_aktionen(
    aufgaben: list[dict], meldungen: list[dict], objekte: list[dict], heute: date | None = None
) -> list[Aktion]:
    """Fällige Aufgaben, ungelesene Preis-Meldungen, Objekte mit unbelegten Mieten – dringendste zuerst."""
    tag = (heute or date.today()).isoformat()
    aktionen: list[Aktion] = []
    for t in sorted((t for t in aufgaben if t.get("faellig")), key=lambda t: t["faellig"]):
        if t["faellig"] > tag:
            continue
        art = UEBERFAELLIG if t["faellig"] < tag else HEUTE
        wo = f" – {t['name']}" if t.get("name") else ""
        aktionen.append(
            Aktion(art, f"{t['titel']}{wo} (fällig {t['faellig']})", t.get("property_id"), "Prozess & Aufgaben")
        )
    for m in meldungen:
        aktionen.append(Aktion(MELDUNG, m["text"], None, "Prozess & Aufgaben"))
    for o in objekte:
        if o.get("miete_status") and o["miete_status"] != "belegt":
            if o.get("mietvertrag_vorhanden"):
                # Vertrag liegt vor, belegt die Miete aber nicht (Scan ohne Text, andere Miete, Mietart offen)
                was = "Mietvertrag liegt vor – Kaltmiete und Mietart unter Einheiten bestätigen"
            else:
                was = "Mietverträge anfordern"
            aktionen.append(
                Aktion(DATEN, f"{o['name']}: IST-Mieten {o['miete_status']} – {was}", o.get("id"), "Objekt erfassen")
            )
    aktionen.sort(key=lambda a: DRINGLICHKEIT.index(a.art))
    return aktionen
