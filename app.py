"""Eigentum kaufen – Streamlit-Oberfläche.

Start:  streamlit run app.py
Alle Zahlen stammen aus den deterministischen Funktionen in src/realestate (eine Rechenquelle
für Tabellen, Diagramme, Regler und Export).
"""

from __future__ import annotations

import json
import math
import os
import shutil
import sys
import time
from datetime import date
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from realestate import (  # noqa: E402
    __version__,  # noqa: E402
    archiv,
    bank,
    beobachtung,
    betrieb,
    broker,
    charts,
    checklists,
    datenqualitaet,
    design,
    dokumente,
    eingabe,
    entscheidung,
    household,
    importabgleich,
    ki,
    komitee,
    marktdaten,
    marktwert,
    montecarlo,
    portfolio,
    prozess,
    risiken,
    sanierung,
    standort,
    steueroptimierung,
    trends,
    verhandlung,
    verkauf,
    weg,
)
from realestate import atlas as atlas_mod  # noqa: E402
from realestate.config import (  # noqa: E402
    BUNDESLAENDER,
    ROOT,
    default_assumptions,
    grest_table,
    load_defaults,
    model_version,
    ziele,
)
from realestate.extract import extract_from_text, fetch_url, links_aus_text, listing_id_from_url  # noqa: E402
from realestate.finance import TILGUNGSMODI  # noqa: E402
from realestate.formatting import eur, num, pct, qm  # noqa: E402
from realestate.models import (  # noqa: E402
    Assumptions,
    LeaseType,
    Property,
    RentType,
    SourceEvidence,
    Status,
    TaxProfile,
    Unit,
    UnitType,
)
from realestate.pfade import daten_ordner  # noqa: E402
from realestate.pipeline import run  # noqa: E402
from realestate.rentcompare import (  # noqa: E402
    Comparable,
    comparable_stats,
    modernization_increase,
    rent_increase_potential,
)
from realestate.report import bank_summary, csv_projection, json_export, markdown_report  # noqa: E402
from realestate.scoring import AMPEL_EMOJI, LAGE_KRITERIEN, ampel  # noqa: E402
from realestate.storage import Storage  # noqa: E402
from realestate.stress import (  # noqa: E402
    hausgeld_stress,
    interest_stress,
    price_interest_grid,
    rent_change_stress,
    special_levy_impact,
    vacancy_stress,
)
from realestate.tax import gesamtsteuer, grenzsteuersatz, zve_schaetzung  # noqa: E402

st.set_page_config(
    page_title="Immobilien | Investment Workspace",
    page_icon="🏠",
    layout="wide",
    initial_sidebar_state="auto",  # Desktop offen, Handy eingeklappt (sonst verdeckt sie den Inhalt)
)

# Statische Gestaltung aus dem Designsystem; niemals Inseratsdaten in HTML interpolieren.
st.markdown(design.CSS, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Zustand
# ---------------------------------------------------------------------------


@st.cache_resource
def get_storage(pfad: str) -> Storage:
    """Eine Verbindung je Datenbankdatei – ein geänderter Datenordner (IMMO_DATEN) wird so erkannt."""
    return Storage(pfad)


def aktueller_db_pfad() -> str:
    import realestate.storage as storage_mod

    return str(storage_mod.DEFAULT_DB or daten_ordner() / "immo.sqlite")


db = get_storage(aktueller_db_pfad())


def load_profile() -> TaxProfile:
    raw = db.kv_get("steuerprofil")
    return TaxProfile.model_validate(raw) if raw else default_assumptions().tax


def init_state() -> None:
    ss = st.session_state
    if "prop" not in ss:
        ss.prop = None
        ss.pid = None
        ass = default_assumptions()
        ass.tax = load_profile()
        ss.ass = ass
        ss.lage = {}
        ss.lage_text = {}
        ss.bewertung_manuell = {}


init_state()
ss = st.session_state


def auto_sicherung() -> None:
    """Einmal je Sitzung: Sicherung anlegen, wenn die letzte älter als die eingestellten Tage ist."""
    if ss.get("auto_sicherung_geprueft"):
        return
    ss.auto_sicherung_geprueft = True
    ordner = db.path.parent / "sicherungen"
    if db.list_properties() and betrieb.auto_sicherung_faellig(ordner):
        try:
            betrieb.sicherung_erstellen(db.conn, db.path.parent, ordner, anlass="automatisch")
        except OSError as exc:  # Speicherplatz, Rechte – App läuft trotzdem weiter
            st.warning(f"Automatische Sicherung nicht möglich: {exc}")


auto_sicherung()
if ss.get("wiederhergestellt"):
    st.toast(ss.pop("wiederhergestellt"))

EXAMPLES_PATH = ROOT / "data" / "examples.json"


def load_examples() -> list[Property]:
    if not EXAMPLES_PATH.exists():
        return []
    return [Property.model_validate(x) for x in json.loads(EXAMPLES_PATH.read_text(encoding="utf-8"))]


def set_current(prop: Property, pid: int | None = None) -> None:
    ss.prop = prop
    ss.pid = pid
    lage = db.kv_get(f"lage:{pid}") if pid else None
    ss.lage = (lage or {}).get("punkte", {})
    ss.lage_text = (lage or {}).get("text", {})
    ss.bewertung_manuell = (lage or {}).get("manuell", {})


def save_current() -> int:
    pid = db.save_property(ss.prop, ss.pid)
    ss.pid = pid
    db.kv_set(f"lage:{pid}", {"punkte": ss.lage, "text": ss.lage_text, "manuell": ss.bewertung_manuell})
    return pid


def autosave(label: str = "Autosave") -> int | None:
    """Speichert Objekt und eine Analyseversion automatisch – so ist jedes neue Angebot vergleichbar."""
    if not ss.prop or not db.kv_get("autosave", True):
        return None
    pid = save_current()
    try:
        a = run(ss.prop, ss.ass, ss.lage or None, ss.lage_text, ss.bewertung_manuell, mit_prognose=False)
        db.save_analysis(pid, ss.prop, ss.ass, a.to_dict(), label)
    except Exception as exc:  # noqa: BLE001 – Speichern darf die Erfassung nicht abbrechen
        st.warning(f"Analyse konnte nicht automatisch gespeichert werden: {exc}")
    return pid


def none_if_nan(v):
    if v is None:
        return None
    if isinstance(v, float) and math.isnan(v):
        return None
    if v is pd.NaT:
        return None
    return v


def badge(value, key: str, fmt) -> str:
    return f"{AMPEL_EMOJI[ampel(value, key)]} {fmt(value)}"


# ---------------------------------------------------------------------------
# Seitenleiste
# ---------------------------------------------------------------------------

SEITEN = [s.titel for s in design.seiten()]  # Reihenfolge und Gruppen: realestate/design.py
LOGO, LOGO_ICON = ROOT / "assets" / "logo.svg", ROOT / "assets" / "logo_icon.svg"
if LOGO.exists() and LOGO_ICON.exists():
    st.logo(str(LOGO), icon_image=str(LOGO_ICON), size="large")


def seitenleiste() -> None:
    """Arbeitsbereich unter der Navigation: aktuelles Objekt, fällige Aufgaben, Meldungen, Stand."""
    with st.sidebar:
        if ss.prop:
            with st.container(border=True):
                st.caption("AKTUELLES OBJEKT")
                st.markdown(f"**{ss.prop.name}**")
                if ss.prop.kaufpreis:
                    st.caption(f"{eur(ss.prop.kaufpreis, 0)} · {ss.prop.ort or 'Ort fehlt'}")
                st.caption(f"gespeichert (ID {ss.pid})" if ss.pid else "noch nicht gespeichert")
                if st.button("Objekt speichern", icon=":material/save:", width="stretch"):
                    save_current()
                    st.success("Gespeichert.")
        else:
            st.info("Noch kein Objekt geladen.")
            st.page_link(SEITEN_OBJ["Objekt erfassen"], label="Objekt erfassen", icon=":material/add_home:")
        offene = [t for t in db.tasks(offen=True) if t["faellig"] and t["faellig"] <= date.today().isoformat()]
        if offene:
            # Erinnerung, kein Fehler – deshalb nicht rot
            st.warning(f"{len(offene)} fällige Aufgabe(n)", icon=":material/alarm:")
            st.page_link(SEITEN_OBJ["Prozess & Aufgaben"], label="Zu den Aufgaben", icon=":material/task_alt:")
        meldungen = len(db.ereignisse(nur_ungelesen=True))
        if meldungen:
            st.info(f"{meldungen} neue Meldung(en) zur Preisüberwachung", icon=":material/notifications:")
            st.page_link(SEITEN_OBJ["Prozess & Aufgaben"], label="Zur Preisüberwachung", icon=":material/sell:")
        veraltet = marktdaten.parameter_veraltet()
        if veraltet:
            st.warning("Rechts-/Steuerparameter prüfen: " + ", ".join(veraltet))
        st.caption(f"App {__version__} · Modell {model_version()}")


# ---------------------------------------------------------------------------
# Objekt erfassen
# ---------------------------------------------------------------------------

UNIT_COLS = [
    "bezeichnung",
    "typ",
    "wohnflaeche",
    "nutzflaeche",
    "zimmer",
    "vermietet",
    "ist_miete",
    "mietart",
    "nebenkosten_vorauszahlung",
    "soll_miete",
    "mietbeginn",
    "letzte_erhoehung",
    "vertragsart",
    "hausgeld_gesamt",
    "hausgeld_nicht_umlagefaehig",
    "weg_zufuehrung",
    "leerstand_zusatzkosten",
    "mea",
    "notiz",
]
# Standardansicht der Einheitentabelle: die Spalten, die für die Rechnung zählen. Weitere über den Schalter.
UNIT_COLS_KOMPAKT = [
    "bezeichnung",
    "typ",
    "wohnflaeche",
    "zimmer",
    "vermietet",
    "ist_miete",
    "mietart",
    "nebenkosten_vorauszahlung",
    "soll_miete",
    "hausgeld_gesamt",
    "hausgeld_nicht_umlagefaehig",
    "notiz",
]
JA_NEIN = {"ja": True, "nein": False, "unbekannt": None}
JA_NEIN_REV = {True: "ja", False: "nein", None: "unbekannt"}


def knopf(label: str, text: str | None, hinweis: str, **kw) -> bool:  # noqa: ANN003
    """Knopf, der nicht an ein leeres Textfeld gekoppelt ist.

    Eingefügter Text zählt in Streamlit erst, wenn das Feld verlassen wird. Ein mit ``disabled`` gesperrter
    Knopf verschluckt deshalb den ersten Klick. Hier ist der Knopf immer aktiv und meldet ein leeres Feld.
    """
    if not st.button(label, **kw):
        return False
    if not (text or "").strip():
        st.info(hinweis)
        return False
    return True


def units_to_df(units: list[Unit]) -> pd.DataFrame:
    rows = []
    for u in units:
        d = u.model_dump()
        d["typ"] = u.typ.value
        d["mietart"] = u.mietart.value
        d["vertragsart"] = u.vertragsart.value
        d["vermietet"] = JA_NEIN_REV[u.vermietet]
        rows.append({c: d.get(c) for c in UNIT_COLS})
    df = pd.DataFrame(rows, columns=UNIT_COLS)
    for c in ("mietbeginn", "letzte_erhoehung"):
        df[c] = pd.to_datetime(df[c], errors="coerce").dt.date
    return df


def df_to_units(df: pd.DataFrame) -> list[Unit]:
    units = []
    for i, row in df.iterrows():
        d = {c: none_if_nan(row.get(c)) for c in UNIT_COLS}
        if not d.get("bezeichnung"):
            d["bezeichnung"] = f"Einheit {i + 1}"
        d["typ"] = UnitType(d["typ"]) if d.get("typ") else UnitType.WOHNUNG
        d["mietart"] = RentType(d["mietart"]) if d.get("mietart") else RentType.UNKLAR
        d["vertragsart"] = LeaseType(d["vertragsart"]) if d.get("vertragsart") else LeaseType.UNBEKANNT
        d["vermietet"] = JA_NEIN.get(d.get("vermietet") or "unbekannt")
        for c in ("mietbeginn", "letzte_erhoehung"):
            v = d.get(c)
            if isinstance(v, pd.Timestamp):
                d[c] = v.date()
        units.append(Unit(**d))
    return units


UNIT_COLUMN_CONFIG = {
    "bezeichnung": st.column_config.TextColumn("Einheit", required=True),
    "typ": st.column_config.SelectboxColumn("Typ", options=[t.value for t in UnitType], required=True),
    "wohnflaeche": st.column_config.NumberColumn("Wohnfl. m²", format="%.2f", min_value=0),
    "nutzflaeche": st.column_config.NumberColumn("Nutzfl. m²", format="%.2f", min_value=0),
    "zimmer": st.column_config.NumberColumn("Zi.", format="%.1f", min_value=0),
    "vermietet": st.column_config.SelectboxColumn("vermietet", options=list(JA_NEIN)),
    "ist_miete": st.column_config.NumberColumn("IST-Miete €/M", format="%.2f", min_value=0),
    "mietart": st.column_config.SelectboxColumn("Mietart", options=[r.value for r in RentType]),
    "nebenkosten_vorauszahlung": st.column_config.NumberColumn("NK-Vorausz. €", format="%.2f", min_value=0),
    "soll_miete": st.column_config.NumberColumn("SOLL-Miete €", format="%.2f", min_value=0),
    "mietbeginn": st.column_config.DateColumn("Mietbeginn", format="DD.MM.YYYY"),
    "letzte_erhoehung": st.column_config.DateColumn("Letzte Erhöhung", format="DD.MM.YYYY"),
    "vertragsart": st.column_config.SelectboxColumn("Vertrag", options=[v.value for v in LeaseType]),
    "hausgeld_gesamt": st.column_config.NumberColumn("Hausgeld ges. €", format="%.2f", min_value=0),
    "hausgeld_nicht_umlagefaehig": st.column_config.NumberColumn(
        "HG nicht umlagef. inkl. Rückl. €", format="%.2f", min_value=0
    ),
    "weg_zufuehrung": st.column_config.NumberColumn("WEG-Zuführung €", format="%.2f", min_value=0),
    "leerstand_zusatzkosten": st.column_config.NumberColumn("Leerstandskosten €", format="%.2f", min_value=0),
    "mea": st.column_config.NumberColumn("MEA", format="%.2f", min_value=0),
    "notiz": st.column_config.TextColumn("Notiz"),
}


def lokalisieren(p: Property, anzeigen: bool = False) -> None:
    """Adresse über OpenStreetMap auflösen; ergänzt nur leere Felder (Bundesland, PLZ, Koordinaten)."""
    try:
        g = marktdaten.adresse_aufloesen(p.adresse, p.plz, p.ort)
    except Exception as exc:  # noqa: BLE001 – Netzfehler nur melden
        st.warning(f"Adresse nicht auflösbar: {exc}")
        return
    if not g:
        if anzeigen:
            st.warning("Adresse nicht gefunden – Koordinaten ggf. manuell eintragen.")
        return
    p.lat, p.lon = g.lat, g.lon
    if not p.bundesland and g.bundesland:
        p.bundesland = g.bundesland
        p.evidence["bundesland"] = SourceEvidence(
            feld="bundesland",
            wert=g.bundesland,
            status=Status.RECHERCHIERT,
            quelle="OpenStreetMap Nominatim",
            abrufdatum=date.today(),
        )
    if not p.plz and g.plz:
        p.plz = g.plz
    if anzeigen:
        st.success(f"Gefunden: {g.anzeige or g.name}")


def dokument_ablegen(pid: int, name: str, daten: bytes, typ: str | None = None) -> dokumente.DokumentAuswertung:
    """Speichert die Datei lokal, wertet sie aus und hängt die Funde an das Objekt."""
    sicher = betrieb.sicherer_dateiname(name)
    zu_gross = betrieb.dokument_zu_gross(daten)
    if zu_gross:
        return dokumente.DokumentAuswertung(sicher, "Sonstiges", 0, hinweise=[zu_gross])
    ziel = daten_ordner() / "dokumente" / str(pid)
    ziel.mkdir(parents=True, exist_ok=True)
    (ziel / sicher).write_bytes(daten)
    try:
        aw = dokumente.auswerten(sicher, daten)
    except dokumente.DokumentFehler as exc:
        aw = dokumente.DokumentAuswertung(sicher, "Sonstiges", 0, hinweise=[str(exc)])
    db.add_document(pid, sicher, str(ziel / sicher), typ or aw.typ, None)
    alle = db.kv_get(f"dokfunde:{pid}", []) or []
    alle = [f for f in alle if f.get("datei") != sicher]
    alle += [dict(f.__dict__, datei=sicher, typ=aw.typ) for f in aw.funde]
    db.kv_set(f"dokfunde:{pid}", alle)
    kz = db.kv_get(f"dokkennzahlen:{pid}", {}) or {}
    kz.update({k: v for k, v in aw.kennzahlen.items()})
    db.kv_set(f"dokkennzahlen:{pid}", kz)
    return aw


DATEITYPEN = [*dokumente.DATEI_ENDUNGEN, *archiv.ARCHIV_ENDUNGEN]


def objekt_loeschen(pid: int) -> None:
    """Objekt endgültig löschen: Datenbank-Einträge und abgelegte Dokumente (nur im Datenordner)."""
    db.delete_property(pid)
    ordner = (daten_ordner() / "dokumente" / str(int(pid))).resolve()
    if ordner.is_dir() and ordner.is_relative_to(daten_ordner().resolve()):
        shutil.rmtree(ordner, ignore_errors=True)
    if ss.pid == pid:
        ss.prop, ss.pid = None, None


def loeschen_ui(objekte: dict[str, int], key: str) -> None:
    """Auswahl + Bestätigung, damit nichts versehentlich verschwindet."""
    wahl = st.multiselect("Objekte zum Löschen", list(objekte), key=f"{key}_wahl")
    sicher = st.checkbox("Ja, endgültig löschen – mit Analysen, Aufgaben und hochgeladenen Unterlagen", key=f"{key}_ok")
    if st.button("Ausgewählte Objekte löschen", key=f"{key}_knopf", disabled=not (wahl and sicher)):
        for name in wahl:
            objekt_loeschen(objekte[name])
        ss["_import_meldungen"] = [("success", f"{len(wahl)} Objekt(e) gelöscht.")]
        st.rerun()


def link_und_dateien_tab() -> None:
    """Ein Weg für Links und Dateien (Roadmap #23): einzeln oder gemischt, Unterlagen landen beim Objekt des Links."""
    st.caption(
        "Link(s) und/oder Dateien einfügen, dann **Einlesen** – auch beides zusammen. Unterlagen landen beim "
        "Objekt aus dem Link und werden auf Risiken geprüft. Lokal und kostenlos."
    )
    links_text = st.text_area(
        "Inserats-Links (einer pro Zeile)",
        height=90,
        placeholder="https://www.immobilienscout24.de/expose/…\nhttps://www.kleinanzeigen.de/s-anzeige/…",
    )
    files = st.file_uploader(
        "Dateien oder ganzer Objektordner als ZIP/RAR (PDF, Word, Excel, Bilder, E-Mail) – mehrere auf einmal",
        type=DATEITYPEN,
        accept_multiple_files=True,
        key="bulk_files",
    )
    if ss.prop:
        st.caption(f"Unterlagen ohne Link werden dem aktuellen Objekt zugeordnet: **{ss.prop.name}**")
    if st.button("Einlesen", type="primary"):
        links = links_aus_text(links_text)
        if not links and not files:
            st.info("Bitte einen Link einfügen oder Dateien auswählen.")
        elif len(links) == 1 and not files:
            url_import(links[0])
        else:
            ergebnis: list[dict] = []
            if len(links) == 1:
                ergebnis.append({"Quelle": links[0], "Typ": "Link", "Ergebnis": url_import(links[0], neu_laden=False)})
                dup = db.find_duplicate(listing_id_from_url(links[0]))
                if dup and ss.pid != dup:  # Inserat schon gespeichert: Unterlagen gehören zu diesem Objekt
                    set_current(db.load_property(dup), dup)
            elif links:
                ergebnis += links_einlesen(links)
            neue_links = dateien_einlesen(files, ergebnis) if files else []
            ss["_einlese_ergebnis"] = {"zeilen": ergebnis, "links": neue_links}
            nach_import(ss.pop("_import_meldungen_vorgemerkt", []))
    erg = ss.pop("_einlese_ergebnis", None)
    if erg:
        if erg["zeilen"]:
            st.dataframe(pd.DataFrame(erg["zeilen"]), hide_index=True, width="stretch")
        if erg["links"]:
            st.info(
                "In den Dokumenten gefundene Angebots-Links (oben einfügen zum Abrufen):\n" + "\n".join(erg["links"])
            )
        naechste_schritte(erg["zeilen"])
    import_abgleich_ui("url")
    belege_anzeigen()


def gleichnamig(name: str) -> int | None:
    """ID eines gespeicherten Objekts mit genau diesem Namen (z. B. derselbe Objektordner erneut eingelesen)."""
    return next((r["id"] for r in db.list_properties() if r["name"] == name), None)


def naechste_schritte(zeilen: list[dict]) -> None:
    """Nach dem Einlesen klar sagen, was noch zu tun ist (gescannte PDFs, Formular, Analyse)."""
    gescannt = [z["Quelle"].lstrip("↳ ") for z in zeilen if "gescanntes PDF" in str(z.get("Ergebnis", ""))]
    unterlagen = [z for z in zeilen if z.get("Typ") not in ("Link", "Archiv", "–", "Exposé")]
    schritte = []
    if not ss.prop:
        return
    schritte.append(
        f"Objekt **{ss.prop.name}** ist gespeichert (ID {ss.pid}) – unten unter *Noch offen* die Lücken füllen."
    )
    if gescannt:
        schritte.append(
            f"{len(gescannt)} gescannte PDF(s) ohne Text ({', '.join(gescannt)[:160]}): im Reiter **KI über claude.ai** "
            "→ *Unterlagen → Risiken* auslesen lassen."
        )
    if unterlagen:
        schritte.append("Funde aus den Unterlagen: *Analyse → Risiken → Stärken & Risiken*.")
    schritte.append("Nicht interessant? Unter *Laden & Neu* oder im Dashboard löschen.")
    st.success("**Nächste Schritte**\n\n" + "\n".join(f"{i}. {t}" for i, t in enumerate(schritte, 1)))
    st.page_link(SEITEN_OBJ["Analyse"], label="Zur Analyse", icon=":material/calculate:")


def links_einlesen(links: list[str]) -> list[dict]:
    """Mehrere Inserate nacheinander abrufen und speichern (ohne Abgleich je Feld: Lücken bleiben Lücken)."""
    zeilen = []
    for url in links:
        grund = betrieb.url_pruefen(url)
        if grund:
            zeilen.append({"Quelle": url, "Typ": "Link", "Ergebnis": f"nicht erlaubt – {grund}"})
            continue
        with st.spinner(f"Rufe {url[:60]} …"):
            ex = fetch_url(url)
        dup = db.find_duplicate(ex.property.listing_id)
        if ex.erfolgreich:
            pid = db.save_property(ex.property, dup)
            a = run(ex.property, ss.ass, mit_prognose=False)
            db.save_analysis(pid, ex.property, ss.ass, a.to_dict(), "Import Link")
            status = ("aktualisiert" if dup else "neu angelegt") + f", Kaufpreis {eur(ex.property.kaufpreis, 0)}"
        else:
            status = "nicht lesbar – " + (ex.hinweise[0] if ex.hinweise else "Exposé als Datei oder Text einfügen")
        zeilen.append({"Quelle": url, "Typ": "Link", "Ergebnis": status})
    return zeilen


def dateien_einlesen(files: list, zeilen: list[dict]) -> list[str]:  # noqa: ANN001
    """Dateien auswerten: Archive entpacken, Exposés zuerst (sie bestimmen das Objekt), dann die Unterlagen zuordnen.

    Ein Archiv (z. B. Objektordner als ZIP/RAR) mit Exposé wird ein Objekt, benannt nach dem Archiv."""
    eintraege: list[tuple[str, bytes, str]] = []  # (Dateiname, Inhalt, Herkunft/Archivname)
    for f in files:
        if archiv.ist_archiv(f.name):
            try:
                inhalt = archiv.entpacken(f.name, f.getvalue())
            except archiv.ArchivFehler as exc:
                zeilen.append({"Quelle": f.name, "Typ": "Archiv", "Ergebnis": str(exc)})
                continue
            zeilen.append({"Quelle": f.name, "Typ": "Archiv", "Ergebnis": f"{len(inhalt)} Datei(en) entpackt"})
            eintraege += [(n, d, f.name) for n, d in inhalt if not archiv.ist_archiv(n)]
        else:
            eintraege.append((f.name, f.getvalue(), ""))
    gelesen = []
    for name, daten, herkunft in eintraege:
        try:
            text = dokumente.text_aus_datei(name, daten)
        except dokumente.DokumentFehler as exc:
            zeilen.append({"Quelle": name, "Typ": "–", "Ergebnis": str(exc)})
            continue
        gelesen.append((name, daten, herkunft, text, dokumente.dokumenttyp(text, name)))
    # je Archiv (bzw. lose Dateien) eine Gruppe; darin Exposés zuerst, sonst landen Unterlagen beim alten Objekt
    gruppen = list(dict.fromkeys(g[2] for g in gelesen))
    gelesen.sort(key=lambda g: (gruppen.index(g[2]), g[4] != "Exposé"))
    start = (ss.prop, ss.pid)  # Objekt vor dem Einlesen: Ziel für Unterlagen ohne eigenes Exposé
    mit_expose = {g[2] for g in gelesen if g[4] == "Exposé"}
    neue_links: list[str] = []
    aktuelle_gruppe = None
    for name, daten, herkunft, text, typ in gelesen:
        quelle_text = f"↳ {name}" if herkunft else name
        if herkunft != aktuelle_gruppe:
            aktuelle_gruppe = herkunft
            if herkunft and herkunft not in mit_expose:
                # Archiv ohne Exposé: zum Objekt von vorher, sonst neues Objekt mit dem Archivnamen
                if start[0] is not None:
                    set_current(*start)
                else:
                    set_current(Property(name=Path(herkunft).stem[:80], abrufdatum=date.today()), None)
        if typ == "Exposé":
            ex = extract_from_text(text, quelle=f"{herkunft} / {name}" if herkunft else name)
            vorher = ss.prop
            if vorher and vorher.url and not ex.property.url:
                # Link + Exposé-Datei zum selben Inserat: Lücken aus der Datei ergänzen, nichts überschreiben
                neu = importabgleich.zusammenfuehren(vorher, ex.property)
                if neu.name == Property.model_fields["name"].default:
                    neu.name = Path(herkunft or name).stem[:80]  # Platzhalter des gesperrten Links ersetzen
                set_current(neu, ss.pid)
            else:
                ex.property.name = Path(herkunft or name).stem[:80]
                dup = db.find_duplicate(ex.property.listing_id) or gleichnamig(ex.property.name)
                if dup:
                    # derselbe Ordner noch einmal: nur Lücken ergänzen, eigene Korrekturen bleiben
                    set_current(importabgleich.zusammenfuehren(db.load_property(dup), ex.property), dup)
                    zeilen.append(
                        {"Quelle": name, "Typ": typ, "Ergebnis": f"schon gespeichert (ID {dup}) – nur Lücken ergänzt"}
                    )
                else:
                    set_current(ex.property, None)
            pid = autosave("Import Datei") or save_current()  # auch ohne Kaufpreis speichern: Unterlagen hängen dran
            if not ex.erfolgreich:
                zeilen.append(
                    {"Quelle": name, "Typ": typ, "Ergebnis": "Kaufpreis nicht gefunden – im Formular ergänzen"}
                )
        if not ss.prop:
            set_current(Property(name=Path(herkunft or name).stem[:80], abrufdatum=date.today()), None)
        pid = ss.pid or save_current()
        aw = dokument_ablegen(pid, name, daten, typ)
        neue_links += [u for u in aw.links if u not in neue_links]
        krit = sum(1 for x in aw.funde if x.schwere >= 3)
        ergebnis = (
            f"{len(aw.funde)} Funde, davon {krit} kritisch"
            if typ not in (dokumente.BILD, "Kalkulation")
            else "abgelegt"
        )
        zeilen.append(
            {
                "Quelle": quelle_text,
                "Typ": typ,
                "Ergebnis": ergebnis + ("; " + "; ".join(aw.hinweise) if aw.hinweise else ""),
            }
        )
    return neue_links


def ki_kostenlos_tab() -> None:
    st.markdown(
        "**Kostenlos über dein Claude-Abo – ohne API-Kosten.** So geht’s:\n"
        "1. Unten auswählen, was ausgelesen werden soll, und den Auftragstext kopieren (Symbol oben rechts im Kasten).\n"
        "2. Auf **claude.ai** einen neuen Chat öffnen, den Text einfügen und Exposé/Unterlagen (PDF, Fotos, Screenshots) anhängen.\n"
        "3. Claudes Antwort komplett kopieren und unten einfügen → **Übernehmen**."
    )
    art = st.radio(
        "Was soll ausgelesen werden?",
        ["Exposé → Objektdaten", "Unterlagen → Risiken (WEG, Wirtschaftsplan …)"],
        horizontal=True,
    )
    if art.startswith("Exposé"):
        st.code(ki.prompt_expose(), language=None)
    else:
        st.code(ki.prompt_dokumente(), language=None)
    antwort = st.text_area("Antwort von claude.ai hier einfügen", height=200, key="ki_antwort")
    if knopf("Übernehmen", antwort, "Bitte zuerst die Antwort von claude.ai einfügen.", type="primary"):
        try:
            if art.startswith("Exposé"):
                data = ki.antwort_einlesen(antwort, ki.KiExpose)
                prop, hinweise = ki.ki_zu_property(data, "claude.ai (Abo)")
                for h in hinweise:
                    st.warning(h)
                set_current(prop, None)
                autosave("Import claude.ai")
                st.success(f"{len(prop.units)} Einheit(en) übernommen – bitte unten prüfen.")
            else:
                if not ss.prop:
                    st.error("Bitte zuerst ein Objekt laden oder anlegen.")
                    return
                d = ki.antwort_einlesen(antwort, ki.KiDokumente)
                pid = ss.pid or save_current()
                alle = [f for f in (db.kv_get(f"dokfunde:{pid}", []) or []) if f.get("datei") != "claude.ai"]
                alle += [
                    {
                        "kategorie": f.kategorie,
                        "schwere": f.schwere,
                        "erklaerung": f.beschreibung,
                        "auszug": f.zitat or "",
                        "betrag": f.betrag_eur,
                        "datei": "claude.ai",
                        "typ": "KI",
                    }
                    for f in d.funde
                ]
                db.kv_set(f"dokfunde:{pid}", alle)
                if d.ruecklage_stand_eur is not None and ss.prop.weg_ruecklage_bestand is None:
                    st.info(
                        f"Rücklagenstand laut Unterlagen (gesamte WEG): {eur(d.ruecklage_stand_eur, 0)} – anteilig im Formular eintragen."
                    )
                st.success(f"{len(d.funde)} Funde übernommen. Fazit: {d.fazit}")
        except ki.KiFehler as exc:
            st.error(str(exc))
    with st.expander("Optional: automatisch mit eigenem API-Schlüssel (kostenpflichtig)"):
        st.caption("Nur falls du doch einen Anthropic-API-Zugang nutzen willst (Einstellungen → KI).")
        dateien = st.file_uploader(
            "PDF oder Bilder", type=["pdf", "png", "jpg", "jpeg", "webp"], accept_multiple_files=True, key="ki_files"
        )
        if st.button("Mit API auslesen", disabled=not dateien or not ki.verfuegbar(ss.get("api_key"))):
            try:
                with st.spinner("Claude liest das Exposé …"):
                    prop, hinweise = ki.extract_expose(
                        dateien=[(f.name, f.getvalue()) for f in dateien], api_key=ss.get("api_key")
                    )
                for h in hinweise:
                    st.warning(h)
                set_current(prop, None)
                autosave("Import KI-API")
            except ki.KiFehler as exc:
                st.error(str(exc))


def risiko_punkte(prop: Property, A) -> list:  # noqa: ANN001
    """Stärken & Risiken aus allen gespeicherten Quellen – gleiche Grundlage für Analyse und Entscheidung."""
    abg = None
    if prop.adresse or prop.ort or prop.lat is not None:
        roh = db.marktdaten_get(marktdaten.cache_key(prop.adresse, prop.plz, prop.ort, prop.lat, prop.lon))
        abg = json.loads(roh) if roh else None
    besicht = None
    if ss.pid and db.kv_get(f"besichtigung:{ss.pid}"):
        besicht = prozess.besichtigung_auswertung(
            prozess.Besichtigung.model_validate(db.kv_get(f"besichtigung:{ss.pid}"))
        )
    funde = db.kv_get(f"dokfunde:{ss.pid}", []) if ss.pid else []
    rech = (recherche_laden(prop) or {}).get("daten")
    weg_a = weg.auswerten(weg_laden(ss.pid), ss.ass.financing.liquiditaetsreserve) if ss.pid else None
    return risiken.bewerten(prop, A.fin, A.tax, abg, funde, besicht, rech, weg_a)


def staerken_risiken_tab(prop: Property, A) -> None:  # noqa: ANN001
    pts = risiko_punkte(prop, A)
    funde = db.kv_get(f"dokfunde:{ss.pid}", []) if ss.pid else []
    z = risiken.zusammenfassung(pts)
    c = st.columns(4)
    c[0].metric("✅ Stärken", z[risiken.GUT])
    c[1].metric("⚠️ Risiken", z[risiken.SCHLECHT])
    c[2].metric("➖ neutral", z[risiken.NEUTRAL])
    c[3].metric("❔ offen/unbekannt", z[risiken.UNBEKANNT])
    nur = st.multiselect(
        "Anzeigen",
        ["gut", "schlecht", "neutral", "unbekannt"],
        default=["gut", "schlecht", "unbekannt"],
        format_func=lambda b: f"{risiken.SYMBOL[b]} {b}",
    )
    for kat in risiken.KATEGORIEN:
        eintraege = [x for x in pts if x.kategorie == kat and x.bewertung in nur]
        if not eintraege:
            continue
        schlecht = sum(1 for x in eintraege if x.bewertung == risiken.SCHLECHT)
        with st.expander(
            f"{kat} – {len(eintraege)} Punkte" + (f", {schlecht} Risiko/Risiken" if schlecht else ""),
            expanded=schlecht > 0,
        ):
            for x in sorted(eintraege, key=lambda e: ["schlecht", "unbekannt", "neutral", "gut"].index(e.bewertung)):
                # Texte stammen teils aus Dokumenten (untrusted): kein HTML
                st.markdown(f"{risiken.SYMBOL[x.bewertung]} {x.text}")
                st.caption(f"Quelle: {x.quelle}")
    if not funde:
        st.caption(
            "Tipp: WEG-Protokolle, Wirtschaftsplan und Abrechnungen unter „Objekt erfassen → Link & Dateien“ hochladen – "
            "sie werden automatisch auf Sonderumlagen, Sanierungen, Rechtsstreit, Rückstände usw. geprüft."
        )
    st.caption("Faustwerte (Lebensdauer, Rücklage, Hausgeld) in config/defaults.json → risiko. Keine Begutachtung.")


def opt_bool_select(label: str, value, key: str):
    return JA_NEIN[st.selectbox(label, list(JA_NEIN), index=list(JA_NEIN).index(JA_NEIN_REV[value]), key=key)]


def nach_import(meldungen: list[tuple[str, str]]) -> None:
    """Neu laden, damit Seitenleiste und Maske das importierte Objekt zeigen; Meldungen bleiben erhalten."""
    ss["_import_meldungen"] = meldungen
    st.rerun()


# Beleg-Schlüssel aus extract.FIELD_PATTERNS → Anzeige; fehlt einer, wird er als unbekannt gemeldet
KERNFELDER = [
    ("kaufpreis", "Kaufpreis"),
    ("plz_ort", "PLZ/Ort"),
    ("baujahr", "Baujahr"),
    ("wohnflaeche", "Wohnfläche"),
    ("mieteinnahmen", "Mieteinnahmen"),
]


def url_import(url: str, neu_laden: bool = True) -> str:
    """Abruf mit sichtbarem Fortschritt (Roadmap #23); bei bekanntem Inserat Abgleich statt Überschreiben.

    ``neu_laden=False``: nicht sofort neu laden, weil danach noch Dateien zum selben Objekt eingelesen werden.
    Rückgabe: Ergebnis in einem Satz (für die Ergebnistabelle bei Link plus Dateien)."""
    dup = db.find_duplicate(listing_id_from_url(url))
    with st.status("Inserat wird abgerufen …", expanded=True) as status:
        st.write("1/3 · Adresse prüfen")
        grund = betrieb.url_pruefen(url)
        if grund:
            status.update(label=f"Abruf nicht erlaubt: {grund}", state="error")
            return f"nicht erlaubt – {grund}"
        st.write("2/3 · Seite abrufen und Felder mit Beleg auslesen")
        ex = fetch_url(url)
        for h in ex.hinweise:
            st.write(f"⚠️ {h}")
        ss["_import_belege"] = [e.model_dump(mode="json") for e in ex.evidence]
        if not ex.erfolgreich:
            status.update(
                label="Keine verwertbaren Daten – Exposé als Datei hochladen, Text einfügen oder KI über claude.ai nutzen",
                state="error",
            )
            if not dup:
                set_current(ex.property, None)  # URL bleibt erhalten, nichts erfunden
            return "Seite nicht lesbar (oft gesperrt) – Werte aus den Dateien übernommen, falls vorhanden"
        st.write(f"{len(ex.evidence)} Felder mit Beleg gefunden")
        st.write("3/3 · Abgleich mit gespeicherten Objekten")
        if dup:
            status.update(label=f"Inserat ist schon gespeichert (ID {dup}) – bitte Abgleich prüfen", state="complete")
            abgleich_vormerken(ex.property, dup, "url")
            return f"schon gespeichert (ID {dup}) – Abgleich unten prüfen"
        status.update(label=f"Fertig – {len(ex.evidence)} Felder übernommen", state="complete")
    set_current(ex.property, None)
    autosave("Import URL")
    meldungen = [("success", f"{len(ex.evidence)} Felder mit Beleg übernommen – bitte unten prüfen.")]
    if not neu_laden:
        ss["_import_meldungen_vorgemerkt"] = meldungen
        return f"{len(ex.evidence)} Felder mit Beleg übernommen"
    nach_import(meldungen)
    return ""


def abgleich_vormerken(neu: Property, pid: int, quelle: str) -> None:
    ss["_import_abgleich"] = {"pid": pid, "neu": neu.model_dump_json(), "quelle": quelle}


def import_abgleich_ui(quelle: str) -> None:
    """Erneuter Import eines gespeicherten Inserats: Ergänzungen zeigen, Widersprüche je Feld entscheiden."""
    offen = ss.get("_import_abgleich")
    if not offen or offen["quelle"] != quelle:
        return
    alt = db.load_property(offen["pid"])
    neu = Property.model_validate_json(offen["neu"])
    ab = importabgleich.vergleichen(alt, neu)
    with st.container(border=True):
        st.markdown(f"**Abgleich mit gespeichertem Objekt „{alt.name}“ (ID {offen['pid']})**")
        st.caption(
            "Eigene Korrekturen werden nicht still überschrieben. Neue Werte füllen nur Lücken; bei Widersprüchen "
            "entscheidest du je Feld (Standard: gespeicherter Wert)."
        )
        if ab.ergaenzt:
            st.markdown("Wird ergänzt (bisher unbekannt):")
            for u in ab.ergaenzt:
                st.markdown(f"- {u.bezeichnung}: **{u.neu}**")
        if ab.nur_gespeichert:
            st.caption("Im Import nicht gefunden, gespeicherter Wert bleibt: " + ", ".join(ab.nur_gespeichert))
        wahl: dict[str, str] = {}
        if ab.widersprueche:
            df = pd.DataFrame(
                [
                    {
                        "Feld": u.bezeichnung,
                        "gespeichert": u.alt,
                        "Import": u.neu,
                        "Beleg": u.beleg,
                        "Übernehmen": importabgleich.ALT,
                    }
                    for u in ab.widersprueche
                ]
            )
            bearbeitet = st.data_editor(
                df,
                hide_index=True,
                width="stretch",
                disabled=["Feld", "gespeichert", "Import", "Beleg"],
                column_config={
                    "Übernehmen": st.column_config.SelectboxColumn(
                        options=[importabgleich.ALT, importabgleich.NEU], required=True
                    )
                },
                key=f"abgleich_{quelle}_{offen['pid']}",
            )
            wahl = {u.feld: w for u, w in zip(ab.widersprueche, bearbeitet["Übernehmen"], strict=True)}
        else:
            st.success("Keine Widersprüche zum gespeicherten Objekt.")
        c1, c2 = st.columns(2)
        if c1.button("Abgleich übernehmen", type="primary", key=f"abgleich_ok_{quelle}"):
            set_current(importabgleich.zusammenfuehren(alt, neu, wahl), offen["pid"])
            autosave(f"Import {quelle.upper() if quelle == 'url' else 'Text'} (Abgleich)")
            ss.pop("_import_abgleich", None)
            n_neu = sum(1 for w in wahl.values() if w == importabgleich.NEU)
            nach_import(
                [
                    (
                        "success",
                        f"Abgleich übernommen: {len(ab.ergaenzt)} ergänzt, {n_neu} Widerspruch/Widersprüche mit Importwert.",
                    )
                ]
            )
        if c2.button("Verwerfen", key=f"abgleich_weg_{quelle}"):
            ss.pop("_import_abgleich", None)
            nach_import([("info", "Import verworfen – das gespeicherte Objekt ist unverändert.")])


def belege_anzeigen() -> None:
    """Quellenbelege des letzten Imports und welche Kernwerte unbekannt geblieben sind."""
    belege = ss.get("_import_belege")
    if belege is None:
        return
    with st.expander(f"Quellenbelege des letzten Imports ({len(belege)})", expanded=False):
        if belege:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Feld": b["feld"],
                            "Wert": b.get("wert") or "",
                            "Beleg": (b.get("auszug") or "")[:200],
                            "Quelle": b.get("quelle") or "",
                            "Abruf": b.get("abrufdatum") or "",
                        }
                        for b in belege
                    ]
                ),
                hide_index=True,
                width="stretch",
            )
        gefunden = {b["feld"] for b in belege}
        fehlt = [name for feld, name in KERNFELDER if feld not in gefunden]
        if fehlt:
            st.warning("Unbekannt geblieben (bitte unten ergänzen, nie als 0 gerechnet): " + ", ".join(fehlt))


