"""Roadmap #14: Monte-Carlo – deterministische Grenzfälle, Reproduzierbarkeit, Korrelation."""

import copy

import numpy as np
import pytest

from realestate import montecarlo as mc
from realestate.finance import analyze
from realestate.models import Property, RentType, Unit


def objekt() -> Property:
    return Property(
        name="Test",
        kaufpreis=150_000,
        bundesland="Sachsen",
        provisionsfrei=True,
        units=[
            Unit(bezeichnung=f"WE {i}", wohnflaeche=60, vermietet=True, ist_miete=600, mietart=RentType.KALT)
            for i in (1, 2)
        ],
    )


def ohne_streuung() -> dict:
    c = copy.deepcopy(mc.einstellungen())
    for g in mc.GROESSEN:
        c["verteilungen"][g]["sd"] = 0.0
    c["verteilungen"]["sonderumlage"]["wahrscheinlichkeit_pa"] = 0.0
    return c


def test_deterministischer_grenzfall_entspricht_analyse(ass):
    # Ohne Streuung, ohne Miet-/Kostensteigerung: jedes Jahr CF = 12 × CF vor Steuern der Analyse
    ass.projection.mietsteigerung_pa = 0.0
    ass.projection.kostensteigerung_pa = 0.0
    ass.projection.wertsteigerung_pa = 0.02
    p = objekt()
    f = analyze(p, ass)
    jahre = ass.financing.zinsbindung_jahre  # innerhalb der Zinsbindung
    r = mc.simulieren(p, ass, f, pfade=50, jahre=jahre, cfg=ohne_streuung())
    soll = f.cf_vor_steuern_monat * 12 * jahre
    assert r.cf_kumuliert[0.05] == pytest.approx(soll, abs=0.01)
    assert r.cf_kumuliert[0.95] == pytest.approx(soll, abs=0.01)
    # Vermögen = Kaufpreis × 1,02^n − Restschuld nach Zinsbindung + kumulierter CF
    assert r.vermoegen_ende[0.5] == pytest.approx(150_000 * 1.02**jahre - f.restschuld_zinsbindung + soll, abs=1)
    assert r.p_cf_negativ in (0.0, 1.0)
    # Liquiditätsbedarf = größter kumulierter Fehlbetrag; bei konstantem negativem CF = Summe am Ende
    if soll < 0:
        assert r.liquiditaetsbedarf[0.95] == pytest.approx(-soll, abs=0.01)


def test_anschlusszins_ohne_streuung(ass):
    ass.projection.mietsteigerung_pa = 0.0
    ass.projection.kostensteigerung_pa = 0.0
    p = objekt()
    f = analyze(p, ass)
    zb = ass.financing.zinsbindung_jahre
    r = mc.simulieren(p, ass, f, pfade=10, jahre=zb + 1, cfg=ohne_streuung())
    # Jahr nach der Zinsbindung: neue Annuität = Restschuld × (Anschlusszins + Anschlusstilgung)
    rate_neu = f.restschuld_zinsbindung * (ass.financing.anschlusszins + ass.financing.anschluss_tilgung)
    eff = f.miete.R * 12 * (1 - ass.operating.mietausfall_quote)
    b = f.betrieb
    cf_neu = eff - (b.H + b.M + b.U + b.S + b.F) * 12 - rate_neu
    soll = f.cf_vor_steuern_monat * 12 * zb + cf_neu
    assert r.cf_kumuliert[0.5] == pytest.approx(soll, abs=0.01)


def test_reproduzierbarer_seed(ass):
    p = objekt()
    f = analyze(p, ass)
    a = mc.simulieren(p, ass, f, pfade=300, seed=7)
    b = mc.simulieren(p, ass, f, pfade=300, seed=7)
    c = mc.simulieren(p, ass, f, pfade=300, seed=8)
    assert a.cf_kumuliert == b.cf_kumuliert and a.faecher == b.faecher
    assert a.cf_kumuliert != c.cf_kumuliert
    assert a.cf_kumuliert[0.05] < a.cf_kumuliert[0.5] < a.cf_kumuliert[0.95]
    assert len(a.faecher) == a.jahre and 0 <= a.p_cf_negativ <= 1


def test_korrelation_ueber_marktfaktor():
    cfg = {
        "verteilungen": {g: {"sd": 0.01} for g in mc.GROESSEN},
        "korrelation_markt": {"mietausfall": 1.0, "wertsteigerung": -1.0},
    }
    z = mc.ziehungen(np.random.default_rng(1), 4000, 3, dict.fromkeys(mc.GROESSEN, 0.0), cfg)
    k = np.corrcoef(z["mietausfall"].ravel(), z["wertsteigerung"].ravel())[0, 1]
    assert k == pytest.approx(-1.0, abs=1e-9)
    unabh = np.corrcoef(z["mietausfall"].ravel(), z["kostensteigerung"].ravel())[0, 1]
    assert abs(unabh) < 0.05


def test_grenzen_und_sonderumlage():
    cfg = {
        "verteilungen": {
            "mietausfall": {"sd": 0.5, "min": 0.0, "max": 0.5},
            "sonderumlage": {"wahrscheinlichkeit_pa": 1.0, "qm_von": 30, "qm_bis": 30},
        }
    }
    z = mc.ziehungen(np.random.default_rng(2), 1000, 5, dict.fromkeys(mc.GROESSEN, 0.03), cfg)
    assert z["mietausfall"].min() >= 0.0 and z["mietausfall"].max() <= 0.5
    assert np.all(z["sonderumlage_qm"] == 30)


def test_ohne_miete_keine_simulation(ass):
    p = objekt()
    p.units = [Unit(bezeichnung="WE", wohnflaeche=60, vermietet=True)]
    assert mc.simulieren(p, ass, analyze(p, ass)) is None
