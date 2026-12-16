"""Exit-Rechnung und ETF-Vergleich (Roadmap #19).

Für jedes mögliche Verkaufsjahr t aus der Jahresprognose (``projection.project``):

- **Verkaufspreis** = Marktwert am Ende von Jahr t (Wertsteigerung der Prognose).
- **Verkaufskosten** = Verkaufspreis × ``verkaufskosten_quote`` (Makler, Notar, Löschung der Grundschuld).
- **Vorfälligkeitsentschädigung** (vereinfacht): Verkauf innerhalb der Zinsbindung und vor Ablauf von 10 Jahren
  (§ 489 Abs. 1 Nr. 2 BGB) kostet Restschuld × (Sollzins − Wiederanlagezins) × verbleibende Jahre, nicht abgezinst.
  Danach kann mit 6 Monaten Frist gekündigt werden – keine Entschädigung.
- **Steuer auf den Veräußerungsgewinn** (§ 23 EStG) nur innerhalb der Spekulationsfrist von 10 Jahren (ein
  Verkauf am Ende von Jahr 10 liegt noch darin, steuerfrei erst ab Jahr 11):
  Gewinn = Verkaufspreis − Verkaufskosten − (Anschaffungskosten − bisherige AfA). Ein Verlust ergibt keine
  Erstattung (nur mit anderen privaten Veräußerungsgewinnen verrechenbar).
- **Nettoerlös** = Verkaufspreis − Verkaufskosten − Restschuld − Vorfälligkeit − Steuer. Er kann **negativ** sein;
  dann muss beim Verkauf Geld nachgeschossen werden.

Kennzahlen: **IRR** (Eigenkapitalrendite p. a.) und **NPV** (Kapitalwert zum Diskontsatz) aus den Zahlungen des
Anlegers: −Eigenkapital heute, Cashflow nach Steuern je Jahr, Nettoerlös im Verkaufsjahr. Real = in heutiger
Kaufkraft (Inflation aus der Konfiguration).

**ETF mit identischen Zahlungsströmen:** Dasselbe Geld fließt in einen ETF. Eigenkapital und jeder negative
Cashflow werden eingezahlt, jeder positive Cashflow wird entnommen. Am Ende Abgeltungsteuer auf den Gewinn
(mit Teilfreistellung für Aktienfonds). Vorabpauschale und Sparerpauschbetrag sind nicht modelliert.

Parameter: ``config/defaults.json → exit``. Keine Steuerberatung.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .config import load_defaults
from .finance import FinanceResult
from .models import Assumptions, Property
from .projection import irr, project
from .tax import gesamtsteuer, zve_schaetzung


def einstellungen() -> dict:
    return load_defaults().get("exit", {})


@dataclass
class Verkauf:
    jahr: int
    verkaufspreis: float
    verkaufskosten: float
    restschuld: float
    vorfaelligkeit: float
    buchwert: float  # Anschaffungskosten − bisherige AfA
    gewinn_steuerlich: float
    steuer: float
    steuerfrei: bool
    nettoerloes: float
    kum_cf_nach: float
    vermoegen: float  # Nettoerlös + kumulierter CF nach Steuern
    irr: float | None
    npv: float
    vermoegen_real: float
    etf_vermoegen: float
    etf_steuer: float
    vorteil_immobilie: float  # vermoegen − ETF (nach Steuern)


@dataclass
class ExitErgebnis:
    verkaeufe: list[Verkauf]
    bestes_jahr: int | None  # höchstes Vermögen nach Steuern
    eigenkapital: float
    annahmen: list[str] = field(default_factory=list)
    hinweise: list[str] = field(default_factory=list)


def entnahme(r: dict) -> float:
    """Zahlung an den Anleger im Jahr: Cashflow nach Steuern abzüglich Sondertilgung (eigenes Geld in die Tilgung)."""
    return float(r.get("entnahme_nach_steuern", r["cf_nach_steuern"]))


def vorfaelligkeit(restschuld: float, sollzins: float, jahr: int, zinsbindung: int, cfg: dict) -> float:
    """Vereinfachte Vorfälligkeitsentschädigung (siehe Moduldoku)."""
    frei_ab = min(zinsbindung, int(cfg.get("kuendigungsrecht_nach_jahren", 10)))
    if jahr >= frei_ab or restschuld <= 0:
        return 0.0
    diff = max(sollzins - float(cfg.get("wiederanlagezins", 0.025)), 0.0)
    return restschuld * diff * (frei_ab - jahr)


def etf_endwert(einzahlungen: list[float], rendite: float, ter: float, steuer: float, teilfreistellung: float):
    """Depot nach len−1 Jahren. einzahlungen[0] = heute, danach je Jahresende (+ Einzahlung, − Entnahme).

    Rückgabe (Endwert nach Steuern, Steuer). Einzahlungen werden am Jahresende gebucht (wie die Cashflows).
    """
    r = (1 + rendite) * (1 - ter) - 1
    depot = 0.0
    for i, e in enumerate(einzahlungen):
        if i > 0:
            depot *= 1 + r
        depot += e
    netto_eingezahlt = sum(einzahlungen)
    gewinn = depot - netto_eingezahlt
    st = max(gewinn, 0.0) * (1 - teilfreistellung) * steuer
    return depot - st, st


def _steuer_auf(gewinn: float, ass: Assumptions) -> float:
    if gewinn <= 0:
        return 0.0
    tp = ass.tax
    zve = zve_schaetzung(tp)
    if tp.methode == "progressiv" and zve is not None:
        return gesamtsteuer(zve + gewinn, tp)["gesamt"] - gesamtsteuer(zve, tp)["gesamt"]
    return gewinn * tp.grenzsteuersatz_vereinfacht


def berechnen(
    prop: Property, ass: Assumptions, fin: FinanceResult, cfg: dict | None = None, zeilen: list[dict] | None = None
) -> ExitErgebnis | None:
    """Verkauf in jedem Jahr der Prognose; ``None``, wenn keine Prognose möglich ist."""
    c = cfg if cfg is not None else einstellungen()
    rows = zeilen if zeilen is not None else project(prop, ass, fin)["zeilen"]
    if not rows or fin.kosten.gesamt is None:
        return None
    vk_quote = float(c.get("verkaufskosten_quote", 0.03))
    frist = int(c.get("spekulationsfrist_jahre", 10))
    diskont = float(c.get("diskontsatz", 0.04))
    inflation = float(c.get("inflation", 0.02))
    etf = c.get("etf", {})
    f = ass.financing
    ek = float(fin.eigenkapital or 0.0)
    # Anschaffungskosten für § 23 EStG: Erwerbskosten + aktivierte Renovierung + Herstellungskosten aus dem
    # Maßnahmenplan (laufend je Jahr). Sofort abgezogener Erhaltungsaufwand zählt nicht – sonst würde er doppelt
    # entlasten (Fehler bis Modell-Version 1.20.0).
    ak = float(fin.kosten.gesamt)
    hinweise: list[str] = []
    if ek <= 0:
        hinweise.append("Kein Eigenkapital eingesetzt – IRR nur definiert, wenn zwischendurch Geld zugeschossen wird.")

    verkaeufe = []
    afa_kum = cf_kum = 0.0
    zahlungen = [-ek]
    for r in rows:
        t = r["jahr"]
        afa_kum += r["afa"]
        ak += float(r.get("aktivierte_kosten", 0.0))
        cf_kum += entnahme(r)
        zahlungen.append(entnahme(r))
        preis = r["wert"]
        kosten = preis * vk_quote
        rest = r["restschuld"]
        vfe = vorfaelligkeit(rest, f.sollzins, t, f.zinsbindung_jahre, c)
        buchwert = ak - afa_kum
        gewinn = preis - kosten - buchwert
        # § 23 Abs. 1 Nr. 1 EStG: steuerpflichtig, wenn zwischen Anschaffung und Veräußerung „nicht mehr als zehn
        # Jahre“ liegen. Verkauf am Ende von Jahr t = genau t Jahre nach dem Kauf → erst ab Jahr frist + 1 steuerfrei.
        frei = t > frist
        steuer = 0.0 if frei else _steuer_auf(gewinn, ass)
        netto = preis - kosten - rest - vfe - steuer
        fluss = [*zahlungen[:-1], zahlungen[-1] + netto]
        npv = sum(z / (1 + diskont) ** i for i, z in enumerate(fluss))
        vermoegen = netto + cf_kum
        # ETF: identische Zahlungen des Anlegers (Einzahlung = −Zahlung an die Immobilie)
        etf_wert, etf_st = etf_endwert(
            [-z for z in zahlungen],
            float(etf.get("rendite_pa", 0.06)),
            float(etf.get("ter", 0.002)),
            float(etf.get("abgeltungsteuer", 0.26375)),
            float(etf.get("teilfreistellung", 0.30)),
        )
        # Vergleich nach Steuern auf derselben Basis: Immobilie = Nettoerlös + entnommene Cashflows; beim ETF sind
        # die Entnahmen schon abgezogen, also kum. CF wieder addieren, damit beide „Vermögen + Entnahmen“ zeigen.
        etf_verm = etf_wert + cf_kum
        verkaeufe.append(
            Verkauf(
                t,
                preis,
                kosten,
                rest,
                vfe,
                buchwert,
                gewinn,
                steuer,
                frei,
                netto,
                cf_kum,
                vermoegen,
                irr(fluss) if any(z < 0 for z in fluss) and any(z > 0 for z in fluss) else None,
                npv,
                vermoegen / (1 + inflation) ** t,
                etf_verm,
                etf_st,
                vermoegen - etf_verm,
            )
        )
    if any(v.nettoerloes < 0 for v in verkaeufe):
        erste = next(v.jahr for v in verkaeufe if v.nettoerloes < 0)
        hinweise.append(
            f"Negativer Nettoerlös (erstmals in Jahr {erste}): Ein Verkauf deckt dann die Schulden nicht – "
            "Geld müsste nachgeschossen werden."
        )
    bestes = max(verkaeufe, key=lambda v: v.vermoegen).jahr if verkaeufe else None
    annahmen = [
        f"Verkaufskosten {vk_quote:.1%} des Preises, Spekulationsfrist {frist} Jahre",
        f"Vorfälligkeit vereinfacht: Wiederanlagezins {float(c.get('wiederanlagezins', 0.025)):.1%}, "
        f"kündbar nach spätestens {int(c.get('kuendigungsrecht_nach_jahren', 10))} Jahren",
        f"Diskontsatz {diskont:.1%}, Inflation {inflation:.1%}",
        f"ETF: {float(etf.get('rendite_pa', 0.06)):.1%} p. a., TER {float(etf.get('ter', 0.002)):.2%}, "
        f"Abgeltungsteuer {float(etf.get('abgeltungsteuer', 0.26375)):.3%} mit "
        f"{float(etf.get('teilfreistellung', 0.30)):.0%} Teilfreistellung",
    ]
    hinweise.append("Vereinfachte Rechnung, keine Steuerberatung; Vorabpauschale und Freibeträge nicht berücksichtigt.")
    return ExitErgebnis(verkaeufe, bestes, ek, annahmen, hinweise)
