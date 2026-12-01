// web/presslight.js in node: the pure part (CommonJS export) and lumenPressBar() on a tiny fake page (vm).
// Prints one JSON line: {"ok": bool, "fails": [...], "facts": {...}}
"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const file = path.join(__dirname, "..", "..", "web", "presslight.js");
const src = fs.readFileSync(file, "utf8");
const fails = [];
const check = (name, ok) => { if (!ok) fails.push(name); };
const facts = {};

// ---- a tiny DOM: elements with classes, children, rects and computed styles
function text(s) { return { nodeType: 3, nodeValue: s, get textContent() { return s; } }; }
function el(tag, opts) {
  const o = opts || {};
  const e = {
    nodeType: 1, tagName: tag.toUpperCase(), id: o.id || "", dataset: o.dataset || {}, childNodes: o.kids || [],
    classList: { contains: (c) => (o.cls || []).includes(c) }, style: o.style || {},
    rect: o.rect || { left: 0, top: 0, width: 0, height: 0 },
    getBoundingClientRect() { return this.rect; },
    get textContent() { return this.childNodes.map((n) => n.textContent).join(""); },
  };
  return e;
}
// Anki's buttons, as reviewer.py writes them
const ease = (n, label, ivl, x, extra) => el("button", Object.assign({ dataset: { ease: String(n) },
  kids: [text(label), el("span", { cls: ["nobold"], kids: [text(ivl)] })], rect: { left: x, top: 7, width: 90, height: 30 } }, extra));
const ansbut = (x) => el("button", { id: "ansbut", kids: [text("Show Answer"), el("span", { cls: ["stattxt"], kids: [text("12 + 3 + 40")] })],
  rect: { left: x, top: 6, width: 150, height: 32 } });

function doc(buttons, opts) {
  const o = opts || {};
  const middle = { querySelectorAll: () => buttons };
  return {
    documentElement: { classList: { contains: (c) => (o.html || []).includes(c) } },
    body: { classList: { contains: (c) => (o.body || []).includes(c) } },
    getElementById: (id) => (id === "middle" ? middle : null),
  };
}
const win = (opts) => {
  const o = opts || {};
  return {
    innerWidth: o.w || 1300, innerHeight: 44,
    matchMedia: (q) => ({ matches: !!o.reduce && /reduced-motion/.test(q) }),
    getComputedStyle: (e) => Object.assign({ visibility: "visible", display: "inline-block", opacity: "1" }, e.style),
  };
};

// ---- the pure part
const P = require(file);
facts.vars = P.VARS;
facts.fallback = P.FALLBACK;
facts.msg = P.MSG;
check("norm", P.norm(3) === "3" && P.norm("ans") === "ans" && P.norm(5) === "" && P.norm("x") === "" && P.norm(0) === "");
check("clean", P.clean("  Good \n  ") === "Good" && P.clean(null) === "" && P.clean("x".repeat(99)).length === 40);
// the label only: never the interval, never Show answer's counts
check("label: Good, no interval", JSON.stringify(P.parts(ease(3, "Good", "3d", 0))) === '{"label":"Good"}');
check("label: Again with <1m", P.parts(ease(1, "Again", "<1m", 0)).label === "Again");
check("label: Show answer, no counts", P.parts(ansbut(0)).label === "Show Answer");
const nested = el("button", { dataset: { ease: "2" }, kids: [el("b", { kids: [text("Hard ")] }), el("br"), el("span", { cls: ["nobold"], kids: [text("6m")] })] });
check("label: nested markup, a line break", P.parts(nested).label === "Hard");
check("label: a translation", P.parts(ease(4, "Einfach", "8 T", 0)).label === "Einfach");

