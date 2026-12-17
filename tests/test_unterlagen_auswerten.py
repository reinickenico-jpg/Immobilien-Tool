"""Unterlagen vollständig auswerten: gesperrte Ziffern, WEG-Kennzahlen, Unterlagen-Paket und claude.ai-Antwort.

Alle Texte sind erfunden (keine echten Personen, Adressen oder Beschlüsse)."""

from __future__ import annotations

import io
import warnings

from pypdf import PdfReader, PdfWriter

from realestate import dokumente, ki, risiken, unterlagenpaket, wegunterlagen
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


def _pdf(seiten: int) -> bytes:
    """Ein PDF ohne Text – wie ein Scan."""
    w = PdfWriter()
    for _ in range(seiten):
        w.add_blank_page(width=595, height=842)
    puffer = io.BytesIO()
    w.write(puffer)
    return puffer.getvalue()


def test_scan_ohne_text_verweist_auf_claude_paket():
    a = dokumente.auswerten("Protokoll EV.pdf", _pdf(2))
    assert a.typ == "WEG-Protokoll" and not a.funde and not a.kennzahlen
    assert any("Unterlagen-Paket" in h for h in a.hinweise)


def test_paket_fasst_pdfs_zusammen_mit_lesezeichen(monkeypatch):
    monkeypatch.setattr(unterlagenpaket, "_grenzen", lambda: (100, 30))
    p = unterlagenpaket.erstellen(
        [("EV 2024.pdf", _pdf(8)), ("WP 2025.pdf", _pdf(3)), ("Grundriss.jpg", b"x"), ("kaputt.pdf", b"kein pdf")],
        "Unterlagen Test",
    )
    assert [n for n, _ in p.teile] == ["Unterlagen Test.pdf"] and p.seiten == 11
    r = PdfReader(io.BytesIO(p.teile[0][1]))
    assert len(r.pages) == 11 and [o.title for o in r.outline] == ["EV 2024.pdf", "WP 2025.pdf"]
    assert p.zusaetzlich == ["Grundriss.jpg"] and "kaputt.pdf" in p.fehler[0]


def test_paket_ohne_veraltete_pypdf_aufrufe(monkeypatch):
    """Regression: ab pypdf 7 sind Positionsargumente in add_outline_item veraltet, ab 8.0 ein Fehler."""
    monkeypatch.setattr(unterlagenpaket, "_grenzen", lambda: (100, 30))
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        p = unterlagenpaket.erstellen([("EV 2024.pdf", _pdf(2))], "U")
    assert [o.title for o in PdfReader(io.BytesIO(p.teile[0][1])).outline] == ["EV 2024.pdf"]


def test_paket_teilt_nach_seitengrenze_ohne_dateien_zu_zerreissen(monkeypatch):
    monkeypatch.setattr(unterlagenpaket, "_grenzen", lambda: (10, 30))
    p = unterlagenpaket.erstellen([("a.pdf", _pdf(6)), ("b.pdf", _pdf(6)), ("lang.pdf", _pdf(15))], "U")
    seiten = [len(PdfReader(io.BytesIO(d)).pages) for _, d in p.teile]
    assert seiten == [6, 6, 10, 5] and p.teile[0][0] == "U Teil 1 von 4.pdf"
    titel = [o.title for o in PdfReader(io.BytesIO(p.teile[3][1])).outline]
    assert titel == ["lang.pdf (Seiten 11–15)"]
    assert unterlagenpaket.erstellen([], "U").teile == []


ANTWORT = """```json
{"dokumenttypen": ["WEG-Protokoll"], "ruecklage_stand_eur": "1.000.000,00", "ruecklage_stand_datum": "10.11.2025",
 "ruecklage_zufuehrung_eur_jahr": 120000, "hausgeld_monat_eur": null, "sonderumlagen": [],
 "geplante_massnahmen": ["Fassade"], "massnahmen_volumen_eur": 3000000, "zufuehrung_erhoehung_beschlossen": "ja",
 "einheiten_weg": 100, "mea_gesamt": null,
 "funde": [{"kategorie": "Sanierung", "schwere": 3, "beschreibung": "Fassade", "zitat": "Fassade", "betrag_eur": null},
           {"kategorie": "Verwaltung", "schwere": 0, "beschreibung": "geordnet", "zitat": "x", "betrag_eur": null}],
 "fazit": "Rücklage reicht nicht."}
```"""


def test_claude_antwort_liefert_kennzahlen_fuer_staerken_und_risiken():
    d = ki.antwort_einlesen(ANTWORT, ki.KiDokumente)
    kz = ki.dokumente_kennzahlen(d)
    assert kz == {
        "weg_ruecklage_stand": 1000000.0,
        "weg_ruecklage_datum": "2025-11-10",
        "weg_zufuehrung_jahr": 120000.0,
        "weg_massnahmen_volumen": 3000000.0,
        "einheiten_weg": 100.0,
        "weg_zufuehrung_erhoeht": True,
    }
    prop = Property(kaufpreis=100000, wohnflaeche=80, units=[Unit(bezeichnung="WE 1", wohnflaeche=80, ist_miete=500)])
    assert any("Lücke ca. 2.000.000 €" in p.text for p in _weg_punkte(prop, kz))


