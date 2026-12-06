"""Objektordner als Archiv einlesen (ZIP selbst, RAR/7z über vorhandenes Entpackprogramm) – ohne Netz."""

from __future__ import annotations

import io
import sys
import zipfile

import pytest

from realestate import archiv


def _zip(dateien: dict[str, bytes]) -> bytes:
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w") as z:
        for name, inhalt in dateien.items():
            z.writestr(name, inhalt)
    return puffer.getvalue()


def test_ist_archiv():
    assert archiv.ist_archiv("Objekt.ZIP") and archiv.ist_archiv("a.rar") and archiv.ist_archiv("b.7z")
    assert not archiv.ist_archiv("expose.pdf") and not archiv.ist_archiv("ohne_endung")


def test_zip_ordner_wird_flach_gelesen_systemdateien_entfallen():
    daten = _zip(
        {
            "Objekt/Exposé.txt": b"Kaufpreis 95.000 EUR",
            "Objekt/Unterordner/WP 2025.pdf": b"%PDF",
            "__MACOSX/Objekt/._Exposé.txt": b"x",
            "Objekt/Thumbs.db": b"x",
        }
    )
    assert sorted(n for n, _ in archiv.entpacken("Objekt.zip", daten)) == ["Exposé.txt", "WP 2025.pdf"]


def test_zip_grenzen_gegen_zip_bombe(monkeypatch):
    monkeypatch.setattr(archiv, "einstellungen", lambda: {"archiv_max_dateien": 2, "archiv_max_entpackt_mb": 1})
    with pytest.raises(archiv.ArchivFehler, match="höchstens 2"):
        archiv.entpacken("x.zip", _zip({"a": b"1", "b": b"2", "c": b"3"}))
    with pytest.raises(archiv.ArchivFehler, match="zu groß"):
        archiv.entpacken("x.zip", _zip({"gross.txt": b"0" * (2 * 1024 * 1024)}))


def test_kaputtes_zip_verstaendlich():
    with pytest.raises(archiv.ArchivFehler, match="beschädigt"):
        archiv.entpacken("x.zip", b"kein zip")


def test_rar_ohne_entpackprogramm_klare_meldung(monkeypatch):
    monkeypatch.setattr(archiv, "entpacker", lambda: [])
    with pytest.raises(archiv.ArchivFehler, match="7-Zip installieren"):
        archiv.entpacken("Objekt.rar", b"Rar!")


def test_rar_ueber_externes_programm(monkeypatch):
    """Statt 7-Zip/tar ein Python-Einzeiler, der wie ein Entpacker Dateien in {ziel} schreibt."""
    skript = (
        "import pathlib,sys; z=pathlib.Path(sys.argv[1]); (z/'Ordner').mkdir();"
        "(z/'Ordner'/'Datenblatt.pdf').write_bytes(b'%PDF'); (z/'Ordner'/'Grundriss.webp').write_bytes(b'RIFF')"
    )
    monkeypatch.setattr(archiv, "entpacker", lambda: [[sys.executable, "-c", skript, "{ziel}"]])
    assert archiv.entpacken("Objekt.rar", b"Rar!") == [("Datenblatt.pdf", b"%PDF"), ("Grundriss.webp", b"RIFF")]


def test_fehlschlag_des_entpackers_wird_gemeldet(monkeypatch):
    monkeypatch.setattr(archiv, "entpacker", lambda: [[sys.executable, "-c", "import sys; sys.exit('defekt')"]])
    with pytest.raises(archiv.ArchivFehler, match="defekt"):
        archiv.entpacken("Objekt.7z", b"7z")


def test_symlink_aus_dem_archiv_wird_nicht_gelesen(tmp_path):
    ziel = tmp_path / "inhalt"
    ziel.mkdir()
    geheim = tmp_path / "geheim.txt"
    geheim.write_text("nicht lesen", encoding="utf-8")
    (ziel / "link.txt").symlink_to(geheim)
    (ziel / "ok.txt").write_text("ok", encoding="utf-8")
    assert archiv._einsammeln(ziel, 10, 10_000) == [("ok.txt", b"ok")]  # noqa: SLF001
