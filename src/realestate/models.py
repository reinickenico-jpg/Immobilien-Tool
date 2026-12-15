"""Datenmodell.

Grundsatz: Optionale Felder sind ``None``, wenn unbekannt. Fehlende Werte werden
niemals still als 0 interpretiert – die Rechenfunktionen werfen Warnungen bzw.
liefern ``None`` statt einer Zahl.
"""

from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class Status(str, Enum):
    BELEGT = "belegt"
    ANGENOMMEN = "angenommen"
    UNBEKANNT = "unbekannt"
    WIDERSPRUECHLICH = "widersprüchlich"
    RECHERCHIERT = "recherchiert"
    BERECHNET = "berechnet"


class SourceEvidence(BaseModel):
    """Herkunft eines einzelnen Feldwerts."""

    feld: str
    wert: str | None = None
    status: Status = Status.UNBEKANNT
    quelle: str | None = None  # URL oder "Exposé S. 3", "Nutzereingabe"
    abrufdatum: date | None = None
    auszug: str | None = None  # Textausschnitt als Beleg
    hinweis: str | None = None


class UnitType(str, Enum):
    WOHNUNG = "Wohnung"
    STELLPLATZ = "Stellplatz"
    GEWERBE = "Gewerbe"
    LAGER = "Lager/Keller"
    SONSTIGES = "Sonstiges"


class RentType(str, Enum):
    KALT = "kalt"
    WARM = "warm"
    UNKLAR = "unklar"


class LeaseType(str, Enum):
    UNBEFRISTET = "unbefristet"
    STAFFEL = "Staffelmiete"
    INDEX = "Indexmiete"
    BEFRISTET = "befristet"
    UNBEKANNT = "unbekannt"


class Unit(BaseModel):
    bezeichnung: str = "WE"
    typ: UnitType = UnitType.WOHNUNG
    wohnflaeche: float | None = None
    nutzflaeche: float | None = None  # z. B. Keller, Hobbyraum – nie als Wohnfläche zählen
    zimmer: float | None = None
    vermietet: bool | None = None
    ist_miete: float | None = None  # vertraglich vereinbart, monatlich
    mietart: RentType = RentType.UNKLAR
    nebenkosten_vorauszahlung: float | None = None  # nur relevant bei Warmmiete
    soll_miete: float | None = None  # Markt-/Zielmiete, nie gesicherter Ertrag
    mietbeginn: date | None = None
    letzte_erhoehung: date | None = None
    vertragsart: LeaseType = LeaseType.UNBEKANNT
    hausgeld_gesamt: float | None = None
    hausgeld_nicht_umlagefaehig: float | None = None  # inkl. WEG-Zuführung, falls bekannt
    weg_zufuehrung: float | None = None
    leerstand_zusatzkosten: float | None = None  # nicht erstattete BK bei Leerstand (U)
    mea: float | None = None  # Miteigentumsanteil, z. B. 85/1000 -> 85
    etage: int | None = None  # 0 = Erdgeschoss, -1 = Souterrain
    aussenflaeche: str | None = None  # "Balkon" | "Terrasse" | "Garten" | "keine"; None = unbekannt
    notiz: str | None = None

    @property
    def ist_kaltmiete(self) -> float | None:
        """IST-Nettokaltmiete; ``None``, wenn nicht ableitbar."""
        if self.ist_miete is None:
            return None
        if self.mietart == RentType.KALT:
            return self.ist_miete
        if self.mietart == RentType.WARM:
            if self.nebenkosten_vorauszahlung is None:
                return None
            return self.ist_miete - self.nebenkosten_vorauszahlung
        return self.ist_miete  # UNKLAR: nur als Annahme, wird gewarnt


class SpecialLevy(BaseModel):
    beschreibung: str
    betrag_gesamt_weg: float | None = None
    anteil_objekt: float | None = None  # tatsächlicher Anteil laut Verteilungsschlüssel
    beschlossen: bool = False
    hypothetisch: bool = True
    faellig: date | None = None


