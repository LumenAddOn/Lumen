/* Lumen "Show what you pressed": the review screen's bottom bar tells presslight.py where its buttons are.
   When you answer (a key, a remote, the phone or a click), a small bubble in the button's colour pops up out of
   that button and fades away. Python draws it (it has to rise above this bar, and this page is only as tall as
   the bar), but Anki replaces these buttons the instant a card is answered, so their rects have to be known
   before the press: this page sends them, with each button's label and colour, whenever they change
   ("lumen:presslight:bar:{json}"), and only then: at most every 50 ms while something keeps moving them
   (Explain sliding the bar aside), and without reading the colours again for a move. Nothing runs per press here, and nothing at all while the
   setting is off (Python doesn't load this script then, and lumenPressBar(false) stops it). */
(function (root) {
  "use strict";
  // each button's own colour: the variables lumen.css paints the answer buttons with
  const VARS = { 1: "--l-again", 2: "--l-hard", 3: "--l-good", 4: "--l-easy", ans: "--l-accent" };
  // without Lumen's look (restyle_ui off): the same colours, from Lumen's light and dark palettes
  const FALLBACK = {
    light: { 1: "#e5484d", 2: "#c27c0e", 3: "#2f9e44", 4: "#0a84ff", ans: "#0a84ff" },
    dark: { 1: "#ff6369", 2: "#f0b429", 3: "#4cc26b", 4: "#5aa9ff", ans: "#4c9dff" },
  };
  const MSG = "lumen:presslight:bar:";
  const BTNS = "button[data-ease], #ansbut";
  const SETTLE_MS = 320;   // a second look once the bar's entrance transitions have settled
  // while something keeps moving the buttons (Explain sliding the bar aside, Anki animating the bar's height), a
  // message this often at most (every third frame): a press then still starts close to its button, without one
  // message a frame. The colours are only read again when the theme may have changed, not for a move.
  const GAP_MS = 50;

  function norm(k) {
    const s = String(k);
    return s === "ans" || /^[1-4]$/.test(s) ? s : "";
  }
  function clean(s, n) {
    return String(s == null ? "" : s).replace(/\s+/g, " ").trim().slice(0, n || 40);
  }
  function cls(el, c) {
    return !!(el && el.classList && el.classList.contains(c));
  }
  // A button's label, and only that. Anki's answer buttons are "Good<span class=nobold>3d</span>" and Show answer
  // is "Show Answer<span class=stattxt>(counts)</span>": the interval and the counts are left out.
  const SKIP = ["nobold", "stattxt"];
  function parts(btn) {
    let label = "";
    const walk = (node) => {
      const kids = node && node.childNodes ? node.childNodes : [];
      for (let i = 0; i < kids.length; i++) {
        const n = kids[i];
        if (n.nodeType === 3) label += " " + n.nodeValue;
        else if (n.nodeType === 1) {
          if (SKIP.some((c) => cls(n, c)) || n.tagName === "BR" || n.tagName === "STYLE" || n.tagName === "SCRIPT") continue;
          walk(n);
        }
      }
    };
    walk(btn);
    return { label: clean(label) };
  }
  function dark(doc) {
    const h = doc.documentElement, b = doc.body;
    return cls(h, "night-mode") || cls(b, "nightMode") || cls(b, "night_mode");
  }
  const r1 = (x) => Math.round(x * 10) / 10;
  // Everything Python needs, as one plain object. win: the window (innerWidth, matchMedia, getComputedStyle).
  // probe(cssVar) -> the variable's colour as the browser resolves it ("rgb(...)"), or "" when it isn't set.
  function snapshot(doc, win, probe) {
    const d = dark(doc);
    const pal = {};
    for (const k of Object.keys(VARS)) pal[k] = (probe && probe(VARS[k])) || FALLBACK[d ? "dark" : "light"][k];
    const btn = {};
    const box = doc.getElementById("middle") || doc;
    const bs = box.querySelectorAll ? box.querySelectorAll(BTNS) : [];
    for (let i = 0; i < bs.length; i++) {
      const b = bs[i];
      const k = b.id === "ansbut" ? "ans" : norm(b.dataset && b.dataset.ease);
      if (!k || btn[k]) continue;
      const r = b.getBoundingClientRect();
      let shown = r.width > 0 && r.height > 0;
      try {
        const cs = win.getComputedStyle(b);
        if (cs && (cs.visibility === "hidden" || cs.display === "none" || +cs.opacity === 0)) shown = false;
      } catch (e) { /* as measured */ }
      btn[k] = Object.assign({ x: r1(r.left), y: r1(r.top), w: shown ? r1(r.width) : 0, h: shown ? r1(r.height) : 0 }, parts(b));
    }
    let reduce = false;
    try { reduce = !!(win.matchMedia && win.matchMedia("(prefers-reduced-motion: reduce)").matches); } catch (e) { /* no */ }
    return { vw: win.innerWidth, vh: win.innerHeight, dark: d, reduce, pal, btn };
  }

  const api = { VARS, FALLBACK, MSG, norm, clean, parts, snapshot };
  if (typeof module === "object" && module && module.exports) module.exports = api;   // tests (node)
  if (typeof document === "undefined" || !root || root.lumenPressBar) return;

  let on = false, last = "", raf = 0, later = 0, gap = 0, sentAt = -1e9, span = null, pals = null;
  const watchers = [];
  // a CSS variable's colour, resolved by the browser (a variable, a hex or a color-mix all come back as rgb)
  function probe(v) {
    if (pals && v in pals) return pals[v];
    if (!pals) pals = {};
    return (pals[v] = read(v));
  }
  function read(v) {
    const raw = getComputedStyle(document.documentElement).getPropertyValue(v).trim();
    if (!raw || !document.body) return "";
    if (!span || !span.isConnected) {
      span = document.createElement("span");
      span.setAttribute("aria-hidden", "true");
      // (no transition: with Reduce motion lumen.css gives every element a 1 ms one, and the colour read back
      // straight after setting it would still be the previous variable's)
      span.style.cssText = "position:absolute;width:0;height:0;overflow:hidden;visibility:hidden;pointer-events:none;transition:none!important;";
      document.body.appendChild(span);
    }
    span.style.color = "";
    span.style.color = "var(" + v + ")";
    return getComputedStyle(span).color || raw;
  }
  function send() {
    raf = 0;
    if (!on || typeof root.pycmd !== "function") return;
    let s = "";
    try { s = JSON.stringify(snapshot(document, root, probe)); } catch (e) { return; }
    if (s === last) return;   // only when something changed
    last = s;
    sentAt = now();
    root.pycmd(MSG + s);
  }
  function now() {
    return root.performance && root.performance.now ? root.performance.now() : Date.now();
  }
  function kick() {
    if (!raf) raf = root.requestAnimationFrame ? root.requestAnimationFrame(send) : setTimeout(send, 16);
  }
  function soon() {
    if (!on) return;
    clearTimeout(later);
    later = setTimeout(send, SETTLE_MS);
    if (raf || gap) return;
    const wait = sentAt + GAP_MS - now();
    if (wait > 0) gap = setTimeout(() => { gap = 0; kick(); }, wait);
    else kick();
  }
  // anything that may restyle the buttons (Lumen's theme, a picture, night mode, a stylesheet): colours read again
  function themed() {
    pals = null;
    soon();
  }
  function watch(target, opts, fn) {
    if (!target || typeof MutationObserver !== "function") return;
    const o = new MutationObserver(fn || soon);
    o.observe(target, opts);
    watchers.push(o);
  }
  function start() {
    pals = null;
    if (on) { soon(); return; }
    on = true;
    // the buttons Anki puts in (showQuestion / showAnswer) and anything that restyles them (theme, night mode)
    watch(document.getElementById("middle") || document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ["class", "style", "hidden"] });
    watch(document.documentElement, { attributes: true, attributeFilter: ["class", "style", "data-lumen-theme"] }, themed);
    watch(document.body, { attributes: true, attributeFilter: ["class", "style"] }, themed);
    watch(document.head, { childList: true }, themed);
    if (typeof ResizeObserver === "function") {   // the window, Explain narrowing the bar, the zoom
      const ro = new ResizeObserver(soon);
      ro.observe(document.documentElement);
      const mid = document.getElementById("middle");
      if (mid) ro.observe(mid);
      watchers.push(ro);
    }
    try {
      const mq = matchMedia("(prefers-reduced-motion: reduce)");
      const fn = () => themed();
      if (mq.addEventListener) mq.addEventListener("change", fn); else if (mq.addListener) mq.addListener(fn);
      watchers.push({ disconnect() { if (mq.removeEventListener) mq.removeEventListener("change", fn); else if (mq.removeListener) mq.removeListener(fn); } });
    } catch (e) { /* no media queries */ }
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(soon, () => {});
    soon();
  }
  function stop() {
    on = false;
    last = "";
    sentAt = -1e9;
    while (watchers.length) { try { watchers.pop().disconnect(); } catch (e) { /* gone */ } }
    clearTimeout(later);
    clearTimeout(gap);
    gap = 0;
    if (raf && root.cancelAnimationFrame) root.cancelAnimationFrame(raf);
    raf = 0;
    if (span) { span.remove(); span = null; }
  }
  root.lumenPressBar = function (v) {
    if (v) start(); else stop();
    return on;
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})(typeof window !== "undefined" ? window : null);
