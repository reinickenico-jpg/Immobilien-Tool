"""Seite „Analyse“ (Objekt-Workspace) mit allen Bereichen und Reitern.

Aus app.py ausgelagert; Logik und Rechnungen liegen in src/realestate (ohne Streamlit)."""

from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import date, datetime

import pandas as pd
import streamlit as st

from realestate import (
    bank,
    bauzinsen,
    bodenrichtwert,
    cashflow_fokus,
    charts,
    cockpit,
    design,
    hochwasser,
    household,
    kennzahlen,
    ki,
    kreisraster,
    marktbericht,
    marktdaten,
    marktwert,
    massnahmen,
    mietenstufe,
    montecarlo,
    objekt_dashboard,
    preisindex,
    projection,
    regionalstatistik,
    sanierung,
    standort,
    steueroptimierung,
    verhandlung,
    verkauf,
    verlauf,
)
from realestate.config import (
    load_defaults,
    ziele,
)
from realestate.finance import (
    TILGUNGSMODI,
    FinanceResult,
    OperatingCosts,
    aenderungen_aus_zeilen,
    empfohlene_ruecklage_qm,
    notar_grundbuch_quoten,
    operating_costs,
)
from realestate.formatting import eur, num, pct
from realestate.models import (
    Assumptions,
    DarlehensAenderung,
    Investitionsmassnahme,
    MietSchritt,
    Property,
)
from realestate.pipeline import FullAnalysis, run
from realestate.rentcompare import (
    Comparable,
    comparable_stats,
    modernization_increase,
    rent_increase_potential,
)
from realestate.report import csv_projection, json_export, markdown_report
from realestate.scoring import LAGE_KRITERIEN
from realestate.stress import (
    hausgeld_stress,
    interest_stress,
    price_interest_grid,
    rent_change_stress,
    sensitivitaet,
    special_levy_impact,
    vacancy_stress,
)
from realestate.tax import TaxResult, grenzsteuersatz, tarif_hinweis, zve_schaetzung
from seiten import cashflow_ansicht
from seiten.basis import (
    JA_NEIN_REV,
    RECHNER_OBJEKT_LADEN,
    SEITEN_OBJ,
    ampel_label,
    datenqualitaet_box,
    db,
    dokumente_abschnitt,
    fin_modus_waehlen,
    gespeicherter_abgleich,
    info,
    kaufpreisangebot_abschnitt,
    kein_objekt,
    knopf,
    marktwert_laden,
    none_if_nan,
    objekt_kontext,
    objekt_kopf,
    recherche_key,
    recherche_laden,
    risiko_punkte,
    save_current,
    ss,
    staerken_risiken_tab,
    weg_tab,
    zensus_laden_knopf,
    zensus_lage,
)
from seiten.erfassen import import_hinweis

AENDERUNG_SPALTEN = {
    "jahr": "Ab Jahr",
    "darlehen": "Darlehen",
    "zins": "Zins %",
    "tilgung": "Tilgung %",
    "sondertilgung": "Sondertilgung €",
}


AENDERUNG_TABELLE_BREITE = 560  # px


def aenderungen_editor(alt: list[DarlehensAenderung]) -> list[DarlehensAenderung]:
    """Zins-, Tilgungs- und Sondertilgungsänderungen je Jahr (wie „Kennzahlen im Verlauf“ der immocation-Excel)."""
    # Erklärung als Tooltip: Fließtext im Popover der Seitenleiste erbt die dunkle Seitenleisten-Fläche, aber die
    # Textfarbe der Hauptfläche und wäre kaum lesbar.
    with st.popover(
        "Änderungen je Jahr (Zins, Tilgung, Sondertilgung)",
        width="stretch",
        help="Ab dem genannten Jahr (2 = zweites Jahr) gilt der neue Zins bei gleicher Rate; mit neuer Tilgung wird "
        "die Rate aus der Restschuld neu berechnet. Sondertilgung einmalig am Jahresende. Leere Felder bleiben gleich.",
    ):
        df = pd.DataFrame(
            [
                {
                    "jahr": x.jahr,
                    "darlehen": x.darlehen,
                    "zins": None if x.zinssatz is None else x.zinssatz * 100,
                    "tilgung": None if x.tilgung is None else x.tilgung * 100,
                    "sondertilgung": x.sondertilgung,
                }
                for x in alt
            ],
            columns=list(AENDERUNG_SPALTEN),
        )
        neu = st.data_editor(
            df,
            num_rows="dynamic",
            hide_index=True,
            width=AENDERUNG_TABELLE_BREITE,  # Popover in der schmalen Seitenleiste sonst nur eine Spalte breit
            key="aenderungen_editor",
            column_config={
                "jahr": st.column_config.NumberColumn(AENDERUNG_SPALTEN["jahr"], min_value=2, max_value=60, step=1),
                "darlehen": st.column_config.SelectboxColumn(AENDERUNG_SPALTEN["darlehen"], options=[1, 2]),
                "zins": st.column_config.NumberColumn(AENDERUNG_SPALTEN["zins"], min_value=0.0, max_value=20.0),
                "tilgung": st.column_config.NumberColumn(AENDERUNG_SPALTEN["tilgung"], min_value=0.0, max_value=20.0),
                "sondertilgung": st.column_config.NumberColumn(AENDERUNG_SPALTEN["sondertilgung"], min_value=0.0),
            },
        )
    return aenderungen_aus_zeilen(neu.to_dict("records"))


def ruecklage_eingabe(p: Property, a: Assumptions) -> None:
    """Eigene Instandhaltungsrücklage: % vom Kaufpreis oder €/m² Wohnfläche, dazu die Empfehlung."""
    o = a.operating
    pro_qm = st.radio(
        "Eigene Rücklage nach",
        ["% vom Kaufpreis", "€ je m² Wohnfläche"],
        index=1 if o.private_ruecklage_qm is not None else 0,
        horizontal=True,
    )
    if pro_qm == "% vom Kaufpreis":
        o.private_ruecklage_qm = None
        o.private_ruecklage_quote = (
            st.slider("Private Rücklage % KP p.a.", 0.0, 3.0, o.private_ruecklage_quote * 100, 0.1) / 100
        )
    else:
        o.private_ruecklage_qm = st.slider(
            "Private Rücklage €/m² p.a.", 0.0, 40.0, float(o.private_ruecklage_qm or 10.0), 0.5
        )
    gebaeude = a.tax.gebaeudeanteil * p.kaufpreis if p.kaufpreis else None
    empf = empfohlene_ruecklage_qm(gebaeude, p.wohnflaeche, operating_costs(p, a).W)
    if empf is not None:
        st.caption(
            f"Empfehlung ca. {num(empf, 1)} €/m² p.a. (Peters'sche Formel aus Gebäudeanteil × Kaufpreis, "
            "abzüglich WEG-Zuführung im Hausgeld)"
        )


# Zähler der übernommenen Vorschläge. Er steckt mit der Annahme im Schlüssel des Reglers: Nach „übernehmen“
# entsteht ein neuer Regler mit dem neuen Wert – auch wenn die Annahme schon so war und nur der Regler abwich.
# (Ein fester Schlüssel mit vorab gesetztem Wert verlor im Browser beim Seitenwechsel den Wert.)
WERTSTEIGERUNG_UEBERNOMMEN = "_wertsteigerung_uebernommen"


MIETMODI = {"jaehrlich": "jährlich", "stufen": "in Stufen", "individuell": "selbst festlegen"}


def mietpfad_editor(schritte: list[MietSchritt], key: str) -> list[MietSchritt]:
    """Tabelle „ab Jahr / Erhöhung %“ für eigene Mieterhöhungen; unvollständige Zeilen werden ignoriert."""
    st.caption(
        "Jahr 1 = heutige Miete. „Nach 3 Jahren +5 %“ heißt: ab Jahr 4, plus 5. Dazwischen bleibt die Miete gleich."
    )
    df = pd.DataFrame(
        {"Ab Jahr": [s.jahr for s in schritte], "Plus %": [s.erhoehung * 100 for s in schritte]},
    ).astype({"Ab Jahr": "Int64", "Plus %": "float"})
    neu = st.data_editor(
        df,
        num_rows="dynamic",
        hide_index=True,
        width="stretch",
        key=key,
        column_config={
            "Ab Jahr": st.column_config.NumberColumn("Ab Jahr", min_value=2, max_value=100, step=1, format="%d"),
            "Plus %": st.column_config.NumberColumn("Plus %", min_value=-50.0, max_value=100.0, format="%.1f"),
        },
    )
    return mietschritte_aus_tabelle(neu)


def mietschritte_aus_tabelle(df: pd.DataFrame) -> list[MietSchritt]:
    """Zeilen mit Jahr und Erhöhung → sortierte Mietschritte (leere oder halbe Zeilen fallen weg)."""
    out = []
    for _, z in df.iterrows():
        if pd.isna(z["Ab Jahr"]) or pd.isna(z["Plus %"]):
            continue
        out.append(MietSchritt(jahr=int(z["Ab Jahr"]), erhoehung=float(z["Plus %"]) / 100))
    return sorted(out, key=lambda s: s.jahr)


# Miet- und Kostensteigerung stehen direkt am Verlauf (Übersicht). Gemerkt je Objekt für die Sitzung, damit der
# Wert auch in anderen Bereichen gilt (Streamlit verwirft Eingabefelder, die gerade nicht angezeigt werden).
VERLAUF_ORT = "ändern direkt beim Verlauf in *Übersicht*"


def _verlauf_key() -> str:
    return f"verlauf_annahmen:{ss.pid or 'neu'}"


def verlauf_annahmen() -> dict:
    """Miet- und Kostensteigerung in % pro Jahr (Ausgangswert: gespeicherte Annahmen)."""
    pr = ss.ass.projection
    return ss.setdefault(_verlauf_key(), {"miete": pr.mietsteigerung_pa * 100, "kosten": pr.kostensteigerung_pa * 100})


def _verlauf_merken(feld: str, widget: str) -> None:
    verlauf_annahmen()[feld] = float(ss[widget])


def _verlauf_zuruecksetzen() -> None:
    ss.pop(_verlauf_key(), None)
    for k in ("vf_miete", "vf_kosten"):
        ss.pop(k, None)


def assumption_controls(prop: Property, ass: Assumptions) -> tuple[Property, Assumptions, float]:
    """Interaktive Regler – erzeugen Arbeitskopien, die Originale bleiben unverändert."""
    p = prop.model_copy(deep=True)
    a = ass.model_copy(deep=True)
    with st.sidebar:
        st.markdown("### Annahmen (live)")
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
            fin_modus_waehlen(f, p, a, "Szenario: verändert nur diese Rechnung, nicht die Einstellungen.")
            f.sollzins = st.slider("Sollzins %", 0.0, 10.0, f.sollzins * 100, 0.05) / 100
            modi = list(TILGUNGSMODI)
            f.tilgungsmodus = st.radio(
                "Tilgung festlegen über",
                modi,
                index=modi.index(f.tilgungsmodus) if f.tilgungsmodus in modi else 0,
                format_func=lambda m: TILGUNGSMODI[m],
            )
            if f.tilgungsmodus == "prozent":
                f.anfangstilgung = st.slider("Anfangstilgung %", 0.0, 10.0, f.anfangstilgung * 100, 0.1) / 100
            elif f.tilgungsmodus == "rate":
                f.wunschrate = st.number_input(
                    "Wunschrate Hauptdarlehen €/Monat", 0.0, value=float(f.wunschrate or 0.0), step=25.0
                )
            else:
                f.volltilgung_jahre = st.slider("schuldenfrei nach Jahren", 5, 50, int(f.volltilgung_jahre))
                st.caption("Gilt bei gleichbleibendem Zins; nach der Zinsbindung greift der Anschlusszins.")
            f.zinsbindung_jahre = st.slider("Zinsbindung Jahre", 1, 30, f.zinsbindung_jahre)
            f.anschlusszins = st.slider("Anschlusszins (Stress) %", 0.0, 12.0, f.anschlusszins * 100, 0.25) / 100
            f.anschluss_rate_beibehalten = st.checkbox(
                "Rate nach Zinsbindung beibehalten", f.anschluss_rate_beibehalten
            )
            if not f.anschluss_rate_beibehalten:
                f.anschluss_tilgung = st.slider("Anschlusstilgung %", 0.0, 8.0, f.anschluss_tilgung * 100, 0.25) / 100
            f.liquiditaetsreserve = st.number_input(
                "Liquiditätsreserve € (separat)", 0.0, value=f.liquiditaetsreserve, step=1000.0
            )
            f.sondertilgung_pa = st.number_input("Sondertilgung p.a. €", 0.0, value=f.sondertilgung_pa, step=500.0)
            f.finanzierungsnebenkosten = st.number_input(
                "Bankgebühren € (einmalig)",
                0.0,
                value=float(f.finanzierungsnebenkosten),
                step=100.0,
                help="Finanzierungsnebenkosten der Bank: Schätzgebühr, Wertgutachten, Teilauszahlungszuschläge – aus "
                "Eigenmitteln, im ersten Jahr als Werbungskosten abziehbar. Notar und Grundbuch für die Grundschuld "
                "stecken schon in den Erwerbskosten (Notar/Grundbuch).",
            )
            f.auszahlung_nach_monaten = st.slider(
                "Auszahlung des Darlehens nach Monaten",
                0,
                36,
                int(f.auszahlung_nach_monaten),
                help="Bei Bestand meist 0. Später als die bereitstellungsfreie Zeit = Bereitstellungszinsen.",
            )
            if f.auszahlung_nach_monaten:
                f.bereitstellungsfreie_monate = st.slider(
                    "Bereitstellungsfreie Monate", 0, 24, int(f.bereitstellungsfreie_monate)
                )
                f.bereitstellungszins_monat = (
                    st.slider("Bereitstellungszins % je Monat", 0.0, 1.0, f.bereitstellungszins_monat * 100, 0.05) / 100
                )
            st.caption("Zweites Darlehen (z. B. KfW/Renovierung)")
            f.darlehen2_betrag = st.number_input("Betrag €", 0.0, value=f.darlehen2_betrag, step=1000.0)
            if f.darlehen2_betrag:
                f.darlehen2_zins = st.slider("Zins D2 %", 0.0, 10.0, f.darlehen2_zins * 100, 0.05) / 100
                f.darlehen2_tilgung = st.slider("Tilgung D2 %", 0.0, 10.0, f.darlehen2_tilgung * 100, 0.1) / 100
            f.aenderungen = aenderungen_editor(f.aenderungen)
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
            ruecklage_eingabe(p, a)
            o.verwaltung_je_we = st.slider("Mietverwaltung €/WE/Monat", 0.0, 80.0, o.verwaltung_je_we, 1.0)
            o.verwaltung_im_hausgeld_enthalten = st.checkbox(
                "Mietverwaltung schon im Hausgeld enthalten", o.verwaltung_im_hausgeld_enthalten
            )
            o.hausgeld_default_je_we = st.slider(
                "Default Hausgeld n.u. €/WE (falls unbekannt)", 0.0, 200.0, o.hausgeld_default_je_we, 5.0
            )
            nq, gq = notar_grundbuch_quoten(o)
            notar_neu = st.slider("Notar % (inkl. Grundschuld)", 0.0, 3.0, nq * 100, 0.05) / 100
            grundbuch_neu = st.slider("Grundbuchamt %", 0.0, 1.5, gq * 100, 0.05) / 100
            # nur gesetzt, wenn vom Vorschlag abweichend – sonst gilt die Aufteilung aus der Konfiguration
            o.notar_quote = notar_neu if abs(notar_neu - nq) > 1e-9 else o.notar_quote
            o.grundbuch_quote = grundbuch_neu if abs(grundbuch_neu - gq) > 1e-9 else o.grundbuch_quote
            o.sonstige_kosten_monat = st.number_input(
                "Sonstige nicht umlagef. Kosten €/Monat (Versicherung, Rechtsschutz …)",
                0.0,
                value=o.sonstige_kosten_monat,
                step=5.0,
            )
            o.massnahmen_puffer_quote = (
                st.slider(
                    "Kostenpuffer Maßnahmenplan %",
                    0.0,
                    50.0,
                    o.massnahmen_puffer_quote * 100,
                    1.0,
                    help="Aufschlag auf jede Kostenschätzung im Maßnahmenplan (Unvorhergesehenes).",
                )
                / 100
            )
            o.unklare_miete_als_kalt = st.checkbox(
                "Unklare Mietart als kalt annehmen (mit Warnung)", o.unklare_miete_als_kalt
            )
        t = a.tax
        with st.expander("Steuer"):
            brutto = st.number_input(
                "Jahresbrutto € (persönlich, nur lokal)", 0.0, value=float(a.tax.jahresbrutto or 0.0), step=500.0
            )
            a.tax.jahresbrutto = brutto or None
            a.tax.kirchensteuerpflichtig = st.checkbox("Kirchensteuer", a.tax.kirchensteuerpflichtig)
            zve = zve_schaetzung(a.tax)
            if zve is not None:
                st.caption(f"zvE ca. {eur(zve, 0)} · Grenzsteuersatz ca. {pct(grenzsteuersatz(zve, a.tax), 1)}")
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
            modi = list(MIETMODI)
            pr.mietsteigerung_modus = st.radio(
                "Mietsteigerung",
                modi,
                horizontal=True,
                format_func=MIETMODI.__getitem__,
                index=modi.index(pr.mietsteigerung_modus) if pr.mietsteigerung_modus in MIETMODI else 0,
            )
            va = verlauf_annahmen()
            if pr.mietsteigerung_modus == "jaehrlich":
                pr.mietsteigerung_pa = va["miete"] / 100
                st.caption(f"Mietsteigerung **{pct(pr.mietsteigerung_pa, 1)} pro Jahr** – {VERLAUF_ORT}.")
            elif pr.mietsteigerung_modus == "stufen":
                pr.stufen_intervall_jahre = st.slider("alle n Jahre", 1, 10, pr.stufen_intervall_jahre)
                pr.stufen_erhoehung = st.slider("Erhöhung je Stufe %", 0.0, 20.0, pr.stufen_erhoehung * 100, 0.5) / 100
            else:
                pr.mietschritte = mietpfad_editor(pr.mietschritte, key="mietpfad_annahmen")
                st.caption("Miete: " + projection.mietpfad_text(a))
            if hinweis := projection.kappung_hinweis(a, marktwert_laden(ss.pid).kappungsgrenze):
                st.markdown(design.marke(design.WARNUNG, hinweis))
            pr.kostensteigerung_pa = va["kosten"] / 100
            st.caption(f"Kostensteigerung **{pct(pr.kostensteigerung_pa, 1)} pro Jahr** – {VERLAUF_ORT}.")
            pr.wertsteigerung_pa = (
                st.slider(
                    "Wertsteigerung p.a. %",
                    -3.0,
                    6.0,
                    pr.wertsteigerung_pa * 100,
                    0.1,
                    key=f"regler_wertsteigerung_{pr.wertsteigerung_pa}_{ss.get(WERTSTEIGERUNG_UEBERNOMMEN, 0)}",
                )
                / 100
            )
            ss["_wertsteigerung_wirksam"] = pr.wertsteigerung_pa  # Vergleich im Lage-Bereich mit dem Reglerwert
            if wert := wertentwicklung_kurz(prop):
                st.caption(wert + " – Details und Übernahme unter *Lage*.")
        if st.button("Annahmen als Standard für diese Sitzung übernehmen"):
            ss.ass = a
    return p, a, miet_delta


