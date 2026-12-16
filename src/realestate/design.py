"""Designsystem der Oberfläche (Roadmap #23) – ohne Streamlit, damit es testbar bleibt.

- **Navigation:** acht Bereiche (Dashboard, Meine Immobilien, Neue Analyse, Immobilienvergleich, Standortanalyse,
  Finanzierung, Berichte, Einstellungen). Jede Seite steht genau einmal darin; Bereiche mit mehreren Seiten zeigen
  sie als Umschalter. ``app.py`` ordnet nur noch die Seitenfunktionen zu.
- **Farben:** Theme in ``.streamlit/config.toml`` (hell und dunkel), Diagrammpalette in ``charts.py``. Hier steht
  nur die Kontrastprüfung, die ``tests/test_design.py`` auf beide Themes anwendet.
- **CSS:** ein statischer Block je Modus (hell/dunkel: Kartenfarben aus ``KARTE``). Niemals Inseratsdaten
  in HTML interpolieren.
"""

from __future__ import annotations

from dataclasses import dataclass

KONTRAST_MIN = 4.5  # WCAG 2.1 AA für normalen Text


@dataclass(frozen=True)
class Seite:
    titel: str  # Anzeige in Navigation und Hilfe
    icon: str  # Material-Symbol
    pfad: str  # URL-Pfad (Lesezeichen, Deep-Link)
    kurz: str  # eine Zeile für Hilfe und Tooltips


@dataclass(frozen=True)
class Bereich:
    """Eintrag der Hauptnavigation. Mehrere Seiten → eigene Bereichsseite mit Umschalter; eine Seite → die Seite."""

    icon: str
    pfad: str  # URL-Pfad der Bereichsseite (nur bei mehreren Seiten genutzt)


# Acht Bereiche (Teil 2 der Anforderungen). Die Reihenfolge ist die der Seitenleiste.
NAVIGATION: dict[str, list[Seite]] = {
    "Dashboard": [
        Seite("Dashboard", ":material/dashboard:", "dashboard", "Kennzahlen, Objektliste, Filter, Trends"),
    ],
    "Meine Immobilien": [
        Seite("Objektakte", ":material/folder_open:", "akte", "Kaufprozess, Kontakte, Notizen, Unterlagen, Preise"),
        Seite("Prozess & Aufgaben", ":material/task_alt:", "prozess", "Pipeline, Fristen, Preisüberwachung"),
        Seite("Portfolio & Bestand", ":material/account_balance_wallet:", "portfolio", "Bestand, Darlehen, Klumpen"),
    ],
    "Neue Analyse": [
        Seite("Objekt erfassen", ":material/add_home:", "erfassen", "Link, Exposé, Text oder KI einlesen"),
        Seite("Investmentrechner", ":material/function:", "rechner", "Schnellrechnung, Szenarien, Maximalpreis"),
        Seite("Analyse", ":material/calculate:", "analyse", "Cashflow, Finanzierung, Steuern, Stresstests"),
    ],
    "Immobilienvergleich": [
        Seite("Vergleich", ":material/compare_arrows:", "vergleich", "gespeicherte Objekte nebeneinander"),
    ],
    "Standortanalyse": [
        Seite("Lage", ":material/location_on:", "lage", "Lagedaten, Hochwasser, Bodenrichtwert, Einschätzung"),
        Seite("Rendite-Preisatlas", ":material/map:", "preisatlas", "Karte und Ranking aus eigenen Daten"),
    ],
    "Finanzierung": [
        Seite("Finanzierungsplan", ":material/account_balance:", "finanzierungsplan", "Darlehen, Raten, Restschuld"),
        Seite("Bankgespräch", ":material/handshake:", "bank", "Bank-Sicht, Haushalt, Vermögen"),
    ],
    "Berichte": [
        Seite("Entscheidung", ":material/gavel:", "entscheidung", "Kauf-Freigabe, Memorandum, Komitee"),
        Seite("Checklisten", ":material/checklist:", "checklisten", "Unterlagen, Besichtigung, Notar"),
        Seite("Makleranfrage", ":material/mail:", "makleranfrage", "Anfrage-Baukasten, nie automatischer Versand"),
    ],
    "Einstellungen": [
        Seite("Einstellungen", ":material/settings:", "einstellungen", "Steuerprofil, Ziele, Datensicherung"),
        Seite("Hilfe", ":material/help:", "hilfe", "Bedienungsanleitung"),
    ],
}
BEREICHE: dict[str, Bereich] = {
    "Dashboard": Bereich(":material/dashboard:", "dashboard"),
    "Meine Immobilien": Bereich(":material/home_work:", "immobilien"),
    "Neue Analyse": Bereich(":material/add_chart:", "neu"),
    "Immobilienvergleich": Bereich(":material/compare_arrows:", "vergleich"),
    "Standortanalyse": Bereich(":material/location_on:", "standort"),
    "Finanzierung": Bereich(":material/account_balance:", "finanzierung"),
    "Berichte": Bereich(":material/description:", "berichte"),
    "Einstellungen": Bereich(":material/settings:", "verwaltung"),
}
# Seiten, die genau einen Bereich des Objekt-Workspace zeigen (gleiche Rechnung wie „Analyse“)
WORKSPACE_SEITEN: dict[str, str] = {"Lage": "Lage", "Finanzierung": "Finanzierungsplan"}


