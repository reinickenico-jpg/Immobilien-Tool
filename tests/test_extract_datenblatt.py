"""Makler-Datenblatt (Exposé) auslesen: Verkaufspreis, Wohngeld, Miete monatlich, Provision zzgl. MwSt.

Text erfunden, angelehnt an echte Datenblätter (keine echten Kontaktdaten)."""

from __future__ import annotations

from realestate.extract import extract_from_text

DATENBLATT = """Musterverwaltung GmbH
Exposé / Datenblatt
4 Zimmer-Wohnung mit TG-Platz
Lage Stadtteil mit guter Infrastruktur
Baujahr Neubau 1995
Energieausweis, 55 kWh/m²- siehe Anlage
Wohnung ETW Nr. 12  4. OG  ca. 88,5 m²
Miete monatlich  Wohnung 510,00 € zzgl. 294,00 € NK
Wohngeld monatlich 458,00 €
Objektbeschreibung Wohnanlage mit 127 Einheiten
Verkaufspreis 95.000,00 €
Provision für den Käufer 4 % zzgl. 19 % MwSt. = 4,76 %
"""


def test_verkaufspreis_wohngeld_miete_monatlich_provision_brutto():
    ex = extract_from_text(DATENBLATT, quelle="Datenblatt")
    p = ex.property
    assert ex.erfolgreich and p.kaufpreis == 95000
    assert round(p.provision_quote, 4) == 0.0476  # 4 % netto zzgl. 19 % MwSt.
    assert p.baujahr == 1995
    assert p.units and p.units[0].ist_miete == 510


def test_provision_ohne_mwst_hinweis_bleibt_wie_angegeben():
    ex = extract_from_text("Kaufpreis: 100.000 €\nProvision: 3,57 % inkl. MwSt.", quelle="t")
    assert round(ex.property.provision_quote, 4) == 0.0357


# Vollständigeres Datenblatt: Briefkopf der Verwaltung oben, Objektzeile mit PDF-Worttrennung, Stellplatz extra
DATENBLATT_VOLL = """Musterverwaltung GmbH
Hauptstraße 46
09112 Chemnitz
Exposé / Datenblatt
Objekt Chemnitz – Musterviertel, Max-Muster mann-Straße 15 
Lage Stadtteil mit guter Infrastruktur
Baujahr Neubau 1995
Wohnung ETW Nr. 12  4. OG  ca. 88,5 m²
Tiefgaragen Stellplatz  Nr. 12
Miete monatlich  Wohnung 510,00 € zzgl. 294,00 € NK
SP    40,50 €
Miete p.A. 6.606,00 € zzgl. NK
Wohngeld monatlich 458,00 €  davon ca.171,00 € nich t umlagefähig
Verkaufspreis 95.000,00 €
 (90.000,00 € für Wohnung   +   5.000,00 € für Stel lplatz)
Provision für den Käufer 4 % zzgl. 19 % MwSt.
Musterverwaltung GmbH, Hauptstraße 46, 09112 Chemnitz
Max-Mustermann-Straße 15, ETW Nr. 12
"""


def test_adresse_aus_objektzeile_nicht_aus_briefkopf():
    p = extract_from_text(DATENBLATT_VOLL, quelle="t").property
    assert p.adresse == "Max-Mustermann-Straße 15"  # Schreibweise ohne PDF-Trennung bevorzugt
    assert p.evidence["adresse"].status.value == "belegt"


def test_bundesland_aus_plz_als_annahme():
    ex = extract_from_text(DATENBLATT_VOLL, quelle="t")
    assert ex.property.bundesland == "Sachsen"
    assert ex.property.evidence["bundesland"].status.value == "angenommen"
    assert any("aus PLZ 09112" in h for h in ex.hinweise)
    # Regression: der Hinweis nannte das zuletzt geprüfte Land der Textsuche („Hessen“) statt des PLZ-Ergebnisses
    assert any(h.startswith("Bundesland Sachsen aus PLZ 09112") for h in ex.hinweise)


def test_bundesland_im_text_geht_vor_plz():
    p = extract_from_text("Kaufpreis 100.000 €\n04109 Leipzig\nBundesland: Sachsen-Anhalt", quelle="t").property
    assert p.bundesland == "Sachsen-Anhalt" and p.evidence["bundesland"].status.value == "belegt"


def test_wohnflaeche_ohne_bezeichnung_als_annahme():
    ex = extract_from_text(DATENBLATT_VOLL, quelle="t")
    assert ex.property.angegebene_wohnflaeche_gesamt == 88.5
    assert ex.property.units[0].wohnflaeche == 88.5
    assert ex.property.evidence["wohnflaeche"].status.value == "angenommen"


def test_wohnflaeche_widerspruechlich_wird_nicht_geraten():
    text = "Kaufpreis 100.000 €\nWohnung 1 ca. 60 m²\nWohnung 2 ca. 75 m²"
    assert extract_from_text(text, quelle="t").property.angegebene_wohnflaeche_gesamt is None


def test_stellplatz_getrennt_miete_und_kaufpreisanteil():
    ex = extract_from_text(DATENBLATT_VOLL, quelle="t")
    we, sp = ex.property.units
    assert we.ist_miete == 510 and sp.ist_miete == 40.5 and sp.typ.value == "Stellplatz"
    assert ex.property.angegebene_miete_gesamt == 550.5  # 6.606 € p.a. / 12 = Wohnung + Stellplatz
    assert any("5.000 € für den Stellplatz (Wohnung 90.000 €)" in h for h in ex.hinweise)
    assert not any(h.startswith("Miete als Jahreswert") for h in ex.hinweise)


def test_hausgeld_nicht_umlagefaehig_zahl_vorn_mit_pdf_trennung():
    u = extract_from_text(DATENBLATT_VOLL, quelle="t").property.units[0]
    assert u.hausgeld_gesamt == 458 and u.hausgeld_nicht_umlagefaehig == 171
