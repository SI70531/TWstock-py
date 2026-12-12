"""Small JSON store for what the user enters: watchlists, holdings, cash, simulated trades, journal, events, settings.
Locally the files live in data/; in the browser in /mnt, which stlite keeps in the browser's storage (IndexedDB)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path("/mnt") if sys.platform == "emscripten" else Path(__file__).resolve().parent.parent / "data"


def _path(name: str) -> Path:
    return ROOT / f"{name}.json"


def get(name: str, default=None):
    try:
        return json.loads(_path(name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def put(name: str, value) -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    _path(name).write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")


def prefs() -> dict:
    """Trading costs and limits, as the original site's defaults: fee 0.1425% × discount, minimum NT$20, slippage 0.1%,
    tolerated loss 20% of assets, single-holding cap 25%; up_red = Taiwan colours (red up, green down)."""
    return {"fee": 0.1425, "disc": 1.0, "minFee": 20, "slip": 0.1, "tol": 20, "cap": 25, "up_red": True, **(get("prefs", {}) or {})}
