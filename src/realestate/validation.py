"""Plausibilitätsprüfungen von Inserats- und Eingabedaten."""

from __future__ import annotations

from .config import load_defaults
from .finance import FinanceResult
from .formatting import num as fnum
from .formatting import pct as fpct
from .models import Assumptions, Property, RentType, UnitType

# Annahmen in Jahren (keine Quote) – für die Anzeige und die Prozent-statt-Dezimal-Prüfung
ANNAHMEN_IN_JAHREN = {"financing.zinsbindung_jahre"}


def validate(prop: Property, fin: FinanceResult | None = None) -> list[dict]:
    """Liste von Befunden {schwere: 'fehler'|'warnung'|'info', feld, text}."""
    out: list[dict] = []

    def add(schwere: str, feld: str, text: str) -> None:
        out.append({"schwere": schwere, "feld": feld, "text": text})

    if prop.kaufpreis is None:
        add("fehler", "kaufpreis", "Kaufpreis fehlt.")
    elif prop.kaufpreis <= 0:
        add("fehler", "kaufpreis", "Kaufpreis muss positiv sein.")
    if not prop.bundesland:
        add("fehler", "bundesland", "Bundesland fehlt (Grunderwerbsteuer).")
    if not prop.provisionsfrei and prop.provision_quote is None and prop.provision_fest is None:
        add("warnung", "provision", "Provision unbekannt – nicht als 0 behandelt.")
    if prop.provision_quote is not None and prop.provision_quote > 0.15:
        add("warnung", "provision", f"Provision {fpct(prop.provision_quote)} – Prozent statt Dezimal eingegeben?")
    if prop.provision_quote is not None and 0 < prop.provision_quote < 0.005:
        add("info", "provision", "Sehr niedrige Provisionsquote – Angabe prüfen.")
    if not prop.units:
        add("warnung", "units", "Keine Einheiten erfasst.")
    if prop.rechtliche_einheiten is not None and prop.rechtliche_einheiten != len(prop.wohnungen):
        add(
            "warnung",
            "rechtliche_einheiten",
            f"{prop.rechtliche_einheiten} rechtliche Einheit(en) vs. {len(prop.wohnungen)} erfasste Wohnungen.",
        )

    for u in prop.units:
        if u.typ == UnitType.WOHNUNG and u.wohnflaeche is None:
            add("info", u.bezeichnung, "Wohnfläche fehlt.")
        if u.wohnflaeche is not None and u.nutzflaeche is not None and u.nutzflaeche > u.wohnflaeche * 2:
            add(
                "info",
                u.bezeichnung,
                "Nutzfläche deutlich größer als Wohnfläche – Nutzfläche zählt nicht als Wohnfläche.",
            )
        if u.ist_miete is not None and u.wohnflaeche:
            qm = u.ist_miete / u.wohnflaeche
            if qm < 3:
                add(
                    "warnung",
                    u.bezeichnung,
                    f"Miete {qm:,.2f} €/m² ungewöhnlich niedrig – Jahres-/Monatsangabe prüfen.",
                )
            if qm > 30:
                add(
                    "warnung", u.bezeichnung, f"Miete {qm:,.2f} €/m² ungewöhnlich hoch – Jahresmiete statt Monatsmiete?"
                )
        if u.vermietet is False and u.ist_miete:
            add("warnung", u.bezeichnung, "Als leer markiert, aber IST-Miete angegeben – wird nicht gezählt.")
        if u.mietart == RentType.UNKLAR and u.ist_miete is not None:
            add("warnung", u.bezeichnung, "Mietart unklar (kalt/warm) – bestätigen lassen.")
        if (
            u.hausgeld_gesamt is not None
            and u.hausgeld_nicht_umlagefaehig is not None
            and u.hausgeld_nicht_umlagefaehig > u.hausgeld_gesamt + 0.01
        ):
            add("fehler", u.bezeichnung, "Nicht umlagefähiges Hausgeld größer als Hausgeld gesamt.")
        if u.soll_miete is not None and u.ist_miete is not None and u.soll_miete < u.ist_miete * 0.8:
            add("info", u.bezeichnung, "SOLL-Miete deutlich unter IST – Eingabe prüfen.")

    wfl = [u.wohnflaeche for u in prop.wohnungen]
    if prop.angegebene_wohnflaeche_gesamt and wfl and all(w is not None for w in wfl):
        s = sum(wfl)  # type: ignore[arg-type]
        if abs(s - prop.angegebene_wohnflaeche_gesamt) > 1:
            add(
                "warnung",
                "wohnflaeche",
                f"Widersprüchliche Flächen: Einzelsumme {s:,.2f} m² vs. Inserat "
                f"{prop.angegebene_wohnflaeche_gesamt:,.2f} m².",
            )
    grenzen = load_defaults()["flaeche_plausibel"]
    for u in prop.wohnungen:
        if u.wohnflaeche is not None and u.wohnflaeche > grenzen["wohnflaeche_wohnung_max"]:
            add(
                "warnung",
                u.bezeichnung,
                f"Wohnfläche {fnum(u.wohnflaeche, 0)} m² für eine Wohnung ungewöhnlich groß – Fläche der ganzen "
                "Wohnanlage übernommen? Bitte prüfen (wirkt auf €/m², Reparaturpuffer und Vergleichsmiete).",
            )
    if prop.kaufpreis and prop.wohnflaeche and prop.kaufpreis / prop.wohnflaeche < grenzen["kaufpreis_qm_min"]:
        add(
            "warnung",
            "wohnflaeche",
            f"Kaufpreis nur {fnum(prop.kaufpreis / prop.wohnflaeche, 0)} €/m² bei {fnum(prop.wohnflaeche, 0)} m² – "
            "Wohnfläche vermutlich zu groß (z. B. Gesamtfläche des Hauses). Bitte prüfen.",
        )
    if prop.energieklasse and prop.energiekennwert:
        erwartet = energy_class_from_value(prop.energiekennwert)
        if erwartet and erwartet != prop.energieklasse.upper():
            add(
                "warnung",
                "energie",
                f"Energieklasse {prop.energieklasse} passt nicht zum Kennwert "
                f"{prop.energiekennwert:,.0f} kWh/(m²a) (erwartet {erwartet}; Bedarfs-/Verbrauchsausweis beachten).",
            )
    if prop.baujahr and (prop.baujahr < 1500 or prop.baujahr > 2035):
        add("fehler", "baujahr", "Baujahr unplausibel.")
    if fin is not None and fin.kaufpreisfaktor is not None:
        if fin.kaufpreisfaktor < 5:
            add(
                "warnung",
                "faktor",
                f"Kaufpreisfaktor {fnum(fin.kaufpreisfaktor, 1)} sehr niedrig – Miete als Jahreswert eingegeben? "
                "Zustand/Lage kritisch prüfen.",
            )
        if fin.kaufpreisfaktor > 40:
            add("info", "faktor", f"Kaufpreisfaktor {fnum(fin.kaufpreisfaktor, 1)} sehr hoch.")
    return out


