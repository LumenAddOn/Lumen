/* Your assistant shows you around (coach.py): a spotlight glides over the real home screen while your
   assistant sits beside a small glass card and explains each part. lumenCoach(data) starts it; the welcome
   tour hands over with skipIntro (no hello card) and docked (your assistant is still in the tour's seat). */
(function () {
  if (window.lumenCoach) return;
  const reduce = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  const ms = (x) => (window.lumenMs ? lumenMs(x) : x);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const send = (c) => (typeof pycmd === "function" ? pycmd(c) : null);
  const num = (v) => typeof v === "number" && isFinite(v);

  window.lumenCoach = function (d) {
    if (document.getElementById("cc-root") || document.getElementById("ob-root")) return;
    d = d || {};
    const N = esc(d.name || "Pip"), K = d.mac ? "⌘K" : "Ctrl+K", Z = d.mac ? "⌘Z" : "Ctrl+Z";
    const M = window.lumenMascot && lumenMascot.visible() ? lumenMascot : null;
    const buddyRect = () => (M ? M.rect() : null);
    const keycap = (k) => `<kbd class="cc-kbd">${esc(k)}</kbd>`;
    // The top bar is its own page: coach.py measures its buttons there (lumenCoachBar). Each is a centre x in this
    // page, "more" when it's tucked into More, or null when it isn't showing. Until they arrive: a good guess.
    let bar = { measured: false };
    const MORE = "the More (⋯) menu at the top";
    const inMore = (k) => bar[k] === "more";
    const where = (k, at) => (inMore(k) ? `in ${MORE}` : at);
    function remoteFocus() {
      const soft = d.pic ? ", and softens the picture behind your decks and cards." : ".";
      const r = "lets you review from your phone, a game controller or a Bluetooth remote";
      const f = "keeps me quiet and skips the games when you finish a deck" + soft;
      if (inMore("remote") && inMore("focus")) return `<b>Remote</b> and <b>Focus</b> are in ${MORE}. Remote ${r}. Focus ${f}`;
      const rx = bar.remote, rAt = inMore("remote") ? `in ${MORE}` : !num(rx) || rx < innerWidth / 2 ? "top left" : "in the top bar";
      return `<b>Remote</b>, ${rAt}, ${r}. <b>Focus</b>, ${inMore("focus") ? `in ${MORE}` : "next to it"}, ${f}`;
    }
    // the deck row's own icons (decknav.js), at the text's size
    const icon = (label, path) => `<svg class="cc-ic" role="img" aria-label="${label}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linejoin="round" stroke-linecap="round">${path}</svg>`;
    const STAR = icon("star", '<path d="M12 3.2l2.6 5.5 6 .8-4.4 4.2 1.1 6-5.3-2.9-5.3 2.9 1.1-6L3.4 9.5l6-.8z"/>');
    const PAUSE = icon("pause", '<circle cx="12" cy="12" r="8.6"/><path d="M10 8.8v6.4M14 8.8v6.4" stroke-width="2.1"/>');
    const asks = d.brain ? `Every change asks first, and ${Z} undoes it.`
      : `These work even without AI; connect AI in Profile for anything else. Every change asks first, and ${Z} undoes it.`;
    // each step: what it lights (an element, your assistant, a top bar button, or nothing) and what your assistant says
    const STEPS = [
      ...(d.skipIntro ? [] : [{ mood: "wave", t: `Hi, I'm ${N}!`, start: true,
        b: () => `I'm your study assistant. Want a quick look around? About a minute.` }]),
      { at: buddyRect, mood: "think", t: `Ask me, or press ${keycap(K)}`, buddy: true,
        b: () => `Double-click me and ask in plain English, or press ${keycap(K)} anywhere: decks, tags, cards and actions appear as you type.`
          + `<div class="cc-ex"><span>“unsuspend UWorld 957 1043”</span><span>“make a filtered deck of my leeches”</span></div><small>${asks}</small>` },
      { top: "explain", mood: "think", t: "Answers without leaving Anki",
        b: () => `<b>Explain</b>, ${where("explain", "up in the top bar")}, opens Google, ChatGPT, Claude or OpenEvidence beside your cards with your own account. No API key. While you review it asks about the card for you; select words and right-click to explain just those.` },
      { top: "left", mood: "happy", t: "Remote and Focus", b: remoteFocus },
      // (the first deck's own star and pause show while this card is up: the ones it talks about)
      { at: () => document.querySelector(".h-decks"), mood: "happy", t: "Your decks", tools: true,
        b: () => `Click a deck to open it, or drag it into a folder. Point at a deck for ${STAR} to pin it on top and ${PAUSE} to suspend the whole deck.` },
      { at: () => document.getElementById("h-games"), mood: "happy", t: "Games and Party mode",
        b: () => `Play a quick study game any time. Or <b>Start a party</b>: classmates on the same Wi-Fi join from their phones, no app, for a quiz from your deck, a Clozle or Match race, an arcade battle or a Snake arena.` },
      { at: () => document.getElementById("h-postpone"), mood: "wave", t: "Schedule when life gets busy",
        b: () => `Going away? <b>Postpone</b> pushes reviews back, or tell me “I'm away for a week”. Behind? <b>Catch up</b> spreads what's overdue over a few days.`
          + (d.cram ? ` Exam coming? <b>Cram</b> picks the cards you're most likely to forget by exam day.` : "") },
      { top: "avatar", mood: "happy", t: "Everything else is behind your picture", end: true,
        b: () => (inMore("avatar") ? `Your picture is in ${MORE}. ` : "")
          + `<b>Profile</b> (my AI, Explain sites, Connect AI apps), <b>Customize</b> (themes, remotes, the home screen) and <b>Insights</b>. Double-click me or press ${keycap(K)} any time.` },
    ];

    const root = document.createElement("div");
    root.id = "cc-root";
    root.innerHTML = `<div class="cc-spot" aria-hidden="true"></div>
      <div class="cc-card" role="dialog" aria-modal="true" aria-labelledby="cc-t" aria-describedby="cc-b">
        <div class="cc-seat" aria-hidden="true"></div>
        <div class="cc-txt"><h2 id="cc-t"></h2><div id="cc-b" class="cc-b"></div></div>
        <div class="cc-foot"><div class="cc-dots" aria-hidden="true">${STEPS.map(() => "<i></i>").join("")}</div><span class="sp"></span>
          <button class="cc-skip" type="button">Skip</button><button class="cc-back" type="button">Back</button><button class="cc-next pri" type="button">Next</button></div>
        <i class="cc-arrow" aria-hidden="true"></i>
        <div class="cc-said" role="status" aria-live="polite"></div>
      </div>`;
    document.body.appendChild(root);
    const spot = root.querySelector(".cc-spot"), card = root.querySelector(".cc-card"), seat = root.querySelector(".cc-seat");
    const tEl = root.querySelector("#cc-t"), bEl = root.querySelector("#cc-b"), next = root.querySelector(".cc-next"), back = root.querySelector(".cc-back");
    const skip = root.querySelector(".cc-skip"), arrow = root.querySelector(".cc-arrow");
    const said = root.querySelector(".cc-said");   // (a screen reader hears each new card)
    // a card's words as a screen reader should hear them (the icons by name, the examples apart)
    const spoken = (el) => {
      const c = el.cloneNode(true);
      c.querySelectorAll("svg[aria-label]").forEach((x) => x.replaceWith(x.getAttribute("aria-label")));
      c.querySelectorAll(".cc-ex span, small").forEach((x) => x.before(" "));
      return c.textContent.replace(/\s+/g, " ").trim();
    };
    // docked: your assistant sits in this card's seat; borrowed: it's still in the welcome tour's seat (hand-off)
    let i = 0, docked = false, borrowed = !!(d.docked && M), cur = null, stopFollow = null;
    const seatRect = () => seat.getBoundingClientRect();

    // where a top bar step points: the measured button (or More, when it's tucked in there), else centred
    const GUESS = { explain: () => innerWidth - 150, avatar: () => innerWidth - 40, left: () => 110 };
    function topX(which) {
      if (!bar.measured) return GUESS[which]();
      let v = bar[which];
      if (which === "left") v = num(bar.remote) && num(bar.focus) ? (bar.remote + bar.focus) / 2 : num(bar.remote) ? bar.remote : bar.focus;
      if (num(v)) return v;
      const folded = which === "left" ? inMore("remote") || inMore("focus") : v === "more";
      return folded && num(bar.more) ? bar.more : null;
    }

    // the spotlight: a rounded hole in a soft scrim. It glides from where it is on screen now (a new step mid-glide
    // bends the motion instead of jumping) and follows a scroll or a resize 1:1.
    function lightRect(r, pad) {
      if (!r) return null;
      const p = pad == null ? 10 : pad;
      return { x: r.left - p, y: r.top - p, w: r.width + 2 * p, h: r.height + 2 * p };
    }
    let glide = null;   // the spotlight's glide now running (its own: the arrival fade is separate)
    const gliding = () => !!glide && glide.playState === "running";
    const GLIDE = { ms: 560, ease: "cubic-bezier(.22,1,.36,1)" };   // critically damped: no overshoot (the page's glide too)
    const same = (a, b) => !!a && !!b && ["x", "y", "w", "h"].every((k) => Math.abs(a[k] - b[k]) < 0.5);
    function moveSpot(r, rest, instant) {
      // nothing lit: the hole closes toward where the light goes (up into the top bar), or the middle
      const to = r || rest || { x: innerWidth / 2, y: innerHeight / 2, w: 0, h: 0 };
      spot.classList.toggle("none", !r);
      if (same(cur, to)) return;
      let from = cur || { x: innerWidth / 2, y: innerHeight / 2, w: 0, h: 0 };
      if (cur && gliding()) {   // the live value, read before the glide is stopped
        const cs = getComputedStyle(spot);
        from = { x: parseFloat(cs.left), y: parseFloat(cs.top), w: parseFloat(cs.width), h: parseFloat(cs.height) };
      }
      if (glide) { glide.cancel(); glide = null; }
      cur = to;
      const px = (s) => ({ left: s.x + "px", top: s.y + "px", width: s.w + "px", height: s.h + "px" });
      Object.assign(spot.style, px(to));
      if (instant || reduce() || !spot.animate) return;
      glide = spot.animate([px(from), px(to)], { duration: ms(GLIDE.ms), easing: GLIDE.ease });
    }
    // the card: beside what's lit (below if there's room, else above), always inside the window
    function placeCard(r, s, instant) {
      const cw = card.offsetWidth, ch = card.offsetHeight, m = 16;
      let x, y, dir = "";
      const tx = s.top ? topX(s.top) : null;
      if (s.top && tx != null) {   // the top bar is above this page: the card sits at the top, pointing up at it
        x = Math.min(innerWidth - cw - m, Math.max(m, tx - cw / 2)); y = m + 6; dir = "up";
        arrow.style.left = Math.max(18, Math.min(cw - 18, tx - x)) + "px";
      } else if (!r) {
        x = (innerWidth - cw) / 2; y = Math.max(m, (innerHeight - ch) / 2 - 20);
      } else {
        x = Math.min(innerWidth - cw - m, Math.max(m, r.x + r.w / 2 - cw / 2));
        if (r.y + r.h + ch + 2 * m < innerHeight) { y = r.y + r.h + m; dir = "up"; }
        else if (r.y - ch - m > m) { y = r.y - ch - m; dir = "down"; }
        else { y = Math.max(m, innerHeight - ch - m); x = r.x + r.w + m + cw < innerWidth ? r.x + r.w + m : Math.max(m, r.x - cw - m); }
        arrow.style.left = Math.max(18, Math.min(cw - 18, r.x + r.w / 2 - x)) + "px";
      }
      card.dataset.dir = dir;
      if (instant) card.style.transition = "none";   // (a scroll or a resize: it stays with what it points at)
      card.style.left = Math.round(x) + "px"; card.style.top = Math.round(y) + "px";
      if (instant) { void card.offsetWidth; card.style.transition = ""; }
      return tx;
    }
    function target(s) {
      if (typeof s.at === "function") {
        const v = s.at();
        if (v && v.getBoundingClientRect) { return v; }
        return v ? { getBoundingClientRect: () => v } : null;
      }
      return null;
    }
    let trackUntil = 0;
    function track() {   // your assistant keeps to its seat while the card glides to its new place
      if (docked && M) M.follow();
      if (performance.now() < trackUntil) requestAnimationFrame(track);
    }
    // A target with no room for the card above, below or beside it (the deck list in a small window, or a long
    // list): only its top part is lit, ending at a row's edge, and the card sits under that instead of over it.
    const GAP = 16;
    const roomFor = (r, cw, ch) => r.y + r.h + ch + 2 * GAP < innerHeight || r.y - ch - GAP > GAP || r.x + r.w + GAP + cw < innerWidth || r.x - cw - GAP >= GAP;
    function fitLight(r, el) {
      const cw = card.offsetWidth, ch = card.offsetHeight;
      if (roomFor(r, cw, ch)) return r;
      const max = innerHeight - ch - 2 * GAP - 1 - r.y;   // (the card below it then just fits)
      let h = max;
      const rows = el.querySelectorAll ? el.querySelectorAll(".dn-row") : [];
      let best = 0;
      for (const row of rows) { const b = row.getBoundingClientRect().bottom + 8 - r.y; if (b <= max && b > best) best = b; }
      if (best > 0) h = best;
      return { x: r.x, y: r.y, w: r.w, h: Math.max(48, h) };
    }
    // Before a card lights its target, the page brings it where the card can sit beside it: one taller than the room
    // the card leaves shows its top (26 px clear); one that fits with the card under it but not where it sits (the
    // overdue banner above the deck list in a small window) goes up just far enough for that; one at an edge comes
    // to the middle (and the next card's target, back at the top, brings the page back), unless the middle leaves the
    // card no room either: then it goes where the card just fits under it. That is also where such a list already
    // is when its card shows again (Back then Next, or a replay on a page left scrolled), so it stays put instead of
    // swinging back down. The scroll is done at once here, so the card and the light are placed where it ends;
    // glidePage then takes the page there from where it was.
    function reveal(el) {
      const r = el.getBoundingClientRect(), cw = card.offsetWidth, ch = card.offsetHeight, room = innerHeight - ch - 3 * GAP;
      const fits = () => roomFor(lightRect(el.getBoundingClientRect()), cw, ch);
      const under = ["end", "scrollMarginBottom", ch + 2 * GAP + 14];   // (lit 10 px round it, 4 to spare)
      let how = null;
      if (r.height + 20 > room) { if (r.top < 26 || r.top > room / 2) how = ["start", "scrollMarginTop", 26]; }
      else if (!fits()) how = under;
      else if (r.top < 60 || r.bottom > innerHeight - 40) how = ["center"];
      if (!how) return [];
      const all = [];
      for (let p = el.parentElement; p; p = p.parentElement) all.push(p);
      if (document.scrollingElement && !all.includes(document.scrollingElement)) all.push(document.scrollingElement);
      const was = all.map((x) => x.scrollTop);
      const bring = (h) => {
        if (h[1]) el.style[h[1]] = h[2] + "px";
        el.scrollIntoView({ block: h[0], behavior: "auto" });
        if (h[1]) el.style[h[1]] = "";
      };
      bring(how);
      if (how[0] === "center" && !fits()) bring(under);   // (measured where it landed: a scroll can stop short at the page's end)
      return all.map((x, k) => ({ x, from: was[k], to: x.scrollTop })).filter((m) => Math.abs(m.to - m.from) >= 0.5);
    }
    // The page glides with the light, on the same curve and clock (a timing-only animation), so both arrive together
    // and a scroll is never a jump under the scrim. A new card stops it where it is and starts from there; a scroll of
    // the student's own (the wheel, a key, the scrollbar) takes over at once. Reduced motion: it's already there.
    let paging = null;
    function glidePage(moves) {
      if (!moves.length || reduce() || typeof KeyframeEffect !== "function") return;
      const clock = new Animation(new KeyframeEffect(null, null, { duration: ms(GLIDE.ms), easing: GLIDE.ease }), document.timeline);
      const put = (k) => moves.forEach((m) => { m.x.scrollTop = m.from + (m.to - m.from) * k; m.at = m.x.scrollTop; });
      let raf = 0;
      const p = paging = { stop() { cancelAnimationFrame(raf); clock.cancel(); if (paging === p) paging = null; } };
      const tick = () => {
        if (paging !== p) return;
        if (moves.some((m) => Math.abs(m.x.scrollTop - m.at) > 1)) { p.stop(); if (root.id) relayout(); return; }
        const k = clock.playState === "finished" ? 1 : clock.effect.getComputedTiming().progress || 0;
        put(k);
        if (k < 1) { raf = requestAnimationFrame(tick); return; }
        p.stop();
        if (root.id) layout(STEPS[i], !gliding());
      };
      put(0);
      clock.play();
      raf = requestAnimationFrame(tick);
    }
    function layout(s, instant) {
      const el = target(s);
      let r = el ? lightRect(el.getBoundingClientRect(), s.buddy ? 6 : 10) : null;
      if (r && !s.buddy) r = fitLight(r, el);
      const tx = placeCard(r, s, instant);
      moveSpot(r, s.top && tx != null ? { x: tx, y: -12, w: 0, h: 0 } : null, instant);
      const going = performance.now() < trackUntil;
      trackUntil = performance.now() + ms(instant ? 60 : 560);
      if (!going) requestAnimationFrame(track);
    }
    // the first deck's tools (its star and pause), shown while the card about them is up
    const tools = (on) => {
      document.querySelectorAll(".cc-tools").forEach((x) => x.classList.remove("cc-tools"));
      const row = on && document.querySelector(".h-decks .dn-row");
      if (row) row.classList.add("cc-tools");
    };
    function show(dir) {
      const s = STEPS[i];
      tEl.innerHTML = s.t; bEl.innerHTML = s.b();
      root.querySelectorAll(".cc-dots i").forEach((x, k) => x.classList.toggle("on", k === i));
      back.hidden = i === 0; skip.hidden = !!s.end;
      // (the last card closes the look around: it doesn't open a deck, so it doesn't say it does)
      next.textContent = s.start ? "Show me" : s.end ? "Done" : "Next";
      skip.textContent = s.start ? "Not now" : "Skip";
      tools(!!s.tools);
      send("lumen:coach:hl:" + (s.top || "none"));
      // a card about the top bar keeps measuring it while it shows: the bar re-fits on its own (a sync, the timer,
      // another add-on's button), and the card follows within a moment
      clearInterval(poll); poll = 0;
      if (s.top) {
        if (bar.measured) send("lumen:coach:bar");
        poll = setInterval(() => send("lumen:coach:bar"), 1200);
      }
      // your assistant: in the card's seat, except when it's the one being shown (then it goes home, lit up)
      if (M) {
        if (s.buddy && (docked || borrowed)) { M.undock(); docked = borrowed = false; }
        else if (!s.buddy && (!docked || borrowed)) { docked = !!M.dock(seatRect); borrowed = false; }
        setTimeout(() => M.react && M.react(s.mood, null, { asked: true }), ms(260));   // (part of the tour on screen: shown even in Focus)
      } else if (!seat.firstChild && window.LumenAvatars) {
        seat.innerHTML = LumenAvatars.wrap((window.LUMEN && LUMEN.assistant && LUMEN.assistant.avatar) || "pip", 48);
      }
      seat.classList.toggle("empty", !!(M && s.buddy));
      card.classList.toggle("no-seat", !!(M && s.buddy));   // (your assistant is what's lit: no blank column for it)
      if (paging) paging.stop();
      const el = target(s), moves = el && el.scrollIntoView && !s.buddy ? reveal(el) : [];
      layout(s);
      glidePage(moves);
      // the spotlight follows your assistant while it flies back to its place (and settles with it)
      if (stopFollow) { stopFollow(); stopFollow = null; }
      if (s.buddy && M && M.onMove) {
        let queued = false;
        stopFollow = M.onMove(() => {
          if (queued) return;
          queued = true;
          requestAnimationFrame(() => { queued = false; if (STEPS[i] === s) layout(s, !gliding()); });
        });
      }
      if (s.buddy) setTimeout(() => { if (STEPS[i] === s) layout(s); }, ms(900));   // (and once more after it lands)
      if (dir) said.textContent = `Card ${i + 1} of ${STEPS.length}: ${spoken(tEl)}. ${spoken(bEl)}`;
      if (!reduce() && dir) {
        // (from 0.6, like the welcome tour's steps: a late first frame never leaves the card blank)
        card.querySelector(".cc-txt").animate([{ opacity: 0.6, transform: `translateX(${dir * 14}px)` }, { opacity: 1, transform: "none" }],
          { duration: ms(320), easing: "cubic-bezier(.2,.8,.2,1)" });
      }
      next.focus({ preventScroll: true });
    }
    function go(delta) {
      if (i + delta >= STEPS.length) return finish(true);
      i = Math.max(0, i + delta); show(delta);
    }
    function finish(all) {
      if (stopFollow) { stopFollow(); stopFollow = null; }
      send("lumen:coach:done");
      tools(false);
      bodyObs.disconnect(); if (barObs) barObs.disconnect();
      document.removeEventListener("keydown", key, true);
      removeEventListener("resize", relayout); removeEventListener("scroll", relayout, true);
      window.lumenCoachBar = null;
      clearInterval(poll); clearTimeout(again);
      if ((docked || borrowed) && M) M.undock();
      if (all && M && M.react) setTimeout(() => M.react("celebrate", null, { asked: true }), ms(300));
      root.removeAttribute("id");
      if (reduce()) return root.remove();
      root.style.pointerEvents = "none";
      card.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateY(8px) scale(.97)" }], { duration: ms(240), easing: "ease-in", fill: "forwards" });
      spot.animate([{ opacity: getComputedStyle(spot).opacity }, { opacity: 0 }], { duration: ms(280), fill: "forwards" }).onfinish = () => root.remove();
      setTimeout(() => root.remove(), ms(280) + 200);
    }
    function key(e) {
      // keys meant for something else on screen (your assistant's chat, the ⌘K bar) aren't the look around's
      const t = e.target;
      if (aside || (t && t !== document.body && t !== document.documentElement && !root.contains(t))) return;
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); finish(false); }
      else if (e.key === "ArrowRight" || (e.key === "Enter" && !(e.target.closest && e.target.closest(".cc-skip, .cc-back")))) { e.preventDefault(); e.stopPropagation(); go(1); }
      else if (e.key === "ArrowLeft" && i > 0) { e.preventDefault(); e.stopPropagation(); go(-1); }
      else if (e.key === "Tab") {   // the keyboard stays in the card (Skip, Back, Next go round)
        const f = [skip, back, next].filter((b) => !b.hidden), at = f.indexOf(document.activeElement);
        if (e.shiftKey ? at <= 0 : at < 0 || at === f.length - 1) { e.preventDefault(); e.stopPropagation(); f[e.shiftKey ? f.length - 1 : 0].focus(); }
      }
    }
    // the top bar's buttons, measured (and again after a resize, once the bar has re-fitted)
    window.lumenCoachBar = (v) => {
      const was = JSON.stringify(bar);
      bar = Object.assign({ measured: true }, v || {});
      const s = STEPS[i];
      if (s.top && JSON.stringify(bar) !== was) { bEl.innerHTML = s.b(); layout(s); }   // (nothing moved: nothing redrawn)
    };
    let raf = 0, again = 0, poll = 0;
    // ⌘K (which card 1 invites) opens its bar over the page: the look around steps aside while it's open (the bar
    // takes your assistant into its own seat, and the keyboard), then comes back on the same card
    let aside = false, barObs = null;
    const barOpen = () => { const b = document.querySelector(".as-root.on"); return !!b && b.style.pointerEvents !== "none"; };   // (closing: clicks already fall through)
    function sideStep() {
      const open = barOpen();
      if (open === aside || !root.id) return;
      aside = open;
      root.classList.toggle("aside", open);
      root.inert = open;   // (out of the keyboard's way and a screen reader's while it's aside)
      const s = STEPS[i];
      if (open) { docked = borrowed = false; return; }   // (the bar has your assistant now: not ours to undock)
      if (M && !s.buddy) docked = !!M.dock(seatRect);   // back into this card's seat (on the card about it, home)
      layout(s);
      // (and the keyboard: again a frame later if the card wasn't focusable yet, reduced motion's 1 ms fade)
      next.focus({ preventScroll: true });
      if (document.activeElement !== next) requestAnimationFrame(() => { if (!aside && root.id) next.focus({ preventScroll: true }); });
    }
    function watchBar() {
      const b = document.querySelector(".as-root");
      if (b && !barObs) { barObs = new MutationObserver(sideStep); barObs.observe(b, { attributes: true, attributeFilter: ["class", "style"] }); }
      sideStep();
    }
    const bodyObs = new MutationObserver(watchBar);   // (the bar is built the first time it opens)
    bodyObs.observe(document.body, { childList: true });
    watchBar();
    const relayout = (e) => {
      if (paging && e && e.type === "scroll") return;   // (the page's own glide: the light is already on its way to where it ends)
      cancelAnimationFrame(raf); raf = requestAnimationFrame(() => layout(STEPS[i], !gliding()));
      if (e && e.type === "resize") { clearTimeout(again); again = setTimeout(() => send("lumen:coach:bar"), 250); }
    };
    addEventListener("resize", relayout); addEventListener("scroll", relayout, true);
    document.addEventListener("keydown", key, true);
    next.onclick = () => go(1);
    back.onclick = () => go(-1);
    skip.onclick = () => finish(false);
    spot.onclick = (e) => e.stopPropagation();
    // the card has moved to its new place: your assistant settles into its seat there (track() follows it on the way,
    // but with few frames a second its last follow can come before the move ends)
    card.addEventListener("transitionend", (e) => { if (e.target === card && docked && M && root.id) M.follow(); });
    send("lumen:coach:bar");
    // arrive: the scrim fades in, the card materialises (scale + blur), your assistant hops into its seat
    if (!reduce()) {
      spot.animate([{ opacity: 0 }, { opacity: 1 }], { duration: ms(320), easing: "ease-out" });
      // (and once the card has arrived, your assistant settles into its seat there: on a busy computer the first frame
      // can come after the seat's own follow has ended, which would leave it where the card started)
      card.animate([{ opacity: 0, transform: "translateY(10px) scale(.95)", filter: "blur(6px)" }, { opacity: 1, transform: "none", filter: "blur(0)" }],
        { duration: ms(460), easing: "cubic-bezier(.2,.9,.25,1)" }).finished.then(() => { if (docked && M && root.id) M.follow(); }, () => {});
    }
    show(0);
  };
})();
