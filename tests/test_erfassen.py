"""Seite „Objekt erfassen“: ein gemeinsamer Weg für Links und Dateien (Roadmap #23)."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest
from streamlit.util import calc_hash

from realestate.extract import links_aus_text

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def test_links_aus_text():
    text = "https://a.de/expose/1\n\n  https://b.de/2 https://a.de/expose/1\nkein link\nftp://x.de, <https://c.de/3>"
    assert links_aus_text(text) == ["https://a.de/expose/1", "https://b.de/2", "https://c.de/3"]
    assert links_aus_text(None) == []
    assert links_aus_text("   ") == []


def _erfassen(tmp_path, monkeypatch) -> AppTest:  # noqa: ANN001
    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    at = AppTest.from_file(APP, default_timeout=60).run()
    at._page_hash = calc_hash("erfassen")  # noqa: SLF001 – Seitenwechsel wie in test_app.py
    return at.run()


def test_vier_wege_statt_sieben(tmp_path, monkeypatch):
    at = _erfassen(tmp_path, monkeypatch)
    assert [t.label for t in at.tabs][:4] == [
        ":material/link: Link & Dateien",
        ":material/content_paste: Text einfügen",
        ":material/smart_toy: KI über claude.ai (kostenlos)",
        ":material/folder_open: Laden & Neu",
    ]


def test_einlesen_ohne_eingabe_meldet_hinweis(tmp_path, monkeypatch):
    at = _erfassen(tmp_path, monkeypatch)
    next(b for b in at.button if b.label == "Einlesen").click().run()
    assert not at.exception
    assert any("Link einfügen oder Dateien" in i.value for i in at.info)


def test_ein_link_mit_fortschritt_und_objekt(tmp_path, monkeypatch):
    from realestate import betrieb, extract
    from realestate.models import Property

    url = "https://www.immobilienscout24.de/expose/987654321"

    def abruf(u: str, *a, **k) -> extract.Extracted:  # noqa: ANN002, ANN003
        prop = Property(name="Testpaket", kaufpreis=150000, url=u, listing_id=extract.listing_id_from_url(u))
        return extract.Extracted(prop, [], [], True, 0)

    monkeypatch.setattr(extract, "fetch_url", abruf)
    monkeypatch.setattr(betrieb, "url_pruefen", lambda u, *a, **k: None)  # kein DNS im Test
    at = _erfassen(tmp_path, monkeypatch)
    next(x for x in at.text_area if x.label == "Inserats-Links (einer pro Zeile)").set_value(url)
    next(b for b in at.button if b.label == "Einlesen").click().run()
    assert not at.exception
    assert at.session_state["prop"].kaufpreis == 150000
    assert at.session_state["prop"].url == url
    assert at.session_state["pid"]  # automatisch gespeichert


def test_wege_in_hilfe_beschrieben():
    hilfe = (Path(__file__).resolve().parents[1] / "HILFE.md").read_text(encoding="utf-8")
    for weg in ("Link & Dateien", "Text einfügen", "KI über claude.ai", "Laden & Neu"):
        assert f"| {weg} |" in hilfe, weg
