"""Szenario Konservativ mit −500.000 € bei einem 100.000-€-Objekt: Reparaturpuffer × (falsche) Wohnfläche offenlegen,
unplausible Flächen melden, Entwicklungskarten auf das Endjahr beziehen."""

from __future__ import annotations

from realestate import cockpit, verlauf
from realestate.models import Assumptions, Property, RentType, Unit, UnitType
from realestate.validation import validate


def _wohnung(wohnflaeche: float) -> Property:
    u = Unit(
        typ=UnitType.WOHNUNG,
        bezeichnung="WE 12",
        ist_miete=520.0,
        mietart=RentType.KALT,
        vermietet=True,
        wohnflaeche=wohnflaeche,
    )
    return Property(name="t", kaufpreis=95_000, bundesland="Sachsen", baujahr=1970, provisionsfrei=True, units=[u])


# --- Szenarien und Fläche -----------------------------------------------------------------------------------------


def test_reparaturpuffer_wird_offengelegt_und_bei_ausreisser_gewarnt():
    normal = _wohnung(95.0)
    _, _, hinweise = cockpit.szenario_anwenden(normal, Assumptions(), {"reparatur_je_qm": 50})
    assert hinweise == ["Reparaturpuffer: 50 €/m² × 95 m² = 4.750 € einmalig, mitfinanziert (erhöht das Darlehen)."]
    riesig = _wohnung(5000.0)
    _, _, hinweise = cockpit.szenario_anwenden(riesig, Assumptions(), {"reparatur_je_qm": 50})
    assert any(h.startswith("Achtung") and "5.000 m²" in h for h in hinweise)


def test_wohnflaeche_unplausibel_wird_gemeldet():
    texte = [b["text"] for b in validate(_wohnung(5000.0))]
    assert any("ungewöhnlich groß" in t for t in texte)
    assert any("€/m²" in t and "zu groß" in t for t in texte)
    assert not any("zu groß" in t for t in (b["text"] for b in validate(_wohnung(95.0))))


def test_entwicklung_endjahr_cashflow_entspricht_letztem_jahr():
    p = _wohnung(95.0)
    for v in verlauf.szenario_verlaeufe(p, Assumptions(), None, 10):
        assert v.werte[-1].jahr == 10
