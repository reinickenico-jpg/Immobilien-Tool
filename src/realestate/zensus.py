"""Zensus 2022: Nettokaltmiete je m² und Leerstandsquote im 100-m- und 1-km-Raster – amtlich und kostenlos.

Quelle: Statistisches Bundesamt (Destatis), Zensus 2022, Gitterdaten; Lizenz: Datenlizenz Deutschland –
Namensnennung – Version 2.0 (dl-de/by-2-0). Stichtag 15.05.2022. Die Daten sind **Bestandsmieten** (alle vermieteten
Wohnungen), keine Angebotsmieten – sie zeigen das Mietniveau einer Lage, nicht den heute erzielbaren Neuvertrag.

Die ZIP-Dateien (je 10–16 MB) werden einmal auf Knopfdruck in den Datenordner geladen; danach läuft alles offline.
Für einen Punkt werden die Zellen im Umkreis gelesen:

- **Mikrolage:** 100-m-Zellen im Umkreis von ``mikro_radius_m`` (Standard 500 m),
- **Makrolage:** 1-km-Zellen im Umkreis von ``makro_radius_m`` (Standard 10 km).

Mieten werden mit der Zahl der Wohnungen je Zelle gewichtet. Für die Leerstandsquote liegt keine Wohnungszahl vor –
sie ist der einfache Mittelwert der Zellen (so beschriftet). Zellen ohne Wert (Geheimhaltung „–“) fehlen, nie 0.

Koordinaten: ETRS89-LAEA (EPSG:3035), ohne zusätzliche Bibliothek nach Snyder (1987) umgerechnet.
"""

from __future__ import annotations

import csv
import io
import math
import zipfile
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .config import load_defaults

QUELLE = "Zensus 2022, Statistisches Bundesamt (Destatis), dl-de/by-2-0"
STICHTAG = "2022-05-15"
BASIS = "https://www.destatis.de/static/DE/zensus/gitterdaten/"
DATEIEN = {
    "miete": "Durchschnittliche_Nettokaltmiete_und_Anzahl_der_Wohnungen.zip",
    "leerstand": "Leerstandsquote_in_Gitterzellen.zip",
}
MAX_DOWNLOAD_MB = 40  # Schutz gegen unerwartet große Antworten

# GRS80 / ETRS89-LAEA (EPSG:3035)
_A = 6378137.0
_F = 1 / 298.257222101
_E2 = 2 * _F - _F * _F
_E = math.sqrt(_E2)
_LAT0, _LON0 = math.radians(52.0), math.radians(10.0)
_FE, _FN = 4321000.0, 3210000.0


def _q(phi: float) -> float:
    s = math.sin(phi)
    return (1 - _E2) * (s / (1 - _E2 * s * s) - (1 / (2 * _E)) * math.log((1 - _E * s) / (1 + _E * s)))


_QP = _q(math.pi / 2)
_RQ = _A * math.sqrt(_QP / 2)
_BETA0 = math.asin(_q(_LAT0) / _QP)
_D = _A * (math.cos(_LAT0) / math.sqrt(1 - _E2 * math.sin(_LAT0) ** 2)) / (_RQ * math.cos(_BETA0))


def laea(lat: float, lon: float) -> tuple[float, float]:
    """WGS84/ETRS89 Grad → EPSG:3035 (x = Ost, y = Nord) in Metern."""
    beta = math.asin(_q(math.radians(lat)) / _QP)
    dl = math.radians(lon) - _LON0
    b = _RQ * math.sqrt(2 / (1 + math.sin(_BETA0) * math.sin(beta) + math.cos(_BETA0) * math.cos(beta) * math.cos(dl)))
    x = _FE + b * _D * math.cos(beta) * math.sin(dl)
    y = _FN + (b / _D) * (math.cos(_BETA0) * math.sin(beta) - math.sin(_BETA0) * math.cos(beta) * math.cos(dl))
    return x, y


