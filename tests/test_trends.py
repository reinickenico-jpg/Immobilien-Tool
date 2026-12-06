"""Dashboard-Trends und nächste Aktionen (Roadmap #23)."""

import json
from datetime import date
from pathlib import Path

from streamlit.testing.v1 import AppTest

from realestate import trends
from realestate.config import default_assumptions
from realestate.models import Property, RentType, Unit
from realestate.pipeline import run
from realestate.storage import Storage

APP = Path(__file__).resolve().parents[1] / "app.py"


def _analyse(id_, pid, created, **s):
    return {
        "id": id_,
        "property_id": pid,
        "created": created,
        "label": "",
        "results_json": json.dumps({"zusammenfassung": s}),
    }


def test_verlauf_sortiert_und_luecken_bleiben_none():
    rows = [
        _analyse(2, 1, "2026-11-02T10:00:00", kaufpreis=95000, cf_vor_monat=None, bruttorendite=0.06),
        _analyse(1, 1, "2026-11-01T10:00:00", kaufpreis=100000, cf_vor_monat=-50, bruttorendite=0.055),
        _analyse(3, 2, "2026-11-03T10:00:00", kaufpreis=1),
    ]
    p = trends.analyse_verlauf(rows, 1)
    assert [x.werte["kaufpreis"] for x in p] == [100000, 95000]
    assert p[1].werte["cf_vor_monat"] is None  # nie 0
    assert p[0].datum == "2026-11-01 10:00"


def test_verlauf_ueberspringt_beschaedigte_zeile():
    rows = [
        _analyse(1, 1, "2026-11-01T10:00:00", kaufpreis=1),
        {**_analyse(2, 1, "2026-11-02", kaufpreis=2), "results_json": "{kaputt"},
    ]
    assert len(trends.analyse_verlauf(rows, 1)) == 1


def test_mit_verlauf_nur_ab_zwei_staenden():
    rows = [_analyse(1, 1, "a"), _analyse(2, 1, "b"), _analyse(3, 2, "c")]
    assert trends.mit_verlauf(rows) == {1: 2}


def test_preis_trends_staerkste_senkung_zuerst():
    v = [
        {"id": 1, "key": "a", "datum": "2026-11-01", "preis": 100000, "titel": "A", "url": "u"},
        {"id": 2, "key": "a", "datum": "2026-11-10", "preis": 90000, "titel": "A", "url": "u"},
        {"id": 3, "key": "b", "datum": "2026-11-01", "preis": 50000, "titel": "B", "url": None},
        {"id": 4, "key": "b", "datum": "2026-11-05", "preis": 52000, "titel": "B", "url": None},
        {"id": 5, "key": "c", "datum": "2026-11-05", "preis": None, "titel": "C", "url": None},
    ]
    t = trends.preis_trends(v)
    assert [x.key for x in t] == ["a", "b"]
    assert round(t[0].aenderung, 3) == -0.1 and t[0].punkte == 2


def test_naechste_aktionen_dringendste_zuerst():
    heute = date(2026, 12, 6)
    aufgaben = [
        {"titel": "Später", "faellig": "2026-12-20", "name": "X", "property_id": 1},
        {"titel": "Heute", "faellig": "2026-12-06", "name": "X", "property_id": 1},
        {"titel": "Alt", "faellig": "2026-12-01", "name": None, "property_id": None},
        {"titel": "Ohne Frist", "faellig": None},
    ]
    meldungen = [{"text": "Preis gesenkt: -7,3 %"}]
    objekte = [
        {"id": 5, "name": "Bockau", "miete_status": "angenommen"},
        {"id": 6, "name": "Halle", "miete_status": "belegt"},
    ]
    a = trends.naechste_aktionen(aufgaben, meldungen, objekte, heute)
    assert [x.art for x in a] == [trends.UEBERFAELLIG, trends.HEUTE, trends.MELDUNG, trends.DATEN]
    assert "Alt" in a[0].text and "Bockau" in a[3].text and a[3].seite == "Objekt erfassen"


def test_dashboard_zeigt_aktionen_und_trend(monkeypatch, tmp_path):
    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    db = Storage(tmp_path / "immo.sqlite")
    ass = default_assumptions()
    prop = Property(
        name="Alpha",
        kaufpreis=90000,
        bundesland="Sachsen",
        provisionsfrei=True,
        units=[Unit(ist_miete=600, mietart=RentType.KALT, vermietet=True)],
    )
    pid = db.save_property(prop)
    db.save_analysis(pid, prop, ass, run(prop, ass, mit_prognose=False).to_dict(), "Angebot")
    prop.kaufpreis = 80000
    db.save_analysis(pid, prop, ass, run(prop, ass, mit_prognose=False).to_dict(), "nach Verhandlung")
    db.add_task(pid, "Mietverträge anfordern", "2020-01-01")
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    assert not app.exception
    texte = " ".join(m.value for m in app.markdown)
    assert "Nächste Aktionen" in texte and "Mietverträge anfordern" in texte
    tabelle = app.dataframe[-1].value if app.dataframe else None
    assert any(
        "Bezeichnung" in d.value.columns and "nach Verhandlung" in d.value["Bezeichnung"].tolist()
        for d in app.dataframe
    ), tabelle


def test_wert_text_deutsch_und_unbekannt():
    from realestate.formatting import wert_text

    assert wert_text("Kaufpreis €", 72680.0) == "72.680 €"
    assert wert_text("Bruttorendite %", 8.4204733) == "8,42 %"
    assert wert_text("Wohnfläche m²", 118.0) == "118,00 m²"
    assert wert_text("DSCR", 0.7012) == "0,70"
    assert wert_text("Wohnungen", 2) == "2"
    assert wert_text("SOLL-Miete €/Monat", None) == "unbekannt"
    assert wert_text("Faktor", float("nan")) == "unbekannt"
    assert wert_text("Mietdaten", "angenommen") == "angenommen"
