"""Zins und Anschlusszins direkt je Szenario statt als Änderung in Prozentpunkten."""

from __future__ import annotations

import pytest

from realestate import cockpit as ck
from realestate.config import default_assumptions
from test_entscheidung import gutes_objekt


def _ass(zins: float = 0.04, anschluss: float = 0.045):  # noqa: ANN202
    a = default_assumptions()
    a.financing.sollzins, a.financing.anschlusszins = zins, anschluss
    return a


def test_fester_satz_hat_vorrang_vor_der_aenderung():
    spec = {"anschlusszins_delta": 0.02, "anschlusszins": 0.05}
    _, a, _ = ck.szenario_anwenden(gutes_objekt(), _ass(), spec)
    assert a.financing.anschlusszins == pytest.approx(0.05)  # nicht 4,5 % + 2 Pp.


def test_ohne_festen_satz_gilt_annahme_plus_aenderung():
    z = ck.szenario_zinsen(_ass(), {"zins_delta": 0.005, "anschlusszins_delta": 0.02})
    assert z == {"sollzins": pytest.approx(0.045), "anschlusszins": pytest.approx(0.065)}
    assert ck.szenario_zinsen(_ass(), {}) == {"sollzins": 0.04, "anschlusszins": 0.045}
    assert ck.szenario_zinsen(_ass(0.003), {"zins_delta": -0.005})["sollzins"] == 0.0  # nie negativ


def test_editor_speichert_nur_geaenderte_zinsen():
    ass, spec = _ass(), {"anschlusszins_delta": 0.02}
    assert ck.zins_eingabe(ass, spec, "anschlusszins", 0.065) is None  # unverändert: folgt weiter der Annahme
    assert ck.zins_eingabe(ass, spec, "anschlusszins", 0.045) == 0.045  # eigener Satz (z. B. 4,5 %)
    assert ck.zins_eingabe(ass, spec, "sollzins", None) is None
    assert ck.zins_eingabe(ass, {"anschlusszins": 0.06}, "anschlusszins", 0.06) == 0.06  # gespeicherter Satz bleibt


def test_specs_nehmen_feste_saetze_und_alte_aenderungen_an():
    s = ck.szenario_specs({"vorsichtig": {"anschlusszins": 0.05, "zins_delta": 0.01}, "Basis": {"sollzins": None}})
    assert s["vorsichtig"]["anschlusszins"] == 0.05 and s["vorsichtig"]["zins_delta"] == 0.01
    assert "sollzins" not in s["Basis"]


def test_basis_szenario_mit_eigenem_zins():
    prop = gutes_objekt()
    ass = _ass()
    erg = {x.name: x for x in ck.szenarien(prop, ass, ck.szenario_specs({"Basis": {"sollzins": 0.06}}))}
    assert erg["Basis"].annahmen["Zins"] == pytest.approx(0.06)
    assert erg["optimistisch"].annahmen["Zins"] == pytest.approx(0.035)  # Konfiguration: −0,5 Pp.
