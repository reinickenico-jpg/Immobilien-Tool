"""Wertentwicklung von Eigentumswohnungen im Kreistyp (amtlicher Preisindex) als Vorschlag für die Wertsteigerung.

Das Statistische Bundesamt veröffentlicht vierteljährlich Preisindizes für Eigentumswohnungen nach fünf
siedlungsstrukturellen Kreistypen (Statistischer Bericht „Preisindizes für Wohnimmobilien: Vierteljahresergebnisse
nach Kreistypen“, EVAS 61262). Welcher Kreis zu welchem Typ gehört, steht in der Raumgliederung des BBSR. Beides
liegt als ``data/preisindex_wohnimmobilien.json`` bei und wird mit ``tabelle_aus_berichten`` aus den beiden
Excel-Dateien erzeugt (``scripts/build_preisindex.py``).

Regeln:

- **Kreistyp, nicht Ort.** Der Index gilt für alle Kreise eines Typs (z. B. alle kreisfreien Großstädte außer den
  sieben Metropolen). Eine Preisentwicklung je Stadt gibt es amtlich nicht.
- **Nur Vorschlag.** Die Prognose rechnet weiter mit der eingestellten Wertsteigerung; übernommen wird nur auf
  Knopfdruck. Vorgeschlagen wird vorsichtig der niedrigste Jahreswert der betrachteten Zeiträume.
- **Vergangenheit, nominal.** Die Raten enthalten die Inflation und sagen nichts Sicheres über die Zukunft.
- **Nie raten.** Fehlt der Gemeindeschlüssel oder ist der Kreis unbekannt, gibt es keinen Vorschlag.
"""

from __future__ import annotations

import io
import json
import re
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

from .config import load_defaults
from .pfade import programmordner

DATEINAME = "preisindex_wohnimmobilien.json"
METROPOLE = "metropole"
# Kreistypen der Raumgliederung des BBSR (Siedlungsstruktureller Kreistyp, Kennziffer 1–4) plus die sieben
# Metropolen, die das Statistische Bundesamt getrennt ausweist
KREISTYPEN = {
    METROPOLE: "Metropole (Berlin, Hamburg, München, Köln, Frankfurt am Main, Stuttgart, Düsseldorf)",
    "1": "kreisfreie Großstadt",
    "2": "städtischer Kreis",
    "3": "ländlicher Kreis mit Verdichtungsansätzen",
    "4": "dünn besiedelter ländlicher Kreis",
}
# Kreisschlüssel (5-stellig) der Metropolen laut Bezeichnung im Statistischen Bericht
METROPOLEN = {
    "11000": "Berlin",
    "02000": "Hamburg",
    "09162": "München",
    "05315": "Köln",
    "06412": "Frankfurt am Main",
    "08111": "Stuttgart",
    "05111": "Düsseldorf",
}
# Erstes Wort der Kreistyp-Bezeichnung im Statistischen Bericht → Schlüssel
_BERICHT_TYP = {"metropolen": METROPOLE, "kreisfreie": "1", "städtische": "2", "ländliche": "3", "dünn": "4"}
_ETW_BLATT = "csv-61262-b01"  # Preisindizes für Eigentumswohnungen nach Kreistypen, Vierteljahre
_BBSR_BLATT = "Kreisreferenz"
_BBSR_KREIS = re.compile(r"^KRS\d{4}$")
_BBSR_TYP = re.compile(r"^KTU\d{4}$")  # Siedlungsstruktureller Kreistyp (4 Typen)


class PreisindexFehler(RuntimeError):
    """Tabelle fehlt oder ist unlesbar – die Oberfläche zeigt einen Hinweis, nie einen Absturz."""


class FormatFehler(ValueError):
    """Eine der Quelldateien hat nicht den erwarteten Aufbau."""


