"""Hochwasser: liegt der Objektpunkt in einem Überschwemmungsgebiet? (amtliche Kartendienste der Länder)

Abgefragt wird je Land ein öffentlicher ArcGIS-Kartendienst mit einer Punktabfrage – übertragen werden nur die
Koordinaten. Bisher angebunden: **Sachsen** (LfULG, Dienst ``wasser/ueg_uegef``) mit zwei Ebenen:

- **festgesetzte Überschwemmungsgebiete** (§ 76 WHG, in Sachsen § 72 SächsWG): rechtlich festgesetzt, meist
  Hochwasser mit 100-jährlicher Wahrscheinlichkeit (HQ100). Dort gelten Bau- und Nutzungsbeschränkungen
  (§ 78 WHG), Versicherung und Finanzierung sind oft schwieriger.
- **überschwemmungsgefährdete Gebiete** (§ 75 SächsWG): können bei Extremhochwasser oder Versagen von
  Schutzanlagen (Deich, Mauer) überflutet werden.

Ergebnis je Ebene: Liste der Treffer (Gewässer, Name, Nummer). Leere Liste = am Punkt kein Gebiet dieser Art.
``None`` für das ganze Ergebnis = Land nicht angebunden. Netzfehler werden als ``HochwasserFehler`` gemeldet –
nie als „kein Risiko“. Starkregen ist hier **nicht** enthalten. Einstellungen: ``config/defaults.json →
hochwasser``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime

import requests

from .config import load_defaults

Abruf = Callable[[str, dict, float], dict]


class HochwasserFehler(RuntimeError):
    """Abfrage fehlgeschlagen (Text für Nutzer lesbar)."""


@dataclass
class Gebiet:
    art: str  # Schlüssel aus der Konfiguration, z. B. "festgesetzt" oder "gefaehrdet"
    titel: str
    treffer: list[dict] = field(default_factory=list)  # je Treffer: gewaesser, name, nummer

    @property
    def betroffen(self) -> bool:
        return bool(self.treffer)


@dataclass
class Hochwasserlage:
    bundesland: str
    gebiete: list[Gebiet]
    quelle: str
    lizenz: str
    abgerufen: str

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> Hochwasserlage:
        gebiete = [Gebiet(g["art"], g["titel"], list(g.get("treffer") or [])) for g in d["gebiete"]]
        return cls(d["bundesland"], gebiete, d["quelle"], d["lizenz"], d["abgerufen"])

    def gebiet(self, art: str) -> Gebiet | None:
        return next((g for g in self.gebiete if g.art == art), None)


def cfg() -> dict:
    return load_defaults()["hochwasser"]


def dienst(bundesland: str | None) -> dict | None:
    return cfg()["dienste"].get(bundesland or "")


def angebundene_laender() -> list[str]:
    return sorted(cfg()["dienste"])


def _abruf_http(url: str, params: dict, timeout: float) -> dict:
    from .marktdaten import USER_AGENT

    r = requests.get(url, params=params, timeout=timeout, headers={"User-Agent": USER_AGENT})
    r.raise_for_status()
    return r.json()


def abfrage_parameter(lat: float, lon: float, felder: list[str]) -> dict:
    """Punktabfrage in WGS84 (x = Länge, y = Breite), ohne Geometrie."""
    return {
        "geometry": f"{lon},{lat}",
        "geometryType": "esriGeometryPoint",
        "inSR": 4326,
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": ",".join(felder),
        "returnGeometry": "false",
        "f": "json",
    }


def _treffer(antwort: dict, felder: dict[str, str]) -> list[dict]:
    if "error" in antwort:
        raise HochwasserFehler(f"Kartendienst meldet einen Fehler ({antwort['error'].get('code', '?')}).")
    if "features" not in antwort:
        raise HochwasserFehler("Kartendienst lieferte keine auswertbare Antwort.")
    out = []
    for f in antwort["features"]:
        at = f.get("attributes") or {}
        eintrag = {
            ziel: (str(at[quelle]).strip() if at.get(quelle) not in (None, "") else None)
            for ziel, quelle in felder.items()
        }
        if eintrag not in out:  # gleiche Zone mehrfach (z. B. Teilflächen) nur einmal zeigen
            out.append(eintrag)
    return out


def abfragen(
    lat: float, lon: float, bundesland: str | None, abruf: Abruf | None = None, jetzt: datetime | None = None
) -> Hochwasserlage | None:
    """Fragt alle Ebenen des Landesdienstes am Punkt ab; ``None``, wenn das Land nicht angebunden ist."""
    d = dienst(bundesland)
    if d is None:
        return None
    c = cfg()
    abruf = abruf or _abruf_http
    params = abfrage_parameter(lat, lon, list(d["felder"].values()))
    gebiete = []
    for e in d["ebenen"]:
        url = f"{d['url']}/{e['id']}/query"
        try:
            antwort = abruf(url, params, c["zeitlimit_s"])
        except (requests.RequestException, ValueError) as exc:
            raise HochwasserFehler(f"Kartendienst nicht erreichbar ({type(exc).__name__}).") from exc
        gebiete.append(Gebiet(e["art"], e["titel"], _treffer(antwort, d["felder"])))
    return Hochwasserlage(
        bundesland or "", gebiete, d["quelle"], d["lizenz"], (jetzt or datetime.now()).isoformat(timespec="seconds")
    )


RISIKO_STUFEN = ("hoch", "mittel")
"""Stufen, die als Risikohinweis in die Bewertung eingehen."""


def einstufung(lage: Hochwasserlage) -> tuple[str, str]:
    """(Stufe, Text) für Anzeige und Risiko: "hoch" (festgesetzt), "mittel" (gefährdet) oder "unauffällig"."""
    texte = cfg()["einstufung"]
    for art, stufe in (("festgesetzt", "hoch"), ("gefaehrdet", "mittel")):
        g = lage.gebiet(art)
        if g is not None and g.betroffen:
            return stufe, texte[stufe]
    return "unauffällig", texte["unauffällig"]


def stufe_aus_abgleich(roh: dict | None) -> str | None:
    """Stufe aus dem gespeicherten Live-Abgleich (``Abgleich.hochwasser``); None = nicht abgefragt."""
    if not roh:
        return None
    return einstufung(Hochwasserlage.from_dict(roh))[0]


def risikohinweis(stufe: str | None) -> str | None:
    """Text für „Stärken & Risiken“ bei festgesetztem oder gefährdetem Gebiet, sonst None."""
    if stufe in RISIKO_STUFEN:
        return str(cfg()["einstufung"][stufe])
    return None
