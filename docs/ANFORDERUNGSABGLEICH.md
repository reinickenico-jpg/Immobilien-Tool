# Anforderungsabgleich (Stand 12.12.2026, App 0.21.0)

Abgleich des Tools mit dem Anforderungskatalog „Vollständige Überprüfung und Optimierung“ (Teil 1:
Immobilienanalyse und Funktionen). **Vorhanden** = umgesetzt und getestet · **teilweise** = Kern vorhanden, Lücke
benannt · **fehlt** = noch nicht umgesetzt. Die Spalte „PR“ nennt den geplanten Pull Request (A–E, unten).

Grundsätze, die für alle Ergänzungen gelten: fehlende Werte nie als 0, Annahmen und Belege getrennt, eine
Rechenfunktion für Oberfläche, Bericht und Export, Parameter in `config/defaults.json`.

## 1. Stammdaten

| Anforderung | Status | Wo / Lücke | PR |
|---|---|---|---|
| Adresse, PLZ, Ort, Bundesland, Koordinaten | vorhanden | `Property`, Live-Abgleich ergänzt Bundesland | – |
| Baujahr, Wohnfläche, Zimmer, Wohneinheiten | vorhanden | `Property.baujahr`, `Unit.wohnflaeche/zimmer`, Einheitenliste | – |
| Energieklasse, Energieverbrauch, Heizung | vorhanden | `energieklasse`, `energiekennwert`, `heizung` (Klasse aus Kennwert ableitbar) | – |
| Letzte Modernisierung | vorhanden | Feld `letzte_modernisierung` (Jahr) plus Freitext und Bauteilregister | E ✓ |
| Zustand, Immobilienart | vorhanden | bewusst nur in der Objektakte (`Akte.zustand/objektart`), keine zweite Kopie; Hinweis im Formular | E ✓ |
| Grundstücksfläche | vorhanden | Stammdaten `grundstueck_qm`, Vorgabe für den Bodenwert | E ✓ |
| Etage, Gesamtetagen, Aufzug, Balkon/Terrasse/Garten | vorhanden | `Unit.etage/aussenflaeche`, `Property.gesamtetagen/aufzug`, Punkte in *Stärken & Risiken* | E ✓ |
| Vermietet / leer, Stellplätze | vorhanden | je Einheit `vermietet`, Einheitentyp Stellplatz, `stellplaetze` | – |
| Hausgeld (gesamt, nicht umlagefähig, Zuführung) | vorhanden | je Einheit | – |

## 2. Kaufpreis und Kaufnebenkosten

| Anforderung | Status | Wo / Lücke | PR |
|---|---|---|---|
| Kaufpreis, €/m², Grunderwerbsteuer je Land | vorhanden | `finance.acquisition_costs`, Stand-Datum der Sätze | – |
| Notar- und Grundbuchkosten | vorhanden | getrennt (1,5 % + 0,5 %), einzeln überschreibbar | B ✓ |
| Maklerprovision, sonstige Kosten, Renovierung | vorhanden | Quote/fest/Mindestbetrag; `weitere_erwerbskosten`; `renovierung_sofort` | – |
| Gesamtkapitalbedarf, Überschreibbarkeit | vorhanden | `K` + Renovierung; GrESt- und Notar-Quote überschreibbar | – |

## 3. Finanzierung

| Anforderung | Status | Wo / Lücke | PR |
|---|---|---|---|
| EK, Darlehen (zwei), Sollzins, Tilgung, Zinsbindung, Laufzeit, Sondertilgung | vorhanden | `Financing`, Änderungen je Jahr | – |
| Rate, Kapitaldienst, Zins-/Tilgungsanteil, Restschuld, Tilgungsplan | vorhanden | `finance.amortization_schedule`, Reiter *Finanzierung* | – |
| Anschlussfinanzierung, Zinssimulation | vorhanden | Anschlusszins, max. Anschlusszins, Zinsstress, Bundesbank-Marktvergleich | – |
| Beleihungsauslauf | vorhanden | `bank.py` (Bank-Sicht) | – |
| Eigenkapitalquote | vorhanden | Reiter *Kennzahlen* (PR A) | A |
| Bereitstellungszinsen, Finanzierungsnebenkosten, Zinskosten über die Laufzeit | vorhanden | `finance.bereitstellungszinsen`, `FinanceResult.zinsen_*`, Gesamtkapitalbedarf | B ✓ |

