"""How the tiles are arranged, per kind of screen, as the front end (public/layout.js) saves it.

One value in the store, {"wide": {...}, "medium": {...}, "narrow": {...}}; a screen that isn't there arranges
itself. Every open dashboard draws what's saved here, so anything odd is turned away before it's stored.
"""

from __future__ import annotations

import math
import threading

from .store import Store

KEY = "layout"
SCREENS = ("wide", "medium", "narrow")
MAX_COLUMNS = 5
MAX_TILES = 80
MAX_ID = 200
MAX_DAYS = 7


def _tile_id(value: object) -> str:
    if not isinstance(value, str) or not 0 < len(value) <= MAX_ID:
        raise ValueError("a tile needs a name")
    return value


def _number(value: object, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"not a number between {low} and {high}")
    return round(float(value), 4)


def _tile(value: object) -> dict:
    if not isinstance(value, dict):
        raise ValueError("a tile's settings are an object")
    tile: dict = {}
    if isinstance(value.get("min"), bool):  # false: always open, also when it's tight
        tile["min"] = value["min"]
    if value.get("hidden") is True:
        tile["hidden"] = True
    if value.get("h") is not None:
        tile["h"] = _number(value["h"], 0.02, 1)
    return tile


def clean(layout: object) -> dict | None:
    """The layout with only what's known and sensible in it; None when that's nothing. ValueError if it's wrong."""
    if layout is None:
        return None
    if not isinstance(layout, dict):
        raise ValueError("a layout is an object")
    result: dict = {}

    columns = layout.get("columns")
    if columns is not None:
        if not isinstance(columns, list) or not 1 <= len(columns) <= MAX_COLUMNS or not all(isinstance(c, list) for c in columns):
            raise ValueError("columns are lists of tiles")
        ids = [_tile_id(tile) for column in columns for tile in column]
        if len(ids) > MAX_TILES or len(set(ids)) != len(ids):
            raise ValueError("too many tiles, or one twice")
        result["columns"] = [list(column) for column in columns]
    elif layout.get("count") is not None:
        result["count"] = int(_number(layout["count"], 1, MAX_COLUMNS))

    widths = layout.get("widths")
    if widths is not None:
        if not isinstance(widths, list) or not 1 <= len(widths) <= MAX_COLUMNS:
            raise ValueError("widths are a list")
        result["widths"] = [_number(w, 0.05, 1) for w in widths]

    tiles = {} if layout.get("tiles") is None else layout["tiles"]
    if not isinstance(tiles, dict) or len(tiles) > MAX_TILES:
        raise ValueError("tiles are an object")
    kept = {_tile_id(key): _tile(value) for key, value in tiles.items()}
    if any(kept.values()):
        result["tiles"] = {key: value for key, value in kept.items() if value}

    if layout.get("days") is not None:
        result["days"] = int(_number(layout["days"], 1, MAX_DAYS))
    return result or None


class Layouts:
    def __init__(self, store: Store) -> None:
        self._store = store
        self._lock = threading.Lock()

    def all(self) -> dict[str, dict]:
        saved = self._store.get(KEY) or {}
        return {screen: saved[screen] for screen in SCREENS if saved.get(screen)}

    def put(self, screen: str, layout: object) -> dict[str, dict]:
        """Save one screen's layout, or forget it (None); returns them all."""
        if screen not in SCREENS:
            raise ValueError(f"unknown screen {screen}")
        cleaned = clean(layout)
        with self._lock:
            layouts = self.all()
            layouts.pop(screen, None)
            if cleaned:
                layouts[screen] = cleaned
            self._store.set(KEY, layouts)
        return layouts
