"""Eigener Mietpfad: Mieterhöhungen je Jahr selbst festlegen (Annahmen und je Szenario)."""

from __future__ import annotations

import math

import pandas as pd
import pytest
from pydantic import ValidationError

from realestate import cockpit as ck
from realestate import langfrist, montecarlo
from realestate.config import default_assumptions
from realestate.finance import analyze
from realestate.models import Assumptions, MietSchritt
from realestate.projection import (
    kappung_hinweis,
    mietpfad_text,
    mittlere_mietsteigerung,
    project,
    rent_factor,
)
from test_entscheidung import gutes_objekt


def _pfad(*schritte: tuple[int, float]) -> Assumptions:
    a = default_assumptions()
    a.projection.mietsteigerung_modus = "individuell"
    a.projection.mietschritte = [MietSchritt(jahr=j, erhoehung=e) for j, e in schritte]
    return a


def test_mietfaktor_folgt_den_eigenen_schritten():
    a = _pfad((4, 0.05), (10, 0.10))  # nach 3 Jahren +5 %, nach weiteren 6 Jahren +10 %
    assert [rent_factor(y, a) for y in (1, 3)] == [1.0, 1.0]
    assert rent_factor(4, a) == pytest.approx(1.05)
    assert rent_factor(9, a) == pytest.approx(1.05)
    assert rent_factor(10, a) == pytest.approx(1.155)
    assert rent_factor(30, a) == pytest.approx(1.155)  # danach keine Steigerung mehr


def test_ohne_schritte_bleibt_die_miete_gleich():
    a = _pfad()
    assert rent_factor(20, a) == 1.0
    assert mietpfad_text(a) == "keine Mieterhöhung eingetragen"


def test_jahr_eins_und_unsinnige_werte_abgelehnt():
    with pytest.raises(ValidationError):
        MietSchritt(jahr=1, erhoehung=0.05)  # Jahr 1 ist die heutige Miete
    with pytest.raises(ValidationError):
        MietSchritt(jahr=5, erhoehung=-1.0)


def test_text_je_modus():
    assert mietpfad_text(_pfad((10, 0.10), (4, 0.05))) == "ab Jahr 4 +5,0 %, ab Jahr 10 +10,0 %"
    a = default_assumptions()
    a.projection.mietsteigerung_pa = 0.015
    assert mietpfad_text(a) == "+1,5 % pro Jahr"
    a.projection.mietsteigerung_modus = "stufen"
    assert mietpfad_text(a) == f"alle {a.projection.stufen_intervall_jahre} Jahre +5,0 %"


def test_mittlere_steigerung_entspricht_dem_endwert():
    a = _pfad((4, 0.05), (10, 0.10))
    m = mittlere_mietsteigerung(a, 15)
    assert (1 + m) ** 14 == pytest.approx(rent_factor(15, a))
    j = default_assumptions()
    assert mittlere_mietsteigerung(j, 15) == j.projection.mietsteigerung_pa


def test_kappungshinweis_greift_auch_beim_eigenen_pfad():
    assert kappung_hinweis(_pfad((4, 0.05), (10, 0.10))) is None
    assert kappung_hinweis(_pfad((2, 0.15), (4, 0.10))) is not None  # 26,5 % in drei Jahren


def test_prognose_rechnet_mit_dem_pfad():
    prop = gutes_objekt()
    a = _pfad((4, 0.05), (10, 0.10))
    zeilen = project(prop, a)["zeilen"]
    m1 = zeilen[0]["miete_monat"]
    assert zeilen[2]["miete_monat"] == pytest.approx(m1)
    assert zeilen[3]["miete_monat"] == pytest.approx(m1 * 1.05)
    assert zeilen[9]["miete_monat"] == pytest.approx(m1 * 1.155)


def test_specs_speichern_und_loeschen_den_mietpfad():
    s = ck.szenario_specs({"vorsichtig": {ck.MIETPFAD: [[6, 0.03]]}})
    assert s["vorsichtig"][ck.MIETPFAD] == [[6, 0.03]]
    assert ck.MIETPFAD not in ck.szenario_specs({"vorsichtig": {ck.MIETPFAD: None}})["vorsichtig"]


