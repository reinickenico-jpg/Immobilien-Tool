"""Regressionstests: Exposé-Text – Jahreswerte, Soll-Miete, Preis je m², Mio./T€."""

from __future__ import annotations

import pytest

from realestate.extract import extract_from_text, parse_de_number


def _we(text: str):  # noqa: ANN202
    e = extract_from_text("Kaufpreis 99.000 €\n" + text)
    return e, e.property.units[0]


# --- Exposé ------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("text", ["Hausgeld: 3.000 € p.a.", "Hausgeld jährlich: 3.000 €"])
def test_hausgeld_als_jahreswert_wird_monatlich(text):
    e, u = _we(text)
    assert u.hausgeld_gesamt == pytest.approx(250)  # früher 3.000 € pro Monat
    assert any("Hausgeld als Jahreswert" in h for h in e.hinweise)


def test_hausgeld_monatlich_bleibt():
    assert _we("Hausgeld monatlich: 250 €")[1].hausgeld_gesamt == 250


@pytest.mark.parametrize(
    ("text", "monat"),
    [
        ("Mieteinnahmen (Ist) jährlich: 36.480 €", 3040),
        ("Jährliche Mieteinnahmen: 36.480 €", 3040),
        ("Kaltmiete (p.a.): 6.000 €", 500),
        ("Ist-Miete mtl.: 450 €", 450),
    ],
)
def test_miete_jahreswert_in_allen_schreibweisen(text, monat):
    assert _we(text)[1].ist_miete == pytest.approx(monat)


def test_soll_miete_wird_nicht_als_ist_miete_gelesen():
    u = _we("Mieteinnahmen (Soll): 600 €\nMieteinnahmen (Ist): 450 €")[1]
    assert u.ist_miete == 450 and u.soll_miete == 600


@pytest.mark.parametrize(
    "text", ["Kaufpreis pro m²: 1.450 €\nKaufpreis: 145.000 €", "Kaufpreis je m² 1.450 €/m²\nKaufpreis 145.000 €"]
)
def test_kaufpreis_je_qm_ist_nicht_der_kaufpreis(text):
    assert extract_from_text(text).property.kaufpreis == 145000


@pytest.mark.parametrize(("text", "wert"), [("Kaufpreis: 1,2 Mio. €", 1_200_000), ("Kaufpreis: 890 T€", 890_000)])
def test_kaufpreis_mit_mio_und_tausend(text, wert):
    assert extract_from_text(text).property.kaufpreis == pytest.approx(wert)


@pytest.mark.parametrize(
    ("s", "wert"),
    [("1,2 Mio", 1_200_000), ("1,2 Mio.", 1_200_000), ("890 T€", 890_000), ("89.000", 89000), ("Mio", None)],
)
def test_zahlen_mit_einheit(s, wert):
    assert parse_de_number(s) == (pytest.approx(wert) if wert else None)
