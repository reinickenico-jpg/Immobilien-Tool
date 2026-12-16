"""Prüft, dass HILFE.md zu den Regeln im Code passt (CLAUDE.md: Doku darf nicht unbemerkt veralten)."""

from pathlib import Path

from realestate.config import default_assumptions, grest_table, load_defaults, ziele
from realestate.finance import FINANZIERUNGSMODI, TILGUNGSMODI
from realestate.formatting import eur

ROOT = Path(__file__).resolve().parents[1]
HILFE = (ROOT / "HILFE.md").read_text(encoding="utf-8")


def _pct(x: float) -> str:
    """Prozent wie in der Hilfe geschrieben: 0.055 -> "5,5 %", 0.05 -> "5 %", 0.0575 -> "5,75 %"."""
    zahl = f"{x * 100:.2f}".rstrip("0").rstrip(".")
    return zahl.replace(".", ",") + " %"


def test_grunderwerbsteuer_in_hilfe():
    for land, satz in grest_table().items():
        assert f"| {land} | {_pct(satz)} |" in HILFE, f"{land} {_pct(satz)} fehlt/abweichend in HILFE.md"


def test_standardannahmen_in_hilfe():
    a = default_assumptions()
    erwartet = [
        f"| Sollzins | {_pct(a.financing.sollzins)} |",
        f"| Finanzierungsmodus | {FINANZIERUNGSMODI[a.financing.finanzierungsmodus]} |",
        f"| Anfangstilgung | {_pct(a.financing.anfangstilgung)} |",
        f"| Zinsbindung | {a.financing.zinsbindung_jahre} Jahre |",
        f"| Anschlusszins (Stress) | {_pct(a.financing.anschlusszins)} |",
        f"| Mietausfallreserve | {_pct(a.operating.mietausfall_quote)} der IST-Kaltmiete |",
        f"| Private Instandhaltungsrücklage | {_pct(a.operating.private_ruecklage_quote)} des Kaufpreises pro Jahr |",
        f"| Mietverwaltung | {a.operating.verwaltung_je_we:.0f} € je Wohnung und Monat |",
        f"{a.operating.hausgeld_default_je_we:.0f} € je Wohnung und Monat (inkl. WEG-Rücklage)",
        f"| Notar und Grundbuch | {_pct(a.operating.notar_grundbuch_quote)} des Kaufpreises",
        f"| Gebäudeanteil für AfA | {_pct(a.tax.gebaeudeanteil)} |",
        f"| Grenzsteuersatz (vereinfacht) | {_pct(a.tax.grenzsteuersatz_vereinfacht)} |",
        f"| Jahresbrutto im Steuerprofil | {eur(a.tax.jahresbrutto, 0)} (Einstellungen) |",
        f"mindestens {_pct(ziele()['bruttorendite_min'])}, bevorzugt {_pct(ziele()['bruttorendite_bevorzugt'])}",
        f"| DSCR | mindestens {ziele()['dscr_min']:.2f}".replace(".", ","),
    ]
    for e in erwartet:
        assert e in HILFE, f"HILFE.md passt nicht zum Code: {e}"


def test_fristen_und_tilgungsmodi_in_hilfe():
    d = load_defaults()
    assert f"nach {d['marktdaten']['max_alter_tage']} Tagen automatisch" in HILFE
    assert f"älter als {d['parameter_max_alter_tage']} Tage" in HILFE
    for text in TILGUNGSMODI.values():
        assert text in HILFE


def test_alle_seiten_in_hilfe():
    from realestate import design

    for s in design.seiten():
        zeile = f"| {design.bereich(s.titel)} | {s.titel} |"
        assert zeile in HILFE, f"Seite {s.titel} fehlt in HILFE.md (erwartet: {zeile})"


