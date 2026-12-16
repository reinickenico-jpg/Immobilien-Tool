"""Diagramme und Ampeln nach dem Vorbild verbreiteter Kalkulations-Excels: Gesamtinvestition, Finanzierungsstruktur,
Cashflow nach Steuern, Restschuld je Darlehen, kumulierter Zinsaufwand, Ampel für EK-Rendite und operativen Cashflow.
"""

from __future__ import annotations

import pytest

from realestate import charts, objekt_dashboard, verlauf
from realestate.config import AMPEL_KENNZAHLEN, ampel_als_tabelle, standard_ampel
from realestate.glossar import eintraege
from realestate.kennzahlen import eigenkapitalrendite_jahr1
from realestate.models import Assumptions, Property, Unit
from realestate.pipeline import run
from realestate.scoring import ampel


def _objekt(**kw) -> Property:  # noqa: ANN003
    werte = dict(
        name="Test",
        adresse="Hauptstr. 1",
        plz="08280",
        ort="Aue",
        bundesland="Sachsen",
        kaufpreis=150_000,
        provision_quote=0.0357,
        renovierung_sofort=10_000,
        units=[
            Unit(bezeichnung="WE 1", wohnflaeche=60, ist_miete=420, vermietet=True, hausgeld=180),
            Unit(bezeichnung="WE 2", wohnflaeche=55, ist_miete=390, vermietet=True, hausgeld=170),
        ],
    )
    werte.update(kw)
    return Property(**werte)


def _mit_zweitem_darlehen() -> Assumptions:
    a = Assumptions()
    a.financing.darlehen2_betrag = 30_000
    a.financing.darlehen2_zins = 0.02
    a.financing.darlehen2_tilgung = 0.03
    return a


@pytest.fixture
def analyse():  # noqa: ANN201
    a = _mit_zweitem_darlehen()
    a.financing.eigenkapital = 25_000
    return run(_objekt(), a)


def test_gesamtinvestition_summe_und_teile(analyse):
    f = analyse.fin
    teile, offen = objekt_dashboard.gesamtinvestition_teile(f)
    assert [n for n, _ in teile][:3] == ["Kaufpreis", "Kaufnebenkosten", "Renovierung / anfängliche Investitionen"]
    assert sum(w for _, w in teile) == pytest.approx(f.gesamtkapitalbedarf)
    assert offen == []
    fig = charts.gesamtinvestition(teile)
    assert fig.layout.title.text == "Gesamtinvestitionskosten"
    assert list(fig.data[0].values) == [w for _, w in teile]


def test_gesamtinvestition_ohne_kaufpreis_nicht_als_null():
    f = run(_objekt(kaufpreis=None), Assumptions()).fin
    teile, offen = objekt_dashboard.gesamtinvestition_teile(f)
    assert "Kaufpreis" in offen and all(n != "Kaufpreis" for n, _ in teile)


def test_finanzierungsstruktur_ergibt_gesamtinvestition(analyse):
    f = analyse.fin
    teile, hinweis = objekt_dashboard.finanzierungsstruktur(f)
    assert hinweis == ""
    assert dict(teile)["Weiteres Darlehen"] == pytest.approx(30_000)
    assert sum(w for _, w in teile) == pytest.approx(f.gesamtkapitalbedarf)
    assert charts.finanzierungsstruktur(teile).layout.title.text == "Finanzierungsstruktur"


def test_finanzierungsstruktur_ohne_darlehen_mit_hinweis():
    f = run(_objekt(kaufpreis=None), Assumptions()).fin
    teile, hinweis = objekt_dashboard.finanzierungsstruktur(f)
    assert teile == [] and "fehlen" in hinweis


