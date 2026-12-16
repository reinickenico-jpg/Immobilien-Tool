"""Erklärungen zu den Finanzkennzahlen – eine Stelle für Info-Symbole (ⓘ), Kennzahlen-Tabelle, Bericht und Hilfe.

Je Kennzahl: Bedeutung, Formel, berücksichtigte Kosten, Einordnung und Grenzen. Grenzwerte in der Einordnung
kommen aus ``config/defaults.json → ampel`` (keine zweite Kopie im Text). ``tests/test_glossar.py`` prüft, dass
jede Kennzahl der Kennzahlen-Übersicht hier erklärt ist und in ``HILFE.md`` vorkommt.
"""

from __future__ import annotations

from dataclasses import dataclass

from .config import load_defaults
from .formatting import eur, num, pct


@dataclass(frozen=True)
class Erklaerung:
    bedeutung: str
    formel: str
    kosten: str  # was eingerechnet ist (und was nicht)
    einordnung: str  # wie man den Wert liest
    grenzen: str  # was die Kennzahl nicht zeigt


def _ampel(key: str) -> dict[str, float]:
    return load_defaults().get("ampel", {}).get(key, {})


def _schwellen_pct(key: str) -> str:
    a = _ampel(key)
    if not a:
        return ""
    return f" Im Tool: ab {pct(a['gruen'], 1)} grün, unter {pct(a['rot'], 1)} rot (Einstellungen → Zielwerte)."


def _schwellen_faktor(key: str) -> str:
    a = _ampel(key)
    if not a:
        return ""
    return f" Im Tool: ab {num(a['gruen'], 2)} grün, unter {num(a['rot'], 2)} rot."


def _schwellen_eur(key: str) -> str:
    a = _ampel(key)
    if not a:
        return ""
    return f" Im Tool: ab {eur(a['gruen'], 0)} grün, unter {eur(a['rot'], 0)} rot."


_KOSTEN_EIGENTUEMER = (
    "nicht umlagefähiges Hausgeld (inkl. Zuführung zur WEG-Rücklage), private Instandhaltungsrücklage, "
    "Mietverwaltung, sonstige Eigentümerkosten, Mietausfall/Leerstand"
)


