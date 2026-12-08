"""Seiten Checklisten, Makleranfrage, Bankgespräch, Einstellungen und Hilfe.

Aus app.py ausgelagert; Logik und Rechnungen liegen in src/realestate (ohne Streamlit)."""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from realestate import (
    betrieb,
    broker,
    checklists,
    cockpit,
    design,
    fokus,
    household,
    ki,
    marktdaten,
    regionalstatistik,
)
from realestate.config import (
    AMPEL_STUFEN,
    ROOT,
    ampel_als_tabelle,
    ampel_aus_tabelle,
    ampel_pruefen,
    eigene_ampel,
    grest_table,
    load_defaults,
    model_version,
)
from realestate.formatting import eur, num, pct
from realestate.models import (
    Assumptions,
    Property,
)
from realestate.pipeline import run
from realestate.report import bank_summary
from realestate.tax import gesamtsteuer, grenzsteuersatz, tarif_hinweis, tarifjahre, zve_schaetzung
from seiten.basis import (
    AMPEL_KEY,
    SEITEN_OBJ,
    ampel_laden,
    bankangebote_abschnitt,
    beispieldaten_knopf,
    db,
    get_storage,
    load_profile,
    objekt_kontext,
    objekt_loeschen,
    ss,
)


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
                    label = (design.marke(design.RISIKO) + " " if prio == "hoch" else "") + text
                    val = st.checkbox(
                        label, value=done.get(iid, False), key=f"chk_{iid}", help=tipp or None, disabled=not ss.pid
                    )
                    if ss.pid and val != done.get(iid, False):
                        db.set_check(ss.pid, iid, val)
    st.download_button(
        "Checkliste als Markdown",
        checklists.to_markdown(done, f"Checkliste – {ss.prop.name if ss.prop else 'Objekt'}"),
        file_name="checkliste.md",
        icon=":material/download:",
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
    module = st.multiselect(
        "Bausteine", keys, default=default, format_func=lambda k: broker.MODULE[k][0], placeholder="Bitte auswählen"
    )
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


def haushalt_tabelle(data: dict, bereich: str, positionen: list[str], titel: str) -> dict:
    """Ein Bereich der Haushalts- bzw. Vermögensaufstellung als Tabelle mit Kommentar (und „verpfändet“ bei Vermögen)."""
    st.markdown(f"**{titel}**")
    spalten = {
        "position": st.column_config.TextColumn("Position"),
        "betrag": st.column_config.NumberColumn("Betrag €", min_value=0.0, format="%.0f"),
        "kommentar": st.column_config.TextColumn("Kommentar", help="z. B. Bank, Vertrag, Fälligkeit"),
    }
    if bereich == "aktiva":
        spalten["verpfaendet"] = st.column_config.CheckboxColumn(
            "verpfändet", help="Dient schon als Sicherheit (z. B. Grundschuld, abgetretenes Depot)"
        )
    df = pd.DataFrame(household.als_zeilen(data, bereich, positionen)).astype({"betrag": "float"})  # leer statt „None“
    tabelle = st.data_editor(
        df,
        hide_index=True,
        disabled=["position"],
        column_order=[c for c in ("position", "betrag", "verpfaendet", "kommentar") if c in df.columns],
        column_config=spalten,
        key=f"hh_{bereich}",
        width="stretch",
    )
    return household.aus_zeilen(data, bereich, tabelle.to_dict("records"))


def haushalt_abschnitt() -> None:
    data = db.kv_get("bank", {"einnahmen": {}, "ausgaben": {}, "aktiva": {}, "passiva": {}})
    c0, c00 = st.columns([1, 3])
    tag = c0.date_input(
        "Stichtag",
        value=household.stichtag_pruefen(data.get("stichtag")).stichtag,
        format="DD.MM.YYYY",
        help="Datum, zu dem die Beträge gelten. Banken verlangen eine aktuelle, datierte Aufstellung.",
    )
    data["stichtag"] = tag.isoformat() if tag else None
    stand = household.stichtag_pruefen(data["stichtag"])
    c00.markdown("&nbsp;")
    c00.markdown(design.marke(design.KNAPP if stand.veraltet else design.OK, stand.hinweis))
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Haushaltsrechnung (monatlich)")
        data = haushalt_tabelle(data, "einnahmen", household.EINNAHMEN, "Einnahmen")
        data = haushalt_tabelle(data, "ausgaben", household.AUSGABEN, "Ausgaben")
    with c2:
        st.subheader("Vermögensaufstellung")
        data = haushalt_tabelle(data, "aktiva", household.AKTIVA, "Vermögen")
        data = haushalt_tabelle(data, "passiva", household.PASSIVA, "Verbindlichkeiten")
    hs = household.summarize(data["einnahmen"], data["ausgaben"])
    nw = household.net_worth(data["aktiva"], data["passiva"], data.get("verpfaendet") or [])
    m1, m2, m3 = st.columns(3)
    m1.metric("Haushaltsüberschuss / Monat", eur(hs["ueberschuss_monat"]))
    m2.metric("Nettovermögen", eur(nw["nettovermoegen"], 0))
    m3.metric(
        "davon frei (nicht verpfändet)",
        eur(nw["aktiva_frei"], 0),
        help="Vermögen ohne die als verpfändet markierten Positionen – nur das kann die Bank als Sicherheit ansetzen.",
    )
    if st.button("Speichern", type="primary"):
        db.kv_set("bank", data)
        st.success("Gespeichert (lokal).")
    if ss.prop:
        A = run(ss.prop, ss.ass, mit_prognose=False, **objekt_kontext(ss.pid))
        md = bank_summary(A, hs, nw, stand.stichtag)
        st.divider()
        st.markdown(md)
        st.download_button(
            "Investitionsübersicht (Markdown)",
            md,
            file_name=f"Bankuebersicht_{ss.prop.name}.md",
            icon=":material/download:",
        )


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
    jahre = tarifjahre()
    p.tarifjahr = st.selectbox(
        "Tarifjahr", jahre, index=jahre.index(p.tarifjahr) if p.tarifjahr in jahre else len(jahre) - 1
    )
    if hinweis := tarif_hinweis(p.tarifjahr):
        st.markdown(design.marke(design.KNAPP, hinweis))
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
    st.caption("Anpassen in config/defaults.json. Dort auch Standardannahmen und die Standard-Ampelgrenzen.")
    ampel_abschnitt()
    st.subheader("KI")
    st.caption(
        "Kostenlos: Auslese und Recherche über dein Claude-Abo auf claude.ai (Auftragstext kopieren, Antwort einfügen). "
        "Nur falls gewünscht: automatischer Weg mit eigenem Anthropic-API-Schlüssel (kostenpflichtig, getrennt vom Abo). "
        "Hier eingegeben gilt der Schlüssel nur für diese Sitzung."
    )
    key = st.text_input("API-Schlüssel (nur Sitzung)", value=ss.get("api_key", ""), type="password")
    ss.api_key = key or None
    st.markdown(
        "Status: "
        + (
            design.marke(design.OK, "verfügbar")
            if ki.verfuegbar(ss.get("api_key"))
            else design.marke(design.OFFEN, "kein Schlüssel")
        )
    )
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
    zugang = marktdaten.genesis_zugang(
        ss.genesis_token or os.environ.get("GENESIS_TOKEN"),
        ss.genesis_nutzer or os.environ.get("GENESIS_USER"),
        ss.genesis_passwort or os.environ.get("GENESIS_PASSWORD"),
    )
    z1, z2 = st.columns([1, 3])
    z2.caption(
        "Zugang gefunden (Sitzung oder Umgebungsvariable)."
        if zugang
        else "Kein Zugang eingetragen – Arbeitslosenquote und Neubau kommen dann aus eigenen Angaben oder der KI."
    )
    if z1.button("Zugang testen", key="genesis_test", disabled=zugang is None):
        try:
            ok, meldung = regionalstatistik.zugang_pruefen(zugang)
            (st.success if ok else st.error)(f"regionalstatistik.de: {meldung}")
        except Exception as exc:  # noqa: BLE001 – Netzfehler verständlich melden
            st.warning(marktdaten.netzfehler_text("Regionalstatistik", exc))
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
        "Pull Request im Repository (Prüfung alle drei Monate)."
    )
    fokus_abschnitt()
    beispieldaten_abschnitt()
    anbindungen_abschnitt()
    daten_abschnitt()


