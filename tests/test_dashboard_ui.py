"""UI-Regressionen ohne Zugriff auf persönliche Daten oder externe Portale."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from realestate.config import default_assumptions
from realestate.models import Property, RentType, Unit
from realestate.pipeline import run
from realestate.storage import Storage

APP = Path(__file__).resolve().parents[1] / "app.py"


def test_dashboard_empty(monkeypatch, tmp_path):
    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    assert not app.exception
    assert any("Noch keine Objekte gespeichert" in x.value for x in app.info)
    assert any("Beispieldaten laden" in b.label for b in app.button)


def test_dashboard_filters_and_numeric_sort(monkeypatch, tmp_path):
    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    db = Storage(tmp_path / "immo.sqlite")
    ass = default_assumptions()
    for name, price, rent in [("Alpha", 90000, 750), ("Beta", 120000, 500)]:
        prop = Property(
            name=name,
            kaufpreis=price,
            bundesland="Sachsen",
            provisionsfrei=True,
            units=[Unit(ist_miete=rent, mietart=RentType.KALT, vermietet=True)],
        )
        pid = db.save_property(prop)
        db.save_analysis(pid, prop, ass, run(prop, ass, mit_prognose=False).to_dict())
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    assert not app.exception
    assert app.metric[0].value == "2"  # Cockpit: gespeicherte Objekte
    search = next(x for x in app.text_input if x.label == "Objekt oder Ort suchen")
    search.set_value("Alpha").run()
    assert not app.exception
    assert next(m for m in app.metric if m.label == "Objekte").value == "1"
    assert app.dataframe[0].value["Objekt"].tolist() == ["Alpha"]
    next(x for x in app.text_input if x.label == "Objekt oder Ort suchen").set_value("").run()
    next(x for x in app.selectbox if x.label == "Sortieren nach").select("Kaufpreis €").run()
    next(x for x in app.checkbox if x.label == "Aufsteigend sortieren").check().run()
    assert not app.exception
    assert app.dataframe[0].value["Kaufpreis €"].tolist() == [90000, 120000]
