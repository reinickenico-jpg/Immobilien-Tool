"""Seite „Objekt erfassen“: ein gemeinsamer Weg für Links und Dateien (Roadmap #23)."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest
from streamlit.util import calc_hash

from realestate.extract import links_aus_text

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def test_links_aus_text():
    text = "https://a.de/expose/1\n\n  https://b.de/2 https://a.de/expose/1\nkein link\nftp://x.de, <https://c.de/3>"
    assert links_aus_text(text) == ["https://a.de/expose/1", "https://b.de/2", "https://c.de/3"]
    assert links_aus_text(None) == []
    assert links_aus_text("   ") == []


def _erfassen(tmp_path, monkeypatch) -> AppTest:  # noqa: ANN001
    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    at = AppTest.from_file(APP, default_timeout=60).run()
    at._page_hash = calc_hash("erfassen")  # noqa: SLF001 – Seitenwechsel wie in test_app.py
    return at.run()


def test_vier_wege_statt_sieben(tmp_path, monkeypatch):
    at = _erfassen(tmp_path, monkeypatch)
    assert [t.label for t in at.tabs][:4] == [
        ":material/link: Link & Dateien",
        ":material/content_paste: Text einfügen",
        ":material/smart_toy: KI über claude.ai (kostenlos)",
        ":material/folder_open: Laden & Neu",
    ]


def test_einlesen_ohne_eingabe_meldet_hinweis(tmp_path, monkeypatch):
    at = _erfassen(tmp_path, monkeypatch)
    next(b for b in at.button if b.label == "Einlesen").click().run()
    assert not at.exception
    assert any("Link einfügen oder Dateien" in i.value for i in at.info)


def test_ein_link_mit_fortschritt_und_objekt(tmp_path, monkeypatch):
    from realestate import betrieb, extract
    from realestate.models import Property

    url = "https://www.immobilienscout24.de/expose/987654321"

    def abruf(u: str, *a, **k) -> extract.Extracted:  # noqa: ANN002, ANN003
        prop = Property(name="Testpaket", kaufpreis=150000, url=u, listing_id=extract.listing_id_from_url(u))
        return extract.Extracted(prop, [], [], True, 0)

    monkeypatch.setattr(extract, "fetch_url", abruf)
    monkeypatch.setattr(betrieb, "url_pruefen", lambda u, *a, **k: None)  # kein DNS im Test
    at = _erfassen(tmp_path, monkeypatch)
    next(x for x in at.text_area if x.label == "Inserats-Links (einer pro Zeile)").set_value(url)
    next(b for b in at.button if b.label == "Einlesen").click().run()
    assert not at.exception
    assert at.session_state["prop"].kaufpreis == 150000
    assert at.session_state["prop"].url == url
    assert at.session_state["pid"]  # automatisch gespeichert


def test_wege_in_hilfe_beschrieben():
    hilfe = (Path(__file__).resolve().parents[1] / "HILFE.md").read_text(encoding="utf-8")
    for weg in ("Link & Dateien", "Text einfügen", "KI über claude.ai", "Laden & Neu"):
        assert f"| {weg} |" in hilfe, weg


def _knopf(at: AppTest, label: str):  # noqa: ANN201
    return next(b for b in at.button if b.label == label)


def _offline(monkeypatch) -> None:  # noqa: ANN001
    import realestate.marktdaten as md

    def offline(*a, **k):  # noqa: ANN002, ANN003, ANN202
        raise md.DatenquelleFehler("offline (Test)")

    monkeypatch.setattr(md, "_nominatim", offline)
    monkeypatch.setattr(md, "_get", offline)


def test_einheiten_tabelle_hin_und_zurueck():
    """Die Einheitentabelle der Maske verliert beim Speichern nichts; leere Zellen bleiben leer, nicht 0."""
    from datetime import date

    import pandas as pd
    from seiten.erfassen import df_to_units, units_to_df

    from realestate.models import LeaseType, RentType, Unit

    units = [
        Unit(bezeichnung="WE 1", ist_miete=410.5, mietart=RentType.KALT, mietbeginn=date(2019, 3, 1), vermietet=True),
        Unit(bezeichnung="WE 2", vertragsart=LeaseType.STAFFEL, vermietet=False),
    ]
    zurueck = df_to_units(units_to_df(units))
    assert [u.bezeichnung for u in zurueck] == ["WE 1", "WE 2"]
    assert zurueck[0].ist_miete == 410.5 and zurueck[0].mietbeginn == date(2019, 3, 1)
    assert zurueck[0].vermietet is True and zurueck[1].vermietet is False
    assert zurueck[1].ist_miete is None and zurueck[1].vertragsart == LeaseType.STAFFEL

    df = units_to_df(units)
    df.loc[1, "bezeichnung"] = None  # neue Zeile ohne Namen
    df.loc[0, "mietbeginn"] = pd.Timestamp("2020-01-15")
    zurueck = df_to_units(df)
    assert zurueck[1].bezeichnung == "Einheit 2"
    assert zurueck[0].mietbeginn == date(2020, 1, 15)

    df.loc[0, "etage"], df.loc[0, "aussenflaeche"] = 3.0, "Balkon"  # Editor liefert Gleitkomma
    zurueck = df_to_units(df)
    assert zurueck[0].etage == 3 and isinstance(zurueck[0].etage, int) and zurueck[0].aussenflaeche == "Balkon"
    assert zurueck[1].etage is None and zurueck[1].aussenflaeche is None


def test_leeres_objekt_anlegen_und_formular_uebernehmen(tmp_path, monkeypatch):
    _offline(monkeypatch)
    at = _erfassen(tmp_path, monkeypatch)
    next(n for n in at.number_input if n.label == "Anzahl Wohnungen").set_value(3).run()
    _knopf(at, "Leeres Objekt anlegen").click().run()
    assert len(at.session_state["prop"].units) == 3
    assert at.session_state["pid"] is None

    # Schritt 1 „Objekt“ (erster Schritt mit wichtiger Lücke: Bundesland fehlt)
    assert at.session_state["erf_schritt"] == "Objekt"
    next(t for t in at.text_input if t.label == "Bezeichnung").set_value("Paket Nord")
    next(t for t in at.text_input if t.label == "Ort / Stadtteil").set_value("Zwickau")
    _knopf(at, "Schritt speichern").click().run()
    assert not at.exception
    assert any("Übernommen" in s.value for s in at.success)
    # Adresse ohne Netz nicht auflösbar: Hinweis statt Absturz, Koordinaten bleiben leer
    assert at.session_state["prop"].lat is None
    assert any("Adresse nicht auflösbar" in w.value for w in at.warning)
    # Schritt 2 „Kaufpreis & Nebenkosten“ über „Weiter“
    _knopf(at, "Weiter: Kaufpreis & Nebenkosten").click().run()
    assert at.session_state["erf_schritt"] == "Kaufpreis & Nebenkosten"
    next(n for n in at.number_input if n.label == "Kaufpreis €").set_value(120000.0)
    _knopf(at, "Schritt speichern").click().run()
    assert not at.exception
    p = at.session_state["prop"]
    assert (p.name, p.ort, p.kaufpreis) == ("Paket Nord", "Zwickau", 120000.0)
    assert len(p.units) == 3
    assert set(at.session_state["_erf_gespeichert"]) == {"Objekt", "Kaufpreis & Nebenkosten"}


def test_adresse_aufloesen_ergaenzt_nur_leere_felder(tmp_path, monkeypatch):
    from realestate import marktdaten

    treffer = marktdaten.Gemeinde("Zwickau", None, "Sachsen", None, 50.7, 12.5, plz="08056", anzeige="Zwickau, Sachsen")
    monkeypatch.setattr(marktdaten, "adresse_aufloesen", lambda *a, **k: treffer)
    at = _erfassen(tmp_path, monkeypatch)
    _knopf(at, "Leeres Objekt anlegen").click().run()
    at.session_state["prop"].ort = "Zwickau"
    at.session_state["prop"].bundesland = None
    at.run()
    _knopf(at, "Adresse auflösen (Koordinaten, Bundesland, PLZ)").click().run()
    assert not at.exception
    p = at.session_state["prop"]
    assert (p.lat, p.lon, p.bundesland) == (50.7, 12.5, "Sachsen")
    assert p.plz == "08056"  # leere PLZ wird ergänzt
    assert p.evidence["bundesland"].quelle == "OpenStreetMap Nominatim"
    assert any("Gefunden: Zwickau, Sachsen" in s.value for s in at.success)


def test_adresse_nicht_gefunden_meldet_hinweis(tmp_path, monkeypatch):
    from realestate import marktdaten

    monkeypatch.setattr(marktdaten, "adresse_aufloesen", lambda *a, **k: None)
    at = _erfassen(tmp_path, monkeypatch)
    _knopf(at, "Leeres Objekt anlegen").click().run()
    _knopf(at, "Adresse auflösen (Koordinaten, Bundesland, PLZ)").click().run()
    assert not at.exception
    assert any("Adresse nicht gefunden" in w.value for w in at.warning)
    assert at.session_state["prop"].lat is None


def test_mehrere_links_einzeln_gemeldet(tmp_path, monkeypatch):
    """Mehrere Links: jedes Inserat eigene Zeile; verbotene und unlesbare Links blockieren die anderen nicht."""
    from realestate import betrieb, extract
    from realestate.models import Property

    gut = "https://www.immobilienscout24.de/expose/111"
    leer = "https://www.immobilienscout24.de/expose/222"
    verboten = "http://192.168.0.1/expose"

    def abruf(u: str, *a, **k) -> extract.Extracted:  # noqa: ANN002, ANN003
        prop = Property(name=u[-3:], kaufpreis=99000, url=u, listing_id=extract.listing_id_from_url(u))
        return extract.Extracted(prop, hinweise=["Seite gesperrt"], erfolgreich=u == gut)

    monkeypatch.setattr(extract, "fetch_url", abruf)
    monkeypatch.setattr(betrieb, "url_pruefen", lambda u, *a, **k: "lokales Netz" if "192.168" in u else None)
    at = _erfassen(tmp_path, monkeypatch)
    next(x for x in at.text_area if x.label == "Inserats-Links (einer pro Zeile)").set_value(
        "\n".join([gut, leer, verboten])
    )
    _knopf(at, "Einlesen").click().run()
    assert not at.exception
    tabelle = at.dataframe[0].value
    ergebnis = dict(zip(tabelle["Quelle"], tabelle["Ergebnis"], strict=True))
    assert ergebnis[gut].startswith("neu angelegt")
    assert ergebnis[leer].startswith("nicht lesbar – Seite gesperrt")
    assert ergebnis[verboten] == "nicht erlaubt – lokales Netz"

    _knopf(at, "Einlesen").click().run()  # zweites Mal: dasselbe Inserat nur ergänzen, nicht doppelt anlegen
    tabelle = at.dataframe[0].value
    assert dict(zip(tabelle["Quelle"], tabelle["Ergebnis"], strict=True))[gut].startswith("schon gespeichert (ID")


def test_adresse_mit_falscher_plz_uebernimmt_keine_koordinaten(tmp_path, monkeypatch):
    from realestate import marktdaten

    falsch = marktdaten.Gemeinde(
        "Leipzig", None, "Sachsen", None, 51.3356, 12.4602, plz="04316", anzeige="Markt 1, Paunsdorf, Leipzig"
    )
    monkeypatch.setattr(marktdaten, "adresse_aufloesen", lambda *a, **k: falsch)
    at = _erfassen(tmp_path, monkeypatch)
    _knopf(at, "Leeres Objekt anlegen").click().run()
    at.session_state["prop"].plz = "04109"
    at.session_state["prop"].ort = "Leipzig"
    at.run()
    _knopf(at, "Adresse auflösen (Koordinaten, Bundesland, PLZ)").click().run()
    assert not at.exception
    assert at.session_state["prop"].lat is None
    assert any("PLZ 04316 statt 04109" in w.value for w in at.warning)


def test_gleiche_wohnung_per_text_nicht_doppelt(tmp_path, monkeypatch):
    """Regression: dasselbe Exposé ohne Link zweimal eingelesen legte ein zweites Objekt an."""
    import seiten.erfassen as erf

    from realestate import extract
    from realestate.models import Property, RentType, Unit

    def auslesen(text: str, quelle: str = "") -> extract.Extracted:
        prop = Property(
            name="Musterweg 1",
            adresse="Musterweg 1",
            plz="01001",
            ort="Musterstadt",
            kaufpreis=90_000,
            units=[Unit(wohnflaeche=60, ist_miete=500, mietart=RentType.KALT)],
        )
        return extract.Extracted(prop, erfolgreich=True)

    monkeypatch.setattr(erf, "extract_from_text", auslesen)
    at = _erfassen(tmp_path, monkeypatch)
    feld = next(x for x in at.text_area if x.label == "Exposé-/Inseratstext")
    feld.set_value("Exposé")
    _knopf(at, "Text auswerten").click().run()
    assert not at.exception
    at._page_hash = calc_hash("erfassen")  # noqa: SLF001 – nach dem Import zurück zur Erfassung
    at.run()
    next(x for x in at.text_area if x.label == "Exposé-/Inseratstext").set_value("Exposé erneut")
    _knopf(at, "Text auswerten").click().run()
    assert not at.exception
    assert any("Abgleich mit gespeichertem Objekt" in m.value for m in at.markdown)
    assert len(erf.db.list_properties()) == 1


def test_loeschen_knopf_oben(tmp_path, monkeypatch):
    """Der Löschen-Knopf steht oben beim aktuellen Objekt, nicht versteckt unter „Laden & Neu“."""
    import seiten.erfassen as erf

    at = _erfassen(tmp_path, monkeypatch)
    _knopf(at, "Leeres Objekt anlegen").click().run()
    _knopf(at, "Schritt speichern").click().run()
    assert len(erf.db.list_properties()) == 1
    loeschen = _knopf(at, "Objekt löschen")
    assert loeschen.disabled  # erst nach Bestätigung
    next(c for c in at.checkbox if c.label == "Ja, endgültig löschen").check().run()
    _knopf(at, "Objekt löschen").click().run()
    assert not at.exception
    assert erf.db.list_properties() == []
    assert any("gelöscht" in s.value for s in at.success)
