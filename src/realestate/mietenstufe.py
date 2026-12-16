"""Wohngeld-Mietenstufe der Gemeinde (amtlich, Anlage zur Wohngeldverordnung).

Die Mietenstufe (I–VII) zeigt, wie weit das Mietniveau einer Gemeinde vom Bundesdurchschnitt abweicht (§ 12 Abs. 5
WoGG). Festgestellt wird sie vom Statistischen Bundesamt aus der Wohngeldstatistik: Gemeinden ab 10 000 Einwohnern
einzeln, kleinere Gemeinden über ihren Kreis (§ 12 Abs. 3 WoGG). Die Tabelle liegt als ``data/mietenstufen_wogv.json``
bei; sie ist ein amtliches Werk (§ 5 UrhG) und wird mit ``tabelle_aus_anlage`` aus der Anlage zur WoGV erzeugt.

Regeln:

- **Nur zuordnen, was eindeutig passt.** Erst die Gemeinde, dann der Kreis; sonst kein Ergebnis – nie raten.
- **Nur Anhaltspunkt.** Die Stufe beruht auf Mieten von Wohngeldhaushalten (Bestandsmieten) mit älterem Datenstand
  und ersetzt weder Mietspiegel noch Angebotsmieten. Sie fließt nicht in die Rendite ein.
"""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .config import load_defaults
from .pfade import programmordner

DATEINAME = "mietenstufen_wogv.json"
ROEMISCH = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7}

# Zusätze, die in der Anlage am Gemeindenamen hängen („Leipzig, Stadt“, „Aachen, Stadt“, „Wiesbaden, Landeshauptstadt“)
_ZUSATZ = re.compile(r",\s*[^,]*(stadt|gemeinde|kurort|markt|flecken)\b.*$", re.IGNORECASE)
# Vorsätze bei Kreisnamen aus OpenStreetMap („Landkreis Zwickau“, „Kreis Gütersloh“)
_KREIS_VORSATZ = re.compile(r"^(landkreis|kreis|regionalverband|städteregion|region)\s+", re.IGNORECASE)


@dataclass
class Mietenstufe:
    stufe: int
    roemisch: str
    ebene: str  # "Gemeinde" oder "Kreis"
    name: str  # Eintrag in der Anlage
    niveau: str  # Abweichung vom Bundesdurchschnitt laut § 12 Abs. 5 WoGG
    gueltig_ab: str
    quelle: str


def cfg() -> dict:
    return load_defaults().get("mietenstufen", {})


def _norm(name: str) -> str:
    n = _ZUSATZ.sub("", name.strip())
    n = _KREIS_VORSATZ.sub("", n)
    return re.sub(r"\s+", " ", n.replace("–", "-")).strip().casefold()


class MietenstufeFehler(RuntimeError):
    """Tabelle fehlt oder ist unlesbar – wird in der Oberfläche als Hinweis gezeigt, nie als Absturz."""


def datei() -> Path:
    """Ort der Tabelle: im Programmordner – im Windows-Programm der Entpack-Ordner (``_internal``), nicht neben der exe."""
    return programmordner() / "data" / DATEINAME


@lru_cache(maxsize=1)
def tabelle() -> dict:
    pfad = datei()
    try:
        return json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise MietenstufeFehler(
            f"Tabelle der Mietenstufen nicht lesbar ({pfad.name}): {exc.__class__.__name__}"
        ) from exc


def ermitteln(gemeinde: str | None, kreis: str | None, bundesland: str | None) -> Mietenstufe | None:
    """Mietenstufe für eine Gemeinde: eigener Eintrag (ab 10 000 Einwohnern), sonst der Kreis. None = nicht eindeutig."""
    t = tabelle()
    land = t["laender"].get(bundesland or "")
    if not land:
        return None
    for ebene, schluessel, name in (("Gemeinde", "gemeinden", gemeinde), ("Kreis", "kreise", kreis)):
        if not name:
            continue
        treffer = [(k, v) for k, v in land[schluessel].items() if _norm(k) == _norm(name)]
        if len(treffer) == 1:
            k, v = treffer[0]
            return Mietenstufe(
                stufe=v,
                roemisch=next(r for r, z in ROEMISCH.items() if z == v),
                ebene=ebene,
                name=k,
                niveau=cfg().get("niveau", {}).get(str(v), ""),
                gueltig_ab=t["gueltig_ab"],
                quelle=t["quelle"],
            )
    return None


def laender_der_gemeinde(ort: str | None) -> set[str]:
    """Bundesländer, in denen eine Gemeinde dieses Namens in der WoGV-Anlage steht (ab 10 000 Einwohnern).

    Ortsteile („Chemnitz-Kaßberg“, „Leipzig / Gohlis“) werden auf den Gemeindenamen gekürzt. Leer = nicht gefunden."""
    if not ort:
        return set()
    try:
        t = tabelle()
    except MietenstufeFehler:
        return set()
    kandidaten = {_norm(ort), _norm(re.split(r"\s*[/,(]\s*|\s+-\s+|-(?=[A-ZÄÖÜ])", ort.strip())[0])}
    return {
        land for land, daten in t["laender"].items() if any(_norm(g) in kandidaten for g in daten.get("gemeinden", {}))
    }


def tabelle_aus_anlage(seite: str) -> dict[str, dict[str, dict[str, int]]]:
    """Liest die HTML-Seite der Anlage (gesetze-im-internet.de/wogv/anlage.html) in {Land: {gemeinden, kreise}}.

    „Land: <Name>“ (Überschrift) beginnt ein Land, die Tabellenzeile „Gemeinde | Mietenstufe“ bzw. „Kreis | Mietenstufe“ einen
    Abschnitt, danach folgen Zeilen „Name | Stufe“. Formatierung innerhalb einer Zelle (z. B. Kursivdruck) wird
    entfernt. Seiteninhalt ist untrusted data: übernommen werden nur Zeilen mit gültiger römischer Stufe."""
    laender: dict[str, dict[str, dict[str, int]]] = {}
    land: str | None = None
    ziel: str | None = None

    def text(x: str) -> str:
        return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", x)).replace("\xa0", " ")).strip()

    # Länderüberschrift („Land: <Name>“ in einem div) und Tabellenzeilen in Dokumentreihenfolge
    muster = re.compile(r"<div[^>]*>\s*(?:<[^>]+>)*\s*Land:(.*?)</div>|<tr[^>]*>(.*?)</tr>", re.S | re.I)
    for m in muster.finditer(seite):
        if m.group(1) is not None:
            land, ziel = text(m.group(1)), None
            laender[land] = {"gemeinden": {}, "kreise": {}}
            continue
        zellen = [text(z) for z in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", m.group(2), flags=re.S | re.I)]
        zellen = [z for z in zellen if z]
        if not zellen:
            continue
        if zellen[0].startswith("Gemeinsame Mietenstufe"):
            land, ziel = None, None
        elif zellen in (["Gemeinde", "Mietenstufe"], ["Kreis", "Mietenstufe"]):
            ziel = "gemeinden" if zellen[0] == "Gemeinde" else "kreise"
        elif land and ziel and len(zellen) == 2 and zellen[1] in ROEMISCH:
            laender[land][ziel][zellen[0]] = ROEMISCH[zellen[1]]
    return laender
