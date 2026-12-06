"""Unterlagen vollständig auswerten: Texterkennung für Scans, gesperrte Ziffern, WEG-Kennzahlen → Stärken & Risiken.

Alle Texte sind erfunden (keine echten Personen, Adressen oder Beschlüsse)."""

from __future__ import annotations

import io
import shutil
import subprocess

import pytest
from PIL import Image, ImageDraw

from realestate import dokumente, ocr, risiken, wegunterlagen
from realestate.models import Assumptions, Property, Unit, UnitType
from realestate.pipeline import run

PROTOKOLL = """Protokoll der ordentlichen Eigentümerversammlung
Mit Stand 17.09.2024 kann über folgende Anlagen der Erhaltungsrücklage berichtet werden:
Gesamtrücklage 900.000,00 € per 17.09.2024
Die Maßnahmen haben ein Gesamtvolumen von ca. 3.000.000,00 € (Fassade, Strangsanierung).
Der Versammlungsleiter stellt den Beschlussantrag 11 zur Erhöhung der aktuellen monatlichen
Zuführung zur Erhaltungsrücklage von derzeit 0,075 €/Miteigentumsanteil auf 0,15 €/MEA.
Beschluss 11: mehrheitliche Annahme 24.134/44.035stel Zustimmung
"""
PROTOKOLL_SPAETER = "Höhe der Erhaltungsrücklage per 10.11.2025: 1.000.000,00 €\nGesamtkosten 400.000,00 €"
WIRTSCHAFTSPLAN = (
    "Wirtschaftsplan 2025\n3. Vorschuss zur Erhaltungsrücklage 1  2  0  .  0  0  0  ,  0  0 9  4  5  ,  0  0"
)


def test_gesperrte_ziffern_werden_zusammengefuehrt():
    t = dokumente.gesperrte_ziffern_zusammenfuehren(WIRTSCHAFTSPLAN)
    assert "120.000,00 945,00" in t
    assert dokumente.gesperrte_ziffern_zusammenfuehren("Spalten 1 2 3 4, Jahre 2025  2026") == (
        "Spalten 1 2 3 4, Jahre 2025  2026"
    )


def test_weg_kennzahlen_aus_protokoll_und_plan():
    k = wegunterlagen.auslesen(PROTOKOLL)
    assert k["weg_ruecklage_stand"] == 900000.0 and k["weg_ruecklage_datum"] == "2024-09-17"
    assert k["weg_massnahmen_volumen"] == 3000000.0 and k["weg_zufuehrung_erhoeht"] is True
    assert "weg_mea_gesamt" not in k  # „24.134/44.035stel“ ist eine Abstimmung, keine MEA-Summe
    assert wegunterlagen.auslesen("Beschlussfähig mit 44.035/100.000stel MEA")["weg_mea_gesamt"] == 100000.0
    wp = wegunterlagen.auslesen(dokumente.gesperrte_ziffern_zusammenfuehren(WIRTSCHAFTSPLAN))
    assert wp == {"weg_zufuehrung_jahr": 120000.0}
    assert wegunterlagen.auslesen("Protokoll ohne Zahlen") == {}  # nichts erfinden


def test_zusammenfuehren_juengster_stand_groesstes_volumen():
    kz = {}
    for text in (PROTOKOLL_SPAETER, PROTOKOLL):  # Reihenfolge egal
        kz = wegunterlagen.zusammenfuehren(kz, wegunterlagen.auslesen(text))
    assert kz["weg_ruecklage_stand"] == 1000000.0 and kz["weg_ruecklage_datum"] == "2025-11-10"
    assert kz["weg_massnahmen_volumen"] == 3000000.0 and kz["weg_zufuehrung_erhoeht"]


def test_objektanteil_mea_vor_kopfanteil():
    units = [Unit(bezeichnung="WE 1", mea=1000), Unit(bezeichnung="TG", typ=UnitType.STELLPLATZ)]
    assert wegunterlagen.objektanteil(units, {"weg_mea_gesamt": 100000.0})[0] == 0.01
    anteil, wie = wegunterlagen.objektanteil([Unit(bezeichnung="WE 1")], {"einheiten_weg": 100.0})
    assert anteil == 0.01 and "Kopfanteil" in wie
    assert wegunterlagen.objektanteil([Unit(bezeichnung="WE 1")], {}) == (None, "")


def _weg_punkte(prop: Property, kz: dict | None) -> list[risiken.Punkt]:
    A = run(prop, Assumptions())
    return [p for p in risiken.bewerten(prop, A.fin, A.tax, dok_kennzahlen=kz) if p.kategorie == "Rücklagen & WEG"]


