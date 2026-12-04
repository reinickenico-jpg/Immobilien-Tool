"""Abnahme #15: Preisänderung und Wiederveröffentlichung mit Testdaten erkennen (ohne Netzabruf)."""

from datetime import date
from email.message import EmailMessage

import pytest

from realestate.beobachtung import (
    DUBLETTE,
    ERHOEHT,
    GESENKT,
    NEU,
    WIEDER,
    Angebot,
    abgleichen,
    aus_csv,
    aus_text,
    schluessel,
    text_aus_email,
    verarbeiten,
)
from realestate.prozess import Suchprofil
from realestate.storage import Storage

MAIL_1 = """Neue Angebote für Ihren Suchauftrag „Kapitalanlage Sachsen“

Vermietete 2-Zimmer-Wohnung mit Balkon
Kaufpreis 89.000 € · 58,5 m² · 2 Zi.
09126 Chemnitz, Bernsdorf
https://click.immobilienscout24.de/r?u=https%3A%2F%2Fwww.immobilienscout24.de%2Fexpose%2F150001&x=1

Paket aus zwei Wohnungen, voll vermietet
Kaufpreis 159.000 € · Hausgeld 320 € · 118 m² · 4 Zimmer
08280 Aue
https://www.immobilienscout24.de/expose/150002
"""

MAIL_2 = """Ihr Suchauftrag – Preisänderungen und neue Angebote
Vermietete 2-Zimmer-Wohnung mit Balkon
Kaufpreis 82.500 € · 58,5 m² · 2 Zi.
09126 Chemnitz
https://www.immobilienscout24.de/expose/150001

Paket aus zwei Wohnungen – Preis neu
Kaufpreis 149.000 € · 118 m² · 4 Zimmer
08280 Aue
https://www.immobilienscout24.de/expose/159999
"""


def test_mail_einlesen_mit_weiterleitungslink():
    a = aus_text(MAIL_1, "Mail", date(2026, 11, 1))
    assert [x.key for x in a] == ["immobilienscout24:150001", "immobilienscout24:150002"]
    assert a[0].preis == 89_000 and a[0].wohnflaeche == 58.5 and a[0].zimmer == 2
    assert a[0].plz == "09126" and a[0].ort.startswith("Chemnitz")
    assert a[1].preis == 159_000  # nicht das Hausgeld
    assert "2-Zimmer-Wohnung" in a[0].titel


def test_preisaenderung_und_wiederveroeffentlichung(tmp_path):
    db = Storage(tmp_path / "t.sqlite")
    e1 = verarbeiten(db, aus_text(MAIL_1, "Mail", date(2026, 11, 1)))
    assert [e.art for e in e1] == [NEU, NEU]
    e2 = verarbeiten(db, aus_text(MAIL_2, "Mail", date(2026, 11, 20)))
    arten = {e.angebot.key: e for e in e2}
    g = arten["immobilienscout24:150001"]
    assert g.art == GESENKT and g.vorher_preis == 89_000 and "−" not in g.text and "-7,3 %" in g.text
    w = arten["immobilienscout24:159999"]
    assert w.art == WIEDER and w.vorher_key == "immobilienscout24:150002" and w.vorher_preis == 159_000
    assert "01.11.2026" in w.text
    # Verlauf: 150001 zweimal, Benachrichtigungen: 4 (2 neu, 1 gesenkt, 1 wieder eingestellt)
    assert [z["preis"] for z in db.preisverlauf("immobilienscout24:150001")] == [89_000, 82_500]
    assert len(db.ereignisse(nur_ungelesen=True)) == 4
    db.ereignisse_gelesen()
    assert db.ereignisse(nur_ungelesen=True) == []


def test_unveraendert_kein_ereignis_und_keine_doppelten_verlaufszeilen(tmp_path):
    db = Storage(tmp_path / "t.sqlite")
    verarbeiten(db, aus_text(MAIL_1, "Mail", date(2026, 11, 1)))
    assert verarbeiten(db, aus_text(MAIL_1, "Mail", date(2026, 11, 1))) == []
    assert len(db.preisverlauf()) == 2
    verarbeiten(db, aus_text(MAIL_1, "Mail", date(2026, 11, 8)))
    assert len(db.preisverlauf()) == 4  # gleicher Preis an neuem Tag: Verlauf ja, Meldung nein


