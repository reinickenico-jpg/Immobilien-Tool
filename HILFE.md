# Hilfe – Eigentum kaufen

Das Tool prüft Wohnimmobilien (vor allem Wohnungspakete) als Kapitalanlage: Es rechnet Rendite, Cashflow,
Finanzierung und Steuern, gleicht den Standort mit öffentlichen Daten ab und führt dich mit Aufgaben und
Checklisten vom ersten Exposé bis nach dem Kauf. **Ziel ist eine belastbare Kaufentscheidung – nicht die
Bestätigung eines Kaufwunsches.**

Alle Daten bleiben **auf deinem Rechner** (lokale Datenbank `data/local/immo.sqlite`). Keine Steuer-, Rechts- oder
Anlageberatung.

## Starten

**Einfachste Variante (Windows, ohne Python):** Auf GitHub unter **Releases** die Datei
`Immobilien-Tool-<Version>-windows.zip` herunterladen, entpacken, **`Immobilien-Tool.exe`** doppelklicken.
Beim ersten Start warnt Windows evtl. („Unbekannter Herausgeber“) → „Weitere Informationen“ → „Trotzdem ausführen“.
Das schwarze Fenster offen lassen, solange du das Tool nutzt. Deine Daten liegen unter
`C:\Users\<dein Name>\Immobilien-Tool\daten` und bleiben bei Updates erhalten.

**Aus dem Quellcode:** einmalig `pip install -r requirements.txt`, dann `streamlit run app.py` (oder unter Windows
`start_app.bat` doppelklicken) – der Browser öffnet `http://localhost:8501`.

## In 6 Schritten zur Entscheidung

1. **Objekt erfassen** – unter **Link & Dateien** den Inserats-Link einfügen und/oder Dateien hochladen
   (Exposé, WEG-Protokolle, Wirtschaftsplan, Abrechnungen, Makler-Mails) → **Einlesen**. Welcher Weg wann passt,
   steht in der Tabelle unten. Große Portale sperren automatische Abrufe oft – dann Link **und** Exposé-PDF
   zusammen einlesen.
   Nach dem Einlesen öffnet sich sofort die **Analyse**; oben stehen die **Lücken** mit einem Knopf, der dich in den
   passenden Erfassungsschritt bringt. Prüfe vor allem in *Einheiten & Mieten* für jede Wohnung die **IST-Miete laut
   Mietvertrag** und die **Mietart** (kalt/warm/unklar) und speichere den Schritt – das Objekt wird automatisch
   gespeichert und ist sofort vergleichbar.
2. **Analyse** – oben sechs Kennzahlen (Objekt, Kaufpreis, Gesamtinvestition, Cashflow, Nettomietrendite,
   Eigenkapitalbedarf), darunter der **Objekt-Arbeitsbereich** mit neun Bereichen
   (Übersicht, Mieten, Finanzierung, Steuern, Lage, Technik & WEG, Dokumente, Risiken, Entscheidung; Tabelle
   unter *Die Seiten*). Links in der Seitenleiste verstellst du alle Annahmen live (Kaufpreis, Zins, **Tilgung**,
   Kosten, Steuer, Prognose).
3. **Lage** (Reiter in der Analyse) – der **Live-Abgleich** holt automatisch Gemeinde, Einwohnerentwicklung und
   Umfeld (ÖPNV, Einkauf, Ärzte). Mit API-Schlüssel recherchiert die **KI** Mietspiegel, Angebotsmieten,
   Leerstand und Arbeitsmarkt mit Quellen. „Vorschläge übernehmen“ setzt Punkte im Lage-Score.
   Außerdem zeigt die Lage die **Wohngeld-Mietenstufe** der Gemeinde (I bis VII) und die **Wertentwicklung von
   Eigentumswohnungen im Kreistyp** mit Vorschlag für die Wertsteigerung (beides siehe unten).
4. **Objektakte** oder **Prozess & Aufgaben** – Phase setzen (z. B. „Besichtigung“); passende Aufgaben mit Fristen entstehen
   automatisch. Dort auch Suchprofil/Schnellcheck, Preisüberwachung und Besichtigungsprotokoll.
5. **Vergleich** – mehrere Angebote nebeneinander, alle mit denselben aktuellen Annahmen gerechnet.
6. **Entscheidung** – Ampel zur Kauf-Freigabe, Abbruchgrenze, nächste Schritte und das Investmentmemorandum
   als PDF oder Excel.

## Objekt erfassen – so ist die Maske aufgebaut

### Welcher Weg beim Erfassen?

| Reiter | Wann | Was passiert |
|---|---|---|
| Link & Dateien | fast immer | Ein oder mehrere Links und/oder beliebig viele Dateien (PDF, Word, Excel, TXT, HTML, E-Mail, Bilder) – auch ein **ganzer Objektordner als ZIP oder RAR**, auch gemischt. Ein einzelner Link läuft mit Fortschritt und Quellenbelegen. Das Tool erkennt selbst, ob eine Datei ein Exposé (→ Objektdaten) oder eine Unterlage ist (→ Risikoprüfung beim Objekt). Link plus Dateien: Die Dateien landen beim Objekt aus dem Link; ein Exposé-PDF ergänzt nur fehlende Werte. |
| Text einfügen | Seite gesperrt, keine Datei zur Hand | Inserats- oder Exposé-Text kopieren und einfügen; mit dem Link als Quelle wird er dem gespeicherten Inserat zugeordnet. |
| KI über claude.ai | eingescannte Unterlagen, alle Unterlagen auf Risiken prüfen, Fotos, Screenshots, unübersichtliche Mietlisten | Das Tool gibt dir einen Auftragstext. Du fügst ihn auf claude.ai in einen neuen Chat ein, hängst das Exposé an und kopierst Claudes Antwort zurück. Läuft über dein Claude-Abo, ohne Zusatzkosten; das Tool selbst schickt nichts an eine KI. |
| Laden & Neu | selten | gespeichertes Objekt laden oder löschen, leeres Objekt von Hand anlegen, historische Beispiele laden |

Ist ein Inserat schon gespeichert, wird nie still überschrieben: Lücken werden ergänzt, Widersprüche entscheidest du
je Feld.

**Stammdaten** (Schritt *Gebäude & Zustand*): neben Baujahr, Heizung und Energie auch **letzte
Modernisierung** (Jahr), **Geschosse im Haus**, **Aufzug** und **Grundstücksfläche**. Die Grundstücksfläche dient als
Vorgabe für den Bodenwert unter *Marktwert*; eine Angabe dort hat Vorrang. **Etage** (0 = Erdgeschoss) und
**Balkon/Terrasse/Garten** stehen je Wohnung in der Einheitentabelle, sichtbar über den Schalter *Alle Spalten der
Einheitentabelle zeigen*. Zustand und Objektart pflegst du in der **Objektakte**.

### Objektordner (ZIP/RAR) einlesen – so läuft es

1. Ordner vom Makler (z. B. `Residenz am Park_4-Zimmer.rar`) und gern auch deine eigene Kalkulation (`.xlsx`) unter
   **Link & Dateien** hochladen → **Einlesen**.
2. Das Tool entpackt das Archiv und sucht das **Exposé bzw. Datenblatt** (erkennt u. a. „Verkaufspreis“, „Wohngeld“,
   „Miete monatlich“, Provision „4 % zzgl. 19 % MwSt.“ = 4,76 %). Daraus wird **ein Objekt, benannt nach dem Archiv,
   und automatisch gespeichert** – auch wenn der Kaufpreis fehlt. Lädst du die Dateien **einzeln** (ohne Archiv)
   hoch, heißt das Objekt nach Ort und Straße, z. B. „Musterstadt, Musterweg 7 – 4-Zimmer“ – nicht nach dem
   Dateinamen des Datenblatts. Umbenennen kannst du es jederzeit im Formular unter *Bezeichnung*.
3. Alle anderen Dateien hängen an diesem Objekt: WEG-Protokolle und Wirtschaftsplan werden auf Risiken geprüft.
   Aus dem **Energieausweis** wird der Endenergie-Kennwert übernommen (nicht der Primärenergiewert), aus dem
   **Mietvertrag** Kaltmiete, Mietbeginn, Vertragsart und Wohnfläche – siehe unten. **Bilder** (Grundriss, Fotos) erscheinen als Vorschau unter *Analyse → Dokumente*; die
   **eigene Kalkulation** wird dort neben die Rechnung des Tools gestellt (Werte werden nicht übernommen und nicht als
   Risiko gewertet).
4. Die Tabelle zeigt je Datei, was passiert ist; der grüne Kasten **Nächste Schritte** sagt, was noch fehlt – z. B.
   gescannte PDFs ohne Text (dann über **KI über claude.ai** auslesen). Beides steht nach dem Einlesen oben in der
   **Analyse** unter *Was eingelesen wurde*, zusammen mit den Lücken je Erfassungsschritt.
5. Denselben Ordner noch einmal einlesen legt **kein zweites Objekt** an: Lücken werden ergänzt, deine Korrekturen
   bleiben.

**So liest das Tool Zahlen:**
- **Jahreswerte** („Hausgeld 3.000 € p. a.“, „Mieteinnahmen (Ist) jährlich“, „Kaltmiete (p.a.)“) rechnet es auf
  den Monat um und sagt das dazu. Zuführungen im Wirtschaftsplan mit „monatlich“ rechnet es aufs Jahr hoch.
- **Soll-Miete** („Mieteinnahmen (Soll)“) zählt nie als Ist-Miete; **Kaufpreis je m²** nie als Kaufpreis.
- **„1,2 Mio. €“** und **„890 T€“** werden verstanden, ebenso alte Schreibweisen wie „150.000,-- EUR“.
- Im **Mietvertrag** zählt „Kaution: drei Monatskaltmieten (1.500 €)“ nicht als Kaltmiete; ein Mietbeginn wie
  „1. April 2019“ wird erkannt. Die **Rücklage** wird auch als „Erhaltungsrücklage per 31.12.2023: …“ erkannt.
- **Word** (.docx): Sonderzeichen wie „&“ und Zeilenumbrüche bleiben erhalten. **E-Mails** mit Text- und HTML-Fassung
  werden nur einmal gelesen (sonst zählten Funde doppelt).
- **Andere Wörter für dasselbe** (Synonyme) werden erkannt, z. B.:

  | gesucht | wird auch erkannt als |
  |---|---|
  | Kaufpreis | Verkaufspreis, Angebotspreis, Kaufpreisforderung, Preisvorstellung, Festpreis |
  | Kaltmiete | Nettokaltmiete, Netto-Kaltmiete, Nettomiete, Grundmiete, NKM, Ist-Kaltmiete |
  | Jahresmiete | Jahresnettokaltmiete, Jahreskaltmiete, Jahresmieteinnahmen, JNKM |
  | Hausgeld | Wohngeld, Hausgeldvorauszahlung, Hausgeld-/Wohngeldvorschuss |
  | Nebenkosten | Betriebskosten, BK-/NK-Vorauszahlung |
  | Rücklage | Erhaltungs-/Instandhaltungsrücklage, Instandhaltungsrückstellung, Instandhaltungsreserve |
  | Provision | Käufer-/Maklerprovision, (Makler-)Courtage, Vermittlungsprovision, Außenprovision |
  | Wohnfläche, Baujahr | Wfl., Wohnfl., Bj., Errichtungsjahr |
  | Kaution | Mietsicherheit, Sicherheitsleistung |
  | Sonderumlage | außerordentliche Umlage |

  Dabei ist egal, ob mit Umlaut oder ae/oe/ue, mit Bindestrich, Leerzeichen oder zusammengeschrieben, groß oder
  klein. Warmmiete, Gesamt- oder Bruttomiete zählen nie als Kaltmiete. Die Liste steht an einer Stelle
  (`src/realestate/begriffe.py`); fehlt dir ein Wort, sag Bescheid.
- **PDF-Eigenheiten** werden geglättet: am Zeilenende getrennte Wörter („Instand-⏎haltung“), gesperrt gesetzte
  Wörter („K a u f p r e i s“), Ligaturen und unsichtbare Trennzeichen.
- **Mieterlisten als Tabelle** (in PDF, Word, Excel oder aus Excel kopiert): Das Tool erkennt die Spalten an der
  Überschrift (z. B. „Whg.“, „Wfl.“, „Zimmer“, „Nettokaltmiete“, „NK-Voraus“) und liest je Wohnung Fläche, Zimmer und
  Kaltmiete – auch wenn eine Zelle „1. OG“ oder die Zimmerzahl enthält. Steht in der Mietspalte „leer“ oder
  „Leerstand“, gilt 0 € Miete; eine **leere Zelle bleibt leer** (nie 0). Ist die Spalte eine Jahresmiete
  („NKM p. a.“), wird durch 12 geteilt. Nebenkosten und Warmmiete werden nie als Kaltmiete genommen. Die Anzahl der
  Wohnungen ergibt sich aus der Liste, wenn das Exposé sie nicht nennt.

**Dateinamen mit Kürzeln** werden erkannt, auch wenn ein PDF gescannt ist und keinen Text hat:

| Kürzel im Dateinamen | erkannt als |
|---|---|
| `MV` (z. B. `MV.pdf`, `MV WE 3.pdf`) | Mietvertrag |
| `EV`, `ETV`, `aoETV` (z. B. `Protokoll EV 2024.pdf`) | WEG-Protokoll |
| `WP` (z. B. `WP 2025.pdf`) | Wirtschaftsplan |
| `HGA`, `JA` | Jahresabrechnung |
| `TE` | Teilungserklärung |
| `EA` | Energieausweis |
| `GB`, „Grundbuch“ | Grundbuchauszug |

**Eingescannte PDFs und Fotos – werden die gelesen?** Das Tool selbst liest keinen Text aus Bildern (keine
Texterkennung eingebaut, bewusst so entschieden). Es erkennt sie aber und sagt es dir:

- Ganz eingescannte PDF: „Kein Text gefunden – die PDF ist eingescannt“; in der Tabelle steht „abgelegt, nicht
  ausgewertet (kein Text)“.
- PDF, in der nur einzelne Seiten eingescannt sind (z. B. Exposé mit angehängtem Protokoll): „Seite 4–9 von 12 ist
  eingescannt und wurde nicht ausgewertet“ – der Rest wird normal gelesen.
- Fotos und Bilder (JPG, PNG, WEBP, GIF, BMP, TIFF): werden abgelegt und angezeigt.

Gelesen werden all diese Dateien kostenlos von Claude über dein Abo: Das **Unterlagen-Paket** enthält eingescannte
PDFs **und** Fotos (jedes Foto als eigene Seite) – siehe „Unterlagen von Claude auswerten lassen“ unten. Nur
HEIC-Fotos vom iPhone sowie Word- und Excel-Dateien musst du dort zusätzlich anhängen.

**Mietvertrag:** Gelesen werden Nettokaltmiete (bzw. Grundmiete), Mietbeginn, Vertragsart (unbefristet, befristet,
Staffel-, Indexmiete) und Wohnfläche. Das Tool **füllt nur Lücken** der passenden Wohnung: bei einer Wohnung immer
diese, bei Paketen nur, wenn die Wohnungsnummer aus Dateiname oder Vertrag (z. B. „WE 12“, „Wohnung Nr. 12“) genau
einer Einheit entspricht. Steht schon eine Miete im Objekt und der Vertrag nennt eine andere, wird **nichts
überschrieben** – die Tabelle meldet die Abweichung. Stimmt die Miete überein, wird die Mietart auf *kalt* gesetzt
(der Vertrag belegt es). Betriebs- und Heizkostenvorauszahlung sowie Kaution erscheinen nur als Info.

**Was das Tool aus einem Makler-Datenblatt zusätzlich erkennt** (immer mit Beleg, Annahmen gelb markiert):

| Im Datenblatt | Was das Tool daraus macht |
|---|---|
| Kein Bundesland genannt | Bundesland aus der **Postleitzahl** abgeleitet – als *Annahme* mit Hinweis „bitte prüfen“, weil davon die Grunderwerbsteuer abhängt. Grenz-PLZ, die zu zwei Ländern gehören können, bleiben leer. Steht das Land im Text, gilt der Text. |
| Fläche ohne Bezeichnung („ca. 88,5 m²“) | Als Wohnfläche übernommen – als *Annahme*, nur wenn alle solchen Angaben übereinstimmen. Widersprechen sie sich, bleibt das Feld leer. |
| Zeile „Objekt …“ mit Straße und PLZ | Diese Adresse gilt, **nicht** die Adresse im Briefkopf des Maklers. |
| „… € für den Stellplatz“ / „SP 40,50 €“ | Stellplatz als **eigene Einheit** mit eigener Miete; der Kaufpreisanteil steht im Hinweis („im Kaufvertrag getrennt ausweisen lassen“). Der Kaufpreis bleibt der Gesamtpreis. |
| „davon ca. 171,00 € nicht umlagefähig“ | Nicht umlagefähiges Hausgeld – auch wenn die Zahl vor dem Wort steht oder das PDF Wörter zerreißt („nich t“). |

**RAR und 7z** entpackt das Tool mit dem, was auf dem PC vorhanden ist: 7-Zip oder das in Windows 10/11 eingebaute
`tar`. Klappt es nicht (z. B. ältere Windows-Version), meldet das Tool das. Dann kostenlos 7-Zip installieren oder
den Ordner per Rechtsklick → *Alle extrahieren* entpacken bzw. als ZIP senden. ZIP funktioniert immer.

### Objekt löschen (nicht interessant)

Der Knopf **„Löschen“** (Mülleimer-Symbol) steht überall dort, wo du das Objekt siehst:

- im **Dashboard** auf jeder Objektkarte, unter „Analyse“ und „Akte“,
- in der **Objektakte** oben rechts neben der Objektauswahl,
- unter **Objekt erfassen** oben rechts neben „Analyse öffnen“ (für das gerade geöffnete Objekt).

Klick auf **Löschen** → Häkchen **„Ja, endgültig löschen“** setzen → **Objekt löschen**. Mehrere auf einmal: im
Dashboard unter den Objektkarten *Mehrere Objekte auf einmal löschen* aufklappen (oder unter *Objekt erfassen →
Laden & Neu*). Gelöscht werden das Objekt, seine gespeicherten Analysen, Aufgaben, Notizen und die hochgeladenen
Unterlagen. Das lässt sich nicht rückgängig machen – außer über eine Datensicherung (*Einstellungen*).

### Keine doppelten Objekte

Bei jedem Import (Link, Datei, Text, KI) prüft das Tool, ob das Objekt schon gespeichert ist. **Sicher dasselbe**
ist es bei gleicher Inserats-ID, gleichem Inseratslink oder gleicher Adresse mit fast gleicher Wohnfläche (±3 %).
Dann wird **kein zweites Objekt angelegt**: Beim einzelnen Link, Text und KI-Import erscheint der *Abgleich* (neue
Werte füllen Lücken, bei Widersprüchen entscheidest du je Feld); beim Einlesen mehrerer Links oder Dateien werden
nur die Lücken ergänzt – deine eigenen Korrekturen bleiben. Gleiche Adresse mit **anderer** Wohnfläche ist meist eine
andere Wohnung im selben Haus (Paket): Das Objekt wird angelegt, oben erscheint nur ein Hinweis „Mögliches Duplikat“.
Ebenso bei gleichem Ort mit fast gleicher Fläche und ähnlichem Preis – dann selbst prüfen und ggf. löschen.

**Neue Analyse in sechs Schritten.** Nach „Leeres Objekt anlegen“ oder „Laden“ (und über die Lücken-Knöpfe nach
einem Import) erfasst du die Objektdaten Schritt für Schritt. Oben zeigt ein **Fortschrittsbalken**, wie viele
Schritte erledigt sind; im Umschalter steht ✓ (gespeichert und vollständig), ! (wichtige Angabe fehlt) oder die
Nummer. Du kannst jeden Schritt direkt anklicken.

| Schritt | Was du einträgst |
|---|---|
| 1 Objekt | Bezeichnung, Inserats-Link, Adresse, PLZ, Ort, Bundesland, Baujahr, Koordinaten; Knopf *Adresse auflösen* |
| 2 Kaufpreis & Nebenkosten | Kaufpreis, provisionsfrei oder Provision (% oder fester Betrag, Mindestprovision), weitere Erwerbskosten, Inventar |
| 3 Einheiten & Mieten | eine Zeile je Wohnung: Fläche, IST-Miete, Mietart, Hausgeld; Wohnfläche und Miete laut Inserat zum Abgleich |
| 4 Gebäude & Zustand | Heizung, Energie, Stellplätze, WEG-Rücklage, Renovierung (sofort, mitfinanziert), Denkmal, Erbbaurecht, Satzungen, Modernisierung, Geschosse, Aufzug, Grundstück, Mängel |
| 5 Finanzierung | Finanzierungsmodus (Eigenkapital nur bei „selbst festlegen“), Sollzins, Anfangstilgung, Zinsbindung (gilt für diese Sitzung; Feinheiten in der Analyse links) |
| 6 Prüfen & Ergebnis | auffällige Werte, Sprung zu den Schritten mit Lücken, Notizen, *Analyse öffnen* |

- **Schritt speichern** prüft die Eingaben, speichert das Objekt (Zwischenstand, auch wenn noch etwas fehlt) und
  rechnet neu. Danach führt **Weiter: …** zum nächsten Schritt.
- **Ergebnis (live)** rechts zeigt nach jedem Speichern Cashflow (vor und nach Steuern), Nettomietrendite,
  Gesamtinvestition und Eigenkapitalbedarf – dieselbe Rechnung wie im Investmentrechner. Fehlt z. B. die Provision,
  steht dort „fehlt“ statt einer geschönten Zahl.
- Über jedem Schritt stehen seine **offenen Angaben**: Warnsymbol = wichtig (Kaufpreis, Bundesland, Provision,
  Wohnfläche, IST-Miete), Info-Symbol = sinnvoll (Mietart, nicht umlagefähiges Hausgeld, Baujahr, Adresse mit
  Hausnummer). Im letzten Schritt stehen **auffällige Werte**, z. B. eine Miete über 30 €/m² (oft eine Jahres- statt
  Monatsmiete) oder ein Hausgeld höher als die Miete.
- Euro-Beträge gibst du ohne Nachkommastellen ein (Kaufpreis in 1.000er-Schritten); Mieten und Hausgeld in der
  Einheitentabelle mit Cent.
- Einheitentabelle: standardmäßig nur die Spalten, die für die Rechnung zählen. Mit dem Schalter **„Alle Spalten …
  zeigen“** kommen Mietbeginn, Vertragsart, WEG-Zuführung, Leerstandskosten, MEA, Etage und Balkon dazu.
  Ausgeblendete Werte bleiben erhalten. Negative Werte sind nicht möglich.

Gut zu wissen:

- Liegt ein importierter Wert außerhalb des zulässigen Bereichs (z. B. Baujahr vor 1500 oder Provision über
  20 %), übernimmt das Tool ihn als „unbekannt“ und sagt das in einer gelben Meldung, statt abzustürzen.
- Beim Einfügen von Exposé-Text darf der Wert auch in der Zeile **unter** der Bezeichnung stehen (so kopiert man
  aus ImmoScout & Co.). Erkannt werden u. a. Kaufpreis, Wohnfläche, Zimmer, Baujahr, Hausgeld (auch „davon nicht
  umlagefähig“), Miete, Provision, Energieklasse sowie Straße mit Hausnummer. Bei Paketen mit „WE 1: 60 m², 2
  Zimmer, Kaltmiete 520 €“ werden Fläche, Zimmer und Miete je Wohnung zugeordnet.
- Antworten von claude.ai werden auch übernommen, wenn Claude einzelne Felder weglässt, Zahlen deutsch schreibt
  („89.000“) oder „ja/nein“ verwendet. Fehlendes gilt als unbekannt, nie als 0.
- Die Knöpfe „Text auswerten“, „Schritt speichern“ usw. sind immer anklickbar. Ist das Feld leer, sagt das Tool Bescheid.

### Import per Link: Fortschritt, Belege, Abgleich

- **Fortschritt:** Beim Abruf zeigt ein Statusfeld die drei Schritte: Adresse prüfen, Seite abrufen und auslesen,
  Abgleich mit gespeicherten Objekten. Ist die Seite gesperrt oder liefert sie nichts, steht dort, wie es
  weitergeht (Exposé als PDF oder Text). Sperren werden nie umgangen.
- **Quellenbelege:** Unter *Quellenbelege des letzten Imports* steht je Feld der gefundene Wert, der Textauszug
  als Beleg, die Quelle und das Abrufdatum. Darunter eine gelbe Liste der Kernwerte, die **unbekannt** geblieben
  sind (Kaufpreis, PLZ/Ort, Baujahr, Wohnfläche, Mieteinnahmen). Sie werden nie als 0 gerechnet.
