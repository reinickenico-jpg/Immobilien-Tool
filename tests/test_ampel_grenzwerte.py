"""Eigene Ampel-Grenzwerte: Ampel, Zielkriterien, Prüfung, Rechen-Cache, Einstellungen."""

from __future__ import annotations

import pytest

from realestate import config, rechencache
from realestate.config import (
    ampel_als_tabelle,
    ampel_aus_tabelle,
    ampel_pruefen,
    ampel_thresholds,
    eigene_ampel,
    regelstand,
    setze_eigene_ampel,
    standard_ampel,
    ziele,
)
from realestate.scoring import ampel


def test_eigene_grenzen_wirken_auf_ampel_und_ziele():
    assert ampel(0.095, "bruttorendite") == "gelb"
    eigen = {
        "bruttorendite": {"gruen": 0.08, "gelb": 0.06, "rot": 0.05},
        "dscr_vor": {"gruen": 1.3, "gelb": 1.1, "rot": 1},
    }
    setze_eigene_ampel(eigen)
    assert ampel(0.095, "bruttorendite") == "gruen"
    z = ziele()
    assert (z["bruttorendite_bevorzugt"], z["bruttorendite_min"], z["bruttorendite_pruefbereich_unten"]) == (
        0.08,
        0.06,
        0.05,
    )
    assert z["dscr_min"] == 1.3
    assert ampel_thresholds()["cf_nach_steuern_monat"] == standard_ampel()["cf_nach_steuern_monat"]
    assert set(eigene_ampel()) == {"bruttorendite", "dscr_vor"} and "eigene Ampel-Grenzwerte" in regelstand()
    setze_eigene_ampel(None)
    assert ziele() == dict(config.load_defaults()["ziele"]) and "eigene" not in regelstand()


def test_ungueltige_grenzen_werden_abgelehnt():
    assert ampel_pruefen({"bruttorendite": {"gruen": 0.05, "gelb": 0.09, "rot": 0.07}}) == [
        "bruttorendite: Reihenfolge muss grün ≥ gelb ≥ rot sein."
    ]
    assert "alle drei" in ampel_pruefen({"dscr_vor": {"gruen": 1.2, "gelb": None, "rot": 1.0}})[0]
    assert "Unbekannte" in ampel_pruefen({"irgendwas": {"gruen": 1, "gelb": 0, "rot": 0}})[0]
    setze_eigene_ampel({"bruttorendite": {"gruen": 0.05, "gelb": 0.09, "rot": 0.07}})  # falsch → Standard
    assert eigene_ampel() == {}


def test_tabelle_in_prozent_hin_und_zurueck():
    zeilen = ampel_als_tabelle()
    brutto = next(z for z in zeilen if z["key"] == "bruttorendite")
    assert (brutto["einheit"], brutto["gruen"]) == ("%", 10.0)
    werte = ampel_aus_tabelle(zeilen)
    assert werte["bruttorendite"]["gruen"] == pytest.approx(0.10)
    assert werte["cf_nach_steuern_monat"] == standard_ampel()["cf_nach_steuern_monat"]
    brutto["gelb"] = float("nan")  # geleerte Zelle bleibt leer, nie 0
    assert ampel_aus_tabelle(zeilen)["bruttorendite"]["gelb"] is None


def test_eigene_grenzen_aendern_den_rechencache_schluessel(bockau, ass):
    vorher = rechencache.schluessel(bockau, ass)
    setze_eigene_ampel({"bruttorendite": {"gruen": 0.08, "gelb": 0.06, "rot": 0.05}})
    assert rechencache.schluessel(bockau, ass) != vorher
    setze_eigene_ampel(standard_ampel())  # gleich dem Standard → kein Unterschied
    assert rechencache.schluessel(bockau, ass) == vorher


def test_einstellungen_ampel_in_der_app(tmp_path, monkeypatch):
    from streamlit.testing import v1 as st_testing
    from tests.test_app import APP, offline_machen, seite_oeffnen

    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    offline_machen(monkeypatch)
    from seiten.basis import AMPEL_KEY, db

    db.kv_set(AMPEL_KEY, {"bruttorendite": {"gruen": 0.08, "gelb": 0.06, "rot": 0.05}})
    at = st_testing.AppTest.from_file(APP, default_timeout=120).run()
    seite_oeffnen(at, "Einstellungen")
    assert not at.exception
    assert any("eigene Grenzwerte aktiv" in m.value for m in at.markdown)
    [b for b in at.button if b.label == "Auf Standardwerte zurücksetzen"][0].click().run()
    assert not at.exception and db.kv_get(AMPEL_KEY) is None and eigene_ampel() == {}
