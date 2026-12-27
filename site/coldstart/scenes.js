// The two scenes made of light: the record of guesses and the crowd for a test. Hand-written WebGL, with a still 2D picture as the fallback.
(() => {
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  const BG = [0.071, 0.027, 0.043], TAU = Math.PI * 2;
  const mix = (a, b, t) => a + (b - a) * t, clamp = (v, lo = 0, hi = 1) => Math.max(lo, Math.min(hi, v)), smooth = (t) => { t = clamp(t); return t * t * (3 - 2 * t); };

  // One projection for both scenes: x right, y up, z towards the viewer, seen from above at a fixed angle.
  const PROJECT = `
    uniform vec2 uRes, uCentre, uTilt; uniform float uFocal, uTurn;
    const float D = 3.4;
    vec3 view(vec3 p) {
      float c = cos(uTurn), s = sin(uTurn);
      p = vec3(p.x * c - p.z * s, p.y, p.x * s + p.z * c);
      return vec3(p.x, p.y * uTilt.y - p.z * uTilt.x, D - p.y * uTilt.x - p.z * uTilt.y);
    }
    vec2 pixel(vec3 v) { return uCentre + vec2(v.x, -v.y) * uFocal / v.z; }
    vec4 clip(vec2 px) { return vec4(px.x / uRes.x * 2.0 - 1.0, 1.0 - px.y / uRes.y * 2.0, 0.0, 1.0); }`;
  const project = (cam, x, y, z) => {
    const c = Math.cos(cam.turn), s = Math.sin(cam.turn), X = x * c - z * s, Z = x * s + z * c, [a, b] = cam.tilt, k = cam.focal / (3.4 - y * a - Z * b);
    return [cam.centre[0] + X * k, cam.centre[1] - (y * b - Z * a) * k];
  };
  const DOT = `precision mediump float; varying vec4 vColour; varying float vHalo;
    void main() { float d = length(gl_PointCoord - 0.5) * 2.0; if (d > 1.0) discard;
      float core = smoothstep(vHalo, vHalo * 0.45, d), glow = (1.0 - d) * (1.0 - d) * 0.42 * step(vHalo, 0.7);
      gl_FragColor = vec4(vColour.rgb * vColour.a * (core + glow), 1.0); }`;

  /** Canvas, size, visibility and one shared rule: draw only while visible and only while something moves. */
  function stage(canvas, scene) {
    const options = { alpha: false, antialias: false, depth: false, powerPreference: 'high-performance' };
    let gl = canvas.getContext('webgl', options), flat = gl ? null : canvas.getContext('2d'), seen = false, waiting = false, last = 0;
    const s = { w: 0, h: 0, dpr: 1, canvas };
    const program = (vertex, fragment) => {
      const p = gl.createProgram();
      for (const [type, text] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]]) {
        const shader = gl.createShader(type); gl.shaderSource(shader, text); gl.compileShader(shader);
        if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS) && !gl.isContextLost()) throw new Error(gl.getShaderInfoLog(shader));
        gl.attachShader(p, shader);
      }
      gl.linkProgram(p);
      const at = {};
      return { use: () => gl.useProgram(p), set: (name, ...v) => { at[name] ??= gl.getUniformLocation(p, name); gl[`uniform${v.length}f`](at[name], ...v); },
        feed: (buffer, layout) => { gl.bindBuffer(gl.ARRAY_BUFFER, buffer); const step = layout.reduce((n, [, size]) => n + size, 0) * 4; let from = 0;
          for (const [name, size] of layout) { const i = gl.getAttribLocation(p, name); if (i >= 0) { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, size, gl.FLOAT, false, step, from); } from += size * 4; } } };
    };
    const buffer = (data) => { const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW); return b; };
    const start = () => { gl.disable(gl.DEPTH_TEST); gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE); scene.load(gl, program, buffer); };
    const frame = (now) => {
      waiting = false;
      if (!s.w || document.hidden || !seen) { last = 0; return; }
      const moving = scene.step(last ? Math.min(0.05, (now - last) / 1000) : 0.016, s);
      last = now;
      if (gl && !gl.isContextLost()) { gl.viewport(0, 0, canvas.width, canvas.height); gl.clearColor(...BG, 1); gl.clear(gl.COLOR_BUFFER_BIT); scene.draw(gl, s); }
      else if (flat) { flat.setTransform(s.dpr, 0, 0, s.dpr, 0, 0); flat.fillStyle = `rgb(${BG.map((c) => Math.round(c * 255))})`; flat.fillRect(0, 0, s.w, s.h); scene.paint(flat, s); }
      if (moving) wake(); else last = 0;
    };
    const wake = () => { if (!waiting && seen) { waiting = true; requestAnimationFrame(frame); } };
    if (gl) start(); else canvas.dataset.flat = '';
    canvas.addEventListener('webglcontextlost', (e) => e.preventDefault());
    canvas.addEventListener('webglcontextrestored', () => { start(); wake(); });
    new ResizeObserver(() => {
      s.dpr = Math.min(2, devicePixelRatio || 1); s.w = canvas.clientWidth; s.h = canvas.clientHeight;
      canvas.width = Math.round(s.w * s.dpr); canvas.height = Math.round(s.h * s.dpr); wake();
    }).observe(canvas);
    new IntersectionObserver((e) => { seen = e[e.length - 1].isIntersecting; if (seen) { wake(); } }, { threshold: 0.02 }).observe(canvas);
    document.addEventListener('visibilitychange', wake);
    s.wake = wake; s.flat = !gl;
    return s;
  }
  const camera = (p, cam, s) => { p.set('uRes', s.w, s.h); p.set('uCentre', ...cam.centre); p.set('uTilt', ...cam.tilt); p.set('uFocal', cam.focal); p.set('uTurn', cam.turn); };

  // ---------- the record: one point per guess ----------
  // Stages: 0 all guesses, 1 the correct ones light up, 2 those already known turn amber, 3 the discoveries rise.
  const HOLE = 0.36, HEIGHT = 0.3;
  function record(canvas, { lights, onStage }) {
    const next = window.Sim.random(20261226), seats = [], grooves = 58;
    const radii = Array.from({ length: grooves }, (_, i) => mix(HOLE, 1, (i + 0.5) / grooves)), whole = radii.reduce((a, b) => a + b, 0);
    let used = 0, reach = 0;
    radii.forEach((r) => { reach += r; const n = Math.round((reach / whole) * lights.guesses) - used; used += n; const turn = next(); for (let k = 0; k < n; k++) seats.push([r, ((k + turn) / n) * TAU]); });
    // Which seats are lit is drawn at random: the data say how many, not where. Discoveries stand in the outer grooves so that they do not hide the label.
    const order = seats.map((_, i) => i);
    for (let i = order.length - 1; i > 0; i--) { const j = Math.floor(next() * (i + 1)); [order[i], order[j]] = [order[j], order[i]]; }
    const kind = new Uint8Array(seats.length);
    let found = 0, known = 0;
    for (const i of order) if (found < lights.found && seats[i][0] > 0.62) { kind[i] = 2; found++; }
    for (const i of order) if (known < lights.known && !kind[i]) { kind[i] = 1; known++; }
    const data = new Float32Array(seats.length * 5), stems = [];
    seats.forEach(([r, a], i) => { const x = Math.cos(a) * r, z = Math.sin(a) * r, seed = next(); data.set([x, z, kind[i], a / TAU, seed], i * 5);
      if (kind[i] === 2) for (const [side, end] of [[-1, 0], [1, 0], [-1, 1], [-1, 1], [1, 0], [1, 1]]) stems.push(x, z, side, end, seed); });

    const cam = { centre: [0, 0], tilt: [0, 1], focal: 1, turn: 0 };
    const TIMES = [0.9, 2.4, 1.3, 1.8], HOLD = [0.3, 0.6, 0.9, 0];
    let clock = 0, at = 0, until = 3, playing = !still.matches, spin = !still.matches, drag = 0, dots, lines, dotBuffer, stemBuffer, spinSpeed = 0, sizeKey = '';
    const progress = [0, 0, 0, 0];
    const finish = (stage) => { progress.forEach((_, i) => { progress[i] = i <= stage ? 1 : 0; }); at = stage; clock = 0; };
    if (still.matches) finish(3);
    const scene = {
      load(gl, program, buffer) {
        dots = program(`attribute vec2 aSeat; attribute vec3 aWhat; uniform vec4 uP; uniform float uPitch, uDpr, uTime; varying vec4 vColour; varying float vHalo; ${PROJECT}
          void main() {
            float r = length(aSeat), kind = aWhat.x, seed = aWhat.z;
            float here = smoothstep(0.0, 0.16, uP.x * 1.16 - (r - ${HOLE}) / ${1 - HOLE} );
            float needle = uP.y * 1.1 - aWhat.y, lit = step(0.5, kind) * smoothstep(0.0, 0.012, needle), fresh = lit * exp(-max(needle, 0.0) * 14.0) * step(uP.y, 0.999);
            float sweep = smoothstep(0.05, 0.0, abs(needle)) * step(0.001, uP.y) * step(uP.y, 0.999);
            float known = step(0.5, kind) * step(kind, 1.5) * smoothstep(0.0, 1.0, uP.z * 1.6 - seed * 0.6), found = step(1.5, kind) * smoothstep(0.0, 1.0, uP.w * 1.7 - seed * 0.7);
            vec3 v = view(vec3(aSeat.x, lit * 0.012 + found * ${HEIGHT}, aSeat.y));
            gl_Position = clip(pixel(v));
            // Light falls across the grooves in two bands, as on a real record, and the near edge is brighter.
            vec2 seen = normalize(vec2(v.x, v.z - 3.4)); float shine = pow(abs(dot(seen, normalize(vec2(0.8, 0.6)))), 10.0);
            float near = 3.4 / v.z, flick = 0.86 + 0.14 * sin(uTime * (0.7 + seed * 1.6) + seed * 40.0);
            vec3 colour = mix(vec3(0.62, 0.25, 0.29) * (1.0 + sweep * 2.2), vec3(1.0, 0.93, 0.84), lit);
            colour = mix(colour, vec3(1.0, 0.62, 0.24) * (0.72 + 0.4 * seed), known); colour = mix(colour, vec3(0.30, 0.93, 1.0), found);
            float dim = mix(1.0, 0.72, uP.w * known);
            float size = mix(uPitch * 0.36, uPitch * 1.75 + 1.6 + fresh * 5.0, lit) + found * (uPitch * 2.6 + 9.0);
            vHalo = mix(0.98, mix(0.36, 0.30, found), lit);
            vColour = vec4(colour, here * (mix(0.5, 0.80 * flick * dim + fresh, lit) * (0.72 + 0.95 * shine) * (0.55 + 0.5 * near * near)) + found * 0.45);
            gl_PointSize = max(1.0, size * near * uDpr);
          }`, DOT);
        lines = program(`attribute vec2 aSeat; attribute vec3 aEnd; uniform vec4 uP; uniform float uWidth; varying vec2 vAt; ${PROJECT}
          void main() { float up = smoothstep(0.0, 1.0, uP.w * 1.7 - aEnd.z * 0.7); vec3 v = view(vec3(aSeat.x, aEnd.y * up * ${HEIGHT}, aSeat.y));
            vAt = vec2(aEnd.x, aEnd.y) ; gl_Position = clip(pixel(v) + vec2(aEnd.x * uWidth * 3.4 / v.z, 0.0)); }`,
        'precision mediump float; varying vec2 vAt; void main() { float a = (1.0 - vAt.x * vAt.x) * (0.10 + 0.75 * vAt.y * vAt.y); gl_FragColor = vec4(vec3(0.25, 0.85, 1.0) * a, 1.0); }');
        dotBuffer = buffer(data); stemBuffer = buffer(new Float32Array(stems));
      },
      step(dt, s) {
        const wide = s.w > 940, radius = wide ? Math.min(s.w * 0.31, s.h * 0.485) : Math.min(s.w * 0.485, s.h * 0.56), lean = wide ? 0.79 : 0.98;
        cam.tilt = [Math.sin(lean), Math.cos(lean)];
        cam.focal = radius * 3.4 * 0.9; cam.centre = wide ? [s.w - radius * 1.1 - Math.max(12, (s.w - 1900) / 2), s.h * 0.425] : [s.w / 2, s.h * 0.49];
        const key = `${s.w}x${s.h}`;
        if (key !== sizeKey) { sizeKey = key; const [x, y] = project(cam, 0, 0, 0), k = cam.focal / 3.4; canvas.parentElement.style.cssText = `--label-x:${x}px;--label-y:${y}px;--label-w:${k * HOLE * 1.7}px`; }
        if (playing) {
          clock += dt; progress[at] = clamp(clock / TIMES[at]);
          onStage(at, smooth(progress[at]), true);
          if (at < until ? clock > TIMES[at] + HOLD[at] : clock > TIMES[at]) { if (at < until) { at++; clock = 0; } else { playing = false; onStage(at, 1, false); } }
        }
        spinSpeed += ((spin ? 0.035 : 0) - spinSpeed) * Math.min(1, dt * 4);
        cam.turn -= spinSpeed * dt - drag; drag *= Math.exp(-dt * 6);
        this.time = (this.time ?? 0) + (spin ? dt : 0);
        return playing || spin || Math.abs(drag) > 1e-4 || spinSpeed > 1e-3;
      },
      draw(gl, s) {
        const p = progress.map(smooth), pitch = cam.focal / 3.4 * (1 - HOLE) / grooves;
        lines.use(); camera(lines, cam, s); lines.set('uP', ...p); lines.set('uWidth', Math.max(0.8, pitch * 0.24)); lines.feed(stemBuffer, [['aSeat', 2], ['aEnd', 3]]); gl.drawArrays(gl.TRIANGLES, 0, stems.length / 5);
        dots.use(); camera(dots, cam, s); dots.set('uP', ...p); dots.set('uPitch', pitch); dots.set('uDpr', s.dpr); dots.set('uTime', this.time); dots.feed(dotBuffer, [['aSeat', 2], ['aWhat', 3]]); gl.drawArrays(gl.POINTS, 0, seats.length);
      },
      paint(c, s) {
        spin = playing = false;
        const pitch = Math.max(1, cam.focal / 3.4 * (1 - HOLE) / grooves * 0.36), size = [pitch, pitch * 1.6, pitch * 2.6];
        [0, 1, 2].forEach((k) => {
          c.fillStyle = k && !progress[1] ? '#6b2f38' : k === 2 && progress[3] ? '#5ef0ff' : k && progress[2] ? '#f0a04e' : k ? '#ffeeda' : '#5a262f';
          kind.forEach((v, i) => { if (v !== k) return; const lift = k === 2 && progress[3] ? HEIGHT : 0, [x, y] = project(cam, data[i * 5], lift, data[i * 5 + 1]);
            if (lift) { const [bx, by] = project(cam, data[i * 5], 0, data[i * 5 + 1]); c.globalAlpha = 0.45; c.fillRect(bx, y, 1, by - y); c.globalAlpha = 1; }
            c.fillRect(x - size[k] / 2, y - size[k] / 2, size[k], size[k]); });
        });
      },
    };
    const s = stage(canvas, scene);
    if (s.flat) { finish(3); spin = playing = false; }
    onStage(at, progress[at], playing);
    const turnBy = (v) => { drag += v; if (still.matches || s.flat) { cam.turn += v * 8; drag = 0; } s.wake(); };
    let from = null;
    canvas.addEventListener('pointerdown', (e) => { from = e.clientX; canvas.setPointerCapture(e.pointerId); });
    canvas.addEventListener('pointermove', (e) => { if (from === null) return; turnBy(-(e.clientX - from) / s.w * 0.55); from = e.clientX; });
    ['pointerup', 'pointercancel'].forEach((n) => canvas.addEventListener(n, () => { from = null; }));
    canvas.addEventListener('keydown', (e) => { const d = { ArrowLeft: 0.02, ArrowRight: -0.02 }[e.key]; if (d) { e.preventDefault(); turnBy(d); } });
    return {
      go(stage) { if (still.matches || s.flat) { finish(stage); onStage(stage, 1, false); } else { finish(stage - 1); at = until = stage; playing = true; } s.wake(); },
      replay() { if (still.matches || s.flat) { finish(3); onStage(3, 1, false); } else { finish(-1); at = 0; until = 3; playing = true; } s.wake(); },
      spin(on) { spin = on && !s.flat; s.wake(); },
      get spinning() { return spin; }, flat: s.flat,
    };
  }

  // ---------- the crowd: one point per ten listeners ----------
  function crowd(canvas, { per, log, onMove }) {
    const MOST = 110000, small = Math.round(log / per), points = [];
    // Rings one step apart with seats one step apart: every point has the same floor space, so area can be compared.
    for (let k = 1, n = 0; n < MOST; k++) { const r = k - 0.5, m = Math.round(Math.PI * r); for (let j = 0; j < m && n < MOST; j++, n++) { const a = ((j + 0.5) / m) * Math.PI; points.push([Math.sin(a) * r, Math.cos(a) * r, n]); } }
    const data = new Float32Array((points.length * 2 + small) * 4);
    let at = 0;
    for (const [x, z, n] of points) { data.set([-x, z, 0, n], at); data.set([x, z, 1, n], at + 4); at += 8; }
    for (let k = 1, n = 0; n < small; k++) { const r = k - 0.5, m = Math.min(small - n, Math.round(TAU * r)); for (let j = 0; j < m; j++, n++, at += 4) data.set([Math.cos((j / m) * TAU) * r, Math.sin((j / m) * TAU) * r, 2, n], at); }
    const cam = { centre: [0, 0], tilt: [0, 1], focal: 1, turn: 0 };
    const now = { count: Math.log(12), pool: Math.log(12), split: 0 }, goal = { count: 5, pool: 5, split: 1 };
    let program, buffer, view = {};
    const scene = {
      load(gl, make, store) {
        program = make(`attribute vec4 aSeat; uniform float uCount, uPool, uUnit, uGap, uDpr, uPixel; uniform vec2 uMiddle, uLog; varying vec4 vColour; varying float vHalo; ${PROJECT}
          void main() {
            float isLog = step(1.5, aSeat.z), side = aSeat.z * 2.0 - 1.0, edge = 1.0 + uCount * 0.02;
            // Seats closer than about three pixels would show false rings, so they are shaken a little.
            vec2 shake = (fract(sin(vec2(dot(aSeat.xy, vec2(12.9, 78.2)), dot(aSeat.xy, vec2(39.3, 11.1)))) * 437.5) - 0.5) * (1.0 - smoothstep(2.0, 4.5, uPixel));
            vec2 spot = aSeat.xy + shake * 1.1 + mix(vec2(side * uGap, 0.0), uLog, isLog) - uMiddle;
            float here = max(isLog, smoothstep(0.0, edge, uCount - aSeat.w)), rim = (1.0 - isLog) * smoothstep(edge * 3.0, 0.0, uCount - aSeat.w);
            float missing = (1.0 - isLog) * step(uPool, aSeat.w);
            vec3 v = view(vec3(spot.x, 0.0, spot.y) * uUnit); gl_Position = clip(pixel(v));
            vec3 colour = mix(mix(vec3(1.0, 0.60, 0.22), vec3(0.24, 0.88, 1.0), aSeat.z), vec3(1.0, 0.95, 0.88), isLog);
            colour = mix(colour, vec3(0.62, 0.20, 0.24), missing);
            float step_ = uPixel * 3.4 / v.z;
            vHalo = mix(0.46, 0.99, missing);
            vColour = vec4(colour, here * mix(1.0, 0.72, missing) * mix(1.25, 1.0, smoothstep(1.5, 5.0, step_)) * (0.84 + rim * 0.5 * (1.0 - missing)));
            gl_PointSize = here < 0.01 ? 0.0 : clamp(step_ * mix(1.5, 0.62, missing), mix(2.0, 1.0, missing), 26.0) * uDpr;
          }`, DOT);
        buffer = store(data);
      },
      step(dt, s) {
        const rate = still.matches || s.flat ? 1 : 1 - Math.exp(-dt * 3.6);
        let moving = false;
        for (const k of ['count', 'pool', 'split']) { const d = goal[k] - now[k]; now[k] += d * (k === 'split' && !still.matches && !s.flat ? rate * 0.6 : rate); if (Math.abs(d) > 0.0015) moving = true; else now[k] = goal[k]; }
        const count = Math.exp(now.count), R = Math.sqrt((2 * count) / Math.PI), r = Math.sqrt(small / Math.PI), gap = (0.045 * R + 0.6) * now.split, tall = s.w < 700, lean = tall ? 0.86 : 1.06;
        cam.tilt = [Math.sin(lean), Math.cos(lean)];
        // The log's crowd stands beside the test's crowd, or in front of it on a narrow screen.
        const place = tall ? [0, R * 1.05 + r * 1.5] : [-(R + gap + r + 0.07 * R + 1) * 0.79, (R + r) * 0.68];
        const box = tall ? [-Math.max(R + gap, r), Math.max(R + gap, r), -R, place[1] + r] : [Math.min(place[0] - r, -R - gap), R + gap, -Math.max(R, r), Math.max(R, place[1] + r)];
        const room = tall ? s.h - 62 : s.h; // the words under the log's crowd need a place on a phone
        const unit = 2 / Math.max((box[1] - box[0]), (box[3] - box[2]) * (s.w / room) * cam.tilt[0] * (tall ? 1.02 : 1.12));
        cam.focal = s.w * 0.5 * 3.4 * (tall ? 0.86 : 0.88); cam.centre = [s.w / 2, tall ? room * 0.5 + 6 : s.h * 0.52];
        view = { count, pool: Math.exp(now.pool), gap, unit, middle: [(box[0] + box[1]) / 2, (box[2] + box[3]) / 2], place };
        const spot = (x, z) => project(cam, (x - view.middle[0]) * unit, 0, (z - view.middle[1]) * unit);
        onMove({ tall, log: spot(place[0], place[1] + (tall ? r : -r)), old: spot(-gap - R * 0.74, -R * 0.74), fresh: spot(gap + R * 0.74, -R * 0.74), width: s.w });
        return moving;
      },
      draw(gl, s) {
        program.use(); camera(program, cam, s); program.set('uCount', view.count); program.set('uPool', view.pool); program.set('uUnit', view.unit); program.set('uGap', view.gap);
        program.set('uDpr', s.dpr); program.set('uPixel', cam.focal / 3.4 * view.unit); program.set('uMiddle', ...view.middle); program.set('uLog', ...view.place);
        program.feed(buffer, [['aSeat', 4]]);
        const first = Math.min(points.length, Math.ceil(view.count)) * 2;
        gl.drawArrays(gl.POINTS, 0, first); gl.drawArrays(gl.POINTS, points.length * 2, small);
      },
      paint(c) {
        const size = Math.max(0.8, cam.focal / 3.4 * view.unit * 0.6);
        for (let i = 0; i < data.length; i += 4) { const [x, z, g, n] = data.subarray(i, i + 4); if (g < 2 && n >= view.count) continue;
          const fx = (g === 2 ? x + view.place[0] : x + (g * 2 - 1) * view.gap) - view.middle[0], fz = (g === 2 ? z + view.place[1] : z) - view.middle[1], [px, py] = project(cam, fx * view.unit, 0, fz * view.unit);
          c.fillStyle = g === 2 ? '#fff2e0' : n >= view.pool ? '#8a3a44' : g ? '#4fdcf0' : '#f0a04e'; c.fillRect(px - size / 2, py - size / 2, size, size); }
      },
    };
    const s = stage(canvas, scene);
    return { show({ need, pool }) { goal.count = Math.log(need / 2 / per); goal.pool = Math.log(Math.min(MOST, pool / 2 / per)); if (still.matches) Object.assign(now, goal); s.wake(); } };
  }
  window.Scenes = { record, crowd, still, clamp, smooth, mix };
})();
