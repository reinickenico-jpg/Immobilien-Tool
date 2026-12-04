from datetime import date

import pytest

from realestate.config import default_assumptions
from realestate.finance import analyze
from realestate.models import Property, RentType, Unit
from realestate.portfolio import Darlehen, PortfolioEingaben, auswerten, kaufwirkung

HEUTE = date(2026, 12, 4)
CFG = {"klumpen_schwelle": 0.5, "fristen_monate": 18, "reserve_monate_min": 6}


def obj(name, preis, miete, ort="Aue", adresse=None, listing=None):
    return Property(
        name=name,
        kaufpreis=preis,
        bundesland="Sachsen",
        provisionsfrei=True,
        ort=ort,
        adresse=adresse,
        plz="08280",
        listing_id=listing,
        baujahr=1990,
        units=[
            Unit(wohnflaeche=60, vermietet=True, ist_miete=miete, mietart=RentType.KALT, hausgeld_nicht_umlagefaehig=40)
        ],
    )


@pytest.fixture
def ass():
    a = default_assumptions()
    a.tax.methode = "vereinfacht"
    return a


def test_globaldarlehen_einmal_gezaehlt(ass):
    objekte = {1: obj("A", 100_000, 500), 2: obj("B", 50_000, 300)}
    d = Darlehen(id="D1", bank="Sparkasse", restschuld=120_000, sollzins=0.04, rate_monat=600, objekte=[1, 2])
    p = auswerten(objekte, ass, PortfolioEingaben(darlehen=[d], liquiditaet=10_000), HEUTE, cfg=CFG)
    assert p.summen["restschuld"] == 120_000 and p.summen["raten_monat"] == 600
    # Zinsen nach Kaufpreis verteilt, Summe = Zinsen des Darlehens
    z = {o.pid: o.zinsen_jahr for o in p.objekte}
    assert z[1] == pytest.approx(3_200) and z[2] == pytest.approx(1_600)
    assert p.summen["objekte"] == 2


def test_doppelte_objekte_und_darlehen_nicht_doppelt(ass):
    objekte = {1: obj("A", 100_000, 500, listing="is24:1"), 2: obj("A Kopie", 100_000, 500, listing="is24:1")}
    d = Darlehen(id="D1", restschuld=80_000, sollzins=0.04, rate_monat=400, objekte=[1])
    p = auswerten(objekte, ass, PortfolioEingaben(darlehen=[d, d]), HEUTE, cfg=CFG)
    assert p.summen["objekte"] == 1 and p.summen["restschuld"] == 80_000
    assert any("Inserats-ID" in h for h in p.hinweise) and any("mehrfach" in h for h in p.hinweise)


def test_kandidat_im_bestand_nicht_doppelt(ass):
    objekte = {1: obj("A", 100_000, 500)}
    d = Darlehen(id="D1", restschuld=80_000, sollzins=0.04, rate_monat=400, objekte=[1])
    k = kaufwirkung(objekte, ass, PortfolioEingaben(darlehen=[d]), (1, objekte[1]), HEUTE, CFG)
    assert k.delta["objekte"] == 0 and k.delta["restschuld"] == 0
    assert any("bereits im Bestand" in h for h in k.mit.hinweise)


def test_kaufwirkung_addiert_modelldarlehen(ass):
    objekte = {1: obj("A", 100_000, 500)}
    d = Darlehen(id="D1", bank="Sparkasse", restschuld=80_000, sollzins=0.04, rate_monat=400, objekte=[1])
    kand = obj("Neu", 60_000, 350, ort="Plauen")
    k = kaufwirkung(objekte, ass, PortfolioEingaben(darlehen=[d]), (None, kand), HEUTE, CFG)
    fin = analyze(kand, ass)
    assert k.delta["objekte"] == 1
    assert k.delta["restschuld"] == pytest.approx((fin.darlehen or 0) + fin.darlehen2)
    assert k.delta["raten_monat"] == pytest.approx(fin.rate)
    # Kandidat allein: CF vor Steuern identisch mit der Einzelanalyse
    assert k.delta["cf_vor_steuern_monat"] == pytest.approx(fin.cf_vor_steuern_monat)


def test_fehlendes_darlehen_nicht_still_null(ass):
    objekte = {1: obj("A", 100_000, 500)}
    p = auswerten(objekte, ass, PortfolioEingaben(), HEUTE, cfg=CFG)
    assert any("kein Darlehen zugeordnet" in h for h in p.hinweise)
    assert any("Liquiditätsreserve nicht erfasst" in h for h in p.hinweise)
    d = Darlehen(id="D1", restschuld=None, sollzins=0.04, rate_monat=400, objekte=[1])
    p = auswerten(objekte, ass, PortfolioEingaben(darlehen=[d]), HEUTE, cfg=CFG)
    assert p.summen["restschuld"] is None and p.objekte[0].zinsen_jahr is None
    assert p.objekte[0].steuerergebnis is None