def test_marktwert_faustwerte_in_hilfe():
    m = load_defaults()["marktwert"]
    assert f"bekommen {_pct(m['angebot_abschlag'])} Abschlag" in HILFE
    assert f"Liegenschaftszins (Standard {_pct(m['liegenschaftszins'])})" in HILFE
    assert f"(1 − {_pct(m['bewirtschaftungskosten_quote'])} Bewirtschaftungskosten)" in HILFE
    assert f"= {m['gesamtnutzungsdauer']} Jahre − Alter, mindestens {m['restnutzungsdauer_min']} Jahre" in HILFE
    assert f"nächsten {m['dcf_jahre']} Jahre" in HILFE and f"abgezinst mit {_pct(m['diskontzins'])}" in HILFE


def test_verhandlung_regeln_in_hilfe():
    v = load_defaults()["verhandlung"]
    aufschlag = f"{v['erstangebot_rendite_aufschlag'] * 100:.0f} Prozentpunkt"
    assert f"bevorzugter Rendite + {aufschlag} und Zielpreis, auf volle {v['erstangebot_rundung']} €" in HILFE


def test_ausschlusskriterien_in_hilfe():
    e = load_defaults()["entscheidung"]
    assert ("| Erbbaurecht | ausgeschlossen |" in HILFE) == bool(e["erbbaurecht_ausschliessen"])
    assert f"| Energieklasse | {', '.join(e['energieklassen_ausschliessen'])} ausgeschlossen |" in HILFE
    assert f"| Ungedeckte Sonderumlagen (WEG) | mehr als {_pct(e['sonderumlage_max_anteil_kaufpreis'])}" in HILFE
    assert f"| Kaufpreis über oberem Marktwert | mehr als {_pct(e['kaufpreis_max_ueber_marktwert_oben'])} |" in HILFE
    assert e["dscr_min_hart"] is None and e["bruttorendite_min_hart"] is None  # Hilfe: "optional einschalten"


def test_sanierung_faustwerte_in_hilfe():
    for name, b in load_defaults()["sanierung"]["bauteile"].items():
        von, bis = b["kosten_qm"]
        assert f"| {name} | {von}–{bis} € |" in HILFE, f"Kostenband {name} fehlt/abweichend in HILFE.md"
    assert f"über {load_defaults()['sanierung']['horizont_jahre']} Jahre" in HILFE


def test_montecarlo_streuungen_in_hilfe():
    mc = load_defaults()["montecarlo"]
    namen = {
        "mietausfall": "Mietausfall",
        "mietsteigerung": "Mietsteigerung",
        "kostensteigerung": "Kostensteigerung",
        "wertsteigerung": "Wertsteigerung",
        "anschlusszins": "Anschlusszins",
    }
    for g, n in namen.items():
        assert f"| {n} | deine Annahme | {_pct(mc['verteilungen'][g]['sd'])} |" in HILFE, f"Streuung {n} in HILFE.md"
    su = mc["verteilungen"]["sonderumlage"]
    assert f"{_pct(su['wahrscheinlichkeit_pa'])} Wahrscheinlichkeit, {su['qm_von']}–{su['qm_bis']} € je m²" in HILFE


def test_sensitivitaet_in_hilfe():
    c = load_defaults()["sensitivitaet"]

    def pp(x: float) -> str:
        return _pct(x).removesuffix(" %")

    zeilen = {
        "Sollzins": f"± {pp(c['sollzins_prozentpunkte'])} Prozentpunkt",
        "Miete": f"± {_pct(c['miete_anteil'])}",
        "Mietausfall": f"± {pp(c['mietausfall_prozentpunkte'])} Prozentpunkte",
        "Hausgeld": f"± {_pct(c['hausgeld_anteil'])}",
        "Kaufpreis": f"± {_pct(c['kaufpreis_anteil'])}",
    }
    for name, wert in zeilen.items():
        assert f"| {name} | {wert}" in HILFE, f"Sensitivität {name} in HILFE.md"


def test_bodenrichtwerte_in_hilfe():
    c = load_defaults()["bodenrichtwerte"]
    for land in c["dienste"]:
        assert f"**{land}**" in HILFE, f"angebundenes Land {land} in HILFE.md"
    assert f"bis zu {c['jahre_zurueck']} Jahre zurück" in HILFE
    for laender, grund in c["nicht_angebunden"].items():
        assert f"| {laender} | {grund} |" in HILFE, laender


