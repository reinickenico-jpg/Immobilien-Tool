"""Objekt-Dashboard (PR I): sechs Kennzahlen oben, Zusammenfassungen, Diagrammdaten – fehlende Werte nie als 0."""

from __future__ import annotations

import pytest

from realestate import charts, objekt_dashboard
from realestate.formatting import eur
from realestate.models import Assumptions, Property, Unit, UnitType
from realestate.pipeline import run


def _objekt(**kw) -> Property:  # noqa: ANN003
    werte = dict(
        name="Test",
        adresse="Hauptstr. 1",
        plz="08280",
        ort="Aue",
        bundesland="Sachsen",
        kaufpreis=150_000,
        provision_quote=0.0357,
        units=[
            Unit(bezeichnung="WE 1", wohnflaeche=60, ist_miete=420, vermietet=True, hausgeld=180),
            Unit(bezeichnung="WE 2", wohnflaeche=55, ist_miete=390, vermietet=True, hausgeld=170),
        ],
    )
    werte.update(kw)
    return Property(**werte)


@pytest.fixture
def analyse():  # noqa: ANN201
    return run(_objekt(), Assumptions())


def test_sechs_kacheln_in_vorgegebener_reihenfolge(analyse):
    k = objekt_dashboard.kopf_kacheln(analyse)
    assert [x.titel for x in k] == [
        "Objekt",
        "Kaufpreis",
        "Gesamtinvestition",
        "Cashflow / Monat",
        "Nettomietrendite",
        "Eigenkapitalbedarf",
    ]
    assert k[0].wert == "Wohnungspaket · 2 Wohnungen"
    assert k[0].zusatz == "Hauptstr. 1, 08280 Aue"
    assert k[1].wert == eur(150_000, 0)
    assert k[3].ampel == "cf_nach_steuern_monat" and k[4].ampel == "nettorendite_nach_ruecklagen"
    # Kacheln mit Info-Symbol verweisen auf vorhandene Glossar-Einträge
    from realestate import glossar

    assert all(x.glossar in glossar.eintraege() for x in k if x.glossar)


def test_fehlender_kaufpreis_heisst_fehlt_nicht_null():
    A = run(_objekt(kaufpreis=None), Assumptions())
    k = {x.titel: x.wert for x in objekt_dashboard.kopf_kacheln(A)}
    assert k["Kaufpreis"] == "fehlt"
    assert k["Gesamtinvestition"] == "fehlt"
    teile, offen = objekt_dashboard.nebenkosten_teile(A.fin.kosten)
    assert teile == [] and "Grunderwerbsteuer" in offen


def test_objektart():
    assert objekt_dashboard.objektart(_objekt(units=[])) == "Einheiten fehlen"
    eine = _objekt(units=[Unit(bezeichnung="WE", wohnflaeche=50, ist_miete=400)])
    assert objekt_dashboard.objektart(eine) == "Eigentumswohnung · 1 Wohnung"
    mit_stellplatz = _objekt(
        units=[Unit(bezeichnung="WE", wohnflaeche=50), Unit(bezeichnung="SP", typ=UnitType.STELLPLATZ)]
    )
    assert objekt_dashboard.objektart(mit_stellplatz) == "Objekt · 1 Wohnung, 1 weitere Einheit"


def test_nebenkosten_summieren_sich_zu_den_erwerbsnebenkosten(analyse):
    teile, offen = objekt_dashboard.nebenkosten_teile(analyse.fin.kosten)
    assert offen == []
    assert sum(w for _, w in teile) == pytest.approx(analyse.fin.kosten.nebenkosten)
    assert "Maklerprovision" in [n for n, _ in teile]


def test_unbekannte_provision_bleibt_offen():
    A = run(_objekt(provision_quote=None), Assumptions())
    _, offen = objekt_dashboard.nebenkosten_teile(A.fin.kosten)
    assert offen == ["Maklerprovision"]


