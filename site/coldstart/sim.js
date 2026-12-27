// Simulated tests in which both groups are the same. No page code here, so test_site.py can run it on its own.
(() => {
  const DAYS = Array.from({ length: 27 }, (_, i) => i + 2);
  function random(seed) { // mulberry32
    return () => { seed = (seed + 0x6D2B79F5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  }
  /** Share of the final evidence that is in by each day: the squared correlation with day 28, filled in between the measured weeks. */
  function evidence(correlation) {
    const known = [...Object.entries(correlation).map(([d, r]) => [Math.log(+d), 2 * Math.log(r)]), [Math.log(28), 0]].sort((a, b) => a[0] - b[0]);
    return DAYS.map((day) => {
      const x = Math.log(day), i = Math.max(1, known.findIndex(([d]) => d >= x - 1e-9)), [a, b] = [known[i - 1], known[i]];
      return Math.exp(a[1] + ((x - a[0]) / (b[0] - a[0])) * (b[1] - a[1]));
    });
  }
  /** One path: the gap between the groups in standard errors, day 2 to day 28. */
  function path(v, next) {
    let w = 0, before = 0;
    return v.map((now) => { w += Math.sqrt(now - before) * Math.sqrt(-2 * Math.log(1 - next())) * Math.cos(2 * Math.PI * next()); before = now; return w / Math.sqrt(now); });
  }
  const crossing = (z, limits) => z.findIndex((v, i) => Math.abs(v) > limits[i]);
  /**
   * n paths. Paths are drawn at random and kept until the number that has crossed by each day equals
   * the saved share for that day (byDay) times n, so the picture shows the saved rates and not its own.
   */
  function crowd({ n, seed, correlation, limits, byDay }) {
    const v = evidence(correlation), next = random(seed), room = byDay.map((p, i) => Math.round(p * n) - (i ? Math.round(byDay[i - 1] * n) : 0));
    let free = n - Math.round(byDay[byDay.length - 1] * n), left = n;
    const out = [];
    for (let tries = 0; left && tries < 400000; tries++) {
      const z = path(v, next), stop = crossing(z, limits);
      if (stop < 0 ? free > 0 : room[stop] > 0) { if (stop < 0) free--; else room[stop]--; left--; out.push({ z, stop }); }
    }
    return out;
  }
  const api = { DAYS, random, evidence, path, crossing, crowd };
  if (typeof module !== 'undefined') module.exports = api; else window.Sim = api;
})();
