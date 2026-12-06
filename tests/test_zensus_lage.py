"""Zensus 2022 im Raster: Umrechnung EPSG:3035, Miete/Leerstand im Umkreis, Standortbewertung, Karte, Overpass-Ersatz.

Die Rasterdateien in diesen Tests sind erfunden (wenige Zellen um einen Testpunkt); kein Netzabruf."""

from __future__ import annotations

import io
import zipfile

import pytest

from realestate import charts, marktdaten, standort, zensus
from realestate.models import Property, Unit

# Referenzwerte aus PROJ (EPSG:4326 → EPSG:3035)
REFERENZ = [
    (50.8278, 12.9214, 4526776.8185, 3083694.0763),
    (52.52, 13.4, 4551697.4756, 3273252.4072),
    (50.11, 8.68, 4226574.1198, 3000594.0083),
    (52.0, 10.0, 4321000.0, 3210000.0),
]
LAT, LON = 50.8278, 12.9214


@pytest.mark.parametrize(("lat", "lon", "x", "y"), REFERENZ)
def test_laea_wie_proj_und_zurueck(lat, lon, x, y):
    gx, gy = zensus.laea(lat, lon)
    assert abs(gx - x) < 0.01 and abs(gy - y) < 0.01
    blat, blon = zensus.laea_invers(gx, gy)
    assert abs(blat - lat) < 1e-7 and abs(blon - lon) < 1e-7


def _csv(kopf: str, zeilen: list[str]) -> str:
    return kopf + "\n" + "\n".join(zeilen) + "\n"


def _testdaten(ordner) -> None:  # noqa: ANN001
    """Erfundene Zellen: 100 m um den Testpunkt, 1 km in der Region, eine geheime Zelle („–“)."""
    x, y = zensus.laea(LAT, LON)
    m100 = [
        f"id;{x + 50:.0f};{y + 50:.0f};6,00;100;",
        f"id;{x + 250:.0f};{y + 50:.0f};8,00;300;",  # gewichtet: (6·100 + 8·300)/400 = 7,50
        f"id;{x + 150:.0f};{y + 150:.0f};–;;",  # geheim → fehlt, nicht 0
        f"id;{x + 5000:.0f};{y:.0f};20,00;9;",  # außerhalb 500 m
    ]
    k1 = [f"id;{x + 500:.0f};{y + 500:.0f};5,00;1,000;", f"id;{x + 3500:.0f};{y + 500:.0f};6,00;1,000;"]
    leer1 = [f"id;{x + 500:.0f};{y + 500:.0f};10,00;", f"id;{x + 3500:.0f};{y + 500:.0f};6,00;KLAMMERN"]
    z = ordner / "zensus"
    z.mkdir(parents=True)
    kopf_m = "GITTER_ID;x_mp;y_mp;durchschnMieteQM;AnzahlWohnungen;werterlaeuternde_Zeichen"
    with zipfile.ZipFile(z / zensus.DATEIEN["miete"], "w") as zf:
        zf.writestr("Miete/Zensus2022_Miete_100m-Gitter.csv", _csv(kopf_m, m100))
        zf.writestr("Miete/Zensus2022_Miete_1km-Gitter.csv", _csv(kopf_m, k1))
    with zipfile.ZipFile(z / zensus.DATEIEN["leerstand"], "w") as zf:
        kopf_l = "GITTER_ID;x_mp;y_mp;Leerstandsquote;werterlaeuternde_Zeichen"
        zf.writestr("Zensus2022_Leerstandsquote_1km-Gitter.csv", _csv(kopf_l, leer1))
        zf.writestr("Zensus2022_Leerstandsquote_100m-Gitter.csv", _csv(kopf_l, []))


def test_lagedaten_gewichtet_geheim_fehlt(tmp_path):
    _testdaten(tmp_path)
    lage = zensus.lagedaten(LAT, LON, tmp_path)
    assert lage.miete_mikro.wert == pytest.approx(7.5) and lage.miete_mikro.zellen == 2
    assert lage.miete_mikro.wohnungen == 400 and lage.miete_mikro.gewichtet
    assert lage.miete_makro.wert == pytest.approx(5.5) and lage.miete_makro.wohnungen == 2000  # „1,000“ = 1.000
    assert lage.leerstand_mikro.wert == 10.0 and lage.leerstand_mikro.zellen == 1  # nur die nahe 1-km-Zelle
    assert lage.leerstand_makro.wert == pytest.approx(8.0) and not lage.leerstand_makro.gewichtet
    ohne = zensus.lagedaten(LAT, LON, tmp_path, mit_mikro=False)
    assert ohne.miete_mikro is None and ohne.miete_makro.wert and "Ortsmittelpunkt" in ohne.hinweise[0]


def test_ohne_dateien_nichts_erfunden(tmp_path):
    lage = zensus.lagedaten(LAT, LON, tmp_path)
    assert lage.leer and lage.miete_makro is None
    assert zensus.vorhanden(tmp_path) == {"miete": False, "leerstand": False}


def test_herunterladen_einmal_und_nur_zip(tmp_path):
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w") as zf:
        zf.writestr("a.csv", "x")
    aufrufe = []

    def get(url):  # noqa: ANN001, ANN202
        aufrufe.append(url)
        return puffer.getvalue()

    meldungen = zensus.herunterladen(tmp_path, get)
    assert len(meldungen) == 2 and all(u.startswith(zensus.BASIS) for u in aufrufe)
    assert zensus.herunterladen(tmp_path, get) == [] and len(aufrufe) == 2  # schon da: kein zweiter Abruf
    with pytest.raises(ValueError, match="keine gültige ZIP"):
        zensus.herunterladen(tmp_path / "neu", lambda u: b"<html>Fehlerseite</html>")


