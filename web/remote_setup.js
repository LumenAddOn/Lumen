/* The Physical remote window (remote_window.py): a game controller, a Bluetooth remote's buttons, the mouse wheel.
   lumenRemoteSetup.mount(el, data, {onChange}) fills <div id="rm"></div>; data is remote_input.view().
   It talks to remote_input.py with "lumen:remote:*" messages (pycmd with a reply), and Python calls
   lumenRemoteSetup.heard(...) / .tested(...) / .update(...) back while the sheet listens.
   Controllers are read with web/padread.js, the same reader as the main window's web/remote.js, so a button taught
   here is the button pressed there. The Game controller row says which controller this window can see.
   Every change saves at once. "Set up…" (on the Remote buttons row, or lumenRemoteSetup.guide()) walks through the
   main buttons one at a time: press one for each, or skip it. Sheets grow from the button that opened them and go back into it,
   on a critically damped spring that can be reversed mid-way; with reduced motion they cross-fade. */
(function () {
  if (window.lumenRemoteSetup) return;
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const bold = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>");
  const reduce = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  const cmd = (m, cb) => { if (typeof window.pycmd === "function") window.pycmd(m, cb); else setTimeout(() => cmd(m, cb), 25); };
  const hasPads = !!navigator.getGamepads;

  // a critically damped spring by default (damping 1, response 0.35 s), from wherever it is now
  function spring(s, to, o, paint, done) {
    cancelAnimationFrame(s.raf);
    const resp = (o && o.response) || 0.35, damp = (o && o.damping) || 1;
    const k = Math.pow((2 * Math.PI) / resp, 2), c = (4 * Math.PI * damp) / resp;
    let last = performance.now();
    const step = (now) => {
      const dt = Math.min(0.032, (now - last) / 1000); last = now;
      s.v += (-k * (s.x - to) - c * s.v) * dt; s.x += s.v * dt;
      if (Math.abs(s.x - to) < 0.001 && Math.abs(s.v) < 0.02) { s.x = to; s.v = 0; paint(s.x); if (done) done(); return; }
      paint(s.x); s.raf = requestAnimationFrame(step);
    };
    s.raf = requestAnimationFrame(step);
  }

  const SW = (id, on, label, note, dis) => `<div class="row"><label for="${id}">${label}${note ? `<small>${note}</small>` : ""}</label>` +
    `<label class="switch"><input id="${id}" type="checkbox" ${on ? "checked" : ""} ${dis ? "disabled" : ""}><span></span></label></div>`;

  let el = null, d = null, opts = {}, sheet = null, testing = null, moreOpen = false, wantGuide = false, gTimer = 0;
  const $ = (s) => el.querySelector(s);
  const label = (a) => { const r = (d.actions || []).find((x) => x[0] === a); return r ? r[1] : a; };

  function set(upd) {
    Object.assign(d, upd);
    cmd("lumen:remote:set:" + JSON.stringify(upd), (v) => { if (v) apply(v); });
    paint();
  }
  function saveBindings(bindings, extra) {
    d.bindings = bindings;
    cmd("lumen:remote:bindings:" + JSON.stringify(Object.assign({ bindings }, extra || {})), (v) => { if (v) apply(v); });
    paint();
  }
  function apply(v) { d = v; paint(); if (opts.onChange) opts.onChange(v); }

  /* ---------------- the section ----------------
     Two kinds of remote, one row each: a game controller (a switch: it works as it is) and a Bluetooth remote
     (Set up…: press each button once). Above them the one switch for all of it; below, the buttons you set. */
  // by where they sit (a Nintendo-style pad, like most 8BitDo, has B at the bottom and A on the right)
  const PAD_SHORT = ["bottom button", "right button", "left button", "top button", "left bumper", "right bumper", "left trigger", "right trigger",
    "Select", "Start", "left stick press", "right stick press", "D-pad up", "D-pad down", "D-pad left", "D-pad right", "Home"];
  const MAIN = ["next", "good", "again", "hard", "easy", "undo"];
  const keyRows = () => (d.bindings || []).map((b, i) => [b, i]).filter(([b]) => b.input.kind !== "pad");
  const padOn = () => !!(d.enabled && d.gamepad && !d.contanki);

  function render() {
    el.innerHTML = `
      <div class="rm">
        <div class="group"><div class="row"><label for="rm-on">Remote buttons<small id="rm-on-n"></small></label>
          <label class="switch"><input id="rm-on" type="checkbox"><span></span></label></div></div>
        <div class="group rm-two">
          <div class="row" id="rm-pad"><label for="rm-padsw">Game controller<small id="rm-pad-n"></small></label>
            <label class="switch"><input id="rm-padsw" type="checkbox"><span></span></label></div>
          <div class="row"><label>Bluetooth remote<small>Some come set to Anki's keys (Space, 1 to 4) and work as they are. If yours doesn't, press each of its buttons once.</small></label>
            <button type="button" class="pill" id="rm-setup">Set up…</button></div>
        </div>
        <div class="rm-x" id="rm-x">
          <div id="rm-keys"><div class="group-h sub">Your buttons</div><div class="group rm-list" id="rm-list" role="list"></div></div>
          <div class="rm-acts">
            <button type="button" class="pill" id="rm-test">Test buttons</button>
            <button type="button" class="link" id="rm-add">Add a button…</button>
          </div>
          <div class="rm-test" id="rm-test-b" hidden aria-live="polite"></div>
        </div>
        <button type="button" class="rm-more-h" id="rm-more" aria-expanded="false" aria-controls="rm-more-b"><span>More</span><i aria-hidden="true"></i></button>
        <div class="group rm-more-b" id="rm-more-b" hidden>
          ${SW("rm-wheel", d.wheel, "Answer with the mouse wheel", "For scroll rings. Scrolls first; at the bottom of the card, one more step down shows the answer or answers Good.")}
          ${SW("rm-fg", d.finale_games, "Games after a remote finishes a deck", "Off: when a remote answers the last card, it goes back to your decks instead of opening a game.")}
          ${SW("rm-pg", true, "Show what you pressed", "A small bubble pops up from the button.")}
          <div class="row" id="rm-padreset-r"><label>Controller buttons<small>Back to the usual ones: bottom button Next, right button Again, left button Hard, top button Easy, left bumper Undo.</small></label><button type="button" class="pill" id="rm-padreset">Reset</button></div>
          <div class="row"><label>Credits<small>Ideas from Contanki, Review Hotmouse, AnJoy and Ankimote.</small></label><button type="button" class="pill" id="rm-credits">Open</button></div>
        </div>
        <div class="rm-others" id="rm-others"></div>
      </div>`;
    $("#rm-on").onchange = (e) => set({ enabled: e.target.checked });
    $("#rm-padsw").onchange = (e) => set(e.target.checked ? { enabled: true, gamepad: true } : { gamepad: false });
    $("#rm-wheel").onchange = (e) => set({ wheel: e.target.checked });
    $("#rm-fg").onchange = (e) => set({ finale_games: e.target.checked });
    const pg = (v) => { const x = $("#rm-pg"); if (x && typeof v === "boolean") x.checked = v; };   // presslight.py
    cmd("lumen:presslight:get", pg);
    $("#rm-pg").onchange = (e) => cmd("lumen:presslight:set:" + (e.target.checked ? "1" : "0"), pg);
    $("#rm-add").onclick = (e) => openSheet(e.currentTarget, { step: "pick" });
    $("#rm-setup").onclick = (e) => openGuide(e.currentTarget);
    $("#rm-test").onclick = () => (testing ? stopTest() : startTest());
    $("#rm-credits").onclick = () => cmd("lumen:remote:credits");
    // (the note sits in the switch's label: copying the Flathub command mustn't flip the switch)
    $("#rm-pad-n").addEventListener("click", (e) => { if (e.target.closest("code")) e.preventDefault(); });
    $("#rm-padreset").onclick = (e) => {
      const b = e.currentTarget; b.disabled = true;
      cmd("lumen:remote:padreset", (v) => { if (v) apply(v); b.disabled = false; b.textContent = "Done"; setTimeout(() => { b.textContent = "Reset"; }, 1600); });
    };
    $("#rm-more").onclick = (e) => { moreOpen = !moreOpen; e.currentTarget.setAttribute("aria-expanded", String(moreOpen)); paint(); };
    paint();
    if (wantGuide) { wantGuide = false; openGuide($("#rm-setup")); }
  }

  // "Bottom button Next, right button Again, left button Hard, top button Easy, left bumper Undo": from your settings
  // (own: a controller Lumen doesn't know, whose buttons are its own numbers, 32 and up)
  function padLine(own) {
    const pads = (d.bindings || []).filter((b) => b.input.kind === "pad" && MAIN.includes(b.action) && (!own || +b.input.code >= 32));
    pads.sort((a, b) => MAIN.indexOf(a.action) - MAIN.indexOf(b.action));
    const s = pads.slice(0, 5).map((b) => `${PAD_SHORT[+b.input.code] || b.input.label} ${label(b.action)}`).join(", ");
    return s ? s[0].toUpperCase() + s.slice(1) : "";
  }

  /* ---------------- which controller this window can see ----------------
     Anki's browser shows a controller to a page only after a button is pressed while that page is open, so until
     then the row asks for one press. A controller in keyboard mode (an 8BitDo's letters G, H, I, J...) isn't a
     controller at all: when this window gets one of those letters and no controller, the row says so. */
  let seen = null, seenKey = "", watch = 0, kbLetter = "", migrating = false;
  const PR = () => window.lumenPadRead;
  function firstPad() {
    for (const p of (hasPads && navigator.getGamepads()) || []) if (p && p.connected !== false) return p;
    return null;
  }
  function look() {
    if (!el || !PR()) return;
    const p = firstPad(), s = p ? PR().about(p) : null, k = s ? s.name + "|" + s.layout : "";
    if (p && d && d.padOld && !migrating) {   // buttons taught before 1.1.2: onto the same buttons, before anything is learned
      migrating = true;
      cmd("lumen:remote:padmigrate:" + JSON.stringify({ layout: s.layout, codes: PR().codes(p) }), (v) => { if (v) apply(v); });
    }
    if (k === seenKey) return;
    seen = s; seenKey = k;
    if (s) kbLetter = "";
    paint();
  }
  function watchPads(on) {
    clearInterval(watch); watch = 0;
    if (on && hasPads) { watch = setInterval(look, 300); look(); }
  }
  addEventListener("gamepadconnected", look);
  const KB_LETTERS = "CDEFGHIJKMNO";   // an 8BitDo in keyboard mode: D-pad C D E F, A G, X H, Y I, B J, L K, R M, Select N, Start O
  const KB_WHAT = "it's in keyboard mode, where Anki can't see it as a controller. " +
    "Put it in a controller mode instead, such as X-input, D-input (Android on some) or Switch; its manual shows how. Or teach Lumen its letters with Set up.";
  const kbNote = (k) => `Your controller sent the letter ${k}, so ${KB_WHAT}`;
  document.addEventListener("keydown", (e) => {
    if (!el || sheet || testing || seen || !hasPads || e.ctrlKey || e.metaKey || e.altKey || e.repeat) return;
    const k = /^Key([A-Z])$/.exec(e.code || "");
    if (k && KB_LETTERS.includes(k[1]) && kbLetter !== k[1]) { kbLetter = k[1]; paint(); }
  });
  function padNote() {
    if (d.contanki) return esc("Contanki is installed and handles controllers, so Lumen leaves them to it.");
    if (kbLetter && !seen) return esc(kbNote(kbLetter));
    if (!padOn()) return esc("Xbox, PlayStation, Switch Pro or 8BitDo. Works as it is, no setup.");
    const line = padLine();
    if (!seen) {
      const flat = d.flatpak ? ` Anki from Flathub can't see controllers until you allow it once: run <code>flatpak override --user --device=all net.ankiweb.Anki</code> and restart Anki.` : "";
      return esc(`Press any button on your controller so Anki can see it.${line ? ` Then: ${line}.` : ""}`) + flat;
    }
    if (seen.layout === "own") {
      const own = padLine(true);
      return esc(own ? `${seen.name} is connected. ${own}.`
        : `${seen.name} is connected, but Lumen doesn't know where its buttons are. Teach it the ones you want with Set up below.`);
    }
    return esc(`${seen.name} is connected.${line ? ` ${line}.` : " Works as it is."}`);
  }

  function paint() {
    if (!el || !$(".rm")) return;
    const keys = keyRows(), nk = keys.length, pad = padOn();
    $("#rm-on").checked = !!d.enabled;
    const parts = [nk ? `${nk} button${nk === 1 ? "" : "s"}` : "", pad ? "a game controller" : ""].filter(Boolean);
    $("#rm-on-n").textContent = !d.enabled ? "Off: Lumen leaves every key and button alone."
      : parts.length ? `On: ${parts.join(" and ")}.` : "On. Turn on a game controller or set up a remote below.";
    // game controller
    const pr = $("#rm-pad");
    pr.hidden = !hasPads;
    $("#rm-padsw").checked = pad;
    $("#rm-padsw").disabled = !!d.contanki;
    $("#rm-pad-n").innerHTML = padNote();
    $("#rm-padreset-r").hidden = !hasPads || !!d.contanki;
    // bluetooth remote
    $("#rm-setup").classList.toggle("accent", !nk);
    // your buttons
    $("#rm-x").hidden = !d.enabled;
    $("#rm-keys").hidden = !nk;
    const list = $("#rm-list");
    list.innerHTML = keys.map(([b, i]) => `<div class="row rm-b" role="listitem" data-i="${i}" data-a="${b.action}">
        <div class="rm-bt"><span class="rm-an">${esc(label(b.action))}</span>${b.replaces ? `<small>Replaces: ${esc(b.replaces)}</small>` : ""}${b.also ? `<small class="warn">${esc(b.also)}</small>` : ""}</div>
        <kbd class="rm-cap">${esc(b.input.label || b.input.code)}</kbd>
        <button type="button" class="pill rm-ch" aria-label="Change the button for ${esc(label(b.action))}">Change</button>
        <button type="button" class="pill rm-rm" aria-label="Remove ${esc(b.input.label || b.input.code)} (${esc(label(b.action))})">Remove</button></div>`).join("");
    list.querySelectorAll(".rm-ch").forEach((b) => { b.onclick = () => { const r = b.closest(".rm-b"); openSheet(b, { step: "listen", action: r.dataset.a, index: +r.dataset.i }); }; });
    list.querySelectorAll(".rm-rm").forEach((b) => { b.onclick = () => removeRow(+b.closest(".rm-b").dataset.i); });
    $("#rm-add").disabled = (d.bindings || []).length >= (d.max || 24);
    $("#rm-test").textContent = testing ? "Done testing" : "Test buttons";
    // more, other add-ons
    $("#rm-more-b").hidden = !moreOpen;
    $("#rm-more").classList.toggle("open", moreOpen);
    $("#rm-wheel").checked = !!d.wheel; $("#rm-fg").checked = !!d.finale_games;
    $("#rm-others").innerHTML = (d.others || []).filter((n) => !/^Contanki/.test(n) || !hasPads).map((n) => `<p class="rm-note">${esc(n)}</p>`).join("") +
      (d.paused ? `<p class="rm-note warn">Remotes are paused. Turn them back on in Tools &gt; Lumen &gt; Pause remotes.</p>` : "");
  }

  function removeRow(i) {
    const row = el.querySelector(`.rm-b[data-i="${i}"]`);
    const bl = (d.bindings || []).filter((_b, j) => j !== i);
    if (!row || reduce()) return saveBindings(bl);
    const h = row.getBoundingClientRect().height;
    row.style.overflow = "hidden";
    row.animate([{ height: h + "px", opacity: 1 }, { height: "0px", opacity: 0, paddingTop: "0px", paddingBottom: "0px" }],
      { duration: 220, easing: "cubic-bezier(.2,.8,.2,1)" }).onfinish = () => saveBindings(bl);
  }

  /* ---------------- the sheet: pick an action, learn a button, confirm ----------------
     While it listens, the controller is read every 30 ms with web/padread.js (buttons, D-pad, hat switch and stick).
     A button already down when listening starts (the one just taught, still held) waits until it comes up. */
  let pads = 0, padPrev = {}, listenTimer = 0;
  function padPoll(on) {
    clearInterval(pads); pads = 0; padPrev = {};
    if (!on || !hasPads || !PR() || d.contanki) return;
    let first = true;
    const tick = () => {
      look();   // (first: buttons taught before 1.1.2 move before a new one is learned)
      const now = {};
      for (const p of navigator.getGamepads() || []) {
        if (!p || p.connected === false) continue;
        const cur = PR().pressed(p), was = padPrev[p.index];
        if (!first) cur.forEach((i) => { if (!was || !was.has(i)) cmd("lumen:remote:learnpad:" + i); });
        now[p.index] = cur;
      }
      padPrev = now; first = false;
    };
    tick();
    pads = setInterval(tick, 30);
  }

  function openSheet(trigger, st) {
    if (sheet) closeSheet(true);
    if (testing) stopTest();
    const scrim = document.createElement("div"); scrim.className = "rm-scrim";
    const box = document.createElement("div");
    box.className = "rm-sheet lumen-glass-thick"; box.setAttribute("role", "dialog"); box.setAttribute("aria-modal", "true");
    box.setAttribute("aria-labelledby", "rm-sh-t"); box.tabIndex = -1;
    document.body.append(scrim, box);
    sheet = { box, scrim, trigger, st, p: { x: 0, v: 0, raf: 0 }, first: null };
    scrim.onclick = () => cancel();
    box.addEventListener("keydown", (e) => {
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); cancel(); }
      else if (e.key === "Tab") {   // keep the keyboard inside the sheet
        const f = [...box.querySelectorAll("button:not([disabled])")]; if (!f.length) return;
        const i = f.indexOf(document.activeElement);
        e.preventDefault(); f[(i + (e.shiftKey ? -1 : 1) + f.length + (i < 0 && e.shiftKey ? 1 : 0)) % f.length].focus();
      }
    });
    step(st);
    // grow from the button that opened it
    const r = trigger.getBoundingClientRect(), b = box.getBoundingClientRect();
    box.style.transformOrigin = `${r.left + r.width / 2 - b.left}px ${r.top + r.height / 2 - b.top}px`;
    paintSheet(0);
    if (reduce()) { box.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 150 }); scrim.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 150, fill: "forwards" }); sheet.p.x = 1; paintSheet(1); }
    else spring(sheet.p, 1, { response: 0.35, damping: 1 }, paintSheet);
    box.focus({ preventScroll: true });
  }
  function paintSheet(x) {
    if (!sheet) return;
    const { box, scrim } = sheet;
    scrim.style.opacity = Math.max(0, Math.min(1, x));
    if (reduce()) { box.style.transform = "translate(-50%, -50%)"; return; }
    box.style.opacity = Math.max(0, Math.min(1, x * 1.4));
    box.style.transform = `translate(-50%, -50%) scale(${0.86 + 0.14 * x})`;
  }
  function closeSheet(instant, saved) {
    if (!sheet) return;
    const s = sheet; sheet = null;
    clearTimeout(gTimer);
    stopListening();
    // while it fades out it's no longer the sheet: not for screen readers, and its ids are free for the next one
    s.box.classList.add("closing"); s.box.setAttribute("aria-hidden", "true");
    s.box.querySelectorAll("[id], [aria-live]").forEach((x) => { x.removeAttribute("id"); x.removeAttribute("aria-live"); });
    if (instant || reduce()) {
      if (!instant) { s.box.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 150 }).onfinish = () => { s.box.remove(); s.scrim.remove(); }; s.scrim.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 150 }); }
      else { s.box.remove(); s.scrim.remove(); }
    } else {
      s.box.style.pointerEvents = s.scrim.style.pointerEvents = "none";   // the page works again at once
      const paint = (x) => { s.scrim.style.opacity = x; s.box.style.opacity = Math.min(1, x * 1.4); s.box.style.transform = `translate(-50%, -50%) scale(${0.86 + 0.14 * x})`; };
      spring(s.p, 0, { response: 0.3, damping: 1 }, paint, () => { s.box.remove(); s.scrim.remove(); });
    }
    const t = s.trigger;
    if (t && t.isConnected) t.focus({ preventScroll: true });
    else { const add = $("#rm-add"); if (add) add.focus({ preventScroll: true }); }
    if (saved) flashRow(saved);
  }
  function cancel() { closeSheet(false); }
  function flashRow(action) {
    const row = el.querySelector(`.rm-b[data-a="${action}"]`); if (!row) return;
    row.classList.remove("ok"); void row.offsetWidth; row.classList.add("ok");
  }

  function stopListening() { clearTimeout(listenTimer); padPoll(false); cmd("lumen:remote:learn:stop"); }
  function listen() {
    clearTimeout(listenTimer);
    cmd("lumen:remote:learn:start:" + sheet.st.action);
    padPoll(true);
    listenTimer = setTimeout(() => {
      if (!sheet) return;
      if (sheet.st.step === "listen") step(Object.assign(sheet.st, { step: "timeout" }));
      else if (sheet.st.step === "guide" && guideListening(sheet.st)) step(Object.assign(sheet.st, { phase: "timeout" }));
    }, 10000);
  }

  // one screen of the sheet
  function step(st) {
    if (!sheet) return;
    sheet.st = st;
    const box = sheet.box, act = st.action ? label(st.action) : "";
    let h = "";
    const btns = (list) => `<div class="rm-sh-b">${list.map((b) => `<button type="button" class="pill${b.accent ? " accent" : ""}" data-k="${b.k}">${esc(b.t)}</button>`).join("")}</div>`;
    if (st.step === "pick") {
      const used = new Set((d.bindings || []).map((b) => b.action));
      h = `<h3 id="rm-sh-t">Add a button</h3><p class="rm-sh-m" aria-live="polite">${esc(st.lead || "What should the button do?")}</p>
        <div class="rm-acts-grid">${(d.actions || []).map((a) => `<button type="button" class="chip${used.has(a[0]) ? " used" : ""}" data-a="${a[0]}">${esc(a[1])}</button>`).join("")}</div>
        ${btns([{ k: "cancel", t: "Cancel" }])}`;
    } else if (st.step === "listen" || st.step === "confirm" || st.step === "different") {
      const msg = st.step === "listen" ? `Press the button on your remote for **${act}**.`
        : st.step === "confirm" ? `Got it: **${st.first.label}**. Press it again to confirm.`
        : `That was a different button (**${st.other.label}**). Press **${st.first.label}** again, or Start over.`;
      h = `<h3 id="rm-sh-t" class="sr">Learn a button for ${esc(act)}</h3><div class="rm-ring${st.step === "listen" ? "" : " got"}" aria-hidden="true"><i></i></div>
        <p class="rm-sh-m" aria-live="polite">${bold(msg)}</p>${st.notes && st.notes.length ? st.notes.map((n) => `<p class="rm-sh-n">${esc(n)}</p>`).join("") : ""}
        ${btns(st.step === "listen" ? [{ k: "cancel", t: "Cancel" }] : [{ k: "over", t: "Start over" }, { k: "cancel", t: "Cancel" }])}`;
    } else if (st.step === "several") {
      h = `<h3 id="rm-sh-t">Two keys at once</h3><p class="rm-sh-m" aria-live="polite">Your remote sent ${st.inputs.length === 2 ? "two" : "several"} keys at once. Which one should Lumen use?</p>
        <div class="rm-acts-grid">${st.inputs.map((x, i) => `<button type="button" class="chip" data-i="${i}">${esc(x.label)}</button>`).join("")}</div>${btns([{ k: "cancel", t: "Cancel" }])}`;
    } else if (st.step === "timeout") {
      h = `<h3 id="rm-sh-t" class="sr">Nothing came through</h3><div class="rm-ring idle" aria-hidden="true"><i></i></div>
        <p class="rm-sh-m" aria-live="polite">Nothing came through. Check the remote is on and connected, then try again.</p>
        ${btns([{ k: "again", t: "Try again", accent: true }, { k: "cancel", t: "Cancel" }])}`;
    } else if (st.step === "verdict") {   // refuse, same, move, confirm
      const v = st.v;
      const b = v.verdict === "confirm" ? [{ k: "pick", t: "Pick another" }, { k: "use", t: "Use it", accent: true }]
        : v.verdict === "move" ? [{ k: "cancel", t: "Cancel" }, { k: "use", t: "Move it", accent: true }]
        : v.verdict === "same" ? [{ k: "cancel", t: "Done", accent: true }]
        : [{ k: "pick", t: "Choose another button", accent: true }, { k: "cancel", t: "Cancel" }];
      h = `<h3 id="rm-sh-t" class="sr">${esc(act)}</h3><p class="rm-sh-m${v.verdict === "refuse" ? " warn" : ""}" aria-live="polite">${bold(v.msg)}</p>
        ${(v.notes || []).map((n) => `<p class="rm-sh-n">${esc(n)}</p>`).join("")}${btns(b)}`;
    } else if (st.step === "ask") {
      h = `<h3 id="rm-sh-t"${st.title ? "" : ` class="sr"`}>${esc(st.title || "Are you sure?")}</h3><p class="rm-sh-m" aria-live="polite">${bold(st.msg)}</p>
        ${st.list ? `<ul class="rm-sh-l">${st.list.map((x) => `<li>${bold(x)}</li>`).join("")}</ul>` : ""}${st.note ? `<p class="rm-sh-n">${esc(st.note)}</p>` : ""}
        ${btns([{ k: "no", t: st.no || "Cancel" }, { k: "yes", t: st.yes || "OK", accent: true }])}`;
    } else if (st.step === "answerkey") {
      h = `<h3 id="rm-sh-t">Also set this in Anki's preferences?</h3>
        <p class="rm-sh-m" aria-live="polite">${bold(`Then **${st.input.label}** answers **${act}** even with Remote buttons off, and Anki's old key for ${act} stops answering.`)}</p>
        ${btns([{ k: "lumen", t: "Just Lumen", accent: true }, { k: "anki", t: "Set in Anki" }])}`;
    } else if (st.step === "guide") {
      h = guideHtml(st);
    } else if (st.step === "gdone") {
      h = guideDoneHtml(st);
    } else if (st.step === "saved") {
      h = `<h3 id="rm-sh-t" class="sr">Saved</h3><div class="rm-done" aria-hidden="true"><svg viewBox="0 0 40 40"><circle cx="20" cy="20" r="17"/><path d="M12.5 20.5l5 5 10-11"/></svg></div>
        <p class="rm-sh-m" aria-live="polite">${bold(`**${st.input.label}** is now **${act}**.`)}</p>`;
    }
    box.innerHTML = h;
    box.querySelectorAll("[data-k]").forEach((b) => { b.onclick = () => onButton(b.dataset.k); });
    box.querySelectorAll("[data-a]").forEach((b) => { b.onclick = () => step(Object.assign(sheet.st, { step: "listen", action: b.dataset.a, first: null })); });
    box.querySelectorAll(".rm-acts-grid [data-i]").forEach((b) => { b.onclick = () => chosen(st.inputs[+b.dataset.i]); });
    const listening = st.step === "listen" || st.step === "confirm" || st.step === "different" || (st.step === "guide" && guideListening(st));
    if (listening) listen(); else stopListening();
    // the default button gets the keyboard (Cancel stays one Tab away; Enter never confirms a key while listening)
    const f = box.querySelector(".pill.accent") || box.querySelector("[data-a], .chip");
    if (f && !listening) f.focus({ preventScroll: true });
    else box.focus({ preventScroll: true });
    if (st.step === "saved") setTimeout(() => closeSheet(false, st.action), reduce() ? 900 : 750);
  }

  function onButton(k) {
    const st = sheet.st;
    if (k === "cancel") return cancel();
    if (k.startsWith("g")) return guideButton(k);
    if (k === "over" || k === "again" || k === "pick") return step(Object.assign(st, { step: "listen", first: null }));
    if (k === "use") return save(st.first, st.v);
    if (k === "yes") { const f = st.onYes; closeSheet(false); if (f) f(); return; }
    if (k === "no") { const f = st.onNo; closeSheet(false); if (f) f(); return; }
    if (k === "lumen") return step(Object.assign(st, { step: "saved" }));
    if (k === "anki") { cmd(`lumen:remote:answerkey:${{ again: 1, hard: 2, good: 3, easy: 4 }[st.action]}:${st.input.code}`); return step(Object.assign(st, { step: "saved" })); }
  }

  // Python heard one press (or a few at once)
  function heard(g) {
    if (!sheet) return;
    const st = sheet.st, ins = (g && g.inputs) || [];
    if (st.step === "guide") { if (ins.length && guideListening(st)) guideHeard(ins); return; }
    if (!ins.length || !["listen", "confirm", "different"].includes(st.step)) return;
    if (ins.length > 1 && st.step === "listen") return step(Object.assign(st, { step: "several", inputs: ins }));
    if (st.step === "listen") return chosen(ins[0]);
    const again = ins.find((x) => x.kind === st.first.kind && x.code === st.first.code);
    if (again) return decide(st.first);
    step(Object.assign(st, { step: "different", other: ins[0] }));
  }
  function chosen(inp) {
    if (sheet.st.step === "guide") return guideChosen(inp);
    const st = sheet.st, v = inp.verdict || { verdict: "ok", notes: [] };
    if (v.verdict === "refuse" || v.verdict === "same") return step(Object.assign(st, { step: "verdict", v, first: inp }));
    step(Object.assign(st, { step: "confirm", first: inp, notes: v.notes || [] }));
  }
  function decide(inp) {
    const st = sheet.st, v = inp.verdict || { verdict: "ok" };
    if (v.verdict === "ok") return save(inp, v);
    step(Object.assign(st, { step: "verdict", v, first: inp }));
  }
  function save(inp, v) {
    const st = sheet.st, clean = { kind: inp.kind, code: inp.code, label: inp.label };
    let bl = (d.bindings || []).filter((b) => !(b.input.kind === clean.kind && b.input.code === clean.code));   // a moved button leaves its old action
    const nb = { input: clean, action: st.action };
    if (st.index != null && d.bindings[st.index]) {
      const old = d.bindings[st.index], at = bl.indexOf(old);
      if (at >= 0) bl[at] = nb; else bl.push(nb);
    } else bl.push(nb);
    saveBindings(bl, clean.kind === "pad" && !d.contanki && hasPads && !d.gamepad ? { gamepad: true } : null);
    const ease = { again: 1, hard: 2, good: 3, easy: 4 }[st.action];
    const plain = clean.kind === "key" && /^[A-Z0-9]$/.test(clean.code);
    step(Object.assign(st, { step: ease && plain && d.canSetAnswerKey ? "answerkey" : "saved", input: clean }));
  }

  /* ---------------- Set up: the main buttons, one at a time ----------------
     Each step listens for one press. A fine button is saved at once and the next step comes after a short beat;
     one Anki or Lumen already uses asks first; one that can't be used says why and keeps listening.
     Skip leaves a step as it is, Back goes to the one before (a new press there replaces what you chose a
     moment ago), Done finishes early. What you set stays set even if you close the sheet. */
  const GUIDE = [
    ["next", "Your main button, like Space in Anki: it shows the answer, then answers Good and goes on to the next card."],
    ["again", "For a card you forgot."],
    ["hard", "For a card that took real effort."],
    ["easy", "For a card that came at once."],
    ["undo", "Takes back your last answer."],
  ];
  const sameInput = (a, b) => a && b && a.kind === b.kind && String(a.code) === String(b.code);
  const guideListening = (st) => st.phase === "listen" || st.phase === "refuse";

  function openGuide(trigger) {
    if (!el || !d) { wantGuide = true; return; }
    openSheet(trigger || $("#rm-setup"), { step: "guide", i: 0, action: GUIDE[0][0], phase: "listen", got: [] });
  }

  function guideHtml(st) {
    const n = GUIDE.length, act = label(st.action), hint = GUIDE[st.i][1], v = st.v || {};
    const dots = GUIDE.map((_g, j) => `<i class="${j < st.i ? "done" : j === st.i ? "now" : ""}"></i>`).join("");
    const btns = (list) => `<div class="rm-sh-b">${list.map((b) => `<button type="button" class="pill${b.accent ? " accent" : ""}" data-k="${b.k}">${esc(b.t)}</button>`).join("")}</div>`;
    const usual = [...(st.i > 0 ? [{ k: "gback", t: "Back" }] : []), { k: "gskip", t: "Skip" }, { k: "gfinish", t: "Done" }];
    let ring = "", msg = "", notes = [], b = usual, grid = "";
    if (st.phase === "listen") {
      msg = `Press the button for **${act}**.`;
      notes.push(hint);
      const mine = st.got.find((g) => g.action === st.action);
      const have = (d.bindings || []).filter((x) => x.action === st.action && x.input.kind !== "pad").map((x) => x.input.label || x.input.code);   // (a controller's own buttons aren't the remote's)
      if (mine) notes.push(`You chose ${mine.label} a moment ago. Press another button to replace it, or Skip to keep it.`);
      else if (have.length) notes.push(`Already set: ${have.join(", ")}. Press another button to add it, or Skip.`);
    } else if (st.phase === "refuse") {
      ring = " idle"; msg = v.msg;   // (it already says to choose another; Skip is right there)
    } else if (st.phase === "got") {
      ring = " got"; msg = `**${st.input.label}** is now **${act}**.`;
    } else if (st.phase === "same") {
      ring = " got"; msg = v.msg;
    } else if (st.phase === "space") {
      ring = " got"; msg = `**${st.first.label}** shows the answer, but it doesn't answer Good yet: Anki's **Spacebar (or Enter) also answers card** is off. Turn it on?`;
      b = [{ k: "gskip", t: "Leave it off" }, { k: "gspace", t: "Turn it on", accent: true }];
    } else if (st.phase === "ask") {
      ring = " got"; msg = v.msg;
      b = [{ k: "gother", t: "Choose another" }, { k: "guse", t: v.verdict === "move" ? "Move it" : "Use it", accent: true }];
    } else if (st.phase === "several") {
      ring = " got"; msg = `Your remote sent ${st.inputs.length === 2 ? "two" : "several"} keys at once. Which one is **${act}**?`;
      grid = `<div class="rm-acts-grid">${st.inputs.map((x, i) => `<button type="button" class="chip" data-i="${i}">${esc(x.label)}</button>`).join("")}</div>`;
      b = [{ k: "gother", t: "Choose another" }];
    } else if (st.phase === "timeout") {
      ring = " idle"; msg = "Nothing came through. Check the remote is on and connected.";
      b = [{ k: "gskip", t: "Skip" }, { k: "gagain", t: "Try again", accent: true }];
    }
    notes = notes.concat(v && st.phase !== "listen" && st.phase !== "timeout" ? (v.notes || []) : []);
    return `<p class="rm-g-k">Set up your remote</p>
      <div class="rm-g-dots" aria-hidden="true">${dots}</div>
      <h3 id="rm-sh-t" class="sr">Set up your remote. Step ${st.i + 1} of ${n}: ${esc(act)}</h3>
      <div class="rm-ring${ring}" aria-hidden="true"><i></i></div>
      <p class="rm-sh-m" aria-live="polite">${bold(msg)}</p>${notes.map((x) => `<p class="rm-sh-n">${esc(x)}</p>`).join("")}${grid}${btns(b)}`;
  }

  function guideDoneHtml(st) {
    const btns = (list) => `<div class="rm-sh-b">${list.map((b) => `<button type="button" class="pill${b.accent ? " accent" : ""}" data-k="${b.k}">${esc(b.t)}</button>`).join("")}</div>`;
    if (!st.got.length) {
      return `<h3 id="rm-sh-t">Nothing changed</h3><p class="rm-sh-m" aria-live="polite">You skipped every button, so your remote works as it did.</p>
        ${btns([{ k: "gstart", t: "Start over" }, { k: "gclose", t: "Done", accent: true }])}`;
    }
    const rows = st.got.map((g) => `<li><span>${esc(label(g.action))}</span><kbd class="rm-cap">${esc(g.label)}</kbd></li>`).join("");
    return `<div class="rm-done" aria-hidden="true"><svg viewBox="0 0 40 40"><circle cx="20" cy="20" r="17"/><path d="M12.5 20.5l5 5 10-11"/></svg></div>
      <h3 id="rm-sh-t">Your remote is set up</h3><ul class="rm-g-sum" aria-label="Your buttons">${rows}</ul>
      ${st.turnedOn ? `<p class="rm-sh-n">Remote buttons are on.</p>` : ""}
      ${btns([{ k: "gadd", t: "Add another…" }, { k: "gtest", t: "Test buttons" }, { k: "gclose", t: "Done", accent: true }])}`;
  }

  function guideGo(i) {
    clearTimeout(gTimer);
    const st = sheet.st;
    if (i >= GUIDE.length) return step(Object.assign(st, { step: "gdone" }));
    step(Object.assign(st, { step: "guide", i: Math.max(0, i), action: GUIDE[Math.max(0, i)][0], phase: "listen", v: null, inputs: null, input: null, first: null }));
  }
  function guideLater(ms) {
    const s = sheet;
    clearTimeout(gTimer);
    gTimer = setTimeout(() => { if (sheet === s && s.st.step === "guide") guideGo(s.st.i + 1); }, reduce() ? ms + 200 : ms);
  }
  function guideHeard(ins) {
    if (ins.length > 1) return step(Object.assign(sheet.st, { phase: "several", inputs: ins }));
    guideChosen(ins[0]);
  }
  function guideChosen(inp) {
    const st = sheet.st, v = inp.verdict || { verdict: "ok", notes: [] };
    Object.assign(st, { first: inp, v });
    if (v.verdict === "ok") return guideSave(inp);
    if (v.verdict === "same") {
      const spaceish = inp.kind === "key" && ["Space", "Return", "Enter"].includes(String(inp.code)) && (st.action === "next" || st.action === "good");
      if (spaceish && d.spaceRates === false) return step(Object.assign(st, { phase: "space" }));
      if (spaceish) st.v = Object.assign({}, v, { msg: `**${inp.label}** already does this in Anki: it shows the answer, then answers Good. Nothing to set up.` });
      step(Object.assign(st, { phase: "same" })); return guideLater(1500);
    }
    step(Object.assign(st, { phase: v.verdict === "refuse" ? "refuse" : "ask" }));
  }
  function guideSave(inp) {
    const st = sheet.st, clean = { kind: inp.kind, code: inp.code, label: inp.label };
    const mine = st.got.find((g) => g.action === st.action);   // chosen a moment ago (Back): this replaces it
    let bl = (d.bindings || []).filter((b) => !sameInput(b.input, clean) && !(mine && b.action === st.action && sameInput(b.input, mine)));
    bl.push({ input: clean, action: st.action });
    st.got = st.got.filter((g) => g.action !== st.action && !sameInput(g, clean));
    st.got.push(Object.assign({ action: st.action }, clean));
    st.got.sort((a, b) => GUIDE.findIndex((g) => g[0] === a.action) - GUIDE.findIndex((g) => g[0] === b.action));
    saveBindings(bl, clean.kind === "pad" && !d.contanki && hasPads && !d.gamepad ? { gamepad: true } : null);
    if (!d.enabled) { st.turnedOn = true; set({ enabled: true }); }
    step(Object.assign(st, { phase: "got", input: clean }));
    guideLater(750);
  }
  function guideButton(k) {
    const st = sheet.st;
    if (k === "gskip") return guideGo(st.i + 1);
    if (k === "gback") return guideGo(st.i - 1);
    if (k === "gagain" || k === "gother") return step(Object.assign(st, { phase: "listen", v: null, inputs: null }));
    if (k === "guse") return guideSave(st.first);
    if (k === "gspace") {   // Anki's own preference; then Space (or Enter) is the main button as it is
      cmd("lumen:remote:spacerates:1", (v) => { if (v) apply(v); });
      d.spaceRates = true;
      st.v = { verdict: "same", notes: [], msg: `Done. **${st.first.label}** now shows the answer, then answers Good.` };
      step(Object.assign(st, { phase: "same" })); return guideLater(1500);
    }
    if (k === "gfinish") { clearTimeout(gTimer); return st.got.length ? step(Object.assign(st, { step: "gdone" })) : closeSheet(false); }
    if (k === "gstart") return guideGo(0);
    if (k === "gclose") return closeSheet(false);
    if (k === "gadd") return step({ step: "pick", lead: "What should the next button do?" });
    if (k === "gtest") { closeSheet(false); return startTest(); }
  }

  /* ---------------- test buttons ---------------- */
  function startTest() {
    testing = { idle: 0 };
    cmd("lumen:remote:learn:test");
    padPoll(true);
    const box = $("#rm-test-b"); box.hidden = false;
    box.innerHTML = `<p>Press buttons to test. Nothing is answered while testing.</p><p class="rm-test-r" id="rm-test-r"></p>`;
    bump();
    paint();
  }
  function bump() { clearTimeout(testing.idle); testing.idle = setTimeout(stopTest, 30000); }
  function stopTest() {
    if (!testing) return;
    clearTimeout(testing.idle); testing = null;
    padPoll(false); cmd("lumen:remote:learn:stop");
    const box = $("#rm-test-b"); if (box) box.hidden = true;
    paint();
  }
  function tested(t) {
    if (!testing || !t) return;
    bump();
    const r = $("#rm-test-r");
    const off = t.input.kind === "pad" && !padOn() ? " Game controller is off, so it does nothing for now." : "";
    if (t.input.kind === "key" && !seen && hasPads && /^[A-Z]$/.test(t.input.code) && KB_LETTERS.includes(t.input.code) && !t.action) {
      r.innerHTML = bold(`Not assigned: **${t.input.label}**`) + `<br>${esc(`If that was your controller, ${KB_WHAT}`)}`;
      return;
    }
    if (t.action) {
      r.innerHTML = bold(`**${t.input.label}** is **${t.label}**.${off}`);
      el.querySelectorAll(`.rm-b`).forEach((row) => { const b = d.bindings[+row.dataset.i]; if (b && b.input.kind === t.input.kind && b.input.code === t.input.code) { row.classList.remove("lit"); void row.offsetWidth; row.classList.add("lit"); } });
    } else r.innerHTML = bold(`Not assigned: **${t.input.label}**`);
  }
  document.addEventListener("keydown", (e) => { if (testing && e.key === "Escape") { e.preventDefault(); stopTest(); } }, true);

  window.lumenRemoteSetup = {
    mount(target, data, o) {
      el = target; opts = o || {};
      if (data) { d = data; render(); } else cmd("lumen:remote:view", (v) => { d = v; render(); });
      watchPads(true);
    },
    update(data) { if (!el || !data) return; d = data; paint(); },
    guide() { openGuide(); },   // remote_window.open_window(setup=True): Cmd+K's "Set up remote buttons"
    heard, tested,
  };
})();
