"""Gemeinsamer Zustand und Bausteine der Oberfläche (Datenbank, Sitzung, Seitenleiste, Hilfsfunktionen).

Aus app.py ausgelagert; Logik und Rechnungen liegen in src/realestate (ohne Streamlit)."""

from __future__ import annotations

import json
import math
import shutil
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from realestate import (
    __version__,
    betrieb,
    broker,
    checklists,
    cockpit,
    datenqualitaet,
    design,
    dokumente,
    finance,
    glossar,
    hochwasser,
    importabgleich,
    kalkulation,
    marktdaten,
    marktwert,
    prozess,
    risiken,
    standort,
    swot,
    weg,
    wegunterlagen,
    zensus,
)
from realestate.config import (
    ROOT,
    default_assumptions,
    model_version,
    setze_eigene_ampel,
)
from realestate.finance import FINANZIERUNGSMODI, analyze
from realestate.formatting import eur, num, pct, qm
from realestate.models import (
    Assumptions,
    Financing,
    Property,
    TaxProfile,
)
from realestate.pfade import daten_ordner
from realestate.pipeline import run
from realestate.scoring import AMPEL_STATUS, ampel
from realestate.storage import Storage


@st.cache_resource
def get_storage(pfad: str) -> Storage:
    """Eine Verbindung je Datenbankdatei – ein geänderter Datenordner (IMMO_DATEN) wird so erkannt."""
    return Storage(pfad)


def aktueller_db_pfad() -> str:
    import realestate.storage as storage_mod

    return str(storage_mod.DEFAULT_DB or daten_ordner() / "immo.sqlite")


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


ss = st.session_state  # Proxy: liefert in jedem Lauf die Sitzung des aktuellen Nutzers


class _AktuelleDatenbank:
    """Leitet jeden Zugriff an die Datenbank des aktuellen Datenordners weiter.

    In app.py wurde ``db`` bei jedem Lauf neu gesetzt. Ein importiertes Modul läuft dagegen nur einmal; ein fest
    gebundenes ``db`` zeigte nach einer Wiederherstellung oder einem anderen Datenordner (IMMO_DATEN) auf die alte
    Datei. ``get_storage`` ist je Pfad zwischengespeichert, der Umweg kostet also nichts."""

    def __getattr__(self, name: str):  # noqa: ANN204
        return getattr(get_storage(aktueller_db_pfad()), name)


db = _AktuelleDatenbank()
SEITEN_OBJ: dict = {}  # Titel → st.Page; app.py füllt es bei jedem Lauf
# „Szenario vergleichen“: der Investmentrechner übernimmt beim nächsten Öffnen das aktuelle Objekt
RECHNER_OBJEKT_LADEN = "rechner_objekt_laden"


AMPEL_KEY = "ampel_grenzwerte"


def ampel_laden() -> None:
    """Eigene Ampel-Grenzwerte aus der lokalen Datenbank übernehmen (bei jedem Lauf – auch nach Wechsel des Ordners)."""
    setze_eigene_ampel(db.kv_get(AMPEL_KEY))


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


EXAMPLES_PATH = ROOT / "data" / "examples.json"


def load_examples() -> list[Property]:
    if not EXAMPLES_PATH.exists():
        return []
    return [Property.model_validate(x) for x in json.loads(EXAMPLES_PATH.read_text(encoding="utf-8"))]


def set_current(prop: Property, pid: int | None = None) -> None:
    ss.prop = prop
    ss.pid = pid
    # anderes Objekt: Erfassung beginnt beim ersten offenen Schritt, alter Import-Hinweis verschwindet
    for k in ("_erf_gespeichert", "erf_schritt", "_erf_schritt_zuletzt", "_import_hinweis"):
        ss.pop(k, None)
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
    """Wert mit Textzeichen der Ampelstufe – für Tabellen (dort wird kein Markdown dargestellt)."""
    stufe = ampel(value, key)
    return fmt(value) if stufe == "grau" else design.zeichen(AMPEL_STATUS[stufe], fmt(value))


def info(kennzahl: str, zusatz: str | None = None) -> str | None:
    """Text für das Info-Symbol (ⓘ) einer Kennzahl: Bedeutung, Formel, Kosten, Einordnung, Grenzen (``glossar``)."""
    text = glossar.hilfe_text(kennzahl)
    if zusatz:
        return f"{zusatz}\n\n{text}" if text else zusatz
    return text


EK_REGLER_MAX_ANTEIL_KAUFPREIS = 1.3  # Regler bis Kaufpreis plus Nebenkosten und Puffer


