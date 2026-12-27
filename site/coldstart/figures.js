// Two wide figures: the ten-day wave (exact counts) and the peeking picture (simulated lines, saved rates).
(() => {
  const NS = 'http://www.w3.org/2000/svg', { still, clamp } = window.Scenes, $ = (id) => document.getElementById(id);
  const num = (v) => v.toLocaleString('en-GB');
  const add = (parent, tag, attrs, text) => { const el = document.createElementNS(NS, tag); for (const k in attrs) el.setAttribute(k, attrs[k]); if (text !== undefined) el.textContent = text; parent.append(el); return el; };
  const whenSeen = (el, act, threshold = 0.45) => { const o = new IntersectionObserver((e) => { if (e.some((x) => x.isIntersecting)) { o.disconnect(); act(); } }, { threshold }); o.observe(el); };

  // ---------- ten days: repeats by hour, recommended up, the rest down ----------
  function wave(hours) {
    const box = $('wave'), read = $('wave-read'), n = hours.hour.length, half = n / 2, top = Math.max(...hours.recommended), low = Math.max(...hours.organic);
    let at = half, width = 0, height = 0, played = still.matches, svg, marks = [];
    const say = (i, picked = true) => { at = clamp(i, 0, n - 1); marks.forEach((m, k) => m.classList.toggle('at', picked && k === at));
      read.textContent = `${hours.hour[at]} hours after the last play: ${num(hours.recommended[at])} recommended repeats and ${num(hours.organic[at])} others.` + (at >= half ? ` A day earlier: ${num(hours.recommended[at - half])} and ${num(hours.organic[at - half])}.` : ''); };
    const draw = () => {
      const w = width, h = height, pad = 30, step = w / n, unit = (h - 2 * pad) / (top + low), zero = pad + top * unit, gap = step > 14 ? 4 : step > 8 ? 2 : 1.4;
      svg = document.createElementNS(NS, 'svg'); marks = [];
      for (const [k, v] of Object.entries({ height: h, width: w, tabindex: 0, role: 'img', class: played ? 'on' : '', 'aria-label': 'Repeats by hour since the last play. Recommended repeats rise far above the day before once 240 hours have passed; the others do not. Use the arrow keys to read values.' })) svg.setAttribute(k, v);
      const defs = add(svg, 'defs', {});
      for (const id of ['rec', 'recd', 'org', 'orgd']) { const p = add(defs, 'pattern', { id: `led-${id}`, width: 8, height: 5, patternUnits: 'userSpaceOnUse', y: zero }); add(p, 'rect', { width: 8, height: 3.6, class: `led-${id}` }); }
      add(svg, 'rect', { x: half * step, y: 0, width: half * step, height: h, class: 'after' });
      for (let i = 0; i < n; i++) {
        const g = add(svg, 'g', { class: 'hour', style: `--wait:${i * 34}ms` }), up = hours.recommended[i] * unit, down = hours.organic[i] * unit;
        add(g, 'rect', { x: i * step + gap / 2, y: zero - up, width: step - gap, height: up - 1.5, fill: `url(#led-${i < half ? 'recd' : 'rec'})`, class: 'up', style: `transform-origin:0 ${zero}px` });
        add(g, 'rect', { x: i * step + gap / 2, y: zero + 1.5, width: step - gap, height: down, fill: `url(#led-${i < half ? 'orgd' : 'org'})`, class: 'down', style: `transform-origin:0 ${zero}px` });
        add(g, 'rect', { x: i * step, y: zero - up - 4, width: step, height: up + down + 8, class: 'pick' });
        marks.push(g);
      }
      for (const [side, sign] of [['recommended', -1], ['organic', 1]]) {
        const d = hours[side].slice(0, half).map((v, i) => `${i ? 'L' : 'M'}${(half + i) * step},${zero + sign * v * unit}H${(half + i + 1) * step}`).join('');
        add(svg, 'path', { d, class: 'before' });
      }
      add(svg, 'line', { x1: half * step, x2: half * step, y1: 0, y2: h, class: 'gate' });
      const small = w < 600;
      add(svg, 'text', { x: half * step + 10, y: 18, class: 'gate-name' }, small ? '240 hours' : '240 hours: ten days exactly');
      add(svg, 'text', { x: 0, y: 18 }, small ? 'Hour 216' : 'Hour 216, the tenth 24 hours'); add(svg, 'text', { x: w, y: h - 6, 'text-anchor': 'end' }, small ? 'hour 264' : 'hour 264');
      box.querySelector('svg')?.remove(); box.prepend(svg);
      svg.addEventListener('pointermove', (e) => say(Math.floor((e.clientX - svg.getBoundingClientRect().left) / step)));
      svg.addEventListener('pointerdown', (e) => say(Math.floor((e.clientX - svg.getBoundingClientRect().left) / step)));
      svg.addEventListener('keydown', (e) => { const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (d) { e.preventDefault(); say(at + d); } });
      say(at, false);
    };
    const details = document.createElement('details'), table = document.createElement('table'), scroll = document.createElement('div');
    details.append(Object.assign(document.createElement('summary'), { textContent: 'Show the numbers as a table' }), scroll); scroll.className = 'scroll'; scroll.append(table);
    const head = table.createTHead().insertRow();
    ['Hours since the last play', 'Recommended', 'Not recommended'].forEach((t) => head.append(Object.assign(document.createElement('th'), { scope: 'col', textContent: t })));
    const body = table.createTBody();
    hours.hour.forEach((h, i) => { const r = body.insertRow(); [h, num(hours.recommended[i]), num(hours.organic[i])].forEach((t) => { r.insertCell().textContent = t; }); });
    $('notes-wave').append(details);
    new ResizeObserver(() => { if (box.clientWidth && (box.clientWidth !== width || box.clientHeight !== height)) { width = box.clientWidth; height = box.clientHeight; draw(); } }).observe(box);
    whenSeen(box, () => { played = true; svg?.classList.add('on'); }, 0.3);
  }

  // ---------- peeking: many tests of two identical groups ----------
  const TESTS = 400, SEED = 28;
  function peeking(e) {
    const { DAYS, crowd } = window.Sim, weekly = DAYS.map((d) => (d % 7 ? Infinity : e.weekly_limits[d / 7 - 1])), rules = [
      { id: 'daily', limits: DAYS.map(() => 1.96), saved: e.false_alarms['plain test, every day'].by_day, name: 'Checked every day' },
      { id: 'weekly', limits: weekly, saved: e.false_alarms["O'Brien-Fleming, every week"].by_day, name: 'Checked weekly' }];
    $('peek-n').textContent = num(TESTS);
    let day = 28, playing = false, last = 0, waiting = false, ready = false;
    const slider = $('day'), button = $('peek-play'), share = (r, d) => r.saved[Math.min(26, Math.floor(d + 1e-6) - 2)];
    const words = () => { slider.value = Math.floor(day + 1e-6); $('day-out').textContent = slider.value; button.textContent = playing ? 'Pause' : 'Play';
      for (const r of rules) { const t = `${(share(r, day) * 100).toLocaleString('en-GB', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`; $(`${r.id}-now`).textContent = t;
        r.canvas.setAttribute('aria-label', `${r.name}: ${TESTS} simulated tests between identical groups. By day ${slider.value}, ${t} had wrongly crossed the limit.`); } };
    const paint = (r) => {
      const c = r.canvas.getContext('2d'), w = r.canvas.clientWidth, h = r.canvas.clientHeight, dpr = Math.min(2, devicePixelRatio || 1);
      if (!w) return;
      if (r.canvas.width !== Math.round(w * dpr) || r.canvas.height !== Math.round(h * dpr)) { r.canvas.width = Math.round(w * dpr); r.canvas.height = Math.round(h * dpr); }
      c.setTransform(dpr, 0, 0, dpr, 0, 0); c.globalCompositeOperation = 'source-over'; c.clearRect(0, 0, w, h);
      const left = 16, right = w - 14, base = h - 26, x = (d) => left + ((d - 2) / 26) * (right - left), y = (z) => base / 2 - (z / 4.7) * (base / 2);
      const upto = day - 2, trace = (z, end) => { c.beginPath(); c.moveTo(x(2), y(z[0])); const whole = Math.floor(end); for (let i = 1; i <= whole; i++) c.lineTo(x(i + 2), y(z[i])); if (end > whole) { const v = z[whole] + (z[whole + 1] - z[whole]) * (end - whole); c.lineTo(x(end + 2), y(v)); } c.stroke(); };
      // The limits first: a line for daily checks, four gates for weekly ones.
      c.strokeStyle = 'rgba(255,240,224,.75)'; c.lineWidth = 1.5;
      if (r.id === 'daily') for (const s of [-1, 1]) { c.fillStyle = 'rgba(255,79,62,.07)'; c.fillRect(left, s > 0 ? 0 : y(-1.96), right - left, y(1.96)); c.beginPath(); c.moveTo(left, y(1.96 * s)); c.lineTo(right, y(1.96 * s)); c.stroke(); }
      else r.limits.forEach((l, i) => { if (l === Infinity) return; for (const s of [-1, 1]) { const px = x(i + 2); c.fillStyle = 'rgba(255,79,62,.16)'; c.fillRect(px - 5, s > 0 ? 0 : y(-l), 10, y(l)); c.beginPath(); c.moveTo(px - 11, y(l * s)); c.lineTo(px + 11, y(l * s)); c.stroke(); } });
      c.globalCompositeOperation = 'lighter'; c.lineJoin = 'round';
      c.lineWidth = 1; c.strokeStyle = `rgba(255,166,84,${h < 220 ? 0.06 : 0.15})`;
      for (const t of r.tests) if (t.stop < 0 || t.stop > upto) trace(t.z, upto);
      c.lineWidth = 1.5; c.strokeStyle = 'rgba(255,72,52,.62)';
      const called = r.tests.filter((t) => t.stop >= 0 && t.stop <= upto);
      for (const t of called) trace(t.z, t.stop);
      for (const t of called) {
        const age = upto - t.stop, flash = playing ? Math.exp(-age * 1.1) : 0, px = x(t.stop + 2), py = y(clamp(t.z[t.stop], -4.6, 4.6)), size = 9 + flash * 34, g = c.createRadialGradient(px, py, 0, px, py, size);
        g.addColorStop(0, 'rgba(255,236,214,1)'); g.addColorStop(0.16, `rgba(255,120,84,${0.85 + flash * 0.15})`); g.addColorStop(0.45, `rgba(255,60,40,${0.22 + flash * 0.3})`); g.addColorStop(1, 'rgba(255,40,30,0)');
        c.fillStyle = g; c.fillRect(px - size, py - size, size * 2, size * 2);
      }
      c.globalCompositeOperation = 'source-over'; c.fillStyle = '#d3b3ab'; c.font = `${w < 500 ? 14 : 16}px system-ui, sans-serif`;
      for (const d of [2, 7, 14, 21, 28]) { c.textAlign = d === 2 ? 'left' : d === 28 ? 'right' : 'center'; c.fillText(d === 2 ? 'Day 2' : d, d === 2 ? left : d === 28 ? w - 2 : x(d), h - 6); }
    };
    const draw = () => { if (ready) rules.forEach(paint); words(); };
    const frame = (now) => { waiting = false; if (!playing) return; if (document.hidden) { last = 0; return; } day = Math.min(28, day + (last ? Math.min(0.05, (now - last) / 1000) : 0) * 3.4); last = now; if (day >= 28) playing = false; draw(); if (playing) wake(); };
    const wake = () => { if (!waiting) { waiting = true; requestAnimationFrame(frame); } };
    const play = () => { if (day >= 28) day = 2; playing = true; last = 0; wake(); };
    rules.forEach((r) => { r.canvas = $(r.id); new ResizeObserver(draw).observe(r.canvas); });
    // The paths are made shortly before they are needed.
    const near = new IntersectionObserver((seen) => { if (!seen.some((x) => x.isIntersecting)) return; near.disconnect();
      rules.forEach((r) => { r.tests = crowd({ n: TESTS, seed: SEED, correlation: e.correlation_with_day_28, limits: r.limits, byDay: r.saved }); }); ready = true; draw(); }, { rootMargin: '600px' });
    near.observe(rules[0].canvas);
    if (!still.matches) whenSeen(rules[0].canvas, play);
    new IntersectionObserver((s) => { if (playing && !s[s.length - 1].isIntersecting) { playing = false; words(); } }).observe($('peeking'));
    document.addEventListener('visibilitychange', () => { if (playing) wake(); });
    slider.addEventListener('input', () => { playing = false; day = +slider.value; draw(); });
    button.addEventListener('click', () => { if (playing) { playing = false; draw(); } else if (still.matches) { day = 28; draw(); } else play(); });
    words();
  }
  window.Figures = { wave, peeking };
})();
