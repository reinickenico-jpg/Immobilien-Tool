"""Live-Abgleich: alle Netzabrufe gemockt."""

from datetime import date, datetime, timedelta

import pytest

from realestate import marktdaten as md
from realestate.storage import Storage

NOMI_SEARCH = [
    {
        "lat": "50.3187",
        "lon": "11.9155",
        "display_name": "Ludwigstraße 1, Hof",
        "address": {"state": "Bayern", "postcode": "95028", "suburb": "Altstadt", "town": "Hof"},
    }
]
NOMI_REVERSE = {
    "name": "Hof",
    "extratags": {"de:amtlicher_gemeindeschluessel": "09464000", "wikidata": "Q6938"},
    "address": {"state": "Bayern"},
}
WIKIDATA = {
    "results": {
        "bindings": [
            {"pop": {"value": str(p)}, "date": {"value": f"{y}-12-31T00:00:00Z"}}
            for y, p in [(2014, 45000), (2015, 45100), (2020, 45173), (2021, 45125), (2025, 46624)]
        ]
        + [{"pop": {"value": "46000"}, "date": {"value": "2025-06-30T00:00:00Z"}}]
    }
}
OVERPASS = {
    "elements": [
        {"lat": 50.3190, "lon": 11.9155, "tags": {"highway": "bus_stop"}},
        {"lat": 50.3195, "lon": 11.9160, "tags": {"highway": "bus_stop"}},
        {"lat": 50.3230, "lon": 11.9155, "tags": {"railway": "station"}},
        {"center": {"lat": 50.3200, "lon": 11.9150}, "tags": {"shop": "supermarket"}},
        {"lat": 50.3200, "lon": 11.9170, "tags": {"amenity": "pharmacy"}},
        {"lat": 50.3201, "lon": 11.9171, "tags": {"amenity": "doctors"}},
    ]
}


@pytest.fixture
def mock_net(monkeypatch):
    calls = []

    def fake_nominatim(path, params):
        calls.append(("nominatim", path, params))
        return NOMI_SEARCH if path == "search" else NOMI_REVERSE

    def fake_get(url, params=None, timeout=20.0, data=None, headers=None):
        calls.append(("get", url))
        if "wikidata" in url:
            return WIKIDATA
        if "overpass" in url:
            return OVERPASS
        raise AssertionError(url)

    monkeypatch.setattr(md, "_nominatim", fake_nominatim)
    monkeypatch.setattr(md, "_get", fake_get)
    return calls


def test_live_abgleich_complete(mock_net, tmp_path):
    db = Storage(tmp_path / "m.sqlite")
    a = md.live_abgleich("Ludwigstraße 1", "95028", "Hof", storage=db)
    assert a.gemeinde["ags"] == "09464000" and a.gemeinde["bundesland"] == "Bayern"
    assert a.gemeinde["plz"] == "95028"
    # letzter Stichtag je Jahr zählt (31.12. statt 30.06.)
    assert a.bevoelkerung[-1] == (2025, 46624)
    assert a.trend_5j == pytest.approx(46624 / 45173 - 1)
    assert a.trend_10j == pytest.approx(46624 / 45100 - 1)
    assert a.umfeld["haltestelle"]["anzahl"] == 2
    assert a.umfeld["bahnhof"]["naechste_m"] is not None
    assert a.vorschlag_lage["bevoelkerung"][0] == 10
    assert 0 < a.vorschlag_lage["verkehr"][0] <= 15
    assert not a.fehler
    # strukturierte Suche mit PLZ wird verwendet
    search = [c for c in mock_net if c[0] == "nominatim" and c[1] == "search"][0][2]
    assert search["postalcode"] == "95028" and search["street"] == "Ludwigstraße 1"


def test_cache_and_refresh(mock_net, tmp_path):
    db = Storage(tmp_path / "m.sqlite")
    md.live_abgleich(None, None, "Hof", storage=db)
    n = len(mock_net)
    md.live_abgleich(None, None, "Hof", storage=db)
    assert len(mock_net) == n  # aus Cache
    md.live_abgleich(None, None, "Hof", storage=db, erzwingen=True)
    assert len(mock_net) > n


def test_stale_cache_refetched(mock_net, tmp_path):
    db = Storage(tmp_path / "m.sqlite")
    a = md.live_abgleich(None, None, "Hof", storage=db)
    a.abgerufen = (datetime.now() - timedelta(days=400)).isoformat(timespec="seconds")
    db.marktdaten_put(md.cache_key(None, None, "Hof", None, None), a.to_json())
    n = len(mock_net)
    md.live_abgleich(None, None, "Hof", storage=db)
    assert len(mock_net) > n


def test_network_errors_collected(monkeypatch):
    def boom(*a, **k):
        raise md.DatenquelleFehler("nominatim.openstreetmap.org antwortet mit HTTP 629")

    monkeypatch.setattr(md, "_nominatim", boom)
    a = md.live_abgleich(None, None, "Hof")
    assert a.gemeinde is None and a.fehler and "629" in a.fehler[0]


