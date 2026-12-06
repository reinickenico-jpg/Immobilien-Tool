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
