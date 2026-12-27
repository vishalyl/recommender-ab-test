"""Listener segments, and whether they are stable enough to use."""
from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.model_selection import cross_val_score
from sklearn.tree import DecisionTreeClassifier, export_text

from src import db, stats

FEATURES = ["active_days", "minutes_per_day", "organic_share", "first_play_share", "short_share", "top10_share"]
NOW, NEXT = 180, 240
NAMES = ["Choosers", "Light samplers", "Lean-back listeners"]   # given after seeing the profiles; order: organic share


def features(con: duckdb.DuckDBPyConnection, start: int) -> pd.DataFrame:
    return con.execute(db.sql("20_segment_features.sql"), {"start": start}).df().set_index("uid")


def transform(frame: pd.DataFrame) -> np.ndarray:
    """Minutes and concentration are skewed, so they are used on a log scale."""
    x = frame[FEATURES].astype(float).copy()
    x["minutes_per_day"] = np.log1p(x["minutes_per_day"])
    x["top10_share"] = np.log(x["top10_share"])
    return x.to_numpy()


def fit(x: np.ndarray, k: int, seed: int = 0) -> KMeans:
    return KMeans(k, n_init=10, random_state=seed).fit(x)


def stability(x: np.ndarray, k: int, reps: int = 40) -> float:
    """Mean adjusted Rand index between the full fit and fits on resampled listeners."""
    base = fit(x, k).labels_
    rng = np.random.default_rng(k)
    return float(np.mean([adjusted_rand_score(base, fit(x[rng.integers(0, len(x), len(x))], k, i).predict(x))
                          for i in range(reps)]))


def null_like(x: np.ndarray, seed: int = 0) -> np.ndarray:
    """Structureless data with the same means and correlations."""
    return np.random.default_rng(seed).multivariate_normal(x.mean(0), np.cov(x.T), len(x))


def kept_without_groups(now: np.ndarray, later: np.ndarray, k: int, reps: int = 10) -> dict[str, float]:
    """Exploratory: share keeping its segment in data with NO groups, where listeners are as persistent as the real ones.

    Both periods are drawn together from one normal distribution with the real means and correlations.
    """
    both = np.hstack([now, later])
    kept = []
    for i in range(reps):
        fake = null_like(both, i)
        model = fit(fake[:, :now.shape[1]], k, i)
        kept.append(float((model.labels_ == model.predict(fake[:, now.shape[1]:])).mean()))
    return {"value": float(np.mean(kept)), "lowest": min(kept), "highest": max(kept)}


def assign(con: duckdb.DuckDBPyConnection) -> tuple[pd.DataFrame, dict[str, object]]:
    now = features(con, NOW)
    raw = transform(now)
    mean, sd = raw.mean(0), raw.std(0)
    x = (raw - mean) / sd
    fake = null_like(x)
    choices = {k: {"ari": stability(x, k), "ari_null": stability(fake, k, 15),
                   "silhouette": silhouette_score(x, fit(x, k).labels_, sample_size=4000, random_state=0),
                   "silhouette_null": silhouette_score(fake, fit(fake, k).labels_, sample_size=4000, random_state=0)}
               for k in (3, 4, 5, 6)}
    k = max(choices, key=lambda c: (round(choices[c]["ari"], 2), -c))
    model = fit(x, k)
    order = np.argsort([-now["organic_share"].to_numpy()[model.labels_ == s].mean() for s in range(k)])
    rename = np.empty(k, int)
    rename[order] = np.arange(k)
    now["segment"] = rename[model.labels_]

    later = features(con, NEXT)
    later["segment"] = rename[model.predict((transform(later) - mean) / sd)]
    both = now.join(later, how="inner", rsuffix="_later")
    keep = (both["segment"] == both["segment_later"]).to_numpy(float)
    now_x = (transform(now.loc[both.index]) - mean) / sd
    later_x = (transform(later.loc[both.index]) - mean) / sd
    share_now = both["segment"].value_counts(normalize=True)
    share_later = both["segment_later"].value_counts(normalize=True)
    corr = {f: float(both[f].corr(both[f + "_later"], method="spearman")) for f in FEATURES}
    tree = DecisionTreeClassifier(max_leaf_nodes=3, random_state=0)   # exploratory: a rule a product team can apply
    simple = {"rule": export_text(tree.fit(now[FEATURES], now["segment"]), feature_names=FEATURES, decimals=2),
              "agreement": float(cross_val_score(tree, now[FEATURES], now["segment"], cv=10).mean())}
    info: dict[str, object] = {
        "simple_rule_exploratory": simple,
        "names": NAMES[:k], "listeners": len(now), "k": k, "choices": choices, "followed": len(both), "chosen_ari": choices[k]["ari"],
        "kept_segment": stats.mean_interval(keep),
        "kept_without_groups_exploratory": kept_without_groups(now_x, later_x, k),
        "kept_by_chance": float(sum(share_now.get(s, 0) * share_later.get(s, 0) for s in range(k))),
        "feature_rank_correlation": corr,
        "profile": now.groupby("segment")[FEATURES + ["listens"]].median().reset_index().to_dict("records"),
        "size": now["segment"].value_counts(normalize=True).sort_index().tolist(),
        "listen_share": (now.groupby("segment")["listens"].sum() / now["listens"].sum()).tolist(),
        "moves": pd.crosstab(both["segment"], both["segment_later"], normalize="index").to_numpy().tolist(),
    }
    return now, info


def run(con: duckdb.DuckDBPyConnection) -> None:
    frame, info = assign(con)
    db.save("segments", info)
    db.RESULTS.mkdir(exist_ok=True)
    frame[["segment"]].reset_index().to_parquet(db.CACHE.parent / "segments.parquet")