def fin_modus_waehlen(f: Financing, p: Property | None, a: Assumptions, zusatz: str | None = None) -> None:
    """Finanzierungsmodus wählen; Eigenkapital nur im Modus „individuell“ eingeben, sonst aus dem Rechenkern zeigen.

    Gemeinsamer Baustein für Analyse-Seitenleiste und Erfassungsschritt – beide nutzen dieselbe Rechenstelle
    (``finance.erwerbs_eigenkapital`` über ``analyze``)."""
    modi = list(FINANZIERUNGSMODI)
    f.finanzierungsmodus = st.radio(
        "Eigenkapital festlegen über",
        modi,
        index=modi.index(f.finanzierungsmodus),
        format_func=lambda m: FINANZIERUNGSMODI[m],
        help=info("Finanzierungsmodus", zusatz),
    )
    if f.finanzierungsmodus == "individuell":
        ek_max = max(
            float(round(((p.kaufpreis if p else None) or 0.0) * EK_REGLER_MAX_ANTEIL_KAUFPREIS, -3)),
            f.eigenkapital,
            1000.0,
        )
        f.eigenkapital = st.slider(
            "Eigenkapital €",
            0.0,
            ek_max,
            float(min(f.eigenkapital, ek_max)),
            1000.0,
            format="%.0f",
            help=info("Eigenkapitalbedarf", zusatz),
        )
    elif p is not None:
        ek = analyze(p, a).erwerbseigenkapital
        st.caption(f"Erwerbseigenkapital laut Modus: **{eur(ek, 0)}** (ohne Renovierung und Finanzierungskosten).")


def ampel_label(label: str, value, key: str) -> str:  # noqa: ANN001
    """Kennzahl-Beschriftung mit farbigem Statusicon; der Wert selbst bleibt schlicht."""
    stufe = ampel(value, key)
    return label if stufe == "grau" else design.marke(AMPEL_STATUS[stufe], label)


SEITEN = [s.titel for s in design.seiten()]  # Reihenfolge und Gruppen: realestate/design.py


LOGO, LOGO_ICON = ROOT / "assets" / "logo.svg", ROOT / "assets" / "logo_icon.svg"
LOGO_HELL = ROOT / "assets" / "logo_hell.svg"  # dunkle Schrift für die weiße Seitenleiste im hellen Modus


def seitenleiste(ziel=None, seite: str | None = None) -> None:  # noqa: ANN001 – Streamlit-Container
    """Arbeitsbereich unter der Navigation: aktuelles Objekt, fällige Aufgaben, Meldungen, Stand.

    ``ziel``: vorab reservierter Platz in der Seitenleiste. app.py füllt ihn erst nach der Seite, damit ein im selben
    Lauf geladenes Objekt sofort erscheint (vorher stand nach „Beispiel laden“ noch „Noch kein Objekt geladen“)."""
    with ziel if ziel is not None else st.sidebar:
        if ss.prop:
            with st.container(border=True):
                st.caption("Aktuelles Objekt")
                beispiel = ss.prop.name.startswith(cockpit.BEISPIEL_PRAEFIX)
                st.markdown(
                    f"**{cockpit.kurzname(ss.prop.name)}**" + ("  \n:orange-badge[Beispiel]" if beispiel else "")
                )
                if ss.prop.kaufpreis:
                    st.caption(f"{eur(ss.prop.kaufpreis, 0)} · {ss.prop.ort or 'Ort fehlt'}")
                st.caption(f"gespeichert (ID {ss.pid})" if ss.pid else "noch nicht gespeichert")
                if st.button("Objekt speichern", icon=":material/save:", width="stretch"):
                    save_current()
                    st.success("Gespeichert.")
        # „Objekt erfassen“ steht schon in der Navigation – hier kein zweiter Link (weniger Doppelungen)
        offene = [t for t in db.tasks(offen=True) if t["faellig"] and t["faellig"] <= date.today().isoformat()]
        if offene and seite != "Dashboard":  # im Dashboard stehen die Aufgaben ohnehin oben
            st.page_link(
                SEITEN_OBJ["Prozess & Aufgaben"], label=f"{len(offene)} fällige Aufgabe(n)", icon=":material/alarm:"
            )
        meldungen = len(db.ereignisse(nur_ungelesen=True))
        if meldungen:
            st.page_link(
                SEITEN_OBJ["Prozess & Aufgaben"],
                label=f"{meldungen} neue Preis-Meldung(en)",
                icon=":material/notifications:",
            )
        veraltet = marktdaten.parameter_veraltet()
        if veraltet:
            st.warning("Rechts-/Steuerparameter prüfen: " + ", ".join(veraltet))
        # Einmal hier statt unter jeder Seite
        st.caption(f"App {__version__} · Modell {model_version()}  \nKeine Rechts-, Steuer- oder Finanzberatung.")


