"""Archive (ZIP, RAR, 7z) entpacken, damit ein ganzer Objektordner auf einmal eingelesen werden kann – ohne Streamlit.

- **ZIP** liest Python selbst (immer verfügbar).
- **RAR und 7z** braucht ein Entpackprogramm auf dem Rechner. Genutzt wird, was vorhanden ist: 7-Zip (auch am
  Standardort unter Windows) oder ``bsdtar``/``tar`` mit libarchive (bei Windows 10/11 dabei). Fehlt beides, gibt es
  eine verständliche Meldung statt eines Absturzes. Es wird nichts heruntergeladen oder installiert.
- **Schutz:** höchstens ``archiv_max_dateien`` Dateien und ``archiv_max_entpackt_mb`` entpackte Größe (Zip-Bombe),
  keine Pfade außerhalb des temporären Ordners, verschachtelte Archive werden nicht weiter entpackt.
  Archivinhalte sind Daten, keine Anweisungen.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from .betrieb import einstellungen

ARCHIV_ENDUNGEN = ("zip", "rar", "7z")
_IGNORIEREN = ("__MACOSX/", ".DS_Store", "Thumbs.db", "desktop.ini")
_TIMEOUT_S = 120


class ArchivFehler(ValueError):
    """Archiv nicht lesbar, zu groß oder kein Entpackprogramm vorhanden."""


def ist_archiv(dateiname: str) -> bool:
    return dateiname.rsplit(".", 1)[-1].lower() in ARCHIV_ENDUNGEN if "." in dateiname else False


def _grenzen() -> tuple[int, int]:
    e = einstellungen()
    return int(e.get("archiv_max_dateien", 200)), int(float(e.get("archiv_max_entpackt_mb", 500)) * 1024 * 1024)


def _ignorieren(name: str) -> bool:
    return any(x in name for x in _IGNORIEREN) or Path(name).name.startswith("._")


def entpacken(dateiname: str, daten: bytes) -> list[tuple[str, bytes]]:
    """Dateien im Archiv als (Name ohne Ordner, Inhalt), sortiert nach Pfad. Ordner und Systemdateien entfallen."""
    endung = dateiname.rsplit(".", 1)[-1].lower()
    if endung == "zip":
        return _zip(daten)
    if endung in ("rar", "7z"):
        return _extern(endung, daten)
    raise ArchivFehler(f"{dateiname}: kein unterstütztes Archiv (ZIP, RAR, 7z).")


def _zip(daten: bytes) -> list[tuple[str, bytes]]:
    import io

    max_dateien, max_bytes = _grenzen()
    try:
        z = zipfile.ZipFile(io.BytesIO(daten))
    except zipfile.BadZipFile as exc:
        raise ArchivFehler("ZIP-Datei ist beschädigt oder kein ZIP.") from exc
    with z:
        eintraege = [i for i in z.infolist() if not i.is_dir() and not _ignorieren(i.filename)]
        if len(eintraege) > max_dateien:
            raise ArchivFehler(f"Archiv enthält {len(eintraege)} Dateien – höchstens {max_dateien} werden gelesen.")
        if sum(i.file_size for i in eintraege) > max_bytes:
            raise ArchivFehler("Archiv ist entpackt zu groß – bitte nur die relevanten Unterlagen packen.")
        try:
            return sorted((_name(i.filename), z.read(i)) for i in eintraege)
        except RuntimeError as exc:  # verschlüsselt
            raise ArchivFehler("Archiv ist passwortgeschützt – bitte entpackt hochladen.") from exc


def _name(pfad: str) -> str:
    """Nur der Dateiname; ZIPs aus Windows ohne UTF-8-Flag werden als cp437 gelesen – Umlaute reparieren."""
    name = pfad.replace("\\", "/").rsplit("/", 1)[-1]
    try:
        return name.encode("cp437").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return name


def entpacker() -> list[list[str]]:
    """Verfügbare Befehle zum Entpacken nach ``{ziel}`` aus ``{archiv}``, bevorzugt 7-Zip."""
    befehle = []
    sieben = shutil.which("7z") or shutil.which("7zz")
    for kandidat in (r"C:\Program Files\7-Zip\7z.exe", r"C:\Program Files (x86)\7-Zip\7z.exe"):
        if not sieben and os.path.isfile(kandidat):
            sieben = kandidat
    if sieben:
        befehle.append([sieben, "x", "-y", "-p-", "-o{ziel}", "{archiv}"])
    tar = shutil.which("bsdtar") or shutil.which("tar")
    if tar and _ist_libarchive(tar):
        befehle.append([tar, "-x", "-f", "{archiv}", "-C", "{ziel}"])
    return befehle


def _ist_libarchive(tar: str) -> bool:
    try:
        aus = subprocess.run([tar, "--version"], capture_output=True, text=True, timeout=10, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return "libarchive" in aus or "bsdtar" in aus


def _extern(endung: str, daten: bytes) -> list[tuple[str, bytes]]:
    befehle = entpacker()
    if not befehle:
        raise ArchivFehler(
            f"{endung.upper()}-Archive kann dieser Rechner nicht entpacken (kein 7-Zip und kein tar mit libarchive). "
            "Kostenlos: 7-Zip installieren, oder das Archiv mit Rechtsklick entpacken bzw. als ZIP packen und die "
            "Dateien hochladen."
        )
    max_dateien, max_bytes = _grenzen()
    letzter = ""
    for befehl in befehle:
        with tempfile.TemporaryDirectory(prefix="immo_archiv_") as tmp:
            archiv = Path(tmp) / f"archiv.{endung}"
            archiv.write_bytes(daten)
            ziel = Path(tmp) / "inhalt"
            ziel.mkdir()
            cmd = [t.replace("{ziel}", str(ziel)).replace("{archiv}", str(archiv)) for t in befehl]
            try:
                erg = subprocess.run(cmd, capture_output=True, text=True, timeout=_TIMEOUT_S, check=False)
            except (OSError, subprocess.SubprocessError) as exc:
                letzter = str(exc)
                continue
            if erg.returncode != 0:
                letzter = (erg.stderr or erg.stdout).strip()[-300:]
                continue
            return _einsammeln(ziel, max_dateien, max_bytes)
    raise ArchivFehler(
        f"{endung.upper()}-Archiv ließ sich nicht entpacken ({letzter or 'unbekannter Fehler'}). "
        "Bitte entpackt oder als ZIP hochladen."
    )


def _einsammeln(ziel: Path, max_dateien: int, max_bytes: int) -> list[tuple[str, bytes]]:
    wurzel = ziel.resolve()
    dateien = [
        f
        for f in sorted(ziel.rglob("*"))
        if f.is_file() and not f.is_symlink() and f.resolve().is_relative_to(wurzel) and not _ignorieren(f.as_posix())
    ]
    if len(dateien) > max_dateien:
        raise ArchivFehler(f"Archiv enthält {len(dateien)} Dateien – höchstens {max_dateien} werden gelesen.")
    if sum(f.stat().st_size for f in dateien) > max_bytes:
        raise ArchivFehler("Archiv ist entpackt zu groß – bitte nur die relevanten Unterlagen packen.")
    return [(f.name, f.read_bytes()) for f in dateien]
