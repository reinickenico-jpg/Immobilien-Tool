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


def grest_table() -> dict[str, float]:
    return dict(load_defaults()["grunderwerbsteuer"])


def default_assumptions() -> Assumptions:
    d = load_defaults()
    fin, bet, st, pr = d["finanzierung"], d["betrieb"], d["steuer"], d["prognose"]
    return Assumptions(
        financing=Financing(
            sollzins=fin["sollzins"],
            tilgungsmodus=fin.get("tilgungsmodus", "prozent"),
            anfangstilgung=fin["anfangstilgung"],
            volltilgung_jahre=fin.get("volltilgung_jahre", 30),
            zinsbindung_jahre=fin["zinsbindung_jahre"],
            anschlusszins=fin["anschlusszins"],
            eigenkapital=fin["eigenkapital"],
        ),
        operating=OperatingAssumptions(
            mietausfall_quote=bet["mietausfall_quote"],
            private_ruecklage_quote=bet["private_ruecklage_quote_kaufpreis"],
            verwaltung_je_we=bet["verwaltung_je_we_monat"],
            hausgeld_default_je_we=bet["hausgeld_nu_default_je_we_monat"],
            hausgeld_default_anteil_ruecklage=bet["hausgeld_default_anteil_weg_ruecklage"],
            notar_grundbuch_quote=d["erwerb"]["notar_grundbuch_quote"],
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


def ampel_thresholds() -> dict[str, dict[str, float]]:
    return dict(load_defaults()["ampel"])


def ziele() -> dict[str, float]:
    return dict(load_defaults()["ziele"])
