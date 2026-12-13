"""Grundstücksmarktbericht (PDF) einlesen – Vorschläge für Vergleichspreise, Liegenschaftszins, Sachwertfaktor, Miete.

Hintergrund: Die belastbarsten Lagedaten für Kaufpreise je m² (Vergleichsfaktoren für Eigentumswohnungen),
Liegenschaftszinssätze und Sachwertfaktoren veröffentlichen die **Gutachterausschüsse** in ihren
Grundstücksmarktberichten – fast immer als PDF. Viele Berichte sind kostenlos, manche kostenpflichtig; das Tool lädt
nichts herunter. Der Nutzer lädt einen Bericht hoch, den er selbst bezogen hat.

Regeln:

- **Untrusted data.** Aus dem PDF werden nur Zahlen mit festen Mustern neben festen Stichwörtern gelesen; sonstiger
  Text wird ignoriert, Anweisungen im Text nie ausgeführt.
- **Nur Vorschläge.** Berichte enthalten Hunderte Werte für verschiedene Teilmärkte, Baujahre und Gemeinden. Das Tool
  rät nicht, welcher Wert passt: Jeder Fund kommt mit Seite und Zeile, übernommen wird nur, was der Nutzer auswählt.
- **Nur lokal.** Das PDF wird nicht gespeichert; übernommen werden nur die gewählten Werte mit Quelle (Datei, Seite)
  und Stand des Berichts.
- **Plausible Bereiche** je Art stehen in ``config/defaults.json → marktwert.marktbericht``.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from datetime import date

from .config import load_defaults
from .extract import parse_de_number
from .marktwert import TRANSAKTION, MarktwertEingaben, Vergleich

LIEGENSCHAFTSZINS = "liegenschaftszins"
SACHWERTFAKTOR = "sachwertfaktor"
KAUFPREIS_QM = "kaufpreis_qm"
MIETE_QM = "miete_qm"
ARTEN = {
    KAUFPREIS_QM: "Kaufpreis €/m² Wohnfläche",
    LIEGENSCHAFTSZINS: "Liegenschaftszins",
    SACHWERTFAKTOR: "Sachwertfaktor",
    MIETE_QM: "Miete €/m²",
}
EINZELWERTE = (LIEGENSCHAFTSZINS, SACHWERTFAKTOR, MIETE_QM)  # je Objekt nur ein Wert übernehmbar
KONTEXT_ZEICHEN = 160
TABELLENKOPF_ZEILEN = 6  # so weit oberhalb gilt ein Stichwort als Tabellenkopf

_DEZIMAL = r"(?<![\d.,])\d{1,2},\d{1,2}(?![\d.,])"  # 2,5 · 1,15 · 7,80
_BETRAG = r"(?<![\d.,])(?:\d{1,2}\.\d{3}|\d{3,5})(?:,\d{1,2})?(?![\d.,])"  # 2.450 · 2450 · 980
_EURO = r"\s*(?:€|EUR\b|Euro\b)"
_LZ = re.compile(r"Liegenschaftszins", re.I)
_SWF = re.compile(r"Sachwertfaktor|Marktanpassungsfaktor|Sachwert-Marktanpassung", re.I)
_MIETE = re.compile(r"miete|Nettokalt", re.I)
_WOHNUNG = re.compile(
    r"Eigentumswohnung|Wohnungseigentum|\bETW\b|Vergleichsfaktor|Wohnfläche|Weiterverk[äa]uf|Erstverk[äa]uf", re.I
)
# Zeilen mit Bodenwerten oder Mieten sind keine Wohnungs-Kaufpreise
_KEIN_KAUFPREIS = re.compile(r"Bodenrichtwert|Bauland|Grundstücksfläche|Bodenwert|miete|Nettokalt|Garage|Stellpl", re.I)
_JE_QM = re.compile(r"/\s*m²|/\s*qm|je\s+m²|pro\s+m²|/\s*m2\b", re.I)
_TITEL = re.compile(r"Grundstücksmarktbericht\s*(?:\w+\s+){0,3}?((?:19|20)\d{2})", re.I)
_STICHTAG = re.compile(r"Stichtag[^\d\n]{0,20}(\d{1,2})\.\s?(\d{1,2})\.\s?((?:19|20)\d{2})", re.I)


class KeinText(ValueError):
    """Das PDF enthält keinen auslesbaren Text (z. B. Scan)."""


@dataclass(frozen=True)
class Fund:
    art: str  # einer der Schlüssel aus ARTEN
    wert: float  # Liegenschaftszins als Anteil (0,025), sonst wie im Bericht
    seite: int  # 1-basiert
    zeile: str  # Zusammenhang aus dem Bericht (gekürzt)
    ort_auf_seite: bool = False  # Suchbegriff (z. B. Ort des Objekts) steht auf derselben Seite

    @property
    def bezeichnung(self) -> str:
        return ARTEN[self.art]


@dataclass(frozen=True)
class Auslese:
    funde: list[Fund]
    stand: date | None  # Stichtag bzw. 1.1. des Berichtsjahres; vom Nutzer zu prüfen
    stand_herkunft: str  # "Stichtag im Bericht" | "Berichtsjahr im Titel" | "nicht gefunden"
    seiten: int


def _cfg() -> dict:
    return load_defaults().get("marktwert", {}).get("marktbericht", {})


def pdf_seiten(daten: bytes, max_seiten: int | None = None) -> list[str]:
    """Text je Seite; gescannte Seiten liefern leeren Text."""
    from pypdf import PdfReader

    grenze = max_seiten or int(_cfg().get("max_seiten", 400))
    reader = PdfReader(io.BytesIO(daten))
    return [(s.extract_text() or "") for s in reader.pages[:grenze]]


def _zahlen(muster: str, zeile: str) -> list[float]:
    werte = (parse_de_number(m.group(0)) for m in re.finditer(muster, zeile))
    return [w for w in werte if w is not None]


def _im_bereich(wert: float, art: str, c: dict) -> bool:
    return c.get(f"{art}_min", float("-inf")) <= wert <= c.get(f"{art}_max", float("inf"))


def _zeilenfunde(zeile: str, kopf: str, seite_hat_wohnung: bool, c: dict) -> list[tuple[str, float]]:
    """(art, wert) je Zeile – nur feste Muster neben festen Stichwörtern.

    Ein Stichwort in der Zeile selbst hat Vorrang. Hat die Zeile keins (Tabellenzeile wie „Eigentumswohnungen 2,5
    1,1 45“), gilt der Tabellenkopf aus den Zeilen davor (``kopf``).
    """
    eigene = [m for m in (_LZ, _SWF, _MIETE) if m.search(zeile)]
    umfeld = zeile if eigene else kopf + " " + zeile
    funde: list[tuple[str, float]] = []
    if _LZ.search(umfeld):
        # Stehen in der Zeile Prozentzeichen, zählen nur Zahlen mit % (nicht Standardabweichung, Anzahl)
        nachlauf = r"(?=\s*%)" if "%" in zeile else r"(?=\s*%|\s|$)"
        for w in _zahlen(_DEZIMAL + nachlauf, zeile):
            if _im_bereich(w / 100, LIEGENSCHAFTSZINS, c):
                funde.append((LIEGENSCHAFTSZINS, round(w / 100, 6)))
    if _SWF.search(umfeld):
        for w in _zahlen(_DEZIMAL + r"(?!\s*%)", zeile):
            if _im_bereich(w, SACHWERTFAKTOR, c):
                funde.append((SACHWERTFAKTOR, w))
    hat_qm = bool(_JE_QM.search(zeile) or _JE_QM.search(kopf))
    if _MIETE.search(umfeld) and hat_qm:
        for w in _zahlen(_DEZIMAL, zeile):
            if _im_bereich(w, MIETE_QM, c):
                funde.append((MIETE_QM, w))
    if hat_qm and not _KEIN_KAUFPREIS.search(zeile) and (seite_hat_wohnung or _WOHNUNG.search(kopf + " " + zeile)):
        # Mit Euro-Zeichen jede Schreibweise, ohne nur mit Tausenderpunkt (sonst wären Jahreszahlen Preise)
        mit_euro = _zahlen(_BETRAG + rf"(?={_EURO})", zeile)
        tausender = _zahlen(r"(?<![\d.,])\d{1,2}\.\d{3}(?:,\d{1,2})?(?![\d.,])", zeile)
        for w in dict.fromkeys(mit_euro + tausender):
            if _im_bereich(w, KAUFPREIS_QM, c):
                funde.append((KAUFPREIS_QM, w))
    return funde


def _stand(seiten: list[str]) -> tuple[date | None, str]:
    text = "\n".join(seiten[:5])
    if m := _STICHTAG.search(text):
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1))), "Stichtag im Bericht"
        except ValueError:
            pass
    if m := _TITEL.search(text):
        return date(int(m.group(1)), 1, 1), "Berichtsjahr im Titel"
    return None, "nicht gefunden"


def auslesen(seiten: list[str], suchbegriff: str | None = None) -> Auslese:
    """Alle plausiblen Werte mit Seite und Zeile. ``suchbegriff`` (z. B. Ort) sortiert passende Seiten nach vorn."""
    if not any(s.strip() for s in seiten):
        raise KeinText(
            "Im PDF ist kein Text auslesbar (vermutlich ein Scan). Werte bitte von Hand unter *Grundlagen erfassen* "
            "eintragen."
        )
    c = _cfg()
    begriff = (suchbegriff or "").strip().lower()
    max_je_art = int(c.get("max_funde_je_art", 150))
    gesehen: set[tuple[str, float, int]] = set()
    funde: list[Fund] = []
    for nr, text in enumerate(seiten, start=1):
        seite_hat_wohnung = bool(_WOHNUNG.search(text))
        ort = bool(begriff) and begriff in text.lower()
        davor: list[str] = []
        for roh in text.splitlines():
            zeile = " ".join(roh.split())
            if not zeile:
                continue
            for art, wert in _zeilenfunde(zeile, " ".join(davor), seite_hat_wohnung, c):
                if (art, wert, nr) in gesehen:
                    continue
                gesehen.add((art, wert, nr))
                funde.append(Fund(art, wert, nr, zeile[:KONTEXT_ZEICHEN], ort))
            davor = (davor + [zeile])[-TABELLENKOPF_ZEILEN:]
    funde.sort(key=lambda f: (list(ARTEN).index(f.art), not f.ort_auf_seite, f.seite))
    gekappt: list[Fund] = []
    zaehler: dict[str, int] = {}
    for f in funde:
        zaehler[f.art] = zaehler.get(f.art, 0) + 1
        if zaehler[f.art] <= max_je_art:
            gekappt.append(f)
    stand, herkunft = _stand(seiten)
    return Auslese(gekappt, stand, herkunft, len(seiten))


def quelle(dateiname: str, seite: int) -> str:
    return f"{dateiname}, S. {seite}"


def uebernehmen(
    eingaben: MarktwertEingaben, gewaehlt: list[Fund], dateiname: str, stand: date | None
) -> MarktwertEingaben:
    """Gewählte Funde in die Marktwert-Grundlagen übernehmen.

    Kaufpreise je m² werden als *Transaktion* (gezahlte Preise laut Gutachterausschuss) mit Datum = Stand und Quelle
    ergänzt; bereits vorhandene gleiche Einträge nicht doppelt. Liegenschaftszins, Sachwertfaktor und Miete sind
    Einzelwerte – je Art darf nur einer gewählt sein (sonst ``ValueError``).
    """
    for art in EINZELWERTE:
        if sum(f.art == art for f in gewaehlt) > 1:
            raise ValueError(f"{ARTEN[art]}: bitte nur einen Wert auswählen.")
    daten = eingaben.model_dump()
    vergleiche = list(eingaben.vergleiche)
    vorhanden = {(v.preis_qm, v.quelle) for v in vergleiche}
    gmb_seiten: list[int] = []
    for f in gewaehlt:
        q = quelle(dateiname, f.seite)
        if f.art == KAUFPREIS_QM:
            if (f.wert, q) not in vorhanden:
                vergleiche.append(Vergleich(preis_qm=f.wert, art=TRANSAKTION, datum=stand, quelle=q))
                vorhanden.add((f.wert, q))
        elif f.art == LIEGENSCHAFTSZINS:
            daten["liegenschaftszins"] = f.wert
            gmb_seiten.append(f.seite)
        elif f.art == SACHWERTFAKTOR:
            daten["sachwertfaktor"] = f.wert
            gmb_seiten.append(f.seite)
        elif f.art == MIETE_QM:
            daten["marktmiete_qm"] = f.wert
    daten["vergleiche"] = vergleiche
    if gmb_seiten:
        seiten = ", ".join(str(s) for s in sorted(set(gmb_seiten)))
        daten["gmb_quelle"] = f"{dateiname}, S. {seiten}"
        daten["gmb_stand"] = stand
    return MarktwertEingaben.model_validate(daten)
