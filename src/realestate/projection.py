"""Mehrjahresprognose: Miete, Kosten, Darlehen, Steuer, Wert und Vermögen über die Jahre.

Alle Steigerungsraten sind Annahmen – keine Prognose der tatsächlichen Entwicklung.
"""

from __future__ import annotations

from typing import Any

from .finance import EPS, FinanceResult, aenderungen_je_jahr, amortization_schedule, analyze
from .formatting import pct as fpct
from .massnahmen import plan as massnahmen_plan
from .models import Assumptions, Property
from .rentcompare import KAPPUNG_ZEITRAUM_JAHRE, KAPPUNGSGRENZE_REGEL
from .steueroptimierung import verlust_verrechnen
from .tax import afa_satz, gesamtsteuer, zve_schaetzung


def rent_factor(year: int, ass: Assumptions) -> float:
    """Miete im Prognosejahr ``year`` relativ zu heute (Jahr 1 = 1,0) nach dem gewählten Modus."""
    pr = ass.projection
    if pr.mietsteigerung_modus == "individuell":
        f = 1.0
        for s in pr.mietschritte:
            if s.jahr <= year:
                f *= 1 + s.erhoehung
        return f
    if pr.mietsteigerung_modus == "stufen":
        n = (year - 1) // max(pr.stufen_intervall_jahre, 1)
        return (1 + pr.stufen_erhoehung) ** n
    return (1 + pr.mietsteigerung_pa) ** (year - 1)


def mittlere_mietsteigerung(ass: Assumptions, jahre: int) -> float:
    """Gleichwertige jährliche Mietsteigerung über ``jahre`` Jahre (geometrisches Mittel des Mietpfads)."""
    if ass.projection.mietsteigerung_modus == "jaehrlich" or jahre < 2:
        return ass.projection.mietsteigerung_pa
    return float(rent_factor(jahre, ass) ** (1 / (jahre - 1)) - 1)


def _prozent(x: float) -> str:
    return f"{x * 100:+.1f}".replace(".", ",") + " %"


def mietpfad_text(ass: Assumptions) -> str:
    """Kurzbeschreibung der angenommenen Mietentwicklung, z. B. „ab Jahr 4 +5,0 %, ab Jahr 10 +10,0 %“."""
    pr = ass.projection
    if pr.mietsteigerung_modus == "individuell":
        if not pr.mietschritte:
            return "keine Mieterhöhung eingetragen"
        return ", ".join(
            f"ab Jahr {s.jahr} {_prozent(s.erhoehung)}" for s in sorted(pr.mietschritte, key=lambda s: s.jahr)
        )
    if pr.mietsteigerung_modus == "stufen":
        return f"alle {pr.stufen_intervall_jahre} Jahre {_prozent(pr.stufen_erhoehung)}"
    return f"{_prozent(pr.mietsteigerung_pa)} pro Jahr"


def max_mietsteigerung(ass: Assumptions, zeitraum: int = KAPPUNG_ZEITRAUM_JAHRE) -> float:
    """Größte angenommene Mietsteigerung innerhalb von ``zeitraum`` Jahren über die Prognose (0,1 = +10 %)."""
    jahre = max(ass.projection.jahre, zeitraum + 1)
    return max(rent_factor(y + zeitraum, ass) / rent_factor(y, ass) - 1 for y in range(1, jahre - zeitraum + 1))


