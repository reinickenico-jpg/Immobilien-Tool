"""Fokus-Modus: Seiten ausblenden ohne sie unerreichbar zu machen; Seitenaufrufe nur lokal und je Wechsel zählen."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from realestate import fokus
from realestate.storage import Storage
from test_app import offline_machen, seite_oeffnen

st_testing = pytest.importorskip("streamlit.testing.v1")
APP = str(Path(__file__).resolve().parents[1] / "app.py")


@pytest.fixture
def db(tmp_path):  # noqa: ANN001, ANN201
    return Storage(tmp_path / "t.sqlite")


def test_immer_sichtbare_seiten_lassen_sich_nicht_ausblenden(db):
    fokus.ausblenden_speichern(db, ["Makleranfrage", "Dashboard", "Hilfe", "gibt es nicht"])
    assert fokus.ausgeblendet(db) == {"Makleranfrage"}
    assert not fokus.IMMER_SICHTBAR & set(fokus.ausblendbar())
    # alte, inzwischen umbenannte Einträge in der Datenbank stören nicht
    db.kv_set(fokus.KV_AUSGEBLENDET, ["Alte Seite", "Bankgespräch"])
    assert fokus.ausgeblendet(db) == {"Bankgespräch"}


def test_zaehler_und_nutzung(db):
    fokus.aufruf_zaehlen(db, "Analyse", date(2026, 12, 1))
    fokus.aufruf_zaehlen(db, "Analyse", date(2026, 12, 3))
    fokus.aufruf_zaehlen(db, "Vergleich", date(2026, 12, 2))
    n = fokus.nutzung(db)
    assert [z.titel for z in n[:2]] == ["Analyse", "Vergleich"]
    assert n[0].anzahl == 2 and n[0].zuletzt == "2026-12-03"
    assert len(n) == len(fokus.ausblendbar()) + len(fokus.IMMER_SICHTBAR)  # nie geöffnete Seiten mit 0
    assert n[-1].anzahl == 0
    fokus.zaehler_zuruecksetzen(db)
    assert all(z.anzahl == 0 for z in fokus.nutzung(db))


def test_ausgeblendete_seite_bleibt_erreichbar_und_zaehler_zaehlt_wechsel(tmp_path, monkeypatch):
    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    offline_machen(monkeypatch)
    db = Storage(tmp_path / "immo.sqlite")
    fokus.ausblenden_speichern(db, ["Makleranfrage"])
    at = st_testing.AppTest.from_file(APP, default_timeout=120).run()
    assert not at.exception
    at.run()  # erneuter Klick auf derselben Seite zählt nicht
    seite_oeffnen(at, "Makleranfrage")  # ausgeblendet, aber per Link erreichbar
    assert not at.exception
    assert any(t.value == "Makleranfrage" or "Makler" in t.value for t in at.title)
    aufrufe = db.kv_get(fokus.KV_AUFRUFE)
    assert aufrufe["Dashboard"]["anzahl"] == 1
    assert aufrufe["Makleranfrage"]["anzahl"] == 1
