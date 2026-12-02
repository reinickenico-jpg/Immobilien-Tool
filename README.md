# Eigentum kaufen – Immobilienanalyse für Kapitalanleger

Lokales Analyse-Tool für deutsche Wohnimmobilien (insbesondere Wohnungspakete) als Kapitalanlage.
Ziel ist eine **belastbare Kaufentscheidung**, nicht die Bestätigung eines Kaufwunsches. Inseratsdaten,
Recherche, Annahmen und berechnete Ergebnisse werden getrennt und mit Status (belegt / angenommen /
unbekannt / widersprüchlich) geführt.

> Keine Steuer-, Rechts- oder Anlageberatung. Steuer- und Rechtsparameter (GrESt, ESt-Tarif, AfA,
> Mietrecht) sind Modellstand und vor produktiver Nutzung amtlich zu prüfen.

## Schnellstart

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Dann im Browser `http://localhost:8501` öffnen. Erste Schritte:
1. **➕ Objekt erfassen** → Inserats-URL eingeben (oder Exposé-Text einfügen, Beispiel laden, leer anlegen).
2. Daten prüfen/ergänzen, v. a. **Einzelmieten mit Mietart**, Hausgeldaufteilung, Provision → *Übernehmen*.
3. **🧮 Analyse** → Kennzahlen, Diagramme, Regler in der Seitenleiste; unter *Export* versioniert speichern.
4. **📊 Dashboard** / **🗺️ Rendite-Preisatlas** → Objekte vergleichen, Karte.

Tests und Linting:

```bash
pytest -q
ruff check .
```

## Funktionen

| Bereich | Inhalt |
|---|---|
| Kalkulation | Erwerbskosten je Bundesland, Provision inkl. Mindestbetrag, Vollfinanzierung inkl. tatsächlicher Nebenkosten (kein 110-%-Deckel), Rate, Restschuld, Volltilgung, 2. Darlehen, Sondertilgung, Anschlusszins |
| Cashflow | Mietausfall 3 %, Hausgeld (n.u. inkl. WEG-Rücklage, keine Doppelzählung), Mietverwaltung 35 €/WE, Leerstandskosten, private Rücklage 1 % KP |
| Kennzahlen | Brutto-/Nettorendite, Faktor, NOI, DSCR, Debt Yield, CoC, Break-even-Miete/-Preis, Zielpreise 7–12 %, Angebotsstrategie |
| Steuern | AfA nach Baujahr, Gebäudeanteil, 15-%-Grenze, Steuerergebnis ohne Tilgung/Rücklagen, vereinfacht & progressiv (§ 32a EStG, Soli, KiSt), Szenarien 25/30/35/38,5 % |
| Entwicklung | Prognose bis 50 Jahre: Miete (jährlich/Stufen), Kosten, Wert, Restschuld, Nettovermögen, kumulierter CF, IRR |
| Stresstests | Zins 2–8 %, Hausgeld 40–150 €/WE, Leerstand je Einheit, Mietänderung, Sonderumlage, Heatmap Kaufpreis × Zins |
| Lage | Lage-Score 0–100 mit Begründung je Kriterium, Radar, Karte, Recherche-Links |
| Mieten | Vergleichsmieten mit Quelle/Datum, Statistik, § 558 BGB (Kappung 15/20 %, Fristen), Modernisierungsumlage |
| Preisatlas | Karte & Ranking €/m², Miete/m², Rendite aus eigenen Analysen, historischen Daten und eigener Recherche (CSV-Import/-Export) |
| Checklisten | ~100 Punkte: Exposé-Prüfung, Unterlagen, Besichtigung, Finanzierung/Bank, Kaufvertrag/Notar, Übergabe/Steuer, je Objekt gespeichert |
| Kommunikation | Makleranfrage-Baukasten (kurz/ausführlich, nie automatischer Versand) |
| Bank | Haushaltsrechnung, Vermögensaufstellung, einseitige Investitionsübersicht |
| Daten | SQLite lokal, versionierte Analysen (App- + Modellversion), Dublettenerkennung, Export MD/JSON/CSV |