def page_capture() -> None:
    st.title("Objekt erfassen")
    for art, text in ss.pop("_import_meldungen", []):
        getattr(st, art)(text)
    st.caption(
        "Ein Link oder ein Exposé genügt als Start. Ist die Seite gesperrt, das Exposé als Datei dazulegen oder den "
        "Text einfügen – es werden keine Zugangssperren umgangen und keine Daten erfunden. Alle Werte bleiben editierbar."
    )
    t_link, t_text, t_ki, t_mehr = st.tabs(
        ["🔗 Link & Dateien", "📋 Text einfügen", "🤖 KI über claude.ai (kostenlos)", "💾 Laden & Neu"]
    )
    with t_link:
        link_und_dateien_tab()
    with t_text:
        st.caption(
            "Für gesperrte Seiten: Inserats- oder Exposé-Text markieren, kopieren und hier einfügen. "
            "PDF-Dateien lieber unter „Link & Dateien“ hochladen."
        )
        txt = st.text_area(
            "Exposé-/Inseratstext",
            height=220,
            help="Text aus Inserat oder PDF kopieren. Wird nur lokal ausgewertet.",
        )
        quelle = st.text_input("Quelle (URL oder Bezeichnung)", value="Exposé (Text eingefügt)")
        if knopf("Text auswerten", txt, "Bitte zuerst den Exposé-Text einfügen.", type="primary"):
            ex = extract_from_text(txt, quelle=quelle)
            if quelle.startswith("http"):
                ex.property.url = quelle
                ex.property.listing_id = listing_id_from_url(quelle)
            meldungen = [("warning", h) for h in ex.hinweise]
            ss["_import_belege"] = [e.model_dump(mode="json") for e in ex.evidence]
            dup = db.find_duplicate(ex.property.listing_id)
            if dup and ex.erfolgreich:
                abgleich_vormerken(ex.property, dup, "text")
            else:
                meldungen.append(("success", f"{len(ex.evidence)} Felder erkannt – bitte unten prüfen und ergänzen."))
                set_current(ex.property, dup)
                if ex.erfolgreich:
                    autosave("Import Text")
                nach_import(meldungen)
        import_abgleich_ui("text")
    with t_ki:
        ki_kostenlos_tab()
    with t_mehr:
        laden_und_neu()

    if ss.prop:
        st.divider()
        property_form()


def laden_und_neu() -> None:
    """Seltener gebrauchte Wege: gespeichertes Objekt laden, leer anlegen, historische Beispiele."""
    st.markdown("**Gespeichertes Objekt laden**")
    rows = db.list_properties()
    if not rows:
        st.info("Noch keine Objekte gespeichert.")
    else:
        opts = {f"{r['name']} (ID {r['id']}, {r['status']})": r["id"] for r in rows}
        pick = st.selectbox("Objekt", list(opts))
        if st.button("Laden"):
            set_current(db.load_property(opts[pick]), opts[pick])
        with st.expander("Objekte löschen (nicht interessant)"):
            loeschen_ui(opts, "erfassen_loeschen")
    st.markdown("**Leeres Objekt anlegen** (alles von Hand eintragen)")
    n = st.number_input("Anzahl Wohnungen", 1, 50, 2)
    if st.button("Leeres Objekt anlegen"):
        set_current(
            Property(
                name="Neues Objekt",
                abrufdatum=date.today(),
                units=[Unit(bezeichnung=f"WE {i + 1}") for i in range(int(n))],
            ),
            None,
        )
    st.markdown("**Historische Beispiele**")
    exs = load_examples()
    st.caption(
        "Historische Vergleichsdaten – NICHT erneut verifiziert, nur als Startdaten. Gesamtmieten sind "
        "gleichmäßig auf Einheiten verteilt (Platzhalter)."
    )
    sel = st.selectbox("Beispiel", [e.name for e in exs])
    c1, c2 = st.columns(2)
    if c1.button("Beispiel laden"):
        set_current(next(e for e in exs if e.name == sel).model_copy(deep=True), None)
    if c2.button("Alle Beispiele in Datenbank übernehmen"):
        ass = ss.ass
        for e in exs:
            e.listing_id = f"beispiel:{e.name}"
            pid = db.save_property(e)
            a = run(e, ass, mit_prognose=False)
            db.save_analysis(pid, e, ass, a.to_dict(), label="Import historisch")
        st.success(f"{len(exs)} Beispiele gespeichert und analysiert.")


def property_form() -> None:
    p: Property = ss.prop
    st.subheader(f"Objektdaten: {p.name}")
    if p.evidence:
        with st.expander(f"🔎 Quellen & Belege ({len(p.evidence)} Felder)"):
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Feld": e.feld,
                            "Wert": e.wert,
                            "Status": e.status.value,
                            "Quelle": e.quelle,
                            "Abruf": e.abrufdatum,
                            "Auszug": e.auszug,
                        }
                        for e in p.evidence.values()
                    ]
                ),
                width="stretch",
                hide_index=True,
            )
    fehlend = eingabe.fehlende_angaben(p)
    plausi = eingabe.plausibilitaet(p)
    if fehlend or plausi:
        krit = [f for f in fehlend if f.kritisch]
        with st.container(border=True):
            st.markdown(
                f"**:material/checklist: Noch offen:** {len(krit)} wichtige, {len(fehlend) - len(krit)} weitere Angaben"
                + (f" · {len(plausi)} auffällige Werte" if plausi else "")
            )
            for f in fehlend:
                st.markdown(f"- {'**' + f.feld + '**' if f.kritisch else f.feld} – {f.warum}")
            for t in plausi:
                st.markdown(f"- :material/warning: {t}")
    else:
        st.success("Alle wichtigen Angaben sind erfasst.", icon=":material/check_circle:")

    # Wertebereiche der Eingabefelder: Ausreißer (z. B. aus Importen) würden die Maske sonst abstürzen lassen
    bj_wert, bj_hinweis = eingabe.im_bereich(p.baujahr, eingabe.BAUJAHR_MIN, eingabe.BAUJAHR_MAX, "Baujahr")
    prov_wert, prov_hinweis = eingabe.im_bereich(
        p.provision_quote * 100 if p.provision_quote is not None else None,
        0.0,
        eingabe.PROVISION_MAX_PROZENT,
        "Provision %",
    )
    for h in (bj_hinweis, prov_hinweis):
        if h:
            st.warning(h)
    alle_spalten = st.toggle(
        "Alle Spalten der Einheitentabelle zeigen (Verträge, WEG-Zuführung, MEA …)",
        value=False,
        key="unit_alle_spalten",
    )

    with st.form("objekt"):
        st.markdown("##### 1 · Grunddaten")
        c1, c2, c3, c4 = st.columns([2, 2, 1, 2])
        name = c1.text_input("Bezeichnung", p.name)
        adresse = c2.text_input("Adresse (Straße Nr.)", p.adresse or "")
        plz = c3.text_input("PLZ", p.plz or "")
        ort = c4.text_input("Ort / Stadtteil", p.ort or "")
        c1, c2, c3, c4 = st.columns(4)
        bl_opts = ["unbekannt"] + BUNDESLAENDER
        bl = c1.selectbox("Bundesland", bl_opts, index=bl_opts.index(p.bundesland) if p.bundesland in bl_opts else 0)
        kaufpreis = c2.number_input("Kaufpreis €", min_value=0.0, value=p.kaufpreis, step=1000.0, format="%.2f")
        baujahr = c3.number_input(
            "Baujahr", min_value=eingabe.BAUJAHR_MIN, max_value=eingabe.BAUJAHR_MAX, value=bj_wert, step=1
        )
        frei = c4.checkbox("provisionsfrei", p.provisionsfrei)
        prov = c4.number_input(
            "Provision % inkl. USt",
            min_value=0.0,
            max_value=eingabe.PROVISION_MAX_PROZENT,
            value=prov_wert,
            step=0.01,
            format="%.2f",
        )

        st.markdown(
            "##### 2 · Einheiten\n"
            "IST-Miete nur laut Vertrag; SOLL-Miete ist nie gesicherter Ertrag. Nicht umlagefähiges Hausgeld *inkl.* "
            "WEG-Zuführung eintragen. Zeilen über das ＋ unter der Tabelle hinzufügen."
        )
        df = st.data_editor(
            units_to_df(p.units),
            column_config=UNIT_COLUMN_CONFIG,
            column_order=None if alle_spalten else UNIT_COLS_KOMPAKT,
            num_rows="dynamic",
            width="stretch",
            hide_index=True,
            key=f"units_{id(p)}",
        )

        st.markdown("##### 3 · Weitere Angaben (aufklappen)")
        with st.expander("Erwerb: Provision-Details, Inventar, Renovierung"):
            c1, c2, c3 = st.columns(3)
            prov_min = c1.number_input(
                "Mindestprovision €", min_value=0.0, value=p.provision_mindestbetrag, format="%.2f"
            )
            prov_fix = c2.number_input("Provision fest €", min_value=0.0, value=p.provision_fest, format="%.2f")
            weitere = c3.number_input(
                "Weitere Erwerbskosten €", min_value=0.0, value=float(p.weitere_erwerbskosten), format="%.2f"
            )
            c1, c2, c3 = st.columns(3)
            inventar = c1.number_input(
                "davon Inventar € (ohne GrESt)", min_value=0.0, value=p.inventar_kaufpreis, format="%.2f"
            )
            reno = c2.number_input(
                "Renovierung sofort € (gesondert)", min_value=0.0, value=float(p.renovierung_sofort), format="%.2f"
            )
            reno_fin = c3.checkbox("Renovierung mitfinanzieren", p.renovierung_finanziert)
        with st.expander("Gebäude, Energie und WEG"):
            c1, c2, c3 = st.columns(3)
            heizung = c1.text_input("Heizung", p.heizung or "")
            ek_opts = ["unbekannt", "A+", "A", "B", "C", "D", "E", "F", "G", "H"]
            ek = c2.selectbox(
                "Energieklasse", ek_opts, index=ek_opts.index(p.energieklasse) if p.energieklasse in ek_opts else 0
            )
            kennwert = c3.number_input("Kennwert kWh/(m²a)", min_value=0.0, value=p.energiekennwert, format="%.1f")
            c1, c2, c3 = st.columns(3)
            stellpl = c1.number_input("Stellplätze", min_value=0, value=p.stellplaetze, step=1)
            einheiten = c2.number_input("Rechtliche Einheiten", min_value=0, value=p.rechtliche_einheiten, step=1)
            ruecklage = c3.number_input(
                "WEG-Rücklage Bestand (anteilig) €", min_value=0.0, value=p.weg_ruecklage_bestand, format="%.2f"
            )
            c1, c2, c3 = st.columns(3)
            with c1:
                erbbau = opt_bool_select("Erbbaurecht", p.erbbaurecht, "erbbau")
            with c2:
                denkmal = opt_bool_select("Denkmal", p.denkmal, "denkmal")
            sanierung = c3.text_input("Sanierungen", p.sanierung or "")
        with st.expander("Angaben laut Inserat (zum Abgleich), Link, Mängel und Notizen"):
            c1, c2, c3 = st.columns(3)
            url = c1.text_input("Inserats-URL", p.url or "")
            wfl_ang = c2.number_input(
                "Wohnfläche lt. Inserat m²", min_value=0.0, value=p.angegebene_wohnflaeche_gesamt, format="%.2f"
            )
            miete_ang = c3.number_input(
                "Miete lt. Inserat €/Monat", min_value=0.0, value=p.angegebene_miete_gesamt, format="%.2f"
            )
            c1, c2 = st.columns(2)
            maengel = c1.text_area("Bekannte Mängel (eine Zeile je Mangel)", "\n".join(p.maengel), height=90)
            beschr = c2.text_area("Notizen / Beschreibung", p.beschreibung or "", height=90)
        with st.expander("Koordinaten (werden sonst aus der Adresse ermittelt)"):
            c1, c2 = st.columns(2)
            lat = c1.number_input("Breitengrad (lat)", min_value=-90.0, max_value=90.0, value=p.lat, format="%.6f")
            lon = c2.number_input("Längengrad (lon)", min_value=-180.0, max_value=180.0, value=p.lon, format="%.6f")
        submitted = st.form_submit_button("✅ Übernehmen", type="primary")
    if submitted:
        try:
            new = p.model_copy(deep=True)
            new.name, new.url, new.adresse, new.plz, new.ort = (
                name,
                url or None,
                adresse or None,
                plz or None,
                ort or None,
            )
            new.listing_id = new.listing_id or (listing_id_from_url(url) if url else None)
            new.bundesland = None if bl == "unbekannt" else bl
            new.kaufpreis, new.baujahr = kaufpreis, int(baujahr) if baujahr else None
            new.provisionsfrei = frei
            new.provision_quote = prov / 100 if prov is not None else None
            new.provision_mindestbetrag, new.provision_fest = prov_min or None, prov_fix
            new.weitere_erwerbskosten, new.inventar_kaufpreis = weitere, inventar or None
            new.renovierung_sofort, new.renovierung_finanziert = reno, reno_fin
            new.rechtliche_einheiten = int(einheiten) if einheiten is not None else None
            new.heizung, new.energieklasse, new.energiekennwert = (
                heizung or None,
                None if ek == "unbekannt" else ek,
                kennwert,
            )
            new.stellplaetze, new.sanierung = stellpl, sanierung or None
            new.erbbaurecht, new.denkmal, new.weg_ruecklage_bestand = erbbau, denkmal, ruecklage
            new.angegebene_wohnflaeche_gesamt, new.angegebene_miete_gesamt = wfl_ang, miete_ang
            new.maengel = [m.strip() for m in maengel.splitlines() if m.strip()]
            new.beschreibung = beschr or None
            new.lat, new.lon = lat, lon
            new.units = df_to_units(df)
            ss.prop = Property.model_validate(new.model_dump())
            if (ss.prop.adresse or ss.prop.ort) and ss.prop.lat is None:
                lokalisieren(ss.prop)
            pid = autosave("Erfassung")
            st.success("Übernommen" + (f" und gespeichert (ID {pid})" if pid else "") + ". Weiter unter „🧮 Analyse“.")
        except Exception as exc:  # noqa: BLE001 – Eingabefehler verständlich melden, nicht abbrechen
            st.warning(eingabe.fehlertext(exc), icon=":material/edit_note:")
    c1, c2 = st.columns([1, 3])
    if c1.button("📍 Adresse auflösen (Koordinaten, Bundesland, PLZ)"):
        lokalisieren(p, anzeigen=True)
    c2.caption("Es wird nur die Objektadresse an OpenStreetMap Nominatim übertragen; Ergebnisse werden lokal gecacht.")


# ---------------------------------------------------------------------------
# Analyse
# ---------------------------------------------------------------------------


