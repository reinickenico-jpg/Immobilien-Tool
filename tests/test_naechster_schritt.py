"""Nächster Schritt: offene Angaben nach ihrer Wirkung auf die Rechnung sortiert (fiktive Objekte)."""

from __future__ import annotations

import pytest

from realestate import naechster_schritt as ns
from realestate.config import default_assumptions
from realestate.models import Property, RentType, Unit


def _we(**kw) -> Unit:  # noqa: ANN003
    basis = {"wohnflaeche": 60, "ist_miete": 550, "mietart": RentType.KALT, "vermietet": True}
    return Unit(**{**basis, **kw})


def _objekt(**kw) -> Property:  # noqa: ANN003
    basis = {
        "name": "Test",
        "kaufpreis": 150_000,
        "bundesland": "Sachsen",
        "provisionsfrei": True,
        "baujahr": 1995,
        "adresse": "Musterstraße 1, 04109 Leipzig",
        "erbbaurecht": False,
        "energieklasse": "C",
        "weg_ruecklage_bestand": 20_000,
        "units": [_we(hausgeld_nicht_umlagefaehig=90, weg_zufuehrung=40)],
    }
    return Property(**{**basis, **kw})


def test_alles_belegt_kein_rechenrelevanter_schritt():
    schritte = ns.naechste_schritte(_objekt(), default_assumptions())
    assert all(s.art in (ns.RISIKO, ns.GERING) for s in schritte)


def test_unbekannte_provision_blockiert_und_steht_vorn():
    p = _objekt(provisionsfrei=False, provision_quote=None)
    schritte = ns.naechste_schritte(p, default_assumptions())
    assert schritte[0].feld == "provision"
    assert schritte[0].art == ns.BLOCKIERT
    assert schritte[0].wirkung is None  # keine Scheinzahl, wenn gar nicht gerechnet werden kann


def test_angenommenes_hausgeld_mit_euro_spanne_und_sortierung():
    # zwei Wohnungen ohne Hausgeld-Angabe → Annahme 60 €/WE; Bandbreite 40–150 €/WE
    p = _objekt(units=[_we(), _we()], baujahr=None)
    schritte = ns.naechste_schritte(p, default_assumptions())
    hg = next(s for s in schritte if s.feld == "hausgeld")
    assert hg.art == ns.CASHFLOW
    assert hg.wirkung == pytest.approx(2 * (150 - 40), rel=0.01)
    assert "220 €" in hg.text
    wirkungen = [s.wirkung for s in schritte if s.art in (ns.CASHFLOW, ns.STEUER)]
    assert wirkungen == sorted(wirkungen, reverse=True)
    # Baujahr ändert nur die AfA → Steuer, nicht den Cashflow vor Steuern
    bj = next(s for s in schritte if s.feld == "baujahr")
    assert bj.art == ns.STEUER and bj.wirkung > 0


def test_angabe_ohne_wirkung_wird_als_gering_gefuehrt():
    # Zuführung unbekannt, aber kein nicht umlagefähiges Hausgeld je Wohnung → Variation ändert nichts
    p = _objekt(units=[_we(hausgeld_nicht_umlagefaehig=None, weg_zufuehrung=None)])
    schritte = ns.naechste_schritte(p, default_assumptions())
    zf = [s for s in schritte if s.feld == "weg_zufuehrung"]
    assert zf and zf[0].art == ns.GERING
    assert schritte[-1].art in (ns.GERING, ns.RISIKO)


def test_rücklage_aus_unterlagen_ist_kein_offener_schritt():
    p = _objekt(weg_ruecklage_bestand=None)
    ass = default_assumptions()
    assert "ruecklage_bestand" in {s.feld for s in ns.naechste_schritte(p, ass)}
    kz = {"weg_ruecklage_stand": 30_000.0, "weg_ruecklage_datum": "2025-06-30"}
    assert "ruecklage_bestand" not in {s.feld for s in ns.naechste_schritte(p, ass, kz)}
