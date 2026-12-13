"""Standortbewertung (Roadmap #13): Makro-, Mikro- und Zukunftsscore mit Datenabdeckung und Quellen.

Datengrundlage, je Indikator mit Quelle und Stand:

- **Live-Abgleich** (``marktdaten.Abgleich``): Gemeinde, Einwohnerentwicklung (Wikidata), Umfeld-POIs
  (OpenStreetMap) und die Genauigkeit des gefundenen Punkts.
- **KI-Standortrecherche** (gespeichert, untrusted): Arbeitslosen- und Leerstandsquote, Bevölkerungstrend als
  Rückfall.
- **Eigene Angaben** (``StandortEingaben``): Lärm, Hochwasser, Marktliquidität, Bevölkerungsprognose,
  Neubau-Konkurrenz; eigene Quoten haben Vorrang vor Zensus und KI.
- **Zensus 2022** (``zensus.ZensusLage`` als Dict, amtlich): Leerstandsquote der Region (Makro), Mietniveau und
  Leerstand im Umfeld (Mikro, nur mit genauem Punkt). Vorrang vor der KI-Recherche.
- **Kreisraster** (``kreisraster.KreisWert``, vom Nutzer bestätigter Kreis): BBSR-Bevölkerungsprognose 2045 aus einem
  importierten PDF (Sekundärquelle) für den Indikator Bevölkerungsprognose; eigene Einschätzung hat Vorrang.

Jeder Indikator bekommt 0–1 Punkte; ein Teilscore (0–100) ist der gewichtete Mittelwert der *vorhandenen*
Indikatoren. Die **Abdeckung** ist der Anteil des Gewichts mit Daten. Unter ``mindest_abdeckung`` gibt es keinen
Score, nur die Indikatoren – fehlende Werte zählen nie als 0.

**Mikroscore nur mit genauem Punkt:** Ohne Hausnummer bzw. eigene Koordinaten bezieht sich das Umfeld auf den
Ortsmittelpunkt. Dann wird kein Mikroscore berechnet (Abnahme #13), und der Gesamtscore entfällt ebenfalls.
Grenzwerte und Gewichte: ``config/defaults.json → standort``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel

from . import regionalstatistik as rs
from .config import load_defaults
from .kreisraster import KreisWert
from .marktdaten import STOERFAKTOREN
from .models import Property

GENAU = ("adresse", "koordinaten")
BEREICHE = ("makro", "mikro", "zukunft")
NAMEN = {
    "bevoelkerung_5j": "Einwohnerentwicklung 5 Jahre",
    "bevoelkerung_10j": "Einwohnerentwicklung 10 Jahre",
    "arbeitslosenquote": "Arbeitslosenquote",
    "leerstandsquote": "Leerstandsquote",
    "marktliquiditaet": "Marktliquidität (Wiederverkauf)",
    "oepnv": "ÖPNV (Haltestelle, Bahnhof)",
    "versorgung": "Versorgung (Supermarkt, Arzt, Apotheke, Krankenhaus)",
    "gruen": "Grün und Spielplatz",
    "stoerfaktoren": "Störfaktoren (Spielhalle, Casino, Wettbüro, Rotlicht)",
    "bildung": "Kita und Schule",
    "laerm": "Lärm",
    "hochwasser": "Hochwasser/Starkregen",
    "bevoelkerungsprognose": "Bevölkerungsprognose",
    "neubau_konkurrenz": "Neubau-Konkurrenz",
    "mietniveau": "Mietniveau Umfeld vs. Region (Zensus)",
    "leerstand_umfeld": "Leerstand im Umfeld (Zensus)",
}
OSM = "OpenStreetMap Overpass (ODbL)"


def _cfg() -> dict:
    return load_defaults().get("standort", {})


class StandortEingaben(BaseModel):
    """Eigene Angaben je Objekt (gespeichert unter ``standort:<id>``); leer = unbekannt."""

    laerm: str | None = None
    hochwasser: str | None = None
    marktliquiditaet: str | None = None
    bevoelkerungsprognose: str | None = None
    neubau_konkurrenz: str | None = None
    kreis_raster: str | None = None  # bestätigter Kreis im importierten Kreisraster („Bundesland|Name“)
    arbeitslosenquote: float | None = None  # in %
    leerstandsquote: float | None = None  # in %
    quellen: dict[str, str] = {}  # Feld -> Quelle (z. B. "Hochwasserkarte Land, 12/2026")


@dataclass
class Indikator:
    key: str
    name: str
    wert: str  # Anzeige
    punkte: float | None  # 0–1; None = unbekannt bzw. nicht verwertbar
    gewicht: float
    quelle: str | None = None
    stand: str | None = None


@dataclass
class Teilscore:
    name: str
    score: float | None  # 0–100
    abdeckung: float  # 0–1
    indikatoren: list[Indikator]
    grund: str | None = None  # warum kein Score


@dataclass
class Zielgruppe:
    gruppe: str
    einheiten: int
    passung: str


@dataclass
class Standort:
    makro: Teilscore
    mikro: Teilscore
    zukunft: Teilscore
    gesamt: float | None
    genauigkeit: str | None
    zielgruppen: list[Zielgruppe]
    quellen: list[str] = field(default_factory=list)
    hinweise: list[str] = field(default_factory=list)


def _als_dict(abgleich: Any) -> dict | None:
    if abgleich is None or isinstance(abgleich, dict):
        return abgleich
    return json.loads(abgleich.to_json())


def _schwelle(wert: float | None, stufen: list[list[float]], hoeher_besser: bool) -> float | None:
    if wert is None:
        return None
    for grenze, pkt in stufen:
        if (wert >= grenze) if hoeher_besser else (wert <= grenze):
            return float(pkt)
    return 0.0


def _pct(x: float | None, vorzeichen: bool = False) -> str:
    if x is None:
        return "unbekannt"
    return (f"{x * 100:+.1f} %" if vorzeichen else f"{x * 100:.1f} %").replace(".", ",")


def teilscore(name: str, indikatoren: list[Indikator], grund: str | None = None) -> Teilscore:
    gesamt = sum(i.gewicht for i in indikatoren)
    mit = [i for i in indikatoren if i.punkte is not None]
    abdeckung = sum(i.gewicht for i in mit) / gesamt if gesamt else 0.0
    if grund:
        return Teilscore(name, None, abdeckung, indikatoren, grund)
    if not mit or abdeckung < float(_cfg().get("mindest_abdeckung", 0.5)):
        return Teilscore(name, None, abdeckung, indikatoren, f"zu wenig Daten (Abdeckung {abdeckung:.0%})")
    score = sum(i.punkte * i.gewicht for i in mit if i.punkte is not None) / sum(i.gewicht for i in mit) * 100
    return Teilscore(name, score, abdeckung, indikatoren)


def _oepnv(u: dict) -> float:
    h, b = u["haltestelle"]["anzahl"], u["bahnhof"]["naechste_m"]
    return max(1.0 if h >= 2 else 0.6 if h == 1 else 0.0, 1.0 if b is not None and b <= 1000 else 0.6 if b else 0.0)


def _anzahl(u: dict, k: str) -> int | None:
    """Anzahl im Radius; None, wenn die Kategorie im (älteren) Abgleich noch nicht abgefragt wurde."""
    v = u.get(k)
    return None if v is None else int(v["anzahl"])


def _versorgung(u: dict) -> float:
    gesund = u["arzt"]["anzahl"] + u["apotheke"]["anzahl"]
    basis = min(u["supermarkt"]["anzahl"], 2) / 2 * 0.6 + min(gesund, 2) / 2 * 0.4
    kh = _anzahl(u, "krankenhaus")
    if kh is None:  # älterer Abgleich ohne Krankenhaus – bisherige Formel
        return basis
    return basis * 0.85 + (0.15 if kh else 0.0)


def _gruen(u: dict) -> float | None:
    n = _anzahl(u, "gruen")
    return None if n is None else 1.0 if n >= 2 else 0.6 if n == 1 else 0.2


def _stoerfaktoren(u: dict) -> float | None:
    """Spielhallen, Casinos, Wettbüros, Rotlicht im Nahbereich drücken Wohnwert und Mieterqualität."""
    werte = [_anzahl(u, k) for k in STOERFAKTOREN]
    if any(w is None for w in werte):
        return None
    n = sum(w or 0 for w in werte)
    return 1.0 if n == 0 else 0.4 if n == 1 else 0.0


def _bildung(u: dict) -> float:
    return (0.5 if u["kita"]["anzahl"] else 0.0) + (0.5 if u["schule"]["anzahl"] else 0.0)


def genauigkeit(prop: Property, abgleich: dict | None) -> str | None:
    g = (abgleich or {}).get("gemeinde") or {}
    if g.get("genauigkeit"):
        return g["genauigkeit"]
    if abgleich and prop.lat is not None and prop.lon is not None:
        return "koordinaten"
    return None  # alter Abgleich ohne Angabe – vorsichtig als ungenau behandeln


def zielgruppen(prop: Property, umfeld: dict | None) -> list[Zielgruppe]:
    """Zielgruppen aus den Wohnungsgrößen; Passung nur mit genauem Umfeld."""
    stufen = _cfg().get("zielgruppen", [])
    zaehler: dict[str, int] = {}
    for u in prop.units:
        if not u.wohnflaeche:
            gruppe = "unbekannt (Wohnfläche fehlt)"
        else:
            gruppe = next((g for grenze, g in stufen if grenze is None or u.wohnflaeche <= grenze), "unbekannt")
        zaehler[gruppe] = zaehler.get(gruppe, 0) + 1
    out = []
    for gruppe, n in zaehler.items():
        if umfeld is None:
            passung = "Umfeld unbekannt oder ungenau"
        elif "Familien" in gruppe:
            passung = "Kita/Schule in der Nähe" if _bildung(umfeld) >= 1 else "Kita oder Schule fehlt im Radius"
        elif "Studierende" in gruppe or "Singles" in gruppe:
            passung = "ÖPNV gut erreichbar" if _oepnv(umfeld) >= 1 else "ÖPNV schwach – Nachfrage prüfen"
        else:
            passung = "–"
        out.append(Zielgruppe(gruppe, n, passung))
    return out


def bewerten(
    prop: Property,
    abgleich: Any = None,
    recherche: dict | None = None,
    eingaben: StandortEingaben | None = None,
    zensus: dict | None = None,
    kreis: KreisWert | None = None,
    kreis_quelle: str | None = None,
) -> Standort:
    """``abgleich``: ``marktdaten.Abgleich`` oder dessen JSON-Dict; ``recherche``: ``daten`` der KI-Recherche.

    ``kreis``: vom Nutzer bestätigter Kreis aus dem Kreisraster, ``kreis_quelle`` dessen Quellenangabe.
    """
    c = _cfg()
    w = c.get("gewichte", {})
    sw = c.get("schwellen", {})
    st = c.get("stufen", {})
    e = eingaben or StandortEingaben()
    a = _als_dict(abgleich)
    r = recherche or {}
    stand_a = (a or {}).get("abgerufen", "")[:10] or None
    stand_r = r.get("abgerufen")
    quellen: list[str] = list((a or {}).get("quellen", []))
    hinweise: list[str] = []

    def ind(bereich: str, key: str, wert: str, punkte: float | None, quelle: str | None, stand: str | None = None):
        return Indikator(key, NAMEN[key], wert, punkte, float(w.get(bereich, {}).get(key, 0)), quelle, stand)

    def eigen(bereich: str, key: str) -> Indikator:
        v = getattr(e, key)
        p = st.get(key, {}).get(v) if v else None
        return ind(bereich, key, v or "unbekannt", p, e.quellen.get(key) or ("eigene Angabe" if v else None))

    z = zensus or {}
    stand_z = z.get("stichtag")

    def zwert(feld: str) -> float | None:
        return (z.get(feld) or {}).get("wert")

    gen_daten = (a or {}).get("genesis")

    def quote(key: str, ki_feld: str, zensus_feld: str | None = None, genesis_feld: str | None = None) -> Indikator:
        eig = getattr(e, key)
        gw = rs.wert(gen_daten, genesis_feld) if genesis_feld else None
        if eig is not None:
            v, q, s = eig, e.quellen.get(key) or "eigene Angabe", None
        elif gw is not None:
            v, q, s = gw["wert"], f"Regionalstatistik, Kreis {gw['schluessel']} ({gw['jahr']})", gw["jahr"]
        elif zensus_feld and zwert(zensus_feld) is not None:
            k = z[zensus_feld]
            v, q, s = k["wert"], f"Zensus 2022 (Destatis), Umkreis {k['radius_m'] / 1000:.0f} km", stand_z
        elif r.get(ki_feld) is not None:
            v, q, s = r[ki_feld], "KI-Recherche – Quelle prüfen", stand_r
        else:
            v, q, s = None, None, None
        wert = "unbekannt" if v is None else f"{v:.1f} %".replace(".", ",")
        return ind("makro", key, wert, _schwelle(v, sw.get(key, []), hoeher_besser=False), q, s)

    # Makro
    t5 = (a or {}).get("trend_5j")
    q5 = "Wikidata (CC0)" if t5 is not None else None
    if t5 is None and r.get("bevoelkerung_trend_prozent_5j") is not None:
        t5, q5 = r["bevoelkerung_trend_prozent_5j"] / 100, "KI-Recherche – Quelle prüfen"
    makro = teilscore(
        "Makrolage (Gemeinde/Region)",
        [
            ind(
                "makro",
                "bevoelkerung_5j",
                _pct(t5, True),
                _schwelle(t5, sw.get("bevoelkerung_5j", []), True),
                q5,
                stand_a if q5 and q5.startswith("Wikidata") else stand_r if q5 else None,
            ),
            quote("arbeitslosenquote", "arbeitslosenquote_prozent", genesis_feld="arbeitslosenquote"),
            quote("leerstandsquote", "leerstandsquote_prozent", "leerstand_makro"),
            eigen("makro", "marktliquiditaet"),
        ],
    )

    # Mikro – nur mit hausnummerngenauem Punkt
    gen = genauigkeit(prop, a)
    u = (a or {}).get("umfeld")
    genau = gen in GENAU
    grund = None
    if not a:
        grund = "kein Live-Abgleich – Adresse erfassen und Standortdaten abrufen"
    elif not genau:
        grund = {
            "strasse": "nur Straße gefunden, keine Hausnummer",
            "ort": "nur Ort/PLZ gefunden",
        }.get(gen or "", "Genauigkeit des Abgleichs unbekannt – Live-Abgleich aktualisieren")
        grund = f"kein Mikroscore: {grund}; Umfeldzahlen beziehen sich nicht auf das Objekt"
    nutz = u if genau else None
    mikro = teilscore(
        "Mikrolage (Adresse)",
        [
            ind(
                "mikro",
                "oepnv",
                _umfeld_text(u, ("haltestelle", "bahnhof")),
                _oepnv(nutz) if nutz else None,
                OSM if u else None,
                stand_a if u else None,
            ),
            ind(
                "mikro",
                "versorgung",
                _umfeld_text(u, ("supermarkt", "arzt", "apotheke", "krankenhaus")),
                _versorgung(nutz) if nutz else None,
                OSM if u else None,
                stand_a if u else None,
            ),
            ind(
                "mikro",
                "bildung",
                _umfeld_text(u, ("kita", "schule")),
                _bildung(nutz) if nutz else None,
                OSM if u else None,
                stand_a if u else None,
            ),
            ind(
                "mikro",
                "gruen",
                _umfeld_text(u, ("gruen",)),
                _gruen(nutz) if nutz else None,
                OSM if u and "gruen" in u else None,
                stand_a if u else None,
            ),
            ind(
                "mikro",
                "stoerfaktoren",
                _stoer_text(u),
                _stoerfaktoren(nutz) if nutz else None,
                OSM if u and "spielhalle" in u else None,
                stand_a if u else None,
            ),
            eigen("mikro", "laerm"),
            eigen("mikro", "hochwasser"),
            _mietniveau(z, genau, ind, sw, stand_z),
            _leerstand_umfeld(z, genau, ind, sw, stand_z),
        ],
        grund,
    )
    if a and u is None:
        hinweise.append("Umfelddaten (OpenStreetMap) fehlen – Mikrolage nur aus eigenen Angaben.")

    # Zukunft
    t10 = (a or {}).get("trend_10j")
    zukunft = teilscore(
        "Zukunft (Entwicklung)",
        [
            ind(
                "zukunft",
                "bevoelkerung_10j",
                _pct(t10, True),
                _schwelle(t10, sw.get("bevoelkerung_10j", []), True),
                "Wikidata (CC0)" if t10 is not None else None,
                stand_a if t10 is not None else None,
            ),
            _prognose(e, eigen, ind, sw, kreis, kreis_quelle),
            _neubau(e, eigen, ind, sw, gen_daten),
        ],
    )

    gg = c.get("gesamt_gewichte", {})
    teile = {"makro": makro, "mikro": mikro, "zukunft": zukunft}
    gesamt = None
    if all(t.score is not None for t in teile.values()):
        gesamt = sum(t.score * gg.get(k, 0) for k, t in teile.items()) / sum(gg.get(k, 0) for k in teile)
    else:
        hinweise.append("Gesamtscore erst, wenn Makro-, Mikro- und Zukunftsscore berechenbar sind.")
    if r:
        quellen.append(f"KI-Standortrecherche vom {stand_r or '–'} (Angaben mit Quelle prüfen)")
    if z and not all(z.get(k) is None for k in ("miete_makro", "leerstand_makro")):
        quellen.append("Zensus 2022, Statistisches Bundesamt (Destatis), dl-de/by-2-0 – Stichtag 15.05.2022")
    if gen_daten and any(rs.wert(gen_daten, n) for n in gen_daten):
        quellen.append(rs.QUELLE)
    if kreis is not None and e.bevoelkerungsprognose is None:
        quellen.append(kreis_quelle or "Kreisraster (Sekundärquelle)")
    if any(getattr(e, k) is not None for k in StandortEingaben.model_fields if k not in ("quellen", "kreis_raster")):
        quellen.append("eigene Angaben")
    return Standort(makro, mikro, zukunft, gesamt, gen, zielgruppen(prop, nutz), quellen, hinweise)


def _prognose(
    e: StandortEingaben, eigen: Any, ind: Any, sw: dict, kreis: KreisWert | None, quelle: str | None
) -> Indikator:
    """Bevölkerungsprognose: eigene Einschätzung hat Vorrang, sonst BBSR-Prognose 2045 des bestätigten Kreises."""
    if e.bevoelkerungsprognose is not None or kreis is None:
        return eigen("zukunft", "bevoelkerungsprognose")
    text = f"{_pct(kreis.bevoelkerung_2045, True)} bis 2045 gegenüber 2022 (Note {kreis.zukunft_note}, {kreis.name})"
    punkte = _schwelle(kreis.bevoelkerung_2045, sw.get("bevoelkerungsprognose_2045", []), hoeher_besser=True)
    return ind("zukunft", "bevoelkerungsprognose", text, punkte, quelle or "Kreisraster (Sekundärquelle)")


def _neubau(e: StandortEingaben, eigen: Any, ind: Any, sw: dict, genesis: dict | None) -> Indikator:
    """Neubau-Konkurrenz: eigene Einschätzung hat Vorrang, sonst Neubauquote des Kreises (Regionalstatistik)."""
    if e.neubau_konkurrenz is not None:
        return eigen("zukunft", "neubau_konkurrenz")
    nq = rs.neubauquote(genesis)
    if nq is None:
        return eigen("zukunft", "neubau_konkurrenz")

    def tsd(x: float) -> str:
        return f"{x:,.0f}".replace(",", ".")

    text = (
        f"{_de(nq['quote'])} % des Bestands pro Jahr neu gebaut (Ø {nq['jahre']}: "
        f"{tsd(nq['fertig_je_jahr'])} Wohnungen bei {tsd(nq['bestand'])} Bestand, Kreis {nq['schluessel']})"
    )
    punkte = _schwelle(nq["quote"], sw.get("neubauquote", []), hoeher_besser=False)
    return ind(
        "zukunft", "neubau_konkurrenz", text, punkte, f"Regionalstatistik, Kreis {nq['schluessel']}", nq["jahre"][-4:]
    )


def _de(x: float, stellen: int = 2) -> str:
    return f"{x:.{stellen}f}".replace(".", ",")


def _mietniveau(z: dict, genau: bool, ind: Any, sw: dict, stand: str | None) -> Indikator:
    """Durchschnittsmiete im Umkreis (100 m-Raster) im Verhältnis zur Region – höher = gefragtere Lage."""
    mi, ma = z.get("miete_mikro") or {}, z.get("miete_makro") or {}
    if not genau or mi.get("wert") is None or not ma.get("wert"):
        return ind("mikro", "mietniveau", "unbekannt", None, None)
    v = mi["wert"] / ma["wert"]
    text = (
        f"{_de(mi['wert'])} €/m² im Umkreis {mi['radius_m']} m vs. {_de(ma['wert'])} €/m² Region "
        f"({_de((v - 1) * 100, 0)} %)"
    )
    return ind("mikro", "mietniveau", text, _schwelle(v, sw.get("mietniveau", []), True), "Zensus 2022", stand)


def _leerstand_umfeld(z: dict, genau: bool, ind: Any, sw: dict, stand: str | None) -> Indikator:
    lm = z.get("leerstand_mikro") or {}
    if not genau or lm.get("wert") is None:
        return ind("mikro", "leerstand_umfeld", "unbekannt", None, None)
    text = f"{_de(lm['wert'], 1)} % (Mittel der 1-km-Zellen im Umkreis {_de(lm['radius_m'] / 1000, 1)} km)"
    punkte = _schwelle(lm["wert"], sw.get("leerstandsquote", []), hoeher_besser=False)
    return ind("mikro", "leerstand_umfeld", text, punkte, "Zensus 2022", stand)


def _stoer_text(u: dict | None) -> str:
    if not u or any(k not in u for k in STOERFAKTOREN):
        return "unbekannt (Live-Abgleich aktualisieren)" if u else "unbekannt"
    if not any(u[k]["anzahl"] for k in STOERFAKTOREN):
        return f"keine im Umkreis von {u[STOERFAKTOREN[0]]['radius_m']} m"
    return _umfeld_text(u, STOERFAKTOREN)


def _umfeld_text(u: dict | None, keys: tuple[str, ...]) -> str:
    if not u:
        return "unbekannt"
    teile = []
    for k in keys:
        v = u.get(k)
        if v:
            teile.append(f"{v['bezeichnung']}: {v['anzahl']}" + (f" (≤{v['naechste_m']} m)" if v["naechste_m"] else ""))
    return ", ".join(teile) or "unbekannt"
