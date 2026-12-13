"""Export: Markdown-Report (12 Punkte plus Kennzahlen-Anhang), JSON, CSV und Bank-Übersicht."""

from __future__ import annotations

import csv
import io
import json
from datetime import date

from . import __version__
from .config import model_version, regelstand
from .formatting import eur, num, pct, qm
from .pipeline import FullAnalysis
from .scoring import LAGE_KRITERIEN
from .stress import hausgeld_stress, interest_stress, rent_change_stress, vacancy_stress


def _row(*cells: str) -> str:
    return "| " + " | ".join(cells) + " |"


def markdown_report(
    a: FullAnalysis,
    vergleich: list[dict] | None = None,
    risiko_punkte: list | None = None,
    szenario_specs: dict[str, dict] | None = None,
) -> str:
    """Bericht. ``risiko_punkte`` wie im Reiter *Stärken & Risiken* (sonst ohne Live-Abgleich und Dokumente
    berechnet), ``szenario_specs`` mit eigenen Szenario-Werten (sonst Konfiguration)."""
    p, f, t, b = a.prop, a.fin, a.tax, a.fin.betrieb
    L: list[str] = []
    L += [
        f"# Immobilienanalyse: {p.name}",
        "",
        f"*Erstellt am {date.today():%d.%m.%Y} · App {__version__} · {regelstand()} · "
        "keine Steuer-, Rechts- oder Anlageberatung*",
        "",
    ]
    if p.url:
        L += [f"Quelle: {p.url} (Abruf: {p.abrufdatum:%d.%m.%Y})" if p.abrufdatum else f"Quelle: {p.url}", ""]

    L += ["## 1. Kurzfazit", "", f"**{a.bewertung.fazit}**", ""]
    L += [
        _row("Kennzahl", "Wert"),
        _row("---", "---:"),
        _row("Kaufpreis", eur(f.kosten.kaufpreis, 0)),
        _row("IST-Kaltmiete / Monat", eur(f.miete.R) + f" ({f.miete.status})"),
        _row("IST-Bruttorendite", pct(f.bruttorendite)),
        _row("Wohnfläche", qm(p.wohnflaeche)),
        _row("Vermietung", f"{f.miete.vermietete_wohnungen}/{f.miete.anzahl_wohnungen} WE vermietet"),
        _row("Energie", p.energieklasse or "unbekannt"),
        _row("CF vor Steuern / Monat", eur(f.cf_vor_steuern_monat)),
        _row("CF nach Steuern / Monat (vereinfacht)", eur(t.cf_nach_steuern_monat)),
        "",
    ]
    if a.risiken:
        L += ["**Wichtigste Risiken:**", ""] + [f"- {r}" for r in a.risiken[:8]] + [""]

    L += ["## 2. Objektdaten und Einheiten", ""]
    L += [
        _row("Feld", "Wert"),
        _row("---", "---"),
        _row("Adresse", p.adresse or "unbekannt"),
        _row("Ort / Bundesland", f"{p.ort or '–'} / {p.bundesland or '–'}"),
        _row("Baujahr", str(p.baujahr or "unbekannt")),
        _row("Heizung", p.heizung or "unbekannt"),
        _row("Energieklasse / Kennwert", f"{p.energieklasse or '–'} / {num(p.energiekennwert, 0)} kWh/(m²a)"),
        _row("Erbbaurecht", {True: "ja", False: "nein", None: "unbekannt"}[p.erbbaurecht]),
        _row("Denkmal", {True: "ja", False: "nein", None: "unbekannt"}[p.denkmal]),
        _row("Erhaltungs-/Milieuschutzsatzung", {True: "ja", False: "nein", None: "unbekannt"}[p.erhaltungssatzung]),
        _row("Sanierungsgebiet", {True: "ja", False: "nein", None: "unbekannt"}[p.sanierungsgebiet]),
        _row("Letzte Modernisierung", str(p.letzte_modernisierung or "unbekannt")),
        _row("Geschosse / Aufzug", f"{p.gesamtetagen or '–'} / {JA_NEIN_TEXT[p.aufzug]}"),
        _row("Grundstücksfläche", qm(p.grundstueck_qm) if p.grundstueck_qm else "unbekannt"),
        "",
    ]
    L += [
        _row("Einheit", "Typ", "Wfl.", "vermietet", "IST-Miete", "Mietart", "SOLL", "HG ges.", "HG n.u.", "WEG-Zuf."),
        _row(*["---"] * 10),
    ]
    for u in p.units:
        L.append(
            _row(
                u.bezeichnung,
                u.typ.value,
                qm(u.wohnflaeche),
                {True: "ja", False: "nein", None: "?"}[u.vermietet],
                eur(u.ist_miete),
                u.mietart.value,
                eur(u.soll_miete),
                eur(u.hausgeld_gesamt),
                eur(u.hausgeld_nicht_umlagefaehig),
                eur(u.weg_zufuehrung),
            )
        )
    L.append("")
    if p.evidence:
        L += ["**Quellen je Feld:**", "", _row("Feld", "Wert", "Status", "Quelle", "Auszug"), _row(*["---"] * 5)]
        for e in p.evidence.values():
            L.append(_row(e.feld, str(e.wert), e.status.value, e.quelle or "", (e.auszug or "")[:80].replace("|", "/")))
        L.append("")
    if a.befunde:
        L += (
            ["**Plausibilitätsprüfung:**", ""]
            + [f"- [{x['schwere']}] {x['feld']}: {x['text']}" for x in a.befunde]
            + [""]
        )

    k = f.kosten
    L += [
        "## 3. Erwerbskosten und Finanzierung",
        "",
        _row("Position", "Betrag"),
        _row("---", "---:"),
        _row("Kaufpreis", eur(k.kaufpreis)),
        _row(f"Grunderwerbsteuer ({pct(k.grest_quote)})", eur(k.grest)),
        _row("Notar inkl. Grundschuld (geschätzt)", eur(k.notar)),
        _row("Grundbuchamt (geschätzt)", eur(k.grundbuch)),
        _row(f"Provision ({k.provision_status})", eur(k.provision)),
        _row("Weitere Erwerbskosten", eur(k.weitere)),
        _row("**Gesamte Erwerbskosten K**", eur(k.gesamt)),
        _row("Renovierung (gesondert)", eur(f.renovierung)),
        _row("Finanzierungsnebenkosten und Bereitstellungszinsen", eur(f.finanzierungskosten_einmalig)),
        _row("**Gesamtkapitalbedarf**", eur(f.gesamtkapitalbedarf)),
        _row("Darlehen L", eur(f.darlehen)),
        _row("Finanzierungsquote L/P", pct(f.finanzierungsquote)),
        _row("Erwerbseigenkapital", eur(f.eigenkapital)),
        _row("Sollzins / Tilgung", f"{pct(a.ass.financing.sollzins)} / {pct(a.ass.financing.anfangstilgung)}"),
        _row("Monatsrate A", eur(f.rate)),
        _row("Zinsen Jahr 1 (tatsächlich)", eur(f.zinsen_jahr1)),
        _row(f"Restschuld nach {a.ass.financing.zinsbindung_jahre} Jahren", eur(f.restschuld_zinsbindung)),
        _row(f"Zinsen bis Ende Zinsbindung ({a.ass.financing.zinsbindung_jahre} J.)", eur(f.zinsen_zinsbindung, 0)),
        _row("Zinsen bis Volltilgung (mit Anschlusszins)", eur(f.zinsen_gesamt, 0)),
        "",
        "*Modellierte Finanzierung – keine Bankzusage. Liquiditätsreserve separat planen.*",
        "",
    ]

    L += [
        "## 4. Hausgeld, Rücklagen und Cashflow (Monat)",
        "",
        _row("Position", "Monat", "Jahr"),
        _row("---", "---:", "---:"),
    ]
    for label, val in [
        ("IST-Kaltmiete R", f.miete.R),
        (f"− Mietausfall ({pct(a.ass.operating.mietausfall_quote, 0)})", (f.miete.R or 0) - (f.effektive_miete or 0)),
        ("= effektive Miete", f.effektive_miete),
        ("− nicht umlagef. Hausgeld ohne Rücklage (H−W)", b.H - b.W),
        ("− WEG-Zuführung W" + ("" if b.W_bekannt else " (teilw. illustrativ)"), b.W),
        ("− Mietverwaltung M", b.M),
        ("− Leerstandskosten U", b.U),
        ("− sonstige Kosten", b.S),
        ("− private Rücklage F", b.F),
        ("− Rate A", f.rate),
        ("= **CF vor Steuern**", f.cf_vor_steuern_monat),
        ("NOI", f.noi_monat),
        ("Operativer Überschuss nach Rücklagen", f.operativer_ueberschuss_nach_ruecklagen),
    ]:
        L.append(_row(label, eur(val), eur(val * 12 if val is not None else None)))
    L.append("")

    L += [
        "## 5. Renditekennzahlen",
        "",
        _row("Kennzahl", "Wert"),
        _row("---", "---:"),
        _row("Bruttorendite (P)", pct(f.bruttorendite)),
        _row("Bruttorendite (K)", pct(f.bruttorendite_erwerbskosten)),
        _row("Kaufpreisfaktor", num(f.kaufpreisfaktor, 1)),
        _row("Nettorendite vor Rücklagen", pct(f.nettorendite_vor_ruecklagen)),
        _row("Nettorendite nach Rücklagen", pct(f.nettorendite_nach_ruecklagen)),
        _row("DSCR vor Rücklagen", num(f.dscr_vor)),
        _row("DSCR nach Rücklagen", num(f.dscr_nach)),
        _row("Debt Yield", pct(f.debt_yield)),
        _row(
            "Cash-on-Cash",
            "nicht definiert (0 € Eigenkapital)" if f.coc is None else pct(f.coc) + f" (Nenner {eur(f.coc_nenner, 0)})",
        ),
        _row("Preis je m²", eur(f.preis_je_qm)),
        _row("Miete je m²", eur(f.miete_je_qm)),
        "",
    ]

    L += [
        "## 6. Steuern (vereinfachte Modellrechnung)",
        "",
        _row("Position", "Jahr 1"),
        _row("---", "---:"),
        _row("Mieteinnahmen (ohne pauschalen Mietausfall)", eur(t.mieteinnahmen)),
        _row("− Zinsen", eur(t.zinsen)),
        _row(f"− AfA ({pct(t.afa_satz, 1)} von {eur(t.afa_basis, 0)})", eur(t.afa_jahr)),
        _row("− laufende Eigentümerkosten", eur(t.laufende_kosten)),
        _row("− Verwaltung", eur(t.verwaltung)),
        _row("− Leerstandskosten", eur(t.leerstandskosten)),
        _row("− Erhaltungsaufwand sofort", eur(t.erhaltungsaufwand_sofort)),
        _row("= Steuerergebnis V+V", eur(t.steuerergebnis)),
        _row(f"Steuerwirkung ({t.methode})", eur(t.steuerwirkung_jahr)),
        _row("CF nach Steuern / Monat", eur(t.cf_nach_steuern_monat)),
        "",
    ]
    L += [_row("Steuersatz-Szenario", "Steuerwirkung p.a.", "CF nach Steuern/Monat"), _row("---", "---:", "---:")]
    for s in t.szenarien:
        L.append(_row(pct(s["steuersatz"], 1), eur(s["steuerwirkung_jahr"]), eur(s["cf_nach_monat"])))
    if t.progressiv:
        pr = t.progressiv
        L += [
            "",
            f"Progressive Vergleichsrechnung: zvE {eur(pr['zve_ohne'], 0)} → {eur(pr['zve_mit'], 0)}, "
            f"Entlastung {eur(pr['entlastung'])}, Grenzsteuersatz ca. {pct(pr['grenzsteuersatz'], 1)}.",
        ]
    L += [
        "",
        "*Tilgung, WEG-Zuführung und private Rücklage sind nicht sofort abziehbar. AfA ist nicht liquiditätswirksam.*",
        "",
    ]

    L += ["## 7. Lage-Score", ""]
    if a.lage:
        L += [_row("Kriterium", "Punkte", "Begründung"), _row("---", "---:", "---")]
        for key, label, mx in LAGE_KRITERIEN:
            v = a.lage.punkte.get(key)
            L.append(
                _row(label, f"{num(v, 0)}/{mx}" if v is not None else f"fehlt/{mx}", a.lage.begruendung.get(key, ""))
            )
        L += [
            "",
            f"**Gesamt: {num(a.lage.gesamt, 0)}/{a.lage.erreichbar}**" + (" (vorläufig)" if a.lage.vorlaeufig else ""),
            "",
        ]
    else:
        L += ["Noch nicht bewertet.", ""]

    L += [
        "## 8. Mietsteigerungspotenzial",
        "",
        f"IST: {eur(f.miete.R)} · SOLL laut Angabe: {eur(f.miete.soll_gesamt)} (nicht gesichert). "
        "Erhöhungen nur im Rahmen von § 558 BGB (Vergleichsmiete, Kappungsgrenze 15/20 %, Fristen) bzw. Staffel/Index-Vertrag.",
        "",
    ]

    L += [
        "## 9. Zielpreise und Break-even",
        "",
        _row("Bruttorendite", "Zielpreis", "Abschlag", "CF vor St."),
        _row("---", "---:", "---:", "---:"),
    ]
    for r in a.preise:
        L.append(
            _row(
                pct(r["bruttorendite"], 0),
                eur(r["zielpreis"], 0),
                f"{eur(r['abschlag_eur'], 0)} ({pct(r['abschlag_pct'], 1)})",
                eur(r["cf_vor"]),
            )
        )
    s = a.strategie
    L += [
        "",
        f"Break-even-Preis (CF vor Steuern = 0): **{eur(s['break_even_preis'], 0) if s['break_even_preis'] else 'kein tragfähiger positiver Preis'}**",
        f"Break-even-Miete: **{eur(f.break_even_miete)}** / Monat",
        "",
    ]

    L += [
        "## 10. Stresstests",
        "",
        "**Zins:**",
        "",
        _row("Sollzins", "CF vor", "CF nach", "DSCR"),
        _row("---", "---:", "---:", "---:"),
    ]
    for r in interest_stress(p, a.ass):
        L.append(_row(pct(r["sollzins"]), eur(r["cf_vor"]), eur(r["cf_nach"]), num(r["dscr_vor"])))
    L += [
        "",
        "**Hausgeld je WE (nicht umlagefähig inkl. Rücklage):**",
        "",
        _row("€/WE", "CF vor", "CF nach"),
        _row("---", "---:", "---:"),
    ]
    for r in hausgeld_stress(p, a.ass):
        L.append(_row(num(r["hausgeld_je_we"], 0), eur(r["cf_vor"]), eur(r["cf_nach"])))
    L += [
        "",
        "**Leerstand einzelner Einheiten:**",
        "",
        _row("Szenario", "CF vor", "CF nach", "Hinweis"),
        _row("---", "---:", "---:", "---"),
    ]
    for r in vacancy_stress(p, a.ass):
        L.append(_row(r["szenario"], eur(r["cf_vor"]), eur(r["cf_nach"]), r.get("hinweis", "")))
    L += ["", "**Mietänderung:**", "", _row("Änderung", "CF vor", "CF nach"), _row("---", "---:", "---:")]
    for r in rent_change_stress(p, a.ass):
        L.append(_row(pct(r["mietaenderung"], 0), eur(r["cf_vor"]), eur(r["cf_nach"])))
    L.append("")

    L += ["## 11. Vergleich mit anderen Angeboten (gleiche Modellbasis)", ""]
    if vergleich:
        L += [
            _row("Objekt", "KP", "IST-Miete", "Brutto", "CF vor", "Status Miete"),
            _row("---", "---:", "---:", "---:", "---:", "---"),
        ]
        for vg in vergleich:
            L.append(
                _row(
                    vg["name"],
                    eur(vg["kaufpreis"], 0),
                    eur(vg["ist_kaltmiete"]),
                    pct(vg["bruttorendite"]),
                    eur(vg["cf_vor_monat"]),
                    vg["miete_status"],
                )
            )
        L += ["", "*Nur IST-Mieten verglichen; Szenariomieten werden nicht als IST gewertet.*", ""]
    else:
        L += ["Keine Vergleichsobjekte gespeichert.", ""]

    L += [
        "## 12. Gesamtbewertung, Angebotsstrategie und offene Punkte",
        "",
        _row("Kriterium", "Punkte (1–5)", "Begründung"),
        _row("---", "---:", "---"),
    ]
    for kk, vv in a.bewertung.kriterien.items():
        L.append(_row(kk, str(vv) if vv is not None else "–", a.bewertung.begruendung.get(kk, "")))
    L += [
        "",
        f"Durchschnitt: **{num(a.bewertung.durchschnitt, 1)}** (qualitativ, gleich gewichtet, keine validierte Prognose)",
        "",
        f"- Strategisches Erstangebot: **{eur(s['erstangebot'], 0)}**",
        f"- Zielpreis: **{eur(s['ziel'], 0)}**",
        f"- Abbruchgrenze: **{eur(s['obergrenze'], 0)}**",
        f"- {s['hinweis']}",
        "",
    ]
    if a.verhandlung and a.verhandlung.argumente:
        L += ["**Belegte Verhandlungsargumente:**", ""]
        L += [f"- {x.text} *(Beleg: {x.beleg})*" for x in a.verhandlung.argumente] + [""]
    if a.marktwert and a.marktwert.band_mitte is not None:
        mw = a.marktwert
        L += [
            f"Marktwertband (Modell, kein Gutachten): {eur(mw.band_unten, 0)} – {eur(mw.band_oben, 0)}, "
            f"Mitte {eur(mw.band_mitte, 0)}; Kaufpreis {mw.position}.",
            "",
        ]
    L += massnahmen_abschnitt(a)
    L += swot_abschnitt(a, risiko_punkte)
    L += szenarien_abschnitt(a, szenario_specs)
    L += kennzahlen_abschnitt(a)
    warns = sorted(set(f.warnungen + t.warnungen + a.projection.get("warnungen", [])))
    if warns:
        L += ["**Annahmen, Warnungen und fehlende Informationen:**", ""] + [f"- {w}" for w in warns] + [""]
    return "\n".join(L)


