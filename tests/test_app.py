"""UI-Smoke-Test: alle Seiten der gruppierten Navigation rendern ohne Exception (Streamlit AppTest)."""

from pathlib import Path

import pytest

from realestate import design

st_testing = pytest.importorskip("streamlit.testing.v1")

ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "app.py")


def ohne_ausgeschlossene_pakete(monkeypatch) -> list[str]:  # noqa: ANN001
    """Blendet die Pakete aus, die das Windows-Paket nicht enthält (``excludes`` in der Spec).

    Sonst läuft hier alles, weil z. B. Altair lokal installiert ist, und erst die exe bricht ab
    (Fehler in 0.10.0: ``st.bar_chart`` im Dashboard → ModuleNotFoundError: altair)."""
    import ast
    import re
    import sys

    spec = (ROOT / "packaging" / "immobilien_tool.spec").read_text(encoding="utf-8")
    pakete = ast.literal_eval(re.search(r"excludes=(\[[^\]]*\])", spec).group(1))
    pakete = [p for p in pakete if p != "pytest"]  # läuft gerade selbst
    for p in pakete:
        monkeypatch.setitem(sys.modules, p, None)  # import p → ModuleNotFoundError wie in der exe
    return pakete


def offline_machen(monkeypatch) -> None:  # noqa: ANN001
    """Live-Abgleich ohne Netz: Datenquellen liefern Fehler, die App muss trotzdem rendern."""
    import realestate.marktdaten as md

    def offline(*a, **k):
        raise md.DatenquelleFehler("offline (Test)")

    monkeypatch.setattr(md, "_nominatim", offline)
    monkeypatch.setattr(md, "_get", offline)


def seite_oeffnen(at, titel: str):  # noqa: ANN001, ANN201
    """Seitenwechsel wie ein Klick in der Navigation.

    ``AppTest.switch_page`` kennt nur Seiten aus Dateien; Seiten aus Funktionen identifiziert Streamlit über den
    Hash ihres URL-Pfads (st.Page._script_hash). Ändert Streamlit das, schlägt dieser Test sichtbar fehl."""
    from streamlit.util import calc_hash

    at._page_hash = calc_hash(design.seite(titel).pfad)  # noqa: SLF001
    return at.run()


def test_all_pages_render(tmp_path, monkeypatch):
    monkeypatch.setattr("realestate.storage.DEFAULT_DB", tmp_path / "ui.sqlite")
    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    # Live-Abgleich ohne Netz: Datenquellen liefern Fehler, die App muss trotzdem rendern
    import realestate.marktdaten as md

    def offline(*a, **k):
        raise md.DatenquelleFehler("offline (Test)")

    monkeypatch.setattr(md, "_nominatim", offline)
    monkeypatch.setattr(md, "_get", offline)
    assert "altair" in ohne_ausgeschlossene_pakete(monkeypatch)
    at = st_testing.AppTest.from_file(APP, default_timeout=120)
    at.run()
    assert not at.exception
    # ohne Objekt: jede Seite erreichbar
    for s in design.seiten():
        seite_oeffnen(at, s.titel)
        assert not at.exception, f"{s.titel} (leer): {[e.message for e in at.exception]}"
    seite_oeffnen(at, "Objekt erfassen")
    [b for b in at.button if b.label == "Alle Beispiele in Datenbank übernehmen"][0].click().run()
    assert not at.exception
    [b for b in at.button if b.label == "Beispiel laden"][0].click().run()
    assert not at.exception
    # mit Objekt: Session-State bleibt über alle Seiten erhalten
    for s in design.seiten():
        seite_oeffnen(at, s.titel)
        assert not at.exception, f"{s.titel}: {[e.message for e in at.exception]}"
        assert at.session_state["prop"] is not None, f"{s.titel}: aktuelles Objekt verloren"


def test_dashboard_knopf_wechselt_zu_erfassen(tmp_path, monkeypatch):
    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    at = st_testing.AppTest.from_file(APP, default_timeout=60).run()
    next(b for b in at.button if b.label == "Exposé importieren").click().run()
    assert not at.exception
    assert any(t.value == "Objekt erfassen" for t in at.title)


def test_objekt_workspace_alle_bereiche(tmp_path, monkeypatch):
    """Jeder Bereich des Objekt-Workspace rendert allein (keine Abhängigkeit von anderen Reitern)."""
    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    import realestate.marktdaten as md

    def offline(*a, **k):
        raise md.DatenquelleFehler("offline (Test)")

    monkeypatch.setattr(md, "_nominatim", offline)
    monkeypatch.setattr(md, "_get", offline)
    at = st_testing.AppTest.from_file(APP, default_timeout=120).run()
    seite_oeffnen(at, "Objekt erfassen")
    [b for b in at.button if b.label == "Beispiel laden"][0].click().run()
    seite_oeffnen(at, "Analyse")
    assert not at.exception
    for bereich, unter in design.WORKSPACE.items():
        at.session_state["workspace_bereich"] = bereich
        at.run()
        assert not at.exception, f"{bereich}: {[e.message for e in at.exception]}"
        if len(unter) > 1:
            assert [t.label for t in at.tabs][-len(unter) :] == unter, bereich