## 4. Mieteinnahmen

| Anforderung | Status | Wo / Lücke | PR |
|---|---|---|---|
| IST-Miete je Einheit, €/m², Stellplätze, Marktmiete getrennt (SOLL) | vorhanden | `ist_miete` vs. `soll_miete`, Mietvergleich | – |
| Mietsteigerung, Leerstand, Mietausfall | vorhanden | Prognose (jährlich/Stufen), `mietausfall_quote`, Leerstandskosten | – |
| Sonstige Mieteinnahmen | vorhanden | als Einheit vom Typ „Sonstiges“ (z. B. Antenne, Werbefläche) – bewusst kein eigenes Feld | E ✓ |

## 5. Laufende Kosten

| Anforderung | Status | Wo / Lücke | PR |
|---|---|---|---|
| Nicht umlagefähiges Hausgeld, WEG-Zuführung, private Rücklage, Verwaltung | vorhanden | `OperatingCosts` H/W/F/M, ohne Doppelzählung (Rücklage nur einmal) | – |
| Mietausfall, Leerstand, Sonderumlagen, Reparaturen | vorhanden | Ausfallquote, Leerstandskosten, WEG & Sonderumlagen, Sanierungsfahrplan | – |
| Versicherung, Grundsteuer, sonstige Eigentümerkosten | teilweise | Sammelposten `sonstige_kosten_monat`; Grundsteuer und Gebäudeversicherung sind nach BetrKV umlagefähig und fallen nur bei Leerstand an (Leerstandskosten) | – |

## 6. Renditeberechnung

Alle 19 geforderten Kennzahlen stehen seit PR A im Reiter *Analyse → Übersicht → Kennzahlen* mit Formel und
Erklärung (`realestate/kennzahlen.py`, Abschnitt 13 im Bericht). Vorher fehlten Cap Rate, Gesamtkapitalrendite,
Eigenkapitalmultiplikator und Amortisationsdauer. IRR und Kapitalwert gab es nur in der Exit-Rechnung.

## 7. Steuern

| Anforderung | Status | Wo / Lücke | PR |
|---|---|---|---|
| AfA nach Fertigstellungsjahr (2 / 2,5 / 3 %), Gebäudeanteil, Überschreiben | vorhanden | `tax.afa_satz`, `afa_satz_override` | – |
| Degressive AfA § 7 Abs. 5a, Denkmal § 7i, Restnutzungsdauer | vorhanden | `steueroptimierung.py` | – |
| Schuldzinsen, laufende Kosten, Erhaltungsaufwand, 15-%-Grenze, Grenzsteuersatz, Tarif progressiv | vorhanden | `tax.py`, `steueroptimierung.py`, Tarif je Jahr mit Fortgeltung | – |
| Kennzeichnung als Schätzung | vorhanden | in Oberfläche, Bericht und Memorandum | – |

## 8. Standort und Lage

| Anforderung | Status | Wo / Lücke | PR |
|---|---|---|---|
| Lage-Score 0–100, Gewichtung konfigurierbar | vorhanden | Makro/Mikro/Zukunft mit Kriterien (`standort.py`), fehlende Werte zählen nie als 0 | – |
| Einwohner, Prognose, Arbeitslosenquote, Neubau, Leerstand, Miete | vorhanden | Wikidata, Regionalstatistik, Zensus 2022, Bevölkerungsprognose, Mietenstufe | – |
| Mikrolage (ÖPNV, Versorgung, Schulen, Ärzte, Grün, Störfaktoren) | vorhanden | OpenStreetMap-Umfeld | – |
| Hochwasser, Bodenrichtwert | vorhanden | Hochwasser bundesweit (BfG-Gefahrenkarten, Sachsen zusätzlich Festsetzung); Bodenrichtwert amtlich in SN, NW, NI, BE, BB, HE, RP, ST, MV, TH, übrige Länder mit Begründung; fließt in Risiken ein | K ✓, L ✓ |
| Kaufkraft, Beschäftigung, Arbeitgeber, Lärm | teilweise | über KI-Recherche mit Quelle oder eigene Angabe; keine freie amtliche Schnittstelle angebunden | – |
| Quelle, Abrufdatum, Unsicherheit je Wert | vorhanden | je Indikator | – |

