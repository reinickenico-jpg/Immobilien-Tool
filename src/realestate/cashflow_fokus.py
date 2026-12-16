"""Cashflow im Mittelpunkt: beantwortet die zwei Kernfragen des Käufers.

1. „Wie viel Geld bleibt mir monatlich übrig?“ → :func:`cashflow_kopf` (Betrag, eindeutige Beschriftung, Aufschlüsselung
   Mieteinnahmen − laufende Kosten − Kreditrate).
2. „Wie verändert sich das über die nächsten Jahre?“ → :func:`jahr_vergleich` und :func:`verlauf_kurztext`
   (Ausgangsannahme gegen geänderte Annahme, je Jahr in € pro Monat).

Ohne Streamlit, damit testbar. Hier wird nichts neu gerechnet, nur aus ``FinanceResult`` und den Jahreswerten der
Prognose zusammengestellt. Fehlende Werte bleiben ``None`` und werden als „fehlt“ benannt, nie als 0.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .finance import FinanceResult
from .formatting import eur, pct
from .objekt_dashboard import laufende_kosten_monat
from .verlauf import Jahreswert, cashflow_wende

FEHLT = "fehlt"
MINUS = "−"  # typografisches Minus: gleich breit wie das Plus, gut lesbar
# Unter einem Euro gilt der Cashflow als ausgeglichen (Rundung, keine fachliche Schwelle)
AUSGEGLICHEN_EUR = 0.5

UEBERSCHUSS, ZUSCHUSS, AUSGEGLICHEN, UNBEKANNT = "Überschuss", "Zuschussbedarf", "ausgeglichen", "unbekannt"


def betrag(x: float | None, stellen: int = 0, vorzeichen: bool = True) -> str:
    """Betrag mit Vorzeichen (+/−) und €; ``None`` → „fehlt“. Vorzeichen zusätzlich zur Farbe (nie Farbe allein)."""
    if x is None:
        return FEHLT
    if abs(x) < AUSGEGLICHEN_EUR and stellen == 0:
        return "0 €"
    text = eur(abs(x), stellen)
    if not vorzeichen:
        return text if x >= 0 else MINUS + text
    return ("+" if x >= 0 else MINUS) + text


def art(cf: float | None) -> str:
    if cf is None:
        return UNBEKANNT
    if abs(cf) < AUSGEGLICHEN_EUR:
        return AUSGEGLICHEN
    return UEBERSCHUSS if cf > 0 else ZUSCHUSS


def titel(cf: float | None, steuern: str = "vor Steuern") -> str:
    """Eindeutige Beschriftung: „Monatlicher Überschuss vor Steuern“ bzw. „Monatlicher Zuschussbedarf vor Steuern“."""
    a = art(cf)
    if a == UNBEKANNT:
        return f"Monatlicher Cashflow {steuern} – nicht berechenbar"
    if a == AUSGEGLICHEN:
        return f"Monatlicher Cashflow {steuern} – ausgeglichen"
    return f"Monatlicher {a} {steuern}"


def erklaerung(cf: float | None) -> str:
    """Ein Satz in Alltagssprache zum Betrag (Text zusätzlich zu Farbe und Vorzeichen)."""
    a = art(cf)
    if a == UNBEKANNT:
        return "Es fehlen Angaben – siehe Aufschlüsselung."
    if a == AUSGEGLICHEN:
        return "Die Immobilie trägt sich gerade selbst."
    assert cf is not None
    if a == UEBERSCHUSS:
        return f"Gewinn: Dir bleiben jeden Monat {eur(cf, 0)} übrig."
    return f"Verlust: Du zahlst jeden Monat {eur(-cf, 0)} aus eigener Tasche dazu."


@dataclass(frozen=True)
class Position:
    name: str
    betrag: float | None  # vorzeichenrichtig: Einnahmen positiv, Ausgaben negativ (€/Monat)
    erlaeuterung: str


@dataclass(frozen=True)
class CashflowKopf:
    titel: str
    betrag: float | None  # €/Monat vor Steuern
    art: str  # UEBERSCHUSS | ZUSCHUSS | AUSGEGLICHEN | UNBEKANNT
    erklaerung: str
    positionen: list[Position]
    nach_steuern: float | None  # €/Monat, laufend
    fehlend: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return betrag(self.betrag)


def cashflow_kopf(f: FinanceResult, cf_nach_steuern: float | None = None) -> CashflowKopf:
    """Monatlicher Cashflow vor Steuern mit Aufschlüsselung aus der Analyse. Die drei Positionen ergeben genau den
    Betrag (Mieteinnahmen − laufende Kosten − Kreditrate = Cashflow vor Steuern; geprüft in den Tests)."""
    return kopf_aus_werten(
        f.miete.R, laufende_kosten_monat(f), f.rate, f.cf_vor_steuern_monat, cf_nach_steuern, darlehen=f.darlehen
    )


def kopf_aus_werten(
    miete: float | None,
    kosten: float | None,
    rate: float | None,
    cf: float | None,
    cf_nach_steuern: float | None = None,
    darlehen: float | None = 0.0,
) -> CashflowKopf:
    """Wie :func:`cashflow_kopf`, aus Einzelwerten (Investmentrechner). Beträge €/Monat, Kosten und Rate positiv."""
    positionen = [
        Position("Mieteinnahmen", miete, "Kaltmiete laut Mietvertrag (IST), vermietete Einheiten"),
        Position(
            "Laufende Kosten",
            None if kosten is None else -kosten,
            "nicht umlagefähiges Hausgeld inkl. WEG-Rücklage, eigene Rücklage, Verwaltung, Mietausfall, Sonstiges",
        ),
        Position("Kreditrate", None if rate is None else -rate, "Zins und Tilgung (Tilgung baut Vermögen auf)"),
    ]
    fehlend = []
    if miete is None:
        fehlend.append("IST-Kaltmiete (unter „Objekt erfassen → Einheiten“)")
    elif kosten is None:
        fehlend.append("laufende Kosten (Hausgeld, Rücklage)")
    if rate is None or darlehen is None:
        fehlend.append("Kaufpreis bzw. Darlehen (für die Kreditrate)")
    return CashflowKopf(titel(cf), cf, art(cf), erklaerung(cf), positionen, cf_nach_steuern, fehlend)


@dataclass(frozen=True)
class Nebenwert:
    name: str
    wert: str
    zusatz: str = ""


def nebenwerte(f: FinanceResult, cf_nach_steuern: float | None, zinsbindung_jahre: int) -> list[Nebenwert]:
    """Weitere Kennzahlen, die optisch zurücktreten (Eigenkapital, Restschuld …)."""
    schulden = None if f.darlehen is None else f.darlehen + f.darlehen2
    return [
        Nebenwert("Nach Steuern", betrag(cf_nach_steuern), "€/Monat, laufend, geschätzt"),
        Nebenwert("Eigenkapital", eur(f.eigenkapital, 0), "einmalig"),
        Nebenwert("Darlehen", eur(schulden, 0, FEHLT), "Summe aller Darlehen"),
        Nebenwert(
            f"Restschuld nach {zinsbindung_jahre} Jahren", eur(f.restschuld_zinsbindung, 0, FEHLT), "Ende Zinsbindung"
        ),
        Nebenwert("Nettomietrendite", pct(f.nettorendite_nach_ruecklagen, 2, FEHLT), "pro Jahr"),
    ]


# --- Entwicklung über die Jahre ---------------------------------------------------------------------------------


def monat(x: float) -> float:
    return x / 12


@dataclass(frozen=True)
class Vergleichszeile:
    kennzahl: str
    einheit: str
    basis: float | None
    neu: float | None

    @property
    def unterschied(self) -> float | None:
        return None if self.basis is None or self.neu is None else self.neu - self.basis


def _jahr(werte: list[Jahreswert], jahr: int) -> Jahreswert | None:
    return next((w for w in werte if w.jahr == jahr), None)


def jahr_vergleich(basis: list[Jahreswert], neu: list[Jahreswert], jahr: int) -> list[Vergleichszeile]:
    """Genaue Beträge eines Jahres: Ausgangsannahme gegen geänderte Annahme (€/Monat, Restschuld in €)."""
    b, n = _jahr(basis, jahr), _jahr(neu, jahr)

    def m(w: Jahreswert | None, feld: str, vz: float = 1.0) -> float | None:
        return None if w is None else vz * getattr(w, feld) / 12

    return [
        Vergleichszeile("Mieteinnahmen", "€/Monat", m(b, "miete"), m(n, "miete")),
        Vergleichszeile("Laufende Kosten", "€/Monat", m(b, "laufende_kosten", -1), m(n, "laufende_kosten", -1)),
        Vergleichszeile("Kreditrate", "€/Monat", m(b, "kreditrate", -1), m(n, "kreditrate", -1)),
        Vergleichszeile("Cashflow vor Steuern", "€/Monat", m(b, "cf_vor_steuern"), m(n, "cf_vor_steuern")),
        Vergleichszeile("Cashflow nach Steuern", "€/Monat", m(b, "cf_nach_steuern"), m(n, "cf_nach_steuern")),
        Vergleichszeile(
            "Restschuld (Jahresende)",
            "€",
            None if b is None else b.restschuld,
            None if n is None else n.restschuld,
        ),
    ]


def erstes_positives_jahr(werte: list[Jahreswert]) -> int | None:
    """Erstes Jahr mit Cashflow vor Steuern ≥ 0 im Zeitraum (``None`` = nie)."""
    return cashflow_wende(werte).erstes_jahr


def verlauf_kurztext(basis: list[Jahreswert], neu: list[Jahreswert], jahr: int, geaendert: bool) -> str:
    """Ein Satz zum gewählten Jahr, z. B. „Jahr 10: Zuschussbedarf −412 €/Monat (vorher −455 €, +43 €)“."""
    zeilen = {z.kennzahl: z for z in jahr_vergleich(basis, neu, jahr)}
    cf = zeilen["Cashflow vor Steuern"]
    if cf.neu is None:
        return f"Jahr {jahr} liegt außerhalb des gewählten Zeitraums."
    text = f"Jahr {jahr}: {art(cf.neu)} {betrag(cf.neu)} pro Monat vor Steuern"
    if geaendert and cf.basis is not None and cf.unterschied is not None:
        text += f" (mit Ausgangsannahme {betrag(cf.basis)}, Unterschied {betrag(cf.unterschied)})"
    return text + "."


def wende_text(werte: list[Jahreswert]) -> str:
    jahr = erstes_positives_jahr(werte)
    if jahr is None:
        return f"Im gewählten Zeitraum ({len(werte)} Jahre) wird der Cashflow vor Steuern nicht positiv."
    if jahr == 1:
        return "Der Cashflow vor Steuern ist von Anfang an positiv."
    return f"Ab Jahr {jahr} ist der Cashflow vor Steuern erstmals positiv."


@dataclass(frozen=True)
class Abweichung:
    name: str
    erfasst: str
    jetzt: str


def szenario_titel(abweichungen: list[Abweichung]) -> str:
    """Welches Szenario gerade angezeigt wird (oben auf der Seite)."""
    if not abweichungen:
        return "Erfasste Daten und Standardannahmen"
    return "Eigene Annahmen (" + ", ".join(a.name for a in abweichungen) + ")"


def abweichungen(
    kaufpreis: tuple[float | None, float | None],
    miet_delta: float,
    mietsteigerung: tuple[float, float],
    kostensteigerung: tuple[float, float],
    eigenkapital: tuple[float, float],
) -> list[Abweichung]:
    """Was vom Erfassten bzw. den gespeicherten Annahmen abweicht (Paare: (erfasst, jetzt))."""
    out: list[Abweichung] = []
    if kaufpreis[0] and kaufpreis[1] is not None and abs(kaufpreis[1] - kaufpreis[0]) >= AUSGEGLICHEN_EUR:
        out.append(Abweichung("Kaufpreis", eur(kaufpreis[0], 0), eur(kaufpreis[1], 0)))
    if miet_delta:
        out.append(Abweichung("Miete heute", "wie erfasst", f"{miet_delta * 100:+.0f} %".replace("-", MINUS)))
    for name, (alt, neu) in (("Mietsteigerung", mietsteigerung), ("Kostensteigerung", kostensteigerung)):
        if abs(neu - alt) > 1e-9:
            out.append(Abweichung(name, f"{pct(alt, 1)} pro Jahr", f"{pct(neu, 1)} pro Jahr"))
    if abs(eigenkapital[1] - eigenkapital[0]) >= AUSGEGLICHEN_EUR:
        out.append(Abweichung("Eigenkapital", eur(eigenkapital[0], 0), eur(eigenkapital[1], 0)))
    return out
