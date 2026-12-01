/* The Cram pane of the Schedule window (takebreak.js mounts it; cram.py does the work).

   Top to bottom: a short lead, when the exam is (a stepper, 0 to 60 days) and how much to cram a day,
   whether overdue cards may join, the decks and folders to cram (a checkable tree with search), a preview
   (a few sentences, two weeks of bars: regular reviews in grey, cram on top in the accent colour, and
   "Why not more?": why the other cards in those decks sit out), the "Let FSRS learn from my practice"
   switch for FSRS users, and "How cram works". One button saves the plan and starts today's first batch
   (or, editing a cram, saves the changes).

   The page only ever sends a choice: {scope: {folders, decks}, exam_days, amount, count_fsrs, overdue}. Python
   checks it (takebreak.BreakWindow._cram_spec) and answers lumenCram.tree / lumenCram.preview.
   The tree follows the WAI-ARIA tree pattern: ↑ ↓ move, → opens or steps in, ← closes or steps out,
   Space (or Enter) ticks, Home / End jump; Ctrl+F (⌘F) finds a deck. */
(function () {
  const reduce = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  const ms = (x) => (window.lumenMs ? lumenMs(x) : x);
  const cmd = (s) => (window.lumenCmd || window.pycmd)("lumen:break:cram:" + s);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const pl = (n, w) => `${Number(n).toLocaleString()} ${w}${n === 1 ? "" : "s"}`;
  const AMOUNTS = [["light", "Light", 30], ["steady", "Steady", 60], ["intense", "Intense", 120]];
  const MAC = /Mac/.test(navigator.platform || "");
  const I = {
    chev: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M6 3.5 10.5 8 6 12.5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    find: '<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="7" cy="7" r="4.6" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="m10.5 10.5 3 3" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>',
    tick: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3.8 8.3 6.7 11.2 12.3 5" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    bar: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4.5 8h7" stroke="currentColor" stroke-width="2.1" stroke-linecap="round"/></svg>',
  };
  let me = null;   // the mounted pane

  function mount(host, st) {
    const S = {
      st, edit: !!st.edit, ok: st.supported !== false,
      spec: Object.assign({ scope: { folders: [], decks: [] }, exam_days: 7, amount: "steady", count_fsrs: false, overdue: false }, st.spec || {}),
      dates: st.dates || [], label: st.label || "",
      canCount: !!(st.fsrs && st.count_supported), fsrs: !!st.fsrs,
      nodes: null, by: new Map(), parent: new Map(), covered: new Set(), open: new Set(), q: "", focus: null,
      prev: null, pending: true, busy: false, timer: 0, fitted: false,
    };
    if (!S.canCount) S.spec.count_fsrs = false;
    const $ = {};
    const foot = document.createElement("div");
    foot.className = "cr-foot";

    if (!S.ok) {
      host.innerHTML = `<div class="cr-ver" role="note"><p>Cram needs Anki 23.12 or newer, so practice can't touch your schedule.</p></div>`;
      foot.innerHTML = `<span class="tb-hint"></span><button class="pill" data-a="cancel">Cancel</button>`;
      foot.querySelector('[data-a="cancel"]').onclick = () => (window.lumenCmd || window.pycmd)("lumen:break:cancel");
      return { footer: () => foot, onEnter() {}, onEsc: () => false, onKey: () => false, onShow() {}, subtitle: () => "Practice before an exam" };
    }

    const examText = (n) => { const d = S.dates[n]; return d ? `${d.weekday}, ${d.date.split(", ").slice(1).join(", ")}` : ""; };
    const lead = S.edit
      ? `Your ${esc(S.label || "current")} cram runs until ${esc(examText(S.spec.exam_days))}.`
      : "Exam coming up? See the cards you choose more often until exam day. Your schedule doesn't change while you cram.";
    host.innerHTML = `
      <p class="tb-lead cr-lead"><span class="cr-new">New, in development</span> ${lead}</p>
      <div class="group cr-group">
        <div class="row">
          <label id="cr-exam-l">Exam in<small id="cr-exam-d"></small></label>
          <div class="stepper" id="cr-step" role="group" aria-labelledby="cr-exam-l">
            <button data-step="-1" aria-label="One day sooner">−</button><span class="num" id="cr-num" aria-live="polite"></span><button data-step="1" aria-label="One day later">+</button>
          </div>
        </div>
        <div class="row cr-amt-row">
          <span class="cr-amt-l" id="cr-amt-l">How much</span>
          <div class="cr-amt" id="cr-amt" role="radiogroup" aria-labelledby="cr-amt-l">
            ${AMOUNTS.map(([k, name, n]) => `<button role="radio" data-amt="${k}" aria-label="${name}, about ${n} cards a day"><b>${name}</b><small>About ${n} a day</small></button>`).join("")}
          </div>
        </div>
        <div class="row cr-od-row">
          <label for="cr-od"><span id="cr-od-n">Include overdue cards</span><small id="cr-od-s"></small></label>
          <button class="cr-switch" id="cr-od" role="switch" aria-labelledby="cr-od-n" aria-describedby="cr-od-s"><span></span></button>
        </div>
      </div>
      <section class="group cr-pick" aria-labelledby="cr-pick-h">
        <div class="cr-pick-top">
          <h2 id="cr-pick-h">What to cram</h2>
          <label class="cr-find" title="Find a deck or folder (${MAC ? "⌘F" : "Ctrl+F"})">${I.find}<input type="search" id="cr-q" placeholder="Find a deck or folder" aria-label="Find a deck or folder" aria-keyshortcuts="${MAC ? "Meta+F" : "Control+F"}" aria-controls="cr-tree" autocomplete="off" spellcheck="false"></label>
        </div>
        <div class="cr-tree" id="cr-tree" role="tree" aria-multiselectable="true" aria-labelledby="cr-pick-h"><p class="cr-wait">Reading your decks…</p></div>
        <div class="cr-sum"><span id="cr-sum" aria-live="polite"></span><button class="cr-clear" id="cr-clear">Clear</button></div>
      </section>
      <section class="tb-prev cr-prev" aria-live="polite">
        <p class="tb-l1" id="cr-l1">Working out your cram…</p>
        <p class="tb-l2" id="cr-l2"></p>
        <p class="tb-l2 cr-l3" id="cr-l3"></p>
        <div class="tb-chart cr-chart" id="cr-chart" role="img"></div>
        <div class="tb-legend" aria-hidden="true"><span><i class="now"></i>Regular reviews</span><span><i class="after"></i>Cram</span></div>
        <details class="cr-why" id="cr-why" hidden>
          <summary>${I.chev}Why not more?</summary>
          <div class="cr-why-in"><ul id="cr-why-l"></ul>
            <p class="cr-why-h" id="cr-why-h" hidden><span id="cr-why-t"></span> <button class="cr-why-b" id="cr-why-b" hidden>Include overdue cards</button></p></div>
        </details>
      </section>
      ${S.fsrs ? `<div class="group cr-after">
        <div class="row">
          ${S.canCount
            ? `<label for="cr-fsrs"><span class="cr-over">After the exam</span><span id="cr-fsrs-n">Let FSRS learn from my practice</span><small id="cr-fsrs-s"></small></label>
               <button class="cr-switch" id="cr-fsrs" role="switch" aria-labelledby="cr-fsrs-n" aria-describedby="cr-fsrs-s"><span></span></button>`
            : `<p class="cr-note"><span class="cr-over">After the exam</span>Letting FSRS learn from your practice needs Anki 25.07 or newer.</p>`}
        </div>
      </div>` : ""}
      <details class="cr-how" id="cr-how">
        <summary>${I.chev}How cram works</summary>
        <div class="cr-how-in"><ul id="cr-how-l"></ul>
        <p class="cr-behind">Behind the scenes: a temporary filtered deck with rescheduling off, made when you start and removed when you stop.</p></div>
      </details>`;
    for (const id of ["exam-d", "step", "num", "amt", "od", "od-s", "q", "tree", "sum", "clear", "l1", "l2", "l3", "chart", "why", "why-l", "why-h", "why-t", "why-b", "fsrs", "fsrs-s", "how", "how-l"]) $[id] = host.querySelector("#cr-" + id);

    foot.innerHTML = S.edit
      ? `<button class="pill quiet cr-end" data-a="end">End cram</button><button class="pill" data-a="cancel">Cancel</button><button class="pill accent" data-a="go">Save changes</button>`
      : `<span class="tb-hint">Your schedule doesn't change while you cram</span><button class="pill" data-a="cancel">Cancel</button><button class="pill accent" data-a="go" disabled>Start cramming</button>`;
    $.go = foot.querySelector('[data-a="go"]');
    foot.querySelector('[data-a="cancel"]').onclick = () => (window.lumenCmd || window.pycmd)("lumen:break:cancel");
    $.go.onclick = save;
    const end = foot.querySelector('[data-a="end"]');
    if (end) end.onclick = () => { if (!S.busy) cmd("end"); };

    /* ---------- chart: 14 columns made once, so the bars glide to new heights ---------- */
    let ch = "";
    for (let i = 0; i < 14; i++) ch += `<div class="tb-c cr-c"><div class="tb-bars"><div class="cr-stack"><i class="cr-b cram"></i><i class="cr-b rev"></i></div></div><span class="tb-lab"></span></div>`;
    $.chart.innerHTML = ch;

    /* ---------- exam day and amount ---------- */
    lumenStepper($.step, (d) => {
      const n = Math.max(0, Math.min(60, S.spec.exam_days + d));
      if (n === S.spec.exam_days) return;
      S.spec.exam_days = n; paintControls(); changed();
    });
    $.amt.addEventListener("click", (e) => { const b = e.target.closest("[data-amt]"); if (b) setAmount(b.dataset.amt); });
    $.amt.addEventListener("keydown", (e) => {
      if (!["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End"].includes(e.key)) return;
      e.preventDefault();
      const keys = AMOUNTS.map((a) => a[0]), i = keys.indexOf(S.spec.amount);
      const j = e.key === "Home" ? 0 : e.key === "End" ? keys.length - 1 : Math.max(0, Math.min(keys.length - 1, i + (e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : -1)));
      setAmount(keys[j]); $.amt.querySelector(`[data-amt="${keys[j]}"]`).focus();
    });
    function setAmount(k) { if (k === S.spec.amount || !AMOUNTS.some((a) => a[0] === k)) return; S.spec.amount = k; paintControls(); changed(); }
    if ($.fsrs) $.fsrs.addEventListener("click", () => { S.spec.count_fsrs = !S.spec.count_fsrs; paintControls(); changed(); });
    $.od.addEventListener("click", () => { S.spec.overdue = !S.spec.overdue; paintControls(); changed(); });
    $["why-b"].addEventListener("click", () => {   // the hint's "Include overdue cards": the switch above, turned on
      if (S.spec.overdue) return;
      S.spec.overdue = true; paintControls(); changed();
      $.od.focus({ preventScroll: true });
    });
    $.why.addEventListener("toggle", () => {
      if (!$.why.open || $.why.classList.contains("bare") || reduce()) return;
      $.why.querySelector(".cr-why-in").animate([{ opacity: 0, transform: "translateY(-3px)" }, { opacity: 1, transform: "none" }], { duration: ms(200), easing: "ease-out" });
      setTimeout(() => $.why.scrollIntoView({ block: "nearest", behavior: "smooth" }), 30);
    });
    $.how.addEventListener("toggle", () => {
      if (!$.how.open || reduce()) return;
      $.how.querySelector(".cr-how-in").animate([{ opacity: 0, transform: "translateY(-3px)" }, { opacity: 1, transform: "none" }], { duration: ms(220), easing: "ease-out" });
      setTimeout(() => $.how.scrollIntoView({ block: "nearest", behavior: "smooth" }), 30);
    });

    function paintControls() {
      const n = S.spec.exam_days, d = S.dates[n] || { rel: `${n} days` };
      $.num.textContent = d.rel;
      $["exam-d"].textContent = examText(n);
      $.step.querySelector('[data-step="-1"]').disabled = n <= 0;
      $.step.querySelector('[data-step="1"]').disabled = n >= 60;
      $.amt.querySelectorAll("[data-amt]").forEach((b) => { const on = b.dataset.amt === S.spec.amount; b.classList.toggle("on", on); b.setAttribute("aria-checked", on); b.tabIndex = on ? 0 : -1; });
      $.od.setAttribute("aria-checked", !!S.spec.overdue);
      $["od-s"].textContent = S.spec.overdue
        ? "Overdue cards join the cram as practice and stay overdue until you review them."
        : "Overdue cards wait for their regular review.";
      if ($.fsrs) {
        $.fsrs.setAttribute("aria-checked", S.spec.count_fsrs);
        $["fsrs-s"].textContent = S.spec.count_fsrs
          ? "The day after your exam, cards you knew come back later than planned, never sooner. Cards you missed keep their usual schedule. Until then, FSRS doesn't see your practice."
          : "FSRS never sees this practice. Your schedule stays exactly as it is.";
      }
      const od = !!S.spec.overdue;
      const how = [
        od ? "Lumen picks cards that aren't due yet, and overdue ones too. The ones you're most likely to forget by exam day come first."
          : "Lumen picks cards that aren't due yet. The ones you're most likely to forget by exam day come first.",
        "Your answers only decide when a card comes back today. Again, Hard and your first Good bring a card back later in this session. A second Good or Easy finishes it for today.",
        od ? "Cards due today, before your exam, or in the next few days get their regular review instead, so it stays a fair test."
          : "Cards due before your exam, or in the next few days, get their regular review instead, so it stays a fair test.",
        od ? "Overdue cards you cram stay overdue: it's practice, so they still wait for their regular review. Reviews you do work as usual."
          : "Reviews that are due always come first and work as usual.",
        !S.fsrs ? "Your scheduler doesn't see your answers."
          : S.spec.count_fsrs ? "During the cram, FSRS doesn't see your answers. The day after your exam, Lumen tells FSRS how each card went, using your first try on the last day you practised it in the past week. Cards you knew come back later, never sooner. Cards you missed keep their usual schedule" + (od ? ", and overdue ones you missed stay overdue" : "") + ". You can undo it until Anki syncs."
          : "FSRS doesn't see your answers, during the cram or after.",
        "The cram ends by itself the day after your exam.",
        "Cram runs in Anki on this computer. Your phone keeps showing your regular reviews.",
      ];
      $["how-l"].innerHTML = how.map((t) => `<li>${esc(t)}</li>`).join("");
      paintGo();
    }

    /* ---------- the tree ---------- */
    const keyOf = (r) => (r.pseudo ? "p" : "n") + r.node.id;
    function index(nodes, par) {
      for (const n of nodes) {
        S.by.set(n.id, n); S.parent.set(n.id, par);
        n.sub = [n.id]; n.total = n.direct || 0;
        index(n.children || [], n.id);
        for (const k of n.children || []) { n.sub.push(...k.sub); n.total += k.total; }
      }
    }
    function expand(scope) {   // the decks a scope covers: folders with everything under them, decks exactly
      const out = new Set();
      for (const f of scope.folders || []) { const n = S.by.get(f); if (n) n.sub.forEach((i) => out.add(i)); }
      for (const d of scope.decks || []) if (S.by.has(d)) out.add(d);
      return out;
    }
    function state(n) {   // "on", "off" or "mixed"
      if (!n.folder) return S.covered.has(n.id) ? "on" : "off";
      let on = 0, off = 0;
      if (n.direct > 0) S.covered.has(n.id) ? on++ : off++;
      for (const k of n.children) { const s = state(k); if (s === "on") on++; else if (s === "off") off++; else return "mixed"; }
      return off === 0 && on > 0 ? "on" : on === 0 ? "off" : "mixed";
    }
    function scope() {   // the shortest way to say what's ticked (Python normalises it again)
      const folders = [], decks = [];
      const visit = (n) => {
        const s = state(n);
        if (s === "on") { folders.push(n.id); return; }
        if (s === "off") return;
        if (S.covered.has(n.id) && n.direct > 0) decks.push(n.id);
        n.children.forEach(visit);
      };
      (S.nodes || []).forEach(visit);
      return { folders, decks };
    }
    function matches(n) { return !S.q || n.name.toLowerCase().includes(S.q); }
    function rows() {   // what's on screen, in order: [{node, pseudo, level}]
      const out = [];
      const hit = (n) => matches(n) || n.children.some(hit);
      const walk = (n, lv) => {
        if (S.q && !hit(n)) return;
        out.push({ node: n, pseudo: false, level: lv });
        if (!n.folder) return;
        const opened = S.open.has(n.id) || (S.q && n.children.some(hit));
        if (!opened) return;
        if (n.direct > 0 && (!S.q || matches(n))) out.push({ node: n, pseudo: true, level: lv + 1 });
        n.children.forEach((k) => walk(k, lv + 1));
      };
      (S.nodes || []).forEach((n) => walk(n, 1));
      return out;
    }
    function nameHTML(name) {
      if (!S.q) return esc(name);
      const i = name.toLowerCase().indexOf(S.q);
      return i < 0 ? esc(name) : esc(name.slice(0, i)) + `<mark>${esc(name.slice(i, i + S.q.length))}</mark>` + esc(name.slice(i + S.q.length));
    }
    let shown = new Set();
    function drawTree(fresh) {
      if (!S.nodes) return;
      const rs = rows();
      if (!rs.length) {
        $.tree.innerHTML = `<p class="cr-wait">${S.nodes.length ? `No deck or folder called “${esc(S.q)}”` : "You don't have any decks yet."}</p>`;
        shown = new Set(); paintSummary(); return;
      }
      if (!S.focus || !rs.some((r) => keyOf(r) === S.focus)) S.focus = keyOf(rs[0]);
      const had = document.activeElement && $.tree.contains(document.activeElement);
      const next = new Set();
      $.tree.innerHTML = rs.map((r) => {
        const n = r.node, k = keyOf(r);
        next.add(k);
        const s = r.pseudo ? (S.covered.has(n.id) ? "on" : "off") : state(n);
        const aria = s === "on" ? "true" : s === "off" ? "false" : "mixed";
        const name = r.pseudo ? `Cards directly in ${esc(n.name)}` : nameHTML(n.name);
        const count = r.pseudo ? n.direct : n.total;
        const isNew = !fresh && !shown.has(k) && !S.q ? " new" : "";
        return `<div class="cr-row ${s}${r.pseudo ? " pseudo" : ""}${isNew}" role="treeitem" data-k="${k}" aria-level="${r.level}" aria-checked="${aria}"`
          + `${n.folder && !r.pseudo ? ` aria-expanded="${S.open.has(n.id) || !!S.q}"` : ""} tabindex="${k === S.focus ? 0 : -1}" style="--lv:${r.level - 1}"`
          + ` title="${esc(r.pseudo ? n.full + " (only the cards not in its subdecks)" : n.full)}">`
          + `<span class="cr-chev${n.folder && !r.pseudo ? "" : " none"}${S.open.has(n.id) || S.q ? " open" : ""}" data-chev="1" aria-hidden="true">${n.folder && !r.pseudo ? I.chev : ""}</span>`
          + `<span class="cr-ck" aria-hidden="true">${s === "on" ? I.tick : s === "mixed" ? I.bar : ""}</span>`
          + `<span class="cr-nm">${name}</span><span class="cr-n">${count ? count.toLocaleString() : ""}</span></div>`;
      }).join("");
      shown = next;
      if (had) { const f = $.tree.querySelector(`[data-k="${S.focus}"]`); if (f) f.focus({ preventScroll: true }); }
      paintSummary();
    }
    function rowNode(el) { const k = el.dataset.k; return { node: S.by.get(+k.slice(1)), pseudo: k[0] === "p", key: k }; }
    function toggle(r) {
      const n = r.node;
      if (r.pseudo || !n.folder) { if (S.covered.has(n.id)) S.covered.delete(n.id); else S.covered.add(n.id); }
      else if (state(n) === "on") n.sub.forEach((i) => S.covered.delete(i));
      else n.sub.forEach((i) => S.covered.add(i));
      S.focus = r.key;
      drawTree(true); changed();
    }
    function setOpen(n, on) {
      if (!n.folder || S.q) return;
      if (on) S.open.add(n.id); else S.open.delete(n.id);
      drawTree(false);
    }
    $.tree.addEventListener("click", (e) => {
      const el = e.target.closest(".cr-row"); if (!el) return;
      const r = rowNode(el);
      if (e.target.closest("[data-chev]") && r.node.folder && !r.pseudo) { S.focus = r.key; setOpen(r.node, !S.open.has(r.node.id)); el.focus && $.tree.querySelector(`[data-k="${r.key}"]`).focus({ preventScroll: true }); return; }
      toggle(r);
      const f = $.tree.querySelector(`[data-k="${r.key}"]`); if (f) f.focus({ preventScroll: true });
    });
    $.tree.addEventListener("keydown", (e) => {
      const el = e.target.closest && e.target.closest(".cr-row"); if (!el) return;
      const all = [...$.tree.querySelectorAll(".cr-row")], i = all.indexOf(el), r = rowNode(el);
      const go = (j) => { const t = all[Math.max(0, Math.min(all.length - 1, j))]; if (!t) return; S.focus = t.dataset.k; all.forEach((x) => (x.tabIndex = x === t ? 0 : -1)); t.focus(); t.scrollIntoView({ block: "nearest" }); };
      if (e.key === "ArrowDown") go(i + 1);
      else if (e.key === "ArrowUp") go(i - 1);
      else if (e.key === "Home") go(0);
      else if (e.key === "End") go(all.length - 1);
      else if (e.key === "ArrowRight") {
        if (r.node.folder && !r.pseudo && !S.open.has(r.node.id) && !S.q) { setOpen(r.node, true); $.tree.querySelector(`[data-k="${r.key}"]`).focus(); }
        else if (r.node.folder && !r.pseudo) go(i + 1);
      } else if (e.key === "ArrowLeft") {
        if (r.node.folder && !r.pseudo && S.open.has(r.node.id) && !S.q) { setOpen(r.node, false); $.tree.querySelector(`[data-k="${r.key}"]`).focus(); }
        else {
          const pid = r.pseudo ? r.node.id : S.parent.get(r.node.id);
          const p = pid != null && $.tree.querySelector(`[data-k="n${pid}"]`);
          if (p) go(all.indexOf(p));
        }
      } else if (e.key === " " || e.key === "Enter") { toggle(r); const f = $.tree.querySelector(`[data-k="${r.key}"]`); if (f) f.focus(); }
      else return;
      e.preventDefault(); e.stopPropagation();
    });
    $.tree.addEventListener("focusin", (e) => { const el = e.target.closest(".cr-row"); if (el) S.focus = el.dataset.k; });
    $.q.addEventListener("input", () => { S.q = $.q.value.trim().toLowerCase(); drawTree(true); });
    $.q.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown" || e.key === "Enter") {
        const f = $.tree.querySelector(".cr-row"); if (!f) return;
        e.preventDefault(); e.stopPropagation();
        S.focus = f.dataset.k; f.tabIndex = 0; f.focus();
      }
    });
    $.clear.addEventListener("click", () => { S.covered.clear(); drawTree(true); changed(); });

    function paintSummary() {
      if (!S.nodes) { $.sum.textContent = "Counting your cards…"; $.clear.hidden = true; return; }
      const sc = scope(), dids = expand(sc);
      let cards = 0;
      dids.forEach((i) => { cards += (S.by.get(i) || {}).direct || 0; });
      $.sum.textContent = dids.size ? `${pl(cards, "card")} in ${pl(dids.size, "deck")}` : "Choose at least one deck or folder.";
      $.sum.classList.toggle("warn", !dids.size);
      $.clear.hidden = !dids.size;
    }

    /* ---------- the preview (from Python) ---------- */
    function current() {
      const sc = S.nodes ? scope() : S.spec.scope;
      return { scope: sc, exam_days: S.spec.exam_days, amount: S.spec.amount, count_fsrs: !!(S.canCount && S.spec.count_fsrs), overdue: !!S.spec.overdue, edit: S.edit };
    }
    const empty = (sc) => !(sc.folders.length || sc.decks.length);
    function changed() {
      S.pending = true; paintGo();
      clearTimeout(S.timer);
      S.timer = setTimeout(ask, 120);   // a held + or a run of ticks sends one request
    }
    function ask() {
      S.timer = 0;
      const sp = current();
      if (empty(sp.scope)) { S.pending = false; S.prev = null; showPreview({ line1: "Tick what your exam covers to see your plan.", line2: "", line3: "", chart: [], can_start: false, empty: null, why: null }); paintGo(); return; }
      cmd("preview:" + JSON.stringify(sp));
    }
    function showPreview(p) {
      const none = !p.chart || !p.chart.length;
      $.l1.textContent = p.empty ? "Nothing to cram here yet" : p.line1 || "";
      $.l2.textContent = p.empty || p.line2 || "";
      $.l3.textContent = p.empty ? "" : p.line3 || "";
      const data = none ? Array.from({ length: 14 }, () => ({ label: "", reviews: 0, cram: 0, exam: false })) : p.chart;
      const top = Math.max(1, ...data.map((d) => (d.reviews || 0) + (d.cram || 0)));
      const ex = data.findIndex((d) => d.exam), say = [];
      $.chart.querySelectorAll(".cr-c").forEach((col, i) => {
        const d = data[i] || { reviews: 0, cram: 0 }, r = d.reviews || 0, c = d.cram || 0;
        col.querySelector(".rev").style.height = (r / top) * 100 + "%";
        col.querySelector(".cram").style.height = (c / top) * 100 + "%";
        col.classList.toggle("exam", !!d.exam);
        col.classList.toggle("after", ex >= 0 && i > ex);
        const lab = d.exam ? "Exam" : i === 0 ? "Today" : (i % 3 === 0 && (ex < 0 || Math.abs(i - ex) > 1) ? d.label : "");
        col.querySelector(".tb-lab").textContent = none ? "" : lab;
        const day = d.exam ? "Exam day" : i === 0 ? "Today" : d.label || "";
        col.title = none ? "" : `${day}: about ${r.toLocaleString()} regular review${r === 1 ? "" : "s"}${c ? ` and ${c.toLocaleString()} to cram` : ""}`;
        if (!none && i < 7) say.push(`${day} ${r.toLocaleString()} reviews${c ? ", " + c.toLocaleString() + " cram" : ""}`);
      });
      $.chart.classList.toggle("none", none);
      $.chart.parentElement.classList.toggle("none", none);
      $.chart.setAttribute("aria-label", none ? "No preview yet" : "Each day until the exam: " + say.join("; ") + "…");
      showWhy(p.why);
    }
    function showWhy(w) {   // "Why not more?": folded while there's a plan, open (and no toggle) when nothing can be crammed
      if (!w || !w.lines || !w.lines.length) { $.why.hidden = true; $.why.parentElement.classList.remove("bare-why"); return; }
      const bare = !!w.open, was = !$.why.hidden && !$.why.classList.contains("bare");
      $["why-l"].innerHTML = w.lines.map((l) => `<li><b>${Number(l.n).toLocaleString()}</b> ${esc(l.text)}</li>`).join("");
      $["why-t"].textContent = w.hint || "";
      $["why-b"].hidden = !(w.action === "overdue" && !S.spec.overdue);
      $["why-h"].hidden = !w.hint;
      $.why.classList.toggle("bare", bare);
      $.why.parentElement.classList.toggle("bare-why", bare);   // nothing to cram: the reasons take the chart's place
      if (bare) $.why.open = true;
      else if (!was) $.why.open = false;   // (a plan came back: fold it, unless it was already showing as a disclosure)
      $.why.hidden = false;
    }
    function paintGo() {
      const sp = current(), can = !S.busy && !S.pending && !empty(sp.scope) && (S.edit || (S.prev && S.prev.can_start));
      $.go.disabled = !can;
      $.go.textContent = S.busy ? (S.edit ? "Saving…" : "Starting…") : S.edit ? "Save changes" : "Start cramming";
    }
    function save() {
      if ($.go.disabled) return;
      cmd("save:" + JSON.stringify(Object.assign(current(), { start: !S.edit })));
    }

    paintControls();
    paintSummary();
    ask();   // the preview doesn't need the tree: the starting scope is already known
    cmd("tree");

    me = {
      tree(t) {
        S.nodes = (t && t.nodes) || [];
        index(S.nodes, null);
        S.covered = expand(S.spec.scope || {});
        (t.open || []).forEach((i) => S.open.add(i));
        const picked = [...(S.spec.scope.folders || []), ...(S.spec.scope.decks || [])];
        for (const id of picked) { let p = S.parent.get(id); while (p != null) { S.open.add(p); p = S.parent.get(p); } }
        if (picked.length) S.focus = "n" + picked[0];
        drawTree(true);
        if (picked.length) { const f = $.tree.querySelector(`[data-k="n${picked[0]}"]`); if (f) $.tree.scrollTop = Math.max(0, f.offsetTop - $.tree.clientHeight / 2 + f.offsetHeight / 2); }
        if (!S.fitted) { S.fitted = true; setTimeout(() => window.lumenBreak && lumenBreak.fit && lumenBreak.fit(), 30); }
      },
      preview(p) {
        if (S.timer) return;   // a newer choice is waiting to be sent
        S.prev = p; S.pending = false;
        showPreview(p);
        paintGo();
      },
      busy(on) { S.busy = !!on; paintGo(); },
      error(text) { S.busy = false; S.pending = false; $.l1.textContent = String(text || "Something went wrong."); $.l2.textContent = ""; $.l3.textContent = ""; paintGo(); },
    };
    return {
      footer: () => foot,
      onEnter: save,
      onEsc(e) {
        if (document.activeElement === $.q && $.q.value) { $.q.value = ""; S.q = ""; drawTree(true); return true; }
        return false;
      },
      onKey(e) {
        const a = document.activeElement;
        if ((e.ctrlKey || e.metaKey) && !e.altKey && (e.key === "f" || e.key === "F")) { e.preventDefault(); $.q.focus(); $.q.select(); return true; }
        if (a === $.q || (a && a.tagName === "INPUT")) return false;
        if (e.key === "+" || e.key === "=") { e.preventDefault(); $.step.querySelector('[data-step="1"]').click(); return true; }
        if (e.key === "-" || e.key === "_") { e.preventDefault(); $.step.querySelector('[data-step="-1"]').click(); return true; }
        if ((e.key === "ArrowUp" || e.key === "ArrowDown") && a && $.step.contains(a)) {
          e.preventDefault(); $.step.querySelector(`[data-step="${e.key === "ArrowUp" ? 1 : -1}"]`).click(); return true;
        }
        return false;
      },
      onShow() {},
      subtitle: () => (S.edit ? `${S.label || "Your"} cram` : "Practice before an exam"),
    };
  }

  window.lumenCram = {
    mount,
    tree: (d) => me && me.tree(d),
    preview: (d) => me && me.preview(d),
    busy: (on) => me && me.busy(on),
    error: (t) => me && me.error(t),
  };
})();