## 9. Marktpreis

| Anforderung | Status | Wo / Lücke | PR |
|---|---|---|---|
| Vergleichswert, Ertragswert, Marktwertband, Position unter/innerhalb/über | vorhanden | `marktwert.py` | – |
| Angebots- vs. Kaufpreise, kein Scheingenauigkeitswert ohne Daten | vorhanden | Angebotsabschlag; Band „unbekannt“ ohne Vergleichsdaten | – |
| Preisentwicklung der Region | vorhanden | Preisatlas, Preisüberwachung | – |

## 10. Sanierung und Modernisierung

| Anforderung | Status | Wo / Lücke | PR |
|---|---|---|---|
| Bauteil-Fahrplan (Fälligkeit, Kostenband) über 30 Jahre | vorhanden | `sanierung.py` | – |
| Eigene Maßnahmen mit Jahr, Priorität, Mietsteigerung, Energieeinsparung, Kostenpuffer, Wirkung auf Cashflow und Rendite | vorhanden | `massnahmen.py`, Prognose (Cashflow, AfA, Wert, IRR), Bereich *Maßnahmenplan* | C ✓ |

## 11. Szenarien

| Anforderung | Status | Wo / Lücke | PR |
|---|---|---|---|
| Drei Szenarien (optimistisch, Basis, vorsichtig) | vorhanden | Investmentrechner, Konfiguration `cockpit.szenarien` | – |
| Annahmen in der Oberfläche anpassen; Vergleich von Restschuld, Equity und Vermögen über die Jahre | vorhanden | Investmentrechner → Szenarien (Editor, `langfrist.py`) | D ✓ |

## 12. Langfristprognose

| Anforderung | Status | Wo / Lücke | PR |
|---|---|---|---|
| Jahresprognose bis 60 Jahre, Miet-/Kosten-/Wertsteigerung, Anschlusszins, Sondertilgung, Steuer | vorhanden | `projection.py` | – |
| Verkauf je Jahr mit Kosten, Vorfälligkeit, Steuer, IRR, NPV, real (Inflation), ETF-Vergleich | vorhanden | `verkauf.py` | – |
| Meilensteine 5/10/15/20/30 Jahre, realisiert vs. nicht realisiert | vorhanden | Reiter *Kennzahlen* (PR A) | A |

## 13. Investmentbewertung

| Anforderung | Status | Wo / Lücke | PR |
|---|---|---|---|
| Score 0–100 mit konfigurierbarer Gewichtung | vorhanden | `cockpit.bewertung` (Vergleich), Ausschlusskriterien und Kauf-Freigabe (Entscheidung) | – |
| Stärken, Risiken, fehlende Informationen, Prüfpunkte | vorhanden | Stärken & Risiken, Datenqualität, Checklisten | – |
| Schwächen und Chancen ausdrücklich (SWOT) | vorhanden | `swot.py`, Reiter *Stärken & Risiken* und Bericht | E ✓ |

## 14. Vergleich

| Anforderung | Status | Wo / Lücke | PR |
|---|---|---|---|
| Mehrere Objekte, Kennzahlen, Gewichtung, Bestwert je Zeile | vorhanden | Seite *Vergleich* | – |
| Unterschiedliche Finanzierungsannahmen erkennbar | vorhanden | Vergleich zeigt Kapitalbedarf, EK, Darlehen, Zins/Tilgung, Restschuld, Zinsen, IRR je Objekt; Annahmen bewusst gleich (fairer Vergleich) | D ✓ |

## 15. Exposé und Dokumente

Vorhanden: Text, PDF, Link, ZIP/RAR-Ordner, Unterlagenpaket für Claude, Abgleich mit Belegstatus vor der
Übernahme, fehlende Angaben gekennzeichnet.

## 16. Bericht und Export

| Anforderung | Status | Wo / Lücke | PR |
|---|---|---|---|
| Bericht (Markdown), Memorandum als PDF und Excel, JSON/CSV, Sicherung/Wiederherstellung | vorhanden | `report.py`, `entscheidung.py`, `betrieb.py` | – |
| Bericht mit Marktwert, Prognose-Meilensteinen, Szenarien, Kennzahlen-Anhang | vorhanden | Marktwert, Maßnahmenplan, SWOT, Szenarien, Kennzahlen und Meilensteine | E ✓ |

