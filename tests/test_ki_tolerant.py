"""Regression: von claude.ai eingefügte Antworten mit kleinen Formfehlern trotzdem übernehmen."""

import pytest

from realestate import ki


def test_fehlende_felder_deutsche_zahlen_und_ja_nein():
    antwort = """Hier ist das Ergebnis:
```json
{
  "titel": "2-Zi-Wohnung",
  "kaufpreis": "89.000",
  "provisionsfrei": "nein",
  "einheiten": [
    {"bezeichnung": "WE 1", "typ": "Wohnung", "wohnflaeche_qm": "62,5 m²", "vermietet": "ja",
     "miete_monat": 420, "mietart": "kalt"},
  ],
}
```"""
    d = ki.antwort_einlesen(antwort, ki.KiExpose)
    assert d.kaufpreis.wert == "89.000" and d.kaufpreis.beleg is None
    assert d.provisionsfrei is False and d.adresse is None and d.maengel == [] and d.baujahr.wert is None
    e = d.einheiten[0]
    assert e.wohnflaeche_qm == 62.5 and e.vermietet is True and e.miete_monat == 420 and e.zimmer is None


def test_kein_json_verstaendliche_meldung():
    with pytest.raises(ki.KiFehler, match="kein gültiges JSON"):
        ki.antwort_einlesen('{"titel": "x", "kaufpreis": }', ki.KiExpose)


def test_fehlende_werte_nie_null():
    d = ki.antwort_einlesen('{"gemeinde": "Zwickau"}', ki.KiStandort)
    assert d.leerstandsquote_prozent is None and d.quellen == [] and d.zusammenfassung == ""
