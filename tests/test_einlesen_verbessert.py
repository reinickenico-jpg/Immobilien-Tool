"""Besseres Einlesen ohne KI: Synonyme, PDF-Artefakte, Tabellen (Mieterliste), eingescannte Seiten, Fotos im Paket."""

from __future__ import annotations

import io

import pytest
from fpdf import FPDF
from PIL import Image
from pypdf import PdfReader, PdfWriter

from realestate import begriffe, dokumente, mietvertrag, textaufbereitung, unterlagenpaket, wegunterlagen
from realestate.extract import extract_from_text

# --- Synonyme ------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("schluessel", sorted(begriffe.SYNONYME))
def test_jede_schreibweise_wird_gefunden(schluessel):
    for eintrag in begriffe.SYNONYME[schluessel]:
        for text in {eintrag.replace("|", ""), eintrag.replace("|", "-"), eintrag.replace("|", " ")}:
            assert begriffe.gefunden(schluessel, f"x {text.upper()} y"), (schluessel, text)


@pytest.mark.parametrize(
    ("text", "erwartet"),
    [
        ("Wohnflaeche", "wohnflaeche"),
        ("Netto-Kaltmiete", "kaltmiete"),
        ("Netto Kaltmiete", "kaltmiete"),
        ("NKM", "kaltmiete"),
        ("Grundmiete", "kaltmiete"),
        ("Instandhaltungsrückstellung", "ruecklage"),
        ("Instandhaltungsruecklage", "ruecklage"),
        ("Maklercourtage", "provision"),
        ("Mietsicherheit", "kaution"),
    ],
)
def test_varianten(text, erwartet):
    assert begriffe.gefunden(erwartet, text)


@pytest.mark.parametrize(
    ("ueberschrift", "art"),
    [
        ("Nettokaltmiete", "kaltmiete"),
        ("NK-Vorauszahlung", "betriebskosten"),
        ("BK-Voraus", "betriebskosten"),
        ("Warmmiete", "warmmiete"),
        ("Gesamtmiete", "warmmiete"),
        ("Jahresnettokaltmiete", "jahreskaltmiete"),
        ("Whg.", "einheit"),
        ("Wfl.", "flaeche"),
        ("Zi.", "zimmer"),
        ("Lage", None),
    ],
)
def test_spaltenueberschrift_eindeutig(ueberschrift, art):
    """Warmmiete und Nebenkosten werden nie als Kaltmiete gelesen."""
    assert begriffe.welcher(ueberschrift, textaufbereitung.SPALTEN) == art


# --- Normalisieren -------------------------------------------------------------------------------------------


def test_pdf_artefakte_werden_geglaettet():
    roh = "Instand-\nhaltungsrücklage\u00a0K a u f p r e i s:\u00ad 1 ﬁnanziert, Miet- und Pachtvertrag"
    t = textaufbereitung.normalisieren(roh)
    assert "Instandhaltungsrücklage" in t
    assert "Kaufpreis:" in t and "finanziert" in t and "\u00ad" not in t
    assert "Miet- und Pachtvertrag" in t  # echter Bindestrich in der Zeile bleibt


def test_normalisieren_aendert_keine_zahlen():
    assert textaufbereitung.normalisieren("1 2 3 4 Wohnungen, 189.000 €") == "1 2 3 4 Wohnungen, 189.000 €"


# --- Tabellen ------------------------------------------------------------------------------------------------


def test_tabelle_mit_tabulatoren_jahresmiete_und_leer():
    text = "Whg.\tFläche\tNKM p.a.\tNK\n1\t50 m²\t6.000\t1.200\n2\t40\tLeerstand\t\n3\t45\t\t900\nSumme\t135\t6.000"
    (tab,) = textaufbereitung.tabellen_lesen(text)
    assert tab.jaehrlich
    z = {r.nr: r for r in tab.zeilen}
    assert set(z) == {"1", "2", "3"}  # „Summe“ beendet die Tabelle
    assert z["1"].kaltmiete == pytest.approx(500) and z["1"].wohnflaeche == 50
    assert z["2"].leer and z["2"].kaltmiete == 0
    assert z["3"].kaltmiete is None  # leere Zelle bleibt leer, nie 0


def test_kein_tabellenkopf_ohne_einheit_oder_kernspalte():
    assert textaufbereitung.tabellen_lesen("Lage\tBaujahr\nEG\t1995") == []
    assert textaufbereitung.tabellen_lesen("Whg.\tLage\n1\tEG") == []


