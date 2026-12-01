/* Lumen: the Profile window's tabs (Profile · Customize · Insights), drawn in the page itself: a glass header
   that stays at the top as you scroll (clear at rest, frosted once content passes under it). Used by
   profile.js and dashboard.js. lumenTabs(current, pick) → {set(tab)}; pick(tab) is called on a change. */
(function () {
  if (window.lumenTabs) return;
  const TABS = [["profile", "Profile"], ["customize", "Customize"], ["insights", "Insights"]];
  window.lumenTabs = function (current, pick) {
    let at = current;
    const bar = document.createElement("div");
    bar.className = "ptabs";
    bar.innerHTML = `<div class="ptabs-seg" role="tablist" aria-label="Profile window">
        <span class="ptabs-th" aria-hidden="true"></span>${TABS.map(([k, l]) => `<button type="button" role="tab" data-t="${k}">${l}</button>`).join("")}</div>
      <span class="saved ptabs-saved" aria-live="polite">Saved</span>`;
    document.body.prepend(bar);
    const seg = bar.firstElementChild, th = seg.querySelector(".ptabs-th");
    function paint(animate) {
      const b = seg.querySelector(`[data-t="${at}"]`);
      seg.querySelectorAll("button").forEach((x) => { const on = x === b; x.classList.toggle("on", on); x.setAttribute("aria-selected", on); x.tabIndex = on ? 0 : -1; });
      if (!b) return;
      if (!animate) th.style.transition = "none";
      th.style.width = b.offsetWidth + "px";
      th.style.transform = `translateX(${b.offsetLeft - 2}px)`;   // slides from where it is to the new tab
      if (!animate) requestAnimationFrame(() => (th.style.transition = ""));
    }
    function go(t, focus) {
      if (!t || t === at) return;
      at = t; paint(true);
      if (focus) seg.querySelector(`[data-t="${t}"]`).focus();
      pick(t);
    }
    seg.addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) go(b.dataset.t); });
    seg.addEventListener("keydown", (e) => {   // ← → move between tabs
      const i = TABS.findIndex(([k]) => k === at), d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
      if (d) { e.preventDefault(); go(TABS[(i + d + TABS.length) % TABS.length][0], true); }
    });
    const edge = () => bar.classList.toggle("over", scrollY > 2);   // frosted only while something is under it
    addEventListener("scroll", edge, { passive: true });
    addEventListener("resize", () => paint(false));
    requestAnimationFrame(() => paint(false));
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(() => paint(false));
    edge();
    return { set(t) { if (t && t !== at) { at = t; paint(true); } } };
  };
})();
