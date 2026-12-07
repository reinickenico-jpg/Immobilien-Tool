"""Haushalt und Vermögen fürs Bankgespräch: Kommentar, „verpfändet“, Stichtag, leere Werte nie 0."""

from __future__ import annotations

from datetime import date

import pytest

from realestate import household


def test_verpfaendet_kommentar_und_tabelle():
    data = {"aktiva": {"Girokonten": 5000.0}, "passiva": {}, "kommentare": {"aktiva": {"Girokonten": "Sparkasse"}}}
    zeilen = household.als_zeilen(data, "aktiva", household.AKTIVA)
    giro = zeilen[0]
    assert giro == {"position": "Girokonten", "betrag": 5000.0, "kommentar": "Sparkasse", "verpfaendet": False}
    depot = next(z for z in zeilen if z["position"] == "Wertpapierdepot")
    depot.update(betrag=20000.0, verpfaendet=True, kommentar="  an Bank X abgetreten ")
    neu = household.aus_zeilen(data, "aktiva", zeilen)
    assert neu["verpfaendet"] == ["Wertpapierdepot"]
    assert neu["kommentare"]["aktiva"] == {"Girokonten": "Sparkasse", "Wertpapierdepot": "an Bank X abgetreten"}
    assert neu["aktiva"]["Wertpapierdepot"] == 20000.0 and "Bausparguthaben" not in neu["aktiva"]
    nw = household.net_worth(neu["aktiva"], {"Ratenkredite": 3000.0}, neu["verpfaendet"])
    assert (nw["nettovermoegen"], nw["aktiva_verpfaendet"], nw["aktiva_frei"]) == (22000.0, 20000.0, 5000.0)


def test_ohne_eintraege_keine_null():
    leer = dict.fromkeys(household.AKTIVA)
    assert household.net_worth(leer, {})["nettovermoegen"] is None
    assert household.summarize({}, {"Urlaub": None})["ueberschuss_monat"] is None
    assert household.summarize({"Rente / Pension": 1000.0}, {})["ueberschuss_monat"] == 1000.0


def test_alte_daten_ohne_neue_felder():
    alt = {"einnahmen": {"Rente / Pension": 1000.0}, "ausgaben": {}, "aktiva": {"Girokonten": 1.0}, "passiva": {}}
    assert household.als_zeilen(alt, "einnahmen", household.EINNAHMEN)[3]["kommentar"] == ""
    assert household.net_worth(alt["aktiva"], alt["passiva"])["aktiva_frei"] == 1.0


@pytest.mark.parametrize(
    ("stichtag", "veraltet", "text"),
    [
        (None, True, "Kein Stichtag"),
        ("kaputt", True, "Kein Stichtag"),
        ("2026-11-01", False, "Stand 01.11.2026"),
        ("2026-01-01", True, "340 Tage alt"),
    ],
)
def test_stichtag(stichtag, veraltet, text):
    s = household.stichtag_pruefen(stichtag, heute=date(2026, 12, 7))
    assert s.veraltet is veraltet and text in s.hinweis


def test_bankuebersicht_nennt_freies_vermoegen_und_stichtag(bockau, ass):
    from realestate.pipeline import run
    from realestate.report import bank_summary

    a = run(bockau, ass, mit_prognose=False)
    nw = household.net_worth({"Girokonten": 5000.0, "Wertpapierdepot": 20000.0}, {}, ["Wertpapierdepot"])
    md = bank_summary(a, {"ueberschuss_monat": 800.0}, nw, date(2026, 11, 30))
    assert "davon frei (nicht verpfändet): 5.000 €" in md and "Stichtag 30.11.2026" in md


def test_bankgespraech_in_der_app(tmp_path, monkeypatch):
    from streamlit.testing import v1 as st_testing
    from tests.test_app import APP, offline_machen, seite_oeffnen

    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    offline_machen(monkeypatch)
    at = st_testing.AppTest.from_file(APP, default_timeout=120).run()
    seite_oeffnen(at, "Bankgespräch")
    assert not at.exception
    assert any("Kein Stichtag" in m.value for m in at.markdown)
    assert "davon frei (nicht verpfändet)" in [m.label for m in at.metric]


def test_leere_betraege_bleiben_fuer_alte_versionen_lesbar():
    """Regression: gespeichertes null brach die Bankgespräch-Seite älterer Versionen (float(None))."""
    zeilen = household.als_zeilen({}, "einnahmen", household.EINNAHMEN)
    zeilen[0]["betrag"] = 2500.0
    gespeichert = household.aus_zeilen({}, "einnahmen", zeilen)
    assert gespeichert["einnahmen"] == {"Lohn / Gehalt (netto) I": 2500.0}
    # so liest die bisherige Version die Werte
    assert [float(gespeichert["einnahmen"].get(k, 0.0)) for k in household.EINNAHMEN][:2] == [2500.0, 0.0]