def ampel_abschnitt() -> None:
    """Eigene Ampel-Grenzwerte (wie die Ampel-Tabelle der immocation-Excel) – lokal gespeichert, Standard jederzeit."""
    st.subheader("Ampel-Grenzwerte")
    st.caption(
        "Ab welchem Wert eine Kennzahl grün, gelb oder orange ist; darunter rot. Bruttorendite und DSCR legen zugleich "
        "die Zielkriterien fest (grün = bevorzugt bzw. DSCR-Ziel, gelb = Mindestrendite, orange = untere Prüfgrenze). "
        "Gilt für alle Objekte; Berichte vermerken eigene Grenzwerte."
    )
    eigene = eigene_ampel()
    if eigene:
        st.markdown(design.marke(design.KNAPP, f"eigene Grenzwerte aktiv ({len(eigene)} Kennzahl(en))"))
    spalten = {"gruen": "grün ab", "gelb": "gelb ab", "rot": "orange ab (darunter rot)"}
    tabelle = st.data_editor(
        pd.DataFrame(ampel_als_tabelle()),
        hide_index=True,
        disabled=["kennzahl", "einheit"],
        column_order=["kennzahl", "einheit", *AMPEL_STUFEN],
        column_config={
            "kennzahl": st.column_config.TextColumn("Kennzahl"),
            "einheit": st.column_config.TextColumn("Einheit"),
            **{s: st.column_config.NumberColumn(t, format="%.2f") for s, t in spalten.items()},
        },
        key="ampel_editor",
    )
    werte = ampel_aus_tabelle(tabelle.to_dict("records"))
    fehler = ampel_pruefen(werte)
    for f in fehler:
        st.error(f)
    c1, c2 = st.columns(2)
    if c1.button("Grenzwerte speichern", type="primary", disabled=bool(fehler), key="ampel_speichern"):
        db.kv_set(AMPEL_KEY, werte)
        ampel_laden()
        st.success("Gespeichert (lokale Datenbank). Ampeln und Urteil rechnen ab sofort mit diesen Grenzen.")
    if c2.button("Auf Standardwerte zurücksetzen", disabled=not eigene, key="ampel_standard"):
        db.kv_set(AMPEL_KEY, None)
        ampel_laden()
        st.session_state.pop("ampel_editor", None)
        st.rerun()


