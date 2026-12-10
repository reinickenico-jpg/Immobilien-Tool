"""Sensitivität: welche Annahme bewegt den Cashflow am stärksten?"""

from __future__ import annotations

from realestate import charts
from realestate.config import default_assumptions, load_defaults
from realestate.models import Property, RentType, Unit
from realestate.stress import _cf, sensitivitaet


def _paket(**kw) -> Property:
    daten = dict(
        name="Paket",
        kaufpreis=79000,
        bundesland="Sachsen",
        provision_quote=0.0357,
        units=[
            Unit(
                bezeichnung=f"WE {i}",
                vermietet=True,
                ist_miete=255,
                mietart=RentType.KALT,
                hausgeld_nicht_umlagefaehig=60,
                weg_zufuehrung=21.925,
            )
            for i in (1, 2)
        ],
    )
    daten.update(kw)
    return Property(**daten)


def test_alle_hebel_nach_spanne_sortiert():
    s = sensitivitaet(_paket(), default_assumptions())
    assert s.kennzahl == "CF nach Steuern"
    assert [h.name for h in s.hebel] == ["Sollzins", "Kaufpreis", "Miete", "Hausgeld", "Mietausfall"]
    spannen = [h.spanne for h in s.hebel]
    assert spannen == sorted(spannen, reverse=True)
    for h in s.hebel:
        assert h.cf_unguenstig < s.basis < h.cf_guenstig, h.name


def test_hebel_rechnen_mit_der_analysefunktion():
    """Ungünstiger Zins = dieselbe Rechnung wie in der Analyse mit erhöhtem Sollzins."""
    p, ass = _paket(), default_assumptions()
    dz = load_defaults()["sensitivitaet"]["sollzins_prozentpunkte"]
    a = ass.model_copy(deep=True)
    a.financing.sollzins += dz
    zins = next(h for h in sensitivitaet(p, ass).hebel if h.name == "Sollzins")
    assert zins.cf_unguenstig == _cf(p, a)["cf_nach"]


def test_groessen_kommen_aus_der_konfiguration():
    p, ass = _paket(), default_assumptions()
    klein = sensitivitaet(p, ass, {"sollzins_prozentpunkte": 0.001})
    gross = sensitivitaet(p, ass, {"sollzins_prozentpunkte": 0.02})
    z = {s: next(h for h in e.hebel if h.name == "Sollzins") for s, e in (("k", klein), ("g", gross))}
    assert z["k"].spanne < z["g"].spanne
    assert z["g"].variation == "± 2 Prozentpunkt(e)"


def test_ohne_miete_keine_sensitivitaet():
    p = _paket()
    for u in p.units:
        u.ist_miete = None
    s = sensitivitaet(p, default_assumptions())
    assert s.basis is None and s.hebel == []


def test_ohne_kaufpreis_keine_sensitivitaet():
    s = sensitivitaet(_paket(kaufpreis=None), default_assumptions())
    assert s.basis is None and s.hebel == []
    assert "nicht berechenbar" in s.hinweise[0]


def test_zins_und_mietausfall_nie_negativ():
    ass = default_assumptions()
    ass.financing.sollzins = 0.002
    ass.operating.mietausfall_quote = 0.0
    s = sensitivitaet(_paket(), ass)
    for h in s.hebel:
        if h.name in ("Sollzins", "Mietausfall"):
            assert h.cf_guenstig is not None and h.cf_unguenstig is not None


def test_tornado_zeigt_abweichung_vom_ausgangswert():
    fig = charts.tornado(["A", "B"], [-300.0, -250.0], [-150.0, -200.0], -225.0, "CF nach Steuern")
    assert list(fig.data[0].x) == [-75.0, -25.0]
    assert list(fig.data[1].x) == [75.0, 25.0]
    assert fig.layout.title.text.startswith("CF nach Steuern")
