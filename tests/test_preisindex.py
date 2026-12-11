"""Wertentwicklung im Kreistyp: Einlesen der amtlichen Excel-Dateien, Raten, Vorschlag und mitgelieferte Tabelle."""

from __future__ import annotations

import io
from datetime import date

import pytest
from openpyxl import Workbook

from realestate import preisindex as pi

KOPF_ETW = (
    "Statistik",
    "Preisindex",
    "Basisjahr",
    "Siedlungsstruktureller_Kreistyp",
    "Vierteljahr",
    "Jahr",
    "Indexwert",
)
TYPEN_BERICHT = (
    "Metropolen \n(Berlin, Hamburg, München, Köln, \nFrankfurt am Main, Stuttgart, Düsseldorf)",
    "Kreisfreie Großstädte \n(ohne Metropolen)",
    "Städtische Kreise ",
    "Ländliche Kreise\n mit Verdichtungsansätzen",
    "Dünn besiedelte \nländliche Kreise",
)


def etw_blatt(extra: list[tuple] | None = None) -> list[tuple]:
    """Jede Reihe: 2. Quartal 2016 bis 2. Quartal 2026, Index steigt um 1 Punkt je Jahr ab 90."""
    zeilen = [KOPF_ETW]
    for typ in TYPEN_BERICHT:
        for jahr in range(2016, 2027):
            zeilen.append(("PI", "ETW", "2025", typ, "2. Vierteljahr", str(jahr), 90 + (jahr - 2016)))
    return zeilen + (extra or [])


def bbsr_blatt(anzahl: int = 400) -> list[tuple]:
    zeilen = [("KRS2025", "KRS_NAME", "KTU2025", "KTU_NAME"), ("Kennziffer", "Name", "Kennziffer", "Name")]
    zeilen += [(f"{10000 + i:05d}000", f"Kreis {i}", 1 + i % 4, "x") for i in range(anzahl)]
    return zeilen + [("14511000", "Chemnitz, Stadt", 1, "kreisfreie Großstadt")]


def als_xlsx(blaetter: dict[str, list[tuple]]) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for name, zeilen in blaetter.items():
        ws = wb.create_sheet(name)
        for z in zeilen:
            ws.append(list(z))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_jahresrate_gleiches_quartal():
    reihe = [[2016, 2, 100.0], [2021, 2, 150.0], [2026, 2, 165.0]]
    assert pi.jahresrate(reihe, 5) == pytest.approx(1.1**0.2 - 1)  # 165 / 150 = +10 % in 5 Jahren
    assert pi.jahresrate(reihe, 10) == pytest.approx(1.65**0.1 - 1)
    assert pi.jahresrate(reihe, 3) is None  # Vergleichsquartal fehlt → nie raten
    assert pi.jahresrate([], 5) is None


def test_etw_reihen_einlesen_ohne_unklare_werte():
    extra = [
        ("PI", "ETW", "2025", TYPEN_BERICHT[1], "3. Vierteljahr", "2015", 50.0),
        ("PI", "ETW", "2025", TYPEN_BERICHT[1], "3. Vierteljahr", "2015", 51.0),  # doppelt → unklar, fällt weg
        ("PI", "ETW", "2025", TYPEN_BERICHT[2], "4. Vierteljahr", "2015", "."),  # geheim/unbekannt
        ("PI", "ETW", "2025", "Unbekannter Typ", "1. Vierteljahr", "2016", 70.0),
        (None,) * 7,
    ]
    reihen, stand = pi.etw_reihen(etw_blatt(extra))
    assert set(reihen) == set(pi.KREISTYPEN) and stand == "2. Vierteljahr 2026"
    assert [2015, 3, 50.0] not in reihen["1"] and len(reihen["1"]) == 11
    assert all(w[0] != 2015 for w in reihen["2"])
    assert reihen["metropole"][-1] == [2026, 2, 100.0]


def test_etw_reihen_formatfehler():
    with pytest.raises(pi.FormatFehler, match="Spalte fehlt"):
        pi.etw_reihen([("Jahr", "Indexwert")])
    with pytest.raises(pi.FormatFehler, match="unvollständig"):
        pi.etw_reihen([z for z in etw_blatt() if z[3] != TYPEN_BERICHT[4]])
    with pytest.raises(pi.FormatFehler, match="leer"):
        pi.etw_reihen([])


def test_kreistypen_bbsr():
    kreise = pi.kreistypen_bbsr(bbsr_blatt())
    assert kreise["14511"] == "1" and kreise["10001"] == "2" and len(kreise) == 401
    with pytest.raises(pi.FormatFehler, match="nur 10 Kreise"):
        pi.kreistypen_bbsr(bbsr_blatt(9))
    with pytest.raises(pi.FormatFehler, match="Spalten"):
        pi.kreistypen_bbsr([("GEM2025", "Name")])


