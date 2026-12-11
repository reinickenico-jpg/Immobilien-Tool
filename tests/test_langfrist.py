from __future__ import annotations

import pytest

from realestate import cockpit as ck
from realestate import langfrist
from realestate.config import default_assumptions
from test_cockpit import eingaben
from test_entscheidung import gutes_objekt


def test_specs_aus_konfiguration_und_eigene_werte():
    s = ck.szenario_specs()
    assert list(s) == ["optimistisch", "Basis", "vorsichtig"] and s["Basis"] == {}
    eigen = ck.szenario_specs(
        {"vorsichtig": {"miete_faktor": 0.9, "reparatur_je_qm": None, "unbekannt": 1}, "gibtsnicht": {"x": 1}}
    )
    assert eigen["vorsichtig"]["miete_faktor"] == 0.9
    assert "reparatur_je_qm" not in eigen["vorsichtig"]  # leer = aktuelle Annahme
    assert "unbekannt" not in eigen["vorsichtig"] and "gibtsnicht" not in eigen
    assert ck.szenario_specs()["vorsichtig"]["reparatur_je_qm"] == 50  # Konfiguration bleibt unverändert


def test_miet_und_wertsteigerung_ersetzen_prognose():
    ass = default_assumptions()
    ass.projection.mietsteigerung_modus = "stufen"
    _, a, _ = ck.szenario_anwenden(gutes_objekt(), ass, {"mietsteigerung_pa": 0.03, "wertsteigerung_pa": 0.0})
    assert a.projection.mietsteigerung_pa == 0.03 and a.projection.wertsteigerung_pa == 0.0
    assert a.projection.mietsteigerung_modus == "jaehrlich"
    assert ass.projection.mietsteigerung_modus == "stufen"  # Original unverändert


def test_eigene_specs_wirken_auf_szenarien():
    e = eingaben()
    ass = ck.rechner_annahmen(e, default_assumptions())
    prop = ck.rechner_objekt(e)
    basis = {x.name: x for x in ck.szenarien(prop, ass)}
    eigen = {x.name: x for x in ck.szenarien(prop, ass, ck.szenario_specs({"optimistisch": {"miete_faktor": 1.2}}))}
    assert eigen["optimistisch"].cf_monat > basis["optimistisch"].cf_monat
    assert eigen["Basis"].cf_monat == pytest.approx(basis["Basis"].cf_monat)


def test_langfristvergleich_meilensteine_und_reihenfolge():
    erg = {s.name: s for s in langfrist.vergleichen(gutes_objekt(), default_assumptions())}
    assert list(erg) == ["optimistisch", "Basis", "vorsichtig"]
    o, b, v = (erg[n] for n in ("optimistisch", "Basis", "vorsichtig"))
    assert [m.jahr for m in b.meilensteine] == [5, 10, 15, 20, 30]
    m10 = {s: next(m for m in x.meilensteine if m.jahr == 10) for s, x in erg.items()}
    assert m10["optimistisch"].equity > m10["Basis"].equity > m10["vorsichtig"].equity
    assert m10["vorsichtig"].restschuld > m10["Basis"].restschuld  # Reparatur mitfinanziert
    assert dict(o.verlauf)[30] > dict(b.verlauf)[30] > dict(v.verlauf)[30]
    # Verlauf = Gesamtergebnis der Meilensteine (gleiche Rechnung wie im Reiter Kennzahlen)
    assert dict(b.verlauf)[10] == pytest.approx(m10["Basis"].gesamtergebnis)


def test_langfrist_ohne_miete():
    p = gutes_objekt()
    for u in p.units:
        u.ist_miete = None
    erg = langfrist.vergleichen(p, default_assumptions())
    assert all(not s.meilensteine and not s.verlauf for s in erg)
    assert any("Prognose nicht möglich" in h for s in erg for h in s.hinweise)
