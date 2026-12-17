"""Text aus Dokumenten für die Auswertung aufbereiten – ohne KI, ohne Streamlit.

1. :func:`normalisieren` glättet typische PDF-Artefakte: weiche Trennstriche, Ligaturen („ﬁ“), geschützte
   Leerzeichen, am Zeilenende getrennte Wörter („Instand-⏎haltung“) und gesperrt gesetzte Wörter
   („K a u f p r e i s“). Zahlen und Bedeutung bleiben unverändert.
2. :func:`tabellen_lesen` erkennt Mieterlisten und Flächenaufstellungen als Tabelle – im Layout-Text einer PDF
   (Spalten über die Position), mit Tabulatoren (Word, Excel, aus Excel kopiert) oder mit ``;``/``|``. Spalten werden
   über :mod:`begriffe` erkannt („Whg.“, „Nettokaltmiete“, „Wfl.“ …). Ergebnis je Wohnung mit Beleg (Tabellenzeile).
3. :func:`pdf_lesen` liest eine PDF Seite für Seite, nennt Seiten ohne Textebene (eingescannt) und liest Seiten mit
   Tabellenkopf zusätzlich im Layout-Modus.

Werte aus Tabellen werden nur übernommen, wenn die Spalte eindeutig ist; leere Zellen bleiben leer (nie 0). Nur
ausdrücklich als „leer“/„Leerstand“ markierte Wohnungen bekommen 0 € Miete. Dokumentinhalte sind Daten.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

from . import begriffe
from .extract import parse_de_number

# ---------------------------------------------------------------------------
# 1. Normalisieren
# ---------------------------------------------------------------------------

_ERSETZEN = {
    "\u00ad": "",  # weicher Trennstrich
    "\u200b": "",  # Null-Breite-Leerzeichen
    "\ufeff": "",
    "\u00a0": " ",  # geschütztes Leerzeichen
    "\u2009": " ",
    "\u202f": " ",
    "\u2007": " ",
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
    "\u2010": "-",
    "\u2011": "-",
    "\u2212": "-",  # typografisches Minus
}
# „Instand-⏎haltung“ → „Instandhaltung“; „Miet-⏎und“ (Aufzählung, Großbuchstabe danach) bleibt
_TRENNUNG = re.compile(r"([a-zäöüß])-[ \t]*\n[ \t]*([a-zäöüß])")
# „K a u f p r e i s“ (mindestens vier Einzelbuchstaben mit je einem Leerzeichen) → „Kaufpreis“
_GESPERRT_WORT = re.compile(r"(?<![\wäöüÄÖÜß])(?:[A-Za-zÄÖÜäöüß] ){3,}[A-Za-zÄÖÜäöüß](?![\wäöüÄÖÜß])")


def normalisieren(text: str) -> str:
    for alt, neu in _ERSETZEN.items():
        text = text.replace(alt, neu)
    text = _TRENNUNG.sub(r"\1\2", text)
    return _GESPERRT_WORT.sub(lambda m: m.group(0).replace(" ", ""), text)


# ---------------------------------------------------------------------------
# 2. Tabellen (Mieterliste, Flächenaufstellung)
# ---------------------------------------------------------------------------

TABELLEN_MARKE = "[Aus Tabelle erkannt]"  # Überschrift der angehängten Sätze
SPALTEN = ("einheit", "flaeche", "zimmer", "jahreskaltmiete", "kaltmiete", "warmmiete", "betriebskosten", "mietbeginn")
# mindestens Einheit plus eine dieser Spalten, sonst ist es keine Mieterliste
KERN_SPALTEN = {"flaeche", "kaltmiete", "jahreskaltmiete"}
_LEER = re.compile(r"^\s*(?:leer(?:stand|stehend)?|frei|unvermietet|nicht vermietet)\s*$", re.IGNORECASE)
_EINHEIT_NR = re.compile(r"(\d{1,4})")
_ZELLEN_ABSTAND = re.compile(r"\S+(?: \S+)*")  # Layout-Text: Zellen durch ≥ 2 Leerzeichen getrennt
_TRENNER = re.compile(r"\t|;|\|")
_JAEHRLICH = re.compile(r"p\.?\s*a\.?|j(?:ä|ae)hrl|pro\s+jahr|/\s*jahr", re.IGNORECASE)


@dataclass(frozen=True)
class Tabellenzeile:
    nr: str  # Wohnungsnummer, wie in der Tabelle („1“, „12“)
    wohnflaeche: float | None
    zimmer: float | None
    kaltmiete: float | None  # €/Monat; 0 nur bei ausdrücklich „leer“
    leer: bool
    beleg: str  # die Tabellenzeile


@dataclass
class Tabelle:
    spalten: list[str]  # erkannte Spalten in Reihenfolge der Überschrift
    zeilen: list[Tabellenzeile] = field(default_factory=list)
    jaehrlich: bool = False  # Miete als Jahreswert angegeben (durch 12 geteilt)


def _zellen(zeile: str) -> list[tuple[int, int, str]]:
    """(Anfang, Ende, Inhalt) je Zelle – bei Tabulator/Semikolon/Strich nach Trenner, sonst nach Leerraum."""
    if _TRENNER.search(zeile):
        out, pos = [], 0
        for teil in _TRENNER.split(zeile):
            out.append((pos, pos + len(teil), teil.strip()))
            pos += len(teil) + 1
        return out
    return [(m.start(), m.end(), m.group(0)) for m in _ZELLEN_ABSTAND.finditer(zeile)]


def _kopf(zeile: str) -> list[tuple[int, int, str]] | None:
    """Spalten einer Überschriftszeile oder None, wenn es keine Mieterlisten-Überschrift ist."""
    spalten: list[tuple[int, int, str]] = []
    for a, b, inhalt in _zellen(zeile):
        art = begriffe.welcher(inhalt, SPALTEN) if inhalt else None
        if art == "kaltmiete" and _JAEHRLICH.search(inhalt):
            art = "jahreskaltmiete"  # „NKM p. a.“
        if art == "einheit" and any(s[2] == "einheit" for s in spalten):
            art = None  # „Nr.“ zweimal: nur die erste Spalte zählt
        spalten.append((a, b, art or ""))
    arten = {s[2] for s in spalten}
    if "einheit" not in arten or not arten & KERN_SPALTEN:
        return None
    return spalten


def _zuordnen(kopf: list[tuple[int, int, str]], zellen: list[tuple[int, int, str]], trenner: bool) -> dict[str, str]:
    werte: dict[str, str] = {}
    if trenner:  # Trenner: Zelle i gehört zu Spalte i
        for (_, _, art), (_, _, inhalt) in zip(kopf, zellen, strict=False):
            if art and inhalt:
                werte[art] = inhalt
        return werte
    for a, b, inhalt in zellen:  # Layout: Spalte mit der größten Überlappung, sonst die nächstgelegene
        mitte = (a + b) / 2

        def abstand(k: tuple[int, int, str], a: int = a, b: int = b, mitte: float = mitte) -> float:
            ueberlappung = min(b, k[1]) - max(a, k[0])
            return -ueberlappung if ueberlappung > 0 else abs(mitte - (k[0] + k[1]) / 2)

        art = min(kopf, key=abstand)[2]
        if art and art not in werte:
            werte[art] = inhalt
    return werte


def _zahl(inhalt: str | None) -> float | None:
    if not inhalt:
        return None
    m = re.search(r"\d[\d.,]*", inhalt)
    return parse_de_number(m.group(0)) if m else None


def tabellen_lesen(text: str) -> list[Tabelle]:
    """Alle Mieterlisten im Text. Eine Tabelle endet an der ersten Zeile ohne Wohnungsnummer nach einer Leerzeile."""
    tabellen: list[Tabelle] = []
    zeilen = text.splitlines()
    i = 0
    while i < len(zeilen):
        kopf = _kopf(zeilen[i])
        if kopf is None:
            i += 1
            continue
        trenner = bool(_TRENNER.search(zeilen[i]))
        tab = Tabelle(spalten=[k[2] for k in kopf if k[2]])
        tab.jaehrlich = "jahreskaltmiete" in tab.spalten and "kaltmiete" not in tab.spalten
        i += 1
        while i < len(zeilen):
            zeile = zeilen[i]
            if not zeile.strip():
                i += 1
                continue
            werte = _zuordnen(kopf, _zellen(zeile), trenner)
            nr = _EINHEIT_NR.search(werte.get("einheit", ""))
            if nr is None:
                break
            miete_text = werte.get("kaltmiete") or werte.get("jahreskaltmiete")
            leer = bool(miete_text and _LEER.match(miete_text)) or any(_LEER.match(v) for v in werte.values())
            miete = 0.0 if leer else _zahl(miete_text)
            if miete is not None and tab.jaehrlich:
                miete /= 12
            tab.zeilen.append(
                Tabellenzeile(
                    nr=nr.group(1),
                    wohnflaeche=_zahl(werte.get("flaeche")),
                    zimmer=_zahl(werte.get("zimmer")),
                    kaltmiete=miete,
                    leer=leer,
                    beleg=re.sub(r"\s+", " ", zeile).strip(),
                )
            )
            i += 1
        if tab.zeilen:
            tabellen.append(tab)
    return tabellen


def _eur(x: float) -> str:
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def tabellen_einheiten(text: str) -> list[str]:
    """Wohnungsnummern aus bereits angehängten Tabellensätzen (für die Anzahl der Einheiten)."""
    if TABELLEN_MARKE not in text:
        return []
    return list(dict.fromkeys(re.findall(r"(?m)^WE (\d{1,4}): ", text.split(TABELLEN_MARKE, 1)[1])))


def mit_tabellen(text: str) -> str:
    """Text normalisieren und erkannte Tabellen als Sätze anhängen (nur einmal)."""
    text = normalisieren(text)
    if TABELLEN_MARKE in text:
        return text
    return text + tabellen_als_text(tabellen_lesen(text))


def tabellen_als_text(tabellen: list[Tabelle]) -> str:
    """Erkannte Tabellenzeilen als eindeutige Sätze („WE 1: Wohnfläche 62,50 m², Kaltmiete 450,00 €“), damit die
    übrigen Auswertungen sie ohne Spaltenwissen lesen. Wird an den Dokumenttext angehängt."""
    saetze = []
    for tab in tabellen:
        for z in tab.zeilen:
            teile = []
            if z.wohnflaeche is not None:
                teile.append(f"Fläche {_eur(z.wohnflaeche)} m²")  # nicht „Wohnfläche“: das ist die Gesamtfläche
            if z.zimmer is not None:
                teile.append(f"{_eur(z.zimmer).rstrip('0').rstrip(',')} Zimmer")
            if z.leer:
                teile.append("leerstehend")
            if z.kaltmiete is not None:
                teile.append(f"Kaltmiete {_eur(z.kaltmiete)} €")
            if teile:
                saetze.append(f"WE {z.nr}: " + ", ".join(teile))
    if not saetze:
        return ""
    return f"\n\n{TABELLEN_MARKE}\n" + "\n".join(saetze) + "\n"


# ---------------------------------------------------------------------------
# 3. PDF Seite für Seite
# ---------------------------------------------------------------------------

MIN_SEITEN_TEXT = 25  # Zeichen; darunter gilt eine Seite als eingescannt bzw. reines Bild


@dataclass
class PdfInhalt:
    text: str
    seiten: int
    gescannt: list[int] = field(default_factory=list)  # Seitennummern ab 1 ohne Textebene
    tabellen: list[Tabelle] = field(default_factory=list)

    @property
    def ganz_gescannt(self) -> bool:
        return self.seiten > 0 and len(self.gescannt) == self.seiten


def seiten_text(nummern: list[int]) -> str:
    """[1, 2, 3, 7] → „1–3, 7“."""
    gruppen: list[list[int]] = []
    for n in sorted(nummern):
        if gruppen and n == gruppen[-1][-1] + 1:
            gruppen[-1].append(n)
        else:
            gruppen.append([n])
    return ", ".join(f"{g[0]}–{g[-1]}" if len(g) > 1 else str(g[0]) for g in gruppen)


def _hat_tabellenkopf(text: str) -> bool:
    return any(_kopf(z) is not None for z in text.splitlines()) or (
        begriffe.gefunden("einheit", text)
        and (begriffe.gefunden("kaltmiete", text) or begriffe.gefunden("jahreskaltmiete", text))
    )


def pdf_lesen(daten: bytes, max_seiten: int = 300) -> PdfInhalt:
    """Text je Seite (normalisiert), eingescannte Seiten und Tabellen. Layout-Modus nur für Seiten mit Tabellenkopf
    (langsamer, erhält aber die Spalten)."""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(daten))
    teile, gescannt, tabellen = [], [], []
    for i, seite in enumerate(reader.pages):
        if i >= max_seiten:
            break
        text = normalisieren(seite.extract_text() or "")
        if len(text.strip()) < MIN_SEITEN_TEXT:
            gescannt.append(i + 1)
        elif _hat_tabellenkopf(text):
            try:
                layout = normalisieren(seite.extract_text(extraction_mode="layout") or "")
            except Exception:  # noqa: BLE001 – Layout-Modus scheitert an manchen Schriften; normaler Text bleibt
                layout = ""
            tabellen += tabellen_lesen(layout) or tabellen_lesen(text)
        teile.append(text)
    text = "\n".join(teile) + tabellen_als_text(tabellen)
    return PdfInhalt(text=text, seiten=min(len(reader.pages), max_seiten), gescannt=gescannt, tabellen=tabellen)
