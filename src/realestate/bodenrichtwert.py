"""Bodenrichtwert am Objektpunkt aus dem amtlichen BORIS-Dienst des Landes.

Bodenrichtwerte ermitteln die Gutachterausschüsse (§ 196 BauGB); die Länder stellen sie in BORIS bereit. Das Tool
fragt den Kartendienst (WMS ``GetFeatureInfo``) des Landes am Objektpunkt ab – übertragen werden nur die Koordinaten.
Welche Länder angebunden sind, steht in ``config/defaults.json → bodenrichtwerte.dienste`` (bisher Sachsen).

Regeln:

- **Stichtag immer mit anzeigen.** Gesucht wird vom laufenden Jahr rückwärts (``jahre_zurueck``), weil manche
  Gutachterausschüsse nur alle zwei Jahre veröffentlichen.
- **Kein Treffer ist kein Fehler:** Liegt der Punkt in keiner Bauland-Zone, gibt es keinen Wert – nie 0.
- **Nur Information.** Der Bodenrichtwert ist ein Durchschnittswert für eine Zone, kein Wert für das konkrete
  Grundstück; er fließt nicht in die Rendite ein, sondern dient der Plausibilisierung (z. B. Bodenwertanteil für die
  Kaufpreisaufteilung und damit die AfA).
"""

from __future__ import annotations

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


def merkmale_lesen(text: str) -> list[dict[str, str]]:
    """``GetFeatureInfo`` im Format ``text/plain`` (MapServer): je Feature ``SCHLUESSEL = 'wert'``-Zeilen."""
    features: list[dict[str, str]] = []
    for zeile in text.splitlines():
        if re.match(r"\s*Feature\s+\S+:", zeile):
            features.append({})
            continue
        m = re.match(r"\s+([A-Z0-9_]+)\s*=\s*'(.*)'\s*$", zeile)
        if m and features:
            features[-1][m.group(1)] = m.group(2).strip()
    return features


def zahl(text: str | None) -> float | None:
    """„2400“, „1.250“, „12,50“ → Zahl; alles andere (leer, „ohne Wert“) → None, nie 0."""
    if not text:
        return None
    t = text.strip().replace(".", "").replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def _leer(x: str | None) -> str | None:
    return x if x and x.strip() not in ("", "---") else None


def aus_merkmalen(f: dict[str, str], jahr: int, d: dict) -> Bodenrichtwert:
    web = _leer(f.get("GA_WWW"))
    return Bodenrichtwert(
        wert_qm=zahl(f.get("BODENRICHTWERT_TEXT")),
        wert_text=f.get("BODENRICHTWERT_TEXT", ""),
        stichtag=_leer(f.get("STICHTAG_TXT")),
        nutzung=_leer(f.get("NUTZUNG_TEXT")),
        entwicklungszustand=_leer(f.get("ENTWICKLUNGSZUSTAND_TEXT")),
        beitragszustand=_leer(f.get("BRZ_TEXT")),
        gutachterausschuss=_leer(f.get("GA_POST_NAME")),
        gutachterausschuss_web=(web if not web or web.startswith("http") else f"https://{web}"),
        nummer=_leer(f.get("BODENRICHTWERTNUMMER")),
        bemerkungen=_leer(f.get("BEMERKUNGEN")),
        jahr=jahr,
        quelle=d.get("quelle", "BORIS"),
        nutzung_hinweis=d.get("nutzung", ""),
        abgerufen=date.today().isoformat(),
    )


def _abruf_http(url: str, params: dict, timeout: float) -> str:
    import requests

    from .marktdaten import USER_AGENT

    r = requests.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=timeout)
    if r.status_code != 200:
        raise BodenrichtwertFehler(f"BORIS antwortet mit HTTP {r.status_code}")
    return r.text


def abfrage_parameter(layer: str, lat: float, lon: float) -> dict:
    """WMS 1.3.0 mit EPSG:4326: Achsenfolge Breite, Länge; der Punkt liegt in der Fenstermitte."""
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
        "INFO_FORMAT": "text/plain",
        "FEATURE_COUNT": 5,
    }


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
    fehler: Exception | None = None
    for jahr in range(jahr0, jahr0 - int(c.get("jahre_zurueck", 4)), -1):
        url = d["url"].format(jahr=jahr)
        try:
            text = hole(url, abfrage_parameter(d["layer"].format(jahr=jahr), lat, lon), float(c.get("zeitlimit_s", 20)))
        except Exception as exc:  # noqa: BLE001 – ein Jahr ohne Dienst ist normal, weitersuchen
            fehler = exc
            continue
        treffer = [f for f in merkmale_lesen(text) if "BODENRICHTWERT_TEXT" in f]
        if treffer:
            return [aus_merkmalen(f, jahr, d) for f in treffer]
    if fehler is not None and not isinstance(fehler, BodenrichtwertFehler):
        raise BodenrichtwertFehler(f"BORIS {bundesland} nicht erreichbar ({type(fehler).__name__})") from fehler
    return []
