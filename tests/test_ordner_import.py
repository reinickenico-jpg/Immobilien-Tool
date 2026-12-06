"""Objektordner einlesen: Exposé-Datenblatt erkennen, Bilder/Excel ablegen, Objekt vollständig löschen.

Testtexte sind erfunden und an echte Makler-Datenblätter angelehnt (keine echten Kontaktdaten)."""

from __future__ import annotations

import io
from pathlib import Path

import openpyxl
from streamlit.testing.v1 import AppTest
from streamlit.util import calc_hash

from realestate import dokumente
from realestate.models import Property
from realestate.storage import Storage
from test_extract_datenblatt import DATENBLATT


def test_datenblatt_ist_expose_nicht_energieausweis():
    assert dokumente.dokumenttyp(DATENBLATT, "Datenblatt WE 12.pdf") == "Exposé"


def test_bild_wird_abgelegt_ohne_fehler():
    assert dokumente.text_aus_datei("Grundriss.webp", b"RIFF....WEBP") == ""
    a = dokumente.auswerten("Grundriss.webp", b"RIFF....WEBP")
    assert a.typ == dokumente.BILD and not a.funde and "claude.ai" in a.hinweise[0]


def test_eigene_kalkulation_xlsx_ohne_risiko_funde():
    wb = openpyxl.Workbook()
    ws = wb.active
    for zeile in (
        ["Kaufpreis + Stellplatz", 91750],
        ["Grunderwerbsteuer", 0.06],
        ["Kaufnebenkosten", 11707],
        ["Zins", 0.045, "Tilgung", 0.015],
        ["Leerstand Wohnung", 0.03],
        ["Kaltmiete Wohnung", 560],
        ["AfA", 0.02],
    ):
        ws.append(zeile)
    puffer = io.BytesIO()
    wb.save(puffer)
    text = dokumente.text_aus_datei("Kalkulation.xlsx", puffer.getvalue())
    assert "Kaufnebenkosten\t11707" in text
    a = dokumente.auswerten("Kalkulation.xlsx", puffer.getvalue())
    assert a.typ == "Kalkulation" and not a.funde  # „Leerstand 3 %“ ist eine Annahme, kein Risiko-Fund


def test_objekt_loeschen_entfernt_alles_was_dazugehoert(tmp_path):
    db = Storage(tmp_path / "immo.sqlite")
    pids = [db.save_property(Property(name=f"Objekt {i}")) for i in range(1, 18)]
    pid, nachbar = pids[6], pids[16]  # ID 7 und ID 17: „lage:17“ darf beim Löschen von 7 nicht verschwinden
    for p in (pid, nachbar):
        db.kv_set(f"lage:{p}", {"punkte": {}})
        db.kv_set(f"dokfunde:{p}", [{"kategorie": "Sonderumlage"}])
        db.add_document(p, "wp.pdf", str(tmp_path / f"{p}.pdf"), "Wirtschaftsplan", None)
    pfade = db.delete_property(pid)
    assert pfade == [str(tmp_path / f"{pid}.pdf")]
    assert db.load_property(pid) is None
    assert db.kv_get(f"lage:{pid}") is None and db.kv_get(f"dokfunde:{pid}") is None
    assert db.kv_get(f"lage:{nachbar}") is not None and db.load_property(nachbar) is not None
    assert db._conn.execute("SELECT COUNT(*) FROM dokumente WHERE property_id=?", (pid,)).fetchone()[0] == 0  # noqa: SLF001


def test_loeschen_in_der_app_nur_mit_bestaetigung(tmp_path, monkeypatch):
    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    db = Storage(tmp_path / "immo.sqlite")
    weg = db.save_property(Property(name="Uninteressant"))
    bleibt = db.save_property(Property(name="Behalten"))
    db.close()
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=60).run()
    at._page_hash = calc_hash("erfassen")  # noqa: SLF001 – Seitenwechsel wie in test_app.py
    at.run()
    wahl = next(m for m in at.multiselect if m.label == "Objekte zum Löschen")
    wahl.set_value([o for o in wahl.options if "Uninteressant" in o]).run()
    knopf = next(b for b in at.button if b.label == "Ausgewählte Objekte löschen")
    assert knopf.disabled  # ohne Häkchen kein Löschen
    next(c for c in at.checkbox if c.label.startswith("Ja, endgültig löschen")).check().run()
    next(b for b in at.button if b.label == "Ausgewählte Objekte löschen").click().run()
    assert not at.exception
    db = Storage(tmp_path / "immo.sqlite")
    assert db.load_property(weg) is None and db.load_property(bleibt) is not None


def test_gleiche_datei_erneut_hochgeladen_nur_ein_eintrag(tmp_path):
    db = Storage(tmp_path / "immo.sqlite")
    pid = db.save_property(Property(name="Objekt"))
    db.add_document(pid, "WP 2025.pdf", "a", "Wirtschaftsplan", None)
    db.add_document(pid, "WP 2025.pdf", "a", "Wirtschaftsplan", None)
    db.add_document(pid, "Protokoll.pdf", "b", "WEG-Protokoll", None)
    assert sorted(d["dateiname"] for d in db.documents(pid)) == ["Protokoll.pdf", "WP 2025.pdf"]