def laea_invers(x: float, y: float) -> tuple[float, float]:
    """EPSG:3035 → (lat, lon) in Grad."""
    dx, dy = (x - _FE) / _D, _D * (y - _FN)
    rho = math.hypot(dx, dy)
    if rho == 0:
        return math.degrees(_LAT0), math.degrees(_LON0)
    c = 2 * math.asin(rho / (2 * _RQ))
    beta = math.asin(math.cos(c) * math.sin(_BETA0) + dy * math.sin(c) * math.cos(_BETA0) / rho)
    lon = _LON0 + math.atan2(
        (x - _FE) * math.sin(c),
        _D * rho * math.cos(_BETA0) * math.cos(c) - _D * _D * (y - _FN) * math.sin(_BETA0) * math.sin(c),
    )
    e4, e6 = _E2 * _E2, _E2**3
    lat = (
        beta
        + (_E2 / 3 + 31 * e4 / 180 + 517 * e6 / 5040) * math.sin(2 * beta)
        + (23 * e4 / 360 + 251 * e6 / 3780) * math.sin(4 * beta)
        + (761 * e6 / 45360) * math.sin(6 * beta)
    )
    return math.degrees(lat), math.degrees(lon)


@dataclass
class Zelle:
    x: float  # Mittelpunkt, EPSG:3035
    y: float
    wert: float
    anzahl: float | None = None  # Wohnungen (nur Miete)


@dataclass
class Kennzahl:
    wert: float | None
    zellen: int
    wohnungen: float | None
    radius_m: int
    aufloesung: str  # „100 m“ / „1 km“
    gewichtet: bool


@dataclass
class ZensusLage:
    miete_mikro: Kennzahl | None = None
    miete_makro: Kennzahl | None = None
    leerstand_mikro: Kennzahl | None = None
    leerstand_makro: Kennzahl | None = None
    quelle: str = QUELLE
    stichtag: str = STICHTAG
    hinweise: list[str] = field(default_factory=list)

    def als_dict(self) -> dict:
        return asdict(self)

    @property
    def leer(self) -> bool:
        return not any(
            k and k.wert is not None
            for k in (self.miete_mikro, self.miete_makro, self.leerstand_mikro, self.leerstand_makro)
        )


def _cfg() -> dict:
    return load_defaults().get("zensus", {})


def ordner(daten_ordner: Path) -> Path:
    return daten_ordner / "zensus"


def vorhanden(daten_ordner: Path) -> dict[str, bool]:
    return {k: (ordner(daten_ordner) / name).is_file() for k, name in DATEIEN.items()}


def herunterladen(daten_ordner: Path, get: Callable[[str], bytes] | None = None) -> list[str]:
    """Lädt fehlende ZIP-Dateien. ``get`` (URL → Bytes) ist für Tests austauschbar. Rückgabe: Meldungen."""
    ziel = ordner(daten_ordner)
    ziel.mkdir(parents=True, exist_ok=True)
    meldungen = []
    for key, name in DATEIEN.items():
        pfad = ziel / name
        if pfad.is_file():
            continue
        daten = (get or _download)(BASIS + name)
        if not zipfile.is_zipfile(io.BytesIO(daten)):
            raise ValueError(f"{name}: keine gültige ZIP-Datei erhalten")
        tmp = pfad.with_suffix(".part")
        tmp.write_bytes(daten)
        tmp.replace(pfad)
        meldungen.append(f"Zensus-Daten „{key}“ geladen ({len(daten) / 1e6:.1f} MB)")
    return meldungen


def _download(url: str) -> bytes:
    import requests

    from .marktdaten import USER_AGENT

    with requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=120, stream=True) as r:
        r.raise_for_status()
        teile, groesse = [], 0
        for stueck in r.iter_content(1 << 20):
            groesse += len(stueck)
            if groesse > MAX_DOWNLOAD_MB * 1024 * 1024:
                raise ValueError(f"Download größer als {MAX_DOWNLOAD_MB} MB – abgebrochen")
            teile.append(stueck)
    return b"".join(teile)


def _zahl(s: str) -> float | None:
    s = (s or "").strip().replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None  # „–“ = geheim/kein Wert


def _anzahl(s: str) -> float | None:
    """Wohnungszahl: ganze Zahl, Tausender mit Komma oder Punkt („1,243“ = 1.243 Wohnungen)."""
    s = (s or "").strip().replace(",", "").replace(".", "")
    return float(s) if s.isdigit() else None


