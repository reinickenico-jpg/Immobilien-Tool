"""Anlage-Cockpit: Karten, Filter, Kennzahlen, Phasen, Rechner, Szenarien, Höchstpreis, Bewertung, Beispieldaten."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from realestate import cockpit as ck
from realestate import prozess
from realestate.config import default_assumptions
from realestate.finance import analyze
from realestate.storage import Storage


@pytest.fixture
def db(tmp_path) -> Storage:
    return Storage(tmp_path / "c.sqlite")


def eingaben(**kw) -> ck.RechnerEingaben:
    basis = dict(
        kaufpreis=150_000,
        wohnflaeche=60,
        ist_miete=600,
        ziel_miete=650,
        bundesland="Sachsen",
        provision_quote=0.0357,
        notar_quote=0.02,
        renovierung=10_000,
        renovierung_finanziert=True,
        hausgeld_nicht_umlagefaehig=100,
        weg_zufuehrung=40,
        verwaltung=0,
        ruecklage_quote=0.01,
        leerstand_quote=0.03,
        sonstige=0,
        eigenkapital=20_000,
        zins=0.04,
        tilgung=0.02,
    )
    basis.update(kw)
    return ck.RechnerEingaben(**basis)


def test_alte_phasen_werden_uebersetzt(db):
    assert prozess.phase_normalisieren("Suche/Eingang") == "Neu"
    assert prozess.phase_normalisieren("Verhandlung") == "Angebot"
    assert prozess.phase_normalisieren("Übergabe") == "Gekauft"
    assert prozess.phase_normalisieren(None) == "Neu" and prozess.phase_normalisieren("Quatsch") == "Neu"
    assert prozess.KAUFPROZESS == [
        "Neu",
        "Vorauswahl",
        "Besichtigung",
        "Prüfung",
        "Angebot",
        "Finanzierung",
        "Notartermin",
        "Gekauft",
    ]
    assert set(prozess.PHASEN_AUFGABEN) <= set(prozess.PHASEN)
    from realestate.models import Property

    pid = db.save_property(Property(name="Alt"))
    db.set_status(pid, "Unterlagen angefragt")  # wie in einer Datenbank aus Version 0.12
    assert db.list_properties()[0]["status"] == "Prüfung"


def test_rechner_ohne_doppelzaehlung():
    e = eingaben()
    ass = ck.rechner_annahmen(e, default_assumptions())
    r = ck.rechnen(ck.rechner_objekt(e), ass)
    # Gesamtinvestition = Kaufpreis + Nebenkosten + Renovierung (einmal)
    assert r.gesamtinvestition == pytest.approx(150_000 + r.nebenkosten + 10_000)
    # finanzierte Renovierung: EK-Bedarf = eingesetztes EK
    assert r.eigenkapitalbedarf == pytest.approx(20_000)
    assert r.darlehen == pytest.approx(r.gesamtinvestition - 20_000)
    # CF = effektive Miete − nicht umlagef. (ohne WEG-Zuführung) − WEG-Zuführung − Verwaltung − Rücklage − sonstige − Rate
    erwartet = (
        r.effektive_miete - r.nicht_umlagefaehig - r.weg_zufuehrung - r.verwaltung - r.ruecklage - r.sonstige - r.rate
    )
    assert r.cf_monat == pytest.approx(erwartet)
    assert r.nicht_umlagefaehig == pytest.approx(60) and r.weg_zufuehrung == pytest.approx(40)
    assert r.ruecklage == pytest.approx(150_000 * 0.01 / 12)
    assert r.cf_jahr == pytest.approx(r.cf_monat * 12)
    assert r.bruttorendite == pytest.approx(600 * 12 / 150_000)
    # nicht finanzierte Renovierung erhöht den EK-Bedarf, nicht die Gesamtinvestition
    r2 = ck.rechnen(ck.rechner_objekt(eingaben(renovierung_finanziert=False)), ass)
    assert r2.gesamtinvestition == pytest.approx(r.gesamtinvestition)
    assert r2.eigenkapitalbedarf == pytest.approx(30_000)
    # Steuer separat
    assert r.steuer_effekt_monat == pytest.approx(r.cf_nach_steuern_monat - r.cf_monat)


def test_fehlende_miete_bleibt_unbekannt():
    e = eingaben(ist_miete=None)
    r = ck.rechnen(ck.rechner_objekt(e), ck.rechner_annahmen(e, default_assumptions()))
    assert r.cf_monat is None and r.bruttorendite is None


def test_szenarien_und_anschlussfinanzierung():
    e = eingaben()
    ass = ck.rechner_annahmen(e, default_assumptions())
    s = {x.name: x for x in ck.szenarien(ck.rechner_objekt(e), ass)}
    assert list(s) == ["optimistisch", "Basis", "vorsichtig"]
    assert s["optimistisch"].cf_monat > s["Basis"].cf_monat > s["vorsichtig"].cf_monat
    assert s["vorsichtig"].annahmen["Renovierung/Reparatur"] == pytest.approx(10_000 + 50 * 60)
    b, v = s["Basis"], s["vorsichtig"]
    assert b.restschuld_zinsbindung is not None
    assert b.cf_nach_zinsbindung_monat == pytest.approx(b.cf_monat + b.rate - b.rate_anschluss)
    assert v.rate_anschluss > b.rate_anschluss  # höherer Anschlusszins im vorsichtigen Szenario


def test_max_kaufpreis_erreicht_ziel_cashflow():
    e = eingaben(renovierung=0)
    ass = ck.rechner_annahmen(e, default_assumptions())
    prop = ck.rechner_objekt(e)
    m = ck.max_kaufpreis_kriterien(prop, ass, 30_000, ziel_cf=0)
    assert m.preis is not None and m.erreichbar and m.bindend.startswith("Cashflow")
    a2 = ass.model_copy(deep=True)
    a2.financing.eigenkapital = 30_000
    assert analyze(prop, a2, price=m.preis).cf_vor_steuern_monat == pytest.approx(0, abs=1)
    assert m.ergebnis.cf_monat == pytest.approx(0, abs=1)
    mehr_ek = ck.max_kaufpreis_kriterien(prop, ass, 60_000, ziel_cf=0)
    assert mehr_ek.preis > m.preis
    unmoeglich = ck.max_kaufpreis_kriterien(prop, ass, 0, ziel_cf=5_000)
    assert unmoeglich.preis is None and not unmoeglich.erreichbar and "nicht gleichzeitig" in unmoeglich.hinweis
    ohne_miete = ck.max_kaufpreis_kriterien(ck.rechner_objekt(eingaben(ist_miete=None)), ass, 30_000, ziel_cf=0)
    assert ohne_miete.preis is None and "fehlen" in ohne_miete.hinweis


def test_max_kaufpreis_mehrere_kriterien_kleinste_grenze_bindet():
    e = eingaben(renovierung=0, zins=0.035)
    ass = ck.rechner_annahmen(e, default_assumptions())
    prop = ck.rechner_objekt(e)
    nur_cf = ck.max_kaufpreis_kriterien(prop, ass, 50_000, ziel_cf=0)
    nur_rendite = ck.max_kaufpreis_kriterien(prop, ass, 50_000, ziel_nettorendite=0.045)
    beide = ck.max_kaufpreis_kriterien(prop, ass, 50_000, ziel_cf=0, ziel_nettorendite=0.045, ek_deckt_nebenkosten=True)
    assert beide.preis == pytest.approx(min(nur_cf.preis, nur_rendite.preis))
    assert len(beide.grenzen) == 3 and beide.bindend.startswith("Nettomietrendite")
    assert beide.ergebnis.nettorendite == pytest.approx(0.045, abs=1e-4)
    assert beide.ergebnis.cf_monat >= -1  # Cashflow-Kriterium hält beim Maximalpreis
    nk = ck.max_kaufpreis_kriterien(prop, ass, 5_000, ek_deckt_nebenkosten=True)
    assert nk.ergebnis.nebenkosten == pytest.approx(5_000, abs=1)


def test_max_kaufpreis_nicht_gleichzeitig_erreichbar_und_ohne_kriterium():
    # Miete deckt nicht einmal das Hausgeld: Rendite bei keinem Preis positiv, Cashflow aber auch nicht
    e = eingaben(renovierung=0, ist_miete=90, eigenkapital=1_000_000)
    ass = ck.rechner_annahmen(e, default_assumptions())
    prop = ck.rechner_objekt(e)
    m = ck.max_kaufpreis_kriterien(prop, ass, 1_000_000, ziel_cf=-500, ziel_nettorendite=0.01)
    assert not m.erreichbar and m.preis is None
    assert "Nettomietrendite" in m.hinweis and m.grenzen[1].status == "unerreichbar"
    e = eingaben(renovierung=0)
    ass = ck.rechner_annahmen(e, default_assumptions())
    prop = ck.rechner_objekt(e)
    leer = ck.max_kaufpreis_kriterien(prop, ass, 30_000)
    assert leer.preis is None and leer.grenzen == [] and "Kriterium" in leer.hinweis


def _karten() -> list[ck.Karte]:
    def k(i, ort, status, inv, rendite, cf, fav=False, zustand=None):
        return ck.Karte(
            i, f"O{i}", ort, "Sachsen", status, fav, zustand, False, inv, inv, 20_000, rendite, None, cf, "belegt", 60
        )

    return [
        k(1, "Leipzig", "Besichtigung", 200_000, 0.06, -50, True, "gut"),
        k(2, "Chemnitz", "Prüfung", 450_000, 0.09, 120, True, "mittel"),
        k(3, "Leipzig", "Angebot", 120_000, None, None),
        k(4, "Halle", "Neu", None, 0.07, 10),
    ]


def test_filter_schliessen_fehlende_werte_aus_und_zaehlen_sie():
    ks = _karten()
    out, ohne = ck.filtern(ks, ck.Filter(min_rendite=0.065))
    assert [k.id for k in out] == [2, 4] and ohne == {"Rendite": 1}
    out, ohne = ck.filtern(ks, ck.Filter(max_budget=300_000))
    assert [k.id for k in out] == [1, 3] and ohne == {"Budget": 1}
    out, _ = ck.filtern(ks, ck.Filter(orte=["Leipzig"], nur_favoriten=True))
    assert [k.id for k in out] == [1]
    out, _ = ck.filtern(ks, ck.Filter(zustaende=["unbekannt"]))
    assert [k.id for k in out] == [3, 4]
    out, ohne = ck.filtern(ks, ck.Filter(min_cf=0, status=["Prüfung", "Angebot"]))
    assert [k.id for k in out] == [2] and ohne == {"Cashflow": 1}
    assert ck.uebersicht(ks) == {"gespeichert": 4, "favoriten": 2, "pruefung": 2, "kauf": 1}


def test_aufgaben_fristen_unterlagen():
    heute = date(2026, 6, 1)
    tasks = [
        {"id": 1, "titel": "später", "faellig": "2026-07-01", "erledigt": 0, "name": "A"},
        {"id": 2, "titel": "überfällig", "faellig": "2026-05-20", "erledigt": 0, "name": "A"},
        {"id": 3, "titel": "ohne", "faellig": None, "erledigt": 0, "name": None},
        {"id": 4, "titel": "erledigt", "faellig": "2026-05-01", "erledigt": 1, "name": "A"},
        {"id": 5, "titel": "heute", "faellig": "2026-06-01", "erledigt": 0, "name": "B"},
    ]
    assert [e.text for e in ck.aufgaben_priorisiert(tasks, heute)] == ["überfällig", "heute", "später", "ohne"]
    akte = ck.Akte(
        schritte={
            "Besichtigung": ck.Schritt(verantwortlich="Makler", frist="2026-06-03"),
            "Neu": ck.Schritt(frist="2026-05-01"),
            "Notartermin": ck.Schritt(frist="2026-12-01"),
        }
    )
    f = ck.fristen({7: ("A", "Besichtigung", akte)}, heute)
    assert [(e.text, e.prio) for e in f] == [("Besichtigung – Makler", 2)]  # Neu erledigt, Notar > 30 Tage
    from realestate.models import Property, Unit

    etw = Property(units=[Unit(hausgeld_gesamt=200)])
    fehlt = ck.fehlende_unterlagen(etw, [{"typ": "Exposé"}, {"typ": "WEG-Protokoll"}])
    assert "Energieausweis" in fehlt and "Wirtschaftsplan" in fehlt and "Exposé" not in fehlt
    assert "Teilungserklärung" not in ck.fehlende_unterlagen(
        Property(), [], ck.Akte(objektart="Mehrfamilienhaus/Paket")
    )


def test_duplikate():
    from realestate.models import Property, Unit

    a = Property(name="A", ort="Leipzig", kaufpreis=189_000, units=[Unit(wohnflaeche=62)])
    vorhanden = [
        (1, Property(name="gleich", ort="Leipzig", kaufpreis=199_000, units=[Unit(wohnflaeche=62.5)])),
        (2, Property(name="andere", ort="Leipzig", kaufpreis=189_000, units=[Unit(wohnflaeche=90)])),
        (3, Property(name="url", url="https://x.de/expose/1?ref=2")),
    ]
    treffer = ck.moegliche_duplikate(a, vorhanden)
    assert [t[0] for t in treffer] == [1]
    b = Property(url="https://x.de/expose/1")
    assert ck.moegliche_duplikate(b, vorhanden)[0][2] == "gleicher Inseratslink"
    assert ck.moegliche_duplikate(a, vorhanden, eigene_id=1) == []


def test_bewertung_gewichtbar_und_vollstaendigkeit():
    e = eingaben()
    prop = ck.rechner_objekt(e)
    fin = analyze(prop, ck.rechner_annahmen(e, default_assumptions()))
    leer = ck.bewerten(prop, fin, ck.Akte(), None, [])
    assert [k.punkte is None for k in leer.kriterien] == [False, True, True, True]
    assert leer.vollstaendigkeit == pytest.approx(0.4)
    punkte = [("Lage", "gut"), ("Objekt & Zustand", "schlecht"), ("Mieten", "neutral"), ("Lage", "unbekannt")]
    voll = ck.bewerten(prop, fin, ck.Akte(zustand="gut"), 80, punkte)
    assert voll.vollstaendigkeit == 1.0
    assert voll.kriterien[3].punkte == pytest.approx((100 + 0 + 60) / 3)
    # Rendite/Finanzierung zählt nur in der Wirtschaftlichkeit, nicht noch einmal bei den Risiken
    doppelt = ck.bewerten(prop, fin, ck.Akte(), None, [*punkte, ("Rendite & Finanzierung", "schlecht")])
    assert doppelt.kriterien[3].punkte == voll.kriterien[3].punkte
    nur_rendite = ck.bewerten(prop, fin, ck.Akte(), None, [("Rendite & Finanzierung", "schlecht")])
    assert nur_rendite.kriterien[3].punkte is None
    nur_lage = ck.bewerten(
        prop,
        fin,
        ck.Akte(zustand="gut"),
        80,
        [("Lage", "gut")],
        gewichte={"Wirtschaftlichkeit": 0, "Lage": 1, "Zustand": 0, "Risiken": 0},
    )
    assert nur_lage.gesamt == pytest.approx(80)
    assert "Bruttorendite 4,8 %" in voll.kriterien[0].erklaerung


def test_akte_und_preisverlauf(db):
    from realestate.models import Property

    pid = db.save_property(Property(name="X"))
    akte = ck.akte_laden(db, pid)
    assert ck.preis_erfassen(akte, 100_000) and not ck.preis_erfassen(akte, 100_000)
    assert ck.preis_erfassen(akte, 95_000, notiz="gesenkt")
    akte.favorit = True
    akte.kontakte.append(ck.Kontakt(rolle="Makler", name="M"))
    ck.akte_speichern(db, pid, akte)
    neu = ck.akte_laden(db, pid)
    assert neu.favorit and [p.preis for p in neu.preise] == [100_000, 95_000] and neu.kontakte[0].name == "M"
    db.delete_property(pid)
    assert db.kv_get(f"akte:{pid}") is None


def test_beispieldaten_gekennzeichnet_und_entfernbar(db):
    assert ck.beispieldaten_laden(db) == 5
    assert ck.beispieldaten_laden(db) == 0  # keine Dubletten
    props = db.list_properties()
    assert all(p["name"].startswith(ck.BEISPIEL_PRAEFIX) for p in props)
    assert {p["status"] for p in props} <= set(prozess.KAUFPROZESS)
    assert db.tasks(offen=True)
    for pid in ck.beispieldaten_ids(db):
        assert ck.akte_laden(db, pid).beispiel
        db.delete_property(pid)
    assert db.list_properties() == [] and ck.beispieldaten_ids(db) == []


def test_karte_aus_beispiel(db):
    ck.beispieldaten_laden(db)
    ass = default_assumptions()
    p = next(p for p in db.list_properties() if "Gohlis" in p["name"])
    prop = db.load_property(p["id"])
    k = ck.karte(p["id"], p["status"], prop, analyze(prop, ass), ck.akte_laden(db, p["id"]))
    assert k.favorit and k.beispiel and k.status == "Besichtigung"
    assert k.preis_aenderung == pytest.approx(189_000 / 199_000 - 1)
    assert k.gesamtinvestition > k.kaufpreis and k.eigenkapitalbedarf is not None
    assert (date.today() + timedelta(days=1)).isoformat() in {t["faellig"] for t in db.tasks(p["id"])}


def _bew(**punkte: float | None) -> ck.Bewertung:
    g = {"Wirtschaftlichkeit": 40, "Lage": 25, "Zustand": 15, "Risiken": 20}
    kr = [ck.Kriterium(n, punkte.get(n), g[n], "") for n in g]
    return ck.Bewertung(ck.gesamt_mit(ck.Bewertung(None, 1, kr), g), 1, kr)


def test_stufen_statt_punkte():
    assert ck.stufe(None) == ck.KEINE_DATEN
    assert ck.stufe(85) == "gut"
    assert ck.stufe(70) == "gut"
    assert ck.stufe(69.9) == "mittel"
    assert ck.stufe(40) == "mittel"
    assert ck.stufe(12) == "schwach"


def test_gesamt_mit_entspricht_bewerten():
    e = eingaben()
    prop = ck.rechner_objekt(e)
    fin = analyze(prop, ck.rechner_annahmen(e, default_assumptions()))
    g = {"Wirtschaftlichkeit": 10, "Lage": 50, "Zustand": 20, "Risiken": 20}
    b = ck.bewerten(prop, fin, ck.Akte(zustand="mittel"), 55, [("Lage", "gut")], g)
    assert ck.gesamt_mit(b, g) == pytest.approx(b.gesamt)


def test_empfindlichkeit_stabil_knapp_und_kippend():
    g = {"Wirtschaftlichkeit": 40, "Lage": 25, "Zustand": 15, "Risiken": 20}
    # A in allem deutlich besser → stabil, nicht knapp
    stabil = ck.empfindlichkeit(
        {
            "A": _bew(Wirtschaftlichkeit=90, Lage=80, Zustand=80, Risiken=80),
            "B": _bew(Wirtschaftlichkeit=30, Lage=30, Zustand=30, Risiken=30),
        },
        g,
    )
    assert stabil.stabil and not stabil.knapp
    # A stark bei Wirtschaftlichkeit, B stark bei Lage, fast gleich → kippt bei Gewichtsverschiebung
    kipp = ck.empfindlichkeit(
        {
            "A": _bew(Wirtschaftlichkeit=82, Lage=20, Zustand=50, Risiken=50),
            "B": _bew(Wirtschaftlichkeit=50, Lage=70, Zustand=50, Risiken=50),
        },
        g,
    )
    assert not kipp.stabil
    assert kipp.knapp and kipp.knapp[0][:2] == ("A", "B")
    assert any("Lage +10: B läge vorn statt A" in t for t in kipp.kippt)
    # Objekte ohne Gesamtwert stören nicht
    assert ck.empfindlichkeit({"leer": _bew()}, g).stabil


def test_kurzname_ohne_beispiel_praefix():
    assert ck.kurzname(ck.BEISPIEL_PRAEFIX + "ETW Leipzig") == "ETW Leipzig"
    assert ck.kurzname("ETW Leipzig") == "ETW Leipzig"


def test_unterlagen_matrix_fehlt_vorhanden_nicht_noetig():
    spalten, zeilen = ck.unterlagen_matrix(
        [
            ("A", ["Exposé", "Mietvertrag", "WEG-Protokoll"], ["WEG-Protokoll"]),
            ("B", ["Exposé", "Mietvertrag"], ["Exposé", "Mietvertrag"]),
        ]
    )
    assert spalten == ["Exposé", "Mietvertrag", "WEG-Protokoll"]
    assert zeilen["A"] == {"Exposé": "✓", "Mietvertrag": "✓", "WEG-Protokoll": "✗"}
    assert zeilen["B"]["WEG-Protokoll"] == ""  # für B nicht verlangt


def test_bestwerte_je_richtung_und_ohne_scheinmarkierung():
    beste = ck.bestwerte(
        {
            "Bruttorendite": {"A": 0.05, "B": 0.07, "C": None},  # größer ist besser, fehlend zählt nicht
            "Kaufpreis": {"A": 200_000, "B": 150_000, "C": 150_000},  # kleiner ist besser, Gleichstand → beide
            "DSCR": {"A": 1.1, "B": 1.1},  # alle gleich → keine Markierung
            "Faktor": {"A": 20.0, "B": None},  # nur ein bekannter Wert → keine Markierung
            "Ort": {"A": 1.0, "B": 2.0},  # keine Richtung bekannt → keine Markierung
        }
    )
    assert beste == {"Bruttorendite": {"B"}, "Kaufpreis": {"B", "C"}}


def test_sicheres_duplikat_nur_bei_eindeutigem_treffer():
    """Regression: Importe legten dasselbe Objekt doppelt an, wenn nur Link oder Adresse übereinstimmten."""
    from realestate.models import Property, Unit

    vorhanden = [
        (1, Property(name="Haus A WE 1", adresse="Musterweg 1", plz="01001", units=[Unit(wohnflaeche=60)])),
        (2, Property(name="Inserat", url="https://x.de/expose/7?ref=a", listing_id="x:7")),
    ]
    gleiche_we = Property(adresse="Musterweg 1", plz="01001", units=[Unit(wohnflaeche=61)])
    assert ck.sicheres_duplikat(gleiche_we, vorhanden)[0] == 1
    # andere Wohnung im selben Haus (Paket): nur Hinweis, kein Zusammenführen
    andere_we = Property(adresse="Musterweg 1", plz="01001", units=[Unit(wohnflaeche=90)])
    assert ck.sicheres_duplikat(andere_we, vorhanden) is None
    assert ck.moegliche_duplikate(andere_we, vorhanden)[0][2] == "gleiche Adresse"
    assert ck.sicheres_duplikat(Property(url="https://x.de/expose/7"), vorhanden)[0] == 2
    assert ck.sicheres_duplikat(Property(listing_id="x:7"), vorhanden)[2] == "gleiche Inserats-ID"
    assert ck.sicheres_duplikat(gleiche_we, vorhanden, eigene_id=1) is None
    assert ck.sicheres_duplikat(Property(ort="Leipzig"), vorhanden) is None
