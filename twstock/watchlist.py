"""Five watchlists 自選1–自選5."""
from __future__ import annotations

from . import store

NAMES = [f"自選{i}" for i in range(1, 6)]
DEFAULT = {"自選1": ["2330", "2454", "0050"]}


def load() -> dict[str, list[str]]:
    d = store.get("watchlists", DEFAULT) or DEFAULT
    return {n: [str(c) for c in d.get(n, [])] for n in NAMES}


def save(lists: dict[str, list[str]]) -> None:
    store.put("watchlists", lists)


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


def all_codes() -> list[str]:
    seen = []
    for v in load().values():
        seen += [c for c in v if c not in seen]
    return seen
