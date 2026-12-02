"""UI-Smoke-Test: alle Seiten rendern ohne Exception (Streamlit AppTest)."""

from pathlib import Path

import pytest

st_testing = pytest.importorskip("streamlit.testing.v1")

APP = str(Path(__file__).resolve().parents[1] / "app.py")
PAGES = [
    "➕ Objekt erfassen",
    "🧮 Analyse",
    "📊 Dashboard",
    "🗺️ Rendite-Preisatlas",
    "✅ Checklisten",
    "✉️ Makleranfrage",
    "🏦 Bankgespräch",
    "⚙️ Einstellungen",
]


def test_all_pages_render(tmp_path, monkeypatch):
    monkeypatch.setattr("realestate.storage.DEFAULT_DB", tmp_path / "ui.sqlite")
    at = st_testing.AppTest.from_file(APP, default_timeout=120)
    at.run()
    assert not at.exception
    at.sidebar.radio(key="nav").set_value("➕ Objekt erfassen").run()
    [b for b in at.button if b.label == "Beispiel laden"][0].click().run()
    assert not at.exception
    for page in PAGES:
        at.sidebar.radio(key="nav").set_value(page).run()
        assert not at.exception, f"{page}: {[e.message for e in at.exception]}"
