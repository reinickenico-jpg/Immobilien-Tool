"""Bauzinsen der Bundesbank: CSV lesen, Zwischenspeicher, passende Zinsbindung, Einordnung – ohne Netz."""

from datetime import datetime

import pytest

from realestate import bauzinsen as bz

KOPF = "DATAFLOW;BBK_STD_FREQ;TIME_PERIOD;OBS_VALUE;BBK_ID;BBK_TITLE\n"


def _zeilen(code: str, werte: list[tuple[str, str]]) -> str:
    key = f"BBIM1.M.DE.B.A2C.{code}.R.A.2250.EUR.N"
    return "".join(f"BBK:BBIM1(1.0);M;{m};{w};{key};Titel {code}\n" for m, w in werte)


def csv_antwort(*, mit_fehlwert: bool = False) -> str:
    monate = [f"2025-{m:02d}" for m in range(10, 13)] + [f"2026-{m:02d}" for m in range(1, 11)]  # 13 Monate
    text = "﻿" + KOPF
    for code, start in (("A", 3.71), ("F", 4.16), ("I", 3.60), ("O", 3.58), ("P", 3.71)):
        werte = [(m, f"{start + i * 0.05:.2f}") for i, m in enumerate(monate)]
        if mit_fehlwert and code == "O":
            werte[-1] = (werte[-1][0], ".")
        text += _zeilen(code, werte)
    return text


def abruf_mit(text: str, protokoll: list | None = None):
    def _abruf(url, params, timeout):
        if protokoll is not None:
            protokoll.append((url, params))
        return text

    return _abruf


JETZT = datetime(2026, 12, 10, 12, 0)


def test_csv_lesen_als_anteil_aufsteigend_ohne_fehlwerte():
    d = bz.csv_lesen(csv_antwort(mit_fehlwert=True))
    p = d["BBIM1.M.DE.B.A2C.P.R.A.2250.EUR.N"]
    assert p[0] == ("2025-10", 0.0371) and p[-1][0] == "2026-10"
    assert len(d["BBIM1.M.DE.B.A2C.O.R.A.2250.EUR.N"]) == 12  # „.“ fehlt, nicht 0


def test_abrufen_eine_anfrage_alle_reihen():
    log: list = []
    d = bz.abrufen(abruf_mit(csv_antwort(), log), JETZT)
    assert len(log) == 1
    url, params = log[0]
    assert "M.DE.B.A2C.A+F+I+O+P.R.A.2250.EUR.N" in url and params == {"lastNObservations": 13}
    p = next(r for r in d.reihen if r.bezeichnung == "über 10 Jahre")
    assert p.monat == "2026-10"
    assert p.aktuell == pytest.approx(0.0431)  # 3,71 + 12 × 0,05
    assert p.vor(12) == pytest.approx(0.0371)
    assert p.vor(13) is None
    assert d.abgerufen == "2026-12-10T12:00:00" and "Bundesbank" in d.quelle


def test_abrufen_ohne_werte_ist_fehler():
    with pytest.raises(bz.BauzinsFehler):
        bz.abrufen(abruf_mit(KOPF), JETZT)


def test_netzfehler_wird_verstaendlich():
    with pytest.raises(bz.BauzinsFehler, match="nicht erreichbar"):
        bz.abrufen(jetzt=JETZT)  # conftest: kein Netz


@pytest.mark.parametrize(
    ("jahre", "bezeichnung"),
    [(1, "variabel oder bis 1 Jahr"), (3, "über 1 bis 5 Jahre"), (5, "über 1 bis 5 Jahre"), (10, "über 5 bis 10 Jahre"),
     (15, "über 10 Jahre"), (30, "über 10 Jahre")],
)  # fmt: skip
def test_passende_reihe(jahre, bezeichnung):
    d = bz.abrufen(abruf_mit(csv_antwort()), JETZT)
    assert bz.passende_reihe(d, jahre).bezeichnung == bezeichnung


def test_passende_reihe_ohne_werte_oder_bindung_unbekannt():
    d = bz.abrufen(abruf_mit(csv_antwort()), JETZT)
    assert bz.passende_reihe(d, None) is None and bz.passende_reihe(d, 0) is None
    next(r for r in d.reihen if r.bezeichnung == "über 5 bis 10 Jahre").werte.clear()
    assert bz.passende_reihe(d, 10) is None  # keine Ersatzreihe


def test_laden_nutzt_zwischenspeicher_und_erneuert():
    speicher: dict[str, str] = {}
    log: list = []
    abruf = abruf_mit(csv_antwort(), log)
    d1, f1 = bz.laden(speicher.get, speicher.__setitem__, abruf, JETZT)
    d2, f2 = bz.laden(speicher.get, speicher.__setitem__, abruf, datetime(2026, 12, 15))
    assert f1 is None and f2 is None and len(log) == 1  # 5 Tage alt: aus dem Speicher
    assert d2.reihen[0].werte == d1.reihen[0].werte
    bz.laden(speicher.get, speicher.__setitem__, abruf, datetime(2026, 12, 20))  # älter als cache_tage
    bz.laden(speicher.get, speicher.__setitem__, abruf, datetime(2026, 12, 20), erzwingen=True)
    assert len(log) == 3


def test_laden_bei_fehler_alter_stand_mit_hinweis_sonst_nichts():
    speicher: dict[str, str] = {}
    leer, fehler = bz.laden(speicher.get, speicher.__setitem__, jetzt=JETZT)
    assert leer is None and "nicht erreichbar" in fehler
    bz.laden(speicher.get, speicher.__setitem__, abruf_mit(csv_antwort()), JETZT)
    alt, fehler = bz.laden(speicher.get, speicher.__setitem__, jetzt=datetime(2027, 1, 30))
    assert alt is not None and "zuletzt gespeicherte Stand" in fehler


def test_kaputter_speicher_wird_neu_geladen():
    speicher = {bz.cfg()["cache_key"]: "{kaputt"}
    d, f = bz.laden(speicher.get, speicher.__setitem__, abruf_mit(csv_antwort()), JETZT)
    assert d is not None and f is None


def test_einordnung():
    d = bz.abrufen(abruf_mit(csv_antwort()), JETZT)
    r = bz.passende_reihe(d, 10)  # 4,18 %
    grenze = bz.cfg()["abweichung_hinweis"]
    assert "im Bereich" in bz.einordnung(r.aktuell + grenze / 2, r)
    assert "über dem Durchschnitt" in bz.einordnung(r.aktuell + grenze * 2, r)
    assert "unter dem Durchschnitt" in bz.einordnung(r.aktuell - grenze * 2, r)
    assert bz.einordnung(r.aktuell + 0.01, r).startswith("+1,00 Prozentpunkte")
    assert bz.einordnung(None, r) is None and bz.einordnung(0.04, None) is None
