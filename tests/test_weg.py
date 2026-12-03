import pytest

from realestate import weg


def test_abnahme_issue_11():
    """(200.000 − 50.000) × 20 % = 30.000 €"""
    w = weg.WegDaten(
        mea_objekt=200,
        mea_gesamt=1000,
        massnahmen=[
            weg.Massnahme(bezeichnung="Dach", kosten_gesamt=200_000, ruecklage_entnahme=50_000, status="beschlossen")
        ],
    )
    a = weg.auswerten(w)
    assert a.ergebnisse[0].betrag_objekt == pytest.approx(30_000)
    assert a.summe_beschlossen == pytest.approx(30_000)
    assert a.luecke_beschlossen == pytest.approx(30_000)


@pytest.mark.parametrize(
    ("schluessel", "daten", "erwartet"),
    [
        ("Einheiten", {"einheiten_objekt": 2, "einheiten_gesamt": 10}, 0.2),
        ("Fläche", {"flaeche_objekt": 120, "flaeche_gesamt": 800}, 0.15),
        ("Individuell", {}, 0.25),
    ],
)
def test_abweichende_schluessel(schluessel, daten, erwartet):
    m = weg.Massnahme(
        bezeichnung="X",
        kosten_gesamt=100_000,
        schluessel=schluessel,
        anteil_individuell=0.25 if schluessel == "Individuell" else None,
    )
    e = weg.berechne(m, weg.WegDaten(**daten))
    assert e.anteil == pytest.approx(erwartet)
    assert e.betrag_objekt == pytest.approx(100_000 * erwartet)


def test_fehlende_angaben_unbekannt_nicht_null():
    w = weg.WegDaten(mea_objekt=None, massnahmen=[weg.Massnahme(bezeichnung="Fassade", kosten_gesamt=80_000)])
    a = weg.auswerten(w)
    assert a.ergebnisse[0].betrag_objekt is None and a.unbekannt == 1
    assert any("ohne berechenbaren Anteil" in h for h in a.hinweise)
    e = weg.berechne(weg.Massnahme(bezeichnung="?", kosten_gesamt=None), weg.WegDaten(mea_objekt=100))
    assert e.betrag_objekt is None
    assert (
        weg.anteil(weg.Massnahme(bezeichnung="x", schluessel="Individuell", anteil_individuell=1.5), weg.WegDaten())[0]
        is None
    )


def test_luecke_reserve_status_und_kaeufer():
    w = weg.WegDaten(
        mea_objekt=100,
        ruecklage_gesamt=40_000,
        massnahmen=[
            weg.Massnahme(bezeichnung="Dach", kosten_gesamt=120_000, ruecklage_entnahme=20_000, status="beschlossen"),
            weg.Massnahme(bezeichnung="Fenster", kosten_gesamt=50_000, ruecklage_entnahme=30_000, status="geplant"),
            weg.Massnahme(bezeichnung="Altlast", kosten_gesamt=90_000, status="abgelehnt"),
            weg.Massnahme(
                bezeichnung="Verkäufer zahlt", kosten_gesamt=10_000, status="beschlossen", kaeufer_traegt=False
            ),
        ],
    )
    a = weg.auswerten(w, liquiditaetsreserve=5_000)
    assert a.summe_beschlossen == pytest.approx(10_000)  # (120k−20k)×10 %; Verkäufer-Anteil nicht gezählt
    assert a.summe_geplant == pytest.approx(2_000)  # (50k−30k)×10 %; abgelehnt zählt nicht
    assert a.luecke_beschlossen == pytest.approx(5_000) and a.luecke_gesamt == pytest.approx(7_000)
    assert a.ruecklage_rest == pytest.approx(-10_000)  # 40k − (20k + 30k + 0)
    assert any("übersteigen die Erhaltungsrücklage" in h for h in a.hinweise)
    assert any("Kaufvertrag" in h for h in a.hinweise)


def test_vorschlaege_aus_dokumentfunden():
    funde = [
        {
            "kategorie": "Sonderumlage",
            "schwere": 3,
            "betrag": 60000.0,
            "auszug": "Sonderumlage 60.000 €",
            "datei": "p.txt",
        },
        {"kategorie": "Verwalterwechsel", "schwere": 1, "betrag": None, "auszug": "…"},
        {"kategorie": "Sanierung Dach", "schwere": 2, "betrag": None, "auszug": "…"},
    ]
    v = weg.vorschlaege_aus_funden(funde)
    assert len(v) == 1 and v[0].kosten_gesamt == 60000 and v[0].status == "geplant" and "60.000" in v[0].beleg


def test_weg_in_staerken_und_risiken(bockau, ass):
    from realestate import risiken
    from realestate.finance import analyze
    from realestate.tax import tax_analysis

    fin = analyze(bockau, ass)
    w = weg.WegDaten(
        mea_objekt=200,
        massnahmen=[
            weg.Massnahme(bezeichnung="Dach", kosten_gesamt=200_000, ruecklage_entnahme=50_000, status="beschlossen")
        ],
    )
    pts = risiken.bewerten(bockau, fin, tax_analysis(bockau, fin, ass.tax), weg_auswertung=weg.auswerten(w))
    assert any("Beschlossene Sonderumlagen" in p.text and "30.000" in p.text for p in pts)
    assert any("Liquiditätslücke" in p.text for p in pts)
