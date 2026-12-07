"""Zwischenspeicher für vollständige Analysen: ein Objekt wird nur neu gerechnet, wenn sich etwas ändert.

Der Schlüssel ist ein Fingerabdruck aus *allen* Eingaben – Objekt, Annahmen (inkl. Steuerprofil), übrige
Argumente von ``pipeline.run`` und den Rechenregeln aus ``config/defaults.json`` samt Modell-Version. Ändert sich
irgendetwas davon, passt der Schlüssel nicht mehr und es wird neu gerechnet; alte Einträge verdrängt das LRU-Prinzip.

Gedacht für Seiten, die viele Objekte auf einmal rechnen (Dashboard, Vergleich, Schnellcheck). Die zurückgegebenen
Ergebnisse werden geteilt und dürfen vom Aufrufer nicht verändert werden."""

from __future__ import annotations

import hashlib
import json
import threading
from collections import OrderedDict
from dataclasses import asdict, is_dataclass
from functools import lru_cache
from typing import Any

from .config import eigene_ampel, load_defaults
from .models import Assumptions, Property
from .pipeline import FullAnalysis, run

MAX_EINTRAEGE = 512  # reicht für mehrere hundert Objekte mit und ohne Prognose
_speicher: OrderedDict[str, FullAnalysis] = OrderedDict()
_sperre = threading.Lock()  # mehrere Browser-Tabs = mehrere Threads
statistik = {"treffer": 0, "gerechnet": 0}


def _text(wert: Any) -> str:
    if wert is None:
        return "null"
    if hasattr(wert, "model_dump_json"):
        return wert.model_dump_json()
    if is_dataclass(wert) and not isinstance(wert, type):
        wert = asdict(wert)
    return json.dumps(wert, sort_keys=True, default=str, ensure_ascii=False)


@lru_cache(maxsize=1)
def _standardregeln() -> str:
    """Fingerabdruck der Rechenregeln (gleiche Lebensdauer wie der Konfigurations-Cache in ``load_defaults``)."""
    return hashlib.sha256(_text(load_defaults()).encode("utf-8")).hexdigest()


def _regeln() -> str:
    """Standardregeln plus eigene Ampel-Grenzwerte (sie ändern Urteil und Ampeln, also auch den Schlüssel)."""
    return _standardregeln() + _text(eigene_ampel())


def schluessel(prop: Property, ass: Assumptions, **kwargs: Any) -> str:
    teile = [_regeln(), _text(prop), _text(ass)] + [f"{k}={_text(v)}" for k, v in sorted(kwargs.items())]
    return hashlib.sha256("\x1f".join(teile).encode("utf-8")).hexdigest()


def analyse(prop: Property, ass: Assumptions, **kwargs: Any) -> FullAnalysis:
    """Wie ``pipeline.run``, aber aus dem Zwischenspeicher, solange sich keine Eingabe geändert hat."""
    k = schluessel(prop, ass, **kwargs)
    with _sperre:
        if k in _speicher:
            _speicher.move_to_end(k)
            statistik["treffer"] += 1
            return _speicher[k]
    ergebnis = run(prop, ass, **kwargs)  # außerhalb der Sperre: andere Tabs warten nicht
    with _sperre:
        _speicher[k] = ergebnis
        _speicher.move_to_end(k)
        while len(_speicher) > MAX_EINTRAEGE:
            _speicher.popitem(last=False)
        statistik["gerechnet"] += 1
    return ergebnis


def leeren() -> None:
    with _sperre:
        _speicher.clear()
        statistik.update(treffer=0, gerechnet=0)
