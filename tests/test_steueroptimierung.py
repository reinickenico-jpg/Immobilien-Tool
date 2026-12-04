from datetime import date

import pytest

from realestate.finance import analyze
from realestate.models import Property, TaxProfile
from realestate.projection import project
from realestate.steueroptimierung import (
    SteuerEingaben,
    afa_varianten,
    anschaffungsnah,
    einstellungen,
    finanzierungsnebenkosten,
    kaufpreisaufteilung,
    privat_vs_gmbh,
    verlust_verrechnen,
    verlustvortrag_verlauf,
)

CFG = einstellungen()


def test_kaufpreisaufteilung_restwert():
    a = kaufpreisaufteilung(100_000, 110_000, 0, 30_000, 0.80)
    assert a.gebaeudeanteil == pytest.approx(0.70)
    assert a.afa_basis_boden == pytest.approx(77_000)
    assert a.mehr_afa_basis == pytest.approx(77_000 - 88_000)


def test_kaufpreisaufteilung_fehlender_bodenwert_kein_raten():
    a = kaufpreisaufteilung(100_000, 110_000, 0, None, 0.80)
    assert a.gebaeudeanteil is None and a.mehr_afa_basis is None
    assert any("fehlen" in h for h in a.hinweise)
    assert kaufpreisaufteilung(100_000, 110_000, 0, 120_000, 0.8).gebaeudeanteil is None


def test_afa_regulaer_und_rnd():
    p = Property(baujahr=1960)
    v = {x.name.split(" (")[0]: x for x in afa_varianten(p, 100_000, SteuerEingaben(rnd_gutachten_jahre=25), CFG, 10)}
    assert v["Regulär linear"].jahr1 == pytest.approx(2_000)
    rnd = v["Kürzere Restnutzungsdauer"]
    assert rnd.zulaessig and rnd.jahr1 == pytest.approx(4_000) and rnd.summe == pytest.approx(40_000)


def test_rnd_ohne_vorteil_nicht_gerechnet():
    v = afa_varianten(Property(baujahr=1960), 100_000, SteuerEingaben(rnd_gutachten_jahre=60), CFG, 10)
    rnd = next(x for x in v if x.name.startswith("Kürzere"))
    assert not rnd.zulaessig and rnd.summe == 0


def test_degressiv_nur_mit_voraussetzungen():
    p = Property(baujahr=2025)
    nein = afa_varianten(p, 100_000, SteuerEingaben(baubeginn=date(2023, 6, 1), erwerb_im_fertigstellungsjahr=True))
    d = next(x for x in nein if x.name.startswith("Degressiv"))
    assert not d.zulaessig and "außerhalb" in d.voraussetzung
    ja = afa_varianten(
        p, 100_000, SteuerEingaben(baubeginn=date(2024, 3, 1), erwerb_im_fertigstellungsjahr=True), CFG, 3
    )
    d = next(x for x in ja if x.name.startswith("Degressiv"))
    assert d.zulaessig and d.afa_jahre == pytest.approx([5_000, 4_750, 4_512.5])


def test_denkmal_nur_mit_bescheinigung():
    p = Property(baujahr=1900, denkmal=True)
    ohne = afa_varianten(p, 50_000, SteuerEingaben(denkmal_massnahmen=40_000), CFG, 10)
    assert not next(x for x in ohne if x.name.startswith("Denkmal")).zulaessig
    mit = afa_varianten(p, 50_000, SteuerEingaben(denkmal_bescheinigung=True, denkmal_massnahmen=40_000), CFG, 10)
    d = next(x for x in mit if x.name.startswith("Denkmal"))
    # 2,5 % auf 50.000 + 9 % auf 40.000 in den Jahren 1–8, 7 % in 9–10
    assert d.jahr1 == pytest.approx(1_250 + 3_600)
    assert d.afa_jahre[8] == pytest.approx(1_250 + 2_800)


def test_anschaffungsnah_spielraum():
    a = anschaffungsnah(100_000, 5_000, 6_000, CFG)
    assert a.grenze_netto == pytest.approx(15_000) and a.grenze_brutto == pytest.approx(17_850)
    assert a.spielraum_brutto == pytest.approx(6_850) and not a.ueberschritten
    assert anschaffungsnah(100_000, 18_000, None, CFG).ueberschritten
    assert anschaffungsnah(None, 0, None, CFG) is None


