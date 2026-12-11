"""Regionaldatenbank Deutschland (regionalstatistik.de): amtliche Jahreswerte je Kreis mit eigenem Konto.

Genutzt werden Tabellen aus ``config/defaults.json → marktdaten.genesis_tabellen`` (Code, Wertmerkmal, Ebene),
z. B. Arbeitslosenquote, Wohnungsbestand und fertiggestellte Wohnungen. Der Zugang (kostenloses Konto oder Token)
bleibt auf dem Rechner des Nutzers (Umgebungsvariablen oder Sitzung) und wird nur an regionalstatistik.de gesendet.

Daten: © Statistische Ämter des Bundes und der Länder, Datenlizenz Deutschland – Namensnennung – 2.0.
Übertragen wird nur der Kreisschlüssel (erste fünf Stellen des Gemeindeschlüssels) – keine persönlichen Daten.
"""

from __future__ import annotations

import csv
import re
from collections.abc import Callable
from datetime import date

QUELLE = "Regionaldatenbank Deutschland (© Statistische Ämter des Bundes und der Länder, dl-de/by-2-0)"
FEHLWERTE = {"", "-", ".", "...", "x", "/", "–"}
JAHRE_ZURUECK = 8  # so viele Jahre werden je Tabelle abgerufen
NEUBAU_JAHRE = 3  # Neubauquote = Ø Fertigstellungen der letzten drei Jahre / Wohnungsbestand


class FormatFehler(ValueError):
    """Antwort von regionalstatistik.de hat nicht das erwartete Format (Kopfzeile wird mitgemeldet)."""


def schluessel(ags: str, ebene: str) -> str:
    """Regionalschlüssel für die Ebene: Kreis = erste fünf Stellen, Gemeinde = acht Stellen."""
    ags = re.sub(r"\D", "", ags or "")
    return ags[:5] if ebene.upper() == "KREISE" else ags


def _zahl(text: str | None) -> float | None:
    t = (text or "").strip()
    if t in FEHLWERTE:
        return None
    t = t.replace(" ", "")
    if "," in t:  # deutsches Format 1.234,5
        t = t.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", t):  # Tausenderpunkte ohne Komma (Abruf mit language=de)
        t = t.replace(".", "")
    try:
        return float(t)
    except ValueError:
        return None


def _jahr(text: str | None) -> str | None:
    m = re.search(r"(\d{4})\s*$", (text or "").strip())
    return m.group(1) if m else None


def reihe_aus_ffcsv(text: str, merkmal: str, regionalschluessel: str | None = None) -> dict[str, float]:
    """Liest die Jahreswerte eines Wertmerkmals aus der Flatfile-CSV (``format=ffcsv``).

    Unterstützt Wertspalten der Form ``ERWP10__Arbeitslosenquote…__Prozent`` (breit) und das lange Format mit einer
    Spalte für den Merkmalscode und einer Wertspalte. Zeilen mit Untergliederungen (z. B. Geschlecht) werden nur
    genommen, wenn sie eindeutig sind oder als „Insgesamt“ gekennzeichnet; sonst wird nicht geraten.
    """
    try:
        # splitlines: auch Zeilenenden nur mit „\r“ (sonst csv.Error „new-line character seen in unquoted field“)
        zeilen = list(csv.reader(text.lstrip("﻿").splitlines(), delimiter=";"))
    except csv.Error as exc:
        raise FormatFehler(f"CSV nicht lesbar: {exc}") from exc
    if not zeilen or len(zeilen[0]) < 2:
        raise FormatFehler("leere Antwort")
    kopf = [k.strip() for k in zeilen[0]]
    low = [k.lower() for k in kopf]
    code = merkmal.upper()
    zeit_i = next((i for i, k in enumerate(low) if k in ("zeit", "time")), None)
    if zeit_i is None:
        zeit_i = next((i for i, k in enumerate(low) if k in ("zeit_label", "time_label", "zeit_code")), None)
    wert_i = next(
        (i for i, k in enumerate(kopf) if k.upper() == code or k.upper().startswith(code + "_")),
        None,
    )
    lang_i = None
    if wert_i is None:
        wert_i = next((i for i, k in enumerate(low) if k in ("wert", "value")), None)
        if wert_i is not None:
            lang_i = -1  # Merkmalscode steht in irgendeiner Zelle der Zeile
    if zeit_i is None or wert_i is None:
        raise FormatFehler(f"Spalte für Zeit oder {merkmal} nicht gefunden – Kopfzeile: {';'.join(kopf)[:300]}")

    # Merkmalsspalten: n_Merkmal_Code / n_Auspraegung_Code / n_Auspraegung_Label (bzw. englisch)
    gruppen: list[tuple[int, int | None, int | None]] = []
    for i, k in enumerate(low):
        m = re.fullmatch(r"(\d+)_(merkmal|variable)_code", k)
        if m:
            n = m.group(1)
            ac = next(
                (j for j, kk in enumerate(low) if kk in (f"{n}_auspraegung_code", f"{n}_variable_attribute_code")), None
            )
            al = next(
                (j for j, kk in enumerate(low) if kk in (f"{n}_auspraegung_label", f"{n}_variable_attribute_label")),
                None,
            )
            gruppen.append((i, ac, al))

    werte: dict[str, list[tuple[bool, float]]] = {}
    for z in zeilen[1:]:
        if len(z) <= max(zeit_i, wert_i):
            continue
        if lang_i is not None and code not in (c.strip().upper() for c in z):
            continue
        region_ok, insgesamt = regionalschluessel is None, True
        for mi, ac, al in gruppen:
            mcode = z[mi].strip().upper() if mi < len(z) else ""
            acode = z[ac].strip() if ac is not None and ac < len(z) else ""
            alabel = z[al].strip().lower() if al is not None and al < len(z) else ""
            if mcode in ("KREISE", "GEMEIN", "DLAND", "REGBEZ", "DINSG"):
                if regionalschluessel is not None and acode == regionalschluessel:
                    region_ok = True
            elif acode and "insgesamt" not in alabel:
                insgesamt = False
        if not gruppen:
            region_ok = True
        jahr, wert = _jahr(z[zeit_i]), _zahl(z[wert_i])
        if region_ok and jahr and wert is not None:
            werte.setdefault(jahr, []).append((insgesamt, wert))

    reihe: dict[str, float] = {}
    for jahr, liste in werte.items():
        verschieden = {w for _, w in liste}
        if len(verschieden) == 1:
            reihe[jahr] = liste[0][1]
            continue
        gesamt = {w for ins, w in liste if ins}
        if len(gesamt) == 1:
            reihe[jahr] = gesamt.pop()
        else:
            raise FormatFehler(f"{merkmal} {jahr}: mehrere Werte ohne eindeutige Summe ({len(liste)} Zeilen)")
    return dict(sorted(reihe.items()))