def test_klumpen_bank_zinsbindung_region_weg(ass):
    objekte = {
        1: obj("A", 100_000, 500, adresse="Hauptstr. 1"),
        2: obj("B", 100_000, 500, adresse="Hauptstraße 1"),
        3: obj("C", 50_000, 300, ort="Plauen", adresse="Markt 3"),
    }
    ds = [
        Darlehen(
            id="D1", bank="Sparkasse", restschuld=90_000, rate_monat=450, zinsbindung_bis=date(2031, 6, 30), objekte=[1]
        ),
        Darlehen(
            id="D2", bank="Sparkasse", restschuld=90_000, rate_monat=450, zinsbindung_bis=date(2031, 9, 30), objekte=[2]
        ),
        Darlehen(
            id="D3", bank="DKB", restschuld=40_000, rate_monat=200, zinsbindung_bis=date(2034, 1, 31), objekte=[3]
        ),
    ]
    objekte[3].plz = "08523"  # Plauen: anderer PLZ-Bereich
    p = auswerten(objekte, ass, PortfolioEingaben(darlehen=ds), HEUTE, cfg=CFG)
    k = {(x.art, x.gruppe): x for x in p.klumpen}
    assert k[("Bank", "Sparkasse")].anteil == pytest.approx(180 / 220) and k[("Bank", "Sparkasse")].kritisch
    assert k[("Zinsbindung", "2031")].kritisch
    region = [x for x in p.klumpen if x.art == "Region"]
    assert region[0].anteil == pytest.approx(0.8) and region[0].kritisch
    weg = [x for x in p.klumpen if x.art == "WEG"]
    assert weg[0].anteil == pytest.approx(0.8)  # „Hauptstr. 1“ = „Hauptstraße 1“


def test_fristen_aus_darlehen_ohne_dubletten(ass):
    objekte = {1: obj("A", 100_000, 500), 2: obj("B", 50_000, 300)}
    d = Darlehen(
        id="D1", bank="Sparkasse", restschuld=1, rate_monat=1, zinsbindung_bis=date(2030, 6, 30), objekte=[1, 2]
    )
    p = auswerten(objekte, ass, PortfolioEingaben(darlehen=[d], kaufdaten={"1": date(2025, 3, 1)}), HEUTE, cfg=CFG)
    texte = [f[2] for f in p.fristen]
    assert "Forward-Darlehen anfragen (ca. 3 Jahre vorher)" in texte  # 30.06.2027 liegt im Fenster
    assert not any(t.startswith("Ende Zinsbindung") for t in texte)  # 2030 außerhalb von 18 Monaten
    # allgemeine Fristen nur einmal, nicht je Objekt
    assert sum(t.startswith("Steuererklärung") for t in texte) <= 1
    assert any("15-%-Frist" in t for t in texte)


def test_gemeinsame_steuer_und_reserve(ass):
    objekte = {1: obj("A", 100_000, 500), 2: obj("B", 50_000, 300)}
    ds = [
        Darlehen(id="D1", restschuld=100_000, sollzins=0.04, rate_monat=500, objekte=[1]),
        Darlehen(id="D2", restschuld=50_000, sollzins=0.04, rate_monat=250, objekte=[2]),
    ]
    p = auswerten(objekte, ass, PortfolioEingaben(darlehen=ds, liquiditaet=1_000), HEUTE, cfg=CFG)
    s = p.summen
    assert s["steuerergebnis"] == pytest.approx(sum(o.steuerergebnis for o in p.objekte))
    assert s["steuerwirkung_jahr"] == pytest.approx(-s["steuerergebnis"] * ass.tax.grenzsteuersatz_vereinfacht)
    assert any("weniger als 6 Monatsraten" in h for h in p.hinweise)


def test_darlehen_aus_tabelle_leere_felder_unbekannt():
    import pandas as pd

    from realestate.portfolio import darlehen_aus_zeilen

    df = pd.DataFrame(
        [
            {
                "Kennung": None,
                "Bank": "DKB",
                "Restschuld €": 50_000.0,
                "Sollzins %": 3.5,
                "Rate €/Monat": None,
                "Zinsbindung bis": pd.Timestamp("2031-06-30"),
                "Objekt-IDs": "3; 5",
            },
            {
                "Kennung": None,
                "Bank": None,
                "Restschuld €": None,
                "Sollzins %": None,
                "Rate €/Monat": None,
                "Zinsbindung bis": pd.NaT,
                "Objekt-IDs": None,
            },
        ]
    )
    (d,) = darlehen_aus_zeilen(df.to_dict("records"))
    assert d.id == "D1" and d.bank == "DKB" and d.sollzins == pytest.approx(0.035)
    assert d.rate_monat is None and d.zinsbindung_bis == date(2031, 6, 30) and d.objekte == [3, 5]


def test_einzelnes_objekt_ist_kein_klumpen(ass):
    """Regression: zwei Objekte in verschiedenen WEGs/Orten zeigten immer einen „Klumpen“ (>50 %)."""
    objekte = {
        1: obj("A", 300_000, 1_500, ort="Chemnitz Gablenz"),
        2: obj("B", 100_000, 500, ort="Chemnitz"),
        3: obj("C", 100_000, 500, ort="Hof"),
    }
    objekte[3].plz = "95028"
    p = auswerten(objekte, ass, PortfolioEingaben(), HEUTE, cfg=CFG)
    assert not [x for x in p.klumpen if x.art == "WEG"]  # keine gemeinsame Adresse → keine WEG-Gruppe
    region = {x.gruppe: x for x in p.klumpen if x.art == "Region"}
    # Stadtteil und Ort mit gleichem PLZ-Bereich bilden eine Gruppe (zwei Objekte → Klumpen)
    g = next(x for name, x in region.items() if name.startswith("PLZ 082"))
    assert g.anteil == pytest.approx(0.8) and g.kritisch
    assert not next(x for name, x in region.items() if name.startswith("PLZ 950")).kritisch

    zwei = auswerten({1: objekte[1], 3: objekte[3]}, ass, PortfolioEingaben(), HEUTE, cfg=CFG)
    assert not any(x.kritisch for x in zwei.klumpen)  # 75 % in einem einzigen Objekt ist kein Klumpen
