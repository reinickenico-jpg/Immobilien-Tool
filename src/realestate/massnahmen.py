"""Maßnahmenplan: geplante Sanierungen und Modernisierungen mit Wirkung auf Cashflow, Steuer, Wert und Rendite.

Je Maßnahme: Kosten (heutige Preise), Jahr, Priorität, Mietsteigerung, Einsparung beim Eigentümer und
steuerliche Einordnung. Gerechnet wird so:

- **Kosten** = Schätzung × (1 + Kostenpuffer) × (1 + Kostensteigerung)^(Jahr − 1), bezahlt aus Eigenmitteln im
  Maßnahmenjahr (mindert den Cashflow dieses Jahres).
- **Mietsteigerung und Einsparung** wirken ab dem Folgejahr und steigen wie Miete bzw. Kosten der Prognose.
- **Steuer:** Erhaltungsaufwand ist im Maßnahmenjahr sofort abziehbar, Herstellungskosten laufen über die AfA
  (vereinfacht ab dem Maßnahmenjahr mit vollem Jahresbetrag) und erhöhen den Objektwert um die Kosten.
  Übersteigt der Erhaltungsaufwand der ersten drei Jahre (samt sofortiger Renovierung) 15 % der Gebäude-AK
  netto, gilt er als anschaffungsnahe Herstellungskosten (§ 6 Abs. 1 Nr. 1a EStG).

Alles sind Schätzungen; Angebote und die steuerliche Beratung haben Vorrang. Konfiguration:
``config/defaults.json → massnahmen``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .config import load_defaults
from .formatting import eur, pct
from .models import Investitionsmassnahme

ERHALTUNG, HERSTELLUNG = "erhaltung", "herstellung"
STEUERARTEN = (ERHALTUNG, HERSTELLUNG)


def cfg() -> dict:
    return load_defaults().get("massnahmen", {})


def prioritaeten() -> list[str]:
    return list(cfg().get("prioritaeten", ["hoch", "mittel", "niedrig"]))


def kosten_mit_puffer(m: Investitionsmassnahme, puffer: float) -> float | None:
    """Heutige Kosten inklusive Puffer – None, wenn keine Kosten angegeben sind (nie still 0 €)."""
    return None if m.kosten is None else m.kosten * (1 + puffer)


def kosten_im_jahr(m: Investitionsmassnahme, puffer: float, kostensteigerung: float) -> float | None:
    k = kosten_mit_puffer(m, puffer)
    return None if k is None else k * (1 + kostensteigerung) ** (m.jahr - 1)


def jaehrlicher_ertrag(m: Investitionsmassnahme) -> float:
    """Mehrmiete + Einsparung pro Jahr zu heutigen Preisen."""
    return m.mietsteigerung_monat * 12 + m.einsparung_jahr


@dataclass
class Jahreswirkung:
    kosten: float = 0.0  # inflationiert, inkl. Puffer
    sofort_abziehbar: float = 0.0
    herstellung: float = 0.0
    mietplus_monat: float = 0.0  # neu ab dem Folgejahr, heutige Miete
    einsparung_jahr: float = 0.0  # neu ab dem Folgejahr, heutige Preise


@dataclass
class Plan:
    jahre: dict[int, Jahreswirkung]
    anschaffungsnah: bool  # Erhaltungsaufwand der ersten Jahre wird zu Herstellungskosten
    hinweise: list[str] = field(default_factory=list)

    def im_jahr(self, jahr: int) -> Jahreswirkung:
        return self.jahre.get(jahr, Jahreswirkung())

    def mietplus_bis(self, jahr: int) -> float:
        """Mehrmiete (€/Monat, heutige Miete) aus allen Maßnahmen vor diesem Jahr."""
        return sum(w.mietplus_monat for j, w in self.jahre.items() if j < jahr)

    def einsparung_bis(self, jahr: int) -> float:
        return sum(w.einsparung_jahr for j, w in self.jahre.items() if j < jahr)


def plan(
    massnahmen: list[Investitionsmassnahme],
    puffer: float,
    kostensteigerung: float,
    jahre: int,
    grenze_anschaffungsnah: float,
    reno_sofort_abziehbar: float = 0.0,
) -> Plan:
    """Wirkung je Prognosejahr. ``grenze_anschaffungsnah`` = 15 % der Gebäude-AK brutto (wie in der Prognose)."""
    c = cfg()
    hinweise: list[str] = []
    n_nah = int(c.get("anschaffungsnah_jahre", 3))
    quote = float(c.get("modernisierungsumlage_quote", 0.08))
    erhaltung_frueh = reno_sofort_abziehbar + sum(
        kosten_im_jahr(m, puffer, kostensteigerung) or 0.0
        for m in massnahmen
        if m.steuer == ERHALTUNG and m.jahr <= n_nah
    )
    nah = any(m.steuer == ERHALTUNG and m.jahr <= n_nah and m.kosten for m in massnahmen) and (
        erhaltung_frueh > grenze_anschaffungsnah
    )
    if nah:
        hinweise.append(
            f"Erhaltungsaufwand in den ersten {n_nah} Jahren ({eur(erhaltung_frueh, 0)} inkl. sofortiger Renovierung) "
            f"liegt über 15 % der Gebäude-AK ({eur(grenze_anschaffungsnah, 0)}): als anschaffungsnahe "
            "Herstellungskosten über die AfA gerechnet (§ 6 Abs. 1 Nr. 1a EStG)."
        )
    out: dict[int, Jahreswirkung] = {}
    for m in massnahmen:
        if m.jahr > jahre:
            hinweise.append(f"„{m.name}“ liegt in Jahr {m.jahr} – nach dem Ende der Prognose, nicht gerechnet.")
            continue
        w = out.setdefault(m.jahr, Jahreswirkung())
        k = kosten_im_jahr(m, puffer, kostensteigerung)
        if k is None:
            hinweise.append(f"„{m.name}“: Kosten fehlen – Maßnahme ohne Kosten gerechnet, bitte schätzen.")
        else:
            w.kosten += k
            if m.steuer == HERSTELLUNG or (nah and m.jahr <= n_nah):
                w.herstellung += k
            else:
                w.sofort_abziehbar += k
            if m.mietsteigerung_monat * 12 > quote * (kosten_mit_puffer(m, puffer) or 0.0):
                hinweise.append(
                    f"„{m.name}“: Mietsteigerung über {quote:.0%} der Kosten pro Jahr – mehr als die "
                    "Modernisierungsumlage (§ 559 BGB) erlaubt; nur mit Mieterhöhung nach § 558 BGB oder "
                    "Neuvermietung erreichbar."
                )
        w.mietplus_monat += m.mietsteigerung_monat
        w.einsparung_jahr += m.einsparung_jahr
    if out:
        hinweise.append(
            "Maßnahmen werden aus Eigenmitteln im jeweiligen Jahr bezahlt; Kosten sind Schätzungen inkl. "
            f"{pct(puffer, 0)} Puffer – Angebote einholen."
        )
    return Plan(out, nah, hinweise)


@dataclass
class Zeile:
    name: str
    jahr: int
    prioritaet: str
    steuer: str
    kosten_heute: float | None
    kosten_mit_puffer: float | None
    kosten_im_jahr: float | None
    ertrag_jahr: float
    rendite: float | None  # Ertrag ÷ Kosten mit Puffer
    amortisation_jahre: float | None  # Kosten mit Puffer ÷ Ertrag (statisch)
    energieeinsparung_kwh: float | None


def uebersicht(massnahmen: list[Investitionsmassnahme], puffer: float, kostensteigerung: float) -> list[Zeile]:
    """Tabelle je Maßnahme, sortiert nach Priorität und Jahr."""
    rang = {p: i for i, p in enumerate(prioritaeten())}
    zeilen = []
    for m in sorted(massnahmen, key=lambda x: (rang.get(x.prioritaet, len(rang)), x.jahr, x.name)):
        kp = kosten_mit_puffer(m, puffer)
        ertrag = jaehrlicher_ertrag(m)
        zeilen.append(
            Zeile(
                m.name,
                m.jahr,
                m.prioritaet,
                m.steuer,
                m.kosten,
                kp,
                kosten_im_jahr(m, puffer, kostensteigerung),
                ertrag,
                ertrag / kp if kp else None,
                kp / ertrag if kp is not None and ertrag > 0 else None,
                m.energieeinsparung_kwh,
            )
        )
    return zeilen