def abrufen(
    zugang: tuple[str, str] | str,
    name: str,
    spec: dict,
    ags: str,
    get: Callable[..., str] | None = None,
    heute: date | None = None,
) -> dict:
    """Ruft eine konfigurierte Tabelle ab und liefert die Zeitreihe mit Quelle, Ebene und letztem Wert."""
    from .marktdaten import genesis_wert

    ebene = spec.get("ebene", "KREISE")
    key = schluessel(ags, ebene)
    jahr = (heute or date.today()).year
    if get is None:
        roh = genesis_wert(
            zugang,
            spec["tabelle"],
            key,
            spec.get("quelle", "regionalstatistik"),
            regionalvariable=ebene,
            startjahr=jahr - JAHRE_ZURUECK,
        )["csv"]
    else:
        roh = get(spec["tabelle"], key, ebene)
    reihe = reihe_aus_ffcsv(roh, spec["merkmal"], key)
    if not reihe:
        raise FormatFehler(f"keine Werte für {spec['merkmal']} im Kreis {key}")
    letztes = max(reihe)
    return {
        "name": name,
        "bezeichnung": spec.get("bezeichnung", name),
        "tabelle": spec["tabelle"],
        "merkmal": spec["merkmal"],
        "einheit": spec.get("einheit", ""),
        "ebene": ebene,
        "schluessel": key,
        "reihe": reihe,
        "jahr": letztes,
        "wert": reihe[letztes],
        "quelle": f"{QUELLE}, Tabelle {spec['tabelle']}",
    }


def wert(genesis: dict | None, name: str) -> dict | None:
    """Eintrag ``name`` aus ``Abgleich.genesis`` (nur neue Form mit Zeitreihe; alte Roh-CSV wird ignoriert)."""
    e = (genesis or {}).get(name)
    return e if isinstance(e, dict) and e.get("reihe") else None


def neubauquote(genesis: dict | None) -> dict | None:
    """Fertiggestellte Wohnungen pro Jahr (Ø der letzten drei Jahre) in % des Wohnungsbestands im Kreis."""
    f, b = wert(genesis, "fertigstellungen"), wert(genesis, "wohnungsbestand")
    if not f or not b:
        return None
    jahre = sorted(f["reihe"])[-NEUBAU_JAHRE:]
    bestand_jahr = max((j for j in b["reihe"] if j <= jahre[-1]), default=None) or max(b["reihe"])
    bestand = b["reihe"][bestand_jahr]
    if not bestand:
        return None
    mittel = sum(f["reihe"][j] for j in jahre) / len(jahre)
    return {
        "quote": mittel / bestand * 100,
        "fertig_je_jahr": mittel,
        "bestand": bestand,
        "jahre": f"{jahre[0]}–{jahre[-1]}" if len(jahre) > 1 else jahre[0],
        "bestand_jahr": bestand_jahr,
        "schluessel": f["schluessel"],
        "quelle": QUELLE,
    }


def zugang_pruefen(zugang: tuple[str, str] | str, post: Callable[..., object] | None = None) -> tuple[bool, str]:
    """Anmeldung testen (``helloworld/logincheck``); liefert (ok, Meldung). Zugangsdaten werden nicht gespeichert."""
    from .marktdaten import GENESIS, USER_AGENT

    nutzer, passwort = (zugang, "") if isinstance(zugang, str) else zugang
    if post is None:
        import requests

        post = requests.post
    r = post(
        f"{GENESIS['regionalstatistik']}/helloworld/logincheck",
        headers={"User-Agent": USER_AGENT, "username": nutzer, "password": passwort},
        data={"language": "de"},
        timeout=30,
    )
    try:
        d = r.json()  # type: ignore[attr-defined]
    except ValueError:
        return False, f"unerwartete Antwort (HTTP {getattr(r, 'status_code', '?')})"
    meldung = str(d.get("Status") or d.get("Content") or d)
    ok = "erfolgreich" in meldung.lower()
    return ok, meldung[:200]
