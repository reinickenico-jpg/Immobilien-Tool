"""Deterministischer Rechenkern: Erwerbskosten, Finanzierung, Cashflow, Kennzahlen.

Alle Raten als Dezimalzahlen (0.0575 = 5,75 %). Geldbeträge werden intern als
``float`` (IEEE-754 double, ~15 signifikante Stellen) gerechnet und erst bei der
Anzeige gerundet. Fehlende Pflichtwerte führen zu ``None``-Ergebnissen plus
Warnung – niemals zu stillen Nullen.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import asdict, dataclass, field

from .config import grest_table, load_defaults
from .formatting import eur
from .formatting import pct as fpct
from .models import (
    Assumptions,
    DarlehensAenderung,
    Financing,
    OperatingAssumptions,
    Property,
    RentType,
    UnitType,
)

EPS = 1e-9


# ---------------------------------------------------------------------------
# Hilfsfunktionen
# ---------------------------------------------------------------------------


def safe_div(a: float | None, b: float | None) -> float | None:
    """Division mit Nullnenner-/None-Schutz."""
    if a is None or b is None or abs(b) < EPS:
        return None
    return a / b


# ---------------------------------------------------------------------------
# Erwerbskosten
# ---------------------------------------------------------------------------


@dataclass
class AcquisitionCosts:
    kaufpreis: float | None
    grest_quote: float | None
    grest: float | None
    notar_grundbuch: float | None
    provision: float | None
    provision_status: str  # "provisionsfrei" | "fest" | "quote" | "mindestbetrag" | "szenario" | "unbekannt"
    weitere: float
    gesamt: float | None  # K
    nebenkosten: float | None  # K - P
    proportional: bool  # True, wenn alle Nebenkosten proportional zu P
    warnungen: list[str] = field(default_factory=list)
    notar: float | None = None  # Teil von notar_grundbuch
    grundbuch: float | None = None  # Teil von notar_grundbuch

    def to_dict(self) -> dict:
        return asdict(self)


def provision_amount(prop: Property, price: float, scenario_quote: float | None = None) -> tuple[float | None, str]:
    if prop.provisionsfrei:
        return 0.0, "provisionsfrei"
    if prop.provision_fest is not None:
        return float(prop.provision_fest), "fest"
    quote = prop.provision_quote
    status = "quote"
    if quote is None:
        if scenario_quote is None:
            return None, "unbekannt"
        quote, status = scenario_quote, "szenario"
    betrag = price * quote
    if prop.provision_mindestbetrag is not None and betrag < prop.provision_mindestbetrag:
        return float(prop.provision_mindestbetrag), "mindestbetrag"
    return betrag, status


def acquisition_costs(prop: Property, ass: Assumptions, price: float | None = None) -> AcquisitionCosts:
    P = prop.kaufpreis if price is None else price
    op = ass.operating
    warn: list[str] = []
    if P is None:
        return AcquisitionCosts(
            None,
            None,
            None,
            None,
            None,
            "unbekannt",
            prop.weitere_erwerbskosten,
            None,
            None,
            False,
            ["Kaufpreis fehlt – keine Berechnung möglich."],
        )

    grest_quote = op.grest_quote_override
    if grest_quote is None:
        if prop.bundesland and prop.bundesland in grest_table():
            grest_quote = grest_table()[prop.bundesland]
        else:
            warn.append(
                "Bundesland unbekannt – Grunderwerbsteuer nicht bestimmbar. Bitte Bundesland oder Satz angeben."
            )
    grest_basis = P - (prop.inventar_kaufpreis or 0.0)
    grest = grest_basis * grest_quote if grest_quote is not None else None
    notar_q, grundbuch_q = notar_grundbuch_quoten(op)
    notar_betrag, grundbuch_betrag = P * notar_q, P * grundbuch_q
    notar = notar_betrag + grundbuch_betrag

    prov, prov_status = provision_amount(prop, P, op.provision_quote_szenario)
    if prov_status == "unbekannt":
        warn.append("Provision unbekannt – nicht als 0 behandelt. Bitte Provision erfassen oder ein Szenario wählen.")
    elif prov_status == "szenario":
        warn.append(f"Provision ist ein Szenario ({fpct(op.provision_quote_szenario)}), nicht belegt.")

    weitere = float(prop.weitere_erwerbskosten or 0.0)
    gesamt = None
    if grest is not None and prov is not None:
        gesamt = P + grest + notar + prov + weitere
    proportional = (
        prov_status in ("quote", "szenario", "provisionsfrei") and weitere == 0 and not prop.inventar_kaufpreis
    )
    return AcquisitionCosts(
        kaufpreis=P,
        grest_quote=grest_quote,
        grest=grest,
        notar_grundbuch=notar,
        provision=prov,
        provision_status=prov_status,
        weitere=weitere,
        gesamt=gesamt,
        nebenkosten=(gesamt - P) if gesamt is not None else None,
        proportional=proportional,
        warnungen=warn,
        notar=notar_betrag,
        grundbuch=grundbuch_betrag,
    )


def notar_grundbuch_quoten(op: OperatingAssumptions) -> tuple[float, float]:
    """(Notar, Grundbuch) in % vom Kaufpreis: eigene Sätze, sonst Aufteilung von ``notar_grundbuch_quote``."""
    anteil = float(load_defaults().get("erwerb", {}).get("notar_anteil", 0.75))
    notar = op.notar_quote if op.notar_quote is not None else op.notar_grundbuch_quote * anteil
    grundbuch = op.grundbuch_quote if op.grundbuch_quote is not None else op.notar_grundbuch_quote * (1 - anteil)
    return notar, grundbuch


def bereitstellungszinsen(darlehen: float | None, fin: Financing) -> float:
    """Bereitstellungszinsen bis zur Auszahlung (vereinfacht: voller Betrag bis zur Auszahlung in einer Summe)."""
    if not darlehen:
        return 0.0
    monate = max(fin.auszahlung_nach_monaten - fin.bereitstellungsfreie_monate, 0)
    return darlehen * fin.bereitstellungszins_monat * monate


# ---------------------------------------------------------------------------
# Tilgungsplan
# ---------------------------------------------------------------------------


@dataclass
class AmortizationMonth:
    monat: int
    restschuld_beginn: float
    zins: float
    tilgung: float
    sondertilgung: float
    rate: float
    restschuld_ende: float
    zinssatz: float


def empfohlene_ruecklage_qm(
    gebaeudewert: float | None, wohnflaeche: float | None, weg_ruecklage_monat: float | None = None
) -> float | None:
    """Empfohlene eigene Instandhaltungsrücklage in €/m² Wohnfläche und Jahr (Peters'sche Formel, vereinfacht).

    Herstellkosten ≈ Gebäudewert (Gebäudeanteil × Kaufpreis); jährlicher Bedarf = Herstellkosten × Faktor / Jahre
    (Standard 1,5 / 80). Davon wird die WEG-Zuführung abgezogen, die schon im Hausgeld steckt; nicht unter 0.
    """
    if not gebaeudewert or not wohnflaeche:
        return None
    c = load_defaults().get("ruecklage", {})
    bedarf = gebaeudewert * float(c.get("peters_faktor", 1.5)) / float(c.get("peters_jahre", 80))
    return max((bedarf - 12 * (weg_ruecklage_monat or 0.0)) / wohnflaeche, 0.0)


def _zahl_oder_none(v: object) -> float | None:
    if v is None or v == "":
        return None
    try:
        x = float(v)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) else x


def aenderungen_aus_zeilen(zeilen: list[dict]) -> list[DarlehensAenderung]:
    """Tabellenzeilen (Zins/Tilgung in %, Sondertilgung in €) → Änderungen.

    Zeilen ohne Jahr (oder vor Jahr 2) oder ganz ohne Änderung werden ignoriert – nichts wird als 0 angenommen.
    """
    out = []
    for z in zeilen:
        jahr = _zahl_oder_none(z.get("jahr"))
        zins = _zahl_oder_none(z.get("zins"))
        tilg = _zahl_oder_none(z.get("tilgung"))
        sonder = _zahl_oder_none(z.get("sondertilgung"))
        if jahr is None or jahr < 2 or (zins is None and tilg is None and not sonder):
            continue
        out.append(
            DarlehensAenderung(
                jahr=int(jahr),
                darlehen=int(_zahl_oder_none(z.get("darlehen")) or 1),
                zinssatz=None if zins is None else zins / 100,
                tilgung=None if tilg is None else tilg / 100,
                sondertilgung=sonder or None,
            )
        )
    return out


def aenderungen_je_jahr(fin: Financing, darlehen: int) -> dict[int, DarlehensAenderung]:
    """Änderungen eines Darlehens nach Jahr; bei doppelten Jahren gilt der letzte Eintrag."""
    return {a.jahr: a for a in fin.aenderungen if a.darlehen == darlehen}


def annuity_payment(principal: float, rate: float, tilgung: float) -> float:
    """Monatsrate nach Anfangstilgungsmodell: L * (i + t) / 12."""
    return principal * (rate + tilgung) / 12.0


TILGUNGSMODI = {
    "prozent": "Anfangstilgung in % p.a.",
    "rate": "Wunschrate € je Monat",
    "laufzeit": "schuldenfrei in n Jahren",
}


FINANZIERUNGSMODI = {
    "kaufpreis": "Bank finanziert den Kaufpreis – Nebenkosten aus Eigenkapital",
    "voll": "Vollfinanzierung – auch die Nebenkosten finanziert",
    "individuell": "Eigenkapital selbst festlegen",
}


def erwerbs_eigenkapital(fin: Financing, kaufpreis: float | None, erwerbskosten: float | None) -> float:
    """Erwerbseigenkapital je Finanzierungsmodus – die einzige Stelle, an der es bestimmt wird.

    - kaufpreis: Eigenkapital = Erwerbskosten K − Kaufpreis P (die Kaufnebenkosten); fehlt P oder K, gilt das
      eingegebene Eigenkapital (nie still 0)
    - voll: 0 € (Kaufpreis und Nebenkosten finanziert)
    - individuell: wie eingegeben (Stand aller Analysen vor Modell-Version 1.20.0)"""
    if fin.finanzierungsmodus == "kaufpreis" and kaufpreis is not None and erwerbskosten is not None:
        return erwerbskosten - kaufpreis
    if fin.finanzierungsmodus == "voll":
        return 0.0
    return float(fin.eigenkapital)


def effektive_anfangstilgung(principal: float | None, fin: Financing) -> tuple[float, str | None]:
    """Anfangstilgung (Dezimal) je nach gewähltem Tilgungsmodus; zweiter Wert = Warnung.

    - prozent: wie eingegeben
    - rate: t = 12 * Rate / L - i  (Rate muss den Zins übersteigen)
    - laufzeit: Annuität, die das Darlehen bei gleichem Zins in n Jahren vollständig tilgt
    """
    i = fin.sollzins
    if fin.tilgungsmodus == "rate":
        if not principal or fin.wunschrate is None:
            return fin.anfangstilgung, "Wunschrate fehlt – Anfangstilgung in % verwendet."
        t = 12 * fin.wunschrate / principal - i
        if t <= 0:
            return 0.0, "Wunschrate deckt nicht einmal die Zinsen – keine Tilgung (Rate erhöhen)."
        return t, None
    if fin.tilgungsmodus == "laufzeit":
        n = max(int(fin.volltilgung_jahre), 1) * 12
        if not principal:
            return fin.anfangstilgung, None
        m = i / 12
        rate = principal / n if m == 0 else principal * m / (1 - (1 + m) ** -n)
        return 12 * rate / principal - i, None
    return fin.anfangstilgung, None


def amortization_schedule(
    principal: float,
    rate: float,
    tilgung: float,
    months: int,
    zinsbindung_monate: int | None = None,
    anschlusszins: float | None = None,
    anschluss_rate_beibehalten: bool = True,
    anschluss_tilgung: float = 0.02,
    sondertilgung_pa: float = 0.0,
    aenderungen: dict[int, DarlehensAenderung] | None = None,
) -> list[AmortizationMonth]:
    """Monatlicher Tilgungsplan.

    Zins = Restschuld zu Monatsbeginn * i/12; Tilgung = min(Restschuld, Rate - Zins).
    Schlussrate wird begrenzt. Funktioniert auch bei i = 0 (keine Division).
    Nach Ablauf der Zinsbindung wird mit ``anschlusszins`` weitergerechnet:
    entweder mit gleicher Rate oder mit neuer Rate aus Restschuld*(i_neu+t_neu)/12.
    Sondertilgung wird jeweils im 12. Monat eines Jahres geleistet.
    ``aenderungen`` (Jahr → Änderung) setzt ab Monat 1 des Jahres einen neuen Zins (gleiche Rate) und/oder eine neue
    Soll-Tilgung (neue Rate aus Restschuld) und leistet eine einmalige Sondertilgung am Jahresende. Eine Änderung im
    selben Jahr wie das Ende der Zinsbindung hat Vorrang vor dem Anschlusszins.
    """
    rows: list[AmortizationMonth] = []
    rest = float(principal)
    payment = annuity_payment(principal, rate, tilgung)
    current_rate = rate
    for m in range(1, months + 1):
        if rest <= EPS:
            rows.append(AmortizationMonth(m, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, current_rate))
            continue
        if zinsbindung_monate and anschlusszins is not None and m == zinsbindung_monate + 1:
            current_rate = anschlusszins
            if not anschluss_rate_beibehalten:
                payment = annuity_payment(rest, anschlusszins, anschluss_tilgung)
        aend = (aenderungen or {}).get((m - 1) // 12 + 1)
        if aend is not None and m % 12 == 1:
            if aend.zinssatz is not None:
                current_rate = aend.zinssatz
            if aend.tilgung is not None:
                payment = annuity_payment(rest, current_rate, aend.tilgung)
        zins = rest * current_rate / 12.0
        tilg = min(rest, max(payment - zins, 0.0))
        rate_eff = zins + tilg
        start = rest
        rest -= tilg
        sonder = 0.0
        if m % 12 == 0 and rest > EPS:
            extra = (aend.sondertilgung or 0.0) if aend is not None else 0.0
            if sondertilgung_pa + extra > 0:
                sonder = min(rest, sondertilgung_pa + extra)
                rest -= sonder
        rows.append(AmortizationMonth(m, start, zins, tilg, sonder, rate_eff, rest, current_rate))
    return rows


def yearly_summary(rows: list[AmortizationMonth]) -> list[dict]:
    out = []
    for y in range(0, (len(rows) + 11) // 12):
        chunk = rows[y * 12 : (y + 1) * 12]
        if not chunk:
            break
        out.append(
            {
                "jahr": y + 1,
                "restschuld_beginn": chunk[0].restschuld_beginn,
                "zinsen": sum(r.zins for r in chunk),
                "tilgung": sum(r.tilgung for r in chunk),
                "sondertilgung": sum(r.sondertilgung for r in chunk),
                "rate_summe": sum(r.rate for r in chunk) + sum(r.sondertilgung for r in chunk),
                "restschuld_ende": chunk[-1].restschuld_ende,
                "zinssatz": chunk[-1].zinssatz,
            }
        )
    return out


def payoff_month(rows: list[AmortizationMonth]) -> int | None:
    for r in rows:
        if r.restschuld_ende <= EPS:
            return r.monat
    return None


# ---------------------------------------------------------------------------
# Mieten und laufende Kosten
# ---------------------------------------------------------------------------


@dataclass
class RentSummary:
    R: float | None  # monatliche IST-Nettokaltmiete (vermietete Einheiten)
    R_wohnen: float
    R_stellplatz: float
    R_gewerbe: float
    soll_gesamt: float | None
    anzahl_einheiten: int
    anzahl_wohnungen: int
    vermietete_wohnungen: int
    leere_wohnungen: int
    unbekannter_status: int
    vermietungsquote: float | None
    status: str  # "belegt" | "angenommen" | "unbekannt"
    warnungen: list[str] = field(default_factory=list)


def rent_summary(prop: Property, ass: Assumptions) -> RentSummary:
    warn: list[str] = []
    total = 0.0
    parts = {UnitType.WOHNUNG: 0.0, UnitType.STELLPLATZ: 0.0}
    gewerbe = 0.0
    missing = False
    assumed = False
    soll_total = 0.0
    soll_missing = False
    vermietet = leer = unbekannt = 0
    for u in prop.units:
        if u.typ == UnitType.WOHNUNG:
            if u.vermietet is True:
                vermietet += 1
            elif u.vermietet is False:
                leer += 1
            else:
                unbekannt += 1
        if u.soll_miete is not None:
            soll_total += u.soll_miete
        elif u.typ == UnitType.WOHNUNG:
            soll_missing = True
        if u.vermietet is False:
            continue
        if u.vermietet is None:
            warn.append(f"{u.bezeichnung}: Vermietungsstand unbekannt – nicht als Ertrag gezählt.")
            continue
        if u.ist_miete is None:
            warn.append(f"{u.bezeichnung}: vermietet, aber IST-Miete fehlt.")
            missing = True
            continue
        kalt = u.ist_kaltmiete
        if u.mietart == RentType.WARM and kalt is None:
            warn.append(
                f"{u.bezeichnung}: Warmmiete ohne Nebenkostenangabe – Kaltmiete nicht ableitbar, nicht gezählt."
            )
            missing = True
            continue
        if u.mietart == RentType.UNKLAR:
            if not ass.operating.unklare_miete_als_kalt:
                warn.append(f"{u.bezeichnung}: Mietart unklar – laut Einstellung nicht gezählt.")
                missing = True
                continue
            warn.append(f"{u.bezeichnung}: Mietart unklar – ANNAHME Nettokaltmiete. Bitte bestätigen lassen.")
            assumed = True
        assert kalt is not None
        total += kalt
        if u.typ in parts:
            parts[u.typ] += kalt
        else:
            gewerbe += kalt
    n_w = prop.anzahl_wohnungen
    if not prop.units:
        warn.append("Keine Einheiten erfasst – Miete unbekannt. Nur klar bezeichnete Szenarien verwenden.")
    R: float | None = total if prop.units and (total > 0 or vermietet + leer > 0) else None
    if missing and total == 0:
        R = None
    status = "unbekannt" if R is None else ("angenommen" if assumed or missing else "belegt")
    if prop.angegebene_miete_gesamt is not None and R is not None and abs(prop.angegebene_miete_gesamt - R) > 1.0:
        warn.append(
            f"Summe Einzelmieten ({R:,.2f} €) weicht von Inseratsangabe ({prop.angegebene_miete_gesamt:,.2f} €) ab."
        )
    return RentSummary(
        R=R,
        R_wohnen=parts[UnitType.WOHNUNG],
        R_stellplatz=parts[UnitType.STELLPLATZ],
        R_gewerbe=gewerbe,
        soll_gesamt=None if soll_missing and soll_total == 0 else soll_total,
        anzahl_einheiten=len(prop.units),
        anzahl_wohnungen=n_w,
        vermietete_wohnungen=vermietet,
        leere_wohnungen=leer,
        unbekannter_status=unbekannt,
        vermietungsquote=safe_div(vermietet, n_w) if n_w else None,
        status=status,
        warnungen=warn,
    )


@dataclass
class OperatingCosts:
    H: float  # nicht umlagefähig inkl. WEG-Zuführung (Monat)
    W: float  # WEG-Zuführung (Monat; ggf. illustrativ)
    W_bekannt: bool
    M: float  # zusätzliche Mietverwaltung
    U: float  # nicht erstattete Leerstandskosten
    F: float | None  # private Rücklage
    S: float  # sonstige nicht umlagefähige Kosten
    hausgeld_gesamt: float | None
    hausgeld_status: str
    warnungen: list[str] = field(default_factory=list)

    @property
    def laufende_eigentuemerkosten(self) -> float:
        """H - W: steuerlich grundsätzlich abziehbarer laufender Teil."""
        return self.H - self.W


def operating_costs(prop: Property, ass: Assumptions, price: float | None = None) -> OperatingCosts:
    op = ass.operating
    warn: list[str] = []
    H = W = U = 0.0
    hg_total = 0.0
    hg_total_known = True
    w_known_all = True
    default_used = False
    for u in prop.units:
        if u.hausgeld_gesamt is not None:
            hg_total += u.hausgeld_gesamt
        else:
            hg_total_known = False
        if u.hausgeld_nicht_umlagefaehig is not None:
            H += u.hausgeld_nicht_umlagefaehig
            if u.weg_zufuehrung is not None:
                if u.weg_zufuehrung > u.hausgeld_nicht_umlagefaehig + EPS:
                    warn.append(
                        f"{u.bezeichnung}: WEG-Zuführung größer als nicht umlagefähiges Hausgeld – Eingabe prüfen "
                        "(H muss die Zuführung enthalten)."
                    )
                W += u.weg_zufuehrung
            else:
                w_known_all = False
                W += u.hausgeld_nicht_umlagefaehig * op.hausgeld_default_anteil_ruecklage
        elif u.typ == UnitType.WOHNUNG:
            default_used = True
            if u.weg_zufuehrung is not None:
                # Bekannte Zuführung hat Vorrang; Default-Hausgeld enthält die Rücklage bereits (keine Doppelzählung)
                H += max(op.hausgeld_default_je_we, u.weg_zufuehrung)
                W += u.weg_zufuehrung
            else:
                w_known_all = False
                H += op.hausgeld_default_je_we
                W += op.hausgeld_default_je_we * op.hausgeld_default_anteil_ruecklage
        # Leerstandskosten
        if u.vermietet is False:
            if u.leerstand_zusatzkosten is not None:
                U += u.leerstand_zusatzkosten
            elif u.hausgeld_gesamt is not None and u.hausgeld_nicht_umlagefaehig is not None:
                U += u.hausgeld_gesamt - u.hausgeld_nicht_umlagefaehig
                warn.append(
                    f"{u.bezeichnung}: Leerstand – umlagefähiger Hausgeldanteil "
                    f"({u.hausgeld_gesamt - u.hausgeld_nicht_umlagefaehig:,.2f} €) als nicht erstattete Kosten angesetzt."
                )
            else:
                warn.append(
                    f"{u.bezeichnung}: Leerstand – nicht erstattete Betriebskosten unbekannt (U unvollständig). "
                    "Bitte ergänzen."
                )
    if default_used:
        warn.append(
            f"Hausgeldaufteilung fehlt teilweise – vorläufig {op.hausgeld_default_je_we:,.0f} € je WE nicht "
            f"umlagefähig inkl. WEG-Rücklage angesetzt (Annahme)."
        )
    if not w_known_all:
        warn.append(
            f"WEG-Zuführung teilweise unbekannt – für Steuer illustrativ {op.hausgeld_default_anteil_ruecklage:.0%} "
            "des nicht umlagefähigen Hausgelds als Rücklage angenommen."
        )
    M = 0.0 if op.verwaltung_im_hausgeld_enthalten else prop.anzahl_wohnungen * op.verwaltung_je_we
    P = prop.kaufpreis if price is None else price
    F = P * op.private_ruecklage_quote / 12.0 if P is not None else None
    if op.private_ruecklage_qm is not None:
        wfl = prop.wohnflaeche
        if wfl:
            F = op.private_ruecklage_qm * wfl / 12.0
        else:
            warn.append(
                "Eigene Rücklage in €/m² gewählt, aber Wohnfläche unbekannt – vorläufig "
                f"{fpct(op.private_ruecklage_quote, 1)} vom Kaufpreis angesetzt."
            )
    status = "belegt" if not default_used else ("angenommen" if H > 0 else "unbekannt")
    return OperatingCosts(
        H=H,
        W=W,
        W_bekannt=w_known_all,
        M=M,
        U=U,
        F=F,
        S=op.sonstige_kosten_monat,
        hausgeld_gesamt=hg_total if hg_total_known and prop.units else None,
        hausgeld_status=status,
        warnungen=warn,
    )


# ---------------------------------------------------------------------------
# Gesamtanalyse
# ---------------------------------------------------------------------------


@dataclass
class FinanceResult:
    kosten: AcquisitionCosts
    miete: RentSummary
    betrieb: OperatingCosts
    renovierung: float
    darlehen: float | None  # L (Hauptdarlehen = Finanzierungsbedarf − zweites Darlehen)
    darlehen2: float
    finanzierungsquote: float | None
    eigenkapital: float
    rate: float | None  # A gesamt
    rate_d1: float | None
    rate_d2: float
    anfangstilgung: float
    zinsen_jahr1: float | None
    tilgung_jahr1: float | None
    restschuld_zinsbindung: float | None
    volltilgung_monat: int | None
    effektive_miete: float | None
    noi_monat: float | None
    operativer_ueberschuss_nach_ruecklagen: float | None
    cf_vor_steuern_monat: float | None
    bruttorendite: float | None
    bruttorendite_erwerbskosten: float | None
    kaufpreisfaktor: float | None
    nettorendite_vor_ruecklagen: float | None
    nettorendite_nach_ruecklagen: float | None
    dscr_vor: float | None
    dscr_nach: float | None
    debt_yield: float | None
    coc: float | None  # None bei 0 € Eigenkapital (nicht definiert)
    coc_nenner: float
    break_even_miete: float | None
    preis_je_qm: float | None
    miete_je_qm: float | None
    warnungen: list[str] = field(default_factory=list)
    bereitstellungszinsen: float = 0.0
    finanzierungskosten_einmalig: float = 0.0  # Finanzierungsnebenkosten + Bereitstellungszinsen (aus Eigenmitteln)
    zinsen_zinsbindung: float | None = None  # Summe der Zinsen bis Ende der Zinsbindung
    zinsen_gesamt: float | None = None  # Summe der Zinsen bis zur Volltilgung (max. 60 Jahre, mit Anschlusszins)
    # Erwerbseigenkapital nach Finanzierungsmodus (ohne Renovierung und einmalige Finanzierungskosten)
    erwerbseigenkapital: float = 0.0
    finanzierungsmodus: str = "individuell"
    # Sondertilgungen im Jahr 1 (in ``tilgung_jahr1`` enthalten, nicht in Rate und laufendem Cashflow)
    sondertilgung_jahr1: float = 0.0

    @property
    def gesamtkapitalbedarf(self) -> float | None:
        """Erwerbskosten + Renovierung + einmalige Finanzierungskosten."""
        if self.kosten.gesamt is None:
            return None
        return self.kosten.gesamt + (self.renovierung or 0.0) + self.finanzierungskosten_einmalig

    def to_dict(self) -> dict:
        d = asdict(self)
        return d


def analyze(prop: Property, ass: Assumptions, price: float | None = None) -> FinanceResult:
    fin = ass.financing
    kosten = acquisition_costs(prop, ass, price)
    miete = rent_summary(prop, ass)
    betrieb = operating_costs(prop, ass, price)
    warn = list(kosten.warnungen) + list(miete.warnungen) + list(betrieb.warnungen)
    P = kosten.kaufpreis
    K = kosten.gesamt
    reno = float(prop.renovierung_sofort or 0.0)

    erwerbs_ek = erwerbs_eigenkapital(fin, P, K)
    if fin.finanzierungsmodus == "kaufpreis" and (P is None or K is None):
        warn.append("Finanzierungsmodus „Kaufpreis“: Erwerbskosten unbekannt – eingegebenes Eigenkapital verwendet.")
    L: float | None = None
    d2 = float(fin.darlehen2_betrag or 0.0)
    if K is not None:
        # Ein zweites Darlehen (z. B. KfW) ersetzt einen Teil des Hauptdarlehens – sonst finanzierten Haupt- und
        # Zweitdarlehen zusammen mehr als den Kapitalbedarf (Fehler bis Modell-Version 1.20.0).
        bedarf = K - erwerbs_ek + (reno if prop.renovierung_finanziert else 0.0)
        L = bedarf - d2
        if bedarf < 0:
            warn.append("Eigenkapital übersteigt den Finanzierungsbedarf – Darlehen auf 0 gesetzt.")
            L = 0.0
        elif L < 0:
            warn.append(
                "Zweites Darlehen ist höher als der Finanzierungsbedarf – Hauptdarlehen auf 0 gesetzt; der "
                f"Überschuss von {eur(-L, 0)} ist nicht verplant (Betrag des zweiten Darlehens prüfen)."
            )
            L = 0.0
    bereitstellung = bereitstellungszinsen(L, fin)
    fin_kosten = float(fin.finanzierungsnebenkosten or 0.0) + bereitstellung
    # einmalige Finanzierungskosten zahlt der Käufer aus Eigenmitteln (Banken finanzieren sie in der Regel nicht)
    eigenkapital = erwerbs_ek + (0.0 if prop.renovierung_finanziert else reno) + fin_kosten

    tilgung, tilg_warn = effektive_anfangstilgung(L, fin)
    if tilg_warn:
        warn.append(tilg_warn)
    rate_d1 = annuity_payment(L, fin.sollzins, tilgung) if L is not None else None
    rate_d2 = (
        annuity_payment(fin.darlehen2_betrag, fin.darlehen2_zins, fin.darlehen2_tilgung)
        if fin.darlehen2_betrag
        else 0.0
    )
    A = (rate_d1 + rate_d2) if rate_d1 is not None else None

    zinsen1 = tilg1 = rest_zb = None
    sonder1 = 0.0
    zinsen_zb = zinsen_ges = None
    volltilgung = None
    if L is not None:
        months = max(fin.zinsbindung_jahre * 12, 12)
        sched = amortization_schedule(
            L,
            fin.sollzins,
            tilgung,
            12 * 60,
            fin.zinsbindung_jahre * 12,
            fin.anschlusszins,
            fin.anschluss_rate_beibehalten,
            fin.anschluss_tilgung,
            fin.sondertilgung_pa,
            aenderungen_je_jahr(fin, 1),
        )
        zinsen1 = sum(r.zins for r in sched[:12])
        tilg1 = sum(r.tilgung + r.sondertilgung for r in sched[:12])
        sonder1 = sum(r.sondertilgung for r in sched[:12])
        rest_zb = sched[months - 1].restschuld_ende
        volltilgung = payoff_month(sched)
        zinsen_zb = sum(r.zins for r in sched[:months])
        zinsen_ges = sum(r.zins for r in sched)
        if fin.darlehen2_betrag:
            s2 = amortization_schedule(
                fin.darlehen2_betrag,
                fin.darlehen2_zins,
                fin.darlehen2_tilgung,
                months,
                aenderungen=aenderungen_je_jahr(fin, 2),
            )
            zinsen1 += sum(r.zins for r in s2[:12])
            tilg1 += sum(r.tilgung + r.sondertilgung for r in s2[:12])
            sonder1 += sum(r.sondertilgung for r in s2[:12])
            rest_zb += s2[-1].restschuld_ende
            zinsen_zb += sum(r.zins for r in s2)
            zinsen_ges += sum(
                r.zins
                for r in amortization_schedule(
                    fin.darlehen2_betrag,
                    fin.darlehen2_zins,
                    fin.darlehen2_tilgung,
                    12 * 60,
                    aenderungen=aenderungen_je_jahr(fin, 2),
                )
            )

    R = miete.R
    v = ass.operating.mietausfall_quote
    H, W, M, U, F, S = betrieb.H, betrieb.W, betrieb.M, betrieb.U, betrieb.F, betrieb.S
    eff = R * (1 - v) if R is not None else None
    noi = (eff - (H - W) - M - U - S) if eff is not None else None
    op_nach = (noi - W - F) if noi is not None and F is not None else None
    cf_vor = (eff - H - M - U - S - F - A) if eff is not None and F is not None and A is not None else None

    brutto = safe_div(R * 12 if R is not None else None, P)
    if R is not None and R <= EPS:
        warn.append("IST-Miete ist 0 – Renditekennzahlen nicht aussagekräftig.")
    coc_nenner = eigenkapital + fin.liquiditaetsreserve
    coc = None
    if cf_vor is not None and coc_nenner > EPS:
        coc = cf_vor * 12 / coc_nenner
    be_miete = None
    if F is not None and A is not None and (1 - v) > EPS:
        be_miete = (H + M + U + S + F + A) / (1 - v)
    wfl = prop.wohnflaeche

    return FinanceResult(
        kosten=kosten,
        miete=miete,
        betrieb=betrieb,
        renovierung=reno,
        darlehen=L,
        darlehen2=fin.darlehen2_betrag,
        finanzierungsquote=safe_div(L + fin.darlehen2_betrag, P) if L is not None else None,
        eigenkapital=eigenkapital,
        erwerbseigenkapital=erwerbs_ek,
        finanzierungsmodus=fin.finanzierungsmodus,
        rate=A,
        rate_d1=rate_d1,
        rate_d2=rate_d2,
        anfangstilgung=tilgung,
        zinsen_jahr1=zinsen1,
        tilgung_jahr1=tilg1,
        restschuld_zinsbindung=rest_zb,
        volltilgung_monat=volltilgung,
        effektive_miete=eff,
        noi_monat=noi,
        operativer_ueberschuss_nach_ruecklagen=op_nach,
        cf_vor_steuern_monat=cf_vor,
        bruttorendite=brutto if R and R > EPS else None,
        bruttorendite_erwerbskosten=safe_div(R * 12, K) if R else None,
        kaufpreisfaktor=safe_div(P, R * 12) if R else None,
        nettorendite_vor_ruecklagen=safe_div(noi * 12, K) if noi is not None else None,
        nettorendite_nach_ruecklagen=safe_div(op_nach * 12, K) if op_nach is not None else None,
        dscr_vor=safe_div(noi, A),
        dscr_nach=safe_div(op_nach, A),
        debt_yield=safe_div(noi * 12, L) if noi is not None else None,
        coc=coc,
        coc_nenner=coc_nenner,
        break_even_miete=be_miete,
        preis_je_qm=safe_div(P, wfl),
        miete_je_qm=safe_div(R, wfl) if R is not None else None,
        warnungen=warn,
        bereitstellungszinsen=bereitstellung,
        finanzierungskosten_einmalig=fin_kosten,
        zinsen_zinsbindung=zinsen_zb,
        zinsen_gesamt=zinsen_ges,
        sondertilgung_jahr1=sonder1,
    )


# ---------------------------------------------------------------------------
# Zielpreise und Break-even
# ---------------------------------------------------------------------------


def target_price(R: float | None, y: float) -> float | None:
    """Kaufpreis, bei dem die IST-Bruttorendite genau y beträgt."""
    if R is None or y <= 0:
        return None
    return R * 12 / y


def break_even_price_closed(
    R: float,
    v: float,
    H: float,
    M: float,
    U: float,
    c: float,
    i: float,
    t: float,
    ruecklage_quote: float = 0.01,
    S: float = 0.0,
) -> float | None:
    """Geschlossene Formel – gilt nur bei rein proportionalen Nebenkosten und ohne Eigenkapital."""
    nenner = (1 + c) * (i + t) + ruecklage_quote
    if abs(nenner) < EPS:
        return None
    return 12 * (R * (1 - v) - H - M - U - S) / nenner


def solve_monotone(
    fn: Callable[[float], float | None], lo: float, hi: float, tol: float = 0.005, max_iter: int = 200
) -> float | None:
    """Bisektion für eine im Argument fallende Funktion fn(x) = 0."""
    flo, fhi = fn(lo), fn(hi)
    if flo is None or fhi is None:
        return None
    if flo < 0:
        return None  # schon bei lo negativ -> kein positiver Preis
    expand = 0
    while fhi > 0 and expand < 30:
        hi *= 2
        fhi = fn(hi)
        if fhi is None:
            return None
        expand += 1
    if fhi > 0:
        return None
    for _ in range(max_iter):
        mid = (lo + hi) / 2
        fm = fn(mid)
        if fm is None:
            return None
        if abs(fm) < 1e-7 or (hi - lo) < tol:
            return mid
        if fm > 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def break_even_price(prop: Property, ass: Assumptions) -> float | None:
    """Kaufpreis, bei dem CF vor Steuern = 0 (numerisch, inkl. Mindestprovision/festen Kosten).

    ``None`` bedeutet: kein tragfähiger positiver Preis (bzw. Daten fehlen).
    """

    def cf(p: float) -> float | None:
        return analyze(prop, ass, price=p).cf_vor_steuern_monat

    start = prop.kaufpreis or 100_000.0
    return solve_monotone(cf, 0.0, max(start, 1.0) * 2)


def price_table(
    prop: Property, ass: Assumptions, yields: tuple[float, ...] = (0.07, 0.08, 0.09, 0.10, 0.11, 0.12)
) -> list[dict]:
    res = analyze(prop, ass)
    R = res.miete.R
    rows = []
    for y in yields:
        tp = target_price(R, y)
        row = {"bruttorendite": y, "zielpreis": tp, "abschlag_eur": None, "abschlag_pct": None, "cf_vor": None}
        if tp is not None and prop.kaufpreis:
            row["abschlag_eur"] = prop.kaufpreis - tp
            row["abschlag_pct"] = (prop.kaufpreis - tp) / prop.kaufpreis
            row["cf_vor"] = analyze(prop, ass, price=tp).cf_vor_steuern_monat
        rows.append(row)
    return rows


def strategic_prices(prop: Property, ass: Assumptions, bevorzugt: float = 0.10, minimum: float = 0.09) -> dict:
    """Strategische Verhandlungspreise – KEINE Marktwertschätzung.

    Erstangebot: niedrigerer Wert aus 11-%-Preis und Break-even-Preis (mind. 11 %),
    Ziel: Preis bei bevorzugter Rendite, Obergrenze: min(Mindestrendite-Preis, Break-even-Preis).
    """
    R = analyze(prop, ass).miete.R
    be = break_even_price(prop, ass)
    p_min = target_price(R, minimum)
    p_bev = target_price(R, bevorzugt)
    p_11 = target_price(R, bevorzugt + 0.01)
    cands = [x for x in (p_min, be) if x is not None]
    obergrenze = min(cands) if cands else None
    ziel = min(p_bev, obergrenze) if p_bev is not None and obergrenze is not None else p_bev
    erst = min(p_11, ziel) if p_11 is not None and ziel is not None else p_11
    if erst is not None:
        erst = math.floor(erst / 500) * 500  # verhandlungsüblich abrunden
    return {
        "erstangebot": erst,
        "ziel": ziel,
        "obergrenze": obergrenze,
        "break_even_preis": be,
        "hinweis": "Strategische Preise aus Renditezielen und Cashflow – keine Marktwertschätzung.",
    }
