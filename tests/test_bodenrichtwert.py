"""Bodenrichtwert aus BORIS (Punktabfrage) – Netzabrufe sind gemockt; Antworten im echten Format des Dienstes."""

from __future__ import annotations

from datetime import date

import pytest

from realestate import bodenrichtwert as brw
from realestate import marktdaten

# Gekürzte Antwort von BORIS Sachsen (GetFeatureInfo, INFO_FORMAT=text/plain), Stand 10.12.2026
LEIPZIG = """GetFeatureInfo results:

Layer 'brw_bauland_2026'
  Feature 1367487: 
    BODENRICHTWERT_TEXT = '2400'
    BEMERKUNGEN = '---'
    BODENRICHTWERTNUMMER = '71300402'
    ENTWICKLUNGSZUSTAND_TEXT = 'Baureifes Land'
    GA_POST_NAME = 'Gutachterausschuss für Grundstückswerte in der Stadt Leipzig'
    GA_WWW = 'http://www.gutachterausschuss.leipzig.de'
    NUTZUNG_TEXT = 'Kerngebiet'
    STICHTAG_TXT = '01.01.2026'
    BRZ_TEXT = 'beitragsfrei'
"""
KEIN_TREFFER = "GetFeatureInfo results:\n\n  Search returned no results.\n"


def test_antwort_lesen():
    [f] = brw.merkmale_lesen(LEIPZIG)
    b = brw.aus_merkmalen(f, 2026, brw.dienst("Sachsen"))
    assert b.wert_qm == 2400.0
    assert (b.stichtag, b.nutzung, b.beitragszustand) == ("01.01.2026", "Kerngebiet", "beitragsfrei")
    assert b.gutachterausschuss_web == "http://www.gutachterausschuss.leipzig.de"
    assert b.bemerkungen is None  # „---“ heißt leer
    assert "BORIS Sachsen" in b.quelle


@pytest.mark.parametrize(
    "text,wert", [("2400", 2400.0), ("1.250", 1250.0), ("12,50", 12.5), ("", None), ("ohne Wert", None)]
)
def test_zahl_nie_still_null(text, wert):
    assert brw.zahl(text) == wert


def test_sucht_rueckwaerts_bis_zum_letzten_veroeffentlichten_jahr():
    """Landkreis Zwickau veröffentlicht im Zwei-Jahres-Takt: 2026 und 2025 ohne Treffer, 2024 mit Wert."""
    gefragt: list[str] = []

    def abruf(url: str, params: dict, timeout: float) -> str:
        gefragt.append(params["LAYERS"])
        return LEIPZIG.replace("2026", "2024") if params["LAYERS"].endswith("2024") else KEIN_TREFFER

    [b] = brw.abfragen(50.7181, 12.4961, "Sachsen", heute=date(2026, 12, 10), abruf=abruf)
    assert gefragt == ["brw_bauland_2026", "brw_bauland_2025", "brw_bauland_2024"]
    assert (b.jahr, b.stichtag) == (2024, "01.01.2024")


def test_punkt_und_achsenfolge_in_der_abfrage():
    p = brw.abfrage_parameter("brw_bauland_2026", 51.0, 12.0)
    assert p["CRS"] == "EPSG:4326" and p["VERSION"] == "1.3.0"
    s, w, n, o = map(float, p["BBOX"].split(","))
    assert s < 51.0 < n and w < 12.0 < o  # WMS 1.3.0 mit EPSG:4326: erst Breite, dann Länge
    assert p["I"] == p["J"] == brw.FENSTER_PIXEL // 2


def test_kein_treffer_und_nicht_angebundenes_land():
    assert brw.abfragen(50.5, 12.7, "Sachsen", abruf=lambda *a: KEIN_TREFFER) == []
    assert brw.abfragen(48.1, 11.6, "Bayern", abruf=lambda *a: pytest.fail("kein Abruf")) == []
    assert brw.abfragen(48.1, 11.6, None) == []


def test_netzfehler_wird_gemeldet():
    def kaputt(*a):  # noqa: ANN002, ANN202
        raise ConnectionError("offline")

    with pytest.raises(brw.BodenrichtwertFehler, match="nicht erreichbar"):
        brw.abfragen(51.3, 12.4, "Sachsen", abruf=kaputt)


def _abgleich(abgerufen_jetzt: bool = False, **kw) -> marktdaten.Abgleich:
    from datetime import datetime

    stand = datetime.now().isoformat(timespec="seconds") if abgerufen_jetzt else "2026-12-10T08:00:00"
    g = {"name": "Leipzig", "bundesland": "Sachsen", "lat": 51.34, "lon": 12.37, "ags": None, "wikidata": None}
    return marktdaten.Abgleich(abgerufen=stand, gemeinde=g, **kw)


def test_abgleich_holt_bodenrichtwert_und_nennt_quelle(monkeypatch):
    monkeypatch.setattr(brw, "_abruf_http", lambda url, params, t: LEIPZIG)
    a = _abgleich()
    assert marktdaten._bodenrichtwert_holen(a)
    assert a.bodenrichtwert[0]["wert_qm"] == 2400.0
    assert "BORIS Sachsen – Bodenrichtwerte" in a.quellen
    zurueck = marktdaten.Abgleich.from_json(a.to_json())
    assert zurueck.bodenrichtwert == a.bodenrichtwert


def test_abgleich_offline_meldet_statt_abzubrechen(monkeypatch):
    def kaputt(*a):  # noqa: ANN002, ANN202
        raise ConnectionError("offline")

    monkeypatch.setattr(brw, "_abruf_http", kaputt)
    a = _abgleich()
    assert not marktdaten._bodenrichtwert_holen(a)
    assert a.bodenrichtwert is None
    assert any(f.startswith("Bodenrichtwert (BORIS)") for f in a.fehler)


def test_alter_cache_ohne_bodenrichtwert_wird_ergaenzt(monkeypatch):
    """Gespeicherte Abgleiche von vor der Anbindung: nur der Bodenrichtwert wird nachgeholt, nichts anderes."""

    class Speicher:
        def __init__(self) -> None:
            alt = _abgleich(abgerufen_jetzt=True).to_json().replace(', "bodenrichtwert": null', "")
            self.daten = {marktdaten.cache_key(None, None, "Leipzig", None, None): alt}

        def marktdaten_get(self, k: str) -> str | None:
            return self.daten.get(k)

        def marktdaten_put(self, k: str, v: str) -> None:
            self.daten[k] = v

    monkeypatch.setattr(brw, "_abruf_http", lambda url, params, t: LEIPZIG)
    sp = Speicher()
    assert "bodenrichtwert" not in next(iter(sp.daten.values()))
    a = marktdaten.live_abgleich(None, None, "Leipzig", storage=sp)
    assert a.bodenrichtwert[0]["wert_qm"] == 2400.0
    assert marktdaten.Abgleich.from_json(next(iter(sp.daten.values()))).bodenrichtwert == a.bodenrichtwert
