/* Home screen decks: two views, switchable from the card header:

   Folders (drill-down)
     click a folder anywhere ...... open it (see its subdecks)
     click a deck (no subdecks) ... study it
     inside a folder, the header shows its totals and a big "Study all"
   List (Anki-style tree)
     ▸ expands/collapses in place (uses Anki's own collapsed state)
     click a row .................. study it

   All, right of the counts: ☆ favorite (pinned on top, also in Browse ▸ Tags) · ⏸ suspend or unsuspend
   every card in the deck (a mixed deck asks which) · ⚙ Anki's deck menu (Lumen adds "Schedule…" and the Cram items to it: takebreak.py).

   Order (the Sort pull-down in the header, saved as deck_sort):
     Name ........... each level by the deck's own name, numbers by value (9 before 10)
     Custom order ... drag a deck by the top or bottom quarter of another row to put it before
                      or after (deck_order); the middle of a row still moves it inside.
                      Alt+↑/↓ on a focused row moves it too. Anki's deck names never change. */
(function () {
  const I = {
    deck: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><rect x="4" y="3" width="13" height="17" rx="2"/><path d="M8 3v17"/></svg>',
    folder: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M3 6.5A1.5 1.5 0 0 1 4.5 5H9l2 2.5h8.5A1.5 1.5 0 0 1 21 9v9.5a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 18.5z"/></svg>',
    filtered: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 5h16l-6 7.5V19l-4 1.5v-8z"/></svg>',
    chev: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M9 5l7 7-7 7"/></svg>',
    back: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M15 5l-7 7 7 7"/></svg>',
    gear: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"><path d="M18.67 10.23 L21.07 10.44 L21.07 13.56 L18.67 13.77 L17.97 15.46 L19.51 17.31 L17.31 19.51 L15.46 17.97 L13.77 18.67 L13.56 21.07 L10.44 21.07 L10.23 18.67 L8.54 17.97 L6.69 19.51 L4.49 17.31 L6.03 15.46 L5.33 13.77 L2.93 13.56 L2.93 10.44 L5.33 10.23 L6.03 8.54 L4.49 6.69 L6.69 4.49 L8.54 6.03 L10.23 5.33 L10.44 2.93 L13.56 2.93 L13.77 5.33 L15.46 6.03 L17.31 4.49 L19.51 6.69 L17.97 8.54Z"/><circle cx="12" cy="12" r="2.6"/></svg>',
    star: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 3.2l2.6 5.5 6 .8-4.4 4.2 1.1 6-5.3-2.9-5.3 2.9 1.1-6L3.4 9.5l6-.8z"/></svg>',
    starO: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M12 3.2l2.6 5.5 6 .8-4.4 4.2 1.1 6-5.3-2.9-5.3 2.9 1.1-6L3.4 9.5l6-.8z"/></svg>',
    play: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5.5v13a1 1 0 0 0 1.5.86l10.4-6.5a1 1 0 0 0 0-1.72L9.5 4.64A1 1 0 0 0 8 5.5z"/></svg>',
    vFolders: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="3"/><path d="M9 4v16"/></svg>',
    plus: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>',
    vClassic: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M9 9v11"/></svg>',
    pause: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><circle cx="12" cy="12" r="8.6"/><path d="M10 8.8v6.4M14 8.8v6.4" stroke-linecap="round" stroke-width="2.1"/></svg>',
    paused: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 2.9a9.1 9.1 0 1 1 0 18.2 9.1 9.1 0 0 1 0-18.2Zm-2 5.4a1 1 0 0 0-1 1v5.4a1 1 0 0 0 2 0V9.3a1 1 0 0 0-1-1Zm4 0a1 1 0 0 0-1 1v5.4a1 1 0 0 0 2 0V9.3a1 1 0 0 0-1-1Z"/></svg>',
    sort: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 6.5h9M4 12h6M4 17.5h3"/><path d="M17.5 5v14M14.5 16l3 3 3-3"/></svg>',
    down: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M7 10l5 5 5-5"/></svg>',
    check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>',
    importF: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4v10.5M7.5 10 12 14.5 16.5 10"/><path d="M4.5 14.5v3.5A1.5 1.5 0 0 0 6 19.5h12a1.5 1.5 0 0 0 1.5-1.5v-3.5"/></svg>',
    globe: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c2.3 2.4 3.5 5.2 3.5 8.5s-1.2 6.1-3.5 8.5c-2.3-2.4-3.5-5.2-3.5-8.5s1.2-6.1 3.5-8.5z"/></svg>',
    ext: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M8 16 16 8M9.5 8H16v6.5"/></svg>',
    vList: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 6h16M8 12h12M8 18h12M4 12h.01M4 18h.01"/></svg>',
  };
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const ms = (x) => (window.lumenMs || ((v) => v))(x);

  /* Natural order: characters compare as Anki compares them (case-insensitive, by code point, so
     AnKing's "#" and "^" marks keep their places) and runs of digits compare by value, so
     1, 2, 9, 10, 11. dashboard.py has the same comparison (_nat_key): keep the two in step. */
  const natKeys = new Map();
  function natKey(s) {
    let k = natKeys.get(s);
    if (!k) {
      k = (String(s).match(/[0-9]+|[\s\S]/gu) || []).map((t) => /^[0-9]/.test(t)
        ? [48, t.replace(/^0+/, ""), t.length] : [t.toLowerCase().codePointAt(0), "", 0]);
      natKeys.set(s, k);
    }
    return k;
  }
  function natCmp(a, b) {
    const A = natKey(a), B = natKey(b);
    for (let i = 0; i < A.length && i < B.length; i++) {
      const x = A[i], y = B[i];
      if (x[0] !== y[0]) return x[0] - y[0];
      if (x[1] !== y[1]) return x[1].length - y[1].length || (x[1] < y[1] ? -1 : 1);
      if (x[2] !== y[2]) return x[2] - y[2];
    }
    return A.length - B.length;
  }
  let knownSort = null;   // the Sort choice, remembered between redraws of the home screen
  let closeSort = null;   // closes the open Sort menu (and its listeners), from any redraw

  /* Critically damped spring (no overshoot) as keyframes: from an offset back to rest. */
  function springBack(dx, dy) {
    const f = [], w = 15, n = 24, T = 0.42;
    for (let i = 0; i <= n; i++) {
      const t = (i / n) * T, k = i === n ? 0 : (1 + w * t) * Math.exp(-w * t);
      f.push({ transform: `translate(${dx * k}px, ${dy * k}px)` });
    }
    return f;
  }

  /* ---------- + New: a small glass menu that grows out of the + button ----------
     New deck · New folder · New filtered deck… · Import a file… · Browse shared decks
     New deck and New folder turn the same surface into a little sheet (name, where it goes, live checks).
     It lives on the page, not in one drawing of the deck list, so a redraw while you're typing keeps it. */
  let NC = null;      // the deck list on screen now (set by every drawing)
  let newUI = null;   // the open menu or sheet
  /* Critically damped spring (Apple's damping 1.0: no overshoot) sampled into keyframes. `make(p)` gets
     progress 0 → 1; response is roughly how long it takes to get there, in seconds. */
  function springFrames(response, make, n = 30) {
    const w = (2 * Math.PI) / response, T = response * 1.25, frames = [];
    for (let i = 0; i <= n; i++) {
      const t = (i / n) * T;
      frames.push(make(i === n ? 1 : 1 - (1 + w * t) * Math.exp(-w * t)));
    }
    return { frames, duration: ms(T * 1000) };
  }
  const lerp = (a, b, p) => a + (b - a) * p;
  const NEW_ITEMS = [
    ["deck", "New deck"], ["folder", "New folder"], "-", ["filtered", "New filtered deck…"], "-",
    ["import", "Import a file…"], ["shared", "Browse shared decks"],
  ];
  function newMenuHTML() {
    const at = NC.at(), ic = { deck: I.deck, folder: I.folder, filtered: I.filtered, import: I.importF, shared: I.globe };
    return NEW_ITEMS.map((it) => it === "-" ? `<div class="dn-menu-sep" role="separator"></div>` :
      `<button class="dn-ni" role="menuitem" data-new="${it[0]}"><span class="vi">${ic[it[0]]}</span><span class="lb">${it[1]}</span>${
        it[0] === "filtered" && at ? `<span class="sub" title="Starts with the cards in ${esc(at.full.split("::").join(" › "))}">${esc(at.name)}</span>`
        : it[0] === "shared" ? `<span class="sub ext" aria-label="(opens AnkiWeb)">${I.ext}</span>` : ""}</button>`).join("");
  }
  // where the surface sits: under its button, right edges lined up (or centred under a centred button)
  // Below the button, or above it when there isn't room for the sheet below (chosen once, so it never jumps).
  function newBox(ui, w) {
    const r = ui.btn.getBoundingClientRect(), cw = document.documentElement.clientWidth, ch = document.documentElement.clientHeight;
    if (!ui.side) ui.side = ch - r.bottom >= 340 || ch - r.bottom >= r.top ? "below" : "above";
    let left = ui.align === "center" ? r.left + r.width / 2 - w / 2 : r.right - w;
    left = Math.max(8, Math.min(left, cw - w - 8));
    return { left: left + scrollX, top: r.bottom + 6 + scrollY, bottom: ch - r.top + 6 - scrollY, ox: r.left + r.width / 2 - left,
      oy: ui.side === "below" ? "-6px" : "calc(100% + 6px)" };
  }
  function placeNew(ui) {
    const el = ui.el, b = newBox(ui, el.offsetWidth);
    el.style.left = b.left + "px";
    if (ui.side === "below") { el.style.top = b.top + "px"; el.style.bottom = ""; }
    else { el.style.bottom = b.bottom + "px"; el.style.top = ""; }   // (grows upward)
    el.style.transformOrigin = `${b.ox}px ${b.oy}`;   // grows out of the button, and shrinks back into it
  }
  function openNew(btn, opts = {}) {
    if (newUI) {
      if (!opts.kind && newUI.btn === btn) { toggleNew(newUI); return; }   // a second press closes it; a press while it closes brings it back
      closeNew(newUI, { instant: true, refocus: false });
    }
    if (closeSort) closeSort(false);
    document.querySelectorAll(".dn-menu").forEach((m) => m.remove());
    const el = document.createElement("div");
    el.className = "dn-newm";
    document.body.appendChild(el);
    const ui = newUI = { el, btn, align: opts.align || "right", stage: "menu", closing: false, anim: null };
    if (opts.kind) sheetStage(ui, opts.kind, { parent: opts.parent, still: true });
    else {
      el.setAttribute("role", "menu"); el.setAttribute("aria-label", "New");
      el.innerHTML = newMenuHTML();
    }
    placeNew(ui);
    btn.setAttribute("aria-expanded", "true");
    // grows out of the + button on a spring; reduced motion: a plain fade
    const s = reduce ? { frames: [{ opacity: 0 }, { opacity: 1 }], duration: ms(160) }
      : springFrames(0.34, (p) => ({ opacity: Math.min(1, p * 1.7), transform: `translateY(${lerp(-6, 0, p)}px) scale(${lerp(0.86, 1, p)})` }));
    ui.anim = el.animate(s.frames, { duration: s.duration, easing: "linear", fill: "both" });
    ui.anim.onfinish = () => { if (ui.closing) finishNew(ui); };
    ui.away = (e) => { if (!el.contains(e.target) && !ui.btn.contains(e.target)) closeNew(ui, { refocus: false }); };
    ui.keys = (e) => newKeys(ui, e);
    document.addEventListener("pointerdown", ui.away, true);
    document.addEventListener("keydown", ui.keys, true);
    el.addEventListener("click", (e) => newClick(ui, e));
    if (ui.stage === "menu") el.querySelector(".dn-ni").focus({ preventScroll: true });
  }
  // closing plays the opening backwards, from wherever it is now: press + again mid-way and it comes back
  function closeNew(ui, { refocus = true, instant = false } = {}) {
    if (ui.closing) return;
    ui.closing = true; ui.refocus = refocus;
    ui.el.style.pointerEvents = "none";
    if (ui.btn.isConnected) ui.btn.setAttribute("aria-expanded", "false");
    if (instant || !ui.anim) { finishNew(ui); return; }
    ui.anim.playbackRate = reduce ? 1 : 1.5;
    ui.anim.reverse();
  }
  function toggleNew(ui) {
    if (!ui.closing) { closeNew(ui); return; }
    ui.closing = false; ui.el.style.pointerEvents = "";
    ui.btn.setAttribute("aria-expanded", "true");
    ui.anim.playbackRate = 1; ui.anim.play();
  }
  function finishNew(ui) {
    document.removeEventListener("pointerdown", ui.away, true);
    document.removeEventListener("keydown", ui.keys, true);
    ui.el.remove();
    if (newUI === ui) newUI = null;
    if (ui.refocus && ui.btn.isConnected) ui.btn.focus({ preventScroll: true });
  }
  function newClick(ui, e) {
    const b = e.target.closest("[data-new]");
    if (b) {
      const k = b.dataset.new, at = NC.at();
      if (k === "deck" || k === "folder") { sheetStage(ui, k); return; }
      closeNew(ui, { refocus: false });
      if (k === "filtered") pycmd(`lumen:decknav:filtered:${NC.data.code || ""}:${at ? at.id : ""}`);
      else pycmd(k);   // "import" and "shared": Anki's own deck-list actions
      return;
    }
    if (e.target.closest("[data-x]")) closeNew(ui);
    else if (e.target.closest("[data-ok]")) submitNew(ui);
  }
  function newKeys(ui, e) {
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); closeNew(ui); return; }
    if (ui.stage === "menu") {
      const items = [...ui.el.querySelectorAll(".dn-ni")], i = items.indexOf(document.activeElement);
      let j = -1;
      if (e.key === "ArrowDown") j = (i + 1) % items.length;
      else if (e.key === "ArrowUp") j = (i - 1 + items.length) % items.length;
      else if (e.key === "Home") j = 0;
      else if (e.key === "End") j = items.length - 1;
      else if (e.key === "Tab") { closeNew(ui, { refocus: false }); return; }
      if (j >= 0) { e.preventDefault(); e.stopPropagation(); items[j].focus({ preventScroll: true }); }
      return;
    }
    if (e.key === "Tab") {   // the sheet keeps focus inside it until it's done
      const f = [...ui.el.querySelectorAll("input, select, button:not([disabled])")], i = f.indexOf(document.activeElement);
      if (e.shiftKey ? i <= 0 : i === f.length - 1) { e.preventDefault(); f[e.shiftKey ? f.length - 1 : 0].focus(); }
    } else if (e.key === "Enter" && e.target.id === "dn-nm") { e.preventDefault(); submitNew(ui); }
  }

  /* the sheet: the menu's surface grows into it (same anchor), so it reads as one thing changing shape */
  function pickerHTML(sel) {
    let h = `<option value="">All Decks (top level)</option>`;
    (function walk(list) {
      for (const x of list) {
        if (x.filtered) continue;
        h += `<option value="${x.id}"${x.id === sel ? " selected" : ""}>${" ".repeat(x.depth)}${esc(x.name)}</option>`;
        walk(x.kids);
      }
    })(NC.data.decks);
    return h;
  }
  function sheetStage(ui, kind, opts = {}) {
    const el = ui.el, w0 = el.offsetWidth, h0 = el.offsetHeight, l0 = parseFloat(el.style.left) || 0, o0 = el.style.transformOrigin;
    const at = NC.at(), parent = opts.parent !== undefined ? opts.parent : (NC.mode() === "folders" && at ? at.id : null);
    ui.stage = "sheet"; ui.kind = kind;
    el.setAttribute("role", "dialog"); el.setAttribute("aria-modal", "false");
    el.setAttribute("aria-label", kind === "folder" ? "New folder" : "New deck");
    el.classList.add("sheet");
    el.innerHTML = `<div class="dn-sheet">
      <div class="dn-sh-h"><span class="dn-ic${kind === "folder" ? " f" : ""}">${kind === "folder" ? I.folder : I.deck}</span>${kind === "folder" ? "New folder" : "New deck"}</div>
      <input id="dn-nm" type="text" maxlength="200" placeholder="${kind === "folder" ? "Folder name" : "Deck name"}" autocomplete="off" spellcheck="false" aria-label="Name" aria-describedby="dn-msg">
      <div class="dn-msg" id="dn-msg" aria-live="polite"></div>
      <label class="dn-sh-l" for="dn-in">Put it in</label>
      <div class="dn-sel"><select id="dn-in">${pickerHTML(parent)}</select>${I.down}</div>
      ${kind === "folder" ? `<p class="dn-sh-f">A folder keeps decks together. It starts empty: make decks in it with +, or drag decks onto it.</p>` : ""}
      <div class="dn-pop-b"><button data-x>Cancel</button><button class="main" data-ok>Create</button></div>
    </div>`;
    const name = el.querySelector("#dn-nm"), pick = el.querySelector("#dn-in");
    name.addEventListener("input", () => checkNew(ui));
    pick.addEventListener("change", () => checkNew(ui));
    ui.quiet = true; checkNew(ui); ui.quiet = false;   // (the surface's own change of shape comes next)
    if (!opts.still && !reduce) {
      const w1 = el.offsetWidth, h1 = el.offsetHeight, b = newBox(ui, w1);
      const lA = l0, lB = b.left, oA = parseFloat(o0) || b.ox;
      placeNew(ui);
      el.style.overflow = "hidden";
      const s = springFrames(0.4, (p) => ({ width: lerp(w0, w1, p) + "px", height: lerp(h0, h1, p) + "px",
        left: lerp(lA, lB, p) + "px", transformOrigin: `${lerp(oA, b.ox, p)}px ${b.oy}` }));
      ui.size = el.animate(s.frames, { duration: s.duration, easing: "linear" });
      ui.size.onfinish = () => { el.style.overflow = ""; ui.size = null; };
      el.querySelector(".dn-sheet").animate([{ opacity: 0, transform: "translateY(-3px)" }, { opacity: 1, transform: "none" }],
        { duration: ms(240), easing: "cubic-bezier(.2,.8,.2,1)" });
    } else placeNew(ui);
    name.focus({ preventScroll: true });
  }
  /* Live checks, as you type: an empty name, a name that's taken, "::" (which makes levels), a filtered deck
     (which can't hold decks). Below the name: where it will go, or what's wrong. Anki compares names
     ignoring case, so the checks do too; Lumen checks again before it creates anything. */
  function checkNew(ui) {
    const el = ui.el, raw = el.querySelector("#dn-nm").value, pid = el.querySelector("#dn-in").value;
    const msg = el.querySelector("#dn-msg"), ok = el.querySelector("[data-ok]"), kind = ui.kind;
    const parent = pid ? NC.byId.get(+pid) : null;
    const h0 = el.offsetHeight;   // (mid-animation too: the height on screen now)
    const lower = new Map(); NC.byId.forEach((d) => lower.set(d.full.toLowerCase(), d));
    const parts = raw.split("::").map((p) => p.split(/\s+/).filter(Boolean).join(" "));
    const base = parent ? parent.full.split("::") : [];
    const crumbs = (list, newFrom) => [`<span>All Decks</span>`].concat(list.map((p, i) =>
      i >= newFrom ? `<b>${esc(p)}</b>` : `<span>${esc(p)}</span>`)).join(`<i aria-hidden="true">›</i>`);
    let state = "ok", text = "";
    if (!raw.trim()) {
      state = "empty";
      text = `<div class="dn-path">${crumbs(base.concat([kind === "folder" ? "New folder" : "New deck"]), 99)}</div>`;
    } else if (parts.some((p) => !p)) {
      state = "err";
      text = raw.includes("::") ? "Each level needs a name. “::” can't come first, last, or twice in a row." : "Give it a name.";
    } else {
      const full = base.concat(parts), hit = lower.get(full.join("::").toLowerCase());
      const fil = full.slice(0, -1).map((_, i) => lower.get(full.slice(0, i + 1).join("::").toLowerCase())).find((d) => d && d.filtered);
      if (hit) {
        state = "err";
        const what = hit.filtered ? "filtered deck" : NC.isFolder(hit) ? "folder" : "deck";
        text = `There's already a ${what} called “${esc(hit.name)}” ${hit.parent ? `in ${esc(hit.parent.name)}` : "at the top level"}.`;
      } else if (fil) {
        state = "err"; text = `“${esc(fil.name)}” is a filtered deck, so it can't hold other decks.`;
      } else {
        let fresh = base.length;   // levels that don't exist yet are made too
        while (fresh < full.length - 1 && lower.get(full.slice(0, fresh + 1).join("::").toLowerCase())) fresh++;
        text = `<div class="dn-path">${crumbs(full, fresh)}</div>`;
        if (parts.length > 1) {
          const made = full.slice(fresh, -1);
          text += `<div class="dn-nest">“::” makes a level: <b>${esc(parts[parts.length - 1])}</b> goes inside <b>${esc(full[full.length - 2])}</b>${
            made.length ? `, and ${made.map((p) => `<b>${esc(p)}</b>`).join(" and ")} ${made.length === 1 ? "is a new folder" : "are new folders"}` : ""}.</div>`;
        }
      }
    }
    msg.className = "dn-msg " + state;
    msg.innerHTML = state === "err" ? `<span class="dn-msg-i" aria-hidden="true">!</span><span>${text}</span>` : text;
    ok.disabled = state !== "ok";
    el.querySelector("#dn-nm").setAttribute("aria-invalid", state === "err" ? "true" : "false");
    resizeNew(ui, h0);
    return state === "ok";
  }
  // a message that takes more or fewer lines: the sheet eases to its new height instead of jumping
  function resizeNew(ui, h0) {
    const el = ui.el;
    if (reduce || !ui.anim || ui.closing || ui.quiet) return;
    if (ui.size) { ui.size.cancel(); ui.size = null; }
    const h1 = el.offsetHeight;
    if (Math.abs(h1 - h0) < 1) { el.style.overflow = ""; return; }
    el.style.overflow = "hidden";
    const s = springFrames(0.3, (p) => ({ height: lerp(h0, h1, p) + "px" }));
    ui.size = el.animate(s.frames, { duration: s.duration, easing: "linear" });
    ui.size.onfinish = () => { el.style.overflow = ""; ui.size = null; };
  }
  function submitNew(ui) {
    const name = ui.el.querySelector("#dn-nm");
    if (!checkNew(ui)) {   // nothing to make yet: a small shake says so (reduced motion: just the message)
      if (!name.value.trim()) {
        const m = ui.el.querySelector("#dn-msg"), h0 = ui.el.offsetHeight;
        m.className = "dn-msg err"; m.innerHTML = `<span class="dn-msg-i" aria-hidden="true">!</span><span>Type a name first.</span>`;
        name.setAttribute("aria-invalid", "true"); resizeNew(ui, h0);
      }
      if (!reduce) name.animate([0, -5, 4, -3, 2, 0].map((x) => ({ transform: `translateX(${x}px)` })), { duration: ms(320), easing: "ease-out" });
      name.focus();
      return;
    }
    const pid = ui.el.querySelector("#dn-in").value;
    pycmd(`lumen:decknav:new:${NC.data.code || ""}:` + JSON.stringify({ kind: ui.kind, name: name.value, parent: pid ? +pid : null }));
    closeNew(ui, { refocus: false });
    NC.reveal(pid ? +pid : null);   // Folders view: off to where it's going, so you see it glide in
  }

  window.lumenDecks = function (host, data) {
    if (closeSort) closeSort(false);   // a menu left open by the screen this one replaces
    if (newUI && !newUI.closing && newUI.stage === "menu") closeNew(newUI, { instant: true, refocus: false });   // (a sheet you're typing in stays)
    document.querySelectorAll(".dn-sortm").forEach((m) => m.remove());
    const byId = new Map();
    (function index(list, parent, prefix, depth) {
      for (const d of list) { d.parent = parent; d.full = prefix + d.name; d.depth = depth; byId.set(d.id, d); index(d.kids, d, d.full + "::", depth + 1); }
    })(data.decks, null, "", 0);
    const favs = new Set(data.favs || []);
    const folders = new Set(data.folders || []);   // empty folders you made (Anki draws an empty deck as a plain deck)
    const isFolder = (d) => d.kids.length > 0 || (folders.has(d.id) && !d.filtered);
    let at = data.at != null ? byId.get(data.at) || null : null;
    let mode = data.mode === "list" ? "list" : "folders";
    // The tree arrives in the order already chosen; "ord" is each deck's place in Custom order.
    let sort = data.sort === "custom" || data.sort === "name" ? data.sort : knownSort;
    const siblings = (d) => (d.parent ? d.parent.kids : data.decks);
    function applySort() {   // every level, in place (Array.sort is stable)
      (function walk(list) {
        if (sort === "custom") list.sort((a, b) => (a.ord ?? 1e9) - (b.ord ?? 1e9) || natCmp(a.name, b.name));
        else list.sort((a, b) => natCmp(a.name, b.name));
        list.forEach((d) => walk(d.kids));
      })(data.decks);
    }
    if (sort) { applySort(); knownSort = sort; }
    else {   // a page drawn without "sort" in its data: the order is right already, just ask which it is
      sort = "name";
      try {
        pycmd("lumen:decknav:getsort", (v) => {
          if (v !== "custom" && v !== "name") return;
          knownSort = v;
          if (v !== sort && host.isConnected) { sort = v; render(); }
        });
      } catch (e) { /* no callback support: stays on Name */ }
    }
    const tab = () => (sort === "custom" ? ` tabindex="0" aria-keyshortcuts="Alt+ArrowUp Alt+ArrowDown"` : "");

    const counts = (d) => [["new", d.new], ["lrn", d.lrn], ["rev", d.rev]].map(([c, n]) => `<span class="dn-c ${n ? c : "zero"}">${n}</span>`).join("");
    const icon = (d) => (d.filtered ? I.filtered : isFolder(d) ? I.folder : I.deck);
    const n = (x) => (+x || 0).toLocaleString();
    // suspend / unsuspend the whole deck: filled while all of it is suspended, half-filled while some is
    const susp = (d) => {
      if (d.filtered || !d.cards) return `<span class="dn-b none"></span>`;
      const all = d.susp >= d.cards, some = d.susp > 0 && !all;
      const t = all ? `All ${n(d.cards)} cards suspended. Unsuspend them` : some ? `${n(d.susp)} of ${n(d.cards)} cards suspended. Suspend or unsuspend…`
        : `Suspend all ${n(d.cards)} cards`;
      return `<button class="dn-b susp${all ? " on" : some ? " on some" : ""}" data-act="susp" title="${t}" aria-label="${t}">${all || some ? I.paused : I.pause}</button>`;
    };
    const tools = (d) => {
      const fav = favs.has(d.id);
      return `<span class="dn-tools">
        <button class="dn-b star${fav ? " on" : ""}" data-act="fav" title="${fav ? "Remove from favorites" : "Add to favorites"}">${fav ? I.star : I.starO}</button>
        ${susp(d)}
        <button class="dn-b" data-act="opts" title="Deck options">${I.gear}</button></span>`;
    };

    /* ---------- Folders view rows ---------- */
    function folderRow(d, opts = {}) {
      const folder = isFolder(d), cur = d.id === data.current;
      const title = folder ? `Open ${esc(d.full)}` : `Study ${esc(d.full)}`;
      return `<div class="dn-row${cur ? " cur" : ""}${folder ? " folder" : ""}" data-id="${d.id}" data-drag${tab()} title="${title}">
        <span class="dn-ic${folder ? " f" : ""}">${icon(d)}</span>
        <span class="dn-name"><span class="nm">${esc(d.name)}</span>${opts.path && d.parent ? `<span class="pth">${esc(d.full.split("::").slice(0, -1).join(" › "))}</span>` : ""}</span>
        ${counts(d)}${tools(d)}
        <span class="dn-chev${folder ? "" : " none"}">${folder && d.kids.length ? `<span class="k">${d.kids.length}</span>` : ""}${I.chev}</span>
      </div>`;
    }

    /* ---------- List view rows (Anki-style tree) ---------- */
    function listRows(list, base = 0, showPath = false) {
      let h = "";
      for (const d of list) {
        const folder = isFolder(d), open = folder && !d.collapsed, cur = d.id === data.current;
        h += `<div class="dn-row lrow${cur ? " cur" : ""}${folder ? " lfold" : ""}" data-id="${d.id}" data-drag${tab()} style="--ind:${(d.depth - base) * 20}px" title="${folder ? `${open ? "Hide" : "Show"} what's in ${esc(d.full)}` : `Study ${esc(d.full)}`}">
          <button class="dn-b dn-disc${folder ? "" : " none"}${open ? " open" : ""}" data-act="toggle" title="${open ? "Collapse" : "Expand"}">${I.chev}</button>
          <span class="dn-ic${folder ? " f" : ""}">${icon(d)}</span>
          <span class="dn-name"><span class="nm">${esc(d.name)}</span>${showPath && d.parent ? `<span class="pth">${esc(d.full.split("::").slice(0, -1).join(" › "))}</span>` : ""}</span>
          ${d.kids.length ? `<button class="dn-study" data-study="${d.id}" title="Study everything in ${esc(d.full)}">${I.play}<span>Study</span></button>` : ""}${counts(d)}${tools(d)}<span class="dn-chev none"></span>
        </div>`;
        if (open) h += `<div class="dn-kids" data-of="${d.id}">${kidRows(d, base)}</div>`;
      }
      return h;
    }
    // what's inside an open folder in List view (an empty one says so)
    const kidRows = (d, base) => d.kids.length ? listRows(d.kids, base)
      : `<div class="dn-emptyl" style="--ind:${(d.depth + 1 - base) * 20}px">Empty folder. Drag decks here, or make one with +.</div>`;

    // A deep path keeps its two ends: All Decks › … › the folder above › the one you're in. The "…" goes one
    // level further up and names the folders it stands for.
    function pathCrumbs(chain) {
      const one = (n) => `<span class="dn-sep">›</span><span class="dn-crumb${n === at ? " cur" : ""}" data-go="${n.id}" title="${esc(n.full.split("::").join(" › "))}">${esc(n.name)}</span>`;
      if (chain.length <= 3) return chain.map(one).join("");
      const hidden = chain.slice(0, -2), up = hidden[hidden.length - 1];
      return `<span class="dn-sep">›</span><span class="dn-crumb more" data-go="${up.id}" title="${esc(hidden.map((n) => n.name).join(" › "))}" aria-label="Up to ${esc(up.name)}">…</span>` + chain.slice(-2).map(one).join("");
    }

    function header() {
      const chain = []; for (let n = at; mode === "folders" && n; n = n.parent) chain.unshift(n);
      const crumbs = mode === "list"
        ? `<span class="dn-crumb cur" data-go="" title="Drop a deck here to move it to the top level">All Decks</span>`
        : `<span class="dn-crumb${at ? "" : " cur"}" data-go="">All Decks</span>${pathCrumbs(chain)}`;
      return `<div class="dn-head">
        <button class="dn-b dn-back${mode === "folders" && at ? "" : " off"}" data-go="${at && at.parent ? at.parent.id : ""}" title="Back">${I.back}</button>
        <div class="dn-crumbs">${crumbs}</div>
        <span class="dn-lbl">New</span><span class="dn-lbl">Learn</span><span class="dn-lbl">Due</span>
        <div class="dn-acts">
          <button class="dn-b dn-new" id="dn-new" title="New deck, folder, filtered deck, or import" aria-label="New" aria-haspopup="menu" aria-expanded="false">${I.plus}</button>
          <button class="dn-b dn-sort${sort === "custom" ? " on" : ""}" id="dn-sort" aria-haspopup="menu" aria-expanded="false" title="View and sort: ${mode === "list" ? "List" : "Folders"}, ${sort === "custom" ? "custom order" : "by name"}" aria-label="View and sort">${mode === "list" ? I.vList : I.vFolders}${I.down}</button>
        </div>
      </div>`;
    }

    function render(dir) {
      let body = "";
      const fl = !at || mode === "list" ? [...favs].map((id) => byId.get(id)).filter(Boolean) : [];
      if (fl.length) body += `<div class="dn-sec">Favorites</div><div class="dn-favs">` + fl.map((d) => listRows([d], d.depth, true)).join("") + `</div><div class="dn-sec" data-go="">All Decks</div>`;
      if (mode === "list") body += listRows(data.decks);
      else {
        if (at) {
          const total = at.new + at.lrn + at.rev;
          body += `<div class="dn-hero">
            <div class="dn-hero-t"><span class="dn-ic f">${I.folder}</span><div><b>${esc(at.name)}</b><span>${at.kids.length ? `${at.kids.length} subdeck${at.kids.length === 1 ? "" : "s"} · ${total.toLocaleString()} to study today` : "Empty folder"}</span></div></div>
            ${counts(at)}
            ${at.kids.length ? `<button class="dn-study big" data-study="${at.id}">${I.play}<span>Study all</span></button>` : ""}
          </div>`;
        }
        body += (at ? at.kids : data.decks).map((d) => folderRow(d)).join("");
        if (at && !at.kids.length) body += `<div class="dn-empty"><span class="dn-ic f">${I.folder}</span><b>Nothing in ${esc(at.name)} yet</b>
          <span>Make a deck in it, or drag decks onto this folder.</span>
          <button class="dn-empty-b" data-newin="deck" aria-haspopup="dialog">${I.plus}<span>New deck here</span></button></div>`;
      }
      host.innerHTML = header() + `<div class="dn-body">${body}</div>`;
      relinkNew();
      if (dir && !reduce) host.querySelector(".dn-body").animate(
        [{ opacity: 0, transform: `translateX(${dir * 34}px)` }, { opacity: 1, transform: "none" }],
        { duration: (window.lumenMs || ((x) => x))(460), easing: "cubic-bezier(.2,.8,.2,1)" });
    }

    function goTo(d) {
      const dir = d && (!at || d.parent === at) ? 1 : -1;
      at = d; render(dir);
      pycmd("lumen:decknav:at:" + (d ? d.id : ""));
    }
    function toggle(d, rowEl) {
      d.collapsed = !d.collapsed;
      pycmd(`lumen:decknav:collapse:${d.id}:${d.collapsed ? 1 : 0}`);
      const disc = rowEl.querySelector(".dn-disc");
      rowEl.title = `${d.collapsed ? "Show" : "Hide"} what's in ${d.full}`;
      if (d.collapsed) {
        const nx = rowEl.nextElementSibling;
        const kids = nx && nx.matches(`.dn-kids[data-of="${d.id}"]`) ? nx : null;
        disc.classList.remove("open");
        if (kids && !reduce) {
          kids.style.overflow = "hidden";
          kids.animate([{ height: kids.offsetHeight + "px", opacity: 1 }, { height: "0px", opacity: 0 }], { duration: (window.lumenMs || ((x) => x))(340), easing: "cubic-bezier(.4,0,.2,1)" }).onfinish = () => kids.remove();
        } else if (kids) kids.remove();
      } else {
        disc.classList.add("open");
        const base = rowEl.closest(".dn-favs") ? d.depth - (parseFloat(rowEl.style.getPropertyValue("--ind")) || 0) / 20 : 0;
        rowEl.insertAdjacentHTML("afterend", `<div class="dn-kids" data-of="${d.id}">${kidRows(d, base)}</div>`);
        const kids = rowEl.nextElementSibling;
        if (!reduce) {
          const h = kids.offsetHeight; kids.style.overflow = "hidden";
          kids.animate([{ height: "0px", opacity: 0 }, { height: h + "px", opacity: 1 }], { duration: (window.lumenMs || ((x) => x))(420), easing: "cubic-bezier(.2,.8,.2,1)" }).onfinish = () => (kids.style.overflow = "");
        }
      }
    }

    /* ---------- + New (the menu itself lives above, outside this drawing) ---------- */
    // a redraw while the sheet is open: it stays, follows the new + button, and checks against the fresh deck list
    function relinkNew() {
      const ui = newUI;
      if (!ui || ui.closing) return;
      const b = ui.align === "center" ? host.querySelector("[data-newin]") : host.querySelector("#dn-new");
      if (!b) { closeNew(ui, { instant: true, refocus: false }); return; }
      ui.btn = b; b.setAttribute("aria-expanded", "true");
      const pick = ui.el.querySelector("#dn-in");
      if (pick) { const v = pick.value; pick.innerHTML = pickerHTML(v ? +v : null); checkNew(ui); }
      placeNew(ui);
    }
    NC = { data, byId, isFolder, at: () => at, mode: () => mode,
      reveal(pid) { if (mode !== "folders") return; const t = pid ? byId.get(pid) || null : null; if (t !== at) goTo(t); } };

    host.addEventListener("click", (e) => {
      const nb = e.target.closest("#dn-new");
      if (nb) { openNew(nb); return; }
      const ni = e.target.closest("[data-newin]");
      if (ni) { openNew(ni, { kind: ni.dataset.newin, parent: at ? at.id : null, align: "center" }); return; }
      const sb = e.target.closest("#dn-sort");
      if (sb) { sortMenu(sb); return; }
      const v = e.target.closest("[data-view]");
      if (v) { setMode(v.dataset.view); return; }
      const s = e.target.closest("[data-study]");
      if (s) { const id = s.dataset.study; (window.lumenLeave || ((f) => f()))(() => pycmd("open:" + id)); return; }
      const g = e.target.closest("[data-go]");
      if (g) { goTo(g.dataset.go ? byId.get(+g.dataset.go) : null); return; }
      const r = e.target.closest(".dn-row"); if (!r) return;
      const d = byId.get(+r.dataset.id), act = e.target.closest("[data-act]")?.dataset.act;
      if (act === "opts") pycmd("opts:" + d.id);
      else if (act === "susp") suspMenu(d, e.target.closest("[data-act]"));
      else if (act === "fav") {
        favs.has(d.id) ? favs.delete(d.id) : favs.add(d.id);
        pycmd("lumen:fav:deck:" + d.id);
        render();
      } else if (act === "toggle" || (mode === "list" && isFolder(d))) toggle(d, r);   // List view: a folder opens in place
      else if (act === "study") pycmd("open:" + d.id);
      else if (mode === "folders" && isFolder(d) && !r.closest(".dn-favs")) {
        // A favorite folder clicked from the top section: jump straight into it.
        goTo(d);
      } else (window.lumenLeave || ((f) => f()))(() => pycmd("open:" + d.id));   // a plain deck: study it
    });
    /* ---------- suspend / unsuspend a whole deck ----------
       All active or all suspended: one tap does it (Undo puts it back). Some of each: a small menu
       grows from the button with both choices. */
    function suspMenu(d, btn) {
      document.querySelectorAll(".dn-menu").forEach((m) => m.remove());
      const go = (on) => pycmd(`lumen:deck:suspend:${data.code || ""}:${d.id}:${on ? 1 : 0}`);
      if (!d.susp) return go(true);
      if (d.susp >= d.cards) return go(false);
      const m = document.createElement("div");
      m.className = "dn-menu"; m.setAttribute("role", "menu");
      m.innerHTML = `<button role="menuitem" data-on="0">Unsuspend ${n(d.susp)} card${d.susp === 1 ? "" : "s"}</button>
        <button role="menuitem" data-on="1">Suspend the other ${n(d.cards - d.susp)}</button>`;
      document.body.appendChild(m);
      const r = btn.getBoundingClientRect();
      m.style.top = r.bottom + 6 + scrollY + "px";
      m.style.left = Math.max(8, Math.min(r.right - m.offsetWidth, innerWidth - m.offsetWidth - 8)) + scrollX + "px";
      m.style.transformOrigin = "top right";
      if (!matchMedia("(prefers-reduced-motion: reduce)").matches)
        m.animate([{ opacity: 0, transform: "scale(.94) translateY(-4px)" }, { opacity: 1, transform: "none" }], { duration: (window.lumenMs || ((x) => x))(260), easing: "cubic-bezier(.2,.9,.3,1)" });
      const close = () => { m.remove(); document.removeEventListener("pointerdown", away, true); document.removeEventListener("keydown", esc_, true); btn.focus({ preventScroll: true }); };
      const away = (e) => { if (!m.contains(e.target)) close(); };
      const esc_ = (e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); } };
      document.addEventListener("pointerdown", away, true);
      document.addEventListener("keydown", esc_, true);
      m.onclick = (e) => { const b = e.target.closest("[data-on]"); if (b) { go(b.dataset.on === "1"); close(); } };
      m.querySelector("button").focus({ preventScroll: true });
    }

    /* ---------- Sort: a small pull-down menu anchored to its button ---------- */
    function sortMenu(btn) {
      if (closeSort) { closeSort(); return; }   // a second press closes it
      document.querySelectorAll(".dn-menu").forEach((m) => m.remove());
      const mac = /Mac/.test(navigator.platform);
      const item = (v, label) => `<button role="menuitemradio" aria-checked="${sort === v}" data-sort="${v}"><span class="ck">${I.check}</span>${label}</button>`;
      const view = (v, label, ic) => `<button role="menuitemradio" aria-checked="${mode === v}" data-mview="${v}"><span class="ck">${I.check}</span><span class="vi">${ic}</span>${label}</button>`;
      const m = document.createElement("div");
      m.className = "dn-menu dn-sortm"; m.setAttribute("role", "menu"); m.setAttribute("aria-label", "View and sort");
      m.innerHTML = `<div class="dn-menu-h">Show as</div>${view("folders", "Folders", I.vFolders)}${view("list", "List", I.vList)}
        <div class="dn-menu-sep" role="separator"></div>
        <div class="dn-menu-h">Sort by</div>${item("name", "Name")}${item("custom", "Custom order")}
        <div class="dn-menu-f">${sort === "custom" ? `Drag decks to arrange them, or use ${mac ? "⌥↑ and ⌥↓" : "Alt+↑ and Alt+↓"}.` : "Numbers sort by value: 9 comes before 10."}</div>`;
      document.body.appendChild(m);
      const r = btn.getBoundingClientRect();
      m.style.top = r.bottom + 6 + scrollY + "px";
      m.style.left = Math.max(8, Math.min(r.left, innerWidth - m.offsetWidth - 8)) + scrollX + "px";
      m.style.transformOrigin = "top left";
      btn.setAttribute("aria-expanded", "true");
      if (!reduce) m.animate([{ opacity: 0, transform: "scale(.94) translateY(-4px)" }, { opacity: 1, transform: "none" }], { duration: ms(260), easing: "cubic-bezier(.2,.9,.3,1)" });
      const items = [...m.querySelectorAll("[data-sort], [data-mview]")];
      const close = (refocus = true) => {
        if (closeSort === close) closeSort = null;
        m.remove(); btn.setAttribute("aria-expanded", "false");
        document.removeEventListener("pointerdown", away, true); document.removeEventListener("keydown", keys, true);
        if (refocus && btn.isConnected) btn.focus({ preventScroll: true });
      };
      const away = (e) => { if (!m.contains(e.target) && !btn.contains(e.target)) close(false); };
      const keys = (e) => {
        if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); return; }
        if (e.key === "ArrowDown" || e.key === "ArrowUp") {
          e.preventDefault(); e.stopPropagation();
          const i = items.indexOf(document.activeElement);
          items[(i + (e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length].focus({ preventScroll: true });
        }
        if (e.key === "Tab") close(false);
      };
      document.addEventListener("pointerdown", away, true);
      document.addEventListener("keydown", keys, true);
      closeSort = close;
      m.onclick = (e) => {
        const vb = e.target.closest("[data-mview]");
        if (vb) { close(); setMode(vb.dataset.mview); return; }
        const b = e.target.closest("[data-sort]"); if (!b) return;
        close(); setSort(b.dataset.sort);
      };
      (items.find((b) => b.dataset.mview === mode) || items[0]).focus({ preventScroll: true });
    }
    function setMode(v) {
      if ((v !== "folders" && v !== "list") || v === mode) return;
      mode = v;
      // the home screen reshapes around the deck list in List view
      const fade = () => { render(); if (!reduce) host.querySelector(".dn-body").animate([{ opacity: 0 }, { opacity: 1 }], { duration: (window.lumenMs || ((x) => x))(480), easing: "ease-out" }); };
      if (window.lumenHomeLayout) lumenHomeLayout(mode, fade);
      else fade();
      pycmd("lumen:decknav:mode:" + mode);
      const sb = host.querySelector("#dn-sort"); if (sb) sb.focus({ preventScroll: true });
    }
    function setSort(v) {
      if (v !== "name" && v !== "custom") return;
      if (v !== sort) {
        const before = snap();
        sort = knownSort = v; applySort(); render(); flip(before);
        const sb = host.querySelector("#dn-sort"); if (sb) sb.focus({ preventScroll: true });
      }
      pycmd(`lumen:decknav:sort:${data.code || ""}:${v}`);
    }

    /* ---------- moving rows: where every row was, then a glide to where it is now (FLIP) ---------- */
    const rowKey = (r) => (r.closest(".dn-favs") ? "f" : "m") + r.dataset.id;
    function snap() {
      const m = new Map();
      host.querySelectorAll(".dn-row").forEach((r) => m.set(rowKey(r), r.getBoundingClientRect()));
      return m;
    }
    function flip(before, skip) {
      if (reduce) return;
      host.querySelectorAll(".dn-row").forEach((r) => {
        const k = rowKey(r); if (k === skip) return;
        const b = before.get(k), a = r.getBoundingClientRect();
        if (!b) { r.animate([{ opacity: 0 }, { opacity: 1 }], { duration: ms(240), easing: "ease-out" }); return; }
        const dx = b.left - a.left, dy = b.top - a.top;
        if (Math.abs(dx) < 0.5 && Math.abs(dy) < 0.5) return;
        r.animate(springBack(dx, dy), { duration: ms(420), easing: "linear" });
      });
    }
    const mainRow = (id) => [...host.querySelectorAll(`.dn-row[data-id="${id}"]`)].find((r) => !r.closest(".dn-favs"));
    // Custom order: put src just before or after tgt (a sibling). Only Lumen's saved order changes.
    function reorder(src, tgt, where, dropped) {
      const sibs = siblings(src);
      if (src === tgt || !sibs.includes(tgt)) return false;
      const next = sibs.filter((x) => x !== src);
      next.splice(next.indexOf(tgt) + (where === "after" ? 1 : 0), 0, src);
      if (next.every((x, i) => x === sibs[i])) return false;   // already there
      const before = snap();
      sibs.splice(0, sibs.length, ...next);
      sibs.forEach((x, i) => (x.ord = i));
      render(); flip(before, dropped ? "m" + src.id : null);   // (a dropped deck: the copy carries it in)
      pycmd(`lumen:decknav:order:${data.code || ""}:` + JSON.stringify({ parent: src.parent ? String(src.parent.id) : "root", ids: sibs.map((x) => x.id) }));
      return true;
    }
    // Custom order, keyboard: Alt+↑ / Alt+↓ on a focused row moves it among its siblings
    host.addEventListener("keydown", (e) => {
      if (sort !== "custom" || !e.altKey || e.ctrlKey || e.metaKey || (e.key !== "ArrowUp" && e.key !== "ArrowDown")) return;
      const r = e.target.closest && e.target.closest(".dn-row");
      if (!r || r.closest(".dn-favs") || drag) return;
      e.preventDefault(); e.stopPropagation();
      const d = byId.get(+r.dataset.id); if (!d) return;
      const sibs = siblings(d), j = sibs.indexOf(d) + (e.key === "ArrowUp" ? -1 : 1);
      const moved = j >= 0 && j < sibs.length && reorder(d, sibs[j], e.key === "ArrowUp" ? "before" : "after");
      const row = mainRow(d.id) || r;
      if (row.isConnected) row.focus({ preventScroll: true });
      if (moved && row.scrollIntoView) row.scrollIntoView({ block: "nearest", behavior: reduce ? "auto" : "smooth" });
      if (!moved && !reduce) row.animate([{ transform: "none" }, { transform: `translateY(${e.key === "ArrowUp" ? -3 : 3}px)` }, { transform: "none" }],
        { duration: ms(220), easing: "cubic-bezier(.2,.8,.2,1)" });   // the end of the line: a small bump
    });

    /* ---------- drag a deck onto another deck (or onto All Decks) ----------
       Pointer-based, like Anki's own deck list: Anki's web views drop native
       HTML5 drag-and-drop, so the row follows the mouse in a floating copy. */
    const inside = (d, ancestor) => { for (let n = d; n; n = n.parent) if (n === ancestor) return true; return false; };
    let drag = null, springTimer = 0, swallowClick = false;
    function canDrop(src, targetId) {
      if (targetId === "") return !!src.parent;                       // to the top level
      const tgt = byId.get(+targetId);
      return !!tgt && tgt !== src && !inside(tgt, src) && src.parent !== tgt && !tgt.filtered;
    }
    const clearMarks = () => host.querySelectorAll(".drop-ok").forEach((x) => x.classList.remove("drop-ok"));
    function targetAt(x, y) {
      const el = document.elementFromPoint(x, y);
      const t = el && el.closest(".dn-row, [data-go]");
      if (!t || !host.contains(t) || t.classList.contains("dragging")) return null;
      return { el: t, id: t.matches("[data-go]") ? t.dataset.go : t.dataset.id };
    }
    /* Where a drop would land. Custom order, over a sibling's row: its top quarter puts the deck
       before it, its bottom quarter after it, the middle half moves the deck inside (as always).
       Anywhere else, and in Name order, the whole row means "inside". */
    function dropAt(src, x, y) {
      const t = targetAt(x, y); if (!t) return null;
      const tgt = t.el.matches(".dn-row") ? byId.get(+t.id) : null;
      if (sort === "custom" && tgt && tgt !== src && tgt.parent === src.parent && !t.el.closest(".dn-favs")) {
        const r = t.el.getBoundingClientRect(), f = (y - r.top) / r.height;
        if (f < 0.25 || f > 0.75) {
          const where = f < 0.25 ? "before" : "after", sibs = siblings(src), i = sibs.indexOf(src), j = sibs.indexOf(tgt);
          if ((where === "before" && j === i + 1) || (where === "after" && j === i - 1)) return null;   // it's already there
          return { el: t.el, id: t.id, kind: where, tgt };
        }
      }
      return canDrop(src, t.id) ? { el: t.el, id: t.id, kind: "into" } : null;
    }
    // the thin accent line that shows where a reordered deck will go
    function showLine(o) {
      let ln = document.getElementById("dn-insert");
      if (!o || o.kind === "into") { if (ln) ln.classList.remove("on"); return; }
      if (!ln) { ln = document.createElement("div"); ln.id = "dn-insert"; ln.className = "dn-insert"; document.body.appendChild(ln); }
      const r = o.el.getBoundingClientRect(), ic = o.el.querySelector(".dn-ic");
      let y = r.top;
      if (o.kind === "after") {   // after an open folder in List view: below everything inside it
        const kids = o.el.nextElementSibling;
        y = kids && kids.matches(`.dn-kids[data-of="${o.id}"]`) ? kids.getBoundingClientRect().bottom : r.bottom;
      }
      const left = Math.max(r.left + 4, (ic ? ic.getBoundingClientRect().left : r.left) - 2);
      const fresh = !ln.classList.contains("on");
      if (fresh) ln.style.transition = "none";
      ln.style.top = Math.round(y - 1) + "px"; ln.style.left = Math.round(left) + "px"; ln.style.width = Math.max(40, Math.round(r.right - left - 6)) + "px";
      if (fresh) { void ln.offsetWidth; ln.style.transition = ""; }
      ln.classList.add("on");
    }
    const hideLine = () => { const ln = document.getElementById("dn-insert"); if (ln) ln.remove(); };
    function startDrag(st, e) {
      const src = byId.get(+st.row.dataset.id); if (!src) return null;
      const r = st.row.getBoundingClientRect();
      const ghost = document.createElement("div");
      ghost.className = "dn-ghost";
      ghost.innerHTML = `<span class="dn-ic${isFolder(src) ? " f" : ""}">${icon(src)}</span><span>${esc(src.name)}</span>`;
      document.body.appendChild(ghost);
      const g = { src, row: st.row, ghost, dx: st.x - r.left, dy: st.y - r.top, x: e.clientX, y: e.clientY, raf: 0, over: null };
      st.row.classList.add("dragging"); host.classList.add("dn-dragging");
      document.documentElement.classList.add("dn-grabbing");
      if (!reduce) ghost.animate([{ transform: "scale(1)", opacity: .6 }, { transform: "scale(1.04)", opacity: 1 }], { duration: ms(220), easing: "cubic-bezier(.2,.8,.2,1)", fill: "forwards" });
      return g;
    }
    // the nearest thing that scrolls: the list itself if it has its own scroll area, else the page
    function scroller() {
      for (let n = host; n && n !== document.body && n !== document.documentElement; n = n.parentElement) {
        const oy = getComputedStyle(n).overflowY;
        if ((oy === "auto" || oy === "scroll") && n.scrollHeight > n.clientHeight + 1) return n;
      }
      return null;
    }
    function edgeSpeed(g) {
      const box = g.scroller ? g.scroller.getBoundingClientRect() : { top: 0, bottom: innerHeight };
      const top = Math.max(0, box.top), bottom = Math.min(innerHeight, box.bottom), edge = Math.min(48, (bottom - top) / 4);
      return g.y < top + edge ? -(top + edge - g.y) / 3 : g.y > bottom - edge ? (g.y - bottom + edge) / 3 : 0;
    }
    function retarget(g) {
      const o = dropAt(g.src, g.x, g.y);
      if ((o && o.el) !== (g.over && g.over.el) || (o && o.kind) !== (g.over && g.over.kind)) {
        clearMarks(); clearTimeout(springTimer); g.over = o;
        if (o && o.kind === "into") {
          o.el.classList.add("drop-ok");
          // spring-loaded folders: hold over one for a moment to open it
          const tgt = byId.get(+o.id);
          if (tgt && tgt.kids.length && o.el.matches(".dn-row")) springTimer = setTimeout(() => {
            if (mode === "folders") goTo(tgt);
            else if (tgt.collapsed) toggle(tgt, o.el);
          }, 750);
        }
      }
      showLine(o);
    }
    function moveDrag(e) {
      const g = drag.g; g.x = e.clientX; g.y = e.clientY;
      g.ghost.style.left = g.x - Math.min(g.dx, 40) + "px"; g.ghost.style.top = g.y - g.dy + "px";
      retarget(g);
      // scroll when held near the top or bottom of the list (or the window)
      if (g.scroller === undefined) g.scroller = scroller();
      if (edgeSpeed(g) && !g.raf) {
        const tick = () => {
          const v = edgeSpeed(g);
          if (!v || drag?.g !== g) { g.raf = 0; return; }
          if (g.scroller) g.scroller.scrollTop += v; else scrollBy(0, v);
          retarget(g);   // the rows moved under the pointer
          g.raf = requestAnimationFrame(tick);
        };
        g.raf = requestAnimationFrame(tick);
      }
    }
    function endDrag(commit) {
      const g = drag && drag.g; drag = null; clearTimeout(springTimer);
      document.removeEventListener("pointermove", onMove, true);
      document.removeEventListener("pointerup", onUp, true);
      document.removeEventListener("keydown", onKey, true);
      if (!g) return;
      swallowClick = true; setTimeout(() => (swallowClick = false), 0);
      host.classList.remove("dn-dragging"); document.documentElement.classList.remove("dn-grabbing");
      const target = commit ? g.over : null; clearMarks(); hideLine();
      if (target && target.kind !== "into") {
        // reordered: the neighbours glide aside and the copy settles into the deck's new place
        if (!reorder(g.src, target.tgt, target.kind, true)) { g.ghost.remove(); g.row.classList.remove("dragging"); return; }
        const row = mainRow(g.src.id);
        if (!row || reduce) { g.ghost.remove(); return; }
        const tr = row.getBoundingClientRect(), gr = g.ghost.getBoundingClientRect();
        row.style.opacity = "0";
        g.ghost.animate([{ transform: "none", opacity: 1 }, { transform: `translate(${tr.left + 6 - gr.left}px, ${tr.top + (tr.height - gr.height) / 2 - gr.top}px)`, opacity: 1 }],
          { duration: ms(300), easing: "cubic-bezier(.2,.8,.2,1)", fill: "forwards" }).onfinish = () => {
          row.style.opacity = "";
          row.animate([{ opacity: 0 }, { opacity: 1 }], { duration: ms(160), easing: "ease-out" });
          g.ghost.animate([{ opacity: 1 }, { opacity: 0 }], { duration: ms(160), easing: "ease-out", fill: "forwards" }).onfinish = () => g.ghost.remove();
        };
        return;
      }
      if (target) {
        // the copy shrinks into where you dropped it; the list then updates in place
        if (target.id) window.lumenDropped = { id: +target.id, t: Date.now() };
        // Custom order: it goes to the end of its new home (sent first, so it's saved before Anki moves it)
        if (sort === "custom") pycmd(`lumen:decknav:append:${data.code || ""}:${g.src.id}:${target.id || "root"}`);
        pycmd(`drag:${g.src.id},${target.id}`);
        const tr = target.el.getBoundingClientRect(), gr = g.ghost.getBoundingClientRect();
        if (reduce) { g.ghost.remove(); return; }
        g.ghost.animate([{ transform: "none", opacity: 1 },
          { transform: `translate(${tr.left + 28 - gr.left}px, ${tr.top + tr.height / 2 - gr.top - gr.height / 2}px) scale(.35)`, opacity: 0 }],
          { duration: ms(240), easing: "cubic-bezier(.4,0,.6,1)", fill: "forwards" }).onfinish = () => g.ghost.remove();
        return;
      }
      // nothing to drop on: the copy glides back to where it came from
      const r = g.row.getBoundingClientRect();
      const done = () => { g.ghost.remove(); g.row.classList.remove("dragging"); };
      if (reduce) return done();
      g.ghost.animate([{ left: g.ghost.style.left, top: g.ghost.style.top, opacity: 1 }, { left: r.left + "px", top: r.top + "px", opacity: 0 }],
        { duration: ms(260), easing: "cubic-bezier(.2,.8,.2,1)", fill: "forwards" }).onfinish = done;
    }
    function onMove(e) {
      if (!drag) return;
      if (!drag.g) {
        if (Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 6) return;   // a click, not a drag (yet)
        drag.g = startDrag(drag, e); if (!drag.g) { drag = null; return; }
      }
      e.preventDefault(); moveDrag(e);
    }
    function onUp() { if (drag && drag.g) endDrag(true); else { drag = null; document.removeEventListener("pointermove", onMove, true); document.removeEventListener("pointerup", onUp, true); document.removeEventListener("keydown", onKey, true); } }
    function onKey(e) { if (e.key === "Escape" && drag && drag.g) { e.preventDefault(); e.stopPropagation(); endDrag(false); } }
    host.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      const row = e.target.closest(".dn-row[data-drag]");
      if (!row || e.target.closest("button")) return;
      drag = { row, x: e.clientX, y: e.clientY, g: null };
      document.addEventListener("pointermove", onMove, true);
      document.addEventListener("pointerup", onUp, true);
      document.addEventListener("keydown", onKey, true);
    });
    host.addEventListener("click", (e) => { if (swallowClick) { e.stopPropagation(); e.preventDefault(); } }, true);
    host.addEventListener("dragstart", (e) => e.preventDefault());   // no native drag (text/images)

    render();
  };
})();