def wertentwicklung_kurz(prop: Property) -> str | None:
    """Vergleichszeile zur Wertsteigerung aus dem gespeicherten Live-Abgleich (kein Netzabruf); None ohne Kreis."""
    ags = ((gespeicherter_abgleich(prop) or {}).get("gemeinde") or {}).get("ags")
    try:
        w = preisindex.ermitteln(ags)
    except preisindex.PreisindexFehler:
        return None
    return preisindex.kurztext(w) if w else None


def objekt_fakten(prop: Property) -> None:
    """Energieklasse (genannt oder aus dem Kennwert abgeleitet) und Grundbuch auf einen Blick."""
    from realestate.validation import energieklasse

    ek, abgeleitet = energieklasse(prop)
    if ek:
        kw = f", {num(prop.energiekennwert, 0)} kWh/(m²a)" if prop.energiekennwert else ""
        energie = f"Klasse **{ek}**{kw}" + (" – aus dem Kennwert abgeleitet (GEG Anlage 10)" if abgeleitet else "")
    else:
        energie = "unbekannt – Energieausweis anfordern"
    kz = (db.kv_get(f"dokkennzahlen:{ss.pid}", {}) or {}) if ss.pid else {}
    erbbau = {True: "**ja**", False: "nein", None: "unbekannt"}[prop.erbbaurecht]
    if kz.get("gb_gelesen"):
        lasten = [x.split(":", 1)[0] for x in kz.get("gb_abt2") or []] + list(kz.get("gb_vermerke") or [])
        gb = "gelesen – " + (", ".join(lasten) if lasten else "keine Lasten in Abt. II erkannt")
    else:
        gb = "nicht gelesen – Grundbuchauszug hochladen"
    st.markdown(
        f"**Objekt**\n- Energie: {energie}\n- Erbbaurecht: {erbbau}\n- Grundbuch: {gb}"
        "\n\nDetails mit Bewertung unter *Risiken → Stärken & Risiken*."
    )


def kpi(col, label: str, value: str, help_: str | None = None) -> None:
    col.metric(label, value, help=help_)


def page_analysis(fest: str | None = None) -> None:
    """Objekt-Workspace. ``fest``: nur dieser Workspace-Bereich, ohne Bereichsauswahl (Seiten „Lage“ und
    „Finanzierungsplan“ in der Navigation nutzen dieselbe Rechnung wie die Analyse)."""
    titel = fest_titel(fest)
    if not ss.prop:
        kein_objekt(titel)
        return
    prop, ass, miet_delta = assumption_controls(ss.prop, ss.ass)
    A = run(prop, ass, ss.lage or None, ss.lage_text, ss.bewertung_manuell, **objekt_kontext(ss.pid))
    f, t, b = A.fin, A.tax, A.fin.betrieb
    objekt_kopf(prop, A, titel)
    if not fest:
        import_hinweis()  # nach einem Exposé-Import: Lücken markiert, Sprung in den Erfassungsschritt
    ergebnis_oben(A, prop, ass, miet_delta, fest)
    st.markdown(f"**Einschätzung:** {A.bewertung.fazit}")
    if not fest and (ss.get("workspace_bereich") or "Übersicht") == "Übersicht":
        entwicklung_oben(A, prop, ass)  # Handy: Ergebnis → Verlauf → Details (Bereiche)

    slot = workspace_slots(fest)
    if (box := slot.get("Übersicht")) is not None:
        with box:
            bereich_uebersicht(A, f, prop, t)
    if (box := slot.get("Kennzahlen")) is not None:
        with box:
            bereich_kennzahlen(A, ass, prop)
    if (box := slot.get("Stärken & Risiken")) is not None:
        with box:
            bereich_staerken_und_risiken(A, prop)
    if (box := slot.get("Cashflow")) is not None:
        with box:
            bereich_cashflow(b, f, t)
    if (box := slot.get("Finanzierung")) is not None:
        with box:
            bereich_finanzierung(A, ass, f, prop)
    if (box := slot.get("Steuern")) is not None:
        with box:
            bereich_steuern(A, ass, prop, t)
    if (box := slot.get("Entwicklung über Jahre")) is not None:
        with box:
            bereich_entwicklung_ueber_jahre(A, ass, prop)
    if (box := slot.get("Stresstests")) is not None:
        with box:
            bereich_stresstests(A, ass, prop)
    if (box := slot.get("Sanierungsfahrplan")) is not None:
        with box:
            bereich_sanierungsfahrplan(A, prop)
    if (box := slot.get("Maßnahmenplan")) is not None:
        with box:
            bereich_massnahmenplan(A, ass, prop)
    if (box := slot.get("Marktwert")) is not None:
        with box:
            bereich_marktwert(A, prop)
    if (box := slot.get("Zielpreise & Verhandlung")) is not None:
        with box:
            bereich_zielpreise_und_verhandlung(A, prop)
    if (box := slot.get("Lage")) is not None:
        with box:
            bereich_lage(f, prop)
    if (box := slot.get("Mietvergleich")) is not None:
        with box:
            bereich_mietvergleich(prop)
    if (box := slot.get("Bewertung & Fazit")) is not None:
        with box:
            bereich_bewertung_und_fazit(A)
    if (box := slot.get("Export")) is not None:
        with box:
            bereich_export(A, ass, prop)

    if (box := slot.get("WEG & Sonderumlagen")) is not None:
        with box:
            bereich_weg_und_sonderumlagen()
    if (box := slot.get("Dokumente")) is not None:
        with box:
            bereich_dokumente()
    if "Entscheidung" in slot.get("_bereich", ""):
        st.page_link(
            SEITEN_OBJ["Entscheidung"], label="Zur Kauf-Freigabe (Seite Entscheidung)", icon=":material/gavel:"
        )


def ergebnis_oben(A: FullAnalysis, prop: Property, ass: Assumptions, miet_delta: float, fest: str | None) -> None:
    """Kernfrage 1: Wie viel Geld bleibt monatlich übrig? Szenario, Betrag, Aufschlüsselung, Nebenwerte, Aktionen."""
    f, t = A.fin, A.tax
    abw = cashflow_fokus.abweichungen(
        (ss.prop.kaufpreis, prop.kaufpreis),
        miet_delta,
        (ss.ass.projection.mietsteigerung_pa, ass.projection.mietsteigerung_pa),
        (ss.ass.projection.kostensteigerung_pa, ass.projection.kostensteigerung_pa),
        (ss.ass.financing.eigenkapital, ass.financing.eigenkapital),
    )
    szenario = cashflow_fokus.szenario_titel(abw)
    if abw:
        szenario += " · " + "; ".join(f"{a.name}: {a.jetzt} statt {a.erfasst}" for a in abw)

    def aktionen() -> None:
        c1, c2 = st.columns(2)
        if not fest:
            c1.button(
                "Finanzierung bearbeiten",
                icon=":material/account_balance:",
                width="stretch",
                on_click=ss.__setitem__,
                args=("workspace_bereich", "Finanzierung"),
                key="aktion_finanzierung",
            )
        if c2.button("Szenario vergleichen", icon=":material/compare_arrows:", width="stretch", key="aktion_szenario"):
            ss[RECHNER_OBJEKT_LADEN] = True
            st.switch_page(SEITEN_OBJ["Investmentrechner"])

    cashflow_ansicht.cashflow_kopf(
        cashflow_fokus.cashflow_kopf(f, t.cf_nach_steuern_monat),
        cashflow_fokus.nebenwerte(f, t.cf_nach_steuern_monat, ass.financing.zinsbindung_jahre),
        szenario,
        aktionen,
    )


def entwicklung_oben(A: FullAnalysis, prop: Property, ass: Assumptions) -> None:
    """Kernfrage 2: Wie verändert sich das über die Jahre? Annahmen direkt am Diagramm, Vergleich mit der
    Ausgangsannahme auf derselben Skala."""
    cfg = verlauf.einstellungen()
    va = verlauf_annahmen()
    jahre = int(ss.get("vf_jahre") or cfg["standard_jahre"])
    neu = verlauf.jahreswerte(A.projection.get("zeilen", []), jahre)
    basis = None
    pr_alt = ss.ass.projection
    if neu and (
        abs(ass.projection.mietsteigerung_pa - pr_alt.mietsteigerung_pa) > 1e-9
        or abs(ass.projection.kostensteigerung_pa - pr_alt.kostensteigerung_pa) > 1e-9
    ):
        a_basis = ass.model_copy(deep=True)
        a_basis.projection.mietsteigerung_pa = pr_alt.mietsteigerung_pa
        a_basis.projection.kostensteigerung_pa = pr_alt.kostensteigerung_pa
        basis = verlauf.jahreswerte(projection.project(prop, a_basis)["zeilen"], jahre)

    def eingaben() -> None:
        c = st.columns([1, 1, 1.3], vertical_alignment="bottom")
        if ass.projection.mietsteigerung_modus == "jaehrlich":
            c[0].number_input(
                "Mietsteigerung (% pro Jahr)",
                -5.0,
                10.0,
                value=float(va["miete"]),
                step=0.5,
                format="%.1f",
                key="vf_miete",
                on_change=_verlauf_merken,
                args=("miete", "vf_miete"),
                help="Wie stark die Kaltmiete jedes Jahr steigt (Annahme). Ausgangswert aus den Einstellungen.",
            )
        else:
            c[0].caption("Mietsteigerung: " + projection.mietpfad_text(ass) + " (Seitenleiste → Prognose)")
        c[1].number_input(
            "Kostensteigerung (% pro Jahr)",
            -5.0,
            10.0,
            value=float(va["kosten"]),
            step=0.5,
            format="%.1f",
            key="vf_kosten",
            on_change=_verlauf_merken,
            args=("kosten", "vf_kosten"),
            help="Wie stark Hausgeld, Verwaltung und Rücklagen jedes Jahr steigen (Annahme).",
        )
        c[2].segmented_control(
            "Zeitraum",
            cfg["horizonte"],
            default=cfg["standard_jahre"],
            format_func=lambda n: f"{n} Jahre",
            key="vf_jahre",
        )
        if basis is not None:
            st.button(
                "Auf Ausgangsannahme zurücksetzen",
                icon=":material/restart_alt:",
                on_click=_verlauf_zuruecksetzen,
                key="vf_reset",
            )

    cashflow_ansicht.entwicklung(neu, basis, eingaben, "ana", A.projection.get("warnungen", []) if not neu else None)


KENNWERTE_JE_ZEILE = 3  # am Handy je zwei nebeneinander (CSS in design.py)


def kennwert_zeigen(k: objekt_dashboard.Kennwert, schluessel: str) -> None:
    """Eine Kennzahl: Wert groß, darunter Zeitraum/Steuerstand (und Herkunft, wenn nicht berechnet).

    Positive und negative Cashflows: grün mit Pfeil nach oben bzw. rot mit Pfeil nach unten (Farbe nie allein)."""
    zusatz = k.zeitraum + ("" if k.herkunft == objekt_dashboard.BERECHNET else f" · {k.herkunft}")
    farbe, pfeil = "off", "off"
    if k.vorzeichen and k.wert is not None:
        farbe, pfeil = ("green", "up") if k.wert >= 0 else ("red", "down")
    hilfe = f"**Berechnung:** {k.grundlage}"
    if k.glossar and (g := info(k.glossar)):
        hilfe += "\n\n" + g
    with st.container(key=f"kern_{schluessel}" if k.wichtig else None):
        titel = ampel_label(k.titel, k.wert, k.ampel) if k.ampel else k.titel
        st.metric(titel, k.text, delta=zusatz, delta_color=farbe, delta_arrow=pfeil, help=hilfe)


def investoren_kennzahlen_zeigen(A: FullAnalysis) -> None:
    """Die wichtigsten Kennzahlen in drei Gruppen; Kernkennzahlen hervorgehoben, Rechenweg je Gruppe aufklappbar."""
    for g, (gruppe, werte) in enumerate(objekt_dashboard.investoren_kennzahlen(A).items()):
        with st.container(border=True):
            st.markdown(f"#### {gruppe}")
            for i in range(0, len(werte), KENNWERTE_JE_ZEILE):
                zeile = werte[i : i + KENNWERTE_JE_ZEILE]
                for j, (col, k) in enumerate(zip(st.columns(KENNWERTE_JE_ZEILE), zeile, strict=False)):
                    with col:
                        kennwert_zeigen(k, f"{g}_{i + j}")
            with st.expander("Berechnungsgrundlagen"):
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Kennzahl": k.titel,
                                "Wert": k.text,
                                "Zeitraum": k.zeitraum,
                                "Herkunft": k.herkunft,
                                "Berechnung": k.grundlage,
                            }
                            for k in werte
                        ]
                    ),
                    hide_index=True,
                    width="stretch",
                )
    st.caption(
        "Hervorgehoben: Kernkennzahlen. Jahr 1 beruht auf deinen IST-Werten; *Prognose* = mit Annahmen gerechnet. "
        "Laufender Cashflow (frei verfügbar) und Vermögensaufbau (Tilgung, Wertsteigerung) stehen getrennt. "
        "„fehlt“ = Eingabe fehlt, nie als 0 gerechnet."
    )


def bereich_uebersicht(A: FullAnalysis, f: FinanceResult, prop: Property, t: TaxResult) -> None:
    """Bereich „Übersicht“: Zusammenfassungen, Diagramme, darunter die Details (Objekt-Dashboard, Teil 2).

    Die Datenqualität steht unter den Diagrammen; der Objekt-Kopf zeigt die Lücken bereits oben an."""
    investoren_kennzahlen_zeigen(A)
    vergleich = objekt_dashboard.lage_vergleich(
        zensus_lage(prop), marktwert_laden(ss.pid), (gespeicherter_abgleich(prop) or {}).get("abgerufen")
    )
    themen = objekt_dashboard.zusammenfassung(A, vergleich)
    for reihe in (list(themen)[:3], list(themen)[3:]):
        for col, thema in zip(st.columns(3), reihe, strict=False):
            with col.container(border=True):
                st.markdown(f"**{thema}**")
                for z in themen[thema]:
                    st.markdown(f"{z.titel}: **{z.wert}**", help=info(z.glossar) if z.glossar else None)
                if thema == "Lage":
                    st.caption(
                        "Abweichung in Klammern: eigener Wert gegenüber Vergleich. Zensus-Mieten (Bestandsmieten 2022) "
                        "einmalig unter *Lage* laden; Mietspiegel und Vergleichspreise unter *Entscheidung → "
                        "Marktwert* eintragen."
                    )
                if thema == "Risiko" and A.risiken:
                    st.markdown("\n".join(f"- {r}" for r in objekt_dashboard.risiken_kurz(A.risiken)))
                    st.caption("Volltext: *Risiken → Stärken & Risiken* oder unten „Risiken, Plausibilität …“.")

    c1, c2 = st.columns(2)
    with c1:
        teile, offen = objekt_dashboard.gesamtinvestition_teile(f)
        if teile:
            st.plotly_chart(charts.gesamtinvestition(teile), width="stretch")
        else:
            st.info("Gesamtinvestition: Kaufpreis fehlt.")
        if offen:
            st.caption("Noch offen (nicht als 0 gerechnet): " + ", ".join(offen) + ".")
    with c2:
        teile, hinweis = objekt_dashboard.finanzierungsstruktur(f)
        if teile:
            st.plotly_chart(charts.finanzierungsstruktur(teile), width="stretch")
        if hinweis:
            st.info("Finanzierungsstruktur: " + hinweis)

    c1, c2 = st.columns(2)
    einnahmen, ausgaben = objekt_dashboard.einnahmen_ausgaben(f, A.tax)
    fehlen = [n for n, w in einnahmen + ausgaben if w is None]
    with c1:
        if f.miete.R is None:
            st.info("Einnahmen und Ausgaben: Miete fehlt – bitte unter *Objekt erfassen* eintragen.")
        else:
            st.plotly_chart(
                charts.einnahmen_ausgaben(
                    [(n, w) for n, w in einnahmen if w],
                    [(n, w) for n, w in ausgaben if w is not None and w > 0],
                    None if fehlen else A.tax.cf_nach_steuern_monat,
                    "Anfänglicher Cashflow nach Steuern je Monat (Jahr 1)",
                ),
                width="stretch",
            )
            st.caption(
                "Steuern: geschätzte Steuerwirkung aus AfA, Zinsen und Werbungskosten (Erstattung steht bei den "
                "Einnahmen), laufend ohne einmalige Wirkung sofort abziehbarer Renovierung – vereinfachte Schätzung, "
                "keine Steuerberatung."
            )
            if fehlen:
                st.caption("Nicht enthalten, weil unbekannt: " + ", ".join(fehlen) + ".")
    with c2:
        teile, offen = objekt_dashboard.nebenkosten_teile(f.kosten)
        if teile:
            st.plotly_chart(charts.kaufnebenkosten(teile), width="stretch")
        else:
            st.info("Kaufnebenkosten: Kaufpreis fehlt.")
        if offen:
            st.caption("Noch offen (nicht als 0 gerechnet): " + ", ".join(offen) + ".")

    rows = A.projection.get("zeilen", [])
    if rows:
        c1, c2 = st.columns(2)
        c1.plotly_chart(charts.projection_cashflow(rows), width="stretch")
        c2.plotly_chart(charts.projection_wealth(rows), width="stretch")
    erg = cockpit.szenarien(prop, A.ass, cockpit.szenario_specs(db.kv_get(cockpit.EIGENE_SZENARIEN_KEY, {}) or {}))
    c1, c2 = st.columns(2)
    c1.plotly_chart(
        charts.szenarien_cashflow(
            [e.name for e in erg], [e.cf_monat for e in erg], [e.cf_nach_steuern_monat for e in erg]
        ),
        width="stretch",
    )
    if rows:
        c2.plotly_chart(charts.amortization_chart(rows), width="stretch")
    st.caption("Szenarien wie im *Investmentrechner* (dort anpassbar); Diagramme mit Tooltips beim Überfahren.")

    datenqualitaet_box(prop, A)
    with st.expander("Risiken, Plausibilität, Einheiten und Annahmen"):
        bereich_details(A, f, prop, t)


