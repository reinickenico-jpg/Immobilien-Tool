"""Cashflow im Mittelpunkt: eindeutige Beschriftung, Aufschlüsselung, Jahresvergleich und Verlaufsdiagramm."""

from __future__ import annotations

import pytest

from realestate import cashflow_fokus as cf
from realestate import charts, verlauf
from realestate.config import load_defaults
from realestate.models import Assumptions, Property, Unit
from realestate.pipeline import run
from realestate.projection import project


def _objekt(**kw) -> Property:  # noqa: ANN003
    werte = dict(
        name="Test",
        adresse="Hauptstr. 1",
        plz="08280",
        ort="Aue",
        bundesland="Sachsen",
        kaufpreis=150_000,
        provision_quote=0.0357,
        units=[Unit(bezeichnung="WE 1", wohnflaeche=60, ist_miete=420, vermietet=True, hausgeld=180)],
    )
    werte.update(kw)
    return Property(**werte)


def _jw(jahr: int, cf_monat: float, miete_monat: float = 600.0, restschuld: float = 100_000.0) -> verlauf.Jahreswert:
    """Synthetisches Jahr: Kosten 100 €/Monat, Rate so, dass der Cashflow aufgeht."""
    miete, kosten = miete_monat * 12, 1200.0
    rate = miete - kosten - cf_monat * 12
    return verlauf.Jahreswert(
        jahr=jahr,
        kalenderjahr=2026 + jahr,
        miete=miete,
        mietausfall=0.0,
        laufende_kosten=kosten,
        zinsen=rate / 2,
        tilgung=rate / 2,
        kreditrate=rate,
        cf_vor_steuern=cf_monat * 12,
        steuerwirkung=0.0,
        cf_nach_steuern=cf_monat * 12,
        kum_cf_vor_steuern=0.0,
        kum_cf_nach_steuern=0.0,
        restschuld=restschuld,
        kum_tilgung=0.0,
        wert=0.0,
        eigenkapital_aufgebaut=0.0,
        prognose=jahr > 1,
    )


def test_kopf_positionen_ergeben_den_cashflow():
    A = run(_objekt(), Assumptions())
    k = cf.cashflow_kopf(A.fin, cf_nach_steuern=-100)
    summe = sum(p.betrag for p in k.positionen if p.betrag is not None)
    assert summe == pytest.approx(A.fin.cf_vor_steuern_monat, abs=0.01)
    assert [p.name for p in k.positionen] == ["Mieteinnahmen", "Laufende Kosten", "Kreditrate"]
    assert k.positionen[0].betrag > 0 and k.positionen[1].betrag < 0 and k.positionen[2].betrag < 0
    assert k.fehlend == []


@pytest.mark.parametrize(
    ("wert", "titel", "art", "satz"),
    [
        (-660.0, "Monatlicher Zuschussbedarf vor Steuern", cf.ZUSCHUSS, "Verlust: Du zahlst jeden Monat 660 €"),
        (120.0, "Monatlicher Überschuss vor Steuern", cf.UEBERSCHUSS, "Gewinn: Dir bleiben jeden Monat 120 €"),
        (0.2, "Monatlicher Cashflow vor Steuern – ausgeglichen", cf.AUSGEGLICHEN, "trägt sich"),
        (None, "Monatlicher Cashflow vor Steuern – nicht berechenbar", cf.UNBEKANNT, "Es fehlen Angaben"),
    ],
)
def test_titel_sagt_ueberschuss_oder_zuschuss(wert, titel, art, satz):
    assert cf.titel(wert) == titel
    assert cf.art(wert) == art
    assert satz in cf.erklaerung(wert)


def test_betrag_mit_vorzeichen_und_fehlt():
    assert cf.betrag(590) == "+590 €"
    assert cf.betrag(-660) == "−660 €"
    assert cf.betrag(0.3) == "0 €"
    assert cf.betrag(None) == "fehlt"
    assert cf.betrag(-153_279, vorzeichen=False) == "−153.279 €"
    assert cf.betrag(153_279, vorzeichen=False) == "153.279 €"


def test_fehlende_werte_werden_benannt_nie_null():
    k = cf.kopf_aus_werten(None, None, None, None, darlehen=None)
    assert k.betrag is None and k.text == "fehlt"
    assert all(p.betrag is None for p in k.positionen)
    assert any("Kaltmiete" in f for f in k.fehlend)
    assert any("Darlehen" in f for f in k.fehlend)
    A = run(_objekt(kaufpreis=None), Assumptions())
    werte = {n.name: n.wert for n in cf.nebenwerte(A.fin, None, 10)}
    assert werte["Nach Steuern"] == "fehlt"
    assert werte["Darlehen"] == "fehlt"


