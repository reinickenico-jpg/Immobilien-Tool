"""Unterlagen-Paket für claude.ai: alle PDFs eines Objekts zu wenigen Dateien zusammenfassen.

Der kostenlose KI-Weg läuft über das eigene Claude-Abo: Der Nutzer lädt die Unterlagen bei claude.ai hoch und fügt
die Antwort wieder ein. Damit dabei keine Datei vergessen wird, fasst das Tool alle abgelegten PDFs (auch
eingescannte) zu einer oder wenigen PDFs zusammen – mit Lesezeichen je Originaldatei. Bilder, Word- und
Excel-Dateien werden als Liste genannt, damit der Nutzer sie zusätzlich anhängt.

Es wird nichts hochgeladen oder verschickt; das Tool erzeugt nur die Dateien zum Herunterladen.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field

from .config import load_defaults

STANDARD_MAX_SEITEN = 100  # claude.ai liest PDFs bis etwa 100 Seiten vollständig samt Bildern (Scans)
STANDARD_MAX_MB = 30  # Größenlimit je Datei bei claude.ai


@dataclass
class Paket:
    teile: list[tuple[str, bytes]] = field(default_factory=list)  # (Dateiname, PDF)
    seiten: int = 0
    enthalten: list[str] = field(default_factory=list)
    zusaetzlich: list[str] = field(default_factory=list)  # bitte selbst anhängen (Bilder, Word, Excel …)
    fehler: list[str] = field(default_factory=list)  # nicht lesbar (beschädigt, verschlüsselt, zu groß)


def _grenzen() -> tuple[int, int]:
    cfg = load_defaults().get("ki_paket", {})
    return int(cfg.get("max_seiten_je_pdf", STANDARD_MAX_SEITEN)), int(cfg.get("max_mb_je_pdf", STANDARD_MAX_MB))


def erstellen(dateien: list[tuple[str, bytes]], name: str = "Unterlagen") -> Paket:
    """Fasst die PDFs zusammen; je Teil höchstens ``max_seiten_je_pdf`` Seiten und ``max_mb_je_pdf`` MB.

    Eine einzelne Datei wird nie auf zwei Teile aufgeteilt, außer sie ist allein schon zu lang."""
    from pypdf import PdfReader, PdfWriter
    from pypdf.errors import PdfReadError

    max_seiten, max_mb = _grenzen()
    max_bytes = max_mb * 1024 * 1024
    paket = Paket()
    gruppen: list[list[tuple[str, PdfReader, range, int]]] = [[]]
    seiten_gruppe = bytes_gruppe = 0
    for dateiname, daten in dateien:
        if not dateiname.lower().endswith(".pdf"):
            paket.zusaetzlich.append(dateiname)
            continue
        if len(daten) > max_bytes:
            paket.fehler.append(f"{dateiname}: größer als {max_mb} MB – bitte einzeln hochladen.")
            continue
        try:
            reader = PdfReader(io.BytesIO(daten))
            if reader.is_encrypted:
                reader.decrypt("")
            n = len(reader.pages)
        except (PdfReadError, ValueError, OSError, NotImplementedError) as exc:
            paket.fehler.append(f"{dateiname}: nicht lesbar ({type(exc).__name__}) – bitte einzeln hochladen.")
            continue
        if n == 0:
            continue
        for start in range(0, n, max_seiten):  # nur überlange Dateien werden geteilt
            stueck = range(start, min(n, start + max_seiten))
            anteil = len(daten) * len(stueck) // n
            if gruppen[-1] and (seiten_gruppe + len(stueck) > max_seiten or bytes_gruppe + anteil > max_bytes):
                gruppen.append([])
                seiten_gruppe = bytes_gruppe = 0
            gruppen[-1].append((dateiname, reader, stueck, n))
            seiten_gruppe += len(stueck)
            bytes_gruppe += anteil
        paket.enthalten.append(dateiname)
        paket.seiten += n
    gruppen = [g for g in gruppen if g]
    for i, gruppe in enumerate(gruppen, start=1):
        writer = PdfWriter()
        for dateiname, reader, stueck, n in gruppe:
            erste = len(writer.pages)
            for s in stueck:
                writer.add_page(reader.pages[s])
            titel = dateiname if len(stueck) == n else f"{dateiname} (Seiten {stueck.start + 1}–{stueck.stop})"
            writer.add_outline_item(title=titel, page_number=erste)
        puffer = io.BytesIO()
        writer.write(puffer)
        teil = f" Teil {i} von {len(gruppen)}" if len(gruppen) > 1 else ""
        paket.teile.append((f"{name}{teil}.pdf", puffer.getvalue()))
    return paket