def test_tabelle_aus_berichten():
    t = pi.tabelle_aus_berichten(
        als_xlsx({"Titel": [("Bericht",)], "csv-61262-b01": etw_blatt()}),
        als_xlsx({"Kreisreferenz": bbsr_blatt()}),
        "2026-12-11",
    )
    assert t["stand"] == "2. Vierteljahr 2026" and t["abgerufen"] == "2026-12-11"
    assert t["kreise"]["14511"] == "1" and len(t["etw"]["4"]) == 11 and "Destatis" in t["quelle"]
    with pytest.raises(pi.FormatFehler, match="fehlt"):
        pi.tabelle_aus_berichten(als_xlsx({"Titel": [("x",)]}), b"", "2026-12-11")
    with pytest.raises(pi.FormatFehler, match="nicht lesbar"):
        pi.tabelle_aus_berichten(b"keine Excel-Datei", b"", "2026-12-11")


def test_mitgelieferte_tabelle():
    t = pi.tabelle()
    assert set(t["etw"]) == set(pi.KREISTYPEN)
    assert all(len(r) >= 40 for r in t["etw"].values())  # mindestens 10 Jahre Quartale
    assert len(t["kreise"]) >= 395 and set(t["kreise"].values()) <= {"1", "2", "3", "4"}
    assert t["kreise"]["14511"] == "1"  # Chemnitz: kreisfreie Großstadt
    assert all(k in t["kreise"] for k in pi.METROPOLEN)  # Metropolen sind auch beim BBSR erfasst
    date.fromisoformat(t["abgerufen"])


def test_ermitteln_und_vorschlag_vorsichtig():
    w = pi.ermitteln("14 5 11 000")  # Leerzeichen wie in manchen Quellen
    assert w is not None and w.kreis == "14511" and w.kreistyp == "1"
    vorhanden = [r for r in w.raten.values() if r is not None]
    assert w.vorschlag == round(min(vorhanden), 3)
    assert w.raten[w.vorschlag_jahre] == min(vorhanden)
    berlin = pi.ermitteln("11000000")
    assert berlin is not None and berlin.kreistyp == pi.METROPOLE


def test_nie_raten():
    assert pi.ermitteln(None) is None
    assert pi.ermitteln("123") is None  # zu kurz für einen Kreisschlüssel
    assert pi.ermitteln("99999000") is None  # Kreis unbekannt


def _w(vorschlag: float | None = 0.016) -> pi.Wertentwicklung:
    return pi.Wertentwicklung(
        kreis="14511",
        kreistyp="1",
        kreistyp_name="kreisfreie Großstadt",
        stand="2. Vierteljahr 2026",
        raten={5: 0.0161, 10: 0.0483},
        vorschlag=vorschlag,
        vorschlag_jahre=5 if vorschlag is not None else None,
        quelle="Destatis",
        abgerufen="2026-12-11",
    )


def test_texte_und_vergleich():
    w = _w()
    assert pi.kurztext(w) == (
        "Eigentumswohnungen im Kreistyp kreisfreie Großstadt: 5 J. +1,6 % · 10 J. +4,8 % pro Jahr "
        "(Destatis, 2. Vierteljahr 2026)"
    )
    assert not pi.weicht_ab(w, 0.0164)  # gerundet gleich
    assert pi.weicht_ab(w, 0.01)
    assert "liegt unter der Entwicklung" in pi.vorschlag_text(w, 0.01)
    assert "liegt über der Entwicklung" in pi.vorschlag_text(w, 0.03)
    assert pi.vorschlag_text(w, 0.016).endswith("Entspricht der eingestellten Wertsteigerung.")
    assert not pi.weicht_ab(_w(None), 0.01) and "selbst einschätzen" in pi.vorschlag_text(_w(None), 0.01)


def test_verlauf_fuer_diagramm():
    x, y = pi.verlauf("1")
    assert len(x) == len(y) >= 40 and x[0].endswith(("Q1", "Q2", "Q3", "Q4")) and all(v > 0 for v in y)
    assert pi.verlauf("gibt es nicht") == ([], [])


def test_veraltet():
    t = {"abgerufen": "2026-01-01"}
    assert not pi.veraltet(t, date(2026, 3, 1))
    assert pi.veraltet(t, date(2027, 1, 1))


def test_fehlende_tabelle_verstaendlicher_fehler(tmp_path, monkeypatch):
    monkeypatch.setattr(pi, "datei", lambda: tmp_path / "fehlt.json")
    pi.tabelle.cache_clear()
    try:
        with pytest.raises(pi.PreisindexFehler, match="nicht lesbar"):
            pi.ermitteln("14511000")
    finally:
        pi.tabelle.cache_clear()


def test_hilfe_passt_zu_den_einstellungen():
    from pathlib import Path

    hilfe = " ".join((Path(__file__).resolve().parents[1] / "HILFE.md").read_text(encoding="utf-8").split())
    c = pi.cfg()
    jahre = c["zeitraeume_jahre"]
    assert f"letzten {jahre[0]} und {jahre[1]} Jahren" in hilfe
    assert f"älter als {c['daten_max_alter_tage']} Tage" in hilfe
    assert c["rundung_stellen"] == 3 and "gerundet auf 0,1 %" in hilfe  # 3 Stellen des Anteils = 0,1 %
