"""Oberflächen-Abläufe, die der Seiten-Smoke-Test nicht erreicht: Bestand, Preisüberwachung, Aufgaben,
Suchprofil, Besichtigung und KI-Komitee – mit fiktiven Beispieldaten, ohne Netz (Streamlit AppTest)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from realestate import cockpit, komitee
from realestate.storage import Storage
from test_app import offline_machen, seite_oeffnen

st_testing = pytest.importorskip("streamlit.testing.v1")
APP = str(Path(__file__).resolve().parents[1] / "app.py")


@pytest.fixture
def app_mit_beispielen(tmp_path, monkeypatch):  # noqa: ANN001, ANN201
    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    offline_machen(monkeypatch)
    at = st_testing.AppTest.from_file(APP, default_timeout=120).run()
    next(b for b in at.button if b.label.startswith("Beispieldaten laden")).click().run()
    assert not at.exception
    return at, Storage(tmp_path / "immo.sqlite")


def _objekt_laden(at) -> None:  # noqa: ANN001
    """Ein gespeichertes Beispielobjekt als aktuelles Objekt öffnen (über die Objektakte)."""
    seite_oeffnen(at, "Objektakte")
    next(b for b in at.button if b.label == "Analyse öffnen").click().run()
    assert not at.exception
    assert at.session_state["pid"] is not None


def _knopf(at, label: str):  # noqa: ANN001, ANN202
    return next(b for b in at.button if b.label == label)


def test_portfolio_mit_bestand_und_darlehen(app_mit_beispielen):
    at, db = app_mit_beispielen
    ids = cockpit.beispieldaten_ids(db)[:2]
    for pid in ids:
        db.set_status(pid, "Bestand")
    seite_oeffnen(at, "Portfolio & Bestand")
    assert not at.exception
    assert next(m for m in at.metric if m.label == "Objekte im Bestand").value == "2"
    # Reserve speichern → dauerhaft unter „portfolio“, Reichweite wird angezeigt
    next(n for n in at.number_input if n.label.startswith("Frei verfügbare Reserve")).set_value(20000.0)
    _knopf(at, "Speichern").click().run()
    assert not at.exception
    assert db.kv_get("portfolio")["liquiditaet"] == 20000.0
    assert any(m.label == "Reserve reicht für" for m in at.metric)


def test_preisueberwachung_einlesen_und_gelesen(app_mit_beispielen):
    at, db = app_mit_beispielen
    seite_oeffnen(at, "Prozess & Aufgaben")
    mail = (
        "Neues Angebot für Ihren Suchauftrag:\n"
        "Mehrfamilienhaus in Teststadt, 420.000 €\n"
        "https://www.immobilienscout24.de/expose/123456789\n"
    )
    at.text_area(key="beob_text").input(mail)
    at.button(key="beob_los").click().run()
    assert not at.exception
    assert any("1 Angebote gelesen" in s.value for s in at.success)
    assert db.ereignisse(nur_ungelesen=True)
    at.button(key="beob_gelesen").click().run()
    assert not at.exception
    assert not db.ereignisse(nur_ungelesen=True)
    # Gleiche Mail mit gesenktem Preis → Meldung „Preis gesenkt“ und Preisverlauf mit zwei Punkten
    at.text_area(key="beob_text").input(mail.replace("420.000", "399.000"))
    at.button(key="beob_los").click().run()
    assert not at.exception
    assert any("Preis gesenkt" in s.value for s in at.success)
    assert any("davon 1 mit Preisänderung" in c.value for c in at.caption)


def test_aufgabe_anlegen_und_erledigen(app_mit_beispielen):
    at, db = app_mit_beispielen
    seite_oeffnen(at, "Prozess & Aufgaben")
    next(t for t in at.text_input if t.label == "Neue Aufgabe").input("Grundbuch anfordern")
    _knopf(at, "Anlegen").click().run()
    assert not at.exception
    task = next(t for t in db.tasks(offen=True) if t["titel"] == "Grundbuch anfordern")
    at.checkbox(key=f"task_{task['id']}").check().run()
    assert not at.exception
    assert all(t["titel"] != "Grundbuch anfordern" for t in db.tasks(offen=True))


def test_suchprofil_speichern_und_schnellcheck(app_mit_beispielen):
    at, db = app_mit_beispielen
    seite_oeffnen(at, "Prozess & Aufgaben")
    next(t for t in at.text_input if t.label.startswith("Orte")).input("Magdeburg, Leipzig")
    _knopf(at, "Suchprofil speichern").click().run()
    assert not at.exception
    assert db.kv_get("suchprofil")["orte"] == ["Magdeburg", "Leipzig"]
    # Felder ohne Eingabe bleiben „nicht gesetzt“, nicht 0
    assert db.kv_get("suchprofil")["max_kaufpreis"] is None


def test_besichtigung_speichern_und_uebernehmen(app_mit_beispielen):
    at, db = app_mit_beispielen
    _objekt_laden(at)
    pid = at.session_state["pid"]
    seite_oeffnen(at, "Prozess & Aufgaben")
    sl = at.select_slider[0]
    at.select_slider(key=sl.key).set_value(2)
    bauteil = sl.key.removeprefix("b_")
    at.number_input(key=f"bk_{bauteil}").set_value(5000.0)
    at.checkbox(key=f"bs_{bauteil}").check()
    _knopf(at, "Protokoll speichern").click().run()
    assert not at.exception
    gespeichert = db.kv_get(f"besichtigung:{pid}")["bauteile"][bauteil]
    assert gespeichert["note"] == 2 and gespeichert["kosten_schaetzung"] == 5000.0 and gespeichert["sofort"]
    _knopf(at, "In Analyse übernehmen (Gebäudezustand + Sofort-Kosten als Renovierung)").click().run()
    assert not at.exception
    assert at.session_state["prop"].renovierung_sofort == 5000.0


def test_entscheidung_expertenmodus_und_komitee(app_mit_beispielen):
    at, db = app_mit_beispielen
    _objekt_laden(at)
    pid = at.session_state["pid"]
    seite_oeffnen(at, "Entscheidung")
    at.segmented_control(key="entscheidung_modus").set_value("Expertenmodus").run()
    assert not at.exception
    assert any(m.value == "**Harte Ausschlusskriterien**" for m in at.markdown)
    # Antwort mit allen acht Rollen; ein Beleg passt nicht zu den Zahlen und muss als falsch erscheinen
    rollen = [
        {
            "rolle": key,
            "votum": "kaufen" if i % 2 else "nicht kaufen",
            "begruendung": f"{key} begründet",
            "belege": [{"kennzahl": "Kaufpreis", "wert": "1 €"}],
            "gegenargument": "Gegenargument",
            "offene_fragen": [],
        }
        for i, (key, _, _) in enumerate(komitee.ROLLEN)
    ]
    antwort = "```json\n" + json.dumps({"rollen": rollen, "zusammenfassung": "geteilte Meinung"}) + "\n```"
    at.text_area(key="komitee_antwort").input(antwort)
    at.button(key="komitee_los").click().run()
    assert not at.exception
    assert db.kv_get(f"komitee:{pid}")["zusammenfassung"] == "geteilte Meinung"
    assert any("Zusammenfassung der KI: geteilte Meinung" in c.value for c in at.caption)
    # Beim nächsten Öffnen kommt die gespeicherte Bewertung zurück
    at.text_area(key="komitee_antwort").input("")
    at.run()
    assert any(c.value.startswith("Letzte gespeicherte Bewertung") for c in at.caption)
