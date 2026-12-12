"""Five watchlists 自選1–自選5, saved to data/watchlists.json next to the app."""
from __future__ import annotations

import json
import sys
from pathlib import Path

# in the browser the lists live in /mnt, which is kept in the browser's storage (IndexedDB)
PATH = Path("/mnt/watchlists.json") if sys.platform == "emscripten" else Path(__file__).resolve().parent.parent / "data" / "watchlists.json"
NAMES = [f"自選{i}" for i in range(1, 6)]
DEFAULT = {"自選1": ["2330", "2454", "0050"]}


def load() -> dict[str, list[str]]:
    try:
        d = json.loads(PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = DEFAULT
    return {n: [str(c) for c in d.get(n, [])] for n in NAMES}


def save(lists: dict[str, list[str]]) -> None:
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps(lists, ensure_ascii=False, indent=1), encoding="utf-8")


def add(name: str, code: str) -> bool:
    lists = load()
    code = code.strip().upper()
    if not code or code in lists[name]:
        return False
    lists[name].append(code)
    save(lists)
    return True


def remove(name: str, code: str) -> None:
    lists = load()
    lists[name] = [c for c in lists[name] if c != code]
    save(lists)
