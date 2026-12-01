/* "Phone remote on": a small frosted pill bottom-left of Anki's main screen while the phone remote
   is on (the sync pill sits bottom-right). In review it shrinks to its dot. Click opens the Phone
   remote window. Also shows short notes ("iPhone Safari connected · Disconnect").
   lumenPhonePill({on, review, toast: {text, bold?, action?, h?}}) is called by phone_server.py. */
(function () {
  if (window.lumenPhonePill) return;
  var CSS = "" +
    "#lumen-phone{position:fixed;left:16px;bottom:16px;z-index:9994;display:flex;align-items:center;gap:8px;height:32px;box-sizing:border-box;" +
    "padding:0 13px 0 11px;border-radius:16px;cursor:pointer;user-select:none;-webkit-user-select:none;" +
    "font:600 12.5px/16px -apple-system,BlinkMacSystemFont,'SF Pro Text','Inter','Segoe UI',system-ui,sans-serif;letter-spacing:.01em;" +
    "color:var(--l-text,#1d1d1f);background:var(--l-glass,color-mix(in srgb,var(--l-surface-solid,#fff) 78%,transparent));" +
    "-webkit-backdrop-filter:var(--l-glass-blur,blur(22px) saturate(180%));backdrop-filter:var(--l-glass-blur,blur(22px) saturate(180%));" +
    "border:1px solid var(--l-border,rgba(0,0,0,.08));box-shadow:var(--l-glass-shadow,0 1px 3px rgba(0,0,0,.1),0 10px 30px rgba(0,0,0,.18));" +
    "transform-origin:0 100%;transition:transform 100ms ease-out;}" +
    "#lumen-phone:active{transform:scale(.97);}" +
    "#lumen-phone:focus-visible{outline:2px solid var(--l-accent,#0a84ff);outline-offset:2px;}" +
    "#lumen-phone .lp-dot{width:8px;height:8px;border-radius:50%;background:var(--l-good,#2f9e44);flex:none;box-shadow:0 0 0 3px color-mix(in srgb,var(--l-good,#2f9e44) 22%,transparent);}" +
    "#lumen-phone.dot{padding:0;width:32px;justify-content:center;}" +
    "#lumen-phone.dot .lp-t{display:none;}" +
    "#lumen-phone-note{position:fixed;left:16px;bottom:56px;z-index:9994;max-width:min(420px,calc(100vw - 32px));box-sizing:border-box;" +
    "display:flex;align-items:center;gap:10px;padding:9px 12px 9px 14px;border-radius:14px;" +
    "font:500 13px/18px -apple-system,BlinkMacSystemFont,'SF Pro Text','Inter','Segoe UI',system-ui,sans-serif;" +
    "color:var(--l-text,#1d1d1f);background:var(--l-glass-thick,color-mix(in srgb,var(--l-surface-solid,#fff) 84%,transparent));" +
    "-webkit-backdrop-filter:var(--l-glass-blur-thick,blur(30px) saturate(180%));backdrop-filter:var(--l-glass-blur-thick,blur(30px) saturate(180%));" +
    "border:1px solid var(--l-border,rgba(0,0,0,.08));box-shadow:var(--l-glass-shadow,0 1px 3px rgba(0,0,0,.1),0 10px 30px rgba(0,0,0,.18));transform-origin:0 100%;}" +
    "#lumen-phone-note b{font-weight:650;}" +
    "#lumen-phone-note button{all:unset;cursor:pointer;font-weight:650;color:var(--l-accent,#0a84ff);padding:2px 0;}" +
    "#lumen-phone-note button:focus-visible{outline:2px solid var(--l-accent,#0a84ff);outline-offset:2px;border-radius:4px;}" +
    "@media (prefers-reduced-transparency: reduce){#lumen-phone,#lumen-phone-note{background:var(--l-surface-solid,#fff);backdrop-filter:none;-webkit-backdrop-filter:none;}}" +
    "@media (prefers-contrast: more){#lumen-phone,#lumen-phone-note{background:var(--l-surface-solid,#fff);border-color:var(--l-text,#1d1d1f);}}";

  var reduce = function () { return matchMedia("(prefers-reduced-motion: reduce)").matches; };
  var pill = null, note = null, noteT = 0;

  function css() {
    if (document.getElementById("lumen-phone-css")) return;
    var st = document.createElement("style");
    st.id = "lumen-phone-css";
    st.textContent = CSS;
    document.head.appendChild(st);
  }

  function open() { if (typeof pycmd === "function") pycmd("lumen:phone:open"); }

  function show(m) {
    css();
    if (!pill || !pill.isConnected) {
      pill = document.createElement("div");
      pill.id = "lumen-phone";
      pill.setAttribute("role", "button");
      pill.setAttribute("tabindex", "0");
      pill.innerHTML = '<span class="lp-dot" aria-hidden="true"></span><span class="lp-t">Phone remote on</span>';
      pill.addEventListener("click", open);
      pill.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } });
      (document.body || document.documentElement).appendChild(pill);
      if (!reduce()) pill.animate([{ opacity: 0, transform: "translateY(8px) scale(.92)" }, { opacity: 1, transform: "none" }],
        { duration: 280, easing: "cubic-bezier(.2,.8,.2,1)" });
    }
    pill.classList.toggle("dot", !!m.review);
    pill.title = "Phone remote on";
    pill.setAttribute("aria-label", "Phone remote on. Open the Phone remote window.");
  }

  function hide() {
    if (pill) {
      var p = pill; pill = null;
      if (reduce()) p.remove();
      else p.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateY(8px) scale(.92)" }],
        { duration: 220, easing: "cubic-bezier(.4,0,1,1)", fill: "forwards" }).onfinish = function () { p.remove(); };
    }
    dropNote();
  }

  function dropNote() {
    clearTimeout(noteT);
    if (note) { note.remove(); note = null; }
  }

  function toast(t) {
    css();
    dropNote();
    note = document.createElement("div");
    note.id = "lumen-phone-note";
    note.setAttribute("role", "status");
    note.setAttribute("aria-live", "polite");
    var span = document.createElement("span");
    if (t.bold && t.text.indexOf(t.bold) === 0) {
      var b = document.createElement("b"); b.textContent = t.bold;
      span.appendChild(b);
      span.appendChild(document.createTextNode(t.text.slice(t.bold.length)));
    } else span.textContent = t.text;
    note.appendChild(span);
    if (t.action && t.h) {
      note.appendChild(document.createTextNode("·"));
      var btn = document.createElement("button");
      btn.type = "button"; btn.textContent = t.action;
      btn.addEventListener("click", function () { if (typeof pycmd === "function") pycmd("lumen:phone:drop:" + t.h); dropNote(); });
      note.appendChild(btn);
    }
    (document.body || document.documentElement).appendChild(note);
    if (!reduce()) note.animate([{ opacity: 0, transform: "translateY(6px) scale(.96)" }, { opacity: 1, transform: "none" }],
      { duration: 260, easing: "cubic-bezier(.2,.8,.2,1)" });
    noteT = setTimeout(dropNote, t.action ? 8000 : 6000);
  }

  window.lumenPhonePill = function (m) {
    m = m || {};
    window.__lumenPhoneOn = !!m.on;   // the kept-open chat gives the keyboard back after 10 s (assistant.js)
    if (m.on) show(m); else hide();
    if (m.toast && m.toast.text) toast(m.toast);
  };
  function first() { if (window.LUMEN_PHONE) window.lumenPhonePill(window.LUMEN_PHONE); }
  if (document.body) first(); else document.addEventListener("DOMContentLoaded", first);
})();
