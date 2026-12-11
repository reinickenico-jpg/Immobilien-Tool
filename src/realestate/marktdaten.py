"""Live-Abgleich mit öffentlichen Datenquellen (automatisch, mit Cache und Quellenangabe).

Quellen (frei nutzbar, Lizenz je Quelle beachten):
- OpenStreetMap **Nominatim**: Adresse → Koordinaten, Gemeinde, Bundesland, Amtlicher Gemeindeschlüssel (ODbL).
- **Wikidata**: Einwohnerzahlen der Gemeinde als Zeitreihe (CC0).
- OpenStreetMap **Overpass**: Umfeld (ÖPNV, Bahnhof, Supermarkt, Schulen, Kitas, Ärzte, Apotheken, Krankenhaus,
  Park/Spielplatz; Störfaktoren Spielhalle/Casino/Wettbüro und Rotlicht) (ODbL).
- **Regionalstatistik** (GENESIS, regionaldatenbank): nur mit kostenlosem eigenen Konto/Token; Tabellen in
  ``config/defaults.json → marktdaten.genesis_tabellen`` (Auswertung in ``regionalstatistik.py``).

Alle Abrufe: eindeutiger User-Agent, Zeitlimit, Fehler werden gesammelt statt geworfen, Ergebnisse werden
mit Abrufdatum in der lokalen Datenbank gecacht und nach ``marktdaten.max_alter_tage`` automatisch erneuert.
Es werden nur Ort/Adresse/Koordinaten übertragen – keine persönlichen Daten.
"""

from __future__ import annotations

import json
import math
import time
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from .config import BUNDESLAENDER, load_defaults

USER_AGENT = "eigentum-kaufen/0.2 (lokale Einzelanwendung; Immobilienanalyse)"
NOMINATIM = "https://nominatim.openstreetmap.org"
WIKIDATA = "https://query.wikidata.org/sparql"
OVERPASS = "https://overpass-api.de/api/interpreter"
GENESIS = {
    "regionalstatistik": "https://www.regionalstatistik.de/genesisws/rest/2020",
    "destatis": "https://www-genesis.destatis.de/genesisWS/rest/2020",
    "zensus": "https://ergebnisse.zensus2022.de/api/rest/2020",
}

# Umfeld-Kategorien: (Schlüssel, Overpass-Filter, Radius m, Bezeichnung). Mehrere Filter je Kategorie möglich.
# Die letzten beiden sind Störfaktoren (negativ für Wohnlage und Vermietbarkeit).
POI_KATEGORIEN: list[tuple[str, tuple[str, ...], int, str]] = [
    ("haltestelle", ('["highway"="bus_stop"]',), 500, "Bus-/Tramhaltestelle"),
    ("bahnhof", ('["railway"~"^(station|halt)$"]',), 2000, "Bahnhof/Haltepunkt"),
    ("supermarkt", ('["shop"~"^(supermarket|discount)$"]',), 1000, "Supermarkt"),
    ("schule", ('["amenity"="school"]',), 1500, "Schule"),
    ("kita", ('["amenity"="kindergarten"]',), 1000, "Kita"),
    ("arzt", ('["amenity"~"^(doctors|clinic)$"]',), 1000, "Arzt/Praxis"),
    ("apotheke", ('["amenity"="pharmacy"]',), 1000, "Apotheke"),
    ("krankenhaus", ('["amenity"="hospital"]',), 5000, "Krankenhaus"),
    ("gruen", ('["leisure"~"^(park|playground)$"]',), 500, "Park/Spielplatz"),
    (
        "spielhalle",
        ('["amenity"~"^(casino|gambling)$"]', '["leisure"="adult_gaming_centre"]', '["shop"="bookmaker"]'),
        300,
        "Spielhalle/Casino/Wettbüro",
    ),
    ("rotlicht", ('["amenity"~"^(brothel|stripclub)$"]',), 300, "Bordell/Striplokal"),
]
STOERFAKTOREN = ("spielhalle", "rotlicht")

_last_nominatim = 0.0


def _cfg() -> dict:
    return load_defaults().get("marktdaten", {})


