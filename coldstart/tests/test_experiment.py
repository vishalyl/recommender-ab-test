"""Experiment design: hand-worked cases, published worked examples, and simulations where the truth is known."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import duckdb
import numpy as np
import pytest
from scipy import stats as st
from src import db, stats
from src import experiment as ex


@pytest.fixture(scope="module")
def saved() -> dict:
    return db.load("experiment")


def test_sample_size_matches_published_examples() -> None:
    # Kohavi et al. 2009, "Controlled experiments on the web": n = 16 sd^2 / effect^2 per group.
    # 5% conversion and a 5% change: 121,600. Mean 3.75, sd 30 and a 5% change: 409,600.
    exact = 2 * (st.norm.ppf(0.975) + st.norm.ppf(0.8)) ** 2          # 15.7, which they round up to 16
    assert stats.sample_size(np.sqrt(0.05 * 0.95), 0.0025) == pytest.approx(121_600 * exact / 16, abs=1)
    assert stats.sample_size(30, 0.1875) == pytest.approx(409_600 * exact / 16, abs=1)
    assert stats.sample_size(1, 0.5) == 63                            # Cohen: 64 with the t correction


def test_detectable_effect_inverts_sample_size() -> None:
    assert stats.detectable(3.0, stats.sample_size(3.0, 0.2)) == pytest.approx(0.2, rel=1e-3)


def test_z_score_equals_welch() -> None:
    rng = np.random.default_rng(3)
    y = rng.exponential(size=40)
    marks = ex.random_halves(40, 1, 0)
    on = marks[0] == 1
    assert ex.z_scores(marks, y)[0, 0] == pytest.approx(st.ttest_ind(y[on], y[~on], equal_var=False).statistic)
    lifted = st.ttest_ind(1.1 * y[on], y[~on], equal_var=False).statistic
    assert ex.z_scores(marks, y, 1.1 * y)[0, 0] == pytest.approx(lifted)


def test_random_halves_are_halves() -> None:
    assert (ex.random_halves(11, 5, 0).sum(1) == 5).all()


def test_cuped_by_hand() -> None:
    y, x = np.array([1.0, 2.0, 3.0, 6.0]), np.array([0.0, 1.0, 2.0, 3.0])
    # slope = 8 / 5 = 1.6, x centred = -1.5, -0.5, 0.5, 1.5
    np.testing.assert_allclose(stats.cuped(y, x), [3.4, 2.8, 2.2, 3.6])
    assert ex.saved_variance(y, x) == pytest.approx(np.corrcoef(y, x)[0, 1] ** 2)


def test_before_and_after_never_mix() -> None:
    con = duckdb.connect()
    con.execute("CREATE TABLE first_play (uid UINTEGER, d0 USMALLINT, back_day USMALLINT)")
    con.execute("""CREATE TABLE listener_day (uid UINTEGER, day USMALLINT, listens UINTEGER, short_listens UINTEGER,
                   hours FLOAT, dislikes USMALLINT)""")
    con.execute("""INSERT INTO first_play VALUES
        (1, 100, 103),   -- found and kept before the test: covariate only
        (1, 126, 129),   -- found before, returned during: neither
        (1, 128, 130),   -- found and kept in the test: outcome only, on day 130
        (1, 150, 156),   -- returned after the test: neither
        (1, 140, NULL),  -- never returned
        (2, 130, 131)    -- a listener outside the population""")
    con.execute("INSERT INTO listener_day VALUES (1, 127, 5, 1, 0.5, 0), (1, 128, 7, 2, 0.7, 1), (1, 155, 3, 0, 0.1, 0), (1, 156, 9, 0, 1, 0)")
    users = np.array([1])
    before, after = ex.daily(con, users, 100, 28), ex.daily(con, users, 128, 28)
    assert before["kept"].sum() == 1 and before["kept"][0, 3] == 1
    assert after["kept"].sum() == 1 and after["kept"][0, 2] == 1
    assert before["listens"].sum() == 5 and after["listens"].sum() == 10 and after["active_days"].sum() == 2


def test_population_uses_only_days_before_the_test() -> None:
    con = duckdb.connect()
    con.execute("CREATE TABLE listener_day AS SELECT * FROM (VALUES (1, 0), (1, 99), (2, 60), (2, 99), (3, 0), (3, 100), (4, 0), (4, 71)) t(uid, day)")
    # 2 is too new, 3 was active only from the first test day on, 4 stopped one day too early
    assert ex.population(con, 100).tolist() == [1]


def test_obrien_fleming_matches_published_limits() -> None:
    # Standard table for Lan-DeMets O'Brien-Fleming-type spending, two-sided 5%, equally spaced looks
    np.testing.assert_allclose(ex.obrien_fleming_limits(4), [4.333, 2.963, 2.359, 2.014], atol=0.004)
    np.testing.assert_allclose(ex.obrien_fleming_limits(2), [2.963, 1.969], atol=0.004)
    assert ex.obrien_fleming_limits(1)[0] == pytest.approx(1.96, abs=0.003)


def test_rules_on_a_textbook_random_walk() -> None:
    """Independent equal daily steps: known answers, unlike the real metric."""
    rng = np.random.default_rng(5)
    walk = np.cumsum(rng.normal(size=(40_000, 28)), axis=1)
    z = (walk / np.sqrt(np.arange(1, 29)))[:, 1:]
    limits = ex.look_limits(0.04 / np.arange(2, 29))
    found = {rule: r["declared"]["value"] for rule, r in ex.peeking(z, limits).items()}
    assert found["one look at day 28"] == pytest.approx(0.05, abs=0.005)
    assert found["O'Brien-Fleming, every week"] == pytest.approx(0.05, abs=0.005)
    assert found["plain test, every week"] == pytest.approx(0.126, abs=0.007)      # Armitage et al. 1969, 4 looks
    assert 0.2 < found["plain test, every day"] < 0.3
    assert found["always-valid, every day"] < 0.05


def test_peeking_by_hand() -> None:
    z = np.zeros((4, 27))
    z[0, 0], z[1, 5], z[2, 26] = 2.0, -2.0, 2.0            # days 2, 7 and 28
    r = ex.peeking(z, ex.look_limits(np.full(27, 0.01)))
    assert r["plain test, every day"]["declared"]["value"] == 0.75
    assert r["plain test, every day"]["mean_days"] == (2 + 7 + 28 + 28) / 4
    assert r["plain test, every day"]["declared_a_fall"] == 0.25
    assert r["plain test, every week"]["declared"]["value"] == 0.5
    assert r["one look at day 28"]["declared"]["value"] == 0.25
    assert r["O'Brien-Fleming, every week"]["declared"]["value"] == 0


def test_wrong_unit_is_exposed_when_listeners_differ() -> None:
    rng = np.random.default_rng(2)
    listens = np.full(400, 100.0)
    marks = ex.random_halves(400, 3000, 1)
    alike = ex.short_share_scores(marks, rng.binomial(100, 0.4, 400).astype(float), listens)
    apart = ex.short_share_scores(marks, rng.binomial(100, rng.beta(1, 1.5, 400)).astype(float), listens)
    rate = lambda z: float((np.abs(z) > 1.96).mean())
    assert rate(alike["plays_as_unit"]) == pytest.approx(0.05, abs=0.025)
    assert rate(apart["plays_as_unit"]) > 0.6
    assert rate(apart["listeners_as_unit"]) == pytest.approx(0.05, abs=0.015)


def test_capping_hides_part_of_the_lift() -> None:
    y = np.array([10.0, 10.0, 10.0, 100.0])
    r = ex.capped_metric(y, np.array([0.0, 5.0, 20.0, 20.0]), 1.0, 0.1)
    assert r["cap"] == 20 and r["listeners_capped"] == 0.25
    assert r["lift_seen"] == pytest.approx(3 / 50)          # three listeners gain 1 each, the capped one nothing


def test_saved_results_hang_together(saved: dict) -> None:
    kept = saved["sizes"]["28"]["kept"]
    assert kept["per_arm"]["5%"]["plain"] == pytest.approx(stats.sample_size(kept["sd"], 0.05 * kept["mean"]), abs=2)
    assert kept["per_arm"]["5%"]["cuped"] == pytest.approx(kept["per_arm"]["5%"]["plain"] * (1 - kept["saved"]), abs=2)
    assert kept["saved"] == pytest.approx(saved["cuped_correlation"] ** 2, abs=1e-5)
    for name in ("plain", "cuped"):                          # honest tests stay near 5%
        assert abs(saved["aa"][name]["value"] - 0.05) < 3 * saved["aa"][name]["se"]
    looks = saved["peeking"]["0%"]
    assert looks["O'Brien-Fleming, every week"]["declared"]["hi"] < 0.055
    assert looks["one look at day 28"]["declared"] == saved["aa"]["cuped"]
    assert all(len(r["by_day"]) == 27 and r["by_day"][-1] == pytest.approx(r["declared"]["value"]) for r in looks.values())
    assert saved["formula_check"]["same_shift_for_all"]["value"] == pytest.approx(0.8, abs=0.02)
