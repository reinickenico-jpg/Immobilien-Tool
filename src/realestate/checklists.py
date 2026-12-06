"""Checklisten aus Investoren- und Maklerpraxis: vom Exposé bis nach der Übergabe.

Jeder Punkt: (id, Text, Priorität "hoch"|"mittel"|"niedrig", Praxistipp).
Der Erledigt-Status wird je Objekt in der lokalen Datenbank gespeichert.
"""

from __future__ import annotations

Item = tuple[str, str, str, str]

CHECKLISTEN: dict[str, dict[str, list[Item]]] = {
    "0 · Suche & Strategie": {
        "Vorbereitung": [
            (
                "su_profil",
                "Suchprofil im Tool festlegen (Region, Preis, Rendite, Faktor, WE-Anzahl)",
                "hoch",
                "Klare Kriterien verhindern Bauchentscheidungen; der Schnellcheck nutzt das Profil.",
            ),
            (
                "su_bank",
                "Finanzierungsrahmen vorab mit 1–2 Banken/Vermittlern klären (Vollfinanzierung möglich?)",
                "hoch",
                "Ohne Rahmen ist man bei guten Angeboten zu langsam.",
            ),
            ("su_reserve", "Liquiditätsreserve festlegen (Leerstand, Reparaturen, Sonderumlagen)", "hoch", ""),
            (
                "su_unterlagen",
                "Bank-Unterlagen digital vorbereiten (Selbstauskunft, Gehalt, Steuerbescheide)",
                "mittel",
                "",
            ),
        ],
        "Quellen": [
            (
                "su_portale",
                "Suchaufträge in Portalen anlegen (ImmoScout24, Immowelt, Kleinanzeigen) – manuell",
                "mittel",
                "Neue Angebote per Link oder Exposé-Text ins Tool übernehmen.",
            ),
            ("su_netzwerk", "Netzwerk: lokale Makler, Hausverwaltungen, Banken (Off-Market-Angebote)", "mittel", ""),
            ("su_zvg", "Zwangsversteigerungen prüfen (zvg-portal.de) – Gutachten lesen", "niedrig", ""),
        ],
    },
    "1 · Vorprüfung (Exposé)": {
        "Zahlen": [
            (
                "vp_miete",
                "IST-Nettokaltmiete je Einheit belegt (nicht SOLL/Angebotsmiete)?",
                "hoch",
                "Exposé-Mieten sind oft 'Soll' oder warm. Immer Mietvertrag bzw. Mieterliste verlangen.",
            ),
            (
                "vp_flaeche",
                "Wohnfläche je Einheit plausibel, Nutzfläche getrennt?",
                "hoch",
                "Keller/Dachboden/Hobbyraum zählt nicht zur Wohnfläche (WoFlV).",
            ),
            ("vp_provision", "Provision inkl. USt und Mindestprovision bekannt?", "hoch", ""),
            (
                "vp_hausgeld",
                "Hausgeld gesamt und Aufteilung umlagefähig/nicht umlagefähig/Rücklage bekannt?",
                "hoch",
                "",
            ),
            ("vp_faktor", "Kaufpreisfaktor und Bruttorendite mit IST-Miete gerechnet?", "mittel", ""),
            (
                "vp_einheiten",
                "Anzahl rechtlicher Einheiten (Grundbuchblätter) = Anzahl Wohnungen?",
                "hoch",
                "Bei 'eine Einheit, zwei Wohnungen' keine getrennte Veräußerung; Bank bewertet anders.",
            ),
        ],
        "Lage": [
            ("vp_mikro", "Mikrolage auf Karte/Street-View geprüft (Lärm, Gewerbe, Bahn, Brennpunkt)?", "hoch", ""),
            (
                "vp_mietspiegel",
                "Mietspiegel / Vergleichsmieten recherchiert?",
                "mittel",
                "Angebotsmieten ≠ Vertragsmieten.",
            ),
            (
                "vp_demografie",
                "Bevölkerungs- und Arbeitsmarktentwicklung geprüft (Statistikamt, Wegweiser Kommune)?",
                "mittel",
                "",
            ),
            ("vp_leerstand", "Leerstandsquote / Vermarktungsdauer in der Gemeinde?", "mittel", ""),
        ],
    },
    "2 · Unterlagen anfordern": {
        "Objekt": [
            (
                "ul_grundbuch",
                "Aktueller Grundbuchauszug (Abt. II Lasten/Rechte, Abt. III Grundschulden)",
                "hoch",
                "Abt. II: Wohnrecht, Nießbrauch, Vorkaufsrecht, Erbbaurecht – können den Wert massiv mindern.",
            ),
            (
                "ul_teilung",
                "Teilungserklärung mit Gemeinschaftsordnung und Aufteilungsplan",
                "hoch",
                "Sondernutzungsrechte, Kostenverteilung, Zweckbestimmung (Wohnung vs. Teileigentum).",
            ),
            ("ul_flaeche", "Wohnflächenberechnung und Grundrisse", "hoch", ""),
            (
                "ul_baurecht",
                "Auskunft der Gemeinde: Erhaltungs-/Milieuschutzsatzung, Sanierungsgebiet, Bebauungsplan",
                "mittel",
                "Erhaltungssatzung (§ 172 BauGB) begrenzt Modernisierung und Umwandlung; im Sanierungsgebiet "
                "(§ 142 BauGB) sind Kauf und Vorhaben genehmigungspflichtig, ein Ausgleichsbetrag (§ 154) kann "
                "fällig werden – Sanierungsvermerk steht in Abt. II des Grundbuchs.",
            ),
            ("ul_energie", "Energieausweis (Bedarf/Verbrauch, Gültigkeit)", "hoch", ""),
            ("ul_flurkarte", "Flurkarte / Lageplan", "mittel", ""),
            ("ul_baulast", "Baulastenverzeichnis / Altlastenauskunft", "niedrig", ""),
            ("ul_fotos", "Aktuelle Innenbilder aller Einheiten", "mittel", ""),
            ("ul_versicherung", "Gebäudeversicherung (Police, Schadenshistorie)", "mittel", ""),
        ],
        "WEG / Verwaltung": [
            ("ul_wirtschaftsplan", "Aktueller Wirtschaftsplan mit Hausgeldaufteilung", "hoch", ""),
            (
                "ul_abrechnung",
                "Hausgeld-Jahresabrechnungen der letzten 3 Jahre",
                "hoch",
                "Nachzahlungen, tatsächliche Kosten, Rücklagenentwicklung.",
            ),
            (
                "ul_protokolle",
                "Protokolle der Eigentümerversammlungen der letzten 5 Jahre",
                "hoch",
                "Achten auf: geplante Sanierungen, Sonderumlagen, Streit, Hausgeldrückstände anderer Eigentümer.",
            ),
            ("ul_beschluss", "Beschlusssammlung", "mittel", ""),
            ("ul_ruecklage", "Stand Erhaltungsrücklage (gesamt und anteilig) und Zuführung", "hoch", ""),
            ("ul_sonderumlage", "Beschlossene oder geplante Sonderumlagen", "hoch", ""),
            ("ul_verwaltervertrag", "Verwaltervertrag / Kontakt Hausverwaltung", "niedrig", ""),
            ("ul_sanierung", "Sanierungshistorie: Dach, Fassade, Fenster, Heizung, Leitungen, Elektrik", "hoch", ""),
        ],
        "Mietverhältnisse": [
            ("ul_mietvertrag", "Mietverträge aller Einheiten inkl. Nachträgen", "hoch", ""),
            ("ul_mieterliste", "Mieterliste: Mietbeginn, Kaltmiete, NK-Vorauszahlung, letzte Erhöhung", "hoch", ""),
            ("ul_zahlung", "Zahlungshistorie / Mietrückstände (Kontoauszüge 12 Monate)", "hoch", ""),
            ("ul_kaution", "Mietkautionen (Höhe, Anlageform, Übergang)", "mittel", ""),
            ("ul_nkabrechnung", "Letzte Nebenkostenabrechnung an Mieter", "mittel", ""),
            ("ul_streit", "Laufende Rechtsstreitigkeiten / Mietminderungen / Kündigungen", "hoch", ""),
        ],
    },
    "3 · Besichtigung": {
        "Umfeld & Außen": [
            (
                "bs_umfeld",
                "Umfeld zu verschiedenen Tageszeiten (Lärm, Parken, Sauberkeit, Nachbarschaft)",
                "mittel",
                "",
            ),
            ("bs_dach", "Dach: Eindeckung, Rinnen, Dachfenster, Alter", "hoch", ""),
            ("bs_fassade", "Fassade: Risse, Abplatzungen, Dämmung, Feuchtigkeitsspuren", "hoch", ""),
            ("bs_fenster", "Fenster: Material, Verglasung, Baujahr, Dichtungen", "mittel", ""),
            ("bs_aussenanlage", "Außenanlagen, Stellplätze, Müllplatz, Zuwegung", "niedrig", ""),
        ],
        "Gemeinschaftseigentum": [
            ("bs_treppenhaus", "Treppenhaus: Zustand, Pflege (Indikator für WEG-Qualität)", "mittel", ""),
            (
                "bs_keller",
                "Keller: Feuchtigkeit, Salzausblühungen, Geruch, Abdichtung",
                "hoch",
                "Feuchtigkeitsmessgerät mitnehmen; frisch gestrichene Stellen kritisch hinterfragen.",
            ),
            ("bs_heizung", "Heizungsanlage: Art, Baujahr, Wartungsprotokoll, Brennstoff (GEG)", "hoch", ""),
            ("bs_leitungen", "Wasser-/Abwasserleitungen (Blei, Guss), Hausanschluss", "hoch", ""),
            (
                "bs_elektrik",
                "Elektrik: Zählerschrank, Sicherungen (FI), Leitungsalter",
                "hoch",
                "Alte Schraubsicherungen/zweiadrige Leitungen = Sanierungsbedarf.",
            ),
        ],
        "Wohnung": [
            ("bs_grundriss", "Grundriss stimmt mit Plan überein, Raumhöhe, Belichtung", "mittel", ""),
            ("bs_schimmel", "Schimmel/Feuchte an Außenwänden, Fensterlaibungen, hinter Möbeln", "hoch", ""),
            ("bs_bad", "Bad: Fliesen, Fugen, Silikon, Lüftung, Wasserdruck, Abfluss", "mittel", ""),
            ("bs_boden", "Böden: Zustand, Trittschall, Ebenheit", "niedrig", ""),
            ("bs_wohnelektrik", "Steckdosen/Schalter, Herdanschluss, Klingel/Sprechanlage", "mittel", ""),
            ("bs_heizkoerper", "Heizkörper/Thermostate, Warmwasserbereitung", "mittel", ""),
            ("bs_zaehler", "Zähler (Strom, Wasser, Heizkostenverteiler) vorhanden und zugeordnet", "niedrig", ""),
        ],
        "Mieter & Gespräch": [
            (
                "bs_mieter",
                "Gespräch mit Mieter: Zufriedenheit, Mängel, Auszugspläne",
                "mittel",
                "Nur mit Einverständnis; nichts versprechen, keine Mieterhöhung ankündigen.",
            ),
            ("bs_verkaufsgrund", "Verkaufsgrund, Verhandlungsspielraum, Zeitrahmen erfragt", "mittel", ""),
            ("bs_fotos", "Eigene Fotos/Notizen aller Mängel gemacht", "mittel", ""),
            ("bs_gutachter", "Bei Zweifel Bausachverständigen hinzuziehen", "mittel", ""),
        ],
    },
    "4 · Finanzierung & Bank": {
        "Persönlich": [
            ("fi_selbstauskunft", "Selbstauskunft (Bank-Formular)", "hoch", ""),
            ("fi_gehalt", "Gehaltsabrechnungen (letzte 3 Monate) / Dezember-Abrechnung", "hoch", ""),
            ("fi_steuer", "Einkommensteuerbescheide und -erklärungen (2 Jahre)", "hoch", ""),
            (
                "fi_vermoegen",
                "Vermögensaufstellung und Haushaltsrechnung",
                "hoch",
                "Vorlage im Tool unter 'Bankgespräch'.",
            ),
            ("fi_konten", "Kontoauszüge / Eigenkapitalnachweis", "mittel", ""),
            ("fi_ausweis", "Ausweiskopie, ggf. Arbeitsvertrag (Probezeit beendet?)", "mittel", ""),
            ("fi_bestand", "Aufstellung Bestandsimmobilien mit Darlehen und Mieten", "mittel", ""),
        ],
        "Objekt (für Bank)": [
            ("fi_expose", "Exposé, Fotos, Grundrisse, Wohnflächenberechnung", "hoch", ""),
            ("fi_objektunterlagen", "Grundbuch, Teilungserklärung, Energieausweis, Mietverträge", "hoch", ""),
            ("fi_bankuebersicht", "Investitionsübersicht (Bankgespräch-Export aus dem Tool)", "mittel", ""),
            (
                "fi_konditionen",
                "Mehrere Angebote: Sollzins, Effektivzins, Zinsbindung, Sondertilgung, Bereitstellungszinsen",
                "hoch",
                "Vollfinanzierung inkl. Nebenkosten ist bankabhängig – frühzeitig Machbarkeit klären.",
            ),
            ("fi_zusage", "Verbindliche Finanzierungszusage VOR Notartermin", "hoch", ""),
        ],
    },
    "5 · Kaufvertrag & Notar": {
        "Vertragsentwurf prüfen": [
            ("kv_entwurf", "Entwurf mind. 14 Tage vor Termin erhalten (§ 17 BeurkG bei Verbrauchern)", "hoch", ""),
            ("kv_parteien", "Parteien, Grundbuchstelle, MEA, Sondernutzungsrechte korrekt", "hoch", ""),
            (
                "kv_preis",
                "Kaufpreis, ggf. Aufteilung Inventar/Stellplatz (Inventar ohne GrESt, realistisch bewerten)",
                "mittel",
                "",
            ),
            (
                "kv_faelligkeit",
                "Fälligkeitsvoraussetzungen: Vormerkung, Lastenfreistellung, Vorkaufsrechtsverzicht",
                "hoch",
                "",
            ),
            ("kv_belastung", "Belastungsvollmacht für Finanzierungsgrundschuld enthalten", "hoch", ""),
            ("kv_uebergang", "Besitz-, Nutzen-, Lastenübergang; Mieten ab Übergang an Käufer", "hoch", ""),
            ("kv_mieter", "Übergang Mietverträge und Kautionen geregelt", "hoch", ""),
            (
                "kv_sonderumlage",
                "Regelung zu beschlossenen Sonderumlagen/Hausgeldrückständen (wer trägt was?)",
                "hoch",
                "",
            ),
            (
                "kv_ruecklage",
                "Anteilige Erhaltungsrücklage (kein separater Kaufpreisanteil ohne Steuerprüfung)",
                "niedrig",
                "",
            ),
            (
                "kv_gewaehr",
                "Gewährleistungsausschluss – arglistig verschwiegene Mängel ausgenommen; Verkäufergarantien aufnehmen",
                "mittel",
                "",
            ),
            (
                "kv_zusicherung",
                "Zusicherungen: Mieten, keine Rückstände, keine Streitigkeiten, keine unbekannten Beschlüsse",
                "mittel",
                "",
            ),
            ("kv_verwalter", "Verwalterzustimmung (§ 12 WEG) erforderlich?", "mittel", ""),
        ],
        "Notartermin": [
            ("nt_ausweis", "Personalausweis, Steuer-ID", "hoch", ""),
            ("nt_finanzierung", "Finanzierungsbestätigung liegt vor", "hoch", ""),
            ("nt_fragen", "Offene Fragen vorab an Notar geschickt", "mittel", ""),
        ],
    },
    "6 · Übergabe & nach dem Kauf": {
        "Übergabe": [
            ("ue_protokoll", "Übergabeprotokoll mit Zählerständen, Schlüsseln, Mängeln", "hoch", ""),
            (
                "ue_mieter",
                "Mieter schriftlich über Eigentümerwechsel und neue Bankverbindung informieren (mit Verkäuferbestätigung)",
                "hoch",
                "",
            ),
            ("ue_kaution", "Kautionen übertragen/bestätigen lassen", "hoch", ""),
            ("ue_verwaltung", "Hausverwaltung informieren, Hausgeld-Lastschrift einrichten", "hoch", ""),
            ("ue_mietverwaltung", "Mietverwaltung (SE-Verwaltung) beauftragen oder selbst organisieren", "mittel", ""),
            (
                "ue_versicherung",
                "Versicherungen: Haus-/Grundbesitzerhaftpflicht, ggf. Mietausfall/Rechtsschutz",
                "mittel",
                "",
            ),
        ],
        "Behörden & Steuer": [
            (
                "st_grest",
                "Grunderwerbsteuerbescheid bezahlen (Voraussetzung Unbedenklichkeitsbescheinigung)",
                "hoch",
                "",
            ),
            ("st_grundsteuer", "Grundsteuerbescheid Gemeinde (Umschreibung)", "mittel", ""),
            (
                "st_finanzamt",
                "Belege sammeln: Kaufvertrag, Notar-/Grundbuchrechnungen, Finanzierungskosten",
                "hoch",
                "",
            ),
            (
                "st_aufteilung",
                "Kaufpreisaufteilung Grund/Gebäude prüfen (BMF-Arbeitshilfe, ggf. Gutachten)",
                "mittel",
                "",
            ),
            ("st_freibetrag", "Ggf. Lohnsteuer-Freibetrag für erwartete Verluste beantragen", "niedrig", ""),
            (
                "st_anlage_v",
                "Anlage V jährlich; Erhaltungsaufwand vs. anschaffungsnahe HK (15 %/3 Jahre) beachten",
                "hoch",
                "",
            ),
        ],
        "Laufend": [
            ("lf_mietkonto", "Separates Mietkonto, Liquiditätsreserve", "mittel", ""),
            ("lf_nk", "Nebenkostenabrechnung an Mieter fristgerecht (12 Monate nach Abrechnungszeitraum)", "hoch", ""),
            ("lf_eigentuemer", "Eigentümerversammlungen besuchen, Protokolle archivieren", "mittel", ""),
            ("lf_miete", "Mietanpassungen nach Fristen prüfen (§ 558 BGB / Index / Staffel)", "mittel", ""),
            ("lf_zinsbindung", "Anschlussfinanzierung 2–3 Jahre vor Ende Zinsbindung planen (Forward)", "mittel", ""),
        ],
    },
}


