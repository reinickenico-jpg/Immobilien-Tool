"""Regression: Meldungen zeigten Zahlen englisch („DSCR 0.50“, „3.57%“, „Kaufpreisfaktor 25.3“)."""

from __future__ import annotations

import re

from realestate.cockpit import beispiel_objekte
from realestate.config import default_assumptions
from realestate.models import Property, Unit
from realestate.pipeline import run
from realestate.validation import validate

ENGLISCH = re.compile(r"\b\d+\.\d{1,2}\s?%|DSCR vor Rücklagen \d+\.\d|Kaufpreisfaktor \d+\.\d")


def test_bericht_und_bewertung_deutsch():
    from realestate.report import markdown_report

    for prop, *_ in beispiel_objekte():
        a = run(prop, default_assumptions())
        assert not ENGLISCH.search(markdown_report(a)), prop.name


def test_validierung_deutsch():
    p = Property(name="x", kaufpreis=500000, provision_quote=3.57, units=[Unit(bezeichnung="WE 1", ist_miete=500)])
    texte = " ".join(m["text"] if "text" in m else str(m) for m in validate(p, run(p, default_assumptions()).fin))
    assert "357,00 %" in texte and not ENGLISCH.search(texte)
