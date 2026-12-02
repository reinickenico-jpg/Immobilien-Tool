"""Optionales Geocoding über OpenStreetMap Nominatim (Nutzungsrichtlinie: max. 1 Anfrage/s,
eindeutiger User-Agent, Ergebnisse cachen). Es wird nur die Objektadresse übertragen –
keine persönlichen Daten."""

from __future__ import annotations

import time

from .storage import Storage

NOMINATIM = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "eigentum-kaufen-mvp/0.1 (lokale Einzelanwendung)"
_last_call = 0.0


def geocode(query: str, storage: Storage | None = None, timeout: float = 10.0) -> tuple[float, float, str] | None:
    global _last_call
    q = query.strip()
    if not q:
        return None
    if storage:
        hit = storage.geocache_get(q)
        if hit:
            return hit
    import requests

    wait = 1.1 - (time.time() - _last_call)
    if wait > 0:
        time.sleep(wait)
    _last_call = time.time()
    try:
        r = requests.get(
            NOMINATIM,
            params={"q": q, "format": "json", "limit": 1, "countrycodes": "de"},
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
        )
        r.raise_for_status()
        data = r.json()
    except Exception:  # noqa: BLE001 – Netzwerkfehler sollen die App nie abbrechen
        return None
    if not data:
        return None
    lat, lon, disp = float(data[0]["lat"]), float(data[0]["lon"]), data[0].get("display_name", q)
    if storage:
        storage.geocache_put(q, lat, lon, disp)
    return lat, lon, disp
