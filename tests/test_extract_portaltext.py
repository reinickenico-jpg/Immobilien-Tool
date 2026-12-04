"""Regression: aus Portalen kopierte Exposé-Texte (Bezeichnung und Wert oft untereinander)."""

import pytest

from realestate.extract import extract_from_text

PORTAL_ZEILEN = """Gepflegte 2-Zimmer-Wohnung als Kapitalanlage
Musterstraße 12, 09337 Hohenstein-Ernstthal
Kaufpreis
89.000 €
Wohnfläche ca.
62,5 m²
Zimmer
2
Baujahr
1995
Hausgeld
245 €
Mieteinnahmen pro Monat
420 €
Provision für Käufer
3,57 % inkl. MwSt.
Energieeffizienzklasse
D
Kaufpreisfaktor
17,7"""


def test_bezeichnung_und_wert_in_getrennten_zeilen():
    p = extract_from_text(PORTAL_ZEILEN).property
    assert p.kaufpreis == 89_000 and p.angegebene_wohnflaeche_gesamt == 62.5 and p.baujahr == 1995
    assert p.provision_quote == pytest.approx(0.0357) and p.energieklasse == "D"
    u = p.units[0]
    assert (u.wohnflaeche, u.zimmer, u.ist_miete, u.hausgeld_gesamt) == (62.5, 2, 420, 245)


def test_ort_endet_am_zeilenende():
    # früher: ort == "Hohenstein-Ernstthal\nKaufpreis"
    p = extract_from_text(PORTAL_ZEILEN).property
    assert (p.plz, p.ort) == ("09337", "Hohenstein-Ernstthal")


def test_zimmer_nicht_aus_hausnummer():
    p = extract_from_text("Schöne Wohnung mit Balkon\nMusterstraße 12\nKaufpreis: 99.000 €").property
    assert p.units[0].zimmer is None


def test_hausgeld_nicht_umlagefaehig_und_kaufpreisfaktor_kein_preis():
    t = "Kaufpreisfaktor: 22,1\nKaufpreis: 129.000 €\nHausgeld: 210 € (davon nicht umlagefähig 80 €)"
    p = extract_from_text(t).property
    assert p.kaufpreis == 129_000 and p.units[0].hausgeld_nicht_umlagefaehig == 80


def test_paket_flaechen_und_zimmer_je_einheit_ohne_falschwarnung():
    t = (
        "3 Wohneinheiten in 08056 Zwickau\nKaufpreis: 245.000 €\n"
        "WE 1: 60 m², 2 Zimmer, Kaltmiete 520 €\nWE 2: 55 m², Kaltmiete 500 €\nWE 3: 65 m², 3 Zimmer, Kaltmiete 600 €"
    )
    ex = extract_from_text(t)
    us = ex.property.units
    assert [u.wohnflaeche for u in us] == [60, 55, 65] and [u.zimmer for u in us] == [2, None, 3]
    assert [u.ist_miete for u in us] == [520, 500, 600] and ex.property.ort == "Zwickau"
    assert not any("mieteinnahmen" in h or "Mietart" in h for h in ex.hinweise)


@pytest.mark.parametrize(
    ("text", "adresse"),
    [
        ("Musterstraße 12, 09337 Hohenstein-Ernstthal", "Musterstraße 12"),
        ("Lage: Am Schlossplatz 3a\n08056 Zwickau", "Am Schlossplatz 3a"),
        ("Karl-Marx-Str. 45\nKaufpreis: 99.000 €", "Karl-Marx-Str. 45"),
        ("Ruhige Lage im Grünen, 12 Wohnungen", None),
    ],
)
def test_adresse_mit_hausnummer(text, adresse):
    assert extract_from_text(text).property.adresse == adresse
