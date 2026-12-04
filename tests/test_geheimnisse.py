"""Abnahme #22: keine Geheimnisse oder persönlichen Daten im Repository."""

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MUSTER = [
    re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}"),  # Anthropic
    re.compile(r"ghp_[A-Za-z0-9]{30,}"),  # GitHub
    re.compile(r"AKIA[0-9A-Z]{16}"),  # AWS
    re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----"),
]
VERBOTENE_ENDUNGEN = (".sqlite", ".sqlite3", ".db", ".env")


def _dateien() -> list[str]:
    try:
        out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("kein Git-Arbeitsverzeichnis")
    return [f for f in out.splitlines() if f]


def test_keine_datenbanken_oder_sicherungen_versioniert():
    falsch = [
        f
        for f in _dateien()
        if f.endswith(VERBOTENE_ENDUNGEN) or Path(f).name.startswith("sicherung_") or f.startswith("data/local/")
    ]
    assert not falsch, falsch


def test_keine_schluessel_im_code():
    funde = []
    for f in _dateien():
        p = ROOT / f
        if not p.is_file() or p.stat().st_size > 2_000_000:
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        funde += [f"{f}: {m.pattern}" for m in MUSTER if m.search(text)]
    assert not funde, funde


def test_gitignore_schuetzt_lokale_daten():
    gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for eintrag in ("data/local/", "*.sqlite", ".env", "sicherung_*.zip"):
        assert eintrag in gi, eintrag