def _get(
    url: str, params: dict | None = None, timeout: float = 20.0, data: dict | None = None, headers: dict | None = None
) -> Any:
    import requests

    h = {"User-Agent": USER_AGENT, "Accept-Language": "de"}
    h.update(headers or {})
    if data is not None:
        r = requests.post(url, data=data, headers=h, timeout=timeout)
    else:
        r = requests.get(url, params=params, headers=h, timeout=timeout)
    if r.status_code != 200:
        raise DatenquelleFehler(f"{url.split('/')[2]} antwortet mit HTTP {r.status_code} (Limit/Störung)")
    try:
        return r.json()
    except ValueError as exc:
        raise DatenquelleFehler(f"{url.split('/')[2]} liefert keine gültigen Daten") from exc


def netzfehler_text(was: str, exc: Exception) -> str:
    """Verständliche Meldung statt technischer Ausnahme; Details in Klammern, gekürzt."""
    name = type(exc).__name__
    if "Timeout" in name or "Connection" in name or "Proxy" in name:
        grund = "Dienst gerade nicht erreichbar (Verbindungsproblem)"
    elif isinstance(exc, DatenquelleFehler):
        grund = str(exc)[:240]
    elif getattr(getattr(exc, "response", None), "status_code", None):  # requests.HTTPError: Status nennen
        grund = f"Abruf fehlgeschlagen (HTTP {exc.response.status_code})"  # type: ignore[attr-defined]
    else:
        grund = f"Abruf fehlgeschlagen ({name})"
    return f"{was}: {grund} – später „Jetzt aktualisieren“ klicken. Die übrige Analyse ist davon nicht betroffen."


class DatenquelleFehler(RuntimeError):
    """Datenquelle nicht erreichbar oder Antwort unbrauchbar."""


def _nominatim(path: str, params: dict) -> Any:
    """Nominatim-Nutzungsrichtlinie: höchstens 1 Anfrage pro Sekunde."""
    global _last_nominatim
    wait = 1.1 - (time.time() - _last_nominatim)
    if wait > 0:
        time.sleep(wait)
    _last_nominatim = time.time()
    return _get(f"{NOMINATIM}/{path}", params=params)


STATE_MAP = {bl: bl for bl in BUNDESLAENDER}
STATE_MAP.update(
    {
        "Free State of Bavaria": "Bayern",
        "Saxony": "Sachsen",
        "Thuringia": "Thüringen",
        "Saxony-Anhalt": "Sachsen-Anhalt",
        "North Rhine-Westphalia": "Nordrhein-Westfalen",
        "Lower Saxony": "Niedersachsen",
        "Hesse": "Hessen",
        "Rhineland-Palatinate": "Rheinland-Pfalz",
        "Mecklenburg-Western Pomerania": "Mecklenburg-Vorpommern",
    }
)

ISO_LAENDER = {
    "DE-BW": "Baden-Württemberg", "DE-BY": "Bayern", "DE-BE": "Berlin", "DE-BB": "Brandenburg", "DE-HB": "Bremen",
    "DE-HH": "Hamburg", "DE-HE": "Hessen", "DE-MV": "Mecklenburg-Vorpommern", "DE-NI": "Niedersachsen",
    "DE-NW": "Nordrhein-Westfalen", "DE-RP": "Rheinland-Pfalz", "DE-SL": "Saarland", "DE-SN": "Sachsen",
    "DE-ST": "Sachsen-Anhalt", "DE-SH": "Schleswig-Holstein", "DE-TH": "Thüringen",
}  # fmt: skip
"""ISO-3166-2-Codes. Nominatim liefert bei Stadtstaaten (Berlin, Hamburg, Bremen) kein ``state``, nur diesen Code."""


def land_aus_adresse(addr: dict) -> str | None:
    """Bundesland aus einer Nominatim-Adresse: ``state`` oder ersatzweise ``ISO3166-2-lvl4``."""
    return STATE_MAP.get(addr.get("state", "")) or ISO_LAENDER.get(addr.get("ISO3166-2-lvl4", ""))


