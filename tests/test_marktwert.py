"""Roadmap #9: Marktwert und Verkehrswert – Sollwerte unabhängig nach den Formeln gerechnet (Kommentare)."""

from datetime import date

import pytest

from realestate import marktwert as mw
from realestate.config import load_defaults
from realestate.finance import analyze
from realestate.models import Property, RentType, Unit

HEUTE = date(2026, 12, 3)


def objekt(baujahr: int | None = 1996) -> Property:
    # 2 Wohnungen à 50 m², je 500 € kalt -> R = 1.000 €/Monat, Rohertrag 12.000 €/Jahr
    return Property(
        name="Test",
        kaufpreis=200_000,
        bundesland="Sachsen",
        provision_quote=0.0357,
        baujahr=baujahr,
        units=[
            Unit(bezeichnung=f"WE {i}", wohnflaeche=50, vermietet=True, ist_miete=500, mietart=RentType.KALT)
            for i in (1, 2)
        ],
    )


def test_fehlende_daten_ergeben_unbekannt(ass):
    p = objekt(baujahr=None)
    p.units = [Unit(bezeichnung="WE", wohnflaeche=50, vermietet=True)]  # Miete unbekannt
    r = mw.bewerten(p, analyze(p, ass), mw.MarktwertEingaben(), HEUTE)
    assert all(v.status == mw.UNBEKANNT and v.wert is None for v in r.verfahren)
    assert r.band_unten is None and r.band_mitte is None and r.band_oben is None
    assert r.position == "unbekannt" and r.abweichung_mitte is None


def test_barwertfaktor_und_restnutzungsdauer():
    # (1 − 1,035^−30) / 0,035 = 18,3920 · RND 80 − (2026 − 1996) = 50, Untergrenze 15
    assert mw.barwertfaktor(0.035, 30) == pytest.approx(18.3920, abs=1e-4)
    assert mw.barwertfaktor(0.0, 10) == 10
    assert mw.restnutzungsdauer(1996, HEUTE) == 50
    assert mw.restnutzungsdauer(1900, HEUTE) == 15


def test_vergleichswert_transaktion_vor_angebot():
    e = mw.MarktwertEingaben(
        vergleiche=[
            mw.Vergleich(preis_qm=2400, art=mw.ANGEBOT, datum=date(2026, 5, 1)),
            mw.Vergleich(preis_qm=1800, art=mw.TRANSAKTION, datum=date(2025, 6, 1)),
            mw.Vergleich(preis_qm=2000, art=mw.TRANSAKTION, datum=date(2026, 1, 1)),
        ]
    )
    # nur Transaktionen: Median (1.800; 2.000) = 1.900 €/m² × 100 m² = 190.000
    v = mw.vergleichswert(e, 100, HEUTE)
    assert v.wert == pytest.approx(190_000)
    assert any("Nur 2 Vergleich" in a for a in v.annahmen)


def test_vergleichswert_nur_angebote_mit_abschlag():
    e = mw.MarktwertEingaben(vergleiche=[mw.Vergleich(preis_qm=x) for x in (2000, 2200, 2600)])
    # Median 2.200 × (1 − 10 %) = 1.980 €/m² × 100 m² = 198.000
    v = mw.vergleichswert(e, 100, HEUTE)
    assert v.wert == pytest.approx(198_000)
    assert any("Angebotspreise" in a for a in v.annahmen)
    assert any("ohne Datum" in a for a in v.annahmen)


def test_ertragswert_mit_und_ohne_bodenwert(ass):
    p = objekt()
    f = analyze(p, ass)
    # Reinertrag 12.000 × 0,75 = 9.000 · RND 50 · p 3,5 %: BWF = (1 − 1,035^−50)/0,035 = 23,4556
    bwf = (1 - 1.035**-50) / 0.035
    ohne = mw.ertragswert(p, f, mw.MarktwertEingaben(), None, HEUTE)
    assert ohne.wert == pytest.approx(9_000 * bwf)
    assert any("Liegenschaftszins" in a for a in ohne.annahmen)
    assert any("Untergrenze" in a for a in ohne.annahmen)
    # Bodenwert 150 €/m² × 80 m² = 12.000, abgezinst mit 1,035^−50
    e = mw.MarktwertEingaben(bodenrichtwert_qm=150, grundstuecksanteil_qm=80)
    mit = mw.ertragswert(p, f, e, mw.bodenwert(e), HEUTE)
    assert mit.wert == pytest.approx(9_000 * bwf + 12_000 * 1.035**-50)


