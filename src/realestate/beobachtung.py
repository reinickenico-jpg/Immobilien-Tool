"""Suche und Preisüberwachung (Roadmap #15) – nur über erlaubte Wege.

Woher die Angebote kommen:

- Suchauftrags-E-Mails der Portale (.eml-Datei oder kopierter Text)
- manuelle Listen (CSV: url;preis;titel;ort;flaeche;zimmer)
- gespeicherte Objekte

Das Tool ruft keine Portale automatisch ab und umgeht keine Sperren.

Was erkannt wird:

- **neu**
- **Preis gesenkt/erhöht:** gleiche Inserats-ID mit anderem Preis
- **wieder eingestellt:** neue Inserats-ID, aber gleiche Merkmale (Ort, Fläche, Zimmer) wie ein früher gesehenes
  Angebot
- **Dublette:** dasselbe Angebot in derselben Liste oder auf mehreren Portalen

Benachrichtigungen erscheinen nur in der App. Es werden keine Nachrichten verschickt.
"""

from __future__ import annotations

import csv
import email
import io
import re
from dataclasses import dataclass, field
from datetime import date
from email import policy
from urllib.parse import unquote

from .config import load_defaults
from .extract import PORTAL_ID_PATTERNS, listing_id_from_url, parse_de_number

NEU, GESENKT, ERHOEHT, WIEDER, DUBLETTE = "neu", "Preis gesenkt", "Preis erhöht", "wieder eingestellt", "Dublette"

_URL = re.compile(r"https?://[^\s<>\"')\]]+")
_PREIS = re.compile(r"(\d{1,3}(?:[.\s]\d{3})+|\d{4,7})(?:,\d{2})?\s*(?:€|EUR|Euro)", re.I)
_FLAECHE = re.compile(r"(\d{1,4}(?:,\d{1,2})?)\s*m(?:²|2|\s?qm)\b", re.I)
_ZIMMER = re.compile(r"(\d{1,2}(?:,5)?)\s*(?:Zi\.?|Zimmer)\b", re.I)
_PLZ_ORT = re.compile(r"\b(\d{5})\s+([A-ZÄÖÜ][\wäöüß.\- ]{1,40}?)(?=\s*(?:[,\n|·•]|$))", re.M)


def einstellungen() -> dict:
    return load_defaults().get("preisueberwachung", {})


@dataclass
class Angebot:
    url: str | None
    key: str
    preis: float | None
    titel: str = ""
    ort: str | None = None
    plz: str | None = None
    wohnflaeche: float | None = None
    zimmer: float | None = None
    quelle: str = ""
    datum: date = field(default_factory=date.today)
    property_id: int | None = None


@dataclass
class Ereignis:
    art: str
    angebot: Angebot
    vorher_preis: float | None = None
    vorher_key: str | None = None
    vorher_datum: date | None = None
    passt_suchprofil: bool | None = None

    @property
    def text(self) -> str:
        a = self.angebot
        was = a.titel or a.ort or a.key
        if self.art in (GESENKT, ERHOEHT) and self.vorher_preis and a.preis:
            d = a.preis - self.vorher_preis
            prozent = f"{d / self.vorher_preis * 100:+.1f}".replace(".", ",") + " %"
            return (
                f"{was}: {self.art} um {_eur(abs(d))} ({prozent}) auf {_eur(a.preis)}, vorher {_eur(self.vorher_preis)}"
            )
        if self.art == WIEDER:
            seit = f" am {self.vorher_datum:%d.%m.%Y}" if self.vorher_datum else ""
            vorher = f" für {_eur(self.vorher_preis)}" if self.vorher_preis else ""
            return f"{was}: wieder eingestellt – früher{seit}{vorher} gesehen, jetzt {_eur(a.preis)}"
        if self.art == DUBLETTE:
            return f"{was}: gleiches Angebot wie {self.vorher_key} (nur einmal gezählt)"
        return f"{was}: neu, {_eur(a.preis)}"


