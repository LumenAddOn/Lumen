/* Lumen: study games (on the finish screen, or Tools → Lumen → Play a game).
   lumenGames({ games: { clozle: {words, vocab, dict}, glide: {}, match: {}, snake: {}, breakout: {} },
                first, best: {game: score}, level: {game: n}, line, caption, kind, name, finish })
   finish: opened because a deck was finished (shows "Don't show games after finishing")
   kind and name are your assistant's (its look and its name; without them, the page's assistant or Pip):
   Glide flies it through a world of its own, and in Snake it leads the way.
   One frosted sheet in Lumen's design; every game has levels, a score and your best. */
(function () {
  if (window.lumenGames) return;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const ms = (x) => (window.lumenMs || ((v) => v))(x);
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const fmt = (n) => Math.round(n).toLocaleString();
  const shuffle = (a) => { for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };
  const NAMES = { clozle: "Clozle", glide: "Glide", match: "Match", snake: "Snake", breakout: "Breakout" };
  const ORDER = ["clozle", "glide", "match", "snake", "breakout"];
  const HINTS = {
    clozle: "Guess the missing word from your cards · type it, Enter to check",
    glide: "Tap, click or press Space to rise. Slip through the gaps.",
    match: "Flip two cards to find a pair · each level a new set, one more pair",
    snake: "Arrow keys to steer · every 5 bites is a new level",
    breakout: "Mouse or ← → to move · click or Space to launch",
  };
  // Clozle's English word list (web/data/words.txt, from SCOWL), loaded once. Until it's here, or if it
  // can't load, any guess counts: the list never stands in the way of a game.
  const wordList = { url: "", set: null };
  function loadWords(url) {
    if (!url || wordList.url === url) return;
    wordList.url = url; wordList.set = null;
    try {
      fetch(url).then((r) => (r.ok ? r.text() : Promise.reject(new Error("HTTP " + r.status))))
        .then((t) => { const set = new Set(); t.split("\n").forEach((w) => { w = w.trim(); if (w) set.add(w.toUpperCase()); }); if (set.size > 1000 && wordList.url === url) wordList.set = set; })
        .catch(() => { if (wordList.url === url) wordList.url = ""; });   // try again next round
    } catch (e) {}
  }
  // a real colour for canvas from any CSS colour (including var() and color-mix())
  function resolve(cssColor) {
    const p = document.createElement("i"); p.style.color = cssColor; p.style.display = "none";
    document.body.appendChild(p); const c = getComputedStyle(p).color; p.remove(); return c;
  }

  const STYLE = `
  .lg { position: fixed; inset: 0; z-index: 2147483000; color: var(--l-text, #1d1d1f); text-align: left;
    font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Inter", "Segoe UI", system-ui, sans-serif; }
  .lg-scrim { position: absolute; inset: 0; background: rgba(8,10,18,.36); backdrop-filter: blur(6px) saturate(120%); -webkit-backdrop-filter: blur(6px) saturate(120%); }
  .lg-sheet { position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%); width: min(760px, calc(100vw - 32px)); height: min(640px, calc(100vh - 28px));
    overflow: auto; box-sizing: border-box; display: flex; flex-direction: column; gap: 10px; padding: 14px 16px 16px;
    background: var(--l-glass-thick, color-mix(in srgb, var(--l-surface-solid, #fff) 88%, transparent));
    -webkit-backdrop-filter: var(--l-glass-blur-thick, blur(40px) saturate(190%)); backdrop-filter: var(--l-glass-blur-thick, blur(40px) saturate(190%));
    border: 1px solid var(--l-border, rgba(0,0,0,.08)); border-radius: 24px;
    box-shadow: var(--l-glass-shadow-lg, 0 2px 8px rgba(0,0,0,.08), 0 40px 100px rgba(0,0,0,.32)); }
  .lg-sheet > * { flex: none; }
  .lg-sheet:focus { outline: none; }   /* (it holds the keyboard so Enter never presses a button behind it: not a control) */
  .lg-sheet > .lg-stage { flex: 1 1 auto; min-height: 220px; }   /* one fixed frame: every game fits the stage, switching games never resizes the sheet */
  :root:root .lg button { all: unset; box-sizing: border-box; cursor: default; font-family: inherit; text-align: center;
    transition: transform 90ms ease-out, background-color 140ms ease, color 140ms ease, opacity 140ms ease, box-shadow 140ms ease; }
  :root:root .lg button:active:not([disabled]) { transform: scale(.96); }
  :root:root .lg button[disabled] { opacity: .4; }
  .lg-top { display: flex; align-items: center; gap: 12px; }
  .lg-bud { width: 40px; height: 40px; flex: none; display: grid; place-items: center; }
  .lg-t { flex: 1; min-width: 0; }
  .lg-t b { display: block; font-size: 17px; font-weight: 700; letter-spacing: -0.015em; }
  .lg-t span { display: block; font-size: 12.5px; color: var(--l-text-3, #8e8e93); margin-top: 1px; }
  :root:root .lg .lg-x { width: 30px; height: 30px; border-radius: 50%; display: grid; place-items: center; font-size: 19px; color: var(--l-text-3, #8e8e93); }
  :root:root .lg .lg-off { display: inline; margin-left: 10px; padding: 0; font-size: 12px; font-weight: 500; color: var(--l-text-3, #8e8e93);
    text-decoration: underline; text-decoration-color: color-mix(in srgb, currentColor 40%, transparent); text-underline-offset: 2px; }
  :root:root .lg .lg-off:hover { color: var(--l-text, #1d1d1f); text-decoration-color: currentColor; }
  :root:root .lg .lg-off:focus-visible { outline: 2px solid var(--l-accent, #0a84ff); outline-offset: 2px; border-radius: 3px; }
  :root:root .lg .lg-x:hover { background: color-mix(in srgb, var(--l-text, #000) 7%, transparent); color: var(--l-text, #1d1d1f); }
  .lg-pick { display: flex; gap: 3px; padding: 3px; border-radius: 11px; background: color-mix(in srgb, var(--l-text, #000) 6%, transparent); overflow-x: auto; }
  :root:root .lg .lg-pick button { flex: 1; padding: 7px 10px; border-radius: 8px; font-size: 12.5px; font-weight: 600; color: var(--l-text-2, #3a3a3c); white-space: nowrap; }
  :root:root .lg .lg-pick button.on { background: var(--l-surface-solid, #fff); color: var(--l-text, #1d1d1f); box-shadow: 0 1px 3px rgba(0,0,0,.12); }
  /* Party mode: a quiet capsule after a hairline, at the end of the game tabs (party_host.py) */
  .lg-pickrow { display: flex; align-items: center; gap: 8px; min-width: 0; }
  .lg-pickrow .lg-pick { flex: 1; min-width: 0; }
  .lg-div { width: 1px; align-self: stretch; margin: 4px 0; background: color-mix(in srgb, var(--l-text, #000) 12%, transparent); flex: none; }
  :root:root .lg .lg-party { flex: none; display: inline-flex; align-items: center; gap: 6px; padding: 7px 12px 7px 10px; border-radius: 999px; font-size: 12.5px; font-weight: 600;
    color: var(--l-text, #1d1d1f); background: color-mix(in srgb, var(--l-text, #000) 6%, transparent); white-space: nowrap; }
  :root:root .lg .lg-party:hover { background: color-mix(in srgb, var(--l-text, #000) 10%, transparent); }
  :root:root .lg .lg-party svg { width: 16px; height: 16px; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
  .lg-hud { display: flex; gap: 18px; padding: 0 6px; font-variant-numeric: tabular-nums; }
  .lg-hud div { display: flex; flex-direction: column; align-items: flex-end; gap: 1px; min-width: 38px; }
  .lg-hud small { font-size: 10px; font-weight: 650; letter-spacing: .06em; text-transform: uppercase; color: var(--l-text-3, #8e8e93); }
  .lg-hud b { font-size: 19px; font-weight: 720; letter-spacing: -0.02em; line-height: 1.05; display: inline-block; }
  @media (max-width: 560px) { .lg-top { flex-wrap: wrap; } .lg-hud { order: 3; width: 100%; padding: 0 2px; } .lg-hud div { align-items: flex-start; } }
  .lg-stage { position: relative; border-radius: 18px; overflow: hidden auto; background: color-mix(in srgb, var(--l-text, #000) 4.5%, transparent); }
  .lg-stage canvas { position: absolute; inset: 0; margin: auto; display: block; border-radius: 14px; }
  .lg-bot { display: flex; align-items: center; gap: 10px; padding: 0 4px; min-height: 36px; }
  .lg-hint { flex: 1; font-size: 12px; color: var(--l-text-3, #8e8e93); }
  .lg-btns { display: flex; gap: 8px; }
  :root:root .lg .lg-pri { padding: 9px 18px; border-radius: 999px; background: var(--l-accent, #0a84ff); color: var(--l-accent-ink, #fff); font-size: 13.5px; font-weight: 650; }
  :root:root .lg .lg-pri:hover:not([disabled]) { filter: brightness(1.07); }
  :root:root .lg .lg-sec { padding: 9px 14px; border-radius: 999px; background: color-mix(in srgb, var(--l-text, #000) 7%, transparent); font-size: 13px; font-weight: 600; }
  :root:root .lg .lg-sec:hover:not([disabled]) { background: color-mix(in srgb, var(--l-text, #000) 11%, transparent); }
  .lg-toast { position: absolute; left: 50%; top: 14px; transform: translateX(-50%); z-index: 7; pointer-events: none; white-space: nowrap;
    padding: 8px 16px; border-radius: 999px; color: var(--l-text, #1d1d1f); font-size: 13.5px; font-weight: 650; border: 1px solid var(--l-border, rgba(0,0,0,.08));
    background: var(--l-glass, color-mix(in srgb, var(--l-surface-solid, #fff) 78%, transparent));
    -webkit-backdrop-filter: var(--l-glass-blur, blur(28px) saturate(180%)); backdrop-filter: var(--l-glass-blur, blur(28px) saturate(180%));
    box-shadow: var(--l-glass-shadow, 0 8px 24px rgba(0,0,0,.2)); }
  .lg-toast small { font-weight: 600; color: var(--l-accent, #0a84ff); margin-left: 6px; }
  .lg-cover { position: absolute; inset: 0; z-index: 6; display: grid; place-items: center; padding: 18px; box-sizing: border-box; text-align: center;
    background: color-mix(in srgb, var(--l-surface-solid, #fff) 74%, transparent); backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px); }
  .lg-cover .in { display: flex; flex-direction: column; align-items: center; gap: 6px; max-width: 460px; }
  .lg-cover h3 { margin: 0; font-size: 21px; font-weight: 720; letter-spacing: -0.02em; }
  .lg-cover .big { font-size: 42px; font-weight: 760; letter-spacing: -0.035em; font-variant-numeric: tabular-nums; line-height: 1.05; }
  .lg-cover p { margin: 0; font-size: 13.5px; line-height: 1.5; color: var(--l-text-2, #3a3a3c); }
  .lg-cover p mark { background: color-mix(in srgb, var(--l-accent, #0a84ff) 16%, transparent); color: var(--l-accent, #0a84ff); padding: 0 4px; border-radius: 4px; font-weight: 700; }
  .lg-cover .new { color: var(--l-good, #34c759); font-weight: 700; font-size: 13.5px; }
  .lg-cover .row { display: flex; gap: 8px; margin-top: 10px; }
  @keyframes lg-shake { 0%, 100% { transform: none; } 20%, 60% { transform: translateX(-6px); } 40%, 80% { transform: translateX(6px); } }
  .lg .shake { animation: lg-shake 360ms ease; }
  /* ---- Clozle ---- */
  .cz { height: 100%; box-sizing: border-box; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px; padding: 14px; }
  .cz.side { display: grid; grid-template-columns: auto minmax(0, 1fr); grid-template-rows: 1fr auto auto 1fr; column-gap: 28px; row-gap: 12px; align-items: center; padding: 14px 22px; }
  .cz.side .cz-board { grid-column: 1; grid-row: 1 / -1; }
  .cz.side .cz-clue { grid-column: 2; grid-row: 2; }
  .cz.side .cz-kb { grid-column: 2; grid-row: 3; }
  .cz-clue { width: 100%; max-width: 560px; box-sizing: border-box; padding: 10px 14px; border-radius: 14px; background: var(--l-surface-solid, #fff); border: 1px solid var(--l-border, rgba(0,0,0,.08));
    font-size: 13.5px; line-height: 1.45; color: var(--l-text-2, #3a3a3c); min-height: 44px; }
  .cz-clue small { display: block; font-size: 10.5px; font-weight: 650; letter-spacing: .05em; text-transform: uppercase; color: var(--l-text-3, #8e8e93); margin-bottom: 3px; }
  .cz-clue mark { background: color-mix(in srgb, var(--l-accent, #0a84ff) 16%, transparent); color: var(--l-accent, #0a84ff); border-radius: 4px; padding: 0 5px; font-weight: 700; }
  .cz-clue.locked { display: flex; flex-direction: column; align-items: flex-start; gap: 8px; }
  .cz-board { position: relative; display: flex; flex-direction: column; gap: 5px; }
  .cz-msg { position: absolute; left: 50%; top: calc(100% + 8px); z-index: 3; pointer-events: none; white-space: nowrap;
    padding: 6px 13px; border-radius: 999px; font-size: 12.5px; font-weight: 650; color: var(--l-text, #1d1d1f); border: 1px solid var(--l-border, rgba(0,0,0,.08));
    background: var(--l-glass, color-mix(in srgb, var(--l-surface-solid, #fff) 78%, transparent));
    -webkit-backdrop-filter: var(--l-glass-blur, blur(28px) saturate(180%)); backdrop-filter: var(--l-glass-blur, blur(28px) saturate(180%));
    box-shadow: var(--l-glass-shadow, 0 8px 24px rgba(0,0,0,.2));
    opacity: 0; transform: translate(-50%, -4px) scale(.94); filter: blur(4px);
    transition: opacity 160ms ease-out, filter 200ms ease-out, transform 280ms cubic-bezier(.2,.9,.25,1); }
  .cz-msg:empty { display: none; }
  .cz-msg.on { opacity: 1; transform: translate(-50%, 0) scale(1); filter: none; }
  .cz-row.bad .cz-t { border-color: var(--l-again, #ff3b30); background: color-mix(in srgb, var(--l-again, #ff3b30) 10%, var(--l-surface-solid, #fff)); }
  @media (prefers-reduced-transparency: reduce) { .cz-msg { background: var(--l-surface-solid, #fff); -webkit-backdrop-filter: none; backdrop-filter: none; } }
  @media (prefers-contrast: more) { .cz-msg { background: var(--l-surface-solid, #fff); border-color: var(--l-text, #1d1d1f); } }
  .cz-row { display: flex; gap: 5px; }
  .cz-t { width: var(--s); height: var(--s); border-radius: 9px; display: grid; place-items: center; box-sizing: border-box; text-transform: uppercase;
    font-weight: 760; font-size: calc(var(--s) * .46); background: var(--l-surface-solid, #fff); border: 2px solid color-mix(in srgb, var(--l-text, #000) 12%, transparent); }
  .cz-t.f { border-color: color-mix(in srgb, var(--l-text, #000) 40%, transparent); }
  :root:root .lg :is(.cz-t, .cz-k).ok { background: var(--l-good, #34c759); border-color: transparent; color: #fff; }
  :root:root .lg :is(.cz-t, .cz-k).near { background: #ffc400; border-color: transparent; color: #1d1d1f; }
  :root:root .lg :is(.cz-t, .cz-k).no { background: color-mix(in srgb, var(--l-text, #000) 34%, var(--l-surface-solid, #fff)); border-color: transparent; color: #fff; }
  .cz-kb { display: flex; flex-direction: column; gap: 6px; width: 100%; max-width: 440px; }
  .cz-kb div { display: flex; gap: 5px; justify-content: center; }
  :root:root .lg .cz-k { flex: 1 1 0; min-width: 0; max-width: 40px; height: 42px; border-radius: 8px; display: grid; place-items: center; font-size: 13px; font-weight: 650;
    background: color-mix(in srgb, var(--l-text, #000) 8%, transparent); }
  :root:root .lg .cz-k.wide { flex: 1.6 1 0; max-width: 64px; font-size: 12px; }
  .lg-wait { height: 100%; display: grid; place-items: center; text-align: center; padding: 20px; box-sizing: border-box; color: var(--l-text-2, #3a3a3c); font-size: 13.5px; line-height: 1.5; }
  /* ---- Match ---- */
  /* square cards, as big as the board allows (--s), in a grid that always fills its rows (--c) */
  .mt { height: 100%; box-sizing: border-box; display: grid; gap: 8px; padding: 34px 14px 14px;
    grid-template-columns: repeat(var(--c, 3), var(--s, 96px)); grid-auto-rows: var(--s, 96px); justify-content: center; align-content: center; }
  :root:root .lg .mt-c { position: relative; display: block; min-height: 0; border-radius: calc(var(--s, 96px) * .15); transition: transform 160ms ease-out; }
  :root:root .lg .mt-c:focus-visible { outline: 2.5px solid var(--l-accent, #0a84ff); outline-offset: 3px; }
  .mt-c .fc svg { width: calc(var(--e, 34px) * 1.15); height: calc(var(--e, 34px) * 1.15); display: block; }
  .mt-live { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
  .mt-c > i { position: absolute; inset: 0; border-radius: calc(var(--s, 96px) * .15); display: grid; place-items: center;
    font-style: normal; padding: 7px; box-sizing: border-box; text-align: center; overflow: hidden; }
  .mt-c .fc, .mt-c.up .bk { display: none; }
  .mt-c.up .fc { display: grid; }
  .mt-c .bk { background: linear-gradient(135deg, var(--l-accent, #0a84ff), color-mix(in srgb, var(--l-accent, #0a84ff) 55%, #7c3aed)); box-shadow: inset 0 0 0 1px rgba(255,255,255,.18); }
  .mt-c .bk::after { content: ""; width: 22%; height: 22%; border-radius: 50%; border: 3px solid rgba(255,255,255,.4); box-sizing: border-box; }
  .mt-c .fc { background: var(--l-surface-solid, #fff); border: 1px solid var(--l-border, rgba(0,0,0,.08)); padding: 0;
    font-size: var(--e, 34px); line-height: 1; font-family: "Apple Color Emoji", "Segoe UI Emoji", "Noto Color Emoji", "Twemoji Mozilla", sans-serif; }
  .mt-set { position: absolute; left: 0; right: 0; top: 10px; text-align: center; font-size: 11.5px; font-weight: 650; letter-spacing: .05em;
    text-transform: uppercase; color: var(--l-text-3, #8e8e93); pointer-events: none; }
  .mt-c.done .fc { background: color-mix(in srgb, var(--l-good, #34c759) 16%, var(--l-surface-solid, #fff)); border-color: transparent; }
  :root:root .lg .mt-c:not([data-open]):hover { transform: translateY(-2px); }
  @media (prefers-reduced-motion: reduce) { .mt-c { transition: none; } .lg .shake { animation: none; } .cz-msg { transform: translate(-50%, 0); filter: none; transition: opacity 120ms ease-out; } }`;

  /* ============================== YOUR ASSISTANT'S WORLD ==============================
     Glide flies your assistant through a world of its own, and in Snake it leads the way with a body,
     food and walls to match. Each world is one entry in world() below: its colours are [r, g, b]
     or CSS, and A (your theme's accent) is mixed in where it suits, so the world matches your theme.
     The sky, the scenery, the ground and the bits in the air are drawn once for the canvas's size
     and stamped every frame; the gates are drawn live, from gradients made once. */
  const TAU = Math.PI * 2, GW = 54, LIP = 10;   // a gate's width · the ground's picture starts LIP above the ground
  const PINK = [255, 79, 216], CYAN = [56, 245, 208], VIOLET = [139, 92, 246], AMBER = [255, 170, 80], CORAL = [255, 75, 110], WHITE = [255, 255, 255];
  const rgba = (c, a) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${a == null ? 1 : a})`;
  const css = (c) => (typeof c === "string" ? c : rgba(c));
  const mix = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
  const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
  const lum = (c) => (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]) / 255;
  const seeded = (n) => () => (n = (n * 16807) % 2147483647) / 2147483647;   // the same scenery every time it's drawn
  function rgbOf(cssColor, fallback) {   // [r, g, b] from any CSS colour
    const v = resolve(cssColor), m = v.match(/[\d.]+/g);
    if (!m || m.length < 3) return fallback;
    const k = /^color\(/.test(v) ? 255 : 1;
    return [m[0] * k, m[1] * k, m[2] * k];
  }
  // a picture drawn once at the screen's pixel density (w × h game units), then stamped
  function picture(w, h, k, paint) {
    const cv = document.createElement("canvas");
    cv.width = Math.max(1, Math.round(w * k)); cv.height = Math.max(1, Math.round(h * k));
    const g = cv.getContext("2d"); g.scale(cv.width / w, cv.height / h); paint(g, w, h); return cv;
  }
  const centred = (k, s, paint, ar = 1) => picture(s, s * ar, k, (g) => { g.translate(s / 2, (s * ar) / 2); paint(g, s); });
  const stamp = (c, pic, x, y, s) => c.drawImage(pic, x - s / 2, y - s / 2, s, s);
  function turned(c, pic, x, y, a, s, ar = 1) { c.save(); c.translate(x, y); c.rotate(a); c.drawImage(pic, -s / 2, (-s * ar) / 2, s, s * ar); c.restore(); }
  const hgrad = (c, x0, x1, stops) => { const g = c.createLinearGradient(x0, 0, x1, 0); stops.forEach(([o, col]) => g.addColorStop(o, css(col))); return g; };
  // a world that's bright by day, in a dark theme: the same place at dusk (multiplied by a deep blue,
  // which keeps its colours; whatever was see-through stays see-through)
  function dusk(cv) {
    const keep = document.createElement("canvas"); keep.width = cv.width; keep.height = cv.height; keep.getContext("2d").drawImage(cv, 0, 0);
    const g = cv.getContext("2d"); g.setTransform(1, 0, 0, 1, 0, 0);
    g.globalCompositeOperation = "multiply"; g.fillStyle = "rgb(104,114,170)"; g.fillRect(0, 0, cv.width, cv.height);
    g.globalCompositeOperation = "destination-in"; g.drawImage(keep, 0, 0);
    g.globalCompositeOperation = "source-over";
    return cv;
  }
  // a soft dot of light, one per colour
  const glows = new Map();
  function glow(col) {
    const key = col.map((v) => v | 0).join();
    let cv = glows.get(key);
    if (!cv) {
      cv = document.createElement("canvas"); cv.width = cv.height = 64;
      const g = cv.getContext("2d"), gr = g.createRadialGradient(32, 32, 0, 32, 32, 32);
      gr.addColorStop(0, rgba(mix(col, WHITE, 0.75))); gr.addColorStop(0.18, rgba(col, 0.9)); gr.addColorStop(0.5, rgba(col, 0.28)); gr.addColorStop(1, rgba(col, 0));
      g.fillStyle = gr; g.fillRect(0, 0, 64, 64);
      if (glows.size > 120) glows.clear();
      glows.set(key, cv);
    }
    return cv;
  }

  // small things, centred on 0,0 and about s across
  const SHAPE = {
    leaf(g, s, col) {
      g.fillStyle = rgba(col); g.beginPath(); g.moveTo(0, -s * 0.5);
      g.quadraticCurveTo(s * 0.44, -s * 0.05, 0, s * 0.5); g.quadraticCurveTo(-s * 0.44, -s * 0.05, 0, -s * 0.5); g.fill();
      g.strokeStyle = rgba(mix(col, [20, 70, 35], 0.45), 0.5); g.lineWidth = s * 0.05;
      g.beginPath(); g.moveTo(0, -s * 0.36); g.lineTo(0, s * 0.42); g.stroke();
    },
    petal(g, s, col) {
      const gr = g.createLinearGradient(0, s * 0.5, 0, -s * 0.5);
      gr.addColorStop(0, rgba(col)); gr.addColorStop(1, rgba(mix(col, WHITE, 0.65)));
      g.fillStyle = gr; g.beginPath(); g.moveTo(0, s * 0.5);
      g.bezierCurveTo(s * 0.46, s * 0.22, s * 0.32, -s * 0.36, 0, -s * 0.5); g.bezierCurveTo(-s * 0.32, -s * 0.36, -s * 0.46, s * 0.22, 0, s * 0.5); g.fill();
    },
    bubble(g, s, col) {
      g.fillStyle = rgba(col, 0.1); g.strokeStyle = rgba(col, 0.75); g.lineWidth = s * 0.08;
      g.beginPath(); g.arc(0, 0, s * 0.42, 0, TAU); g.fill(); g.stroke();
      g.fillStyle = "rgba(255,255,255,.8)"; g.beginPath(); g.arc(-s * 0.15, -s * 0.16, s * 0.09, 0, TAU); g.fill();
    },
    drop(g, s, col) {   // tip up
      const gr = g.createRadialGradient(-s * 0.08, s * 0.18, 0, 0, s * 0.12, s * 0.46);
      gr.addColorStop(0, rgba(mix(col, WHITE, 0.8), 0.95)); gr.addColorStop(0.6, rgba(col, 0.88)); gr.addColorStop(1, rgba(mix(col, [10, 30, 70], 0.4), 0.95));
      g.fillStyle = gr; g.beginPath(); g.moveTo(0, -s * 0.5);
      g.bezierCurveTo(s * 0.1, -s * 0.3, s * 0.34, -s * 0.08, s * 0.34, s * 0.16); g.arc(0, s * 0.16, s * 0.34, 0, Math.PI);
      g.bezierCurveTo(-s * 0.34, -s * 0.08, -s * 0.1, -s * 0.3, 0, -s * 0.5); g.fill();
      g.fillStyle = "rgba(255,255,255,.85)"; g.beginPath(); g.ellipse(-s * 0.13, s * 0.08, s * 0.055, s * 0.1, 0.35, 0, TAU); g.fill();
    },
    chrome(g, s, A) {   // a bead of liquid chrome
      const gr = g.createRadialGradient(-s * 0.16, -s * 0.18, 0, 0, 0, s * 0.5);
      gr.addColorStop(0, "#fff"); gr.addColorStop(0.35, "#e3e8f2"); gr.addColorStop(0.72, rgba(mix([132, 142, 162], A, 0.3))); gr.addColorStop(1, "#3c4354");
      g.fillStyle = gr; g.beginPath(); g.arc(0, 0, s * 0.5, 0, TAU); g.fill();
    },
    glass(g, s, col) {   // a bead of glass with light inside
      g.fillStyle = "rgba(12,12,34,.92)"; g.beginPath(); g.arc(0, 0, s * 0.5, 0, TAU); g.fill();
      const gr = g.createRadialGradient(s * 0.1, s * 0.14, 0, s * 0.1, s * 0.14, s * 0.46);
      gr.addColorStop(0, rgba(mix(col, WHITE, 0.4), 0.95)); gr.addColorStop(1, rgba(col, 0));
      g.fillStyle = gr; g.fill();
      g.fillStyle = "rgba(255,255,255,.75)"; g.beginPath(); g.ellipse(-s * 0.18, -s * 0.2, s * 0.13, s * 0.08, -0.6, 0, TAU); g.fill();
      g.strokeStyle = "rgba(255,255,255,.3)"; g.lineWidth = s * 0.05; g.beginPath(); g.arc(0, 0, s * 0.47, 0, TAU); g.stroke();
    },
    star(g, s, col) {
      g.fillStyle = rgba(col); g.beginPath();
      for (let i = 0; i < 10; i++) { const a = (i / 10) * TAU - Math.PI / 2, r = i % 2 ? s * 0.22 : s * 0.5; g.lineTo(Math.cos(a) * r, Math.sin(a) * r); }
      g.closePath(); g.fill();
    },
    glint(g, s, col, core) {   // a four-point sparkle on a soft glow (core: its colour, if not almost white)
      g.drawImage(glow(col), -s * 0.5, -s * 0.5, s, s);
      g.fillStyle = rgba(core || mix(col, WHITE, 0.6)); g.beginPath();
      for (let i = 0; i < 8; i++) { const a = (i / 8) * TAU - Math.PI / 2, r = i % 2 ? s * 0.07 : s * 0.5; g.lineTo(Math.cos(a) * r, Math.sin(a) * r); }
      g.closePath(); g.fill();
    },
    firefly(g, s, col, core) {   // a warm light with a bright heart (core: its colour, if not almost white)
      g.drawImage(glow(col), -s * 0.5, -s * 0.5, s, s);
      g.fillStyle = rgba(core || mix(col, WHITE, 0.45)); g.beginPath(); g.arc(0, 0, s * (core ? 0.17 : 0.13), 0, TAU); g.fill();
    },
    spark(g, s, col) {
      g.drawImage(glow(col), -s * 0.5, -s * 0.5, s, s);
      g.fillStyle = rgba(mix(col, WHITE, 0.3)); g.beginPath(); g.arc(0, 0, s * 0.12, 0, TAU); g.fill();
      g.strokeStyle = "rgba(255,255,255,.85)"; g.lineWidth = s * 0.05; g.lineCap = "round";
      g.beginPath(); g.moveTo(-s * 0.32, 0); g.lineTo(s * 0.32, 0); g.moveTo(0, -s * 0.32); g.lineTo(0, s * 0.32); g.stroke();
    },
    streak(g, s, col) {   // a short stroke of light (in a box a fifth as tall as it's wide)
      const gr = g.createLinearGradient(-s / 2, 0, s / 2, 0);
      gr.addColorStop(0, rgba(col, 0)); gr.addColorStop(0.8, rgba(mix(col, WHITE, 0.3), 0.9)); gr.addColorStop(1, rgba(WHITE, 1));
      g.fillStyle = gr; g.beginPath(); g.roundRect(-s / 2, -s * 0.06, s, s * 0.12, s * 0.06); g.fill();
    },
    bell(g, s, col) {   // a little jellyfish: a soft bell and a few trailing threads
      g.strokeStyle = rgba(col, 0.6); g.lineWidth = s * 0.05; g.lineCap = "round";
      for (const x of [-0.2, 0, 0.2]) { g.beginPath(); g.moveTo(x * s, s * 0.05); g.quadraticCurveTo((x + 0.08) * s, s * 0.28, x * s, s * 0.48); g.stroke(); }
      const gr = g.createRadialGradient(0, -s * 0.14, 0, 0, -s * 0.05, s * 0.42);
      gr.addColorStop(0, rgba(mix(col, WHITE, 0.7), 0.95)); gr.addColorStop(1, rgba(col, 0.6));
      g.fillStyle = gr; g.beginPath(); g.moveTo(-s * 0.4, s * 0.08); g.bezierCurveTo(-s * 0.42, -s * 0.46, s * 0.42, -s * 0.46, s * 0.4, s * 0.08);
      g.quadraticCurveTo(s * 0.2, s * 0.16, 0, s * 0.08); g.quadraticCurveTo(-s * 0.2, s * 0.16, -s * 0.4, s * 0.08); g.fill();
      g.strokeStyle = rgba(mix(col, WHITE, 0.4), 0.85); g.lineWidth = s * 0.04; g.stroke();
    },
    seed(g, s) {   // a seed, just sprouting
      g.strokeStyle = "#3fae6a"; g.lineWidth = s * 0.07; g.lineCap = "round";
      g.beginPath(); g.moveTo(0, -s * 0.1); g.quadraticCurveTo(s * 0.04, -s * 0.3, -s * 0.02, -s * 0.42); g.stroke();
      g.save(); g.translate(s * 0.12, -s * 0.38); g.rotate(1.1); SHAPE.leaf(g, s * 0.34, [95, 211, 141]); g.restore();
      const gr = g.createLinearGradient(-s * 0.3, -s * 0.2, s * 0.3, s * 0.45);
      gr.addColorStop(0, "#f6cf7a"); gr.addColorStop(1, "#b5722c");
      g.fillStyle = gr; g.beginPath(); g.ellipse(0, s * 0.14, s * 0.27, s * 0.32, 0.2, 0, TAU); g.fill();
      g.fillStyle = "rgba(255,255,255,.5)"; g.beginPath(); g.ellipse(-s * 0.09, s * 0.04, s * 0.06, s * 0.12, 0.2, 0, TAU); g.fill();
    },
    note(g, s, col) {   // ♪
      g.fillStyle = rgba(col);
      g.save(); g.translate(-s * 0.12, s * 0.26); g.rotate(-0.4); g.beginPath(); g.ellipse(0, 0, s * 0.2, s * 0.14, 0, 0, TAU); g.fill(); g.restore();
      g.fillRect(s * 0.04, -s * 0.44, s * 0.08, s * 0.68);
      g.beginPath(); g.moveTo(s * 0.12, -s * 0.44); g.quadraticCurveTo(s * 0.18, -s * 0.2, s * 0.36, -s * 0.12); g.quadraticCurveTo(s * 0.22, -s * 0.18, s * 0.12, -s * 0.24); g.fill();
    },
    crystal(g, s, cols) {   // a cut crystal in the aurora's colours
      const gr = g.createLinearGradient(-s * 0.3, -s * 0.5, s * 0.3, s * 0.5);
      cols.forEach((c, i) => gr.addColorStop(i / (cols.length - 1), rgba(c)));
      g.fillStyle = gr; g.beginPath(); g.moveTo(0, -s * 0.5); g.lineTo(s * 0.32, -s * 0.12); g.lineTo(0, s * 0.5); g.lineTo(-s * 0.32, -s * 0.12); g.closePath(); g.fill();
      g.strokeStyle = "rgba(255,255,255,.6)"; g.lineWidth = s * 0.04;
      g.beginPath(); g.moveTo(-s * 0.32, -s * 0.12); g.lineTo(s * 0.32, -s * 0.12); g.moveTo(0, -s * 0.5); g.lineTo(0, s * 0.5); g.stroke();
    },
  };

  // Each assistant's world. Glide: sky (top → bottom), lights in it and what else is up there (deco),
  // the scenery far off (far: drifts by at p × the speed), the gates, what floats in the air (fx),
  // the ground, and what to say when you bump into a gate (hit) or the ground (fall).
  // Snake: the board's tint (dusk: another for a dark theme), the body (link: a line through it, seg: its pieces; c: their colour),
  // the food and the walls; glow: an assistant made of light, which needs the dark behind it.
  function world(kind, A) {
    const sea = mix(A, CYAN, 0.4), water = mix(A, CYAN, 0.5), bloom = mix(A, PINK, 0.55), AU = [A, VIOLET, CORAL, AMBER, CYAN];
    const W = {
      pip: {   // a spring garden
        sky: ["#cde6fa", "#e4f2fa", "#f2f8e4"], lights: [[470, 40, 160, [255, 240, 200], 0.85]], deco: "clouds",
        far: { k: "hills", h: 104, p: 0.2, c: ["#d2ead3", "#b3dbbb"] },
        gate: { k: "stalk", c: ["#c4efd0", "#88d9a2", "#55bb7c", "#2f8f55"], leaf: [95, 211, 141] },
        fx: { k: "leaf", n: 8, c: [[95, 211, 141], [123, 224, 163], [255, 205, 70]] },
        ground: { k: "grass", c: ["#97d595", "#62a96a"], edge: "#c9efb4", d: [A, [255, 212, 59], [255, 122, 162]] },
        hit: "bumped into the bamboo", fall: "landed in the grass",
        snake: { tint: [95, 211, 141], link: "vine", seg: "leaf", food: "seed", wall: "hedge" },
      },
      drift: {   // the deep sea
        night: true, sky: ["#15507f", "#0d2f57", "#061427"], lights: [[280, -60, 330, sea, 0.32]], deco: "rays",
        far: { k: "reef", h: 120, p: 0.25, c: ["#0d2c4a", "#0e3150"] },
        gate: { k: "kelp", c: ["#5fd3a5", "#2f9a78", "#1c6b57"], blade: [64, 178, 138], bulb: [226, 196, 104] },
        fx: { k: "bubble", n: 12, c: [mix(sea, WHITE, 0.35)] },
        ground: { k: "sand", c: ["#2b4c66", "#132b40"], edge: "#4b7898", d: [[232, 217, 192], [255, 140, 170], [76, 168, 140]] },
        hit: "drifted into the kelp", fall: "sank to the sand",
        snake: { tint: sea, glow: true, seg: "bell", c: mix(sea, WHITE, 0.15), food: "plankton", wall: "rock" },
      },
      lotus: {   // a pond at dawn
        sky: ["#ffd3e3", "#ffe6dc", "#fff2e2"], lights: [[392, 236, 190, [255, 214, 196], 0.85]], deco: "mist",
        far: { k: "shore", h: 92, p: 0.2, c: ["#ecc9d8", "#d3b3c8"] },
        gate: { k: "reed", c: ["#a6dcb0", "#6fbb83", "#478f5d"], bud: bloom },
        fx: { k: "petal", n: 9, c: [mix(PINK, WHITE, 0.45), mix(PINK, WHITE, 0.65), mix(bloom, WHITE, 0.25)] },
        ground: { k: "water", c: ["#b8e3e0", "#86c6c8"], edge: "#e9fbf8", d: [[112, 186, 128], mix(PINK, WHITE, 0.4)] },
        hit: "brushed the reeds", fall: "dipped into the pond",
        snake: { tint: bloom, seg: "petal", c: mix(bloom, WHITE, 0.15), food: "dewdrop", wall: "stone" },
      },
      ember: {   // a forest at night
        night: true, sky: ["#2b2655", "#1c1a3a", "#0c0d1d"], lights: [[96, 64, 110, [255, 244, 214], 0.28]], deco: "stars", moon: [96, 64],
        far: { k: "pines", h: 132, p: 0.22, c: ["#1d1b40", "#13132b"] },
        gate: { k: "trunk", c: ["#5b4a74", "#3b2e54", "#241c37"], rim: AMBER },
        fx: { k: "firefly", n: 14, c: [[255, 196, 90], [190, 255, 120], [255, 236, 160]] },
        ground: { k: "moss", c: ["#1a1d2e", "#0c0e17"], edge: "#2c3a44", d: [[255, 196, 90]] },
        hit: "bumped into a tree", fall: "landed in the moss",
        snake: { tint: AMBER, dusk: [96, 80, 190], glow: true, link: "thread", seg: "firefly", food: "spark", fc: [255, 214, 120], wall: "log" },
      },
      dew: {   // rain on the window
        sky: ["#e9eef5", "#dce5ef", "#cdd8e5"], deco: "bokeh", bokeh: [mix(A, WHITE, 0.45), [255, 214, 170], [196, 214, 255]],
        far: { k: "skyline", h: 150, p: 0.15, c: ["#c0ccda", "#b0bdce"] },
        gate: { k: "ice", c: water },
        fx: { k: "rain", n: 10, c: [water] },
        ground: { k: "sill", c: ["#f3f6fa", "#c6d0dc"], edge: "#ffffff", d: [water] },
        hit: "bumped into an icicle", fall: "dripped onto the sill",
        snake: { tint: water, seg: "drop", c: water, food: "droplet", wall: "ice" },
      },
      orb: {   // light
        night: true, sky: ["#17123a", "#0d0b24", "#07071a"], lights: [[130, 80, 190, A, 0.3], [440, 60, 170, PINK, 0.2], [320, 280, 220, CYAN, 0.12]],
        far: { k: "orbs", h: 260, p: 0.18, c: [A, PINK, CYAN, VIOLET] },
        gate: { k: "glass", c: [A, PINK, CYAN] },
        fx: { k: "glint", n: 10, c: [mix(A, WHITE, 0.3), mix(PINK, WHITE, 0.3), mix(CYAN, WHITE, 0.3)] },
        ground: { k: "floor", c: ["#1b1740", "#0a0919"], edge: mix(A, WHITE, 0.35), d: [A, PINK, CYAN] },
        hit: "bumped into a pillar of light", fall: "touched the glass floor",
        snake: { tint: A, seg: "glass", food: "glint", wall: "glassblock" },
      },
      pulse: {   // sound
        night: true, sky: ["#131633", "#0d0f24", "#080915"], lights: [[280, 170, 280, A, 0.14]], deco: "grid",
        far: { k: "wave", h: 150, p: 0.3, c: [A, PINK, CYAN] },
        gate: { k: "eq", c: [A, PINK] },
        fx: { k: "ring", n: 6, c: [A, PINK, CYAN, VIOLET] },
        ground: { k: "line", c: ["#10122a", "#07080f"], edge: A, d: [A] },
        hit: "hit a high note", fall: "dropped to the bass line",
        snake: { tint: A, seg: "ring", ramp: [A, VIOLET, PINK], food: "note", wall: "speaker" },
      },
      nebula: {   // space
        night: true, sky: ["#0d0b28", "#08081b", "#050510"], lights: [[150, 100, 210, VIOLET, 0.24], [410, 170, 190, A, 0.18], [300, 50, 150, PINK, 0.12]], deco: "stars",
        far: { k: "space", h: 334, p: 0.08, c: [mix(A, CYAN, 0.4), [255, 200, 160]] },
        gate: { k: "stars", c: [mix(A, CYAN, 0.4)] },
        fx: { k: "twinkle", n: 12, c: [WHITE, mix(CYAN, WHITE, 0.4), mix(A, WHITE, 0.4)] },
        ground: { k: "dust", c: ["#2a2552", "#110e26"], edge: mix(A, CYAN, 0.5), d: [] },
        hit: "bumped into a constellation", fall: "landed on a little planet",
        snake: { tint: mix(A, VIOLET, 0.4), glow: true, link: "lines", seg: "star", c: mix(A, CYAN, 0.4), food: "star", wall: "asteroid" },
      },
      mercury: {   // chrome
        sky: ["#f1f3f7", "#dde2ea", "#bcc4d1"], lights: [[280, -80, 330, WHITE, 0.8]], deco: "sheen",
        far: { k: "spheres", h: 70, p: 0.2, c: [] },
        gate: { k: "chrome", c: [A] },
        fx: { k: "bead", n: 8, c: [WHITE] },
        ground: { k: "floor", c: ["#cfd5df", "#8f98a9"], edge: "#ffffff", d: [] },
        hit: "bumped into a chrome column", fall: "splashed onto the floor",
        snake: { tint: [150, 160, 182], seg: "chrome", food: "bead", wall: "chromeblock" },
      },
      aura: {   // the northern lights
        night: true, sky: ["#0c1430", "#0a0f22", "#070a16"], deco: "aurora", aurora: AU,
        far: { k: "peaks", h: 128, p: 0.18, c: ["#18213f", "#0f1630"], snow: mix(A, WHITE, 0.65) },
        gate: { k: "light", c: AU },
        fx: { k: "streak", n: 7, c: AU },
        ground: { k: "snow", c: ["#1c2645", "#0d1328"], edge: mix(A, WHITE, 0.55), d: [WHITE] },
        hit: "flew into a ribbon of light", fall: "landed in the snow",
        snake: { tint: A, seg: "hue", ramp: [CYAN, A, VIOLET, CORAL, AMBER], food: "crystal", wall: "crystalblock" },
      },
      flux: {   // ribbons of light
        night: true, sky: ["#130f2c", "#0d0b1f", "#08070f"], lights: [[430, 110, 230, VIOLET, 0.18], [110, 250, 210, A, 0.15]],
        far: { k: "ribbons", h: 230, p: 0.2, c: [A, VIOLET, CYAN, PINK] },
        gate: { k: "braid", c: [A, VIOLET, CYAN, PINK] },
        fx: { k: "spark", n: 10, c: [mix(A, WHITE, 0.3), mix(PINK, WHITE, 0.3), mix(CYAN, WHITE, 0.3)] },
        ground: { k: "line", c: ["#120f25", "#07060e"], edge: mix(A, PINK, 0.3), d: [VIOLET], wave: true },
        hit: "got tangled in a ribbon", fall: "slipped to the floor",
        snake: { tint: mix(A, VIOLET, 0.3), glow: true, link: "ribbon", ramp: [CYAN, A, VIOLET, PINK], food: "spark", fc: mix(A, PINK, 0.3), wall: "knot" },
      },
    };
    return W[kind] || W.pip;
  }

  // assistant looks made of light seem smaller than their box: in the games they're drawn a little bigger
  const GROW = { drift: 1.3, ember: 1.3, nebula: 1.15, flux: 1.25 };

  /* ---- Glide's sky and scenery (drawn once per size) ---- */
  function paintSky(g, w, h, wd, k) {
    const gr = g.createLinearGradient(0, 0, 0, h);
    wd.sky.forEach((c, i) => gr.addColorStop(i / (wd.sky.length - 1), c));
    g.fillStyle = gr; g.fillRect(0, 0, w, h);
    for (const [x, y, r, col, a] of wd.lights || []) {
      const l = g.createRadialGradient(x, y, 0, x, y, r);
      l.addColorStop(0, rgba(col, a)); l.addColorStop(1, rgba(col, 0));
      g.fillStyle = l; g.fillRect(0, 0, w, h);
    }
    if (wd.deco) DECO[wd.deco](g, w, h, wd, seeded(7), k);
  }
  const DECO = {
    clouds(g, w, h, wd, rnd) {   // a few soft clouds
      for (let i = 0; i < 4; i++) {
        const x = 50 + i * 135 + rnd() * 50, y = 34 + rnd() * 80, s = 0.7 + rnd() * 0.5;
        g.fillStyle = "rgba(255,255,255,.78)"; g.beginPath();
        for (const [dx, dy, r] of [[-28, 6, 13], [-10, -4, 19], [12, -1, 16], [30, 7, 12], [0, 9, 14]]) {
          g.moveTo(x + (dx + r * 1.3) * s, y + dy * s); g.ellipse(x + dx * s, y + dy * s, r * 1.3 * s, r * s, 0, 0, TAU);
        }
        g.fill();
      }
    },
    rays(g, w, h, wd, rnd) {   // light falling through the water
      const col = wd.lights[0][3];
      g.globalCompositeOperation = "lighter";
      for (let i = 0; i < 5; i++) {
        const x = 20 + i * 125 + rnd() * 40, gr = g.createLinearGradient(0, 0, 0, h * 0.9);
        gr.addColorStop(0, rgba(col, 0.15)); gr.addColorStop(1, rgba(col, 0));
        g.fillStyle = gr; g.beginPath(); g.moveTo(x - 12, 0); g.lineTo(x + 14, 0); g.lineTo(x + 90, h * 0.9); g.lineTo(x + 30, h * 0.9); g.closePath(); g.fill();
      }
      g.globalCompositeOperation = "source-over";
    },
    mist(g, w) {   // morning mist over the water
      for (const [y, a] of [[204, 0.26], [246, 0.2]]) {
        const gr = g.createLinearGradient(0, y - 24, 0, y + 24);
        gr.addColorStop(0, "rgba(255,255,255,0)"); gr.addColorStop(0.5, `rgba(255,255,255,${a})`); gr.addColorStop(1, "rgba(255,255,255,0)");
        g.fillStyle = gr; g.fillRect(0, y - 24, w, 48);
      }
    },
    stars(g, w, h, wd, rnd) {   // a sky full of small stars (and the moon, when there is one)
      for (let i = 0; i < 90; i++) {
        const x = rnd() * w, y = rnd() * h * 0.72, r = 0.35 + rnd() * rnd() * 1.3;
        g.fillStyle = `rgba(255,255,255,${(0.2 + rnd() * 0.65).toFixed(2)})`; g.beginPath(); g.arc(x, y, r, 0, TAU); g.fill();
      }
      if (wd.moon) {
        const [x, y] = wd.moon, m = g.createRadialGradient(x - 4, y - 5, 2, x, y, 15);
        m.addColorStop(0, "#fffaf0"); m.addColorStop(1, "#e6dcc2");
        g.fillStyle = m; g.beginPath(); g.arc(x, y, 14, 0, TAU); g.fill();
        g.fillStyle = "rgba(170,160,130,.22)";
        for (const [dx, dy, r] of [[-4, 3, 3], [5, -3, 2], [3, 6, 1.6]]) { g.beginPath(); g.arc(x + dx, y + dy, r, 0, TAU); g.fill(); }
      }
    },
    bokeh(g, w, h, wd, rnd, k) {   // lights in the street, out of focus through the wet glass, and drops resting on it
      g.filter = `blur(${(1.2 * k).toFixed(1)}px)`;
      for (let i = 0; i < 24; i++) {
        const x = rnd() * w, y = 30 + rnd() * (h - 150), r = 7 + rnd() * 20;
        g.fillStyle = rgba(wd.bokeh[i % wd.bokeh.length], 0.16 + rnd() * 0.22); g.beginPath(); g.arc(x, y, r, 0, TAU); g.fill();
      }
      g.filter = "none";
      for (let i = 0; i < 30; i++) {
        const x = rnd() * w, y = rnd() * (h - 70), r = 0.9 + rnd() * 2.4;
        g.fillStyle = "rgba(255,255,255,.4)"; g.strokeStyle = "rgba(80,100,130,.22)"; g.lineWidth = 0.7;
        g.beginPath(); g.arc(x, y, r, 0, TAU); g.fill(); g.stroke();
        g.fillStyle = "rgba(255,255,255,.9)"; g.beginPath(); g.arc(x - r * 0.3, y - r * 0.35, r * 0.28, 0, TAU); g.fill();
      }
    },
    grid(g, w, h) {   // faint lines, like a studio's screen
      g.fillStyle = "rgba(255,255,255,.035)";
      for (let y = 24; y < h; y += 24) g.fillRect(0, y, w, 1);
      for (let x = 28; x < w; x += 56) g.fillRect(x, 0, 1, h);
    },
    sheen(g, w, h) {   // the bright line where floor meets sky in a studio
      const gr = g.createLinearGradient(0, h * 0.5, 0, h * 0.8);
      gr.addColorStop(0, "rgba(255,255,255,0)"); gr.addColorStop(0.6, "rgba(255,255,255,.55)"); gr.addColorStop(1, "rgba(255,255,255,0)");
      g.fillStyle = gr; g.fillRect(0, h * 0.5, w, h * 0.3);
    },
    aurora(g, w, h, wd, rnd, k) {   // curtains of light over a starry sky
      DECO.stars(g, w, h, {}, rnd);
      g.globalCompositeOperation = "lighter"; g.filter = `blur(${(6 * k).toFixed(1)}px)`;
      [[wd.aurora[0], 70, 0], [wd.aurora[4], 112, 2], [wd.aurora[1], 150, 4]].forEach(([col, base, ph]) => {
        const y = (x) => base + Math.sin((x / w) * TAU * 1.5 + ph) * 26 + Math.sin((x / w) * TAU * 4 + ph) * 8;
        const gr = g.createLinearGradient(0, base - 110, 0, base + 30);
        gr.addColorStop(0, rgba(col, 0)); gr.addColorStop(0.75, rgba(col, 0.42)); gr.addColorStop(1, rgba(col, 0));
        g.fillStyle = gr; g.beginPath(); g.moveTo(0, y(0));
        for (let x = 0; x <= w; x += 8) g.lineTo(x, y(x));
        for (let x = w; x >= 0; x -= 8) g.lineTo(x, y(x) - 80 - 20 * Math.sin((x / w) * TAU * 3 + ph));
        g.closePath(); g.fill();
      });
      g.filter = "none"; g.globalCompositeOperation = "source-over";
    },
  };
  // the scenery far off: a picture w wide that repeats seamlessly, its foot on the ground
  function ridge(g, w, h, col, base, amp, n1, n2, ph) {   // a smooth line of hills
    g.fillStyle = col; g.beginPath(); g.moveTo(0, h);
    for (let x = 0; x <= w; x += 4) g.lineTo(x, base - amp * (0.6 * Math.sin((x / w) * TAU * n1 + ph) + 0.4 * Math.sin((x / w) * TAU * n2 + ph * 1.7)));
    g.lineTo(w, h); g.closePath(); g.fill();
  }
  function pine(g, x, y, w, h) {   // a fir tree: three tiers on a short trunk
    g.fillRect(x - w * 0.06, y - h * 0.16, w * 0.12, h * 0.16);
    g.beginPath();
    for (let t = 0; t < 3; t++) { const by = y - h * (0.12 + t * 0.26), hw = (w / 2) * (1 - t * 0.24); g.moveTo(x - hw, by); g.lineTo(x, by - h * (0.42 - t * 0.04)); g.lineTo(x + hw, by); }
    g.fill();
  }
  const FAR = {
    hills(g, w, h, f) { ridge(g, w, h, f.c[0], h * 0.45, h * 0.2, 2, 5, 0.4); ridge(g, w, h, f.c[1], h * 0.72, h * 0.13, 3, 4, 2.1); },
    reef(g, w, h, f, rnd) {   // kelp far off, and the rocks it grows from
      g.strokeStyle = f.c[1]; g.lineCap = "round";
      for (let j = 0; j < 16; j++) {
        const x = ((j + rnd()) * w) / 16, top = h * (0.08 + rnd() * 0.4), ph = rnd() * 6;
        g.lineWidth = 2.5 + rnd() * 3;
        for (const dx of [-w, 0, w]) { g.beginPath(); for (let y = h; y >= top; y -= 6) g[y === h ? "moveTo" : "lineTo"](x + dx + Math.sin(y * 0.07 + ph) * 5, y); g.stroke(); }
      }
      ridge(g, w, h, f.c[0], h * 0.74, h * 0.12, 3, 7, 1);
    },
    shore(g, w, h, f, rnd) {   // round trees on the far shore
      f.c.forEach((col, i) => {
        const base = h * (0.62 + i * 0.2), n = 24 - i * 8;
        g.fillStyle = col; g.fillRect(0, base, w, h - base); g.beginPath();
        for (let j = 0; j < n; j++) {
          const x = ((j + rnd()) * w) / n, r = (7 + rnd() * 9) * (1 + i * 0.45);
          for (const dx of [-w, 0, w]) { g.moveTo(x + dx + r, base - r * 0.5); g.arc(x + dx, base - r * 0.5, r, 0, TAU); }
        }
        g.fill();
      });
    },
    pines(g, w, h, f, rnd) {   // a dark wood, two rows deep
      f.c.forEach((col, i) => {
        const base = h * (0.74 + i * 0.14), n = 17 - i * 6;
        g.fillStyle = col; g.fillRect(0, base, w, h - base);
        for (let j = 0; j < n; j++) {
          const x = ((j + 0.2 + rnd() * 0.6) * w) / n, th = h * (0.34 + rnd() * 0.22) * (1 + i * 0.4);
          for (const dx of [-w, 0, w]) pine(g, x + dx, base + 1, th * 0.44, th);
        }
      });
    },
    skyline(g, w, h, f, rnd, k) {   // the town through the wet window, out of focus
      const blocks = [];
      for (let j = 0; j < 18; j++) {
        const bw = 18 + rnd() * 26, bh = h * (0.28 + rnd() * 0.6), x = (j * w) / 18 + rnd() * 8, lit = [];
        for (let wy = h - bh + 8; wy < h - 8; wy += 11) for (let wx = 5; wx < bw - 6; wx += 8) if (rnd() < 0.22) lit.push([wx, wy]);
        blocks.push([x, bw, bh, j % 2, lit]);
      }
      g.filter = `blur(${(2 * k).toFixed(1)}px)`;
      for (const [x, bw, bh, ci, lit] of blocks) for (const dx of [-w, 0, w]) {
        g.fillStyle = f.c[ci]; g.fillRect(x + dx, h - bh, bw, bh + 2);
        g.fillStyle = "rgba(255,230,190,.6)"; for (const [wx, wy] of lit) g.fillRect(x + dx + wx, wy, 3.5, 4.5);
      }
      g.filter = "none";
    },
    orbs(g, w, h, f, rnd) {   // soft lights hanging in the dark
      for (let j = 0; j < 14; j++) {
        const x = rnd() * w, y = h * (0.1 + rnd() * 0.8), r = 6 + rnd() * 20, col = f.c[j % f.c.length], a = 0.12 + rnd() * 0.16;
        for (const dx of [-w, 0, w]) {
          const gr = g.createRadialGradient(x + dx, y, 0, x + dx, y, r);
          gr.addColorStop(0, rgba(mix(col, WHITE, 0.3), a)); gr.addColorStop(0.65, rgba(col, a * 0.7)); gr.addColorStop(1, rgba(col, 0));
          g.fillStyle = gr; g.fillRect(x + dx - r, y - r, r * 2, r * 2);
        }
      }
    },
    wave(g, w, h, f) {   // the sound, rolling by
      g.globalCompositeOperation = "lighter"; g.lineCap = "round";
      f.c.forEach((col, i) => {
        for (const [lw, a] of [[7, 0.04], [1.3, 0.22]]) {
          g.strokeStyle = rgba(col, a); g.lineWidth = lw; g.beginPath();
          for (let x = 0; x <= w; x += 3) { const u = x / w; g[x ? "lineTo" : "moveTo"](x, h / 2 + Math.sin(u * TAU * (3 + i) + i * 1.9) * h * 0.26 * (0.55 + 0.45 * Math.sin(u * TAU * 2 + i))); }
          g.stroke();
        }
      });
      g.globalCompositeOperation = "source-over";
    },
    space(g, w, h, f, rnd) {   // more stars, further off, and a small ringed planet
      const stars = [];
      for (let i = 0; i < 46; i++) stars.push([rnd() * w, rnd() * h * 0.9, 0.5 + rnd() * 1.1, 0.35 + rnd() * 0.5]);
      for (const [x, y, r, a] of stars) for (const dx of [-w, 0, w]) { g.fillStyle = `rgba(255,255,255,${a.toFixed(2)})`; g.beginPath(); g.arc(x + dx, y, r, 0, TAU); g.fill(); }
      const px = w * 0.7, py = h * 0.3, pr = 13, pg = g.createRadialGradient(px - 4, py - 5, 1, px, py, pr);
      pg.addColorStop(0, rgba(mix(f.c[1], WHITE, 0.4))); pg.addColorStop(1, rgba(mix(f.c[1], [40, 20, 60], 0.45)));
      g.strokeStyle = rgba(f.c[0], 0.55); g.lineWidth = 1.6;
      g.beginPath(); g.ellipse(px, py, pr * 2, pr * 0.5, -0.3, Math.PI, TAU); g.stroke();   // the ring behind it
      g.fillStyle = pg; g.beginPath(); g.arc(px, py, pr, 0, TAU); g.fill();
      g.beginPath(); g.ellipse(px, py, pr * 2, pr * 0.5, -0.3, 0, Math.PI); g.stroke();   // and in front
    },
    spheres(g, w, h, f, rnd) {   // chrome spheres resting far off
      const balls = [];
      for (let j = 0; j < 7; j++) balls.push([((j + rnd()) * w) / 7, 5 + rnd() * 11]);
      g.globalAlpha = 0.75;
      for (const [x, r] of balls) for (const dx of [-w, 0, w]) {
        const cx = x + dx, cy = h - 6 - r, gr = g.createRadialGradient(cx - r * 0.35, cy - r * 0.4, 0, cx, cy, r);
        g.fillStyle = "rgba(60,70,90,.16)"; g.beginPath(); g.ellipse(cx, h - 5, r * 1.1, 2.5, 0, 0, TAU); g.fill();
        gr.addColorStop(0, "#ffffff"); gr.addColorStop(0.45, "#cfd6e2"); gr.addColorStop(0.8, "#7f889b"); gr.addColorStop(1, "#59617a");
        g.fillStyle = gr; g.beginPath(); g.arc(cx, cy, r, 0, TAU); g.fill();
      }
      g.globalAlpha = 1;
    },
    peaks(g, w, h, f, rnd) {   // snowy mountains under the aurora
      f.c.forEach((col, i) => {
        const n = 7 - i * 2, tops = [];
        for (let j = 0; j < n; j++) tops.push(h * (0.12 + i * 0.22) + rnd() * h * 0.28);
        const gr = g.createLinearGradient(0, h * 0.1, 0, h);
        gr.addColorStop(0, rgba(f.snow, 0.85 - i * 0.35)); gr.addColorStop(0.32, col); gr.addColorStop(1, col);
        g.fillStyle = gr; g.beginPath(); g.moveTo(0, h);
        for (let j = 0; j <= n * 2; j++) g.lineTo((j / (n * 2)) * w, j % 2 ? h * (0.58 + i * 0.12) : tops[(j / 2) % n]);
        g.lineTo(w, h); g.closePath(); g.fill();
      });
    },
    ribbons(g, w, h, f) {   // ribbons of light, far off
      g.globalCompositeOperation = "lighter"; g.lineCap = "round";
      f.c.forEach((col, i) => {
        for (const [lw, a] of [[8, 0.035], [1.2, 0.22]]) {
          g.strokeStyle = rgba(col, a); g.lineWidth = lw; g.beginPath();
          for (let x = 0; x <= w; x += 3) { const u = x / w; g[x ? "lineTo" : "moveTo"](x, h * (0.28 + i * 0.14) + Math.sin(u * TAU * 2 + i * 1.3) * h * 0.16 + Math.sin(u * TAU * 5 + i) * h * 0.04); }
          g.stroke();
        }
      });
      g.globalCompositeOperation = "source-over";
    },
  };
  // the ground: a picture w wide that repeats, its surface LIP from the top (grass and such poke up above it)
  function soil(g, w, h, f) {
    const gr = g.createLinearGradient(0, LIP, 0, h);
    gr.addColorStop(0, css(f.c[0])); gr.addColorStop(1, css(f.c[1]));
    g.fillStyle = gr; g.fillRect(0, LIP, w, h - LIP);
    g.fillStyle = css(f.edge); g.fillRect(0, LIP, w, 1.6);
  }
  const twice = (w, f) => { for (const dx of [-w, 0, w]) f(dx); };   // drawn again a width either side, so it repeats seamlessly
  const GROUND = {
    grass(g, w, h, f, rnd) {
      soil(g, w, h, f);
      const blades = [], flowers = [];
      for (let i = 0; i < 170; i++) blades.push([rnd() * w, 3 + rnd() * 6, (rnd() - 0.5) * 5, rnd() < 0.5]);
      for (let i = 0; i < 12; i++) flowers.push([rnd() * w, LIP - 1 - rnd() * 4, f.d[i % f.d.length]]);
      g.lineCap = "round"; g.lineWidth = 1.6;
      for (const [x, bh, lean, light] of blades) twice(w, (dx) => {
        g.strokeStyle = light ? css(f.edge) : css(f.c[1]);
        g.beginPath(); g.moveTo(x + dx, LIP + 3); g.quadraticCurveTo(x + dx, LIP + 3 - bh * 0.6, x + dx + lean, LIP + 3 - bh); g.stroke();
      });
      for (const [x, y, col] of flowers) twice(w, (dx) => {
        g.fillStyle = rgba(col);
        for (let p = 0; p < 5; p++) { const a = (p / 5) * TAU; g.beginPath(); g.arc(x + dx + Math.cos(a) * 1.7, y + Math.sin(a) * 1.7, 1.3, 0, TAU); g.fill(); }
        g.fillStyle = "#fff6c8"; g.beginPath(); g.arc(x + dx, y, 0.9, 0, TAU); g.fill();
      });
    },
    sand(g, w, h, f, rnd) {   // the sea floor: ripples, pebbles, shells and little sea plants
      soil(g, w, h, f);
      const bits = [];
      for (let i = 0; i < 40; i++) bits.push([rnd() * w, LIP + 4 + rnd() * (h - LIP - 6), rnd()]);
      for (const [x, y, r] of bits) twice(w, (dx) => {
        if (r < 0.5) { g.strokeStyle = "rgba(120,170,200,.22)"; g.lineWidth = 1; g.beginPath(); g.moveTo(x + dx - 6, y); g.quadraticCurveTo(x + dx, y - 2, x + dx + 6, y); g.stroke(); }
        else if (r < 0.85) { g.fillStyle = "rgba(8,24,40,.45)"; g.beginPath(); g.ellipse(x + dx, y, 2 + r * 2, 1.3 + r, 0, 0, TAU); g.fill(); }
        else { g.fillStyle = rgba(f.d[0], 0.75); g.beginPath(); g.arc(x + dx, y, 2.4, Math.PI, TAU); g.fill(); }
      });
      const tufts = [];
      for (let i = 0; i < 10; i++) tufts.push([rnd() * w, 4 + rnd() * 5, f.d[1 + (i % 2)]]);
      g.lineCap = "round"; g.lineWidth = 1.8;
      for (const [x, th, col] of tufts) twice(w, (dx) => {
        g.strokeStyle = rgba(col, 0.75);
        for (const lean of [-2.5, 0, 2.5]) { g.beginPath(); g.moveTo(x + dx, LIP + 2); g.quadraticCurveTo(x + dx + lean * 0.3, LIP + 2 - th * 0.6, x + dx + lean, LIP + 2 - th); g.stroke(); }
      });
    },
    water(g, w, h, f, rnd) {   // the pond: ripples catching the light, and lily pads
      soil(g, w, h, f);
      const lines = [], pads = [];
      for (let i = 0; i < 30; i++) lines.push([rnd() * w, LIP + 4 + rnd() * (h - LIP - 6), 6 + rnd() * 16]);
      for (let i = 0; i < 6; i++) pads.push([((i + rnd() * 0.6) * w) / 6, LIP + 2 + rnd() * 3, 7 + rnd() * 4, i % 3 === 0]);
      g.strokeStyle = "rgba(255,255,255,.6)"; g.lineWidth = 1; g.lineCap = "round";
      for (const [x, y, l] of lines) twice(w, (dx) => { g.beginPath(); g.moveTo(x + dx, y); g.lineTo(x + dx + l, y); g.stroke(); });
      for (const [x, y, r, bloom] of pads) twice(w, (dx) => {
        g.fillStyle = rgba(f.d[0]); g.beginPath(); g.moveTo(x + dx, y); g.ellipse(x + dx, y, r, r * 0.38, 0, 0.3, TAU - 0.3); g.closePath(); g.fill();
        if (bloom) { g.fillStyle = rgba(f.d[1]); for (const a of [-0.6, 0, 0.6]) { g.beginPath(); g.ellipse(x + dx + Math.sin(a) * 3, y - 3, 1.8, 3.4, a, 0, TAU); g.fill(); } }
      });
    },
    moss(g, w, h, f, rnd) {   // the forest floor: tufts in the dark, and a glowing mushroom or two
      soil(g, w, h, f);
      const tufts = [], caps = [];
      for (let i = 0; i < 60; i++) tufts.push([rnd() * w, 3 + rnd() * 6, (rnd() - 0.5) * 4]);
      for (let i = 0; i < 4; i++) caps.push([((i + rnd()) * w) / 4, 3 + rnd() * 2]);
      g.strokeStyle = "#0a0c14"; g.lineWidth = 1.8; g.lineCap = "round";
      for (const [x, th, lean] of tufts) twice(w, (dx) => { g.beginPath(); g.moveTo(x + dx, LIP + 3); g.quadraticCurveTo(x + dx, LIP + 3 - th * 0.6, x + dx + lean, LIP + 3 - th); g.stroke(); });
      for (const [x, r] of caps) twice(w, (dx) => {
        g.globalAlpha = 0.6; g.drawImage(glow(f.d[0]), x + dx - r * 4, LIP - r * 4, r * 8, r * 8); g.globalAlpha = 1;
        g.fillStyle = "#e9dcc8"; g.fillRect(x + dx - 0.7, LIP - 2, 1.4, 4);
        g.fillStyle = rgba(f.d[0]); g.beginPath(); g.ellipse(x + dx, LIP - 2, r, r * 0.6, 0, Math.PI, TAU); g.fill();
      });
    },
    sill(g, w, h, f, rnd) {   // the window sill, a few drops resting on it
      soil(g, w, h, f);
      g.fillStyle = "rgba(255,255,255,.95)"; g.fillRect(0, LIP + 1.6, w, 1.4);
      g.fillStyle = "rgba(110,125,150,.18)"; g.fillRect(0, LIP + 6, w, 1);
      const drops = [];
      for (let i = 0; i < 9; i++) drops.push([rnd() * w, 1.5 + rnd() * 2]);
      for (const [x, r] of drops) twice(w, (dx) => {
        g.fillStyle = rgba(f.d[0], 0.55); g.beginPath(); g.ellipse(x + dx, LIP, r * 1.4, r, 0, Math.PI, TAU); g.fill();
        g.fillStyle = "rgba(255,255,255,.9)"; g.beginPath(); g.arc(x + dx - r * 0.4, LIP - r * 0.5, r * 0.3, 0, TAU); g.fill();
      });
    },
    floor(g, w, h, f, rnd) {   // a polished floor: a bright edge and the light reflected in it
      soil(g, w, h, f);
      const gr = g.createLinearGradient(0, LIP, 0, LIP + 9);
      gr.addColorStop(0, rgba(Array.isArray(f.edge) ? f.edge : WHITE, 0.45)); gr.addColorStop(1, "rgba(255,255,255,0)");
      g.fillStyle = gr; g.fillRect(0, LIP, w, 9);
      const shine = [];
      for (let i = 0; i < 9; i++) shine.push([rnd() * w, 3 + rnd() * 8, f.d.length ? f.d[i % f.d.length] : WHITE]);
      for (const [x, sw, col] of shine) twice(w, (dx) => { g.fillStyle = rgba(col, 0.13); g.fillRect(x + dx, LIP + 2, sw, h - LIP); });
    },
    line(g, w, h, f, rnd) {   // a bright baseline (Echo), or a ribbon along the floor (Flux)
      soil(g, w, h, f);
      g.globalAlpha = 0.5; g.drawImage(glow(f.edge), -40, LIP - 14, w + 80, 28); g.globalAlpha = 1;
      g.fillStyle = rgba(mix(f.edge, WHITE, 0.3)); g.fillRect(0, LIP, w, 1.4);
      if (f.wave) {
        g.strokeStyle = rgba(f.d[0], 0.55); g.lineWidth = 1.2; g.beginPath();
        for (let x = 0; x <= w; x += 4) g[x ? "lineTo" : "moveTo"](x, LIP + 8 + Math.sin((x / w) * TAU * 6) * 3);
        g.stroke();
      } else { g.fillStyle = rgba(f.d[0], 0.4); for (let x = 7; x < w; x += 14) g.fillRect(x, LIP + 4, 1, x % 56 === 7 ? 6 : 3); }
    },
    dust(g, w, h, f, rnd) {   // a little planet: its thin air glowing at the horizon, and craters
      soil(g, w, h, f);
      const air = g.createLinearGradient(0, 0, 0, LIP + 2);
      air.addColorStop(0, rgba(f.edge, 0)); air.addColorStop(1, rgba(f.edge, 0.35));
      g.fillStyle = air; g.fillRect(0, 0, w, LIP + 2);
      const craters = [];
      for (let i = 0; i < 16; i++) craters.push([rnd() * w, LIP + 5 + rnd() * (h - LIP - 8), 2 + rnd() * 4]);
      for (const [x, y, r] of craters) twice(w, (dx) => {
        g.fillStyle = "rgba(0,0,10,.3)"; g.beginPath(); g.ellipse(x + dx, y, r, r * 0.4, 0, 0, TAU); g.fill();
        g.strokeStyle = "rgba(255,255,255,.08)"; g.lineWidth = 0.8; g.beginPath(); g.ellipse(x + dx, y + 0.6, r, r * 0.4, 0, 0, Math.PI); g.stroke();
      });
    },
    snow(g, w, h, f, rnd) {   // snow, soft drifts and the odd sparkle
      soil(g, w, h, f);
      ridge(g, w, LIP + 4, rgba(mix(f.edge, [28, 38, 69], 0.5)), LIP + 1, 2.5, 5, 9, 0.6);
      g.fillStyle = css(f.edge); g.fillRect(0, LIP + 1, w, 1);
      const glints = [];
      for (let i = 0; i < 26; i++) glints.push([rnd() * w, LIP + 3 + rnd() * (h - LIP - 5), 0.4 + rnd() * 0.6]);
      for (const [x, y, a] of glints) twice(w, (dx) => { g.fillStyle = `rgba(255,255,255,${a.toFixed(2)})`; g.fillRect(x + dx, y, 1, 1); });
    },
  };

  /* ---- Glide's gates: each kind is a column standing on the ground, its end (y = 0) at the gap and
     its body running down len (the top one is the same column hung upside down). kit() makes the
     gradients once; make(g) gives a new gate anything of its own. ---- */
  const GATES = {
    stalk: {   // Pip: bamboo, with a sprig of leaves
      kit: (c, f) => ({ body: hgrad(c, 0, GW, [[0, f.c[0]], [0.22, f.c[1]], [0.6, f.c[2]], [1, f.c[3]]]), node: "rgba(30,90,50,.32)", lite: "rgba(255,255,255,.4)", leaf: f.leaf, leaf2: mix(f.leaf, WHITE, 0.25) }),
      draw(c, P, len) {
        c.fillStyle = P.body; c.beginPath(); c.roundRect(0, 0, GW, len, [18, 18, 0, 0]); c.fill();
        c.fillStyle = P.lite; c.fillRect(8, 10, 4, len);
        for (let y = 34; y < len; y += 50) { c.fillStyle = P.node; c.fillRect(0, y, GW, 3); c.fillStyle = P.lite; c.fillRect(0, y + 3, GW, 1.5); }
        c.save(); c.translate(GW + 4, 30); c.rotate(1.0); SHAPE.leaf(c, 20, P.leaf); c.restore();
        c.save(); c.translate(GW + 6, 40); c.rotate(1.9); SHAPE.leaf(c, 16, P.leaf2); c.restore();
      },
    },
    kelp: {   // Drift: kelp swaying in the current, floats at its tip
      kit: (c, f) => ({ stem: hgrad(c, GW / 2 - 9, GW / 2 + 9, [[0, f.c[0]], [0.45, f.c[1]], [1, f.c[2]]]), blade: rgba(f.blade, 0.95), blade2: rgba(mix(f.blade, [10, 60, 50], 0.35), 0.95), bulb: rgba(f.bulb) }),
      draw(c, P, len, top, t, g) {
        const sway = reduce ? 0 : Math.sin(t * 1.3 + g.seed) * 3;
        for (let y = 14, i = 0; y < len; y += 15, i++) {   // blades either side, behind the stem
          const side = i % 2 ? 1 : -1, x0 = GW / 2 + side * 6, w = side * (19 + (i % 3) * 3);
          c.fillStyle = i % 3 ? P.blade : P.blade2;
          c.beginPath(); c.moveTo(x0, y); c.quadraticCurveTo(x0 + w + sway, y + 2, x0 + w * 0.9 + sway * 1.4, y + 26); c.quadraticCurveTo(x0 + w * 0.3, y + 18, x0, y + 13); c.fill();
        }
        c.fillStyle = P.stem; c.beginPath(); c.roundRect(GW / 2 - 9, 10, 18, len, 9); c.fill();
        c.fillStyle = P.bulb;
        for (const [x, y, r] of [[GW / 2 - 8, 9, 6], [GW / 2 + 8, 14, 5]]) { c.beginPath(); c.arc(x, y, r, 0, TAU); c.fill(); }
        c.fillStyle = "rgba(255,255,255,.5)";
        for (const [x, y, r] of [[GW / 2 - 10, 7, 1.8], [GW / 2 + 6.5, 12.5, 1.5]]) { c.beginPath(); c.arc(x, y, r, 0, TAU); c.fill(); }
      },
    },
    reed: {   // Lotus: reeds, a lotus bud on a lily pad at the end
      kit: (c, f) => ({ stem: hgrad(c, 0, 14, [[0, f.c[0]], [0.5, f.c[1]], [1, f.c[2]]]), pad: css(f.c[1]),
        bud: hgrad(c, -12, 12, [[0, mix(f.bud, WHITE, 0.2)], [0.45, mix(f.bud, WHITE, 0.6)], [1, f.bud]]) }),
      draw(c, P, len) {
        c.fillStyle = P.stem;
        for (const [x, y] of [[5, 26], [20, 18], [35, 26]]) { c.save(); c.translate(x, 0); c.beginPath(); c.roundRect(0, y, 14, len, 7); c.fill(); c.restore(); }
        c.fillStyle = P.pad; c.beginPath(); c.ellipse(GW / 2, 27, GW / 2 + 2, 6, 0, 0, TAU); c.fill();
        c.fillStyle = P.bud;
        for (const r of [-0.6, 0.6, 0]) {
          c.save(); c.translate(GW / 2, 27); c.rotate(r); c.beginPath(); c.moveTo(0, 0);
          c.bezierCurveTo(13, -6, 9, -19, 0, -25); c.bezierCurveTo(-9, -19, -13, -6, 0, 0); c.fill(); c.restore();
        }
      },
    },
    trunk: {   // Ember: old trees, lit warm down one side by the fireflies
      kit: (c, f) => ({ bark: hgrad(c, 0, GW, [[0, f.c[0]], [0.35, f.c[1]], [1, f.c[2]]]), rim: hgrad(c, 0, GW, [[0, rgba(f.rim, 0.4)], [0.3, rgba(f.rim, 0)]]), glow: f.rim }),
      draw(c, P, len, top, t, g) {
        c.beginPath(); c.roundRect(0, 0, GW, len, [22, 22, 0, 0]);
        c.fillStyle = P.bark; c.fill(); c.fillStyle = P.rim; c.fill();
        c.strokeStyle = "rgba(12,8,24,.45)"; c.lineWidth = 1.5; c.lineCap = "round";
        for (let i = 0; i < 4; i++) {
          const x = 10 + i * 11.5, y0 = 16 + ((g.seed * (i + 3)) % 14);
          c.beginPath(); c.moveTo(x, y0);
          for (let y = y0 + 12; y < len; y += 12) c.lineTo(x + Math.sin(y * 0.045 + i * 1.7 + g.seed) * 2, y);
          c.stroke();
        }
        if (top) return;
        const pulse = reduce ? 0.8 : 0.65 + 0.35 * Math.sin(t * 1.6 + g.seed);   // a glowing mushroom on the trunk
        c.globalAlpha = pulse; c.drawImage(glow(P.glow), GW - 22, 22, 28, 28); c.globalAlpha = 1;
        c.fillStyle = "#e9dcc8"; c.fillRect(GW - 9, 36, 2, 5);
        c.fillStyle = rgba(mix(P.glow, WHITE, 0.25)); c.beginPath(); c.ellipse(GW - 8, 36, 5, 3, 0, Math.PI, TAU); c.fill();
      },
    },
    ice: {   // Dew: icicles, a drop forming at the tip
      kit: (c, f) => ({ body: hgrad(c, 0, GW, [[0, rgba(f.c, 0.62)], [0.18, rgba(mix(f.c, WHITE, 0.6), 0.5)], [0.5, rgba(mix(f.c, WHITE, 0.35), 0.38)], [1, rgba(mix(f.c, [20, 50, 90], 0.25), 0.62)]]), drop: f.c }),
      draw(c, P, len) {
        c.beginPath(); c.roundRect(0, 0, GW, len + 14, [24, 24, 0, 0]);
        c.fillStyle = P.body; c.fill();
        c.strokeStyle = "rgba(255,255,255,.85)"; c.lineWidth = 1.4; c.stroke();
        c.fillStyle = "rgba(255,255,255,.7)"; c.beginPath(); c.roundRect(9, 24, 4, len, 2); c.fill();
        c.fillStyle = "rgba(255,255,255,.35)"; c.fillRect(GW - 12, 30, 2, len);
        c.save(); c.translate(GW / 2, 10); c.rotate(Math.PI); SHAPE.drop(c, 20, P.drop); c.restore();
      },
    },
    glass: {   // Nova: pillars of glass with light inside
      kit: (c, f) => ({ dark: hgrad(c, 0, GW, [[0, "rgba(34,30,80,.8)"], [0.5, "rgba(12,10,34,.74)"], [1, "rgba(24,20,58,.82)"]]),
        beam: f.c.map((col) => hgrad(c, 6, GW - 6, [[0, rgba(col, 0)], [0.5, rgba(col, 0.55)], [1, rgba(col, 0)]])), cols: f.c }),
      make(g) { g.ci = Math.floor(Math.random() * 3); },
      draw(c, P, len, top, t, g) {
        c.beginPath(); c.roundRect(0, 0, GW, len, [27, 27, 0, 0]); c.fillStyle = P.dark; c.fill();
        c.strokeStyle = "rgba(255,255,255,.3)"; c.lineWidth = 1.2; c.stroke();
        c.globalCompositeOperation = "lighter";
        c.fillStyle = P.beam[g.ci]; c.fillRect(6, 16, GW - 12, len);
        c.globalAlpha = reduce ? 0.85 : 0.7 + 0.3 * Math.sin(t * 2 + g.seed);
        c.drawImage(glow(P.cols[g.ci]), GW / 2 - 26, -6, 52, 52);
        c.globalAlpha = 1; c.globalCompositeOperation = "source-over";
        c.fillStyle = "rgba(255,255,255,.16)"; c.fillRect(7, 22, 3, len);
      },
    },
    eq: {   // Echo: a level meter, its top light keeping the beat
      kit: (c, f) => ({ panel: "rgba(14,16,38,.72)", peak: rgba(mix(f.c[0], WHITE, 0.6)),
        seg: Array.from({ length: 26 }, (_, i) => rgba(mix(mix(f.c[0], WHITE, 0.2), f.c[1], Math.min(1, i / 12)), Math.max(0.28, 1 - i * 0.05))) }),
      draw(c, P, len, top, t, g) {
        c.fillStyle = P.panel; c.beginPath(); c.roundRect(0, 0, GW, len, 14); c.fill();
        for (let i = 0, y = 5; y < len; i++, y += 13) { c.fillStyle = P.seg[Math.min(i, P.seg.length - 1)]; c.beginPath(); c.roundRect(6, y, GW - 12, 9, 4); c.fill(); }
        if (reduce) return;
        c.globalAlpha = Math.pow(Math.max(0, Math.sin(t * 5 + g.seed)), 2) * 0.8;
        c.fillStyle = P.peak; c.beginPath(); c.roundRect(6, 5, GW - 12, 9, 4); c.fill(); c.globalAlpha = 1;
      },
    },
    stars: {   // Atlas: pillars of night sky, their stars joined up
      kit: (c, f) => ({ fill: hgrad(c, 0, GW, [[0, rgba(mix([34, 36, 92], f.c[0], 0.25), 0.86)], [0.5, "rgba(16,16,52,.72)"], [1, "rgba(30,28,80,.86)"]]), edge: rgba(f.c[0], 0.75), line: rgba(f.c[0], 0.55), star: mix(f.c[0], WHITE, 0.4) }),
      make(g) {
        const mk = () => { const a = [[GW / 2, 13, 7]]; for (let y = 34 + Math.random() * 10; y < 380; y += 22 + Math.random() * 26) a.push([10 + Math.random() * (GW - 20), y, 3 + Math.random() * 3]); return a; };
        g.up = mk(); g.dn = mk();
      },
      draw(c, P, len, top, t, g) {
        c.beginPath(); c.roundRect(0, 0, GW, len, [24, 24, 0, 0]); c.fillStyle = P.fill; c.fill();
        c.strokeStyle = P.edge; c.lineWidth = 1; c.stroke();
        const pts = top ? g.up : g.dn, dot = glow(P.star);
        c.strokeStyle = P.line; c.lineWidth = 0.9; c.beginPath();
        for (let i = 0; i < pts.length && pts[i][1] < len - 4; i++) c[i ? "lineTo" : "moveTo"](pts[i][0], pts[i][1]);
        c.stroke();
        for (let i = 0; i < pts.length && pts[i][1] < len - 4; i++) {
          const r = pts[i][2] * (reduce ? 1 : 0.85 + 0.15 * Math.sin(t * 2 + i + g.seed));
          c.drawImage(dot, pts[i][0] - r, pts[i][1] - r, r * 2, r * 2);
        }
      },
    },
    chrome: {   // Mercury: chrome columns with domed ends
      kit: (c, f) => {
        const dome = c.createRadialGradient(GW * 0.36, 12, 0, GW * 0.36, 12, 26);
        dome.addColorStop(0, "rgba(255,255,255,.95)"); dome.addColorStop(1, "rgba(255,255,255,0)");
        return { dome, body: hgrad(c, 0, GW, [[0, "#c9d1df"], [0.14, "#ffffff"], [0.32, "#a8b2c6"], [0.52, "#373e4f"], [0.66, mix(f.c[0], WHITE, 0.3)], [0.84, "#e2e8f3"], [1, "#8a94a8"]]) };
      },
      draw(c, P, len) {
        c.beginPath(); c.roundRect(0, 0, GW, len, [27, 27, 0, 0]); c.fillStyle = P.body; c.fill();
        c.fillStyle = P.dome; c.fill();
        c.fillStyle = "rgba(20,24,36,.28)"; c.fillRect(0, 42, GW, 3);   // a seam
        c.fillStyle = "rgba(255,255,255,.7)"; c.fillRect(0, 45, GW, 1);
      },
    },
    light: {   // Aura: columns of light, each its own colour
      kit: (c, f) => ({ cols: f.c,
        wash: f.c.map((col) => hgrad(c, 0, GW, [[0, rgba(col, 0.55)], [0.2, rgba(col, 0.16)], [0.5, rgba(col, 0.1)], [0.8, rgba(col, 0.16)], [1, rgba(col, 0.55)]])),
        core: f.c.map((col) => hgrad(c, GW / 2 - 7, GW / 2 + 7, [[0, rgba(col, 0)], [0.5, rgba(mix(col, WHITE, 0.5), 0.7)], [1, rgba(col, 0)]])) }),
      make(g) { g.ci = Math.floor(Math.random() * 5); },
      draw(c, P, len, top, t, g) {
        c.globalCompositeOperation = "lighter";
        c.beginPath(); c.roundRect(0, 0, GW, len, [27, 27, 0, 0]); c.fillStyle = P.wash[g.ci]; c.fill();
        c.fillStyle = P.core[g.ci]; c.fillRect(GW / 2 - 7, 10, 14, len);
        c.globalAlpha = reduce ? 0.85 : 0.7 + 0.3 * Math.sin(t * 1.7 + g.seed);
        c.drawImage(glow(P.cols[g.ci]), GW / 2 - 30, -12, 60, 60);
        c.globalAlpha = 1; c.globalCompositeOperation = "source-over";
      },
    },
    braid: {   // Flux: ribbons of light twisting round each other
      kit: (c, f) => ({ cols: f.c, rib: f.c.map((col) => rgba(mix(col, WHITE, 0.2), 0.9)),
        panel: hgrad(c, 0, GW, [[0, "rgba(28,22,64,.78)"], [0.5, "rgba(12,10,30,.62)"], [1, "rgba(28,22,64,.78)"]]) }),
      draw(c, P, len, top, t, g) {
        c.beginPath(); c.roundRect(0, 0, GW, len, [27, 27, 0, 0]); c.fillStyle = P.panel; c.fill();
        c.strokeStyle = "rgba(255,255,255,.14)"; c.lineWidth = 1; c.stroke();
        c.globalCompositeOperation = "lighter"; c.lineCap = "round"; c.lineWidth = 3;
        const ph = reduce ? 0 : t * 1.4;
        for (let r = 0; r < 3; r++) {
          c.strokeStyle = P.rib[r]; c.beginPath();
          for (let y = 10; y <= len; y += 5) c[y === 10 ? "moveTo" : "lineTo"](GW / 2 + Math.sin(y * 0.07 - ph + r * 2.094 + g.seed) * (GW / 2 - 9), y);
          c.stroke();
        }
        c.drawImage(glow(P.cols[0]), GW / 2 - 22, -4, 44, 44);
        c.globalCompositeOperation = "source-over";
      },
    },
  };

  /* ---- what floats about in Glide: init(p, anywhere) starts one (again), step(p, dt, t) moves it and
     says whether it's still there; carry is how much the passing world takes it along. Each is drawn
     from a small picture of its shape (one per colour), or live. ---- */
  const FX = {
    leaf: { carry: 0.55, shape: "leaf",
      init(p, any) { p.x = Math.random() * 600; p.y = any ? Math.random() * 320 : -12; p.vx = -6 + Math.random() * 10; p.vy = 14 + Math.random() * 14; p.a = Math.random() * TAU; p.va = (Math.random() - 0.5) * 2.2; p.s = 8 + Math.random() * 5; },
      step(p, dt, t) { p.x += (p.vx + Math.sin(t * 1.2 + p.ph) * 14) * dt; p.y += p.vy * dt; p.a += p.va * dt; return p.y < 345; } },
    petal: { carry: 0.45, shape: "petal",
      init(p, any) { FX.leaf.init(p, any); p.vy *= 0.75; p.s = 7 + Math.random() * 5; },
      step(p, dt, t) { p.x += (p.vx + Math.sin(t * 0.9 + p.ph) * 18) * dt; p.y += p.vy * dt; p.a += p.va * 0.7 * dt; return p.y < 345; } },
    bubble: { carry: 0.4, shape: "bubble",
      init(p, any) { p.x = Math.random() * 600; p.y = any ? 40 + Math.random() * 290 : 340; p.vy = -(16 + Math.random() * 22); p.s = 4 + Math.random() * 6; p.a = 0; },
      step(p, dt, t) { p.x += Math.sin(t * 2 + p.ph) * 8 * dt; p.y += p.vy * dt; return p.y > -10; } },
    bead: { carry: 0.4, shape: "chrome",
      init(p, any) { FX.bubble.init(p, any); p.vy *= 0.5; p.s = 4 + Math.random() * 5; },
      step(p, dt, t) { p.x += Math.sin(t * 1.5 + p.ph) * 6 * dt; p.y += p.vy * dt; return p.y > -10; } },
    firefly: { carry: 0.3, shape: "firefly",
      init(p) { p.x = Math.random() * 600; p.y = 70 + Math.random() * 240; p.s = 12 + Math.random() * 8; p.a = 0; },
      step(p, dt, t) { p.x += Math.sin(t * 0.5 + p.ph) * 14 * dt; p.y += Math.cos(t * 0.43 + p.ph * 1.3) * 10 * dt; p.al = 0.25 + 0.75 * Math.pow(Math.max(0, Math.sin(t * 1.3 + p.ph)), 2); return true; } },
    rain: { carry: 0, shape: "drop",   // drops running down the glass: the world moves on behind them
      init(p, any) { p.x = Math.random() * 560; p.y = any ? Math.random() * 300 : -8; p.vy = 24 + Math.random() * 50; p.s = 5 + Math.random() * 4; p.a = 0; },
      step(p, dt, t) { p.y += p.vy * dt; p.x += Math.sin(t * 3 + p.ph) * 3 * dt; return p.y < 330; } },
    glint: { carry: 0.35, shape: "glint",
      init(p) { p.x = Math.random() * 600; p.y = 20 + Math.random() * 290; p.s = 8 + Math.random() * 8; p.a = Math.random(); p.life = 0; p.dur = 1.8 + Math.random() * 1.6; },
      step(p, dt) { p.life += dt / p.dur; p.al = Math.sin(Math.min(1, p.life) * Math.PI); return p.life < 1; } },
    twinkle: { carry: 0.1, shape: "glint",
      init(p) { p.x = Math.random() * 600; p.y = 10 + Math.random() * 260; p.s = 5 + Math.random() * 6; p.a = 0; },
      step(p, dt, t) { p.al = 0.3 + 0.7 * Math.abs(Math.sin(t * 0.7 + p.ph)); return true; } },
    streak: { carry: 0.15, shape: "streak", ar: 0.2,
      init(p) { p.x = 80 + Math.random() * 560; p.y = 10 + Math.random() * 170; p.vx = -(50 + Math.random() * 40); p.vy = 14 + Math.random() * 12; p.a = Math.atan2(p.vy, p.vx) + Math.PI; p.s = 26 + Math.random() * 18; p.life = 0; p.dur = 1.4 + Math.random(); },
      step(p, dt) { p.x += p.vx * dt; p.y += p.vy * dt; p.life += dt / p.dur; p.al = Math.sin(Math.min(1, p.life) * Math.PI) * 0.8; return p.life < 1; } },
    spark: { carry: 0.5, shape: "spark",
      init(p) { p.x = Math.random() * 600; p.y = 20 + Math.random() * 290; p.s = 7 + Math.random() * 6; p.a = 0; },
      step(p, dt, t) { p.x += Math.cos(t * 0.9 + p.ph) * 22 * dt; p.y += Math.sin(t * 1.3 + p.ph) * 16 * dt; p.al = 0.45 + 0.55 * Math.sin(t * 2.6 + p.ph) ** 2; return true; } },
    ring: { carry: 0.45, live: true,   // rings of sound, spreading and fading
      init(p) { p.x = Math.random() * 600; p.y = 30 + Math.random() * 270; p.s = 18 + Math.random() * 16; p.life = 0; p.dur = 2 + Math.random() * 1.6; },
      step(p, dt) { p.life += dt / p.dur; return p.life < 1; },
      draw(c, p, cols) { c.strokeStyle = cols[p.ci]; c.globalAlpha = (1 - p.life) * Math.min(1, p.life * 6) * 0.4; c.lineWidth = 1.4; c.beginPath(); c.arc(p.x, p.y, 3 + p.life * p.s, 0, TAU); c.stroke(); c.globalAlpha = 1; } },
  };

  /* ---- Snake in each world: the body's pieces (pics drawn once; piece(c, P, i, x, y, a, f, t, R) puts
     piece i, 1 next to the head, at x, y facing a (towards the head), at f of full size; R is a ramp of
     colours for the ones drawn live), the line through the body, the food and the walls ---- */
  const BODY = {
    leaf: {   // Pip: a vine, with leaves
      pics: (k) => [centred(k, 12, (g, s) => SHAPE.leaf(g, s, [95, 211, 141])), centred(k, 12, (g, s) => SHAPE.leaf(g, s, [123, 224, 163]))],
      piece(c, P, i, x, y, a, f) { const side = i % 2 ? 1 : -1, d = a + Math.PI + side * 1.05, s = 12.5 * f; turned(c, P[i % 2], x + Math.cos(d) * s * 0.38, y + Math.sin(d) * s * 0.38, d + Math.PI / 2, s); },
    },
    bell: {   // Drift: a string of little jellyfish
      pics: (k, sn) => [centred(k, 16, (g, s) => SHAPE.bell(g, s, sn.c))],
      piece(c, P, i, x, y, a, f, t) { stamp(c, P[0], x, y + (reduce ? 0 : Math.sin(t * 3 - i * 0.6) * 1.2), 17 * f); },
    },
    petal: {   // Lotus: petals
      pics: (k, sn) => [centred(k, 16, (g, s) => SHAPE.petal(g, s, sn.c)), centred(k, 16, (g, s) => SHAPE.petal(g, s, mix(sn.c, WHITE, 0.35)))],
      piece(c, P, i, x, y, a, f) { turned(c, P[i % 2], x, y, a - Math.PI / 2 + (i % 2 ? 0.35 : -0.35), 18 * f); },
    },
    firefly: {   // Ember: a chain of fireflies
      pics: (k, sn, A, dark) => [[255, 196, 90], [190, 255, 120]].map((col) => centred(k, 20, (g, s) => SHAPE.firefly(g, s, col, dark ? null : mix(col, [120, 60, 0], 0.3)))),
      piece(c, P, i, x, y, a, f, t) { c.globalAlpha = reduce ? 1 : 0.72 + 0.28 * Math.sin(t * 4 - i * 0.9); stamp(c, P[i % 3 ? 0 : 1], x, y, 21 * f); c.globalAlpha = 1; },
    },
    drop: {   // Dew: a run of droplets
      pics: (k, sn) => [centred(k, 16, (g, s) => SHAPE.drop(g, s, sn.c))],
      piece(c, P, i, x, y, a, f) { turned(c, P[0], x, y, a - Math.PI / 2, 16 * f); },
    },
    glass: {   // Nova: beads of glass with light inside
      pics: (k, sn, A) => [A, PINK, CYAN].map((col) => centred(k, 16, (g, s) => SHAPE.glass(g, s, col))),
      piece(c, P, i, x, y, a, f) { stamp(c, P[i % 3], x, y, 16 * f); },
    },
    ring: {   // Echo: rings, rippling down its length
      piece(c, P, i, x, y, a, f, t, R) { c.strokeStyle = R[(i * 2) % R.length]; c.lineWidth = 2.2 * f + 0.6; c.beginPath(); c.arc(x, y, (4.6 + (reduce ? 0 : 1.6 * Math.sin(t * 6 - i * 0.7))) * f + 1, 0, TAU); c.stroke(); },
    },
    star: {   // Atlas: stars, joined by fine lines
      pics: (k, sn, A, dark) => [centred(k, 14, (g, s) => { g.drawImage(glow(sn.c), -s / 2, -s / 2, s, s); SHAPE.star(g, s * 0.62, dark ? mix(sn.c, WHITE, 0.55) : mix(sn.c, [20, 24, 70], 0.25)); })],
      piece(c, P, i, x, y, a, f) { stamp(c, P[0], x, y, 15 * f); },
    },
    chrome: {   // Mercury: beads of chrome
      pics: (k, sn, A) => [centred(k, 16, (g, s) => SHAPE.chrome(g, s, A))],
      piece(c, P, i, x, y, a, f) { stamp(c, P[0], x, y, 16 * f); },
    },
    hue: {   // Aura: beads of light that shift colour down its length
      pics: (k) => [centred(k, 16, (g, s) => { const gr = g.createRadialGradient(-s * 0.15, -s * 0.18, 0, 0, 0, s / 2); gr.addColorStop(0, "rgba(255,255,255,.75)"); gr.addColorStop(0.45, "rgba(255,255,255,0)"); g.fillStyle = gr; g.beginPath(); g.arc(0, 0, s / 2, 0, TAU); g.fill(); })],
      piece(c, P, i, x, y, a, f, t, R) {
        const s = 15 * f;
        c.fillStyle = R[Math.floor(i * 1.5 + (reduce ? 0 : t * 6)) % R.length]; c.beginPath(); c.arc(x, y, s / 2, 0, TAU); c.fill();
        stamp(c, P[0], x, y, s);   // and a shine on top
      },
    },
  };
  const FOOD = {   // (g, s, snake's world, dark board, accent): drawn once, centred, about s across
    seed: (g, s) => SHAPE.seed(g, s),
    plankton(g, s, sn, dark) {
      const col = dark ? mix(sn.c, WHITE, 0.3) : mix(sn.c, [0, 50, 90], 0.3);
      for (const [x, y, r] of [[-0.2, -0.08, 0.17], [0.2, -0.14, 0.13], [0.02, 0.2, 0.15]]) {
        g.drawImage(glow(col), (x - r * 1.8) * s, (y - r * 1.8) * s, r * 3.6 * s, r * 3.6 * s);
        g.fillStyle = rgba(col); g.beginPath(); g.arc(x * s, y * s, r * s * 0.55, 0, TAU); g.fill();
      }
    },
    dewdrop: (g, s) => SHAPE.drop(g, s * 0.9, mix(PINK, WHITE, 0.4)),
    droplet: (g, s, sn) => SHAPE.drop(g, s * 0.9, sn.c),
    spark: (g, s, sn, dark) => (dark ? SHAPE.spark(g, s * 1.15, sn.fc) : SHAPE.glint(g, s * 1.1, sn.fc, mix(sn.fc, [70, 30, 0], 0.35))),
    glint: (g, s, sn, dark, A) => SHAPE.glint(g, s * 1.15, dark ? mix(A, WHITE, 0.3) : A, dark ? null : mix(A, [0, 0, 30], 0.15)),
    note: (g, s, sn, dark, A) => SHAPE.note(g, s * 0.9, dark ? mix(A, WHITE, 0.2) : A),
    star(g, s, sn, dark) { g.drawImage(glow(sn.c), -s * 0.55, -s * 0.55, s * 1.1, s * 1.1); SHAPE.star(g, s * 0.82, dark ? mix(sn.c, WHITE, 0.6) : mix(sn.c, [20, 24, 70], 0.2)); },
    bead: (g, s, sn, dark, A) => SHAPE.chrome(g, s * 0.78, A),
    crystal: (g, s, sn, dark, A) => SHAPE.crystal(g, s, [A, VIOLET, CORAL, AMBER, CYAN]),
  };
  const WALL = {   // (g, s cell, accent): one block of wall
    hedge(g, s) { block(g, s, ["#86d49c", "#3f9d5f"], 6); g.fillStyle = "rgba(20,80,40,.28)"; for (const [x, y] of [[0.3, 0.32], [0.66, 0.5], [0.38, 0.7], [0.72, 0.24]]) { g.beginPath(); g.arc(x * s, y * s, s * 0.09, 0, TAU); g.fill(); } },
    rock(g, s) { block(g, s, ["#3b7397", "#1b4363"], 8); g.fillStyle = "rgba(255,255,255,.18)"; g.beginPath(); g.ellipse(s * 0.36, s * 0.3, s * 0.18, s * 0.08, -0.4, 0, TAU); g.fill(); },
    stone(g, s) { block(g, s, ["#f3e8ee", "#cdb9c7"], 8); g.fillStyle = "rgba(255,255,255,.55)"; g.beginPath(); g.ellipse(s * 0.38, s * 0.3, s * 0.18, s * 0.07, -0.3, 0, TAU); g.fill(); },
    log(g, s) { block(g, s, ["#6c5686", "#3a2c52"], 5); g.strokeStyle = "rgba(255,214,160,.25)"; g.lineWidth = 1; g.beginPath(); g.moveTo(s * 0.2, s * 0.35); g.lineTo(s * 0.8, s * 0.35); g.moveTo(s * 0.25, s * 0.62); g.lineTo(s * 0.7, s * 0.62); g.stroke(); },
    ice(g, s, A) { const w = mix(A, CYAN, 0.5); block(g, s, [rgba(mix(w, WHITE, 0.55), 0.85), rgba(w, 0.7)], 5); g.strokeStyle = "rgba(255,255,255,.9)"; g.lineWidth = 1; g.stroke(); g.fillStyle = "rgba(255,255,255,.75)"; g.fillRect(s * 0.24, s * 0.22, s * 0.1, s * 0.5); },
    glassblock(g, s, A) { block(g, s, ["#25204d", "#0d0b22"], 6); g.globalCompositeOperation = "lighter"; g.globalAlpha = 0.55; g.drawImage(glow(A), s * 0.1, s * 0.1, s * 0.8, s * 0.8); g.globalAlpha = 1; g.globalCompositeOperation = "source-over"; g.strokeStyle = "rgba(255,255,255,.3)"; g.lineWidth = 1; g.beginPath(); g.roundRect(1.5, 1.5, s - 3, s - 3, 6); g.stroke(); },
    speaker(g, s, A) { block(g, s, ["#262a48", "#121428"], 5); g.strokeStyle = rgba(A, 0.9); g.lineWidth = 1.4; g.beginPath(); g.arc(s / 2, s / 2, s * 0.26, 0, TAU); g.stroke(); g.fillStyle = rgba(mix(A, WHITE, 0.4)); g.beginPath(); g.arc(s / 2, s / 2, s * 0.09, 0, TAU); g.fill(); },
    asteroid(g, s) {
      const gr = g.createLinearGradient(0, 0, s, s); gr.addColorStop(0, "#8f88a8"); gr.addColorStop(1, "#4a4463");
      g.fillStyle = gr; g.beginPath();
      [[0.5, 0.06], [0.84, 0.2], [0.94, 0.56], [0.74, 0.92], [0.34, 0.94], [0.08, 0.66], [0.12, 0.24]].forEach(([x, y], i) => g[i ? "lineTo" : "moveTo"](x * s, y * s));
      g.closePath(); g.fill();
      g.fillStyle = "rgba(30,24,50,.35)"; for (const [x, y, r] of [[0.38, 0.38, 0.1], [0.64, 0.62, 0.08], [0.32, 0.72, 0.06]]) { g.beginPath(); g.arc(x * s, y * s, r * s, 0, TAU); g.fill(); }
    },
    chromeblock(g, s, A) { block(g, s, ["#ffffff", "#8a94a8"], 6); const gr = g.createLinearGradient(0, 0, s, 0); gr.addColorStop(0.35, "rgba(55,62,79,0)"); gr.addColorStop(0.55, "rgba(55,62,79,.55)"); gr.addColorStop(0.75, rgba(mix(A, WHITE, 0.3), 0.5)); gr.addColorStop(1, "rgba(255,255,255,0)"); g.fillStyle = gr; g.beginPath(); g.roundRect(1, 1, s - 2, s - 2, 6); g.fill(); },
    crystalblock(g, s, A) { const gr = g.createLinearGradient(0, 0, s, s); [A, VIOLET, CORAL, AMBER, CYAN].forEach((c, i) => gr.addColorStop(i / 4, rgba(c, 0.85))); g.fillStyle = gr; g.beginPath(); g.roundRect(1, 1, s - 2, s - 2, 5); g.fill(); g.strokeStyle = "rgba(255,255,255,.55)"; g.lineWidth = 1; g.beginPath(); g.moveTo(1, s * 0.45); g.lineTo(s * 0.55, 1); g.moveTo(s * 0.45, s - 1); g.lineTo(s - 1, s * 0.55); g.stroke(); },
    knot(g, s, A) { block(g, s, ["#221c48", "#0f0c24"], 6); g.strokeStyle = rgba(mix(A, PINK, 0.3)); g.lineWidth = 1.6; g.beginPath(); g.ellipse(s / 2, s / 2, s * 0.3, s * 0.14, 0.7, 0, TAU); g.stroke(); g.strokeStyle = rgba(CYAN, 0.8); g.beginPath(); g.ellipse(s / 2, s / 2, s * 0.3, s * 0.14, -0.7, 0, TAU); g.stroke(); },
  };
  function block(g, s, cols, r) {   // a rounded block, lit from the top left
    const gr = g.createLinearGradient(0, 0, s * 0.4, s);
    gr.addColorStop(0, css(cols[0])); gr.addColorStop(1, css(cols[1]));
    g.fillStyle = gr; g.beginPath(); g.roundRect(1, 1, s - 2, s - 2, r); g.fill();
  }
  // a run of colours, there and back, for the pieces drawn live that change colour as they go
  function ramp(cols, n) {
    const seq = cols.concat(cols.slice(1, -1).reverse()), out = [];
    for (let i = 0; i < n; i++) { const u = (i / n) * seq.length, a = Math.floor(u); out.push(rgba(mix(seq[a], seq[(a + 1) % seq.length], u - a))); }
    return out;
  }

  // your assistant's stand-in until its picture is ready (or with no avatars on the page): a round face in your accent
  function standIn(c, x, y, r, A) {
    c.fillStyle = rgba(A); c.beginPath(); c.arc(x, y, r, 0, TAU); c.fill();
    c.fillStyle = "#fff"; for (const k of [-1, 1]) { c.beginPath(); c.arc(x + k * r * 0.36, y - r * 0.1, r * 0.16, 0, TAU); c.fill(); }
  }

  window.lumenGames = function (o) {
    if (window.__lumenGameClose) window.__lumenGameClose();
    if (!document.getElementById("lg-style")) { const st = document.createElement("style"); st.id = "lg-style"; st.textContent = STYLE; document.head.appendChild(st); }
    const data = o.games || { snake: {}, breakout: {} };
    const best = Object.assign({}, o.best), topLevel = Object.assign({}, o.level);
    const root = document.createElement("div");
    root.className = "lg";
    // your assistant: its look (Python says which; else the page's assistant) and its name for the copy
    const kind = o.kind || (window.LumenAvatars ? LumenAvatars.current() : "pip");
    const name = String(o.name || (window.LumenAvatars ? LumenAvatars.name() : "") || "Pip").trim() || "Pip";
    const bud = window.LumenAvatars ? LumenAvatars.wrap(kind, 40) : "";
    root.innerHTML = `<div class="lg-scrim"></div>
      <div class="lg-sheet" role="dialog" aria-label="Study games">
        <div class="lg-top"><div class="lg-bud">${bud}</div><div class="lg-t"><b>${esc(o.line || "Nice work!")}</b><span>${esc(o.caption || "")}${o.finish ? `<button class="lg-off" type="button">Don't show games after finishing</button>` : ""}</span></div>
          <div class="lg-hud"><div><small>Level</small><b class="lv">1</b></div><div><small>Score</small><b class="sc">0</b></div><div><small>Best</small><b class="bs">0</b></div></div>
          <button class="lg-x" title="Close (Esc)">×</button></div>
        <div class="lg-pickrow"><div class="lg-pick" role="tablist"></div>${o.party !== false ? `<span class="lg-div" aria-hidden="true"></span><button class="lg-party" type="button" title="Play with friends on their phones: quizzes, races and arcade battles"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="9" cy="8" r="3.2"/><path d="M3 19.5c.6-3.4 3-5.4 6-5.4s5.4 2 6 5.4"/><circle cx="16.8" cy="9" r="2.6"/><path d="M16.5 14.2c2.4.2 4 1.9 4.5 4.8"/></svg>Start a party</button>` : ""}</div>
        <div class="lg-stage"></div>
        <div class="lg-bot"><span class="lg-hint"></span><span class="lg-btns"></span></div>
      </div>`;
    document.body.appendChild(root);
    const $ = (s) => root.querySelector(s);
    const stage = $(".lg-stage"), pick = $(".lg-pick"), lvEl = $(".lv"), scEl = $(".sc"), bsEl = $(".bs"), btns = $(".lg-btns"), hintEl = $(".lg-hint");
    const sheet = $(".lg-sheet");
    if (!reduce) {
      $(".lg-scrim").animate([{ opacity: 0 }, { opacity: 1 }], { duration: ms(260), easing: "ease-out" });
      sheet.animate([{ opacity: 0, transform: "translate(-50%, -46%) scale(.96)", filter: "blur(6px)" }, { opacity: 1, transform: "translate(-50%, -50%)", filter: "blur(0)" }],
        { duration: ms(380), easing: "cubic-bezier(.2,.9,.25,1)" });
    }
    if (window.pycmd) pycmd("lumen:game:focus:1");   // Anki's one-key shortcuts pause while you play
    // remotes (remote_actions.py): a game is open, so Back, Again and Undo on a remote close it
    window.__lumenGameOpen = true;
    if (window.pycmd) pycmd("lumen:remote:flag:game:1");
    const hadFocus = document.activeElement;
    sheet.tabIndex = -1; sheet.focus({ preventScroll: true });   // Enter never presses a button behind the game
    // the ⌘K / Ctrl+K bar open over the games has the keyboard: what you type (and Esc) is the bar's, not the game's
    // (a key let go still reaches the game, so nothing held stays held). Games that open while it's up go under it,
    // and the bar keeps the keyboard; its Esc hands it to the game.
    const barUp = () => !!(window.lumenAssist && lumenAssist.barOpen && lumenAssist.barOpen());
    if (barUp() && lumenAssist.raise) lumenAssist.raise(root);
    let closed = false, cur = null;
    // a new theme while a game waits on its Start, Paused or Game over card: draw it again in the new colours
    const themeWatch = new MutationObserver(() => {
      const st = document.querySelector(".lg-stage");
      if (!closed && cur && (cur.id === "glide" || cur.id === "snake") && st && st.querySelector(".lg-cover")) open(cur.id);
    });
    themeWatch.observe(document.documentElement, { attributes: true, attributeFilter: ["data-lumen-theme", "class"] });
    const fitter = window.ResizeObserver ? new ResizeObserver(() => requestAnimationFrame(() => { if (!closed && cur && cur.fit) cur.fit(); })) : null;

    function close() {
      if (closed) return; closed = true;
      if (cur) cur.stop();
      if (fitter) fitter.disconnect();
      themeWatch.disconnect();
      try { if (hadFocus && hadFocus.isConnected && hadFocus.focus) hadFocus.focus({ preventScroll: true }); } catch (e) {}
      removeEventListener("keydown", onKey, true); removeEventListener("keyup", onKeyUp, true);
      if (window.pycmd) { pycmd("lumen:game:focus:0"); pycmd("lumen:remote:flag:game:0"); }
      window.__lumenGameClose = null; window.__lumenGameOpen = false;
      if (reduce) return root.remove();
      root.style.pointerEvents = "none";   // the page is usable the moment you close, not when the fade ends
      setTimeout(() => root.remove(), ms(200) + 150);
      $(".lg-scrim").animate([{ opacity: 1 }, { opacity: 0 }], { duration: ms(200), fill: "forwards" });
      sheet.animate([{ opacity: 1, transform: "translate(-50%, -50%)" }, { opacity: 0, transform: "translate(-50%, -48%) scale(.97)" }],
        { duration: ms(200), easing: "ease-in", fill: "forwards" }).onfinish = () => root.remove();
    }
    window.__lumenGameClose = close;
    $(".lg-x").onclick = close;
    const party = $(".lg-party");   // close the games the normal way (shortcuts come back), then open the Party window
    if (party) party.onclick = () => { close(); if (window.pycmd) pycmd("lumen:party:open"); };
    $(".lg-scrim").onclick = close;
    // only after a finish (never when you opened Games yourself): the off switch, right where the pop-up appears
    const off = $(".lg-off");
    if (off) off.onclick = () => { if (window.pycmd) pycmd("lumen:game:off"); close(); };
    function onKey(e) {
      if (barUp()) return;
      if (e.key === "Escape") { e.preventDefault(); e.stopImmediatePropagation(); close(); return; }
      try { if (cur && cur.keys && cur.keys(e)) { e.preventDefault(); e.stopImmediatePropagation(); } } catch (err) { snag(cur.id, err); }
    }
    function onKeyUp(e) { try { if (cur && cur.keyup && cur.keyup(e)) { e.preventDefault(); e.stopImmediatePropagation(); } } catch (err) { snag(cur.id, err); } }
    addEventListener("keydown", onKey, true);
    addEventListener("keyup", onKeyUp, true);

    /* ---------------- the game picker ---------------- */
    const available = () => ORDER.filter((id) => id in data);
    function drawPicker() {
      pick.innerHTML = available().map((id) => `<button data-g="${id}" role="tab" class="${cur && cur.id === id ? "on" : ""}">${NAMES[id]}</button>`).join("");
    }
    pick.onclick = (e) => { const b = e.target.closest("button"); if (b && (!cur || b.dataset.g !== cur.id)) open(b.dataset.g); };

    /* ---------------- shared pieces every game uses ---------------- */
    function bump(el) { if (!reduce) el.animate([{ transform: "scale(1)" }, { transform: "scale(1.18)" }, { transform: "scale(1)" }], { duration: ms(260), easing: "cubic-bezier(.3,.7,.3,1.4)" }); }
    function session(id) {
      const s = {
        id, level: 1, score: 0, dead: false, timers: [], offs: [], raf: 0, keys: null, keyup: null, fit: null,
        later(t, f) { const h = setTimeout(() => { if (!s.dead) f(); }, t); s.timers.push(h); return h; },
        // a listener on the page that goes when the game does
        listen(target, type, f) { target.addEventListener(type, f); s.offs.push(() => target.removeEventListener(type, f)); },
        // (a frame that throws stops this game cleanly with a way on, instead of freezing the sheet)
        loop(f) { const step = (now) => { if (s.dead) return; let more; try { more = f(now); } catch (e) { return snag(id, e); } if (more !== false) s.raf = requestAnimationFrame(step); }; s.raf = requestAnimationFrame(step); },
        setLevel(n) { s.level = n; lvEl.textContent = n; bump(lvEl); },
        add(points) { if (!points) return; s.score = Math.max(0, s.score + points); scEl.textContent = fmt(s.score); bump(scEl); },
        reset() { s.level = 1; s.score = 0; lvEl.textContent = "1"; scEl.textContent = "0"; },
        buttons(list) {
          btns.innerHTML = "";
          (list || []).forEach((b) => { const el = document.createElement("button"); el.className = b.primary ? "lg-pri" : "lg-sec"; el.textContent = b.label; el.onclick = b.fn; if (b.disabled) el.disabled = true; btns.appendChild(el); });
        },
        toast(title, sub) {
          const t = document.createElement("div"); t.className = "lg-toast"; t.innerHTML = esc(title) + (sub ? `<small>${esc(sub)}</small>` : "");
          stage.appendChild(t);
          if (!reduce) t.animate([{ opacity: 0, transform: "translate(-50%, -10px) scale(.94)" }, { opacity: 1, transform: "translate(-50%, 0)" }], { duration: ms(260), easing: "cubic-bezier(.2,.9,.25,1.1)" });
          setTimeout(() => { if (reduce) return t.remove(); t.animate([{ opacity: 1 }, { opacity: 0 }], { duration: ms(200), fill: "forwards" }).onfinish = () => t.remove(); }, 1400);
        },
        // keep the best score and the highest level reached (a run's end, or a level cleared in Match)
        record() {
          const better = s.score > (best[id] || 0);
          if (better) { best[id] = s.score; if (window.pycmd) pycmd(`lumen:game:best:${id}:${Math.round(s.score)}`); bsEl.textContent = fmt(s.score); }
          if (s.level > (topLevel[id] || 0)) { topLevel[id] = s.level; if (window.pycmd) pycmd(`lumen:game:level:${id}:${s.level}`); }
          return better;
        },
        // the end of a run: score, best, and what's next
        end(title, detail, next) {
          const better = s.record();
          const c = document.createElement("div"); c.className = "lg-cover";
          c.innerHTML = `<div class="in"><h3>${esc(title)}</h3><div class="big">${fmt(s.score)}</div>
            ${better && s.score ? `<div class="new">New best!</div>` : `<p>Best ${fmt(best[id] || 0)} · reached level ${s.level}</p>`}
            ${detail ? `<p>${detail}</p>` : ""}<div class="row"></div></div>`;
          stage.appendChild(c);
          const row = c.querySelector(".row");
          const mk = (label, fn, primary) => { const b = document.createElement("button"); b.className = primary ? "lg-pri" : "lg-sec"; b.textContent = label; b.onclick = fn; row.appendChild(b); };
          if (next) mk(next.label, () => { c.remove(); next.fn(); }, true);
          mk("Play again", () => open(id), !next);
          s.buttons([]);
          s.keys = (e) => enter(e, () => row.querySelector(".lg-pri").click());
          if (!reduce) c.animate([{ opacity: 0 }, { opacity: 1 }], { duration: ms(240) });
        },
        stop() { s.dead = true; s.timers.forEach(clearTimeout); cancelAnimationFrame(s.raf); s.offs.forEach((f) => f()); s.offs = []; },
      };
      return s;
    }
    // Enter or Space on a cover: a fresh press only (Space still held from the game doesn't start the next one)
    function enter(e, go) {
      if (e.key !== "Enter" && e.key !== " ") return false;
      if (!e.repeat) go();
      return true;
    }
    // a "press Start" cover for the arcade games
    function ready(s, title, rules, start) {
      const c = document.createElement("div"); c.className = "lg-cover";
      c.innerHTML = `<div class="in"><h3>${esc(title)}</h3><p>${rules}</p><div class="row"><button class="lg-pri">Start</button></div></div>`;
      stage.appendChild(c);
      const go = () => { c.remove(); start(); };
      c.querySelector(".lg-pri").onclick = go;
      s.keys = (e) => enter(e, go);
    }

    function open(id) {
      if (cur) cur.stop();
      stage.innerHTML = ""; stage.scrollTop = 0; btns.innerHTML = ""; stage.onmousemove = stage.onclick = stage.onpointerdown = null;
      cur = session(id);
      cur.reset();
      bsEl.textContent = best[id] ? fmt(best[id]) : "0";
      hintEl.textContent = HINTS[id];
      drawPicker();
      if (window.pycmd) pycmd("lumen:game:played:" + id);   // (the picker opens on it next time)
      try { ({ clozle, glide, match, snake, breakout })[id](cur); } catch (e) { snag(id, e); }
    }
    // Something went wrong inside a game: stop it, say so plainly, offer a way on, and note it in Anki's log
    // (so a crash on someone's computer can be found). The rest of the sheet keeps working.
    function snag(id, err) {
      try { if (cur) cur.stop(); } catch (e) {}
      try { if (window.pycmd) pycmd("lumen:game:error:" + id + ":" + String((err && (err.stack || err.message)) || err).slice(0, 600)); } catch (e) {}
      if (closed) return;
      stage.querySelectorAll(".lg-cover").forEach((c) => c.remove());
      const c = document.createElement("div"); c.className = "lg-cover";
      c.innerHTML = `<div class="in"><h3>${esc(NAMES[id] || "This game")} hit a snag</h3><p>Sorry about that. Your best scores are safe.</p><div class="row">
        <button class="lg-pri">Play again</button><button class="lg-sec">Pick another game</button></div></div>`;
      stage.appendChild(c);
      c.querySelector(".lg-pri").onclick = () => open(id);
      c.querySelector(".lg-sec").onclick = () => { c.remove(); const b = pick.querySelector("button:not(.on)") || pick.querySelector("button"); if (b) b.focus(); };
      if (cur) cur.keys = (e) => enter(e, () => open(id));
    }
    if (fitter) fitter.observe(stage);

    // a crisp canvas: 560 × 360 game units, drawn at the size it's shown (and the screen's pixel density)
    function canvas(s, redraw) {
      stage.innerHTML = `<canvas></canvas>`;
      const cv = stage.querySelector("canvas"), ctx = cv.getContext("2d");
      const size = () => {
        const w = Math.max(56, Math.min(stage.clientWidth, stage.clientHeight * 560 / 360)), h = w * 360 / 560, dpr = Math.min(2, devicePixelRatio || 1);
        cv.style.width = w + "px"; cv.style.height = h + "px";
        cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
        ctx.setTransform(cv.width / 560, 0, 0, cv.height / 360, 0, 0);
      };
      size();
      s.fit = () => { size(); redraw(); };
      return { cv, ctx };
    }

    /* ================================ CLOZLE ================================ */
    function clozle(s) {
      const words = shuffle((data.clozle.words || []).slice()), used = new Set();
      const deckWords = new Set((data.clozle.vocab || []).map((w) => String(w).toUpperCase()));   // your cards' own words count as real
      loadWords(data.clozle.dict);
      let word, guesses, guess, done, clueOpen, halved, tiles, keys, noteTimer = 0;
      const KB = ["QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"];
      function pickWord() {
        const band = [[4, 5], [5, 6], [6, 7], [7, 8]][s.level - 1] || [5, 9];
        let pool = words.filter((x) => !used.has(x.w) && x.w.length >= band[0] && x.w.length <= band[1]);
        if (!pool.length) pool = words.filter((x) => !used.has(x.w));
        if (!pool.length) { used.clear(); pool = words; }
        const w = pool[Math.floor(Math.random() * pool.length)]; used.add(w.w); return w;
      }
      const clueHTML = (filled) => esc(word.clue).split("_____").join(filled ? `<mark>${esc(word.w.toLowerCase())}</mark>` : `<mark>${word.w.length} letters</mark>`);
      function round() {
        word = pickWord(); guesses = []; guess = ""; done = false; halved = false;
        clueOpen = false;   // the card is a hint you can buy, from the very first word
        const L = word.w.length;
        stage.innerHTML = `<div class="cz"><div class="cz-clue"></div>
          <div class="cz-board">${Array.from({ length: 6 }, () => `<div class="cz-row">${"<div class='cz-t'></div>".repeat(L)}</div>`).join("")}<div class="cz-msg" role="status" aria-live="polite"></div></div>
          <div class="cz-kb">${KB.map((r, i) => `<div>${i === 2 ? `<button class="cz-k wide" data-k="Enter">Enter</button>` : ""}${[...r].map((ch) => `<button class="cz-k" data-k="${ch}">${ch}</button>`).join("")}${i === 2 ? `<button class="cz-k wide" data-k="Backspace">⌫</button>` : ""}</div>`).join("")}</div></div>`;
        tiles = [...stage.querySelectorAll(".cz-row")].map((r) => [...r.children]);
        keys = Object.fromEntries([...stage.querySelectorAll(".cz-k[data-k]")].map((b) => [b.dataset.k, b]));
        stage.querySelector(".cz-kb").onclick = (e) => { const b = e.target.closest("[data-k]"); if (b) press(b.dataset.k); };
        drawClue();
        fit();
        s.buttons([]);
        s.keys = (e) => { if (e.metaKey || e.ctrlKey || e.altKey) return false; const k = e.key.length === 1 ? e.key.toUpperCase() : e.key; if (/^[A-Z]$/.test(k) || k === "Enter" || k === "Backspace") { press(k); return true; } return false; };
      }
      // side by side when there's room (board left; the card and keyboard right), stacked in a narrow window
      function fit() {
        const cz = stage.querySelector(".cz"); if (!cz || !word) return;
        const L = word.w.length, pref = L <= 5 ? 52 : L <= 7 ? 46 : 40, W = stage.clientWidth - 28, H = stage.clientHeight - 28;
        const side = W >= 540;
        cz.classList.toggle("side", side);
        const room = side ? Math.min((H - 25 - 44) / 6, (W * 0.48 - (L - 1) * 5) / L)   // (44: room under the board for its note)
          : Math.min((H - cz.querySelector(".cz-clue").offsetHeight - cz.querySelector(".cz-kb").offsetHeight - 45) / 6, (W - (L - 1) * 5) / L);
        cz.style.setProperty("--s", Math.max(26, Math.min(pref, Math.floor(room))) + "px");
      }
      s.fit = fit;
      function drawClue() {
        const box = stage.querySelector(".cz-clue");
        if (clueOpen) { box.className = "cz-clue"; box.innerHTML = `<small>From your cards</small>${clueHTML(false)}`; return; }
        box.className = "cz-clue locked";
        box.innerHTML = `<span><small>The card</small>${word.w.length} letters · the card shows up after your 3rd guess</span><button class="lg-sec">Show it now · half points</button>`;
        box.querySelector("button").onclick = () => { clueOpen = true; halved = true; drawClue(); };
      }
      function press(k) {
        if (done) return;
        const row = tiles[guesses.length], L = word.w.length;
        if (k === "Backspace") { guess = guess.slice(0, -1); }
        else if (k === "Enter") return submit();
        else if (/^[A-Z]$/.test(k) && guess.length < L) {
          guess += k;
          const t = row[guess.length - 1];
          if (!reduce) t.animate([{ transform: "scale(1)" }, { transform: "scale(1.1)" }, { transform: "scale(1)" }], { duration: 120 });
        }
        row.forEach((t, i) => { t.textContent = guess[i] || ""; t.classList.toggle("f", i < guess.length); });
      }
      function grade(g, a) {
        const res = Array(a.length).fill("no"), left = {};
        for (let i = 0; i < a.length; i++) { if (g[i] === a[i]) res[i] = "ok"; else left[a[i]] = (left[a[i]] || 0) + 1; }
        for (let i = 0; i < a.length; i++) if (res[i] !== "ok" && left[g[i]] > 0) { res[i] = "near"; left[g[i]]--; }
        return res;
      }
      // a real word: in the English word list, in your cards, or the answer itself
      const isWord = (g) => g === word.w || deckWords.has(g) || !wordList.set || wordList.set.has(g);
      function shake(row) {
        const r = row[0].parentElement;
        if (reduce) {   // no movement: the row lights up briefly instead
          r.classList.add("bad"); s.later(650, () => r.classList.remove("bad")); return;
        }
        r.classList.remove("shake"); void r.offsetWidth; r.classList.add("shake");
      }
      // a small note under the board for a moment
      function note(text) {
        const m = stage.querySelector(".cz-msg"); if (!m) return;
        clearTimeout(noteTimer);
        m.textContent = text;
        void m.offsetWidth; m.classList.add("on");
        noteTimer = s.later(1500, () => { m.classList.remove("on"); noteTimer = s.later(320, () => { m.textContent = ""; }); });
      }
      function submit() {
        const row = tiles[guesses.length], L = word.w.length;
        if (guess.length < L) { shake(row); s.toast("Not enough letters"); return; }
        if (!isWord(guess)) { shake(row); note("Not in the word list"); return; }   // no turn used, no colours shown
        const res = grade(guess, word.w), g = guess;
        guesses.push(g); guess = "";
        const rank = { no: 1, near: 2, ok: 3 };
        res.forEach((r, i) => {
          const t = row[i], paint = () => { t.classList.add(r); const kb = keys[g[i]]; if (kb && (rank[r] || 0) > (rank[kb.dataset.st] || 0)) { kb.classList.remove("ok", "near", "no"); kb.classList.add(r); kb.dataset.st = r; } };
          if (reduce) return paint();
          s.later(i * 110, () => t.animate([{ transform: "rotateX(0)" }, { transform: "rotateX(90deg)" }], { duration: 140, easing: "ease-in" }).onfinish = () => {
            paint(); t.animate([{ transform: "rotateX(90deg)" }, { transform: "rotateX(0)" }], { duration: 140, easing: "ease-out" });
          });
        });
        const settle = reduce ? 0 : L * 110 + 320;
        if (g === word.w) {
          done = true;
          const pts = Math.round((7 - guesses.length) * 100 * (1 + (s.level - 1) * 0.25) * (halved ? 0.5 : 1));
          s.later(settle, () => {
            if (!reduce) row.forEach((t, i) => t.animate([{ transform: "translateY(0)" }, { transform: "translateY(-10px)" }, { transform: "translateY(0)" }], { duration: 320, delay: i * 70, easing: "cubic-bezier(.3,.7,.3,1.3)" }));
            s.add(pts);
            s.toast(["Genius!", "Brilliant!", "Excellent!", "Great!", "Nice!", "Phew!"][guesses.length - 1], `+${fmt(pts)}`);
            clueOpen = true;
            const box = stage.querySelector(".cz-clue"); box.className = "cz-clue"; box.innerHTML = `<small>From your cards</small>${clueHTML(true)}`;
            // every word from your cards played once (a small deck has only a few): the run ends here with its score
            // instead of the same word coming round again
            const n = words.length, all = used.size >= n;
            const next = all ? () => s.end("Every word played", `That's ${n === 1 ? "the one word" : `all ${n} words`} from your cards.`)
              : () => { s.setLevel(s.level + 1); round(); };
            s.buttons([{ label: all ? "Finish" : `Next word · level ${s.level + 1}`, primary: true, fn: next }]);
            s.keys = (e) => (e.key === "Enter" ? (next(), true) : false);
          });
          return;
        }
        if (guesses.length === 3 && !clueOpen) s.later(settle, () => { clueOpen = true; drawClue(); s.toast("Here's the card"); });
        if (guesses.length === 6) {
          done = true;
          s.later(settle, () => s.end("Out of guesses", `The answer was <mark>${esc(word.w.toLowerCase())}</mark>. ${clueHTML(true)}`));
        }
      }
      if (!words.length) { stage.innerHTML = `<div class="lg-wait">This deck has no cloze answers to play with.</div>`; return; }
      round();
    }

    /* ================================ MATCH ================================ */
    // A memory game with emoji (not your cards): each level a new set and one more pair, up to eight.
    const SETS = [
      ["Animals", ["🐶", "🐱", "🐼", "🦊", "🐨", "🐸", "🐯", "🦁"]],
      ["Fruit", ["🍎", "🍌", "🍇", "🍓", "🍑", "🍍", "🥝", "🍒"]],
      ["Space", ["🚀", "🌙", "⭐", "🪐", "☄️", "🛸", "🌍", "👽"]],
      ["Under the sea", ["🐙", "🐠", "🐳", "🦀", "🐬", "🦑", "🐚", "🐢"]],
      ["Weather", ["☀️", "🌧️", "⛈️", "❄️", "🌈", "🌪️", "☁️", "🌤️"]],
      ["Sports", ["⚽", "🏀", "🎾", "🏈", "⚾", "🏐", "🏓", "🥊"]],
      ["Garden", ["🌵", "🌻", "🌷", "🍀", "🌲", "🍄", "🌸", "🌿"]],
      ["Sweets", ["🍩", "🍪", "🧁", "🍰", "🍫", "🍭", "🍦", "🍬"]],
      ["Music", ["🎸", "🎹", "🥁", "🎺", "🎻", "🎷", "🎤", "🎧"]],
      ["Travel", ["✈️", "🚲", "🚂", "⛵", "🚗", "🗺️", "🏝️", "🎒"]],
    ];
    // when colour emoji can't be drawn (a minimal Linux without an emoji font shows every one as
    // the same box), Match plays with shapes instead: different in colour and in outline
    const SHAPES = {
      "red circle": ["#ff453a", '<circle cx="12" cy="12" r="9"/>'],
      "blue square": ["#0a84ff", '<rect x="3.5" y="3.5" width="17" height="17" rx="3"/>'],
      "green triangle": ["#30d158", '<path d="M12 3 22 20H2z"/>'],
      "yellow star": ["#ffd60a", '<path d="m12 2.5 2.9 6.1 6.6.8-4.9 4.6 1.3 6.6L12 17.3l-5.9 3.3 1.3-6.6-4.9-4.6 6.6-.8z"/>'],
      "pink heart": ["#ff375f", '<path d="M12 21s-8.5-5.2-8.5-11.2A4.8 4.8 0 0 1 12 6.6a4.8 4.8 0 0 1 8.5 3.2C20.5 15.8 12 21 12 21z"/>'],
      "purple diamond": ["#bf5af2", '<path d="M12 2 21.5 12 12 22 2.5 12z"/>'],
      "teal hexagon": ["#40c8e0", '<path d="M7 3h10l5 9-5 9H7l-5-9z"/>'],
      "orange moon": ["#ff9f0a", '<path d="M15.5 3.2A9 9 0 1 0 20.8 15 7 7 0 0 1 15.5 3.2z"/>'],
    };
    let emojiOk = null;
    function canEmoji() {
      if (emojiOk !== null) return emojiOk;
      try {
        const cv = document.createElement("canvas"); cv.width = cv.height = 24;
        const g = cv.getContext("2d", { willReadFrequently: true });
        const draw = (ch) => { g.clearRect(0, 0, 24, 24); g.font = '20px "Apple Color Emoji", "Segoe UI Emoji", "Noto Color Emoji", "Twemoji Mozilla", sans-serif';
          g.textBaseline = "top"; g.fillStyle = "#000"; g.fillText(ch, 0, 0); return g.getImageData(0, 0, 24, 24).data; };
        const x = draw("🐶"), y = draw("🐱");
        let colour = false, differ = false;
        for (let i = 0; i < x.length; i += 4) {
          if (x[i + 3] > 40 && (Math.abs(x[i] - x[i + 1]) > 30 || Math.abs(x[i + 1] - x[i + 2]) > 30)) colour = true;
          if (x[i + 3] !== y[i + 3] || x[i] !== y[i]) differ = true;
        }
        emojiOk = colour && differ;
      } catch (e) { emojiOk = true; }
      return emojiOk;
    }
    const look = (f) => (SHAPES[f] ? `<svg viewBox="0 0 24 24" fill="${SHAPES[f][0]}">${SHAPES[f][1]}</svg>` : esc(f));
    function match(s) {
      const order = shuffle(SETS.map((_, i) => i));   // a different run of sets each time you play
      function round() {
        const [name, faces] = canEmoji() ? SETS[order[(s.level - 1) % order.length]] : ["Shapes", Object.keys(SHAPES)];
        const n = Math.min(8, s.level + 2);
        const cards = shuffle(shuffle(faces.slice()).slice(0, n).flatMap((f) => [f, f]));
        const kb = document.activeElement && document.activeElement.closest && document.activeElement.closest(".lg");   // playing from the keyboard
        // real buttons: Tab to a card, Space or Enter turns it over; what's on it is read out
        stage.innerHTML = `<div class="mt">${cards.map((f, i) => `<button type="button" class="mt-c" data-i="${i}" aria-label="Card ${i + 1}, face down"><i class="bk" aria-hidden="true"></i><i class="fc" aria-hidden="true">${look(f)}</i></button>`).join("")}</div>
          <div class="mt-set">${esc(name)}</div><div class="mt-live" role="status" aria-live="polite"></div>`;
        const live = stage.querySelector(".mt-live");
        const say = (t) => { live.textContent = ""; requestAnimationFrame(() => { live.textContent = t; }); };
        // square cards as big as the board allows, in whichever full-row grid fits them best
        // (6 → 3×2, 8 → 4×2, 10 → 5×2, 12 → 4×3, 14 → 7×2, 16 → 4×4 on the usual sheet); the emoji fill them
        const fit = () => {
          const W = stage.clientWidth - 28, H = stage.clientHeight - 48, gap = 8, N = cards.length;
          let best = null;
          for (let c = N / 2; c >= 2; c--) {   // wide grids first: they win ties on a wide board
            if (N % c) continue;
            const r = N / c, sz = Math.min(124, (W - (c - 1) * gap) / c, (H - (r - 1) * gap) / r);
            if (!best || sz > best.sz + 0.5) best = { c, sz };
          }
          const mt = stage.querySelector(".mt"), sz = Math.max(40, Math.floor(best.sz));
          mt.style.setProperty("--c", best.c); mt.style.setProperty("--s", sz + "px");
          mt.style.setProperty("--e", Math.round(Math.min(60, sz * 0.5)) + "px");
        };
        fit(); s.fit = fit;
        const els = [...stage.querySelectorAll(".mt-c")];
        if (!reduce) els.forEach((el, i) => el.animate([{ opacity: 0, scale: ".9" }, { opacity: 1, scale: "1" }], { duration: ms(320), delay: i * 25, easing: "cubic-bezier(.2,.9,.25,1)", fill: "backwards" }));
        if (kb) els[0].focus({ preventScroll: true });
        let open = [], moves = 0, found = 0, lock = false, miss = 0, shown = null;
        const t0 = performance.now();
        s.buttons([]);
        s.keys = null;   // the last level's "Enter for the next one" is over
        const label = (el, how) => el.setAttribute("aria-label", `Card ${+el.dataset.i + 1}, ${how}`);
        const named = (el) => cards[+el.dataset.i];   // the emoji (read out by name) or the shape's name
        // a card turns over: it narrows to an edge, changes face, and opens again
        const flip = (el, up) => {
          if (up) el.dataset.open = "1"; else delete el.dataset.open;
          label(el, up ? named(el) : "face down");
          if (reduce) return el.classList.toggle("up", up);
          el.getAnimations().forEach((a) => a.cancel());
          el.animate([{ transform: "scaleX(1)" }, { transform: "scaleX(0)" }], { duration: ms(120), easing: "cubic-bezier(.5,0,.9,.6)" }).onfinish = () => {
            el.classList.toggle("up", up);
            el.animate([{ transform: "scaleX(0)" }, { transform: "scaleX(1)" }], { duration: ms(170), easing: "cubic-bezier(.15,.6,.35,1)" });
          };
        };
        // a miss stays up for a moment so you can remember it, but you never have to wait for it:
        // the next click turns it back at once (and, on another card, carries on with that one)
        const turnBack = () => { clearTimeout(miss); miss = 0; const pair = shown || []; shown = null; pair.forEach((x) => flip(x, false)); open = []; lock = false; };
        stage.querySelector(".mt").onclick = (e) => {
          const el = e.target.closest(".mt-c"); if (!el) return;
          if (shown) { const mine = shown.includes(el); turnBack(); if (mine) return; }
          if (lock || el.dataset.open) return;
          flip(el, true); open.push(el);
          if (open.length < 2) return;
          moves++; lock = true;
          const [a, b] = open;
          if (cards[+a.dataset.i] === cards[+b.dataset.i]) {
            s.later(ms(320), () => {
              a.classList.add("done"); b.classList.add("done"); open = []; lock = false; found++;
              [a, b].forEach((x) => { label(x, named(x) + ", matched"); x.setAttribute("aria-disabled", "true"); });
              s.add(50 * s.level);
              if (!reduce) [a, b].forEach((x) => x.animate([{ scale: "1" }, { scale: "1.08" }, { scale: "1" }], { duration: 300, easing: "cubic-bezier(.3,.7,.3,1.4)" }));
              if (found === n) {
                const secs = (performance.now() - t0) / 1000, perfect = moves === n;
                const pts = Math.max(50, Math.round((n * 120 - (moves - n) * 25 - secs * 2) * (1 + (s.level - 1) * 0.25)));
                s.add(pts);
                s.record();   // a cleared level counts toward your best and your highest level
                s.toast(perfect ? "Perfect memory!" : `All ${n} pairs`, `+${fmt(pts)}`);
                say(`All ${n} pairs found. Plus ${pts} points.`);
                const next = () => { s.setLevel(s.level + 1); round(); };
                s.buttons([{ label: `Next level · ${Math.min(8, s.level + 3)} pairs`, primary: true, fn: next }]);
                s.keys = (e) => (e.key === "Enter" ? (next(), true) : false);
              } else say(`Pair: ${named(a)}. ${n - found} to go.`);
            });
          } else {
            say(`No match: ${named(a)} and ${named(b)}.`);
            shown = [a, b]; miss = s.later(900, turnBack);
          }
        };
      }
      round();
    }

    /* ================================ SNAKE ================================ */
    // Your assistant leads the way, with a body, food and walls from its own world (see world() above).
    function snake(s) {
      const { cv, ctx } = canvas(s, () => draw(performance.now()));
      const W = 560, H = 360, C = 20, COLS = W / C, ROWS = H / C;
      const surf = rgbOf("var(--l-surface-solid, #fff)", WHITE), ink = rgbOf("var(--l-text, #1d1d1f)", [29, 29, 31]);
      const A = rgbOf("var(--l-accent, #0a84ff)", [10, 132, 255]), dark = lum(surf) < 0.45;
      const sn = world(kind, A).snake, B = BODY[sn.seg], R = sn.ramp ? ramp(sn.ramp, 32) : null;
      let res = 0, art = null, sp = null, face = 1, then = 0;
      let body, dir, queued, food, walls, eaten, speed, alive;
      const occupied = (x, y) => body.some((b) => b[0] === x && b[1] === y) || walls.some((w) => w[0] === x && w[1] === y);
      function spawn() { let f; do { f = [Math.floor(Math.random() * COLS), Math.floor(Math.random() * ROWS)]; } while (occupied(f[0], f[1])); return f; }
      function addWalls() {   // from level 3: a few short walls appear (never right in front of you)
        walls = [];
        const n = Math.min(6, s.level - 2);
        for (let k = 0; k < n; k++) {
          const horiz = Math.random() < 0.5, len = 4 + Math.floor(Math.random() * 3);
          const x0 = 2 + Math.floor(Math.random() * (COLS - 4 - (horiz ? len : 0))), y0 = 2 + Math.floor(Math.random() * (ROWS - 4 - (horiz ? 0 : len)));
          for (let i = 0; i < len; i++) { const w = horiz ? [x0 + i, y0] : [x0, y0 + i]; if (Math.abs(w[0] - body[0][0]) + Math.abs(w[1] - body[0][1]) > 4) walls.push(w); }
        }
      }
      // the board (the quiet checkerboard, tinted to the world), a block of wall, the food and the body's pieces, at this size
      function build() {
        res = cv.width / W;
        const tint = (dark && sn.dusk) || sn.tint, bg = mix(surf, tint, dark ? 0.07 : 0.05), chk = mix(mix(surf, ink, dark ? 0.045 : 0.035), tint, dark ? 0.1 : 0.08);
        art = {
          board: picture(W, H, res, (g) => {
            g.fillStyle = rgba(bg); g.fillRect(0, 0, W, H);
            g.fillStyle = rgba(chk); for (let x = 0; x < COLS; x++) for (let y = 0; y < ROWS; y++) if ((x + y) % 2) g.fillRect(x * C, y * C, C, C);
          }),
          wall: picture(C, C, res, (g) => WALL[sn.wall](g, C, A)),
          food: centred(res, C, (g, sz) => FOOD[sn.food](g, sz * 0.82, sn, dark, A)),
          pics: B && B.pics ? B.pics(res, sn, A, dark) : [],
          night: centred(res, C * 2, (g, sz) => {   // a round window of night sky, softly shadowed, a fine rim of its light
            const r = sz * 0.4, gr = g.createRadialGradient(-r * 0.3, -r * 0.35, 0, 0, 0, r);
            gr.addColorStop(0, "#272a52"); gr.addColorStop(1, "#0e0f24");
            g.shadowColor = "rgba(10,12,30,.28)"; g.shadowBlur = sz * 0.08 * res; g.shadowOffsetY = sz * 0.03 * res;
            g.fillStyle = gr; g.beginPath(); g.arc(0, 0, r, 0, TAU); g.fill();
            g.shadowColor = "transparent"; g.strokeStyle = rgba(mix(sn.tint, WHITE, 0.3), 0.55); g.lineWidth = sz * 0.025; g.stroke();
          }),
        };
        const px = Math.round(C * 1.5 * (GROW[kind] || 1) * res);
        if (sp) sp.resize(px);
        else if (window.LumenAvatars && LumenAvatars.sprite) { sp = LumenAvatars.sprite(kind, px); sp.onready = () => { if (!alive) draw(performance.now()); }; }
      }
      // the line through the body: a vine, a thread of light, fine lines from star to star, or one ribbon
      function line(t) {
        const n = body.length;
        if (!sn.link || n < 2) return;
        const X = (i) => (body[i][0] + 0.5) * C, Y = (i) => (body[i][1] + 0.5) * C;
        ctx.lineCap = "round"; ctx.lineJoin = "round";
        if (sn.link === "lines") {
          ctx.strokeStyle = rgba(sn.c, dark ? 0.55 : 0.8); ctx.lineWidth = 0.9;
          ctx.beginPath(); ctx.moveTo(X(0), Y(0)); for (let i = 1; i < n; i++) ctx.lineTo(X(i), Y(i)); ctx.stroke();
          return;
        }
        if (sn.link === "ribbon") {   // one continuous ribbon, its colours flowing down it (with a glow in the dark)
          for (const glowing of dark ? [true, false] : [false]) {
            ctx.globalAlpha = glowing ? 0.2 : 1;
            for (let i = 0; i < n; i++) {
              const f = 1 - 0.45 * (i / Math.max(1, n - 1));
              ctx.strokeStyle = R[(i * 2 + (reduce ? 0 : Math.floor(t * 8))) % R.length]; ctx.lineWidth = (glowing ? 15 : 7) * f;
              ctx.beginPath(); ctx.moveTo(i ? (X(i - 1) + X(i)) / 2 : X(0), i ? (Y(i - 1) + Y(i)) / 2 : Y(0));
              ctx.quadraticCurveTo(X(i), Y(i), i < n - 1 ? (X(i) + X(i + 1)) / 2 : X(i), i < n - 1 ? (Y(i) + Y(i + 1)) / 2 : Y(i)); ctx.stroke();
            }
          }
          ctx.globalAlpha = 1;
          return;
        }
        ctx.beginPath(); ctx.moveTo(X(0), Y(0));
        for (let i = 1; i < n - 1; i++) ctx.quadraticCurveTo(X(i), Y(i), (X(i) + X(i + 1)) / 2, (Y(i) + Y(i + 1)) / 2);
        ctx.lineTo(X(n - 1), Y(n - 1));
        if (sn.link === "vine") { ctx.strokeStyle = "#3fae6a"; ctx.lineWidth = 3.4; ctx.stroke(); ctx.strokeStyle = "rgba(170,240,190,.6)"; ctx.lineWidth = 1.1; ctx.stroke(); }
        else { ctx.strokeStyle = dark ? "rgba(255,196,90,.35)" : "rgba(214,140,30,.5)"; ctx.lineWidth = 1.4; ctx.stroke(); }
      }
      // the head: your assistant, upright and looking the way it's going (Pip turns to face it)
      function head(dt) {
        const x = (body[0][0] + 0.5) * C, y = (body[0][1] + 0.5) * C, S = C * 1.5 * (GROW[kind] || 1);
        if (dir[0]) face = dir[0];
        if (sn.glow && !dark) ctx.drawImage(art.night, x - C, y - C, C * 2, C * 2);   // an assistant made of light carries a little night with it
        if (sp) sp.draw(dt, { e: alive ? 0.6 : 0.3, lx: dir[0] * 0.8, ly: dir[1] * 0.8, shut: alive === false });
        if (!sp || !sp.ready) return standIn(ctx, x, y, C * 0.46, A);
        const Z = S * sp.over;
        ctx.save(); ctx.translate(x, y); if (sp.kind === "pip" && face < 0) ctx.scale(-1, 1);
        ctx.drawImage(sp.cv, -Z / 2, -Z / 2, Z, Z); ctx.restore();
      }
      function draw(now) {
        if (!art || cv.width / W !== res) build();
        const dt = then ? Math.min(0.05, Math.max(0, (now - then) / 1000)) : 0, t = now / 1000; then = now;
        ctx.drawImage(art.board, 0, 0, W, H);
        for (const [x, y] of walls) ctx.drawImage(art.wall, x * C, y * C, C, C);
        const fs = C * (reduce ? 1 : 1 + 0.12 * Math.sin(now / 160));
        ctx.drawImage(art.food, (food[0] + 0.5) * C - fs / 2, (food[1] + 0.5) * C - fs / 2, fs, fs);
        line(t);
        if (B) for (let i = body.length - 1; i >= 1; i--) {   // tail first, so the pieces nearer the head are on top
          const a = Math.atan2(body[i - 1][1] - body[i][1], body[i - 1][0] - body[i][0]);
          B.piece(ctx, art.pics, i, (body[i][0] + 0.5) * C, (body[i][1] + 0.5) * C, a, 1 - 0.36 * ((i - 1) / Math.max(1, body.length - 2)), t, R);
        }
        head(dt);
      }
      function start() {
        body = [[6, 9], [5, 9], [4, 9], [3, 9]]; dir = [1, 0]; queued = []; walls = []; eaten = 0; alive = true;
        speed = 130; food = spawn();
        s.keys = (e) => {
          const m = { ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0], w: [0, -1], s: [0, 1], a: [-1, 0], d: [1, 0] }[e.key];
          if (!m) return false;
          const last = queued.length ? queued[queued.length - 1] : dir;
          if ((m[0] !== -last[0] || m[1] !== -last[1]) && queued.length < 3) queued.push(m);
          return true;
        };
        let acc = 0, prev = performance.now();
        s.loop((now) => {
          acc += Math.min(250, now - prev); prev = now;
          while (alive && acc >= speed) {
            acc -= speed;
            if (queued.length) dir = queued.shift();
            const h = [body[0][0] + dir[0], body[0][1] + dir[1]];
            if (h[0] < 0 || h[1] < 0 || h[0] >= COLS || h[1] >= ROWS || occupied(h[0], h[1])) { alive = false; break; }
            body.unshift(h);
            if (h[0] === food[0] && h[1] === food[1]) {
              eaten++; s.add(10 * s.level);
              if (eaten % 5 === 0) {   // a new level: faster, and (from level 3) walls
                s.setLevel(s.level + 1); speed = Math.max(55, speed - 12); addWalls();
                s.toast(`Level ${s.level}`, s.level >= 3 ? "Faster · watch the walls" : "Faster");
              }
              food = spawn();
            } else body.pop();
          }
          draw(now);
          if (!alive) { s.end("Game over", `${eaten} bite${eaten === 1 ? "" : "s"}`); return false; }
        });
      }
      body = [[6, 9], [5, 9], [4, 9], [3, 9]]; dir = [1, 0]; walls = []; food = [16, 9]; draw(0);
      ready(s, "Snake", "Eat to grow. Every 5 bites is a new level: faster, and from level 3, walls.", start);
    }

    /* ================================ GLIDE ================================ */
    // Your assistant flies through its own world (see world() above): tap, click or Space to rise, and slip
    // through the gaps. The physics runs in fixed steps, 120 a second, so it plays the same at any frame
    // rate; each frame is drawn between the last two steps, so it moves smoothly on any screen.
    function glide(s) {
      const { cv, ctx } = canvas(s, () => paint(1));
      const W = 560, H = 360, GY = 334, BX = 150, BOX = 36, HIT = 11, RC = 20, STEP = 1 / 120;   // GY: the ground · BOX: your assistant's size · HIT: how close counts as a bump (a hair inside it: near misses are yours)
      const GRAV = 1250, FLAP = -390, FALL = 540;
      const A = rgbOf("var(--l-accent, #0a84ff)", [10, 132, 255]), dark = lum(rgbOf("var(--l-surface-solid, #fff)", WHITE)) < 0.45;
      const wd = world(kind, A), G = GATES[wd.gate.k], F = FX[wd.fx.k], kit = G.kit(ctx, wd.gate);
      const ink = wd.night || dark ? "255,255,255" : "29,29,31", SIZE = BOX * (GROW[kind] || 1);
      const pace = (lv) => Math.min(230, 128 + (lv - 1) * 12);   // how fast the world goes by at each level
      let res = 0, art = null, sp = null, cover = null, held = "";
      let mode = "ready", y = 170, vy = 0, py = 170, dist = 0, pdist = 0, simT = 0, clock = 0, acc = 0, prev = 0;
      let tick = null, looping = false;   // the frame loop stops while paused (resume starts it again)
      let speed = pace(1), target = speed, passed = 0, tilt = 0, sq = 0, sv = 0, perk = 0, flash = 0;
      const gates = [], motes = [], pops = [];
      for (let i = 0; i < (reduce ? 0 : wd.fx.n); i++) { const p = { ci: i % wd.fx.c.length, ph: Math.random() * TAU, al: 1, a: 0 }; F.init(p, true); motes.push(p); }

      function build() {   // the pictures at this size (a world that's bright by day goes to dusk in a dark theme)
        res = cv.width / W;
        const fh = wd.far.h, gh = H - GY + LIP, eve = dark && !wd.night ? dusk : (x) => x;
        art = {
          sky: eve(picture(W, H, res, (g) => paintSky(g, W, H, wd, res))),
          far: eve(picture(W, fh, res, (g) => FAR[wd.far.k](g, W, fh, wd.far, seeded(11), res))),
          ground: eve(picture(W, gh, res, (g) => GROUND[wd.ground.k](g, W, gh, wd.ground, seeded(5)))),
          motes: F.live ? wd.fx.c.map((col) => rgba(col)) : wd.fx.c.map((col) => centred(res, 16, (g, sz) => SHAPE[F.shape](g, sz, col), F.ar || 1)),
        };
        const px = Math.round(SIZE * res);
        if (sp) sp.resize(px);
        else if (window.LumenAvatars && LumenAvatars.sprite) { sp = LumenAvatars.sprite(kind, px); sp.onready = () => { if (mode === "ready") paint(1); }; }
        if (sp) sp.draw(0, look());
      }
      // how your assistant looks: lively, looking ahead and up or down as it goes; a flap makes it "speak" (Echo's voice swells)
      const look = () => ({ e: 0.6 + perk * 0.4, k: perk * 0.8, lx: 0.55, ly: clamp(vy / 700, -0.8, 0.8), shut: mode === "hit" || mode === "over", wob: Math.abs(sq) * 0.5 });

      // where a gate's gap is at time t (from level 3 the gaps drift gently up and down)
      const centre = (g, t) => g.cy + (g.amp ? g.amp * Math.sin(t * g.w + g.ph) : 0);
      function spawn(gx) {
        const lv = s.level, gap = Math.max(104, 136 - (lv - 1) * 5), amp = lv >= 3 ? Math.min(40, 12 + (lv - 3) * 6) : 0;
        const lo = 30 + gap / 2 + amp, hi = GY - 30 - gap / 2 - amp, last = gates[gates.length - 1];
        const g = { gx, gap, amp, cy: clamp((last ? last.cy : GY / 2) + (Math.random() * 2 - 1) * (110 + Math.min(50, lv * 6)), lo, hi),
          w: TAU / (2.8 + Math.random() * 1.2), ph: Math.random() * TAU, seed: Math.random() * 100, passed: false, lit: 0 };
        if (G.make) G.make(g);
        gates.push(g);
      }
      // does your assistant (a circle at BX, y) touch the column whose end is at edge? (its corners are rounded)
      function touches(x, edge, top) {
        const qx = clamp(BX, x + RC, x + GW - RC), qy = top ? Math.min(y, edge - RC) : Math.max(y, edge + RC);
        return Math.hypot(BX - qx, y - qy) < RC + HIT;
      }
      function step(h) {
        py = y; pdist = dist; simT += h;
        speed += (target - speed) * Math.min(1, h * 1.5);   // a new level's speed comes in smoothly
        dist += speed * h;
        vy = Math.min(FALL, vy + GRAV * h); y += vy * h;
        if (y < HIT) { y = HIT; vy = Math.max(0, vy); }   // the top of the sky
        const last = gates[gates.length - 1], gapX = 200 + speed * 0.35;
        if (!last || last.gx - dist < W - gapX) spawn(last ? last.gx + gapX : dist + W + 10);
        while (gates.length && gates[0].gx - dist < -GW - 50) gates.shift();
        for (const g of gates) {
          const x = g.gx - dist;
          if (!g.passed && x + GW < BX - HIT) pass(g);
          else if (x < BX + HIT && x + GW > BX - HIT) {
            const c = centre(g, simT);
            if (touches(x, c - g.gap / 2, true) || touches(x, c + g.gap / 2, false)) return crash(false);
          }
        }
        if (y + HIT >= GY) { y = GY - HIT; crash(true); }
      }
      function pass(g) {
        g.passed = true; g.lit = 1; passed++;
        const pts = 10 * s.level;
        s.add(pts); pops.push({ x: BX + 18, y: y - 30, t: 0, text: "+" + pts });
        if (passed % 6) return;
        s.setLevel(s.level + 1); target = pace(s.level);   // a new level every 6 gates: faster, narrower, and from level 3 the gaps drift
        s.toast(`Level ${s.level}`, s.level === 3 ? "The gaps start to drift" : "Faster");
      }
      function flap() {
        if (mode === "hover") { mode = "play"; acc = 0; }
        if (mode !== "play") return;
        vy = FLAP; perk = 1;
        if (!reduce) sv -= 2.6;   // a little squash
      }
      function crash(ground) {
        mode = "hit"; vy = ground ? 0 : 60; flash = reduce ? 0 : 1;
        stage.onpointerdown = null;
        const what = ground ? wd.fall : wd.hit;
        s.later(650, () => { mode = "over"; s.end("Game over", `${passed} gate${passed === 1 ? "" : "s"} · ${esc(name)} ${what}`); });
      }
      // away from the window (another app, another tab): it waits for you
      function pause() {
        if (mode !== "play" && mode !== "hover") return;
        held = mode; mode = "pause";
        cover = document.createElement("div"); cover.className = "lg-cover";
        cover.innerHTML = `<div class="in"><h3>Paused</h3><p>Press Space or click to carry on.</p><div class="row"><button class="lg-pri">Resume</button></div></div>`;
        stage.appendChild(cover);
        if (!reduce) cover.animate([{ opacity: 0 }, { opacity: 1 }], { duration: ms(200) });
      }
      function resume(fly) {
        if (mode !== "pause") return;
        if (cover) { cover.remove(); cover = null; }
        mode = held; prev = performance.now(); acc = 0;
        if (tick && !looping) { looping = true; s.loop(tick); }
        if (fly) flap();
      }
      function keys(e) {
        if (e.metaKey || e.ctrlKey || e.altKey) return false;
        const up = e.key === " " || e.key === "ArrowUp" || e.key === "w" || e.key === "W";
        if (up || (e.key === "Enter" && mode === "pause")) { if (!e.repeat) { if (mode === "pause") resume(up); else flap(); } return true; }
        if (e.key === "p" || e.key === "P") { if (!e.repeat) { if (mode === "pause") resume(false); else pause(); } return true; }
        return false;
      }
      // the look of things between physics steps: the squash springing back, the tilt, the bits in the air
      function animate(dt) {
        clock += dt;
        for (let left = dt; left > 1e-6; left -= 1 / 240) {   // the spring in small steps, so a slow frame can't throw it
          const h = Math.min(left, 1 / 240);
          sv += (-300 * sq - 15 * sv) * h; sq = clamp(sq + sv * h, -0.3, 0.3);
        }
        perk = Math.max(0, perk - dt * 1.5);
        const lean = mode === "hit" ? (reduce ? tilt : 1.25) : mode === "play" ? clamp(vy / 900, -0.4, 0.6) : 0;
        tilt += (lean - tilt) * (1 - Math.exp(-dt * (mode === "hit" ? 5 : 10)));
        if (sp) sp.draw(dt, look());
        const carry = mode === "play" || mode === "hover" ? speed : 0;
        for (const p of motes) {
          p.x -= F.carry * carry * dt;
          if (!F.step(p, dt, clock)) F.init(p, false);
          if (p.x < -30) p.x += 640;
        }
        for (const p of pops) p.t += dt;
        while (pops.length && pops[0].t > 0.8) pops.shift();
        for (const g of gates) if (g.lit) g.lit = Math.max(0, g.lit - dt * 2.2);
        flash = Math.max(0, flash - dt * 4);
      }
      function drawGate(g, x, t) {
        if (x > W + 2 || x < -GW - 40) return;
        const c = centre(g, t), top = c - g.gap / 2, bot = c + g.gap / 2;
        ctx.save(); ctx.translate(x, bot); G.draw(ctx, kit, GY - bot + 8, false, clock, g); ctx.restore();
        ctx.save(); ctx.translate(x, top); ctx.scale(1, -1); G.draw(ctx, kit, top + 8, true, clock, g); ctx.restore();
        if (g.lit && wd.night && !reduce) { ctx.globalAlpha = g.lit * 0.5; ctx.drawImage(glow(A), x + GW / 2 - 46, c - 46, 92, 92); ctx.globalAlpha = 1; }   // at night, a gate you're through lights up
      }
      function paint(alpha) {
        if (!art || cv.width / W !== res) build();
        const play = mode === "play";
        const d = play ? pdist + (dist - pdist) * alpha : dist, by = play ? py + (y - py) * alpha : y, t = play ? simT - (1 - alpha) * STEP : simT;
        ctx.drawImage(art.sky, 0, 0, W, H);
        const fh = wd.far.h, fo = reduce ? 0 : Math.round(((d * wd.far.p) % W) * res) / res;   // whole pixels: the two copies meet without a seam
        ctx.drawImage(art.far, -fo, GY - fh, W, fh); ctx.drawImage(art.far, W - fo, GY - fh, W, fh);
        for (const p of motes) {
          if (F.live) { F.draw(ctx, p, art.motes); continue; }
          const sz = p.s, ar = F.ar || 1;
          ctx.globalAlpha = p.al;
          if (p.a) turned(ctx, art.motes[p.ci], p.x, p.y, p.a, sz, ar); else ctx.drawImage(art.motes[p.ci], p.x - sz / 2, p.y - (sz * ar) / 2, sz, sz * ar);
          ctx.globalAlpha = 1;
        }
        for (const g of gates) drawGate(g, g.gx - d, t);
        ctx.save(); ctx.translate(BX, by); ctx.rotate(tilt); ctx.scale(1 - sq * 0.6, 1 + sq);   // your assistant, leaning with its speed
        if (wd.snake.glow) {   // an assistant made of light carries a little of it around
          ctx.globalCompositeOperation = "lighter"; ctx.globalAlpha = 0.3;
          ctx.drawImage(glow(wd.snake.tint), -SIZE * 0.6, -SIZE * 0.6, SIZE * 1.2, SIZE * 1.2);
          ctx.globalCompositeOperation = "source-over"; ctx.globalAlpha = 1;
        }
        if (sp && sp.ready) { const S = SIZE * sp.over; ctx.drawImage(sp.cv, -S / 2, -S / 2, S, S); } else standIn(ctx, 0, 0, BOX * 0.36, A);
        ctx.restore();
        const go = reduce ? 0 : Math.round((d % W) * res) / res, gh = H - GY + LIP;
        ctx.drawImage(art.ground, -go, GY - LIP, W, gh); ctx.drawImage(art.ground, W - go, GY - LIP, W, gh);
        ctx.textAlign = "center"; ctx.textBaseline = "middle";
        if (pops.length) {
          ctx.font = "700 15px -apple-system, BlinkMacSystemFont, system-ui, sans-serif";
          for (const p of pops) { const q = p.t / 0.8; ctx.fillStyle = `rgba(${ink},${((1 - q) * 0.9).toFixed(3)})`; ctx.fillText(p.text, p.x, p.y - (reduce ? 0 : q * 18)); }
        }
        if (mode === "hover") {   // waiting for the first flap
          const txt = "Tap or press Space to fly", hy = 170 + 44;
          ctx.font = "600 12px -apple-system, BlinkMacSystemFont, system-ui, sans-serif";
          const w = ctx.measureText(txt).width + 24;
          ctx.fillStyle = wd.night || dark ? "rgba(255,255,255,.14)" : "rgba(255,255,255,.72)"; ctx.beginPath(); ctx.roundRect(BX - w / 2, hy - 12, w, 24, 12); ctx.fill();
          ctx.fillStyle = `rgba(${ink},.86)`; ctx.fillText(txt, BX, hy + 0.5);
        }
        if (flash) { ctx.fillStyle = `rgba(255,255,255,${(flash * 0.45).toFixed(3)})`; ctx.fillRect(0, 0, W, H); }
      }
      function start() {
        mode = "hover"; prev = performance.now();
        s.keys = keys;
        stage.onpointerdown = (e) => { if (e.button) return; if (mode === "pause") resume(true); else flap(); };
        s.listen(window, "blur", pause);
        s.listen(document, "visibilitychange", () => { if (document.hidden) pause(); });
        looping = true;
        s.loop(tick = (now) => {
          const dt = Math.min(0.1, Math.max(0, (now - prev) / 1000)); prev = now;
          if (mode === "over") { looping = false; return false; }
          if (mode === "pause") { looping = false; return false; }
          if (mode === "play") {
            acc = Math.min(acc + dt, 0.25);
            while (acc >= STEP && mode === "play") { step(STEP); acc -= STEP; }
          } else if (mode === "hover") {   // bobbing gently while the world goes by
            dist += speed * dt; pdist = dist;
            py = y = 170 + (reduce ? 0 : Math.sin(clock * 2.4) * 5);
          } else if (mode === "hit" && !reduce && y < GY - HIT) {   // a bump: down it goes
            vy = Math.min(FALL, vy + GRAV * dt); py = y = Math.min(GY - HIT, y + vy * dt);
          }
          animate(dt);
          paint(mode === "play" ? acc / STEP : 1);
        });
      }
      paint(1);   // its world, with your assistant waiting (under the Start cover)
      ready(s, "Glide", `Keep ${esc(name)} in the air: tap, click or press Space to rise, and slip through the gaps. Every 6 gates is a new level.`, start);
    }

    /* =============================== BREAKOUT =============================== */
    function breakout(s) {
      const { cv, ctx } = canvas(s, () => draw());
      const W = 560, H = 360, COLS = 12, BW = 40, BH = 14, GAP = 4, X0 = (W - (COLS * BW + (COLS - 1) * GAP)) / 2, Y0 = 34;
      const COLORS = ["#ff453a", "#ff9f0a", "#ffd60a", "#30d158", "#64d2ff", "#bf5af2"];
      const bg = resolve("var(--l-surface-solid, #fff)"), ink = resolve("var(--l-text, #1d1d1f)"), accent = resolve("var(--l-accent, #0a84ff)");
      // each level a new shape
      const LAYOUTS = [
        (r, c) => r < 4,                                          // a wall
        (r, c) => r < 6 && Math.abs(c - 5.5) <= r + 0.5,          // a pyramid
        (r, c) => r < 6 && (r + c) % 2 === 0,                     // a checkerboard
        (r, c) => r < 6 && (c < 2 || c > 9 || r === 0 || r === 5), // a frame
        (r, c) => r < 6 && Math.abs(c - 5.5) + Math.abs(r - 2.5) <= 4, // a diamond
      ];
      let bricks, pad, ball, lives, keys = {}, sparks = [];
      function build() {
        const f = LAYOUTS[(s.level - 1) % LAYOUTS.length];
        bricks = [];
        for (let r = 0; r < 6; r++) for (let c = 0; c < COLS; c++) if (f(r, c)) bricks.push({ x: X0 + c * (BW + GAP), y: Y0 + r * (BH + GAP), c: COLORS[r % COLORS.length], alive: true });
      }
      const stuck = () => ({ x: pad.x + pad.w / 2, y: pad.y - 8, vx: 0, vy: 0, r: 6, stuck: true });
      const speed = () => 300 * (1 + (s.level - 1) * 0.1);
      function launch() { if (!ball.stuck) return; ball.stuck = false; const a = -Math.PI / 2 + (Math.random() - 0.5) * 0.7; ball.vx = Math.cos(a) * speed(); ball.vy = Math.sin(a) * speed(); }
      function draw() {
        ctx.fillStyle = bg; ctx.fillRect(0, 0, W, H);
        for (const b of bricks) if (b.alive) { ctx.fillStyle = b.c; ctx.beginPath(); ctx.roundRect(b.x, b.y, BW, BH, 4); ctx.fill(); ctx.fillStyle = "rgba(255,255,255,.28)"; ctx.fillRect(b.x + 3, b.y + 2, BW - 6, 2); }
        for (const p of sparks) { ctx.globalAlpha = Math.max(0, p.life * 2); ctx.fillStyle = p.c; ctx.fillRect(p.x, p.y, 3, 3); }
        ctx.globalAlpha = 1;
        ctx.fillStyle = ink; ctx.beginPath(); ctx.roundRect(pad.x, pad.y, pad.w, pad.h, 5); ctx.fill();
        ctx.fillStyle = accent; ctx.beginPath(); ctx.arc(ball.x, ball.y, ball.r, 0, 7); ctx.fill();
        ctx.fillStyle = ink; ctx.globalAlpha = .55; ctx.font = "600 12px -apple-system, system-ui, sans-serif"; ctx.textAlign = "left"; ctx.fillText("♥".repeat(Math.max(0, lives)), 12, 20);
        if (ball.stuck) { ctx.textAlign = "center"; ctx.fillText("Click or Space to launch", W / 2, H - 44); }
        ctx.globalAlpha = 1;
      }
      function start() {
        lives = 3; pad = { w: 92, h: 10, x: W / 2 - 46, y: H - 24 }; build(); ball = stuck();
        stage.onmousemove = (e) => { const r = cv.getBoundingClientRect(); pad.x = Math.max(0, Math.min(W - pad.w, ((e.clientX - r.left) / r.width) * W - pad.w / 2)); };
        stage.onclick = launch;
        s.keys = (e) => { if (e.key === "ArrowLeft" || e.key === "ArrowRight") { keys[e.key] = true; return true; } if (e.key === " ") { launch(); return true; } return false; };
        s.keyup = (e) => { if (e.key in keys) { keys[e.key] = false; return true; } return false; };
        let prev = performance.now();
        s.loop((now) => {
          const dt = Math.min(0.033, (now - prev) / 1000); prev = now;
          if (keys.ArrowLeft) pad.x = Math.max(0, pad.x - 540 * dt);
          if (keys.ArrowRight) pad.x = Math.min(W - pad.w, pad.x + 540 * dt);
          for (let k = 0; k < 4; k++) {   // sub-steps: the ball never tunnels through a brick
            const h = dt / 4;
            if (ball.stuck) { ball.x = pad.x + pad.w / 2; ball.y = pad.y - 8; break; }
            ball.x += ball.vx * h; ball.y += ball.vy * h;
            if (ball.x < ball.r || ball.x > W - ball.r) { ball.vx *= -1; ball.x = Math.max(ball.r, Math.min(W - ball.r, ball.x)); }
            if (ball.y < ball.r) ball.vy = Math.abs(ball.vy);
            if (ball.vy > 0 && ball.y + ball.r >= pad.y && ball.y < pad.y + pad.h && ball.x > pad.x - 4 && ball.x < pad.x + pad.w + 4) {
              const hit = (ball.x - (pad.x + pad.w / 2)) / (pad.w / 2), sp = Math.hypot(ball.vx, ball.vy), a = -Math.PI / 2 + hit * 1.05;
              ball.vx = Math.cos(a) * sp; ball.vy = Math.sin(a) * sp;
            }
            for (const b of bricks) {
              if (!b.alive || ball.x + ball.r < b.x || ball.x - ball.r > b.x + BW || ball.y + ball.r < b.y || ball.y - ball.r > b.y + BH) continue;
              b.alive = false; s.add(10 * s.level);
              const ox = Math.min(ball.x + ball.r - b.x, b.x + BW - (ball.x - ball.r)), oy = Math.min(ball.y + ball.r - b.y, b.y + BH - (ball.y - ball.r));
              if (ox < oy) ball.vx *= -1; else ball.vy *= -1;
              if (!reduce) for (let q = 0; q < 6; q++) sparks.push({ x: b.x + BW / 2, y: b.y + BH / 2, vx: (Math.random() - 0.5) * 220, vy: (Math.random() - 0.7) * 220, life: 0.45, c: b.c });
              break;
            }
            if (ball.y > H + 20) { lives--; ball = stuck(); break; }
          }
          for (let i = sparks.length - 1; i >= 0; i--) { const p = sparks[i]; p.life -= dt; if (p.life <= 0) { sparks.splice(i, 1); continue; } p.vy += 480 * dt; p.x += p.vx * dt; p.y += p.vy * dt; }
          if (bricks.every((b) => !b.alive)) {   // cleared: the next level, a new shape, a faster ball
            s.add(100 * s.level); s.setLevel(s.level + 1); build(); ball = stuck();
            s.toast(`Level ${s.level}`, "New layout · faster ball");
          }
          draw();
          if (lives <= 0) { stage.onmousemove = stage.onclick = null; s.end("Game over", `You reached level ${s.level}`); return false; }
        });
      }
      pad = { w: 92, h: 10, x: W / 2 - 46, y: H - 24 }; lives = 3; build(); ball = stuck(); draw();
      ready(s, "Breakout", "Clear the bricks to reach the next level: a new layout and a faster ball. You have 3 lives.", start);
    }

    /* ---------------- start ---------------- */
    const first = (o.first && o.first in data) ? o.first : available()[0];
    open(first);
  };
})();
