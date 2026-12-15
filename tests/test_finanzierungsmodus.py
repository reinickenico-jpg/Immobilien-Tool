"""Finanzierungsmodus (Modell-Version 1.20.0): eine Rechenstelle für das Erwerbseigenkapital, Projektstandard für
neue Analysen, unveränderte Zahlen für gespeicherte Altanalysen."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from realestate import cockpit, projection, verkauf
from realestate.config import default_assumptions, load_defaults
from realestate.finance import FINANZIERUNGSMODI, analyze, erwerbs_eigenkapital
from realestate.models import Assumptions, Financing
from realestate.pipeline import run
from realestate.storage import Storage
from test_cockpit import eingaben


def test_projektstandard_kommt_aus_der_konfiguration():
    fin_cfg = load_defaults()["finanzierung"]
    a = default_assumptions().financing
    assert a.finanzierungsmodus == fin_cfg["finanzierungsmodus"] == "kaufpreis"
    assert a.sollzins == fin_cfg["sollzins"]


def test_modus_kaufpreis_bank_finanziert_kaufpreis(bockau):
    a = default_assumptions()
    bockau.renovierung_sofort = 0.0
    f = analyze(bockau, a)
    assert f.finanzierungsmodus == "kaufpreis"
    assert f.erwerbseigenkapital == pytest.approx(f.kosten.nebenkosten)
    assert f.darlehen == pytest.approx(f.kosten.kaufpreis)
    # Gesamtinvestition = Darlehen + Eigenkapitalbedarf (Finanzierungskosten zahlt der Käufer selbst)
    assert f.darlehen + f.eigenkapital == pytest.approx(f.gesamtkapitalbedarf)


def test_modus_kaufpreis_mit_finanzierter_renovierung(bockau):
    a = default_assumptions()
    bockau.renovierung_sofort, bockau.renovierung_finanziert = 10_000.0, True
    f = analyze(bockau, a)
    assert f.darlehen == pytest.approx(f.kosten.kaufpreis + 10_000.0)
    bockau.renovierung_finanziert = False
    g = analyze(bockau, a)
    assert g.darlehen == pytest.approx(g.kosten.kaufpreis)
    assert g.eigenkapital == pytest.approx(f.eigenkapital + 10_000.0)


def test_modus_voll_finanziert_alles(bockau, ass):
    ass.financing.finanzierungsmodus = "voll"
    ass.financing.eigenkapital = 25_000.0  # wird im Modus „voll“ nicht verwendet
    f = analyze(bockau, ass)
    assert f.erwerbseigenkapital == 0.0
    assert f.darlehen == pytest.approx(f.kosten.gesamt)


def test_modus_individuell_nimmt_eingabe(bockau, ass):
    ass.financing.eigenkapital = 12_345.0
    f = analyze(bockau, ass)
    assert f.erwerbseigenkapital == 12_345.0
    assert f.darlehen == pytest.approx(f.kosten.gesamt - 12_345.0)


def test_kaufpreis_unbekannt_nie_still_null(bockau):
    """Fehlende Werte nie still als 0: ohne Kaufpreis gilt die Eingabe, und es gibt einen Hinweis."""
    a = default_assumptions()
    a.financing.eigenkapital = 5_000.0
    bockau.kaufpreis = None
    f = analyze(bockau, a)
    assert f.erwerbseigenkapital == 5_000.0
    assert any("Finanzierungsmodus" in w for w in f.warnungen)


def test_erwerbs_eigenkapital_alle_modi():
    fin = Financing(eigenkapital=7_000.0)
    erwartet = {"kaufpreis": 9_000.0, "voll": 0.0, "individuell": 7_000.0}
    assert set(erwartet) == set(FINANZIERUNGSMODI)
    for modus, wert in erwartet.items():
        fin.finanzierungsmodus = modus  # type: ignore[assignment]
        assert erwerbs_eigenkapital(fin, 100_000.0, 109_000.0) == wert


def test_unbekannter_modus_wird_abgelehnt():
    with pytest.raises(ValidationError):
        Financing(finanzierungsmodus="halb")  # type: ignore[arg-type]


def test_altanalyse_ohne_modus_bleibt_individuell(tmp_path, bockau, ass):
    """Gespeicherte Analysen vor 1.20.0 kennen das Feld nicht: sie behalten ihr festes Eigenkapital und ihre Zahlen."""
    ass.financing.eigenkapital = 20_000.0
    vorher = analyze(bockau, ass)
    alt = json.loads(ass.model_dump_json())
    del alt["financing"]["finanzierungsmodus"]
    db = Storage(tmp_path / "t.db")
    pid = db.save_property(bockau)
    with db.tx() as c:
        c.execute(
            "INSERT INTO analyses (property_id, created, model_version, app_version, label, property_json,"
            " assumptions_json, results_json) VALUES (?,?,?,?,?,?,?,?)",
            (pid, "2026-01-01T00:00:00", "1.19.0", "0.24.0", "alt", bockau.model_dump_json(), json.dumps(alt), "{}"),
        )
    gespeichert = db.list_analyses(pid)[0]
    geladen = Assumptions.model_validate_json(gespeichert["assumptions_json"])
    assert geladen.financing.finanzierungsmodus == "individuell"
    nachher = analyze(bockau, geladen)
    assert (nachher.darlehen, nachher.eigenkapital, nachher.cf_vor_steuern_monat) == (
        vorher.darlehen,
        vorher.eigenkapital,
        vorher.cf_vor_steuern_monat,
    )


def test_rechner_und_maximalpreis_nehmen_das_eingegebene_eigenkapital(bockau):
    basis = default_assumptions()
    assert basis.financing.finanzierungsmodus == "kaufpreis"
    e = eingaben(kaufpreis=100_000.0, eigenkapital=30_000.0)
    a = cockpit.rechner_annahmen(e, basis)
    assert a.financing.finanzierungsmodus == "individuell"
    obj = cockpit.rechner_objekt(e)
    r = cockpit.rechnen(obj, a)
    f = analyze(obj, a)
    assert f.erwerbseigenkapital == 30_000.0
    assert r.darlehen == pytest.approx(f.darlehen)
    m = cockpit.max_kaufpreis_kriterien(bockau, basis, 30_000.0, ek_deckt_nebenkosten=True)
    assert m.preis is not None
    assert m.ergebnis is not None and m.ergebnis.darlehen is not None
    assert m.ergebnis.darlehen == pytest.approx(m.ergebnis.gesamtinvestition - 30_000.0, abs=1.0)


@pytest.mark.parametrize("modus", list(FINANZIERUNGSMODI))
def test_alle_module_nutzen_dasselbe_eigenkapital(bockau, ass, modus):
    """Prognose (IRR-Start), Exit und Kennzahlen bauen auf dem Eigenkapital des Rechenkerns auf – je Modus."""
    ass.financing.finanzierungsmodus = modus
    ass.financing.eigenkapital = 15_000.0
    a = run(bockau, ass)
    f = a.fin
    proj = projection.project(bockau, ass, f)
    assert proj["zeilen"]
    ex = verkauf.berechnen(bockau, ass, f, zeilen=proj["zeilen"])
    assert ex is not None and ex.eigenkapital == pytest.approx(f.eigenkapital)
    assert f.eigenkapital == pytest.approx(
        f.erwerbseigenkapital
        + f.finanzierungskosten_einmalig
        + (0.0 if bockau.renovierung_finanziert else f.renovierung)
    )