- **Inserat schon gespeichert?** Dann überschreibt der Import nichts still. Es erscheint ein **Abgleich**:
  - bisher unbekannte Werte werden ergänzt,
  - Werte, die der Import nicht findet, bleiben wie gespeichert,
  - bei **Widersprüchen** (z. B. anderer Kaufpreis nach Preissenkung) wählst du je Feld „gespeichert“ oder
    „Import“. Standard ist „gespeichert“, weil du den Wert vielleicht schon geprüft hast,
  - **Einheiten und Mieten** gelten als ein Block: belegte Mieten aus Mietverträgen bleiben, solange du nicht
    „Import“ wählst.

  **Abgleich übernehmen** speichert eine neue Analyseversion (im Dashboard unter *Trends* sichtbar),
  **Verwerfen** lässt das gespeicherte Objekt unverändert. Dasselbe gilt für eingefügten Exposé-Text, wenn als
  Quelle die Inserats-URL angegeben ist.

## Zeichen und Farben

Das Tool nutzt überall dieselben Zeichen – immer zusammen mit Text, nie Farbe allein:

| Im Text | In Tabellen | Bedeutung |
|---|---|---|
| grüner Haken | ✓ | gut, belegt, Ziel erreicht |
| gelbes Ausrufezeichen im Kreis | ~ | knapp, angenommen – bestätigen lassen |
| oranges Warndreieck | ! | Risiko, Prüfbereich, widersprüchlich |
| rotes Kreuz im Kreis | ✗ | verfehlt, fehlt, überfällig |
| graues Fragezeichen | ? | unbekannt, Daten fehlen |
| grauer Strich | – | neutral, leer |

Unten in der Seitenleiste stehen die Version und der Hinweis *Keine Rechts-, Steuer- oder Finanzberatung*. Steuer- und
Rechtsparameter vor Nutzung prüfen.

## Die Seiten

Die Navigation links hat **acht Bereiche**: Dashboard, Meine Immobilien, Neue Analyse, Immobilienvergleich,
Standortanalyse, Finanzierung, Berichte und Einstellungen. Hat ein Bereich mehrere Seiten, wechselst du oben auf der
Seite mit dem **Umschalter** zwischen ihnen (z. B. *Einstellungen | Hilfe*). Jede Seite hat weiter ihre eigene
Adresse (z. B. `localhost:8501/analyse`); alte Lesezeichen öffnen den passenden Bereich mit der richtigen Seite.
Unter der Navigation siehst du immer das **aktuelle Objekt** (Name, Preis, Ort, Speichern-Knopf), **fällige
Aufgaben** (außer im Dashboard, dort stehen sie oben) und **neue Preis-Meldungen** als Link direkt zur passenden
Seite. Ist kein Objekt geladen, bieten *Analyse* und *Entscheidung* eine Auswahl der gespeicherten Objekte mit
**Öffnen** an.

| Bereich | Seite | Wofür |
|---|---|---|
| Dashboard | Dashboard | Anlage-Cockpit: Kennzahlen, heute fällige Aufgaben, Fristen, fehlende Unterlagen, Objektkarten mit Filtern und Favoriten; darunter Auswertung gespeicherter Analysen |
| Meine Immobilien | Objektakte | Alles zu einem Objekt: Kaufprozess mit Verantwortlichen und Fristen, Aufgaben, Kontakte, Notizen, Unterlagen, Preisverlauf |
| Meine Immobilien | Prozess & Aufgaben | Pipeline (Phasen), Aufgaben, Suchprofil & Schnellcheck, Preisüberwachung, Besichtigungsprotokoll |
| Meine Immobilien | Portfolio & Bestand | Alle gekauften Objekte und Darlehen zusammen: Cashflow, gemeinsame Steuer, Klumpenrisiken, Kaufwirkung, Fristen nach dem Kauf |
| Neue Analyse | Objekt erfassen | Link & Dateien (einzeln oder gemischt), Text einfügen, KI über claude.ai, Laden & Neu, Erfassung in sechs Schritten mit Ergebnis am Rand |
| Neue Analyse | Investmentrechner | Schnellrechnung mit offenen Formeln, Szenarien (optimistisch/Basis/vorsichtig, anpassbar, mit Langfristvergleich), Stresstest, maximaler Kaufpreis |
| Neue Analyse | Analyse | Stärken & Risiken, alle Berechnungen, Sanierungsfahrplan, Maßnahmenplan, Marktwert, Diagramme, Live-Regler (Kaufpreis, Miete, Eigenkapital, Zins …), Export |
| Immobilienvergleich | Vergleich | Bis zu 4 Objekte nebeneinander auf gleicher Rechenbasis, gewichtete Bewertung, Datenlage belegt/geschätzt/fehlt |
| Standortanalyse | Lage | Lage des geladenen Objekts: Lagedaten, Karte, Hochwasser, Bodenrichtwert, Mietenstufe, Wertentwicklung im Kreistyp, eigene Einschätzung (gleicher Inhalt wie *Analyse → Lage*) |
| Standortanalyse | Rendite-Preisatlas | Karte und Ranking von Kaufpreis/m², Miete/m² und Rendite je Standort |
| Finanzierung | Finanzierungsplan | Darlehen, Rate, Zinsbindung, Restschuld und Entwicklung über die Jahre (gleicher Inhalt wie *Analyse → Finanzierung*) |
| Finanzierung | Bankgespräch | Haushaltsrechnung, Vermögensaufstellung (mit Stichtag, Kommentar, verpfändet), Investitionsübersicht für die Bank, Bankangebote vergleichen |
| Berichte | Entscheidung | Kauf-Freigabe mit Ampel, Ausschlusskriterien, nächste Schritte, Investmentmemorandum (PDF/Excel), KI-Investment-Komitee als zweite Meinung |
| Berichte | Checklisten | Suche, Exposé-Prüfung, Unterlagen, Besichtigung, Bank, Kaufvertrag/Notar, Übergabe |
| Berichte | Makleranfrage | Kopierfertige Anfrage nach Unterlagen (wird nie automatisch gesendet) |
| Einstellungen | Einstellungen | Steuerprofil, Ampel-Grenzwerte, KI-Schlüssel, Live-Abgleich, automatisches Speichern, Parameter-Stand, Fokus-Modus (Seiten ausblenden), Beispieldaten, externe Anbindungen, Sicherung und Wiederherstellung, Neuberechnung |
| Einstellungen | Hilfe | Diese Anleitung |

**Farben:** Dunkelblau ist die Akzentfarbe für Hauptknöpfe, aktive Navigation und Links; Kennzahlen, aufklappbare
Abschnitte und Formulare liegen auf weißen Karten (im dunklen Modus dunkelblaue Karten). Grün, Gelb, Orange und Rot
stehen nur für Zustände und immer mit Text oder Symbol. Hell oder dunkel: siehe unten.

**Jede Funktion gibt es nur an einem Ort** (Ausnahme: *Lage* und *Finanzierungsplan* zeigen denselben
Bereich wie in der Analyse, nur ohne Umweg). Früher standen einige Bereiche doppelt unter *Prozess & Aufgaben*.
Seit dieser Version: *WEG & Sonderumlagen* und *Dokumente* → **Analyse** (Technik & WEG bzw. Dokumente);
*Kaufpreisangebot* → **Analyse → Entscheidung → Zielpreise & Verhandlung**; *Bankangebote* → **Bankgespräch**;
*Fristen nach dem Kauf* → **Portfolio & Bestand**; der Direktvergleich im Dashboard → Seite **Vergleich**.
Unter *Prozess & Aufgaben → Weitere Bereiche zum Objekt* stehen die Links dorthin.

Auf **Analyse** und **Entscheidung** zeigt der Kopfbereich das Objekt mit Adresse, Kaufpreis, Zahl der Einheiten,
Wohnfläche und **Datenqualität** (grüner Haken = entscheidungsreif, oranges Warndreieck = kritische Lücken).

**Objekt-Arbeitsbereich (Seite Analyse):** Über der Auswahlleiste wählst du einen Bereich; darin liegen die
Reiter. Es wird nur der gewählte Bereich gerechnet, die Seite bleibt deshalb schnell. Angaben wie „Analyse →
Stresstests“ in dieser Hilfe meinen den gleichnamigen Reiter.

| Bereich | Reiter |
|---|---|
| Übersicht | Übersicht (Objekt-Dashboard, siehe unten), Kennzahlen (alle Kennzahlen mit Formel, Meilensteine) |
| Mieten | Mietvergleich, Cashflow |
| Finanzierung | Finanzierung, Entwicklung über Jahre |
| Steuern | Steuern |
| Lage | Lage |
| Technik & WEG | Sanierungsfahrplan, Maßnahmenplan, WEG & Sonderumlagen |
| Dokumente | Dokumente (hochladen, Checklistenpunkt abhaken) |
| Risiken | Stärken & Risiken, Stresstests |
| Entscheidung | Marktwert, Zielpreise & Verhandlung, Bewertung & Fazit, Export – plus Link zur Kauf-Freigabe |

**Objekt-Dashboard (Analyse → Übersicht):** Ganz oben stehen Objekt (Name, Ort, Kaufpreis) und das **Szenario**
(„Erfasste Daten und Standardannahmen“ oder „Eigene Annahmen (Mietsteigerung …)“ mit dem, was du geändert hast).
Darunter steht groß die Antwort auf *„Wie viel Geld bleibt mir monatlich übrig?“*:

- **Monatlicher Überschuss vor Steuern** (Plus, grün, „Gewinn: Dir bleiben jeden Monat … übrig“) oder
  **Monatlicher Zuschussbedarf vor Steuern** (Minus, rot, „Verlust: Du zahlst jeden Monat … dazu“). Vorzeichen und
  Text stehen immer dabei, die Farbe allein entscheidet nie.
- Direkt darunter **So entsteht der Betrag:** Mieteinnahmen (+) − laufende Kosten − Kreditrate = Überschuss bzw.
  Zuschussbedarf, alles in €/Monat, rechtsbündig. Du musst nichts selbst nachrechnen.
- Fehlt eine Angabe (z. B. keine Ist-Miete), steht dort „fehlt“ und ein Hinweis, wo du sie einträgst – nie 0 €.
- Rechts daneben, kleiner: **Weitere Kennzahlen** (nach Steuern, Eigenkapital, Darlehen, Restschuld am Ende der
  Zinsbindung, Nettomietrendite).
- Zwei Knöpfe: **Finanzierung bearbeiten** springt zum Bereich *Finanzierung*, **Szenario vergleichen** öffnet den
  Investmentrechner mit diesem Objekt (optimistisch, Basis, vorsichtig auf derselben Skala).

**Wie verändert sich das über die Jahre?** Gleich darunter (nur in der *Übersicht*):

- **Mietsteigerung (% pro Jahr)** und **Kostensteigerung (% pro Jahr)** stehen direkt am Diagramm. Änderst du z. B.
  1 % auf 2 %, ändern sich Diagramme und Zahlen sofort; die Seitenleiste zeigt den Wert nur noch an. Der
  **Zeitraum** (10/20/30 Jahre) steht daneben, **Auf Ausgangsannahme zurücksetzen** holt die gespeicherten Werte.
- Ein Satz nennt das Ergebnis im gewählten Jahr, z. B. „Jahr 10: Zuschussbedarf −542 € pro Monat vor Steuern (mit
  Ausgangsannahme −634 €, Unterschied +92 €)“.
- **Monatlicher Cashflow vor Steuern je Jahr:** Balken über der kräftigen Nulllinie = Überschuss, darunter =
  Zuschussbedarf. Die gepunktete Linie ist die Ausgangsannahme – beide auf derselben Skala. Eine gestrichelte Linie
  markiert „ab Jahr N positiv“; der Satz darunter sagt es in Worten (oder dass der Cashflow im Zeitraum nicht positiv
  wird).
- **Mieteinnahmen, Kosten und Kreditrate je Monat** zeigt, woher die Veränderung kommt.
- **Jahr ansehen:** Mit dem Regler (oder am Computer per Klick auf einen Balken) wählst du ein Jahr. Die Tabelle
  darunter zeigt die genauen Beträge: Ausgangsannahme, deine Annahme und den Unterschied. Auf dem Handy nimm den
  Regler – Antippen im Diagramm zeigt dort nur die Werte an. Welches Jahr zuerst gewählt ist, steht in
  `config/defaults.json → verlauf.detail_jahr` (Standard: Jahr 10).
- Bei Mietsteigerung *in Stufen* oder *selbst festlegen* steht statt des Eingabefelds der Pfad in Worten; ändern
  kannst du ihn dann in der Seitenleiste.

Die bisherigen Kennzahl-Karten (Kaufpreis, Gesamtinvestition, Nettomietrendite …) findest du in den gruppierten
Kennzahlen. Cashflow, Nettomietrendite, Cashflow nach Steuern, Brutto- und Nettomietrendite und die
**Eigenkapitalrendite (Jahr 1)** tragen dort ein Ampel-Symbol nach deinen Zielwerten, das ⓘ erklärt jede Kennzahl. In der *Übersicht* folgen:

- fünf Zusammenfassungen: **Finanzierung**, **Einnahmen & Ausgaben**, **Rendite**, **Lage**, **Risiko** – die Details
  stehen in den gleichnamigen Bereichen;
  - **Lage** zeigt das Datum des letzten Live-Abgleichs („noch nicht abgefragt“: unter *Lage* auf „Jetzt
    aktualisieren“) und **Vergleichswerte**: deine Miete/m² gegenüber der Zensus-2022-Bestandsmiete im Umfeld und in
    der Region sowie dem Mietspiegel, dein Preis/m² gegenüber dem Median deiner Vergleichspreise (gezahlte Kaufpreise
    vor Angeboten). In Klammern die Abweichung, z. B. „+7 %“ = deine Miete liegt 7 % über dem Vergleich. Mietspiegel
    und Vergleichspreise trägst du unter *Entscheidung → Marktwert* ein; fehlt alles, steht „keiner erfasst“ – es
    wird nichts geschätzt. Eine freie amtliche Quelle für Kaufpreise je m² gibt es nicht – den
    Grundstücksmarktbericht des Gutachterausschusses kannst du aber als PDF einlesen (*Entscheidung → Marktwert →
    Grundstücksmarktbericht (PDF) einlesen*).
  - **Risiko** listet die erkannten Risiken (erster Satz); den vollen Text zeigt *Risiken → Stärken & Risiken*.
- Diagramme:
  - **Gesamtinvestitionskosten** (Ring): Kaufpreis, Kaufnebenkosten, Renovierung/anfängliche Investitionen und
    einmalige Finanzierungskosten, in der Mitte die Summe.
  - **Finanzierungsstruktur** (Ring): Hauptdarlehen, weiteres Darlehen (z. B. KfW) und Eigenkapital – zusammen
    ergibt das die Gesamtinvestition.
  - **Anfänglicher Cashflow nach Steuern je Monat (Jahr 1):** links die Einnahmen (Kaltmiete, ggf.
    Steuererstattung), rechts die Ausgaben nach Art (Bewirtschaftung, Zinsen, Tilgung, ggf. Steuern). Darüber steht
    das Ergebnis „Cashflow … € / Monat“ mit Vorzeichen. Zins und Tilgung sind getrennt, weil die Tilgung Vermögen
    aufbaut. Die Steuer ist die **laufende** Wirkung – eine einmalige Erstattung aus sofort abziehbarer Renovierung
    zählt hier nicht (wie beim Cashflow nach Steuern). Ist die Steuer unbekannt, fehlt das Ergebnis.
  - **Zusammensetzung der Kaufnebenkosten**, **Cashflow im Jahresverlauf**, **Wert, Restschuld und
    Nettovermögen**, **Cashflow je Szenario** (wie im Investmentrechner, dort anpassbar) und **Zins- und
    Tilgungsanteil**.

  Beim Überfahren zeigt jedes Diagramm die genauen Werte;
- die **Datenqualität** und aufklappbar Risiken, Plausibilität, Einheiten und Annahmen.

Fehlt ein Wert (z. B. die Maklerprovision), steht er als „fehlt“ bzw. „noch offen“ unter dem Diagramm und wird nie
als 0 gezählt.

**Hell oder dunkel:** Das Tool folgt der Einstellung deines Systems. Umschalten oben rechts unter **⋮** → *System* / *Light* /
*Dark*. Beide Varianten haben einen Kontrast von mindestens 4,5:1.

## Rendite-Preisatlas (Karte: wo lohnt es sich?)

**Woher kommen die Zahlen?** Für **Kaufpreise** je m² gibt es keine freie, amtliche und laufend aktualisierte
Quelle für ganz Deutschland, und Immobilienportale dürfen nicht automatisch ausgelesen werden. **Mieten** je m² gibt es
amtlich aus dem Zensus 2022 (siehe Flächenkarte unten). Die Punkte im Atlas zeigen:

| Quelle | Was | Stand |
|---|---|---|
| Eigene Analyse | Kaufpreis, Ist-Kaltmiete und Fläche deiner gespeicherten Objekte | Datum der Analyse |
| Historisch (nicht verifiziert) | alte Vergleichsobjekte | nicht erneut geprüft |
| Recherche | was du unter *Standortdaten pflegen* einträgst oder per CSV importierst (z. B. Mietspiegel, Gutachterausschuss, Statistikamt) | deine Angabe in „stand“ |

**Die Karte:** Oben wählst du **Farbe nach** – *Bruttorendite*, *Kaufpreis €/m²* oder *Miete €/m²*.
- Bruttorendite in Ampelstufen nach den Grenzen aus den Einstellungen: **gut** ab 10,0 %, **knapp** 9,0 % bis unter
  10,0 %, **schwach** 7,0 % bis unter 9,0 %, **kritisch** unter 7,0 %. Die Legende nennt Stufe und Anzahl, der Tooltip
  zeigt alle Werte, Quelle und Stand.
- Kaufpreis und Miete je m² als blaue Skala (hell = niedrig, dunkel = hoch).
- **Grau = unbekannt.** Fehlende Werte werden nie als 0 eingefärbt.
- Liegen mehrere Objekte im selben Ort, überdecken sich die Punkte – die genauen Zahlen stehen im Ranking darunter.

**Punkt fehlt auf der Karte?** Dann fehlen Koordinaten. Die gelbe Meldung nennt die Einträge; der Knopf
**Ortsmittelpunkte über OpenStreetMap nachschlagen** sucht je Ort den ungefähren Mittelpunkt (übertragen werden nur
PLZ und Ortsname, höchstens eine Anfrage pro Sekunde) und speichert ihn lokal – beim nächsten Mal ohne Internet.
Findet OpenStreetMap nichts, trägst du `lat`/`lon` unter *Standortdaten pflegen* selbst ein.

**Flächenkarte Zensus 2022:** Unter der Punktekarte färbt das Tool die amtliche **Nettokaltmiete je m²** für jedes
Quadrat rund um einen gewählten Mittelpunkt (ein Objekt oder ein Ort aus dem Atlas): wahlweise **1-km-Quadrate im
Umkreis von 15 km** (`config/defaults.json → zensus.karte_radius_m`) oder **100-m-Quadrate im Umkreis von 2 km**.
Hell = günstiger, dunkel = teurer, der Tooltip nennt Miete und Zahl der Mietwohnungen. Leere Stellen haben keine
vermieteten Wohnungen oder einen geheim gehaltenen Wert. Es sind Bestandsmieten vom 15.05.2022, keine
Angebotsmieten. Einmalig vorher **Zensus-2022-Daten laden** (Knopf an derselben Stelle).

## Dashboard (Anlage-Cockpit)

Auf einen Blick: Welche Objekte passen, wie wirtschaftlich sind sie, was ist zu tun?

- **Kennzahlen oben:** gespeicherte Objekte, Favoriten, Objekte in Prüfung (Phasen Vorauswahl, Besichtigung,
  Prüfung) und geplante Käufe (Angebot, Finanzierung, Notartermin). Am Handy stehen sie zwei nebeneinander.
- **Aufgaben:** offene Aufgaben, überfällige zuerst – je Aufgabe eine Zeile mit Zeichen (rotes Kreuz = überfällig,
  oranges Dreieck = heute, gelbes Ausrufezeichen = diese Woche, graues Fragezeichen = später/ohne Frist), Fälligkeit
  und Objekt. Haken setzen = erledigt. Daneben **Termine & Fristen** der nächsten 30 Tage aus der Objektakte.
- **Fehlende Unterlagen** (aufklappen): eine Tabelle Objekt × Unterlage für Objekte in Prüfung oder Kauf – ✗ fehlt,
  ✓ liegt vor, leer = für dieses Objekt nicht nötig (Exposé, Energieausweis, Mietvertrag, Grundbuchauszug; bei
  Eigentumswohnungen zusätzlich Teilungserklärung, WEG-Protokoll, Wirtschaftsplan, Jahresabrechnung).
- **Beispieldaten** sind einmal oben mit dem Etikett *Beispieldaten* gekennzeichnet; in Listen und Tabellen steht
  der kurze Name ohne „BEISPIEL –“, auf den Objektkarten das Etikett *Beispiel*.
- **Objektkarten** mit Titelbild, Kaufpreis, Gesamtinvestition, Eigenkapitalbedarf,
  Brutto- und Nettorendite, Cashflow vor Steuern und Status. Der Schalter **Favorit** merkt das Objekt vor, die Statusauswahl ändert die
  Phase sofort (Standardaufgaben entstehen automatisch). **Analyse** und **Akte** öffnen das Objekt. Unter der Karte
  steht der **nächste Schritt** – die offene Angabe, die die Rechnung am stärksten verändert (siehe *Objektakte*).
- **Titelbild:** automatisch ein Foto (Dateiname mit z. B. „Ansicht“, „Fassade“, „Foto“ zuerst). **Grundrisse und
  Pläne nimmt das Tool nie automatisch**, außer die Wohnungsnummer im Dateinamen passt zu deiner Wohnung („Grundriss
  WE 12“ bei WE 12) – Exposés enthalten oft Grundrisse anderer Wohnungen. Findet es kein passendes Bild, bleibt die
  Karte ohne Bild. Selbst wählen: *Objektakte → Unterlagen → Bilder und Grundrisse → Titelbild der Objektkarte*.
- **Sortieren** (über den Karten): ordnet die Karten, wenn du mehrere Objekte vergleichst – *Favoriten zuerst*,
  *Rendite* und *Cashflow* (bester Wert zuerst, fehlende Werte zuletzt) oder *Status* (nach Phase). Mit nur einem
  Objekt ändert die Sortierung nichts.
- **Filter:** Ort/Bundesland, Budget (Gesamtinvestition), Eigenkapital, Mindestrendite, Mindest-Cashflow, Zustand,
  Status, nur Favoriten. Objekte, bei denen der gefilterte Wert **fehlt**, fallen heraus – wie viele, steht unter den
  Filtern (fehlende Werte gelten nie als 0).
- Ohne Objekte bietet das Dashboard **Beispieldaten** an (siehe unten).

Darunter folgt die **Auswertung gespeicherter Analysen**:

- **Nächste Aktionen:** was jetzt zu tun ist, dringendste zuerst – überfällige Aufgaben (Wecker), heute fällige
  Aufgaben (Kalender), neue Preis-Meldungen (Glocke) und Objekte, deren IST-Mieten noch nicht belegt sind
  (Fragezeichen). **Öffnen** springt
  zur passenden Seite. Das Tool erledigt nichts selbst und schreibt niemandem.
- **Objekte nebeneinander vergleichen** führt zur Seite *Vergleich* (alle mit denselben, aktuellen Annahmen neu
  gerechnet). Alle Werte in deutschem Format; was fehlt, steht als „unbekannt“ da.
- **Trends → Objekt über die Zeit:** Kaufpreis und Cashflow vor Steuern je gespeicherter Analyse eines Objekts,
  z. B. „Angebot“ und „nach Verhandlung“. Dafür braucht das Objekt mindestens zwei gespeicherte Analysen
  (*Analyse → Export → speichern*). Jeder Stand wurde mit den Annahmen seines Zeitpunkts gerechnet.
- **Trends → Preisüberwachung:** erster und letzter beobachteter Preis je Inserat aus der Preisüberwachung,
  stärkste Senkung zuerst.
- **Ausgewähltes Objekt öffnen** (ganz unten) lädt das Objekt und wechselt direkt zur Analyse.

Auf dem Handy ist die Navigation eingeklappt: oben links auf **»** tippen.

## Investmentrechner

Schnell rechnen, ohne ein Objekt anzulegen – oder ein gespeichertes Objekt mit anderen Annahmen prüfen
(**Werte übernehmen aus** → **Werte übernehmen**, oder in der Analyse **Szenario vergleichen**). Jede Eingabe aktualisiert
das Ergebnis sofort; gespeichert wird hier nichts.

