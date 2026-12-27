"""Product analytics: every figure is one named query in sql/10_overview.sql."""
from __future__ import annotations

import re

import duckdb
import numpy as np
import pandas as pd

from src import db, stats


def named(name: str) -> dict[str, str]:
    """Split a file of ``-- name: x`` queries."""
    parts = re.split(r"^-- name: (\w+)\n", db.sql(name), flags=re.M)
    return {key: body.strip().rstrip(";") for key, body in zip(parts[1::2], parts[2::2], strict=True)}


def records(frame: pd.DataFrame) -> list[dict[str, object]]:
    return frame.to_dict("records")


def own_choice_metric(con: duckdb.DuckDBPyConnection) -> dict[str, object]:
    """Exploratory: the planned test metric, counting only returns that the listener started. Same window as the test design."""
    from src import experiment as ex
    users = ex.population(con, ex.START)
    query = """SELECT uid, count(*) AS kept FROM first_play
               WHERE d0 >= $start AND back_day_organic < $start + $length GROUP BY uid"""

    def kept(start: int) -> np.ndarray:
        rows = con.execute(query, {"start": start, "length": ex.LENGTH}).df().set_index("uid")["kept"]
        return rows.reindex(users).fillna(0).to_numpy(float)

    return {"start": ex.START, "days": ex.LENGTH, "listeners": len(users), **ex.size_row(kept(ex.START), kept(ex.START - ex.LENGTH))}


def repeat_gaps(con: duckdb.DuckDBPyConnection) -> dict[str, object]:
    """Exploratory: do repeats step up once ten days (240 hours) have passed since the last play?"""
    rows = con.execute(db.sql("11_repeat_gaps.sql")).df()
    out: dict[str, object] = {"listeners": int(rows["uid"].nunique()), "unit": "hours since the listener last played the track"}
    for rec, name in ((True, "recommended"), (False, "organic")):
        part = rows[rows["rec"] == rec]
        by_hour = part.groupby("hour")["repeats"].sum().reindex(range(144, 312), fill_value=0)
        ratio = {h: float(by_hour[h] / by_hour[h - 24]) for h in range(216, 288)}
        after, before = (part[part["hour"].between(a, a + 23)].groupby(["uid", "period"])["repeats"].sum() for a in (240, 216))
        both = pd.concat([after.rename("after"), before.rename("before")], axis=1).fillna(0.0)
        people = both.groupby("uid").sum()
        out[name] = {
            "by_hour": [{"hour": h, "repeats": int(by_hour[h]), "against_a_day_earlier": ratio[h]} for h in ratio],
            "day_10_against_day_9": stats.ratio_interval(people["after"].to_numpy(), people["before"].to_numpy()),
            "by_60_day_period": (both.groupby("period")["after"].sum() / both.groupby("period")["before"].sum()).tolist(),
            "listeners_with_more_after": float((people["after"] > people["before"]).mean()),
        }
    return out


def run(con: duckdb.DuckDBPyConnection) -> None:
    queries = named("10_overview.sql")
    out: dict[str, object] = {}
    for name, query in queries.items():
        rows = records(con.execute(query).df())
        out[name] = rows if len(rows) > 1 else rows[0]
    plays = con.execute("SELECT listens FROM item_first WHERE listens > 0").fetchnumpy()["listens"]
    out["track_gini"] = stats.gini(plays)
    out["own_choice_metric_exploratory"] = own_choice_metric(con)
    out["repeat_gaps_exploratory"] = repeat_gaps(con)
    db.save("overview", out)