const pal = { "--l-again": "rgb(229, 72, 77)", "--l-hard": "rgb(194, 124, 14)", "--l-good": "rgb(47, 158, 68)", "--l-easy": "rgb(10, 132, 255)", "--l-accent": "rgb(10, 132, 255)" };
const four = [ease(1, "Again", "<1m", 400), ease(2, "Hard", "6m", 500), ease(3, "Good", "3d", 600), ease(4, "Easy", "8d", 700)];
const s = P.snapshot(doc(four), win(), (v) => pal[v] || "");
facts.snapshot = s;
check("snapshot: every button, its rect and label", JSON.stringify(s.btn["3"]) === '{"x":600,"y":7,"w":90,"h":30,"label":"Good"}' && Object.keys(s.btn).join() === "1,2,3,4");
check("snapshot: no interval anywhere", !JSON.stringify(s).includes("3d") && !JSON.stringify(s).includes("ivl"));
check("snapshot: the colours the page paints with", s.pal["1"] === pal["--l-again"] && s.pal.ans === pal["--l-accent"]);
check("snapshot: size, light, motion", s.vw === 1300 && s.vh === 44 && s.dark === false && s.reduce === false);
check("snapshot: Reduce motion seen", P.snapshot(doc(four), win({ reduce: true }), () => "").reduce === true);
const noLumen = P.snapshot(doc(four), win(), () => "");
check("snapshot: without Lumen's look, Lumen's light palette", noLumen.pal["3"] === P.FALLBACK.light[3] && noLumen.pal.ans === P.FALLBACK.light.ans);
const night = P.snapshot(doc(four, { body: ["nightMode"] }), win(), () => "");
check("snapshot: night mode, the dark palette", night.dark === true && night.pal["2"] === P.FALLBACK.dark[2]);
check("snapshot: Show answer", JSON.stringify(P.snapshot(doc([ansbut(575)]), win(), () => "").btn) === '{"ans":{"x":575,"y":6,"w":150,"h":32,"label":"Show Answer"}}');
const hidden = P.snapshot(doc([ease(3, "Good", "3d", 600, { style: { visibility: "hidden" } }), ease(2, "Hard", "6m", 500, { style: { opacity: "0" } }),
  ease(4, "Easy", "8d", 700, { rect: { left: 0, top: 0, width: 0, height: 0 } })]), win(), () => "");
check("snapshot: a hidden button is 0 by 0 (Python falls back to the bar's centre)", hidden.btn["3"].w === 0 && hidden.btn["2"].h === 0 && hidden.btn["4"].w === 0);
const odd = P.snapshot(doc([el("button", { dataset: { ease: "7" } }), el("button", { id: "more" }), ease(3, "Good", "1d", 10), ease(3, "Good", "1d", 999)]), win(), () => "");
check("snapshot: other buttons left out, the first of a kind wins", Object.keys(odd.btn).join() === "3" && odd.btn["3"].x === 10);
check("snapshot: rounded to 0.1 px", P.snapshot(doc([ease(3, "Good", "", 600.04)]), win(), () => "").btn["3"].x === 600);