- **Oben das Ergebnis:** wie in der Analyse „Monatlicher Überschuss/Zuschussbedarf vor Steuern“ mit Aufschlüsselung
  (Mieteinnahmen − laufende Kosten − Kreditrate) und darüber, welche Werte gerade gelten (eigene Eingaben oder
  übernommenes Objekt). Darunter folgen die Eingaben – jedes Feld nennt seine Einheit, z. B. „Ist-Kaltmiete
  (€/Monat)“, „Sollzins (% pro Jahr)“, „Maklerprovision (% vom Kaufpreis)“.
- **Reiter Szenarien:** zuerst die **Entwicklung** je Szenario, dann die Tabelle *Szenarien im ersten Jahr*, Matrix
  und Langfristvergleich. Die Diagramme *Je Szenario im Detail* haben alle dieselbe Skala, damit du sie direkt
  vergleichen kannst.

| Ergebnis | Formel |
|---|---|
| Gesamtinvestition | Kaufpreis + Erwerbsnebenkosten (Grunderwerbsteuer des Bundeslands, Notar, Grundbuch, Provision) + Renovierung + einmalige Finanzierungskosten |
| Darlehen | Erwerbskosten − Erwerbseigenkapital laut Finanzierungsmodus (+ Renovierung, wenn mitfinanziert) |
| Eigenkapitalbedarf | Gesamtinvestition − Darlehen |
| Bruttomietrendite | Ist-Kaltmiete × 12 / Kaufpreis |
| Nettomietrendite | (Jahresmiete nach Leerstand − Eigentümerkosten inkl. Rücklagen) / (Kaufpreis + Erwerbsnebenkosten) – ohne Renovierung; ist eine Renovierung erfasst, zeigt die Übersicht unter *Berechnung* zusätzlich den Wert mit Renovierung im Nenner |
| Cashflow vor Steuern | Miete × (1 − Leerstand) − nicht umlagefähiges Hausgeld (inkl. WEG-Zuführung) − Verwaltung − sonstige Kosten − eigene Rücklage − Kreditrate |

- **Keine Doppelzählung:** Die Zuführung zur WEG-Rücklage ist *Teil* des nicht umlagefähigen Hausgelds und wird nicht
  noch einmal abgezogen. Die Renovierung zählt einmal.
- **Zielmiete** ist eine Annahme und erscheint in einer eigenen Spalte – gerechnet wird mit der Ist-Miete.
- **Mietausfall und Steuer:** Die Mietausfallreserve (3 %) mindert den Cashflow, aber nicht das Steuerergebnis –
  eine pauschale Reserve ist steuerlich kein Abzug; nur tatsächlich ausgefallene Miete wird nicht versteuert. Das
  Tool rechnet die Steuer deshalb bewusst mit der vollen IST-Miete (vorsichtig).
- **Steuern separat:** Cashflow nach Steuern und Steuereffekt (AfA, Zinsen, Werbungskosten, dein Steuerprofil) stehen
  neben dem Cashflow, nie darin. Der Monatswert zeigt die laufende Wirkung; die einmalige Entlastung aus einer sofort
  abziehbaren Renovierung (Jahr 1) steht getrennt darunter.
- **Szenarien:** optimistisch (Miete +5 %, Leerstand 1 %, Rücklage ×0,8, Zins −0,5 Pp., Anschlusszins −1 Pp.,
  Mietsteigerung 2 %, Wertsteigerung 1,5 % p. a.), Basis (deine Eingaben) und vorsichtig (Miete −5 %, Leerstand 8 %,
  Rücklage ×1,5, Zins +0,5 Pp., Anschlusszins +2 Pp., Reparatur 50 €/m², Mietsteigerung 1 %, Wertsteigerung 0 %
  p. a.). Jeweils mit Rate und Cashflow **nach der Zinsbindung** (Restschuld mit Anschlusszins).
- **Szenario-Annahmen bearbeiten:** Unter *Szenario-Annahmen bearbeiten* änderst du jede Stellschraube je Szenario. Eine leere Zelle
  heißt: Es gilt deine aktuelle Annahme. **Zins** und **Anschlusszins** stehen dort für alle drei Szenarien als
  tatsächlicher Satz (z. B. 4,50) und lassen sich direkt je Szenario eintragen. Solange du sie nicht änderst, folgen
  sie deinen Eingaben oben (optimistisch und vorsichtig mit den Abweichungen aus der Konfiguration). Mit **Szenarien speichern** bleiben die Werte lokal erhalten, **Auf Standard
  zurücksetzen** holt die Werte aus `config/defaults.json → cockpit.szenarien` zurück.
- **Mietentwicklung je Szenario** (im selben Kasten): Hier legst du die Mieterhöhungen Jahr für Jahr selbst fest.
  Jede Zeile ist ein Jahr („Ab Jahr“), jede Spalte ein Szenario, die Zelle die Erhöhung in %. Beispiel: „nach 3 Jahren
  +5 %, nach weiteren 6 Jahren +10 %“ = Zeile *Ab Jahr 4* mit 5 und Zeile *Ab Jahr 10* mit 10. Jahr 1 ist die heutige
  Miete; zwischen den Zeilen bleibt die Miete gleich. Hat ein Szenario hier Werte, ersetzen sie seine Zeile
  „Mietsteigerung p. a.“. Die Szenario-Tabelle zeigt die Mietentwicklung je Szenario in Worten.
- **Szenario-Matrix (IST/SOLL × Best/Base/Worst):** Best = optimistisch, Base = Basis, Worst = vorsichtig. Die
  Matrix rechnet jedes Szenario zweimal: mit der **IST-Miete** (heute gezahlt) und mit der **SOLL-Miete** (deine Ziel-
  oder Marktmiete je Wohnung, eine Annahme). Bei SOLL zählen auch leere Wohnungen mit ihrer Zielmiete. Hat eine
  Wohnung keine SOLL-Miete, bleibt ihr IST-Stand – das steht als Hinweis darunter. Ist gar keine SOLL-Miete erfasst,
  zeigt die Matrix nur IST (sonst wäre SOLL = IST irreführend).
- **Langfristig:** Für jedes Szenario rechnet das Tool dieselbe Prognose und denselben Verkauf wie in der Analyse.
  Die Tabelle zeigt nach 5, 10, 15, 20 und 30 Jahren den kumulierten Cashflow nach Steuern, Restschuld, Wert,
  **Equity** (Wert − Restschuld, ohne Verkauf), das **Vermögen bei Verkauf** (Nettoerlös + kumulierter Cashflow −
  Eigenkapital), den **DSCR** und den IRR. Der DSCR (NOI ÷ Zins und Tilgung) gilt für das jeweilige Jahr – nach
  der Zinsbindung also mit Anschlusszins und Anschlusstilgung. Liegt er unter dem Ziel, steht es dabei, z. B.
  „0,95 (unter 1,20)“; ist der Kredit abbezahlt, steht „schuldenfrei“. Die Kurve zeigt das Vermögen bei Verkauf in
  jedem Jahr. Das sind Modellrechnungen mit Annahmen: Ein gutes Szenario ist keine Renditezusage. Der Bericht
  (*Analyse → Export*) enthält die Szenarien mit deinen eigenen Werten, dazu Equity, DSCR und IRR nach 10 Jahren.
- **Entwicklung über die Jahre** (unter der Szenario-Matrix): Wähle oben den **Zeitraum** – 10, 20 oder 30 Jahre.
  Die drei Szenarien heißen hier **Konservativ** (= vorsichtig), **Realistisch** (= Basis) und **Optimistisch**.
  - **Jahr 1 = IST**, ab Jahr 2 **Prognose**: Die Diagramme hinterlegen den Prognosebereich grau und beschriften ihn
    „Prognose (Annahmen)“; in der Tabelle steht in der Spalte *Art* „IST (Jahr 1)“ oder „Prognose“.
  - **Karten je Szenario:** **Cashflow im letzten Jahr des Zeitraums** (bei 20 Jahren also Jahr 20; € je Monat, vor
    Steuern – grün mit Pfeil nach oben, wenn positiv, rot mit Pfeil nach unten, wenn negativ), darunter Jahr 1 (heute)
    zum Vergleich und der Wert nach Steuern, **Vermögenszuwachs** nach dem Zeitraum und **ab wann der Cashflow positiv
    ist** – vor und nach Steuern, z. B. „ab Jahr 7“, „ab Jahr 4, dauerhaft ab Jahr 9“ oder „nicht im gewählten
    Zeitraum“. Setzt ein Szenario einen **Reparaturpuffer** an, steht der Betrag in der Karte (z. B. „50 €/m² × 62 m²
    = 3.100 € einmalig, mitfinanziert“).
  - **Warum ist Konservativ so viel schlechter?** Es rechnet mit weniger Miete, mehr Mietausfall, höherem Zins und
    **Anschlusszins** (Standard +2 Prozentpunkte, also 9 % statt 7 % nach der Zinsbindung) sowie einem
    **Reparaturpuffer je m²**, der bei „Renovierung mitfinanzieren“ das Darlehen erhöht. Ist die **Wohnfläche falsch**
    (z. B. die Fläche der ganzen Wohnanlage statt der Wohnung), wird daraus ein riesiger Kredit – dann kann ein Objekt
    für 100.000 € einen kumulierten Cashflow von −500.000 € zeigen. Das Tool warnt jetzt, wenn der Reparaturpuffer
    mehr als 25 % des Kaufpreises ausmacht, wenn eine Wohnung über 400 m² hat oder der Kaufpreis unter 150 €/m²
    liegt (`config/defaults.json → flaeche_plausibel`). Dann Wohnfläche unter *Einheiten* prüfen oder unter
    *Szenario-Annahmen bearbeiten* „Reparatur einmalig €/m²“ ändern.
  - **Szenarien im Vergleich:** Tabelle mit Cashflow Jahr 1 und im letzten Jahr, kumuliertem Cashflow, Tilgung,
    Restschuld, Immobilienwert, aufgebautem Eigenkapital und Vermögenszuwachs. Darunter je Kennzahl ein Diagramm mit
    einer Linie je Szenario (Konservativ gepunktet, Realistisch durchgezogen, Optimistisch gestrichelt).
  - **Je Szenario im Detail** (Reiter): Mieteinnahmen mit Mieterhöhungen, laufende Kosten mit Kostensteigerung und
    Kreditrate · jährlicher Cashflow (Balken grün = positiv, rot = negativ) · kumulierter Cashflow · Restschuld und
    bisher getilgt · Zins- und Tilgungsanteil der Rate · **Restschuld je Darlehen** (Haupt- und weiteres Darlehen
    gestapelt) · **kumulierter Zinsaufwand** (alle bis dahin gezahlten Zinsen – was der Kredit insgesamt kostet) ·
    Immobilienwert, Restschuld und aufgebautes Eigenkapital.
    Fahre über ein Diagramm (am Handy: antippen), dann zeigt es die Werte des Jahres. **Zahlen hinter den
    Diagrammen** klappt die Tabelle mit genau diesen Werten auf.
  - **Laufender Cashflow und Vermögensaufbau sind getrennt:** Cashflow ist das Geld, das monatlich übrig bleibt oder
    zugeschossen werden muss. Vermögensaufbau entsteht durch **Tilgung** (die Restschuld sinkt) und
    **Wertsteigerung** (eine Annahme). **Vermögenszuwachs** = aufgebautes Eigenkapital (Wert − Restschuld) +
    kumulierter Cashflow nach Steuern − eingesetztes Eigenkapital – ohne Verkaufskosten und Steuern beim Verkauf
    (die stehen unter *Langfristig*).
  - **Laufende Kosten** = Mietausfall + nicht umlagefähiges Hausgeld (inkl. WEG-Rücklage) + Verwaltung +
    Leerstandskosten + sonstige Kosten + eigene Rücklage + Maßnahmen − Einsparungen. Miete − laufende Kosten −
    Kreditrate = Cashflow vor Steuern, in jedem Jahr.
  - **Annahmen ändern:** Unter *Szenario-Annahmen bearbeiten* stellst du je Szenario Mietsteigerung, Leerstand,
    Instandhaltung (eigene Rücklage), Wertsteigerung und – neu – **Kostensteigerung p. a.** ein. Leere Zelle = deine
    aktuelle Annahme. Änderungen wirken **sofort** auf Karten, Tabelle und Diagramme, auch ohne *Szenarien speichern*;
    gespeichert wird erst mit dem Knopf.
  - **Tilgung stoppt:** Bleibt nach der Zinsbindung die bisherige Rate gleich und ist der Anschlusszins so hoch, dass
    die Rate nur noch die Zinsen deckt, sinkt die Restschuld nicht mehr. Das Tool meldet dann „Ab Jahr … deckt die
    Kreditrate nur noch die Zinsen“ – kein Darstellungsfehler, sondern ein Finanzierungsrisiko. Abhilfe: höhere
    Anschlusstilgung, Sondertilgung oder Rate neu berechnen lassen (Häkchen *Rate nach Zinsbindung beibehalten* unter *Finanzierung* entfernen).
- **Stresstest:** eigene Regler für Mietänderung, Leerstand, einmalige Reparatur und Anschlusszins.
  Der Regler **Anschlusszins %** ist der tatsächliche Zins nach der Zinsbindung und startet bei deinem Wert aus
  den Eingaben oben (z. B. 4,5). Weicht er ab, steht unter dem Ergebnis „Anschlusszins … statt …“.
- **Maximaler Kaufpreis:** verfügbares Eigenkapital und Sollzins eingeben, dann die Kriterien wählen: Mindest-Cashflow
  (€ je Monat vor Steuern), Mindest-Nettomietrendite (%) und „Eigenkapital deckt die Nebenkosten“. Jedes Kriterium
  ergibt einen höchsten Preis; der Maximalpreis ist der kleinste davon. Die Tabelle zeigt, welches Kriterium den Preis
  begrenzt. Ist ein Kriterium bei keinem Preis erreichbar (z. B. die Miete deckt nicht einmal das Hausgeld), steht dort
  „nicht erreichbar“ und das Tool sagt, dass die Kriterien nicht gleichzeitig erfüllbar sind – es erfindet keinen Preis.
  Miete, Kosten und Tilgung kommen aus den Eingaben oben.

## Objektakte und Kaufprozess

Alles zu einem Objekt an einer Stelle. Der Kaufprozess hat diese Schritte:

**Neu → Vorauswahl → Besichtigung → Prüfung → Angebot → Finanzierung → Notartermin → Gekauft**
(außerdem *Bestand* für gekaufte, verwaltete Objekte und *Abgelehnt*).

- **Nächster Schritt – was die Rechnung am stärksten verändert:** Das Tool rechnet jede offene Angabe (fehlt,
  angenommen, widersprüchlich) einmal mit dem unteren und einmal mit dem oberen Wert einer üblichen Bandbreite durch
  und zeigt die drei mit der größten Wirkung auf den Cashflow zuerst – z. B. „Hausgeld: … um bis zu 220 € im
  Monat“. Es gibt dafür keine neuen Formeln, nur den normalen Rechenkern mit anderen Eingaben. **Reihenfolge:**
  zuerst, was das Rechnen blockiert, dann die größte Euro-Wirkung – so klärst du zuerst, was die Kaufentscheidung am
  meisten verschiebt. Der Betrag („bis zu 99 €“) ist **nicht** der Wert der Angabe, sondern wie stark sich der
  Cashflow im Monat ändern kann. Belege aus hochgeladenen Unterlagen zählen mit; nach einem Update einmal
  *Unterlagen neu auswerten* drücken.

  | Zeichen | Bedeutung |
  |---|---|
  | rotes Sperrzeichen | blockiert – ohne diese Angabe rechnet das Tool gar nicht (Kaufpreis, Bundesland, Provision, Mieten) |
  | Geldschein | ändert den Cashflow vor Steuern um mindestens 5 € im Monat |
  | Beleg | ändert nur die Steuer (z. B. Baujahr → AfA-Satz) |
  | Lupe | wichtig für Risiko und Bewertung, aber ohne Wirkung auf den Cashflow (z. B. Adresse, Energieklasse) |

  Bandbreiten: Provision 0 bis 7,14 %, Mieten ±10 %, nicht umlagefähiges Hausgeld 40 bis 150 € je Wohnung,
  WEG-Zuführung 0 bis 100 % des nicht umlagefähigen Hausgelds, Baujahr 1920/2000/2024. Angaben unter 5 € im Monat
  stehen nur in *Alle offenen Angaben*. Einstellungen: `config/defaults.json → naechster_schritt`.
- **Statusleiste:** ✓ erledigt, ● aktuell, ○ offen. **Weiter** setzt den nächsten Schritt und legt dessen
  Standardaufgaben an; **Zurück** oder **Status direkt setzen** korrigiert.
- **Tabelle Kaufprozess:** je Schritt Verantwortliche (vorbelegt, z. B. Finanzierung → Bank), Frist und offene
  Punkte. Fristen erscheinen im Dashboard unter *Termine & Fristen*. Leere Zellen zeigen „–“.
- **Favorit, Zustand, Objektart:** Zustand (gut/mittel/renovierungsbedürftig) fließt in Filter und Bewertung ein.
  Objektart „unbekannt“ = aus den Daten ableiten (Hausgeld/WEG-Angaben → Eigentumswohnung).
- **Reiter:** Aufgaben (abhaken, neue anlegen), Kontakte (Makler, Verwaltung, Bank, Notar … – nur lokal, es wird nie
  etwas verschickt), Notizen, Unterlagen (Pflichtliste vorhanden/fehlt plus Hochladen), Preisverlauf (automatisch bei jeder
  Preisänderung, zusätzlich von Hand), Checklisten.
- Ältere Phasennamen werden automatisch übersetzt: Suche/Eingang → Neu, Vorprüfung → Vorauswahl, Unterlagen
  angefragt → Prüfung, Angebot abgegeben/Verhandlung → Angebot, Übergabe → Gekauft. Die Datenbank bleibt dabei
  unverändert.

## Vergleich mit Gewichtung

Bis zu **4 Objekte** nebeneinander, alle mit denselben aktuellen Annahmen gerechnet.

- **Finanzierung im Vergleich:** Gesamtkapitalbedarf, Eigenkapital, Darlehen, Zins und Tilgung, Rate, Restschuld und
  Zinsen bis Ende der Zinsbindung sowie der IRR auf das Eigenkapital („nicht definiert“ bei Vollfinanzierung ohne
  Eigenkapital). So siehst du, wie unterschiedlich viel Kapital und Zinsen die Objekte binden.

- **Gewichtete Bewertung** (Regler, Standard 40/25/15/20): Wirtschaftlichkeit (Bruttorendite, Cashflow, DSCR), Lage
  (Standortbewertung), Zustand (Objektakte + Energieklasse), Risiken (Durchschnitt der Punkte aus *Stärken &
  Risiken*: Stärke 100, neutral 60, Risiko 0 – ohne Rendite/Finanzierung, die schon in der Wirtschaftlichkeit
  steckt). Intern je Kriterium 0–100 Punkte, Gesamt = gewichteter Durchschnitt.
- **Stufen statt Scheingenauigkeit:** Die Tabelle zeigt je Kriterium nur **gut** (ab 70 Punkten), **mittel** (ab 40)
  oder **schwach** – ein Unterschied von 63 zu 61 Punkten sagt nichts. Die Punkte stehen aufgeklappt unter
  *Wie die Stufen entstehen*.
- **Gleichauf:** Liegen die beiden besten Objekte weniger als 5 Punkte auseinander, steht „liegen praktisch
  gleichauf“ statt eines Siegers.
- **Stabilität:** Das Tool verschiebt jedes Gewicht testweise um 10 Prozentpunkte nach oben und unten. Ändert sich
  dabei, wer vorn liegt oder die Reihenfolge dahinter, erscheint eine Warnung mit dem Grund (z. B. „Lage +10: B läge
  vorn statt A“). Dann hängt das Ergebnis an deiner Gewichtung – lieber die Einzelwerte vergleichen.
- **Datenvollständigkeit** steht getrennt daneben: Kriterien ohne Daten zählen nicht mit („fehlt“) – ein Objekt mit
  Lücken kann dadurch besser aussehen. Erst Lücken schließen, dann entscheiden.
- **Datenlage** je Feld: ✓ belegt · ~ angenommen/geschätzt · ✗ fehlt · ! widersprüchlich.
- **Tabelle oben:** Der beste Wert je Zeile ist hinterlegt (z. B. niedrigster Kaufpreis, höchste Rendite) – nur wenn sich
  die Werte unterscheiden und mindestens zwei bekannt sind. Fehlende Werte zählen nie als bester Wert. Wie ein Objekt
  gegen *deine* Ziele abschneidet (Ampel), steht in der Analyse.
- Stufen, Gewichte, Gleichauf-Abstand und Testschritt: `config/defaults.json → cockpit.bewertung`.

## Fokus-Modus (Seiten ausblenden)

Zu viele Seiten? Unter **Einstellungen → Fokus-Modus** Seiten auswählen, die du gerade nicht brauchst. Sie
verschwinden aus dem Umschalter ihres Bereichs (bzw. aus der Navigation, wenn der Bereich nur diese Seite hat),
bleiben aber über Links und Knöpfe anderer Seiten erreichbar – es wird nichts gelöscht, und du kannst sie jederzeit
wieder einblenden. Dashboard, Einstellungen und Hilfe bleiben immer sichtbar. Sind alle Seiten eines Bereichs
ausgeblendet, verschwindet der ganze Bereich aus der Navigation.

- **Seitenaufrufe:** Darunter zeigt eine Tabelle, wie oft du welche Seite geöffnet hast (gezählt wird nur der
  Wechsel auf eine Seite, nicht jeder Klick darauf). Der Zähler liegt nur in deiner lokalen Datenbank und verlässt
  den PC nie. Ab 30 Aufrufen insgesamt nennt das Tool Seiten, die du nie geöffnet hast, als Kandidaten zum
  Ausblenden. **Zähler zurücksetzen** beginnt neu.
- Wozu: Nach einigen Wochen zeigt der Zähler, welche Seiten sich zusammenlegen lassen – entschieden wird nach
  echter Nutzung, nicht nach Gefühl.

## Geschwindigkeit

Dashboard, Vergleich und Schnellcheck rechnen ein Objekt nur neu, wenn sich seine Daten, deine Annahmen, dein
Steuerprofil oder die Rechenregeln geändert haben; sonst nehmen sie das gespeicherte Ergebnis aus dem
Zwischenspeicher (nur im Arbeitsspeicher, nach einem Neustart leer). Die Zahlen sind dieselben wie ohne Zwischenspeicher.

## Beispieldaten

Zum Ausprobieren gibt es fünf **fiktive** Objekte (Leipzig, Chemnitz, Magdeburg, Dortmund, Halle) mit Aufgaben,
Fristen, erfundenen Kontakten (example.org) und einem Preisverlauf. Ihre Namen beginnen mit **„BEISPIEL –“**, die
Objektakte zeigt einen gelben Hinweis. Laden im leeren Dashboard oder unter *Einstellungen → Beispieldaten*; dort
lassen sie sich mit einem Klick wieder entfernen (nur die Beispielobjekte).

## Was eine externe Anbindung braucht

| Funktion | Anbindung | Ohne Anbindung |
|---|---|---|
| Inseratslink einlesen | öffentliche Webseite, wenn das Portal den Abruf zulässt | Text oder PDF einfügen |
| Neue Inserate automatisch finden | keine – Portale bieten keine freie Schnittstelle | Suchprofil + Schnellcheck je Inserat |
| KI-Auslese automatisch | eigener Anthropic-API-Schlüssel (kostenpflichtig) | kostenlos über claude.ai kopieren/einfügen |
| Standort, Mikrolage, Zensus | OpenStreetMap/Overpass, Zensus-Atlas (frei) | manuelle Standortbewertung |
| Regionalstatistik | kostenloses Konto bei regionalstatistik.de | Werte manuell eintragen |
| Termine/Kalender, E-Mail | nicht angebunden | Fristen in der Objektakte, Anfragetexte zum Kopieren |

Die Tabelle steht auch unter *Einstellungen → Externe Anbindungen*.

## Standardannahmen (alle änderbar)

**Mietsteigerung und Kostensteigerung (jährlich)** änderst du direkt am Verlauf in *Analyse → Übersicht* („Wie
verändert sich das über die Jahre?“); die Seitenleiste zeigt sie dann nur an. **Wertsteigerung** und die Art der
Mietsteigerung stellst du links unter *Annahmen (live) → Prognose* ein:

- *jährlich*: fester Satz pro Jahr (Standard 1,5 %);
- *in Stufen*: z. B. „alle 3 Jahre“ und „Erhöhung je Stufe 10 %“ – die Miete steigt dann in Jahr 4, 7, 10 … um 10 %.
- *selbst festlegen*: In einer kleinen Tabelle trägst du jede Erhöhung einzeln ein (**Ab Jahr**, **Plus %**), z. B.
  Ab Jahr 4 / 5 und Ab Jahr 10 / 10. Jahr 1 ist die heutige Miete, dazwischen bleibt sie gleich; halb ausgefüllte
  Zeilen zählen nicht. Darunter steht der Pfad in Worten. Je Szenario geht das unter *Investmentrechner → Szenario-Annahmen
  bearbeiten → Mietentwicklung je Szenario*.
