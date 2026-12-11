"""Bodenrichtwert am Objektpunkt aus dem amtlichen BORIS-Dienst des Landes.

Bodenrichtwerte ermitteln die Gutachterausschüsse (§ 196 BauGB); die Länder stellen sie in BORIS bereit. Das Tool
fragt den Kartendienst (WMS ``GetFeatureInfo``) des Landes am Objektpunkt ab – übertragen werden nur die Koordinaten.
Welche Länder angebunden sind, steht in ``config/defaults.json → bodenrichtwerte.dienste``. Die Länder liefern
unterschiedliche Antwortformate (``format``: MapServer-Text, GeoServer-Text, Esri-XML, GML nach AdV-Standard) und
Feldnamen (``felder``); beides steht je Dienst in der Konfiguration, die Auswertung hier ist für alle gleich.
Rheinland-Pfalz liefert die Merkmale nur als HTML-Tabelle (``html_tabelle``, Feldname = Zeilenbeschriftung).

Regeln:

- **Stichtag immer mit anzeigen.** Gesucht wird vom laufenden Jahr rückwärts (``jahre_zurueck``), weil manche
  Gutachterausschüsse nur alle zwei Jahre veröffentlichen.
- **Dienste ohne Jahr in Adresse und Ebene** (nur aktueller Stand) werden einmal abgefragt; das Jahr kommt dann aus
  dem Stichtag.
- **Schlüssel statt Klartext:** Manche Länder liefern Entwicklungs- und Beitragszustand nur als AdV-Schlüssel. Diese
  werden unverändert mit dem Zusatz „Schlüssel“ gezeigt, nicht geraten.
- **Nur Bauland:** Liefert ein Land Acker- und Waldzonen in derselben Ebene, werden sie über ``ausschliessen``
  herausgefiltert (Hessen, Thüringen).
- **Kein Treffer ist kein Fehler:** Liegt der Punkt in keiner Bauland-Zone, gibt es keinen Wert – nie 0.
- **Nur Information.** Der Bodenrichtwert ist ein Durchschnittswert für eine Zone, kein Wert für das konkrete
  Grundstück; er fließt nicht in die Rendite ein, sondern dient der Plausibilisierung (z. B. Bodenwertanteil für die
  Kaufpreisaufteilung und damit die AfA).
"""

from __future__ import annotations

import html
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import date

from .config import load_defaults

# Halbe Kantenlänge des Abfragefensters in Grad (~50 m); der Punkt liegt in der Mitte des Fensters.
FENSTER_GRAD = 0.0005
FENSTER_PIXEL = 101


class BodenrichtwertFehler(RuntimeError):
    """Dienst nicht erreichbar oder Antwort unbrauchbar."""


@dataclass
class Bodenrichtwert:
    wert_qm: float | None  # €/m²; None, wenn der Text keine Zahl ist (z. B. „ohne Wert“)
    wert_text: str
    stichtag: str | None
    nutzung: str | None
    entwicklungszustand: str | None
    beitragszustand: str | None
    gutachterausschuss: str | None
    gutachterausschuss_web: str | None
    nummer: str | None
    bemerkungen: str | None
    jahr: int
    quelle: str
    nutzung_hinweis: str
    abgerufen: str

    def to_dict(self) -> dict:
        return asdict(self)


def cfg() -> dict:
    return load_defaults().get("bodenrichtwerte", {})


def dienst(bundesland: str | None) -> dict | None:
    """Konfigurierter BORIS-Dienst des Landes oder None (Land noch nicht angebunden)."""
    if not bundesland:
        return None
    return cfg().get("dienste", {}).get(bundesland)


def angebundene_laender() -> list[str]:
    return sorted(cfg().get("dienste", {}))


def nicht_angebunden_grund(bundesland: str | None) -> str | None:
    """Warum ein Land nicht angebunden ist (z. B. kostenpflichtig); None, wenn nichts hinterlegt ist."""
    for laender, grund in cfg().get("nicht_angebunden", {}).items():
        if bundesland and bundesland in [x.strip() for x in laender.split(",")]:
            return str(grund)
    return None


