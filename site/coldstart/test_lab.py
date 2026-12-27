"""Checks for the lab: .venv/Scripts/python.exe -m pytest -q test_lab.py (in this folder)"""
from __future__ import annotations

import json
import re
import subprocess
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("coldstart_build_lab", HERE / "build_lab.py")
build_lab = module_from_spec(spec)
spec.loader.exec_module(build_lab)
SCRIPT = (HERE / "lab.js").read_text(encoding="utf-8")
DATA = json.loads((HERE / "lab_data.js").read_text(encoding="utf-8").split("LAB_DATA = ")[1].rstrip(";\n"))
RATES = """const n=40000,out={};for(const real of[false,true]){const c={daily:0,weekly:0,end:0};for(let i=0;i<n;i++){const t=L.test(i,real);
c.daily+=!!t.daily/n;c.weekly+=!!t.weekly/n;c.end+=(Math.abs(t.days.at(-1).z)>1.96)/n}out[real]=c}"""


def node(expression: str, before: str = "") -> object:
    files = [json.dumps((HERE / f).as_posix()) for f in ("lab_data.js", "lab.js")]
    code = f"require({files[0]});const L=require({files[1]});{before};console.log(JSON.stringify({expression}))"
    return json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)


def test_data_is_current() -> None:
    assert (HERE / "lab_data.js").read_text(encoding="utf-8") == build_lab.render()


def test_numbers_are_the_saved_ones() -> None:
    e, o, c = (build_lab.load(n) for n in ("experiment", "offline", "causal"))
    a = DATA["analyst"]
    assert round(a["daily"]["value"], 3) == 0.172 and round(a["weekly"]["value"], 3) == 0.048
    assert a["daily"] == e["peeking"]["0%"]["plain test, every day"]["declared"] and a["per_group"] * 2 == e["window"]["listeners"]
    for m in DATA["race"]["models"]:
        assert (m["all"], m["new"]) == (o["models"][m["id"]]["ndcg_all"], o["models"][m["id"]]["ndcg_discovery"])
    saved = [c["effects"]["back30"], c["overlap_weights"], *c["checks"].values()]
    assert len(DATA["needle"]["items"]) == 8 == len(saved)
    assert {(i["diff"], i["lo"], i["hi"]) for i in DATA["needle"]["items"]} == {(s["diff"], s["lo"], s["hi"]) for s in saved}


def test_the_game_behaves_like_the_saved_simulation() -> None:
    e, game = build_lab.load("experiment")["peeking"], node("out", RATES)
    rate = {k: {r: v["declared"]["value"] for r, v in e[k].items()} for k in ("0%", "10%")}
    assert game["false"]["daily"] == pytest.approx(rate["0%"][build_lab.DAILY], abs=0.01)
    assert game["false"]["end"] == pytest.approx(rate["0%"]["one look at day 28"], abs=0.015)
    assert 0.03 < game["false"]["weekly"] < rate["0%"][build_lab.WEEKLY]                      # "slightly fewer here"
    assert game["true"]["daily"] == pytest.approx(rate["10%"][build_lab.DAILY], abs=0.04)      # not fitted: a real check
    assert game["true"]["weekly"] == pytest.approx(rate["10%"][build_lab.WEEKLY], abs=0.03)
    assert game["true"]["end"] == pytest.approx(rate["10%"]["one look at day 28"], abs=0.03)


def test_deck_and_errors() -> None:
    assert node("Array.from({length:200},(_,i)=>L.hasEffect(i)).filter(Boolean).length") == 80   # two in every five
    assert node("L.test(3)") == node("L.test(3)")                                                # same tests for everyone
    row = build_lab.load("experiment")["sizes"]["28"]["kept"]
    assert node("L.error(28,0)") == pytest.approx(row["cv"] * ((1 - row["saved"]) * 2 / DATA["analyst"]["per_group"]) ** 0.5)


def test_claims_made_in_words() -> None:
    models = {m["id"]: m for m in DATA["race"]["models"]}
    assert max(models.values(), key=lambda m: m["all"]["value"])["id"] == "ranker" == max(models.values(), key=lambda m: m["new"]["value"])["id"]
    assert models["own_history"]["new"]["value"] == 0 and models["own_history"]["known"] == 1    # it never suggests a new song
    items = DATA["needle"]["items"]
    assert any(i["lo"] > 0 for i in items) and any(i["hi"] < 0 for i in items)
    brute = max(sum(i["lo"] <= v / 1e5 <= i["hi"] for i in items) for v in range(-6000, 6000))
    assert node("L.agreement(LAB_DATA.needle.items)") == brute < len(items)
    assert max(abs(i[k]) for i in items for k in ("lo", "hi")) < 0.055                           # everything fits on the dial
    assert DATA["needle"]["uneven"] == 4 and DATA["needle"]["factors"] == 13
    assert "Groups still uneven." in SCRIPT  # said beside the planned number, not only in the details
    assert "effect changes sign" not in SCRIPT and "cannot tell" in SCRIPT


def test_safe_to_publish() -> None:
    names = ["lab.js", "lab.css", "lab_data.js"]
    if (HERE / "lab_dev.html").exists():                                                         # a tool page, left out of the public copy
        names.append("lab_dev.html")
    for name in names:
        text = (HERE / name).read_text(encoding="utf-8")
        assert not re.search(r"[A-Za-z]:[\\/](?!/)|/Users/|file:|fetch\(|localhost|https?://|\buid\b", text), name
    assert sum((HERE / n).stat().st_size for n in (*names, "build_lab.py", "test_lab.py")) < 500_000
    css = re.sub(r"/\*.*?\*/", "", (HERE / "lab.css").read_text(encoding="utf-8"), flags=re.S)
    for rule in re.findall(r"([^{}]+)\{", css):
        assert rule.strip().startswith("@") or all(s.strip().startswith((".lab", ".view:has", ".pane:has")) for s in re.sub(r"\([^()]*\)", "", rule).split(",")), rule
