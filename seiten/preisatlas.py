"""Seite „Rendite-Preisatlas“.

Aus app.py ausgelagert; Logik und Rechnungen liegen in src/realestate (ohne Streamlit)."""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from realestate import atlas as atlas_mod
from realestate import (
    charts,
)
from realestate.formatting import num, pct
from realestate.models import (
    Property,
)
from seiten.basis import (
    badge,
    db,
    none_if_nan,
)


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
            placeholder="Bitte auswählen",
        )
        pts = [p for p in auto if p["typ"] in quellen]
        if "Recherche" in quellen:
            pts += [{**m, "typ": m.get("typ") or "Recherche"} for m in manual]
        c1, c2 = st.columns(2)
        bl = c1.multiselect(
            "Bundesland",
            sorted({p.get("bundesland") for p in pts if p.get("bundesland")}),
            placeholder="Bitte auswählen",
        )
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
