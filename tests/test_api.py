"""Zentrale Schnittstelle realestate.api: JSON rein, JSON raus, gleiche Zahlen wie die App."""

from __future__ import annotations

import io
import json

import pytest

from realestate import api
from realestate.config import model_version


def _eingabe(bockau, **annahmen) -> dict:  # noqa: ANN001
    return {"objekt": json.loads(bockau.model_dump_json()), "annahmen": annahmen}


def test_berechnen_liefert_vollstaendiges_json(bockau):
    erg = api.berechnen(_eingabe(bockau))
    assert erg["ok"] and erg["model_version"] == model_version()
    assert erg["eingaben"]["annahmen"]["financing"]["finanzierungsmodus"] == "kaufpreis"  # Projektstandard ergänzt
    assert {"kennzahlen", "meilensteine", "szenarien", "langfrist", "befunde", "warnungen"} <= set(erg)
    assert all(k["formel"] and k["eingaben"] for k in erg["kennzahlen"])
    assert [s["kurz"] for s in erg["szenarien"]["IST"]] == ["Best", "Base", "Worst"]
    json.dumps(erg, default=str)  # vollständig serialisierbar


def test_annahmen_nur_als_abweichung(bockau):
    erg = api.berechnen(_eingabe(bockau, financing={"finanzierungsmodus": "voll", "sollzins": 0.04}))
    a = erg["eingaben"]["annahmen"]["financing"]
    assert (a["finanzierungsmodus"], a["sollzins"]) == ("voll", 0.04)
    assert a["anfangstilgung"] == api.default_assumptions().financing.anfangstilgung  # Rest aus der Konfiguration
    assert erg["finanzierung"]["erwerbseigenkapital"] == 0.0


@pytest.mark.parametrize(
    ("daten", "feld"),
    [
        ({}, "objekt"),
        ({"objekt": {"kaufpreis": "viel"}}, "objekt.kaufpreis"),
        ({"objekt": {}, "annahmen": {"financing": {"finanzierungsmodus": "halb"}}}, "annahmen.financing"),
        ({"objekt": {}, "annahmen": []}, "annahmen"),
        ({"objekt": {}, "szenarien": [1]}, "szenarien"),
    ],
)
def test_ungueltige_eingabe_wird_gemeldet_nicht_gerechnet(daten, feld):
    erg = api.berechnen(daten)
    assert erg["ok"] is False and "kennzahlen" not in erg
    assert any(f["feld"].startswith(feld) for f in erg["fehler"])


def test_kommandozeile(tmp_path, bockau, capsys, monkeypatch):
    datei = tmp_path / "e.json"
    datei.write_text(json.dumps(_eingabe(bockau)), encoding="utf-8")
    assert api.main([str(datei)]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    monkeypatch.setattr("sys.stdin", io.StringIO("kein json"))
    assert api.main([]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    monkeypatch.setattr("sys.stdin", io.StringIO("{}"))
    assert api.main([]) == 1
