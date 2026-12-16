"""Seite „Objektakte“: alles zu einem Objekt an einer Stelle – Kaufprozess mit Verantwortlichen und Fristen,
Aufgaben, Kontakte, Notizen, Unterlagen und Preisverlauf. Gespeichert wird lokal (Datenbank, Schlüssel ``akte:{id}``)."""

from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from realestate import cockpit, design, naechster_schritt, prozess
from realestate.formatting import eur
from realestate.models import Property
from seiten.basis import (
    SEITEN_OBJ,
    db,
    dok_kennzahlen,
    dokumente_abschnitt,
    loesch_meldung_zeigen,
    loeschen_knopf,
    phase_setzen,
    set_current,
    ss,
)

# Anzeige leerer Tabellenzellen; ohne Angabe zeigt Streamlit dort „None“
LEERE_ZELLE = "–"


def _datum(s: str | None) -> date | None:
    try:
        return date.fromisoformat(s) if s else None
    except ValueError:
        return None


def _text(v: object) -> str:
    """Zelleninhalt als Text; geleerte Zellen (None/NaN) werden zu „“ statt „nan“."""
    return "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v)


def statusleiste(pid: int, status: str) -> None:
    schritte = cockpit.KAUFPROZESS
    idx = schritte.index(status) if status in schritte else None
    teile = []
    for i, s in enumerate(schritte):
        if idx is not None and i < idx:
            teile.append(f":green[✓ {s}]")
        elif i == idx:
            teile.append(f"**:blue-background[● {s}]**")
        else:
            teile.append(f":gray[○ {s}]")
    st.markdown(" → ".join(teile))
    if idx is None:
        st.caption(f"Aktueller Status: **{status}** (außerhalb der Kaufprozess-Folge).")
    c = st.columns([1, 1, 2, 1], vertical_alignment="bottom")
    if c[0].button("Zurück", disabled=not idx, key="akte_zurueck", icon=":material/arrow_back:", width="stretch"):
        phase_setzen(pid, schritte[idx - 1])
        st.rerun()
    weiter = schritte[0] if idx is None else (schritte[idx + 1] if idx + 1 < len(schritte) else None)
    if c[1].button(
        f"Weiter: {weiter}" if weiter else "Abgeschlossen",
        disabled=weiter is None,
        key="akte_weiter",
        type="primary",
        icon=":material/arrow_forward:",
        width="stretch",
    ):
        n = phase_setzen(pid, weiter)
        st.toast(f"Status „{weiter}“ gesetzt – {n} Standardaufgaben angelegt bzw. vorhanden.")
        st.rerun()
    alle = prozess.PHASEN
    neu = c[2].selectbox(
        "Status direkt setzen", alle, index=alle.index(status) if status in alle else 0, key=f"akte_st_{pid}"
    )
    if c[3].button("Setzen", key="akte_setzen", disabled=neu == status, width="stretch"):
        phase_setzen(pid, neu)
        st.rerun()


def schritte_editor(pid: int, akte: cockpit.Akte, status: str, offene_aufgaben: list[dict]) -> None:
    st.markdown("**Kaufprozess: Verantwortliche, Fristen, offene Punkte**")
    zeilen = []
    for ph in cockpit.KAUFPROZESS:
        s = akte.schritte.get(ph) or cockpit.Schritt(verantwortlich=cockpit.standard_verantwortlich(ph))
        zeilen.append(
            {
                "Schritt": ph,
                "Stand": "aktuell" if ph == status else "",
                "Verantwortlich": s.verantwortlich,
                "Frist": _datum(s.frist),
                "Offene Punkte": s.offen,
                "Offene Aufgaben": sum(1 for t in offene_aufgaben if prozess.phase_normalisieren(t.get("phase")) == ph),
            }
        )
    tabelle = pd.DataFrame(zeilen)
    tabelle["Frist"] = pd.to_datetime(tabelle["Frist"])
    df = st.data_editor(
        tabelle,
        hide_index=True,
        placeholder=LEERE_ZELLE,
        width="stretch",
        disabled=["Schritt", "Stand", "Offene Aufgaben"],
        column_config={"Frist": st.column_config.DateColumn(format="DD.MM.YYYY")},
        key=f"akte_schritte_{pid}",
    )
    neu = {}
    for r in df.to_dict("records"):
        frist = r["Frist"]
        frist = None if frist is None or pd.isna(frist) else pd.Timestamp(frist).date().isoformat()
        neu[r["Schritt"]] = cockpit.Schritt(
            verantwortlich=_text(r["Verantwortlich"]), frist=frist, offen=_text(r["Offene Punkte"])
        )
    if neu != akte.schritte and any(
        s != cockpit.Schritt(verantwortlich=cockpit.standard_verantwortlich(ph)) or ph in akte.schritte
        for ph, s in neu.items()
    ):
        akte.schritte = neu
        cockpit.akte_speichern(db, pid, akte)
        st.toast("Kaufprozess gespeichert.")


