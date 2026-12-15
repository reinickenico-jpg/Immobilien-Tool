"""Neue Analyse in sechs Schritten (PR J): Zuordnung offener Angaben, Fortschritt, Zwischenspeichern, Import → Analyse."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest
from streamlit.util import calc_hash

from realestate import erfassung_schritte as es
from realestate.models import Property, RentType, Unit

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def _voll() -> Property:
    return Property(
        name="Voll",
        adresse="Hauptstr. 1",
        ort="Aue",
        bundesland="Sachsen",
        kaufpreis=100_000,
        provision_quote=0.0357,
        baujahr=1990,
        units=[
            Unit(
                bezeichnung="WE 1",
                wohnflaeche=60,
                ist_miete=400,
                mietart=RentType.KALT,
                hausgeld_nicht_umlagefaehig=60,
            )
        ],
    )


def test_sechs_schritte_in_reihenfolge():
    assert es.TITEL == (
        "Objekt",
        "Kaufpreis & Nebenkosten",
        "Einheiten & Mieten",
        "Gebäude & Zustand",
        "Finanzierung",
        "Prüfen & Ergebnis",
    )
    assert es.naechster("Objekt") == "Kaufpreis & Nebenkosten"
    assert es.naechster("Prüfen & Ergebnis") == "Prüfen & Ergebnis"


def test_offene_angaben_landen_im_richtigen_schritt():
    p = Property(name="leer", units=[Unit(bezeichnung="WE 1")])
    offen = es.offene_je_schritt(p)
    assert [f.feld for f in offen["Kaufpreis & Nebenkosten"]] == ["Kaufpreis", "Provision"]
    assert {f.feld.split(" (")[0] for f in offen["Einheiten & Mieten"]} >= {"Wohnfläche", "IST-Miete"}
    assert {f.feld for f in offen["Objekt"]} == {"Bundesland", "Baujahr", "Adresse mit Hausnummer"}
    assert offen["Finanzierung"] == [] and offen["Gebäude & Zustand"] == []
    # jede offene Angabe genau einmal zugeordnet
    from realestate.eingabe import fehlende_angaben

    assert sum(len(v) for v in offen.values()) == len(fehlende_angaben(p))


def test_fortschritt_zaehlt_nur_gespeicherte_vollstaendige_schritte():
    p = _voll()
    assert es.fortschritt(p, []) == 0
    assert es.erledigt(p, ["Objekt", "Finanzierung"]) == ["Objekt", "Finanzierung"]
    leer = Property(name="leer", units=[Unit(bezeichnung="WE 1")])
    assert es.erledigt(leer, es.TITEL) == ["Gebäude & Zustand", "Finanzierung", "Prüfen & Ergebnis"]
    assert es.fortschritt(p, es.TITEL) == 1.0


def test_erster_offener_schritt():
    leer = Property(name="leer", units=[Unit(bezeichnung="WE 1")])
    assert es.erster_offener(leer, []) == "Objekt"  # Bundesland fehlt (wichtig)
    p = _voll()
    assert es.erster_offener(p, []) == "Objekt"  # nichts offen, aber noch nichts gespeichert
    assert es.erster_offener(p, es.TITEL[:3]) == "Gebäude & Zustand"
    assert es.erster_offener(p, es.TITEL) == "Prüfen & Ergebnis"


def test_finanzierung_und_live_ergebnis(tmp_path, monkeypatch):
    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    at = AppTest.from_file(APP, default_timeout=60).run()
    at._page_hash = calc_hash("erfassen")  # noqa: SLF001
    at.run()
    at.session_state["prop"] = _voll()
    at.session_state["erf_schritt"] = "Finanzierung"
    at.run()
    assert not at.exception
    assert any(m.label.endswith("Cashflow / Monat") for m in at.metric)  # Ergebnis am Rand
    # Projektstandard: Bank finanziert den Kaufpreis – Eigenkapital-Eingabe erst im Modus „individuell“
    assert at.session_state["ass"].financing.finanzierungsmodus == "kaufpreis"
    assert not any(n.label == "Eigenkapital €" for n in at.number_input)
    next(r for r in at.radio if r.label == "Eigenkapital festlegen über").set_value("individuell").run()
    next(n for n in at.number_input if n.label == "Eigenkapital €").set_value(30_000.0)
    next(n for n in at.number_input if n.label == "Sollzins %").set_value(4.0)
    next(b for b in at.button if b.label == "Schritt speichern").click().run()
    assert not at.exception
    f = at.session_state["ass"].financing
    assert (f.eigenkapital, round(f.sollzins, 4)) == (30_000.0, 0.04)
    ek = next(m for m in at.metric if m.label == "Eigenkapitalbedarf")
    assert ek.value  # neu gerechnet, nicht leer


def test_text_import_fuehrt_direkt_zur_analyse_mit_luecken(tmp_path, monkeypatch):
    """Exposé rein, Analyse raus: nach dem Einlesen öffnet sich die Analyse mit markierten Lücken."""
    import realestate.marktdaten as md

    def offline(*a, **k):  # noqa: ANN002, ANN003, ANN202
        raise md.DatenquelleFehler("offline (Test)")

    monkeypatch.setattr(md, "_nominatim", offline)
    monkeypatch.setattr(md, "_get", offline)
    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    at = AppTest.from_file(APP, default_timeout=120).run()
    at._page_hash = calc_hash("erfassen")  # noqa: SLF001
    at.run()
    next(x for x in at.text_area if x.label == "Exposé-/Inseratstext").set_value(
        "Mehrfamilienhaus in 08324 Bockau\nKaufpreis: 72.000 €\nBaujahr: 1905\nWohnfläche: 118 m²"
    )
    next(b for b in at.button if b.label == "Text auswerten").click().run()
    assert not at.exception
    assert "_import_hinweis" in at.session_state
    assert any("Eingelesen:" in m.value for m in at.markdown)
    knoepfe = [b.label for b in at.button if b.label.endswith("ergänzen")]
    assert knoepfe and all(k.startswith("„") for k in knoepfe)
    # Sprung in den Erfassungsschritt mit der Lücke
    next(b for b in at.button if b.label.endswith("ergänzen")).click().run()
    assert not at.exception
    assert at.session_state["erf_schritt"] in es.TITEL
