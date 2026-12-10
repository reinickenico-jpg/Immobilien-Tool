import json
import sqlite3
import zipfile
from datetime import datetime
from types import SimpleNamespace

import pytest

from realestate import betrieb
from realestate.betrieb import (
    SCHEMA_VERSION,
    migrieren,
    neu_berechnen,
    schema_version_von,
    sicherer_dateiname,
    sicherung_erstellen,
    sicherung_pruefen,
    sicherungen,
    url_pruefen,
    wiederherstellen,
)
from realestate.models import Property
from realestate.storage import Storage


@pytest.fixture
def daten(tmp_path, bockau):
    db = Storage(tmp_path / "immo.sqlite")
    db.save_property(bockau)
    db.kv_set("steuerprofil", {"x": 1})
    dok = tmp_path / "dokumente" / "1"
    dok.mkdir(parents=True)
    (dok / "expose.pdf").write_bytes(b"%PDF-1.4 test")
    return tmp_path, db


def test_sicherung_und_restore_test(daten):
    ordner, db = daten
    z = sicherung_erstellen(db.conn, ordner, jetzt=datetime(2026, 12, 4, 10, 0, 0))
    assert z.name == "sicherung_20261204_100000_manuell.zip"
    with zipfile.ZipFile(z) as f:
        assert {"immo.sqlite", "dokumente/1/expose.pdf", "manifest.json"} <= set(f.namelist())
        m = json.loads(f.read("manifest.json"))
    assert m["zeilen"]["properties"] == 1 and m["schema_version"] == SCHEMA_VERSION
    b = sicherung_pruefen(z)
    assert b.ok, b.fehler
    assert b.zeilen["kv"] == 1


def test_beschaedigte_sicherung_erkannt(daten, tmp_path):
    ordner, db = daten
    z = sicherung_erstellen(db.conn, ordner)
    kaputt = tmp_path / "kaputt.zip"
    with zipfile.ZipFile(z) as src, zipfile.ZipFile(kaputt, "w") as dst:
        for n in src.namelist():
            inhalt = src.read(n)
            dst.writestr(n, b"anders" if n.endswith("expose.pdf") else inhalt)
    b = sicherung_pruefen(kaputt)
    assert not b.ok and any("Prüfsumme" in f for f in b.fehler)
    (tmp_path / "keine.zip").write_bytes(b"kein zip")
    assert not sicherung_pruefen(tmp_path / "keine.zip").ok


def test_zip_mit_pfad_ausbruch_abgelehnt(tmp_path):
    z = tmp_path / "boese.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("manifest.json", "{}")
        f.writestr("../ausserhalb.txt", "x")
    b = sicherung_pruefen(z)
    assert not b.ok and "Unzulässiger Pfad" in b.fehler[0]
    assert not (tmp_path.parent / "ausserhalb.txt").exists()


def test_wiederherstellen_mit_vorheriger_sicherung(daten):
    ordner, db = daten
    z = sicherung_erstellen(db.conn, ordner, anlass="stand-a")
    db.save_property(Property(name="Nach der Sicherung", kaufpreis=1))
    (ordner / "dokumente" / "1" / "neu.txt").write_text("neu", encoding="utf-8")
    assert len(db.list_properties()) == 2
    bericht, vorher = wiederherstellen(z, ordner, db.conn, db.close)
    assert bericht.ok and vorher is not None and "vor-wiederherstellung" in vorher.name
    neu = Storage(ordner / "immo.sqlite")
    assert [p["name"] for p in neu.list_properties()] == ["Bockau"]
    assert not (ordner / "dokumente" / "1" / "neu.txt").exists()
    # der Stand vor der Wiederherstellung ist selbst wiederherstellbar
    assert sicherung_pruefen(vorher).zeilen["properties"] == 2


def test_aufraeumen_behaelt_neueste(daten, monkeypatch):
    ordner, db = daten
    monkeypatch.setattr(betrieb, "einstellungen", lambda: {"sicherungen_behalten": 2})
    for s in range(4):
        sicherung_erstellen(db.conn, ordner, jetzt=datetime(2026, 1, 1, 0, 0, s))
    namen = [p.name for p in sicherungen(ordner / "sicherungen")]
    assert namen == ["sicherung_20260101_000003_manuell.zip", "sicherung_20260101_000002_manuell.zip"]


def test_migration_ergaenzend_und_mit_sicherung(tmp_path, monkeypatch):
    con = sqlite3.connect(str(tmp_path / "alt.sqlite"))
    con.execute("CREATE TABLE properties (id INTEGER PRIMARY KEY, name TEXT)")
    con.execute("INSERT INTO properties (name) VALUES ('Alt')")
    con.execute("PRAGMA user_version = 1")
    con.commit()
    monkeypatch.setitem(betrieb.MIGRATIONEN, 2, ["ALTER TABLE properties ADD COLUMN notiz TEXT"])
    gesichert = []
    assert migrieren(con, lambda: gesichert.append(1), ziel=2) == [2]
    assert gesichert == [1] and schema_version_von(con) == 2
    assert con.execute("SELECT name, notiz FROM properties").fetchone() == ("Alt", None)
    assert migrieren(con, lambda: gesichert.append(1), ziel=2) == []  # idempotent
    monkeypatch.setitem(betrieb.MIGRATIONEN, 3, ["DROP TABLE properties"])
    with pytest.raises(ValueError, match="nicht rein ergänzend"):
        migrieren(con, None, ziel=3)
    con.close()


