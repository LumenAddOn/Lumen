/* Lumen dashboard window. Python calls lumenDash.render(payload, meta). */
(function () {
function boot() {
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const pct = (x, d = 1) => (x == null ? "None yet" : (x * 100).toFixed(d) + "%");   // no reviews in that window yet
  const fmt = (n) => Number(n).toLocaleString();

  document.body.innerHTML = `<div class="dash"><div class="top">
      <div><h1>Your study</h1><div class="sub" id="sub"></div></div>
      <div class="grow"></div>
      <div class="scope" id="scope"><div class="thumb"></div><button data-s="all">All decks</button><button data-s="deck" id="deckbtn">This deck</button></div>
      <button class="pipbtn" id="cust" title="Choose which panels show here">Panels</button>
    </div><div class="grid" id="grid"></div></div>`;

  let meta = {};
  // inside the Profile window: its tabs, at the top of this page too (set back to Insights on every visit)
  const dashTabs = window.lumenTabs && document.documentElement.classList.contains("lumen-in-profile")
    ? lumenTabs("insights", (t) => lumenCmd("lumen:dash:tab:" + t)) : null;
  function setThumb(host, key, animate) {
    const b = host.querySelector(`[data-s="${key}"]`), th = host.querySelector(".thumb");
    host.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b));
    if (!animate) th.style.transition = "none";
    th.style.width = b.offsetWidth + "px"; th.style.transform = `translateX(${b.offsetLeft - 2}px)`;
    if (!animate) requestAnimationFrame(() => (th.style.transition = ""));
  }
  document.getElementById("scope").addEventListener("click", (e) => {
    const s = e.target.closest("button")?.dataset.s; if (!s) return;
    setThumb(e.currentTarget, s, true);
    lumenCmd("lumen:dash:scope:" + s);
  });
  // (themes and your assistant are in the Customize and Profile tabs: Insights is only your numbers)

  /* ---------- bar chart (single series, one axis, thin rounded marks) ---------- */
  function bars(values, labels, o = {}) {
    const W = 600, H = 150, padL = 30, padB = 18, padT = 8, n = values.length;
    const max = Math.max(1, ...values.filter((v) => v != null));
    const nice = niceMax(max), step = (W - padL) / n, bw = Math.max(3, Math.min(22, step * 0.62));
    const y = (v) => padT + (H - padT - padB) * (1 - v / nice);
    let s = `<svg class="bars" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="${esc(o.label || "")}">`;
    for (const t of [0, 0.5, 1]) {
      const yy = y(nice * t);
      s += `<line class="grid-line" x1="${padL}" x2="${W}" y1="${yy}" y2="${yy}"/><text x="${padL - 6}" y="${yy + 3}" text-anchor="end">${o.fmtAxis ? o.fmtAxis(nice * t) : fmt(Math.round(nice * t))}</text>`;
    }
    values.forEach((v, i) => {
      const x = padL + i * step + (step - bw) / 2;
      if (v != null && v > 0) {
        const top = y(v), base = y(0), r = Math.min(4, bw / 2, base - top);
        s += `<path class="bar" data-i="${i}" fill="${o.color ? o.color(i, v) : "var(--l-accent)"}" d="M${x},${base} V${top + r} Q${x},${top} ${x + r},${top} H${x + bw - r} Q${x + bw},${top} ${x + bw},${top + r} V${base} Z"/>`;
      }
      // generous invisible hit target
      s += `<rect data-i="${i}" x="${padL + i * step}" y="${padT}" width="${step}" height="${H - padT - padB}" fill="transparent"/>`;
      if (labels[i] && (o.every ? i % o.every === 0 : true)) s += `<text x="${x + bw / 2}" y="${H - 4}" text-anchor="middle">${labels[i]}</text>`;
    });
    return s + "</svg>";
  }
  function niceMax(m) { const p = Math.pow(10, Math.floor(Math.log10(m))); for (const k of [1, 2, 2.5, 5, 10]) if (k * p >= m) return k * p; return 10 * p; }
  function hover(host, tipFor) {
    const svg = host.querySelector("svg");
    svg.addEventListener("mousemove", (e) => {
      const i = e.target.getAttribute && e.target.getAttribute("data-i");
      if (i == null) return lumenTip.hide();
      const t = tipFor(+i); if (!t) return lumenTip.hide();
      lumenTip.show(t, e.clientX, e.clientY);
    });
    svg.addEventListener("mouseleave", () => lumenTip.hide());
  }

  function day(offset) { const d = new Date(); d.setDate(d.getDate() + offset); return d; }

  const PANELS = [["goal", "Daily goal"], ["streak", "Streak"], ["retention", "Retention"], ["time", "Time this year"], ["activity", "Review activity"],
    ["last30", "Last 30 days"], ["collection", "Collection"], ["forecast", "Coming up"], ["hours", "Best time to study"]];
  function applyPanels() {
    const on = meta.panels || {};
    document.querySelectorAll("[data-p]").forEach((el) => (el.style.display = on[el.dataset.p] === false ? "none" : ""));
  }
  document.getElementById("cust").addEventListener("click", (e) => {
    let pop = document.getElementById("dpop");
    if (pop) { pop.remove(); return; }
    pop = document.createElement("div"); pop.id = "dpop"; pop.className = "dpop";
    const on = meta.panels || {};
    pop.innerHTML = `<div class="dpop-h">Show in Insights</div>` + PANELS.map(([k, l]) =>
      `<label class="dtog"><span>${l}</span><span class="sw"><input type="checkbox" data-k="${k}" ${on[k] === false ? "" : "checked"}><i></i></span></label>`).join("");
    document.body.appendChild(pop);
    const r = e.currentTarget.getBoundingClientRect();
    pop.style.top = r.bottom + 8 + "px"; pop.style.right = Math.max(12, innerWidth - r.right) + "px";
    pop.animate([{ opacity: 0, transform: "scale(.95) translateY(-4px)" }, { opacity: 1, transform: "none" }], { duration: 200, easing: "cubic-bezier(.2,.9,.3,1)" });
    pop.addEventListener("change", (ev) => {
      meta.panels = Object.assign({}, meta.panels, { [ev.target.dataset.k]: ev.target.checked });
      applyPanels(); lumenCmd("lumen:dash:panels:" + JSON.stringify(meta.panels));
    });
    setTimeout(() => document.addEventListener("mousedown", function off(x) { if (!pop.contains(x.target) && x.target.id !== "cust") { pop.remove(); document.removeEventListener("mousedown", off); } }), 0);
  });

  let drawn = false, lastGoal = 0;   // later pushes (back to this tab, deck ↔ collection) update in place
  window.lumenDash = {
    render(p, m) {
      meta = m;
      if (dashTabs) dashTabs.set("insights");
      if (drawn) document.documentElement.classList.add("lumen-quiet");   // no rise-in replays
      document.getElementById("deckbtn").textContent = m.current_deck || "This deck";
      document.getElementById("deckbtn").title = m.current_deck || "";
      setThumb(document.getElementById("scope"), m.scope, false);

      const t = p.today, goalPct = p.goal ? t.reviews / p.goal : 0;
      document.getElementById("sub").textContent =
        `${p.deck ? p.deck + " · " : ""}${fmt(t.reviews)} reviews today · ${Math.round(t.seconds / 60)} min`;
      const st = p.states, total = Object.values(st).reduce((a, b) => a + b, 0) || 1;
      const STATE = [
        ["new", "New", "var(--l-new)"], ["learning", "Learning", "var(--l-learn)"],
        ["young", "Young", "color-mix(in srgb, var(--l-review) 55%, var(--l-surface-solid))"], ["mature", "Mature", "var(--l-review)"],
        ["suspended", "Suspended", "color-mix(in srgb, var(--l-hard) 70%, var(--l-surface-solid))"], ["buried", "Buried", "var(--l-text-3)"],
      ];
      const hrs = p.hours.map(([n, r]) => (n >= 20 ? r : null));
      let best = -1; hrs.forEach((r, h) => { if (r != null && (best < 0 || r > hrs[best])) best = h; });
      const hourLabel = (h) => (h % 12 || 12) + (h < 12 ? "a" : "p");

      document.getElementById("grid").innerHTML = `
        <div data-p="goal" class="panel kpi goal c3" style="animation-delay:0ms"><div id="ring"></div><div><div class="k">Daily goal</div>
          <div class="v">${fmt(t.reviews)}<small> / ${fmt(p.goal)}</small></div><div class="s">${goalPct >= 1 ? "Goal reached 🎉" : fmt(Math.max(0, p.goal - t.reviews)) + " to go"}</div></div></div>
        <div data-p="streak" class="panel kpi c3" style="animation-delay:40ms"><div class="k">Streak</div>
          <div class="v">${p.streak > 0 ? '<span class="flame">🔥</span> ' : ""}${p.streak}<small> day${p.streak === 1 ? "" : "s"}</small></div><div class="s">Longest ${p.best_streak} · ${p.days_studied_pct}% of days this year</div></div>
        <div data-p="retention" class="panel kpi c3" style="animation-delay:80ms"><div class="k">Retention</div>
          <div class="v">${pct(p.retention30)}</div><div class="s">30 days · ${p.retention7 == null ? "none in the last 7 days" : "7 days " + pct(p.retention7)}</div></div>
        <div data-p="time" class="panel kpi c3" style="animation-delay:120ms"><div class="k">Time this year</div>
          <div class="v">${p.hours_year}<small> h</small></div><div class="s">${p.daily_avg} reviews/day (30d avg)</div></div>

        <div data-p="activity" class="panel c12" style="animation-delay:160ms"><h2>Review activity</h2><p class="cap">Every day for the last year. Hover a square for details</p><div id="heat"></div></div>

        <div data-p="last30" class="panel c7" style="animation-delay:200ms"><h2>Last 30 days</h2><p class="cap">Reviews per day · today is the last bar</p><div id="last30"></div></div>
        <div data-p="collection" class="panel c5" style="animation-delay:240ms"><h2>Collection</h2><p class="cap">${fmt(total)} cards by state</p>
          <div class="states">${STATE.map(([k, , c]) => st[k] ? `<i title="${k}" style="flex-grow:${st[k]};background:${c}"></i>` : "").join("")}</div>
          <div class="legend">${STATE.map(([k, n, c]) => `<div><span class="sq" style="background:${c}"></span>${n}<b>${fmt(st[k])}</b></div>`).join("")}</div></div>

        <div data-p="forecast" class="panel c6" style="animation-delay:280ms"><h2>Coming up</h2><p class="cap">Reviews due over the next 14 days · ${fmt(p.forecast.reduce((a, b) => a + b, 0))} total</p><div id="fc"></div></div>
        <div data-p="hours" class="panel c6" style="animation-delay:320ms"><h2>Best time to study</h2><p class="cap">${best >= 0 ? `You remember most around <b>${hourLabel(best)}m</b> (${pct(hrs[best], 0)})` : "Not enough reviews yet"} · retention by hour, last 90 days</p><div id="hrs"></div></div>`;

      applyPanels();
      lumenHeatmap(document.getElementById("heat"), p.heatmap);
      // ring fills in after first paint
      const ring = document.getElementById("ring");
      ring.innerHTML = lumenRing(drawn ? lastGoal : 0, 64, 7);   // the ring moves from where it was
      requestAnimationFrame(() => requestAnimationFrame(() => {
        const a = ring.querySelector(".lumen-ring-arc"), c = +a.getAttribute("stroke-dasharray");
        a.style.strokeDashoffset = c * (1 - Math.min(1, goalPct));
        if (goalPct >= 1) a.setAttribute("stroke", "var(--l-good)");
      }));
      lastGoal = Math.min(1, goalPct); drawn = true;

      const l30 = document.getElementById("last30");
      l30.innerHTML = bars(p.last30, p.last30.map((_, i) => { const d = day(i - 29); return d.getDate() === 1 || i === 29 || i === 0 ? d.toLocaleDateString(undefined, { month: "short", day: "numeric" }) : ""; }),
        { label: "Reviews per day, last 30 days", color: (i) => (i === 29 ? "var(--l-accent)" : "color-mix(in srgb, var(--l-accent) 55%, var(--l-surface-solid))") });
      hover(l30, (i) => `<b>${fmt(p.last30[i])} reviews</b><br><span style="color:var(--l-text-2)">${day(i - 29).toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" })}</span>`);

      const fc = document.getElementById("fc");
      fc.innerHTML = bars(p.forecast, p.forecast.map((_, i) => (i === 0 ? "Today" : i === 1 ? "Tmrw" : i % 2 === 0 ? day(i).toLocaleDateString(undefined, { weekday: "short" }) : "")), { label: "Reviews due, next 14 days" });
      hover(fc, (i) => `<b>${fmt(p.forecast[i])} due</b><br><span style="color:var(--l-text-2)">${i === 0 ? "Today (incl. overdue)" : day(i).toLocaleDateString(undefined, { weekday: "long", month: "short", day: "numeric" })}</span>`);

      const hh = document.getElementById("hrs");
      hh.innerHTML = bars(hrs, hrs.map((_, h) => (h % 3 === 0 ? hourLabel(h) : "")), {
        label: "Retention by hour of day", fmtAxis: (v) => Math.round(v * 100) + "%",
        color: (h) => (h === best ? "var(--l-good)" : "color-mix(in srgb, var(--l-accent) 55%, var(--l-surface-solid))"),
      });
      hover(hh, (h) => p.hours[h][0] ? `<b>${hourLabel(h)}m · ${pct(p.hours[h][1], 0)}</b><br><span style="color:var(--l-text-2)">${fmt(p.hours[h][0])} reviews${p.hours[h][0] < 20 ? " (too few to chart)" : ""}</span>` : null);

      // Pip celebrates the first time you open the dashboard after hitting today's goal.
      if (goalPct >= 1 && window.lumenMascot && meta.mascot) {
        let key = "lumen.celebrated." + new Date().toDateString(), seen = false;
        try { seen = !!localStorage.getItem(key); localStorage.setItem(key, "1"); } catch (e) {}
        if (!seen) setTimeout(() => lumenMascot.react("celebrate"), 500);
      }
    },
  };
  lumenCmd("lumen:dash:ready");
}
if (document.body) boot(); else document.addEventListener("DOMContentLoaded", boot);
})();
