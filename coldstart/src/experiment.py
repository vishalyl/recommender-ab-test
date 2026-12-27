"""Design of a live test, from the real spread between listeners: size, CUPED, A/A runs and peeking."""
from __future__ import annotations

import duckdb
import numpy as np
import numpy.typing as npt
from scipy import stats as st

from src import db, stats
from src.describe import named

Floats = npt.NDArray[np.float64]
START, LENGTH = 216, 28           # main window; the others show how much the answer moves with the calendar
OTHER_STARTS = (132, 160, 188, 244)
METRICS = ("kept", "hours", "active_days", "listens", "short_listens", "dislikes")
BLOCK, BLOCKS = 4000, 5           # random splits, made 4,000 at a time to save memory
SPLITS = BLOCK * BLOCKS
RULES = ("one look at day 28", "plain test, every day", "plain test, every week", "O'Brien-Fleming, every week",
         "always-valid, every day")


def daily(con: duckdb.DuckDBPyConnection, users: npt.NDArray[np.int64], start: int, length: int) -> dict[str, Floats]:
    """Listener x day matrices for each metric. Listeners with nothing on a day hold 0."""
    q = named("30_experiment.sql")
    given = {"start": start, "length": length}
    out = {m: np.zeros((len(users), length)) for m in METRICS}
    for query, names in ((q["daily"], ("listens", "short_listens", "hours", "dislikes")), (q["kept"], ("kept",))):
        rows = con.execute(query, given).fetchnumpy()
        place = np.minimum(np.searchsorted(users, rows["uid"]), len(users) - 1)
        inside = users[place] == rows["uid"]
        for name in names:
            out[name][place[inside], rows["day"][inside].astype(int) - start] = rows[name][inside]
    out["active_days"] = (out["listens"] > 0).astype(float)
    return out


def population(con: duckdb.DuckDBPyConnection, start: int) -> npt.NDArray[np.int64]:
    return con.execute(named("30_experiment.sql")["population"], {"start": start}).fetchnumpy()["uid"].astype(np.int64)


def saved_variance(y: Floats, x: Floats) -> float:
    return float(1 - stats.cuped(y, x).var() / y.var())


