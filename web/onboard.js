/* First-run welcome tour. lumenOnboard(data) opens it over the home screen. */
(function () {
  if (window.lumenOnboard) return;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const ms = (x) => (window.lumenMs ? lumenMs(x) : x);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const send = (c) => (typeof pycmd === "function" ? pycmd(c) : setTimeout(() => send(c), 30));

  window.lumenOnboard = function (d) {
    if (document.getElementById("ob-root")) return;
    // every command carries this tour's one-time code: lumen:onboard:<cmd>:<code>:<arg> (see onboard.py)
    const code = d.code || "";
    const cmd = (c) => send(c.replace(/^lumen:onboard:([a-z]+):?/, (_, v) => `lumen:onboard:${v}:${code}:`));
    const K = d.mac ? "⌘K" : "Ctrl+K", Z = d.mac ? "⌘Z" : "Ctrl+Z";
    const AV = window.LumenAvatars;
    const PATH = { groq: "free", gemini: "free", openrouter: "free", chatgpt_plan: "plan", local: "local", claude: "keys", chatgpt: "keys", grok: "keys" };
    const sv = d.sites || {};
    const st = { i: 0, brain: d.brain || {}, mine: new Set(d.mine), name: d.name,
      path: PATH[(d.brain || {}).chosen] || "",
      // Google is ticked (and main) to start with: it needs no sign-in; add ChatGPT or Claude beside it
      sites: sv.picked ? (sv.sites || []).slice() : ["google"], primary: sv.picked ? sv.primary : "google", signed: sv.signed || {},
      av: (d.assistant && d.assistant.avatar) || "pip", avName: (d.assistant && d.assistant.name) || "" };
    const SITE = { claude: ["Claude", "Sign in with your Claude account"], chatgpt: ["ChatGPT", "Sign in with your ChatGPT account (free works)"],
      google: ["Google", "No sign-in needed"], openevidence: ["OpenEvidence", "Cited medical answers, free for health professionals"] };
    const ORDER = ["google", "chatgpt", "claude", "openevidence"];
    const OWN = new Set(sv.own || ["openevidence"]);   // signs you in on its own page (Lumen can't tell whether you are)
    const BUDDY = () => esc(st.avName || (AV ? AV.defaultName(st.av) : "your assistant"));
    // the steps, by name (their place in STEPS)
    const S = { hello: 0, buddy: 1, look: 2, brain: 3, sites: 4, you: 5, done: 6 };
    // themes for the look step: Lumen's pictures first, then yours, then the flat themes
    const LK = d.looks || {};
    st.theme = LK.theme || "pines"; st.own = LK.own || "";
    // each theme by the name Customize gives it (util.THEME_LABELS, from Python), these if it didn't come
    const NAMES = Object.assign({ pines: "Misty pines", system: "Follow Anki", glass: "Glass", midnight: "Midnight", sakura: "Sakura", forest: "Forest",
      fjord: "Fjord", ember: "Ember", custom: "Your picture" }, LK.labels || {});
    const FLAT = [["system", "#f5f5f7", "#0a84ff"], ["glass", "#ffffff", "#0a84ff"], ["midnight", "#0f1013", "#4c9dff"],
      ["sakura", "#fdf6f8", "#d6336c"], ["forest", "#0f1712", "#5fd38d"], ["fjord", "#2a303c", "#88c0d0"], ["ember", "#fbf7f2", "#e8590c"]];
    const CREDIT = { pines: "Misty pines · Photo by Kyle Glenn on Unsplash" };   // shown when you point at the tile
    // where your picture is in the top bar (the compact dock joins it to the capsule). The last step says "the circle":
    // "Your picture" is also the name of a theme made from your own photo, on the theme step.
    const dk = d.dock || {};
    const PIC_AT = dk.side === "left" ? "at the top left" : dk.side === "right" || !dk.compact ? "at the top right" : "in the top bar";
    const STEPS = [
      () => `<h1>Welcome to Lumen</h1>
        <p class="lead">Anki, redesigned, with a study assistant that works in Anki for you and Explain to look things up beside your cards.</p>
        <p class="sub">Five quick choices. Skip any of them: everything is in Profile and Customize later. Your cards and reviews only change when you ask.</p>`,
      () => `<h1>Choose your assistant</h1>
        <p class="lead">Pick a look and a name. It's on every screen; double-click it to chat.</p>
        <div class="ob-av" id="ob-av" role="radiogroup" aria-label="Your assistant">${AV ? AV.list.map((a) => `<button type="button" data-k="${a.id}" class="${a.id === st.av ? "on" : ""}" role="radio" aria-checked="${a.id === st.av}" title="${esc(a.blurb)}">${AV.wrap(a.id, 46, a.id === st.av ? "" : "still")}<span>${esc(a.name)}</span></button>`).join("") : ""}</div>
        <label class="ob-l ob-l-row">Call it<input id="ob-avname" type="text" maxlength="24" value="${BUDDY()}" autocomplete="off"></label>`,
      () => `<h1>Pick a theme</h1>
        <p class="lead">Start with a picture, choose a theme, or bring your own photo. Lumen matches its colours and keeps text easy to read.</p>
        <div class="ob-looks" id="ob-looks" role="radiogroup" aria-label="Theme"></div>
        <p class="sub">You'll see it change behind this window. Change it any time in Customize → Appearance.</p>`,
      () => `<h1>Connect AI to ${BUDDY()}</h1>
        <p class="lead">${BUDDY()} already does everyday things without AI, like “suspend the cards I keep failing in renal”. With AI it understands anything else you ask, in your own words. Which sounds like you?</p>
        <div class="ob-choices ob-paths" id="ob-brain" role="group" aria-label="AI for ${BUDDY()}"></div>
        <div id="ob-brainx" class="ob-guide"></div>
        <p class="sub">Every change asks first, and ${Z} undoes it. Not now? Change this any time in <a href="#" id="ob-more">Profile</a>.</p>`,
      () => `<h1>Look things up with Explain</h1>
        <p class="lead">Explain opens a real website beside your card, signed in with your own account, and asks about the card for you. No API key. Pick the sites you use; your main one opens first.</p>
        <div class="ob-sites" id="ob-sites" role="group" aria-label="Explain sites"></div>
        <div id="ob-sitex" class="ob-stat" aria-live="polite"></div>
        <p class="sub">Select words on a card and right-click to explain just those. Ask ${BUDDY()} a medical question and it opens Explain too. Change sites any time in Profile → Explain.</p>`,
      () => `<h1>Make it yours</h1>
        <label class="ob-l">Your name<input id="ob-name" type="text" value="${esc(st.name)}" placeholder="For your greeting" autocomplete="off"></label>
        <div class="ob-l" id="ob-res-l">What you study from <small>${BUDDY()} looks in these first for cards, tags and decks, and Explain says where a topic is covered in them. Mostly your own cards? Choose <b>School or my own decks</b>.</small></div>
        <div class="ob-chips" id="ob-res" role="group" aria-labelledby="ob-res-l">${d.resources.map((r) => `<button type="button" data-r="${esc(r)}" class="${st.mine.has(r) ? "on" : ""}" aria-pressed="${st.mine.has(r)}">${esc(r)}</button>`).join("")}</div>`,
      // the first time, the last step offers the look around (Show me around starts it; Not now marks it seen)
      () => `<h1>You're all set${st.name ? ", " + esc(st.name) : ""}</h1>
        <p class="lead">${d.coach ? `Want a quick look around? ${BUDDY()} points out Explain, Remote, Focus and Party mode on the real screen. About a minute.`
          : `Double-click ${BUDDY()} or press ${K} whenever you need a hand.`}</p>
        <p class="sub">Your picture, the circle ${PIC_AT}, opens <a href="#" id="ob-prof">Profile</a> and Customize. Replay this from Tools → Lumen → Welcome tour.</p>`,
    ];

    const root = document.createElement("div");
    root.id = "ob-root";
    root.innerHTML = `<div class="ob-scrim"></div><div class="ob-sheet" role="dialog" aria-modal="true" aria-label="Welcome to Lumen">
      <div class="ob-top"><div class="ob-pip"></div><button type="button" class="ob-skip">Skip</button></div>
      <div class="ob-body"><div class="ob-page"></div></div>
      <div class="ob-foot"><div class="ob-dots" aria-hidden="true">${STEPS.map(() => "<i></i>").join("")}</div><span class="sp"></span>
        <button type="button" class="ob-back">Back</button><button type="button" class="ob-later" hidden>Not now</button><button type="button" class="ob-next pri">Continue</button></div>
      <div class="ob-said" role="status" aria-live="polite"></div></div>`;
    document.body.appendChild(root);
    const sheet = root.querySelector(".ob-sheet"), page = root.querySelector(".ob-page"), body = root.querySelector(".ob-body");
    const next = root.querySelector(".ob-next"), back = root.querySelector(".ob-back"), slot = root.querySelector(".ob-pip");
    const later = root.querySelector(".ob-later"), skip = root.querySelector(".ob-skip"), scrim = root.querySelector(".ob-scrim");
    const said = root.querySelector(".ob-said");   // (a screen reader hears each new step)
    // a step taller than its room fades at the edges where more is hidden (onboard.css .ob-over), not a hard cut
    function edges() {
      const over = body.scrollHeight - body.clientHeight > 1;
      body.classList.toggle("ob-over", over);
      body.classList.toggle("ob-top0", over && body.scrollTop < 2);
      body.classList.toggle("ob-end", over && body.scrollTop + body.clientHeight >= body.scrollHeight - 2);
    }
    body.addEventListener("scroll", edges, { passive: true });
    if (window.ResizeObserver) { const ro = new ResizeObserver(edges); ro.observe(page); ro.observe(body); }

    // Pip hops into the sheet (and back out at the end)
    const M = window.lumenMascot && lumenMascot.visible() ? lumenMascot : null;
    const seat = () => slot.getBoundingClientRect();
    let docked = !!(M && M.dock(seat));
    if (!docked && window.LumenAvatars) slot.innerHTML = LumenAvatars.wrap(st.av, 64);   // your own assistant, in your theme's colours
    else if (!docked) slot.innerHTML = '<svg viewBox="0 0 120 124"><path d="M60 36 C60 28 60 22 61 16" stroke="#3fae6a" stroke-width="3.2" stroke-linecap="round" fill="none"/><path d="M61 18 C52 8 40 10 38 14 C44 22 54 22 61 18Z" fill="#5fd38d"/><path d="M61 18 C68 6 82 7 84 11 C78 20 68 21 61 18Z" fill="#7be0a3"/><path d="M60 34 C88 34 104 54 104 78 C104 102 86 112 60 112 C34 112 16 102 16 78 C16 54 32 34 60 34Z" fill="var(--l-accent,#0a84ff)"/><ellipse cx="47" cy="74" rx="5" ry="6.5" fill="#15161a"/><ellipse cx="73" cy="74" rx="5" ry="6.5" fill="#15161a"/><path d="M53 88 Q60 95 67 88" stroke="#15161a" stroke-width="2.6" stroke-linecap="round" fill="none"/></svg>';
    let arrive = null;
    if (!reduce) {
      scrim.animate([{ opacity: 0 }, { opacity: 1 }], { duration: ms(320), easing: "ease-out" });
      arrive = sheet.animate([{ opacity: 0, transform: "translateY(18px) scale(.96)", filter: "blur(8px)" }, { opacity: 1, transform: "none", filter: "blur(0)" }],
        { duration: ms(520), easing: "cubic-bezier(.2,.9,.25,1)" });
    }
    // your assistant settles into its seat once the sheet has arrived. (Not after a fixed delay: on a busy computer
    // the sheet's first frame can come late, and the seat would be measured where the sheet starts, lower and to the
    // right, with your assistant left over the title.)
    if (docked && arrive) arrive.finished.then(() => { if (docked) M.follow(); }, () => {});
    else if (docked) requestAnimationFrame(() => M.follow());
    if (M) setTimeout(() => M.react && M.react("wave", null, { asked: true }), ms(700));   // (part of the tour on screen: shown even in Focus)

    // a row of choices (your assistant, the theme) is one stop for Tab; the arrow keys move along it and choose
    function rove(group) {
      const r = group ? [...group.querySelectorAll('[role="radio"]')] : [];
      const on = r.find((x) => x.getAttribute("aria-checked") === "true") || r[0];
      r.forEach((x) => (x.tabIndex = x === on ? 0 : -1));
    }
    function wire() {
      const i = st.i;
      if (i === S.buddy && AV) {
        const nm = page.querySelector("#ob-avname");
        const saveAv = () => cmd("lumen:onboard:save:" + JSON.stringify({ assistant: { avatar: st.av, name: st.avName } }));
        page.querySelector("#ob-av").onclick = (e) => {
          const b = e.target.closest("button"); if (!b) return;
          const wasDefault = st.avName === AV.defaultName(st.av);
          st.av = b.dataset.k;
          if (wasDefault) { st.avName = AV.defaultName(st.av); nm.value = st.avName; }
          page.querySelectorAll("#ob-av button").forEach((x) => { x.classList.toggle("on", x === b); x.setAttribute("aria-checked", x === b); const v = x.querySelector(".lumen-av"); if (v) v.classList.toggle("still", x !== b); });
          rove(page.querySelector("#ob-av"));
          if (window.lumenMascot && lumenMascot.setAvatar) lumenMascot.setAvatar(st.av, st.avName);   // your assistant changes right now
          const p = b.querySelector(".lumen-av");
          if (p && !reduce) p.animate([{ transform: "scale(1)" }, { transform: "scale(1.22) translateY(-3px)" }, { transform: "scale(1)" }], { duration: ms(480), easing: "cubic-bezier(.3,.7,.3,1.2)" });
          saveAv();
        };
        rove(page.querySelector("#ob-av"));
        nm.oninput = () => { st.avName = nm.value.trim() || AV.defaultName(st.av); };
        nm.onchange = () => { saveAv(); if (window.lumenMascot && lumenMascot.setAvatar) lumenMascot.setAvatar(st.av, st.avName); };
      }
      if (i === S.look) paintLooks();
      if (i === S.brain) {
        paintBrain();
        // Profile first, then close: "done" clears the tour's one-time code (onboard.py), so anything sent after it is dropped
        page.querySelector("#ob-more").onclick = (e) => { e.preventDefault(); cmd("lumen:onboard:profile:brain"); finish("profile"); };
      }
      if (i === S.sites) paintSites();
      if (i === S.you) {
        const nm = page.querySelector("#ob-name");
        nm.oninput = () => (st.name = nm.value.trim());
        page.querySelector("#ob-res").onclick = (e) => {
          const b = e.target.closest("button"); if (!b) return;
          const on = b.classList.toggle("on"); b.setAttribute("aria-pressed", on); st.mine[on ? "add" : "delete"](b.dataset.r);
        };
      }
      if (i === S.done) {
        const pr = page.querySelector("#ob-prof");
        // (Profile first: "done" clears the tour's one-time code, so anything sent after it is dropped)
        if (pr) pr.onclick = (e) => { e.preventDefault(); cmd("lumen:onboard:profile"); finish("profile"); };
      }
    }
    // the AI step: four paths, then a short guide for the one you pick. Everything happens here: keys are pasted
    // right in the tour (with this tour's one-time code, see onboard.py), sign-ins open your browser.
    const PATHS = [
      ["free", "Free", "Start here. No card needed."],
      ["plan", "I pay for ChatGPT", "Use your plan. No key."],
      ["local", "Keep it private", "Install a model that runs on your computer."],
      ["keys", "I have an API key", "Claude, OpenAI or Grok. Billed per use."],
    ];
    const KNAME = { groq: "Groq", gemini: "Gemini", openrouter: "OpenRouter", claude: "Claude", chatgpt: "OpenAI", grok: "Grok" };
    const KHOW = {
      groq: "Sign in to Groq, choose Create API Key and copy it.",
      gemini: "Sign in with Google, choose Create API key and copy it.",
      openrouter: "Sign in to OpenRouter, choose Create API Key and copy it.",
      claude: "In the Claude Console, choose Create Key. Billed per use.",
      chatgpt: "On OpenAI's platform, choose Create new secret key. Billed per use.",
      grok: "In the xAI console, choose Create API key. Billed per use.",
    };
    st.keyOpen = new Set(["groq"]);   // which key boxes are open (Groq's, to start with)
    function sendKey(p, input) {
      const R = (st.brain.providers || {})[p] || {};
      if (R.busy) return;   // one check at a time (Enter twice doesn't send it twice)
      const v = (input.value || "").trim();
      if (!v) { input.focus(); return; }
      input.value = "";   // the key doesn't stay in the page: Python saves it privately and checks it
      R.busy = "checking"; R.result = null; paintBrain();
      cmd(`lumen:onboard:key:${p}:` + JSON.stringify(v));
    }
    page.addEventListener("click", (e) => {
      if (st.i !== S.brain) return;
      const b = e.target.closest("[data-c], [data-path], [data-open], [data-send], [data-get]"); if (!b || b.disabled) return;
      if (b.dataset.path !== undefined) {   // a path, or "Change" (data-path="": the four paths again, yours in focus)
        const was = st.path;
        st.path = b.dataset.path; paintBrain();
        if (!st.path) { const c = page.querySelector(`[data-path="${was}"]`); if (c) c.focus({ preventScroll: true }); }
        return;
      }
      if (b.dataset.get) { cmd("lumen:onboard:brain:get:" + b.dataset.get); const i = page.querySelector(`.ob-keyin[data-p="${b.dataset.get}"]`); if (i) i.focus(); return; }
      if (b.dataset.open) {   // "Add Gemini": its key box opens right here
        const p = b.dataset.open;
        st.keyOpen.has(p) ? st.keyOpen.delete(p) : st.keyOpen.add(p);
        paintBrain();
        const i = page.querySelector(`.ob-keyin[data-p="${p}"]`); if (i) i.focus();
        return;
      }
      if (b.dataset.send) { sendKey(b.dataset.send, page.querySelector(`.ob-keyin[data-p="${b.dataset.send}"]`)); return; }
      if (b.dataset.c === "backup") {   // the two other free services, and why a second key helps
        st.backup = true; paintBrain();
        const f = page.querySelector('#ob-brainx [data-open="gemini"]'); if (f) f.focus({ preventScroll: true });
        return;
      }
      const c = b.dataset.c, plan = (st.brain.providers || {}).chatgpt_plan || {};
      if (c === "plan" || c === "allow") { plan.busy = "opening"; plan.result = null; paintBrain(); cmd("lumen:onboard:brain:" + (c === "plan" ? "signin" : "allow")); }
      else if (c === "orsignin") cmd("lumen:onboard:brain:orsignin");
      else if (c === "connectapps") cmd("lumen:onboard:profile:connect");   // Profile opens over the tour, which stays open
      else if (c === "local" || c === "getlocal") cmd("lumen:onboard:brain:" + c);
      else if (c === "copypull") { cmd("lumen:onboard:brain:copypull"); b.textContent = "Copied"; setTimeout(() => { if (b.isConnected) b.textContent = "Copy"; }, 1600); }
      else if (c === "cancel" || c === "copy" || c === "again") {
        cmd("lumen:onboard:brain:" + c);
        if (c === "copy") { b.textContent = "Copied"; setTimeout(() => { if (b.isConnected) b.textContent = "Copy link"; }, 1600); }
      }
    });
    page.addEventListener("keydown", (e) => {   // Enter in a key box checks it (in an empty one, it moves on)
      const i = e.target.closest && e.target.closest(".ob-keyin");
      if (i && e.key === "Enter") { e.preventDefault(); e.stopPropagation(); if (i.value.trim()) sendKey(i.dataset.p, i); else go(1); }
    });
    function paintBrain() {
      const box = page.querySelector("#ob-brain"), x = page.querySelector("#ob-brainx");
      if (!box || !x) return;
      const was = document.activeElement, inside = !!was && (box.contains(was) || x.contains(was));
      const s = st.brain || {}, P = s.providers || {}, R = (p) => P[p] || {};
      const plan = R("chatgpt_plan"), local = R("local"), pst = plan.state || {};
      const works = (p) => ["ready", "limited"].includes((R(p).state || {}).state);
      const mark = (on) => (on ? '<svg class="ob-tick" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="M3.2 8.6l3.1 3.1 6.5-7.4" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"/></svg>' : "");
      const busyAny = Object.keys(P).some((p) => ["checking", "scanning", "opening"].includes(R(p).busy));
      // once a path is picked, the four cards fold into one line (its name and Change), so its guide has the room
      const picked = PATHS.find(([k]) => k === st.path);
      const html = picked ? `<div class="ob-picked"><b>${picked[1]}</b>${mark(s.ready && PATH[s.chosen] === picked[0])}<span aria-hidden="true">·</span><button type="button" class="ob-link" data-path="" aria-label="Change how ${BUDDY()} gets AI">Change</button></div>`
        : PATHS.map(([k, t, sub]) => `<button type="button" class="ob-choice${st.path === k ? " on" : ""}" data-path="${k}" aria-pressed="${st.path === k}">
          <b>${t}${mark(s.ready && PATH[s.chosen] === k)}</b><span>${sub}</span></button>`).join("");
      if (box._h !== html) { box.innerHTML = html; box._h = html; box.classList.toggle("ob-one", !!picked); }
      const spin = (t) => `<div class="ob-stat ob-busy" role="status"><span class="ob-spin" aria-hidden="true"></span>${t}</div>`;
      // (the same messages as Profile's, minus "check it in Profile": here, you just paste it again)
      const NEXT = { auth: "Copy it again and paste it here.", busy: "Try again in a minute, or add another free key.",
        network: "Check your connection and try again.", other: "Try again, or pick another option above." };
      const bad = (r) => {
        if (!(r && r.result && r.result.ok === false && r.result.text)) return "";
        let t = r.result.text.replace(/[^.]*\bProfile\b[^.]*\.?/g, "").replace(/\s+\u2014\s*$/, "").trim();   // (Profile isn't here)
        const next = NEXT[r.result.kind] || (t ? "" : NEXT.other);
        return `<div class="ob-stat bad" role="status">${esc(t)}${t && next ? " " : ""}${next}</div>`;
      };
      const ready = s.ready ? `<div class="ob-stat ok" role="status">Ready · ${BUDDY()} is using ${esc(s.label || "its new AI")}.</div>` : "";
      // one service's key: a status line, or a box to paste it in (with where to get one)
      const keyRow = (p, opt = {}) => {
        const r = R(p), failed = !!(r.result && r.result.ok === false), ok = works(p) && !failed && !r.busy;
        const open = st.keyOpen.has(p) || opt.open || failed;
        const head = `<div class="ob-kh"><b>${KNAME[p]}</b>${ok ? `<span class="ob-ok">${mark(true)}Works</span>` : ""}
          ${!ok && !open ? `<button type="button" class="ob-link" data-open="${p}">${opt.add || "Add key"}</button>` : ""}</div>`;
        if (ok || !open) return `<div class="ob-krow${ok ? " ok" : ""}">${head}</div>`;
        const status = r.busy === "checking" ? spin(`Checking your ${KNAME[p]} key…`) : bad(r);
        return `<div class="ob-krow open">${head}<p class="ob-how sm">${KHOW[p]}</p>
          <div class="ob-key"><input class="ob-keyin" data-p="${p}" type="password" placeholder="Paste your ${KNAME[p]} key" aria-label="${KNAME[p]} key" autocomplete="off" spellcheck="false">
            <button type="button" class="ob-btn pri" data-send="${p}" aria-label="Check your ${KNAME[p]} key"${r.busy ? " disabled" : ""}>Check</button>
            <button type="button" class="ob-btn" data-get="${p}" aria-label="Get a ${KNAME[p]} key (opens your browser)">Get a key ↗</button></div>${status}${opt.extra || ""}</div>`;
      };
      let h = "";
      if (!st.path) h = `<p class="ob-how">Not sure? <b>Free</b> is the place to start: it takes about a minute.</p>`;
      else if (st.path === "free") {
        // Groq first; the other two free services only when you ask for a backup (or already have one going)
        const orr = R("openrouter");
        const backup = st.backup || ["gemini", "openrouter"].some((p) => works(p) || R(p).busy || st.keyOpen.has(p) || (R(p).result && R(p).result.ok === false));
        h = `<p class="ob-how"><b>Groq</b> is free for everyone and quick. Get a key, paste it here and it's checked right away.</p>`
          + keyRow("groq", { open: true })
          + (!backup ? `<div class="ob-links ob-more"><button type="button" class="ob-link" data-c="backup">Add a backup free key (optional)</button></div>`
            : `<div class="ob-tip">Each free service has a daily limit. With a second key, ${BUDDY()} switches when one runs out.</div>`
              + keyRow("gemini", { add: "Add a Gemini key" })
              + keyRow("openrouter", { add: "Add an OpenRouter key", extra: `<div class="ob-links"><button type="button" class="ob-link" data-c="orsignin">Or sign in with OpenRouter instead</button></div>` }));
        if (orr.busy === "opening" || orr.busy === "waiting") h += spin("Finish signing in to OpenRouter in your browser.")
          + `<div class="ob-links"><button type="button" class="ob-link" data-c="again">Open the page again</button><span aria-hidden="true">·</span><button type="button" class="ob-link" data-c="copy">Copy link</button><span aria-hidden="true">·</span><button type="button" class="ob-link" data-c="cancel">Cancel</button></div>`;
      } else if (st.path === "plan") {
        const off = pst.detail === "Plan use off";
        h = `<p class="ob-how">Sign in with your ChatGPT account (Go, Plus, Pro or Business). ${BUDDY()} uses your plan, so there's no key and no extra cost.</p>`;
        if (plan.busy === "opening") h += spin("Opening ChatGPT…");
        else if (plan.busy === "waiting") h += spin("Finish signing in in your browser.")
          + `<div class="ob-links"><button type="button" class="ob-link" data-c="again">Open the page again</button><span aria-hidden="true">·</span><button type="button" class="ob-link" data-c="copy">Copy link</button><span aria-hidden="true">·</span><button type="button" class="ob-link" data-c="cancel">Cancel</button></div>`;
        else if (plan.busy === "checking") h += spin("Checking your ChatGPT plan…");
        else h += `<div class="ob-acts"><button type="button" class="ob-btn pri ob-dark" data-c="${off ? "allow" : "plan"}"${busyAny ? " disabled" : ""}>${off ? "Allow plan use" : "Continue with ChatGPT"}${mark(plan.chosen && s.ready)}</button></div>` + bad(plan);
      } else if (st.path === "local") {
        h = `<p class="ob-how">This one isn't a website: you install a free app, <b>Ollama</b> (or LM Studio), and download an AI model into it. The model then runs <b>on your own computer</b>, so nothing you ask leaves it. Free, but slower, and best with 8 GB of memory or more.</p>
          <div class="ob-acts"><button type="button" class="ob-btn pri" data-c="local"${busyAny ? " disabled" : ""}>${works("local") ? "Look again" : "Look for it"}${mark(local.chosen && s.ready)}</button>
          <button type="button" class="ob-btn" data-c="getlocal">Get Ollama ↗</button></div>`;
        if (local.busy === "scanning") h += spin("Looking on this computer…");
        else if (works("local")) h += `<div class="ob-stat ok">${esc((local.state || {}).detail || "Found")}</div>`;
        else if ((local.state || {}).detail && (local.state || {}).detail !== "Not checked") {
          // found Ollama without a model, or nothing running: the one command that gets a model, then Look again
          h += `<div class="ob-stat" role="status">${esc(local.state.detail)}.</div>`
            + `<p class="ob-how sm">With Ollama installed, open Terminal (Command Prompt on Windows), run this, then press Look again:</p>
              <div class="ob-cmd"><code>${esc(s.ollamaPull || "ollama pull qwen3")}</code><button type="button" class="ob-btn sm" data-c="copypull">Copy</button></div>`;
        }
      } else {
        h = `<p class="ob-how">A developer key, billed per use. It's checked as soon as you paste it.</p>`
          + keyRow("claude", { add: "Add a Claude key" }) + keyRow("chatgpt", { add: "Add an OpenAI key" }) + keyRow("grok", { add: "Add a Grok key" })
          // a Claude plan can't run the assistant, but any AI app on the computer can use Anki (Profile, Connect AI apps)
          + `<p class="ob-how sm ob-claude">Pay for Claude Pro or Max? A plan can't run ${BUDDY()} (Anthropic only allows a developer key), but the Claude app can use Anki through Lumen: turn on <button type="button" class="ob-link" data-c="connectapps">Connect AI apps</button>.</p>`;
      }
      h = ready + h;
      let restored = false;
      if (x._h !== h) {
        // what you've typed (and where) survives the re-draw; nothing is kept once it's sent
        const typed = {}, f = was && was.classList && was.classList.contains("ob-keyin") ? was.dataset.p : "";
        x.querySelectorAll(".ob-keyin").forEach((i) => { if (i.value) typed[i.dataset.p] = i.value; });
        x.innerHTML = h; x._h = h;
        x.querySelectorAll(".ob-keyin").forEach((i) => { if (typed[i.dataset.p]) i.value = typed[i.dataset.p]; });
        if (f) { const i = x.querySelector(`.ob-keyin[data-p="${f}"]`); if (i) { i.focus({ preventScroll: true }); restored = true; } }
      }
      x.classList.toggle("dk", getComputedStyle(document.documentElement).colorScheme === "dark");
      if (inside && !restored && (!was.isConnected || was.disabled)) {   // the focused control was re-drawn: stay in this step
        const ds = was.dataset || {};
        const same = (ds.path && box.querySelector(`[data-path="${ds.path}"]`))
          || (ds.send && (x.querySelector(`.ob-keyin[data-p="${ds.send}"]`) || x.querySelector(`[data-send="${ds.send}"]`)))
          || (ds.open && x.querySelector(`.ob-keyin[data-p="${ds.open}"]`));
        x.tabIndex = -1;
        (same || x.querySelector("input, button:not([disabled])") || box.querySelector("button:not([disabled])") || x).focus({ preventScroll: true });
      }
    }
    window.lumenOnboardBrain = (v) => {
      st.brain = v || {};
      if (v && v.openRow) { st.path = PATH[v.openRow] || st.path; st.keyOpen.add(v.openRow); }   // a key that belonged in another box
      if (st.i === S.brain) paintBrain();
    };

    // the Explain step: tick the sites you use; the first is your main one; sign in to Claude / ChatGPT here
    // (OpenEvidence: Open shows its page beside the tour, with its own sign-in)
    function saveSites() { cmd("lumen:onboard:sites:" + JSON.stringify({ sites: st.sites, primary: st.primary })); }
    function paintSites() {
      const el = page.querySelector("#ob-sites"), x = page.querySelector("#ob-sitex"); if (!el) return;
      const was = document.activeElement, key = was && el.contains(was) ? (was.dataset.site ? `[data-site="${was.dataset.site}"]` : was.dataset.main ? `[data-main="${was.dataset.main}"]` : was.dataset.in ? `[data-site="${was.dataset.in}"]` : "") : "";
      const tick = '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M3.2 8.6l3.1 3.1 6.5-7.4" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"/></svg>';
      const h = ORDER.map((k) => {
        const on = st.sites.includes(k), main = on && st.primary === k, signed = k === "google" || st.signed[k];
        const right = !on ? "" : (k === "google" ? ""
          : OWN.has(k) ? `<button type="button" class="ob-btn sm" data-in="${k}" title="Opens ${SITE[k][0]} beside the tour, where you can sign in" aria-label="Open ${SITE[k][0]}">Open</button>`
          : signed ? `<span class="ob-sig ok">${tick}Signed in</span>` : `<button type="button" class="ob-btn sm" data-in="${k}" aria-label="Sign in to ${SITE[k][0]}">Sign in</button>`)
          + (main ? `<span class="ob-main">Main</span>` : `<button type="button" class="ob-link" data-main="${k}" aria-label="Make ${SITE[k][0]} your main site">Make main</button>`);
        return `<div class="ob-site${on ? " on" : ""}"><button type="button" class="ob-pick" data-site="${k}" aria-pressed="${on}">
            <span class="ob-box" aria-hidden="true">${on ? tick : ""}</span><span class="ob-sn"><b>${SITE[k][0]}</b><small>${SITE[k][1]}</small></span></button>
          <span class="ob-sr">${right}</span></div>`;
      }).join("");
      if (el._h !== h) {
        el.innerHTML = h; el._h = h;
        const f = key && el.querySelector(key); if (f) f.focus({ preventScroll: true });
      }
      const waiting = st.sites.filter((k) => k !== "google" && !OWN.has(k) && !st.signed[k]).map((k) => SITE[k][0]);
      const own = st.sites.filter((k) => OWN.has(k)).map((k) => SITE[k][0]);
      const ownLine = own.length ? ` ${own.join(" and ")} asks you to sign in on its own page.` : "";
      if (x) x.textContent = !st.sites.length ? "" : waiting.length ? `Sign in to ${waiting.join(" and ")} now, or Explain will ask the first time you use it.${ownLine}` : `All set.${ownLine}`;
      if (x) x.classList.toggle("ok", !!st.sites.length && !waiting.length);
    }
    page.addEventListener("click", (e) => {
      if (st.i !== S.sites) return;
      const p = e.target.closest("[data-site]"), m = e.target.closest("[data-main]"), n = e.target.closest("[data-in]");
      if (p) {
        const k = p.dataset.site, on = !st.sites.includes(k);
        st.sites = ORDER.filter((x) => (x === k ? on : st.sites.includes(x)));
        if (!st.sites.includes(st.primary)) st.primary = on && !st.primary ? k : st.sites[0] || "";
        paintSites();
        if (st.sites.length) saveSites();
      } else if (m) { st.primary = m.dataset.main; paintSites(); saveSites(); }
      else if (n) cmd("lumen:onboard:signin:" + n.dataset.in);   // its sign-in page opens beside the tour
    });
    window.lumenOnboardSites = (v) => {
      st.signed = (v && v.signed) || {};
      if (v && v.picked && !st.sites.length) { st.sites = (v.sites || []).slice(); st.primary = v.primary; }
      if (st.i === S.sites) paintSites();
    };

    // the look step: one tap applies it, live, behind the tour (Python switches the page's look in place)
    function paintLooks() {
      const el = page.querySelector("#ob-looks"); if (!el) return;
      const tile = (k, label, style, extra = "") => `<button type="button" class="ob-look${st.theme === k ? " on" : ""}${extra}" data-t="${k}" role="radio" aria-checked="${st.theme === k}"${CREDIT[k] ? ` title="${esc(CREDIT[k])}"` : ""}>
          <span class="ob-lk" style="${style}" aria-hidden="true"></span><span class="ob-lkn">${esc(label)}</span></button>`;
      const pics = Object.entries(LK.builtin || {}).map(([k, u]) => tile(k, NAMES[k] || k, `background-image:url('${esc(u)}')`, " pic"));
      const own = st.own ? [tile("custom", NAMES.custom, `background-image:url('${esc(st.own)}')`, " pic")] : [];
      const flat = FLAT.map(([k, bg, ac]) => tile(k, NAMES[k] || k, `background:linear-gradient(135deg, ${bg} 0 50%, ${ac} 50% 100%)`));
      // (labels short enough for a tile: one photo of your own at a time, so a new one replaces it)
      const add = `<button type="button" class="ob-look add" data-up="1"><span class="ob-lk" aria-hidden="true"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg></span><span class="ob-lkn">${st.own ? "New photo…" : "Add a photo…"}</span></button>`;
      el.innerHTML = pics.concat(own, flat).join("") + add;
      rove(el);
    }
    page.addEventListener("click", (e) => {
      if (st.i !== S.look) return;
      const up = e.target.closest("[data-up]"), b = e.target.closest(".ob-look[data-t]");
      if (up) { up.classList.add("busy"); cmd("lumen:onboard:look:upload"); return; }
      if (!b || b.dataset.t === st.theme) return;
      st.theme = b.dataset.t;
      page.querySelectorAll(".ob-look[data-t]").forEach((x) => { const on = x === b; x.classList.toggle("on", on); x.setAttribute("aria-checked", on); });
      rove(page.querySelector("#ob-looks"));
      if (!reduce) b.querySelector(".ob-lk").animate([{ transform: "scale(.92)" }, { transform: "scale(1.04)" }, { transform: "none" }], { duration: ms(380), easing: "cubic-bezier(.3,.7,.3,1.2)" });
      cmd("lumen:onboard:look:" + st.theme);
    });
    // after a photo is chosen (or the chooser closed): its tile, selected
    window.lumenOnboardLook = (v) => {
      if (v && v.own) { st.own = v.own; st.theme = "custom"; }
      if (st.i === S.look) paintLooks();
    };


    // where the keyboard starts on each step: the first field, or the choice already made (your assistant, your
    // theme, your AI path), otherwise the main button. (Not a site or a resource: Enter on one would untick it.)
    function focusStep() {
      const f = page.querySelector("input:not([disabled]), #ob-av button.on, .ob-look.on, .ob-paths .ob-choice.on");
      (f || next).focus({ preventScroll: true });
    }
    function show(dir) {
      page.innerHTML = STEPS[st.i]();
      body.scrollTop = 0;   // (each step starts at its top, whatever the last one was scrolled to)
      wire();
      edges();
      const last = st.i === STEPS.length - 1;
      root.querySelectorAll(".ob-dots i").forEach((x, k) => x.classList.toggle("on", k === st.i));
      back.style.visibility = st.i ? "visible" : "hidden";
      next.textContent = st.i === 0 ? "Get started" : last ? (d.coach ? "Show me around" : "Done") : "Continue";
      later.hidden = !(last && d.coach);
      skip.style.visibility = last ? "hidden" : "";   // (the last step has its own ways out)
      root.classList.toggle("ob-small", st.i > 0);   // after the welcome, a smaller seat for your assistant: more room
      root.classList.toggle("ob-see", st.i === S.look);   // the scrim lifts so the theme you pick shows behind
      cmd("lumen:onboard:dim:" + (st.i === S.look ? "see" : "on"));   // (the top and bottom bars dim, and lift, with it)
      // the welcome and the last step are short: their words sit in the middle of the sheet, not at its top
      page.classList.toggle("ob-mid", st.i === S.hello || st.i === S.done);
      if (docked && window.lumenMascot) requestAnimationFrame(() => { if (docked) lumenMascot.follow(); });   // it stays in its seat
      if (dir) said.textContent = `Step ${st.i + 1} of ${STEPS.length}: ${(page.querySelector("h1") || {}).textContent || ""}`;
      focusStep();
      if (reduce || !dir) return;
      // forward slides in from the right, back from the left (same path both ways). The sheet keeps one height,
      // so only the page moves and the footer stays put. It starts at 0.6, not 0: on a busy computer the first
      // frame of the slide can come late, and until then the step would look empty.
      page.animate([{ opacity: 0.6, transform: `translateX(${dir * 28}px)` }, { opacity: 1, transform: "none" }], { duration: ms(380), easing: "cubic-bezier(.2,.8,.2,1)" });
    }
    function go(delta) {
      if (st.i === S.brain && delta > 0) page.querySelectorAll(".ob-keyin").forEach((i) => { if (i.value.trim()) sendKey(i.dataset.p, i); });
      if (st.i === S.sites && delta > 0 && !st.sites.length) {   // the one thing the tour asks you to choose
        const x = page.querySelector("#ob-sitex");
        if (x) { x.textContent = "Pick at least one site."; x.classList.remove("ok"); }
        const el = page.querySelector("#ob-sites");
        if (el && !reduce) el.animate([{ transform: "none" }, { transform: "translateX(-6px)" }, { transform: "translateX(5px)" }, { transform: "none" }], { duration: ms(320), easing: "ease-out" });
        return;
      }
      if (st.i === S.sites && delta > 0) saveSites();   // what you see ticked is what you get (Google, if you changed nothing)
      if (st.i === S.you && delta > 0) cmd("lumen:onboard:save:" + JSON.stringify({ name: st.name, resources: [...st.mine] }));
      if (st.i + delta >= STEPS.length) return finish(d.coach ? "coach" : "done");
      st.i = Math.max(0, st.i + delta); show(delta);
    }
    // Skip or Esc: your assistant says once per launch where the tour is (each launch is a new page origin)
    function hint() {
      let seen = false;
      try { seen = sessionStorage.getItem("lumen.ob.hint") === "1"; sessionStorage.setItem("lumen.ob.hint", "1"); }
      catch (e) { seen = !!window.lumenObHinted; window.lumenObHinted = true; }
      if (!seen && window.lumenMascot && lumenMascot.speak) setTimeout(() => lumenMascot.speak(`Set up later from Tools → Lumen → Welcome tour, or press ${K} and type “welcome tour”.`), ms(700));
    }
    // how: "coach" (Show me around), "done" (Done, or Not now), "skip" (Skip or Esc), "profile" (a Profile link)
    function finish(how) {
      cmd("lumen:onboard:done");
      window.lumenOnboardBrain = window.lumenOnboardSites = window.lumenOnboardLook = null;
      document.removeEventListener("keydown", key, true);
      bodyObs.disconnect(); if (barObs) barObs.disconnect();
      root.removeAttribute("id");   // leaving: the tour (or the look around) can open straight away
      const M2 = window.lumenMascot;
      if (how === "coach" && d.coach && window.lumenCoach) {
        // your assistant goes straight from this sheet's seat into the look around (which celebrates at its end)
        // (what the tour just set up, not what was there when it opened: its AI, and whether the theme picked here
        // has a picture behind your cards, for the Focus sentence. Your own photo is always one.)
        lumenCoach(Object.assign({}, d.coach, { name: st.avName || d.coach.name, brain: !!(st.brain && st.brain.ready) || d.coach.brain,
          pic: st.theme === "custom" || Object.prototype.hasOwnProperty.call(LK.builtin || {}, st.theme), skipIntro: true, docked }));
      } else {
        if (docked && M2) M2.undock();
        if (how === "skip") hint();
        else if (how !== "profile" && M2 && M2.react) setTimeout(() => M2.react("celebrate", null, { asked: true }), ms(500));
      }
      if (reduce) return root.remove();
      // out the way it came in, from where it is now (the scrim may be lifted on the theme step)
      root.style.pointerEvents = "none";
      setTimeout(() => root.remove(), ms(260) + 150);
      scrim.animate([{ opacity: getComputedStyle(scrim).opacity }, { opacity: 0 }], { duration: ms(260), fill: "forwards" });
      sheet.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateY(18px) scale(.97)" }],
        { duration: ms(260), easing: "ease-in", fill: "forwards" }).onfinish = () => root.remove();
    }
    // the keyboard stays in the sheet while it's open (Tab and Shift+Tab go round)
    const tabbable = () => [...sheet.querySelectorAll("button, a[href], input")]
      .filter((x) => !x.disabled && !x.hidden && x.tabIndex >= 0 && x.getClientRects().length && getComputedStyle(x).visibility !== "hidden");
    function key(e) {
      const t = e.target, radio = t.getAttribute && t.getAttribute("role") === "radio" && t.closest('[role="radiogroup"]');
      // keys meant for something else on screen (the ⌘K bar, your assistant's chat) aren't the tour's
      if (aside || (t && t !== document.body && t !== document.documentElement && !root.contains(t))) return;
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); finish(st.i === S.done ? "done" : "skip"); }
      else if (e.key === "Enter" && ((radio && t.getAttribute("aria-checked") === "true")   // (the choice already made: Enter goes on, like a default button)
          || (!(t.tagName === "INPUT" && st.i === S.brain) && !(t.closest && t.closest(".ob-sheet button, .ob-sheet a"))))) { e.preventDefault(); go(1); }
      else if (radio && /^Arrow(Left|Right|Up|Down)$/.test(e.key)) {
        const r = [...radio.querySelectorAll('[role="radio"]')], n = r[(r.indexOf(t) + (/Right|Down/.test(e.key) ? 1 : -1) + r.length) % r.length];
        e.preventDefault(); n.focus(); n.click();
      }
      else if (e.key === "Tab") {
        const f = tabbable(), at = f.indexOf(document.activeElement);
        if (!f.length) return;
        if (e.shiftKey ? at <= 0 : at < 0 || at === f.length - 1) { e.preventDefault(); f[e.shiftKey ? f.length - 1 : 0].focus(); }
      }
    }
    document.addEventListener("keydown", key, true);
    // ⌘K opens its bar over the page: the tour steps aside while it's open (the bar takes your assistant into its
    // own seat, and the keyboard), then comes back on the same step
    let aside = false, barObs = null;
    const barOpen = () => { const b = document.querySelector(".as-root.on"); return !!b && b.style.pointerEvents !== "none"; };   // (closing: clicks already fall through)
    function sideStep() {
      const open = barOpen();
      if (open === aside || !root.id) return;
      aside = open;
      root.classList.toggle("aside", open);
      root.inert = open;   // (out of the keyboard's way and a screen reader's while it's aside)
      if (open) { docked = false; return; }   // (the bar has your assistant now: not ours to undock)
      if (M) docked = !!M.dock(seat);   // back into the sheet's seat
      // (and the keyboard: again a frame later if the sheet wasn't focusable yet, reduced motion's 1 ms fade)
      focusStep();
      if (!sheet.contains(document.activeElement)) requestAnimationFrame(() => { if (!aside && root.id) focusStep(); });
    }
    function watchBar() {
      const b = document.querySelector(".as-root");
      if (b && !barObs) { barObs = new MutationObserver(sideStep); barObs.observe(b, { attributes: true, attributeFilter: ["class", "style"] }); }
      sideStep();
    }
    const bodyObs = new MutationObserver(watchBar);   // (the bar is built the first time it opens)
    bodyObs.observe(document.body, { childList: true });
    watchBar();
    next.onclick = () => go(1);
    back.onclick = () => go(-1);
    later.onclick = () => { finish("done"); send("lumen:coach:done"); };   // Not now: the look around isn't offered again
    skip.onclick = () => finish("skip");
    show(0);
  };
})();
