"""Entwicklung über die Jahre je Szenario und Investoren-Kennzahlen: Berechnungen, Diagrammdaten und Tabellen
müssen übereinstimmen."""

from __future__ import annotations

import pytest

from realestate import cockpit, objekt_dashboard, verlauf
from realestate.config import default_assumptions, load_defaults
from realestate.pipeline import run
from realestate.projection import project


def test_jahreswerte_gehen_auf(bockau, ass):
    """Miete − laufende Kosten − Kreditrate = Cashflow vor Steuern; Kumulierte und Bestände passen je Jahr."""
    proj = project(bockau, ass)
    werte = verlauf.jahreswerte(proj["zeilen"])
    kum = kum_t = 0.0
    darlehen = run(bockau, ass).fin.darlehen
    for w, r in zip(werte, proj["zeilen"], strict=True):
        assert w.miete - w.laufende_kosten - w.kreditrate == pytest.approx(w.cf_vor_steuern, abs=1e-6)
        assert w.zinsen + w.tilgung == pytest.approx(w.kreditrate)
        assert w.cf_vor_steuern + w.steuerwirkung == pytest.approx(w.cf_nach_steuern)
        kum += w.cf_nach_steuern
        kum_t += w.tilgung
        assert w.kum_cf_nach_steuern == pytest.approx(kum)
        assert w.kum_tilgung == pytest.approx(kum_t)
        assert w.restschuld == pytest.approx(r["restschuld"])
        assert w.eigenkapital_aufgebaut == pytest.approx(w.wert - w.restschuld)
    assert darlehen - werte[-1].kum_tilgung == pytest.approx(werte[-1].restschuld, abs=0.05)
    assert [w.prognose for w in werte[:2]] == [False, True]


def test_zeitraum_waehlbar(bockau, ass):
    for n in load_defaults()["verlauf"]["horizonte"]:
        vs = verlauf.szenario_verlaeufe(bockau, ass, jahre=n)
        assert all(len(v.werte) == n for v in vs)
    lang = verlauf.szenario_verlaeufe(bockau, ass, jahre=40)  # länger als die Prognose-Annahme
    assert all(len(v.werte) == 40 for v in lang)


def test_reihenfolge_und_namen(bockau, ass):
    vs = verlauf.szenario_verlaeufe(bockau, ass, jahre=10)
    assert [v.anzeige for v in vs] == ["Konservativ", "Realistisch", "Optimistisch"]


def test_realistisch_entspricht_der_analyse(bockau, ass):
    """Szenario „Realistisch“ (Basis, ohne Abweichungen) = Prognose der Analyse; Diagramm = Tabelle = Rechnung."""
    a = run(bockau, ass)
    n = 10
    real = next(v for v in verlauf.szenario_verlaeufe(bockau, ass, jahre=n) if v.name == "Basis")
    rows = a.projection["zeilen"][:n]
    assert [w.cf_vor_steuern for w in real.werte] == pytest.approx([r["cf_vor_steuern"] for r in rows])
    assert real.werte[0].cf_vor_steuern / 12 == pytest.approx(a.fin.cf_vor_steuern_monat, abs=1e-6)
    tab = verlauf.tabelle(real.werte)
    assert [z["Restschuld €"] for z in tab] == [w.restschuld for w in real.werte]
    assert tab[0]["Art"].startswith("IST") and tab[1]["Art"] == "Prognose"


def test_szenarien_unterscheiden_sich_in_der_richtung(bockau, ass):
    vs = {v.name: v for v in verlauf.szenario_verlaeufe(bockau, ass, jahre=20)}
    k, r, o = vs["vorsichtig"].werte[-1], vs["Basis"].werte[-1], vs["optimistisch"].werte[-1]
    assert k.kum_cf_nach_steuern < r.kum_cf_nach_steuern < o.kum_cf_nach_steuern
    assert k.wert < r.wert < o.wert


def test_kostensteigerung_je_szenario(bockau, ass):
    specs = cockpit.szenario_specs({"Basis": {"kostensteigerung_pa": 0.05}})
    vs = {v.name: v for v in verlauf.szenario_verlaeufe(bockau, ass, specs, jahre=10)}
    ohne = {v.name: v for v in verlauf.szenario_verlaeufe(bockau, ass, jahre=10)}
    assert vs["Basis"].annahmen["Kostensteigerung p. a."] == 0.05
    assert vs["Basis"].werte[-1].laufende_kosten > ohne["Basis"].werte[-1].laufende_kosten
    assert vs["Basis"].werte[0].laufende_kosten == pytest.approx(ohne["Basis"].werte[0].laufende_kosten)


