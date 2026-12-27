"""Offline metric: hand-worked cases, and agreement with the project's corrected published scores."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pytest
from src import db, offline, stats

needs_source = pytest.mark.skipif(not (Path(__file__).resolve().parents[3] / "projects/coldstart/reports/runs/tables.json").exists(), reason="needs the source data, which is not in this repository")


@pytest.fixture(scope="module")
def saved() -> dict:
    return db.load("offline")


def test_contains() -> None:
    assert offline.contains(np.array([2, 5, 9]), np.array([5, 1, 9, 10])).tolist() == [True, False, True, False]


def test_keys_keep_listener_and_track_apart() -> None:
    k = offline.keys(np.array([1, 2], dtype=np.uint32), np.array([9_999_999, 0], dtype=np.uint32))
    assert k.tolist() == [19_999_999, 20_000_000]


def test_first_unplayed() -> None:
    items = np.array([[7, 8, 9, 6], [1, 2, -1, -1]])
    played = np.array([[True, False, True, False], [False, True, False, False]])
    assert offline.first_unplayed(items, played, k=3).tolist() == [[8, 6, -1], [1, -1, -1]]


def test_ndcg_by_hand() -> None:
    hits = np.array([[True, False, True], [False, False, False], [True, True, True]])
    # listener 0: (1 + 0.5) / (1 + 1/log2(3)); listener 2 has 5 right answers but only 3 places: ideal
    np.testing.assert_allclose(stats.ndcg(hits, np.array([2, 1, 5])), [1.5 / (1 + 1 / np.log2(3)), 0, 1])


@needs_source
def test_discovery_uses_the_list_the_project_scores() -> None:
    assert offline.discovery_source("itemknn") == "discovery_test"
    assert offline.discovery_source("two_tower") == "test_no_offset"     # the bonus list is full of played tracks
    assert offline.discovery_source("own_history") == "test"


@needs_source
def test_a_missing_list_is_an_error() -> None:
    with pytest.raises(ValueError, match="no list"):
        offline.saved_lists("ranker", np.array([-1]), "test")


@needs_source
def test_every_score_equals_the_published_one(saved: dict) -> None:
    for model, row in saved["models"].items():
        for view, value in offline.published(model).items():
            assert row[view]["value"] == pytest.approx(value, abs=1e-6), (model, view)


def test_headline_scores(saved: dict) -> None:
    pipeline = saved["models"]["ranker"]
    assert round(pipeline["ndcg_discovery"]["value"], 4) == 0.0426
    assert round(pipeline["ndcg_all"]["value"], 4) == 0.2333
    assert round(pipeline["played_before_share"]["value"], 2) == 0.97


@needs_source
def test_agrees_with_the_projects_paired_comparison(saved: dict) -> None:
    theirs = json.loads((offline.RUNS / "compare.json").read_text(encoding="utf-8"))["results"]
    assert (saved["listeners"], saved["discovery_listeners"]) == (theirs["test_users"], theirs["discovery_users"])
    ours = saved["paired"]["ranker_minus_two_tower"]["discovery"]
    assert ours["value"] == pytest.approx(theirs["discovery"]["Two-tower"]["ndcg@10"]["difference"]["v"], abs=1e-6)


def test_ab_test_is_labelled_a_simulation_with_a_weak_arm(saved: dict) -> None:
    ab = saved["project_ab_test"]
    assert ab["simulated"] is True and "weak" in ab["note"] and "simulation" in ab["note"]
    assert ab["ranker_minus_favourites_hits"]["hi"] < ab["ranker_minus_weak_arm_hits"]["lo"] / 4
    assert ab["ranker_minus_weak_arm_hits"]["value"] == pytest.approx(
        ab["ranker_minus_favourites_hits"]["value"] + ab["favourites_minus_weak_arm_hits"]["value"], abs=1e-5)
