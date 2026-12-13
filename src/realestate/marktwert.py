"""Marktwert und Verkehrswert (Roadmap #9) – getrennte Verfahren, Marktwertband, keine erfundenen Werte.

Vier Verfahren, jedes für sich und mit eigener Grundlage (vereinfacht in Anlehnung an die ImmoWertV,
**kein Gutachten**):

- **Vergleichswert:** Median der erfassten Vergleichspreise je m² × Wohnfläche. Kaufpreise aus der
  Kaufpreissammlung/dem Grundstücksmarktbericht (*Transaktion*) haben Vorrang vor Inseratspreisen (*Angebot*);
  reine Angebotspreise bekommen einen Abschlag (``angebot_abschlag``), weil Angebote meist über den
  tatsächlich gezahlten Preisen liegen.
- **Ertragswert (vereinfachtes Verfahren):** Reinertrag × Barwertfaktor(Restnutzungsdauer, Liegenschaftszins)
  + Bodenwert × (1 + p)^−n. Ohne Bodenwert wird nur der Gebäudeteil gerechnet (gekennzeichnet).
- **Sachwert:** Herstellungskosten je m² × Wohnfläche × Restnutzungsdauer/Gesamtnutzungsdauer + Bodenwert,
  × Sachwertfaktor. Ohne Herstellungskosten: unbekannt.
- **DCF:** Reinerträge über ``dcf_jahre`` mit Mietsteigerung, plus Verkaufswert am Ende (Reinertrag des
  Folgejahres ÷ Exit-Rendite), abgezinst mit ``diskontzins``.

Das **Marktwertband** reicht vom kleinsten bis zum größten berechneten Verfahren (Mitte = Median). Ertragswert
und DCF zählen nur mit, wenn der Liegenschaftszins eingetragen ist – mit dem bloßen Faustwert wären sie erfunden. Es ist
ausdrücklich getrennt von den strategischen Investitionspreisen (Zielrendite, Cashflow). Fehlen die Daten für
ein Verfahren, ist es ``unbekannt`` – es wird nie ein Wert erfunden. Faustwerte: ``config/defaults.json →
marktwert``.

**Belege:** Werte aus dem Grundstücksmarktbericht (Liegenschaftszins, Sachwertfaktor) und aus dem Mietspiegel
(ortsübliche Vergleichsmiete) tragen Quelle und Stand; fehlt eines oder ist der Stand älter als
``belege.*_max_alter_jahre``, gibt es einen Hinweis. Der **Grundstücksanteil** kommt aus der direkten Eingabe oder
aus Grundstücksfläche × Miteigentumsanteil (MEA aus den WEG-Angaben).
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from datetime import date, datetime

from pydantic import BaseModel, Field

from .config import load_defaults
from .finance import FinanceResult, safe_div
from .formatting import pct as fpct
from .models import Property

ANGEBOT, TRANSAKTION = "angebot", "transaktion"
BERECHNET, UNBEKANNT = "berechnet", "unbekannt"
NICHT_IM_BAND = (
    "Nicht im Marktwertband: Liegenschaftszins nur als Faustwert – regionalen Wert des Gutachterausschusses "
    "eintragen, dann zählt das Verfahren mit."
)


def _cfg() -> dict:
    return load_defaults().get("marktwert", {})


class Vergleich(BaseModel):
    preis_qm: float = Field(gt=0)
    art: str = ANGEBOT  # "angebot" (Inserat) | "transaktion" (gezahlter Kaufpreis)
    datum: date | None = None
    quelle: str | None = None


class MarktwertEingaben(BaseModel):
    """Vom Nutzer erfasste Grundlagen je Objekt (gespeichert unter ``marktwert:<id>``)."""

    vergleiche: list[Vergleich] = Field(default_factory=list)
    bodenrichtwert_qm: float | None = None  # € je m² Grundstück (BORIS)
    bodenrichtwert_datum: date | None = None
    bodenrichtwert_quelle: str | None = None
    grundstuecksanteil_qm: float | None = None  # anteilige Grundstücksfläche (MEA × Grundstück)
    liegenschaftszins: float | None = None  # leer = Faustwert (Annahme)
    marktmiete_qm: float | None = None  # nachhaltig erzielbare Kaltmiete €/m²; leer = IST-Miete
    herstellungskosten_qm: float | None = None  # NHK je m² Wohnfläche, auf heute indexiert
    sachwertfaktor: float | None = None  # Marktanpassung laut Gutachterausschuss; leer = 1,0 (Annahme)
    # Belege (nur ergänzt, alte Speicherstände bleiben gültig)
    grundstueck_qm: float | None = None  # Grundstücksfläche gesamt laut Grundbuch/Teilungserklärung
    gmb_quelle: str | None = None  # Grundstücksmarktbericht für Liegenschaftszins und Sachwertfaktor
    gmb_stand: date | None = None
    mietspiegel_qm: float | None = None  # ortsübliche Vergleichsmiete €/m² (Mietspiegel, § 558 BGB)
    mietspiegel_quelle: str | None = None
    mietspiegel_stand: date | None = None
    kappungsgrenze: float | None = None  # 0,15 oder 0,20; leer = 20 % (gesetzlicher Regelfall)


@dataclass
class Verfahren:
    name: str
    wert: float | None
    status: str  # BERECHNET | UNBEKANNT
    grundlage: str
    annahmen: list[str] = field(default_factory=list)
    im_band: bool = True  # False = nur Faustwerte, zählt nicht zum Marktwertband


@dataclass
class Marktwert:
    vergleichswert: Verfahren
    ertragswert: Verfahren
    sachwert: Verfahren
    dcf: Verfahren
    band_unten: float | None
    band_mitte: float | None
    band_oben: float | None
    kaufpreis: float | None
    position: str  # "über dem Band" | "im Band" | "unter dem Band" | "unbekannt"
    abweichung_mitte: float | None  # Kaufpreis ÷ Bandmitte − 1
    bodenwert: float | None
    hinweise: list[str] = field(default_factory=list)

    @property
    def verfahren(self) -> list[Verfahren]:
        return [self.vergleichswert, self.ertragswert, self.sachwert, self.dcf]


def barwertfaktor(p: float, n: float) -> float:
    """Barwertfaktor für die Kapitalisierung (Rentenbarwertfaktor); p = 0 → n."""
    if n <= 0:
        return 0.0
    if abs(p) < 1e-12:
        return float(n)
    return (1 - (1 + p) ** -n) / p


def restnutzungsdauer(baujahr: int | None, heute: date | None = None) -> int | None:
    if baujahr is None:
        return None
    c = _cfg()
    jahr = (heute or date.today()).year
    return max(int(c.get("gesamtnutzungsdauer", 80)) - (jahr - baujahr), int(c.get("restnutzungsdauer_min", 15)))


def vergleichswert(eingaben: MarktwertEingaben, wohnflaeche: float | None, heute: date | None = None) -> Verfahren:
    name = "Vergleichswert"
    if not eingaben.vergleiche:
        return Verfahren(name, None, UNBEKANNT, "keine Vergleichspreise erfasst")
    if not wohnflaeche:
        return Verfahren(name, None, UNBEKANNT, "Wohnfläche fehlt")
    c = _cfg()
    annahmen: list[str] = []
    trans = [v for v in eingaben.vergleiche if v.art == TRANSAKTION]
    if trans:
        basis = trans
        median = statistics.median(v.preis_qm for v in trans)
        grundlage = f"Median aus {len(trans)} Transaktion(en): {median:,.0f} €/m²".replace(",", ".")
    else:
        basis = eingaben.vergleiche
        abschlag = c.get("angebot_abschlag", 0.10)
        roh = statistics.median(v.preis_qm for v in basis)
        median = roh * (1 - abschlag)
        grundlage = (
            f"Median aus {len(basis)} Angebot(en) {roh:,.0f} €/m² abzgl. {abschlag:.0%} Angebotsabschlag".replace(
                ",", "."
            )
        )
        annahmen.append("Nur Angebotspreise – tatsächliche Kaufpreise liegen meist darunter (Abschlag angenommen).")
    if len(basis) < int(c.get("vergleiche_min", 3)):
        annahmen.append(f"Nur {len(basis)} Vergleich(e) – Aussagekraft gering.")
    max_alter = int(c.get("vergleich_max_alter_jahre", 3))
    jahr = (heute or date.today()).year
    alt = [v for v in basis if v.datum and jahr - v.datum.year > max_alter]
    ohne_datum = [v for v in basis if v.datum is None]
    if alt:
        annahmen.append(f"{len(alt)} Vergleich(e) älter als {max_alter} Jahre.")
    if ohne_datum:
        annahmen.append(f"{len(ohne_datum)} Vergleich(e) ohne Datum.")
    return Verfahren(name, median * wohnflaeche, BERECHNET, grundlage, annahmen)


def _rohertrag(prop: Property, fin: FinanceResult, eingaben: MarktwertEingaben) -> tuple[float | None, str, list[str]]:
    wfl = prop.wohnflaeche
    if eingaben.marktmiete_qm and wfl:
        return eingaben.marktmiete_qm * wfl * 12, f"Marktmiete {eingaben.marktmiete_qm:.2f} €/m²".replace(".", ","), []
    R = fin.miete.R
    if R is None:
        return None, "Miete unbekannt", []
    annahmen = ["IST-Miete als nachhaltige Miete angesetzt (keine Marktmiete erfasst)."]
    if fin.miete.leere_wohnungen:
        annahmen.append("Leerstehende Wohnungen ohne Ertrag angesetzt – Marktmiete erfassen.")
    return R * 12, "IST-Kaltmiete", annahmen


def _liegenschaftszins(eingaben: MarktwertEingaben) -> tuple[float, list[str]]:
    if eingaben.liegenschaftszins:
        return eingaben.liegenschaftszins, []
    p = _cfg().get("liegenschaftszins", 0.035)
    return p, [f"Liegenschaftszins {fpct(p, 1)} als Faustwert – regionalen Wert des Gutachterausschusses verwenden."]


def ertragswert(
    prop: Property, fin: FinanceResult, eingaben: MarktwertEingaben, bodenwert: float | None, heute: date | None = None
) -> Verfahren:
    name = "Ertragswert"
    roh, roh_text, annahmen = _rohertrag(prop, fin, eingaben)
    if roh is None:
        return Verfahren(name, None, UNBEKANNT, "Miete unbekannt (keine IST- oder Marktmiete)")
    n = restnutzungsdauer(prop.baujahr, heute)
    if n is None:
        return Verfahren(name, None, UNBEKANNT, "Baujahr fehlt (Restnutzungsdauer nicht bestimmbar)")
    c = _cfg()
    bwk = c.get("bewirtschaftungskosten_quote", 0.25)
    p, a2 = _liegenschaftszins(eingaben)
    annahmen = annahmen + a2 + [f"Bewirtschaftungskosten {bwk:.0%} des Rohertrags (Faustwert)."]
    reinertrag = roh * (1 - bwk)
    wert = reinertrag * barwertfaktor(p, n)
    grundlage = f"{roh_text}, Reinertrag {reinertrag:,.0f} €/Jahr, RND {n} J.".replace(",", ".") + f", p {fpct(p)}"
    if bodenwert is not None:
        wert += bodenwert * (1 + p) ** -n
    else:
        annahmen.append(
            "Ohne Bodenwert gerechnet – Wert eher Untergrenze (Bodenrichtwert und Grundstücksanteil fehlen)."
        )
    im_band = eingaben.liegenschaftszins is not None
    if not im_band:
        annahmen.append(NICHT_IM_BAND)
    return Verfahren(name, wert, BERECHNET, grundlage, annahmen, im_band)


def sachwert(
    prop: Property, eingaben: MarktwertEingaben, bodenwert: float | None, heute: date | None = None
) -> Verfahren:
    name = "Sachwert"
    if not eingaben.herstellungskosten_qm:
        return Verfahren(name, None, UNBEKANNT, "Herstellungskosten (NHK) je m² nicht erfasst")
    wfl = prop.wohnflaeche
    if not wfl:
        return Verfahren(name, None, UNBEKANNT, "Wohnfläche fehlt")
    n = restnutzungsdauer(prop.baujahr, heute)
    if n is None:
        return Verfahren(name, None, UNBEKANNT, "Baujahr fehlt (Alterswertminderung nicht bestimmbar)")
    c = _cfg()
    gnd = int(c.get("gesamtnutzungsdauer", 80))
    annahmen: list[str] = []
    faktor = eingaben.sachwertfaktor
    if not faktor:
        faktor = 1.0
        annahmen.append("Sachwertfaktor 1,0 angenommen – Marktanpassung des Gutachterausschusses fehlt.")
    gebaeude = eingaben.herstellungskosten_qm * wfl * min(n / gnd, 1.0)
    if bodenwert is None:
        annahmen.append("Ohne Bodenwert gerechnet – Wert eher Untergrenze.")
    wert = (gebaeude + (bodenwert or 0.0)) * faktor
    grundlage = f"NHK {eingaben.herstellungskosten_qm:,.0f} €/m², Alterswert {n}/{gnd} J.".replace(",", ".")
    return Verfahren(name, wert, BERECHNET, grundlage, annahmen)


def dcf(prop: Property, fin: FinanceResult, eingaben: MarktwertEingaben) -> Verfahren:
    name = "DCF"
    roh, roh_text, annahmen = _rohertrag(prop, fin, eingaben)
    if roh is None:
        return Verfahren(name, None, UNBEKANNT, "Miete unbekannt (keine IST- oder Marktmiete)")
    c = _cfg()
    jahre = int(c.get("dcf_jahre", 10))
    d = c.get("diskontzins", 0.055)
    p, _ = _liegenschaftszins(eingaben)
    exit_rendite = p + c.get("exit_aufschlag", 0.005)
    g = load_defaults().get("prognose", {}).get("mietsteigerung_pa", 0.015)
    reinertrag = roh * (1 - c.get("bewirtschaftungskosten_quote", 0.25))
    barwert = sum(reinertrag * (1 + g) ** (t - 1) / (1 + d) ** t for t in range(1, jahre + 1))
    verkauf = reinertrag * (1 + g) ** jahre / exit_rendite
    wert = barwert + verkauf / (1 + d) ** jahre
    annahmen = annahmen + [
        f"Mietsteigerung {fpct(g, 1)} p. a., Diskontzins {fpct(d, 1)}, Exit-Rendite {fpct(exit_rendite, 1)} (Annahmen)."
    ]
    im_band = eingaben.liegenschaftszins is not None
    if not im_band:
        annahmen.append(NICHT_IM_BAND)
    return Verfahren(name, wert, BERECHNET, f"{roh_text}, {jahre} Jahre + Verkaufswert", annahmen, im_band)


def grundstuecksanteil(eingaben: MarktwertEingaben, mea_quote: float | None = None) -> tuple[float | None, str]:
    """Anteilige Grundstücksfläche in m² und woher sie kommt; ``None`` wenn nicht bestimmbar.

    Die direkte Eingabe hat Vorrang; sonst Grundstücksfläche × MEA-Quote (z. B. 85/1.000) aus den WEG-Angaben.
    """
    if eingaben.grundstuecksanteil_qm:
        return eingaben.grundstuecksanteil_qm, "eingetragen"
    if eingaben.grundstueck_qm and mea_quote and 0 < mea_quote <= 1:
        return eingaben.grundstueck_qm * mea_quote, (
            f"Grundstück {eingaben.grundstueck_qm:,.0f} m²".replace(",", ".") + f" × MEA {fpct(mea_quote)}"
        )
    return None, "unbekannt"


def bodenwert(eingaben: MarktwertEingaben, mea_quote: float | None = None) -> float | None:
    anteil, _ = grundstuecksanteil(eingaben, mea_quote)
    if eingaben.bodenrichtwert_qm and anteil:
        return eingaben.bodenrichtwert_qm * anteil
    return None


def vergleichsmiete_vorschlag(
    eingaben: MarktwertEingaben,
    recherche_von: float | None = None,
    recherche_bis: float | None = None,
    eigene_median: float | None = None,
) -> tuple[float | None, str | None]:
    """Vorbelegung der ortsüblichen Vergleichsmiete und ihre Herkunft; ``(None, None)`` statt 0, wenn nichts da ist.

    Reihenfolge: gespeicherter Mietspiegelwert (Beleg) → KI-Recherche (Mitte der Spanne) → Median der eigenen
    Vergleichsmieten.
    """
    e = eingaben
    if e.mietspiegel_qm:
        teile = [
            t
            for t in (e.mietspiegel_quelle, f"Stand {e.mietspiegel_stand:%d.%m.%Y}" if e.mietspiegel_stand else None)
            if t
        ]
        return e.mietspiegel_qm, "gespeicherter Mietspiegel" + (f" ({', '.join(teile)})" if teile else "")
    spanne = [x for x in (recherche_von, recherche_bis) if x]
    if spanne:
        von, bis = min(spanne), max(spanne)
        return (von + bis) / 2, f"KI-Recherche (Mietspiegel {von:.2f}–{bis:.2f} €/m², Mitte)".replace(".", ",")
    if eigene_median:
        return eigene_median, "Median der eigenen Vergleichsmieten"
    return None, None


def bodenrichtwert_uebernehmen(eingaben: MarktwertEingaben, brw: dict) -> MarktwertEingaben | None:
    """Übernimmt einen BORIS-Treffer (``Bodenrichtwert.to_dict()``) mit Stichtag und Quelle in die Grundlagen.

    ``None``, wenn der Treffer keinen Zahlenwert hat (z. B. nur Text wie „bebaut“) – dann wird nichts überschrieben.
    """
    wert = brw.get("wert_qm")
    if not wert:
        return None
    stichtag = None
    if brw.get("stichtag"):
        try:
            stichtag = datetime.strptime(str(brw["stichtag"]), "%d.%m.%Y").date()
        except ValueError:
            stichtag = None
    if stichtag is None and brw.get("jahr"):
        stichtag = date(int(brw["jahr"]), 1, 1)  # BORIS-Stichtag ist der 1. Januar des Richtwertjahres
    quelle = ", ".join(str(x) for x in (brw.get("quelle"), brw.get("nummer") and f"Zone {brw['nummer']}") if x)
    return eingaben.model_copy(
        update={"bodenrichtwert_qm": float(wert), "bodenrichtwert_datum": stichtag, "bodenrichtwert_quelle": quelle}
    )


def _alter_jahre(stand: date, heute: date) -> float:
    return (heute - stand).days / 365.25


def belege_hinweise(eingaben: MarktwertEingaben, heute: date | None = None) -> list[str]:
    """Hinweise zu Quelle und Stand von Grundstücksmarktbericht und Mietspiegel (keine Rechnung)."""
    e, heute = eingaben, heute or date.today()
    b = _cfg().get("belege", {})
    out: list[str] = []
    if e.liegenschaftszins or e.sachwertfaktor:
        if not e.gmb_quelle or not e.gmb_stand:
            out.append(
                "Liegenschaftszins/Sachwertfaktor ohne Quelle oder Stand – Grundstücksmarktbericht mit Jahr eintragen."
            )
        elif _alter_jahre(e.gmb_stand, heute) > b.get("grundstuecksmarktbericht_max_alter_jahre", 3):
            out.append(
                f"Grundstücksmarktbericht vom {e.gmb_stand:%d.%m.%Y} ist älter als "
                f"{b.get('grundstuecksmarktbericht_max_alter_jahre', 3)} Jahre – aktuellen Bericht prüfen."
            )
    if e.mietspiegel_qm:
        if not e.mietspiegel_quelle or not e.mietspiegel_stand:
            out.append("Mietspiegelwert ohne Quelle oder Stand – Mietspiegel mit Datum eintragen.")
        elif _alter_jahre(e.mietspiegel_stand, heute) > b.get("mietspiegel_max_alter_jahre", 2):
            out.append(
                f"Mietspiegel vom {e.mietspiegel_stand:%d.%m.%Y} ist älter als "
                f"{b.get('mietspiegel_max_alter_jahre', 2)} Jahre – prüfen, ob es einen neueren gibt."
            )
    return out


def bewerten(
    prop: Property,
    fin: FinanceResult,
    eingaben: MarktwertEingaben | None = None,
    heute: date | None = None,
    mea_quote: float | None = None,
) -> Marktwert:
    e = eingaben or MarktwertEingaben()
    if e.grundstueck_qm is None and prop.grundstueck_qm:
        e = e.model_copy(update={"grundstueck_qm": prop.grundstueck_qm})  # Stammdaten als Vorgabe
    bw = bodenwert(e, mea_quote)
    hinweise = ["Modellrechnung in Anlehnung an die ImmoWertV – kein Verkehrswertgutachten."]
    if e.bodenrichtwert_qm and not e.bodenrichtwert_datum:
        hinweise.append("Bodenrichtwert ohne Stichtag – Datum aus BORIS ergänzen.")
    if e.bodenrichtwert_qm and grundstuecksanteil(e, mea_quote)[0] is None:
        hinweise.append(
            "Bodenrichtwert erfasst, aber Grundstücksanteil fehlt (Anteil direkt oder Grundstücksfläche und MEA)."
        )
    hinweise += belege_hinweise(e, heute)
    v = vergleichswert(e, prop.wohnflaeche, heute)
    ew = ertragswert(prop, fin, e, bw, heute)
    sw = sachwert(prop, e, bw, heute)
    dc = dcf(prop, fin, e)
    werte = sorted(x.wert for x in (v, ew, sw, dc) if x.wert is not None and x.im_band)
    unten = werte[0] if werte else None
    oben = werte[-1] if werte else None
    mitte = statistics.median(werte) if werte else None
    if len(werte) == 1:
        hinweise.append("Nur ein Verfahren berechenbar – Band ist ein Einzelwert.")
    if v.wert is None and werte:
        hinweise.append("Vergleichswert fehlt – Band nur aus Ertrags-/Kostenansätzen.")
    if not werte and any(x.wert is not None for x in (ew, dc)):
        hinweise.append(
            "Marktwertband unbekannt: Ertragswert/DCF beruhen nur auf Faustwerten. Vergleichspreise oder den "
            "regionalen Liegenschaftszins eintragen."
        )
    kp = prop.kaufpreis
    if kp is None or unten is None or oben is None:
        position = "unbekannt"
    elif kp > oben:
        position = "über dem Band"
    elif kp < unten:
        position = "unter dem Band"
    else:
        position = "im Band"
    abw = safe_div(kp, mitte)
    return Marktwert(
        v, ew, sw, dc, unten, mitte, oben, kp, position, abw - 1 if abw is not None else None, bw, hinweise
    )
