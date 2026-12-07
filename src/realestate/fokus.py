"""Fokus-Modus: selten genutzte Seiten aus der Navigation ausblenden und lokal zählen, welche Seiten genutzt werden.

Ausgeblendete Seiten bleiben erreichbar (Links und Knöpfe anderer Seiten funktionieren weiter) und lassen sich
jederzeit wieder einblenden; es wird nichts gelöscht. Der Zähler liegt nur in der lokalen Datenbank (kv-Speicher)
und verlässt den PC nie – er ist die Grundlage, später gezielt Seiten zusammenzulegen."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from . import design

KV_AUSGEBLENDET = "fokus_ausgeblendet"
KV_AUFRUFE = "fokus_seitenaufrufe"
# ohne diese Seiten kommt man nicht zurück bzw. findet keine Hilfe
IMMER_SICHTBAR = frozenset({"Dashboard", "Einstellungen", "Hilfe"})


def ausblendbar() -> list[str]:
    return [s.titel for s in design.seiten() if s.titel not in IMMER_SICHTBAR]


def ausgeblendet(db: Any) -> set[str]:
    """Gespeicherte Auswahl, bereinigt um unbekannte (z. B. umbenannte) und immer sichtbare Seiten."""
    erlaubt = set(ausblendbar())
    return {t for t in db.kv_get(KV_AUSGEBLENDET, []) or [] if t in erlaubt}


def ausblenden_speichern(db: Any, titel: list[str]) -> None:
    erlaubt = set(ausblendbar())
    db.kv_set(KV_AUSGEBLENDET, sorted(t for t in titel if t in erlaubt))


def aufruf_zaehlen(db: Any, titel: str, heute: date | None = None) -> None:
    daten = db.kv_get(KV_AUFRUFE, {}) or {}
    eintrag = daten.get(titel, {"anzahl": 0, "erster": (heute or date.today()).isoformat()})
    eintrag["anzahl"] = int(eintrag.get("anzahl", 0)) + 1
    eintrag["zuletzt"] = (heute or date.today()).isoformat()
    daten[titel] = eintrag
    db.kv_set(KV_AUFRUFE, daten)


@dataclass
class Nutzung:
    titel: str
    bereich: str
    anzahl: int
    zuletzt: str | None
    ausgeblendet: bool


def nutzung(db: Any) -> list[Nutzung]:
    """Alle Seiten mit Aufrufen, meistgenutzte zuerst; nie geöffnete Seiten mit 0 am Ende."""
    daten = db.kv_get(KV_AUFRUFE, {}) or {}
    weg = ausgeblendet(db)
    zeilen = [
        Nutzung(
            s.titel,
            design.bereich(s.titel),
            int(daten.get(s.titel, {}).get("anzahl", 0)),
            daten.get(s.titel, {}).get("zuletzt"),
            s.titel in weg,
        )
        for s in design.seiten()
    ]
    return sorted(zeilen, key=lambda z: -z.anzahl)


def zaehler_zuruecksetzen(db: Any) -> None:
    db.kv_set(KV_AUFRUFE, {})
