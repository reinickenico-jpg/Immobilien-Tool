"""Cashflow im Mittelpunkt: gemeinsame Bausteine für Analyse und Investmentrechner.

Oben das Ergebnis (monatlicher Überschuss bzw. Zuschussbedarf vor Steuern mit Aufschlüsselung), darunter der Verlauf
über die Jahre mit den Annahmen direkt am Diagramm. Die Rechnung liegt in ``realestate.cashflow_fokus`` bzw. im
Rechenkern; hier wird nur angezeigt. Inseratsdaten (Name, Adresse) nie als HTML – Tabellen sind Markdown.
"""

from __future__ import annotations

from collections.abc import Callable

import streamlit as st

from realestate import cashflow_fokus as cff
from realestate import charts, design, verlauf
from realestate.cashflow_fokus import CashflowKopf, Nebenwert, betrag
from realestate.formatting import eur
from realestate.verlauf import Jahreswert

ss = st.session_state
# Werkzeugleiste (Zoom, Export) ausblenden: Antippen eines Jahres soll auswählen, nicht zoomen
OHNE_WERKZEUGLEISTE = {"displayModeBar": False, "scrollZoom": False}


def _farbe(art: str) -> tuple[str, str]:
    """Delta-Farbe und Pfeil zum Betrag; Farbe nie allein (Vorzeichen und Text stehen dabei)."""
    if art == cff.UEBERSCHUSS:
        return "green", "up"
    if art == cff.ZUSCHUSS:
        return "red", "down"
    return "off", "off"


def aufschluesselung_md(kopf: CashflowKopf) -> str:
    """Markdown-Tabelle, Beträge rechtsbündig (Ziffern gleicher Breite per CSS)."""
    zeilen = ["| So entsteht der Betrag | €/Monat |", "|:---|---:|"]
    for i, p in enumerate(kopf.positionen):
        zeichen = "" if i == 0 else "− "
        zeilen.append(f"| {zeichen}{p.name} | {betrag(p.betrag)} |")
    ergebnis = kopf.art if kopf.art in (cff.UEBERSCHUSS, cff.ZUSCHUSS) else "Cashflow"
    zeilen.append(f"| **= {ergebnis} vor Steuern** | **{betrag(kopf.betrag)}** |")
    return "\n".join(zeilen)


def nebenwerte_md(werte: list[Nebenwert]) -> str:
    zeilen = ["| Weitere Kennzahlen | |", "|:---|---:|"]
    zeilen += [f"| {w.name} · *{w.zusatz}* | {w.wert} |" if w.zusatz else f"| {w.name} | {w.wert} |" for w in werte]
    return "\n".join(zeilen)


def cashflow_kopf(
    kopf: CashflowKopf,
    nebenwerte: list[Nebenwert],
    szenario: str,
    aktionen: Callable[[], None] | None = None,
    schluessel: str = "cashflow_kopf",
) -> None:
    """Ergebnis zuerst: Szenario, großer Betrag mit eindeutiger Beschriftung, Aufschlüsselung, Nebenwerte."""
    with st.container(border=True, key=schluessel):
        st.caption(f"Szenario: {szenario}")
        links, rechts = st.columns([3, 2], gap="large")
        with links:
            farbe, pfeil = _farbe(kopf.art)
            st.metric(
                kopf.titel,
                kopf.text + (" / Monat" if kopf.betrag is not None else ""),
                delta=kopf.erklaerung,
                delta_color=farbe,
                delta_arrow=pfeil,
                help="Mieteinnahmen − laufende Kosten − Kreditrate, im ersten Jahr. Steuern sind nicht enthalten "
                "(rechts: nach Steuern).",
            )
            st.markdown(aufschluesselung_md(kopf))
            if kopf.fehlend:
                st.markdown(design.marke(design.WARNUNG, "**Fehlt für die Berechnung:** " + "; ".join(kopf.fehlend)))
        with rechts, st.container(key=f"{schluessel}_neben"):
            st.markdown(nebenwerte_md(nebenwerte))
            if aktionen:
                aktionen()


# --- Entwicklung über die Jahre ---------------------------------------------------------------------------------


