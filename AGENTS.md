# Arbeitsregeln

Lies CLAUDE.md, Prompt_Anweisung_Senior_Entwickler.md und docs/SPEZIFIKATION.md (fachliche Regeln).

- Keine persönlichen Daten, Exposés, Mietverträge oder Zugangsdaten ins Repository.
- Fachlogik in src/realestate ohne Streamlit-Aufrufe, Oberfläche nur in app.py.
- VERSION ist die einzige Versionsquelle.
- Nach funktionalen Änderungen HILFE.md, README.md und CHANGELOG.md im selben PR aktualisieren.
- Prüfen: ruff check ., ruff format --check ., python -m pytest; nach UI-Änderungen in der laufenden App prüfen.
- Senior-Review mit konkreten Befunden und tatsächlich ausgeführten Prüfungen. Unabhängigkeit nicht behaupten, wenn sie nicht gegeben ist.
- Arbeitsbranch, deutsche Commits, PR nach main; Merge-Commit erst bei grünem Check „Tests“.
