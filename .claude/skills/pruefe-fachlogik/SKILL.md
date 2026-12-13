---
name: pruefe-fachlogik
description: Prüfe geänderte Immobilienberechnungen und Defaults gegen die Projektspezifikation. Verwende diesen Ablauf bei Cashflow, Finanzierung, Steuern, Renditen, Prognosen und fehlenden Eingabewerten.
---

# Fachlogik prüfen

1. Lies docs/SPEZIFIKATION.md, die relevanten Defaults und betroffenen Rechenfunktionen samt Aufrufern.
2. Prüfe Einheiten, Monats-/Jahreswerte, Dezimalraten und Rundung erst bei der Anzeige. Verfolge Werte vom
   regulären Einstieg bis zu Tabellen, Diagrammen und Export, die dieselbe Berechnung verwenden sollen.
3. Prüfe IST-/SOLL-/Warm-/Kaltmiete, fehlende Werte, vollständige Erwerbsfinanzierung, doppelte Rücklagen,
   Tilgung versus Aufwand, WEG-Zuführungen, Nullzins, Null-Eigenkapital und Grenzfälle der Prognose.
4. Verwende fachliche Abnahmetests und bestehende Tests als Belege; kopiere keine zweite Formel als neue
   vermeintliche Wahrheit. Formuliere bei Abweichungen einen reproduzierbaren Fall.
5. Prüfe bei Regeländerungen auch model_version, parameter_stand und betroffene Doku. Werte Parameter nur
   gegen den angegebenen Modellstand; behaupte ohne amtliche Recherche keine aktuelle Rechtsprüfung.
6. Melde konkrete Abweichungen mit Datei, Zeile, Spezifikationsbezug und Korrekturvorschlag. Benenne offene
   Annahmen und Grenzen. Ändere keine Formeln oder Parameter während des Reviews.
