"""Rückmeldungen zu einem echten Objekt: Unterlagen lagen vor, das Tool hat sie aber nicht genutzt.

Abgedeckt: Jahresabrechnung erkannt, Zuführung je Wohnung aus dem Einzelwirtschaftsplan, Gebäudemerkmale aus
Protokollen, Warmmiete per Mietvertrag erkannt, Bundesland aus PLZ + Ort belegt, Mietvertrag-Hinweis in den
nächsten Aktionen, Titelbild ohne fremde Grundrisse."""

from __future__ import annotations

from realestate import datenqualitaet, dokumente, importabgleich, mietvertrag, trends, wegunterlagen
from realestate.finance import analyze
from realestate.models import Assumptions, Property, RentType, SourceEvidence, Status, Unit, UnitType


def _wohnung(**kw) -> Property:  # noqa: ANN003
    u = dict(typ=UnitType.WOHNUNG, bezeichnung="WE 12", ist_miete=520.0, mietart=RentType.KALT, vermietet=True)
    u.update(kw.pop("unit", {}))
    return Property(
        name="t", kaufpreis=95_000, bundesland="Sachsen", baujahr=1970, provisionsfrei=True, units=[Unit(**u)], **kw
    )


# --- Unterlagen erkennen ----------------------------------------------------------------------------------------


def test_jahresabrechnung_nicht_als_wirtschaftsplan():
    text = (
        "Jahresabrechnung 2023\nHausgeld Erhaltungsrücklage Wirtschaftsplan\nAbrechnungszeitraum 01.01.-31.12.2023\n"
        "Verteilerschlüssel MEA\nAbrechnungsspitze 123,45 €"
    )
    assert dokumente.dokumenttyp(text, "scan.pdf") == "Jahresabrechnung"
    assert dokumente.dokumenttyp("", "Einzelabrechnung 2023 WE 12.pdf") == "Jahresabrechnung"
    assert dokumente.dokumenttyp("Wirtschaftsplan 2025 Hausgeld Erhaltungsrücklage", "wp.pdf") == "Wirtschaftsplan"
    assert "Jahresabrechnung" in dokumente.typ_auswahl()


def test_zufuehrung_je_wohnung_aus_einzelwirtschaftsplan():
    text = "Einzelwirtschaftsplan 2025\nIhr Anteil\nZuführung Erhaltungsrücklage   45.000,00 €   612,48 €\n"
    kz = wegunterlagen.auslesen(text)
    assert kz["weg_zufuehrung_jahr"] == 45_000
    assert kz["weg_zufuehrung_einheit_jahr"] == 612.48
    neu, meldungen = importabgleich.zufuehrung_anwenden(_wohnung(), kz)
    assert neu.units[0].weg_zufuehrung == 51.04
    assert "übernommen" in meldungen[0]
    # eigener Wert bleibt
    eigen = _wohnung(unit={"weg_zufuehrung": 40.0})
    assert importabgleich.zufuehrung_anwenden(eigen, kz)[0] is eigen


def test_zufuehrung_nach_mea_und_nie_als_kopfanteil():
    kz = {"weg_zufuehrung_jahr": 12_000.0, "weg_mea_gesamt": 1000.0, "einheiten_weg": 20}
    mit_mea = _wohnung(unit={"mea": 50.0})
    assert importabgleich.zufuehrung_anwenden(mit_mea, kz)[0].units[0].weg_zufuehrung == 50.0
    ohne_mea = _wohnung()
    assert importabgleich.zufuehrung_anwenden(ohne_mea, kz)[0] is ohne_mea  # Kopfanteil wäre geraten


def test_zufuehrung_ohne_einzelplan_bleibt_offen():
    assert "weg_zufuehrung_einheit_jahr" not in wegunterlagen.auslesen("Zuführung Erhaltungsrücklage 612,48 €")


def test_gebaeudemerkmale_nur_mit_beleg():
    kz = wegunterlagen.gebaeudemerkmale(
        "Aufzugswartung 2.400,00 €. Das Gebäude ist nicht denkmalgeschützt. Liegt im förmlich festgelegten "
        "Sanierungsgebiet."
    )
    assert kz == {"geb_aufzug": True, "geb_denkmal": False, "geb_sanierungsgebiet": True}
    # Nachrüstung eines Aufzugs ist kein Beleg für einen vorhandenen
    assert "geb_aufzug" not in wegunterlagen.gebaeudemerkmale("Beschluss über den Einbau eines Personenaufzugs")
    # widersprüchliche Unterlagen: offen lassen
    zus = wegunterlagen.zusammenfuehren({"geb_denkmal": True}, {"geb_denkmal": False})
    assert zus["geb_denkmal"] is None
    p, meldungen = importabgleich.merkmale_anwenden(_wohnung(), {**kz, "geb_erhaltungssatzung": None}, "EV 2024.pdf")
    assert (p.aufzug, p.denkmal, p.sanierungsgebiet, p.erhaltungssatzung) == (True, False, True, None)
    assert any("EV 2024.pdf" in m for m in meldungen)


