"""Laden der editierbaren Standardparameter (config/defaults.json)."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from .models import Assumptions, Financing, OperatingAssumptions, Projection, TaxProfile
from .pfade import programmordner

ROOT = programmordner()
DEFAULTS_PATH = ROOT / "config" / "defaults.json"

BUNDESLAENDER = [
    "Baden-Württemberg",
    "Bayern",
    "Berlin",
    "Brandenburg",
    "Bremen",
    "Hamburg",
    "Hessen",
    "Mecklenburg-Vorpommern",
    "Niedersachsen",
    "Nordrhein-Westfalen",
    "Rheinland-Pfalz",
    "Saarland",
    "Sachsen",
    "Sachsen-Anhalt",
    "Schleswig-Holstein",
    "Thüringen",
]


@lru_cache(maxsize=1)
def load_defaults(path: str | None = None) -> dict[str, Any]:
    p = Path(path) if path else DEFAULTS_PATH
    with p.open(encoding="utf-8") as fh:
        return json.load(fh)


def model_version() -> str:
    return str(load_defaults()["model_version"])


def regelstand() -> str:
    """„Modell x.y.z“ für Berichte – mit Hinweis, wenn eigene Ampel-Grenzwerte gelten (nachvollziehbares Urteil)."""
    return f"Modell {model_version()}" + (" · eigene Ampel-Grenzwerte" if eigene_ampel() else "")


def grest_table() -> dict[str, float]:
    return dict(load_defaults()["grunderwerbsteuer"])


def default_assumptions() -> Assumptions:
    d = load_defaults()
    fin, bet, st, pr = d["finanzierung"], d["betrieb"], d["steuer"], d["prognose"]
    return Assumptions(
        financing=Financing(
            sollzins=fin["sollzins"],
            tilgungsmodus=fin["tilgungsmodus"],
            anfangstilgung=fin["anfangstilgung"],
            volltilgung_jahre=fin["volltilgung_jahre"],
            zinsbindung_jahre=fin["zinsbindung_jahre"],
            anschlusszins=fin["anschlusszins"],
            eigenkapital=fin["eigenkapital"],
            finanzierungsmodus=fin["finanzierungsmodus"],
            bereitstellungszins_monat=fin["bereitstellungszins_monat"],
            bereitstellungsfreie_monate=fin["bereitstellungsfreie_monate"],
        ),
        operating=OperatingAssumptions(
            mietausfall_quote=bet["mietausfall_quote"],
            private_ruecklage_quote=bet["private_ruecklage_quote_kaufpreis"],
            verwaltung_je_we=bet["verwaltung_je_we_monat"],
            hausgeld_default_je_we=bet["hausgeld_nu_default_je_we_monat"],
            hausgeld_default_anteil_ruecklage=bet["hausgeld_default_anteil_weg_ruecklage"],
            notar_grundbuch_quote=d["erwerb"]["notar_grundbuch_quote"],
            massnahmen_puffer_quote=d["massnahmen"]["kostenpuffer_quote"],
        ),
        tax=TaxProfile(
            veranlagung=st["veranlagung"],
            jahresbrutto=st["jahresbrutto"],
            kirchensteuerpflichtig=st["kirchensteuerpflichtig"],
            kirchensteuer_satz=st["kirchensteuer_satz"],
            gesetzlich_versichert=st["gesetzlich_versichert"],
            grenzsteuersatz_vereinfacht=st["grenzsteuersatz_vereinfacht"],
            gebaeudeanteil=st["gebaeudeanteil"],
            tarifjahr=st["tarifjahr"],
        ),
        projection=Projection(
            jahre=pr["jahre"],
            mietsteigerung_pa=pr["mietsteigerung_pa"],
            kostensteigerung_pa=pr["kostensteigerung_pa"],
            wertsteigerung_pa=pr["wertsteigerung_pa"],
        ),
    )


# Eigene Ampel-Grenzwerte des Nutzers (Einstellungen, lokal gespeichert). Die Oberfläche setzt sie zu Beginn jedes
# Laufs aus der Datenbank; leer = Standardwerte aus config/defaults.json.
_eigene_ampel: dict[str, dict[str, float]] = {}
AMPEL_STUFEN = ("gruen", "gelb", "rot")
# Die Zielkriterien hängen an zwei Ampeln: wer dort eigene Grenzen setzt, ändert auch die Ziele (gleiche Werte wie
# in den Standardwerten, damit Ampel und Urteil nie auseinanderlaufen).
ZIEL_AUS_AMPEL = {
    "bruttorendite_bevorzugt": ("bruttorendite", "gruen"),
    "bruttorendite_min": ("bruttorendite", "gelb"),
    "bruttorendite_pruefbereich_unten": ("bruttorendite", "rot"),
    "dscr_min": ("dscr_vor", "gruen"),
}


def standard_ampel() -> dict[str, dict[str, float]]:
    return {k: dict(v) for k, v in load_defaults()["ampel"].items()}


def ampel_pruefen(werte: dict[str, dict[str, float]]) -> list[str]:
    """Fehler in eigenen Grenzwerten: unbekannte Kennzahl, fehlender Wert oder Reihenfolge nicht grün ≥ gelb ≥ rot."""
    fehler: list[str] = []
    standard = standard_ampel()
    for key, t in werte.items():
        if key not in standard:
            fehler.append(f"Unbekannte Kennzahl „{key}“.")
            continue
        if any(t.get(s) is None for s in AMPEL_STUFEN):
            fehler.append(f"{key}: alle drei Grenzen angeben.")
            continue
        if not t["gruen"] >= t["gelb"] >= t["rot"]:
            fehler.append(f"{key}: Reihenfolge muss grün ≥ gelb ≥ rot sein.")
    return fehler


def setze_eigene_ampel(werte: dict[str, dict[str, float]] | None) -> None:
    """Eigene Grenzwerte übernehmen (ungültige oder leere Angaben → Standardwerte)."""
    global _eigene_ampel
    werte = {k: {s: float(t[s]) for s in AMPEL_STUFEN} for k, t in (werte or {}).items() if isinstance(t, dict)}
    _eigene_ampel = {} if ampel_pruefen(werte) else werte


def eigene_ampel() -> dict[str, dict[str, float]]:
    """Nur die vom Standard abweichenden Grenzwerte (leer = Standard)."""
    standard = standard_ampel()
    return {k: dict(v) for k, v in _eigene_ampel.items() if v != standard.get(k)}


# Anzeige in den Einstellungen: Bezeichnung, Einheit und Umrechnung Tabelle → gespeicherter Wert.
AMPEL_KENNZAHLEN = {
    "bruttorendite": ("Bruttorendite", "%", 100),
    "nettorendite_nach_ruecklagen": ("Nettorendite nach Rücklagen", "%", 100),
    "dscr_vor": ("DSCR vor Rücklagen", "Faktor", 1),
    "cf_vor_steuern_monat": ("Cashflow operativ (vor Steuern) / Monat", "€", 1),
    "cf_nach_steuern_monat": ("Cashflow nach Steuern / Monat", "€", 1),
    "eigenkapitalrendite": ("Eigenkapitalrendite (Jahr 1)", "%", 100),
}


def ampel_als_tabelle() -> list[dict]:
    """Aktuelle Grenzwerte als Zeilen für die Eingabetabelle (Prozentwerte in %)."""
    t = ampel_thresholds()
    return [
        {"key": key, "kennzahl": name, "einheit": einheit, **{s: round(t[key][s] * faktor, 4) for s in AMPEL_STUFEN}}
        for key, (name, einheit, faktor) in AMPEL_KENNZAHLEN.items()
        if key in t
    ]


def ampel_aus_tabelle(zeilen: list[dict]) -> dict[str, dict[str, float | None]]:
    """Zeilen der Eingabetabelle zurück in gespeicherte Werte (leere Zelle bleibt leer, nie 0)."""
    werte: dict[str, dict[str, float | None]] = {}
    for z in zeilen:
        key = z.get("key")
        if key not in AMPEL_KENNZAHLEN:
            continue
        faktor = AMPEL_KENNZAHLEN[key][2]
        werte[key] = {
            s: None if z.get(s) is None or z.get(s) != z.get(s) else float(z[s]) / faktor for s in AMPEL_STUFEN
        }
    return werte


def ampel_thresholds() -> dict[str, dict[str, float]]:
    return {**standard_ampel(), **{k: dict(v) for k, v in _eigene_ampel.items()}}


def ziele() -> dict[str, float]:
    z = dict(load_defaults()["ziele"])
    for ziel, (key, stufe) in ZIEL_AUS_AMPEL.items():
        if key in _eigene_ampel:
            z[ziel] = _eigene_ampel[key][stufe]
    return z
