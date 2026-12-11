"""Bodenrichtwert aus BORIS (Punktabfrage) – Netzabrufe sind gemockt; Antworten im echten Format des Dienstes."""

from __future__ import annotations

from datetime import date

import pytest

from realestate import bodenrichtwert as brw
from realestate import marktdaten

# Gekürzte Antwort von BORIS Sachsen (GetFeatureInfo, INFO_FORMAT=text/plain), Stand 10.12.2026
LEIPZIG = """GetFeatureInfo results:

Layer 'brw_bauland_2026'
  Feature 1367487: 
    BODENRICHTWERT_TEXT = '2400'
    BEMERKUNGEN = '---'
    BODENRICHTWERTNUMMER = '71300402'
    ENTWICKLUNGSZUSTAND_TEXT = 'Baureifes Land'
    GA_POST_NAME = 'Gutachterausschuss für Grundstückswerte in der Stadt Leipzig'
    GA_WWW = 'http://www.gutachterausschuss.leipzig.de'
    NUTZUNG_TEXT = 'Kerngebiet'
    STICHTAG_TXT = '01.01.2026'
    BRZ_TEXT = 'beitragsfrei'
"""
KEIN_TREFFER = "GetFeatureInfo results:\n\n  Search returned no results.\n"


def test_antwort_lesen():
    [f] = brw.merkmale_lesen(LEIPZIG)
    b = brw.aus_merkmalen(f, 2026, brw.dienst("Sachsen"))
    assert b.wert_qm == 2400.0
    assert (b.stichtag, b.nutzung, b.beitragszustand) == ("01.01.2026", "Kerngebiet", "beitragsfrei")
    assert b.gutachterausschuss_web == "http://www.gutachterausschuss.leipzig.de"
    assert b.bemerkungen is None  # „---“ heißt leer
    assert "BORIS Sachsen" in b.quelle


@pytest.mark.parametrize(
    "text,wert", [("2400", 2400.0), ("1.250", 1250.0), ("12,50", 12.5), ("", None), ("ohne Wert", None)]
)
def test_zahl_nie_still_null(text, wert):
    assert brw.zahl(text) == wert


def test_sucht_rueckwaerts_bis_zum_letzten_veroeffentlichten_jahr():
    """Landkreis Zwickau veröffentlicht im Zwei-Jahres-Takt: 2026 und 2025 ohne Treffer, 2024 mit Wert."""
    gefragt: list[str] = []

    def abruf(url: str, params: dict, timeout: float) -> str:
        gefragt.append(params["LAYERS"])
        return LEIPZIG.replace("2026", "2024") if params["LAYERS"].endswith("2024") else KEIN_TREFFER

    [b] = brw.abfragen(50.7181, 12.4961, "Sachsen", heute=date(2026, 12, 10), abruf=abruf)
    assert gefragt == ["brw_bauland_2026", "brw_bauland_2025", "brw_bauland_2024"]
    assert (b.jahr, b.stichtag) == (2024, "01.01.2024")


def test_punkt_und_achsenfolge_in_der_abfrage():
    p = brw.abfrage_parameter("brw_bauland_2026", 51.0, 12.0)
    assert p["CRS"] == "EPSG:4326" and p["VERSION"] == "1.3.0"
    s, w, n, o = map(float, p["BBOX"].split(","))
    assert s < 51.0 < n and w < 12.0 < o  # WMS 1.3.0 mit EPSG:4326: erst Breite, dann Länge
    assert p["I"] == p["J"] == brw.FENSTER_PIXEL // 2


def test_kein_treffer_und_nicht_angebundenes_land():
    assert brw.abfragen(50.5, 12.7, "Sachsen", abruf=lambda *a: KEIN_TREFFER) == []
    assert brw.abfragen(48.1, 11.6, "Bayern", abruf=lambda *a: pytest.fail("kein Abruf")) == []
    assert brw.abfragen(48.1, 11.6, None) == []


def test_netzfehler_wird_gemeldet():
    def kaputt(*a):  # noqa: ANN002, ANN202
        raise ConnectionError("offline")

    with pytest.raises(brw.BodenrichtwertFehler, match="nicht erreichbar"):
        brw.abfragen(51.3, 12.4, "Sachsen", abruf=kaputt)


