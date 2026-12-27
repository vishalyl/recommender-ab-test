"""Write data.js from coldstart/results/*.json: python site/coldstart/build_data.py

Only aggregates are copied. Nothing is typed by hand; the shown SQL is read from coldstart/sql.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1] / "coldstart"
Json = dict[str, Any]


def load(name: str) -> Json:
    return json.loads((PROJECT / "results" / f"{name}.json").read_text(encoding="utf-8"))


def pick(source: Json, *keys: str) -> Json:
    return {k: source[k] for k in keys}


def query(file: str, name: str) -> str:
    text = (PROJECT / "sql" / file).read_text(encoding="utf-8")
    return re.search(rf"^-- name: {name}\n(.*?)(?=^-- name:|\Z)", text, flags=re.M | re.S)[1].strip()


def experiment() -> Json:
    e = load("experiment")
    size = {days: pick(row["kept"], "mean", "sd", "saved", "per_arm_percentage_gain") for days, row in e["sizes"].items()}
    looks = e["peeking"]
    correlation = {day: v["measured"] for day, v in e["weekly_z_correlation_with_day_28"].items()}
    return {**pick(e, "weekly_limits", "window", "kept_interval", "cuped_interval", "formula_check"), "sizes": size, "correlation_with_day_28": correlation,
            "calendar_shift": max(abs(w["per_arm_percentage_gain"]["5%"]["cuped"] / size["28"]["per_arm_percentage_gain"]["5%"]["cuped"] - 1) for w in e["calendar"]),
            "both_groups_5": 2 * size["28"]["per_arm_percentage_gain"]["5%"]["cuped"],
            "smallest_rise_here": e["detectable_percentage_gain"]["cuped"],
            "aa": pick(e["aa"], "splits", "cuped", "short_share"),
            "false_alarms": {k: pick(v, "declared", "by_day") for k, v in looks["0%"].items()},
            "power_10": {k: v["declared"] for k, v in looks["10%"].items()}}


def offline() -> Json:
    o = load("offline")
    keep = ("label", "played_before_share", "hits_that_are_replays", "ndcg_all", "ndcg_discovery")
    ranker = o["models"]["ranker"]["ndcg_all"]["value"]
    # Means per listener times listeners: whole numbers of guesses, ten for each listener.
    correct, found = (round(o["models"]["ranker"][k] * o["listeners"]) for k in ("hits", "new_hits"))
    return {"lights": {"guesses": 10 * o["listeners"], "correct": correct, "known": correct - found, "found": found},
            **pick(o, "listeners", "discovery_listeners", "test_listens_replay_share", "order"),
            "models": {k: pick(m, *keep) for k, m in o["models"].items()},
            "favourites_share_of_score": o["models"]["own_history"]["ndcg_all"]["value"] / ranker}


def overview() -> Json:
    o = load("overview")
    curve = {side: [r["returned"] for r in o["return_curve"] if r["rec"] is rec] for side, rec in (("recommended", True), ("organic", False))}
    gaps = o["repeat_gaps_exploratory"]
    step = {side: gaps[side]["day_10_against_day_9"] for side in ("recommended", "organic")}
    hours = {side: [r["repeats"] for r in gaps[side]["by_hour"] if r["hour"] < 264] for side in ("recommended", "organic")}
    hours["hour"] = [r["hour"] for r in gaps["organic"]["by_hour"] if r["hour"] < 264]
    return {**pick(o, "totals", "alive_at_end"), "ten_day_step": step, "repeat_hours": hours, "repeat_listeners": gaps["listeners"], "return_curve": curve, "return_days": [r["wait"] for r in o["return_curve"] if r["rec"]]}


def causal() -> Json:
    c = load("causal")
    diff = ("diff", "lo", "hi")
    gaps = {b["covariate"]: b["matched"] for b in c["balance"]}
    worst = max(gaps, key=lambda k: abs(gaps[k]))
    return {**pick(c, "matched_listeners", "matched_recommended", "matched_organic"),
            "own_choice": pick(c["overlap_weights_own_choice"], "recommended", "organic", *diff),
            "balance_checked": len(gaps), "balance_misses": sum(abs(g) >= 0.1 for g in gaps.values()),
            "main": pick(c["effects"]["back30"], "recommended", "organic", *diff), "overlap": pick(c["overlap_weights"], *diff),
            "checks": {k: pick(v, *diff) for k, v in c["checks"].items()}, "worst_balance": {"covariate": worst, "gap": abs(gaps[worst])},
            "robustness_value": c["sensitivity"]["robustness"]["robustness_value"]}


def segments() -> Json:
    s = load("segments")
    chosen = s["choices"][str(s["k"])]
    return {**pick(s, "listeners", "k", "followed", "chosen_ari", "kept_segment", "kept_by_chance", "kept_without_groups_exploratory", "names", "profile", "size", "moves"),
            "separation": chosen["silhouette"], "separation_null": chosen["silhouette_null"]}


def build() -> Json:
    data: Json = {"sql": {"kept": query("30_experiment.sql", "kept")}}
    for name, make in {"experiment": experiment, "offline": offline, "overview": overview, "causal": causal, "segments": segments}.items():
        data[name] = make()
    return data


def render() -> str:
    body = json.dumps(build(), ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return f"// Written by build_data.py from coldstart/results. Do not edit.\nwindow.DATA = {body};\n"


if __name__ == "__main__":
    (HERE / "data.js").write_text(render(), encoding="utf-8", newline="\n")
    print("data.js", (HERE / "data.js").stat().st_size, "bytes")