def bereich_details(A: FullAnalysis, f: FinanceResult, prop: Property, t: TaxResult) -> None:
    """Bisherige Übersicht: Risiken, Plausibilitätsprüfung, Objektfakten, Einheiten, Annahmen."""
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Risiken & Hinweise**")
        for r in A.risiken or ["Keine automatisch erkannten Risiken – manuelle Prüfung bleibt nötig."]:
            st.markdown(design.marke(design.WARNUNG, r))
        if A.befunde:
            st.markdown("**Plausibilitätsprüfung**")
            for x in A.befunde:
                stufe = {"fehler": design.RISIKO, "warnung": design.WARNUNG, "info": design.INFO}[x["schwere"]]
                st.markdown(design.marke(stufe, f"**{x['feld']}**: {x['text']}"))
    with c2:
        objekt_fakten(prop)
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


def bereich_kennzahlen(A: FullAnalysis, ass: Assumptions, prop: Property) -> None:
    """Alle Rendite- und Wirtschaftlichkeitskennzahlen mit Formel und Erklärung, dazu Meilensteine (5–30 Jahre)."""
    rows = A.projection.get("zeilen", [])
    ex = verkauf.berechnen(prop, ass, A.fin, zeilen=rows) if rows else None
    liste = kennzahlen.uebersicht(A, rows, ex)
    for gruppe in (kennzahlen.RENDITE, kennzahlen.WIRTSCHAFTLICHKEIT):
        st.markdown(f"#### {gruppe}")
        st.table(  # statisch: lange Formeln und Erklärungen brechen um statt abgeschnitten zu werden
            pd.DataFrame(
                [
                    {
                        "Kennzahl": k.name,
                        "Wert": kennzahlen.anzeige(k),
                        "Formel": k.formel,
                        "Eingangswerte": k.eingaben,
                        "Bedeutung": k.erklaerung + (f" ({k.hinweis})" if k.hinweis else ""),
                    }
                    for k in liste
                    if k.gruppe == gruppe
                ]
            ).set_index("Kennzahl")
        )
    st.caption(
        "Werte aus denselben Rechenfunktionen wie Übersicht, Bericht und Export. „–“ = Eingabe fehlt, nie als 0 "
        "gerechnet. Steuern sind eine vereinfachte Schätzung, keine Steuerberatung."
    )
    st.markdown("#### Meilensteine bei Verkauf")
    ms = kennzahlen.meilensteine(rows, ex)
    if not ms:
        st.info("Keine Prognose möglich – Kaufpreis, Miete und Finanzierung erfassen.")
        return
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Nach Jahren": m.jahr,
                    "Kum. Cashflow n. St. (realisiert)": eur(m.kum_cf_nach_steuern, 0),
                    "Nettoerlös Verkauf (realisiert)": eur(m.nettoerloes, 0),
                    "Gesamtergebnis (realisiert)": eur(m.gesamtergebnis, 0),
                    "Wert (geschätzt)": eur(m.wert, 0),
                    "Wertsteigerung (nicht realisiert)": eur(m.wertsteigerung, 0),
                    "Restschuld": eur(m.restschuld, 0),
                    "Equity (nicht realisiert)": eur(m.equity, 0),
                    "DSCR": kennzahlen.dscr_text(m),
                    "IRR": pct(m.irr) if m.irr is not None else "–",
                    "EK-Multiplikator": num(m.multiplikator, 2) if m.multiplikator is not None else "–",
                }
                for m in ms
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    st.caption(
        "Realisiert = Geld, das tatsächlich fließt (Cashflows nach Steuern, Nettoerlös nach Verkaufskosten, "
        "Restschuld, Vorfälligkeit und Steuer). Nicht realisiert = Wertsteigerung und Equity, solange du nicht "
        "verkaufst. Gesamtergebnis = Nettoerlös + kumulierter Cashflow − eingesetztes Eigenkapital. Annahmen: "
        + "; ".join(ex.annahmen[:3] if ex else [])
    )


def bereich_staerken_und_risiken(A: FullAnalysis, prop: Property) -> None:
    """Bereich „Stärken & Risiken“ der Analyse."""
    staerken_risiken_tab(prop, A)


def bereich_cashflow(b: OperatingCosts, f: FinanceResult, t: TaxResult) -> None:
    """Bereich „Cashflow“ der Analyse."""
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


def bereich_finanzierung(A: FullAnalysis, ass: Assumptions, f: FinanceResult, prop: Property) -> None:
    """Bereich „Finanzierung“ der Analyse."""
    k = f.kosten
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Erwerbskosten**")
        st.dataframe(
            pd.DataFrame(
                [
                    {"Position": "Kaufpreis", "Betrag": eur(k.kaufpreis)},
                    {"Position": f"Grunderwerbsteuer ({pct(k.grest_quote)})", "Betrag": eur(k.grest)},
                    {"Position": "Notar inkl. Grundschuld (Schätzung)", "Betrag": eur(k.notar)},
                    {"Position": "Grundbuchamt (Schätzung)", "Betrag": eur(k.grundbuch)},
                    {"Position": f"Provision ({k.provision_status})", "Betrag": eur(k.provision)},
                    {"Position": "Weitere Erwerbskosten", "Betrag": eur(k.weitere)},
                    {"Position": "Gesamte Erwerbskosten K", "Betrag": eur(k.gesamt)},
                    {"Position": "Renovierung (gesonderter Bedarf)", "Betrag": eur(f.renovierung)},
                    {
                        "Position": "Finanzierungsnebenkosten und Bereitstellungszinsen",
                        "Betrag": eur(f.finanzierungskosten_einmalig),
                    },
                    {"Position": "Gesamtkapitalbedarf", "Betrag": eur(f.gesamtkapitalbedarf)},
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
                        "Kennzahl": f"Zinsen bis Ende Zinsbindung ({ass.financing.zinsbindung_jahre} J.)",
                        "Wert": eur(f.zinsen_zinsbindung, 0),
                    },
                    {"Kennzahl": "Zinsen bis Volltilgung (mit Anschlusszins)", "Wert": eur(f.zinsen_gesamt, 0)},
                    {"Kennzahl": "Bereitstellungszinsen (einmalig)", "Wert": eur(f.bereitstellungszinsen, 0)},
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
                    {
                        "Kennzahl": f"Gleiche Rate nach Zinsbindung bis Zins (bei "
                        f"{pct(ass.financing.anschluss_tilgung, 1)} Tilgung)",
                        "Wert": pct(A.projection.get("kennzahlen", {}).get("zins_gleiche_rate")),
                    },
                    {
                        "Kennzahl": "Jeder Prozentpunkt mehr Anschlusszins kostet",
                        "Wert": (
                            eur(A.projection["kennzahlen"]["mehrkosten_je_prozent_monat"], 0) + " / Monat"
                            if A.projection.get("kennzahlen", {}).get("mehrkosten_je_prozent_monat") is not None
                            else "–"
                        ),
                    },
                    {"Kennzahl": "Debt Yield", "Wert": pct(f.debt_yield)},
                ]
            ),
            hide_index=True,
            width="stretch",
        )
    bauzins_panel(ass)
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
    bank_sicht_abschnitt(prop, A)


def _pp(diff: float) -> str:
    """Zinsabstand als Prozentpunkte, deutsch formatiert (z. B. „+0,45 Pp.“)."""
    return f"{diff * 100:+.2f}".replace(".", ",") + " Pp."


def bauzins_panel(ass: Assumptions) -> None:
    """Eigener Sollzins gegen den Bundesbank-Durchschnitt (Abruf und Vergleich in ``realestate.bauzinsen``)."""
    st.markdown("**Marktvergleich Bauzinsen (Bundesbank)**")
    c1, c2 = st.columns([3, 1])
    erzwingen = c2.button("Aktualisieren", key="bauzins_refresh")
    if not (db.kv_get("auto_abgleich", True) or erzwingen):
        c1.caption("Automatischer Abgleich ist in den Einstellungen ausgeschaltet – „Aktualisieren“ holt die Werte.")
        return
    daten, fehler = bauzinsen.laden(db.marktdaten_get, db.marktdaten_put, erzwingen=erzwingen)
    if fehler:
        c1.caption(fehler)
    if daten is None:
        return
    bindung = ass.financing.zinsbindung_jahre
    reihe = bauzinsen.passende_reihe(daten, bindung)
    k = st.columns(3)
    k[0].metric("Dein Sollzins", pct(ass.financing.sollzins, 2))
    if reihe is not None and reihe.aktuell is not None:
        vj = reihe.vor(12)
        k[1].metric(
            f"Ø Effektivzins {reihe.bezeichnung}",
            pct(reihe.aktuell, 2),
            delta=f"{_pp(reihe.aktuell - vj)} zum Vorjahr" if vj is not None else None,
            delta_color="inverse",
            help=f"Neugeschäft im Monat {reihe.monat}",
        )
        k[2].metric("Abstand", _pp(ass.financing.sollzins - reihe.aktuell))
        st.caption(f"Einordnung: {bauzinsen.einordnung(ass.financing.sollzins, reihe)}.")
    else:
        k[1].metric("Ø Effektivzins", "unbekannt", help=f"Keine Reihe für {bindung} Jahre Zinsbindung")
    with st.expander("Alle Zinsbindungen"):
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Zinsbindung": r.bezeichnung,
                        "Monat": r.monat or "–",
                        "Effektivzins": pct(r.aktuell, 2) if r.aktuell is not None else "unbekannt",
                        "Vorjahresmonat": pct(r.vor(12), 2) if r.vor(12) is not None else "–",
                    }
                    for r in daten.reihen
                ]
            ),
            hide_index=True,
            width="stretch",
        )
    st.caption(
        f"Quelle: {daten.quelle}; abgerufen {datetime.fromisoformat(daten.abgerufen):%d.%m.%Y}. Effektivzins inkl. "
        "Nebenkosten, Durchschnitt aller privaten Haushalte (überwiegend Eigennutzer) – Kapitalanleger zahlen oft "
        "etwas mehr. Vergleichsmaßstab, kein Angebot."
    )


def bereich_steuern(A: FullAnalysis, ass: Assumptions, prop: Property, t: TaxResult) -> None:
    """Bereich „Steuern“ der Analyse."""
    if hinweis := tarif_hinweis(ass.tax.tarifjahr):
        st.markdown(design.marke(design.KNAPP, f"Tarifjahr {ass.tax.tarifjahr}: {hinweis}"))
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
        st.caption(":material/info: " + w)
    steuer_spielraum_abschnitt(prop, ass, A)


def bereich_entwicklung_ueber_jahre(A: FullAnalysis, ass: Assumptions, prop: Property) -> None:
    """Bereich „Entwicklung über Jahre“ der Analyse."""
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
        vermoegenszuwachs_zeile(kz)
        hochrechnung_abschnitt(rows, prop.wohnflaeche)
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
        if prop.massnahmen:
            show.insert(7, "Maßnahmen", df["massnahmen_kosten"])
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
                    + (["Maßnahmen"] if prop.massnahmen else [])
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
        exit_abschnitt(prop, ass, A, rows)


def sensitivitaet_abschnitt(prop: Property, ass: Assumptions) -> None:
    """Tornado: welche Annahme bewegt den Cashflow am stärksten (Rechnung in ``stress.sensitivitaet``)."""
    st.markdown("##### Was bewegt den Cashflow am stärksten?")
    s = sensitivitaet(prop, ass)
    for h in s.hinweise:
        st.caption(h)
    if s.basis is None:
        return
    fertig = [h for h in s.hebel if h.cf_unguenstig is not None and h.cf_guenstig is not None]
    if fertig:
        st.plotly_chart(
            charts.tornado(
                [f"{h.name} ({h.variation})" for h in fertig],
                [h.cf_unguenstig for h in fertig if h.cf_unguenstig is not None],
                [h.cf_guenstig for h in fertig if h.cf_guenstig is not None],
                s.basis,
                s.kennzahl,
            ),
            width="stretch",
        )
        top = fertig[0]
        st.markdown(
            f"Größter Hebel: **{top.name}** – {top.variation} verschiebt den {s.kennzahl} um "
            f"**{eur(top.spanne)}/Monat** (zwischen {eur(top.cf_unguenstig)} und {eur(top.cf_guenstig)})."
        )
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Annahme": h.name,
                    "Variation": h.variation,
                    "ungünstig €/Monat": h.cf_unguenstig,
                    "günstig €/Monat": h.cf_guenstig,
                    "Spanne €/Monat": h.spanne,
                }
                for h in s.hebel
            ]
        ),
        hide_index=True,
        width="stretch",
        column_config={
            c: st.column_config.NumberColumn(format="%.2f")
            for c in ("ungünstig €/Monat", "günstig €/Monat", "Spanne €/Monat")
        },
    )
    st.caption(
        f"Ausgangswert {s.kennzahl}: {eur(s.basis)}/Monat. Jede Zeile verändert nur eine Annahme. "
        "Größen der Abweichungen: `config/defaults.json → sensitivitaet`."
    )


def bereich_stresstests(A: FullAnalysis, ass: Assumptions, prop: Property) -> None:
    """Bereich „Stresstests“ der Analyse."""
    sensitivitaet_abschnitt(prop, ass)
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
    montecarlo_abschnitt(prop, ass, A)


def bereich_sanierungsfahrplan(A: FullAnalysis, prop: Property) -> None:
    """Bereich „Sanierungsfahrplan“ der Analyse."""
    sanierung_tab(prop, A)


def bereich_massnahmenplan(A: FullAnalysis, ass: Assumptions, prop: Property) -> None:
    """Bereich „Maßnahmenplan“: geplante Maßnahmen mit Wirkung auf Cashflow, Steuer und Rendite der Prognose."""
    o, pr = ass.operating, ass.projection
    st.caption(
        "Plane Sanierungen und Modernisierungen: Kosten in heutigen Preisen (ohne Puffer), Jahr der Prognose, "
        "Mehrmiete pro Monat und Einsparung pro Jahr ab dem Folgejahr. Bezahlt wird aus Eigenmitteln im "
        f"Maßnahmenjahr; Kostenpuffer {pct(o.massnahmen_puffer_quote, 0)} (Seitenleiste „Kosten & Rücklagen“) und "
        f"Kostensteigerung {pct(pr.kostensteigerung_pa, 1)} p. a. kommen dazu. Alles Schätzungen – Angebote einholen."
    )
    spalten = list(Investitionsmassnahme.model_fields)
    df = pd.DataFrame([m.model_dump() for m in prop.massnahmen], columns=spalten)
    neu = st.data_editor(
        df,
        num_rows="dynamic",
        width="stretch",
        key="massnahmen_editor",
        column_config={
            "name": st.column_config.TextColumn("Maßnahme", required=True),
            "kosten": st.column_config.NumberColumn("Kosten € (heute)", min_value=0.0, step=500.0),
            "jahr": st.column_config.NumberColumn("Jahr", min_value=1, max_value=60, step=1, default=1),
            "prioritaet": st.column_config.SelectboxColumn(
                "Priorität", options=massnahmen.prioritaeten(), default="mittel"
            ),
            "mietsteigerung_monat": st.column_config.NumberColumn(
                "Mehrmiete €/Monat", min_value=0.0, step=10.0, default=0.0
            ),
            "einsparung_jahr": st.column_config.NumberColumn(
                "Einsparung €/Jahr", min_value=0.0, step=50.0, default=0.0, help="nur was beim Eigentümer ankommt"
            ),
            "energieeinsparung_kwh": st.column_config.NumberColumn(
                "Energie kWh/Jahr", min_value=0.0, step=100.0, help="nur zur Information"
            ),
            "steuer": st.column_config.SelectboxColumn(
                "Steuerlich",
                options=list(massnahmen.STEUERARTEN),
                default=massnahmen.ERHALTUNG,
                help="erhaltung = sofort abziehbar, herstellung = über die AfA",
            ),
        },
    )
    liste = []
    for r in neu.to_dict("records"):
        werte = {k: none_if_nan(v) for k, v in r.items()}
        if not werte.get("name"):
            continue
        werte["jahr"] = int(werte.get("jahr") or 1)
        for k, standard in (("mietsteigerung_monat", 0.0), ("einsparung_jahr", 0.0)):
            werte[k] = werte.get(k) or standard
        werte["prioritaet"] = werte.get("prioritaet") or "mittel"
        werte["steuer"] = werte.get("steuer") or massnahmen.ERHALTUNG
        liste.append(Investitionsmassnahme.model_validate(werte))
    if liste != prop.massnahmen:
        if st.button("Maßnahmenplan übernehmen und neu rechnen", key="massnahmen_save", icon=":material/save:"):
            ss.prop.massnahmen = liste
            if ss.pid:
                save_current()
            st.rerun()
        st.caption("Änderungen wirken erst nach „übernehmen“ auf die Prognose.")
    if not prop.massnahmen:
        st.info("Noch keine Maßnahmen geplant. Zeile hinzufügen, Werte eintragen und übernehmen.")
        return

    zeilen = massnahmen.uebersicht(prop.massnahmen, o.massnahmen_puffer_quote, pr.kostensteigerung_pa)
    rows = (A.projection or {}).get("zeilen", [])
    c = st.columns(4)
    c[0].metric("Kosten inkl. Puffer (heute)", eur(sum(z.kosten_mit_puffer or 0.0 for z in zeilen), 0))
    c[1].metric("Kosten in den Maßnahmenjahren", eur(sum(r.get("massnahmen_kosten", 0.0) for r in rows), 0))
    c[2].metric("Mehrmiete €/Monat (heute)", eur(sum(m.mietsteigerung_monat for m in prop.massnahmen), 0))
    kennz = (A.projection or {}).get("kennzahlen", {})
    c[3].metric("IRR Eigenkapital (mit Plan)", pct(kennz.get("eigenkapitalrendite_irr")))
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Priorität": z.prioritaet,
                    "Jahr": z.jahr,
                    "Maßnahme": z.name,
                    "Steuerlich": z.steuer,
                    "Kosten heute": eur(z.kosten_heute, 0) if z.kosten_heute is not None else "fehlt",
                    "inkl. Puffer": eur(z.kosten_mit_puffer, 0) if z.kosten_mit_puffer is not None else "fehlt",
                    "im Maßnahmenjahr": eur(z.kosten_im_jahr, 0) if z.kosten_im_jahr is not None else "fehlt",
                    "Ertrag €/Jahr": eur(z.ertrag_jahr, 0),
                    "Rendite": pct(z.rendite) if z.rendite is not None else "–",
                    "Amortisation": f"{num(z.amortisation_jahre, 1)} J." if z.amortisation_jahre else "keine",
                    "Energie kWh/Jahr": num(z.energieeinsparung_kwh, 0) if z.energieeinsparung_kwh else "–",
                }
                for z in zeilen
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    st.caption(
        "Rendite = (Mehrmiete × 12 + Einsparung) ÷ Kosten inkl. Puffer; Amortisation = Kehrwert (statisch, "
        "ohne Steuer und Finanzierung). Die Wirkung auf Cashflow und IRR steht unter Finanzierung → "
        "Entwicklung über Jahre (Spalte „Maßnahmen“)."
    )
    for h in (A.projection or {}).get("warnungen", []):
        if "„" in h or "anschaffungsnah" in h:
            st.warning(h, icon=":material/info:")


