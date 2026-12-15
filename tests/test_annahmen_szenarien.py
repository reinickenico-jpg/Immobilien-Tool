"""Annahmen-Validierung, Szenario-Matrix IST/SOLL × Best/Base/Worst und Eingangswerte je Kennzahl."""

from __future__ import annotations

import pytest

from realestate import cockpit, kennzahlen
from realestate.config import default_assumptions, load_defaults
from realestate.pipeline import run
from realestate.validation import annahmen_pruefen


def test_standardannahmen_sind_plausibel():
    assert annahmen_pruefen(default_assumptions()) == []


def test_annahme_ausserhalb_des_bereichs_warnt(ass):
    oben = load_defaults()["annahmen_plausibel"]["financing.sollzins"][1]
    ass.financing.sollzins = oben + 0.01
    befunde = annahmen_pruefen(ass)
    assert [b["schwere"] for b in befunde if b["feld"] == "sollzins"] == ["warnung"]


def test_prozent_statt_dezimal_ist_fehler(ass):
    ass.operating.mietausfall_quote = 3.0  # „3“ statt 0,03
    assert any(b["schwere"] == "fehler" and b["feld"] == "mietausfall_quote" for b in annahmen_pruefen(ass))


def test_zinsbindung_in_jahren_kein_prozentfehler(ass):
    ass.financing.zinsbindung_jahre = 40
    b = [x for x in annahmen_pruefen(ass) if x["feld"] == "zinsbindung_jahre"]
    assert len(b) == 1 and b[0]["schwere"] == "warnung" and "Jahre" in b[0]["text"]


def test_anschlusszins_unter_sollzins_ist_kein_stress(ass):
    ass.financing.anschlusszins = ass.financing.sollzins - 0.01
    assert any(b["feld"] == "anschlusszins" and b["schwere"] == "info" for b in annahmen_pruefen(ass))


def test_pipeline_zeigt_annahmen_befunde(bockau, ass):
    ass.projection.mietsteigerung_pa = 0.2
    assert any(b["feld"] == "mietsteigerung_pa" for b in run(bockau, ass).befunde)


def test_matrix_ist_entspricht_den_szenarien(bockau, ass):
    m = cockpit.szenario_matrix(bockau, ass)
    assert "SOLL" not in m  # keine SOLL-Miete erfasst → keine Schein-SOLL-Zeile
    assert [e.cf_monat for e in m["IST"]] == [e.cf_monat for e in cockpit.szenarien(bockau, ass)]
    assert [cockpit.SZENARIO_KURZ[e.name] for e in m["IST"]] == ["Best", "Base", "Worst"]


def test_matrix_soll_rechnet_mit_zielmiete(bockau, ass):
    bockau.units[0].soll_miete = 300.0
    m = cockpit.szenario_matrix(bockau, ass)
    ist = {e.name: e for e in m["IST"]}
    soll = {e.name: e for e in m["SOLL"]}
    assert soll["Basis"].miete_monat == pytest.approx(ist["Basis"].miete_monat + 45.0)
    assert soll["Basis"].cf_monat > ist["Basis"].cf_monat
    # WE 2 ohne SOLL-Miete: IST-Stand übernommen, mit Hinweis statt still 0
    assert any("WE 2" in w and "SOLL-Miete" in w for w in soll["Basis"].warnungen)


def test_soll_objekt_vermietet_leerstand_zur_zielmiete(bockau):
    bockau.units[1].vermietet, bockau.units[1].ist_miete, bockau.units[1].soll_miete = False, None, 280.0
    p, hinweise = cockpit.soll_objekt(bockau)
    assert p.units[1].vermietet is True and p.units[1].ist_miete == 280.0
    assert bockau.units[1].vermietet is False  # Original unverändert


def test_jede_kennzahl_nennt_ihre_eingangswerte(bockau, ass):
    a = run(bockau, ass)
    liste = kennzahlen.uebersicht(a, a.projection["zeilen"], None)
    assert liste and all(k.eingaben for k in liste)
