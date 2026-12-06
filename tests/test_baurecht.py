"""Erhaltungs-/Milieuschutzsatzung und Sanierungsgebiet: Erkennung, Risiken, Abgleich (Audit: regionale Regeln)."""

from realestate import importabgleich, risiken
from realestate.config import default_assumptions
from realestate.extract import extract_from_text
from realestate.models import Property
from realestate.pipeline import run

BASIS = "Eigentumswohnung in 04109 Leipzig\nKaufpreis: 150.000 €\nWohnfläche: 60 m²\n"


def _prop(zusatz: str) -> Property:
    return extract_from_text(BASIS + zusatz, quelle="Test").property


def test_sanierungsgebiet_und_milieuschutz_erkannt_mit_beleg():
    p = _prop("Das Haus liegt im förmlich festgelegten Sanierungsgebiet.\nSoziales Erhaltungsgebiet (Milieuschutz).")
    assert p.sanierungsgebiet is True and p.erhaltungssatzung is True
    assert "Sanierungsgebiet" in p.evidence["sanierungsgebiet"].auszug


def test_verneinung_ergibt_nein():
    p = _prop("Kein Sanierungsgebiet, nicht im Milieuschutzgebiet.")
    assert p.sanierungsgebiet is False and p.erhaltungssatzung is False


def test_nicht_erwaehnt_bleibt_unbekannt():
    p = _prop("Sanierungsbedürftiges Bad, Fassade saniert 2015.")
    assert p.sanierungsgebiet is None and p.erhaltungssatzung is None


def test_widerspruch_wird_nicht_geraten():
    p = _prop("Lage im Sanierungsgebiet.\nHinweis: kein Sanierungsgebiet mehr seit 2020.")
    assert p.sanierungsgebiet is None


def _recht(prop: Property) -> list[risiken.Punkt]:
    A = run(prop, default_assumptions(), mit_prognose=False)
    return [x for x in risiken.bewerten(prop, A.fin, A.tax) if x.kategorie == "Recht & Lasten"]


def test_risiko_unbekannt_dann_hinweis(bockau):
    assert any(x.bewertung == risiken.UNBEKANNT and "Sanierungsgebiet" in x.text for x in _recht(bockau))
    bockau.erhaltungssatzung, bockau.sanierungsgebiet = True, False
    punkte = _recht(bockau)
    assert any(x.text == risiken.HINWEIS_ERHALTUNG for x in punkte)
    assert not any("Sanierungsgebiet" in x.text for x in punkte)  # „nein“ ist geklärt: kein Punkt


def test_abgleich_kennt_die_felder():
    alt, neu = Property(sanierungsgebiet=None), Property(sanierungsgebiet=True)
    assert [u.feld for u in importabgleich.vergleichen(alt, neu).ergaenzt] == ["sanierungsgebiet"]
