"""Regionalstatistik (regionalstatistik.de): Flatfile-CSV lesen, Kreiswerte in Standort und Risiken.

Alle Antworten sind erfunden; es wird nichts aus dem Netz geladen.
"""

from __future__ import annotations

import pytest
from tests.test_standort import abgleich, objekt

from realestate import marktdaten as md
from realestate import regionalstatistik as rs
from realestate import standort as so
from realestate.storage import Storage

KOPF = (
    "Statistik_Code;Statistik_Label;Zeit_Code;Zeit_Label;Zeit;"
    "1_Merkmal_Code;1_Merkmal_Label;1_Auspraegung_Code;1_Auspraegung_Label;"
    "2_Merkmal_Code;2_Merkmal_Label;2_Auspraegung_Code;2_Auspraegung_Label;"
)


def alq_csv() -> str:
    zeilen = [KOPF + "ERWP06__Arbeitslose__Anzahl;ERWP10__Arbeitslosenquote_bez._auf_alle_zivile_Erwerbsp.__Prozent"]
    for jahr, alo, q in ((2019, "9.800", "6,9"), (2023, "10.120", "7,4"), (2024, "10.433", "7,8")):
        zeilen.append(
            f"13211;Arbeitsmarkt;JAHR;Jahr;{jahr};KREISE;Kreise;14511;Chemnitz, Stadt;"
            f"ERWAQ7;Personengruppen;INSGESAMT;Insgesamt;{alo};{q}"
        )
        zeilen.append(  # Untergliederung ohne Quote – darf nicht stören
            f"13211;Arbeitsmarkt;JAHR;Jahr;{jahr};KREISE;Kreise;14511;Chemnitz, Stadt;"
            f"ERWAQ7;Personengruppen;AUSL;Ausländer;1.200;-"
        )
    return "\n".join(zeilen) + "\n"


def bestand_csv() -> str:
    k = "Statistik_Code;Zeit;1_Merkmal_Code;1_Auspraegung_Code;1_Auspraegung_Label;WOHNY1__Wohnungen__Anzahl"
    return "\n".join(
        [k, "31231;31.12.2023;KREISE;14511;Chemnitz;155.000", "31231;31.12.2024;KREISE;14511;Chemnitz;155.400"]
    )


def fertig_csv() -> str:
    k = "Statistik_Code;Zeit;1_Merkmal_Code;1_Auspraegung_Code;1_Auspraegung_Label;WOHN01__Wohnungen__Anzahl"
    return "\n".join([k] + [f"31121;{j};KREISE;14511;Chemnitz;{n}" for j, n in ((2022, 420), (2023, 380), (2024, 365))])


ANTWORTEN = {"13211-02-05-4": alq_csv, "31231-02-01-4": bestand_csv, "31121-01-02-4": fertig_csv}


def fake_get(tabelle: str, key: str, ebene: str) -> str:
    assert key == "14511" and ebene == "KREISE"
    return ANTWORTEN[tabelle]()


def genesis_daten() -> dict:
    tabellen = md._cfg()["genesis_tabellen"]
    return {n: rs.abrufen(("nutzer", "pw"), n, s, "14511000", get=fake_get) for n, s in tabellen.items()}


def test_ffcsv_lesen_mit_untergliederung_und_fehlwerten():
    r = rs.reihe_aus_ffcsv(alq_csv(), "ERWP10", "14511")
    assert r == {"2019": 6.9, "2023": 7.4, "2024": 7.8}
    assert rs.reihe_aus_ffcsv(alq_csv(), "ERWP06", "14511")["2024"] == 10433  # Insgesamt statt Ausländer
    assert rs.reihe_aus_ffcsv(bestand_csv(), "WOHNY1", "14511") == {"2023": 155000, "2024": 155400}
    assert rs.reihe_aus_ffcsv(alq_csv(), "ERWP10", "09162") == {}  # anderer Kreis


def test_langes_format_und_klare_fehler():
    lang = "Zeit;1_Merkmal_Code;1_Auspraegung_Code;Wertmerkmal;Wert\n2024;KREISE;14511;WOHN01;365\n2024;KREISE;14511;FLC001;30000\n"
    assert rs.reihe_aus_ffcsv(lang, "WOHN01", "14511") == {"2024": 365}
    with pytest.raises(rs.FormatFehler, match="Kopfzeile"):
        rs.reihe_aus_ffcsv("Foo;Bar\n1;2\n", "ERWP10", "14511")
    mehrdeutig = "Zeit;1_Merkmal_Code;1_Auspraegung_Code;1_Auspraegung_Label;X1__a\n2024;GES;M;männlich;5\n2024;GES;W;weiblich;6\n"
    with pytest.raises(rs.FormatFehler, match="mehrere Werte"):
        rs.reihe_aus_ffcsv(mehrdeutig, "X1", None)


def test_abrufen_und_neubauquote():
    g = genesis_daten()
    assert g["arbeitslosenquote"]["wert"] == 7.8 and g["arbeitslosenquote"]["jahr"] == "2024"
    assert g["arbeitslosenquote"]["schluessel"] == "14511"
    nq = rs.neubauquote(g)
    assert nq["fertig_je_jahr"] == pytest.approx(388.33, abs=0.01)
    assert nq["bestand"] == 155400 and nq["jahre"] == "2022–2024"
    assert nq["quote"] == pytest.approx(388.333 / 155400 * 100, rel=1e-4)
    assert rs.wert({"alt": {"csv": "roh"}}, "alt") is None  # alte Cache-Form wird ignoriert


