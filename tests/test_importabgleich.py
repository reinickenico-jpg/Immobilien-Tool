"""Erneuter Import eines gespeicherten Inserats überschreibt keine eigenen Korrekturen (Roadmap #23)."""

from realestate import importabgleich as ia
from realestate.models import Property, RentType, SourceEvidence, Unit


def _alt():
    return Property(
        name="Bockau MFH",
        url="https://example.org/expose/1",
        listing_id="example:1",
        kaufpreis=79000,
        baujahr=None,
        ort="Bockau",
        units=[Unit(ist_miete=255, mietart=RentType.KALT), Unit(ist_miete=255, mietart=RentType.KALT)],
    )


def _neu():
    return Property(
        name="Neues Objekt",  # Platzhalter: keine Information
        url="https://example.org/expose/1",
        listing_id="example:1",
        kaufpreis=72000,
        baujahr=1905,
        ort=None,
        units=[Unit(ist_miete=None), Unit(ist_miete=None)],
        evidence={"kaufpreis": SourceEvidence(feld="kaufpreis", wert="72.000 €", auszug="Kaufpreis: 72.000 €")},
    )


def test_widerspruch_ergaenzung_und_luecke():
    ab = ia.vergleichen(_alt(), _neu())
    felder = {u.feld: u for u in ab.widersprueche}
    assert set(felder) == {"kaufpreis", ia.EINHEITEN}
    assert felder["kaufpreis"].alt == "79.000 €" and felder["kaufpreis"].neu == "72.000 €"
    assert "Kaufpreis: 72.000 €" in felder["kaufpreis"].beleg
    assert [u.feld for u in ab.ergaenzt] == ["baujahr"]
    assert "Ort" in ab.nur_gespeichert  # Import fand keinen Ort – gespeicherter bleibt


def test_standard_behaelt_gespeicherte_werte():
    p = ia.zusammenfuehren(_alt(), _neu())
    assert p.kaufpreis == 79000
    assert p.baujahr == 1905  # Lücke ergänzt
    assert p.ort == "Bockau"  # nie durch „unbekannt“ gelöscht
    assert p.name == "Bockau MFH"
    assert [u.ist_miete for u in p.units] == [255, 255]  # belegte Mieten bleiben


def test_wahl_import_uebernimmt_wert_und_beleg():
    p = ia.zusammenfuehren(_alt(), _neu(), {"kaufpreis": ia.NEU, ia.EINHEITEN: ia.NEU})
    assert p.kaufpreis == 72000
    assert p.evidence["kaufpreis"].wert == "72.000 €"
    assert [u.ist_miete for u in p.units] == [None, None]


def test_rundung_ist_kein_widerspruch():
    alt, neu = _alt(), _neu()
    neu.kaufpreis = 79000.4
    neu.units = []
    assert not ia.vergleichen(alt, neu).widersprueche


def test_gleiche_texte_trotz_schreibweise():
    alt, neu = Property(ort="Bad  Schlema"), Property(ort="bad schlema")
    assert not ia.vergleichen(alt, neu).widersprueche


def test_original_wird_nicht_veraendert():
    alt = _alt()
    ia.zusammenfuehren(alt, _neu(), {"kaufpreis": ia.NEU})
    assert alt.kaufpreis == 79000


def test_app_erneuter_textimport_ueberschreibt_nicht(monkeypatch, tmp_path):
    from pathlib import Path

    from streamlit.testing.v1 import AppTest
    from streamlit.util import calc_hash

    from realestate.storage import Storage

    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    url = "https://www.immobilienscout24.de/expose/123456789"
    db = Storage(tmp_path / "immo.sqlite")
    gespeichert = _alt()
    gespeichert.url, gespeichert.listing_id = url, "immobilienscout24:123456789"
    pid = db.save_property(gespeichert)
    db.close()

    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=60).run()
    app._page_hash = calc_hash("erfassen")  # noqa: SLF001 – Seitenwechsel wie in test_app.py
    app.run()
    next(x for x in app.text_area if x.label == "Exposé-/Inseratstext").set_value(
        "Mehrfamilienhaus in 08324 Bockau\nKaufpreis: 72.000 €\nBaujahr: 1905\nWohnfläche: 118 m²"
    )
    next(x for x in app.text_input if x.label == "Quelle (URL oder Bezeichnung)").set_value(url)
    next(b for b in app.button if b.label == "Text auswerten").click().run()
    assert not app.exception
    assert any("Abgleich mit gespeichertem Objekt" in m.value for m in app.markdown)
    assert Storage(tmp_path / "immo.sqlite").load_property(pid).kaufpreis == 79000  # noch nichts geändert
    next(b for b in app.button if b.label == "Abgleich übernehmen").click().run()
    assert not app.exception
    p = Storage(tmp_path / "immo.sqlite").load_property(pid)
    assert p.kaufpreis == 79000 and p.baujahr == 1905  # Standard: gespeichert behalten, Lücke ergänzt
    assert [u.ist_miete for u in p.units] == [255, 255]
