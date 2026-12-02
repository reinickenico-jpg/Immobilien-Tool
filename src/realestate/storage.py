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
from .config import ROOT, model_version
from .models import Assumptions, Property

DEFAULT_DB = ROOT / "data" / "local" / "immo.sqlite"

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
    status TEXT DEFAULT 'in Prüfung',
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
CREATE TABLE IF NOT EXISTS kv (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


class Storage:
    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path else DEFAULT_DB
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(SCHEMA)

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
                return int(cur.lastrowid)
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
        return [dict(r) for r in rows]

    def set_status(self, property_id: int, status: str, notes: str | None = None) -> None:
        with self.tx() as c:
            c.execute(
                "UPDATE properties SET status=?, notes=COALESCE(?, notes) WHERE id=?", (status, notes, property_id)
            )

    def delete_property(self, property_id: int) -> None:
        with self.tx() as c:
            c.execute("DELETE FROM properties WHERE id=?", (property_id,))
            c.execute("DELETE FROM checklist WHERE property_id=?", (property_id,))
            c.execute("DELETE FROM comparables WHERE property_id=?", (property_id,))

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
            return int(cur.lastrowid)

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
        return [dict(r) for r in self._conn.execute(q).fetchall()]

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

    def kv_get(self, key: str, default: Any = None) -> Any:
        r = self._conn.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        return json.loads(r["value"]) if r else default

    def kv_set(self, key: str, value: Any) -> None:
        with self.tx() as c:
            c.execute("INSERT OR REPLACE INTO kv VALUES (?,?)", (key, json.dumps(value, default=str)))
