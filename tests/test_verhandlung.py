"""Roadmap #16: Verhandlungsassistent – Zielgrenzen unabhängig gerechnet (Kommentare)."""

import pytest

from realestate import verhandlung as vh
from realestate.finance import analyze, break_even_price_closed
from realestate.formatting import eur
from realestate.marktwert import Marktwert, Verfahren
from realestate.models import Property, RentType, Unit
from realestate.weg import WegAuswertung

R = 1061.30


def erfurt() -> Property:
    return Property(
        name="Erfurt Roststraße",
        kaufpreis=238_800,
        bundesland="Thüringen",
        provision_quote=0.0476,
        units=[Unit(bezeichnung=f"WE {i}", vermietet=True, ist_miete=R / 3, mietart=RentType.KALT) for i in (1, 2, 3)],
    )


def band(unten: float, oben: float) -> Marktwert:
    v = Verfahren("Vergleichswert", unten, "berechnet", "Test")
    e = Verfahren("Ertragswert", oben, "berechnet", "Test")
    leer = Verfahren("Sachwert", None, "unbekannt", "")
    return Marktwert(v, e, leer, leer, unten, (unten + oben) / 2, oben, 238_800, "über dem Band", None, None)


def test_rendite_preise_und_erstangebot(ass):
    r = vh.rahmen(erfurt(), ass)
    # 1.061,30 × 12 = 12.735,60 → ÷ 9 % = 141.506,67 · ÷ 10 % = 127.356 · ÷ 11 % = 115.778,18
    assert r.preis_rendite_min == pytest.approx(141_506.67, abs=0.01)
    assert r.preis_rendite_bevorzugt == pytest.approx(127_356)
    # Die Cashflow-Grenze (≈ 82.775 €) liegt weit darunter → sie bestimmt Ziel und Erstangebot (abgerundet 500 €)
    assert r.abbruch_grund.startswith("Cashflow-Grenze")
    assert r.zielpreis == pytest.approx(r.abbruchgrenze)
    assert r.erstangebot == (r.abbruchgrenze // 500) * 500 == 82_500
    assert r.erstangebot <= r.zielpreis <= r.abbruchgrenze


def test_cf_neutral_vor_steuern_geschlossen(ass):
    # Nur proportionale Nebenkosten: c = 5 % GrESt + 2 % Notar + 4,76 % Provision = 11,76 %
    # H = 3 × 60 € (Annahme), M = 3 × 35 €, Mietausfall 3 %, private Rücklage 1 % p. a., i 5,75 %, t 1,5 %
    soll = break_even_price_closed(R, 0.03, 180, 105, 0, 0.1176, 0.0575, 0.015, 0.01)
    assert vh.rahmen(erfurt(), ass).cf_neutral_vor == pytest.approx(soll, abs=1.0)


def test_cf_grenzen_nach_steuern(ass):
    p = erfurt()
    r = vh.rahmen(p, ass, max_eigenzuschuss_monat=150)
    assert vh.cf_nach_steuern(p, ass, r.cf_neutral_nach) == pytest.approx(0, abs=0.05)
    assert vh.cf_nach_steuern(p, ass, r.preis_eigenzuschuss) == pytest.approx(-150, abs=0.05)
    # Bei CF vor Steuern = 0 ist das Steuerergebnis positiv (Tilgung ist nicht abziehbar) → Steuerlast,
    # daher liegt CF-neutral nach Steuern hier UNTER CF-neutral vor Steuern
    assert vh.cf_nach_steuern(p, ass, r.cf_neutral_vor) < 0
    assert r.cf_neutral_nach < r.cf_neutral_vor
    assert r.preis_eigenzuschuss > r.cf_neutral_nach  # mehr Zuschuss erlaubt → höherer Preis tragbar


def test_abbruchgrenze_ist_minimum(ass):
    p = erfurt()
    ohne = vh.rahmen(p, ass)
    assert ohne.abbruchgrenze == pytest.approx(min(ohne.preis_rendite_min, ohne.cf_neutral_nach))
    assert any("Marktwert unbekannt" in h for h in ohne.hinweise)
    mit = vh.rahmen(p, ass, mw=band(60_000, 75_000))
    assert mit.abbruchgrenze == 75_000 and mit.abbruch_grund == "oberer Marktwert"
    assert mit.zielpreis == 75_000  # 10-%-Preis 127.356 liegt über der Abbruchgrenze
    assert mit.erstangebot == 75_000
    assert mit.abstand_abbruch == pytest.approx(238_800 - 75_000)


def test_ohne_miete_keine_grenzen(ass):
    p = erfurt()
    p.units = [Unit(bezeichnung="WE", vermietet=True)]
    r = vh.rahmen(p, ass)
    assert r.preis_rendite_min is None and r.cf_neutral_vor is None and r.erstangebot is None
    assert vh.angebotsentwurf(p, r) is None


def test_belegte_argumente_und_entwurf(ass):
    p = erfurt()
    p.maengel = ["Feuchtigkeit Keller"]
    p.energieklasse = "G"
    w = WegAuswertung.__new__(WegAuswertung)
    w.luecke_gesamt = 8_000
    r = vh.rahmen(p, ass, mw=band(100_000, 120_000), weg_auswertung=w)
    texte = " ".join(a.text for a in r.argumente)
    assert "über dem oberen Marktwert" in texte and "118.800" in texte
    assert "IST-Bruttorendite beträgt nur 5,33 %" in texte
    assert "8.000" in texte and "Feuchtigkeit Keller" in texte and "klasse G" in texte
    assert all(a.beleg for a in r.argumente)
    entwurf = vh.angebotsentwurf(p, r, "31.12.2026")
    assert eur(r.erstangebot, 0) in entwurf
    assert "notarieller Beurkundung" in entwurf


def test_keine_argumente_ohne_daten(ass):
    p = erfurt()
    p.kaufpreis = 120_000  # Rendite 10,6 %
    p.units = [Unit(bezeichnung="WE", vermietet=True, ist_miete=R, mietart=RentType.KALT)]
    r = vh.rahmen(p, ass)
    assert not any("Marktwert" in a.text for a in r.argumente)
    assert not any("Bruttorendite" in a.text for a in r.argumente)
    assert analyze(p, ass).bruttorendite > 0.10