def test_ertragswert_marktmiete_statt_ist(ass):
    p = objekt()
    e = mw.MarktwertEingaben(marktmiete_qm=11.0, liegenschaftszins=0.04)
    # 11 €/m² × 100 m² × 12 = 13.200 · Reinertrag 9.900 · BWF(4 %, 50) = (1 − 1,04^−50)/0,04
    v = mw.ertragswert(p, analyze(p, ass), e, None, HEUTE)
    assert v.wert == pytest.approx(9_900 * (1 - 1.04**-50) / 0.04)
    assert not any("Liegenschaftszins" in a for a in v.annahmen)


def test_sachwert():
    p = objekt()
    e = mw.MarktwertEingaben(
        herstellungskosten_qm=2_500, bodenrichtwert_qm=150, grundstuecksanteil_qm=80, sachwertfaktor=0.9
    )
    # Gebäude 2.500 × 100 × 50/80 = 156.250 + Boden 12.000 = 168.250 × 0,9 = 151.425
    assert mw.sachwert(p, e, mw.bodenwert(e), HEUTE).wert == pytest.approx(151_425)
    assert mw.sachwert(p, mw.MarktwertEingaben(), None, HEUTE).status == mw.UNBEKANNT


def test_dcf(ass):
    p = objekt()
    # Reinertrag 9.000, g 1,5 %, d 5,5 %, 10 Jahre, Exit-Rendite 3,5 % + 0,5 % = 4 %
    erwartet = sum(9_000 * 1.015 ** (t - 1) / 1.055**t for t in range(1, 11))
    erwartet += 9_000 * 1.015**10 / 0.04 / 1.055**10
    assert mw.dcf(p, analyze(p, ass), mw.MarktwertEingaben()).wert == pytest.approx(erwartet)


def test_band_und_position(ass):
    p = objekt()
    e = mw.MarktwertEingaben(
        vergleiche=[mw.Vergleich(preis_qm=1900, art=mw.TRANSAKTION, datum=date(2026, 1, 1))] * 3,
        herstellungskosten_qm=2_500,
        sachwertfaktor=1.0,
        liegenschaftszins=0.035,
    )
    r = mw.bewerten(p, analyze(p, ass), e, HEUTE)
    werte = sorted(v.wert for v in r.verfahren)
    assert r.band_unten == pytest.approx(werte[0]) and r.band_oben == pytest.approx(werte[-1])
    assert r.band_mitte == pytest.approx((werte[1] + werte[2]) / 2)
    assert r.vergleichswert.wert == pytest.approx(190_000)
    erwartete_position = (
        "über dem Band" if 200_000 > werte[-1] else "unter dem Band" if 200_000 < werte[0] else "im Band"
    )
    assert r.position == erwartete_position
    assert r.abweichung_mitte == pytest.approx(200_000 / r.band_mitte - 1)


def test_einzelwert_wird_gekennzeichnet(ass):
    p = objekt()
    p.units = [Unit(bezeichnung="WE", wohnflaeche=100, vermietet=True)]  # Miete unbekannt
    e = mw.MarktwertEingaben(vergleiche=[mw.Vergleich(preis_qm=2000, art=mw.TRANSAKTION)])
    r = mw.bewerten(p, analyze(p, ass), e, HEUTE)
    assert r.band_unten == r.band_oben == pytest.approx(200_000)
    assert any("Einzelwert" in h for h in r.hinweise)


