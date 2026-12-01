// Explain's slide on the page side (web/lumen.js: lumenSlide), run for real on a small model of a page:
// node tests/js/slide.test.mjs  (prints {"ok":true,"fails":[]})
// The model lays out three blocks from the page's width (the window's, or the narrower width lumen.js lays the page
// out at for a moment to see where things will go): a card in the middle, a button against the right edge and one
// against the left. Their boxes on screen include the translate lumen.js gives them. Time and animation frames are
// the test's own.
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const full = fs.readFileSync(path.join(ROOT, "web", "lumen.js"), "utf8");
const SRC = full.slice(0, full.indexOf("/* ---------------- Pomodoro chip"));
const fails = [];
const check = (name, ok, got) => { if (!ok) fails.push(name + (got === undefined ? "" : " (got " + JSON.stringify(got) + ")")); };

function page(W = 1600, opts = {}) {
  const M = { W, now: 0 };
  const listeners = {}, frames = [], ros = [];
  let qaAsks = 0;
  const classes = new Set(["lumen", "lumen-reviewer"]);
  const classList = {
    add: (...c) => c.forEach((x) => classes.add(x)), remove: (...c) => c.forEach((x) => classes.delete(x)),
    toggle: (c, on) => { if (on === undefined ? !classes.has(c) : on) classes.add(c); else classes.delete(c); },
    contains: (c) => classes.has(c),
  };
  const rootStyle = { width: "", translate: "", setProperty(k, v) { if (k === "width") this.width = v; }, removeProperty(k) { if (k === "width") this.width = ""; },
    getPropertyValue(k) { return k === "width" ? this.width : ""; }, getPropertyPriority() { return ""; } };
  const laidW = () => (rootStyle.width ? parseFloat(rootStyle.width) : M.W);
  const shift = (el) => parseFloat(el.style.translate || "0") || 0;
  const block = (name, place, w, cs = {}, h = 60) => {
    const el = { nodeType: 1, tagName: "DIV", name, children: [], childNodes: [], isConnected: true, style: { translate: "", willChange: "" },
      contains: (x) => x === el, cs };
    el.getBoundingClientRect = () => { const l = place(laidW(), w) + shift(el); return { left: l, right: l + w, top: 100, bottom: 100 + h, width: w, height: h }; };
    return el;
  };
  const card = block("card", (L, w) => (L - w) / 2, 500);
  const right = block("right", (L, w) => L - 20 - w, 90);
  const left = block("left", () => 20, 90);
  // Pip-like figures, placed against the window by their own script (on a new width, and on a scroll): one in
  // the right-hand corner, and one seated over a place the card keeps for it (its seat, 10px into the card)
  const own = { corner: W - 120, seated: 0 };
  const seat = { isConnected: true, getBoundingClientRect: () => { const l = card.getBoundingClientRect().left + 10; return { left: l, right: l + 40, top: 100, bottom: 140, width: 40, height: 40 }; } };
  card.contains = (x) => x === card || x === seat;
  const corner = block("corner", () => own.corner, 100, { position: "fixed" });
  const seated = block("seated", () => own.seated, 40, { position: "fixed" }, 40);
  const figures = { corner: [corner], seated: [seated], none: [] }[opts.figures || "none"];
  const body = { children: [card, right, left, ...figures], childNodes: [], classList: { contains: () => false } };
  const root = { classList, style: rootStyle, dataset: {}, get clientWidth() { return M.W; } };
  const style = (el) => ({ ...base(), ...((el && el.cs) || {}) });
  const base = () => ({ display: "block", position: "static", visibility: "visible", transform: "none", willChange: "auto",
    backgroundColor: "rgb(30, 30, 30)", backgroundImage: "none", boxShadow: "none", overflowY: "visible", marginTop: "0px", marginBottom: "0px",
    borderTopWidth: "0px", borderRightWidth: "0px", borderBottomWidth: "0px", borderLeftWidth: "0px" });
  const doc = { documentElement: root, body, scrollingElement: { scrollHeight: 600, clientHeight: 600, scrollTop: 0 }, readyState: "complete",
    getElementById: (id) => { if (id === "qa") qaAsks++; return null; },
    elementsFromPoint: (x, y) => [seated, seat, card].filter((e) => { const r = e.getBoundingClientRect(); return x >= r.left && x <= r.right && y >= r.top && y <= r.bottom; }),
    addEventListener() {}, createElement: () => ({ style: {}, remove() {}, setAttribute() {} }) };
  // a long card scrolled down: a line of text whose place in the page depends on the width it's laid out at (the
  // text wraps again: narrower is taller above it)
  if (opts.long) {
    const se = doc.scrollingElement;
    se.scrollTop = 900; se.scrollHeight = 4000;
    const line = { nodeType: 3, nodeValue: "Preload stretches the ventricle", isConnected: true };
    const docY = () => 1000 + (1600 - laidW()) * 0.3;
    body.contains = (n) => n === line;
    doc.getElementById = (id) => { if (id === "qa") qaAsks++; return null; };
    body.getBoundingClientRect = () => ({ left: 0, right: M.W, top: -se.scrollTop, bottom: 4000 - se.scrollTop, width: M.W, height: 4000 });
    doc.caretRangeFromPoint = () => ({ startContainer: line, startOffset: 3 });
    doc.createRange = () => ({ setStart() {}, setEnd() {}, getBoundingClientRect: () => {
      const t = docY() - se.scrollTop; return { left: 20, right: 30, top: t, bottom: t + 20, width: 10, height: 20 }; } });
    M.lineTop = () => docY() - se.scrollTop;
    M.se = se;
  }
  class RO { constructor(f) { this.f = f; ros.push(this); } observe() {} disconnect() {} }
  class MO { constructor() {} observe() {} }
  const win = { document: doc, navigator: { platform: "Linux x86_64", userAgent: "Linux" }, NodeFilter: { SHOW_TEXT: 4, SHOW_ELEMENT: 1 },
    get innerWidth() { return M.W; }, innerHeight: 600, scrollY: 0, performance: { now: () => M.now },
    getComputedStyle: style, matchMedia: () => ({ matches: false, addEventListener() {} }),
    addEventListener: (t, f) => { (listeners[t] = listeners[t] || []).push(f); },
    dispatchEvent: (e) => { (listeners[e.type] || []).forEach((f) => f(e)); return true; }, Event: class { constructor(t) { this.type = t; } },
    requestAnimationFrame: (f) => { frames.push(f); return frames.length; }, cancelAnimationFrame: (h) => { frames[h - 1] = null; },
    ResizeObserver: RO, MutationObserver: MO, onShownHook: [], LUMEN: { motion: 1 },
    setTimeout: () => 0, clearTimeout() {}, Math, JSON, Set, Map, Array, Object, String, Number, parseFloat, isNaN, Promise, console };
  win.window = win;
  vm.createContext(win);
  vm.runInContext(SRC, win);
  // (the figures' own script, after Lumen's: it places them from the window's width and where the seat is now)
  const seatNow = () => { own.seated = seat.getBoundingClientRect().left; };
  seatNow();
  win.addEventListener("resize", () => { own.corner = M.W - 120; seatNow(); });
  win.addEventListener("scroll", seatNow);
  const api = {
    M, classes, card, right, left, ros, corner, seated, seat,
    get qaAsks() { return qaAsks; },
    // one animation frame, ms after the last
    frame(ms = 1000 / 60) {
      M.now += ms;
      const fs_ = frames.splice(0).filter(Boolean);
      fs_.forEach((f) => f(M.now));
    },
    resize(w) { M.W = w; (listeners.resize || []).forEach((f) => f()); },
    scroll() { (listeners.scroll || []).forEach((f) => f({ type: "scroll" })); },
    x: (el) => el.getBoundingClientRect().left,
    go: (o) => win.lumenSlide.go(o),
    release: () => win.lumenSlide.release(),
  };
  return api;
}

