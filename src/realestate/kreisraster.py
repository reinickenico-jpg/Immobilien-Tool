"""Kreisraster aus einem vom Nutzer bereitgestellten PDF (Sekundärquelle) – Bevölkerungsprognose 2045 je Kreis.

Hintergrund: Die amtliche Quelle ist die **BBSR-Raumordnungsprognose 2045** (Kreisdaten). Das BBSR stellt dazu auf
seiner Website bisher nur PDF-Karten und eine interaktive Anwendung bereit, keine Tabelle zum Herunterladen
(geprüft am 07.12.2026). Bis eine direkte, dauerhaft abrufbare Quelle eingebunden ist, kann der Nutzer ein Begleit-PDF
mit einer Kreistabelle importieren (z. B. immocation „Wo 2045 noch jemand wohnt“, Anhang „Alle 400 Kreise“).

Regeln:

- **Sekundärquelle, deutlich gekennzeichnet.** Jede Anzeige nennt PDF, Stand und die Primärquelle und weist darauf hin,
  dass die direkte Quelle besser wäre.
- **Nur lokal.** Das PDF und die ausgelesene Tabelle bleiben in der lokalen Datenbank des Nutzers (Urheberrecht des
  Herausgebers) und kommen nie ins Repository.
- **Untrusted data.** Aus dem PDF werden nur Tabellenzeilen mit festem Muster gelesen; sonstiger Text wird ignoriert.
- **Kein Raten.** Der Kreis eines Objekts wird nur vorgeschlagen; in die Standortbewertung geht er erst ein, wenn der
  Nutzer ihn bestätigt hat. In die Bewertung fließt nur die Bevölkerungsprognose (BBSR); die Kaufpreis-Noten des
  PDFs beruhen auf kommerziellen Angebotsdaten und werden nur angezeigt.
"""

from __future__ import annotations

import io
import re
from dataclasses import asdict, dataclass, field
from datetime import date

from .config import load_defaults

NOTEN = ("A", "B", "C", "D")
ABSCHNITT = "Anhang · Alle 400 Kreise"
_ZAHL = r"\d+,\d"
ZEILE = re.compile(
    rf"^(?P<name>\S.*?) (?P<zn>[ABCD]) (?P<pct>[+\-−±]?{_ZAHL}) % (?P<pn>[ABCD]) (?P<jm>{_ZAHL}) (?P<br>{_ZAHL}) %$"
)
KOPF = re.compile(r"^(?P<bl>[A-ZÄÖÜ][^\d]+?) (?P<n>\d+) Kreise · \d+ Top-Liste$")
STAND = re.compile(r"Stand (\d{2})\.(\d{2})\.(\d{4})")
GEKUERZT = "…"
STADT = " (Stadt)"


class FormatFehler(ValueError):
    """Das PDF enthält keine (vollständige) Kreistabelle im erwarteten Format."""


@dataclass(frozen=True)
class KreisWert:
    bundesland: str
    name: str  # wie im PDF, ggf. mit „…“ gekürzt
    zukunft_note: str  # A–D
    bevoelkerung_2045: float  # Anteil, z. B. 0.061 = +6,1 % gegenüber 2022 (BBSR)
    preis_note: str  # A–D (Angebotsdaten, nur Anzeige)
    jahresmieten: float  # Angebots-Kaufpreis / Jahres-Angebotsmiete (Kreisdurchschnitt)
    brutto: float  # Anteil, Bruttomietrendite vor Kosten (Kreisdurchschnitt)

    @property
    def schluessel(self) -> str:
        return f"{self.bundesland}|{self.name}"

    @property
    def gekuerzt(self) -> bool:
        return self.name.endswith(GEKUERZT)


@dataclass
class KreisRaster:
    werte: list[KreisWert]
    stand: str | None  # Stand des PDFs (ISO-Datum), falls angegeben
    titel: str  # Titel des PDFs
    dateiname: str
    importiert: str = field(default_factory=lambda: date.today().isoformat())

    def als_dict(self) -> dict:
        return {**asdict(self), "werte": [asdict(w) for w in self.werte]}

    @classmethod
    def aus_dict(cls, d: dict | None) -> KreisRaster | None:
        if not d or not d.get("werte"):
            return None
        return cls(
            [KreisWert(**w) for w in d["werte"]],
            d.get("stand"),
            d.get("titel", ""),
            d.get("dateiname", ""),
            d.get("importiert", ""),
        )

    def bundeslaender(self) -> list[str]:
        return list(dict.fromkeys(w.bundesland for w in self.werte))

    def kreise(self, bundesland: str | None = None) -> list[KreisWert]:
        return [w for w in self.werte if bundesland is None or w.bundesland == bundesland]

    def finden(self, schluessel: str | None) -> KreisWert | None:
        return next((w for w in self.werte if w.schluessel == schluessel), None)


def _cfg() -> dict:
    return load_defaults().get("kreisraster", {})


def _zahl(text: str) -> float:
    t = text.replace("−", "-").replace("±", "").replace(",", ".")
    return float(t)