def _bewerten(zensus_dict: dict | None, genau: bool = True, eingaben: standort.StandortEingaben | None = None):
    abg = {
        "abgerufen": "2026-12-06T10:00:00",
        "gemeinde": {"genauigkeit": "adresse" if genau else "ort", "lat": LAT, "lon": LON},
        "umfeld": None,
    }
    prop = Property(units=[Unit(bezeichnung="WE 1", wohnflaeche=60)])
    return standort.bewerten(
        prop, abg, {"leerstandsquote_prozent": 3.0, "abgerufen": "2026-12-01"}, eingaben, zensus_dict
    )


def test_standort_nutzt_zensus_vor_ki_eigene_vor_zensus(tmp_path):
    _testdaten(tmp_path)
    z = zensus.lagedaten(LAT, LON, tmp_path).als_dict()
    s = _bewerten(z)
    leer = next(i for i in s.makro.indikatoren if i.key == "leerstandsquote")
    assert leer.wert == "8,0 %" and leer.quelle.startswith("Zensus 2022") and leer.stand == "2022-05-15"
    miet = next(i for i in s.mikro.indikatoren if i.key == "mietniveau")
    assert "7,50 €/m²" in miet.wert and "5,50 €/m²" in miet.wert and miet.punkte == 1.0  # 136 % der Region
    umf = next(i for i in s.mikro.indikatoren if i.key == "leerstand_umfeld")
    assert umf.punkte is not None and "10,0 %" in umf.wert
    assert any("Zensus 2022" in q for q in s.quellen)
    eigen = _bewerten(z, eingaben=standort.StandortEingaben(leerstandsquote=2.0))
    assert next(i for i in eigen.makro.indikatoren if i.key == "leerstandsquote").wert == "2,0 %"
    ki = _bewerten(None)
    assert next(i for i in ki.makro.indikatoren if i.key == "leerstandsquote").quelle.startswith("KI")


def test_mikro_aus_zensus_nur_mit_genauem_punkt(tmp_path):
    _testdaten(tmp_path)
    z = zensus.lagedaten(LAT, LON, tmp_path).als_dict()
    s = _bewerten(z, genau=False)
    miet = next(i for i in s.mikro.indikatoren if i.key == "mietniveau")
    assert miet.punkte is None and miet.wert == "unbekannt"


def test_flaechen_und_rasterkarte(tmp_path):
    _testdaten(tmp_path)
    fl = zensus.flaechen(tmp_path / "zensus" / zensus.DATEIEN["miete"], LAT, LON, 5000, "1km")
    assert len(fl) == 2 and fl[0]["ring"][0] == fl[0]["ring"][-1] and len(fl[0]["ring"]) == 5
    lon0, lat0 = fl[0]["ring"][0]
    assert abs(lat0 - LAT) < 0.02 and abs(lon0 - LON) < 0.03
    fig = charts.raster_karte(fl, [{"lat": LAT, "lon": LON, "objekt": "Test"}])
    flaeche = fig.data[0]
    assert list(flaeche.z) == [5.0, 6.0] and flaeche.zmin == 5.0 and flaeche.colorbar.title.text == "€/m²"
    assert fig.data[1].text[0] == "Test"
    assert "keine Daten" in charts.raster_karte([], []).layout.title.text


def test_overpass_ersatzserver(monkeypatch):
    aufrufe = []

    def get(url, **kw):  # noqa: ANN001, ANN003, ANN202
        aufrufe.append(url)
        if len(aufrufe) == 1:
            raise marktdaten.DatenquelleFehler("overpass-api.de antwortet mit HTTP 502")
        return {"elements": []}

    monkeypatch.setattr(marktdaten, "_get", get)
    erg = marktdaten.umfeld(LAT, LON)
    assert len(aufrufe) == 2 and aufrufe[0] != aufrufe[1] and erg["supermarkt"]["anzahl"] == 0
    monkeypatch.setattr(marktdaten, "_get", lambda url, **kw: (_ for _ in ()).throw(ConnectionError("weg")))
    with pytest.raises(marktdaten.DatenquelleFehler, match="kein Overpass-Server"):
        marktdaten.umfeld(LAT, LON)


def test_lage_und_atlas_seite_mit_zensus(tmp_path, monkeypatch):
    from streamlit.testing import v1 as st_testing
    from tests.test_app import APP, offline_machen, seite_oeffnen

    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    offline_machen(monkeypatch)
    _testdaten(tmp_path)
    from seiten.basis import db

    db.replace_atlas([{"ort": "Testort", "lat": LAT, "lon": LON, "miete_qm": 6.0, "typ": "Recherche"}])
    at = st_testing.AppTest.from_file(APP, default_timeout=120).run()
    seite_oeffnen(at, "Rendite-Preisatlas")
    assert not at.exception
    assert any("2 Quadrate à 1 km" in c.value for c in at.caption)
    at.segmented_control(key="zensus_raster").set_value("100 m").run()
    assert not at.exception and any("Quadrate à 100 m" in c.value for c in at.caption)
    seite_oeffnen(at, "Objekt erfassen")
    [b for b in at.button if b.label == "Beispiel laden"][0].click().run()
    at.session_state["workspace_bereich"] = "Lage"
    seite_oeffnen(at, "Analyse")
    assert not at.exception
