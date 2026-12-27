(() => {
  const D = window.DATA, $ = (id) => document.getElementById(id);
  const num = (v, digits = 0) => v.toLocaleString('en-GB', { minimumFractionDigits: digits, maximumFractionDigits: digits });
  const pct = (digits) => (v) => `${num(v * 100, digits)}%`;
  const withInterval = (one) => (v) => `${one(v.value)} (95% interval ${one(v.lo)} to ${one(v.hi)})`;
  const signed = (v) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${num(Math.abs(v), 1)}`;
  const gap = (v) => `${signed(v.diff * 100)} percentage points (95% interval ${signed(v.lo * 100)} to ${signed(v.hi * 100)})`;
  const FORMATS = {
    range0: (v) => `${pct(0)(v.lo)} to ${pct(0)(v.hi)}`, range1: (v) => `${pct(1)(v.lo)} to ${pct(1)(v.hi)}`,
    range2: (v) => `${num(v.lo, 2)} to ${num(v.hi, 2)}`, n0: (v) => num(v), n2: (v) => num(v, 2), round: (v) => num(Math.round(v / 1000) * 1000),
    million: (v) => `${num(v / 1e6, 1)} million`, millions: (v) => num(v / 1e6, 1), pct0: pct(0), pct1: pct(1), gap,
    pct0ci: withInterval(pct(0)), pct1ci: withInterval(pct(1)), n4ci: withInterval((v) => num(v, 4)), timesci: (v) => `${num(v.value, 2)} times as many, 95% interval ${num(v.lo, 2)} to ${num(v.hi, 2)}`,
  };
  // Keys may hold spaces and commas, so only the dot separates them.
  const at = (path) => path.split('.').reduce((o, k) => o?.[k], D);

  // ---------- opening scene ----------
  function opening() {
    const L = D.offline.lights, buttons = [...document.querySelectorAll('[data-step]')], spin = $('spin');
    const words = ['songs guessed', 'guesses were right', 'of the right ones were already known', 'of the right ones were already known'];
    const values = [(p) => num(L.guesses * p), (p) => num(L.correct * p), () => pct(1)(L.known / L.correct), () => pct(1)(L.known / L.correct)];
    const scene = window.Scenes.record($('record'), { lights: L, onStage: (stage, progress) => {
      $('label-number').textContent = values[stage](progress);
      $('label-words').textContent = innerWidth < 900 && stage > 1 ? 'already known' : words[stage];
      $('label-new').textContent = stage === 3 ? `${innerWidth < 900 ? '' : 'Only '}${num(L.found)} ${innerWidth < 900 ? '' : 'were '}new` : '';
      $('record').parentElement.dataset.stage = stage;
      buttons.forEach((b, i) => b.setAttribute('aria-pressed', i === stage));
    } });
    buttons.forEach((b, i) => b.addEventListener('click', () => scene.go(i)));
    const say = () => { spin.textContent = scene.spinning ? 'Stop turning' : 'Turn the record'; };
    spin.addEventListener('click', () => { scene.spin(!scene.spinning); say(); });
    say();
    spin.hidden = scene.flat; // the still picture cannot turn on its own
  }

  // ---------- test planner ----------
  const PER = 10;
  let crowd = null, picked = null;
  const POOLS = [5e3, 1e4, 2e4, 3e4, 5e4, 1e5, 2e5, 5e5, 1e6, 2e6];
  function plan() {
    const rise = +$('effect').value / 100, pool = POOLS[+$('pool').value], power = +$('power').value, earlier = $('earlier').value === 'yes';
    $('effect-out').textContent = `${num(rise * 100)}%`;
    $('pool-out').textContent = num(pool);
    const rows = Object.entries(D.experiment.sizes).map(([days, m]) => {
      const saved = earlier ? m.saved : 0;
      return { days: +days, m, need: 2 * window.Planner.perGroup(m.mean, m.sd, rise, power, saved),
        least: window.Planner.detectable(m.mean, m.sd, pool / 2, power, saved) };
    }).sort((a, b) => a.days - b.days);
    // Without a choice of length, the shortest test that is possible is shown.
    const best = rows.find((r) => r.need <= pool), last = rows.find((r) => r.days === picked) ?? rows[rows.length - 1], fit = picked ? (last.need <= pool ? last : undefined) : best, result = $('plan-result');
    const strong = (t) => Object.assign(document.createElement('strong'), { textContent: t });
    if (fit) {
      result.replaceChildren('Run it for ', strong(`${fit.days} days`), ' with ', strong(num(fit.need)), ` listeners, ${num(fit.need / 2)} in each group. `,
        `It would find a real rise from ${num(fit.m.mean, 2)} to ${num(fit.m.mean * (1 + rise), 2)} kept discoveries per listener ${num(power * 100)}% of the time.`);
    } else {
      result.replaceChildren(strong('Not enough listeners. '), `${picked ? '' : 'Even '}${last.days} days would need ${num(last.need)}. With ${num(pool)} listeners, the smallest rise you could reliably find is about ${num(last.least * 100, 1)}%.`);
    }
    const shown = fit ?? last, held = document.activeElement?.closest?.('#lengths') ? shown.days : 0, most = Math.max(...rows.map((r) => r.need));
    $('lengths').replaceChildren(...rows.map((r) => {
      const b = document.createElement('button'), i = document.createElement('i');
      b.type = 'button'; b.setAttribute('aria-pressed', String(r === shown)); b.classList.toggle('enough', r.need <= pool);
      i.style.width = `${Math.max(1, r.need / most * 100)}%`;
      b.append(strong(`${r.days} days`), Object.assign(document.createElement('span'), { textContent: num(r.need) }), Object.assign(document.createElement('small'), { textContent: r.need <= pool ? 'enough' : 'too few' }), i);
      b.addEventListener('click', () => { picked = r.days; plan(); }); return b;
    }));
    if (held) $('lengths').querySelector('[aria-pressed=true]').focus({ preventScroll: true });
    crowd ??= window.Scenes.crowd($('crowd'), { per: PER, log: D.experiment.window.listeners, onMove: ({ log, old, fresh, width, tall }) => {
      document.querySelector('.side.log').style.transform = tall ? `translate(${log[0]}px, ${log[1] + 8}px) translate(-50%)` : `translate(${log[0]}px, ${log[1] - 12}px) translate(-50%, -100%)`;
      document.querySelector('.side.old').style.transform = tall ? '' : `translate(${old[0]}px, ${Math.max(76, old[1] - 12)}px) translate(-100%, -100%)`;
      const right = document.querySelector('.side.new'); right.style.transform = tall ? '' : `translate(${Math.min(0, fresh[0] + right.offsetWidth - width)}px, ${Math.max(76, fresh[1] - 12)}px) translateY(-100%)`; } });
    crowd.show({ need: shown.need, pool });
    document.querySelector('.side.old b').textContent = document.querySelector('.side.new b').textContent = num(shown.need / 2);
    $('per').textContent = num(PER);
    $('missing').textContent = fit ? '' : `Dim points are the ${num(shown.need - pool)} listeners you would still be missing.`;
    window.Charts.bars($('plan-chart'), { label: 'Listeners needed by test length', axis: 'Listeners needed, both groups', rowName: 'Test length', labelWidth: 80,
      rows: rows.map((r) => ({ label: `${r.days} days`, value: r.need, slot: r === fit ? 1 : 0, note: r.need <= pool ? 'You have enough listeners' : 'More than you can enrol' })),
      ref: { value: pool, name: 'listeners you can enrol' }, format: compact });
  }
  const compact = (v) => (v >= 1e6 ? `${num(v / 1e6, v % 1e6 ? 1 : 0)} m` : num(v));
  ['effect', 'pool', 'power', 'earlier'].forEach((id) => $(id).addEventListener('input', () => { picked = null; plan(); }));

  // ---------- findings ----------
  function offline() {
    const names = { ranker: 'Full recommender', own_history: 'Replay favourites', two_tower: 'Two-tower model', itemknn: 'Similar songs', sasrec64: 'Sequence model', decay_pop: 'Popular lately' };
    const rows = (key) => D.offline.order.all.map((m) => ({ label: names[m], ...D.offline.models[m][key], slot: m === 'ranker' ? 1 : m === 'own_history' ? 2 : 0 }));
    const shared = { axis: 'Ranking score', rowName: 'Method', labelWidth: 150 };
    window.Charts.bars($('all-chart'), { ...shared, label: 'Ranking score on all songs', rows: rows('ndcg_all'), format: (v) => num(v, 3) });
    window.Charts.bars($('new-chart'), { ...shared, label: 'Ranking score on songs new to the listener', rows: rows('ndcg_discovery'), format: (v) => num(v, 3) });
  }
  function peeking() {
    const f = D.experiment.false_alarms, daily = f['plain test, every day'].by_day;
    window.Charts.lines($('peek-chart'), { label: 'False alarms by day of the test', axisX: 'Day of the test', x: daily.map((_, i) => i + 2), zero: true, format: pct(1), formatX: String,
      series: [{ name: 'Plain test, checked every day', values: daily, slot: 2 }, { name: 'Stricter early limit, checked weekly', values: f["O'Brien-Fleming, every week"].by_day, slot: 1 }],
      ref: { value: 0.05, name: 'false alarms you signed up for' } });
  }

  function returns() {
    const o = D.overview;
    window.Charts.lines($('curve-chart'), { label: 'Share of first plays returned to', axisX: 'Days since the first play', x: o.return_days, zero: true, format: pct(0), mark: o.return_days.indexOf(10),
      series: [{ name: 'First play was recommended', values: o.return_curve.recommended, slot: 1 }, { name: 'First play was chosen', values: o.return_curve.organic, slot: 2 }] });
  }
  function segments() {
    const s = D.segments, names = s.names;
    window.Charts.bars($('segment-chart'), { label: 'Share still in the same group 60 days later', axis: 'Still in the same group', rowName: 'Group', labelWidth: 170,
      rows: names.map((label, i) => ({ label, value: s.moves[i][i], slot: 1 })), ref: { value: s.kept_by_chance, name: 'all listeners, if groups were dealt out by chance' }, format: pct(0) });
    const body = $('segment-table').tBodies[0];
    s.profile.forEach((p, i) => [names[i], pct(0)(s.size[i]), num(p.active_days), pct(0)(p.organic_share), pct(0)(p.first_play_share)]
      .reduce((tr, t) => { tr.insertCell().textContent = t; return tr; }, body.insertRow()));
  }

  /** Small picture for one method card: the eight measured gaps with their intervals. */
  function miniGaps() {
    const NS = 'http://www.w3.org/2000/svg', items = window.LAB_DATA.needle.items, svg = document.createElementNS(NS, 'svg'), x = (v) => 60 + v / 0.055 * 56;
    svg.setAttribute('viewBox', '0 0 120 80'); svg.setAttribute('aria-hidden', 'true');
    const add = (d, cls) => { const p = document.createElementNS(NS, 'path'); p.setAttribute('d', d); p.setAttribute('class', cls); svg.append(p); };
    add('M60 2V78', 'l');
    items.forEach((d, i) => add(`M${x(d.lo)} ${8 + i * 9}H${x(d.hi)}`, `t ${d.lo > 0 ? 'c' : d.hi < 0 ? 'a' : 'w'}`));
    $('mini-gaps').append(svg);
  }

  /** Dot pictures for the cards: how many are lit comes from the data. */
  function dotPictures() {
    const e = D.experiment, WHAT = { saved: [Math.round(e.cuped_interval.value * 100), 100, 10], alarms: [Math.round(e.aa.cuped.value * 100), 100, 10], shown: [0, 100, 10], uneven: [D.causal.balance_misses, D.causal.balance_checked, 5],
      active: [Math.round(D.overview.alive_at_end.active_last_block * 400), 400, 20], rise: [100, 100 + Math.round(e.smallest_rise_here * 100), 10] }; // 100 dots, and the rise on top of them
    document.querySelectorAll('[data-dots]').forEach((el) => { const [lit, all, wide] = WHAT[el.dataset.dots]; el.style.setProperty('--n', wide); el.append(...Array.from({ length: all }, (_, i) => { const dot = document.createElement('i'); dot.className = i < lit ? 'on' : 'off'; return dot; })); });
  }

  // ---------- one view at a time ----------
  const still = window.Scenes.still, views = [...document.querySelectorAll('.view')], names = views.map((v) => v.dataset.view), tabs = [...document.querySelectorAll('[data-tab]')];
  const lab = (name, host, notes) => { const p = window.Lab.piece(name); host.append(p.root); $(notes).append(...p.notes); };
  const pane = (name) => document.querySelector(`[data-pane-of="${name}"]`);
  // Each heavy piece is made once, when it is first shown.
  const PREPARE = {
    finding: opening, one: () => lab('analyst', pane('one'), 'notes-analyst'), many: () => window.Figures.peeking(D.experiment), plan,
    race: () => lab('race', pane('race'), 'notes-race'), needle: () => lab('needle', pane('needle'), 'notes-needle'),
    wave: () => window.Figures.wave(D.overview.repeat_hours), groups: () => window.Groups.mount(pane('groups'), D.segments), steps: miniGaps, method: dotPictures,
  };
  const DETAILS = { stop: peeking, count: offline, 'findings/needle': returns, 'findings/groups': segments };
  const once = (jobs, name) => { const job = jobs[name]; if (job) { delete jobs[name]; job(); } };

  const wipe = document.createElement('div'); wipe.className = 'wipe'; wipe.hidden = true; $('views').append(wipe);
  let running = null;
  /** Replace one screen by another: the new one opens from the button like a record, with a groove running ahead of it. */
  function swap(from, to, origin, host) {
    running?.();
    to.hidden = false;
    if (!from || from === to) return;
    if (still.matches || !to.animate) { from.hidden = true; return; }
    const r = host.getBoundingClientRect(), x = (origin?.x ?? r.left + r.width / 2) - r.left, y = Math.max(0, Math.min(r.height, (origin?.y ?? r.top + r.height / 2) - r.top)), far = Math.hypot(Math.max(x, r.width - x), Math.max(y, r.height - y)) + 40;
    const time = { duration: 440, easing: 'cubic-bezier(.45,.05,.3,1)', fill: 'both' };
    to.classList.add('arriving'); from.inert = true;
    const parts = [to.animate({ clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${far}px at ${x}px ${y}px)`] }, time), from.animate({ opacity: [1, 0.25] }, time)];
    if (host === $('views')) { wipe.hidden = false; Object.assign(wipe.style, { left: `${x - far}px`, top: `${y - far}px`, width: `${far * 2}px`, height: `${far * 2}px` }); parts.push(wipe.animate({ transform: ['scale(0)', 'scale(1)'], opacity: [1, 0.5] }, time)); }
    running = () => { running = null; parts.forEach((a) => a.cancel()); from.hidden = true; from.inert = false; to.classList.remove('arriving'); wipe.hidden = true; };
    const mine = running; parts[0].finished.then(() => { if (running === mine) mine(); }, () => {});
  }
  let view = null, origin = null;
  const shown = new Map();
  function route(first) {
    const [name, sub] = location.hash.slice(1).split('/'), next = views[Math.max(0, names.indexOf(name))], before = view;
    const panes = [...next.querySelectorAll('[data-pane-of]')], links = [...next.querySelectorAll('[data-pane]')];
    const wanted = panes.find((p) => p.dataset.paneOf === sub) ?? panes[0], old = shown.get(next) ?? panes[0], same = before === next;
    if ($('panel').open) $('panel').close();
    if (wanted) {
      if (same) swap(old, wanted, origin, wanted.parentElement); else panes.forEach((p) => { p.hidden = p !== wanted; });
      shown.set(next, wanted); links.forEach((a) => (a.dataset.pane === wanted.dataset.paneOf ? a.setAttribute('aria-current', 'true') : a.removeAttribute('aria-current')));
      const title = links.find((a) => a.dataset.pane === wanted.dataset.paneOf)?.dataset.heading; if (title) next.querySelector('h2').textContent = title;
    }
    if (!before) views.forEach((v) => { v.hidden = v !== next; }); // opened at a direct address
    if (!same) { view = next; swap(before, next, origin, $('views')); }
    once(PREPARE, next.dataset.view); if (wanted) once(PREPARE, wanted.dataset.paneOf);
    tabs.forEach((a) => (a.dataset.tab === next.dataset.view ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current')));
    origin = null;
    if (!first && !same) next.querySelector('h1, h2').focus({ preventScroll: true });
  }
  document.addEventListener('click', (e) => { const a = e.target.closest?.('a[href^="#"]'); if (a) { const r = a.getBoundingClientRect(); origin = { x: r.left + r.width / 2, y: r.top + r.height / 2 }; } });
  addEventListener('hashchange', () => route(false));
  addEventListener('keydown', (e) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!step || e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || $('panel').open || e.target.closest?.('a, button, input, select, textarea, canvas, svg, pre, [role=group][tabindex]')) return;
    tabs[names.indexOf(view.dataset.view) + step]?.click();
  });

  // ---------- the panel with everything else ----------
  const panel = $('panel');
  function open(name, from) {
    const key = name === 'findings' ? `findings/${shown.get(view).dataset.paneOf}` : name, part = panel.querySelector(`[data-more="${key}"]`);
    panel.querySelectorAll('[data-more]').forEach((p) => { p.hidden = p !== part; });
    $('panel-title').textContent = part.dataset.title;
    once(DETAILS, key);
    panel.showModal(); $('panel-body').scrollTop = 0;
    panel.onclose = () => { panel.onclose = null; if (from.offsetParent) from.focus({ preventScroll: true }); };
  }
  document.querySelectorAll('[data-open]').forEach((b) => b.addEventListener('click', () => open(b.dataset.open, b)));
  $('panel-close').addEventListener('click', () => panel.close());
  panel.addEventListener('click', (e) => { if (e.target === panel) panel.close(); });

  document.querySelectorAll('[data-n]').forEach((el) => { el.textContent = FORMATS[el.dataset.f](at(el.dataset.n)); });
  $('sql').textContent = D.sql.kept;
  route(true);
  document.documentElement.classList.add('ready');
})();
