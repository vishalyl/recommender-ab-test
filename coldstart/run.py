"""Rebuild everything: python run.py   (or name steps: python run.py causal docs)

Steps: cache cohort overview segments causal experiment offline docs. Results go to results/*.json.
"""
from __future__ import annotations

import sys
import time
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src import causal, db, describe, experiment, offline, segments  # noqa: E402

ANALYSES: dict[str, Callable] = {"overview": describe.run, "segments": segments.run, "causal": causal.run,
                                 "experiment": experiment.run, "offline": offline.run}
STEPS = ["cache", "cohort", *ANALYSES, "docs"]


def main(wanted: list[str]) -> None:
    unknown = set(wanted) - set(STEPS)
    if unknown:
        sys.exit(f"unknown step: {', '.join(sorted(unknown))}. Choose from: {' '.join(STEPS)}")
    start = time.time()
    for step in [s for s in STEPS if not wanted or s in wanted]:
        if step == "cache":
            db.ensure()
        elif step == "docs":
            from src import figures, render
            figures.draw_all()
            render.render_all()
        else:
            con = db.connect(read_only=step != "cohort")
            (causal.build if step == "cohort" else ANALYSES[step])(con)
            con.close()
        print(f"{time.time() - start:6.0f}s  {step}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