// the spring the bubble slides on (side_geom.spring_step, SLIDE = 0.35s, critically damped), for the bubble's p
function bubble(p, v, target, dt, resp = 0.35) {
  const k = (2 * Math.PI / resp) ** 2, c = 4 * Math.PI / resp, n = Math.max(1, Math.ceil(dt / 0.004)), h = dt / n;
  for (let i = 0; i < n; i++) { v += (-k * (p - target) - c * v) * h; p += v * h; }
  return [p, v];
}
const ROOM = 424;

// 1. coming in: the blocks glide on the bubble's spring to where the narrower page puts them, then the width comes
// once, and nothing jumps
{
  const P = page(1600);
  const at0 = { card: P.x(P.card), right: P.x(P.right), left: P.x(P.left) };
  P.go({ to: 1, room: ROOM, resp: 0.35, narrow: false });
  check("the page knows it's sliding", P.classes.has("lumen-sliding"));
  let p = 0, v = 0, worst = 0, prev = P.x(P.card), sync = 0;
  for (let i = 0; i < 40; i++) {
    P.frame();
    [p, v] = bubble(p, v, 1, 1 / 60);
    const x = P.x(P.card);
    worst = Math.max(worst, Math.abs(x - prev));
    prev = x;
    sync = Math.max(sync, Math.abs((x - at0.card) - (-ROOM / 2) * p));
  }
  check("the card glides on the bubble's spring (in step with it)", sync < 6, sync);
  check("...to the narrower page's middle", Math.abs(P.x(P.card) - (at0.card - ROOM / 2)) < 1, P.x(P.card) - at0.card);
  check("the right-hand button goes the whole way, the left one stays", Math.abs(P.x(P.right) - (at0.right - ROOM)) < 1
    && Math.abs(P.x(P.left) - at0.left) < 0.5, [P.x(P.right) - at0.right, P.x(P.left) - at0.left]);
  check("no frame moves the card more than a smooth step", worst < 40, worst);
  const before = { card: P.x(P.card), right: P.x(P.right) };
  P.resize(1600 - ROOM);   // the single new width
  check("the new width lands with nothing moving", Math.abs(P.x(P.card) - before.card) < 0.5 && Math.abs(P.x(P.right) - before.right) < 0.5,
    [P.x(P.card) - before.card, P.x(P.right) - before.right]);
  P.frame(); P.frame();
  check("...and the translates are gone once it's home", P.card.style.translate === "" && P.right.style.translate === "",
    [P.card.style.translate, P.right.style.translate]);
  check("the page isn't sliding any more", !P.classes.has("lumen-sliding"));
}

