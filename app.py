"""Eigentum kaufen – Streamlit-Oberfläche.

Start:  streamlit run app.py
Alle Zahlen stammen aus den deterministischen Funktionen in src/realestate (eine Rechenquelle
für Tabellen, Diagramme, Regler und Export).
"""

from __future__ import annotations

import json
import math
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from realestate import (  # noqa: E402
    __version__,  # noqa: E402
    broker,
    charts,
    checklists,
    household,
)
from realestate import atlas as atlas_mod  # noqa: E402
from realestate.config import BUNDESLAENDER, ROOT, default_assumptions, grest_table, model_version, ziele  # noqa: E402
from realestate.extract import extract_from_text, fetch_url, listing_id_from_url  # noqa: E402
from realestate.formatting import eur, num, pct, qm  # noqa: E402
from realestate.models import (  # noqa: E402
    Assumptions,
    LeaseType,
    Property,
    RentType,
    TaxProfile,
    Unit,
    UnitType,
)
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

st.set_page_config(page_title="Eigentum kaufen – Immobilienanalyse", page_icon="🏠", layout="wide")


# ---------------------------------------------------------------------------
# Zustand
# ---------------------------------------------------------------------------


@st.cache_resource
def get_storage() -> Storage:
    return Storage()


db = get_storage()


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

SEITEN = [
    "📊 Dashboard",
    "➕ Objekt erfassen",
    "🧮 Analyse",
    "🗺️ Rendite-Preisatlas",
    "✅ Checklisten",
    "✉️ Makleranfrage",
    "🏦 Bankgespräch",
    "⚙️ Einstellungen",
]
with st.sidebar:
    st.markdown("## 🏠 Eigentum kaufen")
    st.caption(f"App {__version__} · Modell {model_version()}")
    seite = st.radio("Navigation", SEITEN, label_visibility="collapsed", key="nav")
    st.divider()
    if ss.prop:
        st.markdown(f"**Aktuelles Objekt:** {ss.prop.name}")
        st.caption(f"gespeichert (ID {ss.pid})" if ss.pid else "noch nicht gespeichert")
        if st.button("💾 Objekt speichern", width="stretch"):
            save_current()
            st.success("Gespeichert.")
    else:
        st.info("Noch kein Objekt geladen – unter „Objekt erfassen“ starten.")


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
JA_NEIN = {"ja": True, "nein": False, "unbekannt": None}
JA_NEIN_REV = {True: "ja", False: "nein", None: "unbekannt"}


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
    "wohnflaeche": st.column_config.NumberColumn("Wohnfl. m²", format="%.2f"),
    "nutzflaeche": st.column_config.NumberColumn("Nutzfl. m²", format="%.2f"),
    "zimmer": st.column_config.NumberColumn("Zi.", format="%.1f"),
    "vermietet": st.column_config.SelectboxColumn("vermietet", options=list(JA_NEIN)),
    "ist_miete": st.column_config.NumberColumn("IST-Miete €/M", format="%.2f"),
    "mietart": st.column_config.SelectboxColumn("Mietart", options=[r.value for r in RentType]),
    "nebenkosten_vorauszahlung": st.column_config.NumberColumn("NK-Vorausz. €", format="%.2f"),
    "soll_miete": st.column_config.NumberColumn("SOLL-Miete €", format="%.2f"),
    "mietbeginn": st.column_config.DateColumn("Mietbeginn", format="DD.MM.YYYY"),
    "letzte_erhoehung": st.column_config.DateColumn("Letzte Erhöhung", format="DD.MM.YYYY"),
    "vertragsart": st.column_config.SelectboxColumn("Vertrag", options=[v.value for v in LeaseType]),
    "hausgeld_gesamt": st.column_config.NumberColumn("Hausgeld ges. €", format="%.2f"),
    "hausgeld_nicht_umlagefaehig": st.column_config.NumberColumn("HG nicht umlagef. inkl. Rückl. €", format="%.2f"),
    "weg_zufuehrung": st.column_config.NumberColumn("WEG-Zuführung €", format="%.2f"),
    "leerstand_zusatzkosten": st.column_config.NumberColumn("Leerstandskosten €", format="%.2f"),
    "mea": st.column_config.NumberColumn("MEA", format="%.2f"),
    "notiz": st.column_config.TextColumn("Notiz"),
}


