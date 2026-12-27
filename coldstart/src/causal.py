"""Is a first play that came from a recommendation followed by more or fewer returns than an organic one?

Observational. Matching compares first plays of the same listener, in the same month, of tracks of similar
popularity and age. It cannot see why the listener chose the track.
"""
from __future__ import annotations

import duckdb
import lightgbm as lgb
import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import stats as st

from src import db, stats

Floats = npt.NDArray[np.float64]
SAMPLE = 3000                     # listeners, by a fixed hash
OUTCOMES = {"back30": "Came back within 30 days", "back30_organic": "Came back by own choice within 30 days",
            "back7": "Came back within 7 days", "full0": "First play reached half the track",
            "back_days_30": "Days with a return in 30 days", "other_next_listens": "Other listens in the next 7 days (control)"}
SECONDARY = ["back30_organic", "back7", "full0", "back_days_30"]
STRATA = "uid, d0 // 30, pop_band, age_band"
COVARIATES = ["log_pop", "track_age", "track_old", "plays_per_listener", "track_organic", "len", "hour", "weekday", "d0",
              "log_prior_listens", "prior_rec_share", "prior_new_share", "log_session_seconds"]
VIEW = """CREATE OR REPLACE TEMP VIEW plays AS
SELECT *, (pct0 >= 50)::INT AS full0, ln(1 + pop) AS log_pop, ln(1 + prior_listens) AS log_prior_listens,
       ln(1 + session_seconds) AS log_session_seconds, d0 % 7 AS weekday,
       CASE WHEN pop = 0 THEN 0 WHEN pop < 5 THEN 1 WHEN pop < 20 THEN 2 WHEN pop < 100 THEN 3 ELSE 4 END AS pop_band,
       CASE WHEN track_old THEN 4 WHEN track_age < 7 THEN 0 WHEN track_age < 30 THEN 1 WHEN track_age < 90 THEN 2 ELSE 3 END AS age_band,
       hash(uid) % 10007 AS lot
FROM cohort"""


def build(con: duckdb.DuckDBPyConnection) -> None:
    """Write the cohort table (needs a writable connection)."""
    text = db.sql("05_cohort.sql")
    con.execute("DROP TABLE IF EXISTS cohort")
    head = "CREATE TABLE cohort AS " + text[text.index("WITH listener"):]
    con.execute(head, {"lo": 0, "hi": 0})
    for lo in range(0, 1_000_001, 50_000):
        con.execute(text, {"lo": lo, "hi": lo + 50_000})
    con.execute("CHECKPOINT")


