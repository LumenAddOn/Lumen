/* Lumen's assistants. Pip is an illustrated character; the rest are living,
   generative visuals drawn every frame on a canvas (no looping clips).

   Every avatar shares the skeleton the mascot animates (.pip-all = the whole
   figure, .pip-body = the breathing part), so travelling, dragging, reactions
   and docking work for all of them.

   States are continuous, never switched: the host's classes set targets
   (.busy → thinking, .talking, .mood-sleepy) and each value eases toward its
   target every frame, so thinking can flow into talking without a jump. The
   light and tilt follow your pointer. Reduced motion → nearly still. */
(function () {
  if (window.LumenAvatars) return;
  const ACC = "var(--l-accent, #0a84ff)";
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;

  const LIST = [
    { id: "pip", name: "Pip", label: "Pip", blurb: "The original sprout", group: "Pip" },
    { id: "drift", name: "Drift", label: "Drift", blurb: "A glowing jellyfish", group: "Organic" },
    { id: "lotus", name: "Lotus", label: "Lotus", blurb: "A flower that breathes", group: "Organic" },
    { id: "ember", name: "Ember", label: "Ember", blurb: "A swarm of fireflies", group: "Organic" },
    { id: "dew", name: "Dew", label: "Dew", blurb: "A living water drop", group: "Organic" },
    { id: "orb", name: "Nova", label: "Orb", blurb: "Fluid light in glass", group: "Modern" },
    { id: "pulse", name: "Echo", label: "Pulse", blurb: "A living voice wave", group: "Modern" },
    { id: "nebula", name: "Atlas", label: "Nebula", blurb: "A sphere of particles", group: "Modern" },
    { id: "mercury", name: "Mercury", label: "Mercury", blurb: "Liquid chrome", group: "Modern" },
    { id: "aura", name: "Aura", label: "Aura", blurb: "A ring of shifting light", group: "Modern" },
    { id: "flux", name: "Flux", label: "Flux", blurb: "A turning knot of light", group: "Modern" },
  ];
  const CANVAS = new Set(["orb", "pulse", "nebula", "mercury", "aura", "flux", "drift", "lotus", "ember", "dew"]);

  const SHADOW = '<ellipse class="pip-shadow" cx="60" cy="116" rx="30" ry="5" fill="#000" opacity=".14"/>';
  const BUILD = {
    pip: (u) => `<svg viewBox="0 0 120 124" aria-hidden="true">
      <defs><radialGradient id="pipShine${u}" cx="35%" cy="30%" r="70%"><stop offset="0" stop-color="#fff" stop-opacity=".55"/><stop offset=".45" stop-color="#fff" stop-opacity="0"/></radialGradient></defs>
      ${SHADOW}
      <g class="pip-all">
        <g class="pip-sprout"><path d="M60 36 C60 28 60 22 61 16" stroke="#3fae6a" stroke-width="3.2" stroke-linecap="round" fill="none"/>
          <path d="M61 18 C52 8 40 10 38 14 C44 22 54 22 61 18Z" fill="#5fd38d"/><path d="M61 18 C68 6 82 7 84 11 C78 20 68 21 61 18Z" fill="#7be0a3"/></g>
        <g class="pip-body">
          <path d="M60 34 C88 34 104 54 104 78 C104 102 86 112 60 112 C34 112 16 102 16 78 C16 54 32 34 60 34Z" fill="${ACC}"/>
          <path d="M60 34 C88 34 104 54 104 78 C104 102 86 112 60 112 C34 112 16 102 16 78 C16 54 32 34 60 34Z" fill="url(#pipShine${u})"/>
          <ellipse cx="38" cy="86" rx="7" ry="4.2" fill="#ff7aa2" opacity=".45"/><ellipse cx="82" cy="86" rx="7" ry="4.2" fill="#ff7aa2" opacity=".45"/>
          <g class="pip-eyes"><ellipse class="pip-eye" cx="47" cy="74" rx="5" ry="6.5" fill="#15161a"/><ellipse class="pip-eye" cx="73" cy="74" rx="5" ry="6.5" fill="#15161a"/>
            <circle cx="48.8" cy="71.5" r="1.7" fill="#fff"/><circle cx="74.8" cy="71.5" r="1.7" fill="#fff"/></g>
          <g class="pip-closed"><path d="M41 74 Q47 79 53 74" stroke="#15161a" stroke-width="3" stroke-linecap="round" fill="none"/><path d="M67 74 Q73 79 79 74" stroke="#15161a" stroke-width="3" stroke-linecap="round" fill="none"/></g>
          <path class="pip-mouth" d="M53 88 Q60 95 67 88" stroke="#15161a" stroke-width="2.6" stroke-linecap="round" fill="none"/>
        </g></g></svg>`
  };

  const CSS = `
  .lumen-pip .pip-figure { position: absolute; inset: 0; transform-origin: 50% 60%; }
  .lumen-pip svg, .lumen-av svg { width: 100%; height: 100%; display: block; overflow: visible; }
  .av-canvas.pip-all { position: relative; width: 100%; height: 100%; }
  .av-canvas .pip-body { position: absolute; inset: 0; }
  .av-canvas canvas { position: absolute; inset: -18%; width: 136%; height: 136%; pointer-events: none; }`;

  function css() {
    if (document.getElementById("lumen-avatars-css")) return;
    const s = document.createElement("style"); s.id = "lumen-avatars-css"; s.textContent = CSS;
    (document.head || document.documentElement).appendChild(s);
  }

  /* ------------------------------------------------------------------ colour */
  // your theme's accent (or your picture's), read at once on every page: no first second in default blue.
  // A theme change re-reads it straight away (and redraws still previews); the 1 s poll is only a backstop.
  let accent = [10, 132, 255], accentAt = -1e9, accentGen = 0;
  function readAccent(now) {
    if (now - accentAt < 1000) return accent;
    const was = accent.join();
    accentAt = now;
    const v = getComputedStyle(document.documentElement).getPropertyValue("--l-accent").trim();
    const m = v.match(/^#([0-9a-f]{6})$/i) || v.match(/^#([0-9a-f]{3})$/i);
    if (m) {
      const h = m[1].length === 3 ? m[1].replace(/./g, "$&$&") : m[1];
      accent = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16));
    } else {
      const r = v.match(/(\d+)\D+(\d+)\D+(\d+)/); if (r) accent = [+r[1], +r[2], +r[3]];
    }
    if (accent.join() !== was) accentGen++;
    return accent;
  }
  function refreshAccent() { accentAt = -1e9; readAccent(performance.now()); }
  readAccent(performance.now());
  try {
    new MutationObserver(refreshAccent).observe(document.documentElement, { attributes: true, attributeFilter: ["data-lumen-theme", "class", "style"] });
  } catch (e) {}
  const rgba = (c, a) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${a})`;
  const PINK = [255, 79, 216], CYAN = [56, 245, 208], VIOLET = [139, 92, 246], AMBER = [255, 170, 80], CORAL = [255, 75, 110];
  const mix = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];

  /* ------------------------------------------------------------------ glow sprites
     One soft dot per colour, pre-drawn and reused: stamping an image is far
     cheaper than building a gradient or a path for every particle. */
  const sprites = new Map();
  function sprite(col) {
    const key = col.map((v) => (v / 16) | 0).join(",");
    let sp = sprites.get(key);
    if (!sp) {
      sp = document.createElement("canvas"); sp.width = sp.height = 32;
      const g = sp.getContext("2d"), gr = g.createRadialGradient(16, 16, 0, 16, 16, 16);
      gr.addColorStop(0, "rgba(255,255,255,1)"); gr.addColorStop(0.22, rgba(col, 1)); gr.addColorStop(0.55, rgba(col, 0.35)); gr.addColorStop(1, rgba(col, 0));
      g.fillStyle = gr; g.fillRect(0, 0, 32, 32);
      if (sprites.size > 200) sprites.clear();
      sprites.set(key, sp);
    }
    return sp;
  }

  /* ------------------------------------------------------------------ pointer (shared) */
  const ptr = { x: innerWidth / 2, y: innerHeight / 2 };
  addEventListener("pointermove", (e) => { ptr.x = e.clientX; ptr.y = e.clientY; }, { passive: true });

  /* ------------------------------------------------------------------ renderers
     Each gets (ctx, w, h, s) where s holds eased state: t (time), e (energy
     0.25 idle … 1 thinking), k (talk 0…1), z (sleep 0…1), lx/ly (look −1…1). */
  const R = {
    // Fluid light: colour currents drift inside a glass sphere
    orb(c, w, h, s) {
      const B = s.b == null ? 1 : s.b;   // build (boot intro): the sphere inflates from a point
      if (B <= 0.002) return;
      const cx = w / 2, cy = h / 2, r = w * 0.3 * B * (1 + s.k * 0.05 * Math.sin(s.t * 9));
      const A = s.acc, cols = [A, PINK, CYAN, VIOLET, mix(A, AMBER, 0.6)];
      c.save();
      // outer glow
      const g = c.createRadialGradient(cx, cy, r * 0.7, cx, cy, r * 1.55);
      g.addColorStop(0, rgba(A, 0.35 + 0.25 * s.e)); g.addColorStop(1, rgba(A, 0));
      c.fillStyle = g; c.beginPath(); c.arc(cx, cy, r * 1.55, 0, 7); c.fill();
      // glass body
      c.beginPath(); c.arc(cx, cy, r, 0, 7); c.clip();
      c.fillStyle = "#070818"; c.fillRect(0, 0, w, h);
      c.globalCompositeOperation = "lighter";
      for (let i = 0; i < cols.length; i++) {
        const a = s.t * (0.35 + i * 0.13) * (0.5 + s.e) + i * 1.7;
        const px = cx + Math.cos(a) * r * 0.45 + s.lx * r * 0.15, py = cy + Math.sin(a * 1.31 + i) * r * 0.42 + s.ly * r * 0.15;
        const rad = r * (0.75 + 0.15 * Math.sin(s.t * 0.9 + i));
        const gg = c.createRadialGradient(px, py, 0, px, py, rad);
        gg.addColorStop(0, rgba(cols[i], 0.85 * (1 - s.z * 0.5))); gg.addColorStop(1, rgba(cols[i], 0));
        c.fillStyle = gg; c.fillRect(px - rad, py - rad, rad * 2, rad * 2);
      }
      c.globalCompositeOperation = "source-over";
      // specular highlight that follows the pointer, and a rim
      const hx = cx - r * 0.35 + s.lx * r * 0.2, hy = cy - r * 0.4 + s.ly * r * 0.2;
      const hg = c.createRadialGradient(hx, hy, 0, hx, hy, r * 0.8);
      hg.addColorStop(0, "rgba(255,255,255,.55)"); hg.addColorStop(0.4, "rgba(255,255,255,.06)"); hg.addColorStop(1, "rgba(255,255,255,0)");
      c.fillStyle = hg; c.fillRect(0, 0, w, h);
      c.restore();
      c.strokeStyle = "rgba(255,255,255,.28)"; c.lineWidth = Math.max(1, w * 0.008); c.beginPath(); c.arc(cx, cy, r - 0.5, 0, 7); c.stroke();
    },

    // Voice waves: ribbons that swell with speech and quicken with thought
    pulse(c, w, h, s) {
      const B = s.b == null ? 1 : s.b;   // build: the disc opens out of a flat line, the waves swell
      if (B <= 0.002) return;
      const cx = w / 2, cy = h / 2, r = w * 0.31;
      c.save();
      if (B < 1) { c.translate(cx, cy); c.scale(1, Math.max(0.02, Math.min(1, B))); c.translate(-cx, -cy); }
      const bg = c.createRadialGradient(cx, cy, 0, cx, cy, r);
      bg.addColorStop(0, "rgba(14,16,34,.92)"); bg.addColorStop(1, "rgba(8,9,20,.92)");
      c.fillStyle = bg; c.beginPath(); c.arc(cx, cy, r, 0, 7); c.fill();
      c.clip();
      c.globalCompositeOperation = "lighter";
      const cols = [s.acc, PINK, CYAN, VIOLET];
      const amp = r * (0.24 + 0.16 * s.e + 0.4 * s.k) * (1 - s.z * 0.5) * Math.min(1.25, B);  // visible even at rest
      for (let L = 0; L < cols.length; L++) {
        const f = 1.4 + L * 0.55, ph = s.t * (1.6 + L * 0.7) * (0.6 + s.e * 1.6) + L * 1.9;
        c.beginPath();
        for (let i = 0; i <= 64; i++) {
          const u = i / 64, x = cx - r + u * 2 * r;
          const env = Math.pow(Math.sin(Math.PI * u), 2.2);
          const y = cy + Math.sin(u * Math.PI * 2 * f + ph) * amp * env * (0.6 + 0.4 * Math.sin(s.t * 1.3 + L));
          i ? c.lineTo(x, y) : c.moveTo(x, y);
        }
        for (let i = 64; i >= 0; i--) {
          const u = i / 64, x = cx - r + u * 2 * r;
          const env = Math.pow(Math.sin(Math.PI * u), 2.2);
          const y = cy - Math.sin(u * Math.PI * 2 * f + ph + 0.8) * amp * 0.55 * env;
          c.lineTo(x, y);
        }
        const g = c.createLinearGradient(cx - r, 0, cx + r, 0);
        g.addColorStop(0, rgba(cols[L], 0)); g.addColorStop(0.5, rgba(cols[L], 0.55)); g.addColorStop(1, rgba(cols[L], 0));
        c.fillStyle = g; c.fill();
      }
      c.restore();
      c.strokeStyle = rgba(s.acc, 0.35 + 0.3 * s.k); c.lineWidth = Math.max(1, w * 0.01);
      c.beginPath(); c.ellipse(cx, cy, r, r * Math.max(0.02, Math.min(1, B)), 0, 0, 7); c.stroke();
    },

    // Atlas: a small living planet (a constellation sphere, two orbital rings and a core)
    nebula(c, w, h, s) {
      const cx = w / 2, cy = h / 2;
      const N = w > 140 ? 300 : w > 90 ? 190 : 120;
      if (!s.pts || s.pts.length !== N) {   // the same sphere at any size; rebuilt only when the detail level changes
        const ga = Math.PI * (3 - Math.sqrt(5));
        s.pts = [];
        for (let i = 0; i < N; i++) {
          const y = 1 - (i / (N - 1)) * 2, rr = Math.sqrt(1 - y * y), th = ga * i;
          s.pts.push({ x: Math.cos(th) * rr, y, z: Math.sin(th) * rr, tw: Math.random() * 6.28, lat: Math.asin(y) });
        }
        // two nearest neighbours each, for the constellation lines (computed once)
        s.links = [];
        for (let i = 0; i < N; i++) {
          const a = s.pts[i], best = [[9, -1], [9, -1]];
          for (let j = 0; j < N; j++) {
            if (j === i) continue;
            const b = s.pts[j], d = (a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2;
            if (d < best[1][0]) { best[1] = [d, j]; best.sort((m, n) => m[0] - n[0]); }
          }
          for (const [, j] of best) if (j > i) s.links.push([i, j]);
        }
        s.rings = [[], []];
        for (let k = 0; k < 2; k++) { const M = k ? 34 : 46; for (let i = 0; i < M; i++) s.rings[k].push((i / M) * Math.PI * 2); }
        s.ax = 0.35; s.av = 0; s.ay = 0; s.colKey = "";
      }
      // colours per point, refreshed only when the theme accent changes
      const key = s.acc.join(",");
      if (s.colKey !== key) {
        s.colKey = key;
        for (const p of s.pts) p.col = mix(mix(CYAN, s.acc, (p.y + 1) / 2), PINK, Math.max(0, -p.y) * 0.65);
      }
      // rotation with inertia; your pointer tilts it
      const spinTarget = (0.32 + s.e * 1.1) * (1 - s.z * 0.75);
      s.av += (spinTarget - s.av) * (1 - Math.exp(-s.dt * 2));
      s.ay += s.av * s.dt;
      s.ax += ((0.35 + s.ly * 0.45) - s.ax) * (1 - Math.exp(-s.dt * 3));
      const yaw = s.ay + s.lx * 0.55, cyR = Math.cos(yaw), syR = Math.sin(yaw), cxR = Math.cos(s.ax), sxR = Math.sin(s.ax);
      const R0 = w * 0.25 * (1 - s.z * 0.08), fade = 1 - s.z * 0.45;
      const B = s.b == null ? 1 : s.b;   // build: the globe assembles from the top down, the rings sweep round
      if (B <= 0.002) return;
      const shown = (p) => Math.max(0, Math.min(1, (B * 1.25 - (1 - p.y) / 2) / 0.25));
      const think = Math.max(0, (s.e - 0.3) / 0.7);
      const P = s.proj || (s.proj = new Float32Array(s.pts.length * 3));
      for (let i = 0; i < s.pts.length; i++) {
        const p = s.pts[i];
        // thinking: waves roll over the surface · talking: ripples from the pole
        const disp = 1 + think * 0.13 * Math.sin(p.lat * 6 + s.t * 3.2 + Math.sin(p.x * 3 + s.t)) + s.k * 0.09 * Math.sin(p.lat * 10 - s.t * 9);
        const x = p.x * disp, y = p.y * disp, z = p.z * disp;
        const x1 = x * cyR + z * syR, z1 = -x * syR + z * cyR;
        const y2 = y * cxR - z1 * sxR, z2 = y * sxR + z1 * cxR;
        const persp = 1.3 / (1.95 - z2 * 0.55);
        P[i * 3] = cx + x1 * R0 * persp; P[i * 3 + 1] = cy + y2 * R0 * persp; P[i * 3 + 2] = z2;
      }
      c.save(); c.globalCompositeOperation = "lighter";
      // atmosphere and core
      const atm = c.createRadialGradient(cx, cy, R0 * 0.2, cx, cy, R0 * 1.75);
      atm.addColorStop(0, rgba(s.acc, (0.2 + s.e * 0.12) * Math.min(1, B))); atm.addColorStop(0.55, rgba(mix(s.acc, VIOLET, 0.5), 0.08)); atm.addColorStop(1, rgba(s.acc, 0));
      c.fillStyle = atm; c.fillRect(0, 0, w, h);
      const coreR = R0 * (0.32 + 0.06 * Math.sin(s.t * 1.7) + s.k * 0.12 * (0.5 + 0.5 * Math.sin(s.t * 11))) * Math.min(1, B * 1.6);
      c.globalAlpha = 0.55 * fade; c.drawImage(sprite(mix(s.acc, [255, 255, 255], 0.35)), cx - coreR, cy - coreR, coreR * 2, coreR * 2);
      // constellation: one stroke for all lines on the near side
      c.globalAlpha = (0.16 + s.k * 0.12) * fade; c.strokeStyle = rgba(mix(s.acc, CYAN, 0.4), 1); c.lineWidth = Math.max(0.6, w * 0.0045);
      c.beginPath();
      for (const [a, b] of s.links) {
        if (P[a * 3 + 2] < -0.05 || P[b * 3 + 2] < -0.05) continue;
        if (B < 1 && (shown(s.pts[a]) < 1 || shown(s.pts[b]) < 1)) continue;
        c.moveTo(P[a * 3], P[a * 3 + 1]); c.lineTo(P[b * 3], P[b * 3 + 1]);
      }
      c.stroke();
      // the particles: far ones small and dim, near ones bright; each twinkles
      const base = w * 0.017;
      for (let i = 0; i < s.pts.length; i++) {
        const p = s.pts[i], depth = (P[i * 3 + 2] + 1) / 2, on = B < 1 ? shown(p) : 1;
        if (on <= 0) continue;
        const sz = base * (0.55 + depth * 1.25) * (on < 1 ? 1 + (1 - on) * 1.5 : 1);   // each point lands with a flare
        c.globalAlpha = (0.18 + depth * 0.82) * (0.82 + 0.18 * Math.sin(s.t * 2.3 + p.tw)) * fade * on;
        c.drawImage(sprite(p.col), P[i * 3] - sz, P[i * 3 + 1] - sz, sz * 2, sz * 2);
      }
      // two orbital rings at different tilts, speeding up while it thinks
      const rings = [[1.32, 1.15, 0.9, CYAN], [1.5, -0.7, -0.6, PINK]];
      for (let k = 0; k < 2; k++) {
        const [rad, tilt, speed, col] = rings[k], ct = Math.cos(tilt), st = Math.sin(tilt);
        const spin = s.t * speed * (0.6 + s.e * 1.6);
        const sweep = Math.max(0, Math.min(1, B * 1.4 - 0.25 - k * 0.15)) * Math.PI * 2;
        for (const a0 of s.rings[k]) {
          if (B < 1 && a0 > sweep) continue;
          const a = a0 + spin;
          let x = Math.cos(a) * rad, y = 0, z = Math.sin(a) * rad;
          const y1 = y * ct - z * st, z1 = y * st + z * ct;
          const x2 = x * cyR + z1 * syR, z2 = -x * syR + z1 * cyR;
          const y3 = y1 * cxR - z2 * sxR, z3 = y1 * sxR + z2 * cxR;
          const persp = 1.3 / (1.95 - z3 * 0.55), depth = (z3 / rad + 1) / 2;
          const sz = base * (0.35 + depth * 0.75);
          c.globalAlpha = (0.12 + depth * 0.6) * fade;
          c.drawImage(sprite(mix(col, s.acc, 0.3)), cx + x2 * R0 * persp - sz, cy + y3 * R0 * persp - sz, sz * 2, sz * 2);
        }
      }
      c.globalAlpha = 1; c.restore();
    },

    // Liquid chrome: a reflective blob that ripples
    mercury(c, w, h, s) {
      const B = s.b == null ? 1 : s.b;   // build: grows as the beads merge in, wobbling
      if (B <= 0.002) return;
      const cx = w / 2 + s.lx * w * 0.01, cy = h / 2, R0 = w * 0.29 * B;
      const amp = 0.035 + s.e * 0.06 + s.k * 0.08 + (s.wob || 0), sp = (0.6 + s.e * 1.8) * (1 - s.z * 0.6);
      c.save();
      c.beginPath();
      for (let i = 0; i <= 72; i++) {
        const a = (i / 72) * Math.PI * 2;
        const rr = R0 * (1 + amp * (Math.sin(3 * a + s.t * sp) * 0.6 + Math.sin(5 * a - s.t * sp * 1.4) * 0.3 + Math.sin(2 * a + s.t * sp * 0.7) * 0.4));
        const x = cx + Math.cos(a) * rr, y = cy + Math.sin(a) * rr * 0.96;
        i ? c.lineTo(x, y) : c.moveTo(x, y);
      }
      c.closePath();
      c.shadowColor = "rgba(0,0,0,.35)"; c.shadowBlur = w * 0.08; c.shadowOffsetY = w * 0.04;
      const g = c.createLinearGradient(cx - R0, cy - R0, cx + R0 * 0.6, cy + R0);
      const band = 0.5 + 0.12 * Math.sin(s.t * 0.8) + s.ly * 0.08;
      g.addColorStop(0, "#f7f9ff"); g.addColorStop(Math.max(0.05, band - 0.22), "#a9b3c9");
      g.addColorStop(band, "#2a2f3d"); g.addColorStop(Math.min(0.95, band + 0.18), rgba(mix(s.acc, [255, 255, 255], 0.25), 1)); g.addColorStop(1, "#dfe6f5");
      c.fillStyle = g; c.fill();
      c.shadowColor = "transparent";
      c.clip();
      // a tinted reflection and a moving highlight
      const tg = c.createLinearGradient(0, cy, w, cy + R0);
      tg.addColorStop(0, rgba(PINK, 0.0)); tg.addColorStop(0.6, rgba(s.acc, 0.22 + s.k * 0.2)); tg.addColorStop(1, rgba(CYAN, 0.15));
      c.fillStyle = tg; c.fillRect(0, 0, w, h);
      const hx = cx - R0 * 0.35 + s.lx * R0 * 0.3, hy = cy - R0 * 0.45 + s.ly * R0 * 0.25;
      const hg = c.createRadialGradient(hx, hy, 0, hx, hy, R0 * 0.55);
      hg.addColorStop(0, "rgba(255,255,255,.95)"); hg.addColorStop(1, "rgba(255,255,255,0)");
      c.fillStyle = hg; c.fillRect(0, 0, w, h);
      c.restore();
    },

    // Apple-Intelligence-style glow: a ring of shifting light around a dark core
    aura(c, w, h, s) {
      const cx = w / 2, cy = h / 2, r = w * 0.27;
      s.spin = (s.spin || 0) + s.dt * (0.6 + s.e * 2.6) * (1 - s.z * 0.6);
      const cols = [s.acc, VIOLET, CORAL, AMBER, CYAN, s.acc];
      const B = s.b == null ? 1 : s.b;   // build: the ring draws itself round, the core fills in
      if (B <= 0.002) return;
      const end = -Math.PI / 2 + Math.min(1, B) * Math.PI * 2;
      const ring = (lw, alpha, blur) => {
        let g;
        if (c.createConicGradient) { g = c.createConicGradient(s.spin, cx, cy); cols.forEach((col, i) => g.addColorStop(i / (cols.length - 1), rgba(col, alpha))); }
        else { g = rgba(s.acc, alpha); }
        c.save(); if (blur) c.filter = `blur(${blur}px)`;
        c.strokeStyle = g; c.lineWidth = lw; c.lineCap = "round"; c.beginPath();
        if (B < 1) c.arc(cx, cy, r, -Math.PI / 2, end); else c.arc(cx, cy, r, 0, 7);
        c.stroke(); c.restore();
      };
      const breath = 1 + 0.25 * Math.sin(s.t * (1.4 + s.e * 3)) * (0.4 + s.e) + s.k * 0.6;
      c.fillStyle = `rgba(10,11,22,${0.92 * Math.min(1, B)})`; c.beginPath(); c.arc(cx, cy, r, 0, 7); c.fill();
      ring(w * 0.1 * breath, 0.55 * (1 - s.z * 0.5), w * 0.06);
      ring(w * 0.035 * breath, 1 - s.z * 0.4, 0);
      // inner light that leans toward the pointer
      const ix = cx + s.lx * r * 0.25, iy = cy + s.ly * r * 0.25;
      const ig = c.createRadialGradient(ix, iy, 0, ix, iy, r * 0.8);
      ig.addColorStop(0, rgba(mix(s.acc, [255, 255, 255], 0.5), (0.35 + s.k * 0.4) * Math.min(1, B))); ig.addColorStop(1, rgba(s.acc, 0));
      c.fillStyle = ig; c.beginPath(); c.arc(cx, cy, r * 0.92, 0, 7); c.fill();
    },

    // A torus knot of light turning in 3D
    flux(c, w, h, s) {
      const cx = w / 2, cy = h / 2, R0 = w * 0.17;
      s.rot = (s.rot || 0) + s.dt * (0.5 + s.e * 1.8) * (1 - s.z * 0.7);
      const ay = s.rot + s.lx * 0.6, ax = 0.6 + s.ly * 0.5 + 0.2 * Math.sin(s.t * 0.4);
      const cyR = Math.cos(ay), syR = Math.sin(ay), cxR = Math.cos(ax), sxR = Math.sin(ax);
      const P = 2, Q = 3, N = 220, pts = [];
      const swell = 1 + s.k * 0.12 * Math.sin(s.t * 9) + s.e * 0.06 * Math.sin(s.t * 4);
      for (let i = 0; i <= N; i++) {
        const u = (i / N) * Math.PI * 2, rr = (2 + Math.cos(Q * u)) * swell;
        let x = rr * Math.cos(P * u), y = rr * Math.sin(P * u), z = -Math.sin(Q * u) * 1.1;
        const x1 = x * cyR + z * syR, z1 = -x * syR + z * cyR;
        const y2 = y * cxR - z1 * sxR, z2 = y * sxR + z1 * cxR;
        const persp = 1 / (1 - z2 * 0.09);
        pts.push([cx + x1 * R0 * 0.62 * persp, cy + y2 * R0 * 0.62 * persp, z2]);
      }
      c.save(); c.globalCompositeOperation = "lighter"; c.lineCap = "round"; c.lineJoin = "round";
      const CH = 11;   // draw the knot in short runs, one stroke each (not one per segment)
      const B = s.b == null ? 1 : s.b, upto = B >= 1 ? N : Math.floor(Math.max(0, B) * N);   // build: the knot ties itself
      for (const pass of [[w * 0.05, 0.12], [w * 0.018, 0.9]]) {
        for (let i = 0; i < upto; i += CH) {
          const m = pts[Math.min(N, i + (CH >> 1))], d = (m[2] + 3) / 6, u = i / N;
          const col = mix(mix(s.acc, PINK, (Math.sin(u * 12.56 + s.t) + 1) / 2), CYAN, d * 0.5);
          c.strokeStyle = rgba(col, pass[1] * (0.35 + d * 0.65) * (1 - s.z * 0.5));
          c.lineWidth = pass[0] * (0.6 + d * 0.7);
          c.beginPath(); c.moveTo(pts[i][0], pts[i][1]);
          for (let j = i + 1; j <= Math.min(upto, i + CH); j++) c.lineTo(pts[j][0], pts[j][1]);
          c.stroke();
        }
      }
      if (B < 1 && upto > 0) {   // the bright head of the line as it ties
        const hp = pts[Math.min(N, upto)], hs = w * 0.07;
        c.drawImage(sprite(mix(s.acc, [255, 255, 255], 0.5)), hp[0] - hs, hp[1] - hs, hs * 2, hs * 2);
      }
      c.restore();
    },

    /* ============================== organic ============================== */

    // A jellyfish: the bell pulses, tentacles trail behind the motion
    drift(c, w, h, s) {
      s.ph = (s.ph || 0) + s.dt * (1.5 + s.e * 2.4 + s.k * 1.6) * (1 - s.z * 0.55);
      const pulse = 0.5 + 0.5 * Math.sin(s.ph);                // 1 = contracted
      const cx = w / 2 + s.lx * w * 0.025, bw = w * 0.25;
      const W = bw * (1 - 0.13 * pulse), H = bw * 0.95 * (1 + 0.1 * pulse);
      const y0 = h * 0.3 + Math.sin(s.ph - 1.3) * h * 0.022, rimY = y0 + H * 0.72;
      const A = s.acc, glowCol = mix(A, CYAN, 0.35), fade = 1 - s.z * 0.45;
      c.save(); c.globalCompositeOperation = "lighter";
      // a soft halo of light in the water
      const halo = c.createRadialGradient(cx, y0 + H * 0.4, 0, cx, y0 + H * 0.4, w * 0.42);
      halo.addColorStop(0, rgba(glowCol, 0.22 * fade + s.k * 0.12)); halo.addColorStop(1, rgba(glowCol, 0));
      c.fillStyle = halo; c.fillRect(0, 0, w, h);
      // tentacles: each point lags the one above (phase delay down the strand)
      const strands = 7;
      for (let i = 0; i < strands; i++) {
        const u = i / (strands - 1), x0 = cx - W * 0.82 + u * W * 1.64, len = h * (0.34 + 0.06 * Math.sin(i * 2.1));
        c.beginPath(); c.moveTo(x0, rimY);
        for (let j = 1; j <= 14; j++) {
          const q = j / 14;
          const sway = Math.sin(s.ph * 0.9 - q * 3.2 + i * 0.8) * W * 0.22 * q + s.lx * -W * 0.35 * q * q;
          c.lineTo(x0 + sway + (u - 0.5) * W * 0.25 * q, rimY + q * len * (1 - 0.08 * pulse));
        }
        const tg = c.createLinearGradient(0, rimY, 0, rimY + len);
        tg.addColorStop(0, rgba(mix(A, PINK, u), 0.55 * fade)); tg.addColorStop(1, rgba(mix(A, PINK, u), 0));
        c.strokeStyle = tg; c.lineWidth = Math.max(1, w * (i % 2 ? 0.008 : 0.012)); c.stroke();
      }
      // frilly oral arms
      for (let i = -1; i <= 1; i += 2) {
        c.beginPath(); c.moveTo(cx + i * W * 0.15, rimY - H * 0.05);
        for (let j = 1; j <= 10; j++) {
          const q = j / 10;
          c.lineTo(cx + i * W * 0.15 + Math.sin(s.ph * 1.1 - q * 4 + i) * W * 0.18 * q, rimY + q * h * 0.22);
        }
        c.strokeStyle = rgba(mix(A, [255, 255, 255], 0.4), 0.3 * fade); c.lineWidth = w * 0.03; c.stroke();
      }
      // the bell, with a scalloped rim
      c.beginPath(); c.moveTo(cx - W, rimY);
      c.bezierCurveTo(cx - W * 1.02, y0 - H * 0.2, cx + W * 1.02, y0 - H * 0.2, cx + W, rimY);
      for (let k = 8; k >= 0; k--) {
        const x = cx - W + (k / 8) * 2 * W;
        c.quadraticCurveTo(x + W / 8, rimY + H * (0.1 + 0.05 * Math.sin(s.ph * 2 + k)), x, rimY);
      }
      const bell = c.createRadialGradient(cx, y0 + H * 0.15, 0, cx, y0 + H * 0.3, W * 1.25);
      bell.addColorStop(0, rgba([255, 255, 255], 0.55 * fade)); bell.addColorStop(0.35, rgba(mix(A, [255, 255, 255], 0.3), 0.42 * fade));
      bell.addColorStop(1, rgba(mix(A, PINK, 0.4), 0.16 * fade));
      c.fillStyle = bell; c.fill();
      c.strokeStyle = rgba(mix(A, [255, 255, 255], 0.5), 0.45 * fade); c.lineWidth = Math.max(1, w * 0.008); c.stroke();
      // a few inner lights
      for (let k = 0; k < 4; k++) {
        const a = k * 1.57 + s.ph * 0.2, px = cx + Math.cos(a) * W * 0.35, py = y0 + H * 0.38 + Math.sin(a) * H * 0.12, sz = w * 0.045;
        c.globalAlpha = (0.35 + 0.35 * pulse) * fade; c.drawImage(sprite(mix(PINK, A, k / 3)), px - sz, py - sz, sz * 2, sz * 2);
      }
      c.globalAlpha = 1; c.restore();
    },

    // A lotus seen from above: two rings of petals that breathe open and closed
    lotus(c, w, h, s) {
      const target = 0.62 + 0.3 * s.k - 0.32 * s.z + 0.06 * Math.sin(s.t * 0.9);
      s.open = s.open == null ? target : s.open + (target - s.open) * (1 - Math.exp(-s.dt * 3));
      s.spin = (s.spin || 0) + s.dt * (0.08 + s.e * 0.25);
      const cx = w / 2, cy = h / 2 + h * 0.02, R = w * 0.31;
      const A = s.acc, petalBase = mix(A, PINK, 0.55), tip = mix(PINK, [255, 255, 255], 0.65);
      c.save(); c.translate(cx, cy);
      c.scale(1 + s.lx * 0.04, 0.93 + s.ly * 0.05);   // tilts a touch toward you
      const halo = c.createRadialGradient(0, 0, 0, 0, 0, R * 1.35);
      halo.addColorStop(0, rgba(petalBase, 0.25)); halo.addColorStop(1, rgba(petalBase, 0));
      c.fillStyle = halo; c.fillRect(-w, -h, w * 2, h * 2);
      const B = s.b == null ? 1 : s.b;   // build: petals unfold one after another, outer ring first
      if (B <= 0.002) return c.restore();
      const layer = (n, len, wid, rot, dark, delay) => {
        const L = R * len * (0.55 + 0.45 * s.open);
        const g = c.createLinearGradient(0, 0, 0, -L);
        g.addColorStop(0, rgba(mix(petalBase, [40, 10, 60], dark), 0.95)); g.addColorStop(0.6, rgba(mix(petalBase, tip, 0.5), 0.92)); g.addColorStop(1, rgba(tip, 0.95));
        for (let i = 0; i < n; i++) {
          const a = (i / n) * Math.PI * 2 + rot + s.spin;
          const ripple = 1 + (s.e - 0.3) * 0.18 * Math.sin(a * 2 - s.t * 4);   // a wave runs round while thinking
          let grow = 1;
          if (B < 1) {
            const q = Math.max(0, Math.min(1, (B - delay - (i / n) * 0.35) / 0.35));
            grow = q <= 0 ? 0 : 1 + 2.70158 * Math.pow(q - 1, 3) + 1.70158 * Math.pow(q - 1, 2);   // a little overshoot
            if (grow <= 0) continue;
          }
          const l = L * ripple * grow, wd = R * wid * (0.7 + 0.3 * s.open) * Math.min(1, grow + 0.2);
          c.save(); c.rotate(a);
          c.beginPath(); c.moveTo(0, 0);
          c.bezierCurveTo(wd, -l * 0.3, wd * 0.75, -l * 0.88, 0, -l);
          c.bezierCurveTo(-wd * 0.75, -l * 0.88, -wd, -l * 0.3, 0, 0);
          c.fillStyle = g; c.fill();
          c.strokeStyle = "rgba(255,255,255,.35)"; c.lineWidth = Math.max(0.8, w * 0.005); c.stroke();
          c.restore();
        }
      };
      layer(9, 1, 0.34, 0, 0.35, 0);
      layer(6, 0.72, 0.36, Math.PI / 6, 0.15, 0.25);
      // the glowing centre
      const core = c.createRadialGradient(0, 0, 0, 0, 0, R * 0.22);
      core.addColorStop(0, "rgba(255,240,200,1)"); core.addColorStop(1, rgba(AMBER, 0.85));
      c.fillStyle = core; c.beginPath(); c.arc(0, 0, R * 0.2 * Math.min(1, B * 1.4), 0, 7); c.fill();
      c.globalCompositeOperation = "lighter";
      for (let k = 0; k < 7; k++) {
        const a = k * 0.9 + s.t * 0.3, r = R * 0.1, sz = w * 0.03 * (0.8 + 0.4 * Math.sin(s.t * 2 + k));
        c.drawImage(sprite([255, 220, 140]), Math.cos(a) * r - sz, Math.sin(a) * r - sz, sz * 2, sz * 2);
      }
      c.restore();
    },

    // Fireflies: they wander and blink; they orbit while thinking, gather while talking
    ember(c, w, h, s) {
      const N = 16, cx = w / 2, cy = h / 2, R = w * 0.3;
      if (!s.flies) { s.flies = []; for (let i = 0; i < N; i++) s.flies.push({ a: Math.random() * 99, b: Math.random() * 99, bl: 1.2 + Math.random() * 1.6, ph: Math.random() * 6.3 }); }
      const think = Math.max(0, (s.e - 0.3) / 0.7), spread = 1 - 0.35 * s.k, fade = 1 - s.z * 0.55;
      c.save(); c.globalCompositeOperation = "lighter";
      const amb = c.createRadialGradient(cx, cy, 0, cx, cy, R * 1.4);
      amb.addColorStop(0, rgba(mix(AMBER, [120, 255, 160], 0.3), (0.16 * fade + s.k * 0.1) * (s.b == null ? 1 : Math.min(1, s.b)))); amb.addColorStop(1, rgba(AMBER, 0));
      c.fillStyle = amb; c.fillRect(0, 0, w, h);
      for (let i = 0; i < N; i++) {
        const f = s.flies[i];
        // wandering (smooth, layered sines) ↔ orbiting, blended by how hard it's thinking
        const wx = Math.sin(s.t * 0.37 + f.a) * 0.65 + Math.sin(s.t * 0.71 + f.b) * 0.35;
        const wy = Math.cos(s.t * 0.43 + f.b) * 0.6 + Math.sin(s.t * 0.29 + f.a) * 0.4;
        const oa = s.t * 1.6 + (i / N) * Math.PI * 2, ox = Math.cos(oa) * 0.8, oy = Math.sin(oa) * 0.55;
        const x = cx + (wx * (1 - think) + ox * think) * R * spread + s.lx * R * 0.12;
        const y = cy + (wy * (1 - think) + oy * think) * R * spread + s.ly * R * 0.12;
        const blink = 0.25 + 0.75 * Math.pow(Math.max(0, Math.sin(s.t * f.bl + f.ph)), 3) + s.k * 0.4;
        const on = s.b == null ? 1 : Math.max(0, Math.min(1, s.b * N - i));   // build: they arrive one by one
        if (on <= 0) continue;
        const sz = w * (0.03 + 0.035 * Math.min(1, blink)) * (on < 1 ? 1 + (1 - on) * 2 : 1);
        c.globalAlpha = Math.min(1, blink + (1 - on)) * fade * on;
        c.drawImage(sprite(i % 3 ? [255, 196, 90] : [190, 255, 120]), x - sz, y - sz, sz * 2, sz * 2);
      }
      c.globalAlpha = 1; c.restore();
    },

    // A water drop: wobbles like liquid, light bends inside, ripples when it speaks
    dew(c, w, h, s) {
      const cx = w / 2, cy = h * 0.5, R = w * 0.25;
      const amp = 0.018 + 0.045 * s.k + 0.025 * s.e + (s.wob || 0);
      s.rings = s.rings || []; s.ringT = (s.ringT || 0) + s.dt;
      const every = s.k > 0.3 ? 0.45 : s.e > 0.6 ? 0.8 : 3.2;
      if (s.ringT > every) { s.ringT = 0; s.rings.push(0); }
      s.rings = s.rings.map((a) => a + s.dt).filter((a) => a < 2.2);
      c.save();
      // ripples on the surface below
      for (const a of s.rings) {
        const q = a / 2.2;
        c.strokeStyle = rgba(mix(s.acc, CYAN, 0.5), 0.45 * (1 - q)); c.lineWidth = Math.max(1, w * 0.008);
        c.beginPath(); c.ellipse(cx, cy + R * 1.05, R * (0.5 + q * 1.3), R * (0.12 + q * 0.3), 0, 0, 7); c.stroke();
      }
      // the drop's outline: a sphere with a soft point on top, wobbling
      c.beginPath();
      for (let i = 0; i <= 64; i++) {
        const th = (i / 64) * Math.PI * 2 - Math.PI / 2;
        let r = R * (1 + amp * (Math.sin(2 * th + s.t * 3.1) + 0.6 * Math.sin(3 * th - s.t * 2.3)));
        r += R * 0.32 * Math.pow(Math.max(0, -Math.sin(th)), 8);   // the point
        const x = cx + Math.cos(th) * r, y = cy + Math.sin(th) * r * 0.97 + (Math.sin(th) > 0 ? 0 : 0);
        i ? c.lineTo(x, y) : c.moveTo(x, y);
      }
      c.closePath();
      const body = c.createRadialGradient(cx + R * 0.25, cy + R * 0.35, R * 0.1, cx, cy, R * 1.15);
      body.addColorStop(0, rgba(mix(CYAN, [255, 255, 255], 0.55), 0.85)); body.addColorStop(0.55, rgba(mix(s.acc, CYAN, 0.4), 0.55)); body.addColorStop(1, rgba(mix(s.acc, [10, 20, 50], 0.5), 0.75));
      c.fillStyle = body; c.fill();
      c.strokeStyle = "rgba(255,255,255,.55)"; c.lineWidth = Math.max(1, w * 0.008); c.stroke();
      c.clip();
      // bent light: a bright crescent at the bottom, a highlight that follows you
      const cr = c.createRadialGradient(cx, cy + R * 0.95, 0, cx, cy + R * 0.95, R * 0.75);
      cr.addColorStop(0, "rgba(255,255,255,.7)"); cr.addColorStop(1, "rgba(255,255,255,0)");
      c.fillStyle = cr; c.fillRect(0, 0, w, h);
      const hx = cx - R * 0.38 + s.lx * R * 0.18, hy = cy - R * 0.35 + s.ly * R * 0.18;
      c.fillStyle = "rgba(255,255,255,.9)"; c.beginPath(); c.ellipse(hx, hy, R * 0.16, R * 0.09, -0.6, 0, 7); c.fill();
      c.beginPath(); c.arc(hx + R * 0.2, hy - R * 0.05, R * 0.035, 0, 7); c.fill();
      c.restore();
    },
  };

  /* ------------------------------------------------------------------ the frame loop */
  const live = new Set();
  let loopOn = false;   // the loop only runs while there's a canvas assistant on the page
  function attach(cv) {
    if (cv._av) return;
    const host = cv.closest(".lumen-pip, .lumen-av, .as-bubbles") || cv.parentElement;
    cv._av = { kind: cv.dataset.av, host, t: Math.random() * 100, e: 0.3, k: 0, z: 0, lx: 0, ly: 0, dt: 0.016, drawn: false,
      fresh: performance.now() + 1500 };
    live.add(cv);
    try { sized.observe(cv); } catch (e) {}
    wake();
  }
  function scan() { document.querySelectorAll("canvas.av-cv").forEach(attach); }
  const ease = (cur, target, dt, rate) => cur + (target - cur) * (1 - Math.exp(-dt * rate));
  let last = 0;
  // Each frame redraws the page around it, so this is most of Lumen's idle CPU. Something happening to your
  // assistant, or your pointer moving (its light and tilt follow it): every frame. Just idling, or Anki not in
  // front: 15 a second (the breath and the glow move slowly; more looks the same), the wait in between on a timer,
  // so the page isn't woken every frame for nothing. Resting (html.lumen-still: 20 s with no input) or Focus on:
  // none at all, a still frame, until input or a change wakes it, except for what must be drawn: a canvas just put on
  // the page (an assistant picked meanwhile: drawn, and drawn again for a moment as it grows in to its full size) and
  // one something is happening to (thinking, talking, a reaction), which runs at full speed and then a moment
  // longer, so its glow settles before it stops. (Keys don't
  // count for the pointer: nothing drawn follows them; an answer's reaction wakes the loop through its classes.)
  let slow = false, lastDraw = 0, lastInput = 0, active = true, waitT = 0, settleTo = 0;
  function wake() {
    if (waitT) { clearTimeout(waitT); waitT = 0; loopOn = false; }
    if (!loopOn && live.size) { loopOn = true; last = 0; requestAnimationFrame(frame); }
  }
  const BUSY = ["busy", "talking", "perk", "cheer", "staged"];
  const happening = (s) => !!s.host._wob || BUSY.some((c) => s.host.classList.contains(c)) || !!s.host.closest(".thinking");
  // (a canvas with no size or off screen waits for its size or a scroll, not a frame every 66 ms)
  function needs() {
    const now = performance.now();
    for (const cv of live) if (cv.isConnected && !cv._av.away && (!cv._av.drawn || now < cv._av.fresh || happening(cv._av))) return true;
    return false;
  }
  ["pointermove", "pointerdown"].forEach((t) => addEventListener(t, () => { lastInput = performance.now(); if (waitT) wake(); }, { passive: true, capture: true }));
  document.addEventListener("visibilitychange", wake);
  // any class change: <html>'s (resting, Focus) wakes the loop; one on an assistant or around it (busy, talking,
  // a reaction, .thinking) only when it needs drawing. Cheap: a stopped or waiting loop looks, a running one doesn't.
  try {
    new MutationObserver((recs) => {
      if (loopOn && !waitT) return;
      if (recs.some((r) => r.target === document.documentElement) || needs()) wake();
    }).observe(document.documentElement, { attributes: true, attributeFilter: ["class"], subtree: true });
  } catch (e) {}
  const unaway = () => { let any = false; for (const cv of live) if (cv._av.away) { cv._av.away = false; cv._av.rect = null; any = true; } if (any) wake(); };
  let sized = { observe() {} };
  try { sized = new ResizeObserver(unaway); } catch (e) {}
  addEventListener("scroll", unaway, { passive: true, capture: true });
  function frame(now) {
    loopOn = false;
    if (!live.size) { last = 0; return; }   // attach() starts it again
    if (document.hidden) { last = 0; return; }   // (visibilitychange wakes it)
    const root = document.documentElement.classList;
    if ((root.contains("lumen-still") || root.contains("lumen-focus")) && !active && now > settleTo && !needs()) { last = 0; return; }   // (a class change wakes it)
    const gap = !slow && (active || now - lastInput < 3000) ? 0 : 66;
    if (gap && now - lastDraw < gap - 4) {
      loopOn = true;
      waitT = setTimeout(() => { waitT = 0; requestAnimationFrame(frame); }, Math.max(0, gap - 4 - (now - lastDraw)));
      return;
    }
    loopOn = true;
    requestAnimationFrame(frame);
    lastDraw = now;
    // a canvas assistant's breath moves in the frames it's drawn in (none of its own)
    if (window.lumenMascot && lumenMascot.ambientTick) lumenMascot.ambientTick(now);
    let busyNow = false;
    const dt = Math.min(0.05, last ? (now - last) / 1000 : 0.016); last = now;
    const acc = readAccent(now);
    for (const cv of live) {
      if (!cv.isConnected) { live.delete(cv); continue; }
      const s = cv._av, cls = s.host.classList;
      const staged = cls.contains("staged");
      if (staged !== s.staged) { s.staged = staged; s.rect = null; }   // entering/leaving the boot hand-off: measure now
      if (!s.rect || staged || now - s.rectAt > 250) { s.rect = cv.getBoundingClientRect(); s.rectAt = now; }   // no layout read every frame (except on stage, where it moves)
      const r = s.rect;
      if (!r.width || r.bottom < -50 || r.top > innerHeight + 50) { s.away = true; continue; }   // off screen: skip
      s.away = false;
      const dpr = Math.min(2, devicePixelRatio || 1);
      let W = Math.round(r.width * dpr), H = Math.round(r.height * dpr);
      const cap = staged ? 1500 : 560;   // centre stage in the boot intro gets more pixels
      if (W > cap) { H = Math.round((H * cap) / W); W = cap; }   // big on screen: the glow doesn't need more pixels than this
      // gliding home: keep one backing store and let the browser scale it (only if it has the right shape)
      if (staged && cv.width >= W && cv.height && Math.abs(cv.width / cv.height - W / Math.max(1, H)) < 0.03) { W = cv.width; H = cv.height; }
      const resized = cv.width !== W || cv.height !== H;
      if (resized) { cv.width = W; cv.height = H; }
      // previews in a picker hold one frame until you point at them (only the chosen one keeps moving)
      if (cls.contains("still") && !(s.host.closest("button") || s.host).matches(":hover")) {
        if (s.stillDrawn && !resized && s.gen === accentGen) continue;
        s.stillDrawn = true; s.gen = accentGen;
      } else s.stillDrawn = false;
      // targets from the host's state; everything eases (no jumps between states)
      s.b = s.host._build; s.wob = s.host._wob || 0;   // boot intro: how far the assistant has built itself
      const busy = cls.contains("busy") || !!s.host.closest(".thinking");
      if (busy || staged || s.wob || cls.contains("talking") || cls.contains("perk") || cls.contains("cheer")) busyNow = true;   // something's happening: full speed
      // your assistant's personality (Profile): a quiet one idles calmly and doesn't follow your pointer
      const pe = s.host.closest(".lumen-pip"), quiet = !!pe && pe.classList.contains("p-quiet"), lively = !!pe && pe.classList.contains("p-lively");
      s.e = ease(s.e, busy ? 1 : quiet ? 0.12 : lively ? 0.42 : 0.3, dt, 3);
      s.k = ease(s.k, cls.contains("talking") ? 1 : 0, dt, 6);
      s.z = ease(s.z, cls.contains("mood-sleepy") && !busy ? 1 : 0, dt, 1.5);
      const tx = quiet ? 0 : Math.max(-1, Math.min(1, (ptr.x - (r.left + r.width / 2)) / 400));
      const ty = quiet ? 0 : Math.max(-1, Math.min(1, (ptr.y - (r.top + r.height / 2)) / 400));
      s.lx = ease(s.lx, tx, dt, 2.5); s.ly = ease(s.ly, ty, dt, 2.5);
      const speed = reduce ? 0.08 : quiet ? 0.55 : 1;
      s.dt = dt * speed; s.t += dt * speed * (0.7 + s.e * 0.8) * (1 - s.z * 0.5);
      s.acc = acc;
      const c = cv.getContext("2d");
      c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, W, H);
      try { R[s.kind](c, W, H, s); } catch (err) { /* never break the page over a drawing */ }
      s.drawn = true;
    }
    active = busyNow;
    if (busyNow) settleTo = now + 1200;
  }
  // a canvas put on the page some other way than markup() (a saved bubble put back): found as it arrives
  try {
    new MutationObserver((recs) => {
      for (const r of recs) for (const n of r.addedNodes) {
        if (n.nodeType === 1 && (n.matches("canvas.av-cv") || n.querySelector("canvas.av-cv"))) { scan(); return; }
      }
    }).observe(document.documentElement, { childList: true, subtree: true });
  } catch (e) { setInterval(scan, 600); }

  let n = 0;

  /* ------------------------------------------------------------------ game sprites
     LumenAvatars.sprite(kind, px) → { kind, cv, over, ready, onready, draw(dt, st), resize(px) }
     Your assistant on a small transparent canvas of its own, for a game to stamp onto its board
     (web/games.js). cv is a square of px × over pixels: the assistant's box (px, the size wrap()
     would show it at) in the middle with its body centred, and room all round for its glow
     (over = 1.36, like the canvas on screen). Draw cv centred, at over × the size you want.
     draw(dt, st) moves it on by dt seconds and redraws cv. st's targets ease in, as they do on
     screen: e (energy, 0.3 calm … 1 busy), k (talking), z (sleepy), lx/ly (look, −1…1); wob (a
     wobble, Mercury and Dew) and shut (Pip's eyes closed) apply at once.
     Pip is its own drawing, rasterised once (ready turns true and onready() runs when it's in;
     until then cv is empty) and it blinks; the others are drawn live by their renderers above.
     The colours follow the theme's accent (looked at about once a second). */
  const OVER = 1.36;
  // the accent as it is now (readAccent looks at most once a second, and not at all in a page's first second)
  function accentNow() { accentAt = -1e9; return readAccent(performance.now()); }
  function gameSprite(kind, px) {
    if (!LIST.some((x) => x.id === kind)) kind = "pip";
    const cv = document.createElement("canvas"), c = cv.getContext("2d");
    const sp = { kind, cv, over: OVER, ready: CANVAS.has(kind), onready: null };
    let S = 0;
    sp.resize = (p) => { px = Math.max(8, p); S = Math.round(px * OVER); cv.width = cv.height = S; if (sp.paint) sp.paint(); };
    if (CANVAS.has(kind)) {
      const s = { kind, t: Math.random() * 100, dt: 0.016, e: 0.3, k: 0, z: 0, lx: 0, ly: 0, acc: accentNow() };
      sp.draw = (dt, st) => {
        st = st || {};
        dt = Math.max(0, Math.min(0.05, dt || 0));
        s.e = ease(s.e, st.e == null ? 0.3 : st.e, dt, 3);
        s.k = ease(s.k, st.k || 0, dt, 6);
        s.z = ease(s.z, st.z || 0, dt, 1.5);
        s.lx = ease(s.lx, st.lx || 0, dt, 4); s.ly = ease(s.ly, st.ly || 0, dt, 4);
        s.wob = st.wob || 0;
        const speed = reduce ? 0.08 : 1;
        s.dt = dt * speed; s.t += dt * speed * (0.7 + s.e * 0.8) * (1 - s.z * 0.5);
        s.acc = readAccent(performance.now());
        c.setTransform(1, 0, 0, 1, 0, 0); c.globalCompositeOperation = "source-over"; c.globalAlpha = 1; c.clearRect(0, 0, S, S);
        c.save();   // the renderers leave their own settings behind: keep them in here
        try { R[kind](c, S, S, s); } catch (err) { /* never break a game over a drawing */ }
        c.restore();
        return cv;
      };
      sp.resize(px);
      return sp;
    }
    // Pip: the same picture as on screen, as an image (no shadow: it's in the air), open eyes and closed
    const pics = [null, null], ras = [document.createElement("canvas"), document.createElement("canvas")];
    let key = "", seen = null, shown = -1, blinkIn = 1.5 + Math.random() * 3, blinkFor = 0;
    sp.paint = () => {   // the pictures at this size, body centred (it sits a little low in its box)
      ras.forEach((r, i) => {
        r.width = r.height = S;
        const g = r.getContext("2d"), w = px * 120 / 124;
        if (pics[i]) g.drawImage(pics[i], (S - w) / 2, (S - px) / 2 - px * 0.089, w, px);
      });
      shown = -1;
    };
    function load(acc) {
      const k = (key = acc.map((v) => v | 0).join(","));
      const svg = BUILD.pip("_g" + (++n)).replace(SHADOW, "").split(ACC).join(`rgb(${k})`).replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ');
      const both = [svg.replace(/<g class="pip-closed">[\s\S]*?<\/g>/, ""), svg.replace(/<g class="pip-eyes">[\s\S]*?<\/g>/, "")];
      let left = 2;
      const got = [];
      both.forEach((src, i) => {
        const img = new Image();
        img.onload = () => {
          if (k !== key) return;   // the accent changed again meanwhile
          got[i] = img;
          if (--left) return;
          pics[0] = got[0]; pics[1] = got[1]; sp.paint();
          if (!sp.ready) { sp.ready = true; if (sp.onready) sp.onready(); }
        };
        img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(src);
      });
    }
    sp.draw = (dt, st) => {
      st = st || {};
      dt = Math.max(0, Math.min(0.05, dt || 0));
      const acc = readAccent(performance.now());
      if (acc !== seen) { seen = acc; if (acc.map((v) => v | 0).join(",") !== key) load(acc); }
      if (!reduce && (blinkIn -= dt) <= 0) { blinkFor = 0.14; blinkIn = 2.5 + Math.random() * 3.5; }
      blinkFor = Math.max(0, blinkFor - dt);
      const want = st.shut || blinkFor > 0 ? 1 : 0;
      if (sp.ready && want !== shown) { shown = want; c.clearRect(0, 0, S, S); c.drawImage(ras[want], 0, 0); }
      return cv;
    };
    sp.resize(px);
    load((seen = accentNow()));
    return sp;
  }

  window.LumenAvatars = {
    list: LIST,
    slow(on) {   // set by Lumen when Anki goes to the background / comes back
      slow = !!on;
      if (window.lumenMascot && lumenMascot.slowClock) lumenMascot.slowClock(slow);   // Pip's idle clock too
    },
    current() { const a = (window.LUMEN && window.LUMEN.assistant) || {}; return LIST.some((x) => x.id === a.avatar) ? a.avatar : "pip"; },
    name() { const a = (window.LUMEN && window.LUMEN.assistant) || {}; return (a.name || "").trim() || (LIST.find((x) => x.id === this.current()) || LIST[0]).name; },
    defaultName(kind) { return (LIST.find((x) => x.id === kind) || LIST[0]).name; },
    markup(kind) {
      css(); n += 1;
      requestAnimationFrame(scan);
      if (CANVAS.has(kind)) return `<div class="pip-all av-canvas"><div class="pip-body"><canvas class="av-cv" data-av="${kind}"></canvas></div></div>`;
      return BUILD.pip("_" + n);
    },
    wrap(kind, size, extra) {
      css();
      return `<span class="lumen-av av-${kind} ${extra || ""}" style="--av-size:${size}px;width:${size}px;height:${size}px;display:inline-block;position:relative">${this.markup(kind)}</span>`;
    },
    sprite: gameSprite,   // a game's own copy of your assistant, on a canvas (see "game sprites" above)
  };
  css();
})();
