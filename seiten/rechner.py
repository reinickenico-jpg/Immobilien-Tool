"""Seite „Investmentrechner“: Schnellrechnung mit offenen Formeln, Szenarien, Stresstest und maximalem Kaufpreis.

Rechnet mit demselben Rechenkern wie die Analyse (realestate.cockpit → finance/tax). Ergebnisse aktualisieren sich
bei jeder Eingabe sofort; gespeichert wird hier nichts (das Objekt bleibt unverändert)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from realestate import cashflow_fokus, charts, cockpit, kennzahlen, langfrist, verlauf
from realestate.config import BUNDESLAENDER, grest_table
from realestate.finance import analyze
from realestate.formatting import eur, pct
from realestate.models import Property, UnitType
from seiten import cashflow_ansicht
from seiten.basis import RECHNER_OBJEKT_LADEN, SEITEN_OBJ, db, info, ss

R = "rechner_"  # Präfix der Eingabe-Schlüssel


def _vorbelegen(prop: Property | None) -> None:
    """Eingaben aus einem Objekt und den aktuellen Annahmen übernehmen (Paket = Summe aller Wohnungen)."""
    a = ss.ass
    w = prop.wohnungen if prop else []

    def summe(feld: str) -> float | None:
        werte = [getattr(u, feld) for u in w]
        return float(sum(werte)) if werte and all(v is not None for v in werte) else None

    werte = {
        "kaufpreis": float(prop.kaufpreis or 150_000) if prop else 150_000.0,
        "wohnflaeche": float(prop.wohnflaeche or 0) if prop else 60.0,
        "ist_miete": (sum(u.ist_miete or 0 for u in prop.units if u.vermietet) if prop else 600.0),
        "ziel_miete": (summe("soll_miete") or 0.0) if prop else 650.0,
        "bundesland": (prop.bundesland if prop and prop.bundesland in BUNDESLAENDER else "Sachsen"),
        "provision": (0.0 if prop and prop.provisionsfrei else (prop.provision_quote or 0.0357) if prop else 0.0357)
        * 100,
        "notar": a.operating.notar_grundbuch_quote * 100,
        "renovierung": float(prop.renovierung_sofort or 0.0) if prop else 0.0,
        "reno_fin": prop.renovierung_finanziert if prop else True,
        "hausgeld_nu": summe("hausgeld_nicht_umlagefaehig")
        or (a.operating.hausgeld_default_je_we * max(len(w), 1) if prop else 100.0),
        "zufuehrung": summe("weg_zufuehrung") or 0.0,
        "verwaltung": a.operating.verwaltung_je_we * max(len(w), 1) if prop else a.operating.verwaltung_je_we,
        "ruecklage": a.operating.private_ruecklage_quote * 100,
        "leerstand": a.operating.mietausfall_quote * 100,
        "sonstige": a.operating.sonstige_kosten_monat,
        # Erwerbseigenkapital nach dem gewählten Finanzierungsmodus (dieselbe Rechenstelle wie die Analyse)
        "ek": analyze(prop, a).erwerbseigenkapital if prop else float(a.financing.eigenkapital),
        "zins": a.financing.sollzins * 100,
        "tilgung": a.financing.anfangstilgung * 100,
        "zinsbindung": a.financing.zinsbindung_jahre,
        "anschlusszins": a.financing.anschlusszins * 100,
    }
    for k, v in werte.items():
        st.session_state[R + k] = v


def eingaben() -> cockpit.RechnerEingaben:
    s = st.session_state
    if R + "kaufpreis" not in s:
        _vorbelegen(ss.prop if ss.get("prop") and ss.prop.kaufpreis else None)
    with st.container(border=True):
        st.markdown("**Objekt und Kauf**")
        c = st.columns(4)
        kp = c[0].number_input("Kaufpreis (€)", 0.0, step=5_000.0, format="%.0f", key=R + "kaufpreis")
        wfl = c[1].number_input("Wohnfläche (m²)", 0.0, step=1.0, format="%.1f", key=R + "wohnflaeche")
        ist = c[2].number_input(
            "Ist-Kaltmiete (€/Monat)",
            0.0,
            step=10.0,
            format="%.0f",
            key=R + "ist_miete",
            help="vertraglich vereinbart (belegt). 0 = leer stehend",
        )
        ziel = c[3].number_input(
            "Zielmiete (€/Monat, Annahme)",
            0.0,
            step=10.0,
            format="%.0f",
            key=R + "ziel_miete",
            help="erzielbare Marktmiete – nur Szenario, nie als gesichert gerechnet",
        )
        c = st.columns(4)
        bl = c[0].selectbox("Bundesland (Grunderwerbsteuer)", BUNDESLAENDER, key=R + "bundesland")
        prov = c[1].number_input("Maklerprovision (% vom Kaufpreis)", 0.0, 10.0, step=0.01, key=R + "provision")
        notar = c[2].number_input("Notar & Grundbuch (% vom Kaufpreis)", 0.0, 5.0, step=0.1, key=R + "notar")
        c[3].metric("Grunderwerbsteuer", pct(grest_table().get(bl)), help="aus den Einstellungen je Bundesland")
        c = st.columns([1, 1, 2])
        reno = c[0].number_input("Renovierungsbudget (€)", 0.0, step=1_000.0, format="%.0f", key=R + "renovierung")
        reno_fin = c[1].toggle("Renovierung mitfinanzieren", key=R + "reno_fin")
    with st.container(border=True):
        st.markdown("**Laufende Kosten** (nur, was der Eigentümer trägt)")
        c = st.columns(3)
        hg = c[0].number_input(
            "Hausgeld nicht umlagefähig (€/Monat)",
            0.0,
            step=5.0,
            format="%.0f",
            key=R + "hausgeld_nu",
            help="inklusive Zuführung zur WEG-Rücklage",
        )
        zuf = c[1].number_input(
            "davon Zuführung WEG-Rücklage (€/Monat)", 0.0, step=5.0, format="%.0f", key=R + "zufuehrung"
        )
        verw = c[2].number_input(
            "Mietverwaltung zusätzlich (€/Monat)", 0.0, step=5.0, format="%.0f", key=R + "verwaltung"
        )
        c = st.columns(3)
        rl = c[0].number_input(
            "Eigene Instandhaltungsrücklage (% vom Kaufpreis pro Jahr)", 0.0, 5.0, step=0.1, key=R + "ruecklage"
        )
        ls = c[1].number_input("Leerstand/Mietausfall (% der Miete)", 0.0, 50.0, step=0.5, key=R + "leerstand")
        so = c[2].number_input(
            "Sonstige Kosten (€/Monat)",
            0.0,
            step=5.0,
            format="%.0f",
            key=R + "sonstige",
            help="z. B. Versicherung, Rechtsschutz – nicht umlagefähig",
        )
    with st.container(border=True):
        st.markdown("**Finanzierung**")
        c = st.columns(5)
        ek = c[0].number_input("Eigenkapital (€)", 0.0, step=5_000.0, format="%.0f", key=R + "ek")
        zins = c[1].number_input("Sollzins (% pro Jahr)", 0.0, 15.0, step=0.05, key=R + "zins")
        tilg = c[2].number_input("Anfangstilgung (% pro Jahr)", 0.0, 15.0, step=0.1, key=R + "tilgung")
        zb = c[3].number_input("Zinsbindung (Jahre)", 1, 30, step=1, key=R + "zinsbindung")
        az = c[4].number_input("Anschlusszins (% pro Jahr)", 0.0, 15.0, step=0.1, key=R + "anschlusszins")
    if zuf > hg:
        st.warning(
            "Die Zuführung ist Teil des nicht umlagefähigen Hausgelds und kann nicht höher sein – sie wird gekappt."
        )
        zuf = hg
    return cockpit.RechnerEingaben(
        kaufpreis=kp,
        wohnflaeche=wfl or None,
        ist_miete=ist,
        ziel_miete=ziel or None,
        bundesland=bl,
        provision_quote=prov / 100,
        notar_quote=notar / 100,
        renovierung=reno,
        renovierung_finanziert=reno_fin,
        hausgeld_nicht_umlagefaehig=hg,
        weg_zufuehrung=zuf,
        verwaltung=verw,
        ruecklage_quote=rl / 100,
        leerstand_quote=ls / 100,
        sonstige=so,
        eigenkapital=ek,
        zins=zins / 100,
        tilgung=tilg / 100,
        zinsbindung=int(zb),
        anschlusszins=az / 100,
    )


def _e(x: float | None, d: int = 0) -> str:
    return "–" if x is None else eur(x, d)


def ergebnis_kopf(r: cockpit.Ergebnis, quelle: str, e: cockpit.RechnerEingaben) -> None:
    """Monatlicher Überschuss bzw. Zuschussbedarf vor Steuern mit Aufschlüsselung (wie in der Analyse)."""
    kosten = None
    if r.miete_monat is not None and r.cf_monat is not None and r.rate is not None:
        kosten = r.miete_monat - r.cf_monat - r.rate  # Miete − Kosten − Rate = Cashflow (dieselbe Rechnung)
    kopf = cashflow_fokus.kopf_aus_werten(r.miete_monat, kosten, r.rate, r.cf_monat, r.cf_nach_steuern_monat)
    neben = [
        cashflow_fokus.Nebenwert("Nach Steuern", cashflow_fokus.betrag(r.cf_nach_steuern_monat), "€/Monat, geschätzt"),
        cashflow_fokus.Nebenwert("Eigenkapitalbedarf", _e(r.eigenkapitalbedarf), "einmalig"),
        cashflow_fokus.Nebenwert("Darlehen", _e(r.darlehen)),
        cashflow_fokus.Nebenwert("Nettomietrendite", "–" if r.nettorendite is None else pct(r.nettorendite)),
    ]
    zins = f"Sollzins {pct(e.zins, 2)} pro Jahr, Zinsbindung {e.zinsbindung} Jahre"
    cashflow_ansicht.cashflow_kopf(kopf, neben, f"Investmentrechner – {quelle} · {zins}", schluessel="rechner_kopf")


def ergebnis_kacheln(r: cockpit.Ergebnis) -> None:
    c = st.columns(4)
    c[0].metric("Gesamtinvestition", _e(r.gesamtinvestition), help=info("Gesamtinvestition"))
    c[1].metric("Eigenkapitalbedarf", _e(r.eigenkapitalbedarf), help=info("Eigenkapitalbedarf"))
    c[2].metric(
        "Bruttomietrendite",
        "–" if r.bruttorendite is None else pct(r.bruttorendite),
        help=info("Bruttomietrendite"),
    )
    c[3].metric(
        "Nettomietrendite",
        "–" if r.nettorendite is None else pct(r.nettorendite),
        help=info("Nettomietrendite"),
    )
    c = st.columns(4)
    c[0].metric("Darlehen", _e(r.darlehen))
    c[1].metric("Kreditrate / Monat", _e(r.rate), help=info("Kreditrate"))
    c[2].metric("Cashflow / Monat", _e(r.cf_monat), help=info("Cashflow monatlich (nach Finanzierung)"))
    c[3].metric("Cashflow / Jahr", _e(r.cf_jahr), help=info("Cashflow jährlich (nach Finanzierung)"))


def cashflow_treppe(r: cockpit.Ergebnis, z: cockpit.Ergebnis | None) -> None:
    zeilen = [
        ("Kaltmiete", r.miete_monat, z.miete_monat if z else None),
        (
            "− Leerstand/Mietausfall",
            _neg(r.miete_monat, r.effektive_miete),
            _neg(z.miete_monat, z.effektive_miete) if z else None,
        ),
        (
            "− nicht umlagefähige Kosten (ohne WEG-Rücklage)",
            -r.nicht_umlagefaehig,
            -z.nicht_umlagefaehig if z else None,
        ),
        ("− Zuführung WEG-Rücklage", -r.weg_zufuehrung, -z.weg_zufuehrung if z else None),
        ("− Mietverwaltung", -r.verwaltung, -z.verwaltung if z else None),
        ("− eigene Instandhaltungsrücklage", _m(r.ruecklage), _m(z.ruecklage) if z else None),
        ("− sonstige Kosten", -r.sonstige, -z.sonstige if z else None),
        ("− Kreditrate (Zins + Tilgung)", _m(r.rate), _m(z.rate) if z else None),
        ("= Cashflow vor Steuern", r.cf_monat, z.cf_monat if z else None),
    ]
    df = pd.DataFrame(
        [
            {"Position (€/Monat)": n, "mit Ist-Miete": _e(a, 2), **({"mit Zielmiete (Annahme)": _e(b, 2)} if z else {})}
            for n, a, b in zeilen
        ]
    )
    st.dataframe(df, hide_index=True, width="stretch")


def _neg(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None else b - a


def _m(x: float | None) -> float | None:
    return None if x is None else -x


def formeln(e: cockpit.RechnerEingaben, r: cockpit.Ergebnis) -> None:
    with st.expander("Formeln und Annahmen offenlegen"):
        st.markdown(
            f"""
