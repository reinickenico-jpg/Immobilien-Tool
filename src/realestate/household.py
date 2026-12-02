"""Haushaltsrechnung und Vermögensaufstellung für das Bankgespräch (nur lokal gespeichert)."""

from __future__ import annotations

EINNAHMEN = [
    "Lohn / Gehalt (netto) I",
    "Lohn / Gehalt (netto) II",
    "Einkünfte aus selbstständiger Arbeit",
    "Rente / Pension",
    "Zinsen / Dividenden",
    "Miet- / Pachteinnahmen (netto kalt)",
    "Staatliche Leistungen",
    "Sonstige Einkünfte",
]
AUSGABEN = [
    "Wohnen inkl. Nebenkosten",
    "Nahrungs- und Genussmittel",
    "Anschaffungen / Bekleidung",
    "Freizeit, Kultur und Hobby",
    "Urlaub",
    "Mobilität",
    "Kommunikation",
    "Spenden",
    "Laufende Sparverträge",
    "Beiträge zur Altersvorsorge",
    "Private Versicherungen",
    "Vermietete Immobilien: Bewirtschaftung",
    "Vermietete Immobilien: Kapitaldienst",
    "Unterhaltszahlungen",
    "Sonstiges",
]
AKTIVA = [
    "Girokonten",
    "Tagesgeld / Festgeld",
    "Wertpapierdepot",
    "Bausparguthaben",
    "Lebens-/Rentenversicherung (Rückkaufswert)",
    "Selbstgenutzte Immobilie (Verkehrswert)",
    "Vermietete Immobilien (Verkehrswert)",
    "Sonstiges Vermögen",
]
PASSIVA = ["Immobiliendarlehen (Restschuld)", "Ratenkredite", "Dispo / Kreditkarten", "Sonstige Verbindlichkeiten"]


def summarize(einnahmen: dict[str, float], ausgaben: dict[str, float]) -> dict[str, float]:
    e = sum(v or 0 for v in einnahmen.values())
    a = sum(v or 0 for v in ausgaben.values())
    return {
        "einnahmen_monat": e,
        "ausgaben_monat": a,
        "ueberschuss_monat": e - a,
        "einnahmen_jahr": e * 12,
        "ausgaben_jahr": a * 12,
        "ueberschuss_jahr": (e - a) * 12,
    }


def net_worth(aktiva: dict[str, float], passiva: dict[str, float]) -> dict[str, float]:
    a = sum(v or 0 for v in aktiva.values())
    p = sum(v or 0 for v in passiva.values())
    return {"aktiva": a, "passiva": p, "nettovermoegen": a - p}
