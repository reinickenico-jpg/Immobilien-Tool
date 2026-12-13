"""Regressionstests: Mietvertrag, WEG-Unterlagen, Grundbuch, Energieausweis, claude.ai-Antworten, Word und E-Mail."""

from __future__ import annotations

import io
import zipfile
from email.message import EmailMessage

import pytest

from realestate import dokumente, grundbuch, ki, mietvertrag, wegunterlagen

# --- Mietvertrag ---------------------------------------------------------------------------------------------------


def test_kaution_in_monatskaltmieten_ist_keine_kaltmiete():
    mv = mietvertrag.auslesen("Kaution: drei Monatskaltmieten (1.500 €)\nKaltmiete: 500 €")
    assert mv.kaltmiete == 500 and mv.kaution == 1500


def test_mietbeginn_mit_monatsnamen():
    assert mietvertrag.auslesen("Mietbeginn: 1. April 2019\nKaltmiete 500 €").mietbeginn.isoformat() == "2019-04-01"


# --- WEG -----------------------------------------------------------------------------------------------------------


def test_ruecklage_mit_per_datum():
    kz = wegunterlagen.auslesen("Erhaltungsrücklage per 31.12.2023: 45.230,10 €")
    assert kz["weg_ruecklage_stand"] == pytest.approx(45230.10) and kz["weg_ruecklage_datum"] == "2023-12-31"


def test_zufuehrung_ist_kein_ruecklagenstand():
    kz = wegunterlagen.auslesen("Zuführung zur Erhaltungsrücklage per 01.01.2024: 12.000,00 €")
    assert "weg_ruecklage_stand" not in kz


@pytest.mark.parametrize(
    "text",
    [
        "Zuführung Instandhaltungsrücklage 12.000,00 € p.a.",
        "Zuführung zur Erhaltungsrücklage monatlich 1.000,00 €",
        "Zuführung zur Erhaltungsrücklage: 12.000,00 €",
    ],
)
def test_zufuehrung_schreibweisen_und_monatsbetrag(text):
    assert wegunterlagen.auslesen(text)["weg_zufuehrung_jahr"] == pytest.approx(12000)


# --- Grundbuch und Energie ------------------------------------------------------------------------------------------


def test_grundschuld_in_alter_schreibweise():
    kz = grundbuch.auslesen("Grundbuch von Chemnitz\nAbteilung I\nAbteilung III\n1 Grundschuld über 150.000,-- EUR")
    assert kz["gb_grundschulden_summe"] == 150000


def test_energiekennwert_zwei_zeilen_tiefer():
    assert dokumente.energiekennwert("Endenergiebedarf dieses Gebäudes\n\n 98 kWh/(m²·a)")[0] == 98


# --- claude.ai-Antworten -------------------------------------------------------------------------------------------


def test_ki_wert_deutsch_geschrieben():
    assert ki._zahl(ki.KiWert(wert="89.000", beleg=None)) == 89000  # früher 89,0 über float()
    assert ki._zahl(ki.KiWert(wert="62.5", beleg=None)) == 62.5


def test_ki_kein_erbbaurecht_belegt_volleigentum():
    d = ki.antwort_einlesen('{"erbbaurecht": false}', ki.KiDokumente)
    kz = ki.dokumente_kennzahlen(d)
    assert kz["gb_volleigentum"] and kz["gb_gelesen"] and "gb_erbbaurecht" not in kz


# --- Dateiformate --------------------------------------------------------------------------------------------------


def _docx(xml: str) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("word/document.xml", xml)
    return b.getvalue()


def test_word_sonderzeichen_umbruch_und_tabelle():
    xml = (
        "<w:document><w:p><w:r><w:t>Müller &amp; Sohn</w:t><w:br/><w:t>Kaufpreis</w:t></w:r></w:p>"
        "<w:tbl><w:tr><w:tc><w:p><w:t>Hausgeld</w:t></w:p></w:tc></w:tr></w:tbl></w:document>"
    )
    t = dokumente.text_aus_datei("a.docx", _docx(xml))
    assert "Müller & Sohn" in t and "SohnKaufpreis" not in t


def test_mail_mit_text_und_html_nur_einmal():
    m = EmailMessage()
    m["Subject"] = "Unterlagen"
    m.set_content("Sonderumlage 5.000 € beschlossen")
    m.add_alternative("<p>Sonderumlage 5.000 € beschlossen</p>", subtype="html")
    assert dokumente.text_aus_datei("a.eml", bytes(m)).count("Sonderumlage") == 1


def test_mail_nur_html_ohne_tags():
    m = EmailMessage()
    m["Subject"] = "x"
    m.set_content("<p>Nur HTML &amp; Sonderumlage</p>", subtype="html")
    t = dokumente.text_aus_datei("b.eml", bytes(m))
    assert "<p>" not in t and "Nur HTML & Sonderumlage" in t