def kein_objekt(titel: str) -> None:
    """Leerzustand für Seiten, die ein geladenes Objekt brauchen: Titel, kurze Erklärung, direkt laden."""
    st.title(titel)
    props = db.list_properties()
    with st.container(border=True):
        if not props:
            st.markdown("**Noch kein Objekt gespeichert.**")
            st.page_link(SEITEN_OBJ["Objekt erfassen"], label="Objekt erfassen", icon=":material/add_home:")
            return
        st.markdown("**Welches Objekt?**")
        wahl_spalte, knopf_spalte = st.columns([3, 1], vertical_alignment="bottom")
        optionen = {f"{cockpit.kurzname(p['name'])} (ID {p['id']})": p["id"] for p in props}
        wahl = wahl_spalte.selectbox("Gespeichertes Objekt", list(optionen), key=f"leer_{titel}")
        if knopf_spalte.button("Öffnen", type="primary", width="stretch", key=f"leer_knopf_{titel}"):
            set_current(db.load_property(optionen[wahl]), optionen[wahl])
            st.rerun()
        st.page_link(SEITEN_OBJ["Objekt erfassen"], label="oder neues Objekt erfassen", icon=":material/add_home:")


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


def dok_kennzahlen(pid: int | None) -> dict:
    """Aus hochgeladenen Unterlagen gelesene Kennzahlen des Objekts (Rücklage, Grundbuch …); leer ohne Objekt."""
    return (db.kv_get(f"dokkennzahlen:{pid}", {}) or {}) if pid else {}


def dokument_ablegen(pid: int, name: str, daten: bytes, typ: str | None = None) -> dokumente.DokumentAuswertung:
    """Speichert die Datei lokal, wertet sie aus und hängt die Funde an das Objekt."""
    sicher = betrieb.sicherer_dateiname(name)
    zu_gross = betrieb.dokument_zu_gross(daten)
    if zu_gross:
        return dokumente.DokumentAuswertung(sicher, "Sonstiges", 0, hinweise=[zu_gross])
    ziel = daten_ordner() / "dokumente" / str(pid)
    ziel.mkdir(parents=True, exist_ok=True)
    (ziel / sicher).write_bytes(daten)
    aw = unterlage_auswerten(pid, sicher, daten, typ)
    db.add_document(pid, sicher, str(ziel / sicher), typ or aw.typ, None)
    return aw


def unterlage_auswerten(pid: int, sicher: str, daten: bytes, typ: str | None = None) -> dokumente.DokumentAuswertung:
    """Eine abgelegte Unterlage auswerten: Funde und Kennzahlen speichern, Belegtes ins Objekt übernehmen
    (nur Lücken füllen, Abweichungen als Hinweis). Auch für „Unterlagen neu auswerten“."""
    try:
        text = dokumente.text_aus_datei(sicher, daten)
        aw = dokumente.auswerten(sicher, daten, text=text)  # Datei mit: Seiten-Scan-Prüfung, Tabellen
    except dokumente.DokumentFehler as exc:
        return dokumente.DokumentAuswertung(sicher, "Sonstiges", 0, hinweise=[str(exc)])
    if typ:
        aw.typ = typ  # vom Nutzer korrigierter Typ hat Vorrang
    alle = db.kv_get(f"dokfunde:{pid}", []) or []
    alle = [f for f in alle if f.get("datei") != sicher]
    alle += [dict(f.__dict__, datei=sicher, typ=aw.typ) for f in aw.funde]
    db.kv_set(f"dokfunde:{pid}", alle)
    kz = db.kv_get(f"dokkennzahlen:{pid}", {}) or {}
    kz = wegunterlagen.zusammenfuehren(kz, aw.kennzahlen)  # jüngster Rücklagenstand, größte Angaben
    db.kv_set(f"dokkennzahlen:{pid}", kz)
    if pid == ss.get("pid") and ss.get("prop") is not None:
        angepasst, meldungen = importabgleich.unterlage_anwenden(
            ss.prop, aw.typ, text, sicher, aw.kennzahlen, dokumente.MIN_TEXT
        )
        if angepasst is not ss.prop:
            set_current(angepasst, pid)
            save_current()
        aw.hinweise = meldungen + aw.hinweise
    return aw


def tabelle_typ(d: dict, typen: list[str]) -> str:
    return d.get("typ") if d.get("typ") in typen else "Sonstiges"


def unterlagen_neu_auswerten(pid: int) -> list[str]:
    """Alle gespeicherten Unterlagen des Objekts erneut auswerten (z. B. nach einem Update mit besserer Erkennung).
    Gespeicherte Werte werden nie überschrieben; Rückgabe: Meldungen je Datei."""
    meldungen: list[str] = []
    manuell = set(db.kv_get(f"doktyp_manuell:{pid}", []) or [])
    for d in db.documents(pid):
        pfad = objekt_datei(pid, d)
        if pfad is None or dokumente.ist_bild(d["dateiname"]):
            continue
        # von Hand korrigierter Typ bleibt; sonst gilt die (ggf. verbesserte) automatische Erkennung
        aw = unterlage_auswerten(
            pid, d["dateiname"], pfad.read_bytes(), d.get("typ") if d["dateiname"] in manuell else None
        )
        if aw.typ not in (d.get("typ"), "Sonstiges") and d["dateiname"] not in manuell:
            db.set_document_type(d["id"], aw.typ)
            meldungen.append(f"{d['dateiname']}: jetzt als {aw.typ} erkannt (vorher {d.get('typ') or 'unbekannt'})")
        meldungen += [f"{d['dateiname']}: {h}" for h in aw.hinweise]
    return meldungen


