"""Designsystem (Roadmap #23): Navigation vollständig, Theme hell/dunkel mit ausreichendem Kontrast."""

import re
import tomllib
from pathlib import Path

import pytest

from realestate import design

ROOT = Path(__file__).resolve().parents[1]
THEME = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))["theme"]
APP = (ROOT / "app.py").read_text(encoding="utf-8")


def test_acht_bereiche_und_jede_seite_genau_einmal():
    assert list(design.NAVIGATION) == [
        "Dashboard",
        "Meine Immobilien",
        "Neue Analyse",
        "Immobilienvergleich",
        "Standortanalyse",
        "Finanzierung",
        "Berichte",
        "Einstellungen",
    ]
    assert list(design.BEREICHE) == list(design.NAVIGATION)
    titel = [s.titel for s in design.seiten()]
    # Bereichsseiten brauchen eigene Pfade; einseitige Bereiche nutzen den Pfad ihrer Seite
    pfade = [s.pfad for s in design.seiten()] + [b.pfad for n, b in design.BEREICHE.items() if design.mehrseitig(n)]
    assert len(titel) == len(set(titel)) == 17
    assert len(pfade) == len(set(pfade))
    assert design.STARTSEITE_INTERN not in pfade
    assert all(design.BEREICHE[n].icon.startswith(":material/") for n in design.BEREICHE)
    assert set(design.WORKSPACE_SEITEN) <= set(design.WORKSPACE)
    assert set(design.WORKSPACE_SEITEN.values()) <= set(titel)
    assert all(re.fullmatch(r"[a-z]+", p) for p in pfade)
    assert all(s.icon.startswith(":material/") for s in design.seiten())


def test_navigation_zeigt_alle_seiten():
    # Regression: ohne expanded=True versteckt Streamlit Seiten hinter „View more“
    assert "expanded=True" in APP[APP.index("st.navigation(") :]


def test_seitenleiste_auf_dem_handy_eingeklappt():
    # Regression: „expanded“ ließ die Seitenleiste bei 390 px den Inhalt verdecken
    assert 'initial_sidebar_state="auto"' in APP


def test_jede_seite_hat_eine_funktion_in_der_app():
    start = APP.index("SEITEN_FUNKTIONEN = {")
    block = APP[start : APP.index("}", start)]
    zugeordnet = re.findall(r'"([^"]+)": (?:partial\()?page_\w+', block)
    assert sorted(zugeordnet) == sorted(s.titel for s in design.seiten())


@pytest.mark.parametrize("modus", ["light", "dark"])
def test_kontrast_hell_und_dunkel(modus):
    t, sb = THEME[modus], THEME[modus]["sidebar"]
    paare = {
        "Text/Hintergrund": (t["textColor"], t["backgroundColor"]),
        "Text/Fläche": (t["textColor"], t["secondaryBackgroundColor"]),
        "Link/Hintergrund": (t["linkColor"], t["backgroundColor"]),
        "Weiß auf Akzent (Hauptknopf)": ("#FFFFFF", t["primaryColor"]),
        "Seitenleiste Text": (sb["textColor"], sb["backgroundColor"]),
        "Seitenleiste Akzent": (sb["primaryColor"], sb["backgroundColor"]),
        "Seitenleiste Link": (sb["linkColor"], sb["backgroundColor"]),
        "Text/Karte": (t["textColor"], design.KARTE[modus]),
        "Link/Karte": (t["linkColor"], design.KARTE[modus]),
    }
    zu_schwach = {
        k: round(design.kontrast(*v), 2) for k, v in paare.items() if design.kontrast(*v) < design.KONTRAST_MIN
    }
    assert not zu_schwach, zu_schwach


def test_kontrast_formel():
    assert design.kontrast("#000000", "#FFFFFF") == pytest.approx(21.0)
    assert design.kontrast("#777777", "#FFFFFF") == pytest.approx(4.48, abs=0.01)


def test_logo_vorhanden_und_im_paket():
    spec = (ROOT / "packaging" / "immobilien_tool.spec").read_text(encoding="utf-8")
    for name in ("logo.svg", "logo_hell.svg", "logo_icon.svg"):
        assert (ROOT / "assets" / name).exists()
        assert name in spec


