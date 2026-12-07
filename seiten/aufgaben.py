"""Seite „Prozess & Aufgaben“ und die dorthin verlinkten Abschnitte.

Aus app.py ausgelagert; Logik und Rechnungen liegen in src/realestate (ohne Streamlit)."""

from __future__ import annotations

import json
from datetime import date

import pandas as pd
import streamlit as st

from realestate import (
    beobachtung,
    betrieb,
    charts,
    design,
    dokumente,
    prozess,
    rechencache,
)
from realestate.config import (
    BUNDESLAENDER,
)
from realestate.formatting import eur, num
from realestate.models import (
    Property,
)
from seiten.basis import SEITEN_OBJ, autosave, db, phase_setzen, ss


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
            st.caption(":material/info: " + m)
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
            counts = {ph: [p["name"] for p in props if p["status"] == ph] for ph in prozess.PHASEN}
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
            mark = (
                design.marke(design.RISIKO) + " "
                if faellig and faellig < heute and not t["erledigt"]
                else (design.marke(design.WARNUNG) + " " if faellig == heute else "")
            )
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
            prof.bundeslaender = c1.multiselect(
                "Bundesländer (leer = alle)", BUNDESLAENDER, default=prof.bundeslaender, placeholder="Bitte auswählen"
            )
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
                placeholder="Bitte auswählen",
            )
            prof.ausschluss_erbbaurecht = st.checkbox("Erbbaurecht ausschließen", prof.ausschluss_erbbaurecht)
            if st.form_submit_button("Suchprofil speichern", type="primary"):
                prof.orte = [o.strip() for o in orte.split(",") if o.strip()]
                db.kv_set("suchprofil", prof.model_dump())
                st.success("Gespeichert.")
        rows = []
        for r in db.latest_analyses():
            pr = Property.model_validate_json(r["property_json"])
            fin_a = rechencache.analyse(pr, ss.ass, mit_prognose=False)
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
