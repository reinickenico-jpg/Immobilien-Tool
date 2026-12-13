"""Nächster Schritt je Objekt: welche offene Angabe verändert die Rechnung am stärksten?

Keine neuen Formeln: Für jede offene Angabe (fehlt / angenommen laut ``datenqualitaet``) rechnet der vorhandene
Rechenkern das Objekt mit einer plausiblen Bandbreite dieser einen Angabe durch (Bandbreiten in
``config/defaults.json → naechster_schritt``). Die Spanne des Cashflows zeigt, wie viel die Klärung wert ist.
Angaben, ohne die gar nicht gerechnet werden kann, stehen immer zuerst. Angaben, die nur Risiko oder Bewertung
betreffen (z. B. Grundbuch, Energieausweis), folgen danach – ohne Euro-Betrag, weil sie den Cashflow nicht ändern."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from . import datenqualitaet as dq
from .config import load_defaults
from .finance import analyze
from .models import Assumptions, Property
from .tax import tax_analysis

BLOCKIERT, CASHFLOW, STEUER, RISIKO, GERING = "blockiert", "Cashflow", "Steuer", "Risiko/Bewertung", "kaum Wirkung"
ART_REIHENFOLGE = {BLOCKIERT: 0, CASHFLOW: 1, STEUER: 1, RISIKO: 2, GERING: 3}

# Felder, ohne die kein Cashflow entsteht (Rechenkern liefert dann None statt 0)
BLOCKIEREND = ("kaufpreis", "bundesland", "provision", "mieten")


@dataclass
class Schritt:
    feld: str
    bezeichnung: str
    art: str
    wirkung: float | None  # Spanne in €/Monat (Cashflow vor bzw. nach Steuern), None = ohne Euro-Wirkung
    text: str
    kritisch: bool


def _cfg() -> dict:
    return load_defaults().get("naechster_schritt", {})


def _cf(prop: Property, ass: Assumptions, nach_steuern: bool) -> float | None:
    fin = analyze(prop, ass)
    if not nach_steuern:
        return fin.cf_vor_steuern_monat
    return tax_analysis(prop, fin, ass.tax).cf_nach_steuern_monat


def _spanne(varianten: list[tuple[Property, Assumptions]], nach_steuern: bool) -> float | None:
    werte = [v for p, a in varianten if (v := _cf(p, a, nach_steuern)) is not None]
    return max(werte) - min(werte) if len(werte) >= 2 else None


def _kopie(prop: Property, ass: Assumptions) -> tuple[Property, Assumptions]:
    return prop.model_copy(deep=True), ass.model_copy(deep=True)


def _varianten(prop: Property, ass: Assumptions) -> dict[str, tuple[str, Callable[[], list]]]:
    """Feld → (Art, Erzeuger der Varianten). Jede Variante ändert genau eine Angabe."""
    c = _cfg()

    def provision() -> list:
        out = []
        for quote in (0.0, float(c.get("provision_max", 0.0714))):
            p, a = _kopie(prop, ass)
            p.provisionsfrei, p.provision_quote, p.provision_fest = quote == 0, quote or None, None
            out.append((p, a))
        return out

    def mieten() -> list:
        band = float(c.get("miete_band", 0.10))
        out = []
        for f in (1 - band, 1 + band):
            p, a = _kopie(prop, ass)
            for u in p.wohnungen:
                if u.ist_miete is not None:
                    u.ist_miete *= f
            out.append((p, a))
        return out

    def hausgeld() -> list:
        out = []
        for betrag in c.get("hausgeld_je_we", [40, 150]):
            p, a = _kopie(prop, ass)
            a.operating.hausgeld_default_je_we = float(betrag)  # gilt nur für Wohnungen ohne Angabe
            out.append((p, a))
        return out

    def zufuehrung() -> list:
        out = []
        for anteil in (0.0, 1.0):  # gar keine bzw. das gesamte nicht umlagefähige Hausgeld ist Rücklage
            p, a = _kopie(prop, ass)
            for u in p.wohnungen:
                if u.weg_zufuehrung is None and u.hausgeld_nicht_umlagefaehig is not None:
                    u.weg_zufuehrung = u.hausgeld_nicht_umlagefaehig * anteil
            out.append((p, a))
        return out

    def baujahr() -> list:
        out = []
        for jahr in c.get("baujahr_varianten", [1920, 2000, 2024]):
            p, a = _kopie(prop, ass)
            p.baujahr = int(jahr)
            out.append((p, a))
        return out

    return {
        "provision": (CASHFLOW, provision),
        "mieten": (CASHFLOW, mieten),
        "hausgeld": (CASHFLOW, hausgeld),
        "weg_zufuehrung": (STEUER, zufuehrung),
        "baujahr": (STEUER, baujahr),
    }


def _eur(x: float) -> str:
    return f"{x:,.0f} €".replace(",", ".")


def naechste_schritte(prop: Property, ass: Assumptions, kennzahlen: dict | None = None) -> list[Schritt]:
    """Offene Angaben, sortiert nach Wirkung: erst blockierende, dann größte Cashflow-Spanne, dann Risiko-Angaben.

    ``kennzahlen``: aus Unterlagen gelesene Werte; was dort belegt ist, gilt nicht mehr als offen."""
    fin = analyze(prop, ass)
    q = dq.bewerten(prop, fin, kennzahlen)
    offen = [f for f in q.felder if f.status != dq.BELEGT]
    ohne_cf = fin.cf_vor_steuern_monat is None
    basis_p, basis_a = _kopie(prop, ass)
    if prop.provision_quote is None and prop.provision_fest is None and not prop.provisionsfrei:
        # damit die übrigen Angaben trotz unbekannter Provision bewertet werden können (nur für die Spanne)
        basis_a.operating.provision_quote_szenario = float(_cfg().get("provision_max", 0.0714)) / 2
    erzeuger = _varianten(basis_p, basis_a)
    erzeuger["provision"] = _varianten(prop, ass)["provision"]
    out: list[Schritt] = []
    for f in offen:
        if ohne_cf and f.schluessel in BLOCKIEREND and f.status in (dq.FEHLT, dq.WIDERSPRUCH):
            out.append(
                Schritt(
                    f.schluessel,
                    f.bezeichnung,
                    BLOCKIERT,
                    None,
                    f"{f.bezeichnung} klären – ohne diese Angabe rechnet das Tool keinen Cashflow.",
                    f.kritisch,
                )
            )
            continue
        if f.schluessel in erzeuger:
            art, fn = erzeuger[f.schluessel]
            w = _spanne(fn(), nach_steuern=art == STEUER)
            if w is not None and w >= float(_cfg().get("mindestwirkung_monat", 5)):
                bezug = "Cashflow nach Steuern" if art == STEUER else "Cashflow"
                out.append(
                    Schritt(
                        f.schluessel,
                        f.bezeichnung,
                        art,
                        w,
                        f"{f.bezeichnung} klären – je nach tatsächlichem Wert "
                        f"ändert sich der {bezug} um bis zu {_eur(w)} im Monat.",
                        f.kritisch,
                    )
                )
                continue
            out.append(
                Schritt(
                    f.schluessel,
                    f.bezeichnung,
                    GERING,
                    w,
                    f"{f.bezeichnung}: wirkt sich bei diesem Objekt kaum auf Cashflow oder Steuer aus.",
                    f.kritisch,
                )
            )
            continue
        out.append(
            Schritt(
                f.schluessel,
                f.bezeichnung,
                RISIKO,
                None,
                f"{f.bezeichnung}: {f.detail} – wichtig für Risiko und Bewertung, ändert den Cashflow aber kaum.",
                f.kritisch,
            )
        )
    out.sort(key=lambda s: (ART_REIHENFOLGE[s.art], -(s.wirkung or 0), not s.kritisch))
    return out
