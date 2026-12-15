"""Zentrale Schnittstelle für externe Anwendungen und KI: JSON rein, JSON raus – ohne Oberfläche.

Rechnet mit denselben Funktionen wie App, Bericht und Export (``pipeline.run``, ``kennzahlen``, ``cockpit``,
``langfrist``). Es werden keine Daten gespeichert, keine Netzabrufe gemacht und keine externen Aktionen ausgelöst.

Eingabe::

    {
      "objekt": {...},                  # Property (Pflicht), Felder wie im JSON-Export unter "objekt"
      "annahmen": {...},                # optional: nur Abweichungen von config/defaults.json, z. B.
                                        # {"financing": {"sollzins": 0.04, "finanzierungsmodus": "voll"}}
      "szenarien": {...}                # optional: eigene Werte je Szenario wie im Investmentrechner
    }

Ausgabe: ``ok``, Versionen, die vollständigen Eingaben (mit ergänzten Standardwerten), Finanzierung, Kennzahlen mit
Formel und Eingangswerten, Meilensteine, Szenario-Matrix, Befunde und Warnungen. Bei ungültiger Eingabe
``ok = false`` und ``fehler`` (Feld und Grund) – nie eine Rechnung mit still ergänzten Nullen.

Aufruf von der Kommandozeile: ``python -m realestate.api eingabe.json`` (oder Eingabe über stdin).
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from . import __version__, cockpit, kennzahlen, langfrist, verkauf
from .config import default_assumptions, model_version, regelstand
from .models import Assumptions, Property
from .pipeline import run

API_VERSION = "1"


def _zusammenfuehren(basis: dict, abweichung: dict) -> dict:
    """Abweichungen feldweise in die Standardannahmen übernehmen (verschachtelt)."""
    out = dict(basis)
    for k, v in abweichung.items():
        out[k] = _zusammenfuehren(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def _fehler(e: ValidationError, bereich: str) -> list[dict]:
    return [{"feld": f"{bereich}." + ".".join(str(x) for x in f["loc"]), "grund": f["msg"]} for f in e.errors()]


def eingaben_lesen(daten: dict) -> tuple[Property | None, Assumptions | None, list[dict]]:
    """Objekt und Annahmen aus dem JSON; Annahmen = Standard aus config/defaults.json + Abweichungen."""
    fehler: list[dict] = []
    if not isinstance(daten, dict) or not isinstance(daten.get("objekt"), dict):
        return None, None, [{"feld": "objekt", "grund": "Pflichtangabe fehlt (JSON-Objekt erwartet)."}]
    prop = ass = None
    try:
        prop = Property.model_validate(daten["objekt"])
    except ValidationError as e:
        fehler += _fehler(e, "objekt")
    abweichung = daten.get("annahmen")
    abweichung = {} if abweichung is None else abweichung
    if not isinstance(abweichung, dict):
        fehler.append({"feld": "annahmen", "grund": "JSON-Objekt erwartet."})
    else:
        try:
            basis = json.loads(default_assumptions().model_dump_json())
            ass = Assumptions.model_validate(_zusammenfuehren(basis, abweichung))
        except ValidationError as e:
            fehler += _fehler(e, "annahmen")
    return prop, ass, fehler


def berechnen(daten: dict) -> dict[str, Any]:
    """Komplette Analyse als JSON-fähiges dict."""
    kopf = {"api_version": API_VERSION, "app_version": __version__, "model_version": model_version()}
    prop, ass, fehler = eingaben_lesen(daten)
    specs_eigen = daten.get("szenarien") if isinstance(daten, dict) else None
    if specs_eigen is not None and not isinstance(specs_eigen, dict):
        fehler.append({"feld": "szenarien", "grund": "JSON-Objekt erwartet."})
    if fehler or prop is None or ass is None:
        return {**kopf, "ok": False, "fehler": fehler}
    specs = cockpit.szenario_specs(specs_eigen)
    a = run(prop, ass)
    f = a.fin
    rows = a.projection.get("zeilen", [])
    ex = verkauf.berechnen(prop, ass, f, zeilen=rows) if rows else None
    matrix = cockpit.szenario_matrix(prop, ass, specs)
    return {
        **kopf,
        "ok": True,
        "regelstand": regelstand(),
        "eingaben": {"objekt": json.loads(prop.model_dump_json()), "annahmen": json.loads(ass.model_dump_json())},
        "zusammenfassung": a.summary(),
        "finanzierung": {
            "finanzierungsmodus": f.finanzierungsmodus,
            "erwerbseigenkapital": f.erwerbseigenkapital,
            "eigenkapitalbedarf": f.eigenkapital,
            "darlehen": f.darlehen,
            "gesamtkapitalbedarf": f.gesamtkapitalbedarf,
            "rate_monat": f.rate,
        },
        "kennzahlen": [asdict(k) for k in kennzahlen.uebersicht(a, rows, ex)],
        "meilensteine": [asdict(m) for m in kennzahlen.meilensteine(rows, ex)],
        "szenarien": {
            basis: [{"kurz": cockpit.SZENARIO_KURZ.get(e.name, e.name), **asdict(e)} for e in liste]
            for basis, liste in matrix.items()
        },
        "langfrist": [
            {"name": s.name, "meilensteine": [asdict(m) for m in s.meilensteine], "hinweise": s.hinweise}
            for s in langfrist.vergleichen(prop, ass, specs)
        ],
        "befunde": a.befunde,
        "warnungen": sorted(set(f.warnungen + a.tax.warnungen + a.projection.get("warnungen", []))),
    }


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    try:
        text = Path(args[0]).read_text(encoding="utf-8") if args else sys.stdin.read()
        daten = json.loads(text)
    except (OSError, json.JSONDecodeError) as e:
        print(json.dumps({"ok": False, "fehler": [{"feld": "eingabe", "grund": str(e)}]}, ensure_ascii=False))
        return 2
    ergebnis = berechnen(daten)
    print(json.dumps(ergebnis, ensure_ascii=False, indent=2, default=str))
    return 0 if ergebnis["ok"] else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