def test_standort_gewichte_in_hilfe():
    from realestate.standort import NAMEN

    c = load_defaults()["standort"]
    for bereich, gewichte in c["gewichte"].items():
        for key, g in gewichte.items():
            assert f"{NAMEN[key]} ({g})" in HILFE, f"Gewicht {key} ({bereich}) fehlt/abweichend in HILFE.md"
    gg = c["gesamt_gewichte"]
    assert (
        f"{gg['makro']:.0%} Makro + {gg['mikro']:.0%} Mikro + {gg['zukunft']:.0%} Zukunft".replace("%", " %") in HILFE
    )
    assert f"mindestens {c['mindest_abdeckung']:.0%}".replace("%", " %") in HILFE


def test_exit_parameter_in_hilfe():
    c = load_defaults()["exit"]
    assert f"{_pct(c['verkaufskosten_quote'])} des Preises" in HILFE
    assert f"{_pct(c['wiederanlagezins'])} Wiederanlagezins" in HILFE
    assert f"vor {c['kuendigungsrecht_nach_jahren']} Jahren" in HILFE
    assert f"innerhalb von {c['spekulationsfrist_jahre']} Jahren" in HILFE
    assert f"abgezinst mit {_pct(c['diskontsatz'])} p. a." in HILFE
    assert f"{_pct(c['inflation'])} Inflation" in HILFE
    e = c["etf"]
    assert f"ETF ({_pct(e['rendite_pa'])} p. a., Kosten {_pct(e['ter'])} p. a.)" in HILFE
    abg = f"{e['abgeltungsteuer'] * 100:.3f}".rstrip("0").rstrip(".").replace(".", ",") + " %"
    assert f"({abg}, davon {_pct(e['teilfreistellung'])} Teilfreistellung)" in HILFE


def _eur(x: float) -> str:
    return f"{x:,.0f}".replace(",", ".") + " €"


def test_steueroptimierung_parameter_in_hilfe():
    c = load_defaults()["steueroptimierung"]
    assert f"Gutachten ca. {_eur(c['rnd_gutachten_kosten'])}" in HILFE
    d = c["degressiv"]
    von, bis = d["baubeginn_von"], d["baubeginn_bis"]
    assert f"Degressiv {_pct(d['satz'])}" in HILFE
    assert f"Baubeginn {von[5:7]}/{von[:4]} bis {bis[5:7]}/{bis[:4]}" in HILFE
    k = c["denkmal"]
    assert f"{_pct(k['satz_1'])} × {k['jahre_1']} Jahre und {_pct(k['satz_2'])} × {k['jahre_2']} Jahre" in HILFE
    assert f"{_pct(c['anschaffungsnah_quote'])} der Gebäude-Anschaffungskosten" in HILFE
    assert f"mal {1 + c['umsatzsteuer']:.2f} brutto".replace(".", ",") in HILFE
    v = c["verlustvortrag"]
    assert f"bis {_eur(v['sockel'])} voll, darüber zu {_pct(v['quote_bis_2027'])} (bis 2027)" in HILFE
    assert f"{_pct(v['quote_ab_2028'])} (ab 2028)" in HILFE
    g = c["gmbh"]
    pct3 = lambda x: f"{x * 100:.3f}".rstrip("0").rstrip(".").replace(".", ",") + " %"  # noqa: E731
    assert f"GmbH mit {pct3(g['koerperschaftsteuer_soli'])}" in HILFE
    assert f"{_eur(g['kosten_jahr'])} Kosten pro Jahr und {_eur(g['gruendung'])} Gründung" in HILFE
    assert f"{pct3(g['ausschuettung_abgeltung'])} Abgeltungsteuer" in HILFE
    assert f"über {c['vergleich_jahre']} Jahre" in HILFE


def test_portfolio_parameter_in_hilfe():
    c = load_defaults()["portfolio"]
    assert f"Ab mehr als {_pct(c['klumpen_schwelle'])} in einer Gruppe" in HILFE
    assert f"die nächsten {c['fristen_monate']} Monate" in HILFE
    assert f"mindestens {c['reserve_monate_min']} Monatsraten" in HILFE


