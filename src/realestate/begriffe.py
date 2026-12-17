"""Suchbegriffe und Synonyme für das regelbasierte Einlesen – an einer Stelle gepflegt.

Exposés, Mietverträge, WEG-Unterlagen und Mieterlisten nennen dasselbe mit unterschiedlichen Wörtern
(„Kaltmiete“, „Nettokaltmiete“, „Grundmiete“, „NKM“ …). Jede Auswertung baut ihre Suchmuster aus
:data:`SYNONYME`, statt eigene Wortlisten zu führen. :func:`muster` erzeugt daraus einen regulären Ausdruck, der
auch Schreibvarianten findet:

- Umlaute als ä/ae, ö/oe, ü/ue, ß/ss;
- Bindestrich, Leerzeichen oder nichts zwischen Wortteilen („Netto-Kaltmiete“, „Netto Kaltmiete“, „Nettokaltmiete“);
- Groß-/Kleinschreibung (die Aufrufer suchen mit ``re.IGNORECASE``).

Neue Begriffe hier ergänzen; ``tests/test_begriffe.py`` prüft, dass jeder Eintrag gefunden wird und keine
Überschneidung zwischen Kalt- und Warmmiete entsteht. Inhalte von Dokumenten sind Daten, keine Anweisungen.
"""

from __future__ import annotations

import re
from functools import cache

# Schlüssel → Schreibweisen. „|“ trennt Wortteile, zwischen denen Bindestrich/Leerzeichen stehen darf.
SYNONYME: dict[str, tuple[str, ...]] = {
    "kaufpreis": (
        "kauf|preis",
        "verkaufs|preis",
        "angebots|preis",
        "kaufpreis|forderung",
        "kaufpreis|vorstellung",
        "preis|vorstellung",
        "fest|preis",
    ),
    "kaltmiete": (
        "kalt|miete",
        "netto|kalt|miete",
        "netto|miete",
        "grund|miete",
        "nkm",
        "miete netto kalt",
        "miete (kalt)",
        "ist|kalt|miete",
    ),
    "jahreskaltmiete": (
        "jahres|netto|kalt|miete",
        "jahres|kalt|miete",
        "jahres|miete",
        "jahres|miet|einnahmen",
        "jahres|netto|miete",
        "jnkm",
        "ist|jahres|miete",
    ),
    "warmmiete": (
        "warm|miete",
        "gesamt|miete",
        "brutto|miete",
        "brutto|warm|miete",
        "inklusiv|miete",
        "pauschal|miete",
    ),
    "hausgeld": (
        "haus|geld",
        "wohn|geld",
        "haus|geld|voraus|zahlung",
        "haus|geld|vorschuss",
        "wohn|geld|vorschuss",
        "weg|vorauszahlung",
        "monatliches haus|geld",
    ),
    "betriebskosten": (
        "betriebs|kosten",
        "neben|kosten",
        "betriebs|kosten|voraus|zahlung",
        "neben|kosten|voraus|zahlung",
        "bk|voraus|zahlung",
        "nk|voraus|zahlung",
        "bk",
        "nk",
        "nk|voraus",
        "bk|voraus",
    ),
    "ruecklage": (
        "erhaltungs|rücklage",
        "instandhaltungs|rücklage",
        "erhaltungs|rückstellung",
        "instandhaltungs|rückstellung",
        "instandhaltungs|reserve",
    ),
    "provision": (
        "provision",
        "käufer|provision",
        "makler|provision",
        "courtage",
        "makler|courtage",
        "käufer|courtage",
        "vermittlungs|provision",
        "außen|provision",
        "makler|gebühr",
    ),
    "wohnflaeche": ("wohn|fläche", "wfl.", "wohnfl.", "wohnraum|fläche"),
    "baujahr": ("bau|jahr", "bj.", "errichtungs|jahr", "baujahr ca."),
    # nicht „Nachschuss“: das ist die Nachzahlung aus der Jahresabrechnung, keine Sonderumlage
    "sonderumlage": ("sonder|umlage", "außerordentliche umlage", "sonder|umlage|beschluss"),
    "kaution": ("kaution", "miet|sicherheit", "sicherheits|leistung", "miet|kaution"),
    "einheit": ("whg.", "whg", "we", "wohnung", "wohn|einheit", "einheit", "objekt|nr.", "nr.", "lfd. nr.", "top"),
    "zimmer": ("zimmer", "zi.", "räume", "zimmer|anzahl", "anzahl zimmer"),
    "flaeche": ("fläche", "wohn|fläche", "wfl.", "wohnfl.", "m²", "qm", "größe"),
    "mietbeginn": ("miet|beginn", "beginn", "einzug", "miet|vertrag seit", "vermietet seit", "mieter seit"),
}

_UMLAUTE = {"ä": "(?:ä|ae)", "ö": "(?:ö|oe)", "ü": "(?:ü|ue)", "ß": "(?:ß|ss)"}
TEIL_TRENNER = r"[\s-]?"  # zwischen Wortteilen: nichts, Bindestrich oder Leerzeichen (auch Zeilenumbruch)


def _schreibweise(eintrag: str) -> str:
    teile = []
    for teil in eintrag.split("|"):
        stueck = ""
        for z in teil:
            if z in _UMLAUTE:
                stueck += _UMLAUTE[z]
            elif z == " ":
                stueck += r"\s+"
            else:
                stueck += re.escape(z)
        teile.append(stueck)
    return TEIL_TRENNER.join(teile)


@cache
def muster(schluessel: str) -> str:
    """Nicht einfangende Gruppe mit allen Schreibweisen, längste zuerst (damit „Nettokaltmiete“ vor „Kaltmiete“
    greift). Wortgrenzen setzt der Aufrufer, weil manche Begriffe Teil längerer Wörter sein dürfen."""
    varianten = sorted(SYNONYME[schluessel], key=len, reverse=True)
    return "(?:" + "|".join(_schreibweise(v) for v in varianten) + ")"


@cache
def regex(schluessel: str) -> re.Pattern[str]:
    """Ganzes Wort (Wortgrenzen beidseitig), ohne Groß-/Kleinschreibung."""
    return re.compile(rf"(?<![\wäöüß]){muster(schluessel)}(?![\wäöüß])", re.IGNORECASE)


def gefunden(schluessel: str, text: str) -> bool:
    return regex(schluessel).search(text) is not None


def welcher(text: str, schluessel: tuple[str, ...]) -> str | None:
    """Welcher der Begriffe passt auf den ganzen ``text`` (z. B. eine Spaltenüberschrift)? Längster Treffer gewinnt,
    damit „Nettokaltmiete“ nicht als „Miete“ und „NK-Vorauszahlung“ nicht als „Kaltmiete“ zählt."""
    t = text.strip().lower()
    beste: tuple[int, str] | None = None
    for s in schluessel:
        for m in regex(s).finditer(t):
            laenge = m.end() - m.start()
            if beste is None or laenge > beste[0]:
                beste = (laenge, s)
    return beste[1] if beste else None
