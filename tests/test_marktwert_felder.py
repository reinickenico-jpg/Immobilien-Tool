"""Marktwert-Grundlagen: Eingabefelder gehören zum Objekt und zum gespeicherten Stand."""

from __future__ import annotations

from datetime import date

from realestate.marktwert import MarktwertEingaben


def test_widget_schluessel_je_objekt_und_stand():
    """Regression: Quelle/Stand des Berichts und Mietspiegel-Felder hatten feste Schlüssel – nach Objektwechsel
    oder „Auswahl übernehmen“ blieb der alte Feldinhalt stehen und wurde beim Speichern zurückgeschrieben."""
    from seiten.analyse import marktwert_stand

    leer = MarktwertEingaben()
    mit_quelle = MarktwertEingaben(gmb_quelle="GMB_2025.pdf, S. 3", gmb_stand=date(2025, 1, 1))
    assert marktwert_stand(1, leer) == marktwert_stand(1, MarktwertEingaben())  # stabil beim Tippen
    assert marktwert_stand(1, leer) != marktwert_stand(2, leer)  # anderes Objekt
    assert marktwert_stand(1, leer) != marktwert_stand(1, mit_quelle)  # nach Übernahme
