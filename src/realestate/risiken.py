"""Stärken & Risiken: verständliche Gut/Schlecht-Übersicht je Objekt.

Bündelt Objektdaten, Rechenergebnisse, Live-Abgleich, Dokumentfunde und Besichtigung in Kategorien.
Schwellen (Rücklage, Hausgeld, Komponenten-Lebensdauer, Einwohnertrend) stehen in
``config/defaults.json → risiko`` und sind Faustwerte aus der Praxis, keine Norm.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from . import design, grundbuch, wegunterlagen
from . import regionalstatistik as rs
from .config import load_defaults, ziele
from .finance import FinanceResult
from .models import Property, RentType
from .tax import TaxResult
from .validation import energieklasse
from .weg import WegAuswertung

# Städtebaurecht (BauGB): beschränkt Modernisierung, Umwandlung und Verkauf – keine Formel, nur Prüfhinweise
HINWEIS_ERHALTUNG = (
    "Erhaltungs-/Milieuschutzsatzung (§ 172 BauGB): Rückbau, Änderung, Nutzungsänderung und Umwandlung in "
    "Eigentumswohnungen genehmigungspflichtig; aufwendige Modernisierung (z. B. Grundrissänderung, zweites Bad) "
    "kann versagt werden – Mieterhöhung nach Modernisierung nicht fest einplanen."
)
HINWEIS_SANIERUNGSGEBIET = (
    "Sanierungsgebiet (§ 142 BauGB): Kaufvertrag, Belastung und Bauvorhaben genehmigungspflichtig (§ 144); "
    "nach Abschluss kann ein Ausgleichsbetrag fällig werden (§ 154) – im Kaufvertrag regeln. Erhöhte "
    "Abschreibung (§ 7h EStG) nur für begünstigte Maßnahmen mit Bescheinigung der Gemeinde."
)

GUT, NEUTRAL, SCHLECHT, UNBEKANNT = "gut", "neutral", "schlecht", "unbekannt"
ANZEIGE = {GUT: design.OK, NEUTRAL: design.NEUTRAL, SCHLECHT: design.WARNUNG, UNBEKANNT: design.OFFEN}
KATEGORIEN = [
    "Objekt & Zustand",
    "Energie & Heizung",
    "Rücklagen & WEG",
    "Hausgeld",
    "Mieten & Vermietung",
    "Ort & Lage",
    "Rendite & Finanzierung",
    "Recht & Lasten",
    "Dokumente",
]


@dataclass
class Punkt:
    kategorie: str
    bewertung: str
    text: str
    quelle: str = "Berechnung"
    chance: bool = False  # Potenzial statt gesicherter Stärke (z. B. SOLL-Miete) – SWOT ordnet es unter Chancen


def _cfg() -> dict:
    return load_defaults().get("risiko", {})


def komponenten_check(baujahr: int | None, sanierung: str | None, heute: date | None = None) -> list[Punkt]:
    """Bauteile, die nach typischer Lebensdauer fällig sein könnten – sofern keine Sanierung erwähnt ist."""
    out: list[Punkt] = []
    if not baujahr:
        return [Punkt("Objekt & Zustand", UNBEKANNT, "Baujahr unbekannt – Zustand der Bauteile nicht abschätzbar.")]
    alter = (heute or date.today()).year - baujahr
    san = (sanierung or "").lower()
    zyklen = _cfg().get("komponenten_zyklus_jahre", {})
    worte = _cfg().get("komponenten_stichworte", {})
    for teil, (von, bis) in zyklen.items():
        erwaehnt = any(w in san for w in worte.get(teil, []))
        if erwaehnt:
            out.append(
                Punkt(
                    "Objekt & Zustand",
                    GUT,
                    f"{teil}: Sanierung/Erneuerung erwähnt („{sanierung}“) – Jahr und Umfang belegen lassen.",
                    "Objektangaben",
                )
            )
        elif alter >= bis:
            out.append(
                Punkt(
                    "Objekt & Zustand",
                    SCHLECHT,
                    f"{teil}: Gebäude {alter} Jahre alt, typische Lebensdauer {von}–{bis} Jahre, "
                    "keine Erneuerung bekannt – wahrscheinlich fällig oder schon erneuert (nachfragen).",
                )
            )
        elif alter >= von:
            out.append(
                Punkt(
                    "Objekt & Zustand",
                    NEUTRAL,
                    f"{teil}: im typischen Erneuerungsfenster ({von}–{bis} J.) – Zustand prüfen.",
                )
            )
    return out


QUELLE_UNTERLAGEN = "WEG-Unterlagen"


def _eur0(x: float) -> str:
    return f"{x:,.0f} €".replace(",", ".")


def _ruecklage_aus_unterlagen(p: list[Punkt], prop: Property, kz: dict, c: dict) -> bool:
    """Rücklagenstand der ganzen WEG aus Protokoll/Wirtschaftsplan, anteilig je m² bewertet. True = Punkt erzeugt."""
    stand = kz.get("weg_ruecklage_stand")
    if not stand:
        return False
    datum = kz.get("weg_ruecklage_datum", "")
    stand_text = f"Erhaltungsrücklage der WEG {_eur0(stand)}" + (f" (Stand {_de_datum(datum)})" if datum else "")
    anteil, wie = wegunterlagen.objektanteil(prop.units, kz)
    if anteil is None or not prop.wohnflaeche:
        p.append(Punkt("Rücklagen & WEG", NEUTRAL, stand_text + " – Anteil des Objekts unbekannt.", QUELLE_UNTERLAGEN))
        return True
    bq = stand * anteil / prop.wohnflaeche
    b = c.get("ruecklage_bestand_qm", {})
    p.append(
        Punkt(
            "Rücklagen & WEG",
            GUT if bq >= b.get("gut", 50) else SCHLECHT if bq < b.get("schwach", 20) else NEUTRAL,
            f"{stand_text}; anteilig ca. {_eur0(stand * anteil)} = {_eur0(bq)}/m²"
            + f" ({wie}; unter {b.get('schwach', 20):.0f} € schwach, ab {b.get('gut', 50):.0f} € gut)",
            QUELLE_UNTERLAGEN,
        )
    )
    return True


def _zufuehrung_aus_unterlagen(p: list[Punkt], prop: Property, kz: dict, c: dict) -> bool:
    jahr = kz.get("weg_zufuehrung_jahr")
    anteil, wie = wegunterlagen.objektanteil(prop.units, kz)
    if not jahr or anteil is None or not prop.wohnflaeche:
        return False
    zq = jahr * anteil / prop.wohnflaeche
    b = c.get("ruecklage_zufuehrung_qm_jahr", {})
    p.append(
        Punkt(
            "Rücklagen & WEG",
            GUT if zq >= b.get("gut", 12) else SCHLECHT if zq < b.get("schwach", 7) else NEUTRAL,
            f"Zuführung zur Rücklage laut Wirtschaftsplan {_eur0(jahr)}/Jahr, anteilig ca. "
            + f"{zq:.2f}".replace(".", ",")
            + " €/m² und Jahr"
            + f" ({wie}; unter {b.get('schwach', 7):.0f} € schwach, ab {b.get('gut', 12):.0f} € gut)",
            QUELLE_UNTERLAGEN,
        )
    )
    return True


def _massnahmen_aus_unterlagen(p: list[Punkt], prop: Property, kz: dict) -> None:
    """Geplante Maßnahmen gegen die Rücklage: Lücke = Risiko für Sonderumlage oder höheres Hausgeld."""
    vol, stand = kz.get("weg_massnahmen_volumen"), kz.get("weg_ruecklage_stand")
    if kz.get("weg_zufuehrung_erhoeht"):
        p.append(
            Punkt(
                "Rücklagen & WEG",
                NEUTRAL,
                "Erhöhung der Zuführung zur Rücklage beschlossen – Hausgeld steigt, die Rücklage wächst schneller.",
                QUELLE_UNTERLAGEN,
            )
        )
    if not vol:
        return
    if not stand:
        p.append(
            Punkt(
                "Rücklagen & WEG",
                UNBEKANNT,
                f"Maßnahmen von bis zu {_eur0(vol)} in den Unterlagen genannt – Rücklagenstand unbekannt.",
                QUELLE_UNTERLAGEN,
            )
        )
        return
    luecke = vol - stand
    if luecke <= 0:
        p.append(
            Punkt(
                "Rücklagen & WEG",
                GUT,
                f"Rücklage ({_eur0(stand)}) deckt die genannten Maßnahmen ({_eur0(vol)}).",
                QUELLE_UNTERLAGEN,
            )
        )
        return
    anteil, wie = wegunterlagen.objektanteil(prop.units, kz)
    je = f" – anteilig ca. {_eur0(luecke * anteil)} ({wie})" if anteil is not None else ""
    p.append(
        Punkt(
            "Rücklagen & WEG",
            SCHLECHT,
            f"Genannte Maßnahmen bis zu {_eur0(vol)}, Rücklage {_eur0(stand)}: Lücke ca. {_eur0(luecke)}{je}. "
            "Sonderumlage oder höheres Hausgeld wahrscheinlich – Finanzierungsbeschluss und Kaufvertrag prüfen.",
            QUELLE_UNTERLAGEN,
        )
    )


def _de_datum(iso: str) -> str:
    j, m, t = iso.split("-")
    return f"{t}.{m}.{j}"


def _hochwasser_punkt(roh: dict | None) -> Punkt | None:
    """Überschwemmungsgebiet aus dem Live-Abgleich; „unauffällig“ bleibt neutral (Starkregen nicht beurteilt)."""
    from . import hochwasser as hw

    stufe = hw.stufe_aus_abgleich(roh)
    if stufe is None or roh is None:
        return None
    lage = hw.Hochwasserlage.from_dict(roh)
    text = str(hw.cfg()["einstufung"][stufe])
    return Punkt("Ort & Lage", SCHLECHT if stufe in hw.RISIKO_STUFEN else NEUTRAL, text, lage.quelle)


def ausstattung_punkte(prop: Property, c: dict) -> list[Punkt]:
    """Aufzug, Etage und Außenflächen. Unbekannte Angaben werden nicht bewertet (fehlt ≠ schlecht)."""
    out: list[Punkt] = []
    ab = int(c.get("etage_ohne_aufzug_ab", 3))
    hoch = [u.bezeichnung for u in prop.wohnungen if u.etage is not None and u.etage >= ab]
    if prop.aufzug is False and hoch:
        out.append(
            Punkt(
                "Objekt & Zustand",
                SCHLECHT,
                f"Kein Aufzug, {', '.join(hoch)} ab dem {ab}. OG – schwerer vermietbar, nicht altersgerecht.",
                "Objektangaben",
            )
        )
    elif prop.aufzug:
        out.append(Punkt("Objekt & Zustand", GUT, "Aufzug vorhanden.", "Objektangaben"))
    mit = [u for u in prop.wohnungen if u.aussenflaeche and u.aussenflaeche != "keine"]
    ohne = [u for u in prop.wohnungen if u.aussenflaeche == "keine"]
    if mit:
        arten = sorted({u.aussenflaeche for u in mit if u.aussenflaeche})
        out.append(
            Punkt(
                "Mieten & Vermietung",
                GUT,
                f"Außenfläche ({', '.join(arten)}) bei {len(mit)} Wohnung(en).",
                "Objektangaben",
            )
        )
    if ohne:
        out.append(
            Punkt(
                "Mieten & Vermietung",
                NEUTRAL,
                f"{len(ohne)} Wohnung(en) ohne Balkon, Terrasse oder Garten.",
                "Objektangaben",
            )
        )
    return out


def bewerten(
    prop: Property,
    fin: FinanceResult,
    tax: TaxResult,
    abgleich: dict | None = None,
    dokument_funde: list[dict] | None = None,
    besichtigung: dict | None = None,
    recherche: dict | None = None,
    weg_auswertung: WegAuswertung | None = None,
    dok_kennzahlen: dict | None = None,
) -> list[Punkt]:
    c = _cfg()
    z = ziele()
    p: list[Punkt] = []

    # --- Objekt & Zustand ----------------------------------------------------
    if prop.baujahr:
        alter = date.today().year - prop.baujahr
        p.append(
            Punkt(
                "Objekt & Zustand",
                NEUTRAL if alter < 50 else SCHLECHT if not prop.sanierung else NEUTRAL,
                f"Baujahr {prop.baujahr} ({alter} Jahre)"
                + (f", Sanierung: {prop.sanierung}" if prop.sanierung else ", keine Sanierungsangaben"),
                "Objektangaben",
            )
        )
    p += komponenten_check(prop.baujahr, prop.sanierung)
    if prop.maengel:
        p.append(Punkt("Objekt & Zustand", SCHLECHT, "Bekannte Mängel: " + "; ".join(prop.maengel), "Objektangaben"))
    p.extend(ausstattung_punkte(prop, c))
    if prop.renovierung_sofort:
        p.append(
            Punkt(
                "Objekt & Zustand",
                SCHLECHT,
                f"Renovierungsbedarf eingeplant: {prop.renovierung_sofort:,.0f} €".replace(",", "."),
                "Eingabe",
            )
        )
    if besichtigung and besichtigung.get("bewertet"):
        d = besichtigung.get("durchschnitt") or 0
        p.append(
            Punkt(
                "Objekt & Zustand",
                GUT if d >= 4 else SCHLECHT if d < 3 else NEUTRAL,
                f"Besichtigung: Ø Note {d:.1f}".replace(".", ",")
                + (
                    f", kritisch: {', '.join(besichtigung['kritische_bauteile'])}"
                    if besichtigung.get("kritische_bauteile")
                    else ""
                ),
                "Besichtigungsprotokoll",
            )
        )
    elif not besichtigung:
        p.append(Punkt("Objekt & Zustand", UNBEKANNT, "Noch keine Besichtigung protokolliert."))

    # --- Energie ---------------------------------------------------------------
    ek, abgeleitet = energieklasse(prop)
    if ek:
        kennwert = f" ({prop.energiekennwert:.0f} kWh/(m²a))" if prop.energiekennwert else ""
        p.append(
            Punkt(
                "Energie & Heizung",
                GUT if ek in ("A+", "A", "B", "C") else SCHLECHT if ek in ("F", "G", "H") else NEUTRAL,
                f"Energieklasse {ek}{kennwert}"
                + (" – aus dem Kennwert abgeleitet (GEG Anlage 10), nicht im Ausweis genannt" if abgeleitet else ""),
                "Energieausweis/Exposé",
            )
        )
    else:
        p.append(Punkt("Energie & Heizung", UNBEKANNT, "Energieausweis fehlt – anfordern (Pflicht bei Verkauf)."))
    if prop.heizung:
        h = prop.heizung.lower()
        schlecht = any(x in h for x in ("nachtspeicher", "öl", "oel", "kohle", "einzelofen", "gasetage", "gas-etage"))
        gut = any(x in h for x in ("wärmepumpe", "fernwärme", "pellet"))
        p.append(
            Punkt(
                "Energie & Heizung",
                SCHLECHT if schlecht else GUT if gut else NEUTRAL,
                f"Heizung: {prop.heizung}" + (" – Austausch-/CO2-Kostenrisiko (GEG, CO2KostAufG)" if schlecht else ""),
                "Objektangaben",
            )
        )

    # --- Rücklagen & WEG ----------------------------------------------------------
    wfl = prop.wohnflaeche
    W = fin.betrieb.W
    if fin.betrieb.W_bekannt and wfl:
        zq = W * 12 / wfl
        b = c.get("ruecklage_zufuehrung_qm_jahr", {})
        p.append(
            Punkt(
                "Rücklagen & WEG",
                GUT if zq >= b.get("gut", 12) else SCHLECHT if zq < b.get("schwach", 7) else NEUTRAL,
                f"Zuführung zur Erhaltungsrücklage {zq:.2f} €/m² und Jahr".replace(".", ",")
                + f" (Faustwert: unter {b.get('schwach', 7):.0f} € schwach, ab {b.get('gut', 12):.0f} € gut)",
                "Hausgeldaufteilung",
            )
        )
    elif not _zufuehrung_aus_unterlagen(p, prop, dok_kennzahlen or {}, c):
        p.append(Punkt("Rücklagen & WEG", UNBEKANNT, "WEG-Zuführung unbekannt – Wirtschaftsplan anfordern."))
    if prop.weg_ruecklage_bestand is not None and wfl:
        bq = prop.weg_ruecklage_bestand / wfl
        b = c.get("ruecklage_bestand_qm", {})
        p.append(
            Punkt(
                "Rücklagen & WEG",
                GUT if bq >= b.get("gut", 50) else SCHLECHT if bq < b.get("schwach", 20) else NEUTRAL,
                f"Anteilige Rücklage {bq:,.0f} €/m²".replace(",", ".")
                + f" (unter {b.get('schwach', 20):.0f} € schwach, ab {b.get('gut', 50):.0f} € gut)",
                "Exposé/Wirtschaftsplan",
            )
        )
    elif not _ruecklage_aus_unterlagen(p, prop, dok_kennzahlen or {}, c):
        p.append(Punkt("Rücklagen & WEG", UNBEKANNT, "Stand der anteiligen Erhaltungsrücklage unbekannt."))
    _massnahmen_aus_unterlagen(p, prop, dok_kennzahlen or {})
    if prop.sonderumlagen:
        p.append(
            Punkt("Rücklagen & WEG", SCHLECHT, f"{len(prop.sonderumlagen)} Sonderumlage(n) erfasst.", "Objektangaben")
        )
    if weg_auswertung is not None and weg_auswertung.ergebnisse:
        wa = weg_auswertung
        if wa.summe_beschlossen > 0:
            p.append(
                Punkt(
                    "Rücklagen & WEG",
                    SCHLECHT,
                    f"Beschlossene Sonderumlagen (Anteil Objekt): {wa.summe_beschlossen:,.0f} €".replace(",", "."),
                    "WEG-Maßnahmen",
                )
            )
        if wa.summe_geplant > 0:
            p.append(
                Punkt(
                    "Rücklagen & WEG",
                    NEUTRAL,
                    f"Geplante/angefochtene Maßnahmen (Anteil Objekt): {wa.summe_geplant:,.0f} €".replace(",", "."),
                    "WEG-Maßnahmen",
                )
            )
        if wa.luecke_gesamt > 0:
            p.append(
                Punkt(
                    "Rücklagen & WEG",
                    SCHLECHT,
                    f"Liquiditätslücke gegenüber Reserve: {wa.luecke_gesamt:,.0f} €".replace(",", "."),
                    "WEG-Maßnahmen",
                )
            )
        if wa.unbekannt:
            p.append(
                Punkt(
                    "Rücklagen & WEG",
                    UNBEKANNT,
                    f"{wa.unbekannt} WEG-Maßnahme(n) ohne berechenbaren Anteil.",
                    "WEG-Maßnahmen",
                )
            )
        if wa.ruecklage_rest is not None and wa.ruecklage_rest < 0:
            p.append(
                Punkt(
                    "Rücklagen & WEG",
                    SCHLECHT,
                    "Geplante Entnahmen übersteigen die Erhaltungsrücklage.",
                    "WEG-Maßnahmen",
                )
            )
    if prop.rechtliche_einheiten is not None and prop.rechtliche_einheiten < prop.anzahl_wohnungen:
        p.append(
            Punkt("Recht & Lasten", SCHLECHT, "Weniger Grundbucheinheiten als Wohnungen – nicht einzeln verkäuflich.")
        )

    # --- Hausgeld ----------------------------------------------------------------
    hg = fin.betrieb.hausgeld_gesamt
    if hg is not None and wfl:
        q = hg / wfl
        b = c.get("hausgeld_gesamt_qm_monat", {})
        bew = SCHLECHT if q > b.get("hoch", 4.5) else NEUTRAL
        txt = f"Hausgeld gesamt {q:.2f} €/m² und Monat".replace(".", ",")
        if q > b.get("hoch", 4.5):
            txt += " – hoch (Kosten oder Rücklage prüfen)"
        elif q < b.get("niedrig", 2.0):
            txt += " – sehr niedrig: oft zu geringe Rücklagenzuführung"
            bew = SCHLECHT
        p.append(Punkt("Hausgeld", bew, txt, "Exposé/Wirtschaftsplan"))
    if fin.betrieb.hausgeld_status != "belegt":
        p.append(
            Punkt("Hausgeld", UNBEKANNT, "Aufteilung umlagefähig/nicht umlagefähig fehlt – Annahme 60 €/WE verwendet.")
        )

    # --- Mieten -----------------------------------------------------------------------
    m = fin.miete
    if m.vermietungsquote is not None:
        p.append(
            Punkt(
                "Mieten & Vermietung",
                GUT if m.vermietungsquote >= 1 else SCHLECHT if m.vermietungsquote < 0.8 else NEUTRAL,
                f"Vermietungsquote {m.vermietungsquote:.0%} ({m.vermietete_wohnungen}/{m.anzahl_wohnungen} WE)",
            )
        )
    if m.status != "belegt":
        p.append(
            Punkt(
                "Mieten & Vermietung",
                SCHLECHT if m.status == "unbekannt" else NEUTRAL,
                f"Mieten {m.status} – Mietverträge/Mieterliste anfordern.",
            )
        )
    if any(u.mietart == RentType.UNKLAR and u.ist_miete for u in prop.units):
        p.append(Punkt("Mieten & Vermietung", NEUTRAL, "Mietart (kalt/warm) teilweise unklar."))
    if fin.miete_je_qm is not None:
        ref = None
        if recherche:
            v, b2 = recherche.get("vergleichsmiete_qm_von"), recherche.get("vergleichsmiete_qm_bis")
            # Mitte der Vergleichsmiete; ist nur eine Grenze bekannt, gilt sie allein
            bekannt = [x for x in (v or b2, b2 or v) if x]
            ref = sum(bekannt) / 2 if len(bekannt) == 2 else recherche.get("angebotsmiete_qm_median")
        if ref:
            abw = fin.miete_je_qm / ref - 1
            p.append(
                Punkt(
                    "Mieten & Vermietung",
                    GUT if abw <= -0.05 else SCHLECHT if abw > 0.15 else NEUTRAL,
                    f"IST-Miete {fin.miete_je_qm:.2f} €/m² vs. Markt ~{ref:.2f} €/m² ({abw:+.0%})".replace(".", ",")
                    + (
                        " – Erhöhungspotenzial"
                        if abw <= -0.05
                        else " – über Markt: Mietausfall-/Senkungsrisiko"
                        if abw > 0.15
                        else ""
                    ),
                    "Recherche",
                )
            )
        else:
            p.append(
                Punkt(
                    "Mieten & Vermietung",
                    UNBEKANNT,
                    f"IST-Miete {fin.miete_je_qm:.2f} €/m² – Marktvergleich fehlt (Recherche/Mietspiegel).".replace(
                        ".", ","
                    ),
                )
            )
    if m.soll_gesamt and m.R and m.soll_gesamt > m.R * 1.03:
        p.append(
            Punkt(
                "Mieten & Vermietung",
                GUT,
                f"SOLL-Miete {m.soll_gesamt / m.R - 1:+.0%} über IST (nicht gesichert).",
                "Exposé",
                chance=True,
            )
        )

    # --- Ort --------------------------------------------------------------------------
    if abgleich:
        t5 = abgleich.get("trend_5j")
        b = c.get("bevoelkerung_trend_5j", {})
        if t5 is not None:
            p.append(
                Punkt(
                    "Ort & Lage",
                    GUT if t5 >= b.get("gut", 0.01) else SCHLECHT if t5 < b.get("schwach", -0.02) else NEUTRAL,
                    f"Einwohner 5 Jahre: {t5 * 100:+.1f} %".replace(".", ","),
                    "Wikidata",
                )
            )
        u = abgleich.get("umfeld")
        if u:
            ok = sum(1 for k in ("haltestelle", "supermarkt", "arzt") if u.get(k, {}).get("anzahl"))
            p.append(
                Punkt(
                    "Ort & Lage",
                    GUT if ok == 3 else SCHLECHT if ok <= 1 else NEUTRAL,
                    f"Nahversorgung/ÖPNV: {ok}/3 Kategorien im Umkreis vorhanden",
                    "OpenStreetMap",
                )
            )
            stoer = [u[k] for k in ("spielhalle", "rotlicht") if u.get(k, {}).get("anzahl")]
            if stoer:
                p.append(
                    Punkt(
                        "Ort & Lage",
                        SCHLECHT,
                        "Störfaktoren in der Nähe: "
                        + ", ".join(f"{v['bezeichnung']} {v['anzahl']}× (≤{v['naechste_m']} m)" for v in stoer)
                        + " – Wohnwert und Mieterklientel vor Ort prüfen",
                        "OpenStreetMap",
                    )
                )
        hw_punkt = _hochwasser_punkt(abgleich.get("hochwasser"))
        if hw_punkt:
            p.append(hw_punkt)
        alq = rs.wert(abgleich.get("genesis"), "arbeitslosenquote")
        if alq and (recherche or {}).get("arbeitslosenquote_prozent") is None:
            v = alq["wert"]
            p.append(
                Punkt(
                    "Ort & Lage",
                    GUT if v < 5 else SCHLECHT if v > 8 else NEUTRAL,
                    f"Arbeitslosenquote {v:.1f} % (Kreis, {alq['jahr']})".replace(".", ","),
                    "Regionalstatistik",
                )
            )
    else:
        p.append(Punkt("Ort & Lage", UNBEKANNT, "Live-Abgleich noch nicht ausgeführt (Ort/Adresse erfassen)."))
    if recherche:
        lq = recherche.get("leerstandsquote_prozent")
        if lq is not None:
            p.append(
                Punkt(
                    "Ort & Lage",
                    GUT if lq < 3 else SCHLECHT if lq > 6 else NEUTRAL,
                    f"Leerstandsquote {lq:.1f} %".replace(".", ","),
                    "Recherche",
                )
            )
        al = recherche.get("arbeitslosenquote_prozent")
        if al is not None:
            p.append(
                Punkt(
                    "Ort & Lage",
                    GUT if al < 5 else SCHLECHT if al > 8 else NEUTRAL,
                    f"Arbeitslosenquote {al:.1f} %".replace(".", ","),
                    "Recherche",
                )
            )
        for r in recherche.get("risiken", [])[:5]:
            p.append(Punkt("Ort & Lage", SCHLECHT, r, "Recherche"))

    # --- Rendite & Finanzierung ----------------------------------------------------------
    br = fin.bruttorendite
    if br is not None:
        p.append(
            Punkt(
                "Rendite & Finanzierung",
                GUT
                if br >= z["bruttorendite_min"]
                else SCHLECHT
                if br < z["bruttorendite_pruefbereich_unten"]
                else NEUTRAL,
                f"IST-Bruttorendite {br * 100:.2f} % (Ziel ≥ {z['bruttorendite_min'] * 100:.0f} %)".replace(".", ","),
            )
        )
    cf = tax.cf_nach_steuern_monat
    if cf is not None:
        p.append(
            Punkt(
                "Rendite & Finanzierung",
                GUT if cf >= 0 else SCHLECHT if cf < -100 else NEUTRAL,
                f"CF nach Steuern {cf:,.0f} €/Monat (vereinfacht)".replace(",", "."),
            )
        )
    if fin.dscr_vor is not None:
        p.append(
            Punkt(
                "Rendite & Finanzierung",
                GUT if fin.dscr_vor >= z["dscr_min"] else SCHLECHT if fin.dscr_vor < 1 else NEUTRAL,
                f"DSCR {fin.dscr_vor:.2f}".replace(".", ","),
            )
        )
    if fin.kosten.provision_status == "unbekannt":
        p.append(Punkt("Rendite & Finanzierung", UNBEKANNT, "Provision unbekannt – Erwerbskosten offen."))

    # --- Recht --------------------------------------------------------------------------------
    if prop.erbbaurecht:
        p.append(Punkt("Recht & Lasten", SCHLECHT, "Erbbaurecht – Erbbauzins, Restlaufzeit, Beleihbarkeit prüfen."))
    if prop.denkmal:
        p.append(
            Punkt("Recht & Lasten", NEUTRAL, "Denkmalschutz – Auflagen; Steuervorteile nur für begünstigte Maßnahmen.")
        )
    kz = dok_kennzahlen or {}
    gb = kz if kz.get("gb_gelesen") else {}
    for eintrag in gb.get("gb_abt2") or []:
        if eintrag.startswith("Erbbaurecht") and prop.erbbaurecht:
            continue  # schon oben genannt
        gel = "(gelöscht?)" in eintrag
        p.append(
            Punkt(
                "Recht & Lasten",
                NEUTRAL if gel else SCHLECHT if grundbuch.schwere(eintrag) >= 3 else NEUTRAL,
                f"Grundbuch Abt. II – {eintrag} – Bedeutung für Nutzung, Wert und Finanzierung klären"
                + (" (evtl. gelöscht)" if gel else ""),
                "Grundbuchauszug",
            )
        )
    for v in gb.get("gb_vermerke") or []:
        kritisch = v.startswith(("Zwangs", "Insolvenz"))
        p.append(Punkt("Recht & Lasten", SCHLECHT if kritisch else NEUTRAL, f"Grundbuch: {v}", "Grundbuchauszug"))
    if gb.get("gb_grundschulden_summe"):
        n = int(gb.get("gb_grundschulden_anzahl") or 1)
        p.append(
            Punkt(
                "Recht & Lasten",
                NEUTRAL,
                f"Grundbuch Abt. III: {n} Grundschuld(en), zusammen {_eur0(gb['gb_grundschulden_summe'])} – müssen "
                "zum Kauf gelöscht oder abgelöst werden (Kaufvertrag/Notar).",
                "Grundbuchauszug",
            )
        )
    if gb and not gb.get("gb_abt2") and not gb.get("gb_vermerke") and not prop.erbbaurecht:
        p.append(Punkt("Recht & Lasten", GUT, "Grundbuch gelesen: keine Lasten in Abt. II erkannt.", "Grundbuchauszug"))
    if prop.erbbaurecht is None and not gb:
        p.append(Punkt("Recht & Lasten", UNBEKANNT, "Grundbuch (Abt. II: Rechte/Lasten) noch nicht geprüft."))
    if prop.erhaltungssatzung:
        p.append(Punkt("Recht & Lasten", NEUTRAL, HINWEIS_ERHALTUNG))
    if prop.sanierungsgebiet:
        p.append(Punkt("Recht & Lasten", NEUTRAL, HINWEIS_SANIERUNGSGEBIET))
    offen = [
        n
        for n, v in (("Erhaltungssatzung", prop.erhaltungssatzung), ("Sanierungsgebiet", prop.sanierungsgebiet))
        if v is None
    ]
    if offen:
        p.append(
            Punkt(
                "Recht & Lasten",
                UNBEKANNT,
                f"{' und '.join(offen)} noch nicht geprüft – Auskunft bei Stadtplanungs-/Bauamt der Gemeinde.",
            )
        )

    # --- Dokumente ------------------------------------------------------------------------------
    for f in dokument_funde or []:
        bew = GUT if f["schwere"] == 0 else SCHLECHT if f["schwere"] >= 2 else NEUTRAL
        betrag = f" ({f['betrag']:,.0f} €)".replace(",", ".") if f.get("betrag") else ""
        p.append(
            Punkt(
                "Dokumente",
                bew,
                f"{f['kategorie']}{betrag}: {f['erklaerung']} – „{f['auszug'][:140]}“",
                f.get("datei", "Dokument"),
            )
        )
    return p


def zusammenfassung(punkte: list[Punkt]) -> dict[str, int]:
    out = {GUT: 0, NEUTRAL: 0, SCHLECHT: 0, UNBEKANNT: 0}
    for x in punkte:
        out[x.bewertung] += 1
    return out
