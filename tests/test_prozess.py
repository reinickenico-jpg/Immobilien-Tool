from datetime import date

import pytest

from realestate import broker, prozess
from realestate.finance import analyze
from realestate.storage import Storage


def test_phase_tasks_and_storage(tmp_path):
    db = Storage(tmp_path / "p.sqlite")
    pid = db.save_property(__import__("realestate.models", fromlist=["Property"]).Property(name="X"))
    for titel, faellig in prozess.aufgaben_fuer_phase("Finanzierung", date(2026, 1, 1)):
        db.add_task(pid, titel, faellig, "Finanzierung", "phase")
    # doppelte offene Aufgaben werden nicht erneut angelegt
    for titel, faellig in prozess.aufgaben_fuer_phase("Finanzierung", date(2026, 1, 1)):
        db.add_task(pid, titel, faellig, "Finanzierung", "phase")
    t = db.tasks(pid, offen=True)
    assert len(t) == 3 and t[0]["faellig"] == "2026-01-04"
    db.set_task_done(t[0]["id"], True)
    assert len(db.tasks(pid, offen=True)) == 2
    assert set(prozess.PHASEN_AUFGABEN) <= set(prozess.PHASEN)


def test_schnellcheck(bockau, ass):
    fin = analyze(bockau, ass)
    profil = prozess.Suchprofil(bundeslaender=["Sachsen"], max_kaufpreis=100000, min_bruttorendite=0.09)
    res = prozess.schnellcheck(bockau, fin, profil, cf_nach=-200)
    d = {r.kriterium: r.erfuellt for r in res}
    assert d["Bundesland"] is True and d["Kaufpreis"] is True
    assert d["Bruttorendite (IST)"] is False  # 7,75 % < 9 %
    assert d["Energieklasse"] is None  # unbekannt, nie als erfüllt
    assert prozess.schnellcheck_urteil(res) == "Passt nicht zum Suchprofil"


def test_besichtigung():
    b = prozess.Besichtigung(
        bauteile={
            "dach": prozess.BauteilBewertung(note=2, kosten_schaetzung=15000, sofort=True),
            "bad": prozess.BauteilBewertung(note=4, kosten_schaetzung=3000),
        }
    )
    a = prozess.besichtigung_auswertung(b)
    assert a["durchschnitt"] == 3 and a["kosten_sofort"] == 15000 and a["kosten_gesamt"] == 18000
    assert a["kritische_bauteile"] == ["Dach/Rinnen"]


def test_bank_offers():
    offers = [
        prozess.Bankangebot(bank="A", sollzins=0.04, anfangstilgung=0.02, zinsbindung_jahre=10),
        prozess.Bankangebot(bank="B", sollzins=0.035, anfangstilgung=0.02, zinsbindung_jahre=10, gebuehren=500),
        prozess.Bankangebot(bank="C", sollzins=0.03, anfangstilgung=0.02, zinsbindung_jahre=10, darlehen=50000),
    ]
    res = prozess.angebote_vergleichen(offers, 100000)
    assert [r["bank"] for r in res] == ["B", "A", "C"]  # C deckt Bedarf nicht
    assert res[0]["rate"] == pytest.approx(100000 * 0.055 / 12)


def test_reminders(bockau):
    from realestate.models import RentType, Unit

    bockau.units = [
        Unit(bezeichnung="WE 1", vermietet=True, ist_miete=300, mietart=RentType.KALT, mietbeginn=date(2025, 1, 1))
    ]
    r = prozess.erinnerungen(bockau, date(2026, 3, 1), 10, heute=date(2026, 6, 1))
    texte = dict(r)
    assert texte["Ende Zinsbindung – Anschlussfinanzierung"] == date(2036, 3, 1)
    assert texte["WE 1: Mieterhöhung nach § 558 BGB frühestens wirksam"] == date(2026, 4, 1)


def test_offer_letter():
    t = broker.build_offer("Paket Aue", "70.000 €", broker.STANDARD_VORBEHALTE, "15.12.2026")
    assert "70.000 €" in t and "unverbindlich" in t and "notarieller Beurkundung" in t
