"""Lücken zur immocation-Excel: Änderungen je Jahr, Vermögenszuwachs, gleiche Rate, Rücklage je m²."""

from __future__ import annotations

import math

import pytest
from pydantic import ValidationError

from realestate.finance import (
    aenderungen_aus_zeilen,
    aenderungen_je_jahr,
    amortization_schedule,
    analyze,
    annuity_payment,
    empfohlene_ruecklage_qm,
    operating_costs,
)
from realestate.models import DarlehensAenderung, Financing
from realestate.pipeline import run
from realestate.projection import project

L, I0, T0 = 100_000.0, 0.03, 0.02


def jahr(rows, j):  # noqa: ANN001, ANN201
    return rows[(j - 1) * 12 : j * 12]


def test_zinsaenderung_haelt_rate_und_neue_tilgung_berechnet_rate_neu():
    ohne = amortization_schedule(L, I0, T0, 60)
    mit = amortization_schedule(L, I0, T0, 60, aenderungen={3: DarlehensAenderung(jahr=3, zinssatz=0.05)})
    assert jahr(mit, 2) == jahr(ohne, 2)  # vorher unverändert
    m = jahr(mit, 3)[0]
    assert m.zinssatz == 0.05 and m.rate == pytest.approx(annuity_payment(L, I0, T0))
    assert m.zins == pytest.approx(m.restschuld_beginn * 0.05 / 12)

    neu = amortization_schedule(L, I0, T0, 60, aenderungen={3: DarlehensAenderung(jahr=3, zinssatz=0.05, tilgung=0.04)})
    m = jahr(neu, 3)[0]
    assert m.rate == pytest.approx(m.restschuld_beginn * (0.05 + 0.04) / 12)


def test_einmalige_sondertilgung_zusaetzlich_zur_jaehrlichen():
    s = amortization_schedule(
        L, I0, T0, 36, sondertilgung_pa=1000, aenderungen={2: DarlehensAenderung(jahr=2, sondertilgung=5000)}
    )
    assert [jahr(s, j)[-1].sondertilgung for j in (1, 2, 3)] == [1000, 6000, 1000]


def test_aenderung_im_jahr_nach_zinsbindung_hat_vorrang():
    s = amortization_schedule(
        L, I0, T0, 60, 24, 0.07, True, 0.02, aenderungen={3: DarlehensAenderung(jahr=3, zinssatz=0.045)}
    )
    assert jahr(s, 3)[0].zinssatz == 0.045


def test_aenderungen_aus_tabelle_ohne_raten():
    zeilen = [
        {"jahr": 5, "darlehen": 1, "zins": 4.5, "tilgung": None, "sondertilgung": None},
        {"jahr": 6, "darlehen": 2, "zins": None, "tilgung": 3.0, "sondertilgung": 2000},
        {"jahr": None, "darlehen": 1, "zins": 4.0},  # kein Jahr
        {"jahr": 7, "darlehen": 1, "zins": math.nan, "tilgung": None, "sondertilgung": 0},  # keine Änderung
        {"jahr": 1, "darlehen": 1, "zins": 4.0},  # Jahr 1 = Ausgangswerte
    ]
    a = aenderungen_aus_zeilen(zeilen)
    assert [(x.jahr, x.darlehen, x.zinssatz, x.tilgung, x.sondertilgung) for x in a] == [
        (5, 1, 0.045, None, None),
        (6, 2, None, 0.03, 2000.0),
    ]
    f = Financing(aenderungen=a)
    assert set(aenderungen_je_jahr(f, 1)) == {5} and set(aenderungen_je_jahr(f, 2)) == {6}
    with pytest.raises(ValidationError):
        DarlehensAenderung(jahr=1, zinssatz=0.04)


def test_prognose_nutzt_aenderungen_und_zweites_darlehen(bockau, ass):
    basis = project(bockau, ass)["zeilen"]
    a = ass.model_copy(deep=True)
    a.financing.darlehen2_betrag, a.financing.darlehen2_zins, a.financing.darlehen2_tilgung = 10_000, 0.02, 0.05
    a.financing.aenderungen = [
        DarlehensAenderung(jahr=3, sondertilgung=10_000),
        DarlehensAenderung(jahr=2, darlehen=2, sondertilgung=50_000),  # mehr als Restschuld → getilgt
    ]
    rows = project(bockau, a)["zeilen"]
    nur_d2 = a.model_copy(deep=True)
    nur_d2.financing.aenderungen = []
    ohne = project(bockau, nur_d2)["zeilen"]
    # Darlehen 2 ersetzt 10.000 € des Hauptdarlehens: Gesamtschuld zu Beginn unverändert
    assert run(bockau, a).fin.darlehen == pytest.approx(run(bockau, ass).fin.darlehen - 10_000)
    # Ende Jahr 2 wird Darlehen 2 komplett getilgt, Ende Jahr 3 das Hauptdarlehen um 10.000 € sondergetilgt
    assert rows[2]["restschuld"] < ohne[2]["restschuld"] - 10_000
    assert rows[2]["zinsen"] < ohne[2]["zinsen"]  # ab Jahr 3 keine Zinsen mehr für Darlehen 2
    assert rows[3]["zinsen"] < rows[2]["zinsen"]  # Sondertilgung Ende Jahr 3 senkt die Zinsen ab Jahr 4
    assert rows[0]["restschuld"] < basis[0]["restschuld"]  # Darlehen 2 tilgt schneller (5 % statt Anfangstilgung)