def massnahmen_abschnitt(a: FullAnalysis) -> list[str]:
    """Maßnahmenplan: je Maßnahme Kosten, Jahr, Ertrag – dieselbe Rechnung wie in der App (leer ohne Plan)."""
    from . import massnahmen

    if not a.prop.massnahmen:
        return []
    o, pr = a.ass.operating, a.ass.projection
    L = [
        "### Maßnahmenplan",
        "",
        f"Kosten inkl. {pct(o.massnahmen_puffer_quote, 0)} Puffer, im Maßnahmenjahr mit "
        f"{pct(pr.kostensteigerung_pa, 1)} "
        "Kostensteigerung p. a.; bezahlt aus Eigenmitteln, Mehrmiete und Einsparung ab dem Folgejahr "
        "(in Prognose, Cashflow und IRR enthalten). Schätzungen – Angebote einholen.",
        "",
        _row("Prio", "Jahr", "Maßnahme", "Steuerlich", "Kosten inkl. Puffer", "im Maßnahmenjahr", "Ertrag/Jahr"),
        _row("---", "---:", "---", "---", "---:", "---:", "---:"),
    ]
    for z in massnahmen.uebersicht(a.prop.massnahmen, o.massnahmen_puffer_quote, pr.kostensteigerung_pa):
        L.append(
            _row(
                z.prioritaet,
                str(z.jahr),
                z.name,
                z.steuer,
                eur(z.kosten_mit_puffer, 0) if z.kosten_mit_puffer is not None else "fehlt",
                eur(z.kosten_im_jahr, 0) if z.kosten_im_jahr is not None else "fehlt",
                eur(z.ertrag_jahr, 0),
            )
        )
    return L + [""]


