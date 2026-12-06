"""Seite „Dashboard“: Kennzahlen, Objektliste, Trends, nächste Aktionen.

Aus app.py ausgelagert; Logik und Rechnungen liegen in src/realestate (ohne Streamlit)."""

from __future__ import annotations

import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from realestate import atlas as atlas_mod
from realestate import (
    charts,
    prozess,
    trends,
)
from realestate.config import (
    ziele,
)
from realestate.formatting import eur, num, pct
from realestate.models import (
    Property,
)
from realestate.pipeline import run
from seiten.basis import SEITEN_OBJ, db, loeschen_ui, phase_setzen, set_current, ss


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
    bl = f1.multiselect(
        "Bundesland", sorted({i["bundesland"] for i in items if i["bundesland"]}), placeholder="Bitte auswählen"
    )
    status = f2.multiselect(
        "Status", sorted({i["status"] for i in items if i["status"]}), placeholder="Bitte auswählen"
    )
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
        "Kennzahlen anzeigen",
        list(fields.values()),
        default=groups[group],
        key=f"dash_cols_{group}",
        placeholder="Bitte auswählen",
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