### Herkunft der Funktionen
- **Spezifikation (CLAUDE.md)**: Investitionsparameter, Rechenkern, Steuerlogik, Ausgabe-Struktur, Abnahmetests.
- **Kalkulation_Immo.xlsx**: Stellplatzmiete, Leerstand, IH/CapEx 1 %, Verwaltung, sonstige Kosten (Versicherung/Rechtsschutz), Mietsteigerung in Stufen, Total Return.
- **immocation „Roter Faden“**: Kaufnebenkosten nach Bundesland, Anfangsinvestitionen/Sonderumlagen, 2 Darlehen, Zinsbindung, Volltilgung, Gebäudeanteil/AfA, Grenzsteuersatz, Wert-/Vermögensentwicklung, Zinsänderungsrisiko (max. Anschlusszins), 15-%-Grenze, Bankgespräch, Haushalts- und Vermögensrechnung, Ampel-Schwellen.

## Architektur

```
app.py                       Streamlit-UI (nur Darstellung, keine eigene Rechenlogik)
src/realestate/
  models.py                  Pydantic-Datenmodell (nullable, Quellenstatus)
  config.py                  Laden von config/defaults.json
  finance.py                 Erwerbskosten, Tilgung, Cashflow, Kennzahlen, Break-even
  tax.py                     ESt-Tarif, Soli, KiSt, AfA, Steuerwirkung
  projection.py              Mehrjahresprognose, IRR, max. Anschlusszins
  stress.py                  Stresstests (alle über finance.analyze)
  scoring.py / validation.py Lage-Score, Gesamtbewertung, Ampel, Red Flags, Plausibilität
  rentcompare.py             Vergleichsmieten, § 558 / § 559 BGB
  extract.py / geocode.py    URL-/Text-Extraktion, optionales Geocoding (OSM Nominatim)
  storage.py                 SQLite
  report.py / charts.py      Export, Diagramme
  pipeline.py                Bündelt eine komplette Analyse (eine Quelle für UI, Report, Speicherung)
  checklists.py / broker.py / household.py / atlas.py
config/defaults.json         Editierbare Defaults, GrESt-Tabelle, Ziele, Ampel, Modellversion
data/examples.json           Historische Vergleichsdaten (nicht verifiziert) – erzeugt durch scripts/build_examples.py
data/local/                  Lokale Datenbank (git-ignoriert, enthält persönliche Parameter)
```

Grundsätze: Raten intern als Dezimalzahlen, Geld als double, Rundung erst bei Anzeige; fehlende Werte sind
`None`, nie stillschweigend 0; Webseiteninhalt ist untrusted data; keine externen Aktionen (kein Versand, keine Angebote).

## Versionierung & Entwicklung

- SemVer für die App, separate **Modell-Version** für Rechenregeln (siehe `CHANGELOG.md`).
- Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`).
- Jede Formeländerung: Test ergänzen → `pytest` → Modell-Version in `config/defaults.json` erhöhen → CHANGELOG.
- CI (GitHub Actions): Ruff + Pytest auf Python 3.11/3.12.

## Bekannte Grenzen

- **URL-Extraktion**: große Portale (z. B. ImmoScout24) blockieren automatisierte Abrufe häufig. Es werden
  keine Sperren umgangen – dann Exposé-Text einfügen. Die Extraktion ist regelbasiert; Mietart (kalt/warm) wird
  nie automatisch angenommen, Einzelmieten bei Paketen müssen manuell erfasst werden.
- **Karten** laden Kacheln von OpenStreetMap im Browser; **Geocoding** benötigt Internet (Nominatim, 1 Anfrage/s).
- **Preisatlas**: keine eingebauten Marktdaten (keine erfundenen Werte). Befüllung über eigene Analysen und
  eigene Recherche/CSV. immocation-Standortdaten werden nicht übernommen.
- **Steuer**: vereinfachte Modellrechnung; zvE-Schätzung aus Brutto ist eine Näherung. Verlustvortrag,
  Werbungskosten der Finanzierung (z. B. Grundschuldbestellung), Inventar-AfA und Sonder-AfA nicht modelliert.
- **Lage-Score** und **Gesamtbewertung** sind qualitativ, keine statistisch validierte Prognose.
- Mietrechtliche Hinweise (§§ 556d, 558, 559 BGB) sind vereinfacht; lokale Verordnungen prüfen.
- Optionale LLM-gestützte Extraktion ist vorbereitet (Extra `llm`), aber noch nicht implementiert.
