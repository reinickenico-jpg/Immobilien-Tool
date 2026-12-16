from __future__ import annotations

import pytest

from realestate import cockpit, report
from realestate.finance import acquisition_costs, analyze, bereitstellungszinsen, notar_grundbuch_quoten
from realestate.pipeline import run
from realestate.projection import project
from test_entscheidung import gutes_objekt


def test_notar_und_grundbuch_getrennt_summe_unveraendert(ass):
    p = gutes_objekt()
    k = acquisition_costs(p, ass)
    assert k.notar == pytest.approx(80_000 * 0.015)
    assert k.grundbuch == pytest.approx(80_000 * 0.005)
    assert k.notar_grundbuch == pytest.approx(80_000 * 0.02)  # bisheriger Gesamtwert bleibt


def test_eigene_saetze_ueberschreiben_den_anteil(ass):
    ass.operating.notar_quote = 0.012
    assert notar_grundbuch_quoten(ass.operating) == pytest.approx((0.012, 0.005))
    ass.operating.grundbuch_quote = 0.004
    k = acquisition_costs(gutes_objekt(), ass)
    assert (k.notar, k.grundbuch) == pytest.approx((960, 320))
    assert k.notar_grundbuch == pytest.approx(1_280)


def test_bereitstellungszinsen(ass):
    f = ass.financing
    f.auszahlung_nach_monaten, f.bereitstellungsfreie_monate, f.bereitstellungszins_monat = 9, 3, 0.0025
    assert bereitstellungszinsen(100_000, f) == pytest.approx(1_500)
    f.auszahlung_nach_monaten = 3
    assert bereitstellungszinsen(100_000, f) == 0
    assert bereitstellungszinsen(None, f) == 0


def test_einmalige_finanzierungskosten_aus_eigenmitteln(ass):
    p = gutes_objekt()
    ohne = analyze(p, ass)
    f = ass.financing
    f.finanzierungsnebenkosten = 800
    f.auszahlung_nach_monaten = 5  # 2 Monate über der freien Zeit
    mit = analyze(p, ass)
    bz = mit.darlehen * f.bereitstellungszins_monat * 2
    assert mit.bereitstellungszinsen == pytest.approx(bz)
    assert mit.finanzierungskosten_einmalig == pytest.approx(800 + bz)
    assert mit.darlehen == ohne.darlehen  # nicht mitfinanziert
    assert mit.eigenkapital == pytest.approx(ohne.eigenkapital + 800 + bz)
    assert mit.gesamtkapitalbedarf == pytest.approx(ohne.gesamtkapitalbedarf + 800 + bz)
    assert cockpit.kennzahlen(p, mit)["gesamtinvestition"] == pytest.approx(mit.gesamtkapitalbedarf)


def test_finanzierungskosten_mindern_steuer_nur_im_ersten_jahr(ass):
    p = gutes_objekt()
    ohne = project(p, ass)["zeilen"]
    ass.financing.finanzierungsnebenkosten = 1_000
    mit = project(p, ass)["zeilen"]
    assert mit[0]["steuerergebnis"] == pytest.approx(ohne[0]["steuerergebnis"] - 1_000)
    assert mit[1]["steuerergebnis"] == pytest.approx(ohne[1]["steuerergebnis"])


def test_zinskosten_ueber_die_laufzeit(ass):
    p = gutes_objekt()
    f = analyze(p, ass)
    rows = project(p, ass)["zeilen"]
    zb = ass.financing.zinsbindung_jahre
    assert f.zinsen_zinsbindung == pytest.approx(sum(r["zinsen"] for r in rows[:zb]), rel=1e-6)
    assert f.zinsen_gesamt > f.zinsen_zinsbindung
    # Darlehen 2 ersetzt einen Teil des Hauptdarlehens: teurer als das Hauptdarlehen → mehr Zinsen in der Zinsbindung
    ass.financing.darlehen2_betrag, ass.financing.darlehen2_zins, ass.financing.darlehen2_tilgung = 10_000, 0.09, 0.02
    f2 = analyze(p, ass)
    assert f2.darlehen == pytest.approx(f.darlehen - 10_000)
    assert f2.zinsen_zinsbindung > f.zinsen_zinsbindung
    assert f2.zinsen_gesamt > f2.zinsen_zinsbindung


def test_ohne_kaufpreis_kein_kapitalbedarf(ass):
    p = gutes_objekt()
    p.kaufpreis = None
    f = analyze(p, ass)
    assert f.gesamtkapitalbedarf is None
    assert f.zinsen_gesamt is None


def test_bericht_zeigt_aufteilung(ass):
    md = report.markdown_report(run(gutes_objekt(), ass))
    for text in ("Grundbuchamt (geschätzt)", "**Gesamtkapitalbedarf**", "Zinsen bis Volltilgung"):
        assert text in md