- Steigt die angenommene Miete in drei Jahren um mehr als die **Kappungsgrenze** (20 %, in Gebieten mit
  Kappungsgrenzenverordnung 15 % – einstellbar unter *Marktwert*), erscheint ein Hinweis: Bei bestehenden Verträgen
  ist das nur mit Staffel- oder Indexmiete oder bei Neuvermietung erreichbar, und höchstens bis zur ortsüblichen
  Vergleichsmiete (§ 558 BGB).
- Die **Wertsteigerung** ist ein fester Satz pro Jahr auf Kaufpreis plus Renovierung (Standard 1 %). Darunter
  steht zum Vergleich, wie sich die Preise für Eigentumswohnungen im **Kreistyp** des Objekts in den letzten 5 und
  10 Jahren entwickelt haben; unter *Lage* kannst du den vorsichtigen Vorschlag mit einem Klick übernehmen (siehe
  *Wertentwicklung im Kreistyp*). Was das Objekt heute wert ist, zeigt *Entscheidung → Marktwert* (Vergleichs-,
  Ertrags-, Sachwert, DCF aus deinen regionalen Angaben und dem Bodenrichtwert).
- Die Regler unter *Annahmen (live)* gelten für die aktuelle Seite. Damit ein Wert auf allen Seiten gilt, klicke
  *Annahmen als Standard für diese Sitzung übernehmen*.

| Annahme | Standard |
|---|---|
| Sollzins | 4,5 % |
| Finanzierungsmodus | Bank finanziert den Kaufpreis – Nebenkosten aus Eigenkapital |
| Anfangstilgung | 1,5 % |
| Zinsbindung | 10 Jahre |
| Anschlusszins (Stress) | 7 % |
| Mietausfallreserve | 3 % der IST-Kaltmiete |
| Private Instandhaltungsrücklage | 1 % des Kaufpreises pro Jahr |
| Mietverwaltung | 35 € je Wohnung und Monat |
| Hausgeld nicht umlagefähig, falls unbekannt | 60 € je Wohnung und Monat (inkl. WEG-Rücklage) |
| Notar und Grundbuch | 2 % des Kaufpreises: Notar inkl. Grundschuld 1,5 %, Grundbuchamt 0,5 % (einzeln änderbar) |
| Gebäudeanteil für AfA | 80 % |
| Grenzsteuersatz (vereinfacht) | 38,5 % |
| Jahresbrutto im Steuerprofil | 68.666 € (Einstellungen) |
| Zielrendite brutto | mindestens 9 %, bevorzugt 10 % |
| DSCR | mindestens 1,20 |

**Finanzierung – Finanzierungsmodus:** Unter *Finanzierung* wählst du bei **Eigenkapital festlegen über**, wie viel
eigenes Geld in den Kauf geht:

| Finanzierungsmodus | Erwerbseigenkapital | Darlehen |
|---|---|---|
| Bank finanziert den Kaufpreis – Nebenkosten aus Eigenkapital (**Standard für neue Analysen**) | Erwerbsnebenkosten (Grunderwerbsteuer, Notar, Grundbuch, Makler, weitere) | Kaufpreis (+ Renovierung, wenn mitfinanziert) |
| Vollfinanzierung – auch die Nebenkosten finanziert | 0 € | Kaufpreis + alle tatsächlichen Nebenkosten („110 %“, ohne pauschale 10 %) |
| Eigenkapital selbst festlegen | dein Betrag | Erwerbskosten − dein Betrag |

- Einmalige Finanzierungskosten (Bankgebühren, Bereitstellungszinsen) und eine nicht mitfinanzierte Renovierung kommen
  immer zum Eigenkapitalbedarf dazu.
- Alle Bereiche – Kennzahlen, Prognose, Exit/IRR, Szenarien, Bericht, Export – rechnen mit demselben Wert aus einer
  Rechenstelle.
- **Ältere gespeicherte Analysen** (vor Modell-Version 1.20.0) behalten ihr damals festes Eigenkapital und damit ihre
  Zahlen („Eigenkapital selbst festlegen“). Wer sie auf den neuen Standard umstellen möchte, wählt den Modus neu.
- Der **Investmentrechner** und der **Maximale Kaufpreis** rechnen immer mit dem dort eingegebenen Eigenkapital; die
  Eingabe ist mit dem Wert laut Modus vorbelegt.
- Ob deine Bank so finanziert, hängt von Bonität und Beleihungswert ab – mit dem Bankangebot abgleichen.

### Finanzierungskosten: Bankgebühren, Bereitstellungszinsen, Zinsen über die Laufzeit

In der Seitenleiste unter **Finanzierung**:

- **Bankgebühren € (einmalig):** Schätzgebühr, Wertgutachten, Teilauszahlungszuschläge. Bearbeitungsgebühren
  sind bei Verbraucherdarlehen unzulässig (BGH 2014) – nicht zahlen, wenn die Bank sie verlangt.
- **Auszahlung des Darlehens nach Monaten:** Bei einer Bestandsimmobilie meist 0. Zahlt die Bank später aus als
  nach den **bereitstellungsfreien Monaten** (Standard 3), fallen **Bereitstellungszinsen** an: Darlehen ×
  Satz je Monat (Standard 0,25 %) × Monate darüber. Vereinfacht auf den vollen Betrag – bei Teilauszahlungen
  ist es weniger.

Beides zahlst du aus **eigenen Mitteln** (Banken finanzieren es in der Regel nicht). Es erhöht das eingesetzte
Eigenkapital und den **Gesamtkapitalbedarf** (Erwerbskosten + Renovierung + Finanzierungskosten) und mindert im
ersten Jahr das Steuerergebnis (Werbungskosten). Unter *Analyse → Finanzierung* stehen außerdem die **Zinsen bis
Ende der Zinsbindung** und die **Zinsen bis zur Volltilgung** (mit Anschlusszins, höchstens 60 Jahre).

Notar und Grundbuch teilt das Tool nach `config/defaults.json → erwerb.notar_anteil` auf (75 % Notar, 25 %
Grundbuchamt). Mit den Reglern **Notar %** und **Grundbuchamt %** unter *Kosten & Rücklagen* setzt du eigene
Sätze, zum Beispiel aus der Kostenschätzung des Notars.

### Tilgung frei wählen

In der Seitenleiste unter *Finanzierung → Tilgung festlegen über*:
- **Anfangstilgung in % p.a.** – klassisch, z. B. 1,5 %.
- **Wunschrate € je Monat** – das Tool rechnet die Tilgung aus der Rate zurück. Deckt die Rate nicht einmal die
  Zinsen, warnt es.
- **schuldenfrei in n Jahren** – Annuität, die bei gleichem Zins in n Jahren vollständig tilgt. Nach der
  Zinsbindung gilt der Anschlusszins (wahlweise gleiche Rate oder neue Tilgung).

### Ist mein Zins marktüblich? (Bundesbank)

Unter **Analyse → Finanzierung** steht der Block **„Marktvergleich Bauzinsen (Bundesbank)“**. Das Tool holt die
monatlichen **Effektivzinsen der Banken für neue Wohnungsbaukredite** an private Haushalte von der Deutschen
Bundesbank (kostenlos, keine Anmeldung) und stellt deinen Sollzins daneben – passend zu deiner Zinsbindung:

| Deine Zinsbindung | Vergleichsreihe |
|---|---|
| bis 1 Jahr | variabel oder bis 1 Jahr |
| über 1 bis 5 Jahre | über 1 bis 5 Jahre |
| über 5 bis 10 Jahre | über 5 bis 10 Jahre |
| über 10 Jahre | über 10 Jahre |

- Liegt dein Zins mehr als **0,5 Prozentpunkte** darüber, steht dort „deutlich über dem Durchschnitt – Konditionen
  vergleichen“; liegt er so weit darunter, fragt das Tool, ob der Zins schon fest zugesagt ist.
- Daneben: Veränderung zum Vorjahresmonat und unter *Alle Zinsbindungen* die übrigen Reihen.
- **Einordnung:** Es sind *Effektivzinsen* (mit Nebenkosten) und *Durchschnitte* aller privaten Haushalte, meist
  Eigennutzer. Für Kapitalanleger liegt ein Angebot oft etwas höher. Ein Vergleichsmaßstab, kein Angebot.
- Die Werte werden gespeichert und nach 7 Tagen erneuert; „Aktualisieren“ holt sie sofort. Ist die Bundesbank
  nicht erreichbar, siehst du den zuletzt gespeicherten Stand mit Hinweis – ohne gespeicherten Stand gibt es keinen
  Vergleich (das Tool schätzt nichts). Ist der automatische Abgleich in den Einstellungen aus, wird erst auf Knopfdruck
  abgerufen.

### Zins, Tilgung und Sondertilgung je Jahr ändern

In der Seitenleiste unter *Finanzierung → Änderungen je Jahr* trägst du für **Darlehen 1 oder 2** ein, was sich ab
einem bestimmten Jahr ändert (wie im Blatt „Kennzahlen im Verlauf“ der immocation-Excel):

| Spalte | Wirkung ab Beginn des Jahres |
|---|---|
| Zins % | neuer Sollzins, die Rate bleibt gleich (mehr Zins = weniger Tilgung) |
| Tilgung % | neue Soll-Tilgung: Rate = Restschuld × (Zins + Tilgung) ÷ 12 |
| Sondertilgung € | einmalig am Jahresende, zusätzlich zur jährlichen Sondertilgung |

- Jahr 1 sind deine Ausgangswerte, Änderungen gelten **ab Jahr 2**. Leere Felder bleiben unverändert, Zeilen ohne
  Jahr oder ohne Änderung werden ignoriert.
- Eine Änderung im ersten Jahr nach der Zinsbindung hat Vorrang vor dem Anschlusszins.
- Wirkt auf Prognose, Tilgungsplan, Restschuld nach Zinsbindung und Risikosimulation.
- **So zählt eine Sondertilgung:** Sie ist freiwillig und kommt aus deinem eigenen Geld. Deshalb gehört sie **nicht**
  zur Kreditrate und nicht zum laufenden Cashflow (Monat und Jahr zeigen überall denselben Wert). Sie senkt die
  Restschuld und steht bei der **Tilgung** (Vermögensaufbau; in der Zahlentabelle als *davon Sondertilgung*). Im
  **kumulierten Cashflow**, im **IRR**, im Vermögen bei Verkauf und im ETF-Vergleich wird sie als Auszahlung
  abgezogen – sonst sähe die Rendite besser aus, ohne dass du mehr verdienst.

### Zweites Darlehen (z. B. KfW)

Unter *Finanzierung → Zweites Darlehen* trägst du Betrag, Zins und Tilgung ein. Das zweite Darlehen **ersetzt einen
Teil des Hauptdarlehens**: Hauptdarlehen = Finanzierungsbedarf − zweites Darlehen. Eigenkapital und
Gesamtkapitalbedarf bleiben gleich, die Rate ändert sich nur durch den anderen Zins und die andere Tilgung. Ist das
zweite Darlehen höher als der Finanzierungsbedarf, wird das Hauptdarlehen 0 und ein Hinweis erscheint.

### Eigene Instandhaltungsrücklage: % vom Kaufpreis oder € je m²

Unter *Kosten & Rücklagen* wählst du, ob die eigene Rücklage als **% vom Kaufpreis** (Standard) oder als **€ je m²
Wohnfläche und Jahr** angesetzt wird. Ist die Wohnfläche unbekannt, rechnet das Tool vorläufig mit der Quote vom
Kaufpreis und warnt.

Darunter steht eine **Empfehlung** nach der Peters'schen Formel (vereinfacht wie in der immocation-Excel):
Gebäudewert (Gebäudeanteil × Kaufpreis) × 1,5 ÷ 80 pro Jahr, abzüglich der WEG-Zuführung, die schon im Hausgeld
steckt, je m² Wohnfläche – nie unter 0. Die Empfehlung ist nur ein Richtwert; gerechnet wird mit deinem Wert.
Faktoren: `config/defaults.json → ruecklage`.

## Grunderwerbsteuer (Modellstand, vor Nutzung amtlich prüfen)

| Bundesland | Satz |
|---|---:|
| Baden-Württemberg | 5 % |
| Bayern | 3,5 % |
| Berlin | 6 % |
| Brandenburg | 6,5 % |
| Bremen | 5,5 % |
| Hamburg | 5,5 % |
| Hessen | 6 % |
| Mecklenburg-Vorpommern | 6 % |
| Niedersachsen | 5 % |
| Nordrhein-Westfalen | 6,5 % |
| Rheinland-Pfalz | 5 % |
| Saarland | 6,5 % |
| Sachsen | 5,5 % |
| Sachsen-Anhalt | 5 % |
| Schleswig-Holstein | 6,5 % |
| Thüringen | 5 % |

Die Sätze werden mit dem Parameter-Stand gepflegt (Einstellungen → Parameter-Stand; die App warnt, wenn er zu alt ist).
**„Bundesland (Grunderwerbsteuer) … kritisch“ unter *Nächster Schritt*** heißt nicht, dass der Satz falsch ist,
sondern dass das **Bundesland nur aus der PLZ abgeleitet** wurde (PLZ-Gebiete folgen nicht genau den Landesgrenzen).
Es gilt als belegt, wenn der Ort laut amtlicher Gemeindeliste (Anlage zur Wohngeldverordnung) nur in diesem Land
liegt, wenn du unter *Objekt erfassen → Lage* den Haken **Bundesland geprüft** setzt oder ein anderes Land wählst.

## Bank-Sicht & Finanzierbarkeit

Unter **Analyse → Finanzierung** (unten) siehst du das Objekt so, wie eine Bank grob rechnet – als
Modellrechnung, **keine Kreditzusage**:

| Kennzahl | Bedeutung |
|---|---|
| LTV | Darlehen ÷ Marktwert (ohne eigene Angabe: Kaufpreis als Näherung) |
| Beleihungsauslauf | Darlehen ÷ Beleihungswert, z. B. 111.000 € ÷ 80.000 € = 138,75 % |
| Beleihungswert | Angabe der Bank – sonst Schätzung: das Kleinere aus Marktwert minus 15 % Sicherheitsabschlag und einem Ertragswert (Jahreskaltmiete × 75 % ÷ 5 %) |
| Blankoanteil | Darlehensteil über dem Beleihungswert – ohne Sicherheit, kostet meist Zinsaufschlag |
| Miete im Bankansatz | Banken rechnen Mieten nur zu 75 % in die Haushaltsrechnung ein |
| Haushalt nach Kauf | Überschuss laut Seite *Bankgespräch* + Miete im Bankansatz − Rate − Hausgeld − Verwaltung |

Ampel Beleihungsauslauf (Zeichen an der Kennzahl): grün bis 80 % · gelb bis 100 % · rot darüber. Vollfinanzierungen inklusive Nebenkosten liegen
fast immer über 100 % – dann rechnen Banken mit Zinsaufschlag oder verlangen Eigenkapital. Marktwert und
Beleihungswert der Bank kannst du eintragen; sie werden je Objekt gespeichert. Die Faustwerte stehen in
`config/defaults.json → bank`.

### Haushalt & Vermögen (Seite *Bankgespräch*)

Haushaltsrechnung und Vermögensaufstellung trägst du als Tabellen ein, nur lokal gespeichert:

| Spalte / Feld | Wofür |
|---|---|
| Stichtag | Datum, zu dem die Beträge gelten. Ohne Stichtag oder wenn er älter als 90 Tage ist, erscheint ein Hinweis – Banken verlangen eine aktuelle, datierte Aufstellung. |
| Betrag € | Monatsbetrag (Haushalt) bzw. aktueller Wert (Vermögen, Verbindlichkeiten) |
| Kommentar | z. B. Bank, Vertrag, Fälligkeit – hilft im Gespräch und beim Nachweis |
| verpfändet (nur Vermögen) | Position dient schon als Sicherheit, z. B. Grundschuld auf der eigenen Wohnung oder ein abgetretenes Depot |

**davon frei (nicht verpfändet)** = Vermögen ohne die verpfändeten Positionen; nur das kann eine Bank als zusätzliche
Sicherheit ansetzen. Die Investitionsübersicht für die Bank nennt Nettovermögen, freies Vermögen und Stichtag.
Ein blasses **„None“** in einer Zelle heißt: noch nichts eingetragen. Leere Zellen zählen nicht als 0. Ist ein ganzer
Block leer, steht bei der Summe „–“ statt 0 €.
Die Altersgrenze steht in `config/defaults.json → bank.vermoegen_max_alter_tage`.

## Sanierungsfahrplan (was kommt in 30 Jahren?)

Unter **Analyse → Sanierungsfahrplan** plant das Tool die großen Bauteile über 30 Jahre:

| Schritt | So wird gerechnet |
|---|---|
| Fälligkeit | letzte Erneuerung (sonst Baujahr) + Lebensdauer; Zustand „schlecht“ → spätestens in 2 Jahren, „gut“ → frühestens in 5 Jahren; Überfälliges im nächsten Jahr |
| Kosten | deine Angabe (z. B. Angebot) – sonst Faustwert je m² × Wohnfläche deines Objekts; steigen jährlich mit der Kostensteigerung |
| Gemeinschaftseigentum (Dach, Fassade, Fenster, Heizung, Leitungen, Elektrik) | zuerst aus der anteiligen WEG-Rücklage, der Rest ist **Sonderumlage** |
| Sondereigentum (Bäder, Innenausbau) | zuerst aus deiner privaten Rücklage, der Rest sind **Eigenmittel** |

| Bauteil | Faustwert je m² Wohnfläche |
|---|---|
| Dach | 60–130 € |
| Fassade/Dämmung | 120–250 € |
| Fenster | 70–140 € |
| Heizung | 50–120 € |
| Wasser-/Abwasserleitungen | 60–130 € |
| Elektrik | 40–90 € |
| Bäder | 120–250 € |
| Innenausbau (Böden, Türen) | 60–140 € |

- **Keine Doppelbelastung:** WEG-Zuführung und private Rücklage stecken schon im laufenden Cashflow. Zusätzlich
  zählen nur Sonderumlagen und Eigenmittel.
- Ist der Stand der WEG-Rücklage unbekannt, rechnet das Tool vorsichtig mit 0 € und sagt das dazu.
- Ohne Baujahr und ohne letzte Erneuerung ist ein Bauteil „nicht planbar“.
- Das Register (Erneuerung, Zustand, Kosten mit Quelle) speicherst du je Objekt. Die Faustwerte stehen in
  `config/defaults.json → sanierung`, die Lebensdauern unter `risiko.komponenten_zyklus_jahre`.

## Maßnahmenplan (was willst du selbst sanieren oder modernisieren?)

Der Sanierungsfahrplan zeigt, was **fällig wird**. Im **Maßnahmenplan** (*Analyse → Technik & WEG →
Maßnahmenplan*) trägst du ein, was du **selbst planst**, z. B. neue Bäder, Fenster oder eine Wärmepumpe. Jede
Maßnahme fließt in die Prognose, den Cashflow, die Steuer und die Eigenkapitalrendite (IRR) ein.

| Feld | Bedeutung |
|---|---|
| Kosten € (heute) | deine Schätzung oder das Angebot, ohne Puffer. Leer = „fehlt“, nie still 0 € |
| Jahr | Prognosejahr, in dem du zahlst (1 = erstes Jahr). Bezahlt wird aus **Eigenmitteln** in diesem Jahr |
| Priorität | hoch, mittel oder niedrig – sortiert die Tabelle |
| Mehrmiete €/Monat | für das ganze Objekt, zu heutiger Miete; wirkt **ab dem Folgejahr** und steigt mit der Miete |
| Einsparung €/Jahr | nur was **bei dir** ankommt (z. B. weniger Wartung). Heizkosten spart meist der Mieter |
| Energie kWh/Jahr | nur zur Information |
| Steuerlich | „erhaltung“ = sofort abziehbar im Maßnahmenjahr; „herstellung“ = über die AfA, erhöht den Objektwert |

So rechnet das Tool:

- **Kostenpuffer:** 15 % auf jede Schätzung, einstellbar in der Seitenleiste unter *Kosten & Rücklagen*.
  Bis zum Maßnahmenjahr steigen die Kosten zusätzlich mit der Kostensteigerung der Prognose.
- **15-%-Grenze:** Liegt der Erhaltungsaufwand der ersten 3 Jahre samt sofortiger Renovierung über 15 % der
  Gebäude-Anschaffungskosten (netto), zählt er als *anschaffungsnahe Herstellungskosten* und läuft über die AfA
  (§ 6 Abs. 1 Nr. 1a EStG). Das Tool sagt das dazu.
- **Mietsteigerung:** Nach einer Modernisierung darfst du höchstens 8 % der Kosten pro Jahr umlegen (§ 559 BGB,
  dazu Kappungsgrenzen). Planst du mehr, warnt das Tool: Das geht nur über eine Mieterhöhung nach § 558 BGB oder
  bei Neuvermietung.
- **Rendite der Maßnahme** = (Mehrmiete × 12 + Einsparung) ÷ Kosten inkl. Puffer; **Amortisation** ist der
  Kehrwert in Jahren (statisch, ohne Steuer und Finanzierung).
- Die Kosten je Jahr stehen in *Finanzierung → Entwicklung über Jahre* in der Spalte **Maßnahmen** und im Bericht
  im Abschnitt *Maßnahmenplan*.
- Änderungen in der Tabelle wirken erst, wenn du auf **„Maßnahmenplan übernehmen und neu rechnen“** klickst.
- Vereinfachung: Die AfA auf Herstellungskosten zählt schon im Maßnahmenjahr voll. Alles sind Schätzungen –
  hol Angebote ein und klär die steuerliche Einordnung mit deiner Steuerberatung.

## Standortbewertung (Makro, Mikro, Zukunft)

Unter **Analyse → Lage** bewertet das Tool den Standort in drei Teilen, je 0–100 Punkte:

| Teil | Indikatoren (Gewicht) | Daten |
|---|---|---|
| Makrolage | Einwohnerentwicklung 5 Jahre (30), Arbeitslosenquote (25), Leerstandsquote (30), Marktliquidität (Wiederverkauf) (15) | Live-Abgleich, Regionalstatistik, Zensus 2022, KI-Recherche, eigene Angaben |
| Mikrolage | ÖPNV (Haltestelle, Bahnhof) (25), Versorgung (Supermarkt, Arzt, Apotheke, Krankenhaus) (20), Kita und Schule (15), Grün und Spielplatz (10), Störfaktoren (Spielhalle, Casino, Wettbüro, Rotlicht) (15), Lärm (20), Hochwasser/Starkregen (20), Mietniveau Umfeld vs. Region (Zensus) (20), Leerstand im Umfeld (Zensus) (15) | OpenStreetMap, Zensus 2022, eigene Angaben |
| Zukunft | Einwohnerentwicklung 10 Jahre (40), Bevölkerungsprognose (30), Neubau-Konkurrenz (30) | Live-Abgleich, Regionalstatistik, Kreistabelle aus PDF (BBSR-Prognose 2045), eigene Angaben |

- **Gesamt** = 40 % Makro + 40 % Mikro + 20 % Zukunft – nur wenn alle drei berechenbar sind.
- **Abdeckung:** Ein Teilscore entsteht nur, wenn mindestens 50 % des Gewichts mit Daten belegt sind. Fehlende
  Werte zählen nie als 0, sie stehen als „unbekannt“ in der Tabelle.
- **Kein Mikroscore ohne genaue Adresse:** Findet der Live-Abgleich keine Hausnummer (nur Straße oder Ort) und
  hast du keine Koordinaten eingetragen, gibt es keinen Mikroscore. Dann gelten die Umfeldzahlen für den
  Ortsmittelpunkt, nicht für dein Objekt. Bei älteren Abgleichen: „Jetzt aktualisieren“ klicken.
- **Quellen:** Jede Zeile zeigt Quelle und Stand. Reihenfolge: **eigene Angaben** vor der **Regionalstatistik**
  (Arbeitslosenquote, Neubau – amtlich, jährlich, je Kreis), vor dem **Zensus 2022** (Leerstand), vor der
  **KI-Recherche**. Zu Lärm, Hochwasser usw. trägst du die Quelle selbst ein (z. B. Hochwassergefahrenkarte des
  Landes, Lärmkarte, Wegweiser Kommune).
- **Zielgruppen:** aus den Wohnungsgrößen – bis 40 m² Singles, Studierende, Pendler; bis 65 m² Singles und Paare;
  bis 90 m² Paare, kleine Familien; darüber Familien. Mit genauer Adresse prüft das Tool, ob Kita/Schule bzw. ÖPNV
  in der Nähe sind.