def assumption_controls(prop: Property, ass: Assumptions) -> tuple[Property, Assumptions, float]:
    """Interaktive Regler – erzeugen Arbeitskopien, die Originale bleiben unverändert."""
    p = prop.model_copy(deep=True)
    a = ass.model_copy(deep=True)
    with st.sidebar:
        st.markdown("### 🎛️ Annahmen (live)")
        if p.kaufpreis:
            p.kaufpreis = st.slider(
                "Kaufpreis €",
                min_value=float(round(prop.kaufpreis * 0.5, -3)),
                max_value=float(round(prop.kaufpreis * 1.2, -3) + 1000),
                value=float(prop.kaufpreis),
                step=500.0,
                format="%.0f",
            )
        miet_delta = (
            st.slider(
                "Mietänderung (Szenario) %", -30, 30, 0, 1, help="Skaliert alle IST-Mieten – nur Szenario, nicht IST."
            )
            / 100
        )
        if miet_delta:
            for u in p.units:
                if u.ist_miete is not None:
                    u.ist_miete *= 1 + miet_delta
                    if u.nebenkosten_vorauszahlung is not None:
                        u.nebenkosten_vorauszahlung *= 1 + miet_delta
        f = a.financing
        with st.expander("Finanzierung", expanded=True):
            f.sollzins = st.slider("Sollzins %", 0.0, 10.0, f.sollzins * 100, 0.05) / 100
            modi = list(TILGUNGSMODI)
            f.tilgungsmodus = st.radio(
                "Tilgung festlegen über",
                modi,
                index=modi.index(f.tilgungsmodus) if f.tilgungsmodus in modi else 0,
                format_func=lambda m: TILGUNGSMODI[m],
            )
            if f.tilgungsmodus == "prozent":
                f.anfangstilgung = st.slider("Anfangstilgung %", 0.0, 10.0, f.anfangstilgung * 100, 0.1) / 100
            elif f.tilgungsmodus == "rate":
                f.wunschrate = st.number_input(
                    "Wunschrate Hauptdarlehen €/Monat", 0.0, value=float(f.wunschrate or 0.0), step=25.0
                )
            else:
                f.volltilgung_jahre = st.slider("schuldenfrei nach Jahren", 5, 50, int(f.volltilgung_jahre))
                st.caption("Gilt bei gleichbleibendem Zins; nach der Zinsbindung greift der Anschlusszins.")
            f.zinsbindung_jahre = st.slider("Zinsbindung Jahre", 1, 30, f.zinsbindung_jahre)
            f.anschlusszins = st.slider("Anschlusszins (Stress) %", 0.0, 12.0, f.anschlusszins * 100, 0.25) / 100
            f.anschluss_rate_beibehalten = st.checkbox(
                "Rate nach Zinsbindung beibehalten", f.anschluss_rate_beibehalten
            )
            if not f.anschluss_rate_beibehalten:
                f.anschluss_tilgung = st.slider("Anschlusstilgung %", 0.0, 8.0, f.anschluss_tilgung * 100, 0.25) / 100
            f.eigenkapital = st.number_input("Erwerbseigenkapital €", 0.0, value=f.eigenkapital, step=1000.0)
            f.liquiditaetsreserve = st.number_input(
                "Liquiditätsreserve € (separat)", 0.0, value=f.liquiditaetsreserve, step=1000.0
            )
            f.sondertilgung_pa = st.number_input("Sondertilgung p.a. €", 0.0, value=f.sondertilgung_pa, step=500.0)
            st.caption("Zweites Darlehen (z. B. KfW/Renovierung)")
            f.darlehen2_betrag = st.number_input("Betrag €", 0.0, value=f.darlehen2_betrag, step=1000.0)
            if f.darlehen2_betrag:
                f.darlehen2_zins = st.slider("Zins D2 %", 0.0, 10.0, f.darlehen2_zins * 100, 0.05) / 100
                f.darlehen2_tilgung = st.slider("Tilgung D2 %", 0.0, 10.0, f.darlehen2_tilgung * 100, 0.1) / 100
        o = a.operating
        with st.expander("Kosten & Rücklagen"):
            if not p.provisionsfrei and p.provision_quote is None and p.provision_fest is None:
                use = st.checkbox(
                    "Provisions-Szenario verwenden (Provision unbekannt)", value=o.provision_quote_szenario is not None
                )
                o.provision_quote_szenario = (
                    st.slider("Szenario-Provision %", 0.0, 8.0, 3.57, 0.01) / 100 if use else None
                )
            o.mietausfall_quote = st.slider("Mietausfallreserve %", 0.0, 15.0, o.mietausfall_quote * 100, 0.5) / 100
            o.private_ruecklage_quote = (
                st.slider("Private Rücklage % KP p.a.", 0.0, 3.0, o.private_ruecklage_quote * 100, 0.1) / 100
            )
            o.verwaltung_je_we = st.slider("Mietverwaltung €/WE/Monat", 0.0, 80.0, o.verwaltung_je_we, 1.0)
            o.verwaltung_im_hausgeld_enthalten = st.checkbox(
                "Mietverwaltung schon im Hausgeld enthalten", o.verwaltung_im_hausgeld_enthalten
            )
            o.hausgeld_default_je_we = st.slider(
                "Default Hausgeld n.u. €/WE (falls unbekannt)", 0.0, 200.0, o.hausgeld_default_je_we, 5.0
            )
            o.notar_grundbuch_quote = st.slider("Notar/Grundbuch %", 0.5, 3.0, o.notar_grundbuch_quote * 100, 0.1) / 100
            o.sonstige_kosten_monat = st.number_input(
                "Sonstige nicht umlagef. Kosten €/Monat (Versicherung, Rechtsschutz …)",
                0.0,
                value=o.sonstige_kosten_monat,
                step=5.0,
            )
            o.unklare_miete_als_kalt = st.checkbox(
                "Unklare Mietart als kalt annehmen (mit Warnung)", o.unklare_miete_als_kalt
            )
        t = a.tax
        with st.expander("Steuer"):
            brutto = st.number_input(
                "Jahresbrutto € (persönlich, nur lokal)", 0.0, value=float(a.tax.jahresbrutto or 0.0), step=500.0
            )
            a.tax.jahresbrutto = brutto or None
            a.tax.kirchensteuerpflichtig = st.checkbox("Kirchensteuer", a.tax.kirchensteuerpflichtig)
            zve = zve_schaetzung(a.tax)
            if zve is not None:
                st.caption(f"zvE ca. {eur(zve, 0)} · Grenzsteuersatz ca. {pct(grenzsteuersatz(zve, a.tax), 1)}")
            t.methode = st.radio(
                "Methode", ["vereinfacht", "progressiv"], index=0 if t.methode == "vereinfacht" else 1, horizontal=True
            )
            t.grenzsteuersatz_vereinfacht = (
                st.slider("Grenzsteuersatz vereinfacht %", 0.0, 50.0, t.grenzsteuersatz_vereinfacht * 100, 0.5) / 100
            )
            t.gebaeudeanteil = st.slider("Gebäudeanteil %", 40.0, 95.0, t.gebaeudeanteil * 100, 1.0) / 100
        pr = a.projection
        with st.expander("Prognose"):
            pr.jahre = st.slider("Betrachtungsjahre", 5, 50, pr.jahre)
            pr.mietsteigerung_modus = st.radio(
                "Mietsteigerung",
                ["jaehrlich", "stufen"],
                horizontal=True,
                format_func=lambda x: "jährlich" if x == "jaehrlich" else "in Stufen",
                index=0 if pr.mietsteigerung_modus == "jaehrlich" else 1,
            )
            if pr.mietsteigerung_modus == "jaehrlich":
                pr.mietsteigerung_pa = (
                    st.slider("Mietsteigerung p.a. %", -2.0, 5.0, pr.mietsteigerung_pa * 100, 0.1) / 100
                )
            else:
                pr.stufen_intervall_jahre = st.slider("alle n Jahre", 1, 10, pr.stufen_intervall_jahre)
                pr.stufen_erhoehung = st.slider("Erhöhung je Stufe %", 0.0, 20.0, pr.stufen_erhoehung * 100, 0.5) / 100
            pr.kostensteigerung_pa = (
                st.slider("Kostensteigerung p.a. %", 0.0, 6.0, pr.kostensteigerung_pa * 100, 0.1) / 100
            )
            pr.wertsteigerung_pa = st.slider("Wertsteigerung p.a. %", -3.0, 6.0, pr.wertsteigerung_pa * 100, 0.1) / 100
        if st.button("Annahmen als Standard für diese Sitzung übernehmen"):
            ss.ass = a
    return p, a, miet_delta


def kpi(col, label: str, value: str, help_: str | None = None) -> None:
    col.metric(label, value, help=help_)


def objekt_kopf(prop: Property, A, bereich: str) -> None:  # noqa: ANN001
    """Kopfbereich des Objekt-Workspace (Roadmap #23): Objekt, Adresse, Preis, Datenqualität.

    Nur native Elemente – Inseratsdaten (Name, Adresse) nie als HTML."""
    q = datenqualitaet.bewerten(prop, A.fin)
    links, rechts = st.columns([3, 2], vertical_alignment="bottom")
    with links:
        st.caption(bereich.upper())
        st.title(prop.name)
        ort = " ".join(x for x in [prop.plz, prop.ort] if x)
        teile = [x for x in [prop.adresse, ort, prop.bundesland] if x]
        st.caption(" · ".join(teile) if teile else "Adresse fehlt – unter „Objekt erfassen“ ergänzen")
    with rechts:
        einheiten = len(prop.units)
        st.markdown(
            f":material/sell: **{eur(prop.kaufpreis, 0) if prop.kaufpreis else 'Preis fehlt'}**"
            f" · {einheiten} Einheit{'en' if einheiten != 1 else ''} · {qm(prop.wohnflaeche)}"
        )
        if q.entscheidungsreif:
            st.badge(
                f"Datenqualität {pct(q.quote, 0)} · entscheidungsreif", icon=":material/check_circle:", color="green"
            )
        else:
            st.badge(
                f"Datenqualität {pct(q.quote, 0)} · {len(q.kritische_luecken)} kritische Lücke(n)",
                icon=":material/warning:",
                color="orange",
            )
        st.caption(f"gespeichert (ID {ss.pid})" if ss.pid else "noch nicht gespeichert")


def page_analysis() -> None:
    if not ss.prop:
        st.info("Bitte zuerst ein Objekt erfassen oder laden.")
        return
    prop, ass, miet_delta = assumption_controls(ss.prop, ss.ass)
    A = run(prop, ass, ss.lage or None, ss.lage_text, ss.bewertung_manuell, **objekt_kontext(ss.pid))
    f, t, b = A.fin, A.tax, A.fin.betrieb
    objekt_kopf(prop, A, "Analyse")
    if miet_delta or (ss.prop.kaufpreis and prop.kaufpreis != ss.prop.kaufpreis):
        st.info("Szenario aktiv (Regler): Kaufpreis/Miete weichen von den erfassten Daten ab.")
    st.markdown(f"#### {A.bewertung.fazit}")

    c = st.columns(4) + st.columns(4) + st.columns(4)  # 3 × 4 statt 2 × 6: nichts abgeschnitten (Roadmap #23)
    kpi(c[0], "Kaufpreis", eur(f.kosten.kaufpreis, 0))
    c[1].metric(
        "IST-Bruttorendite", badge(f.bruttorendite, "bruttorendite", pct), help="IST-Kaltmiete × 12 / Kaufpreis"
    )
    kpi(c[2], "IST-Kaltmiete / Monat", eur(f.miete.R), f"Status: {f.miete.status}")
    c[3].metric("CF vor Steuern / M", eur(f.cf_vor_steuern_monat, 0), help=eur(f.cf_vor_steuern_monat))
    c[4].metric(
        "CF nach Steuern / M",
        badge(t.cf_nach_steuern_monat, "cf_nach_steuern_monat", lambda v: eur(v, 0)),
        help=f"{eur(t.cf_nach_steuern_monat)} – vereinfachte Steuerrechnung",
    )
    c[5].metric("DSCR vor Rücklagen", badge(f.dscr_vor, "dscr_vor", num), help="modelliert, keine Bankzusage")
    kpi(c[6], "Erwerbskosten K", eur(f.kosten.gesamt, 0))
    kpi(c[7], "Darlehen L", eur(f.darlehen, 0), f"Finanzierungsquote {pct(f.finanzierungsquote)}")
    kpi(c[8], "Rate / Monat", eur(f.rate))
    kpi(c[9], "Faktor", num(f.kaufpreisfaktor, 1))
    kpi(
        c[10],
        "Break-even-Preis",
        eur(A.strategie["break_even_preis"], 0) if A.strategie["break_even_preis"] else "kein positiver",
    )
    kpi(c[11], "Wohnfläche", qm(prop.wohnflaeche))

    slot = workspace_slots()
    if (box := slot.get("Übersicht")) is not None:
        with box:
            datenqualitaet_box(prop, A)
            c1, c2 = st.columns(2)
            with c1:
                st.markdown("**Risiken & Hinweise**")
                for r in A.risiken or ["Keine automatisch erkannten Risiken – manuelle Prüfung bleibt nötig."]:
                    st.markdown(f"- ⚠️ {r}")
                if A.befunde:
                    st.markdown("**Plausibilitätsprüfung**")
                    for x in A.befunde:
                        icon = {"fehler": "❌", "warnung": "⚠️", "info": "ℹ️"}[x["schwere"]]
                        st.markdown(f"- {icon} **{x['feld']}**: {x['text']}")
            with c2:
                st.markdown("**Einheiten**")
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Einheit": u.bezeichnung,
                                "Typ": u.typ.value,
                                "m²": u.wohnflaeche,
                                "vermietet": JA_NEIN_REV[u.vermietet],
                                "IST": u.ist_miete,
                                "Art": u.mietart.value,
                                "€/m²": (u.ist_kaltmiete / u.wohnflaeche)
                                if u.ist_kaltmiete and u.wohnflaeche
                                else None,
                                "SOLL": u.soll_miete,
                            }
                            for u in prop.units
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
                with st.expander("Annahmen & Warnungen"):
                    for w in sorted(set(f.warnungen + t.warnungen + A.projection.get("warnungen", []))):
                        st.markdown(f"- {w}")
    if (box := slot.get("Stärken & Risiken")) is not None:
        with box:
            staerken_risiken_tab(prop, A)
    if (box := slot.get("Cashflow")) is not None:
        with box:
            if f.miete.R is not None and f.rate is not None and b.F is not None:
                st.plotly_chart(
                    charts.cashflow_waterfall(
                        f.miete.R, f.miete.R - f.effektive_miete, b.H - b.W, b.W, b.M, b.U, b.S, b.F, f.rate
                    ),
                    width="stretch",
                )
            rows = [
                ("IST-Kaltmiete R", f.miete.R),
                ("Mietausfallreserve", -(f.miete.R - f.effektive_miete) if f.effektive_miete is not None else None),
                ("Effektive Miete", f.effektive_miete),
                ("Nicht umlagef. Hausgeld ohne Rücklage (H−W)", -(b.H - b.W)),
                ("WEG-Zuführung W" + ("" if b.W_bekannt else " (teilw. illustrativ)"), -b.W),
                ("Mietverwaltung M", -b.M),
                ("Leerstandskosten U", -b.U),
                ("Sonstige Kosten", -b.S),
                ("Private Rücklage F", -b.F if b.F is not None else None),
                ("Rate A", -f.rate if f.rate is not None else None),
                ("CF vor Steuern", f.cf_vor_steuern_monat),
                ("Steuerwirkung (Ø Monat)", t.steuerwirkung_jahr / 12 if t.steuerwirkung_jahr is not None else None),
                ("CF nach Steuern", t.cf_nach_steuern_monat),
                ("NOI", f.noi_monat),
                ("Operativer Überschuss nach Rücklagen", f.operativer_ueberschuss_nach_ruecklagen),
            ]
            st.dataframe(
                pd.DataFrame(
                    [{"Position": k, "Monat": eur(v), "Jahr": eur(v * 12 if v is not None else None)} for k, v in rows]
                ),
                width="stretch",
                hide_index=True,
            )
            st.caption(
                f"Hausgeld gesamt: {eur(b.hausgeld_gesamt)} / Monat · Status Hausgeldaufteilung: {b.hausgeld_status}. "
                "W ist in H enthalten und wird nicht doppelt abgezogen."
            )
    if (box := slot.get("Finanzierung")) is not None:
        with box:
            k = f.kosten
            c1, c2 = st.columns(2)
            with c1:
                st.markdown("**Erwerbskosten**")
                st.dataframe(
                    pd.DataFrame(
                        [
                            {"Position": "Kaufpreis", "Betrag": eur(k.kaufpreis)},
                            {"Position": f"Grunderwerbsteuer ({pct(k.grest_quote)})", "Betrag": eur(k.grest)},
                            {"Position": "Notar/Grundbuch (Schätzung)", "Betrag": eur(k.notar_grundbuch)},
                            {"Position": f"Provision ({k.provision_status})", "Betrag": eur(k.provision)},
                            {"Position": "Weitere Erwerbskosten", "Betrag": eur(k.weitere)},
                            {"Position": "Gesamte Erwerbskosten K", "Betrag": eur(k.gesamt)},
                            {"Position": "Renovierung (gesonderter Bedarf)", "Betrag": eur(f.renovierung)},
                            {"Position": "Darlehen L (Hauptdarlehen)", "Betrag": eur(f.darlehen)},
                            {"Position": "Finanzierungsquote L/P", "Betrag": pct(f.finanzierungsquote)},
                            {"Position": "Erwerbseigenkapital", "Betrag": eur(f.eigenkapital)},
                        ]
                    ),
                    hide_index=True,
                    width="stretch",
                )
                st.caption(
                    "Finanzierung von Kaufpreis plus tatsächlichen Nebenkosten – keine 110-%-Obergrenze, keine pauschalen 10 %."
                )
            with c2:
                st.markdown("**Darlehen**")
                st.dataframe(
                    pd.DataFrame(
                        [
                            {"Kennzahl": "Monatsrate gesamt", "Wert": eur(f.rate)},
                            {"Kennzahl": "Zinsen Jahr 1 (tatsächlich)", "Wert": eur(f.zinsen_jahr1)},
                            {"Kennzahl": "Tilgung Jahr 1", "Wert": eur(f.tilgung_jahr1)},
                            {
                                "Kennzahl": f"Restschuld nach {ass.financing.zinsbindung_jahre} J.",
                                "Wert": eur(f.restschuld_zinsbindung),
                            },
                            {
                                "Kennzahl": "Volltilgung nach",
                                "Wert": f"{f.volltilgung_monat / 12:.1f} Jahren".replace(".", ",")
                                if f.volltilgung_monat
                                else "> 60 Jahre / nie",
                            },
                            {
                                "Kennzahl": "Max. Anschlusszins für CF vor St. = 0",
                                "Wert": pct(A.projection.get("kennzahlen", {}).get("max_anschlusszins_cf0")),
                            },
                            {"Kennzahl": "Debt Yield", "Wert": pct(f.debt_yield)},
                        ]
                    ),
                    hide_index=True,
                    width="stretch",
                )
            rows = A.projection.get("zeilen", [])
            if rows:
                st.plotly_chart(charts.amortization_chart(rows), width="stretch")
                with st.expander("Tilgungsplan (jährlich)"):
                    st.dataframe(
                        pd.DataFrame(
                            [
                                {
                                    "Jahr": r["kalenderjahr"],
                                    "Zinssatz": pct(r["zinssatz"]),
                                    "Zinsen": eur(r["zinsen"]),
                                    "Tilgung": eur(r["tilgung"]),
                                    "Restschuld": eur(r["restschuld"]),
                                }
                                for r in rows
                            ]
                        ),
                        hide_index=True,
                        width="stretch",
                    )
            bank_sicht_abschnitt(prop, A)
    if (box := slot.get("Steuern")) is not None:
        with box:
            c1, c2 = st.columns(2)
            with c1:
                st.dataframe(
                    pd.DataFrame(
                        [
                            {"Position": "Mieteinnahmen (ohne pauschalen Mietausfall)", "Jahr 1": eur(t.mieteinnahmen)},
                            {"Position": "− Zinsen (tatsächlich)", "Jahr 1": eur(t.zinsen)},
                            {
                                "Position": f"− AfA {pct(t.afa_satz, 1)} auf {eur(t.afa_basis, 0)}",
                                "Jahr 1": eur(t.afa_jahr),
                            },
                            {"Position": "− laufende Eigentümerkosten (H−W)", "Jahr 1": eur(t.laufende_kosten)},
                            {"Position": "− Verwaltung", "Jahr 1": eur(t.verwaltung)},
                            {"Position": "− Leerstandskosten", "Jahr 1": eur(t.leerstandskosten)},
                            {"Position": "− sonstige Kosten", "Jahr 1": eur(t.sonstige)},
                            {"Position": "− Erhaltungsaufwand sofort", "Jahr 1": eur(t.erhaltungsaufwand_sofort)},
                            {"Position": "= Steuerergebnis V+V", "Jahr 1": eur(t.steuerergebnis)},
                            {"Position": f"Steuerwirkung ({t.methode})", "Jahr 1": eur(t.steuerwirkung_jahr)},
                            {"Position": "CF nach Steuern / Monat", "Jahr 1": eur(t.cf_nach_steuern_monat)},
                        ]
                    ),
                    hide_index=True,
                    width="stretch",
                )
                st.caption(
                    t.afa_hinweis
                    + ". Tilgung, WEG-Zuführung, private Rücklage und Mietausfallreserve sind nicht sofort abziehbar."
                )
            with c2:
                st.markdown("**Steuersatz-Szenarien**")
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Steuersatz": pct(s["steuersatz"], 1),
                                "Steuerwirkung p.a.": eur(s["steuerwirkung_jahr"]),
                                "CF nach Steuern/Monat": eur(s["cf_nach_monat"]),
                            }
                            for s in t.szenarien
                        ]
                    ),
                    hide_index=True,
                    width="stretch",
                )
                if t.progressiv:
                    pr = t.progressiv
                    st.markdown("**Progressive Vergleichsrechnung** (mit/ohne Vermietung)")
                    st.dataframe(
                        pd.DataFrame(
                            [
                                {
                                    "": "zvE",
                                    "ohne Vermietung": eur(pr["zve_ohne"], 0),
                                    "mit Vermietung": eur(pr["zve_mit"], 0),
                                },
                                {
                                    "": "ESt + Soli + KiSt",
                                    "ohne Vermietung": eur(pr["steuer_ohne"]),
                                    "mit Vermietung": eur(pr["steuer_mit"]),
                                },
                            ]
                        ),
                        hide_index=True,
                        width="stretch",
                    )
                    st.caption(
                        f"Entlastung: {eur(pr['entlastung'])} · Grenzsteuersatz ca. {pct(pr['grenzsteuersatz'], 1)} · "
                        f"zvE geschätzt aus Profil (Einstellungen)."
                    )
            for w in t.warnungen:
                st.caption("ℹ️ " + w)
            steuer_spielraum_abschnitt(prop, ass, A)
    if (box := slot.get("Entwicklung über Jahre")) is not None:
        with box:
            rows = A.projection.get("zeilen", [])
            if not rows:
                st.warning("; ".join(A.projection.get("warnungen", [])))
            else:
                kz = A.projection["kennzahlen"]
                c = st.columns(4)
                c[0].metric(f"Nettovermögen nach {len(rows)} J.", eur(kz["nettovermoegen_ende"], 0))
                c[1].metric("Kumulierter CF nach Steuern", eur(kz["kum_cf_nach_ende"], 0))
                c[2].metric("Volltilgung im Jahr", str(kz["volltilgung_jahr"] or f"nach > {len(rows)} J."))
                c[3].metric(
                    "Eigenkapitalrendite (IRR)",
                    pct(kz["eigenkapitalrendite_irr"]) if kz["eigenkapitalrendite_irr"] is not None else "n. def.",
                    help=kz["irr_hinweis"] or "inkl. Verkauf zum Prognosewert am Ende, ohne Verkaufskosten/Steuer",
                )
                c1, c2 = st.columns(2)
                c1.plotly_chart(charts.projection_wealth(rows), width="stretch")
                c2.plotly_chart(charts.projection_cashflow(rows), width="stretch")
                c1.plotly_chart(charts.projection_cumulative(rows), width="stretch")
                c2.plotly_chart(charts.projection_rent(rows), width="stretch")
                df = pd.DataFrame(rows)
                show = df[
                    [
                        "kalenderjahr",
                        "miete_monat",
                        "noi",
                        "zinssatz",
                        "zinsen",
                        "tilgung",
                        "restschuld",
                        "cf_vor_monat",
                        "steuerergebnis",
                        "cf_nach_monat",
                        "wert",
                        "nettovermoegen",
                        "dscr",
                        "ltv",
                    ]
                ].copy()
                show.columns = [
                    "Jahr",
                    "Miete/M",
                    "NOI p.a.",
                    "Zins",
                    "Zinsen",
                    "Tilgung",
                    "Restschuld",
                    "CF vor/M",
                    "Steuerergebnis",
                    "CF nach/M",
                    "Wert",
                    "Nettovermögen",
                    "DSCR",
                    "LTV",
                ]
                st.dataframe(
                    show.style.format(
                        {
                            c: "{:,.0f}"
                            for c in [
                                "NOI p.a.",
                                "Zinsen",
                                "Tilgung",
                                "Restschuld",
                                "Steuerergebnis",
                                "Wert",
                                "Nettovermögen",
                            ]
                        }
                        | {
                            "Miete/M": "{:,.2f}",
                            "CF vor/M": "{:,.2f}",
                            "CF nach/M": "{:,.2f}",
                            "Zins": "{:.2%}",
                            "DSCR": "{:.2f}",
                            "LTV": "{:.0%}",
                        },
                        decimal=",",
                        thousands=".",
                    ),
                    width="stretch",
                    hide_index=True,
                )
                st.caption("Annahmen (Miet-, Kosten-, Wertsteigerung, Anschlusszins) sind Szenarien, keine Prognose.")
                exit_abschnitt(prop, ass, A, rows)
    if (box := slot.get("Stresstests")) is not None:
        with box:
            c1, c2 = st.columns(2)
            zs = interest_stress(prop, ass)
            c1.plotly_chart(
                charts.line_xy(
                    [r["sollzins"] for r in zs],
                    {"CF vor Steuern": [r["cf_vor"] for r in zs], "CF nach Steuern": [r["cf_nach"] for r in zs]},
                    "Zinsstress 2–8 %",
                    "Sollzins",
                    "€ / Monat",
                    x_pct=True,
                ),
                width="stretch",
            )
            hs = hausgeld_stress(prop, ass)
            c2.plotly_chart(
                charts.line_xy(
                    [r["hausgeld_je_we"] for r in hs],
                    {"CF vor Steuern": [r["cf_vor"] for r in hs], "CF nach Steuern": [r["cf_nach"] for r in hs]},
                    "Hausgeld n.u. je WE",
                    "€ je WE und Monat",
                    "€ / Monat",
                ),
                width="stretch",
            )
            rs = rent_change_stress(prop, ass)
            c1.plotly_chart(
                charts.line_xy(
                    [r["mietaenderung"] for r in rs],
                    {"CF vor Steuern": [r["cf_vor"] for r in rs], "CF nach Steuern": [r["cf_nach"] for r in rs]},
                    "Mietänderung",
                    "Änderung IST-Miete",
                    "€ / Monat",
                    x_pct=True,
                ),
                width="stretch",
            )
            g = price_interest_grid(prop, ass)
            if g["preise"]:
                c2.plotly_chart(charts.heatmap_grid(g["preise"], g["zinsen"], g["cf"]), width="stretch")
            st.markdown("**Leerstand einzelner Einheiten**")
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Szenario": r["szenario"],
                            "CF vor": eur(r["cf_vor"]),
                            "CF nach": eur(r["cf_nach"]),
                            "DSCR": num(r["dscr_vor"]),
                            "Hinweis": r.get("hinweis", ""),
                        }
                        for r in vacancy_stress(prop, ass)
                    ]
                ),
                hide_index=True,
                width="stretch",
            )
            st.markdown("**Sonderumlage**")
            c1, c2, c3 = st.columns(3)
            betrag = c1.number_input("Anteil des Objekts €", 0.0, value=10000.0, step=1000.0)
            jahre = c2.number_input("finanziert über Jahre (0 = aus Liquidität)", 0, 30, 10)
            hyp = c3.checkbox("hypothetisch (kein Beschluss)", True)
            si = special_levy_impact(prop, ass, betrag, int(jahre), hyp)
            st.write(
                f"Einmaliger Liquiditätsbedarf: **{eur(si['einmalig_liquiditaet'])}** · Rate: **{eur(si['monatsrate_finanziert'])}**/Monat · "
                f"CF vor Steuern danach: **{eur(si['cf_vor_mit_finanzierung'])}** · {si['hinweis']}"
            )
            montecarlo_abschnitt(prop, ass, A)
    if (box := slot.get("Sanierungsfahrplan")) is not None:
        with box:
            sanierung_tab(prop, A)
    if (box := slot.get("Marktwert")) is not None:
        with box:
            marktwert_tab(prop, A)
    if (box := slot.get("Zielpreise & Verhandlung")) is not None:
        with box:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Bruttorendite": pct(r["bruttorendite"], 0),
                            "Zielpreis": eur(r["zielpreis"], 0),
                            "Abschlag €": eur(r["abschlag_eur"], 0),
                            "Abschlag %": pct(r["abschlag_pct"], 1),
                            "CF vor Steuern bei Zielpreis": eur(r["cf_vor"]),
                        }
                        for r in A.preise
                    ]
                ),
                hide_index=True,
                width="stretch",
            )
            verhandlung_abschnitt(prop, A)
            st.markdown("#### Schriftliches Kaufpreisangebot")
            kaufpreisangebot_abschnitt()
    if (box := slot.get("Lage")) is not None:
        with box:
            location_tab(prop)
    if (box := slot.get("Mietvergleich")) is not None:
        with box:
            rent_tab(prop)
    if (box := slot.get("Bewertung & Fazit")) is not None:
        with box:
            st.markdown(f"### {A.bewertung.fazit}")
            rows = []
            for kk, vv in A.bewertung.kriterien.items():
                rows.append({"Kriterium": kk, "Punkte (1–5)": vv, "Begründung": A.bewertung.begruendung.get(kk, "")})
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
            st.metric("Durchschnitt (gleich gewichtet)", num(A.bewertung.durchschnitt, 1))
            with st.expander("Manuelle Bewertung (überschreibt Automatik)"):
                for kk in A.bewertung.kriterien:
                    v = st.select_slider(
                        kk,
                        options=[0, 1, 2, 3, 4, 5],
                        value=int(ss.bewertung_manuell.get(kk, 0)),
                        format_func=lambda x: "automatisch" if x == 0 else str(x),
                        key=f"man_{kk}",
                    )
                    ss.bewertung_manuell[kk] = v
            st.caption(
                "Qualitative Bewertung – keine statistisch validierte Prognose. Gute Lage kompensiert keinen negativen Cashflow."
            )
    if (box := slot.get("Export")) is not None:
        with box:
            vergleich = [json.loads(r["results_json"])["zusammenfassung"] for r in db.latest_analyses()]
            md = markdown_report(A, vergleich)
            c = st.columns(4)
            c[0].download_button("⬇️ Report (Markdown)", md, file_name=f"{prop.name}.md")
            c[1].download_button("⬇️ JSON", json_export(A), file_name=f"{prop.name}.json")
            c[2].download_button("⬇️ Prognose (CSV)", csv_projection(A), file_name=f"{prop.name}_prognose.csv")
            label = c[3].text_input("Versions-Label", value=f"Analyse {date.today():%d.%m.%Y}")
            if st.button("💾 Analyse versioniert speichern", type="primary"):
                pid = save_current()
                db.save_analysis(pid, prop, ass, A.to_dict(), label)
                st.success("Analyse gespeichert (inkl. Modell- und App-Version).")
            if ss.pid:
                hist = db.list_analyses(ss.pid)
                if hist:
                    st.markdown("**Versionen dieses Objekts**")
                    st.dataframe(
                        pd.DataFrame(
                            [
                                {
                                    "Datum": h["created"],
                                    "Label": h["label"],
                                    "Modell": h["model_version"],
                                    "App": h["app_version"],
                                    "Brutto": pct(json.loads(h["results_json"])["zusammenfassung"]["bruttorendite"]),
                                    "CF vor": eur(json.loads(h["results_json"])["zusammenfassung"]["cf_vor_monat"]),
                                }
                                for h in hist
                            ]
                        ),
                        hide_index=True,
                        width="stretch",
                    )
            with st.expander("Report-Vorschau"):
                st.markdown(md)

    if (box := slot.get("WEG & Sonderumlagen")) is not None:
        with box:
            weg_tab()
    if (box := slot.get("Dokumente")) is not None:
        with box:
            dokumente_abschnitt()
            st.caption(
                "Exposés, Links und Mails mit automatischer Auswertung: Seite „Objekt erfassen → Link & Dateien“."
            )
    if "Entscheidung" in slot.get("_bereich", ""):
        st.page_link(
            SEITEN_OBJ["Entscheidung"], label="Zur Kauf-Freigabe (Seite Entscheidung)", icon=":material/gavel:"
        )


def workspace_slots() -> dict:
    """Bereichsauswahl des Objekt-Workspace (Roadmap #23); liefert Container je sichtbarem Unterreiter."""
    bereich = (
        st.segmented_control(
            "Bereich",
            list(design.WORKSPACE),
            default="Übersicht",
            format_func=lambda b: f"{design.WORKSPACE_ICONS[b]} {b}",
            key="workspace_bereich",
            label_visibility="collapsed",
        )
        or "Übersicht"
    )  # Abwählen führt zurück zur Übersicht
    namen = design.WORKSPACE[bereich]
    container = st.tabs(namen) if len(namen) > 1 else [st.container()]
    return {**dict(zip(namen, container, strict=True)), "_bereich": bereich}


