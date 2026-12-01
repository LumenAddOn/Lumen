/* Boot intro (first home screen after Anki starts), about two seconds long.
   No particles and no swap: the assistant on screen is your real assistant from the
   first frame, building itself (its globe assembling, its ring drawing round,
   its knot tying, its petals unfolding…) or arriving physically (falling,
   swimming up, sprouting). Window-scale effects are crisp vector strokes and
   gradients at the screen's full resolution. Everything moves on springs, and
   the assistant glides home at the speed it was already moving.
   Any click or key finishes it instantly. */
(function () {
  if (window.lumenIntro) return;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const TAU = Math.PI * 2;
  const CSS = `
  /* the backdrop (.lumen-ibd, intro.py): the same layers the top and bottom bars draw over their slice of the window,
     on the same clock, so the window is one scene. With a picture theme: your picture behind it all, first blurred
     and dim, clearing like lifting fog; otherwise a soft glow */
  #lumen-intro { z-index: 9989; cursor: default; user-select: none; pointer-events: auto; }
  #lumen-intro canvas { position: absolute; inset: 0; width: 100%; height: 100%; }
  html.lumen-intro-own body::before { opacity: 0 !important; transition: none !important; }
  /* the Lumen wordmark: letters arrive one by one out of a soft blur, a glowing dot lands, a gleam crosses it */
  #lumen-intro .li-logo { position: absolute; left: 50%; transform: translateX(-50%); white-space: nowrap; pointer-events: none;
    font: 650 var(--li-size, 34px)/1 -apple-system, BlinkMacSystemFont, "SF Pro Display", "Inter", "Segoe UI", system-ui, sans-serif;
    letter-spacing: -0.025em; color: rgba(255,255,255,.95); }
  #lumen-intro .li-logo .ch { display: inline-block; opacity: 0; }
  #lumen-intro .li-logo .dot { display: inline-block; width: .2em; height: .2em; margin-left: .07em; border-radius: 50%; opacity: 0;
    background: var(--l-accent, #0a84ff); box-shadow: 0 0 .25em var(--l-accent, #0a84ff), 0 0 .7em color-mix(in srgb, var(--l-accent, #0a84ff) 60%, transparent); }
  #lumen-intro .li-logo .gleam { position: absolute; inset: 0; color: transparent; letter-spacing: inherit;
    background: linear-gradient(100deg, transparent 38%, rgba(255,255,255,.95) 50%, transparent 62%) no-repeat;
    background-size: 260% 100%; background-position: 140% 0; -webkit-background-clip: text; background-clip: text; }
  html.lumen-intro-hold #lumen-home-app *, html.lumen-intro-hold #lumen-home-app { animation-play-state: paused !important; }
  html.lumen-intro-hold body { overflow: hidden; }
  /* (Focus's frosted picture behind your decks, and its frosted bottom edge: under the show they're never seen, and
     until the frost has been made once they're the picture blurred live, every frame, which can hold the page's frames
     back on a slow machine. They frost in as the show dissolves.) */
  html.lumen-intro-hold::before, html.lumen-intro-hold.lumen-focus body::after { display: none !important; }
  .lumen-pip.li-build .pip-sprout, .lumen-pip.li-build .pip-body, .lumen-pip.li-build .pip-all { animation: none !important; }`;

  // ---------------------------------------------------------------- helpers
  const clamp = (x) => (x < 0 ? 0 : x > 1 ? 1 : x);
  const mix = (a, b, k) => a + (b - a) * k;
  const easeIO = (x) => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2);
  const easeOut = (x) => 1 - Math.pow(1 - x, 3);
  const easeIn = (x) => x * x * x;
  const seg = (t, a, b) => clamp((t - a) / (b - a));
  const rgba = (c, a) => `rgba(${c[0]},${c[1]},${c[2]},${a})`;
  // Apple-style spring: response (s) + damping ratio; fixed sub-steps so it runs at real speed
  function Spring(x, response, damping) {
    const k = Math.pow(TAU / response, 2), c = (4 * Math.PI * damping) / response;
    return {
      x, v: 0, to: x,
      step(dt) { while (dt > 0) { const h = Math.min(dt, 1 / 240); dt -= h; this.v += (-k * (this.x - this.to) - c * this.v) * h; this.x += this.v * h; } return this.x; },
    };
  }
  function rng(seed) { let s = seed >>> 0 || 1; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); }
  const glows = new Map();
  function glow(col) {   // a crisp radial glow, rendered once per colour at high resolution
    const k = col.join(",");
    let g = glows.get(k);
    if (!g) {
      g = document.createElement("canvas"); g.width = g.height = 128;
      const x = g.getContext("2d"), gr = x.createRadialGradient(64, 64, 0, 64, 64, 64);
      gr.addColorStop(0, "rgba(255,255,255,1)"); gr.addColorStop(0.18, rgba(col, 1)); gr.addColorStop(0.5, rgba(col, 0.28)); gr.addColorStop(1, rgba(col, 0));
      x.fillStyle = gr; x.fillRect(0, 0, 128, 128); glows.set(k, g);
    }
    return g;
  }
  function dot(c, x, y, r, col, a) { c.globalAlpha = a; c.drawImage(glow(col), x - r, y - r, r * 2, r * 2); }
  // a tapering, fading trail through points (newest last), one crisp stroke per segment run
  function trail(c, pts, col, width) {
    const n = pts.length;
    for (let i = 1; i < n; i++) {
      const q = i / (n - 1);
      c.globalAlpha = q * q;
      c.strokeStyle = rgba(col, 1); c.lineWidth = Math.max(0.5, width * q);
      c.beginPath(); c.moveTo(pts[i - 1][0], pts[i - 1][1]); c.lineTo(pts[i][0], pts[i][1]); c.stroke();
    }
  }

  const PINK = [255, 79, 216], CYAN = [56, 245, 208], VIOLET = [139, 92, 246], AMBER = [255, 196, 90], LIME = [190, 255, 120];
  // your theme's accent (or your own picture's): the intro draws in the colours your assistant has everywhere else
  let accentRGB = null;
  const ACC = () => {
    if (accentRGB) return accentRGB;
    const v = getComputedStyle(document.documentElement).getPropertyValue("--l-accent").trim();
    let out = [10, 132, 255];
    const m = v.match(/^#([0-9a-f]{3}|[0-9a-f]{6})$/i);
    if (m) { let h = m[1]; if (h.length === 3) h = h.replace(/./g, "$&$&"); out = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)); }
    else { const n = v.match(/\d+(\.\d+)?/g); if (n && n.length >= 3) out = n.slice(0, 3).map((x) => Math.round(+x)); }
    return (accentRGB = out);
  };

  /* ---------------------------------------------------------------- choreographies
     Each one: dur (s), and tick(t, dt, A) called every frame. A gives:
       A.G geometry {W, H, cx, cy, box, R}, A.c (crisp overlay canvas, already cleared),
       A.pose(x, y), A.build(b), A.wob(w), A.fig(css transform for the assistant's figure),
       A.mem (per-run scratch). */
  const CH = {
    // Atlas: a comet spirals in; where it strikes, the globe assembles band by band and its rings sweep round
    nebula: {
      dur: 1.9,
      tick(t, dt, A) {
        const { G, c, mem } = A;
        const b = mem.b || (mem.b = Spring(0, 0.55, 1));
        const hit = 0.85, orbit = (u) => {   // comet path: a tilted ellipse that tightens as it speeds up
          const k = easeIn(clamp(u / hit)), rho = mix(Math.max(G.W, G.H) * 0.62, G.R * 0.9, k), th = -2.2 + 9.5 * Math.pow(clamp(u / hit), 1.6);
          const x = Math.cos(th) * rho, y = Math.sin(th) * rho * 0.42, tl = -0.32;
          return [G.cx + x * Math.cos(tl) - y * Math.sin(tl), G.cy + x * Math.sin(tl) + y * Math.cos(tl)];
        };
        if (t < hit) {
          const pts = []; for (let i = 0; i <= 26; i++) pts.push(orbit(Math.max(0, t - 0.3 + (i / 26) * 0.3)));
          trail(c, pts, [190, 230, 255], 3.2);
          const h = pts[pts.length - 1]; dot(c, h[0], h[1], 26, CYAN, 1); dot(c, h[0], h[1], 9, [255, 255, 255], 1);
        } else {
          b.to = 1;
          const q = seg(t, hit, hit + 0.7);   // the shockwave of the strike
          c.globalAlpha = 0.55 * (1 - q); c.strokeStyle = rgba(CYAN, 1); c.lineWidth = 2 * (1 - q) + 0.6;
          c.beginPath(); c.ellipse(G.cx, G.cy, G.R * (1 + q * 3.2), G.R * (1 + q * 3.2) * 0.42, -0.32, 0, TAU); c.stroke();
          dot(c, G.cx, G.cy, G.R * 1.6 * (1 - q), [220, 245, 255], 0.9 * (1 - q));
        }
        A.build(b.step(dt));
      },
    },

    // Aura: a ring of light wider than the window sweeps itself closed as it contracts onto your assistant
    aura: {
      dur: 1.6,
      tick(t, dt, A) {
        const { G, c, mem } = A;
        const r = mem.r || (mem.r = Spring(Math.hypot(G.W, G.H) * 0.62, 0.62, 0.72));
        const ringR = G.box * 1.36 * 0.27;
        if (t > 0.08) r.to = ringR;
        const rr = r.step(dt), sweep = easeOut(seg(t, 0.05, 0.75)), land = seg(t, 0.78, 1.0);
        const cols = [ACC(), VIOLET, [255, 75, 110], [255, 170, 80], CYAN, ACC()];
        const spin = t * 2.4 - Math.PI / 2;
        let g = rgba(cols[0], 1);
        if (c.createConicGradient) { g = c.createConicGradient(spin, G.cx, G.cy); cols.forEach((col, i) => g.addColorStop(i / (cols.length - 1), rgba(col, 1))); }
        c.lineCap = "round"; c.strokeStyle = g;
        const a0 = -Math.PI / 2, a1 = a0 + Math.max(0.001, sweep) * TAU;
        for (const [lw, al] of [[G.box * 0.11, 0.22], [G.box * 0.045, 1]]) {
          c.globalAlpha = al * (1 - land); c.lineWidth = lw * mix(0.5, 1, clamp(1 - (rr - ringR) / (G.W * 0.6)));
          c.beginPath(); c.arc(G.cx, G.cy, Math.max(1, rr), a0, a1); c.stroke();
        }
        if (t > 0.72) A.build(1);   // the real ring takes over exactly where the light lands
        else A.build(0);
      },
    },

    // Flux: a ribbon of light streams in from the edge and ties itself into the knot
    flux: {
      dur: 1.75,
      tick(t, dt, A) {
        const { G, c } = A;
        const P0 = [-60, G.H * 0.78], P1 = [G.W * 0.25, G.H * 0.95], P2 = [G.cx - G.R * 2.4, G.cy - G.R * 1.8], P3 = [G.cx, G.cy];
        const bez = (u) => { const m = 1 - u; return [m * m * m * P0[0] + 3 * m * m * u * P1[0] + 3 * m * u * u * P2[0] + u * u * u * P3[0], m * m * m * P0[1] + 3 * m * m * u * P1[1] + 3 * m * u * u * P2[1] + u * u * u * P3[1]]; };
        const head = easeIO(seg(t, 0, 0.62)), tail = easeIO(seg(t, 0.12, 0.85));
        if (tail < 1) {
          const pts = []; for (let i = 0; i <= 40; i++) pts.push(bez(mix(tail, head, i / 40)));
          c.lineCap = "round";
          const grd = c.createLinearGradient(P0[0], P0[1], P3[0], P3[1]); grd.addColorStop(0, rgba(PINK, 1)); grd.addColorStop(1, rgba(CYAN, 1));
          c.globalAlpha = 0.25; c.strokeStyle = grd; c.lineWidth = 12; c.beginPath(); pts.forEach((p, i) => (i ? c.lineTo(p[0], p[1]) : c.moveTo(p[0], p[1]))); c.stroke();
          c.globalAlpha = 1; c.lineWidth = 3; c.stroke();
          if (head < 1) { const h = pts[pts.length - 1]; dot(c, h[0], h[1], 18, PINK, 1); }
        }
        A.build(easeIO(seg(t, 0.55, 1.5)));
      },
    },

    // Echo: a hairline draws across the whole window, starts to sing, and folds into your assistant
    pulse: {
      dur: 1.55,
      tick(t, dt, A) {
        const { G, c, mem } = A;
        const half = mem.half || (mem.half = Spring(0, 0.5, 1));
        const open = mem.open || (mem.open = Spring(0, 0.42, 0.6));
        half.to = t < 0.7 ? G.W * 0.55 : G.box * 1.36 * 0.31;
        const hw = half.step(dt), amp = G.R * 0.9 * easeOut(seg(t, 0.3, 0.75)) * (1 - seg(t, 1.05, 1.3));
        const cols = [PINK, CYAN, ACC()];
        c.lineCap = "round";
        for (let L = 0; L < 3; L++) {
          const grd = c.createLinearGradient(G.cx - hw, 0, G.cx + hw, 0);
          grd.addColorStop(0, rgba(cols[L], 0)); grd.addColorStop(0.5, rgba(cols[L], 1)); grd.addColorStop(1, rgba(cols[L], 0));
          c.strokeStyle = grd; c.lineWidth = L ? 1.6 : 2.4; c.globalAlpha = (1 - seg(t, 1.1, 1.35)) * (L ? 0.8 : 1);
          c.beginPath();
          for (let i = 0; i <= 160; i++) {
            const u = i / 160, x = G.cx - hw + u * 2 * hw, env = Math.pow(Math.sin(Math.PI * u), 2);
            const y = G.cy + Math.sin(u * (10 + L * 4) - t * (9 + L * 3) + L * 1.7) * amp * env * (L ? 0.6 : 1);
            i ? c.lineTo(x, y) : c.moveTo(x, y);
          }
          c.stroke();
        }
        if (t > 0.95) open.to = 1;
        A.build(open.step(dt));
      },
    },

    // Nova: three coloured lights orbit wide, spiral together, and the glass sphere inflates where they meet
    orb: {
      dur: 1.6,
      tick(t, dt, A) {
        const { G, c, mem } = A;
        const s = mem.s || (mem.s = Spring(0, 0.45, 0.62));
        const k = easeIn(seg(t, 0, 0.9)), cols = [PINK, CYAN, VIOLET];
        c.globalCompositeOperation = "lighter";
        for (let i = 0; i < 3; i++) {
          const th = (i / 3) * TAU + t * (2 + 7 * k), rho = mix(Math.min(G.W, G.H) * 0.38, 0, k);
          const x = G.cx + Math.cos(th) * rho, y = G.cy + Math.sin(th) * rho * 0.8;
          const pts = []; for (let j = 0; j <= 18; j++) { const tt = t - 0.16 + (j / 18) * 0.16, kk = easeIn(seg(tt, 0, 0.9)), th2 = (i / 3) * TAU + tt * (2 + 7 * kk), r2 = mix(Math.min(G.W, G.H) * 0.38, 0, kk); pts.push([G.cx + Math.cos(th2) * r2, G.cy + Math.sin(th2) * r2 * 0.8]); }
          if (t < 0.95) { trail(c, pts, cols[i], 6); dot(c, x, y, G.R * 0.9, cols[i], 0.9); }
        }
        c.globalCompositeOperation = "source-over";
        if (t > 0.82) s.to = 1;
        A.build(Math.max(0, s.step(dt)));
      },
    },

    // Mercury: beads of liquid chrome roll in from the edges and merge; it swells and wobbles with each one
    mercury: {
      dur: 1.75,
      tick(t, dt, A) {
        const { G, c, mem } = A;
        const s = mem.s || (mem.s = Spring(0, 0.38, 0.5));
        if (!mem.beads) {
          const r = rng(5); mem.beads = [];
          for (let i = 0; i < 6; i++) {
            const a = (i / 6) * TAU + r() * 0.6, far = Math.hypot(G.W, G.H) * 0.6;
            mem.beads.push({ x0: G.cx + Math.cos(a) * far, y0: G.cy + Math.sin(a) * far, bend: (r() - 0.5) * 1.4, at: 0.25 + i * 0.12, done: false });
          }
          mem.wob = 0;
        }
        const br = G.R * 0.36;
        let merged = 0;
        for (const b of mem.beads) {
          const u = easeIn(seg(t, b.at - 0.45, b.at));
          if (u >= 1) { merged++; if (!b.done) { b.done = true; mem.wob = 0.16; } continue; }
          if (u <= 0) continue;
          const dx = G.cx - b.x0, dy = G.cy - b.y0, x = b.x0 + dx * u - dy * b.bend * Math.sin(u * Math.PI) * 0.25, y = b.y0 + dy * u + dx * b.bend * Math.sin(u * Math.PI) * 0.25;
          const g = c.createLinearGradient(x - br, y - br, x + br * 0.6, y + br);
          g.addColorStop(0, "#f7f9ff"); g.addColorStop(0.42, "#a9b3c9"); g.addColorStop(0.55, "#2a2f3d"); g.addColorStop(0.75, rgba(ACC().map((v) => Math.round(v * 0.55 + 255 * 0.45)), 1)); g.addColorStop(1, "#dfe6f5");
          c.globalAlpha = 1; c.fillStyle = g; c.beginPath(); c.arc(x, y, br * mix(1, 0.8, u), 0, TAU); c.fill();
          c.fillStyle = "rgba(255,255,255,.9)"; c.beginPath(); c.ellipse(x - br * 0.35, y - br * 0.4, br * 0.22, br * 0.12, -0.6, 0, TAU); c.fill();
        }
        s.to = merged / 6;
        mem.wob *= Math.exp(-dt * 5);
        A.build(Math.max(0, s.step(dt))); A.wob(mem.wob);
      },
    },

    // Pip: a seed drops, bounces, and Pip springs up out of it; the sprout unfurls last
    pip: {
      dur: 1.8,
      tick(t, dt, A) {
        const { G, c, mem } = A;
        const ground = G.cy + G.box * 0.38;
        // Pip's body and sprout run on the intro's own springs (same clock, interruptible)
        const host = A.host;
        if (!mem.parts && host) {
          mem.parts = { all: host.querySelector(".pip-all"), body: host.querySelector(".pip-body"), sprout: host.querySelector(".pip-sprout") };
          for (const k of ["body", "sprout"]) { const el = mem.parts[k]; if (el) { el.style.transformBox = "fill-box"; el.style.transformOrigin = "50% 100%"; } }
          mem.b = Spring(0, 0.42, 0.5); mem.s = Spring(0, 0.38, 0.45);
        }
        if (mem.parts) {
          const { all, body, sprout } = mem.parts;
          if (t > 0.6) mem.b.to = 1;
          if (t > 0.98) mem.s.to = 1;
          const kb = Math.max(0, mem.b.step(dt)), ks = Math.max(0, mem.s.step(dt));
          if (all) all.style.opacity = t > 0.6 ? "1" : "0";
          // a squashy pop: wider than tall as it lands, then taller, then round
          if (body) body.style.transform = `scale(${(kb * (1 + (1 - Math.min(1, kb)) * 0.25)).toFixed(4)}, ${kb.toFixed(4)})`;
          if (sprout) sprout.style.transform = `scale(${ks.toFixed(4)}) rotate(${((1 - Math.min(1, ks)) * -28).toFixed(2)}deg)`;
        }
        // the seed: falls, bounces once, and bursts into Pip
        const fall = seg(t, 0, 0.42), bounce = seg(t, 0.42, 0.62);
        if (t < 0.64) {
          const y = t < 0.42 ? mix(-30, ground - 9, fall * fall) : ground - 9 - Math.sin(bounce * Math.PI) * G.box * 0.12;
          const g = c.createRadialGradient(G.cx - 3, y - 4, 1, G.cx, y, 12);
          g.addColorStop(0, "#c8ffd9"); g.addColorStop(1, "#3fae6a");
          c.globalAlpha = 1; c.fillStyle = g; c.beginPath(); c.ellipse(G.cx, y, 8, 10, 0, 0, TAU); c.fill();
        }
        for (const [at, k] of [[0.42, 1], [0.62, 1.6]]) {   // little rings on the ground where it lands
          const q = seg(t, at, at + 0.55);
          if (q > 0 && q < 1) { c.globalAlpha = 0.5 * (1 - q); c.strokeStyle = "rgba(123,224,163,1)"; c.lineWidth = 1.4; c.beginPath(); c.ellipse(G.cx, ground, G.box * 0.5 * q * k, G.box * 0.1 * q * k, 0, 0, TAU); c.stroke(); }
        }
      },
    },

    // Drift: your jellyfish swims up from the deep in pulses, bubbles rising past it
    drift: {
      dur: 1.95,
      tick(t, dt, A) {
        const { G, c, mem } = A;
        const p = seg(t, 0, 1.55);
        const strokes = p + 0.045 * Math.sin(p * TAU * 2.5) * (1 - p);   // propulsion: surges, then glides
        const y = mix(G.H + G.box * 0.9, G.cy, easeOut(clamp(strokes)));
        A.pose(G.cx + Math.sin(t * 2.2) * G.box * 0.06 * (1 - p), y);
        if (!mem.bub) { const r = rng(9); mem.bub = []; for (let i = 0; i < 14; i++) mem.bub.push({ x: G.cx + (r() - 0.5) * G.W * 0.5, s: 2 + r() * 5, v: 0.5 + r() * 0.7, d: r() * 0.6 }); }
        c.strokeStyle = "rgba(190,240,255,1)"; c.lineWidth = 1.1;
        for (const b of mem.bub) {
          const q = seg(t, b.d, b.d + 1.4 / b.v); if (q <= 0 || q >= 1) continue;
          c.globalAlpha = 0.55 * Math.sin(q * Math.PI);
          c.beginPath(); c.arc(b.x + Math.sin(q * 9 + b.d * 7) * 8, mix(G.H + 20, G.H * 0.1, q), b.s, 0, TAU); c.stroke();
        }
        // light from the surface: a soft beam, no edges (an ellipse of gradient, stretched tall)
        const bw = G.W * 0.2;
        c.save(); c.translate(G.cx, 0); c.scale(1, (G.H * 1.1) / bw);
        const shaft = c.createRadialGradient(0, 0, 0, 0, 0, bw);
        shaft.addColorStop(0, "rgba(120,220,255,.16)"); shaft.addColorStop(1, "rgba(120,220,255,0)");
        c.globalAlpha = 1 - seg(t, 1.4, 1.9); c.fillStyle = shaft; c.fillRect(-bw, 0, bw * 2, bw); c.restore();
      },
    },

    // Lotus: ripples spread over still water, then the flower opens petal by petal
    lotus: {
      dur: 1.9,
      tick(t, dt, A) {
        const { G, c } = A;
        for (const at of [0, 0.22, 0.44]) {
          const q = easeOut(seg(t, at, at + 1.3));
          if (q <= 0 || q >= 1) continue;
          c.globalAlpha = 0.5 * (1 - q); c.strokeStyle = "rgba(255,214,236,1)"; c.lineWidth = 1.3;
          c.beginPath(); c.ellipse(G.cx, G.cy + G.box * 0.05, G.W * 0.55 * q, G.W * 0.55 * q * 0.3, 0, 0, TAU); c.stroke();
        }
        A.build(seg(t, 0.25, 1.55));
      },
    },

    // Ember: fireflies stream in from all over the window, each lighting up as it joins
    ember: {
      dur: 1.9,
      tick(t, dt, A) {
        const { G, c, mem } = A;
        if (!mem.f) {
          const r = rng(3); mem.f = [];
          for (let i = 0; i < 16; i++) {
            const a = r() * TAU, far = Math.hypot(G.W, G.H) * (0.45 + r() * 0.2);
            mem.f.push({ x0: G.cx + Math.cos(a) * far, y0: G.cy + Math.sin(a) * far * 0.75, cx: G.cx + (r() - 0.5) * G.W * 0.6, cy: G.cy + (r() - 0.5) * G.H * 0.6,
              tx: G.cx + (r() - 0.5) * G.R * 1.1, ty: G.cy + (r() - 0.5) * G.R * 1.1, at: 0.45 + (i / 16) * 1.05, col: i % 3 ? AMBER : LIME });
          }
        }
        let n = 0;
        for (const f of mem.f) {
          const at = (u) => { const m = 1 - u; return [m * m * f.x0 + 2 * m * u * f.cx + u * u * f.tx, m * m * f.y0 + 2 * m * u * f.cy + u * u * f.ty]; };
          const u = easeIO(seg(t, f.at - 0.6, f.at));
          if (u >= 1) { n++; continue; }
          if (u <= 0) continue;
          const pts = []; for (let j = 0; j <= 12; j++) pts.push(at(Math.max(0, easeIO(seg(t - 0.18 + (j / 12) * 0.18, f.at - 0.6, f.at)))));
          trail(c, pts, f.col, 2);
          dot(c, pts[12][0], pts[12][1], 14, f.col, 1);
        }
        A.build(n / 16);
      },
    },

    // Dew: a single drop falls into still water, rings spread across the window, and it settles
    dew: {
      dur: 1.75,
      tick(t, dt, A) {
        const { G, c, mem } = A;
        const hit = 0.48;
        if (t < hit) {
          const u = t / hit;
          A.pose(G.cx, mix(-G.box, G.cy, u * u));
          A.fig(`scale(${mix(0.86, 0.8, u)}, ${mix(1.12, 1.22, u)})`);   // stretched by the fall
        } else {
          const sq = mem.sq || (mem.sq = Object.assign(Spring(1, 0.36, 0.35), { v: -6 }));   // squash on impact, spring back
          const k = sq.step(dt);
          A.pose(G.cx, G.cy);
          A.fig(`scale(${2 - k}, ${k})`);
          if (!mem.w) { mem.w = 0.22; }
          mem.w *= Math.exp(-dt * 3.2); A.wob(mem.w);
          for (const [d, k2] of [[0, 1], [0.14, 1.5], [0.3, 2.1]]) {
            const q = easeOut(seg(t, hit + d, hit + d + 1.1));
            if (q <= 0 || q >= 1) continue;
            c.globalAlpha = 0.6 * (1 - q); c.strokeStyle = "rgba(160,230,255,1)"; c.lineWidth = 1.5;
            c.beginPath(); c.ellipse(G.cx, G.cy + G.box * 0.42, G.box * 0.5 + G.W * 0.34 * q * k2 * 0.5, (G.box * 0.5 + G.W * 0.34 * q * k2 * 0.5) * 0.24, 0, 0, TAU); c.stroke();
          }
        }
      },
    },
  };

  // ---------------------------------------------------------------- the show
  window.lumenIntro = function (o) {
    if (document.getElementById("lumen-intro")) return;
    const cmd = (c) => (window.lumenCmd || ((x) => { if (typeof pycmd === "function") pycmd(x); }))(c);
    const kind = CH[o.avatar] ? o.avatar : "pip", ch = CH[kind];
    const M = Math.max(0.6, Math.min(1.2, o.motion || 1));
    const html = document.documentElement;
    html.classList.add("lumen-intro-hold");
    if (!document.getElementById("lumen-intro-css")) {
      const st = document.createElement("style"); st.id = "lumen-intro-css"; st.textContent = CSS; document.head.appendChild(st);
    }
    const root = document.createElement("div");
    root.id = "lumen-intro";
    // your picture theme's picture, exactly where the home screen will show it (so the hand-off is seamless)
    const PIC = window.LUMEN_BG && window.LUMEN_BG.url ? window.LUMEN_BG : null;
    root.className = "lumen-ibd" + (PIC ? "" : " ibd-plain");
    html.classList.add("lumen-intro-own");   // (the backdrop is the curtain now: the one under it stays out of sight)
    root.innerHTML = `<canvas></canvas><div class="li-logo" aria-label="Lumen">${[..."Lumen"].map((c) => `<span class="ch">${c}</span>`).join("")}<span class="dot"></span><span class="gleam" aria-hidden="true">Lumen</span></div>`;
    document.body.appendChild(root);
    let picLayer = null, picShade = null, picT0 = Date.now(), picDur = 0;
    function placePic() {
      // laid out on the window, like the bars' (intro.py): this view's place in it, and the picture's placement
      // (lumenPlaceBg keeps --lbg-* current as the window settles into its real size at startup)
      const b = window.LUMEN_BG;
      if (b && b.W && window.lumenIntroFrame) lumenIntroFrame(b.W, b.H, b.top || 0, b.left || 0);
      if (!picLayer) return;
      if (window.lumenPlaceBg && document.body) lumenPlaceBg(b.W, b.H, b.top, b.left);
      const rs = document.documentElement.style;
      if (!rs.getPropertyValue("--lbg-url")) {   // (fallback: cover this page)
        const W = innerWidth, H = innerHeight, sc = Math.max(W / PIC.iw, H / PIC.ih);
        rs.setProperty("--lbg-url", `url("${PIC.url}")`); rs.setProperty("--lbg-size", `${PIC.iw * sc}px ${PIC.ih * sc}px`);
        rs.setProperty("--lbg-x", `${(W - PIC.iw * sc) / 2}px`); rs.setProperty("--lbg-y", `${(H - PIC.ih * sc) / 2}px`);
      }
    }
    if (PIC) {
      picLayer = document.createElement("div"); picLayer.className = "lumen-ibd-pic";
      picShade = document.createElement("div"); picShade.className = "lumen-ibd-shade";
      root.prepend(picLayer, picShade);
    }
    placePic();
    // once the show is on screen, the bars take the same backdrop on its clock (intro.py: lumenIntroBars.pic), and
    // the startup shield over the window's views can go
    requestAnimationFrame(() => requestAnimationFrame(() => {
      html.classList.add("lumen-intro-pic");
      cmd(`lumen:intro:pic:${picT0}:${Math.round(picDur)}:${PIC ? 1 : 0}`);
    }));
    const cv = root.querySelector("canvas"), ctx = cv.getContext("2d"), nameEl = root.querySelector(".li-logo");
    const mascot = window.lumenMascot, host = document.querySelector(".lumen-pip");
    const fig = host && host.querySelector(".pip-figure");
    const G = { W: 0, H: 0, cx: 0, cy: 0, box: 0, R: 0 };
    let dpr = 1, px = 0, py = 0, lastPose = null;
    function layout() {
      G.W = innerWidth; G.H = innerHeight; G.cx = G.W / 2; G.cy = G.H * 0.45;
      G.box = Math.round(Math.min(G.W, G.H) * 0.3); G.R = G.box * 0.42;
      dpr = Math.min(2, devicePixelRatio || 1, Math.sqrt(9e6 / Math.max(1, G.W * G.H)));   // full resolution, Retina included
      cv.width = Math.round(G.W * dpr); cv.height = Math.round(G.H * dpr);
      nameEl.style.top = `${G.cy + G.box * 0.66}px`;
      nameEl.style.setProperty("--li-size", `${Math.round(Math.max(26, Math.min(44, G.box * 0.13)))}px`);
    }
    layout();
    const Z = () => G.box / 84;   // the mascot's box is 84px
    // the real assistant, on stage from the very first frame (built to nothing / placed off-screen by its act)
    if (host) { host._build = ["pip", "drift", "dew"].includes(kind) ? undefined : 0; host._wob = 0; host.classList.add("li-build"); }
    if (mascot && mascot.stage) mascot.stage(G.cx, G.cy, Z());
    const A = {
      G, c: ctx, M, host, mem: {},
      pose(x, y) { px = x; py = y; lastPose = [x, y]; if (mascot && mascot.pose) mascot.pose(x, y, Z()); },
      build(b) { if (host) host._build = b; },
      wob(w) { if (host) host._wob = w; },
      fig(tf) { if (fig) fig.style.transform = tf; },
    };
    if (kind === "drift") A.pose(G.cx, G.H + G.box);   // start below the window
    if (kind === "dew") A.pose(G.cx, -G.box);

    let finished = false, revealed = false, vx = 0, vy = 0;
    function settle() {   // the assistant exactly as it lives: fully built, no squash
      if (host) { host._build = undefined; host._wob = 0; host.classList.remove("li-build"); }
      if (fig) fig.style.transform = "";
      if (host) host.querySelectorAll(".pip-all, .pip-body, .pip-sprout").forEach((el) => { el.style.transform = ""; el.style.opacity = ""; });
    }
    // The hand-off runs in order, never all at once:
    //   1. the curtain lifts while your assistant glides to its seat
    //   2. once it has landed, the home cards rise in (each with its own small delay)
    //   3. once they've settled, the greeting starts typing (and the tour, if it's your first time)
    function stopListening() {
      document.removeEventListener("pointerdown", skip, true); document.removeEventListener("keydown", skip, true);
      removeEventListener("resize", onResize);
    }
    function removeCurtain() {
      stopListening();
      root.remove();
      html.classList.remove("lumen-intro-own");
    }
    function announceDone() {
      if (finished) return; finished = true;
      delete window.LUMEN_INTRO;
      settle();
      cmd("lumen:intro:done");
      document.dispatchEvent(new Event("lumen-intro-done"));
    }
    function finish() { removeCurtain(); announceDone(); }   // (safety path)
    function reveal(fast) {
      if (revealed) return; revealed = true;
      settle();
      if (lastPose && mascot && mascot.pose) mascot.pose(G.cx, G.cy, Z());
      cmd("lumen:intro:reveal");
      // the show's own strokes and the wordmark go; the backdrop stays, exactly as it is, until your assistant has
      // landed, and then dissolves into the home screen in one move, with the bars' (no darker curtain between)
      const d = (fast ? 280 : 420) * M;
      for (const el of [cv, nameEl]) el.animate([{ opacity: 1 }, { opacity: 0 }], { duration: d, easing: "cubic-bezier(.4,0,.2,1)", fill: "forwards" });
      root.style.pointerEvents = "none";
      setTimeout(stopListening, d + 40);
      let released = false;
      const release = () => {   // step 2
        if (released) return; released = true;
        const t0 = Date.now(), dur = Math.round(500 * M);
        cmd(`lumen:intro:release:${t0}:${dur}`);
        if (window.lumenIntroFade) lumenIntroFade(root, t0, dur, removeCurtain); else removeCurtain();
        setTimeout(removeCurtain, dur + 400);   // (never stays)
        html.classList.add("lumen-intro-out");
        html.classList.remove("lumen-intro-hold");
        setTimeout(() => html.classList.remove("lumen-intro-out"), 700 * M);
        setTimeout(announceDone, 560 * M);   // step 3 once the cards are mostly in
      };
      if (mascot && mascot.flyHome) mascot.flyHome(vx, vy, release);   // step 1: glides home at the speed it was moving
      setTimeout(release, 1300 * M);   // never wait on it forever
    }
    function skip(e) { e.preventDefault(); e.stopPropagation(); reveal(true); }   // responsive: finishes on press, not release
    document.addEventListener("pointerdown", skip, true);
    document.addEventListener("keydown", skip, true);
    function onResize() { layout(); placePic(); if (!revealed && mascot && mascot.pose && !lastPose) mascot.pose(G.cx, G.cy, Z()); }
    addEventListener("resize", onResize);
    cmd("lumen:intro:start");

    if (reduce) {   // gentle version: the assistant is simply there; a short cross-fade to home
      if (picLayer) { picLayer.style.opacity = "1"; picShade.style.opacity = "0.62"; picT0 = Date.now() - 1e5; picDur = 1; }
      settle();
      setTimeout(() => reveal(false), 700);
      return;
    }

    if (picLayer && window.lumenIntroPic) {   // the picture arrives out of the dark, soft and close, and clears as your assistant forms
      picDur = Math.max(1.6, ch.dur) * 1000 * M; picT0 = Date.now();
      lumenIntroPic(picLayer, picShade, picT0, picDur);   // (the bars run the same, from the same moment)
    }
    let t0 = 0, last = 0, nameOn = false, clock = 0;
    function logoIn() {
      const ms = (x) => x * M;
      nameEl.querySelectorAll(".ch").forEach((sp, i) => sp.animate(
        [{ opacity: 0, transform: "translateY(.28em)", filter: "blur(8px)" }, { opacity: 1, transform: "none", filter: "blur(0)" }],
        { duration: ms(440), delay: ms(i * 55), easing: "cubic-bezier(.2,.8,.2,1)", fill: "both" }));
      nameEl.querySelector(".dot").animate(   // the dot drops in last, with a little bounce, and glows
        [{ opacity: 0, transform: "translateY(-.6em) scale(.4)" }, { opacity: 1, transform: "translateY(.04em) scale(1.15)", offset: 0.7 }, { opacity: 1, transform: "none" }],
        { duration: ms(420), delay: ms(5 * 55 + 120), easing: "cubic-bezier(.3,.7,.3,1)", fill: "both" });
      nameEl.querySelector(".gleam").animate([{ backgroundPosition: "140% 0" }, { backgroundPosition: "-40% 0" }],
        { duration: ms(700), delay: ms(5 * 55 + 260), easing: "cubic-bezier(.4,0,.2,1)", fill: "both" });
    }
    function frame(now) {
      if (finished || revealed) return;
      if (!t0) t0 = last = now;
      const dt = Math.min(0.05, (now - last) / 1000) / M; last = now;
      clock += dt; const t = clock;
      const c = ctx;
      c.setTransform(dpr, 0, 0, dpr, 0, 0);
      c.globalCompositeOperation = "source-over"; c.globalAlpha = 1;
      c.clearRect(0, 0, G.W, G.H);
      const ox = px, oy = py;
      ch.tick(t, dt, A);
      if (lastPose && dt > 0) { vx = (px - ox) / (dt * M); vy = (py - oy) / (dt * M); }
      c.globalAlpha = 1; c.globalCompositeOperation = "source-over";
      if (!nameOn && t > ch.dur - 0.6) { nameOn = true; logoIn(); }   // once your assistant is (nearly) built
      if (t >= ch.dur + 0.3) return reveal(false);   // a beat to read it, then the hand-off
      requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
    setTimeout(() => { if (!finished) reveal(true); }, 6000 * M);   // never get stuck
  };
})();