def prepare(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(VIEW)
    con.execute(f"""CREATE OR REPLACE TEMP TABLE sample AS
        SELECT uid FROM (SELECT DISTINCT uid, lot FROM plays) ORDER BY lot, uid LIMIT {SAMPLE}""")


def matched_sums(con: duckdb.DuckDBPyConnection, strata: str, where: str = "true", everyone: bool = False) -> pd.DataFrame:
    """Per listener: number of matched recommended first plays, and sums for the treated and re-weighted control means."""
    means = ", ".join(f"avg({o}::DOUBLE) FILTER (rec) AS t_{o}, avg({o}::DOUBLE) FILTER (NOT rec) AS c_{o}" for o in OUTCOMES)
    sums = ", ".join(f"sum(nt * t_{o}) AS t_{o}, sum(nt * c_{o}) AS c_{o}" for o in OUTCOMES)
    join = "" if everyone else "SEMI JOIN sample USING (uid)"
    return con.execute(f"""WITH cells AS (
            SELECT uid, count(*) FILTER (rec) AS nt, count(*) FILTER (NOT rec) AS nc, {means}
            FROM plays {join} WHERE {where} GROUP BY {strata})
        SELECT uid, sum(nt) AS nt, sum(nc) AS nc, {sums} FROM cells WHERE nt > 0 AND nc > 0 GROUP BY uid ORDER BY uid""").df()


def effect(frame: pd.DataFrame, outcome: str) -> dict[str, float]:
    """Treated mean, matched control mean, their difference (interval over listeners), risk ratio, p-value."""
    t, c, n = (frame[k].to_numpy(float) for k in (f"t_{outcome}", f"c_{outcome}", "nt"))
    d = stats.ratio_interval(t - c, n)
    out = {"recommended": t.sum() / n.sum(), "organic": c.sum() / n.sum(), "diff": d["value"], "lo": d["lo"], "hi": d["hi"],
           "se": d["se"], "p": float(2 * st.norm.sf(abs(d["value"]) / d["se"])), "ratio": t.sum() / c.sum()}
    rng = np.random.default_rng(1)
    draws = []
    for _ in range(1000):
        w = np.bincount(rng.integers(0, len(n), len(n)), minlength=len(n))
        draws.append((w @ t) / (w @ c))
    out["ratio_lo"], out["ratio_hi"] = (float(q) for q in np.quantile(draws, [0.025, 0.975]))
    return out


def two_way_se(frame: pd.DataFrame, weight: Floats, outcome: Floats, treated: npt.NDArray[np.bool_]) -> float:
    """Standard error of the weighted difference allowing dependence within listeners and within tracks."""
    wt, wc = weight * treated, weight * ~treated
    score = wt * (outcome - np.average(outcome, weights=wt)) / wt.sum() - wc * (outcome - np.average(outcome, weights=wc)) / wc.sum()
    by = [pd.Series(score).groupby(frame[c].to_numpy()).sum().to_numpy() for c in ("uid", "item")]
    return float(np.sqrt(max((by[0] ** 2).sum() + (by[1] ** 2).sum() - (score**2).sum(), (by[0] ** 2).sum())))


def load_rows(con: duckdb.DuckDBPyConnection, per_listener: int = 400) -> pd.DataFrame:
    """Rows for balance, two-way errors and the propensity model: a random subset per listener, with match weights
    computed on ALL of the sampled listeners' first plays."""
    cols = ", ".join(f"{c}::FLOAT AS {c}" for c in COVARIATES)
    return con.execute(f"""WITH cells AS (
            SELECT *, count(*) FILTER (rec) OVER c AS nt, count(*) FILTER (NOT rec) OVER c AS nc,
                   row_number() OVER (PARTITION BY uid ORDER BY hash(item, 7)) AS pick, count(*) OVER (PARTITION BY uid) AS total
            FROM plays SEMI JOIN sample USING (uid) WINDOW c AS (PARTITION BY {STRATA}))
        SELECT uid, item, rec, back30, back30_organic, other_next_listens, total::DOUBLE / least(total, {per_listener}) AS draw_weight,
               CASE WHEN nt = 0 OR nc = 0 THEN 0 WHEN rec THEN 1 ELSE nt / nc END::DOUBLE AS match_weight, {cols}
        FROM cells WHERE pick <= {per_listener} ORDER BY uid, item""").df()


def propensity(rows: pd.DataFrame, folds: int = 5) -> Floats:
    """Chance that a first play was recommended, predicted for listeners the model did not see."""
    fold = pd.util.hash_array(rows["uid"].to_numpy()) % folds
    out = np.empty(len(rows))
    for f in range(folds):
        model = lgb.LGBMClassifier(n_estimators=200, num_leaves=31, learning_rate=0.06, min_child_samples=200, subsample=0.8,
                                   subsample_freq=1, n_jobs=2, verbose=-1, random_state=0)
        model.fit(rows.loc[fold != f, COVARIATES], rows.loc[fold != f, "rec"], sample_weight=rows.loc[fold != f, "draw_weight"])
        out[fold == f] = model.predict_proba(rows.loc[fold == f, COVARIATES])[:, 1]
    return out


def weighted_effect(rows: pd.DataFrame, w: Floats, outcome: str = "back30") -> dict[str, float]:
    """Weighted difference in the share with ``outcome``, interval over listeners by the delta method."""
    y, t = rows[outcome].to_numpy(float), rows["rec"].to_numpy(bool)
    a, b = float(np.average(y[t], weights=w[t])), float(np.average(y[~t], weights=w[~t]))
    se = two_way_se(rows, w, y, t)
    return {"recommended": a, "organic": b, "diff": a - b, "se_two_way": se, "lo": a - b - 1.96 * se, "hi": a - b + 1.96 * se, "ratio": a / b}


def balance(rows: pd.DataFrame, weights: dict[str, Floats]) -> list[dict[str, object]]:
    t = rows["rec"].to_numpy(bool)
    table = []
    for c in COVARIATES:
        x = rows[c].to_numpy(float)
        ok = np.isfinite(x)
        scale = stats.pooled_sd(x[ok], t[ok])
        table.append({"covariate": c, **{k: stats.smd(x[ok], t[ok], w[ok], scale) for k, w in weights.items()}})
    return table


def robustness_value(rows: pd.DataFrame) -> dict[str, float]:
    """Cinelli and Hazlett: share of leftover variation a hidden factor must explain on both sides to erase the effect.

    Linear regression inside the matched cells (listener, month, popularity, age), with the other covariates.
    """
    keep = rows["match_weight"] > 0
    part = rows[keep].copy()
    cell = part.groupby(["uid", part["d0"] // 30, pd.cut(np.expm1(part["log_pop"]), [-1, 0.5, 4.5, 19.5, 99.5, 1e9]).cat.codes,
                         np.where(part["track_old"] > 0, 4, np.digitize(part["track_age"], [7, 30, 90]))]).ngroup().to_numpy()
    names = ["log_pop", "track_age", "plays_per_listener", "track_organic", "len", "log_prior_listens", "prior_rec_share",
             "prior_new_share", "log_session_seconds"]
    x = part[names].astype(float)
    data = np.column_stack([part["back30"].astype(float), part["rec"].astype(float), x.fillna(x.mean())])
    size = np.bincount(cell)
    data -= np.column_stack([np.bincount(cell, col) / size for col in data.T])[cell]
    y, d, z = data[:, 0], data[:, 1], data[:, 2:]

    def residual(v: Floats, on: Floats) -> Floats:
        return v - on @ np.linalg.lstsq(on, v, rcond=None)[0]

    ry, rd = residual(y, z), residual(d, z)
    beta = float(rd @ ry / (rd @ rd))
    partial_f = abs(beta) * np.sqrt((rd @ rd) / ((ry - beta * rd) @ (ry - beta * rd)))
    rv = float((np.sqrt(partial_f**4 + 4 * partial_f**2) - partial_f**2) / 2)
    drop = {}
    for j, name in enumerate(names):
        others = np.delete(z, j, 1)
        drop[name] = {"with_treatment": float(1 - (rd @ rd) / (residual(d, others) @ residual(d, others))),
                      "with_outcome": float(1 - (ry @ ry) / (residual(y, others) @ residual(y, others)))}
    return {"effect": beta, "robustness_value": rv, "strongest_observed": drop}


def run(con: duckdb.DuckDBPyConnection) -> None:
    prepare(con)
    main = matched_sums(con, STRATA)
    raw = con.execute("""SELECT rec, count(*) AS n, avg(back30::INT) AS back30, avg(back30_organic::INT) AS organic, avg(full0) AS full0
                         FROM plays SEMI JOIN sample USING (uid) GROUP BY rec ORDER BY rec""").df()
    crude = matched_sums(con, "uid, uid")            # one cell per listener: within-listener only
    effects = {o: effect(main, o) for o in OUTCOMES}
    adjusted = stats.holm([effects[o]["p"] for o in SECONDARY])
    for o, p in zip(SECONDARY, adjusted, strict=True):
        effects[o]["p_holm"] = float(p)
    checks = {
        "Same listener only": effect(crude, "back30"),
        "All eligible listeners": effect(matched_sums(con, STRATA, everyone=True), "back30"),
        "120 days of earlier history": effect(matched_sums(con, STRATA, "d0 >= 180"), "back30"),
        "First play reached half the track": effect(matched_sums(con, STRATA, "full0 = 1"), "back30"),
        "Same listener and same day (exploratory)": effect(matched_sums(con, "uid, d0, pop_band, age_band"), "back30"),
        "Also similar own-choice share of the track (exploratory)": effect(
            matched_sums(con, STRATA + ", floor(4 * track_organic)", "track_organic IS NOT NULL"), "back30"),
    }
    seg = db.CACHE.parent / "segments.parquet"
    groups = {f"popularity {b}": matched_sums(con, STRATA, f"pop_band = {b}") for b in range(5)}
    if seg.exists():
        for s in sorted(con.execute(f"SELECT DISTINCT segment FROM '{seg}'").fetchnumpy()["segment"]):
            groups[f"segment {s}"] = matched_sums(con, STRATA, f"uid IN (SELECT uid FROM '{seg}' WHERE segment = {s})")
    by_group = {g: {**effect(f, "back30"), "listeners": len(f)} for g, f in groups.items()}
    for g, p in zip(by_group, stats.holm([v["p"] for v in by_group.values()]), strict=True):
        by_group[g]["p_holm"] = float(p)

    rows = load_rows(con)
    e = np.clip(propensity(rows), 0.01, 0.99)
    t, draw = rows["rec"].to_numpy(bool), rows["draw_weight"].to_numpy()
    match_w, overlap_w = draw * rows["match_weight"].to_numpy(), draw * np.where(t, 1 - e, e)
    first = effects["back30"]
    own = weighted_effect(rows, overlap_w, "back30_organic")
    db.save("causal", {
        "listeners": SAMPLE, "matched_listeners": len(main), "raw": raw.to_dict("records"),
        "recommended_first_plays": int(raw.loc[raw["rec"], "n"].iloc[0]), "matched_recommended": int(main["nt"].sum()),
        "matched_organic": int(main["nc"].sum()), "effects": effects, "labels": OUTCOMES, "checks": checks, "groups": by_group,
        "overlap_weights": weighted_effect(rows, overlap_w), "overlap_weights_own_choice": own,
        "matched_two_way": weighted_effect(rows, match_w),
        "rows_in_models": len(rows), "propensity_quantiles": np.quantile(e, [0.01, 0.1, 0.5, 0.9, 0.99]),
        "balance": balance(rows, {"before": draw, "matched": match_w, "overlap": overlap_w}),
        "sensitivity": {"e_value": stats.e_value(first["ratio"]),
                        "e_value_interval": 1.0 if first["ratio_lo"] < 1 < first["ratio_hi"] else
                        stats.e_value(first["ratio_hi"] if first["ratio"] < 1 else first["ratio_lo"]),
                        "e_value_own_choice_overlap": stats.e_value(own["ratio"]),
                        "robustness": robustness_value(rows)},
    })
