"""Bundesland aus der Postleitzahl ableiten (Näherung, ohne Netz) – Roadmap Einlese-Lücken.

PLZ-Gebiete folgen nicht exakt den Landesgrenzen. Deshalb gilt das Ergebnis immer als **angenommen** und muss
geprüft werden. Leitregionen, die sich zu großen Teilen auf mehrere Länder verteilen (z. B. 21, 57), liefern
bewusst kein Ergebnis statt eines geratenen. Dreistellige Ausnahmen gehen vor.
"""

from __future__ import annotations

BW, BY, BE, BB, HB, HH, HE, MV, NI, NW, RP, SL, SN, ST, SH, TH = (
    "Baden-Württemberg",
    "Bayern",
    "Berlin",
    "Brandenburg",
    "Bremen",
    "Hamburg",
    "Hessen",
    "Mecklenburg-Vorpommern",
    "Niedersachsen",
    "Nordrhein-Westfalen",
    "Rheinland-Pfalz",
    "Saarland",
    "Sachsen",
    "Sachsen-Anhalt",
    "Schleswig-Holstein",
    "Thüringen",
)

# Leitregion (erste zwei Ziffern) → überwiegendes Bundesland; fehlende = uneindeutig oder nicht vergeben
LEITREGION: dict[str, str] = {
    "01": SN, "02": SN, "03": BB, "04": SN, "06": ST, "07": TH, "08": SN, "09": SN,
    "10": BE, "12": BE, "13": BE, "14": BB, "15": BB, "16": BB, "17": MV, "18": MV, "19": MV,
    "20": HH, "22": HH, "23": SH, "24": SH, "25": SH, "26": NI, "27": NI, "29": NI,
    "30": NI, "31": NI, "32": NW, "33": NW, "34": HE, "35": HE, "36": HE, "37": NI, "38": NI, "39": ST,
    "40": NW, "41": NW, "42": NW, "44": NW, "45": NW, "46": NW, "47": NW, "48": NW, "49": NI,
    "50": NW, "51": NW, "52": NW, "53": NW, "54": RP, "55": RP, "56": RP, "58": NW, "59": NW,
    "60": HE, "61": HE, "63": HE, "64": HE, "65": HE, "66": SL, "67": RP, "68": BW, "69": BW,
    "70": BW, "71": BW, "72": BW, "73": BW, "74": BW, "75": BW, "76": BW, "77": BW, "78": BW, "79": BW,
    "80": BY, "81": BY, "82": BY, "83": BY, "84": BY, "85": BY, "86": BY, "87": BY, "88": BW, "89": BW,
    "90": BY, "91": BY, "92": BY, "93": BY, "94": BY, "95": BY, "96": BY, "97": BY, "98": TH, "99": TH,
}  # fmt: skip

# Bekannte größere Abweichungen innerhalb einer Leitregion (erste drei Ziffern)
AUSNAHMEN: dict[str, str] = {
    "281": HB, "282": HB, "283": HB, "287": HB, "275": HB,  # Bremen, Bremerhaven
    "637": BY, "638": BY, "639": BY,  # Aschaffenburg/Miltenberg
    "668": RP, "669": RP,  # Pirmasens, Zweibrücken
    "767": RP, "768": RP,  # Südpfalz (Landau, Germersheim)
    "892": BY,  # Neu-Ulm
    "881": BY,  # Lindau
    "364": TH,  # Bad Salzungen
    "388": ST,  # Halberstadt, Wernigerode
    "195": BB,  # Prignitz
    "228": SH, "229": SH,  # Norderstedt, Ahrensburg
}  # fmt: skip


def bundesland_aus_plz(plz: str | None) -> str | None:
    """Überwiegendes Bundesland zur PLZ oder ``None`` (unbekannt/uneindeutig). Immer als Annahme behandeln."""
    if not plz or len(plz) != 5 or not plz.isdigit():
        return None
    return AUSNAHMEN.get(plz[:3]) or LEITREGION.get(plz[:2])
