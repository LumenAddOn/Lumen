/* The timer menu: a frosted sheet that drops from the top-right "Timer" chip.
   A big countdown with its progress ring wrapped round it, Start/Pause, Skip,
   Reset, and quick study lengths. lumenTimerMenu.toggle(right, state) · .update(state) */
(function () {
  if (window.lumenTimerMenu) return;
  const reduce = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  const cmd = (c) => (window.lumenCmd ? lumenCmd(c) : typeof pycmd === "function" && pycmd(c));
  const fmt = (s) => { s = Math.max(0, Math.ceil(s)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
  const SIZE = 172, STROKE = 9, R = (SIZE - STROKE) / 2, C = 2 * Math.PI * R;
  const I = {
    play: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5.5v13a1 1 0 0 0 1.5.86l10.4-6.5a1 1 0 0 0 0-1.72L9.5 4.64A1 1 0 0 0 8 5.5z"/></svg>',
    pause: '<svg viewBox="0 0 24 24" fill="currentColor"><rect x="6.5" y="5" width="4" height="14" rx="1.3"/><rect x="13.5" y="5" width="4" height="14" rx="1.3"/></svg>',
    reset: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12a8 8 0 1 0 2.4-5.7"/><path d="M4 4v4.5h4.5"/></svg>',
    skip: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M5 6.2v11.6a.9.9 0 0 0 1.4.75L14.6 13a1.2 1.2 0 0 0 0-2L6.4 5.45A.9.9 0 0 0 5 6.2z"/><rect x="16.5" y="5.5" width="3" height="13" rx="1.2"/></svg>',
  };
  let el = null, st = null, pending = false;
  function render() {
    if (!el || !st) return;
    const brk = st.phase !== "work", frac = Math.max(0, Math.min(1, 1 - st.remaining / st.total));
    const fresh = !st.running && st.remaining >= st.total;
    el.classList.toggle("brk", brk);
    el.classList.toggle("run", st.running);
    el.querySelector(".tm-t").textContent = fmt(st.remaining);
    el.querySelector(".tm-ph").textContent = st.label + (st.running || fresh ? "" : " · paused");
    el.querySelector(".tm-arc").style.strokeDashoffset = String(C * (1 - frac));
    const go = el.querySelector(".tm-go");
    go.innerHTML = (st.running ? I.pause : I.play) + `<span>${st.running ? "Pause" : fresh ? (brk ? "Start break" : "Start") : "Resume"}</span>`;
    const lens = el.querySelector(".tm-len");
    lens.hidden = !(fresh && !brk);
    const inp = lens.querySelector("input");
    if (document.activeElement !== inp && !pending) inp.value = st.settings.work;   // never overwrite while you're typing
    const s = st.settings;
    el.querySelector(".tm-foot").textContent = brk ? `Then back to studying for ${s.work} min` :
      `${st.done ? `${st.done} done · ` : ""}${s.short}-min breaks, a ${s.long}-min one every ${s.every}`;
  }
  function build(right) {
    el = document.createElement("div");
    el.className = "tm"; el.setAttribute("role", "dialog"); el.setAttribute("aria-label", "Study timer");
    el.innerHTML = `
      <div class="tm-dial">
        <svg width="${SIZE}" height="${SIZE}" viewBox="0 0 ${SIZE} ${SIZE}" aria-hidden="true">
          <circle class="tm-trk" cx="${SIZE / 2}" cy="${SIZE / 2}" r="${R}"/>
          <circle class="tm-arc" cx="${SIZE / 2}" cy="${SIZE / 2}" r="${R}" stroke-dasharray="${C}" stroke-dashoffset="${C}" transform="rotate(-90 ${SIZE / 2} ${SIZE / 2})"/>
        </svg>
        <div class="tm-in"><div class="tm-t">25:00</div><div class="tm-ph">Study</div></div>
      </div>
      <div class="tm-len" role="group" aria-label="Study length">
        <button class="tm-step" data-d="-1" aria-label="Shorter">−</button>
        <label class="tm-num"><input type="text" inputmode="numeric" maxlength="3" aria-label="Minutes"><span>min</span></label>
        <button class="tm-step" data-d="1" aria-label="Longer">+</button>
      </div>
      <div class="tm-ctl">
        <button class="tm-ic" data-c="reset" title="Reset">${I.reset}</button>
        <button class="tm-go"></button>
        <button class="tm-ic" data-c="skip" title="Skip to the next block">${I.skip}</button>
      </div>
      <div class="tm-foot"></div>`;
    el.style.right = Math.max(8, right) + "px";
    document.body.appendChild(el);
    el.querySelector(".tm-go").addEventListener("click", () => cmd("lumen:pomo:toggle"));
    el.querySelectorAll(".tm-ic").forEach((b) => b.addEventListener("click", () => cmd("lumen:pomo:" + b.dataset.c)));
    // study length: type it, or − / + (5-minute steps, 1 below 10; hold to repeat)
    const inp = el.querySelector(".tm-len input");
    const clampM = (m) => Math.max(1, Math.min(180, Math.round(m) || 1));
    const send = (m) => { m = clampM(m); inp.value = m; pending = true; cmd("lumen:pomo:set:" + JSON.stringify({ work: m })); setTimeout(() => (pending = false), 400); };
    const stepOf = (m, d) => (d > 0 ? (m < 10 ? m + 1 : Math.floor(m / 5) * 5 + 5) : (m <= 10 ? m - 1 : Math.ceil(m / 5) * 5 - 5));
    el.querySelectorAll(".tm-step").forEach((b) => {
      let rep = 0, hold = 0;
      const once = () => send(stepOf(+inp.value || st.settings.work, +b.dataset.d));
      const stop = () => { clearTimeout(hold); clearInterval(rep); };
      b.addEventListener("pointerdown", (e) => { e.preventDefault(); once(); hold = setTimeout(() => (rep = setInterval(once, 90)), 380); });
      ["pointerup", "pointerleave", "pointercancel"].forEach((ev) => b.addEventListener(ev, stop));
    });
    inp.addEventListener("input", () => { inp.value = inp.value.replace(/[^0-9]/g, ""); });
    inp.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); if (+inp.value !== st.settings.work) send(+inp.value); inp.blur(); }
      else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); inp.value = st.settings.work; inp.blur(); }
      else if (e.key === "ArrowUp" || e.key === "ArrowDown") { e.preventDefault(); send(stepOf(+inp.value || st.settings.work, e.key === "ArrowUp" ? 1 : -1)); }
    });
    inp.addEventListener("focus", () => inp.select());
    inp.addEventListener("blur", () => { if (+inp.value !== st.settings.work) send(+inp.value); else inp.value = st.settings.work; });
    // the sheet grows out of the chip above it (top-right)
    if (!reduce()) el.animate([{ opacity: 0, transform: "translateY(-10px) scale(.9)", filter: "blur(4px)" }, { opacity: 1, transform: "none", filter: "blur(0)" }],
      { duration: 300, easing: "cubic-bezier(.2,.9,.25,1)" });
    setTimeout(() => { document.addEventListener("pointerdown", outside, true); document.addEventListener("keydown", esc, true); }, 0);
  }
  function outside(e) { if (el && !el.contains(e.target)) close(); }
  function esc(e) {
    if (e.key !== "Escape" || (e.target && e.target.tagName === "INPUT")) return;   // in the minutes field, Esc just reverts it
    e.preventDefault(); e.stopPropagation(); close();
  }
  function close() {
    if (!el) return;
    const node = el; el = null;
    document.removeEventListener("pointerdown", outside, true); document.removeEventListener("keydown", esc, true);
    if (reduce()) return node.remove();
    node.style.pointerEvents = "none"; setTimeout(() => node.remove(), 330);
    // leaves the way it came: back up into the chip
    node.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateY(-8px) scale(.94)" }], { duration: 180, easing: "cubic-bezier(.4,0,1,1)", fill: "forwards" })
      .onfinish = () => node.remove();
  }
  window.lumenTimerMenu = {
    toggle(right, state) { st = state; if (el) return close(); build(right); render(); },
    update(state) { st = state; render(); },
    close,
  };
})();
