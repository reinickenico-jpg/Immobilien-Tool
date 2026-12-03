"""Roadmap #13: Standortbewertung – Abdeckung, Quellen, kein scheinpräziser Mikroscore."""

import pytest

from realestate import marktdaten
from realestate import standort as so
from realestate.models import Property, RentType, Unit


def objekt() -> Property:
    return Property(
        name="Test",
        kaufpreis=150_000,
        bundesland="Sachsen",
        units=[
            Unit(bezeichnung="WE 1", wohnflaeche=35, vermietet=True, ist_miete=400, mietart=RentType.KALT),
            Unit(bezeichnung="WE 2", wohnflaeche=95, vermietet=True, ist_miete=800, mietart=RentType.KALT),
        ],
    )


def poi(anzahl: int, naechste: int | None = None) -> dict:
    return {"bezeichnung": "x", "radius_m": 1000, "anzahl": anzahl, "naechste_m": naechste}


def abgleich(genauigkeit: str | None = "adresse") -> dict:
    return {
        "abgerufen": "2026-12-01T10:00:00",
        "gemeinde": {"name": "Musterstadt", "genauigkeit": genauigkeit},
        "trend_5j": 0.02,  # → 0,8
        "trend_10j": -0.03,  # ≥ −6 % → 0,4
        "umfeld": {
            "haltestelle": poi(2, 150),
            "bahnhof": poi(0),
            "supermarkt": poi(1, 400),
            "schule": poi(0),
            "kita": poi(1, 300),
            "arzt": poi(2, 200),
            "apotheke": poi(0),
        },
        "quellen": ["Wikidata – Einwohnerzahlen (CC0)", "OpenStreetMap Overpass – Umfeld (ODbL)"],
    }


def test_volle_bewertung_mit_genauer_adresse():
    e = so.StandortEingaben(
        laerm="mittel",
        hochwasser="keins",
        marktliquiditaet="hoch",
        bevoelkerungsprognose="stabil",
        neubau_konkurrenz="gering",
        quellen={"hochwasser": "Hochwassergefahrenkarte Sachsen 2026"},
    )
    r = {"arbeitslosenquote_prozent": 5.0, "leerstandsquote_prozent": 7.0, "abgerufen": "2026-11-30"}
    s = so.bewerten(objekt(), abgleich(), r, e)
    # Makro: Bev. 0,8×30 + ALQ 5 % → 0,75×25 + Leerstand 7 % → 0,25×30 + Liquidität 1,0×15 = 65,25 / 100
    assert s.makro.score == pytest.approx(65.25) and s.makro.abdeckung == 1
    # Mikro: ÖPNV 1,0×25 + Versorgung (1/2×0,6 + 2/2×0,4 = 0,7)×20 + Bildung 0,5×15 + Lärm 0,5×20 + HW 1,0×20
    assert s.mikro.score == pytest.approx((25 + 14 + 7.5 + 10 + 20) / 100 * 100)
    # Zukunft: −3 % in 10 J. → 0,4×40 + stabil 0,6×30 + gering 1,0×30 = 64
    assert s.zukunft.score == pytest.approx(64)
    assert s.gesamt == pytest.approx(0.4 * 65.25 + 0.4 * 76.5 + 0.2 * 64)
    hw = next(i for i in s.mikro.indikatoren if i.key == "hochwasser")
    assert hw.quelle == "Hochwassergefahrenkarte Sachsen 2026"
    alq = next(i for i in s.makro.indikatoren if i.key == "arbeitslosenquote")
    assert alq.quelle.startswith("KI-Recherche") and alq.stand == "2026-11-30"


@pytest.mark.parametrize("gen", ["ort", "strasse", None])
def test_ohne_genaue_adresse_kein_mikroscore(gen):
    e = so.StandortEingaben(laerm="gering", hochwasser="keins")  # eigene Angaben allein reichen nicht
    s = so.bewerten(objekt(), abgleich(gen), None, e)
    assert s.mikro.score is None and s.mikro.grund.startswith("kein Mikroscore")
    assert all(i.punkte is None for i in s.mikro.indikatoren if i.key in ("oepnv", "versorgung", "bildung"))
    assert s.gesamt is None
    assert all(z.passung == "Umfeld unbekannt oder ungenau" for z in s.zielgruppen)


def test_ohne_abgleich_nichts_erfunden():
    s = so.bewerten(objekt())
    assert s.makro.score is None and s.mikro.score is None and s.zukunft.score is None and s.gesamt is None
    assert s.makro.abdeckung == 0
    assert all(i.wert == "unbekannt" and i.quelle is None for t in (s.makro, s.zukunft) for i in t.indikatoren)


def test_mindestabdeckung_und_eigene_quote_vor_ki():
    # Nur Bevölkerung (30 %) → unter 50 % Abdeckung → kein Score
    a = abgleich()
    s = so.bewerten(objekt(), a)
    assert s.makro.score is None and s.makro.abdeckung == pytest.approx(0.3)
    e = so.StandortEingaben(arbeitslosenquote=3.0)
    s = so.bewerten(objekt(), a, {"arbeitslosenquote_prozent": 12.0}, e)
    alq = next(i for i in s.makro.indikatoren if i.key == "arbeitslosenquote")
    assert alq.punkte == 1.0 and alq.quelle == "eigene Angabe"
    assert s.makro.abdeckung == pytest.approx(0.55) and s.makro.score is not None


def test_zielgruppen_aus_wohnungsgroessen():
    z = {x.gruppe: x for x in so.bewerten(objekt(), abgleich()).zielgruppen}
    assert z["Singles, Studierende, Pendler"].einheiten == 1
    assert z["Singles, Studierende, Pendler"].passung == "ÖPNV gut erreichbar"
    assert z["Familien"].passung == "Kita oder Schule fehlt im Radius"


def test_genauigkeit_aus_geocoding():
    assert marktdaten.genauigkeit_aus_treffer({"house_number": "5", "road": "A"}, "A 5") == "adresse"
    assert marktdaten.genauigkeit_aus_treffer({"road": "A"}, "A") == "strasse"
    assert marktdaten.genauigkeit_aus_treffer({"road": "A"}, None) == "ort"
    assert marktdaten.genauigkeit_aus_treffer({}, None) == "ort"


def test_abgleich_objekt_wird_akzeptiert():
    a = marktdaten.Abgleich(abgerufen="2026-12-01T10:00:00", gemeinde={"genauigkeit": "koordinaten"}, trend_5j=0.0)
    s = so.bewerten(objekt(), a)
    assert s.genauigkeit == "koordinaten" and s.makro.indikatoren[0].punkte == 0.6
