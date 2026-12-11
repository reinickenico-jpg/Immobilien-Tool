"""Entscheidungsdashboard (Roadmap #21): Kauf-Freigabe, harte Ausschlusskriterien, nächste Schritte, Memorandum.

Reihenfolge der Entscheidung:

1. **Nein** – ein hartes Ausschlusskriterium ist mit vorhandenen Daten erfüllt (``config/defaults.json →
   entscheidung``). Unbekannte Werte lösen keinen Ausschluss aus; sie fallen unter die Datenqualität.
2. **Gesperrt** – kritische Daten fehlen oder widersprechen sich (Roadmap #8). Ohne sie gibt es keine Freigabe.
3. **Nur mit Preisnachlass** – der Angebotspreis liegt über der Abbruchgrenze (Roadmap #16).
4. **Freigabe unter Vorbehalt** – alle Prüfungen bestanden; Due Diligence, Finanzierungszusage und Notarentwurf
   stehen noch aus.

Oberfläche und Export (PDF/Excel) nutzen dieselbe Zeilenliste aus :func:`memorandum_zeilen`, damit überall
dieselben Zahlen stehen.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from datetime import date

from . import __version__, design
from .config import load_defaults, regelstand
from .datenqualitaet import Qualitaet
from .datenqualitaet import bewerten as qualitaet_bewerten
from .formatting import eur, num, pct
from .pipeline import FullAnalysis
from .risiken import SCHLECHT, Punkt
from .weg import WegAuswertung

NEIN, GESPERRT, VERHANDELN, FREIGABE = "nein", "gesperrt", "verhandeln", "freigabe"
TITEL = {
    NEIN: "Nicht kaufen – Ausschlusskriterium erfüllt",
    GESPERRT: "Kauf-Freigabe gesperrt – kritische Daten fehlen",
    VERHANDELN: "Nur mit Preisnachlass",
    FREIGABE: "Freigabe unter Vorbehalt der Due Diligence",
}
EINHEITEN = ("eur", "pct", "num", "text")
# Ausschlusskriterium greift / greift nicht / nicht prüfbar (Textzeichen, auch für Excel und PDF)
AUSSCHLUSS_TEXT = {
    True: design.zeichen(design.RISIKO, "greift"),
    False: design.zeichen(design.OK, "nein"),
    None: design.zeichen(design.OFFEN, "nicht prüfbar"),
}


def _cfg() -> dict:
    return load_defaults().get("entscheidung", {})


@dataclass
class Kriterium:
    name: str
    erfuellt: bool | None  # True = Ausschluss greift, None = nicht prüfbar (Daten fehlen)
    detail: str


@dataclass
class Zeile:
    abschnitt: str
    bezeichnung: str
    zahl: float | None
    einheit: str  # "eur" | "pct" | "num" | "text"
    text: str  # angezeigter Wert – identisch in Oberfläche, PDF und Excel


@dataclass
class Entscheidung:
    status: str
    titel: str
    begruendung: list[str]
    qualitaet: Qualitaet
    ausschluesse: list[Kriterium]
    risiken: list[str]
    naechste_schritte: list[str]
    zeilen: list[Zeile] = field(default_factory=list)

    @property
    def freigegeben(self) -> bool:
        return self.status == FREIGABE


def ausschlusskriterien(a: FullAnalysis, weg_auswertung: WegAuswertung | None = None) -> list[Kriterium]:
    c = _cfg()
    p, f = a.prop, a.fin
    out: list[Kriterium] = []
    if c.get("erbbaurecht_ausschliessen", True):
        out.append(
            Kriterium(
                "Erbbaurecht",
                p.erbbaurecht,
                {True: "Erbbaurecht laut Angaben", False: "Volleigentum", None: "nicht geprüft"}[p.erbbaurecht],
            )
        )
    klassen = [k.upper() for k in c.get("energieklassen_ausschliessen", [])]
    if klassen:
        ek = (p.energieklasse or "").strip().upper()[:1] or None
        out.append(
            Kriterium(
                f"Energieklasse {', '.join(klassen)}",
                (ek in klassen) if ek else None,
                f"Klasse {p.energieklasse}" if ek else "Energieklasse unbekannt",
            )
        )
    dscr_min = c.get("dscr_min_hart")
    if dscr_min is not None:
        out.append(
            Kriterium(
                f"DSCR unter {num(dscr_min)}",
                (f.dscr_vor < dscr_min) if f.dscr_vor is not None else None,
                f"DSCR {num(f.dscr_vor)}" if f.dscr_vor is not None else "nicht berechenbar",
            )
        )
    br_min = c.get("bruttorendite_min_hart")
    if br_min is not None:
        out.append(
            Kriterium(
                f"Bruttorendite unter {pct(br_min, 0)}",
                (f.bruttorendite < br_min) if f.bruttorendite is not None else None,
                f"IST-Bruttorendite {pct(f.bruttorendite)}" if f.bruttorendite is not None else "nicht berechenbar",
            )
        )
    su_max = c.get("sonderumlage_max_anteil_kaufpreis")
    if su_max is not None:
        luecke = weg_auswertung.luecke_gesamt if weg_auswertung else None
        quote = luecke / p.kaufpreis if luecke is not None and p.kaufpreis else None
        out.append(
            Kriterium(
                f"Ungedeckte Sonderumlagen über {pct(su_max, 0)} des Kaufpreises",
                (quote > su_max) if quote is not None else None,
                f"{eur(luecke, 0)} = {pct(quote, 1)} des Kaufpreises" if quote is not None else "keine WEG-Daten",
            )
        )
    if c.get("ueberschwemmungsgebiet_festgesetzt_ausschliessen", False):
        stufe = a.hochwasser_stufe
        out.append(
            Kriterium(
                "Überschwemmungsgebiet (festgesetzt oder HQ100)",
                None if stufe is None else stufe == "hoch",
                {
                    None: "nicht abgefragt (Live-Abgleich fehlt oder Kartendienst nicht erreichbar)",
                    "hoch": "liegt im festgesetzten Überschwemmungsgebiet oder in der HQ100-Fläche",
                    "mittel": "nur bei Extremhochwasser bzw. überschwemmungsgefährdet",
                }.get(stufe, "kein Überschwemmungsgebiet am Objektpunkt"),
            )
        )
    mw_max = c.get("kaufpreis_max_ueber_marktwert_oben")
    if mw_max is not None:
        oben = a.marktwert.band_oben if a.marktwert else None
        ueber = p.kaufpreis / oben - 1 if oben and p.kaufpreis else None
        out.append(
            Kriterium(
                f"Kaufpreis mehr als {pct(mw_max, 0)} über oberem Marktwert",
                (ueber > mw_max) if ueber is not None else None,
                f"{pct(ueber, 1)} gegenüber {eur(oben, 0)}" if ueber is not None else "Marktwert unbekannt",
            )
        )
    return out


def _wert(z: float | None, einheit: str, nachkomma: int = 0) -> str:
    if einheit == "eur":
        return eur(z, nachkomma)
    if einheit == "pct":
        return pct(z, nachkomma or 2)
    if einheit == "num":
        return num(z, nachkomma or 2)
    return "–" if z is None else str(z)


def memorandum_zeilen(a: FullAnalysis, e: Entscheidung) -> list[Zeile]:
    f, t, v, m = a.fin, a.tax, a.verhandlung, a.marktwert
    zeilen: list[Zeile] = []

    def add(abschnitt: str, bez: str, z: float | None, einheit: str, nachkomma: int = 0) -> None:
        zeilen.append(Zeile(abschnitt, bez, z, einheit, _wert(z, einheit, nachkomma)))

    def txt(abschnitt: str, bez: str, text: str) -> None:
        zeilen.append(Zeile(abschnitt, bez, None, "text", text))

    txt("Entscheidung", "Ergebnis", e.titel)
    for i, b in enumerate(e.begruendung, 1):
        txt("Entscheidung", f"Grund {i}", b)
    add("Entscheidung", "Datenqualität", e.qualitaet.quote, "pct", 0)
    s = "Objekt"
    txt(s, "Name", a.prop.name)
    txt(s, "Ort", ", ".join(x for x in (a.prop.adresse, a.prop.plz, a.prop.ort) if x) or "–")
    add(s, "Wohnungen", float(f.miete.anzahl_wohnungen), "num", 0)
    add(s, "Wohnfläche m²", a.prop.wohnflaeche, "num", 2)
    txt(s, "Baujahr", str(a.prop.baujahr or "–"))
    s = "Preis & Marktwert"
    add(s, "Angebotspreis", f.kosten.kaufpreis, "eur")
    add(s, "Erwerbskosten gesamt", f.kosten.gesamt, "eur")
    if m:
        add(s, "Marktwert unten", m.band_unten, "eur")
        add(s, "Marktwert Mitte", m.band_mitte, "eur")
        add(s, "Marktwert oben", m.band_oben, "eur")
        txt(s, "Position Kaufpreis", m.position)
    s = "Kaufpreisgrenzen"
    if v:
        add(s, "Erstangebot", v.erstangebot, "eur")
        add(s, "Zielpreis", v.zielpreis, "eur")
        add(s, "Abbruchgrenze", v.abbruchgrenze, "eur")
        txt(s, "Abbruchgrenze bestimmt durch", v.abbruch_grund)
        add(s, "CF-neutral vor Steuern", v.cf_neutral_vor, "eur")
        add(s, "CF-neutral nach Steuern", v.cf_neutral_nach, "eur")
    s = "Rendite & Cashflow"
    add(s, "IST-Kaltmiete / Monat", f.miete.R, "eur", 2)
    add(s, "IST-Bruttorendite", f.bruttorendite, "pct", 2)
    add(s, "Kaufpreisfaktor", f.kaufpreisfaktor, "num", 1)
    add(s, "Rate / Monat", f.rate, "eur", 2)
    add(s, "CF vor Steuern / Monat", f.cf_vor_steuern_monat, "eur", 2)
    add(s, "CF nach Steuern / Monat", t.cf_nach_steuern_monat, "eur", 2)
    add(s, "DSCR vor Rücklagen", f.dscr_vor, "num", 2)
    for k in e.ausschluesse:
        symbol = AUSSCHLUSS_TEXT[k.erfuellt]
        txt("Ausschlusskriterien", k.name, f"{symbol} – {k.detail}")
    for r in e.risiken:
        txt("Risiken", "Risiko", r)
    for i, n in enumerate(e.naechste_schritte, 1):
        txt("Nächste Schritte", f"{i}.", n)
    return zeilen


def entscheiden(
    a: FullAnalysis,
    risiko_punkte: list[Punkt] | None = None,
    weg_auswertung: WegAuswertung | None = None,
    offene_aufgaben: list[str] | None = None,
) -> Entscheidung:
    q = qualitaet_bewerten(a.prop, a.fin)
    krit = ausschlusskriterien(a, weg_auswertung)
    greifen = [k for k in krit if k.erfuellt]
    v = a.verhandlung
    begruendung: list[str] = []
    schritte: list[str] = []
    if greifen:
        status = NEIN
        begruendung += [f"{k.name}: {k.detail}" for k in greifen]
    elif not q.entscheidungsreif:
        status = GESPERRT
        begruendung += [f"Fehlt/unklar: {x}" for x in q.kritische_luecken]
        begruendung += [f"Widerspruch: {x}" for x in q.konflikte]
    elif v is None or v.abbruchgrenze is None:
        status = GESPERRT
        begruendung.append("Abbruchgrenze nicht berechenbar.")
    elif v.abstand_abbruch is not None and v.abstand_abbruch > 0:
        status = VERHANDELN
        begruendung.append(
            f"Angebotspreis {eur(v.kaufpreis, 0)} liegt {eur(v.abstand_abbruch, 0)} über der Abbruchgrenze "
            f"{eur(v.abbruchgrenze, 0)} ({v.abbruch_grund})."
        )
    else:
        status = FREIGABE
        begruendung.append(
            f"Angebotspreis {eur(v.kaufpreis, 0)} liegt unter der Abbruchgrenze {eur(v.abbruchgrenze, 0)}; "
            "keine Ausschlusskriterien, keine kritischen Datenlücken."
        )

    if status == NEIN:
        schritte.append("Objekt nicht weiter verfolgen oder Ausschlusskriterium mit Belegen widerlegen.")
    for x in q.kritische_luecken:
        schritte.append(f"Klären und belegen: {x}")
    for x in q.konflikte:
        schritte.append(f"Widerspruch auflösen: {x}")
    if status == VERHANDELN and v and v.erstangebot is not None:
        schritte.append(
            f"Erstangebot {eur(v.erstangebot, 0)} abgeben (Entwurf unter Analyse → Zielpreise & Verhandlung), "
            f"nicht über {eur(v.abbruchgrenze, 0)} gehen."
        )
    if status == FREIGABE:
        schritte += [
            "Unterlagen-Checkliste abschließen (Mietverträge, Protokolle, Wirtschaftsplan, Teilungserklärung).",
            "Verbindliche Finanzierungszusage einholen.",
            "Kaufvertragsentwurf vom Notar prüfen (Checkliste Kaufvertrag/Notar).",
        ]
    schritte += [f"Aufgabe: {x}" for x in (offene_aufgaben or [])[:5]]
    if a.marktwert and a.marktwert.band_mitte is None:
        schritte.append("Marktwert-Grundlagen erfassen (Vergleichspreise, Bodenrichtwert) – Analyse → Marktwert.")

    risiken_txt = [f"{p.kategorie}: {p.text}" for p in (risiko_punkte or []) if p.bewertung == SCHLECHT]
    e = Entscheidung(status, TITEL[status], begruendung, q, krit, risiken_txt, list(dict.fromkeys(schritte)))
    e.zeilen = memorandum_zeilen(a, e)
    return e


# ---------------------------------------------------------------------------
# Export: Investmentmemorandum als Excel und PDF – aus denselben Zeilen wie die Oberfläche
# ---------------------------------------------------------------------------

ZAHLENFORMAT = {"eur": '#,##0.00 "€"', "pct": "0.00%", "num": "#,##0.00"}


def memorandum_excel(a: FullAnalysis, e: Entscheidung) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = "Memorandum"
    ws.append([f"Investmentmemorandum: {a.prop.name}"])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([f"Erstellt am {date.today():%d.%m.%Y} · App {__version__} · {regelstand()}"])
    ws.append(["Modellrechnung – keine Steuer-, Rechts- oder Anlageberatung."])
    ws.append([])
    ws.append(["Abschnitt", "Kennzahl", "Wert", "Anzeige"])
    for c in ws[5]:
        c.font = Font(bold=True)
    for z in e.zeilen:
        ws.append([z.abschnitt, z.bezeichnung, z.zahl if z.einheit != "text" else None, z.text])
        if z.zahl is not None and z.einheit in ZAHLENFORMAT:
            ws.cell(row=ws.max_row, column=3).number_format = ZAHLENFORMAT[z.einheit]
    # Inseratsdaten sind untrusted: Text nie als Formel speichern (openpyxl macht aus "=…" sonst eine Formel)
    for zeile in ws.iter_rows():
        for zelle in zeile:
            if isinstance(zelle.value, str) and zelle.value.startswith("="):
                zelle.data_type = "s"
    for spalte, breite in zip("ABCD", (22, 42, 16, 90), strict=True):
        ws.column_dimensions[spalte].width = breite
    puffer = io.BytesIO()
    wb.save(puffer)
    return puffer.getvalue()


_PDF_ERSATZ = {
    "€": "EUR",
    "–": "-",
    "—": "-",
    "„": '"',
    "“": '"',
    "”": '"',
    "‚": "'",
    "‘": "'",
    "’": "'",
    "…": "...",
    "≥": ">=",
    "≤": "<=",
    "×": "x",
    "÷": "/",
    "−": "-",
    "→": "->",
    "²": "2",
    "⛔": "[!]",
    "✗": "[!]",
    "✓": "[ok]",
    "✅": "[ok]",
    "❔": "[?]",
    "🔒": "",
    "🟠": "",
}


def pdf_text(s: str) -> str:
    """Text für die PDF-Standardschrift (Latin-1): Sonderzeichen ersetzen, Rest entfernen."""
    for alt, neu in _PDF_ERSATZ.items():
        s = s.replace(alt, neu)
    return s.encode("latin-1", "ignore").decode("latin-1").strip()


def memorandum_pdf(a: FullAnalysis, e: Entscheidung) -> bytes:
    from fpdf import FPDF

    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 15)
    pdf.multi_cell(0, 8, pdf_text(f"Investmentmemorandum: {a.prop.name}"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 8)
    pdf.multi_cell(
        0,
        5,
        pdf_text(
            f"Erstellt am {date.today():%d.%m.%Y} · App {__version__} · {regelstand()} · "
            "Modellrechnung, keine Steuer-, Rechts- oder Anlageberatung."
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    abschnitt = None
    breite = pdf.w - pdf.l_margin - pdf.r_margin
    for z in e.zeilen:
        if z.abschnitt != abschnitt:
            abschnitt = z.abschnitt
            pdf.ln(3)
            pdf.set_font("Helvetica", "B", 11)
            pdf.cell(0, 7, pdf_text(abschnitt), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 9)
        if z.einheit == "text" and len(z.text) > 60:
            pdf.multi_cell(breite, 5, pdf_text(f"{z.bezeichnung}: {z.text}"), new_x="LMARGIN", new_y="NEXT")
        else:
            pdf.cell(breite * 0.55, 5, pdf_text(z.bezeichnung))
            pdf.cell(breite * 0.45, 5, pdf_text(z.text), new_x="LMARGIN", new_y="NEXT", align="R")
    return bytes(pdf.output())
