import pytest

from realestate.finance import (
    acquisition_costs,
    amortization_schedule,
    analyze,
    break_even_price,
    break_even_price_closed,
    price_table,
    strategic_prices,
    target_price,
)
from realestate.models import Property, RentType, Unit


def simple(price, land, prov=None, frei=False, rent=1000.0, n=2, **kw):
    units = [
        Unit(
            bezeichnung=f"WE {i + 1}",
            vermietet=True,
            ist_miete=rent / n,
            mietart=RentType.KALT,
            hausgeld_nicht_umlagefaehig=60,
            weg_zufuehrung=30,
        )
        for i in range(n)
    ]
    return Property(kaufpreis=price, bundesland=land, provision_quote=prov, provisionsfrei=frei, units=units, **kw)


# --- Abnahmetest 1 ------------------------------------------------------------
def test_bockau_acceptance(bockau, ass):
    r = analyze(bockau, ass)
    assert r.darlehen == pytest.approx(87745.30, abs=0.005)
    assert r.rate == pytest.approx(530.13, abs=0.005)
    assert r.betrieb.H == pytest.approx(120)
    assert r.betrieb.W == pytest.approx(43.85)
    assert r.betrieb.M == pytest.approx(70)
    assert r.betrieb.F == pytest.approx(65.8333, abs=1e-4)
    assert r.cf_vor_steuern_monat == pytest.approx(-291.26, abs=0.01)
    assert r.noi_monat == pytest.approx(348.55, abs=0.01)
    assert r.bruttorendite == pytest.approx(0.077468, abs=1e-6)
    assert r.coc is None  # 0 € Eigenkapital -> nicht definiert, nie unendlich


# --- Abnahmetest 2 ------------------------------------------------------------
def test_marburg_no_110_cap(ass):
    p = simple(330000, "Hessen", frei=True, rent=1720, n=3)
    r = analyze(p, ass)
    assert r.darlehen == pytest.approx(356400.0)
    assert r.finanzierungsquote == pytest.approx(1.08)
    assert r.rate == pytest.approx(2153.25)


# --- Abnahmetest 3 ------------------------------------------------------------
def test_magdeburg_above_110(ass):
    p = simple(399000, "Sachsen-Anhalt", prov=0.0655, rent=2000, n=6)
    r = analyze(p, ass)
    assert r.darlehen == pytest.approx(453064.50)
    assert r.finanzierungsquote == pytest.approx(1.1355)
    assert r.eigenkapital == 0


# --- Abnahmetest 4 ------------------------------------------------------------
def test_minimum_commission(ass):
    p = simple(80000, "Bayern", prov=0.0357, provision_mindestbetrag=3570)
    k = acquisition_costs(p, ass)
    assert k.provision == pytest.approx(3570)
    assert k.provision_status == "mindestbetrag"


def test_unknown_commission_not_zero(ass):
    p = simple(100000, "Sachsen")
    k = acquisition_costs(p, ass)
    assert k.provision is None and k.gesamt is None
    assert any("Provision unbekannt" in w for w in k.warnungen)
    r = analyze(p, ass)
    assert r.darlehen is None and r.cf_vor_steuern_monat is None
    ass.operating.provision_quote_szenario = 0.0357
    k2 = acquisition_costs(p, ass)
    assert k2.provision_status == "szenario" and k2.provision == pytest.approx(3570)


def test_unknown_state(ass):
    p = simple(100000, None, frei=True)
    k = acquisition_costs(p, ass)
    assert k.grest is None and k.gesamt is None


# --- Tilgungsplan -------------------------------------------------------------
def test_zero_interest_schedule():
    rows = amortization_schedule(12000, 0.0, 0.10, 200)
    assert rows[0].zins == 0
    assert rows[0].tilgung == pytest.approx(100)
    assert rows[119].restschuld_ende == pytest.approx(0, abs=1e-6)
    assert rows[130].rate == 0


def test_final_payment_capped():
    rows = amortization_schedule(1000, 0.05, 0.5, 40)
    last = [r for r in rows if r.rate > 0][-1]
    assert last.restschuld_ende == pytest.approx(0, abs=1e-9)
    assert last.tilgung <= last.restschuld_beginn + 1e-9


def test_schedule_interest_first_month():
    rows = amortization_schedule(87745.30, 0.0575, 0.015, 12)
    assert rows[0].zins == pytest.approx(87745.30 * 0.0575 / 12)
    assert rows[0].rate == pytest.approx(530.128, abs=1e-3)


def test_follow_up_rate_change():
    rows = amortization_schedule(100000, 0.04, 0.02, 240, zinsbindung_monate=120, anschlusszins=0.055)
    assert rows[119].zinssatz == 0.04 and rows[120].zinssatz == 0.055
    assert rows[120].rate == pytest.approx(rows[0].rate)  # gleiche Rate beibehalten