def zellen(zip_pfad: Path, aufloesung: str, x: float, y: float, radius_m: float) -> list[Zelle]:
    """Zellen (Mittelpunkt im Umkreis) einer Rasterdatei; ``aufloesung`` „100m“ oder „1km“."""
    r2 = radius_m * radius_m
    out: list[Zelle] = []
    with zipfile.ZipFile(zip_pfad) as z:
        name = next(n for n in z.namelist() if n.endswith(f"_{aufloesung}-Gitter.csv"))
        with z.open(name) as roh:
            leser = csv.reader(io.TextIOWrapper(roh, encoding="utf-8-sig"), delimiter=";")
            kopf = next(leser)
            ix, iy = 1, 2
            iw = 3
            ia = next((i for i, k in enumerate(kopf) if k.lower().startswith("anzahl")), None)
            for zeile in leser:
                try:
                    cx, cy = float(zeile[ix]), float(zeile[iy])
                except (ValueError, IndexError):
                    continue
                if (cx - x) ** 2 + (cy - y) ** 2 > r2:
                    continue
                w = _zahl(zeile[iw])
                if w is None:
                    continue
                n = _anzahl(zeile[ia]) if ia is not None else None
                out.append(Zelle(cx, cy, w, n))
    return out


def _kennzahl(zs: list[Zelle], radius_m: int, aufloesung: str) -> Kennzahl:
    gewichtet = bool(zs) and all(z.anzahl for z in zs)
    if not zs:
        wert, wohnungen = None, None
    elif gewichtet:
        wohnungen = sum(z.anzahl or 0 for z in zs)
        wert = sum(z.wert * (z.anzahl or 0) for z in zs) / wohnungen
    else:
        wohnungen, wert = None, sum(z.wert for z in zs) / len(zs)
    return Kennzahl(wert, len(zs), wohnungen, radius_m, aufloesung, gewichtet)


def lagedaten(lat: float, lon: float, daten_ordner: Path, mit_mikro: bool = True) -> ZensusLage:
    """Mietniveau und Leerstand um einen Punkt. ``mit_mikro=False``, wenn der Punkt nur der Ortsmittelpunkt ist."""
    c = _cfg()
    rm, rk = int(c.get("mikro_radius_m", 500)), int(c.get("makro_radius_m", 10000))
    x, y = laea(lat, lon)
    lage = ZensusLage()
    d = ordner(daten_ordner)
    miete, leer = d / DATEIEN["miete"], d / DATEIEN["leerstand"]
    if miete.is_file():
        lage.miete_makro = _kennzahl(zellen(miete, "1km", x, y, rk), rk, "1 km")
        if mit_mikro:
            lage.miete_mikro = _kennzahl(zellen(miete, "100m", x, y, rm), rm, "100 m")
    if leer.is_file():
        lage.leerstand_makro = _kennzahl(zellen(leer, "1km", x, y, rk), rk, "1 km")
        if mit_mikro:
            lage.leerstand_mikro = _kennzahl(zellen(leer, "1km", x, y, max(rm, 1500)), max(rm, 1500), "1 km")
    if not mit_mikro:
        lage.hinweise.append("Mikrolage nicht berechnet: Punkt ist nur der Ortsmittelpunkt (Hausnummer fehlt).")
    return lage


def flaechen(zip_pfad: Path, lat: float, lon: float, radius_m: float, aufloesung: str = "1km") -> list[dict]:
    """Zellen als Quadrate (Ecken in lat/lon) für die Karte: {id, wert, anzahl, ring}."""
    x, y = laea(lat, lon)
    halb = 50.0 if aufloesung == "100m" else 500.0
    out = []
    for i, z in enumerate(zellen(zip_pfad, aufloesung, x, y, radius_m)):
        ecken = [(z.x - halb, z.y - halb), (z.x + halb, z.y - halb), (z.x + halb, z.y + halb), (z.x - halb, z.y + halb)]
        ring = [list(reversed(laea_invers(ex, ey))) for ex, ey in ecken]  # [lon, lat]
        ring.append(ring[0])
        out.append({"id": str(i), "wert": z.wert, "anzahl": z.anzahl, "ring": ring})
    return out