def aus_text(text: str, titel: str = "", dateiname: str = "") -> KreisRaster:
    """Liest die Kreistabelle aus dem Text des PDFs. Wirft ``FormatFehler``, wenn sie fehlt oder unvollständig ist."""
    start = text.find(ABSCHNITT)
    if start < 0:
        raise FormatFehler(f"Abschnitt „{ABSCHNITT}“ nicht gefunden – ist das das richtige PDF?")
    bundesland: str | None = None
    erwartet: dict[str, int] = {}
    werte: list[KreisWert] = []
    for zeile in text[start:].splitlines():
        zeile = zeile.strip()
        if m := KOPF.match(zeile):
            bundesland = m["bl"].strip()
            erwartet[bundesland] = int(m["n"])
            continue
        if bundesland and (m := ZEILE.match(zeile)):
            werte.append(
                KreisWert(
                    bundesland,
                    m["name"].strip(),
                    m["zn"],
                    round(_zahl(m["pct"]) / 100, 4),
                    m["pn"],
                    _zahl(m["jm"]),
                    round(_zahl(m["br"]) / 100, 4),
                )
            )
    mindest = int(_cfg().get("mindest_kreise", 300))
    if len(werte) < mindest:
        raise FormatFehler(f"Nur {len(werte)} Kreise erkannt (erwartet mindestens {mindest}).")
    gezaehlt: dict[str, int] = {}
    for w in werte:
        gezaehlt[w.bundesland] = gezaehlt.get(w.bundesland, 0) + 1
    abweichend = [f"{bl}: {gezaehlt.get(bl, 0)} statt {n}" for bl, n in erwartet.items() if gezaehlt.get(bl, 0) != n]
    if abweichend:
        raise FormatFehler("Kreistabelle unvollständig gelesen – " + "; ".join(abweichend))
    stand = None
    if m := STAND.search(text):
        stand = f"{m[3]}-{m[2]}-{m[1]}"
    return KreisRaster(werte, stand, titel, dateiname)


def aus_pdf(daten: bytes, dateiname: str = "") -> KreisRaster:
    """Text mit pypdf auslesen (ohne KI, lokal) und die Kreistabelle übernehmen."""
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(daten))
        text = "\n".join((s.extract_text() or "") for s in reader.pages)
        meta = reader.metadata
        titel = str(meta.get("/Title") or "") if meta else ""
    except (PdfReadError, ValueError, KeyError) as exc:
        raise FormatFehler(f"PDF konnte nicht gelesen werden: {exc}") from exc
    return aus_text(text, titel, dateiname)


def _norm(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def passt(kreis: KreisWert, name: str) -> bool:
    """Name passt zum Kreis (gekürzte Namen im PDF per Anfang)."""
    k, n = _norm(kreis.name), _norm(name)
    if not n:
        return False
    if kreis.gekuerzt:
        return n.startswith(k.rstrip(GEKUERZT).rstrip())
    return k == n


def vorschlag(raster: KreisRaster, bundesland: str | None, ort: str | None, ags: str | None = None) -> KreisWert | None:
    """Kreis-Vorschlag aus Bundesland und Ort – nur bei eindeutigem Treffer, sonst ``None`` (Nutzer wählt).

    Kreisfreie Städte stehen im PDF als „Name (Stadt)“ (Ausnahmen: Stadtstaaten, „Region Hannover“ u. a.). Ein
    Gemeindeschlüssel, der auf „000“ endet, deutet auf eine kreisfreie Stadt; dann wird die Stadt-Variante bevorzugt.
    """
    if not ort:
        return None
    kandidaten = raster.kreise(bundesland) if bundesland in raster.bundeslaender() else raster.werte
    ort_n = _norm(re.split(r"[,(/]", ort)[0])
    treffer = [k for k in kandidaten if passt(k, ort_n + STADT.lower()) or passt(k, ort_n)]
    if len(treffer) > 1:
        if not ags:  # Stadt oder Landkreis gleichen Namens – ohne Gemeindeschlüssel nicht entscheidbar
            return None
        kreisfrei = re.sub(r"\D", "", ags).endswith("000")
        stadt = [k for k in treffer if k.name.endswith(STADT) or passt(k, ort_n + STADT.lower())]
        land = [k for k in treffer if k not in stadt]
        treffer = stadt if kreisfrei else land
    return treffer[0] if len(treffer) == 1 else None


def quelle(raster: KreisRaster) -> str:
    stand = date.fromisoformat(raster.stand).strftime("%d.%m.%Y") if raster.stand else "ohne Datum"
    return (
        f"BBSR-Raumordnungsprognose 2045 (Kreisdaten), übernommen aus „{raster.titel or raster.dateiname}“ "
        f"(Stand {stand}) – Sekundärquelle, direkte Quelle wäre besser"
    )


def hinweis_direkte_quelle() -> str:
    return str(_cfg().get("hinweis_direkte_quelle", ""))


def faktor_vergleich(objekt_faktor: float | None, kreis: KreisWert) -> str | None:
    """Einordnung des Objekt-Kaufpreisfaktors zum Kreisdurchschnitt (nur Anzeige, Angebotsdaten)."""
    if objekt_faktor is None:
        return None
    diff = objekt_faktor / kreis.jahresmieten - 1
    if round(abs(diff) * 100) == 0:
        return f"Objekt {_de(objekt_faktor)} Jahresmieten – auf Höhe des Kreis-Ø"
    richtung = "günstiger" if diff < 0 else "teurer"
    return (
        f"Objekt {_de(objekt_faktor)} Jahresmieten vs. Kreis-Ø {_de(kreis.jahresmieten)} "
        f"({abs(diff) * 100:.0f} % {richtung})"
    )


def _de(x: float) -> str:
    return f"{x:.1f}".replace(".", ",")
