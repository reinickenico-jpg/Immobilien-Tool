"""Neue Analyse in sechs Schritten (Teil 2 der Anforderungen): Reihenfolge, Zuordnung offener Angaben und Fortschritt.

Ohne Streamlit, damit testbar. Offene Angaben kommen aus ``eingabe.fehlende_angaben`` (eine Quelle); hier werden sie
nur dem Schritt zugeordnet, in dem man sie einträgt. Ein Schritt gilt als erledigt, wenn er mindestens einmal
gespeichert wurde und keine *wichtige* Angabe mehr offen ist.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from .eingabe import Fehlend, fehlende_angaben
from .models import Property


@dataclass(frozen=True)
class Schritt:
    titel: str
    icon: str
    kurz: str  # was man in diesem Schritt einträgt
    felder: tuple[str, ...] = ()  # Anfänge der Feldnamen aus eingabe.fehlende_angaben


SCHRITTE: tuple[Schritt, ...] = (
    Schritt(
        "Objekt",
        ":material/home:",
        "Bezeichnung, Adresse, Bundesland, Baujahr, Link",
        ("Bundesland", "Baujahr", "Adresse"),
    ),
    Schritt(
        "Kaufpreis & Nebenkosten",
        ":material/euro:",
        "Kaufpreis, Provision, weitere Erwerbskosten",
        ("Kaufpreis", "Provision"),
    ),
    Schritt(
        "Einheiten & Mieten",
        ":material/apartment:",
        "Wohnungen mit Fläche, IST-Miete, Mietart und Hausgeld",
        ("Einheiten", "Wohnfläche", "IST-Miete", "Mietart", "Hausgeld"),
    ),
    Schritt("Gebäude & Zustand", ":material/construction:", "Energie, WEG-Rücklage, Sanierung, Renovierung, Mängel"),
    Schritt("Finanzierung", ":material/account_balance:", "Eigenkapital, Sollzins, Tilgung, Zinsbindung"),
    Schritt("Prüfen & Ergebnis", ":material/fact_check:", "offene Angaben, Abgleich mit dem Inserat, Notizen"),
)
TITEL: tuple[str, ...] = tuple(s.titel for s in SCHRITTE)
KV_PRAEFIX = "erfassung_schritte:"  # gespeicherte Schritte je Objekt (kv-Speicher, nur lokal)


def schritt(titel: str) -> Schritt:
    return next(s for s in SCHRITTE if s.titel == titel)


def offene_je_schritt(p: Property) -> dict[str, list[Fehlend]]:
    """Offene Angaben je Schritt; was keinem Schritt zugeordnet ist, landet bei „Prüfen & Ergebnis“."""
    out: dict[str, list[Fehlend]] = {t: [] for t in TITEL}
    for f in fehlende_angaben(p):
        ziel = next((s.titel for s in SCHRITTE if any(f.feld.startswith(x) for x in s.felder)), TITEL[-1])
        out[ziel].append(f)
    return out


def erledigt(p: Property, gespeichert: Iterable[str]) -> list[str]:
    """Schritte, die gespeichert wurden und keine wichtige offene Angabe mehr haben (Reihenfolge wie SCHRITTE)."""
    gespeichert = set(gespeichert)
    offen = offene_je_schritt(p)
    return [t for t in TITEL if t in gespeichert and not any(f.kritisch for f in offen[t])]


def fortschritt(p: Property, gespeichert: Iterable[str]) -> float:
    return len(erledigt(p, gespeichert)) / len(SCHRITTE)


def naechster(titel: str) -> str:
    i = TITEL.index(titel)
    return TITEL[min(i + 1, len(TITEL) - 1)]


def erster_offener(p: Property, gespeichert: Iterable[str]) -> str:
    """Wo es nach einem Import oder beim Laden sinnvoll weitergeht: erster Schritt mit wichtiger Lücke, sonst der
    erste noch nicht gespeicherte, sonst „Prüfen & Ergebnis“."""
    offen = offene_je_schritt(p)
    gespeichert = set(gespeichert)
    for t in TITEL:
        if any(f.kritisch for f in offen[t]):
            return t
    return next((t for t in TITEL if t not in gespeichert), TITEL[-1])
