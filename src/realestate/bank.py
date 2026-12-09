"""Bank-Sicht und Finanzierbarkeit (Roadmap #12) – Modellrechnung, keine Kreditzusage.

- **LTV** = Darlehen ÷ Marktwert (ohne eigene Angabe: Kaufpreis als Näherung, gekennzeichnet)
- **Beleihungsauslauf** = Darlehen ÷ Beleihungswert (Abnahme #12: 111.000 ÷ 80.000 = 138,75 %)
- **Beleihungswert** (falls nicht von der Bank genannt) als vorsichtige Schätzung: das Minimum aus
  Marktwert × (1 − Sicherheitsabschlag) und einem vereinfachten Ertragswert
  (Jahreskaltmiete × (1 − Bewirtschaftungskostenquote) ÷ Kapitalisierungszins).
- **Haushaltsrechnung nach Kauf:** Banken setzen Mieteinnahmen nur anteilig an (Mietansatz, z. B. 75 %).
- **Anschlussfinanzierung:** Restschuld nach Zinsbindung, Auslauf zu diesem Zeitpunkt und Rate beim Stresszins.

Alle Faustwerte stehen in ``config/defaults.json → bank``. Jede Bank rechnet anders; verbindlich ist nur ihr
Angebot.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .config import load_defaults
from .finance import FinanceResult, annuity_payment, safe_div
from .models import Assumptions, Property


def _cfg() -> dict:
    return load_defaults().get("bank", {})


@dataclass
class BankSicht:
    marktwert: float | None
    marktwert_quelle: str
    beleihungswert: float | None
    beleihungswert_quelle: str
    beleihungswert_sachwert: float | None
    beleihungswert_ertragswert: float | None
    darlehen: float | None
    ltv: float | None
    beleihungsauslauf: float | None
    blankoanteil: float | None  # Darlehensteil über dem Beleihungswert
    ampel: str  # "gruen" | "gelb" | "rot" | "grau"
    miete_bankansatz_monat: float | None
    haushalt_vorher: float | None
    haushalt_nachher: float | None
    gesamtverschuldung: float | None
    nettovermoegen_nachher: float | None
    restschuld_zinsbindung: float | None
    auslauf_anschluss: float | None
    rate_anschluss_stress: float | None
    hinweise: list[str] = field(default_factory=list)


def beleihungsauslauf(darlehen: float | None, beleihungswert: float | None) -> float | None:
    return safe_div(darlehen, beleihungswert)


def beleihungswert_schaetzen(
    marktwert: float | None, jahreskaltmiete: float | None
) -> tuple[float | None, float | None, float | None]:
    """(Schätzung, Sachwert-Ansatz, Ertragswert-Ansatz); die Schätzung ist das Minimum der vorhandenen Ansätze."""
    c = _cfg()
    sach = marktwert * (1 - c.get("sicherheitsabschlag", 0.15)) if marktwert else None
    ertrag = None
    if jahreskaltmiete:
        kap = c.get("kapitalisierungszins", 0.05)
        ertrag = jahreskaltmiete * (1 - c.get("bewirtschaftungskosten_quote", 0.25)) / kap if kap > 0 else None
    werte = [w for w in (sach, ertrag) if w]
    return (min(werte) if werte else None), sach, ertrag


def bank_sicht(
    prop: Property,
    fin: FinanceResult,
    ass: Assumptions,
    marktwert: float | None = None,
    beleihungswert: float | None = None,
    haushalt_ueberschuss_monat: float | None = None,
    bestehende_verbindlichkeiten: float | None = None,
    vermoegen_aktiva: float | None = None,
) -> BankSicht:
    c = _cfg()
    hinweise: list[str] = ["Modellrechnung – keine Kreditzusage. Maßgeblich sind Wertermittlung und Angebot der Bank."]
    mw: float | None
    bw: float | None
    if marktwert:
        mw, mw_q = marktwert, "eigene Angabe/Gutachten"
    else:
        mw, mw_q = prop.kaufpreis, "Kaufpreis als Näherung"
        if mw:
            hinweise.append("Marktwert nicht angegeben – Kaufpreis als Näherung verwendet.")
    R = fin.miete.R
    schaetz, sach, ertrag = beleihungswert_schaetzen(mw, R * 12 if R else None)
    if beleihungswert:
        bw, bw_q = beleihungswert, "Angabe der Bank"
    else:
        bw, bw_q = schaetz, "Schätzung (Minimum aus Sachwert- und Ertragswertansatz)"
        if bw:
            hinweise.append("Beleihungswert geschätzt – Banken ermitteln ihn nach eigener Bewertung (BelWertV).")
    L = (fin.darlehen or 0) + (fin.darlehen2 or 0) if fin.darlehen is not None else None
    ltv = safe_div(L, mw)
    auslauf = beleihungsauslauf(L, bw)
    blanko = max(L - bw, 0.0) if L is not None and bw else None
    if auslauf is None:
        ampel = "grau"
    elif auslauf <= c.get("auslauf_gruen", 0.8):
        ampel = "gruen"
    elif auslauf <= c.get("auslauf_gelb", 1.0):
        ampel = "gelb"
    else:
        ampel = "rot"
        hinweise.append(
            f"Beleihungsauslauf über 100 %: {blanko:,.0f} € ohne Deckung (Blankoanteil) – Zinsaufschlag "
            "oder Eigenkapital/Zusatzsicherheit wahrscheinlich.".replace(",", ".")
        )

    ansatz = c.get("mietansatz_haushalt", 0.75)
    miete_bank = R * ansatz if R is not None else None
    vorher = haushalt_ueberschuss_monat
    nachher = None
    if vorher is not None and miete_bank is not None and fin.rate is not None:
        b = fin.betrieb
        nachher = vorher + miete_bank - fin.rate - b.H - b.M - b.S
    elif vorher is None:
        hinweise.append("Haushaltsrechnung fehlt (Seite Bankgespräch) – Kapitaldienstfähigkeit nicht prüfbar.")
    if nachher is not None and nachher < 0:
        hinweise.append("Haushaltsüberschuss nach Kauf negativ – Banken lehnen dann in der Regel ab.")

    gesamt = (bestehende_verbindlichkeiten or 0) + (L or 0) if L is not None else None
    netto = None
    if vermoegen_aktiva is not None and gesamt is not None and mw:
        netto = vermoegen_aktiva + mw - gesamt

    f = ass.financing
    rest = fin.restschuld_zinsbindung
    auslauf_anschluss = beleihungsauslauf(rest, bw)
    rate_stress = annuity_payment(rest, f.anschlusszins, f.anschluss_tilgung) if rest else None
    return BankSicht(
        marktwert=mw,
        marktwert_quelle=mw_q,
        beleihungswert=bw,
        beleihungswert_quelle=bw_q,
        beleihungswert_sachwert=sach,
        beleihungswert_ertragswert=ertrag,
        darlehen=L,
        ltv=ltv,
        beleihungsauslauf=auslauf,
        blankoanteil=blanko,
        ampel=ampel,
        miete_bankansatz_monat=miete_bank,
        haushalt_vorher=vorher,
        haushalt_nachher=nachher,
        gesamtverschuldung=gesamt,
        nettovermoegen_nachher=netto,
        restschuld_zinsbindung=rest,
        auslauf_anschluss=auslauf_anschluss,
        rate_anschluss_stress=rate_stress,
        hinweise=hinweise,
    )
