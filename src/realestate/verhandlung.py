"""Verhandlungsassistent (Roadmap #16): Preisgrenzen, belegte Argumente und Angebotsentwurf – ohne Versand.

Preisgrenzen (alle aus derselben Rechenfunktion ``finance.analyze`` bzw. ``tax.tax_analysis``):

- **Rendite-Preise:** Kaufpreis bei Mindest- und bevorzugter IST-Bruttorendite (R × 12 ÷ y).
- **CF-neutral vor/nach Steuern:** Kaufpreis, bei dem der monatliche Cashflow genau 0 ist (numerisch gelöst).
- **Maximaler Eigenzuschuss:** Kaufpreis, bei dem der CF nach Steuern genau −E €/Monat beträgt. Die
  Spezifikation legt keinen festen Eigenzuschuss fest; ohne Angabe gilt CF-neutral nach Steuern.
- **Abbruchgrenze** = Minimum aus Mindestrendite-Preis, Cashflow-Grenze (nach Steuern, mit Eigenzuschuss) und
  oberem Marktwert (falls bekannt). Darüber wird nicht gekauft.
- **Zielpreis** = Minimum aus Preis bei bevorzugter Rendite und Abbruchgrenze.
- **Erstangebot** = Minimum aus Preis bei bevorzugter Rendite + Aufschlag (Standard 11 %) und Zielpreis,
  auf volle 500 € abgerundet.

Argumente werden nur aus vorhandenen Daten gebildet und tragen ihre Quelle. Der Angebotstext ist ein Entwurf;
das Tool versendet nichts.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .broker import STANDARD_VORBEHALTE, build_offer
from .config import load_defaults, ziele
from .finance import analyze, solve_monotone, target_price
from .formatting import eur, num, pct
from .marktwert import Marktwert
from .models import Assumptions, Property
from .tax import tax_analysis
from .weg import WegAuswertung

SCHWACHE_ENERGIEKLASSEN = ("F", "G", "H")


def _cfg() -> dict:
    return load_defaults().get("verhandlung", {})


@dataclass
class Argument:
    text: str
    beleg: str
    betrag: float | None = None  # wertmäßige Wirkung, falls bezifferbar


@dataclass
class Verhandlungsrahmen:
    kaufpreis: float | None
    marktwert_unten: float | None
    marktwert_mitte: float | None
    marktwert_oben: float | None
    preis_rendite_min: float | None
    preis_rendite_bevorzugt: float | None
    cf_neutral_vor: float | None
    cf_neutral_nach: float | None
    max_eigenzuschuss_monat: float | None
    preis_eigenzuschuss: float | None  # CF-Grenze nach Steuern mit Eigenzuschuss (ohne: = cf_neutral_nach)
    erstangebot: float | None
    zielpreis: float | None
    abbruchgrenze: float | None
    abbruch_grund: str
    abstand_abbruch: float | None  # Kaufpreis − Abbruchgrenze (positiv = Preis zu hoch)
    argumente: list[Argument] = field(default_factory=list)
    hinweise: list[str] = field(default_factory=list)


def cf_nach_steuern(prop: Property, ass: Assumptions, preis: float) -> float | None:
    fin = analyze(prop, ass, price=preis)
    return tax_analysis(prop, fin, ass.tax).cf_nach_steuern_monat


def preis_fuer_cf(prop: Property, ass: Assumptions, ziel_cf: float, nach_steuern: bool) -> float | None:
    """Kaufpreis, bei dem der monatliche CF (vor oder nach Steuern) genau ``ziel_cf`` beträgt."""

    def fn(p: float) -> float | None:
        cf = cf_nach_steuern(prop, ass, p) if nach_steuern else analyze(prop, ass, price=p).cf_vor_steuern_monat
        return None if cf is None else cf - ziel_cf

    start = prop.kaufpreis or 100_000.0
    return solve_monotone(fn, 0.0, max(start, 1.0) * 2)


def _argumente(
    prop: Property,
    ass: Assumptions,
    mw: Marktwert | None,
    weg_auswertung: WegAuswertung | None,
    preis_rendite_min: float | None,
) -> list[Argument]:
    fin = analyze(prop, ass)
    z = ziele()
    args: list[Argument] = []
    kp = prop.kaufpreis
    if mw and kp and mw.band_oben is not None and kp > mw.band_oben:
        verfahren = ", ".join(v.name for v in mw.verfahren if v.wert is not None)
        args.append(
            Argument(
                f"Der Kaufpreis liegt {eur(kp - mw.band_oben, 0)} über dem oberen Marktwert ({eur(mw.band_oben, 0)}).",
                f"Marktwert-Verfahren: {verfahren}",
                kp - mw.band_oben,
            )
        )
    if fin.bruttorendite is not None and fin.bruttorendite < z["bruttorendite_min"]:
        args.append(
            Argument(
                f"Die IST-Bruttorendite beträgt nur {pct(fin.bruttorendite, 2)} (Faktor "
                f"{num(fin.kaufpreisfaktor, 1)}) – Ziel mindestens {pct(z['bruttorendite_min'], 0)}.",
                f"IST-Kaltmiete {eur(fin.miete.R)}/Monat (Status: {fin.miete.status})",
                (kp - preis_rendite_min) if kp and preis_rendite_min else None,
            )
        )
    if fin.miete.leere_wohnungen:
        args.append(
            Argument(
                f"{fin.miete.leere_wohnungen} Wohnung(en) leer – Mietausfall und Kosten bis zur Neuvermietung.",
                "Mieterliste/Objektangaben",
            )
        )
    if weg_auswertung and weg_auswertung.luecke_gesamt and weg_auswertung.luecke_gesamt > 0:
        args.append(
            Argument(
                f"Anstehende WEG-Maßnahmen: anteilig {eur(weg_auswertung.luecke_gesamt, 0)} nicht durch die "
                "Rücklage gedeckt (Sonderumlage).",
                "WEG-Protokolle/Wirtschaftsplan (Reiter WEG & Sonderumlagen)",
                weg_auswertung.luecke_gesamt,
            )
        )
    if prop.renovierung_sofort > 0:
        args.append(
            Argument(
                f"Sofortiger Renovierungsbedarf von {eur(prop.renovierung_sofort, 0)}.",
                "Besichtigung/Objektangaben",
                prop.renovierung_sofort,
            )
        )
    if prop.maengel:
        args.append(Argument("Bekannte Mängel: " + "; ".join(prop.maengel) + ".", "Objektangaben/Besichtigung"))
    if prop.energieklasse and prop.energieklasse.strip().upper()[:1] in SCHWACHE_ENERGIEKLASSEN:
        args.append(
            Argument(
                f"Energieeffizienzklasse {prop.energieklasse} – energetischer Sanierungsbedarf absehbar.",
                "Energieausweis",
            )
        )
    if fin.dscr_vor is not None and fin.dscr_vor < z["dscr_min"]:
        args.append(
            Argument(
                f"Die Miete deckt die Bankrate nur {num(fin.dscr_vor)}-fach (DSCR) – Banken erwarten meist mehr.",
                "Kalkulation mit IST-Mieten",
            )
        )
    return args


def rahmen(
    prop: Property,
    ass: Assumptions,
    mw: Marktwert | None = None,
    weg_auswertung: WegAuswertung | None = None,
    max_eigenzuschuss_monat: float | None = None,
) -> Verhandlungsrahmen:
    c, z = _cfg(), ziele()
    fin = analyze(prop, ass)
    R = fin.miete.R
    hinweise = ["Strategische Preise aus Rendite und Cashflow – keine Marktwertschätzung, keine Anlageberatung."]
    p_min = target_price(R, z["bruttorendite_min"])
    p_bev = target_price(R, z["bruttorendite_bevorzugt"])
    p_erst = target_price(R, z["bruttorendite_bevorzugt"] + c.get("erstangebot_rendite_aufschlag", 0.01))
    cf_vor = preis_fuer_cf(prop, ass, 0.0, nach_steuern=False)
    cf_nach = preis_fuer_cf(prop, ass, 0.0, nach_steuern=True)
    if max_eigenzuschuss_monat:
        p_ez = preis_fuer_cf(prop, ass, -abs(max_eigenzuschuss_monat), nach_steuern=True)
    else:
        p_ez = cf_nach
        hinweise.append("Kein maximaler Eigenzuschuss gesetzt – Cashflow-Grenze = CF-neutral nach Steuern.")
    if R is None:
        hinweise.append("IST-Miete unbekannt – keine Preisgrenzen berechenbar.")
    mw_oben = mw.band_oben if mw else None
    kandidaten = [
        (p_min, f"Mindestrendite {pct(z['bruttorendite_min'], 0)}"),
        (p_ez, "Cashflow-Grenze nach Steuern" + (" mit Eigenzuschuss" if max_eigenzuschuss_monat else "")),
        (mw_oben, "oberer Marktwert"),
    ]
    gueltig = [(w, g) for w, g in kandidaten if w is not None]
    abbruch, grund = min(gueltig, key=lambda x: x[0]) if gueltig else (None, "nicht berechenbar")
    if mw_oben is None:
        hinweise.append("Marktwert unbekannt – Abbruchgrenze nur aus Rendite und Cashflow.")
    ziel = min(p_bev, abbruch) if p_bev is not None and abbruch is not None else (p_bev or abbruch)
    erst = min(p_erst, ziel) if p_erst is not None and ziel is not None else (p_erst or ziel)
    if erst is not None:
        rundung = c.get("erstangebot_rundung", 500)
        erst = math.floor(erst / rundung) * rundung
    kp = prop.kaufpreis
    return Verhandlungsrahmen(
        kaufpreis=kp,
        marktwert_unten=mw.band_unten if mw else None,
        marktwert_mitte=mw.band_mitte if mw else None,
        marktwert_oben=mw_oben,
        preis_rendite_min=p_min,
        preis_rendite_bevorzugt=p_bev,
        cf_neutral_vor=cf_vor,
        cf_neutral_nach=cf_nach,
        max_eigenzuschuss_monat=max_eigenzuschuss_monat,
        preis_eigenzuschuss=p_ez,
        erstangebot=erst,
        zielpreis=ziel,
        abbruchgrenze=abbruch,
        abbruch_grund=grund,
        abstand_abbruch=(kp - abbruch) if kp is not None and abbruch is not None else None,
        argumente=_argumente(prop, ass, mw, weg_auswertung, p_min),
        hinweise=hinweise,
    )


def angebotsentwurf(prop: Property, r: Verhandlungsrahmen, gueltig_bis: str | None = None) -> str | None:
    """Kopierfertiger Angebotstext mit den belegten Argumenten. Wird nie automatisch versendet."""
    if r.erstangebot is None:
        return None
    begruendung = None
    if r.argumente:
        begruendung = "Mein Angebot berücksichtigt insbesondere:\n" + "\n".join(f"- {a.text}" for a in r.argumente[:5])
    return build_offer(prop.name, eur(r.erstangebot, 0), STANDARD_VORBEHALTE, gueltig_bis, begruendung)
