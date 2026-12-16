"""Entwicklung über die Jahre je Szenario – Daten für Diagramme und Tabellen (ohne Streamlit, testbar).

Quelle ist dieselbe Jahresprognose wie in Analyse, Bericht und Export (``projection.project``) nach Anwendung des
Szenarios (``cockpit.szenario_anwenden``). Hier wird nichts neu gerechnet, nur je Jahr zusammengestellt:

- laufender Cashflow (Miete − laufende Kosten − Kreditrate, vor und nach Steuern) getrennt vom
- Vermögensaufbau durch Tilgung und Wertsteigerung (Annahme).

Jahr 1 beruht auf den heutigen IST-Werten, ab Jahr 2 ist alles Prognose mit den Annahmen des Szenarios.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import cockpit
from .config import load_defaults
from .finance import analyze
from .formatting import pct
from .models import Assumptions, Property
from .projection import project

# Anzeige-Reihenfolge und -Namen: konservativ → realistisch → optimistisch (interne Schlüssel bleiben erhalten)
SZENARIO_ANZEIGE = {"vorsichtig": "Konservativ", "Basis": "Realistisch", "optimistisch": "Optimistisch"}


def einstellungen() -> dict:
    return dict(load_defaults()["verlauf"])


def anzeige_name(name: str) -> str:
    return SZENARIO_ANZEIGE.get(name, name)


@dataclass(frozen=True)
class Jahreswert:
    """Ein Jahr der Prognose (alle Beträge € pro Jahr, Bestände zum Jahresende)."""

    jahr: int
    kalenderjahr: int
    miete: float  # Kaltmiete vor Mietausfall (Soll laut Mietentwicklung)
    mietausfall: float
    laufende_kosten: float  # inkl. Mietausfall, Maßnahmen abzüglich Einsparung; ohne Kreditrate
    zinsen: float
    tilgung: float  # planmäßig + Sondertilgung
    kreditrate: float  # Zinsen + planmäßige Tilgung (ohne Sondertilgung)
    cf_vor_steuern: float
    steuerwirkung: float  # positiv = Erstattung
    cf_nach_steuern: float
    kum_cf_vor_steuern: float
    kum_cf_nach_steuern: float
    restschuld: float
    kum_tilgung: float
    wert: float  # Immobilienwert (Annahme Wertsteigerung)
    eigenkapital_aufgebaut: float  # Wert − Restschuld (ohne Verkaufskosten)
    prognose: bool  # False nur für Jahr 1 (heutige IST-Werte)
    sondertilgung: float = 0.0  # aus eigenem Geld; mindert den kumulierten Cashflow, nicht den laufenden
    restschuld_d1: float = 0.0  # Hauptdarlehen zum Jahresende
    restschuld_d2: float = 0.0  # zweites Darlehen zum Jahresende
    kum_zinsen: float = 0.0  # bisher gezahlte Zinsen (Summe seit Jahr 1)


def jahreswerte(rows: list[dict], jahre: int | None = None) -> list[Jahreswert]:
    """Prognosezeilen → Jahreswerte, auf ``jahre`` gekürzt. Laufende Kosten so, dass gilt:
    Miete − laufende Kosten − Kreditrate = Cashflow vor Steuern (wird in den Tests geprüft)."""
    out: list[Jahreswert] = []
    kum_tilgung = kum_zinsen = 0.0
    for r in rows[: jahre or len(rows)]:
        kum_tilgung += r["tilgung"]
        kum_zinsen += r["zinsen"]
        kosten = (
            (r["miete_jahr"] - r["effektive_miete"])
            + r["nicht_umlagef_kosten"]
            + r["weg_ruecklage"]
            + r["verwaltung"]
            + r["leerstandskosten"]
            + r["sonstige_kosten"]
            + r["private_ruecklage"]
            + r["massnahmen_kosten"]
            - r["massnahmen_einsparung"]
        )
        out.append(
            Jahreswert(
                jahr=r["jahr"],
                kalenderjahr=r["kalenderjahr"],
                miete=r["miete_jahr"],
                mietausfall=r["miete_jahr"] - r["effektive_miete"],
                laufende_kosten=kosten,
                zinsen=r["zinsen"],
                tilgung=r["tilgung"],
                kreditrate=r["kapitaldienst"],
                cf_vor_steuern=r["cf_vor_steuern"],
                steuerwirkung=r["steuerwirkung"],
                cf_nach_steuern=r["cf_nach_steuern"],
                kum_cf_vor_steuern=r["kum_cf_vor"],
                kum_cf_nach_steuern=r["kum_cf_nach"],
                restschuld=r["restschuld"],
                kum_tilgung=kum_tilgung,
                wert=r["wert"],
                eigenkapital_aufgebaut=r["wert"] - r["restschuld"],
                prognose=r["jahr"] > 1,
                sondertilgung=r.get("sondertilgung", 0.0),
                # ältere gespeicherte Zeilen ohne Aufteilung: alles dem Hauptdarlehen zuordnen
                restschuld_d1=r.get("restschuld_d1", r["restschuld"]),
                restschuld_d2=r.get("restschuld_d2", 0.0),
                kum_zinsen=kum_zinsen,
            )
        )
    return out


@dataclass(frozen=True)
class Wende:
    """Ab wann der Cashflow positiv ist."""

    erstes_jahr: int | None  # erstes Jahr mit Cashflow ≥ 0 (None = im Zeitraum nie)
    dauerhaft_ab: int | None  # ab diesem Jahr bis zum Ende des Zeitraums nie mehr negativ

    @property
    def text(self) -> str:
        if self.erstes_jahr is None:
            return "nicht im gewählten Zeitraum"
        if self.erstes_jahr == 1 and self.dauerhaft_ab == 1:
            return "von Anfang an"
        if self.dauerhaft_ab is None:
            return f"ab Jahr {self.erstes_jahr}, später wieder negativ"
        if self.dauerhaft_ab == self.erstes_jahr:
            return f"ab Jahr {self.erstes_jahr}"
        return f"ab Jahr {self.erstes_jahr}, dauerhaft ab Jahr {self.dauerhaft_ab}"


def tilgungsstopp(werte: list[Jahreswert]) -> int | None:
    """Erstes Jahr, in dem trotz Restschuld nichts mehr getilgt wird (z. B. Rate beibehalten, Anschlusszins so hoch,
    dass die Rate nur noch die Zinsen deckt). ``None``, wenn die Tilgung bis zum Ende läuft."""
    return next((w.jahr for w in werte if w.restschuld > 0 and w.tilgung <= 0), None)


def cashflow_wende(werte: list[Jahreswert], nach_steuern: bool = False) -> Wende:
    cf = [w.cf_nach_steuern if nach_steuern else w.cf_vor_steuern for w in werte]
    erstes = next((werte[i].jahr for i, x in enumerate(cf) if x >= 0), None)
    dauerhaft = None
    for i in range(len(cf) - 1, -1, -1):
        if cf[i] < 0:
            break
        dauerhaft = werte[i].jahr
    return Wende(erstes, dauerhaft)


@dataclass
class SzenarioVerlauf:
    name: str  # interner Name (optimistisch/Basis/vorsichtig oder eigener)
    anzeige: str  # Konservativ/Realistisch/Optimistisch
    werte: list[Jahreswert]
    annahmen: dict[str, float]  # tatsächlich gerechnete Annahmen (Dezimal)
    eigenkapital: float | None  # eingesetztes Eigenkapital (Erwerb)
    hinweise: list[str] = field(default_factory=list)

    @property
    def wende_vor(self) -> Wende:
        return cashflow_wende(self.werte)

    @property
    def wende_nach(self) -> Wende:
        return cashflow_wende(self.werte, nach_steuern=True)


def szenario_verlaeufe(
    prop: Property, ass: Assumptions, specs: dict[str, dict] | None = None, jahre: int | None = None
) -> list[SzenarioVerlauf]:
    """Je Szenario die Jahreswerte über ``jahre`` (Standard aus der Konfiguration), konservativ zuerst."""
    n = jahre or int(einstellungen()["standard_jahre"])
    alle = specs if specs is not None else cockpit.szenario_specs()
    reihenfolge = [s for s in SZENARIO_ANZEIGE if s in alle] + [s for s in alle if s not in SZENARIO_ANZEIGE]
    out = []
    for name in reihenfolge:
        p, a, hinweise = cockpit.szenario_anwenden(prop, ass, alle[name])
        a.projection.jahre = max(a.projection.jahre, n)  # Zeitraum immer ganz rechnen
        fin = analyze(p, a)
        proj = project(p, a, fin)
        if not proj["zeilen"]:
            hinweise = hinweise + proj["warnungen"]
        werte = jahreswerte(proj["zeilen"], n)
        stopp = tilgungsstopp(werte)
        if stopp is not None:
            hinweise = hinweise + [
                f"Ab Jahr {stopp} deckt die Kreditrate nur noch die Zinsen (Anschlusszins "
                f"{pct(a.financing.anschlusszins, 2)}) – die Restschuld sinkt nicht mehr. Abhilfe: höhere Anschlussrate "
                "bzw. Anschlusstilgung oder Sondertilgung einplanen."
            ]
        out.append(
            SzenarioVerlauf(
                name,
                anzeige_name(name),
                werte,
                {
                    "Mietsteigerung p. a.": a.projection.mietsteigerung_pa,
                    "Kostensteigerung p. a.": a.projection.kostensteigerung_pa,
                    "Wertsteigerung p. a.": a.projection.wertsteigerung_pa,
                    "Mietausfall": a.operating.mietausfall_quote,
                    "Private Rücklage (% Kaufpreis p. a.)": a.operating.private_ruecklage_quote,
                    "Sollzins": a.financing.sollzins,
                    "Anschlusszins": a.financing.anschlusszins,
                },
                fin.eigenkapital if fin.darlehen is not None else None,
                hinweise,
            )
        )
    return out


@dataclass(frozen=True)
class Vergleichszeile:
    kennzahl: str
    einheit: str
    werte: dict[str, float | str | None]  # Anzeigename → Wert


def vergleich(verlaeufe: list[SzenarioVerlauf]) -> list[Vergleichszeile]:
    """Szenarien nebeneinander: Start, Wende des Cashflows und Stand am Ende des Zeitraums.

    Laufender Cashflow und Vermögensaufbau (Tilgung, Wertsteigerung) stehen getrennt."""

    def je(fn) -> dict[str, float | str | None]:  # noqa: ANN001
        return {v.anzeige: (fn(v) if v.werte else None) for v in verlaeufe}

    n = max((len(v.werte) for v in verlaeufe), default=0)
    return [
        Vergleichszeile("Cashflow vor Steuern, Jahr 1", "€ / Monat", je(lambda v: v.werte[0].cf_vor_steuern / 12)),
        Vergleichszeile("Cashflow nach Steuern, Jahr 1", "€ / Monat", je(lambda v: v.werte[0].cf_nach_steuern / 12)),
        Vergleichszeile("Cashflow vor Steuern positiv", "", je(lambda v: v.wende_vor.text)),
        Vergleichszeile("Cashflow nach Steuern positiv", "", je(lambda v: v.wende_nach.text)),
        Vergleichszeile(f"Cashflow vor Steuern, Jahr {n}", "€ / Monat", je(lambda v: v.werte[-1].cf_vor_steuern / 12)),
        Vergleichszeile(
            f"Kumulierter Cashflow nach Steuern, {n} Jahre", "€", je(lambda v: v.werte[-1].kum_cf_nach_steuern)
        ),
        Vergleichszeile(f"Getilgt in {n} Jahren", "€", je(lambda v: v.werte[-1].kum_tilgung)),
        Vergleichszeile(f"Restschuld nach {n} Jahren", "€", je(lambda v: v.werte[-1].restschuld)),
        Vergleichszeile(f"Immobilienwert nach {n} Jahren", "€ · Annahme", je(lambda v: v.werte[-1].wert)),
        Vergleichszeile(
            f"Aufgebautes Eigenkapital nach {n} Jahren",
            "€ · Wert − Restschuld",
            je(lambda v: v.werte[-1].eigenkapital_aufgebaut),
        ),
        Vergleichszeile(
            f"Vermögenszuwachs nach {n} Jahren",
            "€ · ohne Verkaufskosten",
            je(lambda v: _zuwachs(v)),
        ),
    ]


def _zuwachs(v: SzenarioVerlauf) -> float | None:
    """Aufgebautes Eigenkapital + kumulierter Cashflow nach Steuern − eingesetztes Eigenkapital."""
    if v.eigenkapital is None or not v.werte:
        return None
    w = v.werte[-1]
    return w.eigenkapital_aufgebaut + w.kum_cf_nach_steuern - v.eigenkapital


TABELLE_SPALTEN = {
    "jahr": "Jahr",
    "kalenderjahr": "Kalenderjahr",
    "miete": "Miete € / Jahr",
    "laufende_kosten": "Laufende Kosten € / Jahr",
    "zinsen": "Zinsen € / Jahr",
    "tilgung": "Tilgung € / Jahr",
    "sondertilgung": "davon Sondertilgung € / Jahr",
    "cf_vor_steuern": "Cashflow vor St. € / Jahr",
    "cf_nach_steuern": "Cashflow nach St. € / Jahr",
    "kum_cf_nach_steuern": "Kum. Cashflow nach St. (abzgl. Sondertilgung) €",
    "restschuld": "Restschuld €",
    "restschuld_d1": "davon Hauptdarlehen €",
    "restschuld_d2": "davon weiteres Darlehen €",
    "kum_zinsen": "Zinsen kumuliert €",
    "wert": "Immobilienwert €",
    "eigenkapital_aufgebaut": "Eigenkapital (Wert − Restschuld) €",
}


def tabelle(werte: list[Jahreswert]) -> list[dict]:
    """Zahlen hinter den Diagrammen (dieselben Werte, nichts nachgerechnet) plus Spalte Ist/Prognose."""
    return [
        {
            **{label: getattr(w, feld) for feld, label in TABELLE_SPALTEN.items()},
            "Art": "Prognose" if w.prognose else "IST (Jahr 1)",
        }
        for w in werte
    ]
