"""Lokale SQLite-Speicherung: Objekte, versionierte Analysen, Checklisten, Vergleichsmieten,
Preisatlas, Geocache und persönliches Profil (nur lokal, nie an Dritte)."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from . import __version__
from .betrieb import migrieren, sicherung_erstellen
from .config import model_version
from .models import Assumptions, Property
from .pfade import daten_ordner

DEFAULT_DB: Path | None = None  # None = <Datenordner>/immo.sqlite (siehe pfade.daten_ordner)

SCHEMA = """
CREATE TABLE IF NOT EXISTS properties (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    listing_id TEXT UNIQUE,
    name TEXT NOT NULL,
    url TEXT,
    created TEXT NOT NULL,
    updated TEXT NOT NULL,
    property_json TEXT NOT NULL,
    raw_json TEXT,
    status TEXT DEFAULT 'Suche/Eingang',
    notes TEXT
);
CREATE TABLE IF NOT EXISTS analyses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    property_id INTEGER NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
    created TEXT NOT NULL,
    model_version TEXT NOT NULL,
    app_version TEXT NOT NULL,
    label TEXT,
    property_json TEXT NOT NULL,
    assumptions_json TEXT NOT NULL,
    results_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS checklist (
    property_id INTEGER NOT NULL,
    item_id TEXT NOT NULL,
    done INTEGER NOT NULL DEFAULT 0,
    note TEXT,
    PRIMARY KEY (property_id, item_id)
);
CREATE TABLE IF NOT EXISTS comparables (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    property_id INTEGER,
    data_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS atlas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ort TEXT NOT NULL,
    data_json TEXT NOT NULL,
    updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS geocache (
    query TEXT PRIMARY KEY,
    lat REAL, lon REAL, display TEXT, created TEXT
);
CREATE TABLE IF NOT EXISTS marktdaten (
    key TEXT PRIMARY KEY,
    data_json TEXT NOT NULL,
    abgerufen TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS aufgaben (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    property_id INTEGER,
    titel TEXT NOT NULL,
    faellig TEXT,
    erledigt INTEGER NOT NULL DEFAULT 0,
    phase TEXT,
    quelle TEXT,
    created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS dokumente (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    property_id INTEGER NOT NULL,
    dateiname TEXT NOT NULL,
    pfad TEXT NOT NULL,
    typ TEXT,
    checklisten_id TEXT,
    hochgeladen TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS kv (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def _neue_id(cur: sqlite3.Cursor) -> int:
    """ID der eben eingefügten Zeile. Nach einem INSERT setzt sqlite3 sie immer; sonst ist es ein Programmfehler."""
    if cur.lastrowid is None:
        raise RuntimeError("Datenbank hat keine ID für die neue Zeile geliefert.")
    return int(cur.lastrowid)


class Storage:
    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path else (DEFAULT_DB or daten_ordner() / "immo.sqlite")
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(SCHEMA)
        datei = str(self.path) != ":memory:"
        migrieren(
            self._conn,
            (lambda: sicherung_erstellen(self._conn, self.path.parent, anlass="vor-migration")) if datei else None,
        )

    def close(self) -> None:
        """Verbindung schließen (z. B. vor dem Wiederherstellen einer Sicherung)."""
        self._conn.close()

    @property
    def conn(self) -> sqlite3.Connection:
        return self._conn

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        try:
            yield self._conn
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise

    # --- Objekte ------------------------------------------------------------
    def find_duplicate(self, listing_id: str | None) -> int | None:
        if not listing_id:
            return None
        row = self._conn.execute("SELECT id FROM properties WHERE listing_id = ?", (listing_id,)).fetchone()
        return int(row["id"]) if row else None

    def save_property(self, prop: Property, property_id: int | None = None, raw: dict | None = None) -> int:
        now = datetime.now().isoformat(timespec="seconds")
        pj = prop.model_dump_json()
        with self.tx() as c:
            if property_id is None:
                dup = self.find_duplicate(prop.listing_id)
                if dup is not None:
                    property_id = dup
            if property_id is None:
                cur = c.execute(
                    "INSERT INTO properties (listing_id, name, url, created, updated, property_json, raw_json) VALUES (?,?,?,?,?,?,?)",
                    (prop.listing_id, prop.name, prop.url, now, now, pj, json.dumps(raw) if raw else None),
                )
                return _neue_id(cur)
            c.execute(
                "UPDATE properties SET name=?, url=?, listing_id=?, updated=?, property_json=? WHERE id=?",
                (prop.name, prop.url, prop.listing_id, now, pj, property_id),
            )
            if raw:
                c.execute("UPDATE properties SET raw_json=? WHERE id=?", (json.dumps(raw), property_id))
            return property_id

    def load_property(self, property_id: int) -> Property | None:
        row = self._conn.execute("SELECT property_json FROM properties WHERE id=?", (property_id,)).fetchone()
        return Property.model_validate_json(row["property_json"]) if row else None

    def list_properties(self) -> list[dict]:
        rows = self._conn.execute(
            "SELECT id, name, url, listing_id, status, created, updated, property_json FROM properties ORDER BY updated DESC"
        ).fetchall()
        from .prozess import phase_normalisieren  # Phasennamen bis 0.12 beim Lesen übersetzen

        return [{**dict(r), "status": phase_normalisieren(r["status"])} for r in rows]

    def set_status(self, property_id: int, status: str, notes: str | None = None) -> None:
        with self.tx() as c:
            c.execute(
                "UPDATE properties SET status=?, notes=COALESCE(?, notes) WHERE id=?", (status, notes, property_id)
            )

    def delete_property(self, property_id: int) -> list[str]:
        """Löscht das Objekt mit allem, was dazugehört (Analysen, Aufgaben, Dokument-Einträge, Notizen je Objekt).

        Gibt die Pfade der abgelegten Dokumente zurück; die Dateien selbst löscht der Aufrufer (Dateisystem).
        Inserats-Preisverlauf bleibt erhalten, er gehört zum Inserat, nicht zum Objekt."""
        pid = int(property_id)
        pfade = [r["pfad"] for r in self._conn.execute("SELECT pfad FROM dokumente WHERE property_id=?", (pid,))]
        with self.tx() as c:
            for tabelle in ("analyses", "checklist", "comparables", "aufgaben", "dokumente"):
                c.execute(f"DELETE FROM {tabelle} WHERE property_id=?", (pid,))  # noqa: S608 – feste Tabellennamen
            c.execute("DELETE FROM kv WHERE key LIKE ?", (f"%:{pid}",))  # z. B. lage:7, dokfunde:7 (nicht lage:17)
            c.execute("DELETE FROM properties WHERE id=?", (pid,))
        return pfade

    # --- Analysen (versioniert) ---------------------------------------------
    def save_analysis(self, property_id: int, prop: Property, ass: Assumptions, results: dict, label: str = "") -> int:
        with self.tx() as c:
            cur = c.execute(
                "INSERT INTO analyses (property_id, created, model_version, app_version, label, property_json, assumptions_json, results_json)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (
                    property_id,
                    datetime.now().isoformat(timespec="seconds"),
                    model_version(),
                    __version__,
                    label,
                    prop.model_dump_json(),
                    ass.model_dump_json(),
                    json.dumps(results, default=str),
                ),
            )
            return _neue_id(cur)

    def list_analyses(self, property_id: int | None = None) -> list[dict]:
        q = "SELECT a.*, p.name FROM analyses a JOIN properties p ON p.id = a.property_id"
        args: tuple = ()
        if property_id is not None:
            q += " WHERE a.property_id = ?"
            args = (property_id,)
        q += " ORDER BY a.created DESC"
        return [dict(r) for r in self._conn.execute(q, args).fetchall()]

    def latest_analyses(self) -> list[dict]:
        q = (
            "SELECT a.*, p.name, p.status FROM analyses a JOIN properties p ON p.id=a.property_id "
            "WHERE a.id IN (SELECT MAX(id) FROM analyses GROUP BY property_id) ORDER BY a.created DESC"
        )
        from .prozess import phase_normalisieren

        return [{**dict(r), "status": phase_normalisieren(r["status"])} for r in self._conn.execute(q).fetchall()]

    # --- Checkliste ---------------------------------------------------------
    def checklist(self, property_id: int) -> dict[str, bool]:
        rows = self._conn.execute("SELECT item_id, done FROM checklist WHERE property_id=?", (property_id,)).fetchall()
        return {r["item_id"]: bool(r["done"]) for r in rows}

    def set_check(self, property_id: int, item_id: str, done: bool) -> None:
        with self.tx() as c:
            c.execute(
                "INSERT INTO checklist (property_id, item_id, done) VALUES (?,?,?) "
                "ON CONFLICT(property_id, item_id) DO UPDATE SET done=excluded.done",
                (property_id, item_id, int(done)),
            )

    # --- Vergleichsmieten ---------------------------------------------------
    def comparables(self, property_id: int | None) -> list[dict]:
        rows = self._conn.execute(
            "SELECT id, data_json FROM comparables WHERE property_id IS ?", (property_id,)
        ).fetchall()
        return [{"id": r["id"], **json.loads(r["data_json"])} for r in rows]

    def replace_comparables(self, property_id: int | None, items: list[dict]) -> None:
        with self.tx() as c:
            c.execute("DELETE FROM comparables WHERE property_id IS ?", (property_id,))
            for it in items:
                it = {k: v for k, v in it.items() if k != "id"}
                c.execute(
                    "INSERT INTO comparables (property_id, data_json) VALUES (?,?)",
                    (property_id, json.dumps(it, default=str)),
                )

    # --- Preisatlas ---------------------------------------------------------
    def atlas(self) -> list[dict]:
        return [
            {"id": r["id"], **json.loads(r["data_json"])}
            for r in self._conn.execute("SELECT id, data_json FROM atlas ORDER BY ort").fetchall()
        ]

    def replace_atlas(self, items: list[dict]) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        with self.tx() as c:
            c.execute("DELETE FROM atlas")
            for it in items:
                it = {k: v for k, v in it.items() if k != "id"}
                c.execute(
                    "INSERT INTO atlas (ort, data_json, updated) VALUES (?,?,?)",
                    (str(it.get("ort", "")), json.dumps(it, default=str), now),
                )

    # --- Geocache / KV ------------------------------------------------------
    def geocache_get(self, query: str) -> tuple[float, float, str] | None:
        r = self._conn.execute("SELECT lat, lon, display FROM geocache WHERE query=?", (query,)).fetchone()
        return (r["lat"], r["lon"], r["display"]) if r else None

    def geocache_put(self, query: str, lat: float, lon: float, display: str) -> None:
        with self.tx() as c:
            c.execute(
                "INSERT OR REPLACE INTO geocache VALUES (?,?,?,?,?)",
                (query, lat, lon, display, datetime.now().isoformat()),
            )

    # --- Marktdaten-Cache --------------------------------------------------
    def marktdaten_get(self, key: str) -> str | None:
        r = self._conn.execute("SELECT data_json FROM marktdaten WHERE key=?", (key,)).fetchone()
        return r["data_json"] if r else None

    def marktdaten_put(self, key: str, data_json: str) -> None:
        with self.tx() as c:
            c.execute(
                "INSERT OR REPLACE INTO marktdaten VALUES (?,?,?)",
                (key, data_json, datetime.now().isoformat(timespec="seconds")),
            )

    # --- Aufgaben/Fristen ----------------------------------------------------
    def add_task(
        self,
        property_id: int | None,
        titel: str,
        faellig: str | None,
        phase: str | None = None,
        quelle: str = "manuell",
    ) -> int:
        with self.tx() as c:
            dup = c.execute(
                "SELECT id FROM aufgaben WHERE property_id IS ? AND titel=? AND erledigt=0", (property_id, titel)
            ).fetchone()
            if dup:
                return int(dup["id"])
            cur = c.execute(
                "INSERT INTO aufgaben (property_id, titel, faellig, phase, quelle, created) VALUES (?,?,?,?,?,?)",
                (property_id, titel, faellig, phase, quelle, datetime.now().isoformat(timespec="seconds")),
            )
            return _neue_id(cur)

    def tasks(self, property_id: int | None = None, offen: bool | None = None) -> list[dict]:
        q = "SELECT a.*, p.name FROM aufgaben a LEFT JOIN properties p ON p.id = a.property_id WHERE 1=1"
        args: list = []
        if property_id is not None:
            q += " AND a.property_id = ?"
            args.append(property_id)
        if offen is not None:
            q += " AND a.erledigt = ?"
            args.append(0 if offen else 1)
        q += " ORDER BY a.erledigt, COALESCE(a.faellig, '9999'), a.id"
        return [dict(r) for r in self._conn.execute(q, args).fetchall()]

    def set_task_done(self, task_id: int, done: bool) -> None:
        with self.tx() as c:
            c.execute("UPDATE aufgaben SET erledigt=? WHERE id=?", (int(done), task_id))

    # --- Dokumente -----------------------------------------------------------
    def add_document(
        self, property_id: int, dateiname: str, pfad: str, typ: str | None, checklisten_id: str | None
    ) -> int:
        with self.tx() as c:
            # gleiche Datei erneut hochgeladen: die Datei wird überschrieben, also auch nur ein Eintrag
            c.execute("DELETE FROM dokumente WHERE property_id=? AND dateiname=?", (property_id, dateiname))
            cur = c.execute(
                "INSERT INTO dokumente (property_id, dateiname, pfad, typ, checklisten_id, hochgeladen) VALUES (?,?,?,?,?,?)",
                (property_id, dateiname, pfad, typ, checklisten_id, datetime.now().isoformat(timespec="seconds")),
            )
            return _neue_id(cur)

    def set_document_type(self, doc_id: int, typ: str) -> None:
        """Dokumenttyp von Hand korrigieren (z. B. Jahresabrechnung als Protokoll erkannt)."""
        with self.tx() as c:
            c.execute("UPDATE dokumente SET typ=? WHERE id=?", (typ, doc_id))

    def documents(self, property_id: int) -> list[dict]:
        rows = self._conn.execute("SELECT * FROM dokumente WHERE property_id=? ORDER BY id DESC", (property_id,))
        return [dict(r) for r in rows.fetchall()]

    # --- Preisüberwachung (Roadmap #15) ----------------------------------------
    def preis_speichern(self, a: Any) -> int:
        """Ein beobachtetes Angebot (beobachtung.Angebot) mit Datum und Preis ablegen."""
        with self.tx() as c:
            cur = c.execute(
                "INSERT INTO preisverlauf (key, datum, preis, url, titel, ort, plz, wohnflaeche, zimmer, quelle, "
                "property_id) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    a.key,
                    a.datum.isoformat(),
                    a.preis,
                    a.url,
                    a.titel,
                    a.ort,
                    a.plz,
                    a.wohnflaeche,
                    a.zimmer,
                    a.quelle,
                    a.property_id,
                ),
            )
            return _neue_id(cur)

    def preisverlauf(self, key: str | None = None) -> list[dict]:
        q = "SELECT * FROM preisverlauf"
        args: tuple[str, ...] = ()
        if key:
            q, args = q + " WHERE key=?", (key,)
        return [dict(r) for r in self._conn.execute(q + " ORDER BY datum, id", args).fetchall()]

    def ereignis_speichern(self, datum: str, art: str, key: str, text: str, url: str | None) -> int:
        with self.tx() as c:
            cur = c.execute(
                "INSERT INTO beobachtung_ereignisse (datum, art, key, text, url) VALUES (?,?,?,?,?)",
                (datum, art, key, text, url),
            )
            return _neue_id(cur)

    def ereignisse(self, nur_ungelesen: bool = False) -> list[dict]:
        q = "SELECT * FROM beobachtung_ereignisse" + (" WHERE gelesen=0" if nur_ungelesen else "")
        return [dict(r) for r in self._conn.execute(q + " ORDER BY datum DESC, id DESC").fetchall()]

    def ereignisse_gelesen(self) -> None:
        with self.tx() as c:
            c.execute("UPDATE beobachtung_ereignisse SET gelesen=1 WHERE gelesen=0")

    def kv_get(self, key: str, default: Any = None) -> Any:
        r = self._conn.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        return json.loads(r["value"]) if r else default

    def kv_set(self, key: str, value: Any) -> None:
        with self.tx() as c:
            c.execute("INSERT OR REPLACE INTO kv VALUES (?,?)", (key, json.dumps(value, default=str)))
