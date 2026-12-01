/* Lumen home screen.
   Header (date + greeting) · customizable stat tiles · decks · side column
   (coming up, activity). "Customize" toggles any card; changes
   apply instantly and are saved. The greeting animation plays only when Python
   says so (first visit of a session, or when morning/afternoon/evening changes). */
(function () {
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const reduce = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  const ms = (x) => (window.lumenMs || ((v) => v))(x);
  const pct = (x) => (x == null ? "None yet" : (x * 100).toFixed(1) + "%");   // no reviews in that window yet
  const WIDGETS = [
    ["today", "Today's goal"], ["streak", "Streak"], ["retention", "Retention"], ["due", "Due tomorrow"], ["time", "Time today"],
    ["forecast", "Coming up"], ["heatmap", "Activity"],
  ];
  const I = {
    game: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M7.5 7h9a4.5 4.5 0 0 1 4.4 5.4l-.9 4.3a2.4 2.4 0 0 1-4.2 1l-1.6-2.1h-4.4l-1.6 2.1a2.4 2.4 0 0 1-4.2-1l-.9-4.3A4.5 4.5 0 0 1 7.5 7z"/><path d="M8 10.2v3M6.5 11.7h3"/><circle cx="15.8" cy="10.6" r=".6" fill="currentColor"/><circle cx="17" cy="12.6" r=".6" fill="currentColor"/></svg>',
    gear: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/></svg>',
    // Schedule: a calendar with today's square filled in (the same glyph heads the Schedule window: takebreak.js)
    sched: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="3.5" y="5.5" width="17" height="15" rx="2.6"/><path d="M8 3.5v4M16 3.5v4M3.5 10.5h17"/><rect x="13.2" y="13.6" width="4.2" height="3.9" rx="1" fill="currentColor" stroke="none"/></svg>',
    // the overdue banner: a calendar with an arrow leaving it (spreading reviews out)
    later: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12.5 19.5H6A2.5 2.5 0 0 1 3.5 17V8A2.5 2.5 0 0 1 6 5.5h10A2.5 2.5 0 0 1 18.5 8v3.5"/><path d="M8 3.5v3.5M14 3.5v3.5M3.5 10h15"/><path d="M15 17h6M18.5 14.5 21 17l-2.5 2.5"/></svg>',
    close: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M7 7l10 10M17 7 7 17"/></svg>',
    // Cram: a graduation cap
    cram: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M2.8 9.6 12 5.2l9.2 4.4L12 14z"/><path d="M6.8 11.7v4c0 1.4 2.3 2.8 5.2 2.8s5.2-1.4 5.2-2.8v-4"/><path d="M21.2 9.6v4.6"/></svg>',
    more: '<svg viewBox="0 0 24 24" fill="currentColor"><circle cx="6" cy="12" r="1.7"/><circle cx="12" cy="12" r="1.7"/><circle cx="18" cy="12" r="1.7"/></svg>',
    flame: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 2c1 3.5-1.5 5-1.5 7.5 0 1.4 1 2.5 2.3 2.5 1.6 0 2.4-1.4 2.2-3.2 2.3 1.6 4 4.3 4 7.2A7 7 0 0 1 5 16c0-4.6 3.6-7.4 4.9-10.3C10.6 4.3 11 3 12 2z"/></svg>',
  };

  // Wrap the part of `t` (first `upto` characters) that is the person's name in the accent colour.
  function helloHTML(t, name, upto) {
    const shown = upto == null ? t : t.slice(0, upto);
    const i = name ? t.lastIndexOf(name) : -1;
    if (i < 0 || shown.length <= i) return esc(shown);
    return esc(shown.slice(0, i)) + `<span class="h-name">${esc(shown.slice(i, i + name.length))}</span>` + esc(shown.slice(i + name.length));
  }
  let nudgeOff = false;   // × on the overdue banner: hidden for this page, even if numbers built before it say otherwise
  window.lumenHomeApp = function (host, data) {
    let d = data, W = Object.assign({}, d.widgets);
    const shown = (k) => !!W[k];
    if (d.decks) document.documentElement.classList.add("lumen-home2");
    let t, goalPct, mins, ringFrac = 0, rendered = false;
    // Retention: today (this Anki day), the last 7 or the last 30 days; switched right on the tile
    const RSPANS = [[1, "Today", "Today"], [7, "7D", "Last 7 days"], [30, "30D", "Last 30 days"]];
    let span = [1, 7, 30].includes(+d.ret_span) ? +d.ret_span : 30;
    const ret = () => (d.stats.retention && d.stats.retention[span]) || [span === 30 ? d.stats.retention30 : null, 0];
    const retTitle = () => {
      const [, n] = ret(), long = RSPANS.find((x) => x[0] === span)[2].toLowerCase();
      return ` title="${n ? `${n.toLocaleString()} review${n === 1 ? "" : "s"} of cards you already knew, ${long}` : `No reviews of cards you already knew ${long === "today" ? "yet today" : long}`}"`;
    };
    function setSpan(k, focus) {
      if (k === span || ![1, 7, 30].includes(k)) return;
      span = k; d.ret_span = k;
      const tile = host.querySelector('.h-tile[data-w="retention"]'); if (!tile) return;
      tile.querySelectorAll(".h-seg button").forEach((b) => {
        const on = +b.dataset.span === k;
        b.classList.toggle("on", on); b.setAttribute("aria-checked", on); b.tabIndex = on ? 0 : -1;
        if (on && focus) b.focus();
      });
      const v = tile.querySelector(".v");
      v.textContent = pct(ret()[0]); v.title = retTitle().slice(8, -1);
      if (!reduce()) v.animate([{ opacity: 0.35, transform: "translateY(3px)" }, { opacity: 1, transform: "none" }], { duration: (window.lumenMs || ((x) => x))(220), easing: "cubic-bezier(.2,.9,.3,1)" });
      lumenCmd("lumen:home:ret:" + k);
    }
    host.addEventListener("click", (e) => {
      const b = e.target.closest(".h-seg button"); if (b) setSpan(+b.dataset.span);
    });
    host.addEventListener("keydown", (e) => {   // arrow keys move along the switch, as in any radio group
      if (!e.target.closest || !e.target.closest(".h-seg") || !["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
      e.preventDefault();
      const i = RSPANS.findIndex((x) => x[0] === span);
      const j = e.key === "Home" ? 0 : e.key === "End" ? RSPANS.length - 1 : Math.max(0, Math.min(RSPANS.length - 1, i + (e.key === "ArrowRight" ? 1 : -1)));
      setSpan(RSPANS[j][0], true);
    });
    const derive = () => { t = d.stats.today; goalPct = d.goal ? t.reviews / d.goal : 0; mins = Math.round(t.seconds / 60); };
    derive();

    const tiles = {
      today: () => `<div class="h-tile" data-w="today"><div class="h-ring">${lumenRing(ringFrac, 46, 5)}</div><div><div class="k">Today</div>
        <div class="v">${t.reviews}<small> / ${d.goal}</small></div><div class="s">${goalPct >= 1 ? "Goal reached 🎉" : Math.max(0, d.goal - t.reviews) + " to go"}</div></div></div>`,
      streak: () => `<div class="h-tile" data-w="streak"><div class="k">Streak</div><div class="v">${d.stats.streak > 0 ? `<span class="flame">${I.flame}</span>` : ""}${d.stats.streak}<small> day${d.stats.streak === 1 ? "" : "s"}</small></div><div class="s">Best ${d.stats.best_streak}</div></div>`,
      retention: () => `<div class="h-tile" data-w="retention"><div class="k">Retention</div><div class="v"${retTitle()}>${pct(ret()[0])}</div>
        <div class="h-seg" role="radiogroup" aria-label="Retention over">${RSPANS.map(([k, short, long]) => `<button role="radio" data-span="${k}" title="${long}" aria-label="${long}" aria-checked="${k === span}" tabindex="${k === span ? 0 : -1}"${k === span ? ' class="on"' : ""}>${short}</button>`).join("")}</div></div>`,
      due: () => `<div class="h-tile" data-w="due"><div class="k">Due tomorrow</div><div class="v">${(d.stats.forecast[1] || 0).toLocaleString()}</div><div class="s">${d.stats.daily_avg}/day lately</div></div>`,
      time: () => `<div class="h-tile" data-w="time"><div class="k">Time today</div><div class="v">${mins}<small> min</small></div><div class="s">${t.reviews ? Math.round(t.seconds / Math.max(1, t.reviews)) + "s per card" : "Not started yet"}</div></div>`,
    };
    const side = {
      forecast: () => {
        const f = d.stats.forecast.slice(0, 7), mx = Math.max(1, ...f);
        const day = (i) => (i === 0 ? "Today" : i === 1 ? "Tmrw" : new Date(Date.now() + i * 864e5).toLocaleDateString(undefined, { weekday: "short" }));
        return `<div class="h-card" data-w="forecast"><div class="h-card-h"><b>Coming up</b><span>${f.reduce((a, b) => a + b, 0).toLocaleString()} reviews this week</span></div>
          <div class="h-bars">${f.map((v, i) => `<div class="h-bar" title="${v} due ${day(i)}"><i style="--h:${(v / mx) * 100}%"></i><span>${day(i)}</span></div>`).join("")}</div></div>`;
      },
      heatmap: () => `<div class="h-card" data-w="heatmap"><div class="h-card-h"><b>Activity</b><a onclick="lumenCmd('lumen:insights')">Insights →</a></div><div id="h-heat"></div></div>`,
    };

    let layout = d.decks && d.decks.mode === "list" ? "list" : "folders";
    // FLIP: remember where cards were, switch layout, then glide them to their new places
    window.lumenHomeLayout = function (mode, rerenderDecks) {
      const cards = [...host.querySelectorAll(".h-tile, .h-card")];
      const before = new Map(cards.map((c) => [c, c.getBoundingClientRect()]));
      layout = mode === "list" ? "list" : "folders";
      if (d.decks) d.decks.mode = layout;
      host.classList.toggle("layout-list", layout === "list");
      if (rerenderDecks) rerenderDecks();
      if (reduce()) return;
      for (const c of cards) {
        const a = before.get(c), b = c.getBoundingClientRect();
        if (!a || (!a.width && !a.height)) continue;
        const dx = a.left - b.left, dy = a.top - b.top, sx = a.width / Math.max(1, b.width), sy = a.height / Math.max(1, b.height);
        if (Math.abs(dx) < 1 && Math.abs(dy) < 1 && Math.abs(sx - 1) < 0.01) continue;
        c.animate([{ transformOrigin: "0 0", transform: `translate(${dx}px, ${dy}px) scale(${sx}, ${sy})` }, { transformOrigin: "0 0", transform: "none" }],
          { duration: (window.lumenMs || ((x) => x))(900), easing: "cubic-bezier(.25,.9,.25,1)" });
      }
    };

    function bodyHTML() {
      const tileHtml = Object.keys(tiles).filter((k) => W[k]).map((k) => tiles[k]()).join("");
      const sideHtml = ["forecast", "heatmap"].filter(shown).map((k) => side[k]()).join("");
      return `${tileHtml ? `<section class="h-tiles">${tileHtml}</section>` : ""}
        <section class="h-main${sideHtml ? "" : " solo"}">
          ${d.decks ? `<div class="h-card h-decks"><div id="h-decknav"></div></div>` : ""}
          ${sideHtml ? `<aside class="h-side">${sideHtml}</aside>` : ""}
        </section>`;
    }
    // where things are on screen, so a redraw can glide them to their new places (FLIP)
    const keyOf = (el) => (el.dataset.w ? "w:" + el.dataset.w : el.dataset.id ? "d:" + el.dataset.id : el.classList.contains("h-decks") ? "decks" : "");
    const snapshot = () => new Map([...host.querySelectorAll(".h-tile[data-w], .h-card[data-w], .h-decks, .dn-row[data-id]")]
      .map((el) => [keyOf(el), el.getBoundingClientRect()]));

    function render() {
      const quiet = rendered, before = quiet ? snapshot() : null;
      // every redraw after the first is an update, not an arrival: no entrance motion
      // (except under the boot intro's curtain, where the cards are still waiting to rise)
      if (quiet && !document.documentElement.classList.contains("lumen-intro-hold")) document.documentElement.classList.add("lumen-quiet");
      host.classList.toggle("layout-list", layout === "list");
      if (!rendered) {
        host.innerHTML = `
        <header class="h-top">
          ${d.pip ? `<div class="h-pip h-pip-slot" aria-hidden="true"></div>` : ""}<div class="h-hi"><div class="h-date">${esc(d.greet.date)}</div><h1 class="h-hello" id="h-hello">${helloHTML(d.greet.text, d.greet.name)}</h1></div>
          <div class="h-actions">
            <button class="h-btn" id="h-games" aria-label="Games" title="Play a study game, alone or with friends">${I.game}<span>Games</span></button>
            <button class="h-btn" id="h-postpone" aria-label="Schedule" title="Postpone reviews, catch up on overdue ones, or cram for an exam">${I.sched}<span>Schedule</span></button>
            <button class="h-btn" id="h-cust" aria-label="Customize" title="Choose what's on your home screen">${I.gear}<span>Customize</span></button>
          </div>
        </header>` + bodyHTML();
        document.getElementById("h-cust").onclick = (e) => customize(e.currentTarget);
        document.getElementById("h-games").onclick = () => pycmd("lumen:game:open");   // no finished deck needed
        document.getElementById("h-postpone").onclick = () => pycmd("lumen:home:postpone");   // Python picks Catch up when there's a backlog
        cramStrip(false);
        nudge(false);
      } else {
        // the header (date, greeting, your assistant's seat), the cram strip and the overdue banner stay where
        // they are; only the body is redrawn. Order: top, cram strip, overdue banner, body.
        host.querySelectorAll(":scope > .h-tiles, :scope > .h-main").forEach((n) => n.remove());
        cramStrip(true);
        nudge(true);
        const above = host.querySelectorAll(":scope > .h-cram, :scope > .h-nudge");   // (one folding away counts too: the body stays below it)
        (above[above.length - 1] || host.querySelector(".h-top")).insertAdjacentHTML("afterend", bodyHTML());
      }
      if (d.decks) lumenDecks(document.getElementById("h-decknav"), d.decks);
      if (W.heatmap) lumenHeatmap(document.getElementById("h-heat"), d.stats.heatmap, { weeks: 22 });
      if (W.today) requestAnimationFrame(() => requestAnimationFrame(() => {
        const a = host.querySelector(".h-ring .lumen-ring-arc"); if (!a) return;
        const c = +a.getAttribute("stroke-dasharray"); a.style.strokeDashoffset = c * (1 - Math.min(1, goalPct));   // grows from where it was
        if (goalPct >= 1) a.setAttribute("stroke", "var(--l-good)");
      }));
      ringFrac = Math.min(1, goalPct);
      rendered = true;
      if (before && !reduce()) flip(before);
      if (d.flash) { landed(d.flash); delete d.flash; }
      else if (land && performance.now() - land.t < 1200) landed(land.id, performance.now() - land.t);
    }
    /* ---------- the overdue banner: "312 reviews are overdue…" with Catch up and × ---------- */
    // Python decides when it shows (a real backlog, not dismissed today: home.py postpone_info). It rises in
    // once, changes its number in place on an update, and folds away when it's no longer needed.
    function nudge(animate) {
      const p = d.postpone || {}, show = !nudgeOff && !!p.nudge && p.overdue > 0;
      let el = host.querySelector(":scope > .h-nudge:not(.out)");
      if (!show) { if (el) foldNudge(el); return; }
      const n = Number(p.overdue).toLocaleString();
      if (el) { el.querySelector(".h-nudge-n").textContent = n; return; }
      el = document.createElement("div");
      el.className = "h-nudge"; el.setAttribute("role", "status");
      el.innerHTML = `<span class="h-nudge-ic" aria-hidden="true">${I.later}</span>
        <p class="h-nudge-t"><b><span class="h-nudge-n">${n}</span> reviews are overdue.</b> Spread them over the next few days, most urgent first.</p>
        <button class="h-nudge-go">Catch up</button>
        <button class="h-nudge-x" title="Not today" aria-label="Dismiss for today">${I.close}</button>`;
      (host.querySelector(":scope > .h-cram:not(.out)") || host.querySelector(".h-top")).insertAdjacentElement("afterend", el);
      el.querySelector(".h-nudge-go").onclick = () => pycmd("lumen:home:postpone:catch");
      el.querySelector(".h-nudge-x").onclick = () => {
        nudgeOff = true;   // an update already on its way won't bring it back
        pycmd("lumen:home:postpone:dismiss");
        foldNudge(el);
      };
      // a first visit rises in with the tiles (CSS); one that turns up on an update rises in on its own
      if (animate) {
        el.style.animation = "none";
        if (reduce()) el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: ms(240), easing: "ease-out" });
        else el.animate([{ opacity: 0, transform: "translateY(8px) scale(.985)" }, { opacity: 1, transform: "none" }], { duration: ms(520), easing: "cubic-bezier(.2,.8,.2,1)" });
      }
    }
    /* ---------- the cram strip: "Cardio cram · Exam Friday · 3 days left · 12 of 60 today" ---------- */
    // cram.py's home_info decides what it says and which buttons it has (spec 9.3). It rises in once, changes
    // in place on an update (the bar grows from where it was), and folds away when the cram is over and seen.
    const cramBtn = (b, cls) => (b ? `<button class="${cls}" data-verb="${esc(b.verb)}">${esc(b.text)}</button>` : "");
    function cramHTML(c) {
      if (c.state === "finished") {
        return `<span class="h-cram-ic" aria-hidden="true">${I.cram}</span>
          <div class="h-cram-t"><b class="h-cram-h">${esc(c.title)}</b><p class="h-cram-body">${esc(c.body || "")}</p>${c.note ? `<p class="h-cram-note">${esc(c.note)}</p>` : ""}</div>
          <div class="h-cram-b">${c.undo ? `<button class="h-cram-s" data-verb="undo">Undo</button>` : ""}<button class="h-cram-go" data-verb="done">Done</button></div>`;
      }
      const pct = Math.round(Math.max(0, Math.min(1, +c.progress || 0)) * 100);
      return `<span class="h-cram-ic" aria-hidden="true">${I.cram}</span>
        <div class="h-cram-t"><b class="h-cram-h">${esc(c.title)}</b><span class="h-cram-d">${esc(c.detail || "")}</span>
          ${c.line ? `<span class="h-cram-l">${esc(c.line)}</span>` : ""}
          ${c.quota ? `<div class="h-cram-bar" role="progressbar" aria-label="Crammed today" aria-valuemin="0" aria-valuemax="${+c.quota}" aria-valuenow="${Math.min(+c.done_today || 0, +c.quota)}"><i style="transform:scaleX(${pct / 100})"></i></div>` : ""}</div>
        <div class="h-cram-b">${cramBtn(c.tertiary, "h-cram-s")}${cramBtn(c.secondary, "h-cram-s")}${cramBtn(c.primary, "h-cram-go")}
          <button class="h-cram-m" aria-label="More cram options" aria-haspopup="menu" aria-expanded="false">${I.more}</button></div>`;
    }
    let cramDone = "";   // a finished strip you pressed Done on: an update already on its way won't bring it back
    function cramStrip(animate) {
      const c = d.cram && d.cram.state ? d.cram : null;
      const show = !!c && !(c.state === "finished" && cramDone === c.id);
      let el = host.querySelector(":scope > .h-cram:not(.out)");
      const sig = show ? c.state + ":" + c.id : "";
      if (el && el.dataset.sig !== sig) { foldNudge(el); el = null; }
      if (!show) return;
      const html = cramHTML(c);
      let fresh = false;
      if (!el) {
        el = document.createElement("div");
        el.className = "h-cram" + (c.state === "finished" ? " fin" : "");
        el.setAttribute("role", "region");
        el.dataset.sig = sig;
        host.querySelector(".h-top").insertAdjacentElement("afterend", el);
        el.addEventListener("click", onCram);
        fresh = true;
      }
      el.setAttribute("aria-label", c.title);
      if (el.dataset.html === html) return;
      const was = el.querySelector(".h-cram-bar i"), from = was ? was.style.transform : "", focus = el.contains(document.activeElement) ? document.activeElement.dataset.verb || (document.activeElement.classList.contains("h-cram-m") ? "menu" : "") : "";
      el.innerHTML = html;
      el.dataset.html = html;
      const bar = el.querySelector(".h-cram-bar i");
      if (bar && from && from !== bar.style.transform && !reduce()) {   // the bar grows from where it was
        const to = bar.style.transform;
        bar.style.transform = from; void bar.offsetWidth; bar.style.transform = to;
      }
      if (focus) { const f = focus === "menu" ? el.querySelector(".h-cram-m") : el.querySelector(`[data-verb="${focus}"]`); if (f) f.focus(); }
      if (fresh && animate) {   // a first visit rises in with the tiles (CSS); one that turns up on an update rises in on its own
        el.style.animation = "none";
        if (reduce()) el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: ms(240), easing: "ease-out" });
        else el.animate([{ opacity: 0, transform: "translateY(8px) scale(.985)" }, { opacity: 1, transform: "none" }], { duration: ms(520), easing: "cubic-bezier(.2,.8,.2,1)" });
      }
    }
    function onCram(e) {
      const el = e.currentTarget;
      const m = e.target.closest(".h-cram-m");
      if (m) { cramMenu(m); return; }
      const b = e.target.closest("[data-verb]"); if (!b || b.disabled) return;
      const v = b.dataset.verb;
      if (v === "done") { cramDone = (d.cram && d.cram.id) || "x"; pycmd("lumen:home:cram:done"); foldNudge(el); return; }
      if (["start", "anyway", "more", "warmup"].includes(v)) {   // the session takes a moment to build: one press starts it once
        el.querySelectorAll("button").forEach((x) => (x.disabled = true));
        setTimeout(() => el.isConnected && el.querySelectorAll("button").forEach((x) => (x.disabled = false)), 2500);
      }
      pycmd("lumen:home:cram:" + v);
    }
    // ⋯ : Edit cram… and End cram, in a small glass menu that grows from the button
    function cramMenu(btn) {
      let pop = document.getElementById("h-cram-pop");
      if (pop) { closeMenu(pop, btn); return; }
      pop = document.createElement("div");
      pop.id = "h-cram-pop"; pop.className = "h-pop h-menu"; pop.setAttribute("role", "menu"); pop.setAttribute("aria-label", "More cram options");
      pop.innerHTML = `<button role="menuitem" data-verb="edit">Edit cram…</button><button role="menuitem" data-verb="end" class="danger">End cram</button>`;
      document.body.appendChild(pop);
      const r = btn.getBoundingClientRect();
      pop.style.top = r.bottom + 6 + window.scrollY + "px";
      pop.style.right = Math.max(12, innerWidth - r.right) + "px";
      pop.style.transformOrigin = "top right";
      btn.setAttribute("aria-expanded", "true");
      if (!reduce()) pop.animate([{ opacity: 0, transform: "scale(.94) translateY(-4px)" }, { opacity: 1, transform: "none" }], { duration: ms(300), easing: "cubic-bezier(.2,.9,.3,1)" });
      const items = [...pop.querySelectorAll("[role=menuitem]")];
      items[0].focus();
      pop.addEventListener("click", (e) => {
        const it = e.target.closest("[data-verb]"); if (!it) return;
        closeMenu(pop, btn, true);
        pycmd("lumen:home:cram:" + it.dataset.verb);
      });
      pop.addEventListener("keydown", (e) => {
        const i = items.indexOf(document.activeElement);
        if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); items[(i + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length].focus(); }
        else if (e.key === "Home" || e.key === "End") { e.preventDefault(); items[e.key === "Home" ? 0 : items.length - 1].focus(); }
        else if (e.key === "Escape" || e.key === "Tab") { e.preventDefault(); e.stopPropagation(); closeMenu(pop, btn); btn.focus(); }
      });
      setTimeout(() => document.addEventListener("mousedown", function off(ev) {
        if (!pop.isConnected) { document.removeEventListener("mousedown", off); return; }
        if (!pop.contains(ev.target) && !btn.contains(ev.target)) { closeMenu(pop, btn); document.removeEventListener("mousedown", off); }
      }), 0);
    }
    function closeMenu(pop, btn, quick) {
      pop.removeAttribute("id");
      if (btn && btn.isConnected) btn.setAttribute("aria-expanded", "false");
      pop.style.pointerEvents = "none";
      if (reduce() || quick) { pop.remove(); return; }
      pop.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: "scale(.94) translateY(-4px)" }], { duration: ms(180), easing: "ease-in" }).onfinish = () => pop.remove();
    }
    // the banner fades and folds its height away, so what's below slides up instead of jumping
    function foldNudge(el) {
      if (el.classList.contains("out")) return;
      el.classList.add("out");
      el.style.pointerEvents = "none";
      if (reduce()) { el.animate([{ opacity: 1 }, { opacity: 0 }], { duration: ms(200), easing: "ease-out" }).onfinish = () => el.remove(); return; }
      const cs = getComputedStyle(el);
      el.style.overflow = "hidden";
      el.animate([
        { opacity: 1, height: el.offsetHeight + "px", marginBottom: cs.marginBottom, paddingTop: cs.paddingTop, paddingBottom: cs.paddingBottom, transform: "none" },
        { opacity: 0, height: "0px", marginBottom: "0px", paddingTop: "0px", paddingBottom: "0px", transform: "scale(.985)" },
      ], { duration: ms(380), easing: "cubic-bezier(.25,.9,.25,1)", fill: "forwards" }).onfinish = () => el.remove();
    }
    function flip(before) {
      const ms = (x) => (window.lumenMs || ((v) => v))(x);
      for (const el of host.querySelectorAll(".h-tile[data-w], .h-card[data-w], .h-decks, .dn-row[data-id]")) {
        const a = before.get(keyOf(el)), b = el.getBoundingClientRect();
        if (!a) {   // new here (e.g. a card you just switched on): rises in on its own
          if (el.matches(".h-tile, .h-card")) el.animate([{ opacity: 0, transform: "translateY(10px) scale(.98)" }, { opacity: 1, transform: "none" }], { duration: ms(420), easing: "cubic-bezier(.2,.8,.2,1)" });
          else if (d.flash && +el.dataset.id === +d.flash)   // the deck you just made: settles in while the others make room
            el.animate([{ opacity: 0, transform: "translateY(-10px)" }, { opacity: 1, transform: "none" }], { duration: ms(460), easing: "cubic-bezier(.2,.8,.2,1)" });
          continue;
        }
        const dx = a.left - b.left, dy = a.top - b.top;
        if (Math.abs(dx) < 1 && Math.abs(dy) < 1) continue;
        el.animate([{ transform: `translate(${dx}px, ${dy}px)` }, { transform: "none" }], { duration: ms(420), easing: "cubic-bezier(.25,.9,.25,1)" });
      }
    }
    let land = null;   // the last glow: { id, t }, so a redraw right after (Anki's own refresh) carries it on
    function landed(id, since = 0) {   // the deck you just made, or the folder you just dropped one into
      if (!since) land = { id, t: performance.now() };
      const row = host.querySelector(`.dn-row[data-id="${id}"]`); if (!row) return;
      row.classList.remove("landed"); void row.offsetWidth;
      row.style.animationDelay = since ? `-${Math.round(since)}ms` : "";   // picks up where the last drawing was
      row.classList.add("landed");
      setTimeout(() => { row.classList.remove("landed"); row.style.animationDelay = ""; }, Math.max(0, 1400 - since));
    }
    // fresh numbers and decks from Anki, drawn in place (after a deck move, an undo, a sync…)
    window.lumenHomeApp.update = function (next) {
      const open = document.getElementById("h-pop");
      const menu = document.getElementById("h-cram-pop");
      if (menu && !(next.cram && next.cram.state === "active")) menu.remove();
      // the greeting isn't redrawn, unless its words changed (e.g. you changed your name) and it isn't mid-typing
      const hello = document.getElementById("h-hello");
      if (next.greet && next.greet.text !== d.greet.text && hello && !hello.querySelector(".h-caret:not(.done)")) {
        hello.innerHTML = helloHTML(next.greet.text, next.greet.name);
      } else if (next.greet) next.greet = d.greet;
      d = Object.assign({}, next);
      const drop = window.lumenDropped;   // a deck you just dropped onto a folder
      if (!d.flash && drop && Date.now() - drop.t < 6000) d.flash = drop.id;
      window.lumenDropped = null;
      W = Object.assign({}, d.widgets);
      if ([1, 7, 30].includes(+d.ret_span)) span = +d.ret_span;
      derive(); render();
      if (open) document.body.appendChild(open);
    };

    /* ---------- Customize popover: grows from its button ---------- */
    function customize(btn) {
      let pop = document.getElementById("h-pop");
      if (pop) { closePop(pop); return; }
      pop = document.createElement("div"); pop.id = "h-pop"; pop.className = "h-pop";
      pop.innerHTML = `<div class="h-pop-h">Timer</div>
        <label class="h-tog"><span>Study timer in the top bar</span><span class="sw"><input type="checkbox" data-pomo="1" ${d.pomo.enabled ? "checked" : ""}><i></i></span></label>
        <div class="h-pop-h">While studying</div>
        <label class="h-tog"><span>Progress bar instead of card&nbsp;counts</span><span class="sw"><input type="checkbox" data-progress="1" ${d.progress ? "checked" : ""}><i></i></span></label>
        <div class="h-pop-h">Show on home</div>` + WIDGETS.map(([k, label]) =>
        `<label class="h-tog"><span>${label}</span><span class="sw"><input type="checkbox" data-k="${k}" ${W[k] ? "checked" : ""}><i></i></span></label>`).join("")
        + `<div class="h-pop-f"><a onclick="lumenCmd('lumen:customize')">More in Customize…</a></div>`;
      document.body.appendChild(pop);
      const r = btn.getBoundingClientRect();
      pop.style.top = r.bottom + 8 + window.scrollY + "px";
      pop.style.right = Math.max(12, innerWidth - r.right) + "px";
      pop.style.transformOrigin = "top right";
      if (!reduce()) pop.animate([{ opacity: 0, transform: "scale(.94) translateY(-4px)" }, { opacity: 1, transform: "none" }], { duration: (window.lumenMs || ((x) => x))(360), easing: "cubic-bezier(.2,.9,.3,1)" });
      pop.addEventListener("change", (e) => {
        if (e.target.dataset.pomo) { lumenCmd("lumen:pomo:enable:" + (e.target.checked ? 1 : 0)); return; }  // home redraws with the timer
        if (e.target.dataset.progress) { d.progress = e.target.checked; lumenCmd("lumen:progress:enable:" + (e.target.checked ? 1 : 0)); return; }  // the review screen picks it up
        const k = e.target.dataset.k; if (!k) return;
        W[k] = e.target.checked;
        lumenCmd("lumen:home:widgets:" + JSON.stringify(W));
        render();
      });
      setTimeout(() => document.addEventListener("mousedown", function off(ev) {
        if (!pop.contains(ev.target) && !ev.target.closest("#h-cust")) { closePop(pop); document.removeEventListener("mousedown", off); }
      }), 0);
    }
    function closePop(pop) {
      pop.removeAttribute("id");   // closing: Customize opens a fresh one, and a redraw doesn't keep it
      if (reduce()) return pop.remove();
      pop.style.pointerEvents = "none"; setTimeout(() => pop.remove(), (window.lumenMs || ((x) => x))(220) + 150);
      pop.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: "scale(.94) translateY(-4px)" }], { duration: (window.lumenMs || ((x) => x))(220), easing: "ease-in" }).onfinish = () => pop.remove();
    }

    render();
    if (d.greet.animate) greet(d.greet);
  };

  /* ---------- Greeting: the home screen is already there; the greeting types itself out ---------- */
  function greet(g) {
    const h = document.getElementById("h-hello");
    if (!h) return;
    if (reduce()) return;  // text is already in place; no typing for reduced motion
    const text = g.text;
    h.innerHTML = `<span class="h-typed"></span><span class="h-caret"></span>`;
    h.style.minHeight = "1.05em";
    const out = h.querySelector(".h-typed"), caret = h.querySelector(".h-caret");
    let i = 0;
    function tick() {
      i++;
      const shown = text.slice(0, i);
      // the name (after the comma) is set in the accent colour as it's typed
      out.innerHTML = helloHTML(text, g.name, i);
      if (i < text.length) {
        const ch = text[i - 1];  // eslint-disable-line no-unused-vars
        // human rhythm: a beat after the comma, slight jitter between letters
        setTimeout(tick, ch === "," || ch === "?" ? 320 : 45 + Math.random() * 45);
      } else {
        setTimeout(() => caret.classList.add("done"), 900);
      }
    }
    const begin = (ms) => setTimeout(tick, (window.lumenMs || ((x) => x))(ms));
    // after the boot intro: assistant lands → cards rise → then the greeting types
    if (window.LUMEN_INTRO) document.addEventListener("lumen-intro-done", () => begin(320), { once: true });
    else begin(700);  // let the cards settle first
  }
})();