def test_trend_and_proposals():
    assert md.trend([(2020, 100)], 5) is None
    assert md.trend([(2020, 100), (2025, 90)], 5) == pytest.approx(-0.1)
    assert md.vorschlag_bevoelkerung(-0.1)[0] == 0
    assert md.vorschlag_bevoelkerung(None)[0] is None
    assert "−" not in md.vorschlag_bevoelkerung(-0.039)[1] and "-3,9 %" in md.vorschlag_bevoelkerung(-0.039)[1]


def test_parameter_stand_warning():
    assert md.parameter_veraltet(date(2026, 12, 2)) == []
    assert md.parameter_veraltet(date(2028, 1, 1))  # nach > 180 Tagen veraltet


def test_abweichende_plz_wird_gemeldet(mock_net, monkeypatch):
    """Regression: Die Warnung zur abweichenden PLZ wurde direkt danach überschrieben und nie angezeigt."""
    treffer = [dict(NOMI_SEARCH[0], display_name="Markt 1, Gutberletstraße, Leipzig")]
    treffer[0]["address"] = dict(NOMI_SEARCH[0]["address"], postcode="04316")
    monkeypatch.setattr(md, "_nominatim", lambda path, params: treffer if path == "search" else NOMI_REVERSE)
    g = md.adresse_aufloesen("Markt 1", "04109", "Leipzig")
    assert g.anzeige.startswith("Markt 1, Gutberletstraße, Leipzig")
    assert "ACHTUNG: gefundene PLZ 04316 weicht von 04109 ab" in g.anzeige
    assert "ACHTUNG" not in md.adresse_aufloesen("Markt 1", "04316", "Leipzig").anzeige


@pytest.mark.parametrize(
    ("addr", "land"),
    [
        ({"city": "Hamburg", "ISO3166-2-lvl4": "DE-HH"}, "Hamburg"),  # Stadtstaat: kein „state“
        ({"city": "Berlin", "ISO3166-2-lvl4": "DE-BE"}, "Berlin"),
        ({"state": "Saxony", "ISO3166-2-lvl4": "DE-SN"}, "Sachsen"),
        ({"city": "Paris"}, None),
    ],
)
def test_bundesland_auch_fuer_stadtstaaten(addr, land):
    """Regression: Hamburg/Berlin/Bremen hatten kein Bundesland – Bodenrichtwert und Hinweise fehlten."""
    assert md.land_aus_adresse(addr) == land


def test_bevoelkerung_diagramm_ohne_historische_schaetzwerte():
    """Regression: Köln-Reihe aus Wikidata beginnt im Jahr 50 – Diagramm zeigte 0 bis 2025 als flache Linie."""
    reihe = [
        (50, 15000),
        (1000, 20000),
        (1800, 42000),
        (1990, 953551),
        (2000, 962884),
        (2010, 1007119),
        (2024, 1084831),
    ]
    verlauf = md.bevoelkerung_fuer_diagramm(reihe, 30)
    assert verlauf == [(2000, 962884), (2010, 1007119), (2024, 1084831)]
    # Standard kommt aus config/defaults.json
    assert md.bevoelkerung_fuer_diagramm(reihe) == md.bevoelkerung_fuer_diagramm(
        reihe, md.bevoelkerung_diagramm_jahre()
    )
    assert md.bevoelkerung_fuer_diagramm([]) == []
    # Trends rechnen weiter mit der vollständigen Reihe
    assert md.trend(reihe, 10) == pytest.approx(1084831 / 1007119 - 1)


class _Antwort:
    def __init__(self, status: int, json_daten: dict | None = None, text: str = "") -> None:
        self.status_code = status
        self._json = json_daten
        self.text = text
        self.headers = {"content-type": "application/json" if json_daten is not None else "text/csv"}

    def json(self) -> dict:
        if self._json is None:
            raise ValueError("kein JSON")
        return self._json


def test_genesis_fehler_mit_status_und_text(monkeypatch):
    """Regression: Meldung war nur „Abruf fehlgeschlagen (HTTPError)“ – jetzt HTTP-Status, Bedeutung, Anbietertext."""
    import pytest
    import requests

    from realestate import marktdaten as md

    antwort = _Antwort(401, {"Code": 15, "Content": "Sie sind nicht berechtigt", "Type": "ERROR"})
    monkeypatch.setattr(requests, "post", lambda *a, **k: antwort)
    with pytest.raises(md.DatenquelleFehler) as info:
        md.genesis_wert(("nutzer", "pw"), "13211-02-05-4", "14511", regionalvariable="KREISE")
    text = md.netzfehler_text("Regionalstatistik Arbeitslosenquote", info.value)
    assert "HTTP 401" in text and "Zugangsdaten" in text and "nicht berechtigt" in text
    monkeypatch.setattr(requests, "post", lambda *a, **k: _Antwort(503, text="<html>"))
    with pytest.raises(md.DatenquelleFehler, match="HTTP 503: Störung beim Anbieter"):
        md.genesis_wert("token", "x", "14511")
    monkeypatch.setattr(requests, "post", lambda *a, **k: _Antwort(200, text="Zeit;WERT\n2020;1"))
    assert md.genesis_wert("token", "x", "14511")["csv"].startswith("Zeit")


def test_netzfehler_text_nennt_http_status():
    import requests

    from realestate import marktdaten as md

    r = requests.Response()
    r.status_code = 404
    assert "HTTP 404" in md.netzfehler_text("X", requests.HTTPError(response=r))
