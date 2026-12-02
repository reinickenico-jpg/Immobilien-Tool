"""Erzeugt data/examples.json aus den historischen Vergleichsdaten der Spezifikation.

Historische Daten – NICHT erneut verifiziert. Mietart meist unbestätigt (-> 'unklar').
Gesamtmieten werden gleichmäßig auf Einheiten verteilt (Platzhalter, als Notiz markiert).
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from realestate.models import Property, RentType, Unit  # noqa: E402

H = "Historische Vergleichsdaten (nicht erneut verifiziert)"

# name, ort, bundesland, KP, Miete (None=unbekannt), WE, wfl, provision(dict), extra(dict), unit_overrides
DATA = [
    (
        "Bockau",
        "Bockau",
        "Sachsen",
        79000,
        510,
        2,
        118,
        {"provision_quote": 0.0357},
        {"beschreibung": "Kaltmiete zu bestätigen; 118 vs. 137,64 m² widersprüchlich; Lage-Score hist. 50"},
        {"hausgeld_gesamt": 379.80 / 2, "weg_zufuehrung": 43.85 / 2},
    ),
    (
        "Großkugel",
        "Großkugel",
        "Sachsen-Anhalt",
        141000,
        822,
        2,
        None,
        {"provision_fest": 5033},
        {},
        {
            "hausgeld_gesamt": 640.22 / 2,
            "hausgeld_nicht_umlagefaehig": (97.75 + 96.32) / 2,
            "weg_zufuehrung": 96.32 / 2,
        },
    ),
    (
        "Großkugel Galerie",
        "Großkugel",
        "Sachsen-Anhalt",
        118000,
        666,
        2,
        None,
        {"provision_fest": 4462},
        {},
        {
            "hausgeld_gesamt": 528.20 / 2,
            "hausgeld_nicht_umlagefaehig": (93.60 + 86.90) / 2,
            "weg_zufuehrung": 86.90 / 2,
        },
    ),
    ("Chemnitz Gablenz", "Chemnitz Gablenz", "Sachsen", 500000, 2773.02, 8, 420, {"provision_quote": 0.0714}, {}, {}),
    (
        "Losheim-Wahlen",
        "Losheim-Wahlen",
        "Saarland",
        299000,
        1570,
        3,
        None,
        {"provision_quote": 0.0357},
        {"beschreibung": "Mietart unbestätigt"},
        {},
    ),
    (
        "Marburg",
        "Marburg",
        "Hessen",
        330000,
        1720,
        3,
        109,
        {"provisionsfrei": True},
        {"beschreibung": "109 m² plus angemieteter Hobbyraum"},
        {"hausgeld_gesamt": 1110 / 3},
    ),
    (
        "Magdeburg Hasselbachplatz",
        "Magdeburg Hasselbachplatz",
        "Sachsen-Anhalt",
        399000,
        2000,
        6,
        260,
        {"provision_quote": 0.0655},
        {},
        {"hausgeld_gesamt": 1501 / 6, "soll_miete": 2470 / 6},
    ),
    ("Erfurt Roststraße", "Erfurt", "Thüringen", 238800, 1061.30, 3, 161, {"provision_quote": 0.0476}, {}, {}),
    (
        "Magdeburg Stadtfeld",
        "Magdeburg Stadtfeld",
        "Sachsen-Anhalt",
        560000,
        2044,
        5,
        None,
        {"provisionsfrei": True},
        {"beschreibung": "4 von 5 vermietet, SOLL 2.495"},
        {"soll_miete": 2495 / 5},
    ),
    (
        "Pulheim Brauweiler",
        "Pulheim Brauweiler",
        "Nordrhein-Westfalen",
        1280000,
        4011,
        8,
        542,
        {"provision_quote": 0.0357},
        {"erbbaurecht": None, "beschreibung": "Erbbaurecht prüfen"},
        {},
    ),
    (
        "Leipzig Gohlis-Süd",
        "Leipzig Gohlis-Süd",
        "Sachsen",
        320000,
        929,
        2,
        126.46,
        {"provision_quote": 0.0357},
        {"denkmal": True},
        {},
    ),
    (
        "Hof",
        "Hof",
        "Bayern",
        270000,
        None,
        3,
        98,
        {"provision_quote": 0.0357, "provision_mindestbetrag": 3570},
        {
            "maengel": ["Elektrikproblem"],
            "beschreibung": "2 von 3 vermietet; Miete unbekannt; 980 € nur hypothetisches Vollvermietungsszenario",
        },
        {},
    ),
    ("Halle Wörmlitz", "Halle Wörmlitz", "Sachsen-Anhalt", 152000, 844, 2, None, {"provision_quote": 0.0357}, {}, {}),
    (
        "Schorfheide Lichterfelde",
        "Schorfheide Lichterfelde",
        "Brandenburg",
        449860,
        1235.30,
        4,
        None,
        {"provisionsfrei": True},
        {},
        {},
    ),
    ("Chemnitz kleines Paket", "Chemnitz", "Sachsen", 166000, 924, 2, None, {"provision_quote": 0.0357}, {}, {}),
    (
        "Altenmarkt an der Alz",
        "Altenmarkt an der Alz",
        "Bayern",
        279000,
        1110,
        2,
        None,
        {},
        {
            "rechtliche_einheiten": None,
            "beschreibung": "Rechtlich evtl. nur eine Einheit – prüfen; Provision unbekannt",
        },
        {},
    ),
    (
        "Ilmenau",
        "Ilmenau",
        "Thüringen",
        250000,
        1080,
        2,
        None,
        {},
        {"beschreibung": "Mietart und Provision unbestätigt"},
        {},
    ),
]

out = []
for name, ort, bl, kp, miete, n, wfl, prov, extra, uo in DATA:
    units = []
    for i in range(n):
        u = dict(
            bezeichnung=f"WE {i + 1}",
            mietart=RentType.UNKLAR,
            notiz="Gesamtmiete gleichmäßig verteilt (Platzhalter)" if miete is not None and n > 1 else None,
        )
        if name == "Hof":
            u["vermietet"] = i < 2
        elif name == "Magdeburg Stadtfeld":
            u["vermietet"] = i < 4
            if i < 4:
                u["ist_miete"] = miete / 4
        else:
            u["vermietet"] = True if miete is not None else None
            if miete is not None:
                u["ist_miete"] = miete / n
        u.update({k: v for k, v in uo.items()})
        units.append(Unit(**u))
    p = Property(
        name=name,
        ort=ort,
        bundesland=bl,
        kaufpreis=kp,
        angegebene_wohnflaeche_gesamt=wfl,
        angegebene_miete_gesamt=miete,
        units=units,
        **prov,
        **{k: v for k, v in extra.items() if k != "beschreibung"},
    )
    p.beschreibung = (H + ". " + extra.get("beschreibung", "")).strip()
    out.append(json.loads(p.model_dump_json()))

target = Path(__file__).resolve().parents[1] / "data" / "examples.json"
target.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"{len(out)} Beispiele -> {target}")
