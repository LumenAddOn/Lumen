// The review screen's fit (web/lumen.js: fitCard, inkBelow, the per-card hook, the glide), run for real on a small
// model of the page: node tests/js/fitcard.test.mjs  (prints {"ok":true,"fails":[]})
// The model lays the card out from the classes lumen.js sets (lumen.css and progress.css, in numbers): the glass
// card's margins (22px), border (1px) and padding (26px) on a picture, the capsule's 48px room under the card,
// and whatever the card template asks for itself.
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const full = fs.readFileSync(path.join(ROOT, "web", "lumen.js"), "utf8");
const SRC = full.slice(0, full.indexOf("/* ---------------- Pomodoro chip"));
const fails = [];
const check = (name, ok, got) => { if (!ok) fails.push(name + (got === undefined ? "" : " (got " + JSON.stringify(got) + ")")); };

function page(opt = {}) {
  const M = Object.assign({ W: 800, H: 600, tplPad: 0, scrollTop: 0, cls: [], reduce: false, rootOverflow: "visible",
    bodyOverflow: "visible", bodySH: null, kids: [] }, opt);
  const listeners = {}, docListeners = {}, mos = [], ros = [], anims = [], fits = [];
  const vars = {};
  const classes = new Set(["lumen", "lumen-reviewer", "lumen-rbot", ...M.cls]);
  const classList = {
    add: (...c) => c.forEach((x) => classes.add(x)),
    remove: (...c) => { if (c.includes("lumen-rfit")) fits.push(M.W + "x" + M.H); c.forEach((x) => classes.delete(x)); },
    toggle: (c, on) => { if (on === undefined ? !classes.has(c) : on) classes.add(c); else classes.delete(c); },
    contains: (c) => classes.has(c),
  };
  const root = { classList, style: { setProperty: (k, v) => { vars[k] = v; }, removeProperty: (k) => { delete vars[k]; } }, dataset: {} };
  const geo = () => {
    const bg = classes.has("lumen-bgimg");
    const m = bg && !classes.has("lumen-rfit") ? 22 : 0;
    const pad = bg ? (classes.has("lumen-rfit2") ? parseFloat(vars["--l-qa-pad"] || "0") : 26) : 0;
    const bt = bg && !classes.has("lumen-rfit2") ? 1 : 0;
    const pb = classes.has("lumen-rbot") && !classes.has("lumen-rnoroom") ? 48 : M.tplPad;
    const C = typeof M.C === "function" ? M.C(M.W) : M.C;
    return { m, pad, bt, pb, C, doc: 2 * m + 2 * bt + 2 * pad + C + pb };
  };
  const se = {
    get scrollHeight() { return M.bodySH == null ? Math.max(M.H, geo().doc) : M.H; },   // (a body scroller: the window never scrolls)
    get clientHeight() { return M.H; },
    get scrollTop() { return M.scrollTop; },
    set scrollTop(v) { M.scrollTop = Math.max(0, Math.min(v, this.scrollHeight - M.H)); },
  };
  const qaTopPage = () => geo().m;
  // the card's content, from the end: { text: "..." | tag: "DIV", y, h (in the card's content box), cs, before, after }
  const node = (k, parent) => {
    const n = k.text !== undefined ? { nodeType: 3, nodeValue: k.text } : { nodeType: 1, tagName: k.tag || "DIV", shadowRoot: k.shadow ? {} : null };
    n.parentNode = parent; n.k = k; n.childNodes = [];
    n.getBoundingClientRect = () => { const g = geo(), t = qaTopPage() + g.bt + g.pad + k.y - M.scrollTop; return { top: t, bottom: t + k.h, height: k.h }; };
    (k.kids || []).forEach((c) => n.childNodes.push(node(c, n)));
    return n;
  };
  const qa = { nodeType: 1, tagName: "DIV", id: "qa", childNodes: [], shadowRoot: null,
    getBoundingClientRect() { const g = geo(), t = qaTopPage() - M.scrollTop; return { top: t, bottom: t + 2 * g.bt + 2 * g.pad + g.C, height: 2 * g.bt + 2 * g.pad + g.C }; },
    get scrollHeight() { return 0; }, get clientHeight() { return 0; },
    animate(kf, o) { const a = { kf, o, currentTime: 0, effect: { target: qa }, cancel() { a.cancelled = true; } }; anims.push(a); return a; } };
  const setKids = (kids) => { qa.childNodes = kids.map((k) => node(k, qa)); };
  const link = (n) => {   // siblings and last children, for the walker
    n.childNodes.forEach((c, i) => { c.previousSibling = n.childNodes[i - 1] || null; link(c); });
    n.lastChild = n.childNodes[n.childNodes.length - 1] || null;
  };
  setKids(M.kids); link(qa);
  const body = { classList: { contains: () => false }, children: [qa],
    get scrollHeight() { return M.bodySH == null ? geo().doc : M.bodySH; }, get clientHeight() { return M.bodySH == null ? geo().doc : M.H; },
    scrollTop: 0, appendChild() {} };
  const style = (el, pseudo) => {
    if (pseudo) return { content: (el.k && el.k[pseudo === "::before" ? "before" : "after"]) || "none" };
    if (el === root) return { overflowY: M.rootOverflow };
    if (el === body) return { overflowY: M.bodyOverflow, marginTop: "0px", marginBottom: "0px" };
    if (el === qa) { const g = geo(); return { borderTopWidth: g.bt + "px", paddingTop: g.pad + "px" }; }
    return Object.assign({ backgroundImage: "none", backgroundColor: "rgba(0, 0, 0, 0)", borderTopWidth: "0px", borderRightWidth: "0px",
      borderBottomWidth: "0px", borderLeftWidth: "0px", borderTopColor: "rgb(0, 0, 0)", borderRightColor: "rgb(0, 0, 0)",
      borderBottomColor: "rgb(0, 0, 0)", borderLeftColor: "rgb(0, 0, 0)" }, (el.k && el.k.cs) || {});
  };
  const doc = {
    documentElement: root, body, scrollingElement: se, readyState: "complete",
    getElementById: (id) => (id === "qa" ? qa : null),
    addEventListener: (t, f) => { (docListeners[t] = docListeners[t] || []).push(f); },
    createElement: () => ({ style: {}, remove() {} }),
    createRange: () => { let n = null; return { selectNodeContents: (x) => { n = x; }, getBoundingClientRect: () => n.getBoundingClientRect() }; },
    createTreeWalker: (rootNode) => ({ currentNode: rootNode, previousNode() {
      const n = this.currentNode;
      if (n === rootNode) return null;
      let s = n.previousSibling;
      if (s) { while (s.lastChild) s = s.lastChild; this.currentNode = s; return s; }
      this.currentNode = n.parentNode; return n.parentNode;
    } }),
  };
  class MO { constructor(f) { this.f = f; mos.push(this); } observe(el) { this.el = el; } }
  class RO { constructor(f) { this.f = f; ros.push(this); } observe() {} }
  const win = { document: doc, navigator: { platform: "Linux x86_64", userAgent: "Linux" }, NodeFilter: { SHOW_TEXT: 4, SHOW_ELEMENT: 1 },
    get scrollY() { return M.scrollTop; }, get innerWidth() { return M.W; }, get innerHeight() { return M.H; },
    getComputedStyle: style, matchMedia: () => ({ matches: M.reduce, addEventListener() {} }),
    addEventListener: (t, f) => { (listeners[t] = listeners[t] || []).push(f); },
    MutationObserver: MO, ResizeObserver: RO, onShownHook: [], onUpdateHook: [], LUMEN: { motion: 1 },
    setTimeout, clearTimeout, Math, JSON, Set, Array, Object, String, Number, parseFloat, isNaN, Promise, console };
  win.window = win;
  vm.createContext(win);
  vm.runInContext(SRC, win);
  const api = {
    M, classes, anims, fits, win,
    cls: () => [...classes].filter((c) => /rfit|rnoroom|sb-none/.test(c)).sort().join(","),
    overflow: () => Math.max(0, se.scrollHeight - se.clientHeight),
    // Anki's _updateQA: both hook lists emptied and given Anki's own, the card swapped in, then the hooks run
    show(kids) {
      win.onUpdateHook.length = 0; win.onUpdateHook.push(() => {});
      win.onShownHook.length = 0; win.onShownHook.push(() => {});
      setKids(kids); link(qa);
      mos.filter((o) => o.el === qa).forEach((o) => o.f([{ type: "childList" }]));
      win.onShownHook.forEach((f) => f());
    },
    resize(w, h) {
      const wc = w !== M.W; M.W = w; M.H = h;
      (listeners.resize || []).forEach((f) => f());
      if (wc) ros.forEach((o) => o.f([]));   // (a new width changes the card's own box: the observer sees it)
    },
  };
  return api;
}

