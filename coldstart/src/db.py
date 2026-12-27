"""DuckDB cache: a compact copy of the public log plus the tables that every analysis reads."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

import duckdb
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(__file__).resolve().parents[3] / "data/coldstart"
SOURCE = DATA / "dl" / "multi_event_50m.parquet"
CACHE = ROOT / "cache" / "coldstart.duckdb"
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"
UID_STEP = 100_000  # listeners are numbered 0..999,900 in steps of 100


def connect(read_only: bool = True) -> duckdb.DuckDBPyConnection:
    """Open the cache inside the agreed memory and thread limits."""
    CACHE.parent.mkdir(exist_ok=True)
    config: dict[str, Any] = {
        "memory_limit": "1GB",
        "threads": 2,
        "temp_directory": str(CACHE.parent / "tmp"),
        "preserve_insertion_order": True,
    }
    con = duckdb.connect(str(CACHE), read_only=read_only, config=config)
    try:
        con.execute("SET enable_progress_bar = false")
    except duckdb.InvalidInputException:  # in a notebook without ipywidgets DuckDB refuses to touch the setting
        pass
    return con


def sql(name: str) -> str:
    return (ROOT / "sql" / name).read_text(encoding="utf-8")


def statements(name: str) -> list[str]:
    """Split a file into statements; comments may hold semicolons only at a line's end."""
    return [s for s in sql(name).split(";\n") if s.strip()]


def build(con: duckdb.DuckDBPyConnection) -> None:
    """Create every cached table. About two minutes."""
    start = time.time()
    con.execute(sql("01_events.sql"), {"source": str(SOURCE)})
    print(f"events copied: {time.time() - start:.0f}s", flush=True)
    con.execute("CREATE OR REPLACE TABLE item_first (item UINTEGER, first_day USMALLINT, listeners UINTEGER, listens UINTEGER)")
    con.execute(
        """CREATE OR REPLACE TABLE item_week (item UINTEGER, week USMALLINT, plays UINTEGER, listeners USMALLINT,
           organic_share FLOAT)"""
    )
    for part in range(8):
        for statement in statements("01b_items.sql"):
            con.execute(statement, {"part": part})
    print(f"tracks counted: {time.time() - start:.0f}s", flush=True)
    con.execute(
        """CREATE OR REPLACE TABLE first_play (uid UINTEGER, item UINTEGER, t0 UINTEGER, d0 USMALLINT, rec BOOLEAN,
           pct0 USMALLINT, len UINTEGER, listens UINTEGER, back_day USMALLINT, back_day_organic USMALLINT,
           back_days_30 UTINYINT, feedback_before BOOLEAN)"""
    )
    con.execute(
        """CREATE OR REPLACE TABLE sessions (uid UINTEGER, session UINTEGER, t_start UINTEGER, day USMALLINT,
           listens UINTEGER, seconds FLOAT, rec_share FLOAT)"""
    )
    for lo in range(0, 1_000_001, UID_STEP):
        for name in ("02_first_plays.sql", "03_sessions.sql"):
            con.execute(sql(name), {"lo": lo, "hi": lo + UID_STEP})
        print(f"listeners from {lo}: {time.time() - start:.0f}s", flush=True)
    con.execute(sql("04_listener_days.sql"))
    con.execute("CHECKPOINT")


def ensure() -> None:
    """Build the cache if it is missing. A partial build is never left under the final name."""
    global CACHE
    if CACHE.exists():
        return
    final, CACHE = CACHE, CACHE.with_name("building.duckdb")
    CACHE.unlink(missing_ok=True)
    try:
        con = connect(read_only=False)
        build(con)
        con.close()
        os.replace(CACHE, final)
    finally:
        CACHE = final


def _plain(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, np.ndarray)):
        return [_plain(v) for v in value]
    if isinstance(value, (np.floating, float)):
        return None if not np.isfinite(value) else round(float(value), 6)
    if isinstance(value, (np.integer, np.bool_)):
        return value.item()
    return value


def save(name: str, payload: dict[str, Any]) -> None:
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"{name}.json").write_text(json.dumps(_plain(payload), indent=1) + "\n", encoding="utf-8")


def load(name: str) -> dict[str, Any]:
    return json.loads((RESULTS / f"{name}.json").read_text(encoding="utf-8"))
