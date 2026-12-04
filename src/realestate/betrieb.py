"""Betrieb und Datenschutz (Roadmap #22): Sicherung, Wiederherstellung, Migration, Neuberechnung, sichere Eingaben.

- **Sicherung:** eine ZIP-Datei mit einer konsistenten Kopie der Datenbank (SQLite-Backup-API, auch bei offener
  Verbindung), den hochgeladenen Dokumenten und einem Manifest (Versionen, Prüfsummen, Zeilenzahlen).
- **Prüfung (Restore-Test):** Die Sicherung wird in einen Testordner entpackt. Geprüft werden Prüfsummen, die
  SQLite-Integrität und die Zeilenzahlen laut Manifest. Die echten Daten bleiben dabei unberührt.
- **Wiederherstellung:** Zuerst wird automatisch der aktuelle Stand gesichert, dann ersetzt die Sicherung die
  Daten.
- **Migration:** nur ergänzend (neue Tabellen/Spalten). Vorher wird automatisch gesichert. ``PRAGMA user_version``
  hält den Schema-Stand fest. Ältere App-Versionen können die Datenbank weiter öffnen.
- **Neuberechnung:** Gespeicherte Analysen bleiben unverändert. Zum Vergleich werden sie mit den aktuellen
  Parametern neu gerechnet.
- **Sichere Eingaben:** Dateinamen ohne Pfadanteile. URLs nur http(s) und keine Adressen im lokalen Netz. Feste
  Größengrenzen.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import shutil
import socket
import sqlite3
import tempfile
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from . import __version__
from .config import load_defaults, model_version

SCHEMA_VERSION = 2
MANIFEST = "manifest.json"
DB_NAME = "immo.sqlite"
DOK_ORDNER = "dokumente"

# Schema-Stand → SQL, das von Stand-1 auf Stand hebt. Nur ADD COLUMN / CREATE TABLE, nie umbenennen oder löschen.
MIGRATIONEN: dict[int, list[str]] = {
    1: [],  # Ausgangsstand 0.8.0: Tabellen aus storage.SCHEMA
    2: [  # Preisüberwachung (Roadmap #15)
        "CREATE TABLE IF NOT EXISTS preisverlauf (id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL, "
        "datum TEXT NOT NULL, preis REAL, url TEXT, titel TEXT, ort TEXT, plz TEXT, wohnflaeche REAL, "
        "zimmer REAL, quelle TEXT, property_id INTEGER)",
        "CREATE INDEX IF NOT EXISTS idx_preisverlauf_key ON preisverlauf(key)",
        "CREATE TABLE IF NOT EXISTS beobachtung_ereignisse (id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "datum TEXT NOT NULL, art TEXT NOT NULL, key TEXT NOT NULL, text TEXT NOT NULL, url TEXT, "
        "gelesen INTEGER NOT NULL DEFAULT 0)",
    ],
}


def einstellungen() -> dict:
    return load_defaults().get("datensicherung", {})


# --- Sicherung -------------------------------------------------------------------------


def _sha256(pfad: Path) -> str:
    h = hashlib.sha256()
    with pfad.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


def _zeilen(db_pfad: Path) -> dict[str, int]:
    con = sqlite3.connect(str(db_pfad))
    try:
        tabellen = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        return {
            t: con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            for t in sorted(tabellen)
            if not t.startswith("sqlite_")
        }
    finally:
        con.close()


def sicherung_erstellen(
    quelle: sqlite3.Connection | Path,
    daten_ordner: Path,
    ziel_ordner: Path | None = None,
    anlass: str = "manuell",
    jetzt: datetime | None = None,
) -> Path:
    """Erstellt ``sicherung_JJJJMMTT_HHMMSS_<anlass>.zip`` und räumt alte Sicherungen auf."""
    jetzt = jetzt or datetime.now()
    ziel_ordner = ziel_ordner or daten_ordner / "sicherungen"
    ziel_ordner.mkdir(parents=True, exist_ok=True)
    anlass = re.sub(r"[^a-z0-9-]", "", anlass.lower())[:30] or "manuell"
    ziel = ziel_ordner / f"sicherung_{jetzt:%Y%m%d_%H%M%S}_{anlass}.zip"
    n = 2
    while ziel.exists():  # zwei Sicherungen in derselben Sekunde überschreiben sich nicht
        ziel = ziel_ordner / f"sicherung_{jetzt:%Y%m%d_%H%M%S}_{anlass}-{n}.zip"
        n += 1
    with tempfile.TemporaryDirectory() as tmp:
        kopie = Path(tmp) / DB_NAME
        dst = sqlite3.connect(str(kopie))
        src = quelle if isinstance(quelle, sqlite3.Connection) else sqlite3.connect(str(quelle))
        try:
            src.backup(dst)  # konsistent auch bei offener Verbindung
        finally:
            dst.close()
            if not isinstance(quelle, sqlite3.Connection):
                src.close()
        dateien = {DB_NAME: kopie}
        dok = daten_ordner / DOK_ORDNER
        if dok.is_dir():
            for f in sorted(dok.rglob("*")):
                if f.is_file():
                    dateien[f"{DOK_ORDNER}/{f.relative_to(dok).as_posix()}"] = f
        manifest = {
            "erstellt": jetzt.isoformat(timespec="seconds"),
            "anlass": anlass,
            "app_version": __version__,
            "model_version": model_version(),
            "schema_version": schema_version_von(kopie),
            "zeilen": _zeilen(kopie),
            "dateien": {name: _sha256(p) for name, p in dateien.items()},
        }
        with zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED) as z:
            for name, p in dateien.items():
                z.write(p, name)
            z.writestr(MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=2))
    aufraeumen(ziel_ordner, int(einstellungen().get("sicherungen_behalten", 10)))
    return ziel


def sicherungen(ordner: Path) -> list[Path]:
    """Neueste zuerst."""
    return sorted(ordner.glob("sicherung_*.zip"), reverse=True) if ordner.is_dir() else []


def aufraeumen(ordner: Path, behalten: int) -> list[Path]:
    weg = sicherungen(ordner)[max(behalten, 1) :]
    for p in weg:
        p.unlink(missing_ok=True)
    return weg


def auto_sicherung_faellig(ordner: Path, jetzt: datetime | None = None, tage: int | None = None) -> bool:
    """True, wenn die letzte Sicherung älter als ``auto_sicherung_tage`` ist (oder es keine gibt)."""
    jetzt = jetzt or datetime.now()
    tage = tage if tage is not None else int(einstellungen().get("auto_sicherung_tage", 7))
    if tage <= 0:
        return False
    alle = sicherungen(ordner)
    if not alle:
        return True
    m = re.match(r"sicherung_(\d{8}_\d{6})", alle[0].name)
    if not m:
        return True
    return (jetzt - datetime.strptime(m.group(1), "%Y%m%d_%H%M%S")).days >= tage


@dataclass
class Pruefbericht:
    ok: bool
    manifest: dict
    fehler: list[str] = field(default_factory=list)
    zeilen: dict[str, int] = field(default_factory=dict)


def _sicher_entpacken(z: zipfile.ZipFile, ziel: Path) -> None:
    """Entpackt nur Einträge innerhalb von ``ziel`` (Schutz gegen ``../``-Pfade in manipulierten ZIPs)."""
    basis = ziel.resolve()
    max_bytes = int(einstellungen().get("sicherung_max_mb", 2000)) * 1024 * 1024
    if sum(i.file_size for i in z.infolist()) > max_bytes:
        raise ValueError("Sicherung ist größer als erlaubt – Datei prüfen.")
    for info in z.infolist():
        pfad = (ziel / info.filename).resolve()
        if not pfad.is_relative_to(basis):
            raise ValueError(f"Unzulässiger Pfad in der Sicherung: {info.filename}")
    z.extractall(ziel)


def sicherung_pruefen(zip_pfad: Path) -> Pruefbericht:
    """Restore-Test in einem temporären Ordner – die echten Daten bleiben unberührt."""
    try:
        with zipfile.ZipFile(zip_pfad) as z, tempfile.TemporaryDirectory() as tmp:
            if MANIFEST not in z.namelist():
                return Pruefbericht(False, {}, ["Kein Manifest – keine Sicherung dieses Tools."])
            manifest = json.loads(z.read(MANIFEST))
            ziel = Path(tmp)
            _sicher_entpacken(z, ziel)
            fehler = []
            for name, soll in manifest.get("dateien", {}).items():
                p = ziel / name
                if not p.is_file():
                    fehler.append(f"Datei fehlt: {name}")
                elif _sha256(p) != soll:
                    fehler.append(f"Prüfsumme falsch: {name}")
            db = ziel / DB_NAME
            zeilen: dict[str, int] = {}
            if db.is_file():
                con = sqlite3.connect(str(db))
                try:
                    if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                        fehler.append("Datenbank beschädigt (integrity_check).")
                finally:
                    con.close()
                zeilen = _zeilen(db)
                for t, n in manifest.get("zeilen", {}).items():
                    if zeilen.get(t) != n:
                        fehler.append(f"Tabelle {t}: {zeilen.get(t)} statt {n} Zeilen.")
            else:
                fehler.append("Datenbank fehlt in der Sicherung.")
            neuer = manifest.get("schema_version", 0) > SCHEMA_VERSION
            if neuer:
                fehler.append(
                    f"Sicherung stammt von einer neueren Version (Schema {manifest['schema_version']}) – "
                    "bitte zuerst das Programm aktualisieren."
                )
            return Pruefbericht(not fehler, manifest, fehler, zeilen)
    except (zipfile.BadZipFile, ValueError, json.JSONDecodeError, sqlite3.DatabaseError) as exc:
        return Pruefbericht(False, {}, [f"Sicherung nicht lesbar: {exc}"])


def wiederherstellen(
    zip_pfad: Path, daten_ordner: Path, aktuelle_db: sqlite3.Connection | Path, schliessen: Callable[[], None]
) -> tuple[Pruefbericht, Path | None]:
    """Prüft, sichert den aktuellen Stand und ersetzt dann Datenbank und Dokumente.

    ``schliessen`` muss die offene Verbindung der App schließen, bevor die Datei ersetzt wird.
    Rückgabe: (Prüfbericht, Pfad der Sicherung des alten Stands).
    """
    bericht = sicherung_pruefen(zip_pfad)
    if not bericht.ok:
        return bericht, None
    vorher = sicherung_erstellen(aktuelle_db, daten_ordner, anlass="vor-wiederherstellung")
    schliessen()
    with zipfile.ZipFile(zip_pfad) as z, tempfile.TemporaryDirectory() as tmp:
        ziel = Path(tmp)
        _sicher_entpacken(z, ziel)
        shutil.copy2(ziel / DB_NAME, daten_ordner / DB_NAME)
        dok_neu = ziel / DOK_ORDNER
        dok_alt = daten_ordner / DOK_ORDNER
        if dok_alt.exists():
            shutil.rmtree(dok_alt)
        if dok_neu.is_dir():
            shutil.copytree(dok_neu, dok_alt)
    return bericht, vorher


# --- Migration -------------------------------------------------------------------------


def schema_version_von(db: sqlite3.Connection | Path) -> int:
    con = db if isinstance(db, sqlite3.Connection) else sqlite3.connect(str(db))
    try:
        return int(con.execute("PRAGMA user_version").fetchone()[0])
    finally:
        if not isinstance(db, sqlite3.Connection):
            con.close()


def migrieren(
    con: sqlite3.Connection, sichern: Callable[[], Path | None] | None = None, ziel: int = SCHEMA_VERSION
) -> list[int]:
    """Hebt das Schema schrittweise an. Vor der ersten Änderung wird ``sichern()`` aufgerufen.

    Eine neuere Datenbank (von einer neueren App-Version) bleibt unverändert. Ergänzende Änderungen stören
    ältere Versionen nicht.
    """
    stand = schema_version_von(con)
    schritte = [v for v in sorted(MIGRATIONEN) if stand < v <= ziel]
    if not schritte:
        return []
    if sichern is not None and stand > 0:
        sichern()
    for v in schritte:
        for sql in MIGRATIONEN[v]:
            if not re.match(r"^\s*(CREATE TABLE|ALTER TABLE \w+ ADD COLUMN|CREATE INDEX)", sql, re.I):
                raise ValueError(f"Migration {v} ist nicht rein ergänzend: {sql[:60]}")
            con.execute(sql)
        con.execute(f"PRAGMA user_version = {v}")
    con.commit()
    return schritte


# --- Neuberechnung ---------------------------------------------------------------------

VERGLEICH = [
    ("bruttorendite", "Bruttorendite"),
    ("cf_vor_monat", "CF vor Steuern / Monat"),
    ("cf_nach_monat", "CF nach Steuern / Monat"),
    ("steuerergebnis", "Steuerergebnis V+V"),
    ("dscr_vor", "DSCR"),
    ("erwerbskosten", "Erwerbskosten"),
]


@dataclass
class Neuberechnung:
    analyse_id: int
    modell_alt: str
    modell_neu: str
    zeilen: list[dict]  # Kennzahl, gespeichert, neu, Differenz

    @property
    def geaendert(self) -> bool:
        return any(z["differenz"] not in (None, 0) and abs(z["differenz"]) > 1e-6 for z in self.zeilen)


def neu_berechnen(analyse: dict, rechnen: Callable[[str, str], dict]) -> Neuberechnung:
    """Vergleicht eine gespeicherte Analyse mit einer Neuberechnung (gleiche Objektdaten und Annahmen).

    ``rechnen(property_json, assumptions_json)`` liefert die neue Zusammenfassung. Sie wird von außen übergeben,
    damit das Modul den Rechenkern nicht selbst importiert.
    """
    alt = json.loads(analyse["results_json"]).get("zusammenfassung", {})
    neu = rechnen(analyse["property_json"], analyse["assumptions_json"])
    zeilen = []
    for key, name in VERGLEICH:
        a, n = alt.get(key), neu.get(key)
        d = n - a if isinstance(a, int | float) and isinstance(n, int | float) else None
        zeilen.append({"kennzahl": name, "key": key, "gespeichert": a, "neu": n, "differenz": d})
    return Neuberechnung(int(analyse["id"]), analyse.get("model_version", "?"), model_version(), zeilen)


# --- Sichere Eingaben ------------------------------------------------------------------

_VERBOTEN = re.compile(r'[\x00-\x1f<>:"/\\|?*]')
_RESERVIERT = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


def sicherer_dateiname(name: str, ersatz: str = "dokument") -> str:
    """Nur der Dateiname, ohne Pfadanteile oder Steuerzeichen, auch unter Windows gültig."""
    basis = re.split(r"[\\/]", name or "")[-1]
    basis = _VERBOTEN.sub("_", basis).strip(" .")
    stamm = basis.split(".")[0].lower()
    if not basis or stamm in _RESERVIERT:
        basis = f"{ersatz}_{basis}" if basis else ersatz
    if len(basis) > 120:
        stamm, punkt, endung = basis.rpartition(".")
        basis = (stamm[: 120 - len(endung) - 1] + "." + endung) if punkt and len(endung) <= 10 else basis[:120]
    return basis


def dokument_zu_gross(daten: bytes) -> str | None:
    grenze = float(einstellungen().get("max_dokument_mb", 25))
    if len(daten) > grenze * 1024 * 1024:
        return f"Datei größer als {grenze:g} MB – bitte verkleinern oder nur die relevanten Seiten hochladen."
    return None


def url_pruefen(url: str, aufloesen: Callable[[str], list[str]] | None = None) -> str | None:
    """None = erlaubt, sonst der Grund. Blockt Nicht-HTTP(S) und Ziele im lokalen/privaten Netz (SSRF-Schutz)."""
    try:
        teile = urlparse(url.strip())
    except ValueError:
        return "Adresse nicht lesbar."
    if teile.scheme not in ("http", "https"):
        return "Nur Adressen mit http:// oder https:// werden abgerufen."
    host = teile.hostname
    if not host:
        return "Adresse ohne Server."
    if teile.username or teile.password:
        return "Adressen mit Zugangsdaten werden nicht abgerufen."
    if host == "localhost" or host.endswith((".local", ".internal", ".localhost")):
        return "Lokale Adressen werden nicht abgerufen."
    aufloesen = aufloesen or _aufloesen
    try:
        ips = aufloesen(host)
    except OSError:
        return None  # nicht auflösbar → der Abruf scheitert ohnehin mit verständlicher Meldung
    for ip in ips:
        try:
            a = ipaddress.ip_address(ip)
        except ValueError:
            continue
        if a.is_private or a.is_loopback or a.is_link_local or a.is_reserved or a.is_multicast or a.is_unspecified:
            return "Adressen im lokalen oder privaten Netz werden nicht abgerufen."
    return None


def _aufloesen(host: str) -> list[str]:
    return list({str(i[4][0]) for i in socket.getaddrinfo(host, None)})