def test_merkmale_ueberschreiben_nie_und_sanierungsvermerk_im_grundbuch():
    p = _wohnung(aufzug=False)
    neu, meldungen = importabgleich.merkmale_anwenden(p, {"geb_aufzug": True, "gb_vermerke": ["Sanierungsvermerk"]})
    assert neu.aufzug is False and neu.sanierungsgebiet is True
    assert any("nicht überschrieben" in m for m in meldungen)


def test_unterlage_anwenden_mietvertrag_scan_meldet_statt_zu_schweigen():
    p = _wohnung()
    neu, meldungen = importabgleich.unterlage_anwenden(p, "Mietvertrag", "", "MV.pdf", {}, dokumente.MIN_TEXT)
    assert neu is p and "Scan ohne Text" in meldungen[0]


def test_unterlage_anwenden_fuellt_merkmale_und_zufuehrung():
    text = "Einzelabrechnung 2024\nIhr Anteil\nZuführung Instandhaltungsrücklage 30.000,00 € 480,00 €\nAufzugsnotruf"
    kz = wegunterlagen.auslesen(text)
    neu, _ = importabgleich.unterlage_anwenden(_wohnung(), "Jahresabrechnung", text, "ja.pdf", kz, dokumente.MIN_TEXT)
    assert neu.aufzug is True and neu.units[0].weg_zufuehrung == 40.0


# --- Miete --------------------------------------------------------------------------------------------------------


def test_mietvertrag_erkennt_warmmiete_im_inserat():
    p = _wohnung(unit={"ist_miete": 700.0, "mietart": RentType.UNKLAR})
    mv = mietvertrag.auslesen("Nettokaltmiete: 520,00 €\nBetriebskosten-Vorauszahlung: 110,00 €\nHeizkosten: 70,00 €")
    neu, meldungen = mietvertrag.anwenden(p, mv, "MV.pdf")
    u = neu.units[0]
    assert u.mietart == RentType.WARM and u.nebenkosten_vorauszahlung == 180.0 and u.ist_kaltmiete == 520.0
    assert analyze(neu, Assumptions()).miete.status == "belegt"
    assert "Warmmiete" in meldungen[0]


def test_aktion_bei_vorhandenem_mietvertrag():
    objekte = [{"id": 1, "name": "A", "miete_status": "angenommen", "mietvertrag_vorhanden": True}]
    text = trends.naechste_aktionen([], [], objekte)[0].text
    assert "Mietvertrag liegt vor" in text and "anfordern" not in text
    objekte[0]["mietvertrag_vorhanden"] = False
    assert "Mietverträge anfordern" in trends.naechste_aktionen([], [], objekte)[0].text


# --- Bundesland ---------------------------------------------------------------------------------------------------


def _bl_status(ort: str | None) -> str:
    p = _wohnung(plz="09112", ort=ort)
    p.evidence["bundesland"] = SourceEvidence(feld="bundesland", wert="Sachsen", status=Status.ANGENOMMEN, quelle="x")
    q = datenqualitaet.bewerten(p, analyze(p, Assumptions()))
    return next(f for f in q.felder if f.schluessel == "bundesland").status


def test_bundesland_aus_plz_und_ort_gilt_als_belegt():
    assert _bl_status("Chemnitz") == datenqualitaet.BELEGT
    assert _bl_status("Chemnitz-Kaßberg") == datenqualitaet.BELEGT
    assert _bl_status("Halle (Saale)") == datenqualitaet.ANGENOMMEN  # passt nicht zu Sachsen
    assert _bl_status(None) == datenqualitaet.ANGENOMMEN


# --- Titelbild ----------------------------------------------------------------------------------------------------


def test_titelbild_ohne_fremden_grundriss():
    eigene = dokumente.wohnungsnummern(["WE 12"])
    assert eigene == {"12"}
    namen = ["Grundriss WE 57.jpg", "Exposé.pdf", "bild_03.png", "Aussenansicht.jpg"]
    assert dokumente.titelbild_waehlen(namen, eigene) == "Aussenansicht.jpg"
    assert dokumente.titelbild_waehlen(["Grundriss WE 57.jpg", "Grundriss.png"], eigene) is None
    assert dokumente.titelbild_waehlen(["Grundriss WE 12.jpg"], eigene) == "Grundriss WE 12.jpg"
    assert dokumente.titelbild_waehlen(namen, eigene, gewaehlt="Grundriss WE 57.jpg") == "Grundriss WE 57.jpg"
    assert dokumente.titelbild_waehlen(["foto.heic"], eigene) is None  # Browser zeigt HEIC nicht