def verhandlung_abschnitt(prop: Property, A) -> None:  # noqa: ANN001
    """Verhandlungsassistent (Roadmap #16): Preisgrenzen, belegte Argumente, Angebotsentwurf ohne Versand."""
    r = A.verhandlung
    st.markdown("#### 🤝 Verhandlungsrahmen")
    if ss.pid:
        gespeichert = (db.kv_get(f"verhandlung:{ss.pid}", {}) or {}).get("max_eigenzuschuss_monat")
        ez = st.number_input(
            "Maximaler Eigenzuschuss nach Steuern € / Monat (leer = Cashflow-neutral)",
            0.0,
            value=gespeichert,
            step=25.0,
            key="vh_ez",
        )
        if (ez or None) != gespeichert:
            db.kv_set(f"verhandlung:{ss.pid}", {"max_eigenzuschuss_monat": ez or None})
            st.rerun()
    c = st.columns(3)
    c[0].metric("Erstangebot", eur(r.erstangebot, 0))
    c[1].metric("Zielpreis", eur(r.zielpreis, 0))
    c[2].metric(
        "Abbruchgrenze",
        eur(r.abbruchgrenze, 0),
        help=f"bestimmt durch: {r.abbruch_grund}",
    )
    if r.abstand_abbruch is not None:
        if r.abstand_abbruch > 0:
            st.warning(
                f"⛔ Angebotspreis {eur(r.kaufpreis, 0)} liegt {eur(r.abstand_abbruch, 0)} über der Abbruchgrenze "
                f"({r.abbruch_grund})."
            )
        else:
            st.success(f"✅ Angebotspreis liegt {eur(-r.abstand_abbruch, 0)} unter der Abbruchgrenze.")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Grenze": "Marktwert unten / Mitte / oben",
                    "Preis": " / ".join(eur(x, 0) for x in (r.marktwert_unten, r.marktwert_mitte, r.marktwert_oben)),
                },
                {
                    "Grenze": f"Mindestrendite {pct(ziele()['bruttorendite_min'], 0)}",
                    "Preis": eur(r.preis_rendite_min, 0),
                },
                {
                    "Grenze": f"Bevorzugte Rendite {pct(ziele()['bruttorendite_bevorzugt'], 0)}",
                    "Preis": eur(r.preis_rendite_bevorzugt, 0),
                },
                {"Grenze": "CF-neutral vor Steuern", "Preis": eur(r.cf_neutral_vor, 0)},
                {"Grenze": "CF-neutral nach Steuern", "Preis": eur(r.cf_neutral_nach, 0)},
                {
                    "Grenze": f"Max. Eigenzuschuss {eur(r.max_eigenzuschuss_monat, 0)}/Monat nach Steuern"
                    if r.max_eigenzuschuss_monat
                    else "Max. Eigenzuschuss (nicht gesetzt)",
                    "Preis": eur(r.preis_eigenzuschuss, 0),
                },
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    st.markdown("**Belegte Argumente**")
    if r.argumente:
        st.dataframe(
            pd.DataFrame(
                [
                    {"Argument": a.text, "Beleg": a.beleg, "Wirkung": eur(a.betrag, 0) if a.betrag else ""}
                    for a in r.argumente
                ]
            ),
            hide_index=True,
            width="stretch",
        )
    else:
        st.caption("Keine belegten Argumente aus den vorhandenen Daten – Unterlagen und Besichtigung ergänzen.")
    entwurf = verhandlung.angebotsentwurf(prop, r)
    if entwurf:
        with st.expander("Angebotsentwurf (zum Kopieren – wird nie automatisch versendet)"):
            st.code(entwurf, language=None)
    for h in r.hinweise:
        st.caption("ℹ️ " + h)
    st.caption(
        f"Break-even-Miete: {eur(A.fin.break_even_miete)}/Monat. Alle Grenzen numerisch gelöst mit denselben Annahmen."
    )


def sanierung_laden(pid: int | None) -> sanierung.SanierungsEingaben:
    raw = db.kv_get(f"sanierung:{pid}") if pid else None
    return sanierung.SanierungsEingaben.model_validate(raw) if raw else sanierung.SanierungsEingaben()


def steuer_laden(pid: int | None) -> steueroptimierung.SteuerEingaben:
    if f"steuer:{pid}" in ss:
        return ss[f"steuer:{pid}"]
    raw = db.kv_get(f"steuer:{pid}") if pid else None
    return steueroptimierung.SteuerEingaben.model_validate(raw) if raw else steueroptimierung.SteuerEingaben()


def steuer_spielraum_abschnitt(prop: Property, ass: Assumptions, A) -> None:  # noqa: ANN001
    """Roadmap #18: Gestaltungsspielräume (Logik in realestate.steueroptimierung)."""
    so = steueroptimierung
    t = A.tax
    st.divider()
    st.markdown("#### Steuerliche Spielräume")
    st.caption(so.GRUNDLAGE)
    e = steuer_laden(ss.pid)
    with (
        st.expander("Angaben für die Steuerplanung (Gutachten, Neubau, Denkmal, Finanzierungskosten)"),
        st.form(f"steuer_form_{ss.pid}"),
    ):
        c = st.columns(3)
        rnd = c[0].number_input(
            "Restnutzungsdauer laut Gutachten (Jahre)",
            min_value=0,
            max_value=100,
            value=e.rnd_gutachten_jahre or 0,
            help="0 = kein Gutachten",
        )
        fnk = c[1].number_input(
            "Finanzierungsnebenkosten €",
            min_value=0.0,
            value=float(e.finanzierungsnebenkosten or 0.0),
            step=100.0,
            help="Notar und Grundbuch für die Grundschuld, Bereitstellungszinsen, Schätzgebühr – 0 = unbekannt",
        )
        erh = c[2].number_input(
            "Weitere Erhaltung in den ersten 3 Jahren € (brutto)",
            min_value=0.0,
            value=float(e.erhaltung_geplant_3j or 0.0),
            step=500.0,
            help="zusätzlich zur Renovierung aus der Finanzierung",
        )
        c = st.columns(3)
        bb = c[0].date_input("Baubeginn (nur Neubau)", value=e.baubeginn, format="DD.MM.YYYY")
        efj = c[1].checkbox("Erwerb bis Ende des Fertigstellungsjahres", e.erwerb_im_fertigstellungsjahr)
        dkb = c[2].checkbox("Denkmal-Bescheinigung liegt vor", e.denkmal_bescheinigung)
        dkm = st.number_input(
            "Begünstigte Denkmal-Maßnahmen € (nach Abschluss des Kaufvertrags)",
            min_value=0.0,
            value=float(e.denkmal_massnahmen or 0.0),
            step=1000.0,
        )
        if st.form_submit_button("Übernehmen"):
            e = so.SteuerEingaben(
                rnd_gutachten_jahre=int(rnd) or None,
                baubeginn=bb,
                erwerb_im_fertigstellungsjahr=efj,
                denkmal_bescheinigung=dkb,
                denkmal_massnahmen=dkm or None,
                finanzierungsnebenkosten=fnk or None,
                erhaltung_geplant_3j=erh or None,
            )
            ss[f"steuer:{ss.pid}"] = e
            if ss.pid:
                db.kv_set(f"steuer:{ss.pid}", json.loads(e.model_dump_json()))
            else:
                st.info("Objekt speichern, damit diese Angaben erhalten bleiben.")
    satz = so.steuersatz_profil(ass.tax)
    rows = A.projection.get("zeilen", [])

    st.markdown("**Aufteilung Gebäude / Boden**")
    auf = so.kaufpreisaufteilung(
        A.fin.kosten.kaufpreis,
        A.fin.kosten.gesamt,
        prop.inventar_kaufpreis,
        marktwert.bodenwert(marktwert_laden(ss.pid)),
        ass.tax.gebaeudeanteil,
    )
    if auf.gebaeudeanteil is not None:
        k = st.columns(3)
        k[0].metric("Gebäudeanteil laut Bodenwert", pct(auf.gebaeudeanteil, 1))
        k[1].metric("Gebäudeanteil in den Einstellungen", pct(auf.gebaeudeanteil_profil, 1))
        k[2].metric(
            "AfA pro Jahr – Unterschied",
            eur((auf.mehr_afa_basis or 0.0) * t.afa_satz, 0),
            help="(AfA-Basis laut Bodenwert − AfA-Basis laut Einstellung) × AfA-Satz",
        )
        if abs(auf.gebaeudeanteil - auf.gebaeudeanteil_profil) >= 0.005 and st.button(
            f"Gebäudeanteil {pct(auf.gebaeudeanteil, 1)} in die Rechnung übernehmen", key="geb_anteil"
        ):
            ss.ass.tax.gebaeudeanteil = round(auf.gebaeudeanteil, 3)
            st.rerun()
    for h in auf.hinweise:
        st.caption(h)

    st.markdown("**AfA-Varianten**")
    basis = (t.afa_basis or 0.0) + t.renovierung_aktiviert
    varianten = so.afa_varianten(prop, basis or None, e)
    if not varianten:
        st.info("AfA-Basis unbekannt – Kaufpreis fehlt.")
    else:
        n = int(so.einstellungen().get("vergleich_jahre", 10))
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Variante": v.name,
                        "Rechtsgrundlage": v.rechtsgrundlage,
                        "Status": "✓ gerechnet" if v.zulaessig else "– nicht erfüllt",
                        "AfA Jahr 1": eur(v.jahr1, 0) if v.zulaessig else "–",
                        f"AfA {n} Jahre": eur(v.summe, 0) if v.zulaessig else "–",
                        f"Steuerersparnis {n} J.": eur(v.summe * satz, 0) if v.zulaessig else "–",
                        "Voraussetzung": v.voraussetzung,
                    }
                    for v in varianten
                ]
            ),
            hide_index=True,
            width="stretch",
        )
        st.caption(
            f"Steuerersparnis vereinfacht mit Grenzsteuersatz {pct(satz, 1)}. Die Entwicklung über Jahre rechnet "
            "weiter mit der regulären AfA."
        )
        for v in varianten:
            if v.zulaessig and v.hinweis:
                st.caption(f"{v.name}: {v.hinweis}")

    st.markdown("**15-%-Grenze für Renovierung in den ersten 3 Jahren**")
    a = so.anschaffungsnah(t.afa_basis, A.fin.renovierung, e.erhaltung_geplant_3j)
    if a is None:
        st.info("Grenze nicht berechenbar – AfA-Basis unbekannt.")
    else:
        k = st.columns(3)
        k[0].metric("Grenze (brutto)", eur(a.grenze_brutto, 0), help=f"15 % von {eur(t.afa_basis, 0)} zzgl. USt")
        k[1].metric("Bereits geplant", eur(a.verbraucht_brutto, 0))
        k[2].metric("Noch sofort abziehbar", eur(a.spielraum_brutto, 0))
        (st.warning if a.ueberschritten else st.caption)(("⚠️ " if a.ueberschritten else "") + a.hinweis)

    st.markdown("**Verlustvortrag**")
    verlauf = (
        so.verlustvortrag_verlauf([r["steuerergebnis"] for r in rows], ass.tax, rows[0]["kalenderjahr"])
        if rows
        else None
    )
    if verlauf is None:
        st.caption("Nicht berechnet – zu versteuerndes Einkommen fehlt (Einstellungen → Steuer).")
    elif not any(x["vortrag_ende"] > 0 for x in verlauf):
        st.caption("Kein Vortrag nötig: Verluste werden im selben Jahr mit dem übrigen Einkommen verrechnet.")
    else:
        zeigen = [x for x in verlauf if x["vortrag_ende"] > 0 or x["vortrag_genutzt"] > 0]
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Jahr": x["kalenderjahr"],
                        "Steuerergebnis V+V": eur(x["steuerergebnis"], 0),
                        "Vortrag genutzt": eur(x["vortrag_genutzt"], 0),
                        "Vortrag am Jahresende": eur(x["vortrag_ende"], 0),
                        "Steuerwirkung": eur(x["wirkung_mit_vortrag"], 0),
                    }
                    for x in zeigen
                ]
            ),
            hide_index=True,
            width="stretch",
        )
        st.caption(
            "Verlust über dem übrigen Einkommen verfällt nicht, sondern mindert spätere Jahre (§ 10d EStG). "
            "In der Methode „progressiv“ rechnet die Entwicklung über Jahre damit."
        )

    st.markdown("**Finanzierungsnebenkosten**")
    f = so.finanzierungsnebenkosten(e.finanzierungsnebenkosten, ass.tax.gebaeudeanteil, t.afa_satz, satz)
    if f is None:
        st.caption(
            "Noch nicht eingetragen. Kosten der Grundschuld sind sofort abziehbar – im Tool stecken sie bisher "
            "pauschal in den Notarkosten des Kaufs (AfA)."
        )
    else:
        st.metric(
            "Zusätzliche Steuerersparnis im Jahr 1",
            eur(f.steuervorteil_jahr1, 0),
            help=f"{eur(f.abzug_jahr1, 0)} sofort statt {eur(f.afa_minderung_jahr, 0)} AfA pro Jahr",
        )
        st.caption(f.hinweis)

    with st.expander("Privat oder vermögensverwaltende GmbH? (grobe Orientierung)"):
        if not rows:
            st.info("Prognose fehlt.")
            return
        n = int(so.einstellungen().get("vergleich_jahre", 10))
        ex = verkauf.berechnen(prop, ass, A.fin, zeilen=rows)
        vk = next((v for v in ex.verkaeufe if v.jahr == n), None) if ex else None
        g = so.privat_vs_gmbh(
            [r["steuerergebnis"] for r in rows[:n]],
            satz,
            gewinn_verkauf=vk.gewinn_steuerlich if vk else None,
            verkauf_steuerfrei_privat=vk.steuerfrei if vk else True,
        )
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Position": f"Steuer laufend {n} Jahre",
                        "Privat": g.steuer_privat_laufend,
                        "GmbH": g.steuer_gmbh_laufend,
                    },
                    {"Position": "GmbH-Kosten (Gründung, Abschlüsse)", "Privat": 0.0, "GmbH": g.kosten_gmbh},
                    {
                        "Position": f"Steuer auf Verkaufsgewinn Jahr {n}",
                        "Privat": g.steuer_privat_verkauf,
                        "GmbH": g.steuer_gmbh_verkauf,
                    },
                    {"Position": "Steuer bei Ausschüttung des Erlöses", "Privat": 0.0, "GmbH": g.steuer_ausschuettung},
                ]
            ).assign(
                Privat=lambda d: d.Privat.map(lambda x: eur(x, 0)), GmbH=lambda d: d.GmbH.map(lambda x: eur(x, 0))
            ),
            hide_index=True,
            width="stretch",
        )
        k = st.columns(2)
        k[0].metric("Vorteil GmbH (Gewinne bleiben drin)", eur(g.vorteil_gmbh, 0))
        k[1].metric("Vorteil GmbH (alles ausgeschüttet)", eur(g.vorteil_gmbh_mit_ausschuettung, 0))
        st.caption("Negative Steuer = Erstattung. Positiver Vorteil = GmbH günstiger.")
        for h in g.hinweise:
            st.caption("• " + h)


def exit_abschnitt(prop: Property, ass: Assumptions, A, rows: list[dict]) -> None:  # noqa: ANN001
    """Roadmap #19: Verkauf je Jahr und ETF-Vergleich (Logik in realestate.exit)."""
    st.divider()
    st.markdown("#### Verkauf und Vergleich mit einem ETF")
    e = verkauf.berechnen(prop, ass, A.fin, zeilen=rows)
    if e is None:
        st.info("Exit-Rechnung nicht möglich: Prognose fehlt.")
        return
    jahre = [v.jahr for v in e.verkaeufe]
    standard = 10 if 10 in jahre else jahre[-1]
    jahr = st.select_slider("Verkauf nach Jahr", options=jahre, value=standard, key="exit_jahr")
    v = next(x for x in e.verkaeufe if x.jahr == jahr)

    def minus(x: float) -> str:
        return eur(-x if x else 0.0, 0)

    k = st.columns(4)
    k[0].metric(
        "Nettoerlös beim Verkauf", eur(v.nettoerloes, 0), help="Preis − Kosten − Restschuld − Vorfälligkeit − Steuer"
    )
    k[1].metric("Eigenkapitalrendite (IRR)", pct(v.irr) if v.irr is not None else "n. def.")
    k[2].metric("Kapitalwert (NPV)", eur(v.npv, 0), help=e.annahmen[2])
    k[3].metric(
        "Vorteil ggü. ETF",
        eur(v.vorteil_immobilie, 0),
        help="Vermögen nach Steuern minus ETF mit identischen Ein- und Auszahlungen",
    )
    if v.nettoerloes < 0:
        st.warning(
            f"Verkauf in Jahr {jahr}: Der Erlös deckt die Schulden nicht – {eur(-v.nettoerloes, 0)} nachschießen."
        )
    st.dataframe(
        pd.DataFrame(
            [
                {"Posten": "Verkaufspreis (Prognosewert)", "Betrag": eur(v.verkaufspreis, 0)},
                {"Posten": "− Verkaufskosten", "Betrag": minus(v.verkaufskosten)},
                {"Posten": "− Restschuld", "Betrag": minus(v.restschuld)},
                {"Posten": "− Vorfälligkeitsentschädigung (vereinfacht)", "Betrag": minus(v.vorfaelligkeit)},
                {
                    "Posten": "− Steuer auf Veräußerungsgewinn"
                    + (" (steuerfrei nach Spekulationsfrist)" if v.steuerfrei else ""),
                    "Betrag": minus(v.steuer),
                },
                {"Posten": "= Nettoerlös", "Betrag": eur(v.nettoerloes, 0)},
                {"Posten": "+ kumulierter Cashflow nach Steuern", "Betrag": eur(v.kum_cf_nach, 0)},
                {"Posten": "= Vermögen (nominal)", "Betrag": eur(v.vermoegen, 0)},
                {"Posten": "Vermögen in heutiger Kaufkraft", "Betrag": eur(v.vermoegen_real, 0)},
                {"Posten": "ETF mit identischen Zahlungen (nach Steuern)", "Betrag": eur(v.etf_vermoegen, 0)},
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    st.plotly_chart(
        charts.line_xy(
            jahre,
            {
                "Immobilie (nach Steuern)": [x.vermoegen for x in e.verkaeufe],
                "ETF (nach Steuern)": [x.etf_vermoegen for x in e.verkaeufe],
                "Nettoerlös allein": [x.nettoerloes for x in e.verkaeufe],
            },
            "Vermögen bei Verkauf in Jahr …",
            "Verkaufsjahr",
            "€",
        ),
        width="stretch",
    )
    st.caption(
        f"Höchstes Vermögen bei Verkauf in Jahr {e.bestes_jahr}. Annahmen: "
        + "; ".join(e.annahmen)
        + ". "
        + " ".join(e.hinweise)
    )


def montecarlo_abschnitt(prop: Property, ass: Assumptions, A) -> None:  # noqa: ANN001
    """Roadmap #14: kombinierte Risiken als Monte-Carlo-Simulation (Logik in realestate.montecarlo)."""
    st.markdown("**Risikosimulation (Monte Carlo)**")
    st.caption(
        "Alle Risiken gleichzeitig: Mietausfall, Miet- und Kostensteigerung, Wertentwicklung, Anschlusszins und "
        "zufällige Sonderumlagen werden in vielen Pfaden gezogen. Mittelwerte = deine Annahmen, Streuungen aus den "
        "Einstellungen. Ergebnis ist eine Spannweite, keine Prognose."
    )
    cfg = montecarlo.einstellungen()
    c1, c2, c3 = st.columns(3)
    pfade = c1.number_input("Pfade", 100, 20_000, int(cfg.get("pfade", 2000)), step=500, key="mc_pfade")
    jahre = c2.number_input("Jahre", 1, 40, int(cfg.get("jahre", 15)), key="mc_jahre")
    seed = c3.number_input("Seed (gleich = gleiches Ergebnis)", 0, 10**6, int(cfg.get("seed", 42)), key="mc_seed")
    r = montecarlo.simulieren(prop, ass, A.fin, int(pfade), int(jahre), int(seed))
    if r is None:
        st.info("Simulation nicht möglich: Miete, Kaufpreis oder Finanzierung fehlen.")
        return
    k = st.columns(4)
    k[0].metric("Kum. CF Median", eur(r.cf_kumuliert[0.5]), help=f"nach {r.jahre} Jahren, vor Steuern")
    k[1].metric("Kum. CF ungünstig (5 %)", eur(r.cf_kumuliert[0.05]), help="in 5 % der Pfade schlechter")
    k[2].metric(
        "Liquiditätsreserve (95 %)",
        eur(r.liquiditaetsbedarf[0.95]),
        help="größter kumulierter Fehlbetrag, der in 95 % der Pfade reicht",
    )
    k[3].metric("Pfade mit Verlust", pct(r.p_cf_negativ), help="kumulierter CF am Ende negativ")
    st.plotly_chart(charts.montecarlo_faecher(r.faecher), width="stretch")
    st.dataframe(
        pd.DataFrame(
            [
                {"Kennzahl": n, "ungünstig (5 %)": eur(d[0.05]), "Median": eur(d[0.5]), "günstig (95 %)": eur(d[0.95])}
                for n, d in (
                    ("Kumulierter CF vor Steuern", r.cf_kumuliert),
                    ("Vermögen (Wert − Restschuld + CF)", r.vermoegen_ende),
                )
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    st.caption(
        f"Vermögen negativ in {pct(r.p_vermoegen_negativ)} der Pfade. Annahmen: "
        + "; ".join(r.annahmen)
        + ". "
        + " ".join(r.hinweise)
    )


def sanierung_tab(prop: Property, A) -> None:  # noqa: ANN001
    """Sanierungsfahrplan (Roadmap #10): Bauteilregister, Zeitplan, Finanzierung aus Rücklagen."""
    e = sanierung_laden(ss.pid)
    reg = e.bauteile or sanierung.standard_register()
    with st.expander("Bauteilregister bearbeiten (Erneuerung, Zustand, Kosten)", expanded=not e.bauteile):
        st.caption(
            "Kosten anteilig für dein Objekt in heutigen Preisen; leer = Faustwert × Wohnfläche. Leere Lebensdauer = "
            "Mitte des typischen Bands. Gemeinschaftseigentum zahlt die WEG-Rücklage, Sondereigentum deine private."
        )
        df = pd.DataFrame([b.model_dump() for b in reg], columns=list(sanierung.Bauteil.model_fields))
        neu = st.data_editor(
            df,
            num_rows="dynamic",
            width="stretch",
            key="san_register",
            column_config={
                "name": st.column_config.TextColumn("Bauteil", required=True),
                "eigentum": st.column_config.SelectboxColumn(
                    "Eigentum", options=[sanierung.GEMEINSCHAFT, sanierung.SONDER], default=sanierung.GEMEINSCHAFT
                ),
                "letzte_erneuerung": st.column_config.NumberColumn("Letzte Erneuerung", min_value=1800, step=1),
                "zustand": st.column_config.SelectboxColumn("Zustand", options=list(sanierung.ZUSTAENDE)),
                "lebensdauer": st.column_config.NumberColumn("Lebensdauer J.", min_value=1, step=1),
                "kosten_von": st.column_config.NumberColumn("Kosten von €", min_value=0.0, step=500.0),
                "kosten_bis": st.column_config.NumberColumn("Kosten bis €", min_value=0.0, step=500.0),
                "kostenquelle": st.column_config.TextColumn("Kostenquelle"),
            },
        )
        bauteile = []
        for r in neu.to_dict("records"):
            if not none_if_nan(r.get("name")):
                continue
            werte = {k: none_if_nan(v) for k, v in r.items()}
            for k in ("letzte_erneuerung", "lebensdauer"):
                if werte.get(k) is not None:
                    werte[k] = int(werte[k])
            werte["eigentum"] = werte.get("eigentum") or sanierung.GEMEINSCHAFT
            bauteile.append(sanierung.Bauteil.model_validate(werte))
        e = sanierung.SanierungsEingaben(bauteile=bauteile)
        if ss.pid:
            if st.button("💾 Register speichern", key="san_save"):
                db.kv_set(f"sanierung:{ss.pid}", json.loads(e.model_dump_json()))
                st.rerun()
        else:
            st.caption("Objekt speichern, um das Register dauerhaft abzulegen.")
    fp = sanierung.fahrplan(prop, A.fin, e)
    c = st.columns(4)
    c[0].metric(
        "Kosten 30 Jahre (Mitte)", eur(fp.summe_mitte, 0), help=f"Band {eur(fp.summe_von, 0)} – {eur(fp.summe_bis, 0)}"
    )
    c[1].metric("Sonderumlagen gesamt", eur(fp.summe_sonderumlage, 0))
    c[2].metric("Eigenmittel gesamt", eur(fp.summe_eigenmittel, 0))
    c[3].metric(
        "Höchste Belastung",
        eur(fp.max_belastung, 0) if fp.max_belastung_jahr else "keine",
        help=f"im Jahr {fp.max_belastung_jahr}" if fp.max_belastung_jahr else None,
    )
    if fp.jahre:
        st.plotly_chart(charts.sanierung_chart(fp.jahre), width="stretch")
    if fp.massnahmen:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Jahr": m.jahr,
                        "Bauteil": m.bauteil + (" (überfällig)" if m.ueberfaellig else ""),
                        "Eigentum": m.eigentum,
                        "Kosten (Mitte)": eur(m.kosten, 0) if m.kosten is not None else "unbekannt",
                        "Band": f"{eur(m.kosten_von, 0)} – {eur(m.kosten_bis, 0)}" if m.kosten is not None else "",
                        "Kostenquelle": m.quelle,
                    }
                    for m in fp.massnahmen
                ]
            ),
            hide_index=True,
            width="stretch",
        )
    for x in fp.nicht_planbar:
        st.caption("❔ Nicht planbar: " + x)
    for h in fp.hinweise:
        st.caption("ℹ️ " + h)
    st.caption(
        "WEG-Zuführung und private Rücklage stecken schon im laufenden Cashflow – zusätzlich belasten ihn nur "
        "Sonderumlagen und Eigenmittel."
    )


def objekt_kontext(pid: int | None) -> dict:
    """Je Objekt gespeicherte Eingaben für Marktwert, WEG und Verhandlung – gleiche Basis für alle Seiten."""
    if not pid:
        return {}
    vh_raw = db.kv_get(f"verhandlung:{pid}", {}) or {}
    return {
        "marktwert_eingaben": marktwert_laden(pid),
        "weg_auswertung": weg.auswerten(weg_laden(pid), ss.ass.financing.liquiditaetsreserve)
        if db.kv_get(f"weg:{pid}")
        else None,
        "max_eigenzuschuss_monat": vh_raw.get("max_eigenzuschuss_monat"),
    }


def marktwert_laden(pid: int | None) -> marktwert.MarktwertEingaben:
    raw = db.kv_get(f"marktwert:{pid}") if pid else None
    return marktwert.MarktwertEingaben.model_validate(raw) if raw else marktwert.MarktwertEingaben()


def marktwert_tab(prop: Property, A) -> None:  # noqa: ANN001
    """Marktwert (Roadmap #9): Vergleichs-, Ertrags-, Sachwert und DCF getrennt; Band ≠ Investitionspreis."""
    e = marktwert_laden(ss.pid)
    with st.expander("Grundlagen erfassen (Vergleichspreise, BORIS, Liegenschaftszins)", expanded=not e.vergleiche):
        st.caption(
            "Transaktionen = tatsächlich gezahlte Preise (Grundstücksmarktbericht, Kaufpreissammlung, Gutachten); "
            "Angebote = Inseratspreise. Bodenrichtwert kostenlos über BORIS (Stichtag mit erfassen)."
        )
        df = pd.DataFrame(
            [v.model_dump() for v in e.vergleiche] or [],
            columns=["preis_qm", "art", "datum", "quelle"],
        )
        df["datum"] = pd.to_datetime(df["datum"], errors="coerce")
        neu = st.data_editor(
            df,
            num_rows="dynamic",
            width="stretch",
            key="mw_vergleiche",
            column_config={
                "preis_qm": st.column_config.NumberColumn("€/m²", min_value=0.0, step=50.0),
                "art": st.column_config.SelectboxColumn(
                    "Art", options=[marktwert.ANGEBOT, marktwert.TRANSAKTION], default=marktwert.ANGEBOT
                ),
                "datum": st.column_config.DateColumn("Datum", format="DD.MM.YYYY"),
                "quelle": st.column_config.TextColumn("Quelle"),
            },
        )
        c = st.columns(3)
        brw = c[0].number_input("Bodenrichtwert €/m²", 0.0, value=e.bodenrichtwert_qm, step=10.0) or None
        brw_d = c[1].date_input("Stichtag Bodenrichtwert", value=e.bodenrichtwert_datum, format="DD.MM.YYYY")
        brw_q = c[2].text_input("Quelle Bodenrichtwert", value=e.bodenrichtwert_quelle or "BORIS")
        c = st.columns(3)
        gst = c[0].number_input("Grundstücksanteil m² (MEA × Fläche)", 0.0, value=e.grundstuecksanteil_qm) or None
        lz = c[1].number_input(
            "Liegenschaftszins % (leer = Faustwert)",
            0.0,
            15.0,
            value=e.liegenschaftszins * 100 if e.liegenschaftszins else None,
            step=0.1,
        )
        mm = c[2].number_input("Marktmiete €/m² (leer = IST-Miete)", 0.0, value=e.marktmiete_qm, step=0.1) or None
        c = st.columns(2)
        nhk = c[0].number_input("Herstellungskosten €/m² (für Sachwert)", 0.0, value=e.herstellungskosten_qm) or None
        swf = c[1].number_input("Sachwertfaktor (leer = 1,0)", 0.0, 3.0, value=e.sachwertfaktor, step=0.05) or None
        vergleiche = []
        for r in neu.to_dict("records"):
            preis = none_if_nan(r.get("preis_qm"))
            if not preis or preis <= 0:
                continue
            d = r.get("datum")
            vergleiche.append(
                marktwert.Vergleich(
                    preis_qm=float(preis),
                    art=r.get("art") or marktwert.ANGEBOT,
                    datum=None if d is None or pd.isna(d) else pd.Timestamp(d).date(),
                    quelle=none_if_nan(r.get("quelle")) or None,
                )
            )
        e = marktwert.MarktwertEingaben(
            vergleiche=vergleiche,
            bodenrichtwert_qm=brw,
            bodenrichtwert_datum=brw_d,
            bodenrichtwert_quelle=brw_q or None,
            grundstuecksanteil_qm=gst,
            liegenschaftszins=lz / 100 if lz else None,
            marktmiete_qm=mm,
            herstellungskosten_qm=nhk,
            sachwertfaktor=swf,
        )
        if ss.pid:
            if st.button("💾 Grundlagen speichern", key="mw_save"):
                db.kv_set(f"marktwert:{ss.pid}", json.loads(e.model_dump_json()))
                st.rerun()
        else:
            st.caption("Objekt speichern, um die Grundlagen dauerhaft abzulegen.")
    r = marktwert.bewerten(prop, A.fin, e)
    c = st.columns(4)
    c[0].metric("Marktwert unten", eur(r.band_unten, 0))
    c[1].metric("Marktwert Mitte", eur(r.band_mitte, 0))
    c[2].metric("Marktwert oben", eur(r.band_oben, 0))
    c[3].metric(
        "Kaufpreis",
        eur(r.kaufpreis, 0),
        delta=pct(r.abweichung_mitte, 1) + " zur Mitte" if r.abweichung_mitte is not None else None,
        delta_color="inverse",
        help=f"Position: {r.position}",
    )
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Verfahren": v.name,
                    "Wert": eur(v.wert, 0) if v.wert is not None else "unbekannt",
                    "im Band": ("ja" if v.im_band else "nein – Faustwert") if v.wert is not None else "",
                    "Grundlage": v.grundlage,
                    "Annahmen": " · ".join(v.annahmen),
                }
                for v in r.verfahren
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    st.markdown(
        f"**Kaufpreis {r.position}.**" if r.position != "unbekannt" else "**Marktwert unbekannt** – Daten fehlen."
    )
    for h in r.hinweise:
        st.caption("ℹ️ " + h)
    st.caption("Marktwertband ≠ Investitionspreis: Die Zielpreise (nächster Reiter) folgen aus Rendite und Cashflow.")


def bank_sicht_abschnitt(prop: Property, A) -> None:  # noqa: ANN001
    """Bank-Sicht (Roadmap #12): LTV, Beleihungsauslauf, Haushalt nach Kauf, Anschluss – keine Zusage."""
    st.markdown("#### 🏦 Bank-Sicht & Finanzierbarkeit")
    gespeichert = db.kv_get(f"bankwerte:{ss.pid}", {}) if ss.pid else {}
    c1, c2 = st.columns(2)
    mw = (
        c1.number_input(
            "Marktwert € (Gutachten/eigene Einschätzung; leer = Kaufpreis)",
            0.0,
            value=gespeichert.get("marktwert"),
            step=1000.0,
            key="bank_mw",
        )
        or None
    )
    bw = (
        c2.number_input(
            "Beleihungswert € laut Bank (leer = Schätzung)",
            0.0,
            value=gespeichert.get("beleihungswert"),
            step=1000.0,
            key="bank_bw",
        )
        or None
    )
    if ss.pid and (mw, bw) != (gespeichert.get("marktwert"), gespeichert.get("beleihungswert")):
        db.kv_set(f"bankwerte:{ss.pid}", {"marktwert": mw, "beleihungswert": bw})
    hh = db.kv_get("bank", None)
    vorher = (
        household.summarize(hh["einnahmen"], hh["ausgaben"])["ueberschuss_monat"]
        if hh and hh.get("einnahmen")
        else None
    )
    nw = household.net_worth(hh["aktiva"], hh.get("passiva", {})) if hh and hh.get("aktiva") else None
    s = bank.bank_sicht(
        prop, A.fin, ss.ass, mw, bw, vorher, nw["passiva"] if nw else None, nw["aktiva"] if nw else None
    )
    symbol = {"gruen": "🟢", "gelb": "🟡", "rot": "🔴", "grau": "⚪"}[s.ampel]
    c = st.columns(4)
    c[0].metric("LTV (Darlehen ÷ Marktwert)", pct(s.ltv, 1), help=s.marktwert_quelle)
    c[1].metric("Beleihungsauslauf", f"{symbol} {pct(s.beleihungsauslauf, 1)}", help=s.beleihungswert_quelle)
    c[2].metric("Beleihungswert", eur(s.beleihungswert, 0), help=s.beleihungswert_quelle)
    c[3].metric("Blankoanteil (ungedeckt)", eur(s.blankoanteil, 0))
    c = st.columns(4)
    c[0].metric(
        "Miete im Bankansatz / M",
        eur(s.miete_bankansatz_monat),
        help=f"{pct(load_defaults().get('bank', {}).get('mietansatz_haushalt'), 0)} der IST-Kaltmiete",
    )
    c[1].metric("Haushalt vorher / M", eur(s.haushalt_vorher), help="aus Seite Bankgespräch")
    c[2].metric("Haushalt nach Kauf / M", eur(s.haushalt_nachher))
    c[3].metric("Gesamtverschuldung", eur(s.gesamtverschuldung, 0))
    st.caption(
        f"Anschluss nach {ss.ass.financing.zinsbindung_jahre} J.: Restschuld {eur(s.restschuld_zinsbindung, 0)} · "
        f"Auslauf dann {pct(s.auslauf_anschluss, 1)} · Rate bei {pct(ss.ass.financing.anschlusszins)} Anschlusszins "
        f"{eur(s.rate_anschluss_stress)}/Monat · Beleihungswert-Ansätze: Sachwert {eur(s.beleihungswert_sachwert, 0)}, "
        f"Ertragswert {eur(s.beleihungswert_ertragswert, 0)}"
    )
    for h in s.hinweise:
        st.caption("ℹ️ " + h)


def datenqualitaet_box(prop: Property, A) -> None:  # noqa: ANN001
    """Datenqualität (Roadmap #8): Pflichtfelder mit Belegstatus, Konflikte, kritische Lücken."""
    q = datenqualitaet.bewerten(prop, A.fin)
    titel = "✅ Entscheidungsreif" if q.entscheidungsreif else f"⚠️ {len(q.kritische_luecken)} kritische Lücke(n)"
    with st.expander(
        f"Datenqualität {pct(q.quote, 0)} · {titel}" + (f" · {len(q.konflikte)} Konflikt(e)" if q.konflikte else ""),
        expanded=not q.entscheidungsreif,
    ):
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "": datenqualitaet.SYMBOL[f.status],
                        "Feld": f.bezeichnung,
                        "kritisch": "ja" if f.kritisch else "",
                        "Status": f.status,
                        "Detail": f.detail,
                    }
                    for f in q.felder
                ]
            ),
            hide_index=True,
            width="stretch",
        )
        for k in q.konflikte:
            st.warning("Widerspruch: " + k, icon=":material/compare_arrows:")
        for h in q.hinweise:
            st.caption("ℹ️ " + h)
        st.caption(
            "✅ belegt · 🟡 angenommen (bestätigen lassen) · ❌ fehlt · ⚠️ widersprüchlich. "
            "Kritische Felder zählen doppelt; ohne sie keine belastbare Kaufentscheidung."
        )


