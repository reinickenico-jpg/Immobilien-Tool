from __future__ import annotations

import pytest

from realestate import kennzahlen as kz
from realestate import report, verkauf
from realestate.config import ziele
from realestate.formatting import num
from realestate.pipeline import run
from test_entscheidung import gutes_objekt


def _alles(p, ass):
    a = run(p, ass)
    rows = a.projection["zeilen"]
    ex = verkauf.berechnen(p, ass, a.fin, zeilen=rows)
    return a, rows, ex, {k.name: k for k in kz.uebersicht(a, rows, ex)}


def test_multiplikator_aus_zahlungen():
    assert kz.multiplikator([-100, 10, 10, 200]) == pytest.approx(2.2)
    assert kz.multiplikator([-100, -50, 300]) == pytest.approx(2.0)  # Zuschuss zählt als eingesetztes Geld
    assert kz.multiplikator([0, 10, 10]) is None


def test_amortisation_nur_realisierte_cashflows():
    rows = [{"jahr": j, "cf_nach_steuern": 30.0} for j in range(1, 11)]
    assert kz.amortisation(100, rows)[0] == 4
    assert kz.amortisation(0, rows) == (None, "kein Eigenkapital gebunden – Amortisation nicht definiert")
    neg = [{"jahr": 1, "cf_nach_steuern": -50.0}] + [{"jahr": j, "cf_nach_steuern": 25.0} for j in range(2, 6)]
    assert kz.amortisation(0, neg)[0] == 3  # Zuschuss von 50 ist nach Jahr 3 zurück
    jahr, hinweis = kz.amortisation(1_000, rows)
    assert jahr is None and "nicht erreicht" in hinweis


def test_uebersicht_vollstaendig_und_konsistent(ass):
    ass.financing.eigenkapital = 20_000
    a, rows, ex, k = _alles(gutes_objekt(), ass)
    erwartet = {
        "Bruttomietrendite", "Nettomietrendite", "Kapitalisierungsrate (Cap Rate)", "Gesamtkapitalrendite",
        "Eigenkapitalrendite (Jahr 1)", "Cash-on-Cash-Return", "Interner Zinsfuß (IRR)", "Kapitalwert (NPV)",
        "Eigenkapitalmultiplikator", "Cashflow monatlich (nach Finanzierung)", "Cashflow jährlich (nach Finanzierung)",
        "Cashflow vor Finanzierung", "Cashflow nach Steuern", "Operatives Nettoergebnis (NOI)",
        "Schuldendienstdeckungsgrad (DSCR)", "Break-even-Miete", "Break-even-Kaufpreis", "Kaufpreisfaktor",
        "Eigenkapitalquote", "Amortisationsdauer",
    }  # fmt: skip
    assert set(k) == erwartet
    f = a.fin
    assert k["Bruttomietrendite"].wert == f.bruttorendite
    assert k["Kapitalisierungsrate (Cap Rate)"].wert == pytest.approx(f.noi_monat * 12 / f.kosten.kaufpreis)
    assert k["Cashflow jährlich (nach Finanzierung)"].wert == pytest.approx(f.cf_vor_steuern_monat * 12)
    assert k["Eigenkapitalquote"].wert == pytest.approx(20_000 / (f.kosten.gesamt + f.renovierung))
    v10 = next(v for v in ex.verkaeufe if v.jahr == 10)
    assert k["Interner Zinsfuß (IRR)"].wert == v10.irr
    assert k["Kapitalwert (NPV)"].wert == v10.npv
    assert all(x.formel and x.erklaerung for x in k.values())


def test_fehlende_miete_ist_none_nicht_null(ass):
    p = gutes_objekt()
    for u in p.units:
        u.ist_miete = None
    a = run(p, ass, mit_prognose=False)
    k = {x.name: x for x in kz.uebersicht(a, [], None)}
    for name in ("Bruttomietrendite", "Kapitalisierungsrate (Cap Rate)", "Operatives Nettoergebnis (NOI)"):
        assert k[name].wert is None and k[name].hinweis == "IST-Miete fehlt", name
    assert k["Interner Zinsfuß (IRR)"].wert is None
    assert kz.anzeige(k["Bruttomietrendite"]) == "–"