const TEXT = (y, h = 20) => ({ text: "words", y, h });

// 1. the per-card hook: Anki empties onShownHook before every card, yet each card is fitted
{
  const p = page({ C: 600 - 0, kids: [TEXT(0)] });
  p.show([TEXT(0)]);
  check("front (text at the top only): no room under it", p.cls() === "lumen-rnoroom,lumen-sb-none", p.cls());
  p.show([TEXT(0), { tag: "DIV", y: 560, h: 20, kids: [TEXT(560)] }]);
  check("back (a footer down in the capsule's strip): the room comes back, so it can scroll out", p.cls() === "", p.cls());
  check("...and it can scroll by the room", p.overflow() === 48, p.overflow());
  check("the hook is added once per card, after Anki's", p.win.onShownHook.length === 2, p.win.onShownHook.length);
}
// 2. a template whose body is the scroller: the window never overflows, the body does
{
  const p = page({ C: 3000, rootOverflow: "hidden", bodyOverflow: "auto", bodySH: 3000, kids: [TEXT(0), TEXT(2980)] });
  p.show([TEXT(0), TEXT(2980)]);
  check("body scroller: its scrollbar is kept (no lumen-sb-none)", !p.classes.has("lumen-sb-none"), p.cls());
  const q = page({ C: 300, rootOverflow: "hidden", bodyOverflow: "auto", bodySH: 300, kids: [TEXT(0)] });
  q.show([TEXT(0)]);
  check("body scroller with nothing to scroll: no bar", q.classes.has("lumen-sb-none"), q.cls());
}
// 3. the template's own bottom padding (90px) is more than the capsule's room: keep the room (less to scroll)
{
  const p = page({ H: 700, C: 640, tplPad: 90, kids: [TEXT(0)] });
  p.show([TEXT(0)]);
  check("template padding over 48px: no lumen-rnoroom", !p.classes.has("lumen-rnoroom"), p.cls());
  check("...so a card that fitted still fits", p.overflow() === 0, p.overflow());
  const q = page({ H: 700, C: 640, tplPad: 10, kids: [TEXT(0)] });
  q.show([TEXT(0)]);
  check("template padding under 48px: the room goes", q.classes.has("lumen-rnoroom") && q.overflow() === 0, [q.cls(), q.overflow()]);
}
// 4. ink the text walk can't see: words the stylesheet writes, an audio player, a background picture, a small rule
for (const [name, k] of [
  ["::after text", { tag: "DIV", y: 560, h: 22, after: '"Source: First Aid p.112"' }],
  ["an audio player", { tag: "AUDIO", y: 560, h: 30 }],
  ["a control in a shadow tree", { tag: "ANKI-PLAYER", y: 560, h: 30, shadow: true }],
  ["a background picture", { tag: "DIV", y: 540, h: 50, cs: { backgroundImage: 'url("x.png")' } }],
  ["a small filled bar", { tag: "DIV", y: 570, h: 8, cs: { backgroundColor: "rgb(200, 0, 0)" } }],
]) {
  const p = page({ H: 620, C: 600, kids: [TEXT(0), k] });
  p.show([TEXT(0), k]);
  check(`${name} in the capsule's strip keeps the room`, !p.classes.has("lumen-rnoroom"), p.cls());
}
for (const [name, k] of [
  ["a tall frame's border", { tag: "DIV", y: 0, h: 600, cs: { borderBottomWidth: "1px" }, kids: [TEXT(0)] }],
  ["an empty decoration", { tag: "DIV", y: 560, h: 20, after: '""' }],
]) {
  const p = page({ H: 620, C: 600, kids: [k] });
  p.show([k]);
  check(`${name} alone doesn't keep the room`, p.classes.has("lumen-rnoroom"), p.cls());
}
// 5. a resize fits once: a new width through the card's ResizeObserver, a new height through resize
{
  const p = page({ C: 300, kids: [TEXT(0)] });
  p.show([TEXT(0)]);
  p.fits.length = 0;
  p.resize(700, 600);
  check("a new width: one fit", p.fits.length === 1, p.fits);
  p.fits.length = 0;
  p.resize(700, 500);
  check("a new height: one fit", p.fits.length === 1, p.fits);
}
// 6. a card that fits without its glass margins at 1100 but scrolls narrower glides to its new place (no jump),
// the same way back, and a new card doesn't glide
{
  const C = (w) => (w >= 1000 ? 590 : 700);   // wraps onto more lines below 1000 wide
  const p = page({ W: 1100, H: 600, C, cls: ["lumen-bgimg"], kids: [TEXT(0)] });
  p.show([TEXT(0)]);
  check("fits at 1100 with its margins and most of its padding given up", p.cls() === "lumen-rfit,lumen-rfit2,lumen-rnoroom,lumen-sb-none", p.cls());
  const n0 = p.anims.length;
  p.resize(900, 600);
  check("narrower: scrolls, margins and padding back", p.cls() === "lumen-rnoroom", p.cls());
  const g = p.anims.slice(n0).find((a) => a.kf[0].offset === 0);
  const x0 = g && parseFloat(/translateY\((-?[\d.]+)px\)/.exec(g.kf[0].transform)[1]);
  check("it glides from where it was on screen (22 + 1 + 26 - 5px higher)", g && Math.abs(x0 + 44) < 0.6, x0);
  check("...to its place, with no overshoot", g && g.kf[g.kf.length - 1].transform === "translateY(0px)"
    && g.kf.every((k) => parseFloat(/translateY\((-?[\d.]+)px\)/.exec(k.transform)[1]) <= 0.01), g && g.kf.map((k) => k.transform));
  const n1 = p.anims.length;
  if (g) g.currentTime = 5000;   // (it has settled)
  p.resize(1100, 600);
  const g2 = p.anims.slice(n1).find((a) => a.kf[0].offset === 0);
  check("wider again: back the same way", g2 && g.cancelled && parseFloat(/translateY\((-?[\d.]+)px\)/.exec(g2.kf[0].transform)[1]) > 40, g2 && g2.kf[0]);
  const n2 = p.anims.length;
  p.show([TEXT(0)]);
  check("a new card doesn't glide (it slides in as it's shown)", !p.anims.slice(n2).some((a) => a.kf[0].offset === 0));
  const n3 = p.anims.length;
  p.resize(1080, 600);
  check("a new size that moves nothing: no glide", p.anims.length === n3, p.anims.length - n3);
  const r = page({ W: 1100, H: 600, C, cls: ["lumen-bgimg"], reduce: true, kids: [TEXT(0)] });
  r.show([TEXT(0)]);
  r.resize(900, 600);
  check("Reduce motion: in place at once", r.anims.length === 0 && r.cls() === "lumen-rnoroom", [r.anims.length, r.cls()]);
}

console.log(JSON.stringify({ ok: fails.length === 0, fails }));
process.exit(fails.length ? 1 : 0);
