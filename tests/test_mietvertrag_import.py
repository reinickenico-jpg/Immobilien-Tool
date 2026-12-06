"""Lose Dateien und Mietverträge einlesen: sinnvoller Objektname, Kürzel im Dateinamen, Ist-Miete aus dem Vertrag.

Alle Texte sind erfunden (keine echten Personen, Adressen oder Verträge)."""

from __future__ import annotations

from datetime import date

from streamlit.testing.v1 import AppTest

from realestate import dokumente, importabgleich, mietvertrag
from realestate.extract import extract_from_text
from realestate.models import LeaseType, Property, RentType, Unit, UnitType
from test_extract_datenblatt import DATENBLATT

MV_TEXT = """Mietvertrag über Wohnraum
zwischen Max Vermieter (Vermieter) und Erika Mieterin (Mieter)
§ 1 Mieträume: Wohnung Nr. 12 im 4. OG, Wohnfläche ca. 88,5 m²
§ 2 Mietzeit: Das Mietverhältnis beginnt am 01.03.2021 und läuft auf unbestimmte Zeit.
§ 3 Miete: Die Nettokaltmiete beträgt monatlich 510,00 €.
Vorauszahlung Betriebskosten: 190,00 €
Heizkostenvorauszahlung: 104,00 €
§ 5 Kaution: Der Mieter leistet eine Mietsicherheit in Höhe von 1.530,00 €.
"""

DATENBLATT_MIT_ORT = DATENBLATT + "Adresse Musterweg 7, 09999 Musterstadt\n"


def test_kuerzel_im_dateinamen_auch_bei_scans():
    assert dokumente.dokumenttyp("", "MV.pdf") == "Mietvertrag"
    assert dokumente.dokumenttyp("", "Protokoll EV 2024.pdf") == "WEG-Protokoll"
    assert dokumente.dokumenttyp("", "TOP_aoETV 5-2025.pdf") == "WEG-Protokoll"
    assert dokumente.dokumenttyp("", "WP 2025 DS.pdf") == "Wirtschaftsplan"
    assert dokumente.dokumenttyp("", "Grundriss.pdf") == "Sonstiges"  # kein Kürzel → nichts raten
    assert dokumente.dokumenttyp(DATENBLATT, "Datenblatt WE 122 S 1 - 9 !!.pdf") == "Exposé"


def test_mietvertrag_auslesen():
    mv = mietvertrag.auslesen(MV_TEXT, "MV.pdf")
    assert mv.kaltmiete == 510.0 and mv.betriebskosten == 190.0 and mv.heizkosten == 104.0
    assert mv.kaution == 1530.0 and mv.mietbeginn == date(2021, 3, 1) and mv.wohnflaeche == 88.5
    assert mv.vertragsart == LeaseType.UNBEFRISTET and mv.we_nummer == "12"
    assert "510,00" in mv.belege["kaltmiete"]


def test_mietvertrag_ohne_werte_bleibt_leer_nie_null():
    mv = mietvertrag.auslesen("Mietvertrag – Seite 1 von 3, Unterschriften folgen", "MV.pdf")
    assert mv.leer and mv.kaltmiete is None and mv.kaution is None
    p = Property(units=[Unit(bezeichnung="WE 1")])
    neu, meldungen = mietvertrag.anwenden(p, mv, "MV.pdf")
    assert neu is p and "keine Miete erkannt" in meldungen[0]


def test_mietvertrag_fuellt_luecken_und_klaert_mietart():
    p = Property(units=[Unit(bezeichnung="WE 12", ist_miete=510.0), Unit(bezeichnung="TG", typ=UnitType.STELLPLATZ)])
    neu, meldungen = mietvertrag.anwenden(p, mietvertrag.auslesen(MV_TEXT, "MV.pdf"), "MV.pdf")
    u = neu.units[0]
    assert u.mietart == RentType.KALT and u.mietbeginn == date(2021, 3, 1)
    assert u.vertragsart == LeaseType.UNBEFRISTET and u.wohnflaeche == 88.5
    assert p.units[0].mietart == RentType.UNKLAR  # Original unverändert
    assert meldungen[0].startswith("Mietvertrag → WE 12:")
    assert any("Kaution 1.530,00 €" in m for m in meldungen)


def test_mietvertrag_abweichung_wird_gemeldet_nicht_ueberschrieben():
    p = Property(units=[Unit(bezeichnung="WE 12", ist_miete=560.0, wohnflaeche=80.0)])
    neu, meldungen = mietvertrag.anwenden(p, mietvertrag.auslesen(MV_TEXT, "MV.pdf"), "MV.pdf")
    assert neu.units[0].ist_miete == 560.0 and neu.units[0].wohnflaeche == 80.0
    assert any("Kaltmiete 510,00 €, im Objekt stehen 560,00 €" in m for m in meldungen)
    assert any("Wohnfläche 88,5 m², im Objekt 80 m²" in m for m in meldungen)