def test_szenario_mit_pfad_ersetzt_pauschale_steigerung():
    ass = default_assumptions()
    _, a, hinweise = ck.szenario_anwenden(gutes_objekt(), ass, {"mietsteigerung_pa": 0.02, ck.MIETPFAD: [[4, 0.05]]})
    assert a.projection.mietsteigerung_modus == "individuell"
    assert rent_factor(4, a) == pytest.approx(1.05) and not hinweise
    assert ass.projection.mietsteigerung_modus == "jaehrlich"  # Original unverändert


def test_pauschale_szenario_steigerung_meldet_ersetzten_eigenen_pfad():
    _, a, hinweise = ck.szenario_anwenden(gutes_objekt(), _pfad((4, 0.05)), {"mietsteigerung_pa": 0.02})
    assert a.projection.mietsteigerung_modus == "jaehrlich"
    assert any("eigenen Mietpfad" in h for h in hinweise)
    _, b, keine = ck.szenario_anwenden(gutes_objekt(), _pfad((4, 0.05)), {})
    assert b.projection.mietsteigerung_modus == "individuell" and not keine  # Basis behält den Pfad


def test_tabelle_wird_zu_pfaden():
    zeilen = [
        {"Ab Jahr": 4, "Basis": 5.0, "vorsichtig": None},
        {"Ab Jahr": 10, "Basis": 10.0, "vorsichtig": math.nan},
        {"Ab Jahr": 4, "Basis": 2.0, "vorsichtig": 3.0},  # doppeltes Jahr: zusammengerechnet
        {"Ab Jahr": None, "Basis": 7.0, "vorsichtig": 1.0},  # ohne Jahr: ignoriert
        {"Ab Jahr": 1, "Basis": 7.0, "vorsichtig": 1.0},  # Jahr 1 = heute: ignoriert
    ]
    pfade = ck.mietpfade_aus_zeilen(zeilen, ["Basis", "vorsichtig"])
    assert pfade["Basis"][0][0] == 4 and pfade["Basis"][0][1] == pytest.approx(1.05 * 1.02 - 1)
    assert pfade["Basis"][1] == [10, pytest.approx(0.10)]
    assert pfade["vorsichtig"] == [[4, pytest.approx(0.03)]]
    assert ck.mietpfade_aus_zeilen([], ["Basis"]) == {}


def test_langfristvergleich_und_szenariotabelle_nutzen_den_pfad():
    prop = gutes_objekt()
    ass = default_assumptions()
    specs = {"flach": {ck.MIETPFAD: [[50, 0.0]]}, "steigend": {ck.MIETPFAD: [[2, 0.10]]}}
    lang = {s.name: s for s in langfrist.vergleichen(prop, ass, specs)}
    assert lang["steigend"].meilensteine[-1].gesamtergebnis > lang["flach"].meilensteine[-1].gesamtergebnis
    erg = {x.name: x for x in ck.szenarien(prop, ass, specs)}
    assert erg["steigend"].mietpfad == "ab Jahr 2 +10,0 %"


def test_monte_carlo_mittelt_den_pfad():
    prop = gutes_objekt()
    a = _pfad((4, 0.05), (10, 0.10))
    e = montecarlo.simulieren(prop, a, analyze(prop, a), pfade=50, jahre=10)
    assert e is not None
    assert any("gemittelt" in h for h in e.hinweise)


def test_editor_zeilen_zu_mietschritten():
    from seiten.analyse import mietschritte_aus_tabelle

    df = pd.DataFrame({"Ab Jahr": [10, 4, None, 7], "Plus %": [10.0, 5.0, 3.0, None]})
    schritte = mietschritte_aus_tabelle(df)
    assert [(s.jahr, s.erhoehung) for s in schritte] == [(4, pytest.approx(0.05)), (10, pytest.approx(0.10))]