def random_halves(n: int, splits: int, seed: int) -> npt.NDArray[np.float32]:
    """Each row marks a random half of the listeners with 1."""
    rng = np.random.default_rng(seed)
    base = (np.arange(n) < n // 2).astype(np.float32)
    return np.stack([rng.permutation(base) for _ in range(splits)])


def z_scores(marks: npt.NDArray[np.float32], control: Floats, treated: Floats | None = None) -> Floats:
    """z of the difference (marked minus unmarked) per split and per column.

    ``treated`` holds what each listener would do in the marked arm; left out, both arms are alike (A/A).
    """
    control = np.asarray(control, float).reshape(marks.shape[1], -1)
    treated = control if treated is None else np.asarray(treated, float).reshape(control.shape)
    n1 = marks.sum(1, keepdims=True).astype(float)
    n0 = len(control) - n1
    m1, q1 = marks @ treated / n1, marks @ treated**2 / n1
    m0, q0 = (control.sum(0) - marks @ control) / n0, ((control**2).sum(0) - marks @ control**2) / n0
    var = (q1 - m1**2) / (n1 - 1) + (q0 - m0**2) / (n0 - 1)
    return np.divide(m1 - m0, np.sqrt(var), out=np.zeros_like(var), where=var > 0)


def share(flags: npt.NDArray[np.bool_]) -> dict[str, float]:
    """A share over simulated tests with its Monte Carlo error: Wilson interval and standard error."""
    n, k = len(flags), int(flags.sum())
    ci = st.binomtest(k, n).proportion_ci(method="wilson")
    return {"value": k / n, "lo": float(ci.low), "hi": float(ci.high), "se": float(np.sqrt(k / n * (1 - k / n) / n))}


def short_share_scores(marks: npt.NDArray[np.float32], short: Floats, listens: Floats) -> dict[str, Floats]:
    """A/A z-scores on the share of listens under 50%: plays as the unit (wrong) and listeners as the unit."""
    n1 = marks @ listens
    k1 = marks @ short
    n0, k0 = listens.sum() - n1, short.sum() - k1
    p = short.sum() / listens.sum()
    naive = (k1 / n1 - k0 / n0) / np.sqrt(p * (1 - p) * (1 / n1 + 1 / n0))
    linear = (short - p * listens) / listens.mean()       # delta method for a ratio of means
    return {"plays_as_unit": naive, "listeners_as_unit": z_scores(marks, linear)[:, 0]}


def running_totals(y_daily: Floats, x: Floats) -> tuple[Floats, Floats]:
    """Running total per listener from day 2 (nothing can be kept on day 1), plain and after CUPED."""
    total = np.cumsum(y_daily, axis=1)[:, 1:]
    return total, np.column_stack([stats.cuped(total[:, d], x) for d in range(total.shape[1])])


def obrien_fleming_limits(looks: int, alpha: float = 0.05) -> Floats:
    """|z| limits at equally spaced looks: Lan-DeMets O'Brien-Fleming-type spending, alpha / 2 on each side.

    Integrated on a grid, not simulated: the first limit rests on a probability of about 1 in 70,000.
    """
    t = np.arange(1, looks + 1) / looks
    spend = 4 * st.norm.sf(st.norm.ppf(1 - alpha / 4) / np.sqrt(t))
    step = 0.002
    grid = np.arange(-3000, 3001) * step
    move = st.norm.pdf(grid, scale=np.sqrt(1 / looks)) * step
    density = st.norm.pdf(grid, scale=np.sqrt(1 / looks))            # of the running sum, tests already stopped left out
    limits = np.empty(looks)
    for k, extra in enumerate(np.diff(spend, prepend=0.0)):
        beyond = 2 * np.cumsum(density[:3000:-1]) * step             # P(|sum| > edge) for edges falling from the top
        edge = float(np.interp(extra, beyond, grid[:3000:-1] - step / 2))
        limits[k] = edge / np.sqrt(t[k])
        density = np.convolve(np.where(np.abs(grid) < edge, density, 0.0), move, mode="same")
    return limits


def look_limits(relative_var: Floats) -> dict[str, Floats]:
    """|z| needed to stop on each day, day 2 first. ``relative_var``: squared error of the difference / mean^2."""
    days = np.arange(2, len(relative_var) + 2)
    weekly = days % 7 == 0
    strict = np.full(len(days), np.inf)
    strict[weekly] = obrien_fleming_limits(int(weekly.sum()))
    return dict(zip(RULES, (np.where(days == days[-1], 1.96, np.inf), np.full(len(days), 1.96), np.where(weekly, 1.96, np.inf),
                            strict, stats.always_valid_limit(relative_var, 0.05**2)), strict=True))


def peeking(z: Floats, limits: dict[str, Floats]) -> dict[str, object]:
    """Stop at the first significant look. ``z``: simulated tests x days, day 2 first."""
    last = z.shape[1] + 1
    out: dict[str, object] = {}
    for rule, limit in limits.items():
        crossed = np.abs(z) > limit
        stopped, where = crossed.any(1), crossed.argmax(1)
        wrong = stopped & (z[np.arange(len(z)), where] < 0)          # only an error when a rise was planted
        out[rule] = {"declared": share(stopped), "declared_a_fall": float(wrong.mean()),
                     "mean_days": float(np.where(stopped, where + 2, last).mean()),
                     "by_day": [float(v) for v in np.logical_or.accumulate(crossed, axis=1).mean(0)]}
    return out


def formula_power(y: Floats, adjusted: Floats, per_arm: int, lift: float, reps: int = 4000) -> dict[str, object]:
    """Does the sample-size formula deliver 80%? Draw whole tests of that size from the real listeners.

    The formula lets the lift shift everybody by the same amount. If heavier listeners gain more, spread grows too.
    """
    rng = np.random.default_rng(7)
    n = len(y)
    even = np.full(n, 1 / n)
    arms = {"same_shift_for_all": adjusted + lift * y.mean(), "same_percentage_for_all": adjusted + lift * y}
    found: dict[str, list[Floats]] = {name: [] for name in arms}
    for _ in range(reps // 500):
        count1, count0 = (rng.multinomial(per_arm, even, size=500).astype(float) for _ in range(2))
        m0, q0 = count0 @ adjusted / per_arm, count0 @ adjusted**2 / per_arm
        for name, treated in arms.items():
            m1, q1 = count1 @ treated / per_arm, count1 @ treated**2 / per_arm
            found[name].append((m1 - m0) / np.sqrt((q1 - m1**2 + q0 - m0**2) / (per_arm - 1)))
    return {"per_arm": per_arm, "lift": lift, **{k: share(np.concatenate(v) > 1.96) for k, v in found.items()}}


def capped_metric(y: Floats, x: Floats, quantile: float, lift: float = 0.05) -> dict[str, float]:
    """Exploratory: the same metric with each listener capped at a level fixed on the days BEFORE the test."""
    cap = float(np.quantile(x, quantile))
    low, before = np.minimum(y, cap), np.minimum(x, cap)
    effect = float((np.minimum(y * (1 + lift), cap) - low).mean())     # the cap hides part of the lift
    sd = float(stats.cuped(low, before).std(ddof=1))
    return {"cap": cap, "listeners_capped": float((y > cap).mean()), "lift_seen": effect / float(low.mean()),
            "saved": saved_variance(low, before), "per_arm_5": stats.sample_size(sd, effect)}


def window(con: duckdb.DuckDBPyConnection, start: int) -> tuple[npt.NDArray[np.int64], dict[str, Floats], dict[str, Floats]]:
    users = population(con, start)
    return users, daily(con, users, start - LENGTH, LENGTH), daily(con, users, start, LENGTH)


def sizes(before: dict[str, Floats], after: dict[str, Floats]) -> dict[str, object]:
    """Spread, CUPED saving and listeners per arm for each length."""
    out: dict[str, object] = {}
    for days in (7, 14, 28):
        rows = {}
        for m in METRICS[:3]:
            if m == "kept" and days < 28:   # returns must fall inside the shorter test: recounted by the caller
                continue
            rows[m] = size_row(after[m][:, :days].sum(1), before[m][:, -days:].sum(1))
        out[str(days)] = rows
    return out


def size_row(y: Floats, x: Floats) -> dict[str, object]:
    sd, left = float(y.std(ddof=1)), float(stats.cuped(y, x).std(ddof=1))
    cv, saved = sd / float(y.mean()), saved_variance(y, x)
    return {"mean": float(y.mean()), "sd": sd, "cv": cv, "zero_share": float((y == 0).mean()), "saved": saved,
            "per_arm_percentage_gain": {f"{e:.0%}": {"plain": stats.sample_size_percentage(cv, 0.0, e),
                                                     "cuped": stats.sample_size_percentage(cv, saved, e)} for e in (0.02, 0.05, 0.10)},
            "per_arm": {f"{e:.0%}": {"plain": stats.sample_size(sd, e * y.mean()), "cuped": stats.sample_size(left, e * y.mean())}
                        for e in (0.02, 0.05, 0.10)}}


def run(con: duckdb.DuckDBPyConnection) -> None:
    users, before, after = window(con, START)
    table = sizes(before, after)
    for days in (7, 14):                       # kept discoveries need their own shorter windows
        y = daily(con, users, START, days)["kept"].sum(1)
        x = daily(con, users, START - days, days)["kept"].sum(1)
        table[str(days)]["kept"] = size_row(y, x)                                             # type: ignore[index]
        long = before["kept"].sum(1)
        table[str(days)]["kept"]["saved_with_28_days_before"] = saved_variance(y, long)        # type: ignore[index]
    y, x = after["kept"].sum(1), before["kept"].sum(1)
    adjusted = stats.cuped(y, x)
    wide = np.column_stack([before[m].sum(1) for m in ("kept", "hours", "active_days", "listens")])
    s, n = after["short_listens"].sum(1), after["listens"].sum(1)
    total, total_adjusted = running_totals(after["kept"], x)
    z: dict[str, list[Floats]] = {}
    for seed in range(1, BLOCKS + 1):
        marks = random_halves(len(users), BLOCK, seed)
        block = {"plain": z_scores(marks, y)[:, 0], "cuped": z_scores(marks, adjusted)[:, 0], **short_share_scores(marks, s, n),
                 **{f"{e:.0%}": z_scores(marks, total_adjusted, total_adjusted + e * total) for e in (0.0, 0.05, 0.10)}}
        for name, values in block.items():
            z.setdefault(name, []).append(values)
    scores = {name: np.concatenate(parts) for name, parts in z.items()}
    limits = look_limits(4 * total_adjusted.var(0, ddof=1) / len(users) / total.mean(0) ** 2)
    alarm = {name: share(np.abs(scores[name]) > 1.96) for name in ("plain", "cuped", "plays_as_unit", "listeners_as_unit")}
    calendar = []
    for start in OTHER_STARTS:
        u, b, a = window(con, start)
        calendar.append({"start": start, "listeners": len(u), **size_row(a["kept"].sum(1), b["kept"].sum(1))})
    per_arm = len(users) // 2
    guard = {}
    for m in METRICS[1:3] + METRICS[5:]:
        yy, xx = after[m].sum(1), before[m].sum(1)
        guard[m] = {"mean": float(yy.mean()), "detectable_share": stats.detectable(float(stats.cuped(yy, xx).std(ddof=1)), per_arm) / float(yy.mean())}
    p = float(s.sum() / n.sum())
    guard["short_share"] = {"mean": p, "detectable_share": stats.detectable(float(((s - p * n) / n.mean()).std(ddof=1)), per_arm) / p}
    db.save("experiment", {
        "note": "All tests here are simulated on recorded days. Nobody was shown anything new.",
        "design": {
            "unit": "listener", "primary": "kept discoveries per listener: tracks first played in the test and played to "
            "at least 50% on a later day of the test", "why": "Replaying favourites cannot raise it.",
            "guardrails": ["listening hours", "active days", "share of listens under 50%", "dislikes"],
            "length_days": LENGTH, "looks": "weekly, with the limits in weekly_limits"},
        "window": {"start": START, "days": LENGTH, "listeners": len(users)}, "sizes": table, "calendar": calendar,
        "kept_interval": stats.mean_interval(y),
        "cuped_interval": cuped_interval(y, x),
        "cuped_four_covariates_saved": saved_variance(y, wide), "cuped_correlation": float(np.corrcoef(y, x)[0, 1]),
        "detectable_with_all_listeners": {"plain": stats.detectable(float(y.std(ddof=1)), per_arm) / float(y.mean()),
                                          "cuped": stats.detectable(float(stats.cuped(y, x).std(ddof=1)), per_arm) / float(y.mean())},
        "detectable_percentage_gain": {k: stats.detectable_percentage(float(y.std(ddof=1) / y.mean()), s, per_arm)
                                       for k, s in (("plain", 0.0), ("cuped", saved_variance(y, x)))},
        "guardrails": guard,
        "aa": {"splits": SPLITS, "plain": alarm["plain"], "cuped": alarm["cuped"],
               "short_share": {k: alarm[k] for k in ("plays_as_unit", "listeners_as_unit")},
               "p_histogram": np.histogram(2 * st.norm.sf(np.abs(scores["cuped"])), 20, (0, 1))[0]},
        "peeking": {k: peeking(scores[k], limits) for k in ("0%", "5%", "10%")},
        "peeking_first_look_day": 2,
        "weekly_limits": [float(v) for v in limits[RULES[3]] if np.isfinite(v)],
        # the weekly limits assume that z in week k and in week 4 correlate as sqrt(k / 4)
        "weekly_z_correlation_with_day_28": {str(d): {"measured": float(np.corrcoef(scores["0%"][:, d - 2], scores["0%"][:, -1])[0, 1]),
                                                      "assumed": float(np.sqrt(d / 28))} for d in (7, 14, 21)},
        "formula_check": formula_power(y, adjusted, table["28"]["kept"]["per_arm"]["5%"]["cuped"], 0.05),   # type: ignore[index]
        "formula_check_percentage_gain": formula_power(
            y, adjusted, table["28"]["kept"]["per_arm_percentage_gain"]["5%"]["cuped"], 0.05),   # type: ignore[index]
        "exploratory_capped": {f"{q:.0%}": capped_metric(y, x, q) for q in (0.99, 0.95)},
    })
    draw()


def cuped_interval(y: Floats, x: Floats, reps: int = 1000) -> dict[str, float]:
    rng = np.random.default_rng(0)
    draws = [saved_variance(y[i], x[i]) for i in (rng.integers(0, len(y), len(y)) for _ in range(reps))]
    return {"value": saved_variance(y, x), "lo": float(np.quantile(draws, 0.025)), "hi": float(np.quantile(draws, 0.975))}


def draw() -> None:
    """Two figures, read from results/experiment.json."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    blue, orange, grey, ink = "#0072B2", "#D55E00", "#8A8F98", "#22262B"
    e = db.load("experiment")
    db.FIGURES.mkdir(exist_ok=True)
    style = {"axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": grey, "text.color": ink, "font.size": 10,
             "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlelocation": "left"}
    with plt.rc_context(style):
        fig, ax = plt.subplots(figsize=(8.6, 4.8))
        looks = e["peeking"]["0%"]
        days = np.arange(2, 29)
        for rule, colour, dash, text in ((RULES[1], orange, "-", "Plain 5% test, every day"), (RULES[2], orange, "--", "Plain 5% test, every week"),
                                         (RULES[3], blue, "-", "O'Brien-Fleming, every week"), (RULES[4], blue, "--", "Always-valid, every day")):
            line = 100 * np.array(looks[rule]["by_day"])
            ax.step(days, line, where="post", color=colour, ls=dash, lw=2)
            above = -0.35 if rule == RULES[3] else 0
            ax.text(28.4, line[-1] + above, f"{text}: {line[-1]:.1f}%", va="center", color=ink)
        ax.axhline(5, color=grey, lw=1)
        ax.text(14.3, 5.25, "5%: the error rate that was promised", color=ink, fontsize=9)
        ax.set(xlim=(2, 28), ylim=(0, 100 * looks[RULES[1]]["by_day"][-1] * 1.1), xticks=(2, 7, 14, 21, 28), xlabel="Day of the test",
               ylabel="Tests that had declared a winner (%)")
        ax.set_title(f"Checking daily turns a 5% false alarm rate into {100 * looks[RULES[1]]['declared']['value']:.0f}%\n")
        ax.text(0, 1.02, f"{e['aa']['splits']:,} simulated tests with no real difference, kept discoveries per listener", transform=ax.transAxes, color=ink)
        fig.savefig(db.FIGURES / "experiment_peeking.png", dpi=140, bbox_inches="tight", facecolor="white")
        plt.close(fig)

        fig, ax = plt.subplots(figsize=(8.6, 3.6))
        lengths = ("7", "14", "28")
        for name, colour, marker, text, lift in (("plain", orange, "s", "No adjustment", 0.2), ("cuped", blue, "o", "With CUPED (own earlier listening)", -0.2)):
            need = [e["sizes"][d]["kept"]["per_arm_percentage_gain"]["5%"][name] for d in lengths]
            ax.plot(need, range(3), marker, color=colour, ms=9, label=text)
            for i, v in enumerate(need):
                ax.text(v, i + lift, f"{v:,}", ha="center", va="center", fontsize=9)
        have = e["window"]["listeners"] // 2
        ax.axvline(have, color=grey, lw=1.2)
        ax.text(have * 1.04, 2.42, f"{have:,} per group in this data", fontsize=9)
        ax.set_xscale("log")
        ticks = (3_000, 10_000, 30_000, 100_000)
        ax.set_xticks(ticks, [f"{t:,}" for t in ticks])
        ax.minorticks_off()
        ax.set(xlim=(2_800, 170_000), ylim=(2.6, -0.5), xlabel="Listeners needed in each group for a 5% rise (log scale; 80% power, two-sided 5%)")
        ax.set_yticks(range(3), [f"{d} days" for d in lengths])
        ax.set_title(f"A 5% rise needs {round(e['sizes']['28']['kept']['per_arm_percentage_gain']['5%']['cuped'], -2):,} listeners in each group for four weeks\n")
        ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1), ncols=2, borderaxespad=0)
        fig.savefig(db.FIGURES / "experiment_size.png", dpi=140, bbox_inches="tight", facecolor="white")
        plt.close(fig)
