"""Seite „Vergleich“.

Aus app.py ausgelagert; Logik und Rechnungen liegen in src/realestate (ohne Streamlit)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from realestate import (
    charts,
)
from realestate.formatting import eur, num, pct, qm
from realestate.pipeline import run
from seiten.basis import badge, db, ss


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
    sel = st.multiselect("Objekte", list(opts), default=list(opts)[: min(4, len(opts))], placeholder="Bitte auswählen")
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