JA_NEIN_TEXT = {True: "ja", False: "nein", None: "unbekannt"}


def swot_abschnitt(a: FullAnalysis, punkte: list | None = None) -> list[str]:
    """SWOT wie im Reiter *Stärken & Risiken*; ohne übergebene Punkte nur aus Objektdaten und Rechnung."""
    from . import risiken, swot

    hinweis = []
    if punkte is None:
        punkte = risiken.bewerten(a.prop, a.fin, a.tax)
        hinweis = ["*Ohne Live-Abgleich, Dokumente und Besichtigung berechnet.*", ""]
    s = swot.erstellen(punkte, a.prop, a.fin, a.ass, a.projection.get("kennzahlen"), a.marktwert)
    L = ["### SWOT", ""] + hinweis
    for titel, eintraege in (
        ("Stärken", s.staerken),
        ("Schwächen", s.schwaechen),
        ("Chancen", s.chancen),
        ("Risiken", s.risiken),
    ):
        L += [f"**{titel}:**", ""] + ([f"- {e}" for e in eintraege] or ["- keine"]) + [""]
    if s.offen:
        L += [f"{len(s.offen)} Punkte offen – fehlende Angaben zählen weder als Schwäche noch als Risiko.", ""]
    return L + ["*Zusammenfassung ohne Gewichtung – keine Kaufempfehlung.*", ""]