def test_jahr_vergleich_und_kurztext():
    basis = [_jw(j, -634 if j == 10 else -600) for j in range(1, 21)]
    neu = [_jw(j, -542 if j == 10 else -500, miete_monat=650) for j in range(1, 21)]
    zeilen = {z.kennzahl: z for z in cf.jahr_vergleich(basis, neu, 10)}
    assert zeilen["Cashflow vor Steuern"].basis == pytest.approx(-634)
    assert zeilen["Cashflow vor Steuern"].unterschied == pytest.approx(92)
    assert zeilen["Mieteinnahmen"].unterschied == pytest.approx(50)
    assert zeilen["Laufende Kosten"].neu == pytest.approx(-100)  # Ausgaben negativ
    assert zeilen["Restschuld (Jahresende)"].einheit == "€"
    text = cf.verlauf_kurztext(basis, neu, 10, geaendert=True)
    assert text == (
        "Jahr 10: Zuschussbedarf −542 € pro Monat vor Steuern (mit Ausgangsannahme −634 €, Unterschied +92 €)."
    )
    assert "Ausgangsannahme" not in cf.verlauf_kurztext(basis, neu, 10, geaendert=False)
    assert "außerhalb" in cf.verlauf_kurztext(basis, neu, 25, geaendert=True)
    assert cf.jahr_vergleich(basis, neu, 25)[0].unterschied is None


def test_wende_text():
    assert "nicht positiv" in cf.wende_text([_jw(j, -10) for j in range(1, 11)])
    assert "von Anfang an" in cf.wende_text([_jw(j, 10) for j in range(1, 11)])
    werte = [_jw(j, -50 + 10 * j) for j in range(1, 11)]
    assert cf.erstes_positives_jahr(werte) == 5
    assert cf.wende_text(werte) == "Ab Jahr 5 ist der Cashflow vor Steuern erstmals positiv."


def test_abweichungen_und_szenario_titel():
    keine = cf.abweichungen((150_000, 150_000), 0.0, (0.015, 0.015), (0.02, 0.02), (30_000, 30_000))
    assert keine == [] and cf.szenario_titel(keine) == "Erfasste Daten und Standardannahmen"
    abw = cf.abweichungen((150_000, 140_000), -0.1, (0.015, 0.03), (0.02, 0.02), (30_000, 30_000))
    assert [a.name for a in abw] == ["Kaufpreis", "Miete heute", "Mietsteigerung"]
    assert abw[1].jetzt == "−10 %"
    assert cf.szenario_titel(abw) == "Eigene Annahmen (Kaufpreis, Miete heute, Mietsteigerung)"


def test_cashflow_diagramm_nulllinie_und_erstes_positives_jahr():
    neu = [_jw(j, -50 + 10 * j) for j in range(1, 11)]
    basis = [_jw(j, -60 + 10 * j) for j in range(1, 11)]
    fig = charts.cashflow_entwicklung(neu, basis, jahr=10, erstes_positiv=5)
    namen = [t.name for t in fig.data]
    assert namen == ["Überschuss (+)", "Zuschussbedarf (−)", charts.BASIS_NAME]
    # Vorzeichen auch als Text in der Legende, Beträge in €/Monat
    assert fig.data[0].y[4] == pytest.approx(0) and fig.data[1].y[0] == pytest.approx(-40)
    nulllinie = [s for s in fig.layout.shapes if s.y0 == 0 and s.y1 == 0]
    assert nulllinie, "Nulllinie fehlt"
    assert any("ab Jahr 5 positiv" in (a.text or "") for a in fig.layout.annotations)
    assert fig.layout.dragmode is False


def test_gleiche_skala():
    a = charts.cashflow_entwicklung([_jw(j, -100) for j in range(1, 6)])
    b = charts.cashflow_entwicklung([_jw(j, 300) for j in range(1, 6)])
    charts.gleiche_skala([a, b])
    assert tuple(a.layout.yaxis.range) == tuple(b.layout.yaxis.range)
    lo, hi = a.layout.yaxis.range
    assert lo < -100 and hi > 300


def test_miete_entwicklung_mit_ausgangsannahme():
    A = run(_objekt(), Assumptions())
    neu = verlauf.jahreswerte(A.projection["zeilen"], 10)
    fig = charts.miete_entwicklung(neu, neu, jahr=3)
    namen = [t.name for t in fig.data]
    assert "Mieteinnahmen" in namen and f"Mieteinnahmen ({charts.BASIS_NAME})" in namen
    assert fig.data[0].y[0] == pytest.approx(neu[0].miete / 12)


def test_mietsteigerung_veraendert_jahr_10():
    """Aufgabentest im Rechenkern: höhere Mietsteigerung → Jahr 10 besser, Jahr 1 unverändert."""
    prop = _objekt()
    ass = Assumptions()
    basis = verlauf.jahreswerte(project(prop, ass)["zeilen"], 20)
    ass2 = Assumptions()
    ass2.projection.mietsteigerung_pa = ass.projection.mietsteigerung_pa + 0.015
    neu = verlauf.jahreswerte(project(prop, ass2)["zeilen"], 20)
    z = {x.kennzahl: x for x in cf.jahr_vergleich(basis, neu, 10)}
    assert z["Mieteinnahmen"].unterschied > 0
    assert z["Cashflow vor Steuern"].unterschied > 0
    assert cf.jahr_vergleich(basis, neu, 1)[3].unterschied == pytest.approx(0, abs=0.01)


def test_detail_jahr_eingestellt():
    v = load_defaults()["verlauf"]
    assert v["detail_jahr"] in range(1, max(v["horizonte"]) + 1)