- **Was im Umfeld gezählt wird (OpenStreetMap):**

  | Kategorie | Umkreis | Wirkung |
  |---|---|---|
  | Bus-/Tramhaltestelle, Bahnhof | 500 m / 2 km | ÖPNV |
  | Supermarkt/Discounter, Arzt, Apotheke | je 1 km | Versorgung |
  | Krankenhaus | 5 km | Versorgung (15 % Anteil) |
  | Kita, Schule | 1 km / 1,5 km | Kita und Schule |
  | Park, Spielplatz | 500 m | Grün und Spielplatz: 2 oder mehr = voll, 1 = 60 %, keiner = 20 % |
  | Spielhalle, Casino, Wettbüro, Bordell, Striplokal | 300 m | **Störfaktor (negativ):** keiner = voll, einer = 40 %, mehrere = 0; zusätzlich ein Risiko unter *Stärken & Risiken* |

  OpenStreetMap ist nicht vollständig – fehlt etwas, das du vor Ort siehst, zählt deine Besichtigung. Ältere Abgleiche
  ohne die neuen Kategorien zeigen dort „unbekannt“, bis du „Jetzt aktualisieren“ klickst (spätestens nach 30 Tagen
  automatisch).
- **Umfeld-Ersatzserver:** Antwortet der OpenStreetMap-Dienst (Overpass) nicht, fragt das Tool nacheinander die
  Ersatzserver aus `config/defaults.json → marktdaten.overpass_server`.
- Schwellen und Gewichte: `config/defaults.json → standort`.

### Zensus 2022: Miete und Leerstand rund um das Objekt (kostenlos, amtlich)

Das Statistische Bundesamt veröffentlicht zum Zensus 2022 die **durchschnittliche Nettokaltmiete je m²** und die
**Leerstandsquote** für jedes 100-m- und 1-km-Quadrat in Deutschland (Lizenz dl-de/by-2-0). Einmal unter
*Analyse → Lage* auf **Zensus-2022-Daten laden** klicken (rund 26 MB, danach offline). Dann zeigt das Tool:

| Angabe | Gebiet | fließt in |
|---|---|---|
| Miete €/m² Mikrolage | 100-m-Quadrate im Umkreis von 500 m, gewichtet mit der Zahl der Wohnungen | Mietniveau (Mikro), Mieten-Vergleich |
| Miete €/m² Region | 1-km-Quadrate im Umkreis von 10 km, gewichtet | Mietniveau (Mikro), Preisatlas-Karte |
| Leerstand Umfeld | 1-km-Quadrate im Umkreis von 1,5 km (einfacher Mittelwert) | Leerstand im Umfeld (Mikro) |
| Leerstand Region | 1-km-Quadrate im Umkreis von 10 km (einfacher Mittelwert) | Leerstandsquote (Makro) |

**Mietniveau:** Miete im Umkreis geteilt durch die Miete der Region. Ab 110 % gibt es volle Punkte, ab 100 % 80 %,
ab 92 % 60 %, ab 85 % 40 %, ab 75 % 20 %, darunter 0.

**Wichtig:** Das sind **Bestandsmieten vom 15.05.2022** (alle vermieteten Wohnungen), keine Angebotsmieten. Sie
zeigen, ob eine Lage teurer oder günstiger ist als die Umgebung – nicht, welche Miete heute im Neuvertrag möglich ist.
Für die Mikrolage braucht es eine Adresse mit Hausnummer (sonst wäre es nur der Ortsmittelpunkt). Quadrate mit
geheim gehaltenen Werten fehlen, sie zählen nie als 0. Kaufpreise je m² gibt es nicht als freie amtliche Daten –
dafür bleiben eigene Analysen, Gutachterausschuss und Recherche im Preisatlas.

### Wohngeld-Mietenstufe

Die Analyse zeigt im Reiter **Lage** die **Mietenstufe nach Wohngeldverordnung** (Anlage zu § 1 Abs. 3 WoGV,
gültig ab 1.1.2023). Sie sagt, wie hoch das Mietniveau der Gemeinde im Vergleich zum Bundesdurchschnitt ist
(§ 12 Abs. 5 WoGG):

| Stufe | Mietniveau gegenüber dem Bundesdurchschnitt |
|---|---|
| 1 | mehr als 15 % unter dem Bundesdurchschnitt |
| 2 | 5 bis 15 % unter dem Bundesdurchschnitt |
| 3 | etwa Bundesdurchschnitt (± 5 %) |
| 4 | 5 bis 15 % über dem Bundesdurchschnitt |
| 5 | 15 bis 25 % über dem Bundesdurchschnitt |
| 6 | 25 bis 35 % über dem Bundesdurchschnitt |
| 7 | 35 % und mehr über dem Bundesdurchschnitt |

- **Gemeinde oder Kreis:** Gemeinden ab 10.000 Einwohnern haben eine eigene Stufe. Kleinere Gemeinden bekommen die
  Stufe ihres Kreises – das Tool sagt dazu, welche Ebene gilt.
- **Nur ein Anhaltspunkt:** Die Stufe ersetzt keinen Mietspiegel und keine Vergleichsmieten. Sie hilft, eine
  Mietannahme grob einzuordnen (z. B. hohe Miete bei Stufe I → genauer prüfen).
- **Keine Stufe gefunden?** Das Tool rät nicht. Findet es den Gemeinde- oder Kreisnamen nicht eindeutig in der
  Anlage, steht dort ein Hinweis; dann *Live-Abgleich aktualisieren* oder die Anlage selbst nachschlagen.
- Die Tabelle liegt im Tool (`data/mietenstufen_wogv.json`, amtliches Werk); ändert der Gesetzgeber die Stufen,
  wird die Datei mit einer neuen Version aktualisiert.

### Wertentwicklung im Kreistyp (Vorschlag für die Wertsteigerung)

Im Reiter **Lage** steht, wie sich die Preise für **Eigentumswohnungen** im Kreistyp des Objekts entwickelt haben –
als durchschnittliche Veränderung pro Jahr über die letzten 5 und 10 Jahre, mit Diagramm des Preisverlaufs.

- **Quelle:** Statistisches Bundesamt, Statistischer Bericht „Preisindizes für Wohnimmobilien: Vierteljahresergebnisse
  nach Kreistypen“ (amtlich, vierteljährlich). Welcher Kreis zu welchem Typ gehört, kommt aus der Raumgliederung des
  BBSR. Beides liegt im Tool (`data/preisindex_wohnimmobilien.json`) – kein Konto und kein Internet nötig.
- **Fünf Kreistypen:** Metropole (Berlin, Hamburg, München, Köln, Frankfurt am Main, Stuttgart, Düsseldorf),
  kreisfreie Großstadt, städtischer Kreis, ländlicher Kreis mit Verdichtungsansätzen, dünn besiedelter ländlicher
  Kreis. Eine Preisentwicklung **je Stadt** gibt es amtlich nicht – der Wert gilt für alle Kreise dieses Typs
  (Chemnitz z. B. zählt wie Leipzig oder Dortmund zu den kreisfreien Großstädten).
- **Vorschlag:** der **niedrigere** der beiden Jahreswerte (vorsichtig), gerundet auf 0,1 %. Der Knopf
  *… als Wertsteigerung übernehmen* setzt ihn in die Annahmen; vorher rechnet die Prognose weiter mit deinem Wert.
  Die Zeiträume stehen in `config/defaults.json` (`preisindex`).
- **Richtig lesen:** Die Raten sind **nominal** (mit Inflation) und beschreiben die **Vergangenheit**. Der 10-Jahres-Wert
  enthält den Preisboom bis 2022, der 5-Jahres-Wert den Rückgang danach. Mehrfamilienhäuser enthält der Index nicht –
  für ein Wohnungspaket ist er ein Anhaltspunkt, keine Bewertung.
- **Kein Vorschlag?** Das Tool rät nicht. Fehlt der Gemeindeschlüssel (z. B. noch kein Live-Abgleich), steht dort ein
  Hinweis; dann *Jetzt aktualisieren*.
- **Aktualität:** Die Tabelle wird mit neuen Versionen des Tools aktualisiert. Ist sie älter als 200 Tage, erscheint ein
  Hinweis.

### Regionalstatistik: Arbeitslosenquote und Neubau des Kreises (kostenloses Konto)

Mit einem kostenlosen Konto bei **regionalstatistik.de** (Regionaldatenbank der Statistischen Ämter) holt der
Live-Abgleich jährliche amtliche Werte für den **Kreis** bzw. die kreisfreie Stadt des Objekts:

| Kennzahl | Tabelle | Wirkung |
|---|---|---|
| Arbeitslosenquote (alle zivilen Erwerbspersonen, Jahresdurchschnitt) | 13211-02-05-4 | Makrolage *Arbeitslosenquote*, Risiko unter *Stärken & Risiken* |
| Wohnungsbestand (31.12.) | 31231-02-01-4 | Nenner der Neubauquote |
| Fertiggestellte Wohnungen in neuen Wohngebäuden | 31121-01-02-4 | Zähler der Neubauquote |

**Neubauquote** = fertiggestellte Wohnungen pro Jahr (Durchschnitt der letzten drei Jahre) geteilt durch den
Wohnungsbestand. Sie ersetzt bei *Zukunft → Neubau-Konkurrenz* die eigene Einschätzung, solange du keine einträgst:
bis 0,3 % = voll, bis 0,5 % = 70 %, bis 0,8 % = 40 %, bis 1,2 % = 20 %, darüber 0. Viel Neubau bedeutet mehr
Konkurrenz für ältere Bestandswohnungen; in stark wachsenden Städten kann er aber auch Nachfrage anzeigen – deshalb
hat deine eigene Einschätzung Vorrang.

**So richtest du es ein:**
1. Auf regionalstatistik.de ein kostenloses Konto anlegen.
2. Zugang **nur auf deinem PC** eintragen – dauerhaft als Umgebungsvariablen `GENESIS_USER` und `GENESIS_PASSWORD`
   (oder `GENESIS_TOKEN`), sonst je Sitzung unter *Einstellungen → Live-Abgleich*.
3. Unter *Einstellungen* auf **„Zugang testen“** klicken.
4. In der Analyse unter *Lage* „Jetzt aktualisieren“ – oder einfach öffnen: Ist der Zugang neu, holt das Tool nur
   die Regionalstatistik nach.

**Wenn ein Abruf fehlschlägt**, nennt die Meldung den Grund des Anbieters:

| Meldung | Bedeutung | Was tun |
|---|---|---|
| HTTP 401: Zugangsdaten nicht erkannt | Benutzername/Passwort oder Token falsch oder abgelaufen | unter *Einstellungen* neu eintragen, „Zugang testen“ |
| HTTP 403 / 404 | kein Zugriff mit diesem Konto bzw. Tabelle nicht gefunden | bitte melden |
| HTTP 429 | zu viele Anfragen | etwas später „Jetzt aktualisieren“ |
| HTTP 5xx: Störung beim Anbieter | regionalstatistik.de hat gerade Probleme | später erneut versuchen |
| Antwort nicht lesbar | die Antwort hat ein unerwartetes Format; Kopfzeile bzw. Grund steht in der Meldung | bitte melden, dann wird das Einlesen angepasst |

Die übrige Analyse rechnet in jedem Fall weiter. Weitere Tabellen lassen sich in `config/defaults.json → marktdaten.genesis_tabellen` eintragen
(Code, Wertmerkmal, Ebene). Daten: © Statistische Ämter des Bundes und der Länder, dl-de/by-2-0.

### Bevölkerungsprognose 2045 des Kreises (aus PDF, Sekundärquelle)

> **Direkte Quelle wäre besser.** Die Werte stammen aus der **BBSR-Raumordnungsprognose 2045** (Bundesinstitut für
> Bau-, Stadt- und Raumforschung, Kreisdaten). Das BBSR bietet sie auf seiner Website bisher nur als Karten (PDF) und
> interaktive Anwendung an, nicht als Tabelle zum Herunterladen (Stand 07.12.2026). Bis eine direkte Quelle
> eingebunden ist, liest das Tool die Kreistabelle aus einem PDF, das du selbst bereitstellst. Werte im Zweifel beim
> BBSR oder in INKAR (inkar.de) gegenprüfen.

**So geht's:**
1. *Analyse → Lage → Standortbewertung*: unter **Bevölkerungsprognose 2045 des Kreises** das PDF hochladen, z. B.
   das Begleit-PDF „Wo 2045 noch jemand wohnt“ (immocation) mit dem Anhang „Alle 400 Kreise“, und auf
   **Kreistabelle übernehmen** klicken. Das Tool liest nur die Tabellenzeilen (ohne KI, lokal) und prüft, dass je
   Bundesland so viele Kreise erkannt wurden wie im PDF angegeben. Das PDF und die Tabelle bleiben in deiner lokalen
   Datenbank und kommen nie ins Repository.
2. **Kreis wählen und bestätigen.** Das Tool schlägt den Kreis nur vor, wenn er aus Ort, Bundesland und
   Gemeindeschlüssel eindeutig folgt (z. B. „Augsburg“: Stadt oder Landkreis entscheidet der Gemeindeschlüssel).
   Erst nach **Bestätigen** zählt die Prognose in der Standortbewertung.

**Was davon in die Bewertung eingeht:** nur die Bevölkerungsentwicklung bis 2045 gegenüber 2022 (amtliche
BBSR-Prognose) als Indikator *Zukunft → Bevölkerungsprognose*, solange du keine eigene Einschätzung einträgst:

| Bevölkerung bis 2045 | Note im PDF | Punkte |
|---|---|---|
| über +5 % | A (wächst deutlich) | voll |
| 0 bis +5 % | B (wächst) | 80 % |
| 0 bis −5 % | C (schrumpft leicht) | 50 % |
| unter −5 % | D (schrumpft deutlich) | 20 % |

**Nur zur Orientierung angezeigt:** Kreisdurchschnitt der Jahresmieten (Angebots-Kaufpreis geteilt durch
Jahres-Angebotsmiete), Bruttorendite und die Preis-Note des PDFs – mit dem Vergleich zum Kaufpreisfaktor deines
Objekts. Diese Werte beruhen auf kommerziellen Angebotsdaten (laut PDF ImmoMetrica), sind Kreisdurchschnitte und
fließen **nicht** in die Bewertung ein: Im selben Kreis liegen sehr unterschiedliche Lagen.

Unter **Kreistabelle ersetzen oder entfernen** lädst du eine neuere Fassung hoch oder löschst die Tabelle. Grenzwerte:
`config/defaults.json → standort.schwellen.bevoelkerungsprognose_2045` und `kreisraster`.

## Verkauf und ETF-Vergleich (lohnt sich das wirklich?)

Unter **Analyse → Entwicklung über Jahre**, ganz unten. Mit dem Regler wählst du das Verkaufsjahr:

| Posten | So wird gerechnet |
|---|---|
| Verkaufspreis | Wert laut Prognose (Wertsteigerung aus den Annahmen) |
| Verkaufskosten | 3 % des Preises (Makler, Notar, Löschung der Grundschuld) |
| Vorfälligkeitsentschädigung | nur bei Verkauf in der Zinsbindung und vor 10 Jahren: Restschuld × (Sollzins − 2,5 % Wiederanlagezins) × verbleibende Jahre, vereinfacht |
| Steuer auf den Gewinn | nur innerhalb von 10 Jahren (ein Verkauf am Ende von Jahr 10 zählt noch dazu, steuerfrei ab Jahr 11): Gewinn = Preis − Verkaufskosten − (Anschaffungskosten − bisherige AfA), zu deinem Steuersatz; ein Verlust bringt keine Erstattung |
| Nettoerlös | Preis − Kosten − Restschuld − Vorfälligkeit − Steuer; **negativ** heißt: du musst beim Verkauf Geld nachschießen |

- **Eigenkapitalrendite (IRR):** jährliche Rendite auf dein eingesetztes Geld: Eigenkapital, Zuschüsse bei
  negativem Cashflow, Rückflüsse und den Nettoerlös. Auch bei Vollfinanzierung berechenbar, sobald du zwischendurch
  Geld zuschießt.
- **Kapitalwert (NPV):** alle Zahlungen abgezinst mit 4 % p. a. Positiv heißt: besser als eine Anlage mit 4 %.
- **Heutige Kaufkraft:** Vermögen abgezinst mit 2 % Inflation p. a.
- **ETF-Vergleich mit identischen Zahlungen:** Dasselbe Geld geht in einen ETF (6 % p. a., Kosten 0,2 % p. a.).
  Eigenkapital und jeder Zuschuss werden eingezahlt, jeder Überschuss wird entnommen. Am Ende fällt
  Abgeltungsteuer an (26,375 %, davon 30 % Teilfreistellung). Vorabpauschale und Sparerpauschbetrag sind nicht
  berücksichtigt.
- Alle Werte stehen in `config/defaults.json → exit`. Vereinfachte Rechnung, keine Steuerberatung.

## Steuerliche Spielräume (AfA, 15-%-Grenze, Verlustvortrag, GmbH)

Unter **Analyse → Steuern**, ganz unten. Die Angaben dazu trägst du im aufklappbaren Feld „Angaben für die
Steuerplanung“ ein. Sie werden je Objekt gespeichert. Eine leere Angabe oder 0 bedeutet „nicht vorhanden“.

| Baustein | Was das Tool rechnet |
|---|---|
| Aufteilung Gebäude / Boden | Gebäudeanteil = 1 − Bodenwert ÷ Kaufpreis. Der Bodenwert ist Bodenrichtwert × Grundstücksanteil aus dem Reiter *Marktwert*. Per Knopf übernimmst du den Wert in die Rechnung. |
| AfA regulär (§ 7 Abs. 4 EStG) | nach Baujahr: vor 1925 2,5 %, bis 2022 2 %, ab 2023 3 % |
| Kürzere Restnutzungsdauer | 1 ÷ Restnutzungsdauer laut Gutachten, nur wenn das mehr ist als regulär. Gutachten ca. 1.500 € (Annahme). Das Finanzamt kann es prüfen. |
| Degressiv 5 % (§ 7 Abs. 5a EStG) | nur bei Baubeginn 10/2023 bis 09/2029 **und** Erwerb bis Ende des Fertigstellungsjahres, jedes Jahr 5 % vom Restwert |
| Denkmal (§ 7i EStG) | nur mit Bescheinigung: zusätzlich 9 % × 8 Jahre und 7 % × 4 Jahre auf die begünstigten Maßnahmen nach dem Kaufvertrag |
| 15-%-Grenze | 15 % der Gebäude-Anschaffungskosten netto (mal 1,19 brutto) für Renovierung in den ersten 3 Jahren. Darüber wird alles über die AfA abgeschrieben. Das Tool zeigt, wie viel noch sofort abziehbar ist. |
| Verlustvortrag (§ 10d EStG) | Ein Verlust, der größer ist als dein übriges Einkommen, verfällt nicht. Er mindert spätere Jahre: bis 1.000.000 € voll, darüber zu 70 % (bis 2027) bzw. 60 % (ab 2028). Die Methode „progressiv“ in der Entwicklung über Jahre rechnet damit. |
| Finanzierungsnebenkosten | Notar und Grundbuch für die Grundschuld sind sofort abziehbar und gehören nicht in die AfA. Unter *Steuern* trägst du sie als „Grundschuldkosten“ ein: Sie stecken schon in den Erwerbskosten und werden nur steuerlich umgebucht. Bankgebühren und Bereitstellungszinsen aus *Finanzierung* zieht die Entwicklung über Jahre bereits im ersten Jahr ab. |
| Privat oder GmbH | grobe Orientierung über 10 Jahre: privat zum Grenzsteuersatz, GmbH mit 15,825 % (Körperschaftsteuer + Soli, erweiterte Kürzung ohne Gewerbesteuer) plus 2.500 € Kosten pro Jahr und 1.500 € Gründung. Bei Ausschüttung kommen 26,375 % Abgeltungsteuer dazu. Verluste bleiben in der GmbH. Ein Verkauf aus der GmbH ist immer steuerpflichtig. |

- Die AfA-Varianten zeigen die Steuerersparnis vereinfacht mit deinem Grenzsteuersatz. Die Entwicklung über
  Jahre rechnet weiter mit der regulären AfA, damit nichts schöngerechnet wird.
- Erfüllt ein Objekt die Voraussetzungen einer Variante nicht, steht sie als „– nicht erfüllt“ in der Tabelle,
  mit Begründung. Gerechnet wird sie dann nicht.
- Alle Werte stehen in `config/defaults.json → steueroptimierung`. Modellrechnung, keine Steuerberatung.
  Gestaltung vor dem Kauf mit einem Steuerberater abstimmen.

## Portfolio & Bestand (was habe ich, was ändert ein Kauf?)

Auf der Seite **Portfolio & Bestand** erscheinen alle Objekte, die unter *Prozess & Aufgaben → Pipeline* in der
Phase **„Bestand“** stehen.

1. **Darlehen erfassen:** Kennung, Bank, Restschuld, Sollzins, Rate, Ende der Zinsbindung und die Objekt-IDs.
   Ein Darlehen, das mehrere Objekte finanziert, trägst du nur **einmal** ein, mit allen IDs (z. B. „3, 5“).
   Seine Zinsen verteilt das Tool nach Kaufpreis auf die Objekte.
2. **Reserve und Kaufdaten:** Die Reserve ist das frei verfügbare Geld für alle Objekte. Die Kaufdaten braucht das
   Tool für die Fristen.

| Bereich | Was du siehst |
|---|---|
| Kennzahlen | Miete, Restschuld, Beleihung (Restschuld ÷ Kaufpreise), Cashflow vor und nach Steuern, Reichweite der Reserve |
| Objekte | je Objekt Miete, Überschuss vor Kredit, anteilige Zinsen, Steuerergebnis |
| Klumpenrisiken | Anteil je Bank und je Zinsbindungs-Endjahr (an der Restschuld), je PLZ-Bereich (erste 3 Ziffern, Stadtteile zählen zum Ort) und je gemeinsamer WEG (gleiche Adresse, am Kaufpreis). Ab mehr als 50 % in einer Gruppe mit mindestens zwei Objekten bzw. Darlehen: „⚠️ Klumpen“. Ein einzelnes großes Objekt ist kein Klumpen. |
| Fristen | Ende der Zinsbindung und Forward-Anfrage (3 Jahre vorher) aus den Darlehen, 15-%-Frist, Mieterhöhung, Nebenkostenabrechnung, Steuererklärung – die nächsten 18 Monate |
| Kaufwirkung | Ist gerade ein Objekt geladen, das noch nicht im Bestand ist: Bestand heute, mit Kauf und die Veränderung. Neue Klumpen werden gewarnt. |

- **Keine Doppelzählung:** Jedes Objekt zählt einmal, auch wenn es doppelt gespeichert ist (gleiche Inserats-ID).
  Jedes Darlehen zählt einmal. Ein Kandidat, der schon im Bestand ist, wird nicht noch einmal addiert.
- **Fehlende Angaben:** Ein Objekt ohne Darlehen wird nicht still als schuldenfrei gerechnet. Du bekommst einen
  Hinweis. Fehlt bei einem Darlehen die Restschuld oder die Rate, zeigt die Summe „–“ statt einer falschen Zahl.
- Die Reserve sollte mindestens 6 Monatsraten aller Darlehen decken. Sonst erscheint ein Hinweis.
- Die Zinsen sind eine Näherung: Restschuld × Sollzins.
- Schwellen stehen in `config/defaults.json → portfolio`.

## Preisüberwachung (Suchaufträge, Preisänderungen)

Unter **Prozess & Aufgaben → Preisüberwachung**. Das Tool ruft **keine Portale automatisch ab** und umgeht keine
Sperren. Du gibst ihm, was du ohnehin bekommst:

1. **Suchauftrags-E-Mails** der Portale: die Mail als `.eml` speichern (im Mailprogramm „Speichern unter“) und
   hochladen, oder den Text der Mail kopieren und einfügen.
2. **Eigene Listen** als CSV mit Kopfzeile `url;preis;titel;ort;plz;flaeche;zimmer;datum` (Datum als JJJJ-MM-TT).
3. **Gespeicherte Objekte** per Knopf übernehmen.

| Meldung | Bedeutung |
|---|---|
| ● neu | Inserat zum ersten Mal gesehen |
| ▼ Preis gesenkt / ▲ Preis erhöht | gleiche Inserats-ID, anderer Preis (mit Betrag und Prozent) |
| ↻ wieder eingestellt | neue Inserats-ID, aber gleicher Ort bzw. gleiche PLZ, Fläche ±1 m² und gleiche Zimmerzahl wie ein früher gesehenes Angebot – oft ein Hinweis auf Verhandlungsspielraum |
| Dublette | dasselbe Angebot doppelt in einer Liste oder auf zwei Portalen – wird nur einmal gezählt, keine Meldung |

- Gemeldet werden nur Angebote, die zu deinem **Suchprofil** passen (Höchstpreis, Orte). Der Preisverlauf wird
  trotzdem vollständig gespeichert.
