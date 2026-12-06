"""Seite „Entscheidung“: Kauf-Freigabe, Memorandum, KI-Investment-Komitee.

Aus app.py ausgelagert; Logik und Rechnungen liegen in src/realestate (ohne Streamlit)."""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from realestate import (
    entscheidung,
    ki,
    komitee,
)
from realestate.config import (
    model_version,
)
from realestate.formatting import eur, pct
from realestate.models import (
    Property,
)
from realestate.pipeline import run
from seiten.basis import (
    SEITEN_OBJ,
    datenqualitaet_box,
    db,
    objekt_kontext,
    objekt_kopf,
    risiko_punkte,
    ss,
)


def page_decision() -> None:
    """Entscheidungsdashboard (Roadmap #21): Schnellcheck/Expertenmodus, Kauf-Freigabe, Memorandum."""
    if not ss.prop:
        st.info("Bitte zuerst ein Objekt erfassen oder laden.")
        return
    prop = ss.prop
    kontext = objekt_kontext(ss.pid)
    A = run(prop, ss.ass, ss.lage or None, ss.lage_text, ss.bewertung_manuell, mit_prognose=False, **kontext)
    aufgaben = [t["titel"] for t in db.tasks(ss.pid, offen=True)] if ss.pid else []
    e = entscheidung.entscheiden(A, risiko_punkte(prop, A), kontext.get("weg_auswertung"), aufgaben)
    objekt_kopf(prop, A, "Entscheidung")
    st.page_link(
        SEITEN_OBJ["Analyse"],
        label="Details: Analyse → Entscheidung (Marktwert, Zielpreise, Kaufpreisangebot, Fazit)",
        icon=":material/calculate:",
    )
    modus = st.segmented_control(
        "Ansicht", ["Schnellcheck", "Expertenmodus"], default="Schnellcheck", key="entscheidung_modus"
    )
    melde = {
        entscheidung.FREIGABE: st.success,
        entscheidung.VERHANDELN: st.warning,
        entscheidung.GESPERRT: st.info,
        entscheidung.NEIN: st.error,
    }[e.status]
    melde(f"**{e.titel}**  \n" + "  \n".join(e.begruendung[:6]))
    f, v, m = A.fin, A.verhandlung, A.marktwert
    c = st.columns(3)
    c[0].metric("Angebotspreis", eur(f.kosten.kaufpreis, 0))
    c[1].metric("Abbruchgrenze", eur(v.abbruchgrenze, 0), help=f"bestimmt durch: {v.abbruch_grund}")
    c[2].metric("Erstangebot", eur(v.erstangebot, 0))
    c = st.columns(3)
    c[0].metric("Marktwert Mitte", eur(m.band_mitte, 0) if m.band_mitte is not None else "unbekannt")
    c[1].metric("IST-Bruttorendite", pct(f.bruttorendite))
    c[2].metric("CF nach Steuern / Monat", eur(A.tax.cf_nach_steuern_monat, 0))
    st.caption(f"Datenqualität {pct(e.qualitaet.quote, 0)} · Modell {model_version()}")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Nächste Schritte**")
        schritte = e.naechste_schritte if modus == "Expertenmodus" else e.naechste_schritte[:3]
        for i, x in enumerate(schritte, 1):
            st.markdown(f"{i}. {x}")
        if not schritte:
            st.caption("Keine offenen Schritte.")
    with c2:
        st.markdown("**Größte Risiken**")
        risk = e.risiken if modus == "Expertenmodus" else e.risiken[:3]
        for x in risk:
            st.markdown(f"- ⚠️ {x}")
        if not risk:
            st.caption("Keine automatisch erkannten Risiken – Besichtigung und Unterlagen bleiben nötig.")
    if modus == "Expertenmodus":
        st.markdown("**Harte Ausschlusskriterien**")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Kriterium": k.name,
                        "Ergebnis": "⛔ greift"
                        if k.erfuellt
                        else "✅ nein"
                        if k.erfuellt is False
                        else "❔ nicht prüfbar",
                        "Detail": k.detail,
                    }
                    for k in e.ausschluesse
                ]
            ),
            hide_index=True,
            width="stretch",
        )
        st.caption("Kriterien in config/defaults.json → entscheidung. Unbekannte Werte lösen keinen Ausschluss aus.")
        st.markdown("**Investmentmemorandum**")
        st.dataframe(
            pd.DataFrame([{"Abschnitt": z.abschnitt, "Kennzahl": z.bezeichnung, "Wert": z.text} for z in e.zeilen]),
            hide_index=True,
            width="stretch",
        )
        datenqualitaet_box(prop, A)
    c = st.columns(2)
    name = "".join(ch if ch.isalnum() or ch in "-_ " else "_" for ch in prop.name).strip() or "Objekt"
    c[0].download_button(
        "⬇️ Memorandum (PDF)",
        entscheidung.memorandum_pdf(A, e),
        file_name=f"Memorandum_{name}.pdf",
        mime="application/pdf",
    )
    c[1].download_button(
        "⬇️ Memorandum (Excel)",
        entscheidung.memorandum_excel(A, e),
        file_name=f"Memorandum_{name}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    st.caption(
        "Gleiche Zahlen wie in der Analyse (eine Rechenfunktion). Modellrechnung – keine Anlage-, Steuer- oder "
        "Rechtsberatung. Regler-Szenarien aus der Analyse fließen hier nicht ein; es gelten die erfassten Daten."
    )
    komitee_abschnitt(prop, e)


