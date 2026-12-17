"""Extraktion von Inseratsdaten aus URL oder eingefügtem Text.

Sicherheitsgrundsätze:
- Webseiteninhalt ist *untrusted data*. Er wird nur geparst, nie als Anweisung ausgeführt.
- Keine Umgehung von Zugangssperren, Captchas oder Login. Bei Blockade -> Fallback: Text/Exposé einfügen.
- Jeder extrahierte Wert erhält Quelle, Abrufdatum, Textauszug und Status.
- Es werden keine persönlichen Parameter an Inseratsanbieter übertragen.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date
from urllib.parse import urlparse

from . import begriffe
from .config import BUNDESLAENDER
from .models import Property, RentType, SourceEvidence, Status, Unit, UnitType
from .plz import bundesland_aus_plz

USER_AGENT = "Mozilla/5.0 (compatible; eigentum-kaufen-mvp/0.1; private Einzelabfrage)"

PORTAL_ID_PATTERNS = [
    ("immobilienscout24", re.compile(r"/expose/(\d+)")),
    ("immowelt", re.compile(r"/expose/([\w-]+)")),
    ("kleinanzeigen", re.compile(r"/s-anzeige/[^/]+/(\d+)")),
    ("immonet", re.compile(r"/angebot/(\d+)")),
    ("ohne-makler", re.compile(r"/immobilie/(\d+)")),
]


def links_aus_text(text: str | None) -> list[str]:
    """Links aus einem Eingabefeld (einer pro Zeile, auch mit Leerzeichen getrennt), ohne Dubletten."""
    links: list[str] = []
    for teil in (text or "").split():
        teil = teil.strip().strip(",;<>\"'")
        if teil.lower().startswith(("http://", "https://")) and teil not in links:
            links.append(teil)
    return links


def listing_id_from_url(url: str) -> str | None:
    try:
        u = urlparse(url)
    except ValueError:
        return None
    host = (u.hostname or "").replace("www.", "")
    for name, pat in PORTAL_ID_PATTERNS:
        if name in host:
            m = pat.search(u.path)
            if m:
                return f"{name}:{m.group(1)}"
    return f"{host}:{u.path.rstrip('/')}" if host else None


# ---------------------------------------------------------------------------
# Zahlenparser (deutsch)
# ---------------------------------------------------------------------------


MIO = re.compile(r"\s*(?:Mio\.?|Millionen)(?!\w)", re.I)
TSD = re.compile(r"\s*(?:Tsd\.?|T€|TEUR)(?!\w)", re.I)


def parse_de_number(s: str) -> float | None:
    """'1.234,56' -> 1234.56 ; '79.000' -> 79000 ; '3,57' -> 3.57 ; '1234.5' -> 1234.5 ; '1,2 Mio' -> 1200000"""
    faktor = 1.0
    for muster, f in ((MIO, 1e6), (TSD, 1e3)):
        if m := muster.search(s):
            s, faktor = s[: m.start()], f
            break
    s = s.strip().replace("\xa0", "").replace(" ", "").replace("€", "").replace("EUR", "")
    if not s:
        return None
    if faktor != 1.0:
        wert = parse_de_number(s)
        return None if wert is None else wert * faktor
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


STELLPLATZ_MIETE_MAX = 300  # €/Monat; darüber eher keine Stellplatzmiete (Fehlparse)
MWST = 0.19  # Umsatzsteuer auf Maklerprovision (§ 12 UStG)
NUM = r"(\d{1,3}(?:[.\s]\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)"
# Zwischen Bezeichnung und Wert: Text ohne Ziffern, höchstens ein Zeilenumbruch. Aus Portalen kopierte Daten
# stehen oft als „Kaufpreis⏎89.000 €“ untereinander.
SEP = r"[^\d\n]{0,30}(?:\n[^\d\n]{0,15})?"
_B = begriffe.muster  # Suchbegriff mit allen Synonymen und Schreibweisen (siehe begriffe.py)


@dataclass
class Extracted:
    property: Property
    evidence: list[SourceEvidence] = field(default_factory=list)
    hinweise: list[str] = field(default_factory=list)
    erfolgreich: bool = False
    rohtext_laenge: int = 0


FIELD_PATTERNS: list[tuple[str, str]] = [
    ("kaufpreis", rf"(?:{_B('kaufpreis')}|Kaufspreis)(?![\w-]*faktor){SEP}{NUM}\s*(?:€|EUR|Euro)?"),
    ("wohnflaeche", rf"(?<![\w-]){_B('wohnflaeche')}{SEP}{NUM}\s*(?:m²|m2|qm)"),
    ("nutzflaeche", rf"Nutzfl(?:ä|ae)che{SEP}{NUM}\s*(?:m²|m2|qm)"),
    # Zimmer: Wert direkt hinter der Bezeichnung (sonst greift „2-Zimmer-Wohnung … Straße 12“) oder „2-Zimmer“
    ("zimmer", rf"\bZimmer(?:anzahl)?[ \t:]*\n?[ \t]*{NUM}"),
    ("zimmer_vorn", r"\b(\d{1,2}(?:[.,]5)?)[ \t-]*Zimmer"),
    ("baujahr", rf"(?<![\w-]){_B('baujahr')}{SEP}(\d{{4}})"),
    (
        "provision",
        rf"{_B('provision')}[^\d\n]{{0,40}}(?:\n[^\d\n]{{0,15}})?"
        r"(\d{1,2}(?:[.,]\d{1,2})?)\s*%",
    ),
    ("provisionsfrei", r"\b(provisionsfrei|keine Käuferprovision|ohne Makler(?:provision)?)\b"),
    ("mindestprovision", rf"(?:mindestens|Mindestprovision|min\.){SEP}{NUM}\s*(?:€|EUR|Euro)"),
    ("hausgeld", rf"{_B('hausgeld')}{SEP}{NUM}\s*(?:€|EUR|Euro)?"),  # Wohngeld = Hausgeld (WEG-Sprache)
    ("hausgeld_nu", rf"nicht[\s-]umlagef(?:ä|ae)hig{SEP}{NUM}\s*(?:€|EUR|Euro)"),
    # „davon ca. 171,00 € nicht umlagefähig“ – Zahl vor der Angabe; PDFs trennen Wörter oft („nich t“)
    ("hausgeld_nu_vorn", rf"davon\s*(?:ca\.?\s*)?{NUM}\s*(?:€|EUR|Euro)\s*nich\s?t[\s-]*umlage\s?f(?:ä|ae)hig"),
    # Stellplatz: Kaufpreisanteil und Miete (PDF-Trennung „Stel lplatz“)
    ("kaufpreis_stellplatz", rf"{NUM}\s*(?:€|EUR|Euro)\s*für\s*(?:den\s*)?(?:TG-?\s*)?Stel\s?l\s?platz"),
    ("miete_stellplatz", rf"(?m)^\s*(?:SP|Stellplatz|TG-?Stellplatz|Garage)\b[ \t:]*{NUM}\s*(?:€|EUR|Euro)"),
    (
        "mieteinnahmen",
        rf"\b(?:Mieteinnahmen|Ist-?Miete|{_B('kaltmiete')}|Miete(?=\s+(?:monatlich|mtl)))(?:\s*\(?(?:Ist|IST|p\.?\s?M\.?|monatlich|mtl\.?)\)?)?{SEP}{NUM}\s*(?:€|EUR|Euro)",
    ),
    (
        "mieteinnahmen_jahr",
        rf"(?:{_B('jahreskaltmiete')}|(?:Mieteinnahmen|{_B('kaltmiete')}|Miete)\s*(?:p\.?\s?a\.?|pro Jahr|jährlich))"
        rf"{SEP}{NUM}\s*(?:€|EUR|Euro)",
    ),
    ("soll_miete", rf"(?:Soll-?Miete|Mieteinnahmen\s*\(?Soll\)?){SEP}{NUM}\s*(?:€|EUR|Euro)"),
    (
        "energieklasse",
        r"(?:Energieeffizienzklasse|Effizienzklasse|Energieklasse)[^\w\n]{0,10}\n?[^\w\n]{0,5}([A-H]\+?)(?![\w+])",
    ),
    ("energiekennwert", rf"(?:Endenergie(?:bedarf|verbrauch)|Energiekennwert){SEP}{NUM}\s*kWh"),
    ("heizung", r"(?:Heizungsart|Heizung|Befeuerung|Energieträger)[:\s]{1,5}([A-Za-zÄÖÜäöüß\-/ ]{3,40})"),
    # Zahl und Wort in derselben Zeile; sonst wird „… 95,00⏎WE 2“ (Tabelle) zu „0 Einheiten“
    ("einheiten", r"(?<![\d.,])([1-9]\d{0,2})[ \t]*(?:Wohneinheiten|Wohnungen|WE\b)"),
    # Ort nur innerhalb der Zeile (früher rutschte die nächste Zeile mit hinein: „Hohenstein-Ernstthal Kaufpreis“)
    (
        "plz_ort",
        r"\b(\d{5})[ \t]+([A-ZÄÖÜ][a-zäöüß]+(?:(?:-|[ \t](?:an[ \t]der[ \t]|am[ \t]|im[ \t]|bei[ \t])?)[A-ZÄÖÜ][a-zäöüß]+)*)",
    ),
    (
        "adresse",
        r"([A-ZÄÖÜ][\wäöüß.\-]*(?:[ \t-][A-ZÄÖÜa-zäöüß][\wäöüß.\-]*)*?"
        r"(?i:straße|strasse|str\.|weg|allee|platz|gasse|ring|damm|ufer|chaussee|steig|hof|markt)"
        r"[ \t]+\d{1,4}[ \t]?[a-zA-Z]?)(?=[ \t]*(?:,|\n|$|\d{5}))",
    ),
    ("stellplaetze", r"(\d{1,2})\s*(?:Stellpl(?:ä|ae)tze?|Garagen?|Tiefgaragenstellpl(?:ä|ae)tze?)"),
    ("vermietet", r"\b(vollvermietet|voll vermietet|vermietet|bezugsfrei|leerstehend|Leerstand)\b"),
    ("denkmal", r"\b(Denkmal(?:schutz)?|denkmalgeschützt)\b"),
    ("erbbaurecht", r"\b(Erbbaurecht|Erbpacht)\b"),
]


_JAEHRLICH = re.compile(r"p\.?\s*a\.?(?!\w)|pro\s+Jahr|j(?:ä|ae)hrlich|/\s*Jahr|im\s+Jahr|\bJahres", re.I)
_SOLL = re.compile(r"\b(?:Soll|potenziell|möglich|erzielbar|geplant|Markt|Ziel)", re.I)
_JE_QM = re.compile(r"(?:pro|je|/)\s*(?:m²|m2|qm|Quadratmeter)", re.I)
UMFELD_ZEICHEN = 15  # Zeichen vor und nach einem Treffer (gleiche Zeile) für „p. a.“, „Soll“ oder „/m²“


def _umfeld(text: str, m: re.Match) -> str:
    """Treffer plus wenige Zeichen davor und danach, ohne über die Zeile hinauszugehen."""
    vor = text[max(m.start() - UMFELD_ZEICHEN, 0) : m.start()].rsplit("\n", 1)[-1]
    nach = text[m.end() : m.end() + UMFELD_ZEICHEN].split("\n", 1)[0]
    return vor + m.group(0) + nach


def _passt(key: str, text: str, m: re.Match) -> bool:
    """Treffer verwerfen, die nur ähnlich heißen: Kaufpreis je m², Soll-Miete statt Ist-Miete."""
    if key == "kaufpreis":
        return not _JE_QM.search(_umfeld(text, m))
    if key == "mieteinnahmen":
        return not _SOLL.search(_umfeld(text, m).split(m.group(1))[0])
    return True


def _snippet(text: str, m: re.Match, width: int = 60) -> str:
    a, b = max(m.start() - width // 2, 0), min(m.end() + width // 2, len(text))
    return re.sub(r"\s+", " ", text[a:b]).strip()


def _explicit_cold_rents(text: str) -> list[tuple[float, str]]:
    """Nur ausdrücklich bezeichnete Kaltmieten; Jahreswerte normalisieren."""
    label = rf"(?:{_B('jahreskaltmiete')}|{_B('kaltmiete')})"
    period = r"(?:p\.?\s*a\.?|jährlich|pro Jahr|im Jahr|/Jahr|monatlich|mtl\.?|p\.?\s*m\.?|pro Monat|/Monat)"
    pattern = rf"\b(?P<label>{label})\s*(?P<period>{period})?\s*[:=]?\s*{NUM}\s*(?:€|EUR|Euro)\s*(?P<suffix>{period})?"
    result = []
    for m in re.finditer(pattern, text, re.IGNORECASE):
        context = text[max(0, m.start() - 45) : m.start()]
        if re.search(r"(?:Soll|potenziell|möglich|erzielbar|geplant|Markt|Ziel)[\s-]*$", context, re.I):
            continue
        amount = parse_de_number(m.group(3))
        if amount is None:
            continue
        unit = (m.group("period") or m.group("suffix") or "").lower()
        if re.fullmatch(_B("jahreskaltmiete"), m.group("label"), re.I) or re.search(r"jahr|jähr|p\.?\s*a", unit):
            amount /= 12
        result.append((amount, m.group(0)))
    return result


def num_text(wert: float) -> str:
    return f"{wert:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".").removesuffix(",00")


_WFL_ZEILE = re.compile(r"(?i)\b(?:Wohnung|ETW|Whg\.?|ges\.\s*W\.?|Wfl\.?)")
_WFL_MIN, _WFL_MAX = 15, 400  # m² je Wohnung; außerhalb eher Grundstück, Gesamtanlage oder Fehlparse


def _wohnflaeche_ohne_bezeichnung(text: str) -> tuple[float, str] | None:
    """„Wohnung … ca. 88,5 m²“: nur wenn alle solchen Angaben übereinstimmen (sonst lieber keine Annahme)."""
    werte: dict[float, str] = {}
    for zeile in text.splitlines():
        if not _WFL_ZEILE.search(zeile):
            continue
        for m in re.finditer(rf"{NUM}\s*(?:m²|m2|qm)\b", zeile):
            v = parse_de_number(m.group(1))
            if v is not None and _WFL_MIN <= v <= _WFL_MAX:
                werte.setdefault(round(v, 1), re.sub(r"\s+", " ", zeile).strip()[:120])
    if len(werte) != 1:
        return None
    return next(iter(werte.items()))


# „Adresse Musterweg 7“: die Bezeichnung davor gehört nicht zur Adresse
_ADRESS_BEZEICHNUNG = re.compile(r"^(?:Adresse|Anschrift|Lage|Standort)\b[ \t:]*(?=\S)")


def _adresse_aus_objektzeile(text: str) -> tuple[str, str] | None:
    """Adresse aus „Objekt Ort – Stadtteil, Musterstraße 15“; Schreibweise ohne PDF-Trennung bevorzugen."""
    zeile = re.search(r"(?im)^[ \t]*Objekt(?:adresse|anschrift)?\b[ \t:]*([^\n]+)", text)
    if not zeile:
        return None
    muster = FIELD_PATTERNS[[k for k, _ in FIELD_PATTERNS].index("adresse")][1]
    m = re.search(muster, zeile.group(1).rstrip() + "\n", re.MULTILINE)
    if not m:
        return None
    kandidat = re.sub(r"[ \t]+", " ", m.group(1)).strip()
    alle = {re.sub(r"[ \t]+", " ", x.group(1)).strip() for x in re.finditer(muster, text, re.MULTILINE)}
    gleich = [a for a in alle if a.replace(" ", "") == kandidat.replace(" ", "")] or [kandidat]
    return min(gleich, key=lambda a: (a.count(" "), a)), re.sub(r"\s+", " ", zeile.group(0)).strip()[:160]


# Städtebaurecht im Exposé: „liegt im Sanierungsgebiet“, „Milieuschutzgebiet“; Verneinung in derselben Zeile davor
_BAURECHT_MUSTER = {
    "erhaltungssatzung": r"Erhaltungs(?:satzung|gebiet)|Milieuschutz\w*|soziale[nm]?\s+Erhaltungs\w*",
    "sanierungsgebiet": r"Sanierungs(?:gebiet|vermerk|satzung)",
}
_VERNEINUNG = re.compile(r"\b(?:kein\w*|nicht|außerhalb)\b", re.IGNORECASE)


def _baurecht(text: str) -> dict[str, tuple[bool, str]]:
    """Erhaltungssatzung/Sanierungsgebiet: (Wert, Beleg). Widersprüchliche Angaben → kein Wert (nicht raten)."""
    out: dict[str, tuple[bool, str]] = {}
    for feld, muster in _BAURECHT_MUSTER.items():
        werte: dict[bool, str] = {}
        for m in re.finditer(muster, text, re.IGNORECASE):
            zeilenanfang = text.rfind("\n", 0, m.start()) + 1
            davor = text[max(zeilenanfang, m.start() - 40) : m.start()]
            werte.setdefault(not _VERNEINUNG.search(davor), _snippet(text, m))
        if len(werte) == 1:
            ((wert, beleg),) = werte.items()
            out[feld] = (wert, beleg)
    return out


def _stellplatz_trennen(prop, units, n, num, found, ev, hinweise, quelle, abruf) -> None:  # noqa: ANN001, PLR0913
    """Stellplatz getrennt ausweisen: Kaufpreisanteil als Hinweis/Beleg, Miete als eigene Einheit (nur bei 1 WE)."""
    kp_sp = num("kaufpreis_stellplatz")
    if kp_sp and prop.kaufpreis and kp_sp < prop.kaufpreis:
        ev.append(
            SourceEvidence(
                feld="kaufpreis_stellplatz",
                wert=str(kp_sp),
                status=Status.BELEGT,
                quelle=quelle,
                abrufdatum=abruf,
                auszug=found["kaufpreis_stellplatz"][1],
            )
        )
        hinweise.append(
            f"Kaufpreis enthält {num_text(kp_sp)} € für den Stellplatz (Wohnung {num_text(prop.kaufpreis - kp_sp)} €) – "
            "im Kaufvertrag getrennt ausweisen lassen."
        )
    sp_miete = num("miete_stellplatz")
    if n != 1 or not units or sp_miete is None or not 0 < sp_miete < STELLPLATZ_MIETE_MAX:
        return
    we = units[0]
    monat = num("mieteinnahmen")
    if we.ist_miete is not None and monat is not None and abs(we.ist_miete - (monat + sp_miete)) < 1:
        we.ist_miete = monat  # Jahresmiete enthielt den Stellplatz – Wohnung und Stellplatz trennen
        hinweise[:] = [h for h in hinweise if not h.startswith("Miete als Jahreswert")]
    units.append(
        Unit(
            bezeichnung="Stellplatz",
            typ=UnitType.STELLPLATZ,
            vermietet=we.vermietet,
            ist_miete=sp_miete,
            mietart=RentType.UNKLAR,
        )
    )
    ev.append(
        SourceEvidence(
            feld="Stellplatz.ist_miete",
            wert=str(sp_miete),
            status=Status.BELEGT,
            quelle=quelle,
            abrufdatum=abruf,
            auszug=found["miete_stellplatz"][1],
        )
    )


def extract_from_text(text: str, quelle: str = "eingefügter Text", abruf: date | None = None) -> Extracted:
    """Regelbasierte Extraktion. Liefert Werte nur mit Beleg (Textauszug)."""
    from .textaufbereitung import mit_tabellen, tabellen_einheiten

    text = mit_tabellen(text)  # PDF-Artefakte glätten, Mieterlisten als eindeutige Sätze anhängen
    abruf = abruf or date.today()
    prop = Property(name="Importiertes Objekt", abrufdatum=abruf)
    ev: list[SourceEvidence] = []
    hinweise: list[str] = []
    found: dict[str, tuple[str, str]] = {}
    jaehrlich: dict[str, bool] = {}
    nach_wert: dict[
        str, str
    ] = {}  # Text direkt hinter dem Wert (für „Mio.“)  # Wert als Jahresbetrag angegeben (p. a., jährlich …)
    for key, pat in FIELD_PATTERNS:
        matches = [m for m in re.finditer(pat, text, flags=re.IGNORECASE) if _passt(key, text, m)]
        if not matches:
            continue
        if key == "kaufpreis":
            nach_wert[key] = text[matches[0].end(1) : matches[0].end(1) + UMFELD_ZEICHEN]
        if key in ("hausgeld", "mieteinnahmen"):
            jaehrlich[key] = bool(_JAEHRLICH.search(_umfeld(text, matches[0])))
        vals = {m.group(1) for m in matches}
        m = matches[0]
        status = Status.BELEGT
        if len(vals) > 1 and key not in ("vermietet", "plz_ort", "heizung", "denkmal", "erbbaurecht", "zimmer_vorn"):
            status = Status.WIDERSPRUECHLICH
            hinweise.append(
                f"{key}: mehrere unterschiedliche Werte gefunden ({', '.join(sorted(vals))[:120]}) – prüfen."
            )
        found[key] = (m.group(1), _snippet(text, m))
        ev.append(
            SourceEvidence(
                feld=key, wert=m.group(1), status=status, quelle=quelle, abrufdatum=abruf, auszug=_snippet(text, m)
            )
        )

    def num(key: str) -> float | None:
        return parse_de_number(found[key][0]) if key in found else None

    prop.kaufpreis = num("kaufpreis")
    if prop.kaufpreis is not None and "kaufpreis" in nach_wert:
        # „1,2 Mio. €“ / „890 T€“: Einheit steht hinter der Zahl
        if MIO.match(nach_wert["kaufpreis"]):
            prop.kaufpreis *= 1e6
        elif TSD.match(nach_wert["kaufpreis"]):
            prop.kaufpreis *= 1e3
    if prop.kaufpreis is None:
        prices = list(re.finditer(rf"(?im)^\s*{NUM}\s*(?:€|EUR)\s*(?:VB)?\s*$", text))
        candidates = {parse_de_number(m.group(1)) for m in prices}
        candidates = {v for v in candidates if v is not None and v >= 10000}
        if len(candidates) == 1:
            prop.kaufpreis = candidates.pop()
            ev.append(
                SourceEvidence(
                    feld="kaufpreis",
                    wert=str(prop.kaufpreis),
                    status=Status.ANGENOMMEN,
                    quelle=quelle,
                    abrufdatum=abruf,
                    hinweis="Einziger freistehender Preis ab 10.000 EUR; bestätigen.",
                )
            )
    if prop.kaufpreis is not None and prop.kaufpreis < 1000:
        hinweise.append("Kaufpreis < 1.000 € erkannt – vermutlich Fehlparse, verworfen.")
        prop.kaufpreis = None
    wfl = num("wohnflaeche")
    if wfl is None:
        treffer = _wohnflaeche_ohne_bezeichnung(text)
        if treffer:
            wfl, auszug = treffer
            ev.append(
                SourceEvidence(
                    feld="wohnflaeche",
                    wert=str(wfl),
                    status=Status.ANGENOMMEN,
                    quelle=quelle,
                    abrufdatum=abruf,
                    auszug=auszug,
                    hinweis="Fläche ohne die Bezeichnung „Wohnfläche“ gefunden – bestätigen.",
                )
            )
            hinweise.append(f"Wohnfläche {num_text(wfl)} m² aus „{auszug[:60]}“ übernommen – bitte prüfen.")
    prop.angegebene_wohnflaeche_gesamt = wfl
    if "provisionsfrei" in found:
        prop.provisionsfrei = True
    elif "provision" in found:
        q = num("provision")
        if q is not None and re.search(
            r"zzgl\.?\s*(?:der\s+)?(?:gesetzl\w*\s+)?(?:19\s*%\s*)?(?:MwSt|USt)", found["provision"][1]
        ):
            q = round(q * (1 + MWST), 2)  # „4 % zzgl. 19 % MwSt.“ → 4,76 % brutto, so zahlt es der Käufer
            brutto = f"{q:.2f}".replace(".", ",")
            hinweise.append(f"Provision netto zzgl. MwSt. erkannt – brutto {brutto} % übernommen.")
        prop.provision_quote = q / 100 if q is not None else None
    prop.provision_mindestbetrag = num("mindestprovision")
    if "baujahr" in found:
        prop.baujahr = int(found["baujahr"][0])
    if "energieklasse" in found:
        prop.energieklasse = found["energieklasse"][0].upper()
    prop.energiekennwert = num("energiekennwert")
    if "heizung" in found:
        prop.heizung = found["heizung"][0].strip()
    if "plz_ort" in found:
        plz_ort = re.search(FIELD_PATTERNS[[k for k, _ in FIELD_PATTERNS].index("plz_ort")][1], text)
        if plz_ort:
            prop.plz, prop.ort = plz_ort.group(1), plz_ort.group(2)
    if "adresse" in found:
        adr = re.search(FIELD_PATTERNS[[k for k, _ in FIELD_PATTERNS].index("adresse")][1], text, re.MULTILINE)
        if adr:
            prop.adresse = _ADRESS_BEZEICHNUNG.sub("", adr.group(1).strip())
    if "stellplaetze" in found:
        prop.stellplaetze = int(found["stellplaetze"][0])
    if "denkmal" in found:
        prop.denkmal = True
    if "erbbaurecht" in found:
        prop.erbbaurecht = True
    objekt_adresse = _adresse_aus_objektzeile(text)
    if objekt_adresse:
        # Makler-Datenblätter: oben steht der Briefkopf des Maklers/der Verwaltung, das Objekt in der Zeile „Objekt …“
        prop.adresse, auszug = objekt_adresse
        hinweise[:] = [h for h in hinweise if not h.startswith("adresse:")]
        ev[:] = [e for e in ev if e.feld != "adresse"]
        ev.append(
            SourceEvidence(
                feld="adresse", wert=prop.adresse, status=Status.BELEGT, quelle=quelle, abrufdatum=abruf, auszug=auszug
            )
        )
    # längste Namen zuerst und ohne Bindestrich danach: sonst wird „Sachsen-Anhalt“ als „Sachsen“ erkannt
    for bl in sorted(BUNDESLAENDER, key=len, reverse=True):
        if re.search(rf"\b{re.escape(bl)}(?![-\w])", text):
            prop.bundesland = bl
            ev.append(SourceEvidence(feld="bundesland", wert=bl, status=Status.BELEGT, quelle=quelle, abrufdatum=abruf))
            break
    if prop.bundesland is None and (bl_plz := bundesland_aus_plz(prop.plz)):
        prop.bundesland = bl_plz
        ev.append(
            SourceEvidence(
                feld="bundesland",
                wert=bl_plz,
                status=Status.ANGENOMMEN,
                quelle=quelle,
                abrufdatum=abruf,
                hinweis=f"aus PLZ {prop.plz} abgeleitet (PLZ-Gebiete folgen nicht exakt den Landesgrenzen)",
            )
        )
        hinweise.append(f"Bundesland {bl_plz} aus PLZ {prop.plz} abgeleitet – bitte prüfen (Grunderwerbsteuer).")

    n = int(found["einheiten"][0]) if "einheiten" in found else 1
    tabelle_we = tabellen_einheiten(text)
    if "einheiten" not in found and len(tabelle_we) > 1:
        n = len(tabelle_we)
        hinweise.append(f"{n} Einheiten aus der Mieterliste (Tabelle) erkannt – bitte prüfen.")
    if n > 50:
        hinweise.append(f"{n} Einheiten erkannt – unplausibel, auf 1 gesetzt.")
        n = 1
    miete = num("mieteinnahmen")
    miete_jahr = num("mieteinnahmen_jahr")
    if miete_jahr is None and miete is not None and jaehrlich.get("mieteinnahmen"):
        miete_jahr = miete
    if miete_jahr is not None:
        miete = miete_jahr / 12
        hinweise.append("Miete als Jahreswert erkannt und durch 12 geteilt – prüfen.")
    cold = _explicit_cold_rents(text)
    cold_values = {round(value, 6) for value, _ in cold}
    if len(cold_values) == 1 and n == 1:
        miete = cold[0][0]
    elif cold:
        miete = None
    vermiet_txt = found.get("vermietet", ("", ""))[0].lower()
    vermietet: bool | None = None
    if vermiet_txt in ("vermietet", "vollvermietet", "voll vermietet"):
        vermietet = True
    elif vermiet_txt in ("bezugsfrei", "leerstehend", "leerstand"):
        vermietet = False
    if n > 1 and re.search(r"\b(?:bezugsfrei|leerstehend|Leerstand|unvermietet|nicht vermietet)\b", text, re.I):
        vermietet = None
        hinweise.append("Mögliche Teilvermietung – Vermietungsstatus je Einheit prüfen.")
    hg = num("hausgeld")
    if hg is not None and jaehrlich.get("hausgeld"):
        hg /= 12
        hinweise.append("Hausgeld als Jahreswert erkannt und durch 12 geteilt – prüfen.")
    hg_nu = num("hausgeld_nu")
    if hg_nu is None:
        hg_nu = num("hausgeld_nu_vorn")
    soll = num("soll_miete")
    zimmer = num("zimmer") if "zimmer" in found else num("zimmer_vorn")
    if zimmer is not None and not 0.5 <= zimmer <= 20:
        zimmer = None
    units = []
    for i in range(n):
        units.append(
            Unit(
                bezeichnung=f"WE {i + 1}",
                wohnflaeche=(wfl / n) if (wfl and n == 1) else None,
                vermietet=vermietet,
                ist_miete=(miete / n) if miete is not None else None,
                mietart=RentType.KALT if cold and len(cold_values) == 1 and n == 1 else RentType.UNKLAR,
                soll_miete=(soll / n) if soll is not None else None,
                hausgeld_gesamt=(hg / n) if hg is not None else None,
                hausgeld_nicht_umlagefaehig=hg_nu if n == 1 else None,
                zimmer=zimmer if n == 1 else None,
            )
        )
    if n > 1:
        # Nur explizit nummerierte Einheiten zuordnen, niemals nach Reihenfolge raten.
        blocks = list(re.finditer(r"(?im)^\s*(?:WE|Wohnung|Wohneinheit)\s*(\d+)\b", text))
        assigned: dict[str, tuple[float | None, str]] = {}
        for j, block in enumerate(blocks):
            part = text[block.end() : blocks[j + 1].start() if j + 1 < len(blocks) else len(text)]
            values = _explicit_cold_rents(part)
            flaeche = re.search(rf"{NUM}\s*(?:m²|m2|qm)", part)
            zi = re.search(r"(\d{1,2}(?:[.,]5)?)[ \t-]*(?:Zimmer|Zi\.)", part)
            nr = int(block.group(1))
            if 1 <= nr <= n:
                if flaeche:
                    units[nr - 1].wohnflaeche = parse_de_number(flaeche.group(1))
                if zi:
                    units[nr - 1].zimmer = parse_de_number(zi.group(1))
            if len({round(v, 6) for v, _ in values}) == 1:
                key = block.group(1)
                value = values[0][0]
                if key in assigned and assigned[key][0] != value:
                    assigned[key] = (None, part)
                else:
                    assigned[key] = (value, part)
        for unit in units:
            unit.ist_miete = None
        bekannt = {k: (v, teil) for k, (v, teil) in assigned.items() if v is not None}
        if len(assigned) == n and len(bekannt) == n:
            for unit, (key, (miete_we, part)) in zip(units, bekannt.items()):
                unit.bezeichnung = f"WE {key}"
                unit.ist_miete = miete_we
                unit.mietart = RentType.KALT
                unit.vermietet = True if miete_we > 0 else None
                ev.append(
                    SourceEvidence(
                        feld=f"WE {key}.ist_miete",
                        wert=str(miete_we),
                        status=Status.BELEGT,
                        quelle=quelle,
                        abrufdatum=abruf,
                        auszug=part[:300],
                    )
                )
            miete = sum(v for v, _ in bekannt.values())
            # Einzelmieten sind eindeutig zugeordnet – die „mehrere Werte“-Warnung zur Miete ist dann überholt
            hinweise[:] = [h for h in hinweise if not h.startswith("mieteinnahmen:")]
            if miete_jahr is not None:
                if abs(miete_jahr / 12 - miete) <= 1:
                    hinweise.append("Jahresmiete passt zur Summe der Einzelmieten.")
                else:
                    hinweise.append(
                        f"Jahresmiete {miete_jahr:,.0f} € ≠ 12 × Summe der Einzelmieten ({miete * 12:,.0f} €) – prüfen."
                    )
        else:
            hinweise.append("Einzelmieten nicht vollständig eindeutig zugeordnet – bitte ergänzen.")
    elif len(cold_values) > 1:
        hinweise.append("Mehrere unterschiedliche Kaltmieten gefunden – Miete bitte prüfen und eintragen.")
    _stellplatz_trennen(prop, units, n, num, found, ev, hinweise, quelle, abruf)
    for feld, (wert, beleg) in _baurecht(text).items():
        setattr(prop, feld, wert)
        ev.append(
            SourceEvidence(
                feld=feld,
                wert="ja" if wert else "nein",
                status=Status.BELEGT,
                quelle=quelle,
                abrufdatum=abruf,
                auszug=beleg,
            )
        )
    if miete is not None:
        prop.angegebene_miete_gesamt = miete
        if any(u.mietart == RentType.UNKLAR for u in units if u.ist_miete is not None):
            hinweise.append("Mietart (kalt/warm) aus Text nicht sicher bestimmbar – als 'unklar' markiert.")
    prop.units = units
    prop.evidence = {e.feld: e for e in ev}
    erfolgreich = prop.kaufpreis is not None
    if not erfolgreich:
        hinweise.append(
            "Kaufpreis nicht gefunden – bitte Exposé-Text, PDF-Inhalt oder Screenshots-Daten manuell ergänzen."
        )
    return Extracted(prop, ev, hinweise, erfolgreich, len(text))


def _jsonld_texts(soup) -> list[str]:  # noqa: ANN001
    out = []
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
        except (json.JSONDecodeError, TypeError):
            continue
        out.append(json.dumps(data, ensure_ascii=False))
    return out


def html_to_text(html: str) -> tuple[str, str | None]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(strip=True) if soup.title else None
    ld = _jsonld_texts(soup)
    for t in soup(["script", "style", "noscript", "svg"]):
        t.decompose()
    text = soup.get_text("\n", strip=True)
    metas = [
        str(m.get("content") or "")
        for m in soup.find_all("meta")
        if m.get("name") in ("description",) or str(m.get("property") or "").startswith("og:")
    ]
    return "\n".join([text, *metas, *ld]), title


def fetch_url(url: str, timeout: float = 15.0) -> Extracted:
    """Ruft eine öffentlich erreichbare Inseratsseite ab. Keine Umgehung von Sperren."""
    import requests

    from .betrieb import einstellungen as betrieb_einstellungen
    from .betrieb import url_pruefen

    abruf = date.today()
    lid = listing_id_from_url(url)
    grund = url_pruefen(url)
    if grund:
        return Extracted(Property(url=url, listing_id=lid, abrufdatum=abruf), [], [grund], False, 0)
    max_bytes = int(float(betrieb_einstellungen().get("max_seite_mb", 5)) * 1024 * 1024)
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": USER_AGENT, "Accept-Language": "de-DE,de;q=0.9"},
            timeout=timeout,
            allow_redirects=True,
            stream=True,
        )
        ziel = url_pruefen(resp.url) if resp.url and resp.url != url else None
        if ziel:  # Weiterleitung ins lokale Netz
            resp.close()
            return Extracted(Property(url=url, listing_id=lid, abrufdatum=abruf), [], [ziel], False, 0)
        inhalt = resp.raw.read(max_bytes + 1, decode_content=True) if hasattr(resp, "raw") and resp.raw else b""
        if len(inhalt) > max_bytes:
            resp.close()
            return Extracted(
                Property(url=url, listing_id=lid, abrufdatum=abruf),
                [],
                ["Seite zu groß für den Abruf – bitte Exposé-Text einfügen."],
                False,
                0,
            )
        if inhalt:
            resp._content = inhalt  # noqa: SLF001 – begrenzter Inhalt statt unbegrenztem resp.text
    except requests.RequestException as exc:
        p = Property(url=url, listing_id=lid, abrufdatum=abruf)
        return Extracted(
            p, [], [f"Seite nicht erreichbar ({type(exc).__name__}). Bitte Exposé-Text einfügen."], False, 0
        )
    blocked = resp.status_code in (401, 403, 429, 503) or "captcha" in resp.text[:20000].lower()
    if resp.status_code >= 400 or blocked:
        p = Property(url=url, listing_id=lid, abrufdatum=abruf)
        return Extracted(
            p,
            [],
            [
                f"Abruf blockiert oder fehlgeschlagen (HTTP {resp.status_code}). "
                "Zugangssperren werden nicht umgangen – bitte Exposé-Text oder Daten manuell einfügen."
            ],
            False,
            0,
        )
    text, title = html_to_text(resp.text)
    ex = extract_from_text(text, quelle=url, abruf=abruf)
    ex.property.url = url
    ex.property.listing_id = lid
    if title:
        ex.property.name = title[:120]
    return ex


def pdf_text(daten: bytes, max_seiten: int = 60) -> str:
    """Text aus einem Exposé-PDF (ohne KI). Gescannte PDFs liefern ggf. keinen Text – dann KI-Auslese nutzen."""
    from .textaufbereitung import pdf_lesen

    return pdf_lesen(daten, max_seiten=max_seiten).text