- Ohne Wohnfläche erkennt das Tool keine Wiederveröffentlichung. So entsteht kein falscher Treffer.
- Ein Angebot ohne erkennbaren Preis bleibt „unbekannt“, nicht 0.
- Neue Meldungen stehen links in der Seitenleiste. Es werden keine E-Mails oder Nachrichten verschickt.
- Toleranz: `config/defaults.json → preisueberwachung`.

## Daten sichern und wiederherstellen

Unter **Einstellungen → Daten sichern und wiederherstellen**.

- **Automatisch:** Beim Start legt das Tool eine Sicherung an, wenn die letzte älter als 7 Tage ist. Die letzten
  10 Sicherungen bleiben erhalten, ältere werden gelöscht. Die Sicherungen liegen im Datenordner unter
  `sicherungen/`.
- **Jetzt sichern:** Das Tool legt eine ZIP-Datei mit Datenbank, Dokumenten und einem Prüfprotokoll an und prüft
  sie sofort.
- **Prüfen (Restore-Test):** Die Sicherung wird probeweise in einen Testordner entpackt. Geprüft werden
  Prüfsummen, Zustand der Datenbank und Anzahl der Einträge. Deine echten Daten bleiben dabei unberührt.
- **Wiederherstellen:** Zuerst sichert das Tool automatisch den aktuellen Stand (`…_vor-wiederherstellung.zip`).
  Erst dann ersetzt es die Daten. Du kannst also jederzeit zurück.
- **Anderer Rechner:** Sicherung herunterladen, auf dem neuen Rechner hochladen und wiederherstellen.
- **Updates:** Ändert eine neue Version die Datenbank, sichert das Tool vorher automatisch. Änderungen sind nur
  ergänzend, eine ältere Version kann die Datenbank also weiter öffnen. Zurück zur alten Version heißt: die alte
  Version starten.
- **Neu rechnen:** Gespeicherte Analysen bleiben unverändert, als Nachweis, worauf eine Entscheidung beruhte. Im
  selben Bereich siehst du, was die aktuellen Regeln mit denselben Eingaben ergeben.
- **Schutz:** Dateinamen werden bereinigt. Dokumente größer als 25 MB werden nicht gespeichert. Webseiten werden
  nur über http(s) abgerufen, höchstens 5 MB groß und nie aus dem lokalen Netz (Router, eigener Rechner).
- Sicherungen enthalten persönliche Daten (Steuerprofil, Dokumente). Lege sie nur an einem geschützten Ort ab.
- Einstellungen: `config/defaults.json → datensicherung`.

## Was bewegt den Cashflow am stärksten? (Sensitivität)

Ganz oben in **Analyse → Stresstests**. Das Tool verschiebt jede wichtige Annahme einmal ungünstig und einmal
günstig und rechnet den Cashflow nach Steuern neu (ist die Steuer nicht berechenbar, den Cashflow vor Steuern).
Das Balkendiagramm („Tornado“) zeigt den größten Hebel oben; darunter stehen die genauen Werte.

| Annahme | Abweichung |
|---|---|
| Sollzins | ± 1 Prozentpunkt |
| Miete | ± 10 % |
| Mietausfall | ± 2 Prozentpunkte |
| Hausgeld | ± 20 % |
| Kaufpreis | ± 10 % |

- So siehst du, welche Zahl du vor dem Kauf am genauesten prüfen solltest: Steht der Zins oben, lohnt sich ein
  zweites Finanzierungsangebot; steht die Miete oben, der Blick in die Mietverträge und den Mietspiegel.
- Jede Zeile verändert nur eine Annahme; alles läuft über dieselbe Rechnung wie die Analyse.
- Zins und Mietausfall werden nie negativ. Fehlen Kaufpreis oder Miete, erscheint ein Hinweis statt Zahlen.
- Einstellungen: `config/defaults.json → sensitivitaet`.

## Risikosimulation (Monte Carlo)

Ganz unten in **Analyse → Stresstests**. Die einzelnen Stresstests verändern immer nur eine Größe. Die
Simulation lässt alle Risiken gleichzeitig wirken und spielt viele mögliche Zukünfte („Pfade“) durch:

| Größe | Mittelwert | Streuung je Jahr |
|---|---|---|
| Mietausfall | deine Annahme | 3 % |
| Mietsteigerung | deine Annahme | 1,5 % |
| Kostensteigerung | deine Annahme | 1 % |
| Wertsteigerung | deine Annahme | 4 % |
| Anschlusszins | deine Annahme | 1,5 % |

- **Sonderumlagen:** in jedem Jahr mit 3 % Wahrscheinlichkeit, 20–80 € je m² Wohnfläche.
- **Zusammenhänge:** Ein gemeinsamer „Marktfaktor“ sorgt dafür, dass in schlechten Jahren Leerstand und Zinsen
  steigen, während Mieten und Werte schwächer wachsen – wie in echten Krisen.
- **Ergebnis:** Median, ungünstiger Fall (5 % der Pfade sind schlechter) und günstiger Fall (95 %) für den
  kumulierten Cashflow vor Steuern und das Vermögen; dazu die **Liquiditätsreserve**, die in 95 % der Pfade reicht,
  und der Anteil der Pfade mit Verlust.
- **Seed:** Gleicher Seed = gleiches Ergebnis. So kannst du Varianten fair vergleichen.
- Bei Mietsteigerung *in Stufen* oder *selbst festlegen* nimmt die Simulation als Mittelwert die gleichwertige
  jährliche Steigerung über den Simulationszeitraum (gleicher Endwert der Miete) und sagt das dazu.
- Steuern werden nicht simuliert; ein 2. Darlehen läuft vereinfacht mit konstanter Rate. Fehlen Miete, Kaufpreis
  oder Finanzierung, rechnet die Simulation nicht (keine erfundenen Werte).
- Streuungen und Zusammenhänge stehen in `config/defaults.json → montecarlo` und sind Faustwerte.

## Marktwert (was ist das Objekt wert?)

Unter **Analyse → Marktwert** rechnet das Tool vier Verfahren **getrennt** – vereinfacht nach der
Wertermittlungsverordnung (ImmoWertV), **kein Gutachten**:

| Verfahren | So wird gerechnet | Was du dafür eintragen musst |
|---|---|---|
| Vergleichswert | Median der Vergleichspreise je m² × Wohnfläche. Echte Kaufpreise (*Transaktion*) gehen vor; nur Inseratspreise (*Angebot*) bekommen 10 % Abschlag | Vergleichspreise mit Datum und Quelle (Grundstücksmarktbericht, Gutachterausschuss, Inserate) |
| Ertragswert | Jahresmiete × (1 − 25 % Bewirtschaftungskosten) × Barwertfaktor aus Restnutzungsdauer und Liegenschaftszins (Standard 3,5 %) + abgezinster Bodenwert | nichts zwingend; besser: Marktmiete, Liegenschaftszins des Gutachterausschusses, Bodenrichtwert |
| Sachwert | Herstellungskosten je m² × Wohnfläche × Restnutzungsdauer ÷ 80 Jahre + Bodenwert, × Sachwertfaktor | Herstellungskosten je m² (sonst „unbekannt“) |
| DCF | Reinerträge der nächsten 10 Jahre mit Mietsteigerung plus Verkaufswert am Ende, abgezinst mit 5,5 % | nichts zwingend |

- **Restnutzungsdauer** = 80 Jahre − Alter, mindestens 15 Jahre. Ohne Baujahr bleiben Ertrags- und Sachwert „unbekannt“.
- **Bodenwert** = Bodenrichtwert (kostenlos über BORIS, Stichtag mit eintragen) × anteilige Grundstücksfläche.
  Den Anteil trägst du entweder direkt ein, oder du gibst die **Grundstücksfläche gesamt** (Grundbuch,
  Teilungserklärung) an – dann rechnet das Tool Fläche × Miteigentumsanteil (MEA aus *Objektakte → WEG*, z. B.
  85/1.000). Fehlt beides, bleibt der Bodenwert offen. Ohne Bodenwert ist der Wert eher eine Untergrenze.
- **Marktwertband** = vom kleinsten bis zum größten berechneten Verfahren, Mitte = Median. Daneben steht, ob der
  Kaufpreis über, im oder unter dem Band liegt.
- **Ertragswert und DCF zählen nur mit, wenn du den Liegenschaftszins einträgst.** Mit dem bloßen Faustwert von
  3,5 % siehst du den Wert zwar, er kommt aber nicht ins Band – in günstigen Lagen liegt der regionale Zins oft
  deutlich höher, und der Wert wäre stark überhöht. Den Liegenschaftszins findest du im Grundstücksmarktbericht
  des Gutachterausschusses (oft kostenlos über BORIS oder die Landesportale).
- Fehlen Daten, steht dort **„unbekannt“** – das Tool erfindet keine Werte.
- **Belege mit Quelle und Stand:** Unter *Grundlagen erfassen* gibt es zwei Blöcke:
  - **Grundstücksmarktbericht** – Liegenschaftszins und Sachwertfaktor mit Quelle (Bericht, Seite) und Stand.
    Vergleichsfaktoren (€/m² Wohnfläche) aus dem Bericht trägst du oben als Vergleichspreis der Art *Transaktion*
    ein. Ohne Quelle oder Stand, oder wenn der Bericht älter als 3 Jahre ist, zeigt das Tool einen Hinweis.
  - **Mietspiegel** – ortsübliche Vergleichsmiete je m² mit Quelle (Mietspiegel, Feld), Stand und Kappungsgrenze
    (15 % oder 20 %). Der gespeicherte Wert füllt die Rechnung *Mietsteigerungspotenzial (§ 558 BGB)* unter
    *Miete* vor. Ist der Mietspiegel älter als 2 Jahre, kommt ein Hinweis (Mietspiegel werden nach 2 Jahren
    angepasst). Ohne Mietspiegel nimmt das Tool die KI-Recherche oder den Median deiner Vergleichsmieten – und
    sonst gar nichts: Das Feld bleibt leer statt 0.
- **Grundstücksmarktbericht (PDF) einlesen:** Statt abzutippen kannst du den Bericht des Gutachterausschusses als
  PDF hochladen (oben unter *Marktwert*). So geht's:
  1. PDF wählen. Den Bericht bekommst du beim Gutachterausschuss deiner Stadt bzw. deines Kreises oder über das
     Landesportal – viele sind kostenlos, manche kosten Geld. Das Tool lädt nichts selbst herunter.
  2. **Suchbegriff** (vorbelegt mit dem Ort des Objekts): Fundstellen auf Seiten mit diesem Wort stehen oben; mit
     „Nur Seiten mit …“ blendest du die anderen aus. Bei Berichten für eine einzelne Stadt lieber alles anzeigen –
     dort steht der Ortsname nicht auf jeder Seite.
  3. Die Tabelle zeigt jeden gefundenen **Kaufpreis €/m² Wohnfläche**, **Liegenschaftszins**, **Sachwertfaktor**
     und **Miete €/m²** mit **Seite** und der **Zeile im Bericht**. Ein Bericht enthält viele Werte (Teilmärkte,
     Baujahre, Gemeinden, Standardabweichungen) – das Tool rät nicht, welcher passt. **Du hakst an, was zu deinem
     Objekt passt** (z. B. Eigentumswohnung, Weiterverkauf, Baujahresgruppe).
  4. **Stand des Berichts** prüfen (vorgeschlagen aus „Stichtag“ oder dem Jahr im Titel) und **Auswahl
     übernehmen**.

  Was passiert: Kaufpreise kommen als *Transaktion* mit Datum und Quelle (Datei, Seite) zu den Vergleichspreisen
  (doppelte nicht noch einmal). Liegenschaftszins und Sachwertfaktor ersetzen die bisherigen Werte, Quelle und
  Stand des Berichts werden gesetzt. Eine Miete geht in *Marktmiete €/m²*. Von Liegenschaftszins, Sachwertfaktor
  und Miete darfst du je nur **einen** Wert wählen. Das PDF selbst wird nicht gespeichert. Gescannte PDFs ohne Text
  kann das Tool nicht lesen – dann die Werte von Hand eintragen. Text im PDF wird nie als Anweisung behandelt; die
  plausiblen Bereiche stehen in `config/defaults.json → marktwert.marktbericht`.
- Das Marktwertband ist **nicht** dein Zielpreis: Was du zahlen solltest, ergibt sich aus Rendite und Cashflow
  (Reiter *Zielpreise*). Die Faustwerte stehen in `config/defaults.json → marktwert`.

## Verhandlung (was biete ich?)

Unter **Analyse → Zielpreise & Verhandlung** stehen deine Preisgrenzen – alle mit denselben Annahmen gerechnet:

| Grenze | Bedeutung |
|---|---|
| Mindestrendite / bevorzugte Rendite | Kaufpreis, bei dem die IST-Bruttorendite genau dein Ziel erreicht |
| CF-neutral vor Steuern | Kaufpreis, bei dem der Cashflow vor Steuern genau 0 € ist (= Break-even-Preis) |
| CF-neutral nach Steuern | Kaufpreis, bei dem der Cashflow nach Steuern genau 0 € ist |
| Max. Eigenzuschuss | Kaufpreis, bei dem du nach Steuern genau den eingetragenen Betrag pro Monat zuschießt |
| **Abbruchgrenze** | das Kleinste aus Mindestrendite-Preis, Cashflow-Grenze nach Steuern und oberem Marktwert – darüber nicht kaufen |
| **Zielpreis** | das Kleinere aus Preis bei bevorzugter Rendite und Abbruchgrenze |
| **Erstangebot** | das Kleinere aus Preis bei bevorzugter Rendite + 1 Prozentpunkt und Zielpreis, auf volle 500 € abgerundet |

- Einen festen maximalen Eigenzuschuss gibt es nicht. Ohne Eintrag gilt „Cashflow nach Steuern neutral“.
- Warum ist „CF-neutral nach Steuern“ oft **niedriger** als vor Steuern? Bei Cashflow 0 machst du steuerlich meist
  Gewinn, weil die Tilgung nicht abziehbar ist – darauf zahlst du Steuern.
- **Belegte Argumente** entstehen nur aus vorhandenen Daten (Marktwert, IST-Mieten, Leerstand, WEG-Sonderumlage,
  Renovierung, Mängel, Energieklasse, DSCR) und nennen jeweils ihre Quelle.
- Der **Angebotsentwurf** ist nur Text zum Kopieren. Das Tool versendet nichts; verbindlich wird ein Kauf erst beim Notar.
- Dieselben Werte stehen im Report, im Abschnitt **Schriftliches Kaufpreisangebot** (gleicher Reiter, darunter: Angebot
  mit Vorbehalten und Bindungsfrist zum Kopieren) und in der Makleranfrage.

## Entscheidung (kaufen oder nicht?)

Die Seite **Entscheidung** fasst alles zu einer Antwort zusammen. **Schnellcheck** zeigt Ampel, sechs Zahlen,
drei nächste Schritte und drei Risiken; **Expertenmodus** zusätzlich alle Ausschlusskriterien, das komplette
Memorandum und die Datenqualität.

| Ergebnis | Wann |
|---|---|
| Nicht kaufen | ein hartes Ausschlusskriterium greift (mit vorhandenen Daten) |
| Kauf-Freigabe gesperrt | kritische Daten fehlen oder widersprechen sich (siehe *Datenqualität*) |
| Nur mit Preisnachlass | der Angebotspreis liegt über deiner Abbruchgrenze |
| Freigabe unter Vorbehalt | alles bestanden – Unterlagenprüfung, Finanzierungszusage und Notarentwurf stehen noch aus |

Harte Ausschlusskriterien (Standard, änderbar in `config/defaults.json → entscheidung`):

| Kriterium | Standard |
|---|---|
| Erbbaurecht | ausgeschlossen |
| Energieklasse | H ausgeschlossen |
| Ungedeckte Sonderumlagen (WEG) | mehr als 10 % des Kaufpreises |
| Kaufpreis über oberem Marktwert | mehr als 10 % |
| Überschwemmungsgebiet (festgesetzt oder HQ100) | aus (nur Risikohinweis) |

- Ein **unbekannter** Wert löst nie einen Ausschluss aus – er sperrt aber über die Datenqualität die Freigabe.
- Rendite und DSCR hängen vom Preis ab. Sie stecken in der Abbruchgrenze und führen zu „Nur mit
  Preisnachlass“ statt zu einem Ausschluss. Als harte Grenze lassen sie sich optional einschalten
  (`dscr_min_hart`, `bruttorendite_min_hart`).
- Ein Überschwemmungsgebiet der Stufe „hoch“ (festgesetzt oder HQ100-Fläche der Gefahrenkarte, aus dem
  Live-Abgleich, siehe *Hochwasser*) ist standardmäßig nur ein Risiko. Wer solche Objekte grundsätzlich nicht kauft,
  schaltet `ueberschwemmungsgebiet_festgesetzt_ausschliessen` ein. Wurde nicht abgefragt (kein Live-Abgleich oder
  Kartendienst nicht erreichbar), gilt das Kriterium als „nicht geprüft“.
- **Investmentmemorandum:** PDF und Excel enthalten exakt die Zahlen der Seite (eine Rechenfunktion). Regler-Szenarien
  aus der Analyse fließen nicht ein – es gelten die erfassten Daten.

### Zweite Meinung: KI-Investment-Komitee

Unten auf der Seite **Entscheidung** kannst du das Objekt von acht Rollen bewerten lassen: Makler, Investor,
Bank, Steuerberater, Bausachverständiger, Rechtsanwalt, Standortanalyst und Risikoprüfer.

1. **Auftrag kopieren** (Feld *1 · Auftrag für claude.ai kopieren*) und in claude.ai einfügen – kostenlos über
   dein Abo. Der Auftrag enthält nur die Zahlen des Memorandums, die Risiken, Ausschlusskriterien und Datenlücken.
2. **Antwort einfügen** und **Antwort auswerten** klicken. Mit eigenem API-Schlüssel gibt es zusätzlich einen
   Knopf für den direkten Weg (kostet pro Anfrage, eine Anfrage je Klick).

Was das Tool mit der Antwort macht:

- Jede Rolle gibt ein Votum (✓ kaufen, nur mit Nachlass, ✗ nicht kaufen, unklar), eine Begründung, das stärkste
  Gegenargument und offene Fragen.
- Jeder **Beleg** (Kennzahl und Wert) wird mit dem Rechenkern verglichen. Stimmt ein Wert nicht oder gibt es die
  Kennzahl nicht, steht ein Hinweis da: diese Aussage nicht übernehmen. Voten ohne Beleg werden markiert.
- **Widersprüche** werden gezeigt, nicht weggemittelt (z. B. „Kaufen: Investor – nicht kaufen: Bank“).
- Stimmt die Mehrheit für „kaufen“, obwohl die Regeln „Nicht kaufen“ oder „gesperrt“ sagen, gilt die Regel.
  Das Komitee ist eine zweite Meinung, keine Freigabe und keine Rechts- oder Steuerberatung.
- Das Ergebnis wird je Objekt gespeichert. Die KI kontaktiert niemanden und gibt keine Angebote ab.

## Was bedeuten die Kennzahlen?

| Kennzahl | Bedeutung |
|---|---|
| Bruttorendite | IST-Kaltmiete × 12 ÷ Kaufpreis |
| Faktor | Kaufpreis ÷ Jahreskaltmiete |
| CF vor Steuern | Miete nach Mietausfall − Hausgeld − Verwaltung − Leerstandskosten − private Rücklage − Bankrate |
| CF nach Steuern | CF vor Steuern + Steuerwirkung (Erstattung kommt jährlich, nicht monatlich garantiert) |
| NOI | Miete nach Mietausfall − laufende nicht umlagefähige Kosten (ohne Rücklagen, ohne Bank) |
| DSCR | NOI ÷ Bankrate – unter 1 deckt die Miete die Rate nicht |
| Break-even-Preis | Kaufpreis, bei dem der CF vor Steuern genau 0 ist |
| Cash-on-Cash | nur mit Eigenkapital definiert; bei 0 € Eigenkapital „nicht definiert“ |
| Vermögenszuwachs | Wertänderung + Tilgung + CF nach Steuern im Jahr; „ohne Wertsteigerung“ = nur Tilgung + CF nach Steuern (Jahr 1 und Durchschnitt, unter *Entwicklung über Jahre*) |
| Max. Anschlusszins für CF = 0 | Anschlusszins, bei dem der CF vor Steuern nach der Zinsbindung genau 0 ist |
| Gleiche Rate bis Zins | bis zu diesem Anschlusszins bleibt die bisherige Rate des Hauptdarlehens gleich, wenn du danach mindestens die Anschlusstilgung tilgst |
| Jeder Prozentpunkt mehr kostet | 1 % der Restschuld nach der Zinsbindung pro Jahr, als Betrag je Monat |

### Kennzahlen-Gruppen in der Übersicht (Investoren-Sicht)

Oben in **Analyse → Übersicht** stehen die wichtigsten Kennzahlen in drei Gruppen:

| Gruppe | Kennzahlen |
|---|---|
| Investition & Finanzierung | Investitionskosten (einmalig), Eigenkapital (einmalig), Kreditrate (€ / Monat), Restschuld nach der Zinsbindung (Prognose) |
| Laufender Cashflow (Jahr 1) | Mieteinnahmen (€ / Monat, IST), laufende Kosten (€ / Monat, ohne Kreditrate), Cashflow vor und nach Steuern je Monat und je Jahr |
| Rendite & Vermögensaufbau | Bruttomietrendite, Nettomietrendite, Eigenkapitalrendite (IRR, Prognose), Tilgung im Jahr 1, Wertsteigerung im Jahr 1 (Prognose) |

- Unter jedem Wert steht der **Zeitraum** (einmalig, € / Monat, € / Jahr) und, wenn er nicht nur berechnet ist, die
  **Herkunft**: *IST-Daten* (aus dem Objekt) oder *Prognose* (hängt von Annahmen ab).
- **Kernkennzahlen** (Investitionskosten, Eigenkapital, Cashflow, Nettomietrendite) haben links einen farbigen Rand.
- Cashflows sind **grün mit Pfeil nach oben**, wenn positiv, und **rot mit Pfeil nach unten**, wenn negativ.
- Das Fragezeichen zeigt die **Berechnung**; *Berechnungsgrundlagen* klappt alle Formeln der Gruppe als Tabelle auf.
- Fehlt eine Angabe (z. B. keine Miete erfasst), steht dort „fehlt“ – es wird nie mit 0 gerechnet.

### Info-Symbol ⓘ an Kennzahlen

Fährst du mit der Maus über das Fragezeichen neben einer Kennzahl (am Handy: antippen), erscheint die Erklärung mit
**Bedeutung**, **Formel**, **berücksichtigten Kosten**, **Einordnung** und **Grenzen**. Die Grenzwerte in der Einordnung
sind deine Zielwerte aus den Einstellungen. Unter der Tabelle im *Vergleich* stehen dieselben Erklärungen zum Aufklappen.
Erklärt sind: Gesamtinvestition, Eigenkapitalbedarf, Finanzierungsmodus, Kreditrate, Bruttomietrendite, Nettomietrendite,
Kapitalisierungsrate (Cap Rate), Gesamtkapitalrendite, Eigenkapitalrendite (Jahr 1), Cash-on-Cash-Return, Interner
Zinsfuß (IRR), Kapitalwert (NPV), Eigenkapitalmultiplikator, Cashflow monatlich (nach Finanzierung), Cashflow jährlich
(nach Finanzierung), Cashflow vor Finanzierung, Cashflow nach Steuern, Operatives Nettoergebnis (NOI),
Schuldendienstdeckungsgrad (DSCR), Break-even-Miete, Break-even-Kaufpreis, Kaufpreisfaktor, Eigenkapitalquote,
Amortisationsdauer, Investment-Score.

### Alle Kennzahlen auf einen Blick (Reiter *Kennzahlen*)

Unter **Analyse → Übersicht → Kennzahlen** stehen alle Kennzahlen in zwei Tabellen, jede mit Formel,
**Eingangswerten** (welche Eingaben und Kosten einfließen) und Bedeutung. Fehlt eine Eingabe, steht „–“ mit dem Grund da – nie eine 0. Bericht (Abschnitt 13) und App nutzen
dieselbe Rechnung.

