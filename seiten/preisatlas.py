"""Seite „Rendite-Preisatlas“.

Aus app.py ausgelagert; Logik und Rechnungen liegen in src/realestate (ohne Streamlit)."""

from __future__ import annotations

import json
from datetime import date

import pandas as pd
import streamlit as st

from realestate import atlas as atlas_mod
from realestate import (
    charts,
    marktdaten,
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


def _ortsmittelpunkt(plz: str | None, ort: str | None) -> tuple[float, float] | None:
    g = marktdaten.adresse_aufloesen(None, plz, ort)
    return (g.lat, g.lon) if g and g.lat is not None and g.lon is not None else None


def page_atlas() -> None:
    st.title("Rendite-Preisatlas")
    st.caption(
        "Kaufpreis/m², Miete/m² und Bruttorendite je Standort. Datenbasis: eigene Analysen (Inseratsdaten), "
        "historische Vergleichsobjekte und eigene Recherche/CSV-Import. Werte werden nicht erfunden – leere Felder bleiben leer."
    )
    st.info(
        "**Keine Live-Marktpreise:** Für Kaufpreise und Mieten je m² gibt es keine freie, amtliche und laufend "
        "aktualisierte Quelle für ganz Deutschland; Immobilienportale dürfen nicht automatisch ausgelesen werden. "
        "Die Zahlen stammen deshalb aus deinen Analysen und deiner Recherche (mit Quelle und Stand). Live abgerufen "
        "werden nur Ortsmittelpunkte für die Karte (OpenStreetMap, auf Knopfdruck) und – unter *Analyse → Lage* – "
        "Einwohnerentwicklung und Umfeld.",
        icon=":material/info:",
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
        pt["plz"] = p.plz
        auto.append(pt)
    atlas_mod.ortspunkte_anwenden(auto + manual, db.marktdaten_get)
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
        farbe = st.segmented_control(
            "Farbe nach",
            list(charts.KARTEN_KENNZAHLEN),
            default="bruttorendite",
            format_func=lambda k: charts.KARTEN_KENNZAHLEN[k][0],
            key="atlas_farbe",
        )
        farbe = farbe or "bruttorendite"
        titel = charts.KARTEN_KENNZAHLEN[farbe][0]
        st.plotly_chart(charts.location_map(pts, color_key=farbe, title=f"{titel} nach Standort"), width="stretch")
        st.caption(
            (
                "Farben nach den Ampel-Grenzen aus den Einstellungen; die Legende nennt Stufe und Anzahl. "
                if farbe == "bruttorendite"
                else "Hell = niedrig, dunkel = hoch. "
            )
            + "Grau = Wert unbekannt. Mehrere Objekte am selben Ort liegen übereinander – Details im Ranking."
        )
        fehlen = atlas_mod.ohne_koordinaten(pts)
        if fehlen:
            namen = ", ".join(sorted({str(p.get("objekt") or p.get("ort") or "ohne Ort") for p in fehlen}))
            wort = "Eintrag ohne Koordinaten fehlt" if len(fehlen) == 1 else "Einträge ohne Koordinaten fehlen"
            st.warning(f"{len(fehlen)} {wort} auf der Karte: {namen}", icon=":material/location_off:")
            if st.button(
                "Ortsmittelpunkte über OpenStreetMap nachschlagen",
                icon=":material/travel_explore:",
                help="Überträgt nur PLZ und Ortsnamen an OpenStreetMap Nominatim (höchstens 1 Anfrage/Sekunde). "
                "Ergebnis wird lokal gespeichert.",
            ):
                with st.spinner("Frage OpenStreetMap …"):
                    gefunden, meldungen = atlas_mod.ortspunkte_nachschlagen(
                        auto + manual, db.marktdaten_get, db.marktdaten_put, _ortsmittelpunkt, date.today().isoformat()
                    )
                if gefunden:
                    st.success(f"{gefunden} Orte gefunden.")
                for m in meldungen:
                    st.warning(m)
                if gefunden:
                    st.rerun()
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