def opt_bool_select(label: str, value, key: str):
    return JA_NEIN[st.selectbox(label, list(JA_NEIN), index=list(JA_NEIN).index(JA_NEIN_REV[value]), key=key)]


def page_capture() -> None:
    st.title("➕ Objekt erfassen")
    st.caption(
        "Eine Inserats-URL genügt als Start. Ist die Seite gesperrt, Exposé-Text einfügen – es werden keine "
        "Zugangssperren umgangen und keine Daten erfunden. Alle Werte bleiben editierbar."
    )
    t_url, t_text, t_ex, t_saved, t_new = st.tabs(
        ["🔗 URL", "📋 Text/Exposé einfügen", "📚 Historische Beispiele", "💾 Gespeicherte Objekte", "✏️ Leer anlegen"]
    )
    with t_url:
        url = st.text_input("Inserats-URL", placeholder="https://www.immobilienscout24.de/expose/…")
        if st.button("Inserat abrufen", type="primary", disabled=not url):
            dup = db.find_duplicate(listing_id_from_url(url))
            if dup:
                st.warning(
                    f"Dieses Inserat ist bereits gespeichert (ID {dup}). Es wird aktualisiert, nicht dupliziert."
                )
            with st.spinner("Rufe Seite ab …"):
                ex = fetch_url(url)
            for h in ex.hinweise:
                st.warning(h)
            if ex.erfolgreich:
                st.success(f"{len(ex.evidence)} Felder mit Beleg extrahiert – bitte unten prüfen und ergänzen.")
            set_current(ex.property, dup)
    with t_text:
        txt = st.text_area(
            "Exposé-/Inseratstext", height=220, help="Text aus Inserat oder PDF kopieren. Wird nur lokal geparst."
        )
        quelle = st.text_input("Quelle (URL oder Bezeichnung)", value="Exposé (Text eingefügt)")
        if st.button("Text auswerten", disabled=not txt):
            ex = extract_from_text(txt, quelle=quelle)
            if quelle.startswith("http"):
                ex.property.url = quelle
                ex.property.listing_id = listing_id_from_url(quelle)
            for h in ex.hinweise:
                st.warning(h)
            st.success(f"{len(ex.evidence)} Felder erkannt.")
            set_current(ex.property, db.find_duplicate(ex.property.listing_id))
    with t_ex:
        exs = load_examples()
        st.caption(
            "Historische Vergleichsdaten – NICHT erneut verifiziert, nur als Startdaten. Gesamtmieten sind "
            "gleichmäßig auf Einheiten verteilt (Platzhalter)."
        )
        names = [e.name for e in exs]
        sel = st.selectbox("Beispiel", names)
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
    with t_saved:
        rows = db.list_properties()
        if not rows:
            st.info("Noch keine Objekte gespeichert.")
        else:
            opts = {f"{r['name']} (ID {r['id']}, {r['status']})": r["id"] for r in rows}
            pick = st.selectbox("Objekt", list(opts))
            c1, c2 = st.columns(2)
            if c1.button("Laden"):
                set_current(db.load_property(opts[pick]), opts[pick])
            if c2.button("Löschen", type="secondary"):
                db.delete_property(opts[pick])
                if ss.pid == opts[pick]:
                    ss.prop, ss.pid = None, None
                st.rerun()
    with t_new:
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

    if ss.prop:
        st.divider()
        property_form()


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
    with st.form("objekt"):
        c1, c2, c3, c4 = st.columns(4)
        name = c1.text_input("Bezeichnung", p.name)
        url = c2.text_input("Inserats-URL", p.url or "")
        adresse = c3.text_input("Adresse (Straße Nr.)", p.adresse or "")
        plz = c4.text_input("PLZ", p.plz or "")
        c1, c2, c3, c4 = st.columns(4)
        ort = c1.text_input("Ort / Stadtteil", p.ort or "")
        bl_opts = ["unbekannt"] + BUNDESLAENDER
        bl = c2.selectbox("Bundesland", bl_opts, index=bl_opts.index(p.bundesland) if p.bundesland in bl_opts else 0)
        kaufpreis = c3.number_input("Kaufpreis €", min_value=0.0, value=p.kaufpreis, step=1000.0, format="%.2f")
        baujahr = c4.number_input("Baujahr", min_value=1500, max_value=2035, value=p.baujahr, step=1)

        st.markdown("**Provision & Erwerb**")
        c1, c2, c3, c4, c5 = st.columns(5)
        frei = c1.checkbox("provisionsfrei", p.provisionsfrei)
        prov = c2.number_input(
            "Provision % inkl. USt",
            min_value=0.0,
            max_value=20.0,
            value=p.provision_quote * 100 if p.provision_quote is not None else None,
            step=0.01,
            format="%.2f",
        )
        prov_min = c3.number_input("Mindestprovision €", min_value=0.0, value=p.provision_mindestbetrag, format="%.2f")
        prov_fix = c4.number_input("Provision fest €", min_value=0.0, value=p.provision_fest, format="%.2f")
        weitere = c5.number_input(
            "Weitere Erwerbskosten €", min_value=0.0, value=float(p.weitere_erwerbskosten), format="%.2f"
        )
        c1, c2, c3, c4 = st.columns(4)
        inventar = c1.number_input(
            "davon Inventar € (ohne GrESt)", min_value=0.0, value=p.inventar_kaufpreis, format="%.2f"
        )
        reno = c2.number_input(
            "Renovierung sofort € (gesondert)", min_value=0.0, value=float(p.renovierung_sofort), format="%.2f"
        )
        reno_fin = c3.checkbox("Renovierung mitfinanzieren", p.renovierung_finanziert)
        einheiten = c4.number_input("Rechtliche Einheiten", min_value=0, value=p.rechtliche_einheiten, step=1)

        st.markdown("**Gebäude & Energie**")
        c1, c2, c3, c4, c5 = st.columns(5)
        heizung = c1.text_input("Heizung", p.heizung or "")
        ek_opts = ["unbekannt", "A+", "A", "B", "C", "D", "E", "F", "G", "H"]
        ek = c2.selectbox(
            "Energieklasse", ek_opts, index=ek_opts.index(p.energieklasse) if p.energieklasse in ek_opts else 0
        )
        kennwert = c3.number_input("Kennwert kWh/(m²a)", min_value=0.0, value=p.energiekennwert, format="%.1f")
        stellpl = c4.number_input("Stellplätze", min_value=0, value=p.stellplaetze, step=1)
        sanierung = c5.text_input("Sanierungen", p.sanierung or "")
        c1, c2, c3, c4, c5 = st.columns(5)
        with c1:
            erbbau = opt_bool_select("Erbbaurecht", p.erbbaurecht, "erbbau")
        with c2:
            denkmal = opt_bool_select("Denkmal", p.denkmal, "denkmal")
        ruecklage = c3.number_input(
            "WEG-Rücklage Bestand (anteilig) €", min_value=0.0, value=p.weg_ruecklage_bestand, format="%.2f"
        )
        wfl_ang = c4.number_input(
            "Wohnfläche lt. Inserat m²", min_value=0.0, value=p.angegebene_wohnflaeche_gesamt, format="%.2f"
        )
        miete_ang = c5.number_input(
            "Miete lt. Inserat €/Monat", min_value=0.0, value=p.angegebene_miete_gesamt, format="%.2f"
        )
        c1, c2 = st.columns(2)
        maengel = c1.text_area("Bekannte Mängel (eine Zeile je Mangel)", "\n".join(p.maengel), height=90)
        beschr = c2.text_area("Notizen / Beschreibung", p.beschreibung or "", height=90)
        c1, c2 = st.columns(2)
        lat = c1.number_input("Breitengrad (lat)", value=p.lat, format="%.6f")
        lon = c2.number_input("Längengrad (lon)", value=p.lon, format="%.6f")

        st.markdown(
            "**Einheiten** – IST-Miete nur laut Vertrag; SOLL-Miete ist nie gesicherter Ertrag. "
            "Nicht umlagefähiges Hausgeld *inkl.* WEG-Zuführung eintragen."
        )
        df = st.data_editor(
            units_to_df(p.units),
            column_config=UNIT_COLUMN_CONFIG,
            num_rows="dynamic",
            width="stretch",
            hide_index=True,
            key=f"units_{id(p)}",
        )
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
            st.success("Übernommen. Weiter unter „🧮 Analyse“.")
        except Exception as exc:  # noqa: BLE001
            st.error(f"Eingabe ungültig: {exc}")
    c1, c2 = st.columns([1, 3])
    if c1.button("📍 Adresse geocodieren (OpenStreetMap)"):
        from realestate.geocode import geocode

        q = ", ".join(x for x in [p.adresse, p.plz, p.ort, "Deutschland"] if x)
        res = geocode(q, db)
        if res:
            p.lat, p.lon = res[0], res[1]
            st.success(f"Gefunden: {res[2]}")
        else:
            st.warning("Keine Koordinaten gefunden oder kein Netz. Koordinaten ggf. manuell eintragen.")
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
            f.anfangstilgung = st.slider("Anfangstilgung %", 0.0, 6.0, f.anfangstilgung * 100, 0.1) / 100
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


