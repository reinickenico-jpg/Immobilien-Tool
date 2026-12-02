# Changelog

Alle wichtigen Änderungen am Projekt. Format nach [Keep a Changelog](https://keepachangelog.com/de/1.1.0/),
Versionierung nach [Semantic Versioning](https://semver.org/lang/de/) (Regeln für `0.x` siehe `CLAUDE.md`).
Neben der App-Version (`VERSION`) gibt es die Modell-Version der Rechenregeln (`config/defaults.json`).

## [Unveröffentlicht]

### Neu
- **Rechenkern:** Erwerbskosten (Grunderwerbsteuer je Bundesland, Notar/Grundbuch, Provision inkl. Mindestbetrag),
  Vollfinanzierung von Kaufpreis plus tatsächlichen Nebenkosten ohne 110-%-Deckel, monatlicher Tilgungsplan mit
  Zinsbindung, Anschlusszins, Sondertilgung und zweitem Darlehen.
- **Kennzahlen:** Cashflow vor/nach Steuern, NOI, DSCR, Debt Yield, Cash-on-Cash (nicht definiert bei 0 €
  Eigenkapital), Brutto-/Nettorendite, Faktor, Break-even-Miete, numerischer Break-even-Preis, Zielpreise 7–12 %,
  strategische Angebotspreise.
- **Steuern:** Einkommensteuertarif 2025/2026, Soli, Kirchensteuer, zvE-Schätzung, AfA nach Baujahr,
  15-%-Grenze, vereinfachte und progressive Steuerwirkung, Steuersatz-Szenarien.
- **Prognose** über bis zu 50 Jahre, **Stresstests** (Zins, Hausgeld, Leerstand je Einheit, Mietänderung,
  Sonderumlage, Kaufpreis × Zins), **Lage-Score**, **Gesamtbewertung**, Risikohinweise, Plausibilitätsprüfung.
- **Mietvergleich** mit Mieterhöhungsspielraum nach § 558 BGB und Modernisierungsumlage.
- **Extraktion** aus Inserats-URL oder Exposé-Text mit Beleg je Feld, Dublettenerkennung per Inserats-ID.
- **Oberfläche:** Dashboard, Objekterfassung, Analyse mit Live-Reglern, Rendite-Preisatlas mit Karte, Checklisten,
  Makleranfrage, Bankgespräch, Einstellungen; Export als Markdown, JSON und CSV; versionierte Analysen in SQLite.
