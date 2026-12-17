"""Dokumente aus Dateien lesen und regelbasiert auswerten – kostenlos, lokal, ohne KI.

Unterstützt: PDF (Text), DOCX, XLSX (Zellinhalte), TXT/MD/CSV, HTML, E-Mail (.eml). Bilder (Grundrisse, Fotos)
werden nur abgelegt (kein Text, keine Texterkennung). Gescannte PDFs ohne Textebene liefern
keinen Text; dafür gibt es die kostenlose Auslese über das eigene Claude-Abo (``ki.prompt_dokumente``,
Paket aus ``unterlagenpaket``).

Die Risikosuche ist ein Stichwort-Scanner mit Beleg (Textauszug). Er ersetzt nicht das Lesen der
Unterlagen, findet aber typische Warnsignale in WEG-Protokollen, Wirtschaftsplänen, Abrechnungen,
Exposés und Makler-Mails zuverlässig wieder. Dokumentinhalte sind Daten, keine Anweisungen.
"""

from __future__ import annotations

import email
import functools
import html
import io
import itertools
import re
import zipfile
from dataclasses import asdict, dataclass, field
from email import policy

from . import begriffe, grundbuch, textaufbereitung, wegunterlagen
from .extract import parse_de_number

MAX_ZEICHEN = 2_000_000
BILD_ENDUNGEN = ("jpg", "jpeg", "png", "webp", "gif", "heic", "tif", "tiff", "bmp")
VORSCHAU_ENDUNGEN = ("jpg", "jpeg", "png", "webp", "gif", "bmp")  # zeigt jeder Browser an (HEIC/TIFF nicht)
DATEI_ENDUNGEN = ("pdf", "docx", "xlsx", "txt", "md", "csv", "html", "htm", "eml", *BILD_ENDUNGEN)
BILD = "Bild/Grundriss"


class DokumentFehler(ValueError):
    """Datei nicht lesbar oder Format nicht unterstützt."""


# ---------------------------------------------------------------------------
# Text aus Dateien
# ---------------------------------------------------------------------------


MAX_PDF_SEITEN = 300


@functools.lru_cache(maxsize=8)
def pdf_inhalt(daten: bytes) -> textaufbereitung.PdfInhalt:
    """PDF Seite für Seite (Text, eingescannte Seiten, Tabellen); zwischengespeichert, weil Text und Auswertung
    dieselbe Datei kurz nacheinander lesen."""
    return textaufbereitung.pdf_lesen(daten, max_seiten=MAX_PDF_SEITEN)


def text_aus_datei(dateiname: str, daten: bytes) -> str:
    """Text der Datei, normalisiert (PDF-Artefakte geglättet) und mit erkannten Tabellen als Sätzen am Ende."""
    endung = dateiname.rsplit(".", 1)[-1].lower() if "." in dateiname else ""
    if endung == "pdf":
        return gesperrte_ziffern_zusammenfuehren(pdf_inhalt(daten).text)[:MAX_ZEICHEN]
    if endung in BILD_ENDUNGEN:
        return ""  # Bilder werden abgelegt; Inhalt über das Unterlagen-Paket bei claude.ai auslesen
    return textaufbereitung.mit_tabellen(_roher_text(endung, daten))[:MAX_ZEICHEN]


def _roher_text(endung: str, daten: bytes) -> str:
    if endung == "docx":
        return _docx_text(daten)[:MAX_ZEICHEN]
    if endung in ("html", "htm"):
        from .extract import html_to_text

        return html_to_text(_decode(daten))[0][:MAX_ZEICHEN]
    if endung == "eml":
        return _eml_text(daten)[:MAX_ZEICHEN]
    if endung == "xlsx":
        return _xlsx_text(daten)[:MAX_ZEICHEN]
    if endung in ("txt", "md", "csv", "json", "xml", ""):
        return _decode(daten)[:MAX_ZEICHEN]
    raise DokumentFehler(f"Dateityp .{endung} wird nicht unterstützt (PDF, Word, Excel, TXT, HTML, E-Mail, Bilder).")


_GESPERRT = re.compile(r"(?<![\d.,])\d(?:  [\d.,]){3,}(?![\d.,])")


