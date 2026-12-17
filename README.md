# Eigentum kaufen – Immobilienanalyse für Kapitalanleger

Lokales Analyse-Tool für deutsche Wohnimmobilien (insbesondere Wohnungspakete) als Kapitalanlage.
Ziel ist eine **belastbare Kaufentscheidung**, nicht die Bestätigung eines Kaufwunsches. Inseratsdaten,
Recherche, Annahmen und berechnete Ergebnisse werden getrennt und mit Status (belegt / angenommen /
unbekannt / widersprüchlich) geführt.

> Keine Steuer-, Rechts- oder Anlageberatung. Steuer- und Rechtsparameter (GrESt, ESt-Tarif, AfA,
> Mietrecht) sind Modellstand und vor produktiver Nutzung amtlich zu prüfen.

## Schnellstart

### Windows-Programm (ohne Python)

Unter **Releases** das neueste `Immobilien-Tool-<Version>-windows.zip` herunterladen, entpacken und
`Immobilien-Tool.exe` doppelklicken (siehe `START_HIER.txt`). Daten liegen unter
`C:\Users\<Name>\Immobilien-Tool\daten` und bleiben bei Updates erhalten. Das ZIP baut der Workflow „Release“
automatisch beim Veröffentlichen eines Releases (inkl. Selbst- und Starttest).

### Aus dem Quellcode

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Dann im Browser `http://localhost:8501` öffnen. Erste Schritte:
1. **Objekt erfassen** → Inserats-URL eingeben (oder Exposé-Text einfügen, Beispiel laden, leer anlegen).
2. Daten prüfen/ergänzen, v. a. **Einzelmieten mit Mietart**, Hausgeldaufteilung, Provision → *Übernehmen*.
3. **Analyse** → Kennzahlen, Diagramme, Regler in der Seitenleiste; unter *Export* versioniert speichern.
4. **Dashboard** / **Rendite-Preisatlas** → Objekte vergleichen, Karte.

Bedienung „für Dummies“: [HILFE.md](HILFE.md) (auch in der App unter „Hilfe“).

Optional für KI-Funktionen und amtliche Statistik (nie ins Repository schreiben):

```bash
export ANTHROPIC_API_KEY="sk-ant-..."   # nur für die optionale, kostenpflichtige API-Variante
export GENESIS_USER="..."               # kostenloses Konto bei regionalstatistik.de
export GENESIS_PASSWORD="..."           # (alternativ GENESIS_TOKEN)
```

Prüfungen (wie im GitHub-Check „Tests“):

```bash
ruff check .
ruff format --check .
mypy
python -m pytest --cov
```

`tests/test_qs_faelle.py` enthält die Prüffälle der Qualitätssicherung (positive Rendite, negativer Cashflow,
Sanierung, Sondertilgung, Anschlusszins, Leerstand, Vergleich, fehlende Lage, Preisänderung, Verkauf, Grenzfälle).

`mypy` prüft die Typangaben in `src/realestate`, vor allem Rechnungen mit Werten, die fehlen (`None`) können.

Der Check „Tests“ läuft zusätzlich jeden Montag mit den neuesten Bibliotheksversionen; schlägt er fehl, hat ein
Update etwas gebrochen. Dependabot schlägt Updates fest gepinnter Versionen (PyInstaller, GitHub-Actions) als eigene
Pull Requests vor. Offene Datenbankverbindungen in Tests gelten als Fehler (`filterwarnings` in `pyproject.toml`).

`--cov` misst die Testabdeckung von `src/realestate` und `seiten`. Der Check schlägt fehl, wenn sie unter die
Untergrenze `fail_under` in `pyproject.toml` fällt. Die Liste zeigt je Datei die Zeilen, die kein Test erreicht.

## Agenten für die Codeprüfung

Der optionale Workflow **Agentenprüfung** ergänzt die normale CI bei größeren oder kritischen Änderungen.
Code-Reviewer, Test-Agent und Fachlogik-Prüfer arbeiten mit versionierten Definitionen und Skills; ihre
Ergebnisse erscheinen gemeinsam am Pull Request. Zugangsdaten werden einmal als GitHub-Secret eingerichtet.
Die [Übersicht der Agenten](docs/AGENTEN.md) verlinkt alle Definitionen, Skills, Läufe und Aktivierungsschritte.
Fehlende Zugangsdaten oder abgebrochene Prüfungen werden ausdrücklich als unvollständig gemeldet.

## Funktionen

