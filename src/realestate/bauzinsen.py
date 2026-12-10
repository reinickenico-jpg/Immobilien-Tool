"""Bauzinsen: Effektivzinssätze der Banken für Wohnungsbaukredite (Bundesbank, MFI-Zinsstatistik).

Die Bundesbank veröffentlicht monatlich den volumengewichteten Durchschnitt der im Monat neu abgeschlossenen
Wohnungsbaukredite an private Haushalte, getrennt nach anfänglicher Zinsbindung. Das Tool holt die letzten
Monate über die öffentliche SDMX-Schnittstelle (CSV), speichert sie mit Abrufdatum und Quelle zwischen und
vergleicht den eigenen Sollzins mit der passenden Zinsbindung.

Wichtig für die Einordnung: Es sind **Effektivzinsen** (inkl. Nebenkosten wie Disagio) und **Durchschnitte über
alle privaten Haushalte** – überwiegend Eigennutzer. Ein konkretes Angebot für Kapitalanleger kann abweichen.
Fehlt der Abruf, gibt es keinen Vergleich (kein Ersatzwert). Einstellungen: ``config/defaults.json → bauzinsen``.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime

import requests

from .config import load_defaults

Abruf = Callable[[str, dict, float], str]


class BauzinsFehler(RuntimeError):
    """Abruf oder Auswertung der Bundesbank-Daten fehlgeschlagen (Text ist für Nutzer lesbar)."""


@dataclass
class Zinsreihe:
    schluessel: str
    bezeichnung: str
    bis_jahre: float | None  # obere Grenze der Zinsbindung; None = ohne Grenze bzw. „insgesamt“
    werte: list[tuple[str, float]] = field(default_factory=list)  # (Monat JJJJ-MM, Zinssatz als Anteil), aufsteigend

    @property
    def monat(self) -> str | None:
        return self.werte[-1][0] if self.werte else None

    @property
    def aktuell(self) -> float | None:
        return self.werte[-1][1] if self.werte else None

    def vor(self, monate: int) -> float | None:
        """Wert ``monate`` Beobachtungen vor dem letzten (z. B. 12 = Vorjahresmonat), sonst ``None``."""
        return self.werte[-1 - monate][1] if len(self.werte) > monate else None


@dataclass
class Bauzinsen:
    reihen: list[Zinsreihe]
    quelle: str
    nutzung: str
    abgerufen: str

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def from_json(cls, text: str) -> Bauzinsen:
        d = json.loads(text)
        reihen = [
            Zinsreihe(r["schluessel"], r["bezeichnung"], r["bis_jahre"], [tuple(w) for w in r["werte"]])
            for r in d["reihen"]
        ]
        return cls(reihen, d["quelle"], d["nutzung"], d["abgerufen"])


def cfg() -> dict:
    return load_defaults()["bauzinsen"]


def _abruf_http(url: str, params: dict, timeout: float) -> str:
    r = requests.get(url, params=params, headers={"Accept": "text/csv"}, timeout=timeout)
    r.raise_for_status()
    r.encoding = "utf-8-sig"
    return r.text


def csv_lesen(text: str) -> dict[str, list[tuple[str, float]]]:
    """Liest die CSV der Bundesbank-Schnittstelle: je Reihenschlüssel die (Monat, Anteil)-Paare, aufsteigend.

    Werte, die keine Zahl sind (z. B. „.“ für fehlend), werden ausgelassen – nie als 0 übernommen.
    """
    out: dict[str, list[tuple[str, float]]] = {}
    for zeile in csv.DictReader(io.StringIO(text.lstrip("﻿")), delimiter=";"):
        key, monat, wert = zeile.get("BBK_ID"), zeile.get("TIME_PERIOD"), zeile.get("OBS_VALUE")
        if not key or not monat or not wert:
            continue
        try:
            zahl = float(wert.replace(",", "."))
        except ValueError:
            continue
        out.setdefault(key, []).append((monat, round(zahl / 100, 6)))
    for werte in out.values():
        werte.sort()
    return out


def abrufen(abruf: Abruf | None = None, jetzt: datetime | None = None) -> Bauzinsen:
    """Holt alle konfigurierten Reihen mit einer Anfrage (leere Dimension = alle Zinsbindungen)."""
    c = cfg()
    abruf = abruf or _abruf_http
    codes = "+".join(r["code"] for r in c["reihen"])
    url = c["url"].format(bindung=codes)
    try:
        text = abruf(url, {"lastNObservations": c["beobachtungen"]}, c["zeitlimit_s"])
    except requests.RequestException as e:
        raise BauzinsFehler(f"Bundesbank nicht erreichbar ({type(e).__name__}).") from e
    daten = csv_lesen(text)
    reihen = []
    for r in c["reihen"]:
        key = c["schluessel"].format(bindung=r["code"])
        reihen.append(Zinsreihe(key, r["bezeichnung"], r["bis_jahre"], daten.get(key, [])))
    if not any(r.werte for r in reihen):
        raise BauzinsFehler("Bundesbank lieferte keine Zinswerte (Format geändert?).")
    return Bauzinsen(reihen, c["quelle"], c["nutzung"], (jetzt or datetime.now()).isoformat(timespec="seconds"))


def laden(
    get: Callable[[str], str | None],
    put: Callable[[str, str], None],
    abruf: Abruf | None = None,
    jetzt: datetime | None = None,
    erzwingen: bool = False,
) -> tuple[Bauzinsen | None, str | None]:
    """Aus dem Zwischenspeicher, solange jünger als ``cache_tage``; sonst neu abrufen.

    Liefert ``(daten, fehler)``. Schlägt der Abruf fehl, bleiben ältere gespeicherte Daten nutzbar (mit Hinweis);
    ohne gespeicherte Daten ist das Ergebnis ``None`` – es wird nichts geschätzt.
    """
    c, jetzt = cfg(), jetzt or datetime.now()
    alt: Bauzinsen | None = None
    roh = get(c["cache_key"])
    if roh:
        try:
            alt = Bauzinsen.from_json(roh)
        except (ValueError, KeyError, TypeError):
            alt = None
    if alt and not erzwingen:
        alter = jetzt - datetime.fromisoformat(alt.abgerufen)
        if alter.days < c["cache_tage"]:
            return alt, None
    try:
        neu = abrufen(abruf, jetzt)
    except BauzinsFehler as e:
        return alt, str(e) + (" Angezeigt wird der zuletzt gespeicherte Stand." if alt else "")
    put(c["cache_key"], neu.to_json())
    return neu, None


def passende_reihe(daten: Bauzinsen, zinsbindung_jahre: float | None) -> Zinsreihe | None:
    """Reihe zur Zinsbindung: kleinste Klasse, deren Obergrenze die Bindung abdeckt (ohne Werte → ``None``)."""
    if zinsbindung_jahre is None or zinsbindung_jahre <= 0:
        return None
    klassen = sorted(
        (r for r in daten.reihen if r.bis_jahre is not None or r.schluessel != _gesamt_schluessel()),
        key=lambda r: float("inf") if r.bis_jahre is None else r.bis_jahre,
    )
    for r in klassen:
        if r.bis_jahre is None or zinsbindung_jahre <= r.bis_jahre:
            return r if r.werte else None
    return None


def _gesamt_schluessel() -> str:
    c = cfg()
    return c["schluessel"].format(bindung=c["gesamt_code"])


def einordnung(sollzins: float | None, reihe: Zinsreihe | None) -> str | None:
    """Kurzer Vergleich des eigenen Sollzinses mit dem Bundesbank-Durchschnitt; ``None`` ohne beide Werte."""
    if sollzins is None or reihe is None or reihe.aktuell is None:
        return None
    diff = sollzins - reihe.aktuell
    grenze = cfg()["abweichung_hinweis"]
    if diff > grenze:
        lage = "deutlich über dem Durchschnitt – Konditionen vergleichen"
    elif diff < -grenze:
        lage = "deutlich unter dem Durchschnitt – ist der Zins schon fest zugesagt?"
    else:
        lage = "im Bereich des Durchschnitts"
    return f"{diff * 100:+.2f} Prozentpunkte, {lage}".replace(".", ",")
