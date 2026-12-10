"""WEG und Sonderumlagen (Roadmap #11): Maßnahmen mit Beschlussstatus und Beleg, Anteil des Objekts nach
tatsächlichem Verteilungsschlüssel, Entnahme aus der Erhaltungsrücklage und Liquiditätslücke.

Rechenregel (Abnahme #11):
    Anteil Objekt = (Kosten gesamt − verfügbare Rücklagenentnahme) × Anteil laut Verteilungsschlüssel
    Beispiel: (200.000 € − 50.000 €) × 20 % = 30.000 €

Fehlende Angaben (Kosten, Schlüssel-Werte) führen zu „unbekannt“ statt zu 0. Ob Käufer oder Verkäufer eine bereits
beschlossene Sonderumlage trägt, regelt der Kaufvertrag – das Tool rechnet nur, es entscheidet das nicht.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from pydantic import BaseModel, Field

SCHLUESSEL = {
    "MEA": "Miteigentumsanteile (z. B. 85/1.000)",
    "Einheiten": "nach Anzahl der Einheiten (Kopfprinzip)",
    "Fläche": "nach Wohn-/Nutzfläche (m²)",
    "Individuell": "abweichender Schlüssel laut Beschluss (Anteil in %)",
}
STATUS = ["geplant", "beschlossen", "angefochten", "abgelehnt", "erledigt"]
RELEVANT = ("geplant", "beschlossen", "angefochten")  # erzeugen (noch) Zahlungen


class Massnahme(BaseModel):
    bezeichnung: str
    kosten_gesamt: float | None = None
    ruecklage_entnahme: float | None = 0.0  # aus der Erhaltungsrücklage verfügbar/beschlossen
    schluessel: str = "MEA"
    anteil_individuell: float | None = None  # nur bei "Individuell": Anteil 0..1
    status: str = "geplant"
    beschluss_datum: date | None = None
    faellig: date | None = None
    beleg: str = ""  # z. B. „Protokoll 12.05.2025, TOP 3: …“
    kaeufer_traegt: bool | None = None  # laut Kaufvertrag; None = ungeklärt


class WegDaten(BaseModel):
    """Bezugsgrößen des Objekts innerhalb der WEG."""

    mea_objekt: float | None = None
    mea_gesamt: float | None = 1000.0
    einheiten_objekt: int | None = None
    einheiten_gesamt: int | None = None
    flaeche_objekt: float | None = None
    flaeche_gesamt: float | None = None
    ruecklage_gesamt: float | None = None  # Stand Erhaltungsrücklage der gesamten WEG
    massnahmen: list[Massnahme] = Field(default_factory=list)


def mea_quote(w: WegDaten) -> float | None:
    """Miteigentumsanteil des Objekts als Quote (0..1); ``None`` wenn MEA fehlen oder unplausibel sind."""
    if w.mea_objekt and w.mea_gesamt and 0 < w.mea_objekt <= w.mea_gesamt:
        return w.mea_objekt / w.mea_gesamt
    return None


def anteil(m: Massnahme, w: WegDaten) -> tuple[float | None, str]:
    """Anteil des Objekts (0..1) nach dem Schlüssel der Maßnahme; ``None`` wenn Angaben fehlen."""
    s = m.schluessel
    if s == "MEA":
        if w.mea_objekt and w.mea_gesamt:
            return w.mea_objekt / w.mea_gesamt, f"MEA {w.mea_objekt:g}/{w.mea_gesamt:g}"
        return None, "MEA des Objekts oder gesamt fehlen"
    if s == "Einheiten":
        if w.einheiten_objekt and w.einheiten_gesamt:
            return w.einheiten_objekt / w.einheiten_gesamt, f"{w.einheiten_objekt} von {w.einheiten_gesamt} Einheiten"
        return None, "Anzahl Einheiten fehlt"
    if s == "Fläche":
        if w.flaeche_objekt and w.flaeche_gesamt:
            return w.flaeche_objekt / w.flaeche_gesamt, f"{w.flaeche_objekt:g} von {w.flaeche_gesamt:g} m²"
        return None, "Flächen fehlen"
    if s == "Individuell":
        if m.anteil_individuell is not None and 0 <= m.anteil_individuell <= 1:
            return m.anteil_individuell, f"individuell {m.anteil_individuell:.2%}"
        return None, "individueller Anteil fehlt oder liegt nicht zwischen 0 und 100 %"
    return None, f"unbekannter Schlüssel „{s}“"


@dataclass
class MassnahmeErgebnis:
    bezeichnung: str
    status: str
    kosten_gesamt: float | None
    ruecklage_entnahme: float
    umzulegen: float | None
    anteil: float | None
    anteil_text: str
    betrag_objekt: float | None
    kaeufer_traegt: bool | None
    faellig: date | None
    beleg: str


def berechne(m: Massnahme, w: WegDaten) -> MassnahmeErgebnis:
    entnahme = max(m.ruecklage_entnahme or 0.0, 0.0)
    umzulegen = max(m.kosten_gesamt - entnahme, 0.0) if m.kosten_gesamt is not None else None
    a, txt = anteil(m, w)
    betrag = umzulegen * a if umzulegen is not None and a is not None else None
    return MassnahmeErgebnis(
        m.bezeichnung,
        m.status,
        m.kosten_gesamt,
        entnahme,
        umzulegen,
        a,
        txt,
        betrag,
        m.kaeufer_traegt,
        m.faellig,
        m.beleg,
    )


@dataclass
class WegAuswertung:
    ergebnisse: list[MassnahmeErgebnis]
    summe_beschlossen: float
    summe_geplant: float  # inkl. angefochten
    unbekannt: int  # relevante Maßnahmen ohne berechenbaren Betrag
    entnahme_summe: float
    ruecklage_rest: float | None
    liquiditaetsreserve: float
    luecke_beschlossen: float
    luecke_gesamt: float
    hinweise: list[str] = field(default_factory=list)


def auswerten(w: WegDaten, liquiditaetsreserve: float = 0.0) -> WegAuswertung:
    erg = [berechne(m, w) for m in w.massnahmen]
    besch = sum(e.betrag_objekt or 0 for e in erg if e.status == "beschlossen" and e.kaeufer_traegt is not False)
    gepl = sum(
        e.betrag_objekt or 0 for e in erg if e.status in ("geplant", "angefochten") and e.kaeufer_traegt is not False
    )
    unbekannt = sum(1 for e in erg if e.status in RELEVANT and e.betrag_objekt is None)
    entn = sum(e.ruecklage_entnahme for e in erg if e.status in RELEVANT)
    hinweise: list[str] = []
    rest = None
    if w.ruecklage_gesamt is not None:
        rest = w.ruecklage_gesamt - entn
        if rest < 0:
            hinweise.append(
                f"Geplante Entnahmen übersteigen die Erhaltungsrücklage um {-rest:,.0f} € – weitere "
                "Sonderumlagen wahrscheinlich.".replace(",", ".")
            )
    if unbekannt:
        hinweise.append(f"{unbekannt} Maßnahme(n) ohne berechenbaren Anteil – Kosten oder Verteilungsschlüssel fehlen.")
    if any(e.status == "beschlossen" and e.kaeufer_traegt is None for e in erg):
        hinweise.append("Bei beschlossenen Sonderumlagen im Kaufvertrag regeln, wer zahlt (Käufer/Verkäufer).")
    if any(e.status == "angefochten" for e in erg):
        hinweise.append("Angefochtene Beschlüsse: Ausgang offen, Kosten vorsorglich eingeplant.")
    return WegAuswertung(
        ergebnisse=erg,
        summe_beschlossen=besch,
        summe_geplant=gepl,
        unbekannt=unbekannt,
        entnahme_summe=entn,
        ruecklage_rest=rest,
        liquiditaetsreserve=liquiditaetsreserve,
        luecke_beschlossen=max(besch - liquiditaetsreserve, 0.0),
        luecke_gesamt=max(besch + gepl - liquiditaetsreserve, 0.0),
        hinweise=hinweise,
    )


def vorschlaege_aus_funden(funde: list[dict]) -> list[Massnahme]:
    """Erzeugt Entwürfe aus Dokumentfunden (Kategorie Sonderumlage/Sanierung mit Betrag) – Status „geplant“,
    Schlüssel MEA; der Nutzer prüft und ergänzt."""
    out: list[Massnahme] = []
    for f in funde:
        if f.get("schwere", 0) < 2 or not f.get("betrag"):
            continue
        if not any(
            k in f.get("kategorie", "") for k in ("Sonderumlage", "Sanierung", "Heizung", "Leitungen", "Fenster")
        ):
            continue
        out.append(
            Massnahme(
                bezeichnung=f"{f['kategorie']} (aus {f.get('datei', 'Dokument')})",
                kosten_gesamt=float(f["betrag"]),
                status="geplant",
                beleg=(f.get("auszug") or "")[:300],
            )
        )
    return out