def eintraege() -> dict[str, Erklaerung]:
    """Alle Erklärungen; Schlüssel = Name der Kennzahl wie in Oberfläche und Kennzahlen-Übersicht."""
    return {
        "Gesamtinvestition": Erklaerung(
            "Alles, was der Kauf kostet, bevor die erste Miete fließt.",
            "Kaufpreis + Erwerbsnebenkosten + Renovierung + Finanzierungsnebenkosten",
            "Grunderwerbsteuer je Bundesland, Notar, Grundbuch, Maklerprovision, weitere Erwerbskosten, Renovierung "
            "sofort, Bereitstellungszinsen und Finanzierungskosten",
            "Basis für Eigenkapitalbedarf und Darlehen (die Nettomietrendite rechnet mit Kaufpreis inkl. Nebenkosten).",
            "Spätere Sanierungen und Sonderumlagen sind nicht enthalten (Maßnahmenplan, WEG & Sonderumlagen).",
        ),
        "Eigenkapitalbedarf": Erklaerung(
            "Eigenes Geld, das du beim Kauf einsetzen musst.",
            "Gesamtinvestition − Darlehen",
            "Nebenkosten, nicht finanzierte Renovierung und Finanzierungskosten",
            "Viele Banken erwarten, dass mindestens die Erwerbsnebenkosten aus Eigenkapital kommen.",
            "Ohne Liquiditätsreserve für Reparaturen und Leerstand – die kommt zusätzlich dazu.",
        ),
        "Finanzierungsmodus": Erklaerung(
            "Legt fest, wie viel Eigenkapital in den Kauf geht und wie viel die Bank finanziert.",
            "Kaufpreis: Eigenkapital = Erwerbskosten − Kaufpreis; Vollfinanzierung: 0 €; individuell: deine Eingabe",
            "Erwerbsnebenkosten (Grunderwerbsteuer, Notar, Grundbuch, Makler, weitere); Renovierung und "
            "Finanzierungskosten kommen je nach Einstellung dazu",
            "Projektstandard für neue Analysen: Die Bank finanziert den Kaufpreis, die Nebenkosten zahlst du selbst.",
            "Ob eine Bank so finanziert, hängt von Bonität und Beleihungswert ab – mit dem Bankangebot abgleichen.",
        ),
        "Kreditrate": Erklaerung(
            "Monatliche Zahlung an die Bank.",
            "Darlehen × (Sollzins + Anfangstilgung) ÷ 12, je Darlehen",
            "Zins und Tilgung; kein Hausgeld, keine Rücklagen",
            "Bleibt während der Zinsbindung gleich; der Zinsanteil sinkt, der Tilgungsanteil steigt.",
            "Nach der Zinsbindung hängt die Rate vom dann gültigen Anschlusszins ab.",
        ),
        "Bruttomietrendite": Erklaerung(
            "Schneller Marktvergleich: wie viel Jahresmiete der Kaufpreis bringt.",
            "IST-Jahreskaltmiete ÷ Kaufpreis",
            "keine – weder Nebenkosten noch Eigentümerkosten oder Finanzierung",
            "Höher ist besser; gut zum Vorsortieren von Inseraten." + _schwellen_pct("bruttorendite"),
            "Überschätzt die echte Rendite, weil Kosten fehlen; mit Marktmiete statt IST-Miete wird sie geschönt.",
        ),
        "Nettomietrendite": Erklaerung(
            "Was nach allen laufenden Eigentümerkosten vom eingesetzten Gesamtpreis übrig bleibt – vor Finanzierung.",
            "(Miete nach Ausfall − nicht umlagefähige Kosten − Rücklagen) × 12 ÷ Kaufpreis inkl. Nebenkosten",
            _KOSTEN_EIGENTUEMER + "; Erwerbsnebenkosten im Nenner",
            "Aussagekräftiger als die Bruttomietrendite." + _schwellen_pct("nettorendite_nach_ruecklagen"),
            "Ohne Finanzierung, Steuern und Wertentwicklung; Sonderumlagen nur über die Rücklage.",
        ),
        "Kapitalisierungsrate (Cap Rate)": Erklaerung(
            "Internationaler Vergleichswert des Reinertrags zum Preis.",
            "NOI ÷ Kaufpreis",
            "nicht umlagefähige Kosten ohne WEG-Zuführung, Verwaltung, Leerstand; keine Rücklagen",
            "Höher = günstiger gekauft im Verhältnis zum Reinertrag.",
            "Ohne Nebenkosten, Rücklagen und Finanzierung – nicht mit der Nettomietrendite verwechseln.",
        ),
        "Gesamtkapitalrendite": Erklaerung(
            "Rendite des gesamten eingesetzten Kapitals, egal ob Eigen- oder Fremdkapital.",
            "Cashflow vor Finanzierung ÷ Gesamtkapitalbedarf",
            _KOSTEN_EIGENTUEMER,
            "Liegt sie über dem Sollzins, lohnt sich Fremdkapital (Hebel).",
            "Ohne Steuern und Wertentwicklung.",
        ),
        "Eigenkapitalrendite (Jahr 1)": Erklaerung(
            "Vermögenszuwachs im ersten Jahr auf das eigene Geld.",
            "(Cashflow nach Steuern + planmäßige Tilgung) ÷ (Eigenkapital + Reserve)",
            "alle laufenden Kosten, Kreditrate, geschätzte Steuerwirkung; Tilgung zählt als Vermögen",
            "Zeigt den Hebel des Kredits; Tilgung ist Vermögen, aber erst beim Verkauf realisiert."
            + _schwellen_pct("eigenkapitalrendite"),
            "Ohne Wertsteigerung; bei sehr wenig Eigenkapital extrem hoch und wenig aussagekräftig.",
        ),
        "Cash-on-Cash-Return": Erklaerung(
            "Wie viel Bargeld das eigene Geld im ersten Jahr zurückbringt.",
            "Cashflow vor Steuern × 12 ÷ (Eigenkapital + Reserve)",
            "alle laufenden Kosten und die Kreditrate, keine Steuern",
            "Positiv = das Objekt zahlt Geld aus; negativ = du schießt zu.",
            "Ohne Tilgung, Steuer und Wertentwicklung; ohne Eigenkapital nicht definiert.",
        ),
        "Interner Zinsfuß (IRR)": Erklaerung(
            "Jährliche Verzinsung des eigenen Geldes über die ganze Haltedauer bis zum Verkauf.",
            "Zinssatz, bei dem der Kapitalwert aller Zahlungen 0 ist",
            "Eigenkapital, Cashflows nach Steuern je Jahr, Nettoerlös beim Verkauf (nach Verkaufskosten, Restschuld, "
            "Vorfälligkeit und Steuer innerhalb der Spekulationsfrist)",
            "Mit Alternativen vergleichen (z. B. ETF-Rendite nach Steuern).",
            "Hängt stark an Wertsteigerung und Verkaufsjahr; ist eine Prognose, keine Zusage.",
        ),
        "Kapitalwert (NPV)": Erklaerung(
            "Heutiger Wert aller künftigen Zahlungen, abgezinst mit der Rendite einer Alternativanlage.",
            "Summe der abgezinsten Zahlungen (−EK, Cashflows nach Steuern, Nettoerlös)",
            "wie beim IRR",
            "Positiv = besser als die Alternativanlage zum Diskontsatz.",
            "Ergebnis hängt vom gewählten Diskontsatz ab (Einstellungen → Exit).",
        ),
        "Eigenkapitalmultiplikator": Erklaerung(
            "Wie oft das eingesetzte Geld bis zum Verkauf zurückkommt.",
            "Summe aller Rückflüsse ÷ eingesetzte Mittel",
            "Cashflows nach Steuern und Nettoerlös; Zuschüsse zählen als eingesetzt",
            "2,0 = Geld verdoppelt.",
            "Ohne Zeitwert des Geldes – 2,0 nach 5 Jahren ist viel besser als nach 25 Jahren.",
        ),
        "Cashflow monatlich (nach Finanzierung)": Erklaerung(
            "Was jeden Monat auf dem Konto bleibt oder zugeschossen werden muss – vor Steuern.",
            "Miete nach Ausfall − Eigentümerkosten − Rücklagen − Kreditrate",
            _KOSTEN_EIGENTUEMER + ", Zins und Tilgung",
            "Positiv = trägt sich selbst. Tilgung ist zwar Ausgabe, baut aber Vermögen auf."
            + _schwellen_eur("cf_vor_steuern_monat").replace(" rot.", " rot (je Monat)."),
            "Ohne Steuerwirkung und ohne einmalige Kosten (Sonderumlagen, Sanierungen).",
        ),
        "Cashflow jährlich (nach Finanzierung)": Erklaerung(
            "Jahreswert des monatlichen Cashflows, vor Steuern.",
            "Cashflow monatlich × 12",
            _KOSTEN_EIGENTUEMER + ", Zins und Tilgung",
            "Wie der Monatswert, auf das Jahr gerechnet.",
            "Ohne Steuerwirkung und einmalige Kosten.",
        ),
        "Cashflow vor Finanzierung": Erklaerung(
            "Überschuss der Immobilie ohne Kredit – zeigt, ob das Objekt sich selbst trägt.",
            "NOI − WEG-Zuführung − private Rücklage",
            _KOSTEN_EIGENTUEMER,
            "Negativ = das Objekt kostet schon ohne Kredit Geld.",
            "Ohne Finanzierung und Steuern.",
        ),
        "Cashflow nach Steuern": Erklaerung(
            "Cashflow inklusive geschätzter Steuerwirkung aus AfA, Zinsen und Werbungskosten.",
            "Cashflow nach Finanzierung − Steuer (+ Erstattung)",
            "alle laufenden Kosten, Kreditrate, Steuer mit deinem Steuerprofil; eine sofort abziehbare Renovierung "
            "wirkt nur einmal im Jahr 1 und steht getrennt",
            "Eine Erstattung kommt meist einmal im Jahr mit dem Steuerbescheid, nicht monatlich."
            + _schwellen_eur("cf_nach_steuern_monat").replace(" rot.", " rot (je Monat)."),
            "Vereinfachte Schätzung, keine Steuerberatung.",
        ),
        "Operatives Nettoergebnis (NOI)": Erklaerung(
            "Reinertrag vor Rücklagen und Finanzierung – Basis für DSCR und Cap Rate.",
            "Miete nach Ausfall − nicht umlagefähige Kosten (ohne WEG-Zuführung) − Verwaltung − Leerstand",
            "laufende Eigentümerkosten ohne Rücklagen",
            "Je höher, desto mehr Spielraum für Rate und Rücklagen.",
            "Ohne Rücklagen – reicht allein nicht für die Kaufentscheidung.",
        ),
        "Schuldendienstdeckungsgrad (DSCR)": Erklaerung(
            "Wie oft der Reinertrag die Kreditrate deckt.",
            "NOI ÷ Kreditrate",
            "laufende Eigentümerkosten ohne Rücklagen; Zins und Tilgung",
            "Unter 1 reicht der Reinertrag nicht für die Rate; Banken wollen meist mehr."
            + _schwellen_faktor("dscr_vor"),
            "Ohne Rücklagen und Steuern.",
        ),
        "Break-even-Miete": Erklaerung(
            "Miete pro Monat, ab der der Cashflow vor Steuern nicht negativ ist.",
            "(Eigentümerkosten + Rücklagen + Rate) ÷ (1 − Mietausfallquote)",
            _KOSTEN_EIGENTUEMER + ", Kreditrate",
            "Mit der Marktmiete vergleichen: liegt sie darunter, ist Zuschuss dauerhaft.",
            "Gilt für die aktuelle Finanzierung; nach der Zinsbindung ändert sich die Rate.",
        ),
        "Break-even-Kaufpreis": Erklaerung(
            "Kaufpreis, bei dem der Cashflow vor Steuern genau 0 ist.",
            "Kaufpreis, bei dem Cashflow vor Steuern = 0 (gleiche Finanzierung)",
            "alle laufenden Kosten, Nebenkosten und die Rate zum Preis",
            "Preisobergrenze für ein Objekt, das sich ohne Zuschuss trägt.",
            "Sagt nichts über Lage, Zustand oder Marktwert.",
        ),
        "Kaufpreisfaktor": Erklaerung(
            "Wie viele Jahresmieten der Preis kostet.",
            "Kaufpreis ÷ IST-Jahreskaltmiete",
            "keine",
            "Niedriger = günstiger; Kehrwert der Bruttomietrendite.",
            "Ohne Kosten; regional sehr unterschiedlich.",
        ),
        "Eigenkapitalquote": Erklaerung(
            "Anteil des eigenen Geldes am Gesamtkapitalbedarf.",
            "Eigenkapital ÷ Gesamtkapitalbedarf",
            "Gesamtinvestition im Nenner",
            "Höher = sicherer und meist bessere Zinsen, aber weniger Hebel.",
            "Sagt nichts über die Rendite.",
        ),
        "Amortisationsdauer": Erklaerung(
            "Wann das eigene Geld ohne Verkauf zurück ist.",
            "Erstes Jahr, in dem die kumulierten Cashflows nach Steuern das eingesetzte Geld decken",
            "Cashflows nach Steuern; Zuschüsse erhöhen das eingesetzte Geld",
            "Kürzer ist besser.",
            "Ohne Verkauf und ohne Wertsteigerung.",
        ),
        "Investment-Score": Erklaerung(
            "Gesamtbewertung 0–100 aus Wirtschaftlichkeit, Lage, Zustand und Risiken.",
            "Gewichteter Mittelwert der Teilbewertungen; Kriterien ohne Daten zählen nicht mit",
            "Gewichte aus den Einstellungen (Vergleich)",
            "Zum Vergleichen mehrerer Objekte; die Vollständigkeit steht daneben.",
            "Ersetzt keine Besichtigung und keine Prüfung der Unterlagen.",
        ),
    }


def erklaerung(name: str) -> Erklaerung | None:
    return eintraege().get(name)


def hilfe_text(name: str) -> str | None:
    """Markdown für das Info-Symbol (ⓘ) an Kennzahlen; ``None``, wenn die Kennzahl nicht erklärt ist."""
    e = erklaerung(name)
    if e is None:
        return None
    return (
        f"**Bedeutung:** {e.bedeutung}\n\n**Formel:** {e.formel}\n\n**Berücksichtigt:** {e.kosten}\n\n"
        f"**Einordnung:** {e.einordnung}\n\n**Grenzen:** {e.grenzen}"
    )