def test_stärken_und_risiken_aus_weg_unterlagen():
    prop = Property(kaufpreis=100000, wohnflaeche=80, units=[Unit(bezeichnung="WE 1", wohnflaeche=80, ist_miete=500)])
    kz = {
        "einheiten_weg": 100.0,
        "weg_ruecklage_stand": 1000000.0,
        "weg_ruecklage_datum": "2025-11-10",
        "weg_massnahmen_volumen": 3000000.0,
        "weg_zufuehrung_jahr": 120000.0,
        "weg_zufuehrung_erhoeht": True,
    }
    pts = {p.text: p.bewertung for p in _weg_punkte(prop, kz)}
    ruecklage = next(t for t in pts if t.startswith("Erhaltungsrücklage der WEG 1.000.000 € (Stand 10.11.2025)"))
    assert pts[ruecklage] == risiken.GUT and "125 €/m²" in ruecklage  # 10.000 € / 80 m²
    zuf = next(t for t in pts if t.startswith("Zuführung zur Rücklage laut Wirtschaftsplan 120.000 €/Jahr"))
    assert "15,00 €/m² und Jahr" in zuf and pts[zuf] == risiken.GUT
    luecke = next(t for t in pts if "Lücke ca. 2.000.000 €" in t)
    assert pts[luecke] == risiken.SCHLECHT and "anteilig ca. 20.000 €" in luecke
    assert any("Erhöhung der Zuführung" in t for t in pts)
    assert not any(b == risiken.UNBEKANNT and "Rücklage" in t for t, b in pts.items())


def test_ohne_unterlagen_bleibt_unbekannt():
    prop = Property(kaufpreis=100000, wohnflaeche=80, units=[Unit(bezeichnung="WE 1", wohnflaeche=80, ist_miete=500)])
    pts = _weg_punkte(prop, None)
    assert any(p.bewertung == risiken.UNBEKANNT and "anteiligen Erhaltungsrücklage" in p.text for p in pts)


def test_ruecklage_deckt_massnahmen_ist_staerke():
    prop = Property(wohnflaeche=80, units=[Unit(bezeichnung="WE 1", wohnflaeche=80)])
    pts = _weg_punkte(prop, {"weg_ruecklage_stand": 500000.0, "weg_massnahmen_volumen": 200000.0})
    assert any(p.bewertung == risiken.GUT and "deckt die genannten Maßnahmen" in p.text for p in pts)


def _scan_pdf() -> bytes:
    """Ein „gescanntes“ PDF: nur ein Bild, kein Text."""
    bild = Image.new("RGB", (1200, 400), "white")
    ImageDraw.Draw(bild).text((40, 150), "Gesamtruecklage 500.000,00 EUR", fill="black")
    puffer = io.BytesIO()
    bild.save(puffer, format="PDF")
    return puffer.getvalue()


def test_ohne_tesseract_bleibt_hinweis(monkeypatch):
    monkeypatch.setattr(ocr, "tesseract_pfad", lambda: None)
    ocr._cache.clear()  # noqa: SLF001
    daten = _scan_pdf()
    assert dokumente.text_aus_datei("Protokoll EV.pdf", daten).strip() == ""
    a = dokumente.auswerten("Protokoll EV.pdf", daten)
    assert any("Tesseract" in h for h in a.hinweise)
    assert ocr.status()[0] is False


def test_ocr_wird_genutzt_und_gecacht(monkeypatch, tmp_path):
    aufrufe = []
    fake = tmp_path / "tesseract"
    fake.write_text("")

    def lauf(args, **kw):  # noqa: ANN001, ANN003, ANN202
        aufrufe.append(args)
        if "--list-langs" in args:
            return subprocess.CompletedProcess(args, 0, "List of available languages:\ndeu\neng\n", "")
        return subprocess.CompletedProcess(args, 0, PROTOKOLL, "")

    monkeypatch.setattr(ocr, "tesseract_pfad", lambda: fake)
    monkeypatch.setattr(ocr.subprocess, "run", lauf)
    ocr._cache.clear()  # noqa: SLF001
    daten = _scan_pdf()
    text = dokumente.text_aus_datei("Protokoll EV 2024.pdf", daten)
    assert text.startswith(ocr.MARKER) and "Gesamtrücklage 900.000,00" in text
    seiten_aufrufe = len([a for a in aufrufe if "--list-langs" not in a])
    a = dokumente.auswerten("Protokoll EV 2024.pdf", daten)  # zweites Mal: aus dem Cache
    assert len([a for a in aufrufe if "--list-langs" not in a]) == seiten_aufrufe == 1
    assert a.typ == "WEG-Protokoll" and a.kennzahlen["weg_ruecklage_stand"] == 900000.0
    assert any("Texterkennung" in h for h in a.hinweise)


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract nicht installiert")
def test_echte_texterkennung_wenn_installiert():
    ocr._cache.clear()  # noqa: SLF001
    if not ocr.status()[0]:
        pytest.skip("Sprachpaket deu fehlt")
    bild = Image.new("RGB", (1600, 300), "white")
    ImageDraw.Draw(bild).text((40, 120), "Gesamtruecklage 500.000,00 EUR", fill="black", font_size=48)
    puffer = io.BytesIO()
    bild.save(puffer, format="PDF")
    text = ocr.pdf_erkennen(puffer.getvalue()) or ""
    assert "500.000,00" in text