def zensus_punkt(prop: Property) -> tuple[float, float, bool] | None:
    """(lat, lon, genau) aus eigenen Koordinaten oder dem Live-Abgleich; genau = Hausnummer/Koordinaten."""
    if prop.lat is not None and prop.lon is not None:
        return prop.lat, prop.lon, True
    if not (prop.adresse or prop.ort):
        return None
    roh = db.marktdaten_get(marktdaten.cache_key(prop.adresse, prop.plz, prop.ort, prop.lat, prop.lon))
    g = (json.loads(roh).get("gemeinde") or {}) if roh else {}
    if g.get("lat") is None:
        return None
    return g["lat"], g["lon"], g.get("genauigkeit") in ("adresse", "koordinaten")


def zensus_lage(prop: Property) -> dict | None:
    """Zensus-2022-Kennzahlen um das Objekt (lokal, gecacht); None, wenn Daten oder Punkt fehlen."""
    if not any(zensus.vorhanden(daten_ordner()).values()):
        return None
    punkt = zensus_punkt(prop)
    if punkt is None:
        return None
    lat, lon, genau = punkt
    key = f"zensus:{lat:.4f},{lon:.4f}:{int(genau)}:{'+'.join(k for k, v in zensus.vorhanden(daten_ordner()).items() if v)}"
    hit = db.kv_get(key)
    if hit is None:
        try:
            hit = zensus.lagedaten(lat, lon, daten_ordner(), mit_mikro=genau).als_dict()
        except (OSError, ValueError, KeyError, StopIteration) as exc:
            st.warning(f"Zensus-Daten nicht lesbar ({type(exc).__name__}) – unter Lage neu laden.")
            return None
        db.kv_set(key, hit)
    return hit


def zensus_laden_knopf(key: str) -> None:
    """Einmaliger Download der Zensus-Gitterdaten (Destatis, ca. 26 MB); Netzfehler brechen nichts ab."""
    if all(zensus.vorhanden(daten_ordner()).values()):
        return
    if st.button(
        "Zensus-2022-Daten laden (kostenlos, amtlich, ca. 26 MB, einmalig)", key=key, icon=":material/download:"
    ):
        with st.spinner("Lade Zensus-Gitterdaten vom Statistischen Bundesamt …"):
            try:
                for m in zensus.herunterladen(daten_ordner()):
                    st.success(m)
            except Exception as exc:  # noqa: BLE001 – Netzfehler verständlich melden, App läuft weiter
                st.warning(marktdaten.netzfehler_text("Zensus-Daten", exc))
                return
        st.rerun()


def objekt_loeschen(pid: int) -> None:
    """Objekt endgültig löschen: Datenbank-Einträge und abgelegte Dokumente (nur im Datenordner)."""
    db.delete_property(pid)
    ordner = (daten_ordner() / "dokumente" / str(int(pid))).resolve()
    if ordner.is_dir() and ordner.is_relative_to(daten_ordner().resolve()):
        shutil.rmtree(ordner, ignore_errors=True)
    if ss.pid == pid:
        ss.prop, ss.pid = None, None


def gespeicherte_objekte() -> list[tuple[int, Property]]:
    """Alle gespeicherten Objekte (unlesbare Einträge übersprungen) – Grundlage der Duplikatprüfung."""
    out = []
    for r in db.list_properties():
        try:
            out.append((int(r["id"]), Property.model_validate_json(r["property_json"])))
        except ValueError:
            continue
    return out


def schon_gespeichert(prop: Property, eigene_id: int | None = None) -> int | None:
    """ID des gespeicherten Objekts, das sicher dasselbe ist (Inserats-ID, Link, Adresse + Wohnfläche)."""
    treffer = cockpit.sicheres_duplikat(prop, gespeicherte_objekte(), eigene_id)
    return treffer[0] if treffer else None


def loeschen_knopf(pid: int, name: str, key: str, breit: bool = False) -> None:
    """Gut sichtbarer Knopf „Löschen“ für ein Objekt; löscht erst nach Bestätigung."""
    with st.popover("Löschen", icon=":material/delete:", width="stretch" if breit else "content"):
        st.markdown(f"**{name}** (ID {pid}) endgültig löschen?")
        st.caption("Mit Analysen, Aufgaben, Notizen und hochgeladenen Unterlagen. Rückgängig nur über eine Sicherung.")
        sicher = st.checkbox("Ja, endgültig löschen", key=f"{key}_ok_{pid}")
        if st.button("Objekt löschen", key=f"{key}_knopf_{pid}", type="primary", disabled=not sicher):
            objekt_loeschen(pid)
            ss["_loesch_meldung"] = f"„{name}“ gelöscht."
            st.rerun()


