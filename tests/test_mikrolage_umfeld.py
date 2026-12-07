"""Mikrolage: Krankenhaus, Grün/Spielplatz und Störfaktoren (Spielhalle, Casino, Wettbüro, Rotlicht) aus OSM."""

from __future__ import annotations

import pytest
from tests.test_standort import abgleich, objekt

from realestate import marktdaten as md
from realestate import standort as so


def _p(bez: str, anzahl: int, naechste: int, radius: int) -> dict:
    return {"bezeichnung": bez, "radius_m": radius, "anzahl": anzahl, "naechste_m": naechste if anzahl else None}


def _abgleich_neu(spielhalle: int = 0, rotlicht: int = 0, gruen: int = 2, krankenhaus: int = 1) -> dict:
    a = abgleich()
    a["umfeld"].update(
        krankenhaus=_p("Krankenhaus", krankenhaus, 2500, 5000),
        gruen=_p("Park/Spielplatz", gruen, 200, 500),
        spielhalle=_p("Spielhalle/Casino/Wettbüro", spielhalle, 120, 300),
        rotlicht=_p("Bordell/Striplokal", rotlicht, 250, 300),
    )
    return a


def _ind(s: so.Standort, key: str) -> so.Indikator:
    return next(i for i in s.mikro.indikatoren if i.key == key)


def test_overpass_abfrage_enthaelt_alle_filter(monkeypatch):
    gesendet: list[str] = []

    def fake(q: str) -> dict:
        gesendet.append(q)
        return {
            "elements": [
                {"lat": 50.0005, "lon": 12.0, "tags": {"leisure": "adult_gaming_centre"}},
                {"lat": 50.001, "lon": 12.0, "tags": {"shop": "bookmaker"}},
                {"lat": 50.01, "lon": 12.0, "tags": {"amenity": "casino"}},  # ca. 1,1 km – außerhalb 300 m
                {"lat": 50.0, "lon": 12.002, "tags": {"amenity": "hospital"}},
                {"lat": 50.0, "lon": 12.001, "tags": {"leisure": "playground"}},
                {"lat": 50.0, "lon": 12.0015, "tags": {"amenity": "brothel"}},
            ]
        }

    monkeypatch.setattr(md, "_overpass", fake)
    u = md.umfeld(50.0, 12.0)
    q = gesendet[0]
    for teil in ('["leisure"="adult_gaming_centre"]', '["shop"="bookmaker"]', '["amenity"="hospital"]', "brothel"):
        assert teil in q
    assert u["spielhalle"]["anzahl"] == 2 and u["spielhalle"]["naechste_m"] < 100
    assert u["rotlicht"]["anzahl"] == 1
    assert u["krankenhaus"]["anzahl"] == 1 and u["gruen"]["anzahl"] == 1


def test_stoerfaktoren_senken_mikroscore():
    ruhig = so.bewerten(objekt(), _abgleich_neu(), None, so.StandortEingaben())
    belastet = so.bewerten(objekt(), _abgleich_neu(spielhalle=1, rotlicht=1), None, so.StandortEingaben())
    assert _ind(ruhig, "stoerfaktoren").punkte == 1.0
    assert "keine im Umkreis von 300 m" in _ind(ruhig, "stoerfaktoren").wert
    assert _ind(belastet, "stoerfaktoren").punkte == 0.0
    assert "Spielhalle" in _ind(belastet, "stoerfaktoren").wert
    assert belastet.mikro.score < ruhig.mikro.score
    eins = so.bewerten(objekt(), _abgleich_neu(spielhalle=1), None, so.StandortEingaben())
    assert _ind(eins, "stoerfaktoren").punkte == pytest.approx(0.4)


def test_gruen_und_krankenhaus():
    s = so.bewerten(objekt(), _abgleich_neu(gruen=0, krankenhaus=0), None, so.StandortEingaben())
    assert _ind(s, "gruen").punkte == pytest.approx(0.2)
    # Versorgung 0,7 (Supermarkt 1, Arzt 2) × 0,85, ohne Krankenhaus kein Zuschlag
    assert _ind(s, "versorgung").punkte == pytest.approx(0.7 * 0.85)
    s = so.bewerten(objekt(), _abgleich_neu(), None, so.StandortEingaben())
    assert _ind(s, "gruen").punkte == 1.0
    assert _ind(s, "versorgung").punkte == pytest.approx(0.7 * 0.85 + 0.15)
    assert "Krankenhaus: 1" in _ind(s, "versorgung").wert


def test_aelterer_abgleich_ohne_neue_kategorien_bleibt_unbekannt():
    """Gecachte Abgleiche vor dieser Version: keine Null-Punkte, sondern „unbekannt“."""
    s = so.bewerten(objekt(), abgleich(), None, so.StandortEingaben())
    assert _ind(s, "stoerfaktoren").punkte is None and "aktualisieren" in _ind(s, "stoerfaktoren").wert
    assert _ind(s, "gruen").punkte is None
    assert _ind(s, "versorgung").punkte == pytest.approx(0.7)  # bisherige Formel


def test_stoerfaktor_als_risiko():
    from realestate import risiken
    from realestate.config import default_assumptions
    from realestate.pipeline import run

    p = objekt()
    a = run(p, default_assumptions(), mit_prognose=False)
    pts = risiken.bewerten(p, a.fin, a.tax, abgleich=_abgleich_neu(spielhalle=2))
    treffer = [x for x in pts if "Störfaktoren" in x.text]
    assert treffer and treffer[0].bewertung == risiken.SCHLECHT and "2×" in treffer[0].text
    pts = risiken.bewerten(p, a.fin, a.tax, abgleich=_abgleich_neu())
    assert not [x for x in pts if "Störfaktoren" in x.text]