@pytest.mark.parametrize(("datei", "modus"), [("logo_hell.svg", "light"), ("logo.svg", "dark")])
def test_logo_schrift_lesbar_auf_der_seitenleiste(datei, modus):
    """Regression: weiße Logo-Schrift war auf der hellen Seitenleiste kaum lesbar."""
    svg = (ROOT / "assets" / datei).read_text(encoding="utf-8")
    farbe = re.search(r'<text[^>]*fill="(#[0-9A-Fa-f]{6})"', svg).group(1)
    assert design.kontrast(farbe, THEME[modus]["sidebar"]["backgroundColor"]) >= design.KONTRAST_MIN


def test_keine_altair_diagramme_in_der_app():
    """Altair fehlt im Windows-Paket (excludes in der Spec); diese Streamlit-Diagramme brauchen es."""
    import re

    from ui_quellen import ui_quelltext

    app = ui_quelltext()
    treffer = re.findall(r"\bst\.(bar_chart|line_chart|area_chart|scatter_chart|altair_chart|vega_lite_chart)\(", app)
    assert not treffer, f"Altair-Diagramme in der Oberfläche, im Windows-Paket nicht lauffähig: {treffer}"


def test_oberflaeche_ohne_englische_standardtexte():
    """„Choose options“ (Mehrfachauswahl) und „Deploy“ (Werkzeugleiste) sind englische Streamlit-Vorgaben."""
    import ast
    import tomllib

    from ui_quellen import UI_DATEIEN

    ohne = []
    for datei in UI_DATEIEN:
        for n in ast.walk(ast.parse(datei.read_text(encoding="utf-8"))):
            ist_auswahl = isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "multiselect"
            if ist_auswahl and not any(k.arg == "placeholder" for k in n.keywords):
                ohne.append(f"{datei.name}:{n.lineno}")
    assert not ohne, f"Mehrfachauswahl ohne deutschen Platzhalter: {ohne}"
    cfg = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    assert cfg["client"]["toolbarMode"] == "viewer"


# --- Statuszeichen statt Emojis -------------------------------------------------------------

# Emoji-Bereiche; schlichte Textzeichen (✓ ✗ ↳ ↻ → …) sind erlaubt
_EMOJI = re.compile("[\U0001f300-\U0001faff☀-⛿⬀-⯿️ℹ⏩-⏺✅❌❓-❗➕-➗]")


def _ohne_pdf_ersatz(text: str) -> str:
    # die Ersetzungstabelle für alte PDF-Texte darf Emojis als Schlüssel enthalten
    return re.sub(r"_PDF_ERSATZ = \{.*?\n\}", "", text, flags=re.S)


def test_oberflaeche_ohne_emojis():
    """Emojis lassen die Oberfläche generiert wirken; Zustände laufen über design.STATUS."""
    root = Path(__file__).resolve().parents[1]
    dateien = [
        root / "app.py",
        *sorted((root / "seiten").glob("*.py")),
        *sorted((root / "src/realestate").glob("*.py")),
    ]
    funde = [
        f"{d.name}:{i}: {zeile.strip()[:80]}"
        for d in dateien
        for i, zeile in enumerate(_ohne_pdf_ersatz(d.read_text(encoding="utf-8")).splitlines(), 1)
        if _EMOJI.search(zeile)
    ]
    assert not funde, "Emojis gefunden – design.marke()/design.zeichen() nutzen:\n" + "\n".join(funde)


def test_statuszeichen_markdown_und_text():
    assert design.marke(design.OK, "belegt") == ":green[:material/check_circle:] belegt"
    assert design.zeichen(design.RISIKO, "fehlt") == "✗ fehlt"
    assert design.marke(design.OFFEN) == ":gray[:material/help:]"
    # jede Status-Zuordnung der Fachmodule zeigt auf einen bekannten Status
    from realestate import cockpit, datenqualitaet, risiken, scoring

    for zuordnung in (cockpit.PRIO_STATUS, datenqualitaet.ANZEIGE, risiken.ANZEIGE, scoring.AMPEL_STATUS):
        assert set(zuordnung.values()) <= set(design.STATUS)