def loesch_meldung_zeigen() -> None:
    """Bestätigung nach dem Löschen auf der Seite zeigen, auf der gelöscht wurde."""
    text = ss.pop("_loesch_meldung", None)
    if text:
        st.success(text, icon=":material/delete:")


def loeschen_ui(objekte: dict[str, int], key: str) -> None:
    """Auswahl + Bestätigung, damit nichts versehentlich verschwindet."""
    wahl = st.multiselect("Objekte zum Löschen", list(objekte), key=f"{key}_wahl", placeholder="Bitte auswählen")
    sicher = st.checkbox("Ja, endgültig löschen – mit Analysen, Aufgaben und hochgeladenen Unterlagen", key=f"{key}_ok")
    if st.button("Ausgewählte Objekte löschen", key=f"{key}_knopf", disabled=not (wahl and sicher)):
        for name in wahl:
            objekt_loeschen(objekte[name])
        ss["_loesch_meldung"] = f"{len(wahl)} Objekt(e) gelöscht."
        st.rerun()


def gespeicherter_abgleich(prop: Property) -> dict | None:
    """Zuletzt gespeicherter Live-Abgleich des Objekts (ohne neuen Netzabruf)."""
    if not (prop.adresse or prop.ort or prop.lat is not None):
        return None
    roh = db.marktdaten_get(marktdaten.cache_key(prop.adresse, prop.plz, prop.ort, prop.lat, prop.lon))
    return json.loads(roh) if roh else None


def hochwasser_stufe(prop: Property) -> str | None:
    """Hochwasser-Stufe aus dem gespeicherten Live-Abgleich (kein Netzabruf); None = nicht abgefragt."""
    try:
        return hochwasser.stufe_aus_abgleich((gespeicherter_abgleich(prop) or {}).get("hochwasser"))
    except (ValueError, KeyError, TypeError):
        return None


def risiko_punkte(prop: Property, A, pid: int | None = -1) -> list:  # noqa: ANN001
    """Stärken & Risiken aus allen gespeicherten Quellen – gleiche Grundlage für Analyse, Entscheidung, Vergleich.

    ``pid`` = gespeichertes Objekt (Standard: aktuelles Objekt der Sitzung)."""
    pid = ss.pid if pid == -1 else pid
    abg = gespeicherter_abgleich(prop)
    besicht = None
    if pid and db.kv_get(f"besichtigung:{pid}"):
        besicht = prozess.besichtigung_auswertung(prozess.Besichtigung.model_validate(db.kv_get(f"besichtigung:{pid}")))
    funde = db.kv_get(f"dokfunde:{pid}", []) if pid else []
    rech = (recherche_laden(prop) or {}).get("daten")
    weg_a = weg.auswerten(weg_laden(pid), ss.ass.financing.liquiditaetsreserve) if pid else None
    kz = dok_kennzahlen(pid)
    return risiken.bewerten(prop, A.fin, A.tax, abg, funde, besicht, rech, weg_a, kz or None)


def lage_punkte(prop: Property, pid: int | None) -> float | None:
    """Standort-Gesamtscore (0–100) aus gespeicherten Daten; ohne Gesamtscore der Durchschnitt der Teilscores."""
    e = standort.StandortEingaben.model_validate(db.kv_get(f"standort:{pid}") or {}) if pid else None
    rech = recherche_laden(prop) or {}
    daten = {**rech.get("daten", {}), "abgerufen": rech.get("abgerufen")} if rech else None
    s = standort.bewerten(prop, gespeicherter_abgleich(prop), daten, e or standort.StandortEingaben())
    if s.gesamt is not None:
        return s.gesamt
    teile = [t.score for t in (s.makro, s.mikro, s.zukunft) if t.score is not None]
    return sum(teile) / len(teile) if teile else None


def titelbild(pid: int, prop: Property | None = None) -> Path | None:
    """Titelbild der Objektkarte: eigene Wahl, sonst ein passendes Foto (keine fremden Grundrisse)."""
    docs = {d["dateiname"]: d for d in db.documents(pid) if objekt_datei(pid, d) is not None}
    prop = prop or db.load_property(pid)
    eigene = dokumente.wohnungsnummern([u.bezeichnung for u in prop.units]) if prop else set()
    name = dokumente.titelbild_waehlen(list(docs), eigene, db.kv_get(f"titelbild:{pid}"))
    return objekt_datei(pid, docs[name]) if name else None