| Kennzahl | So wird gerechnet |
|---|---|
| Bruttomietrendite | IST-Jahreskaltmiete ÷ Kaufpreis |
| Nettomietrendite | (Miete nach Ausfall − nicht umlagefähige Kosten − Rücklagen) × 12 ÷ Kaufpreis inkl. Nebenkosten |
| Kapitalisierungsrate (Cap Rate) | NOI ÷ Kaufpreis |
| Gesamtkapitalrendite | Cashflow vor Finanzierung ÷ Gesamtkapitalbedarf (Kaufpreis + Nebenkosten + Renovierung + Finanzierungskosten) |
| Eigenkapitalrendite (Jahr 1) | (Cashflow nach Steuern + Tilgung) ÷ (Eigenkapital + Reserve) |
| Cash-on-Cash-Return | Cashflow vor Steuern × 12 ÷ (Eigenkapital + Reserve) |
| Interner Zinsfuß (IRR) | Zinssatz, bei dem der Kapitalwert aller Zahlungen 0 ist (Verkauf nach dem Horizont) |
| Kapitalwert (NPV) | abgezinste Zahlungen: −Eigenkapital, Cashflows nach Steuern, Nettoerlös beim Verkauf |
| Eigenkapitalmultiplikator | Summe aller Rückflüsse ÷ eingesetztes Geld (Eigenkapital und Zuschüsse) |
| Cashflow monatlich / jährlich (nach Finanzierung) | Miete nach Ausfall − Eigentümerkosten − Rücklagen − Kreditrate, vor Steuern |
| Cashflow vor Finanzierung | NOI − WEG-Zuführung − private Rücklage |
| Cashflow nach Steuern | Cashflow nach Finanzierung − Steuer bzw. + Erstattung (Schätzung), laufend: eine sofort abziehbare Renovierung wirkt nur einmal im Jahr 1 und steht getrennt daneben |
| Operatives Nettoergebnis (NOI) | Miete nach Ausfall − nicht umlagefähige Kosten ohne Rücklagen − Verwaltung − Leerstand |
| Schuldendienstdeckungsgrad (DSCR) | NOI ÷ Kreditrate |
| Break-even-Miete | Miete, ab der der Cashflow vor Steuern nicht negativ ist |
| Break-even-Kaufpreis | Kaufpreis, bei dem der Cashflow vor Steuern genau 0 ist |
| Kaufpreisfaktor | Kaufpreis ÷ IST-Jahreskaltmiete |
| Eigenkapitalquote | Eigenkapital ÷ Gesamtkapitalbedarf |
| Amortisationsdauer | erstes Jahr, in dem die kumulierten Cashflows nach Steuern das eingesetzte Geld decken (ohne Verkauf) |

IRR, Kapitalwert und Multiplikator gelten für einen Verkauf nach **10 Jahren** (noch innerhalb der Spekulationsfrist:
steuerfrei ist ein Verkauf erst nach *mehr als* 10 Jahren, im Tool also ab Jahr 11), bei kürzerer
Prognose für das letzte Jahr (`config/defaults.json → kennzahlen.horizont_jahre`). Ohne Eigenkapital sind
Cash-on-Cash, Eigenkapitalrendite und Multiplikator nicht definiert.

**Meilensteine bei Verkauf:** Stand nach **5, 10, 15, 20 und 30 Jahren**, soweit die Prognose reicht
(`kennzahlen.meilensteine_jahre`). Getrennt wird:

- **realisiert** – Geld, das tatsächlich fließt: kumulierter Cashflow nach Steuern, Nettoerlös beim Verkauf (nach
  Verkaufskosten, Restschuld, Vorfälligkeit und Steuer innerhalb der Spekulationsfrist) und Gesamtergebnis
  (Nettoerlös + kumulierter Cashflow − eingesetztes Eigenkapital);
- **nicht realisiert** – geschätzter Wert, Wertsteigerung und Equity (Wert − Restschuld), solange du nicht verkaufst.

Dazu steht je Meilenstein der **DSCR** dieses Jahres (wie im Investmentrechner unter *Langfristig*).

**Hochrechnung für ein Jahr:** Unter *Analyse → Finanzierung → Entwicklung über Jahre* wählst du ein Kalenderjahr
und siehst Nettokaltmiete, Wert, Cashflow vor und nach Steuern, Restschuld und Nettovermögen in diesem Jahr (wie
„Kennzahlen in der Zukunft“ der immocation-Excel).

**Ampel** (siehe *Zeichen und Farben*): grün Ziel erreicht · gelb knapp · orange Prüfbereich · rot verfehlt · grau
Daten fehlen. In der Analyse steht das Zeichen an der Beschriftung der Kennzahl, in Tabellen als Textzeichen vor dem Wert.

### Ampel-Grenzwerte selbst festlegen

Unter **Einstellungen → Ampel-Grenzwerte** trägst du je Kennzahl ein, ab welchem Wert sie **grün**, **gelb** oder
**orange** ist – darunter ist sie rot. Prozentwerte gibst du in % ein (10 = 10 %), den Cashflow in € pro Monat.

| Kennzahl | grün ab | gelb ab | orange ab (darunter rot) |
|---|---|---|---|
| Bruttorendite | bevorzugte Rendite | Mindestrendite | untere Prüfgrenze |
| DSCR vor Rücklagen | DSCR-Ziel | knapp | Prüfbereich |
| Cashflow operativ (vor Steuern) / Monat | 0 € | −50 € | −150 € |
| Cashflow nach Steuern / Monat | 0 € | −50 € | −150 € |
| Eigenkapitalrendite (Jahr 1) | 10 % | 5 % | 0 % |

- Bei **Bruttorendite** und **DSCR** legen die Grenzen zugleich die **Zielkriterien** fest (Urteil, Verhandlung,
  Risiken) – Ampel und Urteil laufen so nie auseinander.
- Die Reihenfolge muss grün ≥ gelb ≥ orange sein, sonst lässt sich nicht speichern. Leere Felder werden nicht als 0
  gespeichert.
- Die Grenzen gelten für alle Objekte und werden nur lokal gespeichert. Ist etwas anders als im Standard, steht dort
  „eigene Grenzwerte aktiv“, und Berichte und Memorandum vermerken „eigene Ampel-Grenzwerte“.
- **Auf Standardwerte zurücksetzen** holt die Werte aus `config/defaults.json` zurück.

## Datenqualität

Oben in **Analyse → Übersicht** zeigt die Box **Datenqualität**, wie belastbar die Zahlen sind:
✓ belegt · ~ angenommen (bestätigen lassen) · ✗ fehlt · ! widersprüchlich. Geprüft werden Kaufpreis,
Bundesland, Provision, IST-Kaltmieten je Wohnung, Wohnfläche und Hausgeld-Aufteilung (kritisch) sowie Rücklage,
Baujahr, Energieausweis, Adresse und Grundbuch. Kritische Felder zählen doppelt. Erst wenn keine kritische Lücke und
kein Widerspruch mehr offen ist, steht dort **„Entscheidungsreif“**. Fehlende Werte werden nie als 0 gerechnet –
ohne IST-Miete gibt es z. B. keine Rendite und keinen Cashflow.

**Annahmen werden mitgeprüft:** Unter *Plausibilität* erscheint ein Hinweis, wenn eine Annahme außerhalb eines
üblichen Bereichs liegt (z. B. Sollzins über 10 %, Mietausfall über 25 %, Mietsteigerung über 6 % p. a.,
Zinsbindung über 30 Jahre). Eine Quote über 100 % ist ein Fehler – meist „3“ statt „0,03“ eingegeben. Liegt der
Anschlusszins unter dem Sollzins, steht dort „kein Stress“. Gesperrt wird nichts; die Bereiche stehen in
`config/defaults.json → annahmen_plausibel`.

**Werte aus hochgeladenen Unterlagen zählen mit:** Ein Rücklagenstand aus WEG-Protokoll oder Wirtschaftsplan gilt
als belegt („aus Unterlagen: WEG gesamt …“), auch wenn im Formular nichts steht. Ein Grundbuchauszug setzt
*Grundbuch* auf belegt (Erbbaurecht oder Volleigentum). Die **Zuführung** aus dem Wirtschaftsplan gilt für die
ganze WEG – das Tool zeigt sie an, deinen Anteil trägst du unter *Hausgeld* ein. Werte aus dem Exposé (z. B.
Wohnfläche, Bundesland) bleiben „angenommen“, bis du sie bestätigst; das ist Absicht, kein Lesefehler.
Gescannte PDFs haben keinen Text – die liest nur Claude über *KI über claude.ai*.

## Dateien, Links und Risiken

- **Link & Dateien** (unter *Objekt erfassen*): beliebig viele Dateien (PDF, Word .docx, Excel .xlsx, TXT, HTML,
  E-Mail .eml, Bilder) und Angebots-Links auf einmal, auch gemischt und als ZIP/RAR-Ordner. Exposés werden als Objekt angelegt; WEG-Protokolle, Wirtschaftspläne,
  Abrechnungen und Makler-Mails werden dem aktuellen Objekt zugeordnet und **automatisch und kostenlos** nach
  Warnsignalen durchsucht: Sonderumlagen (mit Betrag), Dach/Fassade/Fenster/Heizung/Leitungen, Feuchte/Schimmel,
  Schadstoffe, Rechtsstreit, Hausgeldrückstände, Verwalterwechsel, Hausgelderhöhung, WEG-Kredit, Leerstand,
  Mieterprobleme, Grundbuchlasten – jeweils mit dem Textauszug als Beleg. Der Rücklagenstand wird erkannt.
- **Stärken & Risiken** (Reiter in der Analyse): verständliche Liste gut (grüner Haken) / schlecht (Warndreieck) / neutral (Strich) / offen (Fragezeichen)
  zu Objekt & Zustand (inkl. Alter und typischer Lebensdauer von Dach, Fassade, Fenstern, Heizung, Leitungen,
  Elektrik, Bädern), Energie, Rücklagen & WEG, Hausgeld, Mieten, Ort, Rendite, Recht und den Dokumentfunden.
  Die Faustwerte (z. B. Rücklage unter 7 € je m² und Jahr = schwach) stehen in `config/defaults.json`.
  - **Aufzug und Etage:** Ohne Aufzug gilt eine Wohnung ab dem 3. OG als schwerer vermietbar (Schwäche). Ein Aufzug
    ist eine Stärke, Balkon, Terrasse oder Garten ebenfalls. Fehlt die Angabe, bewertet das Tool nichts.
- **SWOT-Übersicht** (aufklappbar unter *Stärken & Risiken*, auch im Bericht): Sie ordnet dieselben Punkte in vier
  Spalten. **Stärken** und **Schwächen** sind gute bzw. schlechte Punkte zum Objekt selbst. **Chancen** sind gute
  Lage-Punkte, Mietpotenzial bis zur SOLL-Miete, ein Kaufpreis unter dem Marktwertband und Mehrmiete aus dem
  Maßnahmenplan. **Risiken** sind schlechte Lage-Punkte (z. B. Hochwasser) und ein Cashflow, der nach der Zinsbindung
  beim angesetzten Anschlusszins negativ wird. Offene Punkte zählen weder als Schwäche noch als Risiko. Die Übersicht
  gewichtet nichts – viele Stärken sind keine Kaufempfehlung.
- Gescannte PDFs ohne Text: über **KI über claude.ai** auslesen lassen.
- **Bilder und Grundrisse** (unter *Analyse → Dokumente*): Vorschau der ersten 12 Bilder des Objekts (JPG, PNG, WebP,
  GIF, BMP). HEIC- und TIFF-Dateien zeigt der Browser nicht an – sie werden nur mit Namen genannt.
- **Vergleich mit deiner Kalkulation** (gleiche Stelle): Liegt eine eigene Excel-Tabelle (`.xlsx`) beim Objekt, liest das
  Tool die erste Zahl rechts neben bekannten Bezeichnungen und stellt sie der eigenen Rechnung gegenüber – mit Zelle als
  Beleg. **Nichts wird übernommen.** Bei mehreren Tabellenblättern (z. B. je Wohnung) wählst du das Blatt aus.
  Steht der Zins als „3,5“ statt „3,5 %“ in der Zelle, liest das Tool 3,5 %. Eine Bezeichnung mit „p. a.“ oder
  „Jahres…“ (z. B. „Kaltmiete p.a.“) wird auf den Monat umgerechnet. Zahlen, die als Text in der Zelle stehen
  („90.000 €“), werden ebenfalls gelesen.

  | Bezeichnung in deiner Tabelle (Beispiele) | verglichen mit |
  |---|---|
  | Kaufpreis, Kaufpreis + Stellplatz | Kaufpreis im Formular |
  | Kaltmiete Wohnung · Miete Stellplatz | IST-Kaltmiete der Wohnungen · der Stellplätze (je Monat) |
  | umlagefähig · NU / nicht umlagefähig | Hausgeld umlagefähig · nicht umlagefähig (je Monat) |
  | Grunderwerbsteuer · Maklerprovision | Satz des Bundeslandes · Provision |
  | Zins · Tilgung · Darlehenssumme · Eigenkapital | Annahmen bzw. Ergebnis der Finanzierung |
  | Cashflow | Cashflow vor Steuern je Monat |

  *! abweichend* heißt: ab 1 % Unterschied (Beträge) bzw. 0,1 Prozentpunkten (Sätze). Dann prüfen, welcher Wert
  stimmt – z. B. alter Kaufpreis, anderer Grunderwerbsteuersatz oder Nebenkosten selbst bezahlt statt finanziert.
  *offen* heißt: dem Tool fehlt der Wert noch (z. B. Mieten nicht belegt).

## Unterlagen von Claude auswerten lassen (kostenlos)

Claude liest **alle** Unterlagen – auch eingescannte Protokolle – und meldet, was Geld kostet oder gut ist:
Rücklage hoch oder gering, Sonderumlagen und Sonderzahlungen, Hausgelderhöhungen, hohe Kosten, geplante
Sanierungen, Rechtsstreit, Leerstand, aber auch erledigte Sanierungen oder eine solide Rücklage. Das läuft über
**dein Claude-Abo auf claude.ai – ohne Zusatzkosten**. Das Tool selbst schickt nichts an eine KI.

**So geht’s** (*Objekt erfassen → KI über claude.ai → Unterlagen → Stärken & Risiken*):
1. Unterlagen zuerst unter **Link & Dateien** hochladen (z. B. das ganze Archiv).
2. **Unterlagen-Paket erstellen** und herunterladen: alle PDFs des Objekts in einer Datei, mit einem Lesezeichen je
   Originaldatei. Mehr als 100 Seiten oder 30 MB werden auf mehrere Teile verteilt (einstellbar unter
   `config/defaults.json → ki_paket`) – claude.ai liest PDFs bis etwa 100 Seiten vollständig, auch Scans. **Fotos
   und Bilder** (JPG, PNG …) stecken als eigene Seite mit drin. Word-, Excel- und HEIC-Dateien nennt das Tool; hänge
   sie zusätzlich an.
3. Den Auftragstext kopieren, auf **claude.ai** in einen neuen Chat einfügen und das Paket anhängen.
4. Claudes Antwort komplett kopieren, einfügen → **Übernehmen**.

**Was danach passiert:** Jeder Fund erscheint unter *Analyse → Risiken → Stärken & Risiken* – positive mit grünem Haken,
kritische mit Warndreieck, jeweils mit Zitat aus den Unterlagen. Rücklagenstand, Zuführung, Volumen der Maßnahmen und eine
beschlossene Erhöhung fließen in die Rücklagen-Bewertung (siehe nächster Abschnitt). Was Claude nicht findet, bleibt
„unbekannt“ – nie 0. Zahlen von Claude sind gelesen, nicht geprüft: wichtige Beträge am Original nachsehen.

## Was das Tool aus WEG-Unterlagen liest (Protokolle, Wirtschaftsplan)

| Angabe | Beispiel im Dokument | Wo es erscheint |
|---|---|---|
| Stand der Erhaltungsrücklage (ganze WEG) | „Gesamtrücklage 941.296,00 € per 17.09.2024“ | *Stärken & Risiken*: anteilig je m², bewertet |
| Zuführung zur Rücklage pro Jahr | Wirtschaftsplan: „Vorschuss zur Erhaltungsrücklage 180.000,00“ | *Stärken & Risiken*: anteilig €/m² und Jahr |
| Volumen geplanter Maßnahmen | „Gesamtvolumen von ca. 4.400.000,00 €“ | *Stärken & Risiken*: Lücke zur Rücklage |
| Erhöhung der Zuführung beschlossen | Beschlussantrag „Erhöhung … Zuführung“ + „Annahme“ | Hinweis: Hausgeld steigt |
| Sonderumlagen, Rechtsstreit, Hausgeldrückstände, Sanierungen | Stichworte im Text | *Stärken & Risiken* und *Risiken → Funde* |

Das Tool liest diese Angaben selbst aus Unterlagen mit Text. Bei Scans liefert sie die Auswertung über claude.ai
(Abschnitt oben).

- Liegen mehrere Unterlagen vor, gilt der **jüngste** Rücklagenstand und das **größte** genannte Maßnahmenvolumen
  (vorsichtig gerechnet).
- **Anteil deines Objekts:** nach Miteigentumsanteilen, wenn sie für alle Wohnungen eingetragen sind und die
  Gesamtzahl (z. B. „/100.000stel“) in den Unterlagen steht. Sonst grob nach Kopfanteil (z. B. 1 von 127 Einheiten) –
  das steht dann dabei.
- **Lücke** = genannte Maßnahmen minus Rücklage. Ist sie positiv, sind Sonderumlage oder höheres Hausgeld
  wahrscheinlich: Finanzierungsbeschluss und Kaufvertrag prüfen (wer zahlt beschlossene Umlagen?).
- Bewertet wird mit denselben Faustwerten wie bei eigenen Angaben (Rücklage je m², Zuführung je m² und Jahr). Was du
  im Formular selbst einträgst, hat Vorrang.
- Gesperrt gesetzte Ziffern in Wirtschaftsplänen („1  8  0 . 0 0 0“) werden zusammengeführt.
- **Zuführung je Wohnung:** Aus einem **Einzelwirtschaftsplan** oder einer **Einzelabrechnung** („Ihr Anteil“) nimmt
  das Tool den Anteil deiner Wohnung (in einer Zeile „Gesamt | Anteil“ den letzten Betrag) und trägt ihn als
  *WEG-Zuführung €* pro Monat ein. Steht nur die Summe der WEG da, rechnet es nach Miteigentumsanteil herunter, wenn
  MEA der Wohnung und Gesamt-MEA bekannt sind – nie grob nach Kopfanteil. Nur bei genau einer Wohnung und nur, wenn
  das Feld leer ist. Danach verschwindet „Zuführung Erhaltungsrücklage klären“ aus *Nächster Schritt*.
- **Gebäudemerkmale aus Protokollen, Abrechnungen und Exposé:** Aufzug (z. B. „Aufzugswartung“, „Aufzugsnotruf“ –
  nicht „Einbau eines Aufzugs“), Denkmalschutz, Erhaltungssatzung, Sanierungsgebiet. „Ja“ nur bei Beleg ohne
  Verneinung, „nein“ nur bei ausdrücklichem „kein …“/„nicht …“. Widersprechen sich Unterlagen, bleibt das Feld
  *unbekannt*. Ein Sanierungsvermerk im Grundbuch setzt *Sanierungsgebiet: ja*. Eigene Angaben werden nie
  überschrieben; Abweichungen kommen als Hinweis.

### Unterlagen liegen vor, werden aber als „fehlt“ gezeigt?

- **Typ falsch erkannt:** Unter *Meine Immobilien → Objektakte → Unterlagen* steht jede Datei mit ihrem **Typ**. Ist
  z. B. die Jahresabrechnung als *Wirtschaftsplan* oder *WEG-Protokoll* erkannt, in der Spalte **Typ** korrigieren –
  die Pflichtunterlagen zählen sofort richtig. Eine von Hand gesetzte Art bleibt erhalten.
- **Unterlagen neu auswerten:** Knopf darunter. Liest alle gespeicherten Dateien mit der aktuellen Erkennung neu
  (z. B. nach einem Update) und ergänzt nur leere Felder – Miete aus dem Mietvertrag, Zuführung, Erbbaurecht,
  Aufzug, Denkmal usw. Eigene Werte bleiben.
- **Gescannte PDFs** (kein Text) erkennt das Tool am Dateinamen und nennt eingescannte Seiten, kann aber nichts
  daraus lesen. Dann über *KI über claude.ai* auswerten lassen – die Antwort füllt dieselben Felder.
- **Jahresabrechnung** erkennt das Tool an „Jahresabrechnung“, „Hausgeldabrechnung“, „Einzelabrechnung“,
  „Abrechnungszeitraum“, „Abrechnungsspitze“, „Verteilerschlüssel“ – und an Dateinamen wie „HGA 2024“, „JA 2023“.

### Warum steht die Miete noch auf „angenommen“, obwohl der Mietvertrag da ist?

Die Miete gilt als **belegt**, wenn für jede vermietete Wohnung die Kaltmiete feststeht. Der Mietvertrag füllt sie nur,
wenn das Feld leer ist, oder bestätigt sie, wenn sie gleich ist. Gründe für „angenommen“:
- **Scan ohne Text** – das Tool meldet das beim Einlesen; Kaltmiete und Mietart unter *Einheiten* eintragen.
- **Andere Miete im Objekt** (z. B. aus dem Exposé) – es erscheint „im Objekt stehen … – bitte prüfen“; nichts wird
  überschrieben. Ist die Miete im Objekt genau Kaltmiete + Vorauszahlungen laut Vertrag, erkennt das Tool jetzt die
  **Warmmiete** und trägt Mietart *warm* und die Nebenkosten ein.
- **Mietart „unklar“** – in der Einheiten-Tabelle *kalt* wählen.
In *Nächste Aktionen* steht dann „Mietvertrag liegt vor – Kaltmiete und Mietart unter Einheiten bestätigen“ statt
„Mietverträge anfordern“.

## Energieklasse und Grundbuch

**Energieklasse:** Steht im Energieausweis ausdrücklich eine Klasse („Energieeffizienzklasse D“), wird sie
übernommen. Sonst leitet das Tool sie aus dem Endenergie-Kennwert ab, nach den Grenzen des GEG (Anlage 10):

| Klasse | A+ | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| kWh/(m²a) unter | 30 | 50 | 75 | 100 | 130 | 160 | 200 | 250 | ab 250 |

Eine abgeleitete Klasse ist so gekennzeichnet („aus dem Kennwert abgeleitet“) – Bedarfs- und Verbrauchsausweis
können abweichen. Zu sehen unter *Analyse → Übersicht* (Kasten **Objekt**) und in *Stärken & Risiken*.

**Grundbuchauszug:** Aus einem Auszug mit Text liest das Tool, aus Scans Claude über *KI über claude.ai*:
- **Erbbaurecht** („Erbbaugrundbuch“, „Wohnungserbbaugrundbuch“ oder Erbbaurecht in Abt. II) – füllt das Feld
  *Erbbaurecht* nur, wenn es leer ist.
- **Volleigentum:** Steht im Kopf des Auszugs „Wohnungsgrundbuch“ oder „Teileigentumsgrundbuch“ und kein
  Erbbaurecht, trägt das Tool *Erbbaurecht: nein* ein. Findet sich keines von beiden, bleibt das Feld leer (nie
  automatisch „nein“) und die Datenqualität meldet „Kopf des Auszugs prüfen“.
- **Abteilung II** (Lasten): Nießbrauch und Wohnungsrecht (kritisch), Vorkaufsrecht, Wege- und Leitungsrecht,
  Dienstbarkeiten, Reallasten, Vormerkungen – jeweils mit der Textzeile. Steht „gelöscht“ in der Zeile, ist der
  Eintrag als „evtl. gelöscht“ markiert.
- **Vermerke:** Zwangsversteigerung, Zwangsverwaltung, Insolvenz (kritisch), Sanierung, Umlegung.
- **Abteilung III:** Summe der Grundschulden – Hinweis, dass sie zum Kauf gelöscht oder abgelöst werden müssen.

Alles erscheint unter *Stärken & Risiken → Recht & Lasten*. Der Auszug selbst bleibt verbindlich; Rechte in Abt. II
mit dem Notar besprechen.

## Erhaltungssatzung und Sanierungsgebiet (Städtebaurecht)

Zwei Regeln der Gemeinde, die im Exposé selten stehen, aber Modernisierung, Umwandlung und Verkauf einschränken. Im
Formular unter *Objekt erfassen* je **ja / nein / unbekannt**; steht es im Exposé („liegt im Sanierungsgebiet“,
„kein Milieuschutzgebiet“), übernimmt das Tool den Wert mit Beleg. Widersprüchliche Angaben bleiben *unbekannt*.

| Regel | Was sie bedeutet | Was das Tool macht |
|---|---|---|
| **Erhaltungs-/Milieuschutzsatzung** (§ 172 BauGB) | Rückbau, Umbau, Nutzungsänderung und Umwandlung in Eigentumswohnungen brauchen eine Genehmigung; aufwendige Modernisierung (Grundriss, zweites Bad) kann versagt werden | Hinweis unter *Stärken & Risiken*: Mieterhöhung nach Modernisierung nicht fest einplanen |
| **Sanierungsgebiet** (§ 142 BauGB) | Kaufvertrag, Grundschuld und Bauvorhaben genehmigungspflichtig (§ 144); nach Abschluss kann ein **Ausgleichsbetrag** fällig werden (§ 154); erhöhte Abschreibung (§ 7h EStG) nur mit Bescheinigung der Gemeinde | Hinweis unter *Stärken & Risiken*: Ausgleichsbetrag im Kaufvertrag regeln |
| **unbekannt** | noch nicht geklärt | offener Punkt (Fragezeichen) „… noch nicht geprüft“ und Checklistenpunkt *Auskunft der Gemeinde* |