def _vergleich_md(zeilen: list[cff.Vergleichszeile], geaendert: bool) -> str:
    def w(z: cff.Vergleichszeile, x: float | None) -> str:
        return betrag(x, vorzeichen=z.einheit != "€")  # Bestände (Restschuld) ohne Vorzeichen, Flüsse mit

    if geaendert:
        kopf = ["| Jahr im Detail | Ausgangsannahme | Deine Annahme | Unterschied |", "|:---|---:|---:|---:|"]
        return "\n".join(
            kopf
            + [
                f"| {z.kennzahl} ({z.einheit}) | {w(z, z.basis)} | **{w(z, z.neu)}** | {betrag(z.unterschied)} |"
                for z in zeilen
            ]
        )
    return "\n".join(
        ["| Jahr im Detail | Betrag |", "|:---|---:|"]
        + [f"| {z.kennzahl} ({z.einheit}) | {w(z, z.neu)} |" for z in zeilen]
    )


def _gewaehltes_jahr(chart_key: str, jahr_key: str, n: int, standard: int) -> None:
    """Klick bzw. Antippen eines Jahres im Diagramm setzt die Jahresauswahl (vor dem Anlegen des Reglers)."""
    if jahr_key not in ss or not 1 <= ss[jahr_key] <= n:
        ss[jahr_key] = min(standard, n)
    auswahl = ss.get(chart_key) or {}
    punkte = (auswahl.get("selection") or {}).get("points") or []
    if punkte:
        jahr = int(round(float(punkte[0].get("x", 0))))
        marke = f"{chart_key}_letzte"
        if 1 <= jahr <= n and ss.get(marke) != jahr:
            ss[jahr_key] = jahr
            ss[marke] = jahr


def entwicklung(
    neu: list[Jahreswert],
    basis: list[Jahreswert] | None,
    eingaben: Callable[[], None],
    schluessel: str,
    hinweise: list[str] | None = None,
) -> None:
    """Verlauf als Kern: Annahmen direkt am Diagramm, Nulllinie, erstes positives Jahr, Jahr antippen für Beträge.

    ``basis``: Werte mit der Ausgangsannahme; nur übergeben, wenn sich die Annahme unterscheidet."""
    with st.container(border=True, key=f"{schluessel}_verlauf"):
        st.markdown("#### Wie verändert sich das über die Jahre?")
        eingaben()
        if not neu:
            st.info("Kein Verlauf berechenbar: " + ("; ".join(hinweise or []) or "Kaufpreis oder Miete fehlen."))
            return
        n = len(neu)
        chart_key, jahr_key = f"{schluessel}_cf_chart", f"{schluessel}_jahr"
        standard = int(verlauf.einstellungen()["detail_jahr"])
        _gewaehltes_jahr(chart_key, jahr_key, n, standard)
        jahr = int(ss[jahr_key])
        geaendert = basis is not None
        st.markdown(design.marke(design.INFO, cff.verlauf_kurztext(basis or neu, neu, jahr, geaendert)))
        st.caption(cff.wende_text(neu))
        cf_fig = charts.cashflow_entwicklung(neu, basis, jahr, cff.erstes_positives_jahr(neu))
        mi_fig = charts.miete_entwicklung(neu, basis, jahr)
        c1, c2 = st.columns(2)
        with c1:
            st.plotly_chart(
                cf_fig,
                width="stretch",
                on_select="rerun",
                selection_mode="points",
                key=chart_key,
                config=OHNE_WERKZEUGLEISTE,
            )
        with c2:
            st.plotly_chart(mi_fig, width="stretch", key=f"{schluessel}_miete_chart", config=OHNE_WERKZEUGLEISTE)
        st.select_slider(
            "Jahr ansehen (am Computer auch per Klick auf einen Balken)",
            options=list(range(1, n + 1)),
            key=jahr_key,
            format_func=lambda j: f"Jahr {j} ({neu[j - 1].kalenderjahr})",
        )
        st.markdown(_vergleich_md(cff.jahr_vergleich(basis or neu, neu, jahr), geaendert))
        for h in hinweise or []:
            st.caption(h)


def eur_kurz(x: float | None) -> str:
    return eur(x, 0, cff.FEHLT)
