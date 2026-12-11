from __future__ import annotations

from realestate import marktwert, report, risiken, swot
from realestate.finance import analyze
from realestate.models import Investitionsmassnahme
from realestate.pipeline import run
from realestate.risiken import GUT, NEUTRAL, SCHLECHT, UNBEKANNT, Punkt
from test_entscheidung import gutes_objekt


def test_swot_ordnet_punkte_zu_und_offenes_ist_keine_schwaeche(ass):
    p = gutes_objekt()
    pts = [
        Punkt("Objekt & Zustand", GUT, "Dach neu"),
        Punkt("Hausgeld", SCHLECHT, "Hausgeld hoch"),
        Punkt("Ort & Lage", GUT, "Bahnhof nah"),
        Punkt("Ort & Lage", SCHLECHT, "Einwohner sinken"),
        Punkt("Ort & Lage", UNBEKANNT, "Live-Abgleich fehlt"),
        Punkt("Rücklagen & WEG", NEUTRAL, "egal"),
    ]
    s = swot.erstellen(pts, p, analyze(p, ass), ass)
    assert s.staerken == ["Dach neu"] and s.schwaechen == ["Hausgeld hoch"]
    assert s.chancen == ["Lage: Bahnhof nah"] and s.risiken == ["Lage: Einwohner sinken"]
    assert s.offen == ["Ort & Lage: Live-Abgleich fehlt"]  # fehlende Daten nie als Risiko


def test_chancen_aus_soll_miete_massnahmen_und_zinsrisiko(ass):
    p = gutes_objekt()
    for u in p.units:
        u.soll_miete = 450
    p.massnahmen = [Investitionsmassnahme(name="Balkon", kosten=10_000, mietsteigerung_monat=80)]
    fin = analyze(p, ass)
    s = swot.erstellen(risiken.bewerten(p, fin, run(p, ass).tax), p, fin, ass, {"max_anschlusszins_cf0": 0.04})
    assert not any("SOLL-Miete" in x for x in s.staerken)  # Potenzial ist keine Stärke, nur einmal als Chance
    text = " ".join(s.chancen)
    assert text.count("SOLL-Miete") == 1
    assert "Mietpotenzial" in text and "Maßnahmenplan: 80 €" in text
    assert any("Zinsänderung" in r for r in s.risiken)
    assert not swot.erstellen([], p, analyze(p, ass), ass, {"max_anschlusszins_cf0": 0.09}).risiken


def test_ausstattung_aufzug_etage_aussenflaeche():
    p = gutes_objekt()
    c = {"etage_ohne_aufzug_ab": 3}
    assert risiken.ausstattung_punkte(p, c) == []  # alles unbekannt → keine Bewertung
    p.units[0].etage, p.aufzug = 4, False
    p.units[1].aussenflaeche, p.units[2].aussenflaeche = "Balkon", "keine"
    pts = risiken.ausstattung_punkte(p, c)
    assert [(x.bewertung, x.kategorie) for x in pts] == [
        (SCHLECHT, "Objekt & Zustand"),
        (GUT, "Mieten & Vermietung"),
        (NEUTRAL, "Mieten & Vermietung"),
    ]
    assert "WE 1" in pts[0].text
    p.aufzug = True
    assert risiken.ausstattung_punkte(p, c)[0].bewertung == GUT


def test_grundstuecksflaeche_aus_stammdaten_fuer_bodenwert(ass):
    p = gutes_objekt()
    p.grundstueck_qm = 600
    e = marktwert.MarktwertEingaben(bodenrichtwert_qm=100)
    mit = marktwert.bewerten(p, analyze(p, ass), e, mea_quote=0.1)
    p.grundstueck_qm = None
    ohne = marktwert.bewerten(p, analyze(p, ass), e, mea_quote=0.1)
    assert mit.bodenwert is not None and ohne.bodenwert is None
    # eigene Angabe im Marktwert hat Vorrang vor den Stammdaten
    p.grundstueck_qm = 600
    e2 = marktwert.MarktwertEingaben(bodenrichtwert_qm=100, grundstueck_qm=300)
    assert marktwert.bewerten(p, analyze(p, ass), e2, mea_quote=0.1).bodenwert < mit.bodenwert


def test_bericht_mit_stammdaten_swot_und_szenarien(ass):
    p = gutes_objekt()
    p.aufzug, p.gesamtetagen, p.grundstueck_qm, p.letzte_modernisierung = True, 4, 800, 2015
    md = report.markdown_report(run(p, ass))
    for teil in ("Letzte Modernisierung | 2015", "4 / ja", "### SWOT", "Ohne Live-Abgleich", "### Szenarien"):
        assert teil in md, teil
    assert "optimistisch" in md and "vorsichtig" in md
    md2 = report.markdown_report(run(p, ass), risiko_punkte=[Punkt("Hausgeld", SCHLECHT, "teuer")])
    assert "- teuer" in md2 and "Ohne Live-Abgleich" not in md2
