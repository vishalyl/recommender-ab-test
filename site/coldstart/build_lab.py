"""Write lab_data.js from coldstart/results/*.json: python site/coldstart/build_lab.py

Only saved aggregates are copied. The one thing worked out here is `calm`: how much smaller than normal theory the wobble of a
simulated test must be on each day, so that daily peeking gives the saved share of false alarms by that day.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parents[1] / "coldstart" / "results"
DAYS = np.arange(2, 29)            # nothing can be kept on day 1
CLEAR = 1.96
SEED, PATHS = 20261226, 200_000
DAILY, WEEKLY = "plain test, every day", "O'Brien-Fleming, every week"
Json = dict[str, Any]

NAMES = {"ranker": "Full recommender", "own_history": "Replay favourites", "two_tower": "Two-tower model", "itemknn": "Similar songs",
         "sasrec64": "Sequence model", "decay_pop": "Popular lately"}
PLANNED = ["listener", "month", "popularity", "age"]
# id, where it is saved, name, what is held equal, which plays it describes, added after seeing the data
COMPARISONS = (
    ("main", None, "Planned comparison", PLANNED, "Recommended plays that have a chosen twin.", False),
    ("listener", "Same listener only", "Same listener only", PLANNED[:1], "Plays by listeners who have both kinds. Nothing about the song is matched.", False),
    ("everyone", "All eligible listeners", "Planned, all listeners", PLANNED, "Recommended plays that have a chosen twin, from every listener in place of a random sample.", False),
    ("history", "120 days of earlier history", "Planned, longer history", PLANNED, "First plays late in the log only, so that “first” is more certain.", False),
    ("half", "First play reached half the track", "Planned, past halfway", PLANNED, "First plays that reached half the song only. That happens after the recommendation, so read it with care.", False),
    ("weights", None, "Weighting", ["weights"], "Plays that could have gone either way. Weights from a model take the place of matching.", False),
    ("day", "Same listener and same day (exploratory)", "Same day", ["listener", "day", "popularity", "age"], "Recommended plays with a chosen twin on the very same day.", True),
    ("kind", "Also similar own-choice share of the track (exploratory)", "Same kind of song", [*PLANNED, "others"], "Recommended plays with a chosen twin that other people pick for themselves about as often.", True),
)


def load(name: str) -> Json:
    return json.loads((RESULTS / f"{name}.json").read_text(encoding="utf-8"))


def pick(source: Json, *keys: str) -> Json:
    return {k: source[k] for k in keys}


def evidence(correlation: dict[int, float]) -> np.ndarray:
    """Share of the final evidence that is in by each day: squared correlation with day 28, straight lines on log scales."""
    known = sorted(correlation.items())
    x, y = np.log([d for d, _ in known] + [28]), 2 * np.log([r for _, r in known] + [1.0])
    start = y[0] + (np.log(DAYS) - x[0]) * (y[1] - y[0]) / (x[1] - x[0])      # the first stretch also reaches back to day 2
    return np.exp(np.where(np.log(DAYS) < x[0], start, np.interp(np.log(DAYS), x, y)))


def calm(share: np.ndarray, by_day: list[float]) -> list[float]:
    """Day by day, scale the wobble so that the share of paths ever past the limit equals the saved share."""
    rng = np.random.default_rng(SEED)
    steps = rng.standard_normal((PATHS, len(DAYS))) * np.sqrt(np.diff(share, prepend=0.0))
    size = np.abs(np.cumsum(steps, axis=1)) / np.sqrt(share)
    live, out = np.ones(PATHS, bool), []
    for i, target in enumerate(by_day):
        left = np.sort(size[live, i])[::-1]
        need = round(target * PATHS) - (PATHS - len(left))                    # this many more must cross today
        scale = min(1.0, CLEAR / float(left[need])) if need > 0 else 1.0
        out.append(round(scale, 4))
        live &= size[:, i] * scale <= CLEAR
    return out


def analyst() -> Json:
    e = load("experiment")
    correlation = {int(d): v["measured"] for d, v in e["weekly_z_correlation_with_day_28"].items()}
    share, saved = evidence(correlation), e["peeking"]["0%"]
    return {"days": DAYS.tolist(), "clear": CLEAR, "seed": SEED, "per_group": e["window"]["listeners"] // 2, "splits": e["aa"]["splits"], "rise": 0.10,
            "spread": {d: pick(row["kept"], "cv", "saved") for d, row in e["sizes"].items()},
            "share": [round(float(v), 5) for v in share], "calm": calm(share, saved[DAILY]["by_day"]),
            "weekly_limits": e["weekly_limits"], "daily": saved[DAILY]["declared"], "weekly": saved[WEEKLY]["declared"]}


def race() -> Json:
    o = load("offline")
    return {**pick(o, "listeners", "discovery_listeners"),
            "models": [{"id": m, "name": NAMES[m], "known": o["models"][m]["played_before_share"]["value"],
                        "all": o["models"][m]["ndcg_all"], "new": o["models"][m]["ndcg_discovery"]} for m in o["order"]["all"]]}


def needle() -> Json:
    c = load("causal")
    source = {"main": c["effects"]["back30"], "weights": c["overlap_weights"]}
    gaps = [abs(b["matched"]) for b in c["balance"]]
    return {"factors": len(gaps), "uneven": sum(g >= 0.1 for g in gaps), "sample": c["listeners"],
            "items": [{"id": i, "name": name, "equal": equal, "about": about, "later": later,
                       **pick(source.get(i) or c["checks"][key], "diff", "lo", "hi")} for i, key, name, equal, about, later in COMPARISONS]}


def render() -> str:
    body = json.dumps({"analyst": analyst(), "race": race(), "needle": needle()}, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return f"// Written by build_lab.py from coldstart/results. Do not edit.\n(typeof window === 'undefined' ? globalThis : window).LAB_DATA = {body};\n"


if __name__ == "__main__":
    (HERE / "lab_data.js").write_text(render(), encoding="utf-8", newline="\n")
    print("lab_data.js", (HERE / "lab_data.js").stat().st_size, "bytes")