class Investitionsmassnahme(BaseModel):
    """Geplante Sanierungs- oder Modernisierungsmaßnahme (Maßnahmenplan, gespeichert mit dem Objekt).

    ``kosten``: Schätzung in heutigen Preisen ohne Puffer (der Kostenpuffer kommt aus den Annahmen dazu);
    ``jahr``: Prognosejahr (1 = erstes Jahr), bezahlt aus Eigenmitteln in diesem Jahr; ``mietsteigerung_monat``
    und ``einsparung_jahr`` wirken ab dem Folgejahr. ``steuer``: "erhaltung" (sofort abziehbar) oder
    "herstellung" (über die AfA, erhöht den Objektwert um die Kosten).
    """

    name: str = "Maßnahme"
    kosten: float | None = Field(default=None, ge=0)
    jahr: int = Field(default=1, ge=1, le=60)
    prioritaet: str = "mittel"  # "hoch" | "mittel" | "niedrig"
    mietsteigerung_monat: float = Field(default=0.0, ge=0)  # € je Monat für das ganze Objekt, heutige Miete
    einsparung_jahr: float = Field(default=0.0, ge=0)  # € je Jahr beim Eigentümer (z. B. Energie, Wartung)
    energieeinsparung_kwh: float | None = Field(default=None, ge=0)  # kWh je Jahr, nur zur Information
    steuer: str = "erhaltung"  # "erhaltung" | "herstellung"


class Property(BaseModel):
    name: str = "Neues Objekt"
    url: str | None = None
    listing_id: str | None = None
    abrufdatum: date | None = None
    adresse: str | None = None
    plz: str | None = None
    ort: str | None = None
    bundesland: str | None = None
    lat: float | None = None
    lon: float | None = None

    kaufpreis: float | None = None
    provisionsfrei: bool = False
    provision_quote: float | None = None  # inkl. USt, Dezimal (0.0357)
    provision_mindestbetrag: float | None = None
    provision_fest: float | None = None  # fester Betrag laut Inserat
    weitere_erwerbskosten: float = 0.0  # ausdrücklich bekannte weitere Kosten
    inventar_kaufpreis: float | None = None  # separat ausgewiesen (keine GrESt)

    baujahr: int | None = None
    sanierung: str | None = None
    heizung: str | None = None
    energieklasse: str | None = None
    energiekennwert: float | None = None  # kWh/(m²a)
    stellplaetze: int | None = None
    letzte_modernisierung: int | None = None  # Jahr der letzten größeren Modernisierung (Details: Freitext sanierung)
    gesamtetagen: int | None = None  # Geschosse des Hauses ohne Keller
    aufzug: bool | None = None
    grundstueck_qm: float | None = None  # Grundstücksfläche gesamt laut Grundbuch/Teilungserklärung
    erbbaurecht: bool | None = None
    denkmal: bool | None = None
    # Städtebaurecht der Gemeinde: Erhaltungs-/Milieuschutzsatzung (§ 172 BauGB), Sanierungsgebiet (§ 142 BauGB)
    erhaltungssatzung: bool | None = None
    sanierungsgebiet: bool | None = None
    rechtliche_einheiten: int | None = None
    weg_ruecklage_bestand: float | None = None
    maengel: list[str] = Field(default_factory=list)
    sonderumlagen: list[SpecialLevy] = Field(default_factory=list)
    beschreibung: str | None = None

    renovierung_sofort: float = 0.0  # gesonderter Investitionsbedarf, keine Erwerbsnebenkosten
    renovierung_finanziert: bool = True
    massnahmen: list[Investitionsmassnahme] = Field(default_factory=list)  # Maßnahmenplan über die Prognose

    angegebene_wohnflaeche_gesamt: float | None = None  # laut Inserat, für Plausibilitätsprüfung
    angegebene_miete_gesamt: float | None = None  # laut Inserat (Monat), für Plausibilitätsprüfung

    units: list[Unit] = Field(default_factory=list)
    evidence: dict[str, SourceEvidence] = Field(default_factory=dict)

    @property
    def wohnungen(self) -> list[Unit]:
        return [u for u in self.units if u.typ == UnitType.WOHNUNG]

    @property
    def anzahl_wohnungen(self) -> int:
        return len(self.wohnungen)

    @property
    def wohnflaeche(self) -> float | None:
        werte = [u.wohnflaeche for u in self.wohnungen]
        if not werte or any(w is None for w in werte):
            return self.angegebene_wohnflaeche_gesamt
        return float(sum(werte))  # type: ignore[arg-type]


