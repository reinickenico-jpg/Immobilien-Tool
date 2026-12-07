"""Designsystem der Oberfläche (Roadmap #23) – ohne Streamlit, damit es testbar bleibt.

- **Navigation:** fünf Bereiche (Übersicht, Akquisition, Analyse, Portfolio, Verwaltung). Jede Seite steht genau
  einmal darin; ``app.py`` ordnet nur noch die Seitenfunktionen zu.
- **Farben:** Theme in ``.streamlit/config.toml`` (hell und dunkel), Diagrammpalette in ``charts.py``. Hier steht
  nur die Kontrastprüfung, die ``tests/test_design.py`` auf beide Themes anwendet.
- **CSS:** ein statischer Block, sparsam und themeneutral (nur halbtransparente Grautöne). Niemals Inseratsdaten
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


NAVIGATION: dict[str, list[Seite]] = {
    "Übersicht": [
        Seite("Dashboard", ":material/dashboard:", "dashboard", "Kennzahlen, Objektliste, Filter, Trends"),
    ],
    "Akquisition": [
        Seite("Objekt erfassen", ":material/add_home:", "erfassen", "Link, Exposé, Text oder KI einlesen"),
        Seite("Objektakte", ":material/folder_open:", "akte", "Kaufprozess, Kontakte, Notizen, Unterlagen, Preise"),
        Seite("Prozess & Aufgaben", ":material/task_alt:", "prozess", "Pipeline, Fristen, Preisüberwachung"),
        Seite("Makleranfrage", ":material/mail:", "makleranfrage", "Anfrage-Baukasten, nie automatischer Versand"),
        Seite("Rendite-Preisatlas", ":material/map:", "preisatlas", "Karte und Ranking aus eigenen Daten"),
    ],
    "Analyse": [
        Seite("Investmentrechner", ":material/function:", "rechner", "Schnellrechnung, Szenarien, Maximalpreis"),
        Seite("Analyse", ":material/calculate:", "analyse", "Cashflow, Finanzierung, Steuern, Stresstests"),
        Seite("Entscheidung", ":material/gavel:", "entscheidung", "Kauf-Freigabe, Memorandum, Komitee"),
        Seite("Vergleich", ":material/compare_arrows:", "vergleich", "gespeicherte Objekte nebeneinander"),
        Seite("Checklisten", ":material/checklist:", "checklisten", "Unterlagen, Besichtigung, Notar"),
    ],
    "Portfolio": [
        Seite("Portfolio & Bestand", ":material/account_balance_wallet:", "portfolio", "Bestand, Darlehen, Klumpen"),
        Seite("Bankgespräch", ":material/account_balance:", "bank", "Bank-Sicht, Haushalt, Vermögen"),
    ],
    "Verwaltung": [
        Seite("Einstellungen", ":material/settings:", "einstellungen", "Steuerprofil, Ziele, Datensicherung"),
        Seite("Hilfe", ":material/help:", "hilfe", "Bedienungsanleitung"),
    ],
}


# Objekt-Workspace (Seite „Analyse“): Bereich → Unterreiter. Nur der gewählte Bereich wird gerechnet und gezeigt.
WORKSPACE: dict[str, list[str]] = {
    "Übersicht": ["Übersicht"],
    "Mieten": ["Mietvergleich", "Cashflow"],
    "Finanzierung": ["Finanzierung", "Entwicklung über Jahre"],
    "Steuern": ["Steuern"],
    "Lage": ["Lage"],
    "Technik & WEG": ["Sanierungsfahrplan", "WEG & Sonderumlagen"],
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

# Statisch, themeneutral (rgba-Grautöne funktionieren hell und dunkel). Keine Inseratsdaten.
CSS = """
<style>
.block-container {max-width: 1800px; padding-top: 1.5rem; padding-bottom: 3rem;}
[data-testid="stMetric"] {
    border: 1px solid rgba(128,128,128,.24);
    border-radius: .5rem; padding: .8rem 1rem;
}
[data-testid="stMetricValue"] {font-variant-numeric: tabular-nums; font-size: clamp(1.2rem, 1.7vw, 2.1rem);}
/* Werte nie mit „…“ abschneiden (Roadmap #23): lieber umbrechen */
[data-testid="stMetricValue"], [data-testid="stMetricValue"] *,
[data-testid="stMetricLabel"], [data-testid="stMetricLabel"] * {
    overflow: visible !important; text-overflow: clip !important; white-space: normal !important;
}
[data-testid="stMetricLabel"] p {overflow-wrap: anywhere; hyphens: auto;}
[data-testid="stMetricLabel"] {font-weight: 500;}
.stButton button, .stDownloadButton button {min-height: 2.5rem;}
/* Knopftexte umbrechen statt „…“ (z. B. „Exposé importieren“ bei 1024 px) */
.stButton button *, .stDownloadButton button *, [data-testid="stPageLink"] * {
    white-space: normal !important; overflow: visible !important; text-overflow: clip !important;
}
[data-testid="stDataFrame"] {font-variant-numeric: tabular-nums;}
h1, h2, h3 {letter-spacing: -.015em;}
/* Tastaturbedienung: Fokus immer sichtbar */
a:focus-visible, button:focus-visible, [role="tab"]:focus-visible, [role="radio"]:focus-visible {
    outline: 2px solid currentColor; outline-offset: 2px;
}
@media (max-width: 640px) {
    .block-container {padding: 1.25rem 1rem 3rem;}
    /* lange deutsche Seitentitel („Investmentrechner“) nicht mitten im Wort umbrechen */
    h1 {font-size: 2rem !important; overflow-wrap: normal; word-break: normal;}
}
</style>
"""