def test_einnahmen_ausgaben_mit_steuern_ergeben_cashflow_nach_steuern(analyse):
    """Mit sofort abziehbarer Renovierung: nur die laufende Steuerwirkung (wie im Cashflow nach Steuern)."""
    f, t = analyse.fin, analyse.tax
    assert t.steuerwirkung_einmalig != 0  # Fall mit Einmaleffekt wird wirklich geprüft
    ein, aus = objekt_dashboard.einnahmen_ausgaben(f, t)
    namen = [n for n, _ in ein + aus]
    assert ("Steuererstattung" in namen) != ("Steuern" in namen)  # genau eine Seite
    differenz = sum(w for _, w in ein if w) - sum(w for _, w in aus if w is not None)
    assert differenz == pytest.approx(t.cf_nach_steuern_monat, abs=1.0)
    fig = charts.einnahmen_ausgaben(ein, [(n, w) for n, w in aus if w], t.cf_nach_steuern_monat, "Titel")
    assert "Cashflow" in fig.layout.annotations[0].text


def test_unbekannte_steuer_bleibt_unbekannt(analyse):
    from dataclasses import replace

    t = replace(analyse.tax, steuerwirkung_jahr=None)
    _ein, aus = objekt_dashboard.einnahmen_ausgaben(analyse.fin, t)
    assert ("Steuern", None) in aus


def test_restschuld_je_darlehen_und_kumulierte_zinsen(analyse):
    werte = verlauf.jahreswerte(analyse.projection["zeilen"], 20)
    for w in werte:
        assert w.restschuld_d1 + w.restschuld_d2 == pytest.approx(w.restschuld)
    assert werte[0].restschuld_d2 > 0
    assert werte[-1].kum_zinsen == pytest.approx(sum(w.zinsen for w in werte))
    assert charts.verlauf_restschuld_darlehen(werte).data[1].name == "Weiteres Darlehen"
    assert list(charts.verlauf_zinsaufwand(werte).data[0].y) == [w.kum_zinsen for w in werte]
    spalten = verlauf.tabelle(werte)[0]
    assert {"davon Hauptdarlehen €", "davon weiteres Darlehen €", "Zinsen kumuliert €"} <= set(spalten)


def test_ohne_zweites_darlehen_keine_leere_reihe():
    werte = verlauf.jahreswerte(run(_objekt(), Assumptions()).projection["zeilen"], 10)
    assert [d.name for d in charts.verlauf_restschuld_darlehen(werte).data] == ["Hauptdarlehen"]


def test_alte_zeilen_ohne_aufteilung():
    """Gespeicherte Prognosen vor dieser Version: Restschuld ganz dem Hauptdarlehen zuordnen, kein Absturz."""
    rows = run(_objekt(), Assumptions()).projection["zeilen"]
    alt = [{k: v for k, v in r.items() if k not in ("restschuld_d1", "restschuld_d2")} for r in rows]
    w = verlauf.jahreswerte(alt, 5)[0]
    assert w.restschuld_d1 == w.restschuld and w.restschuld_d2 == 0.0


def test_neue_ampeln_in_einstellungen_und_kennzahlen(analyse):
    std = standard_ampel()
    assert {"eigenkapitalrendite", "cf_vor_steuern_monat"} <= set(std) <= set(AMPEL_KENNZAHLEN)
    assert {z["key"] for z in ampel_als_tabelle()} >= {"eigenkapitalrendite", "cf_vor_steuern_monat"}
    werte = {k.titel: k for g in objekt_dashboard.investoren_kennzahlen(analyse).values() for k in g}
    ek = werte["Eigenkapitalrendite (Jahr 1)"]
    assert ek.ampel == "eigenkapitalrendite"
    assert ek.wert == pytest.approx(eigenkapitalrendite_jahr1(analyse.fin, analyse.tax))
    assert ampel(ek.wert, "eigenkapitalrendite") in {"gruen", "gelb", "orange", "rot"}
    cf = [k for k in objekt_dashboard.investoren_kennzahlen(analyse)["Laufender Cashflow (Jahr 1)"] if k.ampel]
    assert [k.ampel for k in cf] == ["cf_vor_steuern_monat", "cf_nach_steuern_monat"]


def test_ampel_grenzen_im_glossar():
    g = eintraege()
    assert "grün" in g["Eigenkapitalrendite (Jahr 1)"].einordnung
    assert "grün" in g["Cashflow monatlich (nach Finanzierung)"].einordnung
