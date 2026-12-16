"""Roadmap #19: Exit-Rechnung und ETF-Vergleich – Grenzfälle aus der Abnahme."""

import copy

import pytest

from realestate import verkauf as ex
from realestate.finance import analyze
from realestate.models import Property, RentType, Unit


def objekt(kaufpreis: float = 150_000) -> Property:
    return Property(
        name="Test",
        kaufpreis=kaufpreis,
        bundesland="Sachsen",
        provisionsfrei=True,
        baujahr=1995,
        units=[
            Unit(bezeichnung=f"WE {i}", wohnflaeche=60, vermietet=True, ist_miete=500, mietart=RentType.KALT)
            for i in (1, 2)
        ],
    )


def cfg(**kw) -> dict:
    c = copy.deepcopy(ex.einstellungen())
    c.update(kw)
    return c


def test_etf_nullrendite_grenzfall():
    # Ohne Rendite und Kosten bleibt genau die Summe der Einzahlungen, keine Steuer
    wert, steuer = ex.etf_endwert([10_000, 1_000, -500, 2_000], 0.0, 0.0, 0.26375, 0.30)
    assert wert == pytest.approx(12_500) and steuer == 0


def test_etf_steuer_mit_teilfreistellung():
    # 10.000 € für 1 Jahr zu 10 %: Gewinn 1.000, steuerpflichtig 70 % → 184,63 € Steuer
    wert, steuer = ex.etf_endwert([10_000, 0], 0.10, 0.0, 0.26375, 0.30)
    assert steuer == pytest.approx(1_000 * 0.7 * 0.26375) and wert == pytest.approx(11_000 - steuer)


def test_nullrendite_immobilie_und_etf(ass):
    # Keine Wert-, Miet- und Kostensteigerung, ETF ohne Rendite: Vorteil = Nettoerlös − netto eingezahlt ins ETF
    ass.projection.wertsteigerung_pa = 0.0
    ass.projection.mietsteigerung_pa = 0.0
    ass.projection.kostensteigerung_pa = 0.0
    ass.projection.jahre = 12
    p = objekt()
    f = analyze(p, ass)
    e = ex.berechnen(
        p, ass, f, cfg(etf={"rendite_pa": 0.0, "ter": 0.0, "abgeltungsteuer": 0.26375, "teilfreistellung": 0.3})
    )
    v = e.verkaeufe[-1]
    eingezahlt = e.eigenkapital - v.kum_cf_nach
    assert v.etf_vermoegen == pytest.approx(eingezahlt + v.kum_cf_nach)
    assert v.vorteil_immobilie == pytest.approx(v.nettoerloes - eingezahlt)
    # NPV mit 0 % Diskont = Summe aller Zahlungen
    e0 = ex.berechnen(p, ass, f, cfg(diskontsatz=0.0))
    v0 = e0.verkaeufe[-1]
    assert v0.npv == pytest.approx(-e0.eigenkapital + v0.kum_cf_nach + v0.nettoerloes)


def test_spekulationsfrist_und_vorfaelligkeit(ass):
    ass.projection.wertsteigerung_pa = 0.05
    ass.financing.zinsbindung_jahre = 10
    p = objekt()
    f = analyze(p, ass)
    e = ex.berechnen(p, ass, f, cfg(wiederanlagezins=0.0))
    v = {x.jahr: x for x in e.verkaeufe}
    assert v[5].steuer > 0 and not v[5].steuerfrei
    # Regression: Verkauf am Ende von Jahr 10 = genau 10 Jahre → noch steuerpflichtig (§ 23 EStG „nicht mehr als“)
    assert v[10].steuer > 0 and not v[10].steuerfrei
    assert v[11].steuer == 0 and v[11].steuerfrei
    # Jahr 3: Restschuld × Sollzins × 7 verbleibende Jahre (Wiederanlage 0 %), ab Jahr 10 keine Entschädigung
    assert v[3].vorfaelligkeit == pytest.approx(v[3].restschuld * ass.financing.sollzins * 7)
    assert v[10].vorfaelligkeit == 0
    # Buchwert sinkt um die AfA; Gewinn = Preis − Kosten − Buchwert
    assert v[5].gewinn_steuerlich == pytest.approx(v[5].verkaufspreis - v[5].verkaufskosten - v[5].buchwert)


def test_negativer_nettoerloes_wird_gemeldet(ass):
    ass.projection.wertsteigerung_pa = -0.05
    ass.financing.eigenkapital = 0.0
    p = objekt()
    e = ex.berechnen(p, ass, analyze(p, ass))
    assert e.verkaeufe[0].nettoerloes < 0
    assert any("Negativer Nettoerlös" in h for h in e.hinweise)
    # Verlust beim Verkauf → keine Steuererstattung
    assert all(v.steuer == 0 for v in e.verkaeufe if v.gewinn_steuerlich < 0)


def test_ohne_daten_keine_rechnung(ass):
    p = Property(units=[Unit(bezeichnung="WE")])
    assert ex.berechnen(p, ass, analyze(p, ass)) is None


def test_irr_bei_vollfinanzierung_mit_fuehrender_null():
    # 0 € Eigenkapital, danach Zuschüsse und Verkaufserlös: Rendite ab der ersten echten Einzahlung
    from realestate.projection import irr

    assert irr([0.0, -1000.0, 1100.0]) == pytest.approx(0.10, abs=1e-6)
    assert irr([-1000.0, 1100.0]) == pytest.approx(0.10, abs=1e-6)


def test_anschaffungskosten_fuer_veraeusserungsgewinn(bockau, ass):
    """Regression (Modell 1.20.0): Sofort abgezogene Renovierung zählte zusätzlich zu den Anschaffungskosten
    (Gewinn zu niedrig), Herstellungskosten aus dem Maßnahmenplan fehlten (Gewinn zu hoch)."""
    from realestate.finance import analyze
    from realestate.models import Investitionsmassnahme
    from realestate.projection import project
    from realestate.verkauf import berechnen

    p = bockau.model_copy(deep=True)
    p.renovierung_sofort = 3_000  # unter der 15-%-Grenze → sofort abziehbar
    fin = analyze(p, ass)
    rows = project(p, ass, fin)["zeilen"]
    ex = berechnen(p, ass, fin, zeilen=rows)
    assert ex is not None
    v = ex.verkaeufe[4]
    afa_kum = sum(r["afa"] for r in rows[:5])
    assert v.buchwert == pytest.approx(fin.kosten.gesamt - afa_kum)  # ohne die sofort abgezogenen 3.000 €

    p2 = bockau.model_copy(deep=True)
    p2.massnahmen = [Investitionsmassnahme(name="Fenster", kosten=10_000, jahr=3, steuer="herstellung")]
    fin2 = analyze(p2, ass)
    rows2 = project(p2, ass, fin2)["zeilen"]
    ex2 = berechnen(p2, ass, fin2, zeilen=rows2)
    assert ex2 is not None
    herstellung = sum(r["aktivierte_kosten"] for r in rows2[:5])
    assert herstellung > 10_000  # inkl. Kostenpuffer
    assert ex2.verkaeufe[4].buchwert == pytest.approx(
        fin2.kosten.gesamt + herstellung - sum(r["afa"] for r in rows2[:5])
    )