def test_standort_nutzt_regionalstatistik_mit_vorrang_der_eigenen_angaben():
    a = abgleich()
    a["genesis"] = genesis_daten()
    s = so.bewerten(objekt(), a, {"arbeitslosenquote_prozent": 3.0, "abgerufen": "2026-01-01"}, so.StandortEingaben())
    alq = next(i for i in s.makro.indikatoren if i.key == "arbeitslosenquote")
    assert alq.wert == "7,8 %" and "Regionalstatistik" in alq.quelle  # amtlich vor KI
    neu = next(i for i in s.zukunft.indikatoren if i.key == "neubau_konkurrenz")
    assert neu.punkte == 1.0 and "0,25 %" in neu.wert and "388 Wohnungen" in neu.wert  # 0,25 % ≤ 0,3 %
    assert any("Regionaldatenbank" in q for q in s.quellen)
    eigen = so.StandortEingaben(arbeitslosenquote=4.0, neubau_konkurrenz="hoch")
    s = so.bewerten(objekt(), a, None, eigen)
    assert next(i for i in s.makro.indikatoren if i.key == "arbeitslosenquote").wert == "4,0 %"
    assert next(i for i in s.zukunft.indikatoren if i.key == "neubau_konkurrenz").wert == "hoch"


def test_risiko_arbeitslosenquote_aus_regionalstatistik():
    from realestate import risiken
    from realestate.config import default_assumptions
    from realestate.pipeline import run

    p = objekt()
    erg = run(p, default_assumptions(), mit_prognose=False)
    a = abgleich()
    a["genesis"] = genesis_daten()
    pts = [x for x in risiken.bewerten(p, erg.fin, erg.tax, abgleich=a) if "Arbeitslosenquote" in x.text]
    assert pts and pts[0].text == "Arbeitslosenquote 7,8 % (Kreis, 2024)" and pts[0].quelle == "Regionalstatistik"


def test_zugang_nachtraeglich_holt_nur_regionalstatistik(monkeypatch, tmp_path):
    db = Storage(tmp_path / "m.sqlite")
    a = md.Abgleich(abgerufen="2099-01-01T00:00:00", gemeinde={"name": "Chemnitz", "ags": "14511000"})
    a.abgerufen = __import__("datetime").datetime.now().isoformat(timespec="seconds")
    db.marktdaten_put(md.cache_key(None, None, "Chemnitz", None, None), a.to_json())
    aufrufe: list[str] = []

    def fake_wert(zugang, tabelle, key, quelle, regionalvariable="GEMEIN", startjahr=None):  # noqa: ANN001
        aufrufe.append(tabelle)
        assert regionalvariable == "KREISE" and key == "14511" and startjahr
        return {"csv": ANTWORTEN[tabelle]()}

    monkeypatch.setattr(md, "genesis_wert", fake_wert)
    monkeypatch.setattr(md, "adresse_aufloesen", lambda *a: pytest.fail("kein neuer Gesamtabgleich"))
    ohne = md.live_abgleich(None, None, "Chemnitz", storage=db)
    assert ohne.genesis is None and not aufrufe
    mit = md.live_abgleich(None, None, "Chemnitz", storage=db, genesis_token=("n", "p"))
    assert set(aufrufe) == set(ANTWORTEN) and rs.wert(mit.genesis, "arbeitslosenquote")["wert"] == 7.8
    aufrufe.clear()
    md.live_abgleich(None, None, "Chemnitz", storage=db, genesis_token=("n", "p"))
    assert not aufrufe  # jetzt im Cache


def test_anmeldefehler_wird_gemeldet(monkeypatch, tmp_path):
    def kaputt(*a, **k):  # noqa: ANN002, ANN003
        raise RuntimeError("GENESIS: Sie sind nicht berechtigt")

    monkeypatch.setattr(md, "genesis_wert", kaputt)
    a = md.Abgleich(abgerufen="2026-01-01T00:00:00")
    md._genesis_holen(a, ("n", "p"), "14511000")
    assert a.genesis == {} and len(a.fehler) == 3 and all(f.startswith("Regionalstatistik") for f in a.fehler)


def test_zugang_pruefen():
    class Antwort:
        status_code = 200

        def __init__(self, d: dict) -> None:
            self.d = d

        def json(self) -> dict:
            return self.d

    gesendet = {}

    def post(url, headers, data, timeout):  # noqa: ANN001
        gesendet.update(url=url, headers=headers)
        return Antwort({"Status": "Sie wurden erfolgreich an- und abgemeldet!"})

    ok, meldung = rs.zugang_pruefen(("ich@example.org", "geheim"), post=post)
    assert ok and "erfolgreich" in meldung
    assert gesendet["url"].startswith("https://www.regionalstatistik.de/") and gesendet["headers"]["username"]
    ok, _ = rs.zugang_pruefen("token", post=lambda *a, **k: Antwort({"Code": 15, "Content": "nicht berechtigt"}))
    assert not ok


def test_zeilenenden_nur_cr_und_kaputte_csv():
    """Regression: csv.Error („new-line character …“) rutschte als „Abruf fehlgeschlagen (Error)“ durch."""
    import pytest

    from realestate import regionalstatistik as rs

    assert rs.reihe_aus_ffcsv("Zeit;ERWP10\r2020;5,1\r2021;5,2", "ERWP10") == {"2020": 5.1, "2021": 5.2}
    with pytest.raises(rs.FormatFehler, match="CSV nicht lesbar"):
        rs.reihe_aus_ffcsv("Zeit;ERWP10\n" + '"' + "x" * 200_000, "ERWP10")
