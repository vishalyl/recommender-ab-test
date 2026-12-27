// Sample-size arithmetic for a two-group test. No page code here, so test_site.py can run it on its own.
(() => {
  /** Standard normal quantile (Acklam's approximation, error below 1.2e-9 relative). */
  function quantile(p) {
    const a = [-39.69683028665376, 220.9460984245205, -275.9285104469687, 138.357751867269, -30.66479806614716, 2.506628277459239];
    const b = [-54.47609879822406, 161.5858368580409, -155.6989798598866, 66.80131188771972, -13.28068155288572];
    const c = [-0.007784894002430293, -0.3223964580411365, -2.400758277161838, -2.549732539343734, 4.374664141464968, 2.938163982698783];
    const d = [0.007784695709041462, 0.3224671290700398, 2.445134137142996, 3.754408661907416];
    if (p > 0.5) return -quantile(1 - p);
    if (p < 0.02425) {
      const q = Math.sqrt(-2 * Math.log(p));
      return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
    }
    const q = p - 0.5, r = q * q;
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1);
  }
  const reach = (power, alpha = 0.05) => quantile(1 - alpha / 2) + quantile(power);

  /**
   * Listeners in each group. sd and mean describe one listener without the change; rise is relative (0.05 = 5%);
   * saved is the share of variance that earlier data removes. The rise is taken as the same percentage for every
   * listener, so the group with the new version also spreads out: (1 - saved)(1 + 2 rise) + rise squared, times sd squared.
   */
  const perGroup = (mean, sd, rise, power, saved = 0) => {
    const spread = (1 - saved) + (1 - saved) * (1 + 2 * rise) + rise ** 2;
    return Math.ceil(spread * (reach(power) * sd / (rise * mean)) ** 2);
  };

  /** Smallest rise that a test with this many listeners per group finds with the given power (null above 1000%). */
  const detectable = (mean, sd, group, power, saved = 0) => {
    let lo = 1e-6, hi = 10;
    if (perGroup(mean, sd, hi, power, saved) > group) return null;
    for (let i = 0; i < 60; i++) { const mid = (lo + hi) / 2; if (perGroup(mean, sd, mid, power, saved) > group) lo = mid; else hi = mid; }
    return hi;
  };

  const api = { quantile, perGroup, detectable };
  if (typeof module !== 'undefined') module.exports = api; else window.Planner = api;
})();
