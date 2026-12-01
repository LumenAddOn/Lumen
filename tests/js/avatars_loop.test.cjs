// web/avatars.js's frame loop in node, on a tiny fake page (vm) with a hand-driven clock.
// What it guards: at rest (html.lumen-still) and in Focus (html.lumen-focus) a canvas assistant is still drawn when
// something needs it: a canvas just put on the page, thinking, talking, a reaction; and the loop stops again after.
// Prints one JSON line: {"ok": bool, "fails": [...], "facts": {...}}
"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const src = fs.readFileSync(path.join(__dirname, "..", "..", "web", "avatars.js"), "utf8");
const fails = [];
const check = (name, ok) => { if (!ok) fails.push(name); };
const facts = {};

// ---- a clock, animation frames and timers we drive by hand
let now = 1000;
let rafs = [];
let timers = [];
let tid = 0;
const observers = [];   // [{cb, target, opts}]
const resizers = [];

function classList(owner) {
  const set = new Set();
  return {
    set,
    contains: (c) => set.has(c),
    add(...cs) { cs.forEach((c) => set.add(c)); notify(owner); },
    remove(...cs) { cs.forEach((c) => set.delete(c)); notify(owner); },
    toggle(c, on) { const want = on === undefined ? !set.has(c) : !!on; want ? set.add(c) : set.delete(c); notify(owner); return want; },
  };
}
function notify(target) {   // class attribute changes, delivered at once (a microtask in a browser)
  for (const o of observers) {
    if (!o.opts.attributes) continue;
    const under = o.opts.subtree ? contains(o.target, target) : o.target === target;
    if (under) o.cb([{ type: "attributes", target, attributeName: "class" }]);
  }
}
function contains(a, b) { for (let n = b; n; n = n.parentElement) if (n === a) return true; return false; }

function el(tag, parent) {
  const e = {
    nodeType: 1, tagName: tag.toUpperCase(), parentElement: parent || null, dataset: {}, style: {}, children: [],
    isConnected: true, rect: { left: 0, top: 0, width: 0, height: 0, right: 0, bottom: 0 },
    getBoundingClientRect() { return this.rect; },
    closest(sel) {
      const names = sel.split(",").map((x) => x.trim());
      for (let n = this; n; n = n.parentElement) {
        if (names.some((s) => (s.startsWith(".") && n.classList.contains(s.slice(1))) || s.toUpperCase() === n.tagName)) return n;
      }
      return null;
    },
    matches() { return false; },
    querySelector() { return null; },
    appendChild(c) { this.children.push(c); c.parentElement = this; return c; },
  };
  e.classList = classList(e);
  if (parent) parent.children.push(e);
  return e;
}
const html = el("html");
const head = el("head", html);
const body = el("body", html);
const canvases = [];
let draws = 0;

function canvas(kind, host, size) {
  const cv = el("canvas", host);
  cv.classList.set.add("av-cv");
  cv.dataset.av = kind;
  cv.width = 300; cv.height = 150;
  const s = size === undefined ? 80 : size;
  cv.rect = { left: 100, top: 100, width: s, height: s, right: 100 + s, bottom: 100 + s };
  const ctx = new Proxy({}, {
    get(t, k) {
      if (k === "clearRect") return () => { draws += 1; cv.drawn = (cv.drawn || 0) + 1; };
      if (k === "createRadialGradient" || k === "createLinearGradient") return () => ({ addColorStop() {} });
      if (k === "getImageData") return () => ({ data: [] });
      if (k in t) return t[k];
      return () => {};
    },
    set(t, k, v) { t[k] = v; return true; },
  });
  cv.getContext = () => ctx;
  canvases.push(cv);
  return cv;
}

const document = {
  documentElement: html, head, body, hidden: false,
  getElementById: () => null,
  createElement: (tag) => (tag === "canvas" ? canvas("x", null) : el(tag)),
  querySelectorAll: (sel) => (sel === "canvas.av-cv" ? canvases.filter((c) => c.parentElement && c.dataset.av !== "x") : []),
  addEventListener() {},
};
class MutationObserver {
  constructor(cb) { this.cb = cb; }
  observe(target, opts) { observers.push({ cb: this.cb, target, opts }); }
  disconnect() {}
}
class ResizeObserver {
  constructor(cb) { this.cb = cb; this.els = []; resizers.push(this); }
  observe(e) { this.els.push(e); }
}
const win = {
  document, MutationObserver, ResizeObserver, innerWidth: 1200, innerHeight: 800, devicePixelRatio: 1,
  performance: { now: () => now },
  requestAnimationFrame: (f) => { rafs.push(f); return rafs.length; },
  setTimeout: (f, ms) => { timers.push({ id: ++tid, at: now + (ms || 0), f }); return tid; },
  clearTimeout: (id) => { timers = timers.filter((t) => t.id !== id); },
  setInterval: () => 0,
  matchMedia: () => ({ matches: false }),
  getComputedStyle: () => ({ getPropertyValue: () => "#0a84ff" }),
  addEventListener() {},
  Image: function () {},
  console,
  Math, JSON, Set, Map, Proxy,
};
win.window = win;
vm.createContext(win);
vm.runInContext(src, win);
const A = win.LumenAvatars;