// 2. going out: told first, the width comes back at once, everything stays where it was on screen until the wider
// page is on screen (sidebar.py releases it as the bay goes: nothing glides under the bay), then glides home
{
  const P = page(1600 - ROOM);
  const at0 = P.x(P.card), r0 = P.x(P.right);
  P.go({ to: 0, room: ROOM, resp: 0.35, narrow: true });
  P.resize(1600);
  check("the width comes back with the card where it was", Math.abs(P.x(P.card) - at0) < 0.5, P.x(P.card) - at0);
  for (let i = 0; i < 6; i++) P.frame();
  check("...and everything waits there until it's released", Math.abs(P.x(P.card) - at0) < 0.5 && Math.abs(P.x(P.right) - r0) < 0.5
    && P.classes.has("lumen-sliding"), [P.x(P.card) - at0, P.x(P.right) - r0]);
  P.release();
  let prev = P.x(P.card), worst = 0;
  for (let i = 0; i < 45; i++) { P.frame(); worst = Math.max(worst, Math.abs(P.x(P.card) - prev)); prev = P.x(P.card); }
  check("...then glides home to the wider page's middle", Math.abs(P.x(P.card) - (at0 + ROOM / 2)) < 0.5, P.x(P.card) - at0);
  check("...smoothly", worst < 40, worst);
}