STARTSEITE = "Dashboard"  # Standardseite unter „/“; ihr Pfad bleibt als Lesezeichen gültig (Weiterleitung in app.py)
STARTSEITE_INTERN = "start"  # von Streamlit reservierter Pfad der Startseite (nie verlinkt)


# Objekt-Workspace (Seite „Analyse“): Bereich → Unterreiter. Nur der gewählte Bereich wird gerechnet und gezeigt.
WORKSPACE: dict[str, list[str]] = {
    "Übersicht": ["Übersicht", "Kennzahlen"],
    "Mieten": ["Mietvergleich", "Cashflow"],
    "Finanzierung": ["Finanzierung", "Entwicklung über Jahre"],
    "Steuern": ["Steuern"],
    "Lage": ["Lage"],
    "Technik & WEG": ["Sanierungsfahrplan", "Maßnahmenplan", "WEG & Sonderumlagen"],
    "Dokumente": ["Dokumente"],
    "Risiken": ["Stärken & Risiken", "Stresstests"],
    "Entscheidung": ["Marktwert", "Zielpreise & Verhandlung", "Bewertung & Fazit", "Export"],
}
WORKSPACE_ICONS: dict[str, str] = {
    "Übersicht": ":material/space_dashboard:",
    "Mieten": ":material/payments:",
    "Finanzierung": ":material/account_balance:",
    "Steuern": ":material/receipt_long:",
    "Lage": ":material/location_on:",
    "Technik & WEG": ":material/construction:",
    "Dokumente": ":material/folder_open:",
    "Risiken": ":material/warning:",
    "Entscheidung": ":material/gavel:",
}


# --- Statuszeichen ---------------------------------------------------------------------------
# Eine Stelle für alle Zustände (CLAUDE.md: Statusfarben nur für Zustände, immer mit Text oder Symbol).
# Keine Emojis: Im Fließtext ein farbiges Linien-Icon (Streamlit-Markdown), in Tabellen, Auswahllisten und Exporten
# ein schlichtes Textzeichen, weil dort kein Markdown dargestellt wird.


@dataclass(frozen=True)
class Status:
    farbe: str  # Streamlit-Markdown-Farbe (passt sich hell/dunkel an)
    icon: str  # Material-Symbol
    zeichen: str  # Textzeichen für Tabellen und Exporte


OK, KNAPP, WARNUNG, RISIKO, OFFEN, NEUTRAL, INFO = "ok", "knapp", "warnung", "risiko", "offen", "neutral", "info"
STATUS: dict[str, Status] = {
    OK: Status("green", ":material/check_circle:", "✓"),
    KNAPP: Status("yellow", ":material/error:", "~"),
    WARNUNG: Status("orange", ":material/warning:", "!"),
    RISIKO: Status("red", ":material/cancel:", "✗"),
    OFFEN: Status("gray", ":material/help:", "?"),
    NEUTRAL: Status("gray", ":material/remove:", "–"),
    INFO: Status("blue", ":material/info:", "i"),
}