def test_ohne_eigenkapital_keine_ek_kennzahlen(ass):
    ass.financing.eigenkapital = 0
    ass.financing.liquiditaetsreserve = 0
    _, _, _, k = _alles(gutes_objekt(), ass)
    assert k["Cash-on-Cash-Return"].wert is None
    assert k["Eigenkapitalrendite (Jahr 1)"].wert is None
    assert "nicht definiert" in k["Eigenkapitalrendite (Jahr 1)"].hinweis


def test_meilensteine_trennen_realisiert_und_buchwert(ass):
    ass.financing.eigenkapital = 20_000
    _, rows, ex, _ = _alles(gutes_objekt(), ass)
    ms = kz.meilensteine(rows, ex)
    assert [m.jahr for m in ms] == [5, 10, 15, 20, 30]
    m = ms[1]
    v = next(x for x in ex.verkaeufe if x.jahr == 10)
    assert m.equity == pytest.approx(m.wert - m.restschuld)
    assert m.gesamtergebnis == pytest.approx(v.nettoerloes + v.kum_cf_nach - 20_000)
    assert m.wertsteigerung == pytest.approx(m.wert - rows[0]["wert_beginn"])
    assert m.tilgung_kum == pytest.approx(sum(r["tilgung"] for r in rows[:10]))


def test_meilensteine_nur_soweit_prognose_reicht(ass):
    ass.projection.jahre = 12
    _, rows, ex, _ = _alles(gutes_objekt(), ass)
    assert [m.jahr for m in kz.meilensteine(rows, ex)] == [5, 10]
    assert kz.meilensteine([], None) == []


def test_horizont_faellt_auf_letztes_jahr_zurueck(ass):
    ass.projection.jahre = 7
    _, _, ex, _ = _alles(gutes_objekt(), ass)
    assert kz.horizont(ex).jahr == 7
    assert kz.horizont(None) is None


def test_bericht_enthaelt_kennzahlen_anhang(ass):
    a = run(gutes_objekt(), ass)
    md = report.markdown_report(a)
    assert "## 13. Alle Kennzahlen und Meilensteine" in md
    assert "Kapitalisierungsrate (Cap Rate)" in md


def test_meilensteine_mit_dscr_je_jahr(ass):
    """DSCR je Meilenstein = DSCR der Prognose im selben Jahr (nach Zinsbindung mit Anschlusszins)."""
    ass.financing.eigenkapital = 20_000
    _, rows, ex, _ = _alles(gutes_objekt(), ass)
    for m in kz.meilensteine(rows, ex):
        assert m.dscr == pytest.approx(rows[m.jahr - 1]["dscr"])
    m = kz.meilensteine(rows, ex)[0]
    ziel = ziele()["dscr_min"]
    assert kz.dscr_text(m) == num(m.dscr, 2) + (f" (unter {num(ziel, 2)})" if m.dscr < ziel else "")


def test_dscr_text_schuldenfrei_und_unter_ziel():
    basis = dict(
        jahr=30,
        kum_cf_nach_steuern=0.0,
        nettoerloes=0.0,
        gesamtergebnis=0.0,
        wert=1.0,
        wertsteigerung=0.0,
        tilgung_kum=0.0,
        equity=1.0,
        irr=None,
        multiplikator=None,
    )
    assert kz.dscr_text(kz.Meilenstein(restschuld=0.0, dscr=None, **basis)) == "schuldenfrei"
    assert kz.dscr_text(kz.Meilenstein(restschuld=5.0, dscr=None, **basis)) == "–"
    assert (
        kz.dscr_text(kz.Meilenstein(restschuld=5.0, dscr=0.95, **basis))
        == f"0,95 (unter {num(ziele()['dscr_min'], 2)})"
    )
    assert kz.dscr_text(kz.Meilenstein(restschuld=5.0, dscr=1.35, **basis)) == "1,35"