@pytest.mark.parametrize(
    ("cf", "erstes", "dauerhaft", "text"),
    [
        ([1, 2, 3], 1, 1, "von Anfang an"),
        ([-1, -1, 2, 3], 3, 3, "ab Jahr 3"),
        ([-1, 1, -1, 2], 2, 4, "ab Jahr 2, dauerhaft ab Jahr 4"),
        ([-1, 1, -1], 2, None, "ab Jahr 2, später wieder negativ"),
        ([-1, -2], None, None, "nicht im gewählten Zeitraum"),
    ],
)
def test_cashflow_wende(cf, erstes, dauerhaft, text):
    werte = [
        verlauf.Jahreswert(i + 1, 2026 + i, 0, 0, 0, 0, 0, 0, x, 0, x, 0, 0, 0, 0, 0, 0, i > 0)
        for i, x in enumerate(cf)
    ]
    w = verlauf.cashflow_wende(werte)
    assert (w.erstes_jahr, w.dauerhaft_ab, w.text) == (erstes, dauerhaft, text)


def test_vergleich_trennt_cashflow_und_vermoegen(bockau, ass):
    vs = verlauf.szenario_verlaeufe(bockau, ass, jahre=10)
    zeilen = {z.kennzahl: z for z in verlauf.vergleich(vs)}
    real = next(v for v in vs if v.anzeige == "Realistisch")
    w = real.werte[-1]
    assert zeilen["Getilgt in 10 Jahren"].werte["Realistisch"] == pytest.approx(w.kum_tilgung)
    assert zeilen["Vermögenszuwachs nach 10 Jahren"].werte["Realistisch"] == pytest.approx(
        w.eigenkapital_aufgebaut + w.kum_cf_nach_steuern - real.eigenkapital
    )
    assert set(zeilen["Cashflow vor Steuern positiv"].werte) == {"Konservativ", "Realistisch", "Optimistisch"}


def test_ohne_miete_keine_scheinwerte(bockau, ass):
    for u in bockau.units:
        u.ist_miete = None
    vs = verlauf.szenario_verlaeufe(bockau, ass, jahre=10)
    assert all(v.werte == [] and v.hinweise for v in vs)
    assert all(val is None for z in verlauf.vergleich(vs) for val in z.werte.values())


# --- Investoren-Kennzahlen ----------------------------------------------------------------------------------------


def test_kennzahlen_gehen_auf(bockau):
    a = run(bockau, default_assumptions())
    f = a.fin
    gruppen = objekt_dashboard.investoren_kennzahlen(a)
    alle = {(k.titel, k.zeitraum): k for g in gruppen.values() for k in g}
    miete = alle[("Mieteinnahmen", "€ / Monat · Kaltmiete IST")].wert
    kosten = alle[("Laufende Kosten", "€ / Monat · ohne Kreditrate")].wert
    rate = alle[("Kreditrate", "€ / Monat · Zins + Tilgung")].wert
    cf = alle[("Cashflow vor Steuern", "€ / Monat · vor Steuern")].wert
    assert miete - kosten - rate == pytest.approx(cf)
    assert alle[("Cashflow vor Steuern", "€ / Jahr · vor Steuern")].wert == pytest.approx(cf * 12)
    assert alle[("Eigenkapital", "€ · einmalig")].wert + f.darlehen == pytest.approx(f.gesamtkapitalbedarf)
    # Jahr 1 im Dashboard = Jahr 1 im Szenarioverlauf
    w1 = verlauf.jahreswerte(a.projection["zeilen"], 1)[0]
    assert kosten * 12 == pytest.approx(w1.laufende_kosten)
    assert cf * 12 == pytest.approx(w1.cf_vor_steuern)


def test_kennzahlen_kennzeichnen_zeitraum_steuer_und_herkunft(bockau):
    gruppen = objekt_dashboard.investoren_kennzahlen(run(bockau, default_assumptions()))
    assert list(gruppen) == ["Investition & Finanzierung", "Laufender Cashflow (Jahr 1)", "Rendite & Vermögensaufbau"]
    for k in (k for g in gruppen.values() for k in g):
        assert k.zeitraum and k.grundlage and k.herkunft in {"IST-Daten", "berechnet", "Prognose"}
        if k.titel.startswith("Cashflow"):
            assert ("vor Steuern" in k.zeitraum) != ("nach Steuern" in k.zeitraum)
            assert ("Monat" in k.zeitraum) != ("Jahr" in k.zeitraum)
            assert k.vorzeichen