def _abgleich(abgerufen_jetzt: bool = False, **kw) -> marktdaten.Abgleich:
    from datetime import datetime

    stand = datetime.now().isoformat(timespec="seconds") if abgerufen_jetzt else "2026-12-10T08:00:00"
    g = {"name": "Leipzig", "bundesland": "Sachsen", "lat": 51.34, "lon": 12.37, "ags": None, "wikidata": None}
    return marktdaten.Abgleich(abgerufen=stand, gemeinde=g, **kw)


def test_abgleich_holt_bodenrichtwert_und_nennt_quelle(monkeypatch):
    monkeypatch.setattr(brw, "_abruf_http", lambda url, params, t: LEIPZIG)
    a = _abgleich()
    assert marktdaten._bodenrichtwert_holen(a)
    assert a.bodenrichtwert[0]["wert_qm"] == 2400.0
    assert "BORIS Sachsen – Bodenrichtwerte" in a.quellen
    zurueck = marktdaten.Abgleich.from_json(a.to_json())
    assert zurueck.bodenrichtwert == a.bodenrichtwert


def test_abgleich_offline_meldet_statt_abzubrechen(monkeypatch):
    def kaputt(*a):  # noqa: ANN002, ANN202
        raise ConnectionError("offline")

    monkeypatch.setattr(brw, "_abruf_http", kaputt)
    a = _abgleich()
    assert not marktdaten._bodenrichtwert_holen(a)
    assert a.bodenrichtwert is None
    assert any(f.startswith("Bodenrichtwert (BORIS)") for f in a.fehler)


def test_alter_cache_ohne_bodenrichtwert_wird_ergaenzt(monkeypatch):
    """Gespeicherte Abgleiche von vor der Anbindung: nur der Bodenrichtwert wird nachgeholt, nichts anderes."""

    class Speicher:
        def __init__(self) -> None:
            alt = _abgleich(abgerufen_jetzt=True).to_json().replace(', "bodenrichtwert": null', "")
            self.daten = {marktdaten.cache_key(None, None, "Leipzig", None, None): alt}

        def marktdaten_get(self, k: str) -> str | None:
            return self.daten.get(k)

        def marktdaten_put(self, k: str, v: str) -> None:
            self.daten[k] = v

    monkeypatch.setattr(brw, "_abruf_http", lambda url, params, t: LEIPZIG)
    sp = Speicher()
    assert "bodenrichtwert" not in next(iter(sp.daten.values()))
    a = marktdaten.live_abgleich(None, None, "Leipzig", storage=sp)
    assert a.bodenrichtwert[0]["wert_qm"] == 2400.0
    assert marktdaten.Abgleich.from_json(next(iter(sp.daten.values()))).bodenrichtwert == a.bodenrichtwert


# --- weitere Länder: gekürzte Antworten im echten Format der Dienste, abgerufen am 11.12.2026 ---

KOELN_ESRI = """<?xml version="1.0" encoding="UTF-8"?>
<FeatureInfoResponse xmlns="http://www.esri.com/wms" version="1.3.0">
  <FeatureInfoCollection layername="brw_mehrgeschossige_bauweise">
    <FeatureInfo>
      <Field><FieldName>BRW</FieldName><FieldValue>3550</FieldValue></Field>
      <Field><FieldName>STAG</FieldName><FieldValue>2026-01-01</FieldValue></Field>
      <Field><FieldName>NUTA</FieldName><FieldValue>MI</FieldValue></Field>
      <Field><FieldName>ENTW</FieldName><FieldValue>B</FieldValue></Field>
      <Field><FieldName>BEIT</FieldName><FieldValue>1</FieldValue></Field>
      <Field><FieldName>GABE</FieldName><FieldValue>Der Gutachterausschuss f&#252;r Grundst&#252;ckswerte in der Stadt K&#246;ln</FieldValue></Field>
      <Field><FieldName>UDOK_URL</FieldName><FieldValue>https://www.boris.nrw.de/borisfachdaten/lgd/brw/2026/x.pdf</FieldValue></Field>
      <Field><FieldName>BRWZNR</FieldName><FieldValue>103056</FieldValue></Field>
      <Field><FieldName>FREI</FieldName><FieldValue> </FieldValue></Field>
    </FeatureInfo>
  </FeatureInfoCollection>
</FeatureInfoResponse>"""

