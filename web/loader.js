/* The loading card: your assistant in a little scene of its own, with the task's label and
   its progress. When Anki knows how far along it is, the scene shows exactly that;
   when it doesn't, the scene plays an easy loop.
     Pip grows a vine · Drift swims across · Lotus blooms a row of lily pads ·
     Ember fills a jar with light · Dew fills a glass drop by drop · Nova charges a ring ·
     Echo draws its voice · Atlas maps a ring of stars · Mercury pours into a tube ·
     Aura's light bars tune in · Flux weaves an infinity loop.
   The card is frosted glass: Python hands it a blurred picture of the window behind.
   Its height follows its content: after each change the card's needed height goes to Python
   (pycmd "lumen:loader:h:<px>:<1 when opening>"), which sizes the window around it.
   lumenLoader.init({avatar, name}) · lumenLoader.set({label, max, value, show, hide, bg, m, h}) */
(function () {
  if (window.lumenLoader) return;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const SW = 252, SH = 132, TAU = Math.PI * 2;
  const PINK = [255, 79, 216], CYAN = [56, 245, 208], VIOLET = [139, 92, 246], AMBER = [255, 170, 80], CORAL = [255, 75, 110];
  const LEAF = [95, 211, 141], STEM = [63, 174, 106], CHROME = ["#f4f6fa", "#a3abbd", "#eef1f6", "#727c90"];
  const rgba = (c, a) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${a})`;
  const mix = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
  const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
  const back = (x) => { x = clamp(x); const k = 1.9; return 1 + (k + 1) * Math.pow(x - 1, 3) + k * Math.pow(x - 1, 2); };   // a little overshoot
  let ACC = [10, 132, 255], INK = [29, 29, 31];

  function color(css, fallback) {
    const p = document.createElement("i"); p.style.color = css; p.style.display = "none"; document.body.appendChild(p);
    const m = getComputedStyle(p).color.match(/[\d.]+/g); p.remove();
    return m && m.length >= 3 ? [+m[0], +m[1], +m[2]] : fallback;
  }
  function glow(c, x, y, r, col, a) {
    const g = c.createRadialGradient(x, y, 0, x, y, r);
    g.addColorStop(0, rgba(col, a)); g.addColorStop(1, rgba(col, 0));
    c.fillStyle = g; c.fillRect(x - r, y - r, r * 2, r * 2);
  }
  function capsule(c, x, y, w, h) {
    const r = Math.min(h / 2, w / 2); c.beginPath();
    c.moveTo(x + r, y); c.lineTo(x + w - r, y); c.arc(x + w - r, y + r, r, -Math.PI / 2, Math.PI / 2); c.lineTo(x + r, y + h); c.arc(x + r, y + r, r, Math.PI / 2, Math.PI * 1.5); c.closePath();
  }
  function backdrop(c, top, bottom) {   // a little window onto another world (the deep sea, a night sky)
    const g = c.createLinearGradient(0, 0, 0, SH); g.addColorStop(0, top); g.addColorStop(1, bottom);
    c.fillStyle = g; rounded(c, 0, 0, SW, SH, 18); c.fill();
  }
  function rounded(c, x, y, w, h, r) {
    c.beginPath(); c.moveTo(x + r, y); c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r); c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); c.closePath();
  }

  /* ------------------------------------------------------------------ the scenes
     Each scene: av = where the assistant sits ({x, y, s} in scene px), verb = its line while
     Anki can't say how far along it is, draw(c, st) with st.p = progress 0..1 (or null). */
  const SCENES = {
    pip: {
      verb: "Growing", av: { x: 6, y: 58, s: 62 },
      draw(c, st) {
        const g = 118, x0 = 62, x1 = SW - 16;
        c.lineCap = "round";
        c.strokeStyle = rgba(INK, 0.1); c.lineWidth = 2; c.beginPath(); c.moveTo(12, g); c.lineTo(SW - 12, g); c.stroke();
        const f = st.p == null ? (st.t / 2.8) % 1.3 : st.p, reach = clamp(f), fade = st.p == null && f > 1 ? 1 - (f - 1) / 0.3 : 1;
        const y = (x) => g - 16 - 15 * Math.sin((x - x0) / 30) * clamp((x - x0) / 34);
        const xe = x0 + (x1 - x0) * reach;
        c.globalAlpha = fade;
        c.strokeStyle = rgba(STEM, 1); c.lineWidth = 3; c.beginPath();
        for (let x = x0; x <= xe; x += 2) x === x0 ? c.moveTo(x, y(x)) : c.lineTo(x, y(x));
        c.stroke();
        for (let k = 0, x = x0 + 20; x < x1 - 4 && x <= xe; k++, x += 22) {   // leaves pop out as the vine passes
          const s = back((xe - x) / 16), up = k % 2 ? 1 : -1;
          c.save(); c.translate(x, y(x)); c.rotate(up * 0.75); c.scale(s, s);
          c.fillStyle = rgba(k % 2 ? LEAF : mix(LEAF, [255, 255, 255], 0.28), 1);
          c.beginPath(); c.ellipse(0, up * -7, 3.8, 7.5, 0, 0, TAU); c.fill(); c.restore();
        }
        if (reach > 0.03) {   // the bud at the tip opens into a flower at the end
          const open = clamp((reach - 0.9) / 0.1), ty = y(xe);
          if (open > 0) for (let i = 0; i < 5; i++) {
            const a = (i / 5) * TAU + st.t * 0.3;
            c.fillStyle = rgba(mix(PINK, [255, 255, 255], 0.35), 0.95);
            c.beginPath(); c.ellipse(xe + Math.cos(a) * 5 * open, ty + Math.sin(a) * 5 * open, 3.6 * open, 2.4 * open, a, 0, TAU); c.fill();
          }
          c.fillStyle = rgba(open > 0 ? AMBER : STEM, 1); c.beginPath(); c.arc(xe, ty, 2.6 + open, 0, TAU); c.fill();
        }
        c.globalAlpha = 1;
      },
    },

    drift: {
      verb: "Swimming through", av: { s: 60 }, moves: true,
      draw(c, st) {
        const sea = mix(ACC, CYAN, 0.4);
        backdrop(c, "#12325a", "#071426");
        for (let i = 0; i < 3; i++) {   // light falling through the water
          const x = 50 + i * 76 + Math.sin(st.t * 0.35 + i * 2) * 14;
          const g = c.createLinearGradient(0, 0, 0, SH);
          g.addColorStop(0, rgba(sea, 0.16)); g.addColorStop(1, rgba(sea, 0));
          c.fillStyle = g; c.beginPath(); c.moveTo(x - 10, 0); c.lineTo(x + 10, 0); c.lineTo(x + 34, SH); c.lineTo(x - 6, SH); c.closePath(); c.fill();
        }
        const yAt = (x) => 78 + 9 * Math.sin(x / 24 + 0.6), a = 30, b = SW - 30;
        const pos = st.p == null ? 0.5 + 0.36 * Math.sin(st.t * 0.55) : st.p, x = a + (b - a) * pos;
        c.lineCap = "round"; c.setLineDash([2, 6]); c.strokeStyle = "rgba(255,255,255,.22)"; c.lineWidth = 2;
        c.beginPath(); for (let u = a; u <= b; u += 3) u === a ? c.moveTo(u, yAt(u)) : c.lineTo(u, yAt(u)); c.stroke(); c.setLineDash([]);
        if (st.p != null && x > a + 1) {   // the way it has come, glowing
          const g = c.createLinearGradient(a, 0, x, 0); g.addColorStop(0, rgba(sea, 0.1)); g.addColorStop(1, rgba(sea, 0.95));
          c.strokeStyle = g; c.lineWidth = 3; c.beginPath(); for (let u = a; u <= x; u += 2) u === a ? c.moveTo(u, yAt(u)) : c.lineTo(u, yAt(u)); c.stroke();
        }
        st.bub = st.bub || []; st.bt = (st.bt || 0) + st.dt;
        if (st.bt > 0.32 && !reduce) { st.bt = 0; st.bub.push({ x: x + (Math.random() - 0.5) * 14, y: yAt(x) - 30, r: 1.5 + Math.random() * 2.2, l: 1 }); }
        st.bub = st.bub.filter((q) => (q.l -= st.dt * 0.45) > 0);
        c.lineWidth = 1.2;
        for (const q of st.bub) { q.y -= st.dt * 26; q.x += Math.sin(q.y / 8) * 0.25; c.strokeStyle = rgba(sea, 0.6 * q.l); c.beginPath(); c.arc(q.x, q.y, q.r, 0, TAU); c.stroke(); }
        st.place(x, yAt(x) - 30 + Math.sin(st.t * 2.2) * 3);
      },
    },

    lotus: {
      verb: "Blooming", av: { x: SW / 2 - 36, y: 22, s: 72 },
      draw(c, st) {
        const cx = SW / 2, cy = 98, water = mix(ACC, CYAN, 0.5);
        const g = c.createRadialGradient(cx, cy, 0, cx, cy, 124);
        g.addColorStop(0, rgba(water, 0.16)); g.addColorStop(1, rgba(water, 0));
        c.fillStyle = g; c.beginPath(); c.ellipse(cx, cy, 124, 28, 0, 0, TAU); c.fill();
        st.rip = st.rip || []; st.rt = (st.rt || 0) + st.dt;
        if (st.rt > 1.5 && !reduce) { st.rt = 0; st.rip.push(0); }
        st.rip = st.rip.map((r) => r + st.dt / 3).filter((r) => r < 1);
        c.lineWidth = 1.2;
        for (const r of st.rip) { c.strokeStyle = rgba(water, 0.5 * (1 - r)); c.beginPath(); c.ellipse(cx, cy, 22 + r * 100, 5 + r * 22, 0, 0, TAU); c.stroke(); }
        const N = 9;
        for (let i = 0; i < N; i++) {   // lily pads along the front of the pond; each blooms when reached
          const ang = Math.PI * (1 - i / (N - 1)), px = cx + Math.cos(ang) * 104, py = cy + 4 + Math.sin(ang) * 17;
          c.fillStyle = rgba(mix(LEAF, INK, 0.15), 0.6); c.beginPath(); c.ellipse(px, py, 9, 3.6, 0, 0.35, TAU - 0.35); c.lineTo(px, py); c.closePath(); c.fill();
          const k = st.p == null ? Math.pow(0.5 + 0.5 * Math.sin(st.t * 2.6 - i * 0.75), 3) : clamp(st.p * N - i);
          if (k > 0.02) {
            const s = st.p == null ? k : back(k);
            glow(c, px, py - 3, 9 * s, PINK, 0.35 * k);
            for (let j = 0; j < 5; j++) {
              const a = (j / 5) * TAU - Math.PI / 2;
              c.fillStyle = rgba(mix(PINK, [255, 255, 255], 0.3 + 0.2 * (j % 2)), 0.95);
              c.beginPath(); c.ellipse(px + Math.cos(a) * 2.6 * s, py - 3 + Math.sin(a) * 2 * s, 2.4 * s, 1.5 * s, a, 0, TAU); c.fill();
            }
          }
        }
      },
    },

    ember: {
      verb: "Gathering light", av: { x: 12, y: 32, s: 66 },
      draw(c, st) {
        const jx = 168, jy = 26, jw = 56, jh = 94, lv = st.p == null ? 0.34 + 0.06 * Math.sin(st.t * 1.4) : st.p;
        const warm = mix(AMBER, [200, 255, 120], 0.3);
        backdrop(c, "#1d1b3a", "#0b0d1c");
        st.sky = st.sky || Array.from({ length: 22 }, () => ({ x: Math.random() * SW, y: Math.random() * SH * 0.7, ph: Math.random() * 6 }));
        for (const q of st.sky) { c.fillStyle = `rgba(255,255,255,${0.15 + 0.25 * (0.5 + 0.5 * Math.sin(st.t * 1.6 + q.ph))})`; c.fillRect(q.x, q.y, 1.2, 1.2); }
        c.save(); rounded(c, jx, jy, jw, jh, 14); c.clip();
        c.fillStyle = "rgba(255,255,255,.05)"; c.fillRect(jx, jy, jw, jh);
        const top = jy + jh - jh * lv, g = c.createLinearGradient(0, top - 8, 0, jy + jh);
        g.addColorStop(0, rgba(warm, 0)); g.addColorStop(0.18, rgba(warm, 0.55)); g.addColorStop(1, rgba(AMBER, 0.85));
        c.fillStyle = g; c.fillRect(jx, top - 8, jw, jh);
        st.sp = st.sp || Array.from({ length: 14 }, () => ({ x: Math.random(), y: Math.random(), ph: Math.random() * 6 }));
        for (const q of st.sp) {
          const y = jy + jh - q.y * jh * lv; if (y < top) continue;
          glow(c, jx + 6 + q.x * (jw - 12), y, 4, [255, 240, 160], 0.4 + 0.4 * Math.sin(st.t * 3 + q.ph));
        }
        c.restore();
        c.strokeStyle = "rgba(255,255,255,.3)"; c.lineWidth = 1.5; rounded(c, jx, jy, jw, jh, 14); c.stroke();
        c.fillStyle = "rgba(255,255,255,.22)"; rounded(c, jx + 9, jy - 9, jw - 18, 8, 3); c.fill();
        c.strokeStyle = "rgba(255,255,255,.35)"; c.lineWidth = 2; c.beginPath(); c.moveTo(jx + 7, jy + 18); c.lineTo(jx + 7, jy + jh - 18); c.stroke();
        for (let i = 0; i < 5; i++) {   // fireflies carrying light from the swarm to the jar
          const u = (st.t * 0.38 + i / 5) % 1, x0 = 50, y0 = 60, x1 = jx + jw / 2, y1 = jy - 2, cx = (x0 + x1) / 2, cy = -14 + i * 4;
          const x = (1 - u) * (1 - u) * x0 + 2 * (1 - u) * u * cx + u * u * x1, y = (1 - u) * (1 - u) * y0 + 2 * (1 - u) * u * cy + u * u * y1;
          const a = Math.sin(u * Math.PI);
          glow(c, x, y, 6, warm, 0.7 * a); c.fillStyle = rgba([255, 245, 190], a); c.beginPath(); c.arc(x, y, 1.4, 0, TAU); c.fill();
        }
      },
    },

    dew: {
      verb: "Filling up", av: { x: SW / 2 - 25, y: -6, s: 50 },
      draw(c, st) {
        const bx = 84, by = 62, bw = 84, bh = 60, water = mix(ACC, CYAN, 0.45);
        const lv = st.p == null ? 0.3 + 0.03 * Math.sin(st.t * 1.6) : 0.04 + st.p * 0.9, surf = by + bh - bh * lv;
        st.dr = st.dr || []; st.rg = st.rg || []; st.dt0 = (st.dt0 || 0) + st.dt;
        if (st.dt0 > 0.95 && !reduce) { st.dt0 = 0; st.dr.push({ y: 40, v: 0 }); }
        for (const d of st.dr) { d.v += 420 * st.dt; d.y += d.v * st.dt; if (d.y >= surf - 2) { d.hit = true; st.rg.push(0); } }
        st.dr = st.dr.filter((d) => !d.hit); st.rg = st.rg.map((r) => r + st.dt * 1.4).filter((r) => r < 1);
        c.save(); rounded(c, bx, by, bw, bh, 16); c.clip();
        c.fillStyle = rgba(INK, 0.04); c.fillRect(bx, by, bw, bh);
        const g = c.createLinearGradient(0, surf, 0, by + bh); g.addColorStop(0, rgba(water, 0.55)); g.addColorStop(1, rgba(water, 0.85));
        c.fillStyle = g; c.beginPath(); c.moveTo(bx, by + bh);
        for (let x = bx; x <= bx + bw; x += 3) {
          let y = surf + 1.6 * Math.sin(x / 8 + st.t * 3);
          for (const r of st.rg) y += 3 * (1 - r) * Math.sin((x - SW / 2) / 5 - r * 12) * Math.exp(-Math.abs(x - SW / 2) / 20);
          c.lineTo(x, y);
        }
        c.lineTo(bx + bw, by + bh); c.closePath(); c.fill();
        c.restore();
        for (const r of st.rg) { c.strokeStyle = rgba(water, 0.6 * (1 - r)); c.lineWidth = 1.2; c.beginPath(); c.ellipse(SW / 2, surf, 6 + r * 30, 1.5 + r * 5, 0, 0, TAU); c.stroke(); }
        for (const d of st.dr) {   // a falling drop
          c.fillStyle = rgba(mix(water, [255, 255, 255], 0.15), 0.95);
          c.beginPath(); c.moveTo(SW / 2, d.y - 7); c.quadraticCurveTo(SW / 2 + 4.2, d.y, SW / 2, d.y + 3.2); c.quadraticCurveTo(SW / 2 - 4.2, d.y, SW / 2, d.y - 7); c.fill();
        }
        c.strokeStyle = rgba(INK, 0.22); c.lineWidth = 1.5; rounded(c, bx, by, bw, bh, 16); c.stroke();
        c.strokeStyle = "rgba(255,255,255,.5)"; c.lineWidth = 2; c.beginPath(); c.moveTo(bx + 8, by + 14); c.lineTo(bx + 8, by + bh - 14); c.stroke();
      },
    },

    orb: {
      verb: "Charging", av: { x: SW / 2 - 34, y: 32, s: 68 },
      draw(c, st) {
        const cx = SW / 2, cy = 66, rx = 108, ry = 30, at = (a) => [cx + Math.cos(a) * rx, cy + Math.sin(a) * ry];
        c.lineCap = "round"; c.strokeStyle = rgba(INK, 0.1); c.lineWidth = 2; c.beginPath(); c.ellipse(cx, cy, rx, ry, 0, 0, TAU); c.stroke();
        const a0 = -Math.PI / 2, span = st.p == null ? 1.1 : st.p * TAU, head = st.p == null ? st.t * 2.2 : a0 + span, from = st.p == null ? head - span : a0;
        const cols = [ACC, PINK, CYAN, ACC];
        for (let i = 0; i < 48; i++) {   // the charge, in the orb's own colours
          const u0 = i / 48, u1 = (i + 1) / 48, a = from + span * u0, b = from + span * u1;
          const k = u0 * (cols.length - 1), col = mix(cols[Math.floor(k)], cols[Math.min(cols.length - 1, Math.floor(k) + 1)], k % 1);
          const [x0, y0] = at(a), [x1, y1] = at(b);
          c.strokeStyle = rgba(col, st.p == null ? 0.15 + 0.85 * u0 : 0.95); c.lineWidth = 3; c.beginPath(); c.moveTo(x0, y0); c.lineTo(x1, y1); c.stroke();
        }
        const [hx, hy] = at(head); glow(c, hx, hy, 12, ACC, 0.65);
        for (let i = 0; i < 3; i++) {   // three lights orbit (they pass behind Nova)
          const a = st.t * (0.9 + i * 0.25) + i * 2.1, col = [ACC, PINK, CYAN][i];
          for (let j = 6; j >= 0; j--) { const [x, y] = at(a - j * 0.07); glow(c, x, y, 5 - j * 0.5, col, (0.7 * (7 - j)) / 7); }
        }
      },
    },

    pulse: {
      verb: "Listening", av: { x: 2, y: 36, s: 60 },
      draw(c, st) {
        const x0 = 70, x1 = SW - 10, cy = 66, end = st.p == null ? x1 : x0 + (x1 - x0) * st.p;
        c.lineCap = "round"; c.strokeStyle = rgba(INK, 0.1); c.lineWidth = 1.5; c.beginPath(); c.moveTo(x0, cy); c.lineTo(x1, cy); c.stroke();
        const wave = (x, ph) => {
          const u = (x - x0) / (x1 - x0), env = Math.sin(Math.PI * clamp(u * 1.04)) * (0.55 + 0.45 * Math.sin(st.t * 1.7 + u * 3));
          return cy + env * (20 * Math.sin(x / 7 - st.t * 6 + ph) + 8 * Math.sin(x / 3.1 + st.t * 4 + ph) * 0.6);
        };
        const g = c.createLinearGradient(x0, 0, x1, 0); g.addColorStop(0, rgba(ACC, 0.9)); g.addColorStop(1, rgba(PINK, 0.9));
        for (const [ph, w, a] of [[1.7, 1, 0.35], [0, 2.2, 1]]) {
          c.strokeStyle = g; c.globalAlpha = a; c.lineWidth = w; c.beginPath();
          for (let x = x0; x <= end; x += 1.5) x === x0 ? c.moveTo(x, wave(x, ph)) : c.lineTo(x, wave(x, ph));
          c.stroke();
        }
        c.globalAlpha = 1;
        if (st.p != null) glow(c, end, wave(end, 0), 10, PINK, 0.8);
      },
    },

    nebula: {
      verb: "Mapping the stars", av: { x: SW / 2 - 38, y: 28, s: 76 },
      draw(c, st) {
        const cx = SW / 2, cy = 66;
        if (!st.stars) {
          st.stars = Array.from({ length: 36 }, () => ({ x: Math.random() * SW, y: Math.random() * SH, r: 0.5 + Math.random(), ph: Math.random() * 6 }));
          st.dots = [];
          [[74, 17, 18], [94, 23, 24], [116, 29, 30]].forEach(([rx, ry, n], ring) => {
            for (let i = 0; i < n; i++) { const a = (i / n) * TAU + ring * 0.2; st.dots.push({ rx, ry, a, ring, order: ((a + Math.PI / 2) % TAU + TAU) % TAU }); }
          });
          st.dots.sort((p, q) => p.order - q.order);   // light them up clockwise from the top
        }
        for (const s of st.stars) { c.fillStyle = rgba(mix(INK, VIOLET, 0.4), 0.12 + 0.18 * (0.5 + 0.5 * Math.sin(st.t * 2 + s.ph))); c.beginPath(); c.arc(s.x, s.y, s.r, 0, TAU); c.fill(); }
        const lit = st.p == null ? -1 : st.p * st.dots.length, beam = st.t * 1.5 % TAU;
        st.dots.forEach((d, i) => {
          const x = cx + Math.cos(d.a) * d.rx, y = cy + Math.sin(d.a) * d.ry;
          let k;
          if (st.p == null) { const dist = Math.abs(((d.order - beam) % TAU + TAU + Math.PI) % TAU - Math.PI); k = clamp(1 - dist / 0.8); }
          else k = clamp(lit - i);
          const col = mix(ACC, VIOLET, d.ring / 2);
          if (k > 0.02) glow(c, x, y, 6, col, 0.6 * k);
          c.fillStyle = k > 0.02 ? rgba(mix(col, [255, 255, 255], 0.3), 0.4 + 0.6 * k) : rgba(INK, 0.18);
          c.beginPath(); c.arc(x, y, 1.2 + k, 0, TAU); c.fill();
        });
      },
    },

    mercury: {
      verb: "Pouring", av: { x: 14, y: 0, s: 60 },
      draw(c, st) {
        const tx = 24, ty = 94, tw = SW - 48, th = 24, pourX = 44;
        c.fillStyle = rgba(INK, 0.05); capsule(c, tx, ty, tw, th); c.fill();
        c.save(); capsule(c, tx + 3, ty + 3, tw - 6, th - 6); c.clip();
        const g = c.createLinearGradient(0, ty + 3, 0, ty + th - 3); CHROME.forEach((col, i) => g.addColorStop(i / (CHROME.length - 1), col));
        c.fillStyle = g;
        if (st.p == null) {   // a bead of chrome rolls back and forth, like a spirit level
          const bx = tx + tw / 2 + Math.sin(st.t * 1.3) * (tw / 2 - 30);
          capsule(c, bx - 22, ty + 3, 44, th - 6); c.fill();
        } else {
          const fx = tx + 3 + (tw - 6) * st.p, wob = 2.5 * Math.sin(st.t * 7);
          c.beginPath(); c.moveTo(tx, ty); c.lineTo(fx - 6, ty); c.quadraticCurveTo(fx + 6 + wob, ty + th / 2, fx - 6, ty + th); c.lineTo(tx, ty + th); c.closePath(); c.fill();
        }
        c.restore();
        c.strokeStyle = rgba(INK, 0.2); c.lineWidth = 1.5; capsule(c, tx, ty, tw, th); c.stroke();
        c.strokeStyle = "rgba(255,255,255,.55)"; c.lineWidth = 1.5; c.beginPath(); c.moveTo(tx + 14, ty + 4); c.lineTo(tx + tw - 14, ty + 4); c.stroke();
        st.dp = st.dp || []; st.dpt = (st.dpt || 0) + st.dt;
        if (st.dpt > 0.22 && !reduce && (st.p == null || st.p < 1)) { st.dpt = 0; st.dp.push({ y: 54, v: 40 }); }
        st.dp = st.dp.filter((d) => { d.v += 380 * st.dt; d.y += d.v * st.dt; return d.y < ty + 4; });
        for (const d of st.dp) { const r = c.createRadialGradient(pourX - 1, d.y - 1, 0, pourX, d.y, 3.4); r.addColorStop(0, "#ffffff"); r.addColorStop(1, "#8a93a6"); c.fillStyle = r; c.beginPath(); c.arc(pourX, d.y, 3, 0, TAU); c.fill(); }
      },
    },

    aura: {
      verb: "Tuning in", av: { x: SW / 2 - 30, y: 36, s: 60 },
      draw(c, st) {
        const cx = SW / 2, cy = 66, N = 44, r0 = 40, cols = [ACC, VIOLET, CORAL, AMBER, CYAN, ACC];
        c.lineCap = "round"; c.lineWidth = 3;
        for (let i = 0; i < N; i++) {
          const u = i / N, a = -Math.PI / 2 + u * TAU, k = u * (cols.length - 1), col = mix(cols[Math.floor(k)], cols[Math.min(cols.length - 1, Math.floor(k) + 1)], k % 1);
          let amp, on;
          if (st.p == null) { amp = 0.5 + 0.5 * Math.sin(st.t * 4 - i * 0.45); on = 1; }
          else { on = clamp((st.p - u) * N); amp = on ? 0.45 + 0.4 * Math.abs(Math.sin(st.t * 5 + i * 1.7)) : 0.12; }
          const len = 5 + 17 * amp, x0 = cx + Math.cos(a) * r0, y0 = cy + Math.sin(a) * r0 * 0.92, x1 = cx + Math.cos(a) * (r0 + len), y1 = cy + Math.sin(a) * (r0 + len) * 0.92;
          c.strokeStyle = on > 0.02 ? rgba(col, 0.35 + 0.6 * on) : rgba(INK, 0.12);
          c.beginPath(); c.moveTo(x0, y0); c.lineTo(x1, y1); c.stroke();
        }
      },
    },

    flux: {
      verb: "Weaving", av: { s: 54 }, moves: true,
      draw(c, st) {
        const cx = SW / 2, cy = 64, A = 108;
        const at = (u) => { const s = Math.sin(u), d = 1 + s * s; return [cx + (A * Math.cos(u)) / d, cy + (A * 1.25 * s * Math.cos(u)) / d]; };
        c.lineCap = "round"; c.strokeStyle = rgba(INK, 0.1); c.lineWidth = 2; c.beginPath();
        for (let u = 0; u <= TAU + 0.01; u += 0.05) { const [x, y] = at(u); u === 0 ? c.moveTo(x, y) : c.lineTo(x, y); } c.stroke();
        const head = st.p == null ? st.t * 1.5 : st.p * TAU, len = st.p == null ? 2 : head, cols = [ACC, VIOLET, CYAN, PINK];
        const steps = Math.max(2, Math.ceil(len / 0.04));
        for (let i = 0; i < steps; i++) {   // the woven ribbon, in Flux's colours
          const u0 = head - len + (len * i) / steps, u1 = head - len + (len * (i + 1)) / steps, f = i / steps;
          const k = ((st.p == null ? f : u0 / TAU) * (cols.length - 1)), col = mix(cols[Math.floor(k) % cols.length], cols[(Math.floor(k) + 1) % cols.length], k % 1);
          const [x0, y0] = at(u0), [x1, y1] = at(u1);
          c.strokeStyle = rgba(col, st.p == null ? 0.1 + 0.9 * f : 0.95); c.lineWidth = 3.5; c.beginPath(); c.moveTo(x0, y0); c.lineTo(x1, y1); c.stroke();
        }
        const [hx, hy] = at(head); glow(c, hx, hy, 14, ACC, 0.5);
        st.place(hx, hy);
      },
    },
  };

  /* ------------------------------------------------------------------ the card */
  let card = null, kind = "pip", scene = SCENES.pip, st = null, cv = null, ctx = null, avEl = null, raf = 0, last = 0, target = null, longT = 0, sentH = 0;
  function tidy(s) { return String(s || "").replace(/\.\.\.$/, "…").replace(/\n+/g, " · ").trim(); }
  function size() {
    const dpr = Math.min(2, devicePixelRatio || 1);
    cv.width = Math.round(SW * dpr); cv.height = Math.round(SH * dpr);
    ctx.setTransform(cv.width / SW, 0, 0, cv.height / SH, 0, 0);
  }
  function frame(now) {
    raf = 0;
    if (!card || !card.classList.contains("on")) return;
    const dt = Math.min(0.05, (now - (last || now)) / 1000); last = now;
    st.dt = reduce ? 0 : dt; st.t += st.dt;
    if (target == null) st.p = null;
    else st.p = st.p == null ? target : st.p + (target - st.p) * (1 - Math.exp(-dt * 7));   // progress glides, never jumps
    ctx.clearRect(0, 0, SW, SH);
    try { scene.draw(ctx, st); } catch (e) { /* a drawing problem never blocks the card */ }
    if (!reduce || !st.drawn) { st.drawn = true; raf = requestAnimationFrame(frame); }
  }
  function kick() { if (!raf) { last = 0; raf = requestAnimationFrame(frame); } }
  // The height the card needs for what it shows now: its content's layout height plus its border (layout
  // sizes, so the opening zoom doesn't skew it; whole pixels by design, see loader.css).
  function measure(opening) {
    const h = card.querySelector(".ld-body").offsetHeight + (card.offsetHeight - card.clientHeight);
    if (!opening && h === sentH) return;
    sentH = h;
    if (typeof pycmd === "function") pycmd(`lumen:loader:h:${h}:${opening ? 1 : 0}`);
  }

  window.lumenLoader = {
    init(a) {
      kind = SCENES[a.avatar] ? a.avatar : "pip"; scene = SCENES[kind];
      window.LUMEN = window.LUMEN || {};
      LUMEN.assistant = { avatar: a.avatar, name: a.name };
      ACC = color("var(--l-accent)", ACC); INK = color("var(--l-text)", INK);
      const av = scene.av, s = av.s;
      document.body.innerHTML = `<div class="ld-card" role="progressbar" aria-busy="true" aria-valuemin="0" aria-valuemax="100">
        <div class="ld-frost"></div><div class="ld-tint"></div>
        <div class="ld-body"><div class="ld-scene ld-${kind}"><canvas></canvas>
          <div class="ld-av" style="width:${s}px;height:${s}px;${scene.moves ? "left:0;top:0" : `left:${av.x}px;top:${av.y}px`}">${window.LumenAvatars ? LumenAvatars.wrap(kind, s, "busy") : ""}</div></div>
          <div class="ld-label">Working…</div><div class="ld-sub"></div><div class="ld-hint">Esc to cancel</div></div></div>`;
      card = document.querySelector(".ld-card");
      cv = card.querySelector("canvas"); ctx = cv.getContext("2d"); size();
      avEl = card.querySelector(".ld-av");
      st = { t: 0, dt: 0, p: null, place: (x, y) => { avEl.style.transform = `translate(${(x - s / 2).toFixed(1)}px, ${(y - s / 2).toFixed(1)}px)`; } };
      if (scene.moves) st.place(SW / 2, SH / 2);
    },
    set(d) {
      if (!card) return;
      if (d.hide) { card.classList.remove("on", "long"); clearTimeout(longT); return; }
      if (d.h != null) card.style.minHeight = `${+d.h || 0}px`;   // the window's height for the card (it may keep a little room)
      if (d.m != null) {   // room around the card for its shadow (only where the window is see-through)
        document.documentElement.style.setProperty("--ld-m", `${+d.m || 0}px`);
        document.documentElement.classList.toggle("ld-float", +d.m > 0);
      }
      if (d.bg !== undefined) {
        const f = card.querySelector(".ld-frost");
        f.style.backgroundImage = d.bg ? `url("${d.bg}")` : "none";
        card.classList.toggle("solid", !d.bg);   // nothing to see through: a solid card
      }
      if (d.label != null) card.querySelector(".ld-label").textContent = tidy(d.label) || "Working…";
      if (d.label === "Stopping…") card.classList.remove("long");
      if (d.max != null) {
        const max = +d.max || 0;
        target = max > 0 ? clamp((+d.value || 0) / max) : null;
        const sub = card.querySelector(".ld-sub");
        if (target == null) { sub.textContent = `${scene.verb}…`; card.removeAttribute("aria-valuenow"); }
        else { const pc = Math.round(target * 100); sub.textContent = `${pc}%`; card.setAttribute("aria-valuenow", pc); }
      }
      if (d.show || d.label != null || d.max != null) measure(!!d.show);
      if (d.show) {
        ACC = color("var(--l-accent)", ACC); INK = color("var(--l-text)", INK);   // the theme may have changed since
        card.classList.add("on"); card.classList.remove("long");
        clearTimeout(longT); longT = setTimeout(() => card.classList.add("long"), 2500);   // "Esc to cancel" once it's taking a while
        if (st) { st.p = target; st.drawn = false; }
        requestAnimationFrame(() => requestAnimationFrame(() => typeof pycmd === "function" && pycmd("lumen:loader:drawn")));   // this opening is on screen
        if (!reduce) card.animate([{ opacity: 0, transform: "scale(.94)", filter: "blur(6px)" }, { opacity: 1, transform: "none", filter: "blur(0)" }],
          { duration: 260, easing: "cubic-bezier(.2,.9,.25,1)" });
      }
      kick();
    },
  };
})();