def test_kennzahlen_fehlende_werte_nie_null(bockau):
    bockau.kaufpreis = None
    gruppen = objekt_dashboard.investoren_kennzahlen(run(bockau, default_assumptions()))
    inv = gruppen["Investition & Finanzierung"][0]
    assert inv.wert is None and inv.text == "fehlt"


# --- Diagramme zeigen exakt die berechneten Werte -------------------------------------------------------------


def _spur(fig, name):
    return next(t for t in fig.data if t.name == name)


def test_diagramme_entsprechen_den_jahreswerten(bockau, ass):
    from realestate import charts

    v = verlauf.szenario_verlaeufe(bockau, ass, jahre=20)[1]
    w = v.werte
    fig = charts.verlauf_einnahmen_kosten(w)
    assert list(_spur(fig, "Mieteinnahmen").y) == [x.miete for x in w]
    assert list(_spur(fig, "Laufende Kosten").y) == [x.laufende_kosten for x in w]
    assert list(_spur(fig, "Kreditrate (Zins + Tilgung)").y) == [x.kreditrate for x in w]
    assert list(_spur(fig, "Mieteinnahmen").x) == list(range(1, 21))

    fig = charts.verlauf_cashflow(w)
    pos, neg = _spur(fig, "Cashflow vor Steuern – positiv"), _spur(fig, "Cashflow vor Steuern – negativ")
    # jedes Jahr steht genau in einer der beiden Balkenreihen, mit dem richtigen Wert
    for i, x in enumerate(w):
        werte_im_jahr = [y for y in (pos.y[i], neg.y[i]) if y is not None]
        assert werte_im_jahr == [x.cf_vor_steuern]
    assert list(_spur(fig, "Cashflow nach Steuern").y) == [x.cf_nach_steuern for x in w]

    fig = charts.verlauf_kumuliert(w)
    assert list(_spur(fig, "kumuliert nach Steuern").y) == [x.kum_cf_nach_steuern for x in w]
    fig = charts.verlauf_finanzierung(w)
    assert list(_spur(fig, "Restschuld").y) == [x.restschuld for x in w]
    assert list(_spur(fig, "bisher getilgt").y) == [x.kum_tilgung for x in w]
    fig = charts.verlauf_zins_tilgung(w)
    assert list(_spur(fig, "Zinsen").y) == [x.zinsen for x in w]
    assert list(_spur(fig, "Tilgung").y) == [x.tilgung for x in w]
    fig = charts.verlauf_vermoegen(w)
    assert list(_spur(fig, "Aufgebautes Eigenkapital").y) == [x.eigenkapital_aufgebaut for x in w]

    # Tabelle unter den Diagrammen zeigt dieselben Zahlen
    tab = verlauf.tabelle(w)
    assert len(tab) == 20


def test_vergleichsdiagramm_je_szenario_eine_linie(bockau, ass):
    from realestate import charts

    vs = verlauf.szenario_verlaeufe(bockau, ass, jahre=10)
    reihen = {v.anzeige: v.werte for v in vs}
    fig = charts.verlauf_vergleich(reihen, "cf_vor_steuern", "CF", "€ / Monat", faktor=1 / 12)
    assert [t.name for t in fig.data] == ["Konservativ", "Realistisch", "Optimistisch"]
    for v in vs:
        assert list(_spur(fig, v.anzeige).y) == pytest.approx([x.cf_vor_steuern / 12 for x in v.werte])
    # Stil: unterscheidbar nicht nur über Farbe (Linienart)
    assert len({t.line.dash for t in fig.data}) == 3


