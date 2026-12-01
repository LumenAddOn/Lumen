/* Lumen: shared runtime for every reskinned Anki webview. */
(function () {
  const root = document.documentElement;
  // macOS: the system's overlay scrollbars (they show only while you scroll). lumen.css styles the page's scrollbar
  // on Windows and Linux only: any ::-webkit-scrollbar style turns a Mac's overlay scrollbar into a fixed bar.
  const mac = /Mac/.test(navigator.platform || navigator.userAgent);
  if (mac) root.classList.add("lumen-mac");
  // ...unless the Mac shows scroll bars all the time (System Settings > Appearance > Show scroll bars: Always, or
  // a mouse plugged in). Then Chromium draws a classic, opaque bar (black in a dark theme), so the page gets
  // Lumen's thin themed one after all (lumen.css: lumen-sb-legacy). An overlay scrollbar takes no room: a
  // scrolling box measures as wide inside as out. Checked again on resize and focus, as the setting can change.
  const probeBars = () => {
    const host = document.body || root;
    if (!mac || !host) return;
    const p = document.createElement("div");
    p.style.cssText = "position:absolute;top:-500px;left:0;width:80px;height:80px;overflow:scroll;visibility:hidden;pointer-events:none";
    host.appendChild(p);
    const legacy = p.offsetWidth - p.clientWidth > 0;
    p.remove();
    root.classList.toggle("lumen-sb-legacy", legacy);
  };

  // Nothing scrolls by Lumen's own room. A page only scrolls when what's on it is taller than the window, not
  // because of the space Lumen puts around it. (It did: a scrollbar showed beside the Explain bubble on a short
  // card, by the glass card's margins or the status capsule's room, or on the home screen by a pixel.)
  const se = () => document.scrollingElement || root;
  // (a card template can make the body the scroller instead: html { height: 100%; overflow: hidden } with
  // body { height: 100%; overflow-y: auto }. The window never scrolls then, so the body's own overflow counts.)
  const bodyScrolls = (b) => b && b !== se() && b.scrollHeight > b.clientHeight
    && /^(auto|scroll|overlay)$/.test(getComputedStyle(b).overflowY) && getComputedStyle(root).overflowY !== "visible";
  const overflow = () => {
    const s = se(), b = document.body;
    return Math.max(0, s.scrollHeight - s.clientHeight, bodyScrolls(b) ? b.scrollHeight - b.clientHeight : 0);
  };
  const over = () => overflow() > 0;
  // Keeps the reader where they were while the layout is tried both ways (a shorter try would clamp the scroll).
  // A page with nothing to scroll shows no scrollbar either, not even an empty track when the card's template asks
  // for one always (html { overflow: scroll }, as some shared decks do): lumen-sb-none, decided at the full width.
  const keepScroll = (fn) => {
    const s = se(), b = document.body, y = s.scrollTop, by = b && b !== s ? b.scrollTop : 0;
    try { root.classList.add("lumen-sb-none"); fn(); if (over()) root.classList.remove("lumen-sb-none"); }
    finally {
      if (s.scrollTop !== y) s.scrollTop = y;
      if (b && b !== s && b.scrollTop !== by) b.scrollTop = by;
    }
  };

  // Full pages fill the window, the body's margins included (lumen.css: lumen-fit). The body's bottom padding
  // and margin are breathing room under the last item: they go (lumen-ptight) when they alone make it scroll.
  const setMv = (b) => {
    const cs = getComputedStyle(b), mv = (parseFloat(cs.marginTop) || 0) + (parseFloat(cs.marginBottom) || 0);
    root.style.setProperty("--l-body-mv", mv + "px");
  };
  let fitting = false;
  const fitBody = () => {
    const b = document.body;
    if (fitting || !b || !root.classList.contains("lumen-page")) return;
    fitting = true;
    try {
      keepScroll(() => {
        root.classList.remove("lumen-ptight");
        setMv(b);
        root.classList.add("lumen-fit");
        if (!over()) return;
        root.classList.add("lumen-ptight"); setMv(b);
        if (!over()) return;
        root.classList.remove("lumen-ptight"); setMv(b);
      });
    } finally { fitting = false; }
  };

  // The review screen: Lumen adds room for the status capsule under the card (progress.css) and, on a picture,
  // the glass card's margins, padding and border. On a card template that fills the window by itself
  // (html, body { height: 100% }, a min-height: 100vh wrapper) or one that just fits, that made a short card
  // scroll. The capsule's room stays only while text or a picture reaches the strip it covers at the bottom
  // of the window (a long card always does), and the glass card gives up its margins, then its padding, only
  // when that alone keeps the card from scrolling. A card taller than the window is left exactly as it was.
  const ROOM = 48;   // the capsule's strip: 12px from the bottom, 30px tall, a little air (progress.css)
  const INK = new Set(["IMG", "SVG", "svg", "VIDEO", "AUDIO", "CANVAS", "IFRAME", "OBJECT", "EMBED", "INPUT", "TEXTAREA", "SELECT", "BUTTON",
    "PROGRESS", "METER", "HR", "MATH", "math", "MJX-CONTAINER"]);
  const NOTHING = /^(none|normal|""|'')?$/;
  const clear = (c) => !c || c === "transparent" || /^rgba\(.*,\s*0\)$/.test(c);
  // Does this box (h tall) draw something of its own to see? A control, or one drawn in a shadow tree (an audio
  // player, a custom element), a picture as its background, words the stylesheet writes (::before, ::after
  // { content: "Source: ..." }); and, for a small box (a rule, a chip, a coloured bar), a fill or a border. (A
  // tall box's fill or border is the frame of a template that fills the window: covering its edge hides nothing.)
  function paints(n, h) {
    if (INK.has(n.tagName) || n.shadowRoot) return true;
    const cs = getComputedStyle(n);
    if (/url\(/.test(cs.backgroundImage || "")) return true;
    if (!NOTHING.test(getComputedStyle(n, "::before").content || "") || !NOTHING.test(getComputedStyle(n, "::after").content || "")) return true;
    if (h > ROOM * 2) return false;
    const bw = ["Top", "Right", "Bottom", "Left"].some((k) => parseFloat(cs["border" + k + "Width"]) > 0 && !clear(cs["border" + k + "Color"]));
    return bw || !clear(cs.backgroundColor);
  }
  // Is there anything to see in the card below y (in page coordinates)? Walks backwards from the end of the
  // card, where a long card's last lines are, so the usual answer comes after a node or two.
  function inkBelow(qa, y) {
    const r = qa.getBoundingClientRect();
    if (r.bottom + scrollY <= y && qa.scrollHeight <= qa.clientHeight + 1) return false;   // the whole card is above it
    const rng = document.createRange(), w = document.createTreeWalker(qa, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    let n = qa, seen = 0;
    while (n.lastChild) n = n.lastChild;   // the card's very last node
    while (n && n !== qa) {
      if (++seen > 4000) return true;   // a huge card: keep the room
      let b = 0;
      if (n.nodeType === 3) {
        if (/\S/.test(n.nodeValue)) { rng.selectNodeContents(n); const q = rng.getBoundingClientRect(); if (q.height) b = q.bottom; }
      } else { const q = n.getBoundingClientRect(); if (q.height && q.bottom + scrollY > y && paints(n, q.height)) b = q.bottom; }
      if (b && b + scrollY > y) return true;
      // the node before it (a previous sibling's last descendant, else the parent)
      w.currentNode = n;
      n = w.previousNode();
    }
    return false;
  }
  // When a new size of the same card (a narrower window, Explain making room) moves it, because its glass margins
  // come back or go, it glides to its new place on a critically damped spring instead of jumping there, from
  // wherever it is on screen and at its speed (a turn mid-slide carries on smoothly). Reduce motion: at once.
  const GLIDE_W = 2 * Math.PI / 0.4;
  let glide = null;   // { anim, w, A, B, v0 }: x(t) = (A + B t) e^(-w t)
  const glideNow = () => {
    if (!glide) return { x: 0, v: 0 };
    const t = Math.max(0, (glide.anim.currentTime || 0) / 1000), e = Math.exp(-glide.w * t);
    return { x: (glide.A + glide.B * t) * e, v: (glide.v0 - glide.w * glide.B * t) * e };
  };
  const stopGlide = () => { if (glide) { const a = glide.anim; glide = null; a.cancel(); } };
  // does a box hold the note type's own fixed parts (a tag bar at the window's edge)? A transform on it would
  // make it their frame: they'd jump onto it while it moves. Every element counts (AnKing's bar comes after the
  // whole card, past any cap on a long one); fixed (fixedIn's list, for many boxes at once) skips the looking.
  const fixedIn = (el) => {
    const all = el.getElementsByTagName ? el.getElementsByTagName("*") : [], out = [];
    for (let i = 0; i < all.length; i++) if (getComputedStyle(all[i]).position === "fixed") out.push(all[i]);
    return out;
  };
  const holdsFixed = (el, fixed) => {
    if (fixed) return fixed.some((f) => f !== el && el.contains(f));
    const all = el.getElementsByTagName ? el.getElementsByTagName("*") : [];
    for (let i = 0; i < all.length; i++) if (getComputedStyle(all[i]).position === "fixed") return true;
    return false;
  };
  function startGlide(qa, x0, v0) {
    stopGlide();
    if (Math.abs(x0) < 0.5 && Math.abs(v0) < 2) return;   // (already there)
    const w = GLIDE_W / ((window.LUMEN && window.LUMEN.motion) || 1), A = x0, B = v0 + w * x0;
    const at = (t) => (A + B * t) * Math.exp(-w * t);
    let T = 1 / 60;
    while (T < 1.5 && (Math.abs(at(T)) > 0.25 || Math.abs((v0 - w * B * T) * Math.exp(-w * T)) > 6)) T += 1 / 60;
    const n = Math.max(2, Math.round(T * 30)), kf = [];
    for (let i = 0; i <= n; i++) kf.push({ offset: i / n, transform: `translateY(${i === n ? 0 : at(T * i / n).toFixed(2)}px)` });
    const anim = qa.animate(kf, { duration: T * 1000, easing: "linear" });
    glide = { anim, w, A, B, v0 };
    anim.onfinish = () => { if (glide && glide.anim === anim) glide = null; };
  }
  // where the card's first line starts on screen (inside its border and padding)
  const qaTop = (qa) => {
    const cs = getComputedStyle(qa);
    return qa.getBoundingClientRect().top + (parseFloat(cs.borderTopWidth) || 0) + (parseFloat(cs.paddingTop) || 0);
  };
  let fittingCard = false, fitW = -1, fitH = -1;
  function fitCard(soft) {
    const qa = document.getElementById("qa");
    if (fittingCard || !qa || !root.classList.contains("lumen-reviewer")) return;
    fittingCard = true;
    const cl = root.classList;
    const resized = soft === true && (innerWidth !== fitW || innerHeight !== fitH);
    fitW = innerWidth; fitH = innerHeight;
    const g = glide;
    if (g) g.anim.effect.target = null;   // (measured where it is, not where the glide shows it)
    try {
      const top0 = resized ? qaTop(qa) : 0;
      keepScroll(() => {
        cl.remove("lumen-rfit", "lumen-rfit2", "lumen-rnoroom");
        root.style.removeProperty("--l-qa-pad");
        if (cl.contains("lumen-rbot")) {
          // (without the capsule's room the body's bottom padding is the template's own again, which can be more)
          const o = overflow();
          cl.add("lumen-rnoroom");
          if (overflow() > o || inkBelow(qa, se().clientHeight - ROOM)) cl.remove("lumen-rnoroom");
        }
        if (!over() || !cl.contains("lumen-bgimg")) return;
        cl.add("lumen-rfit"); if (!over()) return;
        // only as much of the padding as it takes (the card keeps the rest), then all of it
        const o = overflow();
        root.style.setProperty("--l-qa-pad", Math.max(0, 26 - Math.ceil(Math.max(0, o - 2) / 2)) + "px");
        cl.add("lumen-rfit2"); if (!over()) return;
        root.style.setProperty("--l-qa-pad", "0px"); if (!over()) return;
        cl.remove("lumen-rfit", "lumen-rfit2");
        root.style.removeProperty("--l-qa-pad");
      });
      const d = resized ? top0 - qaTop(qa) : 0;
      if (g && glide === g) g.anim.effect.target = qa;
      // (not a card holding its note type's own fixed parts: its translate would carry them along)
      if (Math.abs(d) >= 0.5 && Math.abs(d) <= 200 && !reduce() && !holdsFixed(qa)) { const now = glideNow(); startGlide(qa, now.x + d, now.v); }
    } finally {
      fittingCard = false;
      if (g && glide === g && !g.anim.effect.target) g.anim.effect.target = qa;
    }
  }
  window.lumenFitCard = fitCard;   // progress.js: the capsule came or went
  let watched = null;
  // (soft: a new size of the same card, which glides; a new card is fitted before it's shown, below)
  // (not while Explain's bubble slides: its single new width is fitted by the slide itself, below, once)
  const ro = window.ResizeObserver ? new ResizeObserver(() => { if (!sliding()) { fitBody(); fitCard(true); } }) : null;
  // A fit that brings the scrollbar back narrows what it watches, so the browser notes a second round for the next
  // frame (it settles there) and reports that as an error in Anki's console. Only that note is kept quiet.
  addEventListener("error", (e) => { if (/^ResizeObserver loop/.test(e.message || "")) { e.preventDefault(); e.stopImmediatePropagation(); } }, true);
  const watch = () => {
    // The card's own size (content box: Lumen's margins and padding don't change it, so trying them doesn't
    // call this again) catches pictures and maths that load late and a narrower window; a page's sections
    // the same for the home screen and a deck's study page.
    if (!ro || !document.body) return;
    const qa = document.getElementById("qa");
    const els = qa ? [qa] : Array.from(document.body.children).filter((e) => !/^(SCRIPT|STYLE)$/.test(e.tagName));
    els.forEach((e) => { if (!watched || !watched.has(e)) ro.observe(e); });
    watched = new Set(els);
  };
  let fitHt = innerHeight;
  // (the page's first fit decides its scrollbar: none until then, lumen-sb-wait from theme.py's first frame)
  const fitAll = () => { try { fitHt = innerHeight; probeBars(); fitBody(); fitCard(); watch(); } finally { root.classList.remove("lumen-sb-wait"); } };
  if (document.body) fitAll(); else document.addEventListener("DOMContentLoaded", fitAll);
  addEventListener("load", fitAll);
  // A new width changes the card's (or the page's sections') own width, which the ResizeObserver above catches.
  // Only a new height needs a fit from here.
  addEventListener("resize", () => {
    if (innerHeight === fitHt || sliding()) return;
    fitHt = innerHeight; probeBars(); fitBody(); fitCard(true);
  });
  addEventListener("focus", probeBars);
  function reduce() { return matchMedia("(prefers-reduced-motion: reduce)").matches; }

  /* ---------------- Explain's slide (sidebar.py) ---------------------------- */
  // Explain's bubble slides in over the page, and the card area gives up its room once, when the bubble has
  // arrived (and takes it back once, as it starts on its way out), never on every frame: a new width every frame
  // meant a new layout and new surfaces in all three views every frame. What the new width moves glides instead,
  // on the bubble's own spring: each block of the page (the card, a bar's groups of buttons) moves with a
  // translate, which the compositor does alone, to where the narrower page will put it, so when the width does
  // change it is already there; on the way out it stays where it was when the width comes back, then glides
  // home. A turn mid-way carries on from where everything is on screen, at its speed. A block that only gets
  // narrower or wider (text that wraps again) keeps its left edge: it never glides out past the page's edge.
  const SL = { units: null, nat: null, w: 2 * Math.PI / 0.35, to: 1, room: 0, expect: false, raf: 0, safety: 0, dw: innerWidth, lw: innerWidth };
  // Your decks, a deck's page and the card (pages whose layout follows their width): the width itself narrows with the
  // bubble, frame by frame, so everything takes its new place and size as it goes, the way a window resizes, and the
  // single new width of the view at the end changes nothing. (Moving the blocks can't do it there: they change size
  // at the new width, and a card's words wrap again, so the picture held over the window while it comes in then
  // dissolved into a layout that wasn't the same.)
  const WU = { x: 0, T: 0, A: 0, B: 0, v0: 0, t0: null };
  const liveW = () => /\blumen-(decks|reviewer|overview)\b/.test(root.className) && !root.classList.contains("lumen-intro-hold");
  function applyW() {
    // (the room beside a scrollbar: the window's width less the bar, which stays at the window's edge while it slides)
    if (WU.x < -0.5) root.style.setProperty("width", Math.max(200, (root.clientWidth || innerWidth) + WU.x).toFixed(1) + "px", "important");
    else root.style.removeProperty("width");
  }
  const raf = (f) => (window.requestAnimationFrame ? requestAnimationFrame(f) : setTimeout(f, 16));
  const caf = (h) => (window.cancelAnimationFrame ? cancelAnimationFrame(h) : clearTimeout(h));
  function sliding() { return root.classList.contains("lumen-sliding"); }
  const SKIP = /^(SCRIPT|STYLE|TEMPLATE|LINK|META|NOSCRIPT|BR|WBR)$/;
  const SOLID = /^(IMG|svg|SVG|VIDEO|CANVAS|IFRAME|OBJECT|EMBED|INPUT|TEXTAREA|SELECT|BUTTON|PROGRESS|METER)$/;
  const pageW = () => root.clientWidth || innerWidth;
  // placed against the window, not the page (fixed, or absolute with nothing positioned around it)
  const onWindow = (el, cs) => cs.position === "fixed" || (cs.position === "absolute"
    && (!el.offsetParent || ((el.offsetParent === document.body || el.offsetParent === root)
        && getComputedStyle(el.offsetParent).position === "static")));
  const boxPaints = (cs) => !clear(cs.backgroundColor) || (cs.backgroundImage || "none") !== "none" || cs.boxShadow !== "none"
    || ["Top", "Right", "Bottom", "Left"].some((k) => parseFloat(cs["border" + k + "Width"]) > 0 && !clear(cs["border" + k + "Color"]));
  // the blocks that move: down through whatever spans the page (a wrapper, a table, a bar), to what is narrower
  // than it or holds words of its own
  function blocks() {
    const vw = pageW(), out = [], fixed = fixedIn(document.body);
    (function walk(el, depth) {
      for (const c of el.children) {
        if (SKIP.test(c.tagName) || (c.classList && c.classList.contains("lumen-speck"))) continue;
        const cs = getComputedStyle(c);
        if (out.length >= 48 && cs.position !== "fixed") continue;
        if (cs.display === "none") continue;
        if (cs.display === "contents") { if (depth < 8) walk(c, depth + 1); continue; }
        const r = c.getBoundingClientRect();
        if (r.width < 1 || r.height < 1 || cs.visibility === "hidden") continue;
        const win = onWindow(c, cs);
        let words = false;
        for (const n of c.childNodes) if (n.nodeType === 3 && /\S/.test(n.nodeValue)) { words = true; break; }
        // (a table only when it lays out a bar, a row or two: a table of facts moves as one)
        const layout = c.tagName !== "TABLE" || (c.rows && c.rows.length <= 2);
        if (!win && r.width >= vw * 0.95 && depth < 8 && c.children.length && c.children.length <= 24 && !words && layout
            && !SOLID.test(c.tagName)) { walk(c, depth + 1); continue; }
        // (nor one holding the note type's own fixed parts, a tag bar at the window's edge: a translate on it would
        // make it their frame and carry them along, so what's inside it moves instead; one with words of its own, #qa
        // itself on most cards, moves by a relative offset, which doesn't (rel below))
        const rel = !win && c.children.length > 0 && !SOLID.test(c.tagName) && holdsFixed(c, fixed);
        if (rel && !words && depth < 8) { walk(c, depth + 1); continue; }
        if (cs.display === "inline") continue;   // (a translate doesn't move an inline box)
        if (SL.prop === "transform" && cs.transform !== "none") continue;   // (moved by its own transform)
        if (rel && !offsetable(c, cs)) continue;   // (it takes the new width at once, as it did without the slide)
        out.push({ el: c, win, abs: cs.position === "absolute", r, x: 0, T: 0, A: 0, B: 0, v0: 0, t0: null,
          wc: c.style.willChange, rel, pos: c.style.position, left: c.style.left, l0: rel ? parseFloat(cs.left) || 0 : 0 });
      }
    })(document.body, 0);
    // a layer laid over another block (the top bar's glass under its capsule, placed there by its script) moves
    // with that block, however its own placement would change
    out.forEach((u) => {
      if (!u.abs) return;
      let best = 0;
      out.forEach((w) => {
        if (w.abs || w === u) return;
        const ox = Math.min(u.r.right, w.r.right) - Math.max(u.r.left, w.r.left), oy = Math.min(u.r.bottom, w.r.bottom) - Math.max(u.r.top, w.r.top);
        const f = ox > 0 && oy > 0 ? (ox * oy) / Math.max(1, u.r.width * u.r.height) : 0;
        if (f > 0.6 && f > best) { best = f; u.lead = w; }
      });
    });
    // and one placed against the window exactly over a place kept for it in the page (Pip seated in the home
    // screen's header) stays on that place (its seat) wherever the block that holds it is on screen
    out.forEach((u) => {
      if (!u.win || !document.elementsFromPoint) return;
      const r = u.r, same = (q) => Math.abs(q.left - r.left) < 2 && Math.abs(q.top - r.top) < 2
        && Math.abs(q.width - r.width) < 2 && Math.abs(q.height - r.height) < 2;
      for (const e of document.elementsFromPoint(r.left + r.width / 2, r.top + r.height / 2)) {
        if (u.el.contains(e) || !same(e.getBoundingClientRect())) continue;
        const w = out.find((x) => !x.win && !x.abs && x.el.contains(e));
        if (w) { u.lead = w; u.seat = e; u.off = r.left - e.getBoundingClientRect().left; break; }
      }
    });
    return out;
  }
  // Can a box move by a relative offset without changing anything else? Already relative (its offset, as the
  // browser resolves it to a left, is where it goes from: l0), or static with nothing absolute inside that's placed
  // against something outside it (relative, it would become their frame).
  function offsetable(c, cs) {
    if (cs.position === "relative") return true;
    if (cs.position !== "static") return false;
    const all = c.getElementsByTagName("*");
    for (let i = 0; i < all.length; i++) {
      if (getComputedStyle(all[i]).position !== "absolute") continue;
      const op = all[i].offsetParent;
      if (!op || !c.contains(op)) return false;
    }
    return true;
  }
  // (the blocks that move by themselves, and every block, for drawing)
  const leads = () => SL.units.filter((u) => !u.lead);
  function put(u, x) {
    const v = Math.abs(x) < 0.01 ? "" : x.toFixed(2) + "px";
    if (u.rel) u.el.style.left = v ? (u.l0 + x).toFixed(2) + "px" : u.left;
    else if (SL.prop === "translate") u.el.style.translate = v;
    else u.el.style.transform = v ? "translateX(" + v + ")" : "";
  }
  // [left, right] of what you see of a block (its own box where it paints one, else its words and pictures),
  // where the page puts it (without its translate)
  function ink(u) {
    const el = u.el, vw = pageW(), r = el.getBoundingClientRect();
    let L = Infinity, R = -Infinity;
    const add = (a, b) => { if (b - a >= 0.5) { if (a < L) L = a; if (b > R) R = b; } };
    if (u.win || (r.width < vw * 0.95 && boxPaints(getComputedStyle(el)))) add(r.left, r.right);
    else {
      const w = document.createTreeWalker(el, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT), rng = document.createRange();
      const past = () => { for (;;) { const s = w.nextSibling(); if (s) return s; const p = w.parentNode(); if (!p || p === el) return null; } };
      let n = w.nextNode(), seen = 0;
      while (n && seen++ < 400) {
        if (n.nodeType === 3) {
          if (/\S/.test(n.nodeValue)) { rng.selectNodeContents(n); const q = rng.getBoundingClientRect(); add(q.left, q.right); }
          n = w.nextNode(); continue;
        }
        if (SKIP.test(n.tagName) || n.tagName === "HR") { n = past(); continue; }
        const cs = getComputedStyle(n);
        if (cs.display === "none" || cs.visibility === "hidden") { n = past(); continue; }
        const q = n.getBoundingClientRect();
        if (SOLID.test(n.tagName) || (q.width < vw * 0.95 && boxPaints(cs))) { add(q.left, q.right); n = past(); continue; }
        n = w.nextNode();
      }
      if (L > R) add(r.left, r.right);
    }
    return L > R ? [0, 0] : [L - u.x, R - u.x];
  }
  // how far a block's content moves from one layout to another: its centre's move or its left edge's, whichever
  // is less (they differ when it wraps again: then it keeps its left edge)
  const moved = (a, b) => {
    const dl = b[0] - a[0], dc = (b[0] + b[1] - a[0] - a[1]) / 2;
    return dl * dc <= 0 ? 0 : (Math.abs(dc) < Math.abs(dl) ? dc : dl);
  };
  // where everything will be once the page is dW px narrower: laid out at that width for a moment (the page
  // itself narrower, not the window), measured, and put back before anything is drawn. Blocks placed against
  // the window go by where they sit: in the middle, by the right edge, or by the left.
  function predict(dW) {
    const us = leads(), a = us.map(ink), st = root.style, was = st.getPropertyValue("width"), pri = st.getPropertyPriority("width");
    const cw = pageW();
    let b = [];
    st.setProperty("width", Math.max(100, cw + dW) + "px", "important");
    try { b = us.map((u) => (u.win ? null : ink(u))); }
    finally { if (was) st.setProperty("width", was, pri); else st.removeProperty("width"); }
    SL.nat = a;
    return us.map((u, i) => {
      if (!u.win) return moved(a[i], b[i]);
      const c = (a[i][0] + a[i][1]) / 2;
      return Math.abs(c - cw / 2) <= 2 ? dW / 2 : (cw - a[i][1] < a[i][0] ? dW : 0);
    });
  }
  // each block on a critically damped spring (the bubble's: response resp, so w = 2pi / resp), worked out
  // exactly for any time: x(t) = T + (A + B t) e^(-w t)
  const clock = () => performance.now() / 1000;
  function at(u, t) {
    if (u.t0 === null) return [u.x, 0];
    const s = Math.max(0, t - u.t0), e = Math.exp(-SL.w * s);
    return [u.T + (u.A + u.B * s) * e, (u.v0 - SL.w * u.B * s) * e];
  }
  function aim(u, T, t) {   // to T, from where it is now and at its speed
    const [x, v] = at(u, t);
    u.x = x; u.T = T; u.A = x - T; u.v0 = v; u.B = v + SL.w * u.A; u.t0 = t;
  }
  function frame() {
    SL.raf = 0;
    if (!SL.units) return;
    const t = clock();
    // (how often this page has been drawing a frame of the glide: sidebar.py waits longer for what Qt shows of it to
    // catch up where frames come slowly)
    if (SL.lastF) SL.fi = SL.fi ? SL.fi * 0.7 + (t - SL.lastF) * 300 : (t - SL.lastF) * 1000;
    SL.lastF = t;
    // (the first frame at a new width can take long, the page laying itself out at it: the glide waits for it,
    // rather than having moved on unseen and jumping)
    if (SL.land && t - SL.land > 0.05) SL.units.forEach((u) => { if (u.t0 !== null) u.t0 += t - SL.land - 1 / 60; });
    SL.land = 0;
    let busy = false;
    if (WU.t0 !== null) {
      const [x, v] = at(WU, t), rest = Math.abs(x - WU.T) < 0.25 && Math.abs(v) < 6;
      WU.x = rest ? WU.T : x;
      if (!rest) busy = true;
      applyW();
    }
    for (const u of leads()) {
      const [x, v] = at(u, t), rest = Math.abs(x - u.T) < 0.25 && Math.abs(v) < 6;
      u.x = rest ? u.T : x;
      if (!rest) busy = true;
    }
    draw();
    clearTimeout(SL.safety);
    if (!busy) SL.lastF = 0;   // (the next frame after a pause is no measure of how often they come)
    if (busy) SL.raf = raf(frame);
    else if (!SL.expect && leads().every((u) => !u.T) && !WU.T) end();
    // (waiting at the new places for the new width: if it never comes, everything goes home)
    else SL.safety = setTimeout(() => lumenSlide.settle(), 1500);
  }
  // every block where it is now: one that goes with another where that one is, and one on a seat where its seat
  // is on screen (measured: its own script places it too, on a new width or a scroll, from where the seat is)
  const gap = (u) => u.seat.getBoundingClientRect().left + u.off - u.el.getBoundingClientRect().left;
  function draw() {
    SL.units.forEach((u) => { if (u.lead && !u.seat) u.x = u.lead.x; if (!u.seat) put(u, u.x); });
    SL.units.forEach((u) => { if (u.seat && u.seat.isConnected) { u.x += gap(u); put(u, u.x); } });
  }
  const kick = () => { if (!SL.raf) SL.raf = raf(frame); };
  function begin() {
    if (SL.units) return;
    // (a translate, unless the page's own script moves its blocks with one: the top bar's dock)
    SL.prop = root.classList.contains("lumen-dock-on") ? "transform" : "translate";
    SL.units = blocks();
    root.classList.add("lumen-sliding");   // (lumen.css: the browser's own scroll anchoring waits too)
    // (a page that doesn't scroll sideways doesn't for a moment either: a block gliding past the narrower page's edge
    // brought a scrollbar along the bottom, which took 10px off the window's height and lifted a note type's bar)
    const sx = se();
    root.classList.toggle("lumen-slide-nox", !!sx && sx.scrollWidth <= sx.clientWidth);
    SL.place = placeNow();
    // the pages' own scripts that place something on a new width (Pip in its corner or on its seat) do it in
    // their resize handlers, after Lumen's: looked at again once they have, in the same event (added now, so
    // after theirs), and again in the frame's animation callbacks (below)
    if (!SL.late) { SL.late = true; addEventListener("resize", () => { if (SL.units && SL.nat) landed(false, true); }); }
    SL.units.forEach((u) => {
      if (u.rel) { if (getComputedStyle(u.el).position === "static") u.el.style.position = "relative"; return; }   // (no will-change: it too would frame the fixed parts)
      const wc = getComputedStyle(u.el).willChange;
      u.el.style.willChange = (wc && wc !== "auto" && wc.indexOf(SL.prop) < 0 ? wc + ", " : "") + SL.prop;
    });
    // a block that changes size by itself while it glides (the top bar folding a button into More at its new
    // width, a frame later): everything keeps its place on screen through that too
    if (window.ResizeObserver) {
      // (not while a page's own width narrows with the bubble: what's in it takes its place as the width goes, the way
      // a window resizes, and measuring a long card's lines on every frame of that only holds the frames back)
      SL.ro = new ResizeObserver(() => { if (SL.units && SL.nat && !(SL.live && SL.to >= 1)) landed(false, true); });
      leads().forEach((u) => SL.ro.observe(u.el));
    }
  }
  function end() {
    const us = SL.units;
    WU.x = WU.T = 0; WU.t0 = null; applyW();
    SL.units = SL.nat = SL.place = null; SL.expect = SL.live = false;
    if (SL.ro) { SL.ro.disconnect(); SL.ro = null; }
    clearTimeout(SL.safety);
    if (SL.raf) { caf(SL.raf); SL.raf = 0; }
    (us || []).forEach((u) => { put(u, 0); if (u.rel) u.el.style.position = u.pos; else u.el.style.willChange = u.wc || ""; });
    root.classList.remove("lumen-sliding", "lumen-slide-nox");
    // (one on a seat was last placed by its script where the seat was on screen then: it places it again now,
    // as it does on a scroll)
    if ((us || []).some((u) => u.seat && u.seat.isConnected && u.el.isConnected && Math.abs(gap(u)) > 0.5)) {
      dispatchEvent(new Event("scroll"));
    }
    if (!SL.fitted) { fitHt = innerHeight; fitBody(); fitCard(true); }   // (what the slide held back: one fit, at the final width)
  }
  // The reader's place in a long card: the line at the top of what you see, kept there through the single new
  // width (the text wraps again, so what's above it is taller or shorter). The browser's own anchoring can't be
  // left to do it here: the slide's translates and the narrower layout tried for a moment hold it back.
  const scroller = () => { const b = document.body, s = se(); return b && b !== s && bodyScrolls(b) ? b : s; };
  function placeNow() {
    const s = scroller();
    if (!s || !(s.scrollTop > 0) || !document.caretRangeFromPoint) return null;   // (at the top it stays at the top)
    const qa = document.getElementById("qa"), box = (qa || document.body).getBoundingClientRect();
    const top = s === document.body || s === root || s === document.scrollingElement ? 0 : s.getBoundingClientRect().top;
    for (const dy of [14, 40, 80, 140, 220]) {
      for (const fx of [0.5, 0.2, 0.8]) {
        const x = Math.max(box.left + 8, Math.min(box.right - 8, box.left + box.width * fx)), y = Math.max(0, top) + dy;
        const r = document.caretRangeFromPoint(x, y), n = r && r.startContainer;
        if (!n || !document.body.contains(n)) continue;
        const at = { n, o: n.nodeType === 3 ? Math.min(r.startOffset, Math.max(0, n.nodeValue.length - 1)) : 0 };
        const t = placeTop(at);
        if (t !== null) { at.t = t; return at; }
      }
    }
    return null;
  }
  function placeTop(at) {
    if (!at.n.isConnected) return null;
    let q;
    if (at.n.nodeType === 3) {
      const g = document.createRange();
      g.setStart(at.n, at.o); g.setEnd(at.n, Math.min(at.n.nodeValue.length, at.o + 1));
      q = g.getBoundingClientRect();
    } else q = at.n.getBoundingClientRect();
    return q && q.height > 0 ? q.top : null;
  }
  function keepPlace(at = SL.place) {
    if (!at) return;
    const t = placeTop(at), s = scroller();
    if (t === null || !s) return;
    const d = t - at.t;
    if (Math.abs(d) >= 0.5) s.scrollTop += d;
    const t2 = placeTop(at);
    if (t2 !== null) at.t = t2;
  }
  // (a scroll of yours is the new place to keep: at once while it slides, else once a frame, for a new width that
  // comes without a slide, Reduce motion's or a new window size)
  let lastPlace = null, placeAsk = 0;
  addEventListener("scroll", () => {
    if (SL.units) { SL.place = placeNow(); return; }
    if (!placeAsk) placeAsk = raf(() => { placeAsk = 0; lastPlace = SL.units ? null : placeNow(); });
  }, { passive: true, capture: true });
  // When has a page shown its new width? Its own frames can be drawn some time before what Qt shows has them
  // (under load, a few hundred ms): a speck of text drawn only at the new width says, when the browser reports it
  // shown (Element Timing: the time the frame that first had it was presented). Without that, a few frames on.
  const ET = !!(window.PerformanceObserver && PerformanceObserver.supportedEntryTypes
    && PerformanceObserver.supportedEntryTypes.indexOf("element") >= 0);
  let speck = null, speckN = 0;
  if (ET) {
    try {
      new PerformanceObserver((l) => l.getEntries().forEach((e) => {
        const m = /^lumen-w(\d+)-(\d+)$/.exec(e.identifier || "");
        if (m && +m[2] === speckN && +m[1] === innerWidth) { SL.dw = +m[1]; if (speck) { speck.remove(); speck = null; } }
      })).observe({ type: "element", buffered: false });
    } catch (e) { /* (no Element Timing after all: frames, below) */ }
  }
  function markWidth(w0) {
    SL.dw = -1;   // (shown at the new width: sidebar.py asks)
    if (ET && document.body) {
      if (speck) speck.remove();
      speck = document.createElement("span");
      speck.className = "lumen-speck";
      speck.setAttribute("elementtiming", "lumen-w" + w0 + "-" + (++speckN));
      speck.setAttribute("aria-hidden", "true");
      speck.textContent = ".";
      document.body.appendChild(speck);
      const mine = speck;
      setTimeout(() => { if (speck === mine) { speck.remove(); speck = null; } if (innerWidth === w0 && SL.dw < 0) SL.dw = w0; }, 1500);
    } else raf(() => raf(() => raf(() => { if (innerWidth === w0) SL.dw = w0; })));
  }
  // the single new width: laid out and fitted, everything stays where it was on screen, then glides on. Measured
  // at once, and again in the frame's animation callbacks, after the page's other resize handlers: a block that
  // places itself against the window (Pip in its corner) has moved by then, and keeps its place on screen too.
  addEventListener("resize", () => {
    const w0 = innerWidth, wider = w0 > SL.lw;
    if (w0 === SL.lw) return;   // (a new height only: nothing moves sideways)
    if (SL.units && (WU.t0 !== null || (wider && liveW() && SL.to < 1))) {
      // the page's width as it was on screen, now that the view's is new: coming in, on to where it was going (now
      // the view's own width); going out, kept there until released (the bay covers the room until then), or, told
      // too late to wait (the width already back when it heard), home from there at once
      const dw = SL.lw - w0, x = Math.min(0, WU.x + dw);
      const T = SL.to >= 1 ? Math.min(0, WU.T + dw) : held() ? x : 0;
      WU.x = x; WU.t0 = null; aim(WU, T, clock()); applyW();
      if (T !== x) kick();
    }
    SL.lw = w0;
    markWidth(w0);
    if (!SL.units) {
      if (lastPlace) {   // (the browser's own anchoring held off for it, so it isn't moved twice)
        root.classList.add("lumen-keeping");
        keepPlace(lastPlace);
        raf(() => raf(() => root.classList.remove("lumen-keeping")));
      }
      return;
    }
    landed(wider);
    raf(() => { if (SL.units) landed(false, true); });
  }, true);
  const held = () => SL.wait && SL.to < 1;
  function landed(wider, again) {
    // (coming in on a page whose own width narrowed with the bubble, SL.live: what reflowed with it is already laid out
    // at this width, so it is where it was a moment ago; only what's placed against the window moved with the view)
    const us = leads(), t = clock(), fresh = !again && SL.live && SL.to >= 1;
    const before = us.map((u, i) => (!SL.nat || (fresh && !u.win) ? ink(u) : SL.nat[i]));
    if (!again) { fitHt = innerHeight; probeBars(); fitBody(); fitCard(true); }
    keepPlace();   // (the line you were reading stays where it was on screen)
    const after = us.map(ink);
    us.forEach((u, i) => {
      const d = moved(before[i], after[i]);
      // (the same motion, from the new layout; moved again on its way home, by its own script at the new width
      // or a late fit, it keeps its place on screen and goes on home from there, as if it had started there)
      if (!d) return;
      if (!again || u.T || held()) { u.T -= d; u.x -= d; }
      else if (u.t0 === null) { u.x -= d; aim(u, 0, t); }
      else { u.A -= d; u.B -= SL.w * d; u.x = at(u, t)[0]; }
    });
    SL.nat = after;
    SL.units = SL.units.filter((u) => u.el.isConnected && (!u.lead || u.lead.el.isConnected));
    if (again) { draw(); kick(); return; }
    SL.expect = false;
    clearTimeout(SL.safety);
    // (going out, everything waits where it is on screen until the wider pages are on screen, release below: the
    // bubble's bay covers the room given back until then, and nothing glides under it)
    if (!held()) {
      // (coming in under the window's held picture, sidebar.py: kept where it is on screen until that picture has
      // gone, lumenSlide.land, so what shows when it goes is exactly the picture, and any glide left is seen whole)
      const T = SL.pause && SL.to >= 1 ? us.map((u) => u.x) : SL.to >= 1 && wider ? predict(-SL.room) : us.map(() => 0);
      us.forEach((u, i) => aim(u, T[i], t));
    }
    if (SL.raf) { caf(SL.raf); SL.raf = 0; }
    SL.fitted = true;   // (fitted just now: if everything is home already, not again)
    frame();
    SL.fitted = false;
    SL.land = clock();
  }
  window.lumenSlide = {
    // o: {to: 1 coming in, 0 going out; room: the px the card area gives up; resp: the spring's response (s);
    // narrow: the page has given up its room now (going out from its place: the width comes back next); full: the
    // page's width once the room is back}
    go(o) {
      if (reduce() || !("translate" in root.style) || !document.body) return;
      SL.w = 2 * Math.PI / Math.max(0.05, +o.resp || 0.35);
      // (heard only once the width has come back already, on a busy machine: nothing to keep in place for it)
      if (o.narrow && +o.full && Math.abs(innerWidth - o.full) <= 1) o.narrow = false;
      SL.to = o.to; SL.room = +o.room || 0; SL.wait = !!o.narrow; SL.pause = o.to >= 1 && !!o.hold;
      SL.fi = 0; SL.lastF = 0;
      const t = clock(), fresh = !SL.units;
      begin();
      if (o.narrow) {   // going out: where everything is now, for the moment the width comes back
        SL.expect = true;
        if (fresh || !SL.nat) SL.nat = leads().map(ink);
        clearTimeout(SL.safety);
        SL.safety = setTimeout(() => lumenSlide.settle(), 1500);   // (if the width never comes back)
        return;
      }
      if (SL.expect) return;   // (the width hasn't come back yet: once it has, this way)
      const live = liveW();
      SL.live = live;
      const T = o.to >= 1 ? predict(-SL.room) : leads().map(() => 0);
      leads().forEach((u, i) => aim(u, live && !u.win ? 0 : T[i], t));
      if (live || WU.t0 !== null) aim(WU, o.to >= 1 && live ? -SL.room : 0, t);
      kick();
    },
    // going out: the wider pages are on screen now (sidebar.py: the bay is gone), so everything glides home
    release() { if (held()) lumenSlide.settle(); },
    land() {   // coming in: the window's held picture has gone; everything glides on to where the new width puts it
      if (!SL.pause) return;
      SL.pause = false;
      if (!SL.units) return;
      const t = clock();
      leads().forEach((u) => aim(u, 0, t));
      if (WU.t0 !== null) aim(WU, 0, t);
      kick();
    },
    settle() {   // the page's width is final as it is: everything home
      SL.wait = false;
      if (!SL.units) return;
      const t = clock();
      SL.expect = false;
      leads().forEach((u) => aim(u, 0, t));
      if (WU.t0 !== null) aim(WU, 0, t);
      kick();
    },
    // [the width the page has shown (-1: not yet), 1 if the browser said it has presented it (else: drawn a few
    // frames ago, which can be before what Qt shows has it)]
    drawn() { return [SL.dw, ET ? 1 : 0]; },
    // has everything come to rest where it's going? (coming in: where the new width puts it. sidebar.py gives the
    // room only then, so the single new width changes nothing on screen)
    // (whether what Qt shows of it has caught up is sidebar.py's to see: a page that's still gets no more frames)
    // (1 and up: at rest, and 1 + how many ms its frames of the glide came apart; 0: still going)
    idle() {
      const still = !SL.units || (!SL.raf && Math.abs(WU.x - WU.T) < 0.5 && SL.units.every((u) => u.t0 === null || Math.abs(u.x - u.T) < 0.5));
      return still ? 1 + Math.min(998, Math.round(SL.fi || 0)) : 0;
    },
  };

  /* ---------------- motion speed ------------------------------------------ */
  // Every animation's duration goes through this, so Profile ▸ Animation speed
  // slows or quickens all of them together (1 = Relaxed, the default).
  window.lumenMs = (ms) => Math.round(ms * ((window.LUMEN && window.LUMEN.motion) || 1));

  /* ---------------- bridge ------------------------------------------------ */
  // Anki defines pycmd() once its web channel is up, which can be after our
  // scripts run. Queue messages until it exists.
  window.lumenCmd = function (msg) {
    if (typeof window.pycmd === "function") return window.pycmd(msg);
    setTimeout(() => window.lumenCmd(msg), 25);
  };

  /* ---------------- theme ------------------------------------------------- */
  function syncNight() {
    // Anki marks night mode on <body>; mirror it on <html> so "system" tokens resolve.
    const b = document.body;
    if (b) root.classList.toggle("night-mode", b.classList.contains("nightMode") || b.classList.contains("night_mode"));
  }
  window.lumenSetTheme = function (theme, flourish) {
    const apply = () => { root.dataset.lumenTheme = theme; syncNight(); };
    if (flourish && !reduce()) {
      const w = document.createElement("div");
      w.className = "lumen-wash";
      w.style.setProperty("--x", (flourish.x ?? 50) + "%");
      w.style.setProperty("--y", (flourish.y ?? 0) + "%");
      apply();
      document.body.appendChild(w);
      setTimeout(() => w.remove(), 750);
      window.lumenMascot && window.lumenMascot.react("wave");
    } else apply();
  };
  document.addEventListener("DOMContentLoaded", syncNight);

  /* ---------------- tooltip ----------------------------------------------- */
  let tip;
  function showTip(html, x, y) {
    if (!tip) { tip = document.createElement("div"); tip.className = "lumen-tip"; document.body.appendChild(tip); }
    tip.innerHTML = html;
    const r = tip.getBoundingClientRect();
    tip.style.left = Math.max(8, Math.min(innerWidth - r.width - 8, x - r.width / 2)) + "px";
    tip.style.top = Math.max(8, y - r.height - 10) + "px";
    tip.classList.add("on");
  }
  function hideTip() { tip && tip.classList.remove("on"); }
  window.lumenTip = { show: showTip, hide: hideTip };

  /* ---------------- heatmap ----------------------------------------------- */
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  // Sequential: one hue (the theme accent), light -> dark, mixed against the surface.
  const LEVELS = [
    "color-mix(in srgb, var(--l-text) 7%, transparent)",
    "color-mix(in srgb, var(--l-accent) 28%, var(--l-surface-solid))",
    "color-mix(in srgb, var(--l-accent) 52%, var(--l-surface-solid))",
    "color-mix(in srgb, var(--l-accent) 76%, var(--l-surface-solid))",
    "var(--l-accent)",
  ];
  function levels(values) {
    const v = values.filter((x) => x > 0).sort((a, b) => a - b);
    if (!v.length) return [1, 2, 3];
    const q = (p) => v[Math.min(v.length - 1, Math.floor(p * v.length))];
    return [q(0.25), q(0.5), q(0.8)];
  }
  window.lumenHeatmap = function (host, data, opts = {}) {
    const weeks = opts.weeks || 53, cell = 11, gap = 3, left = 26, top = 16;
    const today = new Date(); today.setHours(12, 0, 0, 0);
    const dow = (today.getDay() + 6) % 7;  // Monday = 0
    const days = weeks * 7 - (6 - dow);
    const vals = []; for (let i = -(days - 1); i <= 0; i++) vals.push((data[i] || [0])[0]);
    const th = levels(vals);
    const lvl = (n) => (n <= 0 ? 0 : n <= th[0] ? 1 : n <= th[1] ? 2 : n <= th[2] ? 3 : 4);
    const W = left + weeks * (cell + gap), H = top + 7 * (cell + gap);
    let s = `<svg class="lumen-heat" viewBox="0 0 ${W} ${H}" role="img" aria-label="Review heatmap, last ${weeks} weeks">`;
    ["Mon", "", "Wed", "", "Fri", "", ""].forEach((t, r) => {
      if (t) s += `<text x="0" y="${top + r * (cell + gap) + cell - 2}" font-size="9" fill="var(--l-text-3)">${t}</text>`;
    });
    let lastMonth = -1;
    const marks = [];
    for (let i = -(days - 1); i <= 0; i++) {
      const idx = i + days - 1;
      const col = Math.floor(idx / 7), row = idx % 7;
      const d = new Date(today); d.setDate(today.getDate() + i);
      if (row === 0 && d.getMonth() !== lastMonth && col < weeks - 1) {
        lastMonth = d.getMonth();
        marks.push([col, lastMonth]);
      }
      const v = data[i] || [0, 0];
      s += `<rect data-o="${i}" x="${left + col * (cell + gap)}" y="${top + row * (cell + gap)}" width="${cell}" height="${cell}" rx="2.5" fill="${LEVELS[lvl(v[0])]}"/>`;
    }
    // the first column can be a month's last days: its name would run into the next month's ("JunJul"), so it gives way
    if (marks.length > 1 && marks[1][0] - marks[0][0] < 2) marks.shift();
    marks.forEach(([col, m]) => { s += `<text x="${left + col * (cell + gap)}" y="10" font-size="9" fill="var(--l-text-3)">${MONTHS[m]}</text>`; });
    s += "</svg>";
    s += `<div class="lumen-legend">Less ${LEVELS.map((c) => `<i style="background:${c}"></i>`).join("")} More</div>`;
    host.innerHTML = s;
    const svg = host.querySelector("svg");
    svg.addEventListener("mousemove", (e) => {
      const o = e.target.getAttribute && e.target.getAttribute("data-o");
      if (o == null) return hideTip();
      const d = new Date(today); d.setDate(today.getDate() + +o);
      const v = data[o] || [0, 0];
      const when = d.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric", year: "numeric" });
      showTip(`<b>${v[0] ? v[0].toLocaleString() + " reviews" : "No reviews"}</b>${v[1] ? ` · ${Math.round(v[1] / 60)} min` : ""}<br><span style="color:var(--l-text-2)">${when}</span>`, e.clientX, e.clientY);
    });
    svg.addEventListener("mouseleave", hideTip);
    if (opts.onDay) svg.addEventListener("click", (e) => { const o = e.target.getAttribute("data-o"); if (o != null) opts.onDay(+o); });
  };

  /* ---------------- goal ring --------------------------------------------- */
  window.lumenRing = function (pct, size = 44, stroke = 5) {
    const r = (size - stroke) / 2, c = 2 * Math.PI * r, p = Math.max(0, Math.min(1, pct));
    return `<svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" aria-hidden="true">
      <circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke="color-mix(in srgb, var(--l-text) 9%, transparent)" stroke-width="${stroke}"/>
      <circle class="lumen-ring-arc" cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke="${p >= 1 ? "var(--l-good)" : "var(--l-accent)"}" stroke-width="${stroke}"
        stroke-linecap="round" stroke-dasharray="${c}" stroke-dashoffset="${c * (1 - p)}" transform="rotate(-90 ${size / 2} ${size / 2})"
        style="transition: stroke-dashoffset 900ms cubic-bezier(.2,.8,.2,1)"/></svg>`;
  };

  /* ---------------- reviewer: soft card transitions ----------------------- */
  // Each new card, and the answer's part of the card, fades in. Only its opacity: a rise (a transform) on the card
  // would make it the frame for the note type's own fixed parts while it ran (AnKing's tag bar jumped from the
  // window's bottom edge onto the card), and a card that just fits the window would scroll for a moment.
  function animateQA() {
    if (!root.classList.contains("lumen-reviewer") || reduce()) return;
    const qa = document.getElementById("qa");
    if (!qa) return;
    const ans = document.getElementById("answer");
    const targets = ans ? [] : [qa];
    if (ans) { let n = ans.nextElementSibling; while (n) { targets.push(n); n = n.nextElementSibling; } }
    targets.forEach((t) => t.animate([{ opacity: 0 }, { opacity: 1 }], { duration: lumenMs(360), easing: "cubic-bezier(.2,.8,.2,1)" }));
  }
  // each new card or answer is fitted first (above), before its slide-in moves it
  // (a card holding its note type's own fixed parts gets its glass without the backdrop blur: lumen.css)
  const markFixed = () => { const qa = document.getElementById("qa"); root.classList.toggle("lumen-qa-fixed", !!qa && holdsFixed(qa)); };
  const shown = () => { stopGlide(); markFixed(); fitCard(); animateQA(); };
  // Anki empties onShownHook before every card it shows (_updateQA: onShownHook.length = 0, then its own), so a
  // hook added once when the page loads never runs. Added again each time the card's content is swapped in: that
  // comes after the emptying and before the hooks run (once the card is in place and its maths typeset).
  const hookShown = () => { const h = window.onShownHook; if (Array.isArray(h) && !h.includes(shown)) h.push(shown); };
  const hookCards = () => {
    const qa = document.getElementById("qa");
    if (qa && window.MutationObserver) new MutationObserver(hookShown).observe(qa, { childList: true });
    hookShown();
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", hookCards); else hookCards();
})();

/* ---------------- Pomodoro chip (top bar) --------------------------------- */
(function () {
  const fmt = (s) => { s = Math.max(0, Math.ceil(s)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
  // The top bar is rebuilt now and then; ask for the timer state whenever it loads.
  document.addEventListener("DOMContentLoaded", () => { if (document.getElementById("lumen_pomo")) lumenCmd("lumen:pomo:ready"); });
  // The "Timer" chip. While a session is on, its progress traces the chip's own
  // outline (a capsule), starting at the top centre and running clockwise.
  const STOPWATCH = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="13.5" r="7.5"/><path d="M12 13.5V10M10 2.5h4M18.4 6.6l1.3-1.3"/></svg>`;
  function capsule(w, h, s) {
    const r = h / 2 - s, cx = w / 2;
    return `M${cx},${s} H${w - s - r} A${r},${r} 0 0 1 ${w - s - r},${h - s} H${s + r} A${r},${r} 0 0 1 ${s + r},${s} Z`;
  }
  window.lumenPomoChip = function (st) {
    const el = document.getElementById("lumen_pomo");
    if (!el) return;
    if (!st.enabled) { el.style.display = "none"; return; }
    const brk = st.phase !== "work";
    const idle = !st.running && st.remaining >= st.total && !brk;
    el.classList.add("pomo");
    el.classList.toggle("run", st.running);
    el.classList.toggle("on", !idle);
    el.classList.toggle("brk", brk);
    if (idle) {
      el.innerHTML = `${STOPWATCH}<span>Timer</span>`;
      el.title = "Study timer: click for options";
      el.setAttribute("aria-label", "Study timer");
      return;
    }
    el.setAttribute("aria-label", `Study timer: ${brk ? "break, " : ""}${fmt(st.remaining)} left${st.running ? "" : ", paused"}`);
    el.innerHTML = `<span class="t">${fmt(st.remaining)}</span>${brk ? '<span class="ph brk">Break</span>' : ""}${st.running ? "" : '<span class="ph">Paused</span>'}`;
    const w = el.offsetWidth, h = el.offsetHeight, d = capsule(w, h, 1.4);
    const frac = Math.max(0, Math.min(1, 1 - st.remaining / st.total));
    el.insertAdjacentHTML("beforeend", `<svg class="pomo-edge" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-hidden="true">
      <path d="${d}" pathLength="100" class="trk"/><path d="${d}" pathLength="100" class="arc" stroke-dasharray="${(frac * 100).toFixed(2)} 100"/></svg>`);
    el.title = `${st.label}: ${fmt(st.remaining)} left · click for options`;
  };
  // the chip opens the timer menu in the page below, anchored under the chip
  window.lumenPomoMenu = function (chip) {
    // (from the top bar's More menu when the chip itself is tucked away there: drop it from More instead)
    if (!chip.getClientRects().length) chip = document.querySelector(".lumen-more") || chip;
    const r = chip.getBoundingClientRect();
    lumenCmd("lumen:pomo:menu:" + Math.round(r.right) + ":" + Math.round(r.left));
    return false;
  };
})();

/* ---------------- page-to-page motion ------------------------------------- */
(function () {
  const reduce = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  // Glide the current page out, then run `go` (which loads the next page).
  window.lumenLeave = function (go, dir) {
    if (window.lumenMascot && lumenMascot.save) lumenMascot.save();
    const el = document.querySelector("#lumen-home-app, #lumen-study") || document.body;
    if (reduce()) return go();
    let done = false;
    const fire = () => {
      if (done) return;
      done = true; go();
      // If Anki doesn't open another screen (e.g. nothing to study), don't leave a blank page behind.
      setTimeout(() => {
        if (!el.isConnected) return;
        el.getAnimations().forEach((a) => a.cancel());
        el.animate([{ opacity: 0, transform: "translateY(10px)" }, { opacity: 1, transform: "none" }], { duration: lumenMs(320), easing: "cubic-bezier(.2,.8,.2,1)" });
      }, 1500);
    };
    // the next screen starts loading almost at once; the fade just covers the swap (no waiting on it)
    el.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: `translateY(${dir === "back" ? 14 : -14}px) scale(.98)` }],
      { duration: lumenMs(260), easing: "cubic-bezier(.4,0,.7,1)", fill: "forwards" });
    setTimeout(fire, lumenMs(120));
  };

  /* ---------------- the study page (before the cards) --------------------- */
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  // Cram's finale: calm, no confetti. "Today's cram is done" (or cards coming back within 20 minutes),
  // what's next as the main button, and Back home, which ends the session (study_page.py _cram_page).
  const CAP = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2.8 9.6 12 5.2l9.2 4.4L12 14z"/><path d="M6.8 11.7v4c0 1.4 2.3 2.8 5.2 2.8s5.2-1.4 5.2-2.8v-4"/><path d="M21.2 9.6v4.6"/></svg>';
  function cramFinale(host, d) {
    const f = d.cram;
    host.classList.add("sp-fin");
    host.innerHTML = `
      <div class="sp-top">
        <button class="sp-back" id="sp-back"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M15 5l-7 7 7 7"/></svg>Decks</button>
      </div>
      <div class="sp-fin-ic">${CAP}</div>
      <h1 class="sp-title">${esc(f.title)}</h1>
      ${f.body ? `<div class="sp-sub">${esc(f.body)}</div>` : ""}
      <div class="sp-empty-b">
        <button id="sp-c-home">${esc(f.back || "Back home")}</button>
        ${f.primary ? `<button id="sp-c-go" class="pri">${esc(f.primary.text)}</button>` : ""}
      </div>`;
    const slot = document.querySelector(".descfont, .descmid, .description");
    if (slot) slot.remove();   // (Anki's note about filtered decks: Lumen looks after this one)
    const home = () => lumenLeave(() => pycmd("lumen:study:cram:home"), "back");
    document.getElementById("sp-back").onclick = home;
    document.getElementById("sp-c-home").onclick = home;
    const go = document.getElementById("sp-c-go");
    if (go) {
      go.onclick = () => { go.disabled = true; pycmd("lumen:study:cram:" + f.primary.verb); setTimeout(() => { if (go.isConnected) go.disabled = false; }, 2500); };
      go.focus({ preventScroll: true });   // Enter or Space presses it
    } else document.getElementById("sp-c-home").focus({ preventScroll: true });
  }

  window.lumenStudyPage = function (host, d) {
    document.documentElement.classList.add("lumen-sp");
    if (d.cram && d.cram.finale) return cramFinale(host, d);
    const c = d.counts, total = c.new + c.lrn + c.rev;
    const bur = (k) => (d.buried && d.buried[k] > 0 ? `<span class="b" title="Hidden by burying or daily limits">+${d.buried[k]} later</span>` : "");
    host.innerHTML = `
      <div class="sp-top">
        <button class="sp-back" id="sp-back"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M15 5l-7 7 7 7"/></svg>Decks</button>
        ${d.path.length ? `<span class="sp-path">${d.path.map(esc).join(" › ")}</span>` : ""}
      </div>
      <h1 class="sp-title">${esc(d.cram ? d.cram.title : d.name)}</h1>
      <div class="sp-sub">${d.cram ? `${esc(d.cram.sub || "")} · your schedule doesn't change` : total ? `${total.toLocaleString()} card${total === 1 ? "" : "s"} to study${d.minutes ? ` · about ${d.minutes < 1 ? "1" : d.minutes} min` : ""}` : "Nothing due right now"}${d.filtered && !d.cram ? " · filtered deck" : ""}</div>
      <div class="sp-counts">
        <div class="sp-c new"><b>${c.new}</b><span>New</span>${bur("new")}</div>
        <div class="sp-c lrn"><b>${c.lrn}</b><span>Learning</span>${bur("lrn")}</div>
        <div class="sp-c rev"><b>${c.rev}</b><span>Review</span>${bur("rev")}</div>
      </div>
      ${total ? `<button class="sp-go" id="sp-go"><svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5.5v13a1 1 0 0 0 1.5.86l10.4-6.5a1 1 0 0 0 0-1.72L9.5 4.64A1 1 0 0 0 8 5.5z"/></svg>Start studying</button>
      <div class="sp-hint">or press <kbd>Space</kbd></div>` : `<div class="sp-empty">
        <p>${d.empty ? "This deck has no cards yet." : "You're all caught up here for now."}</p>
        <div class="sp-empty-b">
          <button id="sp-e-back"${d.empty ? "" : ` class="pri"`}>Back to decks</button>
          ${d.empty ? `<button id="sp-e-add" class="pri">Add cards</button>` : ""}
        </div></div>`}
      ${d.postpone ? `<div class="sp-more"><button class="sp-postpone" id="sp-postpone" title="${d.overdue > 1 ? "Spread this deck's overdue reviews over a few days" : "Push this deck's reviews back, or cram for an exam"}">Schedule…</button></div>` : ""}
      <div class="sp-desc" id="sp-desc"></div>`;
    // the deck description (Anki's own block) moves into a soft card below
    const desc = document.querySelector(".descfont, .descmid, .description");
    const slot = document.getElementById("sp-desc");
    if (desc && desc.textContent.trim() && !d.cram) slot.appendChild(desc); else { slot.remove(); if (desc && d.cram) desc.remove(); }
    const goBtn = document.getElementById("sp-go");
    if (goBtn) goBtn.onclick = () => lumenLeave(() => pycmd("study"));
    // Space (or Enter) starts studying, as the hint says. Anki's own page did this by focusing its
    // Study button; this page listens for the key instead, so it works wherever the focus is,
    // and the browser's "Space scrolls down" never gets a turn.
    if (window.__lumenStartKey) document.removeEventListener("keydown", window.__lumenStartKey, true);
    let started = false;
    window.__lumenStartKey = (e) => {
      if (e.key !== " " && e.key !== "Enter") return;
      if (e.repeat || e.isComposing || e.metaKey || e.ctrlKey || e.altKey || e.shiftKey) return;
      const go = document.getElementById("sp-go"), t = e.target;
      if (!go || go.disabled) return;
      if (t !== go && t !== document.body && t !== document.documentElement) return;   // focus is on something else (a field, a link, a <summary>…): leave its keys alone
      if (document.querySelector(".lg, .as-root.on, .tm, #ob-root, .lumen-pomo-alert, .h-pop")) return;   // something is open on top
      const chat = document.querySelector(".as-bubbles.on");
      if (chat && chat.contains(document.activeElement)) return;   // typing in the chat (a kept-open chat elsewhere doesn't block Space)
      e.preventDefault(); e.stopPropagation();
      if (started) return;   // one press starts once, even if the next screen takes a moment
      started = true; go.click();
    };
    document.addEventListener("keydown", window.__lumenStartKey, true);
    // a remote's Next or Start (remote_actions.py): the same path as Space, and only once
    window.lumenStartStudy = () => {
      const go = document.getElementById("sp-go");
      if (!go || go.disabled || started) return false;
      started = true; go.click(); return true;
    };
    const on = (id, f) => { const b = document.getElementById(id); if (b) b.onclick = f; };
    on("sp-e-back", () => lumenLeave(() => pycmd("decks"), "back"));
    on("sp-e-add", () => pycmd("lumen:spot:act:add"));
    on("sp-postpone", () => pycmd("lumen:study:postpone"));   // this deck and its subdecks (study_page.py)
    document.getElementById("sp-back").onclick = () => lumenLeave(() => pycmd("decks"), "back");
  };
})();

/* ---------------- resting: ambient loops pause when nobody's there ---------- */
(function () {
  // Anything that loops forever repaints the page (and, in Anki, the whole window) every frame. After 20 s with
  // no pointer or scroll it rests (a still assistant looks the same to someone reading a card or away); moving the
  // pointer wakes it. Keys count only while you type into a field (the chat, Cmd+K): answering cards with the
  // keyboard is reading, and your assistant breathing and swaying in the corner all the while cost the most of
  // anything on the card page. html.lumen-still also stops your assistant's idle sway and breath (their clock in
  // mascot.js watches it) and, in CSS, other loops such as the streak flame on Insights. (Your assistant's "thinking"
  // spin keeps going: that's an answer on its way, not idling.)
  if (window.__lumenRest) return; window.__lumenRest = true;
  let t = 0, still = false;
  function rest(on) {
    if (on === still) return;
    still = on;
    document.documentElement.classList.toggle("lumen-still", on);
    document.querySelectorAll(".lumen-pip:not(.busy), .h-pip, .lumen-av").forEach((el) => {
      (el.getAnimations ? el.getAnimations({ subtree: true }) : []).forEach((a) => {
        if (a.effect && a.effect.getTiming().iterations === Infinity) { try { on ? a.pause() : a.play(); } catch (e) {} }
      });
    });
  }
  function poke() { clearTimeout(t); if (still) rest(false); t = setTimeout(() => rest(true), 20000); }
  ["pointermove", "pointerdown", "wheel"].forEach((e) => addEventListener(e, poke, { passive: true, capture: true }));
  const typing = (e) => { const el = e.target; return !!el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName || "")); };
  addEventListener("keydown", (e) => { if (typing(e)) poke(); }, { passive: true, capture: true });
  poke();
})();

/* ---------------- custom background: one picture across the window --------- */
(function () {
  // Cover the whole window (W×H) with the image, then shift it up by this view's
  // offset (`top`) so the top bar, page and bottom bar line up as one picture.
  // The picture covers the whole window (W×H); this view shows the slice at (left, top), so the top bar,
  // page, bottom bar and Explain's header line up as one picture, and Explain opening doesn't move it.
  // Under the page's own scrollbar (when one shows: a long card, or a Mac set to show scroll bars always) Chromium
  // paints only the page's background colour, never its picture, so a clear track showed as a black strip down the
  // picture; and where a view grows before the page has drawn there (the bottom bar changing height between
  // screens) it shows that colour too, for a frame. So the page's base colour is the picture's own colour along
  // those edges as the page shows it there: with the theme's overlay, or in Focus frosted (saturate(130%) under its
  // tint). Four of them (lumen.css picks one, --l-base): the right edge (the gutter, while the page scrolls) and the
  // bottom edge (where it grows, while it doesn't), clear and frosted. background.py puts the bottom ones in the
  // first frame (bg.edge); these follow the view's size and place.
  const edge = { key: "", img: null, url: "" };
  const EDGE_VARS = ["--l-edge", "--l-edge-f", "--l-edge-b", "--l-edge-bf"];
  const edgeKey = (bg, x, y, sw, sh) => [bg.url, Math.round(innerWidth - x), Math.round(-y), Math.round(innerHeight), Math.round(sw), Math.round(sh)].join("|");
  const rgbaOf = (v) => { const m = (v || "").match(/rgba?\(([^)]*)\)/); if (!m) return null; const a = m[1].split(",").map(Number); return a.length >= 3 ? [a[0], a[1], a[2], a[3] ?? 1] : null; };
  const hex = (c) => "#" + c.map((v) => Math.round(Math.max(0, Math.min(255, v))).toString(16).padStart(2, "0")).join("");
  function edgeColours(rgb, at) {   // [clear, frosted] for a colour of the picture at `at` (0 top .. 1 bottom of the window)
    const cs = getComputedStyle(document.documentElement);
    const stops = ((cs.getPropertyValue("--l-overlay") || "").match(/rgba?\([^)]*\)/g) || []).map(rgbaOf).filter(Boolean);
    let clear = rgb;
    if (stops.length) {
      const a0 = stops[0], a1 = stops[stops.length - 1], t = Math.max(0, Math.min(1, at));
      const o = [0, 1, 2, 3].map((k) => a0[k] + (a1[k] - a0[k]) * t);
      clear = rgb.map((v, k) => v * (1 - o[3]) + o[k] * o[3]);
    }
    const luma = 0.213 * rgb[0] + 0.715 * rgb[1] + 0.072 * rgb[2];
    const sat = rgb.map((v) => Math.max(0, Math.min(255, luma + (v - luma) * 1.3)));
    const tint = rgbaOf(cs.getPropertyValue("--l-bg")) || [0, 0, 0, 0], ta = tint[3] * 0.55;   // (--l-frost-tint)
    return [hex(clear), hex(sat.map((v, k) => v * (1 - ta) + tint[k] * ta))];
  }
  function paintEdge(bg, x, y, sw, sh) {
    const key = edgeKey(bg, x, y, sw, sh);
    if (key === edge.key) return;
    if (edge.url !== bg.url) { edge.url = bg.url; edge.img = new Image(); edge.img.src = bg.url; }
    const img = edge.img;
    const run = () => {
      if (edge.img !== img || !img.naturalWidth || window.LUMEN_BG !== bg) return;
      try {
        const sc = sw / img.naturalWidth, c = document.createElement("canvas"), N = 16;
        c.width = N; c.height = N;
        const g = c.getContext("2d", { willReadFrequently: true });
        g.imageSmoothingQuality = "high";
        // (the region's average: drawn small with a good filter, then every pixel of that averaged; one pixel straight
        // from a big region is just a pixel of it)
        const mean = (sx, sy, w, h) => {
          sx = Math.max(0, sx); sy = Math.max(0, sy);
          w = Math.max(1, Math.min(img.naturalWidth - sx, w)); h = Math.max(1, Math.min(img.naturalHeight - sy, h));
          g.clearRect(0, 0, N, N); g.drawImage(img, sx, sy, w, h, 0, 0, N, N);
          const d = g.getImageData(0, 0, N, N).data, px = [0, 0, 0];
          for (let i = 0; i < d.length; i += 4) { px[0] += d[i]; px[1] += d[i + 1]; px[2] += d[i + 2]; }
          return px.map((v) => v / (N * N));
        };
        const H = bg.H || innerHeight, top = bg.top || 0;
        // the picture's strip under the right edge of this view (12px: a scrollbar's width and a little), and the
        // one along its bottom edge (16px, the whole width)
        const right = edgeColours(mean((innerWidth - 12 - x) / sc, -y / sc, 12 / sc, innerHeight / sc), (top + innerHeight / 2) / H);
        const bottom = edgeColours(mean(-x / sc, (innerHeight - 16 - y) / sc, innerWidth / sc, 16 / sc), (top + innerHeight - 8) / H);
        edge.key = key;
        const rs = document.documentElement.style;
        [right[0], right[1], bottom[0], bottom[1]].forEach((v, i) => rs.setProperty(EDGE_VARS[i], v));
      } catch (e) { /* a picture the page can't read: the edges stay as they were */ }
    };
    if (img.complete) run(); else img.addEventListener("load", run, { once: true });
  }
  const FROST_VARS = ["--lf-img", "--lf-filter", "--lf-pad"];
  window.lumenPlaceBg = function (W, H, top, left) {
    const bg = window.LUMEN_BG; if (!bg || !document.body) return;
    // the loading card takes the picture only as blurred glass inside the card (loader.js); painting it across its
    // page would fill the clear room around the card, a thick ring of picture around it
    // (nor the Explain bubble's header: it is clear, on the bubble's glass)
    const rc = document.documentElement.classList;
    // and none of Lumen's own windows (settings, the remotes, Pip…): they have a plain backdrop in the picture's colour
    // (background.window_rule), so several windows open don't each repeat the picture
    if (rc.contains("lumen-loader") || rc.contains("lumen-nobg") || rc.contains("lumen-panel")) return;
    W = W || innerWidth; H = H || innerHeight; top = top || 0; left = left || 0;
    // never smaller than this view: numbers measured before the window had its real size (at startup) can be
    // too small, and the picture would sit shrunk in a corner
    W = Math.max(W, innerWidth + left); H = Math.max(H, innerHeight + top);
    if (bg.W) Object.assign(bg, { W, H, top, left });   // (remembered for this page's own re-placements)
    const sc = Math.max(W / bg.iw, H / bg.ih), sw = bg.iw * sc, sh = bg.ih * sc;
    const x = (W - sw) / 2 - left, y = (H - sh) / 2 - top;
    const st = document.body.style;
    // (the page's base colour, lumen.css --l-base: the first frame's for its bottom edge until paintEdge has measured)
    if (edge.key !== edgeKey(bg, x, y, sw, sh) && Array.isArray(bg.edge)) {
      const rs = document.documentElement.style;
      rs.setProperty("--l-edge-b", bg.edge[0]); rs.setProperty("--l-edge-bf", bg.edge[1]);
    }
    st.setProperty("background-color", "var(--l-base)", "important");
    paintEdge(bg, x, y, sw, sh);
    st.setProperty("background-image", `var(--l-overlay), url("${bg.url}")`, "important");
    // (the overlay's gradient spans the window too, or each view would restart it and the top bar would show as a band)
    st.setProperty("background-size", `${W}px ${H}px, ${sw}px ${sh}px`, "important");
    st.setProperty("background-position", `${-left}px ${-top}px, ${x}px ${y}px`, "important");
    st.setProperty("background-repeat", "no-repeat", "important");
    st.setProperty("background-attachment", "fixed", "important");
    // the same placement for anything else that shows the picture (the startup animation, its covers over the bars),
    // so they follow every re-placement too (the window settling into its real size at startup, a resize, Explain)
    const rs = document.documentElement.style;
    rs.setProperty("--lbg-url", `url("${bg.url}")`);
    rs.setProperty("--lbg-size", `${sw}px ${sh}px`);
    rs.setProperty("--lbg-pos", `${x}px ${y}px`);
    rs.setProperty("--lbg-x", `${x}px`); rs.setProperty("--lbg-y", `${y}px`);   // (the frosted layers place it themselves)
    // Focus's frost: the frosted picture made once (background.py), placed the same way, with no live blur
    if (bg.frost) { rs.setProperty("--lf-img", `url("${bg.frost}")`); rs.setProperty("--lf-filter", "none"); rs.setProperty("--lf-pad", "0px"); }
    else FROST_VARS.forEach((k) => rs.removeProperty(k));
    document.documentElement.classList.add("lumen-bgimg");
    // the first frame's picture (background.head) has done its job once the real placement is on the page: left
    // in, it carried the window's size at the moment the page was built (at startup, Anki's small first window),
    // and showed through, half a bar wide, whenever anything cleared the inline style (Anki leaving the cards)
    const first = document.getElementById("lumen-bg-first"); if (first) first.remove();
  };
  // A new look without rebuilding the page (the welcome tour switches themes this way): spec is the picture
  // theme's tokens and picture, or null for a theme without a picture. A soft cross-fade covers the switch.
  window.lumenApplyBg = function (spec, theme) {
    const root = document.documentElement, b = document.body; if (!b) return;
    const swap = () => {
      const first = document.getElementById("lumen-bg-first"); if (first) first.remove();   // (the first frame's picture)
      let tok = document.getElementById("lumen-bg-tokens");
      if (spec) {
        if (!tok) { tok = document.createElement("style"); tok.id = "lumen-bg-tokens"; document.head.appendChild(tok); }
        tok.textContent = spec.css;
        window.LUMEN_BG = spec.data;
        lumenPlaceBg(spec.data.W, spec.data.H, spec.data.top, spec.data.left);
      } else {
        if (tok) tok.remove();
        window.LUMEN_BG = null;
        ["background-color", "background-image", "background-size", "background-position", "background-repeat", "background-attachment"].forEach((k) => b.style.removeProperty(k));
        ["--lbg-url", "--lbg-size", "--lbg-pos", "--lbg-x", "--lbg-y", ...FROST_VARS, ...EDGE_VARS].forEach((k) => root.style.removeProperty(k));
        edge.key = "";
        root.classList.remove("lumen-bgimg");
      }
      if (window.lumenSetTheme) lumenSetTheme(theme); else root.dataset.lumenTheme = theme;
    };
    const reduceIt = matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduceIt || !b.animate) return swap();
    const veil = document.createElement("div");   // the old look, held for a moment, then dissolving into the new
    const was = getComputedStyle(b), vs = veil.style;   // (its colour, and its picture where it had one: fixed, so it lines up)
    vs.cssText = "position:fixed;inset:0;z-index:2147483000;pointer-events:none";
    vs.backgroundColor = was.backgroundColor || "transparent";
    if (was.backgroundImage && was.backgroundImage !== "none") {
      ["backgroundImage", "backgroundSize", "backgroundPosition", "backgroundRepeat"].forEach((k) => { vs[k] = was[k]; });
    }
    swap();
    document.body.appendChild(veil);
    veil.animate([{ opacity: 0.55 }, { opacity: 0 }], { duration: (window.lumenMs || ((x) => x))(420), easing: "ease-out" }).onfinish = () => veil.remove();
  };
  // the frosted picture has just been made (background.py): the frost layers take it, in place
  // Focus frosting or clearing the picture (focus.py): first ready, out of sight (the frosted picture decoded and its
  // layer drawn once, lumen.css lumen-frost-warm), then every view from the same moment t0 (wall time), the bars and
  // the page together; a view that hears late starts that far in.
  window.lumenFrostPrep = function (n) {
    const r = document.documentElement, b = window.LUMEN_BG, u = b && (b.frost || b.url);
    let said = false;
    const say = () => { if (!said) { said = true; window.lumenCmd("lumen:focus:ready:" + n); } };
    const drawn = () => requestAnimationFrame(() => requestAnimationFrame(say));
    r.classList.add("lumen-frost-warm");
    if (u && window.Image) { const im = new Image(); im.src = u; (im.decode ? im.decode() : Promise.resolve()).then(drawn, drawn); }
    else drawn();
    setTimeout(say, 250);   // (a page that draws no frame for it says so anyway)
  };
  // (each fade is pinned to t0 itself once the page has started it: a view busy with something else as Focus flips,
  // the top bar moving its button, starts its fade on a later frame than the others, and a delay counted from then
  // still left it behind them)
  window.lumenFrostAt = function (t0) {
    const r = document.documentElement;
    r.classList.remove("lumen-frost-warm");
    Promise.resolve().then(() => {   // (after the classes this same call flips)
      const all = document.getAnimations && window.performance && performance.timeOrigin ? null : 0;
      if (all === 0) {   // (no Web Animations: a delay from now instead)
        r.style.setProperty("--lf-delay", Math.max(-2000, Math.round(t0 - Date.now())) + "ms");
        clearTimeout(window.__lfAt);
        window.__lfAt = setTimeout(() => r.style.removeProperty("--lf-delay"), 2000);
        return;
      }
      void getComputedStyle(r).opacity;   // (the style, and with it the new fades, worked out now)
      const at = t0 - performance.timeOrigin;
      document.getAnimations().forEach((a) => {
        if (/^lumen-frost-(in|out)$/.test(a.animationName || "")) a.startTime = at;
      });
    });
  };
  window.lumenFrostReady = function (u) {
    const b = window.LUMEN_BG; if (!b || !u || b.frost === u) return;
    b.frost = u; lumenPlaceBg(b.W, b.H, b.top, b.left);
  };
  // a main-window view asks Lumen for fresh measurements once it's loaded (the window may have settled into its
  // real size while this page was loading, after the numbers it was built with)
  const fresh = () => { const b = window.LUMEN_BG; if (b && b.W && typeof pycmd === "function") pycmd("lumen:bg:place"); };
  const place = () => { const b = window.LUMEN_BG; if (b) lumenPlaceBg(b.W, b.H, b.top, b.left); fresh(); };
  if (document.body) place(); else document.addEventListener("DOMContentLoaded", place);
  addEventListener("load", fresh, { once: true });
  // pages that aren't part of the main window just cover themselves
  addEventListener("resize", () => { const b = window.LUMEN_BG; if (b && !b.W) place(); });
})();

/* ---------------- study moments: a small note that drops in at the top ---------------- */
(function () {
  if (window.lumenMoment) return;
  const reduce = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  const ICON = {
    goal: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r="1" fill="currentColor"/></svg>',
    flame: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 2c1 3.5-1.5 5-1.5 7.5 0 1.4 1 2.5 2.3 2.5 1.6 0 2.4-1.4 2.2-3.2 2.3 1.6 4 4.3 4 7.2A7 7 0 0 1 5 16c0-4.6 3.6-7.4 4.9-10.3C10.6 4.3 11 3 12 2z"/></svg>',
    bolt: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M13.5 2 4.8 13.1a.6.6 0 0 0 .5 1h5.2l-1.3 7.4c-.1.5.6.8.9.4l8.6-11.1a.6.6 0 0 0-.5-1h-5.2l1.4-7.4c.1-.5-.6-.8-.9-.4z"/></svg>',
    check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>',
    spark: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 2l1.9 5.6L19.5 9.5l-5.6 1.9L12 17l-1.9-5.6L4.5 9.5l5.6-1.9z"/></svg>',
  };
  let cur = null, timer = 0;
  function dismiss(node, fast) {
    if (!node || !node.isConnected) return;
    if (cur === node) cur = null;
    if (reduce()) return node.remove();
    node.style.pointerEvents = "none"; setTimeout(() => node.remove(), (fast ? 160 : 240) + 150);
    // leaves the way it came: back up
    node.animate([{ opacity: 1, transform: "translate(-50%, 0)" }, { opacity: 0, transform: "translate(-50%, -14px) scale(.96)" }],
      { duration: fast ? 160 : 240, easing: "cubic-bezier(.4,0,1,1)", fill: "forwards" }).onfinish = () => node.remove();
  }
  /* Anki's toasts, shown as a glass bubble at the bottom of the page. Anki still decides how
     long each one lives: Python hides it (by id) when Anki's own would have closed. */
  let toastEl = null, toastId = 0;
  window.lumenToast = function (text, id, ms) {
    if (toastEl) { const old = toastEl; toastEl = null; old.remove(); }
    const el = document.createElement("div");
    el.className = "lumen-toast"; el.setAttribute("role", "status"); el.dataset.id = id || 0; toastId = id || 0;
    const av = window.LumenAvatars ? LumenAvatars.wrap(LumenAvatars.current(), 26, "still") : '<i class="lt-dot"></i>';
    el.innerHTML = `<span class="lt-av">${av}</span><span class="lt-tx"></span>`;
    el.querySelector(".lt-tx").textContent = text;
    el.onpointerdown = () => lumenToast.hide(+el.dataset.id);
    document.body.appendChild(el); toastEl = el;
    if (!reduce()) el.animate([{ opacity: 0, transform: "translate(-50%, 14px) scale(.96)", filter: "blur(4px)" }, { opacity: 1, transform: "translate(-50%, 0)", filter: "blur(0)" }],
      { duration: lumenMs(320), easing: "cubic-bezier(.2,.9,.25,1.05)" });
    if (ms) setTimeout(() => lumenToast.hide(+el.dataset.id), ms);
  };
  window.lumenToast.hide = function (id) {
    const el = toastEl;
    if (!el || (id && +el.dataset.id !== id)) return;   // a newer toast has taken its place
    toastEl = null;
    if (reduce()) return el.remove();
    el.style.pointerEvents = "none"; setTimeout(() => el.remove(), lumenMs(200) + 150);
    // leaves the way it came: back down
    el.animate([{ opacity: 1, transform: "translate(-50%, 0)" }, { opacity: 0, transform: "translate(-50%, 12px) scale(.97)" }],
      { duration: lumenMs(200), easing: "cubic-bezier(.4,0,1,1)", fill: "forwards" });
  };

  window.lumenMoment = function (m) {
    m = m || {};
    if (cur) dismiss(cur, true);
    clearTimeout(timer);
    const el = document.createElement("div");
    el.className = "lumen-moment"; el.setAttribute("role", "status");
    const esc = (s) => String(s || "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
    el.innerHTML = `<span class="lm-ic lm-${esc(m.icon || "spark")}">${ICON[m.icon] || ICON.spark}</span>
      <span class="lm-tx"><b>${esc(m.title)}</b>${m.sub ? `<small>${esc(m.sub)}</small>` : ""}</span>`;
    el.addEventListener("pointerdown", () => dismiss(el, true));
    document.body.appendChild(el);
    cur = el;
    if (!reduce()) el.animate([{ opacity: 0, transform: "translate(-50%, -18px) scale(.94)", filter: "blur(6px)" },
      { opacity: 1, transform: "translate(-50%, 0)", filter: "blur(0)" }], { duration: 380, easing: "cubic-bezier(.2,.9,.25,1.1)" });
    timer = setTimeout(() => dismiss(el), 2600 + (m.sub ? 600 : 0));
  };
})();

/* ---------------- a quiet reload keeps your place on the page ---------------- */
(function () {
  if (window.LUMEN_RESTORE_Y == null) return;
  const y = +window.LUMEN_RESTORE_Y || 0;
  const go = () => { if (y) scrollTo(0, y); };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => { go(); requestAnimationFrame(go); });
  else { go(); requestAnimationFrame(go); }
})();
