"""Zwischenspeicher: gleiche Eingaben → keine neue Rechnung; jede geänderte Eingabe → neue Rechnung."""

from __future__ import annotations

import pytest

from realestate import rechencache
from realestate.config import default_assumptions
from realestate.models import Property, RentType, Unit


@pytest.fixture
def zaehler(monkeypatch):  # noqa: ANN001, ANN201
    rechencache.leeren()
    aufrufe = []
    echt = rechencache.run

    def run(prop, ass, **kw):  # noqa: ANN001, ANN003, ANN202
        aufrufe.append(prop.name)
        return echt(prop, ass, **kw)

    monkeypatch.setattr(rechencache, "run", run)
    yield aufrufe
    rechencache.leeren()


def _objekt(preis: float = 100_000) -> Property:
    return Property(
        name="Test",
        kaufpreis=preis,
        bundesland="Sachsen",
        provisionsfrei=True,
        units=[Unit(wohnflaeche=50, ist_miete=500, mietart=RentType.KALT, vermietet=True)],
    )


def test_gleiche_eingaben_werden_nicht_neu_gerechnet(zaehler):
    ass = default_assumptions()
    a = rechencache.analyse(_objekt(), ass, mit_prognose=False)
    b = rechencache.analyse(_objekt(), default_assumptions(), mit_prognose=False)
    assert a is b
    assert len(zaehler) == 1
    assert rechencache.statistik == {"treffer": 1, "gerechnet": 1}


def test_jede_aenderung_rechnet_neu(zaehler):
    ass = default_assumptions()
    basis = rechencache.analyse(_objekt(), ass, mit_prognose=False)
    teurer = rechencache.analyse(_objekt(110_000), ass, mit_prognose=False)  # Objekt geändert
    ass2 = default_assumptions()
    ass2.financing.sollzins += 0.01
    zins = rechencache.analyse(_objekt(), ass2, mit_prognose=False)  # Annahme geändert
    ass3 = default_assumptions()
    ass3.tax.grenzsteuersatz_vereinfacht = 0.42
    rechencache.analyse(_objekt(), ass3, mit_prognose=False)  # Steuerprofil geändert
    rechencache.analyse(_objekt(), ass, mit_prognose=True)  # anderes Argument
    assert len(zaehler) == 5
    assert teurer.fin.kosten.kaufpreis == 110_000
    assert zins.fin.rate > basis.fin.rate


def test_ergebnis_gleich_wie_ohne_zwischenspeicher(zaehler):
    ass = default_assumptions()
    gemerkt = rechencache.analyse(_objekt(), ass, mit_prognose=False).summary()
    frisch = rechencache.run(_objekt(), ass, mit_prognose=False).summary()
    assert gemerkt == frisch


def test_speicher_ist_begrenzt(zaehler, monkeypatch):
    monkeypatch.setattr(rechencache, "MAX_EINTRAEGE", 3)
    ass = default_assumptions()
    for preis in (100_000, 101_000, 102_000, 103_000):
        rechencache.analyse(_objekt(preis), ass, mit_prognose=False)
    rechencache.analyse(_objekt(100_000), ass, mit_prognose=False)  # ältester wurde verdrängt
    assert len(zaehler) == 5