BERLIN_GEOSERVER = """Results for FeatureType 'brw2025:brw_2025_vector':
--------------------------------------------
bezirk = Mitte
brw = 8500.0
nutzung = M1 - Kerngebiet
stichtag = 2025-01-01
anwert = null
beitragszustand = Beitragsfrei nach BauGB
lumnum = https://www.berlin.de/gutachterausschuss/x.php
brwid = 1095
--------------------------------------------
"""

HANNOVER_GML = """<?xml version="1.0" encoding="utf-8"?>
<gmlx:FeatureCollection xmlns:boris="http://www.adv-online.de/namespaces/adv/boris/2.0"
 xmlns:gmlx="http://www.opengis.net/gml">
<gmlx:featureMember><boris:BR_BodenrichtwertZonal gmlx:id="DENIBR4326B05001">
<gmlx:posList>52.37 9.73 52.38 9.74</gmlx:posList>
<boris:bezeichnung>Gutachterausschuss für Grundstückswerte Hameln-Hannover</boris:bezeichnung>
<boris:bodenrichtwertNummer>04305001</boris:bodenrichtwertNummer>
<boris:bodenrichtwert>10500.0</boris:bodenrichtwert>
<boris:stichtag>2026-01-01</boris:stichtag>
<boris:entwicklungszustand>B</boris:entwicklungszustand>
<boris:beitragsAbgabenrechtlicherZustand>1</boris:beitragsAbgabenrechtlicherZustand>
<boris:art>MK</boris:art>
<boris:bodenrichtwertzoneName>Bahnhofstr./Georgstr.</boris:bodenrichtwertzoneName>
</boris:BR_BodenrichtwertZonal></gmlx:featureMember>
</gmlx:FeatureCollection>"""

POTSDAM_GML32 = """<?xml version="1.0" encoding="utf-8"?>
<gml:FeatureCollection xmlns:br="http://www.adv-online.de/namespaces/adv/br/3.0" xmlns:gml="http://www.opengis.net/gml/3.2">
<gml:featureMember><br:BR_Bodenrichtwert>
<br:bezeichnung>BasemapBB2025</br:bezeichnung>
<br:beitragsrechtlicherZustand>1000</br:beitragsrechtlicherZustand>
<br:bodenrichtwert>1200.0</br:bodenrichtwert>
<br:bodenrichtwertNummer>00401077</br:bodenrichtwertNummer>
<br:bodenrichtwertzoneName>Potsdam, Leipziger Straße</br:bodenrichtwertzoneName>
<br:entwicklungszustand>1000</br:entwicklungszustand>
<br:stichtag>2026-01-01</br:stichtag>
</br:BR_Bodenrichtwert></gml:featureMember>
</gml:FeatureCollection>"""


def test_nrw_esri_xml_ein_abruf_ohne_jahr():
    gefragt: list[dict] = []

    def abruf(url: str, params: dict, timeout: float) -> str:
        gefragt.append(params)
        return KOELN_ESRI

    [b] = brw.abfragen(50.94, 6.96, "Nordrhein-Westfalen", heute=date(2026, 12, 11), abruf=abruf)
    assert len(gefragt) == 1 and gefragt[0]["INFO_FORMAT"] == "application/vnd.esri.wms_featureinfo_xml"
    assert (b.wert_qm, b.stichtag, b.jahr, b.nutzung) == (3550.0, "01.01.2026", 2026, "MI")
    assert b.entwicklungszustand == "B" and b.beitragszustand == "Schlüssel 1"  # Code nicht geraten
    assert b.gutachterausschuss == "Der Gutachterausschuss für Grundstückswerte in der Stadt Köln"
    assert b.bemerkungen is None and b.nummer == "103056"


def test_berlin_geoserver_text_dezimalpunkt_und_fester_gutachterausschuss():
    def abruf(url: str, params: dict, timeout: float) -> str:
        return BERLIN_GEOSERVER if url.endswith("brw2025") else "no features were found"

    [b] = brw.abfragen(52.52, 13.405, "Berlin", heute=date(2026, 12, 11), abruf=abruf)
    assert b.wert_qm == 8500.0  # nicht 85000: Punkt ist hier Dezimaltrenner
    assert (b.jahr, b.nutzung, b.beitragszustand) == (2025, "M1 - Kerngebiet", "Beitragsfrei nach BauGB")
    assert b.gutachterausschuss == "Gutachterausschuss für Grundstückswerte in Berlin"


