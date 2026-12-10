"""Hochwasser: Überschwemmungsgebiete am Objektpunkt – Abfrage, Auswertung, Einstufung, Live-Abgleich (ohne Netz)."""

from datetime import datetime

import pytest
import requests

from realestate import hochwasser as hw
from realestate import marktdaten

JETZT = datetime(2026, 12, 10, 12, 0)
MULDE = {"GEWAESSER": "Vereinigte Mulde", "NAME": "Vereinigte Mulde", "NUMMER": "F-5491001"}


def abruf_mit(antworten: dict[int, dict], protokoll: list | None = None):
    """Antwort je Ebenen-ID (Zahl am Ende der URL vor /query)."""

    def _abruf(url, params, timeout):
        ebene = int(url.rstrip("/").split("/")[-2])
        if protokoll is not None:
            protokoll.append((url, params))
        return antworten[ebene]

    return _abruf


def test_nicht_angebundenes_land_ergibt_none():
    assert hw.abfragen(52.5, 13.4, "Berlin") is None
    assert hw.abfragen(52.5, 13.4, None) is None
    assert "Sachsen" in hw.angebundene_laender()


def test_punktabfrage_parameter_laenge_vor_breite():
    p = hw.abfrage_parameter(51.2378, 12.7283, ["NAME"])
    assert p["geometry"] == "12.7283,51.2378" and p["inSR"] == 4326 and p["returnGeometry"] == "false"


def test_gefaehrdet_aber_nicht_festgesetzt():
    log: list = []
    antworten = {1: {"features": []}, 0: {"features": [{"attributes": MULDE}, {"attributes": MULDE}]}}
    lage = hw.abfragen(51.2378, 12.7283, "Sachsen", abruf_mit(antworten, log), JETZT)
    assert len(log) == 2 and all(u.endswith("/query") for u, _ in log)
    assert not lage.gebiet("festgesetzt").betroffen
    g = lage.gebiet("gefaehrdet")
    assert g.treffer == [{"gewaesser": "Vereinigte Mulde", "name": "Vereinigte Mulde", "nummer": "F-5491001"}]
    assert hw.einstufung(lage)[0] == "mittel"
    assert lage.abgerufen == "2026-12-10T12:00:00" and "dl-de/by-2-0" in lage.lizenz


def test_festgesetzt_ist_hoch():
    antworten = {1: {"features": [{"attributes": MULDE}]}, 0: {"features": [{"attributes": MULDE}]}}
    lage = hw.abfragen(51.0, 12.0, "Sachsen", abruf_mit(antworten), JETZT)
    stufe, text = hw.einstufung(lage)
    assert stufe == "hoch" and "§ 78 WHG" in text


def test_kein_gebiet_unauffaellig_mit_einschraenkung():
    lage = hw.abfragen(51.34, 12.37, "Sachsen", abruf_mit({1: {"features": []}, 0: {"features": []}}), JETZT)
    stufe, text = hw.einstufung(lage)
    assert stufe == "unauffällig" and "Starkregen" in text


def test_leere_attribute_werden_none_nicht_text():
    antworten = {
        1: {"features": []},
        0: {"features": [{"attributes": {"GEWAESSER": "", "NAME": None, "NUMMER": " X "}}]},
    }
    lage = hw.abfragen(51.0, 12.0, "Sachsen", abruf_mit(antworten), JETZT)
    assert lage.gebiet("gefaehrdet").treffer == [{"gewaesser": None, "name": None, "nummer": "X"}]


@pytest.mark.parametrize("antwort", [{"error": {"code": 400, "message": "x"}}, {"etwas": "anderes"}])
def test_dienstfehler_wird_gemeldet_nicht_als_kein_risiko(antwort):
    with pytest.raises(hw.HochwasserFehler):
        hw.abfragen(51.0, 12.0, "Sachsen", abruf_mit({1: antwort, 0: antwort}), JETZT)