// 3. turned round mid-way: from where everything is on screen, at its speed (no jump, no stop)
{
  const P = page(1600);
  P.go({ to: 1, room: ROOM, resp: 0.35, narrow: false });
  for (let i = 0; i < 8; i++) P.frame();
  const a = P.x(P.card); P.frame(); const b = P.x(P.card);
  const v0 = b - a;
  P.go({ to: 0, room: ROOM, resp: 0.35, narrow: false });   // (closed again before it arrived: no new width)
  P.frame();
  const c = P.x(P.card);
  check("turning round starts from where the card is", Math.abs(c - b) < Math.abs(v0) * 1.5 + 0.5, [b, c, v0]);
  check("...still moving the way it was for a moment (its speed carried, not stopped)", (c - b) * v0 > 0, [c - b, v0]);
  for (let i = 0; i < 60; i++) P.frame();
  check("...and home again", Math.abs(P.x(P.card) - (1600 - 500) / 2) < 0.5, P.x(P.card));
}

// 4. the fits wait for the slide: the ResizeObserver doesn't fit while sliding; the new width is fitted once
{
  const P = page(1600);
  P.go({ to: 1, room: ROOM, resp: 0.35, narrow: false });
  const n0 = P.qaAsks;
  P.ros.forEach((o) => o.f([]));   // (the card's own observer sees a new size while it slides)
  check("no fit from the ResizeObserver while sliding", P.qaAsks === n0, P.qaAsks - n0);
  for (let i = 0; i < 40; i++) P.frame();
  const n1 = P.qaAsks;
  P.resize(1600 - ROOM);
  for (let i = 0; i < 5; i++) P.frame();
  check("the single new width is fitted once", P.qaAsks - n1 === 1, P.qaAsks - n1);
  // turned round before the width came: the slide ends at home without one, and fits what it held back then
  const Q = page(1600);
  Q.go({ to: 1, room: ROOM, resp: 0.35, narrow: false });
  for (let i = 0; i < 5; i++) Q.frame();
  Q.go({ to: 0, room: ROOM, resp: 0.35, narrow: false });
  const m0 = Q.qaAsks;
  for (let i = 0; i < 60; i++) Q.frame();
  check("a slide that ends with no new width fits once when it's over", Q.qaAsks - m0 === 1 && !Q.classes.has("lumen-sliding"), Q.qaAsks - m0);
}

// (the most a smooth glide of the whole room moves in a frame: the spring's top speed, ROOM w / e, and a little)
const STEP = 1.1 * ROOM * (2 * Math.PI / 0.35) / Math.E / 60;

// 5. a figure its own script places against the window (Pip in its corner): it keeps its place on screen when its
// script moves it at the new width, then glides on to its corner (never left behind where it was)
for (const dir of ["in", "out"]) {
  const P = page(dir === "in" ? 1600 : 1600 - ROOM, { figures: "corner" });
  const W1 = dir === "in" ? 1600 - ROOM : 1600;
  P.go({ to: dir === "in" ? 1 : 0, room: ROOM, resp: 0.35, narrow: dir === "out" });
  if (dir === "in") for (let i = 0; i < 40; i++) P.frame();
  const x0 = P.x(P.corner);
  P.resize(W1);
  P.frame();   // (the frame that shows the new width)
  check(dir + ": its script's move at the new width doesn't show", Math.abs(P.x(P.corner) - x0) < (dir === "in" ? STEP : 0.5), P.x(P.corner) - x0);
  if (dir === "out") { P.frame(); check("out: ...nor does it glide before it's released", Math.abs(P.x(P.corner) - x0) < 0.5, P.x(P.corner) - x0); P.release(); }
  let prev = P.x(P.corner), worst = 0;
  for (let i = 0; i < 60; i++) { P.frame(); worst = Math.max(worst, Math.abs(P.x(P.corner) - prev)); prev = P.x(P.corner); }
  check(dir + ": ...then it's in its corner of the new width", Math.abs(P.x(P.corner) - (W1 - 120)) < 0.5 && P.corner.style.translate === "",
    [P.x(P.corner), W1 - 120, P.corner.style.translate]);
  check(dir + ": ...smoothly", worst < STEP, worst);
}

