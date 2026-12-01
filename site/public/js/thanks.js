/* After Every.org: wait for the donation to be confirmed (every 2 s, for up
   to 10 minutes), then hand over the download. */
(function () {
  "use strict";
  const L = window.LumenSite, doc = document;
  const $ = (s) => doc.querySelector(s);
  const POLL_MS = 2000, LIMIT_MS = 10 * 60 * 1000;

  function show(state) {
    doc.querySelectorAll("[data-state]").forEach((el) => {
      const on = el.dataset.state === state;
      if (on && el.hidden) { el.hidden = false; el.classList.remove("view-in"); void el.offsetWidth; el.classList.add("view-in"); }
      else if (!on) el.hidden = true;
    });
    const pip = $(".buddy-slot .lumen-av");
    if (pip) pip.classList.toggle("alive", state !== "expired" && state !== "missing");
  }

  // the home page offers a way back to a pending order until it's done or gone
  function forget() { try { localStorage.removeItem("lumen-order"); } catch (e) {} }

  function paid(href) {
    const a = $("#dl");
    a.href = href;
    show("paid");
    forget();
    requestAnimationFrame(() => a.focus({ preventScroll: true }));
  }

  let timer = 0, until = 0, stopped = false;
  async function poll(order) {
    if (stopped) return;
    const r = await L.api("/api/status?order=" + encodeURIComponent(order), { timeout: 8000 });
    const s = r.data && r.data.status;
    if (r.ok && s === "paid" && typeof r.data.download === "string" && r.data.download.indexOf("/download?") === 0) { stopped = true; paid(r.data.download); return; }
    if (r.ok && s === "expired") { stopped = true; forget(); show("expired"); return; }
    if (!r.ok && (r.status === 400 || r.status === 404)) { stopped = true; forget(); show("missing"); return; }
    // pending, or a hiccup on the way: keep trying until the time runs out
    if (Date.now() >= until) { show("slow"); return; }
    timer = setTimeout(() => poll(order), POLL_MS);
  }
  function start(order) {
    clearTimeout(timer);
    stopped = false;
    until = Date.now() + LIMIT_MS;
    show("wait");
    poll(order);
  }

  function ready(fn) { if (doc.readyState !== "loading") fn(); else doc.addEventListener("DOMContentLoaded", fn); }
  ready(() => L.config.then((cfg) => {
    // free mode: nothing to wait for, so this page just leads to the download
    if (cfg.mode === "free" && !cfg.auto && !L.params.has("demo")) { location.replace("/#get"); return; }
    if (window.LumenAvatars) $(".buddy-slot").innerHTML = window.LumenAvatars.wrap("pip", 104, "alive");
    const order = (L.params.get("order") || "").trim();
    if (L.params.has("demo")) {   // preview without the backend: confirmed after a moment
      show("wait");
      setTimeout(() => paid("https://github.com/" + L.REPO + "/releases/latest/download/lumen.ankiaddon"), 3000);
      return;
    }
    if (!/^[A-Za-z0-9_-]{4,128}$/.test(order)) { show("missing"); return; }
    $("#again").addEventListener("click", () => start(order));
    start(order);
  }));
})();
