from __future__ import annotations

import pytest

from realestate import massnahmen, report
from realestate.models import Investitionsmassnahme as M
from realestate.pipeline import run
from realestate.projection import project
from test_entscheidung import gutes_objekt


def _zeilen(p, ass):
    return project(p, ass)["zeilen"]


def test_ohne_plan_unveraendert(ass):
    p = gutes_objekt()
    z = _zeilen(p, ass)
    assert all(r["massnahmen_kosten"] == 0 and r["massnahmen_einsparung"] == 0 for r in z)
    assert report.massnahmen_abschnitt(run(p, ass)) == []


def test_kosten_mit_puffer_und_steigerung():
    m = M(name="Bad", kosten=10_000, jahr=3)
    assert massnahmen.kosten_mit_puffer(m, 0.15) == pytest.approx(11_500)
    assert massnahmen.kosten_im_jahr(m, 0.15, 0.02) == pytest.approx(11_500 * 1.02**2)
    assert massnahmen.kosten_mit_puffer(M(name="x"), 0.15) is None  # fehlende Kosten nie still 0


def test_kosten_mindern_cashflow_im_massnahmenjahr(ass):
    ass.operating.massnahmen_puffer_quote = 0.1
    ass.projection.kostensteigerung_pa = 0.0
    p = gutes_objekt()
    basis = _zeilen(p, ass)
    p.massnahmen = [M(name="Fenster", kosten=20_000, jahr=5, steuer="herstellung")]
    mit = _zeilen(p, ass)
    assert mit[4]["massnahmen_kosten"] == pytest.approx(22_000)
    assert mit[4]["cf_vor_steuern"] == pytest.approx(basis[4]["cf_vor_steuern"] - 22_000)
    assert mit[3]["cf_vor_steuern"] == pytest.approx(basis[3]["cf_vor_steuern"])
    # Herstellung: AfA steigt ab Jahr 5, Objektwert um die Kosten
    assert mit[4]["afa"] > basis[4]["afa"] and mit[3]["afa"] == pytest.approx(basis[3]["afa"])
    assert mit[4]["wert_beginn"] == pytest.approx(basis[4]["wert_beginn"] + 22_000)


def test_erhaltung_sofort_abziehbar(ass):
    ass.projection.kostensteigerung_pa = 0.0
    p = gutes_objekt()
    basis = _zeilen(p, ass)
    p.massnahmen = [M(name="Treppenhaus", kosten=5_000, jahr=6)]
    mit = _zeilen(p, ass)
    k = 5_000 * (1 + ass.operating.massnahmen_puffer_quote)
    assert mit[5]["steuerergebnis"] == pytest.approx(basis[5]["steuerergebnis"] - k)
    assert mit[5]["afa"] == pytest.approx(basis[5]["afa"])


def test_mehrmiete_und_einsparung_ab_folgejahr(ass):
    p = gutes_objekt()
    basis = _zeilen(p, ass)
    p.massnahmen = [M(name="Balkon", kosten=10_000, jahr=2, mietsteigerung_monat=50, einsparung_jahr=120)]
    mit = _zeilen(p, ass)
    assert mit[1]["miete_jahr"] == pytest.approx(basis[1]["miete_jahr"])
    faktor = basis[2]["miete_jahr"] / (basis[0]["miete_jahr"])
    assert mit[2]["miete_jahr"] - basis[2]["miete_jahr"] == pytest.approx(50 * 12 * faktor)
    assert mit[1]["massnahmen_einsparung"] == 0
    assert mit[2]["massnahmen_einsparung"] == pytest.approx(120 * (1 + ass.projection.kostensteigerung_pa) ** 2)


def test_anschaffungsnah_ueber_15_prozent(ass):
    p = gutes_objekt()
    p.massnahmen = [M(name="Kernsanierung", kosten=60_000, jahr=2)]
    erg = project(p, ass)
    assert any("anschaffungsnahe" in w for w in erg["warnungen"])
    pl = massnahmen.plan(p.massnahmen, 0.15, 0.02, 30, 10_000)
    assert pl.anschaffungsnah and pl.im_jahr(2).herstellung > 0 and pl.im_jahr(2).sofort_abziehbar == 0
    # nach Jahr 3 ist dieselbe Maßnahme wieder sofort abziehbar
    spaet = massnahmen.plan([M(name="Kernsanierung", kosten=60_000, jahr=4)], 0.15, 0.02, 30, 10_000)
    assert not spaet.anschaffungsnah and spaet.im_jahr(4).sofort_abziehbar > 0


def test_warnungen_umlage_fehlende_kosten_und_horizont():
    pl = massnahmen.plan(
        [
            M(name="Aufzug", kosten=10_000, jahr=1, mietsteigerung_monat=200),  # 2.400 €/J > 8 % von 11.500 €
            M(name="Dach", jahr=2),
            M(name="Spät", kosten=1_000, jahr=40),
        ],
        0.15,
        0.02,
        30,
        1e9,
    )
    text = " ".join(pl.hinweise)
    assert "§ 559" in text and "„Dach“: Kosten fehlen" in text and "„Spät“" in text
    assert 40 not in pl.jahre


def test_uebersicht_sortiert_und_rendite():
    z = massnahmen.uebersicht(
        [
            M(name="B", kosten=10_000, jahr=3, prioritaet="niedrig", mietsteigerung_monat=50),
            M(name="A", kosten=10_000, jahr=5, prioritaet="hoch"),
        ],
        0.0,
        0.02,
    )
    assert [x.name for x in z] == ["A", "B"]
    assert z[0].rendite == 0 and z[0].amortisation_jahre is None
    assert z[1].rendite == pytest.approx(0.06) and z[1].amortisation_jahre == pytest.approx(10_000 / 600)


def test_bericht_mit_plan_und_irr_wirkung(ass):
    p = gutes_objekt()
    ohne = run(p, ass).projection["kennzahlen"]["eigenkapitalrendite_irr"]
    p.massnahmen = [M(name="Dämmung", kosten=30_000, jahr=1, steuer="herstellung")]
    a = run(p, ass)
    md = report.markdown_report(a)
    assert "### Maßnahmenplan" in md and "Dämmung" in md
    mit = a.projection["kennzahlen"]["eigenkapitalrendite_irr"]
    assert ohne is None or mit is None or mit != ohne