def page_analysis() -> None:
    if not ss.prop:
        st.info("Bitte zuerst ein Objekt erfassen oder laden.")
        return
    prop, ass, miet_delta = assumption_controls(ss.prop, ss.ass)
    A = run(prop, ass, ss.lage or None, ss.lage_text, ss.bewertung_manuell)
    f, t, b = A.fin, A.tax, A.fin.betrieb
    st.title(f"🧮 {prop.name}")
    if miet_delta or (ss.prop.kaufpreis and prop.kaufpreis != ss.prop.kaufpreis):
        st.info("Szenario aktiv (Regler): Kaufpreis/Miete weichen von den erfassten Daten ab.")
    st.markdown(f"#### {A.bewertung.fazit}")

    c = st.columns(6)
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
    c = st.columns(6)
    kpi(c[0], "Erwerbskosten K", eur(f.kosten.gesamt, 0))
    kpi(c[1], "Darlehen L", eur(f.darlehen, 0), f"Finanzierungsquote {pct(f.finanzierungsquote)}")
    kpi(c[2], "Rate / Monat", eur(f.rate))
    kpi(c[3], "Faktor", num(f.kaufpreisfaktor, 1))
    kpi(
        c[4],
        "Break-even-Preis",
        eur(A.strategie["break_even_preis"], 0) if A.strategie["break_even_preis"] else "kein positiver",
    )
    kpi(c[5], "Wohnfläche", qm(prop.wohnflaeche))

    tabs = st.tabs(
        [
            "Übersicht",
            "Cashflow",
            "Finanzierung",
            "Steuern",
            "Entwicklung über Jahre",
            "Stresstests",
            "Zielpreise",
            "Lage",
            "Mietvergleich",
            "Bewertung & Fazit",
            "Export",
        ]
    )
    with tabs[0]:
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
                            "€/m²": (u.ist_kaltmiete / u.wohnflaeche) if u.ist_kaltmiete and u.wohnflaeche else None,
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
    with tabs[1]:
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
    with tabs[2]:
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
    with tabs[3]:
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
    with tabs[4]:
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
    with tabs[5]:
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
    with tabs[6]:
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
        s = A.strategie
        c = st.columns(4)
        c[0].metric("Strategisches Erstangebot", eur(s["erstangebot"], 0))
        c[1].metric("Zielpreis", eur(s["ziel"], 0))
        c[2].metric("Obergrenze", eur(s["obergrenze"], 0))
        c[3].metric("Break-even-Miete / Monat", eur(f.break_even_miete))
        st.caption(s["hinweis"] + " Break-even numerisch gelöst (inkl. Mindestprovision/festen Kosten).")
    with tabs[7]:
        location_tab(prop)
    with tabs[8]:
        rent_tab(prop)
    with tabs[9]:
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
    with tabs[10]:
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