SACHSEN_FELDER = {
    "wert": "BODENRICHTWERT_TEXT",
    "stichtag": "STICHTAG_TXT",
    "nutzung": "NUTZUNG_TEXT",
    "entwicklungszustand": "ENTWICKLUNGSZUSTAND_TEXT",
    "beitragszustand": "BRZ_TEXT",
    "gutachterausschuss": "GA_POST_NAME",
    "gutachterausschuss_web": "GA_WWW",
    "nummer": "BODENRICHTWERTNUMMER",
    "bemerkungen": "BEMERKUNGEN",
}
"""Feldnamen des sächsischen Dienstes – Vorgabe, wenn ein Dienst keine eigenen ``felder`` nennt."""


def merkmale_lesen(text: str, format_: str = "mapserver_text") -> list[dict[str, str]]:
    """``GetFeatureInfo``-Antwort → je Feature ein Wörterbuch Feldname → Text (Feldnamen wie im Dienst)."""
    leser = {
        "mapserver_text": _mapserver_text,
        "geoserver_text": _geoserver_text,
        "esri_xml": _esri_xml,
        "gml": _gml,
        "html_tabelle": _html_tabelle,
    }
    if format_ not in leser:
        raise ValueError(f"Unbekanntes Antwortformat {format_!r}")
    return leser[format_](text)


def _mapserver_text(text: str) -> list[dict[str, str]]:
    """MapServer ``text/plain``: je Feature ``schluessel = 'wert'``-Zeilen (Groß- oder Kleinschreibung je Land)."""
    features: list[dict[str, str]] = []
    for zeile in text.splitlines():
        if re.match(r"\s*Feature\s+\S+:", zeile):
            features.append({})
            continue
        m = re.match(r"\s+([A-Za-z0-9_]+)\s*=\s*'(.*)'\s*$", zeile)
        if m and features:
            features[-1][m.group(1)] = m.group(2).strip()
    return features


def _geoserver_text(text: str) -> list[dict[str, str]]:
    """GeoServer ``text/plain``: Blöcke zwischen Strichlinien, je Zeile ``schluessel = wert``; „null“ = leer."""
    features: list[dict[str, str]] = []
    aktuell: dict[str, str] = {}
    for zeile in text.splitlines():
        if re.match(r"\s*-{5,}\s*$", zeile):
            if aktuell:
                features.append(aktuell)
            aktuell = {}
            continue
        m = re.match(r"\s*([A-Za-z0-9_]+)\s*=\s*(.*?)\s*$", zeile)
        if m and m.group(2) != "null":
            aktuell[m.group(1)] = m.group(2)
    if aktuell:
        features.append(aktuell)
    return features


def _esri_xml(text: str) -> list[dict[str, str]]:
    """ArcGIS ``application/vnd.esri.wms_featureinfo_xml``: ``<FeatureInfo>`` mit FieldName/FieldValue-Paaren."""
    features = []
    for block in re.findall(r"<FeatureInfo>(.*?)</FeatureInfo>", text, flags=re.S):
        paare = re.findall(r"<FieldName>(.*?)</FieldName>\s*<FieldValue>(.*?)</FieldValue>", block, flags=re.S)
        features.append({k.strip(): html.unescape(v).strip() for k, v in paare})
    return features


def _gml(text: str) -> list[dict[str, str]]:
    """GML nach AdV-BORIS-Standard (2.0 und 3.0): je ``featureMember`` die Blattelemente; bei gleichem Namen zählt
    das erste (z. B. ``bezeichnung`` des Gutachterausschusses vor der Basiskarte)."""
    features = []
    for block in re.findall(r"<\w+:featureMember>(.*?)</\w+:featureMember>", text, flags=re.S):
        f: dict[str, str] = {}
        for _ns, name, wert in re.findall(r"<(\w+):(\w+)\b[^>]*>([^<]*)</\1:\2>", block):
            if name not in f and wert.strip() and name != "posList":
                f[name] = html.unescape(wert).strip()
        features.append(f)
    return features


