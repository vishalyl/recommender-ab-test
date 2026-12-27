// Listener groups: every dot starts in its group and flows to the group it was in during the next 60 days. Numbers come from data.js.
(() => {
  const { stage, el, still, clamp, smooth, mix } = window.Lab;
  const COLOUR = ['#ffa03f', '#fff1dc', '#4fdcf0'], PER = 10;
  const pct = (v, d = 0) => `${(v * 100).toLocaleString('en-GB', { minimumFractionDigits: d, maximumFractionDigits: d })}%`;

  function mount(host, S) {
    const canvas = el('canvas', { role: 'img', 'aria-label': `Dots flow from three groups on the left to three groups on the right. ${S.names.map((n, i) => `${pct(S.moves[i][i])} of ${n.toLowerCase()} stay`).join(', ')}.` });
    const n = S.names.length, total = S.listeners / PER, cells = S.moves.map((row, i) => row.map((v) => Math.round(v * S.size[i] * total))), dots = [];
    let chosen = null, clock = 0, s = null;
    // The dots of one group leave in a mixed order, so the streams run side by side.
    const next = window.Sim.random(7);
    cells.forEach((row, from) => row.forEach((many, to) => { for (let k = 0; k < many; k++) dots.push({ from, to, wait: next(), sway: next() - 0.5 }); }));
    const left = S.names.map((_, g) => dots.filter((d) => d.from === g).sort((a, b) => a.to - b.to)), right = S.names.map((_, g) => dots.filter((d) => d.to === g).sort((a, b) => a.from - b.from));
    left.forEach((list) => list.forEach((d, i) => { d.i = i; })); right.forEach((list) => list.forEach((d, i) => { d.j = i; }));
    let geo = null;
    function layout(w, h) {
      const small = w < 560, name = small ? 0 : 172, end = small ? 54 : 124, top = small ? 42 : 34, gap = small ? 30 : 34, cols = small ? 7 : 12;
      const lines = Math.max(...[left, right].map((side) => side.reduce((sum, g) => sum + Math.ceil(g.length / cols), 0))), pitch = Math.min((h - top - 8 - gap * (n - 1)) / lines, small ? 9 : 18);
      const place = (side) => { let y = top; return side.map((g) => { const rows = Math.ceil(g.length / cols), at = { y, h: rows * pitch }; y += rows * pitch + gap; return at; }); };
      geo = { small, cols, pitch, x0: name, x1: w - end - cols * pitch, L: place(left), R: place(right), end };
    }
    const scene = {
      enter() { if (!clock) { clock = still.matches ? 9 : 0.001; s.wake(); } },
      step(dt, size) { layout(size.w, size.h); if (clock && clock < 9) { clock += dt; if (clock > 4.2) clock = 9; return clock < 9; } return false; },
      draw(c, size) {
        const { small, cols, pitch, x0, x1, L, R } = geo, r = Math.max(1.3, pitch * 0.36), wide = cols * pitch;
        c.lineCap = 'butt';
        dots.forEach((d) => {
          const ax = x0 + (d.i % cols + 0.5) * pitch, ay = L[d.from].y + (Math.floor(d.i / cols) + 0.5) * pitch, bx = x1 + (d.j % cols + 0.5) * pitch, by = R[d.to].y + (Math.floor(d.j / cols) + 0.5) * pitch;
          const t = smooth((clock - d.wait * 2.2) / 1.9), lit = chosen === null || chosen === d.from;
          c.globalAlpha = lit ? 1 : 0.13; c.strokeStyle = c.fillStyle = COLOUR[d.from];
          if (t > 0) { // the trail stays as a thin line
            const reach = clamp(t); c.globalAlpha = (lit ? (d.from === d.to ? 0.16 : 0.3) : 0.02); c.lineWidth = 1; c.beginPath(); c.moveTo(ax, ay);
            for (let k = 1; k <= 14; k++) { const u = k / 14 * reach; c.lineTo(mix(ax, bx, u), mix(ay, by, smooth(u))); } c.stroke();
            c.globalAlpha = lit ? 0.35 : 0.1; c.beginPath(); c.arc(ax, ay, r * 0.55, 0, 7); c.fill(); c.globalAlpha = lit ? 1 : 0.13;
          }
          c.beginPath(); c.arc(mix(ax, bx, t), mix(ay, by, smooth(t)) + d.sway * 26 * Math.sin(Math.PI * t), r, 0, 7); c.fill();
        });
        c.globalAlpha = 1; c.textBaseline = 'middle'; c.fillStyle = '#d3b3ab'; c.font = `${small ? 14 : 16}px system-ui, sans-serif`;
        c.textAlign = 'left'; c.fillText('First 60 days', x0, 8); c.textAlign = 'right'; c.fillText('Next 60 days', x1 + wide, 8);
        S.names.forEach((name, g) => {
          c.fillStyle = COLOUR[g]; c.textAlign = 'left';
          if (small) { c.font = '600 14px system-ui, sans-serif'; c.lineWidth = 5; c.strokeStyle = '#12070b'; c.lineJoin = 'round'; c.strokeText(name, x0, L[g].y - 11); c.fillText(name, x0, L[g].y - 11); } else { c.font = '650 18px system-ui, sans-serif'; c.fillText(name, 0, L[g].y + L[g].h / 2); }
          if (clock > 3.4 || still.matches) { c.font = `760 ${small ? 18 : 32}px Bricolage, system-ui, sans-serif`; c.fillText(pct(S.moves[chosen ?? g][g]), x1 + wide + (small ? 6 : 16), R[g].y + R[g].h / 2 - (small ? 0 : 8)); if (!small) { c.font = `${small ? 14 : 16}px system-ui, sans-serif`; c.fillStyle = '#d3b3ab'; c.fillText(chosen === null || chosen === g ? 'stayed' : 'moved here', x1 + wide + 16, R[g].y + R[g].h / 2 + 18); } }
        });
      },
    };
    s = stage(canvas, scene);
    const about = el('p', { class: 'about', role: 'status' }), picks = S.names.map((name, g) => el('button', { type: 'button', 'aria-pressed': 'false', style: `--c:${COLOUR[g]}`, onclick: () => { chosen = chosen === g ? null : g; tell(); s.wake(); } }, name));
    function tell() {
      picks.forEach((b, g) => b.setAttribute('aria-pressed', String(chosen === g)));
      if (chosen === null) { about.textContent = 'Pick a group to follow it.'; return; }
      const p = S.profile[chosen]; about.replaceChildren(el('b', {}, pct(S.size[chosen])), ' of listeners. ', el('b', {}, String(p.active_days)), ' active days in 60. ', el('b', {}, pct(p.organic_share)), ' self-chosen plays, ', el('b', {}, pct(p.first_play_share)), ' new songs.');
    }
    tell();
    const k = S.kept_segment, fake = S.kept_without_groups_exploratory;
    host.append(el('div', { class: 'fit' }, canvas),
      el('div', { class: 'beside' }, el('h3', {}, 'Unproven: the groups overlap'),
        el('div', { class: 'pair' }, el('p', {}, el('b', {}, pct(k.value)), el('span', {}, 'kept their group', el('br'), `95% interval ${pct(k.lo)} to ${pct(k.hi)}`)), el('p', { class: 'fake' }, el('b', {}, pct(fake.value)), el('span', {}, 'would in made-up data with no real groups'))),
        el('div', { class: 'picks', role: 'group', 'aria-label': 'Follow one group' }, ...picks), about));
  }
  window.Groups = { mount };
})();