def test_faustwert_verfahren_nicht_im_band(ass):
    # Ohne eigenen Liegenschaftszins beruhen Ertragswert und DCF nur auf Faustwerten -> Wert sichtbar, Band unbekannt
    p = objekt()
    r = mw.bewerten(p, analyze(p, ass), mw.MarktwertEingaben(), HEUTE)
    assert r.ertragswert.wert is not None and not r.ertragswert.im_band
    assert r.dcf.wert is not None and not r.dcf.im_band
    assert r.band_mitte is None and r.position == "unbekannt"
    assert any("Faustwerten" in h for h in r.hinweise)


# --- Belege: Grundstücksfläche × MEA, Grundstücksmarktbericht, Mietspiegel ------------------


def test_grundstuecksanteil_aus_flaeche_und_mea():
    e = mw.MarktwertEingaben(grundstueck_qm=1_200, bodenrichtwert_qm=300)
    # 1.200 m² × 85/1.000 = 102 m²; Bodenwert 102 × 300 = 30.600 €
    anteil, herkunft = mw.grundstuecksanteil(e, 0.085)
    assert anteil == pytest.approx(102)
    assert "MEA" in herkunft
    assert mw.bodenwert(e, 0.085) == pytest.approx(30_600)


def test_grundstuecksanteil_direkt_hat_vorrang():
    e = mw.MarktwertEingaben(grundstueck_qm=1_200, grundstuecksanteil_qm=90, bodenrichtwert_qm=300)
    assert mw.grundstuecksanteil(e, 0.085) == (90, "eingetragen")
    assert mw.bodenwert(e, 0.085) == pytest.approx(27_000)


@pytest.mark.parametrize("mea", [None, 0, 1.5])
def test_grundstuecksanteil_ohne_gueltigen_mea_unbekannt(mea):
    e = mw.MarktwertEingaben(grundstueck_qm=1_200, bodenrichtwert_qm=300)
    assert mw.grundstuecksanteil(e, mea) == (None, "unbekannt")
    assert mw.bodenwert(e, mea) is None


def test_bewerten_nutzt_mea_fuer_bodenwert(ass):
    p = objekt()
    e = mw.MarktwertEingaben(grundstueck_qm=1_000, bodenrichtwert_qm=200, bodenrichtwert_datum=HEUTE)
    ohne = mw.bewerten(p, analyze(p, ass), e, HEUTE)
    mit = mw.bewerten(p, analyze(p, ass), e, HEUTE, mea_quote=0.1)
    assert ohne.bodenwert is None
    assert any("Grundstücksanteil fehlt" in h for h in ohne.hinweise)
    assert mit.bodenwert == pytest.approx(20_000)  # 1.000 × 0,1 × 200
    assert not any("Grundstücksanteil fehlt" in h for h in mit.hinweise)


def test_mea_quote_aus_weg():
    from realestate.weg import WegDaten, mea_quote

    assert mea_quote(WegDaten(mea_objekt=85, mea_gesamt=1000)) == pytest.approx(0.085)
    assert mea_quote(WegDaten(mea_objekt=None)) is None
    assert mea_quote(WegDaten(mea_objekt=1200, mea_gesamt=1000)) is None  # unplausibel


def test_belege_ohne_quelle_oder_stand_geben_hinweis():
    e = mw.MarktwertEingaben(liegenschaftszins=0.03, mietspiegel_qm=6.5)
    h = mw.belege_hinweise(e, HEUTE)
    assert any("Grundstücksmarktbericht" in x for x in h)
    assert any("Mietspiegel" in x for x in h)


def test_belege_vollstaendig_und_aktuell_ohne_hinweis():
    e = mw.MarktwertEingaben(
        liegenschaftszins=0.03,
        gmb_quelle="GMB Leipzig 2025, S. 80",
        gmb_stand=date(2025, 6, 1),
        mietspiegel_qm=6.5,
        mietspiegel_quelle="Mietspiegel Leipzig",
        mietspiegel_stand=date(2025, 1, 1),
    )
    assert mw.belege_hinweise(e, HEUTE) == []