@dataclass(frozen=True)
class Wertentwicklung:
    kreis: str  # 5-stelliger Kreisschlüssel
    kreistyp: str
    kreistyp_name: str
    stand: str  # Berichtsquartal, z. B. „2. Vierteljahr 2026“
    raten: dict[int, float | None]  # Zeitraum in Jahren → durchschnittliche Veränderung pro Jahr
    vorschlag: float | None  # niedrigster vorhandener Jahreswert, gerundet
    vorschlag_jahre: int | None  # Zeitraum, aus dem der Vorschlag stammt
    quelle: str
    abgerufen: str


def cfg() -> dict:
    return load_defaults().get("preisindex", {})


def datei() -> Path:
    """Ort der Tabelle: im Programmordner – im Windows-Programm der Entpack-Ordner (``_internal``)."""
    return programmordner() / "data" / DATEINAME


@lru_cache(maxsize=1)
def tabelle() -> dict:
    pfad = datei()
    try:
        return json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PreisindexFehler(f"Preisindex-Tabelle nicht lesbar ({pfad.name}): {exc.__class__.__name__}") from exc


def kreis_aus_ags(ags: str | None) -> str | None:
    """Gemeindeschlüssel (8-stellig, auch mit Leerzeichen) → Kreisschlüssel (5-stellig); sonst None."""
    ziffern = re.sub(r"\D", "", ags or "")
    return ziffern[:5] if len(ziffern) >= 5 else None


def kreistyp(kreis: str | None, t: dict | None = None) -> str | None:
    if not kreis:
        return None
    if kreis in METROPOLEN:
        return METROPOLE
    return (t or tabelle())["kreise"].get(kreis)


def jahresrate(reihe: list[list[Any]], jahre: int) -> float | None:
    """Durchschnittliche Veränderung pro Jahr vom gleichen Quartal vor ``jahre`` Jahren bis zum letzten Quartal.

    ``reihe``: [[Jahr, Quartal, Indexwert], …]. None, wenn das Vergleichsquartal fehlt."""
    werte = {(int(j), int(q)): float(w) for j, q, w in reihe}
    if not werte or jahre <= 0:
        return None
    letzt = max(werte)
    basis = werte.get((letzt[0] - jahre, letzt[1]))
    if not basis or basis <= 0:
        return None
    return float((werte[letzt] / basis) ** (1 / jahre) - 1)


def ermitteln(ags: str | None) -> Wertentwicklung | None:
    """Wertentwicklung im Kreistyp der Gemeinde; None, wenn der Kreis nicht eindeutig zuzuordnen ist."""
    t = tabelle()
    kreis = kreis_aus_ags(ags)
    typ = kreistyp(kreis, t)
    reihe = t["etw"].get(typ or "")
    if not kreis or not typ or not reihe:
        return None
    c = cfg()
    raten = {j: jahresrate(reihe, j) for j in c.get("zeitraeume_jahre", [5, 10])}
    vorhanden = [(r, j) for j, r in raten.items() if r is not None]
    vorschlag, vorschlag_jahre = min(vorhanden) if vorhanden else (None, None)
    if vorschlag is not None:
        vorschlag = round(vorschlag, c.get("rundung_stellen", 3))
    return Wertentwicklung(
        kreis=kreis,
        kreistyp=typ,
        kreistyp_name=KREISTYPEN[typ],
        stand=t["stand"],
        raten=raten,
        vorschlag=vorschlag,
        vorschlag_jahre=vorschlag_jahre,
        quelle=t["quelle"],
        abgerufen=t["abgerufen"],
    )


def _pct(x: float | None) -> str:
    return "–" if x is None else f"{x * 100:+.1f} %".replace(".", ",")


def kurztext(w: Wertentwicklung) -> str:
    """Eine Zeile für die Prognose-Einstellungen, z. B. „kreisfreie Großstadt: 5 J. +1,6 % · 10 J. +4,8 % pro Jahr“."""
    raten = " · ".join(f"{j} J. {_pct(r)}" for j, r in w.raten.items())
    typ = "Metropole" if w.kreistyp == METROPOLE else w.kreistyp_name
    return f"Eigentumswohnungen im Kreistyp {typ}: {raten} pro Jahr (Destatis, {w.stand})"


