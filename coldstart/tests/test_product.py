"""SQL and statistics against hand-worked cases, checks of the cache against the raw log, and the documents."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import duckdb
import numpy as np
import pandas as pd
import pytest
from src import causal, db, describe, render, segments, stats

DAY = 86_400
needs_cache = pytest.mark.skipif(not (db.CACHE.exists() and db.SOURCE.exists()), reason="needs the local dataset")


def log(rows: list[tuple]) -> duckdb.DuckDBPyConnection:
    """A tiny log: listener, second, track, organic (1/0), % played, length, kind. All cached tables are built from it."""
    con = duckdb.connect()
    frame = pd.DataFrame(rows, columns=["uid", "timestamp", "item_id", "is_organic", "played_ratio_pct", "track_length_seconds", "event_type"])
    con.register("frame", frame)
    con.execute("""CREATE TABLE raw AS SELECT uid::UINTEGER uid, "timestamp"::UINTEGER "timestamp", item_id::UINTEGER item_id,
        is_organic::UTINYINT is_organic, played_ratio_pct::USMALLINT played_ratio_pct,
        track_length_seconds::UINTEGER track_length_seconds, event_type FROM frame""")
    con.execute(db.sql("01_events.sql").replace("read_parquet($source)", "raw"))
    con.execute("CREATE TABLE item_first (item UINTEGER, first_day USMALLINT, listeners UINTEGER, listens UINTEGER)")
    con.execute("CREATE TABLE item_week (item UINTEGER, week USMALLINT, plays UINTEGER, listeners USMALLINT, organic_share FLOAT)")
    for part in range(8):
        for statement in db.statements("01b_items.sql"):
            con.execute(statement, {"part": part})
    con.execute("""CREATE TABLE first_play (uid UINTEGER, item UINTEGER, t0 UINTEGER, d0 USMALLINT, rec BOOLEAN, pct0 USMALLINT,
        len UINTEGER, listens UINTEGER, back_day USMALLINT, back_day_organic USMALLINT, back_days_30 UTINYINT, feedback_before BOOLEAN)""")
    con.execute("""CREATE TABLE sessions (uid UINTEGER, session UINTEGER, t_start UINTEGER, day USMALLINT, listens UINTEGER,
        seconds FLOAT, rec_share FLOAT)""")
    for name in ("02_first_plays.sql", "03_sessions.sql"):
        con.execute(db.sql(name), {"lo": 0, "hi": 100})
    con.execute(db.sql("04_listener_days.sql"))
    causal.build(con)
    return con


@pytest.fixture(scope="module")
def tiny() -> duckdb.DuckDBPyConnection:
    return log([
        (1, 0, 9, 1, 100, 200, "listen"),
        (1, 70 * DAY, 5, 0, 100, 200, "listen"),            # first play of track 5: recommended, day 70
        (1, 70 * DAY + 600, 5, 0, 100, 200, "listen"),      # same day: a loop, not a return
        (1, 72 * DAY, 5, 1, 30, 200, "listen"),             # later day but under half: not a return
        (1, 75 * DAY, 5, 0, 90, 200, "listen"),             # return, started by the recommender
        (1, 110 * DAY, 5, 1, 90, 200, "listen"),            # own choice, but 40 days later
        (1, 80 * DAY, 6, 1, 40, 100, "listen"),             # first play of track 6: organic, never again
        (1, 79 * DAY, 7, 1, None, None, "like"),            # liked before its first play: not comparable
        (1, 80 * DAY + 3000, 7, 1, 100, 100, "listen"),
        (2, 62 * DAY, 5, 1, 100, 200, "listen"),            # new to the log: too little history
    ])


def test_returns_are_full_plays_on_a_later_day(tiny) -> None:
    row = tiny.execute("SELECT d0, rec, back_day, back_day_organic, back_days_30, listens FROM first_play WHERE uid = 1 AND item = 5").fetchone()
    assert row == (70, True, 75, 110, 1, 5)
    assert tiny.execute("SELECT back_day FROM first_play WHERE uid = 1 AND item = 6").fetchone() == (None,)


def test_cohort_keeps_only_comparable_first_plays(tiny) -> None:
    rows = tiny.execute("""SELECT item, back30, back30_organic, back7, pop, track_age, prior_listens, session_seconds
                           FROM cohort ORDER BY uid, item""").fetchall()
    # track 7 was liked before, listener 2 has no history, day 0 is before the washout
    assert rows == [(5, True, False, True, 1, 8, 0, 0), (6, False, False, False, 0, 0, 1, 0)]


def test_control_leaves_out_the_track_itself(tiny) -> None:
    # In the week after day 70 listener 1 played only track 5 again (days 72 and 75).
    assert tiny.execute("SELECT other_next_listens FROM cohort WHERE item = 5").fetchone() == (0,)


def test_sessions_split_after_half_an_hour(tiny) -> None:
    assert tiny.execute("SELECT listens FROM sessions WHERE uid = 1 AND day IN (70, 80) ORDER BY t_start").fetchall() == [(2,), (1,), (1,)]


def test_matching_weights_cells_by_recommended_plays() -> None:
    con = duckdb.connect()
    rows = [(1, 0, 1, 1), (1, 0, 1, 0), (1, 0, 0, 0), (1, 1, 1, 1), (1, 1, 0, 1), (1, 1, 0, 0), (2, 0, 1, 1)]
    con.register("frame", pd.DataFrame(rows, columns=["uid", "cell", "rec", "y"]))
    other = ", ".join(f"y AS {o}" for o in causal.OUTCOMES)
    con.execute(f"CREATE TABLE plays AS SELECT uid, cell, rec = 1 AS rec, {other} FROM frame")
    out = causal.matched_sums(con, "uid, cell", everyone=True)
    # cell 0: two recommended, mean 1/2, control 0. cell 1: one, mean 1, control 1/2. Listener 2 has no control.
    assert out["uid"].tolist() == [1] and out["nt"].tolist() == [3]
    assert out["t_back30"][0] == pytest.approx(2) and out["c_back30"][0] == pytest.approx(0.5)


def test_overlap_weights_remove_a_known_confounder() -> None:
    rng = np.random.default_rng(0)
    z = rng.random(40_000) < 0.5
    t = rng.random(len(z)) < np.where(z, 0.8, 0.2)
    y = rng.random(len(z)) < np.where(z, 0.6, 0.2)          # treatment does nothing
    rows = pd.DataFrame({"uid": np.arange(len(z)), "item": np.arange(len(z)), "rec": t, "back30": y})
    e = np.where(z, 0.8, 0.2)
    crude = causal.weighted_effect(rows, np.ones(len(z)))
    fixed = causal.weighted_effect(rows, np.where(t, 1 - e, e))
    assert crude["lo"] > 0.2 and fixed["lo"] < 0 < fixed["hi"]


def test_small_statistics_by_hand() -> None:
    assert stats.e_value(2.0) == pytest.approx(2 + np.sqrt(2)) == stats.e_value(0.5)
    np.testing.assert_allclose(stats.holm([0.01, 0.04, 0.03]), [0.03, 0.06, 0.06])
    assert stats.gini([1, 1, 1, 1]) == pytest.approx(0) and stats.gini([0, 0, 0, 1]) == pytest.approx(0.75)
    x, t = np.array([1.0, 3, 0, 0]), np.array([True, True, False, False])
    assert stats.smd(x, t, np.array([1.0, 3, 1, 1]), 2.0) == pytest.approx(1.25)


def test_percentage_gain_sizes() -> None:
    assert [stats.sample_size_percentage(2.001561, 0.177357, e) for e in (0.05, 0.10)] == [21_761, 5_723]     # REVIEW.md, separate code
    assert stats.detectable_percentage(2.001561, 0.177357, 21_761) == pytest.approx(0.05, abs=1e-5)
    rng = np.random.default_rng(0)
    x = rng.gamma(1, 2, 200_000)
    y = x + rng.gamma(1, 2, len(x))
    left = stats.cuped(y, x)
    spread = left.var() + (left + 0.03 * y).var()               # both arms, directly
    direct = (2.8016 / (0.03 * y.mean())) ** 2 * spread
    assert stats.sample_size_percentage(y.std() / y.mean(), 1 - left.var() / y.var(), 0.03) == pytest.approx(direct, rel=0.01)


def test_repeat_gaps_by_hand() -> None:
    con = log([(1, 0, 5, 0, 100, 200, "listen"), (1, 240 * 3600, 5, 0, 100, 200, "listen"), (1, 440 * 3600 - 1, 5, 1, 100, 200, "listen"),
               (1, 500 * 3600, 5, 1, 100, 200, "listen")])      # the last gap, 60 hours, is too short to count
    assert con.execute(db.sql("11_repeat_gaps.sql")).fetchall() == [(1, False, 199, 0, 1), (1, True, 240, 0, 1)]


def test_segment_stability_tells_groups_from_a_blob() -> None:
    rng = np.random.default_rng(0)
    groups = np.concatenate([rng.normal(c, 0.2, (150, 6)) for c in (0, 3, 6)])
    blob = segments.null_like(rng.normal(size=(450, 6)))
    assert segments.stability(groups, 3, 5) > 0.99 > segments.stability(blob, 3, 5)


@needs_cache
def test_cache_holds_the_whole_log() -> None:
    con = db.connect()
    raw = con.execute(f"SELECT count(*), count(*) FILTER (event_type = 'listen') FROM read_parquet('{db.SOURCE}')").fetchone()
    assert con.execute("SELECT count(*), count(*) FILTER (kind = 'listen') FROM events").fetchone() == raw
    for query in ("SELECT sum(listens) FROM first_play", "SELECT sum(listens) FROM sessions", "SELECT sum(listens) FROM listener_day",
                  "SELECT sum(listens) FROM item_first"):
        assert con.execute(query).fetchone()[0] == raw[1], query
    low, high, history = con.execute("""SELECT min(d0), max(d0), min(d0 - s) FROM cohort
        JOIN (SELECT uid, min(day) s FROM listener_day GROUP BY uid) USING (uid)""").fetchone()
    assert low >= 60 and high <= 269 and history >= 60
    assert con.execute("SELECT count(*) = count(DISTINCT (uid, item)) FROM cohort").fetchone()[0]


@needs_cache
def test_first_plays_agree_with_a_separate_pandas_version() -> None:
    con = db.connect()
    for (uid,) in con.execute("SELECT uid FROM (SELECT DISTINCT uid FROM first_play) ORDER BY hash(uid) LIMIT 5").fetchall():
        e = con.execute(f"""SELECT item_id AS item, "timestamp" AS t, is_organic AS o, played_ratio_pct AS p
                            FROM read_parquet('{db.SOURCE}') WHERE uid = {uid} AND event_type = 'listen'""").df()
        e["d"] = e["t"] // DAY
        e = e.sort_values(["t", "p", "o"], ascending=[True, False, False], kind="stable")
        first = e.groupby("item").first()
        e = e.join(first["d"].rename("d0"), on="item")
        back = e[(e["p"] >= 50) & (e["d"] > e["d0"])].groupby("item")["d"].min().reindex(first.index).astype(float)
        got = con.execute(f"SELECT item, d0, rec, pct0, back_day::DOUBLE AS b FROM first_play WHERE uid = {uid} ORDER BY item").df().set_index("item")
        assert (got["d0"] == first["d"]).all() and (got["pct0"] == first["p"]).all() and (got["rec"] == (first["o"] == 0)).all()
        pd.testing.assert_series_equal(got["b"], back, check_names=False, check_index_type=False)


def test_every_query_file_is_named_and_used() -> None:
    assert set(describe.named("10_overview.sql")) <= set(db.load("overview"))


@pytest.mark.parametrize("name", render.DOCUMENTS)
def test_document_numbers_come_from_the_results(name: str) -> None:
    text = (db.ROOT / name).read_text(encoding="utf-8")
    assert text == render.render(name) and "{{" not in text


def test_claims_in_words_hold_in_the_results() -> None:
    c, s, o, x = (db.load(n) for n in ("causal", "segments", "overview", "experiment"))
    assert c["effects"]["back30"]["lo"] > 0 and c["overlap_weights"]["lo"] < 0 < c["overlap_weights"]["hi"]
    assert c["checks"]["Same listener and same day (exploratory)"]["hi"] < 0
    assert c["effects"]["back30_organic"]["hi"] < 0 and c["overlap_weights_own_choice"]["hi"] < 0
    assert max(abs(r["overlap"]) for r in c["balance"]) < 0.1 < max(abs(r["matched"]) for r in c["balance"])
    assert 1 - c["effects"]["back30_organic"]["recommended"] / c["effects"]["back30"]["recommended"] > 0.5
    assert max(c["effects"][k]["p_holm"] for k in ("back30_organic", "back7", "full0", "back_days_30")) < 0.05
    assert c["groups"]["segment 2"]["lo"] > 0 > c["groups"]["segment 0"]["hi"]
    assert s["k"] == 3 and s["chosen_ari"] >= 0.8 and s["kept_segment"]["lo"] >= 0.6
    curve = {(r["rec"], r["wait"]): r["returned"] for r in o["return_curve"]}
    assert curve[False, 13] > curve[True, 13] and curve[True, 14] > curve[False, 14]
    assert o["own_choice_metric_exploratory"]["listeners"] == x["window"]["listeners"] == 2 * 3406
    size = x["sizes"]["28"]["kept"]["per_arm_percentage_gain"]["5%"]["cuped"]
    assert o["own_choice_metric_exploratory"]["per_arm_percentage_gain"]["5%"]["cuped"] < size and round(size / 3406) == 6
    power = x["formula_check_percentage_gain"]["same_percentage_for_all"]
    assert power["lo"] < 0.8 < power["hi"]
    assert {r["covariate"] for r in c["balance"] if abs(r["matched"]) > 0.1} == {"track_organic", "log_session_seconds", "len", "hour"}
    gaps = o["repeat_gaps_exploratory"]
    assert gaps["recommended"]["day_10_against_day_9"]["lo"] > 1.5 and gaps["organic"]["day_10_against_day_9"]["lo"] < 1 < gaps["organic"]["day_10_against_day_9"]["hi"]
    assert len(gaps["recommended"]["by_60_day_period"]) == 5 and min(gaps["recommended"]["by_60_day_period"]) > 1.5
    assert round(s["kept_without_groups_exploratory"]["value"], 2) == 0.72 and round(s["kept_segment"]["value"], 2) == 0.76   # typed in the notebook