- **Gesamtinvestition** = Kaufpreis + Erwerbsnebenkosten (Grunderwerbsteuer, Notar/Grundbuch, Provision) +
  Renovierung = {_e(e.kaufpreis)} + {_e(r.nebenkosten)} + {_e(e.renovierung)} = **{_e(r.gesamtinvestition)}**
- **Darlehen** = Gesamtinvestition − Eigenkapital{"" if e.renovierung_finanziert else " − Renovierung (aus Eigenmitteln)"}
  = **{_e(r.darlehen)}**; **Eigenkapitalbedarf** = Gesamtinvestition − Darlehen = **{_e(r.eigenkapitalbedarf)}**
- **Kreditrate** = Darlehen × (Sollzins + Anfangstilgung) / 12 = **{_e(r.rate, 2)}**
- **Bruttomietrendite** = Ist-Kaltmiete × 12 / Kaufpreis
- **Nettomietrendite** = (Kaltmiete × 12 × (1 − Leerstand) − nicht umlagefähige Kosten − Verwaltung − sonstige −
  eigene Rücklage) × 12 / Gesamtinvestition
- **Cashflow vor Steuern** = Kaltmiete × (1 − Leerstand) − nicht umlagefähiges Hausgeld (inkl. WEG-Zuführung) −
  Verwaltung − sonstige Kosten − eigene Rücklage − Kreditrate