@dataclass
class Gemeinde:
    name: str | None
    ags: str | None
    bundesland: str | None
    wikidata: str | None
    lat: float | None
    lon: float | None
    plz: str | None = None
    stadtteil: str | None = None
    anzeige: str | None = None
    kreis: str | None = None  # Landkreis laut OpenStreetMap („county“); bei kreisfreien Städten leer
    # "adresse" (Hausnummer gefunden), "koordinaten" (vom Nutzer), "strasse" oder "ort" – Grundlage für den
    # Mikroscore (standort.py): ohne hausnummerngenauen Punkt kein scheinpräziser Mikroscore.
    genauigkeit: str | None = None


def adresse_aufloesen(adresse: str | None, plz: str | None, ort: str | None) -> Gemeinde | None:
    """Adresse → Koordinaten, Bundesland, PLZ und Gemeindeschlüssel (2 Nominatim-Anfragen)."""
    if not (adresse or plz or ort):
        return None
    basis = {"format": "jsonv2", "addressdetails": 1, "limit": 1, "countrycodes": "de"}
    strukturiert = {k: v for k, v in {"street": adresse, "postalcode": plz, "city": ort}.items() if v}
    res = _nominatim("search", {**basis, **strukturiert})
    if not res:  # Freitext als Rückfall (z. B. Ortsteilnamen)
        res = _nominatim("search", {**basis, "q": ", ".join(x for x in [adresse, plz, ort, "Deutschland"] if x)})
    if not res:
        return None
    hit = res[0]
    lat, lon = float(hit["lat"]), float(hit["lon"])
    addr = hit.get("address", {})
    g = gemeinde_aus_koordinaten(lat, lon)
    bl = land_aus_adresse(addr)
    stadtteil = addr.get("suburb") or addr.get("city_district") or addr.get("quarter")
    if g is None:
        g = Gemeinde(addr.get("city") or addr.get("town") or addr.get("village"), None, bl, None, lat, lon)
    g.lat, g.lon = lat, lon
    g.bundesland = g.bundesland or bl
    g.kreis = g.kreis or addr.get("county")
    g.plz = addr.get("postcode")
    g.stadtteil = stadtteil
    g.anzeige = hit.get("display_name")
    if plz and g.plz and g.plz != plz:  # z. B. Geschäft „Markt 1“ statt der Adresse Markt 1 gefunden
        g.anzeige = f"{g.anzeige} – ACHTUNG: gefundene PLZ {g.plz} weicht von {plz} ab"
    g.genauigkeit = genauigkeit_aus_treffer(addr, adresse)
    return g


def genauigkeit_aus_treffer(addr: dict, adresse: str | None) -> str:
    if addr.get("house_number"):
        return "adresse"
    if adresse and addr.get("road"):
        return "strasse"
    return "ort"


def gemeinde_aus_koordinaten(lat: float, lon: float) -> Gemeinde | None:
    res = _nominatim(
        "reverse", {"lat": lat, "lon": lon, "format": "jsonv2", "zoom": 10, "extratags": 1, "addressdetails": 1}
    )
    if not res or "error" in res:
        return None
    ex = res.get("extratags", {}) or {}
    addr = res.get("address", {}) or {}
    return Gemeinde(
        name=res.get("name"),
        ags=ex.get("de:amtlicher_gemeindeschluessel"),
        bundesland=land_aus_adresse(addr),
        wikidata=ex.get("wikidata"),
        lat=lat,
        lon=lon,
        kreis=addr.get("county"),
    )


def bevoelkerung_zeitreihe(ags: str | None = None, wikidata_id: str | None = None) -> list[tuple[int, int]]:
    """Einwohner je Jahr (letzter Stichtag je Jahr) aus Wikidata."""
    if wikidata_id:
        subj = f"wd:{wikidata_id}"
        bind = ""
    elif ags:
        subj = "?item"
        bind = f'?item wdt:P439 "{ags}" .'
    else:
        return []
    q = f"""SELECT ?pop ?date WHERE {{ {bind}
      {subj} p:P1082 ?st . ?st ps:P1082 ?pop . ?st pq:P585 ?date . }} ORDER BY ?date"""
    data = _get(WIKIDATA, params={"query": q, "format": "json"}, timeout=30)
    per_year: dict[int, tuple[str, int]] = {}
    for b in data["results"]["bindings"]:
        d = b["date"]["value"][:10]
        y = int(d[:4])
        pop = int(float(b["pop"]["value"]))
        if y not in per_year or d > per_year[y][0]:
            per_year[y] = (d, pop)
    return sorted((y, v[1]) for y, v in per_year.items())