def marke(status: str, text: str = "") -> str:
    """Farbiges Icon (plus Text) für st.markdown, Überschriften und Beschriftungen."""
    s = STATUS[status]
    return f":{s.farbe}[{s.icon}]" + (f" {text}" if text else "")


def zeichen(status: str, text: str = "") -> str:
    """Textzeichen (plus Text) für Tabellen, Auswahllisten und Exporte."""
    return STATUS[status].zeichen + (f" {text}" if text else "")


def unterreiter() -> list[str]:
    return [u for liste in WORKSPACE.values() for u in liste]


def seiten() -> list[Seite]:
    return [s for gruppe in NAVIGATION.values() for s in gruppe]


def seite(titel: str) -> Seite:
    for s in seiten():
        if s.titel == titel:
            return s
    raise KeyError(titel)


def bereich(titel: str) -> str:
    return next(g for g, liste in NAVIGATION.items() if any(s.titel == titel for s in liste))


def mehrseitig(bereich_titel: str) -> bool:
    """Bereiche mit mehreren Seiten bekommen eine Bereichsseite mit Umschalter."""
    return len(NAVIGATION[bereich_titel]) > 1


# --- Kontrast (WCAG 2.1) -------------------------------------------------------------------


def _kanal(c: float) -> float:
    c /= 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def leuchtdichte(hex_farbe: str) -> float:
    h = hex_farbe.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _kanal(r) + 0.7152 * _kanal(g) + 0.0722 * _kanal(b)