def _pdf(zeilen: list[list[str]] | None = None, leere_seiten: int = 0) -> bytes:
    """PDF mit Mieterliste (Text in Spalten) und optional leeren Seiten (wie eingescannt, ohne Textebene)."""
    pdf = FPDF()
    pdf.set_font("Helvetica", size=9)
    if zeilen:
        pdf.add_page()
        pdf.cell(0, 8, "Mieterliste Musterstrasse 1", new_x="LMARGIN", new_y="NEXT")
        for zeile in zeilen:
            for text, breite in zip(zeile, (18, 22, 25, 18, 32, 25), strict=False):
                pdf.cell(breite, 7, text, border=1)
            pdf.ln()
    for _ in range(leere_seiten):
        pdf.add_page()
    return bytes(pdf.output())


MIETERLISTE = [
    ["Whg.", "Lage", "Wohnfläche", "Zimmer", "Nettokaltmiete", "NK-Voraus"],
    ["WE 1", "EG links", "62,50 m²", "2", "450,00 EUR", "120,00 EUR"],
    ["WE 2", "1. OG", "48,00", "1,5", "380,00", "95,00"],
    ["WE 3", "DG", "75,3 m²", "3", "leer", ""],
]


def test_mieterliste_aus_pdf_nach_spalten():
    inhalt = textaufbereitung.pdf_lesen(_pdf(MIETERLISTE, leere_seiten=2))
    assert inhalt.seiten == 3 and inhalt.gescannt == [2, 3] and not inhalt.ganz_gescannt
    (tab,) = inhalt.tabellen
    z = {r.nr: r for r in tab.zeilen}
    # „1. OG“ und „2“ (Zimmer) stehen in eigenen Spalten und werden nicht als Miete gelesen
    assert (z["1"].wohnflaeche, z["1"].zimmer, z["1"].kaltmiete) == (62.5, 2, 450)
    assert (z["2"].wohnflaeche, z["2"].zimmer, z["2"].kaltmiete) == (48, 1.5, 380)
    assert z["3"].leer and z["3"].kaltmiete == 0
    assert "WE 2: Fläche 48,00 m², 1,5 Zimmer, Kaltmiete 380,00 €" in inhalt.text


def test_mieterliste_fuellt_einzelmieten_im_import():
    text = dokumente.text_aus_datei("Mieterliste.pdf", _pdf(MIETERLISTE))
    ex = extract_from_text("Kaufpreis 300.000 €\n" + text)
    assert [(u.bezeichnung, u.ist_miete, u.wohnflaeche) for u in ex.property.units] == [
        ("WE 1", 450, 62.5),
        ("WE 2", 380, 48),
        ("WE 3", 0, 75.3),
    ]
    assert ex.property.angegebene_wohnflaeche_gesamt is None  # keine Einzelfläche als Gesamtfläche
    assert any("aus der Mieterliste" in h for h in ex.hinweise)


def test_zahl_am_zeilenende_ist_keine_einheitenzahl():
    """Regression: „95,00⏎WE 3“ ergab 0 Einheiten und damit ein Objekt ohne Wohnungen."""
    ex = extract_from_text("Kaufpreis 300.000 €\nWE 2 48,00 95,00\nWE 3 75,3 m²")
    assert len(ex.property.units) >= 1
    assert len(extract_from_text("Kaufpreis 300.000 €, 8 Wohneinheiten").property.units) == 8


def test_aus_excel_kopierte_mieterliste_im_eingefuegten_text():
    text = "Kaufpreis: 250.000 €\nEinheit\tWfl.\tKaltmiete\n1\t55\t400\n2\t60\t430\n"
    ex = extract_from_text(text)
    assert [u.ist_miete for u in ex.property.units] == [400, 430]


# --- Eingescannte Seiten -------------------------------------------------------------------------------------


def test_gemischte_pdf_nennt_eingescannte_seiten():
    a = dokumente.auswerten("Exposé.pdf", _pdf(MIETERLISTE, leere_seiten=2))
    assert any("Seite 2–3 von 3 ist eingescannt" in h and "Unterlagen-Paket" in h for h in a.hinweise)
    assert any("Mieterliste als Tabelle erkannt (3 Wohnungen)" in h for h in a.hinweise)


def test_ganz_eingescannte_pdf():
    a = dokumente.auswerten("Protokoll EV.pdf", _pdf(leere_seiten=2))
    assert any("eingescannt" in h and "Unterlagen-Paket" in h for h in a.hinweise)


def test_seiten_text():
    assert textaufbereitung.seiten_text([7, 1, 2, 3]) == "1–3, 7"


