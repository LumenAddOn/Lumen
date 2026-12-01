// web/mascot.js loaded in a page's head (theme.py), on a tiny fake page (vm): your assistant must be on the page,
// placed, the moment the body starts, before the browser can draw a frame of the new screen (it blinked out for a
// few frames between screens while it came in as one of the body's later scripts). In Focus it is simply in its corner
// from that first frame too; on the home screen (its seat isn't built yet) not drawn until it's seated.
// Then its glide onto the new screen, frame by frame on a hand-driven clock: seen from its start even when the new page
// draws nothing for a while after its first frame, not put straight into place by the bars settling (a resize), and
// what it says counter-scaled by its zoom in the home screen's seat (its words were 8 px there).
// Prints one JSON line: {"ok": bool, "fails": [...], "facts": {...}}
"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const src = fs.readFileSync(path.join(__dirname, "..", "..", "web", "mascot.js"), "utf8");
const fails = [];
const check = (name, ok) => { if (!ok) fails.push(name); };
const facts = {};

// anything the page asks that doesn't matter here: a do-nothing stand-in
const any = () => new Proxy(function () {}, {
  get(_t, k) {
    if (k === "length") return 0;
    if (k === Symbol.iterator) return function* () {};
    if (k === Symbol.toPrimitive) return () => 0;
    if (k === "contains" || k === "matches") return () => false;
    if (k === "querySelectorAll") return () => [];
    if (k === "querySelector") return () => null;
    if (k === "getBoundingClientRect") return () => ({ left: 0, top: 0, width: 84, height: 84, right: 84, bottom: 84 });
    if (/^(offset|client|scroll)/.test(k)) return 0;
    return any();
  },
  set() { return true; },
  apply() { return any(); },
  construct() { return any(); },
});
function element(tag) {   // what boot() makes: its style is recorded, its parts are stand-ins
  const style = {};
  const st = new Proxy(style, {
    get: (t, k) => (k === "setProperty" ? (a, b) => { t[a] = b; } : k === "removeProperty" ? () => {} : t[k] || ""),
    set: (t, k, v) => { t[k] = v; return true; },
  });
  const cls = new Set();
  const classList = { add: (...c) => c.forEach((x) => cls.add(x)), remove: (...c) => c.forEach((x) => cls.delete(x)),
    contains: (c) => cls.has(c), toggle: (c, on) => { const w = on === undefined ? !cls.has(c) : !!on; w ? cls.add(c) : cls.delete(c); return w; } };
  const base = any(), kids = {};
  return new Proxy({ tag, style, cls, kids }, {
    get(t, k) {
      if (k === "style") return st;
      if (k === "classList") return classList;
      if (k === "_rec") return t;
      if (k === "querySelector") return (sel) => (sel === ".pip-bubble" ? (kids[sel] = kids[sel] || element("bubble")) : null);
      if (k === "getAnimations") return () => [];
      return base[k];
    },
    set() { return true; },
  });
}

