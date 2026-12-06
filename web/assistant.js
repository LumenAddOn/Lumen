/* Lumen assistant: the ⌘K / Ctrl+K bar and Pip's chat bubbles.
   One conversation (kept in Python) shown in two places:
   • the bar: find decks, tags, cards and actions as you type, what a typed request asks for (understood
     without AI, intent.py: its first row), or "Ask Pip";
   • bubbles that pop out of Pip when you double-click it. */
(function () {
  if (window.lumenAssist) return;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const ms = (x) => (window.lumenMs ? lumenMs(x) : x);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const call = (cmd, cb) => (typeof pycmd === "function" ? pycmd(cmd, cb) : setTimeout(() => call(cmd, cb), 30));
  // an API key typed into the message box is never shown in the chat (Python never sends it anywhere)
  const KEYS = /(^|[^A-Za-z0-9_-])((?:gsk_|sk-or-|sk-ant-|xai-|AIza|sk-)[A-Za-z0-9_-]{16,})/g;
  const shown = (t) => String(t).replace(KEYS, (m, pre) => pre + "API key (hidden)");
  // Springs start from the live value, so any open/close can be reversed mid-flight.
  function spring(state, target, { response = 0.38, damping = 1 } = {}, onFrame, onRest) {
    state.target = target;
    if (reduce) { state.v = 0; state.x = target; onFrame(state.x); onRest && onRest(); return; }
    const r = response * ((window.LUMEN && window.LUMEN.motion) || 1);
    const k = Math.pow((2 * Math.PI) / r, 2), c = (4 * Math.PI * damping) / r;
    state.onFrame = onFrame; state.onRest = onRest;
    if (state.raf) return;   // already moving: just re-target, velocity carries over
    let last = 0;
    const step = (t) => {
      // real elapsed time, integrated in small fixed steps: same speed at any frame rate
      let dt = Math.min(0.25, last ? (t - last) / 1000 : 1 / 60); last = t;
      while (dt > 0) {
        const h = Math.min(dt, 1 / 240); dt -= h;
        state.v = (state.v || 0) + (-k * (state.x - state.target) - c * (state.v || 0)) * h;
        state.x += state.v * h;
      }
      if (Math.abs(state.x - state.target) < 0.0015 && Math.abs(state.v) < 0.01) {
        state.x = state.target; state.v = 0; state.raf = 0; state.onFrame(state.x); state.onRest && state.onRest(); return;
      }
      state.onFrame(state.x); state.raf = requestAnimationFrame(step);
    };
    state.raf = requestAnimationFrame(step);
  }
  const MASCOT = () => window.lumenMascot && lumenMascot.visible() ? lumenMascot : null;

  const I = {
    search: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.2-4.2"/></svg>',
    spark: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 2.5l1.9 5.6 5.6 1.9-5.6 1.9L12 17.5l-1.9-5.6L4.5 10l5.6-1.9z"/><path d="M19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9z" opacity=".7"/></svg>',
    deck: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="5" y="4" width="14" height="16" rx="3"/><path d="M9 4v16"/></svg>',
    tag: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M3.5 12.2V4.5a1 1 0 0 1 1-1h7.7l8.3 8.3a1.4 1.4 0 0 1 0 2l-6.2 6.2a1.4 1.4 0 0 1-2 0z"/><circle cx="8" cy="8" r="1.4" fill="currentColor"/></svg>',
    card: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3.5" y="5.5" width="17" height="13" rx="2.5"/><path d="M7.5 10h9M7.5 14h6"/></svg>',
    act: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M13 3L5 13.5h6L10 21l8-10.5h-6z"/></svg>',
    chat: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M4 6.5A2.5 2.5 0 0 1 6.5 4h11A2.5 2.5 0 0 1 20 6.5v7a2.5 2.5 0 0 1-2.5 2.5H10l-4.5 4v-4h0A1.5 1.5 0 0 1 4 14.5z"/></svg>',
    send: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 4.5a1 1 0 0 1 .7.3l6 6a1 1 0 1 1-1.4 1.4L13 7.9V19a1 1 0 1 1-2 0V7.9l-4.3 4.3a1 1 0 0 1-1.4-1.4l6-6a1 1 0 0 1 .7-.3z"/></svg>',
    fresh: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M14.2 5.6l4.2 4.2M5 19l.9-4.2 9.8-9.8a1.6 1.6 0 0 1 2.3 0l1.9 1.9a1.6 1.6 0 0 1 0 2.3L10 19l-5 0z"/><path d="M13.5 19.2H19"/></svg>',
    book: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 6.6C10.2 5.2 7.6 4.7 4 5v13c3.6-.3 6.2.2 8 1.6 1.8-1.4 4.4-1.9 8-1.6V5c-3.6-.3-6.2.2-8 1.6z"/><path d="M12 6.6v13"/></svg>',
    x: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M7 7l10 10M17 7L7 17"/></svg>',
  };
  // a still Pip for when the animated one is switched off
  const NAME = () => (window.LumenAvatars ? LumenAvatars.name() : "Pip");
  const MINI = (size) => (window.LumenAvatars ? LumenAvatars.wrap(LumenAvatars.current(), size) : MINI_PIP);
  const MINI_PIP = '<svg viewBox="0 0 120 124" class="as-minipip"><path d="M60 36 C60 28 60 22 61 16" stroke="#3fae6a" stroke-width="3.2" stroke-linecap="round" fill="none"/><path d="M61 18 C52 8 40 10 38 14 C44 22 54 22 61 18Z" fill="#5fd38d"/><path d="M61 18 C68 6 82 7 84 11 C78 20 68 21 61 18Z" fill="#7be0a3"/><path d="M60 34 C88 34 104 54 104 78 C104 102 86 112 60 112 C34 112 16 102 16 78 C16 54 32 34 60 34Z" fill="var(--l-accent,#0a84ff)"/><ellipse cx="47" cy="74" rx="5" ry="6.5" fill="#15161a"/><ellipse cx="73" cy="74" rx="5" ry="6.5" fill="#15161a"/><path d="M53 88 Q60 95 67 88" stroke="#15161a" stroke-width="2.6" stroke-linecap="round" fill="none"/></svg>';

  /* ---------------- tiny markdown for Pip's replies ---------------- */
  function md(t) {
    let h = esc(t).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>");
    const lines = h.split(/\n/);
    let out = "", list = false;
    for (const ln of lines) {
      const m = ln.match(/^\s*(?:[-•*]|\d+\.)\s+(.*)/);
      if (m) { if (!list) { out += "<ul>"; list = true; } out += `<li>${m[1]}</li>`; continue; }
      if (list) { out += "</ul>"; list = false; }
      if (ln.trim()) out += `<p>${ln}</p>`;
    }
    return out + (list ? "</ul>" : "");
  }

  /* ---------------- a conversation view (used by the bar and the bubbles) -------- */
  function Convo(host, opts) {
    const pop = (el, from) => {
      if (reduce) return;
      el.animate([{ opacity: 0, transform: `translate(${from === "me" ? 10 : -10}px, 8px) scale(.94)` }, { opacity: 1, transform: "none" }],
        { duration: ms(380), easing: "cubic-bezier(.2,.8,.2,1)" });
    };
    const scroll = () => { const s = opts.scroller || host; s.scrollTo({ top: s.scrollHeight, behavior: reduce ? "auto" : "smooth" }); };
    const api = {
      clear() { host.innerHTML = ""; },
      end: scroll,   // (again once the suggestions are in: they take room from the messages, so the end moved)
      add(who, text, animate = true) {
        api.unthink();
        const el = document.createElement("div");
        el.className = "as-msg " + who;
        el.innerHTML = who === "pip" ? md(text) : esc(shown(text));
        host.appendChild(el); if (animate) pop(el, who); scroll();
        return el;
      },
      think(ev) {
        if (host.querySelector(".as-think")) return;
        const el = document.createElement("div");
        el.className = "as-msg pip as-think"; el.innerHTML = "<span class=\"as-dots\"><i></i><i></i><i></i></span>";
        host.appendChild(el); pop(el, "pip"); scroll();
        // a model on this computer can take a while the first time: say so instead of looking stuck
        if (ev && ev.slow) setTimeout(() => { if (el.isConnected) api.wait("Still thinking. Models on this computer can take a while the first time."); }, 8000);
      },
      wait(text) {   // what the thinking bubble says while Pip waits (a free tier's per-minute limit, a slow model)
        const el = host.querySelector(".as-think"); if (!el) return;
        let t = el.querySelector(".as-wait");
        if (!t) { t = document.createElement("span"); t.className = "as-wait"; el.appendChild(t); el.classList.add("long"); }
        t.textContent = text; scroll();
      },
      note(text, link) {   // a quiet line under a reply: a backup is answering, your ChatGPT plan is in use
        const el = document.createElement("div");
        el.className = "as-note"; el.textContent = text;
        if (link) {
          const b = document.createElement("button");
          b.type = "button"; b.className = "as-link"; b.textContent = link.label;
          b.onclick = () => call("lumen:pip:act:" + link.id);
          el.append(" ", b);
        }
        host.appendChild(el); scroll();
      },
      unthink() { host.querySelectorAll(".as-think").forEach((x) => x.remove()); },
      confirm(ev) {
        api.unthink();
        const was = host.querySelector(`.as-confirm[data-id="${ev.id}"]`);
        if (was) { was.classList.remove("done", "no"); return; }   // (sent again: it's still waiting, so its buttons come back)
        const el = document.createElement("div");
        el.className = "as-confirm"; el.dataset.id = ev.id;
        el.innerHTML = `<div class="t">${esc(ev.title)}</div><div class="d">${esc(ev.detail || "")}</div>
          <div class="b"><button class="as-no">Not now</button><button class="as-yes">${esc(ev.button || "Do it")}</button></div>`;
        el.querySelector(".as-yes").onclick = () => { el.classList.add("done"); call(`lumen:pip:confirm:${ev.id}:1`); };
        el.querySelector(".as-no").onclick = () => { el.classList.add("done", "no"); call(`lumen:pip:confirm:${ev.id}:0`); };
        host.appendChild(el); pop(el, "pip"); scroll();
        // Enter does it in Pip's own window. On the main window's page a card's or deck's own script runs too, so a change
        // there needs a click or a typed "yes" (assistant._by_hand): the keyboard stays in the message box for that.
        if (host.closest(".as-panel")) setTimeout(() => el.querySelector(".as-yes").focus(), 50);
      },
      changed(text, label, follow) {
        const el = document.createElement("div");
        el.className = "as-changed";
        el.innerHTML = `<span>✓ ${esc(text)}</span>${label ? '<button class="as-undo">Undo</button>' : ""}`;
        host.appendChild(el); pop(el, "pip");
        // the next step it suggests (e.g. the moved cards are suspended): one tap says yes, as if you'd typed it
        let fb = null;
        if (follow && follow.label && follow.ask) {
          fb = document.createElement("button");
          fb.type = "button"; fb.className = "as-chip as-follow"; fb.textContent = follow.label; fb.dataset.ask = follow.ask;
          fb.onclick = () => { fb.remove(); api.add("me", follow.ask); call("lumen:pip:ask:" + follow.ask); };
          host.appendChild(fb); pop(fb, "pip");
        }
        // Undo says "Undo ✓" only once Python answers that it's undone (the "undo" event): a press it couldn't count,
        // or another change in the way, leaves it to press again. It stays focusable meanwhile (aria-disabled, not
        // disabled), so the keyboard isn't thrown off it.
        const ub = el.querySelector(".as-undo");
        if (ub) {
          ub.dataset.label = label; ub._follow = fb;
          ub.onclick = (e) => {
            if (ub.disabled || ub.getAttribute("aria-disabled") === "true") return;
            ub._key = !e.detail;   // (a click from Enter or Space has no click count)
            ub.setAttribute("aria-disabled", "true"); ub.textContent = "Undoing…"; call("lumen:pip:undo:" + label);
          };
        }
        scroll();
      },
      choices(list) {   // buttons under a reply: a question's choices, or the next step; a tap sends it as if typed
        host.querySelectorAll(".as-choices").forEach((x) => x.remove());   // (only the newest set is live)
        const row = document.createElement("div");
        row.className = "as-choices"; row.setAttribute("role", "group");
        list.slice(0, 4).forEach((c, i) => {
          const b = document.createElement("button");
          // (data-ask: the words it sends, which assistant._PRESS notes on your real press)
          b.type = "button"; b.className = "as-chip as-follow"; b.style.setProperty("--i", i); b.textContent = c.label; b.dataset.ask = c.ask;
          b.onclick = () => { row.remove(); api.add("me", c.label); call("lumen:pip:ask:" + c.ask); };
          row.appendChild(b);
        });
        host.appendChild(row); scroll();
      },
      error(text, action) {   // never a dead end: one thing you can do about it
        const el = api.add("pip", text); el.classList.add("err");
        if (!action) return;
        const b = document.createElement("button");
        b.type = "button"; b.className = "as-keybtn"; b.textContent = action.label;
        b.onclick = () => {
          b.disabled = true;
          call("lumen:pip:act:" + action.id);
          if (action.id === "fix" || action.id === "backup") closeAll();
        };
        host.appendChild(b); scroll();
      },
      needKey(ev) {   // "Connect AI to Pip": your ChatGPT plan, or a free Groq key, right here
        let el = host.querySelector(".as-brain:not(.done)");
        if (!el) {
          el = document.createElement("div");
          el.className = "as-confirm as-brain"; el.setAttribute("role", "group");
          el._step = ""; el._s = {};
          wireCard(el, api);
          host.appendChild(el); pop(el, "pip");
        }
        else if (ev && ev.type === "needkey" && el !== host.lastElementChild) { host.appendChild(el); pop(el, "pip"); }   // answer under the newest question
        if (ev && ev.setup) el._s = ev.setup;
        el._only = ev && ev.only === "plan";
        paintCard(el); scroll();
      },
      later(card) {   // after "Not now": one quiet line instead of the card, with a way to bring it back
        host.querySelectorAll(".as-later").forEach((x) => x.remove());
        const el = document.createElement("div");
        el.className = "as-note as-later";
        el.textContent = "Connect AI any time for the trickier things.";
        const b = document.createElement("button");
        b.type = "button"; b.className = "as-link"; b.textContent = "Connect AI";
        b.onclick = () => { call("lumen:pip:later:0"); el.remove(); api.needKey(card || {}); };
        el.append(" ", b);
        host.appendChild(el); pop(el, "pip"); scroll();
      },
      setup(ev) {
        host.querySelectorAll(".as-brain:not(.done)").forEach((el) => {
          el._s = ev.setup || el._s;
          if (ev.done) { el.classList.add("done"); el._label = ev.label || ""; }
          paintCard(el);
        });
      },
      handle(ev) {
        if (ev.type === "thinking") api.think(ev);
        else if (ev.type === "wait") api.wait(ev.text);
        else if (ev.type === "note") api.note(ev.text, ev.link);
        else if (ev.type === "setup") api.setup(ev);
        else if (ev.type === "reply") { api.add("pip", ev.text); if (ev.chips && ev.chips.length) api.choices(ev.chips); }
        else if (ev.type === "picked")   // "yes" or "no" typed instead of pressing the card's button
          host.querySelectorAll(`.as-confirm[data-id="${ev.id}"]`).forEach((x) => x.classList.add("done", ...(ev.ok ? [] : ["no"])));
        else if (ev.type === "confirm") api.confirm(ev);
        else if (ev.type === "resolved" && !ev.ok && ev.id)   // set aside by a new message: no longer clickable
          host.querySelectorAll(`.as-confirm[data-id="${ev.id}"]`).forEach((x) => x.classList.add("done", "no"));
        else if (ev.type === "changed") api.changed(ev.text, ev.label, ev.follow);
        else if (ev.type === "undo")   // the answer to an Undo button that's waiting (above)
          host.querySelectorAll(".as-undo[aria-disabled=true]").forEach((b) => {
            if (b.dataset.label !== ev.label) return;
            b.removeAttribute("aria-disabled"); b.textContent = ev.ok ? "Undo ✓" : "Undo";
            if (!ev.ok) return;
            // (a disabled button drops the keyboard onto the page: if you pressed it with a key, it goes back to the
            // message box you tabbed from; after a click it stays with the page, so Space still reviews)
            const kb = b._key && document.activeElement === b;
            b.disabled = true; if (b._follow) b._follow.remove();
            const box = kb && b.closest(".as-root, .as-bubbles"), input = box && box.querySelector(".as-input, .as-say input");
            if (input) input.focus({ preventScroll: true });
          });
        else if (ev.type === "error") { api.unthink(); api.error(ev.text, ev.action); }
        else if (ev.type === "needkey") { api.unthink(); api.needKey(ev); }
        else if (ev.type === "idle") api.unthink();
      },
      fill(log, busy) {
        api.clear();
        for (const m of log) api.add(m.who, m.text, false);
        if (busy) api.think();
      },
    };
    return api;
  }

  /* ---------------- "Connect AI to Pip" (the card in the chat) -------------- */
  function paintCard(el) {
    const s = el._s || {}, plan = s.plan || {}, groq = s.groq || {}, name = esc(NAME());
    const pst = (plan.state || {}), off = pst.detail === "Plan use off", again = pst.detail === "Sign in again";
    const bad = (r) => (r && r.result && !r.result.ok && r.result.text ? `<div class="as-bmsg" role="alert">${esc(r.result.text)}</div>` : "");
    const links = (items) => `<div class="as-links">${items.map(([k, t]) => `<button type="button" class="as-link" data-b="${k}">${t}</button>`).join('<span aria-hidden="true">·</span>')}</div>`;
    const spin = (t) => `<div class="t as-busy"><span class="as-spin" aria-hidden="true"></span>${t}</div>`;
    let h;
    if (el.classList.contains("done")) {
      h = `<div class="t as-ok"><svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true"><path d="M3.2 8.6l3.1 3.1 6.5-7.4" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"/></svg>Connected</div>
        <div class="d">${name} is using ${esc(el._label || "its new AI")}.</div>`;
    } else if (plan.busy === "opening") {
      h = `<div class="t">${el._only ? "Reconnect ChatGPT" : `Connect AI to ${name}`}</div><div class="b"><button type="button" class="as-siwc" disabled>Opening ChatGPT…</button></div>`;
    } else if (plan.busy === "waiting") {
      h = `${spin("Finish signing in in your browser")}<div class="d">ChatGPT opened in your browser. Come back here when you're done.</div>
        ${links([["again", "Open the page again"], ["copy", "Copy link"], ["cancel", "Cancel"]])}`;
    } else if (plan.busy === "checking") {
      h = spin("Checking your ChatGPT plan…");
    } else if (groq.busy === "checking") {
      h = spin("Checking your Groq key…");
    } else if (el._step === "groq" && !el._only && s.paste === false) {
      // (study and review screens can hold a deck's own scripts, so keys are pasted in Profile instead)
      h = `<div class="t">Paste your Groq key in Profile</div>
        <div class="d">Groq opened in your browser. Sign in, choose Create API Key and copy the key. Then paste it in Profile, where it's checked right away.</div>
        <div class="b"><button type="button" class="as-yes" data-b="profile-groq">Paste it in Profile</button></div>
        ${links([["groq", "Open Groq again"], ["back", "Back"]])}`;
    } else if (el._step === "groq" && !el._only) {
      h = `<div class="t">Paste your Groq key</div>
        <div class="d">Groq opened in your browser. Sign in, choose Create API Key, copy the key and paste it here.</div>${bad(groq)}
        <div class="as-keyrow"><input class="as-key" type="password" placeholder="Paste your Groq key" aria-label="Groq key" autocomplete="off" spellcheck="false"></div>
        ${links([["groq", "Open Groq again"], ["back", "Back"]])}`;
    } else if (el._only) {
      h = `<div class="t">Reconnect ChatGPT</div><div class="d">${off ? "Let Lumen use your ChatGPT plan again, and I'll pick up where we left off." : "Sign in again, and I'll pick up where we left off."}</div>${bad(plan)}
        <div class="b"><button type="button" class="as-siwc" data-b="${off ? "allow" : "signin"}">${off ? "Allow plan use" : "Continue with ChatGPT"}</button></div>`;
    } else {
      h = `<div class="t">Connect AI to ${name}</div>
        <div class="d">Pay for ChatGPT? Use your plan, no key needed. If not, Groq is free and takes about a minute. I'll answer as soon as I'm connected.<br><b>Tip:</b> add more than one free key later (Gemini, OpenRouter) in Profile, and I'll switch between them when one runs out, for the most free use.</div>${bad(plan)}
        <div class="b"><button type="button" class="as-siwc" data-b="${off ? "allow" : "signin"}">${off ? "Allow plan use" : again ? "Sign in to ChatGPT again" : "Continue with ChatGPT"}</button>
        <button type="button" class="as-yes" data-b="groq">Use Groq (free)</button></div>
        ${links([["more", "More choices"], ["later", "Not now"]])}`;
    }
    el.setAttribute("aria-label", el._only ? "Reconnect ChatGPT" : `Connect AI to ${NAME()}`);
    el.classList.toggle("dk", getComputedStyle(document.documentElement).colorScheme === "dark");
    // what a screen reader hears: one polite live line beside the card (the card itself is re-drawn)
    const said = el.classList.contains("done") ? `Connected. ${NAME()} is using ${el._label || "its new AI"}.`
      : plan.busy === "opening" ? "Opening ChatGPT." : plan.busy === "waiting" ? "Finish signing in in your browser."
      : plan.busy === "checking" ? "Checking your ChatGPT plan." : groq.busy === "checking" ? "Checking your Groq key."
      : ((plan.result && !plan.result.ok && plan.result.text) || (groq.result && !groq.result.ok && groq.result.text) || "");
    if (!el._live) { el._live = document.createElement("div"); el._live.className = "as-sr"; el._live.setAttribute("aria-live", "polite"); }
    if (!el._live.isConnected) el.after(el._live);
    if (said !== el._said) { el._said = said; el._live.textContent = said; }
    if (el._h === h) return;   // nothing changed: leave focus and anything half-typed alone
    const act = document.activeElement, inside = el.contains(act);
    const keep = inside && act.dataset ? act.dataset.b : null;
    const kin = el.querySelector(".as-key"), kval = kin ? kin.value : "", kfoc = !!kin && act === kin;
    el.innerHTML = h; el._h = h;
    const k2 = el.querySelector(".as-key");
    if (k2 && kval) k2.value = kval;
    let f = (kfoc && k2) || (keep && el.querySelector(`[data-b="${keep}"]`)) || (el._focusKey && k2);
    if (!f && inside) {   // the focused control was re-drawn (e.g. a button turned into a spinner): stay in the card
      el.tabIndex = -1;
      f = el.querySelector('[data-b="cancel"], .as-key, button:not([disabled])') || el;
    }
    if (f) { el._focusKey = false; f.focus({ preventScroll: true }); }
  }
  // "Not now": the card folds away (the messages below close up after it) and a quiet line takes its place; chats
  // open with that line until Anki restarts, or until you ask for something that needs AI
  function putAway(el, api) {
    call("lumen:pip:later:1");
    const card = { setup: el._s, only: "" };
    const done = () => { if (el._live) el._live.remove(); el.remove(); api.later(card); };
    if (reduce) return done();
    el.style.overflow = "hidden"; el.style.pointerEvents = "none";
    const gap = parseFloat(getComputedStyle(el.parentElement).rowGap) || 0;   // (its gap in the column closes too)
    el.animate([{ opacity: 1, height: el.offsetHeight + "px" },
      { opacity: 0, height: "0px", paddingTop: "0px", paddingBottom: "0px", borderTopWidth: "0px", borderBottomWidth: "0px", marginTop: -gap + "px" }],
      { duration: ms(260), easing: "cubic-bezier(.2,.8,.2,1)", fill: "forwards" }).onfinish = done;
  }
  function wireCard(el, api) {
    const submit = (i) => {
      const v = i.value.trim(); if (!v) return;
      i.value = "";
      el._focusKey = true;   // back to the field if the key doesn't work
      el._s = { ...(el._s || {}), groq: { ...((el._s || {}).groq || {}), busy: "checking", result: null } };
      call("lumen:pip:brain:key:" + JSON.stringify(v));
      paintCard(el);
    };
    el.addEventListener("click", (e) => {
      const b = e.target.closest("[data-b]"); if (!b || b.disabled) return;
      const k = b.dataset.b, s = el._s || (el._s = {});
      if (k === "signin" || k === "allow") { s.plan = { ...(s.plan || {}), busy: "opening", result: null }; paintCard(el); call("lumen:pip:brain:" + k); }
      else if (k === "groq") { el._step = "groq"; el._focusKey = true; paintCard(el); call("lumen:pip:brain:groq"); }
      else if (k === "back") { el._step = ""; paintCard(el); }
      else if (k === "cancel") call("lumen:pip:brain:cancel");
      else if (k === "again") call("lumen:pip:brain:again");
      else if (k === "copy") { call("lumen:pip:brain:copy"); b.textContent = "Copied"; setTimeout(() => { if (b.isConnected) b.textContent = "Copy link"; }, 1600); }
      else if (k === "more") { call("lumen:pip:key"); closeAll(); }
      else if (k === "profile-groq") call("lumen:pip:key:groq");   // the chat stays: it says Connected when the key works
      else if (k === "later") putAway(el, api);
    });
    el.addEventListener("paste", (e) => { const i = e.target.closest(".as-key"); if (i) setTimeout(() => submit(i), 0); });
    el.addEventListener("keydown", (e) => {
      const i = e.target.closest(".as-key"); if (!i || e.key === "Escape") return;
      e.stopPropagation();   // typing a key never reaches Anki's shortcuts or the bar
      if (e.key === "Enter") { e.preventDefault(); submit(i); }
    });
    // while the key field has focus, Anki's single-key review shortcuts stay quiet
    el.addEventListener("focusin", (e) => { if (e.target.closest(".as-key")) call("lumen:pip:focus:1"); });
    el.addEventListener("focusout", (e) => { if (e.target.closest(".as-key")) call("lumen:pip:focus:0"); });
  }

  /* ================================================================= the bar */
  let bar = null;
  function buildBar() {
    const root = document.createElement("div");
    root.className = "as-root";
    root.innerHTML = `<div class="as-scrim"></div>
      <div class="as-bar" role="dialog" aria-label="Search and ask ${esc(NAME())}">
        <div class="as-top">
          <div class="as-pipslot"></div>
          <input class="as-input" type="text" placeholder="Search, or ask ${esc(NAME())} anything…" autocomplete="off" spellcheck="false">
          <kbd class="as-kbd">esc</kbd>
        </div>
        <div class="as-body"><div class="as-results"></div><div class="as-chat"></div></div>
        <div class="as-foot"><span><kbd>↑</kbd><kbd>↓</kbd> move</span><span><kbd>↵</kbd> open</span><span class="as-foot-ask"><kbd>Tab</kbd> ask ${esc(NAME())}</span></div>
      </div>`;
    document.body.appendChild(root);
    const b = {
      root, scrim: root.querySelector(".as-scrim"), panel: root.querySelector(".as-bar"),
      input: root.querySelector(".as-input"), results: root.querySelector(".as-results"),
      chatEl: root.querySelector(".as-chat"), body: root.querySelector(".as-body"), slot: root.querySelector(".as-pipslot"),
      items: [], sel: 0, seq: 0, mode: "find", data: null, found: null, foundQ: "", asked: {}, docked: false, p: { x: 0, v: 0 },
    };
    b.convo = Convo(b.chatEl, { scroller: b.body });
    b.scrim.addEventListener("mousedown", () => closeBar());
    b.input.addEventListener("input", () => { if (b.mode === "chat") return; query(); });
    b.input.addEventListener("focus", () => call("lumen:pip:focus:1"));
    b.input.addEventListener("blur", () => setTimeout(() => { if (!bar || !bar.open) call("lumen:pip:focus:0"); }, 50));
    b.input.addEventListener("keydown", barKey);
    b.results.addEventListener("mousemove", (e) => { const r = e.target.closest(".as-item"); if (r) select(+r.dataset.i, false); });
    b.results.addEventListener("pointerdown", (e) => { const r = e.target.closest(".as-item"); if (r) { select(+r.dataset.i, false); r.classList.add("down"); } });
    b.results.addEventListener("pointerup", () => b.results.querySelectorAll(".down").forEach((x) => x.classList.remove("down")));
    b.results.addEventListener("click", (e) => { const r = e.target.closest(".as-item"); if (r) choose(+r.dataset.i); });
    return b;
  }

  function openBar() {
    if (!bar) bar = buildBar();
    if (bar.open) { bar.input.focus(); bar.input.select(); return; }
    bar.resume = keep && !!(bub && bub.open);   // a kept-open chat steps aside for the bar, and comes back after
    closeBubble(true, "bar");
    const reopening = bar.root.classList.contains("on");   // caught mid-close: keep its state, reverse from here
    bar.open = true;
    // Ctrl+K during a finish's celebration: you've moved on, so it ends here without its games, as Esc ends it (Python
    // drops games still on their way: lumen:spot:shown). The bar comes up on top while the celebration fades.
    if (window.__lumenFinaleSkip) __lumenFinaleSkip(false);
    // over the games (a finish's, or a game you picked) the bar comes up on top of them too, and the keyboard goes back
    // to the game when it closes (games.js leaves your keys to the bar meanwhile)
    const game = document.querySelector(".lg"), over = !!(game || document.querySelector(".lf-scrim"));
    const back = document.activeElement;
    bar.back = game ? (game.contains(back) ? back : game.querySelector(".lg-sheet")) : null;
    bar.root.classList.toggle("over", over);
    bar.root.classList.add("on");
    if (!reopening) {
      bar.mode = "find"; bar.panel.classList.remove("chatting");
      bar.input.value = ""; bar.input.placeholder = `Search, or ask ${NAME()} anything…`;
      bar.chatEl.innerHTML = ""; bar.results.innerHTML = "";
      bar.found = null; bar.foundQ = ""; bar.moved = false;
    }
    bar.root.style.pointerEvents = "";
    paintBar(bar.p.x);   // paint the starting frame before it shows
    spring(bar.p, 1, { response: 0.42, damping: 1 }, paintBar);
    call("lumen:spot:shown:1");   // the top and bottom bars dim with the page (their own web views: celebrate.bars_dim)
    // Pip hops into the bar (over a game, or flying home from its celebration, it stays put: the bar shows its still
    // picture)
    const m = over ? null : MASCOT();
    bar.docked = !!(m && m.dock(() => bar.slot.getBoundingClientRect()));
    bar.slot.innerHTML = bar.docked ? "" : MINI(44);
    if (bar.docked) setTimeout(() => window.lumenMascot && lumenMascot.follow(), ms(440));
    setTimeout(() => bar.input.focus(), 30);
    call("lumen:spot:open", (d) => { bar.data = d || { actions: [] }; render(); });
    popupFlag();
  }

  // the games opened while the bar is up (a game picked from the Tools menu, or a finish's games already on their way):
  // the bar stays on top and keeps the keyboard, its Pip goes still, and Esc then hands the keyboard to the game
  function raise(game) {
    if (!bar || !bar.open || !game) return;
    bar.back = game.querySelector(".lg-sheet");
    if (!bar.root.classList.contains("over")) {
      bar.root.classList.add("over");
      if (bar.docked && window.lumenMascot) lumenMascot.undock();
      bar.docked = false; bar.slot.innerHTML = MINI(44);
    }
    bar.input.focus({ preventScroll: true });
  }

  function closeBar() {
    if (!bar || !bar.open) return;
    bar.open = false;
    bar.enterFor = null; clearTimeout(bar.et);
    popupFlag();
    call("lumen:pip:focus:0");
    call("lumen:spot:shown:0");
    if (bar.mode === "chat") call("lumen:pip:closed:" + (keep ? "bar" : "user"));
    if (bar.resume) { bar.resume = false; setTimeout(() => openBubble({ passive: true }), ms(260)); }
    if (bar.docked && window.lumenMascot) lumenMascot.undock();
    bar.docked = false;
    bar.root.style.pointerEvents = "none";   // clicks fall through while it leaves
    bar.input.blur();
    if (bar.back && bar.back.isConnected) bar.back.focus({ preventScroll: true });
    bar.back = null;
    // same path out as in: back up and away
    spring(bar.p, 0, { response: 0.3, damping: 1 }, paintBar, () => { if (!bar.open) bar.root.classList.remove("on"); });
  }
  function paintBar(p) {
    const q = Math.max(0, Math.min(1.02, p));
    bar.scrim.style.opacity = Math.min(1, q);
    bar.panel.style.opacity = Math.min(1, q * 1.4);
    bar.panel.style.transform = `translateY(${(1 - q) * -16}px) scale(${0.955 + 0.045 * q})`;
    bar.panel.style.filter = q > 0.985 ? "" : `blur(${(1 - q) * 6}px)`;   // materialise, don't just fade
  }

  const looksLikeAsk = (q) => { q = q.trim(); const n = q.split(/\s+/).length;
    return /\?$/.test(q) || n >= 4 || (n >= 2 && /^(how|what|why|when|which|who|can|could|should|make|create|tag|suspend|unsuspend|find|show|help|explain|start|set|add|give|tell|plan)\b/i.test(q)); };

  function score(t, q) {
    t = t.toLowerCase(); if (!q) return 1;
    if (t.startsWith(q)) return 900 - t.length;
    const i = t.indexOf(q); if (i >= 0) return (/\W/.test(t[i - 1] || " ") ? 700 : 500) - t.length;
    if (q.length > 6) return 0;
    // letters in order, read as an abbreviation: the first starts a word, and each next one follows the one before with
    // only vowels left out ("brws", "snc") or starts a later word ("cai" is Connect AI apps). Letters scattered anywhere
    // matched a deck's name to an unrelated action ("pharm" in "Physical remote").
    const ab = q.replace(/\s/g, "");
    const fits = (i, j) => {   // ab from j on, the letter before it matched at t[i - 1] (none yet: j is 0)
      if (j === ab.length) return true;
      for (let k = i; k < t.length; k++) {
        const near = j > 0 && /^[aeiouy]*$/.test(t.slice(i, k));
        if (t[k] === ab[j] && (near || /\W/.test(t[k - 1] || " ")) && fits(k + 1, j + 1)) return true;
      }
      return false;
    };
    return fits(0, 0) ? 100 - t.length : 0;
  }

  // the bar's actions for what's typed: the best few. A family named by its label ("theme" for "Theme: Glass",
  // "Theme: Midnight"…) is listed whole, in the menu's order, like Tools > Lumen > Theme; ranked, the shortest names
  // won and Misty pines and Follow Anki never showed. Then the best of the rest.
  function rankActions(list, q) {
    const ql = q.toLowerCase();
    const scored = list.map((a, n) => ({ a, n, s: Math.max(score(a.t, ql), score(a.k, ql) - 200) })).filter((x) => x.s > 0)
      .sort((x, y) => y.s - x.s || x.n - y.n);
    const fam = (t) => (/^([^:]{2,20}): /.exec(t) || [])[1];
    const named = ql.length >= 4 ? ql.replace(/:$/, "") : "";
    const whole = named ? scored.filter((x) => { const f = fam(x.a.t); return f && f.toLowerCase().startsWith(named); }) : [];
    if (whole.length > 1) return [...whole.sort((x, y) => x.n - y.n), ...scored.filter((x) => !whole.includes(x)).slice(0, 1)].map((x) => x.a);
    return scored.slice(0, q ? 4 : 7).map((x) => x.a);
  }

  // What you typed decides which section leads, so Enter on a deck's name opens that deck: Actions, Decks and Tags in
  // order of their best match (a deck's own name counts a little extra, as in assistant.find, so at an even match a
  // deck leads a tag). An action matched only by its letters in order steps aside once a deck or tag has the typed
  // words themselves.
  function sections(acts, f, q) {
    const ql = q.toLowerCase(), best = (list, fn) => list.reduce((m, x) => Math.max(m, fn(x)), 0);
    const named = (bonus) => (x) => Math.max(score(x.name, ql) + bonus, score([...(x.path || []), x.name].join(" "), ql));
    const ds = q ? best(f.decks || [], named(50)) : 0, ts = q ? best(f.tags || [], named(0)) : 0;
    if (q && Math.max(ds, ts) >= 300) acts = acts.filter((a) => a.t.toLowerCase().includes(ql) || a.k.toLowerCase().includes(ql));
    const as = q ? best(acts, (a) => Math.max(score(a.t, ql), score(a.k, ql) - 200)) : 1;
    return [["Actions", as, acts], ["Decks", ds, f.decks || []], ["Tags", ts, f.tags || []]]
      .map((x, n) => [x, n]).sort((x, y) => y[0][1] - x[0][1] || x[1] - y[1]).map(([x]) => [x[0], x[2]]);
  }

  function query() {
    const q = bar.input.value.trim();
    bar.moved = false; bar.enterFor = null;
    if (!q) bar.found = null;   // otherwise keep showing the last results until the new ones arrive
    render();
    clearTimeout(bar.t);
    if (!q) return;
    const seq = ++bar.seq;
    bar.asked[seq] = q;
    bar.t = setTimeout(() => call(`lumen:spot:q:${seq}:${q}`), 120);
  }

  function glide(change) {
    const body = bar.body;
    const from = body.getBoundingClientRect().height;   // live value, even mid-animation
    body.getAnimations().forEach((a) => a.cancel());
    change();
    const to = body.getBoundingClientRect().height;
    if (reduce || !bar.open || Math.abs(to - from) < 2) return;
    body.style.overflow = "hidden";
    body.animate([{ height: from + "px" }, { height: to + "px" }], { duration: ms(260), easing: "cubic-bezier(.2,.8,.2,1)" })
      .onfinish = () => (body.style.overflow = "");
  }
  function render() {
    if (!bar || bar.mode !== "find") return;
    glide(renderNow);
  }
  function renderNow() {
    const q = bar.input.value.trim(), d = bar.data || { actions: [] };
    const items = [];
    const ask = q ? { kind: "ask", icon: I.spark, t: `Ask ${esc(NAME())} <b>“${esc(q)}”</b>`, sub: d.ai ? "" : "Everyday requests work without AI; AI does the rest" } : null;
    if (!q && d.log && d.log.length) items.push({ kind: "resume", icon: I.chat, t: `Continue chatting with ${esc(NAME())}`, sub: esc(d.log[d.log.length - 1].text.slice(0, 70)) });
    // what the typed words ask for (understood without AI): first, and Enter does it, after a preview for any change
    const got = bar.found && bar.foundQ === q && bar.found.intent;
    if (got) items.push({ kind: "do", icon: I.act, t: esc(got.t), sub: esc(got.sub || "") });
    if (ask && looksLikeAsk(q)) items.push(ask);
    const acts = rankActions(d.actions.filter((a) => !(got && got.id && a.id === got.id)), q);   // (the first row already does it)
    const sec = (name, list) => { if (list.length) { items.push({ kind: "sec", t: name }); items.push(...list); } };
    const f = bar.found || {};
    const rows = {
      Actions: (a) => ({ kind: "act", id: a.id, icon: I[a.ic] || I.act, t: esc(a.t) }),
      Decks: (x) => ({ kind: "deck", id: x.id, icon: I.deck, t: esc(x.name), sub: esc(x.path.join(" › ")), right: x.due ? `${x.due} due` : "" }),
      Tags: (x) => ({ kind: "tag", id: x.tag, icon: I.tag, t: esc(x.name), sub: esc(x.path.join(" › ")) }),
    };
    for (const [name, list] of sections(acts, f, q)) sec(name, list.map(rows[name]));
    sec("Cards", (f.cards || []).map((x) => ({ kind: "card", id: x.id, icon: I.card, t: esc(x.text), sub: esc(x.deck) })));
    if (q && (f.cards || []).length) items.push({ kind: "search", id: q, icon: I.search, t: `Show all cards matching <b>“${esc(q)}”</b>`, sub: "in the Browser" });
    if (ask && !looksLikeAsk(q)) items.push(ask);
    // a study question goes to your Explain site in the sidebar (your assistant only helps with Anki itself)
    if (q) items.push({ kind: "explain", icon: I.search, t: `Explain <b>“${esc(q)}”</b>`, sub: "Ask your Explain site, beside your cards" });
    bar.items = items;
    let i = 0;
    bar.results.innerHTML = items.map((it) => it.kind === "sec" ? `<div class="as-sec">${it.t}</div>` :
      `<div class="as-item k-${it.kind}" data-i="${i++}"><span class="ic">${it.icon}</span><span class="tx"><span class="t">${it.t}</span>${it.sub ? `<span class="s">${it.sub}</span>` : ""}</span>${it.right ? `<span class="r">${esc(it.right)}</span>` : ""}</div>`).join("");
    bar.list = items.filter((x) => x.kind !== "sec");
    bar.sel = 0; select(0, false);
    if (!q && !items.length) bar.results.innerHTML = `<div class="as-empty">Type to find any deck, tag or card, or ask ${esc(NAME())} in plain English.</div>`;
  }

  function select(i, scroll = true) {
    if (!bar.list || !bar.list.length) return;
    bar.sel = (i + bar.list.length) % bar.list.length;
    bar.results.querySelectorAll(".as-item").forEach((el) => el.classList.toggle("sel", +el.dataset.i === bar.sel));
    const el = bar.results.querySelector(`.as-item[data-i="${bar.sel}"]`);
    if (el && scroll) el.scrollIntoView({ block: "nearest" });
  }

  function choose(i) {
    const it = bar.list && bar.list[i]; if (!it) return;
    const typed = bar.input.value.trim();   // (read before the bar closes)
    if (it.kind === "ask") return startChat(bar.input.value.trim());
    if (it.kind === "do") return startChat(typed, true);
    if (it.kind === "resume") return startChat("");
    closeBar();
    const go = (cmd) => call(cmd);
    if (it.kind === "act") go("lumen:spot:act:" + it.id);
    else if (it.kind === "deck") (window.lumenLeave || ((f) => f()))(() => go("lumen:spot:deck:" + it.id));
    else if (it.kind === "tag") go("lumen:spot:tag:" + it.id);
    else if (it.kind === "card") go("lumen:spot:card:" + it.id);
    else if (it.kind === "search") go("lumen:spot:search:" + it.id);
    else if (it.kind === "explain") go("lumen:spot:explain:" + typed);
  }

  function startChat(first, local) {
    bar.mode = "chat";
    bar.panel.classList.add("chatting");
    bar.results.innerHTML = "";
    bar.input.value = ""; bar.input.placeholder = `Message ${NAME()}…`;
    call("lumen:pip:history", (h) => {
      bar.convo.fill((h && h.log) || [], h && h.busy);
      if (first) { bar.convo.add("me", first); call((local ? "lumen:pip:do:" : "lumen:pip:ask:") + first); }
      else if (h && (!h.ai || h.card === "plan") && !(h.later && h.card !== "plan")) bar.convo.needKey({ setup: h.setup, only: h.card === "plan" ? "plan" : "" });
    });
  }

  function barKey(e) {
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); if (bar.mode === "chat" && bar.input.value) { bar.input.value = ""; return; } closeBar(); return; }
    if (bar.mode === "chat") {
      if (e.key === "Enter" && bar.input.value.trim()) { e.preventDefault(); const t = bar.input.value.trim(); bar.input.value = ""; bar.convo.add("me", t); call("lumen:pip:ask:" + t); }
      else if (e.key === "Backspace" && !bar.input.value) { bar.mode = "find"; bar.panel.classList.remove("chatting"); bar.chatEl.innerHTML = ""; bar.input.placeholder = `Search, or ask ${NAME()} anything…`; render(); }
      return;
    }
    if (e.key === "ArrowDown") { e.preventDefault(); bar.moved = true; select(bar.sel + 1); }
    else if (e.key === "ArrowUp") { e.preventDefault(); bar.moved = true; select(bar.sel - 1); }
    else if (e.key === "Enter") {
      e.preventDefault();
      // typed fast and Enter at once: it opens the top row for these words, once the search has them (not a row left
      // over from the last few letters), unless you picked a row with the arrows
      const q = bar.input.value.trim();
      if (q && bar.foundQ !== q && !bar.moved && !e.repeat) {
        bar.enterFor = q; clearTimeout(bar.et);
        bar.et = setTimeout(() => { if (bar.enterFor === q) { bar.enterFor = null; choose(bar.sel); } }, 900);
        return;
      }
      choose(bar.sel);
    }
    else if (e.key === "Tab" && bar.input.value.trim()) { e.preventDefault(); startChat(bar.input.value.trim()); }
  }

  /* ================================================================= Pip's chat (bubbles / window) */
  function buildChat(extraClass, onClose) {
    const root = document.createElement("div");
    root.className = "as-bubbles " + extraClass;
    root.innerHTML = `<div class="as-head"><span class="as-head-pip">${MINI(26)}</span><b>${esc(NAME())}</b><span class="as-head-sp"></span>
        <button type="button" class="as-hbtn as-new" title="New chat">${I.fresh}</button>
        <button type="button" class="as-hbtn as-x" title="Close (Esc)">${I.x}</button></div>
      <div class="as-stack"></div>
      <form class="as-say"><input type="text" placeholder="Ask ${esc(NAME())} anything…" autocomplete="off" spellcheck="false"><button type="submit" class="as-send" title="Send">${I.send}</button></form>`;
    document.body.appendChild(root);
    const c = { root, stack: root.querySelector(".as-stack"), input: root.querySelector("input"), p: { x: 0, v: 0 } };
    c.convo = Convo(c.stack, { scroller: c.stack });
    root.querySelector(".as-x").onclick = () => onClose();
    root.querySelector(".as-new").onclick = () => {
      call("lumen:pip:reset"); c.convo.clear();
      call("lumen:pip:history", (h) => { greet(c, { ...(h || {}), log: [] }); paintChips(c, { ...(h || {}), log: [] }); c.convo.end(); });   // (after the reset: messages arrive in order)
      c.input.focus();
    };
    root.querySelector("form").onsubmit = (e) => {
      e.preventDefault(); const t = c.input.value.trim(); if (!t) return;
      c.input.value = ""; c.convo.add("me", t); call("lumen:pip:ask:" + t);
    };
    c.input.addEventListener("focus", () => call("lumen:pip:focus:1"));
    c.input.addEventListener("blur", () => call("lumen:pip:focus:0"));
    // a kept-open chat while a remote is in use (Remote buttons or the Phone remote): an empty box gives
    // the keyboard back to the card 10 s after your last key, so a remote's Enter or Space reaches the card
    let idle = 0;
    const remoteOn = () => !!(window.__lumenRemoteOn || window.__lumenPhoneOn);
    const idleCheck = () => {
      clearTimeout(idle);
      if (!keep || extraClass === "as-panel" || !remoteOn()) return;
      idle = setTimeout(() => {
        if (keep && remoteOn() && document.activeElement === c.input && !c.input.value.trim()) c.input.blur();
      }, 10000);
    };
    ["focus", "input", "keydown"].forEach((t) => c.input.addEventListener(t, idleCheck));
    c.input.addEventListener("blur", () => clearTimeout(idle));
    root.addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      e.preventDefault(); e.stopPropagation();
      // a kept-open chat stays: Escape just steps out of it, so the card's keys work again (✕ closes it)
      if (keep && extraClass !== "as-panel") { if (root.contains(document.activeElement)) document.activeElement.blur(); }
      else onClose();
    });
    mountChips(c);
    return c;
  }

  /* ---------------- suggestion chips: a tap starts a request in the message box ----------------
     Shown above the message box until the conversation starts (and again after New chat). Python picks
     them for the screen you're on (reviewing: "Suspend this card"; Browse with a selection: "Move selected
     to…"); these are the fallback. One that ends in "…" is finished by you; a whole question sends. */
  const CHIPS = [
    { label: "Unsuspend…", text: "Unsuspend the cards tagged " },
    { label: "Move cards…", text: "Move the cards tagged " },
    { label: "Filtered deck…", text: "Make a filtered deck of " },
    { label: "Due tomorrow?", text: "How many reviews are due tomorrow?", send: true },
    { label: "My weak spots", text: "What are my weak spots this week?", send: true },
    { label: "New deck…", text: "Make a deck called " },
  ];
  function mountChips(c) {
    const el = document.createElement("div");
    el.className = "as-chips"; el.hidden = true;
    el.setAttribute("role", "group"); el.setAttribute("aria-label", "Suggestions");
    const form = c.root.querySelector("form.as-say");
    c.root.insertBefore(el, form);
    c.chips = el;
    el.addEventListener("click", (e) => { const b = e.target.closest(".as-chip"); if (b) useChip(c, (el._list || [])[+b.dataset.i]); });
    // while a chip has focus, Anki's single-key review shortcuts stay quiet (Space presses the chip, not the card)
    el.addEventListener("focusin", () => call("lumen:pip:focus:1"));
    el.addEventListener("focusout", () => call("lumen:pip:focus:0"));
    form.addEventListener("submit", () => { if (c.stack.querySelector(".as-msg.me")) el.hidden = true; });   // the chat has started
  }
  function paintChips(c, h) {
    const el = c.chips; if (!el) return;
    const list = ((h && h.chips && h.chips.length) ? h.chips : CHIPS).slice(0, 6);
    const started = !!(h && h.log && h.log.some((m) => m.who === "me"));
    el._list = list;
    el.innerHTML = list.map((x, i) => `<button type="button" class="as-chip" data-i="${i}" style="--i:${i}"${x.send ? ` data-ask="${esc(x.text)}"` : ` title="${esc(x.text)}…"`}>${esc(x.label)}</button>`).join("");
    el.hidden = !h || started || !!(h && h.pending) || (h && h.card === "plan");
  }
  function useChip(c, chip) {
    if (!chip || !c.open || !c.root.classList.contains("on")) return;   // never into a chat that isn't open
    const form = c.root.querySelector("form.as-say");
    c.input.value = chip.text;
    c.input.focus();   // (also where the keyboard goes when a whole question sends and the chips step aside)
    if (chip.send) { if (form.requestSubmit) form.requestSubmit(); else form.dispatchEvent(new Event("submit", { cancelable: true })); return; }
    const n = c.input.value.length;
    c.input.setSelectionRange(n, n); c.input.scrollLeft = c.input.scrollWidth;   // the cursor waits at the end
  }
  function greet(c, h) {
    const card = { setup: h && h.setup, only: h && h.card === "plan" ? "plan" : "" };
    // the Connect AI card while there's no AI (after its Not now: one quiet line on a new chat, nothing in one under way)
    const ask = !!(h && (!h.ai || card.only)), quiet = ask && !!h.later && !card.only;
    if (h && h.log && h.log.length) { if (ask && !quiet) c.convo.needKey(card); return; }   // still waiting for AI
    c.convo.add("pip", h && h.ai ? "Hi! What can I help with? 🌱" : "Hi! Even without AI I can do the everyday things: try \u201csuspend this card\u201d, \u201cwhat's due tomorrow?\u201d or \u201cmake a filtered deck of my leeches\u201d. Connect me to AI for anything trickier.");
    if (quiet) c.convo.later(card);
    else if (ask) c.convo.needKey(card);
  }
  function loadHistory(c, max) {
    call("lumen:pip:history", (h) => {
      c.convo.fill(((h && h.log) || []).slice(-max), h && h.busy); greet(c, h);
      if (h && h.pending) c.convo.confirm(h.pending);   // a change still waiting for "Do it" (kept-open chats come back with it)
      paintChips(c, h);
      c.convo.end();   // the newest at the bottom, the Connect AI card's buttons and Not now with it
    });
  }

  // "Keep the chat open" (Profile → Your study assistant): clicking elsewhere doesn't close it, and it comes back
  // on the next screen with your conversation. ✕ closes it; Escape just steps out of it.
  let keep = !!(window.LUMEN && window.LUMEN.keepChat);
  const small = () => innerWidth < 640 || innerHeight < 420;   // a small window: don't cover the card by itself
  let bub = null;
  function openBubble(o) {
    const passive = !!(o && o.passive);
    const m = MASCOT(); if (!m) return;
    if (bar && bar.open) return;
    if (bub && bub.open) { if (!passive) bub.input.focus(); return; }
    if (!bub) bub = buildChat("", () => closeBubble());
    bub.open = true;
    bub.root.classList.add("on");
    bub.root.style.pointerEvents = "";
    loadHistory(bub, keep ? 20 : 8);
    follow(); paintBub(bub.p.x);
    spring(bub.p, 1, { response: passive ? 0.5 : 0.4, damping: 1 }, paintBub);
    if (!passive) setTimeout(() => bub.input.focus(), 40);   // (a chat that came back by itself never takes the keyboard)
    if (!keep) document.addEventListener("mousedown", outside, true);
    call("lumen:pip:shown");
    popupFlag();
  }
  // remotes (remote_actions.py): the bar or a chat that closes by itself is a pop-up a remote's Back closes
  let popupWas = false;
  function popupFlag() {
    const on = !!((bar && bar.open) || (bub && bub.open && !keep));
    if (on === popupWas) return;
    popupWas = on;
    if (window.pycmd) pycmd("lumen:remote:flag:popup:" + (on ? 1 : 0));
  }
  function outside(e) {
    if (!bub || !bub.open || keep) return;
    if (bub.root.contains(e.target) || e.target.closest(".lumen-pip")) return;
    closeBubble();
  }
  // keep the bubbles beside Pip (it can be dragged around). Placed when your assistant moves, changes state
  // (hidden, centre stage, docked) or the window resizes, not every frame: a kept-open chat can stay up
  // for a whole session.
  let followHooked = false;
  function hookFollow() {
    if (followHooked) return true;
    const m = window.lumenMascot, pe = document.querySelector(".lumen-pip");
    if (!m || !m.onMove || !pe) return false;
    followHooked = true;
    m.onMove(follow);
    addEventListener("resize", follow);
    new MutationObserver(follow).observe(pe, { attributes: true, attributeFilter: ["class"] });
    const qa = document.getElementById("qa");   // (a kept-open chat: the next card's first lines can sit elsewhere)
    if (qa) new MutationObserver(() => requestAnimationFrame(follow)).observe(qa, { childList: true });
    return true;
  }
  function follow() {
    if (!bub || !bub.open) return;
    const m = window.lumenMascot; if (!m) return;
    const again = () => { if (!hookFollow()) bub.raf = requestAnimationFrame(follow); };   // (no move hook: every frame, as before)
    const pe = document.querySelector(".lumen-pip");
    const away = !pe || pe.classList.contains("hidden") || pe.classList.contains("staged") || pe.classList.contains("docked");
    bub.root.classList.toggle("away", away);   // (a celebration takes centre stage: the chat waits, then comes back)
    if (away) { again(); return; }
    const r = m.rect(), W = innerWidth, H = innerHeight, w = Math.min(340, W - 24);
    bub.root.style.width = w + "px";
    const right = r.left + r.width / 2 > W / 2, low = r.top + r.height / 2 > H / 2;
    let x = right ? r.left - w - 6 : r.right + 6;
    if (x < 12 || x + w > W - 12) x = Math.max(12, Math.min(W - w - 12, r.left + r.width / 2 - w / 2));
    bub.root.style.left = x + "px";
    // a card's first lines (its question) stay readable: the sheet starts below them where it would cover them
    // (a small window, where the card's text runs under the sheet). Its max-height is its content's, so its own
    // padding and border come off the room it has.
    const clear = cardLines(x, w) + 12, cs = getComputedStyle(bub.root);
    const edge = ["paddingTop", "paddingBottom", "borderTopWidth", "borderBottomWidth"].reduce((n, k) => n + (parseFloat(cs[k]) || 0), 0);
    if (low) {
      const bottom = Math.max(12, H - r.bottom);
      bub.root.style.top = "auto"; bub.root.style.bottom = bottom + "px";
      bub.root.style.maxHeight = Math.max(220, Math.min(r.bottom - 20, H - bottom - Math.max(12, clear)) - edge) + "px";
    } else {
      const top = Math.max(12, r.top, clear);
      bub.root.style.bottom = "auto"; bub.root.style.top = top + "px";
      bub.root.style.maxHeight = Math.max(220, H - top - 20 - edge) + "px";
    }
    bub.root.classList.toggle("from-right", right);
    again();
  }
  // the bottom of the card's first lines (about three) that run under columns x to x + w, or 0 (not reviewing, or
  // nothing there): read from the text's own line boxes, so a centred card in a wide window never moves the sheet
  function cardLines(x, w) {
    const qa = document.getElementById("qa"); if (!qa) return 0;
    const walk = document.createTreeWalker(qa, NodeFilter.SHOW_TEXT), rg = document.createRange();
    let top = null, bottom = 0;
    for (let t = walk.nextNode(), n = 0; t && n < 400; t = walk.nextNode(), n++) {
      if (!t.nodeValue.trim()) continue;
      rg.selectNodeContents(t);   // (text only: a card's boxes can start far above its first line)
      for (const b of rg.getClientRects()) {
        if (b.width < 1 || b.height < 2 || b.bottom <= 0) continue;
        if (top === null) top = b.top;
        if (b.top > top + 64) return Math.min(bottom, innerHeight * 0.4);
        if (b.right > x && b.left < x + w) bottom = Math.max(bottom, b.bottom);
      }
    }
    return Math.min(bottom, innerHeight * 0.4);
  }
  function closeBubble(instant, why) {
    if (!bub || !bub.open) return;
    bub.open = false; cancelAnimationFrame(bub.raf);
    document.removeEventListener("mousedown", outside, true);
    call("lumen:pip:focus:0"); call("lumen:pip:closed:" + (why || "user"));
    popupFlag();
    const done = () => { if (!bub.open) bub.root.classList.remove("on"); };
    if (instant) { bub.p.x = 0; bub.p.v = 0; return done(); }
    bub.root.style.pointerEvents = "none";
    spring(bub.p, 0, { response: 0.3, damping: 1 }, paintBub, done);   // back into Pip, the way it came
  }
  function paintBub(p) {
    const m = window.lumenMascot;
    if (m) {   // always scale toward Pip's centre, wherever Pip is now
      const r = m.rect(), b = bub.root.getBoundingClientRect();
      bub.root.style.transformOrigin = `${r.left + r.width / 2 - b.left}px ${r.top + r.height / 2 - b.top}px`;
    }
    bub.root.style.opacity = Math.min(1, p * 1.3);
    bub.root.style.transform = p > 0.999 ? "" : `scale(${0.55 + 0.45 * p})`;
    if (p > 0.5) bub.root.style.pointerEvents = "";
  }
  function closeAll() { closeBar(); closeBubble(); }

  let panel = null;
  function openPanel() {
    if (!panel) panel = buildChat("as-panel", () => call("lumen:pipwin:close"));
    panel.open = true; panel.root.classList.add("on");
    loadHistory(panel, 30);
    setTimeout(() => panel.input.focus(), 60);
  }

  /* ================================================================= events from Python */
  function event(ev) {
    const m = window.lumenMascot;
    if (m) {
      if (ev.type === "thinking") m.busy(true);
      else if (ev.type === "reply" || ev.type === "idle" || ev.type === "error" || ev.type === "confirm") m.busy(false);
      // (its answer to what you asked: shown even in Focus)
      if (ev.type === "changed" && m.react) m.react("happy", null, { asked: true });
      if (ev.type === "error" && m.react) m.react("sad", null, { asked: true });
    }
    if (ev.type === "setup" && ev.done)   // AI was just connected: the suggestions can show now
      [panel, bub, bar].forEach((c) => { if (c && c.chips && c.stack && !c.stack.querySelector(".as-msg.me")) c.chips.hidden = false; });
    if (panel && panel.open) {
      panel.root.classList.toggle("thinking", ev.type === "thinking");
      return panel.convo.handle(ev);
    }
    if (bub && bub.open) bub.root.classList.toggle("thinking", ev.type === "thinking");
    if (bar && bar.open && bar.mode === "chat") return bar.convo.handle(ev);
    if (bub && bub.open) return bub.convo.handle(ev);
    // nobody's looking: Pip says it out loud, or opens its bubbles for a question
    if (ev.type === "confirm" || ev.type === "needkey") { openBubble(); return; }
    if ((ev.type === "reply" || ev.type === "error") && m && m.visible()) m.speak(ev.text.replace(/\*\*/g, ""));
    if (ev.type === "changed" && m && m.visible()) m.speak("✓ " + ev.text);
  }

  function results(seq, data) {
    if (!bar || !bar.open || seq !== bar.seq || bar.mode !== "find") return;
    bar.found = data; bar.foundQ = bar.asked[seq] || ""; bar.asked = {};
    const keep = bar.sel; render(); if (keep) select(keep, false);
    if (bar.enterFor && bar.enterFor === bar.foundQ) { bar.enterFor = null; clearTimeout(bar.et); choose(bar.sel); }   // (Enter came first)
  }

  // ⌘K / Ctrl+K inside the page too (Qt also binds it for the whole window)
  document.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "k" && !panel) { e.preventDefault(); toggleBar(); }
    // Esc closes the bar wherever the keyboard is: after a click on its Flag, Do it or Undo, the keyboard is on that
    // button or back on the page. (Its message box has its own Esc: a half-typed message goes first.)
    else if (e.key === "Escape" && bar && bar.open && e.target !== bar.input) { e.preventDefault(); e.stopPropagation(); closeBar(); }
  }, true);
  let lastToggle = 0;
  function toggleBar(src) {
    // Qt and the page may both see the key. The page's comes first; Qt's call can arrive much later on a busy
    // page, so it gets a longer window (or it would close the bar that just opened)
    const now = Date.now(); if (now - lastToggle < (src === "qt" ? 900 : 250)) return; lastToggle = now;
    if (bar && bar.open) closeBar(); else openBar();
  }

  addEventListener("pagehide", () => { if ((bub && bub.open) || (bar && bar.open && bar.mode === "chat")) call("lumen:pip:closed:page"); });
  // a kept-open chat comes back on this screen once your assistant has landed (not in a small window)
  // (and with Anki's own look, the chat that was open when Anki built this same screen again: theme._chat_back)
  if (window.LUMEN && ((keep && window.LUMEN.chatOpen) || window.LUMEN.chatBack)) setTimeout(() => { if (!small() && !(bub && bub.open)) openBubble({ passive: true }); }, 900);
  function setKeep(on) {
    keep = !!on;
    popupFlag();
    if (bub && bub.open) {
      if (keep) document.removeEventListener("mousedown", outside, true);
      else document.addEventListener("mousedown", outside, true);
    }
  }
  // barOpen and raise: games.js leaves the keys to the bar while it's open over a game, and puts it on top of games
  // that open under it
  window.lumenAssist = { openBar, closeBar, toggleBar, openBubble, closeBubble, openPanel, event, results, setKeep, barOpen: () => !!(bar && bar.open), raise };
})();
