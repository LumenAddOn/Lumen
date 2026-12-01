/* Lumen's top bar at any window width.
   The bar is one row: the left tray (Remote and Focus, at the top left) · the centred pill (Decks, Add, Browse,
   Stats, Sync, other add-ons' links) · the right tray (Timer, Explain, your picture). When the row no longer fits,
   it gives up room one step at a time, least important first, and always the same way for the same width (so it
   never flickers):
     1. tighter spacing
     2. other add-ons' links (and their tray buttons) move into a "More" menu
     3. Remote, Focus, Timer and Explain show just their icons
     4. Add, Browse, Stats and Sync show just their icons (tooltips and screen-reader labels say what they are)
     5. Stats, Sync, Browse, the Timer, Focus, Remote and Add move into More, in that order (Remote as its two
        choices, Phone remote and Physical remote; Focus as a checkable item)
     6. Decks shows its icon, then your picture and Explain move into More
   The pill stays centred while both sides have room and slides over when they don't; nothing overlaps, the bar
   is never wider than the window, and its height never changes. The More menu is a native menu (Lumen's frosted
   glass, keyboard and screen-reader friendly), opened by topbar.py.
   The pill is one glass capsule; a highlight glides under the item you point at (or reach with Tab).
   The dock (Customize, the More menu, a right-click on the bar, or dragging the capsule): the capsule can sit on
   the left, in the centre or on the right. On a side it is always the compact dock: just the icons, with Timer,
   Explain and your picture joined on after them and Remote before them, as one capsule. In the centre it is the
   full bar, unless you chose the compact dock there too. Changing either is one continuous move on springs (the glass reshapes, each item slides from
   where it is to where it goes, words fold into their icons), and can be changed again mid-move. Dragging the full
   bar toward a side folds it into the compact dock under your pointer as it crosses over, and dragging the compact
   dock back to the centre unfolds it. */
