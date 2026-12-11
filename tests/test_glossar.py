"""Erklärungen der Kennzahlen (ⓘ): vollständig, eine Stelle, in der Hilfe beschrieben."""

from __future__ import annotations

from pathlib import Path

from realestate import cockpit, glossar, kennzahlen, verkauf
from realestate.config import default_assumptions
from realestate.pipeline import run
from test_entscheidung import gutes_objekt

HILFE = " ".join((Path(__file__).resolve().parents[1] / "HILFE.md").read_text(encoding="utf-8").split())


def test_jede_kennzahl_der_uebersicht_ist_erklaert_und_nutzt_dieselbe_formel():
    p, ass = gutes_objekt(), default_assumptions()
    a = run(p, ass)
    rows = a.projection["zeilen"]
    for k in kennzahlen.uebersicht(a, rows, verkauf.berechnen(p, ass, a.fin, zeilen=rows)):
        e = glossar.erklaerung(k.name)
        assert e is not None, k.name
        assert k.formel == e.formel and k.erklaerung.startswith(e.bedeutung.rstrip("."))


def test_alle_teile_vorhanden_und_in_der_hilfe():
    for name, e in glossar.eintraege().items():
        assert all([e.bedeutung, e.formel, e.kosten, e.einordnung, e.grenzen]), name
        assert name.split(" (")[0] in HILFE, f"{name} fehlt in HILFE.md"
        text = glossar.hilfe_text(name)
        for teil in ("Bedeutung", "Formel", "Berücksichtigt", "Einordnung", "Grenzen"):
            assert f"**{teil}:**" in text
    assert glossar.hilfe_text("gibt es nicht") is None


def test_grenzwerte_kommen_aus_der_konfiguration(monkeypatch):
    import realestate.glossar as g

    monkeypatch.setattr(
        g, "load_defaults", lambda: {"ampel": {"bruttorendite": {"gruen": 0.12, "gelb": 0.1, "rot": 0.08}}}
    )
    text = g.erklaerung("Bruttomietrendite").einordnung
    assert "12,0 %" in text and "8,0 %" in text


def test_vergleichszeilen_verweisen_auf_erklaerungen():
    for zeile, name in cockpit.VERGLEICH_GLOSSAR.items():
        assert glossar.erklaerung(name) is not None, zeile