def szenarien_abschnitt(a: FullAnalysis, specs: dict[str, dict] | None = None) -> list[str]:
    """Szenarien: erstes Jahr und Stand nach dem Kennzahlen-Horizont – dieselbe Rechnung wie im Investmentrechner."""
    from . import cockpit, kennzahlen, langfrist

    specs = specs if specs is not None else cockpit.szenario_specs()
    erg = cockpit.szenarien(a.prop, a.ass, specs)
    lang = {s.name: s for s in langfrist.vergleichen(a.prop, a.ass, specs)}
    h = int(kennzahlen.cfg().get("horizont_jahre", 10))
    L = [
        "### Szenarien",
        "",
        _row(
            "Szenario",
            "CF vor St./M",
            "CF nach St./M",
            "CF nach Zinsbindung/M",
            f"Equity {h} J.",
            f"DSCR {h} J.",
            f"IRR {h} J.",
        ),
        _row("---", "---:", "---:", "---:", "---:", "---:", "---:"),
    ]
    for x in erg:
        m = next((m for m in lang[x.name].meilensteine if m.jahr == h), None) if x.name in lang else None
        L.append(
            _row(
                x.name,
                eur(x.cf_monat, 0),
                eur(x.cf_nach_steuern_monat, 0),
                eur(x.cf_nach_zinsbindung_monat, 0),
                eur(m.equity, 0) if m else "–",
                kennzahlen.dscr_text(m) if m else "–",
                pct(m.irr) if m and m.irr is not None else "–",
            )
        )
    L += ["", "Mietentwicklung: " + "; ".join(f"{x.name} {x.mietpfad}" for x in erg) + "."]
    return L + ["", "*Modellrechnung mit Annahmen (Investmentrechner → Szenarien) – keine Renditezusage.*", ""]


