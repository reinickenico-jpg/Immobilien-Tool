"""WEG-Kennzahlen aus Protokollen und Wirtschaftsplänen – Grundlage für Stärken & Risiken.

Gelesen werden: Stand der Erhaltungsrücklage (mit Datum), jährliche Zuführung laut Wirtschaftsplan, Volumen
geplanter Maßnahmen und ob eine Erhöhung der Zuführung beschlossen wurde. Fehlt etwas, bleibt es weg (nie 0).
Die Texte sind Nutzerinhalt (untrusted data): nur Zahlen und Stichworte werden gelesen.
"""

from __future__ import annotations

import re
from datetime import date

from .extract import parse_de_number

BETRAG = r"(\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:,\d{1,2})?)\s*(?:€|EUR|Euro)?"
DATUM = r"(\d{1,2})\.(\d{1,2})\.(\d{2,4})"
BESCHLUSS_FENSTER = 600  # Zeichen nach einem Antrag, in denen „angenommen“ stehen muss

_RUECKLAGE = [
    # „Gesamtrücklage 941.296,00 € per 17.09.2024“
    re.compile(r"gesamtr(?:ü|ue)cklage[^\d\n]{0,20}" + BETRAG + r"[^\d\n]{0,15}(?:per|zum|stand)?\s*" + DATUM, re.I),
    # „Höhe der Erhaltungsrücklage per 18.07.2024: 938.454,57 €“
    re.compile(
        r"(?:höhe|stand|bestand)\s+der\s+(?:erhaltungs|instandhaltungs)r(?:ü|ue)cklage\s*(?:per|zum|am)?\s*"
        + DATUM
        + r"[^\d\n]{0,5}"
        + BETRAG,
        re.I,
    ),
    # „Erhaltungsrücklage per 31.12.2023: 45.230,10 €“ – nicht „Zuführung zur …rücklage“
    re.compile(
        r"(?<!zur\s)(?<!die\s)\b(?:erhaltungs|instandhaltungs)r(?:ü|ue)cklage\s*(?:per|zum|am|stand\s+(?:per|zum|am))\s*"
        + DATUM
        + r"[^\d\n]{0,5}"
        + BETRAG,
        re.I,
    ),
]
_ZUFUEHRUNG_WP = re.compile(
    r"(?:vorschuss|zuf(?:ü|ue)hrung)\s+(?:zur\s+|an\s+die\s+)?(?:erhaltungs|instandhaltungs)r(?:ü|ue)cklage"
    r"([^\d\n]{0,20})" + BETRAG + r"([^\d\n]{0,15})",
    re.I,
)
_MONATLICH = re.compile(r"monatlich|mtl\.?|pro\s+monat|/\s*monat", re.I)
MONATE_JE_JAHR = 12
_VOLUMEN = re.compile(
    r"(?:gesamtvolumen|gesamtkosten|gesamtsumme)(?:\s+der\s+maßnahmen)?[^\d\n]{0,25}" + BETRAG + r"\s*(?:€|EUR|Euro)",
    re.I,
)
_ERHOEHUNG = re.compile(
    r"(?:antrag|beschlussantrag)[^\n]{0,80}erh(?:ö|oe)hung[^\n]{0,60}\n?[^\n]{0,60}zuf(?:ü|ue)hrung", re.I
)
_ANGENOMMEN = re.compile(r"(?:annahme|angenommen)", re.I)
_MEA_GESAMT = re.compile(r"/\s?(1\.?000|10\.?000|100\.?000)\s?(?:stel|tel)\b", re.I)
MIN_ZUFUEHRUNG_WEG = 1000.0  # €/Jahr; kleinere Beträge sind eher Werte einer einzelnen Einheit


def _datum(t: tuple[str, ...]) -> date | None:  # (Tag, Monat, Jahr)
    tag, monat, jahr = (int(x) for x in t)
    jahr += 2000 if jahr < 100 else 0
    try:
        return date(jahr, monat, tag)
    except ValueError:
        return None


