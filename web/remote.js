/* Remotes in Anki's main window (remote_input.py injects it only while something is on).
   - Typing: tells Lumen when a text field has focus ("lumen:remote:typing:1" / ":0"), so the remote
     buttons that are typing keys switch off and the key reaches the field.
   - Back: window.__lumenRemoteBack() leaves a field, or closes the bar or chat, or presses Escape.
   - The mouse wheel: tells Lumen when the card is scrolled to its top or bottom ("lumen:remote:edge:1:0").
   - Game controllers (Gamepad API): polls every 50 ms, only while this window is visible and focused;
     a button going down sends "lumen:remote:pad:<index>" (standard mapping). A stick pushed past 0.6
     counts as the D-pad. For 0.3 s after the window gets focus back nothing is sent, so a button held
     while you were elsewhere doesn't count.
   window.__lumenRemoteSet({on, typing, pad, scroll}) turns each part on or off. */
(function () {
  if (window.__lumenRemoteSet) return;
  const opt = { on: false, typing: false, pad: false, scroll: false };
  const send = (m) => { if (typeof window.pycmd === "function") window.pycmd(m); };

  /* ---------------- typing ---------------- */
  const NOT_TEXT = /^(button|checkbox|radio|range|color|file|submit|reset|image|hidden)$/i;
  function editable(el) {
    if (!el || el === document.body || el === document.documentElement) return false;
    if (el.isContentEditable) return true;
    const t = el.tagName;
    return t === "TEXTAREA" || t === "SELECT" || (t === "INPUT" && !NOT_TEXT.test(el.type || ""));
  }
  let typing = null;
  function report() {
    const now = !!(opt.typing && editable(document.activeElement));
    if (now === typing) return;
    typing = now;
    send("lumen:remote:typing:" + (now ? 1 : 0));
  }
  document.addEventListener("focusin", report, true);
  document.addEventListener("focusout", () => setTimeout(report, 0), true);
  window.__lumenRemoteTyping = () => editable(document.activeElement);

  /* ---------------- Back ---------------- */
  window.__lumenRemoteBack = function () {
    const a = document.activeElement;
    const esc = (t) => t.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", code: "Escape", bubbles: true, cancelable: true }));
    if (editable(a)) {
      // a field in the chat or the bar: its own Escape (a kept-open chat steps aside, others close)
      if (a.closest && a.closest(".as-bubbles, .as-root, .as-panel")) { esc(a); if (document.activeElement === a) a.blur(); return true; }
      a.blur(); return true;
    }
    const as = window.lumenAssist;
    if (as) {
      if (document.querySelector(".as-root.on") && as.closeBar) { as.closeBar(); return true; }
      if (document.querySelector(".as-bubbles.on:not(.as-panel)") && as.closeBubble) { as.closeBubble(); return true; }
    }
    esc(a || document.body);
    return true;
  };

  /* ---------------- the card's edges, for the wheel ---------------- */
  let edge = "", edgeHooked = false;
  function edges(force) {
    if (!opt.scroll) return;
    const el = document.scrollingElement || document.documentElement;
    const top = el.scrollTop <= 1, bottom = el.scrollTop + innerHeight >= el.scrollHeight - 2;
    const s = (top ? 1 : 0) + ":" + (bottom ? 1 : 0);
    if (!force && s === edge) return;
    edge = s;
    send("lumen:remote:edge:" + s);
  }
  // a new card or the answer: now, and again once images and fonts have settled
  window.__lumenRemoteEdge = (force) => { edges(!!force); setTimeout(() => edges(false), 150); setTimeout(() => edges(false), 450); };
  function hookEdges() {
    if (edgeHooked || !opt.scroll) return;
    edgeHooked = true;
    addEventListener("scroll", () => edges(false), { passive: true });
    addEventListener("resize", () => edges(false));
    if (window.ResizeObserver && document.body) new ResizeObserver(() => edges(false)).observe(document.body);
  }

  /* ---------------- game controllers ---------------- */
  const AXIS = 0.6;
  // the buttons down on one pad right now, sticks past AXIS counted as the D-pad (12 up, 13 down, 14 left, 15 right)
  function pressed(pad) {
    const out = new Set();
    (pad.buttons || []).forEach((b, i) => { if (b && (b.pressed || (typeof b.value === "number" && b.value > 0.5))) out.add(i); });
    const ax = pad.axes || [];
    if (ax.length >= 2) {
      if (ax[1] < -AXIS) out.add(12); else if (ax[1] > AXIS) out.add(13);
      if (ax[0] < -AXIS) out.add(14); else if (ax[0] > AXIS) out.add(15);
    }
    return out;
  }
  let prev = {}, timer = 0, quietUntil = 0;
  function poll() {
    if (!opt.pad || document.visibilityState !== "visible" || !document.hasFocus()) return stopPads();
    const pads = navigator.getGamepads ? navigator.getGamepads() : [];
    const now = performance.now();
    for (const pad of pads || []) {
      if (!pad || pad.connected === false) continue;
      const cur = pressed(pad), was = prev[pad.index] || new Set();
      if (now >= quietUntil) cur.forEach((i) => { if (!was.has(i)) send("lumen:remote:pad:" + i); });
      prev[pad.index] = cur;
    }
  }
  function startPads(wake) {
    if (!opt.pad || !navigator.getGamepads || timer) return;
    if (document.visibilityState !== "visible" || !document.hasFocus()) return;
    if (wake) quietUntil = performance.now() + 300;
    timer = setInterval(poll, 50);
  }
  function stopPads() { if (timer) clearInterval(timer); timer = 0; prev = {}; }
  addEventListener("focus", () => startPads(true));
  addEventListener("blur", stopPads);
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") startPads(true); else stopPads(); });
  addEventListener("gamepadconnected", () => startPads(false));
  window.__lumenRemotePoll = poll;   // (tests)
  window.__lumenRemotePressed = pressed;

  window.__lumenRemoteSet = function (o) {
    Object.assign(opt, o || {});
    window.__lumenRemoteOn = !!opt.on;   // the chat's "give the keyboard back" timer reads it (assistant.js)
    typing = null; report();
    if (opt.scroll) { hookEdges(); edges(true); }
    if (opt.pad) startPads(true); else stopPads();
  };
  window.__lumenRemoteSet(window.__lumenRemote || {});
})();
