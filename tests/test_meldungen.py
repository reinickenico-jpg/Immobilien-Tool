"""Regression: Meldungen ohne Fachchinesisch – Fehlendes ist kein „Konflikt“, Netzfehler verständlich."""

import requests

from realestate import datenqualitaet, marktdaten
from realestate.finance import analyze
from realestate.models import Property, Unit


def test_fehlender_kaufpreis_ist_kein_widerspruch(ass):
    p = Property(units=[Unit(bezeichnung="WE 1")])
    q = datenqualitaet.bewerten(p, analyze(p, ass))
    assert not any("fehlt" in k.lower() for k in q.konflikte)
    assert any(f.bezeichnung.startswith("Kaufpreis") and f.status == datenqualitaet.FEHLT for f in q.felder)


def test_netzfehler_verstaendlich():
    t = marktdaten.netzfehler_text("Umfelddaten (OpenStreetMap)", requests.ConnectionError("reset by peer 104"))
    assert "nicht erreichbar" in t and "104" not in t and "Jetzt aktualisieren" in t