def test_follow_up_rate_not_covering_interest():
    # Rate deckt Zins nicht mehr: keine negative Tilgung, Rate = Zins (Warnfall)
    rows = amortization_schedule(100000, 0.04, 0.02, 240, zinsbindung_monate=120, anschlusszins=0.09)
    assert rows[120].tilgung == 0
    assert rows[120].restschuld_ende == pytest.approx(rows[120].restschuld_beginn)


def test_follow_up_new_annuity():
    rows = amortization_schedule(
        100000,
        0.04,
        0.02,
        240,
        zinsbindung_monate=120,
        anschlusszins=0.07,
        anschluss_rate_beibehalten=False,
        anschluss_tilgung=0.03,
    )
    assert rows[120].rate == pytest.approx(rows[119].restschuld_ende * 0.10 / 12)


# --- Kennzahlen / Rücklagen ---------------------------------------------------
def test_reserves_not_double_counted(bockau, ass):
    r = analyze(bockau, ass)
    b = r.betrieb
    # CF = eff - H - M - U - F - A ; W ist in H enthalten und wird nicht zusätzlich abgezogen
    expected = r.effektive_miete - b.H - b.M - b.U - b.F - r.rate
    assert r.cf_vor_steuern_monat == pytest.approx(expected)
    assert r.operativer_ueberschuss_nach_ruecklagen == pytest.approx(r.noi_monat - b.W - b.F)


def test_break_even_rent(bockau, ass):
    r = analyze(bockau, ass)
    b = r.betrieb
    assert r.break_even_miete == pytest.approx((b.H + b.M + b.U + b.F + r.rate) / 0.97)


def test_break_even_price_backcheck(bockau, ass):
    be = break_even_price(bockau, ass)
    assert be is not None and be > 0
    cf = analyze(bockau, ass, price=be).cf_vor_steuern_monat
    assert cf == pytest.approx(0, abs=0.01)


def test_break_even_closed_matches_numeric(bockau, ass):
    r = analyze(bockau, ass)
    b = r.betrieb
    closed = break_even_price_closed(r.miete.R, 0.03, b.H, b.M, b.U, 0.055 + 0.02 + 0.0357, 0.0575, 0.015)
    assert closed == pytest.approx(break_even_price(bockau, ass), abs=1.0)


def test_break_even_with_min_commission(ass):
    p = simple(80000, "Bayern", prov=0.0357, provision_mindestbetrag=3570, rent=700)
    be = break_even_price(p, ass)
    assert be is not None
    assert analyze(p, ass, price=be).cf_vor_steuern_monat == pytest.approx(0, abs=0.01)


def test_break_even_none_when_not_viable(ass):
    p = simple(80000, "Bayern", frei=True, rent=50)
    assert break_even_price(p, ass) is None


def test_target_prices(bockau, ass):
    assert target_price(510, 0.10) == pytest.approx(61200)
    assert target_price(None, 0.1) is None
    rows = price_table(bockau, ass)
    assert [r["bruttorendite"] for r in rows] == [0.07, 0.08, 0.09, 0.10, 0.11, 0.12]
    sp = strategic_prices(bockau, ass)
    assert sp["erstangebot"] <= sp["ziel"] <= sp["obergrenze"]


# --- Fehlende Werte / Sonderfälle -------------------------------------------
def test_missing_rent(ass):
    p = Property(kaufpreis=100000, bundesland="Sachsen", provisionsfrei=True)
    r = analyze(p, ass)
    assert r.miete.R is None
    assert r.bruttorendite is None and r.cf_vor_steuern_monat is None and r.kaufpreisfaktor is None


def test_vacancy_costs(ass):
    p = Property(
        kaufpreis=100000,
        bundesland="Sachsen",
        provisionsfrei=True,
        units=[
            Unit(bezeichnung="A", vermietet=True, ist_miete=500, mietart=RentType.KALT),
            Unit(
                bezeichnung="B", vermietet=False, hausgeld_gesamt=250, hausgeld_nicht_umlagefaehig=90, weg_zufuehrung=40
            ),
        ],
    )
    r = analyze(p, ass)
    assert r.miete.R == 500
    assert r.betrieb.U == pytest.approx(160)
    assert r.miete.leere_wohnungen == 1
    assert r.miete.vermietungsquote == 0.5


def test_unclear_rent_flagged(ass):
    p = Property(
        kaufpreis=100000,
        bundesland="Sachsen",
        provisionsfrei=True,
        units=[Unit(vermietet=True, ist_miete=500, mietart=RentType.UNKLAR)],
    )
    r = analyze(p, ass)
    assert r.miete.status == "angenommen"
    ass.operating.unklare_miete_als_kalt = False
    assert analyze(p, ass).miete.R is None