def fokus_abschnitt() -> None:
    """Fokus-Modus: Seiten ausblenden (nichts wird gelöscht) und sehen, welche Seiten wirklich genutzt werden."""
    st.subheader("Fokus-Modus: Seiten ausblenden")
    st.caption(
        "Ausgeblendete Seiten verschwinden nur aus der Navigation – Links und Knöpfe auf anderen Seiten führen weiter "
        "dorthin, und hier lassen sie sich jederzeit wieder einblenden. Dashboard, Einstellungen und Hilfe bleiben "
        "immer sichtbar."
    )
    jetzt = sorted(fokus.ausgeblendet(db))
    wahl = st.multiselect("Ausgeblendete Seiten", fokus.ausblendbar(), default=jetzt, placeholder="keine")
    if sorted(wahl) != jetzt:
        fokus.ausblenden_speichern(db, wahl)
        st.rerun()  # Navigation sofort neu aufbauen
    zeilen = fokus.nutzung(db)
    st.markdown("**Welche Seiten nutzt du?** (wird nur lokal gezählt, je Seitenwechsel)")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Seite": z.titel,
                    "Bereich": z.bereich,
                    "Aufrufe": z.anzahl,
                    "zuletzt": date.fromisoformat(z.zuletzt).strftime("%d.%m.%Y") if z.zuletzt else "nie",
                    "ausgeblendet": "ja" if z.ausgeblendet else "",
                }
                for z in zeilen
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    nie = [z.titel for z in zeilen if z.anzahl == 0 and not z.ausgeblendet and z.titel not in fokus.IMMER_SICHTBAR]
    if nie and sum(z.anzahl for z in zeilen) >= FOKUS_MIN_AUFRUFE:
        st.caption("Noch nie geöffnet: " + ", ".join(nie) + " – Kandidaten zum Ausblenden.")
    if st.button("Zähler zurücksetzen", key="fokus_reset", icon=":material/restart_alt:"):
        fokus.zaehler_zuruecksetzen(db)
        st.rerun()


