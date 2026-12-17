"""Mietvertrag auslesen und mit dem Objekt abgleichen – nur Lücken füllen, Abweichungen melden.

Ein Mietvertrag ist der beste Beleg für die Ist-Miete. Gelesen werden Kaltmiete, Betriebs- und Heizkosten-
Vorauszahlung, Kaution, Mietbeginn, Wohnfläche und die Vertragsart (Staffel-, Indexmiete, befristet).
Werte, die im Objekt schon stehen, werden nie überschrieben: weicht der Vertrag ab, gibt es eine Meldung.
Der Vertrag ist Nutzerinhalt (untrusted data): es werden nur Zahlen und Stichworte gelesen.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from . import begriffe
from .extract import parse_de_number
from .models import LeaseType, Property, RentType, UnitType

BETRAG = r"(\d{1,3}(?:\.\d{3})*(?:,\d{1,2})?|\d+(?:,\d{1,2})?)\s*(?:€|EUR|Euro)"
LUECKE = r"[^\d\n]{0,60}?"  # Text zwischen Bezeichnung und Betrag (Doppelpunkt, „monatlich“, „in Höhe von“ …)
TOLERANZ_EUR = 1.0  # Rundung: darunter gilt der Wert als gleich
TOLERANZ_QM = 1.0  # m²; kleinere Abweichungen sind Rundung

# (Feld, Muster der Bezeichnung) – erste Fundstelle gilt
_BETRAEGE: list[tuple[str, str]] = [
    (
        "kaltmiete",
        # Wortanfang: „drei Monatskaltmieten (1.500 €)“ bei der Kaution ist keine Kaltmiete
        r"\b(?:" + begriffe.muster("kaltmiete") + r"|miete\s+für\s+die\s+wohnung)(?!n\b)(?!\s*(?:je|pro)\s*m)",
    ),
    ("betriebskosten", r"\b" + begriffe.muster("betriebskosten") + r"(?![a-zäöüß])(?!\s*-?\s*abrechnung)"),
    ("heizkosten", r"heiz(?:ungs)?(?:-\s*und\s*warmwasser)?kosten(?:\s*-?\s*voraus(?:zahlung)?)?"),
    ("kaution", begriffe.muster("kaution")),
]
_MIETBEGINN = re.compile(
    r"(?:mietverhältnis\s+beginnt\s+am|mietbeginn|beginn\s+des\s+mietverhältnisses)\D{0,20}(\d{1,2})\.(\d{1,2})\.(\d{2,4})",
    re.IGNORECASE,
)
MONATE = (
    "januar",
    "februar",
    "märz",
    "april",
    "mai",
    "juni",
    "juli",
    "august",
    "september",
    "oktober",
    "november",
    "dezember",
)
_MIETBEGINN_TEXT = re.compile(
    r"(?:mietverhältnis\s+beginnt\s+am|mietbeginn|beginn\s+des\s+mietverhältnisses)\D{0,20}?(\d{1,2})\.\s*("
    + "|".join(MONATE)
    + r")\s+(\d{4})",
    re.IGNORECASE,
)
_WOHNFLAECHE = re.compile(r"wohnfläche\D{0,40}?(\d{1,4}(?:,\d{1,2})?)\s*(?:m²|m2|qm)", re.IGNORECASE)
_WE_NUMMER = re.compile(r"\b(?:WE|Whg\.?|Wohnung(?:\s+Nr\.?)?)\s*(\d{1,4})\b", re.IGNORECASE)


@dataclass
class Mietvertrag:
    kaltmiete: float | None = None
    betriebskosten: float | None = None
    heizkosten: float | None = None
    kaution: float | None = None
    mietbeginn: date | None = None
    wohnflaeche: float | None = None
    vertragsart: LeaseType = LeaseType.UNBEKANNT
    we_nummer: str | None = None
    belege: dict[str, str] = field(default_factory=dict)  # Feld → Textstelle

    @property
    def leer(self) -> bool:
        return self.kaltmiete is None and self.mietbeginn is None and self.vertragsart == LeaseType.UNBEKANNT


def _stelle(text: str, m: re.Match) -> str:
    return re.sub(r"\s+", " ", text[max(0, m.start() - 10) : m.end() + 10]).strip()


def _vertragsart(t: str) -> LeaseType:
    if re.search(r"staffelmiete", t):
        return LeaseType.STAFFEL
    if re.search(r"indexmiete|verbraucherpreisindex", t):
        return LeaseType.INDEX
    if re.search(r"\bunbefristet|auf\s+unbestimmte\s+zeit", t):
        return LeaseType.UNBEFRISTET
    if re.search(r"\bbefristet|zeitmietvertrag", t):
        return LeaseType.BEFRISTET
    return LeaseType.UNBEKANNT


def auslesen(text: str, dateiname: str = "") -> Mietvertrag:
    """Werte aus dem Vertragstext; nicht Gefundenes bleibt None (nie 0)."""
    mv = Mietvertrag()
    for feld, bez in _BETRAEGE:
        m = re.search(bez + LUECKE + BETRAG, text, re.IGNORECASE)
        if m:
            wert = parse_de_number(m.group(1))
            if wert is not None and wert > 0:
                setattr(mv, feld, wert)
                mv.belege[feld] = _stelle(text, m)
    m = _MIETBEGINN.search(text)
    mt = None if m else _MIETBEGINN_TEXT.search(text)  # „1. April 2019“
    if m or mt:
        if m:
            tag, monat, jahr = int(m.group(1)), int(m.group(2)), int(m.group(3))
        else:
            assert mt is not None
            m = mt
            tag, monat, jahr = int(mt.group(1)), MONATE.index(mt.group(2).lower()) + 1, int(mt.group(3))
        jahr += 2000 if jahr < 100 else 0
        try:
            mv.mietbeginn = date(jahr, monat, tag)
            mv.belege["mietbeginn"] = _stelle(text, m)
        except ValueError:
            pass  # unmögliches Datum: lieber leer lassen
    m = _WOHNFLAECHE.search(text)
    if m:
        mv.wohnflaeche = parse_de_number(m.group(1))
        mv.belege["wohnflaeche"] = _stelle(text, m)
    mv.vertragsart = _vertragsart(text.lower())
    m = _WE_NUMMER.search(dateiname) or _WE_NUMMER.search(text)
    mv.we_nummer = m.group(1) if m else None
    return mv


def _eur(x: float) -> str:
    return f"{x:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def _qm(x: float) -> str:
    return f"{x:g} m²".replace(".", ",")


def anwenden(prop: Property, mv: Mietvertrag, dateiname: str) -> tuple[Property, list[str]]:
    """Lücken der passenden Wohnung füllen. Rückgabe: (neues Objekt, Meldungen für die Import-Tabelle)."""
    if mv.leer:
        return prop, ["Mietvertrag: keine Miete erkannt – Werte im Formular unter *Einheiten* eintragen."]
    neu = prop.model_copy(deep=True)
    wohnungen = [u for u in neu.units if u.typ != UnitType.STELLPLATZ]
    ziel = None
    if mv.we_nummer:
        treffer = [u for u in wohnungen if re.search(rf"\b0*{mv.we_nummer}\b", u.bezeichnung)]
        ziel = treffer[0] if len(treffer) == 1 else None
    if ziel is None and len(wohnungen) == 1:
        ziel = wohnungen[0]
    if ziel is None:
        gefunden = f"Kaltmiete {_eur(mv.kaltmiete)}" if mv.kaltmiete else "Vertragsdaten"
        return prop, [
            f"Mietvertrag {dateiname}: {gefunden} erkannt, aber keiner Wohnung eindeutig zuzuordnen – "
            "bitte unter *Einheiten* eintragen."
        ]
    meldungen, uebernommen = [], []
    if mv.kaltmiete is not None:
        if ziel.ist_miete is None:
            ziel.ist_miete, ziel.mietart, ziel.vermietet = mv.kaltmiete, RentType.KALT, True
            uebernommen.append(f"Kaltmiete {_eur(mv.kaltmiete)}")
        elif abs(ziel.ist_miete - mv.kaltmiete) < TOLERANZ_EUR:
            if ziel.mietart == RentType.UNKLAR:
                ziel.mietart = RentType.KALT
                uebernommen.append("Miete ist laut Vertrag Kaltmiete")
        elif (
            ziel.mietart == RentType.UNKLAR
            and mv.betriebskosten is not None
            and abs(ziel.ist_miete - (mv.kaltmiete + mv.betriebskosten + (mv.heizkosten or 0.0))) < TOLERANZ_EUR
        ):
            # Inserat nannte die Warmmiete: Vertrag belegt Kaltmiete + Vorauszahlungen → Mietart warm mit Nebenkosten
            ziel.mietart = RentType.WARM
            if ziel.nebenkosten_vorauszahlung is None:
                ziel.nebenkosten_vorauszahlung = mv.betriebskosten + (mv.heizkosten or 0.0)
            uebernommen.append(f"Miete im Objekt ist Warmmiete; Kaltmiete laut Vertrag {_eur(mv.kaltmiete)}")
        else:
            meldungen.append(
                f"Mietvertrag: Kaltmiete {_eur(mv.kaltmiete)}, im Objekt stehen {_eur(ziel.ist_miete)} für "
                f"{ziel.bezeichnung} – bitte prüfen (nicht überschrieben)."
            )
    if mv.mietbeginn and ziel.mietbeginn is None:
        ziel.mietbeginn = mv.mietbeginn
        uebernommen.append(f"Mietbeginn {mv.mietbeginn:%d.%m.%Y}")
    if mv.vertragsart != LeaseType.UNBEKANNT and ziel.vertragsart == LeaseType.UNBEKANNT:
        ziel.vertragsart = mv.vertragsart
        uebernommen.append(mv.vertragsart.value)
    if mv.wohnflaeche is not None:
        if ziel.wohnflaeche is None:
            ziel.wohnflaeche = mv.wohnflaeche
            uebernommen.append(f"Wohnfläche {_qm(mv.wohnflaeche)}")
        elif abs(ziel.wohnflaeche - mv.wohnflaeche) >= TOLERANZ_QM:
            meldungen.append(
                f"Mietvertrag: Wohnfläche {_qm(mv.wohnflaeche)}, im Objekt {_qm(ziel.wohnflaeche)} – bitte prüfen."
            )
    if uebernommen:
        meldungen.insert(0, f"Mietvertrag → {ziel.bezeichnung}: " + ", ".join(uebernommen) + " übernommen")
    elif not meldungen:
        meldungen.append(f"Mietvertrag passt zu {ziel.bezeichnung} (keine Lücken)")
    neben = [f"{a} {_eur(w)}" for a, w in (("Betriebskosten", mv.betriebskosten), ("Heizkosten", mv.heizkosten)) if w]
    if mv.kaution:
        neben.append(f"Kaution {_eur(mv.kaution)}")
    if neben:
        meldungen.append("Laut Vertrag außerdem: " + ", ".join(neben) + " (nur zur Info)")
    return neu, meldungen
