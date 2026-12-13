# Agenten und automatische Codeprüfung

Nach einem Push zu einem offenen Pull Request bewertet der Workflow **Agentenprüfung** den gesamten PR-Diff.
Die vorhandenen Workflows **Tests** und **UI Browser** laufen weiterhin bei jedem PR.

## Wo finde ich was?

| Bestandteil | Datei / Ansicht |
|---|---|
| Code-Reviewer | [.claude/agents/code-reviewer.md](../.claude/agents/code-reviewer.md) |
| Test-Agent | [.claude/agents/test-agent.md](../.claude/agents/test-agent.md) |
| Fachlogik-Prüfer | [.claude/agents/fachlogik-pruefer.md](../.claude/agents/fachlogik-pruefer.md) |
| Skill: Code prüfen | [pruefe-code/SKILL.md](../.claude/skills/pruefe-code/SKILL.md) |
| Skill: Tests prüfen | [pruefe-tests/SKILL.md](../.claude/skills/pruefe-tests/SKILL.md) |
| Skill: Fachlogik prüfen | [pruefe-fachlogik/SKILL.md](../.claude/skills/pruefe-fachlogik/SKILL.md) |
| Auslöser, Jobs, Berechtigungen und Budget | [agent-review.yml](../.github/workflows/agent-review.yml) |
| Schwellen, kritische Dateien und Bericht | [scripts/agent_review.py](../scripts/agent_review.py) |
| Laufende und vergangene Prüfungen | [GitHub Actions](https://github.com/reinickenico-jpg/Immobilien-Tool/actions/workflows/agent-review.yml) |

Ein Agent beschreibt Aufgabe, Modell und Werkzeuge. Sein Feld `skills` nennt die Prüfanleitung.
Die drei Agenten verwenden Sonnet in getrennten Kontexten; das ist keine Garantie unabhängiger Urteile.
In Claude Code kannst du sie namentlich beauftragen, z. B. „Nutze den fachlogik-pruefer für diese Änderung“.
`/skills` zeigt geladene Skills; `/pruefe-code`, `/pruefe-tests` und `/pruefe-fachlogik` rufen sie direkt auf.
Persönliche Konfigurationen in `~/.claude/` gelten nicht automatisch auf GitHub.

## Einmal aktivieren

1. Diesen Einrichtungs-PR nach erfolgreichem Check **Tests** mit einem Merge-Commit nach `main` übernehmen.
2. Unter **Settings → Secrets and variables → Actions → New repository secret** genau eine Zugangsdatenart
   hinterlegen: `ANTHROPIC_API_KEY` für API-Abrechnung oder `CLAUDE_CODE_OAUTH_TOKEN` für einen geeigneten
   Claude-Code-Token. Nie den Wert in Code, Kommentare oder einen Chat schreiben.
   Claude Code kann mit `/install-github-app` bei der Authentifizierung helfen. Die hier konfigurierten Läufe
   verwenden den normalen GitHub-Workflow-Token; eine zusätzliche GitHub-App ist dafür nicht erforderlich.
3. Unter **Actions → Agentenprüfung → Run workflow** den Branch `main` und die Nummer eines offenen PRs wählen.
   Der manuelle Start erzwingt die Prüfung auch bei einem kleinen Diff oder einem Draft.

Wenn beide Secrets vorhanden sind, wird der API-Key bevorzugt. Ohne Zugangsdaten startet kein KI-Aufruf.
Ist eine Agentenprüfung erforderlich, zeigt der gemeinsame Bericht den fehlenden Zugang als **unvollständig**;
der Abschlussjob schlägt dann fehl. Die normalen Tests bleiben separat verfügbar.
Für echte Modellaufrufe und die vollständige GitHub-Integration ist nach dem Hinterlegen der Zugangsdaten
ein erster Lauf nötig; Offline-Tests des Workflows ersetzen diesen Nachweis nicht.

## Wann starten die Agenten?

- Ab **300 hinzugefügten plus gelöschten Codezeilen** oder **10 geänderten Codedateien** im gesamten PR-Diff.
  Dokumentation zählt nicht als Code; ein Rename einer kritischen Datei bleibt kritisch.
- Immer bei Änderungen der in `scripts/agent_review.py` genannten Rechenmodule, Modelle, Speicherung und
  `config/defaults.json` sowie der Agentenkonfiguration.
- Manuell per Workflow-Start oder über das PR-Label **agent-review**. Ein gesetztes Label gilt auch für spätere Pushes.

Automatische KI-Läufe sind auf offene PRs von menschlichen Autoren aus Branches desselben Repositorys begrenzt.
Drafts, Forks und Bot-PRs lösen die normale CI, aber keine automatische KI-Prüfung aus.
Neue Pushes brechen ältere Agentenläufe desselben PRs ab. Vor dem Veröffentlichen prüft der Abschlussjob
noch einmal, ob der Bericht zum aktuellen PR-Commit gehört.

## Was passiert im Lauf?

```mermaid
flowchart TD
    P["Push zum Pull Request"] --> N["Vorhandene Tests und UI Browser"]
    P --> D{"Schwelle, kritische Datei oder manuell?"}
    D -->|Ja| C["Zusätzlicher Testjob ohne KI-Zugangsdaten"]
    C --> R["Code-Reviewer"]
    C --> T["Test-Agent"]
    C --> F["Fachlogik-Prüfer"]
    R --> B["Gemeinsamer Bericht"]
    T --> B
    F --> B
    N --> M["Menschliche Merge-Entscheidung"]
    B --> M
    D -->|Nein| M
```

Der zusätzliche Testjob führt Ruff, Formatprüfung, mypy und pytest mit Coverage aus und zeichnet alle Exitcodes
auf. Erst danach starten die drei KI-Läufe parallel. In CI dürfen alle drei nur Dateien lesen und durchsuchen.
Der Test-Agent bewertet die tatsächlichen Logs und schlägt fehlende Tests vor; vorgeschlagene Tests gelten
nicht als ausgeführt. Lokal kann der Test-Agent gezielte Tests mit Beispieldaten ausführen.
Der vorhandene Workflow **UI Browser** prüft die Oberfläche separat; die drei KI-Läufe führen keine visuelle
Screenshot-Prüfung durch.

Jeder Befund enthält Datei, Zeile, Auswirkung und Korrekturvorschlag. Die Ausgabe wird strukturell validiert;
fehlende Berichte, ungültige Dateiverweise und abgebrochene Modellläufe gelten als unvollständig.
Ein roter Testbeleg oder ein gemeldeter Blocker lässt den Abschlussjob fehlschlagen.
Ein grüner Abschluss bedeutet nur: alle vorgesehenen Belege liegen vor und es wurden keine Blocker gemeldet.
Die Agenten ändern keinen Code, erstellen keine Freigabe und mergen nichts.

## Wo sehe ich die Ergebnisse?

- Im Pull Request unter **Conversation**: ein gemeinsamer Bot-Kommentar mit den drei Berichten.
  Ein neuer Lauf aktualisiert denselben Kommentar.
- Unter **Checks / Actions → Agentenprüfung**: die drei einzeln benannten Prüfer, Testbelege, Fehler und
  der gemeinsame Bericht in der Zusammenfassung.
- In den Artefakten des Laufs: Prüfplan, Testlogs, JUnit-Ergebnis und validierte Agentenberichte (7 Tage).
  Vollständige Claude-Transkripte werden nicht als Artefakt veröffentlicht.

Die Agenten senden Repository-Code und Testbelege an Claude. Persönliche Immobilienunterlagen, lokale Datenbanken
und Zugangsdaten gehören nicht ins Repository und damit auch nicht in diese Prüfläufe.
Die fachliche Prüfung bewertet die Implementierung gegen den dokumentierten Modellstand; sie ersetzt keine
aktuelle amtliche Prüfung von Steuer- oder Rechtsparametern.

## Aufwand und Betrieb

Je Agent gelten höchstens 20 Turns, 20 Minuten Job-Laufzeit und die CLI-Budgetgrenze von 2 USD bei API-Nutzung.
Damit sind drei Modellläufe je zusätzlicher Prüfung vorgesehen. Die Modellbegrenzung ersetzt keine
anbieterweiten Ausgabenlimits; bei Abo-Authentifizierung gelten die jeweiligen Nutzungslimits.
Die normalen Tests laufen unabhängig davon. Schwellen und kritische Pfade stehen zentral im Python-Helfer.

Die Branch-Regeln unter GitHub **Settings → Rules / Branches** sollten mindestens den bestehenden Check
**Tests** vor einem Merge verlangen. Der neue KI-Check sollte erst nach einem erfolgreichen vollständigen Lauf
als Pflichtprüfung eingerichtet werden.

Rücknahme: den Workflow deaktivieren oder diesen Einrichtungs-Commit zurücknehmen. Es gibt keine Änderung
an der lokalen Immobiliendatenbank, den Rechenparametern oder der App-Version.

## Referenzen

- [Claude Code: eigene Agenten](https://code.claude.com/docs/en/sub-agents)
- [Claude Code: Skills](https://code.claude.com/docs/en/skills)
- [Offizielle Claude Code GitHub Action](https://github.com/anthropics/claude-code-action)