- **Keine Doppelzählung:** Die WEG-Zuführung steckt im nicht umlagefähigen Hausgeld und wird nicht zusätzlich
  abgezogen; die Renovierung zählt einmal in der Gesamtinvestition – finanziert erhöht sie das Darlehen, sonst den
  Eigenkapitalbedarf. Die Tilgung ist Vermögensaufbau, mindert aber die Liquidität und steht deshalb im Cashflow.
- **Steuern separat:** Abschreibung (AfA), Zinsen und Werbungskosten verändern die Steuer, nicht den Cashflow vor
  Steuern. Grundlage ist dein Steuerprofil unter *Einstellungen*. Keine Steuerberatung.
- Fehlt die Miete, bleiben Rendite und Cashflow leer – nichts wird als 0 angenommen.
"""
        )


SZENARIEN_KEY = cockpit.EIGENE_SZENARIEN_KEY  # Standard: config/defaults.json → cockpit.szenarien
# Anzeige im Editor: Anteile und Zinssätze in Prozent, Faktoren und €/m² unverändert
_SKALA = {"faktor": 1.0, "quote": 100.0, "euro_qm": 1.0}
_EINHEIT = {"faktor": "", "quote": " %", "euro_qm": ""}


def _zelle(ass, spec: dict, feld: str, art: str) -> float | None:  # noqa: ANN001
    """Editor-Wert: Zinssätze immer als tatsächlicher Satz des Szenarios, sonst der eigene Wert oder leer."""
    if feld in cockpit.ZINS_DELTAS:
        return cockpit.szenario_zinsen(ass, spec)[feld] * 100
    return spec[feld] * _SKALA[art] if feld in spec else None


def szenario_editor(ass) -> dict[str, dict]:  # noqa: ANN001
    """Szenarien bearbeiten (Zeilen = Stellschrauben, Spalten = Szenarien). Leer = aktuelle Annahme."""
    eigene = db.kv_get(SZENARIEN_KEY, {}) or {}
    specs = cockpit.szenario_specs(eigene)
    namen = list(specs)
    felder = cockpit.SZENARIO_FELDER
    df = pd.DataFrame(
        [
            {"Stellschraube": label + _EINHEIT[art], **{n: _zelle(ass, specs[n], f, art) for n in namen}}
            for f, (label, art) in felder.items()
        ]
    )
    with st.expander("Szenario-Annahmen bearbeiten", expanded=False, icon=":material/tune:"):
        st.caption(
            "Leere Zelle = es gilt deine aktuelle Annahme (Basis). Faktor 1,05 = 5 % mehr Miete; Mietausfall, Miet- "
            "und Wertsteigerung in %. **Zins und Anschlusszins** stehen als tatsächlicher Satz je Szenario da und "
            "lassen sich direkt ändern (z. B. 4,5). Unverändert folgen sie deinen Eingaben oben. Gespeichert wird lokal."
        )
        neu = st.data_editor(
            df,
            hide_index=True,
            disabled=["Stellschraube"],
            width="stretch",
            key="szenario_editor",
            column_config={n: st.column_config.NumberColumn(n, format="%.2f") for n in namen},
        )
        # Zins-Änderungen in Prozentpunkten aus älteren Speicherständen bleiben erhalten
        werte: dict[str, dict] = {
            n: {d: w for d, w in (eigene.get(n) or {}).items() if d in cockpit.ZINS_DELTAS.values()} for n in namen
        }
        for (f, (_, art)), (_, zeile) in zip(felder.items(), neu.iterrows(), strict=True):
            for n in namen:
                v = None if pd.isna(zeile[n]) else float(zeile[n]) / _SKALA[art]
                werte[n][f] = cockpit.zins_eingabe(ass, specs[n], f, v) if f in cockpit.ZINS_DELTAS else v
        st.markdown("**Mietentwicklung je Szenario** (optional)")
        st.caption(
            "Eigene Mieterhöhungen je Jahr: Zeile = ab welchem Jahr, Zelle = Erhöhung in % für dieses Szenario "
            "(Jahr 1 = heutige Miete, „nach 3 Jahren +5 %“ = ab Jahr 4). Dazwischen bleibt die Miete gleich. Hat ein "
            "Szenario hier Werte, ersetzen sie seine Zeile „Mietsteigerung p. a.“."
        )
        pfade = mietpfad_tabelle(specs, namen)
        for n in namen:
            werte[n][cockpit.MIETPFAD] = pfade.get(n) or None
        c1, c2 = st.columns(2)
        if c1.button("Szenarien speichern", icon=":material/save:", key="szenarien_speichern"):
            db.kv_set(SZENARIEN_KEY, werte)
            st.rerun()
        if eigene and c2.button("Auf Standard zurücksetzen", icon=":material/restart_alt:", key="szenarien_reset"):
            db.kv_set(SZENARIEN_KEY, {})
            st.rerun()
        if eigene:
            st.caption("Eigene Szenario-Werte aktiv (Standard: `config/defaults.json → cockpit.szenarien`).")
        if cockpit.szenario_specs(werte) != specs:
            st.caption("Änderungen sind sofort eingerechnet – **Szenarien speichern**, damit sie erhalten bleiben.")
    # Änderungen im Editor gelten sofort für Tabelle, Kennzahlen und Diagramme (auch ungespeichert)
    return cockpit.szenario_specs(werte)


def mietpfad_tabelle(specs: dict[str, dict], namen: list[str]) -> dict[str, list[list[float]]]:
    """Editor „Ab Jahr“ × Szenario (Erhöhung %) → je Szenario [[Jahr, Erhöhung], …]; leere Zellen fallen weg."""
    jahre = sorted({int(j) for n in namen for j, _ in specs[n].get(cockpit.MIETPFAD, [])})
    df = pd.DataFrame(
        [
            {
                "Ab Jahr": j,
                **{
                    n: next((e * 100 for jj, e in specs[n].get(cockpit.MIETPFAD, []) if int(jj) == j), None)
                    for n in namen
                },
            }
            for j in jahre
        ],
        columns=["Ab Jahr", *namen],
    ).astype({"Ab Jahr": "Int64", **{n: "float" for n in namen}})
    neu = st.data_editor(
        df,
        num_rows="dynamic",
        hide_index=True,
        width="stretch",
        key="szenario_mietpfad",
        column_config={
            "Ab Jahr": st.column_config.NumberColumn("Ab Jahr", min_value=2, max_value=100, step=1, format="%d"),
            **{
                n: st.column_config.NumberColumn(f"{n} %", min_value=-50.0, max_value=100.0, format="%.1f")
                for n in namen
            },
        },
    )
    return cockpit.mietpfade_aus_zeilen(neu.to_dict("records"), namen)


def szenarien_tab(prop: Property, ass) -> None:  # noqa: ANN001
    st.caption(
        "Annahmen je Szenario (u. a. **Mietsteigerung p. a.** und **Kostensteigerung p. a.**) direkt hier ändern – "
        "der Verlauf darunter rechnet sofort neu, alle Szenarien auf derselben Skala."
    )
    specs = szenario_editor(ass)
    entwicklung_abschnitt(prop, ass, specs)
    erg = cockpit.szenarien(prop, ass, specs)
    st.markdown("**Szenarien im ersten Jahr**")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Szenario": x.name,
                    "Miete": f"{(specs[x.name].get('miete_faktor', 1) - 1) * 100:+.0f} %",
                    "Mietentwicklung": x.mietpfad,
                    "Leerstand": pct(x.annahmen["Leerstand"], 1),
                    "Zins": pct(x.annahmen["Zins"], 2),
                    "Reparatur einmalig": _e(x.annahmen["Renovierung/Reparatur"]),
                    "Cashflow / Monat": _e(x.cf_monat),
                    "Cashflow / Jahr": _e(x.cf_jahr),
                    "nach Steuern / Monat": _e(x.cf_nach_steuern_monat),
                    "Anschlusszins": pct(x.annahmen["Anschlusszins"], 2),
                    "Rate danach": _e(x.rate_anschluss),
                    "Cashflow nach Zinsbindung": _e(x.cf_nach_zinsbindung_monat),
                }
                for x in erg
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    werte = [(x.name, x.cf_monat) for x in erg if x.cf_monat is not None]
    if werte:
        st.plotly_chart(
            charts.balken(
                [n for n, _ in werte], [v for _, v in werte], "Cashflow vor Steuern je Szenario", "€ / Monat"
            ),
            width="stretch",
        )
    st.caption(
        "„Rate danach“: Restschuld nach der Zinsbindung mit Anschlusszins und Anschlusstilgung aus den Einstellungen."
    )
    for x in erg:
        for w in x.warnungen:
            st.caption(f"{x.name}: {w}")
    matrix_abschnitt(prop, ass, specs)
    langfrist_abschnitt(prop, ass, specs)


def _wert(v: float | str | None) -> str:
    if v is None:
        return "–"
    if isinstance(v, str):
        return v
    return _e(v)


def entwicklung_abschnitt(prop: Property, ass, specs: dict[str, dict]) -> None:  # noqa: ANN001
    """Entwicklung über die Jahre je Szenario: Zeitraum wählbar, Vergleich, mehrere Diagramme, Zahlen zum Aufklappen."""
    st.subheader("Entwicklung über die Jahre")
    cfg = verlauf.einstellungen()
    jahre = st.segmented_control(
        "Zeitraum",
        cfg["horizonte"],
        default=cfg["standard_jahre"],
        format_func=lambda n: f"{n} Jahre",
        key=R + "verlauf_jahre",
    ) or int(cfg["standard_jahre"])
    verlaeufe = verlauf.szenario_verlaeufe(prop, ass, specs, int(jahre))
    if not any(v.werte for v in verlaeufe):
        st.info("Keine Entwicklung berechenbar – Kaufpreis oder Miete fehlen.")
        for v in verlaeufe:
            for h in v.hinweise:
                st.caption(f"{v.anzeige}: {h}")
        return
    st.caption(
        "Jahr 1 = heutige IST-Werte, ab Jahr 2 Prognose mit den Annahmen des Szenarios (oben unter *Szenarien "
        "anpassen* änderbar – Diagramme und Tabellen rechnen sofort neu). Fahre über ein Diagramm für die Jahreswerte."
    )

    # Kurzfassung je Szenario: wann wird der Cashflow positiv, was bleibt nach dem Zeitraum
    for col, v in zip(st.columns(len(verlaeufe)), verlaeufe, strict=True):
        with col.container(border=True):
            st.markdown(f"**{v.anzeige}**")
            if not v.werte:
                st.caption("nicht berechenbar")
                continue
            ende = v.werte[-1]
            cf_n = ende.cf_vor_steuern / 12
            st.metric(
                f"Cashflow in Jahr {ende.jahr}",
                _e(cf_n),
                delta="€ / Monat · vor Steuern",
                delta_color="green" if cf_n >= 0 else "red",
                delta_arrow="up" if cf_n >= 0 else "down",
                help="Laufender Cashflow im letzten Jahr des gewählten Zeitraums (Prognose mit den Annahmen des "
                "Szenarios). Jahr 1 steht darunter zum Vergleich.",
            )
            st.caption(
                f"Jahr 1 (heute): **{_e(v.werte[0].cf_vor_steuern / 12)} / Monat** · nach Steuern in Jahr "
                f"{ende.jahr}: {_e(ende.cf_nach_steuern / 12)} / Monat"
            )
            zuwachs = next(
                z.werte[v.anzeige] for z in verlauf.vergleich([v]) if z.kennzahl.startswith("Vermögenszuwachs")
            )
            st.metric(
                f"Vermögenszuwachs nach {jahre} Jahren",
                _wert(zuwachs),
                delta="€ · Tilgung + Wert + Cashflow − EK",
                delta_color="off" if zuwachs is None else ("green" if zuwachs >= 0 else "red"),
                delta_arrow="off" if zuwachs is None else ("up" if zuwachs >= 0 else "down"),
                help="Aufgebautes Eigenkapital + kumulierter Cashflow nach Steuern − eingesetztes Eigenkapital.",
            )
            st.caption(
                f"Cashflow positiv – vor Steuern: **{v.wende_vor.text}** · nach Steuern: **{v.wende_nach.text}**"
            )
            stopp = verlauf.tilgungsstopp(v.werte)
            if stopp is not None:
                st.caption(f":material/warning: Tilgung stoppt ab Jahr {stopp} (Details im Szenario unten)")
            for h in v.hinweise:
                if h.startswith(("Achtung", "Reparaturpuffer")):
                    st.caption(f":material/{'warning' if h.startswith('Achtung') else 'info'}: {h}")

    st.markdown(f"**Szenarien im Vergleich ({jahre} Jahre)**")
    st.dataframe(
        pd.DataFrame(
            [
                {"Kennzahl": z.kennzahl, "Einheit": z.einheit, **{n: _wert(w) for n, w in z.werte.items()}}
                for z in verlauf.vergleich(verlaeufe)
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    st.caption(
        "Laufender Cashflow = frei verfügbares Geld. Vermögensaufbau = Tilgung (bisher getilgt) und Wertsteigerung "
        "(Annahme); Vermögenszuwachs = aufgebautes Eigenkapital + kumulierter Cashflow nach Steuern − eingesetztes "
        "Eigenkapital, ohne Verkaufskosten und Steuern beim Verkauf (die zeigt *Langfristig* unten)."
    )

    reihen = {v.anzeige: v.werte for v in verlaeufe if v.werte}
    vergleich_diagramme = [
        ("miete", "Mieteinnahmen", "€ / Jahr"),
        ("laufende_kosten", "Laufende Kosten (ohne Kreditrate)", "€ / Jahr"),
        ("cf_vor_steuern", "Cashflow vor Steuern", "€ / Jahr"),
        ("kum_cf_nach_steuern", "Kumulierter Cashflow nach Steuern", "€"),
        ("restschuld", "Restschuld", "€"),
        ("eigenkapital_aufgebaut", "Aufgebautes Eigenkapital (Wert − Restschuld)", "€"),
    ]
    for i in range(0, len(vergleich_diagramme), 2):
        for col, (feld, titel, einheit) in zip(st.columns(2), vergleich_diagramme[i : i + 2], strict=True):
            col.plotly_chart(charts.verlauf_vergleich(reihen, feld, titel, einheit), width="stretch")

    st.markdown("**Je Szenario im Detail** (alle Szenarien auf derselben Skala)")
    bauer = [
        charts.verlauf_einnahmen_kosten,
        charts.verlauf_cashflow,
        charts.verlauf_kumuliert,
        charts.verlauf_finanzierung,
        charts.verlauf_zins_tilgung,
        charts.verlauf_restschuld_darlehen,
        charts.verlauf_zinsaufwand,
        charts.verlauf_vermoegen,
    ]
    figuren = {v.name: [b(v.werte) for b in bauer] for v in verlaeufe if v.werte}
    for i in range(len(bauer)):  # Wechsel zwischen den Reitern verändert die Skala nicht
        charts.gleiche_skala([f[i] for f in figuren.values()])
    for tab, v in zip(st.tabs([v.anzeige for v in verlaeufe]), verlaeufe, strict=True):
        with tab:
            if not v.werte:
                st.info("Nicht berechenbar: " + "; ".join(v.hinweise))
                continue
            st.caption("Annahmen: " + " · ".join(f"{k} {pct(w, 2)}" for k, w in v.annahmen.items()))
            diagramme = figuren[v.name]
            for i in range(0, len(diagramme), 2):
                for j, (col, fig) in enumerate(zip(st.columns(2), diagramme[i : i + 2], strict=True)):
                    col.plotly_chart(fig, width="stretch", key=f"{R}verlauf_{v.name}_{i + j}")
            for h in v.hinweise:
                st.warning(h, icon=":material/warning:")
            with st.expander("Zahlen hinter den Diagrammen"):
                df = pd.DataFrame(verlauf.tabelle(v.werte))
                betraege = [c for c in df.columns if c not in ("Jahr", "Kalenderjahr", "Art")]
                # deutsches Zahlenformat unabhängig von der Browsersprache, Spalten bleiben numerisch sortierbar
                st.dataframe(
                    df.style.format("{:,.0f}", subset=betraege, thousands=".", decimal=","),
                    hide_index=True,
                    width="stretch",
                )


def matrix_abschnitt(prop: Property, ass, specs: dict[str, dict]) -> None:  # noqa: ANN001
    """IST- und SOLL-Miete je Szenario nebeneinander – dieselbe Rechnung wie die Tabelle oben."""
    st.markdown("**Szenario-Matrix: IST- und SOLL-Miete × Best / Base / Worst**")
    matrix = cockpit.szenario_matrix(prop, ass, specs)
    if "SOLL" not in matrix:
        st.caption("Keine SOLL-Miete erfasst – Matrix nur mit IST-Miete. SOLL-Mieten trägst du je Wohnung ein.")
    zeilen = []
    for i, x in enumerate(matrix["IST"]):
        zeile = {"Szenario": f"{cockpit.SZENARIO_KURZ.get(x.name, x.name)} ({x.name})"}
        for basis, liste in matrix.items():
            y = liste[i]
            zeile[f"{basis}: Miete / Monat"] = _e(y.miete_monat)
            zeile[f"{basis}: Cashflow / Monat"] = _e(y.cf_monat)
            zeile[f"{basis}: Nettomietrendite"] = pct(y.nettorendite)
        zeilen.append(zeile)
    st.dataframe(pd.DataFrame(zeilen), hide_index=True, width="stretch")
    st.caption(" · ".join(f"{k} = {v}" for k, v in cockpit.MIETBASEN.items() if k in matrix))
    for w in sorted({w for x in matrix.get("SOLL", []) for w in x.warnungen if "SOLL-Miete" in w}):
        st.caption(f"SOLL: {w}")


def langfrist_abschnitt(prop: Property, ass, specs: dict[str, dict]) -> None:  # noqa: ANN001
    """Szenarien über die Jahre: dieselbe Prognose und derselbe Verkauf wie in der Analyse."""
    st.markdown("**Langfristig: Szenarien über die Jahre**")
    erg = langfrist.vergleichen(prop, ass, specs)
    if not any(s.meilensteine for s in erg):
        st.info("Keine Langfristrechnung möglich – Kaufpreis oder Miete fehlen.")
        return
    zeilen = [
        {
            "Szenario": s.name,
            "Jahre": m.jahr,
            "Kum. CF n. St.": _e(m.kum_cf_nach_steuern),
            "Restschuld": _e(m.restschuld),
            "Wert (geschätzt)": _e(m.wert),
            "Equity": _e(m.equity),
            "Vermögen bei Verkauf": _e(m.gesamtergebnis),
            "DSCR": kennzahlen.dscr_text(m),
            "IRR": pct(m.irr, 1) if m.irr is not None else "–",
        }
        for s in erg
        for m in s.meilensteine
    ]
    st.dataframe(pd.DataFrame(zeilen), hide_index=True, width="stretch")
    jahre = sorted({j for s in erg for j, _ in s.verlauf})
    verlauf = {s.name: [dict(s.verlauf).get(j) for j in jahre] for s in erg if s.verlauf}
    st.plotly_chart(
        charts.line_xy(jahre, verlauf, "Vermögen bei Verkauf im Jahr … je Szenario", "Verkaufsjahr", "€"),
        width="stretch",
    )
    st.caption(
        "DSCR = NOI ÷ Kapitaldienst (Zins + Tilgung) im jeweiligen Jahr – nach der Zinsbindung mit Anschlusszins; "
        "unter 1 deckt die Miete die Rate nicht. "
        "Equity = Wert − Restschuld (nicht realisiert). Vermögen bei Verkauf = Nettoerlös + kumulierter Cashflow nach "
        "Steuern − eingesetztes Eigenkapital. IRR „–“ = nicht definiert (z. B. Vollfinanzierung ohne Eigenkapital). "
        "Modellrechnung mit Annahmen – keine Vorhersage und keine Renditezusage."
    )
    for s in erg:
        for h in s.hinweise:
            st.caption(f"{s.name}: {h}")


def stress_tab(prop: Property, ass) -> None:  # noqa: ANN001
    st.caption("Eigene Stellschrauben – die Basis sind die Eingaben oben.")
    c = st.columns(4)
    spec = {
        "miete_faktor": 1 + c[0].slider("Mietänderung %", -30, 30, 0, 1, key=R + "s_miete") / 100,
        "mietausfall_quote": c[1].slider(
            "Leerstand %", 0.0, 30.0, ass.operating.mietausfall_quote * 100, 0.5, key=R + "s_leer"
        )
        / 100,
        "reparatur_je_qm": c[2].slider("Reparatur einmalig €/m²", 0, 500, 0, 10, key=R + "s_rep"),
        "anschlusszins": c[3].slider(
            "Anschlusszins %",
            0.0,
            15.0,
            ass.financing.anschlusszins * 100,
            0.25,
            # Schlüssel mit dem Ausgangswert: ändert sich der Anschlusszins oben, startet der Regler dort neu
            key=f"{R}s_az_{ass.financing.anschlusszins}",
            help="Tatsächlicher Anschlusszins nach der Zinsbindung. Startwert = Anschlusszins aus den Eingaben oben.",
        )
        / 100,
    }
    p, a, hinweise = cockpit.szenario_anwenden(prop, ass, spec)
    basis, stress = cockpit.rechnen(prop, ass), cockpit.rechnen(p, a, "Stress")
    c = st.columns(3)
    c[0].metric("Cashflow / Monat", _e(stress.cf_monat), _delta(stress.cf_monat, basis.cf_monat))
    c[1].metric(
        "Eigenkapitalbedarf",
        _e(stress.eigenkapitalbedarf),
        _delta(stress.eigenkapitalbedarf, basis.eigenkapitalbedarf),
        delta_color="inverse",
    )
    c[2].metric(
        "Cashflow nach Zinsbindung",
        _e(stress.cf_nach_zinsbindung_monat),
        _delta(stress.cf_nach_zinsbindung_monat, basis.cf_nach_zinsbindung_monat),
    )
    if abs(a.financing.anschlusszins - ass.financing.anschlusszins) > 1e-9:
        c[2].caption(f"Anschlusszins {pct(a.financing.anschlusszins, 2)} statt {pct(ass.financing.anschlusszins, 2)}")
    for h in hinweise:
        st.caption(h)


def _delta(a: float | None, b: float | None) -> str | None:
    return None if a is None or b is None or abs(a - b) < 0.5 else f"{a - b:+,.0f} €".replace(",", ".")


def maxpreis_tab(prop: Property, ass, e: cockpit.RechnerEingaben) -> None:  # noqa: ANN001
    """Höchster Kaufpreis, der alle gewählten Kriterien gleichzeitig erfüllt (Rechnung: cockpit)."""
    st.caption(
        "Miete, Kosten und Tilgung wie oben. Gesucht wird nur der Preis; Nebenkosten und Darlehen wachsen mit ihm."
    )
    c = st.columns(2)
    ek = c[0].number_input("Verfügbares Eigenkapital €", 0.0, value=float(e.eigenkapital), step=5_000.0, key=R + "m_ek")
    zins = (
        c[1].number_input(
            "Sollzins %", 0.0, 15.0, float(e.zins * 100), 0.05, format="%.2f", key=R + "m_zins", help="wie oben"
        )
        / 100
    )
    c = st.columns(3)
    mit_cf = c[0].checkbox("Mindest-Cashflow", True, key=R + "m_mit_cf")
    ziel_cf = c[0].number_input(
        "€ je Monat vor Steuern", -2_000.0, 5_000.0, 0.0, 25.0, key=R + "m_cf", disabled=not mit_cf
    )
    mit_rendite = c[1].checkbox(
        "Mindest-Nettomietrendite", False, key=R + "m_mit_rendite", help=info("Nettomietrendite")
    )
    ziel_rendite = c[1].number_input(
        "Nettomietrendite %", 0.0, 20.0, 4.5, 0.1, format="%.1f", key=R + "m_rendite", disabled=not mit_rendite
    )
    nk_deckt = c[2].checkbox(
        "Eigenkapital deckt die Nebenkosten",
        False,
        key=R + "m_nk",
        help="Viele Banken finanzieren nur den Kaufpreis; Grunderwerbsteuer, Notar und Makler kommen aus Eigenkapital.",
    )
    a = ass.model_copy(deep=True)
    a.financing.sollzins = zins
    m = cockpit.max_kaufpreis_kriterien(
        prop,
        a,
        ek,
        ziel_cf if mit_cf else None,
        ziel_rendite / 100 if mit_rendite else None,
        nk_deckt,
    )
    if m.preis is None:
        st.metric("Maximaler Kaufpreis", "–")
        (st.warning if not m.erreichbar else st.info)(m.hinweis)
    else:
        k = st.columns(4)
        k[0].metric("Maximaler Kaufpreis", eur(m.preis, 0), _delta(m.preis, e.kaufpreis))
        if m.ergebnis is not None:
            k[1].metric("Gesamtinvestition", _e(m.ergebnis.gesamtinvestition), help=info("Gesamtinvestition"))
            k[2].metric(
                "Cashflow / Monat", _e(m.ergebnis.cf_monat), help=info("Cashflow monatlich (nach Finanzierung)")
            )
            k[3].metric(
                "Nettomietrendite",
                "–" if m.ergebnis.nettorendite is None else pct(m.ergebnis.nettorendite),
                help=info("Nettomietrendite"),
            )
        st.markdown(m.hinweis)
        if e.kaufpreis and m.preis < e.kaufpreis:
            st.markdown(f":red[Der Angebotspreis liegt {eur(e.kaufpreis - m.preis, 0)} über dem tragbaren Preis.]")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Kriterium": g.kriterium,
                    "höchster Preis": eur(g.preis, 0) if g.preis is not None else "–",
                    "Ergebnis": {
                        "grenze": "begrenzt" if g.kriterium == m.bindend else "erfüllt",
                        "unerreichbar": "nicht erreichbar",
                        "immer": "immer erfüllt",
                        "unbekannt": "nicht berechenbar",
                    }[g.status]
                    + (f" – {g.hinweis}" if g.hinweis else ""),
                }
                for g in m.grenzen
            ]
        ),
        hide_index=True,
        width="stretch",
    )


def page_rechner() -> None:
    st.title("Investmentrechner")
    st.caption(
        "Schnell rechnen, bevor ein Objekt angelegt ist – oder ein gespeichertes Objekt mit anderen Annahmen prüfen. "
        "Ergebnisse aktualisieren sich bei jeder Eingabe. Gespeichert wird hier nichts."
    )
    props = {f"{p['name']} (ID {p['id']})": p["id"] for p in db.list_properties()}
    if ss.pop(RECHNER_OBJEKT_LADEN, False) and ss.get("prop"):
        # aus der Analyse über „Szenario vergleichen“: aktuelles Objekt übernehmen, ohne erneut auswählen zu müssen
        _vorbelegen(ss.prop)
        st.session_state[R + "quelle"] = next(
            (k for k, v in props.items() if v == ss.get("pid")), "– eigene Eingaben –"
        )
    c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
    wahl = c1.selectbox("Werte übernehmen aus", ["– eigene Eingaben –", *props], key=R + "quelle")
    if c2.button("Werte übernehmen", width="stretch") and wahl in props:
        _vorbelegen(db.load_property(props[wahl]))
        st.rerun()
    if wahl in props:
        p = db.load_property(props[wahl])
        if p and len([u for u in p.units if u.typ == UnitType.WOHNUNG]) > 1:
            st.caption(
                "Paket: Mieten und Kosten aller Wohnungen werden als Summe gerechnet; Details je WE in der Analyse."
            )
    oben = st.container()  # Ergebnis zuerst (auch am Handy), gefüllt nach den Eingaben
    e = eingaben()
    prop = cockpit.rechner_objekt(e)
    ass = cockpit.rechner_annahmen(e, ss.ass)
    r = cockpit.rechnen(prop, ass)
    z = cockpit.rechnen(cockpit.rechner_objekt(e, e.ziel_miete), ass, "Zielmiete") if e.ziel_miete else None
    with oben:
        ergebnis_kopf(r, wahl if wahl in props else "eigene Eingaben", e)
    st.subheader("Ergebnis im Detail")
    ergebnis_kacheln(r)
    c1, c2 = st.columns([3, 2])
    with c1:
        cashflow_treppe(r, z)
    with c2.container(border=True):
        st.markdown("**Steuerliche Wirkung (separat)**")
        st.metric(
            "Cashflow nach Steuern / Monat",
            _e(r.cf_nach_steuern_monat),
            None
            if r.steuer_effekt_monat is None
            else f"{r.steuer_effekt_monat:+,.0f} € Steuereffekt".replace(",", "."),
            help=info("Cashflow nach Steuern"),
        )
        st.caption("Aus AfA, Zinsen und Werbungskosten mit deinem Steuerprofil (Einstellungen). Keine Steuerberatung.")
        if r.steuer_einmalig:
            st.caption(f"Zusätzlich einmalig im Jahr 1 (Renovierung als Erhaltungsaufwand): {_e(r.steuer_einmalig)}")
    for w in r.warnungen:
        st.caption(f"Hinweis: {w}")
    formeln(e, r)
    t1, t2, t3 = st.tabs(["Szenarien", "Stresstest", "Maximaler Kaufpreis"])
    with t1:
        szenarien_tab(prop, ass)
    with t2:
        stress_tab(prop, ass)
    with t3:
        maxpreis_tab(prop, ass, e)
    st.page_link(
        SEITEN_OBJ["Analyse"],
        label="Ausführliche Analyse je Wohnung (Steuern, Prognose, Risiken)",
        icon=":material/calculate:",
    )
