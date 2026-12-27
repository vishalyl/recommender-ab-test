"""What the saved top lists of the ColdStart project really hit: replays or discoveries."""
from __future__ import annotations

import json
from pathlib import Path

import duckdb
import numpy as np
import numpy.typing as npt

from src import db, stats

MODELS = {"ranker": "Full pipeline", "own_history": "Replay your favourites", "two_tower": "Two-tower",
          "itemknn": "ItemKNN", "sasrec64": "SASRec-64", "decay_pop": "Popular lately"}
RUNS = Path(__file__).resolve().parents[3] / "projects/coldstart/reports/runs"
PUBLISHED = {"ranker": "Full pipeline (LightGBM ranker)", "own_history": "Own history: decayed play count", "two_tower": "Two-tower",
             "itemknn": "ItemKNN (item cosine, as the README defines)", "sasrec64": "SASRec-64 + familiarity offset (ours)",
             "decay_pop": "DecayPop"}
Ints = npt.NDArray[np.int64]


def keys(users: Ints, items: Ints) -> Ints:
    return users.astype(np.int64) * 10_000_000 + items.astype(np.int64)


def contains(sorted_keys: Ints, wanted: Ints) -> npt.NDArray[np.bool_]:
    place = np.minimum(np.searchsorted(sorted_keys, wanted), len(sorted_keys) - 1)
    return sorted_keys[place] == wanted


def first_unplayed(items: Ints, played: npt.NDArray[np.bool_], k: int = 10) -> Ints:
    """The first k tracks of each row that the listener had not played; -1 pads short rows."""
    fresh = ~played & (items >= 0)
    order = np.argsort(~fresh, axis=1, kind="stable")[:, :k]
    picked = np.take_along_axis(items, order, 1)
    return np.where(np.take_along_axis(fresh, order, 1), picked, -1)


def saved_lists(model: str, users: Ints, part: str) -> Ints:
    """The saved list of each listener; every listener must have one."""
    with np.load(db.DATA / "artifacts" / model / f"{part}_top.npz") as saved:
        owners, items = saved["users"].astype(np.int64), saved["items"].astype(np.int64)
    if not contains(owners, users).all():
        raise ValueError(f"{model}/{part}: a listener has no list")
    return items[np.searchsorted(owners, users)]


def discovery_source(model: str) -> str:
    """The list the project scores for discovery: made for it, else without the bonus for familiar tracks."""
    folder = db.DATA / "artifacts" / model
    return next(p for p in ("discovery_test", "test_no_offset", "test") if (folder / f"{p}_top.npz").exists())


def run(con: duckdb.DuckDBPyConnection) -> None:
    folder = db.DATA / "processed"
    test = con.execute(f"SELECT uid::BIGINT u, item_id::BIGINT i, count(*) n FROM '{folder / 'test.parquet'}' GROUP BY ALL").fetchnumpy()
    con.execute(f"CREATE TEMP TABLE test_uid AS SELECT DISTINCT uid FROM '{folder / 'test.parquet'}'")
    heard = np.sort(con.execute(
        f"SELECT DISTINCT uid::BIGINT * 10000000 + item_id AS k FROM '{folder / 'train.parquet'}' SEMI JOIN test_uid USING (uid)"
    ).fetchnumpy()["k"])
    target = keys(test["u"], test["i"])
    is_replay = contains(heard, target)
    hit_keys = np.sort(target)
    users = np.unique(test["u"])
    row = np.searchsorted(users, test["u"])
    every = np.bincount(row, test["n"], len(users)).astype(int)
    fresh = np.bincount(row, test["n"] * ~is_replay, len(users)).astype(int)
    out: dict[str, object] = {
        "note": "Replay of one recorded day. Nobody was shown these lists.", "listeners": len(users),
        "test_listens_replay_share": stats.ratio_interval((every - fresh).astype(float), every.astype(float)),
        "discovery_listeners": int((fresh > 0).sum()),
    }
    scores: dict[str, dict[str, npt.NDArray[np.float64]]] = {}
    rows = {}
    for model, label in MODELS.items():
        items = saved_lists(model, users, "test")
        grid = np.repeat(users[:, None], items.shape[1], 1)
        played = contains(heard, keys(grid, items)) & (items >= 0)
        seekers = users[fresh > 0]                 # listeners who really played something new that day
        wide = saved_lists(model, seekers, discovery_source(model))
        seeker_grid = np.repeat(seekers[:, None], wide.shape[1], 1)
        new = first_unplayed(wide, contains(heard, keys(seeker_grid, wide)))
        top, was = items[:, :10], played[:, :10]
        hit = contains(hit_keys, keys(grid[:, :10], top)) & (top >= 0)
        hit_new = contains(hit_keys, keys(seeker_grid[:, :10], new)) & (new >= 0)
        replay_hits, all_hits = (hit & was).sum(1).astype(float), hit.sum(1).astype(float)
        scores[model] = {"all": stats.ndcg(hit, every), "discovery": stats.ndcg(hit_new, fresh[fresh > 0]), "hits": all_hits}
        replay_score = stats.ndcg(hit & was, every)
        rows[model] = {
            "label": label, "played_before_share": stats.ratio_interval(was.sum(1).astype(float), (top >= 0).sum(1).astype(float)),
            "hits": float(all_hits.mean()), "new_hits": float((all_hits - replay_hits).mean()),
            "hits_that_are_replays": stats.ratio_interval(replay_hits, all_hits) if all_hits.sum() else None,
            "ndcg_all_from_replays": stats.ratio_interval(replay_score, scores[model]["all"]),
            "discovery_list": discovery_source(model),
            "ndcg_all": stats.mean_interval(scores[model]["all"]),
            "ndcg_discovery": stats.mean_interval(scores[model]["discovery"]),
        }
    out["models"] = rows
    out["paired"] = {
        f"ranker_minus_{m}": {view: stats.mean_interval(scores["ranker"][view] - scores[m][view]) for view in ("all", "discovery")}
        for m in MODELS if m != "ranker"}
    order = {view: sorted(MODELS, key=lambda m: -float(scores[m][view].mean())) for view in ("all", "discovery")}
    out["order"] = order
    out["project_ab_test"] = project_ab(scores)
    out["largest_gap_to_published_scores"] = largest_gap(rows)
    db.save("offline", out)
    draw()