BEVOELKERUNG_DIAGRAMM_JAHRE = 30  # Ausweichwert, falls in config/defaults.json nicht gesetzt


def bevoelkerung_diagramm_jahre() -> int:
    return int(_cfg().get("bevoelkerung_diagramm_jahre", BEVOELKERUNG_DIAGRAMM_JAHRE))


def bevoelkerung_fuer_diagramm(reihe: list[tuple[int, int]], jahre: int | None = None) -> list[tuple[int, int]]:
    """Nur die letzten ``jahre`` Jahre bis zum jüngsten Wert.

    Wikidata führt für alte Städte auch historische Schätzungen (Köln: Jahr 50, 1000 …); im Diagramm würden sie die
    Entwicklung der letzten Jahrzehnte zu einer flachen Linie stauchen.
    """
    if not reihe:
        return []
    spanne = bevoelkerung_diagramm_jahre() if jahre is None else jahre
    ab = reihe[-1][0] - spanne
    return [(j, v) for j, v in reihe if j >= ab]


def trend(reihe: list[tuple[int, int]], jahre: int) -> float | None:
    """Relative Veränderung über ``jahre`` Jahre bis zum letzten Wert (oder nächstliegendem älteren Wert)."""
    if len(reihe) < 2:
        return None
    letzt_j, letzt = reihe[-1]
    kandidaten = [(j, v) for j, v in reihe if j <= letzt_j - jahre]
    if not kandidaten:
        return None
    _, alt = kandidaten[-1]
    return (letzt - alt) / alt if alt else None


def _distanz_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def overpass_server() -> list[str]:
    return list(_cfg().get("overpass_server") or [OVERPASS])


def _overpass(abfrage: str) -> Any:
    """Erster Server, der antwortet; überlastete öffentliche Instanzen (HTTP 429/502/504) werden übersprungen."""
    server = overpass_server()
    for url in server:
        try:
            return _get(url, data={"data": abfrage}, timeout=40)
        except Exception:  # noqa: BLE001, S112 – nächster Server; am Ende eine verständliche Meldung
            continue
    raise DatenquelleFehler(f"kein Overpass-Server erreichbar ({len(server)} versucht, Limit/Störung)")


def umfeld(lat: float, lon: float) -> dict[str, dict]:
    """Anzahl und nächste Entfernung je Kategorie im jeweiligen Radius (Overpass)."""
    teile = "".join(f"nwr{flt}(around:{rad},{lat},{lon});" for _, flts, rad, _ in POI_KATEGORIEN for flt in flts)
    q = f"[out:json][timeout:25];({teile});out center tags;"
    data = _overpass(q)
    erg: dict[str, dict[str, Any]] = {
        k: {"bezeichnung": b, "radius_m": rad, "anzahl": 0, "naechste_m": None} for k, _, rad, b in POI_KATEGORIEN
    }
    for el in data.get("elements", []):
        t = el.get("tags", {})
        plat = el.get("lat") or el.get("center", {}).get("lat")
        plon = el.get("lon") or el.get("center", {}).get("lon")
        if plat is None or plon is None:
            continue
        d = _distanz_m(lat, lon, plat, plon)
        for k, _, rad, _ in POI_KATEGORIEN:
            if _passt(k, t) and d <= rad:
                erg[k]["anzahl"] += 1
                if erg[k]["naechste_m"] is None or d < erg[k]["naechste_m"]:
                    erg[k]["naechste_m"] = round(d)
    return erg