// 6. a figure seated over a place in the page (Pip in the home screen's header) stays on its seat all the way, in
// and out, though its script seats it again at the new width; once it's over, its script has it there by itself
for (const dir of ["in", "out"]) {
  const P = page(dir === "in" ? 1600 : 1600 - ROOM, { figures: "seated" });
  P.go({ to: dir === "in" ? 1 : 0, room: ROOM, resp: 0.35, narrow: dir === "out" });
  let off = 0;
  const look = () => { off = Math.max(off, Math.abs(P.x(P.seated) - P.seat.getBoundingClientRect().left)); };
  if (dir === "in") for (let i = 0; i < 40; i++) { P.frame(); look(); }
  P.resize(dir === "in" ? 1600 - ROOM : 1600);
  if (dir === "out") { for (let i = 0; i < 3; i++) { P.frame(); look(); } P.release(); }
  for (let i = 0; i < 60; i++) { P.frame(); look(); }
  check(dir + ": on its seat on every frame", off < 0.5, off);
  check(dir + ": ...and there with no translate of Lumen's once it's over", P.seated.style.translate === "" && !P.classes.has("lumen-sliding")
    && Math.abs(P.x(P.seated) - P.seat.getBoundingClientRect().left) < 0.5, [P.seated.style.translate, P.x(P.seated), P.seat.getBoundingClientRect().left]);
}

// 7. a long card scrolled down: the line at the top of what you see stays where it is through the single new width
// (the text wraps again, so what's above it is taller or shorter), in and out, and a round trip ends where it began
{
  const P = page(1600, { long: true });
  const top0 = P.M.lineTop(), y0 = P.M.se.scrollTop;
  P.go({ to: 1, room: ROOM, resp: 0.35, narrow: false });
  for (let i = 0; i < 40; i++) P.frame();
  P.resize(1600 - ROOM);
  check("in: the line you were reading stays where it was on screen", Math.abs(P.M.lineTop() - top0) < 0.5, P.M.lineTop() - top0);
  for (let i = 0; i < 10; i++) P.frame();
  P.go({ to: 0, room: ROOM, resp: 0.35, narrow: true });
  P.resize(1600);
  check("out: ...and there again when the width comes back", Math.abs(P.M.lineTop() - top0) < 0.5, P.M.lineTop() - top0);
  P.release();
  for (let i = 0; i < 60; i++) P.frame();
  check("a round trip ends where it began (no drift)", Math.abs(P.M.se.scrollTop - y0) < 0.5 && !P.classes.has("lumen-sliding"), P.M.se.scrollTop - y0);
}

// 8. a new width with no slide (Reduce motion fades the bubble in place; a new window size): the line you were
// reading stays where it is too, and a round trip ends where it began
{
  const P = page(1600, { long: true });
  P.scroll(); P.frame();   // (you scrolled there: its place, noted once a frame)
  const top0 = P.M.lineTop(), y0 = P.M.se.scrollTop;
  P.resize(1600 - ROOM);
  check("no slide: the line stays where it was at the new width", Math.abs(P.M.lineTop() - top0) < 0.5, P.M.lineTop() - top0);
  check("...with the browser's own anchoring held off meanwhile", P.classes.has("lumen-keeping"));
  P.frame(); P.frame(); P.frame();
  check("...for a moment only", !P.classes.has("lumen-keeping"));
  P.resize(1600);
  check("no slide: back again with no drift", Math.abs(P.M.se.scrollTop - y0) < 0.5 && Math.abs(P.M.lineTop() - top0) < 0.5, P.M.se.scrollTop - y0);
}

// 9. going out on a busy machine: the page hears of it only after its width has come back. Nothing is left waiting
// for a width that already came, so turning round glides in again
{
  const P = page(1600 - ROOM);
  P.resize(1600);
  P.go({ to: 0, room: ROOM, resp: 0.35, narrow: true, full: 1600 });
  P.go({ to: 1, room: ROOM, resp: 0.35, narrow: false });
  const x0 = P.x(P.card);
  for (let i = 0; i < 40; i++) P.frame();
  check("heard late: turning round still glides the card aside", Math.abs(P.x(P.card) - (x0 - ROOM / 2)) < 1, P.x(P.card) - x0);
}

console.log(JSON.stringify({ ok: fails.length === 0, fails }));
process.exit(fails.length ? 1 : 0);