def bereich_marktwert(A: FullAnalysis, prop: Property) -> None:
    """Bereich „Marktwert“ der Analyse."""
    marktwert_tab(prop, A)


def bereich_zielpreise_und_verhandlung(A: FullAnalysis, prop: Property) -> None:
    """Bereich „Zielpreise & Verhandlung“ der Analyse."""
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
    verhandlung_abschnitt(prop, A)
    st.markdown("#### Schriftliches Kaufpreisangebot")
    kaufpreisangebot_abschnitt()


def bereich_lage(f: FinanceResult, prop: Property) -> None:
    """Bereich „Lage“ der Analyse."""
    location_tab(prop, f.kaufpreisfaktor)


def bereich_mietvergleich(prop: Property) -> None:
    """Bereich „Mietvergleich“ der Analyse."""
    rent_tab(prop)


def bereich_bewertung_und_fazit(A: FullAnalysis) -> None:
    """Bereich „Bewertung & Fazit“ der Analyse."""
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


def bereich_export(A: FullAnalysis, ass: Assumptions, prop: Property) -> None:
    """Bereich „Export“ der Analyse."""
    vergleich = [json.loads(r["results_json"])["zusammenfassung"] for r in db.latest_analyses()]
    md = markdown_report(
        A, vergleich, risiko_punkte(prop, A), cockpit.szenario_specs(db.kv_get(cockpit.EIGENE_SZENARIEN_KEY, {}) or {})
    )
    c = st.columns(4)
    c[0].download_button("Report (Markdown)", md, file_name=f"{prop.name}.md", icon=":material/download:")
    c[1].download_button("JSON", json_export(A), file_name=f"{prop.name}.json", icon=":material/download:")
    c[2].download_button(
        "Prognose (CSV)", csv_projection(A), file_name=f"{prop.name}_prognose.csv", icon=":material/download:"
    )
    label = c[3].text_input("Versions-Label", value=f"Analyse {date.today():%d.%m.%Y}")
    if st.button("Analyse versioniert speichern", type="primary", icon=":material/save:"):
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


def bereich_weg_und_sonderumlagen() -> None:
    """Bereich „WEG & Sonderumlagen“ der Analyse."""
    weg_tab()


def bereich_dokumente() -> None:
    """Bereich „Dokumente“ der Analyse."""
    dokumente_abschnitt()
    st.caption("Exposés, Links und Mails mit automatischer Auswertung: Seite „Objekt erfassen → Link & Dateien“.")


def vermoegenszuwachs_zeile(kz: dict) -> None:
    """Vermögenszuwachs pro Jahr mit und ohne Wertsteigerung (Jahr 1 und Durchschnitt)."""
    if kz.get("vermoegenszuwachs_jahr1") is None:
        return
    c = st.columns(4)
    hilfe = "Wertänderung + Tilgung + Cashflow nach Steuern"
    c[0].metric("Vermögenszuwachs Jahr 1", eur(kz["vermoegenszuwachs_jahr1"], 0), help=hilfe)
    c[1].metric(
        "ohne Wertsteigerung", eur(kz["vermoegenszuwachs_jahr1_ohne_wert"], 0), help="Tilgung + Cashflow nach Steuern"
    )
    c[2].metric("Vermögenszuwachs Ø pro Jahr", eur(kz["vermoegenszuwachs_schnitt"], 0), help=hilfe)
    c[3].metric("Ø ohne Wertsteigerung", eur(kz["vermoegenszuwachs_schnitt_ohne_wert"], 0))


def hochrechnung_abschnitt(rows: list[dict], wohnflaeche: float | None) -> None:
    """Kennzahlen für ein frei gewähltes Jahr (wie „Kennzahlen in der Zukunft“ der immocation-Excel)."""
    jahre = [r["kalenderjahr"] for r in rows]
    st.markdown("**Hochrechnung für ein Jahr**")
    wahl = st.select_slider("Jahr", jahre, value=jahre[min(len(jahre) - 1, 9)], key="hochrechnung_jahr")
    r = rows[jahre.index(wahl)]
    c = st.columns(4)
    c[0].metric(
        "Nettokaltmiete / Monat",
        eur(r["miete_monat"], 0),
        help=f"{num(r['miete_monat'] / wohnflaeche, 2)} €/m²" if wohnflaeche else None,
    )
    c[1].metric(
        "Wert (Jahresende)",
        eur(r["wert"], 0),
        help=f"{eur(r['wert'] / wohnflaeche, 0)} je m²" if wohnflaeche else None,
    )
    c[2].metric("Cashflow vor Steuern / Monat", eur(r["cf_vor_monat"], 0))
    c[3].metric("Cashflow nach Steuern / Monat", eur(r["cf_nach_monat"], 0))
    st.caption(
        f"Jahr {r['jahr']} nach dem Kauf · Restschuld {eur(r['restschuld'], 0)} · Nettovermögen "
        f"{eur(r['nettovermoegen'], 0)} · Zinssatz {pct(r['zinssatz'], 2)}"
    )


def fest_titel(fest: str | None) -> str:
    return design.WORKSPACE_SEITEN.get(fest, "Analyse") if fest else "Analyse"


def workspace_slots(fest: str | None = None) -> dict:
    """Bereichsauswahl des Objekt-Workspace (Roadmap #23); liefert Container je sichtbarem Unterreiter.

    Mit ``fest`` ist der Bereich vorgegeben und die Auswahl entfällt."""
    bereich = fest or (
        st.segmented_control(
            "Bereich",
            list(design.WORKSPACE),
            default="Übersicht",
            format_func=lambda b: f"{design.WORKSPACE_ICONS[b]} {b}",
            key="workspace_bereich",
            label_visibility="collapsed",
        )
        or "Übersicht"
    )  # Abwählen führt zurück zur Übersicht
    namen = design.WORKSPACE[bereich]
    container = st.tabs(namen) if len(namen) > 1 else [st.container()]
    return {**dict(zip(namen, container, strict=True)), "_bereich": bereich}


def verhandlung_abschnitt(prop: Property, A) -> None:  # noqa: ANN001
    """Verhandlungsassistent (Roadmap #16): Preisgrenzen, belegte Argumente, Angebotsentwurf ohne Versand."""
    r = A.verhandlung
    st.markdown("#### Verhandlungsrahmen")
    if ss.pid:
        gespeichert = (db.kv_get(f"verhandlung:{ss.pid}", {}) or {}).get("max_eigenzuschuss_monat")
        ez = st.number_input(
            "Maximaler Eigenzuschuss nach Steuern € / Monat (leer = Cashflow-neutral)",
            0.0,
            value=gespeichert,
            step=25.0,
            key="vh_ez",
        )
        if (ez or None) != gespeichert:
            db.kv_set(f"verhandlung:{ss.pid}", {"max_eigenzuschuss_monat": ez or None})
            st.rerun()
    c = st.columns(3)
    c[0].metric("Erstangebot", eur(r.erstangebot, 0))
    c[1].metric("Zielpreis", eur(r.zielpreis, 0))
    c[2].metric(
        "Abbruchgrenze",
        eur(r.abbruchgrenze, 0),
        help=f"bestimmt durch: {r.abbruch_grund}",
    )
    if r.abstand_abbruch is not None:
        if r.abstand_abbruch > 0:
            st.warning(
                f"Angebotspreis {eur(r.kaufpreis, 0)} liegt {eur(r.abstand_abbruch, 0)} über der Abbruchgrenze "
                f"({r.abbruch_grund}).",
                icon=":material/block:",
            )
        else:
            st.success(
                f"Angebotspreis liegt {eur(-r.abstand_abbruch, 0)} unter der Abbruchgrenze.",
                icon=":material/check_circle:",
            )
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Grenze": "Marktwert unten / Mitte / oben",
                    "Preis": " / ".join(eur(x, 0) for x in (r.marktwert_unten, r.marktwert_mitte, r.marktwert_oben)),
                },
                {
                    "Grenze": f"Mindestrendite {pct(ziele()['bruttorendite_min'], 0)}",
                    "Preis": eur(r.preis_rendite_min, 0),
                },
                {
                    "Grenze": f"Bevorzugte Rendite {pct(ziele()['bruttorendite_bevorzugt'], 0)}",
                    "Preis": eur(r.preis_rendite_bevorzugt, 0),
                },
                {"Grenze": "CF-neutral vor Steuern", "Preis": eur(r.cf_neutral_vor, 0)},
                {"Grenze": "CF-neutral nach Steuern", "Preis": eur(r.cf_neutral_nach, 0)},
                {
                    "Grenze": f"Max. Eigenzuschuss {eur(r.max_eigenzuschuss_monat, 0)}/Monat nach Steuern"
                    if r.max_eigenzuschuss_monat
                    else "Max. Eigenzuschuss (nicht gesetzt)",
                    "Preis": eur(r.preis_eigenzuschuss, 0),
                },
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    st.markdown("**Belegte Argumente**")
    if r.argumente:
        st.dataframe(
            pd.DataFrame(
                [
                    {"Argument": a.text, "Beleg": a.beleg, "Wirkung": eur(a.betrag, 0) if a.betrag else ""}
                    for a in r.argumente
                ]
            ),
            hide_index=True,
            width="stretch",
        )
    else:
        st.caption("Keine belegten Argumente aus den vorhandenen Daten – Unterlagen und Besichtigung ergänzen.")
    entwurf = verhandlung.angebotsentwurf(prop, r)
    if entwurf:
        with st.expander("Angebotsentwurf (zum Kopieren – wird nie automatisch versendet)"):
            st.code(entwurf, language=None)
    for h in r.hinweise:
        st.caption(":material/info: " + h)
    st.caption(
        f"Break-even-Miete: {eur(A.fin.break_even_miete)}/Monat. Alle Grenzen numerisch gelöst mit denselben Annahmen."
    )


def sanierung_laden(pid: int | None) -> sanierung.SanierungsEingaben:
    raw = db.kv_get(f"sanierung:{pid}") if pid else None
    return sanierung.SanierungsEingaben.model_validate(raw) if raw else sanierung.SanierungsEingaben()


def steuer_laden(pid: int | None) -> steueroptimierung.SteuerEingaben:
    if f"steuer:{pid}" in ss:
        return ss[f"steuer:{pid}"]
    raw = db.kv_get(f"steuer:{pid}") if pid else None
    return steueroptimierung.SteuerEingaben.model_validate(raw) if raw else steueroptimierung.SteuerEingaben()