def weicht_ab(w: Wertentwicklung, aktuell: float) -> bool:
    """True, wenn es einen Vorschlag gibt und er (nach Rundung) von der eingestellten Wertsteigerung abweicht."""
    return w.vorschlag is not None and abs(w.vorschlag - aktuell) >= 10 ** -cfg().get("rundung_stellen", 3) / 2


def vorschlag_text(w: Wertentwicklung, aktuell: float) -> str:
    """Begründung des Vorschlags im Vergleich zur eingestellten Wertsteigerung."""
    if w.vorschlag is None:
        return "Zu wenige Quartale für einen Vorschlag – Wertsteigerung selbst einschätzen."
    basis = f"Vorschlag {_pct(w.vorschlag)} pro Jahr: der niedrigere Wert der Zeiträume ({w.vorschlag_jahre} Jahre)."
    if not weicht_ab(w, aktuell):
        return basis + " Entspricht der eingestellten Wertsteigerung."
    richtung = "über" if aktuell > w.vorschlag else "unter"
    return basis + f" Eingestellt sind {_pct(aktuell)} – das liegt {richtung} der Entwicklung im Kreistyp."


def verlauf(typ: str, t: dict | None = None) -> tuple[list[str], list[float]]:
    """Quartalsbeschriftungen („2016 Q1“) und Indexwerte einer Reihe für das Diagramm."""
    reihe = (t or tabelle())["etw"].get(typ, [])
    return [f"{j} Q{q}" for j, q, _ in reihe], [float(w) for _, _, w in reihe]


def veraltet(t: dict | None = None, heute: date | None = None) -> bool:
    """True, wenn die mitgelieferte Tabelle älter ist als ``preisindex.daten_max_alter_tage``."""
    t = t or tabelle()
    alter = ((heute or date.today()) - date.fromisoformat(t["abgerufen"])).days
    return alter > cfg().get("daten_max_alter_tage", 400)


def _zahl(x: Any) -> float | None:
    """Indexwert aus der Excel-Zelle; Sonderzeichen („.“, „…“, „-“) → None."""
    if isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    try:
        return float(str(x).strip().replace(",", "."))
    except ValueError:
        return None


def etw_reihen(blatt: list[tuple[Any, ...]]) -> tuple[dict[str, list[list[Any]]], str]:
    """CSV-Blatt „csv-61262-b01“ → {Kreistyp: [[Jahr, Quartal, Index], …]} und das letzte Berichtsquartal.

    Kommt ein Quartal in einer Reihe doppelt vor, ist die Zuordnung unklar – es wird ausgelassen statt geraten."""
    if not blatt:
        raise FormatFehler("Blatt mit den Indexwerten ist leer")
    kopf = [str(k or "").strip() for k in blatt[0]]
    try:
        i_typ = kopf.index("Siedlungsstruktureller_Kreistyp")
        i_q, i_j, i_w = kopf.index("Vierteljahr"), kopf.index("Jahr"), kopf.index("Indexwert")
    except ValueError as exc:
        raise FormatFehler(f"Spalte fehlt im Blatt {_ETW_BLATT}: {exc}") from exc
    roh: dict[str, dict[tuple[int, int], list[float]]] = {}
    for zeile in blatt[1:]:
        if len(zeile) <= max(i_typ, i_q, i_j, i_w) or not zeile[i_typ]:
            continue
        typ = _BERICHT_TYP.get(str(zeile[i_typ]).split()[0].casefold())
        quartal = re.match(r"\s*([1-4])\.", str(zeile[i_q] or ""))
        jahr = re.fullmatch(r"\s*(\d{4})\s*", str(zeile[i_j] or ""))
        wert = _zahl(zeile[i_w])
        if typ and quartal and jahr and wert is not None and wert > 0:
            roh.setdefault(typ, {}).setdefault((int(jahr.group(1)), int(quartal.group(1))), []).append(wert)
    reihen = {typ: [[j, q, w[0]] for (j, q), w in sorted(werte.items()) if len(w) == 1] for typ, werte in roh.items()}
    if set(reihen) != set(KREISTYPEN):
        raise FormatFehler(f"Kreistypen unvollständig: {sorted(reihen)}")
    letzt = max(max((j, q) for j, q, _ in r) for r in reihen.values())
    return reihen, f"{letzt[1]}. Vierteljahr {letzt[0]}"