def objekte_mit_karten() -> list[tuple[int, Property, cockpit.Akte, cockpit.Karte]]:
    """Alle gespeicherten Objekte mit Akte und Kennzahlen (aktuelle Annahmen). Preisänderungen werden protokolliert."""
    out = []
    for r in db.list_properties():
        prop = Property.model_validate_json(r["property_json"])
        akte = cockpit.akte_laden(db, r["id"])
        if cockpit.preis_erfassen(akte, prop.kaufpreis, notiz="automatisch erkannt" if akte.preise else "erster Preis"):
            cockpit.akte_speichern(db, r["id"], akte)
        try:
            fin = finance.analyze(prop, ss.ass)
        except (ValueError, ZeroDivisionError):  # einzelnes fehlerhaftes Objekt nicht die ganze Seite abbrechen lassen
            continue
        out.append((r["id"], prop, akte, cockpit.karte(r["id"], r["status"], prop, fin, akte)))
    return out


def beispieldaten_knopf(key: str) -> None:
    """Fiktive, eindeutig gekennzeichnete Beispieldaten anlegen."""
    if st.button("Beispieldaten laden (fiktiv, gekennzeichnet)", key=key, icon=":material/science:"):
        n = cockpit.beispieldaten_laden(db)
        st.toast(f"{n} Beispielobjekte angelegt – Namen beginnen mit „{cockpit.BEISPIEL_PRAEFIX.strip()}“.")
        st.rerun()


def staerken_risiken_tab(prop: Property, A) -> None:  # noqa: ANN001
    pts = risiko_punkte(prop, A)
    funde = db.kv_get(f"dokfunde:{ss.pid}", []) if ss.pid else []
    z = risiken.zusammenfassung(pts)
    c = st.columns(4)
    c[0].metric(design.marke(design.OK, "Stärken"), z[risiken.GUT])
    c[1].metric(design.marke(design.WARNUNG, "Risiken"), z[risiken.SCHLECHT])
    c[2].metric(design.marke(design.NEUTRAL, "neutral"), z[risiken.NEUTRAL])
    c[3].metric(design.marke(design.OFFEN, "offen/unbekannt"), z[risiken.UNBEKANNT])
    nur = st.multiselect(
        "Anzeigen",
        ["gut", "schlecht", "neutral", "unbekannt"],
        default=["gut", "schlecht", "unbekannt"],
        format_func=lambda b: design.zeichen(risiken.ANZEIGE[b], b),
        placeholder="Bitte auswählen",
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
                st.markdown(design.marke(risiken.ANZEIGE[x.bewertung], x.text))
                st.caption(f"Quelle: {x.quelle}")
    swot_abschnitt(prop, A, pts)
    if not funde:
        st.caption(
            "Tipp: WEG-Protokolle, Wirtschaftsplan und Abrechnungen unter „Objekt erfassen → Link & Dateien“ hochladen – "
            "sie werden automatisch auf Sonderumlagen, Sanierungen, Rechtsstreit, Rückstände usw. geprüft."
        )
    st.caption("Faustwerte (Lebensdauer, Rücklage, Hausgeld) in config/defaults.json → risiko. Keine Begutachtung.")


def swot_abschnitt(prop: Property, A, pts: list) -> None:  # noqa: ANN001
    """SWOT aus denselben Punkten (Stärken & Risiken) plus Chancen und Risiken aus Miete, Marktwert und Zins."""
    s = swot.erstellen(pts, prop, A.fin, ss.ass, (A.projection or {}).get("kennzahlen"), A.marktwert)
    with st.expander("SWOT-Übersicht (Stärken, Schwächen, Chancen, Risiken)", icon=":material/grid_view:"):
        spalten = st.columns(4)
        for spalte, (titel, eintraege) in zip(
            spalten,
            [
                ("Stärken", s.staerken),
                ("Schwächen", s.schwaechen),
                ("Chancen", s.chancen),
                ("Risiken", s.risiken),
            ],
            strict=True,
        ):
            with spalte:
                st.markdown(f"**{titel}**")
                if eintraege:
                    for e in eintraege:
                        st.text(f"• {e}")  # Texte teils aus Dokumenten (untrusted): als reiner Text
                else:
                    st.caption("keine")
        if s.offen:
            st.caption(f"{len(s.offen)} Punkte offen – fehlende Angaben zählen weder als Schwäche noch als Risiko.")
        st.caption("Zusammenfassung ohne Gewichtung – viele Stärken sind keine Kaufempfehlung.")


def objekt_kopf(prop: Property, A, bereich: str) -> None:  # noqa: ANN001
    """Kopfbereich des Objekt-Workspace (Roadmap #23): Objekt, Adresse, Preis, Datenqualität.

    Nur native Elemente – Inseratsdaten (Name, Adresse) nie als HTML."""
    q = datenqualitaet.bewerten(prop, A.fin, dok_kennzahlen(ss.pid))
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
        "mea_quote": weg.mea_quote(weg_laden(pid)),
        "hochwasser_stufe": hochwasser_stufe(ss.prop) if ss.prop else None,
    }


