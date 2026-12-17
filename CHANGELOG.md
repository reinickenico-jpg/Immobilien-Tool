# Changelog

Alle wichtigen Änderungen am Projekt. Format nach [Keep a Changelog](https://keepachangelog.com/de/1.1.0/),
Versionierung nach [Semantic Versioning](https://semver.org/lang/de/) (Regeln für `0.x` siehe `CLAUDE.md`).
Neben der App-Version (`VERSION`) gibt es die Modell-Version der Rechenregeln (`config/defaults.json`).

## [Unveröffentlicht]

## [0.29.0] – 2026-12-17

### Neu
- **Mieterlisten als Tabelle:** Fläche, Zimmer und Kaltmiete je Wohnung werden aus Tabellen gelesen – in PDFs über
  die Spaltenposition (pypdf-Layout-Modus), in Word, Excel und eingefügtem Text über Tabulatoren, Semikolon oder
  Strich. Spalten erkennt das Tool an der Überschrift; „leer“/„Leerstand“ = 0 € Miete, leere Zelle bleibt leer,
  Jahresmiete wird durch 12 geteilt, Nebenkosten und Warmmiete zählen nie als Kaltmiete. Die Zahl der Wohnungen
  ergibt sich aus der Liste, wenn das Exposé sie nicht nennt.
- **Synonyme beim Einlesen:** ein zentrales Begriffsverzeichnis (`begriffe.py`) für Kaufpreis, Kalt- und Jahresmiete,
  Hausgeld, Nebenkosten, Rücklage, Provision, Wohnfläche, Baujahr, Kaution und Sonderumlage – mit Umlaut-,
  Bindestrich- und Leerzeichen-Varianten. Genutzt in Exposé-Import, Mietvertrag, WEG-Unterlagen und Risikosuche.
- **Eingescannte Seiten** werden einzeln erkannt und genannt („Seite 4–9 von 12 ist eingescannt“), auch wenn der Rest
  der PDF Text hat.
- **Fotos im Unterlagen-Paket:** JPG, PNG, WEBP, GIF, BMP und TIFF kommen als eigene Seite (A4, hoch/quer) mit
  Lesezeichen ins Paket für claude.ai und werden dort mit ausgewertet; nur HEIC, Word und Excel sind noch selbst
  anzuhängen.

### Geändert
- PDF-Text wird vor der Auswertung geglättet: getrennte Wörter am Zeilenende, gesperrt gesetzte Wörter, Ligaturen,
  weiche Trennstriche und geschützte Leerzeichen.

### Behoben
- Eine Zahl am Zeilenende vor „WE 2“ in der nächsten Zeile (typisch in Tabellen) wurde als „0 Einheiten“ gelesen –
  das Objekt hatte dann keine Wohnungen. Zahl und „Wohnungen/WE“ müssen jetzt in derselben Zeile stehen.

## [0.28.0] – 2026-12-16

### Neu
- **Wie viel bleibt mir monatlich?** Die Analyse-Übersicht und der Investmentrechner zeigen oben Objekt und Szenario
  und darunter groß „Monatlicher Überschuss vor Steuern“ bzw. „Monatlicher Zuschussbedarf vor Steuern“ mit
  Vorzeichen, Satz in Alltagssprache und Aufschlüsselung Mieteinnahmen − laufende Kosten − Kreditrate. Fehlende
  Angaben stehen als „fehlt“ mit Hinweis da, nie als 0 €. Eigenkapital, Darlehen und Restschuld treten daneben
  zurück.
- **Wie verändert sich das?** Direkt darunter: Miet- und Kostensteigerung (% pro Jahr) und Zeitraum am Diagramm,
  monatlicher Cashflow je Jahr mit Nulllinie, Markierung „ab Jahr N positiv“ und Ausgangsannahme auf derselben Skala;
  Mieteinnahmen, Kosten und Kreditrate je Monat; Jahr wählen (Regler oder Klick auf einen Balken) zeigt die genauen
  Beträge vorher/nachher mit Unterschied. Startjahr in `config/defaults.json → verlauf.detail_jahr` (10).
- Knöpfe **Finanzierung bearbeiten** und **Szenario vergleichen** (öffnet den Investmentrechner mit dem Objekt).

### Geändert
- Mietsteigerung (jährlich) und Kostensteigerung werden in der Analyse am Verlauf geändert; die Seitenleiste zeigt
  sie nur noch an. Die sechs Kennzahl-Karten oben und der Hinweis „Szenario aktiv“ entfallen (Szenario steht im
  Ergebnis-Kopf).
- Investmentrechner: Ergebnis steht über den Eingaben; jedes Eingabefeld nennt seine Einheit (€/Monat, % pro Jahr,
  % vom Kaufpreis); Knopf „Werte übernehmen“; im Reiter *Szenarien* kommt die Entwicklung zuerst; „Szenarien
  anpassen“ heißt jetzt „Szenario-Annahmen bearbeiten“; die Diagramme je Szenario haben dieselbe Skala.
- Tabellen mit Beträgen: Ziffern gleich breit und rechtsbündig, nur feine Trennlinien; Diagramme ohne
  Werkzeugleiste; Cashflow-Diagramme mit Nulllinie. Am Handy: erst Ergebnis, dann Verlauf, dann Details.

## [0.27.0] – 2026-12-16

### Behoben
- **Zweites Darlehen** (z. B. KfW) kam bisher zusätzlich zum vollen Hauptdarlehen hinzu – Schulden und Rate waren zu
  hoch, ohne dass das Geld etwas finanzierte. Jetzt ersetzt es einen Teil des Hauptdarlehens.
- **Sondertilgung:** Übersicht und Prognose zeigten für Jahr 1 unterschiedliche Cashflows. Jetzt sind Kreditrate und
  laufender Cashflow überall ohne Sondertilgung; im kumulierten Cashflow, IRR, Vermögen und ETF-Vergleich zählt sie
  als Auszahlung. Die Eigenkapitalrendite (Jahr 1) zählt nur die planmäßige Tilgung. Sondertilgungen des zweiten
  Darlehens erscheinen jetzt auch in der Tilgung.
- **Steuer beim Verkauf innerhalb von 10 Jahren:** Sofort abgezogene Renovierung zählt nicht mehr zu den
  Anschaffungskosten; Herstellungskosten aus dem Maßnahmenplan zählen dazu.
- **Nettomietrendite:** Hilfe und Übersicht nennen jetzt den richtigen Nenner (Kaufpreis inkl. Nebenkosten); bei
  erfasster Renovierung steht zusätzlich der Wert mit Renovierung im Nenner dabei.

- **Unterlagen lagen vor, wurden aber nicht genutzt:**
  - Jahresabrechnungen (auch Einzel-/Hausgeldabrechnung) wurden oft als Wirtschaftsplan erkannt und standen dann als
    „fehlt“ in den Pflichtunterlagen.
  - Die Zuführung zur Erhaltungsrücklage der eigenen Wohnung aus Einzelwirtschaftsplan/Einzelabrechnung wurde
    verworfen; jetzt wird sie (sonst nach MEA) als WEG-Zuführung der Wohnung eingetragen.
  - Aufzug, Denkmalschutz, Erhaltungssatzung und Sanierungsgebiet aus Protokollen, Abrechnungen und Grundbuch
    (Sanierungsvermerk) blieben „unbekannt“; jetzt mit Beleg übernommen (nur leere Felder, nie geraten).
  - Ein gescannter Mietvertrag wurde stillschweigend übergangen; jetzt kommt ein Hinweis. Nennt das Inserat die
    Warmmiete, erkennt der Mietvertrag das und trägt Mietart und Nebenkosten ein.
- **Bundesland „kritisch“, obwohl richtig:** aus der PLZ abgeleitete Länder gelten als belegt, wenn der Ort laut
  amtlicher Gemeindeliste (WoGV-Anlage) dazu passt; zusätzlich Haken „Bundesland geprüft“ im Formular.
- **Titelbild:** Die Objektkarte zeigte den Grundriss einer anderen Wohnung. Grundrisse werden nur noch automatisch
  genommen, wenn die Wohnungsnummer passt; das Titelbild ist selbst wählbar.
- **Nächste Aktionen:** „Mietverträge anfordern“ erschien, obwohl der Mietvertrag hochgeladen war – jetzt „Mietvertrag
  liegt vor – Kaltmiete und Mietart bestätigen“.

### Neu
- **Diagramme wie in gängigen Kalkulations-Excels:** Gesamtinvestitionskosten und Finanzierungsstruktur als Ring,
  anfänglicher Cashflow nach Steuern (Einnahmen/Ausgaben mit laufender Steuerwirkung und Ergebnis), Restschuld je
  Darlehen und kumulierter Zinsaufwand je Szenario; die Zahlentabelle zeigt Restschuld je Darlehen und Zinsen
  kumuliert.
- **Ampeln für Eigenkapitalrendite (Jahr 1) und operativen Cashflow** (vor Steuern), in den Einstellungen änderbar;
  Ampel-Symbole jetzt auch an den gruppierten Kennzahlen (Cashflow, Brutto-/Nettomietrendite, EK-Rendite).
  Standard: EK-Rendite grün ab 10 %, gelb ab 5 %, orange ab 0 %; Cashflow operativ wie nach Steuern (0/−50/−150 €).
  Modell-Version 1.22.0 (neue Standardparameter, keine Formel geändert).
- **Unterlagen-Typ korrigieren** und **Unterlagen neu auswerten** (Objektakte → Unterlagen): alle gespeicherten
  Dateien mit der aktuellen Erkennung neu lesen, nur Lücken füllen.
- **Plausibilität Wohnfläche und Reparaturpuffer:** Warnung bei Wohnung über 400 m², Kaufpreis unter 150 €/m² oder
  Reparaturpuffer eines Szenarios über 25 % des Kaufpreises; der Puffer steht mit Betrag in den Szenario-Karten.
- Claude-Auswertung von Unterlagen liefert zusätzlich Zuführung der eigenen Einheit, Aufzug, Denkmal,
  Erhaltungssatzung und Sanierungsgebiet.

### Geändert
- **Entwicklung über die Jahre:** Die Karten zeigen den Cashflow im letzten Jahr des gewählten Zeitraums (Jahr 10,
  20 oder 30), Jahr 1 steht darunter zum Vergleich.
- Hilfe erklärt Sortierung, Reihenfolge unter *Nächster Schritt* und warum das Szenario *Konservativ* stark abweichen
  kann.
- **Modell-Version 1.21.0** (Rechenregeln für zweites Darlehen, Sondertilgung und Veräußerungsgewinn). Gespeicherte
  Analysen nennen weiter die Modell-Version, mit der sie gerechnet wurden.
- Hilfe erklärt, warum die Steuer mit der vollen IST-Miete rechnet (pauschale Mietausfallreserve ist kein
  Steuerabzug).

## [0.26.0] – 2026-12-16

### Neu
- **Investoren-Kennzahlen in Analyse → Übersicht:** drei Gruppen – *Investition & Finanzierung* (Investitionskosten,
  Eigenkapital, Kreditrate, Restschuld nach Zinsbindung), *Laufender Cashflow (Jahr 1)* (Mieteinnahmen, laufende
  Kosten, Cashflow vor/nach Steuern je Monat und Jahr) und *Rendite & Vermögensaufbau* (Brutto-/Nettomietrendite,
  IRR, Tilgung, Wertsteigerung). Jeder Wert nennt Zeitraum, Herkunft (IST-Daten/berechnet/Prognose) und Berechnung;
  Kernwerte sind hervorgehoben, Cashflows grün mit Pfeil nach oben bzw. rot mit Pfeil nach unten.
- **Entwicklung über die Jahre** im Investmentrechner → Szenarien: Zeitraum 10, 20 oder 30 Jahre; Szenarien
  Konservativ/Realistisch/Optimistisch mit Karten (Cashflow Jahr 1, Vermögenszuwachs, ab wann der Cashflow vor und
  nach Steuern positiv ist), Vergleichstabelle, Vergleichsdiagrammen und je Szenario sechs Diagrammen (Miete,
  laufende Kosten und Kreditrate; jährlicher und kumulierter Cashflow; Restschuld und Tilgung; Zins-/Tilgungsanteil;
  Wert, Restschuld und aufgebautes Eigenkapital) samt aufklappbarer Zahlentabelle. Jahr 1 = IST, danach als Prognose
  gekennzeichnet; laufender Cashflow und Vermögensaufbau getrennt.
- **Kostensteigerung p. a. je Szenario** einstellbar (leer = deine Annahme, Rechnung unverändert).
- **Hinweis bei Tilgungsstopp:** Deckt die beibehaltene Rate nach der Zinsbindung nur noch die Zinsen, meldet das
  Tool ab welchem Jahr die Restschuld nicht mehr sinkt.

### Geändert
- Szenario-Änderungen unter *Szenarien anpassen* wirken sofort auf alle Szenario-Auswertungen, auch bevor sie mit
  *Szenarien speichern* gesichert werden.
- Einheitliche Überschriftengrößen, Diagramme mit Rahmen, Kennzahlen mit lesbarem Zeitraum-Hinweis.

## [0.25.0] – 2026-12-15

### Neu
- **Finanzierungsmodus (Projektstandard):** Unter *Finanzierung* wählst du, wie viel Eigenkapital in den Kauf geht:
  *Bank finanziert den Kaufpreis – Nebenkosten aus Eigenkapital* (Standard für neue Analysen), *Vollfinanzierung* oder
  *Eigenkapital selbst festlegen*. Das Erwerbseigenkapital wird an einer Stelle berechnet; Kennzahlen, Prognose,
  Exit/IRR, Szenarien, Bericht und Export nutzen denselben Wert. Investmentrechner und Maximalpreis rechnen mit dem
  dort eingegebenen Eigenkapital (vorbelegt aus dem Modus).
- **Szenario-Matrix IST/SOLL × Best/Base/Worst** im Investmentrechner: jedes Szenario mit heutiger und mit
  Zielmiete; fehlende SOLL-Mieten werden gemeldet, nie als 0 gerechnet.
- **Annahmen-Prüfung:** Annahmen außerhalb üblicher Bereiche (`config/defaults.json → annahmen_plausibel`) erscheinen
  unter *Plausibilität*; Quoten über 100 % als Fehler (Prozent statt Dezimal). Gesperrt wird nichts.
- **Eingangswerte je Kennzahl** in der Kennzahlen-Tabelle (aus derselben Erklärung wie das ⓘ).
- **Schnittstelle für andere Programme und KI:** `python -m realestate.api eingabe.json` – JSON rein, komplettes
  Ergebnis mit Versionen, Kennzahlen, Szenarien und Befunden als JSON raus; ungültige Eingaben mit Feld und Grund.
- **Konsistenztests:** Analyse, Kennzahlen, Investmentrechner, Langfristvergleich, Export, Zwischenspeicher und
  Schnittstelle müssen je Finanzierungsmodus dieselben Zahlen liefern.
- **DSCR über die Jahre:** Die Tabelle *Investmentrechner → Szenarien → Langfristig* zeigt je Szenario und
  Meilenstein (5/10/15/20/30 Jahre) den DSCR dieses Jahres – nach der Zinsbindung mit Anschlusszins. Unter dem Ziel
  steht es dabei („0,95 (unter 1,20)“), nach Abzahlung „schuldenfrei“. Ebenso in *Kennzahlen → Meilensteine bei
  Verkauf* und im Bericht. Rechenregeln unverändert.

### Geändert
- **Modell-Version 1.20.0:** Standard-Sollzins 4,5 % (bisher 5,75 %) und Finanzierungsmodus „Kaufpreis“ für neue
  Analysen (bisher Vollfinanzierung mit Eigenkapital 0 €). **Gespeicherte Analysen** behalten ihr festes Eigenkapital
  und damit ihre Zahlen; ihr Sollzins ist mit der Analyse gespeichert. Neue Analysen zeigen bei gleichem Objekt
  dadurch eine niedrigere Rate und einen höheren Eigenkapitalbedarf.
- Analyse-Seitenleiste: nur noch eine Eigenkapital-Eingabe (vorher Regler und Zahlenfeld doppelt).
- Abnahme- und Excel-Abgleichstests rechnen ausdrücklich mit der bisherigen Referenzfinanzierung (5,75 %, EK 0 €),
  damit sie Formeln prüfen und nicht vom Standard abhängen.

### Behoben
- Ersatzwerte im Code, die `config/defaults.json` widersprachen, entfernt (z. B. Parameteralter 180 statt 90 Tage,
  Preisindex-Alter 400 statt 200 Tage, Hochwasser-Wiederholungen, GmbH-Kosten 0 €). Ein Test verhindert neue
  Widersprüche; Modell-Defaults und Konfiguration werden abgeglichen.

## [0.24.0] – 2026-12-13

### Neu
- Optionale Agentenprüfung für größere und kritische Pull Requests: Code-Reviewer, Test-Agent und
  Fachlogik-Prüfer mit versionierten Skills, separaten Testbelegen und gemeinsamem Bericht am PR.
  Manuell per PR-Label oder Workflow startbar. Fehlende Zugangsdaten, Modellfehler und unvollständige
  Ergebnisse bleiben sichtbar; kein automatischer Fix oder Merge. Einrichtung und Übersicht in `docs/AGENTEN.md`.

### Geändert
- **Hilfe:** neue Fragen „Kann das Tool Preise aus Homeday, ImmoScout24 & Co. abrufen?“ (nein – Werte von
  Hand als *Angebot* bzw. Marktmiete eintragen) und „Brauche ich für BORIS eine Anmeldung?“ (nein, außer in
  einzelnen Ländern).

## [0.23.0] – 2026-12-13

### Neu
- **Grundstücksmarktbericht als PDF einlesen:** Unter *Entscheidung → Marktwert* lädst du den Bericht des
  Gutachterausschusses hoch. Das Tool listet Kaufpreise €/m² Wohnfläche, Liegenschaftszins, Sachwertfaktor und
  Mieten mit Seite und Zeile, Seiten mit dem Ort des Objekts zuerst. Übernommen wird nur, was du anhakst: Kaufpreise
  als *Transaktion* mit Quelle und Stand zu den Vergleichspreisen, Liegenschaftszins und Sachwertfaktor mit Quelle
  und Stand des Berichts. Das PDF wird nicht gespeichert; plausible Bereiche in
  `config/defaults.json → marktwert.marktbericht`. Rechenregeln unverändert.

### Behoben
- **Marktwert-Grundlagen nach Objektwechsel:** Quelle und Stand des Grundstücksmarktberichts sowie die
  Mietspiegel-Felder zeigten nach dem Wechsel zu einem anderen Objekt noch die Einträge des vorigen und schrieben sie
  beim Speichern dorthin zurück.

## [0.22.0] – 2026-12-13

### Neu
- **Mieterhöhungen selbst festlegen:** Unter *Annahmen → Prognose* gibt es neben „jährlich“ und „in Stufen“ den
  Modus **selbst festlegen** – eine Tabelle „Ab Jahr / Plus %“, z. B. ab Jahr 4 +5 %, ab Jahr 10 +10 %. Je Szenario
  geht das unter *Investmentrechner → Szenarien anpassen → Mietentwicklung je Szenario*; die Szenario-Tabelle und
  der Bericht zeigen die Mietentwicklung je Szenario. Der Kappungs-Hinweis prüft auch den eigenen Pfad.

### Geändert
- **Zinsen direkt je Szenario:** Im Szenario-Editor stehen Zins und Anschlusszins als tatsächlicher Satz für jedes
  der drei Szenarien und sind dort direkt änderbar (statt „± Prozentpunkte“). Auch der Stresstest-Regler zeigt den
  Anschlusszins selbst (Startwert = Eingabe oben) statt eines Aufschlags. Ältere gespeicherte Szenarien mit
  Änderungen in Prozentpunkten rechnen unverändert weiter.
- **Monte-Carlo mit Stufen bzw. eigenem Pfad:** Die Simulation nimmt als Mittelwert die gleichwertige jährliche
  Steigerung des gewählten Mietpfads statt des Satzes aus dem Modus „jährlich“. Modell-Version 1.19.0.

### Behoben
- **Hochgeladene Unterlagen fehlten in Datenqualität und *Nächster Schritt*:** Rücklagenstand und Grundbuch aus
  WEG-Unterlagen bzw. Grundbuchauszug flossen nur in *Stärken & Risiken*. Jetzt gelten sie dort als belegt; die
  WEG-Zuführung aus dem Wirtschaftsplan wird angezeigt (Anteil je Wohnung weiter unter *Hausgeld*).
- **Grundbuchauszug ohne Erbbaurecht blieb „nicht geprüft“:** Ein Wohnungs- oder Teileigentumsgrundbuch setzt jetzt
  *Erbbaurecht: nein* (Volleigentum), auch beim direkten Hochladen – bisher nur über *KI über claude.ai*.
  Meldet Claude in der Unterlagen-Auswertung ausdrücklich „kein Erbbaurecht“, gilt das ebenso.
- **Exposé: Jahreswerte als Monatswerte gelesen:** „Hausgeld 3.000 € p. a.“ ergab 3.000 € im Monat, „Mieteinnahmen
  (Ist) jährlich 36.480 €“ ebenso. Jetzt wird umgerechnet. Außerdem zählt „Mieteinnahmen (Soll)“ nicht mehr als
  Ist-Miete, „Kaufpreis pro m²“ nicht mehr als Kaufpreis, und „1,2 Mio. €“ bzw. „890 T€“ werden verstanden.
- **claude.ai-Antworten:** Ein als Text geschriebener Wert „89.000“ wurde zu 89 € (jetzt 89.000 €).
- **Mietvertrag:** „Kaution: drei Monatskaltmieten (1.500 €)“ wurde als Kaltmiete gelesen; Mietbeginn mit
  Monatsnamen („1. April 2019“) wird jetzt erkannt.
- **WEG-Unterlagen:** Rücklagenstand „Erhaltungsrücklage per 31.12.2023: …“ und Zuführung „Zuführung
  Instandhaltungsrücklage …“ werden erkannt; eine monatliche Zuführung wird aufs Jahr hochgerechnet.
- **Grundbuch und Energieausweis:** Grundschulden in der Schreibweise „150.000,-- EUR“ und Kennwerte, die zwei Zeilen
  unter der Bezeichnung stehen, werden gelesen.
- **Word und E-Mail:** „&amp;“ und Zeilenumbrüche in .docx werden richtig gelesen; E-Mails mit Text- und
  HTML-Fassung zählen Funde nicht mehr doppelt, reine HTML-Mails erscheinen ohne HTML-Code.
- **Eigene Excel-Kalkulation:** Zins „3,5“ statt „3,5 %“, „Kaltmiete p.a.“ und Zahlen als Text werden richtig
  verglichen statt als große Abweichung gemeldet.
- **Zahlen in Meldungen deutsch:** „DSCR vor Rücklagen 0.50“, „IST-Bruttorendite 3.75%“, „Kaufpreisfaktor 25.3“ und
  weitere Hinweise zeigen jetzt Komma und Leerzeichen vor „%“; die Dashboard-Diagramme zeigen deutsche Zahlen.

## [0.21.0] – 2026-12-12

### Neu
- **Lage-Kachel mit Vergleichswerten:** Miete/m² gegenüber Zensus-2022-Bestandsmiete (Umfeld, Region) und
  Mietspiegel, Preis/m² gegenüber dem Median der erfassten Vergleichspreise, jeweils mit Abweichung in %, dazu das
  Datum des letzten Live-Abgleichs. Fehlt ein Vergleich, steht „keiner erfasst“.
- **Risiko-Kachel listet die Risiken** (erster Satz) statt nur ihrer Anzahl.
- **Hinweis zur Kappungsgrenze:** Übersteigt die angenommene Mietsteigerung (jährlich oder in Stufen) in drei
  Jahren 20 % bzw. 15 %, erscheint unter *Annahmen → Prognose* ein Hinweis (§ 558 Abs. 3 BGB).
- **Wertsteigerung aus amtlichen Preisdaten:** Unter *Lage* zeigt das Tool die Preisentwicklung von
  Eigentumswohnungen im Kreistyp des Objekts (Preisindex des Statistischen Bundesamts, Kreistypen des BBSR) über 5 und
  10 Jahre samt Verlauf und schlägt vorsichtig den niedrigeren Jahreswert als Wertsteigerung vor – Übernahme per
  Knopf. Unter *Annahmen → Prognose* steht der Vergleich direkt unter dem Regler. Die Daten liegen im Tool
  (`data/preisindex_wohnimmobilien.json`, Stand 2. Vierteljahr 2026) und werden mit `scripts/build_preisindex.py`
  aus den beiden Excel-Dateien erzeugt. Die Standard-Wertsteigerung (1 %) bleibt unverändert.

### Geändert
- **Hilfe:** neue Frage „Kann ich das Tool am Handy im Browser öffnen?“ (nein – nur auf dem eigenen PC erreichbar,
  weil das Tool kein Passwort hat).

## [0.20.1] – 2026-12-11

### Behoben
- **Windows-Programm: Absturz bei der Wohngeld-Mietenstufe** („FileNotFoundError … mietenstufen_wogv.json“). Die
  Tabelle wurde neben der exe statt im Programmordner (`_internal`) gesucht. Fehlt sie trotzdem, erscheint ein Hinweis
  statt eines Absturzes. Ein Test prüft, dass jede Datendatei ins Windows-Programm gepackt wird.
- **Regionalstatistik:** Antworten mit ungewohnten Zeilenenden führten zu „Abruf fehlgeschlagen (Error)“; sie werden
  jetzt gelesen. Fehlermeldungen nennen statt „HTTPError“ den HTTP-Status, seine Bedeutung (z. B. 401 = Zugangsdaten
  nicht erkannt) und den Text des Anbieters.
- **Doppelte Objekte:** Ein erneuter Import desselben Objekts über Text, KI oder ohne Inserats-ID legte ein zweites
  Objekt an; mehrere Links auf einmal überschrieben ein gespeichertes Objekt samt eigener Korrekturen. Jetzt gilt bei
  allen Importwegen: gleiche Inserats-ID, gleicher Link oder gleiche Adresse mit gleicher Wohnfläche → Abgleich bzw.
  nur Lücken ergänzen, kein zweites Objekt. Andere Wohnung im selben Haus bleibt ein eigenes Objekt (nur Hinweis).
- **Löschen schwer zu finden:** Der Knopf „Löschen“ steht jetzt auf jeder Objektkarte im Dashboard, oben in der
  Objektakte und oben unter „Objekt erfassen“. Das Sammel-Löschen im Dashboard erscheint auch ohne gespeicherte
  Analyse (vorher nur, wenn eine Analyse gespeichert war).

## [0.20.0] – 2026-12-11

### Neu
- **Bodenrichtwerte in 13 von 16 Ländern:** neu angebunden Hessen, Rheinland-Pfalz (freier Basisdienst),
  Sachsen-Anhalt, Mecklenburg-Vorpommern und Thüringen, jeweils mit Stichtag, Quelle und Lizenz aus der
  Dienstbeschreibung. Acker- und Waldzonen werden ausgeblendet (Hessen, Thüringen); Werte mit Einheit („6800 EUR/m²“)
  werden gelesen, mehrere Werte in einem Text nicht geraten. Neues Antwortformat HTML-Tabelle für Rheinland-Pfalz.
- Begründung für die übrigen Länder geprüft: Bremen (kein frei abfragbarer Dienst mehr), Saarland (Nutzung nur im
  Geoportal erlaubt), Schleswig-Holstein (nur mit Vereinbarung); dazu wie bisher Hamburg, Bayern, Baden-Württemberg.

### Geändert
- **Bodenrichtwert Thüringen:** Der Hinweis „Punktabfragen gesperrt“ aus dem letzten Stand war falsch – gesperrt ist
  nur der allgemeine Geoproxy-Dienst, der eigene BORIS-Dienst des Landes erlaubt die Abfrage. Thüringen ist jetzt
  angebunden.

### Behoben
- **Einwohner-Diagramm in *Lage*** reichte bei alten Städten vom Jahr 0 bis heute (z. B. Köln), weil Wikidata auch
  historische Schätzwerte enthält; die letzten Jahrzehnte waren nur noch eine flache Linie. Es zeigt jetzt die letzten
  30 Jahre bis zum jüngsten Wert (`marktdaten.bevoelkerung_diagramm_jahre`). Trends und Lage-Score unverändert.

## [0.19.0] – 2026-12-11

### Behoben
- **Hinweis „Bundesland … aus PLZ abgeleitet“** nannte ein falsches Land (z. B. „Hessen“ für 08324 Bockau), weil die
  Meldung eine Hilfsvariable der Textsuche las. Der gespeicherte Wert war richtig; jetzt stimmt auch die Meldung.
- **Spekulationsfrist** (Modell-Version 1.18.0): Ein Verkauf am Ende von Jahr 10 liegt genau 10 Jahre nach dem Kauf und
  ist nach § 23 EStG („nicht mehr als zehn Jahre“) noch steuerpflichtig. Bisher galt er als steuerfrei; steuerfrei ist
  jetzt ein Verkauf ab Jahr 11. Betrifft Exit-Rechnung, IRR und Kapitalwert nach 10 Jahren.
- **Cashflow nach Steuern je Monat** ohne einmalige Steuerwirkung: Eine sofort abziehbare Renovierung wurde durch 12
  geteilt in den Monatswert eingerechnet. Dadurch sah das Szenario „vorsichtig“ (mit Reparaturpuffer) nach Steuern
  besser aus als der Basisfall. Die einmalige Entlastung im Jahr 1 steht jetzt getrennt daneben.
- **Lesezeichen `/dashboard`** führte zu „Page not found“; es leitet jetzt zur Startseite.
- Bei Adressen in **Berlin, Hamburg und Bremen** blieb das Bundesland im Live-Abgleich leer (OpenStreetMap liefert
  bei Stadtstaaten nur den ISO-Code). Dadurch fehlten dort Bodenrichtwert und landesbezogene Hinweise.

### Neu
- **Maximaler Kaufpreis aus mehreren Kriterien** (Investmentrechner): Mindest-Cashflow, Mindest-Nettomietrendite und
  „Eigenkapital deckt die Nebenkosten“ gleichzeitig, mit eigenem Sollzins. Die Tabelle zeigt je Kriterium den höchsten
  Preis und welches den Preis begrenzt; sind die Kriterien nicht gleichzeitig erreichbar, sagt das Tool das.
- **Info-Symbol ⓘ an Kennzahlen** mit Bedeutung, Formel, berücksichtigten Kosten, Einordnung (deine Zielwerte) und
  Grenzen – im Rechner, in der Analyse und als Erklärung unter dem Vergleich. Alle Texte stehen in `glossar.py`; die
  Kennzahlen-Tabelle nutzt dieselben Formeln.
- **Eigenkapital-Regler** im Simulator der Analyse (Seitenleiste) neben Kaufpreis, Miete und Zins.
- **Prüffälle der Qualitätssicherung** als automatisierte Tests: Wohnung mit positiver Rendite, negativer Cashflow,
  hoher Sanierungsbedarf, Sondertilgung, höherer Anschlusszins, Leerstand, Vergleich, fehlende Standortdaten,
  Kaufpreisänderung, Prognose mit Verkauf sowie Grenzfälle (Nullwerte, fehlende Angaben, ungültiger Zins).
- **Bestandsaufnahme Design und Bedienung** in `docs/ANFORDERUNGSABGLEICH.md` mit priorisiertem Umsetzungsplan.
- **Seiten „Lage“ und „Finanzierungsplan“** direkt in der Navigation (Standortanalyse bzw. Finanzierung), mit
  derselben Rechnung wie die gleichnamigen Bereiche der Analyse.
- **Objekt-Dashboard** in *Analyse → Übersicht*: sechs Kennzahlen oben (Objekt, Kaufpreis, Gesamtinvestition,
  Cashflow, Nettomietrendite, Eigenkapitalbedarf), fünf Zusammenfassungen und neue Diagramme *Einnahmen und Ausgaben je
  Monat* und *Zusammensetzung der Kaufnebenkosten*, dazu Cashflow-Verlauf, Vermögen, Szenarien und Zins/Tilgung.
  Unbekannte Teile (z. B. Provision) werden genannt statt als 0 gezeigt.
- **Hochwasser bundesweit** (Modell-Version 1.18.0): Der Live-Abgleich fragt für jeden Ort in Deutschland die
  Hochwassergefahrenkarten der BfG ab (Fluss und Küste; häufig, HQ100, extrem). HQhäufig/HQ100 gelten als Stufe
  „hoch“, Extremhochwasser als „mittel“. In Sachsen kommen weiterhin festgesetzte und gefährdete Gebiete dazu.
  Gespeicherte Abgleiche ohne die neuen Ebenen werden automatisch ergänzt.
- **Bodenrichtwerte für NRW, Niedersachsen, Berlin und Brandenburg** (zusätzlich zu Sachsen). Für die übrigen
  Länder steht in der App, warum sie fehlen (z. B. Bayern kostenpflichtig).

- **Neue Analyse in sechs Schritten** (*Objekt erfassen*): Objekt, Kaufpreis & Nebenkosten, Einheiten & Mieten,
  Gebäude & Zustand, Finanzierung, Prüfen & Ergebnis – mit Fortschrittsbalken, Zwischenspeichern je Schritt und
  Ergebnis am Rand (Cashflow, Nettomietrendite, Gesamtinvestition, Eigenkapitalbedarf).
- **Exposé rein, Analyse raus:** Nach jedem Import öffnet sich die Analyse; oben stehen, was eingelesen wurde, und die
  Lücken mit einem Knopf in den passenden Erfassungsschritt.

### Geändert
- **Erfassungsmaske** in Schritte statt eines langen Formulars; der Knopf heißt **Schritt speichern** (vorher
  „Übernehmen“, das es im KI-Reiter ein zweites Mal gab). Euro-Beträge ohne Nachkommastellen.
- **Unbekannte Provision** steht jetzt als wichtige Lücke in den offenen Angaben (ohne sie gibt es keine
  Gesamtinvestition).
- **Kopf der Analyse:** sechs Kennzahlen statt zwölf; die übrigen (DSCR, Rate, Darlehen, Break-even-Preis …) stehen
  in den Zusammenfassungen der Übersicht. Die Datenqualität steht unter den Diagrammen (der Kopf zeigt die Lücken).
- **Navigation in acht Bereichen** statt fünf: Dashboard, Meine Immobilien, Neue Analyse, Immobilienvergleich,
  Standortanalyse, Finanzierung, Berichte, Einstellungen. Seiten eines Bereichs wechselst du oben über einen
  Umschalter. Alte Adressen und Lesezeichen (z. B. `/hilfe`, `/akte`) öffnen den passenden Bereich mit der Seite;
  der Fokus-Modus blendet Seiten im Umschalter aus.
- **Farbschema** in Dunkelblau (hell und dunkel, Kontrast ≥ 4,5:1 geprüft); Kennzahlen, aufklappbare Abschnitte und
  Formulare als Karten mit leichtem Schatten.
- Ausschlusskriterium heißt jetzt „Überschwemmungsgebiet (festgesetzt oder HQ100)“; Einstufungstexte
  entsprechend allgemeiner.

## [0.18.0] – 2026-12-11

### Neu
- **Stammdaten ergänzt** (Modell-Version 1.17.0): letzte Modernisierung, Geschosse, Aufzug, Grundstücksfläche (Vorgabe
  für den Bodenwert im Marktwert), je Wohnung Etage und Balkon/Terrasse/Garten. Ohne Aufzug gilt eine Wohnung ab dem
  3. OG als Schwäche (`risiko.etage_ohne_aufzug_ab`); unbekannte Angaben werden nicht bewertet.
- **SWOT-Übersicht** unter *Stärken & Risiken* und im Bericht: Stärken, Schwächen, Chancen (Lage, SOLL-Miete,
  Marktwertband, Maßnahmenplan) und Risiken (Lage, Zinsänderung) ohne Gewichtung.
- **Bericht vollständiger:** Stammdaten, SWOT (mit denselben Punkten wie in der App) und Szenarien mit Equity und IRR
  nach 10 Jahren.
- **Szenarien anpassbar und langfristig** (*Investmentrechner → Szenarien*, Modell-Version 1.16.0): Du änderst jede
  Stellschraube je Szenario selbst (lokal gespeichert, zurücksetzbar). Neu sind Miet- und Wertsteigerung je Szenario.
  Der Langfristvergleich zeigt nach 5–30 Jahren kumulierten Cashflow, Restschuld, Wert, Equity, Vermögen bei Verkauf
  und IRR, dazu eine Kurve des Vermögens je Verkaufsjahr.
- **Vergleich:** Finanzierungszeilen je Objekt (Gesamtkapitalbedarf, Eigenkapital, Darlehen, Zins/Tilgung,
  Restschuld und Zinsen bis Ende der Zinsbindung, IRR, bester IRR hervorgehoben).
- **Maßnahmenplan** unter *Analyse → Technik & WEG* (Modell-Version 1.15.0): je Maßnahme Kosten, Jahr, Priorität,
  Mehrmiete, Einsparung, Energie (kWh) und steuerliche Einordnung, mit Kostenpuffer (Standard 15 %). Wirkt auf
  Cashflow, Steuer, Objektwert und IRR der Prognose, mit Spalte *Maßnahmen* in *Entwicklung über Jahre* und eigenem
  Abschnitt im Bericht. Warnungen bei der 15-%-Grenze (§ 6 Abs. 1 Nr. 1a EStG) und bei einer Mietsteigerung über
  der Modernisierungsumlage (§ 559 BGB).
- **Finanzierungskosten** (Modell-Version 1.14.0): Bankgebühren (Schätzgebühr, Wertgutachten) und
  Bereitstellungszinsen bei späterer Auszahlung (Satz je Monat, bereitstellungsfreie Monate). Beides zahlst du
  aus Eigenmitteln, es zählt zum **Gesamtkapitalbedarf** und mindert im ersten Jahr das Steuerergebnis. Dazu
  **Zinsen bis Ende der Zinsbindung** und **bis zur Volltilgung** unter *Analyse → Finanzierung* und im Bericht.
- **Notar und Grundbuch getrennt** (1,5 % + 0,5 % statt 2 % zusammen, Summe unverändert), beide Sätze einzeln
  einstellbar (`config/defaults.json → erwerb.notar_anteil`, `finanzierung.bereitstellungs…`).

### Geändert
- Gesamtinvestition, Eigenkapitalquote und Gesamtkapitalrendite rechnen mit dem Gesamtkapitalbedarf inklusive
  einmaliger Finanzierungskosten (Standard 0 €, bisherige Ergebnisse bleiben gleich).
- *Steuern*: Das Feld „Finanzierungsnebenkosten“ heißt jetzt „Grundschuldkosten“ – es bucht Kosten um, die schon
  in Notar/Grundbuch stecken; Bankgebühren gehören in *Finanzierung*.

### Neu
- **Reiter *Kennzahlen*** unter *Analyse → Übersicht*: alle Rendite- und Wirtschaftlichkeitskennzahlen in einer
  Tabelle mit Formel und Bedeutung, neu dabei Cap Rate, Gesamtkapitalrendite, Eigenkapitalrendite (Jahr 1),
  Eigenkapitalquote, Eigenkapitalmultiplikator und Amortisationsdauer (Modell-Version 1.13.0). Dazu
  **Meilensteine** nach 5/10/15/20/30 Jahren, getrennt nach realisierten Zahlungen und nicht realisierter
  Wertsteigerung. Der Bericht hat dafür Abschnitt 13 (`config/defaults.json → kennzahlen`).
- `docs/ANFORDERUNGSABGLEICH.md`: Abgleich des Tools mit dem Anforderungskatalog (vorhanden, teilweise, fehlt) und
  Reihenfolge der nächsten Pull Requests.

## [0.17.0] – 2026-12-11

### Neu
- **Hochwasser** im Bereich *Lage* (Live-Abgleich): Liegt der Objektpunkt in einem festgesetzten oder
  überschwemmungsgefährdeten Gebiet? Amtliche Punktabfrage beim Kartendienst des Landes (bisher Sachsen, LfULG,
  dl-de/by-2-0) mit Gewässer, Gebietsnummer und Einstufung; ein nicht erreichbarer Dienst gilt nie als „kein Risiko“.
  Gespeicherte Abgleiche holen den Wert beim nächsten Öffnen nach (`config/defaults.json → hochwasser`).
- **Marktvergleich Bauzinsen** in *Analyse → Finanzierung*: Effektivzinsen der Banken für neue
  Wohnungsbaukredite an private Haushalte (Bundesbank, MFI-Zinsstatistik) je Zinsbindung neben dem eigenen
  Sollzins, mit Vorjahresvergleich und Hinweis ab 0,5 Prozentpunkten Abstand. Abruf über die öffentliche
  Bundesbank-Schnittstelle, 7 Tage zwischengespeichert; ohne Abruf kein Ersatzwert
  (`config/defaults.json → bauzinsen`).
- **Bodenrichtwert** im Bereich *Lage* (Live-Abgleich): amtlicher Wert der Richtwertzone am Objektpunkt aus BORIS
  Sachsen mit Stichtag, Nutzung, Beitragszustand und zuständigem Gutachterausschuss. Weitere Länder lassen sich in
  `config/defaults.json → bodenrichtwerte` ergänzen. Gespeicherte Abgleiche holen den Wert beim nächsten Öffnen nach.
- **Wohngeld-Mietenstufe** in *Analyse → Lage*: Stufe I–VII der Gemeinde (ab 10.000 Einwohnern) bzw. des
  Kreises aus der Anlage zur Wohngeldverordnung (gültig ab 1.1.2023) als Anhaltspunkt für das Mietniveau. Die
  Tabelle liegt als `data/mietenstufen_wogv.json` im Tool (auch in der exe); ohne eindeutigen Treffer rät das
  Tool nicht. Der Live-Abgleich merkt sich dafür zusätzlich den Kreis.
- **Belege im Reiter *Marktwert***: Liegenschaftszins und Sachwertfaktor bekommen Quelle und Stand des
  Grundstücksmarktberichts, dazu ein Block **Mietspiegel** (ortsübliche Vergleichsmiete mit Quelle, Stand und
  Kappungsgrenze). Hinweise, wenn Quelle/Stand fehlen oder der Stand älter als 3 Jahre (Bericht) bzw. 2 Jahre
  (Mietspiegel) ist (`config/defaults.json → marktwert.belege`).
- **Grundstücksfläche gesamt**: Der Grundstücksanteil für den Bodenwert ergibt sich auch aus Fläche × MEA aus den
  WEG-Angaben – in Marktwert, Kaufpreisaufteilung und Entscheidung gleich gerechnet. Modell-Version 1.11.0.
- Knopf **„In Marktwert übernehmen“** beim Bodenrichtwert in der Lage: speichert Wert, Stichtag und Quelle
  (mit Zone) direkt in die Marktwert-Grundlagen.

### Behoben
- Adresssuche: Weicht die gefundene PLZ von der eingegebenen ab, erscheint die Warnung wieder (sie wurde bisher
  sofort überschrieben), und „Adresse auflösen“ übernimmt die Koordinaten nicht mehr still. Vorher landete z. B.
  „Markt 1, 04109 Leipzig“ bei einem Geschäft namens „Markt 1“ in Paunsdorf – mit falschen Lage-, Zensus- und
  Umfelddaten.
- *Mietsteigerungspotenzial (§ 558 BGB)*: Ohne Mietspiegel, Recherche und Vergleichsmieten stand die
  Vergleichsmiete still auf 0,0. Jetzt bleibt das Feld leer; ein gespeicherter Mietspiegelwert wird mit Quelle
  vorbelegt, und die Kappungsgrenze kommt aus den gespeicherten Grundlagen.

## [0.16.0] – 2026-12-10

### Neu
- **Sensitivität** in *Analyse → Stresstests*: „Was bewegt den Cashflow am stärksten?“ verschiebt Sollzins, Miete,
  Mietausfall, Hausgeld und Kaufpreis je ungünstig und günstig und zeigt die Wirkung auf den Cashflow nach Steuern
  als Tornado-Diagramm mit Tabelle. Modell-Version 1.10.0 (neuer Abschnitt `sensitivitaet` in
  `config/defaults.json`).

### Geändert
- **Hochwasser fließt in die Bewertung ein** (Modell-Version 1.12.0): Ein festgesetztes oder
  überschwemmungsgefährdetes Gebiet aus dem Live-Abgleich erscheint als Risiko in *Stärken & Risiken*, in der
  Entscheidung und im Memorandum und zählt bei „Investitionssicherheit“ mit. Optional als hartes
  Ausschlusskriterium (`entscheidung.ueberschwemmungsgebiet_festgesetzt_ausschliessen`, Standard aus).
- Der Check „Tests“ läuft zusätzlich jeden Montag mit den neuesten Bibliotheksversionen, Dependabot schlägt Updates
  von PyInstaller und GitHub-Actions als eigene Pull Requests vor. So fällt ein Bruch durch ein Update (wie bei
  pypdf 7) früher und getrennt von anderen Änderungen auf.
- Tests schließen alle Datenbankverbindungen; offene Verbindungen gelten in den Tests jetzt als Fehler (vorher
  44 Warnungen).
- Mindestversionen angehoben (erste Dependabot-Vorschläge): fpdf2 ≥ 2.9.0, openpyxl ≥ 3.1.5; für die Entwicklung
  pytest ≥ 9.2.0 und mypy ≥ 2.4.1. GitHub-Actions `checkout`, `setup-python` und `upload-artifact` auf v7.

## [0.15.0] – 2026-12-09

### Neu
- **Tarifjahr 2027** im Steuerprofil wählbar. Weil die Einkommensteuerreform 2027 noch nicht verkündet ist
  (Regierungsentwurf), rechnet das Tool nach geltendem Recht mit dem Tarif 2026 und zeigt das als Hinweis beim
  Tarifjahr und im Bereich *Steuern*. Jahre ohne hinterlegten Tarif werden nie mehr still mit einem anderen Tarif
  gerechnet, ohne dass ein Hinweis erscheint.

### Geändert
- **Modell-Version 1.9.1:** neuer Abschnitt `steuer.tarif_fortgeltung` in `config/defaults.json`, Stand-Datum
  Einkommensteuertarif 08.12.2026. Die Rechenergebnisse ändern sich nicht.
- Interner Umbau der Seite *Analyse*: jeder Bereich (Übersicht, Cashflow, Steuern …) steht in einer eigenen
  Funktion. Bedienung und Ergebnisse bleiben gleich.
- Der GitHub-Check „Tests“ misst jetzt die Testabdeckung (`python -m pytest --cov`, neu: `pytest-cov`) und schlägt
  unter 88 % fehl (aktuell 89,6 %). Neue Oberflächentests für Portfolio mit Bestand, Preisüberwachung,
  Aufgaben, Suchprofil, Besichtigungsprotokoll und KI-Komitee.
- Der GitHub-Check „Tests“ prüft jetzt auch die Typangaben im Rechenkern (`mypy`, neu in `requirements-dev.txt`).
  Dafür sind 85 Stellen in `src/realestate` klarer geschrieben worden, vor allem Rechnungen mit Werten, die fehlen
  können. Die Rechenergebnisse ändern sich nicht.

### Behoben
- Unterlagen-Paket für claude.ai: Lesezeichen werden so gesetzt, dass es auch mit pypdf 8 funktioniert (bisher
  veralteter Aufruf, ab pypdf 7 mit Warnung).

### Entfernt
- Ungenutztes Modul `geocode.py`; die Adresssuche läuft seit Langem über `marktdaten.py`.

## [0.14.0] – 2026-12-07

### Neu
- **Bevölkerungsprognose 2045 je Kreis** unter *Analyse → Lage*: Kreistabelle aus einem selbst hochgeladenen PDF
  (z. B. immocation „Wo 2045 noch jemand wohnt“, Anhang „Alle 400 Kreise“) lokal einlesen, Kreis wählen und
  bestätigen. Die BBSR-Prognose fließt in *Zukunft → Bevölkerungsprognose* ein, solange keine eigene Einschätzung
  vorliegt. Jahresmieten, Bruttorendite und Preis-Note des Kreises werden nur angezeigt (kommerzielle
  Angebotsdaten). Überall mit Hinweis, dass es eine Sekundärquelle ist und die direkte Quelle besser wäre – das BBSR
  bietet die Kreisdaten bisher nicht als Tabelle zum Herunterladen.
- **Ampel-Grenzwerte in den Einstellungen änderbar** (wie die Ampel-Tabelle der immocation-Excel): je Kennzahl
  grün/gelb/orange ab, Prüfung der Reihenfolge, Zurücksetzen auf Standard. Bruttorendite und DSCR legen zugleich die
  Zielkriterien fest. Berichte, Memorandum und Entscheidungsseite vermerken eigene Grenzwerte.
- **Haushalt & Vermögen** auf der Seite *Bankgespräch* als Tabellen mit **Stichtag** (Hinweis ab 90 Tagen),
  **Kommentar** je Position und **verpfändet** bei Vermögen; neu „davon frei (nicht verpfändet)“, auch in der
  Investitionsübersicht für die Bank.
- **Lücken zur immocation-Excel geschlossen** (nur, wo das Tool es nicht schon besser löst):
  - Zins, Tilgung und einmalige Sondertilgung **je Jahr und Darlehen** ändern (Seitenleiste → *Änderungen je
    Jahr*), wirkt auf Prognose, Tilgungsplan und Risikosimulation.
  - Eigene Instandhaltungsrücklage wahlweise in **€ je m² Wohnfläche** mit Empfehlung nach der Peters'schen
    Formel (abzüglich WEG-Zuführung).
  - **Vermögenszuwachs** pro Jahr mit und ohne Wertsteigerung (Jahr 1 und Durchschnitt).
  - **Hochrechnung für ein gewähltes Jahr:** Miete, Wert, Cashflow, Restschuld, Nettovermögen.
  - Zinsrisiko: **gleiche Rate bis Anschlusszins X** und **Mehrkosten je Prozentpunkt** Zins pro Monat.

### Geändert
- **Modell-Version 1.9.0:** neue Darlehensänderungen je Jahr, Rücklage je m², Abschnitt `ruecklage`
  (Peters-Faktor 1,5, 80 Jahre) in `config/defaults.json`.
- **Modell-Version 1.8.0:** neue Schwellen `standort.schwellen.bevoelkerungsprognose_2045` (über +5 % voll,
  0 bis +5 % 80 %, 0 bis −5 % 50 %, darunter 20 %) und neuer Abschnitt `kreisraster` in `config/defaults.json`.

## [0.13.0] – 2026-12-07

### Neu
- **Nächster Schritt je Objekt** (Objektakte und Objektkarte im Dashboard): offene Angaben nach ihrer Wirkung auf
  den Cashflow sortiert („Hausgeld: … um bis zu 220 € im Monat“), blockierende Angaben zuerst, reine Steuerwirkung
  und Risiko-Angaben getrennt. Nutzt nur den bestehenden Rechenkern mit Bandbreiten aus
  `config/defaults.json → naechster_schritt`.
- **Fokus-Modus** unter *Einstellungen*: Seiten aus der Navigation ausblenden (bleiben per Link erreichbar) und
  lokaler Zähler der Seitenaufrufe als Grundlage, später Seiten zusammenzulegen.
- **Vergleich – Stabilität:** Warnung, wenn ±10 Prozentpunkte bei einem Gewicht ändern, wer vorn liegt oder wie die
  Reihenfolge dahinter aussieht; „praktisch gleichauf“ bei weniger als 5 Punkten Abstand.
- **Anlage-Cockpit im Dashboard:** Kennzahlen (gespeichert, Favoriten, laufende Prüfungen, geplante Käufe), heute
  fällige Aufgaben nach Dringlichkeit, Termine & Fristen der nächsten 30 Tage, fehlende Pflichtunterlagen und
  Objektkarten mit Titelbild, Gesamtinvestition, Eigenkapitalbedarf, Rendite, Cashflow, Favorit und Statuswechsel.
  Filter nach Ort, Budget, Eigenkapital, Rendite, Cashflow, Zustand, Status und Favoriten; Objekte mit fehlendem
  Filterwert werden gezählt statt als 0 behandelt.
- **Investmentrechner (neue Seite):** Schnellrechnung mit offengelegten Formeln, Cashflow-Treppe mit Ist- und
  Zielmiete (Annahme) getrennt, Steuerwirkung separat, Szenarien optimistisch/Basis/vorsichtig inkl. Anschluss-
  finanzierung, eigener Stresstest und maximaler Kaufpreis aus Ziel-Cashflow und Eigenkapital.
- **Objektakte (neue Seite):** Kaufprozess mit Statusleiste, Verantwortlichen, Fristen und offenen Punkten je
  Schritt; Aufgaben, Kontakte (nur lokal), Notizen, Unterlagen mit Pflichtliste (bei Eigentumswohnungen inkl.
  WEG-Unterlagen), Preisverlauf (Preisänderungen werden automatisch protokolliert), Favorit, Zustand, Objektart.
- **Vergleich mit Gewichtung:** bis zu 4 Objekte, frei gewichtbare Kriterien Wirtschaftlichkeit, Lage, Zustand und
  Risiken mit Erklärung, Datenvollständigkeit getrennt; Datenlage je Feld (belegt/geschätzt/fehlt).
- **Duplikat-Hinweis beim Erfassen:** gleiche Inserats-ID, gleicher Link, gleiche Adresse oder gleicher Ort mit
  ähnlicher Fläche und ähnlichem Preis. Favorit direkt beim Erfassen setzbar.
- **Beispieldaten:** fünf fiktive, als „BEISPIEL –“ gekennzeichnete Objekte zum Ausprobieren; unter
  *Einstellungen → Beispieldaten* laden und wieder entfernen.
- **Einstellungen → Externe Anbindungen:** welche Funktionen eine externe Anbindung brauchen und was ohne sie geht.
- Neue Einstellungen unter `config/defaults.json → cockpit` (Phasengruppen, Verantwortliche, Pflichtunterlagen,
  Szenarien, Bewertungsstufen und -gewichte).
- **Regionalstatistik angebunden:** Mit eigenem kostenlosem Konto bei regionalstatistik.de holt der Live-Abgleich
  Arbeitslosenquote, Wohnungsbestand und fertiggestellte Wohnungen des Kreises (Tabellen 13211-02-05-4,
  31231-02-01-4, 31121-01-02-4). Die Arbeitslosenquote fließt in die Makrolage und in *Stärken & Risiken*, die neue
  **Neubauquote** in *Zukunft → Neubau-Konkurrenz*. Neue Anzeige unter *Analyse → Lage*, Knopf „Zugang testen“ in
  den Einstellungen. Wird der Zugang später eingetragen, holt das Tool nur die Regionalstatistik nach.
- **Zensus 2022 – Miete und Leerstand rund um das Objekt:** Amtliche Rasterdaten des Statistischen Bundesamts
  (dl-de/by-2-0, Stichtag 15.05.2022) einmal laden (ca. 26 MB), danach offline. *Analyse → Lage* zeigt Miete je m²
  im Umfeld (100-m-Quadrate, 500 m) und in der Region (1-km-Quadrate, 10 km) sowie den Leerstand; die
  Standortbewertung nutzt sie (Leerstandsquote Makro, neu: Mietniveau und Leerstand im Umfeld in der Mikrolage).
  Der Mieten-Reiter stellt die Zensus-Miete neben die eigene Ist-Miete. Einstellungen unter `zensus`.
- **Preisatlas-Flächenkarte:** Zensus-Miete je m² als farbige Quadrate (1 km im Umkreis von 15 km oder 100 m im
  Umkreis von 2 km) um ein Objekt, einen Atlas-Ort oder das aktuelle Objekt.
- **Umfelddaten mit Ersatzservern:** Antwortet OpenStreetMap Overpass nicht (z. B. HTTP 502), fragt das Tool die
  Server aus `marktdaten.overpass_server` der Reihe nach.
- **Energieklasse aus dem Kennwert:** Fehlt die Klasse, leitet das Tool sie aus dem Endenergie-Kennwert ab (GEG
  Anlage 10) und kennzeichnet sie als abgeleitet; eine im Energieausweis genannte Klasse wird übernommen, wenn das
  Feld leer ist. Neuer Kasten *Objekt* in der Analyse-Übersicht.
- **Mikrolage mit mehr Umfeld:** OpenStreetMap-Abfrage zusätzlich mit Krankenhaus (5 km), Park/Spielplatz (500 m)
  und Störfaktoren im Umkreis von 300 m (Spielhalle, Casino, Wettbüro, Bordell, Striplokal). Neue Mikro-Indikatoren
  *Grün und Spielplatz* (10) und *Störfaktoren* (15, negativ); Störfaktoren erscheinen auch als Risiko unter
  *Stärken & Risiken*. Ältere Abgleiche zeigen „unbekannt“ bis zur nächsten Aktualisierung.
- **Grundbuchauszug lesen:** Erbbaurecht, Lasten in Abteilung II, Vermerke (z. B. Zwangsversteigerung) und
  Grundschulden in Abteilung III erscheinen in *Stärken & Risiken*; ein belegtes Erbbaurecht füllt das leere Feld.
  Auch über die claude.ai-Auswertung (neue optionale Felder, ebenso Energieklasse und Kennwert).

### Geändert
- **Ruhigeres Layout:** einheitliche Statuszeichen statt Emojis (farbige Linien-Icons im Text, ✓ ~ ! ✗ ? in Tabellen
  und Exporten, zentral in `design.STATUS`); Dashboard heißt „Übersicht“, Logo und Browser-Tab „Immobilien-Tool“;
  Kennzahlen mit klarer Gewichtung (große Zahl, gedämpfte Beschriftung) und am Handy zwei nebeneinander; Aufgaben je
  eine Zeile mit Haken; fehlende Unterlagen als aufklappbare Matrix Objekt × Unterlage; Beispieldaten einmal oben
  gekennzeichnet, sonst kurze Namen ohne „BEISPIEL –“; Seitenleiste ohne doppelte Links, fällige Aufgaben dort nur
  außerhalb des Dashboards; Hinweis „keine Beratung“ einmal in der Seitenleiste statt unter jeder Seite.
- **Vergleich:** bester Wert je Zeile hervorgehoben statt Ampel in jeder Zelle; Auswahl-Etiketten dezent grau.
- **Analyse und Entscheidung ohne geladenes Objekt:** Titel und Auswahl der gespeicherten Objekte mit „Öffnen“
  statt eines leeren Hinweisstreifens.
- **Vergleich:** Bewertung in Stufen gut/mittel/schwach statt Punktzahlen; Punkte nur noch aufgeklappt.
- **Schneller:** Dashboard, Vergleich und Schnellcheck rechnen ein Objekt nur neu, wenn sich Daten, Annahmen,
  Steuerprofil oder Rechenregeln ändern (Zwischenspeicher im Arbeitsspeicher; im Dashboard ca. 0,7 s → 0,2 s je
  Klick mit den Beispieldaten). Ergebnisse unverändert.
- **Kaufprozess-Phasen:** Neu → Vorauswahl → Besichtigung → Prüfung → Angebot → Finanzierung → Notartermin →
  Gekauft (plus Bestand, Abgelehnt). Ältere Phasen werden beim Lesen übersetzt (Suche/Eingang → Neu, Vorprüfung →
  Vorauswahl, Unterlagen angefragt → Prüfung, Angebot abgegeben/Verhandlung → Angebot, Übergabe → Gekauft); die
  Datenbank wird nicht umgeschrieben.
- Versorgung zählt ein Krankenhaus im Umkreis von 5 km mit (15 % Anteil). Modell-Version 1.6.0.
- Warnung zu veralteten Rechts- und Steuerparametern schon nach 90 statt 180 Tagen; die Parameter werden alle drei
  Monate per geplanter Aufgabe geprüft.
- Standortbewertung: Reihenfolge der Quellen eigene Angaben > Regionalstatistik > Zensus > KI-Recherche;
  Schwellen der Neubauquote unter `standort.schwellen.neubauquote`. Modell-Version 1.7.0.
- Standortbewertung: neue Mikro-Indikatoren *Mietniveau Umfeld vs. Region (Zensus)* (20) und *Leerstand im Umfeld
  (Zensus)* (15); eigene Angaben haben Vorrang vor dem Zensus, der Zensus vor der KI-Recherche. Modell-Version 1.5.0.

### Behoben
- Objektakte: leere Fristen und Kontaktfelder erscheinen als „–“ statt „None“ (die Korrektur aus dem Anlage-Cockpit
  hatte nicht gewirkt).

## [0.12.0] – 2026-12-06

### Neu
- **Unterlagen von Claude auswerten lassen – kostenlos über das eigene Abo:** Unter *KI über claude.ai* erstellt das
  Tool ein Unterlagen-Paket (alle PDFs des Objekts, auch Scans, in einer Datei mit Lesezeichen; Teile ab 100 Seiten
  oder 30 MB, einstellbar unter `ki_paket`). Der Auftrag fragt gezielt nach Rücklage, Sonderumlagen, Kosten,
  Sanierungen und Positivem; Funde und Kennzahlen der Antwort fließen in *Stärken & Risiken*. Ältere Antworten ohne
  die neuen Felder bleiben gültig.
- **WEG-Unterlagen in Stärken & Risiken:** Rücklagenstand (jüngster), Zuführung laut Wirtschaftsplan, Volumen geplanter
  Maßnahmen und beschlossene Erhöhungen werden gelesen und anteilig bewertet; eine Lücke zwischen Maßnahmen und
  Rücklage erscheint als Risiko (Sonderumlage/höheres Hausgeld wahrscheinlich), eine ausreichende Rücklage als Stärke.
- Wirtschaftspläne mit gesperrt gesetzten Ziffern („1  8  0 . 0 0 0“) werden lesbar.
- **Preisatlas-Karte:** Auswahl „Farbe nach“ (Bruttorendite, Kaufpreis €/m², Miete €/m²). Die Rendite erscheint in
  Ampelstufen nach den Grenzen aus den Einstellungen, mit Stufe und Anzahl in der Legende. Einträge ohne Koordinaten
  werden genannt; ihre Ortsmittelpunkte lassen sich auf Knopfdruck über OpenStreetMap nachschlagen (nur PLZ und Ort,
  lokal gespeichert). Ein Hinweis erklärt, dass der Atlas keine Live-Marktpreise abruft und warum.
- **Mietvertrag auswerten:** Nettokaltmiete, Mietbeginn, Vertragsart und Wohnfläche füllen Lücken der passenden
  Wohnung (bei Paketen nur bei eindeutiger Wohnungsnummer); Abweichungen zur eingetragenen Miete werden gemeldet, nie
  überschrieben. Betriebs-, Heizkosten und Kaution erscheinen als Info.
- **Energieausweis:** Der Endenergie-Kennwert wird übernommen, wenn er im Objekt noch fehlt.
- **Kürzel im Dateinamen** (`MV`, `EV`/`ETV`/`aoETV`, `WP`, `HGA`, `TE`, `EA`) bestimmen den Dokumenttyp mit – wichtig
  für gescannte PDFs ohne Text.

### Geändert
- Der Reiter *KI über claude.ai* startet mit „Unterlagen → Stärken & Risiken“; der Auftrag zur Dokumentprüfung
  fragt ausführlicher nach Kosten, Rücklage und Positivem. Modell-Version unverändert (1.4.0).

### Behoben
- Einzeln hochgeladene Dateien (ohne Archiv) ergaben ein Objekt mit dem Namen der Datenblatt-Datei, z. B.
  „Datenblatt WE 122 S 1 - 9 !!“ in allen Auswahllisten. Jetzt heißt es nach Ort, Straße und Zimmern.
- Gescannte Protokolle („Protokoll EV 2024.pdf“) landeten als „Sonstiges“ und zeigten „0 Funde“, als wären sie
  geprüft. Jetzt: WEG-Protokoll, „nicht ausgewertet (kein Text)“.
- „Leerstandszuschlag“ im Energieausweis wurde als Leerstand-Risiko gemeldet.
- Karten färbten eine fehlende Rendite wie 0 % ein, statt sie als unbekannt zu zeigen. Jetzt grau und als
  „unbekannt“ beschriftet.

## [0.11.0] – 2026-12-06

### Neu
- **Bildvorschau:** Grundrisse und Fotos eines Objekts erscheinen unter *Analyse → Dokumente* (bis 12 Bilder;
  HEIC/TIFF nur mit Namen, weil der Browser sie nicht anzeigt).
- **Vergleich mit der eigenen Excel-Kalkulation:** Eine beim Objekt abgelegte `.xlsx` wird gelesen (Kaufpreis, Kaltmiete,
  Stellplatzmiete, Hausgeld, Grunderwerbsteuer, Provision, Zins, Tilgung, Darlehen, Eigenkapital, Cashflow) und neben
  die Rechnung des Tools gestellt – mit Zelle als Beleg und Markierung ab 1 % bzw. 0,1 Prozentpunkten Abweichung.
  Werte werden nie übernommen.
- **Erhaltungssatzung und Sanierungsgebiet:** neue Angaben je Objekt (ja/nein/unbekannt), aus dem Exposé erkannt
  (auch Verneinungen wie „kein Sanierungsgebiet“), im KI-Schema, im Import-Abgleich und im Report. Unter *Stärken &
  Risiken* erscheinen Prüfhinweise (Genehmigungspflichten, Ausgleichsbetrag § 154 BauGB) bzw. ein offener Punkt,
  solange es ungeklärt ist; neuer Checklistenpunkt „Auskunft der Gemeinde“. Kein Einfluss auf Rendite und Kauf-Ampel.
- **Objektordner als ZIP oder RAR einlesen:** Archive werden entpackt (ZIP immer; RAR/7z mit 7-Zip oder dem in
  Windows 10/11 eingebauten `tar`, sonst verständliche Meldung). Das Exposé/Datenblatt wird zuerst gelesen und
  ergibt ein gespeichertes Objekt mit dem Namen des Archivs; alle übrigen Unterlagen hängen daran. Schutz vor
  Zip-Bomben (`archiv_max_dateien`, `archiv_max_entpackt_mb` in `config/defaults.json`).
- Bilder (Grundriss, Fotos) und Excel-Dateien (`.xlsx`, z. B. eigene Kalkulation) werden angenommen und abgelegt.
- **Nächste Schritte** nach dem Einlesen: gespeichertes Objekt, gescannte PDFs für claude.ai, Link zur Analyse.
- **Objekte löschen** im Dashboard und unter *Laden & Neu* – mehrere auf einmal, nur mit Bestätigungshäkchen.
- **Datenblatt-Erkennung erweitert:** Bundesland aus der Postleitzahl (als Annahme, Grenz-PLZ bleiben offen),
  Wohnfläche ohne Bezeichnung („ca. 88,5 m²“, als Annahme), Stellplatz als eigene Einheit mit Miete und
  Kaufpreisanteil, nicht umlagefähiges Hausgeld auch in der Form „davon ca. 171,00 € nicht umlagefähig“.

### Geändert
- Bedienung durchgehend deutsch: Auswahlfelder zeigen „Bitte auswählen“ statt „Choose options“; der
  Entwickler-Knopf „Deploy“ oben rechts ist ausgeblendet (das Menü ⋮ mit Hell/Dunkel bleibt).
- *Objekt erfassen*: nach dem Einlesen oben das aktuelle Objekt mit Knopf **Analyse öffnen**.
- Technik: `app.py` (über 5.000 Zeilen) ist in einzelne Seiten-Dateien unter `seiten/` aufgeteilt, gemeinsame
  Bausteine in `seiten/basis.py`. Die Bedienung bleibt gleich; Änderungen lassen sich so leichter prüfen. Das
  Windows-Paket nimmt die Seiten ausdrücklich mit auf.
- **Keine doppelten Bereiche mehr:** *Prozess & Aufgaben* hat nur noch fünf Reiter (Pipeline, Aufgaben, Suchprofil
  & Schnellcheck, Preisüberwachung, Besichtigung). WEG & Sonderumlagen und Dokumente stehen nur noch in der Analyse,
  das schriftliche Kaufpreisangebot unter *Entscheidung → Zielpreise & Verhandlung*, Bankangebote auf der Seite
  *Bankgespräch*, Fristen nach dem Kauf unter *Portfolio & Bestand*. Der Direktvergleich im Dashboard verweist auf die
  Seite *Vergleich* (rechnet alle Objekte mit denselben aktuellen Annahmen). Checklisten und Besichtigungsprotokoll
  sowie Entscheidung und Analyse sind gegenseitig verlinkt.
- **Objekt erfassen übersichtlicher:** vier Reiter statt sieben. *Link & Dateien* fasst „URL“ und „Dateien & Links“
  zusammen: Links und Dateien lassen sich einzeln oder gemischt mit einem Klick auf **Einlesen** laden. Bei Link
  plus Dateien landen die Unterlagen beim Objekt aus dem Link, ein Exposé-PDF ergänzt dort nur Lücken. *Text
  einfügen* ist nur noch für kopierten Text (PDFs unter *Link & Dateien*). Gespeicherte Objekte, leeres Objekt und
  Beispiele stehen gesammelt unter *Laden & Neu*.
- Hilfe: neue Tabelle „Welcher Weg beim Erfassen?“.

### Behoben
- Die Seitenleiste zeigte direkt nach dem Laden oder Einlesen eines Objekts noch „Noch kein Objekt geladen“ (erst
  nach dem nächsten Klick stimmte sie). Sie wird jetzt nach der Seite gefüllt.
- Ein Makler-Datenblatt mit Energiekennwert wurde als „Energieausweis“ eingeordnet und der „Verkaufspreis“ nicht
  erkannt – das Objekt blieb ohne Kaufpreis. Erkannt werden jetzt auch „Wohngeld“ (= Hausgeld), „Miete monatlich“
  und Provision „zzgl. 19 % MwSt.“ (brutto übernommen).
- Mehrere Dateien auf einmal: Kam eine Unterlage vor dem Exposé, landete sie beim vorherigen Objekt.
- Löschen entfernte nur das Objekt; Analysen, Aufgaben, Dokument-Einträge und Notizen blieben verwaist zurück.
- Dieselbe Datei erneut hochgeladen erzeugte doppelte Dokument-Einträge; derselbe Ordner erneut eingelesen ein
  zweites Objekt.
- Datenblatt: Die Adresse kam aus dem Briefkopf des Maklers statt aus der Zeile „Objekt …“.
- „Sachsen-Anhalt“ im Text wurde als Bundesland „Sachsen“ erkannt (falscher Grunderwerbsteuersatz).
- Datenblatt mit Stellplatz: Die Jahresmiete inkl. Stellplatz passte nicht zur Monatsmiete der Wohnung; die Wohnung
  bekommt jetzt die Monatsmiete, der Stellplatz seine eigene.
- Windows-Version: Das Dashboard brach mit „ModuleNotFoundError: No module named 'altair'“ ab, sobald ein Objekt
  gespeichert war. Das Diagramm „Diagramm-Kennzahl“ nutzt jetzt Plotly wie alle anderen Diagramme. Die Tests
  laufen die Seiten nun ohne die Pakete durch, die das Windows-Paket nicht enthält.

## [0.10.0] – 2026-12-06

### Neu
- **Import per Link mit Fortschritt** (Roadmap #23): Statusfeld mit den Schritten Adresse prüfen, Seite abrufen,
  Abgleich; Quellenbelege je Feld (Wert, Auszug, Quelle, Abrufdatum) und Liste der unbekannt gebliebenen Kernwerte.
- **Abgleich bei erneutem Import:** Ist das Inserat schon gespeichert, werden nur Lücken ergänzt; Widersprüche
  entscheidet man je Feld (Standard: gespeicherter Wert), Einheiten und Mieten als Block.
- **Dashboard: nächste Aktionen** (Roadmap #23): überfällige und heute fällige Aufgaben, neue Preis-Meldungen und
  Objekte mit unbelegten IST-Mieten, dringendste zuerst, mit Link zur passenden Seite.
- **Dashboard: Trends** – Kaufpreis und Cashflow je gespeicherter Analyse eines Objekts sowie erster/letzter Preis
  je Inserat aus der Preisüberwachung.

### Geändert
- **Objekt-Arbeitsbereich** auf der Seite *Analyse* (Roadmap #23): die 14 Reiter sind in neun Bereiche gegliedert
  (Übersicht, Mieten, Finanzierung, Steuern, Lage, Technik & WEG, Dokumente, Risiken, Entscheidung). Neu im
  Arbeitsbereich: WEG & Sonderumlagen und Dokumente. Nur der gewählte Bereich wird gerechnet (schneller).
- Direktvergleich im Dashboard in deutschen Zahlenformaten; fehlende Werte als „unbekannt“ statt „None“.
- „Ausgewähltes Objekt öffnen“ wechselt direkt zur Analyse.

### Behoben
- Ein erneuter Import (Link oder Text mit Inserats-URL) eines gespeicherten Inserats überschrieb eigene
  Korrekturen, z. B. belegte Mieten, still mit den Inseratswerten.
- Auf dem Handy verdeckte die ausgeklappte Seitenleiste beim Start den Inhalt; sie startet dort jetzt eingeklappt.

## [0.9.0] – 2026-12-04

### Neu
- **Daten sichern und wiederherstellen** (Roadmap #22) unter *Einstellungen*: Sicherung als ZIP (Datenbank,
  Dokumente, Manifest mit Prüfsummen), automatisch alle 7 Tage, Restore-Test ohne Eingriff in die echten Daten,
  Wiederherstellung mit vorheriger Sicherung des aktuellen Stands, Import von einem anderen Rechner.
- Gespeicherte Analysen mit den aktuellen Regeln neu rechnen und vergleichen (ohne sie zu überschreiben).
- Schema-Stand der Datenbank (`PRAGMA user_version`); Migrationen nur ergänzend, vorher automatische Sicherung.
- **Preisüberwachung** (Roadmap #15) unter *Prozess & Aufgaben*: Suchauftrags-Mails (.eml oder Text, auch mit
  Klick-Weiterleitungslinks) und CSV-Listen einlesen, Preisverlauf je Inserat, Meldungen bei Preissenkung,
  -erhöhung und Wiederveröffentlichung unter neuer ID, Dubletten über Portale, Filter nach Suchprofil, Hinweis in
  der Seitenleiste. Kein automatischer Portalabruf, kein Versand. Neue Tabellen über Schema-Stand 2.
- **KI-Investment-Komitee** (Roadmap #20) auf der Seite *Entscheidung*: acht Rollen mit Votum, Belegen,
  Gegenargument und offenen Fragen; Belege werden gegen den Rechenkern geprüft, Widersprüche sichtbar gemacht, die
  regelbasierte Entscheidung hat Vorrang. Kostenlos über claude.ai, optional eine API-Anfrage mit eigenem Schlüssel.

### Geändert
- **Neues Oberflächen-Design** (Roadmap #23): Navigation in fünf Bereichen (Übersicht, Akquisition, Analyse,
  Portfolio, Verwaltung) mit eigener Adresse je Seite (Lesezeichen möglich). Seitenleiste zeigt das aktuelle Objekt
  mit Preis und Ort, fällige Aufgaben und Preis-Meldungen mit direktem Link. Analyse und Entscheidung haben einen
  Objekt-Kopf mit Adresse, Kaufpreis, Einheiten, Wohnfläche und Datenqualität.
- Navy/Teal-Theme in hell und dunkel (folgt der Systemeinstellung), Kontrast ≥ 4,5:1 automatisch geprüft;
  sichtbarer Tastaturfokus; Designsystem zentral in `src/realestate/design.py`.
- Mindestversion Streamlit 1.50 (hell/dunkel-Theme, gruppierte Navigation).

### Behoben
- Risikopunkte aus Dokumenten wurden als HTML ausgegeben; jetzt reiner Text (keine HTML-Interpolation von
  Inseratsdaten).
- Webseiten-Abruf: nur http(s), keine Adressen im lokalen Netz (auch nicht nach Weiterleitung), Größengrenze.
- Dokumente: Dateinamen wie „..“ oder Windows-Gerätenamen werden bereinigt; zu große Dateien abgelehnt.

## [0.8.0] – 2026-12-04

### Neu
- **Verkauf und ETF-Vergleich** (Roadmap #19) unter *Entwicklung über Jahre*: Verkauf in jedem Jahr mit
  Verkaufskosten, vereinfachter Vorfälligkeitsentschädigung, Steuer auf den Veräußerungsgewinn innerhalb der
  Spekulationsfrist (Buchwert nach AfA), Nettoerlös (auch negativ), IRR, Kapitalwert, Vermögen in heutiger
  Kaufkraft und Vergleich mit einem ETF bei identischen Ein- und Auszahlungen nach Abgeltungsteuer.
- **Steuerliche Spielräume** (Roadmap #18) im Reiter *Steuern*: Gebäudeanteil aus dem Bodenwert (übernehmbar),
  AfA-Varianten mit Prüfung der Voraussetzungen (regulär, Restnutzungsdauer-Gutachten, degressiv nach
  § 7 Abs. 5a, Denkmal nach § 7i), Restspielraum der 15-%-Grenze, Verlustvortrag nach § 10d mit
  Mindestbesteuerung, sofort abziehbare Finanzierungsnebenkosten und grober Vergleich privat vs. GmbH. Angaben je
  Objekt gespeichert; Parameter in `config/defaults.json → steueroptimierung`.
- **Portfolio & Bestand** (Roadmap #17) als neue Seite: alle Objekte in der Phase „Bestand“ mit erfassten
  Darlehen (ein Darlehen für mehrere Objekte wird einmal gezählt, Zinsen nach Kaufpreis verteilt), Cashflow vor
  und nach gemeinsamer Steuer, Reichweite der Reserve, Klumpenrisiken nach Bank, Zinsbindung, Ort und WEG,
  Fristen der nächsten Monate und Kaufwirkung des geladenen Kandidaten. Doppelt gespeicherte Objekte und
  Darlehen werden erkannt und nur einmal gezählt.

### Geändert
- Die Eigenkapitalrendite (IRR) ist jetzt auch bei Vollfinanzierung definiert, wenn zwischendurch Geld
  zugeschossen wird. Sie beginnt mit der ersten echten Einzahlung.
- Methode „progressiv“: Ein Verlust über dem übrigen Einkommen wird jetzt vorgetragen und mindert spätere Jahre,
  statt zu verfallen (§ 10d EStG).
- Modell-Version 1.4.0 (IRR-Definition, Verlustvortrag, neue Parameter `exit`, `steueroptimierung`, `portfolio`).

## [0.7.0] – 2026-12-04

### Neu
- **Sanierungsfahrplan** (Roadmap #10): Bauteilregister mit Gemeinschafts-/Sondereigentum, letzter Erneuerung,
  Zustand, Lebensdauer und Kostenband mit Quelle; Zeitplan über 30 Jahre mit Kostensteigerung; Finanzierung aus
  anteiliger WEG-Rücklage bzw. privater Rücklage, Fehlbeträge als Sonderumlage bzw. Eigenmittel – ohne doppelte
  Rücklagenbelastung. Neues Bauteil „Innenausbau (Böden, Türen)“ in der Lebensdauer-Tabelle.
- **Risikosimulation (Monte Carlo)** (Roadmap #14) im Reiter *Stresstests*: Mietausfall, Miet- und
  Kostensteigerung, Wertentwicklung, Anschlusszins und Sonderumlagen gleichzeitig, korreliert über einen
  Marktfaktor; Quantile (5/50/95 %) für kumulierten Cashflow und Vermögen, Liquiditätsreserve, Verlustquote und
  Fächerdiagramm. Reproduzierbar per Seed; ohne Streuung identisch mit der deterministischen Rechnung.
- **Standortbewertung** (Roadmap #13) im Reiter *Lage*: Makro-, Mikro- und Zukunftsscore aus Live-Abgleich,
  KI-Recherche und eigenen Angaben (Lärm, Hochwasser, Marktliquidität, Bevölkerungsprognose, Neubau-Konkurrenz,
  Quoten), je Indikator mit Quelle und Stand; Datenabdeckung mit Mindestschwelle; Zielgruppen aus den
  Wohnungsgrößen. Ohne hausnummerngenaue Adresse oder Koordinaten gibt es keinen Mikroscore.

### Geändert
- Der Live-Abgleich speichert jetzt die Genauigkeit des gefundenen Punkts (Hausnummer, Straße, Ort,
  Koordinaten). Ältere Abgleiche gelten bis zur Aktualisierung als ungenau.
- Modell-Version 1.3.0 (neue Rechenregeln: Sanierungsfahrplan, Monte Carlo, Standortbewertung).
- **Erfassungsmaske übersichtlicher:** Liste „Noch offen“ mit fehlenden und auffälligen Angaben, Gliederung in
  Grunddaten, Einheiten und aufklappbare weitere Angaben, kompakte Einheitentabelle mit Schalter für alle Spalten.
- Fällige Aufgaben werden gelb statt rot angezeigt (Erinnerung, kein Fehler). Fehlende Werte erscheinen in der
  Datenqualität nicht mehr als „Konflikt“. Netzwerkfehler beim Live-Abgleich sind verständlich formuliert.

### Behoben
- Exposé-Texte mit dem Wert in der Zeile unter der Bezeichnung werden vollständig eingelesen; der Ort schluckt
  nicht mehr die Folgezeile; Zimmer, nicht umlagefähiges Hausgeld, Straße mit Hausnummer sowie Fläche und Zimmer
  je Wohnung in Paketen werden übernommen; ein „Kaufpreisfaktor“ gilt nicht mehr als Preis.
- KI-Antworten von claude.ai mit fehlenden Feldern, deutschen Zahlen, „ja/nein“ oder überzähligen Kommas führen
  nicht mehr zu einer roten Fehlermeldung.
- Importierte Werte außerhalb der Feldgrenzen (Baujahr, Provision, Koordinaten) lassen die Erfassung nicht mehr
  abstürzen; Eingabefehler werden je Feld verständlich gemeldet.
- Nach dem Einfügen von Text verschluckten gesperrte Knöpfe den ersten Klick; nach einem Import zeigte die
  Seitenleiste noch „kein Objekt geladen“.

## [0.6.0] – 2026-12-03

### Neu
- **Marktwert** (Roadmap #9): Vergleichs-, Ertrags-, Sachwert und DCF als getrennte Verfahren; Transaktionen vor
  Angeboten (Angebotsabschlag 10 %), Bodenrichtwert mit Stichtag und Quelle, Marktwertband mit Position des
  Kaufpreises, getrennt von den strategischen Zielpreisen. Fehlende Daten ergeben „unbekannt“; Ertragswert und
  DCF zählen nur mit eingetragenem Liegenschaftszins zum Band (sonst nur Faustwerte). Reiter
  *Analyse → Marktwert*; Grundlagen je Objekt gespeichert. Modell-Version 1.2.0.
- **Verhandlungsassistent** (Roadmap #16): Preise bei 9/10 % Rendite, CF-neutral vor und nach Steuern,
  optionaler maximaler Eigenzuschuss, Erstangebot, Zielpreis und Abbruchgrenze; belegte Argumente mit Quelle und
  kopierfertiger Angebotsentwurf (kein Versand). Reiter *Analyse → Zielpreise & Verhandlung*.
- **Entscheidungsdashboard** (Roadmap #21): neue Seite *Entscheidung* mit Schnellcheck und Expertenmodus,
  Kauf-Freigabe (Nein / Gesperrt / Nur mit Preisnachlass / Freigabe unter Vorbehalt), harten
  Ausschlusskriterien, Risiken und nächsten Schritten. Fehlende kritische Daten sperren die Freigabe.
  Investmentmemorandum als PDF und Excel aus denselben Zahlen wie die Oberfläche.
- Neue Abhängigkeiten `fpdf2` (PDF) und `openpyxl` (Excel), beide kostenlos und reines Python.

### Geändert
- **Strategische Preise** (Erstangebot, Ziel, Abbruchgrenze – bisher „Obergrenze“) berücksichtigen jetzt den
  Cashflow **nach** Steuern und den oberen Marktwert statt nur den Cashflow vor Steuern. Sie kommen überall
  (Analyse, Report, Angebot, Makleranfrage) aus derselben Berechnung.

### Behoben
- **Abgeschnittene Kennzahlen** (Roadmap #23): Werte und Bezeichnungen der Kennzahlkarten auf Dashboard und Analyse
  wurden bei 1024–1440 px mit „…“ abgekürzt. Karten jetzt in 2 × 3 bzw. 3 × 4, Schriftgröße passt sich an, Text
  bricht um statt abgeschnitten zu werden. Die Browserprüfung „UI Browser“ prüft das mit gespeicherten Beispielobjekten.

## [0.5.0] – 2026-12-03

### Neu
- **WEG & Sonderumlagen** (Roadmap #11): Maßnahmen mit Beschlussstatus, Datum, Fälligkeit und Beleg; Anteil des
  Objekts nach MEA, Einheiten, Fläche oder individuellem Schlüssel abzüglich Rücklagenentnahme; Liquiditätslücke
  gegenüber der Reserve; Übernahme aus Dokumentfunden; Ergebnisse in „Stärken & Risiken“.
- **Bank-Sicht & Finanzierbarkeit** (Roadmap #12): LTV, Beleihungsauslauf mit Ampel, geschätzter Beleihungswert
  (Sachwert- und Ertragswertansatz) oder Angabe der Bank, Blankoanteil, Mietansatz der Bank, Haushalt nach Kauf,
  Gesamtverschuldung und Anschlussfinanzierung (Auslauf und Rate beim Stresszins); Faustwerte in
  `config/defaults.json → bank`. Ausdrücklich keine Kreditzusage.
- **Datenqualität** (Roadmap #8): Pflichtfelder mit Status belegt/angenommen/fehlt/widersprüchlich, Konflikte
  (Flächen, Mieten, widersprüchliche Belege), gewichtete Qualitätsquote und kritische Lücken mit Hinweis
  „Entscheidungsreif“ in der Analyse-Übersicht. Abnahmetests für Erfurt und Hof mit von Hand berechneten
  Sollwerten (Originalinserate liegen nicht vor).

## [0.4.0] – 2026-12-03

### Geändert
- **Kaltmieten-Erkennung:** ausdrücklich bezeichnete Kaltmieten (auch Jahreswerte) werden erkannt und als „kalt“
  übernommen; bei Paketen werden nur nummerierte Einheiten (WE 1, WE 2 …) mit eindeutiger Kaltmiete zugeordnet.
  Eine Gesamtmiete wird **nicht mehr gleichmäßig** auf die Einheiten verteilt – die Einzelmieten bleiben offen, bis
  sie belegt sind. Einziger freistehender Preis ab 10.000 € dient als Kaufpreis-Vorschlag (Status „angenommen“).
- **Dashboard „Investment Analytics Center“:** sechs Kennzahlen, Diagramme (Rendite-Vergleich, Rendite vs.
  Cashflow, Investitionsstruktur), Filter (Suche, Mindestrendite, Höchstpreis), Kennzahlengruppen, Sortierung,
  Direktvergleich und CSV-Export; alle Objekte werden standardmäßig mit den aktuellen Annahmen neu berechnet.
- Sachliches blaues Design mit dunkelblauer Seitenleiste; Navigation ohne Emojis.
- Browserprüfung (Desktop/Tablet/Handy, hell/dunkel) als eigener GitHub-Check „UI Browser“.

### Behoben
- Die App erkennt einen geänderten Datenordner (`IMMO_DATEN`) statt eine zwischengespeicherte Datenbank weiter
  zu nutzen.

## [0.3.0] – 2026-12-02

### Neu
- **Windows-Programm ohne Python:** Workflow „Release“ baut beim Veröffentlichen eines Releases
  `Immobilien-Tool-<Version>-windows.zip` (PyInstaller, wie QT-Tool), prüft es mit Selbst- und Starttest und hängt
  es an das Release; `START_HIER.txt` erklärt den Start, `start_app.bat` startet aus dem Quellcode.

### Geändert
- Daten (Datenbank, Dokumente) im Windows-Programm unter `<Benutzerordner>/Immobilien-Tool/daten`, damit sie
  Updates überstehen; beim Start aus dem Quellcode weiter `data/local`. Mit `IMMO_DATEN` frei wählbar.

### Behoben
- Workflow „Release“ meldet verständlich, wenn ein älterer Tag (vor 0.3.0) noch keinen Bauplan enthält.

## [0.2.0] – 2026-12-02

### Neu
- **Dateien & Links:** mehrere Dateien (PDF, DOCX, TXT, HTML, EML) und Angebots-Links auf einmal laden;
  Dokumenttyp wird erkannt, Exposés werden als Objekt angelegt, Unterlagen dem Objekt zugeordnet.
- **Risikosuche in Dokumenten** (lokal, kostenlos): Sonderumlagen mit Betrag, Sanierungen, Feuchte, Schadstoffe,
  Rechtsstreit, Hausgeldrückstände u. a. mit Textauszug; Rücklagenstand und Angebots-Links werden erkannt.
- **Stärken & Risiken:** neuer Analyse-Reiter mit Gut/Schlecht-Übersicht je Kategorie, inkl. Bauteil-Lebensdauer
  nach Baujahr, Rücklagen- und Hausgeld-Faustwerten (konfigurierbar), Ort, Mieten und Dokumentfunden.
- **KI kostenlos über claude.ai:** Auftragstexte für Exposé-Auslese, Dokumentprüfung und Standortrecherche;
  die eingefügte Antwort wird gegen das Schema geprüft und übernommen – ohne API-Kosten.
- **Regionalstatistik** auch mit Nutzername und Passwort statt Token.

### Geändert
- API-gestützte KI ist nur noch eine optionale, ausdrücklich kostenpflichtige Variante.

## [0.1.0] – 2026-12-02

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
- **Tilgung frei wählbar:** Anfangstilgung in %, Wunschrate €/Monat oder schuldenfrei in n Jahren.
- **Live-Abgleich** öffentlicher Daten (OpenStreetMap, Wikidata, optional GENESIS) mit Cache und automatischer
  Erneuerung nach 30 Tagen; Vorschläge für den Lage-Score; Bundesland/PLZ/Koordinaten automatisch aus der Adresse.
- **KI-Funktionen (optional, eigener API-Schlüssel):** Exposé-Auslese aus Text, PDF und Bildern inkl.
  Einzelmieten mit Beleg; Standortrecherche per Websuche mit Quellen; Vorbelegung der Vergleichsmiete.
- **Prozess & Aufgaben:** Phasen von Suche bis Bestand, automatische Aufgaben mit Fristen, Suchprofil mit
  Schnellcheck, Besichtigungsprotokoll, Vergleich von Bankangeboten, Dokumentablage, Kaufpreisangebot,
  Fristen im Bestand; neue Checkliste „Suche & Strategie“.
- **Vergleich:** alle Objekte nebeneinander auf gleicher Rechenbasis; jedes erfasste Angebot wird automatisch
  gespeichert. PDF-Text wird auch ohne KI gelesen.
- **Aktualität:** Stand-Datum je Rechts-/Steuerparameter mit Warnung nach 180 Tagen.
- **Doku:** HILFE.md „für Dummies“ (in der App), Test prüft Übereinstimmung von Hilfe und Code.
- **Oberfläche:** Dashboard, Objekterfassung, Analyse mit Live-Reglern, Rendite-Preisatlas mit Karte, Checklisten,
  Makleranfrage, Bankgespräch, Einstellungen; Export als Markdown, JSON und CSV; versionierte Analysen in SQLite.

### Behoben
- Kostenangaben für KI-Auslese und Standortrecherche realistisch angegeben (statt „wenige Cent“).

### Geändert
- Steuerprofil-Standard: Jahresbrutto 68.666 € (in Einstellungen und Analyse änderbar). Modell-Version 1.1.0.