def _eur(x: float | None) -> str:
    return "Preis unbekannt" if x is None else f"{x:,.0f} €".replace(",", ".")


# --- Einlesen ------------------------------------------------------------------------------


def schluessel(url: str) -> str:
    """Inserats-ID auch aus Weiterleitungs-Links der Suchauftrags-Mails (ID irgendwo in der Adresse)."""
    url = unquote(unquote(url))  # Klick-Links enthalten die Zieladresse kodiert
    for name, pat in PORTAL_ID_PATTERNS:
        if name in url:
            m = pat.search(url)
            if m:
                return f"{name}:{m.group(1)}"
    return listing_id_from_url(url) or url


def _ist_inserat(url: str) -> bool:
    url = unquote(unquote(url))
    if any(name in url and pat.search(url) for name, pat in PORTAL_ID_PATTERNS):
        return True
    return bool(re.search(r"/(expose|angebot|immobilie|objekt|s-anzeige)/", url, re.I))


def text_aus_email(daten: bytes) -> str:
    """Text einer .eml-Datei. Links aus HTML bleiben als Adresse im Text erhalten."""
    msg = email.message_from_bytes(daten, policy=policy.default)
    teile = [f"Betreff: {msg.get('subject', '')}"]
    for part in msg.walk() if msg.is_multipart() else [msg]:
        typ = part.get_content_type()
        if typ == "text/html":
            teile.append(html_mit_links(part.get_content()))
        elif typ == "text/plain":
            teile.append(part.get_content())
    return "\n".join(str(t) for t in teile)


