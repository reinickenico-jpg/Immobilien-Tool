"""Haushaltsrechnung und Vermögensaufstellung für das Bankgespräch (nur lokal gespeichert)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from .config import load_defaults

BEREICHE = ("einnahmen", "ausgaben", "aktiva", "passiva")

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


def _summe(werte: dict[str, float | None]) -> float | None:
    """Summe der eingetragenen Beträge; ganz ohne Eintrag ``None`` (nie still 0)."""
    zahlen = [v for v in werte.values() if v is not None]
    return float(sum(zahlen)) if zahlen else None


def summarize(einnahmen: dict[str, float | None], ausgaben: dict[str, float | None]) -> dict[str, float | None]:
    e, a = _summe(einnahmen), _summe(ausgaben)
    if e is None and a is None:  # Haushaltsrechnung nicht ausgefüllt
        return dict.fromkeys(
            (
                "einnahmen_monat",
                "ausgaben_monat",
                "ueberschuss_monat",
                "einnahmen_jahr",
                "ausgaben_jahr",
                "ueberschuss_jahr",
            )
        )
    e, a = e or 0.0, a or 0.0  # ein Bereich ausgefüllt, der andere leer = keine Posten
    return {
        "einnahmen_monat": e,
        "ausgaben_monat": a,
        "ueberschuss_monat": e - a,
        "einnahmen_jahr": e * 12,
        "ausgaben_jahr": a * 12,
        "ueberschuss_jahr": (e - a) * 12,
    }


def net_worth(
    aktiva: dict[str, float | None], passiva: dict[str, float | None], verpfaendet: Iterable[str] = ()
) -> dict[str, float | None]:
    """Nettovermögen; ``verpfaendet`` = Positionen, die schon als Sicherheit dienen (z. B. für ein anderes Darlehen).

    Banken zählen verpfändete Werte nicht als freie Sicherheit – deshalb zusätzlich ``aktiva_frei``."""
    a, p = _summe(aktiva), _summe(passiva)
    if a is None and p is None:  # Vermögensaufstellung nicht ausgefüllt
        return dict.fromkeys(("aktiva", "passiva", "nettovermoegen", "aktiva_verpfaendet", "aktiva_frei"))
    a, p = a or 0.0, p or 0.0
    gebunden = float(sum(aktiva.get(k) or 0 for k in set(verpfaendet)))
    return {
        "aktiva": a,
        "passiva": p,
        "nettovermoegen": a - p,
        "aktiva_verpfaendet": gebunden,
        "aktiva_frei": a - gebunden,
    }


@dataclass
class Stand:
    stichtag: date | None
    alter_tage: int | None
    veraltet: bool
    hinweis: str


def stichtag_pruefen(stichtag: str | None, heute: date | None = None) -> Stand:
    """Wie aktuell ist die Aufstellung? Banken wollen eine aktuelle Vermögensaufstellung mit Stichtag."""
    max_alter = int(load_defaults().get("bank", {}).get("vermoegen_max_alter_tage", 90))
    heute = heute or date.today()
    try:
        tag = date.fromisoformat(stichtag) if stichtag else None
    except ValueError:
        tag = None
    if tag is None:
        return Stand(None, None, True, "Kein Stichtag eingetragen – Banken verlangen eine datierte Aufstellung.")
    alter = (heute - tag).days
    if alter > max_alter:
        return Stand(
            tag, alter, True, f"Stichtag {tag:%d.%m.%Y} ist {alter} Tage alt – vor dem Bankgespräch aktualisieren."
        )
    return Stand(tag, alter, False, f"Stand {tag:%d.%m.%Y}")


def als_zeilen(data: dict, bereich: str, positionen: list[str]) -> list[dict]:
    """Gespeicherte Werte eines Bereichs als Tabellenzeilen (Position, Betrag, Kommentar, ggf. verpfändet)."""
    kommentare = (data.get("kommentare") or {}).get(bereich, {})
    verpfaendet = set(data.get("verpfaendet") or [])
    werte = data.get(bereich) or {}
    zeilen = []
    for k in positionen:
        z = {"position": k, "betrag": werte.get(k), "kommentar": kommentare.get(k) or ""}
        if bereich == "aktiva":
            z["verpfaendet"] = k in verpfaendet
        zeilen.append(z)
    return zeilen


def aus_zeilen(data: dict, bereich: str, zeilen: list[dict]) -> dict:
    """Tabellenzeilen zurück in die gespeicherte Struktur (abwärtskompatibel: ``bereich`` bleibt {Position: Betrag})."""
    neu = {**data}
    # Leere Positionen weglassen statt null speichern: ältere Versionen lesen fehlende Schlüssel als 0, an null
    # (float(None)) scheiterten sie – so bleibt die Rücknahme auf eine alte Version möglich.
    neu[bereich] = {z["position"]: b for z in zeilen if (b := _betrag(z.get("betrag"))) is not None}
    kommentare = {**(neu.get("kommentare") or {})}
    kommentare[bereich] = {z["position"]: str(z["kommentar"]).strip() for z in zeilen if _text(z.get("kommentar"))}
    neu["kommentare"] = kommentare
    if bereich == "aktiva":
        neu["verpfaendet"] = [z["position"] for z in zeilen if z.get("verpfaendet") is True]
    return neu


def _betrag(v: object) -> float | None:
    # Leere Zelle bleibt leer (None, auch NaN aus der Tabelle) – fehlende Werte nie still als 0.
    return None if v is None or v != v else float(v)  # type: ignore[arg-type]


def _text(v: object) -> bool:
    return isinstance(v, str) and bool(v.strip())