RECHERCHE_LINKS = [
    ("Mietspiegel / Vergleichsmiete der Gemeinde", "https://www.google.com/search?q=Mietspiegel+{ort}"),
    ("Wegweiser Kommune (Bertelsmann: Demografie, Wirtschaft)", "https://www.wegweiser-kommune.de/"),
    ("Zensus 2022 Atlas (Leerstand, Mieten, Bevölkerung)", "https://atlas.zensus2022.de/"),
    ("Regionalstatistik (Destatis/Länder)", "https://www.regionalstatistik.de/"),
    ("Bundesagentur für Arbeit – Arbeitsmarkt vor Ort", "https://statistik.arbeitsagentur.de/"),
    ("BORIS – Bodenrichtwerte", "https://www.bodenrichtwerte-boris.de/"),
    ("Breitbandatlas", "https://gigabitgrundbuch.bund.de/"),
    ("OpenStreetMap (Umgebung)", "https://www.openstreetmap.org/search?query={ort}"),
]


ABGLEICH_PAUSE_S = 600


def abgleich_holen(prop: Property, erzwingen: bool = False) -> marktdaten.Abgleich | None:
    """Live-Abgleich (öffentliche Daten); nutzt den Cache und erneuert veraltete Daten automatisch."""
    if not (prop.adresse or prop.ort or prop.lat is not None):
        return None
    # Pro Sitzung höchstens alle ABGLEICH_PAUSE_S neu anfragen (Fair Use der freien Dienste, auch bei Fehlern)
    key = marktdaten.cache_key(prop.adresse, prop.plz, prop.ort, prop.lat, prop.lon)
    memo = ss.setdefault("abgleich_memo", {})
    if not erzwingen and key in memo and time.time() - memo[key][0] < ABGLEICH_PAUSE_S:
        return memo[key][1]
    with st.spinner("Live-Abgleich mit öffentlichen Datenquellen …"):
        a = marktdaten.live_abgleich(
            prop.adresse,
            prop.plz,
            prop.ort,
            prop.lat,
            prop.lon,
            storage=db,
            erzwingen=erzwingen,
            genesis_token=marktdaten.genesis_zugang(
                ss.get("genesis_token") or os.environ.get("GENESIS_TOKEN"),
                ss.get("genesis_nutzer") or os.environ.get("GENESIS_USER"),
                ss.get("genesis_passwort") or os.environ.get("GENESIS_PASSWORD"),
            ),
        )
    memo[key] = (time.time(), a)
    return a


def recherche_key(prop: Property) -> str:
    return "recherche:" + marktdaten.cache_key(None, prop.plz, prop.ort, None, None)


def recherche_laden(prop: Property) -> dict | None:
    return db.kv_get(recherche_key(prop))


def live_panel(prop: Property) -> None:
    st.markdown("#### 🔄 Live-Abgleich Standort")
    if not (prop.adresse or prop.ort or prop.lat is not None):
        st.info("Ort oder Adresse erfassen, dann werden Standortdaten automatisch abgerufen.")
        return
    c1, c2 = st.columns([3, 1])
    erzwingen = c2.button("Jetzt aktualisieren", key="live_refresh")
    a = abgleich_holen(prop, erzwingen) if (db.kv_get("auto_abgleich", True) or erzwingen) else None
    if a is None:
        c1.caption("Automatischer Abgleich ist in den Einstellungen ausgeschaltet.")
        return
    g = a.gemeinde or {}
    c1.caption(
        f"Gemeinde: **{g.get('name') or '–'}** · AGS {g.get('ags') or '–'} · {g.get('bundesland') or '–'} · "
        f"Stand {a.abgerufen[:16].replace('T', ' ')} (automatische Erneuerung nach "
        f"{load_defaults().get('marktdaten', {}).get('max_alter_tage', 30)} Tagen) · Quellen: {', '.join(a.quellen) or '–'}"
    )
    for f in a.fehler:
        st.warning(f)
    if g.get("anzeige") and "ACHTUNG" in g.get("anzeige", ""):
        st.warning(g["anzeige"])
    k1, k2, k3 = st.columns(3)
    if a.bevoelkerung:
        k1.metric(
            "Einwohner (letzter Stand)",
            f"{a.bevoelkerung[-1][1]:,}".replace(",", "."),
            help=f"Jahr {a.bevoelkerung[-1][0]}",
        )
    k2.metric("Entwicklung 5 Jahre", pct(a.trend_5j, 1))
    k3.metric("Entwicklung 10 Jahre", pct(a.trend_10j, 1))
    cc1, cc2 = st.columns(2)
    if len(a.bevoelkerung) >= 2:
        cc1.plotly_chart(
            charts.line_xy(
                [j for j, _ in a.bevoelkerung],
                {"Einwohner": [v for _, v in a.bevoelkerung]},
                "Einwohnerentwicklung (Wikidata)",
                "Jahr",
                "Einwohner",
            ),
            width="stretch",
        )
    if a.umfeld:
        cc2.dataframe(
            pd.DataFrame(
                [
                    {
                        "Kategorie": v["bezeichnung"],
                        "Radius": f"{v['radius_m']} m",
                        "Anzahl": v["anzahl"],
                        "nächste": f"{v['naechste_m']} m" if v["naechste_m"] is not None else "–",
                    }
                    for v in a.umfeld.values()
                ]
            ),
            hide_index=True,
            width="stretch",
        )
    if a.vorschlag_lage:
        st.markdown("**Vorschläge für den Lage-Score aus den Daten**")
        for k, (pkt, txt) in a.vorschlag_lage.items():
            mx = dict((kk, m) for kk, _, m in LAGE_KRITERIEN)[k]
            st.markdown(f"- {dict((kk, lbl) for kk, lbl, _ in LAGE_KRITERIEN)[k]}: **{pkt}/{mx}** – {txt}")
        if st.button("Vorschläge übernehmen", key="lage_vorschlag"):
            for k, (pkt, txt) in a.vorschlag_lage.items():
                ss.lage[k] = pkt
                ss.lage_text[k] = txt
                st.session_state[f"known_{k}"] = True
                st.session_state[f"lage_{k}"] = pkt
                st.session_state[f"lt_{k}"] = txt
            st.rerun()

    st.markdown("#### 🤖 KI-Standortrecherche (Mietspiegel, Angebotsmieten, Arbeitsmarkt)")
    r = recherche_laden(prop)
    if r:
        alt = (date.today() - date.fromisoformat(r["abgerufen"])).days
        st.caption(
            f"Stand {date.fromisoformat(r['abgerufen']):%d.%m.%Y}"
            + (" – **veraltet, bitte aktualisieren**" if alt > 30 else "")
        )
        d = r["daten"]
        m = st.columns(4)
        von, bis = d.get("vergleichsmiete_qm_von"), d.get("vergleichsmiete_qm_bis")
        m[0].metric("Vergleichsmiete €/m²", f"{num(von)}–{num(bis)}" if von or bis else "–")
        m[1].metric("Angebotsmiete Median €/m²", num(d.get("angebotsmiete_qm_median")))
        m[2].metric(
            "Leerstand",
            pct(d["leerstandsquote_prozent"] / 100, 1) if d.get("leerstandsquote_prozent") is not None else "–",
        )
        m[3].metric(
            "Arbeitslosenquote",
            pct(d["arbeitslosenquote_prozent"] / 100, 1) if d.get("arbeitslosenquote_prozent") is not None else "–",
        )
        st.write(d.get("zusammenfassung", ""))
        for risk in d.get("risiken", []):
            st.markdown(f"- ⚠️ {risk}")
        if d.get("quellen"):
            st.dataframe(pd.DataFrame(d["quellen"]), hide_index=True, width="stretch")
        with st.expander("Vollständiger Recherchebericht"):
            st.markdown(r.get("bericht", ""))
    with st.expander("Recherche kostenlos über claude.ai (dein Abo)", expanded=not r):
        st.caption("Auftragstext kopieren → auf claude.ai einfügen (Websuche an) → Antwort hier einfügen → Übernehmen.")
        st.code(ki.prompt_standort(prop.ort or "", prop.bundesland, prop.plz, prop.adresse), language=None)
        ant = st.text_area("Antwort von claude.ai", height=150, key="rech_antwort")
        if knopf("Recherche übernehmen", ant, "Bitte zuerst die Antwort von claude.ai einfügen."):
            try:
                d = ki.antwort_einlesen(ant, ki.KiStandort)
                db.kv_set(
                    recherche_key(prop),
                    {
                        "abgerufen": date.today().isoformat(),
                        "daten": d.model_dump(),
                        "bericht": d.zusammenfassung,
                        "hinweise": ["über claude.ai (Abo)"],
                    },
                )
                st.rerun()
            except ki.KiFehler as exc:
                st.error(str(exc))
    kann = ki.verfuegbar(ss.get("api_key"))
    if kann and st.button(
        "KI-Recherche per API (kostenpflichtig)" if not r else "KI-Recherche per API aktualisieren (kostenpflichtig)",
        disabled=not kann or not prop.ort,
        help=None if kann else "API-Schlüssel unter Einstellungen → KI eintragen",
    ):
        try:
            with st.spinner("Claude recherchiert öffentliche Quellen (1–3 Minuten) …"):
                res = ki.standort_recherche(
                    prop.ort,
                    prop.bundesland,
                    prop.plz,
                    prop.adresse,
                    prop.wohnflaeche,
                    prop.baujahr,
                    api_key=ss.get("api_key"),
                )
            db.kv_set(
                recherche_key(prop),
                {
                    "abgerufen": res.abgerufen.isoformat(),
                    "daten": res.daten.model_dump(),
                    "bericht": res.bericht,
                    "hinweise": res.hinweise,
                },
            )
            st.rerun()
        except ki.KiFehler as exc:
            st.error(str(exc))
    st.caption(
        "Angebotsmieten sind keine Vertragsmieten; Werte mit Quelle prüfen. Ergebnisse werden gespeichert und "
        "nach 30 Tagen als veraltet markiert."
    )
    st.divider()


STANDORT_AUSWAHL = {
    "laerm": ("Lärm (Straße, Bahn, Gewerbe)", ["gering", "mittel", "hoch"]),
    "hochwasser": ("Hochwasser-/Starkregenrisiko", ["keins", "gering", "mittel", "hoch"]),
    "marktliquiditaet": ("Marktliquidität (wie schnell verkäuflich)", ["hoch", "mittel", "niedrig"]),
    "bevoelkerungsprognose": ("Bevölkerungsprognose (z. B. Wegweiser Kommune)", ["wachsend", "stabil", "schrumpfend"]),
    "neubau_konkurrenz": ("Neubau-Konkurrenz im Umfeld", ["gering", "mittel", "hoch"]),
}


def standort_abschnitt(prop: Property) -> None:
    """Roadmap #13: Makro-, Mikro-, Zukunftsscore (Logik in realestate.standort)."""
    st.markdown("#### 🧭 Standortbewertung: Makro, Mikro, Zukunft")
    key = f"standort:{ss.pid}" if ss.pid else None
    e = standort.StandortEingaben.model_validate(db.kv_get(key) or {}) if key else standort.StandortEingaben()
    abg = None
    if prop.adresse or prop.ort or prop.lat is not None:
        roh = db.marktdaten_get(marktdaten.cache_key(prop.adresse, prop.plz, prop.ort, prop.lat, prop.lon))
        abg = json.loads(roh) if roh else None
    rech = recherche_laden(prop) or {}
    daten = {**rech.get("daten", {}), "abgerufen": rech.get("abgerufen")} if rech else None
    with st.expander("Eigene Angaben (Lärm, Hochwasser, Liquidität, Prognose, Neubau)", expanded=False):
        with st.form(f"standort_form_{ss.pid}"):
            werte: dict = {}
            quellen: dict = {}
            for f, (label, opts) in STANDORT_AUSWAHL.items():
                c1, c2 = st.columns([2, 3])
                akt = getattr(e, f)
                v = c1.selectbox(label, ["unbekannt", *opts], index=(opts.index(akt) + 1) if akt in opts else 0)
                werte[f] = None if v == "unbekannt" else v
                quellen[f] = c2.text_input("Quelle", e.quellen.get(f, ""), key=f"sq_{f}", placeholder="Quelle, Stand")
            for f, label in (("arbeitslosenquote", "Arbeitslosenquote %"), ("leerstandsquote", "Leerstandsquote %")):
                c1, c2 = st.columns([2, 3])
                kenn = c1.checkbox(f"{label} bekannt", getattr(e, f) is not None, key=f"sk_{f}")
                v = c1.number_input(label, 0.0, 100.0, float(getattr(e, f) or 0.0), step=0.1, key=f"sv_{f}")
                werte[f] = v if kenn else None
                quellen[f] = c2.text_input("Quelle", e.quellen.get(f, ""), key=f"sq_{f}", placeholder="Quelle, Stand")
            if st.form_submit_button("Speichern", disabled=not key):
                e = standort.StandortEingaben(**werte, quellen={k: v for k, v in quellen.items() if v.strip()})
                db.kv_set(key, e.model_dump())
                st.rerun()
        if not key:
            st.caption("Objekt zuerst speichern, dann lassen sich die Angaben ablegen.")
    s = standort.bewerten(prop, abg, daten, e)
    k = st.columns(4)
    for spalte, t in zip(k, (s.makro, s.mikro, s.zukunft), strict=False):
        spalte.metric(
            t.name.split(" (")[0],
            "unbekannt" if t.score is None else f"{t.score:.0f}/100",
            help=f"Abdeckung {t.abdeckung:.0%}" + (f" – {t.grund}" if t.grund else ""),
        )
    k[3].metric("Gesamt", "unbekannt" if s.gesamt is None else f"{s.gesamt:.0f}/100")
    for t in (s.makro, s.mikro, s.zukunft):
        if t.grund:
            st.caption(f"{t.name}: {t.grund}")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Bereich": t.name.split(" (")[0],
                    "Indikator": i.name,
                    "Wert": i.wert,
                    "Punkte": "–" if i.punkte is None else f"{i.punkte * 100:.0f} %",
                    "Gewicht": f"{i.gewicht:.0f}",
                    "Quelle": i.quelle or "–",
                    "Stand": i.stand or "–",
                }
                for t in (s.makro, s.mikro, s.zukunft)
                for i in t.indikatoren
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    if s.zielgruppen:
        st.markdown("**Zielgruppen nach Wohnungsgröße**")
        st.dataframe(
            pd.DataFrame(
                [{"Zielgruppe": z.gruppe, "Einheiten": z.einheiten, "Passung": z.passung} for z in s.zielgruppen]
            ),
            hide_index=True,
            width="stretch",
        )
    st.caption(" ".join(s.hinweise) + (" Quellen: " + "; ".join(s.quellen) if s.quellen else ""))
    st.divider()


def location_tab(prop: Property) -> None:
    live_panel(prop)
    standort_abschnitt(prop)
    c1, c2 = st.columns([3, 2])
    with c1:
        st.markdown("**Lage-Score (0–100)** – jede Teilwertung begründen; ohne Adresse nur vorläufig.")
        for key, label, mx in LAGE_KRITERIEN:
            cc1, cc2, cc3 = st.columns([2, 1, 3])
            known = cc2.checkbox("bewertet", value=ss.lage.get(key) is not None, key=f"known_{key}")
            if known:
                ss.lage[key] = cc1.slider(
                    f"{label} (max {mx})", 0, mx, int(ss.lage.get(key) or mx // 2), key=f"lage_{key}"
                )
            else:
                cc1.markdown(f"{label} (max {mx}) – *fehlt*")
                ss.lage[key] = None
            ss.lage_text[key] = cc3.text_input(
                "Begründung",
                ss.lage_text.get(key, ""),
                key=f"lt_{key}",
                label_visibility="collapsed",
                placeholder="Begründung / Quelle",
            )
    with c2:
        anteile = [(ss.lage.get(k) / mx) if ss.lage.get(k) is not None else None for k, _, mx in LAGE_KRITERIEN]
        st.plotly_chart(charts.radar_location([lbl for _, lbl, _ in LAGE_KRITERIEN], anteile), width="stretch")
        total = sum(v for v in ss.lage.values() if v is not None)
        st.metric(
            "Lage-Score", f"{total} / 100" + (" (vorläufig)" if not prop.adresse or None in ss.lage.values() else "")
        )
        st.markdown("**Recherchequellen** (öffentlich, selbst prüfen):")
        for lbl, url in RECHERCHE_LINKS:
            st.markdown(f"- [{lbl}]({url.format(ort=(prop.ort or '').replace(' ', '+'))})")
    if prop.lat is not None and prop.lon is not None:
        st.plotly_chart(
            charts.location_map([{"lat": prop.lat, "lon": prop.lon, "objekt": prop.name}], title="Objektlage"),
            width="stretch",
        )
    else:
        st.info(
            "Keine Koordinaten – unter „Objekt erfassen“ geocodieren oder eintragen, dann erscheint hier die Karte."
        )


def rent_tab(prop: Property) -> None:
    st.markdown("**Vergleichsmieten** – Angebotsmieten sind keine Vertragsmieten. Quelle und Datum je Eintrag angeben.")
    comps = db.comparables(ss.pid) if ss.pid else ss.get("comps_tmp", [])
    df = pd.DataFrame(
        comps or [], columns=["quelle", "datum", "ort", "flaeche", "kaltmiete", "art", "zimmer", "baujahr", "notiz"]
    )
    df["datum"] = pd.to_datetime(df["datum"], errors="coerce").dt.date
    ed = st.data_editor(
        df,
        num_rows="dynamic",
        width="stretch",
        hide_index=True,
        column_config={
            "quelle": st.column_config.TextColumn("Quelle (URL/Name)", required=True),
            "datum": st.column_config.DateColumn("Datum", format="DD.MM.YYYY"),
            "flaeche": st.column_config.NumberColumn("m²", format="%.1f", required=True),
            "kaltmiete": st.column_config.NumberColumn("Kaltmiete €", format="%.2f", required=True),
            "art": st.column_config.SelectboxColumn("Art", options=["Angebot", "Mietspiegel", "Vertrag", "Gutachten"]),
        },
        key="comps_editor",
    )
    items = []
    for _, r in ed.iterrows():
        d = {k: none_if_nan(v) for k, v in r.items()}
        if d.get("flaeche") and d.get("kaltmiete") and d.get("quelle"):
            items.append(d)
    if st.button("Vergleichsmieten speichern"):
        if ss.pid:
            db.replace_comparables(ss.pid, items)
            st.success("Gespeichert.")
        else:
            ss.comps_tmp = items
            st.info("Objekt ist noch nicht gespeichert – Vergleichsmieten nur in dieser Sitzung gehalten.")
    comp_objs = [Comparable(**{k: v for k, v in it.items() if k in Comparable.model_fields}) for it in items]
    stats = comparable_stats(comp_objs)
    eigene = [
        (u.ist_kaltmiete / u.wohnflaeche) for u in prop.wohnungen if u.ist_kaltmiete and u.wohnflaeche and u.vermietet
    ]
    eigen_qm = sum(eigene) / len(eigene) if eigene else None
    rd = (recherche_laden(prop) or {}).get("daten", {})
    refs = [
        ("Eigene IST-Miete (Ø der vermieteten WE)", eigen_qm, "Mietverträge/Erfassung"),
        ("Mietspiegel von", rd.get("vergleichsmiete_qm_von"), "KI-Recherche"),
        ("Mietspiegel bis", rd.get("vergleichsmiete_qm_bis"), "KI-Recherche"),
        ("Angebotsmiete Median", rd.get("angebotsmiete_qm_median"), "KI-Recherche (Angebote ≠ Verträge)"),
        ("Zensus 2022 Ø Bestandsmiete", rd.get("bestandsmiete_qm_zensus"), "KI-Recherche/Zensus"),
        ("Vergleichsmieten (eigene Liste) Median", stats["median"] if stats else None, "eigene Einträge"),
    ]
    if any(v for _, v, _ in refs[1:]):
        st.markdown("**Abgleich €/m² (live aus Recherche und eigener Liste)**")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Referenz": n,
                        "€/m²": num(v),
                        "Abweichung eigene Miete": pct(eigen_qm / v - 1, 1) if v and eigen_qm else "–",
                        "Quelle": q,
                    }
                    for n, v, q in refs
                ]
            ),
            hide_index=True,
            width="stretch",
        )
    c1, c2 = st.columns(2)
    with c1:
        if stats:
            st.dataframe(
                pd.DataFrame([{"Kennzahl": k, "€/m²": num(v) if k != "anzahl" else str(v)} for k, v in stats.items()]),
                hide_index=True,
                width="stretch",
            )
        own = [
            (u.bezeichnung, u.ist_kaltmiete / u.wohnflaeche)
            for u in prop.units
            if u.ist_kaltmiete and u.wohnflaeche and u.vermietet
        ]
        if stats and own:
            import plotly.graph_objects as go

            fig = go.Figure()
            fig.add_trace(
                go.Box(
                    y=[c.qm_miete for c in comp_objs], name="Vergleich", marker_color=charts.SERIES[0], boxpoints="all"
                )
            )
            fig.add_trace(
                go.Scatter(
                    x=["Vergleich"] * len(own),
                    y=[v for _, v in own],
                    text=[n for n, _ in own],
                    mode="markers+text",
                    name="eigene IST-Mieten",
                    marker=dict(size=12, color=charts.SERIES[1], line=dict(color="white", width=2)),
                    textposition="middle right",
                )
            )
            fig.update_layout(
                height=360, separators=",.", title="€/m²: Vergleich vs. eigene Einheiten", yaxis_title="€/m²"
            )
            st.plotly_chart(fig, width="stretch")
    with c2:
        st.markdown("**Mietsteigerungspotenzial (§ 558 BGB)** – theoretisch, keine garantierte Erhöhung")
        rech = (recherche_laden(prop) or {}).get("daten", {})
        rv, rb = rech.get("vergleichsmiete_qm_von"), rech.get("vergleichsmiete_qm_bis")
        if rv or rb:
            default_vgl = ((rv or rb) + (rb or rv)) / 2
            st.caption(f"Vorbelegt aus KI-Recherche (Mietspiegel {num(rv)}–{num(rb)} €/m², Mitte) – bitte prüfen.")
        else:
            default_vgl = stats["median"] if stats else 0.0
        vgl = st.number_input(
            "Ortsübliche Vergleichsmiete €/m² (Mietspiegel)", 0.0, value=float(round(default_vgl, 2)), step=0.1
        )
        kapp = st.radio(
            "Kappungsgrenze",
            [0.20, 0.15],
            format_func=lambda x: f"{int(x * 100)} %",
            horizontal=True,
            help="15 % in Gebieten mit Kappungsgrenzenverordnung",
        )
        res = [rent_increase_potential(u, vgl or None, kapp) for u in prop.wohnungen]
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Einheit": r.bezeichnung,
                        "IST €/m²": num(r.ist_qm),
                        "mögl. Miete": eur(r.moegliche_miete),
                        "+ €/Monat": eur(r.erhoehung_monat),
                        "frühestens": r.fruehestes_wirksamwerden.strftime("%d.%m.%Y")
                        if r.fruehestes_wirksamwerden
                        else "–",
                        "Hinweis": r.hinweis,
                    }
                    for r in res
                ]
            ),
            hide_index=True,
            width="stretch",
        )
        pot = sum(r.erhoehung_monat or 0 for r in res)
        st.metric("Theoretisches Potenzial gesamt", eur(pot) + " / Monat")
        with st.expander("Modernisierungsumlage (§ 559 BGB)"):
            kosten = st.number_input(
                "Modernisierungskosten (ohne Instandhaltungsanteil) €", 0.0, value=10000.0, step=1000.0
            )
            fl = st.number_input("Wohnfläche m²", 1.0, value=float(prop.wohnflaeche or 60.0))
            istqm = st.number_input("aktuelle Miete €/m²", 0.0, value=6.5)
            mi = modernization_increase(kosten, fl, istqm)
            st.write(
                f"Umlage max. **{eur(mi['umlage_monat'])}** / Monat (Kappung {num(mi['kappung_qm'], 0)} €/m² in 6 Jahren). {mi['hinweis']}"
            )
        st.caption(
            "Mietpreisbremse (§ 556d BGB) bei Neuvermietung in ausgewiesenen Gebieten: max. 10 % über Vergleichsmiete. "
            "Staffel-/Indexmiete: Erhöhung nur nach Vertrag."
        )


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------


