import pytest

from realestate import bank
from realestate.finance import analyze


def test_abnahme_issue_12():
    """111.000 € Darlehen ÷ 80.000 € Beleihungswert = 138,75 %"""
    assert bank.beleihungsauslauf(111_000, 80_000) == pytest.approx(1.3875)
    assert bank.beleihungsauslauf(111_000, None) is None
    assert bank.beleihungsauslauf(None, 80_000) is None


def test_bank_sicht_mit_bankwert(bockau, ass):
    fin = analyze(bockau, ass)
    s = bank.bank_sicht(bockau, fin, ass, beleihungswert=80_000)
    assert s.darlehen == pytest.approx(87_745.30, abs=0.01)
    assert s.beleihungsauslauf == pytest.approx(87_745.30 / 80_000)
    assert s.ltv == pytest.approx(87_745.30 / 79_000)  # Kaufpreis als Marktwert-Näherung
    assert s.marktwert_quelle == "Kaufpreis als Näherung"
    assert s.ampel == "rot" and s.blankoanteil == pytest.approx(7_745.30, abs=0.01)
    assert any("keine Kreditzusage" in h for h in s.hinweise)


def test_beleihungswert_schaetzung():
    # Sachwert: 100.000 × 0,85 = 85.000; Ertragswert: 6.000 × 0,75 / 0,05 = 90.000 → Minimum 85.000
    w, sach, ertrag = bank.beleihungswert_schaetzen(100_000, 6_000)
    assert sach == pytest.approx(85_000) and ertrag == pytest.approx(90_000) and w == pytest.approx(85_000)
    assert bank.beleihungswert_schaetzen(None, None) == (None, None, None)


def test_haushalt_mit_mietansatz_und_verschuldung(bockau, ass):
    fin = analyze(bockau, ass)
    s = bank.bank_sicht(
        bockau,
        fin,
        ass,
        marktwert=90_000,
        haushalt_ueberschuss_monat=800,
        bestehende_verbindlichkeiten=20_000,
        vermoegen_aktiva=30_000,
    )
    b = fin.betrieb
    assert s.miete_bankansatz_monat == pytest.approx(510 * 0.75)
    assert s.haushalt_nachher == pytest.approx(800 + 510 * 0.75 - fin.rate - b.H - b.M - b.S)
    assert s.gesamtverschuldung == pytest.approx(20_000 + fin.darlehen)
    assert s.nettovermoegen_nachher == pytest.approx(30_000 + 90_000 - 20_000 - fin.darlehen)
    assert s.marktwert_quelle == "eigene Angabe/Gutachten"


def test_anschluss_und_fehlende_daten(bockau, ass):
    fin = analyze(bockau, ass)
    s = bank.bank_sicht(bockau, fin, ass)
    assert s.restschuld_zinsbindung == pytest.approx(fin.restschuld_zinsbindung)
    assert s.rate_anschluss_stress == pytest.approx(fin.restschuld_zinsbindung * (0.07 + 0.02) / 12)
    assert s.haushalt_nachher is None and any("Haushaltsrechnung fehlt" in h for h in s.hinweise)