def test_datensicherung_parameter_in_hilfe():
    c = load_defaults()["datensicherung"]
    assert f"älter als {c['auto_sicherung_tage']} Tage" in HILFE
    assert f"Die letzten\n  {c['sicherungen_behalten']} Sicherungen" in HILFE
    assert f"größer als {c['max_dokument_mb']} MB" in HILFE
    assert f"höchstens {c['max_seite_mb']} MB" in HILFE


def test_preisueberwachung_parameter_in_hilfe():
    tol = load_defaults()["preisueberwachung"]["flaeche_toleranz_qm"]
    assert f"Fläche ±{tol:g} m²" in HILFE


def test_workspace_bereiche_in_hilfe():
    from realestate import design

    for bereich, reiter in design.WORKSPACE.items():
        zeilen = [z for z in HILFE.splitlines() if z.startswith(f"| {bereich} |")]
        # Zeile der Workspace-Tabelle: Bereich und alle seine Reiter (Übersicht steht auch in der Seitentabelle)
        assert any(all(r in z.split("|", 2)[2] for r in reiter) for z in zeilen), f"Bereich {bereich} unvollständig"


def test_ampel_kopplung_in_hilfe():
    from realestate.config import ZIEL_AUS_AMPEL

    # Kopplung Ampel → Zielkriterien ist in der Hilfe beschrieben
    assert {k for k, _ in ZIEL_AUS_AMPEL.values()} == {"bruttorendite", "dscr_vor"}
    assert "| Bruttorendite | bevorzugte Rendite | Mindestrendite | untere Prüfgrenze |" in HILFE


def test_vermoegen_stichtag_in_hilfe():
    tage = load_defaults()["bank"]["vermoegen_max_alter_tage"]
    assert f"älter als {tage} Tage ist" in HILFE


def test_kreisprognose_schwellen_in_hilfe():
    stufen = load_defaults()["standort"]["schwellen"]["bevoelkerungsprognose_2045"]
    punkte = [f"{p * 100:.0f} %" if p < 1 else "voll" for _, p in stufen]
    grenzen = [_pct(g).replace("-", "−") for g, _ in stufen[:3]]
    assert f"| über +{grenzen[0]} | A (wächst deutlich) | {punkte[0]} |" in HILFE
    assert f"| 0 bis +{grenzen[0]} | B (wächst) | {punkte[1]} |" in HILFE
    assert f"| 0 bis {grenzen[2]} | C (schrumpft leicht) | {punkte[2]} |" in HILFE
    assert f"| unter {grenzen[2]} | D (schrumpft deutlich) | {punkte[3]} |" in HILFE


def test_ruecklage_empfehlung_in_hilfe():
    r = load_defaults()["ruecklage"]
    faktor = f"{r['peters_faktor']:g}".replace(".", ",")
    assert f"× {faktor} ÷ {r['peters_jahre']} pro Jahr" in HILFE


def test_marktwert_belege_in_hilfe():
    b = load_defaults()["marktwert"]["belege"]
    assert f"Bericht älter als {b['grundstuecksmarktbericht_max_alter_jahre']} Jahre ist" in HILFE
    assert f"Ist der Mietspiegel älter als {b['mietspiegel_max_alter_jahre']} Jahre" in HILFE


def test_mietenstufen_in_hilfe():
    """Jede Stufe steht mit dem Text aus config/defaults.json in der Hilfe."""
    for stufe, text in load_defaults()["mietenstufen"]["niveau"].items():
        assert f"| {stufe} | {text} |" in HILFE, stufe


def test_hochwasser_in_hilfe():
    h = load_defaults()["hochwasser"]
    for stufe in ("hoch", "mittel", "unauffällig"):
        assert h["einstufung"][stufe] in " ".join(HILFE.split()), stufe
    for art, spec in h["arten"].items():
        if art != "kueste_haeufig":  # steht zusammen mit „Küste, mittel“ in einer Zeile
            assert f"| {spec['stufe']} | {spec['text']} |" in HILFE, art
    for land in h["dienste"]:
        assert f"**{land}**" in HILFE
    assert f"bis zu\n    {h['wiederholungen']} weitere Male" in HILFE


