"""Energieklasse aus dem Kennwert, Klasse aus dem Energieausweis, Grundbuchauszug lesen.

Alle Texte sind erfunden (keine echten Grundbücher, Personen oder Adressen)."""

from __future__ import annotations

from realestate import dokumente, grundbuch, importabgleich, ki, risiken
from realestate.models import Assumptions, Property, Unit
from realestate.pipeline import run
from realestate.validation import energieklasse

GRUNDBUCH = """Amtsgericht Musterstadt
Grundbuch von Musterstadt Blatt 4711
Wohnungsgrundbuch
Bestandsverzeichnis
1 100.000stel Miteigentumsanteil an dem Grundstück Flur 3 Flurstück 12
Abteilung I
Eigentümer: Erika Beispiel
Abteilung II
1 Beschränkte persönliche Dienstbarkeit (Leitungsrecht) für die Stadtwerke Musterstadt
2 Vorkaufsrecht für den jeweiligen Eigentümer, gelöscht am 01.02.2020
Abteilung III
1 150.000,00 EUR Grundschuld ohne Brief für die Beispielbank
2 Grundschuld zu 50.000,00 EUR für die Musterkasse
"""
ERBBAU = "Grundbuch von Musterstadt Blatt 1\nWohnungserbbaugrundbuch\nBestandsverzeichnis\nAbteilung II\nkeine"


def test_energieklasse_aus_kennwert_abgeleitet_oder_genannt():
    assert energieklasse(Property(energiekennwert=112)) == ("D", True)
    assert energieklasse(Property(energiekennwert=45)) == ("A", True)
    assert energieklasse(Property(energiekennwert=112, energieklasse="c")) == ("C", False)  # genannt hat Vorrang
    assert energieklasse(Property()) == (None, False)


def test_energieklasse_im_ausweis_nur_luecke_fuellen():
    fund = dokumente.energieklasse("Energieeffizienzklasse  D\nEndenergieverbrauch 112 kWh/(m²·a)")
    assert fund[0] == "D"
    assert dokumente.energieklasse("Effizienzklasse: A+")[0] == "A+"
    assert dokumente.energieklasse("Klasse der Wohnung: gehoben") is None
    neu, m = importabgleich.energieklasse_anwenden(Property(), fund)
    assert neu.energieklasse == "D" and "übernommen" in m[0]
    alt = Property(energieklasse="E")
    neu, m = importabgleich.energieklasse_anwenden(alt, fund)
    assert neu.energieklasse == "E" and "bitte prüfen" in m[0]


def test_staerken_risiken_nennen_abgeleitete_klasse():
    prop = Property(kaufpreis=100000, energiekennwert=210, units=[Unit(bezeichnung="WE 1", wohnflaeche=60)])
    A = run(prop, Assumptions())
    p = next(x for x in risiken.bewerten(prop, A.fin, A.tax) if x.text.startswith("Energieklasse"))
    assert p.bewertung == risiken.SCHLECHT and "Klasse G" not in p.text and "Energieklasse G" in p.text
    assert "abgeleitet" in p.text


def test_grundbuch_lasten_vermerke_grundschulden():
    assert dokumente.dokumenttyp(GRUNDBUCH, "Auszug.pdf") == "Grundbuchauszug"
    assert dokumente.dokumenttyp("", "Grundbuch WE 3.pdf") == "Grundbuchauszug"
    k = grundbuch.auslesen(GRUNDBUCH)
    assert k["gb_gelesen"] and "gb_erbbaurecht" not in k
    assert k["gb_abt2"][0].startswith("Vorkaufsrecht:") and "(gelöscht?)" in k["gb_abt2"][0]
    assert any(x.startswith("Leitungsrecht:") for x in k["gb_abt2"])
    assert k["gb_grundschulden_summe"] == 200000.0 and k["gb_grundschulden_anzahl"] == 2.0
    assert grundbuch.auslesen("Mietvertrag über Wohnraum, Abteilung Vermietung") == {}  # kein Grundbuch


def test_erbbaugrundbuch_fuellt_luecke_nie_nein_aus_schweigen():
    k = grundbuch.auslesen(ERBBAU)
    assert k["gb_erbbaurecht"] is True
    neu, m = importabgleich.erbbaurecht_anwenden(Property(), k)
    assert neu.erbbaurecht is True and "übernommen" in m[0]
    neu, m = importabgleich.erbbaurecht_anwenden(Property(erbbaurecht=False), k)
    assert neu.erbbaurecht is False and any("bitte prüfen" in x for x in m)
    ohne_kopf = grundbuch.auslesen(GRUNDBUCH.replace("Wohnungsgrundbuch\n", ""))
    neu, _ = importabgleich.erbbaurecht_anwenden(Property(), ohne_kopf)
    assert neu.erbbaurecht is None  # kein Erbbaurecht gefunden ≠ „nein“