def location_tab(prop: Property) -> None:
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
    st.title("📊 Dashboard")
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
    z = ziele()
    c = st.columns(5)
    c[0].metric("Objekte", len(items))
    known = [i for i in items if i["bruttorendite"] is not None]
    c[1].metric("Ø IST-Bruttorendite", pct(sum(i["bruttorendite"] for i in known) / len(known)) if known else "–")
    c[2].metric(
        f"≥ {pct(z['bruttorendite_min'], 0)} Rendite",
        sum(1 for i in known if i["bruttorendite"] >= z["bruttorendite_min"]),
    )
    c[3].metric("CF nach Steuern ≥ 0", sum(1 for i in items if (i["cf_nach_monat"] or -1) >= 0))
    c[4].metric("Volumen Kaufpreise", eur(sum(i["kaufpreis"] or 0 for i in items), 0))

    f1, f2, f3 = st.columns(3)
    bl = f1.multiselect("Bundesland", sorted({i["bundesland"] for i in items if i["bundesland"]}))
    status = f2.multiselect("Status", sorted({i["status"] for i in items if i["status"]}))
    nur_ist = f3.checkbox("nur belegte IST-Mieten", False)
    sel = [
        i
        for i in items
        if (not bl or i["bundesland"] in bl)
        and (not status or i["status"] in status)
        and (not nur_ist or i["miete_status"] == "belegt")
    ]
    df = pd.DataFrame(
        [
            {
                "ID": i["id"],
                "Objekt": i["name"],
                "Ort": i["ort"],
                "BL": i["bundesland"],
                "Status": i["status"],
                "Kaufpreis": eur(i["kaufpreis"], 0),
                "IST-Miete": eur(i["ist_kaltmiete"]),
                "Miete-Status": i["miete_status"],
                "Brutto": badge(i["bruttorendite"], "bruttorendite", pct),
                "Faktor": num(i["faktor"], 1),
                "CF vor/M": eur(i["cf_vor_monat"]),
                "CF nach/M": badge(i["cf_nach_monat"], "cf_nach_steuern_monat", eur),
                "DSCR": badge(i["dscr_vor"], "dscr_vor", num),
                "Break-even": eur(i["break_even_preis"], 0),
                "Bewertung": num(i["bewertung"], 1),
                "Stand": i["datum"],
            }
            for i in sel
        ]
    )
    st.dataframe(df, hide_index=True, width="stretch")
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
    new_status = c2.selectbox(
        "Status",
        [
            "in Prüfung",
            "Unterlagen angefragt",
            "Besichtigung",
            "Angebot abgegeben",
            "verhandelt",
            "gekauft",
            "abgelehnt",
        ],
    )
    if c3.button("Setzen"):
        db.set_status(opts[pick], new_status)
        st.rerun()
    if st.button("Ausgewähltes Objekt öffnen"):
        set_current(db.load_property(opts[pick]), opts[pick])
        st.info("Geladen – zur Seite „🧮 Analyse“ wechseln.")


