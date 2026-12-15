"""Modulübergreifende Konsistenz: Pipeline, Kennzahlen, Investmentrechner (Szenario Basis), Langfristvergleich,
Bericht/Export, Rechen-Zwischenspeicher und Schnittstelle zeigen für dasselbe Objekt dieselben Zahlen – je
Finanzierungsmodus und für mehrere Referenzobjekte."""

from __future__ import annotations

import csv
import io
import json

import pytest

from realestate import api, cockpit, kennzahlen, langfrist, rechencache, verkauf
from realestate.config import default_assumptions
from realestate.models import Property, RentType, Unit
from realestate.pipeline import run
from realestate.report import csv_projection, json_export

MODI = ("kaufpreis", "voll", "individuell")


def _paket() -> Property:
    """Drei Wohnungen, eine leer mit SOLL-Miete, Renovierung nicht finanziert, Provision fest."""
    return Property(
        name="Paket",
        kaufpreis=240_000,
        bundesland="Thüringen",
        provision_quote=0.0357,
        wohnflaeche=180,
        baujahr=1995,
        renovierung_sofort=12_000,
        renovierung_finanziert=False,
        units=[
            Unit(
                bezeichnung="WE 1",
                vermietet=True,
                ist_miete=520,
                soll_miete=560,
                mietart=RentType.KALT,
                hausgeld_nicht_umlagefaehig=70,
                weg_zufuehrung=25,
                wohnflaeche=60,
            ),
            Unit(
                bezeichnung="WE 2",
                vermietet=True,
                ist_miete=480,
                mietart=RentType.KALT,
                hausgeld_nicht_umlagefaehig=70,
                weg_zufuehrung=25,
                wohnflaeche=60,
            ),
            Unit(
                bezeichnung="WE 3",
                vermietet=False,
                soll_miete=500,
                hausgeld_nicht_umlagefaehig=70,
                weg_zufuehrung=25,
                wohnflaeche=60,
            ),
        ],
    )


@pytest.fixture(params=["bockau", "paket"])
def objekt(request, bockau):  # noqa: ANN001
    return bockau if request.param == "bockau" else _paket()


@pytest.mark.parametrize("modus", MODI)
def test_alle_ausgaben_zeigen_dieselben_zahlen(objekt, modus):
    ass = default_assumptions()
    ass.financing.finanzierungsmodus = modus
    ass.financing.eigenkapital = 40_000.0
    a = run(objekt, ass)
    f = a.fin
    rows = a.projection["zeilen"]
    ex = verkauf.berechnen(objekt, ass, f, zeilen=rows)
    liste = {k.name: k.wert for k in kennzahlen.uebersicht(a, rows, ex)}

    # Investmentrechner, Szenario „Basis“ (keine Abweichungen) = Analyse
    basis = next(e for e in cockpit.szenarien(objekt, ass) if e.name == "Basis")
    assert basis.cf_monat == pytest.approx(f.cf_vor_steuern_monat)
    assert basis.darlehen == pytest.approx(f.darlehen)
    assert basis.eigenkapitalbedarf == pytest.approx(f.eigenkapital)
    assert basis.gesamtinvestition == pytest.approx(f.gesamtkapitalbedarf)

    # Langfristvergleich „Basis“ = Meilensteine der Analyse
    lf = next(s for s in langfrist.vergleichen(objekt, ass) if s.name == "Basis")
    assert [asdict_m(m) for m in lf.meilensteine] == [asdict_m(m) for m in kennzahlen.meilensteine(rows, ex)]

    # Export (JSON, CSV) = Rechnung
    exp = json.loads(json_export(a))
    assert exp["ergebnisse"]["finanzen"]["darlehen"] == pytest.approx(f.darlehen)
    assert exp["ergebnisse"]["finanzen"]["eigenkapital"] == pytest.approx(f.eigenkapital)
    assert exp["annahmen"]["financing"]["finanzierungsmodus"] == modus
    assert len(exp["prognose"]) == len(rows)
    assert len(list(csv.DictReader(io.StringIO(csv_projection(a)), delimiter=";"))) == len(rows)

    # Zwischenspeicher = frische Rechnung
    rechencache.leeren()
    assert rechencache.analyse(objekt, ass).fin.cf_vor_steuern_monat == f.cf_vor_steuern_monat

    # Schnittstelle = Oberfläche
    ein = {
        "objekt": json.loads(objekt.model_dump_json()),
        "annahmen": {"financing": {"finanzierungsmodus": modus, "eigenkapital": 40_000.0}},
    }
    erg = api.berechnen(ein)
    assert erg["finanzierung"]["darlehen"] == pytest.approx(f.darlehen)
    assert {k["name"]: k["wert"] for k in erg["kennzahlen"]} == pytest.approx(liste)


def asdict_m(m: kennzahlen.Meilenstein) -> tuple:
    return (m.jahr, round(m.kum_cf_nach_steuern, 6), round(m.restschuld, 6), m.dscr)


def test_neuberechnung_bei_jeder_annahmenaenderung(bockau):
    """Automatische Neuberechnung: jede geänderte Annahme (auch der Modus) ergibt einen neuen Rechenstand."""
    ass = default_assumptions()
    rechencache.leeren()
    vorher = rechencache.analyse(bockau, ass)
    ass2 = ass.model_copy(deep=True)
    ass2.financing.finanzierungsmodus = "voll"
    nachher = rechencache.analyse(bockau, ass2)
    assert rechencache.schluessel(bockau, ass) != rechencache.schluessel(bockau, ass2)
    assert nachher.fin.darlehen > vorher.fin.darlehen
    assert nachher.fin.cf_vor_steuern_monat < vorher.fin.cf_vor_steuern_monat
