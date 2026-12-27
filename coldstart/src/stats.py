"""Small, tested statistical tools. Arrays hold one value per listener unless a name says otherwise."""
from __future__ import annotations

import numpy as np
import numpy.typing as npt
from scipy import stats as st
from scipy.optimize import brentq

Floats = npt.NDArray[np.float64]


def ratio_interval(top: Floats, bottom: Floats, reps: int = 2000, seed: int = 0) -> dict[str, float]:
    """sum(top) / sum(bottom) with a 95% interval from resampling listeners."""
    rng = np.random.default_rng(seed)
    n = len(top)
    draws = np.empty(reps)
    for i in range(reps):
        w = np.bincount(rng.integers(0, n, n), minlength=n)
        draws[i] = (w @ top) / (w @ bottom)
    lo, hi = np.quantile(draws, [0.025, 0.975])
    return {"value": float(top.sum() / bottom.sum()), "lo": float(lo), "hi": float(hi), "se": float(draws.std(ddof=1))}


def mean_interval(x: Floats, seed: int = 0) -> dict[str, float]:
    return ratio_interval(np.asarray(x, float), np.ones(len(x)), seed=seed)


def welch(a: npt.ArrayLike, b: npt.ArrayLike) -> dict[str, float]:
    """Difference b - a with Welch's interval and p-value."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    va, vb = a.var(ddof=1) / len(a), b.var(ddof=1) / len(b)
    se = float(np.sqrt(va + vb))
    df = (va + vb) ** 2 / (va**2 / (len(a) - 1) + vb**2 / (len(b) - 1))
    diff = float(b.mean() - a.mean())
    half = float(st.t.ppf(0.975, df)) * se
    return {"diff": diff, "lo": diff - half, "hi": diff + half, "p": float(2 * st.t.sf(abs(diff) / se, df))}


def cuped(y: Floats, x: Floats) -> Floats:
    """Remove the part of y that data from before the test already explains. ``x``: one or more columns."""
    x = np.asarray(x, float).reshape(len(y), -1)
    centred = x - x.mean(0)
    theta, *_ = np.linalg.lstsq(centred, y - y.mean(), rcond=None)
    return y - centred @ theta


def sample_size(sd: float, effect: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Listeners per arm for a two-sided test of a difference in means, equal arms."""
    z = st.norm.ppf(1 - alpha / 2) + st.norm.ppf(power)
    return int(np.ceil(2 * (z * sd / effect) ** 2))


def sample_size_percentage(cv: float, saved: float, rise: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Listeners per arm when every listener gains the same percentage, so that the treated arm also spreads out.

    ``cv``: sd / mean of the metric. ``saved``: variance share removed by CUPED (0 without it). The adjusted treated value is
    adjusted + rise * y, with variance (1 - saved)(1 + 2 rise) + rise^2 in units of var(y), because y and its adjusted part
    have covariance var(adjusted).
    """
    z = st.norm.ppf(1 - alpha / 2) + st.norm.ppf(power)
    return int(np.ceil((z * cv / rise) ** 2 * ((1 - saved) * (2 + 2 * rise) + rise**2)))


def detectable_percentage(cv: float, saved: float, per_arm: int) -> float:
    """Smallest percentage rise that ``per_arm`` listeners find with 80% power."""
    return float(brentq(lambda rise: (st.norm.ppf(0.975) + st.norm.ppf(0.8)) ** 2 * (cv / rise) ** 2
                        * ((1 - saved) * (2 + 2 * rise) + rise**2) - per_arm, 1e-4, 10))


def detectable(sd: float, per_arm: int, alpha: float = 0.05, power: float = 0.8) -> float:
    z = st.norm.ppf(1 - alpha / 2) + st.norm.ppf(power)
    return float(z * sd * np.sqrt(2 / per_arm))


def holm(p: npt.ArrayLike) -> Floats:
    """Holm-adjusted p-values, in the order given."""
    p = np.asarray(p, float)
    order = np.argsort(p)
    stepped = np.maximum.accumulate(p[order] * (len(p) - np.arange(len(p))))
    out = np.empty(len(p))
    out[order] = np.minimum(stepped, 1.0)
    return out


def e_value(risk_ratio: float) -> float:
    """How strongly a hidden factor must be tied to both sides (risk ratios) to explain the result away."""
    rr = max(risk_ratio, 1 / risk_ratio)
    return float(rr + np.sqrt(rr * (rr - 1)))


def bias_factor(rr_treatment: float, rr_outcome: float) -> float:
    """Largest distortion of a risk ratio by a hidden factor of the given strengths (Ding, VanderWeele 2016)."""
    return rr_treatment * rr_outcome / (rr_treatment + rr_outcome - 1)


def smd(x: Floats, treated: npt.NDArray[np.bool_], w: Floats, scale: float) -> float:
    """Weighted mean of treated minus controls, in units of ``scale`` (the unweighted pooled SD)."""
    return float((np.average(x[treated], weights=w[treated]) - np.average(x[~treated], weights=w[~treated])) / scale)


def pooled_sd(x: Floats, treated: npt.NDArray[np.bool_]) -> float:
    return float(np.sqrt((x[treated].var() + x[~treated].var()) / 2)) or 1.0


def always_valid_limit(variance: Floats, tau2: float, alpha: float = 0.05) -> Floats:
    """|z| limit of the mixture sequential test (normal mixture with variance ``tau2`` on the difference).

    ``variance`` is the squared standard error of the difference at each look. Valid at every look at once.
    """
    v = np.asarray(variance, float)
    return np.sqrt((v + tau2) / tau2 * (2 * np.log(1 / alpha) + np.log((v + tau2) / v)))


def gini(x: npt.ArrayLike) -> float:
    s = np.sort(np.asarray(x, float))
    n = len(s)
    return float(2 * (np.arange(1, n + 1) @ s) / (n * s.sum()) - (n + 1) / n)


def ndcg(gains: npt.NDArray[np.bool_], positives: npt.NDArray[np.int64]) -> Floats:
    """Per-listener NDCG with one relevant mark per position and ``positives`` right answers."""
    k = gains.shape[1]
    discount = 1 / np.log2(np.arange(2, k + 2))
    ideal = np.concatenate([[0.0], np.cumsum(discount)])[np.minimum(positives, k)]
    return np.divide(gains @ discount, ideal, out=np.zeros(len(gains)), where=ideal > 0)