def test_einnahmen_ausgaben_ergeben_den_cashflow(analyse):
    """Einnahmen minus Ausgaben (inkl. Zins und Tilgung) = CF vor Steuern im ersten Jahr (Rate konstant)."""
    f = analyse.fin
    ein, aus = objekt_dashboard.einnahmen_ausgaben(f)
    assert ein == [("Kaltmiete (IST)", f.miete.R)]
    differenz = sum(w for _, w in ein) - sum(w for _, w in aus if w is not None)
    assert differenz == pytest.approx(f.cf_vor_steuern_monat, abs=1.0)


def test_zusammenfassung_hat_fuenf_themen(analyse):
    z = objekt_dashboard.zusammenfassung(analyse)
    assert list(z) == ["Finanzierung", "Einnahmen & Ausgaben", "Rendite", "Lage", "Risiko"]
    lage = {x.titel: x.wert for x in z["Lage"]}
    assert lage["Hochwasser"] == "nicht abgefragt"  # kein Live-Abgleich → nicht „unauffällig“


def test_diagramme(analyse):
    teile, _ = objekt_dashboard.nebenkosten_teile(analyse.fin.kosten)
    fig = charts.kaufnebenkosten(teile)
    assert list(fig.data[0].labels) == [n for n, _ in teile]
    ein, aus = objekt_dashboard.einnahmen_ausgaben(analyse.fin)
    fig = charts.einnahmen_ausgaben(ein, [(n, w) for n, w in aus if w])
    assert {t.x[0] for t in fig.data} == {"Einnahmen", "Ausgaben"}
    fig = charts.szenarien_cashflow(["a", "b"], [1.0, None], [0.5, -1.0])
    assert len(fig.data) == 2


def test_lage_kachel_zeigt_vergleichswerte_und_stand(analyse):
    """Nutzerfrage: „Was ist der Vergleichswert in der Gegend?“ – Kachel zeigt Zensus, Mietspiegel, Vergleichspreise."""
    from datetime import date

    from realestate.marktwert import ANGEBOT, TRANSAKTION, MarktwertEingaben, Vergleich

    eingaben = MarktwertEingaben(
        mietspiegel_qm=6.0,
        vergleiche=[
            Vergleich(preis_qm=1500, art=ANGEBOT, datum=date(2026, 1, 1)),
            Vergleich(preis_qm=1000, art=TRANSAKTION, datum=date(2026, 1, 1)),
            Vergleich(preis_qm=1200, art=TRANSAKTION, datum=date(2026, 1, 1)),
        ],
    )
    zensus = {"miete_mikro": {"wert": 5.5}, "miete_makro": {"wert": None}}
    v = objekt_dashboard.lage_vergleich(zensus, eingaben, "2026-12-07T21:08:00")
    assert (v.preis_qm, v.preis_art, v.preis_anzahl) == (1100, "Kaufpreise", 2)  # Kaufpreise vor Angeboten
    zeilen = {z.titel: z.wert for z in objekt_dashboard.zusammenfassung(analyse, v)["Lage"]}
    assert zeilen["Live-Abgleich vom"] == "07.12.2026"
    assert "Zensus Umfeld 5,50 €" in zeilen["Vergleich Miete"] and "Mietspiegel 6,00 €" in zeilen["Vergleich Miete"]
    assert "Zensus Region" not in zeilen["Vergleich Miete"]  # fehlender Wert wird nicht als 0 gezeigt
    assert zeilen["Vergleich Preis"].startswith("Median 2 Kaufpreise 1.100 €")
    assert "%" in zeilen["Vergleich Preis"]


def test_lage_kachel_ohne_vergleich(analyse):
    zeilen = {z.titel: z.wert for z in objekt_dashboard.zusammenfassung(analyse)["Lage"]}
    assert zeilen["Live-Abgleich vom"] == "noch nicht abgefragt"
    assert zeilen["Vergleich Miete"] == zeilen["Vergleich Preis"] == "keiner erfasst"


def test_risiken_kurz():
    """Nutzerfrage: „Risiken 2 – aber welche?“ – die Kachel listet sie gekürzt."""
    lang = "A" * 200 + ". Zweiter Satz."
    kurz = objekt_dashboard.risiken_kurz(["Hochwassergebiet. Versicherung prüfen.", lang])
    assert kurz[0] == "Hochwassergebiet"
    assert len(kurz[1]) == objekt_dashboard.RISIKO_KURZ_ZEICHEN and kurz[1].endswith("…")