def kennzahlen_abschnitt(a: FullAnalysis) -> list[str]:
    """Abschnitt 13: alle Kennzahlen mit Formel und die Meilensteine – dieselbe Rechnung wie in der App."""
    from . import kennzahlen, verkauf

    rows = a.projection.get("zeilen", [])
    ex = verkauf.berechnen(a.prop, a.ass, a.fin, zeilen=rows) if rows else None
    L = ["## 13. Alle Kennzahlen und Meilensteine", "", _row("Kennzahl", "Wert", "Formel"), _row("---", "---:", "---")]
    for k in kennzahlen.uebersicht(a, rows, ex):
        L.append(_row(k.name, kennzahlen.anzeige(k), k.formel + (f" – {k.hinweis}" if k.hinweis else "")))
    ms = kennzahlen.meilensteine(rows, ex)
    if ms:
        L += [
            "",
            _row(
                "Jahre",
                "Kum. CF n. St.",
                "Nettoerlös",
                "Gesamtergebnis",
                "Wert (geschätzt)",
                "Restschuld",
                "Equity",
                "DSCR",
            ),
            _row("---:", "---:", "---:", "---:", "---:", "---:", "---:", "---:"),
        ]
        for m in ms:
            L.append(
                _row(
                    str(m.jahr),
                    eur(m.kum_cf_nach_steuern, 0),
                    eur(m.nettoerloes, 0),
                    eur(m.gesamtergebnis, 0),
                    eur(m.wert, 0),
                    eur(m.restschuld, 0),
                    eur(m.equity, 0),
                    kennzahlen.dscr_text(m),
                )
            )
        L += [
            "",
            "*Realisiert: Cashflows, Nettoerlös, Gesamtergebnis. Nicht realisiert: Wert und Equity ohne Verkauf.*",
        ]
    return L + [""]


