"""Lage-Score, Gesamtbewertung, Ampel und Red-Flag-Prüfung.

Qualitative, gleich gewichtete Bewertung – keine statistisch validierte Prognose.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import design
from .config import ampel_thresholds, ziele
from .finance import FinanceResult
from .formatting import num as fnum
from .formatting import pct as fpct
from .models import Property
from .tax import TaxResult

LAGE_KRITERIEN: list[tuple[str, str, int]] = [
    ("mikrolage", "Mikrolage, Lärm, Wohnumfeld", 25),
    ("nachfrage", "Mietnachfrage und Leerstand", 20),
    ("wirtschaft", "Wirtschaft und Beschäftigung", 15),
    ("verkehr", "Verkehr und Infrastruktur", 15),
    ("bevoelkerung", "Bevölkerungsentwicklung", 10),
    ("mietentwicklung", "Mietentwicklung", 10),
    ("wiederverkauf", "Wiederverkaufbarkeit", 5),
]


@dataclass
class LocationScore:
    punkte: dict[str, float | None]
    begruendung: dict[str, str]
    gesamt: float | None
    erreichbar: int
    vorlaeufig: bool
    fehlend: list[str] = field(default_factory=list)


def location_score(
    punkte: dict[str, float | None], begruendung: dict[str, str], adresse_bekannt: bool
) -> LocationScore:
    total = 0.0
    erreichbar = 0
    fehlend = []
    clean: dict[str, float | None] = {}
    for key, label, mx in LAGE_KRITERIEN:
        val = punkte.get(key)
        if val is None:
            fehlend.append(label)
            clean[key] = None
            continue
        val = max(0.0, min(float(val), mx))
        clean[key] = val
        total += val
        erreichbar += mx
    vorlaeufig = (not adresse_bekannt) or bool(fehlend)
    return LocationScore(clean, begruendung, total if erreichbar else None, erreichbar, vorlaeufig, fehlend)


def ampel(wert: float | None, key: str) -> str:
    """'gruen' | 'gelb' | 'orange' | 'rot' | 'grau' (unbekannt)."""
    if wert is None:
        return "grau"
    t = ampel_thresholds().get(key)
    if not t:
        return "grau"
    if wert >= t["gruen"]:
        return "gruen"
    if wert >= t["gelb"]:
        return "gelb"
    if wert >= t["rot"]:
        return "orange"
    return "rot"


AMPEL_STATUS = {
    "gruen": design.OK,
    "gelb": design.KNAPP,
    "orange": design.WARNUNG,
    "rot": design.RISIKO,
    "grau": design.OFFEN,
}

ENERGIE_PUNKTE = {"A+": 5, "A": 5, "B": 4, "C": 4, "D": 3, "E": 3, "F": 2, "G": 1, "H": 1}


@dataclass
class OverallRating:
    kriterien: dict[str, int | None]  # 1 (schlecht) .. 5 (sehr gut)
    begruendung: dict[str, str]
    durchschnitt: float | None
    fazit: str


def overall_rating(
    prop: Property,
    fin: FinanceResult,
    tax: TaxResult,
    lage: LocationScore | None,
    manuell: dict[str, int] | None = None,
    hochwasser_stufe: str | None = None,
) -> OverallRating:
    """Neun Kriterien, je 1–5 Punkte, gleich gewichtet. Manuelle Werte überschreiben Automatik."""
    z = ziele()
    k: dict[str, int | None] = {}
    g: dict[str, str] = {}

    q = fin.miete.vermietungsquote
    k["Vermietungsstand"] = (
        None if q is None else (5 if q >= 1 else 4 if q >= 0.9 else 3 if q >= 0.75 else 2 if q >= 0.5 else 1)
    )
    g["Vermietungsstand"] = "unbekannt" if q is None else f"Vermietungsquote {q:.0%}"

    k["Gebäudezustand"] = None
    g["Gebäudezustand"] = "nur nach Besichtigung/Unterlagen bewertbar" + (
        f"; bekannte Mängel: {len(prop.maengel)}" if prop.maengel else ""
    )

    ek = (prop.energieklasse or "").upper().strip()
    k["Energie"] = ENERGIE_PUNKTE.get(ek)
    g["Energie"] = f"Klasse {ek}" if ek else "Energieausweis fehlt"

    br = fin.bruttorendite
    if br is None:
        k["Rendite"] = None
    else:
        k["Rendite"] = (
            5
            if br >= z["bruttorendite_bevorzugt"] + 0.01
            else 4
            if br >= z["bruttorendite_bevorzugt"]
            else 3
            if br >= z["bruttorendite_min"]
            else 2
            if br >= z["bruttorendite_pruefbereich_unten"]
            else 1
        )
    g["Rendite"] = "unbekannt" if br is None else f"IST-Bruttorendite {fpct(br)}"

    d = fin.dscr_vor
    k["Finanzierung"] = (
        None if d is None else (5 if d >= 1.4 else 4 if d >= z["dscr_min"] else 3 if d >= 1.1 else 2 if d >= 1.0 else 1)
    )
    g["Finanzierung"] = "unbekannt" if d is None else f"DSCR vor Rücklagen {fnum(d)}"

    cf = tax.cf_nach_steuern_monat
    k["Cashflow"] = (
        None if cf is None else (5 if cf >= 100 else 4 if cf >= 0 else 3 if cf >= -50 else 2 if cf >= -150 else 1)
    )
    g["Cashflow"] = "unbekannt" if cf is None else f"CF nach Steuern {cf:,.0f} €/Monat (vereinfacht)"

    risiken = len(red_flags(prop, fin, hochwasser_stufe))
    k["Investitionssicherheit"] = max(1, 5 - risiken) if fin.miete.R is not None else None
    g["Investitionssicherheit"] = f"{risiken} Risikohinweise erkannt"

    soll, ist = fin.miete.soll_gesamt, fin.miete.R
    if soll and ist:
        pot = soll / ist - 1
        k["Entwicklungspotenzial"] = 5 if pot >= 0.2 else 4 if pot >= 0.1 else 3 if pot >= 0.03 else 2
        g["Entwicklungspotenzial"] = f"SOLL/IST {pot:+.0%} (nicht gesichert)"
    else:
        k["Entwicklungspotenzial"] = None
        g["Entwicklungspotenzial"] = "SOLL-Miete/Vergleichsmiete fehlt"

    if lage and lage.gesamt is not None and lage.erreichbar:
        anteil = lage.gesamt / lage.erreichbar
        k["Lage"] = 5 if anteil >= 0.8 else 4 if anteil >= 0.65 else 3 if anteil >= 0.5 else 2 if anteil >= 0.35 else 1
        g["Lage"] = f"Lage-Score {lage.gesamt:.0f}/{lage.erreichbar}" + (" (vorläufig)" if lage.vorlaeufig else "")
    else:
        k["Lage"] = None
        g["Lage"] = "Lage-Score fehlt"

    for key, val in (manuell or {}).items():
        if val:
            k[key] = int(val)
            g[key] = g.get(key, "") + " (manuell)"

    vals = [v for v in k.values() if v is not None]
    avg = sum(vals) / len(vals) if vals else None
    fazit = verdict(fin, tax, avg)
    return OverallRating(k, g, avg, fazit)


def verdict(fin: FinanceResult, tax: TaxResult, avg: float | None) -> str:
    z = ziele()
    br, cf, d = fin.bruttorendite, tax.cf_nach_steuern_monat, fin.dscr_vor
    if br is None or cf is None:
        return "Keine belastbare Entscheidung möglich – Pflichtdaten (Miete/Provision/Bundesland) fehlen."
    if br >= z["bruttorendite_min"] and cf >= 0 and (d or 0) >= z["dscr_min"]:
        return "Zielkriterien erfüllt – vertieft prüfen (Unterlagen, Besichtigung, WEG)."
    if br >= z["bruttorendite_pruefbereich_unten"] and cf >= -100:
        return "Prüfbereich – nur mit Preisnachlass oder belegtem Mietpotenzial interessant."
    return "Zielkriterien deutlich verfehlt – in dieser Form nicht kaufen bzw. nur deutlich unter Angebotspreis."


def red_flags(prop: Property, fin: FinanceResult, hochwasser_stufe: str | None = None) -> list[str]:
    """Erfahrungsbasierte Risikohinweise (Makler-/Investorenpraxis). ``hochwasser_stufe`` aus dem Live-Abgleich
    (amtliche Überschwemmungsgebiete); None = nicht abgefragt, dann kein Hinweis."""
    from .hochwasser import risikohinweis

    f: list[str] = []
    hw = risikohinweis(hochwasser_stufe)
    if hw:
        f.append(hw)
    if prop.erbbaurecht:
        f.append("Erbbaurecht: Erbbauzins, Restlaufzeit und Heimfall prüfen; eingeschränkte Beleihbarkeit.")
    if prop.denkmal:
        f.append("Denkmalschutz: höhere Sanierungskosten/Auflagen; Steuervorteile nur bei begünstigten Maßnahmen.")
    if prop.erhaltungssatzung:
        f.append("Erhaltungs-/Milieuschutzsatzung: Modernisierung und Umwandlung genehmigungspflichtig.")
    if prop.sanierungsgebiet:
        f.append("Sanierungsgebiet: Genehmigungspflicht und möglicher Ausgleichsbetrag – im Kaufvertrag regeln.")
    if prop.rechtliche_einheiten is not None and prop.rechtliche_einheiten < prop.anzahl_wohnungen:
        f.append(
            "Weniger rechtliche Einheiten als Wohnungen – keine getrennte Veräußerbarkeit, Finanzierung/Bewertung prüfen."
        )
    if fin.miete.leere_wohnungen:
        f.append(f"{fin.miete.leere_wohnungen} Wohnung(en) leer – Ursache, Zustand und Vermietbarkeit klären.")
    if fin.miete.status != "belegt":
        f.append("Mieten nicht vollständig belegt (Status: " + fin.miete.status + ") – Mietverträge anfordern.")
    ek = (prop.energieklasse or "").upper()
    if ek in ("F", "G", "H"):
        f.append(f"Energieklasse {ek}: Sanierungs-/CO2-Kostenrisiko (GEG, CO2KostAufG – Vermieteranteil).")
    if prop.heizung and any(
        x in prop.heizung.lower() for x in ("nachtspeicher", "öl", "oel", "kohle", "gasetage", "gas-etage")
    ):
        f.append(f"Heizung '{prop.heizung}': Austausch-/Modernisierungsrisiko nach GEG prüfen.")
    if prop.baujahr and prop.baujahr < 1978 and not prop.sanierung:
        f.append("Baujahr vor 1978 ohne Sanierungsangaben: Leitungen (Blei), Elektrik, Asbest, Dach/Fenster prüfen.")
    if prop.sonderumlagen:
        f.append("Sonderumlagen bekannt/angedeutet – Beschlusslage und Kostenverteilung prüfen.")
    if prop.weg_ruecklage_bestand is not None and prop.wohnflaeche:
        je_qm = prop.weg_ruecklage_bestand / prop.wohnflaeche
        if je_qm < 20:
            f.append(f"Geringe anteilige WEG-Rücklage (~{je_qm:,.0f} €/m²) – Sonderumlagenrisiko.")
    if prop.maengel:
        f.append("Bekannte Mängel: " + "; ".join(prop.maengel))
    wfl_einzeln = [u.wohnflaeche for u in prop.wohnungen]
    if prop.angegebene_wohnflaeche_gesamt and wfl_einzeln and all(w is not None for w in wfl_einzeln):
        s = sum(wfl_einzeln)  # type: ignore[arg-type]
        if abs(s - prop.angegebene_wohnflaeche_gesamt) > 1:
            f.append(
                f"Widersprüchliche Wohnflächen: Summe Einheiten {s:,.2f} m² vs. Inserat "
                f"{prop.angegebene_wohnflaeche_gesamt:,.2f} m² – Wohnflächenberechnung anfordern."
            )
    if fin.kosten.provision_status == "unbekannt":
        f.append("Provision unbekannt – vor Angebot klären.")
    if fin.dscr_vor is not None and fin.dscr_vor < 1.0:
        f.append("DSCR < 1: Mieteinnahmen decken den Kapitaldienst nicht – Bankfinanzierung kritisch.")
    return f
