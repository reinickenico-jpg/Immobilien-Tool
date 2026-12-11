"""Hochwasser: Überschwemmungsgebiete am Objektpunkt – Abfrage, Auswertung, Einstufung, Live-Abgleich (ohne Netz)."""

from datetime import datetime

import pytest
import requests

from realestate import hochwasser as hw
from realestate import marktdaten

JETZT = datetime(2026, 12, 10, 12, 0)
MULDE = {"GEWAESSER": "Vereinigte Mulde", "NAME": "Vereinigte Mulde", "NUMMER": "F-5491001"}


LEER = {"features": []}


def abruf_mit(antworten: dict[int, dict], protokoll: list | None = None, bund: dict[str, dict] | None = None):
    """Landesdienst: Antwort je Ebenen-ID (Zahl am Ende der URL vor /query). Bundesweiter BfG-Dienst: Antwort je
    Szenario-Kürzel im Dienstnamen (z. B. "RW_M"), sonst leer."""

    def _abruf(url, params, timeout):
        if protokoll is not None:
            protokoll.append((url, params))
        if "bafg.de" in url:
            return next((a for k, a in (bund or {}).items() if f"_{k}/MapServer" in url), LEER)
        ebene = int(url.rstrip("/").split("/")[-2])
        return antworten[ebene]

    return _abruf


def ohne_bund(monkeypatch):
    c = {**hw.cfg(), "bundesweit": {**hw.cfg()["bundesweit"], "aktiv": False}}
    monkeypatch.setattr(hw, "cfg", lambda: c)


def test_ohne_landesdienst_nur_bundesweite_gefahrenkarten():
    log: list = []
    lage = hw.abfragen(52.5, 13.4, "Berlin", abruf_mit({}, log), JETZT)
    assert [g.art for g in lage.gebiete] == [e["art"] for e in hw.cfg()["bundesweit"]["ebenen"]]
    assert all("bafg.de" in u for u, _ in log) and "BfG" in lage.quelle
    assert hw.einstufung(lage)[0] == "unauffällig"
    assert "Sachsen" in hw.angebundene_laender()


def test_ohne_jeden_dienst_none(monkeypatch):
    ohne_bund(monkeypatch)
    assert hw.abfragen(52.5, 13.4, "Berlin") is None
    assert hw.abfragen(52.5, 13.4, None) is None


@pytest.mark.parametrize(
    ("szenario", "stufe", "im_text"),
    [
        ("RW_H", "hoch", "HQhäufig"),
        ("RW_M", "hoch", "HQ100"),
        ("RW_L", "mittel", "HQextrem"),
        ("CW_M", "hoch", "Küstenhochwassers"),
        ("CW_L", "mittel", "Küstenhochwasser"),
    ],
)
def test_bundesweite_szenarien_eingestuft(szenario, stufe, im_text):
    bfg = {"features": [{"attributes": {"FL_RECUR": "100", "PROTEC": "N", "COL_YEAR": "2025"}}]}
    lage = hw.abfragen(50.94, 6.97, "Nordrhein-Westfalen", abruf_mit({}, bund={szenario: bfg}), JETZT)
    s, text = hw.einstufung(lage)
    assert s == stufe and im_text in text
    [g] = [g for g in lage.gebiete if g.betroffen]
    assert hw.treffer_text(g.treffer[0]) == "Wiederkehrintervall 100 Jahre, Kartenstand 2025"


def test_festsetzung_des_landes_geht_vor_gefahrenkarte():
    """Landesdienst und BfG zusammen: der Text nennt die schwerste Art (festgesetzt vor HQ100)."""
    bfg = {"features": [{"attributes": {"FL_RECUR": "100"}}]}
    lage = hw.abfragen(
        51.0, 12.0, "Sachsen", abruf_mit({1: {"features": [{"attributes": MULDE}]}, 0: LEER}, bund={"RW_M": bfg}), JETZT
    )
    assert "festgesetzten" in hw.einstufung(lage)[1]
    assert "LfULG" in lage.quelle and "BfG" in lage.quelle


@pytest.mark.parametrize(
    ("treffer", "text"),
    [
        ({"jaehrlichkeit": "-9999"}, "ohne weitere Angaben"),
        ({"jaehrlichkeit": "999"}, "ohne weitere Angaben"),
        (
            {"jaehrlichkeit": "200--500", "geschuetzt": "Y"},
            "Wiederkehrintervall 200–500 Jahre, Schutzanlagen berücksichtigt",
        ),
        ({"gewaesser": "Mulde", "nummer": "F-1"}, "Mulde (Gebiet F-1)"),
    ],
)
def test_treffer_text(treffer, text):
    assert hw.treffer_text(treffer) == text


def test_sporadischer_dienstfehler_wird_wiederholt():
    versuche = []

    def _abruf(url, params, timeout):
        versuche.append(url)
        return {"error": {"code": 500}} if len(versuche) == 1 else LEER

    lage = hw.abfragen(52.5, 13.4, "Berlin", _abruf, JETZT)
    assert hw.einstufung(lage)[0] == "unauffällig" and len(versuche) == len(lage.gebiete) + 1


def test_punktabfrage_parameter_laenge_vor_breite():
    p = hw.abfrage_parameter(51.2378, 12.7283, ["NAME"])
    assert p["geometry"] == "12.7283,51.2378" and p["inSR"] == 4326 and p["returnGeometry"] == "false"


