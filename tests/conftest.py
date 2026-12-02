import pytest

from realestate.config import default_assumptions
from realestate.models import Property, RentType, Unit


@pytest.fixture
def ass():
    return default_assumptions()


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