def test_netzfehler_wird_gemeldet():
    def _weg(*a, **k):
        raise requests.ConnectionError("weg")

    with pytest.raises(hw.HochwasserFehler, match="nicht erreichbar"):
        hw.abfragen(51.0, 12.0, "Sachsen", _weg, JETZT)


def test_hin_und_zurueck():
    antworten = {1: {"features": []}, 0: {"features": [{"attributes": MULDE}]}}
    lage = hw.abfragen(51.0, 12.0, "Sachsen", abruf_mit(antworten), JETZT)
    zurueck = hw.Hochwasserlage.from_dict(lage.to_dict())
    assert zurueck == lage


def _abgleich_sachsen() -> marktdaten.Abgleich:
    return marktdaten.Abgleich(
        abgerufen=JETZT.isoformat(), gemeinde={"lat": 51.2378, "lon": 12.7283, "bundesland": "Sachsen"}
    )


def test_live_abgleich_holt_hochwasser(monkeypatch):
    antworten = {1: {"features": []}, 0: {"features": [{"attributes": MULDE}]}}
    monkeypatch.setattr(hw, "_abruf_http", abruf_mit(antworten))
    a = _abgleich_sachsen()
    assert marktdaten._hochwasser_holen(a) is True
    assert a.hochwasser["gebiete"][1]["treffer"][0]["gewaesser"] == "Vereinigte Mulde"
    assert any("Überschwemmungsgebiete Sachsen" in q for q in a.quellen)
    neu = marktdaten.Abgleich.from_json(a.to_json())
    assert neu.hochwasser == a.hochwasser


def test_live_abgleich_fehler_bleibt_none_mit_hinweis(monkeypatch):
    def _weg(*a, **k):
        raise requests.Timeout("langsam")

    monkeypatch.setattr(hw, "_abruf_http", _weg)
    a = _abgleich_sachsen()
    assert marktdaten._hochwasser_holen(a) is False
    assert a.hochwasser is None
    assert any(f.startswith("Hochwasser") and "keine Gefahr" in f for f in a.fehler)


def test_live_abgleich_ohne_koordinaten_oder_land_fragt_nicht():
    a = marktdaten.Abgleich(abgerufen=JETZT.isoformat(), gemeinde={"bundesland": "Sachsen"})
    assert marktdaten._hochwasser_holen(a) is False
    a = marktdaten.Abgleich(abgerufen=JETZT.isoformat(), gemeinde={"lat": 52.5, "lon": 13.4, "bundesland": "Berlin"})
    assert marktdaten._hochwasser_holen(a) is False and a.hochwasser is None


def test_alter_cache_ohne_hochwasser_wird_ergaenzt(monkeypatch):
    """Gespeicherte Abgleiche von vor der Anbindung: nur die Überschwemmungsgebiete werden nachgeholt."""
    g = {"name": "Grimma", "bundesland": "Sachsen", "lat": 51.2378, "lon": 12.7283, "ags": None, "wikidata": None}
    alt = marktdaten.Abgleich(abgerufen=datetime.now().isoformat(timespec="seconds"), gemeinde=g, bodenrichtwert=[])
    roh = alt.to_json().replace(', "hochwasser": null', "")
    assert "hochwasser" not in roh
    key = marktdaten.cache_key(None, None, "Grimma", None, None)
    daten = {key: roh}

    class Speicher:
        def marktdaten_get(self, k: str) -> str | None:
            return daten.get(k)

        def marktdaten_put(self, k: str, v: str) -> None:
            daten[k] = v

    monkeypatch.setattr(hw, "_abruf_http", abruf_mit({1: {"features": []}, 0: {"features": [{"attributes": MULDE}]}}))
    a = marktdaten.live_abgleich(None, None, "Grimma", storage=Speicher())
    assert hw.einstufung(hw.Hochwasserlage.from_dict(a.hochwasser))[0] == "mittel"
    assert marktdaten.Abgleich.from_json(daten[key]).hochwasser == a.hochwasser
