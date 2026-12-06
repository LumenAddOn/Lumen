/* Anki's own look, with Lumen's tools (Tools > Lumen > Look): the little of lumen.js that the tools on Anki's own
   screens use (lumen.js itself lays Lumen's look out on the page, so it doesn't come). */

// Every animation's duration goes through this, so Profile > Animation speed slows or quickens them together.
window.lumenMs = window.lumenMs || ((ms) => Math.round(ms * ((window.LUMEN && window.LUMEN.motion) || 1)));

// Anki defines pycmd() once its web channel is up, which can be after this runs: messages wait for it.
window.lumenCmd = window.lumenCmd || function (msg) {
  if (typeof window.pycmd === "function") return window.pycmd(msg);
  setTimeout(() => window.lumenCmd(msg), 25);
};

/* Resting, as on Lumen's pages: after 20 s with no pointer or scroll your assistant goes still (html.lumen-still,
   which mascot.js and avatars.js watch), so it isn't drawing every frame while you read cards. Moving the pointer
   wakes it; keys count only while you type into a field (the chat, Cmd+K), not while you answer cards. */
(function () {
  if (window.__lumenRest) return; window.__lumenRest = true;
  let t = 0, still = false;
  function rest(on) {
    if (on === still) return;
    still = on;
    document.documentElement.classList.toggle("lumen-still", on);
    document.querySelectorAll(".lumen-pip:not(.busy), .lumen-av").forEach((el) => {
      (el.getAnimations ? el.getAnimations({ subtree: true }) : []).forEach((a) => {
        if (a.effect && a.effect.getTiming().iterations === Infinity) { try { on ? a.pause() : a.play(); } catch (e) {} }
      });
    });
  }
  function poke() { clearTimeout(t); if (still) rest(false); t = setTimeout(() => rest(true), 20000); }
  ["pointermove", "pointerdown", "wheel"].forEach((e) => addEventListener(e, poke, { passive: true, capture: true }));
  const typing = (e) => { const el = e.target; return !!el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName || "")); };
  addEventListener("keydown", (e) => { if (typing(e)) poke(); }, { passive: true, capture: true });
  poke();
})();