def auslesen(text: str) -> dict:
    """Kennzahlen einer Unterlage. Schlüssel nur, wenn gefunden."""
    out: dict = {}
    staende: list[tuple[date, float]] = []
    for i, muster in enumerate(_RUECKLAGE):
        for m in muster.finditer(text):
            g = m.groups()
            wert, d = (parse_de_number(g[0]), _datum(g[1:4])) if i == 0 else (parse_de_number(g[3]), _datum(g[0:3]))
            if wert and d:
                staende.append((d, wert))
    if staende:
        d, wert = max(staende)
        out["weg_ruecklage_stand"], out["weg_ruecklage_datum"] = wert, d.isoformat()
    zuf = []
    for m in _ZUFUEHRUNG_WP.finditer(text):
        z = parse_de_number(m.group(2))
        if z and _MONATLICH.search(m.group(1) + m.group(3)):
            z *= MONATE_JE_JAHR  # Wirtschaftsplan nennt teils den Monatsbetrag
        if z and z >= MIN_ZUFUEHRUNG_WEG:
            zuf.append(z)
    if zuf:
        out["weg_zufuehrung_jahr"] = zuf[0]
    vol = [v for v in (parse_de_number(m.group(1)) for m in _VOLUMEN.finditer(text)) if v]
    if vol:
        out["weg_massnahmen_volumen"] = max(vol)
    mea = _MEA_GESAMT.search(text)
    if mea:
        out["weg_mea_gesamt"] = parse_de_number(mea.group(1))
    for m in _ERHOEHUNG.finditer(text):
        if _ANGENOMMEN.search(text[m.end() : m.end() + BESCHLUSS_FENSTER]):
            out["weg_zufuehrung_erhoeht"] = True
            break
    return out


def zusammenfuehren(alt: dict, neu: dict) -> dict:
    """Kennzahlen mehrerer Unterlagen: jüngster Rücklagenstand, größtes Maßnahmenvolumen, Erhöhung = irgendwo."""
    out = {**alt}
    for k, v in neu.items():
        if k in ("weg_ruecklage_stand", "weg_ruecklage_datum"):
            continue
        if k in ("weg_massnahmen_volumen", "einheiten_weg", "gb_grundschulden_summe"):  # größte Angabe
            out[k] = max(v, out.get(k) or 0)
        elif isinstance(v, list):  # z. B. Grundbuchlasten aus mehreren Auszügen: vereinigen
            out[k] = list(dict.fromkeys([*(out.get(k) or []), *v]))
        elif k in ("weg_zufuehrung_erhoeht", "gb_erbbaurecht", "gb_gelesen", "gb_volleigentum"):
            out[k] = bool(v or out.get(k))
        else:
            out[k] = v
    if "weg_ruecklage_datum" in neu and neu["weg_ruecklage_datum"] >= (alt.get("weg_ruecklage_datum") or ""):
        out["weg_ruecklage_stand"], out["weg_ruecklage_datum"] = neu["weg_ruecklage_stand"], neu["weg_ruecklage_datum"]
    return out


def objektanteil(units: list, kz: dict) -> tuple[float | None, str]:
    """Anteil des Objekts an der WEG: nach MEA, wenn alle bekannt, sonst Kopfanteil nach Einheiten (grob)."""
    from .models import UnitType

    wohnungen = [u for u in units if u.typ != UnitType.STELLPLATZ]
    if not wohnungen:
        return None, ""
    gesamt = kz.get("weg_mea_gesamt")
    if gesamt and all(u.mea for u in wohnungen):
        return sum(u.mea for u in wohnungen) / gesamt, "nach Miteigentumsanteilen"
    einheiten = kz.get("einheiten_weg")
    if einheiten and einheiten >= len(wohnungen):
        return len(wohnungen) / einheiten, f"grob: {len(wohnungen)} von {einheiten:.0f} Einheiten (Kopfanteil)"
    return None, ""
