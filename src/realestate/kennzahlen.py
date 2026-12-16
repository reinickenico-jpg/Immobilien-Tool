"""Kennzahlen-Übersicht und Meilensteine – eine Rechenstelle für Oberfläche, Bericht und Export.

Die Werte stammen aus dem Rechenkern (``finance``, ``tax``, ``projection``, ``verkauf``); dieses Modul rechnet nur
wenige Kennzahlen zusätzlich aus (Cap Rate, Gesamtkapitalrendite, Eigenkapitalrendite, Eigenkapitalquote,
Eigenkapitalmultiplikator, Amortisationsdauer) und gibt zu jeder Kennzahl Formel und Erklärung aus.

Grundsätze:

- Fehlt eine Eingabe, ist der Wert ``None`` mit Hinweis – nie 0.
- **Realisiert** sind Zahlungen, die tatsächlich fließen (Cashflow nach Steuern, Nettoerlös beim Verkauf).
  **Nicht realisiert** sind Wertsteigerung und Tilgung, solange nicht verkauft wird (Buchvermögen).
- IRR, Kapitalwert und Multiplikator beziehen sich auf einen Verkauf am Ende des Horizonts (``verkauf.berechnen``:
  Verkaufskosten, Vorfälligkeit, Steuer innerhalb der Spekulationsfrist).

Parameter: ``config/defaults.json → kennzahlen``.
"""

from __future__ import annotations

from dataclasses import dataclass

from .config import load_defaults, ziele
from .formatting import eur, num, pct
from .glossar import erklaerung
from .verkauf import ExitErgebnis, Verkauf, entnahme

RENDITE, WIRTSCHAFTLICHKEIT = "Rendite", "Wirtschaftlichkeit"


@dataclass
class Kennzahl:
    gruppe: str
    name: str
    wert: float | None
    einheit: str  # "pct" | "eur" | "eur_monat" | "faktor" | "jahre" | "num"
    formel: str
    erklaerung: str
    hinweis: str = ""  # warum kein Wert (oder Einschränkung)
    eingaben: str = ""  # Eingangsparameter und berücksichtigte Kosten (aus glossar, eine Stelle)


@dataclass
class Meilenstein:
    jahr: int
    kum_cf_nach_steuern: float  # realisiert
    nettoerloes: float  # realisiert bei Verkauf (nach Kosten, Restschuld, Vorfälligkeit, Steuer)
    gesamtergebnis: float  # realisiert bei Verkauf: Nettoerlös + kum. CF − eingesetztes Eigenkapital
    wert: float  # geschätzter Immobilienwert (nicht realisiert)
    wertsteigerung: float  # gegenüber Kaufpreis + Renovierung (nicht realisiert)
    restschuld: float
    tilgung_kum: float  # nicht realisiert, solange nicht verkauft
    equity: float  # Wert − Restschuld (nicht realisiert)
    irr: float | None
    multiplikator: float | None
    dscr: float | None = None  # NOI ÷ Kapitaldienst in diesem Jahr; None = kein Kapitaldienst (schuldenfrei)


def dscr_text(m: Meilenstein) -> str:
    """DSCR für Tabellen und Bericht: Zahl, unter dem Ziel mit Text; ohne Kapitaldienst „schuldenfrei“."""
    if m.dscr is None:
        return "schuldenfrei" if m.restschuld <= 0 else "–"
    ziel = ziele()["dscr_min"]
    return num(m.dscr, 2) + (f" (unter {num(ziel, 2)})" if m.dscr < ziel else "")


def anzeige(k: Kennzahl) -> str:
    """Wert für Tabelle und Bericht; fehlender Wert = „–“."""
    if k.wert is None:
        return "–"
    if k.einheit == "pct":
        return pct(k.wert)
    if k.einheit == "eur":
        return eur(k.wert, 0)
    if k.einheit == "eur_monat":
        return f"{eur(k.wert, 0)} / Monat"
    if k.einheit == "jahre":
        return f"{k.wert:.0f} Jahre"
    return num(k.wert, 2)


def _k(gruppe: str, name: str, wert: float | None, einheit: str, hinweis: str, zusatz: str = "") -> Kennzahl:
    """Kennzahl mit Formel und Erklärung aus ``glossar`` (eine Stelle für Tabelle, ⓘ und Bericht)."""
    e = erklaerung(name)
    if e is None:
        raise KeyError(f"Kennzahl ohne Erklärung in glossar.py: {name}")
    return Kennzahl(gruppe, name, wert, einheit, e.formel, e.bedeutung.rstrip(".") + zusatz + ".", hinweis, e.kosten)


