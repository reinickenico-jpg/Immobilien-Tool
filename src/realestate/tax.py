"""Steuerliche Vereinfachungsrechnung (keine Steuerberatung).

Enthält den Einkommensteuertarif nach § 32a EStG (Modellstand 2025/2026; 2027 nach geltendem Recht = 2026,
solange die Reform nicht verkündet ist),
Solidaritätszuschlag mit Freigrenze/Milderungszone, Kirchensteuer, AfA,
das steuerliche Ergebnis aus Vermietung und die Steuerwirkung –
vereinfacht (konstanter Grenzsteuersatz) oder progressiv (Differenzrechnung
mit/ohne Vermietung). Alle Werte vor Anwendung amtlich verifizieren.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

from .config import load_defaults
from .finance import FinanceResult
from .models import Property, TaxProfile

# --- Tarifparameter (Modellstand, vor Nutzung prüfen) -----------------------
# Formel: Zone 2: (a*y + b)*y, y=(zvE-GFB)/10000; Zone 3: (c*z + d)*z + e, z=(zvE-Grenze2)/10000;
# Zone 4: 0.42*x - f; Zone 5: 0.45*x - g
TARIFE: dict[int, dict[str, float]] = {
    2025: {
        "gfb": 12096,
        "g2": 17443,
        "g3": 68480,
        "g4": 277825,
        "a": 932.30,
        "b": 1400,
        "c": 176.64,
        "d": 2397,
        "e": 1015.13,
        "f": 10911.92,
        "g": 19246.67,
        "soli_freigrenze": 19950,
    },
    2026: {
        "gfb": 12348,
        "g2": 17799,
        "g3": 69878,
        "g4": 277825,
        "a": 914.51,
        "b": 1400,
        "c": 173.10,
        "d": 2397,
        "e": 1034.87,
        "f": 11135.63,
        "g": 19470.38,
        "soli_freigrenze": 20350,
    },
}


def _fortgeltung() -> dict[int, dict]:
    raw = load_defaults().get("steuer", {}).get("tarif_fortgeltung", {})
    return {int(k): v for k, v in raw.items() if not k.startswith("_")}


def tarifjahre() -> list[int]:
    """Wählbare Tarifjahre: verkündete Tarife plus Jahre, für die der Vorjahrestarif fortgilt."""
    return sorted(set(TARIFE) | set(_fortgeltung()))


def tarif_hinweis(year: int) -> str | None:
    """Hinweis, wenn für das Jahr kein eigener Tarif hinterlegt ist (nie still einen anderen Tarif nehmen)."""
    if year in TARIFE:
        return None
    if f := _fortgeltung().get(year):
        return str(f.get("hinweis") or f"Gerechnet mit dem Tarif {f['gilt']}.")
    ersatz = max(TARIFE) if year > max(TARIFE) else min(TARIFE)
    return f"Für {year} ist kein Tarif hinterlegt – gerechnet mit dem Tarif {ersatz}."


def _tarif(year: int) -> dict[str, float]:
    if year in TARIFE:
        return TARIFE[year]
    if f := _fortgeltung().get(year):
        return TARIFE[int(f["gilt"])]
    return TARIFE[max(TARIFE)] if year > max(TARIFE) else TARIFE[min(TARIFE)]


def einkommensteuer_grundtarif(zve: float, year: int = 2026) -> float:
    t = _tarif(year)
    x = math.floor(max(zve, 0.0))
    if x <= t["gfb"]:
        st = 0.0
    elif x <= t["g2"]:
        y = (x - t["gfb"]) / 10000
        st = (t["a"] * y + t["b"]) * y
    elif x <= t["g3"]:
        z = (x - t["g2"]) / 10000
        st = (t["c"] * z + t["d"]) * z + t["e"]
    elif x <= t["g4"]:
        st = 0.42 * x - t["f"]
    else:
        st = 0.45 * x - t["g"]
    return float(math.floor(st))


def einkommensteuer(zve: float, veranlagung: str = "einzeln", year: int = 2026) -> float:
    if veranlagung == "zusammen":
        return 2 * einkommensteuer_grundtarif(zve / 2, year)
    return einkommensteuer_grundtarif(zve, year)


def solidaritaetszuschlag(est: float, veranlagung: str = "einzeln", year: int = 2026) -> float:
    fg = _tarif(year)["soli_freigrenze"] * (2 if veranlagung == "zusammen" else 1)
    if est <= fg:
        return 0.0
    return min(0.055 * est, 0.119 * (est - fg))


def gesamtsteuer(zve: float, profil: TaxProfile) -> dict[str, float]:
    est = einkommensteuer(zve, profil.veranlagung, profil.tarifjahr)
    soli = solidaritaetszuschlag(est, profil.veranlagung, profil.tarifjahr)
    kist = est * profil.kirchensteuer_satz if profil.kirchensteuerpflichtig else 0.0
    return {"est": est, "soli": soli, "kist": kist, "gesamt": est + soli + kist}


def zve_schaetzung(profil: TaxProfile) -> float | None:
    """Grobe zvE-Schätzung aus Jahresbrutto (Arbeitnehmer, gesetzlich versichert).

    Abzüge: AN-Rentenversicherung 9,3 %, Basis-KV (7,3 % + ½ Ø-Zusatzbeitrag 2,9 %) abzgl. 4 %
    Krankengeldanteil, Pflegeversicherung kinderlos 2,4 %, Werbungskostenpauschale 1.230 €,
    Sonderausgabenpauschbetrag 36 €. Beitragsbemessungsgrenzen vereinfacht (2026: RV 101.400 €,
    KV 69.750 €). Nur Näherung – zvE aus Steuerbescheid hat Vorrang.
    """
    if profil.zve_override is not None:
        return profil.zve_override
    b = profil.jahresbrutto
    if b is None:
        return None
    rv = min(b, 101_400) * 0.093
    kv = min(b, 69_750) * (0.073 + 0.0145) * 0.96 if profil.gesetzlich_versichert else 0.0
    pv = min(b, 69_750) * 0.024 if profil.gesetzlich_versichert else 0.0
    return max(b - rv - kv - pv - 1230 - 36, 0.0)


def grenzsteuersatz(zve: float, profil: TaxProfile, delta: float = 100.0) -> float:
    a = gesamtsteuer(zve, profil)["gesamt"]
    b = gesamtsteuer(zve + delta, profil)["gesamt"]
    return (b - a) / delta


# --- AfA --------------------------------------------------------------------


def afa_satz(baujahr: int | None) -> tuple[float, str]:
    """Reguläre lineare Gebäude-AfA nach Fertigstellungsjahr (§ 7 Abs. 4 EStG, Modellstand)."""
    if baujahr is None:
        return 0.02, "Baujahr unbekannt – 2 % angenommen"
    if baujahr < 1925:
        return 0.025, "Fertigstellung vor 1925: 2,5 %"
    if baujahr <= 2022:
        return 0.02, "Fertigstellung 1925–2022: 2 %"
    return 0.03, "Fertigstellung ab 2023: grundsätzlich 3 %"


@dataclass
class TaxResult:
    afa_satz: float
    afa_hinweis: str
    afa_basis: float | None
    afa_jahr: float | None
    mieteinnahmen: float | None
    zinsen: float | None
    laufende_kosten: float
    verwaltung: float
    leerstandskosten: float
    sonstige: float
    erhaltungsaufwand_sofort: float
    renovierung_aktiviert: float
    grenze_15_prozent: float | None
    steuerergebnis: float | None
    methode: str
    steuersatz_verwendet: float | None
    steuerwirkung_jahr: float | None  # + = Entlastung/Erstattung, - = Mehrsteuer
    cf_nach_steuern_monat: float | None  # laufend: ohne einmaligen Erhaltungsaufwand des Jahres 1
    szenarien: list[dict] = field(default_factory=list)
    steuerwirkung_einmalig: float = 0.0  # Entlastung im Jahr 1 aus sofort abziehbarer Renovierung
    progressiv: dict | None = None
    warnungen: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def tax_effect_progressive(steuerergebnis: float, profil: TaxProfile) -> dict | None:
    zve = zve_schaetzung(profil)
    if zve is None:
        return None
    ohne = gesamtsteuer(zve, profil)
    mit_zve = max(zve + steuerergebnis, 0.0)
    mit = gesamtsteuer(mit_zve, profil)
    verlust_ungenutzt = min(0.0, zve + steuerergebnis)
    return {
        "zve_ohne": zve,
        "zve_mit": mit_zve,
        "steuer_ohne": ohne["gesamt"],
        "steuer_mit": mit["gesamt"],
        "entlastung": ohne["gesamt"] - mit["gesamt"],
        "grenzsteuersatz": grenzsteuersatz(zve, profil),
        "verlust_nicht_sofort_nutzbar": -verlust_ungenutzt,
        "details_ohne": ohne,
        "details_mit": mit,
    }


def tax_analysis(
    prop: Property,
    fin: FinanceResult,
    profil: TaxProfile,
    scenario_rates: tuple[float, ...] = (0.25, 0.30, 0.35, 0.385),
    zinsen_override: float | None = None,
    jahr: int = 1,
) -> TaxResult:
    warn: list[str] = []
    satz, hinweis = afa_satz(prop.baujahr)
    if profil.afa_satz_override is not None:
        satz, hinweis = profil.afa_satz_override, "AfA-Satz manuell gesetzt"
    if prop.denkmal:
        warn.append(
            "Denkmal: Sonder-AfA (§§ 7i, 11b EStG) nur mit Bescheinigung für begünstigte Maßnahmen – "
            "Denkmalschutz allein begründet keine Sonder-AfA."
        )
    K = fin.kosten.gesamt
    inventar = prop.inventar_kaufpreis or 0.0
    afa_basis = profil.gebaeudeanteil * (K - inventar) if K is not None else None

    # Anschaffungsnahe Herstellungskosten (§ 6 Abs. 1 Nr. 1a EStG): > 15 % netto der Gebäude-AK in 3 Jahren
    reno = fin.renovierung
    grenze = afa_basis * 0.15 * 1.19 if afa_basis is not None else None  # Bruttovergleich (Renovierung inkl. USt)
    sofort = aktiviert = 0.0
    if reno > 0 and grenze is not None:
        if reno > grenze:
            aktiviert = reno
            warn.append(
                f"Renovierung ({reno:,.0f} €) über 15-%-Grenze ({grenze:,.0f} € brutto) – "
                "anschaffungsnahe Herstellungskosten, Aktivierung über AfA."
            )
        else:
            sofort = reno if jahr == 1 else 0.0
            warn.append(
                "Renovierung unter 15-%-Grenze – im Modell als sofort abziehbarer Erhaltungsaufwand im Jahr 1. "
                "Grenze gilt kumuliert für 3 Jahre nach Erwerb; Einzelfall prüfen."
            )
    afa_jahr = (afa_basis + aktiviert) * satz if afa_basis is not None else None

    R = fin.miete.R
    einnahmen = R * 12 if R is not None else None  # pauschale Mietausfallreserve ist KEIN Abzug
    zinsen = zinsen_override if zinsen_override is not None else fin.zinsen_jahr1
    b = fin.betrieb
    laufend = (b.H - b.W) * 12
    verwaltung = b.M * 12
    leer = b.U * 12
    sonst = b.S * 12
    if fin.miete.leere_wohnungen:
        warn.append("Leerstand: Werbungskostenabzug setzt nachweisbare Vermietungsabsicht voraus.")
    if not b.W_bekannt:
        warn.append("Aufteilung Hausgeld laufend/Rücklage teilweise illustrativ (50/50).")

    ergebnis = None
    if einnahmen is not None and zinsen is not None and afa_jahr is not None:
        ergebnis = einnahmen - zinsen - afa_jahr - laufend - verwaltung - leer - sonst - sofort

    satz_vereinfacht = profil.grenzsteuersatz_vereinfacht
    wirkung = None
    prog = None
    used = None
    if ergebnis is not None:
        prog = tax_effect_progressive(ergebnis, profil)
        if profil.methode == "progressiv" and prog is not None:
            wirkung = prog["entlastung"]
            used = (wirkung / -ergebnis) if abs(ergebnis) > 1e-9 else prog["grenzsteuersatz"]
        else:
            wirkung = -ergebnis * satz_vereinfacht
            used = satz_vereinfacht
        if ergebnis < 0 and prog is not None and prog["verlust_nicht_sofort_nutzbar"] > 0:
            warn.append("Verlust übersteigt das zvE – Teil nur über Verlustvortrag/-rücktrag nutzbar (nicht sofort).")
        if ergebnis < -20000:
            warn.append(
                "Hoher Verlust: konstanter Grenzsteuersatz überschätzt die Entlastung – progressive Rechnung beachten."
            )

    # Der Monats-Cashflow nach Steuern zeigt die laufende Wirkung. Sofort abziehbarer Erhaltungsaufwand wirkt nur
    # einmal (Jahr 1) und wird getrennt ausgewiesen – sonst sähe ein Objekt mit Reparatur monatlich besser aus.
    laufend_wirkung = wirkung
    einmalig = 0.0
    if sofort and wirkung is not None:
        laufend_wirkung = tax_analysis(prop, fin, profil, (), zinsen_override, jahr=2).steuerwirkung_jahr
        if laufend_wirkung is not None:
            einmalig = wirkung - laufend_wirkung
            warn.append(
                f"Einmalige Steuerwirkung im Jahr 1 aus Erhaltungsaufwand: {einmalig:,.0f} € – nicht im monatlichen "
                "Cashflow nach Steuern enthalten.".replace(",", ".")
            )
    cf_vor = fin.cf_vor_steuern_monat
    cf_nach = cf_vor + laufend_wirkung / 12 if cf_vor is not None and laufend_wirkung is not None else None
    szen = []
    if ergebnis is not None:
        for r in sorted(set(scenario_rates)):
            w = -ergebnis * r
            w_laufend = -(ergebnis + sofort) * r  # Monatswert ohne einmaligen Erhaltungsaufwand (wie oben)
            szen.append(
                {
                    "steuersatz": r,
                    "steuerwirkung_jahr": w,
                    "cf_nach_monat": cf_vor + w_laufend / 12 if cf_vor is not None else None,
                }
            )
    warn.append(
        "Steuererstattung fließt i. d. R. jährlich mit der Veranlagung (oder via Lohnsteuer-Freibetrag) – "
        "keine garantierte monatliche Einzahlung."
    )
    return TaxResult(
        afa_satz=satz,
        afa_hinweis=hinweis,
        afa_basis=afa_basis,
        afa_jahr=afa_jahr,
        mieteinnahmen=einnahmen,
        zinsen=zinsen,
        laufende_kosten=laufend,
        verwaltung=verwaltung,
        leerstandskosten=leer,
        sonstige=sonst,
        erhaltungsaufwand_sofort=sofort,
        renovierung_aktiviert=aktiviert,
        grenze_15_prozent=grenze,
        steuerergebnis=ergebnis,
        methode=profil.methode,
        steuersatz_verwendet=used,
        steuerwirkung_jahr=wirkung,
        cf_nach_steuern_monat=cf_nach,
        szenarien=szen,
        steuerwirkung_einmalig=einmalig,
        progressiv=prog,
        warnungen=warn,
    )