def test_gefaehrdet_aber_nicht_festgesetzt():
    log: list = []
    antworten = {1: {"features": []}, 0: {"features": [{"attributes": MULDE}, {"attributes": MULDE}]}}
    lage = hw.abfragen(51.2378, 12.7283, "Sachsen", abruf_mit(antworten, log), JETZT)
    assert len(log) == 2 + len(hw.cfg()["bundesweit"]["ebenen"]) and all(u.endswith("/query") for u, _ in log)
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


def test_live_abgleich_berlin_bundesweit(monkeypatch):
    monkeypatch.setattr(hw, "_abruf_http", abruf_mit({}, bund={"RW_M": {"features": [{"attributes": {}}]}}))
    a = marktdaten.Abgleich(abgerufen=JETZT.isoformat(), gemeinde={"lat": 52.5, "lon": 13.4, "bundesland": "Berlin"})
    assert marktdaten._hochwasser_holen(a) is True
    assert a.quellen == ["Hochwassergefahrenkarten (BfG, bundesweit)"]
    assert hw.stufe_aus_abgleich(a.hochwasser) == "hoch"


def test_alter_sachsen_cache_ohne_bundesebenen_wird_nachgeholt():
    alt = {"gebiete": [{"art": "festgesetzt"}, {"art": "gefaehrdet"}]}
    assert "hq100" in hw.fehlende_ebenen(alt, "Sachsen")
    a = marktdaten.Abgleich(abgerufen=JETZT.isoformat(), gemeinde={"bundesland": "Sachsen"}, hochwasser=alt)
    assert marktdaten._hochwasser_veraltet(a)
    voll = {"gebiete": [{"art": e["art"]} for d in hw.dienste_fuer("Sachsen") for e in d["ebenen"]]}
    a.hochwasser = voll
    assert not marktdaten._hochwasser_veraltet(a)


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


def test_stufe_aus_abgleich_und_risikohinweis():
    assert hw.stufe_aus_abgleich(None) is None
    lage = hw.Hochwasserlage(
        "Sachsen",
        [hw.Gebiet("festgesetzt", "F", []), hw.Gebiet("gefaehrdet", "G", [{"gewaesser": "Mulde"}])],
        "Q",
        "L",
        "2026-12-11",
    )
    assert hw.stufe_aus_abgleich(lage.to_dict()) == "mittel"
    assert "überschwemmungsgefährdeten" in (hw.risikohinweis("mittel") or "")
    assert hw.risikohinweis("unauffällig") is None
    assert hw.risikohinweis(None) is None


def test_oberflaeche_liest_stufe_aus_cache_ohne_netz(monkeypatch):
    import json

    from seiten import basis

    from realestate.models import Property

    lage = hw.Hochwasserlage("Sachsen", [hw.Gebiet("festgesetzt", "F", [{"gewaesser": "Elbe"}])], "Q", "L", "x")
    cache = {
        marktdaten.cache_key("Markt 1", "01067", "Dresden", None, None): json.dumps({"hochwasser": lage.to_dict()}),
        marktdaten.cache_key("Markt 2", "01067", "Dresden", None, None): "{kaputt",
    }

    class Db:
        def marktdaten_get(self, key: str) -> str | None:
            return cache.get(key)

    monkeypatch.setattr(basis, "db", Db())
    p = Property(name="T", adresse="Markt 1", plz="01067", ort="Dresden")
    assert basis.hochwasser_stufe(p) == "hoch"
    assert basis.hochwasser_stufe(p.model_copy(update={"adresse": "Markt 3"})) is None  # nie abgefragt
    assert basis.hochwasser_stufe(p.model_copy(update={"adresse": "Markt 2"})) is None  # defekter Cache
    assert basis.hochwasser_stufe(Property(name="leer")) is None


@pytest.mark.parametrize(
    ("treffer_fest", "treffer_gef", "bewertung"),
    [([{"gewaesser": "Elbe"}], [], "schlecht"), ([], [{"gewaesser": "Mulde"}], "schlecht"), ([], [], "neutral")],
)
def test_staerken_risiken_zeigen_hochwasser(treffer_fest, treffer_gef, bewertung):
    from realestate import risiken
    from realestate.config import default_assumptions
    from realestate.finance import analyze
    from realestate.models import Property
    from realestate.tax import tax_analysis

    lage = hw.Hochwasserlage(
        "Sachsen",
        [hw.Gebiet("festgesetzt", "F", treffer_fest), hw.Gebiet("gefaehrdet", "G", treffer_gef)],
        "LfULG",
        "dl-de/by-2-0",
        "x",
    )
    p = Property(name="T", kaufpreis=100_000)
    ass = default_assumptions()
    fin = analyze(p, ass)
    punkte = risiken.bewerten(p, fin, tax_analysis(p, fin, ass.tax), {"hochwasser": lage.to_dict()})
    hw_punkte = [x for x in punkte if x.quelle == "LfULG"]
    assert len(hw_punkte) == 1 and hw_punkte[0].bewertung == bewertung
    assert not [x for x in risiken.bewerten(p, fin, tax_analysis(p, fin, ass.tax), {}) if x.quelle == "LfULG"]
