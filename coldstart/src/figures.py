"""Figures drawn from results/*.json only. The two test-design figures and the offline figure live with their analyses."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from src import db, experiment, offline  # noqa: E402

BLUE, ORANGE, INK, MUTED, GRID = "#0072B2", "#D55E00", "#212529", "#5c636a", "#e7e7e7"
STYLE = {"font.size": 10.5, "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": MUTED,
         "axes.labelcolor": INK, "axes.axisbelow": True, "grid.color": GRID, "axes.titlelocation": "left",
         "axes.titlesize": 11, "text.color": INK}
ANY = [("Same listener only", ("checks", "Same listener only")),
       ("+ month, popularity, track age (planned)", ("effects", "back30")),
       ("+ same day (exploratory)", ("checks", "Same listener and same day (exploratory)")),
       ("+ how others find the track (exploratory)", ("checks", "Also similar own-choice share of the track (exploratory)")),
       ("Overlap weights, 13 factors (planned)", ("overlap_weights",))]
OWN = [("+ month, popularity, track age (planned)", ("effects", "back30_organic")),
       ("Overlap weights, 13 factors (exploratory)", ("overlap_weights_own_choice",))]


def finish(fig: plt.Figure, name: str, title: str) -> None:
    fig.suptitle(title, x=0.01, ha="left", fontsize=12.5, fontweight="bold")
    fig.tight_layout()
    db.FIGURES.mkdir(exist_ok=True)
    fig.savefig(db.FIGURES / f"{name}.png", dpi=140, facecolor="white")
    plt.close(fig)


def recommended_against_organic() -> None:
    c = db.load("causal")
    rows = [("Any return within 30 days (primary)", None), *ANY, ("Return started by the listener (secondary)", None), *OWN]
    fig, ax = plt.subplots(figsize=(9.6, 4.6))
    for y, (_, path) in enumerate(rows):
        if path is None:
            continue
        r = c
        for key in path:
            r = r[key]
        colour = BLUE if y < len(ANY) + 1 else ORANGE
        ax.plot([100 * r["lo"], 100 * r["hi"]], [y, y], color=colour, lw=2.5)
        ax.plot(100 * r["diff"], y, "o", color=colour, ms=7)
        ax.annotate(f"{100 * r['diff']:+.1f}", (100 * r["diff"], y), xytext=(0, 7), textcoords="offset points", ha="center", fontsize=9.5)
    ax.axvline(0, color=MUTED, lw=1)
    ax.set(yticks=range(len(rows)), yticklabels=[label for label, _ in rows],
           xlabel="Recommended minus organic first plays, percentage points (95% interval)")
    for text, (_, path) in zip(ax.get_yticklabels(), rows, strict=True):
        if path is None:
            text.set_fontweight("bold")
    ax.invert_yaxis()
    ax.set_xlim(-11, 6.5)
    ax.grid(axis="x")
    finish(fig, "1_recommended_against_organic",
           "Returns of any kind: no clear difference. Returns the listener starts: clearly lower")


def return_curve() -> None:
    curve = db.load("overview")["return_curve"]
    fig, ax = plt.subplots(figsize=(8, 4))
    for rec, name, colour, style, dy in ((False, "Organic first play", ORANGE, "--", -38), (True, "Recommended first play", BLUE, "-", 8)):
        part = [r for r in curve if r["rec"] is rec]
        ax.plot([r["wait"] for r in part], [100 * r["returned"] for r in part], style, color=colour, lw=2.2)
        ax.annotate(f"{name}, {100 * part[-1]['returned']:.1f}%", (30, 100 * part[-1]["returned"]), xytext=(-4, dy),
                    textcoords="offset points", color=colour, fontweight="bold", ha="right")
    ax.set(xlabel="Days since the first play", ylabel="Tracks played again on a later day\n(at least half of the track), %", xlim=(0, 31), ylim=(0, 26))
    ax.grid(axis="y")
    ax.set_title("All eligible first plays, not adjusted for anything", color=MUTED)
    finish(fig, "2_return_curve", "Organic finds return sooner; recommended ones overtake after two weeks")


def segments() -> None:
    s = db.load("segments")
    shown = [("organic_share", "Plays the listener\nstarted, %", 100), ("active_days", "Active days\nof 60", 1),
             ("minutes_per_day", "Minutes per\nactive day", 1), ("first_play_share", "Plays that are\nfirst plays, %", 100),
             ("short_share", "Plays stopped\nbefore half, %", 100)]
    fig, axes = plt.subplots(1, len(shown), figsize=(11, 3.3), sharey=True)
    names = [f"{n}\n({100 * size:.0f}%)" for n, size in zip(s["names"], s["size"], strict=True)]
    for ax, (key, label, scale) in zip(axes, shown, strict=True):
        values = [scale * r[key] for r in s["profile"]]
        ax.barh(names, values, color=[ORANGE, "#8a8f98", BLUE], height=0.6)
        for y, v in enumerate(values):
            ax.annotate(f"{v:.0f}", (v, y), xytext=(4, -4), textcoords="offset points")
        ax.set_title(label)
        ax.set(xticks=[], xlim=(0, max(values) * 1.25))
        ax.spines["bottom"].set_visible(False)
        ax.tick_params(axis="y", length=0)
    axes[0].invert_yaxis()
    finish(fig, "3_segments", f"Three listener groups; {100 * s['kept_segment']['value']:.0f}% are in the same group two months later (medians)")


def balance() -> None:
    rows = sorted(db.load("causal")["balance"], key=lambda r: abs(r["before"]))
    names = {"log_pop": "Track popularity", "track_age": "Track age", "track_old": "Track age unknown", "d0": "Calendar day",
             "plays_per_listener": "Track's plays per listener", "track_organic": "How often others chose the track",
             "len": "Track length", "hour": "Hour of day", "weekday": "Day of week", "log_prior_listens": "Listens in past week",
             "prior_rec_share": "Recommended share, past week", "prior_new_share": "New-track share, past week",
             "log_session_seconds": "Time since session began"}
    fig, ax = plt.subplots(figsize=(8.6, 4.8))
    for key, label, colour, mark in (("before", "Before", "#8a8f98", "x"), ("matched", "Matched", ORANGE, "s"), ("overlap", "Overlap weights", BLUE, "o")):
        ax.plot([abs(r[key]) for r in rows], range(len(rows)), mark, color=colour, label=label, ms=7)
    ax.axvline(0.1, color=MUTED, lw=1, ls="--")
    ax.annotate("target: below 0.1", (0.1, -0.7), xytext=(5, 0), textcoords="offset points", color=MUTED)
    ax.set(yticks=range(len(rows)), yticklabels=[names[r["covariate"]] for r in rows], xlabel="Difference between the two groups, standard deviations")
    ax.set_ylim(-1, len(rows))
    ax.grid(axis="x")
    ax.legend(frameon=False, loc="lower right")
    finish(fig, "4_balance", "The planned matching missed its balance target on four factors; overlap weights met it")


def cohorts() -> None:
    rows = db.load("overview")["cohorts"]
    grid = np.full((10, 10), np.nan)
    for r in rows:
        grid[r["cohort"], r["age"]] = 100 * r["share"]
    fig, ax = plt.subplots(figsize=(8.6, 4.8))
    ax.imshow(grid, cmap="Blues", vmin=60, vmax=110, aspect="auto")
    for (y, x), v in np.ndenumerate(grid):
        if np.isfinite(v):
            ax.text(x, y, f"{v:.0f}", ha="center", va="center", fontsize=9, color="white" if v > 92 else INK)
    ax.set(xlabel="30-day blocks since first listen", ylabel="Block of first listen", xticks=range(10), yticks=range(10))
    ax.set_title("Active listeners, % of the entry cohort. Block 0 also holds everyone who started before the log.", color=MUTED)
    for side in ax.spines.values():
        side.set_visible(False)
    finish(fig, "5_cohorts", "Nearly everyone is active at the end: the sample hides churn")


def ten_day_step() -> None:
    gaps = db.load("overview")["repeat_gaps_exploratory"]
    fig, ax = plt.subplots(figsize=(8, 4))
    for key, name, colour, style, at in (("recommended", "Started by a recommendation", BLUE, "-", (241, 2.62)), ("organic", "Organic", ORANGE, "--", (242, 0.68))):
        rows = [r for r in gaps[key]["by_hour"] if r["hour"] < 264]
        ax.plot([r["hour"] for r in rows], [r["against_a_day_earlier"] for r in rows], style, color=colour, lw=2.2)
        ax.annotate(name, at, color=colour, fontweight="bold")
    ax.axvline(240, color=MUTED, lw=1)
    ax.annotate("240 hours = 10 days", (240, 0.15), xytext=(6, 0), textcoords="offset points", color=MUTED)
    ax.set(xlabel="Hours since the listener last played the track", ylabel="Repeats, times the same hour\na day earlier", ylim=(0, 2.9), xlim=(216, 264), xticks=range(216, 265, 6))
    ax.grid(axis="y")
    finish(fig, "6_ten_day_step", "Recommended repeats start to climb exactly ten days after the last play")


def draw_all() -> None:
    with plt.rc_context(STYLE):
        for draw in (recommended_against_organic, return_curve, segments, balance, cohorts, ten_day_step):
            draw()
    experiment.draw()
    offline.draw()