def test_niedersachsen_gml_boris_2():
    [b] = brw.abfragen(52.37, 9.74, "Niedersachsen", abruf=lambda *a: HANNOVER_GML)
    assert (b.wert_qm, b.nutzung, b.beitragszustand) == (10500.0, "MK", "Schlüssel 1")
    assert b.gutachterausschuss.startswith("Gutachterausschuss") and b.bemerkungen == "Bahnhofstr./Georgstr."


def test_brandenburg_gml_32_jahresweise():
    def abruf(url: str, params: dict, timeout: float) -> str:
        return POTSDAM_GML32 if params["LAYERS"].endswith("2026") else "<x/>"

    [b] = brw.abfragen(52.39, 13.06, "Brandenburg", heute=date(2026, 12, 11), abruf=abruf)
    assert (b.wert_qm, b.entwicklungszustand, b.jahr) == (1200.0, "Schlüssel 1000", 2026)
    assert b.gutachterausschuss == "Gutachterausschüsse für Grundstückswerte im Land Brandenburg"  # nicht „Basemap…“


def test_dienst_ohne_jahr_netzfehler_wird_gemeldet():
    def kaputt(*a):  # noqa: ANN002, ANN202
        raise brw.BodenrichtwertFehler("BORIS antwortet mit HTTP 503")

    with pytest.raises(brw.BodenrichtwertFehler, match="nicht erreichbar"):
        brw.abfragen(50.94, 6.96, "Nordrhein-Westfalen", abruf=kaputt)


def test_unbekanntes_format_und_leere_antworten():
    with pytest.raises(ValueError):
        brw.merkmale_lesen("", "csv")
    for fmt in ("mapserver_text", "geoserver_text", "esri_xml", "gml", "html_tabelle"):
        assert brw.merkmale_lesen("Search returned no results.", fmt) == []


@pytest.mark.parametrize(("text", "wert"), [("10500.0", 10500.0), ("12.5", 12.5), ("null", None)])
def test_zahl_mit_dezimalpunkt(text, wert):
    assert brw.zahl(text, dezimalpunkt=True) == wert


def test_grund_fuer_nicht_angebundene_laender():
    assert "kostenpflichtig" in (brw.nicht_angebunden_grund("Bayern") or "")
    assert "Nutzungsbedingungen" in (brw.nicht_angebunden_grund("Saarland") or "")
    assert "Vereinbarung" in (brw.nicht_angebunden_grund("Schleswig-Holstein") or "")
    assert brw.nicht_angebunden_grund("Bremen")
    for land in ("Hessen", "Rheinland-Pfalz", "Sachsen-Anhalt", "Mecklenburg-Vorpommern", "Thüringen"):
        assert brw.dienst(land) and brw.nicht_angebunden_grund(land) is None
    assert brw.nicht_angebunden_grund("Sachsen") is None and brw.nicht_angebunden_grund(None) is None


# Gekürzte echte Antworten der Landesdienste vom 11.12.2026 (Geometrien entfernt).
FRANKFURT_TEXT = """GetFeatureInfo results:

Layer 'hboris_feature'
  Feature 19921:
    GENA = 'Frankfurt am Main'
    BRW = '6800 EUR/m²'
    WNUM = '43290991'
    STAG = '01.01.2026'
    ENTW_KLART = 'Baureifes Land'
    BEIT_KLART = 'erschließungsbeitragsfrei'
    NUTA_KLART = 'Wohnbaufläche  Mehrfamilienhäuser (MFH)'
    GABE = 'Gutachterausschuss für Immobilienwerte für den Bereich der Stadt Frankfurt am Main'
    URL = 'https://hvbg.hessen.de/sites/hvbg.hessen.de/files/2022-08/gaa_stadt_frankfurt_am_main.pdf'
    BEM = '-'
  Feature 20001:
    BRW = 'Acker: 0,90 EUR/m²;Grünland: 0,70 EUR/m²'
    STAG = '01.01.2026'
    ENTW_KLART = 'Fläche der Land- und Forstwirtschaft'
    NUTA_KLART = 'Acker'
"""