(function () {
  const root = document.documentElement;
  if (!root.classList.contains("lumen-toolbar") || window.lumenBar) return;

  const svg = (d, fill) => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false" ${fill ? 'fill="currentColor"' : 'fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"'}>${d}</svg>`;
  const ICON = {
    decks: svg('<rect x="3.5" y="8" width="13" height="12" rx="2.5"/><path d="M7.5 4.5h10a3 3 0 0 1 3 3v9"/>'),
    add: svg('<path d="M12 5v14M5 12h14"/>'),
    browse: svg('<circle cx="10.8" cy="10.8" r="6.3"/><path d="m20 20-4.6-4.6"/>'),
    stats: svg('<path d="M5.5 19.5v-7M12 19.5V5M18.5 19.5v-10"/>'),
    sync: svg('<path d="M19.5 12a7.5 7.5 0 0 1-13.2 4.9M4.5 12a7.5 7.5 0 0 1 13.2-4.9"/><path d="M18 3.5v4h-4M6 20.5v-4h4"/>'),
    more: svg('<circle cx="5.5" cy="12" r="1.9"/><circle cx="12" cy="12" r="1.9"/><circle cx="18.5" cy="12" r="1.9"/>', true),
  };
  const STOCK = ["decks", "add", "browse", "stats", "sync"];
  const STATES = ["lumen-bar-tight", "lumen-bar-trayicons", "lumen-bar-icons", "lumen-bar-decksicon", "lumen-bar-more"];
  let header, pill, more, lt, rt, entries = [], closedAt = 0, queued = false;

  const $ = (id) => document.getElementById(id);
  const shown = (el) => !!el && getComputedStyle(el).display !== "none";
  const labelOf = (el) => (el.getAttribute("aria-label") || el.textContent || el.getAttribute("title") || "").replace(/\s+/g, " ").trim();
  // a link or button another add-on put in the bar, that can be pressed from a menu instead
  const pressable = (el) => !!el && el.matches("a, button, [onclick], [role=button]") && !!labelOf(el);

  function prepare() {
    header = document.querySelector(".header");
    pill = header && header.querySelector(".toolbar");
    lt = header && header.querySelector(".left-tray");
    rt = header && header.querySelector(".right-tray");
    if (!pill) return false;
    // Anki's own links get an icon beside their word (the word goes when space is short)
    STOCK.forEach((id) => {
      const a = $(id);
      if (!a || a.querySelector(".ic")) return;
      const lb = document.createElement("span");
      lb.className = "lb";
      for (const n of [...a.childNodes]) {
        if (n.nodeType === 3 && n.textContent.trim()) { lb.textContent = n.textContent.trim(); n.remove(); }
      }
      a.prepend(lb);
      a.insertAdjacentHTML("afterbegin", ICON[id]);
      a.dataset.lumenTip = a.getAttribute("title") || "";
      if (!a.getAttribute("aria-label")) a.setAttribute("aria-label", lb.textContent);
    });
    more = document.createElement("a");
    more.className = "hitem lumen-more";
    more.href = "#";
    more.setAttribute("role", "button");
    more.setAttribute("aria-haspopup", "menu");
    more.setAttribute("aria-expanded", "false");
    more.setAttribute("aria-label", "More");
    more.title = "More";
    more.innerHTML = ICON.more + '<i class="dot" aria-hidden="true"></i>';
    pill.appendChild(more);
    glide.attach();
    more.addEventListener("click", (e) => { e.preventDefault(); open(e.detail === 0); });
    more.addEventListener("keydown", (e) => {
      if (e.key === " " || e.key === "ArrowDown") { e.preventDefault(); open(true); }
    });
    dock.attach();
    return true;
  }

  // Everything that can move into More, least important first. Rebuilt on every fit, so links that are
  // redrawn (your picture after a profile change) or added later are picked up.
  function plan() {
    const box = (el) => (el && el.parentElement && el.parentElement.classList.contains("tray-item") ? el.parentElement : el);
    const one = (el, label, group) => (el ? [{ el, box: box(el), label: label || labelOf(el), group }] : []);
    const extras = [...pill.children].filter((e) => e !== more && !STOCK.includes(e.id) && pressable(e)).reverse()
      .map((el) => ({ el, box: el, label: labelOf(el), group: 1 }));
    const foreign = [...header.querySelectorAll(".tray-item")]
      .filter((t) => !t.querySelector("#lumen_pomo, .lumen-tray-btn, .lumen-tray-avatar") && t.children.length === 1 && pressable(t.firstElementChild))
      .reverse().map((t) => ({ el: t.firstElementChild, box: t, label: labelOf(t.firstElementChild), group: 3 }));
    const pomo = $("lumen_pomo");
    const timer = pomo && pomo.style.display !== "none" ? one(pomo, timerLabel(pomo), 2) : [];
    const chat = rt && rt.querySelector(".lumen-tray-btn.chat");
    const remote = lt && lt.querySelector(".lumen-tray-btn.remote");
    const focusEl = lt && lt.querySelector(".lumen-tray-btn.focus");
    const avatar = rt && rt.querySelector(".lumen-tray-avatar");
    entries = [];
    const hide = (list) => () => list.forEach((e) => { entries.push(e); e.box.classList.add("lumen-ovf"); root.classList.add("lumen-bar-more"); });
    const cls = (c) => () => root.classList.add(c);
    const late = [
      hide(one($("stats"), null, 0)),
      hide(one($("sync"), null, 0)),
      hide(one($("browse"), null, 0)),
      hide(timer),
      hide(one(focusEl, "Focus", 2)),
      hide(one(remote, null, 2)),
      hide(one($("add"), null, 0)),
      cls("lumen-bar-decksicon"),
      hide(one(avatar, "Profile & Insights", 2)),
      hide(one(chat, "Explain", 2)),
    ];
    if (dock.compact()) {   // the compact dock: icons from the start, other add-ons' links in More, More always there
      ["lumen-bar-trayicons", "lumen-bar-icons", "lumen-bar-decksicon", "lumen-bar-more"].forEach((c) => root.classList.add(c));
      hide([...extras, ...foreign])();
      return [cls("lumen-bar-tight"), ...late];
    }
    return [
      cls("lumen-bar-tight"),
      ...extras.map((e) => hide([e])),
      ...foreign.map((e) => hide([e])),
      cls("lumen-bar-trayicons"),
      cls("lumen-bar-icons"),
      ...late,
    ];
  }

  function timerLabel(pomo) {
    const t = pomo.querySelector(".t");
    return t ? `Study timer (${t.textContent} left)` : "Study timer";
  }

  // The row fits when its last box ends inside the window (the side trays never shrink below their content, and
  // the row starts at the left edge, so anything that doesn't fit pushes the right tray out past the right edge).
  function fits() {
    const w = header.clientWidth;
    const end = Math.max(rt ? rt.getBoundingClientRect().right : 0, pill.getBoundingClientRect().right);
    return end <= w + 0.5 && header.scrollWidth <= w + 0.5;
  }

  // probe: only lay the row out (the dock measuring another shape mid-drag); it stays in measuring mode
  function fit(probe) {
    queued = false;
    if (!more && !prepare()) return;
    root.classList.add("lumen-dock-measure");   // (measured where the layout puts things, not where they are mid-move)
    header.querySelectorAll(".lumen-ovf").forEach((e) => e.classList.remove("lumen-ovf"));
    root.classList.remove(...STATES);
    const steps = plan();
    for (let i = 0; i < steps.length && !fits(); i++) steps[i]();
    if (probe === true) return;
    root.classList.remove("lumen-dock-measure");
    entries.sort((a, b) => a.group - b.group || order(a.el) - order(b.el));
    // icon-only links say what they are when you hover
    const iconic = root.classList.contains("lumen-bar-icons");
    STOCK.forEach((id) => {
      const a = $(id); if (!a || a.dataset.lumenTip === undefined) return;
      const iconOnly = id === "decks" ? root.classList.contains("lumen-bar-decksicon") : iconic;
      const tip = a.dataset.lumenTip;
      a.title = iconOnly ? `${a.getAttribute("aria-label")}${tip ? " · " + tip : ""}` : tip;
    });
    more.setAttribute("aria-label", `More: ${entries.map((e) => e.label).concat("top bar options").join(", ")}`);
    syncDot();
    // the Timer chip draws its progress outline at its size when it was last drawn: redraw it if that changed
    const pomo = $("lumen_pomo"), edge = pomo && pomo.querySelector(".pomo-edge");
    if (edge && shown(pomo) && pomo.offsetWidth && (Math.abs(+edge.getAttribute("width") - pomo.offsetWidth) > 1
        || Math.abs(+edge.getAttribute("height") - pomo.offsetHeight) > 1)) {
      window.lumenCmd && lumenCmd("lumen:pomo:ready");
    }
    glide.relayout();
    // (the hairline between the capsule's items and the side items, when any side item is showing)
    if (rt) rt.classList.toggle("lumen-dock-has", [...rt.querySelectorAll(":scope > .tray-item")].some((t) => shown(t) && t.firstElementChild && shown(t.firstElementChild)));
    dock.laid();
  }

  // ---- The highlight that glides between the capsule's items ----
  // It moves on critically damped springs (Apple's default feel: no overshoot, about a third of a second),
  // integrated each frame from its current position and speed, so pointing somewhere else mid-flight bends the
  // motion instead of restarting it. It appears in place (a quick fade and settle) when the pointer enters the
  // capsule, fades where it is when the pointer leaves, and dips a little while an item is pressed. With reduced
  // motion it is off and each item fades its own highlight instead (lumen.css).
  const glide = (function () {
    const reduce = matchMedia("(prefers-reduced-motion: reduce)");
    const spring = (response) => { const w = 2 * Math.PI / response; return { p: 0, v: 0, t: 0, k: w * w, c: 2 * w }; };
    const S = { x: spring(0.34), w: spring(0.34), o: spring(0.2), s: spring(0.18) };
    let on = false, raf = 0, last = 0, hover = null, focus = null, held = null;
    const item = (t) => (t && t.closest ? t.closest(".toolbar > .hitem") : null);
    const usable = (el) => !!el && el.isConnected && pill.contains(el) && shown(el) && el.offsetWidth > 0;

    function step(now) {
      const dt = Math.min(0.05, last ? (now - last) / 1000 : 1 / 60);
      last = now;
      let moving = false;
      for (const k in S) {
        const sp = S[k];
        for (let left = dt; left > 1e-6; left -= 1 / 240) {   // small steps: stable at any frame rate
          const h = Math.min(left, 1 / 240);
          sp.v += (-sp.k * (sp.p - sp.t) - sp.c * sp.v) * h;
          sp.p += sp.v * h;
        }
        if (Math.abs(sp.p - sp.t) < 0.002 && Math.abs(sp.v) < 0.02) { sp.p = sp.t; sp.v = 0; } else moving = true;
      }
      paint();
      raf = moving ? requestAnimationFrame(step) : 0;
      if (!moving) last = 0;
    }
    function paint() {
      const st = pill.style;
      st.setProperty("--gx", S.x.p.toFixed(2));
      st.setProperty("--gw", Math.max(0, S.w.p).toFixed(2));
      st.setProperty("--go", Math.min(1, Math.max(0, S.o.p)).toFixed(3));
      st.setProperty("--gs", S.s.p.toFixed(4));
    }
    const run = () => { if (!raf) { last = 0; raf = requestAnimationFrame(step); } };
    const snap = (sp, v) => { sp.p = sp.t = v; sp.v = 0; };

    // where the highlight should be now: the held item (More while its menu is open), the pointer's, the focused one
    function update(instant) {
      if (!on) return;
      const el = [held, hover, focus].find(usable);
      if (!el) { S.o.t = 0; S.s.t = 1; run(); return; }
      const x = el.offsetLeft, w = el.offsetWidth;
      if (instant || S.o.p < 0.05) {   // appearing: where it is, settling in from a touch smaller
        snap(S.x, x); snap(S.w, w);
        if (!instant) { S.s.p = Math.min(S.s.p, 0.9); }
      } else { S.x.t = x; S.w.t = w; }
      S.o.t = 1;
      if (!el.matches(":active")) S.s.t = 1;
      instant ? (snap(S.o, 1), paint()) : run();
    }

    function set(enable) {
      on = enable;
      root.classList.toggle("lumen-glide", on);
      if (!on) { cancelAnimationFrame(raf); raf = 0; for (const k in S) snap(S[k], k === "s" ? 1 : 0); paint(); }
    }

    return {
      attach() {
        snap(S.s, 1);
        paint();
        set(!reduce.matches);
        (reduce.addEventListener ? reduce.addEventListener.bind(reduce, "change") : reduce.addListener.bind(reduce))(() => set(!reduce.matches));
        pill.addEventListener("pointerover", (e) => { const el = item(e.target); if (el) { hover = el; update(); } });
        pill.addEventListener("pointerleave", () => { hover = null; update(); });
        pill.addEventListener("pointerdown", (e) => {   // pressed: the highlight dips with the item, at once
          const el = item(e.target); if (!el || !on) return;
          hover = el; update(); S.s.t = 0.95; run();
        });
        const lift = () => { if (on) { S.s.t = 1; run(); } };
        ["pointerup", "pointercancel"].forEach((t) => pill.addEventListener(t, lift));
        pill.addEventListener("focusin", (e) => { const el = item(e.target); if (el && el.matches(":focus-visible")) { focus = el; update(); } });
        pill.addEventListener("focusout", () => { focus = null; update(); });
      },
      // the layout changed (a responsive step, a link added): follow the item without gliding there
      relayout() { if (on && S.o.t > 0) update(true); },
      hold(el) { held = el; update(); },
      release() { held = null; update(); },
      // the capsule was picked up and moved: the highlight lets go of the item it was pressed on
      reset() { hover = null; if (on) { S.s.t = 1; } update(); },
    };
  })();

  // ---- The dock: where the capsule sits, and the compact form ----
  // Everything here moves on critically damped springs with Apple's reposition response (0.4 s, no overshoot),
  // integrated from the current position and speed, so a change made mid-move (or the capsule caught mid-flight)
  // carries on from what is on screen. Three kinds of spring: the group's offset (the capsule, and in the compact
  // dock the side items with it: what a drag moves), each item's own offset from where the layout puts it, and the
  // glass's two edges. A change is applied to the layout at once (so it is measured, fitted and clickable right
  // away) and the springs start from where everything was on screen, ending at zero offset. Dragging the capsule
  // follows the pointer 1:1, resists past the ends, and on release projects its momentum to pick left, centre or
  // right, then hands its speed to the spring. With reduced motion the new layout fades in instead.
  // The settings are the side and whether the centre is compact too; the shape follows from them (a side is always
  // compact). While you drag, the shape follows where the drag is heading: once the capsule is clearly closer to a
  // place with the other shape (its momentum counts a little, so a quick flick folds it early), it changes shape
  // under your pointer, keeping the point you hold, and only changes back after the pointer has gone a little way.
  const dock = (function () {
    const reduce = matchMedia("(prefers-reduced-motion: reduce)");
    const SIDES = ["left", "centre", "right"];
    let cfg = { compact: false, side: "centre" }, shape = false;   // (shape: compact right now)
    let slab = null, raf = 0, last = 0, busy = false, drag = null, swallow = 0;
    const spring = () => ({ p: 0, v: 0, t: 0 });
    const G = spring(), L = spring(), R = spring(), M = new Map();
    const response = () => 0.4 * Math.min(1, Math.max(0.45, +((window.LUMEN || {}).motion) || 1));   // (Animation speed)
    const springs = () => [G, L, R, ...M.values()];
    const trays = () => [lt, rt].filter(Boolean);
    const tracked = () => [...pill.children, ...trays().flatMap((t) => [...t.querySelectorAll(":scope > .tray-item")])];
    const sideItem = (el) => trays().some((t) => t.contains(el));   // (a side item: Remote, Timer, Explain, your picture)
    const grouped = (el) => el === pill || pill.contains(el) || (shape && trays().some((t) => el === t || t.contains(el)));
    const x0 = () => header.getBoundingClientRect().left;
    const wants = (c) => !!c.compact || c.side !== "centre";   // the shape a dock setting has

    function classes(side = cfg.side) {
      root.classList.toggle("lumen-dock-compact", shape);
      root.classList.toggle("lumen-dock-left", side === "left");
      root.classList.toggle("lumen-dock-right", side === "right");
      root.classList.toggle("lumen-dock-cc", cfg.compact);
    }
    // where the layout puts things (offsets off for the moment of measuring)
    function measure() {
      const on = root.classList.contains("lumen-dock-measure");
      root.classList.add("lumen-dock-measure");
      const h = x0(), pr = pill.getBoundingClientRect();
      let l = pr.left, r = pr.right;
      if (shape) trays().forEach((t) => { const q = t.getBoundingClientRect(); if (q.width) { l = Math.min(l, q.left); r = Math.max(r, q.right); } });
      const items = new Map();
      tracked().forEach((el) => { const b = el.getBoundingClientRect(); if (b.width) items.set(el, b.left - h); });
      if (!on) root.classList.remove("lumen-dock-measure");
      return { pill: pr.left - h, l: l - h, r: r - h, items };
    }
    function paint() {
      const px = (v) => (Math.abs(v) < 0.01 ? "" : `${v.toFixed(2)}px 0`);
      pill.style.translate = px(G.p);
      trays().forEach((t) => { t.style.translate = shape ? px(G.p) : ""; });
      M.forEach((s, el) => { el.style.translate = px(s.p); });
      if (slab) {
        slab.style.translate = `${(L.p + G.p).toFixed(2)}px -50%`;
        slab.style.width = `${Math.max(0, R.p - L.p).toFixed(2)}px`;
      }
    }
    function step(now) {
      const dt = Math.min(0.05, last ? (now - last) / 1000 : 1 / 60);
      last = now;
      const w = 2 * Math.PI / response(), k = w * w, c = 2 * w;   // damping ratio 1
      let moving = false;
      for (const sp of springs()) {
        if (sp === G && drag && drag.on) continue;   // (held by the pointer)
        for (let left = dt; left > 1e-6; left -= 1 / 240) {
          const h = Math.min(left, 1 / 240);
          sp.v += (-k * (sp.p - sp.t) - c * sp.v) * h;
          sp.p += sp.v * h;
        }
        if (Math.abs(sp.p - sp.t) < 0.05 && Math.abs(sp.v) < 2) { sp.p = sp.t; sp.v = 0; } else moving = true;
      }
      paint();
      raf = moving ? requestAnimationFrame(step) : 0;
      if (!moving) { last = 0; M.forEach((s, el) => { if (!el.isConnected) M.delete(el); }); }
    }
    const run = () => { if (!raf) { last = 0; raf = requestAnimationFrame(step); } };
    const rest = () => { springs().forEach((s) => { s.p = s.t; s.v = 0; }); cancelAnimationFrame(raf); raf = 0; last = 0; paint(); };

    // the layout changed on its own (the window, a link added, the Timer starting): the glass follows it at once,
    // unless it is mid-move, when it bends toward the new shape
    function laid() {
      if (busy || !slab) return;
      const m = measure();
      L.t = m.l; R.t = m.r;
      if (!raf) { L.p = L.t; R.p = R.t; paint(); }
    }

    // where each item is on screen now (to start its spring from there)
    function onScreen() {
      const before = new Map(), h = x0();
      tracked().forEach((el) => { if (shown(el) && el.offsetWidth) { const b = el.getBoundingClientRect(); before.set(el, [b.left - h, b.width]); } });
      return before;
    }
    // each item's spring starts where it was on screen (g: the group's offset from here on)
    function carry(m, before, g) {
      m.items.forEach((x, el) => {
        let s = M.get(el);
        if (!s) { s = spring(); M.set(el, s); }
        s.t = 0;
        const b = before.get(el);
        // a side item that gets wider (Remote, Timer and Explain getting their words back) would slide over its
        // neighbours: it materialises where it now goes instead
        const grows = b && sideItem(el) && el.offsetWidth > b[1] + 8;
        if (b && !grows) s.p = b[0] - x - (grouped(el) ? g : 0);
        else {   // it wasn't showing: it appears in its place, growing a little as it fades in
          s.p = 0; s.v = 0;
          // (a side item that grew waits until the capsule, and anything sliding past, has mostly moved out of its way)
          el.animate([{ opacity: 0, scale: 0.8 }, { opacity: 1, scale: 1 }], { duration: 260, delay: grows ? 280 : 0, fill: "backwards", easing: "cubic-bezier(.2,.8,.2,1)" });
        }
      });
    }

    // to a new dock (or back to where it is, after a drag): v is the group's speed in px/s
    function set(next, v) {
      next = { compact: !!next.compact, side: SIDES.includes(next.side) ? next.side : "centre" };
      const animate = !reduce.matches && !!slab;
      const before = animate ? onScreen() : null;
      const sl = L.p + G.p, sr = R.p + G.p, was = pill.getBoundingClientRect().left - x0();
      const changed = wants(next) !== shape || next.side !== cfg.side;
      cfg = next; shape = wants(next);
      classes();
      busy = true;
      try { if (changed) fit(); } finally { busy = false; }
      const m = measure();
      L.t = m.l; R.t = m.r;
      if (!animate) {
        M.forEach((s) => { s.p = s.t = 0; s.v = 0; }); G.t = 0; rest();
        if (changed && slab && reduce.matches) {   // reduced motion: the new layout fades in where it now is
          [slab, pill, ...trays()].forEach((el) => el && el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 220, easing: "ease-out" }));
        }
        return;
      }
      const g = was - m.pill;
      G.p = g; G.t = 0;
      if (typeof v === "number") {   // the throw's speed carries on, but never so much that it sails past where it lands
        const w = 2 * Math.PI / response();
        G.v = v * g < 0 && Math.abs(v) > w * Math.abs(g) ? -w * g : v;
      }
      L.p = sl - g; R.p = sr - g;
      carry(m, before, g);
      paint();
      run();
    }

    // where the dock would be on each side, each in its own shape (for a drag: its ends, and where it lands)
    function spots() {
      const out = {}, keep = cfg.side, was = shape;
      busy = true;
      root.classList.add("lumen-dock-measure");
      try {
        SIDES.forEach((side) => {
          shape = wants({ compact: cfg.compact, side });
          classes(side);
          fit(true);
          const m = measure();
          out[side] = { l: m.l, r: m.r, c: (m.l + m.r) / 2 };
        });
      } finally {
        shape = was; classes(keep);
        fit();   // (as it was)
        busy = false;
      }
      return out;
    }
    const BAND = 80;   // (it never goes more than a short way past an end)
    const band = (o) => (o * BAND * 0.55) / (BAND + 0.55 * Math.abs(o));   // rubber-banding past an end
    const unband = (y) => { y = Math.min(Math.abs(y), BAND * 0.9); return (y * BAND) / (0.55 * (BAND - y)); };
    const project = (v, rate = 0.998) => (v / 1000) * rate / (1 - rate);   // where a throw would come to rest
    // the group's ends, as offsets from where the layout puts it now
    function bounds(dr) {
      const s = Object.values(dr.sp);
      dr.lo = Math.min(...s.map((p) => p.l)) - dr.m.l;
      dr.hi = Math.max(...s.map((p) => p.r)) - dr.m.r;
    }
    // the closest place to x, staying with the current choice unless another is clearly closer
    function nearest(dr, x, keep, slack) {
      let side = keep, best = keep ? Math.abs(dr.sp[keep].c - x) - slack : Infinity;
      SIDES.forEach((s) => { const d = Math.abs(dr.sp[s].c - x); if (d < best - 0.5) { best = d; side = s; } });
      return side;
    }
    function speed(dr) {
      const h = dr.hist, a = h[0], b = h[h.length - 1];
      return h.length > 1 && b[0] > a[0] ? (b[1] - a[1]) / (b[0] - a[0]) * 1000 : 0;
    }

    // mid-drag: the dock takes the other shape under the pointer at px, keeping the point you hold on its glass
    function reshape(c, px) {
      const dr = drag, h = x0(), hx = px - h;
      const animate = !reduce.matches;
      const before = animate ? onScreen() : null;
      const vl = L.p + G.p, vr = R.p + G.p;
      const f = vr - vl > 1 ? Math.min(0.92, Math.max(0.08, (hx - vl) / (vr - vl))) : 0.5;
      shape = c;
      classes();
      busy = true;
      try { fit(); } finally { busy = false; }
      const m = measure();
      dr.m = m; bounds(dr);
      L.t = m.l; R.t = m.r;
      let g = hx - f * (m.r - m.l) - m.l, raw = g;   // (the pointer keeps its place on the glass)
      if (g > dr.hi) { const y = Math.min(g - dr.hi, BAND * 0.9); g = dr.hi + y; raw = dr.hi + unband(y); }
      else if (g < dr.lo) { const y = Math.min(dr.lo - g, BAND * 0.9); g = dr.lo - y; raw = dr.lo - unband(y); }
      G.p = G.t = g; G.v = 0;
      dr.g0 = raw; dr.base = px; dr.flip = px;
      if (!animate) {   // reduced motion: the new shape fades in under the pointer
        M.forEach((s) => { s.p = s.t = 0; s.v = 0; });
        L.p = L.t; R.p = R.t;
        [slab, pill, ...trays()].forEach((el) => el && el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 200, easing: "ease-out" }));
        paint();
        return;
      }
      L.p = vl - g; R.p = vr - g;
      carry(m, before, g);
      paint();
      run();
    }

    function inDock(t) {
      return !!t && !!t.closest && (pill.contains(t) || (shape && sideItem(t)));
    }
    function down(e) {
      if (e.button !== 0 || !inDock(e.target)) return;
      drag = { id: e.pointerId, x: e.clientX, on: false, hist: [[e.timeStamp, e.clientX]] };
    }
    function move(e) {
      if (!drag || e.pointerId !== drag.id) return;
      if (!drag.on) {
        if (Math.abs(e.clientX - drag.x) < 10) return;   // a tap until it has clearly moved
        const sp = spots();
        Object.assign(drag, { on: true, base: e.clientX, g0: G.p, sp, m: measure(), hist: [], heading: cfg.side, flip: null });
        bounds(drag);
        G.v = 0;   // caught where it is
        try { header.setPointerCapture(e.pointerId); } catch (err) { /* (already released) */ }
        root.classList.add("lumen-dock-drag");
        glide.reset();
      }
      const dr = drag;
      const raw = dr.g0 + e.clientX - dr.base;
      G.p = G.t = raw < dr.lo ? dr.lo - band(dr.lo - raw) : raw > dr.hi ? dr.hi + band(raw - dr.hi) : raw;
      dr.hist.push([e.timeStamp, e.clientX]);
      while (dr.hist.length > 2 && e.timeStamp - dr.hist[0][0] > 100) dr.hist.shift();
      // where it is heading (where the pointer has taken it, not where the rubber band holds it, plus a short
      // projection of its speed), and the shape it takes there
      const v = speed(dr), at = (dr.m.l + dr.m.r) / 2 + raw + project(v, 0.99);
      dr.heading = nearest(dr, at, dr.heading, 24);
      const c = wants({ compact: cfg.compact, side: dr.heading });
      // (it unfolds only where a throw from here would also come to rest: swept across the centre on the way to the
      // other side, it stays folded)
      const stays = c || wants({ compact: cfg.compact, side: nearest(dr, at - project(v, 0.99) + project(v), null, 0) }) === c;
      if (c !== shape && stays && (dr.flip === null || Math.abs(e.clientX - dr.flip) > 36)) reshape(c, e.clientX);
      else paint();
      if (raf === 0 && springs().some((s) => s !== G && (s.p !== s.t || s.v))) run();
    }
    function up(e) {
      if (!drag || e.pointerId !== drag.id) return;
      const dr = drag; drag = null;
      if (!dr.on) return;
      root.classList.remove("lumen-dock-drag");
      swallow = e.timeStamp;   // (the click that ends a drag presses nothing)
      if (e.type !== "pointerup") { set(cfg, 0); return; }
      const b = dr.hist[dr.hist.length - 1];
      const v = b && e.timeStamp - b[0] < 80 ? speed(dr) : 0;
      const land = (dr.m.l + dr.m.r) / 2 + G.p + project(v);
      const side = nearest(dr, land, null, 0);
      const changed = side !== cfg.side;
      set({ compact: cfg.compact, side }, v);
      if (changed && window.lumenCmd) lumenCmd("lumen:bar:dock:" + JSON.stringify(cfg));
    }

    return {
      compact: () => shape,
      config: () => ({ ...cfg }),
      attach() {
        // as you left it (topbar.py marks the page before it paints)
        cfg = {
          compact: root.classList.contains("lumen-dock-cc"),
          side: root.classList.contains("lumen-dock-left") ? "left" : root.classList.contains("lumen-dock-right") ? "right" : "centre",
        };
        shape = wants(cfg);
        slab = document.createElement("div");
        slab.className = "lumen-dock";
        slab.setAttribute("aria-hidden", "true");
        header.prepend(slab);
        classes();
        root.classList.add("lumen-dock-on");
        header.addEventListener("pointerdown", down);
        header.addEventListener("pointermove", move);
        header.addEventListener("pointerup", up);
        header.addEventListener("pointercancel", up);
        header.addEventListener("lostpointercapture", (e) => { if (drag && drag.on) up(e); });
        // the glass stays on the capsule whatever changes its size (a sync starting, the Timer's digits)
        const ro = new ResizeObserver(() => laid());
        ro.observe(pill); trays().forEach((t) => ro.observe(t));
        header.addEventListener("dragstart", (e) => e.preventDefault());   // (links would start a native drag)
        header.addEventListener("click", (e) => {
          if (swallow && e.timeStamp - swallow < 400) { e.preventDefault(); e.stopPropagation(); }
          swallow = 0;
        }, true);
        header.addEventListener("contextmenu", (e) => {   // right-click anywhere on the bar: the dock settings
          e.preventDefault();
          if (window.lumenCmd) lumenCmd("lumen:bar:more:" + JSON.stringify({ l: e.clientX, r: e.clientX, y: e.clientY, w: innerWidth, kb: e.button !== 2, items: [], dock: true }));
        });
      },
      laid,
      set,
    };
  })();
  const all = () => [...document.querySelectorAll(".toolbar > *, .tray-item > *")];
  const order = (el) => all().indexOf(el);
  const schedule = () => { if (!queued) { queued = true; requestAnimationFrame(fit); } };

  // a sync waiting to happen still shows when Sync itself is in More
  function syncDot() {
    const s = $("sync");
    const hidden = s && s.classList.contains("lumen-ovf");
    more.classList.toggle("sync-normal", !!hidden && s.classList.contains("normal-sync"));
    more.classList.toggle("sync-full", !!hidden && s.classList.contains("full-sync"));
  }

  function open(kb) {
    if (Date.now() - closedAt < 300) return;   // (the click that just closed it)
    const r = more.getBoundingClientRect();
    const items = [];
    let g = entries.length ? entries[0].group : 0;
    entries.forEach((e, i) => {
      if (e.group !== g) { items.push({ sep: true }); g = e.group; }
      if (e.el.classList.contains("remote")) {   // Remote: its two choices as items of their own (topbar.py words them)
        items.push({ remote: "phone", label: "Phone remote" }, { remote: "physical", label: "Physical remote" });
        return;
      }
      if (e.el.classList.contains("focus")) {   // Focus: a checkable item (topbar.py checks it from the setting)
        items.push({ focus: true, label: "Focus", on: e.el.classList.contains("lit") });
        return;
      }
      let label = e.el.id === "lumen_pomo" ? timerLabel(e.el) : e.label;
      if (e.el.id === "sync") label += e.el.classList.contains("full-sync") ? " (full sync needed)" : e.el.classList.contains("normal-sync") ? " (changes to sync)" : "";
      items.push({ i, label });
    });
    more.setAttribute("aria-expanded", "true");
    more.classList.add("open");
    glide.hold(more);
    window.lumenCmd && lumenCmd("lumen:bar:more:" + JSON.stringify({ l: r.left, r: r.right, y: r.bottom, w: innerWidth, kb: !!kb, items, dock: true }));
  }

  // ---- The Focus button (topbar.py draws it right of Remote; focus.py saves it) ----
  // One click turns Focus on or off. The moon fills (on) or empties (off) on a critically damped spring, no
  // overshoot, starting the moment it's pressed, while the moon dips a touch with the press. Let go somewhere
  // else (or start dragging the dock) and it springs back from wherever it got to. The click shows the new state
  // at once and tells Lumen; Lumen answers with what it saved (lumenBar.focus), which is also how Tools > Lumen
  // and Cmd+K move the button. With reduced motion the fill simply cross-fades (lumen.css).
  const focusBtn = (function () {
    const reduce = matchMedia("(prefers-reduced-motion: reduce)");
    const F = { p: 0, v: 0, t: 0, r: 0.3 }, S = { p: 1, v: 0, t: 1, r: 0.18 };   // the fill, the moon's scale
    let el = null, on = false, raf = 0, last = 0, pressed = false, undo = 0;
    const btn = () => (el && el.isConnected ? el : (el = document.querySelector(".lumen-tray-btn.focus")));
    function paint() {
      const b = btn(); if (!b) return;
      b.style.setProperty("--fm", Math.min(1, Math.max(0, F.p)).toFixed(3));
      b.style.setProperty("--fs", S.p.toFixed(4));
    }
    function step(now) {
      const dt = Math.min(0.05, last ? (now - last) / 1000 : 1 / 60);
      last = now;
      let moving = false;
      for (const sp of [F, S]) {
        const w = 2 * Math.PI / sp.r, k = w * w, c = 2 * w;   // damping ratio 1
        for (let left = dt; left > 1e-6; left -= 1 / 240) {
          const h = Math.min(left, 1 / 240);
          sp.v += (-k * (sp.p - sp.t) - c * sp.v) * h;
          sp.p += sp.v * h;
        }
        if (Math.abs(sp.p - sp.t) < 0.002 && Math.abs(sp.v) < 0.02) { sp.p = sp.t; sp.v = 0; } else moving = true;
      }
      paint();
      raf = moving ? requestAnimationFrame(step) : 0;
      if (!moving) last = 0;
    }
    function run() {
      if (reduce.matches) {   // (no spring: the fill cross-fades, the moon keeps its size)
        cancelAnimationFrame(raf); raf = 0; last = 0;
        F.p = F.t; F.v = 0; S.p = S.t = 1; S.v = 0; paint(); return;
      }
      if (!raf) { last = 0; raf = requestAnimationFrame(step); }
    }
    function show(st) {
      const b = btn(); if (!b) return;
      on = !!st.on;
      b.classList.toggle("lit", on);
      b.setAttribute("aria-pressed", on ? "true" : "false");
      if (st.tip) b.title = st.tip;
      if (!pressed) F.t = on ? 1 : 0;
      run();
    }
    function release() {   // the press ended without a click (let go elsewhere, or a drag took over): back to as it is
      if (!pressed) return;
      pressed = false; F.t = on ? 1 : 0; S.t = 1; run();
    }
    return {
      attach() {
        const b = btn(); if (!b) return;
        on = b.classList.contains("lit");
        F.p = F.t = on ? 1 : 0; S.p = S.t = 1; paint();
        b.addEventListener("pointerdown", (e) => {
          if (e.button !== 0) return;
          pressed = true; clearTimeout(undo);
          F.t = on ? 0 : 1; S.t = 0.84; run();   // it answers on the press: the moon starts filling (or emptying)
        });
        // (on the window: a drag of the dock captures the pointer, so the button may never hear the release)
        addEventListener("pointerup", () => {
          if (!pressed) return;
          S.t = 1; run(); clearTimeout(undo); undo = setTimeout(release, 80);   // the click, if any, comes first
        }, true);
        addEventListener("pointercancel", release, true);
        b.addEventListener("pointerleave", release);
      },
      click(b, e) {
        if (e) e.preventDefault();
        el = b || el;
        clearTimeout(undo);
        pressed = false;
        show({ on: !on });
        S.t = 1; run();
        if (window.lumenCmd) lumenCmd("lumen:bar:focus:" + (on ? 1 : 0));
      },
      show,
      get on() { return on; },
    };
  })();

  window.lumenBar = {
    fit,
    // Focus was turned on or off (here, in Tools > Lumen or Cmd+K): {on, tip}
    focus(st) { focusBtn.show(typeof st === "object" && st ? st : { on: !!st }); },
    focusClick(b, e) { focusBtn.click(b, e); return false; },
    // the dock settings changed (Customize, the More menu): move there
    dock(c) { if (more) dock.set({ ...dock.config(), ...(c || {}) }); },
    activate(i) { const e = entries[i]; if (e && e.el.isConnected) e.el.click(); },
    closed() { closedAt = Date.now(); more.setAttribute("aria-expanded", "false"); more.classList.remove("open"); glide.release(); },
    // the page under the bar has a colour of its own (a card whose template sets its background): the bar takes
    // it too, so there is no band above the card ("" goes back to the theme's own background)
    under(color) {
      root.style.setProperty("--l-under", color || "transparent");
      root.classList.toggle("lumen-under", !!color);
    },
  };

  function start() {
    if (!prepare()) return;
    focusBtn.attach();
    fit();
    // the window or Explain changes the width; the Timer ticking, a sync starting or another add-on changes content
    const ro = new ResizeObserver(schedule);
    ro.observe(header);
    const watch = () => header.querySelectorAll(".tray-item, #lumen_pomo, #sync").forEach((e) => ro.observe(e));
    watch();
    const pomo = $("lumen_pomo");   // (it redraws itself every second while running: its size is watched above)
    new MutationObserver((ms) => { if (ms.some((m) => !(pomo && pomo.contains(m.target)))) { watch(); schedule(); } })
      .observe(header, { childList: true, subtree: true });
    const s = $("sync");
    if (s) new MutationObserver(syncDot).observe(s, { attributes: true, attributeFilter: ["class"] });
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(schedule);
  }
  // after Anki's own toolbar script has moved older add-ons' buttons into the tray (it runs on DOMContentLoaded too)
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => requestAnimationFrame(start));
  else requestAnimationFrame(start);
})();
