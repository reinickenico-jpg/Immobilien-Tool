import pytest

from realestate.finance import analyze
from realestate.models import TaxProfile
from realestate.tax import (
    afa_satz,
    einkommensteuer,
    einkommensteuer_grundtarif,
    gesamtsteuer,
    grenzsteuersatz,
    solidaritaetszuschlag,
    tax_analysis,
    tax_effect_progressive,
    zve_schaetzung,
)


def test_tarif_zones_2026():
    assert einkommensteuer_grundtarif(12348, 2026) == 0
    assert einkommensteuer_grundtarif(12349, 2026) == 0  # 0,014 € -> abgerundet
    assert einkommensteuer_grundtarif(100000, 2026) == pytest.approx(0.42 * 100000 - 11135.63, abs=1)
    assert einkommensteuer_grundtarif(300000, 2026) == pytest.approx(0.45 * 300000 - 19470.38, abs=1)


def test_tarif_continuous_at_borders():
    for year in (2025, 2026):
        from realestate.tax import TARIFE

        t = TARIFE[year]
        for g in (t["g2"], t["g3"], t["g4"]):
            a = einkommensteuer_grundtarif(g, year)
            b = einkommensteuer_grundtarif(g + 1, year)
            assert 0 <= b - a <= 2  # keine Sprünge an Zonengrenzen


def test_splitting():
    assert einkommensteuer(80000, "zusammen") == 2 * einkommensteuer_grundtarif(40000)


def test_soli_freigrenze():
    assert solidaritaetszuschlag(15000) == 0
    assert solidaritaetszuschlag(60000) == pytest.approx(0.055 * 60000)
    assert 0 < solidaritaetszuschlag(21000) < 0.055 * 21000


def test_marginal_rate_profile():
    p = TaxProfile()
    zve = zve_schaetzung(p)
    assert 48000 < zve < 58000
    g = grenzsteuersatz(zve, p)
    assert 0.35 < g < 0.42  # plausibel im Bereich des vereinfachten 38,5 %


def test_church_tax():
    p = TaxProfile(zve_override=50000)
    d = gesamtsteuer(50000, p)
    assert d["kist"] == pytest.approx(d["est"] * 0.08)


def test_afa_rates():
    assert afa_satz(1900)[0] == 0.025
    assert afa_satz(1925)[0] == 0.02
    assert afa_satz(2022)[0] == 0.02
    assert afa_satz(2023)[0] == 0.03
    assert afa_satz(None)[0] == 0.02


def test_tax_result_excludes_principal_and_reserves(bockau, ass):
    fin = analyze(bockau, ass)
    t = tax_analysis(bockau, fin, ass.tax)
    b = fin.betrieb
    expected = fin.miete.R * 12 - fin.zinsen_jahr1 - t.afa_jahr - (b.H - b.W) * 12 - b.M * 12 - b.U * 12
    assert t.steuerergebnis == pytest.approx(expected)
    # Weder Tilgung, noch WEG-Zuführung, noch private Rücklage, noch Mietausfallreserve im Ergebnis
    assert t.mieteinnahmen == pytest.approx(510 * 12)
    assert t.afa_basis == pytest.approx(0.8 * fin.kosten.gesamt)
    assert t.cf_nach_steuern_monat == pytest.approx(fin.cf_vor_steuern_monat + t.steuerwirkung_jahr / 12)
    assert t.steuerwirkung_jahr == pytest.approx(-t.steuerergebnis * 0.385)
    assert len(t.szenarien) == 4


def test_actual_interest_year1(bockau, ass):
    fin = analyze(bockau, ass)
    assert fin.zinsen_jahr1 < fin.darlehen * 0.0575  # Restschuld sinkt monatlich
    assert fin.zinsen_jahr1 == pytest.approx(5011.0, abs=5)


def test_progressive_limits_large_loss():
    p = TaxProfile(zve_override=30000)
    prog = tax_effect_progressive(-50000, p)
    assert prog["zve_mit"] == 0
    assert prog["entlastung"] == pytest.approx(prog["steuer_ohne"])
    assert prog["verlust_nicht_sofort_nutzbar"] == pytest.approx(20000)
    assert prog["entlastung"] < 50000 * 0.385


def test_progressive_method(bockau, ass):
    ass.tax.methode = "progressiv"
    fin = analyze(bockau, ass)
    t = tax_analysis(bockau, fin, ass.tax)
    assert t.steuerwirkung_jahr == pytest.approx(t.progressiv["entlastung"])


def test_renovation_15_percent(bockau, ass):
    bockau.renovierung_sofort = 30000
    fin = analyze(bockau, ass)
    t = tax_analysis(bockau, fin, ass.tax)
    assert t.renovierung_aktiviert == 30000 and t.erhaltungsaufwand_sofort == 0
    bockau.renovierung_sofort = 2000
    fin = analyze(bockau, ass)
    t = tax_analysis(bockau, fin, ass.tax)
    assert t.erhaltungsaufwand_sofort == 2000