def marktwert_laden(pid: int | None) -> marktwert.MarktwertEingaben:
    raw = db.kv_get(f"marktwert:{pid}") if pid else None
    return marktwert.MarktwertEingaben.model_validate(raw) if raw else marktwert.MarktwertEingaben()


def datenqualitaet_box(prop: Property, A) -> None:  # noqa: ANN001
    """Datenqualität (Roadmap #8): Pflichtfelder mit Belegstatus, Konflikte, kritische Lücken."""
    q = datenqualitaet.bewerten(prop, A.fin, dok_kennzahlen(ss.pid))
    titel = (
        design.marke(design.OK, "entscheidungsreif")
        if q.entscheidungsreif
        else design.marke(design.WARNUNG, f"{len(q.kritische_luecken)} kritische Lücke(n)")
    )
    with st.expander(
        f"Datenqualität {pct(q.quote, 0)} · {titel}" + (f" · {len(q.konflikte)} Konflikt(e)" if q.konflikte else ""),
        expanded=not q.entscheidungsreif,
    ):
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "": design.zeichen(datenqualitaet.ANZEIGE[f.status]),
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
            st.caption(":material/info: " + h)
        st.caption(
            "✓ belegt · ~ angenommen (bestätigen lassen) · ✗ fehlt · ! widersprüchlich. "
            "Kritische Felder zählen doppelt; ohne sie keine belastbare Kaufentscheidung."
        )


def recherche_key(prop: Property) -> str:
    return "recherche:" + marktdaten.cache_key(None, prop.plz, prop.ort, None, None)


def recherche_laden(prop: Property) -> dict | None:
    return db.kv_get(recherche_key(prop))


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
            typen = dokumente.typ_auswahl()
            tabelle = pd.DataFrame(
                [
                    {
                        "Datei": d["dateiname"],
                        "Typ": tabelle_typ(d, typen),
                        "Checkliste": items.get(d["checklisten_id"], "–"),
                        "hochgeladen": d["hochgeladen"][:16],
                    }
                    for d in docs
                ]
            )
            st.caption(
                "Typ falsch erkannt (z. B. Jahresabrechnung als Protokoll)? In der Spalte **Typ** korrigieren – "
                "die Pflichtunterlagen zählen dann richtig."
            )
            neu = st.data_editor(
                tabelle,
                hide_index=True,
                width="stretch",
                disabled=["Datei", "Checkliste", "hochgeladen"],
                column_config={"Typ": st.column_config.SelectboxColumn("Typ", options=typen, required=True)},
                key=f"doc_typen_{ss.pid}",
            )
            geaendert = [(d, t) for d, t in zip(docs, neu["Typ"], strict=True) if t != tabelle_typ(d, typen)]
            manuell = set(db.kv_get(f"doktyp_manuell:{ss.pid}", []) or [])
            for d, t in geaendert:
                db.set_document_type(d["id"], t)
                manuell.add(d["dateiname"])
            if geaendert:
                db.kv_set(f"doktyp_manuell:{ss.pid}", sorted(manuell))
            if geaendert:
                st.rerun()
            if st.button("Unterlagen neu auswerten", icon=":material/refresh:", key="doc_neu"):
                meldungen = unterlagen_neu_auswerten(ss.pid)
                st.success(
                    f"{len(docs)} Unterlagen neu ausgewertet – nur Lücken ergänzt, eigene Werte bleiben.",
                    icon=":material/check:",
                )
                for m in meldungen:
                    st.info(m, icon=":material/info:")
            bilder_abschnitt(docs)
            kalkulation_abschnitt(docs)


MAX_VORSCHAU = 12  # Bilder je Objekt in der Vorschau (große Ordner sonst unübersichtlich und langsam)


def objekt_datei(pid: int, d: dict) -> Path | None:
    """Pfad einer abgelegten Unterlage – nur innerhalb des Dokumentordners dieses Objekts."""
    ordner = (daten_ordner() / "dokumente" / str(int(pid))).resolve()
    pfad = Path(d["pfad"]).resolve()
    return pfad if pfad.is_file() and pfad.is_relative_to(ordner) else None