def _html_tabelle(text: str) -> list[dict[str, str]]:
    """HTML-Antwort mit zweispaltiger Tabelle (Beschriftung | Wert) je Zone, z. B. VBORIS Rheinland-Pfalz."""

    def rein(x: str) -> str:
        return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip()

    features = []
    for tabelle in re.findall(r"<table\b.*?</table>", text, flags=re.S | re.I):
        paare = re.findall(r"<tr[^>]*>\s*<td[^>]*>(.*?)</td>\s*<td[^>]*>(.*?)</td>\s*</tr>", tabelle, flags=re.S | re.I)
        f = {rein(k): rein(v) for k, v in paare if rein(k)}
        if f:
            features.append(f)
    return features


# Einheit hinter dem Wert („6800 EUR/m²“, „5015 €/m²“) – nur diese wird entfernt, sonst bleibt der Text ungedeutet.
_EINHEIT = re.compile(r"\s*(?:€|EUR|Euro)\s*(?:/\s*(?:m²|m2|qm))?\s*$", re.I)


def zahl(text: str | None, dezimalpunkt: bool = False) -> float | None:
    """„2400“, „1.250“, „12,50“, „6800 EUR/m²“ → Zahl; mit ``dezimalpunkt`` „10500.0“ → 10500. Alles andere (leer,
    „ohne Wert“, mehrere Werte in einem Text) → None, nie 0."""
    if not text:
        return None
    t = _EINHEIT.sub("", text.strip())
    t = t if dezimalpunkt else t.replace(".", "").replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def _leer(x: str | None) -> str | None:
    return x if x and x.strip() not in ("", "-", "---") else None  # Hessen: „-“ = leer


def _schluessel(x: str | None, d: dict) -> str | None:
    """Reine Zahlencodes (AdV-Schlüssel) als solche kennzeichnen statt sie zu deuten."""
    x = _leer(x)
    if x and d.get("schluessel_kennzeichnen") and re.fullmatch(r"\d+", x):
        return f"Schlüssel {x}"
    return x


def aus_merkmalen(f: dict[str, str], jahr: int | None, d: dict) -> Bodenrichtwert:
    felder = {**SACHSEN_FELDER, **d.get("felder", {})}

    def feld(name: str) -> str | None:
        quelle = felder.get(name)
        return _leer(f.get(quelle)) if quelle else None

    web = feld("gutachterausschuss_web") or _leer(d.get("gutachterausschuss_web"))
    stichtag = _de_datum(feld("stichtag"))
    wert_text = feld("wert") or ""
    return Bodenrichtwert(
        wert_qm=zahl(wert_text, bool(d.get("dezimalpunkt"))),
        wert_text=wert_text,
        stichtag=stichtag,
        nutzung=feld("nutzung"),
        entwicklungszustand=_schluessel(feld("entwicklungszustand"), d),
        beitragszustand=_schluessel(feld("beitragszustand"), d),
        gutachterausschuss=feld("gutachterausschuss") or _leer(d.get("gutachterausschuss")),
        gutachterausschuss_web=(web if not web or web.startswith("http") else f"https://{web}"),
        nummer=feld("nummer"),
        bemerkungen=feld("bemerkungen"),
        jahr=jahr if jahr is not None else _jahr_aus(stichtag),
        quelle=d.get("quelle", "BORIS"),
        nutzung_hinweis=d.get("nutzung", ""),
        abgerufen=date.today().isoformat(),
    )


def _de_datum(x: str | None) -> str | None:
    """ISO-Datum („2026-01-01“, auch mit Uhrzeit) → „01.01.2026“ wie bei den übrigen Ländern; sonst unverändert."""
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", x or "")
    return f"{m.group(3)}.{m.group(2)}.{m.group(1)}" if m else x


def _jahr_aus(stichtag: str | None) -> int:
    m = re.search(r"(19|20)\d{2}", stichtag or "")
    return int(m.group(0)) if m else date.today().year