def steuer_spielraum_abschnitt(prop: Property, ass: Assumptions, A) -> None:  # noqa: ANN001
    """Roadmap #18: Gestaltungsspielräume (Logik in realestate.steueroptimierung)."""
    so = steueroptimierung
    t = A.tax
    st.divider()
    st.markdown("#### Steuerliche Spielräume")
    st.caption(so.GRUNDLAGE)
    e = steuer_laden(ss.pid)
    with (
        st.expander("Angaben für die Steuerplanung (Gutachten, Neubau, Denkmal, Finanzierungskosten)"),
        st.form(f"steuer_form_{ss.pid}"),
    ):
        c = st.columns(3)
        rnd = c[0].number_input(
            "Restnutzungsdauer laut Gutachten (Jahre)",
            min_value=0,
            max_value=100,
            value=e.rnd_gutachten_jahre or 0,
            help="0 = kein Gutachten",
        )
        fnk = c[1].number_input(
            "Grundschuldkosten € (in Notar/Grundbuch enthalten)",
            min_value=0.0,
            value=float(e.finanzierungsnebenkosten or 0.0),
            step=100.0,
            help="Notar und Grundbuch für die Grundschuld – steckt in den Erwerbskosten und wird hier nur steuerlich "
            "umgebucht (sofort abziehbar statt AfA). Bankgebühren und Bereitstellungszinsen trägst du unter "
            "Finanzierung ein; die rechnet das Tool schon im ersten Jahr ab. 0 = unbekannt",
        )
        erh = c[2].number_input(
            "Weitere Erhaltung in den ersten 3 Jahren € (brutto)",
            min_value=0.0,
            value=float(e.erhaltung_geplant_3j or 0.0),
            step=500.0,
            help="zusätzlich zur Renovierung aus der Finanzierung",
        )
        c = st.columns(3)
        bb = c[0].date_input("Baubeginn (nur Neubau)", value=e.baubeginn, format="DD.MM.YYYY")
        efj = c[1].checkbox("Erwerb bis Ende des Fertigstellungsjahres", e.erwerb_im_fertigstellungsjahr)
        dkb = c[2].checkbox("Denkmal-Bescheinigung liegt vor", e.denkmal_bescheinigung)
        dkm = st.number_input(
            "Begünstigte Denkmal-Maßnahmen € (nach Abschluss des Kaufvertrags)",
            min_value=0.0,
            value=float(e.denkmal_massnahmen or 0.0),
            step=1000.0,
        )
        if st.form_submit_button("Übernehmen"):
            e = so.SteuerEingaben(
                rnd_gutachten_jahre=int(rnd) or None,
                baubeginn=bb,
                erwerb_im_fertigstellungsjahr=efj,
                denkmal_bescheinigung=dkb,
                denkmal_massnahmen=dkm or None,
                finanzierungsnebenkosten=fnk or None,
                erhaltung_geplant_3j=erh or None,
            )
            ss[f"steuer:{ss.pid}"] = e
            if ss.pid:
                db.kv_set(f"steuer:{ss.pid}", json.loads(e.model_dump_json()))
            else:
                st.info("Objekt speichern, damit diese Angaben erhalten bleiben.")
    satz = so.steuersatz_profil(ass.tax)
    rows = A.projection.get("zeilen", [])

    st.markdown("**Aufteilung Gebäude / Boden**")
    auf = so.kaufpreisaufteilung(
        A.fin.kosten.kaufpreis,
        A.fin.kosten.gesamt,
        prop.inventar_kaufpreis,
        marktwert.bodenwert(marktwert_laden(ss.pid), objekt_kontext(ss.pid).get("mea_quote")),
        ass.tax.gebaeudeanteil,
    )
    if auf.gebaeudeanteil is not None:
        k = st.columns(3)
        k[0].metric("Gebäudeanteil laut Bodenwert", pct(auf.gebaeudeanteil, 1))
        k[1].metric("Gebäudeanteil in den Einstellungen", pct(auf.gebaeudeanteil_profil, 1))
        k[2].metric(
            "AfA pro Jahr – Unterschied",
            eur((auf.mehr_afa_basis or 0.0) * t.afa_satz, 0),
            help="(AfA-Basis laut Bodenwert − AfA-Basis laut Einstellung) × AfA-Satz",
        )
        if abs(auf.gebaeudeanteil - auf.gebaeudeanteil_profil) >= 0.005 and st.button(
            f"Gebäudeanteil {pct(auf.gebaeudeanteil, 1)} in die Rechnung übernehmen", key="geb_anteil"
        ):
            ss.ass.tax.gebaeudeanteil = round(auf.gebaeudeanteil, 3)
            st.rerun()
    for h in auf.hinweise:
        st.caption(h)

    st.markdown("**AfA-Varianten**")
    basis = (t.afa_basis or 0.0) + t.renovierung_aktiviert
    varianten = so.afa_varianten(prop, basis or None, e)
    if not varianten:
        st.info("AfA-Basis unbekannt – Kaufpreis fehlt.")
    else:
        n = int(so.einstellungen().get("vergleich_jahre", 10))
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Variante": v.name,
                        "Rechtsgrundlage": v.rechtsgrundlage,
                        "Status": "✓ gerechnet" if v.zulaessig else "– nicht erfüllt",
                        "AfA Jahr 1": eur(v.jahr1, 0) if v.zulaessig else "–",
                        f"AfA {n} Jahre": eur(v.summe, 0) if v.zulaessig else "–",
                        f"Steuerersparnis {n} J.": eur(v.summe * satz, 0) if v.zulaessig else "–",
                        "Voraussetzung": v.voraussetzung,
                    }
                    for v in varianten
                ]
            ),
            hide_index=True,
            width="stretch",
        )
        st.caption(
            f"Steuerersparnis vereinfacht mit Grenzsteuersatz {pct(satz, 1)}. Die Entwicklung über Jahre rechnet "
            "weiter mit der regulären AfA."
        )
        for v in varianten:
            if v.zulaessig and v.hinweis:
                st.caption(f"{v.name}: {v.hinweis}")

    st.markdown("**15-%-Grenze für Renovierung in den ersten 3 Jahren**")
    a = so.anschaffungsnah(t.afa_basis, A.fin.renovierung, e.erhaltung_geplant_3j)
    if a is None:
        st.info("Grenze nicht berechenbar – AfA-Basis unbekannt.")
    else:
        k = st.columns(3)
        k[0].metric("Grenze (brutto)", eur(a.grenze_brutto, 0), help=f"15 % von {eur(t.afa_basis, 0)} zzgl. USt")
        k[1].metric("Bereits geplant", eur(a.verbraucht_brutto, 0))
        k[2].metric("Noch sofort abziehbar", eur(a.spielraum_brutto, 0))
        (st.warning if a.ueberschritten else st.caption)(a.hinweis)

    st.markdown("**Verlustvortrag**")
    verlauf = (
        so.verlustvortrag_verlauf([r["steuerergebnis"] for r in rows], ass.tax, rows[0]["kalenderjahr"])
        if rows
        else None
    )
    if verlauf is None:
        st.caption("Nicht berechnet – zu versteuerndes Einkommen fehlt (Einstellungen → Steuer).")
    elif not any(x["vortrag_ende"] > 0 for x in verlauf):
        st.caption("Kein Vortrag nötig: Verluste werden im selben Jahr mit dem übrigen Einkommen verrechnet.")
    else:
        zeigen = [x for x in verlauf if x["vortrag_ende"] > 0 or x["vortrag_genutzt"] > 0]
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Jahr": x["kalenderjahr"],
                        "Steuerergebnis V+V": eur(x["steuerergebnis"], 0),
                        "Vortrag genutzt": eur(x["vortrag_genutzt"], 0),
                        "Vortrag am Jahresende": eur(x["vortrag_ende"], 0),
                        "Steuerwirkung": eur(x["wirkung_mit_vortrag"], 0),
                    }
                    for x in zeigen
                ]
            ),
            hide_index=True,
            width="stretch",
        )
        st.caption(
            "Verlust über dem übrigen Einkommen verfällt nicht, sondern mindert spätere Jahre (§ 10d EStG). "
            "In der Methode „progressiv“ rechnet die Entwicklung über Jahre damit."
        )

    st.markdown("**Grundschuldkosten (Finanzierungsnebenkosten)**")
    f = so.finanzierungsnebenkosten(e.finanzierungsnebenkosten, ass.tax.gebaeudeanteil, t.afa_satz, satz)
    if f is None:
        st.caption(
            "Noch nicht eingetragen. Kosten der Grundschuld sind sofort abziehbar – im Tool stecken sie bisher "
            "pauschal in den Notarkosten des Kaufs (AfA)."
        )
    else:
        st.metric(
            "Zusätzliche Steuerersparnis im Jahr 1",
            eur(f.steuervorteil_jahr1, 0),
            help=f"{eur(f.abzug_jahr1, 0)} sofort statt {eur(f.afa_minderung_jahr, 0)} AfA pro Jahr",
        )
        st.caption(f.hinweis)

    with st.expander("Privat oder vermögensverwaltende GmbH? (grobe Orientierung)"):
        if not rows:
            st.info("Prognose fehlt.")
            return
        n = int(so.einstellungen().get("vergleich_jahre", 10))
        ex = verkauf.berechnen(prop, ass, A.fin, zeilen=rows)
        vk = next((v for v in ex.verkaeufe if v.jahr == n), None) if ex else None
        g = so.privat_vs_gmbh(
            [r["steuerergebnis"] for r in rows[:n]],
            satz,
            gewinn_verkauf=vk.gewinn_steuerlich if vk else None,
            verkauf_steuerfrei_privat=vk.steuerfrei if vk else True,
        )
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Position": f"Steuer laufend {n} Jahre",
                        "Privat": g.steuer_privat_laufend,
                        "GmbH": g.steuer_gmbh_laufend,
                    },
                    {"Position": "GmbH-Kosten (Gründung, Abschlüsse)", "Privat": 0.0, "GmbH": g.kosten_gmbh},
                    {
                        "Position": f"Steuer auf Verkaufsgewinn Jahr {n}",
                        "Privat": g.steuer_privat_verkauf,
                        "GmbH": g.steuer_gmbh_verkauf,
                    },
                    {"Position": "Steuer bei Ausschüttung des Erlöses", "Privat": 0.0, "GmbH": g.steuer_ausschuettung},
                ]
            ).assign(
                Privat=lambda d: d.Privat.map(lambda x: eur(x, 0)), GmbH=lambda d: d.GmbH.map(lambda x: eur(x, 0))
            ),
            hide_index=True,
            width="stretch",
        )
        k = st.columns(2)
        k[0].metric("Vorteil GmbH (Gewinne bleiben drin)", eur(g.vorteil_gmbh, 0))
        k[1].metric("Vorteil GmbH (alles ausgeschüttet)", eur(g.vorteil_gmbh_mit_ausschuettung, 0))
        st.caption("Negative Steuer = Erstattung. Positiver Vorteil = GmbH günstiger.")
        for h in g.hinweise:
            st.caption("• " + h)


