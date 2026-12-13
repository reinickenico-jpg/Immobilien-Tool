"""Roadmap #8: Datenqualität und Abnahme historischer Objekte mit unabhängig berechneten Sollwerten.

Die Sollwerte sind von Hand nach der Spezifikation gerechnet (Kommentare), nicht aus dem Tool übernommen.
Originalinserate der historischen Objekte liegen nicht vor – die Eingaben stammen aus den historischen
Vergleichsdaten der Spezifikation (nicht erneut verifiziert).
"""

import pytest

from realestate import datenqualitaet as dq
from realestate.config import default_assumptions
from realestate.finance import analyze, break_even_price
from realestate.models import Property, RentType, SourceEvidence, Status, Unit


def erfurt() -> Property:
    return Property(
        name="Erfurt Roststraße",
        kaufpreis=238_800,
        bundesland="Thüringen",
        provision_quote=0.0476,
        angegebene_wohnflaeche_gesamt=161,
        units=[
            Unit(bezeichnung=f"WE {i}", vermietet=True, ist_miete=1061.30 / 3, mietart=RentType.KALT) for i in (1, 2, 3)
        ],
    )


def hof() -> Property:
    return Property(
        name="Hof",
        kaufpreis=270_000,
        bundesland="Bayern",
        provision_quote=0.0357,
        provision_mindestbetrag=3570,
        angegebene_wohnflaeche_gesamt=98,
        units=[
            Unit(bezeichnung="WE 1", vermietet=True),
            Unit(bezeichnung="WE 2", vermietet=True),
            Unit(bezeichnung="WE 3", vermietet=False),
        ],
    )


def test_abnahme_erfurt(ass):
    # GrESt TH 5 %: 11.940 · Notar 2 %: 4.776 · Provision 4,76 %: 11.366,88 → K = 266.882,88
    # Rate = 266.882,88 × 7,25 % / 12 = 1.612,4174 · Brutto = 12.735,60 / 238.800 = 5,3332 % · Faktor 18,7506
    r = analyze(erfurt(), ass)
    assert r.kosten.grest == pytest.approx(11_940)
    assert r.kosten.provision == pytest.approx(11_366.88)
    assert r.kosten.gesamt == pytest.approx(266_882.88)
    assert r.darlehen == pytest.approx(266_882.88)
    assert r.rate == pytest.approx(1_612.4174, abs=1e-3)
    assert r.bruttorendite == pytest.approx(0.0533317, abs=1e-6)
    assert r.kaufpreisfaktor == pytest.approx(18.7506, abs=1e-3)
    be = break_even_price(erfurt(), ass)
    assert analyze(erfurt(), ass, price=be).cf_vor_steuern_monat == pytest.approx(0, abs=0.01)


def test_abnahme_hof_ohne_miete(ass):
    # GrESt BY 3,5 %: 9.450 · Notar 2 %: 5.400 · Provision 3,57 % = 9.639 (> Mindestprovision 3.570) → K = 294.489
    # Miete unbekannt → keine Rendite, kein Cashflow (nie 0 annehmen)
    p = hof()
    r = analyze(p, ass)
    assert r.kosten.provision == pytest.approx(9_639) and r.kosten.provision_status == "quote"
    assert r.kosten.gesamt == pytest.approx(294_489)
    assert r.miete.R is None and r.bruttorendite is None and r.cf_vor_steuern_monat is None
    assert r.miete.vermietungsquote == pytest.approx(2 / 3)
    q = dq.bewerten(p, r)
    assert not q.entscheidungsreif
    assert any("IST-Kaltmieten" in x for x in q.kritische_luecken)


def test_vollstaendig_belegt(ass):
    p = erfurt()
    p.adresse, p.baujahr, p.energieklasse, p.erbbaurecht, p.weg_ruecklage_bestand = "Roststr. 1", 1910, "D", False, 9000
    for u in p.units:
        u.wohnflaeche = 161 / 3
        u.hausgeld_nicht_umlagefaehig, u.weg_zufuehrung = 70, 30
    q = dq.bewerten(p, analyze(p, ass))
    assert q.quote == pytest.approx(1.0) and q.entscheidungsreif
    assert all(f.status == dq.BELEGT for f in q.felder)


def test_angenommen_und_konflikte(ass):
    p = erfurt()
    p.units[0].mietart = RentType.UNKLAR
    p.evidence["kaufpreis"] = SourceEvidence(feld="kaufpreis", wert="238.800 / 245.000", status=Status.WIDERSPRUECHLICH)
    p.units = [*p.units]
    for u in p.units:
        u.wohnflaeche = 60  # Summe 180 ≠ 161 laut Inserat
    q = dq.bewerten(p, analyze(p, ass))
    status = {f.schluessel: f.status for f in q.felder}
    assert status["mieten"] == dq.ANGENOMMEN
    assert status["kaufpreis"] == dq.WIDERSPRUCH
    assert any("Widersprüchliche Flächen" in k for k in q.konflikte)
    assert any(k.startswith("kaufpreis") for k in q.konflikte)
    assert not q.entscheidungsreif and 0 < q.quote < 1


def test_unbekannte_provision_ist_kritisch(ass):
    p = erfurt()
    p.provision_quote = None
    q = dq.bewerten(p, analyze(p, ass))
    assert any(x.startswith("Provision") for x in q.kritische_luecken)


def test_platzhalter_hinweis(ass):
    p = erfurt()
    p.units[0].notiz = "Gesamtmiete gleichmäßig verteilt (Platzhalter)"
    assert any("Originale fehlen" in h for h in dq.bewerten(p, analyze(p, ass)).hinweise)


def test_werte_aus_unterlagen_zaehlen():
    """Regression: Rücklagenstand und Grundbuch aus hochgeladenen Unterlagen standen weiter als „fehlt“ / „nicht
    geprüft“ in Datenqualität und „Nächster Schritt“ – sie wurden nur in Stärken & Risiken ausgewertet."""
    p = erfurt()
    fin = analyze(p, default_assumptions())
    ohne = {f.schluessel: f for f in dq.bewerten(p, fin).felder}
    assert ohne["ruecklage_bestand"].status == dq.FEHLT and ohne["grundbuch"].status == dq.FEHLT
    kz = {
        "weg_ruecklage_stand": 48_500.0,
        "weg_ruecklage_datum": "2025-12-31",
        "weg_zufuehrung_jahr": 6_000.0,
        "gb_gelesen": True,
    }
    mit = {f.schluessel: f for f in dq.bewerten(p, fin, kz).felder}
    assert mit["ruecklage_bestand"].status == dq.BELEGT
    assert mit["ruecklage_bestand"].detail == "aus Unterlagen: WEG gesamt 48.500 €, Stand 31.12.2025"
    # Zuführung der ganzen WEG wird gezeigt, aber nicht als belegt gezählt (Rechnung braucht den Anteil je Wohnung)
    assert (
        mit["weg_zufuehrung"].status == dq.ANGENOMMEN
        and "6.000 €/Jahr für die ganze WEG" in mit["weg_zufuehrung"].detail
    )
    # Grundbuch gelesen, Art des Eigentums nicht erkannt → nicht mehr „fehlt“, aber auch nicht still „belegt“
    assert mit["grundbuch"].status == dq.ANGENOMMEN and "gelesen" in mit["grundbuch"].detail
    p.erbbaurecht = False
    assert {f.schluessel: f for f in dq.bewerten(p, fin, kz).felder}["grundbuch"].detail == "Volleigentum"
