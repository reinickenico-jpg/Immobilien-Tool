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

from .config import load_defaults
from .formatting import eur, num, pct
from .verkauf import ExitErgebnis, Verkauf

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


def cfg() -> dict:
    return load_defaults().get("kennzahlen", {})


def _div(z: float | None, n: float | None) -> float | None:
    if z is None or n is None or abs(n) < 1e-9:
        return None
    return z / n


def zahlungen(ek: float, rows: list[dict], bis: int, nettoerloes: float) -> list[float]:
    """Zahlungen des Anlegers: −Eigenkapital heute, CF nach Steuern je Jahr, Nettoerlös im Verkaufsjahr."""
    fl = [-ek] + [r["cf_nach_steuern"] for r in rows[:bis]]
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
        cf = r["cf_nach_steuern"]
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
            )
        )
    return out


def uebersicht(a, rows: list[dict], exit_: ExitErgebnis | None) -> list[Kennzahl]:  # noqa: ANN001
    """Alle Kennzahlen mit Formel und Erklärung. ``a`` = ``pipeline.FullAnalysis``."""
    f, t, vr = a.fin, a.tax, a.verhandlung
    K = f.kosten.gesamt
    invest = K + (f.renovierung or 0.0) if K is not None else None
    ek = f.coc_nenner
    noi = f.noi_monat * 12 if f.noi_monat is not None else None
    op_nach = f.operativer_ueberschuss_nach_ruecklagen
    cf_vor_fin = op_nach * 12 if op_nach is not None else None
    cf_nach_fin = f.cf_vor_steuern_monat * 12 if f.cf_vor_steuern_monat is not None else None
    cf_nach_st = t.cf_nach_steuern_monat * 12 if t.cf_nach_steuern_monat is not None else None
    ek_rendite = None
    if cf_nach_st is not None and f.tilgung_jahr1 is not None:
        ek_rendite = _div(cf_nach_st + f.tilgung_jahr1, ek)
    v = horizont(exit_)
    h_txt = f"Verkauf nach {v.jahr} Jahren" if v else "keine Prognose"
    mult = multiplikator(zahlungen(exit_.eigenkapital, rows, v.jahr, v.nettoerloes)) if v and exit_ else None
    amort, amort_hinweis = amortisation(f.eigenkapital, rows) if rows else (None, "keine Prognose")
    ohne_ek = "kein Eigenkapital eingesetzt – nicht definiert" if ek <= 1e-9 else ""
    ohne_miete = "IST-Miete fehlt" if f.miete.R is None else ""

    R, W = RENDITE, WIRTSCHAFTLICHKEIT
    return [
        Kennzahl(
            R,
            "Bruttomietrendite",
            f.bruttorendite,
            "pct",
            "IST-Jahreskaltmiete ÷ Kaufpreis",
            "Schneller Marktvergleich ohne Kosten und Finanzierung.",
            ohne_miete,
        ),
        Kennzahl(
            R,
            "Nettomietrendite",
            f.nettorendite_nach_ruecklagen,
            "pct",
            "(Miete nach Ausfall − nicht umlagefähige Kosten − Rücklagen) × 12 ÷ Kaufpreis inkl. Nebenkosten",
            "Was nach allen Eigentümerkosten vom eingesetzten Gesamtpreis übrig bleibt – vor Finanzierung.",
            ohne_miete,
        ),
        Kennzahl(
            R,
            "Kapitalisierungsrate (Cap Rate)",
            _div(noi, f.kosten.kaufpreis),
            "pct",
            "NOI ÷ Kaufpreis",
            "Internationaler Vergleichswert: Reinertrag vor Rücklagen und Finanzierung im Verhältnis zum Preis.",
            ohne_miete,
        ),
        Kennzahl(
            R,
            "Gesamtkapitalrendite",
            _div(cf_vor_fin, invest),
            "pct",
            "Cashflow vor Finanzierung ÷ Gesamtinvestition (Kaufpreis + Nebenkosten + Renovierung)",
            "Rendite des gesamten eingesetzten Kapitals, egal ob Eigen- oder Fremdkapital.",
            ohne_miete,
        ),
        Kennzahl(
            R,
            "Eigenkapitalrendite (Jahr 1)",
            ek_rendite,
            "pct",
            "(Cashflow nach Steuern + Tilgung) ÷ (Eigenkapital + Reserve)",
            "Vermögenszuwachs im ersten Jahr auf das eigene Geld – Tilgung ist Vermögen, aber erst beim "
            "Verkauf realisiert. Ohne Wertsteigerung.",
            ohne_ek,
        ),
        Kennzahl(
            R,
            "Cash-on-Cash-Return",
            f.coc,
            "pct",
            "Cashflow vor Steuern × 12 ÷ (Eigenkapital + Reserve)",
            "Wie viel Bargeld das eigene Geld im ersten Jahr zurückbringt.",
            ohne_ek,
        ),
        Kennzahl(
            R,
            "Interner Zinsfuß (IRR)",
            v.irr if v else None,
            "pct",
            "Zinssatz, bei dem der Kapitalwert aller Zahlungen 0 ist",
            f"Jährliche Verzinsung des eigenen Geldes über die ganze Haltedauer ({h_txt}, nach Steuern).",
            "" if v and v.irr is not None else (ohne_ek or "nicht berechenbar"),
        ),
        Kennzahl(
            R,
            "Kapitalwert (NPV)",
            v.npv if v else None,
            "eur",
            "Summe der abgezinsten Zahlungen (−EK, Cashflows nach Steuern, Nettoerlös)",
            f"Positiv = besser als die Alternativanlage zum Diskontsatz ({h_txt}).",
            "" if v else "keine Prognose",
        ),
        Kennzahl(
            R,
            "Eigenkapitalmultiplikator",
            mult,
            "faktor",
            "Summe aller Rückflüsse ÷ eingesetzte Mittel",
            f"Wie oft das eingesetzte Geld zurückkommt ({h_txt}); 2,0 = verdoppelt, ohne Zeitwert.",
            "" if mult is not None else (ohne_ek or "nicht berechenbar"),
        ),
        Kennzahl(
            W,
            "Cashflow monatlich (nach Finanzierung)",
            f.cf_vor_steuern_monat,
            "eur_monat",
            "Miete nach Ausfall − Eigentümerkosten − Rücklagen − Kreditrate",
            "Was jeden Monat auf dem Konto bleibt oder zugeschossen werden muss – vor Steuern.",
            ohne_miete,
        ),
        Kennzahl(
            W,
            "Cashflow jährlich (nach Finanzierung)",
            cf_nach_fin,
            "eur",
            "Cashflow monatlich × 12",
            "Jahreswert, vor Steuern.",
            ohne_miete,
        ),
        Kennzahl(
            W,
            "Cashflow vor Finanzierung",
            cf_vor_fin,
            "eur",
            "NOI − WEG-Zuführung − private Rücklage",
            "Überschuss der Immobilie ohne Kredit – zeigt, ob das Objekt sich selbst trägt.",
            ohne_miete,
        ),
        Kennzahl(
            W,
            "Cashflow nach Steuern",
            cf_nach_st,
            "eur",
            "Cashflow nach Finanzierung − Steuer (+ Erstattung)",
            "Jahreswert inklusive geschätzter Steuerwirkung (vereinfachte Schätzung, keine Steuerberatung).",
            ohne_miete,
        ),
        Kennzahl(
            W,
            "Operatives Nettoergebnis (NOI)",
            noi,
            "eur",
            "Miete nach Ausfall − nicht umlagefähige Kosten (ohne WEG-Zuführung) − Verwaltung − Leerstand",
            "Reinertrag vor Rücklagen und Finanzierung – Basis für DSCR und Cap Rate.",
            ohne_miete,
        ),
        Kennzahl(
            W,
            "Schuldendienstdeckungsgrad (DSCR)",
            f.dscr_vor,
            "faktor",
            "NOI ÷ Kreditrate",
            "Wie oft der Reinertrag die Rate deckt; Banken wollen meist mindestens 1,2.",
            ohne_miete,
        ),
        Kennzahl(
            W,
            "Break-even-Miete",
            f.break_even_miete,
            "eur_monat",
            "(Eigentümerkosten + Rücklagen + Rate) ÷ (1 − Mietausfallquote)",
            "Miete pro Monat, ab der der Cashflow vor Steuern nicht negativ ist.",
            "",
        ),
        Kennzahl(
            W,
            "Break-even-Kaufpreis",
            vr.cf_neutral_vor if vr else None,
            "eur",
            "Kaufpreis, bei dem der Cashflow vor Steuern genau 0 ist",
            "Preisobergrenze für ein Objekt, das sich ohne Zuschuss trägt (gleiche Finanzierung).",
            "" if vr and vr.cf_neutral_vor is not None else "nicht berechenbar",
        ),
        Kennzahl(
            W,
            "Kaufpreisfaktor",
            f.kaufpreisfaktor,
            "faktor",
            "Kaufpreis ÷ IST-Jahreskaltmiete",
            "Wie viele Jahresmieten der Preis kostet – Kehrwert der Bruttomietrendite.",
            ohne_miete,
        ),
        Kennzahl(
            W,
            "Eigenkapitalquote",
            _div(f.eigenkapital, invest),
            "pct",
            "Eigenkapital ÷ Gesamtinvestition",
            "Anteil des eigenen Geldes an der Gesamtinvestition.",
            "",
        ),
        Kennzahl(
            W,
            "Amortisationsdauer",
            float(amort) if amort is not None else None,
            "jahre",
            "Erstes Jahr, in dem die kumulierten Cashflows nach Steuern das eingesetzte Geld decken",
            "Wann das eigene Geld ohne Verkauf zurück ist.",
            "" if amort is not None else amort_hinweis,
        ),
    ]