def test_mietvertrag_bei_paket_nur_mit_eindeutiger_wohnung():
    paket = Property(units=[Unit(bezeichnung="WE 3"), Unit(bezeichnung="WE 4")])
    neu, meldungen = mietvertrag.anwenden(paket, mietvertrag.auslesen(MV_TEXT, "MV.pdf"), "MV.pdf")
    assert neu is paket and "keiner Wohnung eindeutig zuzuordnen" in meldungen[0]
    paket.units[1].bezeichnung = "WE 12"
    neu, _ = mietvertrag.anwenden(paket, mietvertrag.auslesen(MV_TEXT, "MV.pdf"), "MV.pdf")
    assert neu.units[1].ist_miete == 510.0 and neu.units[0].ist_miete is None


def test_objektname_aus_ort_und_strasse_statt_dateiname():
    p = extract_from_text(DATENBLATT_MIT_ORT, quelle="x").property
    name = importabgleich.objektname(p, "Datenblatt WE 122 S 1 - 9 !!.pdf")
    assert "Datenblatt" not in name and "Musterstadt" in name and "Musterweg 7" in name
    assert importabgleich.objektname(Property(), "Datenblatt WE 1.pdf") == "Datenblatt WE 1"  # Rückfall


def _import_skript() -> None:
    import os
    from pathlib import Path

    from seiten.basis import init_state, ss
    from seiten.erfassen import dateien_einlesen

    class Datei:
        def __init__(self, pfad: Path) -> None:
            self.name, self._d = pfad.name, pfad.read_bytes()

        def getvalue(self) -> bytes:
            return self._d

    init_state()
    if "zeilen" not in ss:
        ss.zeilen = []
        ordner = Path(os.environ["TEST_DATEIEN"])
        dateien_einlesen([Datei(ordner / n) for n in sorted(os.listdir(ordner))], ss.zeilen)


def test_lose_dateien_ein_objekt_mit_namen_und_miete_aus_mv(tmp_path, monkeypatch):
    """Fix: lose hochgeladene Dateien ergaben ein Objekt „Datenblatt …“; der Mietvertrag wurde nicht ausgewertet."""
    from seiten.basis import db

    dateien = tmp_path / "upload"
    dateien.mkdir()
    (dateien / "Datenblatt WE 122 S 1 - 9 !!.txt").write_text(DATENBLATT_MIT_ORT, encoding="utf-8")
    (dateien / "MV.txt").write_text(MV_TEXT, encoding="utf-8")
    monkeypatch.setenv("IMMO_DATEN", str(tmp_path / "daten"))
    monkeypatch.setenv("TEST_DATEIEN", str(dateien))
    at = AppTest.from_function(_import_skript, default_timeout=60).run()
    assert not at.exception
    objekte = db.list_properties()
    assert len(objekte) == 1 and "Datenblatt" not in objekte[0]["name"]
    p = db.load_property(objekte[0]["id"])
    assert p.units[0].mietart == RentType.KALT and p.units[0].mietbeginn == date(2021, 3, 1)
    assert {d["dateiname"] for d in db.documents(objekte[0]["id"])} >= {"MV.txt"}
    zeilen = at.session_state["zeilen"]
    assert any(z["Typ"] == "Mietvertrag" and "übernommen" in z["Ergebnis"] for z in zeilen)


def test_energiekennwert_endenergie_nicht_primaerenergie():
    text = "Endenergieverbrauch dieses Gebäudes\n55 kWh/(m²·a)\nPrimärenergieverbrauch dieses Gebäudes\n39 kWh/(m²·a)"
    assert dokumente.energiekennwert(text)[0] == 55.0
    assert dokumente.energiekennwert("Primärenergiebedarf\n39 kWh/(m²·a)") is None
    assert dokumente.energiekennwert("Endenergiebedarf: 98,5 kWh/(m2·a)")[0] == 98.5


def test_energiekennwert_nur_luecke_fuellen():
    neu, m = importabgleich.energiekennwert_anwenden(Property(), (55.0, "x"))
    assert neu.energiekennwert == 55.0 and "übernommen" in m[0]
    alt = Property(energiekennwert=80.0)
    neu, m = importabgleich.energiekennwert_anwenden(alt, (55.0, "x"))
    assert neu.energiekennwert == 80.0 and "bitte prüfen" in m[0]
    assert importabgleich.energiekennwert_anwenden(alt, None) == (alt, [])


def test_leerstandszuschlag_im_energieausweis_ist_kein_leerstand():
    funde = dokumente.risiken_suchen("01.01.15 31.12.17 Leerstandszuschlag 0,70 99.559")
    assert not any(f.kategorie == "Leerstand" for f in funde)
    assert any(
        f.kategorie == "Leerstand" for f in dokumente.risiken_suchen("Wohnung 3 steht leer, Leerstand seit 2024")
    )


def test_adresse_ohne_bezeichnung_davor():
    p = extract_from_text(DATENBLATT_MIT_ORT, quelle="x").property
    assert p.adresse == "Musterweg 7" and p.ort == "Musterstadt"
    assert importabgleich.objektname(p, "x.pdf") == "Musterstadt, Musterweg 7 – 4-Zimmer"
