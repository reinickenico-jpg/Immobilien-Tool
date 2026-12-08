"""Tarifjahr 2027: wählbar, rechnet bis zur Verkündung der Reform mit dem Tarif 2026 – immer mit Hinweis."""

from __future__ import annotations

from realestate import tax
from realestate.models import TaxProfile


def test_2027_waehlbar_und_wie_2026():
    assert tax.tarifjahre() == [2025, 2026, 2027]
    for zve in (10_000, 15_000, 40_000, 100_000, 300_000):
        assert tax.einkommensteuer(zve, year=2027) == tax.einkommensteuer(zve, year=2026)
    p26, p27 = TaxProfile(tarifjahr=2026), TaxProfile(tarifjahr=2027)
    assert tax.gesamtsteuer(60_000, p27) == tax.gesamtsteuer(60_000, p26)


def test_hinweis_nur_ohne_eigenen_tarif():
    assert tax.tarif_hinweis(2026) is None
    assert "noch nicht verkündet" in tax.tarif_hinweis(2027) and "Tarif 2026" in tax.tarif_hinweis(2027)
    assert "kein Tarif hinterlegt" in tax.tarif_hinweis(2030)  # nie still einen anderen Tarif


def test_tarif_2026_unveraendert():
    # Kontrollwerte nach § 32a EStG 2026 (Grundfreibetrag 12.348 €)
    assert tax.einkommensteuer(12_348, year=2026) == 0
    assert tax.einkommensteuer(12_349, year=2026) == 0
    # z = 2,2201: (173,10·z + 2.397)·z + 1.034,87 = 7.209,6 → abgerundet 7.209
    assert tax.einkommensteuer(40_000, year=2026) == 7_209


def test_einstellungen_zeigen_hinweis(tmp_path, monkeypatch):
    from streamlit.testing import v1 as st_testing
    from tests.test_app import APP, offline_machen, seite_oeffnen

    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    offline_machen(monkeypatch)
    at = st_testing.AppTest.from_file(APP, default_timeout=120).run()
    seite_oeffnen(at, "Einstellungen")
    next(s for s in at.selectbox if s.label == "Tarifjahr").set_value(2027).run()
    assert not at.exception
    assert any("noch nicht verkündet" in m.value for m in at.markdown)
