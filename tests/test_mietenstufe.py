"""Wohngeld-Mietenstufe: Einlesen der Anlage zur WoGV und Zuordnung Gemeinde → Kreis (ohne Netz)."""

from __future__ import annotations

import pytest

from realestate import mietenstufe as ms
from realestate.config import load_defaults

# Gekürzter Aufbau der Seite gesetze-im-internet.de/wogv/anlage.html (Länderüberschrift im div, Kursivdruck in Zelle)
ANLAGE = """
<div class="TS3"><span style="text-decoration:underline">Land:</span>&#160;<span>Hessen</span></div>
<table><thead><tr><th>Gemeinde</th><th>Mietenstufe</th></tr></thead><tbody>
<tr><td>Wetzlar, Stadt</td><td>III</td></tr>
<tr><td>Wiesbaden, <span style="font-style:italic;">Landeshaupstadt</span></td><td>VI</td></tr>
<tr><td>Kaputt</td><td>XII</td></tr>
</tbody></table>
<table><thead><tr><th>Kreis</th><th>Mietenstufe</th></tr></thead><tbody>
<tr><td>Vogelsbergkreis</td><td>I</td></tr></tbody></table>
<div class="TS3"><span>Land:</span>&#160;<span>Sachsen</span></div>
<table><tr><th>Gemeinde</th><th>Mietenstufe</th></tr><tr><td>Leipzig, Stadt</td><td>II</td></tr></table>
<table><tr><th>Kreis</th><th>Mietenstufe</th></tr><tr><td>Erzgebirgskreis</td><td>I</td></tr></table>
<table><tr><td>Gemeinsame Mietenstufe:</td><td>Mietenstufe</td></tr><tr><td>Inseln ohne Festlandanschluss</td><td>V</td></tr></table>
"""


def test_anlage_einlesen():
    t = ms.tabelle_aus_anlage(ANLAGE)
    assert t["Hessen"]["gemeinden"] == {"Wetzlar, Stadt": 3, "Wiesbaden, Landeshaupstadt": 6}  # ungültige Stufe fehlt
    assert t["Hessen"]["kreise"] == {"Vogelsbergkreis": 1}
    assert t["Sachsen"] == {"gemeinden": {"Leipzig, Stadt": 2}, "kreise": {"Erzgebirgskreis": 1}}


def test_mitgelieferte_tabelle_ist_vollstaendig():
    t = ms.tabelle()
    assert len(t["laender"]) == 16
    assert sum(len(v["gemeinden"]) + len(v["kreise"]) for v in t["laender"].values()) > 1800
    assert t["gueltig_ab"] == "2023-01-01"
    assert all(1 <= s <= 7 for v in t["laender"].values() for teil in v.values() for s in teil.values())


@pytest.mark.parametrize(
    "gemeinde,kreis,land,erwartet",
    [
        ("Leipzig", None, "Sachsen", ("II", "Gemeinde", "Leipzig, Stadt")),
        ("Zwickau", "Zwickau", "Sachsen", ("I", "Gemeinde", "Zwickau, Stadt")),  # Gemeinde vor Kreis
        ("Bockau", "Erzgebirgskreis", "Sachsen", ("I", "Kreis", "Erzgebirgskreis")),
        ("Kleinort", "Landkreis Leipzig", "Sachsen", ("I", "Kreis", "Leipzig")),  # Vorsatz „Landkreis“
        ("Wiesbaden", None, "Hessen", ("VI", "Gemeinde", "Wiesbaden, Landeshaupstadt")),
        ("München", None, "Bayern", ("VII", "Gemeinde", "München")),
        ("Hamburg", None, "Hamburg", ("VI", "Gemeinde", "Hamburg, Freie und Hansestadt")),
    ],
)
def test_zuordnung(gemeinde, kreis, land, erwartet):
    m = ms.ermitteln(gemeinde, kreis, land)
    assert (m.roemisch, m.ebene, m.name) == erwartet
    assert m.niveau == load_defaults()["mietenstufen"]["niveau"][str(m.stufe)]


def test_nie_raten():
    assert ms.ermitteln("Kleinort", None, "Sachsen") is None  # weder Gemeinde noch Kreis bekannt
    assert ms.ermitteln("Leipzig", None, None) is None
    assert ms.ermitteln("Leipzig", None, "Bayern") is None  # nur im eigenen Land suchen


def test_niveau_fuer_alle_stufen_konfiguriert():
    assert sorted(load_defaults()["mietenstufen"]["niveau"]) == [str(i) for i in range(1, 8)]


def test_tabelle_im_programmordner_des_windows_programms(tmp_path, monkeypatch):
    """Regression: Die exe suchte die Tabelle neben der exe statt im Entpack-Ordner (_internal) → Absturz."""
    import sys

    (tmp_path / "data").mkdir()
    (tmp_path / "data" / ms.DATEINAME).write_text('{"laender": {}}', encoding="utf-8")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    ms.tabelle.cache_clear()
    try:
        assert ms.datei() == tmp_path / "data" / ms.DATEINAME
        assert ms.tabelle() == {"laender": {}}
    finally:
        ms.tabelle.cache_clear()


def test_fehlende_tabelle_verstaendlicher_fehler(tmp_path, monkeypatch):
    monkeypatch.setattr(ms, "datei", lambda: tmp_path / "fehlt.json")
    ms.tabelle.cache_clear()
    try:
        with pytest.raises(ms.MietenstufeFehler, match="nicht lesbar"):
            ms.ermitteln("Chemnitz", None, "Sachsen")
    finally:
        ms.tabelle.cache_clear()


def test_alle_datendateien_im_windows_programm():
    """Jede Datei in data/, die der Code liest, muss in der PyInstaller-Spec stehen."""
    from pathlib import Path

    wurzel = Path(__file__).resolve().parents[1]
    spec = (wurzel / "packaging" / "immobilien_tool.spec").read_text(encoding="utf-8")
    for datei in (wurzel / "data").glob("*.json"):
        assert f'"{datei.name}"' in spec, datei.name