def _passt(k: str, t: dict) -> bool:
    return {
        "haltestelle": t.get("highway") == "bus_stop",
        "bahnhof": t.get("railway") in ("station", "halt"),
        "supermarkt": t.get("shop") in ("supermarket", "discount"),
        "schule": t.get("amenity") == "school",
        "kita": t.get("amenity") == "kindergarten",
        "arzt": t.get("amenity") in ("doctors", "clinic"),
        "apotheke": t.get("amenity") == "pharmacy",
        "krankenhaus": t.get("amenity") == "hospital",
        "gruen": t.get("leisure") in ("park", "playground"),
        "spielhalle": t.get("amenity") in ("casino", "gambling")
        or t.get("leisure") == "adult_gaming_centre"
        or t.get("shop") == "bookmaker",
        "rotlicht": t.get("amenity") in ("brothel", "stripclub"),
    }[k]


def genesis_zugang(
    token: str | None = None, nutzer: str | None = None, passwort: str | None = None
) -> tuple[str, str] | None:
    """Zugang laut GENESIS-Anleitung: entweder persönlicher Token (als Nutzername, Passwort leer)
    oder Nutzername/E-Mail plus Passwort des kostenlosen Kontos."""
    if token:
        return token, ""
    if nutzer and passwort:
        return nutzer, passwort
    return None


def genesis_wert(
    zugang: tuple[str, str] | str,
    tabelle: str,
    regionalschluessel: str,
    quelle: str = "regionalstatistik",
    regionalvariable: str = "GEMEIN",
    startjahr: int | None = None,
) -> dict:
    """Ruft eine GENESIS-Tabelle für eine Region als Flatfile-CSV ab (kostenloses Nutzerkonto)."""
    import requests

    nutzer, passwort = (zugang, "") if isinstance(zugang, str) else zugang
    url = f"{GENESIS[quelle]}/data/tablefile"
    daten = {
        "name": tabelle,
        "area": "all",
        "regionalvariable": regionalvariable,
        "regionalkey": regionalschluessel,
        "format": "ffcsv",
        "language": "de",
    }
    if startjahr:
        daten["startyear"] = str(startjahr)
    r = requests.post(
        url,
        headers={"User-Agent": USER_AGENT, "username": nutzer, "password": passwort},
        data=daten,
        timeout=60,
    )
    if r.status_code != 200 or r.headers.get("content-type", "").startswith("application/json"):
        raise DatenquelleFehler(genesis_meldung(r.status_code, _genesis_text(r)))
    return {"tabelle": tabelle, "quelle": quelle, "csv": r.text[:200_000]}


# Was ein HTTP-Status der GENESIS-Schnittstelle für den Nutzer bedeutet
GENESIS_HTTP_HINWEIS = {
    401: "Zugangsdaten nicht erkannt – Benutzername/Token unter Einstellungen prüfen",
    403: "kein Zugriff mit diesem Konto",
    404: "Tabelle nicht gefunden",
    429: "zu viele Anfragen – etwas später erneut versuchen",
}


def _genesis_text(r: Any) -> str:
    """Fehlertext aus der JSON-Antwort von GENESIS („Content“), sonst leer."""
    try:
        meldung = r.json()
    except ValueError:
        return ""
    return str(meldung.get("Content") or "") if isinstance(meldung, dict) else ""


def genesis_meldung(status: int, text: str) -> str:
    """Verständlicher Grund statt „HTTPError“: HTTP-Status, Bedeutung und Text des Anbieters (gekürzt)."""
    if status == 200:
        hinweis = "Anbieter meldet einen Fehler"
    elif status >= 500:
        hinweis = "Störung beim Anbieter"
    else:
        hinweis = GENESIS_HTTP_HINWEIS.get(status, "Anfrage abgelehnt")
    teile = [f"HTTP {status}: {hinweis}" if status != 200 else hinweis]
    if text:
        teile.append(f"„{text[:160]}“")
    return " – ".join(teile)


# ---------------------------------------------------------------------------
# Bewertungsvorschläge aus den Daten (vom Nutzer überschreibbar)
# ---------------------------------------------------------------------------


def _pct_de(x: float) -> str:
    return f"{x * 100:+.1f} %".replace(".", ",")