ROSTOCK_TEXT = """GetFeatureInfo results:

Layer 'sanierungsgebiet'
  Feature 41618:
    brwkon = '1580'
    stag = '01.01.2026'
    class = 'Sanierungsgebiet '
    otn = 'Stadtmitte'
    gas_name = 'Gutachterausschuss für Grundstückswerte in der Hanse- und Universitätsstadt Rostock'
    ewzkuerzel = 'B'
    anukuerzel = 'MK'
    bazkuerzel = 'frei'
"""

MAINZ_HTML = """<html><body><div id="table_all">
<table class="tableStyle blueScheme" summary="Bodenrichtwertsystem">
<thead><tr><th scope="col" colspan="2">Die beschreibenden Merkmale zur ausgew&auml;hlten Bodenrichtwertzone</th></tr></thead>
<tbody>
<tr class="bluecell"><td>Wertermittlungsstichtag</td><td><b>01.01.2026</b></td></tr>
<tr><td>Nummer der Bodenrichtwertzone</td><td>1011</td></tr>
<tr><td>Bodenrichtwert</td><td><b>5015 &#8364;/m&sup2;</b></td></tr>
<tr><td>Entwicklungszustand</td><td>B</td></tr>
<tr><td>Beitragsrechtlicher Zustand</td><td>bf</td></tr>
<tr><td>Nutzungsart</td><td>MI</td></tr>
<tr><td>Gemeinde</td><td>Mainz</td></tr>
<tr><td>Gemarkung</td><td>Mainz</td></tr>
</tbody></table></div></body></html>"""

MAGDEBURG_GML32 = """<?xml version="1.0" encoding="utf-8"?>
<gml:FeatureCollection gml:id="collection.0" xmlns:br="http://www.adv-online.de/namespaces/adv/boris/2.0"
 xmlns:adv="http://www.adv-online.de/namespaces/adv/gid/6.0" xmlns:gml="http://www.opengis.net/gml/3.2">
<gml:featureMember>
<br:BR_Bodenrichtwert gml:id="DESTBR3226B00104">
<br:basiskarte><br:BR_Basiskarte_Bodenrichtwert><br:bezeichnung>Geobasis-IS</br:bezeichnung>
<br:massstabszahl>5000</br:massstabszahl></br:BR_Basiskarte_Bodenrichtwert></br:basiskarte>
<br:beitragsrechtlicherZustand>1000</br:beitragsrechtlicherZustand>
<br:bodenrichtwert>1100</br:bodenrichtwert>
<br:bodenrichtwertNummer>03200104</br:bodenrichtwertNummer>
<br:bodenrichtwertzoneName>Breiter Weg-Alter Markt</br:bodenrichtwertzoneName>
<br:entwicklungszustand>1000</br:entwicklungszustand>
<br:stichtag>2026-01-01</br:stichtag>
</br:BR_Bodenrichtwert>
</gml:featureMember>
</gml:FeatureCollection>"""

JENA_GML = """<?xml version='1.0' encoding='UTF-8'?><FeatureCollection xmlns="http://www.opengis.net/wfs"
 xmlns:gml="http://www.opengis.net/gml">
  <gml:featureMember>
    <boris:bodenrichtwertzone xmlns:boris="http://www.geoproxy.geoportal-th.de/boris" fid="ID_1">
      <boris:BODENRICHTWERT>1580</boris:BODENRICHTWERT>
      <boris:BODENRICHTWERTNUMMER>182001</boris:BODENRICHTWERTNUMMER>
      <boris:STICHTAG>2026-01-01</boris:STICHTAG>
      <boris:ENTWICKLUNGSZUSTAND>Baureifes Land (B)</boris:ENTWICKLUNGSZUSTAND>
      <boris:BEITRAGSRECHTLICHERZUSTAND>beitragsfrei (frei)</boris:BEITRAGSRECHTLICHERZUSTAND>
      <boris:NUTZUNG_ART>Mischgebiet (MI)</boris:NUTZUNG_ART>
      <boris:BODENRICHTWERTZONENAME>Jena &quot;Mittelalterliche Altstadt&quot;</boris:BODENRICHTWERTZONENAME>
      <boris:GUTACHTERAUSSCHUSSBEZEICHNUNG>Gutachterausschuss für Grundstückswerte für das Gebiet der kreisfreien Stadt Jena</boris:GUTACHTERAUSSCHUSSBEZEICHNUNG>
    </boris:bodenrichtwertzone>
  </gml:featureMember>
  <gml:featureMember>
    <boris:bodenrichtwertzone xmlns:boris="http://www.geoproxy.geoportal-th.de/boris" fid="ID_2">
      <boris:BODENRICHTWERT>0.25</boris:BODENRICHTWERT>
      <boris:STICHTAG>2026-01-01</boris:STICHTAG>
      <boris:ENTWICKLUNGSZUSTAND>Fläche der Land- und Forstwirtschaft (LF)</boris:ENTWICKLUNGSZUSTAND>
      <boris:NUTZUNG_ART>forstwirtschaftliche Fläche (F)</boris:NUTZUNG_ART>
    </boris:bodenrichtwertzone>
  </gml:featureMember>
</FeatureCollection>"""


