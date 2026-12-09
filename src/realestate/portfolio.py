"""Portfolio und Bestand (Roadmap #17): alle gekauften Objekte und Darlehen gemeinsam betrachten.

Grundregeln:

- **Keine Doppelzählung:** Objekte werden über ihre ID gezählt. Zusätzlich wird geprüft, ob zwei Objekte
  dieselbe Inserats-ID haben. Ein Darlehen steht genau einmal in der Liste, auch wenn es mehrere Objekte
  finanziert. Seine Zinsen werden nach Kaufpreis auf diese Objekte verteilt.
- **Fehlende Werte bleiben sichtbar:** Ein Objekt ohne zugeordnetes Darlehen wird nicht still als schuldenfrei
  gerechnet. Es bekommt einen Hinweis.
- **Kaufwirkung:** Das Portfolio wird einmal mit und einmal ohne den aktuellen Kandidaten gerechnet. Der Kandidat
  wird mit seinem Modelldarlehen aus den Annahmen angesetzt.

Logik ohne Streamlit; Schwellen stehen in ``config/defaults.json → portfolio``.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import TypeVar

from pydantic import BaseModel, Field

from .config import load_defaults
from .finance import analyze
from .models import Assumptions, Property
from .prozess import erinnerungen
from .rentcompare import add_months
from .tax import gesamtsteuer, tax_analysis, zve_schaetzung

NEU_ID = "neu"  # Kennung des Modelldarlehens des Kandidaten


def einstellungen() -> dict:
    return load_defaults().get("portfolio", {})


class Darlehen(BaseModel):
    """Ein tatsächlich laufendes Darlehen. ``objekte`` = IDs der Objekte, die es finanziert."""

    id: str
    bank: str | None = None
    restschuld: float | None = None
    sollzins: float | None = None  # 0.035 = 3,5 %
    rate_monat: float | None = None
    zinsbindung_bis: date | None = None
    objekte: list[int] = Field(default_factory=list)


class PortfolioEingaben(BaseModel):
    """Gespeichert unter ``portfolio`` (eine Liste für alle Objekte)."""

    darlehen: list[Darlehen] = Field(default_factory=list)
    liquiditaet: float | None = None  # frei verfügbare Reserve für alle Objekte
    kaufdaten: dict[str, date] = Field(default_factory=dict)  # Objekt-ID (als Text) → Kaufdatum


@dataclass
class ObjektZeile:
    pid: int
    name: str
    kaufpreis: float | None
    miete_monat: float | None
    cf_ohne_kredit_monat: float | None  # nach Bewirtschaftung und Rücklagen, vor Kapitaldienst
    zinsen_jahr: float | None
    steuerergebnis: float | None
    ort: str
    weg: str  # leer = Adresse unbekannt
    hat_darlehen: bool
    region: str = ""
    kandidat: bool = False


@dataclass
class Klumpen:
    art: str  # Bank | Zinsbindung | Region | WEG
    gruppe: str
    anteil: float
    basis: str
    kritisch: bool


@dataclass
class Portfolio:
    objekte: list[ObjektZeile]
    darlehen: list[Darlehen]
    summen: dict[str, float | None]
    klumpen: list[Klumpen]
    fristen: list[tuple[date, str, str]]  # (Datum, Objekt, Was)
    hinweise: list[str] = field(default_factory=list)


def _leer(x: object) -> bool:
    """None, leerer Text, NaN oder NaT (aus Tabellen-Editoren)."""
    return x is None or (isinstance(x, str) and not x.strip()) or x != x  # noqa: PLR0124 – NaN/NaT ≠ sich selbst


def _zahl(x: object) -> float | None:
    return None if _leer(x) else float(x)  # type: ignore[arg-type]


def darlehen_aus_zeilen(zeilen: list[dict]) -> list[Darlehen]:
    """Tabellenzeilen der Oberfläche in Darlehen übersetzen. Leere Felder bleiben unbekannt (None)."""
    out = []
    for i, r in enumerate(zeilen):
        if all(_leer(v) for v in r.values()):
            continue
        zins = _zahl(r.get("Sollzins %"))
        zb = r.get("Zinsbindung bis")
        if not _leer(zb) and not isinstance(zb, date):
            zb = date.fromisoformat(str(zb)[:10])
        elif isinstance(zb, datetime):  # auch pandas.Timestamp (Datumsspalte im Editor)
            zb = zb.date()
        ids = str(r.get("Objekt-IDs") or "").replace(";", ",").split(",")
        out.append(
            Darlehen(
                id=str(r.get("Kennung")).strip() if not _leer(r.get("Kennung")) else f"D{i + 1}",
                bank=None if _leer(r.get("Bank")) else str(r.get("Bank")).strip(),
                restschuld=_zahl(r.get("Restschuld €")),
                sollzins=zins / 100 if zins is not None else None,
                rate_monat=_zahl(r.get("Rate €/Monat")),
                zinsbindung_bis=None if _leer(zb) else zb,
                objekte=[int(x) for x in ids if x.strip().isdigit()],
            )
        )
    return out


def _weg_schluessel(p: Property) -> str:
    """Gleiche Adresse (Straße + Nr. + PLZ) = gleiche WEG. Ohne Adresse: eigenes Objekt."""
    if not p.adresse:
        return ""
    a = re.sub(r"\s+", " ", p.adresse.lower()).replace("str.", "straße").strip(" ,")
    return f"{a} {p.plz or ''}".strip()


_K = TypeVar("_K")


def _anteile(werte: dict[_K, float]) -> dict[_K, float]:
    gesamt = sum(werte.values())
    return {k: v / gesamt for k, v in werte.items()} if gesamt > 0 else {}


def kandidat_darlehen(fin_darlehen: float | None, rate: float | None, ass: Assumptions, heute: date) -> Darlehen:
    f = ass.financing
    return Darlehen(
        id=NEU_ID,
        bank="neu (Bank offen)",
        restschuld=fin_darlehen,
        sollzins=f.sollzins,
        rate_monat=rate,
        zinsbindung_bis=add_months(heute, f.zinsbindung_jahre * 12),
    )


def auswerten(
    objekte: dict[int, Property],
    ass: Assumptions,
    eingaben: PortfolioEingaben,
    heute: date | None = None,
    kandidat: tuple[int | None, Property] | None = None,
    cfg: dict | None = None,
) -> Portfolio:
    """Bestand (+ optional Kandidat) zusammenrechnen."""
    heute = heute or date.today()
    c = cfg if cfg is not None else einstellungen()
    hinweise: list[str] = []

    # --- Objekte eindeutig machen -----------------------------------------------------------
    bestand: dict[int, Property] = {}
    gesehen: dict[str, int] = {}
    for pid, p in objekte.items():
        if p.listing_id and p.listing_id in gesehen:
            hinweise.append(
                f"„{p.name}“ (ID {pid}) hat dieselbe Inserats-ID wie ID {gesehen[p.listing_id]} – nur einmal gezählt."
            )
            continue
        if p.listing_id:
            gesehen[p.listing_id] = pid
        bestand[pid] = p

    darlehen = [d for d in eingaben.darlehen if d.id != NEU_ID]
    ids = [d.id for d in darlehen]
    doppelt = {i for i in ids if ids.count(i) > 1}
    if doppelt:
        hinweise.append(f"Darlehen {', '.join(sorted(doppelt))} mehrfach erfasst – nur einmal gezählt.")
        darlehen = list({d.id: d for d in darlehen}.values())

    kand_pid = None
    if kandidat is not None:
        kand_pid, kp = kandidat
        if kand_pid is not None and kand_pid in bestand:
            hinweise.append(f"„{kp.name}“ ist bereits im Bestand – nicht doppelt gezählt.")
            kandidat = None
        elif kp.listing_id and kp.listing_id in gesehen:
            hinweise.append(f"„{kp.name}“ entspricht einem Bestandsobjekt (Inserats-ID) – nicht doppelt gezählt.")
            kandidat = None

    alle: dict[int, Property] = dict(bestand)
    kand_key = None
    if kandidat is not None:
        kand_key = kand_pid if kand_pid is not None else -1
        alle[kand_key] = kandidat[1]

    fins = {pid: analyze(p, ass) for pid, p in alle.items()}
    if kand_key is not None:
        fk = fins[kand_key]
        nd = kandidat_darlehen((fk.darlehen or 0.0) + fk.darlehen2, fk.rate, ass, heute)
        nd.objekte = [kand_key]
        darlehen = [*darlehen, nd]

    # --- Darlehen den Objekten zuordnen ----------------------------------------------------
    zinsen: dict[int, float] = defaultdict(float)
    zins_bekannt: dict[int, bool] = defaultdict(lambda: True)
    zugeordnet: set[int] = set()
    for d in darlehen:
        ziel = [o for o in d.objekte if o in alle]
        fremd = [o for o in d.objekte if o not in alle]
        if fremd:
            hinweise.append(
                f"Darlehen {d.id}: Objekt-ID {', '.join(map(str, fremd))} ist nicht im Bestand – Zuordnung prüfen."
            )
        if not ziel:
            hinweise.append(f"Darlehen {d.id} ist keinem Bestandsobjekt zugeordnet – zählt nur in den Summen.")
            continue
        zugeordnet.update(ziel)
        gewichte = {o: fins[o].kosten.kaufpreis or 0.0 for o in ziel}
        verteilung = _anteile(gewichte) or {o: 1 / len(ziel) for o in ziel}
        if d.restschuld is None or d.sollzins is None:
            for o in ziel:
                zins_bekannt[o] = False
            continue
        z = d.restschuld * d.sollzins  # Näherung: Zinsen auf die aktuelle Restschuld
        for o in ziel:
            zinsen[o] += z * verteilung[o]

    zeilen: list[ObjektZeile] = []
    for pid, p in alle.items():
        fin = fins[pid]
        hat = pid in zugeordnet
        if not hat:
            hinweise.append(f"„{p.name}“: kein Darlehen zugeordnet – schuldenfrei? Sonst Darlehen erfassen.")
        cf_ohne = fin.cf_vor_steuern_monat + (fin.rate or 0.0) if fin.cf_vor_steuern_monat is not None else None
        zins_obj = zinsen.get(pid, 0.0) if zins_bekannt[pid] else None
        steuer = (
            tax_analysis(p, fin, ass.tax, zinsen_override=zins_obj).steuerergebnis if zins_obj is not None else None
        )
        zeilen.append(
            ObjektZeile(
                pid=pid,
                name=p.name or f"Objekt {pid}",
                kaufpreis=fin.kosten.kaufpreis,
                miete_monat=fin.miete.R,
                cf_ohne_kredit_monat=cf_ohne,
                zinsen_jahr=zins_obj,
                steuerergebnis=steuer,
                ort=p.ort or "unbekannt",
                region=_region(p),
                weg=_weg_schluessel(p),
                hat_darlehen=hat,
                kandidat=pid == kand_key,
            )
        )

    summen = _summen(zeilen, darlehen, eingaben.liquiditaet, ass, hinweise)
    m = int(c.get("reserve_monate_min", 6))
    raten = summen["raten_monat"]
    if eingaben.liquiditaet is None:
        hinweise.append("Liquiditätsreserve nicht erfasst – Reichweite bei Ausfällen unbekannt.")
    elif raten and eingaben.liquiditaet < m * raten:
        hinweise.append(
            f"Reserve deckt weniger als {m} Monatsraten aller Darlehen ({m * raten:,.0f} €).".replace(",", ".")
        )
    klumpen = _klumpen(zeilen, darlehen, c)
    fristen = _fristen(alle, darlehen, eingaben, ass, heute, c)
    return Portfolio(zeilen, darlehen, summen, klumpen, fristen, hinweise)


def _summe(werte: list[float | None]) -> float | None:
    """Summe nur, wenn alle Werte bekannt sind. Unbekannt wird nicht als 0 gezählt."""
    return None if any(w is None for w in werte) else sum(werte)  # type: ignore[arg-type]


def _summen(
    zeilen: list[ObjektZeile],
    darlehen: list[Darlehen],
    liquiditaet: float | None,
    ass: Assumptions,
    hinweise: list[str],
) -> dict[str, float | None]:
    raten = _summe([d.rate_monat for d in darlehen])
    rest = _summe([d.restschuld for d in darlehen])
    cf_ohne = _summe([z.cf_ohne_kredit_monat for z in zeilen])
    cf_vor = cf_ohne - raten if cf_ohne is not None and raten is not None else None
    kp = _summe([z.kaufpreis for z in zeilen])
    steuer_erg = _summe([z.steuerergebnis for z in zeilen])
    if raten is None or rest is None:
        hinweise.append("Bei mindestens einem Darlehen fehlen Rate oder Restschuld – Summen unvollständig.")

    wirkung = None
    if steuer_erg is not None:
        zve = zve_schaetzung(ass.tax)
        if ass.tax.methode == "progressiv" and zve is not None:
            wirkung = gesamtsteuer(zve, ass.tax)["gesamt"] - gesamtsteuer(max(zve + steuer_erg, 0.0), ass.tax)["gesamt"]
        else:
            wirkung = -steuer_erg * ass.tax.grenzsteuersatz_vereinfacht
    cf_nach = cf_vor + wirkung / 12 if cf_vor is not None and wirkung is not None else None

    reichweite = None
    if liquiditaet is not None and cf_nach is not None and cf_nach < 0:
        reichweite = liquiditaet / -cf_nach
    return {
        "objekte": float(len(zeilen)),
        "kaufpreise": kp,
        "miete_monat": _summe([z.miete_monat for z in zeilen]),
        "cf_ohne_kredit_monat": cf_ohne,
        "raten_monat": raten,
        "cf_vor_steuern_monat": cf_vor,
        "restschuld": rest,
        "beleihung_kaufpreis": rest / kp if rest is not None and kp else None,
        "steuerergebnis": steuer_erg,
        "steuerwirkung_jahr": wirkung,
        "cf_nach_steuern_monat": cf_nach,
        "liquiditaet": liquiditaet,
        "reichweite_monate": reichweite,
    }


def _klumpen(zeilen: list[ObjektZeile], darlehen: list[Darlehen], c: dict) -> list[Klumpen]:
    """Anteile je Gruppe. Klumpen = über der Schwelle **und** mindestens zwei Objekte bzw. Darlehen in der Gruppe.

    Ein einzelnes Objekt oder Darlehen ist kein Klumpen, auch wenn es mehr als die Hälfte ausmacht. Bei WEGs
    werden nur gemeinsame WEGs gezeigt, also gleiche Adresse bei mehreren Objekten.
    """
    schwelle = c.get("klumpen_schwelle", 0.5)
    out: list[Klumpen] = []

    def gruppen(art: str, werte: dict[str, float], anzahl: dict[str, int], basis: str, nur_mehrfach: bool) -> None:
        for g, a in sorted(_anteile(werte).items(), key=lambda x: -x[1]):
            if nur_mehrfach and anzahl[g] < 2:
                continue
            kritisch = a > schwelle and anzahl[g] >= 2 and not g.startswith("unbekannt")
            out.append(Klumpen(art, g, a, f"{basis} · {anzahl[g]} in der Gruppe", kritisch))

    bank: dict[str, float] = defaultdict(float)
    zb: dict[str, float] = defaultdict(float)
    n_bank: dict[str, int] = defaultdict(int)
    n_zb: dict[str, int] = defaultdict(int)
    for d in darlehen:
        if d.restschuld:
            b = d.bank or "unbekannte Bank"
            j = str(d.zinsbindung_bis.year) if d.zinsbindung_bis else "unbekannt"
            bank[b] += d.restschuld
            zb[j] += d.restschuld
            n_bank[b] += 1
            n_zb[j] += 1
    if len(darlehen) >= 2:
        gruppen("Bank", bank, n_bank, "Anteil an der Restschuld", False)
        gruppen("Zinsbindung", zb, n_zb, "Restschuld mit Zinsbindungsende in diesem Jahr", False)

    region: dict[str, float] = defaultdict(float)
    weg: dict[str, float] = defaultdict(float)
    n_region: dict[str, int] = defaultdict(int)
    n_weg: dict[str, int] = defaultdict(int)
    orte: dict[str, set[str]] = defaultdict(set)
    for z in zeilen:
        w = z.kaufpreis or 0.0
        r = z.region or z.ort
        region[r] += w
        n_region[r] += 1
        orte[r].add(z.ort)
        if z.weg:
            weg[z.weg] += w
            n_weg[z.weg] += 1
    if len(zeilen) >= 2:
        name = {r: f"{r} ({', '.join(sorted(orte[r]))})" if r.startswith("PLZ") else r for r in region}
        gruppen(
            "Region",
            {name[r]: v for r, v in region.items()},
            defaultdict(int, {name[r]: v for r, v in n_region.items()}),
            "Anteil am Kaufpreis",
            False,
        )
        gesamt = sum(z.kaufpreis or 0.0 for z in zeilen)
        if gesamt > 0:
            for g in [g for g in weg if n_weg[g] >= 2]:
                a = weg[g] / gesamt
                out.append(Klumpen("WEG", g, a, f"Anteil am Kaufpreis · {n_weg[g]} in der Gruppe", a > schwelle))
    return out


def _region(p: Property) -> str:
    """Region über die ersten drei PLZ-Ziffern (Stadtteile eines Ortes landen in einer Gruppe)."""
    if p.plz and len(p.plz) >= 3 and p.plz[:3].isdigit():
        return f"PLZ {p.plz[:3]}…"
    return p.ort or "unbekannt"


def _fristen(
    alle: dict[int, Property],
    darlehen: list[Darlehen],
    eingaben: PortfolioEingaben,
    ass: Assumptions,
    heute: date,
    c: dict,
) -> list[tuple[date, str, str]]:
    bis = add_months(heute, int(c.get("fristen_monate", 18)))
    out: set[tuple[date, str, str]] = set()
    for d in darlehen:
        if d.zinsbindung_bis and d.id != NEU_ID:
            wer = f"Darlehen {d.id} ({d.bank or 'Bank unbekannt'})"
            out.add((d.zinsbindung_bis, wer, "Ende Zinsbindung – Anschlussfinanzierung"))
            out.add((add_months(d.zinsbindung_bis, -36), wer, "Forward-Darlehen anfragen (ca. 3 Jahre vorher)"))
    mit_darlehen = {o for d in darlehen for o in d.objekte}
    for pid, p in alle.items():
        kd = eingaben.kaufdaten.get(str(pid))
        for was, wann in erinnerungen(p, kd, ass.financing.zinsbindung_jahre, heute):
            if pid in mit_darlehen and ("Zinsbindung" in was or "Anschlussfinanzierung" in was):
                continue  # Zinsbindung kommt aus dem tatsächlichen Darlehen
            allgemein = was.startswith(("Nebenkostenabrechnung", "Steuererklärung"))
            out.add((wann, "alle" if allgemein else (p.name or str(pid)), was))
    return sorted(x for x in out if heute <= x[0] <= bis)


@dataclass
class Kaufwirkung:
    ohne: Portfolio
    mit: Portfolio
    delta: dict[str, float | None]


def _differenz(a: float | None, b: float | None) -> float | None:
    return a - b if a is not None and b is not None else None


def kaufwirkung(
    objekte: dict[int, Property],
    ass: Assumptions,
    eingaben: PortfolioEingaben,
    kandidat: tuple[int | None, Property],
    heute: date | None = None,
    cfg: dict | None = None,
) -> Kaufwirkung:
    ohne = auswerten(objekte, ass, eingaben, heute, None, cfg)
    mit = auswerten(objekte, ass, eingaben, heute, kandidat, cfg)
    delta = {
        k: _differenz(mit.summen.get(k), ohne.summen.get(k))
        for k in (
            "objekte",
            "miete_monat",
            "raten_monat",
            "cf_vor_steuern_monat",
            "restschuld",
            "steuerwirkung_jahr",
            "cf_nach_steuern_monat",
            "beleihung_kaufpreis",
        )
    }
    return Kaufwirkung(ohne, mit, delta)
