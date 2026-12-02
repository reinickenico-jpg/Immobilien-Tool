"""Synthetische Regressionen; keine archivierten Originalinserate."""

import pytest

from realestate.extract import extract_from_text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Kaltmiete: 510 €", 510),
        ("Jahresnettokaltmiete: 6.120 €", 510),
        ("Nettokaltmiete: 1.061,30 € monatlich", 1061.30),
    ],
)
def test_einzelmiete(text, expected):
    prop = extract_from_text("Kaufpreis: 79.000 €\n" + text).property
    assert prop.units[0].ist_kaltmiete == pytest.approx(expected)


def test_paket_gleiche_einzelmieten():
    prop = extract_from_text(
        "Kaufpreis: 330.000 €\n3 Wohnungen\n"
        "WE 1\nKaltmiete: 600 €\n"
        "WE 2\nKaltmiete: 600 €\n"
        "WE 3\nKaltmiete: 520 €"
    ).property
    assert [u.ist_kaltmiete for u in prop.units] == [600, 600, 520]
    assert prop.angegebene_miete_gesamt == 1720


def test_paket_unterschiedliche_einzelmieten():
    prop = extract_from_text(
        "Kaufpreis: 79.000 €\n2 Wohnungen\n"
        "WE 2\nKaltmiete: 210 €\n"
        "WE 11\nKaltmiete: 300 €"
    ).property
    assert [u.ist_kaltmiete for u in prop.units] == [210, 300]
    assert prop.angegebene_miete_gesamt == 510
