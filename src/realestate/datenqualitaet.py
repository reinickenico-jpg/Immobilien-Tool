"""Datenqualität (Roadmap #8): Pflichtfelder, Belegstatus, Konflikte und eine Qualitätsquote je Objekt.

Jedes Feld bekommt einen Status:
- ``belegt``      Wert vorhanden und (laut Quelle) belegt
- ``angenommen``  Wert vorhanden, aber Annahme/KI/Schätzung – bestätigen lassen
- ``fehlt``       kein Wert
- ``widersprüchlich`` mehrere unterschiedliche Angaben
Kritische Felder ohne belegten Wert stehen in ``kritische_luecken``; ohne sie ist keine belastbare Kaufentscheidung
möglich (Grundlage für die Kauf-Freigabe in Roadmap #21). Unbekannte Werte werden nie als 0 gerechnet.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from . import design
from .finance import FinanceResult
from .models import Property, RentType, Status, UnitType
from .validation import validate

BELEGT, ANGENOMMEN, FEHLT, WIDERSPRUCH = "belegt", "angenommen", "fehlt", "widersprüchlich"
ANZEIGE = {BELEGT: design.OK, ANGENOMMEN: design.KNAPP, FEHLT: design.RISIKO, WIDERSPRUCH: design.WARNUNG}
GEWICHT_KRITISCH = 2  # kritische Felder zählen doppelt in der Quote


@dataclass
class Feld:
    schluessel: str
    bezeichnung: str
    kritisch: bool
    status: str
    detail: str


@dataclass
class Qualitaet:
    felder: list[Feld]
    konflikte: list[str]
    quote: float  # 0..1, gewichtet
    kritische_luecken: list[str]
    hinweise: list[str] = field(default_factory=list)

    @property
    def entscheidungsreif(self) -> bool:
        return not self.kritische_luecken and not self.konflikte


def _ev_status(prop: Property, *schluessel: str) -> str | None:
    for k in schluessel:
        e = prop.evidence.get(k)
        if e is None:
            continue
        if e.status == Status.WIDERSPRUECHLICH:
            return WIDERSPRUCH
        if e.status in (Status.ANGENOMMEN, Status.UNBEKANNT):
            return ANGENOMMEN
        return BELEGT
    return None


def _wert(prop: Property, vorhanden: bool, *ev: str, default_belegt: bool = True) -> str:
    if not vorhanden:
        return FEHLT
    s = _ev_status(prop, *ev)
    if s is not None:
        return s
    return BELEGT if default_belegt else ANGENOMMEN


def _energie(prop: Property) -> tuple[str, str]:
    """Klasse genannt → belegt; nur Kennwert → belegt mit abgeleiteter Klasse (GEG Anlage 10)."""
    if prop.energieklasse:
        return _wert(prop, True, "energieklasse"), prop.energieklasse
    if prop.energiekennwert:
        from .validation import energy_class_from_value

        klasse = energy_class_from_value(prop.energiekennwert)
        return _wert(prop, True, "energiekennwert"), f"{klasse} (aus {prop.energiekennwert:.0f} kWh/(m²a) abgeleitet)"
    return FEHLT, "fehlt"


def _mieten(prop: Property, fin: FinanceResult) -> tuple[str, str]:
    wohnungen = prop.wohnungen
    if not wohnungen:
        return FEHLT, "keine Wohnungen erfasst"
    vermietet = [u for u in wohnungen if u.vermietet]
    unbekannt = [u for u in wohnungen if u.vermietet is None]
    ohne = [u for u in vermietet if u.ist_miete is None]
    unklar = [u for u in vermietet if u.ist_miete is not None and u.mietart == RentType.UNKLAR]
    warm_ohne_nk = [u for u in vermietet if u.mietart == RentType.WARM and u.nebenkosten_vorauszahlung is None]
    if ohne or (not vermietet and not unbekannt and fin.miete.R is None):
        return FEHLT, f"{len(ohne)} vermietete Wohnung(en) ohne IST-Miete"
    if unbekannt:
        return FEHLT, f"Vermietungsstand von {len(unbekannt)} Wohnung(en) unbekannt"
    if warm_ohne_nk:
        return FEHLT, f"{len(warm_ohne_nk)} Warmmiete(n) ohne Nebenkostenangabe"
    if unklar:
        return ANGENOMMEN, f"Mietart bei {len(unklar)} Wohnung(en) unklar (kalt/warm)"
    return BELEGT, f"{len(vermietet)}/{len(wohnungen)} vermietet, Einzelmieten erfasst"


def _de_zahl(x: float) -> str:
    return f"{x:,.0f} €".replace(",", ".")


def _ruecklage(prop: Property, kz: dict) -> tuple[str, str]:
    """Stand der Erhaltungsrücklage: eigener Wert (anteilig) oder der WEG-Gesamtstand aus Protokoll/Wirtschaftsplan."""
    if prop.weg_ruecklage_bestand is not None:
        return _wert(prop, True, "weg_ruecklage_bestand"), "erfasst"
    stand = kz.get("weg_ruecklage_stand")
    if stand:
        datum = kz.get("weg_ruecklage_datum") or ""
        wann = f", Stand {datum[8:10]}.{datum[5:7]}.{datum[:4]}" if len(datum) == 10 else ""
        return BELEGT, f"aus Unterlagen: WEG gesamt {_de_zahl(stand)}{wann}"
    return FEHLT, "fehlt"


def _zufuehrung(fin: FinanceResult, kz: dict) -> tuple[str, str]:
    """Zuführung: in der Rechnung nur belegt, wenn je Wohnung erfasst. Ein Wirtschaftsplan nennt sie meist für die
    ganze WEG – das Tool rechnet sie nicht selbst herunter (MEA-Anteil oft unbekannt), zeigt sie aber an."""
    if fin.betrieb.W_bekannt:
        return BELEGT, "bekannt"
    jahr = kz.get("weg_zufuehrung_jahr")
    if jahr:
        return ANGENOMMEN, (
            f"Wirtschaftsplan: {_de_zahl(jahr)}/Jahr für die ganze WEG – Anteil je Wohnung unter Hausgeld eintragen"
        )
    return ANGENOMMEN, "illustrativ 50 %"


def _bundesland(prop: Property) -> tuple[str, str]:
    """Aus der PLZ abgeleitet (angenommen) gilt als belegt, wenn der Ort laut amtlicher Gemeindeliste (WoGV-Anlage)
    nur in diesem Land liegt – zwei unabhängige Angaben passen dann zusammen."""
    status = _wert(prop, bool(prop.bundesland), "bundesland")
    if status == ANGENOMMEN and prop.bundesland:
        from .mietenstufe import laender_der_gemeinde

        if laender_der_gemeinde(prop.ort) == {prop.bundesland}:
            return BELEGT, f"{prop.bundesland} (PLZ und Ort {prop.ort} passen laut Gemeindeliste zusammen)"
        return ANGENOMMEN, f"{prop.bundesland} – nur aus der PLZ abgeleitet, bitte im Formular bestätigen"
    return status, prop.bundesland or "fehlt"


def _grundbuch(prop: Property, kz: dict) -> tuple[str, str]:
    if prop.erbbaurecht is not None:
        return BELEGT, "Erbbaurecht" if prop.erbbaurecht else "Volleigentum"
    if kz.get("gb_gelesen"):
        return ANGENOMMEN, "Grundbuch gelesen, Art des Eigentums nicht erkannt – Kopf des Auszugs prüfen"
    return FEHLT, "nicht geprüft"


def bewerten(prop: Property, fin: FinanceResult, kennzahlen: dict | None = None) -> Qualitaet:
    """``kennzahlen``: aus hochgeladenen Unterlagen gelesene Werte (``dokkennzahlen``) – sie zählen wie erfasste."""
    kz = kennzahlen or {}
    pruefungen: list[tuple[str, str, bool, Callable[[], tuple[str, str]]]] = [
        (
            "kaufpreis",
            "Kaufpreis",
            True,
            lambda: (
                _wert(prop, prop.kaufpreis is not None, "kaufpreis"),
                f"{prop.kaufpreis:,.0f} €".replace(",", ".") if prop.kaufpreis else "fehlt",
            ),
        ),
        (
            "bundesland",
            "Bundesland (Grunderwerbsteuer)",
            True,
            lambda: _bundesland(prop),
        ),
        (
            "provision",
            "Provision",
            True,
            lambda: (
                BELEGT
                if prop.provisionsfrei
                else _wert(
                    prop,
                    prop.provision_quote is not None or prop.provision_fest is not None,
                    "provision",
                    "provision_prozent",
                ),
                "provisionsfrei" if prop.provisionsfrei else (fin.kosten.provision_status),
            ),
        ),
        ("mieten", "IST-Kaltmieten je Wohnung", True, lambda: _mieten(prop, fin)),
        (
            "wohnflaeche",
            "Wohnfläche",
            True,
            lambda: (
                _wert(prop, prop.wohnflaeche is not None, "wohnflaeche", "wohnflaeche_gesamt_qm"),
                f"{prop.wohnflaeche:,.2f} m²".replace(".", ",") if prop.wohnflaeche else "fehlt",
            ),
        ),
        (
            "hausgeld",
            "Hausgeld-Aufteilung (nicht umlagefähig)",
            True,
            lambda: (
                (BELEGT if fin.betrieb.hausgeld_status == "belegt" else ANGENOMMEN if prop.wohnungen else FEHLT),
                "Aufteilung je Wohnung erfasst"
                if fin.betrieb.hausgeld_status == "belegt"
                else "Annahme 60 €/WE inkl. Rücklage",
            ),
        ),
        (
            "weg_zufuehrung",
            "Zuführung Erhaltungsrücklage",
            False,
            lambda: _zufuehrung(fin, kz),
        ),
        (
            "ruecklage_bestand",
            "Stand Erhaltungsrücklage",
            False,
            lambda: _ruecklage(prop, kz),
        ),
        (
            "baujahr",
            "Baujahr (AfA, Zustand)",
            False,
            lambda: (_wert(prop, prop.baujahr is not None, "baujahr"), str(prop.baujahr or "fehlt")),
        ),
        (
            "energie",
            "Energieausweis/-klasse",
            False,
            lambda: _energie(prop),
        ),
        (
            "lage",
            "Adresse oder Ort",
            False,
            lambda: (
                BELEGT if prop.adresse else ANGENOMMEN if prop.ort else FEHLT,
                prop.adresse or (f"nur Ort: {prop.ort}" if prop.ort else "fehlt"),
            ),
        ),
        (
            "grundbuch",
            "Grundbuch/Erbbaurecht geprüft",
            False,
            lambda: _grundbuch(prop, kz),
        ),
    ]
    felder = []
    for key, label, krit, fn in pruefungen:
        status, detail = fn()
        felder.append(Feld(key, label, krit, status, detail))

    konflikte = [
        f"{e.feld}: {e.hinweis or 'mehrere unterschiedliche Werte'} ({e.wert})"
        for e in prop.evidence.values()
        if e.status == Status.WIDERSPRUECHLICH
    ]
    for b in validate(prop, fin):
        # Fehlende Werte stehen schon als „fehlt“ in der Feldliste – hier nur echte Widersprüche
        fehlt = "fehlt" in b["text"].lower()
        if (b["schwere"] == "fehler" and not fehlt) or "Widersprüchlich" in b["text"] or "weicht" in b["text"]:
            konflikte.append(f"{b['feld']}: {b['text']}")
    for w in fin.miete.warnungen:
        if "weicht" in w:
            konflikte.append(w)
    konflikte = list(dict.fromkeys(konflikte))
    for f in felder:
        if f.status == WIDERSPRUCH:
            konflikte.append(f"{f.bezeichnung}: widersprüchliche Angaben")

    punkte = {BELEGT: 1.0, ANGENOMMEN: 0.5, FEHLT: 0.0, WIDERSPRUCH: 0.0}
    gesamt = sum(GEWICHT_KRITISCH if f.kritisch else 1 for f in felder)
    erreicht = sum(punkte[f.status] * (GEWICHT_KRITISCH if f.kritisch else 1) for f in felder)
    luecken = [f"{f.bezeichnung}: {f.detail}" for f in felder if f.kritisch and f.status != BELEGT]
    hinweise = []
    if any(u.typ == UnitType.WOHNUNG and u.notiz and "Platzhalter" in u.notiz for u in prop.units):
        hinweise.append("Einzelmieten sind gleichmäßig verteilte Platzhalter (historische Daten) – Originale fehlen.")
    return Qualitaet(felder, list(dict.fromkeys(konflikte)), erreicht / gesamt if gesamt else 0.0, luecken, hinweise)