class DarlehensAenderung(BaseModel):
    """Änderung ab Beginn eines Jahres (ab Jahr 2; Jahr 1 = Ausgangswerte) für Darlehen 1 oder 2.

    Leere Felder bleiben unverändert.

    ``zinssatz``: neuer Sollzins (Rate bleibt gleich, außer ``tilgung`` ist gesetzt); ``tilgung``: neue Soll-Tilgung
    in % der Restschuld (neue Rate = Restschuld × (Zins + Tilgung) / 12); ``sondertilgung``: einmalig in € am
    Jahresende, zusätzlich zur jährlichen Sondertilgung.
    """

    jahr: int = Field(ge=2, le=60)
    darlehen: int = Field(default=1, ge=1, le=2)
    zinssatz: float | None = Field(default=None, ge=0, le=0.2)
    tilgung: float | None = Field(default=None, ge=0, le=0.2)
    sondertilgung: float | None = Field(default=None, ge=0)


class Financing(BaseModel):
    sollzins: float = 0.045
    # Tilgung frei wählbar: "prozent" (Anfangstilgung p.a.), "rate" (Wunschrate €/Monat) oder
    # "laufzeit" (Volltilgung in n Jahren bei gleichbleibendem Zins)
    tilgungsmodus: str = "prozent"
    anfangstilgung: float = 0.015
    wunschrate: float | None = None
    volltilgung_jahre: int = 30
    zinsbindung_jahre: int = 10
    anschlusszins: float = 0.07
    anschluss_rate_beibehalten: bool = True  # sonst neue Anfangstilgung
    anschluss_tilgung: float = 0.02
    # "kaufpreis" (Bank finanziert P, Nebenkosten aus EK), "voll" (EK 0) oder "individuell" (EK wie eingegeben).
    # Default "individuell": gespeicherte Analysen ohne dieses Feld behalten ihr festes Eigenkapital.
    # Neue Analysen erhalten den Projektstandard aus config/defaults.json.
    finanzierungsmodus: Literal["kaufpreis", "voll", "individuell"] = "individuell"
    eigenkapital: float = 0.0  # Erwerbseigenkapital
    liquiditaetsreserve: float = 0.0  # separat, nicht Teil des Darlehens
    sondertilgung_pa: float = 0.0
    # Einmalige Finanzierungskosten, aus Eigenmitteln bezahlt (Schätzgebühr, Kontoführung, Wertgutachten …)
    finanzierungsnebenkosten: float = 0.0
    # Bereitstellungszinsen: Darlehen × Satz/Monat × Monate nach Ende der bereitstellungsfreien Zeit bis Auszahlung
    auszahlung_nach_monaten: int = Field(default=0, ge=0, le=60)
    bereitstellungszins_monat: float = Field(default=0.0025, ge=0, le=0.02)
    bereitstellungsfreie_monate: int = Field(default=3, ge=0, le=60)
    # Optionales zweites Darlehen (z. B. Renovierung/KfW)
    darlehen2_betrag: float = 0.0
    darlehen2_zins: float = 0.0
    darlehen2_tilgung: float = 0.0
    # Zins-, Tilgungs- und Sondertilgungsänderungen je Jahr und Darlehen (wie „Kennzahlen im Verlauf“)
    aenderungen: list[DarlehensAenderung] = Field(default_factory=list)