def test_verlustvortrag_statt_verfallen():
    # zvE 10.000, Verlust 15.000 → 5.000 vorgetragen, im Folgejahr voll genutzt (unter Sockel)
    zve, vortrag, genutzt = verlust_verrechnen(10_000, -15_000, 0.0, 2026, CFG)
    assert (zve, vortrag, genutzt) == (0.0, 5_000, 0.0)
    zve, vortrag, genutzt = verlust_verrechnen(10_000, 0.0, vortrag, 2027, CFG)
    assert (zve, vortrag, genutzt) == (5_000, 0.0, 5_000)


def test_mindestbesteuerung_ueber_sockel():
    zve, vortrag, genutzt = verlust_verrechnen(2_000_000, 0.0, 3_000_000, 2028, CFG)
    assert genutzt == pytest.approx(1_000_000 + 0.6 * 1_000_000)
    assert zve == pytest.approx(400_000)


def test_verlauf_bringt_mehr_als_ohne_vortrag():
    prof = TaxProfile(jahresbrutto=None, zve_override=20_000, kirchensteuerpflichtig=False)
    rows = verlustvortrag_verlauf([-30_000, 5_000, 5_000], prof, 2026, CFG)
    assert rows[0]["vortrag_ende"] == pytest.approx(10_000)
    assert rows[1]["wirkung_mit_vortrag"] > rows[1]["wirkung_ohne_vortrag"]
    assert verlustvortrag_verlauf([-1], TaxProfile(jahresbrutto=None), 2026) is None


def test_projection_nutzt_verlustvortrag(bockau, ass):
    ass.tax.methode = "progressiv"
    ass.tax.jahresbrutto = None
    ass.tax.zve_override = 500.0  # Verluste übersteigen das zvE → Vortrag entsteht
    rows = project(bockau, ass, analyze(bockau, ass))["zeilen"]
    # Entwicklungstabelle und Verlustvortrags-Rechnung nutzen dieselbe Verrechnung
    ref = verlustvortrag_verlauf([r["steuerergebnis"] for r in rows], ass.tax, rows[0]["kalenderjahr"])
    assert [r["steuerwirkung"] for r in rows] == pytest.approx([x["wirkung_mit_vortrag"] for x in ref])
    assert max(x["vortrag_ende"] for x in ref) > 0


def test_finanzierungsnebenkosten():
    f = finanzierungsnebenkosten(1_000, 0.8, 0.02, 0.4)
    assert f.abzug_jahr1 == 1_000 and f.afa_minderung_jahr == pytest.approx(16)
    assert f.steuervorteil_jahr1 == pytest.approx(393.6)
    assert finanzierungsnebenkosten(None, 0.8, 0.02, 0.4) is None


def test_gmbh_verluste_gefangen_und_verkauf_steuerpflichtig():
    cfg = {
        "gmbh": {
            "koerperschaftsteuer_soli": 0.15825,
            "ausschuettung_abgeltung": 0.26375,
            "kosten_jahr": 0,
            "gruendung": 0,
        }
    }
    v = privat_vs_gmbh([-10_000, 4_000, 4_000], 0.40, gewinn_verkauf=50_000, cfg=cfg)
    assert v.steuer_privat_laufend == pytest.approx(-800)  # Erstattung privat
    assert v.steuer_gmbh_laufend == 0  # Verlust erst vorgetragen
    assert v.steuer_gmbh_verkauf == pytest.approx((50_000 - 2_000) * 0.15825)
    assert v.steuer_privat_verkauf == 0 and v.vorteil_gmbh < 0


def test_gmbh_lohnt_bei_ueberschuessen_thesauriert():
    cfg = {
        "gmbh": {
            "koerperschaftsteuer_soli": 0.15825,
            "ausschuettung_abgeltung": 0.26375,
            "kosten_jahr": 500,
            "gruendung": 0,
        }
    }
    v = privat_vs_gmbh([20_000] * 10, 0.42, cfg=cfg)
    assert v.vorteil_gmbh > 0 and len(v.hinweise) >= 5


def test_texte_deutsch_formatiert():
    """Regression: „30 J, → 3,33%“ und „(Annahme. als …“ durch pauschales replace()."""
    v = afa_varianten(Property(baujahr=1960), 100_000, SteuerEingaben(rnd_gutachten_jahre=30), CFG, 10)
    rnd = next(x for x in v if x.name.startswith("Kürzere"))
    assert rnd.name == "Kürzere Restnutzungsdauer (30 J. → 3,33 %)"
    assert "(Annahme, als" in rnd.hinweis and "1.500 €" in rnd.hinweis
    assert any(x.name == "Degressiv 5 %" for x in v)