def test_preiserhoehung():
    a = Angebot("u", "k", 110_000, datum=date(2026, 2, 1))
    e = abgleichen([a], [{"key": "k", "preis": 100_000, "datum": "2026-01-01"}])
    assert e[0].art == ERHOEHT and "+10,0 %" in e[0].text


def test_dublette_ueber_portale_einmal_gezaehlt():
    a = Angebot("u1", "immobilienscout24:1", 99_000, plz="08280", wohnflaeche=60, zimmer=2)
    b = Angebot("u2", "immowelt:abc", 99_000, plz="08280", wohnflaeche=60.4, zimmer=2)
    e = abgleichen([a, b], [])
    assert [x.art for x in e] == [NEU, DUBLETTE]


def test_ohne_flaeche_keine_falsche_wiedererkennung():
    a = Angebot("u", "neu:1", 99_000, plz="08280")
    e = abgleichen([a], [{"key": "alt:1", "preis": 99_000, "datum": "2026-01-01", "plz": "08280", "wohnflaeche": None}])
    assert e[0].art == NEU


def test_suchprofil_filtert_benachrichtigungen(tmp_path):
    db = Storage(tmp_path / "t.sqlite")
    e = verarbeiten(db, aus_text(MAIL_1, "Mail", date(2026, 11, 1)), Suchprofil(max_kaufpreis=100_000))
    assert [x.passt_suchprofil for x in e] == [True, False]
    assert len(db.ereignisse()) == 1  # nur passende melden, Verlauf trotzdem vollständig
    assert len(db.preisverlauf()) == 2


def test_csv_import_mit_fehlermeldung():
    txt = "url;preis;titel;ort;flaeche;zimmer;datum\nhttps://www.immowelt.de/expose/2abc;120.000;ETW;Hof;70;3;2026-10-01\n;;;;;;\n"
    a, fehler = aus_csv(txt)
    assert a[0].key == "immowelt:2abc" and a[0].preis == 120_000 and a[0].datum == date(2026, 10, 1)
    assert fehler and "Zeile 3" in fehler[0]


def test_eml_mit_html_links():
    m = EmailMessage()
    m["Subject"] = "Neue Treffer"
    m.set_content("Bitte HTML ansehen")
    m.add_alternative(
        "<p>Schöne Wohnung in Plauen</p><p>Kaufpreis 75.000&nbsp;&euro; – 61 m&sup2;</p>"
        '<p>08523 Plauen</p><a href="https://www.immowelt.de/expose/2xyz">Zum Exposé</a>',
        subtype="html",
    )
    a = aus_text(text_aus_email(m.as_bytes()))
    assert len(a) == 1 and a[0].key == "immowelt:2xyz" and a[0].preis == 75_000 and a[0].wohnflaeche == 61


@pytest.mark.parametrize(
    ("url", "key"),
    [
        ("https://www.kleinanzeigen.de/s-anzeige/wohnung-aue/2911234567-196-3331", "kleinanzeigen:2911234567"),
        ("https://www.immobilienscout24.de/expose/150001?ref=mail", "immobilienscout24:150001"),
    ],
)
def test_schluessel(url, key):
    assert schluessel(url) == key


def test_migration_legt_tabellen_an(tmp_path):
    import sqlite3

    from realestate.betrieb import schema_version_von

    con = sqlite3.connect(str(tmp_path / "alt.sqlite"))
    con.execute("PRAGMA user_version = 1")  # Datenbank von 0.8.0
    con.commit()
    con.close()
    db = Storage(tmp_path / "alt.sqlite")
    assert schema_version_von(db.conn) == 2 and db.preisverlauf() == []
    assert list((tmp_path / "sicherungen").glob("*vor-migration.zip"))  # vorher gesichert