def test_workspace_deckt_alle_unterreiter_ab():
    assert len(design.unterreiter()) == len(set(design.unterreiter())) == 18
    assert list(design.WORKSPACE) == [
        "Übersicht",
        "Mieten",
        "Finanzierung",
        "Steuern",
        "Lage",
        "Technik & WEG",
        "Dokumente",
        "Risiken",
        "Entscheidung",
    ]
    from ui_quellen import ui_quelltext

    app = ui_quelltext()
    for u in design.unterreiter():
        assert f'slot.get("{u}")' in app, f"Unterreiter {u} wird nie gerendert"


def test_jede_funktion_nur_an_einem_ort(tmp_path, monkeypatch):
    """Früher doppelte Bereiche (WEG, Dokumente, Bankangebote, Kaufpreisangebot, Fristen) stehen genau einmal."""
    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    import realestate.marktdaten as md

    def offline(*a, **k):
        raise md.DatenquelleFehler("offline (Test)")

    monkeypatch.setattr(md, "_nominatim", offline)
    monkeypatch.setattr(md, "_get", offline)
    at = st_testing.AppTest.from_file(APP, default_timeout=120).run()
    seite_oeffnen(at, "Objekt erfassen")
    [b for b in at.button if b.label == "Beispiel laden"][0].click().run()

    seite_oeffnen(at, "Prozess & Aufgaben")
    assert [t.label for t in at.tabs] == [
        "Pipeline",
        "Aufgaben",
        "Suchprofil & Schnellcheck",
        "Preisüberwachung",
        "Besichtigung",
    ]
    seite_oeffnen(at, "Bankgespräch")
    assert [t.label for t in at.tabs] == ["Haushalt & Vermögen", "Bankangebote"]
    assert not at.exception
    seite_oeffnen(at, "Portfolio & Bestand")
    assert any(s.value == "Fristen nach dem Kauf" for s in at.subheader)
    seite_oeffnen(at, "Dashboard")
    assert not any(s.value == "Direktvergleich" for s in at.subheader)
    seite_oeffnen(at, "Analyse")
    at.session_state["workspace_bereich"] = "Entscheidung"
    at.run()
    assert not at.exception
    assert any("Schriftliches Kaufpreisangebot" in m.value for m in at.markdown)


def test_datenbank_folgt_dem_datenordner(tmp_path, monkeypatch):
    """Seitenmodule werden nur einmal importiert; ``db`` muss trotzdem die Datei des aktuellen Datenordners nehmen
    (in app.py wurde es bei jedem Lauf neu gesetzt, nach der Aufteilung darf es nicht hängen bleiben)."""
    import sys

    sys.path.insert(0, str(ROOT))
    from seiten.basis import db

    monkeypatch.setattr("realestate.storage.DEFAULT_DB", None)
    for name in ("a", "b"):
        monkeypatch.setenv("IMMO_DATEN", str(tmp_path / name))
        assert db.path == tmp_path / name / "immo.sqlite"


def test_erfassen_oben_knopf_analyse_oeffnen(tmp_path, monkeypatch):
    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    offline_machen(monkeypatch)
    at = st_testing.AppTest.from_file(APP, default_timeout=120).run()
    seite_oeffnen(at, "Objekt erfassen")
    assert not any(b.label == "Analyse öffnen" for b in at.button)  # ohne Objekt kein Knopf
    [b for b in at.button if b.label == "Beispiel laden"][0].click().run()
    next(b for b in at.button if b.label == "Analyse öffnen").click().run()
    assert not at.exception
    assert not any(t.value == "Objekt erfassen" for t in at.title)  # Seite gewechselt
    assert not any(b.label == "Analyse öffnen" for b in at.button)
    assert at.session_state["prop"] is not None  # Objekt bleibt geladen


def test_seitenleiste_zeigt_frisch_geladenes_objekt_sofort(tmp_path, monkeypatch):
    """Fix: nach „Beispiel laden“ stand in der Seitenleiste bis zum nächsten Klick „Noch kein Objekt geladen“."""
    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    offline_machen(monkeypatch)
    at = st_testing.AppTest.from_file(APP, default_timeout=120).run()
    seite_oeffnen(at, "Objekt erfassen")
    [b for b in at.button if b.label == "Beispiel laden"][0].click().run()
    seitenleiste = at.sidebar
    assert not any("Kein Objekt" in i.value for i in seitenleiste.info)
    assert any(at.session_state["prop"].name in m.value for m in seitenleiste.markdown)