def test_wohnungsgrundbuch_belegt_volleigentum():
    """Regression: Ein gelesener Grundbuchauszug ließ „Grundbuch/Erbbaurecht geprüft“ auf „nicht geprüft“ stehen.
    Der Kopf „Wohnungsgrundbuch“ belegt Volleigentum (ein Erbbaurecht hieße „Wohnungserbbaugrundbuch“)."""
    k = grundbuch.auslesen(GRUNDBUCH)
    assert k["gb_volleigentum"] is True and "gb_erbbaurecht" not in k
    neu, m = importabgleich.erbbaurecht_anwenden(Property(), k)
    assert neu.erbbaurecht is False and "Volleigentum" in m[0] and any("Leitungsrecht" in x for x in m)
    neu, _ = importabgleich.erbbaurecht_anwenden(Property(erbbaurecht=True), k)
    assert neu.erbbaurecht is True  # vorhandener Wert wird nie überschrieben
    assert "gb_volleigentum" not in grundbuch.auslesen(ERBBAU)
    mit_last = grundbuch.auslesen(GRUNDBUCH.replace("Leitungsrecht", "Erbbaurecht"))
    assert mit_last.get("gb_erbbaurecht") and "gb_volleigentum" not in mit_last  # Abt. II geht vor dem Kopf


def test_grundbuch_in_staerken_und_risiken():
    prop = Property(kaufpreis=100000, units=[Unit(bezeichnung="WE 1", wohnflaeche=60)])
    A = run(prop, Assumptions())
    kz = grundbuch.auslesen(GRUNDBUCH)
    pts = [x for x in risiken.bewerten(prop, A.fin, A.tax, dok_kennzahlen=kz) if x.kategorie == "Recht & Lasten"]
    texte = " | ".join(x.text for x in pts)
    assert "Leitungsrecht" in texte and "200.000 €" in texte and "Grundbuch (Abt. II" not in texte
    vork = next(x for x in pts if "Vorkaufsrecht" in x.text)
    assert vork.bewertung == risiken.NEUTRAL and "evtl. gelöscht" in vork.text
    ohne = [x for x in risiken.bewerten(prop, A.fin, A.tax) if x.kategorie == "Recht & Lasten"]
    assert any("Grundbuch (Abt. II" in x.text for x in ohne)


def test_claude_antwort_mit_grundbuch_und_energie():
    antwort = (
        '{"dokumenttypen": ["Grundbuchauszug"], "ruecklage_stand_eur": null, "ruecklage_zufuehrung_eur_jahr": null,'
        ' "hausgeld_monat_eur": null, "sonderumlagen": [], "geplante_massnahmen": [], "funde": [], "fazit": "",'
        ' "erbbaurecht": "nein", "grundbuch_lasten_abt2": ["Wohnungsrecht: für Max Beispiel"],'
        ' "grundschulden_summe_eur": "120.000,00", "energieeffizienzklasse": "E"}'
    )
    d = ki.antwort_einlesen(antwort, ki.KiDokumente)
    kz = ki.dokumente_kennzahlen(d)
    assert kz["gb_gelesen"] and "gb_erbbaurecht" not in kz and kz["gb_grundschulden_summe"] == 120000.0
    assert grundbuch.schwere(kz["gb_abt2"][0]) == 3 and d.energieeffizienzklasse == "E"


def test_analyse_uebersicht_zeigt_objektkasten(tmp_path, monkeypatch):
    from streamlit.testing import v1 as st_testing
    from tests.test_app import APP, offline_machen, seite_oeffnen

    monkeypatch.setenv("IMMO_DATEN", str(tmp_path))
    offline_machen(monkeypatch)
    at = st_testing.AppTest.from_file(APP, default_timeout=120).run()
    seite_oeffnen(at, "Objekt erfassen")
    [b for b in at.button if b.label == "Beispiel laden"][0].click().run()
    seite_oeffnen(at, "Analyse")
    assert not at.exception
    kasten = next(m.value for m in at.markdown if m.value.startswith("**Objekt**"))
    assert "Energie:" in kasten and "Erbbaurecht:" in kasten and "Grundbuch: nicht gelesen" in kasten


def test_datenqualitaet_zaehlt_kennwert_als_beleg():
    from realestate import datenqualitaet

    prop = Property(kaufpreis=100000, energiekennwert=112, units=[Unit(bezeichnung="WE 1", wohnflaeche=60)])
    A = run(prop, Assumptions())
    zeile = next(z for z in datenqualitaet.bewerten(prop, A.fin).felder if z.schluessel == "energie")
    assert zeile.status == datenqualitaet.BELEGT and zeile.detail.startswith("D (aus 112")