def test_vermoegenszuwachs_mit_und_ohne_wertsteigerung(bockau, ass):
    p = project(bockau, ass)
    r0, kz = p["zeilen"][0], p["kennzahlen"]
    assert kz["vermoegenszuwachs_jahr1_ohne_wert"] == pytest.approx(r0["tilgung"] + r0["cf_nach_steuern"])
    assert kz["vermoegenszuwachs_jahr1"] - kz["vermoegenszuwachs_jahr1_ohne_wert"] == pytest.approx(
        r0["wert"] - r0["wert_beginn"]
    )
    n = len(p["zeilen"])
    assert kz["vermoegenszuwachs_schnitt"] == pytest.approx(sum(r["vermoegenszuwachs"] for r in p["zeilen"]) / n)


def test_gleiche_rate_und_mehrkosten_je_prozentpunkt(bockau, ass):
    f = ass.financing
    fin = analyze(bockau, ass)
    kz = project(bockau, ass, fin)["kennzahlen"]
    s = amortization_schedule(fin.darlehen, f.sollzins, fin.anfangstilgung, f.zinsbindung_jahre * 12)
    rest = s[-1].restschuld_ende
    assert kz["restschuld_zb_d1"] == pytest.approx(rest)
    assert kz["mehrkosten_je_prozent_monat"] == pytest.approx(0.01 * rest / 12)
    assert kz["zins_gleiche_rate"] == pytest.approx(s[-1].rate * 12 / rest - f.anschluss_tilgung)
    # Probe: bei diesem Zins und der Anschlusstilgung ergibt sich genau die bisherige Rate
    assert annuity_payment(rest, kz["zins_gleiche_rate"], f.anschluss_tilgung) == pytest.approx(s[-1].rate)


def test_ruecklage_je_qm_und_rueckfall_ohne_wohnflaeche(bockau, ass):
    a = ass.model_copy(deep=True)
    a.operating.private_ruecklage_qm = 12.0
    bockau = bockau.model_copy(deep=True)
    for u in bockau.units:
        u.wohnflaeche = 50.0
    b = operating_costs(bockau, a)
    assert b.F == pytest.approx(12.0 * bockau.wohnflaeche / 12)
    ohne = bockau.model_copy(deep=True)
    for u in ohne.units:
        u.wohnflaeche = None
    ohne.angegebene_wohnflaeche_gesamt = None
    b = operating_costs(ohne, a)
    assert b.F == pytest.approx(ohne.kaufpreis * a.operating.private_ruecklage_quote / 12)
    assert any("Wohnfläche unbekannt" in w for w in b.warnungen)


def test_empfohlene_ruecklage_peters():
    # 100.000 € Gebäudewert × 1,5 / 80 = 1.875 € p.a., minus 12 × 10 € WEG-Zuführung = 1.755 € → 35,1 €/m² bei 50 m²
    assert empfohlene_ruecklage_qm(100_000, 50, 10) == pytest.approx(35.1)
    assert empfohlene_ruecklage_qm(100_000, 50, 1000) == 0.0  # nie negativ
    assert empfohlene_ruecklage_qm(None, 50) is None and empfohlene_ruecklage_qm(100_000, None) is None


def test_entwicklung_zeigt_hochrechnung_und_vermoegenszuwachs(tmp_path, monkeypatch):
    from streamlit.testing import v1 as st_testing
    from tests.test_app import APP, offline_machen, seite_oeffnen

    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    offline_machen(monkeypatch)
    at = st_testing.AppTest.from_file(APP, default_timeout=120).run()
    seite_oeffnen(at, "Objekt erfassen")
    [b for b in at.button if b.label == "Beispiel laden"][0].click().run()
    at.session_state["workspace_bereich"] = "Finanzierung"
    seite_oeffnen(at, "Analyse")
    assert not at.exception
    labels = [m.label for m in at.metric]
    assert "Vermögenszuwachs Jahr 1" in labels and "Cashflow nach Steuern / Monat" in labels
    at.select_slider(key="hochrechnung_jahr").set_value(at.select_slider(key="hochrechnung_jahr").options[-1]).run()
    assert not at.exception
    assert any("Gleiche Rate nach Zinsbindung" in str(d.value) for d in at.dataframe)