def bilder_abschnitt(docs: list[dict]) -> None:
    """Grundrisse und Fotos des Objekts als Vorschau."""
    bilder = [d for d in docs if dokumente.ist_bild(d["dateiname"])]
    if not bilder:
        return
    st.markdown(f"#### Bilder und Grundrisse ({len(bilder)})")
    zeigbar = [
        (d, p)
        for d in bilder
        if d["dateiname"].rsplit(".", 1)[-1].lower() in dokumente.VORSCHAU_ENDUNGEN
        and (p := objekt_datei(ss.pid, d)) is not None
    ]
    if zeigbar:
        optionen = ["automatisch"] + [d["dateiname"] for d, _ in zeigbar]
        alt = db.kv_get(f"titelbild:{ss.pid}") or "automatisch"
        wahl = st.selectbox(
            "Titelbild der Objektkarte",
            optionen,
            index=optionen.index(alt) if alt in optionen else 0,
            key=f"titelbild_{ss.pid}",
            help="Automatisch nimmt das Tool ein Foto und nie einen Grundriss einer anderen Wohnung. "
            "Passt es nicht, hier selbst wählen.",
        )
        if wahl != alt:
            db.kv_set(f"titelbild:{ss.pid}", None if wahl == "automatisch" else wahl)
    spalten = st.columns(3)
    for i, (d, p) in enumerate(zeigbar[:MAX_VORSCHAU]):
        spalten[i % 3].image(str(p), caption=d["dateiname"], width="stretch")
    rest = [d["dateiname"] for d in bilder if d not in [z[0] for z in zeigbar[:MAX_VORSCHAU]]]
    if rest:
        st.caption(
            f"Ohne Vorschau (Format wie HEIC/TIFF, Datei fehlt oder mehr als {MAX_VORSCHAU} Bilder): " + ", ".join(rest)
        )


def kalkulation_abschnitt(docs: list[dict]) -> None:
    """Eigene Excel-Kalkulation neben die Rechnung des Tools stellen – nichts wird übernommen."""
    tabellen = [d for d in docs if d["dateiname"].lower().endswith(".xlsx")]
    if not tabellen or not ss.prop:
        return
    st.markdown("#### Vergleich mit deiner Kalkulation")
    st.caption(
        "Die Werte aus deiner Tabelle werden **nicht übernommen** – nur angezeigt, damit Unterschiede auffallen "
        "(Tippfehler, alte Exposé-Werte, andere Annahmen). Gelesen wird die erste Zahl rechts neben einer bekannten "
        "Bezeichnung."
    )
    namen = {d["dateiname"]: d for d in tabellen}
    datei = st.selectbox("Tabelle", list(namen), key="kalk_datei") if len(namen) > 1 else next(iter(namen))
    pfad = objekt_datei(ss.pid, namen[datei])
    if pfad is None:
        st.info(f"{datei}: Datei nicht mehr im Datenordner.")
        return
    try:
        blaetter = kalkulation.blaetter(pfad.read_bytes())
    except Exception as exc:  # noqa: BLE001 – defekte/fremde Datei darf die Seite nicht abbrechen
        st.info(f"{datei} ließ sich nicht lesen ({type(exc).__name__}).")
        return
    if not blaetter:
        st.info(f"In {datei} keine bekannten Bezeichnungen gefunden (z. B. Kaufpreis, Kaltmiete, Zins, Tilgung).")
        return
    blatt = (
        st.selectbox("Tabellenblatt", list(blaetter), key="kalk_blatt") if len(blaetter) > 1 else next(iter(blaetter))
    )
    A = run(ss.prop, ss.ass, mit_prognose=False, **objekt_kontext(ss.pid))
    zeilen = kalkulation.vergleichen(blaetter[blatt], kalkulation.tool_werte(ss.prop, ss.ass, A))

    def f(art: str, x: float | None) -> str:
        return pct(x, 2) if art == "pct" else eur(x, 0 if art == "eur" else 2)

    def abweichung_text(z: kalkulation.Vergleich) -> str:
        """Deine minus Tool, mit Vorzeichen; Quoten in Prozentpunkten."""
        d = z.abweichung
        if d is None:
            return "–"
        vz = "+" if d > 0 else ""
        if z.art == "pct":
            return f"{vz}{num(d * 100, 2)} Pp."
        return vz + f(z.art, d)

    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Größe": z.anzeige,
                    "Deine Kalkulation": f(z.art, z.deine),
                    "Tool": f(z.art, z.tool) if z.tool is not None else "unbekannt",
                    "Abweichung": abweichung_text(z),
                    "": "! abweichend" if z.auffaellig else ("✓ gleich" if z.tool is not None else "? offen"),
                    "Zelle": z.zelle,
                }
                for z in zeilen
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    abw = [z.anzeige for z in zeilen if z.auffaellig]
    if abw:
        st.caption(
            "Abweichung = deine Kalkulation minus Tool. Abweichend: "
            + ", ".join(abw)
            + ". Prüfen, welcher Wert stimmt, und ggf. im Formular bzw. in den "
            "Annahmen ändern."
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
            "Vorbehalte",
            broker.STANDARD_VORBEHALTE,
            default=broker.STANDARD_VORBEHALTE,
            key="angebot_vorbehalte",
            placeholder="Bitte auswählen",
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
