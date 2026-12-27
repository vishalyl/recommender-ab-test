"""Write and execute analysis.ipynb: python build_notebook.py"""
from pathlib import Path

import nbformat as nbf
from nbclient import NotebookClient

HERE = Path(__file__).resolve().parent
CELLS = [
    ("md", "# What makes listeners come back to a song, and how should a new recommender be tested?\n\n"
           "Yandex Yambda 50M, anonymous. The publisher sampled the listeners, so nothing here describes all users of the service. "
           "Heavy results come from `results/` (built by `run.py`); the smaller steps run live."),
    ("code", "import numpy as np, pandas as pd\nfrom IPython.display import Image\nfrom src import causal, db, describe, stats\n"
             "con = db.connect()\nq = describe.named('10_overview.sql')\ncon.execute(q['totals']).df().round(3)"),
    ("md", "## 1. How people listen\nMost plays repeat a known song. Nearly everyone is active at the end, because the sample was drawn that way: churn cannot be measured."),
    ("code", "display(con.execute(q['repeat_share']).df().round(3), con.execute(q['alive_at_end']).df().round(3), con.execute(q['sessions']).df().round(2))"),
    ("code", "Image('figures/5_cohorts.png', width=750)"),
    ("md", "## 2. Three listener groups\n76% keep their group after two months, but data with no groups and equally persistent listeners keeps 72%. Useful to split a report, not types of people."),
    ("code", "s = db.load('segments')\ndisplay(pd.DataFrame(s['choices']).T.round(2))\npd.DataFrame(s['profile'], index=s['names']).drop(columns='segment').round(2)"),
    ("md", "## 3. Does a recommended first play lead to more returns?\nWithout adjustment, the two curves cross."),
    ("code", "Image('figures/2_return_curve.png', width=700)"),
    ("md", "The planned matching, live: the same listener, 30-day block, popularity and track age."),
    ("code", "causal.prepare(con)\nmatched = causal.matched_sums(con, causal.STRATA)\n"
             "live = {causal.OUTCOMES[o]: causal.effect(matched, o) for o in ('back30', 'back30_organic', 'back7')}\n"
             "pd.DataFrame(live).T[['recommended', 'organic', 'diff', 'lo', 'hi']].round(3)"),
    ("md", "It missed its balance target on four of 13 factors. The second method meets it on all, describes a somewhat different set of plays, and finds no clear difference. So the data **cannot tell** for the primary outcome. "
           "Returns that the listener starts (a secondary outcome in the plan) are lower either way, though intent (searching for a song you already like) could explain that."),
    ("code", "Image('figures/4_balance.png', width=750)"),
    ("code", "Image('figures/1_recommended_against_organic.png', width=850)"),
    ("md", "The bend at day 10: recommended repeats start to climb exactly 240 hours after the last play, organic ones do not (exploratory). "
           "Probably a rule of the service; that is inferred, not documented."),
    ("code", "Image('figures/6_ten_day_step.png', width=700)"),
    ("md", "## 4. Test design\nListeners per group from the spread measured here, if every listener gains the same percentage. CUPED uses each listener's previous month."),
    ("code", "x = db.load('experiment')\nk = x['sizes']['28']['kept']\n"
             "rows = [{'rise': f'{e:.0%}', 'plain': stats.sample_size_percentage(k['cv'], 0, e),\n"
             "         'with CUPED': stats.sample_size_percentage(k['cv'], k['saved'], e)} for e in (.02, .05, .1)]\npd.DataFrame(rows).set_index('rise')"),
    ("code", "Image('figures/experiment_peeking.png', width=800)"),
    ("md", "## 5. The usual offline score mostly rewards replays\nOne recorded day; nobody was shown these lists."),
    ("code", "Image('figures/offline_two_views.png', width=850)"),
    ("md", "## Conclusion\nTest live for four weeks, on new songs that listeners come back to, and count returns they start themselves separately. "
           "Do not claim from this log that recommendations cause more or fewer returns."),
]


def main() -> None:
    book = nbf.v4.new_notebook()
    book.cells = [nbf.v4.new_markdown_cell(t) if k == "md" else nbf.v4.new_code_cell(t) for k, t in CELLS]
    NotebookClient(book, timeout=300, kernel_name="python3", resources={"metadata": {"path": str(HERE)}}).execute()
    nbf.write(book, HERE / "analysis.ipynb")


if __name__ == "__main__":
    main()