def project_ab(scores: dict[str, dict[str, npt.NDArray[np.float64]]]) -> dict[str, object]:
    """The project's own A/B test, and the same comparison against an honest rival."""
    ab = json.loads((RUNS / "ab.json").read_text(encoding="utf-8"))["results"]
    return {
        "note": "A replay simulation of one recorded day, not an experiment: nobody saw either list. Its arm A is weak: "
                "SASRec-64 with a bonus for familiar tracks, which simply replaying favourites beats.",
        "metric": ab["metric"], "simulated": ab["simulated"],
        "published_difference": {k: ab["effect"][k] for k in ("a", "b", "diff", "lo", "hi")},
        "ranker_minus_weak_arm_hits": stats.mean_interval(scores["ranker"]["hits"] - scores["sasrec64"]["hits"]),
        "favourites_minus_weak_arm_hits": stats.mean_interval(scores["own_history"]["hits"] - scores["sasrec64"]["hits"]),
        "ranker_minus_favourites_hits": stats.mean_interval(scores["ranker"]["hits"] - scores["own_history"]["hits"]),
    }


def published(model: str) -> dict[str, float]:
    tables = json.loads((RUNS / "tables.json").read_text(encoding="utf-8"))["results"]["tables"]
    rows = next(t["rows"] for t in tables if t["id"] == "overall")
    values = next(r["values"] for r in rows if r["model"] == PUBLISHED[model])
    return {"ndcg_all": values["ndcg@10"]["v"], "ndcg_discovery": values["discovery_ndcg@10"]["v"]}


def largest_gap(rows: dict[str, dict]) -> float:
    """Largest difference between a score rebuilt here and the project's published one."""
    return max(abs(rows[m][view]["value"] - v) for m in rows for view, v in published(m).items())


def draw() -> None:
    """One figure, read from results/offline.json."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    blue, orange, grey, ink = "#0072B2", "#D55E00", "#8A8F98", "#22262B"
    o = db.load("offline")
    db.FIGURES.mkdir(exist_ok=True)
    style = {"axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": grey, "text.color": ink, "font.size": 10}
    with plt.rc_context(style):
        fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.9), sharey=True)
        order = o["order"]["all"]
        for ax, view, title in zip(axes, ("ndcg_all", "ndcg_discovery"), ("All tracks, replays count", "Discovery: only never-played tracks count")):
            top = max(o["models"][m][view]["hi"] for m in order)
            for i, m in enumerate(order):
                r = o["models"][m][view]
                colour = {"ranker": blue, "own_history": orange}.get(m, grey)
                ax.barh(i, r["value"], 0.6, color=colour)
                ax.plot([r["lo"], r["hi"]], [i, i], color=ink, lw=1.2)
                ax.text(r["hi"] + 0.02 * top, i, f"{r['value']:.3f}", va="center", fontsize=9)
            ax.set(xlim=(0, top * 1.15), xlabel="NDCG@10 (0 to 1), 95% interval")
            ax.set_title(title, loc="left", fontsize=10.5)
        axes[0].set_yticks(range(len(order)), [o["models"][m]["label"] for m in order])
        axes[0].invert_yaxis()
        fig.suptitle("Replaying favourites ranks second on the usual score and last on discovery", x=0.01, ha="left", weight="bold", fontsize=12)
        fig.text(0.01, -0.04, "One recorded day, nobody was shown these lists. Scales differ between the panels.", fontsize=9)
        fig.tight_layout()
        fig.savefig(db.FIGURES / "offline_two_views.png", dpi=140, bbox_inches="tight", facecolor="white")
        plt.close(fig)
