from datetime import date

import pytest

from realestate import atlas, broker, checklists
from realestate.extract import extract_from_text, listing_id_from_url, parse_de_number
from realestate.finance import analyze
from realestate.models import LeaseType, Property, RentType, Unit
from realestate.pipeline import run
from realestate.projection import irr, project
from realestate.rentcompare import Comparable, comparable_stats, rent_increase_potential
from realestate.report import json_export, markdown_report
from realestate.storage import Storage
from realestate.stress import hausgeld_stress, interest_stress, vacancy_stress
from realestate.validation import energy_class_from_value, validate


def test_contradicting_areas_flagged(ass):
    p = Property(
        kaufpreis=79000,
        bundesland="Sachsen",
        provision_quote=0.0357,
        angegebene_wohnflaeche_gesamt=137.64,
        units=[
            Unit(wohnflaeche=59, vermietet=True, ist_miete=255, mietart=RentType.KALT),
            Unit(wohnflaeche=59, vermietet=True, ist_miete=255, mietart=RentType.KALT),
        ],
    )
    befunde = validate(p, analyze(p, ass))
    assert any("Widersprüchliche Flächen" in b["text"] for b in befunde)


def test_usable_area_not_living_area():
    p = Property(units=[Unit(wohnflaeche=50, nutzflaeche=30)])
    assert p.wohnflaeche == 50


def test_annual_rent_detected(ass):
    p = Property(
        kaufpreis=100000,
        bundesland="Sachsen",
        provisionsfrei=True,
        units=[Unit(wohnflaeche=60, vermietet=True, ist_miete=6000, mietart=RentType.KALT)],
    )
    befunde = validate(p, analyze(p, ass))
    assert any("Jahresmiete" in b["text"] for b in befunde)


def test_energy_class():
    assert energy_class_from_value(120) == "D"
    assert energy_class_from_value(260) == "H"


def test_parse_de_number():
    assert parse_de_number("1.234,56") == 1234.56
    assert parse_de_number("79.000") == 79000
    assert parse_de_number("3,57") == 3.57
    assert parse_de_number("abc") is None


def test_extract_from_text():
    txt = """Kapitalanlage Paket 2 Wohnungen in 08280 Aue, Sachsen
    Kaufpreis: 79.000 €  Wohnfläche ca. 118 m²  Baujahr 1905
    Käuferprovision: 3,57 % inkl. MwSt.  Hausgeld 379,80 €
    Mieteinnahmen (Ist) 510 €  vermietet  Energieeffizienzklasse F  Gas-Zentralheizung"""
    ex = extract_from_text(txt, quelle="test")
    p = ex.property
    assert p.kaufpreis == 79000
    assert p.angegebene_wohnflaeche_gesamt == 118
    assert p.provision_quote == pytest.approx(0.0357)
    assert p.baujahr == 1905 and p.bundesland == "Sachsen" and p.energieklasse == "F"
    # Paket-Gesamtmiete ohne Einzelaufteilung: Gesamtwert merken, aber nicht auf Einheiten raten (PR #7)
    assert p.angegebene_miete_gesamt == pytest.approx(510)
    assert all(u.ist_miete is None for u in p.units)
    assert any("nicht vollständig eindeutig" in h for h in ex.hinweise)
    assert all(u.mietart == RentType.UNKLAR for u in p.units)  # nie still als kalt
    assert p.evidence["kaufpreis"].auszug and p.evidence["kaufpreis"].quelle == "test"


def test_extract_no_invention():
    ex = extract_from_text("Schöne Wohnung, ruhige Lage.")
    assert not ex.erfolgreich and ex.property.kaufpreis is None
    assert ex.property.units[0].ist_miete is None


def test_listing_id():
    assert listing_id_from_url("https://www.immobilienscout24.de/expose/123456789") == "immobilienscout24:123456789"


