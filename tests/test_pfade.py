import sys
from pathlib import Path

from realestate import pfade
from realestate.storage import Storage


def test_source_paths(monkeypatch, tmp_path):
    monkeypatch.delenv("IMMO_DATEN", raising=False)
    assert (pfade.programmordner() / "app.py").exists()
    assert pfade.daten_ordner(anlegen=False) == pfade.programmordner() / "data" / "local"


def test_env_override(monkeypatch, tmp_path):
    monkeypatch.setenv("IMMO_DATEN", str(tmp_path / "x"))
    assert pfade.daten_ordner() == tmp_path / "x" and (tmp_path / "x").is_dir()


def test_frozen_paths(monkeypatch, tmp_path):
    """Gepacktes Programm: Programmdateien aus _MEIPASS, Daten im Benutzerordner (bleiben bei Updates erhalten)."""
    monkeypatch.delenv("IMMO_DATEN", raising=False)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "prog"), raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    assert pfade.programmordner() == tmp_path / "prog"
    assert pfade.daten_ordner() == tmp_path / "home" / "Immobilien-Tool" / "daten"


def test_storage_default_uses_data_folder(monkeypatch, tmp_path):
    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    monkeypatch.setattr("realestate.storage.DEFAULT_DB", None)
    assert Storage().path == tmp_path / "immo.sqlite"


def test_packaging_includes_runtime_files():
    spec = (pfade.programmordner() / "packaging" / "immobilien_tool.spec").read_text(encoding="utf-8")
    for datei in ('"app.py"', '"VERSION"', '"HILFE.md"', '"defaults.json"', '"examples.json"', '"config.toml"'):
        assert datei in spec, f"{datei} fehlt im Bauplan"
    # app.py läuft als Datei, PyInstaller sieht deren Importe nicht: die Seiten müssen ausdrücklich hinein
    assert 'collect_submodules("seiten")' in spec
