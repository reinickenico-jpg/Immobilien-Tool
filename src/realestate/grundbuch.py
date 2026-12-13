"""Grundbuchauszug lesen: Erbbaurecht, Lasten in Abteilung II, Grundschulden in Abteilung III, Vermerke.

Gelesen werden nur Stichworte mit Beleg (Textauszug); der Auszug ist Nutzerinhalt (untrusted data). Gelöschte
Eintragungen lassen sich im Text oft nicht sicher erkennen – sie werden mit „(gelöscht?)“ gekennzeichnet, wenn das
Wort in derselben Zeile steht. Der Grundbuchauszug selbst bleibt die verbindliche Quelle.

Ergebnis als Kennzahlen (Schlüssel ``gb_*``) für ``risiken.bewerten`` und – nur bei Lücke – ``Property.erbbaurecht``.
"""

from __future__ import annotations

import re

from .extract import parse_de_number

# Rechte in Abteilung II (Lasten und Beschränkungen): Anzeigename, Muster, Schwere (2 prüfen, 3 kritisch)
ABT2: list[tuple[str, str, int]] = [
    ("Erbbaurecht", r"erbbaurecht", 3),
    ("Nießbrauch", r"nie(?:ß|ss)brauch", 3),
    ("Wohnungsrecht", r"wohnungsrecht|wohnrecht", 3),
    ("Vorkaufsrecht", r"vorkaufsrecht", 2),
    ("Reallast/Rente", r"reallast|leibrente", 2),
    ("Wegerecht", r"wegerecht|geh-\s*und\s*fahrrecht|überfahrtsrecht", 2),
    ("Leitungsrecht", r"leitungsrecht|kanalrecht|fernwärmeleitung", 2),
    ("Dienstbarkeit", r"dienstbarkeit", 2),
    ("Auflassungsvormerkung", r"auflassungsvormerkung|eigentumsvormerkung", 2),
]
VERMERKE: list[tuple[str, str]] = [
    ("Zwangsversteigerungsvermerk", r"zwangsversteigerung"),
    ("Zwangsverwaltungsvermerk", r"zwangsverwaltung"),
    ("Insolvenzvermerk", r"insolvenz"),
    ("Sanierungsvermerk", r"sanierungsvermerk|sanierungsverfahren|sanierungsgebiet"),
    ("Umlegungsvermerk", r"umlegungsverfahren|umlegungsvermerk"),
]
_GRUNDBUCH = re.compile(r"grundbuch\s+von|abteilung\s+(?:i{1,3}|[123])\b|bestandsverzeichnis", re.I)
_ERBBAUGRUNDBUCH = re.compile(r"(?:wohnungs|teil)?erbbau(?:grundbuch|recht)", re.I)
# Kopf eines Wohnungs-/Teileigentumsgrundbuchs: Sondereigentum am Grundstück, kein Erbbaurecht (das hieße
# „Wohnungserbbaugrundbuch“). Nur der Kopf zählt – im Text kann „Wohnungsgrundbuch“ auch als Verweis stehen.
_WOHNUNGSGRUNDBUCH = re.compile(r"\b(?:wohnungs|teileigentums)grundbuch\b", re.I)
KOPF_ZEICHEN = 5000
# Betrag auch in alter Schreibweise „150.000,-- EUR“
_GS_BETRAG = r"(\d{1,3}(?:\.\d{3})+(?:,\d{2}|,-{1,2})?)\s*(?:€|EUR|Euro|DM)"
_GRUNDSCHULD = re.compile(
    _GS_BETRAG + r"[^\n]{0,80}?(?:grundschuld|hypothek)"
    r"|(?:grundschuld|hypothek)[^\n\d]{0,80}?" + _GS_BETRAG,
    re.I,
)


def ist_grundbuch(text: str) -> bool:
    return len(_GRUNDBUCH.findall(text[:40_000])) >= 2


def _zeile(text: str, start: int, ende: int) -> str:
    a = text.rfind("\n", 0, start) + 1
    b = text.find("\n", ende)
    return re.sub(r"\s+", " ", text[a : b if b >= 0 else len(text)]).strip()[:200]


def _abschnitt(text: str, nummer: str) -> str:
    """Text ab „Abteilung II“ bis zur nächsten Abteilung; ohne Überschrift der ganze Text."""
    m = re.search(rf"abteilung\s+{nummer}\b", text, re.I)
    if not m:
        return text
    rest = text[m.end() :]
    n = re.search(r"abteilung\s+(?:i{1,3}|[123])\b", rest, re.I)
    return rest[: n.start()] if n else rest


def auslesen(text: str) -> dict:
    """Kennzahlen ``gb_*``; Schlüssel nur, wenn gefunden (nie 0 oder „nein“ aus fehlendem Text)."""
    out: dict = {}
    if not ist_grundbuch(text):
        return out
    out["gb_gelesen"] = True
    kopf = text[:KOPF_ZEICHEN]
    if _ERBBAUGRUNDBUCH.search(kopf):  # Kopf: „Erbbaugrundbuch“ / „Wohnungserbbaugrundbuch“
        out["gb_erbbaurecht"] = True
    elif _WOHNUNGSGRUNDBUCH.search(kopf):
        out["gb_volleigentum"] = True
    abt2 = _abschnitt(text, "(?:ii|2)")
    lasten = []
    for name, muster, _schwere in ABT2:
        for m in re.finditer(muster, abt2, re.I):
            zeile = _zeile(abt2, m.start(), m.end())
            if "gelöscht" in zeile.lower():
                zeile += " (gelöscht?)"
            lasten.append(f"{name}: {zeile}")
            break
    if lasten:
        out["gb_abt2"] = lasten
    if any(x.startswith("Erbbaurecht") and "(gelöscht?)" not in x for x in lasten):
        out["gb_erbbaurecht"] = True
        out.pop("gb_volleigentum", None)  # Erbbaurecht in Abt. II geht vor dem Kopf
    vermerke = [n for n, m in VERMERKE if re.search(m, text, re.I)]
    if vermerke:
        out["gb_vermerke"] = vermerke
    betraege = []
    for m in _GRUNDSCHULD.finditer(_abschnitt(text, "(?:iii|3)")):
        v = parse_de_number((m.group(1) or m.group(2)).split(",-")[0])
        if v:
            betraege.append(v)
    if betraege:
        out["gb_grundschulden_summe"] = sum(betraege)
        out["gb_grundschulden_anzahl"] = float(len(betraege))
    return out


def schwere(eintrag: str) -> int:
    name = eintrag.split(":", 1)[0]
    return next((s for n, _m, s in ABT2 if n == name), 2)