def kappung_hinweis(ass: Assumptions, kappung: float | None = None) -> str | None:
    """Warnung, wenn die angenommene Mietsteigerung die Kappungsgrenze (§ 558 Abs. 3 BGB) überschreitet; sonst None.

    Gilt für Bestandsmieten mit Erhöhung nach § 558 BGB – nicht für Staffel-/Indexmiete oder Neuvermietung."""
    grenze = kappung if kappung is not None else KAPPUNGSGRENZE_REGEL
    steigerung = max_mietsteigerung(ass)
    if steigerung <= grenze + EPS:
        return None
    prozent = f"{steigerung * 100:.1f}".replace(".", ",")
    return (
        f"Angenommene Mietsteigerung: bis {prozent} % in {KAPPUNG_ZEITRAUM_JAHRE} Jahren – mehr als die "
        f"Kappungsgrenze von {grenze * 100:.0f} % (§ 558 Abs. 3 BGB). Bei bestehenden Mietverträgen ist das nur mit "
        "Staffel- oder Indexmiete oder bei Neuvermietung erreichbar; zudem höchstens bis zur ortsüblichen "
        "Vergleichsmiete."
    )


def irr(cashflows: list[float], lo: float = -0.99, hi: float = 1.0) -> float | None:
    """Interner Zinsfuß per Bisektion; ``None`` wenn kein Vorzeichenwechsel."""

    def npv(r: float) -> float:
        return sum(cf / (1 + r) ** t for t, cf in enumerate(cashflows))

    # Führende Nullen (z. B. 0 € Eigenkapital bei Vollfinanzierung) verschieben nur den Zeitpunkt – die Rendite
    # beginnt mit der ersten echten Einzahlung des Anlegers.
    while cashflows and abs(cashflows[0]) < 1e-9:
        cashflows = cashflows[1:]
    if not cashflows or cashflows[0] >= 0:
        return None
    f_lo, f_hi = npv(lo), npv(hi)
    if f_lo * f_hi > 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        fm = npv(mid)
        if abs(fm) < 1e-6:
            return mid
        if f_lo * fm < 0:
            hi, f_hi = mid, fm
        else:
            lo, f_lo = mid, fm
    return (lo + hi) / 2