function run(o) {
  const observers = [], dcl = [], winL = [];
  let body = null;
  const appended = [];
  const store = { "lumen.pip.last": JSON.stringify({ x: o.from[0], y: o.from[1], z: 1, t: Date.now() }) };
  const html = new Proxy({}, {
    get(_t, k) {
      if (k === "className") return o.cls;
      if (k === "classList") return { contains: () => false, add() {}, remove() {}, toggle() {} };
      return any()[k];
    },
  });
  const document = new Proxy({}, {
    get(_t, k) {
      if (k === "body") return body;
      if (k === "documentElement") return html;
      if (k === "readyState") return "loading";
      if (k === "hidden") return false;
      if (k === "createElement") return (tag) => element(tag);
      if (k === "createElementNS") return () => any();
      if (k === "head") return { appendChild() {} };
      if (k === "querySelector") return () => null;
      if (k === "querySelectorAll") return () => [];
      if (k === "getElementById") return () => null;
      if (k === "addEventListener") return (type, f) => { if (type === "DOMContentLoaded") dcl.push(f); };
      if (k === "getAnimations") return () => [];
      return any()[k];
    },
  });
  const win = {
    document, navigator: any(), console, JSON, Math, Date, Set, Map, Promise, Number, String, Array, Object, isFinite, parseFloat,
    MutationObserver: class { constructor(cb) { this.cb = cb; this.on = false; } observe(t, opts) { this.on = true; observers.push({ m: this, t, opts }); } disconnect() { this.on = false; } },
    ResizeObserver: class { observe() {} disconnect() {} },
    matchMedia: () => ({ matches: false, addEventListener() {} }), getComputedStyle: () => any(),
    localStorage: { getItem: (k) => (k in store ? store[k] : null), setItem() {}, removeItem() {} },
    requestAnimationFrame: () => 0, cancelAnimationFrame() {}, addEventListener: (type, f) => winL.push([type, f]),
    innerWidth: 800, innerHeight: 600, devicePixelRatio: 1, performance: { now: () => 0 },
    setInterval: () => 0, setTimeout: () => 0, clearTimeout() {}, clearInterval() {},
    LUMEN: { persona: "balanced" }, LUMEN_FOCUS: !!o.focus,
  };
  win.window = win;
  vm.createContext(win);
  vm.runInContext(src, win);
  const before = !!win.lumenMascot;
  // the parser puts the body in: what the head's observer sees, as a microtask before any frame
  body = { appendChild: (el) => appended.push(el), contains: () => false };
  observers.filter((x) => x.m.on && x.t === html && x.opts.childList).forEach((x) => x.m.cb([{ type: "childList" }]));
  const el = appended[0];
  const first = el ? el._rec.style.transform : null;
  // the bars change height as the new screen is built (a resize) before it has arrived: it stays where it is
  win.innerHeight = 560;
  winL.filter((x) => x[0] === "resize" || x[0] === "scroll").forEach((x) => x[1]({}));
  return { before, booted: !!win.lumenMascot, waitedFor: observers.some((x) => x.t === html && x.opts.childList),
    dclFallback: dcl.length > 0, style: el ? el._rec.style : null, first,
    savesOnPagehide: winL.some((x) => x[0] === "pagehide") };
}

// Focus off, a card page: on the page at once, at the spot it was on the last screen (it glides on from there)
let r = run({ cls: "lumen lumen-reviewer", from: [700, 500] });
facts.off = r;
check("not booted before there is a body", !r.before);
check("waits for the body with an observer on <html> (and DOMContentLoaded as a fallback)", r.waitedFor && r.dclFallback);
check("on the page as the body starts", r.booted && r.style);
check("placed at the last spot from its first frame", r.style && /translate3d\(700px, 500px, 0\)/.test(r.style.transform || ""));
check("drawn", r.style && r.style.visibility !== "hidden");
check("a resize before it has arrived doesn't move it", r.style && r.style.transform === r.first);
check("its spot is saved as the page goes", r.savesOnPagehide);

// Focus on, a card page, the same corner as a moment ago: drawn from the first frame, in place
r = run({ cls: "lumen lumen-reviewer", from: [700, 500], focus: true });
facts.focusCorner = r.style;
check("Focus, same corner: drawn from the first frame", r.style && r.style.visibility !== "hidden" && /translate3d\(700px, 500px, 0\)/.test(r.style.transform || ""));

// Focus on, last seen elsewhere (the home screen's seat): simply in its corner from the first frame
r = run({ cls: "lumen lumen-reviewer", from: [300, 100], focus: true });
check("Focus, from another spot: in its corner from the first frame", r.style && r.style.visibility !== "hidden" && /translate3d\(700px, 500px, 0\)/.test(r.style.transform || ""));

// Focus on, the home screen: its seat isn't built yet, so not drawn until it's placed
r = run({ cls: "lumen lumen-page lumen-decks", from: [700, 500], focus: true });
check("Focus, home screen: hidden until seated", r.style && r.style.visibility === "hidden");