def test_storage_roundtrip_and_duplicates(tmp_path, bockau, ass):
    db = Storage(tmp_path / "t.sqlite")
    bockau.listing_id = "immobilienscout24:1"
    pid = db.save_property(bockau)
    assert db.save_property(bockau) == pid  # Dublette -> Update
    assert db.load_property(pid).kaufpreis == 79000
    a = run(bockau, ass)
    db.save_analysis(pid, bockau, ass, a.to_dict(), "v1")
    db.save_analysis(pid, bockau, ass, a.to_dict(), "v2")
    assert len(db.list_analyses(pid)) == 2 and len(db.latest_analyses()) == 1
    db.set_check(pid, "vp_miete", True)
    assert db.checklist(pid) == {"vp_miete": True}
    db.kv_set("steuerprofil", {"x": 1})
    assert db.kv_get("steuerprofil") == {"x": 1}


def test_projection_consistency(bockau, ass):
    fin = analyze(bockau, ass)
    pr = project(bockau, ass, fin)
    rows = pr["zeilen"]
    assert len(rows) == ass.projection.jahre
    assert rows[0]["zinsen"] == pytest.approx(fin.zinsen_jahr1)
    assert rows[0]["cf_vor_steuern"] == pytest.approx(fin.cf_vor_steuern_monat * 12, abs=0.05)
    assert rows[9]["restschuld"] == pytest.approx(fin.restschuld_zinsbindung)
    # 0 € EK, aber Zuschüsse aus eigener Tasche (negativer CF): IRR ab der ersten echten Einzahlung definiert
    assert pr["kennzahlen"]["eigenkapitalrendite_irr"] is not None and pr["kennzahlen"]["irr_hinweis"] is None


def test_irr():
    assert irr([-100, 110]) == pytest.approx(0.10, abs=1e-6)
    assert irr([100, 10]) is None


def test_stress_uses_same_function(bockau, ass):
    zs = interest_stress(bockau, ass, [0.0575])
    assert zs[0]["cf_vor"] == pytest.approx(analyze(bockau, ass).cf_vor_steuern_monat)
    hs = hausgeld_stress(bockau, ass)
    assert [h["hausgeld_je_we"] for h in hs] == [40, 60, 80, 100, 150]
    assert hs[0]["cf_vor"] > hs[-1]["cf_vor"]
    vs = vacancy_stress(bockau, ass)
    assert len(vs) == 3 and vs[1]["cf_vor"] < vs[0]["cf_vor"]


def test_rent_increase():
    u = Unit(wohnflaeche=50, vermietet=True, ist_miete=250, mietart=RentType.KALT, mietbeginn=date(2020, 1, 1))
    r = rent_increase_potential(u, 7.0, 0.20, stichtag=date(2026, 1, 1))
    assert r.moegliche_miete == pytest.approx(300)  # Kappung 20 % < Vergleichsmiete 350
    u.vertragsart = LeaseType.INDEX
    assert not rent_increase_potential(u, 7.0).zulaessig


def test_comparable_stats():
    s = comparable_stats(
        [Comparable(quelle="a", flaeche=50, kaltmiete=300), Comparable(quelle="b", flaeche=50, kaltmiete=400)]
    )
    assert s["median"] == pytest.approx(7.0)


def test_report_and_exports(bockau, ass):
    a = run(bockau, ass, lage_punkte={"mikrolage": 15}, lage_begruendung={"mikrolage": "ruhig"})
    md = markdown_report(a)
    for h in [
        "## 1. Kurzfazit",
        "## 3. Erwerbskosten",
        "## 6. Steuern",
        "## 9. Zielpreise",
        "## 10. Stresstests",
        "## 12.",
    ]:
        assert h in md
    assert "nicht definiert" in md  # CoC bei 0 EK
    assert '"app_version"' in json_export(a)


def test_checklists_and_broker():
    items = checklists.all_items()
    assert len(items) > 80 and len({i["id"] for i in items}) == len(items)
    msg = broker.build_message("Test", ["besichtigung", "mieten"], ausfuehrlich=True)
    assert "Mieterliste" in msg and "Besichtigung" in msg


def test_atlas_enrich_csv():
    rows = atlas.from_csv("ort;kaufpreis_qm;miete_qm\nHof;1.200;7,20\n")
    e = atlas.enrich(rows)[0]
    assert e["kaufpreis_qm"] == 1200 and e["bruttorendite"] == pytest.approx(7.2 * 12 / 1200)
    assert e["lat"] is not None  # Ortsmittelpunkt bekannt