# ---------------------------------------------------------------------------
# Rendite-Preisatlas
# ---------------------------------------------------------------------------


def page_atlas() -> None:
    st.title("🗺️ Rendite-Preisatlas")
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
    st.title("✅ Checklisten")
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
    st.title("✉️ Makleranfrage")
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
        sp = run(ss.prop, ss.ass, mit_prognose=False).strategie
        val = st.number_input("Preisvorschlag €", 0.0, value=float(sp["erstangebot"] or 0), step=500.0)
        preis = eur(val, 0)
    vorst = None
    if st.checkbox("Persönliche Vorstellung hinzufügen (nur auf Wunsch)"):
        vorst = st.text_area("Vorstellung", "")
    st.code(broker.build_message(objekt, module, ausf, preis, vorst), language=None)


def page_bank() -> None:
    st.title("🏦 Bankgespräch")
    st.caption("Haushaltsrechnung und Vermögensaufstellung werden nur lokal gespeichert.")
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
        A = run(ss.prop, ss.ass, mit_prognose=False)
        md = bank_summary(A, hs, nw)
        st.divider()
        st.markdown(md)
        st.download_button("⬇️ Investitionsübersicht (Markdown)", md, file_name=f"Bankuebersicht_{ss.prop.name}.md")


def page_settings() -> None:
    st.title("⚙️ Einstellungen")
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
    st.subheader("Daten")
    st.write(f"Lokale Datenbank: `{db.path}`")


PAGES = {
    SEITEN[0]: page_dashboard,
    SEITEN[1]: page_capture,
    SEITEN[2]: page_analysis,
    SEITEN[3]: page_atlas,
    SEITEN[4]: page_checklists,
    SEITEN[5]: page_broker,
    SEITEN[6]: page_bank,
    SEITEN[7]: page_settings,
}
PAGES[seite]()
st.divider()
st.caption(
    "Keine Gewähr. Dieses Tool ersetzt keine Rechts-, Steuer- oder Finanzberatung. Steuer- und Rechtsparameter vor Nutzung prüfen."
)