def vorschlag_bevoelkerung(t5: float | None) -> tuple[int | None, str]:
    """0–10 Punkte aus der 5-Jahres-Entwicklung."""
    if t5 is None:
        return None, "keine Zeitreihe"
    punkte = (
        10 if t5 >= 0.03 else 8 if t5 >= 0.01 else 6 if t5 >= -0.01 else 4 if t5 >= -0.03 else 2 if t5 >= -0.06 else 0
    )
    return punkte, f"Einwohner 5 J.: {_pct_de(t5)} (Wikidata)"


def vorschlag_verkehr(u: dict[str, dict] | None) -> tuple[int | None, str]:
    """0–15 Punkte aus ÖPNV-, Bahn- und Versorgungsnähe."""
    if not u:
        return None, "Umfeld nicht abgerufen"
    p = 0
    p += 5 if u["haltestelle"]["anzahl"] >= 2 else 3 if u["haltestelle"]["anzahl"] == 1 else 0
    nb = u["bahnhof"]["naechste_m"]
    p += 4 if nb is not None and nb <= 1000 else 2 if nb is not None else 0
    p += 3 if u["supermarkt"]["anzahl"] >= 2 else 2 if u["supermarkt"]["anzahl"] == 1 else 0
    p += (
        3
        if (u["arzt"]["anzahl"] + u["apotheke"]["anzahl"]) >= 2
        else 1
        if (u["arzt"]["anzahl"] + u["apotheke"]["anzahl"])
        else 0
    )
    txt = ", ".join(
        f"{v['bezeichnung']}: {v['anzahl']}" + (f" (≤{v['naechste_m']} m)" if v["naechste_m"] else "")
        for k, v in u.items()
        if k in ("haltestelle", "bahnhof", "supermarkt", "arzt")
    )
    return min(p, 15), txt + " (OpenStreetMap)"


# ---------------------------------------------------------------------------
# Gesamtabgleich mit Cache
# ---------------------------------------------------------------------------


@dataclass
class Abgleich:
    abgerufen: str
    gemeinde: dict | None = None
    bevoelkerung: list[tuple[int, int]] = field(default_factory=list)
    trend_5j: float | None = None
    trend_10j: float | None = None
    umfeld: dict | None = None
    genesis: dict | None = None
    # None = nicht abgefragt (Land nicht angebunden oder alter Cache); [] = abgefragt, Punkt in keiner Bauland-Zone
    bodenrichtwert: list[dict] | None = None
    hochwasser: dict | None = None  # Hochwasserlage.to_dict(); None = nicht abgefragt/Land nicht angebunden
    vorschlag_lage: dict = field(default_factory=dict)  # key -> (punkte, begründung)
    quellen: list[str] = field(default_factory=list)
    fehler: list[str] = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, default=str)

    @staticmethod
    def from_json(s: str) -> Abgleich:
        d = json.loads(s)
        d["bevoelkerung"] = [tuple(x) for x in d.get("bevoelkerung", [])]
        return Abgleich(**d)

    @property
    def alter_tage(self) -> int:
        return (datetime.now() - datetime.fromisoformat(self.abgerufen)).days


def cache_key(adresse: str | None, plz: str | None, ort: str | None, lat: float | None, lon: float | None) -> str:
    if lat is not None and lon is not None:
        return f"geo:{lat:.4f},{lon:.4f}"
    return "adr:" + "|".join((x or "").strip().lower() for x in (adresse, plz, ort))


