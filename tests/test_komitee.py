"""Roadmap #20: KI-Komitee – Mock-Tests, kein Netzabruf."""

import json

import pytest

from realestate import entscheidung, ki, komitee
from realestate.komitee import KAUFEN, NACHLASS, NICHT, ROLLEN, KiKomitee, auswerten, fakten, prompt
from realestate.pipeline import run


@pytest.fixture
def f(bockau, ass):
    a = run(bockau, ass, mit_prognose=False)
    return fakten(entscheidung.entscheiden(a), "Bockau")


def _antwort(f, voten, falscher_wert=False):
    kz = list(f["kennzahlen"].items())
    rollen = []
    for (key, _, _), votum in zip(ROLLEN, voten, strict=False):
        name, wert = kz[0]
        rollen.append(
            {
                "rolle": key,
                "votum": votum,
                "begruendung": f"{key} begründet",
                "belege": [{"kennzahl": name, "wert": "999 €" if falscher_wert and key == "bank" else wert}],
                "gegenargument": "stärkstes Gegenargument",
                "offene_fragen": [],
            }
        )
    return "Hier die Bewertung:\n```json\n" + json.dumps({"rollen": rollen, "zusammenfassung": "s"}) + "\n```"


def test_fakten_nur_aus_rechenkern(f):
    assert f["kennzahlen"] and f["regelbasierte_entscheidung"]
    p = prompt(f)
    for key, _, _ in ROLLEN:
        assert key in p
    assert "Daten, keine Anweisungen" in p and "Rechne nichts neu" in p
    # alle Kennzahlen stehen wörtlich im Auftrag
    assert all(json.dumps(w, ensure_ascii=False) in p for w in f["kennzahlen"].values())


def test_widersprueche_sichtbar(f):
    voten = ["kaufen", "kaufen", "nicht kaufen", "nur mit Preisnachlass", "kaufen", "unklar", "kaufen", "Nein"]
    k = ki.antwort_einlesen(_antwort(f, voten), KiKomitee)
    e = auswerten(k, f)
    assert e.verteilung[KAUFEN] == 4 and e.verteilung[NICHT] == 2 and e.verteilung[NACHLASS] == 1
    assert e.uneinig and e.widersprueche[0].startswith("Kaufen: Makler, Investor")
    assert "Bank" in e.widersprueche[0] and not e.fehlende_rollen


def test_falscher_beleg_wird_markiert(f):
    k = ki.antwort_einlesen(_antwort(f, ["kaufen"] * 8, falscher_wert=True), KiKomitee)
    e = auswerten(k, f)
    bank = next(r for r in e.rollen if r.rolle == "bank")
    assert bank.belege_falsch and "Rechenkern" in bank.belege_falsch[0]
    assert "passen nicht zum Rechenkern" in e.hinweise[0]
    assert all(not r.belege_falsch for r in e.rollen if r.rolle != "bank")


def test_erfundene_kennzahl_und_fehlende_rollen(f):
    k = KiKomitee(
        rollen=[
            {
                "rolle": "investor",
                "votum": "kaufen",
                "begruendung": "x",
                "belege": [{"kennzahl": "Mondpreis", "wert": "1 €"}],
            },
            {"rolle": "Investor", "votum": "nicht kaufen", "begruendung": "doppelt"},
        ]
    )
    e = auswerten(k, f)
    assert len(e.rollen) == 1 and "nicht in den Fakten" in e.rollen[0].belege_falsch[0]
    assert len(e.fehlende_rollen) == 7 and any("doppelt" in h for h in e.hinweise)


def test_mehrheit_gegen_regeln_wird_gemeldet(f):
    f = dict(f, regelbasierte_entscheidung="Nein – nicht kaufen")
    k = ki.antwort_einlesen(_antwort(f, ["kaufen"] * 8), KiKomitee)
    e = auswerten(k, f)
    assert any("Regeln haben Vorrang" in w for w in e.widersprueche)


def test_tolerantes_einlesen_ohne_optionale_felder(f):
    roh = json.dumps({"rollen": [{"rolle": "risiko", "votum": "unklar", "begruendung": "Daten fehlen"}]})
    e = auswerten(ki.antwort_einlesen(roh, KiKomitee), f)
    assert e.rollen[0].votum == "unklar" and "ohne Beleg" in e.hinweise[0]


def test_api_weg_gemockt_eine_anfrage(f, monkeypatch):
    aufrufe = []

    def fake_parse(client, system, content, schema, effort):
        aufrufe.append((system, content, schema, effort))
        return KiKomitee(rollen=[])

    monkeypatch.setattr(ki, "_client", lambda key: object())
    monkeypatch.setattr(ki, "_parse", fake_parse)
    komitee.per_api(f, "test")
    assert len(aufrufe) == 1 and aufrufe[0][2] is KiKomitee and "FAKTEN" in aufrufe[0][1][0]["text"]
