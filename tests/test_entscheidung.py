"""Roadmap #21: Kauf-Freigabe, Ausschlusskriterien und Memorandum (UI und Export mit gleichen Zahlen)."""

import io

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader

from realestate import entscheidung as ent
from realestate.models import Property, RentType, Unit
from realestate.pipeline import run
from realestate.risiken import SCHLECHT, Punkt


def gutes_objekt() -> Property:
    """Vollständig belegtes Objekt mit 15,9 % Bruttorendite (1.061,30 € × 12 ÷ 80.000 €)."""
    p = Property(
        name="Musterpaket",
        kaufpreis=80_000,
        bundesland="Thüringen",
        provision_quote=0.0357,
        adresse="Musterstr. 1",
        ort="Erfurt",
        baujahr=1995,
        energieklasse="C",
        erbbaurecht=False,
        weg_ruecklage_bestand=9_000,
        angegebene_wohnflaeche_gesamt=150,
        units=[
            Unit(
                bezeichnung=f"WE {i}",
                wohnflaeche=50,
                vermietet=True,
                ist_miete=1061.30 / 3,
                mietart=RentType.KALT,
                hausgeld_nicht_umlagefaehig=60,
                weg_zufuehrung=25,
            )
            for i in (1, 2, 3)
        ],
    )
    return p


def test_freigabe_bei_vollstaendigen_daten(ass):
    a = run(gutes_objekt(), ass, mit_prognose=False)
    e = ent.entscheiden(a)
    assert a.verhandlung.abbruchgrenze >= 80_000
    assert e.status == ent.FREIGABE and e.freigegeben
    assert any("Finanzierungszusage" in s for s in e.naechste_schritte)


def test_fehlende_kritische_daten_sperren_freigabe(ass):
    p = gutes_objekt()
    p.provision_quote = None  # kritisches Feld
    e = ent.entscheiden(run(p, ass, mit_prognose=False))
    assert e.status == ent.GESPERRT and not e.freigegeben
    assert any("Provision" in b for b in e.begruendung)
    assert any(s.startswith("Klären und belegen: Provision") for s in e.naechste_schritte)


def test_ausschluss_geht_vor(ass):
    p = gutes_objekt()
    p.erbbaurecht = True
    p.provision_quote = None
    e = ent.entscheiden(run(p, ass, mit_prognose=False))
    assert e.status == ent.NEIN
    assert any(k.name == "Erbbaurecht" and k.erfuellt for k in e.ausschluesse)


def test_unbekannte_werte_loesen_keinen_ausschluss_aus(ass):
    p = gutes_objekt()
    p.energieklasse = None
    krit = {k.name: k for k in ent.ausschlusskriterien(run(p, ass, mit_prognose=False))}
    assert krit["Energieklasse H"].erfuellt is None
    assert krit["Kaufpreis mehr als 10 % über oberem Marktwert"].erfuellt is None  # Band ohne eigene Daten unbekannt
    assert not any("DSCR" in k for k in krit)  # preisabhängig -> Abbruchgrenze statt Ausschluss


def test_preis_ueber_abbruchgrenze_verhandeln(ass):
    p = gutes_objekt()
    p.kaufpreis = 150_000  # Bruttorendite 8,5 %: kein Ausschluss, aber über der Abbruchgrenze
    a = run(p, ass, mit_prognose=False)
    e = ent.entscheiden(a)
    assert e.status == ent.VERHANDELN, (e.begruendung, [k for k in e.ausschluesse if k.erfuellt])
    assert any(s.startswith("Erstangebot") for s in e.naechste_schritte)


def test_risiken_und_aufgaben_fliessen_ein(ass):
    pts = [Punkt("Objekt & Zustand", SCHLECHT, "Dach 1960", "Besichtigung"), Punkt("Ort & Lage", "gut", "zentral")]
    e = ent.entscheiden(run(gutes_objekt(), ass, mit_prognose=False), pts, offene_aufgaben=["Grundbuch anfordern"])
    assert e.risiken == ["Objekt & Zustand: Dach 1960"]
    assert "Aufgabe: Grundbuch anfordern" in e.naechste_schritte


