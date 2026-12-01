/* The sync pill: bottom-right of the main screen, instead of Anki's modal
   "Syncing…" window. lumenSync({state: "syncing"|"done"|"hide", label}). */
(function () {
  if (window.lumenSync) return;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const CSS = `
  #lumen-sync { position: fixed; right: 16px; bottom: 16px; z-index: 9995; display: flex; align-items: center; gap: 9px;
    min-height: 34px; box-sizing: border-box; max-width: min(520px, calc(100vw - 32px)); padding: 0 14px 0 11px; border-radius: 17px; cursor: default; user-select: none;
    font: 600 12.5px/16px -apple-system, BlinkMacSystemFont, "SF Pro Text", "Inter", "Segoe UI", system-ui, sans-serif; letter-spacing: .01em;
    color: var(--l-text, #1d1d1f); background: var(--l-glass, color-mix(in srgb, var(--l-surface-solid, #fff) 78%, transparent));
    -webkit-backdrop-filter: var(--l-glass-blur, blur(22px) saturate(180%)); backdrop-filter: var(--l-glass-blur, blur(22px) saturate(180%));
    border: 1px solid var(--l-border, rgba(0,0,0,.08));
    box-shadow: var(--l-glass-shadow, 0 1px 3px rgba(0,0,0,.1), 0 10px 30px rgba(0,0,0,.18));
    transform-origin: 100% 100%; will-change: transform, opacity; }
  html.lumen-intro-hold #lumen-sync, #lumen-intro ~ #lumen-sync { color: rgba(255,255,255,.92); background: rgba(30,32,48,.55); border-color: rgba(255,255,255,.12); }
  #lumen-sync .ls-t { min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; padding: 1px 0; }   /* one line, never cut off at the bottom */
  #lumen-sync .ls-ic { position: relative; width: 14px; height: 14px; flex: none; }
  #lumen-sync .ls-spin { position: absolute; inset: 0; border-radius: 50%; border: 2px solid color-mix(in srgb, currentColor 18%, transparent);
    border-top-color: var(--l-accent, #0a84ff); animation: ls-spin .8s linear infinite; }
  #lumen-sync .ls-ok { position: absolute; inset: -1px; display: none; }
  #lumen-sync .ls-ok path { stroke: var(--l-good, #34c759); stroke-width: 2.4; fill: none; stroke-linecap: round; stroke-linejoin: round; stroke-dasharray: 20; stroke-dashoffset: 20; }
  #lumen-sync.done .ls-spin { display: none; }
  #lumen-sync.done .ls-ok { display: block; }
  #lumen-sync.done .ls-ok path { animation: ls-draw .32s cubic-bezier(.2,.8,.2,1) forwards; }
  #lumen-sync .ls-x { all: unset; display: none; margin-left: 2px; font-size: 12px; font-weight: 600; color: var(--l-accent, #0a84ff); cursor: default; }
  #lumen-sync:not(.done):hover .ls-x { display: inline; }
  #lumen-sync .ls-x:active { opacity: .6; }
  @keyframes ls-spin { to { transform: rotate(360deg); } }
  @keyframes ls-draw { to { stroke-dashoffset: 0; } }
  @media (prefers-reduced-motion: reduce) { #lumen-sync .ls-spin { animation: none; border-top-color: color-mix(in srgb, currentColor 18%, transparent); border-right-color: var(--l-accent, #0a84ff); } }
  @media (prefers-reduced-transparency: reduce) { #lumen-sync { background: var(--l-surface-solid, #fff); backdrop-filter: none; } }`;

  let el = null, hideT = 0, shown = false;
  function build() {
    if (el && el.isConnected) return el;
    if (!document.getElementById("lumen-sync-css")) {
      const st = document.createElement("style"); st.id = "lumen-sync-css"; st.textContent = CSS; document.head.appendChild(st);
    }
    el = document.createElement("div");
    el.id = "lumen-sync"; el.setAttribute("role", "status"); el.setAttribute("aria-live", "polite");
    el.innerHTML = `<span class="ls-ic"><span class="ls-spin"></span><svg class="ls-ok" viewBox="0 0 16 16"><path d="M3.5 8.4l2.9 2.8L12.6 5"/></svg></span><span class="ls-t">Syncing</span><button class="ls-x" type="button">Cancel</button>`;
    el.querySelector(".ls-x").addEventListener("pointerdown", (e) => { e.stopPropagation(); if (typeof pycmd === "function") pycmd("lumen:sync:cancel"); });
    (document.body || document.documentElement).appendChild(el);
    return el;
  }
  function enter() {
    if (shown) return; shown = true;
    el.style.opacity = "";
    if (!reduce) el.animate([{ opacity: 0, transform: "translateY(10px) scale(.92)" }, { opacity: 1, transform: "none" }], { duration: 320, easing: "cubic-bezier(.2,.8,.2,1)" });
  }
  function leave(delay) {
    clearTimeout(hideT);
    hideT = setTimeout(() => {
      if (!el) return;
      const node = el; shown = false;
      if (reduce) return node.remove();
      // exits the way it came: down and out of the corner
      node.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateY(10px) scale(.92)" }], { duration: 260, easing: "cubic-bezier(.4,0,1,1)", fill: "forwards" })
        .onfinish = () => { if (!shown) node.remove(); };
    }, delay);
  }
  window.lumenSync = function (m) {
    m = m || {};
    if (m.state === "hide") { if (el) leave(0); return; }
    build(); clearTimeout(hideT);
    const t = el.querySelector(".ls-t");
    if (m.state === "done") {
      el.classList.add("done"); t.textContent = "Up to date";
      enter(); leave(1600);
      return;
    }
    el.classList.remove("done");
    t.textContent = m.label ? m.label : "Syncing";
    enter();
  };
  // a sync already running when this page loaded (e.g. the home screen redrew mid-sync)
  const init = () => {
    const s = window.LUMEN_SYNC;
    if (s && s.active) lumenSync({ state: "syncing", label: s.label });
    else if (s && s.done) lumenSync({ state: "done" });   // finished just as this page was drawn
  };
  if (document.body) init(); else addEventListener("DOMContentLoaded", init);
})();
