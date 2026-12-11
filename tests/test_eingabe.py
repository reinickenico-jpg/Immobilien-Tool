"""Prüfungen der Objekterfassung: kein Absturz bei Ausreißern, Liste fehlender Angaben, Plausibilität."""

from pydantic import ValidationError

from realestate import eingabe
from realestate.models import Property, RentType, Unit


def test_ausserhalb_bereich_wird_unbekannt_statt_absturz():
    assert eingabe.im_bereich(1995, 1500, 2035, "Baujahr") == (1995, None)
    wert, hinweis = eingabe.im_bereich(1400, 1500, 2035, "Baujahr")
    assert wert is None and "unbekannt" in hinweis
    assert eingabe.im_bereich(None, 0, 20, "Provision") == (None, None)


def test_fehlende_angaben_leeres_objekt():
    f = eingabe.fehlende_angaben(Property(units=[Unit(bezeichnung="WE 1")]))
    namen = [x.feld for x in f]
    assert namen[:3] == ["Kaufpreis", "Bundesland", "Provision"]  # unbekannte Provision ist eine Lücke, nicht 0
    assert "Wohnfläche (WE 1)" in namen and "IST-Miete (WE 1)" in namen
    assert all(x.kritisch for x in f[:4])


def test_vollstaendiges_objekt_ohne_kritische_luecken():
    p = Property(
        kaufpreis=100_000,
        bundesland="Sachsen",
        provision_quote=0.0357,
        baujahr=1995,
        adresse="Musterstraße 12",
        units=[
            Unit(
                bezeichnung="WE 1",
                wohnflaeche=60,
                vermietet=True,
                ist_miete=400,
                mietart=RentType.KALT,
                hausgeld_nicht_umlagefaehig=60,
            )
        ],
    )
    assert eingabe.fehlende_angaben(p) == [] and eingabe.plausibilitaet(p) == []


def test_plausibilitaet_jahresmiete_und_gesamtflaeche():
    p = Property(
        kaufpreis=100_000,
        plz="0933",
        units=[Unit(bezeichnung="WE 1", wohnflaeche=400, ist_miete=4800, mietart=RentType.KALT, hausgeld_gesamt=5000)],
    )
    t = " ".join(eingabe.plausibilitaet(p))
    assert "Gesamtfläche" in t and "Hausgeld höher" in t and "5 Ziffern" in t


def test_fehlertext_verstaendlich():
    try:
        Property.model_validate({"units": [{"wohnflaeche": "viel"}]})
    except ValidationError as exc:
        t = eingabe.fehlertext(exc)
    assert t.startswith("Bitte prüfen") and "Einheit 1 → Wohnfläche: bitte eine Zahl eintragen" in t


def test_provisionsfrei_oder_fester_betrag_ist_keine_luecke():
    basis = dict(units=[Unit(bezeichnung="WE 1")])
    assert "Provision" in [x.feld for x in eingabe.fehlende_angaben(Property(**basis))]
    for angabe in ({"provisionsfrei": True}, {"provision_fest": 2500.0}, {"provision_quote": 0.0}):
        assert "Provision" not in [x.feld for x in eingabe.fehlende_angaben(Property(**basis, **angabe))]
