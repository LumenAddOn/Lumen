/* The Explain sidebar's header: Google · ChatGPT · Claude · OpenEvidence tabs, Explain card, menu, close.
   These are the real websites with your own login, separate from your study assistant. */
(function () {
function boot() {
  const ICON = {
    more: '<svg viewBox="0 0 24 24" fill="currentColor"><circle cx="5" cy="12" r="1.8"/><circle cx="12" cy="12" r="1.8"/><circle cx="19" cy="12" r="1.8"/></svg>',
    close: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>',
    spark: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 2l1.9 5.6L19.5 9.5l-5.6 1.9L12 17l-1.9-5.6L4.5 9.5l5.6-1.9z"/></svg>',
    search: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.2-4.2"/></svg>',
    // OpenEvidence: an open book (the medical literature it answers from); a plain shape, not its logo
    book: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 6.6C10.2 5.2 7.6 4.7 4 5v13c3.6-.3 6.2.2 8 1.6 1.8-1.4 4.4-1.9 8-1.6V5c-3.6-.3-6.2.2-8 1.6z"/><path d="M12 6.6v13"/></svg>',
    key: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="3.6"/><path d="M5 20c.8-3.6 3.6-5.6 7-5.6s6.2 2 7 5.6"/></svg>',
  };
  // Anki marks a Mac's page body isMac: the shortcut as the Mac's own menus write it (Apple's order)
  const CLOSE_KEY = document.body.classList.contains("isMac") ? "\u21e7\u2318L" : "Ctrl+Shift+L";
  document.body.innerHTML = `
    <div class="side-h">
      <div class="seg" role="tablist">
        <div class="thumb"></div>
        <button data-t="google" role="tab">Google</button>
        <button data-t="chatgpt" role="tab">ChatGPT</button>
        <button data-t="claude" role="tab">Claude</button>
        <button data-t="openevidence" role="tab">OpenEvidence</button>
      </div>
      <div class="sp"></div>
      <button class="explain off" id="explain" aria-disabled="true"></button>
      <div class="hint" id="hint" role="status" aria-live="polite"></div>
      <button class="icon-btn" id="more" title="More">${ICON.more}</button>
      <button class="icon-btn" id="close" title="Close Explain (Esc or ${CLOSE_KEY})">${ICON.close}</button>
    </div>`;
  const seg = document.querySelector(".seg"), explain = document.getElementById("explain");
  const ALL = ["google", "chatgpt", "claude", "openevidence"];
  let st = { tab: "google", hasCard: false, deck: null, hint: null, flipped: false, buddy: false, sites: ALL.slice(0, 3) }, first = true;
  const buddyName = () => (window.LUMEN && LUMEN.assistant && LUMEN.assistant.name) || "Your study assistant";

  function moveThumb(animate) {
    // only the sites you're signed into (and the one you're on); one site reads as a title, not a switch
    const sites = st.sites && st.sites.length ? st.sites : ALL.slice(0, 3);
    seg.querySelectorAll("button").forEach((x) => { x.hidden = !sites.includes(x.dataset.t); });
    seg.classList.toggle("single", sites.length === 1);
    const b = seg.querySelector(`[data-t="${st.tab}"]`), th = seg.querySelector(".thumb");
    seg.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b));
    if (!animate) th.style.transition = "none";
    th.style.width = b.offsetWidth + "px";
    th.style.transform = `translateX(${b.offsetLeft - 2}px)`;
    if (!animate) requestAnimationFrame(() => (th.style.transition = ""));
  }
  // Narrow sidebar: give up room a step at a time, the same way for the same width (like the top bar,
  // topbar.js): Explain card shows its icon, then tighter spacing, then snugger site names, then the site
  // switch shows only the site you're on (the others are in the ⋯ menu), and at the very narrowest that
  // site's name is shortened (…) so the close button never leaves the window.
  const head = document.querySelector(".side-h"), FIT = ["c1", "c2", "c2b", "c3", "c4"];
  function fit() {
    head.classList.remove(...FIT);
    for (let i = 0; i < FIT.length && head.scrollWidth > head.clientWidth + 0.5; i++) head.classList.add(FIT[i]);
  }
  new ResizeObserver(() => requestAnimationFrame(() => { fit(); moveThumb(false); })).observe(head);
  function render(animate) {
    paint();
    fit();   // (after the button's words change: "Sign in" and "Explain card" differ in width)
    moveThumb(animate);
  }
  function paint() {
    const g = st.tab === "google", oe = st.tab === "openevidence";
    explain.classList.toggle("gate", !!st.gate);
    if (st.gate) explain.classList.remove("off");
    if (st.gate) {   // Claude and ChatGPT: sign in (on the page below) before Explain can write there
      const n = (st.names && st.names[st.tab]) || st.tab;
      explain.innerHTML = ICON.key + "<span>Sign in</span>";
      explain.setAttribute("aria-label", "Sign in");
      explain.disabled = false;
      explain.title = `Sign in to ${n} below with your own account. Then Explain card writes your question there.`;
      return;
    }
    // a card (review), the deck you're on (the study page), or nothing yet (home): then the button looks plainly
    // off, and pressing it says what to do in the header itself (a hover tip alone is easy to miss)
    const deck = !st.hasCard && !!st.deck, off = !st.hasCard && !deck, noun = deck ? "deck" : "card";
    const label = (g ? "Google " : "Explain ") + noun;
    explain.innerHTML = (g ? ICON.search : oe ? ICON.book : ICON.spark) + `<span>${label}</span>`;
    explain.setAttribute("aria-label", label);
    explain.disabled = false;
    explain.classList.toggle("off", off);
    explain.setAttribute("aria-disabled", off ? "true" : "false");
    if (!off) unhint();
    explain.title = off ? (st.hint || "Open a card in review to use this")
      : deck ? (g ? `Ask Google about ${st.deck}` : `Puts a question about ${st.deck} (using your Explain settings) in the message box. You press Enter`)
      : g ? (st.gmode === "search" ? "Search Google for this card, with its full answer" : "Ask Google's AI Mode about this whole card")
      : oe ? "Puts a short clinical question about this card in OpenEvidence's question box. You press Enter"
      : st.buddy ? `${buddyName()} words a question about this card (using your Explain settings) and puts it in the message box. You press Enter`
      : "Puts a question about this card (using your Explain settings) in the message box. You press Enter";
  }
  seg.addEventListener("click", (e) => {
    const t = e.target.closest("button")?.dataset.t;
    if (!t || t === st.tab) return;
    st.tab = t; render(true);
    lumenCmd("lumen:side:tab:" + t);
  });
  const hintEl = document.getElementById("hint");
  let hintT = 0;
  function unhint() { clearTimeout(hintT); head.classList.remove("hinting"); }
  function hint(text) {
    hintEl.textContent = text || st.hint || "Start studying a deck to explain its cards.";
    hintEl.style.right = Math.max(3, head.clientWidth - explain.offsetLeft + 6) + "px";   // (up to the button)
    head.classList.add("hinting");
    explain.animate([{ transform: "translateX(0)" }, { transform: "translateX(-3px)" }, { transform: "translateX(3px)" }, { transform: "translateX(0)" }],
      { duration: 260, easing: "ease-in-out" });
    clearTimeout(hintT);
    hintT = setTimeout(unhint, 4500);
  }
  explain.onclick = () => {
    if (explain.classList.contains("off") && !st.gate) { hint(); return; }
    explain.animate([{ transform: "scale(1)" }, { transform: "scale(.94)" }, { transform: "scale(1)" }], { duration: 220, easing: "ease-out" });
    lumenCmd(st.gate ? "lumen:side:signin" : "lumen:side:explain");
  };
  document.getElementById("more").onclick = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    lumenCmd(`lumen:side:menu:${r.right - 220},${r.bottom + 4},${head.classList.contains("c3") ? 1 : 0}`);
  };
  document.getElementById("close").onclick = () => lumenCmd("lumen:side:close");
  // Esc in the header closes the bubble (in a site, Esc is the site's own)
  addEventListener("keydown", (e) => { if (e.key === "Escape") lumenCmd("lumen:side:close"); });
  // the bubble's glass and motion follow your system: Reduce motion (a cross-fade instead of the flight),
  // Reduce transparency and Increase contrast (solid glass, a stronger edge)
  const MQ = { motion: "(prefers-reduced-motion: reduce)", transparency: "(prefers-reduced-transparency: reduce)", contrast: "(prefers-contrast: more)" };
  const prefs = () => lumenCmd("lumen:side:prefs:" + JSON.stringify(Object.fromEntries(Object.entries(MQ).map(([k, q]) => [k, matchMedia(q).matches]))));
  Object.values(MQ).forEach((q) => { const m = matchMedia(q); if (m.addEventListener) m.addEventListener("change", prefs); });
  window.lumenSide = {
    state(s) { st = s; render(!first); first = false; },
    hint,
    // while your study assistant words the question
    busy(on) {
      if (on) {
        explain.disabled = true; explain.classList.add("busy"); explain.innerHTML = ICON.spark + "<span>" + buddyName() + " is writing…</span>";
        fit(); moveThumb(false);
      }
      else { explain.classList.remove("busy"); render(false); }
    },
  };
  render(false);
  lumenCmd("lumen:side:ready");
  prefs();
}
if (document.body) boot(); else document.addEventListener("DOMContentLoaded", boot);
})();
