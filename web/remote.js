/* Remotes in Anki's main window (remote_input.py injects it only while something is on).
   - Typing: tells Lumen when a text field has focus ("lumen:remote:typing:1" / ":0"), so the remote
     buttons that are typing keys switch off and the key reaches the field.
   - Back: window.__lumenRemoteBack() leaves a field, or closes the bar or chat, or presses Escape.
   - The mouse wheel: tells Lumen when the card is scrolled to its top or bottom ("lumen:remote:edge:1:0").
   - Game controllers (Gamepad API): polls every 30 ms while this page is visible and a controller is there (every
     200 ms while none is); a button going down sends "lumen:remote:pad:<n>", where n comes from web/padread.js
     (standard positions, whatever the controller's mode). It doesn't wait for this page to have the keyboard:
     a click in Anki's top or bottom bar takes it, and the controller should still work. remote_input.py drops
     presses while another window is in front. Buttons already down when polling starts (one held while the
     next screen loads) don't count until they come up and go down again. The first controller seen while
     opt.padOld is on (buttons taught before 1.1.2, in the browser's raw numbers) sends
     "lumen:remote:padmigrate:{layout, codes}" first, so remote_input.py can move them onto the same buttons.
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
  const read = (pad) => {
    if (window.lumenPadRead) return window.lumenPadRead.pressed(pad);
    const out = new Set();   // (web/padread.js missing: the standard layout's buttons)
    (pad.buttons || []).forEach((b, i) => { if (b && (b.pressed || b.value > 0.5)) out.add(i); });
    return out;
  };
  let prev = {}, timer = 0, seed = false, migrated = false;
  function poll() {
    timer = 0;
    if (!opt.pad || document.visibilityState !== "visible") return stopPads();
    const pads = navigator.getGamepads ? navigator.getGamepads() : [];
    const now = {};
    let any = false;
    for (const pad of pads || []) {
      if (!pad || pad.connected === false) continue;
      any = true;
      if (opt.padOld && !migrated && window.lumenPadRead) {
        migrated = true;
        send("lumen:remote:padmigrate:" + JSON.stringify({ layout: window.lumenPadRead.about(pad).layout, codes: window.lumenPadRead.codes(pad) }));
      }
      const cur = read(pad), was = prev[pad.index];
      // (a controller that turns up later sends what's down: its first press is what wakes it in Chromium)
      if (!seed) cur.forEach((i) => { if (!was || !was.has(i)) send("lumen:remote:pad:" + i); });
      now[pad.index] = cur;
    }
    prev = now; seed = false;
    clearTimeout(timer);   // (a gamepadconnected handler run inside getGamepads() may have started one already)
    timer = setTimeout(poll, any ? 30 : 200);
  }
  function startPads() {
    if (!opt.pad || !navigator.getGamepads || timer || document.visibilityState !== "visible") return;
    seed = true;
    poll();
  }
  function stopPads() { if (timer) clearTimeout(timer); timer = 0; prev = {}; }
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") startPads(); else stopPads(); });
  addEventListener("gamepadconnected", () => {   // look at once: the press that woke it may be short
    if (!opt.pad || !navigator.getGamepads || document.visibilityState !== "visible") return;
    if (timer) clearTimeout(timer);
    poll();
  });
  window.__lumenRemotePoll = poll;   // (tests)
  window.__lumenRemotePressed = read;

  window.__lumenRemoteSet = function (o) {
    Object.assign(opt, o || {});
    window.__lumenRemoteOn = !!opt.on;   // the chat's "give the keyboard back" timer reads it (assistant.js)
    typing = null; report();
    if (opt.scroll) { hookEdges(); edges(true); }
    if (opt.pad) startPads(); else stopPads();
  };
  window.__lumenRemoteSet(window.__lumenRemote || {});
})();
