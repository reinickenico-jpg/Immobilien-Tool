# Anforderungsabgleich (Stand 11.12.2026, App 0.18.0)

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
| Hochwasser, Bodenrichtwert | vorhanden | Hochwasser bundesweit (BfG-Gefahrenkarten, Sachsen zusätzlich Festsetzung); Bodenrichtwert amtlich in SN, NW, NI, BE, BB, übrige Länder mit Begründung; fließt in Risiken ein | K ✓ |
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

Teil 2 des Auftrags (Design, Benutzerfreundlichkeit) lag beim Abgleich nicht vor und ist hier nicht bewertet.