def test_bauzinsen_in_hilfe():
    b = load_defaults()["bauzinsen"]
    g = f"{b['abweichung_hinweis'] * 100:.1f}".replace(".", ",")
    assert f"mehr als **{g} Prozentpunkte** darüber" in HILFE
    assert f"nach {b['cache_tage']} Tagen erneuert" in HILFE
    for r in b["reihen"]:
        if r["code"] != b["gesamt_code"]:
            assert f"| {r['bezeichnung']} |" in HILFE, r["bezeichnung"]


def test_hochwasser_ausschluss_in_hilfe():
    an = load_defaults()["entscheidung"]["ueberschwemmungsgebiet_festgesetzt_ausschliessen"]
    assert "`ueberschwemmungsgebiet_festgesetzt_ausschliessen`" in HILFE
    assert ("| Überschwemmungsgebiet (festgesetzt oder HQ100) | aus (nur Risikohinweis) |" in HILFE) is (not an)


def test_kennzahlen_uebersicht_in_hilfe():
    c = load_defaults()["kennzahlen"]
    jahre = ", ".join(str(j) for j in c["meilensteine_jahre"][:-1]) + f" und {c['meilensteine_jahre'][-1]} Jahren"
    assert f"**{jahre}**" in HILFE
    assert f"nach **{c['horizont_jahre']} Jahren**" in HILFE
    for name in (
        "Bruttomietrendite", "Nettomietrendite", "Kapitalisierungsrate (Cap Rate)", "Gesamtkapitalrendite",
        "Eigenkapitalrendite (Jahr 1)", "Cash-on-Cash-Return", "Interner Zinsfuß (IRR)", "Kapitalwert (NPV)",
        "Eigenkapitalmultiplikator", "Cashflow vor Finanzierung", "Cashflow nach Steuern",
        "Operatives Nettoergebnis (NOI)", "Schuldendienstdeckungsgrad (DSCR)", "Break-even-Miete",
        "Break-even-Kaufpreis", "Kaufpreisfaktor", "Eigenkapitalquote", "Amortisationsdauer",
    ):  # fmt: skip
        assert f"| {name} |" in HILFE, name


def test_finanzierungskosten_in_hilfe():
    d = load_defaults()
    f, e = d["finanzierung"], d["erwerb"]
    assert f"Standard {f['bereitstellungsfreie_monate']})" in HILFE
    assert f"(Standard {f['bereitstellungszins_monat'] * 100:.2f} %)".replace(".", ",") in HILFE
    notar = e["notar_grundbuch_quote"] * e["notar_anteil"] * 100
    grundbuch = e["notar_grundbuch_quote"] * (1 - e["notar_anteil"]) * 100
    n, g = f"{notar:.1f}".replace(".", ","), f"{grundbuch:.1f}".replace(".", ",")
    assert f"Notar inkl. Grundschuld {n} %, Grundbuchamt {g} %" in HILFE
    assert f"({e['notar_anteil']:.0%} Notar".replace("%", " %") in HILFE


def test_massnahmenplan_in_hilfe():
    c = load_defaults()["massnahmen"]
    assert "## Maßnahmenplan" in HILFE
    assert f"{c['kostenpuffer_quote']:.0%}".replace("%", " %") in HILFE
    assert f"{c['modernisierungsumlage_quote']:.0%}".replace("%", " %") in HILFE
    assert f"ersten {c['anschaffungsnah_jahre']} Jahre" in HILFE


def test_finanzierungsmodi_in_hilfe():
    for text in FINANZIERUNGSMODI.values():
        assert text in HILFE


def test_verlauf_zeitraeume_in_hilfe():
    """Zeiträume der Szenario-Entwicklung kommen aus config/defaults.json → verlauf.horizonte."""
    h = load_defaults()["verlauf"]["horizonte"]
    text = ", ".join(str(x) for x in h[:-1]) + f" oder {h[-1]} Jahre"
    assert text in HILFE, f"HILFE.md nennt die Zeiträume nicht: {text}"
