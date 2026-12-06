"""Quelltext der ganzen Oberfläche (app.py plus seiten/*.py) für Tests, die den Code durchsuchen."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI_DATEIEN = [ROOT / "app.py", *sorted((ROOT / "seiten").glob("*.py"))]


def ui_quelltext() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in UI_DATEIEN)