def page_dashboard() -> None:
    # Knopf-Spalte breit genug, dass „Exposé importieren“ nie abgeschnitten wird (Roadmap #23)
    header, action = st.columns([3, 1], vertical_alignment="center")
    header.title("Investment Analytics Center")
    header.caption("Analyse, Vergleich und Bewertung von Immobilieninvestments")
    if action.button("Exposé importieren", type="primary", width="stretch", icon=":material/add_home:"):
        st.switch_page(SEITEN_OBJ["Objekt erfassen"])
    latest = db.latest_analyses()
    if not latest:
        st.info(
            "Noch keine gespeicherten Analysen. Objekt erfassen und unter Analyse → Export speichern, "
            "oder unter „Objekt erfassen → Historische Beispiele“ alle Beispiele übernehmen."
        )
        return
    items = []
    for r in latest:
        s = json.loads(r["results_json"])["zusammenfassung"]
        p = Property.model_validate_json(r["property_json"])
        s.update(
            {
                "id": r["property_id"],
                "status": r["status"],
                "lat": p.lat,
                "lon": p.lon,
                "ort": p.ort,
                "datum": r["created"][:10],
            }
        )
        items.append(s)
    st.caption("Investment Analytics · Vergleich gespeicherter Exposés")
    st.info("Historische Analysen können unterschiedliche Finanzierungsannahmen enthalten.")
    standard = st.checkbox("Alle Objekte mit aktuellen Finanzierungsannahmen neu berechnen", value=True)
    if standard:
        for i, r in zip(items, latest, strict=True):
            p = Property.model_validate_json(r["property_json"])
            try:
                fresh = run(p, ss.ass, mit_prognose=False).summary()
                # Lage und Gesamtbewertung nicht mit fehlenden Lageeingaben überschreiben.
                fresh.pop("lage_score", None)
                fresh.pop("bewertung", None)
                fresh.pop("fazit", None)
                i.update(fresh)
                i["vergleichbar"] = True
            except Exception:  # noqa: BLE001 – einzelne fehlerhafte Analyse ausschließen
                i["vergleichbar"] = False
        failed = sum(not i["vergleichbar"] for i in items)
        if failed:
            st.warning(f"{failed} Objekte konnten nicht neu berechnet werden und werden ausgeschlossen.")
        items = [i for i in items if i["vergleichbar"]]
    if not items:
        st.warning("Keine vergleichbaren Analysen verfügbar.")
        return
    z = ziele()
    f1, f2, f3 = st.columns(3)
    bl = f1.multiselect("Bundesland", sorted({i["bundesland"] for i in items if i["bundesland"]}))
    status = f2.multiselect("Status", sorted({i["status"] for i in items if i["status"]}))
    nur_ist = f3.checkbox("Nur belegte IST-Mieten", False)
    f4, f5, f6 = st.columns(3)
    suche = f4.text_input("Objekt oder Ort suchen").casefold()
    min_yield = f5.number_input("Mindestrendite (%)", min_value=0.0, value=0.0, step=0.5)
    max_price = f6.number_input("Max. Kaufpreis (€; 0 = unbegrenzt)", min_value=0, value=0, step=10000)
    sel = [
        i
        for i in items
        if (not bl or i["bundesland"] in bl)
        and (not status or i["status"] in status)
        and (not nur_ist or i["miete_status"] == "belegt")
        and (not suche or suche in f"{i['name']} {i['ort']}".casefold())
        and (not min_yield or (i["bruttorendite"] is not None and i["bruttorendite"] * 100 >= min_yield))
        and (not max_price or (i["kaufpreis"] is not None and i["kaufpreis"] <= max_price))
    ]
    if not sel:
        st.info("Keine Objekte entsprechen den Filtern.")
        return
    known = [i for i in sel if i["bruttorendite"] is not None]
    cash = [i["cf_vor_monat"] for i in sel if i["cf_vor_monat"] is not None]
    dscr = [i["dscr_vor"] for i in sel if i["dscr_vor"] is not None]
    c = st.columns(3) + st.columns(3)  # 2 × 3 statt 6 nebeneinander: Werte bleiben lesbar (Roadmap #23)
    c[0].metric("Objekte", len(sel))
    c[1].metric("Kaufpreisvolumen", eur(sum(i["kaufpreis"] or 0 for i in sel), 0))
    c[2].metric("Ø Bruttorendite", pct(sum(i["bruttorendite"] for i in known) / len(known)) if known else "–")
    c[3].metric("Ø Cashflow vor St.", eur(sum(cash) / len(cash), 0) if cash else "–")
    c[4].metric("Ø DSCR", num(sum(dscr) / len(dscr)) if dscr else "–")
    c[5].metric("Beste Rendite", pct(max(i["bruttorendite"] for i in known)) if known else "–")
    st.caption(
        f"Rendite: {len(known)}/{len(sel)} · Cashflow: {len(cash)}/{len(sel)} · "
        f"DSCR: {len(dscr)}/{len(sel)} · Unbekannte Werte bleiben leer; Mietdatenstatus beachten."
    )
    aktionen_box(sel)
    left, middle, right = st.columns([2, 2, 1.5])
    ranked = sorted(known, key=lambda i: i["bruttorendite"], reverse=True)
    names = [f"{i['name']} (#{i['id']})" for i in ranked]
    fig = go.Figure(
        go.Bar(
            x=names,
            y=[100 * i["bruttorendite"] for i in ranked],
            marker_color=charts.SERIES[0],
            hovertemplate="%{x}: %{y:.2f} %<extra></extra>",
        )
    )
    fig.add_hline(y=100 * z["bruttorendite_min"], line_dash="dash", line_color=charts.SERIES[1])
    fig.update_layout(title="Bruttorendite – Vergleich", height=310, margin=dict(l=10, r=10, t=45, b=10))
    fig.update_yaxes(ticksuffix="%")
    left.plotly_chart(fig, width="stretch")
    scatter = [i for i in known if i["cf_vor_monat"] is not None]
    fig = go.Figure(
        go.Scatter(
            x=[i["cf_vor_monat"] for i in scatter],
            y=[100 * i["bruttorendite"] for i in scatter],
            text=[i["name"] for i in scatter],
            mode="markers",
            marker=dict(color=charts.SERIES[0], size=10),
            hovertemplate="%{text}<br>%{x:.0f} €/Monat<br>%{y:.2f} %<extra></extra>",
        )
    )
    fig.update_layout(title="Rendite vs. Cashflow", height=310, margin=dict(l=10, r=10, t=45, b=10))
    fig.update_xaxes(title="Cashflow vor Steuer €/Monat")
    fig.update_yaxes(ticksuffix="%")
    middle.plotly_chart(fig, width="stretch")
    priced = [i for i in sel if i["kaufpreis"] is not None and i["kaufpreis"] > 0]
    fig = go.Figure(
        go.Pie(
            labels=[f"{i['name']} (#{i['id']})" for i in priced],
            values=[i["kaufpreis"] for i in priced],
            hole=0.65,
            marker=dict(colors=charts.SEQ_BLUE),
            textinfo="percent",
        )
    )
    fig.update_layout(title="Investitionsstruktur", height=310, showlegend=False, margin=dict(l=10, r=10, t=45, b=10))
    right.plotly_chart(fig, width="stretch")
    st.subheader("Objektvergleich")
    fields = {
        "kaufpreis": "Kaufpreis €",
        "erwerbskosten": "Erwerbskosten €",
        "darlehen": "Darlehen €",
        "rate": "Rate €/Monat",
        "ist_kaltmiete": "IST-Kaltmiete €/Monat",
        "soll_miete": "SOLL-Miete €/Monat",
        "wohnungen": "Wohnungen",
        "wohnflaeche": "Wohnfläche m²",
        "bruttorendite": "Bruttorendite %",
        "faktor": "Faktor",
        "noi_monat": "NOI €/Monat",
        "dscr_vor": "DSCR",
        "cf_vor_monat": "CF vor Steuer €/Monat",
        "cf_nach_monat": "CF nach Steuer €/Monat",
        "steuerergebnis": "Steuerergebnis €",
        "break_even_preis": "Break-even €",
        "lage_score": "Lage-Score",
        "bewertung": "Historische Bewertung",
    }
    rows = []
    for i in sel:
        row = {
            "ID": i["id"],
            "Objekt": i["name"],
            "Ort": i["ort"],
            "Status": i["status"],
            "Mietdaten": i["miete_status"],
            "Stand": i["datum"],
        }
        for key, label in fields.items():
            value = i.get(key)
            row[label] = value * 100 if key == "bruttorendite" and value is not None else value
        rows.append(row)
    df = pd.DataFrame(rows)
    sort = st.selectbox("Sortieren nach", list(fields.values()), index=8)
    ascending = st.checkbox("Aufsteigend sortieren", False)
    df = df.sort_values(sort, ascending=ascending, na_position="last")
    groups = {
        "Übersicht": ["Kaufpreis €", "IST-Kaltmiete €/Monat", "Bruttorendite %", "CF vor Steuer €/Monat", "DSCR"],
        "Finanzen": ["Kaufpreis €", "Erwerbskosten €", "Darlehen €", "Rate €/Monat", "CF nach Steuer €/Monat"],
        "Rendite": ["Bruttorendite %", "Faktor", "NOI €/Monat", "Break-even €"],
        "Risiko": ["DSCR", "CF vor Steuer €/Monat", "CF nach Steuer €/Monat", "Historische Bewertung"],
        "Standort": ["Wohnfläche m²", "Wohnungen", "Lage-Score"],
        "Alle": list(fields.values()),
    }
    group = st.radio("Kennzahlengruppe", list(groups), horizontal=True, label_visibility="collapsed")
    visible = st.multiselect(
        "Kennzahlen anzeigen", list(fields.values()), default=groups[group], key=f"dash_cols_{group}"
    )
    st.dataframe(df[["ID", "Objekt", "Ort", "Status", "Mietdaten", *visible]], hide_index=True, width="stretch")
    st.download_button(
        "Vergleich als CSV",
        df.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
        file_name="investment-vergleich.csv",
        mime="text/csv",
    )
    with st.expander("Objekte löschen (nicht interessant)"):
        loeschen_ui({f"{r['Objekt']} (ID {r['ID']})": int(r["ID"]) for r in rows}, "dash_loeschen")
    metric = st.selectbox("Diagramm-Kennzahl", list(fields.values()), index=8)
    plot = df[["ID", "Objekt", metric]].dropna(subset=[metric]).copy()
    if not plot.empty:
        plot["Objekt"] = plot["Objekt"] + " (#" + plot["ID"].astype(str) + ")"
        st.plotly_chart(charts.balken(plot["Objekt"].tolist(), plot[metric].tolist(), metric, metric), width="stretch")
    st.page_link(
        SEITEN_OBJ["Vergleich"],
        label="Objekte nebeneinander vergleichen (gleiche, aktuelle Annahmen)",
        icon=":material/compare_arrows:",
    )
    trends_abschnitt(sel)
    st.subheader("Rendite, Risiko und Standort")
    c1, c2 = st.columns(2)
    c1.plotly_chart(charts.portfolio_scatter(sel), width="stretch")
    pts = []
    for i in sel:
        lat, lon = i["lat"], i["lon"]
        if lat is None and i["ort"] in atlas_mod.ORT_KOORDINATEN:
            lat, lon = atlas_mod.ORT_KOORDINATEN[i["ort"]]
        pts.append({"lat": lat, "lon": lon, "objekt": i["name"], "bruttorendite": i["bruttorendite"], "typ": "Analyse"})
    c2.plotly_chart(charts.location_map(pts, title="Objekte auf der Karte"), width="stretch")

    st.markdown("**Status pflegen**")
    c1, c2, c3 = st.columns([2, 2, 1])
    opts = {f"{i['name']} (ID {i['id']})": i["id"] for i in items}
    pick = c1.selectbox("Objekt", list(opts), key="dash_pick")
    new_status = c2.selectbox("Phase", prozess.PHASEN)
    if c3.button("Setzen"):
        phase_setzen(opts[pick], new_status)
        st.rerun()
    if st.button("Ausgewähltes Objekt öffnen", icon=":material/open_in_new:"):
        set_current(db.load_property(opts[pick]), opts[pick])
        st.switch_page(SEITEN_OBJ["Analyse"])


def aktionen_box(objekte: list[dict]) -> None:
    """Nächste Aktionen (Roadmap #23): fällige Aufgaben, Preis-Meldungen, fehlende Mietbelege – mit Link zur Seite."""
    aktionen = trends.naechste_aktionen(db.tasks(offen=True), db.ereignisse(nur_ungelesen=True), objekte)
    with st.container(border=True):
        st.markdown(f"**Nächste Aktionen** ({len(aktionen)})")
        if not aktionen:
            st.caption("Nichts fällig: keine überfälligen Aufgaben, keine neuen Preis-Meldungen, alle Mieten belegt.")
            return
        for a in aktionen[: trends.MAX_AKTIONEN]:
            links, rechts = st.columns([5, 1], vertical_alignment="center")
            links.markdown(f"{a.symbol} **{a.art}:** {a.text}")
            if a.seite:
                rechts.page_link(SEITEN_OBJ[a.seite], label="Öffnen", icon=":material/arrow_forward:")
        if len(aktionen) > trends.MAX_AKTIONEN:
            st.caption(f"… und {len(aktionen) - trends.MAX_AKTIONEN} weitere unter „Prozess & Aufgaben“.")


def trends_abschnitt(objekte: list[dict]) -> None:
    """Preis- und Cashflow-Trends (Roadmap #23) aus gespeicherten Analysen und der Preisüberwachung."""
    st.subheader("Trends")
    t_obj, t_markt = st.tabs(["Objekt über die Zeit", "Preisüberwachung"])
    with t_obj:
        analysen = db.list_analyses()
        mehrfach = trends.mit_verlauf(analysen)
        kandidaten = {f"{o['name']} (#{o['id']})": o["id"] for o in objekte if o["id"] in mehrfach}
        if not kandidaten:
            st.info(
                "Noch kein Verlauf: ein Objekt braucht mindestens zwei gespeicherte Analysen "
                "(Analyse → Export → speichern, z. B. nach jeder Preisverhandlung)."
            )
        else:
            wahl = st.selectbox("Objekt", list(kandidaten), key="trend_objekt")
            punkte = trends.analyse_verlauf(analysen, kandidaten[wahl])
            x = [f"{n}. {p.label or p.datum}" for n, p in enumerate(punkte, 1)]
            c1, c2 = st.columns(2)
            c1.plotly_chart(
                charts.line_xy(
                    x, {"Kaufpreis": [p.werte["kaufpreis"] for p in punkte]}, "Kaufpreis je Stand", "Stand", "€"
                ),
                width="stretch",
            )
            c2.plotly_chart(
                charts.line_xy(
                    x,
                    {"CF vor Steuern": [p.werte["cf_vor_monat"] for p in punkte]},
                    "Cashflow vor Steuern je Stand",
                    "Stand",
                    "€ / Monat",
                ),
                width="stretch",
            )
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Stand": p.datum,
                            "Bezeichnung": p.label,
                            "Kaufpreis": eur(p.werte["kaufpreis"], 0)
                            if p.werte["kaufpreis"] is not None
                            else "unbekannt",
                            "CF vor Steuern / Monat": eur(p.werte["cf_vor_monat"], 0)
                            if p.werte["cf_vor_monat"] is not None
                            else "unbekannt",
                            "IST-Bruttorendite": pct(p.werte["bruttorendite"])
                            if p.werte["bruttorendite"] is not None
                            else "unbekannt",
                        }
                        for p in punkte
                    ]
                ),
                hide_index=True,
                width="stretch",
            )
            st.caption(
                "Jeder Punkt ist eine gespeicherte Analyse mit den Annahmen und Regeln ihres Zeitpunkts. "
                "Fehlende Werte bleiben Lücken."
            )
    with t_markt:
        tr = trends.preis_trends(db.preisverlauf())
        if not tr:
            st.info(
                "Noch keine Preisbeobachtungen – Suchauftrags-Mails unter „Prozess & Aufgaben → Preisüberwachung“ einlesen."
            )
        else:
            gesenkt = [x for x in tr if x.aenderung < 0]
            c = st.columns(3)
            c[0].metric("Beobachtete Inserate", len(tr))
            c[1].metric("Mit Preissenkung", len(gesenkt))
            c[2].metric(
                "Stärkste Senkung",
                pct(gesenkt[0].aenderung, 1) if gesenkt else "–",
                help=gesenkt[0].titel if gesenkt else None,
            )
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Inserat": x.titel,
                            "erster Preis": eur(x.erster, 0),
                            "letzter Preis": eur(x.letzter, 0),
                            "Änderung": pct(x.aenderung, 1),
                            "von": x.von,
                            "bis": x.bis,
                            "Beobachtungen": x.punkte,
                            "Link": x.url,
                        }
                        for x in tr
                    ]
                ),
                hide_index=True,
                width="stretch",
                column_config={"Link": st.column_config.LinkColumn()},
            )


# ---------------------------------------------------------------------------
# Rendite-Preisatlas
# ---------------------------------------------------------------------------


def page_decision() -> None:
    """Entscheidungsdashboard (Roadmap #21): Schnellcheck/Expertenmodus, Kauf-Freigabe, Memorandum."""
    if not ss.prop:
        st.info("Bitte zuerst ein Objekt erfassen oder laden.")
        return
    prop = ss.prop
    kontext = objekt_kontext(ss.pid)
    A = run(prop, ss.ass, ss.lage or None, ss.lage_text, ss.bewertung_manuell, mit_prognose=False, **kontext)
    aufgaben = [t["titel"] for t in db.tasks(ss.pid, offen=True)] if ss.pid else []
    e = entscheidung.entscheiden(A, risiko_punkte(prop, A), kontext.get("weg_auswertung"), aufgaben)
    objekt_kopf(prop, A, "Entscheidung")
    st.page_link(
        SEITEN_OBJ["Analyse"],
        label="Details: Analyse → Entscheidung (Marktwert, Zielpreise, Kaufpreisangebot, Fazit)",
        icon=":material/calculate:",
    )
    modus = st.segmented_control(
        "Ansicht", ["Schnellcheck", "Expertenmodus"], default="Schnellcheck", key="entscheidung_modus"
    )
    melde = {
        entscheidung.FREIGABE: st.success,
        entscheidung.VERHANDELN: st.warning,
        entscheidung.GESPERRT: st.info,
        entscheidung.NEIN: st.error,
    }[e.status]
    melde(f"**{e.titel}**  \n" + "  \n".join(e.begruendung[:6]))
    f, v, m = A.fin, A.verhandlung, A.marktwert
    c = st.columns(3)
    c[0].metric("Angebotspreis", eur(f.kosten.kaufpreis, 0))
    c[1].metric("Abbruchgrenze", eur(v.abbruchgrenze, 0), help=f"bestimmt durch: {v.abbruch_grund}")
    c[2].metric("Erstangebot", eur(v.erstangebot, 0))
    c = st.columns(3)
    c[0].metric("Marktwert Mitte", eur(m.band_mitte, 0) if m.band_mitte is not None else "unbekannt")
    c[1].metric("IST-Bruttorendite", pct(f.bruttorendite))
    c[2].metric("CF nach Steuern / Monat", eur(A.tax.cf_nach_steuern_monat, 0))
    st.caption(f"Datenqualität {pct(e.qualitaet.quote, 0)} · Modell {model_version()}")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Nächste Schritte**")
        schritte = e.naechste_schritte if modus == "Expertenmodus" else e.naechste_schritte[:3]
        for i, x in enumerate(schritte, 1):
            st.markdown(f"{i}. {x}")
        if not schritte:
            st.caption("Keine offenen Schritte.")
    with c2:
        st.markdown("**Größte Risiken**")
        risk = e.risiken if modus == "Expertenmodus" else e.risiken[:3]
        for x in risk:
            st.markdown(f"- ⚠️ {x}")
        if not risk:
            st.caption("Keine automatisch erkannten Risiken – Besichtigung und Unterlagen bleiben nötig.")
    if modus == "Expertenmodus":
        st.markdown("**Harte Ausschlusskriterien**")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Kriterium": k.name,
                        "Ergebnis": "⛔ greift"
                        if k.erfuellt
                        else "✅ nein"
                        if k.erfuellt is False
                        else "❔ nicht prüfbar",
                        "Detail": k.detail,
                    }
                    for k in e.ausschluesse
                ]
            ),
            hide_index=True,
            width="stretch",
        )
        st.caption("Kriterien in config/defaults.json → entscheidung. Unbekannte Werte lösen keinen Ausschluss aus.")
        st.markdown("**Investmentmemorandum**")
        st.dataframe(
            pd.DataFrame([{"Abschnitt": z.abschnitt, "Kennzahl": z.bezeichnung, "Wert": z.text} for z in e.zeilen]),
            hide_index=True,
            width="stretch",
        )
        datenqualitaet_box(prop, A)
    c = st.columns(2)
    name = "".join(ch if ch.isalnum() or ch in "-_ " else "_" for ch in prop.name).strip() or "Objekt"
    c[0].download_button(
        "⬇️ Memorandum (PDF)",
        entscheidung.memorandum_pdf(A, e),
        file_name=f"Memorandum_{name}.pdf",
        mime="application/pdf",
    )
    c[1].download_button(
        "⬇️ Memorandum (Excel)",
        entscheidung.memorandum_excel(A, e),
        file_name=f"Memorandum_{name}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    st.caption(
        "Gleiche Zahlen wie in der Analyse (eine Rechenfunktion). Modellrechnung – keine Anlage-, Steuer- oder "
        "Rechtsberatung. Regler-Szenarien aus der Analyse fließen hier nicht ein; es gelten die erfassten Daten."
    )
    komitee_abschnitt(prop, e)


def komitee_abschnitt(prop: Property, e) -> None:  # noqa: ANN001
    """Roadmap #20: zweite Meinung aus acht Rollen auf Basis derselben Memorandum-Zahlen (Logik in realestate.komitee)."""
    st.divider()
    st.markdown("#### Zweite Meinung: KI-Investment-Komitee")
    st.caption(
        "Acht Rollen (Makler, Investor, Bank, Steuer, Bau, Recht, Standort, Risiko) bewerten das Objekt mit "
        "genau den Zahlen oben. Kostenlos über dein Claude-Abo: Auftrag kopieren, auf claude.ai einfügen, Antwort "
        "hier einfügen. Die Kauf-Freigabe oben bleibt maßgeblich."
    )
    f = komitee.fakten(e, prop.name or "")
    schluessel = f"komitee:{ss.pid}" if ss.pid else None
    with st.expander("1 · Auftrag für claude.ai kopieren"):
        st.code(komitee.prompt(f), language=None)
    antwort = st.text_area("2 · Antwort von Claude einfügen", height=140, key="komitee_antwort")
    c1, c2 = st.columns(2)
    k = None
    if c1.button("Antwort auswerten", type="primary", key="komitee_los"):
        try:
            k = ki.antwort_einlesen(antwort, komitee.KiKomitee)
        except ki.KiFehler as exc:
            st.warning(str(exc))
    if ki.verfuegbar(ss.get("api_key")) and c2.button(
        "Mit eigenem API-Schlüssel anfragen (kostenpflichtig, eine Anfrage)", key="komitee_api"
    ):
        with st.spinner("Komitee berät …"):
            try:
                k = komitee.per_api(f, ss.get("api_key"))
            except ki.KiFehler as exc:
                st.warning(str(exc))
    if k is not None and schluessel:
        db.kv_set(schluessel, json.loads(k.model_dump_json()))
    if k is None and schluessel and db.kv_get(schluessel):
        k = komitee.KiKomitee.model_validate(db.kv_get(schluessel))
        st.caption(
            "Letzte gespeicherte Bewertung (Zahlen können sich seitdem geändert haben – Belege werden neu geprüft)."
        )
    if k is None:
        return
    erg = komitee.auswerten(k, f)
    symbol = {
        komitee.KAUFEN: "✓ kaufen",
        komitee.NACHLASS: "◐ nur mit Nachlass",
        komitee.NICHT: "✗ nicht kaufen",
        komitee.UNKLAR: "? unklar",
    }
    st.markdown(" · ".join(f"**{n}** {symbol[v]}" for v, n in erg.verteilung.items() if n))
    for w in erg.widersprueche:
        st.warning("Widerspruch: " + w)
    for h in erg.hinweise:
        st.caption("ℹ️ " + h)
    if erg.fehlende_rollen:
        st.caption("Ohne Antwort: " + ", ".join(erg.fehlende_rollen))
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Rolle": r.name,
                    "Votum": symbol[r.votum],
                    "Begründung": r.begruendung,
                    "Stärkstes Gegenargument": r.gegenargument,
                    "Belege": "; ".join(r.belege_ok) or "–",
                    "Beleg falsch": "; ".join(r.belege_falsch) or "–",
                    "Offene Fragen": "; ".join(r.offene_fragen) or "–",
                }
                for r in erg.rollen
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    if erg.zusammenfassung:
        st.caption("Zusammenfassung der KI: " + erg.zusammenfassung)


def page_atlas() -> None:
    st.title("Rendite-Preisatlas")
    st.caption(
        "Kaufpreis/m², Miete/m² und Bruttorendite je Standort. Datenbasis: eigene Analysen (Inseratsdaten), "
        "historische Vergleichsobjekte und eigene Recherche/CSV-Import. Werte werden nicht erfunden – leere Felder bleiben leer."
    )
    t_map, t_data = st.tabs(["Karte & Ranking", "Standortdaten pflegen"])
    manual = atlas_mod.enrich(db.atlas())
    auto = []
    for r in db.latest_analyses():
        p = Property.model_validate_json(r["property_json"])
        s = json.loads(r["results_json"])["zusammenfassung"]
        lat, lon = p.lat, p.lon
        if lat is None and p.ort in atlas_mod.ORT_KOORDINATEN:
            lat, lon = atlas_mod.ORT_KOORDINATEN[p.ort]
        typ = "Historisch (nicht verifiziert)" if (p.beschreibung or "").startswith("Historische") else "Eigene Analyse"
        pt = atlas_mod.from_analysis(
            p.name,
            p.ort,
            p.bundesland,
            lat,
            lon,
            s["kaufpreis"],
            s["ist_kaltmiete"],
            p.wohnflaeche,
            p.url or "Inserat",
            r["created"][:10],
            typ,
        )
        pt["bruttorendite"] = pt["bruttorendite_objekt"]
        auto.append(pt)
    with t_map:
        quellen = st.multiselect(
            "Datenquellen",
            ["Eigene Analyse", "Historisch (nicht verifiziert)", "Recherche"],
            default=["Eigene Analyse", "Historisch (nicht verifiziert)", "Recherche"],
        )
        pts = [p for p in auto if p["typ"] in quellen]
        if "Recherche" in quellen:
            pts += [{**m, "typ": m.get("typ") or "Recherche"} for m in manual]
        c1, c2 = st.columns(2)
        bl = c1.multiselect("Bundesland", sorted({p.get("bundesland") for p in pts if p.get("bundesland")}))
        min_y = c2.slider("Mindest-Bruttorendite %", 0.0, 15.0, 0.0, 0.5) / 100
        pts = [p for p in pts if (not bl or p.get("bundesland") in bl) and ((p.get("bruttorendite") or 0) >= min_y)]
        st.plotly_chart(charts.location_map(pts, title="Bruttorendite nach Standort"), width="stretch")
        rk = sorted([p for p in pts if p.get("bruttorendite") is not None], key=lambda p: -p["bruttorendite"])
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Standort/Objekt": p.get("objekt") or p.get("ort"),
                        "Bundesland": p.get("bundesland"),
                        "Kaufpreis €/m²": num(p.get("kaufpreis_qm"), 0),
                        "Miete €/m²": num(p.get("miete_qm")),
                        "Bruttorendite": badge(p["bruttorendite"], "bruttorendite", pct),
                        "Faktor": num(1 / p["bruttorendite"], 1) if p["bruttorendite"] else "–",
                        "Bevölkerung %": num(p.get("bevoelkerung_trend_pct"), 1),
                        "Leerstand %": num(p.get("leerstand_pct"), 1),
                        "Quelle": p.get("typ"),
                        "Stand": p.get("stand"),
                    }
                    for p in rk
                ]
            ),
            hide_index=True,
            width="stretch",
        )
    with t_data:
        st.markdown(
            "Eigene Standortrecherche (z. B. aus Mietspiegel, Gutachterausschuss, Statistikamt). Quelle und Stand angeben."
        )
        df = pd.DataFrame(db.atlas() or [], columns=atlas_mod.ATLAS_FIELDS)
        ed = st.data_editor(df, num_rows="dynamic", width="stretch", hide_index=True, key="atlas_ed")
        c1, c2, c3 = st.columns(3)
        if c1.button("Speichern"):
            rows = [{k: none_if_nan(v) for k, v in r.items()} for _, r in ed.iterrows() if r.get("ort")]
            db.replace_atlas(rows)
            st.success(f"{len(rows)} Standorte gespeichert.")
        c2.download_button("⬇️ CSV-Vorlage/Export", atlas_mod.to_csv(db.atlas()), file_name="preisatlas.csv")
        up = c3.file_uploader("CSV importieren (Semikolon)", type=["csv"])
        if up and st.button("Import ausführen (ersetzt Daten)"):
            rows = atlas_mod.from_csv(up.getvalue().decode("utf-8-sig"))
            db.replace_atlas(rows)
            st.success(f"{len(rows)} Zeilen importiert.")


# ---------------------------------------------------------------------------
# Checklisten, Makler, Bank, Einstellungen
# ---------------------------------------------------------------------------


def page_checklists() -> None:
    st.title("Checklisten")
    if not ss.pid:
        st.info(
            "Checklisten werden je gespeichertem Objekt geführt. Bitte Objekt laden und speichern. "
            "Unten kann die Liste trotzdem angesehen und exportiert werden."
        )
    done = db.checklist(ss.pid) if ss.pid else {}
    prog = checklists.progress(done)
    cols = st.columns(len(prog))
    for col, (phase, (a, b)) in zip(cols, prog.items(), strict=True):
        col.metric(phase.split("·")[1].strip(), f"{a}/{b}")
        col.progress(a / b if b else 0)
    st.page_link(
        SEITEN_OBJ["Prozess & Aufgaben"],
        label="Besichtigungsprotokoll mit Noten und Kosten: Prozess & Aufgaben → Besichtigung",
        icon=":material/home_work:",
    )
    only_high = st.checkbox("Nur wichtige Punkte anzeigen")
    for phase, cats in checklists.CHECKLISTEN.items():
        with st.expander(phase, expanded=False):
            for cat, items in cats.items():
                st.markdown(f"**{cat}**")
                for iid, text, prio, tipp in items:
                    if only_high and prio != "hoch":
                        continue
                    label = ("🔴 " if prio == "hoch" else "") + text
                    val = st.checkbox(
                        label, value=done.get(iid, False), key=f"chk_{iid}", help=tipp or None, disabled=not ss.pid
                    )
                    if ss.pid and val != done.get(iid, False):
                        db.set_check(ss.pid, iid, val)
    st.download_button(
        "⬇️ Checkliste als Markdown",
        checklists.to_markdown(done, f"Checkliste – {ss.prop.name if ss.prop else 'Objekt'}"),
        file_name="checkliste.md",
    )


