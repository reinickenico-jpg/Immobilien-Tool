"""Prüfungen für die Objekterfassung: Wertebereiche, fehlende Angaben, Plausibilität, verständliche Fehler.

Ohne Streamlit, damit Oberfläche und Tests dieselben Regeln nutzen. Werte außerhalb des zulässigen Bereichs
werden **nicht** still zurechtgebogen. Sie werden „unbekannt“ (None), und der Nutzer bekommt einen Hinweis. So
stürzt die Eingabemaske nicht ab, und es entsteht kein erfundener Wert.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from pydantic import ValidationError

from .formatting import num as fnum
from .models import Property, RentType

BAUJAHR_MIN, BAUJAHR_MAX = 1500, 2035
PROVISION_MAX_PROZENT = 20.0
# Plausibilitätsgrenzen (nur Hinweise, keine Sperre)
MIETE_QM_MIN, MIETE_QM_MAX = 2.0, 30.0
PREIS_QM_MIN, PREIS_QM_MAX = 200.0, 15_000.0
WOHNFLAECHE_WE_MAX = 300.0

FELDNAMEN = {
    "kaufpreis": "Kaufpreis",
    "baujahr": "Baujahr",
    "provision_quote": "Provision",
    "plz": "PLZ",
    "wohnflaeche": "Wohnfläche",
    "ist_miete": "IST-Miete",
    "hausgeld_gesamt": "Hausgeld gesamt",
    "hausgeld_nicht_umlagefaehig": "Hausgeld nicht umlagefähig",
    "mea": "MEA",
    "units": "Einheiten",
}


@dataclass
class Fehlend:
    feld: str
    warum: str
    kritisch: bool  # ohne diesen Wert ist die Kernrechnung nicht belastbar


def im_bereich(wert: float | None, lo: float, hi: float, name: str) -> tuple[float | None, str | None]:
    """(Wert oder None, Hinweis). Außerhalb des Bereichs → None statt Absturz der Eingabemaske."""
    if wert is None:
        return None, None
    if lo <= wert <= hi:
        return wert, None
    return (
        None,
        f"{name} {wert:g} liegt außerhalb von {lo:g}–{hi:g} und wurde als „unbekannt“ übernommen – bitte prüfen.",
    )


def fehlende_angaben(p: Property) -> list[Fehlend]:
    """Was für eine belastbare Rechnung noch fehlt – kritische Angaben zuerst."""
    out: list[Fehlend] = []
    if not p.kaufpreis:
        out.append(Fehlend("Kaufpreis", "Grundlage aller Kennzahlen", True))
    if not p.bundesland:
        out.append(Fehlend("Bundesland", "bestimmt die Grunderwerbsteuer", True))
    if not p.provisionsfrei and p.provision_quote is None and p.provision_fest is None:
        out.append(Fehlend("Provision", "Maklerprovision oder „provisionsfrei“ – sonst keine Gesamtinvestition", True))
    wohnungen = p.wohnungen
    if not wohnungen:
        out.append(Fehlend("Einheiten", "mindestens eine Wohnung anlegen", True))
    ohne_flaeche = [u.bezeichnung for u in wohnungen if not u.wohnflaeche]
    if ohne_flaeche:
        out.append(Fehlend(f"Wohnfläche ({', '.join(ohne_flaeche)})", "für €/m², Miete/m² und Rücklagen", True))
    ohne_miete = [u.bezeichnung for u in wohnungen if u.vermietet is not False and u.ist_miete is None]
    if ohne_miete:
        out.append(Fehlend(f"IST-Miete ({', '.join(ohne_miete)})", "laut Mietvertrag – sonst kein Cashflow", True))
    unklar = [u.bezeichnung for u in wohnungen if u.ist_miete is not None and u.mietart == RentType.UNKLAR]
    if unklar:
        out.append(Fehlend(f"Mietart kalt/warm ({', '.join(unklar)})", "Warmmiete enthält Nebenkosten", False))
    ohne_hg = [u.bezeichnung for u in wohnungen if u.hausgeld_nicht_umlagefaehig is None]
    if ohne_hg:
        out.append(
            Fehlend(
                f"Hausgeld nicht umlagefähig ({', '.join(ohne_hg)})",
                "sonst rechnet das Tool mit dem Standardwert je Wohnung",
                False,
            )
        )
    if not p.baujahr:
        out.append(Fehlend("Baujahr", "für AfA, Sanierungsfahrplan und Sachwert", False))
    if not p.adresse or not re.search(r"\d", p.adresse or ""):
        out.append(Fehlend("Adresse mit Hausnummer", "für Mikrolage und Karte", False))
    return out


def plausibilitaet(p: Property) -> list[str]:
    """Auffällige Werte – häufig Tippfehler oder Jahres- statt Monatswerte."""
    out: list[str] = []
    for u in p.wohnungen:
        if u.wohnflaeche and u.wohnflaeche > WOHNFLAECHE_WE_MAX:
            out.append(f"{u.bezeichnung}: {u.wohnflaeche:g} m² Wohnfläche für eine Wohnung – Gesamtfläche eingetragen?")
        if u.wohnflaeche and u.ist_kaltmiete:
            qm = u.ist_kaltmiete / u.wohnflaeche
            if qm < MIETE_QM_MIN:
                out.append(f"{u.bezeichnung}: Miete {fnum(qm)} €/m² sehr niedrig – Tippfehler?")
            elif qm > MIETE_QM_MAX:
                out.append(f"{u.bezeichnung}: Miete {fnum(qm)} €/m² sehr hoch – Jahres- statt Monatsmiete?")
        if u.ist_miete and u.hausgeld_gesamt and u.hausgeld_gesamt > u.ist_miete:
            out.append(f"{u.bezeichnung}: Hausgeld höher als die Miete – Jahreswert oder Gesamt-WEG eingetragen?")
        if (
            u.hausgeld_gesamt is not None
            and u.hausgeld_nicht_umlagefaehig is not None
            and u.hausgeld_nicht_umlagefaehig > u.hausgeld_gesamt
        ):
            out.append(f"{u.bezeichnung}: nicht umlagefähiges Hausgeld größer als das gesamte Hausgeld.")
    if p.kaufpreis and p.wohnflaeche:
        qm = p.kaufpreis / p.wohnflaeche
        if qm < PREIS_QM_MIN or qm > PREIS_QM_MAX:
            out.append(f"Kaufpreis {qm:,.0f} €/m² ungewöhnlich – Kaufpreis und Wohnfläche prüfen.".replace(",", "."))
    if p.plz and not re.fullmatch(r"\d{5}", p.plz):
        out.append(f"PLZ „{p.plz}“ hat nicht 5 Ziffern.")
    return out


def fehlertext(exc: Exception) -> str:
    """Pydantic-Fehler in eine verständliche Zeile je Feld übersetzen."""
    if not isinstance(exc, ValidationError):
        return f"Eingabe konnte nicht übernommen werden: {exc}"
    teile = []
    for e in exc.errors()[:6]:
        loc = [str(x) for x in e["loc"]]
        wo = " → ".join(
            f"Einheit {int(x) + 1}" if x.isdigit() else FELDNAMEN.get(x, x)
            for x in loc
            if x != "units" or len(loc) == 1
        )
        art = e.get("type", "")
        was = {
            "float_parsing": "bitte eine Zahl eintragen",
            "int_parsing": "bitte eine ganze Zahl eintragen",
            "date_from_datetime_parsing": "bitte ein Datum TT.MM.JJJJ eintragen",
            "enum": "bitte einen Wert aus der Liste wählen",
            "missing": "fehlt",
        }.get(art, e.get("msg", ""))
        teile.append(f"{wo}: {was}")
    return "Bitte prüfen – " + "; ".join(teile)
