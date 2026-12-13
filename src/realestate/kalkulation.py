"""Eigene Excel-Kalkulation neben die Rechnung des Tools stellen – nur anzeigen, nie übernehmen.

Viele Anleger haben eine eigene Tabelle (Kaufpreis, Miete, Hausgeld, Zins …). Das Tool liest daraus Paare
„Bezeichnung → Zahl“ (die erste Zahl rechts neben der Bezeichnung, wie man eine Tabelle liest) und zeigt die
Abweichung zur eigenen Rechnung. So fallen Tippfehler, veraltete Exposé-Werte oder andere Annahmen auf.

Die Datei ist Nutzerinhalt (untrusted data): es werden nur Zellwerte gelesen, keine Formeln oder Makros ausgeführt.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass

from .models import Assumptions, Property, UnitType
from .pipeline import FullAnalysis

# Bezeichnung (Kleinbuchstaben, ohne Leerzeichen am Rand) → Kennzahl. Reihenfolge = Anzeige.
# (Schlüssel, Anzeige, Muster, Art) – Art: eur (Betrag), pct (Quote 0–1), eur_m (Betrag pro Monat)
KENNZAHLEN: list[tuple[str, str, str, str]] = [
    ("kaufpreis", "Kaufpreis", r"^(?:ver)?kaufpreis\b(?!.*(?:qm|m²|faktor))", "eur"),
    ("kaltmiete", "Kaltmiete Wohnung(en) / Monat", r"^(?:jahres)?(?:netto)?kaltmiete(?!.*leerstand)", "eur_m"),
    (
        "miete_stellplatz",
        "Miete Stellplatz / Monat",
        r"^miete\s+(?:stellplatz|parkplatz|garage)(?!.*leerstand)",
        "eur_m",
    ),
    ("hausgeld_nu", "Hausgeld nicht umlagefähig / Monat", r"^(?:nu|n\.u\.|nicht\s+umlagef\w*)$", "eur_m"),
    ("hausgeld_u", "Hausgeld umlagefähig / Monat", r"^umlagef\w*$", "eur_m"),
    ("grest", "Grunderwerbsteuer", r"^grunderwerbsteuer", "pct"),
    ("provision", "Maklerprovision", r"^(?:makler)?provision|^courtage", "pct"),
    ("zins", "Sollzins", r"^(?:soll)?zins(?:satz)?$", "pct"),
    ("tilgung", "Anfangstilgung", r"^(?:anfangs)?tilgung$", "pct"),
    ("darlehen", "Darlehen", r"^darlehen(?:ssumme|sbetrag)?$", "eur"),
    ("eigenkapital", "Eigenkapital", r"^eigenkapital$", "eur"),
    ("cashflow", "Cashflow vor Steuern / Monat", r"^cash\s?flow(?!.*nach)", "eur_m"),
]
SPALTEN_RECHTS = 3  # so weit rechts neben der Bezeichnung wird die Zahl gesucht
TOLERANZ_REL = 0.01  # Beträge: ab 1 % Abweichung markieren (Rundung in Tabellen)
TOLERANZ_PP = 0.001  # Quoten: ab 0,1 Prozentpunkten markieren
MONATE_JE_JAHR = 12
# Einheiten am Ende der Bezeichnung („Zins in %“, „Tilgung (%)“, „Kaltmiete p.a.“) stören den Abgleich der Namen
_EINHEIT_AM_ENDE = re.compile(
    r"[\s:]*(?:\(?\s*in\s*%\s*\)?|\(?\s*%\s*\)?|\(?\s*(?:in\s*)?€\s*\)?|p\.\s?a\.|/\s*jahr)\s*$"
)
_JAEHRLICH = re.compile(r"\bjahres|p\.\s?a\.|j(?:ä|ae)hrlich|/\s*jahr|pro\s+jahr")


@dataclass
class KalkWert:
    schluessel: str
    wert: float
    zelle: str  # z. B. „4-Zimmer!B5“ – Beleg


@dataclass
class Vergleich:
    schluessel: str
    anzeige: str
    art: str
    deine: float
    tool: float | None
    zelle: str

    @property
    def abweichung(self) -> float | None:
        return None if self.tool is None else self.deine - self.tool

    @property
    def auffaellig(self) -> bool:
        if self.tool is None:
            return False
        if self.art == "pct":
            return abs(self.deine - self.tool) >= TOLERANZ_PP
        basis = max(abs(self.tool), 1.0)
        return abs(self.deine - self.tool) / basis >= TOLERANZ_REL


def _zahl(v: object) -> float | None:
    """Zahl aus einer Zelle; Text wie „89.000 €“ deutsch gelesen."""
    from .extract import parse_de_number

    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str) and re.fullmatch(r"\s*-?[\d.,\s]+\s*(?:€|EUR|%)?\s*", v):
        return parse_de_number(v.replace("%", ""))
    return None


def _bezeichnung(zelle: str) -> str:
    text = re.sub(r"\s+", " ", zelle).strip().lower()
    while (kuerzer := _EINHEIT_AM_ENDE.sub("", text)) != text:
        text = kuerzer
    return text


def _normieren(wert: float, art: str, roh: str) -> float:
    """Prozent als ganze Zahl (3,5 statt 3,5 %) → Quote; Jahresbetrag → Monat."""
    if art == "pct" and wert > 1:
        return wert / 100
    if art == "eur_m" and _JAEHRLICH.search(roh):
        return wert / MONATE_JE_JAHR
    return wert


def blaetter(daten: bytes) -> dict[str, list[KalkWert]]:
    """Je Tabellenblatt die erkannten Werte. Leeres Ergebnis, wenn nichts passt (nie 0 einsetzen)."""
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(daten), data_only=True, read_only=True)
    out: dict[str, list[KalkWert]] = {}
    try:
        for ws in wb.worksheets:
            werte: dict[str, KalkWert] = {}
            for zeile in ws.iter_rows():
                zellen = list(zeile)
                for i, c in enumerate(zellen):
                    if not isinstance(c.value, str):
                        continue
                    roh = re.sub(r"\s+", " ", c.value).strip().lower()
                    text = _bezeichnung(c.value)
                    for schluessel, _a, muster, art in KENNZAHLEN:
                        if schluessel in werte or not re.search(muster, text):
                            continue
                        for rechts in zellen[i + 1 : i + 1 + SPALTEN_RECHTS]:
                            if rechts.value is None:
                                continue
                            z = _zahl(rechts.value)
                            if z is not None:
                                z = _normieren(z, art, roh)
                                werte[schluessel] = KalkWert(schluessel, z, f"{ws.title}!{rechts.coordinate}")
                            break  # erste belegte Zelle rechts entscheidet (Text = Überschrift, kein Wert)
                        break
            if werte:
                out[ws.title] = list(werte.values())
    finally:
        wb.close()
    return out


def tool_werte(prop: Property, ass: Assumptions, A: FullAnalysis) -> dict[str, float | None]:
    """Dieselben Größen aus der Rechnung des Tools (None = im Tool unbekannt)."""
    f = A.fin
    wohnungen = [u for u in prop.units if u.typ != UnitType.STELLPLATZ]
    nu = [u.hausgeld_nicht_umlagefaehig for u in wohnungen]
    ges = [u.hausgeld_gesamt for u in wohnungen]
    nu_alle = [x for x in nu if x is not None] if wohnungen and None not in nu else None  # nur wenn je WE bekannt
    paare = [(g, n) for g, n in zip(ges, nu, strict=True) if g is not None and n is not None]
    hg_u = sum(g - n for g, n in paare) if wohnungen and len(paare) == len(wohnungen) else None
    return {
        "kaufpreis": f.kosten.kaufpreis,
        "kaltmiete": f.miete.R_wohnen if f.miete.R is not None else None,
        "miete_stellplatz": f.miete.R_stellplatz if f.miete.R is not None else None,
        "hausgeld_nu": sum(nu_alle) if nu_alle is not None else None,
        "hausgeld_u": hg_u,
        "grest": f.kosten.grest_quote,
        "provision": prop.provision_quote,
        "zins": ass.financing.sollzins,
        "tilgung": f.anfangstilgung,
        "darlehen": f.darlehen,
        "eigenkapital": f.eigenkapital,
        "cashflow": f.cf_vor_steuern_monat,
    }


def vergleichen(werte: list[KalkWert], tool: dict[str, float | None]) -> list[Vergleich]:
    meta = {k: (a, art) for k, a, _m, art in KENNZAHLEN}
    reihenfolge = [k for k, *_ in KENNZAHLEN]
    return [
        Vergleich(w.schluessel, meta[w.schluessel][0], meta[w.schluessel][1], w.wert, tool.get(w.schluessel), w.zelle)
        for w in sorted(werte, key=lambda w: reihenfolge.index(w.schluessel))
    ]