def test_alte_claude_antwort_ohne_neue_felder_bleibt_gueltig():
    alt = (
        '{"dokumenttypen": [], "ruecklage_stand_eur": null, "ruecklage_zufuehrung_eur_jahr": null, '
        '"hausgeld_monat_eur": null, "sonderumlagen": [], "geplante_massnahmen": [], "funde": [], "fazit": ""}'
    )
    assert ki.dokumente_kennzahlen(ki.antwort_einlesen(alt, ki.KiDokumente)) == {}  # nichts erfinden, nie 0


def _ki_tab_skript() -> None:
    import os
    from pathlib import Path

    from seiten.basis import dokument_ablegen, init_state, save_current, set_current, ss
    from seiten.erfassen import ki_kostenlos_tab

    from realestate.models import Property, Unit

    init_state()
    if not ss.get("pid"):
        set_current(Property(name="Testobjekt", wohnflaeche=80, units=[Unit(bezeichnung="WE 1", wohnflaeche=80)]), None)
        pid = save_current()
        dokument_ablegen(pid, "EV 2024.pdf", Path(os.environ["TEST_PDF"]).read_bytes())
    ki_kostenlos_tab()


def test_ki_tab_paket_und_antwort_fliessen_in_risiken(tmp_path, monkeypatch):
    from seiten.basis import db
    from streamlit.testing.v1 import AppTest

    pdf = tmp_path / "scan.pdf"
    pdf.write_bytes(_pdf(3))
    monkeypatch.setenv("IMMO_DATEN", str(tmp_path / "daten"))
    monkeypatch.setenv("TEST_PDF", str(pdf))
    at = AppTest.from_function(_ki_tab_skript, default_timeout=60).run()
    assert not at.exception
    assert at.radio[0].value.startswith("Unterlagen")  # Standard: Unterlagen auswerten
    [b for b in at.button if b.label == "Unterlagen-Paket erstellen"][0].click().run()
    assert not at.exception
    assert any("1 Datei(en) (PDFs, Scans, Fotos) mit 3 Seiten" in s.value for s in at.success)
    at.text_area(key="ki_antwort").set_value(ANTWORT)
    [b for b in at.button if b.label == "Übernehmen"][0].click().run()
    assert not at.exception
    pid = db.list_properties()[0]["id"]
    assert db.kv_get(f"dokkennzahlen:{pid}")["weg_massnahmen_volumen"] == 3000000.0
    funde = db.kv_get(f"dokfunde:{pid}")
    assert {f["schwere"] for f in funde if f["datei"] == "claude.ai"} == {0, 3}
    assert any("2 Funde übernommen (1 positiv, 1 zu prüfen" in s.value for s in at.success)


GB_TEXT = (
    "Amtsgericht Musterstadt\nGrundbuch von Musterstadt Blatt 4711\nWohnungsgrundbuch\nBestandsverzeichnis\n"
    "Abteilung I\nEigentümer: Erika Beispiel\nAbteilung II\nkeine Eintragungen\nAbteilung III\nkeine\n"
)


def _grundbuch_skript() -> None:
    import streamlit as st
    from seiten.basis import dok_kennzahlen, dokument_ablegen, init_state, save_current, set_current, ss
    from tests.test_unterlagen_auswerten import GB_TEXT

    from realestate.models import Property, Unit

    init_state()
    if not ss.get("pid"):
        set_current(Property(name="Testobjekt", units=[Unit(bezeichnung="WE 1", wohnflaeche=80)]), None)
        pid = save_current()
        aw = dokument_ablegen(pid, "Grundbuch.txt", GB_TEXT.encode("utf-8"))
        ss["meldungen"] = aw.hinweise
    st.write(f"erbbaurecht={ss.prop.erbbaurecht}")
    st.write(f"gelesen={dok_kennzahlen(ss.pid).get('gb_gelesen')}")


def test_grundbuch_hochladen_traegt_eigentumsart_ins_objekt(tmp_path, monkeypatch):
    """Regression: Ein hochgeladener Grundbuchauszug wurde nur für Stärken & Risiken gelesen; am Objekt blieb
    „Grundbuch/Erbbaurecht geprüft: nicht geprüft“ stehen. Nur der Weg über claude.ai übernahm das Erbbaurecht."""
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("IMMO_DATEN", str(tmp_path / "daten"))
    at = AppTest.from_function(_grundbuch_skript, default_timeout=60).run()
    assert not at.exception, [e.message for e in at.exception]
    texte = [m.value for m in at.markdown]
    assert "erbbaurecht=False" in texte and "gelesen=True" in texte
    assert any("Volleigentum" in m for m in at.session_state["meldungen"])