def _abruf_http(url: str, params: dict, timeout: float) -> str:
    import requests

    from .marktdaten import USER_AGENT

    r = requests.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=timeout)
    if r.status_code != 200:
        raise BodenrichtwertFehler(f"BORIS antwortet mit HTTP {r.status_code}")
    # XML-Antworten ohne charset im Kopf sind UTF-8 – nicht als Latin-1 lesen lassen
    return r.content.decode(r.encoding if r.encoding and "charset" in r.headers.get("content-type", "") else "utf-8")


def abfrage_parameter(layer: str, lat: float, lon: float, info_format: str = "text/plain") -> dict:
    """WMS 1.3.0 mit EPSG:4326: Achsenfolge Breite, Länge; der Punkt liegt in der Fenstermitte. ``STYLES`` und
    ``FORMAT`` verlangen manche Dienste (Niedersachsen), andere ignorieren sie."""
    d = FENSTER_GRAD
    mitte = FENSTER_PIXEL // 2
    return {
        "SERVICE": "WMS",
        "VERSION": "1.3.0",
        "REQUEST": "GetFeatureInfo",
        "LAYERS": layer,
        "QUERY_LAYERS": layer,
        "CRS": "EPSG:4326",
        "BBOX": f"{lat - d},{lon - d},{lat + d},{lon + d}",
        "WIDTH": FENSTER_PIXEL,
        "HEIGHT": FENSTER_PIXEL,
        "I": mitte,
        "J": mitte,
        "INFO_FORMAT": info_format,
        "FEATURE_COUNT": 5,
        "STYLES": "",
        "FORMAT": "image/png",
    }


def _ausgeschlossen(f: dict[str, str], d: dict) -> bool:
    """Zonen, die kein Bauland sind (Acker, Wald), bei Diensten, die alle Zonen in einer Ebene liefern
    (``ausschliessen``: Feldname → Textteile)."""
    return any(
        teil.lower() in (f.get(feldname) or "").lower()
        for feldname, teile in d.get("ausschliessen", {}).items()
        for teil in teile
    )


def abfragen(
    lat: float,
    lon: float,
    bundesland: str | None,
    heute: date | None = None,
    abruf: Callable[[str, dict, float], str] | None = None,
) -> list[Bodenrichtwert]:
    """Bauland-Bodenrichtwert(e) am Punkt, neuestes Jahr mit Treffer. Leere Liste = Land nicht angebunden oder
    Punkt in keiner Zone. Mehrere Einträge, wenn sich Zonen überlagern (z. B. Wohn- und Mischnutzung)."""
    d = dienst(bundesland)
    if d is None:
        return []
    c = cfg()
    hole = abruf or _abruf_http
    jahr0 = (heute or date.today()).year
    jahresweise = "{jahr}" in d["url"] or "{jahr}" in d["layer"]
    jahre: list[int | None] = list(range(jahr0, jahr0 - int(c.get("jahre_zurueck", 4)), -1)) if jahresweise else [None]
    fmt = d.get("format", "mapserver_text")
    wert_feld = {**SACHSEN_FELDER, **d.get("felder", {})}["wert"]
    fehler: Exception | None = None
    for jahr in jahre:
        url = d["url"].format(jahr=jahr)
        params = abfrage_parameter(d["layer"].format(jahr=jahr), lat, lon, d.get("info_format", "text/plain"))
        try:
            text = hole(url, params, float(c.get("zeitlimit_s", 20)))
        except Exception as exc:  # noqa: BLE001 – ein Jahr ohne Dienst ist normal, weitersuchen
            fehler = exc
            continue
        treffer = [f for f in merkmale_lesen(text, fmt) if _leer(f.get(wert_feld)) and not _ausgeschlossen(f, d)]
        if treffer:
            return [aus_merkmalen(f, jahr, d) for f in treffer]
    if fehler is not None and (not jahresweise or not isinstance(fehler, BodenrichtwertFehler)):
        raise BodenrichtwertFehler(f"BORIS {bundesland} nicht erreichbar ({type(fehler).__name__})") from fehler
    return []