## Reihenfolge der Pull Requests

| PR | Inhalt | Warum in dieser Reihenfolge |
|---|---|---|
| A | Kennzahlen-Übersicht mit Formeln, Meilensteine, dieser Abgleich | Kern der Kaufentscheidung, keine Datenmodelländerung |
| B | Notar und Grundbuch getrennt, Finanzierungsnebenkosten, Bereitstellungszinsen, Zinskosten gesamt | ändert Gesamtkapitalbedarf – vor weiteren Kennzahlen |
| C | Maßnahmenplan Sanierung mit Wirkung auf Miete, Energiekosten, Cashflow | größte fachliche Lücke |
| D | Szenarien in der Oberfläche anpassbar, Langfristvergleich, Finanzierung je Objekt im Vergleich | baut auf A und C auf |
| E | Stammdaten (Objektart, Etage, Ausstattung, Zustand, Grundstücksfläche), SWOT, Bericht vollständig | Datenmodell ergänzend, zuletzt |


# Teil 2 und 3: Design, Bedienung, Qualitätssicherung (Bestandsaufnahme 11.12.2026, App 0.18.0)

Grundlage: Code auf `main` (0.18.0), Sichtprüfung der laufenden App (Desktop 1440 px und Handy 390 px) und eine
Nachrechnung des Investmentrechners von Hand (Kaufpreis 200.000 €, Sachsen, 3,57 % Provision, 2 % Notar,
40.000 € Eigenkapital, 3,5 % Zins, 2 % Tilgung, 800 € Miete, 100 € Hausgeld: Gesamtinvestition 222.140 €,
Rate 834,81 €, Cashflow −134,81 € – stimmt mit dem Tool überein).

## Übersicht