def aufgaben_tab(pid: int, status: str) -> None:
    tasks = db.tasks(pid)
    for t in tasks:
        frist = f" – fällig {_datum(t['faellig']).strftime('%d.%m.%Y')}" if _datum(t["faellig"]) else ""
        erledigt = st.checkbox(
            f"{t['titel']}{frist}  ·  {prozess.phase_normalisieren(t.get('phase')) or 'ohne Phase'}",
            value=bool(t["erledigt"]),
            key=f"akte_task_{t['id']}",
        )
        if erledigt != bool(t["erledigt"]):
            db.set_task_done(t["id"], erledigt)
            st.rerun()
    if not tasks:
        st.caption("Noch keine Aufgaben. Ein Statuswechsel legt die Standardaufgaben der Phase an.")
    with st.form(f"akte_neue_aufgabe_{pid}", clear_on_submit=True):
        c = st.columns([3, 1, 1], vertical_alignment="bottom")
        titel = c[0].text_input("Neue Aufgabe")
        faellig = c[1].date_input("Fällig", value=None, format="DD.MM.YYYY")
        if c[2].form_submit_button("Hinzufügen", width="stretch") and titel.strip():
            db.add_task(pid, titel.strip(), faellig.isoformat() if faellig else None, status, "manuell")
            st.rerun()