def live_abgleich(
    adresse: str | None,
    plz: str | None,
    ort: str | None,
    lat: float | None = None,
    lon: float | None = None,
    storage=None,
    erzwingen: bool = False,  # noqa: ANN001
    genesis_token: str | tuple[str, str] | None = None,  # Token oder (Nutzer, Passwort)
) -> Abgleich:
    """Führt alle Abrufe aus (oder liefert den Cache, wenn jünger als ``max_alter_tage``)."""
    key = cache_key(adresse, plz, ort, lat, lon)
    max_alter = int(_cfg().get("max_alter_tage", 30))
    if storage is not None and not erzwingen:
        hit = storage.marktdaten_get(key)
        if hit:
            a = Abgleich.from_json(hit)
            if a.alter_tage <= max_alter:
                ags = (a.gemeinde or {}).get("ags")
                geaendert = False
                if genesis_token and ags and not _genesis_aktuell(a.genesis):
                    # Zugang erst nachträglich eingetragen: nur die Regionalstatistik nachholen
                    _genesis_holen(a, genesis_token, ags)
                    geaendert = True
                if a.bodenrichtwert is None and _bodenrichtwert_holen(a):
                    geaendert = True  # Cache von vor der BORIS-Anbindung: nur den Bodenrichtwert nachholen
                if _hochwasser_veraltet(a) and _hochwasser_holen(a):
                    # Cache von vor der (bundesweiten) Hochwasser-Anbindung: nur die Überschwemmungsgebiete nachholen
                    geaendert = True
                if geaendert:
                    storage.marktdaten_put(key, a.to_json())
                return a
    a = Abgleich(abgerufen=datetime.now().isoformat(timespec="seconds"))
    g: Gemeinde | None = None
    try:
        if lat is not None and lon is not None:
            g = gemeinde_aus_koordinaten(lat, lon)
            if g:
                g.genauigkeit = "koordinaten"
        else:
            g = adresse_aufloesen(adresse, plz, ort)
        if g:
            a.gemeinde = asdict(g)
            a.quellen.append("OpenStreetMap Nominatim (ODbL)")
        else:
            a.fehler.append("Adresse/Ort nicht gefunden.")
    except Exception as exc:  # noqa: BLE001 – Netzfehler sammeln, App läuft weiter
        a.fehler.append(netzfehler_text("Adresssuche", exc))
    if g and (g.ags or g.wikidata):
        try:
            a.bevoelkerung = bevoelkerung_zeitreihe(g.ags, g.wikidata)
            a.trend_5j, a.trend_10j = trend(a.bevoelkerung, 5), trend(a.bevoelkerung, 10)
            a.quellen.append("Wikidata – Einwohnerzahlen (CC0)")
        except Exception as exc:  # noqa: BLE001
            a.fehler.append(netzfehler_text("Bevölkerungsdaten", exc))
    if g and g.lat is not None and g.lon is not None:
        try:
            a.umfeld = umfeld(g.lat, g.lon)
            a.quellen.append("OpenStreetMap Overpass – Umfeld (ODbL)")
        except Exception as exc:  # noqa: BLE001
            a.fehler.append(netzfehler_text("Umfelddaten (OpenStreetMap)", exc))
    if genesis_token and g and g.ags:
        _genesis_holen(a, genesis_token, g.ags)
    _bodenrichtwert_holen(a)
    _hochwasser_holen(a)
    pb = vorschlag_bevoelkerung(a.trend_5j)
    pv = vorschlag_verkehr(a.umfeld)
    if pb[0] is not None:
        a.vorschlag_lage["bevoelkerung"] = pb
    if pv[0] is not None:
        a.vorschlag_lage["verkehr"] = pv
    if storage is not None and a.gemeinde:
        storage.marktdaten_put(key, a.to_json())
    return a


def _bodenrichtwert_holen(a: Abgleich) -> bool:
    """Bodenrichtwert am Punkt, falls das Land angebunden ist. True, wenn abgefragt wurde (auch ohne Treffer)."""
    from . import bodenrichtwert as brw

    g = a.gemeinde or {}
    if g.get("lat") is None or g.get("lon") is None or brw.dienst(g.get("bundesland")) is None:
        return False
    a.fehler = [f for f in a.fehler if not f.startswith("Bodenrichtwert")]
    try:
        a.bodenrichtwert = [b.to_dict() for b in brw.abfragen(g["lat"], g["lon"], g.get("bundesland"))]
    except Exception as exc:  # noqa: BLE001 – Netzfehler sammeln, App läuft weiter
        a.fehler.append(netzfehler_text("Bodenrichtwert (BORIS)", exc))
        return False
    q = f"BORIS {g.get('bundesland')} – Bodenrichtwerte"
    if q not in a.quellen:
        a.quellen.append(q)
    return True