def gesperrte_ziffern_zusammenfuehren(text: str) -> str:
    """„1  8  0  .  0  0  0  ,  0  0“ → „180.000,00“ (Wirtschaftspläne mit gesperrt gesetzten Ziffern).

    Nur Ziffernfolgen mit genau zwei Leerzeichen dazwischen – normale Tabellen („1 2 3“) bleiben unverändert."""
    return _GESPERRT.sub(lambda m: m.group(0).replace("  ", ""), text)


def ist_bild(dateiname: str) -> bool:
    return "." in dateiname and dateiname.rsplit(".", 1)[-1].lower() in BILD_ENDUNGEN


def _xlsx_text(daten: bytes) -> str:
    """Zellinhalte zeilenweise (berechnete Werte, keine Formeln) – z. B. eigene Kalkulationen."""
    import openpyxl

    try:
        wb = openpyxl.load_workbook(io.BytesIO(daten), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001 – openpyxl wirft je nach Defekt verschiedene Fehler
        raise DokumentFehler("Excel-Datei nicht lesbar (nur .xlsx, nicht .xls).") from exc
    zeilen = []
    try:
        for ws in wb.worksheets:
            zeilen.append(f"== {ws.title} ==")
            for row in ws.iter_rows(values_only=True):
                werte = [str(v) for v in row if v not in (None, "")]
                if werte:
                    zeilen.append("\t".join(werte))
    finally:
        wb.close()
    return "\n".join(zeilen)


def _decode(daten: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return daten.decode(enc)
        except UnicodeDecodeError:
            continue
    return daten.decode("utf-8", errors="replace")


def _docx_text(daten: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(daten)) as z:
            xml = z.read("word/document.xml").decode("utf-8", errors="replace")
    except (zipfile.BadZipFile, KeyError) as exc:
        raise DokumentFehler("Word-Datei nicht lesbar (nur .docx, nicht .doc).") from exc
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"<w:(?:tab|br|cr)\s*/>", "\t", xml).replace("</w:tc>", "\t")  # Tabulator, Umbruch, Tabellenzelle
    return html.unescape(re.sub(r"<[^>]+>", "", xml))  # „&amp;“ → „&“


def _eml_text(daten: bytes) -> str:
    msg = email.message_from_bytes(daten, policy=policy.default)
    teile = [f"Betreff: {msg.get('subject', '')}", f"Von: {msg.get('from', '')}", f"Datum: {msg.get('date', '')}", ""]
    if msg.is_multipart():
        texte = [p for p in msg.walk() if p.get_content_type() == "text/plain"]
        if not texte:  # nur HTML-Fassung: umwandeln. Sonst ist HTML dieselbe Mail doppelt (Funde doppelt gezählt)
            from .extract import html_to_text

            texte = [p for p in msg.walk() if p.get_content_type() == "text/html"]
            teile.extend(html_to_text(p.get_content())[0] for p in texte)
        else:
            teile.extend(p.get_content() for p in texte)
    elif msg.get_content_type() == "text/html":
        from .extract import html_to_text

        teile.append(html_to_text(msg.get_content())[0])
    else:
        teile.append(msg.get_content())
    return "\n".join(str(t) for t in teile)


# ---------------------------------------------------------------------------
# Dokumenttyp erkennen
# ---------------------------------------------------------------------------

DOKUMENTTYPEN: list[tuple[str, list[str]]] = [
    ("WEG-Protokoll", [r"eigentümerversammlung", r"protokoll", r"tagesordnung", r"\bTOP\b", r"beschluss"]),
    ("Wirtschaftsplan", [r"wirtschaftsplan", r"hausgeld", r"erhaltungsrücklage|instandhaltungsrücklage"]),
    (
        "Jahresabrechnung",
        [
            r"jahresabrechnung|hausgeld-?abrechnung|wohngeldabrechnung|(?:einzel|gesamt)abrechnung",
            r"abrechnungsspitze|nachzahlung|guthaben",
            r"abrechnungszeitraum|abrechnungsjahr|abrechnungsperiode",
            r"verteil(?:er|ungs)schlüssel|umlageschlüssel",
        ],
    ),
    ("Mietvertrag", [r"mietvertrag", r"mieter", r"vermieter", r"kaution"]),
    ("Energieausweis", [r"energieausweis", r"kwh/\(?m", r"endenergie"]),
    ("Teilungserklärung", [r"teilungserklärung", r"miteigentumsanteil", r"sondereigentum"]),
    (
        "Grundbuchauszug",
        [r"grundbuch\s+von", r"bestandsverzeichnis", r"abteilung\s+(?:ii|2)\b", r"abteilung\s+(?:iii|3)\b", r"blatt"],
    ),
    (
        "Exposé",
        [
            r"kaufpreis|verkaufspreis",
            r"provision|courtage",
            r"wohnfläche|\d\s*(?:m²|qm)",
            r"objektbeschreibung|lage",
            r"expos[ée]|datenblatt",
        ],
    ),
    ("Kalkulation", [r"kaufnebenkosten", r"\bafa\b", r"tilgung|zins", r"kaltmiete|noi\b", r"grunderwerbsteuer"]),
    ("Makler-Nachricht", [r"betreff:|von:", r"sehr geehrte|hallo", r"anbei|im anhang|unterlagen"]),
]


# Übliche Kürzel in Dateinamen von Makler-Unterlagen. Zählen doppelt, weil gescannte PDFs oft keinen Text haben
# und der Dateiname dann der einzige Hinweis ist (z. B. „MV.pdf“, „Protokoll EV 2024.pdf“, „WP 2025.pdf“).
DATEINAME_TYPEN: list[tuple[str, str]] = [
    ("Mietvertrag", r"(?:^|[^a-z])mv(?:[^a-z]|$)|mietvertrag"),
    ("WEG-Protokoll", r"(?:^|[^a-z])(?:ev|etv|aoetv|wev)(?:[^a-z]|$)|eigentümerversammlung"),
    ("Wirtschaftsplan", r"(?:^|[^a-z])wp(?:[^a-z]|$)|wirtschaftsplan"),
    (
        "Jahresabrechnung",
        r"(?:^|[^a-z])(?:hga|ja|jab|hgea)(?:[^a-z]|$)|jahresabrechnung|(?:hausgeld|wohngeld|einzel|gesamt)-?abrechnung",
    ),
    ("Teilungserklärung", r"(?:^|[^a-z])te(?:[^a-z]|$)|teilungserklärung"),
    ("Energieausweis", r"energieausweis|(?:^|[^a-z])ea(?:[^a-z]|$)"),
    ("Grundbuchauszug", r"grundbuch|(?:^|[^a-z])gb(?:[^a-z]|$)"),
]
DATEINAME_PUNKTE = 2


def typ_auswahl() -> list[str]:
    """Alle Dokumenttypen für die Korrektur von Hand (Reihenfolge wie in der Erkennung)."""
    return [t for t, _ in DOKUMENTTYPEN] + ["Sonstiges", BILD]


MIN_TEXT = 50  # Zeichen; darunter gilt ein PDF als gescannt (kein auswertbarer Text)
SCAN_MARKE = "eingescannt"  # steht in jedem Scan-Hinweis; „Nächste Schritte“ erkennt Scans daran
SCAN_HINWEIS = (
    "{was} Kostenlos auswerten: unter „KI über claude.ai“ das Unterlagen-Paket herunterladen (enthält auch Scans und "
    "Fotos), bei claude.ai hochladen und die Antwort einfügen."
)


def dokumenttyp(text: str, dateiname: str = "") -> str:
    if ist_bild(dateiname):
        return BILD
    t = (dateiname + "\n" + text[:40_000]).lower()
    stamm = dateiname.rsplit(".", 1)[0].lower()
    best, punkte = "Sonstiges", 0
    for typ, muster in DOKUMENTTYPEN:
        p = sum(1 for m in muster if re.search(m, t, re.IGNORECASE))
        p += sum(DATEINAME_PUNKTE for ty, m in DATEINAME_TYPEN if ty == typ and re.search(m, stamm))
        if p > punkte:
            best, punkte = typ, p
    return best if punkte >= 2 else "Sonstiges"


# ---------------------------------------------------------------------------
# Risiko-Scanner
# ---------------------------------------------------------------------------

# (Kategorie, Schwere 1–3, Regex, Erklärung)
REGELN: list[tuple[str, int, str, str]] = [
    (
        "Sonderumlage",
        3,
        begriffe.muster("sonderumlage"),
        "Sonderumlage erwähnt – Höhe, Beschlussdatum und wer zahlt (Käufer/Verkäufer) klären.",
    ),
    (
        "Sanierung Dach",
        2,
        r"dach(?:sanierung|erneuerung|undicht|schaden|reparatur)",
        "Dacharbeiten – Kosten und Finanzierung (Rücklage/Sonderumlage) prüfen.",
    ),
    (
        "Sanierung Fassade",
        2,
        r"fassade(?:nsanierung|nanstrich|nschaden)?|wärmedämm|WDVS",
        "Fassade/Dämmung – größere Maßnahme möglich.",
    ),
    ("Fenster", 1, r"fenster(?:tausch|erneuerung|sanierung)", "Fenstertausch geplant oder diskutiert."),
    (
        "Heizung",
        2,
        r"heizung(?:stausch|serneuerung|sanlage defekt|sausfall)|kessel(?:tausch)?|\bGEG\b|wärmepumpe|heizungsgesetz",
        "Heizungsthema – Austauschpflicht/Kosten nach GEG prüfen.",
    ),
    (
        "Leitungen",
        2,
        r"strang(?:sanierung)?|steigleitung|wasserschaden|rohrbruch|bleileitung|abwasserleitung",
        "Leitungs-/Wasserschaden – Strangsanierung ist teuer.",
    ),
    (
        "Feuchtigkeit/Schimmel",
        3,
        r"schimmel|feucht(?:igkeit|e wände|er keller)|nässe|salzausblühung|hausschwamm",
        "Feuchte/Schimmel – Ursache und Sanierungsaufwand klären.",
    ),
    (
        "Schadstoffe",
        3,
        r"asbest|\bPCB\b|\bPAK\b|teerhaltig|schadstoff",
        "Schadstoffverdacht – Gutachten/Kosten klären.",
    ),
    ("Elektrik", 2, r"elektrik|elektroinstallation|sicherungskasten|stromleitung", "Elektrik – Alter/Zustand prüfen."),
    (
        "Rechtsstreit",
        3,
        r"\bklage\b|(?:amts|land)?gericht\b|anfechtung|rechtsanwalt|rechtsstreit",
        "Rechtsstreit in der WEG oder mit Dritten – Kostenrisiko.",
    ),
    (
        "Hausgeldrückstände",
        3,
        r"hausgeldrückst|rückständ|zahlungsverzug|säumig|mahnverfahren|zwangsversteigerung",
        "Hausgeldrückstände anderer Eigentümer – Liquidität der WEG gefährdet.",
    ),
    (
        "Verwalterwechsel",
        1,
        r"verwalterwechsel|neue[rn]? verwalt|abberuf|kündigung der verwaltung",
        "Verwalterwechsel – Ursache erfragen.",
    ),
    (
        "Rücklage niedrig/aufgebraucht",
        3,
        r"rücklage (?:ist )?(?:aufgebraucht|nicht ausreichend|zu gering|unzureichend)|unterdeckung",
        "Rücklage reicht nicht – Sonderumlagen wahrscheinlich.",
    ),
    (
        "Hausgelderhöhung",
        2,
        r"(?:erhöhung|anhebung) (?:des )?hausgeld|hausgeld(?:erhöhung|anpassung)",
        "Hausgeld wird erhöht.",
    ),
    (
        "Kredit der WEG",
        2,
        r"(?:wEG-?)?darlehen der (?:gemeinschaft|weg)|kreditaufnahme|finanzierung durch die gemeinschaft",
        "WEG nimmt Kredit auf – laufende Belastung im Hausgeld.",
    ),
    (
        "Mietrückstand/Streit Mieter",
        3,
        r"mietrückstand|mietminderung|räumungsklage|fristlose kündigung|mietschulden",
        "Probleme mit Mietern – Ertrag unsicher.",
    ),
    # „Leerstandszuschlag“ ist ein Fachbegriff im Energieausweis, kein Leerstand
    (
        "Leerstand",
        2,
        r"leerstand(?!s?zuschl)|leer ?stehend|unvermietet",
        "Leerstand – Ursache und Vermietbarkeit klären.",
    ),
    (
        "Erbbaurecht/Lasten",
        3,
        r"erbbaurecht|erbbauzins|nießbrauch|wohnrecht|vorkaufsrecht|baulast",
        "Belastung im Grundbuch/Erbbaurecht – Wert und Finanzierbarkeit prüfen.",
    ),
    (
        "Denkmalschutz",
        1,
        r"denkmal",
        "Denkmalschutz – Auflagen und Kosten, Steuervorteile nur für begünstigte Maßnahmen.",
    ),
    (
        "Erhaltungssatzung/Sanierungsgebiet",
        1,
        r"erhaltungssatzung|milieuschutz|erhaltungsgebiet|sanierungsgebiet|sanierungsvermerk|ausgleichsbetrag",
        "Städtebaurecht – Genehmigungspflichten, ggf. Ausgleichsbetrag (§§ 144, 154, 172 BauGB).",
    ),
    (
        "Brandschutz/Auflagen",
        2,
        r"brandschutz|bauaufsicht|auflage der behörde|nutzungsuntersagung",
        "Behördliche Auflagen.",
    ),
    (
        "Renovierungsbedarf",
        2,
        r"renovierungsbedürftig|sanierungsbedürftig|modernisierungsbedürftig|instandsetzungsstau|sanierungsstau",
        "Renovierungsbedarf ausdrücklich genannt – Kosten kalkulieren.",
    ),
]

POSITIV: list[tuple[str, str, str]] = [
    (
        "Saniert",
        r"(?:kern)?saniert (?:\d{4}|im jahr)|sanierung (?:\d{4}|abgeschlossen)|neu(?:es|e)? (?:dach|fenster|heizung|bad)",
        "Sanierung/Modernisierung erwähnt.",
    ),
    ("Vollvermietet", r"voll ?vermietet|keine leerstände", "Vollvermietung erwähnt."),
    ("Rücklage gut", r"rücklage (?:ist )?(?:gut|solide|ausreichend|hoch)", "Rücklage als ausreichend beschrieben."),
]

BETRAG = r"(\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:,\d{1,2})?)\s*(?:€|EUR|Euro)"


@dataclass
class Fund:
    kategorie: str
    schwere: int  # 1 Hinweis, 2 prüfen, 3 kritisch; 0 = positiv
    erklaerung: str
    auszug: str
    betrag: float | None = None


@dataclass
class DokumentAuswertung:
    dateiname: str
    typ: str
    zeichen: int
    funde: list[Fund] = field(default_factory=list)
    kennzahlen: dict[str, float | str | bool | list[str]] = field(default_factory=dict)
    links: list[str] = field(default_factory=list)
    hinweise: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _auszug(text: str, start: int, ende: int, breite: int = 160) -> str:
    a, b = max(start - breite // 2, 0), min(ende + breite // 2, len(text))
    return re.sub(r"\s+", " ", text[a:b]).strip()


def _betrag_nahe(text: str, pos: int, fenster: int = 200) -> float | None:
    m = re.search(BETRAG, text[pos : pos + fenster])
    return parse_de_number(m.group(1)) if m else None


def risiken_suchen(text: str, max_je_kategorie: int = 3) -> list[Fund]:
    funde: list[Fund] = []
    for kat, schwere, muster, erkl in REGELN:
        treffer = itertools.islice(re.finditer(muster, text, re.IGNORECASE), max_je_kategorie)
        for m in treffer:
            funde.append(Fund(kat, schwere, erkl, _auszug(text, m.start(), m.end()), _betrag_nahe(text, m.start())))
    for kat, muster, erkl in POSITIV:
        positiv = re.search(muster, text, re.IGNORECASE)
        if positiv:
            funde.append(Fund(kat, 0, erkl, _auszug(text, positiv.start(), positiv.end())))
    return funde


KENNZAHL_MUSTER: dict[str, str] = {
    "ruecklage_stand": r"(?:stand|bestand|höhe)\s+(?:der\s+)?"
    + begriffe.muster("ruecklage")
    + r"[^\d]{0,40}"
    + BETRAG
    + r"|"
    + begriffe.muster("ruecklage")
    + r"[^\d\n]{0,40}(?:stand|bestand|per|zum)[^\d\n]{0,25}(?:\d{1,2}\.\d{1,2}\.\d{2,4}[^\d\n]{0,10})?"
    + BETRAG,
    "ruecklage_zufuehrung": r"zuf(?:ü|ue)hrung[^\d\n]{0,50}" + BETRAG,
    "hausgeld": begriffe.muster("hausgeld") + r"[^\d\n]{0,40}" + BETRAG,
    "sonderumlage_betrag": begriffe.muster("sonderumlage") + r"[^\d\n]{0,80}" + BETRAG,
}


def kennzahlen_suchen(text: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for key, muster in KENNZAHL_MUSTER.items():
        m = re.search(muster, text, re.IGNORECASE)
        if m:
            wert = next((g for g in m.groups() if g), None)
            zahl = parse_de_number(wert) if wert else None
            if zahl is not None:
                out[key] = zahl
    m = re.search(r"(\d{1,4})\s*(?:wohnungen|wohneinheiten|einheiten|eigentümer)\b", text, re.IGNORECASE)
    if m:
        out["einheiten_weg"] = float(m.group(1))
    return out


PORTAL_LINK = re.compile(
    r"https?://(?:www\.)?(?:immobilienscout24|immowelt|immonet|kleinanzeigen|ohne-makler|"
    r"immobilien\.[a-z-]+|[a-z0-9-]+\.de/(?:expose|immobilie|angebot))[^\s\"'<>)]*",
    re.IGNORECASE,
)


_KENNWERT = re.compile(
    # PDFs setzen den Wert oft ein, zwei Zeilen tiefer
    r"endenergie(?:verbrauch|bedarf)[^\d\n]{0,40}(?:\n[ \t]*){0,2}(\d{1,3}(?:,\d{1,2})?)\s*kWh\s*/\s*\(?\s*m\s*[²2]",
    re.IGNORECASE,
)


def energiekennwert(text: str) -> tuple[float, str] | None:
    """Endenergie-Kennwert (kWh/(m²·a)) aus einem Energieausweis – nicht der Primärenergiewert.

    Der Wert muss direkt hinter der Bezeichnung „Endenergieverbrauch/-bedarf“ stehen (gleiche oder nächste Zeile).
    Sonst None – lieber leer als den Primärenergiewert erwischen."""
    m = _KENNWERT.search(text)
    if not m:
        return None
    wert = parse_de_number(m.group(1))
    return (wert, re.sub(r"\s+", " ", m.group(0)).strip()) if wert else None


_KLASSE = re.compile(r"(?:energie)?effizienzklasse\s*:?\s*(A\+|[A-H])(?![a-zäöü])", re.IGNORECASE)


def energieklasse(text: str) -> tuple[str, str] | None:
    """Effizienzklasse, wenn sie ausdrücklich genannt ist („Energieeffizienzklasse D“); sonst None."""
    m = _KLASSE.search(text)
    return (m.group(1).upper(), re.sub(r"\s+", " ", m.group(0)).strip()) if m else None


def links_suchen(text: str) -> list[str]:
    seen: list[str] = []
    for m in PORTAL_LINK.finditer(text):
        u = m.group(0).rstrip(".,;")
        if u not in seen:
            seen.append(u)
    return seen


def auswerten(dateiname: str, daten: bytes | None = None, text: str | None = None) -> DokumentAuswertung:
    if text is None:
        if daten is None:
            raise DokumentFehler("Weder Datei noch Text übergeben.")
        text = text_aus_datei(dateiname, daten)
    a = DokumentAuswertung(dateiname=dateiname, typ=dokumenttyp(text, dateiname), zeichen=len(text))
    if a.typ == BILD:
        a.hinweise.append(
            "Bild abgelegt – das Tool liest keinen Text aus Bildern. Es steckt im Unterlagen-Paket für claude.ai; "
            "dort wird es mit ausgewertet."
        )
        return a
    if a.typ == "Kalkulation":
        # eigene Rechnung: abgelegt, aber nicht nach Risiko-Stichworten durchsucht (z. B. „Leerstand 3 %“ ist Annahme)
        a.hinweise.append(
            "Eigene Kalkulation abgelegt – Vergleich mit dem Tool unter Analyse → Dokumente; Werte werden nicht übernommen."
        )
        return a
    inhalt = pdf_inhalt(daten) if daten is not None and dateiname.lower().endswith(".pdf") else None
    if len(text.strip()) < MIN_TEXT:
        a.hinweise.append(SCAN_HINWEIS.format(was="Kein Text gefunden – die PDF ist eingescannt bzw. ein Bild."))
        return a
    if inhalt is not None and inhalt.gescannt:
        seiten = textaufbereitung.seiten_text(inhalt.gescannt)
        a.hinweise.append(
            SCAN_HINWEIS.format(
                was=f"Seite {seiten} von {inhalt.seiten} ist eingescannt (kein Text) und wurde nicht ausgewertet."
            )
        )
    tabellen = inhalt.tabellen if inhalt is not None else textaufbereitung.tabellen_lesen(text)
    if tabellen:
        n = sum(len(t.zeilen) for t in tabellen)
        a.hinweise.append(f"Mieterliste als Tabelle erkannt ({n} Wohnungen) – Flächen und Mieten je Wohnung gelesen.")
    a.funde = risiken_suchen(text)
    a.kennzahlen = {**kennzahlen_suchen(text)}
    a.kennzahlen.update(wegunterlagen.auslesen(text))
    a.kennzahlen.update(grundbuch.auslesen(text))
    a.links = links_suchen(text)
    return a


def funde_zusammenfassen(auswertungen: list[DokumentAuswertung]) -> dict[str, list[Fund]]:
    """Gruppiert alle Funde nach Kategorie, kritischste zuerst."""
    grp: dict[str, list[Fund]] = {}
    for a in auswertungen:
        for f in a.funde:
            grp.setdefault(f.kategorie, []).append(f)
    return dict(sorted(grp.items(), key=lambda kv: -max(f.schwere for f in kv[1])))


# ---------------------------------------------------------------------------
# Titelbild der Objektkarte
# ---------------------------------------------------------------------------

_FOTO = re.compile(r"foto|ansicht|aussen|außen|fassade|titel|haus|gebäude|front|wohnzimmer|cover", re.I)
_PLAN = re.compile(r"grundriss|gr[-_ ]|plan|schnitt|lageplan|flurkarte|energieausweis|skizze", re.I)
_WE_IM_NAMEN = re.compile(r"(?:^|[^a-z])(?:we|whg|wohnung|nr)[\s._-]*0*(\d{1,4})(?!\d)", re.I)


def wohnungsnummern(bezeichnungen: list[str]) -> set[str]:
    """Nummern der eigenen Wohnungen („WE 12“, „Wohnung 3“) – zum Abgleich mit Bild-Dateinamen."""
    return {m.group(1).lstrip("0") for b in bezeichnungen for m in [_WE_IM_NAMEN.search(" " + b)] if m}


def titelbild_waehlen(dateinamen: list[str], eigene_we: set[str], gewaehlt: str | None = None) -> str | None:
    """Titelbild für die Objektkarte. Eigene Wahl gewinnt; sonst Fotos vor neutralen Bildern. Nie automatisch:
    Grundrisse/Pläne (zeigen oft eine andere Wohnung als die gekaufte – außer die Nummer passt) und Bilder mit der
    Nummer einer fremden Wohnung. Lieber kein Bild als ein falsches."""
    if gewaehlt and gewaehlt in dateinamen:
        return gewaehlt
    beste, punkte = None, -1
    for name in dateinamen:
        if "." not in name or name.rsplit(".", 1)[-1].lower() not in VORSCHAU_ENDUNGEN:
            continue
        stamm = name.rsplit(".", 1)[0]
        we = _WE_IM_NAMEN.search(" " + stamm)
        fremd = we is not None and we.group(1).lstrip("0") not in eigene_we
        if fremd:
            continue
        # Grundriss der eigenen Wohnung: ja (0), unbekannter Grundriss: nein (−1); Foto 2, sonstiges Bild 1
        plan = 0 if we is not None else -1
        p = plan if _PLAN.search(stamm) else (2 if _FOTO.search(stamm) else 1)
        if p > punkte:
            beste, punkte = name, p
    return beste if punkte >= 0 else None
