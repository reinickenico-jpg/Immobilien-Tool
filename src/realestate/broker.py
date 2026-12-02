"""Makleranfrage-Baukasten. Erstellt nur Text – versendet niemals automatisch."""

from __future__ import annotations

MODULE: dict[str, tuple[str, str]] = {
    # key: (Kurzfassung, ausführlich)
    "besichtigung": (
        "Ist das Objekt noch verfügbar und wäre eine Besichtigung möglich?",
        "Ist das Objekt noch verfügbar? Gern würde ich einen Besichtigungstermin vereinbaren – "
        "bitte nennen Sie mir mögliche Termine.",
    ),
    "innenbilder": (
        "Aktuelle Innenbilder aller Einheiten",
        "aktuelle Innenbilder aller Einheiten (inkl. Bad, Küche, Fenster)",
    ),
    "grundrisse": ("Grundrisse und Wohnflächenberechnung", "Grundrisse sowie die Wohnflächenberechnung je Einheit"),
    "mieten": (
        "Mieterliste mit Kaltmieten, Mietbeginn, letzter Erhöhung und Zahlungshistorie",
        "eine Mieterliste je Einheit mit Nettokaltmiete, Nebenkostenvorauszahlung, Mietbeginn, Datum der letzten "
        "Mieterhöhung, Vertragsart (Staffel/Index/unbefristet) sowie Angaben zu Zahlungsrückständen; "
        "gern auch die Mietverträge (anonymisiert)",
    ),
    "wirtschaftsplan": ("Aktueller Wirtschaftsplan", "den aktuellen Wirtschaftsplan"),
    "hausgeld": (
        "Hausgeldaufteilung (umlagefähig / nicht umlagefähig / Rücklage)",
        "die Hausgeldaufteilung je Einheit in umlagefähige Kosten, nicht umlagefähige Kosten und Zuführung zur "
        "Erhaltungsrücklage",
    ),
    "abrechnungen": (
        "Jahresabrechnungen der letzten 3 Jahre",
        "die Hausgeld-Jahresabrechnungen der letzten drei Jahre",
    ),
    "protokolle": (
        "Protokolle der Eigentümerversammlungen (5 Jahre)",
        "die Protokolle der Eigentümerversammlungen der letzten fünf Jahre sowie die Beschlusssammlung",
    ),
    "ruecklagen": ("Stand der Erhaltungsrücklage", "den aktuellen Stand der Erhaltungsrücklage (gesamt und anteilig)"),
    "sonderumlagen": (
        "Beschlossene/geplante Sonderumlagen",
        "Informationen zu beschlossenen oder geplanten Sonderumlagen und anstehenden Maßnahmen",
    ),
    "teilung": (
        "Teilungserklärung, MEA und Stimmrecht",
        "die Teilungserklärung mit Gemeinschaftsordnung, Miteigentumsanteile und Stimmrechtsregelung",
    ),
    "energie": (
        "Energieausweis und Heizungsdaten",
        "den Energieausweis sowie Angaben zu Heizungsart und Baujahr der Heizung",
    ),
    "sanierung": (
        "Sanierungshistorie (Dach, Fassade, Fenster, Leitungen)",
        "eine Übersicht der durchgeführten Sanierungen (Dach, Fassade, Fenster, Elektrik, Wasser-/Abwasserleitungen) mit Jahresangaben",
    ),
    "grundbuch": ("Grundbuchauszug inkl. Abt. II", "einen aktuellen Grundbuchauszug (insbesondere Abteilung II)"),
    "stellplaetze": (
        "Stellplätze (Anzahl, Rechtsform, Miete)",
        "Angaben zu Stellplätzen (Anzahl, Sondereigentum/Sondernutzungsrecht, Miete)",
    ),
    "provision": (
        "Höhe der Käuferprovision",
        "die Höhe der Käuferprovision inkl. USt bzw. eine eventuelle Mindestprovision",
    ),
}

VERHANDLUNG = (
    "Auf Basis meiner Kalkulation mit den aktuellen IST-Mieten wäre ein Kaufpreis von {preis} für mich darstellbar. "
    "Ist der Verkäufer für Gespräche in diesem Bereich offen?"
)


def build_message(
    objekt: str,
    module: list[str],
    ausfuehrlich: bool = False,
    preis_text: str | None = None,
    vorstellung: str | None = None,
    anrede: str = "Sehr geehrte Damen und Herren,",
) -> str:
    lines = [anrede, ""]
    lines.append(f"vielen Dank für Ihr Angebot „{objekt}“. Ich interessiere mich für das Objekt als Kapitalanlage.")
    if vorstellung:
        lines += ["", vorstellung.strip()]
    lines.append("")
    if "besichtigung" in module:
        lines += [MODULE["besichtigung"][1 if ausfuehrlich else 0], ""]
    docs = [MODULE[m][1 if ausfuehrlich else 0] for m in module if m in MODULE and m != "besichtigung"]
    if docs:
        lines.append(
            "Für meine Prüfung bitte ich Sie um folgende Unterlagen bzw. Informationen:"
            if ausfuehrlich
            else "Könnten Sie mir bitte folgende Unterlagen senden?"
        )
        lines += [f"- {d}" for d in docs]
        lines.append("")
    if preis_text:
        lines += [VERHANDLUNG.format(preis=preis_text), ""]
    if ausfuehrlich:
        lines += [
            "Nach Eingang der Unterlagen melde ich mich kurzfristig mit einer Rückmeldung zur weiteren Vorgehensweise.",
            "",
        ]
    lines += ["Vielen Dank und freundliche Grüße", ""]
    return "\n".join(lines)


STANDARD_VORBEHALTE = [
    "Prüfung der vollständigen Unterlagen (Mietverträge, Wirtschaftsplan, Protokolle, Teilungserklärung) ohne negative Erkenntnisse",
    "verbindliche Finanzierungszusage meiner Bank",
    "Bestätigung der angegebenen IST-Mieten und Hausgeldaufteilung",
    "keine beschlossenen oder absehbaren Sonderumlagen, sofern nicht im Kaufpreis berücksichtigt",
]


def build_offer(
    objekt: str,
    preis_text: str,
    vorbehalte: list[str],
    gueltig_bis: str | None = None,
    begruendung: str | None = None,
    anrede: str = "Sehr geehrte Damen und Herren,",
) -> str:
    """Schriftliches, unverbindliches Kaufpreisangebot. Wird nie automatisch versendet."""
    lines = [
        anrede,
        "",
        f"nach Prüfung der mir vorliegenden Informationen zu „{objekt}“ biete ich Ihnen einen "
        f"Kaufpreis von {preis_text} an.",
    ]
    if begruendung:
        lines += ["", begruendung.strip()]
    if vorbehalte:
        lines += ["", "Das Angebot ist unverbindlich und steht unter folgenden Vorbehalten:"]
        lines += [f"- {v}" for v in vorbehalte]
    if gueltig_bis:
        lines += ["", f"An dieses Angebot halte ich mich bis zum {gueltig_bis} gebunden."]
    lines += [
        "",
        "Ein rechtsverbindlicher Kauf kommt erst mit notarieller Beurkundung zustande.",
        "",
        "Ich freue mich auf Ihre Rückmeldung.",
        "",
        "Freundliche Grüße",
        "",
    ]
    return "\n".join(lines)