# --- Fotos und Bilder im Paket -------------------------------------------------------------------------------


def _bild(format_: str, groesse: tuple[int, int] = (300, 200)) -> bytes:
    puffer = io.BytesIO()
    Image.new("RGB", groesse, (200, 200, 200)).save(puffer, format=format_)
    return puffer.getvalue()


def _leere_pdf(seiten: int) -> bytes:
    w = PdfWriter()
    for _ in range(seiten):
        w.add_blank_page(width=595, height=842)
    puffer = io.BytesIO()
    w.write(puffer)
    return puffer.getvalue()


def test_fotos_kommen_als_seite_ins_paket(monkeypatch):
    monkeypatch.setattr(unterlagenpaket, "_grenzen", lambda: (100, 30))
    p = unterlagenpaket.erstellen(
        [
            ("Protokoll.pdf", _leere_pdf(2)),
            ("Foto Fassade.jpg", _bild("JPEG")),
            ("Grundriss.png", _bild("PNG", (200, 300))),
            ("IMG_1.heic", b"kein lesbares Bild"),
            ("Kalkulation.xlsx", b"x"),
        ],
        "Unterlagen",
    )
    assert p.seiten == 4 and p.enthalten == ["Protokoll.pdf", "Foto Fassade.jpg", "Grundriss.png"]
    r = PdfReader(io.BytesIO(p.teile[0][1]))
    assert [o.title for o in r.outline] == ["Protokoll.pdf", "Foto Fassade.jpg", "Grundriss.png"]
    assert r.pages[2].mediabox.width > r.pages[2].mediabox.height  # Querformat-Foto auf Querseite
    assert p.zusaetzlich == ["IMG_1.heic", "Kalkulation.xlsx"]


def test_bild_als_pdf_unlesbar():
    assert unterlagenpaket.bild_als_pdf(b"kaputt") is None


# --- Synonyme in den Auswertungen ----------------------------------------------------------------------------


def test_expose_mit_anderen_begriffen():
    ex = extract_from_text(
        "Angebotspreis: 189.000 €\nWfl. ca. 62 m²\nBj. 1995\nMaklercourtage 3,57 % inkl. MwSt.\nGrundmiete 450 €\n"
        "Hausgeldvorauszahlung 210 €"
    )
    p = ex.property
    assert p.kaufpreis == 189_000 and p.angegebene_wohnflaeche_gesamt == 62 and p.baujahr == 1995
    assert p.provision_quote == pytest.approx(0.0357)
    assert p.units[0].ist_miete == 450
    assert p.units[0].hausgeld_gesamt == 210


def test_mietvertrag_mit_anderen_begriffen():
    mv = mietvertrag.auslesen(
        "Die Grundmiete beträgt monatlich 520,00 €. BK-Vorauszahlung: 140,00 €. Sicherheitsleistung 1.560,00 €."
    )
    assert (mv.kaltmiete, mv.betriebskosten, mv.kaution) == (520, 140, 1560)


def test_weg_ruecklage_als_rueckstellung():
    k = wegunterlagen.auslesen("Instandhaltungsrückstellung per 31.12.2023: 45.230,10 €")
    assert k["weg_ruecklage_stand"] == pytest.approx(45_230.10)


def test_sonderumlage_synonym_im_risiko_scanner():
    funde = dokumente.risiken_suchen("Die außerordentliche Umlage von 12.000 € wurde beschlossen.")
    assert any(f.kategorie == "Sonderumlage" for f in funde)


def test_naechste_schritte_erkennen_scan_hinweise():
    """Regression: „Nächste Schritte“ suchte nach dem alten Hinweistext und hätte Scans nicht mehr gemeldet."""
    from pathlib import Path

    for pdf in (_pdf(leere_seiten=2), _pdf(MIETERLISTE, leere_seiten=1)):
        a = dokumente.auswerten("Unterlage.pdf", pdf)
        assert any(dokumente.SCAN_MARKE in h for h in a.hinweise)
    quelle = Path(__file__).parents[1].joinpath("seiten", "erfassen.py").read_text(encoding="utf-8")
    assert "dokumente.SCAN_MARKE in" in quelle
    # die Ablage muss die Datei mitgeben, sonst fehlt die Seitenprüfung (nur Text kennt keine Seiten)
    basis = Path(__file__).parents[1].joinpath("seiten", "basis.py").read_text(encoding="utf-8")
    assert "dokumente.auswerten(sicher, daten, text=text)" in basis