def json_export(a: FullAnalysis) -> str:
    return json.dumps(
        {
            "app_version": __version__,
            "model_version": model_version(),
            "exportiert": date.today().isoformat(),
            "objekt": json.loads(a.prop.model_dump_json()),
            "annahmen": json.loads(a.ass.model_dump_json()),
            "ergebnisse": a.to_dict(),
            "prognose": a.projection.get("zeilen", []),
        },
        ensure_ascii=False,
        indent=2,
        default=str,
    )


def csv_projection(a: FullAnalysis) -> str:
    rows = a.projection.get("zeilen", [])
    if not rows:
        return ""
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()), delimiter=";")
    w.writeheader()
    for r in rows:
        w.writerow({k: (f"{v:.2f}".replace(".", ",") if isinstance(v, float) else v) for k, v in r.items()})
    return buf.getvalue()


def bank_summary(
    a: FullAnalysis, haushalt: dict | None = None, vermoegen: dict | None = None, stichtag: date | None = None
) -> str:
    """Einseitige Investitionsübersicht für das Bankgespräch (Markdown, druckbar)."""
    p, f = a.prop, a.fin
    k = f.kosten
    L = [
        f"# Investitionsübersicht – {p.name}",
        "",
        f"{p.adresse or p.ort or ''} · Stand {date.today():%d.%m.%Y}",
        "",
        "| Investition | | Finanzierung | | Rentabilität | |",
        "|---|---:|---|---:|---|---:|",
        f"| Kaufpreis | {eur(k.kaufpreis, 0)} | Darlehen | {eur(f.darlehen, 0)} | IST-Kaltmiete p.a. | {eur((f.miete.R or 0) * 12, 0)} |",
        f"| Nebenkosten | {eur(k.nebenkosten, 0)} | Sollzins | {pct(a.ass.financing.sollzins)} | Bruttorendite | {pct(f.bruttorendite)} |",
        f"| Renovierung | {eur(f.renovierung, 0)} | Anf. Tilgung | {pct(a.ass.financing.anfangstilgung)} | Faktor | {num(f.kaufpreisfaktor, 1)} |",
        f"| **Gesamt** | **{eur((k.gesamt or 0) + f.renovierung, 0)}** | Rate/Monat | {eur(f.rate)} | DSCR | {num(f.dscr_vor)} |",
        f"| Wohnfläche | {qm(p.wohnflaeche)} | Eigenkapital | {eur(f.eigenkapital, 0)} | CF vor St./Monat | {eur(f.cf_vor_steuern_monat)} |",
        f"| Einheiten | {f.miete.anzahl_wohnungen} WE | Restschuld n. ZB | {eur(f.restschuld_zinsbindung, 0)} | Vermietung | {pct(f.miete.vermietungsquote, 0)} |",
        "",
    ]
    if haushalt and haushalt.get("ueberschuss_monat") is not None:
        L += [f"**Haushaltsüberschuss:** {eur(haushalt.get('ueberschuss_monat'))} / Monat"]
    if vermoegen and vermoegen.get("nettovermoegen") is not None:
        zeile = f"**Nettovermögen:** {eur(vermoegen.get('nettovermoegen'), 0)}"
        if vermoegen.get("aktiva_verpfaendet"):
            zeile += f" · davon frei (nicht verpfändet): {eur(vermoegen.get('aktiva_frei'), 0)}"
        L += [zeile]
    if stichtag and any(x and any(v is not None for v in x.values()) for x in (haushalt, vermoegen)):
        L += [f"*Haushalt und Vermögen: Stichtag {stichtag:%d.%m.%Y}*"]
    L += ["", "*Alle Zahlen aus der Modellrechnung; Mieten laut Mietverträgen (Status: " + f.miete.status + ").*"]
    return "\n".join(L)
