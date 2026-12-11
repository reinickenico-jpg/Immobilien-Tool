"""Eigentum kaufen – Streamlit-Oberfläche.

Start:  streamlit run app.py
Alle Zahlen stammen aus den deterministischen Funktionen in src/realestate (eine Rechenquelle
für Tabellen, Diagramme, Regler und Export).

Diese Datei richtet nur Seite, Navigation und Sitzung ein; die Seiten selbst stehen in seiten/*.py
(gemeinsame Bausteine in seiten/basis.py).
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from seiten.akte import page_akte  # noqa: E402
from seiten.analyse import page_analysis  # noqa: E402
from seiten.aufgaben import page_process  # noqa: E402
from seiten.basis import (  # noqa: E402
    LOGO,
    LOGO_HELL,
    LOGO_ICON,
    SEITEN_OBJ,
    ampel_laden,
    auto_sicherung,
    db,
    init_state,
    seitenleiste,
    ss,
)
from seiten.bestand import page_portfolio  # noqa: E402
from seiten.dashboard import page_dashboard  # noqa: E402
from seiten.entscheiden import page_decision  # noqa: E402
from seiten.erfassen import page_capture  # noqa: E402
from seiten.preisatlas import page_atlas  # noqa: E402
from seiten.rechner import page_rechner  # noqa: E402
from seiten.vergleich import page_compare  # noqa: E402
from seiten.verwaltung import page_bank, page_broker, page_checklists, page_help, page_settings  # noqa: E402

from realestate import design, fokus  # noqa: E402

st.set_page_config(
    page_title="Immobilien-Tool",
    page_icon=":material/home:",
    layout="wide",
    initial_sidebar_state="auto",  # Desktop offen, Handy eingeklappt (sonst verdeckt sie den Inhalt)
)

# Statische Gestaltung aus dem Designsystem; niemals Inseratsdaten in HTML interpolieren.
st.markdown(design.css(st.context.theme.type), unsafe_allow_html=True)

init_state()
ampel_laden()
auto_sicherung()

if ss.get("wiederhergestellt"):
    st.toast(ss.pop("wiederhergestellt"))

_logo = LOGO if st.context.theme.type == "dark" else LOGO_HELL  # Schrift passend zur Seitenleiste
if _logo.exists() and LOGO_ICON.exists():
    st.logo(str(_logo), icon_image=str(LOGO_ICON), size="large")

SEITEN_FUNKTIONEN = {
    "Dashboard": page_dashboard,
    "Objekt erfassen": page_capture,
    "Objektakte": page_akte,
    "Prozess & Aufgaben": page_process,
    "Makleranfrage": page_broker,
    "Rendite-Preisatlas": page_atlas,
    "Investmentrechner": page_rechner,
    "Analyse": page_analysis,
    "Entscheidung": page_decision,
    "Vergleich": page_compare,
    "Checklisten": page_checklists,
    "Portfolio & Bestand": page_portfolio,
    "Bankgespräch": page_bank,
    "Einstellungen": page_settings,
    "Hilfe": page_help,
}

# Seitenobjekte je Lauf neu (st.Page), Links in den Seitenmodulen lesen sie aus seiten.basis.SEITEN_OBJ
# Fokus-Modus: ausgeblendete Seiten fehlen nur in der Navigation, Links auf sie funktionieren weiter
_ausgeblendet = fokus.ausgeblendet(db)
SEITEN_OBJ.clear()
SEITEN_OBJ.update(
    {
        s.titel: st.Page(
            SEITEN_FUNKTIONEN[s.titel],
            title=s.titel,
            icon=s.icon,
            # Die Startseite reserviert ihren Pfad, wird aber nur unter „/“ ausgeliefert – daher ein interner Pfad
            url_path=design.STARTSEITE_INTERN if s.titel == design.STARTSEITE else s.pfad,
            default=s.titel == design.STARTSEITE,
            visibility="hidden" if s.titel in _ausgeblendet else "visible",
        )
        for s in design.seiten()
    }
)


def _zur_startseite() -> None:
    st.switch_page(SEITEN_OBJ[design.STARTSEITE])


# Die Startseite liegt unter „/“. Damit Lesezeichen wie „/dashboard“ nicht
# auf „Page not found“ führen, leitet eine unsichtbare Seite mit diesem Pfad auf die Startseite um.
_start_alias = st.Page(
    _zur_startseite,
    title=design.STARTSEITE,
    url_path=design.seite(design.STARTSEITE).pfad,
    visibility="hidden",
)

# expanded=True: alle Seiten sichtbar, kein „View more“ (keine versteckten Seiten)
_gruppen = {gruppe: [SEITEN_OBJ[s.titel] for s in liste] for gruppe, liste in design.NAVIGATION.items()}
_gruppen[next(iter(_gruppen))].append(_start_alias)
navigation = st.navigation(_gruppen, expanded=True)

# Seitenaufrufe lokal zählen (nur beim Wechsel der Seite, nicht bei jedem Klick auf derselben Seite)
if ss.get("_fokus_letzte_seite") != navigation.title:
    ss["_fokus_letzte_seite"] = navigation.title
    fokus.aufruf_zaehlen(db, navigation.title)

leiste = st.sidebar.container()  # Platz direkt unter der Navigation, gefüllt nach der Seite
navigation.run()
seitenleiste(leiste, navigation.title)
