/* Profile page. Every change saves immediately (no Save button). */
(function () {
function boot() {
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  let d = null, savedTimer = 0;

  function save(upd) {
    lumenCmd("lumen:profile:save:" + JSON.stringify(upd));
    const ss = document.querySelectorAll(".saved");
    ss.forEach((s) => s.classList.add("on")); clearTimeout(savedTimer); savedTimer = setTimeout(() => ss.forEach((s) => s.classList.remove("on")), 1200);
    setTimeout(summaries, 0);
  }

  /* ---------------- views (Profile · Customize) and drop-down sections ---------------- */
  const reduce = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  const OPEN_KEY = "lumen.profile.open";
  let view = "profile", tabs = null;
  const openSet = () => { try { return new Set(JSON.parse(localStorage.getItem(OPEN_KEY) || "[]")); } catch (e) { return new Set(); } };
  const keepOpen = (id, on) => { try { const o = openSet(); on ? o.add(id) : o.delete(id); localStorage.setItem(OPEN_KEY, JSON.stringify([...o])); } catch (e) {} };
  function setView(v, tell) {
    view = v === "customize" ? "customize" : "profile";
    document.querySelectorAll("[data-view]").forEach((el) => { el.hidden = el.dataset.view !== view; });
    if (tabs) tabs.set(view);
    if (tell) lumenCmd("lumen:profile:view:" + view);   // the window's tab follows
    scrollTo(0, 0);
  }
  function openSec(id, on, animate = true) {
    const sec = document.getElementById("sec-" + id); if (!sec) return;
    const h = sec.querySelector(".sec-h"), b = sec.querySelector(".sec-b");
    const opening = on === undefined ? h.getAttribute("aria-expanded") !== "true" : on;
    h.setAttribute("aria-expanded", String(opening)); sec.classList.toggle("open", opening);
    keepOpen(id, opening);
    if (b._a) { b._a.onfinish = null; b._a.cancel(); b._a = null; }
    const from = b.hidden ? 0 : b.getBoundingClientRect().height;
    b.hidden = false;
    if (!animate || reduce()) { b.hidden = !opening; b.style.height = ""; return; }
    const to = opening ? b.scrollHeight : 0;
    b.style.overflow = "hidden";
    b._a = b.animate([{ height: from + "px", opacity: opening ? 0.4 : 1 }, { height: to + "px", opacity: opening ? 1 : 0 }],
      { duration: (window.lumenMs || ((x) => x))(opening ? 320 : 240), easing: "cubic-bezier(.2,.8,.2,1)" });
    b._a.onfinish = () => { b._a = null; b.style.overflow = ""; if (!opening) b.hidden = true; };
  }
  // the one-line summary each closed section shows
  function summaries() {
    if (!d) return;
    const put = (id, t) => { const el = document.getElementById("sum-" + id); if (el) el.textContent = t; };
    const p = d.profile, bn = (document.querySelector(".bn") || {}).textContent || "Your assistant";
    put("you", [p.name, `${d.goal} a day`, (p.resources || []).slice(0, 2).join(", ")].filter(Boolean).join(" · "));
    put("buddy", [bn, { lively: "Lively", balanced: "Balanced", quiet: "Quiet" }[d.persona] || "",
      d.focus ? "Focus on" : d.talkEvery ? `talks every ${d.talkEvery}` : "quiet in reviews"].filter(Boolean).join(" · "));
    const b = d.brain || {}, pr = b.providers || {}, c = b.chosen && pr[b.chosen];
    put("brain", c ? `${c.label} · ${c.state && c.state.state === "ready" ? "Ready" : (c.state && c.state.detail) || ""}` : "Not set up");
    const ex = d.explain || {}, names = { claude: "Claude", chatgpt: "ChatGPT", google: "Google", openevidence: "OpenEvidence" };
    put("explain", (ex.sites || []).map((x) => names[x] + (x === ex.primary && (ex.sites || []).length > 1 ? " (main)" : "")).join(" · ") || "No sites");
    const THEME = { pines: "Misty pines", system: "Follow Anki", glass: "Glass", midnight: "Midnight", sakura: "Sakura", forest: "Forest", fjord: "Fjord", ember: "Ember", custom: "Your picture" };
    put("look", [d.look !== "lumen" ? Object.fromEntries(LOOKS)[d.look] : "",   // (the look's short name, outside Lumen's look)
      THEME[d.theme] || "", { relaxed: "relaxed motion", standard: "standard motion", snappy: "snappy motion" }[d.motion] || ""].filter(Boolean).join(" · "));
    const n = Object.values(d.widgets || {}).filter(Boolean).length;
    put("home", `${n} card${n === 1 ? "" : "s"} shown`);
    put("study", [d.progress ? "progress bar" : "card counts", d.yieldBadge ? "yield shown" : "",
      ...(d.focus ? ["Focus on"] : [d.moments ? "moments on" : "", d.games ? "games on" : ""])].filter(Boolean).join(" · "));
    put("timer", d.pomo ? `${ps.work}-minute blocks` : "Off");
    put("remote", (d.remote && d.remote.summary) || "Off");
    const cn = d.connect || {};
    put("connect", !cn.on ? "Off" : ["On", cn.changes ? "can make changes" : "can look", cn.last && cn.last.label].filter(Boolean).join(" · "));
    const u = d.updates || {};
    put("updates", u.checking ? "Checking…" : u.found ? (u.foundVersion ? `Lumen ${u.foundVersion} is available` : "An update is available") : `Lumen ${u.version || ""}`);
  }
  let ps = null, K = "Ctrl+K";   // (K: the Cmd+K bar's key, as this keyboard shows it)
  const P = (k, v) => { d.profile[k] = v; save({ profile: { [k]: v } }); hero(); };

  // your picture: the emoji you chose, or the first letter of your name
  const EMOJI = ["🩺", "🧠", "🫀", "🫁", "🦴", "💊", "🧬", "🔬", "🧪", "📚", "📖", "✏️", "🎓", "⭐️", "🔥", "⚡️", "🌱", "🌸", "🌊", "🌙",
    "☀️", "🍀", "🦊", "🐼", "🐨", "🐯", "🦁", "🐸", "🐙", "🦉", "🐝", "🦋", "🍎", "☕️", "🍵", "🎧", "🎯", "🚀", "💪", "😎"];
  function hero() {
    const el = document.getElementById("me-av"); if (!el) return;
    const p = d.profile, em = (p.emoji || "").trim(), nm = (p.name || "").trim();
    el.textContent = em || (nm ? [...nm][0].toUpperCase() : "");   // (a whole character, even outside the BMP)
    el.classList.toggle("emoji", !!em); el.classList.toggle("empty", !em && !nm);
  }
  function emojiPicker() {
    const btn = document.getElementById("me-av");
    let pop = document.getElementById("me-pop");
    if (pop) { pop._close ? pop._close(false) : pop.remove(); return; }
    pop = document.createElement("div");
    pop.id = "me-pop"; pop.className = "me-pop"; pop.setAttribute("role", "dialog"); pop.setAttribute("aria-label", "Choose a profile picture");
    const cur = (d.profile.emoji || "").trim(), nm = (d.profile.name || "").trim();
    pop.innerHTML = `<div class="me-pop-g">${EMOJI.map((e) => `<button type="button" data-e="${e}" class="${e === cur ? "on" : ""}" aria-label="${e}">${e}</button>`).join("")}</div>
      <button type="button" class="me-pop-letter${cur ? "" : " on"}" data-e="">${nm ? `<span class="me-l">${esc([...nm][0].toUpperCase())}</span>Use my first letter` : "No picture"}</button>`;
    document.body.appendChild(pop);
    const r = btn.getBoundingClientRect();
    pop.style.top = r.bottom + 8 + scrollY + "px"; pop.style.left = Math.max(12, r.left + scrollX) + "px";
    pop.style.transformOrigin = "top left";   // grows from the circle
    if (!reduce()) pop.animate([{ opacity: 0, transform: "scale(.92)" }, { opacity: 1, transform: "none" }], { duration: (window.lumenMs || ((x) => x))(260), easing: "cubic-bezier(.2,.9,.3,1)" });
    const close = (back) => { pop.remove(); document.removeEventListener("pointerdown", away, true); document.removeEventListener("keydown", keys, true); if (back) btn.focus(); };
    const away = (e) => { if (!pop.contains(e.target) && e.target !== btn) close(false); };
    const keys = (e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(true); } };
    pop._close = close;
    document.addEventListener("pointerdown", away, true);
    document.addEventListener("keydown", keys, true);
    pop.onclick = (e) => {
      const b = e.target.closest("[data-e]"); if (!b) return;
      P("emoji", b.dataset.e);
      const av = document.getElementById("me-av");
      if (!reduce()) av.animate([{ transform: "scale(.85)" }, { transform: "scale(1.06)" }, { transform: "none" }], { duration: 320, easing: "cubic-bezier(.2,.9,.3,1)" });
      close(true);
    };
    (pop.querySelector("button.on") || pop.querySelector("button")).focus({ preventScroll: true });
  }

  function seg(id, options, value, onPick) {
    const el = document.getElementById(id);
    el.innerHTML = options.map(([k, label]) => `<button data-k="${esc(k)}" class="${k === value ? "on" : ""}">${esc(label)}</button>`).join("");
    el.onclick = (e) => {
      const b = e.target.closest("button"); if (!b) return;
      const was = b.classList.contains("on");
      el.querySelectorAll("button").forEach((x) => x.classList.remove("on"));
      // tapping the selected option again clears it (where clearing makes sense)
      if (was && el.dataset.clearable) { onPick(""); return; }
      b.classList.add("on"); onPick(b.dataset.k);
    };
  }

  // while Focus is on, under what it keeps quiet: a note and a way out (focus.py); `back` is where the keyboard goes after
  const FOCUSED = (what, back) => `<div class="fn-w"${d.focus ? "" : " hidden"}><p class="focus-note">Focus is on, so ${what} until you turn it off.
      <button type="button" class="link" data-focus-off="${back}" aria-label="Turn off Focus">Turn off</button></p></div>`;
  const SW = (id, on, label, note) => `<div class="row"><label for="${id}">${label}${note ? `<small>${note}</small>` : ""}</label><label class="switch"><input id="${id}" type="checkbox" ${on ? "checked" : ""}><span></span></label></div>`;
  const WIDGETS = [["today", "Today's goal"], ["streak", "Streak"], ["retention", "Retention"], ["due", "Due tomorrow"], ["time", "Time today"], ["forecast", "Coming up"], ["heatmap", "Activity heatmap"]];
  // the look (Tools → Lumen → Look, util.LOOKS): short names that fit the narrowest window, and what each one does
  const LOOKS = [["lumen", "Lumen's look"], ["tools", "Anki's, with tools"], ["anki", "Anki's only"]];
  const lookNote = (k) => ({
    lumen: "Lumen's look: every screen redesigned in your theme.",
    tools: `Anki's own look, with Lumen's tools: Anki's screens as they are, with ${K}, your assistant and its chat, and Explain, Remote, Focus and the timer in Anki's top bar.`,
    anki: "Anki's own look only: Anki's screens as Anki has them, with no assistant or bar on them. Everything in Tools → Lumen still works.",
  }[k] || "");
  // copy that changes with the look, picked by .wrap's data-look (profile.css .lk-*), so a new look needs no redraw.
  // BAR: the Cmd+K bar, your assistant and the top bar's buttons are there with Lumen's look and with Anki's own look
  // with Lumen's tools; Anki's own look only has none of them, so it says where to go instead.
  const BAR = (bar, none) => `<span class="lk-bar">${bar}</span><span class="lk-none">${none}</span>`;
  const LUMEN_ONLY = (t) => `<span class="lk-lumen">${t}</span>`;   // only Lumen's look draws this
  const BACK = (t = "Comes back with Lumen's look.") => `<span class="lk-off">${t}</span>`;   // (shown outside it)

  // a drop-down section: a header with a one-line summary; open ones are remembered
  const SEC = (view, id, title, body, lead = "") => `
      <section class="sec" id="sec-${id}" data-view="${view}">
        <button type="button" class="sec-h" aria-expanded="false" aria-controls="sec-${id}-b">
          <span class="sec-t" id="sec-${id}-t">${title}</span><span class="sec-s" id="sum-${id}"></span><span class="sec-chev" aria-hidden="true"></span></button>
        <div class="sec-b" id="sec-${id}-b" role="region" aria-labelledby="sec-${id}-t" hidden><div class="sec-in">${lead}${body}</div></div>
      </section>`;

  // Customize > Remote: one row each for the Phone remote and the Physical remote (their settings live in their
  // own windows, so there is one copy of each to keep up to date)
  function paintRemote() {
    const box = document.getElementById("rm-links");
    if (!box) return;
    const rows = (d.remote && d.remote.items) || [];
    // live updates change only each row's status in place, so a focused Open… button keeps the keyboard
    const have = box.querySelectorAll(".rm-link");
    if (have.length && have.length === rows.length && rows.every((r, i) => have[i].dataset.id === r.id)) {
      rows.forEach((r, i) => {
        const cap = have[i].querySelector(".cap");
        if (cap.textContent !== r.status) cap.textContent = r.status;
        cap.classList.toggle("on", !!r.on);
      });
      return;
    }
    box.innerHTML = rows.map((r) => `<div class="row rm-link" data-id="${esc(r.id)}"><label>${r.id === "phone" ? "Phone remote" : "Physical remote"}<small>${esc(r.sub)}</small></label>` +
      `<span class="cap${r.on ? " on" : ""}">${esc(r.status)}</span><button type="button" class="pill" data-rm="${esc(r.id)}" ` +
      `aria-label="Open the ${r.id === "phone" ? "Phone remote" : "Physical remote"} window">Open…</button></div>`).join("");
    box.querySelectorAll("[data-rm]").forEach((b) => { b.onclick = () => lumenCmd("lumen:remote:open:" + b.dataset.rm); });
  }

  // Profile ▸ Updates: your version, what the last check found, and one button (Check Now / Update…)
  function paintUpdates() {
    const u = d.updates || {}, st = document.getElementById("up-status"), b = document.getElementById("up-btn");
    if (!st || !b) return;
    st.textContent = u.status || "";
    b.textContent = u.checking ? "Checking…" : u.found ? "Update…" : "Check Now";
    b.classList.toggle("accent", !!u.found && !u.checking);
    b.disabled = !u.can || !!u.checking;
    b.setAttribute("aria-busy", u.checking ? "true" : "false");
    b.hidden = !u.can;
    const auto = document.getElementById("upauto");
    if (auto) auto.closest(".row").hidden = !u.can;   // nothing to check from (a development folder, or no release page yet)
  }

  function render() {
    const p = d.profile;
    K = d.mac ? "⌘K" : "Ctrl+K";
    ps = d.pomoSettings;
    if (!LOOKS.some(([k]) => k === d.look)) d.look = "lumen";
    document.body.innerHTML = `
    <div class="wrap" data-look="${d.look}">
      <section class="me" data-view="profile" aria-label="You">
        <div class="me-top">
          <button type="button" class="me-av" id="me-av" aria-haspopup="dialog" aria-label="Profile picture: choose an emoji"></button>
          <div class="me-f">
            <input id="name" class="me-name" type="text" placeholder="Your name" value="${esc(p.name)}" autocomplete="off" aria-label="Your name">
            <div class="me-goal"><span>Daily goal</span><div class="stepper"><button id="minus" aria-label="Lower goal">−</button><input id="goal" type="number" min="1" step="10" value="${d.goal}" aria-label="Daily review goal"><button id="plus" aria-label="Raise goal">+</button></div><span>reviews</span></div>
          </div>
        </div>
        <div class="me-res"><label>What you study from<small><span class="bn"></span> looks in these first when it finds cards, tags and decks for you. Mostly your own cards? Choose <b>School or my own decks</b>.</small></label><div class="chips" id="res"></div></div>
      </section>
${SEC("profile", "explain", "Explain", `
      <div class="group">
        <div class="row stack"><label>Your sites<small>Explain opens on your main one every time. Claude and ChatGPT need you signed in first; OpenEvidence shows its own sign-in.</small></label>
          <div class="sites" id="sites" role="group" aria-label="Your Explain sites"></div></div>
        <div class="row stack"><label for="about">About me<small>Starts every question, so answers are pitched at your level.</small></label>
          <input id="about" class="full" type="text" value="${esc(p.about || "")}" placeholder="I'm a medical student." autocomplete="off"></div>
        <div class="row stack"><label>Depth<small id="depth-n"></small></label>
          <div class="depth"><input id="depth" type="range" min="0" max="${d.depths.length - 1}" step="1" aria-label="Depth">
          <div class="depth-l">${d.depths.map(([k, l]) => `<span data-k="${k}">${esc(l)}</span>`).join("")}</div></div></div>
        <div class="row"><label>Sources<small id="src-sum"></small></label><button type="button" class="pill" id="src-edit" aria-expanded="false" aria-controls="src-row">Edit</button></div>
        <div class="row stack" id="src-row" hidden><label for="srcrules">What answers should rely on<small>Added to every question.</small></label>
          <textarea id="srcrules" rows="5" spellcheck="true"></textarea>
          <div class="src-b"><button id="src-reset" type="button">Restore the default</button></div></div>
        ${SW("gphrase", d.gphrase, "Let your assistant word it", "With a quick AI service connected, your assistant tailors each question to the card.")}
        <div class="row stack"><label>Google<small id="gmode-n"></small></label><div class="seg" id="gmode" role="radiogroup" aria-label="Google"></div></div>
        <div class="row stack"><label>Explain panel<small id="panel-n"></small></label><div class="seg" id="panel" role="radiogroup" aria-label="Explain panel"></div></div>
      </div>`, `<div class="group-lead"><b>Explain</b> opens Google, ChatGPT, Claude or OpenEvidence beside your cards, signed in with your own account (no API key), and writes a question about the card for you.</div>`)}
${SEC("profile", "buddy", "Your study assistant", `
      <div class="group">
        <div class="row stack"><label>How it looks<small>Pick one of ${window.LumenAvatars.list.length} looks. ${BAR(`To chat, double-click your assistant or press ${K} anywhere.`,
          "To chat, choose one of the other two looks in Tools → Lumen → Look.")}</small></label>
          <div class="av-grid" id="av-grid"></div></div>
        <div class="row stack"><label for="av-name">Name</label>
          <input id="av-name" class="full" type="text" maxlength="24" autocomplete="off" spellcheck="false"></div>
        ${SW("pip", d.pip, "Show your assistant on every screen", "Off: it stays on your decks page only.")}
        <div class="row stack"><label>Personality<small id="persona-n"></small></label><div class="seg" id="persona" role="radiogroup" aria-label="Personality"></div></div>
        ${SW("focus", d.focus, "Focus", `<span class="bn"></span> stays quiet and no games pop up after a deck${d.theme === "pines" || d.theme === "custom"
          ? LUMEN_ONLY(", and the picture behind your decks goes soft") : ""}. ${BAR("Also in the top bar.", "Also in Tools → Lumen → Focus mode.")}`)}
        <div class="row stack"><label>Talks while you review<small id="talk-n"></small></label><div class="seg" id="talk" role="radiogroup" aria-label="Talks while you review"></div>
          ${FOCUSED(`<span class="bn"></span> stays quiet`, "talk")}</div>
        ${SW("keepchat", d.keepChat, "Keep the chat open", "When you click elsewhere or change screens. Close it with ✕.")}
      </div>`)}
${SEC("profile", "brain", `<span class="bn"></span>’s AI<span class="cap test" id="br-test" hidden>Test mode</span>`, `
      <div class="group-lead" id="br-lead"></div>
      <div id="brain-list"></div>
      <div class="group br-extra">
        <div class="row" id="br-fb-row" hidden></div>
        <div class="row stack"><label for="pip_rules">House rules<small>Instructions <span class="bn"></span> always follows, e.g. "I'm in Step 1 dedicated; never touch Step 2 tags", "make filtered decks of at most 100 cards".</small></label>
          <textarea id="pip_rules" rows="4" spellcheck="true" placeholder="One rule per line…">${esc(p.pip_rules || "")}</textarea></div>
      </div>
      <div class="group-f">Keys stay on this computer. <span class="bn"></span> sends the service it uses what you ask, your house rules, your deck and tag names and the card on screen. Free services may learn from it, so leave out patient details.</div>`)}
${SEC("profile", "connect", "Connect AI apps", `<div id="cn"></div>`, `<div class="group-lead">Let Claude and other AI apps on your computer use your Anki through Lumen: find cards, check your stats and weak spots, build decks. Turn this on, then press Add to Claude.</div>`)}
${SEC("profile", "updates", "Updates", `
      <div class="group">
        <div class="row"><label>Lumen ${esc((d.updates || {}).version || "")}<small id="up-status" aria-live="polite"></small></label>
          <button type="button" class="pill" id="up-btn"></button></div>
        ${SW("upauto", (d.updates || {}).auto !== false, "Check every Saturday", "Lumen asks before installing anything. Nothing updates on its own.")}
      </div>`)}
${SEC("customize", "look", "Appearance", `
      <div class="group">
        <div class="row stack"><label>Look<small id="look-n">${esc(lookNote(d.look))}</small></label><div class="seg" id="look" role="radiogroup" aria-label="Look"></div></div>
        <div class="row stack"><label>Theme</label><div class="swatches" id="sw" role="group" aria-label="Theme"></div>
          <small class="lumen-credit sw-name" id="sw-credit"></small></div>
        <div class="row"><label>Your picture<small>A photo of your own as the theme. Lumen matches its colours and keeps text readable.</small></label>
          <div class="bgctl">${d.bg ? `<span class="bgthumb" style="background-image:url('${esc(d.bg)}')"></span>` : ""}<button class="pill" id="bg-choose">${d.bg ? "Change…" : "Choose image…"}</button>${d.bg ? `<button class="pill" id="bg-remove">Remove</button>` : ""}</div></div>
        <div class="row stack"><label>Animation speed</label><div class="seg" id="motion"></div></div>
        ${SW("intro", d.intro, "Startup animation", `Your assistant arrives when Anki opens${BACK()}`)}
        ${SW("greet", d.greet, "Typed greeting", `"Good afternoon, …" on your home screen${BACK()}`)}
      </div>
      <div class="group-h sub lk-h">Top bar${BACK("These come back with Lumen's look.")}</div>
      <div class="group">
        <div class="row stack"><label>Position<small>On the left or right it's the compact dock: just the icons, with Remote, Focus, Timer, Explain and your picture on one capsule. You can also drag the bar there, or right-click it.</small></label><div class="seg" id="dockside" role="group" aria-label="Top bar position"></div></div>
        ${SW("dockc", (d.dock || {}).compact, "Compact in the centre too", "The centre shows just the icons as well, instead of the full bar.")}
      </div>`)}
${SEC("customize", "home", "Home screen", `
      <div class="group"><div class="row stack"><label>Cards on your home screen<small class="lk-off">These come back with Lumen's look.</small></label><div class="chips" id="wid"></div></div></div>`)}
${SEC("customize", "study", "While you study", `
      <div class="group">
        ${SW("progress", d.progress, "Progress bar instead of card counts", "A small bar at the bottom while you review: blue for new cards, red for learning, green for reviews, grey for done. Point at it to see how many are left." + BACK())}
        ${SW("yield", d.yieldBadge, "Show how high-yield a card is", "From its tags (AnKing's, or your own: high, moderate or low yield, however they're written)." + BACK())}
        ${SW("pressglow", d.pressGlow, "Show what you pressed", "A small bubble pops up from the button.")}
        ${SW("moments", d.moments, "Study moments", "Goal and milestone notes while you study, and a short celebration with your summary when you finish a deck. With this and games off, nothing pops up when a deck is done.")}
        ${SW("games", d.games, "Games after you finish a deck", "Off: no game pops up when a deck is done. You can still play any time from Games on the home screen.")}
      </div>${FOCUSED("study moments and games after a deck stay quiet", "games")}`)}
${SEC("customize", "remote", "Remote", `<div class="group rm-links" id="rm-links"></div>`, `<div class="group-lead">Review from your phone, or with a game controller, clicker or Bluetooth remote. Each has a window of its own, ${BAR("also under the Remote button in the top bar.", "also in Tools → Lumen.")}</div>`)}
${SEC("customize", "timer", "Study timer", `
      <div class="group">
        ${SW("pomo", d.pomo, "Study timer", `Study in blocks with short breaks, ${BAR("from the top bar", "from the top bar in the other two looks (Tools → Lumen → Look)")}`)}
        <div class="pomo-x"${d.pomo ? "" : " hidden"}>
        <div class="row"><label>Study block</label><div class="stepper"><button data-k="work" data-d="-5" aria-label="Shorter">−</button><b class="num" id="v-work"></b><button data-k="work" data-d="5" aria-label="Longer">+</button></div></div>
        <div class="row"><label>Short break</label><div class="stepper"><button data-k="short" data-d="-1" aria-label="Shorter">−</button><b class="num" id="v-short"></b><button data-k="short" data-d="1" aria-label="Longer">+</button></div></div>
        <div class="row"><label>Long break</label><div class="stepper"><button data-k="long" data-d="-5" aria-label="Shorter">−</button><b class="num" id="v-long"></b><button data-k="long" data-d="5" aria-label="Longer">+</button></div></div>
        ${SW("auto_breaks", ps.auto_breaks, "Start breaks automatically")}
        ${SW("guard", ps.guard, "Keep me on track", "Asks before you quit or leave a review mid-session")}
        </div>
      </div>`)}
    </div>`;
    hero();
    // the names are the menu's (Tools > Lumen > Theme); Follow Anki is drawn light and dark, since that's what it does
    const THEMES = [["system", "#f5f5f7", "#1c1c1e", "Follow Anki"], ["glass", "#ffffff", "#0a84ff", "Glass"], ["midnight", "#0f1013", "#4c9dff", "Midnight"],
      ["sakura", "#fdf6f8", "#d6336c", "Sakura"], ["forest", "#0f1712", "#5fd38d", "Forest"], ["fjord", "#2a303c", "#88c0d0", "Fjord"], ["ember", "#fbf7f2", "#e8590c", "Ember"]];
    const THEME_NAME = { pines: "Misty pines", custom: "Your picture", ...Object.fromEntries(THEMES.map(([k, , , l]) => [k, l])) };
    const PHOTO = { pines: "Photo by Kyle Glenn on Unsplash" };   // (a built-in picture's credit, shown with its name)
    const swEl = document.getElementById("sw");
    const swatch = (k, style, img) => `<button class="swatch${img ? " img" : ""}${d.theme === k ? " on" : ""}" data-t="${k}" aria-label="${esc(THEME_NAME[k] || k)}" aria-pressed="${d.theme === k}" style="${style}"></button>`;
    swEl.innerHTML = THEMES.map(([k, bg, ac]) => swatch(k, `background:linear-gradient(135deg, ${bg} 0 50%, ${ac} 50% 100%)`)).join("")
      + (d.bg ? swatch("custom", `background-image:url('${esc(d.bg)}')`, true) : "");
    // Lumen's own pictures come first (Misty pines is where a new install starts)
    swEl.insertAdjacentHTML("afterbegin", Object.entries(d.builtinBgs || {}).map(([k, u]) => swatch(k, `background-image:url('${esc(u)}')`, true)).join(""));
    // the swatches are only colours, so a name sits under them: the chosen theme's, or the one you point at or reach
    // with the keyboard while you're on it
    const swName = (k) => { const el = document.getElementById("sw-credit"); if (el) el.textContent = [THEME_NAME[k] || k, PHOTO[k]].filter(Boolean).join(" · "); };
    const swBack = () => swName(d.theme);
    swName(d.theme);
    swEl.onpointerover = (e) => { const b = e.target.closest("[data-t]"); if (b) swName(b.dataset.t); };
    swEl.onpointerleave = swBack;
    swEl.addEventListener("focusin", (e) => { const b = e.target.closest("[data-t]"); if (b && b.matches(":focus-visible")) swName(b.dataset.t); });
    swEl.addEventListener("focusout", (e) => { if (!swEl.contains(e.relatedTarget)) swBack(); });
    swEl.onclick = (e) => {
      const b = e.target.closest("[data-t]"); if (!b) return;
      swEl.querySelectorAll(".swatch").forEach((x) => { x.classList.toggle("on", x === b); x.setAttribute("aria-pressed", String(x === b)); });
      d.theme = b.dataset.t; swName(d.theme); summaries();
      lumenCmd("lumen:profile:theme:" + b.dataset.t);
    };
    document.getElementById("bg-choose").onclick = () => lumenCmd("lumen:profile:bg:choose");
    const rm = document.getElementById("bg-remove"); if (rm) rm.onclick = () => lumenCmd("lumen:profile:bg:remove");
    const name = document.getElementById("name");
    let t = 0;
    name.oninput = () => { d.profile.name = name.value; hero(); clearTimeout(t); t = setTimeout(() => P("name", name.value.trim()), 350); };
    document.getElementById("me-av").onclick = emojiPicker;
    // the assistant picker (live previews)
    const AV = window.LumenAvatars, grid = document.getElementById("av-grid"), avName = document.getElementById("av-name");
    const st = { avatar: d.assistant.avatar, name: d.assistant.name };
    // compact: one row of small tiles (the description is the tooltip), so the picker doesn't take over the page
    const tile = (a) => `<button class="av-tile${a.id === st.avatar ? " on" : ""}" data-k="${a.id}" title="${esc(a.name)}: ${esc(a.blurb)}">
        <span class="av-prev">${AV.wrap(a.id, 40, a.id === st.avatar ? "" : "still")}</span><b>${esc(a.name)}</b></button>`;
    grid.innerHTML = ["Pip", "Organic", "Modern"].flatMap((g) => AV.list.filter((a) => (a.group || "Modern") === g)).map(tile).join("");
    avName.value = st.name; avName.placeholder = AV.defaultName(st.avatar);
    const buddyName = () => st.name || AV.defaultName(st.avatar);
    const paintNames = () => { document.querySelectorAll(".bn").forEach((n) => (n.textContent = buddyName())); window.lumenBrainList && lumenBrainList.rename(); };
    // the AI list (web/brainlist.js): Python pushes fresh state through lumenProfile.brain()
    lumenBrainList.mount(document.getElementById("brain-list"), d.brain, { save, name: buddyName, cmd: (c) => lumenCmd("lumen:profile:" + c), go: (sec) => window.lumenProfile.scrollTo(sec) });
    paintNames();
    const saveAv = () => save({ assistant: { avatar: st.avatar, name: st.name } });
    grid.onclick = (e) => {
      const b = e.target.closest(".av-tile"); if (!b || b.dataset.k === st.avatar) return;
      const wasDefault = !st.name || st.name === AV.defaultName(st.avatar);
      st.avatar = b.dataset.k;
      if (wasDefault) { st.name = AV.defaultName(st.avatar); avName.value = st.name; }
      avName.placeholder = AV.defaultName(st.avatar);
      grid.querySelectorAll(".av-tile").forEach((x) => { x.classList.toggle("on", x === b); const v = x.querySelector(".lumen-av"); if (v) v.classList.toggle("still", x !== b); });
      paintNames();
      const prev = b.querySelector(".lumen-av");
      // a small lift to say it's yours (a click has no momentum, so no overshoot; Reduce Motion: none)
      if (prev && !reduce()) prev.animate([{ transform: "scale(1)" }, { transform: "scale(1.08)" }, { transform: "scale(1)" }],
        { duration: (window.lumenMs || ((x) => x))(300), easing: "cubic-bezier(.2,.8,.2,1)" });
      saveAv();
    };
    let avT = 0;
    avName.oninput = () => { st.name = avName.value.trim(); paintNames(); clearTimeout(avT); avT = setTimeout(saveAv, 500); };
    // Explain card preset
    const ab = document.getElementById("about"); let abT = 0;
    ab.oninput = () => { clearTimeout(abT); abT = setTimeout(() => P("about", ab.value.trim().slice(0, 300)), 350); };
    const DEPTH_HINT = { simple: "Broad, simple understanding: the core idea, why it's right, one hook.",
      framework: "How it fits the bigger topic: classification, look-alikes, why it's right.",
      mechanistic: "Step-by-step mechanism, clinical correlation and exam traps." };
    const dr = document.getElementById("depth"), keys = d.depths.map(([k]) => k);
    const paintDepth = () => {
      const k = keys[+dr.value];
      document.getElementById("depth-n").textContent = DEPTH_HINT[k] || "";
      document.querySelectorAll(".depth-l span").forEach((x) => x.classList.toggle("on", x.dataset.k === k));
      dr.style.setProperty("--fill", (100 * +dr.value / (keys.length - 1)) + "%");
    };
    dr.value = Math.max(0, keys.indexOf(p.depth || "framework")); paintDepth();
    dr.oninput = paintDepth;
    dr.onchange = () => P("depth", keys[+dr.value]);
    document.querySelector(".depth-l").onclick = (e) => { const x = e.target.closest("span"); if (!x) return; dr.value = keys.indexOf(x.dataset.k); paintDepth(); P("depth", x.dataset.k); };
    const sr = document.getElementById("srcrules"); let srT = 0;
    sr.value = d.sources;
    // Sources: a one-line summary; the full text is one tap deeper (most people keep the default)
    const srcSum = () => { document.getElementById("src-sum").textContent = sr.value.trim() === (d.defaultSources || "").trim() ? "Accredited sources, with citations (the default)" : "Your own: " + sr.value.trim().split(/\n/)[0].slice(0, 60) + (sr.value.trim().length > 60 ? "…" : ""); };
    srcSum();
    const se = document.getElementById("src-edit"), srow = document.getElementById("src-row");
    se.onclick = () => { const open = srow.hidden; srow.hidden = !open; se.setAttribute("aria-expanded", String(open)); se.textContent = open ? "Done" : "Edit"; if (open) sr.focus(); };
    sr.oninput = () => { clearTimeout(srT); srT = setTimeout(() => save({ source_rules: sr.value }), 400); srcSum(); };
    document.getElementById("src-reset").onclick = () => { sr.value = d.defaultSources; save({ source_rules: d.defaultSources }); srcSum(); };
    // the look: the page follows at once, then theme.set_look draws every screen again in it (profile.py)
    seg("look", LOOKS, d.look, (v) => { if (v !== d.look) { d.look = v; paintLook(); save({ look: v }); } });
    seg("motion", [["relaxed", "Relaxed"], ["standard", "Standard"], ["snappy", "Snappy"]], d.motion, (v) => { d.motion = v; save({ motion: v }); });
    const pr = document.getElementById("pip_rules");
    let prT = 0;
    pr.oninput = () => { clearTimeout(prT); prT = setTimeout(() => P("pip_rules", pr.value.slice(0, 2000)), 400); };
    paintSites();
    const chips = (id, items, isOn, onToggle) => {
      const el = document.getElementById(id);
      el.innerHTML = items.map(([k, label]) => `<button class="chip${isOn(k) ? " on" : ""}" data-k="${esc(k)}">${esc(label)}</button>`).join("");
      el.onclick = (e) => { const b = e.target.closest(".chip"); if (!b) return; b.classList.toggle("on"); onToggle(b.dataset.k, b.classList.contains("on"), el); };
    };
    chips("res", d.resources.map((r) => [r, r]), (k) => p.resources.includes(k),
      (k, on, el) => P("resources", Array.from(el.querySelectorAll(".chip.on")).map((x) => x.dataset.k)));
    chips("wid", WIDGETS, (k) => d.widgets[k], (k, on) => { d.widgets[k] = on; save({ widgets: { [k]: on } }); });
    const showP = () => { for (const k of ["work", "short", "long"]) document.getElementById("v-" + k).textContent = ps[k] + " min"; };
    showP();
    document.querySelector(".wrap").addEventListener("click", (e) => {
      const b = e.target.closest(".stepper button[data-k]"); if (!b) return;
      const k = b.dataset.k, lim = { work: [5, 90], short: [1, 30], long: [5, 60] }[k];
      ps[k] = Math.max(lim[0], Math.min(lim[1], ps[k] + +b.dataset.d)); showP();
      save({ pomoSettings: { [k]: ps[k] } });
    });
    const goal = document.getElementById("goal");
    const setGoal = (v) => { v = Math.max(1, Math.round(+v || 1)); goal.value = v; d.goal = v; save({ goal: v }); };
    goal.onchange = () => setGoal(goal.value);
    document.getElementById("minus").onclick = () => setGoal(d.goal - 10);
    document.getElementById("plus").onclick = () => setGoal(d.goal + 10);
    const sw = (id, f) => (document.getElementById(id).onchange = (e) => f(e.target.checked));
    sw("games", (v) => { d.games = v; save({ games: v }); });
    sw("moments", (v) => { d.moments = v; save({ moments: v }); });
    sw("progress", (v) => { d.progress = v; save({ progress: v }); });
    sw("yield", (v) => { d.yieldBadge = v; save({ yield: v }); });
    // presslight.py keeps it (and sets the Physical remote window's switch to match, if that's open)
    sw("pressglow", (v) => { d.pressGlow = v; lumenCmd("lumen:presslight:set:" + (v ? "1" : "0")); });
    const dk = () => d.dock || (d.dock = { compact: false, side: "centre" });   // the top bar's dock (topbar.py)
    sw("dockc", (v) => { dk().compact = v; save({ dock: { compact: v } }); });
    seg("dockside", [["left", "Left"], ["centre", "Centre"], ["right", "Right"]], dk().side, (v) => { dk().side = v; save({ dock: { side: v } }); });
    sw("gphrase", (v) => save({ gphrase: v }));
    // Google: AI Mode gets the whole card as a question; Search, a few key words (classic search reads about 32)
    const GMODE_NOTE = {
      ai: "Asks Google's AI Mode about the whole card. If AI Mode doesn't load here, Explain shows a regular search instead.",
      search: "A Google search for the key words around the card's answer. Search reads only about 32 words, so long cards are shortened.",
    };
    const paintGmode = () => (document.getElementById("gmode-n").textContent = GMODE_NOTE[d.gmode === "search" ? "search" : "ai"]);
    seg("gmode", [["ai", "AI Mode (whole card)"], ["search", "Search (key words)"]], d.gmode === "search" ? "search" : "ai",
      (v) => { d.gmode = v; paintGmode(); save({ gmode: v }); });
    paintGmode();
    // the Explain panel: the floating bubble, or the classic side panel (Lumen switches by itself if the bubble
    // didn't show on this computer, and says why here)
    const paintPanel = () => (document.getElementById("panel-n").textContent = d.panel === "classic"
      ? (d.panelAuto ? "Lumen switched to this because the floating bubble didn't show on this computer. Choose Floating bubble to try it again."
        : "A plain panel beside your cards.")
      : "Floats beside your cards. If it ever doesn't show, Lumen switches to the classic panel by itself.");
    seg("panel", [["bubble", "Floating bubble"], ["classic", "Classic side panel"]], d.panel === "classic" ? "classic" : "bubble",
      (v) => { d.panel = v; d.panelAuto = ""; paintPanel(); save({ panel: v }); });
    paintPanel();
    sw("pip", (v) => save({ pip: v }));
    sw("focus", (v) => { d.focus = v; lumenCmd("lumen:profile:focus:" + (v ? 1 : 0)); paintFocus(); });
    document.querySelector(".wrap").addEventListener("click", (e) => {
      const b = e.target.closest("[data-focus-off]"); if (!b) return;
      d.focus = false; lumenCmd("lumen:profile:focus:0"); paintFocus();
      // the note goes away: the keyboard stays next to it, on what Focus was keeping quiet
      const back = b.dataset.focusOff === "talk" ? document.querySelector("#talk button.on") : document.getElementById(b.dataset.focusOff);
      if (back) back.focus({ preventScroll: true });
    });
    sw("keepchat", (v) => save({ keepchat: v }));
    // personality and how often your assistant talks: choosing a personality also picks its usual pace
    const PERSONA_NOTE = {
      lively: "Hops and cheers when you get one right, and chats as you go.",
      balanced: "Smiles at your answers and nods now and then. No jumping around.",
      quiet: "Stays still while you study. Big moments become a small note at the top.",
    };
    const PACE = { lively: 5, balanced: 20, quiet: 0 };
    const TALK = [["5", "5"], ["10", "10"], ["20", "20"], ["50", "50"], ["0", "Off"]];
    const paintPersona = () => {
      document.getElementById("persona-n").textContent = PERSONA_NOTE[d.persona] || "";
      document.getElementById("talk-n").textContent = d.talkEvery ? `Says how it's going every ${d.talkEvery} cards` : "Only when you chat with it";
    };
    const onTalk = (v) => { d.talkEvery = +v; paintPersona(); save({ talk_every: d.talkEvery }); };
    seg("persona", [["lively", "Lively"], ["balanced", "Balanced"], ["quiet", "Quiet"]], d.persona, (v) => {
      d.persona = v; d.talkEvery = PACE[v];
      seg("talk", TALK, String(d.talkEvery), onTalk);
      paintPersona(); save({ persona: v, talk_every: d.talkEvery });
    });
    seg("talk", TALK, String(d.talkEvery), onTalk);
    paintPersona();
    sw("greet", (v) => save({ greet: v }));
    sw("intro", (v) => save({ intro: v }));
    sw("pomo", (v) => { d.pomo = v; save({ pomo: v }); const x = document.querySelector(".pomo-x"); if (x) x.hidden = !v; });
    sw("upauto", (v) => { if (d.updates) d.updates.auto = v; lumenCmd("lumen:profile:update:auto:" + (v ? 1 : 0)); });
    document.getElementById("up-btn").onclick = () => {
      const u = d.updates || {};
      if (!u.can || u.checking) return;
      lumenCmd(u.found ? "lumen:profile:update:open" : "lumen:profile:update:check");   // an update always asks first
    };
    paintUpdates();
    buildConnect();
    // Customize > Remote: how the phone and the physical remote are doing, and their windows (remote_chooser.py)
    paintRemote();
    // sections: open the ones you left open, summaries for the rest
    const was = openSet();
    document.querySelectorAll(".sec").forEach((sec) => {
      const id = sec.id.slice(4);
      sec.querySelector(".sec-h").onclick = () => openSec(id);
      if (was.has(id)) openSec(id, true, false);
    });
    summaries();
    tabs = window.lumenTabs ? lumenTabs(view, (t) => (t === "insights" ? lumenCmd("lumen:profile:view:insights") : setView(t, true))) : null;
    setView(view);
    sw("auto_breaks", (v) => save({ pomoSettings: { auto_breaks: v } }));
    sw("guard", (v) => save({ pomoSettings: { guard: v } }));
  }

  /* ---------------- Explain: your sites, the main one, sign-in ---------------- */
  const SITE = { claude: "Claude", chatgpt: "ChatGPT", google: "Google", openevidence: "OpenEvidence" }, ORDER = ["google", "chatgpt", "claude", "openevidence"];
  function paintSites() {
    const el = document.getElementById("sites"); if (!el || !d) return;
    const ex = d.explain || { sites: [], primary: "", signed: {} }, own = new Set(ex.own || ["openevidence"]);
    el.innerHTML = ORDER.map((k) => {
      const on = (ex.sites || []).includes(k), main = on && ex.primary === k, signed = (ex.signed || {})[k];
      const st = k === "google" ? `<span class="site-st">No sign-in needed</span>`
        : own.has(k) ? `<button type="button" class="pill site-in" data-in="${k}" title="Opens ${SITE[k]} beside your cards, where you can sign in">Open</button>`
        : signed ? `<span class="site-st ok">Signed in</span>`
        : `<button type="button" class="pill site-in" data-in="${k}">Sign in</button>`;
      return `<div class="site-row${on ? " on" : ""}" data-s="${k}">
        <label class="switch"><input type="checkbox" data-pick="${k}" ${on ? "checked" : ""} aria-label="Use ${SITE[k]}"><span></span></label>
        <span class="site-n">${SITE[k]}</span>${on ? st : ""}
        ${on ? (main ? `<span class="cap">Main</span>` : `<button type="button" class="link site-main" data-main="${k}">Make main</button>`) : ""}</div>`;
    }).join("");
    el.onchange = (e) => {
      const k = e.target.dataset.pick; if (!k) return;
      let sites = (ex.sites || []).filter((x) => x !== k);
      if (e.target.checked) sites.push(k);
      if (!sites.length) { e.target.checked = true; return; }   // keep at least one
      sites = ORDER.filter((x) => sites.includes(x));
      ex.sites = sites; if (!sites.includes(ex.primary)) ex.primary = sites[0];
      d.explain = ex; paintSites(); summaries();
      lumenCmd("lumen:profile:explain:sites:" + JSON.stringify({ sites, primary: ex.primary }));
      if (e.target.checked && k !== "google" && !own.has(k) && !(ex.signed || {})[k]) lumenCmd("lumen:profile:explain:signin:" + k);   // sign in before using it
    };
    el.onclick = (e) => {
      const m = e.target.closest("[data-main]"), i = e.target.closest("[data-in]");
      if (m) { ex.primary = m.dataset.main; d.explain = ex; paintSites(); summaries(); lumenCmd("lumen:profile:explain:sites:" + JSON.stringify({ sites: ex.sites, primary: ex.primary })); }
      if (i) lumenCmd("lumen:profile:explain:signin:" + i.dataset.in);
    };
  }

  /* ---------------- Connect AI apps (mcp_server.py): AI apps on this computer use Anki through Lumen ----------------
     Claude's desktop app: Add to Claude opens Lumen's Claude extension, so Claude asks to install it (macOS and
     Windows; there's no Claude desktop app for Linux). It holds no key: it reads Lumen's connection file, so a new key
     doesn't touch it. Claude Code: one command for a terminal. Any other app: a
     message (address, key, how to call the server) for its chat. Copying happens in Python, so the key only enters
     the page if the user presses Show.
     The rows are built once and then changed in place, so the switches animate, focus stays put and nothing jumps. */
  const cnCmd = (c) => lumenCmd("lumen:profile:connect:" + c);
  const cnMs = (n) => (window.lumenMs ? lumenMs(n) : n);
  const cnSaid = {};   // a row's status line: {text, tone, until}
  let cnKey = "";   // the key, only while Show is on
  const MASK = "••••••••••••";
  const cnRow = (id, label, note, cls = "") => `<div class="row${cls}" id="${id}-row"><label for="${id}">${label}<small>${note}</small></label>
      <label class="switch"><input id="${id}" type="checkbox"><span></span></label></div>`;

  function buildConnect() {
    const root = document.getElementById("cn"); if (!root) return;
    const c = d.connect || {}, undo = c.os === "mac" ? "⌘Z" : "Ctrl+Z";
    root.innerHTML = `
      <div class="group cn-g1">
        ${cnRow("cn-on", "Connect AI apps", "Lets Claude and the other AI apps you connect below use your Anki. Nothing listens while it's off.")}
        <div class="cn-status" id="cn-st"><span class="cn-dot" id="cn-dot" aria-hidden="true"></span>
          <div class="cn-st-b" aria-live="polite"><span id="cn-st-t"></span><small id="cn-st-n" hidden></small></div></div>
        ${cnRow("cn-ch", "Let apps make changes", `Tag, move, suspend, add cards and more. Each change is one step you can undo with ${undo}.`)}
        <div class="cn-askw" id="cn-askw" hidden>${cnRow("cn-ask", "Ask me in Anki first", "A small window shows each change. Nothing happens until you press Allow.", " cn-sub")}</div>
      </div>
      <div class="group-h sub cn-h"><span>Add Lumen to Claude</span><span class="cn-offnote" id="cn-offnote">Turn on Connect AI apps first.</span></div>
      <div class="group cn-apps" id="cn-apps">
        ${c.os === "linux" ? "" : `<div class="row cn-app"><div class="cn-t"><span class="cn-n">Claude's desktop app</span>
          <small>Claude opens and asks to install Lumen. Press Install, then ask Claude about your Anki.</small>
          <p class="cn-said" id="cn-said-claude" aria-live="polite" hidden></p></div>
          <button type="button" class="pill accent" id="cn-claude">Add to Claude</button></div>
        <div class="cn-help" id="cn-help" hidden><p>Nothing opened? Get Claude's desktop app from claude.ai/download, then press Add to Claude again, or open Claude's Settings, then Extensions, and drag the file in. Install grayed out? Your organisation manages Claude: ask its admin to add lumen-for-claude.mcpb, from Lumen's release page, to your organisation's extensions.</p>
          <button type="button" class="pill" id="cn-file">Show File</button></div>`}
        <div class="row cn-app"><div class="cn-t"><span class="cn-n">Claude Code</span>
          <small>Paste this into a terminal once. It works in every project.</small>
          <p class="cn-said" id="cn-said-code" aria-live="polite" hidden></p></div>
          <button type="button" class="pill" id="cn-code">Copy Command</button></div>
      </div>
      <div class="group-h sub cn-h"><span>Any other AI app</span></div>
      <div class="group cn-msg" id="cn-msg">
        <pre class="cn-box" id="cn-box" tabindex="0" role="textbox" aria-readonly="true" aria-multiline="true" aria-label="Message for your AI app"></pre>
        <div class="cn-bar">
          <button type="button" class="pill cn-show" id="cn-show" aria-pressed="false" aria-controls="cn-box">Show Key</button>
          <p class="cn-said" id="cn-said-msg" aria-live="polite" hidden></p>
          <button type="button" class="pill accent cn-copy" id="cn-copy"><span class="cn-l">Copy</span><span class="cn-c" aria-hidden="true">Copied</span></button>
        </div>
      </div>
      <div class="group cn-key" id="cn-key">
        <div class="row cn-app" data-app="key"><div class="cn-t"><span class="cn-n">Make a new key</span>
          <small>Apps you gave the command or message to stop working until you give them the new one. Claude's desktop app keeps working.</small>
          <p class="cn-said" id="cn-said-key" aria-live="polite" hidden></p></div>
          <button type="button" class="pill" id="cn-newkey" aria-expanded="false" aria-controls="cn-confirm">Make New Key</button></div>
        <div class="cn-confirmw" id="cn-confirm" hidden><div class="br-confirm" role="group" aria-labelledby="cn-cq">
          <p id="cn-cq"><b>Make a new key?</b> Apps you gave the command or message to will stop working until you copy it again and give them the new one. Claude's desktop app keeps working.</p>
          <div class="br-act"><button type="button" class="pill danger" id="cn-key-yes">Make New Key</button><button type="button" class="pill" id="cn-key-no">Cancel</button></div></div></div>
      </div>
      <div class="group-f">Works with Claude's desktop app, Claude Code, and any AI app on your computer that can run commands or make web requests, like Cursor. It never leaves this computer, so claude.ai in a browser and Claude's phone app can't reach it. Anyone you give the key to can use your Anki while this is on; make a new key to stop them.</div>
      <div class="group-f">Apps see what they ask for: card text, tags, deck names and stats. They send that to their AI service, as with anything else you share with them. Lumen itself sends nothing anywhere.</div>`;
    root._built = true;
    const dark = () => root.classList.toggle("dk", getComputedStyle(document.documentElement).colorScheme === "dark");
    dark();
    new MutationObserver(dark).observe(document.documentElement, { attributes: true, attributeFilter: ["class", "data-lumen-theme", "style"] });
    const $ = (id) => document.getElementById(id);
    const local = (k, v) => { d.connect = Object.assign({}, d.connect, { [k]: v }); };
    $("cn-on").onchange = (e) => {
      const on = e.target.checked;
      local("on", on);
      if (on) local("starting", !d.connect.running); else { local("running", false); local("error", ""); confirmKey(false); cnKey = ""; }
      cnCmd(on ? "on" : "off"); paintConnect(); summaries();
    };
    $("cn-ch").onchange = (e) => { local("changes", e.target.checked); cnCmd("changes:" + (e.target.checked ? 1 : 0)); paintConnect(); summaries(); };
    $("cn-ask").onchange = (e) => { local("ask", e.target.checked); cnCmd("ask:" + (e.target.checked ? 1 : 0)); };
    root.addEventListener("click", (e) => {
      const b = e.target.closest("button"); if (!b || b.disabled || !root.contains(b)) return;
      if (b.id === "cn-copy") return copyMessage(b);
      if (b.id === "cn-claude") { said("claude", "Opening Claude…", 0); cnCmd("claude"); return; }
      if (b.id === "cn-file") return cnCmd("claudefile");
      if (b.id === "cn-code") { cnCmd("copy:code"); said("code", "Copied. Paste it into a terminal and press Return.", 8000, "ok"); return; }
      if (b.id === "cn-show") { if (cnKey) { cnKey = ""; paintBox(); } else cnCmd("reveal"); return; }
      if (b.id === "cn-newkey") return confirmKey(!cnConfirmOpen());
      if (b.id === "cn-key-no") return confirmKey(false, true);
      if (b.id === "cn-key-yes") { cnKey = ""; cnCmd("newkey"); confirmKey(false, true); said("key", "New key made. Copy the command or message again for your apps.", 8000, "ok"); }
    });
    root.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && cnConfirmOpen()) { e.preventDefault(); e.stopPropagation(); confirmKey(false, true); }
    });
    paintConnect(true);
  }
  const cnConfirmOpen = () => { const w = document.getElementById("cn-confirm"); return !!w && !w.hidden && !w._closing; };
  function confirmKey(open, back) {
    const w = document.getElementById("cn-confirm"), b = document.getElementById("cn-newkey"); if (!w || !b) return;
    b.setAttribute("aria-expanded", String(open));
    reveal(w, open);
    if (open) { const y = document.getElementById("cn-key-yes"); if (y) y.focus({ preventScroll: true }); }
    else if (back) b.focus({ preventScroll: true });
  }
  function copyMessage(b) {
    cnCmd("copy:message");
    b.classList.add("done"); clearTimeout(b._t); b._t = setTimeout(() => b.classList.remove("done"), 1600);   // says Copied for a moment, at the same width
    said("msg", "Copied. Paste it into a chat with your AI app.", 8000, "ok");
  }
  function paintBox() {   // the message, with the key masked unless Show is on
    const box = document.getElementById("cn-box"), c = d.connect || {}; if (!box) return;
    const parts = String(c.message || "").split(c.mark || "{KEY}");
    const k = cnKey ? `<span class="cn-k shown">${esc(cnKey)}</span>` : `<span class="cn-k" aria-label="key hidden">${MASK}</span>`;
    const h = parts.map(esc).join(k);
    if (box._h !== h) { box.innerHTML = h; box._h = h; }
    const s = document.getElementById("cn-show");
    s.textContent = cnKey ? "Hide Key" : "Show Key";
    s.setAttribute("aria-pressed", String(!!cnKey));
  }
  function said(row, text, ms, tone = "") {
    if (ms) for (const r in cnSaid) if (r !== row && cnSaid[r].until) { delete cnSaid[r]; paintSaid(r); }   // one passing note at a time
    cnSaid[row] = { text, tone, until: ms ? Date.now() + ms : 0 };
    paintSaid(row);
    if (ms) setTimeout(() => paintSaid(row), ms + 30);
  }
  function paintSaid(row) {
    const el = document.getElementById("cn-said-" + row); if (!el) return;
    let s = cnSaid[row];
    if (s && s.until && s.until < Date.now()) { delete cnSaid[row]; s = null; }
    const t = s ? s.text : "";
    if (el.textContent !== t) el.textContent = t;
    el.className = "cn-said" + (s && s.tone ? " " + s.tone : "");
    el.hidden = !s;
  }
  function reveal(el, show) {   // a dependent row or a confirmation opens in place (interruptible; a plain switch with Reduce Motion)
    if (!el) return;
    const shown = !el.hidden && !el._closing;
    if (shown === show && !el._a) return;
    if (el._a) { el._a.onfinish = null; el._a.cancel(); el._a = null; }
    el._closing = false;
    if (reduce() || !el.parentElement || !el.parentElement.getClientRects().length) { el.hidden = !show; el.style.overflow = ""; return; }
    const from = el.hidden ? 0 : el.getBoundingClientRect().height, op = el.hidden ? 0 : +getComputedStyle(el).opacity;
    el.hidden = false;
    const to = show ? el.scrollHeight : 0;
    el._closing = !show;
    el.style.overflow = "hidden";
    el._a = el.animate([{ height: from + "px", opacity: op }, { height: to + "px", opacity: show ? 1 : 0 }],
      { duration: cnMs(show ? 260 : 200), easing: "cubic-bezier(.2,.8,.2,1)" });
    el._a.onfinish = () => { el._a = null; el.style.overflow = ""; if (!show) el.hidden = true; el._closing = false; };
  }
  function paintConnect(first) {
    const root = document.getElementById("cn"); if (!root || !root._built) return;
    const c = d.connect || {}, on = !!c.on, $ = (id) => document.getElementById(id);
    const set = (el, v) => { if (el && el.checked !== v) el.checked = v; };
    set($("cn-on"), on); set($("cn-ch"), !!c.changes); set($("cn-ask"), c.ask !== false);
    if (!on) cnKey = "";
    // status: words say the state (the dot only repeats it)
    let t, tone;
    if (!on) { t = "Off"; tone = "off"; }
    else if (c.error) { t = c.error; tone = "bad"; }
    else if (!c.running) { t = "Starting…"; tone = "wait"; }
    else if (c.last) { t = `On, listening on this computer. Last used by ${c.last.label} ${c.last.ago}.`; tone = "ok"; }
    else { t = "On, listening on this computer"; tone = "ok"; }
    const st = $("cn-st");
    if ($("cn-st-t").textContent !== t) $("cn-st-t").textContent = t;
    st.dataset.tone = tone;
    const note = $("cn-st-n"), pn = on && c.running && !c.error ? c.portNote || "" : "";
    if (note.textContent !== pn) note.textContent = pn;
    note.hidden = !pn;
    const ch = $("cn-ch");
    ch.disabled = !on; $("cn-ch-row").classList.toggle("cn-dim", !on);
    first ? ($("cn-askw").hidden = !(on && c.changes)) : reveal($("cn-askw"), on && !!c.changes);
    // the apps, the message and the key: dimmed (not moved) while it's off
    const msg = $("cn-msg"), key = $("cn-key"), apps = $("cn-apps");
    [msg, key, apps].forEach((g) => { g.classList.toggle("off", !on); g.setAttribute("aria-disabled", String(!on)); });
    $("cn-offnote").classList.toggle("on", !on);
    root.querySelectorAll("#cn-msg button, #cn-key button, #cn-apps button").forEach((b) => { b.disabled = !on; });
    if (!on && cnConfirmOpen()) confirmKey(false);
    if (!on && $("cn-help")) reveal($("cn-help"), false);
    paintBox();
    ["msg", "key", "claude", "code"].forEach(paintSaid);
  }

  // the look: its choice and note, and the copy that changes with it (.wrap's data-look, profile.css .lk-*)
  function paintLook() {
    const w = document.querySelector(".wrap"); if (!w) return;
    w.dataset.look = d.look;
    document.querySelectorAll("#look button").forEach((b) => b.classList.toggle("on", b.dataset.k === d.look));
    const n = document.getElementById("look-n"); if (n) n.textContent = lookNote(d.look);
    summaries();
  }

  // Focus: the switch and the notes under what it keeps quiet, opening and closing in place
  function paintFocus() {
    const on = !!d.focus, e = document.getElementById("focus");
    if (e && e.checked !== on) e.checked = on;
    document.querySelectorAll(".fn-w").forEach((w) => reveal(w, on));
    summaries();
  }
  // Focus turned on or off anywhere (the top bar, Tools, Cmd+K, the config editor) reaches every Lumen page, this
  // one too, as html.lumen-focus (focus.py): the page follows it live
  new MutationObserver(() => {
    const on = document.documentElement.classList.contains("lumen-focus");
    if (d && on !== !!d.focus) window.lumenProfile.focus(on);
  }).observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });

  // older links name these sections; they live on one of the two views
  const WHERE = { you: "profile", buddy: "profile", brain: "profile", explain: "profile", updates: "profile", connect: "profile", look: "customize", home: "customize", study: "customize", timer: "customize", remote: "customize" };
  window.lumenProfile = {
    load(data) {
      d = data;
      if (d.view) view = d.view;
      render();
      if (d.section) setTimeout(() => this.scrollTo(d.section), 60);
      if (d.row) setTimeout(() => this.openRow(d.row), 140);
    },
    view(v) { setView(v, false); },
    openRow(p) { this.scrollTo("brain", true); setTimeout(() => window.lumenBrainList && lumenBrainList.openRow(p), 60); },
    scrollTo(section, quietly) {   // e.g. from the Explain sidebar's "Explain settings…"
      const id = section === "sites" ? "explain" : section === "phone" ? "remote" : section;
      if (!document.getElementById("sec-" + id)) return;
      if (WHERE[id] && WHERE[id] !== view) setView(WHERE[id], true);
      openSec(id, true, false);
      const h = document.getElementById("sec-" + id);
      h.scrollIntoView({ behavior: reduce() ? "auto" : "smooth", block: "start" });
      if (!quietly) h.animate([{ boxShadow: "0 0 0 0 var(--l-accent-soft)" }, { boxShadow: "0 0 0 6px var(--l-accent-soft)" }, { boxShadow: "0 0 0 0 transparent" }], { duration: 1200, easing: "ease-out" });
    },
    brain(data) { if (d) d.brain = data; window.lumenBrainList && lumenBrainList.update(data); summaries(); },
    explain(data) { if (d) { d.explain = data; paintSites(); summaries(); } },
    updates(data) { if (d) { d.updates = data; paintUpdates(); summaries(); } },
    connect(data) { if (d) { d.connect = data; paintConnect(); summaries(); } },
    connectKey(k) { if (d && d.connect && d.connect.on) { cnKey = String(k || ""); paintBox(); } },   // Show: the key, on request only
    connectClaude(r) {   // Add to Claude: what happened (mcp_server.command("claude"))
      r = r || {};
      if (!r.ok) said("claude", r.error || "Turn on Connect AI apps first.", 10000, "bad");
      else if (r.opened) said("claude", "Claude should be asking to install Lumen now. Press Install there.", 15000, "ok");
      else said("claude", "Couldn't open Claude's desktop app.", 15000, "bad");
      const h = document.getElementById("cn-help"); if (h && r.ok) reveal(h, true);
    },
    remote(data) { if (d) { d.remote = data; paintRemote(); summaries(); } },
    focus(on) { if (d) { d.focus = !!on; paintFocus(); } },
    games(on) { if (d) { d.games = !!on; const e = document.getElementById("games"); if (e) e.checked = !!on; summaries(); } },
    look(k) { if (d && LOOKS.some(([x]) => x === k)) { d.look = k; paintLook(); } },   // chosen in Tools → Lumen → Look or the Cmd+K bar (theme.set_look)
    dock(c) {   // changed from the top bar itself
      if (!d || !c) return;
      d.dock = c;
      const e = document.getElementById("dockc"); if (e) e.checked = !!c.compact;
      document.querySelectorAll("#dockside button").forEach((b) => b.classList.toggle("on", b.dataset.k === c.side));
    },
  };
  lumenCmd("lumen:profile:ready");
}
if (document.body) boot(); else document.addEventListener("DOMContentLoaded", boot);
})();