def kontakte_tab(pid: int, akte: cockpit.Akte) -> None:
    st.caption("Nur lokal gespeichert. Es werden keine Nachrichten verschickt.")
    df = st.data_editor(
        pd.DataFrame([k.model_dump() for k in akte.kontakte], columns=list(cockpit.Kontakt.model_fields)),
        num_rows="dynamic",
        hide_index=True,
        width="stretch",
        placeholder=LEERE_ZELLE,
        column_config={
            "rolle": st.column_config.SelectboxColumn(
                "Rolle",
                options=[
                    "Makler",
                    "Verkäufer",
                    "Hausverwaltung",
                    "Bank",
                    "Notar",
                    "Gutachter",
                    "Handwerker",
                    "Sonstige",
                ],
            ),
            "name": "Name",
            "telefon": "Telefon",
            "email": "E-Mail",
            "notiz": "Notiz",
        },
        key=f"akte_kontakte_{pid}",
    )
    neu = [
        cockpit.Kontakt(
            **{k: "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v) for k, v in r.items()}
        )
        for r in df.to_dict("records")
        if any(r.values())
    ]
    if neu != akte.kontakte:
        akte.kontakte = neu
        cockpit.akte_speichern(db, pid, akte)
        st.toast("Kontakte gespeichert.")


def notizen_tab(pid: int, akte: cockpit.Akte) -> None:
    with st.form(f"akte_notiz_{pid}", clear_on_submit=True):
        text = st.text_area("Neue Notiz", height=80, key=f"akte_notiz_text_{pid}")
        if st.form_submit_button("Notiz speichern") and text.strip():
            akte.notizen.insert(0, cockpit.Notiz(datum=date.today().isoformat(), text=text.strip()))
            cockpit.akte_speichern(db, pid, akte)
            st.rerun()
    for i, n in enumerate(akte.notizen):
        c = st.columns([1, 6, 1])
        c[0].caption(_datum(n.datum).strftime("%d.%m.%Y") if _datum(n.datum) else n.datum)
        c[1].markdown(n.text)
        if c[2].button("Löschen", key=f"akte_notiz_del_{pid}_{i}"):
            akte.notizen.pop(i)
            cockpit.akte_speichern(db, pid, akte)
            st.rerun()
    if not akte.notizen:
        st.caption("Noch keine Notizen.")


def unterlagen_tab(pid: int, prop: Property, akte: cockpit.Akte) -> None:
    fehlend = cockpit.fehlende_unterlagen(prop, db.documents(pid), akte)
    pflicht = cockpit.pflicht_unterlagen(prop, akte)
    st.markdown(f"**Pflichtunterlagen:** {len(pflicht) - len(fehlend)} von {len(pflicht)} vorhanden")
    for u in pflicht:
        st.markdown(design.marke(design.RISIKO, f"fehlt: {u}") if u in fehlend else design.marke(design.OK, u))
    if cockpit.ist_wohnungseigentum(prop, akte):
        st.caption(
            "Eigentumswohnung: Hausgeld, Rücklagenstand, Sonderumlagen und WEG-Protokolle im Reiter "
            "„WEG & Sonderumlagen“ der Analyse prüfen."
        )
    st.divider()
    dokumente_abschnitt()


def preis_tab(pid: int, prop: Property, akte: cockpit.Akte) -> None:
    if akte.preise:
        df = pd.DataFrame([p.model_dump() for p in akte.preise])
        df["datum"] = pd.to_datetime(df["datum"]).dt.strftime("%d.%m.%Y")
        df["preis"] = df["preis"].map(lambda x: eur(x, 0))
        st.dataframe(
            df.rename(columns={"datum": "Datum", "preis": "Preis", "notiz": "Notiz"}), hide_index=True, width="stretch"
        )
        erst, letzt = akte.preise[0].preis, akte.preise[-1].preis
        if erst and letzt != erst:
            st.markdown(
                f"Veränderung seit erster Erfassung: **{eur(letzt - erst, 0)}** ({(letzt / erst - 1) * 100:+.1f} %)"
            )
    else:
        st.caption("Noch kein Preis protokolliert.")
    with st.form(f"akte_preis_{pid}", clear_on_submit=True):
        c = st.columns([1, 1, 2, 1], vertical_alignment="bottom")
        preis = c[0].number_input("Neuer Angebotspreis €", 0.0, value=float(prop.kaufpreis or 0), step=1_000.0)
        datum = c[1].date_input("Datum", value=date.today(), format="DD.MM.YYYY")
        notiz = c[2].text_input("Notiz", placeholder="z. B. Preissenkung laut Makler")
        if c[3].form_submit_button("Erfassen", width="stretch"):
            if cockpit.preis_erfassen(akte, preis, datum.isoformat(), notiz):
                cockpit.akte_speichern(db, pid, akte)
                st.rerun()
            st.info("Preis unverändert – nichts protokolliert.")
    st.caption("Der Kaufpreis im Objekt selbst bleibt unverändert; ändern über „Objekt erfassen“ oder die Analyse.")


SYMBOL_ART = {
    naechster_schritt.BLOCKIERT: ":red[:material/block:]",
    naechster_schritt.CASHFLOW: ":blue[:material/payments:]",
    naechster_schritt.STEUER: ":blue[:material/receipt_long:]",
    naechster_schritt.RISIKO: ":gray[:material/search:]",
    naechster_schritt.GERING: ":gray[:material/remove:]",
}


def naechste_schritte_box(prop: Property) -> None:
    """Welche offene Angabe die Rechnung am stärksten verändert – zuerst klären, was die Entscheidung ändert."""
    schritte = naechster_schritt.naechste_schritte(prop, ss.ass, dok_kennzahlen(ss.pid))
    wichtig = [s for s in schritte if s.art != naechster_schritt.GERING]
    if not wichtig:
        st.success("Alle rechenrelevanten Angaben sind belegt.", icon=":material/task_alt:")
        return
    with st.container(border=True):
        st.markdown("**Nächster Schritt – was die Rechnung am stärksten verändert**")
        for s in wichtig[:3]:
            st.markdown(f"{SYMBOL_ART[s.art]} {s.text}" + (" *(kritisch)*" if s.kritisch else ""))
        if len(schritte) > 3:
            with st.expander(f"Alle offenen Angaben ({len(schritte)})"):
                for s in schritte[3:]:
                    st.markdown(f"{SYMBOL_ART[s.art]} {s.text}")
        st.caption(
            "Reihenfolge: zuerst Angaben, ohne die gar nicht gerechnet werden kann, dann die mit dem größten Euro-"
            "Betrag. Der Betrag sagt, um wie viel sich der Cashflow im Monat ändern kann, wenn der echte Wert am Rand "
            "einer üblichen Bandbreite liegt – so klärst du zuerst, was die Kaufentscheidung am meisten verschiebt. "
            "Belege aus hochgeladenen Unterlagen zählen mit (Akte → Unterlagen → „Unterlagen neu auswerten“)."
        )


def page_akte() -> None:
    st.title("Objektakte")
    loesch_meldung_zeigen()
    objekte = {r["id"]: r for r in db.list_properties()}
    if not objekte:
        st.info(
            "Noch keine Objekte gespeichert. Lege ein Objekt unter „Objekt erfassen“ an oder lade Beispieldaten im Dashboard."
        )
        st.page_link(SEITEN_OBJ["Dashboard"], label="Zum Dashboard", icon=":material/dashboard:")
        return
    ids = list(objekte)
    start = ids.index(ss.pid) if ss.get("pid") in objekte else 0
    wahl, knopf = st.columns([3, 1], vertical_alignment="bottom")
    pid = wahl.selectbox(
        "Objekt", ids, index=start, format_func=lambda i: f"{objekte[i]['name']} (ID {i})", key="akte_objekt"
    )
    r = objekte[pid]
    with knopf:
        loeschen_knopf(pid, r["name"], "akte_loeschen", breit=True)
    prop = db.load_property(pid)
    if prop is None:
        st.error("Objekt konnte nicht geladen werden.")
        return
    if ss.get("pid") != pid:  # Unterlagen-Bereich arbeitet mit dem aktuellen Objekt
        set_current(prop, pid)
    akte = cockpit.akte_laden(db, pid)
    status = r["status"] or "Neu"
    if akte.beispiel:
        st.markdown(":orange-badge[Beispieldaten] :gray[fiktives Objekt zum Ausprobieren, keine echten Angaben]")

    c = st.columns([1, 2, 2, 2], vertical_alignment="bottom")
    fav = c[0].toggle("Favorit", value=akte.favorit, key=f"akte_fav_{pid}")
    zustaende = [cockpit.UNBEKANNT, *cockpit.ZUSTAENDE]
    zustand = c[1].selectbox(
        "Zustand", zustaende, index=zustaende.index(akte.zustand or cockpit.UNBEKANNT), key=f"akte_zu_{pid}"
    )
    arten = [cockpit.UNBEKANNT, *cockpit.OBJEKTARTEN]
    art = c[2].selectbox(
        "Objektart",
        arten,
        index=arten.index(akte.objektart) if akte.objektart in arten else 0,
        key=f"akte_art_{pid}",
        help="„unbekannt“ = aus den Daten ableiten (Hausgeld/WEG-Angaben → Eigentumswohnung)",
    )
    if c[3].button("Analyse öffnen", icon=":material/calculate:", width="stretch"):
        set_current(prop, pid)
        st.switch_page(SEITEN_OBJ["Analyse"])
    neu_zustand = None if zustand == cockpit.UNBEKANNT else zustand
    neu_art = None if art == cockpit.UNBEKANNT else art
    if (fav, neu_zustand, neu_art) != (akte.favorit, akte.zustand, akte.objektart):
        akte.favorit, akte.zustand, akte.objektart = fav, neu_zustand, neu_art
        cockpit.akte_speichern(db, pid, akte)

    with st.container(border=True):
        statusleiste(pid, status)
    naechste_schritte_box(prop)
    offene = db.tasks(pid, offen=True)
    schritte_editor(pid, akte, status, offene)

    tabs = st.tabs(
        [
            f"Aufgaben ({len(offene)} offen)",
            f"Kontakte ({len(akte.kontakte)})",
            f"Notizen ({len(akte.notizen)})",
            "Unterlagen",
            "Preisverlauf",
            "Checklisten",
        ]
    )
    with tabs[0]:
        aufgaben_tab(pid, status)
    with tabs[1]:
        kontakte_tab(pid, akte)
    with tabs[2]:
        notizen_tab(pid, akte)
    with tabs[3]:
        unterlagen_tab(pid, prop, akte)
    with tabs[4]:
        preis_tab(pid, prop, akte)
    with tabs[5]:
        st.markdown(
            "Checklisten für Unterlagen, Besichtigung, Finanzierung und Notar – bei Eigentumswohnungen inklusive WEG-Prüfung."
        )
        st.page_link(SEITEN_OBJ["Checklisten"], label="Zu den Checklisten", icon=":material/checklist:")
        st.page_link(SEITEN_OBJ["Prozess & Aufgaben"], label="Pipeline aller Objekte", icon=":material/task_alt:")
