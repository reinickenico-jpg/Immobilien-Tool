"""Programm- und Datenordner – gleich für Quellcode-Start und gepacktes Windows-Programm.

- Programmordner: enthält app.py, VERSION, HILFE.md, config/, data/examples.json
  (im gepackten Programm der Entpack-Ordner von PyInstaller, ``sys._MEIPASS``).
- Datenordner: lokale Datenbank, hochgeladene Dokumente. Im gepackten Programm unter
  ``<Benutzerordner>/Immobilien-Tool/daten`` (bleibt bei Updates erhalten), beim Start aus dem Quellcode unter
  ``data/local``. Mit der Umgebungsvariable ``IMMO_DATEN`` frei wählbar.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "Immobilien-Tool"


def ist_gepackt() -> bool:
    return bool(getattr(sys, "frozen", False)) and hasattr(sys, "_MEIPASS")


def programmordner() -> Path:
    if ist_gepackt():
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parents[2]


def daten_ordner(anlegen: bool = True) -> Path:
    if os.environ.get("IMMO_DATEN"):
        ordner = Path(os.environ["IMMO_DATEN"]).expanduser()
    elif ist_gepackt():
        ordner = Path.home() / APP_NAME / "daten"
    else:
        ordner = programmordner() / "data" / "local"
    if anlegen:
        ordner.mkdir(parents=True, exist_ok=True)
    return ordner