FOKUS_MIN_AUFRUFE = 30  # erst nach etwas Nutzung Kandidaten vorschlagen, sonst ist jede Seite „nie geöffnet“


def beispieldaten_abschnitt() -> None:
    st.subheader("Beispieldaten")
    ids = cockpit.beispieldaten_ids(db)
    st.caption(
        "Fünf fiktive Objekte zum Ausprobieren von Dashboard, Objektakte, Rechner und Vergleich. Namen beginnen mit "
        f"„{cockpit.BEISPIEL_PRAEFIX.strip()}“; Kontakte sind erfunden (example.org)."
    )
    c1, c2 = st.columns(2)
    with c1:
        beispieldaten_knopf("einst_beispiel")
    if c2.button(
        f"Beispieldaten entfernen ({len(ids)})", disabled=not ids, key="einst_beispiel_weg", icon=":material/delete:"
    ):
        for pid in ids:
            objekt_loeschen(pid)
        st.toast(f"{len(ids)} Beispielobjekte entfernt.")
        st.rerun()


def anbindungen_abschnitt() -> None:
    """Welche Funktionen eine externe Anbindung brauchen – und was ohne sie passiert."""
    st.subheader("Externe Anbindungen")
    st.dataframe(
        pd.DataFrame(ANBINDUNGEN, columns=["Funktion", "Anbindung", "Ohne Anbindung"]), hide_index=True, width="stretch"
    )
    st.caption(
        "Es werden keine Portale automatisch durchsucht, keine Nachrichten verschickt und keine Angebote abgegeben."
    )


ANBINDUNGEN = [
    ("Inseratslink einlesen", "öffentliche Webseite (wenn das Portal den Abruf zulässt)", "Text oder PDF einfügen"),
    (
        "Neue Inserate automatisch finden",
        "keine – Portale bieten keine freie Schnittstelle",
        "Suchprofil + Schnellcheck je Inserat",
    ),
    (
        "KI-Auslese automatisch",
        "eigener Anthropic-API-Schlüssel (kostenpflichtig)",
        "kostenlos über claude.ai kopieren/einfügen",
    ),
    ("Standort, Mikrolage, Zensus", "OpenStreetMap/Overpass, Zensus-Atlas (frei)", "manuelle Standortbewertung"),
    ("Regionalstatistik", "kostenloses Konto bei regionalstatistik.de", "Werte manuell eintragen"),
    ("Fotos/Titelbild", "keine – aus hochgeladenen Unterlagen", "Karte ohne Bild"),
    ("Termine/Kalender, E-Mail", "nicht angebunden", "Fristen in der Objektakte, Anfrage-Texte zum Kopieren"),
]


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


def page_help() -> None:
    hilfe = ROOT / "HILFE.md"
    st.markdown(hilfe.read_text(encoding="utf-8") if hilfe.exists() else "HILFE.md fehlt.")
