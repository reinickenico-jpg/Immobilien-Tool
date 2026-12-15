"""Qualitätssicherung (Prüfauftrag Teil 3, Phase 5): realistische Testfälle und Grenzfälle.

Alle Zahlen sind ausgedacht und anonym. Jeder Fall prüft das Verhalten, auf das sich eine Kaufentscheidung stützt:
Vorzeichen und Richtung der Kennzahlen, keine stillen Nullen und keine Abstürze bei fehlenden Angaben.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from realestate import cockpit as ck
from realestate import finance, standort, verkauf
from realestate.config import default_assumptions
from realestate.models import Assumptions, Financing, Property, RentType, Unit
from realestate.projection import project
from realestate.tax import tax_analysis
from test_cockpit import eingaben


def _rechnen(**kw):  # noqa: ANN003, ANN202
    e = eingaben(**kw)
    return ck.rechnen(ck.rechner_objekt(e), ck.rechner_annahmen(e, default_assumptions()))


def _etw(miete: float | None = 700.0, vermietet: bool | None = True, **kw) -> Property:  # noqa: ANN003
    return Property(
        name="QS-ETW",
        kaufpreis=kw.pop("kaufpreis", 120_000),
        bundesland="Sachsen",
        provision_quote=0.0357,
        baujahr=1995,
        units=[
            Unit(
                bezeichnung="WE 1",
                wohnflaeche=60,
                vermietet=vermietet,
                ist_miete=miete,
                mietart=RentType.KALT,
                hausgeld_nicht_umlagefaehig=80,
                weg_zufuehrung=30,
            )
        ],
        **kw,
    )


def _ass(**fin) -> Assumptions:  # noqa: ANN003
    a = default_assumptions()
    werte = {"finanzierungsmodus": "individuell", "eigenkapital": 30_000, "sollzins": 0.035, "anfangstilgung": 0.02}
    for k, v in {**werte, **fin}.items():
        setattr(a.financing, k, v)
    return a


# --- 1. Vermietete ETW mit positiver Rendite --------------------------------------------------------------------


def test_vermietete_etw_positiver_cashflow():
    r = _rechnen(kaufpreis=100_000, ist_miete=700, eigenkapital=30_000, zins=0.03, renovierung=0)
    assert r.cf_monat is not None and r.cf_monat > 0
    assert r.nettorendite is not None and 0 < r.nettorendite < r.bruttorendite
    assert r.gesamtinvestition == pytest.approx(r.darlehen + r.eigenkapitalbedarf)


# --- 2. Negativer Cashflow ----------------------------------------------------------------------------------------


def test_negativer_cashflow_und_tragbarer_preis_darunter():
    e = eingaben(kaufpreis=250_000, ist_miete=700, renovierung=0)
    prop, ass = ck.rechner_objekt(e), ck.rechner_annahmen(e, default_assumptions())
    r = ck.rechnen(prop, ass)
    assert r.cf_monat < 0 and r.cf_jahr == pytest.approx(r.cf_monat * 12)
    m = ck.max_kaufpreis_kriterien(prop, ass, e.eigenkapital, ziel_cf=0.0)
    assert m.preis is not None and m.preis < e.kaufpreis
    assert ck.rechnen(prop, ass).cf_monat == pytest.approx(r.cf_monat)  # Suche verändert das Objekt nicht


# --- 3. Hoher Sanierungsbedarf ------------------------------------------------------------------------------------


def test_hoher_sanierungsbedarf_wird_aktiviert_nicht_sofort_abgezogen():
    p = _etw(renovierung_sofort=40_000, renovierung_finanziert=True)
    a = _ass()
    t = tax_analysis(p, finance.analyze(p, a), a.tax)
    assert t.renovierung_aktiviert == 40_000 and t.erhaltungsaufwand_sofort == 0
    assert t.steuerwirkung_einmalig == 0
    ohne = finance.analyze(_etw(), a)
    assert finance.analyze(p, a).darlehen == pytest.approx(ohne.darlehen + 40_000)  # mitfinanziert


def test_kleine_renovierung_wirkt_einmalig_nicht_monatlich():
    """Regression: sofort abziehbarer Erhaltungsaufwand floss durch 12 geteilt in den Monats-Cashflow nach Steuern.
    Dadurch sah das Szenario „vorsichtig“ (mit Reparaturpuffer) nach Steuern besser aus als der Basisfall."""
    a = _ass()
    a.tax.methode = "vereinfacht"
    p = _etw(renovierung_sofort=3_000, renovierung_finanziert=False)
    t = tax_analysis(p, finance.analyze(p, a), a.tax)
    t_ohne = tax_analysis(_etw(), finance.analyze(_etw(), a), a.tax)
    assert t.erhaltungsaufwand_sofort == 3_000
    assert t.steuerwirkung_einmalig == pytest.approx(3_000 * a.tax.grenzsteuersatz_vereinfacht)
    assert t.cf_nach_steuern_monat == pytest.approx(t_ohne.cf_nach_steuern_monat)  # aus Eigenkapital bezahlt
    assert any("Einmalige Steuerwirkung" in w for w in t.warnungen)


def test_szenario_vorsichtig_nach_steuern_nicht_besser_als_basis():
    e = eingaben(renovierung=0)
    erg = {x.name: x for x in ck.szenarien(ck.rechner_objekt(e), ck.rechner_annahmen(e, default_assumptions()))}
    assert erg["vorsichtig"].cf_monat < erg["Basis"].cf_monat
    assert erg["vorsichtig"].cf_nach_steuern_monat < erg["Basis"].cf_nach_steuern_monat
    assert erg["vorsichtig"].steuer_einmalig > 0 and erg["Basis"].steuer_einmalig == 0


# --- 4. Sondertilgung ---------------------------------------------------------------------------------------------


def test_sondertilgung_senkt_restschuld_und_zinsen():
    p = _etw()
    ohne = project(p, _ass())["zeilen"]
    mit = project(p, _ass(sondertilgung_pa=2_000))["zeilen"]
    assert mit[9]["restschuld"] < ohne[9]["restschuld"] - 15_000  # ≥ 10 × 2.000 € plus ersparte Zinsen
    assert sum(z["zinsen"] for z in mit[:10]) < sum(z["zinsen"] for z in ohne[:10])


# --- 5. Anschlussfinanzierung mit höherem Zins --------------------------------------------------------------------


def test_hoeherer_anschlusszins_erhoeht_rate_nach_zinsbindung():
    tief = _rechnen(anschlusszins=0.03)
    hoch = _rechnen(anschlusszins=0.07)
    assert tief.restschuld_zinsbindung == pytest.approx(hoch.restschuld_zinsbindung)
    assert hoch.rate_anschluss > tief.rate_anschluss
    assert hoch.cf_nach_zinsbindung_monat < tief.cf_nach_zinsbindung_monat
    assert hoch.cf_monat == pytest.approx(tief.cf_monat)  # bis zum Ende der Zinsbindung unverändert


# --- 6. Leerstand ---------------------------------------------------------------------------------------------------


def test_leerstand_ohne_miete_und_mit_ausfallquote():
    a = _ass()
    leer = finance.analyze(_etw(miete=None, vermietet=False), a)
    assert leer.miete.leere_wohnungen  # erkannt, nicht als 0 € Miete „vermietet“
    voll = finance.analyze(_etw(), a)
    a.operating.mietausfall_quote = 0.10
    mit_ausfall = finance.analyze(_etw(), a)
    assert mit_ausfall.cf_vor_steuern_monat < voll.cf_vor_steuern_monat


# --- 7. Vergleich mehrerer Immobilien -----------------------------------------------------------------------------


def test_vergleich_mehrerer_objekte_bestwert_je_zeile():
    gut, mittel, schlecht = (_rechnen(kaufpreis=k, renovierung=0) for k in (100_000, 150_000, 220_000))
    werte = {
        "CF vor St./M": {"A": gut.cf_monat, "B": mittel.cf_monat, "C": schlecht.cf_monat},
        "Bruttorendite": {"A": gut.bruttorendite, "B": mittel.bruttorendite, "C": None},  # fehlt → zählt nicht
        "Kaufpreis": {"A": 100_000, "B": 150_000, "C": 220_000},
    }
    best = ck.bestwerte(werte)
    assert best == {"CF vor St./M": {"A"}, "Bruttorendite": {"A"}, "Kaufpreis": {"A"}}


# --- 8. Fehlende Standortdaten --------------------------------------------------------------------------------------


def test_fehlende_standortdaten_ergeben_keinen_score():
    s = standort.bewerten(_etw())
    assert s.gesamt is None  # nie 0 Punkte, nur weil nichts abgerufen wurde
    assert s.mikro.score is None


# --- 9. Kaufpreisänderung mit sofortiger Neuberechnung ------------------------------------------------------------


def test_kaufpreisaenderung_rechnet_alle_abhaengigen_werte_neu():
    a = _rechnen(kaufpreis=150_000)
    b = _rechnen(kaufpreis=165_000)
    assert b.gesamtinvestition > a.gesamtinvestition and b.nebenkosten > a.nebenkosten
    assert b.darlehen == pytest.approx(a.darlehen + (b.gesamtinvestition - a.gesamtinvestition))
    assert b.rate > a.rate and b.cf_monat < a.cf_monat
    assert b.bruttorendite < a.bruttorendite


# --- 10. Langfristige Prognose mit Verkauf ------------------------------------------------------------------------


def test_langfristprognose_mit_verkauf():
    p, a = _etw(), _ass()
    a.projection.jahre = 20
    fin = finance.analyze(p, a)
    ex = verkauf.berechnen(p, a, fin)
    assert ex is not None and [v.jahr for v in ex.verkaeufe] == list(range(1, 21))
    v10, v11 = ex.verkaeufe[9], ex.verkaeufe[10]
    assert v10.steuerfrei is False and v11.steuerfrei is True  # steuerfrei erst nach mehr als 10 Jahren
    assert v10.restschuld < fin.darlehen and v10.verkaufskosten > 0
    assert v10.vermoegen == pytest.approx(v10.nettoerloes + v10.kum_cf_nach)


# --- Grenzfälle ---------------------------------------------------------------------------------------------------


def test_grenzfall_ohne_kaufpreis_und_ohne_miete():
    fin = finance.analyze(_etw(miete=None, vermietet=None, kaufpreis=None), _ass())
    assert fin.kosten.gesamt is None and fin.cf_vor_steuern_monat is None
    assert project(_etw(miete=None, vermietet=None), _ass())["zeilen"] == []


def test_grenzfall_null_zins_und_null_eigenkapital():
    r = _rechnen(zins=0.0, eigenkapital=0, renovierung=0)
    assert r.darlehen == pytest.approx(r.gesamtinvestition)
    assert r.rate == pytest.approx(r.darlehen * 0.02 / 12)  # nur Tilgung


def test_grenzfall_ungueltiger_zinssatz_wird_abgelehnt():
    with pytest.raises(ValidationError):
        Assumptions(financing=Financing(sollzins=-0.01))


def test_grenzfall_eigenkapital_hoeher_als_kaufpreis():
    fin = finance.analyze(_etw(kaufpreis=50_000), _ass(eigenkapital=200_000))
    assert fin.darlehen == 0 and fin.rate in (0, None)
    assert fin.cf_vor_steuern_monat is not None and fin.cf_vor_steuern_monat > 0
