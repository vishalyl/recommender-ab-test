"""Fill README and MEMO from results/*.json, so that no number is typed by hand.

{{causal/effects/back30/diff|pt1}} reads results/causal.json. Keys are split by "/"; list items by position or key=value.
"""
from __future__ import annotations

import re
from typing import Any

from src import db

FIELD = re.compile(r"\{\{([^|}]+)\|([^}]+)\}\}")
DOCUMENTS = ("README.md", "MEMO.md")


def lookup(path: str) -> Any:
    first, *parts = path.strip().split("/")
    value: Any = db.load(first)
    for part in parts:
        if isinstance(value, list) and "=" in part:
            key, wanted = part.split("=", 1)
            hits = [v for v in value if str(v[key]) == wanted]
            if len(hits) != 1:
                raise KeyError(f"{path}: {len(hits)} rows match {part}")
            value = hits[0]
        else:
            value = value[int(part)] if isinstance(value, list) else value[part]
    return value


def show(value: Any, spec: str) -> str:
    """pct0/pct1: share as a percentage. pt1: difference in percentage points, signed. ci:x prints lo to hi in x."""
    if spec.startswith("ci:"):
        return f"{show(value['lo'], spec[3:])} to {show(value['hi'], spec[3:])}"
    if spec.startswith("pct"):
        return f"{value * 100:.{spec[3:]}f}%"
    if spec.startswith("pt"):
        return f"{value * 100:+.{spec[2:]}f}"
    if spec == "abs1":
        return f"{abs(value) * 100:.1f}"
    return format(value, spec)


def render(name: str) -> str:
    text = (db.ROOT / "templates" / name).read_text(encoding="utf-8")
    return FIELD.sub(lambda m: show(lookup(m[1]), m[2]), text)


def render_all() -> None:
    for name in DOCUMENTS:
        (db.ROOT / name).write_text(render(name), encoding="utf-8", newline="\n")