// ---- lumenPressBar on a fake page: only sends when something changed, and stops cleanly
function page() {
  const sent = [];
  const html = [];
  const clock = { t: 1000 };
  const reads = { n: 0 };
  const observers = [];
  let rafs = [];
  const timers = [];
  const btns = [ansbut(575)];
  const middle = { querySelectorAll: () => btns };
  const span = { style: {}, isConnected: true, setAttribute() {}, remove() { this.removed = true; } };
  const docu = {
    readyState: "complete",
    documentElement: { classList: { contains: (c) => html.includes(c) } },
    body: { classList: { contains: () => false }, appendChild: (x) => x },
    head: {},
    getElementById: (id) => (id === "middle" ? middle : null),
    createElement: () => span,
    addEventListener() {},
  };
  class MO { constructor(fn) { this.fn = fn; observers.push(this); } observe(t, o) { this.t = t; this.o = o; } disconnect() { this.off = true; } }
  class RO extends MO {}
  const w = {
    document: docu, innerWidth: 1300, innerHeight: 44,
    pycmd: (m) => sent.push(m),
    MutationObserver: MO, ResizeObserver: RO,
    requestAnimationFrame: (f) => { rafs.push(f); return rafs.length; }, cancelAnimationFrame: () => { rafs = []; },
    setTimeout: (f, ms) => { f.ms = ms; f.at = clock.t + (ms || 0); timers.push(f); return timers.length; }, clearTimeout: () => {},
    performance: { now: () => clock.t },
    matchMedia: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }),
    getComputedStyle: (e) => (e === docu.documentElement ? { getPropertyValue: (v) => { reads.n++; return pal[v] || ""; } } : { color: "rgb(1, 2, 3)", visibility: "visible", display: "block", opacity: "1" }),
    JSON, Math, Object, String, Array, Number,
  };
  w.window = w;
  const ctx = vm.createContext(w);
  vm.runInContext(src, ctx, { filename: "presslight.js" });
  const flush = () => { const r = rafs; rafs = []; r.forEach((f) => f()); };
  return { w, sent, observers, flush, btns, timers, html, clock, reads };
}
const pg = page();
check("bar: lumenPressBar defined, on", typeof pg.w.lumenPressBar === "function" && pg.w.lumenPressBar(true) === true);
pg.flush();
check("bar: sends once at the start", pg.sent.length === 1 && pg.sent[0].startsWith(P.MSG));
const first = JSON.parse(pg.sent[0].slice(P.MSG.length));
check("bar: what it sends", first.btn.ans && first.btn.ans.label === "Show Answer" && first.vw === 1300);
pg.observers.forEach((o) => o.fn());
pg.flush();
pg.timers.forEach((f) => f());
check("bar: nothing new, nothing sent", pg.sent.length === 1);
pg.clock.t += 2000;
pg.btns.splice(0, 1, ...four);   // Anki puts in the answer buttons
pg.observers[0].fn();
pg.flush();
check("bar: new buttons, sent once", pg.sent.length === 2 && JSON.parse(pg.sent[1].slice(P.MSG.length)).btn["3"].x === 600);
// something that keeps changing the bar (Anki sliding its height): one message per GAP at most, never one a frame
const pz = page();
pz.w.lumenPressBar(true);
pz.flush();
let mv = 0;
for (let i = 0; i < 15; i++) {   // 15 frames, 16 ms apart, the buttons a little further each frame
  pz.clock.t += 16;
  pz.btns[0].rect = Object.assign({}, pz.btns[0].rect, { top: 6 + (++mv) });
  pz.observers[0].fn();
  pz.flush();
  // (the throttle's timers when they're due; the 320 ms settle look is pushed back by every change)
  pz.timers.filter((f) => !f.done && f.ms < 320 && f.at <= pz.clock.t).forEach((f) => { f.done = true; f(); });
  pz.flush();
}
facts.throttled = pz.sent.length;
check("bar: a change every frame for 240 ms is a few messages, not one a frame", pz.sent.length >= 3 && pz.sent.length <= 7);
facts.colourReads = pz.reads.n;
check("bar: a move doesn't read the colours again (only the first message did)", pz.reads.n === 5);
pz.clock.t += 400;
const due = (p) => p.timers.filter((f) => !f.done && f.ms < 320 && f.at <= p.clock.t).forEach((f) => { f.done = true; f(); });
due(pz);
pz.flush();
pz.observers[1].fn();   // the theme changed (html's class or style, data-lumen-theme)
pz.clock.t += 100;
due(pz);
pz.flush();
facts.colourReads2 = pz.reads.n;
check("bar: a theme change reads them again", pz.reads.n === 10);
// Explain's slide (lumen.js moves the bar's blocks every frame for about 320 ms): a few messages, the last where the
// button ended up
const ps2 = page();
ps2.w.lumenPressBar(true);
ps2.flush();
ps2.clock.t += 2000;
ps2.html.push("lumen-sliding");
const s0 = ps2.sent.length;
for (let i = 0; i < 20; i++) {
  ps2.clock.t += 16;
  ps2.btns[0].rect = Object.assign({}, ps2.btns[0].rect, { left: 575 - (i + 1) * 10 });
  ps2.observers[0].fn();
  ps2.timers.filter((f) => !f.done && f.ms < 320 && f.at <= ps2.clock.t).forEach((f) => { f.done = true; f(); });
  ps2.flush();
}
ps2.html.splice(0, 1);
ps2.clock.t += 400;
ps2.timers.filter((f) => !f.done && f.at <= ps2.clock.t).forEach((f) => { f.done = true; f(); });
ps2.flush();
facts.slideMsgs = ps2.sent.length - s0;
check("bar: Explain's slide (20 frames) is a few messages, not one a frame", ps2.sent.length - s0 >= 3 && ps2.sent.length - s0 <= 8);
check("bar: the last one is where the button ended up", JSON.parse(ps2.sent[ps2.sent.length - 1].slice(P.MSG.length)).btn.ans.x === 375);
check("bar: watches the buttons, the theme and the size", pg.observers.length >= 4 && pg.observers.some((o) => o instanceof pg.w.ResizeObserver));
check("bar: off stops everything", pg.w.lumenPressBar(false) === false && pg.observers.every((o) => o.off));
pg.btns.splice(0, 4, ansbut(575));
pg.flush();
check("bar: off sends nothing", pg.sent.length === 2);
pg.w.lumenPressBar(true);
pg.flush();
check("bar: on again sends what's there now", pg.sent.length === 3);
check("the colour probe never transitions (Reduce motion's 1 ms transitions would read the last colour)", /transition:none!important/.test(src));
check("no per-press work and no old glow in the script", !/cloneNode|requestIdleCallback|box-shadow|addEventListener\("click"|keydown/.test(src));

process.stdout.write(JSON.stringify({ ok: fails.length === 0, fails, facts }) + "\n");
