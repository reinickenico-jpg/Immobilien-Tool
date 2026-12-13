---
name: pruefe-tests
description: Prüfe Tests und Testlücken des Immobilien-Tools bei neuen Funktionen, Fehlerkorrekturen und Refactorings. Nutze tatsächliche Prüfergebnisse und schlage gezielte Regressionstests vor.
---

# Tests prüfen

1. Lies Projektregeln, Diff, betroffene Tests und tests/conftest.py.
2. Ordne jedem geänderten Verhalten einen bestehenden oder fehlenden Test zu. Prüfe insbesondere None,
   Nullwerte, Grenzwerte, ungültige Eingaben, Netzfehler, widersprüchliche Daten und Datenbank-Kompatibilität.
3. Werte in CI .agent-review/checks/checks.json und die dort genannten Logs aus. Diese Prüfungen laufen in
   einem eigenen Job ohne KI-Zugangsdaten. Bezeichne fehlende, abgebrochene oder fehlgeschlagene Prüfungen so.
4. Führe lokal nur gezielte Tests mit erfundenen Daten aus; mocke Netzabrufe und isoliere IMMO_DATEN.
   Ändere während des Reviews weder Produktivcode noch vorhandene Tests. Schlage neue Tests als Text vor.
5. Gib je Testlücke Eingabe, erwartetes Verhalten und betroffene Funktion an. Hohe Coverage ersetzt keine
   Prüfung der Assertions. Screenshots allein belegen keine korrekte Berechnung.
6. Trenne tatsächlich ausgeführte Tests von vorgeschlagenen Tests. Verweise für den Browser-Rundgang auf den
   bestehenden GitHub-Workflow UI Browser; behaupte keine visuelle Prüfung, wenn sie nicht erfolgt ist.