def page_broker() -> None:
    st.title("Makleranfrage")
    st.caption("Kopierfertiger Text – wird nicht automatisch versendet.")
    objekt = st.text_input("Objekt / Inseratstitel", ss.prop.name if ss.prop else "")
    keys = list(broker.MODULE)
    default = [
        "besichtigung",
        "mieten",
        "hausgeld",
        "wirtschaftsplan",
        "abrechnungen",
        "protokolle",
        "ruecklagen",
        "energie",
    ]
    module = st.multiselect("Bausteine", keys, default=default, format_func=lambda k: broker.MODULE[k][0])
    c1, c2 = st.columns(2)
    ausf = c1.radio("Umfang", ["kurz", "ausführlich"], horizontal=True) == "ausführlich"
    preis = None
    if c2.checkbox("Kaufpreisverhandlung ansprechen") and ss.prop:
        sp = run(ss.prop, ss.ass, mit_prognose=False, **objekt_kontext(ss.pid)).strategie
        val = st.number_input("Preisvorschlag €", 0.0, value=float(sp["erstangebot"] or 0), step=500.0)
        preis = eur(val, 0)
    vorst = None
    if st.checkbox("Persönliche Vorstellung hinzufügen (nur auf Wunsch)"):
        vorst = st.text_area("Vorstellung", "")
    st.code(broker.build_message(objekt, module, ausf, preis, vorst), language=None)


def page_bank() -> None:
    st.title("Bankgespräch")
    st.caption("Haushaltsrechnung, Vermögensaufstellung und Bankangebote werden nur lokal gespeichert.")
    t_haushalt, t_angebote = st.tabs(["Haushalt & Vermögen", "Bankangebote"])
    with t_angebote:
        bankangebote_abschnitt()
    with t_haushalt:
        haushalt_abschnitt()


def haushalt_abschnitt() -> None:
    data = db.kv_get("bank", {"einnahmen": {}, "ausgaben": {}, "aktiva": {}, "passiva": {}})
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Haushaltsrechnung (monatlich)")
        st.markdown("**Einnahmen**")
        for k in household.EINNAHMEN:
            data["einnahmen"][k] = st.number_input(
                k, 0.0, value=float(data["einnahmen"].get(k, 0.0)), step=50.0, key=f"e_{k}"
            )
        st.markdown("**Ausgaben**")
        for k in household.AUSGABEN:
            data["ausgaben"][k] = st.number_input(
                k, 0.0, value=float(data["ausgaben"].get(k, 0.0)), step=25.0, key=f"a_{k}"
            )
    with c2:
        st.subheader("Vermögensaufstellung")
        st.markdown("**Vermögen**")
        for k in household.AKTIVA:
            data["aktiva"][k] = st.number_input(
                k, 0.0, value=float(data["aktiva"].get(k, 0.0)), step=500.0, key=f"v_{k}"
            )
        st.markdown("**Verbindlichkeiten**")
        for k in household.PASSIVA:
            data["passiva"][k] = st.number_input(
                k, 0.0, value=float(data["passiva"].get(k, 0.0)), step=500.0, key=f"p_{k}"
            )
        hs = household.summarize(data["einnahmen"], data["ausgaben"])
        nw = household.net_worth(data["aktiva"], data["passiva"])
        st.metric("Haushaltsüberschuss / Monat", eur(hs["ueberschuss_monat"]))
        st.metric("Nettovermögen", eur(nw["nettovermoegen"], 0))
    if st.button("Speichern", type="primary"):
        db.kv_set("bank", data)
        st.success("Gespeichert (lokal).")
    if ss.prop:
        A = run(ss.prop, ss.ass, mit_prognose=False, **objekt_kontext(ss.pid))
        md = bank_summary(A, hs, nw)
        st.divider()
        st.markdown(md)
        st.download_button("⬇️ Investitionsübersicht (Markdown)", md, file_name=f"Bankuebersicht_{ss.prop.name}.md")


def page_settings() -> None:
    st.title("Einstellungen")
    st.subheader("Persönliches Steuerprofil (nur lokal)")
    p = load_profile()
    c1, c2, c3 = st.columns(3)
    p.veranlagung = c1.selectbox("Veranlagung", ["einzeln", "zusammen"], index=0 if p.veranlagung == "einzeln" else 1)
    p.jahresbrutto = c2.number_input("Jahresbrutto €", 0.0, value=float(p.jahresbrutto or 0), step=1000.0)
    zve_ov = c3.number_input("zvE laut Steuerbescheid € (optional, hat Vorrang)", 0.0, value=p.zve_override, step=500.0)
    p.zve_override = zve_ov or None
    c1, c2, c3 = st.columns(3)
    p.kirchensteuerpflichtig = c1.checkbox("Kirchensteuerpflichtig", p.kirchensteuerpflichtig)
    p.kirchensteuer_satz = c2.selectbox(
        "Kirchensteuersatz",
        [0.08, 0.09],
        index=0 if p.kirchensteuer_satz == 0.08 else 1,
        format_func=lambda x: f"{int(x * 100)} % (BW/BY = 8 %)",
    )
    p.gesetzlich_versichert = c3.checkbox("Gesetzlich versichert", p.gesetzlich_versichert)
    p.grenzsteuersatz_vereinfacht = (
        st.slider("Vereinfachter kombinierter Grenzsteuersatz %", 0.0, 50.0, p.grenzsteuersatz_vereinfacht * 100, 0.5)
        / 100
    )
    p.tarifjahr = st.selectbox("Tarifjahr", [2025, 2026], index=1 if p.tarifjahr >= 2026 else 0)
    zve = zve_schaetzung(p)
    if zve is not None:
        st.info(
            f"Geschätztes zvE: **{eur(zve, 0)}** · Steuer gesamt (ESt+Soli+KiSt): **{eur(gesamtsteuer(zve, p)['gesamt'])}** · "
            f"rechnerischer Grenzsteuersatz: **{pct(grenzsteuersatz(zve, p), 1)}** – Näherung, keine Steuerberatung."
        )
    if st.button("Profil speichern", type="primary"):
        db.kv_set("steuerprofil", p.model_dump())
        ss.ass.tax = p
        st.success("Gespeichert (lokale Datenbank). Wird nicht an Inseratsanbieter übertragen.")
    st.subheader("Grunderwerbsteuer (Modellstand – amtlich verifizieren)")
    st.dataframe(
        pd.DataFrame([{"Bundesland": k, "Satz": pct(v, 1)} for k, v in grest_table().items()]), hide_index=True
    )
    st.caption("Anpassen in config/defaults.json. Dort auch Zielwerte, Ampel-Schwellen und Standardannahmen.")
    st.subheader("KI")
    st.caption(
        "Kostenlos: Auslese und Recherche über dein Claude-Abo auf claude.ai (Auftragstext kopieren, Antwort einfügen). "
        "Nur falls gewünscht: automatischer Weg mit eigenem Anthropic-API-Schlüssel (kostenpflichtig, getrennt vom Abo). "
        "Hier eingegeben gilt der Schlüssel nur für diese Sitzung."
    )
    key = st.text_input("API-Schlüssel (nur Sitzung)", value=ss.get("api_key", ""), type="password")
    ss.api_key = key or None
    st.write("Status: " + ("✅ verfügbar" if ki.verfuegbar(ss.get("api_key")) else "⚪ kein Schlüssel"))
    st.subheader("Live-Abgleich öffentlicher Daten")
    auto = st.checkbox(
        "Standortdaten automatisch abrufen und nach Ablauf erneuern", value=db.kv_get("auto_abgleich", True)
    )
    db.kv_set("auto_abgleich", auto)
    st.caption(
        "Regionalstatistik (regionalstatistik.de, kostenloses Konto): Nutzername + Passwort ODER persönlicher "
        "Token. Gilt nur für diese Sitzung; dauerhaft über Umgebungsvariablen GENESIS_USER/GENESIS_PASSWORD "
        "bzw. GENESIS_TOKEN."
    )
    g1, g2 = st.columns(2)
    ss.genesis_nutzer = g1.text_input("Nutzername / E-Mail", value=ss.get("genesis_nutzer") or "") or None
    ss.genesis_passwort = g2.text_input("Passwort", value=ss.get("genesis_passwort") or "", type="password") or None
    tok = st.text_input(
        "oder persönlicher Token (aus „Webservice-Schnittstelle (API)“ nach Anmeldung)",
        value=ss.get("genesis_token", ""),
        type="password",
        help="Alternativ Umgebungsvariable GENESIS_TOKEN. Tabellen in config/defaults.json → marktdaten.genesis_tabellen.",
    )
    ss.genesis_token = tok or None
    st.subheader("Speichern & Vergleichen")
    autos = st.checkbox(
        "Jedes erfasste Angebot automatisch speichern (für Vergleich)", value=db.kv_get("autosave", True)
    )
    db.kv_set("autosave", autos)
    st.subheader("Aktualität der Rechts- und Steuerparameter")
    d = load_defaults()
    st.dataframe(
        pd.DataFrame(
            [
                {"Parameter": k, "Stand": date.fromisoformat(v).strftime("%d.%m.%Y")}
                for k, v in d.get("parameter_stand", {}).items()
            ]
        ),
        hide_index=True,
    )
    st.caption(
        f"Warnung, wenn älter als {d.get('parameter_max_alter_tage', 180)} Tage. Aktualisierung über einen "
        "Pull Request im Repository (wird regelmäßig automatisch geprüft)."
    )
    daten_abschnitt()


def daten_abschnitt() -> None:
    """Roadmap #22: Sicherung, Restore-Test, Wiederherstellung, Neuberechnung (Logik in realestate.betrieb)."""
    st.subheader("Daten sichern und wiederherstellen")
    ordner = db.path.parent / "sicherungen"
    cfg = betrieb.einstellungen()
    st.caption(
        f"Datenordner: `{db.path.parent}` · Schema-Stand {betrieb.schema_version_von(db.conn)}. Eine Sicherung "
        f"enthält Datenbank und Dokumente. Automatisch alle {cfg.get('auto_sicherung_tage', 7)} Tage, die "
        f"letzten {cfg.get('sicherungen_behalten', 10)} bleiben. Sicherungen enthalten persönliche Daten – "
        "nur an einem geschützten Ort ablegen."
    )
    if st.button("Jetzt sichern", type="primary", key="sicherung_jetzt"):
        z = betrieb.sicherung_erstellen(db.conn, db.path.parent, ordner)
        b = betrieb.sicherung_pruefen(z)
        (st.success if b.ok else st.error)(
            f"Sicherung {z.name} erstellt"
            + (" und geprüft." if b.ok else " – Prüfung fehlgeschlagen: " + "; ".join(b.fehler))
        )
    liste = betrieb.sicherungen(ordner)
    if not liste:
        st.info("Noch keine Sicherung vorhanden.")
    else:
        wahl = st.selectbox("Vorhandene Sicherungen", liste, format_func=lambda p: p.name, key="sicherung_wahl")
        c1, c2, c3 = st.columns(3)
        if c1.button("Prüfen (Restore-Test)", key="sicherung_pruefen"):
            b = betrieb.sicherung_pruefen(wahl)
            if b.ok:
                st.success(
                    f"In Ordnung: {b.zeilen.get('properties', 0)} Objekte, {b.zeilen.get('analyses', 0)} Analysen, "
                    f"{sum(1 for n in b.manifest.get('dateien', {}) if n.startswith('dokumente/'))} Dokumente · "
                    f"App {b.manifest.get('app_version')} vom {b.manifest.get('erstellt', '')[:10]}"
                )
            else:
                st.error("Nicht in Ordnung: " + "; ".join(b.fehler))
        c2.download_button(
            "Herunterladen", wahl.read_bytes(), file_name=wahl.name, mime="application/zip", key="sicherung_dl"
        )
        bestaetigt = c3.checkbox("Ich will den aktuellen Stand ersetzen", key="sicherung_ok")
        if c3.button("Wiederherstellen", disabled=not bestaetigt, key="sicherung_restore"):
            wiederherstellen_aus(wahl)
    hoch = st.file_uploader("Sicherung von einem anderen Rechner einspielen (ZIP)", type=["zip"], key="sicherung_up")
    if hoch is not None and st.button("Hochgeladene Sicherung wiederherstellen", key="sicherung_up_ok"):
        ziel = ordner / betrieb.sicherer_dateiname(hoch.name, "sicherung_import.zip")
        if not ziel.name.startswith("sicherung_"):
            ziel = ordner / f"sicherung_import_{ziel.name}"
        ordner.mkdir(parents=True, exist_ok=True)
        ziel.write_bytes(hoch.getvalue())
        wiederherstellen_aus(ziel)

    st.subheader("Gespeicherte Analysen mit aktuellen Regeln neu rechnen")
    analysen = db.list_analyses()
    if not analysen:
        st.caption("Noch keine gespeicherte Analyse.")
        return
    st.caption(
        "Gespeicherte Analysen bleiben unverändert (Nachweis, worauf eine Entscheidung beruhte). Hier siehst du, "
        f"was die aktuellen Regeln (Modell {model_version()}) mit denselben Eingaben ergeben."
    )
    wahl = st.selectbox(
        "Analyse",
        analysen,
        format_func=lambda a: f"{a['name']} · {a['created'][:10]} · Modell {a['model_version']} · {a['label'] or ''}",
        key="neu_wahl",
    )

    def rechnen(pj: str, aj: str) -> dict:
        return run(Property.model_validate_json(pj), Assumptions.model_validate_json(aj), mit_prognose=False).summary()

    try:
        nb = betrieb.neu_berechnen(wahl, rechnen)
    except (ValueError, KeyError) as exc:
        st.warning(f"Neuberechnung nicht möglich (Datenformat einer alten Version): {exc}")
        return
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Kennzahl": z["kennzahl"],
                    f"gespeichert (Modell {nb.modell_alt})": fmt_kz(z["key"], z["gespeichert"]),
                    f"neu (Modell {nb.modell_neu})": fmt_kz(z["key"], z["neu"]),
                    "Differenz": fmt_kz(z["key"], z["differenz"]),
                }
                for z in nb.zeilen
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    st.caption(
        "Keine Abweichung." if not nb.geaendert else "Abweichungen stammen aus geänderten Regeln oder Parametern."
    )


def fmt_kz(key: str, x: float | None) -> str:
    if x is None:
        return "–"
    if key == "bruttorendite":
        return pct(x)
    if key == "dscr_vor":
        return num(x, 2)
    return eur(x, 0)


def wiederherstellen_aus(zip_pfad: Path) -> None:
    bericht, vorher = betrieb.wiederherstellen(zip_pfad, db.path.parent, db.conn, db.close)
    if not bericht.ok:
        st.error("Nicht wiederhergestellt: " + "; ".join(bericht.fehler))
        return
    get_storage.clear()
    for k in ("prop", "pid", "sicherung_ok"):
        ss.pop(k, None)
    ss.wiederhergestellt = f"Wiederhergestellt aus {zip_pfad.name}. Der vorherige Stand liegt in {vorher.name}."
    st.rerun()


# ---------------------------------------------------------------------------
# Prozess & Aufgaben
# ---------------------------------------------------------------------------


def phase_setzen(pid: int, phase: str) -> int:
    """Setzt die Phase und legt die zugehörigen Aufgaben an (ohne Dubletten)."""
    db.set_status(pid, phase)
    n = 0
    for titel, faellig in prozess.aufgaben_fuer_phase(phase):
        db.add_task(pid, titel, faellig, phase, "phase")
        n += 1
    return n


def weg_laden(pid: int) -> weg.WegDaten:
    raw = db.kv_get(f"weg:{pid}")
    return weg.WegDaten.model_validate(raw) if raw else weg.WegDaten()


def dokumente_abschnitt() -> None:
    """Objekt-Dokumente hochladen und Checklistenpunkten zuordnen (Prozess und Objekt-Workspace)."""
    if not ss.pid:
        st.info("Bitte ein gespeichertes Objekt laden.")
    else:
        items = {
            it["id"]: f"{it['phase']} › {it['text']}" for it in checklists.all_items() if it["phase"].startswith("2")
        }
        up = st.file_uploader("Dokument hochladen (bleibt lokal)", key="doc_up")
        zuordnung = st.selectbox(
            "Checklistenpunkt (wird abgehakt)", ["–"] + list(items), format_func=lambda k: items.get(k, "keiner")
        )
        if up and st.button("Speichern", key="doc_save"):
            aw = dokument_ablegen(ss.pid, up.name, up.getvalue())
            if zuordnung != "–":
                db.set_check(ss.pid, zuordnung, True)
            st.success(f"Gespeichert ({aw.typ}, {len(aw.funde)} Funde – siehe Analyse → Stärken & Risiken).")
        docs = db.documents(ss.pid)
        if docs:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Datei": d["dateiname"],
                            "Checkliste": items.get(d["checklisten_id"], "–"),
                            "hochgeladen": d["hochgeladen"][:16],
                        }
                        for d in docs
                    ]
                ),
                hide_index=True,
                width="stretch",
            )


def weg_tab() -> None:
    if not ss.pid:
        st.info("Bitte ein gespeichertes Objekt laden.")
        return
    w = weg_laden(ss.pid)
    st.caption(
        "Maßnahmen aus Eigentümerversammlungen mit Beschlussstatus und Beleg. Anteil des Objekts = (Kosten − "
        "Entnahme aus der Erhaltungsrücklage) × Anteil laut Verteilungsschlüssel. Fehlende Angaben bleiben unbekannt."
    )
    with st.form("weg_bezug"):
        c = st.columns(4)
        w.mea_objekt = c[0].number_input("MEA des Objekts", 0.0, value=w.mea_objekt, step=1.0) or None
        w.mea_gesamt = c[1].number_input("MEA gesamt", 0.0, value=w.mea_gesamt, step=100.0) or None
        w.einheiten_objekt = c[2].number_input("Einheiten des Objekts", 0, value=w.einheiten_objekt, step=1) or None
        w.einheiten_gesamt = c[3].number_input("Einheiten der WEG", 0, value=w.einheiten_gesamt, step=1) or None
        c = st.columns(3)
        w.flaeche_objekt = c[0].number_input("Fläche Objekt m²", 0.0, value=w.flaeche_objekt, step=1.0) or None
        w.flaeche_gesamt = c[1].number_input("Fläche WEG m²", 0.0, value=w.flaeche_gesamt, step=10.0) or None
        w.ruecklage_gesamt = c[2].number_input(
            "Erhaltungsrücklage der WEG €", 0.0, value=w.ruecklage_gesamt, step=1000.0
        )
        df = pd.DataFrame(
            [json.loads(m.model_dump_json()) for m in w.massnahmen] or [], columns=list(weg.Massnahme.model_fields)
        )
        for col in ("beschluss_datum", "faellig"):
            df[col] = pd.to_datetime(df[col], errors="coerce").dt.date
        df["anteil_individuell"] = pd.to_numeric(df["anteil_individuell"], errors="coerce") * 100
        ed = st.data_editor(
            df,
            num_rows="dynamic",
            hide_index=True,
            width="stretch",
            key="weg_ed",
            column_config={
                "bezeichnung": st.column_config.TextColumn("Maßnahme", required=True),
                "kosten_gesamt": st.column_config.NumberColumn("Kosten gesamt €", format="%.0f"),
                "ruecklage_entnahme": st.column_config.NumberColumn("aus Rücklage €", format="%.0f"),
                "schluessel": st.column_config.SelectboxColumn(
                    "Schlüssel", options=list(weg.SCHLUESSEL), required=True
                ),
                "anteil_individuell": st.column_config.NumberColumn("indiv. Anteil %", format="%.2f"),
                "status": st.column_config.SelectboxColumn("Status", options=weg.STATUS, required=True),
                "beschluss_datum": st.column_config.DateColumn("Beschluss", format="DD.MM.YYYY"),
                "faellig": st.column_config.DateColumn("fällig", format="DD.MM.YYYY"),
                "beleg": st.column_config.TextColumn("Beleg (Protokoll/TOP)"),
                "kaeufer_traegt": st.column_config.CheckboxColumn("Käufer zahlt"),
            },
        )
        if st.form_submit_button("Speichern", type="primary"):
            neu = []
            for _, r in ed.iterrows():
                d = {k: none_if_nan(v) for k, v in r.items()}
                if not d.get("bezeichnung"):
                    continue
                if d.get("anteil_individuell") is not None:
                    d["anteil_individuell"] = d["anteil_individuell"] / 100
                d["schluessel"] = d.get("schluessel") or "MEA"
                d["status"] = d.get("status") or "geplant"
                d["ruecklage_entnahme"] = d.get("ruecklage_entnahme") or 0.0
                d["beleg"] = d.get("beleg") or ""
                neu.append(weg.Massnahme(**d))
            w.massnahmen = neu
            db.kv_set(f"weg:{ss.pid}", json.loads(w.model_dump_json()))
            st.success("Gespeichert.")
    funde = db.kv_get(f"dokfunde:{ss.pid}", []) or []
    vorschlaege = weg.vorschlaege_aus_funden(funde)
    if vorschlaege and st.button(f"{len(vorschlaege)} Maßnahme(n) aus Dokumentfunden übernehmen"):
        w.massnahmen += vorschlaege
        db.kv_set(f"weg:{ss.pid}", json.loads(w.model_dump_json()))
        st.rerun()
    a = weg.auswerten(w, ss.ass.financing.liquiditaetsreserve)
    if a.ergebnisse:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Maßnahme": e.bezeichnung,
                        "Status": e.status,
                        "Kosten": eur(e.kosten_gesamt, 0),
                        "aus Rücklage": eur(e.ruecklage_entnahme, 0),
                        "umzulegen": eur(e.umzulegen, 0),
                        "Anteil": pct(e.anteil) if e.anteil is not None else e.anteil_text,
                        "Betrag Objekt": eur(e.betrag_objekt, 0),
                        "Käufer zahlt": {True: "ja", False: "nein (Verkäufer)", None: "ungeklärt"}[e.kaeufer_traegt],
                        "Beleg": e.beleg[:80],
                    }
                    for e in a.ergebnisse
                ]
            ),
            hide_index=True,
            width="stretch",
        )
        c = st.columns(4)
        c[0].metric("Beschlossen (Anteil Objekt)", eur(a.summe_beschlossen, 0))
        c[1].metric("Geplant/angefochten", eur(a.summe_geplant, 0))
        c[2].metric("Liquiditätsreserve", eur(a.liquiditaetsreserve, 0), help="Seitenleiste der Analyse → Finanzierung")
        c[3].metric(
            "Liquiditätslücke (alles)", eur(a.luecke_gesamt, 0), help=f"nur beschlossen: {eur(a.luecke_beschlossen, 0)}"
        )
        if a.ruecklage_rest is not None:
            st.caption(f"Erhaltungsrücklage nach geplanten Entnahmen: {eur(a.ruecklage_rest, 0)}")
        for h in a.hinweise:
            st.warning(h)


def preisueberwachung_tab() -> None:
    """Roadmap #15: Suchauftrags-Mails, Listen, Preisverlauf, Meldungen (Logik in realestate.beobachtung)."""
    bo = beobachtung
    st.caption(
        "Nur erlaubte Wege: Suchauftrags-E-Mails der Portale (als .eml speichern oder Text kopieren), eigene Listen "
        "(CSV) und gespeicherte Objekte. Das Tool ruft keine Portale automatisch ab und verschickt nichts."
    )
    c1, c2 = st.columns(2)
    dateien = c1.file_uploader(
        "Suchauftrags-Mails oder Listen",
        type=["eml", "txt", "html", "htm", "csv"],
        accept_multiple_files=True,
        key="beob_dateien",
    )
    text = c2.text_area("… oder Text einer Mail/Ergebnisliste einfügen", height=150, key="beob_text")
    k1, k2 = st.columns(2)
    if k1.button("Einlesen und abgleichen", type="primary", key="beob_los"):
        angebote: list[beobachtung.Angebot] = []
        meldungen: list[str] = []
        for f in dateien or []:
            daten = f.getvalue()
            zu_gross = betrieb.dokument_zu_gross(daten)
            if zu_gross:
                meldungen.append(f"{f.name}: {zu_gross}")
                continue
            name = f.name.lower()
            if name.endswith(".csv"):
                a, fehler = bo.aus_csv(dokumente._decode(daten), quelle=f.name)
                angebote += a
                meldungen += [f"{f.name}: {x}" for x in fehler]
            elif name.endswith(".eml"):
                angebote += bo.aus_text(bo.text_aus_email(daten), quelle=f.name)
            elif name.endswith((".html", ".htm")):
                angebote += bo.aus_text(bo.html_mit_links(dokumente._decode(daten)), quelle=f.name)
            else:
                angebote += bo.aus_text(dokumente._decode(daten), quelle=f.name)
        if text.strip():
            angebote += bo.aus_text(text, quelle="eingefügter Text")
        if not angebote:
            st.info("Keine Inseratslinks gefunden. In der Mail müssen Links zu den Exposés stehen.")
        else:
            ereignisse = bo.verarbeiten(db, angebote, suchprofil_laden())
            zaehl = {art: sum(e.art == art for e in ereignisse) for art in (bo.NEU, bo.GESENKT, bo.ERHOEHT, bo.WIEDER)}
            st.success(
                f"{len(angebote)} Angebote gelesen · "
                + " · ".join(f"{n} {art}" for art, n in zaehl.items() if n)
                + (" · keine Änderungen" if not any(zaehl.values()) else "")
            )
            ohne_preis = [a.key for a in angebote if a.preis is None]
            if ohne_preis:
                meldungen.append(f"{len(ohne_preis)} Angebot(e) ohne erkennbaren Preis – bleibt „unbekannt“.")
        for m in meldungen:
            st.caption("ℹ️ " + m)
    if k2.button("Gespeicherte Objekte in die Beobachtung übernehmen", key="beob_objekte"):
        objekte = []
        for p in db.list_properties():
            prop = db.load_property(p["id"])
            if prop and prop.kaufpreis and (prop.url or prop.listing_id):
                objekte.append(
                    bo.Angebot(
                        url=prop.url,
                        key=prop.listing_id or bo.schluessel(prop.url or ""),
                        preis=prop.kaufpreis,
                        titel=prop.name or "",
                        ort=prop.ort,
                        plz=prop.plz,
                        wohnflaeche=prop.wohnflaeche or None,
                        quelle="gespeichertes Objekt",
                        property_id=p["id"],
                    )
                )
        e = bo.verarbeiten(db, objekte)
        st.success(f"{len(objekte)} Objekte übernommen, {sum(x.art != bo.NEU for x in e)} Änderung(en).")

    st.markdown("#### Meldungen")
    neu = db.ereignisse(nur_ungelesen=True)
    alle = db.ereignisse()
    if not alle:
        st.caption("Noch keine Meldungen.")
    else:
        zeige = neu if neu else alle[:30]
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Datum": date.fromisoformat(e["datum"][:10]).strftime("%d.%m.%Y"),
                        "Art": {
                            "neu": "● neu",
                            "Preis gesenkt": "▼ Preis gesenkt",
                            "Preis erhöht": "▲ Preis erhöht",
                            "wieder eingestellt": "↻ wieder eingestellt",
                        }.get(e["art"], e["art"]),
                        "Meldung": e["text"],
                        "Link": e["url"],
                    }
                    for e in zeige
                ]
            ),
            hide_index=True,
            width="stretch",
            column_config={"Link": st.column_config.LinkColumn(display_text="öffnen")},
        )
        st.caption(f"{len(neu)} ungelesen" if neu else "Keine ungelesenen Meldungen – die letzten 30 werden gezeigt.")
        if neu and st.button("Alle als gelesen markieren", key="beob_gelesen"):
            db.ereignisse_gelesen()
            st.rerun()

    st.markdown("#### Preisverlauf")
    je = bo.verlauf_je_angebot(db.preisverlauf())
    if not je:
        st.caption("Noch keine beobachteten Angebote.")
        return
    mehrfach = {k: v for k, v in je.items() if len({z["preis"] for z in v}) > 1}
    st.caption(f"{len(je)} beobachtete Angebote, davon {len(mehrfach)} mit Preisänderung.")
    auswahl = mehrfach or je
    key = st.selectbox(
        "Angebot",
        list(auswahl),
        format_func=lambda k: f"{auswahl[k][-1].get('titel') or k} ({auswahl[k][-1].get('ort') or '–'})",
        key="beob_key",
    )
    v = auswahl[key]
    if len(v) > 1:
        st.plotly_chart(
            charts.line_xy(
                [z["datum"][:10] for z in v], {"Angebotspreis": [z["preis"] for z in v]}, "Preisverlauf", "Datum", "€"
            ),
            width="stretch",
        )
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Datum": date.fromisoformat(z["datum"][:10]).strftime("%d.%m.%Y"),
                    "Preis": eur(z["preis"], 0),
                    "Fläche": f"{num(z['wohnflaeche'], 1)} m²" if z["wohnflaeche"] else "–",
                    "Quelle": z["quelle"],
                }
                for z in v
            ]
        ),
        hide_index=True,
        width="stretch",
    )


def suchprofil_laden() -> prozess.Suchprofil:
    raw = db.kv_get("suchprofil")
    return prozess.Suchprofil.model_validate(raw) if raw else prozess.Suchprofil()


def weiter_links() -> None:
    """Wohin die früheren Reiter von „Prozess & Aufgaben“ gezogen sind – je ein Ort pro Funktion."""
    with st.expander("Weitere Bereiche zum Objekt"):
        c1, c2, c3 = st.columns(3)
        c1.page_link(
            SEITEN_OBJ["Analyse"], label="WEG, Dokumente, Kaufpreisangebot: Analyse", icon=":material/calculate:"
        )
        c2.page_link(SEITEN_OBJ["Bankgespräch"], label="Bankangebote: Bankgespräch", icon=":material/account_balance:")
        c3.page_link(
            SEITEN_OBJ["Portfolio & Bestand"], label="Fristen nach dem Kauf: Portfolio", icon=":material/event:"
        )


