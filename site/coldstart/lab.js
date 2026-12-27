// The lab: three things to play with. Lab.piece(name) makes one: the picture with its controls, and the notes for the details panel. Numbers come only from lab_data.js.
(() => {
  const DATA = (typeof window === 'undefined' ? globalThis : window).LAB_DATA;

  // ---------- simulated tests, without any page code so that test_lab.py can run them ----------
  function random(seed) { // mulberry32
    return () => { seed = (seed + 0x6D2B79F5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  }
  const normal = (next) => Math.sqrt(-2 * Math.log(1 - next())) * Math.cos(2 * Math.PI * next());
  const BLOCK = [0, 0, 0, 1, 1]; // three tests in every five have no effect
  const spreads = Object.entries(DATA.analyst.spread).map(([d, s]) => [Math.log(+d), Math.log(s.cv), s.saved]).sort((a, b) => a[0] - b[0]);
  /** Standard error of the measured rise on a day: saved spreads for three lengths, straight lines on log scales between and before them. */
  function error(day, rise) {
    const x = Math.log(day), i = Math.max(1, spreads.findIndex(([d]) => d >= x - 1e-9)), [a, b] = [spreads[i - 1], spreads[i]], t = (x - a[0]) / (b[0] - a[0]);
    const cv = Math.exp(a[1] + t * (b[1] - a[1])), saved = a[2] + Math.max(0, t) * (b[2] - a[2]);
    return cv * Math.sqrt(((1 - saved) * (2 + 2 * rise) + rise * rise) / DATA.analyst.per_group);
  }
  function hasEffect(round) {
    const next = random(DATA.analyst.seed + Math.floor(round / BLOCK.length)), deck = [...BLOCK];
    for (let i = deck.length - 1; i > 0; i--) { const j = Math.floor(next() * (i + 1)); [deck[i], deck[j]] = [deck[j], deck[i]]; }
    return deck[round % BLOCK.length] === 1;
  }
  /** One simulated test. Without `real` the fixed deck decides whether there is an effect. */
  function test(round, real = hasEffect(round)) {
    const D = DATA.analyst, rise = real ? D.rise : 0, next = random(Math.imul(round + 1, 2654435761) ^ D.seed);
    let sum = 0, before = 0;
    const days = D.days.map((day, i) => {
      sum += Math.sqrt(D.share[i] - before) * normal(next); before = D.share[i];
      const se = error(day, rise), value = rise + se * D.calm[i] * sum / Math.sqrt(D.share[i]);
      return { day, value, se, lo: value - D.clear * se, hi: value + D.clear * se, z: value / se };
    });
    const first = (limit) => { const hit = days.find((d) => Math.abs(d.z) > limit(d.day)); return hit ? { day: hit.day, side: Math.sign(hit.z) } : null; };
    return { real, rise, days, daily: first(() => D.clear), weekly: first((day) => (day % 7 ? Infinity : D.weekly_limits[day / 7 - 1])) };
  }
  /** The largest number of the eight intervals that share one value. */
  function agreement(items) { return Math.max(...items.map((a) => items.filter((b) => b.lo <= a.lo && a.lo <= b.hi).length)); }

  const api = { random, error, test, hasEffect, agreement };
  if (typeof document === 'undefined') { module.exports = api; return; }
  window.Lab = api;

  // ---------- small helpers ----------
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  const CREAM = '#fff1dc', CYAN = '#4ddcf0', AMBER = '#ff9e3d', ROSE = '#c98a8f';
  const clamp = (v, lo = 0, hi = 1) => Math.max(lo, Math.min(hi, v)), smooth = (t) => { t = clamp(t); return t * t * (3 - 2 * t); }, mix = (a, b, t) => a + (b - a) * t;
  const num = (v, digits = 0) => v.toLocaleString('en-GB', { minimumFractionDigits: digits, maximumFractionDigits: digits });
  const signed = (v, digits = 1) => { const t = num(Math.abs(v), digits); return `${+t === 0 ? '' : v > 0 ? '+' : '−'}${t}`; };
  const pct = (v, digits = 1) => `${num(v * 100, digits)}%`, rise = (v) => `${signed(v * 100)}%`;
  const el = (tag, attrs = {}, ...inside) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) if (k.startsWith('on')) e.addEventListener(k.slice(2), v); else if (v === true) e.setAttribute(k, ''); else if (v !== false && v != null) e.setAttribute(k, v);
    e.append(...inside); return e;
  };
  const density = (z) => Math.exp(-z * z / 2);
  const above = (z) => { const t = 1 / (1 + 0.2316419 * Math.abs(z)), p = 0.3989423 * density(z) * t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274)))); return z > 0 ? p : 1 - p; };
  const line = (c, x1, y1, x2, y2) => { c.beginPath(); c.moveTo(x1, y1); c.lineTo(x2, y2); c.stroke(); };
  function table(title, head) {
    const body = el('tbody'), box = el('details', {}, el('summary', {}, title), el('div', { class: 'lab-scroll', tabindex: 0, role: 'group', 'aria-label': title }, el('table', {}, el('thead', {}, el('tr', {}, ...head.map((h) => el('th', { scope: 'col' }, h)))), body)));
    return { box, fill: (rows) => body.replaceChildren(...rows.map((r) => el('tr', {}, ...r.map((v, i) => el(i ? 'td' : 'th', i ? {} : { scope: 'row' }, String(v)))))) };
  }
  /** Size, visibility and one shared rule: draw only while visible and only while something moves. */
  function stage(canvas, scene) {
    const c = canvas.getContext('2d'), s = { w: 0, h: 0, x: -1, y: -1 };
    let seen = false, waiting = false, last = 0, dpr = 1;
    const frame = (now) => {
      waiting = false;
      if (!s.w || !seen || document.hidden) { last = 0; return; }
      const moving = scene.step(last ? Math.min(0.05, (now - last) / 1000) : 0.016, s);
      last = moving ? now : 0;
      c.setTransform(dpr, 0, 0, dpr, 0, 0); c.clearRect(0, 0, s.w, s.h); c.globalAlpha = 1; c.globalCompositeOperation = 'source-over';
      scene.draw(c, s);
      if (moving) s.wake();
    };
    s.wake = () => { if (!waiting && seen) { waiting = true; requestAnimationFrame(frame); } };
    new ResizeObserver(() => { dpr = Math.min(2, devicePixelRatio || 1); s.w = canvas.clientWidth; s.h = canvas.clientHeight; canvas.width = Math.round(s.w * dpr); canvas.height = Math.round(s.h * dpr); s.wake(); }).observe(canvas);
    new IntersectionObserver((e) => { const now = e[e.length - 1]; seen = now.isIntersecting; if (now.intersectionRatio > 0.45) scene.enter?.(); s.wake(); }, { threshold: [0, 0.5] }).observe(canvas);
    document.addEventListener('visibilitychange', s.wake);
    const move = (e) => { const r = canvas.getBoundingClientRect(); s.x = e.clientX - r.left; s.y = e.clientY - r.top; scene.point?.(s); s.wake(); };
    canvas.addEventListener('pointermove', move); canvas.addEventListener('pointerdown', move);
    canvas.addEventListener('pointerleave', () => { s.x = s.y = -1; scene.point?.(s); s.wake(); });
    return s;
  }

  // ---------- 1. you are the analyst ----------
  function analyst() {
    const D = DATA.analyst, last = D.days.length - 1, end = D.days[last], TOP = 0.32, words = { 1: 'better', '-1': 'worse' };
    const played = { none: 0, alarms: [], daily: 0, weekly: 0 };
    let round = 0, now = test(0), phase = 'ready', at = 0, goal = 0, fast = false, stopped = null, reveal = 0, choice = 0, hover = null;

    const canvas = el('canvas', { 'aria-hidden': 'true' }), tip = el('div', { class: 'lab-tip', hidden: true });
    const day = el('b'), value = el('b'), range = el('span'), state = el('p', { class: 'lab-state' });
    const live = el('p', { class: 'lab-verdict', role: 'status' });
    const go = el('button', { type: 'button', class: 'lab-go', onclick: press }), ship = el('button', { type: 'button', class: 'lab-ship', onclick: () => decide(1) }, el('b', {}, 'Stop and ship'), 'it is better');
    const drop = el('button', { type: 'button', class: 'lab-drop', onclick: () => decide(-1) }, el('b', {}, 'Stop and drop'), 'it is worse'), waitName = el('b'), waitNote = el('span'), wait = el('button', { type: 'button', class: 'lab-wait', onclick: hold }, waitName, waitNote);
    const steps = el('input', { type: 'checkbox', onchange: () => { if (steps.checked && phase === 'run' && !fast) goal = Math.ceil(at); else if (phase === 'run') goal = last; paint(); stageOf.wake(); } });
    steps.checked = still.matches;
    const mine = plate('You'), daily = plate('First clear day', D.daily), weekly = plate('Weekly plan', D.weekly);
    daily.set(100, Array.from({ length: Math.round(D.daily.value * 100) }, (_, i) => i), pct(D.daily.value)); weekly.set(100, Array.from({ length: Math.round(D.weekly.value * 100) }, (_, i) => i), pct(D.weekly.value));
    const intro = () => live.replaceChildren('Some tests have a real effect, some have none. Watch, then make the call.');
    const data = table('This test, day by day', ['Day', 'Measured difference', '95% interval', 'Zero is']);
    data.box.hidden = true;

    function plate(name, range) {
      const dots = Array.from({ length: 100 }, () => el('i')), figure = el('b', {}, '–'), box = el('div', { class: 'lab-plate' }, el('div', { class: 'lab-lamps', 'aria-hidden': 'true' }, ...dots), figure, el('span', {}, name), range ? el('small', {}, `${num(range.lo * 100, 1)} to ${pct(range.hi)}`) : '');
      return { box, set: (filled, lit, text) => { figure.textContent = text; dots.forEach((d, i) => { d.className = i >= filled ? '' : lit.includes(i) ? 'lit' : 'on'; }); } };
    }
    function press() {
      if (go.getAttribute('aria-disabled')) return;
      if (phase === 'over') { round++; now = test(round); at = goal = 0; reveal = 0; stopped = null; fast = false; phase = 'ready'; intro(); root.classList.remove('is-over'); }
      if (phase === 'ready') { phase = 'run'; goal = steps.checked ? 1 : last; } else if (steps.checked) goal = Math.min(last, Math.round(goal) + 1); else goal = goal > at ? Math.ceil(at) : last;
      if (steps.checked && still.matches) at = goal;
      if (steps.checked) { const d = now.days[Math.round(goal)]; live.textContent = `Day ${d.day}: ${rise(d.value)}, interval ${rise(d.lo)} to ${rise(d.hi)}.`; }
      paint(); stageOf.wake();
    }
    function hold() {
      if (phase === 'run' && at < last) { fast = true; goal = last; if (still.matches) at = last; paint(); stageOf.wake(); } else if (phase === 'run') decide(0);
    }
    function decide(side) {
      if (phase !== 'run') return;
      const held = [ship, drop, wait].includes(document.activeElement);
      at = goal = Math.max(0, Math.min(last, Math.round(at))); choice = side; stopped = at; phase = 'over'; reveal = still.matches ? 1 : 0;
      if (!now.real) { if (side) played.alarms.push(played.none); played.none++; played.daily += !!now.daily; played.weekly += !!now.weekly; }
      const d = D.days[stopped], real = pct(now.rise, 0), said = (r) => (r ? `“${words[r.side]}” on day ${r.day}` : 'no clear difference');
      const [title, why] = !now.real ? (side ? ['False alarm.', `Both groups were the same. ${Math.sign(now.days[stopped].z) === side && Math.abs(now.days[stopped].z) > D.clear ? `By chance the new one looked ${words[side]} on day ${d}.` : `You called it ${words[side]} on day ${d}, while zero was still inside the interval.`}`] : ['Right.', 'Both groups were the same, and you did not claim otherwise.'])
        : side > 0 ? ['Right.', `There was a real ${real} rise, and you called it on day ${d}.`] : side < 0 ? ['The wrong way round.', `There was a real ${real} rise, and you dropped it on day ${d}.`]
          : ['Missed.', `There was a real ${real} rise. ${now.days[last].z > D.clear ? 'The last interval had cleared zero, so you could have claimed it.' : 'With this many listeners a test often cannot show it.'}`];
      live.replaceChildren(el('strong', { class: !now.real === !side && side >= 0 ? 'good' : 'bad' }, title), ` ${why} First clear day: ${said(now.daily)}. Weekly plan: ${said(now.weekly)}.`);
      mine.set(played.none, played.alarms, played.none ? pct(played.alarms.length / played.none, 0) : '–');
      tally.textContent = played.none ? `You: ${played.alarms.length} false ${played.alarms.length === 1 ? 'alarm' : 'alarms'} in ${played.none} ${played.none === 1 ? 'test' : 'tests'} with no effect. First clear day: ${played.daily}. Weekly plan: ${played.weekly}.${played.none < 20 ? ' Too few to judge yet.' : ''}` : 'That test had a real effect. Play another.';
      data.fill(now.days.map((r) => [r.day, rise(r.value), `${rise(r.lo)} to ${rise(r.hi)}`, Math.abs(r.z) > D.clear ? 'outside' : 'inside']));
      data.box.hidden = false; root.classList.add('is-over');
      paint(); if (held) go.focus({ preventScroll: true }); stageOf.wake();
    }
    const tally = el('p', { class: 'lab-small' }, 'A lit lamp is a false alarm. Yours fill up as you play.');

    function paint() {
      const d = now.days[Math.round(at)], running = phase === 'run', done = running && at >= last;
      day.textContent = `Day ${d.day}`; value.textContent = rise(d.value); range.textContent = `95% interval ${rise(d.lo)} to ${rise(d.hi)}`;
      const side = Math.abs(d.z) > D.clear ? Math.sign(d.z) : 0;
      state.textContent = side ? `Zero is outside. Looks ${words[side]}!` : 'Zero is inside. Could be nothing.'; state.dataset.side = side;
      go.textContent = phase === 'ready' ? 'Start the test' : phase === 'over' ? 'Next test' : done ? 'Make your call' : steps.checked ? 'Next day' : goal > at ? 'Pause' : 'Carry on';
      if (done) go.setAttribute('aria-disabled', 'true'); else go.removeAttribute('aria-disabled');
      for (const b of [ship, drop, wait]) b.disabled = !running;
      waitName.textContent = done ? 'No clear difference' : `Wait to day ${end}`; waitNote.textContent = done ? 'cannot tell' : 'then decide';
    }

    const mid = (a, b, t, k) => mix(a[k], b[k], t), head = () => { const i = Math.min(last - 1, Math.floor(at)), a = now.days[i], b = now.days[i + 1], t = at - i; return { value: mid(a, b, t, 'value'), se: mid(a, b, t, 'se'), day: a.day + t }; };
    let box = {};
    const scene = {
      step(dt) {
        const before = Math.round(at);
        if (at < goal) { at = Math.min(goal, at + dt / (fast ? 0.055 : 0.42)); if (Math.round(at) !== before || at === goal) paint(); }
        if (phase === 'over' && reveal < 1) reveal = Math.min(1, reveal + dt / 1.9);
        return at < goal || (phase === 'over' && reveal < 1);
      },
      point(s) {
        const i = Math.round((s.x - box.left) / (box.right - box.left) * last), shown = phase === 'over' ? last : Math.floor(at);
        hover = s.x < 0 || i < 0 || i > shown ? null : i; tip.hidden = hover === null;
        if (hover === null) return;
        const d = now.days[hover]; tip.replaceChildren(el('b', {}, `Day ${d.day}: ${rise(d.value)}`), `${rise(d.lo)} to ${rise(d.hi)}`);
        const x = box.x(hover); tip.style.left = `${clamp(x + 12, 0, s.w - tip.offsetWidth)}px`; tip.style.top = `${clamp(s.y - 64, 4, s.h - 60)}px`;
      },
      draw(c, s) {
        const small = s.w < 640, left = small ? 44 : 60, right = s.w - (small ? 74 : 190), bottom = s.h - 30, middle = bottom / 2;
        const x = (i) => mix(left, right, i / last), y = (v) => middle - v / TOP * (middle - 6);
        box = { left, right, x };
        c.font = `${small ? 14 : 16}px system-ui, sans-serif`; c.textBaseline = 'middle';
        for (const t of [-0.3, -0.2, -0.1, 0.1, 0.2, 0.3]) { c.fillStyle = '#c9b3a8'; c.textAlign = 'right'; c.fillText(`${signed(t * 100, 0)}%`, left - 8, y(t)); c.strokeStyle = 'rgba(255,241,220,.09)'; c.lineWidth = 1; line(c, left, y(t), s.w, y(t)); }
        c.textAlign = 'center'; c.textBaseline = 'alphabetic';
        D.days.forEach((d, i) => { const week = d % 7 === 0; c.strokeStyle = `rgba(255,241,220,${week ? 0.6 : 0.25})`; line(c, x(i), bottom, x(i), bottom + (week ? 8 : 4)); if (week) { c.fillStyle = '#e8d6c8'; c.fillText(small ? d : `day ${d}`, x(i), s.h - 6); } });
        c.save(); c.beginPath(); c.rect(left - 10, 0, s.w, bottom); c.clip();
        // The funnel: on any one day a test with no effect stays inside it 95% of the time. Leaving it is what "clear" means.
        const lines = Math.round((right - left) / (small ? 5 : 6));
        for (let k = 0; k <= lines; k++) {
          const px = mix(left, right, k / lines), i = k / lines * last, j = Math.min(last - 1, Math.floor(i)), se = mix(error(D.days[j], 0), error(D.days[j + 1], 0), i - j) * D.clear, near = s.x < 0 ? 0 : density((px - s.x) / 46);
          const passed = i <= at || phase === 'over', a = (passed ? 0.5 : 0.34) + near * 0.5;
          for (const side of [1, -1]) { const g = c.createLinearGradient(0, y(0), 0, y(side * se)); const rgb = side > 0 ? '77,220,240' : '255,158,61'; g.addColorStop(0, `rgba(${rgb},0)`); g.addColorStop(1, `rgba(${rgb},${a})`); c.strokeStyle = g; c.lineWidth = 1.5; line(c, px, y(0), px, y(side * se)); }
        }
        c.strokeStyle = CREAM; c.globalAlpha = 0.75; c.lineWidth = 1.5; line(c, left, y(0), s.w, y(0)); c.globalAlpha = 1;
        const until = phase === 'over' ? Math.max(stopped, mix(stopped, last, smooth(reveal * 1.5))) : at;
        const colour = (d) => (d.z > D.clear ? CYAN : d.z < -D.clear ? AMBER : CREAM);
        // One rib per finished day: that day's interval.
        now.days.forEach((d, i) => { if (i > until) return; const later = stopped !== null && i > stopped, clear = Math.abs(d.z) > D.clear; c.strokeStyle = colour(d); c.globalAlpha = (hover === i ? 1 : clear ? 0.85 : 0.22) * (later ? 0.55 : 1); c.lineWidth = hover === i ? 3 : clear ? 2.5 : 1.5; line(c, x(i), y(d.lo), x(i), y(d.hi)); });
        c.globalAlpha = 1; c.lineJoin = 'round';
        const trace = (from, to) => { c.beginPath(); const at0 = (i) => { const j = Math.min(last - 1, Math.floor(i)); return mix(now.days[j].value, now.days[j + 1].value, i - j); }; c.moveTo(x(from), y(at0(from))); for (let i = Math.floor(from) + 1; i < to; i++) c.lineTo(x(i), y(now.days[i].value)); c.lineTo(x(to), y(at0(to))); };
        const cut = stopped === null ? until : stopped;
        trace(0, cut); c.strokeStyle = 'rgba(255,241,220,.16)'; c.lineWidth = 11; c.stroke(); c.strokeStyle = CREAM; c.lineWidth = 3; c.stroke();
        if (until > cut) { trace(cut, until); c.setLineDash([3, 5]); c.lineWidth = 2.5; c.stroke(); c.setLineDash([]); }
        now.days.forEach((d, i) => { if (i > until || Math.abs(d.z) <= D.clear) return; c.fillStyle = colour(d); c.beginPath(); c.arc(x(i), y(d.value), small ? 3.5 : 5, 0, 7); c.fill(); });
        // The head: today's interval and, as rays, where the true difference could lie. More data makes it taller and narrower.
        const save = at; if (phase === 'over') at = until; const h = head(), hx = x(at); at = save;
        const reach = (s.w - right - 14) * (error(end, 0) / h.se);
        for (let py = 3; py < bottom; py += 3) { const v = (middle - py) / (middle - 6) * TOP, r = density((v - h.value) / h.se) * reach; if (r < 1) continue; const g = c.createLinearGradient(hx, 0, hx + r, 0), rgb = v > 0 ? '77,220,240' : '255,158,61'; g.addColorStop(0, `rgba(${rgb},.95)`); g.addColorStop(1, `rgba(${rgb},.35)`); c.strokeStyle = g; c.lineWidth = 1.8; line(c, hx, py, hx + r, py); }
        const lo = y(h.value - D.clear * h.se), hi = y(h.value + D.clear * h.se);
        c.strokeStyle = '#fff'; c.lineWidth = 3; line(c, hx, lo, hx, hi); c.lineWidth = 2; line(c, hx - 7, lo, hx + 7, lo); line(c, hx - 7, hi, hx + 7, hi);
        c.fillStyle = '#fff'; c.beginPath(); c.arc(hx, y(h.value), small ? 6 : 8, 0, 7); c.fill();
        if (phase === 'over') {
          const t = smooth(reveal * 2 - 0.9), gate = smooth(reveal * 3 - 2);
          c.strokeStyle = CREAM; c.globalAlpha = 0.8; c.lineWidth = 1.5; c.setLineDash([2, 4]); line(c, x(stopped), 0, x(stopped), bottom); c.setLineDash([]); c.globalAlpha = 1;
          now.days.forEach((d, i) => { if (d.day % 7 || !gate) return; const v = D.weekly_limits[d.day / 7 - 1] * d.se; c.strokeStyle = '#ffffff'; c.globalAlpha = gate; c.lineWidth = 2.5; for (const side of [1, -1]) { const gy = y(side * v); c.beginPath(); c.moveTo(x(i) - 9, gy + side * 7); c.lineTo(x(i) - 9, gy); c.lineTo(x(i) + 9, gy); c.lineTo(x(i) + 9, gy + side * 7); c.stroke(); } c.globalAlpha = 1; });
          c.lineWidth = 5; c.strokeStyle = '#ffe14d'; if (t) line(c, left, y(now.rise), mix(left, s.w, t), y(now.rise));
          const tag = (text, tx, ty, align, fill) => { c.font = `700 ${small ? 14 : 17}px Bricolage, system-ui, sans-serif`; c.textAlign = align; const w = c.measureText(text).width + 16, x0 = clamp(align === 'left' ? tx : tx - w, left, s.w - w); c.fillStyle = fill; c.fillRect(x0, ty - 13, w, 26); c.fillStyle = '#1a0b0f'; c.textAlign = 'left'; c.textBaseline = 'middle'; c.fillText(text, x0 + 8, ty + 1); };
          const high = stopped < last / 2; tag(`You stopped: day ${D.days[stopped]}`, x(stopped), 16, high ? 'left' : 'right', CREAM);
          if (t > 0.6) tag(now.real ? `The truth: ${signed(now.rise * 100, 0)}%` : 'The truth: no effect', left + 6, bottom - 18, 'left', '#ffe14d');
        }
        c.restore();
      },
    };
    const stageOf = stage(canvas, scene);
    paint();
    intro();
    const key = (...names) => el('p', { class: 'lab-key' }, ...names.map(([k, t]) => el('span', {}, el('i', { class: `k-${k}` }), t)));
    const root = el('div', { class: 'lab-analyst' },
      el('div', { class: 'lab-read' }, day, value, range, state),
      el('div', { class: 'lab-canvas' }, canvas, key(['line', 'measured difference'], ['rib', '95% interval'], ['fan', 'inside: not clear']), tip),
      el('div', { class: 'lab-buttons' }, go, ship, drop, wait, el('label', { class: 'lab-check' }, steps, 'One day at a time')), live,
      el('div', { class: 'lab-score' }, el('h3', {}, 'False alarms when nothing changed ', el('small', {}, '(95% interval)')), el('div', { class: 'lab-plates' }, mine.box, daily.box, weekly.box), tally));
    return { root, notes: [el('p', {}, `A new recommender runs against the old one, ${num(D.per_group)} listeners each. The line is the measured difference in kept songs. While it is inside the funnel, the result is not clear. The white brackets at the end are the limits of the weekly plan. Each lamp is a test with no effect; a lit one is a false alarm.`),
      el('p', {}, `Simulated from saved settings: the measured spread between listeners at 7, 14 and ${end} days, and how strongly early results agree with the last day. Days in between, and before day 7, are filled in. The daily wobble is set so that stopping at the first clear day gives the saved share of false alarms; the weekly plan then gives slightly fewer here than its saved rate. Three tests in every five have no effect; the others have a ${pct(D.rise, 0)} rise. Saved rates: ${pct(D.daily.value)} (95% interval ${pct(D.daily.lo)} to ${pct(D.daily.hi)}) and ${pct(D.weekly.value)} (${pct(D.weekly.lo)} to ${pct(D.weekly.hi)}), from ${num(D.splits)} random splits of real listeners.`), data.box] };
  }

  // ---------- 2. the model race ----------
  function race() {
    const D = DATA.race, COLOUR = { ranker: '77,220,240', own_history: '255,158,61' }, TIME = 2.3;
    const cars = D.models.map((m, i) => ({ ...m, i, value: 0, y: i, colour: COLOUR[m.id] ?? '226,196,188' }));
    const best = { all: Math.max(...cars.map((m) => m.all.hi)), new: Math.max(...cars.map((m) => m.new.hi)) };
    let mode = 'all', top = best.all * 1.02, clock = 0, from = [], started = false, moving = false, chosen = null, falling = [], topFrom = top;
    const canvas = el('canvas', { 'aria-hidden': 'true' }), lanes = el('div', { class: 'lab-lanes', role: 'group', 'aria-label': 'The six recommenders, best first' }), detail = el('p', { class: 'lab-detail', role: 'status' });
    const flip = el('button', { type: 'button', role: 'switch', 'aria-checked': 'false', 'aria-label': 'Count only songs new to the listener', class: 'lab-switch', onclick: () => turn(mode === 'all' ? 'new' : 'all') }, el('span', {}, 'All songs'), el('span', {}, 'Only songs new to the listener'));
    const same = el('input', { type: 'checkbox', onchange: () => { if (mode === 'new') begin('scale'); } });
    const again = el('button', { type: 'button', class: 'lab-wait', onclick: () => { cars.forEach((m) => { m.value = 0; }); begin('run'); } }, 'Run it again');
    const numbers = table('Show the scores as a table', ['Recommender', 'All songs', '95% interval', 'Only new songs', '95% interval', 'Already known, share of its list']);
    numbers.fill(cars.map((m) => [m.name, num(m.all.value, 3), `${num(m.all.lo, 3)} to ${num(m.all.hi, 3)}`, num(m.new.value, 3), `${num(m.new.lo, 3)} to ${num(m.new.hi, 3)}`, pct(m.known, 0)]));
    cars.forEach((m) => { m.score = el('b'); m.button = el('button', { type: 'button', onclick: () => select(m), 'aria-pressed': 'false' }, el('span', {}, m.name)); m.lane = el('div', { class: 'lab-lane' }, m.button, m.score); lanes.append(m.lane); });
    let kind = 'run';
    const goalTop = () => (mode === 'new' && !same.checked ? best.new * 1.02 : best.all * 1.02), rank = () => { [...cars].sort((a, b) => b[mode].value - a[mode].value).forEach((m, i) => { m.goalY = i; }); };
    function describe() {
      const lead = [...cars].sort((a, b) => b[mode].value - a[mode].value)[0], fav = cars.find((m) => m.id === 'own_history');
      if (chosen) { const v = chosen[mode]; detail.replaceChildren(el('strong', {}, `${chosen.name}: ${num(v.value, 3)}`), ` (95% interval ${num(v.lo, 3)} to ${num(v.hi, 3)}). Of the ten songs it normally suggests, ${pct(chosen.known, chosen.known % 1 ? 1 : 0)} were already known to the listener.`); return; }
      detail.replaceChildren(...(mode === 'all' ? [el('strong', {}, 'Looks like a close race.'), ` Replaying favourites reaches ${pct(fav.all.value / lead.all.value, 0)} of the winner’s score. Now flip the switch.`]
        : [el('strong', {}, 'Replaying favourites falls to zero.'), ` It can only suggest what you already know. The ${lead.name.toLowerCase()} still leads, with ${num(lead.new.value, 3)}.`]));
    }
    function select(m) { chosen = chosen === m ? null : m; cars.forEach((o) => o.button.setAttribute('aria-pressed', String(o === chosen))); describe(); s.wake(); }
    function turn(to) {
      mode = to; chosen = null; cars.forEach((o) => o.button.setAttribute('aria-pressed', 'false'));
      flip.setAttribute('aria-checked', String(mode === 'new')); root.classList.toggle('is-new', mode === 'new'); started = true;
      if (mode === 'new' && !still.matches) for (const m of cars) { const next = random(m.i + 1); for (let px = view.x(m.new.value); px < view.x(m.value); px += view.pitch) falling.push({ px, y: view.lane * (m.y + view.mid), h: view.slat, vx: (next() - 0.35) * 90, vy: -next() * 130, turn: (next() - 0.5) * 9, angle: 0, wait: next() * 0.25, life: 1, colour: m.colour }); }
      describe(); begin('flip');
    }
    function begin(what) { kind = what; clock = 0; from = cars.map((m) => [m.value, m.y]); topFrom = top; rank(); moving = true; if (still.matches) finish(); s.wake(); }
    function finish() { cars.forEach((m) => { m.value = m[mode].value; m.y = m.goalY; }); top = goalTop(); moving = false; falling = []; settle(); }
    function settle() { if (!lanes.contains(document.activeElement)) lanes.append(...[...cars].sort((a, b) => a.goalY - b.goalY).map((m) => m.lane)); }
    let view = { x: () => 0 };
    const measure = () => { const small = s.w < 640, left = small ? 0 : 214, right = s.w - (small ? 62 : 90), lane = (s.h - 34) / cars.length; view = { small, left, right, lane, pitch: small ? 4 : 6, slat: small ? 24 : Math.min(46, lane * 0.66), mid: small ? 0.68 : 0.5, x: (v) => left + v / top * (right - left) }; };
    const root = el('div', { class: 'lab-race' });
    const scene = {
      enter() { if (!started) { started = true; begin('run'); } },
      step(dt) {
        measure();
        if (moving) {
          clock += dt;
          const drop = mode === 'new' && kind === 'flip', zoom = kind === 'run' ? 1 : smooth((clock - (drop ? 1 : 0)) / 1.1), place = drop ? smooth((clock - 1) / 0.9) : smooth(clock / 0.9);
          top = Math.exp(mix(Math.log(topFrom), Math.log(goalTop()), zoom));
          cars.forEach((m, i) => {
            const target = m[mode].value, [v, y] = from[i];
            // Going up, all run at the same speed and stop when they have reached their score.
            m.value = drop ? target : v + (target - v) * (() => { const t = clock / TIME / Math.max(0.12, Math.abs(target - v) / best[mode]); return t >= 1 ? 1 : 1 - (1 - t) ** 1.7; })();
            m.y = mix(y, m.goalY, place);
          });
          if (clock > (drop ? 2.2 : TIME + 0.1)) finish();
        }
        falling = falling.filter((f) => { if ((f.wait -= dt) > 0) return true; f.vy += 900 * dt; f.px += f.vx * dt; f.y += f.vy * dt; f.angle += f.turn * dt; f.life -= dt / 1.1; return f.life > 0 && f.y < s.h + 40; });
        cars.forEach((m) => { m.lane.style.transform = `translateY(${m.y * view.lane}px)`; m.lane.style.height = `${view.lane}px`; const zero = mode === 'new' && !m.new.value && m.value === 0; const text = zero ? '0. It never suggests a new song.' : num(m.value, 3); if (m.score.textContent !== text) m.score.textContent = text; m.score.style.left = `${view.x(zero ? 0 : Math.max(m.value, moving ? 0 : m[mode].hi)) + 10}px`; m.score.style.top = `${view.mid * view.lane}px`; });
        return moving || falling.length > 0;
      },
      point() { const i = s.y < 0 ? -1 : Math.floor(s.y / view.lane); canvas.style.cursor = i >= 0 && i < cars.length ? 'pointer' : ''; },
      draw(c) {
        const { left, right, lane, pitch, slat, small, x } = view, bottom = lane * cars.length;
        c.font = `${small ? 14 : 16}px system-ui, sans-serif`; c.textAlign = 'center'; c.lineWidth = 1;
        const step = top > 0.13 ? 0.05 : 0.01;
        for (let k = 0; k * step <= top * 1.001; k++) { const px = x(k * step); c.strokeStyle = `rgba(255,241,220,${k ? 0.13 : 0.6})`; line(c, px, 0, px, bottom + 6); c.fillStyle = '#e8d6c8'; if (px < s.w - 14) c.fillText(num(k * step, 2), Math.max(small ? 13 : 0, px), bottom + 24); }
        for (const m of cars) {
          const cy = lane * (m.y + view.mid), v = m[mode], faded = chosen && chosen !== m, over = s.y >= 0 && Math.floor(s.y / lane) === Math.round(m.y);
          // A slat's brightness is the chance that the true score reaches that far, so the uncertain end fades out.
          const tail = moving ? m.value : Math.max(m.value, v.hi);
          for (let px = left + 2; px < x(tail); px += pitch) {
            const at = (px - left) / (right - left) * top, sure = moving || !v.se ? 1 : above((at - m.value) / v.se), near = s.x < 0 ? 0 : density((px - s.x) / 34) * density((cy - s.y) / (lane * 0.7)), run = moving ? density((x(m.value) - px) / 60) : 0;
            const h = slat * (0.8 + 0.2 * Math.sin(px * 0.05 + m.i) * (small ? 0.4 : 1)) + near * 20 + run * 10;
            c.fillStyle = `rgba(${m.colour},${(0.1 + 0.72 * sure + 0.18 * Math.max(near, run)) * (faded ? 0.35 : over ? 1 : 0.92)})`; c.fillRect(px, cy - h / 2, pitch - 2, h);
          }
          if (!moving && v.hi > v.lo) { c.strokeStyle = '#fff'; c.lineWidth = 2; line(c, x(v.lo), cy, x(v.hi), cy); line(c, x(v.lo), cy - 7, x(v.lo), cy + 7); line(c, x(v.hi), cy - 7, x(v.hi), cy + 7); c.lineWidth = 1; }
        }
        for (const f of falling) { c.save(); c.translate(f.px, f.y); c.rotate(f.angle); c.fillStyle = `rgba(${f.colour},${clamp(f.life) * 0.9})`; c.fillRect(-1.5, -f.h / 2, pitch - 2, f.h); c.restore(); }
      },
    };
    const s = stage(canvas, scene);
    canvas.addEventListener('click', () => { const m = cars.find((o) => Math.round(o.y) === Math.floor(s.y / view.lane)); if (m) select(m); });
    describe();
    root.append(el('div', { class: 'lab-race-top' }, flip, detail), el('div', { class: 'lab-canvas' }, canvas, lanes),
      el('div', { class: 'lab-row' }, again, el('label', { class: 'lab-check' }, same, 'Keep the same scale'), el('p', { class: 'lab-small' }, 'White marks: 95% intervals')));
    return { root, notes: [el('p', {}, 'A higher score means that songs they really played sit nearer the top of the list.'), el('p', {}, `The score is NDCG at 10, from 0 to 1. White marks are 95% intervals; a bar fades where the true score may not reach. The wave in the bars is only decoration. All songs: ${num(D.listeners)} listeners. Only new songs: the ${num(D.discovery_listeners)} who played something new that day, so the two scores answer different questions. The scale gets finer after the switch unless you keep it. Nobody was shown these lists.`), numbers.box] };
  }

  // ---------- 3. the answer that will not hold still ----------
  function needle() {
    const D = DATA.needle, items = D.items, MOST = 5.5, SPAN = 1.36, most = agreement(items.map((d) => ({ lo: d.lo * 100, hi: d.hi * 100 })));
    const EQUAL = { listener: 'same listener', month: 'same 30 days', day: 'same day', popularity: 'similar popularity', age: 'similar song age', others: 'others choose it about as often', weights: `${D.factors} measured factors, by weights` };
    let now = 0, angle = 0, speed = 0, wide = 0.02, tour = null, awake = false, hover = null;
    const seen = new Map(), angleOf = (v) => clamp(v * 100 / MOST, -1, 1) * SPAN;
    const canvas = el('canvas', { 'aria-hidden': 'true' }), value = el('b'), range = el('span'), about = el('span'), held = el('p', { class: 'lab-held' }), live = el('div', { class: 'lab-dial-read', role: 'status' }, value, range, el('span', { class: 'lab-what' }, 'Gap in songs played again within 30 days')), found = el('p', { class: 'lab-small' });
    const points = (d) => `${signed(d.diff * 100)} points`, span = (d) => `95% interval ${signed(d.lo * 100)} to ${signed(d.hi * 100)}`;
    const tell = (d) => `Held equal: ${d.equal.map((k) => EQUAL[k]).join(', ')}. Describes: ${d.about[0].toLowerCase()}${d.about.slice(1)}${d.later ? ' Added after seeing the data.' : ''}`;
    const radios = items.map((d, i) => el('input', { type: 'radio', name: 'lab-equal', value: d.id, onchange: () => { halt(); pick(i); } }));
    // A comparison shows its gap in the list once it has been tried.
    const tried = items.map((d) => el('output', { hidden: true, 'data-side': d.lo > 0 ? 1 : d.hi < 0 ? -1 : 0 }, signed(d.diff * 100)));
    const labels = items.map((d, i) => el('label', { class: 'lab-pick' }, radios[i], el('b', {}, d.name, d.later ? '*' : ''), tried[i]));
    const play = el('button', { type: 'button', class: 'lab-go', onclick: () => { if (tour) return halt(); step(); } }, 'Try all eight');
    function halt() { clearTimeout(tour); tour = null; play.textContent = 'Try all eight'; }
    let left = [];
    function step() { left = items.map((_, i) => (now + 1 + i) % items.length); play.textContent = 'Stop here'; const next = () => { if (!left.length) return halt(); pick(left.shift()); tour = setTimeout(next, left.length ? 1500 : 0); }; next(); }
    function pick(i) {
      now = i; const d = items[i]; if (!seen.has(i)) seen.set(i, still.matches ? 1 : 0);
      tried[i].hidden = false; held.replaceChildren(el('b', {}, 'Held equal: '), `${d.equal.map((k) => EQUAL[k]).join(', ')}.`, d.later ? ' * Added after seeing the data.' : ''); radios[i].checked = true; value.textContent = points(d); range.textContent = span(d) + (d.id === 'main' ? '. Groups still uneven.' : ''); about.textContent = tell(d);
      found.textContent = seen.size < items.length ? `${seen.size} of ${items.length} tried` : `No single gap fits more than ${most} of the ${items.length} intervals.`;
      if (still.matches) { angle = angleOf(d.diff); wide = d.hi - d.lo; } s.wake();
    }
    const side = (d) => (d.lo > 0 ? CYAN : d.hi < 0 ? AMBER : CREAM);
    let geo = { x: 0, y: 0, R: 1 };
    const ring = (i) => geo.R * (0.93 - i * 0.068), spot = (a, r) => [geo.x + Math.sin(a) * r, geo.y - Math.cos(a) * r];
    const arc = (c, r, a, b) => { c.beginPath(); c.arc(geo.x, geo.y, r, a - Math.PI / 2, b - Math.PI / 2); c.stroke(); };
    // The dial's own lines never move, so they are drawn once for each size.
    let kept = null, keptFor = '';
    function face(s, glow) {
      const scale = canvas.width / s.w, key = `${canvas.width}x${canvas.height}`;
      if (key === keptFor) return kept;
      keptFor = key; kept = el('canvas', { width: canvas.width, height: canvas.height });
      const c = kept.getContext('2d'); c.scale(scale, scale); c.globalAlpha = 0.34; c.lineWidth = 1.4;
      for (const sign of [1, -1]) { c.strokeStyle = glow(sign > 0 ? '77,220,240' : '255,158,61', 0, 0.62); c.beginPath(); for (let k = 1; k <= 70; k++) { const a = sign * k / 70 * SPAN; c.moveTo(...spot(a, geo.R * 0.16)); c.lineTo(...spot(a, geo.R * 0.98)); } c.stroke(); }
      c.globalAlpha = 1; c.lineWidth = 1; c.strokeStyle = 'rgba(255,241,220,.13)'; items.forEach((_, i) => arc(c, ring(i), -SPAN, SPAN));
      return kept;
    }
    /** The mark under the pointer, if any. */
    const close = () => { const hit = [...seen.keys()].filter((i) => Math.abs(ring(i) - hover.r) < geo.R * 0.036 && hover.a > angleOf(items[i].lo) - 0.05 && hover.a < angleOf(items[i].hi) + 0.05); return hit.length ? hit[0] : null; };
    const scene = {
      enter() { if (!awake) { awake = true; pick(0); } },
      step(dt, s) {
        const tall = s.h - 14; geo = { x: s.w / 2, y: tall, R: Math.min(tall - 38, (s.w / 2 - 14) / Math.sin(SPAN)) };
        const goal = awake ? angleOf(items[now].diff) : 0; let busy = false;
        if (!still.matches) { // a damped spring: it overshoots, swings a few times and stops
          for (let k = 0; k < 4; k++) { speed += ((goal - angle) * 62 - speed * 3.3) * dt / 4; angle += speed * dt / 4; }
          const w = items[now].hi - items[now].lo; wide += (w - wide) * (1 - Math.exp(-dt * 5));
          if (Math.abs(goal - angle) < 1.5e-3 && Math.abs(speed) < 0.012) { angle = goal; speed = 0; wide = w; } else busy = true;
        }
        for (const [i, t] of seen) if (t < 1) { seen.set(i, Math.min(1, t + dt / 0.8)); busy = true; }
        return busy && awake;
      },
      point(s) {
        if (s.x < 0) { hover = null; canvas.style.cursor = ''; return; }
        const dx = s.x - geo.x, dy = geo.y - s.y, r = Math.hypot(dx, dy), a = Math.atan2(dx, dy); hover = Math.abs(a) <= SPAN && r < geo.R * 1.12 && r > geo.R * 0.2 ? { a, r } : null; canvas.style.cursor = hover ? 'crosshair' : '';
      },
      draw(c, s) {
        const { x, y, R } = geo, small = s.w < 520, size = small ? 14 : 17;
        c.lineCap = 'butt'; c.textAlign = 'center'; c.textBaseline = 'middle';
        // One gradient per side, centred on the hub, serves every ray.
        const glow = (rgb, from, to) => { const g = c.createRadialGradient(x, y, R * 0.13, x, y, R); g.addColorStop(0, `rgba(${rgb},${from})`); g.addColorStop(1, `rgba(${rgb},${to})`); return g; };
        c.drawImage(face(s, glow), 0, 0, s.w, s.h);
        for (const sign of [1, -1]) {
          const ray = (k) => { const a = sign * k / 70 * SPAN; c.moveTo(...spot(a, R * 0.16)); c.lineTo(...spot(a, R * 0.98)); };
          if (hover) { c.strokeStyle = glow(sign > 0 ? '77,220,240' : '255,158,61', 0, 0.62); c.lineWidth = 1.4; }
          if (hover) for (let k = 1; k <= 70; k++) { const near = density((sign * k / 70 * SPAN - hover.a) / 0.12); if (near < 0.05) continue; c.globalAlpha = near; c.beginPath(); ray(k); c.stroke(); }
        }
        c.globalAlpha = 1;
        for (let k = -MOST * 4; k <= MOST * 4; k++) { const a = k / 4 / MOST * SPAN, whole = k % 4 === 0, [x1, y1] = spot(a, R), [x2, y2] = spot(a, R + (whole ? 13 : 6)), lit = density((a - angle) / 0.09); c.strokeStyle = k > 0 ? CYAN : k < 0 ? AMBER : CREAM; c.globalAlpha = (whole ? 0.75 : 0.35) + 0.4 * lit; c.lineWidth = whole ? 2.5 : 1.5; line(c, x1, y1, x2, y2);
          if (whole && (k % 8 === 0)) { const [tx, ty] = spot(a, R + 26); c.globalAlpha = 1; c.fillStyle = '#f2e2d2'; c.font = `600 ${size}px system-ui, sans-serif`; c.fillText(signed(k / 4, 0), tx, ty); } }
        c.globalAlpha = 1;
        // The beam: rays as bright as the interval makes each value likely.
        const se = Math.max(1e-4, wide / 2 / 1.96) * 100 / MOST * SPAN, rays = small ? 44 : 60, beams = [glow('255,158,61', 0.05, 0.95), glow('77,220,240', 0.05, 0.95)];
        c.lineWidth = Math.max(1.2, R * se * 6.4 / rays * 0.62);
        for (let k = 0; k <= rays; k++) { const z = (k / rays - 0.5) * 6.4, a = angle + z * se, p = density(z), [x1, y1] = spot(a, R * 0.13), [x2, y2] = spot(a, R * 0.985); if (p < 0.01) continue; c.globalAlpha = p; c.strokeStyle = beams[a > 0 ? 1 : 0]; line(c, x1, y1, x2, y2); }
        c.globalAlpha = 1;
        items.forEach((d, i) => {
          const r = ring(i), t = seen.get(i); if (t === undefined) return;
          const m = angleOf(d.diff), e = smooth(t), here = i === now; c.globalAlpha = here ? 1 : 0.85; c.strokeStyle = side(d); c.lineWidth = here ? 10 : 6; arc(c, r, mix(m, angleOf(d.lo), e), mix(m, angleOf(d.hi), e));
          const [px, py] = spot(m, r); c.fillStyle = '#1c080d'; c.beginPath(); c.arc(px, py, here ? 8 : 5.5, 0, 7); c.fill(); c.fillStyle = side(d); c.beginPath(); c.arc(px, py, here ? 5.5 : 3.5, 0, 7); c.fill(); c.globalAlpha = 1;
        });
        c.strokeStyle = 'rgba(255,241,220,.55)'; c.lineWidth = 1.5; c.setLineDash([3, 6]); line(c, x, y - R * 0.14, x, y - R); c.setLineDash([]);
        const [tx, ty] = spot(angle, R * 0.99), [ax, ay] = spot(angle + Math.PI / 2, 6), [bx, by] = spot(angle - Math.PI / 2, 6);
        c.fillStyle = CREAM; c.beginPath(); c.moveTo(ax, ay); c.lineTo(tx, ty); c.lineTo(bx, by); c.fill(); c.beginPath(); c.arc(x, y, 13, 0, 7); c.fill(); c.fillStyle = '#1c080d'; c.beginPath(); c.arc(x, y, 5, 0, 7); c.fill();
        if (hover) {
          const v = hover.a / SPAN * MOST / 100, n = items.filter((d) => d.lo <= v && v <= d.hi).length, [hx, hy] = spot(hover.a, R + 4), [ix, iy] = spot(hover.a, R * 0.2);
          c.strokeStyle = '#fff'; c.lineWidth = 1.5; line(c, ix, iy, hx, hy);
          const near = close(), text = near === null ? `${signed(v * 100)}: inside ${n} of ${items.length} intervals` : `${items[near].name}: ${signed(items[near].diff * 100)}`; c.font = `600 ${size}px system-ui, sans-serif`; const w = c.measureText(text).width + 18, x0 = clamp(s.x - w / 2, 2, s.w - w - 2), y0 = clamp(s.y - 46, 2, s.h - 34); c.fillStyle = CREAM; c.fillRect(x0, y0, w, 30); c.fillStyle = '#1c080d'; c.fillText(text, x0 + w / 2, y0 + 16);
        }
      },
    };
    const s = stage(canvas, scene);
    canvas.addEventListener('click', () => { const i = hover && close(); if (i !== null) { halt(); pick(i); } });
    value.textContent = points(items[0]); range.textContent = span(items[0]); radios[0].checked = true; about.textContent = tell(items[0]);
    const numbers = table('Show the eight comparisons as a table', ['Comparison', 'Gap, points', '95% interval', 'Held equal', 'Which plays']);
    numbers.fill(items.map((d) => [d.name + (d.later ? '*' : ''), signed(d.diff * 100), `${signed(d.lo * 100)} to ${signed(d.hi * 100)}`, d.equal.map((k) => EQUAL[k]).join(', '), d.about]));
    const root = el('div', { class: 'lab-needle' },
      el('div', { class: 'lab-dial' }, el('div', { class: 'lab-ends' }, el('span', {}, 'Chosen songs came back more'), el('span', {}, 'Recommended songs came back more')), el('div', { class: 'lab-canvas' }, canvas), live),
      el('div', { class: 'lab-side' }, el('fieldset', {}, el('legend', {}, 'Pick one. Watch the needle.'), el('div', { class: 'lab-picks' }, ...labels)), held,
        el('div', { class: 'lab-end' }, play, el('p', { class: 'lab-cannot' }, 'Verdict: cannot tell')), found));
    return { root, notes: [el('p', {}, 'Do listeners come back to recommended songs more than to songs they chose? Pick what is held equal in the comparison and watch the needle.'), el('p', {}, el('strong', {}, 'Showing now. '), about), el('p', {}, `The gap is the share of first plays the listener came back to within 30 days, recommended minus chosen, in percentage points. The eight comparisons describe different sets of plays, so they need not agree, and none of them shows what recommending does. In the planned one, ${D.uneven} of ${D.factors} measured factors were still uneven. “Chosen” means the play did not start from a personalised feed or playlist. The two with a star were added after seeing the data.`), numbers.box] };
  }

  const PIECES = { analyst, race, needle };
  Object.assign(api, { stage, el, still, clamp, smooth, mix, piece: (name) => PIECES[name]() });
  // lab_dev.html shows all three without the rest of the page.
  const dev = document.getElementById('lab');
  if (dev) for (const name of Object.keys(PIECES)) { const p = PIECES[name](); dev.append(el('div', { class: 'lab lab-dev' }, p.root), ...p.notes); }
})();
