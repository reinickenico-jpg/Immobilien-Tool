"""Roadmap #10: Sanierungsfahrplan – Sollwerte von Hand gerechnet (Kommentare)."""

from datetime import date

import pytest

from realestate import sanierung as san
from realestate.finance import analyze
from realestate.models import Property, RentType, Unit

HEUTE = date(2026, 12, 3)


def objekt(baujahr: int | None = 2000) -> Property:
    # 100 m², Kaufpreis 100.000 → private Rücklage 1 % = 1.000 €/Jahr; WEG-Zuführung 10 €/Monat = 120 €/Jahr
    return Property(
        name="Test",
        kaufpreis=100_000,
        bundesland="Sachsen",
        provisionsfrei=True,
        baujahr=baujahr,
        weg_ruecklage_bestand=2_000,
        units=[
            Unit(
                bezeichnung="WE 1",
                wohnflaeche=100,
                vermietet=True,
                ist_miete=800,
                mietart=RentType.KALT,
                hausgeld_nicht_umlagefaehig=50,
                weg_zufuehrung=10,
            )
        ],
    )


def register() -> san.SanierungsEingaben:
    return san.SanierungsEingaben(
        bauteile=[
            san.Bauteil(name="Dach", eigentum=san.GEMEINSCHAFT),  # Lebensdauer 40–50 → 45, Faustwert 60–130 €/m²
            san.Bauteil(
                name="Bäder",
                eigentum=san.SONDER,
                letzte_erneuerung=2001,
                lebensdauer=28,
                kosten_von=5_000,
                kosten_bis=5_000,
                kostenquelle="Angebot Sanitär 2026",
            ),
        ]
    )


def test_zeitplan_und_finanzierung_ohne_doppelbelastung(ass):
    p = objekt()
    f = analyze(p, ass)
    assert f.betrieb.W == pytest.approx(10) and f.betrieb.F == pytest.approx(1000 / 12)
    fp = san.fahrplan(p, f, register(), HEUTE, horizont=30, inflation=0.0)
    m = {(x.bauteil, x.jahr): x for x in fp.massnahmen}
    # Dach: 2000 + 45 = 2045, Kosten 6.000–13.000 → Mitte 9.500; nächster Termin 2090 liegt außerhalb
    dach = m[("Dach", 2045)]
    assert (dach.kosten_von, dach.kosten_bis, dach.kosten) == (6_000, 13_000, 9_500)
    assert "Faustwert" in dach.quelle
    # Bäder: 2001 + 28 = 2029 und 2057 (außerhalb 2056)
    assert ("Bäder", 2029) in m and not any(x.bauteil == "Bäder" and x.jahr > 2029 for x in fp.massnahmen)
    assert m[("Bäder", 2029)].quelle == "Angebot Sanitär 2026"
    j = {x.jahr: x for x in fp.jahre}
    # Bäder 2029 aus privater Rücklage: 3 Jahre × 1.000 = 3.000 → Eigenmittel 2.000
    assert j[2029].aus_privater_ruecklage == pytest.approx(3_000) and j[2029].eigenmittel == pytest.approx(2_000)
    assert j[2029].sonderumlage == 0
    # Dach 2045 aus WEG-Rücklage: 2.000 + 19 × 120 = 4.280 → Sonderumlage 5.220
    assert j[2045].aus_weg_ruecklage == pytest.approx(4_280) and j[2045].sonderumlage == pytest.approx(5_220)
    assert j[2045].weg_ruecklage_ende == pytest.approx(0)
    # keine doppelte Belastung: Gemeinschaftskosten nie aus privater Rücklage, CF-Belastung nur Fehlbeträge
    assert j[2045].aus_privater_ruecklage == 0
    assert j[2045].cashflow_belastung == pytest.approx(5_220)
    assert fp.summe_sonderumlage == pytest.approx(5_220) and fp.summe_eigenmittel == pytest.approx(2_000)
    assert fp.erste_sonderumlage == 2045 and fp.max_belastung_jahr == 2045
    assert fp.summe_mitte == pytest.approx(14_500)


def test_ausreichende_ruecklage_belastet_cashflow_nicht(ass):
    p = objekt()
    p.weg_ruecklage_bestand = 50_000
    p.kaufpreis = 600_000  # private Rücklage 6.000 €/Jahr
    fp = san.fahrplan(p, analyze(p, ass), register(), HEUTE, inflation=0.0)
    assert fp.summe_sonderumlage == 0 and fp.summe_eigenmittel == 0
    assert all(x.cashflow_belastung == 0 for x in fp.jahre) and fp.max_belastung_jahr is None


def test_inflation(ass):
    p = objekt()
    fp = san.fahrplan(p, analyze(p, ass), register(), HEUTE, inflation=0.02)
    dach = next(x for x in fp.massnahmen if x.bauteil == "Dach")
    assert dach.kosten == pytest.approx(9_500 * 1.02**19)  # 2045 − 2026 = 19 Jahre


def test_zustand_und_ueberfaellig():
    b = san.Bauteil(name="Dach")
    assert san.faelligkeit(b, 2000, 2026) == (2045, 45, False)
    assert san.faelligkeit(b.model_copy(update={"zustand": "schlecht"}), 2000, 2026)[0] == 2028
    gut = san.Bauteil(name="Heizung", zustand="gut", letzte_erneuerung=2003)  # 2003 + 22 = 2025 → frühestens 2031
    assert san.faelligkeit(gut, 2000, 2026)[0] == 2031
    alt = san.Bauteil(name="Heizung")  # Band 20–25 → 22 (gerundet); 1960 + 22 → überfällig, nächstes Jahr
    assert san.faelligkeit(alt, 1960, 2026) == (2027, 22, True)


def test_ohne_baujahr_nicht_planbar(ass):
    p = objekt(baujahr=None)
    fp = san.fahrplan(p, analyze(p, ass), register(), HEUTE, inflation=0.0)
    assert [x.bauteil for x in fp.massnahmen] == ["Bäder"]  # nur das Bauteil mit eigener Erneuerung
    assert any(x.startswith("Dach") for x in fp.nicht_planbar)


def test_standardregister_aus_konfiguration(ass):
    reg = san.standard_register()
    namen = {b.name: b.eigentum for b in reg}
    assert namen["Bäder"] == san.SONDER and namen["Dach"] == san.GEMEINSCHAFT
    p = objekt()
    p.weg_ruecklage_bestand = None
    fp = san.fahrplan(p, analyze(p, ass), None, HEUTE)
    assert fp.massnahmen and any("Rücklage unbekannt" in h for h in fp.hinweise)
