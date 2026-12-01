/* Pip: Lumen's study assistant.
   A small draggable critter that lives in a corner. Drag it anywhere; flick it
   and it's thrown (momentum projection) to the nearest corner on a spring.
   window.lumenMascot.react("happy" | "sad" | "celebrate" | "wave" | "think")
   Focus (focus.py sets window.LUMEN_FOCUS): your assistant never starts anything on its own. No reactions,
   lines or yawns; it stays where it is, still (it only blinks now and then), and still answers when you
   tap it, open its chat or ask it something (react(kind, line, {asked: true}), speak()).
*/
(function () {
function boot() {
  if (window.lumenMascot) return;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const SIZE = 84, MARGIN = 16;

  const svg = `
  <svg viewBox="0 0 120 124" width="${SIZE}" height="${SIZE}" aria-hidden="true">
    <defs>
      <radialGradient id="pipShine" cx="35%" cy="30%" r="70%">
        <stop offset="0" stop-color="#fff" stop-opacity=".55"/>
        <stop offset=".45" stop-color="#fff" stop-opacity="0"/>
      </radialGradient>
    </defs>
    <ellipse class="pip-shadow" cx="60" cy="116" rx="30" ry="5" fill="#000" opacity=".14"/>
    <g class="pip-all">
      <g class="pip-sprout">
        <path d="M60 36 C60 28 60 22 61 16" stroke="#3fae6a" stroke-width="3.2" stroke-linecap="round" fill="none"/>
        <path d="M61 18 C52 8 40 10 38 14 C44 22 54 22 61 18Z" fill="#5fd38d"/>
        <path d="M61 18 C68 6 82 7 84 11 C78 20 68 21 61 18Z" fill="#7be0a3"/>
      </g>
      <g class="pip-body">
        <path d="M60 34 C88 34 104 54 104 78 C104 102 86 112 60 112 C34 112 16 102 16 78 C16 54 32 34 60 34Z" fill="var(--l-accent, #0a84ff)"/>
        <path d="M60 34 C88 34 104 54 104 78 C104 102 86 112 60 112 C34 112 16 102 16 78 C16 54 32 34 60 34Z" fill="url(#pipShine)"/>
        <ellipse cx="38" cy="86" rx="7" ry="4.2" fill="#ff7aa2" opacity=".45"/>
        <ellipse cx="82" cy="86" rx="7" ry="4.2" fill="#ff7aa2" opacity=".45"/>
        <g class="pip-eyes">
          <ellipse class="pip-eye" cx="47" cy="74" rx="5" ry="6.5" fill="#15161a"/>
          <ellipse class="pip-eye" cx="73" cy="74" rx="5" ry="6.5" fill="#15161a"/>
          <circle cx="48.8" cy="71.5" r="1.7" fill="#fff"/>
          <circle cx="74.8" cy="71.5" r="1.7" fill="#fff"/>
        </g>
        <g class="pip-closed"><path d="M41 74 Q47 79 53 74" stroke="#15161a" stroke-width="3" stroke-linecap="round" fill="none"/><path d="M67 74 Q73 79 79 74" stroke="#15161a" stroke-width="3" stroke-linecap="round" fill="none"/></g>
        <path class="pip-mouth" d="M53 88 Q60 95 67 88" stroke="#15161a" stroke-width="2.6" stroke-linecap="round" fill="none"/>
      </g>
    </g>
  </svg>`;

  // which assistant: Pip, or one of the others chosen in Profile (web/avatars.js)
  let KIND = window.LumenAvatars ? LumenAvatars.current() : "pip";
  let NAME = window.LumenAvatars ? LumenAvatars.name() : "Pip";
  const el = document.createElement("div");
  el.className = "lumen-pip av-" + KIND;
  el.style.setProperty("--av-size", SIZE + "px");
  el.innerHTML = `<div class="pip-figure">${window.LumenAvatars ? LumenAvatars.markup(KIND) : svg}</div><div class="pip-bubble"></div><div class="pip-zzz"><i>z</i><i>z</i><i>Z</i></div><div class="pip-hit"></div>`;
  el.setAttribute("role", "img");
  el.setAttribute("aria-label", NAME + ", your study assistant");
  // personality (Profile → Your study assistant): how much your assistant moves while you study.
  // lively hops and cheers · balanced smiles and nods · quiet stays still. (Talking is separate: Python
  // decides when, every N cards; see moments.py.) Not "lumen-quiet": that class means a quiet page rebuild.
  const PERSONAS = ["lively", "balanced", "quiet"];
  const focused = () => window.LUMEN_FOCUS === true;
  let PERSONA = PERSONAS.includes(window.LUMEN && window.LUMEN.persona) ? window.LUMEN.persona : "balanced";
  const setPersonaClass = () => { PERSONAS.forEach((p) => el.classList.remove("p-" + p)); el.classList.add("p-" + PERSONA); };
  setPersonaClass();

  const css = document.createElement("style");
  css.textContent = `
  .lumen-pip { position: fixed; left: 0; top: 0; width: ${SIZE}px; height: ${SIZE}px; z-index: 9990;
    cursor: grab; touch-action: none; user-select: none; -webkit-user-select: none; will-change: transform; pointer-events: none; }
  /* only the figure takes clicks: a round area over its body. The square around it, the bubble and the
     z z z let clicks through to whatever is underneath (another add-on's button, say). */
  .lumen-pip .pip-hit { position: absolute; left: 13%; right: 13%; top: 12%; bottom: 5%; border-radius: 50%; pointer-events: auto; }
  .lumen-pip:active { cursor: grabbing; }
  .lumen-pip svg { overflow: visible; display: block; filter: drop-shadow(0 6px 10px rgba(0,0,0,.12)); }
  .lumen-pip .pip-all, .lumen-pip .pip-body { transform-box: fill-box; transform-origin: 50% 100%; }
  .lumen-pip .pip-sprout { transform-box: fill-box; transform-origin: 50% 100%; }   /* sways from the idle clock below */
  .lumen-pip .pip-eye { transform-box: fill-box; transform-origin: 50% 50%; }
  /* What your assistant says reads at the same size wherever it sits: the bubble is inside the figure, which is
     scaled down in the home screen's seat (to 0.69: its words were 8 px there), so every length in it is divided by
     that zoom (--pip-z, set with the transform in render()). --bx (nudged in from the window's edge) is in screen
     pixels too. It moves by left, not in the transform: a zoom changing under it never restarts the transition. */
  .lumen-pip .pip-bubble { --k: var(--pip-z, 1); position: absolute; bottom: calc(100% + 4px / var(--k)); left: calc(50% + var(--bx, 0px) / var(--k));
    transform: translate(-50%, calc(6px / var(--k))) scale(.9); transform-origin: calc(50% - var(--bx, 0px) / var(--k)) 100%;
    background: var(--l-glass, var(--l-surface-solid, #fff)); -webkit-backdrop-filter: var(--l-glass-blur, none); backdrop-filter: var(--l-glass-blur, none);
    color: var(--l-text, #111); border: 1px solid var(--l-border, rgba(0,0,0,.1));
    box-shadow: var(--l-glass-shadow, var(--l-shadow-lg)); border-radius: calc(14px / var(--k)); padding: calc(7px / var(--k)) calc(11px / var(--k));
    font: 600 calc(12px / var(--k))/1.2 -apple-system, system-ui, sans-serif;
    white-space: nowrap; opacity: 0; pointer-events: none; transition: opacity 180ms ease, transform 260ms cubic-bezier(.2,.9,.3,1.3); }
  .lumen-pip .pip-bubble.on { opacity: 1; transform: translate(-50%, 0) scale(1); }
  /* (hung under your assistant when it's up against the top) */
  .lumen-pip .pip-bubble.below { bottom: auto; top: calc(100% + 4px / var(--k)); transform: translate(-50%, calc(-6px / var(--k))) scale(.9);
    transform-origin: calc(50% - var(--bx, 0px) / var(--k)) 0; }
  .lumen-pip .pip-bubble.below.on { transform: translate(-50%, 0) scale(1); }
  .lumen-pip.hidden { display: none; }
  /* moods (by time of day) */
  .lumen-pip .pip-closed { display: none; }
  .lumen-pip .pip-eye { transition: transform 600ms cubic-bezier(.3,.8,.3,1); }
  .lumen-pip.mood-waking .pip-eye { transform: scaleY(.42); transform-origin: 50% 85%; }
  .lumen-pip.mood-calm .pip-eye { transform: scaleY(.78); transform-origin: 50% 80%; }
  .lumen-pip.mood-sleepy .pip-eyes { display: none; }
  .lumen-pip.mood-sleepy .pip-closed { display: inline; }
  .lumen-pip.perk .pip-eyes { display: inline !important; }
  .lumen-pip.perk .pip-closed { display: none !important; }
  .lumen-pip.cheer .pip-eyes { display: none !important; }
  .lumen-pip.cheer .pip-closed { display: inline !important; transform: scaleY(-1); transform-box: fill-box; transform-origin: 50% 50%; }
  .lumen-pip.perk .pip-eye { transform: none !important; }
  .lumen-pip.docked .pip-eyes { display: inline !important; }   /* (awake in a seat: the bar, the tour, the look around) */
  .lumen-pip.docked .pip-closed, .lumen-pip.docked .pip-zzz { display: none !important; }
  .lumen-pip .pip-zzz { position: absolute; right: -4px; top: -6px; pointer-events: none; display: none; font: 800 13px/1 -apple-system, system-ui, sans-serif; color: var(--l-accent, #4c9dff); }
  .lumen-pip.mood-sleepy:not(.perk) .pip-zzz { display: block; }
  .lumen-pip.staged .pip-zzz, .lumen-pip.staged .pip-bubble { display: none !important; }
  .lumen-pip .pip-zzz i { position: absolute; font-style: normal; opacity: 0; }   /* (floated by the idle clock below) */
  .lumen-pip .pip-zzz i:nth-child(2) { font-size: 15px; }
  .lumen-pip .pip-zzz i:nth-child(3) { font-size: 18px; }
  .lumen-pip.busy .pip-sprout { animation: pip-spin 1.1s cubic-bezier(.5,0,.5,1) infinite; }
  .lumen-pip.busy .pip-eye { transform: translateY(-2.5px) scaleY(.9) !important; }
  @keyframes pip-spin { 0% { transform: rotate(0); } 50% { transform: rotate(18deg); } 100% { transform: rotate(0); } }
  .lumen-pip .pip-bubble.long { white-space: normal; width: max-content; max-width: calc(240px / var(--k)); text-align: left; line-height: 1.35; font-weight: 550; }
  .lumen-pip.docked { cursor: default; }
  .pip-spark { position: fixed; width: 8px; height: 8px; border-radius: 2px; pointer-events: none; z-index: 9989; }
  .lumen-pip.p-quiet:not(.busy) .pip-sprout, .lumen-pip.p-quiet .pip-zzz i { animation: none; }
  .lumen-pip.p-quiet .pip-zzz i { opacity: .75; }
  @media (prefers-reduced-motion: reduce) { .lumen-pip .pip-sprout, .lumen-pip .pip-zzz i { animation: none; } .lumen-pip .pip-zzz i { opacity: .8; } }`;
  document.head.appendChild(css);
  document.body.appendChild(el);

  let all, body, eyes, mouth, sprout;
  const figure = el.querySelector(".pip-figure");
  function bindParts() {   // (re)find the avatar's parts, also after switching avatar
    all = el.querySelector(".pip-all");
    body = el.querySelector(".pip-body") || all;
    sprout = el.querySelector(".pip-sprout");   // Pip only
    eyes = el.querySelectorAll(".pip-eye");
    // abstract avatars have no mouth: a detached stand-in keeps the mouth code harmless
    mouth = el.querySelector(".pip-mouth") || document.createElementNS("http://www.w3.org/2000/svg", "path");
  }
  bindParts();
  const bubble = el.querySelector(".pip-bubble"), hit = el.querySelector(".pip-hit");
  const MOUTH = { smile: "M53 88 Q60 95 67 88", big: "M51 86 Q60 100 69 86 Z", frown: "M53 92 Q60 86 67 92", o: "M57 89 Q60 94 63 89 Q60 85 57 89Z" };

  /* ---------------- position: spring + momentum --------------------------- */
  // Critically damped default; a little bounce only after a flick (momentum).
  function spring(response, damping) {
    const k = Math.pow((2 * Math.PI) / response, 2);
    const c = (4 * Math.PI * damping) / response;
    return { k, c };
  }
  // Position + size are springs. Size lets Pip shrink into the home screen's
  // greeting slot and grow back out in the corner of other screens.
  const pos = { x: 0, y: 0, vx: 0, vy: 0, tx: 0, ty: 0, z: 1, vz: 0, tz: 1, s: spring(0.4, 1) };
  let corner = "br";
  try { corner = localStorage.getItem("lumen.pip.corner") || "br"; } catch (e) {}
  // On the home screen Pip lives beside the greeting (an empty .h-pip slot).
  let dockTo = null;   // a function returning a DOMRect while Pip sits in the ⌘K bar
  const slot = () => (dockTo ? { getBoundingClientRect: dockTo } : document.querySelector(".h-pip"));

  function cornerXY(c) {
    const W = innerWidth, H = innerHeight;
    return { x: c[1] === "l" ? MARGIN : W - SIZE - MARGIN, y: c[0] === "t" ? MARGIN + 30 : H - SIZE - MARGIN };
  }
  function homeXY() {
    const sl = slot(); if (!sl) return null;
    const r = sl.getBoundingClientRect(), z = r.width / SIZE;
    return { x: r.left, y: r.top, z };
  }
  let arrived = false;   // (placed on this screen by arrive(), or by the boot intro)
  function place(c, immediate) {
    if (staged) return;   // centre stage in the boot intro: resizes/scrolls don't move it
    // (nor before it has arrived: a resize as the bars change height, or a scroll, while the new screen is still being
    // built put it straight in its seat for a frame, and arrive() then took it back to glide there from its last spot)
    if (!arrived) return;
    const h = homeXY();
    const p = h || restXY(c);
    pos.tx = p.x; pos.ty = p.y; pos.tz = h ? h.z : 1;
    if (immediate) { pos.x = p.x; pos.y = p.y; pos.z = pos.tz; pos.vx = pos.vy = pos.vz = 0; render(); }
    else kick();
  }
  const movers = new Set();   // onMove(fn): things that sit beside your assistant (the chat) move with it
  let bubbleZ = 1;   // the zoom the bubble is counter-scaled by now (CSS above), only written when it changes
  function render() {
    el.style.transformOrigin = "0 0";
    el.style.transform = `translate3d(${pos.x}px, ${pos.y}px, 0) scale(${pos.z})`;
    const k = Math.round(Math.min(4, Math.max(0.3, pos.z || 1)) * 1000) / 1000;
    if (k !== bubbleZ) { bubbleZ = k; bubble.style.setProperty("--pip-z", String(k)); }
    movers.forEach((f) => { try { f(); } catch (e) {} });
  }
  // remember where Pip is, so the next screen can carry on from here
  function save() {
    try { localStorage.setItem("lumen.pip.last", JSON.stringify({ x: pos.x, y: pos.y, z: pos.z, t: Date.now() })); } catch (e) {}
  }
  // ...also as the page goes, however it goes (Anki's own keys and buttons too): after a while on one screen the spot
  // it landed on was too old to count, and the next screen dropped it in from above as if it were new
  addEventListener("pagehide", () => { if (!staged) save(); });

  let raf = 0, last = 0, dragging = false, landed = null, staged = false;
  let landCb = null, landFrom = 0;   // flyHome(…, onLand): called once it has (all but) arrived
  // A new screen draws a frame, then often none for a while (its own startup work: 170 to 230 ms on a slow computer),
  // and a step that long took Pip most of the way to its new spot unseen: from its corner to its seat in one frame.
  // So the first steps of a glide onto a new screen (newSteps) move on by at most two frames' worth each: the glide is
  // seen from its start, and only ends a little later.
  let newSteps = 0;
  function step(t) {
    let dt = Math.min(newSteps > 0 ? 1 / 30 : 0.25, (t - (last || t)) / 1000 || 1 / 60); last = t;
    if (newSteps > 0) newSteps--;
    // X, Y and size are independent springs so diagonal moves stay in sync;
    // small fixed sub-steps keep real-time speed even when frames are slow.
    while (dt > 0) {
      const h = Math.min(dt, 1 / 240); dt -= h;
      for (const [p, v, tg] of [["x", "vx", "tx"], ["y", "vy", "ty"], ["z", "vz", "tz"]]) {
        const a = -pos.s.k * (pos[p] - pos[tg]) - pos.s.c * pos[v];
        pos[v] += a * h; pos[p] += pos[v] * h;
      }
    }
    if (canIdle()) ambient(t);   // frames are being made anyway: the sway and breath ride along at full rate
    render();
    // a little squash the first time Pip reaches the ground after a drop
    if (landed === false && pos.y >= pos.ty && pos.vy > 120) {
      landed = true;
      if (!reduce) all.animate([{ transform: "scale(1,1)" }, { transform: "scale(1.16,.82)", offset: 0.35 }, { transform: "scale(.96,1.05)", offset: 0.7 }, { transform: "scale(1,1)" }],
        { duration: 380, easing: "ease-out" });
    }
    const done = Math.abs(pos.x - pos.tx) < 0.3 && Math.abs(pos.y - pos.ty) < 0.3 && Math.abs(pos.z - pos.tz) < 0.003 && Math.hypot(pos.vx, pos.vy) < 5;
    if (landCb && (done || (Math.hypot(pos.x - pos.tx, pos.y - pos.ty) < Math.max(1.5, landFrom * 0.012) && Math.hypot(pos.vx, pos.vy) < 30))) {
      const f = landCb; landCb = null; f();   // close enough to read as "arrived": the next thing can start
    }
    if (done) { pos.x = pos.tx; pos.y = pos.ty; pos.z = pos.tz; render(); raf = 0; last = 0; save(); idleNext(); return; }
    raf = requestAnimationFrame(step);
  }
  function kick() { if (!raf && !dragging) { last = 0; raf = requestAnimationFrame(step); } }

  /* ---------------- stay out of other add-ons' way ------------------------- */
  // AnKing's note types and other add-ons put buttons, badges and panels in the reviewer, often in the
  // bottom right corner, right where your assistant rests. The rules:
  // · An obstacle is something visible (its ancestors too: no opacity 0 or hidden parent) that isn't
  //   Lumen's: a control (link, button, field, select, summary, media with controls, iframe, label,
  //   [onclick], [role=button|link], or the element that sets a pointer cursor; its children inherit
  //   the cursor and don't count) or a positioned box (fixed, absolute, sticky) at least 4px each way.
  // · Not obstacles: Lumen's own pieces (OWN below), html, body, #qa, and anything bigger than 60% of
  //   the window both ways. Inside the card, anything wider than 60% is layout, not a control (the
  //   controls inside it are still found one by one), except links, buttons and fields, and fixed boxes.
  // · A control found by its rect (not under a sampled point) must be really there: the topmost thing
  //   at that spot is it or inside it (not clipped away by a scrolled or collapsed container).
  // · The resting spot is blocked when an obstacle overlaps it plus GAP (12px). Then, in order: slide
  //   along the same edge until just past it (up from a bottom corner, down from a top one), the other
  //   corner on that row, then the two corners on the other row (always below the top bar). The first
  //   clear spot wins. If you dragged your assistant to a corner yourself, the nearest clear spot wins
  //   instead (the smallest move). Nothing clear anywhere: the corner that covers least.
  // · The choice is kept per screen, as a corner plus an offset along its edge (so a resize keeps it),
  //   until the obstacle goes away; then it glides home. Glides use the usual critically damped spring,
  //   so a grab stops one mid-way. Reduced motion: it simply jumps.
  // · Looked for on arrival, a new card or any other page change (one MutationObserver), a resize, an
  //   image load, a finished transition, a click (at once: a pop-up you just opened) and when a scroll
  //   ends (a button may have scrolled under it). Never per frame: at most every 500 ms, backing off to
  //   4 s while the answer stays the same (a ticking timer on a card costs next to nothing). A pass
  //   samples elementsFromPoint on a 16px grid over each spot it tries, plus the page's controls by rect.
  // · Clicks: only the figure takes them (.pip-hit, a round area over its body); see the CSS above.
  const GAP = 12;
  // (Lumen's short class names only count where Lumen puts them, right under body, so another
  // add-on's ".tm" or ".lg" inside the card is still seen. Their children are Lumen's too.)
  const OWN = '.lumen-pip, .pip-spark, .h-pip, [id^="lumen"], [class^="lumen-"], [class*=" lumen-"], ' +
    'body > .lr, body > .lr-tip, body > .tm, body > .lg, body > [class^="lf-"], #lf-live, ' +
    '[class^="as-"], [class*=" as-"], #cc-root, [class^="cc-"], [class*=" cc-"], [class^="ob-"], [class*=" ob-"]';
  const HARD = 'a, button, input:not([type="hidden"]), select, textarea, video[controls], audio[controls]';   // a control at any width
  const SOFT = '[onclick], [role="button"], [role="link"], label, summary, iframe';   // in the card, wider than 60% is layout
  const CTRL = HARD + ", " + SOFT;
  let userCorner = false;   // you dragged it to this corner yourself
  try { userCorner = localStorage.getItem("lumen.pip.corner") != null; } catch (e) {}
  const SCREEN = (document.documentElement.className.match(/\blumen-(reviewer|overview|decks)\b/) || [0, "page"])[1];
  const AKEY = "lumen.pip.avoid." + SCREEN;
  // avoid: { from: your corner, c: the corner it rests by instead, dy: how far along that edge }
  let avoid = null, avoidGuess = false;
  try {
    const a = JSON.parse(localStorage.getItem(AKEY) || "null");
    if (a && /^[tb][lr]$/.test(a.from) && /^[tb][lr]$/.test(a.c) && isFinite(a.dy)) { avoid = a; avoidGuess = true; }   // last time's, until a look says otherwise
  } catch (e) {}
  let avoidKey = avoid ? avoid.from + avoid.c + avoid.dy : "";
  // Lumen's own (html and body carry lumen-* classes, so the walk stops below them)
  function ownNode(n) {
    if (n && n.nodeType !== 1) n = n.parentElement;
    if (n && el.contains(n)) return true;
    for (; n && n !== document.body && n !== document.documentElement; n = n.parentElement) if (n.matches(OWN)) return true;
    return false;
  }
  function restXY(c) {   // where your assistant rests on this screen: its corner, or the clear spot it moved to
    if (!avoid || avoid.from !== c) return cornerXY(c);
    const p = cornerXY(avoid.c), top = cornerXY("tl").y, bottom = cornerXY("bl").y;
    p.y = Math.max(top, Math.min(bottom, p.y + avoid.dy));
    return p;
  }
  function findSpot() {   // null: its own corner is clear
    const W = innerWidth, H = innerHeight, qa = document.getElementById("qa");
    const memo = new Map();
    let ctrls = null;
    function judge(n) {   // the obstacle's rect, or null
      if (memo.has(n)) return memo.get(n);
      let r = null;
      if (n.nodeType === 1 && n !== document.documentElement && n !== document.body && n !== qa && !ownNode(n)) {
        const b = n.getBoundingClientRect();
        if (b.width >= 4 && b.height >= 4 && !(b.width > W * 0.6 && b.height > H * 0.6)) {
          const cs = getComputedStyle(n);
          const seen = !n.checkVisibility || n.checkVisibility({ opacityProperty: true, visibilityProperty: true });   // a faded or hidden parent too
          if (seen && cs.visibility === "visible" && parseFloat(cs.opacity) > 0.05) {
            const live = cs.pointerEvents !== "none", at = cs.position;
            // the pointer cursor counts only where it starts: it's inherited, so a "tap anywhere" card
            // would otherwise make every paragraph inside it look like a control
            const pointer = live && cs.cursor === "pointer" && !(n.parentElement && getComputedStyle(n.parentElement).cursor === "pointer");
            const strong = (live && n.matches(HARD)) || at === "fixed";
            const loose = at === "absolute" || at === "sticky" || pointer || (live && n.matches(SOFT));
            if (strong || (loose && !(b.width > W * 0.6 && qa && qa.contains(n)))) r = b;
          }
        }
      }
      memo.set(n, r);
      return r;
    }
    function hits(x, y) {   // obstacles overlapping a resting spot (top-left x, y) plus GAP
      const L = Math.max(0, x - GAP), T = Math.max(0, y - GAP), R = Math.min(W, x + SIZE + GAP), B = Math.min(H, y + SIZE + GAP);
      const out = new Set();
      const over = (b) => b.left < R && b.right > L && b.top < B && b.bottom > T;
      const take = (n) => { const b = judge(n); if (b && over(b)) out.add(b); };
      // a control found by its rect must be really there: the topmost thing (not Lumen's) at the middle
      // of the part that overlaps is it or inside it, not a container that clips it away
      const there = (n, b) => {
        const px = Math.min(W - 1, Math.max(0, (Math.max(b.left, L) + Math.min(b.right, R)) / 2));
        const py = Math.min(H - 1, Math.max(0, (Math.max(b.top, T) + Math.min(b.bottom, B)) / 2));
        const top = document.elementsFromPoint(px, py).find((m) => !ownNode(m));
        return !!top && n.contains(top);
      };
      if (!ctrls) ctrls = Array.from(document.body.querySelectorAll(CTRL), (n) => [n, n.getBoundingClientRect()]);
      for (const [n, b] of ctrls) if (over(b) && judge(n) && there(n, b)) take(n);
      if (R - L < 1 || B - T < 1) return [...out];
      const nx = Math.max(2, Math.ceil((R - L) / 16)), ny = Math.max(2, Math.ceil((B - T) / 16));
      for (let i = 0; i <= nx; i++) for (let j = 0; j <= ny; j++) {
        const px = Math.min(W - 1, L + ((R - L) * i) / nx), py = Math.min(H - 1, T + ((B - T) * j) / ny);
        for (const n of document.elementsFromPoint(px, py)) take(n);
      }
      return [...out];
    }
    function covered(x, y, hs) {
      let a = 0;
      for (const b of hs) a += Math.max(0, Math.min(x + SIZE + GAP, b.right) - Math.max(x - GAP, b.left)) * Math.max(0, Math.min(y + SIZE + GAP, b.bottom) - Math.max(y - GAP, b.top));
      return a;
    }
    const top = cornerXY("tl").y, bottom = cornerXY("bl").y;
    function along(c) {   // the corner's spot, else slide along its edge past what's in the way
      const home = cornerXY(c), down = c[0] === "t";
      let y = home.y, first = null;
      for (let i = 0; i < 10 && y >= top - 0.5 && y <= bottom + 0.5; i++) {
        const hs = hits(home.x, y);
        if (!i) first = hs;
        if (!hs.length) return { c, x: home.x, y, dy: y - home.y, blocked: 0 };
        y = down ? Math.max(...hs.map((b) => b.bottom)) + GAP + 1 : Math.min(...hs.map((b) => b.top)) - GAP - SIZE - 1;
      }
      return { c, x: home.x, y: home.y, dy: 0, blocked: Math.max(1, covered(home.x, home.y, first || [])) };
    }
    const flipX = (c) => c[0] + (c[1] === "l" ? "r" : "l"), flipY = (c) => (c[0] === "t" ? "b" : "t") + c[1];
    const order = [corner, flipX(corner), flipY(corner), flipX(flipY(corner))];
    const spots = [];
    let pick = null;
    for (const c of order) {
      const s = along(c);
      spots.push(s);
      if (!s.blocked && (!userCorner || (c === corner && !s.dy))) { pick = s; break; }   // (your own corner clear: no need to look further)
    }
    if (!pick) {
      const home = cornerXY(corner), d = (s) => Math.hypot(s.x - home.x, s.y - home.y);
      const clear = spots.filter((s) => !s.blocked).sort((a, b) => d(a) - d(b));
      pick = clear[0] || spots.slice().sort((a, b) => a.blocked - b.blocked)[0];
    }
    return pick.c === corner && Math.abs(pick.dy) < 0.5 ? null : { from: corner, c: pick.c, dy: Math.round(pick.dy) };
  }
  let scanT = 0, scanAt = 0, scanWait = 500;
  // scan(move): look, and glide to the new resting spot if it changed (move false: the caller places it)
  function scan(move = true) {
    clearTimeout(scanT); scanT = 0;
    if (slot() && move) { followSeat(); if (!riding) reseat(!stays()); return; }   // (the home screen: its seat, wherever it is now)
    if (staged || dragging || slot() || el.classList.contains("hidden") || document.hidden) return;
    scanAt = performance.now();
    let next = null;
    try { next = findSpot(); } catch (e) { return; }
    const qa = document.getElementById("qa");
    if (!next && avoidGuess && qa && !qa.firstElementChild && !qa.textContent.trim()) return;   // the card isn't in yet: keep last time's spot
    avoidGuess = false;
    const key = next ? next.from + next.c + next.dy : "";
    if (key === avoidKey) { scanWait = Math.min(4000, scanWait * 2); return; }   // same answer: look less often
    scanWait = 500; avoid = next; avoidKey = key;
    try { if (next) localStorage.setItem(AKEY, JSON.stringify(next)); else localStorage.removeItem(AKEY); } catch (e) {}
    if (move) place(corner, reduce);
  }
  // requestScan(min, fresh): look again soon, at most every scanWait ms (fresh: something big changed)
  function requestScan(min = 60, fresh = false) {
    if (fresh) { scanWait = 500; clearTimeout(scanT); scanT = 0; }
    if (scanT) return;
    const wait = Math.max(min, scanWait - (performance.now() - scanAt));
    scanT = setTimeout(() => { scanT = -1; requestAnimationFrame(() => scan()); }, wait);
  }
  new MutationObserver((recs) => {
    let any = false, big = false;
    for (const r of recs) {
      if (ownNode(r.target)) continue;
      if (r.type === "childList" && ![...r.addedNodes, ...r.removedNodes].some((n) => n.nodeType === 1 && !ownNode(n))) continue;
      any = true;
      if (r.type === "childList" && (r.target.id === "qa" || r.target === document.body)) big = true;   // a new card, or a new panel
    }
    if (any) requestScan(60, big);
  }).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["class", "style", "hidden", "open"] });
  // a new look switched in place (lumenApplyBg: a theme with or without a picture lays the page out differently,
  // the home screen's header with or without its glass card): look again, and take the seat where it is now
  new MutationObserver((recs) => {
    const root = document.documentElement;
    if (recs.some((r) => r.attributeName === "data-lumen-theme"
        || (r.oldValue || "").split(/\s+/).includes("lumen-bgimg") !== root.classList.contains("lumen-bgimg"))) requestScan(60, true);
  }).observe(document.documentElement, { attributes: true, attributeFilter: ["class", "data-lumen-theme"], attributeOldValue: true });
  const settled = (e) => { if (e.target && e.target.nodeType === 1 && !ownNode(e.target)) requestScan(); };
  document.addEventListener("load", settled, true);            // an image or a frame came in (the layout moved)
  document.addEventListener("transitionend", settled, true);   // a panel finished sliding in or out
  document.addEventListener("visibilitychange", () => { if (!document.hidden) requestScan(); });
  // a click may open a pop-up (often just a class change): look at once, even while a ticking timer
  // has slowed the looking down
  document.addEventListener("click", (e) => { if (!ownNode(e.target)) requestScan(120, true); }, true);
  // a scroll may bring a button under your assistant: look once it ends (any scrolling box, not just the page)
  let scrollT = 0;
  document.addEventListener("scroll", (e) => {
    if (e.target !== document && ownNode(e.target)) return;
    clearTimeout(scrollT); scrollT = setTimeout(() => requestScan(0, true), 250);
  }, { passive: true, capture: true });

  // Arrive: carry on from where Pip was on the previous screen (if that was a moment ago), straight to this
  // screen's spot, otherwise drop in from above. Pip is already there from the page's first frame (boot, below).
  function lastSpot() {
    let from = null;
    try { from = JSON.parse(localStorage.getItem("lumen.pip.last") || "null"); } catch (e) {}
    return from && Date.now() - from.t < 15000 && isFinite(from.x) && isFinite(from.y) ? from : null;
  }
  // reduced motion, the quiet personality, Focus (no entrance to catch your eye), or the same screen just
  // rebuilt in place: simply be there
  const stays = () => reduce || PERSONA === "quiet" || focused() || document.documentElement.classList.contains("lumen-quiet");
  // The home screen's seat can move under Pip: the header's own entrance (it rises in, or settles from above going
  // back, and with reduced motion holds its starting place through its delay), or a new look laying the page out
  // differently. Pip keeps to it: while anything around the seat is animating it rides along (or its glide aims at
  // where the seat is now, so it lands where the seat comes to rest), and it's seated again whenever the page is
  // looked at. (Not during Explain's slide: lumen.js carries Pip with its seat then, and places it again after.)
  const sliding = () => document.documentElement.classList.contains("lumen-sliding");
  // reseat(glide): to where the seat is now: a glide there (a new look), else simply there (riding with it); a glide
  // already on its way just takes the new target
  function reseat(glide) {
    if (!slot() || dockTo || dragging || staged || sliding() || el.classList.contains("hidden")) return;
    const h = homeXY();
    if (Math.abs(h.x - pos.tx) <= 0.5 && Math.abs(h.y - pos.ty) <= 0.5 && Math.abs(h.z - pos.tz) < 0.003) return;
    place(corner, !raf && !glide);
  }
  let riding = 0;
  function followSeat() {
    const sl = slot();
    if (riding || !sl || dockTo || !document.getAnimations) return;
    let moving = [];
    try {
      moving = document.getAnimations().filter((a) => {
        const t = a.effect && a.effect.target;
        return t && t.nodeType === 1 && t !== el && t.contains(sl) && a.playState === "running" && isFinite(a.effect.getComputedTiming().endTime);
      });
    } catch (e) { return; }
    if (!moving.length) return;
    let on = true;
    const stop = performance.now() + 3000;   // (an entrance is under a second: never a frame loop left running)
    const ride = () => { if (!on) return; reseat(false); riding = performance.now() < stop ? requestAnimationFrame(ride) : 0; };
    riding = requestAnimationFrame(ride);
    Promise.all(moving.map((a) => a.finished.catch(() => {}))).then(() => {
      if (!on) return;
      on = false; cancelAnimationFrame(riding); riding = 0; reseat(false); followSeat();
    });
  }
  function arrive() {
    arrived = true;
    scan(false);   // where to rest on this screen (out of other add-ons' way), before choosing where to land
    const h = homeXY(), dest = h || restXY(corner), from = lastSpot();
    el.style.visibility = "";
    followSeat();   // (after this placement: the seat may still be on its way in)
    if (stays()) { place(corner, true); return; }
    if (from && Math.abs(from.x - dest.x) <= 2 && Math.abs(from.y - dest.y) <= 2) {
      pos.x = pos.tx = dest.x; pos.y = pos.ty = dest.y; pos.z = pos.tz = h ? h.z : 1; render(); return;   // same spot: stay put (and rest there)
    }
    const m = (window.LUMEN && window.LUMEN.motion) || 1;
    if (from) {   // a new spot: a straight glide on the usual critically damped spring (a new screen isn't a throw: no
      // bounce, nothing overshooting past the window's edge)
      pos.x = from.x; pos.y = from.y; pos.z = from.z || 1;
      pos.vx = pos.vy = pos.vz = 0; render();
      pos.s = spring(0.45 * m, 1);
      newSteps = 6;
      place(corner);
      return;
    }
    pos.x = dest.x; pos.y = -SIZE * 1.6; pos.z = h ? h.z : 1;   // first appearance: drop from the top
    pos.vx = pos.vy = pos.vz = 0; render();
    landed = false;
    pos.s = spring(0.75 * m, 0.8);   // a drop carries momentum: a small bounce as it lands, inside the window
    newSteps = 6;
    place(corner);
    setTimeout(() => (pos.s = spring(0.4, 1)), 2000 * m);
  }

  // stay glued to the greeting slot while the home screen scrolls
  addEventListener("scroll", () => { if (slot() && !dockTo && !dragging) place(corner, !raf); }, { passive: true });

  // Apple's projection: where would a scroll-like deceleration come to rest?
  const project = (v, d = 0.998) => (v / 1000) * d / (1 - d);

  let grabX = 0, grabY = 0, hist = [], moved = false, lastTap = 0, tapTimer = 0;
  el.addEventListener("pointerdown", (e) => {
    if (dockTo) return;
    hit.setPointerCapture(e.pointerId);
    dragging = true; moved = false;
    cancelAnimationFrame(raf); raf = 0; newSteps = 0;  // grab mid-flight from the live position
    idleWake();
    grabX = e.clientX - pos.x; grabY = e.clientY - pos.y;  // respect the grab offset
    hist = [{ x: e.clientX, y: e.clientY, t: performance.now() }];
    all.animate([{ transform: "scale(1)" }, { transform: "scale(1.06)" }], { duration: 120, fill: "forwards", easing: "ease-out" });
  });
  el.addEventListener("pointermove", (e) => {
    if (!dragging) return;
    if (!moved && Math.hypot(e.clientX - hist[0].x, e.clientY - hist[0].y) < 6) return;  // hysteresis
    moved = true;
    pos.x = e.clientX - grabX; pos.y = e.clientY - grabY; render();
    hist.push({ x: e.clientX, y: e.clientY, t: performance.now() });
    if (hist.length > 6) hist.shift();
  });
  const release = (e) => {
    if (!dragging) return;
    dragging = false;
    all.animate([{ transform: "scale(1.06)" }, { transform: "scale(1)" }], { duration: 220, fill: "forwards", easing: "ease-out" });
    if (!moved) {
      kick();   // the press paused whatever spring was running (a flight home, say): carry on
      if (dockTo) return;
      const now = performance.now();
      if (now - lastTap < 320) { clearTimeout(tapTimer); lastTap = 0; if (window.lumenAssist) lumenAssist.openBubble(); return; }
      lastTap = now;
      tapTimer = setTimeout(() => react(pick(["happy", "wave", "think"]), null, { asked: true }), 330);   // (you tapped it: it answers, even in Focus)
      return;
    }
    const a = hist[0], b = hist[hist.length - 1], dt = Math.max(1, b.t - a.t);
    pos.vx = ((b.x - a.x) / dt) * 1000; pos.vy = ((b.y - a.y) / dt) * 1000;
    const px = pos.x + project(pos.vx), py = pos.y + project(pos.vy);
    corner = (py + SIZE / 2 < innerHeight / 2 ? "t" : "b") + (px + SIZE / 2 < innerWidth / 2 ? "l" : "r");
    try { localStorage.setItem("lumen.pip.corner", corner); } catch (err) {}
    userCorner = true; scan(false);   // your corner, unless something's there: then the smallest move away
    const flick = Math.hypot(pos.vx, pos.vy) > 600;
    pos.s = spring(0.4, flick || slot() ? 0.7 : 1);
    place(corner);
    setTimeout(() => (pos.s = spring(0.4, 1)), 900);
  };
  el.addEventListener("pointerup", release);
  el.addEventListener("pointercancel", release);
  // the window is being resized: stay glued to the seat (no spring lagging behind the edge); a glide on its way just
  // aims at the new spot (the bars settling as a new screen loads resize it: Pip was put straight into its seat)
  addEventListener("resize", () => { if (!dragging) place(corner, !raf); requestScan(60, true); });

  /* ---------------- mood: follows the time of day ------------------------- */
  // night → sleepy (eyes closed, slow breaths, z z z) · early morning → waking up
  // (droopy eyes, yawns) · day → bright · evening → calm (slow blinks, soft eyes)
  const moodFor = (h) => (h >= 22 || h < 5 ? "sleepy" : h < 9 ? "waking" : h < 17 ? "awake" : "calm");
  let mood = "awake";
  const restMouth = () => (mood === "sleepy" ? "o" : "smile");

  /* ---------------- idle motion: the sprout's sway and the breath --------- */
  // Both move a few pixels a second at most, so at 60 fps each frame shifts them by a twentieth of a
  // pixel and repaints the page for a change nobody can see. So they run from one clock at the rate the
  // motion needs: each step moves at most about half a device pixel (8 fps for Pip in a corner, 13 on a
  // Retina screen, more when it's bigger), which looks the same; every frame repaints the window, so this
  // was most of Lumen's CPU while you study. Whenever anything else is moving (a flight, a drag, a reaction,
  // a blink, the z z z, thinking, the boot intro) it runs every frame, as those frames are made anyway. Same
  // curves, periods and sizes as before. Nothing runs while your assistant is hidden or resting, the page is
  // in the background, or Focus is on (it sits still and only blinks now and then). Canvas assistants breathe
  // in their own drawn frames (avatars.js calls ambientTick), so they don't make extra ones.
  function E(x) {   // CSS ease-in-out, cubic-bezier(.42,0,.58,1)
    if (x <= 0) return 0; if (x >= 1) return 1;
    let s = x;
    for (let i = 0; i < 5; i++) {
      const u = 1 - s;
      s -= (1.26 * u * u * s + 1.74 * u * s * s + s * s * s - x) / (1.26 * u * u + 0.96 * u * s + 1.26 * s * s);
    }
    s = Math.max(0, Math.min(1, s));
    return s * s * (3 - 2 * s);
  }
  let breathDeep = 0, breathDur = 2600, breathPh = 0, swayT = 0, zT = 0, ambLast = 0, wroteBody = null, wroteSprout = null, wroteZ = false;
  const zs = el.querySelectorAll(".pip-zzz i");
  // the z z z float while it sleeps (unless quiet, perked up, on stage or reduced motion: then they stay as CSS has them)
  const zFloat = () => mood === "sleepy" && PERSONA !== "quiet" && !reduce && !el.classList.contains("perk") && !el.classList.contains("docked") && !staged && zs.length;
  function ambient(now) {
    const dt = ambLast ? Math.max(0, Math.min(100, now - ambLast)) : 0; ambLast = now;
    swayT = (swayT + dt) % 3200; breathPh = (breathPh + dt / breathDur) % 1; zT = (zT + dt) % 3600;
    // the boot intro is building your assistant: the transforms are its own until it settles
    // (Pip only: canvas assistants keep breathing through the build.) Pip picks up from the very pose the intro
    // leaves it in: the breath at rest (phase 0) and the sprout upright on its upswing (748 ms in), so no jump.
    if (el.classList.contains("li-build") && !isCanvas()) { breathPh = 0; swayT = 748; wroteBody = wroteSprout = null; return; }
    if (sprout) {   // pip-sway: -4° → 5° → -4° over 3.2 s, eased each way
      let v = "";
      if (!reduce && PERSONA !== "quiet") { const p = swayT / 1600; v = `rotate(${(p < 1 ? -4 + 9 * E(p) : 5 - 9 * E(p - 1)).toFixed(3)}deg)`; }
      if (v !== wroteSprout) { sprout.style.transform = v; wroteSprout = v; }
    }
    if (zFloat()) {   // pip-z: 3.6 s each, a third of a cycle apart; up and to the right, turning, fading in then out
      zs.forEach((z, i) => {
        const t = ((zT + 3600 - i * 1200) % 3600) / 3600, e = E(t);
        const op = t < 0.2 ? E(t / 0.2) : 1 - E((t - 0.2) / 0.8);
        z.style.transform = `translate(${(16 * e).toFixed(2)}px, ${(10 - 36 * e).toFixed(2)}px) rotate(${(-10 + 20 * e).toFixed(2)}deg)`;
        z.style.opacity = op.toFixed(3);
      });
      wroteZ = true;
    } else if (wroteZ) { zs.forEach((z) => { z.style.transform = ""; z.style.opacity = ""; }); wroteZ = false; }
    if (body) {   // the breath: eased over the whole breath, out and back (as the animation it replaces)
      let v = "";
      if (breathDeep) { const k = breathDeep * (1 - Math.abs(2 * E(breathPh) - 1)); v = `scale(${(1 + k).toFixed(5)},${(1 - k).toFixed(5)})`; }
      if (v !== wroteBody) { body.style.transform = v; wroteBody = v; }
    }
  }
  const isCanvas = () => !!(all && all.classList.contains("av-canvas"));
  const resting = () => document.hidden || el.classList.contains("hidden") || document.documentElement.classList.contains("lumen-still");
  const canIdle = () => !reduce && !focused() && !resting();
  let ambTimer = 0, ambRaf = 0, boostUntil = 0, slowCap = false;
  function lively(now) {   // is something else moving right now? then every frame
    if (dragging || staged || now < boostUntil || el.classList.contains("busy")) return true;
    return !!el.getAnimations && el.getAnimations({ subtree: true }).some((a) => a.playState === "running" && a.effect && a.effect.getTiming().iterations !== Infinity);
  }
  function idleTick(now) {
    ambRaf = 0;
    if (raf) return;   // the spring is running: step() writes the idle motion and restarts this when it lands
    if (!canIdle() || isCanvas()) { ambLast = 0; return; }
    ambient(now);
    idleNext();
  }
  function idleNext() {
    if (ambRaf || ambTimer || raf) return;
    if (!canIdle() || isCanvas()) { ambLast = 0; return; }
    if (lively(performance.now())) { ambRaf = requestAnimationFrame(idleTick); return; }
    // the sprout's tip moves at most 3.9 px/s (Pip's size): keep each step under about ½ device pixel
    let fps = Math.max(slowCap ? 5 : 8, Math.ceil((3.9 * Math.max(0.1, pos.z || 1) * (devicePixelRatio || 1)) / 0.6));
    if (zFloat() && !slowCap) fps = Math.max(fps, 20);   // the z's drift ~19 px/s: 20 a second keeps each step about a pixel
    if (fps >= 50) { ambRaf = requestAnimationFrame(idleTick); return; }
    ambTimer = setTimeout(() => { ambTimer = 0; ambRaf = requestAnimationFrame(idleTick); }, Math.max(0, 1000 / fps - 20));   // (the frame lands up to a vsync after; Windows timers can run ~16 ms late)
  }
  function idleWake() { if (ambTimer) { clearTimeout(ambTimer); ambTimer = 0; } idleNext(); }   // start now, at the right rate
  function idleStop() { clearTimeout(ambTimer); ambTimer = 0; cancelAnimationFrame(ambRaf); ambRaf = 0; ambLast = 0; }
  function boost(ms) { boostUntil = Math.max(boostUntil, performance.now() + ms); idleWake(); }
  document.addEventListener("visibilitychange", () => (document.hidden ? idleStop() : idleWake()));
  // resting (lumen.js sets html.lumen-still after 20 s without input) or Focus turned on (html.lumen-focus): stop;
  // any input, or Focus off: carry on from the same spot
  const stillNow = () => document.documentElement.classList.contains("lumen-still") || focused();
  let wasStill = stillNow();
  new MutationObserver(() => {
    const still = stillNow();
    if (still === wasStill) return;
    wasStill = still;
    if (still) idleStop(); else idleWake();
  }).observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });

  function setMood(m) {
    mood = m;
    el.classList.remove("mood-sleepy", "mood-waking", "mood-awake", "mood-calm");
    el.classList.add("mood-" + m);
    mouth.setAttribute("d", MOUTH[restMouth()]);
    mouth.setAttribute("fill", restMouth() === "o" ? "#15161a" : "none");
    // the breath's depth and length (the phase carries on, so a new mood doesn't jump)
    breathDeep = reduce ? 0 : (m === "sleepy" ? 0.05 : m === "calm" ? 0.03 : 0.025) * (PERSONA === "quiet" ? 0.5 : 1);
    breathDur = m === "sleepy" ? 4200 : m === "calm" ? 3400 : 2600;
    if (reduce) { body.style.transform = ""; return; }
    boost(700);   // the eyes ease into the new mood
  }
  setMood(moodFor(new Date().getHours()));
  setInterval(() => { const m = moodFor(new Date().getHours()); if (m !== mood) setMood(m); }, 60000);

  // (not while it rests: a resting page makes no frames at all; in Focus, now and then)
  function blink() {
    const on = !reduce && mood !== "sleepy" && !resting();
    if (on && eyes.length) boost(mood === "calm" ? 340 : 180);
    if (on) eyes.forEach((e) => e.animate([{ transform: "scaleY(1)" }, { transform: "scaleY(.1)" }, { transform: "scaleY(1)" }], { duration: mood === "calm" ? 320 : 160, easing: "ease-in-out", composite: "add" }));
    setTimeout(blink, (mood === "calm" || focused() ? 4500 : 2500) + Math.random() * 3500);
  }
  setTimeout(blink, 1200);
  // morning yawns and stretches (not while it rests, like the blinks: each one is a second and a half of frames)
  function yawn() {
    if (!reduce && PERSONA !== "quiet" && !focused() && mood === "waking" && !resting() && !el.classList.contains("perk")) {
      setMouth("big", 1300); boost(1550);
      all.animate([{ transform: "scale(1,1)" }, { transform: "scale(.94,1.1) translateY(-4px)", offset: 0.45 }, { transform: "scale(1.03,.97)", offset: 0.8 }, { transform: "scale(1,1)" }],
        { duration: 1500, easing: "ease-in-out" });
      if (PERSONA === "lively" && Math.random() < 0.4) say(pick(["*yawn*", "Morning…", "Need coffee ☕"]));
    }
    setTimeout(yawn, 9000 + Math.random() * 7000);
  }
  setTimeout(yawn, 4000);
  // a reaction wakes Pip up for a moment, then it drifts back into its mood
  let perkTimer = 0;
  function perk(ms = 2600) { el.classList.add("perk"); clearTimeout(perkTimer); perkTimer = setTimeout(() => el.classList.remove("perk"), ms); }

  /* ---------------- reactions ---------------------------------------------- */
  const LINES = {
    happy: ["Nice!", "Nailed it ✨", "Yes!!", "Smart cookie", "Keep going!"],
    sad: ["Oof, you'll get it", "It'll stick next time", "Again is fine!", "Reps make it stick"],
    celebrate: ["You did it! 🎉", "Nailed it ✨", "Legend."],
    wave: ["Hi there 👋", "New look!", "Ooh, pretty"],
    think: ["Hmm…", "Take your time", "You know this one"],
  };
  const pick = (a) => a[(Math.random() * a.length) | 0];
  const MOOD_LINES = {
    sleepy: { happy: ["*yawn* …nice", "zz… oh! Correct!", "Sleepy but smart", "Mm, good one"], sad: ["Sleepy minds forget. It's okay", "Maybe one more, then bed?"] },
    waking: { happy: ["Good morning! ☀️", "Waking up nicely", "Off to a good start"], sad: ["Still warming up", "Coffee first?"] },
    calm: { happy: ["Smooth.", "Nice and steady", "Good one"] },
  };
  const linesFor = (kind) => (MOOD_LINES[mood] && MOOD_LINES[mood][kind]) || LINES[kind] || LINES.happy;
  let bubbleTimer = 0, mouthTimer = 0;
  // keep what your assistant says on screen: centred over it unless an edge would cut it off,
  // and under it when it's up against the top. Measured at its resting spot (the same one place()
  // aims for), so it's right mid-flight and even in the first frames after a page loads.
  function fitBubble() {
    let x = pos.x, y = pos.y, z = pos.z;
    if (!dragging) { const h = homeXY(), p = h || restXY(corner); x = p.x; y = p.y; z = h ? h.z : 1; }
    if (!(z > 0.05)) z = 1;
    bubble.style.removeProperty("--bx"); bubble.classList.remove("below");
    if (!isFinite(x) || !isFinite(y)) return;
    // (its size on screen is the same at any zoom: its layout size times the zoom it is counter-scaled by now)
    const w = bubble.offsetWidth * bubbleZ, h = bubble.offsetHeight * bubbleZ, cx = x + (SIZE * z) / 2;
    const vw = document.documentElement.clientWidth || innerWidth, pad = 8;
    let dx = 0;
    if (cx + w / 2 > vw - pad) dx = vw - pad - (cx + w / 2);
    if (cx - w / 2 + dx < pad) dx = pad - (cx - w / 2);
    if (dx) bubble.style.setProperty("--bx", dx.toFixed(1) + "px");
    if (y - 4 - h < pad) bubble.classList.add("below");
  }
  function say(text, ms) {
    bubble.textContent = text;
    bubble.classList.toggle("long", text.length > 28);
    fitBubble();
    bubble.classList.add("on"); boost(320);
    el.classList.add("talking");   // each avatar has its own "talking" animation
    clearTimeout(bubbleTimer); bubbleTimer = setTimeout(() => { bubble.classList.remove("on"); el.classList.remove("talking"); }, ms || 1600);
  }
  function setMouth(m, ms = 900) {
    mouth.setAttribute("d", MOUTH[m]);
    mouth.setAttribute("fill", m === "big" || m === "o" ? "#15161a" : "none");
    clearTimeout(mouthTimer); mouthTimer = setTimeout(() => { const r = restMouth(); mouth.setAttribute("d", MOUTH[r]); mouth.setAttribute("fill", r === "o" ? "#15161a" : "none"); }, ms);
  }
  function sparks(n, colors) {
    if (reduce) return;
    const r = el.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height * 0.35;
    for (let i = 0; i < n; i++) {
      const s = document.createElement("i");
      s.className = "pip-spark";
      s.style.background = colors[i % colors.length];
      s.style.left = cx + "px"; s.style.top = cy + "px";
      document.body.appendChild(s);
      const ang = (Math.PI * 2 * i) / n + Math.random() * 0.5, dist = 40 + Math.random() * 50;
      const dx = Math.cos(ang) * dist, dy = Math.sin(ang) * dist - 30;
      s.animate([
        { transform: "translate(-50%,-50%) scale(1) rotate(0)", opacity: 1 },
        { transform: `translate(calc(-50% + ${dx}px), calc(-50% + ${dy + 40}px)) scale(.4) rotate(${Math.random() * 360}deg)`, opacity: 0 },
      ], { duration: 700 + Math.random() * 300, easing: "cubic-bezier(.2,.7,.3,1)" }).onfinish = () => s.remove();
    }
  }

  // react(kind, line?, o?): line replaces the random one when the moment has its own words.
  // o.talk: true/false when Python decides (your answers: every N cards); left out for things you did
  // yourself (a tap, the chat, a new theme), which answer the way they always have.
  // How big the motion is follows the personality: lively as below, balanced small, quiet a face only.
  // o.asked: part of something you are doing with it (a tap, its answer in the chat, a tour on screen); Focus holds
  // back everything else, and drops it rather than saving it up.
  function react(kind, line, o) {
    if (el.classList.contains("hidden")) return;
    if (focused() && !(o && o.asked)) return;
    const talk = o && typeof o.talk === "boolean" ? o.talk : null;
    const speakNow = (fallback) => {
      if (talk === false) return;
      const text = line || (fallback && pick(fallback));
      if (text) say(text, line && line.length > 22 ? 2600 : undefined);
    };
    if (kind !== "think" && PERSONA !== "quiet") perk(kind === "celebrate" ? 3500 : 2600);
    boost(1200);
    const opts = (d, e = "cubic-bezier(.3,.7,.3,1)") => ({ duration: d, easing: e });
    if (reduce) {
      all.animate([{ opacity: 1 }, { opacity: 0.6 }, { opacity: 1 }], opts(400));
      if (talk || line || (talk === null && /^(celebrate|wave|think)$/.test(kind))) speakNow(linesFor(kind));
      return;
    }
    if (kind === "nod" || PERSONA !== "lively") {   // quieter personalities: a face, and at most a small nod
      const big = kind === "celebrate" || kind === "nod" || kind === "wave";
      if (kind === "sad") setMouth("frown", 1100); else if (kind !== "think") setMouth(big ? "big" : "smile", 900);
      if (PERSONA === "balanced" || (kind === "nod" && PERSONA === "lively")) {
        if (kind === "sad") all.animate([{ transform: "rotate(0)" }, { transform: "rotate(-3deg)" }, { transform: "rotate(2deg)" }, { transform: "rotate(0)" }], opts(520, "ease-in-out"));
        else if (kind !== "think") all.animate([{ transform: "translateY(0)" }, { transform: `translateY(${kind === "celebrate" ? -18 : -8}px)`, offset: 0.4 }, { transform: "translateY(0)" }], opts(kind === "celebrate" ? 620 : 460));
        if (kind === "celebrate") sparks(8, ["#ffd43b", "#5fd38d", "#74c0fc", "#ff8fab"]);
      } else if (kind === "celebrate" || kind === "nod") {
        cheer(1100);   // quiet: a smile and happy eyes, no motion
      }
      if (kind === "celebrate" || kind === "wave" || kind === "think") speakNow(kind === "celebrate" ? LINES.celebrate : LINES[kind]);
      else if (kind === "nod") speakNow(null);
      else if (talk === null && PERSONA === "balanced") speakNow(Math.random() < 0.25 ? linesFor(kind) : null);
      else if (talk) speakNow(linesFor(kind));
      return;
    }
    switch (kind) {
      case "happy":
        setMouth("big");
        all.animate([
          { transform: "translateY(0) scale(1,1)" },
          { transform: "translateY(0) scale(1.12,.86)", offset: 0.18 },
          { transform: "translateY(-26px) scale(.92,1.1)", offset: 0.45 },
          { transform: "translateY(0) scale(1.08,.92)", offset: 0.78 },
          { transform: "translateY(0) scale(1,1)" },
        ], opts(620));
        sparks(8, ["#ffd43b", "#5fd38d", "#74c0fc", "#ff8fab"]);
        if (talk !== null ? talk : Math.random() < (mood === "awake" ? 0.35 : 0.5)) speakNow(linesFor("happy"));
        break;
      case "sad":
        setMouth("frown", 1300);
        all.animate([
          { transform: "rotate(0) scale(1,1)" },
          { transform: "rotate(-7deg) scale(1.04,.94)" },
          { transform: "rotate(6deg) scale(1.04,.94)" },
          { transform: "rotate(-3deg) scale(1.02,.97)" },
          { transform: "rotate(0) scale(1,1)" },
        ], opts(700, "ease-in-out"));
        if (talk !== null ? talk : Math.random() < 0.4) speakNow(linesFor("sad"));
        break;
      case "celebrate":
        setMouth("big", 1600);
        all.animate([
          { transform: "translateY(0) rotate(0) scale(1)" },
          { transform: "translateY(4px) rotate(0) scale(1.1,.88)", offset: 0.12 },
          { transform: "translateY(-46px) rotate(180deg) scale(1)", offset: 0.5 },
          { transform: "translateY(0) rotate(360deg) scale(1.1,.9)", offset: 0.85 },
          { transform: "translateY(0) rotate(360deg) scale(1)" },
        ], opts(1000));
        sparks(18, ["#ffd43b", "#ff6b6b", "#5fd38d", "#74c0fc", "#b197fc"]);
        speakNow(LINES.celebrate);
        break;
      case "wave":
        setMouth("o", 700);
        all.animate([
          { transform: "rotate(0)" }, { transform: "rotate(-12deg)" }, { transform: "rotate(10deg)" },
          { transform: "rotate(-8deg)" }, { transform: "rotate(0)" },
        ], opts(800, "ease-in-out"));
        sparks(6, ["var(--l-accent)", "#ffd43b"]);
        speakNow(LINES.wave);
        break;
      case "think":
        all.animate([{ transform: "rotate(0)" }, { transform: "rotate(-8deg)" }, { transform: "rotate(-8deg)" }, { transform: "rotate(0)" }], opts(1100, "ease-in-out"));
        speakNow(LINES.think);
        break;
    }
  }

  // "Show your assistant on every screen" off: it stays on the decks page and nowhere else
  const onDecks = () => document.documentElement.classList.contains("lumen-decks");
  if (window.LUMEN && window.LUMEN.mascot === false && !onDecks()) el.classList.add("hidden");
  // wait for the page's layout (the home slot) before arriving,
  // except on boot, when the intro places Pip itself (stage / release below)
  if (window.LUMEN_INTRO) el.style.opacity = "0";
  else {
    // ...and until then it is never drawn at the page's top-left corner, where it sits before it's placed: from the
    // first frame it is where it was on the last screen (arrive glides it on from there), or above the window when
    // it's about to drop in. Where it simply appears in its place, it's there from the first frame in its corner (no
    // blink between screens); the home screen's seat isn't built yet, so there it isn't drawn until it's seated
    const from = lastSpot();
    if (stays()) {
      if (SCREEN !== "decks") { const p = restXY(corner); pos.x = p.x; pos.y = p.y; render(); }
      else el.style.visibility = "hidden";
    } else if (from) { pos.x = from.x; pos.y = from.y; pos.z = from.z || 1; render(); }
    else { pos.x = cornerXY(corner).x; pos.y = -SIZE * 1.6; render(); }
    // (the page's own scripts have built it by DOMContentLoaded, the home screen's slot for Pip too; waiting for
    // frames instead kept Pip at its old spot for half a second on a busy computer)
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => arrive(), { once: true });
    else arrive();
  }

  // ---- boot intro: the intro forms Pip big at the centre, then lets it fly home
  // stage(cx, cy, z): the boot intro puts your assistant centre stage at zoom z
  function stage(cx, cy, z) {
    staged = true; arrived = true; cancelAnimationFrame(raf); raf = 0;
    el.style.willChange = "auto";   // re-rasterised as it grows, so a drawn assistant stays sharp at centre stage
    pos.z = pos.tz = z; pos.x = pos.tx = cx - (SIZE * z) / 2; pos.y = pos.ty = cy - (SIZE * z) / 2;
    pos.vx = pos.vy = pos.vz = 0; render();
    el.classList.add("staged");   // no sleepy z's while it's centre stage
    el.style.opacity = "1";
    idleWake();
  }
  // pose(cx, cy, z): while staged, the boot intro moves the real assistant itself (centre point + zoom)
  function pose(cx, cy, z) {
    if (!staged) return;
    pos.z = pos.tz = z; pos.x = pos.tx = cx - (SIZE * z) / 2; pos.y = pos.ty = cy - (SIZE * z) / 2; render();
  }
  // flyHome(vx, vy, onLand, vz): carries the last velocity of the centre (vx, vy) and of the zoom (vz)
  // into the glide home, so there's no seam in position or in size
  function flyHome(vx, vy, onLand, vz) {
    if (!staged) { el.style.opacity = "1"; arrive(); if (onLand) setTimeout(onLand, 0); return; }
    staged = false;
    landCb = onLand || null;
    const m = (window.LUMEN && window.LUMEN.motion) || 1;
    // carry on at the speed it was already moving; pos is the top-left corner, so a changing zoom moves it too
    pos.vz = vz || 0; pos.vx = (vx || 0) - (SIZE / 2) * pos.vz; pos.vy = (vy || 0) - (SIZE / 2) * pos.vz;
    pos.s = spring(0.55 * m, 0.94);   // quick and decisive, settles without a wobble
    el.style.opacity = "1";
    scan(false);
    place(corner);
    landFrom = Math.hypot(pos.x - pos.tx, pos.y - pos.ty);
    setTimeout(() => { pos.s = spring(0.4, 1); el.classList.remove("staged"); el.style.willChange = ""; }, 1100 * m);
  }
  // live(): where your assistant is right now (centre, zoom, velocity), so a stage can start
  // from exactly there, even mid-landing, without a jump
  function live() {
    return { cx: pos.x + (SIZE * pos.z) / 2, cy: pos.y + (SIZE * pos.z) / 2, z: pos.z, vx: pos.vx, vy: pos.vy,
             shown: !el.classList.contains("hidden") && !dockTo };
  }
  // act(frames, o): a one-off figure animation (a celebration's hop, twirl, bloom…)
  function act(frames, o = {}) {
    if (reduce || !all || el.classList.contains("hidden")) return null;
    if (o.origin) all.style.transformOrigin = o.origin;
    boost((o.duration || 900) + 50);
    const a = all.animate(frames, { duration: o.duration || 900, easing: o.easing || "cubic-bezier(.3,.7,.3,1)" });
    const done = () => { if (o.origin) all.style.transformOrigin = ""; };
    a.onfinish = done; a.oncancel = done;
    return a;
  }
  // cheer(ms): the happy face: a big smile, happy eyes, and canvas assistants lively for a moment
  let cheerT = 0;
  function cheer(ms = 1100) {
    if (el.classList.contains("hidden")) return;
    perk(ms + 600); setMouth("big", ms); boost(400);
    el.classList.add("cheer", "talking");
    clearTimeout(cheerT); cheerT = setTimeout(() => el.classList.remove("cheer", "talking"), ms);
  }
  // Switch to another assistant in place: shrink away, swap, grow back (same spot, same springs)
  function setAvatar(kind, name) {
    if (!window.LumenAvatars || (kind === KIND && !name)) return;
    window.LUMEN = window.LUMEN || {};
    LUMEN.assistant = { avatar: kind, name: name || LumenAvatars.defaultName(kind) };
    NAME = LumenAvatars.name(); el.setAttribute("aria-label", NAME + ", your study assistant");
    if (kind === KIND) return;
    const swap = () => {
      el.classList.remove("av-" + KIND); KIND = kind; el.classList.add("av-" + KIND);
      figure.innerHTML = LumenAvatars.markup(KIND);
      bindParts(); wroteBody = wroteSprout = null; setMood(mood);
      if (!reduce) figure.animate([{ transform: "scale(.4)", opacity: 0, filter: "blur(6px)" }, { transform: "scale(1)", opacity: 1, filter: "blur(0)" }],
        { duration: 420, easing: "cubic-bezier(.2,.9,.25,1)" });
    };
    if (reduce) return swap();
    boost(700);
    let swapped = false;
    const once = () => { if (!swapped) { swapped = true; swap(); } };
    figure.animate([{ transform: "scale(1)", opacity: 1, filter: "blur(0)" }, { transform: "scale(.4)", opacity: 0, filter: "blur(6px)" }],
      { duration: 200, easing: "ease-in" }).onfinish = once;
    setTimeout(once, 260);   // never wait on a busy page
  }

  window.lumenMascot = {
    setAvatar, stage, pose, flyHome, live, act, cheer,
    react,
    say,
    show(on) { on = on || onDecks(); el.classList.toggle("hidden", !on); if (on) { place(corner, true); idleWake(); requestScan(60, true); } else idleStop(); },
    save,
    speak(text) { if (el.classList.contains("hidden")) return; perk(4000); setMouth("big", 700); say(text, Math.min(9000, 2200 + text.length * 45)); },
    busy(on) { el.classList.toggle("busy", !!on); if (on) perk(60000); else perk(1500); idleWake(); },
    visible() { return !el.classList.contains("hidden"); },
    rect() { return el.getBoundingClientRect(); },
    // sit inside the ⌘K bar (getRect returns the slot's DOMRect), then come back
    dock(getRect) {
      if (el.classList.contains("hidden")) return false;
      dockTo = getRect; el.classList.add("docked"); bubble.classList.remove("on");
      pos.s = spring(0.5 * ((window.LUMEN && window.LUMEN.motion) || 1), 1); place(corner);   // (a move, not a flick: no overshoot)
      return true;
    },
    undock() {
      if (!dockTo) return;
      dockTo = null; el.classList.remove("docked", "busy");
      pos.s = spring(0.55 * ((window.LUMEN && window.LUMEN.motion) || 1), 1); place(corner);
      setTimeout(() => (pos.s = spring(0.4, 1)), 1200);
      requestScan(60, true);
    },
    follow() { if (dockTo) place(corner, false); },
    get mood() { return mood; },
    setMood,
    get persona() { return PERSONA; },
    setPersona(p) {
      if (!PERSONAS.includes(p) || p === PERSONA) return;
      PERSONA = p; window.LUMEN = window.LUMEN || {}; LUMEN.persona = p;
      setPersonaClass(); setMood(mood);
    },
    // onMove(fn): fn runs whenever your assistant moves on screen (returns a function that stops it)
    onMove(fn) { movers.add(fn); return () => movers.delete(fn); },
    // ambientTick(now): a canvas assistant's breath, from avatars.js's frame loop, in the frame it draws
    ambientTick(now) { if (!isCanvas()) return; if (canIdle()) ambient(now); else ambLast = 0; },
    // slowClock(on): Anki is in the background (LumenAvatars.slow passes it on): 10 fps is plenty
    slowClock(on) { slowCap = !!on; idleWake(); },
    // recheck(): look again for other add-ons' controls near the resting spot (after a card is shown, say)
    recheck() { requestScan(0, true); },
  };
}
// Loaded in the page's head (theme.py), your assistant is put on the page the moment the body starts, before the
// browser can draw a frame of the new screen without it; loaded later, at once.
if (document.body) boot();
else {
  const mo = new MutationObserver(() => { if (document.body) { mo.disconnect(); boot(); } });
  mo.observe(document.documentElement, { childList: true });
  document.addEventListener("DOMContentLoaded", () => { mo.disconnect(); boot(); });
}
})();