def _genesis_aktuell(genesis: dict | None) -> bool:
    """True, wenn alle konfigurierten Tabellen in der neuen Form (mit Zeitreihe) vorliegen."""
    from .regionalstatistik import wert

    tabellen = _cfg().get("genesis_tabellen", {})
    return bool(genesis) and all(wert(genesis, n) for n in tabellen)


def _genesis_holen(a: Abgleich, zugang: str | tuple[str, str], ags: str) -> None:
    """Regionalstatistik je konfigurierter Tabelle; Fehler werden gesammelt, die App läuft weiter."""
    from .regionalstatistik import FormatFehler, abrufen

    a.genesis = {}
    a.fehler = [f for f in a.fehler if not f.startswith("Regionalstatistik")]
    for name, spec in _cfg().get("genesis_tabellen", {}).items():
        try:
            a.genesis[name] = abrufen(zugang, name, spec, ags)
            q = f"Regionalstatistik – Tabelle {spec['tabelle']}"
            if q not in a.quellen:
                a.quellen.append(q)
        except FormatFehler as exc:
            a.fehler.append(f"Regionalstatistik {spec.get('bezeichnung', name)}: Antwort nicht lesbar ({exc}).")
        except Exception as exc:  # noqa: BLE001 – Netz-/Anmeldefehler sammeln
            a.fehler.append(netzfehler_text(f"Regionalstatistik {spec.get('bezeichnung', name)}", exc))


def ist_veraltet(abgerufen: str | None, max_tage: int | None = None) -> bool:
    if not abgerufen:
        return True
    max_tage = max_tage if max_tage is not None else int(_cfg().get("max_alter_tage", 30))
    return datetime.now() - datetime.fromisoformat(abgerufen) > timedelta(days=max_tage)


def parameter_veraltet(heute: date | None = None) -> list[str]:
    """Rechts-/Steuerparameter, deren Stand-Datum älter als erlaubt ist."""
    d = load_defaults()
    heute = heute or date.today()
    max_tage = int(d.get("parameter_max_alter_tage", 180))
    out = []
    for name, stand in d.get("parameter_stand", {}).items():
        if (heute - date.fromisoformat(stand)).days > max_tage:
            out.append(f"{name} (Stand {date.fromisoformat(stand):%d.%m.%Y})")
    return out


def _hochwasser_veraltet(a: Abgleich) -> bool:
    """True, wenn noch nie abgefragt oder seitdem Ebenen dazugekommen sind (z. B. bundesweite Gefahrenkarten)."""
    from . import hochwasser as hw

    return a.hochwasser is None or bool(hw.fehlende_ebenen(a.hochwasser, (a.gemeinde or {}).get("bundesland")))


def _hochwasser_holen(a: Abgleich) -> bool:
    """Überschwemmungsgebiete am Punkt, falls das Land angebunden ist. True, wenn abgefragt wurde."""
    from . import hochwasser as hw

    g = a.gemeinde or {}
    if g.get("lat") is None or g.get("lon") is None or hw.dienst(g.get("bundesland")) is None:
        return False
    a.fehler = [f for f in a.fehler if not f.startswith("Hochwasser")]
    try:
        lage = hw.abfragen(g["lat"], g["lon"], g.get("bundesland"))
    except hw.HochwasserFehler as exc:
        a.fehler.append(
            f"Hochwasser (Überschwemmungsgebiete): {exc} – später „Jetzt aktualisieren“ klicken. "
            "Das heißt nicht, dass keine Gefahr besteht."
        )
        return False
    except Exception as exc:  # noqa: BLE001 – Netzfehler sammeln, App läuft weiter
        a.fehler.append(netzfehler_text("Hochwasser (Überschwemmungsgebiete)", exc))
        return False
    if lage is None:
        return False
    a.hochwasser = lage.to_dict()
    neue = [f"Überschwemmungsgebiete {g.get('bundesland')} (amtlich)"] if hw.landesdienst(g.get("bundesland")) else []
    if hw.bundesdienst():
        neue.append("Hochwassergefahrenkarten (BfG, bundesweit)")
    a.quellen += [q for q in neue if q not in a.quellen]
    return True