def cfg() -> dict:
    return load_defaults().get("kennzahlen", {})


def _div(z: float | None, n: float | None) -> float | None:
    if z is None or n is None or abs(n) < 1e-9:
        return None
    return z / n


def zahlungen(ek: float, rows: list[dict], bis: int, nettoerloes: float) -> list[float]:
    """Zahlungen des Anlegers: −Eigenkapital heute, CF nach Steuern je Jahr, Nettoerlös im Verkaufsjahr."""
    fl = [-ek] + [entnahme(r) for r in rows[:bis]]
    fl[-1] += nettoerloes
    return fl


def multiplikator(fluss: list[float]) -> float | None:
    """Eigenkapitalmultiplikator = Summe aller Rückflüsse ÷ Summe aller eingesetzten Mittel (EK + Zuschüsse)."""
    rein = sum(-z for z in fluss if z < 0)
    raus = sum(z for z in fluss if z > 0)
    return raus / rein if rein > 1e-9 else None


def amortisation(ek: float, rows: list[dict]) -> tuple[int | None, str]:
    """Erstes Jahr, in dem die realisierten Rückflüsse (CF nach Steuern) Eigenkapital und Zuschüsse decken."""
    stand = -ek
    eingesetzt = ek
    for r in rows:
        cf = entnahme(r)
        if cf < 0:
            eingesetzt -= cf
        stand += cf
        if eingesetzt > 1e-9 and stand >= 0:
            return r["jahr"], "ohne Verkauf, nur realisierte Cashflows nach Steuern"
    if eingesetzt <= 1e-9:
        return None, "kein Eigenkapital gebunden – Amortisation nicht definiert"
    return None, f"innerhalb von {len(rows)} Jahren nicht erreicht (ohne Verkauf)"


def horizont(exit_: ExitErgebnis | None) -> Verkauf | None:
    """Verkauf im Standard-Horizont (``kennzahlen.horizont_jahre``), sonst im letzten Prognosejahr."""
    if not exit_ or not exit_.verkaeufe:
        return None
    h = int(cfg().get("horizont_jahre", 10))
    return next((v for v in exit_.verkaeufe if v.jahr == h), exit_.verkaeufe[-1])


def meilensteine(rows: list[dict], exit_: ExitErgebnis | None) -> list[Meilenstein]:
    """Stand nach den konfigurierten Jahren (Standard 5/10/15/20/30), soweit die Prognose reicht."""
    if not rows or not exit_:
        return []
    je_jahr = {v.jahr: v for v in exit_.verkaeufe}
    start = rows[0]["wert_beginn"]
    out: list[Meilenstein] = []
    for j in cfg().get("meilensteine_jahre", [5, 10, 15, 20, 30]):
        if j > len(rows) or j not in je_jahr:
            continue
        r, v = rows[j - 1], je_jahr[j]
        tilg = sum(x["tilgung"] for x in rows[:j])
        out.append(
            Meilenstein(
                j,
                v.kum_cf_nach,
                v.nettoerloes,
                v.vermoegen - exit_.eigenkapital,
                r["wert"],
                r["wert"] - start,
                r["restschuld"],
                tilg,
                r["wert"] - r["restschuld"],
                v.irr,
                multiplikator(zahlungen(exit_.eigenkapital, rows, j, v.nettoerloes)),
                r.get("dscr"),
            )
        )
    return out


def eigenkapitalrendite_jahr1(f, t) -> float | None:  # noqa: ANN001 – FinanceResult, TaxResult
    """(Cashflow nach Steuern + planmäßige Tilgung) ÷ (Eigenkapital + Reserve) im ersten Jahr; ``None`` ohne
    Eigenkapital oder bei fehlenden Werten. Sondertilgung ist eigenes Geld, kein Ertrag – sie zählt nicht."""
    if t.cf_nach_steuern_monat is None or f.tilgung_jahr1 is None:
        return None
    return _div(t.cf_nach_steuern_monat * 12 + f.tilgung_jahr1 - f.sondertilgung_jahr1, f.coc_nenner)