def test_neuere_datenbank_bleibt_unveraendert(tmp_path):
    con = sqlite3.connect(str(tmp_path / "neu.sqlite"))
    con.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 5}")
    assert migrieren(con) == [] and schema_version_von(con) == SCHEMA_VERSION + 5
    con.close()


def test_neue_datenbank_bekommt_schema_version(tmp_path):
    Storage(tmp_path / "x.sqlite")
    assert schema_version_von(tmp_path / "x.sqlite") == SCHEMA_VERSION


def test_neuberechnung_vergleicht_ohne_zu_ueberschreiben(daten, ass):
    from realestate.models import Assumptions
    from realestate.pipeline import run

    ordner, db = daten
    p = db.load_property(1)
    a = run(p, ass)
    aid = db.save_analysis(1, p, ass, a.to_dict(), "alt")
    gespeichert = db.list_analyses(1)[0]
    alt = json.loads(gespeichert["results_json"])
    alt["zusammenfassung"]["cf_vor_monat"] -= 10  # simuliert älteren Rechenstand
    gespeichert["results_json"] = json.dumps(alt)

    def rechnen(pj, aj):
        return run(Property.model_validate_json(pj), Assumptions.model_validate_json(aj)).summary()

    nb = neu_berechnen(gespeichert, rechnen)
    cf = next(z for z in nb.zeilen if z["key"] == "cf_vor_monat")
    assert cf["differenz"] == pytest.approx(10) and nb.geaendert and nb.analyse_id == aid
    assert len(db.list_analyses(1)) == 1  # nichts überschrieben


@pytest.mark.parametrize(
    ("roh", "erwartet"),
    [
        ("../../etc/passwd", "passwd"),
        ("C:\\Users\\x\\expose.pdf", "expose.pdf"),
        ("..", "dokument"),
        ("", "dokument"),
        ("CON.txt", "dokument_CON.txt"),
        ("a<b>:c?.pdf", "a_b__c_.pdf"),
    ],
)
def test_sicherer_dateiname(roh, erwartet):
    assert sicherer_dateiname(roh) == erwartet


def test_langer_dateiname_behaelt_endung():
    n = sicherer_dateiname("x" * 300 + ".pdf")
    assert len(n) == 120 and n.endswith(".pdf")


def test_url_pruefen_ohne_netz():
    oeffentlich = lambda h: ["93.184.216.34"]  # noqa: E731
    assert url_pruefen("https://www.example.de/expose/1", oeffentlich) is None
    assert "http" in url_pruefen("file:///etc/passwd", oeffentlich)
    assert url_pruefen("http://localhost:8501", oeffentlich)
    assert url_pruefen("http://router.local/", oeffentlich)
    assert url_pruefen("http://nutzer:pw@example.de/", oeffentlich)
    assert url_pruefen("http://intern.firma.de/", lambda h: ["192.168.1.10"])
    assert url_pruefen("http://[::1]/", lambda h: ["::1"])
    assert url_pruefen("http://x.de/", lambda h: ["169.254.169.254"])  # Cloud-Metadaten


def test_fetch_url_blockt_lokales_netz_ohne_abruf(monkeypatch):
    import requests

    from realestate import extract

    monkeypatch.setattr(betrieb, "_aufloesen", lambda h: ["127.0.0.1"])
    monkeypatch.setattr(requests, "get", lambda *a, **k: pytest.fail("darf nicht abrufen"))
    ex = extract.fetch_url("http://irgendwas.example/")
    assert not ex.erfolgreich and "lokalen" in ex.hinweise[0]


def test_fetch_url_begrenzt_groesse(monkeypatch):
    import io

    import requests

    from realestate import extract

    monkeypatch.setattr(betrieb, "_aufloesen", lambda h: ["93.184.216.34"])
    monkeypatch.setattr(betrieb, "einstellungen", lambda: {"max_seite_mb": 0.001})
    roh = SimpleNamespace(read=lambda n, decode_content=True: io.BytesIO(b"x" * 5000).read(n))
    resp = SimpleNamespace(url="http://x.example/", raw=roh, close=lambda: None, status_code=200)
    monkeypatch.setattr(requests, "get", lambda *a, **k: resp)
    ex = extract.fetch_url("http://x.example/")
    assert not ex.erfolgreich and "zu groß" in ex.hinweise[0]


def test_auto_sicherung_faellig(tmp_path):
    from realestate.betrieb import auto_sicherung_faellig

    o = tmp_path / "sicherungen"
    assert auto_sicherung_faellig(o, datetime(2026, 12, 4), 7)
    o.mkdir()
    (o / "sicherung_20261201_120000_automatisch.zip").write_bytes(b"")
    assert not auto_sicherung_faellig(o, datetime(2026, 12, 4), 7)
    assert auto_sicherung_faellig(o, datetime(2026, 12, 9), 7)
    assert not auto_sicherung_faellig(o, datetime(2027, 1, 1), 0)  # 0 = ausgeschaltet