def html_mit_links(html: str) -> str:
    html = re.sub(r"<a\s[^>]*?href=[\"']([^\"']+)[\"'][^>]*>", r"\n\1\n", html, flags=re.I)
    html = re.sub(r"<(br|/p|/div|/tr|/li|/h\d)[^>]*>", "\n", html, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", html)
    text = text.replace("&nbsp;", " ").replace("&amp;", "&").replace("&euro;", "€").replace("&sup2;", "²")
    return re.sub(r"[ \t]+", " ", text)


def aus_text(text: str, quelle: str = "Text", datum: date | None = None) -> list[Angebot]:
    """Angebote aus einer Suchauftrags-Mail oder einer kopierten Ergebnisliste.

    Zu jedem Inseratslink gehört der Textblock seit dem vorherigen Inseratslink. Darin stehen in der Regel Titel,
    Preis, Fläche, Zimmer und Ort.
    """
    datum = datum or date.today()
    treffer = [(m.start(), m.end(), m.group(0).rstrip(".,;")) for m in _URL.finditer(text)]
    inserate = [t for t in treffer if _ist_inserat(t[2])]
    out: list[Angebot] = []
    gesehen: set[str] = set()
    for i, (start, ende, url) in enumerate(inserate):
        von = inserate[i - 1][1] if i else 0
        # Block: vor dem Link (Mail-Layout „Text dann Link“) – fehlt dort der Preis, auch danach suchen
        block = text[von:start]
        if not _PREIS.search(block):
            bis = inserate[i + 1][0] if i + 1 < len(inserate) else len(text)
            block = text[ende:bis]
        key = schluessel(url)
        if key in gesehen:
            continue
        gesehen.add(key)
        out.append(_aus_block(block, url, key, quelle, datum))
    return out


def _aus_block(block: str, url: str | None, key: str, quelle: str, datum: date) -> Angebot:
    sauber = _URL.sub(" ", block)
    preise = [p for p in (parse_de_number(m.group(1)) for m in _PREIS.finditer(sauber)) if p and p >= 10_000]
    fl = _FLAECHE.search(sauber)
    zi = _ZIMMER.search(sauber)
    po = _PLZ_ORT.search(sauber)
    zeilen = [z.strip() for z in sauber.splitlines() if z.strip()]
    preiszeile = next((i for i, z in enumerate(zeilen) if _PREIS.search(z)), len(zeilen))

    def titelzeile(z: str) -> bool:
        return (
            len(z) > 12
            and not _PREIS.search(z)
            and not _PLZ_ORT.search(z)
            and not z.lower().startswith(("betreff", "von:", "datum"))
        )

    # Titel steht meist direkt über der Preiszeile, nicht die Überschrift der Mail
    vorher = [z for z in zeilen[:preiszeile] if titelzeile(z)]
    titel = (vorher[-1] if vorher else next((z for z in zeilen if titelzeile(z)), ""))[:120]
    return Angebot(
        url=url,
        key=key,
        preis=max(preise) if preise else None,  # Kaufpreis ist der größte Betrag im Block (nicht Hausgeld o. Ä.)
        titel=titel,
        ort=po.group(2).strip() if po else None,
        plz=po.group(1) if po else None,
        wohnflaeche=parse_de_number(fl.group(1)) if fl else None,
        zimmer=parse_de_number(zi.group(1)) if zi else None,
        quelle=quelle,
        datum=datum,
    )


def aus_csv(text: str, quelle: str = "CSV", datum: date | None = None) -> tuple[list[Angebot], list[str]]:
    """CSV mit Kopfzeile (Trennzeichen ; oder ,): url, preis, titel, ort, plz, flaeche, zimmer, datum."""
    datum = datum or date.today()
    probe = text.splitlines()[0] if text.strip() else ""
    trenn = ";" if probe.count(";") >= probe.count(",") else ","
    out, fehler = [], []
    for n, r in enumerate(csv.DictReader(io.StringIO(text), delimiter=trenn), start=2):
        r = {(k or "").strip().lower(): (v or "").strip() for k, v in r.items()}
        url = r.get("url") or None
        if not url and not r.get("titel"):
            fehler.append(f"Zeile {n}: weder URL noch Titel – übersprungen.")
            continue
        try:
            d = date.fromisoformat(r["datum"]) if r.get("datum") else datum
        except ValueError:
            fehler.append(f"Zeile {n}: Datum „{r['datum']}“ nicht lesbar (JJJJ-MM-TT) – heutiges Datum verwendet.")
            d = datum
        out.append(
            Angebot(
                url=url,
                key=schluessel(url) if url else f"manuell:{r.get('titel')}|{r.get('ort', '')}",
                preis=parse_de_number(r.get("preis", "")) if r.get("preis") else None,
                titel=r.get("titel", ""),
                ort=r.get("ort") or None,
                plz=r.get("plz") or None,
                wohnflaeche=parse_de_number(r.get("flaeche", "")) if r.get("flaeche") else None,
                zimmer=parse_de_number(r.get("zimmer", "")) if r.get("zimmer") else None,
                quelle=quelle,
                datum=d,
            )
        )
    return out, fehler


# --- Abgleich ------------------------------------------------------------------------------


def aehnlich(a: Angebot | dict, b: Angebot | dict, cfg: dict | None = None) -> bool:
    """Gleiches Objekt? Ort/PLZ gleich, Fläche ±Toleranz, Zimmer gleich (falls bekannt). Ohne Fläche: nie."""
    c = cfg if cfg is not None else einstellungen()
    g = (lambda x, k: x.get(k)) if isinstance(a, dict) else (lambda x, k: getattr(x, k))
    h = (lambda x, k: x.get(k)) if isinstance(b, dict) else (lambda x, k: getattr(x, k))
    fa, fb = g(a, "wohnflaeche"), h(b, "wohnflaeche")
    if not fa or not fb or abs(fa - fb) > float(c.get("flaeche_toleranz_qm", 1.0)):
        return False
    ort_a = (g(a, "plz") or (g(a, "ort") or "").lower()).strip()
    ort_b = (h(b, "plz") or (h(b, "ort") or "").lower()).strip()
    if not ort_a or ort_a != ort_b:
        return False
    za, zb = g(a, "zimmer"), h(b, "zimmer")
    return not (za and zb and abs(za - zb) > 0.01)


def abgleichen(neue: list[Angebot], verlauf: list[dict], cfg: dict | None = None) -> list[Ereignis]:
    """Neue Angebote gegen den gespeicherten Preisverlauf (Zeilen mit key, preis, datum, Merkmalen).

    Unveränderte Angebote erzeugen kein Ereignis. Innerhalb einer Liste wird jedes Angebot nur einmal gezählt:
    gleicher Schlüssel, oder gleiche Merkmale auf einem anderen Portal.
    """
    c = cfg if cfg is not None else einstellungen()
    letzter: dict[str, dict] = {}
    for z in sorted(verlauf, key=lambda z: (str(z["datum"]), z.get("id", 0))):
        letzter[z["key"]] = z
    out: list[Ereignis] = []
    dieses_mal: list[Angebot] = []
    for a in neue:
        if a.key in letzter:
            alt = letzter[a.key]
            if a.preis is not None and alt.get("preis") is not None and abs(a.preis - alt["preis"]) >= 1:
                art = GESENKT if a.preis < alt["preis"] else ERHOEHT
                out.append(Ereignis(art, a, alt["preis"], a.key, _datum(alt["datum"])))
            dieses_mal.append(a)
            continue
        dub = next((d for d in dieses_mal if aehnlich(a, d, c)), None)
        if dub is not None:
            out.append(Ereignis(DUBLETTE, a, dub.preis, dub.key))
            continue
        frueher = [z for z in letzter.values() if aehnlich(a, z, c)]
        if frueher:
            z = max(frueher, key=lambda z: str(z["datum"]))
            out.append(Ereignis(WIEDER, a, z.get("preis"), z["key"], _datum(z["datum"])))
        else:
            out.append(Ereignis(NEU, a))
        dieses_mal.append(a)
    return out


def _datum(x: object) -> date | None:
    if isinstance(x, date):
        return x
    try:
        return date.fromisoformat(str(x)[:10])
    except ValueError:
        return None


def suchprofil_pruefen(a: Angebot, profil: object) -> bool | None:
    """Grobe Vorauswahl mit den Feldern, die eine Mail liefert. None = zu wenig Angaben."""
    if a.preis is None and not a.ort:
        return None
    max_kp = getattr(profil, "max_kaufpreis", None)
    if max_kp and a.preis and a.preis > max_kp:
        return False
    orte = [o.lower() for o in getattr(profil, "orte", []) or []]
    return not (orte and a.ort and not any(o in a.ort.lower() for o in orte))


def verlauf_je_angebot(verlauf: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for z in sorted(verlauf, key=lambda z: (str(z["datum"]), z.get("id", 0))):
        out.setdefault(z["key"], []).append(z)
    return out


def verarbeiten(storage: object, neue: list[Angebot], profil: object | None = None) -> list[Ereignis]:
    """Abgleich, Preisverlauf und Benachrichtigungen speichern. Unveränderte Angebote ergänzen nur den Verlauf.

    ``storage`` braucht ``preisverlauf()``, ``preis_speichern()`` und ``ereignis_speichern()``.
    """
    verlauf = storage.preisverlauf()  # type: ignore[attr-defined]
    ereignisse = abgleichen(neue, verlauf)
    dubletten = {id(e.angebot) for e in ereignisse if e.art == DUBLETTE}
    schon = {(z["key"], str(z["datum"])[:10], z.get("preis")) for z in verlauf}
    for a in neue:
        if id(a) in dubletten or (a.key, a.datum.isoformat(), a.preis) in schon:
            continue
        storage.preis_speichern(a)  # type: ignore[attr-defined]
        schon.add((a.key, a.datum.isoformat(), a.preis))
    for e in ereignisse:
        if profil is not None:
            e.passt_suchprofil = suchprofil_pruefen(e.angebot, profil)
        if e.art != DUBLETTE and e.passt_suchprofil is not False:
            storage.ereignis_speichern(  # type: ignore[attr-defined]
                e.angebot.datum.isoformat(), e.art, e.angebot.key, e.text, e.angebot.url
            )
    return ereignisse