def exit_abschnitt(prop: Property, ass: Assumptions, A, rows: list[dict]) -> None:  # noqa: ANN001
    """Roadmap #19: Verkauf je Jahr und ETF-Vergleich (Logik in realestate.exit)."""
    st.divider()
    st.markdown("#### Verkauf und Vergleich mit einem ETF")
    e = verkauf.berechnen(prop, ass, A.fin, zeilen=rows)
    if e is None:
        st.info("Exit-Rechnung nicht möglich: Prognose fehlt.")
        return
    jahre = [v.jahr for v in e.verkaeufe]
    standard = 10 if 10 in jahre else jahre[-1]
    jahr = st.select_slider("Verkauf nach Jahr", options=jahre, value=standard, key="exit_jahr")
    v = next(x for x in e.verkaeufe if x.jahr == jahr)

    def minus(x: float) -> str:
        return eur(-x if x else 0.0, 0)

    k = st.columns(4)
    k[0].metric(
        "Nettoerlös beim Verkauf", eur(v.nettoerloes, 0), help="Preis − Kosten − Restschuld − Vorfälligkeit − Steuer"
    )
    k[1].metric("Eigenkapitalrendite (IRR)", pct(v.irr) if v.irr is not None else "n. def.")
    k[2].metric("Kapitalwert (NPV)", eur(v.npv, 0), help=e.annahmen[2])
    k[3].metric(
        "Vorteil ggü. ETF",
        eur(v.vorteil_immobilie, 0),
        help="Vermögen nach Steuern minus ETF mit identischen Ein- und Auszahlungen",
    )
    if v.nettoerloes < 0:
        st.warning(
            f"Verkauf in Jahr {jahr}: Der Erlös deckt die Schulden nicht – {eur(-v.nettoerloes, 0)} nachschießen."
        )
    st.dataframe(
        pd.DataFrame(
            [
                {"Posten": "Verkaufspreis (Prognosewert)", "Betrag": eur(v.verkaufspreis, 0)},
                {"Posten": "− Verkaufskosten", "Betrag": minus(v.verkaufskosten)},
                {"Posten": "− Restschuld", "Betrag": minus(v.restschuld)},
                {"Posten": "− Vorfälligkeitsentschädigung (vereinfacht)", "Betrag": minus(v.vorfaelligkeit)},
                {
                    "Posten": "− Steuer auf Veräußerungsgewinn"
                    + (" (steuerfrei nach Spekulationsfrist)" if v.steuerfrei else ""),
                    "Betrag": minus(v.steuer),
                },
                {"Posten": "= Nettoerlös", "Betrag": eur(v.nettoerloes, 0)},
                {"Posten": "+ kumulierter Cashflow nach Steuern", "Betrag": eur(v.kum_cf_nach, 0)},
                {"Posten": "= Vermögen (nominal)", "Betrag": eur(v.vermoegen, 0)},
                {"Posten": "Vermögen in heutiger Kaufkraft", "Betrag": eur(v.vermoegen_real, 0)},
                {"Posten": "ETF mit identischen Zahlungen (nach Steuern)", "Betrag": eur(v.etf_vermoegen, 0)},
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    st.plotly_chart(
        charts.line_xy(
            jahre,
            {
                "Immobilie (nach Steuern)": [x.vermoegen for x in e.verkaeufe],
                "ETF (nach Steuern)": [x.etf_vermoegen for x in e.verkaeufe],
                "Nettoerlös allein": [x.nettoerloes for x in e.verkaeufe],
            },
            "Vermögen bei Verkauf in Jahr …",
            "Verkaufsjahr",
            "€",
        ),
        width="stretch",
    )
    st.caption(
        f"Höchstes Vermögen bei Verkauf in Jahr {e.bestes_jahr}. Annahmen: "
        + "; ".join(e.annahmen)
        + ". "
        + " ".join(e.hinweise)
    )


def montecarlo_abschnitt(prop: Property, ass: Assumptions, A) -> None:  # noqa: ANN001
    """Roadmap #14: kombinierte Risiken als Monte-Carlo-Simulation (Logik in realestate.montecarlo)."""
    st.markdown("**Risikosimulation (Monte Carlo)**")
    st.caption(
        "Alle Risiken gleichzeitig: Mietausfall, Miet- und Kostensteigerung, Wertentwicklung, Anschlusszins und "
        "zufällige Sonderumlagen werden in vielen Pfaden gezogen. Mittelwerte = deine Annahmen, Streuungen aus den "
        "Einstellungen. Ergebnis ist eine Spannweite, keine Prognose."
    )
    cfg = montecarlo.einstellungen()
    c1, c2, c3 = st.columns(3)
    pfade = c1.number_input("Pfade", 100, 20_000, int(cfg.get("pfade", 2000)), step=500, key="mc_pfade")
    jahre = c2.number_input("Jahre", 1, 40, int(cfg.get("jahre", 15)), key="mc_jahre")
    seed = c3.number_input("Seed (gleich = gleiches Ergebnis)", 0, 10**6, int(cfg.get("seed", 42)), key="mc_seed")
    r = montecarlo.simulieren(prop, ass, A.fin, int(pfade), int(jahre), int(seed))
    if r is None:
        st.info("Simulation nicht möglich: Miete, Kaufpreis oder Finanzierung fehlen.")
        return
    k = st.columns(4)
    k[0].metric("Kum. CF Median", eur(r.cf_kumuliert[0.5]), help=f"nach {r.jahre} Jahren, vor Steuern")
    k[1].metric("Kum. CF ungünstig (5 %)", eur(r.cf_kumuliert[0.05]), help="in 5 % der Pfade schlechter")
    k[2].metric(
        "Liquiditätsreserve (95 %)",
        eur(r.liquiditaetsbedarf[0.95]),
        help="größter kumulierter Fehlbetrag, der in 95 % der Pfade reicht",
    )
    k[3].metric("Pfade mit Verlust", pct(r.p_cf_negativ), help="kumulierter CF am Ende negativ")
    st.plotly_chart(charts.montecarlo_faecher(r.faecher), width="stretch")
    st.dataframe(
        pd.DataFrame(
            [
                {"Kennzahl": n, "ungünstig (5 %)": eur(d[0.05]), "Median": eur(d[0.5]), "günstig (95 %)": eur(d[0.95])}
                for n, d in (
                    ("Kumulierter CF vor Steuern", r.cf_kumuliert),
                    ("Vermögen (Wert − Restschuld + CF)", r.vermoegen_ende),
                )
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    st.caption(
        f"Vermögen negativ in {pct(r.p_vermoegen_negativ)} der Pfade. Annahmen: "
        + "; ".join(r.annahmen)
        + ". "
        + " ".join(r.hinweise)
    )


def sanierung_tab(prop: Property, A) -> None:  # noqa: ANN001
    """Sanierungsfahrplan (Roadmap #10): Bauteilregister, Zeitplan, Finanzierung aus Rücklagen."""
    e = sanierung_laden(ss.pid)
    reg = e.bauteile or sanierung.standard_register()
    with st.expander("Bauteilregister bearbeiten (Erneuerung, Zustand, Kosten)", expanded=not e.bauteile):
        st.caption(
            "Kosten anteilig für dein Objekt in heutigen Preisen; leer = Faustwert × Wohnfläche. Leere Lebensdauer = "
            "Mitte des typischen Bands. Gemeinschaftseigentum zahlt die WEG-Rücklage, Sondereigentum deine private."
        )
        df = pd.DataFrame([b.model_dump() for b in reg], columns=list(sanierung.Bauteil.model_fields))
        neu = st.data_editor(
            df,
            num_rows="dynamic",
            width="stretch",
            key="san_register",
            column_config={
                "name": st.column_config.TextColumn("Bauteil", required=True),
                "eigentum": st.column_config.SelectboxColumn(
                    "Eigentum", options=[sanierung.GEMEINSCHAFT, sanierung.SONDER], default=sanierung.GEMEINSCHAFT
                ),
                "letzte_erneuerung": st.column_config.NumberColumn("Letzte Erneuerung", min_value=1800, step=1),
                "zustand": st.column_config.SelectboxColumn("Zustand", options=list(sanierung.ZUSTAENDE)),
                "lebensdauer": st.column_config.NumberColumn("Lebensdauer J.", min_value=1, step=1),
                "kosten_von": st.column_config.NumberColumn("Kosten von €", min_value=0.0, step=500.0),
                "kosten_bis": st.column_config.NumberColumn("Kosten bis €", min_value=0.0, step=500.0),
                "kostenquelle": st.column_config.TextColumn("Kostenquelle"),
            },
        )
        bauteile = []
        for r in neu.to_dict("records"):
            if not none_if_nan(r.get("name")):
                continue
            werte = {k: none_if_nan(v) for k, v in r.items()}
            for k in ("letzte_erneuerung", "lebensdauer"):
                if werte.get(k) is not None:
                    werte[k] = int(werte[k])
            werte["eigentum"] = werte.get("eigentum") or sanierung.GEMEINSCHAFT
            bauteile.append(sanierung.Bauteil.model_validate(werte))
        e = sanierung.SanierungsEingaben(bauteile=bauteile)
        if ss.pid:
            if st.button("Register speichern", key="san_save", icon=":material/save:"):
                db.kv_set(f"sanierung:{ss.pid}", json.loads(e.model_dump_json()))
                st.rerun()
        else:
            st.caption("Objekt speichern, um das Register dauerhaft abzulegen.")
    fp = sanierung.fahrplan(prop, A.fin, e)
    c = st.columns(4)
    c[0].metric(
        "Kosten 30 Jahre (Mitte)", eur(fp.summe_mitte, 0), help=f"Band {eur(fp.summe_von, 0)} – {eur(fp.summe_bis, 0)}"
    )
    c[1].metric("Sonderumlagen gesamt", eur(fp.summe_sonderumlage, 0))
    c[2].metric("Eigenmittel gesamt", eur(fp.summe_eigenmittel, 0))
    c[3].metric(
        "Höchste Belastung",
        eur(fp.max_belastung, 0) if fp.max_belastung_jahr else "keine",
        help=f"im Jahr {fp.max_belastung_jahr}" if fp.max_belastung_jahr else None,
    )
    if fp.jahre:
        st.plotly_chart(charts.sanierung_chart(fp.jahre), width="stretch")
    if fp.massnahmen:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Jahr": m.jahr,
                        "Bauteil": m.bauteil + (" (überfällig)" if m.ueberfaellig else ""),
                        "Eigentum": m.eigentum,
                        "Kosten (Mitte)": eur(m.kosten, 0) if m.kosten is not None else "unbekannt",
                        "Band": f"{eur(m.kosten_von, 0)} – {eur(m.kosten_bis, 0)}" if m.kosten is not None else "",
                        "Kostenquelle": m.quelle,
                    }
                    for m in fp.massnahmen
                ]
            ),
            hide_index=True,
            width="stretch",
        )
    for x in fp.nicht_planbar:
        st.caption(":material/help: Nicht planbar: " + x)
    for h in fp.hinweise:
        st.caption(":material/info: " + h)
    st.caption(
        "WEG-Zuführung und private Rücklage stecken schon im laufenden Cashflow – zusätzlich belasten ihn nur "
        "Sonderumlagen und Eigenmittel."
    )


def marktwert_stand(pid: int | None, e: marktwert.MarktwertEingaben) -> str:
    """Kennung für Widget-Schlüssel der Marktwert-Grundlagen: Objekt plus gespeicherter Stand."""
    return f"{pid}_{hashlib.sha1(e.model_dump_json().encode('utf-8')).hexdigest()[:10]}"


def _fund_wert(f: marktbericht.Fund) -> str:
    if f.art == marktbericht.LIEGENSCHAFTSZINS:
        return pct(f.wert, 2)
    if f.art == marktbericht.SACHWERTFAKTOR:
        return num(f.wert, 2)
    return eur(f.wert, 2 if f.art == marktbericht.MIETE_QM else 0) + "/m²"


def marktbericht_import(prop: Property) -> None:
    """Grundstücksmarktbericht (PDF) hochladen, Funde mit Seite zeigen, Auswahl in die Grundlagen übernehmen."""
    st.caption(
        "Den Bericht bekommst du beim Gutachterausschuss deines Landes/Kreises (oft kostenlos als PDF). Das Tool "
        "sucht Kaufpreise je m² Wohnfläche, Liegenschaftszins, Sachwertfaktor und Mieten und zeigt jede Fundstelle mit "
        "Seite – **du wählst aus, was zum Objekt passt** (Teilmarkt, Baujahr, Gemeinde). Das PDF bleibt nicht "
        "gespeichert, nur die gewählten Werte mit Quelle."
    )
    c1, c2 = st.columns([3, 2], vertical_alignment="bottom")
    up = c1.file_uploader("Grundstücksmarktbericht (PDF, bleibt lokal)", type=["pdf"], key="mw_gmb_pdf")
    begriff = c2.text_input(
        "Suchbegriff für die Seite", value=prop.ort or "", key="mw_gmb_ort", help="Seiten mit diesem Wort stehen oben"
    )
    if up is None:
        return
    merk = (up.name, up.size, begriff)
    if ss.get("mw_gmb_merk") != merk:
        try:
            ss["mw_gmb_auslese"] = marktbericht.auslesen(marktbericht.pdf_seiten(up.getvalue()), begriff)
            ss["mw_gmb_fehler"] = None
        except marktbericht.KeinText as exc:
            ss["mw_gmb_auslese"], ss["mw_gmb_fehler"] = None, str(exc)
        except Exception as exc:  # noqa: BLE001 – beschädigtes PDF darf die Seite nicht abbrechen
            ss["mw_gmb_auslese"], ss["mw_gmb_fehler"] = None, f"PDF nicht lesbar: {exc}"
        ss["mw_gmb_merk"] = merk
    if ss.get("mw_gmb_fehler"):
        st.warning(ss["mw_gmb_fehler"])
        return
    a: marktbericht.Auslese = ss["mw_gmb_auslese"]
    if not a.funde:
        st.info(f"Auf {a.seiten} Seiten keine passenden Werte gefunden – bitte von Hand eintragen.")
        return
    anzahl = {art: sum(f.art == art for f in a.funde) for art in marktbericht.ARTEN}
    st.caption(
        f"{a.seiten} Seiten gelesen: "
        + " · ".join(f"{marktbericht.ARTEN[k]} {n}" for k, n in anzahl.items() if n)
        + (f". Seiten mit „{begriff}“ stehen oben." if begriff else ".")
    )
    stand = st.date_input(
        "Stand des Berichts",
        value=a.stand,
        format="DD.MM.YYYY",
        key="mw_gmb_stand",
        help=f"Vorschlag: {a.stand_herkunft}. Bitte prüfen – Datum gilt für die übernommenen Werte.",
    )
    nur_ort = bool(begriff) and any(f.ort_auf_seite for f in a.funde)
    if nur_ort:
        nur_ort = st.checkbox(f"Nur Seiten mit „{begriff}“", value=False, key="mw_gmb_nur_ort")
    sichtbar = [f for f in a.funde if f.ort_auf_seite or not nur_ort]
    tabelle = pd.DataFrame(
        [
            {
                "Übernehmen": False,
                "Art": f.bezeichnung,
                "Wert": _fund_wert(f),
                "Seite": f.seite,
                "Zeile im Bericht": f.zeile,
            }
            for f in sichtbar
        ]
    )
    auswahl = st.data_editor(
        tabelle,
        hide_index=True,
        width="stretch",
        disabled=["Art", "Wert", "Seite", "Zeile im Bericht"],
        column_config={"Übernehmen": st.column_config.CheckboxColumn("Übernehmen")},
        key=f"mw_gmb_tab_{nur_ort}_{hash(merk)}",
    )
    gewaehlt = [f for f, ja in zip(sichtbar, auswahl["Übernehmen"], strict=True) if ja]
    st.caption(
        "Kaufpreise werden als *Transaktion* zu den Vergleichspreisen ergänzt. Liegenschaftszins, Sachwertfaktor und "
        "Miete (→ Marktmiete) gibt es je Objekt nur einmal – davon je einen Wert wählen."
    )
    if not ss.pid:
        st.caption("Objekt speichern, um Werte zu übernehmen.")
        return
    if st.button("Auswahl übernehmen", key="mw_gmb_ok", icon=":material/download:", disabled=not gewaehlt):
        try:
            neu = marktbericht.uebernehmen(marktwert_laden(ss.pid), gewaehlt, up.name, stand)
        except ValueError as exc:
            st.warning(str(exc))
            return
        db.kv_set(f"marktwert:{ss.pid}", json.loads(neu.model_dump_json()))
        st.success(f"{len(gewaehlt)} Wert(e) aus „{up.name}“ übernommen.")
        st.rerun()


def marktwert_tab(prop: Property, A) -> None:  # noqa: ANN001
    """Marktwert (Roadmap #9): Vergleichs-, Ertrags-, Sachwert und DCF getrennt; Band ≠ Investitionspreis."""
    with st.expander("Grundstücksmarktbericht (PDF) einlesen", icon=":material/upload_file:"):
        marktbericht_import(prop)
    e = marktwert_laden(ss.pid)
    # Schlüssel je Objekt und gespeichertem Stand: Felder zeigen nach Objektwechsel oder „Auswahl übernehmen“ die
    # gespeicherten Werte, statt den alten Feldinhalt zu behalten und beim Speichern zurückzuschreiben
    stand = marktwert_stand(ss.pid, e)
    mea_q = objekt_kontext(ss.pid).get("mea_quote")
    with st.expander(
        "Grundlagen erfassen (Vergleichspreise, BORIS, Grundstücksmarktbericht, Mietspiegel)", expanded=not e.vergleiche
    ):
        st.caption(
            "Transaktionen = tatsächlich gezahlte Preise (Grundstücksmarktbericht, Kaufpreissammlung, Gutachten); "
            "Angebote = Inseratspreise. Vergleichsfaktoren €/m² Wohnfläche aus dem Grundstücksmarktbericht als "
            "Transaktion mit Quelle eintragen. Bodenrichtwert kostenlos über BORIS (Stichtag mit erfassen)."
        )
        df = pd.DataFrame(
            [v.model_dump() for v in e.vergleiche] or [],
            columns=["preis_qm", "art", "datum", "quelle"],
        )
        df["datum"] = pd.to_datetime(df["datum"], errors="coerce")
        neu = st.data_editor(
            df,
            num_rows="dynamic",
            width="stretch",
            key=f"mw_vergleiche_{stand}",
            column_config={
                "preis_qm": st.column_config.NumberColumn("€/m²", min_value=0.0, step=50.0),
                "art": st.column_config.SelectboxColumn(
                    "Art", options=[marktwert.ANGEBOT, marktwert.TRANSAKTION], default=marktwert.ANGEBOT
                ),
                "datum": st.column_config.DateColumn("Datum", format="DD.MM.YYYY"),
                "quelle": st.column_config.TextColumn("Quelle"),
            },
        )
        c = st.columns(3)
        brw = c[0].number_input("Bodenrichtwert €/m²", 0.0, value=e.bodenrichtwert_qm, step=10.0) or None
        brw_d = c[1].date_input("Stichtag Bodenrichtwert", value=e.bodenrichtwert_datum, format="DD.MM.YYYY")
        brw_q = c[2].text_input("Quelle Bodenrichtwert", value=e.bodenrichtwert_quelle or "BORIS")
        c = st.columns(3)
        gfl = c[0].number_input(
            "Grundstücksfläche gesamt m²",
            0.0,
            value=e.grundstueck_qm if e.grundstueck_qm is not None else prop.grundstueck_qm,
            help="Laut Grundbuch oder Teilungserklärung (vorbelegt aus den Stammdaten). Mit dem MEA aus den "
            "WEG-Angaben ergibt sich der Anteil.",
        )
        gst = c[1].number_input("Grundstücksanteil m² (leer = Fläche × MEA)", 0.0, value=e.grundstuecksanteil_qm)
        mm = c[2].number_input("Marktmiete €/m² (leer = IST-Miete)", 0.0, value=e.marktmiete_qm, step=0.1) or None
        anteil, herkunft = marktwert.grundstuecksanteil(
            marktwert.MarktwertEingaben(grundstueck_qm=gfl or None, grundstuecksanteil_qm=gst or None), mea_q
        )
        if anteil and herkunft != "eingetragen":
            st.caption(f"Grundstücksanteil {num(anteil)} m² ({herkunft}).")
        elif gfl and not gst and mea_q is None:
            st.caption("Für den Anteil fehlt der MEA – unter *Objektakte → WEG* eintragen oder Anteil direkt angeben.")
        st.markdown("**Grundstücksmarktbericht** (Gutachterausschuss)")
        c = st.columns(4)
        lz = c[0].number_input(
            "Liegenschaftszins % (leer = Faustwert)",
            0.0,
            15.0,
            value=e.liegenschaftszins * 100 if e.liegenschaftszins else None,
            step=0.1,
        )
        swf = c[1].number_input("Sachwertfaktor (leer = 1,0)", 0.0, 3.0, value=e.sachwertfaktor, step=0.05) or None
        gmb_q = c[2].text_input("Quelle (Bericht, Seite)", value=e.gmb_quelle or "", key=f"mw_gmb_q_{stand}")
        gmb_d = c[3].date_input("Stand des Berichts", value=e.gmb_stand, format="DD.MM.YYYY", key=f"mw_gmb_d_{stand}")
        nhk = st.number_input("Herstellungskosten €/m² (für Sachwert)", 0.0, value=e.herstellungskosten_qm) or None
        st.markdown("**Mietspiegel** (ortsübliche Vergleichsmiete, § 558 BGB)")
        c = st.columns(4)
        msp = (
            c[0].number_input("Vergleichsmiete €/m²", 0.0, value=e.mietspiegel_qm, step=0.1, key=f"mw_msp_{stand}")
            or None
        )
        msp_q = c[1].text_input("Quelle (Mietspiegel, Feld)", value=e.mietspiegel_quelle or "", key=f"mw_msp_q_{stand}")
        msp_d = c[2].date_input("Stand", value=e.mietspiegel_stand, format="DD.MM.YYYY", key=f"mw_msp_d_{stand}")
        kapp = c[3].selectbox(
            "Kappungsgrenze",
            [None, 0.20, 0.15],
            index=[None, 0.20, 0.15].index(e.kappungsgrenze) if e.kappungsgrenze in (0.20, 0.15) else 0,
            format_func=lambda x: "nicht festgelegt" if x is None else f"{int(x * 100)} %",
            help="15 % in Gebieten mit Kappungsgrenzenverordnung, sonst 20 %",
            key=f"mw_kapp_{stand}",
        )
        vergleiche = []
        for r in neu.to_dict("records"):
            preis = none_if_nan(r.get("preis_qm"))
            if not preis or preis <= 0:
                continue
            d = r.get("datum")
            vergleiche.append(
                marktwert.Vergleich(
                    preis_qm=float(preis),
                    art=r.get("art") or marktwert.ANGEBOT,
                    datum=None if d is None or pd.isna(d) else pd.Timestamp(d).date(),
                    quelle=none_if_nan(r.get("quelle")) or None,
                )
            )
        e = marktwert.MarktwertEingaben(
            vergleiche=vergleiche,
            bodenrichtwert_qm=brw,
            bodenrichtwert_datum=brw_d,
            bodenrichtwert_quelle=brw_q or None,
            grundstuecksanteil_qm=gst or None,
            liegenschaftszins=lz / 100 if lz else None,
            marktmiete_qm=mm,
            herstellungskosten_qm=nhk,
            sachwertfaktor=swf,
            grundstueck_qm=gfl or None,
            gmb_quelle=gmb_q.strip() or None,
            gmb_stand=gmb_d,
            mietspiegel_qm=msp,
            mietspiegel_quelle=msp_q.strip() or None,
            mietspiegel_stand=msp_d,
            kappungsgrenze=kapp,
        )
        if ss.pid:
            if st.button("Grundlagen speichern", key="mw_save", icon=":material/save:"):
                db.kv_set(f"marktwert:{ss.pid}", json.loads(e.model_dump_json()))
                st.rerun()
        else:
            st.caption("Objekt speichern, um die Grundlagen dauerhaft abzulegen.")
    r = marktwert.bewerten(prop, A.fin, e, mea_quote=mea_q)
    c = st.columns(4)
    c[0].metric("Marktwert unten", eur(r.band_unten, 0))
    c[1].metric("Marktwert Mitte", eur(r.band_mitte, 0))
    c[2].metric("Marktwert oben", eur(r.band_oben, 0))
    c[3].metric(
        "Kaufpreis",
        eur(r.kaufpreis, 0),
        delta=pct(r.abweichung_mitte, 1) + " zur Mitte" if r.abweichung_mitte is not None else None,
        delta_color="inverse",
        help=f"Position: {r.position}",
    )
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Verfahren": v.name,
                    "Wert": eur(v.wert, 0) if v.wert is not None else "unbekannt",
                    "im Band": ("ja" if v.im_band else "nein – Faustwert") if v.wert is not None else "",
                    "Grundlage": v.grundlage,
                    "Annahmen": " · ".join(v.annahmen),
                }
                for v in r.verfahren
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    st.markdown(
        f"**Kaufpreis {r.position}.**" if r.position != "unbekannt" else "**Marktwert unbekannt** – Daten fehlen."
    )
    for h in r.hinweise:
        st.caption(":material/info: " + h)
    st.caption("Marktwertband ≠ Investitionspreis: Die Zielpreise (nächster Reiter) folgen aus Rendite und Cashflow.")


def bank_sicht_abschnitt(prop: Property, A) -> None:  # noqa: ANN001
    """Bank-Sicht (Roadmap #12): LTV, Beleihungsauslauf, Haushalt nach Kauf, Anschluss – keine Zusage."""
    st.markdown("#### Bank-Sicht & Finanzierbarkeit")
    gespeichert = db.kv_get(f"bankwerte:{ss.pid}", {}) if ss.pid else {}
    c1, c2 = st.columns(2)
    mw = (
        c1.number_input(
            "Marktwert € (Gutachten/eigene Einschätzung; leer = Kaufpreis)",
            0.0,
            value=gespeichert.get("marktwert"),
            step=1000.0,
            key="bank_mw",
        )
        or None
    )
    bw = (
        c2.number_input(
            "Beleihungswert € laut Bank (leer = Schätzung)",
            0.0,
            value=gespeichert.get("beleihungswert"),
            step=1000.0,
            key="bank_bw",
        )
        or None
    )
    if ss.pid and (mw, bw) != (gespeichert.get("marktwert"), gespeichert.get("beleihungswert")):
        db.kv_set(f"bankwerte:{ss.pid}", {"marktwert": mw, "beleihungswert": bw})
    hh = db.kv_get("bank", None)
    vorher = (
        household.summarize(hh["einnahmen"], hh["ausgaben"])["ueberschuss_monat"]
        if hh and hh.get("einnahmen")
        else None
    )
    nw = household.net_worth(hh["aktiva"], hh.get("passiva", {})) if hh and hh.get("aktiva") else None
    s = bank.bank_sicht(
        prop, A.fin, ss.ass, mw, bw, vorher, nw["passiva"] if nw else None, nw["aktiva"] if nw else None
    )
    stufe = {"gruen": design.OK, "gelb": design.KNAPP, "rot": design.RISIKO, "grau": design.OFFEN}[s.ampel]
    c = st.columns(4)
    c[0].metric("LTV (Darlehen ÷ Marktwert)", pct(s.ltv, 1), help=s.marktwert_quelle)
    c[1].metric(design.marke(stufe, "Beleihungsauslauf"), pct(s.beleihungsauslauf, 1), help=s.beleihungswert_quelle)
    c[2].metric("Beleihungswert", eur(s.beleihungswert, 0), help=s.beleihungswert_quelle)
    c[3].metric("Blankoanteil (ungedeckt)", eur(s.blankoanteil, 0))
    c = st.columns(4)
    c[0].metric(
        "Miete im Bankansatz / M",
        eur(s.miete_bankansatz_monat),
        help=f"{pct(load_defaults().get('bank', {}).get('mietansatz_haushalt'), 0)} der IST-Kaltmiete",
    )
    c[1].metric("Haushalt vorher / M", eur(s.haushalt_vorher), help="aus Seite Bankgespräch")
    c[2].metric("Haushalt nach Kauf / M", eur(s.haushalt_nachher))
    c[3].metric("Gesamtverschuldung", eur(s.gesamtverschuldung, 0))
    st.caption(
        f"Anschluss nach {ss.ass.financing.zinsbindung_jahre} J.: Restschuld {eur(s.restschuld_zinsbindung, 0)} · "
        f"Auslauf dann {pct(s.auslauf_anschluss, 1)} · Rate bei {pct(ss.ass.financing.anschlusszins)} Anschlusszins "
        f"{eur(s.rate_anschluss_stress)}/Monat · Beleihungswert-Ansätze: Sachwert {eur(s.beleihungswert_sachwert, 0)}, "
        f"Ertragswert {eur(s.beleihungswert_ertragswert, 0)}"
    )
    for h in s.hinweise:
        st.caption(":material/info: " + h)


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


ABGLEICH_PAUSE_S = 600


def abgleich_holen(prop: Property, erzwingen: bool = False) -> marktdaten.Abgleich | None:
    """Live-Abgleich (öffentliche Daten); nutzt den Cache und erneuert veraltete Daten automatisch."""
    if not (prop.adresse or prop.ort or prop.lat is not None):
        return None
    # Pro Sitzung höchstens alle ABGLEICH_PAUSE_S neu anfragen (Fair Use der freien Dienste, auch bei Fehlern)
    key = marktdaten.cache_key(prop.adresse, prop.plz, prop.ort, prop.lat, prop.lon)
    memo = ss.setdefault("abgleich_memo", {})
    if not erzwingen and key in memo and time.time() - memo[key][0] < ABGLEICH_PAUSE_S:
        return memo[key][1]
    with st.spinner("Live-Abgleich mit öffentlichen Datenquellen …"):
        a = marktdaten.live_abgleich(
            prop.adresse,
            prop.plz,
            prop.ort,
            prop.lat,
            prop.lon,
            storage=db,
            erzwingen=erzwingen,
            genesis_token=marktdaten.genesis_zugang(
                ss.get("genesis_token") or os.environ.get("GENESIS_TOKEN"),
                ss.get("genesis_nutzer") or os.environ.get("GENESIS_USER"),
                ss.get("genesis_passwort") or os.environ.get("GENESIS_PASSWORD"),
            ),
        )
    memo[key] = (time.time(), a)
    return a


def regionalstatistik_panel(a: marktdaten.Abgleich) -> None:
    """Amtliche Jahreswerte des Kreises (regionalstatistik.de) – nur mit eigenem Zugang."""
    eintraege = [e for n in (a.genesis or {}) if (e := regionalstatistik.wert(a.genesis, n))]
    st.markdown("**Regionalstatistik (Kreis, amtlich, jährlich)**")
    if not eintraege:
        st.caption(
            "Mit kostenlosem Konto bei regionalstatistik.de kommen hier Arbeitslosenquote, Wohnungsbestand und "
            "Neubau des Kreises dazu. Zugang unter *Einstellungen → Live-Abgleich* oder als Umgebungsvariable, "
            "danach „Jetzt aktualisieren“."
        )
        return
    zeilen = []
    for e in eintraege:
        wert = f"{num(e['wert'], 1)} %" if e["einheit"] == "%" else f"{num(e['wert'], 0)} {e['einheit']}"
        jahre = sorted(e["reihe"])
        vorher = e["reihe"].get(jahre[-6]) if len(jahre) >= 6 else None
        zeilen.append(
            {
                "Kennzahl": e["bezeichnung"],
                "Wert": wert,
                "Jahr": e["jahr"],
                "vor 5 Jahren": (
                    (f"{num(vorher, 1)} %" if e["einheit"] == "%" else num(vorher, 0)) if vorher is not None else "–"
                ),
                "Tabelle": e["tabelle"],
            }
        )
    nq = regionalstatistik.neubauquote(a.genesis)
    if nq:
        zeilen.append(
            {
                "Kennzahl": "Neubauquote (fertige Wohnungen / Bestand pro Jahr)",
                "Wert": f"{num(nq['quote'], 2)} %",
                "Jahr": nq["jahre"],
                "vor 5 Jahren": "–",
                "Tabelle": "berechnet",
            }
        )
    st.dataframe(pd.DataFrame(zeilen), hide_index=True, width="stretch")
    st.caption(f"Kreis {eintraege[0]['schluessel']} · Quelle: {regionalstatistik.QUELLE}")


def mietenstufe_panel(a: marktdaten.Abgleich) -> None:
    """Wohngeld-Mietenstufe der Gemeinde (amtliche Tabelle, ``realestate.mietenstufe``)."""
    g = a.gemeinde or {}
    if not g.get("bundesland"):
        return
    st.markdown("**Mietniveau laut Wohngeld-Mietenstufe (amtlich)**")
    try:
        m = mietenstufe.ermitteln(g.get("name"), g.get("kreis"), g.get("bundesland"))
    except mietenstufe.MietenstufeFehler as exc:
        st.markdown(
            design.marke(
                design.WARNUNG,
                f"{exc} – Mietenstufe hier nicht verfügbar; in der Anlage zur Wohngeldverordnung nachsehen: "
                "gesetze-im-internet.de/wogv/anlage.html. Die übrige Analyse ist davon nicht betroffen.",
            )
        )
        return
    if m is None:
        st.caption(
            f"Für „{g.get('name') or '–'}“ nicht eindeutig zuzuordnen"
            + ("" if g.get("kreis") else " (Kreis unbekannt – „Jetzt aktualisieren“ ergänzt ihn)")
            + ". In der Anlage zur Wohngeldverordnung nachsehen: gesetze-im-internet.de/wogv/anlage.html"
        )
        return
    c1, c2 = st.columns([1, 3])
    c1.metric("Mietenstufe", f"{m.roemisch} von VII")
    c2.caption(
        f"Mietniveau {m.niveau}. "
        + (
            f"Eigener Eintrag der Gemeinde „{m.name}“."
            if m.ebene == "Gemeinde"
            else f"Gemeinde unter 10.000 Einwohnern: Stufe des Kreises „{m.name}“."
        )
        + f"  \nQuelle: {m.quelle}, gültig ab {date.fromisoformat(m.gueltig_ab):%d.%m.%Y}. Grundlage sind Mieten von "
        "Wohngeldhaushalten (Bestandsmieten, älterer Datenstand) – ein Anhaltspunkt, kein Ersatz für Mietspiegel "
        "oder Angebotsmieten."
    )


def wertsteigerung_uebernehmen(wert: float) -> None:
    """Vorschlag in die Annahmen übernehmen; der Regler wird mit dem neuen Wert neu angelegt."""
    ss.ass.projection.wertsteigerung_pa = wert
    ss[WERTSTEIGERUNG_UEBERNOMMEN] = ss.get(WERTSTEIGERUNG_UEBERNOMMEN, 0) + 1


def wertentwicklung_panel(a: marktdaten.Abgleich) -> None:
    """Preisentwicklung von Eigentumswohnungen im Kreistyp (``realestate.preisindex``) als Vorschlag für die
    Wertsteigerung der Prognose – übernommen wird nur auf Knopfdruck."""
    g = a.gemeinde or {}
    if not g.get("bundesland"):
        return
    st.markdown("**Wertentwicklung von Eigentumswohnungen im Kreistyp (amtlich)**")
    try:
        w = preisindex.ermitteln(g.get("ags"))
        alt = preisindex.veraltet()
    except preisindex.PreisindexFehler as exc:
        st.markdown(design.marke(design.WARNUNG, f"{exc} – Wertsteigerung bitte selbst einschätzen."))
        return
    if w is None:
        st.caption(
            "Kreis nicht eindeutig zuzuordnen (Gemeindeschlüssel fehlt – „Jetzt aktualisieren“ ergänzt ihn). "
            "Die Prognose rechnet mit der eingestellten Wertsteigerung."
        )
        return
    k = st.columns(len(w.raten) + 1)
    k[0].metric("Kreistyp", "Metropole" if w.kreistyp == preisindex.METROPOLE else w.kreistyp_name)
    for spalte, (jahre, rate) in zip(k[1:], w.raten.items(), strict=True):
        spalte.metric(f"Letzte {jahre} Jahre", pct(rate, 1) + " p. a." if rate is not None else "–")
    aktuell = ss.get("_wertsteigerung_wirksam", ss.ass.projection.wertsteigerung_pa)
    st.caption(preisindex.vorschlag_text(w, aktuell))
    if w.vorschlag is not None and preisindex.weicht_ab(w, aktuell):
        st.button(
            f"{pct(w.vorschlag, 1)} als Wertsteigerung übernehmen",
            key="wertsteigerung_vorschlag",
            on_click=wertsteigerung_uebernehmen,
            args=(w.vorschlag,),
        )
    x, y = preisindex.verlauf(w.kreistyp)
    st.plotly_chart(
        charts.line_xy(
            x, {"Preisindex Eigentumswohnungen (2025 = 100)": y}, "Preisverlauf im Kreistyp", "Quartal", "Index"
        ),
        width="stretch",
    )
    st.caption(
        f"Quelle: {w.quelle}. Stand {w.stand}. Der Index gilt für alle Kreise dieses Typs, nicht nur für diesen Ort; "
        "die Raten sind nominal (mit Inflation) und beschreiben die Vergangenheit, keine Garantie für die Zukunft. "
        "Mehrfamilienhäuser enthält der Index nicht."
    )
    if alt:
        st.markdown(
            design.marke(
                design.WARNUNG,
                f"Die mitgelieferte Tabelle ist vom {date.fromisoformat(w.abgerufen):%d.%m.%Y} – "
                "neuere Quartale gibt es mit dem nächsten Update des Tools.",
            )
        )


def bodenrichtwert_panel(a: marktdaten.Abgleich) -> None:
    """Bodenrichtwert am Objektpunkt (BORIS); Rechnung und Abruf in ``realestate.bodenrichtwert``."""
    bl = (a.gemeinde or {}).get("bundesland")
    st.markdown("**Bodenrichtwert (amtlich, BORIS)**")
    if a.bodenrichtwert is None:
        if bodenrichtwert.dienst(bl) is None:
            grund = bodenrichtwert.nicht_angebunden_grund(bl)
            st.caption(
                f"Für {bl or 'dieses Bundesland'} nicht angebunden"
                + (f": {grund}." if grund else ".")
                + f" Angebunden: {', '.join(bodenrichtwert.angebundene_laender())}. "
                "Wert von Hand im Portal bodenrichtwerte-boris.de nachsehen und unter *Marktwert* eintragen."
            )
        return
    if not a.bodenrichtwert:
        st.caption(
            "Am Objektpunkt liegt keine Bauland-Richtwertzone (oder die Koordinaten sind ungenau). "
            "Im Portal des Landes auf der Karte nachsehen."
        )
        return
    for b in a.bodenrichtwert:
        c1, c2 = st.columns([1, 3])
        c1.metric(
            f"Stichtag {b['stichtag'] or b['jahr']}",
            f"{eur(b['wert_qm'], 0)}/m²" if b["wert_qm"] is not None else b["wert_text"] or "–",
        )
        details = " · ".join(x for x in (b["nutzung"], b["entwicklungszustand"], b["beitragszustand"]) if x)
        ga = b["gutachterausschuss"] or "Gutachterausschuss"
        c2.caption(
            f"{details}  \nZone {b['nummer'] or '–'} · "
            + (f"[{ga}]({b['gutachterausschuss_web']})" if b["gutachterausschuss_web"] else ga)
            + (f"  \nBemerkung: {b['bemerkungen']}" if b["bemerkungen"] else "")
        )
    st.caption(
        f"Quelle: {a.bodenrichtwert[0]['quelle']}; Nutzung {a.bodenrichtwert[0]['nutzung_hinweis']}. "
        "Durchschnittswert der Zone für unbebautes Land – kein Wert für dieses Grundstück. Hilft beim Bodenwertanteil "
        "(Kaufpreisaufteilung für die AfA): Bodenrichtwert × Grundstücksfläche × Miteigentumsanteil."
    )
    zahlen = [b for b in a.bodenrichtwert if b["wert_qm"]]
    if ss.pid and len(zahlen) == 1:
        if st.button("In Marktwert übernehmen", key="brw_uebernehmen", icon=":material/input:"):
            neu = marktwert.bodenrichtwert_uebernehmen(marktwert_laden(ss.pid), zahlen[0])
            if neu is not None:
                db.kv_set(f"marktwert:{ss.pid}", json.loads(neu.model_dump_json()))
                st.toast("Bodenrichtwert mit Stichtag und Quelle unter Marktwert gespeichert.")
                st.rerun()
    elif len(zahlen) > 1:
        st.caption("Mehrere Richtwertzonen am Punkt – den passenden Wert unter *Marktwert* von Hand eintragen.")


def hochwasser_panel(a: marktdaten.Abgleich) -> None:
    """Überschwemmungsgebiete am Objektpunkt (amtlich); Abfrage und Einstufung in ``realestate.hochwasser``."""
    bl = (a.gemeinde or {}).get("bundesland")
    st.markdown("**Hochwasser: Überschwemmungsgebiete (amtlich)**")
    if a.hochwasser is None:
        if hochwasser.dienst(bl) is None:
            st.caption(
                f"Für {bl or 'dieses Bundesland'} noch nicht angebunden (bisher: "
                f"{', '.join(hochwasser.angebundene_laender())}). Hochwassergefahrenkarten im Umweltportal des Landes "
                "ansehen."
            )
        return
    lage = hochwasser.Hochwasserlage.from_dict(a.hochwasser)
    stufe, text = hochwasser.einstufung(lage)
    status = {"hoch": design.RISIKO, "mittel": design.WARNUNG}.get(stufe, design.OK)
    st.markdown(design.marke(status, text))
    for g in lage.gebiete:
        if g.betroffen:
            st.caption(f"{g.titel}: **{'; '.join(hochwasser.treffer_text(t) for t in g.treffer)}**")
    frei = [g.titel for g in lage.gebiete if not g.betroffen]
    if frei:
        st.caption("Am Punkt nicht verzeichnet: " + ", ".join(frei) + ".")
    st.caption(
        f"Quelle: {lage.quelle}; Lizenz: {lage.lizenz}; abgefragt {datetime.fromisoformat(lage.abgerufen):%d.%m.%Y}. "
        "Punktabfrage an den Objektkoordinaten – Grundstücksgrenzen und Starkregen sind nicht berücksichtigt. "
        "Verbindlich ist die Auskunft der unteren Wasserbehörde."
    )


def live_panel(prop: Property) -> None:
    st.markdown("#### Live-Abgleich Standort")
    if not (prop.adresse or prop.ort or prop.lat is not None):
        st.info("Ort oder Adresse erfassen, dann werden Standortdaten automatisch abgerufen.")
        return
    c1, c2 = st.columns([3, 1])
    erzwingen = c2.button("Jetzt aktualisieren", key="live_refresh")
    a = abgleich_holen(prop, erzwingen) if (db.kv_get("auto_abgleich", True) or erzwingen) else None
    if a is None:
        c1.caption("Automatischer Abgleich ist in den Einstellungen ausgeschaltet.")
        return
    g = a.gemeinde or {}
    c1.caption(
        f"Gemeinde: **{g.get('name') or '–'}** · AGS {g.get('ags') or '–'} · {g.get('bundesland') or '–'} · "
        f"Stand {a.abgerufen[:16].replace('T', ' ')} (automatische Erneuerung nach "
        f"{load_defaults().get('marktdaten', {}).get('max_alter_tage', 30)} Tagen) · Quellen: {', '.join(a.quellen) or '–'}"
    )
    for f in a.fehler:
        st.warning(f)
    if g.get("anzeige") and "ACHTUNG" in g.get("anzeige", ""):
        st.warning(g["anzeige"])
    k1, k2, k3 = st.columns(3)
    if a.bevoelkerung:
        k1.metric(
            "Einwohner (letzter Stand)",
            f"{a.bevoelkerung[-1][1]:,}".replace(",", "."),
            help=f"Jahr {a.bevoelkerung[-1][0]}",
        )
    k2.metric("Entwicklung 5 Jahre", pct(a.trend_5j, 1))
    k3.metric("Entwicklung 10 Jahre", pct(a.trend_10j, 1))
    cc1, cc2 = st.columns(2)
    verlauf = marktdaten.bevoelkerung_fuer_diagramm(a.bevoelkerung)
    if len(verlauf) >= 2:
        cc1.plotly_chart(
            charts.line_xy(
                [j for j, _ in verlauf],
                {"Einwohner": [v for _, v in verlauf]},
                f"Einwohnerentwicklung seit {verlauf[0][0]} (Wikidata)",
                "Jahr",
                "Einwohner",
            ),
            width="stretch",
        )
    if a.umfeld:
        cc2.dataframe(
            pd.DataFrame(
                [
                    {
                        "Kategorie": v["bezeichnung"],
                        "Radius": f"{v['radius_m']} m",
                        "Anzahl": v["anzahl"],
                        "nächste": f"{v['naechste_m']} m" if v["naechste_m"] is not None else "–",
                    }
                    for v in a.umfeld.values()
                ]
            ),
            hide_index=True,
            width="stretch",
        )
    bodenrichtwert_panel(a)
    hochwasser_panel(a)
    mietenstufe_panel(a)
    wertentwicklung_panel(a)
    zensus_panel(prop)
    regionalstatistik_panel(a)
    if a.vorschlag_lage:
        st.markdown("**Vorschläge für den Lage-Score aus den Daten**")
        for k, (pkt, txt) in a.vorschlag_lage.items():
            mx = dict((kk, m) for kk, _, m in LAGE_KRITERIEN)[k]
            st.markdown(f"- {dict((kk, lbl) for kk, lbl, _ in LAGE_KRITERIEN)[k]}: **{pkt}/{mx}** – {txt}")
        if st.button("Vorschläge übernehmen", key="lage_vorschlag"):
            for k, (pkt, txt) in a.vorschlag_lage.items():
                ss.lage[k] = pkt
                ss.lage_text[k] = txt
                st.session_state[f"known_{k}"] = True
                st.session_state[f"lage_{k}"] = pkt
                st.session_state[f"lt_{k}"] = txt
            st.rerun()

    st.markdown("#### KI-Standortrecherche (Mietspiegel, Angebotsmieten, Arbeitsmarkt)")
    r = recherche_laden(prop)
    if r:
        alt = (date.today() - date.fromisoformat(r["abgerufen"])).days
        st.caption(
            f"Stand {date.fromisoformat(r['abgerufen']):%d.%m.%Y}"
            + (" – **veraltet, bitte aktualisieren**" if alt > 30 else "")
        )
        d = r["daten"]
        m = st.columns(4)
        von, bis = d.get("vergleichsmiete_qm_von"), d.get("vergleichsmiete_qm_bis")
        m[0].metric("Vergleichsmiete €/m²", f"{num(von)}–{num(bis)}" if von or bis else "–")
        m[1].metric("Angebotsmiete Median €/m²", num(d.get("angebotsmiete_qm_median")))
        m[2].metric(
            "Leerstand",
            pct(d["leerstandsquote_prozent"] / 100, 1) if d.get("leerstandsquote_prozent") is not None else "–",
        )
        m[3].metric(
            "Arbeitslosenquote",
            pct(d["arbeitslosenquote_prozent"] / 100, 1) if d.get("arbeitslosenquote_prozent") is not None else "–",
        )
        st.write(d.get("zusammenfassung", ""))
        for risk in d.get("risiken", []):
            st.markdown(design.marke(design.WARNUNG, risk))
        if d.get("quellen"):
            st.dataframe(pd.DataFrame(d["quellen"]), hide_index=True, width="stretch")
        with st.expander("Vollständiger Recherchebericht"):
            st.markdown(r.get("bericht", ""))
    with st.expander("Recherche kostenlos über claude.ai (dein Abo)", expanded=not r):
        st.caption("Auftragstext kopieren → auf claude.ai einfügen (Websuche an) → Antwort hier einfügen → Übernehmen.")
        st.code(ki.prompt_standort(prop.ort or "", prop.bundesland, prop.plz, prop.adresse), language=None)
        ant = st.text_area("Antwort von claude.ai", height=150, key="rech_antwort")
        if knopf("Recherche übernehmen", ant, "Bitte zuerst die Antwort von claude.ai einfügen."):
            try:
                d = ki.antwort_einlesen(ant, ki.KiStandort)
                db.kv_set(
                    recherche_key(prop),
                    {
                        "abgerufen": date.today().isoformat(),
                        "daten": d.model_dump(),
                        "bericht": d.zusammenfassung,
                        "hinweise": ["über claude.ai (Abo)"],
                    },
                )
                st.rerun()
            except ki.KiFehler as exc:
                st.error(str(exc))
    kann = ki.verfuegbar(ss.get("api_key"))
    if kann and st.button(
        "KI-Recherche per API (kostenpflichtig)" if not r else "KI-Recherche per API aktualisieren (kostenpflichtig)",
        disabled=not kann or not prop.ort,
        help=None if kann else "API-Schlüssel unter Einstellungen → KI eintragen",
    ):
        try:
            with st.spinner("Claude recherchiert öffentliche Quellen (1–3 Minuten) …"):
                res = ki.standort_recherche(
                    prop.ort,
                    prop.bundesland,
                    prop.plz,
                    prop.adresse,
                    prop.wohnflaeche,
                    prop.baujahr,
                    api_key=ss.get("api_key"),
                )
            db.kv_set(
                recherche_key(prop),
                {
                    "abgerufen": res.abgerufen.isoformat(),
                    "daten": res.daten.model_dump(),
                    "bericht": res.bericht,
                    "hinweise": res.hinweise,
                },
            )
            st.rerun()
        except ki.KiFehler as exc:
            st.error(str(exc))
    st.caption(
        "Angebotsmieten sind keine Vertragsmieten; Werte mit Quelle prüfen. Ergebnisse werden gespeichert und "
        "nach 30 Tagen als veraltet markiert."
    )
    st.divider()


STANDORT_AUSWAHL = {
    "laerm": ("Lärm (Straße, Bahn, Gewerbe)", ["gering", "mittel", "hoch"]),
    "hochwasser": ("Hochwasser-/Starkregenrisiko", ["keins", "gering", "mittel", "hoch"]),
    "marktliquiditaet": ("Marktliquidität (wie schnell verkäuflich)", ["hoch", "mittel", "niedrig"]),
    "bevoelkerungsprognose": ("Bevölkerungsprognose (z. B. Wegweiser Kommune)", ["wachsend", "stabil", "schrumpfend"]),
    "neubau_konkurrenz": ("Neubau-Konkurrenz im Umfeld", ["gering", "mittel", "hoch"]),
}


def _zk(z: dict, feld: str) -> dict:
    return z.get(feld) or {}


def zensus_panel(prop: Property) -> None:
    """Zensus 2022: Bestandsmiete €/m² und Leerstand im Umfeld und in der Region (amtlich, lokal)."""
    st.markdown("**Zensus 2022: Miete und Leerstand rund um das Objekt**")
    z = zensus_lage(prop)
    if z is None:
        st.caption(
            "Amtliche Rasterdaten des Statistischen Bundesamts (Stichtag 15.05.2022): Nettokaltmiete je m² und "
            "Leerstand je 100-m-/1-km-Quadrat. Einmal laden, danach offline."
        )
        zensus_laden_knopf("zensus_laden_lage")
        return
    m = st.columns(4)
    for spalte, feld, titel, einheit in (
        (m[0], "miete_mikro", "Miete Umfeld", "€/m²"),
        (m[1], "miete_makro", "Miete Region", "€/m²"),
        (m[2], "leerstand_mikro", "Leerstand Umfeld", "%"),
        (m[3], "leerstand_makro", "Leerstand Region", "%"),
    ):
        k = _zk(z, feld)
        if k.get("wert") is None:
            spalte.metric(titel, "unbekannt", help="; ".join(z.get("hinweise") or []) or "keine Zellen mit Wert")
            continue
        wert = num(k["wert"]) + " €/m²" if einheit == "€/m²" else pct(k["wert"] / 100, 1)
        radius = f"{k['radius_m']} m" if k["radius_m"] < 1000 else f"{k['radius_m'] / 1000:g} km".replace(".", ",")
        detail = f"{k['zellen']} Quadrate à {k['aufloesung']} im Umkreis von {radius}"
        detail += (
            f", {k['wohnungen']:,.0f} Mietwohnungen, gewichtet".replace(",", ".")
            if k.get("gewichtet")
            else ", Mittelwert"
        )
        spalte.metric(titel, wert, help=detail)
    st.caption(
        "Bestandsmieten aller vermieteten Wohnungen am 15.05.2022 – keine Angebotsmieten. "
        + " ".join(z.get("hinweise") or [])
        + f" Quelle: {z.get('quelle')}."
    )


KREISRASTER_KEY = "kreisraster"  # lokale Kreistabelle aus dem importierten PDF (nie ins Repository)


def kreisraster_laden() -> kreisraster.KreisRaster | None:
    return kreisraster.KreisRaster.aus_dict(db.kv_get(KREISRASTER_KEY))


def kreisraster_import() -> None:
    """PDF mit Kreistabelle hochladen und lokal ablegen."""
    up = st.file_uploader("PDF mit Kreistabelle (bleibt lokal)", type=["pdf"], key="kreisraster_pdf")
    if up is not None and st.button("Kreistabelle übernehmen", key="kreisraster_uebernehmen"):
        try:
            r = kreisraster.aus_pdf(up.getvalue(), up.name)
        except kreisraster.FormatFehler as exc:
            st.error(str(exc))
            return
        db.kv_set(KREISRASTER_KEY, r.als_dict())
        st.success(f"{len(r.werte)} Kreise aus „{up.name}“ übernommen.")
        st.rerun()


def kreisraster_panel(
    prop: Property, e: standort.StandortEingaben, key: str | None, faktor: float | None
) -> tuple[kreisraster.KreisWert | None, str | None]:
    """Kreis-Prognose 2045 aus dem importierten PDF; gibt den bestätigten Kreis und die Quellenangabe zurück."""
    st.markdown("**Bevölkerungsprognose 2045 des Kreises (BBSR, aus PDF)**")
    st.caption(design.marke(design.INFO, kreisraster.hinweis_direkte_quelle()))
    r = kreisraster_laden()
    if r is None:
        st.caption(
            "Noch keine Kreistabelle importiert. Ein PDF mit der Tabelle „Alle 400 Kreise“ (z. B. das Begleit-PDF "
            "„Wo 2045 noch jemand wohnt“) hochladen – es wird nur lokal gespeichert."
        )
        kreisraster_import()
        return None, None
    quelle = kreisraster.quelle(r)
    bestaetigt = r.finden(e.kreis_raster)
    abg = db.marktdaten_get(marktdaten.cache_key(prop.adresse, prop.plz, prop.ort, prop.lat, prop.lon))
    ags = ((json.loads(abg).get("gemeinde") or {}).get("ags")) if abg else None
    vorschlag = bestaetigt or kreisraster.vorschlag(r, prop.bundesland, prop.ort, ags)
    laender = r.bundeslaender()
    bl_start = (vorschlag.bundesland if vorschlag else prop.bundesland) or laender[0]
    c1, c2, c3 = st.columns([2, 3, 1], vertical_alignment="bottom")
    bl = c1.selectbox(
        "Bundesland", laender, index=laender.index(bl_start) if bl_start in laender else 0, key=f"kr_bl_{ss.pid}"
    )
    kreise = r.kreise(bl)
    namen = [k.name for k in kreise]
    idx = namen.index(vorschlag.name) if vorschlag and vorschlag.bundesland == bl else None
    wahl = c2.selectbox("Kreis", namen, index=idx, placeholder="Kreis wählen", key=f"kr_kreis_{ss.pid}")
    neu = next((k for k in kreise if k.name == wahl), None)
    if c3.button("Bestätigen", key=f"kr_ok_{ss.pid}", disabled=not key or neu is None or neu == bestaetigt):
        db.kv_set(key, {**e.model_dump(), "kreis_raster": neu.schluessel})
        st.rerun()
    if bestaetigt is None:
        st.caption(
            ("Vorschlag aus dem Ort – " if vorschlag else "")
            + "Kreis prüfen und bestätigen; erst dann zählt die Prognose in der Standortbewertung."
            + ("" if key else " Objekt zuerst speichern.")
        )
    k = bestaetigt or neu
    if k is not None:
        m = st.columns(3)
        m[0].metric(
            f"Bevölkerung bis 2045 · Note {k.zukunft_note}",
            pct(k.bevoelkerung_2045, 1),
            help="gegenüber 2022, BBSR-Raumordnungsprognose 2045 (Kreisdurchschnitt)",
        )
        m[1].metric(
            f"Kreis-Ø Jahresmieten · Note {k.preis_note}",
            num(k.jahresmieten, 1),
            help="Angebots-Kaufpreis geteilt durch Jahres-Angebotsmiete, Kreisdurchschnitt (kommerzielle "
            "Angebotsdaten laut PDF) – nur zur Orientierung, fließt nicht in die Bewertung ein",
        )
        m[2].metric("Kreis-Ø Bruttorendite", pct(k.brutto, 1), help="Angebotsdaten laut PDF, vor Kosten")
        if vergleich := kreisraster.faktor_vergleich(faktor, k):
            st.caption(vergleich + ". Kreisdurchschnitte – im selben Kreis liegen sehr unterschiedliche Lagen.")
    st.caption(f"Quelle: {quelle}. Importiert am {date.fromisoformat(r.importiert):%d.%m.%Y}.")
    with st.expander("Kreistabelle ersetzen oder entfernen"):
        kreisraster_import()
        if st.button("Kreistabelle entfernen", key="kreisraster_entfernen"):
            db.kv_set(KREISRASTER_KEY, None)
            st.rerun()
    return bestaetigt, quelle if bestaetigt else None


def standort_abschnitt(prop: Property, faktor: float | None = None) -> None:
    """Roadmap #13: Makro-, Mikro-, Zukunftsscore (Logik in realestate.standort)."""
    st.markdown("#### Standortbewertung: Makro, Mikro, Zukunft")
    key = f"standort:{ss.pid}" if ss.pid else None
    e = standort.StandortEingaben.model_validate(db.kv_get(key) or {}) if key else standort.StandortEingaben()
    abg = None
    if prop.adresse or prop.ort or prop.lat is not None:
        roh = db.marktdaten_get(marktdaten.cache_key(prop.adresse, prop.plz, prop.ort, prop.lat, prop.lon))
        abg = json.loads(roh) if roh else None
    rech = recherche_laden(prop) or {}
    daten = {**rech.get("daten", {}), "abgerufen": rech.get("abgerufen")} if rech else None
    with st.expander("Eigene Angaben (Lärm, Hochwasser, Liquidität, Prognose, Neubau)", expanded=False):
        with st.form(f"standort_form_{ss.pid}"):
            werte: dict = {}
            quellen: dict = {}
            for f, (label, opts) in STANDORT_AUSWAHL.items():
                c1, c2 = st.columns([2, 3])
                akt = getattr(e, f)
                v = c1.selectbox(label, ["unbekannt", *opts], index=(opts.index(akt) + 1) if akt in opts else 0)
                werte[f] = None if v == "unbekannt" else v
                quellen[f] = c2.text_input("Quelle", e.quellen.get(f, ""), key=f"sq_{f}", placeholder="Quelle, Stand")
            for f, label in (("arbeitslosenquote", "Arbeitslosenquote %"), ("leerstandsquote", "Leerstandsquote %")):
                c1, c2 = st.columns([2, 3])
                kenn = c1.checkbox(f"{label} bekannt", getattr(e, f) is not None, key=f"sk_{f}")
                v = c1.number_input(label, 0.0, 100.0, float(getattr(e, f) or 0.0), step=0.1, key=f"sv_{f}")
                werte[f] = v if kenn else None
                quellen[f] = c2.text_input("Quelle", e.quellen.get(f, ""), key=f"sq_{f}", placeholder="Quelle, Stand")
            if st.form_submit_button("Speichern", disabled=not key):
                e = standort.StandortEingaben(
                    **werte, quellen={k: v for k, v in quellen.items() if v.strip()}, kreis_raster=e.kreis_raster
                )
                db.kv_set(key, e.model_dump())
                st.rerun()
        if not key:
            st.caption("Objekt zuerst speichern, dann lassen sich die Angaben ablegen.")
    kreis, kreis_quelle = kreisraster_panel(prop, e, key, faktor)
    s = standort.bewerten(prop, abg, daten, e, zensus_lage(prop), kreis, kreis_quelle)
    k = st.columns(4)
    for spalte, t in zip(k, (s.makro, s.mikro, s.zukunft), strict=False):
        spalte.metric(
            t.name.split(" (")[0],
            "unbekannt" if t.score is None else f"{t.score:.0f}/100",
            help=f"Abdeckung {t.abdeckung:.0%}" + (f" – {t.grund}" if t.grund else ""),
        )
    k[3].metric("Gesamt", "unbekannt" if s.gesamt is None else f"{s.gesamt:.0f}/100")
    for t in (s.makro, s.mikro, s.zukunft):
        if t.grund:
            st.caption(f"{t.name}: {t.grund}")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Bereich": t.name.split(" (")[0],
                    "Indikator": i.name,
                    "Wert": i.wert,
                    "Punkte": "–" if i.punkte is None else f"{i.punkte * 100:.0f} %",
                    "Gewicht": f"{i.gewicht:.0f}",
                    "Quelle": i.quelle or "–",
                    "Stand": i.stand or "–",
                }
                for t in (s.makro, s.mikro, s.zukunft)
                for i in t.indikatoren
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    if s.zielgruppen:
        st.markdown("**Zielgruppen nach Wohnungsgröße**")
        st.dataframe(
            pd.DataFrame(
                [{"Zielgruppe": z.gruppe, "Einheiten": z.einheiten, "Passung": z.passung} for z in s.zielgruppen]
            ),
            hide_index=True,
            width="stretch",
        )
    st.caption(" ".join(s.hinweise) + (" Quellen: " + "; ".join(s.quellen) if s.quellen else ""))
    st.divider()


def location_tab(prop: Property, faktor: float | None = None) -> None:
    live_panel(prop)
    standort_abschnitt(prop, faktor)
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
    z = zensus_lage(prop)
    if z:
        ist = [u.ist_kaltmiete / u.wohnflaeche for u in prop.wohnungen if u.ist_kaltmiete and u.wohnflaeche]
        mi, ma = _zk(z, "miete_mikro").get("wert"), _zk(z, "miete_makro").get("wert")
        teile = [f"Umfeld {num(mi)} €/m²" if mi else None, f"Region {num(ma)} €/m²" if ma else None]
        text = " · ".join(x for x in teile if x)
        if text:
            vergleich = f" – deine Ø Ist-Kaltmiete: **{num(sum(ist) / len(ist))} €/m²**" if ist else ""
            st.info(
                f"**Zensus 2022 (Bestandsmieten, Stichtag 15.05.2022):** {text}{vergleich}. Kein Neuvertragsniveau – "
                "für die Marktmiete Mietspiegel und Angebote unten ergänzen.",
                icon=":material/query_stats:",
            )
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
    eigene = [
        (u.ist_kaltmiete / u.wohnflaeche) for u in prop.wohnungen if u.ist_kaltmiete and u.wohnflaeche and u.vermietet
    ]
    eigen_qm = sum(eigene) / len(eigene) if eigene else None
    rd = (recherche_laden(prop) or {}).get("daten", {})
    refs = [
        ("Eigene IST-Miete (Ø der vermieteten WE)", eigen_qm, "Mietverträge/Erfassung"),
        ("Mietspiegel von", rd.get("vergleichsmiete_qm_von"), "KI-Recherche"),
        ("Mietspiegel bis", rd.get("vergleichsmiete_qm_bis"), "KI-Recherche"),
        ("Angebotsmiete Median", rd.get("angebotsmiete_qm_median"), "KI-Recherche (Angebote ≠ Verträge)"),
        ("Zensus 2022 Ø Bestandsmiete", rd.get("bestandsmiete_qm_zensus"), "KI-Recherche/Zensus"),
        ("Vergleichsmieten (eigene Liste) Median", stats["median"] if stats else None, "eigene Einträge"),
    ]
    if any(v for _, v, _ in refs[1:]):
        st.markdown("**Abgleich €/m² (live aus Recherche und eigener Liste)**")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Referenz": n,
                        "€/m²": num(v),
                        "Abweichung eigene Miete": pct(eigen_qm / v - 1, 1) if v and eigen_qm else "–",
                        "Quelle": q,
                    }
                    for n, v, q in refs
                ]
            ),
            hide_index=True,
            width="stretch",
        )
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
        mw_e = marktwert_laden(ss.pid)
        rech = (recherche_laden(prop) or {}).get("daten", {})
        default_vgl, herkunft = marktwert.vergleichsmiete_vorschlag(
            mw_e,
            rech.get("vergleichsmiete_qm_von"),
            rech.get("vergleichsmiete_qm_bis"),
            stats["median"] if stats else None,
        )
        if herkunft:
            st.caption(f"Vorbelegt: {herkunft} – bitte prüfen.")
        vgl = st.number_input(
            "Ortsübliche Vergleichsmiete €/m² (Mietspiegel)",
            0.0,
            value=round(default_vgl, 2) if default_vgl is not None else None,
            step=0.1,
            help="Dauerhaft mit Quelle und Stand unter *Marktwert → Grundlagen erfassen* speichern.",
        )
        kapp = st.radio(
            "Kappungsgrenze",
            [0.20, 0.15],
            index=1 if mw_e.kappungsgrenze == 0.15 else 0,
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
