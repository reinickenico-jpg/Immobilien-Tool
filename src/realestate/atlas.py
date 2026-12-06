"""Rendite-Preisatlas: Standortübersicht mit Kaufpreis/m², Miete/m² und Bruttorendite.

Datenquellen (jeweils gekennzeichnet):
- eigene Analysen (Inseratsdaten, Stand Abrufdatum)
- historische Vergleichsobjekte (nicht erneut verifiziert)
- eigene Recherche / CSV-Import (z. B. Mietspiegel, Statistikämter, Gutachterausschüsse)
Es werden keine Marktwerte erfunden; leere Felder bleiben leer.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Callable

from .extract import parse_de_number

ATLAS_FIELDS = [
    "ort",
    "plz",
    "bundesland",
    "lat",
    "lon",
    "kaufpreis_qm",
    "miete_qm",
    "bevoelkerung_trend_pct",
    "leerstand_pct",
    "arbeitslosenquote_pct",
    "mietspiegel_qm",
    "quelle",
    "stand",
    "typ",
    "notiz",
]

# Ungefähre Ortsmittelpunkte (WGS84, ca.) – nur für Kartendarstellung, keine Adressen.
ORT_KOORDINATEN: dict[str, tuple[float, float]] = {
    "Bockau": (50.54, 12.68),
    "Großkugel": (51.43, 12.08),
    "Chemnitz": (50.83, 12.92),
    "Chemnitz Gablenz": (50.83, 12.96),
    "Losheim am See": (49.51, 6.75),
    "Losheim-Wahlen": (49.48, 6.68),
    "Marburg": (50.81, 8.77),
    "Magdeburg": (52.13, 11.63),
    "Magdeburg Hasselbachplatz": (52.12, 11.63),
    "Magdeburg Stadtfeld": (52.13, 11.60),
    "Erfurt": (50.98, 11.03),
    "Pulheim": (50.99, 6.81),
    "Pulheim Brauweiler": (50.96, 6.78),
    "Leipzig": (51.34, 12.37),
    "Leipzig Gohlis-Süd": (51.36, 12.37),
    "Hof": (50.32, 11.92),
    "Halle (Saale)": (51.48, 11.97),
    "Halle Wörmlitz": (51.46, 11.95),
    "Schorfheide": (52.90, 13.70),
    "Schorfheide Lichterfelde": (52.89, 13.75),
    "Altenmarkt an der Alz": (48.00, 12.54),
    "Ilmenau": (50.68, 10.92),
}


def yield_from_qm(kaufpreis_qm: float | None, miete_qm: float | None) -> float | None:
    if not kaufpreis_qm or miete_qm is None:
        return None
    return miete_qm * 12 / kaufpreis_qm


def enrich(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        r = dict(r)
        for k in (
            "lat",
            "lon",
            "kaufpreis_qm",
            "miete_qm",
            "bevoelkerung_trend_pct",
            "leerstand_pct",
            "arbeitslosenquote_pct",
            "mietspiegel_qm",
        ):
            v = r.get(k)
            if isinstance(v, str):
                v = v.strip()
                if v in ("", "None"):
                    r[k] = None
                elif k in ("lat", "lon"):
                    r[k] = float(v.replace(",", "."))
                else:
                    r[k] = parse_de_number(v)
        if (r.get("lat") is None or r.get("lon") is None) and r.get("ort") in ORT_KOORDINATEN:
            r["lat"], r["lon"] = ORT_KOORDINATEN[r["ort"]]
            r["koordinaten_hinweis"] = "Ortsmittelpunkt (ca.)"
        r["bruttorendite"] = yield_from_qm(r.get("kaufpreis_qm"), r.get("miete_qm"))
        r["faktor"] = (1 / r["bruttorendite"]) if r["bruttorendite"] else None
        out.append(r)
    return out


def from_analysis(
    name: str,
    ort: str | None,
    bundesland: str | None,
    lat: float | None,
    lon: float | None,
    kaufpreis: float | None,
    miete_monat: float | None,
    wohnflaeche: float | None,
    quelle: str,
    stand: str,
    typ: str = "Eigene Analyse",
) -> dict:
    return {
        "ort": ort or name,
        "objekt": name,
        "bundesland": bundesland,
        "lat": lat,
        "lon": lon,
        "kaufpreis_qm": kaufpreis / wohnflaeche if kaufpreis and wohnflaeche else None,
        "miete_qm": miete_monat / wohnflaeche if miete_monat is not None and wohnflaeche else None,
        "bruttorendite_objekt": (miete_monat * 12 / kaufpreis) if kaufpreis and miete_monat else None,
        "kaufpreis": kaufpreis,
        "miete_monat": miete_monat,
        "quelle": quelle,
        "stand": stand,
        "typ": typ,
    }


def to_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=ATLAS_FIELDS, delimiter=";", extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow(r)
    return buf.getvalue()


def from_csv(text: str) -> list[dict]:
    sample = text[:2000]
    delim = ";" if sample.count(";") >= sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    return [{k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if k} for row in reader]


# --- Ortsmittelpunkte über OpenStreetMap (nur auf Knopfdruck, Ergebnis gecacht) --------------------------------
ORTSPUNKT_PREFIX = "ortspunkt:"
ORTSPUNKT_QUELLE = "OpenStreetMap Nominatim (ODbL)"


def ortsschluessel(plz: str | None, ort: str | None) -> str | None:
    """Cache-Schlüssel je Ort; None, wenn weder PLZ noch Ort bekannt (dann nichts nachschlagen)."""
    plz, ort = (plz or "").strip(), (ort or "").strip()
    return f"{ORTSPUNKT_PREFIX}{plz}|{ort.lower()}" if (plz or ort) else None


def ohne_koordinaten(punkte: list[dict]) -> list[dict]:
    return [p for p in punkte if p.get("lat") is None or p.get("lon") is None]


def ortspunkte_anwenden(punkte: list[dict], cache_get: Callable[[str], str | None]) -> None:
    """Gecachte Ortsmittelpunkte bei Punkten ohne Koordinaten eintragen (kein Netzabruf)."""
    for p in ohne_koordinaten(punkte):
        key = ortsschluessel(p.get("plz"), p.get("ort"))
        roh = cache_get(key) if key else None
        if not roh:
            continue
        d = json.loads(roh)
        p["lat"], p["lon"] = d["lat"], d["lon"]
        p["koordinaten_hinweis"] = f"Ortsmittelpunkt (ca.), {d['quelle']}, abgerufen {d['abgerufen']}"


def ortspunkte_nachschlagen(
    punkte: list[dict],
    cache_get: Callable[[str], str | None],
    cache_put: Callable[[str, str], None],
    aufloesen: Callable[[str | None, str | None], tuple[float, float] | None],
    heute: str,
) -> tuple[int, list[str]]:
    """Fehlende Ortsmittelpunkte einmal je Ort nachschlagen. Rückgabe: (gefunden, Meldungen).

    Übertragen werden nur PLZ und Ortsname. Fehler (Netz, Dienst) werden gesammelt, nicht geworfen."""
    gefunden, meldungen, erledigt = 0, [], set()
    for p in ohne_koordinaten(punkte):
        key = ortsschluessel(p.get("plz"), p.get("ort"))
        if not key or key in erledigt or cache_get(key):
            continue
        erledigt.add(key)
        name = p.get("ort") or p.get("plz")
        try:
            treffer = aufloesen(p.get("plz"), p.get("ort"))
        except Exception as exc:  # noqa: BLE001 – Netzfehler dürfen die Seite nie abbrechen
            meldungen.append(f"{name}: nicht abrufbar ({type(exc).__name__})")
            continue
        if treffer is None:
            meldungen.append(f"{name}: kein Treffer – Koordinaten unter „Standortdaten pflegen“ eintragen")
            continue
        cache_put(
            key, json.dumps({"lat": treffer[0], "lon": treffer[1], "quelle": ORTSPUNKT_QUELLE, "abgerufen": heute})
        )
        gefunden += 1
    ortspunkte_anwenden(punkte, cache_get)
    return gefunden, meldungen