def annahmen_pruefen(ass: Assumptions) -> list[dict]:
    """Plausibilität der Annahmen (Bereiche aus ``config/defaults.json → annahmen_plausibel``).

    Befunde wie bei ``validate``: Quoten über 1 sind ein Fehler (Prozent statt Dezimal), sonst Warnung außerhalb des
    Bereichs. Gesperrt wird nichts – Annahmen bleiben Entscheidung des Nutzers, aber sichtbar."""
    out: list[dict] = []
    bereiche = {k: v for k, v in load_defaults()["annahmen_plausibel"].items() if not k.startswith("_")}
    for pfad, (unten, oben) in bereiche.items():
        teil, feld = pfad.split(".", 1)
        wert = getattr(getattr(ass, teil), feld)
        if wert is None:
            continue
        jahre = pfad in ANNAHMEN_IN_JAHREN
        zeigen = (lambda x: f"{fnum(x, 0)} Jahre") if jahre else fpct
        if not jahre and wert > 1:
            out.append({"schwere": "fehler", "feld": feld, "text": f"{feld} = {fnum(wert)} – Prozent statt Dezimal?"})
        elif not unten <= wert <= oben:
            out.append(
                {
                    "schwere": "warnung",
                    "feld": feld,
                    "text": f"Annahme {feld} = {zeigen(wert)} liegt außerhalb von {zeigen(unten)} bis {zeigen(oben)}.",
                }
            )
    f = ass.financing
    if f.anschlusszins < f.sollzins:
        out.append(
            {
                "schwere": "info",
                "feld": "anschlusszins",
                "text": f"Anschlusszins {fpct(f.anschlusszins)} liegt unter dem Sollzins {fpct(f.sollzins)} – kein Stress.",
            }
        )
    return out


def energy_class_from_value(kwh: float) -> str | None:
    """Effizienzklasse nach GEG Anlage 10 (Wohngebäude, Endenergie)."""
    grenzen = [(30, "A+"), (50, "A"), (75, "B"), (100, "C"), (130, "D"), (160, "E"), (200, "F"), (250, "G")]
    for g, k in grenzen:
        if kwh < g:
            return k
    return "H"


def energieklasse(prop: Property) -> tuple[str | None, bool]:
    """(Klasse, abgeleitet): genannte Klasse, sonst aus dem Endenergie-Kennwert nach GEG Anlage 10 abgeleitet."""
    if prop.energieklasse:
        return prop.energieklasse.upper(), False
    if prop.energiekennwert:
        return energy_class_from_value(prop.energiekennwert), True
    return None, False