def test_alte_belege_geben_hinweis():
    b = load_defaults()["marktwert"]["belege"]
    e = mw.MarktwertEingaben(
        sachwertfaktor=1.1,
        gmb_quelle="GMB 2020",
        gmb_stand=date(HEUTE.year - b["grundstuecksmarktbericht_max_alter_jahre"] - 1, 1, 1),
        mietspiegel_qm=6.0,
        mietspiegel_quelle="Mietspiegel 2021",
        mietspiegel_stand=date(HEUTE.year - b["mietspiegel_max_alter_jahre"] - 1, 1, 1),
    )
    h = mw.belege_hinweise(e, HEUTE)
    assert len(h) == 2 and all("älter als" in x for x in h)


def test_ohne_belegwerte_keine_hinweise():
    assert mw.belege_hinweise(mw.MarktwertEingaben(), HEUTE) == []


def test_vergleichsmiete_vorschlag_reihenfolge_und_nie_null():
    leer = mw.MarktwertEingaben()
    assert mw.vergleichsmiete_vorschlag(leer) == (None, None)  # nichts bekannt -> keine 0
    assert mw.vergleichsmiete_vorschlag(leer, eigene_median=7.0) == (7.0, "Median der eigenen Vergleichsmieten")
    wert, herkunft = mw.vergleichsmiete_vorschlag(leer, 6.0, 7.0, 9.0)
    assert wert == pytest.approx(6.5) and "KI-Recherche" in herkunft
    assert mw.vergleichsmiete_vorschlag(leer, None, 7.0)[0] == pytest.approx(7.0)
    beleg = mw.MarktwertEingaben(mietspiegel_qm=6.8, mietspiegel_quelle="Mietspiegel Zwickau", mietspiegel_stand=HEUTE)
    wert, herkunft = mw.vergleichsmiete_vorschlag(beleg, 6.0, 7.0, 9.0)
    assert wert == 6.8 and "Mietspiegel Zwickau" in herkunft and "03.12.2026" in herkunft


def test_alte_speicherstaende_bleiben_gueltig():
    alt = {"bodenrichtwert_qm": 250, "grundstuecksanteil_qm": 80, "liegenschaftszins": 0.03}
    e = mw.MarktwertEingaben.model_validate(alt)
    assert e.grundstueck_qm is None and e.mietspiegel_qm is None and e.kappungsgrenze is None
    assert mw.bodenwert(e) == pytest.approx(20_000)


def test_bodenrichtwert_aus_boris_uebernehmen():
    e = mw.MarktwertEingaben(liegenschaftszins=0.03)
    treffer = {"wert_qm": 470.0, "stichtag": "01.01.2024", "jahr": 2024, "quelle": "BORIS Sachsen", "nummer": "123"}
    neu = mw.bodenrichtwert_uebernehmen(e, treffer)
    assert neu is not None
    assert (neu.bodenrichtwert_qm, neu.bodenrichtwert_datum) == (470.0, date(2024, 1, 1))
    assert neu.bodenrichtwert_quelle == "BORIS Sachsen, Zone 123"
    assert neu.liegenschaftszins == 0.03  # übrige Grundlagen bleiben


def test_bodenrichtwert_ohne_zahl_wird_nicht_uebernommen():
    e = mw.MarktwertEingaben(bodenrichtwert_qm=200)
    assert mw.bodenrichtwert_uebernehmen(e, {"wert_qm": None, "wert_text": "bebaut"}) is None


def test_bodenrichtwert_stichtag_aus_jahr_wenn_text_fehlt():
    neu = mw.bodenrichtwert_uebernehmen(mw.MarktwertEingaben(), {"wert_qm": 90, "stichtag": "unklar", "jahr": 2025})
    assert neu is not None and neu.bodenrichtwert_datum == date(2025, 1, 1)
    neu = mw.bodenrichtwert_uebernehmen(mw.MarktwertEingaben(), {"wert_qm": 90})
    assert neu is not None and neu.bodenrichtwert_datum is None
