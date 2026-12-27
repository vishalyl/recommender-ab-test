"""Checks for this page: .venv/Scripts/python.exe -m pytest site/coldstart/test_site.py"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
# Loaded by path: every project page has its own build_data.py.
spec = spec_from_file_location("coldstart_build_data", HERE / "build_data.py")
build_data = module_from_spec(spec)
spec.loader.exec_module(build_data)
PAGE = (HERE / "index.html").read_text(encoding="utf-8")
SCRIPT = (HERE / "page.js").read_text(encoding="utf-8")
DATA = json.loads((HERE / "data.js").read_text(encoding="utf-8").split("window.DATA = ")[1].rstrip(";\n"))


def results(name: str) -> dict:
    return json.loads((build_data.PROJECT / "results" / f"{name}.json").read_text(encoding="utf-8"))


def node(expression: str) -> object:
    code = f"const P=require({json.dumps((HERE / 'planner.js').as_posix())}),S=require({json.dumps((HERE / 'sim.js').as_posix())});console.log(JSON.stringify({expression}))"
    return json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)


def test_data_is_current() -> None:
    assert (HERE / "data.js").read_text(encoding="utf-8") == build_data.render()


def test_every_number_on_the_page_exists() -> None:
    paths = re.findall(r'data-n="([^"]+)" data-f="(\w+)"', PAGE)
    assert len(paths) == PAGE.count("data-n=")
    for path, form in paths:
        value = DATA
        for key in path.split("."):
            value = value[key]
        assert value is not None and re.search(rf"\b{form}: |\bgap,", SCRIPT)


def test_headlines_match_results() -> None:
    offline, experiment, causal = results("offline"), results("experiment"), results("causal")
    assert DATA["offline"]["models"]["ranker"]["ndcg_discovery"] == offline["models"]["ranker"]["ndcg_discovery"]
    assert round(DATA["offline"]["models"]["ranker"]["ndcg_discovery"]["value"], 4) == 0.0426
    assert DATA["experiment"]["formula_check"] == experiment["formula_check"]
    assert DATA["experiment"]["window"]["listeners"] == experiment["window"]["listeners"]
    assert DATA["causal"]["main"]["diff"] == causal["effects"]["back30"]["diff"]


def test_claims_made_in_words() -> None:
    offline, looks, causal = DATA["offline"], DATA["experiment"]["false_alarms"], DATA["causal"]
    assert offline["models"]["ranker"]["hits_that_are_replays"]["lo"] > 0.95                       # almost every
    assert offline["models"]["own_history"]["ndcg_discovery"]["value"] == 0                        # zero on new songs
    assert offline["order"]["discovery"][0] == "ranker"                                            # still leads
    assert looks["plain test, every day"]["declared"]["value"] > 3 * 0.05                          # more than triples
    gaps = [causal["main"], causal["overlap"], *causal["checks"].values()]
    assert causal["main"]["lo"] > 0 and any(g["hi"] < 0 for g in gaps)                             # they do not agree
    assert causal["overlap"]["diff"] < 0 and all(causal["checks"][k]["hi"] < 0 for k in causal["checks"] if "exploratory" in k)
    assert causal["worst_balance"]["covariate"] == "track_organic" and causal["worst_balance"]["gap"] > 0.1
    step = DATA["overview"]["ten_day_step"]
    assert step["recommended"]["lo"] > 1.5 and step["organic"]["lo"] < 1 < step["organic"]["hi"]     # only one kind steps up
    assert DATA["segments"]["kept_without_groups_exploratory"]["value"] > 2 * DATA["segments"]["kept_by_chance"]
    chosen = [p["organic_share"] for p in DATA["segments"]["profile"]]
    assert DATA["segments"]["k"] == 3 and chosen == sorted(chosen, reverse=True)                   # names follow this order


def test_sample_size_known_example() -> None:
    # Textbook case: half a standard deviation, 5% two-sided, 80% power, equal spread: 62.8, so 63 per group.
    # A huge mean makes the relative rise tiny, so that the spread does not grow and the textbook formula applies.
    assert node("P.perGroup(1e6, 1, 0.5e-6, 0.8)") == 63
    # By hand: 2 * ((1.959964 + 1.281552) * 10 / 2) ** 2 = 525.4, so 526 per group at 90% power.
    assert node("P.perGroup(2e6, 10, 1e-6, 0.9)") == 526
    assert node("P.quantile(0.975)") == pytest.approx(1.959964, abs=1e-6)
    # Growing spread by hand: mean 10, sd 10, rise 100%: variances 100 and 400, 500 * 2.801585 ** 2 / 100 = 39.2.
    assert node("P.perGroup(10, 10, 1, 0.8)") == 40
    assert node("P.perGroup(10, 10, P.detectable(10, 10, 40, 0.8), 0.8)") == 40


@pytest.mark.parametrize("days", ["7", "14", "28"])
def test_planner_matches_the_project(days: str) -> None:
    row = results("experiment")["sizes"][days]["kept"]
    for lift, size in row["per_arm_percentage_gain"].items():
        for kind, saved in (("plain", 0), ("cuped", row["saved"])):
            here = node(f"P.perGroup({row['mean']}, {row['sd']}, {float(lift.rstrip('%')) / 100}, 0.8, {saved})")
            assert here == pytest.approx(size[kind], abs=2, rel=1e-5)


def test_smallest_rise_matches_the_project() -> None:
    e = results("experiment")
    row, group = e["sizes"]["28"]["kept"], e["window"]["listeners"] // 2
    rise = node(f"P.detectable({row['mean']}, {row['sd']}, {group}, 0.8, {row['saved']})")
    assert rise == pytest.approx(e["detectable_percentage_gain"]["cuped"], abs=1e-4)


def test_points_of_light_are_the_real_counts() -> None:
    lights, ranker, listeners = DATA["offline"]["lights"], results("offline")["models"]["ranker"], results("offline")["listeners"]
    assert lights == {"guesses": 45990, "correct": 8805, "known": 8744, "found": 61}
    assert lights["guesses"] == 10 * listeners
    # The saved means are rounded to six decimals, so times the listeners they must land on whole numbers.
    assert ranker["hits"] * listeners == pytest.approx(lights["correct"], abs=0.01)
    assert ranker["new_hits"] * listeners == pytest.approx(lights["found"], abs=0.01)
    assert lights["known"] / lights["correct"] == pytest.approx(ranker["hits_that_are_replays"]["value"], abs=1e-6)


def test_ten_day_bars_give_the_saved_step() -> None:
    hours = DATA["overview"]["repeat_hours"]
    assert hours["hour"] == list(range(216, 264))
    for side in ("recommended", "organic"):
        assert sum(hours[side][24:]) / sum(hours[side][:24]) == pytest.approx(DATA["overview"]["ten_day_step"][side]["value"], abs=1e-6)


@pytest.mark.parametrize(("rule", "limits", "called"), [("plain test, every day", "S.DAYS.map(()=>1.96)", 69), ("O'Brien-Fleming, every week", None, 19)])
def test_simulated_lines_show_the_saved_rates(rule: str, limits: str | None, called: int) -> None:
    e = DATA["experiment"]
    limits = limits or f"S.DAYS.map(d=>d%7?Infinity:{json.dumps(e['weekly_limits'])}[d/7-1])"
    by_day = e["false_alarms"][rule]["by_day"]
    setup = f"{{n:400,seed:28,correlation:{json.dumps(e['correlation_with_day_28'])},limits:{limits},byDay:{json.dumps(by_day)}}}"
    stops = node(f"S.crowd({setup}).map(t=>[t.stop,S.crossing(t.z,{limits})])")
    assert len(stops) == 400 and all(kept == real for kept, real in stops)
    for day, share in enumerate(by_day):
        assert abs(sum(0 <= stop <= day for stop, _ in stops) - 400 * share) <= 0.51
    assert sum(stop >= 0 for stop, _ in stops) == called


VIEWS = ["finding", "stop", "plan", "count", "findings", "method"]


def test_every_view_has_its_button() -> None:
    assert re.findall(r'<section class="view" id="view-(\w+)"', PAGE) == VIEWS
    assert re.findall(r'<a href="#(\w+)" data-tab="(\w+)"', PAGE) == [(v, v) for v in VIEWS]
    ids = set(re.findall(r'\bid="([^"]+)"', PAGE))
    assert not ids & set(VIEWS)                                                                    # an address never makes the browser jump
    assert set(re.findall(r'data-pane="([^"]+)"', PAGE)) <= set(re.findall(r'data-pane-of="([^"]+)"', PAGE))
    parts = set(re.findall(r'data-more="([^"]+)"', PAGE))
    assert all(v in parts or f"{v}/needle" in parts for v in re.findall(r'data-open="([^"]+)"', PAGE))


def test_page_cannot_scroll() -> None:
    css = (HERE / "page.css").read_text(encoding="utf-8")
    assert re.search(r"html, body \{[^}]*overflow: hidden", css) and "100dvh" in css


@pytest.mark.parametrize("part", ["fit", "use"])
def test_in_a_real_browser(part: str) -> None:
    """fit: every view at five window sizes, no page scroll, nothing cut off, no small text, no errors, no outside requests.
    use: whole games, every control and panel, keyboard, touch, Back, direct addresses, no WebGL, no drawing off screen."""
    script, lock = HERE / "check_screen.cjs", next((p / "tools" / "run_locked.py" for p in HERE.parents if (p / "tools" / "run_locked.py").exists()), None)
    if not script.exists() or lock is None or not (lock.parent / "node_modules" / "playwright").exists():
        pytest.skip("needs check_screen.cjs and Playwright")
    run = subprocess.run([sys.executable, str(lock), "ram", "--name", "coldstart", "--need-gb", "1", "--", "node", str(script), part],
                         capture_output=True, text=True, encoding="utf-8", timeout=3600)  # it may queue behind other browser jobs
    assert run.returncode == 0, run.stdout + run.stderr
    assert json.loads(run.stdout.strip().splitlines()[-1]) == []


def test_what_must_stay_visible() -> None:
    views = PAGE.split('<dialog id="panel"')[0]
    lab = (HERE / "lab.js").read_text(encoding="utf-8")
    assert "simulated tests" in views and "My reading, not documented" in views
    assert "Verdict: cannot tell" in lab and "Unproven" in (HERE / "groups.js").read_text(encoding="utf-8")
    for number in ("offline.models.ranker.hits_that_are_replays", "experiment.false_alarms.plain test, every day.declared", "experiment.false_alarms.O'Brien-Fleming, every week.declared"):
        assert f'data-n="{number}" data-f="pct1ci"' in views


def test_page_weight() -> None:
    files = [f for f in HERE.iterdir() if f.suffix in {".html", ".css", ".js"}] + [HERE.parent / "assets" / f for f in ("site.css", "charts.js", "bricolage.woff2")]
    assert sum(f.stat().st_size for f in files) < 1_500_000


def test_safe_to_publish() -> None:
    for name in ("index.html", "page.css", "page.js", "planner.js", "sim.js", "scenes.js", "figures.js", "groups.js", "data.js"):
        text = (HERE / name).read_text(encoding="utf-8")
        assert not re.search(r"[A-Za-z]:[\\/](?!/)|/Users/|file:|fetch\(|localhost", text), name
        assert not re.search(r'(src|<link[^>]*href)="(https?:)?//', text), name
    assert (HERE / "data.js").stat().st_size < 400_000
