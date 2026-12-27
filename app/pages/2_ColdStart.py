"""ColdStart page: reads only coldstart/results/*.json."""
import json
from math import ceil
from pathlib import Path
from statistics import NormalDist

import altair as alt
import pandas as pd
import streamlit as st

RESULTS = Path(__file__).resolve().parents[2] / "coldstart" / "results"
BLUE, ORANGE = "#257de0", "#f47230"


@st.cache_data
def load(name: str) -> dict:
    return json.loads((RESULTS / f"{name}.json").read_text(encoding="utf-8"))


def listeners_needed(row: dict, rise: float, power: float, use_past: bool) -> int:
    """Listeners per group for a two-sided 5% test, if every listener gains the same percentage."""
    z = NormalDist().inv_cdf(0.975) + NormalDist().inv_cdf(power)
    left = 1 - row["saved"] if use_past else 1
    return ceil((z * row["cv"] / rise) ** 2 * (left * (2 + 2 * rise) + rise**2))


st.set_page_config(page_title="ColdStart", layout="wide")
st.title("What makes listeners come back to a song?")
overview, causal, experiment, offline, groups = (load(n) for n in ("overview", "causal", "experiment", "offline", "segments"))
st.write(f"{overview['totals']['listens'] / 1e6:.0f} million plays by {overview['totals']['listeners']:,} anonymous listeners over 300 days "
         "(Yandex Yambda). The publisher chose the sample, so these are not figures for all listeners.")

own, planned, any_ = causal["overlap_weights_own_choice"], causal["effects"]["back30"], causal["overlap_weights"]
a, b, c = st.columns(3)
a.metric("Listener starts the song again, after finding it alone", f"{own['organic']:.1%}")
a.caption("Within 30 days. Alone means not from a personalised feed or playlist. A secondary outcome in the plan.")
b.metric("The same, after a recommendation", f"{own['recommended']:.1%}")
b.caption("Comparable songs. People also search for songs they already like, so this is not proof of cause.")
c.metric("Returns of any kind (primary), difference in points", f"{100 * any_['diff']:+.1f}")
c.caption(f"95% interval {100 * any_['lo']:+.1f} to {100 * any_['hi']:+.1f}. "
          f"The planned matching, less well balanced and for a different set of plays, gave {100 * planned['diff']:+.1f}. We cannot tell.")

st.subheader("Plan a test of a new recommender")
METRICS = {"New songs that listeners come back to": "kept", "Hours listened": "hours", "Active days": "active_days"}
left, right = st.columns([1, 2])
with left:
    metric = METRICS[st.selectbox("What the test measures", list(METRICS))]
    rise = st.slider("Smallest rise worth finding, %", 1, 20, 5) / 100
    power = st.slider("Chance of finding it if it is real, %", 50, 95, 80) / 100
    use_past = st.toggle("Use each listener's earlier listening (CUPED)", value=True)
sizes = pd.DataFrame([{"Test length": f"{d} days", "Listeners per group": listeners_needed(experiment["sizes"][d][metric], rise, power, use_past)}
                      for d in ("7", "14", "28")])
with right:
    base = alt.Chart(sizes).encode(y=alt.Y("Test length:N", sort=None, title=None), x=alt.X("Listeners per group:Q", axis=alt.Axis(format=",d", tickCount=5)))
    st.altair_chart(base.mark_bar(color=BLUE, height=28) + base.mark_text(align="left", dx=5).encode(text=alt.Text("Listeners per group:Q", format=",")),
                    width="stretch", height=200)
    saved = experiment["sizes"]["28"][metric]["saved"]
    st.caption(f"Two groups of equal size, 5% false alarms, every listener gaining the same percentage. Over 28 days CUPED removes {saved:.0%} of the variance for this measure. "
               f"This dataset has {experiment['window']['listeners'] // 2:,} listeners per group.")

st.subheader("What happens if you check the results early?")
truth = st.radio("Real effect of the new recommender", ["0%", "5%", "10%"], horizontal=True,
                 format_func=lambda v: "None" if v == "0%" else f"{v} rise")
RULES = {"one look at day 28": "Look once, day 28", "plain test, every day": "Look every day",
         "O'Brien-Fleming, every week": "Weekly, stricter limits"}
lines = pd.DataFrame([{"Day": day, "Tests declared significant, %": 100 * v, "Rule": label} for rule, label in RULES.items()
                      for day, v in enumerate(experiment["peeking"][truth][rule]["by_day"], start=experiment["peeking_first_look_day"])])
chart = alt.Chart(lines).mark_line(strokeWidth=2.5, interpolate="step-after").encode(
    x=alt.X("Day:Q", scale=alt.Scale(domain=[1, 28])), y="Tests declared significant, %:Q",
    color=alt.Color("Rule:N", scale=alt.Scale(domain=list(RULES.values()), range=["#6a7078", ORANGE, BLUE]), legend=alt.Legend(orient="top", title=None)),
    strokeDash=alt.StrokeDash("Rule:N", legend=None), tooltip=["Rule", "Day", alt.Tooltip("Tests declared significant, %:Q", format=".1f")])
st.altair_chart(chart, width="stretch")
st.caption("Simulated: real listening split at random into two groups many times. With no real effect, every significant result is a false alarm.")

one, two = st.columns(2)
with one:
    st.subheader("Three listener groups")
    st.dataframe(pd.DataFrame([{"Group": n, "Listeners, %": 100 * size, "Own choice, %": 100 * p["organic_share"],
                                "Days of 60": p["active_days"], "New songs, %": 100 * p["first_play_share"]}
                               for n, size, p in zip(groups["names"], groups["size"], groups["profile"], strict=True)]),
                 hide_index=True, column_config={k: st.column_config.NumberColumn(format="%.0f") for k in
                                                 ("Listeners, %", "Own choice, %", "Days of 60", "New songs, %")})
    st.caption(f"{groups['kept_segment']['value']:.0%} are in the same group two months later; data with no real groups would keep {groups['kept_without_groups_exploratory']['value']:.0%}. Own choice: plays the listener started. New songs: first plays. The groups shade into each other.")
with two:
    st.subheader("Offline scores reward replays")
    view = st.radio("Count hits on", ["All songs", "Only songs new to the listener"], horizontal=True)
    key = "ndcg_all" if view == "All songs" else "ndcg_discovery"
    scores = pd.DataFrame([{"Method": m["label"], "Score (NDCG@10)": m[key]["value"], "lo": m[key]["lo"], "hi": m[key]["hi"]} for m in offline["models"].values()])
    y = alt.Y("Method:N", sort=alt.EncodingSortField("Score (NDCG@10)", order="descending"), title=None, axis=alt.Axis(labelLimit=200))
    st.altair_chart(alt.Chart(scores).mark_bar(color=BLUE).encode(x=alt.X("Score (NDCG@10):Q", title="Score (NDCG@10) with 95% interval"), y=y)
                    + alt.Chart(scores).mark_rule().encode(x="lo:Q", x2="hi:Q", y=y), width="stretch")
    st.caption(f"{offline['models']['ranker']['played_before_share']['value']:.0%} of the full pipeline's top 10 are songs the listener had already played. "
               "One recorded day; nobody was shown these lists.")