// one 16 ms tick: due timers, then the frames asked for
function tick() {
  now += 16;
  const due = timers.filter((t) => t.at <= now);
  timers = timers.filter((t) => t.at > now);
  due.forEach((t) => t.f());
  const fs_ = rafs; rafs = [];
  fs_.forEach((f) => f(now));
}
function run(ms) { const end = now + ms; while (now < end) tick(); }
const idle = () => rafs.length === 0 && timers.length === 0;
function drawsOver(ms) { const d = draws; run(ms); return draws - d; }

// ---- 1. Focus on before the assistant arrives: a new canvas is still drawn once (it was a blank 300x150)
html.classList.add("lumen-focus");
const pip = el("div", body); pip.classList.set.add("lumen-pip");
const fig = el("div", pip);
A.markup("orb");   // asks for scan() on the next frame
const cv = canvas("orb", fig, 80);
run(200);
facts.newCanvas = { w: cv.width, h: cv.height, drawn: cv.drawn || 0 };
check("Focus on: a canvas assistant put on the page is sized and drawn", cv.width === 80 && cv.height === 80 && (cv.drawn || 0) >= 1);
run(2000);
check("Focus on, nothing happening: the loop stops (a still frame)", idle());
check("Focus on, idle: no draws", drawsOver(1000) === 0);

// ---- 2. thinking in Focus (Explain and Pip's thinking call lumenMascot.busy, which sets .busy on the host)
pip.classList.add("busy");
const busyDraws = drawsOver(1000);
facts.busyDrawsPerSecond = busyDraws;
check("Focus on: thinking animates (frames while .busy)", busyDraws >= 20);
pip.classList.remove("busy");
run(3000);
check("Focus on: after thinking the loop settles and stops", idle());

// ---- 3. talking and a reaction in Focus
pip.classList.add("talking");
check("Focus on: talking animates", drawsOver(500) >= 10);
pip.classList.remove("talking");
run(3000);
check("talking over: stops again", idle());

// ---- 4. thinking shown by a panel around the assistant (.thinking on an ancestor, as assistant.js does)
const panel = el("div", body);
const av = el("span", panel); av.classList.set.add("lumen-av");
const cv2 = canvas("pulse", av, 40);
A.markup("pulse");
run(300);
check("a second canvas (Focus on) is drawn", (cv2.drawn || 0) >= 1);
run(3000);
check("both idle: stopped", idle());
panel.classList.add("thinking");
check(".thinking on a panel around it animates", drawsOver(500) >= 10);
panel.classList.remove("thinking");
run(3000);

// ---- 4b. an assistant picked while Focus is on grows in (setAvatar's swap: scale .4 to 1): drawn at its full size
const host4 = el("div", body); host4.classList.set.add("lumen-av");
const cv4 = canvas("aura", host4, 32);
A.markup("aura");
run(100);
cv4.rect = { left: 100, top: 100, width: 80, height: 80, right: 180, bottom: 180 };   // (grown, by a transform: no resize event)
run(3000);
facts.grownCanvas = [cv4.width, cv4.height];
check("Focus on: a new assistant growing in is drawn at its full size", cv4.width === 80 && cv4.height === 80);
check("and then the loop stops", idle());

// ---- 5. resting with Focus off (20 s without the pointer; keyboard study): a reaction still plays
html.classList.remove("lumen-focus");
run(500);
html.classList.add("lumen-still");
run(3000);
check("resting: the loop stops", idle());
pip.classList.add("perk", "cheer");
const cheerDraws = drawsOver(800);
facts.cheerDrawsResting = cheerDraws;
check("resting: a reaction (perk, cheer) animates", cheerDraws >= 15);
pip.classList.remove("perk", "cheer");
run(3000);
check("resting: after the reaction it stops again", idle());

// ---- 6. a canvas with no size yet waits for its size, without a frame every 66 ms at rest
const host3 = el("div", body); host3.classList.set.add("lumen-av");
const cv3 = canvas("dew", host3, 0);
A.markup("dew");
run(1000);
check("resting: an unsized canvas doesn't keep the loop running", idle() && !(cv3.drawn || 0));
cv3.rect = { left: 10, top: 10, width: 50, height: 50, right: 60, bottom: 60 };
resizers.forEach((r) => r.cb([{ target: cv3 }]));
run(300);
check("resting: once it has a size it is drawn", (cv3.drawn || 0) >= 1);
run(3000);
check("and then it stops", idle());

// ---- 7. no rest, no Focus: idles at about 15 frames a second on a timer
html.classList.remove("lumen-still");
run(4000);
const d0 = cv.drawn;
run(2000);
const per = (cv.drawn - d0) / 2;   // (frames drawn for one canvas, a second)
facts.idleFps = per;
check("idle (no rest, no Focus): about 15 fps", per >= 12 && per <= 17);

console.log(JSON.stringify({ ok: !fails.length, fails, facts }));