def project(
    prop: Property, ass: Assumptions, fin: FinanceResult | None = None, verkaufskosten_quote: float = 0.0
) -> dict:
    """Jahrestabelle. Rückgabe: {"zeilen": [...], "kennzahlen": {...}, "warnungen": [...]}."""
    fin = fin or analyze(prop, ass)
    warn: list[str] = []
    if fin.darlehen is None or fin.miete.R is None or fin.betrieb.F is None:
        return {
            "zeilen": [],
            "kennzahlen": {},
            "warnungen": ["Prognose nicht möglich: Kaufpreis, Erwerbskosten oder Miete fehlen."],
        }
    pr, f, op, tp = ass.projection, ass.financing, ass.operating, ass.tax
    n = max(1, min(pr.jahre, 60))
    months = n * 12
    s1 = amortization_schedule(
        fin.darlehen,
        f.sollzins,
        fin.anfangstilgung,
        months,
        f.zinsbindung_jahre * 12,
        f.anschlusszins,
        f.anschluss_rate_beibehalten,
        f.anschluss_tilgung,
        f.sondertilgung_pa,
        aenderungen_je_jahr(f, 1),
    )
    s2 = (
        amortization_schedule(
            f.darlehen2_betrag, f.darlehen2_zins, f.darlehen2_tilgung, months, aenderungen=aenderungen_je_jahr(f, 2)
        )
        if f.darlehen2_betrag
        else []
    )

    satz, _ = afa_satz(prop.baujahr)
    if tp.afa_satz_override is not None:
        satz = tp.afa_satz_override
    K = fin.kosten.gesamt or 0.0
    afa_basis = tp.gebaeudeanteil * (K - (prop.inventar_kaufpreis or 0.0))
    reno = fin.renovierung
    grenze = afa_basis * 0.15 * 1.19
    reno_sofort = reno if 0 < reno <= grenze else 0.0
    if reno > grenze:
        afa_basis += reno
    mplan = massnahmen_plan(prop.massnahmen, op.massnahmen_puffer_quote, pr.kostensteigerung_pa, n, grenze, reno_sofort)
    warn.extend(mplan.hinweise)
    if mplan.anschaffungsnah and reno_sofort:
        afa_basis += reno_sofort  # zusammen mit den Maßnahmen über der 15-%-Grenze
        reno_sofort = 0.0
    afa_rest = afa_basis
    # aktivierte Renovierung (über der 15-%-Grenze oder anschaffungsnah) erhöht die Anschaffungskosten für § 23 EStG;
    # sofort abgezogener Erhaltungsaufwand nicht
    reno_aktiviert = reno - reno_sofort
    zve = zve_schaetzung(tp)
    verlustvortrag = 0.0

    R0 = fin.miete.R
    b = fin.betrieb
    F_monat = fin.betrieb.F  # oben geprüft: nicht None
    v = op.mietausfall_quote
    P = fin.kosten.kaufpreis or 0.0
    wert = P + reno
    kum_cf_vor = kum_cf_nach = 0.0
    eigenkapital = fin.eigenkapital
    rows: list[dict[str, Any]] = []
    irr_flows = [-eigenkapital]  # 0 € bei Vollfinanzierung: irr() startet mit der ersten echten Einzahlung
    for y in range(1, n + 1):
        sl = s1[(y - 1) * 12 : y * 12]
        sl2 = s2[(y - 1) * 12 : y * 12] if s2 else []
        zins = sum(r.zins for r in sl) + sum(r.zins for r in sl2)
        # Sondertilgung ist freiwilliger Vermögensaufbau aus eigenem Geld: Sie mindert die Restschuld (Tilgung), gehört
        # aber nicht zur Kreditrate und nicht zum laufenden Cashflow. Als Auszahlung des Anlegers zählt sie in
        # kumuliertem Cashflow, IRR und Vermögen (``entnahme``) – sonst wäre die Rendite geschönt.
        sonder = sum(r.sondertilgung for r in sl) + sum(r.sondertilgung for r in sl2)
        tilg = sum(r.tilgung + r.sondertilgung for r in sl) + sum(r.tilgung + r.sondertilgung for r in sl2)
        kapitaldienst = zins + tilg - sonder
        rest_d1 = sl[-1].restschuld_ende if sl else 0.0
        rest_d2 = sl2[-1].restschuld_ende if sl2 else 0.0
        rest = rest_d1 + rest_d2
        zinssatz = sl[-1].zinssatz if sl else f.sollzins

        rf = rent_factor(y, ass)
        cf_ = (1 + pr.kostensteigerung_pa) ** (y - 1)
        mw = mplan.im_jahr(y)
        miete = (R0 + mplan.mietplus_bis(y)) * rf * 12
        eff = miete * (1 - v)
        H, W, M, U, S, F = (x * 12 * cf_ for x in (b.H, b.W, b.M, b.U, b.S, F_monat))
        einsparung = mplan.einsparung_bis(y) * cf_
        noi = eff - (H - W) - M - U - S + einsparung
        cf_vor = eff - H - M - U - S - F - kapitaldienst + einsparung - mw.kosten

        if mw.herstellung:
            afa_basis += mw.herstellung
            afa_rest += mw.herstellung
            wert += mw.herstellung
        afa = min(afa_basis * satz, max(afa_rest, 0.0))
        afa_rest -= afa
        # Jahr 1: sofort abziehbarer Erhaltungsaufwand und Geldbeschaffungskosten (Finanzierungsnebenkosten,
        # Bereitstellungszinsen) als Werbungskosten
        einmalig = ((reno_sofort + fin.finanzierungskosten_einmalig) if y == 1 else 0.0) + mw.sofort_abziehbar
        steuer_ergebnis = miete - zins - afa - (H - W) - M - U - S + einsparung - einmalig
        if tp.methode == "progressiv" and zve is not None:
            # § 10d EStG: Verlust über dem zvE wird vorgetragen statt zu verfallen
            zve_eff, verlustvortrag, _ = verlust_verrechnen(zve, steuer_ergebnis, verlustvortrag, pr.startjahr + y - 1)
            wirkung = gesamtsteuer(zve, tp)["gesamt"] - gesamtsteuer(zve_eff, tp)["gesamt"]
        else:
            wirkung = -steuer_ergebnis * tp.grenzsteuersatz_vereinfacht
        cf_nach = cf_vor + wirkung

        wert_beginn = wert
        wert = wert * (1 + pr.wertsteigerung_pa)
        kum_cf_vor += cf_vor - sonder
        kum_cf_nach += cf_nach - sonder
        netto = wert - rest
        rows.append(
            {
                "jahr": y,
                "kalenderjahr": pr.startjahr + y - 1,
                "miete_jahr": miete,
                "miete_monat": miete / 12,
                "effektive_miete": eff,
                "nicht_umlagef_kosten": H - W,
                "weg_ruecklage": W,
                "verwaltung": M,
                "leerstandskosten": U,
                "sonstige_kosten": S,
                "private_ruecklage": F,
                "massnahmen_kosten": mw.kosten,
                "massnahmen_einsparung": einsparung,
                "noi": noi,
                "zinssatz": zinssatz,
                "zinsen": zins,
                "tilgung": tilg,  # inkl. Sondertilgung
                "sondertilgung": sonder,
                "kapitaldienst": kapitaldienst,  # Kreditrate: Zinsen + planmäßige Tilgung (ohne Sondertilgung)
                "restschuld": rest,
                "restschuld_d1": rest_d1,  # Hauptdarlehen
                "restschuld_d2": rest_d2,  # zweites Darlehen (z. B. KfW)
                "cf_vor_steuern": cf_vor,
                "cf_vor_monat": cf_vor / 12,
                "afa": afa,
                # nachträgliche Anschaffungs-/Herstellungskosten dieses Jahres (Basis für den Veräußerungsgewinn)
                "aktivierte_kosten": mw.herstellung + (reno_aktiviert if y == 1 else 0.0),
                "steuerergebnis": steuer_ergebnis,
                "steuerwirkung": wirkung,
                "cf_nach_steuern": cf_nach,
                "cf_nach_monat": cf_nach / 12,
                "entnahme_nach_steuern": cf_nach - sonder,  # was dem Anleger nach Sondertilgung bleibt
                "kum_cf_vor": kum_cf_vor,
                "kum_cf_nach": kum_cf_nach,
                "wert_beginn": wert_beginn,
                "wert": wert,
                "nettovermoegen": netto,
                "vermoegenszuwachs": (wert - wert_beginn) + tilg + cf_nach - sonder,
                "vermoegenszuwachs_ohne_wert": tilg + cf_nach - sonder,
                "ltv": rest / wert if wert else None,
                "dscr": noi / kapitaldienst if kapitaldienst else None,
            }
        )
        if irr_flows:
            irr_flows.append(cf_nach - sonder)
    if irr_flows and rows:
        irr_flows[-1] += rows[-1]["wert"] * (1 - verkaufskosten_quote) - rows[-1]["restschuld"]
    zb = f.zinsbindung_jahre
    ek_irr = irr(irr_flows) if rows else None
    kennz = {
        "restschuld_ende_zinsbindung": rows[zb - 1]["restschuld"] if zb <= len(rows) else None,
        "volltilgung_jahr": next((r["jahr"] for r in rows if r["restschuld"] <= 0.01), None),
        "nettovermoegen_ende": rows[-1]["nettovermoegen"],
        "kum_cf_nach_ende": rows[-1]["kum_cf_nach"],
        "eigenkapitalrendite_irr": ek_irr,
        "irr_hinweis": None
        if ek_irr is not None
        else "IRR nicht definiert: kein Zahlungsstrom mit Einzahlung und späterem Rückfluss.",
        "max_anschlusszins_cf0": max_follow_up_rate(
            rows, zb, f.anschluss_tilgung if not f.anschluss_rate_beibehalten else None
        ),
        **vermoegenszuwachs_kennzahlen(rows),
        **anschluss_kennzahlen(s1, zb, f.anschluss_tilgung),
    }
    if any(r["cf_vor_steuern"] < 0 for r in rows):
        warn.append("In mindestens einem Jahr negativer Cashflow vor Steuern – Liquiditätsreserve einplanen.")
    if any(r["zinssatz"] != f.sollzins for r in rows):
        warn.append(f"Nach {zb} Jahren Anschlusszins {fpct(f.anschlusszins)} angesetzt (Stressannahme, editierbar).")
    return {"zeilen": rows, "kennzahlen": kennz, "warnungen": warn}