def test_warm_rent_without_nk_excluded(ass):
    p = Property(
        kaufpreis=100000,
        bundesland="Sachsen",
        provisionsfrei=True,
        units=[
            Unit(vermietet=True, ist_miete=700, mietart=RentType.WARM),
            Unit(vermietet=True, ist_miete=700, mietart=RentType.WARM, nebenkosten_vorauszahlung=150),
        ],
    )
    r = analyze(p, ass)
    assert r.miete.R == pytest.approx(550)


def test_equity_coc(ass):
    p = simple(100000, "Sachsen", frei=True, rent=1000)
    ass.financing.eigenkapital = 20000
    r = analyze(p, ass)
    assert r.darlehen == pytest.approx(107500 - 20000)
    assert r.coc == pytest.approx(r.cf_vor_steuern_monat * 12 / 20000)


def test_default_hausgeld(ass):
    p = Property(
        kaufpreis=100000,
        bundesland="Sachsen",
        provisionsfrei=True,
        units=[
            Unit(vermietet=True, ist_miete=500, mietart=RentType.KALT),
            Unit(vermietet=True, ist_miete=500, mietart=RentType.KALT),
        ],
    )
    r = analyze(p, ass)
    assert r.betrieb.H == 120 and r.betrieb.W == 60 and not r.betrieb.W_bekannt


def test_parking_not_counted_as_flat(ass):
    from realestate.models import UnitType

    p = Property(
        kaufpreis=100000,
        bundesland="Sachsen",
        provisionsfrei=True,
        units=[
            Unit(vermietet=True, ist_miete=500, mietart=RentType.KALT, wohnflaeche=50),
            Unit(typ=UnitType.STELLPLATZ, vermietet=True, ist_miete=40, mietart=RentType.KALT),
        ],
    )
    r = analyze(p, ass)
    assert r.miete.R == 540 and r.miete.R_stellplatz == 40
    assert r.betrieb.M == 35
    assert p.wohnflaeche == 50


# --- Tilgung frei wählbar ----------------------------------------------------
def test_repayment_mode_rate(bockau, ass):
    ass.financing.tilgungsmodus = "rate"
    ass.financing.wunschrate = 600.0
    r = analyze(bockau, ass)
    assert r.rate == pytest.approx(600.0)
    assert r.anfangstilgung == pytest.approx(12 * 600 / 87745.30 - 0.0575)


def test_repayment_mode_rate_below_interest(bockau, ass):
    ass.financing.tilgungsmodus = "rate"
    ass.financing.wunschrate = 100.0
    r = analyze(bockau, ass)
    assert r.anfangstilgung == 0
    assert any("Zinsen" in w for w in r.warnungen)


def test_repayment_mode_term(bockau, ass):
    ass.financing.tilgungsmodus = "laufzeit"
    ass.financing.volltilgung_jahre = 25
    ass.financing.zinsbindung_jahre = 25
    r = analyze(bockau, ass)
    assert r.volltilgung_monat == pytest.approx(300, abs=1)


def test_repayment_mode_term_zero_interest(bockau, ass):
    ass.financing.tilgungsmodus = "laufzeit"
    ass.financing.sollzins = 0.0
    ass.financing.volltilgung_jahre = 20
    r = analyze(bockau, ass)
    assert r.rate == pytest.approx(87745.30 / 240)


def test_zweites_darlehen_ersetzt_teil_des_hauptdarlehens(bockau, ass):
    """Regression (Modell 1.20.0): Ein zweites Darlehen erhöhte die Schulden, ohne Hauptdarlehen oder Eigenkapital
    zu verringern – Schulden + Eigenkapital lagen über dem Kapitalbedarf."""
    from realestate.finance import analyze

    ohne = analyze(bockau, ass)
    a = ass.model_copy(deep=True)
    a.financing.darlehen2_betrag, a.financing.darlehen2_zins, a.financing.darlehen2_tilgung = 20_000, 0.03, 0.02
    mit = analyze(bockau, a)
    assert mit.darlehen == pytest.approx(ohne.darlehen - 20_000)
    assert mit.eigenkapital == pytest.approx(ohne.eigenkapital)
    assert mit.darlehen + mit.darlehen2 + mit.eigenkapital == pytest.approx(mit.gesamtkapitalbedarf)
    assert mit.finanzierungsquote == pytest.approx(ohne.finanzierungsquote)
    # zu hohes zweites Darlehen: Hauptdarlehen 0, Hinweis statt negativer Schuld
    a.financing.darlehen2_betrag = ohne.darlehen + 5_000
    zu_hoch = analyze(bockau, a)
    assert zu_hoch.darlehen == 0
    assert any("Zweites Darlehen ist höher" in w for w in zu_hoch.warnungen)