def test_lesezeichen_dashboard_fuehrt_zur_startseite(tmp_path, monkeypatch):
    """Regression: „/dashboard“ zeigte im Browser „Page not found“, weil Streamlit die Startseite nur unter „/“
    ausliefert und ihren eigenen Pfad nur reserviert. AppTest fällt bei unbekannten Pfaden still auf die Startseite
    zurück, daher prüft der Test die Seiten, die app.py an ``st.navigation`` übergibt."""
    import streamlit as st

    monkeypatch.setattr("realestate.storage.DEFAULT_DB", tmp_path / "ui.sqlite")
    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    offline_machen(monkeypatch)
    gesehen: list = []
    original = st.navigation

    def mitschneiden(pages, **kw):  # noqa: ANN001, ANN003, ANN202
        gesehen[:] = list(pages)
        return original(pages, **kw)

    monkeypatch.setattr(st, "navigation", mitschneiden)
    at = st_testing.AppTest.from_file(APP, default_timeout=120)
    at.run()
    assert not at.exception
    pfad = design.seite(design.STARTSEITE).pfad
    start = [s for s in gesehen if s._default]  # noqa: SLF001
    alias = [s for s in gesehen if s.url_path == pfad]
    assert len(start) == 1 and start[0].url_path == ""  # Startseite unter „/“
    assert len(alias) == 1 and alias[0].visibility == "hidden"
    seite_oeffnen(at, design.STARTSEITE)  # Weiterleitung läuft ohne Fehler
    assert not at.exception


def test_alte_seitenpfade_oeffnen_bereich_mit_umschalter(tmp_path, monkeypatch):
    """Acht Bereiche (PR H): alte Pfade wie „/hilfe“ leiten auf die Bereichsseite um und wählen die Seite vor."""
    monkeypatch.setattr("realestate.storage.DEFAULT_DB", tmp_path / "ui.sqlite")
    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    offline_machen(monkeypatch)
    at = st_testing.AppTest.from_file(APP, default_timeout=120).run()
    seite_oeffnen(at, "Hilfe")
    assert not at.exception
    assert at.session_state["bereich_verwaltung"] == "Hilfe"
    assert at.session_state["_aktuelle_seite"] == "Hilfe"
    umschalter = [w for w in at.get("button_group") if w.label == "Einstellungen"]
    assert umschalter and umschalter[0].value == "Hilfe"
    seite_oeffnen(at, "Lage")  # Workspace-Bereich als eigene Seite, ohne Objekt: Leerzustand
    assert not at.exception
    assert any(t.value == "Lage" for t in at.title)


def test_fokus_modus_blendet_seite_im_umschalter_aus(tmp_path, monkeypatch):
    monkeypatch.setattr("realestate.storage.DEFAULT_DB", tmp_path / "ui.sqlite")
    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    offline_machen(monkeypatch)
    from realestate import fokus
    from realestate.storage import Storage

    fokus.ausblenden_speichern(Storage(tmp_path / "ui.sqlite"), ["Makleranfrage"])
    at = st_testing.AppTest.from_file(APP, default_timeout=120).run()
    seite_oeffnen(at, "Entscheidung")
    assert not at.exception
    umschalter = [w for w in at.get("button_group") if w.label == "Berichte"][0]
    optionen = " ".join(umschalter.options)  # Beschriftung „<Symbol> <Titel>“
    assert "Makleranfrage" not in optionen and "Checklisten" in optionen
    seite_oeffnen(at, "Makleranfrage")  # per Link weiter erreichbar
    assert not at.exception
    assert at.session_state["_aktuelle_seite"] == "Makleranfrage"


def _regler_wertsteigerung(at):  # noqa: ANN001, ANN202
    return next(r for r in at.slider if r.label == "Wertsteigerung p.a. %")


def test_regler_wertsteigerung_folgt_uebernommenem_vorschlag(tmp_path, monkeypatch):
    """Regression: Nach „als Wertsteigerung übernehmen“ zeigte der Regler im Browser weiter den alten Wert,
    obwohl schon mit dem neuen gerechnet wurde. Der Regler muss der übernommenen Annahme folgen."""
    from seiten.analyse import WERTSTEIGERUNG_UEBERNOMMEN

    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    offline_machen(monkeypatch)
    at = st_testing.AppTest.from_file(APP, default_timeout=120).run()
    seite_oeffnen(at, "Objekt erfassen")
    [b for b in at.button if b.label == "Beispiel laden"][0].click().run()
    seite_oeffnen(at, "Analyse")
    assert _regler_wertsteigerung(at).value == pytest.approx(at.session_state["ass"].projection.wertsteigerung_pa * 100)
    _regler_wertsteigerung(at).set_value(2.5).run()
    assert _regler_wertsteigerung(at).value == pytest.approx(2.5)  # eigene Einstellung bleibt erhalten
    seite_oeffnen(at, "Lage")
    at.session_state["ass"].projection.wertsteigerung_pa = 0.016  # wie der Knopf „übernehmen“
    at.session_state[WERTSTEIGERUNG_UEBERNOMMEN] = 1
    at.run()
    assert not at.exception
    assert _regler_wertsteigerung(at).value == pytest.approx(1.6)
    _regler_wertsteigerung(at).set_value(2.5).run()
    at.session_state[WERTSTEIGERUNG_UEBERNOMMEN] = 2  # Annahme schon 1,6 %, nur der Regler wich ab
    at.run()
    assert _regler_wertsteigerung(at).value == pytest.approx(1.6)