def test_hessen_einheit_im_wert_und_acker_ausgeschlossen():
    [b] = brw.abfragen(50.11, 8.68, "Hessen", abruf=lambda *a: FRANKFURT_TEXT)
    assert (b.wert_qm, b.wert_text, b.stichtag, b.jahr) == (6800.0, "6800 EUR/m²", "01.01.2026", 2026)
    assert (b.entwicklungszustand, b.beitragszustand) == ("Baureifes Land", "erschließungsbeitragsfrei")
    assert b.gutachterausschuss_web.endswith(".pdf") and b.nummer == "43290991"
    assert b.bemerkungen is None  # „-“ im Dienst heißt leer


def test_mehrere_werte_in_einem_text_werden_nicht_geraten():
    assert brw.zahl("Acker: 0,90 EUR/m²;Grünland: 0,70 EUR/m²") is None
    assert brw.zahl("5015 €/m²") == 5015.0 and brw.zahl("12,50 EUR") == 12.5


def test_mecklenburg_vorpommern_kleingeschriebene_feldnamen():
    gefragt: list[dict] = []

    def abruf(url: str, params: dict, timeout: float) -> str:
        gefragt.append(params)
        return ROSTOCK_TEXT

    [b] = brw.abfragen(54.09, 12.14, "Mecklenburg-Vorpommern", abruf=abruf)
    assert "wohnbauflaeche" in gefragt[0]["LAYERS"] and "ackerland" not in gefragt[0]["LAYERS"]
    assert (b.wert_qm, b.nutzung, b.beitragszustand, b.bemerkungen) == (1580.0, "MK", "frei", "Sanierungsgebiet")
    assert b.gutachterausschuss.endswith("Rostock")


def test_rheinland_pfalz_html_tabelle_jahresweise():
    def abruf(url: str, params: dict, timeout: float) -> str:
        if "2026" not in url:
            raise brw.BodenrichtwertFehler("BORIS antwortet mit HTTP 404")
        return MAINZ_HTML

    [b] = brw.abfragen(49.999, 8.273, "Rheinland-Pfalz", heute=date(2027, 3, 1), abruf=abruf)
    assert (b.wert_qm, b.stichtag, b.jahr, b.nutzung, b.nummer) == (5015.0, "01.01.2026", 2026, "MI", "1011")
    assert b.gutachterausschuss == "Gutachterausschüsse für Grundstückswerte in Rheinland-Pfalz"


def test_sachsen_anhalt_gml_basiskarte_ist_kein_gutachterausschuss():
    def abruf(url: str, params: dict, timeout: float) -> str:
        return MAGDEBURG_GML32 if url.endswith("2026") else "<html>404</html>"

    [b] = brw.abfragen(52.13, 11.64, "Sachsen-Anhalt", heute=date(2026, 12, 11), abruf=abruf)
    assert (b.wert_qm, b.stichtag, b.entwicklungszustand) == (1100.0, "01.01.2026", "Schlüssel 1000")
    assert b.gutachterausschuss == "Gutachterausschüsse für Grundstückswerte in Sachsen-Anhalt"
    assert b.bemerkungen == "Breiter Weg-Alter Markt"


def test_thueringen_ohne_forstzone():
    [b] = brw.abfragen(50.93, 11.59, "Thüringen", abruf=lambda *a: JENA_GML)
    assert (b.wert_qm, b.nutzung, b.stichtag) == (1580.0, "Mischgebiet (MI)", "01.01.2026")
    assert b.bemerkungen == 'Jena "Mittelalterliche Altstadt"' and b.gutachterausschuss.endswith("Stadt Jena")
