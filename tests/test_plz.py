"""Bundesland aus PLZ: überwiegendes Land, Ausnahmen, uneindeutige Leitregionen ohne Ergebnis."""

from __future__ import annotations

import pytest

from realestate.config import BUNDESLAENDER
from realestate.plz import AUSNAHMEN, LEITREGION, bundesland_aus_plz


@pytest.mark.parametrize(
    ("plz", "land"),
    [
        ("09112", "Sachsen"),
        ("10115", "Berlin"),
        ("80331", "Bayern"),
        ("70173", "Baden-Württemberg"),
        ("20095", "Hamburg"),
        ("28195", "Bremen"),
        ("27568", "Bremen"),  # Bremerhaven
        ("63739", "Bayern"),  # Aschaffenburg in Leitregion 63 (sonst Hessen)
        ("89231", "Bayern"),  # Neu-Ulm in Leitregion 89 (sonst BW)
        ("99084", "Thüringen"),
        ("39104", "Sachsen-Anhalt"),
        ("24103", "Schleswig-Holstein"),
        ("66111", "Saarland"),
        ("55116", "Rheinland-Pfalz"),
        ("18055", "Mecklenburg-Vorpommern"),
        ("14467", "Brandenburg"),
        ("40213", "Nordrhein-Westfalen"),
        ("30159", "Niedersachsen"),
        ("60311", "Hessen"),
    ],
)
def test_bekannte_staedte(plz, land):
    assert bundesland_aus_plz(plz) == land


@pytest.mark.parametrize("plz", [None, "", "0911", "ABCDE", "21465", "57072", "05000"])
def test_ungueltig_oder_uneindeutig_ohne_ergebnis(plz):
    assert bundesland_aus_plz(plz) is None


def test_nur_gueltige_laendernamen():
    assert set(LEITREGION.values()) | set(AUSNAHMEN.values()) <= set(BUNDESLAENDER)
