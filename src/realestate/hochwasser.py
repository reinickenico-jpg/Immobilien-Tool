"""Hochwasser: liegt der Objektpunkt in einem Überschwemmungsgebiet? (amtliche Kartendienste)

Abgefragt werden öffentliche ArcGIS-Kartendienste mit einer Punktabfrage – übertragen werden nur die Koordinaten.

- **Bundesweit** (``hochwasser.bundesweit``): Hochwassergefahrenkarten nach EU-Hochwasserrisikomanagement-Richtlinie
  (§ 74 WHG), von den Ländern erstellt und von der Bundesanstalt für Gewässerkunde (BfG) zusammengeführt.
  Überflutungsflächen für Flusshochwasser bei häufigem Hochwasser (HQhäufig), 100-jährlichem Hochwasser (HQ100)
  und Extremhochwasser (HQextrem) sowie dieselben Szenarien für Küstenhochwasser. Sie zeigen die Gefahr, nicht die
  rechtliche Festsetzung; HQ100-Flächen sind aber in der Regel als Überschwemmungsgebiet festzusetzen (§ 76 WHG).
- **Je Land** (``hochwasser.dienste``), zusätzlich: rechtlich **festgesetzte** und **überschwemmungsgefährdete**
  Gebiete. Bisher Sachsen (LfULG, ``wasser/ueg_uegef``; § 72 und § 75 SächsWG).

Ergebnis je Ebene: Liste der Treffer. Leere Liste = am Punkt kein Gebiet dieser Art. ``None`` für das ganze Ergebnis =
kein Dienst konfiguriert. Netz- und Dienstfehler werden (nach ``wiederholungen`` weiteren Versuchen) als
``HochwasserFehler`` gemeldet – nie als „kein Risiko“. Starkregen ist hier **nicht** enthalten.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime

import requests

from .config import load_defaults

Abruf = Callable[[str, dict, float], dict]

UNBEKANNTE_JAEHRLICHKEIT = ("999", "9999")
"""Platzhalter der BfG-Daten für „Wiederkehrintervall nicht angegeben“ (neben negativen Werten wie -9999)."""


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
    """Dienst des Landes, sonst der bundesweite (falls aktiv); None = nichts konfiguriert."""
    return cfg()["dienste"].get(bundesland or "") or bundesdienst()


def landesdienst(bundesland: str | None) -> dict | None:
    return cfg()["dienste"].get(bundesland or "")


def bundesdienst() -> dict | None:
    b = cfg().get("bundesweit") or {}
    return b if b.get("aktiv") else None


def dienste_fuer(bundesland: str | None) -> list[dict]:
    """Alle abzufragenden Dienste: erst der des Landes (Festsetzung), dann der bundesweite (Gefahrenkarten)."""
    return [d for d in (cfg()["dienste"].get(bundesland or ""), bundesdienst()) if d]


def fehlende_ebenen(roh: dict, bundesland: str | None) -> list[str]:
    """Gebietsarten, die heute abgefragt würden, im gespeicherten Ergebnis aber fehlen."""
    da = {g["art"] for g in roh.get("gebiete", [])}
    return [e["art"] for d in dienste_fuer(bundesland) for e in d["ebenen"] if e["art"] not in da]


def treffer_text(t: dict) -> str:
    """Ein Treffer lesbar: Gewässer/Name und Gebietsnummer (Landesdienst) oder Jährlichkeit und Stand (BfG)."""
    teile = []
    name = t.get("gewaesser") or t.get("name")
    if name:
        teile.append(name + (f" (Gebiet {t['nummer']})" if t.get("nummer") else ""))
    j = t.get("jaehrlichkeit") or ""
    if re.fullmatch(r">?\d+(--\d+)?", j) and j not in UNBEKANNTE_JAEHRLICHKEIT:
        teile.append(f"Wiederkehrintervall {j.replace('--', '–')} Jahre")
    if t.get("geschuetzt") == "Y":
        teile.append("Schutzanlagen berücksichtigt")
    if t.get("stand"):
        teile.append(f"Kartenstand {t['stand']}")
    return ", ".join(teile) or "ohne weitere Angaben"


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


def _ebene_url(d: dict, e: dict) -> str:
    return f"{e.get('url') or d['url'] + '/' + str(e['id'])}/query"


def _abfrage_mit_wiederholung(abruf: Abruf, url: str, params: dict, timeout: float, versuche: int) -> dict:
    """Einzelne Dienste antworten gelegentlich mit Fehler 500 – erst nach mehreren Versuchen gilt das als Fehler."""
    letzter: HochwasserFehler | None = None
    for _ in range(versuche):
        try:
            antwort = abruf(url, params, timeout)
        except (requests.RequestException, ValueError) as exc:
            letzter = HochwasserFehler(f"Kartendienst nicht erreichbar ({type(exc).__name__}).")
            letzter.__cause__ = exc
            continue
        if "error" in antwort:
            letzter = HochwasserFehler(f"Kartendienst meldet einen Fehler ({antwort['error'].get('code', '?')}).")
            continue
        return antwort
    assert letzter is not None
    raise letzter


def abfragen(
    lat: float, lon: float, bundesland: str | None, abruf: Abruf | None = None, jetzt: datetime | None = None
) -> Hochwasserlage | None:
    """Fragt alle Ebenen aller passenden Dienste am Punkt ab; ``None``, wenn kein Dienst konfiguriert ist."""
    dienste = dienste_fuer(bundesland)
    if not dienste:
        return None
    c = cfg()
    abruf = abruf or _abruf_http
    versuche = 1 + int(c.get("wiederholungen", 0))
    gebiete = []
    for d in dienste:
        params = abfrage_parameter(lat, lon, list(d["felder"].values()))
        for e in d["ebenen"]:
            antwort = _abfrage_mit_wiederholung(abruf, _ebene_url(d, e), params, c["zeitlimit_s"], versuche)
            gebiete.append(Gebiet(e["art"], e["titel"], _treffer(antwort, d["felder"])))
    return Hochwasserlage(
        bundesland or "",
        gebiete,
        "; ".join(d["quelle"] for d in dienste),
        "; ".join(d["lizenz"] for d in dienste),
        (jetzt or datetime.now()).isoformat(timespec="seconds"),
    )


RISIKO_STUFEN = ("hoch", "mittel")
"""Stufen, die als Risikohinweis in die Bewertung eingehen."""


def einstufung(lage: Hochwasserlage) -> tuple[str, str]:
    """(Stufe, Text) für Anzeige und Risiko: "hoch", "mittel" oder "unauffällig".

    Reihenfolge und Stufe je Gebietsart stehen in ``hochwasser.arten``; der Text nennt die schwerste betroffene Art.
    """
    c = cfg()
    for art, spec in c["arten"].items():
        g = lage.gebiet(art)
        if g is not None and g.betroffen:
            return spec["stufe"], spec["text"]
    return "unauffällig", c["einstufung"]["unauffällig"]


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
