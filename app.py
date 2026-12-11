"""Eigentum kaufen – Streamlit-Oberfläche.

Start:  streamlit run app.py
Alle Zahlen stammen aus den deterministischen Funktionen in src/realestate (eine Rechenquelle
für Tabellen, Diagramme, Regler und Export).

Diese Datei richtet nur Seite, Navigation und Sitzung ein; die Seiten selbst stehen in seiten/*.py
(gemeinsame Bausteine in seiten/basis.py).
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from functools import partial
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
    "Objektakte": page_akte,
    "Prozess & Aufgaben": page_process,
    "Portfolio & Bestand": page_portfolio,
    "Objekt erfassen": page_capture,
    "Investmentrechner": page_rechner,
    "Analyse": page_analysis,
    "Vergleich": page_compare,
    "Lage": partial(page_analysis, fest="Lage"),
    "Rendite-Preisatlas": page_atlas,
    "Finanzierungsplan": partial(page_analysis, fest="Finanzierung"),
    "Bankgespräch": page_bank,
    "Entscheidung": page_decision,
    "Checklisten": page_checklists,
    "Makleranfrage": page_broker,
    "Einstellungen": page_settings,
    "Hilfe": page_help,
}

_ausgeblendet = fokus.ausgeblendet(db)


def _seite_zaehlen(titel: str) -> None:
    """Seitenaufrufe lokal zählen (nur beim Wechsel, nicht bei jedem Klick auf derselben Seite)."""
    ss["_aktuelle_seite"] = titel
    if ss.get("_fokus_letzte_seite") != titel:
        ss["_fokus_letzte_seite"] = titel
        fokus.aufruf_zaehlen(db, titel)


def _bereich_schluessel(bereich: str) -> str:
    return f"bereich_{design.BEREICHE[bereich].pfad}"


def _bereich_seite(bereich: str) -> Callable[[], None]:
    """Bereichsseite: Umschalter über die Seiten des Bereichs, darunter die gewählte Seite."""

    def laufen() -> None:
        schluessel = _bereich_schluessel(bereich)
        # Fokus-Modus: ausgeblendete Seiten fehlen im Umschalter – außer man kommt per Link gezielt dorthin
        titel = [
            s.titel for s in design.NAVIGATION[bereich] if s.titel not in _ausgeblendet or s.titel == ss.get(schluessel)
        ]
        if ss.get(schluessel) not in titel:
            ss[schluessel] = titel[0]
        symbole = {s.titel: s.icon for s in design.NAVIGATION[bereich]}
        wahl = st.segmented_control(
            bereich, titel, format_func=lambda t: f"{symbole[t]} {t}", key=schluessel, label_visibility="collapsed"
        )
        wahl = wahl or ss.get(f"_{schluessel}_zuletzt") or titel[0]  # Abwählen behält die Seite
        ss[f"_{schluessel}_zuletzt"] = wahl
        _seite_zaehlen(wahl)
        SEITEN_FUNKTIONEN[wahl]()

    return laufen


def _weiterleitung(bereich: str, titel: str) -> Callable[[], None]:
    """Alte Pfade (Lesezeichen, Links anderer Seiten) öffnen die Bereichsseite mit dieser Seite."""

    def laufen() -> None:
        ss[_bereich_schluessel(bereich)] = titel
        st.switch_page(BEREICH_OBJ[bereich])

    return laufen


# Seitenobjekte je Lauf neu (st.Page). Links in den Seitenmodulen lesen SEITEN_OBJ aus seiten.basis.
# Fokus-Modus: ausgeblendete Seiten fehlen nur in der Navigation, Links auf sie funktionieren weiter.
SEITEN_OBJ.clear()
BEREICH_OBJ: dict[str, st.Page] = {}
_gruppen: list[st.Page] = []
_versteckt: list[st.Page] = []
for _bereich, _liste in design.NAVIGATION.items():
    _info = design.BEREICHE[_bereich]
    if design.mehrseitig(_bereich):
        BEREICH_OBJ[_bereich] = st.Page(
            _bereich_seite(_bereich),
            title=_bereich,
            icon=_info.icon,
            url_path=_info.pfad,
            visibility="hidden" if all(s.titel in _ausgeblendet for s in _liste) else "visible",
        )
        for _s in _liste:
            SEITEN_OBJ[_s.titel] = st.Page(
                _weiterleitung(_bereich, _s.titel), title=_s.titel, url_path=_s.pfad, visibility="hidden"
            )
            _versteckt.append(SEITEN_OBJ[_s.titel])
    else:
        _s = _liste[0]
        _start = _s.titel == design.STARTSEITE

        def _einzeln(titel: str = _s.titel) -> None:
            _seite_zaehlen(titel)
            SEITEN_FUNKTIONEN[titel]()

        BEREICH_OBJ[_bereich] = SEITEN_OBJ[_s.titel] = st.Page(
            _einzeln,
            title=_bereich,
            icon=_info.icon,
            # Die Startseite reserviert ihren Pfad, wird aber nur unter „/“ ausgeliefert – daher ein interner Pfad
            url_path=design.STARTSEITE_INTERN if _start else _s.pfad,
            default=_start,
            visibility="hidden" if _s.titel in _ausgeblendet else "visible",
        )
    _gruppen.append(BEREICH_OBJ[_bereich])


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

# expanded=True: alle Bereiche sichtbar, kein „View more“
navigation = st.navigation([*_gruppen, *_versteckt, _start_alias], expanded=True)

leiste = st.sidebar.container()  # Platz direkt unter der Navigation, gefüllt nach der Seite
navigation.run()
seitenleiste(leiste, ss.get("_aktuelle_seite"))