def test_export_hat_gleiche_zahlen_wie_oberflaeche(ass):
    a = run(gutes_objekt(), ass, mit_prognose=False)
    e = ent.entscheiden(a)
    zahlen = {z.bezeichnung: z for z in e.zeilen if z.zahl is not None}
    assert zahlen["Angebotspreis"].zahl == a.fin.kosten.kaufpreis
    assert zahlen["Abbruchgrenze"].zahl == a.verhandlung.abbruchgrenze
    assert zahlen["CF nach Steuern / Monat"].zahl == a.tax.cf_nach_steuern_monat

    ws = load_workbook(io.BytesIO(ent.memorandum_excel(a, e))).active
    excel = {r[1]: (r[2], r[3]) for r in ws.iter_rows(min_row=6, values_only=True)}
    for z in e.zeilen:
        if z.einheit != "text":
            zahl, text = excel[z.bezeichnung]
            assert text == z.text
            assert zahl is None if z.zahl is None else zahl == pytest.approx(z.zahl, rel=1e-12)

    pdf = "".join(s.extract_text() for s in PdfReader(io.BytesIO(ent.memorandum_pdf(a, e))).pages)
    for z in e.zeilen:
        if z.einheit in ("eur", "pct", "num"):
            assert ent.pdf_text(z.text) in pdf, z


def test_pdf_text_ersetzt_sonderzeichen():
    assert ent.pdf_text("1.000 € – ≥ 5 m² ✅") == "1.000 EUR - >= 5 m2 [ok]"


def test_excel_speichert_inseratstext_nie_als_formel(ass):
    p = gutes_objekt()
    p.name = '=HYPERLINK("http://example.invalid","x")'
    a = run(p, ass, mit_prognose=False)
    ws = load_workbook(io.BytesIO(ent.memorandum_excel(a, ent.entscheiden(a)))).active
    zellen = [c for zeile in ws.iter_rows() for c in zeile if isinstance(c.value, str) and c.value.startswith("=")]
    assert zellen and all(c.data_type == "s" for c in zellen)


def test_hochwasser_hoch_erscheint_als_risiko_und_senkt_sicherheit(ass):
    p = gutes_objekt()
    ohne = run(p, ass, mit_prognose=False)
    mit = run(p, ass, mit_prognose=False, hochwasser_stufe="hoch")
    assert mit.hochwasser_stufe == "hoch"
    assert any("Überschwemmungsgebiet (festgesetzt" in r for r in mit.risiken)
    assert len(mit.risiken) == len(ohne.risiken) + 1
    s_ohne = ohne.bewertung.kriterien["Investitionssicherheit"]
    s_mit = mit.bewertung.kriterien["Investitionssicherheit"]
    assert s_mit == max(1, s_ohne - 1)


@pytest.mark.parametrize("stufe", [None, "unauffällig"])
def test_hochwasser_ohne_befund_kein_risikohinweis(ass, stufe):
    p = gutes_objekt()
    a = run(p, ass, mit_prognose=False, hochwasser_stufe=stufe)
    assert not any("Überschwemmungsgebiet" in r for r in a.risiken)


def test_hochwasser_ausschluss_nur_wenn_eingeschaltet(ass, monkeypatch):
    p = gutes_objekt()
    name = "Überschwemmungsgebiet (festgesetzt oder HQ100)"
    aus = {k.name for k in ent.ausschlusskriterien(run(p, ass, mit_prognose=False, hochwasser_stufe="hoch"))}
    assert name not in aus  # Standard: nur Risikohinweis, kein harter Ausschluss

    cfg = {**ent._cfg(), "ueberschwemmungsgebiet_festgesetzt_ausschliessen": True}
    monkeypatch.setattr(ent, "_cfg", lambda: cfg)
    krit = {
        s: {k.name: k for k in ent.ausschlusskriterien(run(p, ass, mit_prognose=False, hochwasser_stufe=s))}[name]
        for s in ("hoch", "mittel", "unauffällig", None)
    }
    assert krit["hoch"].erfuellt is True
    assert krit["mittel"].erfuellt is False
    assert krit["unauffällig"].erfuellt is False
    assert krit[None].erfuellt is None  # nicht abgefragt ist unbekannt, nicht „kein Risiko“
    assert "nicht abgefragt" in krit[None].detail