| Funktion | Vorhanden | Vollständig | Verbesserungsbedarf |
|---|---|---|---|
| Immobilien-Stammdaten | Ja | Ja | Formular ist eine lange Seite mit „Übernehmen“-Knopf; keine Schritte, kein Fortschritt |
| Finanzierung | Ja | Ja | Zwei Darlehen, Sondertilgung, Anschluss, Bereitstellungszinsen; Zins-/Tilgungsverlauf als Diagramm vorhanden |
| Renditeberechnung | Ja | Ja | 19 Kennzahlen mit Formel; Erklärungen nur als Tabelle, nicht an jeder Kachel |
| Standortanalyse | Ja | teilweise | Lage-Score, Zensus, OSM, Hochwasser, Bodenrichtwert – amtliche Daten bisher nur Sachsen |
| Marktpreisbewertung | Ja | Ja | Vergleichs-/Ertragswert, Band; braucht eigene Vergleichsdaten |
| Szenarioanalyse | Ja | Ja | „Vorsichtig“: finanzierte Reparatur wird sofort abgesetzt und hebt den Cashflow nach Steuern im Jahr 1 (siehe P1) |
| Langfristige Prognose | Ja | Ja | bis 60 Jahre, Verkauf je Jahr, IRR, ETF-Vergleich |
| Immobilienvergleich | Ja | Ja | Tabelle ohne Erklärungen (ⓘ) und ohne Diagramm |
| PDF-Export | Ja | Ja | Memorandum als PDF und Excel; Bericht als Markdown |
| Modernes Dashboard | teilweise | Nein | Dashboard ist eine Portfolio-Liste; ein Objekt-Dashboard mit den geforderten KPIs oben und Diagrammen darunter fehlt |
| Designrichtung (minimalistisch, FinTech) | teilweise | Nein | ruhig, aber Petrol statt Dunkelblau, weiße Fläche mit grauen Karten (umgekehrt zur Vorgabe) |
| Farbschema zentral, Dark Mode | Ja | teilweise | zentral in `config.toml`/`charts.py`, Dark Mode vorhanden; Farben müssen auf die Vorgabe umgestellt werden |
| Navigation (8 Hauptbereiche) | Ja | Nein | 14 Seiten in 5 Gruppen; Bereiche wie „Standortanalyse“, „Finanzierung“, „Berichte“ liegen als Reiter in *Analyse* |
| Objekt-Dashboard: KPIs oben | teilweise | Nein | *Analyse → Übersicht* zeigt 12 Kacheln; Nettomietrendite und Immobilienart fehlen oben, Fachkürzel („Erwerbskosten K“, „DSCR“) |
| Objekt-Dashboard: Finanzierung, Einnahmen/Ausgaben, Rendite, Lage, Risiko | Ja | Nein | vorhanden, aber auf 9 Bereiche verteilt, nicht als Übersicht |
| Objekt-Dashboard: Verläufe (Cashflow, Restschuld, Vermögen, Szenarien) | Ja | Nein | Diagramme existieren, aber nicht gebündelt auf einer Seite |
| Eingabe in 6 Schritten mit Fortschritt | Nein | Nein | Formular hat Abschnitte 1–n, aber keinen Schrittablauf und keine Fortschrittsanzeige |
| Standardwerte, Plausibilität, Hilfetexte, Zwischenspeichern | Ja | teilweise | Plausibilität und „Noch offen“ vorhanden; Autosave; Hilfetexte nur an wenigen Feldern |
| Einheiten am Feld, Zahlenformat | teilweise | Nein | Einheit steht im Label; Zahlen im englischen Format („150000.00“, „3.57“) |
| Sofortige Neuberechnung | teilweise | Nein | Rechner und Regler in *Analyse* sofort; das Erfassungsformular erst nach „Übernehmen“ |
| Interaktive Diagramme mit Tooltips | Ja | teilweise | Plotly mit Tooltips und deutscher Zahlendarstellung; Zusammensetzung der Kaufnebenkosten und Einnahmen vs. Ausgaben fehlen |
| Kontext-Erklärungen ⓘ (Bedeutung, Formel, Kosten, Interpretation, Grenzen) | teilweise | Nein | Formel + Erklärung zu 19 Kennzahlen in `kennzahlen.py`; an Kacheln nur kurze Tooltips, Vergleichsseite ohne |
| Exposé rein, Analyse raus | Ja | teilweise | Link, PDF, Text, Unterlagenpaket; fehlende Angaben markiert; danach Umweg über das Formular |
| Maximal sinnvoller Kaufpreis | Ja | teilweise | nur Kriterium Cashflow + Eigenkapital; Nettomietrendite und „Kriterien nicht gleichzeitig erreichbar“ fehlen |
| Investment-Simulator mit Reglern | Ja | teilweise | Regler für Kaufpreis, Miete, Zins in *Analyse*; Eigenkapital als Regler fehlt; Rechner nutzt Zahlenfelder |
| Barrierearm | teilweise | teilweise | Kontraste ≥ 4,5:1 geprüft, Status immer mit Text; Tastaturbedienung nicht geprüft |
| Responsive | Ja | teilweise | Handy nutzbar; lange Formulare und breite Tabellen |
| Saubere Architektur, Tests | Ja | Ja | Logik in `src/realestate`, 666 Tests, Abdeckung 90 % |
| Externe Daten transparent | Ja | Ja | Quelle, Abrufdatum, Lizenz je Wert; kostenpflichtige Quellen nicht angebunden (nur eigene Eingabe) |

## Phase 2: Fehler und Lücken