def bankangebote_abschnitt() -> None:
    """Bankangebote erfassen und vergleichen (vorher doppelt unter Prozess & Aufgaben)."""
    if not ss.prop:
        st.info("Bitte ein Objekt laden.")
    else:
        fin_now = run(ss.prop, ss.ass, mit_prognose=False).fin
        bedarf = fin_now.darlehen or 0.0
        st.caption(f"Darlehensbedarf laut Analyse: **{eur(bedarf, 0)}** (Kaufpreis + Nebenkosten − Eigenkapital).")
        key = f"angebote:{ss.pid or 'neu'}"
        df = pd.DataFrame(db.kv_get(key, []) or [], columns=list(prozess.Bankangebot.model_fields))
        for c_ in ("sollzins", "effektivzins", "anfangstilgung", "sondertilgung_pct"):
            df[c_] = pd.to_numeric(df[c_], errors="coerce") * 100
        ed = st.data_editor(
            df,
            num_rows="dynamic",
            hide_index=True,
            width="stretch",
            column_config={
                "bank": st.column_config.TextColumn("Bank", required=True),
                "sollzins": st.column_config.NumberColumn("Sollzins %", format="%.2f", required=True),
                "effektivzins": st.column_config.NumberColumn("Effektivzins %", format="%.2f"),
                "anfangstilgung": st.column_config.NumberColumn("Tilgung %", format="%.2f"),
                "zinsbindung_jahre": st.column_config.NumberColumn("Zinsbindung J.", format="%d"),
                "darlehen": st.column_config.NumberColumn("Darlehen € (leer = Bedarf)", format="%.0f"),
                "gebuehren": st.column_config.NumberColumn("Gebühren €", format="%.0f"),
                "sondertilgung_pct": st.column_config.NumberColumn("Sondertilg. %", format="%.1f"),
                "bereitstellungszinsfrei_monate": st.column_config.NumberColumn("bereitst.-frei Mon.", format="%d"),
                "vollfinanzierung_moeglich": st.column_config.CheckboxColumn("Vollfin."),
            },
            key="bank_ed",
        )
        angebote = []
        for _, r in ed.iterrows():
            d = {k: none_if_nan(v) for k, v in r.items()}
            if not d.get("bank") or d.get("sollzins") is None:
                continue
            for c_ in ("sollzins", "effektivzins", "anfangstilgung", "sondertilgung_pct"):
                if d.get(c_) is not None:
                    d[c_] = d[c_] / 100
            d["anfangstilgung"] = d.get("anfangstilgung") or 0.02
            d["zinsbindung_jahre"] = int(d.get("zinsbindung_jahre") or 10)
            d["gebuehren"] = d.get("gebuehren") or 0.0
            angebote.append(prozess.Bankangebot(**d))
        if st.button("Angebote speichern"):
            db.kv_set(key, [json.loads(a.model_dump_json()) for a in angebote])
            st.success("Gespeichert.")
        if angebote and bedarf:
            erg = prozess.angebote_vergleichen(angebote, bedarf)
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Rang": i + 1,
                            "Bank": e["bank"],
                            "deckt Bedarf": "ja" if e["deckt_bedarf"] else "NEIN",
                            "Rate/M": eur(e["rate"]),
                            "Zinsen bis Ende ZB": eur(e["zinsen_zinsbindung"], 0),
                            "Kosten/Jahr": eur(e["kosten_pro_jahr"], 0),
                            "Restschuld Ende ZB": eur(e["restschuld_ende"], 0),
                            "Sollzins": pct(e["sollzins"]),
                            "Effektiv": pct(e["effektivzins"]),
                            "ZB": e["zinsbindung"],
                        }
                        for i, e in enumerate(erg)
                    ]
                ),
                hide_index=True,
                width="stretch",
            )
            best = next((a for a in angebote if a.bank == erg[0]["bank"]), None)
            if best and st.button(f"Bestes Angebot ({best.bank}) in die Analyse übernehmen"):
                ss.ass.financing.sollzins = best.sollzins
                ss.ass.financing.tilgungsmodus = "prozent"
                ss.ass.financing.anfangstilgung = best.anfangstilgung
                ss.ass.financing.zinsbindung_jahre = best.zinsbindung_jahre
                st.success("Übernommen – Analyse rechnet mit diesen Konditionen.")


def kaufpreisangebot_abschnitt() -> None:
    """Schriftliches Angebot mit Vorbehalten und Bindungsfrist – nie automatischer Versand."""
    if not ss.prop:
        st.info("Bitte ein Objekt laden.")
    else:
        sp = run(ss.prop, ss.ass, mit_prognose=False, **objekt_kontext(ss.pid)).strategie
        c1, c2 = st.columns(2)
        preis = c1.number_input(
            "Angebotspreis €", 0.0, value=float(sp["erstangebot"] or 0.0), step=500.0, key="angebot_preis"
        )
        gueltig = c2.date_input("Bindung bis", value=None, format="DD.MM.YYYY", key="angebot_bindung")
        st.caption(
            f"Analyse: Erstangebot {eur(sp['erstangebot'], 0)} · Ziel {eur(sp['ziel'], 0)} · "
            f"Abbruchgrenze {eur(sp['obergrenze'], 0)} (strategisch, keine Marktwertschätzung; Details unter "
            "Analyse → Zielpreise & Verhandlung)"
        )
        vorb = st.multiselect(
            "Vorbehalte", broker.STANDARD_VORBEHALTE, default=broker.STANDARD_VORBEHALTE, key="angebot_vorbehalte"
        )
        begr = st.text_area("Begründung (optional, z. B. Sanierungsbedarf laut Besichtigung)", key="angebot_begr")
        st.code(
            broker.build_offer(
                ss.prop.name, eur(preis, 0), vorb, f"{gueltig:%d.%m.%Y}" if gueltig else None, begr or None
            ),
            language=None,
        )
        st.caption("Wird nicht automatisch versendet.")


def fristen_abschnitt() -> None:
    """Termine nach dem Kauf (Abrechnung, Zinsbindung …) – vorher unter Prozess & Aufgaben."""
    if not ss.prop:
        st.info("Bitte ein Objekt laden.")
    else:
        kd = st.date_input("Kaufdatum / Besitzübergang", value=None, format="DD.MM.YYYY", key="kaufdatum")
        rem = prozess.erinnerungen(ss.prop, kd, ss.ass.financing.zinsbindung_jahre)
        st.dataframe(
            pd.DataFrame([{"Termin": d.strftime("%d.%m.%Y"), "Was": t} for t, d in rem]),
            hide_index=True,
            width="stretch",
        )
        if ss.pid and st.button("Als Aufgaben übernehmen"):
            for t, d in rem:
                db.add_task(ss.pid, t, d.isoformat(), "Bestand", "erinnerung")
            st.success("Übernommen.")


def page_process() -> None:
    st.title("Prozess & Aufgaben")
    st.caption(
        "Vom Suchen bis zum Kauf: Phase je Objekt, automatische Aufgaben mit Fristen, Suchprofil, "
        "Preisüberwachung und Besichtigungsprotokoll."
    )
    t_pipe, t_tasks, t_check, t_preis, t_besicht = st.tabs(
        ["Pipeline", "Aufgaben", "Suchprofil & Schnellcheck", "Preisüberwachung", "Besichtigung"]
    )
    weiter_links()
    props = db.list_properties()
    with t_pipe:
        if not props:
            st.info("Noch keine Objekte gespeichert.")
        else:
            counts = {ph: [p["name"] for p in props if (p["status"] or "Suche/Eingang") == ph] for ph in prozess.PHASEN}
            st.dataframe(
                pd.DataFrame([{"Phase": ph, "Anzahl": len(n), "Objekte": ", ".join(n)} for ph, n in counts.items()]),
                hide_index=True,
                width="stretch",
            )
            st.divider()
            opts = {f"{p['name']} (ID {p['id']})": p for p in props}
            c1, c2, c3 = st.columns([2, 2, 1])
            pick = c1.selectbox("Objekt", list(opts), key="pipe_obj")
            aktuell = opts[pick]["status"] if opts[pick]["status"] in prozess.PHASEN else prozess.PHASEN[0]
            ph = c2.selectbox("Phase", prozess.PHASEN, index=prozess.PHASEN.index(aktuell), key="pipe_phase")
            if c3.button("Phase setzen", type="primary"):
                n = phase_setzen(opts[pick]["id"], ph)
                st.success(f"Phase „{ph}“ gesetzt, {n} Aufgabe(n) angelegt.")
                st.rerun()
    with t_tasks:
        nur_offen = st.checkbox("nur offene", True)
        tasks = db.tasks(offen=True if nur_offen else None)
        heute = date.today().isoformat()
        if not tasks:
            st.info("Keine Aufgaben. Phase eines Objekts setzen oder unten eine Aufgabe anlegen.")
        for t in tasks:
            c1, c2, c3 = st.columns([6, 2, 1])
            faellig = t["faellig"] or ""
            mark = "🔴 " if faellig and faellig < heute and not t["erledigt"] else ("🟠 " if faellig == heute else "")
            c1.markdown(f"{mark}**{t['titel']}** – {t['name'] or 'allgemein'} ({t['phase'] or 'manuell'})")
            c2.caption(f"fällig {date.fromisoformat(faellig):%d.%m.%Y}" if faellig else "ohne Frist")
            done = c3.checkbox("erledigt", bool(t["erledigt"]), key=f"task_{t['id']}")
            if done != bool(t["erledigt"]):
                db.set_task_done(t["id"], done)
                st.rerun()
        with st.form("neue_aufgabe"):
            c1, c2, c3 = st.columns([3, 2, 1])
            titel = c1.text_input("Neue Aufgabe")
            fae = c2.date_input("fällig", value=None, format="DD.MM.YYYY")
            obj = c3.selectbox("Objekt", ["allgemein"] + [f"{p['name']} (ID {p['id']})" for p in props])
            if st.form_submit_button("Anlegen") and titel:
                pid = None if obj == "allgemein" else int(obj.rsplit("ID ", 1)[1].rstrip(")"))
                db.add_task(pid, titel, fae.isoformat() if fae else None)
                st.rerun()
    with t_check:
        prof = suchprofil_laden()
        with st.form("suchprofil"):
            c1, c2, c3 = st.columns(3)
            prof.bundeslaender = c1.multiselect("Bundesländer (leer = alle)", BUNDESLAENDER, default=prof.bundeslaender)
            orte = c2.text_input("Orte (Komma-getrennt, leer = alle)", ", ".join(prof.orte))
            prof.max_kaufpreis = (
                c3.number_input("max. Kaufpreis €", 0.0, value=prof.max_kaufpreis, step=10000.0) or None
            )
            c1, c2, c3, c4 = st.columns(4)
            prof.min_bruttorendite = (
                c1.number_input("min. Bruttorendite %", 0.0, 30.0, prof.min_bruttorendite * 100, 0.5) / 100
            )
            prof.max_faktor = c2.number_input("max. Faktor", 0.0, value=prof.max_faktor, step=0.5) or None
            prof.min_wohnungen = c3.number_input("min. WE", 0, value=prof.min_wohnungen, step=1) or None
            prof.max_wohnungen = c4.number_input("max. WE", 0, value=prof.max_wohnungen, step=1) or None
            c1, c2, c3, c4 = st.columns(4)
            prof.min_baujahr = c1.number_input("Baujahr ab", 0, value=prof.min_baujahr, step=1) or None
            prof.min_vermietungsquote = (
                c2.number_input("min. Vermietung %", 0.0, 100.0, (prof.min_vermietungsquote or 0) * 100, 5.0) / 100
                or None
            )
            prof.min_dscr = c3.number_input("min. DSCR", 0.0, value=prof.min_dscr, step=0.05) or None
            prof.min_cf_nach_steuern = c4.number_input(
                "min. CF nach Steuern €/M", value=prof.min_cf_nach_steuern, step=25.0
            )
            prof.ausschluss_energieklassen = st.multiselect(
                "Energieklassen ausschließen",
                ["A+", "A", "B", "C", "D", "E", "F", "G", "H"],
                default=prof.ausschluss_energieklassen,
            )
            prof.ausschluss_erbbaurecht = st.checkbox("Erbbaurecht ausschließen", prof.ausschluss_erbbaurecht)
            if st.form_submit_button("Suchprofil speichern", type="primary"):
                prof.orte = [o.strip() for o in orte.split(",") if o.strip()]
                db.kv_set("suchprofil", prof.model_dump())
                st.success("Gespeichert.")
        rows = []
        for r in db.latest_analyses():
            pr = Property.model_validate_json(r["property_json"])
            fin_a = run(pr, ss.ass, mit_prognose=False)
            res = prozess.schnellcheck(pr, fin_a.fin, prof, fin_a.tax.cf_nach_steuern_monat)
            rows.append(
                {
                    "Objekt": pr.name,
                    "Urteil": prozess.schnellcheck_urteil(res),
                    "erfüllt": sum(1 for x in res if x.erfuellt),
                    "verfehlt": ", ".join(x.kriterium for x in res if x.erfuellt is False),
                    "unbekannt": ", ".join(x.kriterium for x in res if x.erfuellt is None),
                }
            )
        if rows:
            st.markdown("**Schnellcheck aller gespeicherten Objekte** (gleiche, aktuelle Annahmen)")
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    with t_besicht:
        if not ss.pid:
            st.info("Bitte ein gespeichertes Objekt laden.")
        else:
            raw = db.kv_get(f"besichtigung:{ss.pid}")
            b = prozess.Besichtigung.model_validate(raw) if raw else prozess.Besichtigung()
            st.page_link(
                SEITEN_OBJ["Checklisten"],
                label="Was bei der Besichtigung abfragen: Checklisten",
                icon=":material/checklist:",
            )
            with st.form("besichtigung"):
                c1, c2 = st.columns(2)
                b.datum = c1.date_input("Datum", value=b.datum, format="DD.MM.YYYY")
                b.teilnehmer = c2.text_input("Teilnehmer", b.teilnehmer)
                for key, label in prozess.BESICHTIGUNG_BAUTEILE:
                    v = b.bauteile.get(key, prozess.BauteilBewertung())
                    c1, c2, c3, c4 = st.columns([2, 1, 1, 3])
                    note = c1.select_slider(
                        label,
                        options=[0, 1, 2, 3, 4, 5],
                        value=v.note or 0,
                        format_func=lambda x: "–" if x == 0 else str(x),
                        key=f"b_{key}",
                    )
                    kosten = c2.number_input(
                        "Kosten €", 0.0, value=v.kosten_schaetzung or 0.0, step=500.0, key=f"bk_{key}"
                    )
                    sofort = c3.checkbox("sofort", v.sofort, key=f"bs_{key}")
                    notiz = c4.text_input(
                        "Notiz", v.notiz, key=f"bn_{key}", label_visibility="collapsed", placeholder="Notiz"
                    )
                    b.bauteile[key] = prozess.BauteilBewertung(
                        note=note or None, kosten_schaetzung=kosten or None, sofort=sofort, notiz=notiz
                    )
                b.gesamteindruck = st.text_area("Gesamteindruck", b.gesamteindruck)
                if st.form_submit_button("Protokoll speichern", type="primary"):
                    db.kv_set(f"besichtigung:{ss.pid}", json.loads(b.model_dump_json()))
                    st.success("Gespeichert.")
            ausw = prozess.besichtigung_auswertung(b)
            c = st.columns(4)
            c[0].metric("Ø Note (1–5)", num(ausw["durchschnitt"], 1))
            c[1].metric("Sofort-Kosten", eur(ausw["kosten_sofort"], 0))
            c[2].metric("Kosten gesamt", eur(ausw["kosten_gesamt"], 0))
            c[3].metric("bewertet", f"{ausw['bewertet']}/{ausw['von']}")
            if ausw["kritische_bauteile"]:
                st.warning("Kritisch: " + ", ".join(ausw["kritische_bauteile"]))
            if st.button("In Analyse übernehmen (Gebäudezustand + Sofort-Kosten als Renovierung)"):
                if ausw["gebaeudezustand_punkte"]:
                    ss.bewertung_manuell["Gebäudezustand"] = ausw["gebaeudezustand_punkte"]
                ss.prop.renovierung_sofort = float(ausw["kosten_sofort"])
                autosave("Besichtigung übernommen")
                st.success("Übernommen und gespeichert.")
    with t_preis:
        preisueberwachung_tab()


# ---------------------------------------------------------------------------
# Portfolio & Bestand
# ---------------------------------------------------------------------------


def portfolio_laden() -> portfolio.PortfolioEingaben:
    raw = db.kv_get("portfolio")
    return portfolio.PortfolioEingaben.model_validate(raw) if raw else portfolio.PortfolioEingaben()


def page_portfolio() -> None:
    st.title("Portfolio & Bestand")
    st.caption(
        "Alle Objekte in der Phase „Bestand“ zusammen: Mieten, Darlehen, Liquidität, gemeinsame Steuer, "
        "Klumpenrisiken, Fristen und was ein weiterer Kauf verändert. Jedes Objekt und jedes Darlehen zählt einmal."
    )
    props = db.list_properties()
    bestand_ids = [p["id"] for p in props if p["status"] == "Bestand"]
    objekte = {pid: db.load_property(pid) for pid in bestand_ids}
    objekte = {k: v for k, v in objekte.items() if v is not None}
    e = portfolio_laden()

    with st.expander("Darlehen, Reserve und Kaufdaten erfassen", expanded=not e.darlehen and bool(objekte)):
        st.caption(
            "Ein Darlehen, das mehrere Objekte finanziert, nur **einmal** eintragen und bei „Objekt-IDs“ alle "
            "betroffenen IDs angeben (z. B. „3, 5“). IDs: "
            + (", ".join(f"{p.name} = {pid}" for pid, p in objekte.items()) or "noch keine Objekte im Bestand")
        )
        df = pd.DataFrame(
            [
                {
                    "Kennung": d.id,
                    "Bank": d.bank,
                    "Restschuld €": d.restschuld,
                    "Sollzins %": d.sollzins * 100 if d.sollzins is not None else None,
                    "Rate €/Monat": d.rate_monat,
                    "Zinsbindung bis": d.zinsbindung_bis,
                    "Objekt-IDs": ", ".join(map(str, d.objekte)),
                }
                for d in e.darlehen
            ],
            columns=["Kennung", "Bank", "Restschuld €", "Sollzins %", "Rate €/Monat", "Zinsbindung bis", "Objekt-IDs"],
        )
        with st.form("portfolio_form"):
            ed = st.data_editor(
                df,
                num_rows="dynamic",
                hide_index=True,
                width="stretch",
                column_config={
                    "Restschuld €": st.column_config.NumberColumn(min_value=0.0, format="%.0f"),
                    "Sollzins %": st.column_config.NumberColumn(min_value=0.0, max_value=20.0, format="%.2f"),
                    "Rate €/Monat": st.column_config.NumberColumn(min_value=0.0, format="%.0f"),
                    "Zinsbindung bis": st.column_config.DateColumn(format="DD.MM.YYYY"),
                },
                key="portfolio_darlehen",
            )
            liq = st.number_input(
                "Frei verfügbare Reserve für alle Objekte € (0 = nicht erfasst)",
                min_value=0.0,
                value=float(e.liquiditaet or 0.0),
                step=1000.0,
            )
            kd: dict[str, date] = {}
            if objekte:
                cols = st.columns(min(len(objekte), 4))
                for i, (pid, p) in enumerate(objekte.items()):
                    v = cols[i % len(cols)].date_input(
                        f"Kaufdatum {p.name}", value=e.kaufdaten.get(str(pid)), format="DD.MM.YYYY", key=f"kd_{pid}"
                    )
                    if v:
                        kd[str(pid)] = v
            if st.form_submit_button("Speichern", type="primary"):
                darlehen = portfolio.darlehen_aus_zeilen(ed.to_dict("records"))
                e = portfolio.PortfolioEingaben(darlehen=darlehen, liquiditaet=liq or None, kaufdaten=kd)
                db.kv_set("portfolio", json.loads(e.model_dump_json()))
                st.success("Gespeichert.")
                st.rerun()

    if not objekte:
        st.info(
            "Noch kein Objekt im Bestand. Unter **Prozess & Aufgaben → Pipeline** die Phase „Bestand“ setzen – "
            "dann erscheint das Objekt hier."
        )
    kandidat = None
    if ss.prop and ss.prop.kaufpreis and ss.pid not in objekte:
        kandidat = (ss.pid, ss.prop)
    if not objekte and kandidat is None:
        return
    kw = portfolio.kaufwirkung(objekte, ss.ass, e, kandidat) if kandidat else None
    pf = kw.ohne if kw else portfolio.auswerten(objekte, ss.ass, e)
    s = pf.summen

    if objekte:
        k = st.columns(4)
        k[0].metric("Objekte im Bestand", f"{s['objekte']:.0f}")
        k[1].metric("Miete pro Monat", eur(s["miete_monat"], 0))
        k[2].metric("Restschuld", eur(s["restschuld"], 0), help="Summe aller Darlehen, jedes genau einmal")
        k[3].metric(
            "Beleihung (Kaufpreise)", pct(s["beleihung_kaufpreis"]) if s["beleihung_kaufpreis"] is not None else "–"
        )
        k = st.columns(4)
        k[0].metric("CF vor Steuern / Monat", eur(s["cf_vor_steuern_monat"], 0))
        k[1].metric("Steuerwirkung / Jahr", eur(s["steuerwirkung_jahr"], 0), help="+ = Erstattung, − = Mehrsteuer")
        k[2].metric("CF nach Steuern / Monat", eur(s["cf_nach_steuern_monat"], 0))
        k[3].metric(
            "Reserve reicht für",
            f"{s['reichweite_monate']:.0f} Monate".replace(".", ",")
            if s["reichweite_monate"] is not None
            else ("CF positiv" if (s["cf_nach_steuern_monat"] or 0) >= 0 and s["liquiditaet"] else "–"),
            help="Reserve ÷ negativer Cashflow nach Steuern",
        )
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "ID": o.pid,
                        "Objekt": o.name,
                        "Ort": o.ort,
                        "Kaufpreis": eur(o.kaufpreis, 0),
                        "Miete/Monat": eur(o.miete_monat, 0),
                        "Überschuss vor Kredit/Monat": eur(o.cf_ohne_kredit_monat, 0),
                        "Zinsen/Jahr (anteilig)": eur(o.zinsen_jahr, 0) if o.hat_darlehen else "kein Darlehen",
                        "Steuerergebnis V+V": eur(o.steuerergebnis, 0),
                    }
                    for o in pf.objekte
                ]
            ),
            hide_index=True,
            width="stretch",
        )
        st.caption(
            "Mieten und Kosten aus den Objektdaten, Zinsen aus den erfassten Darlehen (Restschuld × Sollzins, "
            "nach Kaufpreis verteilt). Steuer gemeinsam mit deinem Steuerprofil gerechnet."
        )

        st.markdown("#### Klumpenrisiken")
        if not pf.klumpen:
            st.caption("Erst ab zwei Objekten bzw. zwei Darlehen aussagekräftig.")
        else:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Art": x.art,
                            "Gruppe": x.gruppe,
                            "Anteil": pct(x.anteil, 0),
                            "Bezug": x.basis,
                            "Bewertung": "⚠️ Klumpen" if x.kritisch else "✓ unkritisch",
                        }
                        for x in pf.klumpen
                    ]
                ),
                hide_index=True,
                width="stretch",
            )
            schwelle = portfolio.einstellungen().get("klumpen_schwelle", 0.5)
            st.caption(
                f"Klumpen = mehr als {pct(schwelle, 0)} in einer Gruppe mit mindestens zwei Objekten bzw. Darlehen. "
                "Ohne PLZ wird nach dem eingetragenen Ort gruppiert."
            )

        st.markdown("#### Fristen der nächsten Monate")
        if pf.fristen:
            st.dataframe(
                pd.DataFrame([{"Termin": f"{d:%d.%m.%Y}", "Objekt": o, "Was": w} for d, o, w in pf.fristen]),
                hide_index=True,
                width="stretch",
            )
        else:
            st.caption("Keine Fristen im Zeitfenster – Kaufdaten und Zinsbindung erfassen.")

    if kw:
        st.markdown(f"#### Kaufwirkung: was ändert „{kandidat[1].name}“?")
        felder = [
            ("Objekte", "objekte", lambda x: f"{x:.0f}"),
            ("Miete pro Monat", "miete_monat", lambda x: eur(x, 0)),
            ("Raten pro Monat", "raten_monat", lambda x: eur(x, 0)),
            ("CF vor Steuern / Monat", "cf_vor_steuern_monat", lambda x: eur(x, 0)),
            ("Steuerwirkung / Jahr", "steuerwirkung_jahr", lambda x: eur(x, 0)),
            ("CF nach Steuern / Monat", "cf_nach_steuern_monat", lambda x: eur(x, 0)),
            ("Restschuld", "restschuld", lambda x: eur(x, 0)),
            ("Beleihung (Kaufpreise)", "beleihung_kaufpreis", lambda x: pct(x)),
        ]

        def fmt(f, x):  # noqa: ANN001, ANN202
            return f(x) if x is not None else "–"

        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Kennzahl": n,
                        "Bestand heute": fmt(f, kw.ohne.summen[k]),
                        "mit Kauf": fmt(f, kw.mit.summen[k]),
                        "Veränderung": fmt(f, kw.delta[k]),
                    }
                    for n, k, f in felder
                ]
            ),
            hide_index=True,
            width="stretch",
        )
        neu = [x for x in kw.mit.klumpen if x.kritisch]
        alt = {(x.art, x.gruppe) for x in kw.ohne.klumpen if x.kritisch}
        for x in neu:
            if (x.art, x.gruppe) not in alt:
                st.warning(f"Neuer Klumpen durch den Kauf: {x.art} „{x.gruppe}“ mit {pct(x.anteil, 0)}.")
        st.caption("Der Kandidat wird mit dem Darlehen aus den aktuellen Annahmen gerechnet (Bank offen).")

    for h in pf.hinweise:
        st.caption("ℹ️ " + h)
    for h in [h for h in (kw.mit.hinweise if kw else []) if h not in pf.hinweise]:
        st.caption("ℹ️ Mit Kauf: " + h)

    st.subheader("Fristen nach dem Kauf")
    st.caption("Termine für das aktuell geladene Objekt (Nebenkostenabrechnung, Zinsbindung, Spekulationsfrist …).")
    fristen_abschnitt()


# ---------------------------------------------------------------------------
# Vergleich
# ---------------------------------------------------------------------------


def page_compare() -> None:
    st.title("Objektvergleich")
    st.caption(
        "Alle Objekte werden mit denselben, aktuellen Annahmen neu gerechnet (gleiche Modellbasis). "
        "Szenariomieten werden nie als IST verglichen."
    )
    props = db.list_properties()
    if len(props) < 1:
        st.info("Noch keine Objekte gespeichert – jedes erfasste Angebot wird automatisch gespeichert.")
        return
    opts = {f"{p['name']} (ID {p['id']})": p["id"] for p in props}
    sel = st.multiselect("Objekte", list(opts), default=list(opts)[: min(4, len(opts))])
    if not sel:
        return
    spalten = {}
    items = []
    for name in sel:
        pr = db.load_property(opts[name])
        a = run(pr, ss.ass, mit_prognose=True)
        s_ = a.summary()
        kz = a.projection.get("kennzahlen", {})
        items.append(s_)
        spalten[pr.name] = {
            "Ort": pr.ort or "–",
            "Kaufpreis": eur(s_["kaufpreis"], 0),
            "Erwerbskosten": eur(s_["erwerbskosten"], 0),
            "Wohnungen": s_["wohnungen"],
            "Wohnfläche": qm(s_["wohnflaeche"]),
            "Preis €/m²": eur(a.fin.preis_je_qm, 0),
            "IST-Miete/M": eur(s_["ist_kaltmiete"]),
            "Miete-Status": s_["miete_status"],
            "Miete €/m²": num(a.fin.miete_je_qm),
            "Bruttorendite": badge(s_["bruttorendite"], "bruttorendite", pct),
            "Faktor": num(s_["faktor"], 1),
            "Rate/M": eur(s_["rate"]),
            "CF vor St./M": eur(s_["cf_vor_monat"]),
            "CF nach St./M": badge(s_["cf_nach_monat"], "cf_nach_steuern_monat", eur),
            "DSCR": badge(s_["dscr_vor"], "dscr_vor", num),
            "Break-even-Preis": eur(s_["break_even_preis"], 0),
            "Nettovermögen Ende Prognose": eur(kz.get("nettovermoegen_ende"), 0),
            "Energie": pr.energieklasse or "–",
            "Baujahr": pr.baujahr or "–",
            "Bewertung (1–5)": num(s_["bewertung"], 1),
            "Fazit": s_["fazit"],
        }
    st.dataframe(pd.DataFrame(spalten).astype(str), width="stretch")
    st.plotly_chart(charts.portfolio_scatter(items), width="stretch")


# ---------------------------------------------------------------------------
# Hilfe
# ---------------------------------------------------------------------------


def page_help() -> None:
    hilfe = ROOT / "HILFE.md"
    st.markdown(hilfe.read_text(encoding="utf-8") if hilfe.exists() else "HILFE.md fehlt.")


SEITEN_FUNKTIONEN = {
    "Dashboard": page_dashboard,
    "Objekt erfassen": page_capture,
    "Prozess & Aufgaben": page_process,
    "Makleranfrage": page_broker,
    "Rendite-Preisatlas": page_atlas,
    "Analyse": page_analysis,
    "Entscheidung": page_decision,
    "Vergleich": page_compare,
    "Checklisten": page_checklists,
    "Portfolio & Bestand": page_portfolio,
    "Bankgespräch": page_bank,
    "Einstellungen": page_settings,
    "Hilfe": page_help,
}
SEITEN_OBJ = {
    s.titel: st.Page(
        SEITEN_FUNKTIONEN[s.titel], title=s.titel, icon=s.icon, url_path=s.pfad, default=s.titel == "Dashboard"
    )
    for s in design.seiten()
}
# expanded=True: alle Seiten sichtbar, kein „View more“ (keine versteckten Seiten)
navigation = st.navigation(
    {gruppe: [SEITEN_OBJ[s.titel] for s in liste] for gruppe, liste in design.NAVIGATION.items()}, expanded=True
)
seitenleiste()
navigation.run()
st.divider()
st.caption(
    "Keine Gewähr. Dieses Tool ersetzt keine Rechts-, Steuer- oder Finanzberatung. Steuer- und Rechtsparameter vor Nutzung prüfen."
)