// ---- the glide onto a new screen, on a hand-driven clock (o.seat: the home screen's seat, a DOMRect)
function glide(o) {
  const dcl = [], winL = [], rafs = [];
  let body = null, now = 1000, rafId = 0;
  const appended = [];
  const store = { "lumen.pip.last": JSON.stringify({ x: o.from[0], y: o.from[1], z: o.from[2] || 1, t: Date.now() }) };
  const html = new Proxy({}, {
    get(_t, k) {
      if (k === "className") return o.cls;
      if (k === "classList") return { contains: () => false, add() {}, remove() {}, toggle() {} };
      return any()[k];
    },
  });
  const seat = o.seat ? { getBoundingClientRect: () => o.seat } : null;
  const document = new Proxy({}, {
    get(_t, k) {
      if (k === "body") return body;
      if (k === "documentElement") return html;
      if (k === "readyState") return "loading";
      if (k === "hidden") return false;
      if (k === "createElement") return (tag) => element(tag);
      if (k === "createElementNS") return () => any();
      if (k === "head") return { appendChild() {} };
      if (k === "querySelector") return (sel) => (sel === ".h-pip" ? seat : null);
      if (k === "querySelectorAll") return () => [];
      if (k === "getElementById") return () => null;
      if (k === "addEventListener") return (type, f) => { if (type === "DOMContentLoaded") dcl.push(f); };
      if (k === "getAnimations") return () => [];
      return any()[k];
    },
  });
  const win = {
    document, navigator: any(), console, JSON, Math, Date, Set, Map, Promise, Number, String, Array, Object, isFinite, parseFloat,
    MutationObserver: class { constructor(cb) { this.cb = cb; } observe() {} disconnect() {} },
    ResizeObserver: class { observe() {} disconnect() {} },
    matchMedia: () => ({ matches: false, addEventListener() {} }), getComputedStyle: () => any(),
    localStorage: { getItem: (k) => (k in store ? store[k] : null), setItem() {}, removeItem() {} },
    requestAnimationFrame: (f) => { rafs.push(f); return ++rafId; }, cancelAnimationFrame() {}, addEventListener: (type, f) => winL.push([type, f]),
    innerWidth: 800, innerHeight: 600, devicePixelRatio: 1, performance: { now: () => now },
    setInterval: () => 0, setTimeout: () => 0, clearTimeout() {}, clearInterval() {},
    LUMEN: { persona: "balanced" }, LUMEN_FOCUS: false,
  };
  win.window = win;
  vm.createContext(win);
  vm.runInContext(src, win);
  body = { appendChild: (el) => appended.push(el), contains: () => false };
  dcl.splice(0).forEach((f) => f());   // DOMContentLoaded boots it (its own observer isn't driven here)...
  dcl.splice(0).forEach((f) => f());   // ...and it arrives
  const el = appended[0];
  const xy = () => { const m = /translate3d\(([-\d.]+)px, ([-\d.]+)px, 0\) scale\(([-\d.]+)\)/.exec(el._rec.style.transform || ""); return m ? [+m[1], +m[2], +m[3]] : null; };
  const frame = (t) => { now = t; rafs.splice(0).forEach((f) => f(t)); return xy(); };
  return { el, xy, frame, winL, win };
}
{
  // from where it was on the last screen (100, 60) to the card page's corner (700, 500)
  const g = glide({ cls: "lumen lumen-reviewer", from: [100, 60] });
  const start = g.xy();
  const p1 = g.frame(1000);   // the new page's first frame
  const p2 = g.frame(1230);   // ...then nothing for 230 ms (its own startup work)
  const share = (p) => (p[0] - 100) / 600;
  facts.glide = { start, p1, p2, share2: p2 && +share(p2).toFixed(3) };
  check("glide: starts where it was on the last screen", start && start[0] === 100 && start[1] === 60);
  check("glide: a long first gap doesn't take it most of the way unseen (at most 25% after two frames)", p2 && share(p2) > 0 && share(p2) < 0.25);
  const before = g.frame(1263);
  g.win.innerHeight = 560;   // the bars settle: the page is resized mid-glide
  g.winL.filter((x) => x[0] === "resize").forEach((x) => x[1]({}));
  const after = g.xy();
  check("glide: a resize on the way doesn't put it straight into place", before && after && after[0] === before[0] && after[1] === before[1]);
  let t = 1263, p = after;
  for (let i = 0; i < 200; i++) { t += 16; p = g.frame(t) || p; }
  facts.glideEnd = p;
  check("glide: it still lands in its corner (as the window is now)", p && Math.abs(p[0] - 700) < 0.5 && Math.abs(p[1] - (560 - 84 - 16)) < 0.5);
}
{
  // the home screen: into its seat beside the greeting at 0.69, and what it says is counter-scaled to match
  const g = glide({ cls: "lumen lumen-page lumen-decks", from: [700, 500], seat: { left: 186, top: 65, width: 58, height: 58, right: 244, bottom: 123 } });
  let t = 1000, p = null;
  for (let i = 0; i < 200; i++) { p = g.frame(t) || p; t += 16; }
  const bub = g.el._rec.kids[".pip-bubble"];
  const k = bub && bub._rec.style["--pip-z"];
  facts.seat = { p, k };
  check("seat: seated at its zoom", p && Math.abs(p[0] - 186) < 0.5 && Math.abs(p[2] - 58 / 84) < 0.003);
  check("seat: the bubble is counter-scaled by the same zoom (--pip-z)", k === String(Math.round((58 / 84) * 1000) / 1000));
}

console.log(JSON.stringify({ ok: !fails.length, fails, facts }));
