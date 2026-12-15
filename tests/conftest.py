import pytest

from realestate.config import default_assumptions, setze_eigene_ampel
from realestate.models import Property, RentType, Unit
from realestate.storage import Storage


@pytest.fixture(autouse=True)
def datenbanken_schliessen(monkeypatch):
    """Jede im Test geöffnete Datenbank wird danach geschlossen (sonst ResourceWarning „unclosed database“)."""
    offen: list[Storage] = []
    original = Storage.__init__

    def init(self, *args, **kwargs):  # noqa: ANN001, ANN002, ANN003, ANN202
        original(self, *args, **kwargs)
        offen.append(self)

    monkeypatch.setattr(Storage, "__init__", init)
    yield
    for db in offen:
        db.close()


@pytest.fixture(autouse=True)
def kein_boris_netz(monkeypatch):
    """Netzabrufe in Tests immer mocken: BORIS antwortet „kein Treffer“, außer ein Test setzt eine eigene Antwort."""
    from realestate import bodenrichtwert

    monkeypatch.setattr(bodenrichtwert, "_abruf_http", lambda *a, **k: "Search returned no results.")


@pytest.fixture(autouse=True)
def kein_hochwasser_netz(monkeypatch):
    """Netzabrufe in Tests immer mocken: Kartendienst antwortet „kein Gebiet am Punkt“, außer ein Test setzt etwas."""
    from realestate import hochwasser

    monkeypatch.setattr(hochwasser, "_abruf_http", lambda *a, **k: {"features": []})


@pytest.fixture(autouse=True)
def kein_bundesbank_netz(monkeypatch):
    """Netzabrufe in Tests immer mocken: die Bundesbank ist „nicht erreichbar“, außer ein Test gibt eine Antwort vor."""
    import requests

    from realestate import bauzinsen

    def _offline(*a, **k):
        raise requests.ConnectionError("Test: kein Netz")

    monkeypatch.setattr(bauzinsen, "_abruf_http", _offline)


@pytest.fixture(autouse=True)
def standard_ampel():
    """Eigene Ampel-Grenzwerte sind Modulzustand – jeder Test beginnt und endet mit den Standardwerten."""
    setze_eigene_ampel(None)
    yield
    setze_eigene_ampel(None)


# Referenzfinanzierung der Abnahme- und Excel-Abgleichsfälle (Modell-Version bis 1.19.0): Sollzins 5,75 %,
# Eigenkapital fest 0 € (110-%-Finanzierung). Die Fälle prüfen Formeln, nicht den Projektstandard – daher sind die
# Annahmen hier ausdrücklich festgeschrieben und hängen nicht an config/defaults.json. Den Projektstandard prüft
# tests/test_finanzierungsmodus.py.
REFERENZ_SOLLZINS = 0.0575


def referenz_annahmen():
    a = default_assumptions()
    a.financing.sollzins = REFERENZ_SOLLZINS
    a.financing.finanzierungsmodus = "individuell"
    a.financing.eigenkapital = 0.0
    return a


@pytest.fixture
def ass():
    return referenz_annahmen()


@pytest.fixture
def bockau():
    """Abnahmetest 1: P=79.000, Sachsen, Provision 3,57 %."""
    return Property(
        name="Bockau",
        kaufpreis=79000,
        bundesland="Sachsen",
        provision_quote=0.0357,
        units=[
            Unit(
                bezeichnung="WE 1",
                vermietet=True,
                ist_miete=255,
                mietart=RentType.KALT,
                hausgeld_nicht_umlagefaehig=60,
                weg_zufuehrung=21.925,
            ),
            Unit(
                bezeichnung="WE 2",
                vermietet=True,
                ist_miete=255,
                mietart=RentType.KALT,
                hausgeld_nicht_umlagefaehig=60,
                weg_zufuehrung=21.925,
            ),
        ],
    )
