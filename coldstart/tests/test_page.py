"""The Streamlit page runs without errors and its planner agrees with the saved sample sizes."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

PAGE = Path(__file__).resolve().parents[2] / "app" / "pages" / "2_ColdStart.py"


def test_page_runs_and_reacts() -> None:
    app = AppTest.from_file(str(PAGE), default_timeout=60).run()
    assert not app.exception
    app.selectbox[0].select("Hours listened").run()
    app.toggle[0].set_value(False).run()
    app.radio[0].set_value("10%").run()
    app.radio[1].set_value("Only songs new to the listener").run()
    assert not app.exception


def test_planner_matches_saved_sizes() -> None:
    import json
    import re
    source = PAGE.read_text(encoding="utf-8")
    space: dict = {}
    body = re.search(r"def listeners_needed.*?rise\*\*2\)\)\n", source, re.S).group(0)
    exec("from math import ceil\nfrom statistics import NormalDist\n" + body, space)
    sizes = json.loads((PAGE.parents[2] / "coldstart/results/experiment.json").read_text(encoding="utf-8"))["sizes"]
    for days in sizes.values():
        for row in days.values():
            for rise, wanted in row["per_arm_percentage_gain"].items():
                for past, kind in ((True, "cuped"), (False, "plain")):
                    got = space["listeners_needed"](row, float(rise[:-1]) / 100, 0.8, past)
                    assert got == pytest.approx(wanted[kind], rel=1e-3, abs=1)