def all_items() -> list[dict]:
    out = []
    for phase, cats in CHECKLISTEN.items():
        for cat, items in cats.items():
            for iid, text, prio, tipp in items:
                out.append(
                    {"id": iid, "phase": phase, "kategorie": cat, "text": text, "prioritaet": prio, "tipp": tipp}
                )
    return out


def progress(done: dict[str, bool]) -> dict[str, tuple[int, int]]:
    res: dict[str, tuple[int, int]] = {}
    for it in all_items():
        a, b = res.get(it["phase"], (0, 0))
        res[it["phase"]] = (a + (1 if done.get(it["id"]) else 0), b + 1)
    return res


def to_markdown(done: dict[str, bool], titel: str = "Checkliste") -> str:
    lines = [f"# {titel}", ""]
    last_phase = last_cat = None
    for it in all_items():
        if it["phase"] != last_phase:
            lines += ["", f"## {it['phase']}"]
            last_phase, last_cat = it["phase"], None
        if it["kategorie"] != last_cat:
            lines += ["", f"### {it['kategorie']}"]
            last_cat = it["kategorie"]
        mark = "x" if done.get(it["id"]) else " "
        prio = " **(wichtig)**" if it["prioritaet"] == "hoch" else ""
        lines.append(f"- [{mark}] {it['text']}{prio}")
    return "\n".join(lines) + "\n"