def test_tilgungsstopp_wird_gemeldet(bockau, ass):
    """Regression: Rate beibehalten + hoher Anschlusszins → Rate deckt nur Zinsen, Restschuld bleibt stehen.
    Das darf nicht still als flache Linie erscheinen, sondern muss als Hinweis kommen."""
    specs = cockpit.szenario_specs()
    specs["vorsichtig"] = {**specs["vorsichtig"], "anschlusszins": 0.15}
    ass.financing.anschluss_rate_beibehalten = True
    kons = verlauf.szenario_verlaeufe(bockau, ass, specs, jahre=20)[0]
    zb = ass.financing.zinsbindung_jahre
    stopp = verlauf.tilgungsstopp(kons.werte)
    assert stopp == zb + 1
    assert kons.werte[-1].restschuld == pytest.approx(kons.werte[zb - 1].restschuld)
    assert any(f"Ab Jahr {stopp}" in h for h in kons.hinweise)
    # Realistisch tilgt weiter → kein Hinweis
    real = verlauf.szenario_verlaeufe(bockau, ass, jahre=20)[1]
    assert verlauf.tilgungsstopp(real.werte) is None
    assert not any("deckt die Kreditrate" in h for h in real.hinweise)


def test_sondertilgung_getrennt_vom_laufenden_cashflow(bockau, ass):
    """Regression (Modell 1.20.0): Mit Sondertilgung zeigte die Übersicht −7.922 € Cashflow Jahr 1, die Prognose
    −12.922 €. Jetzt: laufender Cashflow überall ohne Sondertilgung; als Auszahlung zählt sie im kumulierten
    Cashflow, im IRR und im Vermögen."""
    from realestate import objekt_dashboard
    from realestate.verkauf import berechnen

    a = ass.model_copy(deep=True)
    a.financing.sondertilgung_pa = 2_000
    A = run(bockau, a)
    rows = A.projection["zeilen"]
    r1 = rows[0]
    assert r1["sondertilgung"] == pytest.approx(2_000)
    assert A.fin.sondertilgung_jahr1 == pytest.approx(2_000)
    assert A.fin.cf_vor_steuern_monat * 12 == pytest.approx(r1["cf_vor_steuern"])
    assert r1["kapitaldienst"] == pytest.approx(A.fin.rate * 12)
    assert r1["kapitaldienst"] == pytest.approx(r1["zinsen"] + r1["tilgung"] - r1["sondertilgung"])
    kum = 0.0
    for r in rows:
        kum += r["cf_nach_steuern"] - r["sondertilgung"]
        assert r["kum_cf_nach"] == pytest.approx(kum)
    kpis = {k.titel + k.zeitraum: k.wert for ks in objekt_dashboard.investoren_kennzahlen(A).values() for k in ks}
    assert kpis["Cashflow vor Steuern€ / Jahr · vor Steuern"] == pytest.approx(r1["cf_vor_steuern"])
    werte = verlauf.jahreswerte(rows)
    assert werte[0].sondertilgung == pytest.approx(2_000)
    assert werte[0].miete - werte[0].laufende_kosten - werte[0].kreditrate == pytest.approx(werte[0].cf_vor_steuern)
    # Sondertilgung ist eigenes Geld: der Anleger zahlt sie, der IRR darf dadurch nicht „gratis“ steigen
    ohne = berechnen(bockau, ass, run(bockau, ass).fin)
    mit = berechnen(bockau, a, A.fin, zeilen=rows)
    assert ohne is not None and mit is not None
    v_ohne, v_mit = ohne.verkaeufe[9], mit.verkaeufe[9]
    assert v_mit.kum_cf_nach == pytest.approx(sum(r["cf_nach_steuern"] - r["sondertilgung"] for r in rows[:10]))
    assert v_mit.restschuld < v_ohne.restschuld


def test_nettomietrendite_nenner_und_renovierungshinweis(bockau, ass):
    """Nettomietrendite nach Spezifikation: ÷ Kaufpreis inkl. Nebenkosten (K); bei Renovierung zusätzlich der Wert
    mit Renovierung im Nenner als Hinweis (vorher hieß es fälschlich „÷ Investitionskosten“)."""
    p = bockau.model_copy(deep=True)
    p.renovierung_sofort = 10_000
    A = run(p, ass)
    f = A.fin
    assert f.nettorendite_nach_ruecklagen == pytest.approx(
        f.operativer_ueberschuss_nach_ruecklagen * 12 / f.kosten.gesamt
    )
    k = next(
        k for ks in objekt_dashboard.investoren_kennzahlen(A).values() for k in ks if k.titel == "Nettomietrendite"
    )
    assert "Kaufpreis inkl. Nebenkosten" in k.grundlage and "mit Renovierung" in k.grundlage
    ohne = next(
        k
        for ks in objekt_dashboard.investoren_kennzahlen(run(bockau, ass)).values()
        for k in ks
        if k.titel == "Nettomietrendite"
    )
    assert "mit Renovierung" not in ohne.grundlage