def kreistypen_bbsr(blatt: list[tuple[Any, ...]]) -> dict[str, str]:
    """Blatt „Kreisreferenz“ der BBSR-Raumgliederung → {Kreisschlüssel (5-stellig): Kreistyp 1–4}."""
    if not blatt:
        raise FormatFehler("Kreisreferenz ist leer")
    kopf = [str(k or "").strip() for k in blatt[0]]
    i_kreis = next((i for i, k in enumerate(kopf) if _BBSR_KREIS.match(k)), None)
    i_typ = next((i for i, k in enumerate(kopf) if _BBSR_TYP.match(k)), None)
    if i_kreis is None or i_typ is None:
        raise FormatFehler("Spalten Kreis (KRSjjjj) oder Kreistyp (KTUjjjj) fehlen in der Kreisreferenz")
    kreise: dict[str, str] = {}
    for zeile in blatt[1:]:
        schluessel = re.sub(r"\D", "", str(zeile[i_kreis] or ""))
        typ = str(zeile[i_typ] or "").strip()
        if len(schluessel) == 8 and typ in KREISTYPEN:
            kreise[schluessel[:5]] = typ
    if len(kreise) < 300:  # Deutschland hat rund 400 Kreise; weniger heißt: falsches Blatt oder falsche Spalte
        raise FormatFehler(f"nur {len(kreise)} Kreise mit Kreistyp gefunden")
    return kreise


def _blatt(daten: bytes, name: str) -> list[tuple[Any, ...]]:
    from openpyxl import load_workbook

    try:
        wb = load_workbook(io.BytesIO(daten), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001 – openpyxl wirft je nach Defekt sehr unterschiedliche Fehler
        raise FormatFehler(f"Excel-Datei nicht lesbar: {exc.__class__.__name__}") from exc
    if name not in wb.sheetnames:
        raise FormatFehler(f"Blatt „{name}“ fehlt")
    return [tuple(z) for z in wb[name].iter_rows(values_only=True)]


def tabelle_aus_berichten(destatis: bytes, bbsr: bytes, abgerufen: str) -> dict:
    """Erzeugt den Inhalt von ``data/preisindex_wohnimmobilien.json`` aus den beiden Excel-Dateien.

    Dateiinhalte sind untrusted data: übernommen werden nur Zahlen und bekannte Kreistypen."""
    reihen, stand = etw_reihen(_blatt(destatis, _ETW_BLATT))
    return {
        "_hinweis": "Erzeugt mit scripts/build_preisindex.py (realestate.preisindex.tabelle_aus_berichten). "
        "Vierteljährlich neu erzeugen, wenn das Statistische Bundesamt einen neuen Bericht veröffentlicht.",
        "quelle": "Statistisches Bundesamt (Destatis), Statistischer Bericht „Preisindizes für Wohnimmobilien: "
        "Vierteljahresergebnisse nach Kreistypen“ (EVAS 61262), Preisindizes für Eigentumswohnungen; "
        "Kreistypen: BBSR, Laufende Raumbeobachtung (Datenlizenz Deutschland – Namensnennung – 2.0)",
        "stand": stand,
        "abgerufen": abgerufen,
        "etw": reihen,
        "kreise": kreistypen_bbsr(_blatt(bbsr, _BBSR_BLATT)),
    }