def vermoegenszuwachs_kennzahlen(rows: list[dict]) -> dict:
    """Vermögenszuwachs = Wertänderung + Tilgung + Cashflow nach Steuern; „ohne Wert“ = nur Tilgung + Cashflow.

    Jahr 1 und Durchschnitt über den Betrachtungszeitraum (€ pro Jahr).
    """
    if not rows:
        return {}
    n = len(rows)
    return {
        "vermoegenszuwachs_jahr1": rows[0]["vermoegenszuwachs"],
        "vermoegenszuwachs_jahr1_ohne_wert": rows[0]["vermoegenszuwachs_ohne_wert"],
        "vermoegenszuwachs_schnitt": sum(r["vermoegenszuwachs"] for r in rows) / n,
        "vermoegenszuwachs_schnitt_ohne_wert": sum(r["vermoegenszuwachs_ohne_wert"] for r in rows) / n,
    }


def anschluss_kennzahlen(s1: list, zb_jahre: int, anschluss_tilgung: float) -> dict:
    """Hauptdarlehen am Ende der Zinsbindung: Zinssatz für gleiche Rate und Mehrkosten je Prozentpunkt Zins.

    ``zins_gleiche_rate``: bis zu diesem Anschlusszins bleibt die bisherige Rate gleich, wenn danach mindestens
    ``anschluss_tilgung`` der Restschuld getilgt wird (Rate × 12 / Restschuld − Tilgung). ``mehrkosten_je_prozent_monat``:
    jeder Prozentpunkt mehr Zins kostet 1 % der Restschuld pro Jahr, hier je Monat.
    """
    m = zb_jahre * 12
    if zb_jahre < 1 or m > len(s1):
        return {"zins_gleiche_rate": None, "mehrkosten_je_prozent_monat": None, "restschuld_zb_d1": None}
    rest = s1[m - 1].restschuld_ende
    if rest <= EPS:
        return {"zins_gleiche_rate": None, "mehrkosten_je_prozent_monat": 0.0, "restschuld_zb_d1": 0.0}
    rate_jahr = s1[m - 1].rate * 12
    zins = rate_jahr / rest - anschluss_tilgung
    return {
        "zins_gleiche_rate": zins if zins > 0 else None,
        "mehrkosten_je_prozent_monat": 0.01 * rest / 12,
        "restschuld_zb_d1": rest,
    }


def max_follow_up_rate(rows: list[dict], zb_jahre: int, tilgung: float | None) -> float | None:
    """Anschlusszins, bei dem der CF vor Steuern im ersten Jahr nach Zinsbindung genau 0 ist.

    Annahme: Annuität = Restschuld * (i + t). Ohne angegebene Anschlusstilgung wird die
    bisherige Tilgungsquote der Restschuld (t = 1,5 % Standard) verwendet.
    """
    if zb_jahre >= len(rows) or zb_jahre < 1:
        return None
    r = rows[zb_jahre]  # erstes Jahr nach Zinsbindung
    rest = rows[zb_jahre - 1]["restschuld"]
    if rest <= 0:
        return None
    verfuegbar = (
        r["effektive_miete"]
        - r["nicht_umlagef_kosten"]
        - r["weg_ruecklage"]
        - r["verwaltung"]
        - r["leerstandskosten"]
        - r["sonstige_kosten"]
        - r["private_ruecklage"]
    )
    t = tilgung if tilgung is not None else 0.015
    return verfuegbar / rest - t
