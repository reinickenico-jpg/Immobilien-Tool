"""Seite „Vergleich“.

Aus app.py ausgelagert; Logik und Rechnungen liegen in src/realestate (ohne Streamlit)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from realestate import charts, cockpit, datenqualitaet, design, glossar, rechencache
from realestate.formatting import eur, num, pct, qm
from seiten.basis import db, dok_kennzahlen, lage_punkte, risiko_punkte, ss

MAX_OBJEKTE = 4  # mehr Spalten sind auf dem Bildschirm nicht mehr lesbar


def page_compare() -> None:
    st.title("Objektvergleich")
    st.caption("Alle Objekte mit denselben aktuellen Annahmen gerechnet, nur IST-Mieten.")
    props = db.list_properties()
    if len(props) < 1:
        st.info("Noch keine Objekte gespeichert – jedes erfasste Angebot wird automatisch gespeichert.")
        return
    opts = {f"{cockpit.kurzname(p['name'])} (ID {p['id']})": p["id"] for p in props}
    sel = st.multiselect(
        f"Objekte (bis zu {MAX_OBJEKTE})",
        list(opts),
        default=list(opts)[: min(MAX_OBJEKTE, len(opts))],
        max_selections=MAX_OBJEKTE,
        placeholder="Bitte auswählen",
    )
    if not sel:
        st.info("Bitte mindestens ein Objekt auswählen.")
        return
    spalten = {}
    roh: dict[str, dict[str, float | None]] = {z: {} for z in cockpit.BESSER_GROESSER}
    items = []
    gerechnet = []
    for name in sel:
        pr = db.load_property(opts[name])
        a = rechencache.analyse(pr, ss.ass, mit_prognose=True)
        gerechnet.append((opts[name], pr, a))
        s_ = a.summary()
        kz = a.projection.get("kennzahlen", {})
        items.append({**s_, "name": cockpit.kurzname(s_["name"])})
        spalte = cockpit.kurzname(pr.name)
        if spalte in spalten:  # gleicher Name zweimal → ID anhängen
            spalte = f"{spalte} (ID {opts[name]})"
        for zeile, wert in {
            "Kaufpreis": s_["kaufpreis"],
            "Preis €/m²": a.fin.preis_je_qm,
            "Bruttorendite": s_["bruttorendite"],
            "Faktor": s_["faktor"],
            "CF vor St./M": s_["cf_vor_monat"],
            "CF nach St./M": s_["cf_nach_monat"],
            "DSCR": s_["dscr_vor"],
            "Break-even-Preis": s_["break_even_preis"],
            "Nettovermögen Ende Prognose": kz.get("nettovermoegen_ende"),
            "Bewertung (1–5)": s_["bewertung"],
            "IRR Eigenkapital": kz.get("eigenkapitalrendite_irr"),
        }.items():
            roh[zeile][spalte] = wert
        spalten[spalte] = {
            "Ort": pr.ort or "–",
            "Kaufpreis": eur(s_["kaufpreis"], 0),
            "Erwerbskosten": eur(s_["erwerbskosten"], 0),
            "Wohnungen": s_["wohnungen"],
            "Wohnfläche": qm(s_["wohnflaeche"]),
            "Preis €/m²": eur(a.fin.preis_je_qm, 0),
            "IST-Miete/M": eur(s_["ist_kaltmiete"]),
            "Miete-Status": s_["miete_status"],
            "Miete €/m²": num(a.fin.miete_je_qm),
            "Bruttorendite": pct(s_["bruttorendite"]),
            "Faktor": num(s_["faktor"], 1),
            "Gesamtkapitalbedarf": eur(a.fin.gesamtkapitalbedarf, 0),
            "Eigenkapital": eur(a.fin.eigenkapital, 0),
            "Darlehen": eur(a.fin.darlehen, 0),
            "Zins / Tilgung": f"{pct(ss.ass.financing.sollzins)} / {pct(a.fin.anfangstilgung)}",
            "Rate/M": eur(s_["rate"]),
            "Restschuld Ende Zinsbindung": eur(a.fin.restschuld_zinsbindung, 0),
            "Zinsen bis Ende Zinsbindung": eur(a.fin.zinsen_zinsbindung, 0),
            "IRR Eigenkapital": pct(kz.get("eigenkapitalrendite_irr"))
            if kz.get("eigenkapitalrendite_irr") is not None
            else "nicht definiert",
            "CF vor St./M": eur(s_["cf_vor_monat"]),
            "CF nach St./M": eur(s_["cf_nach_monat"]),
            "DSCR": num(s_["dscr_vor"]),
            "Break-even-Preis": eur(s_["break_even_preis"], 0),
            "Nettovermögen Ende Prognose": eur(kz.get("nettovermoegen_ende"), 0),
            "Energie": pr.energieklasse or "–",
            "Baujahr": pr.baujahr or "–",
            "Bewertung (1–5)": num(s_["bewertung"], 1),
            "Fazit": s_["fazit"],
        }
    tabelle = pd.DataFrame(spalten).astype(str)
    beste = cockpit.bestwerte(roh)

    def _stil(df: pd.DataFrame) -> pd.DataFrame:
        return pd.DataFrame(
            [[charts.BESTWERT_STIL if c in beste.get(z, ()) else "" for c in df.columns] for z in df.index],
            index=df.index,
            columns=df.columns,
        )

    st.dataframe(tabelle.style.apply(_stil, axis=None), width="stretch")
    st.caption(
        "Hervorgehoben: bester Wert je Zeile (nur wenn sich die Werte unterscheiden). Ampel gegen deine Ziele: Analyse."
    )
    with st.expander("Was bedeuten die Kennzahlen?", icon=":material/info:"):
        for zeile, name in cockpit.VERGLEICH_GLOSSAR.items():
            e = glossar.erklaerung(name)
            if e is not None:
                st.markdown(f"**{zeile}** – {e.bedeutung} Formel: {e.formel}. *Grenzen:* {e.grenzen}")
    st.plotly_chart(charts.portfolio_scatter(items), width="stretch")

    bewertung_abschnitt(gerechnet)
    datenqualitaet_abschnitt(gerechnet)


def bewertung_abschnitt(gerechnet: list) -> None:
    """Gewichtete Gesamtbewertung; Gewichte frei einstellbar, Datenvollständigkeit getrennt ausgewiesen."""
    st.subheader("Gewichtete Bewertung")
    standard = cockpit.load_defaults().get("cockpit", {}).get("bewertung", {}).get("gewichte", {})
    c = st.columns(4)
    gewichte = {
        k: float(c[i].slider(f"Gewicht {k}", 0, 100, int(standard.get(k, 25)), 5, key=f"vgl_g_{k}"))
        for i, k in enumerate(["Wirtschaftlichkeit", "Lage", "Zustand", "Risiken"])
    }
    if not any(gewichte.values()):
        st.warning("Alle Gewichte stehen auf 0 – bitte mindestens ein Kriterium gewichten.")
        return
    zeilen, erklaerung = {}, {}
    for pid, pr, a in gerechnet:
        akte = cockpit.akte_laden(db, pid)
        b = cockpit.bewerten(
            pr,
            a.fin,
            akte,
            lage_punkte(pr, pid),
            [(p.kategorie, p.bewertung) for p in risiko_punkte(pr, a, pid)],
            gewichte,
        )
        name = cockpit.kurzname(pr.name)
        # Stufen statt Punktzahlen: die Punkte sind Heuristik, eine „73“ täuscht Genauigkeit vor
        zeilen[name] = {
            **{k.name: cockpit.stufe(k.punkte) for k in b.kriterien},
            "Gesamt": cockpit.stufe(b.gesamt),
            "Datenvollständigkeit": pct(b.vollstaendigkeit, 0),
        }
        erklaerung[name] = b
    st.dataframe(pd.DataFrame(zeilen).astype(str), width="stretch")
    stab = cockpit.empfindlichkeit(erklaerung, gewichte)
    reihenfolge = sorted(
        (n for n, b in erklaerung.items() if b.gesamt is not None), key=lambda n: -erklaerung[n].gesamt
    )
    if reihenfolge:
        bester = reihenfolge[0]
        b = erklaerung[bester]
        gleichauf = [z for v, z, _ in stab.knapp if v == bester]
        if gleichauf:
            st.markdown(
                f"**{bester} und {', '.join(gleichauf)} liegen praktisch gleichauf** – die Bewertung trennt sie nicht; "
                "entscheiden müssen Zahlen und Besichtigung."
            )
        else:
            st.markdown(
                f"**Vorn liegt {bester}** (Stufe {cockpit.stufe(b.gesamt)}, "
                f"{pct(b.vollstaendigkeit, 0)} Datenvollständigkeit)."
            )
        if stab.stabil:
            schritt = cockpit.load_defaults().get("cockpit", {}).get("bewertung", {}).get("empfindlichkeit_schritt", 10)
            st.caption(
                f"Die Reihenfolge ist stabil: Sie ändert sich nicht, wenn ein Gewicht um ±{schritt} verschoben wird."
            )
        else:
            st.warning(
                "**Die Reihenfolge ist empfindlich** – schon kleine Änderungen der Gewichte drehen sie:\n\n"
                + "\n".join(f"- {t}" for t in stab.kippt),
                icon=":material/balance:",
            )
        if b.vollstaendigkeit < 1:
            st.caption(
                "Achtung: Kriterien ohne Daten zählen nicht mit – ein Objekt mit Lücken kann dadurch besser "
                "aussehen, als es ist. Lücken zuerst schließen."
            )
    with st.expander("Wie die Stufen entstehen (Punkte 0–100)"):
        for n, b in erklaerung.items():
            st.markdown(f"**{n}** – gesamt {'–' if b.gesamt is None else f'{b.gesamt:.0f}'} Punkte")
            for k in b.kriterien:
                punkte = "keine Daten" if k.punkte is None else f"{k.punkte:.0f} Punkte"
                st.markdown(f"- {k.name} (Gewicht {k.gewicht:.0f}, {punkte}): {k.erklaerung}")
        grenzen = cockpit.load_defaults().get("cockpit", {}).get("bewertung", {}).get("stufen_anzeige", [])
        st.caption(
            "Stufen: " + ", ".join(f"{t} ab {g}" for g, t in grenzen) + " Punkte. Die Punkte sind eine Orientierung, "
            "keine Messung – deshalb zeigt die Tabelle nur Stufen."
        )
        st.caption(
            "Wirtschaftlichkeit aus Bruttorendite, Cashflow und DSCR; Lage aus der Standortbewertung; Zustand aus der "
            "Objektakte und der Energieklasse; Risiken aus „Stärken & Risiken“. Stufen und Standardgewichte: "
            "`config/defaults.json → cockpit.bewertung`."
        )


def datenqualitaet_abschnitt(gerechnet: list) -> None:
    st.subheader("Datenlage: belegt, geschätzt oder fehlend")
    zeilen: dict[str, dict[str, str]] = {}
    for pid, pr, a in gerechnet:
        q = datenqualitaet.bewerten(pr, a.fin, dok_kennzahlen(pid))
        zeilen[cockpit.kurzname(pr.name)] = {
            f.bezeichnung: design.zeichen(datenqualitaet.ANZEIGE[f.status], f.status) for f in q.felder
        }
        zeilen[cockpit.kurzname(pr.name)]["Quote"] = pct(q.quote, 0)
    st.dataframe(pd.DataFrame(zeilen).fillna("–").astype(str), width="stretch")
    st.caption("✓ belegt · ~ angenommen/geschätzt · ✗ fehlt · ! widersprüchlich")