class OperatingAssumptions(BaseModel):
    mietausfall_quote: float = 0.03
    private_ruecklage_quote: float = 0.01  # p.a. vom Kaufpreis
    private_ruecklage_qm: float | None = None  # €/m² Wohnfläche p.a.; gesetzt = ersetzt die Quote vom Kaufpreis
    verwaltung_je_we: float = 35.0  # zusätzliche Mietverwaltung je WE/Monat
    verwaltung_im_hausgeld_enthalten: bool = False
    hausgeld_default_je_we: float = 60.0  # nicht umlagefähig inkl. WEG-Rücklage
    hausgeld_default_anteil_ruecklage: float = 0.5
    notar_grundbuch_quote: float = 0.02  # zusammen; Aufteilung nach erwerb.notar_anteil
    notar_quote: float | None = None  # eigener Satz Notar (überschreibt den Anteil an notar_grundbuch_quote)
    grundbuch_quote: float | None = None  # eigener Satz Grundbuchamt
    grest_quote_override: float | None = None
    provision_quote_szenario: float | None = None  # nur wenn Provision unbekannt
    unklare_miete_als_kalt: bool = True  # mit Warnung, Status "angenommen"
    sonstige_kosten_monat: float = 0.0  # z. B. Versicherung/Rechtsschutz, nicht umlagefähig
    massnahmen_puffer_quote: float = Field(default=0.15, ge=0, le=1)  # Kostenpuffer auf den Maßnahmenplan


class TaxProfile(BaseModel):
    """Persönliches Steuerprofil – wird nur lokal gespeichert."""

    veranlagung: str = "einzeln"  # "einzeln" | "zusammen"
    jahresbrutto: float | None = 68666.0
    zve_override: float | None = None
    kirchensteuerpflichtig: bool = True
    kirchensteuer_satz: float = 0.08
    gesetzlich_versichert: bool = True
    grenzsteuersatz_vereinfacht: float = 0.385
    methode: str = "vereinfacht"  # "vereinfacht" | "progressiv"
    gebaeudeanteil: float = 0.80
    afa_satz_override: float | None = None
    tarifjahr: int = 2026


class MietSchritt(BaseModel):
    """Eigene Mieterhöhung: ab Prognosejahr ``jahr`` (1 = heute) steigt die Miete um ``erhoehung`` (0,05 = +5 %).

    „Nach 3 Jahren 5 % mehr“ ist ``jahr=4``. Zwischen den Schritten bleibt die Miete gleich."""

    jahr: int = Field(ge=2, le=100)
    erhoehung: float = Field(gt=-1)


class Projection(BaseModel):
    jahre: int = 30
    mietsteigerung_pa: float = 0.015
    mietsteigerung_modus: str = "jaehrlich"  # "jaehrlich" | "stufen" | "individuell"
    mietschritte: list[MietSchritt] = Field(default_factory=list)  # nur für "individuell"
    stufen_intervall_jahre: int = 5
    stufen_erhoehung: float = 0.05
    kostensteigerung_pa: float = 0.02
    wertsteigerung_pa: float = 0.01
    startjahr: int = Field(default_factory=lambda: date.today().year)


class Assumptions(BaseModel):
    financing: Financing = Field(default_factory=Financing)
    operating: OperatingAssumptions = Field(default_factory=OperatingAssumptions)
    tax: TaxProfile = Field(default_factory=TaxProfile)
    projection: Projection = Field(default_factory=Projection)

    @model_validator(mode="after")
    def _check(self) -> Assumptions:
        f = self.financing
        if f.sollzins < 0 or f.anfangstilgung < 0:
            raise ValueError("Zins und Tilgung dürfen nicht negativ sein")
        if not 0 <= self.tax.gebaeudeanteil <= 1:
            raise ValueError("Gebäudeanteil muss zwischen 0 und 1 liegen")
        return self


class Scenario(BaseModel):
    name: str
    beschreibung: str = ""
    property: Property
    assumptions: Assumptions


class AnalysisRecord(BaseModel):
    """Gespeicherte, versionierte Analyse."""

    id: int | None = None
    model_version: str
    app_version: str
    erstellt: str
    property: Property
    assumptions: Assumptions
    ergebnisse: dict
