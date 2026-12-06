"""Abgleich eines erneuten Imports mit dem gespeicherten Objekt (Roadmap #23) – ohne Streamlit.

Ruft man ein bereits gespeichertes Inserat erneut ab, darf der Import die eigenen Korrekturen nicht still
überschreiben (z. B. belegte Mieten aus dem Mietvertrag). Deshalb:

- **Neu gefundene Werte** (gespeichert unbekannt, Import bekannt) werden ergänzt.
- **Widersprüche** (beide bekannt, aber verschieden) entscheidet der Nutzer je Feld. Standard ist der gespeicherte
  Wert, weil er geprüft sein kann.
- **Fehlende Werte im Import** löschen nie einen gespeicherten Wert.
- **Einheiten/Mieten** gelten als ein Block: Der Import ersetzt sie nur, wenn der Nutzer das wählt.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .formatting import eur, num, pct
from .models import Property

ALT, NEU = "gespeichert", "Import"
EINHEITEN = "units"

# (Feld, Bezeichnung, Formatierer)
FELDER: list[tuple[str, str, str]] = [
    ("name", "Bezeichnung", "text"),
    ("adresse", "Adresse", "text"),
    ("plz", "PLZ", "text"),
    ("ort", "Ort", "text"),
    ("bundesland", "Bundesland", "text"),
    ("kaufpreis", "Kaufpreis", "eur"),
    ("provision_quote", "Provision", "pct"),
    ("provision_fest", "Provision (fester Betrag)", "eur"),
    ("baujahr", "Baujahr", "int"),
    ("heizung", "Heizung", "text"),
    ("energieklasse", "Energieklasse", "text"),
    ("energiekennwert", "Energiekennwert kWh/(m²a)", "num"),
    ("stellplaetze", "Stellplätze", "int"),
    ("erbbaurecht", "Erbbaurecht", "bool"),
    ("denkmal", "Denkmal", "bool"),
    ("erhaltungssatzung", "Erhaltungs-/Milieuschutzsatzung", "bool"),
    ("sanierungsgebiet", "Sanierungsgebiet", "bool"),
    ("angegebene_wohnflaeche_gesamt", "Wohnfläche laut Inserat", "num"),
    ("angegebene_miete_gesamt", "Miete laut Inserat / Monat", "eur"),
]
TOLERANZ = 0.005  # relative Abweichung, ab der Zahlen als verschieden gelten (Rundung im Inserat)


def _leer(v: object) -> bool:
    return v is None or (isinstance(v, str) and not v.strip()) or (isinstance(v, float) and math.isnan(v))


def _gleich(a: object, b: object) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= TOLERANZ * max(abs(a), abs(b), 1)
    return " ".join(str(a).casefold().split()) == " ".join(str(b).casefold().split())


def text(v: object, art: str) -> str:
    if _leer(v):
        return "unbekannt"
    if art == "eur":
        return eur(float(v), 0)
    if art == "pct":
        return pct(float(v))
    if art == "num":
        return num(float(v))
    if art == "int":
        return str(int(v))
    if art == "bool":
        return "ja" if v else "nein"
    return str(v)


def einheiten_text(p: Property) -> str:
    if not p.units:
        return "keine Einheiten"
    mieten = [u.ist_miete for u in p.units if u.ist_miete is not None]
    summe = f", IST-Miete {eur(sum(mieten), 0)}" if mieten else ", IST-Mieten unbekannt"
    belegt = sum(1 for u in p.units if getattr(u, "mietart", None) and u.mietart.value != "unklar")
    return f"{len(p.units)} Einheit(en){summe}, Mietart bei {belegt} geklärt"


@dataclass
class Unterschied:
    feld: str
    bezeichnung: str
    alt: str
    neu: str
    beleg: str = ""


@dataclass
class Abgleich:
    widersprueche: list[Unterschied] = field(default_factory=list)
    ergaenzt: list[Unterschied] = field(default_factory=list)  # gespeichert unbekannt, Import bekannt
    nur_gespeichert: list[str] = field(default_factory=list)  # Import fand nichts, gespeicherter Wert bleibt

    @property
    def hat_widersprueche(self) -> bool:
        return bool(self.widersprueche)


def _beleg(neu: Property, feld: str) -> str:
    ev = neu.evidence.get(feld)
    if not ev:
        return ""
    return (ev.auszug or ev.wert or "")[:160]


def vergleichen(alt: Property, neu: Property) -> Abgleich:
    ab = Abgleich()
    for feld_, bez, art in FELDER:
        a, n = getattr(alt, feld_), getattr(neu, feld_)
        if feld_ == "name" and n == Property.model_fields["name"].default:
            continue  # Platzhaltername ist keine Information
        if _leer(n):
            if not _leer(a):
                ab.nur_gespeichert.append(bez)
            continue
        if _leer(a):
            ab.ergaenzt.append(Unterschied(feld_, bez, text(a, art), text(n, art), _beleg(neu, feld_)))
        elif not _gleich(a, n):
            ab.widersprueche.append(Unterschied(feld_, bez, text(a, art), text(n, art), _beleg(neu, feld_)))
    if neu.units and alt.units and einheiten_text(alt) != einheiten_text(neu):
        ab.widersprueche.append(
            Unterschied(EINHEITEN, "Einheiten und Mieten", einheiten_text(alt), einheiten_text(neu), "")
        )
    elif neu.units and not alt.units:
        ab.ergaenzt.append(Unterschied(EINHEITEN, "Einheiten und Mieten", "keine Einheiten", einheiten_text(neu)))
    return ab


def zusammenfuehren(alt: Property, neu: Property, wahl: dict[str, str] | None = None) -> Property:
    """Gespeichertes Objekt plus Import: ergänzt Lücken, Widersprüche nach ``wahl`` (Standard: gespeichert)."""
    wahl = wahl or {}
    ergebnis = alt.model_copy(deep=True)
    for feld_, _bez, _art in FELDER:
        a, n = getattr(alt, feld_), getattr(neu, feld_)
        if feld_ == "name" and n == Property.model_fields["name"].default:
            continue
        if _leer(n):
            continue
        if _leer(a) or (not _gleich(a, n) and wahl.get(feld_) == NEU):
            setattr(ergebnis, feld_, n)
            if feld_ in neu.evidence:
                ergebnis.evidence[feld_] = neu.evidence[feld_]
    if neu.units and (not alt.units or wahl.get(EINHEITEN) == NEU):
        ergebnis.units = [u.model_copy(deep=True) for u in neu.units]
    # Herkunft des Imports immer aktualisieren (URL, Abrufdatum), Belege nur ergänzen
    ergebnis.url = neu.url or alt.url
    ergebnis.listing_id = neu.listing_id or alt.listing_id
    ergebnis.abrufdatum = neu.abrufdatum or alt.abrufdatum
    for k, ev in neu.evidence.items():
        ergebnis.evidence.setdefault(k, ev)
    return ergebnis
