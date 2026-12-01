/* Lumen's website: what every page shares.
   - a spring (critically damped by default, interruptible, carries velocity)
   - the API (/api/*) with a demo mode for previews without the backend
   - the glass sheets (Get Lumen, Watch it) that grow from their button
   - reveals on scroll, and videos that load late and play only while seen */
(function () {
  "use strict";
  const doc = document, root = doc.documentElement;
  const mq = (q) => matchMedia(q);
  const reduceQ = mq("(prefers-reduced-motion: reduce)");
  const reduced = () => reduceQ.matches;
  const $ = (s, el) => (el || doc).querySelector(s);
  const $$ = (s, el) => Array.from((el || doc).querySelectorAll(s));

  /* ---------------------------------------------------------------- spring
     Apple's two numbers: response (seconds, how quick) and damping (1 = no
     overshoot). It always moves from where it is now, keeping its velocity,
     so a new target mid-flight never jumps. */
  function spring(o) {
    const s = { x: o.value || 0, v: 0, target: o.value || 0, raf: 0, last: 0, eps: o.eps || 0.001 };
    let k = 0, c = 0;
    s.config = (response, damping) => { const w = (2 * Math.PI) / response; k = w * w; c = 2 * (damping == null ? 1 : damping) * w; };
    s.config(o.response || 0.4, o.damping);
    function tick(now) {
      const dt = Math.min(0.05, s.last ? (now - s.last) / 1000 : 1 / 60);
      s.last = now;
      const n = Math.max(1, Math.ceil(dt * 240)), h = dt / n;
      for (let i = 0; i < n; i++) { s.v += (-k * (s.x - s.target) - c * s.v) * h; s.x += s.v * h; }
      if (Math.abs(s.x - s.target) < s.eps && Math.abs(s.v) < s.eps * 20) {
        s.x = s.target; s.v = 0; s.raf = 0;
        o.onUpdate && o.onUpdate(s.x);
        o.onRest && o.onRest(s.x);
        return;
      }
      o.onUpdate && o.onUpdate(s.x);
      s.raf = requestAnimationFrame(tick);
    }
    s.to = (target, opt) => {
      opt = opt || {};
      s.target = target;
      if (opt.velocity != null) s.v = opt.velocity;
      if (opt.response) s.config(opt.response, opt.damping);
      if (!s.raf) { s.last = 0; s.raf = requestAnimationFrame(tick); }
    };
    s.stop = () => { if (s.raf) cancelAnimationFrame(s.raf); s.raf = 0; };
    s.jump = (x) => { s.stop(); s.x = s.target = x; s.v = 0; o.onUpdate && o.onUpdate(x); };
    s.moving = () => !!s.raf;
    return s;
  }
  // momentum: where a flick would come to rest (Apple's projection, deceleration 0.998)
  const project = (v, d) => ((v / 1000) * (d || 0.998)) / (1 - (d || 0.998));
  // soft edges: the further past, the less it follows
  const rubberband = (over, dim, cst) => { cst = cst || 0.55; return (over * dim * cst) / (dim + cst * Math.abs(over)); };

  /* ---------------------------------------------------------------- API + config */
  const params = new URLSearchParams(location.search);
  const DEMO_CONFIG = { price: 3, currency: "USD", charity: { name: "Your charity", url: "", slug: "" }, mode: "honor", stats: false };
  const REPO = "LumenAddOn/lumen";
  const GH_FILE = "https://github.com/" + REPO + "/releases/latest/download/lumen.ankiaddon";

  async function api(path, opt) {
    opt = opt || {};
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), opt.timeout || 12000);
    try {
      const init = { method: opt.method || "GET", headers: { Accept: "application/json" }, signal: ctl.signal, cache: "no-store" };
      if (opt.json !== undefined) { init.headers["Content-Type"] = "application/json"; init.body = JSON.stringify(opt.json); }
      const r = await fetch(path, init);
      let data = null;
      try { data = await r.json(); } catch (e) { /* not JSON */ }
      return { ok: r.ok && data !== null, status: r.status, data: data || {} };
    } catch (e) {
      return { ok: false, status: 0, data: {}, network: true };
    } finally { clearTimeout(timer); }
  }

  const configReady = (async () => {
    if (params.has("demo")) return Object.assign({ demo: true }, DEMO_CONFIG);
    const r = await api("/api/config", { timeout: 5000 });
    const d = r.data;
    // no backend answering (a static preview, or an outage): the free download from GitHub
    if (!r.ok || typeof d.price !== "number" || !d.charity || !d.charity.name) return { price: 3, currency: "USD", charity: { name: "", url: "", slug: "" }, mode: "free", stats: false, download: GH_FILE, auto: true };
    return d;
  })();

  function money(n, currency) {
    try {
      const whole = Math.round(n) === n;
      return new Intl.NumberFormat("en-US", { style: "currency", currency: currency || "USD", minimumFractionDigits: whole ? 0 : 2, maximumFractionDigits: whole ? 0 : 2 }).format(n);
    } catch (e) { return "$" + n; }
  }

  // fill in the price and the charity everywhere they're mentioned
  configReady.then((cfg) => {
    const price = money(cfg.price, cfg.currency);
    $$("[data-price]").forEach((el) => { el.textContent = price; });
    $$("[data-charity]").forEach((el) => { el.textContent = cfg.charity.name; });
    $$("a[data-charity-link]").forEach((a) => {
      if (cfg.charity.url && /^https:\/\//.test(cfg.charity.url)) { a.href = cfg.charity.url; a.target = "_blank"; a.rel = "noopener"; }
      else { a.removeAttribute("href"); }
    });
    if (cfg.demo) root.classList.add("demo");
    root.classList.toggle("paid", cfg.mode !== "free");
  });

  /* ---------------------------------------------------------------- reveals: rise out of a soft blur */
  function reveals() {
    const els = $$(".rise");
    if (!("IntersectionObserver" in window)) { els.forEach((el) => el.classList.add("in")); return; }
    const io = new IntersectionObserver((entries) => {
      entries.forEach((en) => {
        if (!en.isIntersecting) return;
        const el = en.target;
        el.classList.add("in");
        io.unobserve(el);
        // once it has arrived, drop the filter so it costs nothing while scrolling
        setTimeout(() => el.classList.add("done"), 1400 + (parseFloat(getComputedStyle(el).getPropertyValue("--d")) || 0) * 1000);
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });
    els.forEach((el) => io.observe(el));
  }

  /* ---------------------------------------------------------------- media: lazy, and only playing while seen
     <video data-webm data-mp4 data-poster poster="(a screenshot we have)">.
     A missing file is fine: the poster simply stays. */
  function primeVideo(v) {
    if (v._primed) return;
    v._primed = true;
    if (v.dataset.poster) {   // the recorded poster, if it exists; else keep the screenshot
      const im = new Image();
      im.onload = () => { v.poster = v.dataset.poster; };
      im.src = v.dataset.poster;
    }
    const srcs = [];
    if (v.dataset.webm && v.canPlayType("video/webm")) srcs.push(v.dataset.webm);
    if (v.dataset.mp4) srcs.push(v.dataset.mp4);
    let i = 0;
    const next = () => {
      if (i >= srcs.length) {
        v.dataset.failed = "1";
        v.removeEventListener("error", next);
        v.removeAttribute("src"); v.load();
        v.dispatchEvent(new CustomEvent("lumen:novideo"));
        return;
      }
      v.src = srcs[i++];
      v.load();
    };
    v.addEventListener("error", next);
    v.addEventListener("loadeddata", () => { v.dataset.ready = "1"; update(v); }, { once: true });
    next();
  }
  function update(v) {
    if (!v.classList.contains("auto")) return;
    const visible = v._seen && v.dataset.active !== "0" && !doc.hidden;
    if (reduced()) { if (!visible && !v.paused) v.pause(); return; }   // never starts by itself
    if (visible && v.dataset.ready && !v.dataset.failed) { const p = v.play(); if (p && p.catch) p.catch(() => {}); }
    else if (!v.paused) v.pause();
  }
  const lazyIO = "IntersectionObserver" in window ? new IntersectionObserver((entries) => {
    entries.forEach((en) => {
      const el = en.target;
      if (en.isIntersecting) {
        if (el.tagName === "VIDEO") primeVideo(el);
        else if (el.dataset.src) { el.src = el.dataset.src; el.removeAttribute("data-src"); }
        lazyIO.unobserve(el);
      }
    });
  }, { rootMargin: "600px 0px" }) : null;
  const seenIO = "IntersectionObserver" in window ? new IntersectionObserver((entries) => {
    entries.forEach((en) => { en.target._seen = en.intersectionRatio >= 0.3; update(en.target); });
  }, { threshold: [0, 0.3, 0.6] }) : null;
  function watchMedia(scope) {
    $$("video.auto", scope).forEach((v) => {
      v.muted = true; v.playsInline = true;
      // no autoplay with reduced motion: you start it yourself. Not in the decorative
      // (aria-hidden) story frame; the carousel gives controls to its current slide only.
      if (reduced() && !v.closest(".story-frame, .slide")) v.controls = true;
      if (lazyIO) { lazyIO.observe(v); seenIO.observe(v); } else { primeVideo(v); v._seen = true; }
    });
    $$("img[data-src]", scope).forEach((im) => { if (lazyIO) lazyIO.observe(im); else im.src = im.dataset.src; });
  }
  doc.addEventListener("visibilitychange", () => $$("video").forEach((v) => v._primed && update(v)));

  /* ---------------------------------------------------------------- sheets
     A glass sheet grows out of the button that opened it (transform-origin at
     that button) and goes back into it the same way. A spring drives it, so
     closing mid-open just turns around. Focus is trapped while it's open and
     handed back afterwards; Esc and the scrim close it. */
  const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select, textarea, video[controls], [tabindex]:not([tabindex="-1"])';
  let openSheet = null;

  function makeSheet(rootEl, hooks) {
    hooks = hooks || {};
    const scrim = $(".scrim", rootEl), panel = $(".sheet", rootEl), inner = $(".inner", panel) || panel;
    let opener = null, isOpen = false, origin = null;
    const sp = spring({ value: 0, response: 0.42, damping: 1, eps: 0.002, onUpdate: render, onRest: rest });
    function render(p) {
      const q = Math.max(0, Math.min(1.2, p));
      scrim.style.opacity = Math.min(1, q).toFixed(3);
      if (reduced()) { panel.style.opacity = Math.min(1, q).toFixed(3); panel.style.transform = ""; inner.style.filter = ""; return; }
      const s = 0.08 + 0.92 * q;
      panel.style.opacity = Math.min(1, q * 2.4).toFixed(3);
      panel.style.transform = `scale(${s.toFixed(4)})`;
      const b = (1 - Math.min(1, q)) * 10;
      inner.style.filter = b > 0.2 ? `blur(${b.toFixed(2)}px)` : "";
      inner.style.opacity = Math.min(1, Math.max(0, (q - 0.25) / 0.6)).toFixed(3);
    }
    function rest(p) {
      panel.style.willChange = "";
      if (p === 0 && !isOpen) {
        rootEl.hidden = true;
        rootEl.style.pointerEvents = "";
        root.classList.remove("locked");
        setInert(false);
        hooks.onClosed && hooks.onClosed();
        if (opener && opener.isConnected) { try { opener.focus({ preventScroll: true }); } catch (e) {} }
        opener = null;
      }
    }
    function placeOrigin(trigger) {
      // where the trigger is, in the panel's own (untransformed) box
      let x, y;
      if (trigger && trigger.getBoundingClientRect && trigger.isConnected && trigger.offsetParent !== null) {
        const r = trigger.getBoundingClientRect();
        x = r.left + r.width / 2; y = r.top + r.height / 2;
      } else { x = innerWidth / 2; y = innerHeight * 0.35; }
      origin = { x: x - panel.offsetLeft, y: y - panel.offsetTop };
      panel.style.transformOrigin = `${origin.x.toFixed(1)}px ${origin.y.toFixed(1)}px`;
    }
    function open(trigger) {
      if (openSheet && openSheet !== api_) openSheet.close(true);
      opener = trigger || doc.activeElement;
      if (!isOpen) {
        rootEl.hidden = false;
        rootEl.style.pointerEvents = "";
        root.classList.add("locked");
        setInert(true, rootEl);
        if (!sp.moving() && sp.x === 0) render(0);
        // grabbed back mid-close: keep the origin, so it turns around on the same path
        if (sp.x < 0.02) placeOrigin(trigger);
      }
      isOpen = true; openSheet = api_;
      hooks.onOpen && hooks.onOpen();
      panel.style.willChange = "transform, opacity";
      sp.to(1, { response: reduced() ? 0.22 : 0.42, damping: 1 });
      requestAnimationFrame(() => {
        const f = focusables().find((el) => !el.classList.contains("x")) || panel;
        try { f.focus({ preventScroll: true }); } catch (e) {}
      });
    }
    function close(instant) {
      if (!isOpen) return;
      isOpen = false;
      if (openSheet === api_) openSheet = null;
      hooks.onClose && hooks.onClose();
      panel.style.willChange = "transform, opacity";
      if (instant) { sp.jump(0); rest(0); return; }
      // while it shrinks away the page is live again: clicks go through the
      // scrim, so pressing Get Lumen again catches the sheet and reverses it
      setInert(false);
      rootEl.style.pointerEvents = "none";
      sp.to(0, { response: reduced() ? 0.2 : 0.36, damping: 1 });
    }
    scrim.addEventListener("click", () => close());
    $$("[data-close]", rootEl).forEach((b) => b.addEventListener("click", () => close()));
    // what Tab can reach right now (not hidden, not inert)
    const focusables = () => $$(FOCUSABLE, panel).filter((el) => el.getClientRects().length && !el.closest("[inert], [hidden]"));
    // keys are heard on the document, so Esc works even if focus wandered off
    doc.addEventListener("keydown", (e) => {
      if (!isOpen) return;
      if (e.key === "Escape") { e.preventDefault(); close(); return; }
      if (e.key !== "Tab") return;
      const f = focusables();
      if (!f.length) { e.preventDefault(); return; }
      const first = f[0], last = f[f.length - 1];
      if (e.shiftKey && (doc.activeElement === first || !panel.contains(doc.activeElement))) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && (doc.activeElement === last || !panel.contains(doc.activeElement))) { e.preventDefault(); first.focus(); }
    });
    const api_ = { open, close, isOpen: () => isOpen, el: rootEl, panel };
    return api_;
  }
  function setInert(on, keep) {
    Array.from(doc.body.children).forEach((el) => {
      if (el === keep || el.tagName === "SCRIPT" || el.classList.contains("sheet-root")) return;
      if (on) el.setAttribute("inert", ""); else el.removeAttribute("inert");
    });
  }

  /* ---------------------------------------------------------------- the Get Lumen sheet */
  function getSheet() {
    const el = $("#get");
    if (!el) return;
    const v = {
      main: $(".view-main", el), done: $(".view-done", el),
      donate: $("#donate", el), msg: $("#donate-msg", el),
      toggle: $("#code-toggle", el), box: $("#code-box", el), form: $("#code-form", el), input: $("#code", el), apply: $("#code-apply", el), codeMsg: $("#code-msg", el),
      dl: $("#dl-link", el), resume: $("#resume", el), resumeLink: $("#resume-link", el),
    };
    const sheet = makeSheet(el, {
      onOpen() { if (location.hash !== "#get") history.replaceState(null, "", "#get"); checkPending(); },
      onClose() { if (location.hash === "#get") history.replaceState(null, "", location.pathname + location.search); },
    });
    let cfg = DEMO_CONFIG;
    configReady.then((c) => {
      cfg = c;
      if (c.demo) $$(".demo-tag", el).forEach((t) => (t.hidden = false));
      if (c.mode === "free") {   // no donation: the sheet is just the download and how to install it
        const ok = typeof c.download === "string" && (c.download === "/download" || c.download.indexOf("https://github.com/") === 0);
        v.dl.href = ok ? c.download : GH_FILE;
        $(".done-title", el).textContent = "Get Lumen";
        v.main.hidden = true;
        v.done.hidden = false;
      }
    });
    // open once the mode is known, so the sheet never starts on the wrong view
    const openGet = (t) => configReady.then(() => { if (!sheet.isOpen()) sheet.open(t); });

    doc.addEventListener("click", (e) => {
      const t = e.target.closest("[data-get]");
      if (!t) return;
      e.preventDefault();
      if (sheet.isOpen()) sheet.open(t); else openGet(t);
    });
    const fromHash = () => { if (location.hash === "#get" && !sheet.isOpen()) openGet($(".nav [data-get]")); };
    addEventListener("hashchange", fromHash);
    if (location.hash === "#get") requestAnimationFrame(fromHash);

    // a working button keeps its width (nothing beside it jumps) and its name
    function busy(btn, on, label) {
      if (on) {
        btn._label = btn.innerHTML;
        btn.style.minWidth = btn.offsetWidth + "px";
        btn.setAttribute("aria-busy", "true"); btn.disabled = true;
        btn.innerHTML = `<span class="spin" aria-hidden="true"></span>${label}`;
      } else {
        btn.removeAttribute("aria-busy"); btn.disabled = false; btn.style.minWidth = "";
        if (btn._label) btn.innerHTML = btn._label;
      }
    }
    function say(el_, text, kind) { el_.className = "msg" + (kind ? " " + kind : ""); el_.textContent = text || ""; }

    v.donate.addEventListener("click", async () => {
      say(v.msg, "");
      if (cfg.demo) {
        say(v.msg, `Preview mode: on the live site this opens Every.org to donate ${money(cfg.price, cfg.currency)} to ${cfg.charity.name}, then brings you back here to download.`, "info");
        return;
      }
      busy(v.donate, true, "Opening Every.org…");
      const r = await api("/api/order", { method: "POST" });
      if (r.ok && r.data.url && /^https:\/\//.test(r.data.url)) {
        try { localStorage.setItem("lumen-order", JSON.stringify({ id: r.data.order || "", t: Date.now() })); } catch (e) {}
        location.assign(r.data.url);
        setTimeout(() => busy(v.donate, false), 4000);   // if you come straight back
        return;
      }
      busy(v.donate, false);
      if (r.status === 429) say(v.msg, r.data.error || "Lots of people at once. Try again in a minute.", "err");
      else if (r.network) say(v.msg, "Couldn't reach Lumen's site. Check your connection and try again.", "err");
      else say(v.msg, r.data.error || "Something went wrong on our side. Try again in a moment.", "err");
    });

    v.toggle.addEventListener("click", () => {
      const open = v.toggle.getAttribute("aria-expanded") !== "true";
      v.toggle.setAttribute("aria-expanded", String(open));
      v.box.classList.toggle("open", open);
      v.box.toggleAttribute("inert", !open);
      if (open) setTimeout(() => v.input.focus({ preventScroll: true }), reduced() ? 0 : 120);
    });
    v.input.addEventListener("input", () => { v.input.removeAttribute("aria-invalid"); say(v.codeMsg, ""); });
    v.form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const code = v.input.value.trim();
      if (!code) { v.input.setAttribute("aria-invalid", "true"); say(v.codeMsg, "Type your code first.", "err"); v.input.focus(); return; }
      if (code.length > 64) { v.input.setAttribute("aria-invalid", "true"); say(v.codeMsg, "That code isn't valid.", "err"); return; }
      busy(v.apply, true, '<span class="sr">Checking your code…</span>');
      let r;
      if (cfg.demo) {
        await new Promise((res) => setTimeout(res, 500));
        r = code.toUpperCase() === "DEMO" ? { ok: true, data: { download: GH_FILE } } : { ok: false, status: 400, data: { error: "That code isn't valid. (In preview mode, try DEMO.)" } };
      } else r = await api("/api/redeem", { method: "POST", json: { code } });
      busy(v.apply, false);
      if (r.ok && typeof r.data.download === "string" && /^(\/download\?|https:\/\/github\.com\/)/.test(r.data.download)) {
        showDone(r.data.download, "Your code worked.");
        return;
      }
      v.input.setAttribute("aria-invalid", "true");
      if (r.status === 429) say(v.codeMsg, r.data.error || "Too many tries. Try again in a few minutes.", "err");
      else if (r.network) say(v.codeMsg, "Couldn't reach Lumen's site. Check your connection and try again.", "err");
      else say(v.codeMsg, r.data.error || "That code isn't valid.", "err");
      v.input.select();
    });

    // Donated but never came back from Every.org (closed the tab, no redirect)?
    // Offer the way back to the thanks page, unless that order has expired.
    let pendingChecked = false;
    function pendingOrder() {
      let raw = null;
      try { raw = localStorage.getItem("lumen-order"); } catch (e) { return null; }
      if (!raw) return null;
      let o;
      try { o = JSON.parse(raw); } catch (e) { o = { id: raw, t: Date.now() }; }   // older, plain form
      if (typeof o === "string") o = { id: o, t: Date.now() };
      const id = o && typeof o.id === "string" ? o.id : "";
      if (!/^[A-Za-z0-9_-]{4,128}$/.test(id) || (o.t && Date.now() - o.t > 30 * 864e5)) {
        try { localStorage.removeItem("lumen-order"); } catch (e) {}
        return null;
      }
      return id;
    }
    function checkPending() {
      if (!v.resume || cfg.mode === "free") return;
      const id = cfg.demo ? null : pendingOrder();
      if (!id) { v.resume.hidden = true; return; }
      v.resumeLink.href = "/thanks.html?order=" + encodeURIComponent(id);
      v.resume.hidden = false;
      if (pendingChecked) return;
      pendingChecked = true;
      api("/api/status?order=" + encodeURIComponent(id), { timeout: 6000 }).then((r) => {
        if ((r.ok && r.data.status === "expired") || r.status === 400 || r.status === 404) {
          try { localStorage.removeItem("lumen-order"); } catch (e) {}
          v.resume.hidden = true;
        }
      });
    }

    function showDone(href, title) {
      v.dl.href = href;
      $(".done-title", el).textContent = title;
      v.main.hidden = true;
      v.done.hidden = false;
      v.done.classList.remove("view-in"); void v.done.offsetWidth; v.done.classList.add("view-in");
      requestAnimationFrame(() => v.dl.focus({ preventScroll: true }));
    }
    return sheet;
  }

  /* ---------------------------------------------------------------- Watch it: the intro video in a sheet */
  function videoSheet() {
    const el = $("#watch");
    if (!el) return;
    const video = $("video", el), missing = $(".missing", el);
    const sheet = makeSheet(el, {
      onOpen() {
        if (!video._primed) {
          primeVideo(video);
          video.addEventListener("lumen:novideo", () => { missing.hidden = false; });
        }
        video.muted = false;
        const p = video.play(); if (p && p.catch) p.catch(() => { video.muted = true; video.play().catch(() => {}); });
      },
      onClose() { video.pause(); },
    });
    $$("[data-watch]").forEach((b) => b.addEventListener("click", (e) => { e.preventDefault(); sheet.open(b); }));
  }

  /* ---------------------------------------------------------------- go */
  function ready(fn) { if (doc.readyState !== "loading") fn(); else doc.addEventListener("DOMContentLoaded", fn); }
  ready(() => {
    reveals();
    watchMedia(doc);
    getSheet();
    videoSheet();
    $$("[data-year]").forEach((el) => (el.textContent = new Date().getFullYear()));
  });

  window.LumenSite = { spring, project, rubberband, api, config: configReady, money, reduced, watchMedia, update, params, REPO };
})();
