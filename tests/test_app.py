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
    "🔁 Prozess & Aufgaben",
    "⚖️ Vergleich",
    "🏦 Bankgespräch",
    "⚙️ Einstellungen",
    "❓ Hilfe",
]


def test_all_pages_render(tmp_path, monkeypatch):
    monkeypatch.setattr("realestate.storage.DEFAULT_DB", tmp_path / "ui.sqlite")
    # Live-Abgleich ohne Netz: Datenquellen liefern Fehler, die App muss trotzdem rendern
    import realestate.marktdaten as md

    def offline(*a, **k):
        raise md.DatenquelleFehler("offline (Test)")

    monkeypatch.setattr(md, "_nominatim", offline)
    monkeypatch.setattr(md, "_get", offline)
    at = st_testing.AppTest.from_file(APP, default_timeout=120)
    at.run()
    assert not at.exception
    at.sidebar.radio(key="nav").set_value("➕ Objekt erfassen").run()
    [b for b in at.button if b.label == "Alle Beispiele in Datenbank übernehmen"][0].click().run()
    assert not at.exception
    [b for b in at.button if b.label == "Beispiel laden"][0].click().run()
    assert not at.exception
    for page in PAGES:
        at.sidebar.radio(key="nav").set_value(page).run()
        assert not at.exception, f"{page}: {[e.message for e in at.exception]}"
