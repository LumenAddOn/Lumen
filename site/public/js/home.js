/* The product page: the hero's entrance, the product reveal, the sticky
   story, the theme carousel, the assistant's eleven looks and the live charity total. */
(function () {
  "use strict";
  const L = window.LumenSite, doc = document;
  const $ = (s, el) => (el || doc).querySelector(s);
  const $$ = (s, el) => Array.from((el || doc).querySelectorAll(s));
  const reduced = L.reduced;
  const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
  const seg = (t, a, b) => clamp((t - a) / (b - a), 0, 1);
  const easeOut = (t) => 1 - Math.pow(1 - t, 3);

  /* ================================================================ hero
     Like Lumen's own startup: the forest comes out of the dark, motes of
     light gather into a point, and Pip springs up out of it; then the
     headline arrives letter by letter out of a soft blur. */
  function hero() {
    const el = $(".hero");
    if (!el) return;
    const slot = $(".hero-buddy", el), h1 = $("h1", el);
    // the headline, split into letters (words kept whole so lines break between words)
    const text = h1.textContent.trim();
    h1.setAttribute("aria-label", text);
    h1.innerHTML = text.split(" ").map((w) => `<span class="w" aria-hidden="true">${Array.from(w).map((c) => `<span class="ch">${c}</span>`).join("")}</span>`).join(" ");
    const chars = $$(".ch", h1), stages = $$(".stage", el);

    let av = null, parts = null;
    if (window.LumenAvatars) {
      slot.insertAdjacentHTML("beforeend", window.LumenAvatars.wrap("pip", slot.offsetWidth || 132, ""));
      av = $(".lumen-av", slot);
      parts = { all: $(".pip-all", av), body: $(".pip-body", av), sprout: $(".pip-sprout", av) };
      [parts.body, parts.sprout].forEach((p) => { if (p) { p.style.transformBox = "fill-box"; p.style.transformOrigin = "50% 100%"; } });
    }
    const halo = $(".halo", slot);

    // fog and Pip's breathing rest while the hero is out of sight
    if ("IntersectionObserver" in window) new IntersectionObserver(([en]) => el.classList.toggle("paused", !en.isIntersecting)).observe(el);
    // the navigation bar knows when it's over the forest and when it's over the page
    const nav = $(".nav");
    if (nav) {
      const inner = $(".hero-inner", el);
      let navRaf = 0;
      const navCheck = () => { navRaf = 0; nav.classList.toggle("on-page", inner.getBoundingClientRect().bottom < 52); };
      addEventListener("scroll", () => { if (!navRaf) navRaf = requestAnimationFrame(navCheck); }, { passive: true });
      navCheck();
    }

    const photo = $(".hero-photo", el);
    const go = () => (reduced() ? calm() : play());
    let started = false;
    const start = () => { if (!started) { started = true; requestAnimationFrame(() => requestAnimationFrame(go)); } };
    if (photo.complete) start(); else { photo.addEventListener("load", start, { once: true }); photo.addEventListener("error", start, { once: true }); setTimeout(start, 900); }

    function letters(at, step) {
      chars.forEach((c, i) => setTimeout(() => c.classList.add("in"), (at + i * step) * 1000));
    }
    function stagesIn(at, gap, list) { (list || stages).forEach((s, i) => setTimeout(() => s.classList.add("in"), (at + i * gap) * 1000)); }
    // reading order: what sits above the headline comes in with it, the rest after it
    const kicker = $(".kicker.stage", el), after = stages.filter((s) => s !== kicker);
    function settle(after) { setTimeout(() => { el.classList.add("settled"); if (av) av.classList.add("alive"); }, after * 1000); }

    // reduced motion: the same things appear, as short cross-fades
    function calm() {
      el.classList.add("on");
      if (av) { av.style.transition = "opacity .4s ease"; av.style.opacity = "1"; }
      if (halo) { halo.style.transition = "opacity .4s ease"; halo.style.opacity = ".9"; }
      chars.forEach((c) => c.classList.add("in"));
      stagesIn(0.1, 0.05);
      settle(0.6);
    }

    function play() {
      el.classList.add("on");
      if (kicker) stagesIn(0.36, 0, [kicker]);
      letters(0.5, 0.032);
      stagesIn(0.95 + chars.length * 0.012, 0.12, after);
      settle(2.6);
      if (!av) return;

      // motes of light, gathering (a canvas only for these two seconds)
      const cv = doc.createElement("canvas");
      cv.className = "motes"; cv.setAttribute("aria-hidden", "true");
      slot.insertBefore(cv, slot.firstChild);
      const S = 440, dpr = Math.min(2, devicePixelRatio || 1);
      cv.width = cv.height = Math.round(S * dpr);
      const c = cv.getContext("2d");
      c.scale(dpr, dpr);
      const cx = S / 2, cy = S / 2 + 6;
      const COLS = [[150, 205, 255], [123, 224, 163], [255, 255, 255], [90, 169, 245]];
      const sprites = COLS.map((col) => {
        const sp = doc.createElement("canvas"); sp.width = sp.height = 32;
        const g = sp.getContext("2d"), gr = g.createRadialGradient(16, 16, 0, 16, 16, 16);
        gr.addColorStop(0, "rgba(255,255,255,1)"); gr.addColorStop(0.25, `rgba(${col},1)`); gr.addColorStop(0.6, `rgba(${col},.3)`); gr.addColorStop(1, `rgba(${col},0)`);
        g.fillStyle = gr; g.fillRect(0, 0, 32, 32); return sp;
      });
      let seed = 7;
      const rnd = () => ((seed = (seed * 1664525 + 1013904223) >>> 0) / 4294967296);
      const motes = Array.from({ length: 54 }, () => ({ a: rnd() * Math.PI * 2, r: 80 + rnd() * 140, d: rnd() * 0.3, D: 0.55 + rnd() * 0.3, s: 5 + rnd() * 9, k: (rnd() * 4) | 0, sp: (rnd() - 0.5) * 2.2 }));

      // Pip: a squashy pop out of the light, then the sprout unfurls
      parts.all.style.opacity = "0";
      av.style.opacity = "1";
      // (a pop with a little give: Pip springs up out of the seed, the one place we let it bounce)
      const body = springOn(0.42, 0.62), sprout = springOn(0.38, 0.6);
      const POP = 0.86, LEAF = 1.14, END = 2.2;
      let t0 = 0, last = 0;
      function frame(now) {
        if (!t0) { t0 = now; last = now; }
        const t = (now - t0) / 1000, dt = Math.min(0.05, (now - last) / 1000);
        last = now;
        // the springs share this clock
        if (t >= POP) body.target = 1;
        if (t >= LEAF) sprout.target = 1;
        stepSpring(body, dt); stepSpring(sprout, dt);
        const kb = Math.max(0, body.x), ks = Math.max(0, sprout.x);
        if (t >= POP) {
          parts.all.style.opacity = "1";
          parts.body.style.transform = `scale(${(kb * (1 + (1 - Math.min(1, kb)) * 0.22)).toFixed(4)}, ${kb.toFixed(4)})`;
          parts.sprout.style.transform = `scale(${ks.toFixed(4)}) rotate(${((1 - Math.min(1, ks)) * -26).toFixed(2)}deg)`;
          const b = (1 - seg(t, POP, POP + 0.35)) * 8;
          av.style.filter = b > 0.1 ? `blur(${b.toFixed(2)}px) brightness(${(1 + b * 0.08).toFixed(3)})` : "";
        }
        if (halo) halo.style.opacity = (0.9 * seg(t, POP - 0.2, POP + 0.6)).toFixed(3);

        c.clearRect(0, 0, S, S);
        c.globalCompositeOperation = "lighter";
        for (const m of motes) {
          const q = seg(t, m.d, m.d + m.D);
          if (q <= 0 || q >= 1) continue;
          const e = easeOut(q), r = m.r * (1 - e), a = m.a + (1 - e) * m.sp;
          const x = cx + Math.cos(a) * r, y = cy + Math.sin(a) * r * 0.82;
          c.globalAlpha = Math.pow(Math.sin(q * Math.PI), 0.7) * 0.95;
          const s = m.s * (0.6 + 0.4 * (1 - e));
          c.drawImage(sprites[m.k], x - s, y - s, s * 2, s * 2);
        }
        // the gathered light: swells, flashes as Pip appears, then softens into the halo
        const g = seg(t, 0.4, POP) * (1 - seg(t, POP, POP + 0.9));
        if (g > 0.001) {
          const R = 26 + 70 * seg(t, 0.4, POP + 0.3);
          const gr = c.createRadialGradient(cx, cy, 0, cx, cy, R);
          gr.addColorStop(0, `rgba(235,246,255,${0.95 * g})`); gr.addColorStop(0.35, `rgba(150,205,255,${0.55 * g})`); gr.addColorStop(1, "rgba(150,205,255,0)");
          c.globalAlpha = 1; c.fillStyle = gr; c.fillRect(cx - R, cy - R, R * 2, R * 2);
        }
        // a soft ring where Pip lands
        c.globalCompositeOperation = "source-over";
        const q = seg(t, POP, POP + 0.8);
        if (q > 0 && q < 1) {
          c.globalAlpha = 0.5 * (1 - q); c.strokeStyle = "rgb(150,215,255)"; c.lineWidth = 1.4;
          c.beginPath(); c.ellipse(cx, cy + 58, 30 + 120 * easeOut(q), 6 + 22 * easeOut(q), 0, 0, Math.PI * 2); c.stroke();
        }
        if (t < END || Math.abs(body.x - 1) > 0.001 || Math.abs(sprout.x - 1) > 0.001) requestAnimationFrame(frame);
        else {
          cv.remove();
          av.style.filter = "";
          parts.body.style.transform = ""; parts.sprout.style.transform = "";
        }
      }
      requestAnimationFrame(frame);
    }
    // springs stepped by the hero's own frame clock (same maths as LumenSite.spring)
    function springOn(response, damping) { const w = (2 * Math.PI) / response; return { x: 0, v: 0, target: 0, k: w * w, c: 2 * damping * w }; }
    function stepSpring(s, dt) {
      const n = Math.max(1, Math.ceil(dt * 240)), h = dt / n;
      for (let i = 0; i < n; i++) { s.v += (-s.k * (s.x - s.target) - s.c * s.v) * h; s.x += s.v * h; }
    }
  }

  /* ================================================================ product reveal
     CSS scroll-driven animation where the browser has it; otherwise this. */
  function reveal() {
    const dev = $(".reveal-device");
    if (!dev || reduced()) return;
    if (window.CSS && CSS.supports && CSS.supports("animation-timeline: view()")) return;
    let raf = 0, on = false;
    const draw = () => {
      raf = 0;
      const r = dev.getBoundingClientRect(), vh = innerHeight;
      // 0 as its top enters the viewport, 1 once it's ~42% of the way through
      const p = clamp((vh - r.top) / (vh * 0.42 + r.height * 0.42), 0, 1);
      const e = 1 - p;
      dev.style.transform = e > 0.001 ? `translateY(${(60 * e).toFixed(1)}px) rotateX(${(30 * e).toFixed(2)}deg) scale(${(0.86 + 0.14 * p).toFixed(4)})` : "none";
      dev.style.opacity = (0.55 + 0.45 * p).toFixed(3);
    };
    const onScroll = () => { if (on && !raf) raf = requestAnimationFrame(draw); };
    if ("IntersectionObserver" in window) new IntersectionObserver(([en]) => { on = en.isIntersecting; if (on) { dev.style.willChange = "transform"; onScroll(); } else dev.style.willChange = ""; }, { rootMargin: "100px 0px" }).observe(dev);
    else on = true;
    addEventListener("scroll", onScroll, { passive: true });
    addEventListener("resize", onScroll, { passive: true });
    draw();
  }

  /* ================================================================ the sticky story */
  function story() {
    const frame = $(".story-frame");
    if (!frame) return;
    const layers = $$(".layer", frame), steps = $$(".story-steps .step");
    const scr = $(".screen", frame);
    const setH = () => frame.style.setProperty("--fh", scr.offsetHeight + "px");
    setH(); addEventListener("resize", setH, { passive: true });
    let cur = -1;
    function show(i) {
      if (i === cur) return;
      cur = i;
      steps.forEach((s, j) => s.classList.toggle("on", j === i));
      layers.forEach((l, j) => {
        const on = j === i;
        l.classList.toggle("on", on);
        l.setAttribute("aria-hidden", String(!on));
        const v = $("video", l);
        if (v) { v.dataset.active = on ? "1" : "0"; L.update(v); }
      });
    }
    show(0);
    // the step nearest the middle of the screen is the one shown (above the first: the first)
    let raf = 0, near = true;
    const pickStep = () => {
      raf = 0;
      const mid = innerHeight / 2;
      let best = 0, bestD = Infinity;
      steps.forEach((s, i) => {
        const r = s.getBoundingClientRect();
        const d = mid < r.top ? r.top - mid : mid > r.bottom ? mid - r.bottom : 0;
        if (d < bestD) { bestD = d; best = i; }
      });
      show(best);
    };
    const onScroll = () => { if (near && !raf) raf = requestAnimationFrame(pickStep); };
    if ("IntersectionObserver" in window) new IntersectionObserver(([en]) => { near = en.isIntersecting; if (near) onScroll(); }, { rootMargin: "200px 0px" }).observe($(".story"));
    addEventListener("scroll", onScroll, { passive: true });
    addEventListener("resize", onScroll, { passive: true });
    pickStep();
  }

  /* ================================================================ make it yours: the carousel
     1:1 with your finger (from where you grabbed it), momentum projected to
     the nearest slide, a critically damped settle (a touch of bounce only
     after a flick), soft edges, and you can catch it mid-flight. */
  function carousel() {
    const view = $(".car-view");
    if (!view) return;
    const track = $(".car-track", view), slides = $$(".slide", track);
    const dots = $$(".dots button"), prev = $(".car-prev"), next = $(".car-next"), live = $(".car-live");
    let snaps = [], minX = 0, maxX = 0, index = 0, x = 0, width = 0;
    const sp = L.spring({ value: 0, response: 0.42, damping: 1, eps: 0.05, onUpdate: (v) => { x = v; paint(); }, onRest: () => { track.style.willChange = ""; } });

    function measure() {
      width = view.clientWidth;
      snaps = slides.map((s) => -(s.offsetLeft - (width - s.offsetWidth) / 2));
      maxX = snaps[0]; minX = snaps[snaps.length - 1];
    }
    function paint() {
      track.style.transform = `translate3d(${x.toFixed(2)}px,0,0)`;
      // slides away from the centre recede a little
      const sw = slides[0].offsetWidth || 1;
      slides.forEach((s, i) => {
        const d = Math.min(1, Math.abs(x - snaps[i]) / (sw * 1.05));
        s.style.transform = reduced() ? "" : `scale(${(1 - 0.06 * d).toFixed(4)})`;
        s.style.opacity = (1 - 0.45 * d).toFixed(3);
      });
    }
    function setIndex(i, announce) {
      index = i;
      slides.forEach((s, j) => {
        const on = j === i;
        s.classList.toggle("on", on); s.setAttribute("aria-hidden", String(!on));
        const v = $("video", s);
        if (v) {
          v.dataset.active = on ? "1" : "0";
          // with reduced motion nothing plays by itself; the current slide can be started by hand.
          // Hidden slides keep no controls, so nothing focusable sits inside aria-hidden.
          v.controls = reduced() && on;
          L.update(v);
        }
      });
      dots.forEach((d, j) => d.setAttribute("aria-current", String(j === i)));
      if (prev) prev.disabled = i === 0;
      if (next) next.disabled = i === slides.length - 1;
      if (announce && live) live.textContent = `${$("figcaption b", slides[i]).textContent}, ${i + 1} of ${slides.length}`;
    }
    // reduced motion: the track fades out, moves, and fades back in (no sliding)
    let fadeT = 0;
    function fadeTo(pos) {
      clearTimeout(fadeT);
      sp.stop();
      if (Math.abs(x - pos) < 1) { sp.jump(pos); track.style.opacity = ""; track.style.willChange = ""; return; }
      track.style.willChange = "opacity";
      track.style.transition = "opacity .12s ease";
      track.style.opacity = "0";
      fadeT = setTimeout(() => {
        sp.jump(pos);
        track.style.transition = "opacity .18s ease";
        track.style.opacity = "1";
        fadeT = setTimeout(() => { track.style.transition = ""; track.style.opacity = ""; track.style.willChange = ""; }, 200);
      }, 120);
    }
    const nearest = (pos) => { let b = 0; snaps.forEach((s, i) => { if (Math.abs(s - pos) < Math.abs(snaps[b] - pos)) b = i; }); return b; };
    function goTo(i, velocity, bouncy) {
      i = clamp(i, 0, slides.length - 1);
      setIndex(i, true);
      track.style.willChange = "transform";
      if (reduced()) { fadeTo(snaps[i]); return; }
      sp.to(snaps[i], { velocity: velocity == null ? sp.v : velocity, response: 0.42, damping: bouncy ? 0.86 : 1 });
    }

    // ---- dragging
    let drag = null, lastV = 0;
    view.addEventListener("pointerdown", (e) => {
      if (e.button !== 0 || e.target.closest("button, a")) return;
      const caught = sp.moving();
      sp.stop();   // catch it where it is, mid-flight
      if (fadeT) { clearTimeout(fadeT); fadeT = 0; track.style.transition = ""; track.style.opacity = ""; }
      drag = { id: e.pointerId, grab: e.clientX - logical(x), startX: e.clientX, startY: e.clientY, moved: false, caught, hist: [{ t: e.timeStamp, x: e.clientX }] };
      track.style.willChange = "transform";
    });
    // the position your finger would be holding, without the edge resistance
    function logical(pos) {
      if (pos > maxX) return maxX + unband(pos - maxX);
      if (pos < minX) return minX - unband(minX - pos);
      return pos;
    }
    function unband(y) { const c = 0.55, d = width; return (y * d) / (c * d - c * y > 1 ? c * d - c * y : 1); }   // inverse of rubberband
    function band(raw) {
      if (raw > maxX) return maxX + L.rubberband(raw - maxX, width);
      if (raw < minX) return minX - L.rubberband(minX - raw, width);
      return raw;
    }
    view.addEventListener("pointermove", (e) => {
      if (!drag || e.pointerId !== drag.id) return;
      const dx = e.clientX - drag.startX, dy = e.clientY - drag.startY;
      if (!drag.moved) {
        if (Math.abs(dx) < 6 && Math.abs(dy) < 6) return;
        if (Math.abs(dy) > Math.abs(dx)) { const c = drag.caught; drag = null; if (c) { sp.x = x; goTo(nearest(x), 0); } return; }   // that was a scroll
        drag.moved = true;
        try { view.setPointerCapture(e.pointerId); } catch (err) {}
        view.classList.add("dragging");
      }
      x = band(e.clientX - drag.grab);
      paint();
      drag.hist.push({ t: e.timeStamp, x: e.clientX });
      if (drag.hist.length > 6) drag.hist.shift();
      const ni = nearest(x); if (ni !== index) setIndex(ni);
      e.preventDefault();
    });
    function release(e) {
      if (!drag || e.pointerId !== drag.id) return;
      const d = drag; drag = null;
      view.classList.remove("dragging");
      if (!d.moved) { if (d.caught) { sp.x = x; sp.v = 0; goTo(nearest(x), 0); } else track.style.willChange = ""; return; }   // caught mid-flight and let go: settle
      // velocity over the last ~100 ms of the gesture
      const h = d.hist, lastP = h[h.length - 1];
      let first = h[0];
      for (const p of h) if (lastP.t - p.t <= 100) { first = p; break; }
      const dt = (lastP.t - first.t) / 1000;
      let v = dt > 0.004 && e.type !== "pointercancel" ? (lastP.x - first.x) / dt : 0;
      if (e.timeStamp - lastP.t > 80) v = 0;   // you stopped before letting go
      v = clamp(v, -6000, 6000);
      lastV = v;
      const target = nearest(clamp(x + L.project(v), minX, maxX));
      sp.x = x; sp.v = v;
      goTo(target, v, Math.abs(v) > 600);
      view._dragged = true; setTimeout(() => (view._dragged = false), 0);
    }
    view.addEventListener("pointerup", release);
    view.addEventListener("pointercancel", release);
    view.addEventListener("click", (e) => { if (view._dragged) { e.preventDefault(); e.stopPropagation(); } }, true);
    view.addEventListener("dragstart", (e) => e.preventDefault());

    // ---- trackpads: a sideways swipe moves it directly, then it settles
    let wheelT = 0;
    view.addEventListener("wheel", (e) => {
      if (Math.abs(e.deltaX) <= Math.abs(e.deltaY)) return;
      e.preventDefault();
      sp.stop();
      x = band(logical(x) - e.deltaX);
      paint();
      const ni = nearest(x); if (ni !== index) setIndex(ni);
      clearTimeout(wheelT);
      wheelT = setTimeout(() => { sp.x = x; sp.v = 0; goTo(nearest(x), 0); }, 140);
    }, { passive: false });

    // ---- keys and buttons
    view.addEventListener("keydown", (e) => {
      if (e.key === "ArrowRight") { e.preventDefault(); sp.x = x; goTo(index + 1); }
      else if (e.key === "ArrowLeft") { e.preventDefault(); sp.x = x; goTo(index - 1); }
      else if (e.key === "Home") { e.preventDefault(); sp.x = x; goTo(0); }
      else if (e.key === "End") { e.preventDefault(); sp.x = x; goTo(slides.length - 1); }
    });
    if (prev) prev.addEventListener("click", () => { sp.x = x; goTo(index - 1); });
    if (next) next.addEventListener("click", () => { sp.x = x; goTo(index + 1); });
    dots.forEach((d, i) => d.addEventListener("click", () => { sp.x = x; goTo(i); }));

    let rt = 0;
    addEventListener("resize", () => { cancelAnimationFrame(rt); rt = requestAnimationFrame(() => { measure(); sp.jump(snaps[index]); }); }, { passive: true });
    measure(); setIndex(0); sp.jump(snaps[0]);
    view._debug = () => ({ x, index, snaps: snaps.slice(), moving: sp.moving(), lastV });
  }

  /* ================================================================ meet your assistant (its eleven looks) */
  const BUDDIES = {
    pip: ["Pip", "The original sprout.", "grows a vine"],
    drift: ["Drift", "A glowing jellyfish.", "swims across the deep sea"],
    lotus: ["Lotus", "A flower that breathes open as it talks.", "blooms a row of lily pads"],
    ember: ["Ember", "Fireflies that wander, and gather when it talks.", "fills a jar with light under a night sky"],
    dew: ["Dew", "A water drop that wobbles, bends light and ripples.", "fills a glass drop by drop"],
    orb: ["Nova", "Colour currents inside a glass sphere.", "charges a ring of light"],
    pulse: ["Echo", "Voice waves that swell when it speaks.", "draws its voice across the card"],
    nebula: ["Atlas", "A turning constellation globe with two orbital rings.", "maps a ring of stars"],
    mercury: ["Mercury", "A liquid-chrome blob.", "pours into a glass tube"],
    aura: ["Aura", "A ring of shifting light.", "tunes in its light bars"],
    flux: ["Flux", "A knot of light turning in space.", "weaves an infinity loop"],
  };
  function buddies() {
    const grid = $(".buddy-grid"), stage = $(".buddy-stage");
    if (!grid || !stage) return;
    const A = window.LumenAvatars;
    const ids = A ? A.list.map((b) => b.id) : Object.keys(BUDDIES);
    grid.innerHTML = ids.map((id) => {
      const b = BUDDIES[id] || [id, "", ""];
      const pic = A ? A.wrap(id, 48, "still") : "";
      const short = (A && (A.list.find((x) => x.id === id) || {}).blurb) || b[1];
      return `<button type="button" class="buddy" data-id="${id}" aria-pressed="false"><span class="well">${pic}</span><span class="txt"><b>${b[0]}</b><span>${short}</span></span></button>`;
    }).join("");
    const big = $(".big", stage), name = $("h3", stage), blurb = $(".blurb", stage), loads = $(".loads", stage);
    let cur = null, talkT = 0;
    function pick(id, first) {
      if (id === cur) return;
      cur = id;
      const b = BUDDIES[id];
      $$(".buddy", grid).forEach((el) => el.setAttribute("aria-pressed", String(el.dataset.id === id)));
      name.textContent = b[0];
      blurb.textContent = b[1];
      loads.textContent = `While Anki loads, ${b[0]} ${b[2]}.`;
      if (!A) return;
      const old = $(".lumen-av", big);
      big.insertAdjacentHTML("beforeend", A.wrap(id, 200, first ? "alive" : "alive entering"));
      const nu = big.lastElementChild;
      if (old) { old.classList.add("leaving"); setTimeout(() => old.remove(), 450); }
      if (!first) requestAnimationFrame(() => requestAnimationFrame(() => nu.classList.remove("entering")));
      // a little hello: it "talks" for a moment
      clearTimeout(talkT);
      if (!first && !reduced()) { nu.classList.add("talking"); talkT = setTimeout(() => nu.classList.remove("talking"), 1400); }
    }
    grid.addEventListener("click", (e) => {
      const b = e.target.closest(".buddy");
      if (!b) return;
      pick(b.dataset.id);
      // the answer to a tap should be where you can see it (the stage is sticky on
      // narrow screens; this catches anything else, like a very short window)
      const r = stage.getBoundingClientRect(), top = 52;
      if (r.top < top - 4 || r.bottom > innerHeight + 4) {
        scrollBy({ top: r.top < top ? r.top - top - 12 : Math.min(r.bottom - innerHeight + 12, r.top - top - 12), behavior: reduced() ? "auto" : "smooth" });
      }
    });
    pick("pip", true);
    // the big one only moves while you can see it
    if ("IntersectionObserver" in window) new IntersectionObserver(([en]) => { const a = $(".lumen-av:not(.leaving)", big); if (a) a.classList.toggle("still", !en.isIntersecting); }).observe(stage);
  }

  /* ================================================================ the charity total */
  function stats() {
    const box = $("#total");
    if (!box) return;
    L.config.then(async (cfg) => {
      if (!cfg.stats || cfg.demo) return;
      const r = await L.api("/api/stats", { timeout: 6000 });
      const n = r.data && Number(r.data.donations), d = r.data && Number(r.data.dollars);
      if (!r.ok || !isFinite(n) || !isFinite(d) || n < 1) return;
      const nEl = $(".n", box), dEl = $(".d", box), who = $(".who", box);
      who.textContent = n === 1 ? "student has" : "students have";
      box.hidden = false;
      const fmt = (v) => L.money(Math.round(v), cfg.currency);
      const count = () => {
        if (reduced()) { nEl.textContent = n.toLocaleString("en-US"); dEl.textContent = fmt(d); return; }
        const t0 = performance.now();
        const step = (now) => {
          const q = easeOut(clamp((now - t0) / 1400, 0, 1));
          nEl.textContent = Math.round(n * q).toLocaleString("en-US");
          dEl.textContent = fmt(d * q);
          if (q < 1) requestAnimationFrame(step);
        };
        requestAnimationFrame(step);
      };
      if ("IntersectionObserver" in window) {
        const io = new IntersectionObserver(([en]) => { if (en.isIntersecting) { io.disconnect(); count(); } });
        io.observe(box);
      } else count();
    });
  }

  function ready(fn) { if (doc.readyState !== "loading") fn(); else doc.addEventListener("DOMContentLoaded", fn); }
  ready(() => { hero(); reveal(); story(); carousel(); buddies(); stats(); });
})();
