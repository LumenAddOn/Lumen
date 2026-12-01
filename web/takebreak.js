/* The Schedule window (takebreak.py): three tabs, Postpone · Catch up · Cram, in one small window.

   Postpone and Catch up share one pane: how many days, whether intervals stretch a little, and a two-week
   preview (a ghost bar for what's due now beside a solid bar for after). The page only sends a choice
   (mode, days, switch); Python checks it, works out the plan and sends the preview back.
   Cram is its own pane (web/cram.js, window.lumenCram), mounted here; it talks to Python through the
   lumen:break:cram:* verbs and hands this page its footer and its Enter / Esc behaviour.
   The panes sit on top of each other, so the window is as tall as the tallest one and switching tabs
   never resizes it; they cross-fade (a plain fade under reduced motion) and input is never blocked.
   Enter presses the active pane's main button (unless another control has focus), Esc cancels,
   + / − (or ↑ ↓) change the days, ←/→ (Home/End) move between the tabs. */
(function () {
  const reduce = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  const send = (verb, v) => (window.lumenCmd || window.pycmd)("lumen:break:" + verb + (v ? ":" + JSON.stringify(v) : ""));
  const days = (n) => `${n} day${n === 1 ? "" : "s"}`;
  const COPY = {
    away: {
      lead: "Before a trip or a busy week: your reviews wait for you, so you don't come back to a pile.",
      label: "Postpone by",
      button: (n) => `Postpone ${days(n)}`,
    },
    catch: {
      lead: "Behind on reviews? Spread what's overdue over the next few days instead of all today, most urgent first.",
      label: "Spread it over",
      button: (n) => `Spread over ${days(n)}`,
    },
  };
  const TAB_NAMES = { away: "Postpone", catch: "Catch up", cram: "Cram" };
  // a calendar with today's square filled in: the same glyph as the home screen's Schedule button (home.js)
  const ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    + '<rect x="3.5" y="5.5" width="17" height="15" rx="2.6"/><path d="M8 3.5v4M16 3.5v4M3.5 10.5h17"/>'
    + '<rect x="13.2" y="13.6" width="4.2" height="3.9" rx="1" fill="currentColor" stroke="none"/></svg>';
  const st = { mode: "away", pmode: "away", tabs: ["away", "catch", "cram"], days: { away: 7, catch: 7 }, stretch: true,
    limits: { away: [1, 60], catch: [2, 30] }, scope: "", undo: "Ctrl+Z", data: null, busy: false };
  let $ = {}, timer = 0, built = false, cram = null, fitted = 0;

  const choice = () => ({ mode: st.pmode, days: st.days[st.pmode], stretch: st.stretch });
  const canGo = () => !st.busy && st.data && st.data.mode === st.pmode && st.data.days === st.days[st.pmode] && st.data.count > 0;
  const paneOf = (m) => (m === "cram" ? "cram" : "p");

  /* ---------- hold − or + to keep counting (Cram's exam stepper uses this too) ---------- */
  // root: a .stepper with [data-step="-1"] and [data-step="1"] buttons; step(d) changes the value
  window.lumenStepper = function (root, step) {
    let rep = 0;
    root.addEventListener("pointerdown", (e) => {
      const b = e.target.closest("[data-step]"); if (!b || e.button !== 0 || b.disabled) return;
      const d = +b.dataset.step;
      step(d);
      clearTimeout(rep);
      const again = (wait) => { rep = setTimeout(() => { if (b.disabled) return; step(d); again(70); }, wait); };
      again(420);
      const stop = () => { clearTimeout(rep); removeEventListener("pointerup", stop, true); removeEventListener("pointercancel", stop, true); };
      addEventListener("pointerup", stop, true); addEventListener("pointercancel", stop, true);
    });
    root.addEventListener("click", (e) => { const b = e.target.closest("[data-step]"); if (b && e.detail === 0) step(+b.dataset.step); });   // (keyboard)
  };

  function build() {
    const main = document.createElement("main");
    main.className = "tb"; main.setAttribute("aria-labelledby", "tb-t");
    main.innerHTML = `
      <header class="tb-head">
        <div class="tb-ic">${ICON}</div>
        <div class="tb-ht"><h1 id="tb-t">Schedule</h1><p class="tb-scope" id="tb-scope"></p></div>
      </header>
      <div class="seg tb-seg" role="tablist" aria-label="What to do"></div>
      <div class="tb-panes">
        <section class="tb-pane" data-pane="p" id="tb-pane-p" role="tabpanel">
          <p class="tb-lead" id="tb-lead"></p>
          <div class="group tb-group">
            <div class="row">
              <label id="tb-days-l">${COPY.away.label}<small id="tb-days-s"></small></label>
              <div class="stepper" id="tb-step" role="group" aria-labelledby="tb-days-l">
                <button data-step="-1" aria-label="One day fewer">−</button><span class="num" id="tb-num" aria-live="polite"></span><button data-step="1" aria-label="One day more">+</button>
              </div>
            </div>
            <div class="row">
              <label for="tb-ivl">Stretch intervals a little too<small id="tb-ivl-s"></small></label>
              <label class="switch"><input type="checkbox" id="tb-ivl" checked><span></span></label>
            </div>
          </div>
          <section class="tb-prev" aria-live="polite">
            <p class="tb-l1" id="tb-l1">Counting your reviews…</p>
            <p class="tb-l2" id="tb-l2"></p>
            <div class="tb-chart" id="tb-chart" role="img"></div>
            <div class="tb-legend" aria-hidden="true"><span><i class="now"></i>Due now</span><span><i class="after"></i>After</span></div>
          </section>
        </section>
        <section class="tb-pane" data-pane="cram" id="tb-pane-cram" role="tabpanel" aria-label="Cram"></section>
      </div>
      <footer class="tb-foot">
        <div class="tb-fp" data-pane="p">
          <span class="tb-hint" id="tb-hint"></span>
          <button class="pill" id="tb-cancel">Cancel</button>
          <button class="pill accent" id="tb-go" disabled></button>
        </div>
      </footer>`;
    document.body.appendChild(main);
    for (const id of ["scope", "lead", "days-l", "days-s", "num", "ivl", "ivl-s", "l1", "l2", "chart", "hint", "cancel", "go", "step"]) $[id] = document.getElementById("tb-" + id);
    $.seg = main.querySelector(".tb-seg");
    $.foot = main.querySelector(".tb-foot");
    // the chart's 14 columns, made once so the bars glide to their new heights
    const now = new Date(), wk = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
    let h = "";
    for (let i = 0; i < 14; i++) {
      const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() + i);
      const lab = i === 0 ? "Today" : i % 3 === 0 ? wk[d.getDay()] : "";
      h += `<div class="tb-c" data-i="${i}" data-day="${i === 0 ? "Today" : wk[d.getDay()] + " " + d.getDate()}"><div class="tb-bars"><i class="tb-b now"></i><i class="tb-b after"></i></div><span class="tb-lab">${lab}</span></div>`;
    }
    $.chart.innerHTML = h;
    $.seg.addEventListener("click", (e) => { const b = e.target.closest("[data-mode]"); if (b) setMode(b.dataset.mode); });
    lumenStepper($.step, step);
    $.ivl.addEventListener("change", () => { st.stretch = $.ivl.checked; changed(); });
    $.cancel.addEventListener("click", () => send("cancel"));
    $.go.addEventListener("click", go);
    document.addEventListener("keydown", onKey, true);
    main.querySelectorAll(".tb-pane").forEach((p) => p.addEventListener("scroll", edges, { passive: true }));
    addEventListener("resize", () => { growChart(); edges(); });
    new ResizeObserver(() => { growChart(); edges(); }).observe(main.querySelector(".tb-panes"));
    built = true;
  }

  function tabs() {
    $.seg.innerHTML = st.tabs.map((m) => `<button role="tab" id="tb-tab-${m}" data-mode="${m}" aria-controls="tb-pane-${paneOf(m)}">${TAB_NAMES[m]}</button>`).join("");
    $.seg.classList.toggle("three", st.tabs.length > 2);
  }

  function step(d) {
    const m = st.pmode, [lo, hi] = st.limits[m], n = Math.max(lo, Math.min(hi, st.days[m] + d));
    if (n === st.days[m]) return;
    st.days[m] = n;
    changed();
  }

  function setMode(m) {
    if (!st.tabs.includes(m) || m === st.mode) return;
    const was = st.mode;
    st.mode = m;
    if (m !== "cram") st.pmode = m;
    if (paneOf(was) !== paneOf(m)) showPane(m, true);
    if (m === "cram") { send("set", { mode: "cram" }); paint(); if (cram && cram.onShow) cram.onShow(); return; }
    changed(paneOf(was) === "p");
  }

  // the panes cross-fade (CSS: .tb-pane.on), the footer follows; the one you leave can't take clicks or focus
  function showPane(m, animate) {
    const key = paneOf(m);
    document.querySelectorAll(".tb-pane").forEach((p) => {
      const on = p.dataset.pane === key;
      p.classList.toggle("on", on);
      p.inert = !on;
      p.setAttribute("aria-labelledby", "tb-tab-" + (key === "cram" ? "cram" : st.pmode));
    });
    $.foot.querySelectorAll(".tb-fp").forEach((f) => { const on = f.dataset.pane === key; f.classList.toggle("on", on); f.inert = !on; });
    document.documentElement.classList.toggle("tb-still", !animate);
    $.scope.textContent = key === "cram" && cram && cram.subtitle ? cram.subtitle() : st.scope;
    $.scope.title = $.scope.textContent;
  }

  /* ---------- the controls follow the choice; the preview comes back from Python ---------- */
  function paint(fade) {
    const m = st.pmode, c = COPY[m], n = st.days[m], [lo, hi] = st.limits[m];
    $.seg.querySelectorAll("[data-mode]").forEach((b) => { const on = b.dataset.mode === st.mode; b.classList.toggle("on", on); b.setAttribute("aria-selected", on); b.tabIndex = on ? 0 : -1; });
    $["days-l"].firstChild.nodeValue = c.label;
    $["days-s"].textContent = `${lo} to ${hi} days`;
    $.num.textContent = days(n);
    $.step.querySelector('[data-step="-1"]').disabled = n <= lo;
    $.step.querySelector('[data-step="1"]').disabled = n >= hi;
    $.go.textContent = st.busy ? "Moving…" : c.button(n);
    $.go.disabled = !canGo();
    $.ivl.checked = st.stretch;
    $.hint.textContent = `Undo any time with ${st.undo}`;
    if ($.lead.textContent !== c.lead) {
      $.lead.textContent = c.lead;
      if (fade && !reduce()) $.lead.animate([{ opacity: 0, transform: "translateY(3px)" }, { opacity: 1, transform: "none" }], { duration: lumenMs(260), easing: "ease-out" });
    }
    if (paneOf(st.mode) === "p") { $.scope.textContent = st.scope; $.scope.title = st.scope; }
  }

  function changed(fade) {
    paint(fade);
    clearTimeout(timer);
    timer = setTimeout(() => send("set", choice()), 90);   // a held + sends one request, not twenty
  }

  function go() {
    if (st.mode === "cram") { if (cram && cram.onEnter) cram.onEnter(); return; }
    if (!canGo()) return;
    send("apply", choice());
  }

  // Enter is ignored for 0.6 s after the window opens, and when it's held down (auto-repeat), so a
  // press still on its way (a remote's, or a key held from the screen before) can't confirm a change
  let openedAt = performance.now();
  function onKey(e) {
    const a = document.activeElement;
    const inCram = st.mode === "cram" && cram;
    if (e.key === "Enter" && (e.repeat || performance.now() - openedAt < 600)) { e.preventDefault(); e.stopPropagation(); return; }
    if (e.key === "Escape") {
      if (inCram && cram.onEsc && cram.onEsc(e)) { e.preventDefault(); e.stopPropagation(); return; }
      e.preventDefault(); e.stopPropagation(); send("cancel"); return;
    }
    const inSeg = a && a.closest && a.closest(".tb-seg");
    if (inSeg && ["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) {
      e.preventDefault();
      const i = st.tabs.indexOf(st.mode), n = st.tabs.length;
      const j = e.key === "Home" ? 0 : e.key === "End" ? n - 1 : (i + (e.key === "ArrowRight" ? 1 : -1) + n) % n;   // a cycle
      setMode(st.tabs[j]);
      $.seg.querySelector(`[data-mode="${st.mode}"]`).focus();
      return;
    }
    if (inCram) { if (cram.onKey && cram.onKey(e)) return; }
    if (e.key === "Enter" && !e.isComposing) {
      // Enter presses the main button only from that button or from no control at all; on −/+, a tab, a
      // switch, a tree row or Cancel it does what that control does (its own handler runs)
      if (a && a !== $.go && a.matches && a.matches("button, input, select, textarea, a[href], [tabindex], summary")) return;
      e.preventDefault();
      go();
      return;
    }
    if (inCram) return;
    if (e.key === "+" || e.key === "=" || e.key === "ArrowUp") { e.preventDefault(); step(1); }
    else if (e.key === "-" || e.key === "_" || e.key === "ArrowDown") { e.preventDefault(); step(-1); }
  }

  function chart(d) {
    const before = d.before || [], after = d.after || [];
    const top = Math.max(1, ...before, ...after);
    const say = [];
    $.chart.querySelectorAll(".tb-c").forEach((col, i) => {
      const b = before[i] || 0, a = after[i] || 0;
      col.querySelector(".now").style.height = (b / top) * 100 + "%";
      col.querySelector(".after").style.height = (a / top) * 100 + "%";
      col.title = `${col.dataset.day}: ${b.toLocaleString()} due now, ${a.toLocaleString()} after`;
      if (i < 7) say.push(`${col.dataset.day} ${a.toLocaleString()}`);
    });
    $.chart.setAttribute("aria-label", "Reviews due each day after this change: " + say.join(", ") + "…");
  }

  // the window grows to fit the tallest pane (on any screen and text size, up to a sensible size: past that
  // the pane scrolls between the fixed tabs and buttons), so nothing is ever cut off
  const MAX_H = 900;
  function fit() {
    const root = document.documentElement;
    root.classList.add("tb-measure");
    const h = Math.ceil(document.querySelector(".tb").getBoundingClientRect().height);
    root.classList.remove("tb-measure");
    const want = Math.min(h, MAX_H);
    if (want > fitted) { fitted = want; send("fit", want); }
    growChart();
    edges();
  }
  // Postpone's chart grows into the room the taller Cram pane leaves (a little: up to 250px), instead of a gap
  function growChart() {
    const p = document.getElementById("tb-pane-p"); if (!p || !$.chart) return;
    $.chart.style.height = "128px";
    const last = p.lastElementChild; if (!last) return;
    const extra = Math.floor(p.getBoundingClientRect().bottom - parseFloat(getComputedStyle(p).paddingBottom) - last.getBoundingClientRect().bottom);
    $.chart.style.height = 128 + Math.max(0, Math.min(122, extra)) + "px";
  }
  // a pane that scrolls fades at the edge where more is hidden
  function edges() {
    document.querySelectorAll(".tb-pane").forEach((p) => {
      p.classList.toggle("fade-t", p.scrollTop > 1);
      p.classList.toggle("fade-b", p.scrollTop + p.clientHeight < p.scrollHeight - 1);
    });
  }

  window.lumenBreak = {
    init(s) {
      openedAt = performance.now();
      if (!built) build();
      st.tabs = Array.isArray(s.tabs) && s.tabs.length ? s.tabs.filter((m) => TAB_NAMES[m]) : ["away", "catch"];
      if (!s.cram || !window.lumenCram) st.tabs = st.tabs.filter((m) => m !== "cram");
      const mode = st.tabs.includes(s.mode) ? s.mode : "away";
      Object.assign(st, { mode, pmode: mode === "cram" ? "away" : mode, days: Object.assign({}, st.days, s.days || {}), stretch: s.stretch !== false,
        limits: s.limits || st.limits, scope: s.scope || "", undo: s.undo || st.undo });
      tabs();
      if (st.tabs.includes("cram") && !cram) {
        const pane = document.getElementById("tb-pane-cram");
        cram = lumenCram.mount(pane, Object.assign({ undo: st.undo }, s.cram));
        const f = cram.footer();
        f.classList.add("tb-fp"); f.dataset.pane = "cram";
        $.foot.appendChild(f);
      } else if (!st.tabs.includes("cram")) {
        document.getElementById("tb-pane-cram").remove();
      }
      paint();
      showPane(st.mode, false);
      $.seg.querySelector(`[data-mode="${st.mode}"]`).focus({ preventScroll: true });
      if (st.mode === "cram" && cram && cram.onShow) cram.onShow();
      requestAnimationFrame(() => document.documentElement.classList.remove("tb-still"));
      setTimeout(fit, 60);
    },
    preview(d) {
      if (!built) return;
      if (d.mode !== st.pmode || d.days !== st.days[st.pmode]) return;   // an older answer: a newer one is on its way
      st.data = d;
      $.l1.textContent = d.line1;
      $.l2.textContent = d.line2 || "";
      $["ivl-s"].textContent = d.ivl || "";
      chart(d);
      paint();
      fit();
    },
    busy(on) { st.busy = !!on; if (built) paint(); },
    error(text) {
      if (!built) build();
      st.busy = false;
      $.l1.textContent = String(text || "Something went wrong.");
      $.l2.textContent = "";
      paint();
    },
    fit,   // (the Cram pane calls it when its content first settles)
  };

  const start = () => send("ready");
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})();