Auskunft gibt das Stadtplanungs- oder Bauamt der Gemeinde; ein Sanierungsvermerk steht in Abteilung II des
Grundbuchs. Beides fließt **nicht** in Rendite oder Kauf-Ampel ein – es sind Prüfhinweise, keine Rechenwerte.
Die Risikosuche in Dokumenten meldet die Stichworte (Erhaltungssatzung, Milieuschutz, Sanierungsvermerk,
Ausgleichsbetrag) ebenfalls.

## WEG & Sonderumlagen

Unter **Analyse → Technik & WEG → WEG & Sonderumlagen** trägst du Maßnahmen aus den Eigentümerversammlungen ein
(Dach, Fassade, Heizung …) – mit Status (geplant, beschlossen, angefochten, abgelehnt, erledigt), Beschlussdatum,
Fälligkeit und Beleg (z. B. „Protokoll 12.05.2025, TOP 3“). Das Tool rechnet den Anteil deines Objekts:

> Anteil = (Kosten gesamt − Entnahme aus der Erhaltungsrücklage) × Anteil laut Verteilungsschlüssel
> Beispiel: (200.000 € − 50.000 €) × 20 % (200/1.000 MEA) = **30.000 €**

- Schlüssel: Miteigentumsanteile (MEA), Anzahl Einheiten, Fläche oder ein abweichender Prozentsatz laut Beschluss.
- Fehlen Kosten oder Schlüsselwerte, bleibt der Betrag **unbekannt** (nicht 0).
- „Käufer zahlt“ abhaken oder abwählen, sobald der Kaufvertrag das regelt; Maßnahmen, die der Verkäufer trägt,
  zählen nicht in deine Liquiditätslücke.
- **Liquiditätslücke** = deine Anteile minus Liquiditätsreserve (Seitenleiste der Analyse → Finanzierung).
- Sonderumlagen mit Betrag aus hochgeladenen Protokollen lassen sich per Knopf als Entwurf übernehmen.
- Ergebnisse erscheinen auch unter **Analyse → Stärken & Risiken**.

## KI kostenlos über dein Claude-Abo

Das Tool schreibt einen fertigen Auftragstext. Du kopierst ihn auf **claude.ai** in einen neuen Chat, hängst
Exposé oder Unterlagen an und kopierst Claudes Antwort zurück ins Tool → **Übernehmen**. Das läuft über dein
normales Abo, **ohne Zusatzkosten**. Es gibt drei Aufträge:
- *Objekt erfassen → KI über claude.ai*: **Exposé → Objektdaten** (inkl. Einzelmieten) und
  **Unterlagen → Risiken** (WEG-Protokolle, Wirtschaftsplan …).
- *Analyse → Lage → Recherche kostenlos über claude.ai*: Mietspiegel, Angebotsmieten, Leerstand, Arbeitsmarkt
  mit Quellen (auf claude.ai die Websuche eingeschaltet lassen).

Die Antwort wird gegen dasselbe Format geprüft; passt sie nicht, zeigt das Tool, welches Feld fehlt.

## Amtliche Statistik (Regionaldatenbank) – optional, kostenlos

1. **https://www.regionalstatistik.de/genesis/online** öffnen → oben **„Anmeldung“** → **„Registrierung“** →
   Formular ausfüllen → E-Mail bestätigen.
2. Im Tool unter **Einstellungen → Live-Abgleich** einfach **Nutzername und Passwort** eintragen. Das genügt
   laut offizieller Anleitung der Statistikämter.
3. Alternativ der persönliche Token: Er steht nach der Anmeldung auf regionalstatistik.de im Fenster
   „Webservice-Schnittstelle (API)“.

`statistikportal.de` ist nur die gemeinsame Startseite der Statistikämter – das Konto brauchst du auf
regionalstatistik.de.

## Live-Abgleich und KI

- **Automatisch und kostenlos:** Gemeinde, Bundesland und Gemeindeschlüssel (OpenStreetMap), Einwohner-Zeitreihe
  (Wikidata), Umfeld im Umkreis (OpenStreetMap). Die Daten werden gespeichert und nach 30 Tagen automatisch
  erneuert; „Jetzt aktualisieren“ holt sie sofort neu. Das Einwohner-Diagramm zeigt die letzten 30 Jahre bis zum
  jüngsten Wert – Wikidata führt für alte Städte auch historische Schätzungen (Köln ab dem Jahr 50), die die
  Entwicklung sonst zu einer flachen Linie stauchen würden. Die 5- und 10-Jahres-Entwicklung ist davon unberührt.
- **Bauzinsen (Bundesbank, kostenlos):** Durchschnittliche Effektivzinsen für neue Wohnungsbaukredite je
  Zinsbindung, im Bereich *Finanzierung* neben deinem Sollzins (siehe „Ist mein Zins marktüblich?“). Übertragen
  wird nichts über dich oder das Objekt.
- **Bodenrichtwert (amtlich, kostenlos):** Im Bereich *Lage* unter „Bodenrichtwert (amtlich, BORIS)“. Das Tool fragt
  den Kartendienst des Landes am Objektpunkt ab; übertragen werden nur die Koordinaten. Angebunden sind
  **Sachsen**, **Nordrhein-Westfalen**, **Niedersachsen**, **Berlin**, **Brandenburg**, **Hessen**,
  **Rheinland-Pfalz**, **Sachsen-Anhalt**, **Mecklenburg-Vorpommern** und **Thüringen** (13 von 16 Ländern). Weitere
  Länder lassen sich in `config/defaults.json → bodenrichtwerte` ergänzen.

  | Land | Warum (noch) nicht angebunden |
  |---|---|
  | Hamburg | Dienst liefert lagetypische Richtwerte je Normgrundstück statt Zonenwerten – im Portal geoportal-hamburg.de nachsehen |
  | Bayern | BORIS-Bayern ist kostenpflichtig – Auskunft beim örtlichen Gutachterausschuss |
  | Baden-Württemberg | kein landesweiter frei abfragbarer Dienst – Gutachterausschuss der Gemeinde fragen |
  | Bremen | kein frei abfragbarer Dienst gefunden (frühere Dienste beim LGLN abgeschaltet) – Wert in Immobilienmarkt.NI nachsehen |
  | Saarland | Nutzungsbedingungen erlauben nur das Ansehen im Geoportal Saarland, keine Abfrage durch andere Anwendungen – Wert im Geoportal Saarland nachsehen |
  | Schleswig-Holstein | Kartendienst nur nach Registrierung und schriftlicher Vereinbarung mit dem LVermGeo SH – Wert im DigitalerAtlasNord nachsehen |

  - **Rheinland-Pfalz** liefert im freien Basisdienst nur Wert, Stichtag, Nutzungsart, Entwicklungs- und
    Beitragszustand als Kürzel (z. B. „B“, „bf“); den Premiumdienst mit allen Merkmalen gibt es nur mit Konto.
  - **Hessen** und **Thüringen** liefern Acker- und Waldzonen in derselben Ebene; das Tool zeigt nur Bauland-Zonen.
    In Hessen stehen bei Ackerland teils mehrere Werte in einem Text („Acker: 0,90 EUR/m²; Grünland: …“) – das
    Tool rechnet dann nicht damit, sondern zeigt den Text.
  - Manche Länder (NRW, Niedersachsen, Brandenburg, Sachsen-Anhalt) liefern Entwicklungs- und Beitragszustand nur als Schlüssel der
    Vermessungsverwaltung. Das Tool zeigt dann z. B. „Schlüssel 1“ statt eines geratenen Klartextes – die Bedeutung
    steht in der Erläuterung des Gutachterausschusses (Link beim Wert, sofern geliefert).
  - Gesucht wird vom laufenden Jahr bis zu 4 Jahre zurück, weil manche Gutachterausschüsse (z. B. Landkreis Zwickau)
    nur alle zwei Jahre veröffentlichen. Der **Stichtag** steht immer dabei.
  - Der Wert gilt für eine ganze Zone und unbebautes Land – nicht für dein Grundstück. Er hilft, den
    **Bodenwertanteil** für die Kaufpreisaufteilung (AfA) zu prüfen: Bodenrichtwert × Grundstücksfläche ×
    Miteigentumsanteil. In die Rendite fließt er nicht ein.
  - **In Marktwert übernehmen:** Bei genau einem Treffer mit Zahlenwert speichert der Knopf Wert, Stichtag und
    Quelle (mit Zonennummer) unter *Marktwert → Grundlagen erfassen*. Liegen mehrere Zonen am Punkt, trägst du den
    passenden Wert dort von Hand ein.
  - Kein Wert heißt: Am Punkt liegt keine Bauland-Zone oder die Koordinaten sind ungenau. Dann auf der Karte im
    Portal des Landes (bodenrichtwerte-boris.de) nachsehen.
- **Hochwasser (amtlich, kostenlos):** Im Bereich *Lage* unter „Hochwasser: Überschwemmungsgebiete (amtlich)“. Das
  Tool fragt an den Objektkoordinaten zwei Arten von Kartendiensten ab:
  - **Bundesweit** die **Hochwassergefahrenkarten** nach EU-Hochwasserrisikomanagement-Richtlinie (§ 74 WHG): Die
    Länder erstellen sie, die Bundesanstalt für Gewässerkunde (BfG) führt sie für ganz Deutschland zusammen. Sie
    zeigen, was bei häufigem Hochwasser, bei einem 100-jährlichen Hochwasser (HQ100) und bei Extremhochwasser
    überflutet wird – für Flüsse und für die Küste. Sie zeigen die **Gefahr**, nicht die rechtliche Festsetzung.
    Eine Lizenz nennt der Dienst nicht; die Karten sind nach § 79 WHG zu veröffentlichen. Als Quelle steht „BfG /
    zuständige Behörden der Länder“ dabei.
  - **Je Land zusätzlich** die rechtlich **festgesetzten** und die **überschwemmungsgefährdeten** Gebiete, bisher für
    **Sachsen** (Landesamt für Umwelt, Landwirtschaft und Geologie). Weitere Länder in
    `config/defaults.json → hochwasser`.

  Das Ergebnis nennt die schwerste betroffene Art:

  | Ergebnis | Stufe | Bedeutung |
  |---|---|---|
  | ✗ festgesetztes Überschwemmungsgebiet | hoch | Objekt liegt in einem festgesetzten Überschwemmungsgebiet – Bau- und Nutzungsbeschränkungen (§ 78 WHG), Elementarversicherung und Finanzierung vorab klären. |
  | ✗ HQhäufig | hoch | Objekt liegt in der Überflutungsfläche eines häufigen Hochwassers (HQhäufig, Hochwassergefahrenkarte) – wiederkehrende Überflutung wahrscheinlich; Festsetzung als Überschwemmungsgebiet (§ 76 und § 78 WHG), Elementarversicherung und Finanzierung vorab klären. |
  | ✗ HQ100 | hoch | Objekt liegt in der Überflutungsfläche eines 100-jährlichen Hochwassers (HQ100, Hochwassergefahrenkarte) – solche Flächen sind in der Regel als Überschwemmungsgebiet festzusetzen (§ 76 WHG, dann Beschränkungen nach § 78 WHG); Festsetzung bei der unteren Wasserbehörde, Elementarversicherung und Finanzierung vorab klären. |
  | ✗ Küste, häufig oder mittel | hoch | Objekt liegt in der Überflutungsfläche eines Küstenhochwassers mittlerer Wahrscheinlichkeit (Hochwassergefahrenkarte) – Deichlage, Elementarversicherung und Finanzierung vorab klären. |
  | ! überschwemmungsgefährdetes Gebiet | mittel | Objekt liegt in einem überschwemmungsgefährdeten Gebiet – bei Extremhochwasser oder Versagen von Schutzanlagen überflutbar; Elementarversicherung und Bauweise (Keller, Haustechnik) prüfen. |
  | ! HQextrem | mittel | Objekt wird erst bei Extremhochwasser überflutet (HQextrem, Hochwassergefahrenkarte), etwa bei Versagen von Schutzanlagen – Elementarversicherung und Bauweise (Keller, Haustechnik) prüfen. |
  | ! Küste, extrem | mittel | Objekt wird erst bei extremem Küstenhochwasser überflutet (Hochwassergefahrenkarte), etwa bei Deichversagen – Elementarversicherung und Bauweise (Keller, Haustechnik) prüfen. |
  | ✓ kein Gebiet | unauffällig | Am Objektpunkt kein Überschwemmungsgebiet und keine Überflutungsfläche der Hochwassergefahrenkarten verzeichnet – Starkregen und Grundwasser sind damit nicht beurteilt. |

  In *Stärken & Risiken* und in der Entscheidung steht bei „hoch“: Objekt liegt in einem Überschwemmungsgebiet (festgesetzt oder bei 100-jährlichem Hochwasser überflutet) – Bau- und Nutzungsbeschränkungen (§ 78 WHG), Elementarversicherung und Finanzierung vorab klären. Bei „mittel“:
  Objekt liegt in einem überschwemmungsgefährdeten Gebiet oder wird bei Extremhochwasser überflutet – Elementarversicherung und Bauweise (Keller, Haustechnik) prüfen.

  - Je Treffer nennt das Tool, was der Dienst liefert: beim Landesdienst Gewässer und Gebietsnummer, bei den
    Gefahrenkarten das Wiederkehrintervall (z. B. „100 Jahre“), ob Schutzanlagen berücksichtigt sind und den
    Kartenstand. Einzelne Abfragen der Gefahrenkarten schlagen gelegentlich fehl; das Tool versucht es dann bis zu
    2 weitere Male.
  - Genannt werden Gewässer und Gebietsnummer – damit kannst du bei der unteren Wasserbehörde nachfragen.
    Verbindlich ist deren Auskunft, nicht das Tool.
  - Ist der Dienst nicht erreichbar, steht ein Hinweis da – das heißt **nicht**, dass keine Gefahr besteht.
  - Abgefragt wird ein Punkt (die Koordinaten). Liegt das Grundstück am Rand eines Gebiets, auf der Karte im
    Umweltportal des Landes nachsehen.
  - **In der Bewertung:** Ein Ergebnis „hoch“ oder „mittel“ erscheint als Risiko in *Stärken & Risiken*,
    in der Entscheidung und im Memorandum und zählt als Risikohinweis bei der Note „Investitionssicherheit“. „Kein
    Gebiet“ oder „nicht abgefragt“ ändern nichts. Maßgeblich ist der zuletzt gespeicherte Live-Abgleich – nach
    einem neuen Abgleich rechnet die Analyse mit dem neuen Ergebnis.
- **Optional mit API-Schlüssel (kostenpflichtig, nicht nötig):** automatische KI-Auslese von Exposés und KI-Standortrecherche per
  Websuche (Mietspiegel, Angebotsmieten, Zensus, Leerstand, Arbeitslosigkeit) – immer mit Quelle. Den Schlüssel
  bekommst du unter console.anthropic.com; am besten als Umgebungsvariable `ANTHROPIC_API_KEY` setzen.
  Die API wird getrennt vom Claude-Abo nach Verbrauch abgerechnet (Guthaben vorab aufladen, Ausgabenlimit
  einstellbar). Grobe Richtwerte: **Exposé-Auslese ca. 0,05–0,30 €** (je nach Seitenzahl, Scans teurer),
  **Standortrecherche ca. 0,30–1 €** (mehrere Websuchen plus gelesene Seiten). Ergebnisse werden gespeichert,
  eine Recherche je Standort reicht in der Regel für Monate.
- **Regionalstatistik (regionalstatistik.de):** mit kostenlosem Konto (Nutzername/Passwort oder Token)
  Arbeitslosenquote, Wohnungsbestand und Neubau des Kreises – siehe „Regionalstatistik“ oben. Zugangsdaten nur auf
  dem eigenen PC eintragen, nie in einen Chat oder ins Repository. Dauerhaft über die Umgebungsvariablen
  `GENESIS_USER` und `GENESIS_PASSWORD` (oder `GENESIS_TOKEN`), sonst je Sitzung unter *Einstellungen*.
- Mietportale (ImmoScout24 usw.) werden **nicht** automatisch ausgelesen – sie sperren das und verbieten es meist.
- Übertragen werden nur Ort/Adresse bzw. Exposé-Unterlagen – nie dein Steuerprofil.

## Aktualität

Rechts- und Steuerparameter haben ein Stand-Datum (Einstellungen). Ist es älter als 90 Tage, erscheint links
eine Warnung. Alle drei Monate prüft eine geplante Claude-Aufgabe das Repository auf Änderungen (Grunderwerbsteuer,
Einkommensteuertarif, AfA, Mietrecht, Checklisten) und auf neue amtliche Daten (z. B. neue Zensus-Ergebnisse);
Anpassungen kommen als Pull Request, den du prüfst und mergst.

**Tarifjahr 2027:** Unter *Einstellungen → Steuerprofil* kannst du 2027 wählen. Die Einkommensteuerreform 2027
(Grundfreibetrag 12.564 €, neue Spitzensteuerstufe) ist bisher nur ein Regierungsentwurf und noch nicht verkündet.
Bis zur Verkündung gilt der Tarif 2026 weiter, deshalb rechnet das Tool für 2027 mit dem Tarif 2026. Das steht
als Hinweis beim Tarifjahr und im Bereich *Steuern* der Analyse. Sobald das Gesetz verkündet ist, kommen die neuen
Werte per Pull Request.

**Gibt es neuere Lagedaten als den Zensus 2022?** Der Zensus ist eine Vollerhebung, die nur etwa alle zehn Jahre
stattfindet (nächster voraussichtlich 2031). Kleinräumige amtliche Mieten im 100-m-Raster gibt es daher nur für 2022.
Jährlich aktualisiert, aber nur je Gemeinde bzw. Kreis, sind z. B. Einwohner (Wikidata/Statistikämter),
Arbeitslosenquote, Baufertigstellungen und Wohnungsbestand (Regionalstatistik mit eigenem Konto) sowie
Angebotsmieten aus Mietspiegeln und der KI-Recherche.

## Schnittstelle für andere Programme und KI

Für Fortgeschrittene: Das Tool rechnet auch ohne Oberfläche. Eine JSON-Datei mit dem Objekt (und auf Wunsch nur den
Annahmen, die vom Standard abweichen) geht rein, das komplette Ergebnis kommt als JSON heraus:

```
python -m realestate.api eingabe.json
```

- **Eingabe:** `objekt` (Pflicht, Aufbau wie im JSON-Export unter *objekt*), `annahmen` (optional, nur Abweichungen,
  z. B. `{"financing": {"sollzins": 0.04, "finanzierungsmodus": "voll"}}`) und `szenarien` (optional, eigene Werte wie
  im Investmentrechner).
- **Ausgabe:** Versionen (App, Modell, Schnittstelle), die vollständigen Eingaben mit ergänzten Standardwerten,
  Finanzierung (Modus, Eigenkapital, Darlehen), alle Kennzahlen mit Formel und Eingangswerten, Meilensteine,
  Szenario-Matrix IST/SOLL × Best/Base/Worst, Langfristvergleich, Befunde und Warnungen.
- **Gleiche Zahlen wie die App:** Die Schnittstelle nutzt dieselbe Rechnung; ein Test vergleicht sie mit Analyse,
  Investmentrechner, Langfristvergleich und Export.
- **Ungültige Eingaben** (z. B. Text statt Zahl, unbekannter Finanzierungsmodus) werden mit Feld und Grund gemeldet;
  gerechnet wird dann nicht. Es wird nichts gespeichert, nichts aus dem Netz geladen und nichts verschickt.

## Wie werden neue Programmstände geprüft?

Auf GitHub laufen bei neuen Pull Requests automatische Tests und ein Browser-Rundgang.
Für größere oder besonders wichtige Änderungen gibt es zusätzlich drei optionale KI-Prüfer für Code,
Tests und fachliche Rechenregeln. Ihre Verbesserungsvorschläge stehen am jeweiligen Pull Request.
Fehlende oder abgebrochene Prüfungen werden als unvollständig gekennzeichnet.
Die Entscheidung über die Übernahme bleibt beim Menschen. Die KI prüft Repository-Code und Testdaten;
deine lokale Immobiliendatenbank und persönlichen Unterlagen gehören nicht in diese Prüfung.
Die Einrichtung ist in [der Agentenübersicht](https://github.com/reinickenico-jpg/Immobilien-Tool/blob/main/docs/AGENTEN.md) beschrieben.

## Häufige Fragen

- **Kann das Tool Preise aus Homeday, ImmoScout24 & Co. abrufen?** Nein. Preisportale haben keine freie
  Schnittstelle und verbieten das automatische Auslesen meist; das Tool nutzt nur amtliche, öffentliche oder von dir
  lizenzierte Quellen. Außerdem sind die Portalwerte (z. B. Homeday-Preisatlas) **Schätzungen** aus Angebots- und
  Modelldaten, keine tatsächlich gezahlten Kaufpreise. Als grobe Orientierung kannst du sie **von Hand** eintragen,
  unter *Entscheidung → Marktwert → Grundlagen erfassen*:
  - **Kaufpreis je m²** als Vergleichspreis der Art *Angebot*, Quelle z. B. „Homeday Preisatlas, Leipzig-Gohlis“
    und das Datum, an dem du nachgesehen hast. Angebote bekommen automatisch 10 % Abschlag; echte Kaufpreise
    (*Transaktion*, z. B. aus dem Grundstücksmarktbericht) gehen immer vor.
  - **Miete je m²** ins Feld *Marktmiete €/m²*. Für Mieterhöhungen zählt rechtlich die ortsübliche
    Vergleichsmiete (Mietspiegel, Gutachten oder drei Vergleichswohnungen, § 558a BGB), nicht ein Portalwert.
- **Brauche ich für BORIS (Bodenrichtwerte) eine Anmeldung?** Nein. In 13 Ländern holt der Live-Abgleich den
  Bodenrichtwert ohne Konto (übertragen werden nur die Koordinaten). Ausnahmen: Bayern kostenpflichtig (örtlicher
  Gutachterausschuss), Schleswig-Holstein nur mit Registrierung und Vereinbarung (Wert im DigitalerAtlasNord
  ansehen), Saarland nur Ansehen im Geoportal, Hamburg mit abweichendem Modell, Bremen ohne freien Dienst,
  Baden-Württemberg ohne landesweiten Dienst. Ansehen kannst du die Werte in den meisten Ländern kostenlos auf
  boris.de; dann mit Stichtag unter *Grundlagen erfassen* eintragen.
- **„Provision unbekannt – keine Erwerbskosten?“** Absichtlich: Unbekanntes wird nicht als 0 gerechnet. Provision
  eintragen oder in der Seitenleiste ein Provisions-Szenario aktivieren.
- **Warum sind die Einzelmieten nach dem Import leer?** Steht im Exposé nur eine Gesamtmiete für mehrere
  Wohnungen, verteilt das Tool sie nicht auf gut Glück. Die Gesamtmiete steht unter „Miete lt. Inserat“; die
  Einzelmieten aus Mieterliste/Mietverträgen in der Tabelle „Einheiten“ eintragen. Sind die Wohnungen im Exposé
  nummeriert (WE 1, WE 2 …) mit eigener Kaltmiete, werden sie automatisch zugeordnet.
- **„Mietart unklar“?** Das Exposé sagt nicht eindeutig, ob kalt oder warm. Beim Makler nachfragen; bis dahin
  rechnet das Tool mit einer Warnung so, als wäre es kalt (abschaltbar).
- **Warum fehlt die Karte?** Ohne Internet oder ohne Koordinaten. Unter *Objekt erfassen* „Adresse auflösen“.
- **„Adresssuche unsicher … PLZ … statt …“?** Die Suche hat etwas anderes gefunden als deine Adresse (z. B. ein
  Geschäft namens „Markt 1“ in einem anderen Stadtteil). Das Tool übernimmt diese Koordinaten dann nicht. Trag sie
  unter *Koordinaten* von Hand ein, z. B. per Rechtsklick in einer Online-Karte.
- **Wo sind meine Daten?** Windows-Programm: `C:\Users\<Name>\Immobilien-Tool\daten`; aus dem Quellcode:
  `data/local/`. Nie ins Repository hochladen.
- **Kann ich das Tool am Handy im Browser öffnen?** Nein, nur am PC, auf dem es läuft. Das Windows-Programm ist
  absichtlich nur auf diesem Rechner erreichbar (`localhost`), weil das Tool kein Passwort hat und deine Objekt- und
  Finanzdaten sonst jeder im selben Netz sehen könnte. Die Oberfläche passt sich zwar an schmale Bildschirme an, ein
  Zugang vom Handy ist aber nicht vorgesehen.
