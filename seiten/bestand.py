"""Seite „Portfolio & Bestand“.

Aus app.py ausgelagert; Logik und Rechnungen liegen in src/realestate (ohne Streamlit)."""

from __future__ import annotations

import json
from datetime import date

import pandas as pd
import streamlit as st

from realestate import (
    portfolio,
)
from realestate.formatting import eur, pct
from seiten.basis import db, fristen_abschnitt, ss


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
                            "Bewertung": "! Klumpen" if x.kritisch else "✓ unkritisch",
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
        st.caption(":material/info: " + h)
    for h in [h for h in (kw.mit.hinweise if kw else []) if h not in pf.hinweise]:
        st.caption(":material/info: Mit Kauf: " + h)

    st.subheader("Fristen nach dem Kauf")
    st.caption("Termine für das aktuell geladene Objekt (Nebenkostenabrechnung, Zinsbindung, Spekulationsfrist …).")
    fristen_abschnitt()