| Prüffrage | Ergebnis |
|---|---|
| Berechnungen mathematisch korrekt? | Stichprobe von Hand stimmt; Kernformeln durch Regressionstests abgesichert |
| Kaufnebenkosten richtig? | ja: GrESt je Land mit Stand-Datum, Notar/Grundbuch getrennt, Provision mit USt |
| Finanzierung und Tilgungsplan konsistent? | ja: Restschuld Zinsbindung und Tilgungsplan aus derselben Funktion |
| Kosten doppelt berücksichtigt? | nein: WEG-Zuführung wird nur einmal abgezogen, private Rücklage ist getrennt |
| Steuer plausibel? | ja, als Schätzung gekennzeichnet; **Auffälligkeit**: im Szenario „vorsichtig“ wird die zusätzliche Reparatur finanziert und sofort abgesetzt – der Cashflow nach Steuern im Jahr 1 wirkt dadurch besser als im Basisfall |
| Spekulationsfrist korrekt? | **Fehler** (bei den QS-Testfällen gefunden): Verkauf am Ende von Jahr 10 galt als steuerfrei, obwohl genau 10 Jahre nach dem Kauf noch steuerpflichtig sind (§ 23 EStG) – behoben in PR F ✓ |
| Fehlende Daten korrekt? | ja: „–“ statt 0, Hinweise je Kennzahl |
| Externe Daten angebunden? | ja: Wikidata, Regionalstatistik, Zensus 2022, OSM, Bundesbank, BORIS/Hochwasser Sachsen; Kaufkraft und Lärm nur per Eingabe |
| Datenquellen transparent? | ja |
| Funktionieren alle Eingabefelder? | ja; **Fehler**: der Link `…/dashboard` (Lesezeichen) führt zu „Page not found“, weil die Startseite keinen eigenen Pfad hat |
| Ergebnisse automatisch aktualisiert? | Rechner und Analyse ja, Erfassungsformular nein |
| Diagramme korrekt? | ja (Achsen, Einheiten, Tooltips) |
| Unübersichtliche Elemente? | 12 KPI-Kacheln oben, 9 Bereiche + Unterreiter, Fachkürzel, Zahlenformat |

## Phase 3: Priorisierte Änderungen

| Prio | Änderung | PR |
|---|---|---|
| 1 | Pfad `/dashboard` reparieren (Regressionstest) | F ✓ |
| 1 | Spekulationsfrist: steuerfrei erst ab Jahr 11 | F ✓ |
| 1 | Szenario „vorsichtig“: Reparatur als Eigenkapital oder über die Laufzeit verteilt rechnen statt finanziert und sofort abgesetzt; Modell-Version erhöhen | F ✓ (einmalige Steuerwirkung getrennt vom Monatswert) |
| 1 | QS-Testfälle aus Teil 3 Phase 5 als automatisierte Tests (positive Rendite, negativer Cashflow, Sanierung, Sondertilgung, höherer Anschlusszins, Leerstand, Vergleich, fehlende Lage, Preisänderung, Verkauf, Grenzfälle) | F ✓ |
| 2 | Maximaler Kaufpreis mit mehreren Kriterien (Cashflow, Nettomietrendite, Eigenkapital) und Anzeige, welches Kriterium bindet bzw. dass sie nicht gleichzeitig erreichbar sind | G ✓ |
| 2 | Kennzahl-Erklärungen zentral (Bedeutung, Formel, berücksichtigte Kosten, Interpretation, Grenzen) und als ⓘ an jeder KPI-Kachel, im Rechner und im Vergleich | G ✓ |
| 3 | Farbschema nach Vorgabe (hellgrauer Hintergrund, weiße Karten, Dunkelblau, Blau-Akzent, Status grün/rot/orange), hell und dunkel, Kontraste geprüft | H ✓ |
| 3 | Navigation auf 8 Bereiche: Dashboard · Meine Immobilien · Neue Analyse · Immobilienvergleich · Standortanalyse · Finanzierung · Berichte · Einstellungen; übrige Seiten als Reiter darin, alte Pfade leiten weiter | H ✓ (Umschalter je Bereich statt Reiter) |
| 3 | Objekt-Dashboard: 6 KPI-Karten oben, darunter Finanzierung, Einnahmen/Ausgaben, Rendite, Lage, Risiko, unten Verläufe und Szenarien; Details aufklappbar | I ✓ |
| 3 | Neue Analyse in 6 Schritten mit Fortschritt, Live-Ergebnis am Rand, Zwischenspeichern je Schritt, Zahlenformat ohne Nachkommastellen bei Euro | J ✓ (Ergebnis rechnet nach jedem gespeicherten Schritt) |
| 3 | Diagramme ergänzen: Zusammensetzung Kaufnebenkosten, Einnahmen vs. Ausgaben je Monat | I ✓ |
| 4 | Simulator: Eigenkapital-Regler, Rechner wahlweise mit Reglern | G ✓ (Eigenkapital-Regler) |
| 4 | Exposé rein, Analyse raus: nach dem Import direkt ins Objekt-Dashboard mit markierten Lücken | J ✓ |

Jeder PR erhält Tests, Live-Prüfung und Doku (HILFE, README, CHANGELOG). Keine neue Bibliothek nötig: Streamlit
und Plotly bleiben, kein Technologiewechsel.
