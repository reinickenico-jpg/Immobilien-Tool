"""Eigentum kaufen – Immobilienanalyse für Kapitalanleger."""

from __future__ import annotations

from .pfade import programmordner

_VERSION_FILE = programmordner() / "VERSION"


def _read_version() -> str:
    """Datei VERSION ist die einzige Quelle der App-Version."""
    try:
        return _VERSION_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return "0.0.0+unbekannt"


__version__ = _read_version()
