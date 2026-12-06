"""Texterkennung (OCR) für gescannte PDFs – kostenlos und lokal mit Tesseract.

Viele WEG-Protokolle sind eingescannt und haben keinen Text. Ist das freie Programm Tesseract installiert
(Windows: Installer der UB Mannheim, Linux: Paket ``tesseract-ocr-deu``), rendert das Tool die Seiten mit
pypdfium2 und liest den Text auf diesem Rechner aus. Es wird nichts hochgeladen und nichts bezahlt.
Ohne Tesseract bleibt alles wie bisher (Hinweis auf „KI über claude.ai“).

Ergebnisse werden je Datei im Speicher gehalten, damit eine Datei beim Einlesen nicht zweimal erkannt wird.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tempfile
from collections import OrderedDict
from pathlib import Path

from .config import load_defaults

MARKER = "[Texterkennung (OCR) – Zahlen bitte am Original prüfen]"
CACHE_MAX = 32  # zuletzt erkannte Dateien
WINDOWS_PFADE = (
    Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
    Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
    Path.home() / "AppData" / "Local" / "Programs" / "Tesseract-OCR" / "tesseract.exe",
)

_cache: OrderedDict[str, str] = OrderedDict()


def _cfg() -> dict:
    return load_defaults().get("ocr", {})


def tesseract_pfad() -> Path | None:
    """Einstellung → Umgebungsvariable IMMO_TESSERACT → PATH → übliche Windows-Ordner."""
    for kandidat in (_cfg().get("tesseract_pfad"), os.environ.get("IMMO_TESSERACT")):
        if kandidat and Path(kandidat).is_file():
            return Path(kandidat)
    gefunden = shutil.which("tesseract")
    if gefunden:
        return Path(gefunden)
    return next((p for p in WINDOWS_PFADE if p.is_file()), None)


def sprachen(pfad: Path) -> set[str]:
    try:
        r = subprocess.run([str(pfad), "--list-langs"], capture_output=True, text=True, timeout=20, check=False)
    except (OSError, subprocess.SubprocessError):
        return set()
    return {z.strip() for z in (r.stdout + r.stderr).splitlines()[1:] if z.strip()}


def status() -> tuple[bool, str]:
    """(bereit, Text für die Oberfläche)."""
    pfad = tesseract_pfad()
    if pfad is None:
        return False, "Texterkennung aus: Tesseract nicht gefunden (kostenlos installierbar, siehe Hilfe)."
    sprache = _cfg().get("sprache", "deu")
    if sprache not in sprachen(pfad):
        return False, f"Tesseract gefunden ({pfad}), aber das Sprachpaket „{sprache}“ fehlt."
    return True, f"Texterkennung bereit (Tesseract, Sprache {sprache})."


def pdf_erkennen(daten: bytes) -> str | None:
    """Text eines gescannten PDFs per OCR; None, wenn Tesseract fehlt oder nichts erkannt wurde.

    Fehler (beschädigtes PDF, Zeitlimit) führen zu None statt zum Abbruch – das Einlesen läuft weiter."""
    schluessel = hashlib.sha256(daten).hexdigest()
    if schluessel in _cache:
        _cache.move_to_end(schluessel)
        return _cache[schluessel] or None
    bereit, _ = status()
    if not bereit:
        return None
    cfg = _cfg()
    pfad = tesseract_pfad()
    try:
        import pypdfium2 as pdfium

        pdf = pdfium.PdfDocument(daten)
    except Exception:  # noqa: BLE001 – kaputtes/verschlüsseltes PDF: einfach kein OCR-Text
        return None
    teile: list[str] = []
    try:
        with tempfile.TemporaryDirectory() as tmp:
            for i in range(min(len(pdf), int(cfg.get("max_seiten", 40)))):
                bild = Path(tmp) / f"s{i}.png"
                pdf[i].render(scale=int(cfg.get("dpi", 300)) / 72).to_pil().save(bild)
                try:
                    r = subprocess.run(
                        [str(pfad), str(bild), "-", "-l", cfg.get("sprache", "deu")],
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        timeout=int(cfg.get("zeitlimit_seite_s", 60)),
                        check=False,
                    )
                except (OSError, subprocess.SubprocessError):
                    continue
                teile.append(r.stdout)
    finally:
        pdf.close()
    text = "\n".join(teile).strip()
    _cache[schluessel] = f"{MARKER}\n{text}" if text else ""
    while len(_cache) > CACHE_MAX:
        _cache.popitem(last=False)
    return _cache[schluessel] or None
