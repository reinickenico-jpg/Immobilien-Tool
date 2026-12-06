"""Rendite-Preisatlas: Karte färbt nach Ampel bzw. Skala, fehlende Werte grau; Ortsmittelpunkte auf Knopfdruck."""

from __future__ import annotations

import json

from streamlit.testing import v1 as st_testing
from tests.test_app import APP, offline_machen, seite_oeffnen

from realestate import atlas, charts

PUNKTE = [
    {"ort": "Musterstadt", "lat": 51.0, "lon": 12.0, "bruttorendite": 0.11, "kaufpreis_qm": 900.0, "miete_qm": 8.0},
    {"ort": "Beispielheim", "lat": 51.1, "lon": 12.1, "bruttorendite": 0.06, "kaufpreis_qm": 2000.0, "miete_qm": 10.0},
    {"ort": "Leerort", "lat": 51.2, "lon": 12.2, "bruttorendite": None, "kaufpreis_qm": None, "miete_qm": None},
]


def test_karte_rendite_in_ampelstufen_mit_text():
    fig = charts.location_map(PUNKTE, color_key="bruttorendite")
    namen = {t.name: t for t in fig.data}
    gut = next(t for n, t in namen.items() if n.startswith("gut: ab 10,0 %"))
    krit = next(t for n, t in namen.items() if n.startswith("kritisch: unter 7,0 %"))
    assert gut.marker.color == charts.STATUS["gut"] and krit.marker.color == charts.STATUS["kritisch"]
    assert "(gut)" in gut.text[0]  # Farbe nie ohne Text, auch im Hover


def test_karte_fehlender_wert_grau_nicht_null():
    """Fix: fehlende Rendite wurde als 0 eingefärbt (= dunkelster Ton der Skala) statt als unbekannt."""
    for key in ("bruttorendite", "kaufpreis_qm"):
        fig = charts.location_map(PUNKTE, color_key=key)
        grau = [t for t in fig.data if t.name.startswith("unbekannt")]
        assert len(grau) == 1 and list(grau[0].lat) == [51.2]
        assert grau[0].marker.color == charts.NEUTRAL
        for t in fig.data:
            if not isinstance(t.marker.color, str):
                assert 0 not in list(t.marker.color) and None not in list(t.marker.color)


def test_karte_betraege_mit_skala():
    fig = charts.location_map(PUNKTE, color_key="kaufpreis_qm")
    skala = next(t for t in fig.data if t.marker.showscale)
    assert list(skala.marker.color) == [900.0, 2000.0]
    assert skala.marker.cmin == 900.0 and skala.marker.cmax == 2000.0


def test_karte_einzelnes_objekt_ohne_werte_ist_lagekarte():
    fig = charts.location_map([{"lat": 51.0, "lon": 12.0, "objekt": "Haus"}], title="Objektlage")
    assert len(fig.data) == 1 and fig.data[0].marker.color == charts.SERIES[0]


def test_ortspunkte_einmal_je_ort_gecacht_fehler_gesammelt():
    cache: dict[str, str] = {}
    aufrufe = []

    def aufloesen(plz, ort):  # noqa: ANN001, ANN202
        aufrufe.append(ort)
        if ort == "Kaputt":
            raise ConnectionError("offline")
        return None if ort == "Nirgendwo" else (50.5, 12.5)

    pts = [
        {"ort": "Musterstadt", "plz": "01234"},
        {"ort": "Musterstadt", "plz": "01234"},
        {"ort": "Nirgendwo"},
        {"ort": "Kaputt"},
        {"ort": "Fest", "lat": 1.0, "lon": 2.0},
        {},
    ]
    gefunden, meldungen = atlas.ortspunkte_nachschlagen(pts, cache.get, cache.__setitem__, aufloesen, "2026-12-06")
    assert gefunden == 1 and aufrufe == ["Musterstadt", "Nirgendwo", "Kaputt"]
    assert pts[0]["lat"] == pts[1]["lat"] == 50.5 and "OpenStreetMap" in pts[0]["koordinaten_hinweis"]
    assert any("Nirgendwo: kein Treffer" in m for m in meldungen)
    assert any("Kaputt: nicht abrufbar" in m for m in meldungen)
    assert pts[4]["lat"] == 1.0  # vorhandene Koordinaten bleiben
    # zweiter Lauf: aus dem Cache, kein erneuter Abruf für Musterstadt
    neu = [{"ort": "Musterstadt", "plz": "01234"}]
    atlas.ortspunkte_nachschlagen(neu, cache.get, cache.__setitem__, aufloesen, "2026-12-07")
    assert aufrufe.count("Musterstadt") == 1 and neu[0]["lon"] == 12.5
    assert json.loads(cache["ortspunkt:01234|musterstadt"])["abgerufen"] == "2026-12-06"


def test_preisatlas_seite_hinweis_farbwahl_und_nachschlagen(tmp_path, monkeypatch):
    import realestate.marktdaten as md

    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    offline_machen(monkeypatch)
    from seiten.basis import db

    # erfundener Recherche-Eintrag ohne Koordinaten und ohne bekannten Ortsmittelpunkt
    db.replace_atlas([{"ort": "Testdorf", "plz": "09999", "kaufpreis_qm": 1000.0, "miete_qm": 8.0, "typ": "Recherche"}])
    at = st_testing.AppTest.from_file(APP, default_timeout=120).run()
    seite_oeffnen(at, "Rendite-Preisatlas")
    assert not at.exception
    assert any("Keine Live-Marktpreise" in i.value for i in at.info)
    # Ohne Netz: Knopf meldet verständlich, Seite läuft weiter
    knopf = [b for b in at.button if b.label.startswith("Ortsmittelpunkte")]
    assert knopf and any("Testdorf" in w.value for w in at.warning)
    knopf[0].click().run()
    assert not at.exception
    assert any("Testdorf: nicht abrufbar" in w.value for w in at.warning)
    monkeypatch.setattr(md, "adresse_aufloesen", lambda a, p, o: md.Gemeinde(o, None, None, None, 50.8, 12.9))
    [b for b in at.button if b.label.startswith("Ortsmittelpunkte")][0].click().run()
    assert not at.exception
    assert not [b for b in at.button if b.label.startswith("Ortsmittelpunkte")]  # jetzt auf der Karte
    assert json.loads(db.marktdaten_get("ortspunkt:09999|testdorf"))["lat"] == 50.8
    for k in ("kaufpreis_qm", "miete_qm"):
        at.segmented_control(key="atlas_farbe").set_value(k).run()
        assert not at.exception


def test_hilfe_nennt_ampelgrenzen_der_karte():
    from pathlib import Path

    hilfe = (Path(__file__).parents[1] / "HILFE.md").read_text(encoding="utf-8")
    hilfe = " ".join(hilfe.split())
    for stufe, _farbe, text in charts.AMPEL_KARTE[:-1]:
        assert f"**{text}** {charts._schwellen_text('bruttorendite', stufe)}" in hilfe  # noqa: SLF001
