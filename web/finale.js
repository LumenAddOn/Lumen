/* Your assistant's congratulations when you finish a deck.
   Your assistant rises to centre stage and a ring sweeps round it and closes, like a finished
   activity ring. On that beat it celebrates in its own way:
     Pip hops and flips in a flurry of leaves · Drift jets up through bubbles ·
     Lotus twirls into bloom and spills petals · Ember's fireflies dance and scatter ·
     Dew bounces and splashes · Nova flares out stars · Echo cheers in rings of sound ·
     Atlas tips its globe and showers stars · Mercury bounces into chrome beads ·
     Aura flares a rainbow · Flux spins out ribbons.
   A glass note says what you did; then your assistant flies home and the games open.
   Click or press a key to skip ahead: Space and Enter go on to the games (when they're on); 1 to 4, U
   and Esc skip them and go back to your decks, so a remote that answers with those keys never lands
   in a game. Nothing reacts in the first 0.8 s (a key still held from the last card doesn't count).
   lumenFinale({kind, title, sub, games, compact, buddy})
   window.__lumenFinaleSkip(games) ends it from a remote (remote_actions.py); Lumen also hears
   "lumen:remote:flag:finale:1" while it's up and ":0" when it's done. */
(function () {
  if (window.lumenFinale) return;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const M = () => (window.LUMEN && window.LUMEN.motion) || 1;
  const ms = (x) => (window.lumenMs ? window.lumenMs(x) : x);
  const TAU = Math.PI * 2;
  const PINK = [255, 79, 216], CYAN = [56, 245, 208], VIOLET = [139, 92, 246], AMBER = [255, 170, 80], CORAL = [255, 75, 110];
  const WHITE = [255, 255, 255];
  const rgba = (c, a) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${a})`;
  const mix = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
  const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
  const rnd = (a, b) => a + Math.random() * (b - a);
  function color(css, fallback) {
    const p = document.createElement("i"); p.style.color = css; p.style.display = "none"; document.body.appendChild(p);
    const m = getComputedStyle(p).color.match(/[\d.]+/g); p.remove();
    return m && m.length >= 3 ? [+m[0], +m[1], +m[2]] : fallback;
  }

  const CSS = `
  .lf-scrim { position: fixed; inset: 0; z-index: 9986; opacity: 0; background: rgba(8,10,18,.28);
    -webkit-backdrop-filter: blur(4px) saturate(120%); backdrop-filter: blur(4px) saturate(120%); }
  .lf-cv { position: fixed; inset: 0; z-index: 9991; width: 100vw; height: 100vh; pointer-events: none; }
  .lf-banner { position: fixed; left: 50%; z-index: 9992; transform: translateX(-50%); box-sizing: border-box; display: flex; align-items: center; gap: 12px;
    width: max-content; max-width: min(460px, calc(100vw - 32px)); padding: 12px 22px; border-radius: 20px; text-align: left; cursor: default; user-select: none;
    font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Inter", "Segoe UI", system-ui, sans-serif; color: var(--l-text, #1d1d1f);
    /* the dim behind it already blurs the page, so the note needs no blur of its own: one layer of frost, and cheap to draw */
    background: var(--l-glass-thick, rgba(255,255,255,.86)); border: 1px solid var(--l-border, rgba(0,0,0,.08));
    box-shadow: var(--l-glass-shadow-lg, 0 30px 80px rgba(0,0,0,.26)); }
  .lf-banner .lf-tx { display: flex; flex-direction: column; gap: 3px; min-width: 0; text-align: center; }
  .lf-banner .lf-tx b { font-size: 19px; font-weight: 720; letter-spacing: -0.02em; line-height: 1.2; color: var(--l-text, #1d1d1f); text-wrap: balance;
    display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; }
  .lf-banner .lf-tx span { font-size: 13.5px; color: var(--l-text-2, #6e6e73); font-variant-numeric: tabular-nums; }
  .lf-banner .lf-ic { flex: none; width: 34px; height: 34px; }
  .lf-banner .lf-ic svg { width: 100%; height: 100%; display: block; }`;

  /* ---------------------------------------------------------------- each assistant's act
     fig: keyframes for the assistant's figure; type/n/cols: its burst; aim "up" throws a crown. */
  function acts(A) {
    const sea = mix(A, CYAN, 0.4), water = mix(A, CYAN, 0.5);
    return {
      pip: { dur: 1000, origin: "50% 60%", type: "leaf", n: 22, cols: [[95, 211, 141], [123, 224, 163], [63, 174, 106], [255, 212, 59]], easing: "linear",
        fig: [{ transform: "translateY(0) rotate(0deg) scale(1,1)", easing: "ease-in-out" }, { transform: "translateY(0) rotate(0deg) scale(1.1,.88)", offset: 0.12, easing: "cubic-bezier(.2,.6,.35,1)" },
          { transform: "translateY(-40%) rotate(180deg) scale(1,1)", offset: 0.5, easing: "cubic-bezier(.55,0,.8,.4)" }, { transform: "translateY(0) rotate(360deg) scale(1.1,.9)", offset: 0.86, easing: "cubic-bezier(.2,.8,.3,1)" },
          { transform: "translateY(0) rotate(360deg) scale(1,1)" }] },
      drift: { dur: 1200, origin: "50% 35%", type: "bubble", n: 22, cols: [sea, CYAN, WHITE], easing: "linear",
        fig: [{ transform: "translateY(0) scale(1,1)", easing: "ease-in-out" }, { transform: "translateY(0) scale(1.12,.84)", offset: 0.12, easing: "cubic-bezier(.2,.6,.35,1)" },
          { transform: "translateY(-16%) scale(.9,1.14)", offset: 0.3, easing: "ease-in-out" }, { transform: "translateY(-8%) scale(1.08,.9)", offset: 0.45, easing: "cubic-bezier(.2,.6,.35,1)" },
          { transform: "translateY(-26%) scale(.92,1.12)", offset: 0.65, easing: "ease-in-out" }, { transform: "translateY(0) scale(1,1)" }] },
      lotus: { dur: 1400, origin: "50% 50%", type: "petal", n: 24, cols: [mix(PINK, WHITE, 0.35), mix(PINK, WHITE, 0.6), mix(A, PINK, 0.55)], easing: "cubic-bezier(.4,0,.2,1)",
        fig: [{ transform: "rotate(0deg) scale(1)" }, { transform: "rotate(180deg) scale(1.16)", offset: 0.5 }, { transform: "rotate(345deg) scale(.98)", offset: 0.85 },
          { transform: "rotate(360deg) scale(1)" }] },
      ember: { dur: 1400, origin: "50% 50%", type: "glow", n: 26, cols: [[255, 196, 90], [190, 255, 120], [255, 240, 160]], easing: "ease-in-out",
        fig: [{ transform: "translate(0,0) scale(1)" }, { transform: "translate(6%,-4%) scale(1.06)", offset: 0.25 }, { transform: "translate(0,-6%) scale(1.08)", offset: 0.5 },
          { transform: "translate(-6%,-4%) scale(1.06)", offset: 0.75 }, { transform: "translate(0,0) scale(1)" }] },
      dew: { dur: 900, origin: "50% 84%", type: "droplet", n: 20, cols: [water, mix(water, WHITE, 0.35)], aim: "up", easing: "linear",
        fig: [{ transform: "translateY(0) scale(1,1)", easing: "ease-in-out" }, { transform: "translateY(0) scale(1.2,.8)", offset: 0.13, easing: "cubic-bezier(.2,.6,.35,1)" }, { transform: "translateY(-24%) scale(.9,1.12)", offset: 0.42, easing: "cubic-bezier(.55,0,.8,.4)" },
          { transform: "translateY(0) scale(1.12,.9)", offset: 0.7, easing: "cubic-bezier(.2,.8,.3,1)" }, { transform: "translateY(0) scale(.98,1.02)", offset: 0.85, easing: "ease-in-out" }, { transform: "translateY(0) scale(1,1)" }] },
      orb: { dur: 900, origin: "50% 50%", type: "glint", n: 26, cols: [A, PINK, CYAN, VIOLET], easing: "linear",
        fig: [{ transform: "scale(1)", easing: "ease-in-out" }, { transform: "scale(.94)", offset: 0.2, easing: "cubic-bezier(.2,.6,.35,1)" }, { transform: "scale(1.18)", offset: 0.45, easing: "ease-in-out" }, { transform: "scale(.97)", offset: 0.7, easing: "ease-in-out" },
          { transform: "scale(1.03)", offset: 0.85, easing: "cubic-bezier(.2,.8,.3,1)" }, { transform: "scale(1)" }] },
      pulse: { dur: 900, origin: "50% 50%", type: "dot", n: 20, cols: [A, PINK, CYAN, VIOLET], rings: 3, easing: "linear",
        fig: [{ transform: "scale(1)", easing: "cubic-bezier(.2,.6,.35,1)" }, { transform: "scale(1.1)", offset: 0.12, easing: "ease-in-out" }, { transform: "scale(1)", offset: 0.3, easing: "cubic-bezier(.2,.6,.35,1)" }, { transform: "scale(1.14)", offset: 0.42, easing: "ease-in-out" },
          { transform: "scale(1)", offset: 0.6, easing: "cubic-bezier(.2,.6,.35,1)" }, { transform: "scale(1.07)", offset: 0.72, easing: "ease-in-out" }, { transform: "scale(1)" }] },
      nebula: { dur: 1100, origin: "50% 50%", type: "star", n: 26, cols: [CYAN, A, PINK, VIOLET, WHITE], easing: "ease-in-out",
        fig: [{ transform: "rotate(0deg) scale(1)" }, { transform: "rotate(-10deg) scale(1.08)", offset: 0.3 }, { transform: "rotate(8deg) scale(1.08)", offset: 0.6 },
          { transform: "rotate(-3deg) scale(1.02)", offset: 0.82 }, { transform: "rotate(0deg) scale(1)" }] },
      mercury: { dur: 900, origin: "50% 86%", type: "bead", n: 18, cols: [WHITE], aim: "up", easing: "linear",
        fig: [{ transform: "translateY(0) scale(1,1)", easing: "ease-in-out" }, { transform: "translateY(0) scale(1.22,.78)", offset: 0.13, easing: "cubic-bezier(.2,.6,.35,1)" }, { transform: "translateY(-22%) scale(.9,1.12)", offset: 0.42, easing: "cubic-bezier(.55,0,.8,.4)" },
          { transform: "translateY(0) scale(1.14,.88)", offset: 0.7, easing: "cubic-bezier(.2,.8,.3,1)" }, { transform: "translateY(0) scale(.98,1.02)", offset: 0.85, easing: "ease-in-out" }, { transform: "translateY(0) scale(1,1)" }] },
      aura: { dur: 1000, origin: "50% 50%", type: "streak", n: 26, cols: [A, VIOLET, CORAL, AMBER, CYAN], easing: "cubic-bezier(.4,0,.2,1)",
        fig: [{ transform: "rotate(0deg) scale(1)" }, { transform: "rotate(180deg) scale(1.14)", offset: 0.5 }, { transform: "rotate(350deg) scale(.98)", offset: 0.85 },
          { transform: "rotate(360deg) scale(1)" }] },
      flux: { dur: 1100, origin: "50% 50%", type: "ribbon", n: 24, cols: [A, VIOLET, CYAN, PINK], easing: "cubic-bezier(.45,0,.2,1)",
        fig: [{ transform: "rotate(0deg) scale(1)" }, { transform: "rotate(200deg) scale(1.1)", offset: 0.5 }, { transform: "rotate(360deg) scale(1)" }] },
    };
  }
  // how each kind of particle moves: speed px/s, gravity px/s², drag /s, life s, size px, spin rad/s
  const PHYS = {
    leaf: { v: [260, 520], g: 260, drag: 1.6, life: [0.9, 1.3], size: [7, 11], spin: 4 },
    bubble: { v: [120, 320], g: -320, drag: 1.2, life: [0.9, 1.2], size: [5, 11], spin: 0 },
    petal: { v: [220, 460], g: 140, drag: 1.4, life: [1.0, 1.4], size: [9, 14], spin: 2 },
    glow: { v: [160, 420], g: 0, drag: 1.0, life: [1.0, 1.6], size: [10, 18], spin: 0 },
    droplet: { v: [380, 640], g: 1400, drag: 0.4, life: [0.7, 1.0], size: [5, 9], spin: 0 },
    glint: { v: [240, 560], g: 0, drag: 1.6, life: [0.7, 1.1], size: [9, 15], spin: 3 },
    dot: { v: [260, 520], g: 300, drag: 1.2, life: [0.7, 1.0], size: [4, 7], spin: 0 },
    star: { v: [200, 480], g: 120, drag: 1.3, life: [0.9, 1.3], size: [8, 13], spin: 2.5 },
    bead: { v: [400, 680], g: 1400, drag: 0.4, life: [0.7, 1.0], size: [5, 10], spin: 0 },
    streak: { v: [360, 700], g: 0, drag: 1.8, life: [0.6, 0.9], size: [10, 16], spin: 0 },
    ribbon: { v: [260, 540], g: 200, drag: 1.4, life: [0.9, 1.3], size: [10, 16], spin: 5 },
    confetti: { v: [280, 560], g: 600, drag: 1.2, life: [0.9, 1.3], size: [6, 10], spin: 6 },
  };
  function star(c, n, r, ri) {
    c.beginPath();
    for (let i = 0; i < n * 2; i++) { const a = (i / (n * 2)) * TAU - Math.PI / 2, rr = i % 2 ? ri : r; i ? c.lineTo(Math.cos(a) * rr, Math.sin(a) * rr) : c.moveTo(Math.cos(a) * rr, Math.sin(a) * rr); }
    c.closePath();
  }
  function drawP(c, p, a) {
    const s = p.s;
    c.save(); c.globalAlpha = a; c.translate(p.x, p.y);
    switch (p.t) {
      case "leaf":
        c.rotate(p.r); c.fillStyle = rgba(p.c, 1); c.beginPath(); c.ellipse(0, 0, s * 0.42, s, 0, 0, TAU); c.fill();
        c.strokeStyle = rgba(mix(p.c, [0, 0, 0], 0.3), 0.55); c.lineWidth = 1; c.beginPath(); c.moveTo(0, -s * 0.8); c.lineTo(0, s * 0.8); c.stroke(); break;
      case "bubble":
        c.strokeStyle = rgba(p.c, 0.85); c.lineWidth = 1.4; c.beginPath(); c.arc(0, 0, s / 2, 0, TAU); c.stroke();
        c.fillStyle = "rgba(255,255,255,.55)"; c.beginPath(); c.arc(-s * 0.16, -s * 0.16, s * 0.1, 0, TAU); c.fill(); break;
      case "petal":
        c.rotate(p.r); c.fillStyle = rgba(p.c, 1); c.beginPath(); c.moveTo(0, -s * 0.6);
        c.quadraticCurveTo(s * 0.45, 0, 0, s * 0.6); c.quadraticCurveTo(-s * 0.45, 0, 0, -s * 0.6); c.fill(); break;
      case "glow": {
        const b = 0.6 + 0.4 * Math.sin(p.age * 14 + p.seed), g = c.createRadialGradient(0, 0, 0, 0, 0, s);
        g.addColorStop(0, rgba(mix(p.c, WHITE, 0.5), b)); g.addColorStop(0.3, rgba(p.c, 0.7 * b)); g.addColorStop(1, rgba(p.c, 0));
        c.fillStyle = g; c.fillRect(-s, -s, s * 2, s * 2); break;
      }
      case "droplet":
        c.rotate(Math.atan2(p.vy, p.vx) + Math.PI / 2); c.fillStyle = rgba(p.c, 0.95); c.beginPath(); c.moveTo(0, -s);
        c.quadraticCurveTo(s * 0.62, s * 0.25, 0, s * 0.55); c.quadraticCurveTo(-s * 0.62, s * 0.25, 0, -s); c.fill(); break;
      case "glint":
        c.rotate(p.r); star(c, 4, s * 0.55, s * 0.12); c.fillStyle = rgba(p.c, 1); c.fill();
        c.fillStyle = "rgba(255,255,255,.9)"; c.beginPath(); c.arc(0, 0, s * 0.1, 0, TAU); c.fill(); break;
      case "dot":
        c.fillStyle = rgba(p.c, 1); c.beginPath(); c.arc(0, 0, s / 2, 0, TAU); c.fill(); break;
      case "star":
        c.rotate(p.r); star(c, 5, s * 0.55, s * 0.24); c.fillStyle = rgba(p.c, 1); c.fill(); break;
      case "bead": {
        const g = c.createRadialGradient(-s * 0.2, -s * 0.25, 0, 0, 0, s / 2);
        g.addColorStop(0, "#ffffff"); g.addColorStop(0.45, "#dfe6f5"); g.addColorStop(0.8, "#8a93a6"); g.addColorStop(1, "#4a5263");
        c.fillStyle = g; c.beginPath(); c.arc(0, 0, s / 2, 0, TAU); c.fill(); break;
      }
      case "streak": {
        c.rotate(Math.atan2(p.vy, p.vx)); const g = c.createLinearGradient(-s * 1.4, 0, s * 0.6, 0);
        g.addColorStop(0, rgba(p.c, 0)); g.addColorStop(1, rgba(p.c, 1));
        c.fillStyle = g; c.beginPath(); c.roundRect(-s * 1.4, -s * 0.14, s * 2, s * 0.28, s * 0.14); c.fill(); break;
      }
      case "ribbon":
        c.rotate(p.r); c.strokeStyle = rgba(p.c, 1); c.lineWidth = 2.4; c.lineCap = "round";
        c.beginPath(); c.moveTo(-s * 0.6, 0); c.quadraticCurveTo(0, -s * 0.55, s * 0.6, 0); c.stroke(); break;
      default:   // confetti
        c.rotate(p.r); c.fillStyle = rgba(p.c, 1); c.fillRect(-s * 0.5, -s * 0.3, s, s * 0.6);
    }
    c.restore();
  }

  let run = null;   // the celebration on screen (one at a time)

  // one line for screen readers: a polite live region that's already in the page, written a frame
  // later (a region inserted already filled usually isn't read)
  function announce(text) {
    let live = document.getElementById("lf-live");
    if (!live) {
      live = document.createElement("div"); live.id = "lf-live"; live.setAttribute("role", "status"); live.setAttribute("aria-live", "polite");
      live.style.cssText = "position:fixed;left:0;top:0;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap;";
      document.body.appendChild(live);
    }
    live.textContent = "";
    requestAnimationFrame(() => requestAnimationFrame(() => { live.textContent = text; }));
  }
  // how long the note stays once it's in: time to read it, in real milliseconds
  // (the motion setting is about animation speed, not reading speed)
  const readMs = (title, sub) => clamp(1200 + 28 * (title.length + sub.length), 2000, 3400);

  // a remote's Next, Back and friends (remote_actions.py): end the celebration, with or without the games
  window.__lumenFinaleSkip = function (games) { if (run && run.skip) { run.skip(games); return true; } return false; };

  window.lumenFinale = function (d) {
    if (run) run.end(true);
    d = d || {};
    if (!document.getElementById("lf-style")) { const st = document.createElement("style"); st.id = "lf-style"; st.textContent = CSS; document.head.appendChild(st); }
    const A = color("var(--l-accent)", [10, 132, 255]), GOOD = color("var(--l-good)", [52, 199, 89]);
    const mascot = window.lumenMascot, liveNow = mascot && mascot.live ? mascot.live() : null;
    const withBuddy = d.buddy !== false && !!liveNow && liveNow.shown;
    const wantGames = !!d.games;
    const title = d.title || "Deck complete", sub = d.sub || "", said = sub ? `${title}. ${sub}` : title, hold = readMs(title, sub);
    let handed = false, gamesOk = wantGames;
    const send = (on) => { if (window.pycmd) pycmd("lumen:finale:handoff:" + (on ? 1 : 0)); };
    const flag = (on) => { if (window.pycmd) pycmd("lumen:remote:flag:finale:" + (on ? 1 : 0)); };
    flag(true);

    // a second finish of the same deck today: a lighter touch in the corner
    if (d.compact) {
      if (withBuddy) mascot.react("celebrate", "Deck cleared! 🎉");
      if (window.lumenMoment) lumenMoment({ title, sub, icon: "check" });
      announce(said);
      // with games coming, leave the note up long enough to read before their sheet covers it
      setTimeout(() => { flag(false); send(wantGames); }, wantGames ? hold : ms(700));
      return;
    }

    let W = 0, H = 0, box = 0, cx = 0, cy = 0, R = 0, sc = 1, Z = 1;   // the stage, laid out for the window (layout())
    const act = (acts(A)[d.kind] || acts(A).pip);

    const scrim = document.createElement("div"); scrim.className = "lf-scrim";
    // reduced motion: nothing moves on stage, so there's no canvas at all, just the dim and the note
    const cv = reduce ? null : document.createElement("canvas");
    const banner = document.createElement("div"); banner.className = "lf-banner";
    const glyph = reduce;   // reduced motion: no ring sweeps on stage, so the note carries a closed one
    banner.innerHTML = (glyph ? `<span class="lf-ic"><svg viewBox="0 0 34 34"><circle cx="17" cy="17" r="14" fill="none" stroke="${rgba(GOOD, 1)}" stroke-width="4"/>` +
      `<path d="M11 17.5l4 4 8-9" fill="none" stroke="${rgba(GOOD, 1)}" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/></svg></span>` : "") +
      `<span class="lf-tx"><b></b><span></span></span>`;
    banner.querySelector("b").textContent = title;
    const subEl = banner.querySelector(".lf-tx span"); if (sub) subEl.textContent = sub; else subEl.remove();
    banner.style.visibility = "hidden";
    document.body.append(...[scrim, cv, banner].filter(Boolean));
    const c = cv ? cv.getContext("2d") : null;
    if (cv) cv.className = "lf-cv";
    // lay the stage out for the window; again if it's resized mid-celebration (your assistant's springs
    // read the centre every frame, so it glides to the new one)
    function layout() {
      W = innerWidth; H = innerHeight; box = clamp(0.22 * Math.min(W, H), 96, 200);
      cx = W / 2; cy = clamp(0.4 * H, box * 0.8 + 16, H - box * 1.2 - 90); R = box * 0.66; sc = box / 160; Z = box / 84;
      if (cv) {
        cv.style.width = W + "px"; cv.style.height = H + "px";   // sized in px: the bitmap never stretches
        // sharp, but never more than about 9 million pixels on a very large screen
        const dpr = Math.min(2, devicePixelRatio || 1, Math.sqrt(9e6 / (W * H)));
        cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
        c.setTransform(dpr, 0, 0, dpr, 0, 0);
      }
      // the note sits under the ring (or at the centre when there's no stage)
      banner.style.top = Math.min(H - 96, reduce ? cy - 30 : cy + R + 26) + "px";
    }
    layout();

    const t0 = performance.now(), m = M();
    let raf = 0, last = t0, beatAt = 0, inAt = 0, parts = [], waves = [], bannerIn = false, bannerAnim = null, ended = false, lifted = false;
    const ring = { show: 0, p: 0, v: 0, closed: false, flash: 0, good: 0, width: 0, wv: 0, out: 0 };
    // the assistant's flight to centre stage: X, Y and zoom as independent springs, from where it is right now
    const fl = withBuddy && !reduce ? { x: liveNow.cx, y: liveNow.cy, z: liveNow.z, vx: liveNow.vx || 0, vy: liveNow.vy || 0, vz: 0 } : null;
    const spr = (resp, damp) => { const rr = resp * m; return { k: Math.pow(TAU / rr, 2), c: (4 * Math.PI * damp) / rr }; };
    const SX = spr(0.52, 0.86), SY = spr(0.44, 0.86), SZ = spr(0.5, 0.86), SR = spr(0.62, 0.8), SW = spr(0.3, 0.5);

    // anticipation: a quick crouch before it leaves
    if (fl) {
      mascot.stage(fl.x, fl.y, fl.z);
      mascot.act([{ transform: "scale(1,1)" }, { transform: "scale(1.07,.92)", offset: 0.5 }, { transform: "scale(1,1)" }], { duration: 140 * m, origin: "50% 100%" });
    }

    function burst() {
      const type = withBuddy ? act.type : "confetti", ph = PHYS[type] || PHYS.confetti, n = withBuddy ? act.n : 28;
      const cols = withBuddy ? act.cols : [A, GOOD, PINK, AMBER];
      for (let i = 0; i < n; i++) {
        const a = act.aim === "up" && withBuddy ? -Math.PI / 2 + rnd(-1.05, 1.05) : (i / n) * TAU + rnd(-0.25, 0.25);
        const sp = rnd(ph.v[0], ph.v[1]) * sc;
        parts.push({ t: type, x: cx + Math.cos(a) * R, y: cy + Math.sin(a) * R, vx: Math.cos(a) * sp, vy: Math.sin(a) * sp, g: ph.g * sc, drag: ph.drag,
          r: rnd(0, TAU), vr: rnd(-ph.spin, ph.spin), s: rnd(ph.size[0], ph.size[1]) * Math.max(0.8, sc), c: cols[i % cols.length],
          age: 0, life: rnd(ph.life[0], ph.life[1]), seed: rnd(0, 9) });
      }
      if (act.rings && withBuddy) for (let k = 0; k < act.rings; k++) waves.push({ at: k * 0.09, p: 0, col: [A, PINK, CYAN][k % 3], from: 0.7, to: 1.8 });
      waves.push({ at: 0, p: 0, col: GOOD, from: 1, to: 1.75, thin: true });   // the shockwave of the ring closing
    }
    function beat() {
      ring.closed = true; ring.p = 1; ring.flash = 1; ring.wv += 9;   // it rings like a struck bell
      if (withBuddy) {
        if (mascot.cheer) mascot.cheer(1100);
        mascot.act(act.fig, { duration: act.dur * m, origin: act.origin, easing: act.easing });
      }
      burst();
    }
    function showBanner() {
      if (bannerIn || handed) return;
      bannerIn = true; banner.style.visibility = "";
      const dur = reduce ? 200 : ms(420);
      inAt = performance.now() + dur;
      bannerAnim = reduce ? banner.animate([{ opacity: 0 }, { opacity: 1 }], { duration: dur })
        : banner.animate([{ opacity: 0, transform: "translate(-50%, 10px) scale(.96)", filter: "blur(8px)" }, { opacity: 1, transform: "translate(-50%, 0) scale(1)", filter: "blur(0)" }],
          { duration: dur, easing: "cubic-bezier(.2,.9,.25,1)" });
      announce(said);
    }
    function lift() {
      const a = scrim.animate([{ opacity: getComputedStyle(scrim).opacity }, { opacity: 0 }], { duration: reduce ? 200 : ms(gamesOk ? 260 : 320), easing: "ease-out", fill: "forwards" });
      a.onfinish = () => { lifted = true; if (!cv) end(false); };   // with no canvas there's no frame loop to notice
    }
    function handoff(games) {
      if (handed) return;
      handed = true; gamesOk = wantGames && games;
      scrim.style.pointerEvents = banner.style.pointerEvents = "none";
      off();
      if (fl && mascot.flyHome) mascot.flyHome(fl.vx, fl.vy, null, fl.vz);
      if (bannerIn) {
        // leave from wherever the note is right now (it may still be arriving)
        if (bannerAnim && bannerAnim.playState === "running") { try { bannerAnim.commitStyles(); } catch (e) {} bannerAnim.cancel(); }
        banner.animate(reduce ? [{ opacity: 0 }] : [{ opacity: 0, transform: "translate(-50%, 8px)", filter: "blur(6px)" }],
          { duration: reduce ? 200 : ms(220), easing: "ease-in", fill: "forwards" });
      } else if (window.lumenMoment) {
        // skipped before the note arrived: what you did still gets said, in the lighter note up top
        lumenMoment({ title, sub, icon: "check" }); announce(said);
      }
      flag(false); send(gamesOk);
      // with games coming, the dim stays until their sheet is up (its own scrim takes over), else it lifts now
      if (gamesOk) { const t = performance.now(); (function wait() { if (document.querySelector(".lg") || performance.now() - t > 1500) lift(); else requestAnimationFrame(wait); })(); }
      else lift();
      // normally the frame loop ends it once everything has faded; this is only the safety net
      setTimeout(() => end(false), Math.max(2000, 1400 * m) + (gamesOk ? 1500 : 0) + 600);
    }

    // skip ahead: a key or click after 0.8 s (a key you were already pressing as the last card went
    // doesn't count). Space, Enter and other keys go on to the games, if they're on; 1 to 4 and U (the
    // keys that answer cards, so a remote's last press) and Esc skip the games, and 1 to 4 and U go back
    // to your decks. A press is always the celebration's own: it never reaches the page or your assistant
    // underneath, and a tap on your assistant skips at once.
    const grace = t0 + 800;
    const toDecks = () => { if (window.lumenLeave) lumenLeave(() => pycmd("decks"), "back"); else if (window.pycmd) pycmd("decks"); };
    function onKey(e) {
      if (handed || ["Shift", "Control", "Alt", "Meta"].includes(e.key)) return;
      e.preventDefault(); e.stopImmediatePropagation();   // the celebration's own, even in the first 0.8 s
      if (e.repeat || performance.now() < grace) return;
      if (e.key === "Escape") return handoff(false);
      if (!e.ctrlKey && !e.metaKey && !e.altKey && /^[1-4uU]$/.test(e.key)) { handoff(false); return toDecks(); }
      handoff(true);
    }
    function onPointer(e) {
      if (handed) return;
      e.preventDefault(); e.stopPropagation();
      if (performance.now() >= grace || (e.target && e.target.closest && e.target.closest(".lumen-pip"))) handoff(true);
    }
    let lay = 0;
    function onResize() { if (!lay) lay = requestAnimationFrame(() => { lay = 0; if (!ended) layout(); }); }
    addEventListener("keydown", onKey, true); addEventListener("pointerdown", onPointer, true); addEventListener("resize", onResize);
    function off() { removeEventListener("keydown", onKey, true); removeEventListener("pointerdown", onPointer, true); removeEventListener("resize", onResize); }

    function frame(now) {
      raf = 0;
      if (ended) return;
      const dt = Math.min(0.033, (now - last) / 1000); last = now;
      const t = (now - t0) / m;   // ms on the motion clock
      c.clearRect(0, 0, W, H);
      // the rise to centre stage
      if (fl && !handed) {
        for (let h = dt; h > 0; h -= 1 / 240) {
          const st = Math.min(h, 1 / 240), on = t > 60;
          const tx = on ? cx : fl.x, ty = on ? cy : fl.y, tz = on ? Z : fl.z;
          fl.vx += (-SX.k * (fl.x - tx) - SX.c * fl.vx) * st; fl.x += fl.vx * st;
          fl.vy += (-SY.k * (fl.y - ty) - SY.c * fl.vy) * st; fl.y += fl.vy * st;
          fl.vz += (-SZ.k * (fl.z - tz) - SZ.c * fl.vz) * st; fl.z += fl.vz * st;
        }
        mascot.pose(fl.x, fl.y, fl.z);
      }
      // the ring: its track fades in where your assistant is heading, then it sweeps round and closes
      if (t > 240) ring.show = Math.min(1, ring.show + dt / (0.2 * m));
      if (t > 240 && !ring.closed && !handed) {
        for (let h = dt; h > 0; h -= 1 / 240) { const st = Math.min(h, 1 / 240); ring.v += (-SR.k * (ring.p - 1) - SR.c * ring.v) * st; ring.p += ring.v * st; }
        if (ring.p >= 0.995) { beatAt = now; beat(); }
      }
      if (handed && !ring.closed) ring.show = Math.max(0, ring.show - dt / 0.2);
      if (ring.closed) {
        ring.good = Math.min(1, ring.good + dt / (0.24 * m)); ring.flash = Math.max(0, ring.flash - dt / (0.42 * m));
        for (let h = dt; h > 0; h -= 1 / 240) { const st = Math.min(h, 1 / 240); ring.wv += (-SW.k * ring.width - SW.c * ring.wv) * st; ring.width += ring.wv * st; }
        if (!bannerIn && !handed && now - beatAt > 160 * m) showBanner();
        if (!handed && bannerIn && now >= inAt + hold) handoff(true);   // read it, then carry on
      }
      if (handed) ring.out = Math.min(1, ring.out + dt / (0.26 * m));
      if (ring.show > 0.001 && ring.out < 1) {
        const col = mix(A, GOOD, ring.good), a = ring.show * (1 - ring.out), rr = R * (1 + 0.06 * ring.out), lw = 7 * sc * (1 + 0.32 * clamp(ring.width / 9, -1, 1));
        c.lineCap = "round";
        c.strokeStyle = rgba(A, 0.2 * a); c.lineWidth = lw; c.beginPath(); c.arc(cx, cy, rr, 0, TAU); c.stroke();
        if (ring.p > 0.002) {
          c.strokeStyle = rgba(col, a); c.beginPath(); c.arc(cx, cy, rr, -Math.PI / 2, -Math.PI / 2 + TAU * Math.min(1, ring.p)); c.stroke();
        }
        if (ring.flash > 0) {
          c.save(); c.globalCompositeOperation = "lighter"; c.strokeStyle = rgba(WHITE, 0.7 * ring.flash * a); c.lineWidth = lw * 1.6;
          c.beginPath(); c.arc(cx, cy, rr, 0, TAU); c.stroke(); c.restore();
        }
        if (!withBuddy && ring.closed) {   // no assistant on stage: a check draws into the ring
          const k = clamp((now - beatAt) / (220 * m), 0, 1), s = R * 0.5;
          c.strokeStyle = rgba(GOOD, a); c.lineWidth = lw * 0.9; c.lineJoin = "round"; c.beginPath();
          const pts = [[cx - s * 0.62, cy + s * 0.02], [cx - s * 0.14, cy + s * 0.5], [cx + s * 0.7, cy - s * 0.46]];
          c.moveTo(pts[0][0], pts[0][1]);
          if (k < 0.4) c.lineTo(pts[0][0] + (pts[1][0] - pts[0][0]) * (k / 0.4), pts[0][1] + (pts[1][1] - pts[0][1]) * (k / 0.4));
          else { c.lineTo(pts[1][0], pts[1][1]); const q = (k - 0.4) / 0.6; c.lineTo(pts[1][0] + (pts[2][0] - pts[1][0]) * q, pts[1][1] + (pts[2][1] - pts[1][1]) * q); }
          c.stroke();
        }
      }
      // rings of sound and the shockwave
      waves = waves.filter((w) => (w.p = Math.min(1.0001, w.p + (w.at > 0 ? 0 : dt / (0.62 * m))), (w.at = Math.max(0, w.at - dt)), w.p <= 1));
      for (const w of waves) {
        if (w.at > 0) continue;
        c.strokeStyle = rgba(w.col, (w.thin ? 0.5 : 0.65) * (1 - w.p)); c.lineWidth = (w.thin ? 2 : 3) * sc;
        c.beginPath(); c.arc(cx, cy, R * (w.from + (w.to - w.from) * w.p), 0, TAU); c.stroke();
      }
      // the burst
      parts = parts.filter((p) => (p.age += dt) < p.life);
      for (const p of parts) {
        const k = Math.exp(-p.drag * dt);
        p.vx *= k; p.vy = p.vy * k + p.g * dt;
        if (p.t === "glow") { const cu = 2.4 * Math.sin(p.age * 3 + p.seed); const vx = p.vx; p.vx = vx * Math.cos(cu * dt) - p.vy * Math.sin(cu * dt); p.vy = vx * Math.sin(cu * dt) + p.vy * Math.cos(cu * dt); }
        if (p.t === "bubble") p.vx += Math.sin(p.age * 6 + p.seed) * 40 * dt;
        p.x += p.vx * dt; p.y += p.vy * dt; p.r += p.vr * dt;
        const q = p.age / p.life;
        drawP(c, p, q < 0.8 ? 1 : 1 - (q - 0.8) / 0.2);
      }
      // all done: nothing left to draw and the dim has lifted
      if (handed && lifted && ring.out >= 1 && !parts.length && !waves.length) return end(false);
      raf = requestAnimationFrame(frame);
    }
    function end(now) {
      if (ended) return;
      ended = true; off(); cancelAnimationFrame(raf); cancelAnimationFrame(lay);
      if (now && !handed) { flag(false); send(false); if (fl && mascot.flyHome) mascot.flyHome(0, 0); }   // replaced by a newer one
      scrim.remove(); if (cv) cv.remove(); banner.remove();
      if (run && run.end === end) run = null;
    }
    run = { end, skip: (games) => { if (!handed && !ended) handoff(!!games); } };

    if (reduce) {
      // the gentle version: the dim and the note fade in together, your assistant cheers in its corner
      scrim.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 200, fill: "forwards" });
      showBanner();
      if (withBuddy && mascot.cheer) mascot.cheer(1600);
      setTimeout(() => { if (!handed && !ended) handoff(true); }, 200 + hold);
    } else {
      scrim.animate([{ opacity: 0 }, { opacity: 1 }], { duration: ms(300), easing: "ease-out", fill: "forwards" });
      raf = requestAnimationFrame(frame);
    }
  };
})();
