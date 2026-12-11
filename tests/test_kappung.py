"""Hinweis, wenn die angenommene Mietsteigerung die Kappungsgrenze (§ 558 Abs. 3 BGB) überschreitet."""

from __future__ import annotations

import pytest

from realestate.models import Assumptions
from realestate.projection import kappung_hinweis, max_mietsteigerung


def _stufen(intervall: int, erhoehung: float) -> Assumptions:
    a = Assumptions()
    a.projection.mietsteigerung_modus = "stufen"
    a.projection.stufen_intervall_jahre = intervall
    a.projection.stufen_erhoehung = erhoehung
    return a


@pytest.mark.parametrize(
    ("intervall", "erhoehung", "erwartet"),
    [(3, 0.10, 0.10), (2, 0.10, 0.21), (1, 0.10, 0.331), (5, 0.05, 0.05)],
)
def test_max_steigerung_in_drei_jahren(intervall, erhoehung, erwartet):
    assert max_mietsteigerung(_stufen(intervall, erhoehung)) == pytest.approx(erwartet)


def test_hinweis_nur_ueber_der_grenze():
    assert kappung_hinweis(_stufen(3, 0.10)) is None  # alle 3 Jahre +10 %: zulässig
    assert kappung_hinweis(_stufen(3, 0.20)) is None  # genau an der Grenze
    text = kappung_hinweis(_stufen(1, 0.10))
    assert text is not None and "33,1 %" in text and "20 %" in text
    assert kappung_hinweis(_stufen(3, 0.18), kappung=0.15) is not None  # Gebiet mit Kappungsgrenzenverordnung


def test_jaehrliche_steigerung():
    a = Assumptions()
    a.projection.mietsteigerung_pa = 0.02
    assert kappung_hinweis(a) is None
    a.projection.mietsteigerung_pa = 0.07  # 1,07³ − 1 = 22,5 %
    assert kappung_hinweis(a) is not None