def kontrast(a: str, b: str) -> float:
    la, lb = sorted((leuchtdichte(a), leuchtdichte(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# --- CSS ------------------------------------------------------------------------------------

# Kartenfarbe je Modus (Kennzahlen, Aufklapper, Formulare): weiß auf hellgrauem Hintergrund bzw. eine Stufe heller
# als der dunkle Hintergrund. Streamlit kennt dafür keine Theme-Option; Kontrast zum Text prüft tests/test_design.py.
KARTE = {"light": "#FFFFFF", "dark": "#162036"}
KARTE_RAND = {"light": "#E3E8EF", "dark": "#2A3850"}
KARTE_SCHATTEN = {"light": "0 1px 2px rgba(15,23,42,.06)", "dark": "none"}
# Akzent für Kernkennzahlen (linke Kante): Primärfarbe des Themes je Modus (.streamlit/config.toml)
AKZENT = {"light": "#1E3A8A", "dark": "#93C5FD"}


# Ergebnis oben (Analyse, Investmentrechner) und Verlauf: eigene Fläche, große Zahl, ruhige Tabellen
KOPF_SELEKTOR = ".st-key-cashflow_kopf, .st-key-rechner_kopf, .st-key-ana_verlauf"


def css(modus: str | None = None) -> str:
    """CSS mit Kartenfarben für den aktiven Modus (``st.context.theme.type``; unbekannt = hell)."""
    m = modus if modus in KARTE else "light"
    karten = f"""
<style>
[data-testid="stMetric"], [data-testid="stExpander"] details, [data-testid="stForm"] {{
    background: {KARTE[m]}; border: 1px solid {KARTE_RAND[m]}; box-shadow: {KARTE_SCHATTEN[m]};
}}
[data-testid="stPlotlyChart"] {{border: 1px solid {KARTE_RAND[m]};}}
/* Ergebnis- und Verlaufsfläche: eine gemeinsame Karte, darin keine zweite Kartenebene */
{KOPF_SELEKTOR} {{background: {KARTE[m]}; box-shadow: {KARTE_SCHATTEN[m]};}}
/* Kernkennzahlen: Akzentkante links (zusätzlich zur Position oben in der Gruppe) */
[class*="st-key-kern_"] [data-testid="stMetric"] {{box-shadow: inset 4px 0 0 {AKZENT[m]}, {KARTE_SCHATTEN[m]};}}
</style>
"""
    return CSS + karten


# Statisch, themeneutral (rgba-Grautöne funktionieren hell und dunkel). Keine Inseratsdaten.
CSS = """
<style>
.block-container {max-width: 1800px; padding-top: 3.75rem; padding-bottom: 3rem;}  /* unter der Kopfleiste */
/* Kennzahlen: Zahl groß und kräftig, Beschriftung klein und gedämpft; Fläche statt Rahmen (ruhiger) */
[data-testid="stMetric"] {border-radius: .75rem; padding: .85rem 1.1rem;}
[data-testid="stExpander"] details, [data-testid="stForm"] {border-radius: .75rem;}
[data-testid="stMetricValue"] {
    font-variant-numeric: tabular-nums; font-weight: 600; font-size: clamp(1.3rem, 1.9vw, 2.2rem);
}
[data-testid="stMetricLabel"] {opacity: .78;}
/* Werte nie mit „…“ abschneiden (Roadmap #23): lieber umbrechen */
[data-testid="stMetricValue"], [data-testid="stMetricValue"] *,
[data-testid="stMetricLabel"], [data-testid="stMetricLabel"] * {
    overflow: visible !important; text-overflow: clip !important; white-space: normal !important;
}
[data-testid="stMetricLabel"] p {overflow-wrap: anywhere; hyphens: auto;}
.stButton button, .stDownloadButton button {min-height: 2.5rem;}
/* Knopftexte umbrechen statt „…“ (z. B. „Exposé importieren“ bei 1024 px) */
.stButton button *, .stDownloadButton button *, [data-testid="stPageLink"] * {
    white-space: normal !important; overflow: visible !important; text-overflow: clip !important;
}
[data-testid="stDataFrame"] {font-variant-numeric: tabular-nums;}
/* Auswahl-Etiketten (Mehrfachauswahl) dezent statt Akzentfarbe – die bleibt Hauptaktionen vorbehalten */
[data-testid="stMultiSelectTagsContainer"] [data-tag] {
    background-color: rgba(128,128,128,.16) !important; color: inherit !important;
}
[data-testid="stMultiSelectTagsContainer"] [data-tag] * {color: inherit !important;}
/* Tabellen in Markdown (z. B. Objektkarten) über die volle Breite, leere Kopfzeile ausblenden */
[data-testid="stMarkdownContainer"] table {width: 100%;}
[data-testid="stMarkdownContainer"] thead:not(:has(th:not(:empty))) {display: none;}
/* Beschriftungen von Haken (z. B. Aufgaben) umbrechen statt mit „…“ abschneiden */
[data-testid="stCheckbox"] label * {white-space: normal !important; overflow: visible !important; text-overflow: clip !important;}
/* Versionszeile unten in der Seitenleiste nicht abschneiden */
[data-testid="stSidebarUserContent"] {padding-bottom: 3rem;}
h1, h2, h3 {letter-spacing: -.015em;}
/* einheitliche Abstufung der Überschriften */
h2 {font-size: 1.55rem !important;}
h3 {font-size: 1.3rem !important;}
h4 {font-size: 1.05rem !important; font-weight: 600 !important; padding-bottom: .25rem !important;}
/* Diagramme als Karten mit Innenabstand */
[data-testid="stPlotlyChart"] {border-radius: .75rem; padding: .5rem .5rem .25rem;}
/* Zeitraum unter der Kennzahl (Delta) gut lesbar, nicht nur als Farbfleck */
[data-testid="stMetricDelta"] {font-size: .8rem;}
/* Tastaturbedienung: Fokus immer sichtbar */
a:focus-visible, button:focus-visible, [role="tab"]:focus-visible, [role="radio"]:focus-visible {
    outline: 2px solid currentColor; outline-offset: 2px;
}
/* Beträge: Ziffern gleicher Breite, damit Unterschiede beim Überfliegen auffallen; dezente Trennlinien */
[data-testid="stMarkdownContainer"] table {font-variant-numeric: tabular-nums; border-collapse: collapse;}
[data-testid="stMarkdownContainer"] th, [data-testid="stMarkdownContainer"] td {
    border-left: none !important; border-right: none !important; border-top: none !important;
    border-bottom: 1px solid rgba(128,128,128,.22) !important; padding: .4rem .6rem !important;
}
[data-testid="stMarkdownContainer"] tr:last-child td {border-bottom: none !important;}
[data-testid="stMarkdownContainer"] td em {opacity: .7; font-size: .85em;}
/* Ergebnis oben: Betrag groß, Kennzahl ohne eigene Karte (liegt schon in der Ergebnisfläche) */
.st-key-cashflow_kopf [data-testid="stMetric"], .st-key-rechner_kopf [data-testid="stMetric"] {
    background: transparent !important; border: none !important; box-shadow: none !important;
    padding: 0 0 .5rem !important;
}
.st-key-cashflow_kopf [data-testid="stMetricValue"], .st-key-rechner_kopf [data-testid="stMetricValue"] {
    font-size: clamp(2.1rem, 4vw, 3.1rem); font-weight: 700;
}
.st-key-cashflow_kopf [data-testid="stMetricLabel"], .st-key-rechner_kopf [data-testid="stMetricLabel"] {
    opacity: 1; font-weight: 600;
}
.st-key-cashflow_kopf [data-testid="stMetricLabel"] p, .st-key-rechner_kopf [data-testid="stMetricLabel"] p {
    font-size: 1.05rem;
}
.st-key-cashflow_kopf [data-testid="stMetricDelta"], .st-key-rechner_kopf [data-testid="stMetricDelta"] {
    font-size: .95rem;
}
/* Erklärsatz („Verlust: Du zahlst …“) vollständig zeigen, am Handy umbrechen statt abschneiden */
.st-key-cashflow_kopf [data-testid="stMetricDelta"] *, .st-key-rechner_kopf [data-testid="stMetricDelta"] * {
    white-space: normal !important; overflow: visible !important; text-overflow: clip !important;
}
/* Nebenwerte treten zurück: kleiner und gedämpft */
.st-key-cashflow_kopf_neben table, .st-key-rechner_kopf_neben table {font-size: .9rem;}
.st-key-cashflow_kopf_neben td:last-child, .st-key-rechner_kopf_neben td:last-child {font-weight: 600;}
@media (max-width: 640px) {
    .block-container {padding: 3.5rem 1rem 3rem;}
    /* lange deutsche Seitentitel („Investmentrechner“) nicht mitten im Wort umbrechen */
    h1 {font-size: 2rem !important; overflow-wrap: normal; word-break: normal;}
    /* Kennzahlen zwei nebeneinander statt vier untereinander (spart den ganzen ersten Bildschirm);
       Spalten mit Formular (Erfassung + Live-Ergebnis) bleiben untereinander */
    [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [data-testid="stMetric"]):not(:has([data-testid="stForm"])):not(:has(.st-key-cashflow_kopf_neben, .st-key-rechner_kopf_neben)) {
        flex-direction: row !important; flex-wrap: wrap !important; gap: .5rem !important;
    }
    [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [data-testid="stMetric"]):not(:has([data-testid="stForm"])):not(:has(.st-key-cashflow_kopf_neben, .st-key-rechner_kopf_neben)) > [data-testid="stColumn"] {
        flex: 1 1 calc(50% - .5rem) !important; min-width: calc(50% - .5rem) !important; width: auto !important;
    }
    [data-testid="stMetric"] {padding: .6rem .75rem;}
    /* Ergebnis oben am Handy untereinander: erst Betrag und Aufschlüsselung, dann Nebenwerte */
    .st-key-cashflow_kopf [data-testid="stHorizontalBlock"], .st-key-rechner_kopf [data-testid="stHorizontalBlock"] {
        flex-direction: column !important;
    }
    .st-key-cashflow_kopf [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
    .st-key-rechner_kopf [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
        width: 100% !important; min-width: 100% !important; flex: 1 1 100% !important;
    }
}
</style>
"""