def komitee_abschnitt(prop: Property, e) -> None:  # noqa: ANN001
    """Roadmap #20: zweite Meinung aus acht Rollen auf Basis derselben Memorandum-Zahlen (Logik in realestate.komitee)."""
    st.divider()
    st.markdown("#### Zweite Meinung: KI-Investment-Komitee")
    st.caption(
        "Acht Rollen (Makler, Investor, Bank, Steuer, Bau, Recht, Standort, Risiko) bewerten das Objekt mit "
        "genau den Zahlen oben. Kostenlos über dein Claude-Abo: Auftrag kopieren, auf claude.ai einfügen, Antwort "
        "hier einfügen. Die Kauf-Freigabe oben bleibt maßgeblich."
    )
    f = komitee.fakten(e, prop.name or "")
    schluessel = f"komitee:{ss.pid}" if ss.pid else None
    with st.expander("1 · Auftrag für claude.ai kopieren"):
        st.code(komitee.prompt(f), language=None)
    antwort = st.text_area("2 · Antwort von Claude einfügen", height=140, key="komitee_antwort")
    c1, c2 = st.columns(2)
    k = None
    if c1.button("Antwort auswerten", type="primary", key="komitee_los"):
        try:
            k = ki.antwort_einlesen(antwort, komitee.KiKomitee)
        except ki.KiFehler as exc:
            st.warning(str(exc))
    if ki.verfuegbar(ss.get("api_key")) and c2.button(
        "Mit eigenem API-Schlüssel anfragen (kostenpflichtig, eine Anfrage)", key="komitee_api"
    ):
        with st.spinner("Komitee berät …"):
            try:
                k = komitee.per_api(f, ss.get("api_key"))
            except ki.KiFehler as exc:
                st.warning(str(exc))
    if k is not None and schluessel:
        db.kv_set(schluessel, json.loads(k.model_dump_json()))
    if k is None and schluessel and db.kv_get(schluessel):
        k = komitee.KiKomitee.model_validate(db.kv_get(schluessel))
        st.caption(
            "Letzte gespeicherte Bewertung (Zahlen können sich seitdem geändert haben – Belege werden neu geprüft)."
        )
    if k is None:
        return
    erg = komitee.auswerten(k, f)
    symbol = {
        komitee.KAUFEN: "✓ kaufen",
        komitee.NACHLASS: "◐ nur mit Nachlass",
        komitee.NICHT: "✗ nicht kaufen",
        komitee.UNKLAR: "? unklar",
    }
    st.markdown(" · ".join(f"**{n}** {symbol[v]}" for v, n in erg.verteilung.items() if n))
    for w in erg.widersprueche:
        st.warning("Widerspruch: " + w)
    for h in erg.hinweise:
        st.caption("ℹ️ " + h)
    if erg.fehlende_rollen:
        st.caption("Ohne Antwort: " + ", ".join(erg.fehlende_rollen))
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Rolle": r.name,
                    "Votum": symbol[r.votum],
                    "Begründung": r.begruendung,
                    "Stärkstes Gegenargument": r.gegenargument,
                    "Belege": "; ".join(r.belege_ok) or "–",
                    "Beleg falsch": "; ".join(r.belege_falsch) or "–",
                    "Offene Fragen": "; ".join(r.offene_fragen) or "–",
                }
                for r in erg.rollen
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    if erg.zusammenfassung:
        st.caption("Zusammenfassung der KI: " + erg.zusammenfassung)