| Bereich | Inhalt |
|---|---|
| Erfassung | Neue Analyse in sechs Schritten (Objekt, Kaufpreis & Nebenkosten, Einheiten & Mieten, Gebäude & Zustand, Finanzierung, Prüfen & Ergebnis) mit Fortschritt, Zwischenspeichern je Schritt und Ergebnis am Rand; nach jedem Import direkt in die Analyse mit markierten Lücken und Sprung in den passenden Schritt |
| Oberfläche | Navigation in acht Bereichen (Dashboard, Meine Immobilien, Neue Analyse, Immobilienvergleich, Standortanalyse, Finanzierung, Berichte, Einstellungen) mit Umschalter je Bereich und eigener Adresse je Seite (alte Lesezeichen leiten weiter); Kennzahlen, Abschnitte und Formulare als Karten; aktuelles Objekt, fällige Aufgaben und Preis-Meldungen immer in der Seitenleiste; Objekt-Kopf mit Adresse, Preis und Datenqualität; Objekt-Dashboard mit Objekt und Szenario oben, darunter groß „Monatlicher Überschuss/Zuschussbedarf vor Steuern“ mit Aufschlüsselung (Mieteinnahmen − laufende Kosten − Kreditrate, rechtsbündig mit Vorzeichen und Text), Aktionen „Finanzierung bearbeiten“ und „Szenario vergleichen“, Verlauf über 10/20/30 Jahre mit Miet- und Kostensteigerung direkt am Diagramm (Nulllinie, erstes positives Jahr, Ausgangsannahme auf derselben Skala, Jahr wählen für genaue Beträge), Zusammenfassungen (Finanzierung, Einnahmen & Ausgaben, Rendite, Lage mit Vergleichswerten aus Zensus 2022, Mietspiegel und Vergleichspreisen samt Stand des Live-Abgleichs, Risiko mit Liste der erkannten Risiken) und Diagrammen (Gesamtinvestition, Finanzierungsstruktur, anfänglicher Cashflow nach Steuern mit Einnahmen/Ausgaben, Kaufnebenkosten, Cashflow, Vermögen, Szenarien, Zins/Tilgung); Objekt-Arbeitsbereich mit neun Bereichen (Übersicht, Mieten, Finanzierung, Steuern, Lage, Technik & WEG, Dokumente, Risiken, Entscheidung); Bedienung durchgehend deutsch (ohne Entwickler-Knopf „Deploy“); Theme in Dunkelblau hell und dunkel (Kontrast ≥ 4,5:1, automatisch geprüft); einheitliche Statuszeichen (farbige Linien-Icons im Text, ✓ ~ ! ✗ ? in Tabellen) statt Emojis – ein Test verhindert neue Emojis; Kennzahlen am Handy zwei nebeneinander; Hinweis „keine Beratung“ einmal in der Seitenleiste statt unter jeder Seite |
| Dashboard | Übersicht: Kennzahlen (Favoriten, Objekte in Prüfung, geplante Käufe), Aufgaben je eine Zeile zum Abhaken, Fristen, fehlende Unterlagen als Matrix Objekt × Unterlage, Objektkarten mit Titelbild, Favorit, Statuswechsel und nächstem Schritt, Filter nach Ort, Budget, Eigenkapital, Rendite, Cashflow, Zustand und Status (fehlende Werte werden gezählt, nie als 0 gewertet); darunter Kennzahlen gespeicherter Analysen mit Filter und Sortierung, nächste Aktionen (fällige Aufgaben, Preis-Meldungen, unbelegte Mieten) mit Link zur Seite, Trends von Kaufpreis und Cashflow je gespeicherter Analyse, Preisverlauf aus der Preisüberwachung |
| Erfassung | Vier Wege statt sieben: *Link & Dateien* (Links und Dateien einzeln oder gemischt, auch ganze Objektordner als ZIP/RAR; Unterlagen landen beim Objekt des Links bzw. Exposés), *Text einfügen*, *KI über claude.ai*, *Laden & Neu*. Import aus URL mit Fortschritt, Quellenbelegen und Abgleich bei bereits gespeicherten Inseraten (Widersprüche je Feld entscheiden, nichts wird still überschrieben), Text/PDF (auch Wert in Folgezeile, Straße mit Hausnummer, Fläche/Zimmer/Miete je WE; Makler-Datenblätter mit Objektzeile statt Briefkopf, Stellplatz als eigene Einheit, Bundesland aus PLZ als Annahme, belegt bei passendem Ort laut amtlicher Gemeindeliste oder per Haken „geprüft“; Jahreswerte wie „Hausgeld p. a.“ auf den Monat umgerechnet, Soll-Miete und Preis je m² nicht verwechselt, „1,2 Mio. €“ verstanden) und claude.ai-Antworten (tolerant); Maske mit Liste „Noch offen“, Plausibilitätshinweisen und kompakter Einheitentabelle; Stammdaten mit letzter Modernisierung, Geschossen, Aufzug, Grundstücksfläche (Vorgabe für den Bodenwert), je Wohnung Etage und Balkon/Terrasse/Garten |
| Kalkulation | **Finanzierungsmodus** an einer Rechenstelle (Standard: Bank finanziert den Kaufpreis, Nebenkosten aus Eigenkapital; wahlweise Vollfinanzierung oder Eigenkapital selbst festlegen; Altanalysen behalten ihr Eigenkapital), Erwerbskosten je Bundesland, Notar und Grundbuch getrennt, Provision inkl. Mindestbetrag, Bankgebühren und Bereitstellungszinsen (aus Eigenmitteln, Gesamtkapitalbedarf), Zinsen bis Zinsbindungsende und Volltilgung, Vollfinanzierung inkl. tatsächlicher Nebenkosten (kein 110-%-Deckel), Plausibilitätsprüfung aller Annahmen (Bereiche in `config/defaults.json`), Rate, Restschuld, Volltilgung, 2. Darlehen (ersetzt einen Teil des Hauptdarlehens), Sondertilgung (getrennt vom laufenden Cashflow, im IRR als Auszahlung), Anschlusszins |
| Cashflow | Mietausfall 3 %, Hausgeld (n.u. inkl. WEG-Rücklage, keine Doppelzählung), Mietverwaltung 35 €/WE, Leerstandskosten, private Rücklage 1 % KP |
| Sanierung | Bauteilregister mit Eigentum, Erneuerung, Zustand und Kostenquelle; Zeitplan 30 Jahre mit Kostensteigerung; Finanzierung aus WEG- bzw. privater Rücklage, Sonderumlagen und Eigenmittel ohne Doppelbelastung; **Maßnahmenplan** je Maßnahme mit Kosten, Jahr, Priorität, Mehrmiete, Einsparung und Steuerart, Kostenpuffer 15 %, Wirkung auf Cashflow, AfA, Wert und IRR (15-%-Grenze und § 559 BGB geprüft) |
| Marktwert | Vergleichs-, Ertrags-, Sachwert und DCF getrennt (vereinfacht nach ImmoWertV), Transaktionen vor Angeboten, BORIS-Bodenrichtwert mit Stichtag, Grundstücksanteil aus Fläche × MEA, Liegenschaftszins/Sachwertfaktor und Mietspiegel mit Quelle und Stand (Hinweis bei veralteten Belegen), Grundstücksmarktbericht als PDF einlesen (Fundstellen mit Seite, Übernahme nur auf Auswahl), Marktwertband getrennt vom Investitionspreis; fehlende Daten = unbekannt |
| Verhandlung | Rendite-Preise 9/10 %, CF-neutral vor/nach Steuern, maximaler Eigenzuschuss, Erstangebot/Ziel/Abbruchgrenze, belegte Argumente mit Quelle, Angebotsentwurf ohne Versand |
| Entscheidung | Kauf-Freigabe (Nein / Gesperrt / Nur mit Preisnachlass / Freigabe), harte Ausschlusskriterien (optional auch Überschwemmungsgebiet festgesetzt/HQ100), Hochwasser-Befund als Risiko, Schnellcheck und Expertenmodus, nächste Schritte, Investmentmemorandum als PDF und Excel mit denselben Zahlen |
| Kennzahlen | Brutto-/Nettorendite, Cap Rate, Gesamt- und Eigenkapitalrendite, Faktor, NOI, DSCR, Debt Yield, CoC, IRR, Kapitalwert, Eigenkapitalmultiplikator, Amortisationsdauer, Break-even-Miete/-Preis, Zielpreise 7–12 %, Angebotsstrategie; Reiter *Kennzahlen* mit Formel und Eingangswerten je Kennzahl und Meilensteinen nach 5–30 Jahren (realisiert vs. nicht realisiert) |
| Steuern | AfA nach Baujahr, Gebäudeanteil (auch aus Bodenwert), 15-%-Grenze mit Restspielraum, AfA-Varianten (Gutachten, degressiv, Denkmal) mit Voraussetzungen, Verlustvortrag, Finanzierungsnebenkosten, Privat vs. GmbH, Steuerergebnis ohne Tilgung/Rücklagen, vereinfacht & progressiv (§ 32a EStG, Soli, KiSt), Szenarien 25/30/35/38,5 % |
| Entwicklung | Prognose bis 50 Jahre: Miete (jährlich, in Stufen oder je Jahr selbst festgelegt – auch je Szenario), Kosten, Wert, Restschuld, Nettovermögen, kumulierter CF, IRR (auch bei Vollfinanzierung); Verkauf je Jahr mit Kosten, Vorfälligkeit und Spekulationssteuer (steuerfrei erst nach mehr als 10 Jahren), NPV, reale Werte, ETF-Vergleich mit identischen Zahlungen |
| Szenarien | Best/Base/Worst (optimistisch/Basis/vorsichtig, anpassbar) als Matrix mit IST- und SOLL-Miete, Langfristvergleich mit DSCR je Meilenstein; **Entwicklung über die Jahre** (10/20/30 Jahre wählbar) als Konservativ/Realistisch/Optimistisch: Cashflow im letzten Jahr des Zeitraums (Jahr 1 zum Vergleich), ab wann der Cashflow positiv ist (vor/nach Steuern), Reparaturpuffer mit Betrag und Warnung bei unplausibler Höhe, Vergleichstabelle, je Kennzahl ein Vergleichsdiagramm und je Szenario acht Diagramme (Miete/Kosten/Rate, jährlicher und kumulierter Cashflow, Restschuld/Tilgung, Zins-/Tilgungsanteil, Restschuld je Darlehen, kumulierter Zinsaufwand, Wert/Eigenkapital) mit aufklappbarer Zahlentabelle; Jahr 1 = IST, danach Prognose gekennzeichnet; Kostensteigerung je Szenario einstellbar, Änderungen wirken sofort; Hinweis, wenn die Rate nach der Zinsbindung nur noch Zinsen deckt |
| Investoren-Kennzahlen | Analyse → Übersicht: drei Gruppen (Investition & Finanzierung, laufender Cashflow Jahr 1, Rendite & Vermögensaufbau) mit Zeitraum (einmalig, € / Monat, € / Jahr), Herkunft (IST/berechnet/Prognose) und Berechnungsgrundlage; Kernwerte hervorgehoben, Cashflows grün/rot mit Pfeil, fehlende Werte als „fehlt“ |
| Schnittstelle | `python -m realestate.api eingabe.json`: Objekt und abweichende Annahmen als JSON rein, Kennzahlen mit Formel und Eingangswerten, Szenarien, Befunde als JSON raus – dieselbe Rechnung wie die App (Konsistenztest), ohne Speichern und ohne Netzabruf |
| Stresstests | Sensitivität („Was bewegt den Cashflow am stärksten?“, Tornado über Zins, Miete, Mietausfall, Hausgeld, Kaufpreis); Zins 2–8 %, Hausgeld 40–150 €/WE, Leerstand je Einheit, Mietänderung, Sonderumlage, Heatmap Kaufpreis × Zins; Monte-Carlo-Risikosimulation mit korrelierten Risiken, Quantilen und Liquiditätsreserve |
| Lage | Lage-Score 0–100 mit Begründung je Kriterium, Radar, Karte, Recherche-Links; Standortbewertung Makro/Mikro/Zukunft mit Abdeckung, Quelle je Indikator und Zielgruppen – Mikroscore nur mit hausnummerngenauer Adresse |
| Mieten | Vergleichsmieten mit Quelle/Datum, Statistik, § 558 BGB (Kappung 15/20 %, Fristen), Modernisierungsumlage |
| Preisatlas | Karte & Ranking €/m², Miete/m², Rendite aus eigenen Analysen, historischen Daten und eigener Recherche (CSV-Import/-Export); Karte wahlweise nach Rendite (Ampelstufen), Kaufpreis oder Miete je m² gefärbt, unbekannte Werte grau; fehlende Ortsmittelpunkte auf Knopfdruck über OpenStreetMap; Flächenkarte der Zensus-2022-Miete je m² (1 km / 100 m) |
| Checklisten | ~100 Punkte: Exposé-Prüfung, Unterlagen, Besichtigung, Finanzierung/Bank, Kaufvertrag/Notar, Übergabe/Steuer, je Objekt gespeichert |
| Kommunikation | Makleranfrage-Baukasten (kurz/ausführlich, nie automatischer Versand) |
| Preisüberwachung | Suchauftrags-Mails (.eml/Text) und CSV-Listen einlesen, Preisverlauf je Inserat, Meldungen bei Preisänderung und Wiederveröffentlichung, Dubletten über Portale, Filter nach Suchprofil – ohne automatischen Portalabruf |
| KI-Komitee | Acht Rollen (Makler bis Risikoprüfer) bewerten mit denselben Zahlen wie das Memorandum; Belege werden gegen den Rechenkern geprüft, Widersprüche gezeigt; kostenlos über claude.ai, optional per API – die regelbasierte Freigabe bleibt maßgeblich |
| Portfolio | Bestand aus der Phase „Bestand“: Darlehen (auch eines für mehrere Objekte) genau einmal gezählt, Cashflow vor/nach gemeinsamer Steuer, Reserve-Reichweite, Klumpenrisiken nach Bank, Zinsbindung, Ort und WEG, Fristen, Kaufwirkung eines Kandidaten |
| Bank | Bank-Sicht (LTV, Beleihungsauslauf, Haushalt nach Kauf, Anschluss), Haushaltsrechnung und Vermögensaufstellung mit Stichtag, Kommentar und „verpfändet“ (freies Vermögen), einseitige Investitionsübersicht |
| Ampel-Grenzwerte | Bruttorendite, Nettorendite, DSCR, Cashflow operativ und nach Steuern, Eigenkapitalrendite (Jahr 1); in den Einstellungen änderbar (lokal), steuern Ampeln und Zielkriterien; Berichte vermerken eigene Grenzwerte |
| Daten | SQLite lokal, versionierte Analysen (App- + Modellversion), Dublettenerkennung, Export MD/JSON/CSV |
| Live-Abgleich | Automatisch: Gemeinde/Bundesland/AGS (OSM Nominatim), Einwohner-Zeitreihe (Wikidata; Diagramm zeigt die letzten 30 Jahre), Umfeld (OSM Overpass, mit Ersatzservern: ÖPNV, Versorgung inkl. Krankenhaus, Kita/Schule, Park/Spielplatz, Störfaktoren wie Spielhalle/Casino/Wettbüro/Rotlicht); Zensus 2022 (Destatis): Miete je m² und Leerstand im 100-m-/1-km-Raster um das Objekt, einmal laden, dann offline; Bodenrichtwert am Objektpunkt aus BORIS (13 Länder: Sachsen, NRW, Niedersachsen, Berlin, Brandenburg, Hessen, Rheinland-Pfalz, Sachsen-Anhalt, Mecklenburg-Vorpommern, Thüringen; Hamburg, Bayern, Baden-Württemberg, Bremen, Saarland, Schleswig-Holstein mit Begründung als nicht angebunden markiert; Acker-/Waldzonen ausgeblendet; neuestes Jahr mit Wert, Stichtag sichtbar); Cache mit automatischer Erneuerung nach 30 Tagen; Regionalstatistik mit eigenem kostenlosem Konto: Arbeitslosenquote, Wohnungsbestand und Neubauquote des Kreises; Bevölkerungsprognose 2045 je Kreis aus einem selbst importierten PDF (Sekundärquelle, nur lokal, Kreis vom Nutzer bestätigt); Wohngeld-Mietenstufe I–VII der Gemeinde bzw. des Kreises (Anlage WoGV, im Tool hinterlegt); Wertentwicklung von Eigentumswohnungen im Kreistyp (Preisindex Destatis nach siedlungsstrukturellem Kreistyp, Zuordnung BBSR; 5 und 10 Jahre, im Tool hinterlegt) mit vorsichtigem Vorschlag für die Wertsteigerung, Übernahme per Knopf; Bauzinsen der Bundesbank (Effektivzins Neugeschäft je Zinsbindung) als Vergleich zum eigenen Sollzins, 7 Tage zwischengespeichert; Überschwemmungsgebiete am Objektpunkt: bundesweit Hochwassergefahrenkarten der BfG (HQhäufig/HQ100/HQextrem, Fluss und Küste), in Sachsen zusätzlich festgesetzt/gefährdet (LfULG) |
| Dokumente & Risiken | Mehrere Dateien/Links auf einmal; lokale Risikosuche in WEG-Protokollen, Wirtschaftsplänen, Abrechnungen, Exposés und Makler-Mails; Reiter „Stärken & Risiken“ mit Bauteil-Lebensdauer, Rücklagen-, Hausgeld-, Lage- und Mietbewertung; Erhaltungs-/Milieuschutzsatzung und Sanierungsgebiet (§§ 142, 172 BauGB) als Prüfhinweis, aus dem Exposé erkannt; Bildvorschau (Grundrisse, Fotos); eigene Excel-Kalkulation als Vergleich neben der Tool-Rechnung (Zelle als Beleg, nie übernommen); Mietvertrag (Kaltmiete, Mietbeginn, Vertragsart), Energieausweis (Kennwert, Klasse – sonst aus dem Kennwert abgeleitet) und Grundbuchauszug (Erbbaurecht, Abt. II/III, Vermerke) füllen nur Lücken, Abweichungen werden gemeldet; Kürzel im Dateinamen (MV, EV, WP, HGA …) auch bei Scans; Typ je Datei korrigierbar und „Unterlagen neu auswerten“ (nur Lücken füllen); Zuführung der eigenen Wohnung aus Einzelwirtschaftsplan/-abrechnung (sonst nach MEA), Aufzug, Denkmal, Erhaltungssatzung und Sanierungsgebiet aus Protokollen, Abrechnungen und Grundbuch nur mit Beleg; Titelbild ohne Grundrisse fremder Wohnungen, selbst wählbar; Rücklage, Zuführung und geplante Maßnahmen aus WEG-Unterlagen fließen anteilig in *Stärken & Risiken*, Rücklagenstand und Grundbuch (Wohnungsgrundbuch = Volleigentum) zählen auch in Datenqualität und *Nächster Schritt*; SWOT-Übersicht (Stärken, Schwächen, Chancen, Risiken – offene Punkte zählen nicht als Risiko), Aufzug/Etage und Außenflächen als Punkte |
| KI kostenlos | Auftragstexte für claude.ai (eigenes Abo): Exposé-Auslese, Dokumentprüfung, Standortrecherche; Antwort einfügen → geprüft übernommen. Unterlagen-Paket: alle PDFs eines Objekts (auch Scans) als eine Datei zum Hochladen; Rücklage, Maßnahmen und Funde der Antwort fließen in *Stärken & Risiken* |
| KI per API (optional, kostenpflichtig) | Claude liest Exposé-Text, PDF, Scans und Screenshots inkl. Einzelmieten mit Beleg; Standortrecherche per Websuche (Mietspiegel, Angebotsmieten, Zensus, Leerstand, Arbeitsmarkt) mit Quellen |
| Investmentrechner | Schnellrechnung mit offengelegten Formeln (Gesamtinvestition, Eigenkapitalbedarf, Brutto-/Nettorendite, Cashflow Monat/Jahr), Steuerwirkung separat (einmalige Entlastung aus Renovierung getrennt vom Monatswert), Zielmiete als getrennte Annahme, Szenarien optimistisch/Basis/vorsichtig mit Anschlussfinanzierung (je Stellschraube anpassbar, lokal gespeichert) und Langfristvergleich nach 5–30 Jahren (kumulierter Cashflow, Restschuld, Equity, Vermögen bei Verkauf, DSCR, IRR), Stresstest, maximaler Kaufpreis aus mehreren Kriterien (Mindest-Cashflow, Mindest-Nettomietrendite, Eigenkapital deckt Nebenkosten) mit bindendem Kriterium und Hinweis, wenn sie nicht gleichzeitig erreichbar sind; Info-Symbol ⓘ an allen Kennzahlen (Bedeutung, Formel, Kosten, Einordnung, Grenzen) |
| Objektakte | Kaufprozess Neu → Vorauswahl → Besichtigung → Prüfung → Angebot → Finanzierung → Notartermin → Gekauft mit Verantwortlichen, Fristen und offenen Punkten; Aufgaben, Kontakte (nur lokal), Notizen, Pflichtunterlagen (ETW inkl. WEG), automatischer Preisverlauf; *Nächster Schritt*: offene Angaben nach ihrer Wirkung auf den Cashflow (€/Monat) sortiert, blockierende zuerst – mit dem normalen Rechenkern, ohne neue Formeln |
| Prozess | Phasen von Neu bis Bestand (ältere Phasennamen werden beim Lesen übersetzt), automatische Aufgaben mit Fristen, Suchprofil-Schnellcheck, Preisüberwachung, Besichtigungsprotokoll. Jede Funktion nur an einem Ort: WEG-Maßnahmen/Sonderumlagen und Dokumente in der Analyse, Kaufpreisangebot unter Zielpreise & Verhandlung, Bankangebote-Vergleich im Bankgespräch, Fristen nach dem Kauf im Portfolio |
| Vergleich | Bis zu 4 Objekte mit denselben aktuellen Annahmen; gewichtete Bewertung (Wirtschaftlichkeit, Lage, Zustand, Risiken) in Stufen gut/mittel/schwach statt Punktzahlen, bester Wert je Zeile hervorgehoben statt Ampel in jeder Zelle, „praktisch gleichauf“ bei knappem Abstand und Warnung, wenn ±10 Pp. Gewicht die Reihenfolge kippen, mit Erklärung und getrennter Datenvollständigkeit, Datenlage je Feld (belegt/geschätzt/fehlt); jedes erfasste Angebot wird automatisch gespeichert; keine doppelten Objekte beim Import (gleiche Inserats-ID, gleicher Link oder gleiche Adresse mit gleicher Wohnfläche → Abgleich statt neuem Objekt), sonst Duplikat-Hinweis (Adresse, Ort+Fläche+Preis); Knopf „Löschen“ auf jeder Objektkarte, in der Objektakte und beim Erfassen; Finanzierung je Objekt (Gesamtkapitalbedarf, Eigenkapital, Darlehen, Zins/Tilgung, Restschuld und Zinsen bis Zinsbindungsende, IRR) |
| Fokus-Modus | Seiten unter Einstellungen aus der Navigation ausblenden (bleiben per Link erreichbar); lokaler Zähler der Seitenaufrufe als Grundlage zum späteren Zusammenlegen |
| Geschwindigkeit | Zwischenspeicher je Objekt: Dashboard, Vergleich und Schnellcheck rechnen nur neu, wenn sich Objektdaten, Annahmen oder Rechenregeln ändern |
| Beispieldaten | fünf fiktive, als „BEISPIEL –“ gekennzeichnete Objekte zum Ausprobieren, unter Einstellungen ladbar und entfernbar |
| Tilgung | frei wählbar: Anfangstilgung %, Wunschrate €/Monat oder schuldenfrei in n Jahren; Zins, Tilgung und einmalige Sondertilgung je Jahr und Darlehen änderbar |
| Rücklage & Zinsrisiko | eigene Rücklage als % vom Kaufpreis oder €/m² mit Empfehlung (Peters'sche Formel); gleiche Rate bis Anschlusszins X, Mehrkosten je Prozentpunkt; Vermögenszuwachs mit/ohne Wertsteigerung; Hochrechnung für ein gewähltes Jahr |

### Herkunft der Funktionen
- **Spezifikation (CLAUDE.md)**: Investitionsparameter, Rechenkern, Steuerlogik, Ausgabe-Struktur, Abnahmetests.
- **Kalkulation_Immo.xlsx**: Stellplatzmiete, Leerstand, IH/CapEx 1 %, Verwaltung, sonstige Kosten (Versicherung/Rechtsschutz), Mietsteigerung in Stufen, Total Return.
- **immocation „Roter Faden“**: Kaufnebenkosten nach Bundesland, Anfangsinvestitionen/Sonderumlagen, 2 Darlehen, Zinsbindung, Volltilgung, Gebäudeanteil/AfA, Grenzsteuersatz, Wert-/Vermögensentwicklung, Zinsänderungsrisiko (max. Anschlusszins), 15-%-Grenze, Bankgespräch, Haushalts- und Vermögensrechnung, Ampel-Schwellen.

## Architektur

```
app.py                       Start der Oberfläche: Seite, Navigation, Sitzung
seiten/                      Streamlit-Seiten (nur Darstellung, keine eigene Rechenlogik)
  basis.py                   gemeinsamer Zustand (Datenbank, Sitzung), Seitenleiste, Bausteine
  erfassen.py analyse.py …   eine Datei je Seite bzw. Seitengruppe
src/realestate/
  models.py                  Pydantic-Datenmodell (nullable, Quellenstatus)
  config.py                  Laden von config/defaults.json
  finance.py                 Erwerbskosten, Finanzierungsmodus, Tilgung, Cashflow, Kennzahlen, Break-even
  api.py                     zentrale Schnittstelle: JSON rein/raus, Kommandozeile (für andere Programme und KI)
  kennzahlen.py              Kennzahlen-Übersicht mit Formel/Erklärung, Meilensteine 5–30 Jahre
  tax.py                     ESt-Tarif, Soli, KiSt, AfA, Steuerwirkung
  beobachtung.py             Preisüberwachung: Suchauftrags-Mails/CSV, Preisänderung, Wiederveröffentlichung, Dubletten
  komitee.py                 KI-Investment-Komitee: Auftrag aus dem Rechenkern, Belegprüfung, Widersprüche
  betrieb.py                 Sicherung/Restore-Test, Migration (nur ergänzend), Neuberechnung, sichere Dateinamen/URLs
  portfolio.py               Bestand: Darlehen einmal gezählt, gemeinsame Steuer, Klumpen, Fristen, Kaufwirkung
  steueroptimierung.py       Kaufpreisaufteilung, AfA-Varianten, 15-%-Spielraum, Verlustvortrag, Privat vs. GmbH
  projection.py              Mehrjahresprognose, IRR, max. Anschlusszins
  stress.py                  Stresstests (alle über finance.analyze)
  scoring.py / validation.py Lage-Score, Gesamtbewertung, Ampel, Red Flags, Plausibilität
  rentcompare.py             Vergleichsmieten, § 558 / § 559 BGB
  extract.py                 URL-/Text-Extraktion
  wegunterlagen.py           WEG-Kennzahlen aus Protokollen/Wirtschaftsplan
  grundbuch.py               Grundbuchauszug: Erbbaurecht, Lasten Abt. II, Grundschulden Abt. III
  unterlagenpaket.py         alle PDFs eines Objekts als Paket für claude.ai
  mietvertrag.py             Mietvertrag auslesen und mit den Einheiten abgleichen
  regionalstatistik.py       Regionaldatenbank: Flatfile-CSV lesen, Kreiswerte, Neubauquote, Zugang testen
  zensus.py                  Zensus-2022-Gitterdaten: EPSG:3035-Umrechnung, Miete/Leerstand im Umkreis, Kartenflächen
  kreisraster.py             Kreistabelle aus vom Nutzer importiertem PDF (BBSR-Prognose 2045, Sekundärquelle)
  storage.py                 SQLite (nur ergänzende Schemaänderungen)
  marktdaten.py              Live-Abgleich öffentlicher Datenquellen mit Cache
  eingabe.py                 Prüfungen der Erfassung: fehlende Angaben, Plausibilität, Wertebereiche
  ki.py                      optionale KI-Auslese und Standortrecherche (Anthropic)
  prozess.py                 Phasen, Aufgaben, Schnellcheck, Besichtigung, Bankangebote, Fristen
  dokumente.py               Text aus Dateien, Dokumenttyp, Risikosuche mit Beleg
  risiken.py                 Stärken-&-Risiken-Übersicht
  weg.py                     WEG-Maßnahmen, Verteilungsschlüssel, Sonderumlagen, Liquiditätslücke
  bank.py                    Bank-Sicht: LTV, Beleihungswert/-auslauf, Haushalt nach Kauf, Anschluss
  datenqualitaet.py          Pflichtfelder, Belegstatus, Konflikte, Qualitätsquote
  sanierung.py               Bauteilregister, Sanierungsfahrplan, Rücklagen und Sonderumlagen
  langfrist.py               Langfristvergleich der Szenarien (Meilensteine, Vermögen bei Verkauf)
  glossar.py                 Erklärungen der Kennzahlen für Info-Symbole, Kennzahlen-Tabelle und Vergleich
  swot.py                    SWOT aus Stärken & Risiken, Mietpotenzial, Marktwert und Zinsrisiko
  massnahmen.py              Maßnahmenplan: Kosten mit Puffer, Mehrmiete, Einsparung, Steuer (15-%-Grenze)
  standort.py                Makro-, Mikro-, Zukunftsscore, Zielgruppen, Datenabdeckung
  verkauf.py                 Exit je Verkaufsjahr (Kosten, Vorfälligkeit, Spekulationssteuer, IRR/NPV) und ETF-Vergleich
  montecarlo.py              Monte-Carlo-Simulation kombinierter Risiken (reproduzierbar per Seed)
  marktwert.py               Vergleichs-, Ertrags-, Sachwert, DCF und Marktwertband
  marktbericht.py            Grundstücksmarktbericht (PDF): Fundstellen mit Seite, Übernahme auf Auswahl
  verhandlung.py             Preisgrenzen, belegte Argumente, Angebotsentwurf
  entscheidung.py            Kauf-Freigabe, Ausschlusskriterien, nächste Schritte, Memorandum (PDF/Excel)
  report.py / charts.py      Export, Diagramme
  design.py                  Designsystem: Navigationsbereiche, Kontrastprüfung, zentrales CSS (Theme: .streamlit/config.toml)
  verlauf.py                 Entwicklung je Szenario über 10/20/30 Jahre (Jahreswerte, Cashflow-Wende, Vergleich, Tabelle)
  trends.py                  Dashboard-Trends (Analyse-Verlauf, Preisverlauf) und nächste Aktionen
  importabgleich.py          Erneuter Import: Lücken ergänzen, Widersprüche je Feld, nie still überschreiben
  pipeline.py                Bündelt eine komplette Analyse (eine Quelle für UI, Report, Speicherung)
  checklists.py / broker.py / household.py / atlas.py
config/defaults.json         Editierbare Defaults, GrESt-Tabelle, Ziele, Ampel, Modellversion
data/examples.json           Historische Vergleichsdaten (nicht verifiziert) – erzeugt durch scripts/build_examples.py
data/local/                  Lokale Datenbank (git-ignoriert, enthält persönliche Parameter)
```

Grundsätze: Raten intern als Dezimalzahlen, Geld als double, Rundung erst bei Anzeige; fehlende Werte sind
`None`, nie stillschweigend 0; Webseiteninhalt ist untrusted data; keine externen Aktionen (kein Versand, keine Angebote).

## Windows-Paket bauen

```bash
pip install -r requirements-build.txt
pyinstaller --noconfirm packaging/immobilien_tool.spec
dist/Immobilien-Tool/Immobilien-Tool.exe --selbsttest
```

Bauplan und Startprogramm (`packaging/`) sind aus QT-Tool übernommen. Neue Laufzeitdateien im Bauplan ergänzen;
`tests/test_pfade.py` prüft die wichtigsten.

## Versionierung & Entwicklung

Regeln in [CLAUDE.md](CLAUDE.md) und [Prompt_Anweisung_Senior_Entwickler.md](Prompt_Anweisung_Senior_Entwickler.md)
(übernommen aus QT-Tool/NIRE_Projekt): Arbeitsbranch → PR nach `main` → Merge-Commit bei grünem Check „Tests“;
deutsche Commit-Nachrichten; `VERSION` ist die einzige Versionsquelle; Changelog nach Keep a Changelog.
Zusätzlich gibt es die **Modell-Version** (`config/defaults.json`) für Rechenregeln und Parameter; sie wird mit
jeder gespeicherten Analyse abgelegt. `tests/test_doku.py` prüft, dass `HILFE.md` zu den Werten im Code passt.

## Datenschutz

- Alle Objekt-, Steuer- und Haushaltsdaten bleiben lokal in `data/local/` (git-ignoriert).
- An Datenquellen gehen nur Ort/Adresse/Koordinaten; an die KI nur Exposé-Unterlagen bzw. Ort – nie das Steuerprofil.
- API-Schlüssel nur über Umgebungsvariablen oder sitzungsweise Eingabe; sie werden nicht gespeichert.
- Sicherungen (`sicherungen/` im Datenordner) enthalten alle persönlichen Daten und bleiben lokal; `tests/test_geheimnisse.py` prüft, dass keine Datenbank, Sicherung oder Schlüssel im Repository landet.

## Bekannte Grenzen

- **Externe Anbindungen:** Kein automatisches Finden neuer Inserate (Portale haben keine freie Schnittstelle), kein
  Kalender- oder E-Mail-Anschluss; Fristen und Kontakte stehen nur lokal in der Objektakte. Übersicht unter
  *Einstellungen → Externe Anbindungen*.
- **Gewichtete Bewertung** im Vergleich ist eine Orientierung; Kriterien ohne Daten zählen nicht mit, deshalb steht
  die Datenvollständigkeit daneben. Die Stabilitätsprüfung verschiebt nur je ein Gewicht um ±10 Pp.
- **Nächster Schritt** misst die Wirkung einer Angabe über feste Bandbreiten (`naechster_schritt`); Wechselwirkungen
  mehrerer offener Angaben werden nicht kombiniert. Der Zähler des Fokus-Modus erfasst nur Seitenwechsel.
- **URL-Extraktion**: große Portale (z. B. ImmoScout24) blockieren automatisierte Abrufe häufig. Es werden
  keine Sperren umgangen – dann Exposé-Text einfügen. Die Extraktion ist regelbasiert; Mietart (kalt/warm) wird
  nie automatisch angenommen, Einzelmieten bei Paketen werden nur aus eindeutig nummerierten Angaben oder einer Mieterliste mit Überschrift übernommen.
- **Gescannte PDFs und Fotos** liest das Tool selbst nicht (keine Texterkennung eingebaut). Es nennt eingescannte
  Seiten einzeln; ausgewertet werden sie über das Unterlagen-Paket auf claude.ai (enthält Scans und Fotos, manuell:
  hochladen, Antwort einfügen). HEIC-Fotos, Word und Excel müssen dort zusätzlich angehängt werden.
- **Regelbasiertes Einlesen**: Suchbegriffe mit Synonymen zentral in `src/realestate/begriffe.py`; Mieterlisten
  werden als Tabelle erkannt (PDF im Layout-Modus von pypdf, Word/Excel/kopierter Text über Tabulatoren). Ungewohnte
  Tabellen ohne erkennbare Überschrift bleiben unerkannt. WEG-Anteile ohne Miteigentumsanteile werden
  grob nach Kopfanteil geschätzt.
- **Rechts- und Steuerparameter** tragen ein Stand-Datum; die App warnt nach 90 Tagen. Eine geplante Claude-Aufgabe
  prüft sie alle drei Monate und schlägt Änderungen als Pull Request vor (Merge nur durch das Team).
- **Zensus 2022**: Bestandsmieten vom 15.05.2022, keine Angebots- oder Neuvertragsmieten; Leerstand als einfacher
  Mittelwert der 1-km-Quadrate. Kaufpreise je m² gibt es nicht als freie amtliche Daten.
- **Karten** laden Kacheln von OpenStreetMap im Browser; **Geocoding** benötigt Internet (Nominatim, 1 Anfrage/s).
- **Preisatlas**: keine Live-Marktpreise – es gibt keine freie, amtliche, laufend aktualisierte Quelle für ganz
  Deutschland, Portale werden nicht ausgelesen. Befüllung über eigene Analysen und eigene Recherche/CSV. immocation-Standortdaten werden nicht übernommen.
- **Steuer**: vereinfachte Modellrechnung; zvE-Schätzung aus Brutto ist eine Näherung. Verlustvortrag nur in der
  Methode „progressiv“. AfA-Varianten (Gutachten, degressiv, Denkmal) und Finanzierungsnebenkosten nur als
  Vergleich im Reiter *Steuern*, nicht in der Prognose. Inventar-AfA, Sonder-AfA § 7b und Verlustrücktrag nicht
  modelliert. Privat vs. GmbH ist eine grobe Orientierung.
- **Marktwert:** vereinfachte Verfahren ohne Gutachterausschuss-Anbindung; Vergleichspreise, Bodenrichtwert und
  Liegenschaftszins trägst du selbst ein oder liest sie aus dem Grundstücksmarktbericht (PDF mit Text, keine Scans;
  welcher Wert passt, wählst du selbst); den Bodenrichtwert holt der Live-Abgleich in 13 Ländern automatisch
  (nicht: Bayern kostenpflichtig, Hamburg mit abweichendem Modell, Bremen ohne freien Dienst, Saarland und
  Schleswig-Holstein nur mit Erlaubnis bzw. Vereinbarung, Baden-Württemberg ohne landesweiten Dienst).
- **Hochwasser:** Die bundesweiten Gefahrenkarten (BfG) nennen keine Lizenz im Dienst; genutzt wird nur die
  Punktabfrage mit Quellenangabe. Rechtliche Festsetzung bisher nur für Sachsen; Starkregen nicht enthalten.
- **Memorandum-PDF** nutzt die PDF-Standardschrift: Sonderzeichen werden ersetzt (z. B. „€“ → „EUR“).
- **Lage-Score** und **Gesamtbewertung** sind qualitativ, keine statistisch validierte Prognose.
- Mietrechtliche Hinweise (§§ 556d, 558, 559 BGB) sind vereinfacht; lokale Verordnungen prüfen.
- **KI-Funktionen** wurden mit nachgestellten Antworten getestet, nicht mit einem echten API-Schlüssel. Kosten
  entstehen über den eigenen Anthropic-Account.
- **Live-Abgleich:** Overpass (Umfeld) war in der Entwicklungsumgebung nicht erreichbar und ist nur mit
  nachgestellten Antworten getestet; Nominatim begrenzt Anfragen (1/s, Fair Use) – die App fragt pro Sitzung
  höchstens alle 10 Minuten je Objekt automatisch an. Wikidata-Einwohnerzahlen sind gemeinschaftlich gepflegt.
- **GENESIS/Zensus:** nur mit eigenem Token; Tabellencodes sind bewusst nicht vorbelegt und müssen im Katalog geprüft
  und in `config/defaults.json → marktdaten.genesis_tabellen` eingetragen werden.
- **Mietportale** werden nicht automatisch ausgelesen (Sperren, Nutzungsbedingungen). Angebotsmieten kommen aus der
  KI-Recherche mit Quellenangabe oder aus eigenen Einträgen.
- **immocation-Standort-Tool** erfordert ein Login und wird nicht verwendet.
- **Bevölkerungsprognose 2045:** Das BBSR stellt die Kreisdaten der Raumordnungsprognose 2045 bisher nicht als
  Tabelle zum Herunterladen bereit; INKAR war aus der Entwicklungsumgebung nicht erreichbar. Das Tool liest die
  Kreistabelle deshalb aus einem vom Nutzer importierten PDF (Sekundärquelle, z. B. immocation-Begleit-PDF) und
  kennzeichnet das überall. Das PDF wird nur lokal gespeichert, nicht im Repository. Eine direkte Anbindung wäre
  besser und ist offen.
