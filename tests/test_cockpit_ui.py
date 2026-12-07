"""Oberfläche des Anlage-Cockpits mit fiktiven Beispieldaten: Filter, Statuswechsel, Rechner, Vergleich (ohne Netz)."""

from __future__ import annotations

from pathlib import Path

import pytest

from realestate import cockpit
from realestate.storage import Storage
from test_app import offline_machen, seite_oeffnen

st_testing = pytest.importorskip("streamlit.testing.v1")
APP = str(Path(__file__).resolve().parents[1] / "app.py")


@pytest.fixture
def app_mit_beispielen(tmp_path, monkeypatch):  # noqa: ANN001, ANN201
    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    offline_machen(monkeypatch)
    at = st_testing.AppTest.from_file(APP, default_timeout=120).run()
    next(b for b in at.button if b.label.startswith("Beispieldaten laden")).click().run()
    assert not at.exception
    return at, Storage(tmp_path / "immo.sqlite")


def test_dashboard_karten_filter_und_status(app_mit_beispielen):
    at, db = app_mit_beispielen
    assert at.metric[0].value == "5"
    assert any("Beispieldaten" in m.value for m in at.markdown)  # einmal oben gekennzeichnet
    # Filter „nur Favoriten“ → zwei Beispielobjekte
    at.toggle(key="ck_fav").set_value(True).run()
    assert not at.exception
    assert sum(1 for b in at.button if b.label == "Akte") == 2
    at.toggle(key="ck_fav").set_value(False).run()
    # Statuswechsel über die Karte wird dauerhaft gespeichert
    pid = next(i for i in cockpit.beispieldaten_ids(db) if db.load_property(i).name.endswith("Magdeburg-Stadtfeld"))
    at.selectbox(key=f"st_{pid}").select("Vorauswahl").run()
    assert not at.exception
    assert next(p for p in db.list_properties() if p["id"] == pid)["status"] == "Vorauswahl"


def test_objektakte_weiter_und_notiz(app_mit_beispielen):
    at, db = app_mit_beispielen
    seite_oeffnen(at, "Objektakte")
    assert not at.exception
    pid = at.selectbox(key="akte_objekt").value
    vorher = next(p for p in db.list_properties() if p["id"] == pid)["status"]
    next(b for b in at.button if b.label.startswith("Weiter:")).click().run()
    assert not at.exception
    nachher = next(p for p in db.list_properties() if p["id"] == pid)["status"]
    assert cockpit.KAUFPROZESS.index(nachher) == cockpit.KAUFPROZESS.index(vorher) + 1
    at.text_area(key=f"akte_notiz_text_{pid}").input("Rückruf Hausverwaltung wegen Rücklage")
    next(b for b in at.button if b.label == "Notiz speichern").click().run()
    assert not at.exception
    assert cockpit.akte_laden(db, pid).notizen[0].text == "Rückruf Hausverwaltung wegen Rücklage"


def test_rechner_und_vergleich(app_mit_beispielen):
    at, _ = app_mit_beispielen
    seite_oeffnen(at, "Investmentrechner")
    assert not at.exception
    cf = next(m for m in at.metric if m.label == "Cashflow / Monat").value
    at.number_input(key="rechner_kaufpreis").set_value(100_000.0).run()
    assert not at.exception
    assert next(m for m in at.metric if m.label == "Cashflow / Monat").value != cf
    assert any(m.label == "Maximaler Kaufpreis" for m in at.metric)
    seite_oeffnen(at, "Vergleich")
    assert not at.exception
    assert len(at.multiselect[0].value) == 4  # höchstens vier Objekte
    assert any(s.value == "Gewichtete Bewertung" for s in at.subheader)


def test_objektakte_leere_zellen_ohne_none(app_mit_beispielen):
    # Regression: leere Fristen erschienen als „None“ – pd.to_datetime allein reicht nicht,
    # Streamlit zeigt leere Zellen nur mit gesetztem Platzhalter anders an
    from seiten.akte import LEERE_ZELLE

    at, _ = app_mit_beispielen
    seite_oeffnen(at, "Objektakte")
    assert not at.exception
    tabellen = [e for e in at.dataframe if e.proto.editing_mode]
    assert tabellen, "keine Eingabetabelle gefunden"
    assert all(e.proto.placeholder == LEERE_ZELLE for e in tabellen)
