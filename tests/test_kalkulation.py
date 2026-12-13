"""Eigene Excel-Kalkulation als Vergleich (nie übernommen) und Bildvorschau bei den Dokumenten."""

import io

import pytest

from realestate import kalkulation
from realestate.config import default_assumptions
from realestate.pipeline import run

openpyxl = pytest.importorskip("openpyxl")


def _xlsx() -> bytes:
    """Erfundene Tabelle im Aufbau einer typischen Anleger-Kalkulation (Überschriften, Monat/Jahr-Spalten)."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Musterwohnung"
    ws["A3"], ws["D3"] = "Kaufpreis", "Hausgeld"  # Überschrift: rechts daneben Text → kein Wert
    ws["A5"], ws["B5"] = "Kaufpreis + Stellplatz", 80000
    ws["D5"], ws["E5"], ws["F5"] = "umlagefähig", 150, 1800
    ws["D6"], ws["E6"], ws["F6"] = "NU", 60, 720
    ws["A10"], ws["B10"] = "Grunderwerbsteuer", 0.055
    ws["D11"], ws["E11"] = "Zins", 0.04
    ws["D12"], ws["E12"] = "Tilgung", 0.02
    ws["A17"], ws["B17"], ws["C17"] = "Kaltmiete Wohnung", 510, 6120  # erste Zahl rechts = Monat
    ws["A21"], ws["B21"] = "Miete nach Leerstand Wohnung", 495  # darf „Kaltmiete“ nicht überschreiben
    ws["A37"], ws["B37"] = "Tilgung 2,00%", 133.33  # Betrag, nicht die Quote
    ws["A40"], ws["B40"] = "Cashflow", -25.5
    wb.create_sheet("Leer")["A1"] = "Notizen"
    puffer = io.BytesIO()
    wb.save(puffer)
    return puffer.getvalue()


def test_werte_mit_zelle_als_beleg():
    blaetter = kalkulation.blaetter(_xlsx())
    assert list(blaetter) == ["Musterwohnung"]  # Blatt ohne Werte erscheint nicht
    w = {x.schluessel: (x.wert, x.zelle) for x in blaetter["Musterwohnung"]}
    assert w["kaufpreis"] == (80000, "Musterwohnung!B5")
    assert w["kaltmiete"][0] == 510 and w["tilgung"][0] == 0.02 and w["zins"][0] == 0.04
    assert w["hausgeld_nu"][0] == 60 and w["hausgeld_u"][0] == 150 and w["cashflow"][0] == -25.5
    assert "darlehen" not in w  # nicht in der Tabelle → fehlt, nie 0


def test_vergleich_markiert_abweichungen(bockau):
    ass = default_assumptions()
    A = run(bockau, ass, mit_prognose=False)
    tool = kalkulation.tool_werte(bockau, ass, A)
    assert tool["kaufpreis"] == 79000 and tool["kaltmiete"] == 510
    zeilen = {z.schluessel: z for z in kalkulation.vergleichen(kalkulation.blaetter(_xlsx())["Musterwohnung"], tool)}
    assert zeilen["kaufpreis"].auffaellig and zeilen["kaufpreis"].abweichung == 1000
    assert not zeilen["kaltmiete"].auffaellig
    assert list(zeilen)[0] == "kaufpreis"  # Anzeige in fester Reihenfolge


def test_quote_toleranz_in_prozentpunkten():
    z = kalkulation.Vergleich("zins", "Sollzins", "pct", 0.0400, 0.0405, "A1")
    assert not z.auffaellig
    assert kalkulation.Vergleich("zins", "Sollzins", "pct", 0.04, 0.05, "A1").auffaellig
    assert not kalkulation.Vergleich("zins", "Sollzins", "pct", 0.04, None, "A1").auffaellig


def test_analyse_dokumente_zeigt_bild_und_vergleich(tmp_path, monkeypatch):
    from pathlib import Path

    from streamlit.testing.v1 import AppTest
    from streamlit.util import calc_hash

    from realestate.storage import Storage
    from test_app import offline_machen

    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    offline_machen(monkeypatch)
    from realestate.models import Property, Unit

    db = Storage(tmp_path / "immo.sqlite")
    pid = db.save_property(Property(name="Muster", kaufpreis=79000, units=[Unit(ist_miete=510)]))
    ordner = tmp_path / "dokumente" / str(pid)
    ordner.mkdir(parents=True)
    (ordner / "kalkulation.xlsx").write_bytes(_xlsx())
    png = bytes.fromhex(
        "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
        "1f15c4890000000d49444154789c6360f8cf000000030101a0a1b62a0000000049454e44ae426082"
    )
    (ordner / "grundriss.png").write_bytes(png)
    (ordner / "foto.heic").write_bytes(b"heic")
    for n, typ in (
        ("kalkulation.xlsx", "Kalkulation"),
        ("grundriss.png", "Bild/Grundriss"),
        ("foto.heic", "Bild/Grundriss"),
    ):
        db.add_document(pid, n, str(ordner / n), typ, None)
    db.close()

    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=120).run()
    at.session_state["prop"] = Storage(tmp_path / "immo.sqlite").load_property(pid)
    at.session_state["pid"] = pid
    at._page_hash = calc_hash("analyse")  # noqa: SLF001
    at.session_state["workspace_bereich"] = "Dokumente"
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    assert any("Vergleich mit deiner Kalkulation" in m.value for m in at.markdown)
    assert any("Bilder und Grundrisse (2)" in m.value for m in at.markdown)
    assert any("foto.heic" in c.value for c in at.caption)  # ohne Vorschau, aber genannt
    tabelle = next(d.value for d in at.dataframe if "Zelle" in d.value.columns)
    assert "! abweichend" in set(tabelle[""]) and "Musterwohnung!B5" in set(tabelle["Zelle"])


def _mappe(zeilen: list[tuple]) -> bytes:
    import openpyxl

    wb = openpyxl.Workbook()
    for z in zeilen:
        wb.active.append(list(z))
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def test_prozent_als_zahl_jahresmiete_und_textzellen():
    """Regression: „Zins in %“ mit 3,5 verglich 3,5 mit 0,035; „Kaltmiete p.a.“ wurde als Monatswert gelesen."""
    daten = _mappe([("Zins in %", 3.5), ("Tilgung (%)", 2), ("Kaltmiete p.a.", 6000), ("Darlehen", "90.000 €")])
    w = {x.schluessel: x.wert for x in kalkulation.blaetter(daten)["Sheet"]}
    assert w["zins"] == pytest.approx(0.035) and w["tilgung"] == pytest.approx(0.02)
    assert w["kaltmiete"] == pytest.approx(500) and w["darlehen"] == 90000