def uebersicht(a, rows: list[dict], exit_: ExitErgebnis | None) -> list[Kennzahl]:  # noqa: ANN001
    """Alle Kennzahlen mit Formel und Erklärung. ``a`` = ``pipeline.FullAnalysis``."""
    f, t, vr = a.fin, a.tax, a.verhandlung
    invest = f.gesamtkapitalbedarf
    ek = f.coc_nenner
    noi = f.noi_monat * 12 if f.noi_monat is not None else None
    op_nach = f.operativer_ueberschuss_nach_ruecklagen
    cf_vor_fin = op_nach * 12 if op_nach is not None else None
    cf_nach_fin = f.cf_vor_steuern_monat * 12 if f.cf_vor_steuern_monat is not None else None
    cf_nach_st = t.cf_nach_steuern_monat * 12 if t.cf_nach_steuern_monat is not None else None
    ek_rendite = eigenkapitalrendite_jahr1(f, t)
    v = horizont(exit_)
    h_txt = f"Verkauf nach {v.jahr} Jahren" if v else "keine Prognose"
    mult = multiplikator(zahlungen(exit_.eigenkapital, rows, v.jahr, v.nettoerloes)) if v and exit_ else None
    amort, amort_hinweis = amortisation(f.eigenkapital, rows) if rows else (None, "keine Prognose")
    ohne_ek = "kein Eigenkapital eingesetzt – nicht definiert" if ek <= 1e-9 else ""
    ohne_miete = "IST-Miete fehlt" if f.miete.R is None else ""

    R, W = RENDITE, WIRTSCHAFTLICHKEIT
    return [
        _k(R, "Bruttomietrendite", f.bruttorendite, "pct", ohne_miete),
        _k(R, "Nettomietrendite", f.nettorendite_nach_ruecklagen, "pct", ohne_miete),
        _k(R, "Kapitalisierungsrate (Cap Rate)", _div(noi, f.kosten.kaufpreis), "pct", ohne_miete),
        _k(R, "Gesamtkapitalrendite", _div(cf_vor_fin, invest), "pct", ohne_miete),
        _k(R, "Eigenkapitalrendite (Jahr 1)", ek_rendite, "pct", ohne_ek),
        _k(R, "Cash-on-Cash-Return", f.coc, "pct", ohne_ek),
        _k(
            R,
            "Interner Zinsfuß (IRR)",
            v.irr if v else None,
            "pct",
            "" if v and v.irr is not None else (ohne_ek or "nicht berechenbar"),
            zusatz=f" ({h_txt})",
        ),
        _k(R, "Kapitalwert (NPV)", v.npv if v else None, "eur", "" if v else "keine Prognose", zusatz=f" ({h_txt})"),
        _k(
            R,
            "Eigenkapitalmultiplikator",
            mult,
            "faktor",
            "" if mult is not None else (ohne_ek or "nicht berechenbar"),
            zusatz=f" ({h_txt})",
        ),
        _k(W, "Cashflow monatlich (nach Finanzierung)", f.cf_vor_steuern_monat, "eur_monat", ohne_miete),
        _k(W, "Cashflow jährlich (nach Finanzierung)", cf_nach_fin, "eur", ohne_miete),
        _k(W, "Cashflow vor Finanzierung", cf_vor_fin, "eur", ohne_miete),
        _k(W, "Cashflow nach Steuern", cf_nach_st, "eur", ohne_miete),
        _k(W, "Operatives Nettoergebnis (NOI)", noi, "eur", ohne_miete),
        _k(W, "Schuldendienstdeckungsgrad (DSCR)", f.dscr_vor, "faktor", ohne_miete),
        _k(W, "Break-even-Miete", f.break_even_miete, "eur_monat", ""),
        _k(
            W,
            "Break-even-Kaufpreis",
            vr.cf_neutral_vor if vr else None,
            "eur",
            "" if vr and vr.cf_neutral_vor is not None else "nicht berechenbar",
        ),
        _k(W, "Kaufpreisfaktor", f.kaufpreisfaktor, "faktor", ohne_miete),
        _k(W, "Eigenkapitalquote", _div(f.eigenkapital, invest), "pct", ""),
        _k(
            W,
            "Amortisationsdauer",
            float(amort) if amort is not None else None,
            "jahre",
            "" if amort is not None else amort_hinweis,
        ),
    ]
