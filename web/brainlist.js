/* Profile → <assistant>'s AI: one grouped list, like Wi-Fi in Settings.
   Tapping a row only opens it. A service becomes the AI in use when its check passes and there
   was none, or with "Use for <assistant>". The check mark only ever marks a service that works.
   Python (brainflow.py) owns the truth; lumenBrainList.update(data) re-draws from it. */
(function () {
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const reduce = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  const ms = (n) => (window.lumenMs ? lumenMs(n) : n);
  const EASE = "cubic-bezier(.2,.8,.2,1)";

  // three plain groups, every option in view: free, paid, and on this computer
  const GROUPS = [
    { key: "free", rows: ["groq", "gemini", "openrouter"], title: "Free", lead: freeTip,
      foot: "No card needed. Each free service allows a set number of questions a day." },
    { key: "paid", rows: ["chatgpt_plan", "claude", "chatgpt", "grok"], title: "Paid",
      foot: "Your ChatGPT plan, or a developer key billed per use by each company (a Claude or Grok subscription doesn't include one).",
      after: claudeNote },
    { key: "local", rows: ["local"], title: "On this computer",
      foot: "You install a free app (Ollama or LM Studio) and download an AI model, and it runs on your own computer: private and free, but it needs a fairly fast computer." },
  ];
  const NOTE = {
    groq: "Free for everyone · no card needed",
    chatgpt_plan: "Pay for ChatGPT? Use your plan · no key",
    gemini: "Free key from Google",
    openrouter: "Free key from OpenRouter",
    local: "Install a model that runs on your computer · nothing leaves it",
    claude: "Developer key from Anthropic",
    chatgpt: "Developer key from OpenAI",
    grok: "Developer key from xAI",
  };
  const PRIVACY = {
    groq: "Groq says it doesn't train on what you send. About 1,000 free requests a day; one question can use a few.",
    chatgpt_plan: "OpenAI's terms for your ChatGPT account apply.",
    gemini: "On the free tier, Google may use what you send to improve its products, and people may read it. You must be 18 or older.",
    openrouter: "About 50 free requests a day; one question can use a few. Some free models are run by companies that keep or publish what you send.",
    local: "Nothing leaves your computer.",
    claude: "Billed per use to your Anthropic developer account.",
    chatgpt: "Billed per use to your OpenAI developer account.",
    grok: "Billed per use to your xAI developer account.",
  };
  const HOW = {   // where the key comes from (shown until one is saved)
    groq: "Sign in to Groq, choose Create API Key, then paste the key here. It's checked right away.",
    gemini: "Sign in with Google, choose Create API key, then paste the key here. It's checked right away.",
    openrouter: "Sign in to OpenRouter, choose Create API Key, then paste the key here. It's checked right away.",
  };
  const MODEL_NOTE = {
    groq: { auto: "Smart uses gpt-oss-120b (recommended).", fast: "Fast uses gpt-oss-20b: quicker, a little less careful." },
    gemini: { auto: "Fast uses Flash-Lite, which has the most free requests.", flash: "Smart uses Flash: better answers, fewer free requests a day." },
    chatgpt_plan: { auto: "Smart thinks a little longer.", fast: "Fast answers sooner." },
    claude: "Opus 5.5 is the most capable; Sonnet 5.5 is quicker; Haiku 5.5 is the fastest and cheapest.",
    chatgpt: "Newest GPT is picked from your account's model list; mini is faster and cheaper.",
    grok: "Newest Grok is picked from your account's model list; fast is quicker and cheaper.",
  };
  const CHECK = '<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="M3.2 8.6l3.1 3.1 6.5-7.4" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  const CHEV = '<svg viewBox="0 0 8 14" width="7" height="12" aria-hidden="true"><path d="M1.6 1.6L6.4 7l-4.8 5.4" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  const EXT = '<span class="ext" aria-hidden="true">↗</span>';

  // More than one free key = the most free use: each service has its own daily allowance, and your assistant
  // switches to the next when one is busy or used up. Said up front, and it keeps count as you add them.
  const KEYS = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="8" cy="15" r="4"/><path d="M11 12.2 19 4.5M16.5 7l2 2M14.5 9l1.5 1.5"/></svg>';
  function freeTip() {
    const free = ["groq", "gemini", "openrouter"], works = free.filter((p) => ["ready", "limited"].includes(P(p).state.state));
    const missing = free.filter((p) => !works.includes(p)).map((p) => esc(P(p).label));
    const dots = free.map((p) => `<i class="${works.includes(p) ? "on" : ""}" title="${esc(P(p).label)}"></i>`).join("");
    let h;
    if (works.length >= 3) h = `<b>All three free services are set up.</b> ${B()} switches between them on its own, so you get the most free use.`;
    else if (works.length === 2) h = `<b>2 of 3 free keys set up.</b> Add ${missing[0]} too for the most free use: ${B()} switches to the next one whenever one runs out.`;
    else if (works.length === 1) h = `<b>Add a second free key.</b> Each free service has its own daily limit. With ${missing.join(" and ")} set up as well, ${B()} switches automatically when ${esc(P(works[0]).label)} is busy or used up, so you get the most free use.`;
    else h = `<b>Tip: add more than one free key.</b> Each free service has its own daily limit. Set up two or three and ${B()} switches between them automatically when one runs out, so you get the most out of free AI.`;
    if (works.length >= 2 && !D.fallback) h += ` Turn on <i>Keep going when it's busy</i> below so it can.`;
    return `<div class="br-tip" role="note"><span class="br-tip-ic">${KEYS}</span><span class="br-tip-t">${h}</span><span class="br-tip-n" aria-label="${works.length} of 3 free keys set up">${dots}</span></div>`;
  }
  // A Claude plan can't run the assistant (Anthropic only lets apps use Claude with a developer key), but any AI app on the
  // computer, like Claude, can use Anki through Connect AI apps. Always in view, under the Paid group, not tucked inside the Claude row.
  function claudeNote() {
    return `<div class="br-claude" role="note">Pay for Claude Pro or Max? A plan can't run ${B()} in Anki: Anthropic only lets apps use Claude through a developer key (Claude (Anthropic) above). But any AI app on your computer, like Claude, can use Anki through Lumen: turn on <button type="button" class="link" data-go="connect">Connect AI apps</button>.</div>`;
  }
  let D = null, root = null, opts = {};
  let open = "", confirmFor = "", replacing = "", orKey = false, copiedLink = 0, copiedCmd = 0, wired = false;
  const seen = {};

  const name = () => (opts.name ? opts.name() : D.buddy) || "Pip";
  const B = () => `<span class="bn">${esc(name())}</span>`;
  const cmd = (c) => (opts.cmd ? opts.cmd(c) : lumenCmd("lumen:profile:" + c));
  const P = (p) => D.providers[p];
  const signedIn = (r) => ["ready", "limited"].includes(r.state.state);
  const join = (a) => (a.length < 2 ? a.join("") : a.slice(0, -1).join(", ") + " or " + a[a.length - 1]);

  function when(until) {
    const d = new Date(until * 1000), now = new Date();
    const t = d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
    return d.toDateString() === now.toDateString() ? t : `${t} tomorrow`;
  }
  function limitText(p, until) {
    const r = P(p), at = until ? when(until) : "";
    if (p === "chatgpt_plan") return `You've used what your ChatGPT plan lets Lumen use for now.${at ? ` It comes back at ${at}.` : ""}`;
    if (r.free) return `You've used today's free ${r.label} requests.${at ? ` They come back at ${at}.` : ""}`;
    return `${r.label} says you've reached your limit for now.${at ? ` Try again after ${at}.` : ""}`;
  }

  // ------------------------------------------------------------ one row
  function status(p) {   // [text, tone] for the right-hand side of a closed row
    const r = P(p), st = r.state;
    if (r.busy === "checking") return ["Checking…", ""];
    if (r.busy === "opening" || r.busy === "waiting") return ["Signing in…", ""];
    if (r.busy === "scanning") return ["Looking…", ""];
    if (r.busy === "removing") return ["Signing out…", ""];
    if (st.state === "ready") return ["Ready", "ok"];
    if (st.state === "limited") return ["Limit reached", "warn"];
    if (st.state === "needs_attention") return [st.detail, st.bad ? "bad" : "warn"];
    return [st.detail === "Not checked" ? "Not set up" : st.detail, ""];
  }
  function head(p) {
    const r = P(p), [txt, tone] = status(p), mark = r.chosen && r.state.state === "ready" && !r.busy;
    const cap = p === "groq" ? '<span class="cap">Recommended</span>' : p === "chatgpt_plan" ? '<span class="cap quiet">Beta</span>' : "";
    return `<button type="button" class="br-h" id="br-h-${p}" data-row="${p}" aria-expanded="${open === p}" aria-controls="br-b-${p}"${r.chosen ? ' aria-current="true"' : ""}>
      <span class="br-t"><span class="br-n">${esc(r.label)}${cap}</span><small>${esc(NOTE[p])}</small></span>
      ${mark ? `<span class="br-ok">${CHECK}<span class="sr">In use</span></span>` : `<span class="br-s ${tone}">${esc(txt)}${r.chosen ? '<span class="sr">, in use</span>' : ""}</span>`}
      <span class="br-chev">${CHEV}</span></button>`;
  }
  const wait = (t) => `<p class="br-wait"><span class="spin" aria-hidden="true"></span>${esc(t)}</p>`;   // (announced once, in update())

  function line(p) {   // what just happened, or what needs doing
    const r = P(p), st = r.state, res = r.result;
    if (r.busy === "checking") return wait(p === "chatgpt_plan" ? "Checking your ChatGPT plan…" : `Checking ${r.label}…`);
    const fresh = res && res.text && (!res.ok || Date.now() / 1000 - res.at < 600);
    if (fresh && !r.busy) {
      const tone = res.info ? "" : res.ok ? "ok" : (r.state.bad || res.kind === "auth" ? "bad" : "warn");
      return `<p class="br-msg ${tone}">${esc(res.text)}${res.link === "get" ? ` <button type="button" class="link" data-a="get">Remove it there${EXT}</button>` : ""}</p>`;
    }
    if (st.state === "limited") return `<p class="br-msg warn">${esc(limitText(p, st.until))}</p>`;
    if (st.state === "needs_attention" && st.msg && !["chatgpt_plan", "local"].includes(p)) return `<p class="br-msg ${st.bad ? "bad" : "warn"}">${esc(st.msg)}</p>`;
    return "";
  }
  function keyField(p) {
    const r = P(p);
    const ph = r.hasKey ? "Key saved · paste a new one to replace it" : `Paste your ${r.label} key`;
    return `${!r.hasKey && HOW[p] ? `<p class="br-sub">${esc(HOW[p])}</p>` : ""}
      <div class="keyrow"><input id="br-k-${p}" class="br-key" data-p="${p}" type="password" placeholder="${esc(ph)}" autocomplete="off" spellcheck="false" aria-label="${esc(r.label)} key">
      ${p === "openrouter" && r.made ? "" : `<button type="button" class="pill" data-a="get">${r.free ? "Get a free key" : "Get a key"}${EXT}</button>`}</div>`;
  }
  function waiting(p) {
    return `${wait("Finish signing in in your browser.")}
      <p class="br-links"><button type="button" class="link" data-a="again">Open the page again</button><span aria-hidden="true">·</span>
      <button type="button" class="link" data-a="copy">${copiedLink > Date.now() ? "Copied" : "Copy link"}</button><span aria-hidden="true">·</span>
      <button type="button" class="link" data-a="cancel">Cancel</button></p>`;
  }
  function planBody() {
    const r = P("chatgpt_plan"), st = r.state, acct = esc(st.account || "your ChatGPT account");
    if (r.busy === "opening") return `<button type="button" class="siwc" disabled>Opening ChatGPT…</button>`;
    if (r.busy === "waiting") return waiting("chatgpt_plan");
    if (r.busy === "removing") return wait("Signing out…");
    if (r.busy) return "";
    if (st.state === "not_set_up") return `<button type="button" class="siwc" data-a="signin">Continue with ChatGPT</button>
      <p class="br-sub">Works with most paid ChatGPT plans. Lumen checks your account right after you sign in.</p>`;
    if (st.detail === "Plan use off") return `<p class="br-sub">You're signed in as <b>${acct}</b>, but Lumen isn't allowed to use your ChatGPT plan.</p>
      <div class="br-act"><button type="button" class="pill accent" data-a="allow">Allow plan use</button><button type="button" class="link" data-a="groq">Use Groq instead</button></div>`;
    if (st.detail === "Sign in again") return `<p class="br-sub">Your ChatGPT sign-in has ended${st.account ? ` for <b>${acct}</b>` : ""}. Sign in again to keep using your plan.</p>
      <div class="br-act"><button type="button" class="siwc" data-a="signin">Sign in again</button></div>`;
    const said = r.result && !r.result.ok && r.result.text === st.msg;
    if (st.detail === "Can't use plan") return `${said ? "" : `<p class="br-msg warn">${esc(st.msg || "Lumen can't use this ChatGPT plan.")}</p>`}
      <div class="br-act"><button type="button" class="pill accent" data-a="groq">Set up Groq</button><button type="button" class="link" data-a="newacct">Use a different account</button></div>`;
    return `<p class="br-acct">${acct}</p>
      <p class="br-sub">${B()}'s requests count toward your ChatGPT plan's limits, like chatting in ChatGPT. You can set a limit for Lumen in ChatGPT.</p>
      <div class="br-act"><button type="button" class="pill" data-a="usage">Manage usage${EXT}</button><button type="button" class="pill" data-a="remove">Sign out</button>
      <button type="button" class="link" data-a="newacct">Use a different account</button></div>`;
  }
  function orBody() {
    const r = P("openrouter");
    if (r.busy === "opening") return `<button type="button" class="pill accent" disabled>Opening OpenRouter…</button>`;
    if (r.busy === "waiting") return waiting("openrouter");
    if (r.busy) return "";
    if (r.hasKey && r.made && !signedIn(r)) return `<div class="br-act"><button type="button" class="pill accent" data-a="signin">Sign in to OpenRouter again</button></div>`;
    if (r.hasKey) return replacing === "openrouter" || !signedIn(r) ? keyField("openrouter") : "";
    // a key first (the simplest, and it works like Groq and Gemini); signing in is the other way
    return keyField("openrouter") + `<div class="br-act"><button type="button" class="link" data-a="signin">Or sign in with OpenRouter instead</button></div>`;
  }
  function localBody() {
    const r = P("local"), st = r.state;
    const lead = `<p class="br-sub">Not a website: you install a free app (Ollama or LM Studio) and download an AI model, which then runs on your own computer. Free and private, but slower. Needs a recent computer with 8 GB of memory or more; the first answer can take half a minute.</p>`;
    if (r.busy === "scanning") return lead + wait("Looking for Ollama and LM Studio…");
    if (st.state === "ready") return lead + `<p class="br-msg ok">${esc(st.detail)}</p>`;
    if (st.state === "needs_attention") {
      const why = /tools/.test(st.msg || "") ? "Ollama is running, but none of its models can work in Anki yet." : "Ollama is running but has no model yet.";
      return lead + `<p class="br-msg warn">${why}</p>
        <div class="br-act"><button type="button" class="pill" data-a="copycmd">${copiedCmd > Date.now() ? "Copied" : "Copy install command"}</button><button type="button" class="pill" data-a="rescan">Check again</button></div>
        <p class="br-sub">Paste it into Terminal (Command Prompt on Windows): <code>${esc(D.ollamaPull)}</code>. When it finishes, choose Check again.</p>`;
    }
    return lead + `<p class="br-msg">Not running. Open Ollama or LM Studio.</p>
      <div class="br-act"><button type="button" class="pill" data-a="rescan">Check again</button><button type="button" class="pill" data-a="get">Get Ollama${EXT}</button></div>`;
  }
  function useFor(p) {
    const r = P(p);
    if (r.chosen || r.busy || !signedIn(r) || confirmFor === p) return "";
    return `<div class="br-act"><button type="button" class="pill accent" data-a="use">Use for ${B()}</button></div>`;
  }
  function models(p) {
    const r = P(p);
    if (!r.choices || r.choices.length < 2 || r.busy || r.state.state === "not_set_up" || (p === "chatgpt_plan" && !signedIn(r))) return "";
    const ch = r.choices.slice(), labels = ch.map((c) => c[1]);
    if (labels.includes("Fast") && labels.includes("Smart")) ch.sort((a, b) => (a[1] === "Fast" ? -1 : b[1] === "Fast" ? 1 : 0));
    const names = r.names || {};
    const lab = (k, l) => (p === "chatgpt_plan" && names[k] && names.auto !== names.fast ? `${l} · ${names[k]}` : l);
    const n = MODEL_NOTE[p], note = typeof n === "string" ? n : n && n[r.choice];
    return `<div class="br-model"><span class="br-ml" id="br-ml-${p}">Model</span>
      <div class="seg" role="radiogroup" aria-labelledby="br-ml-${p}" data-model="${p}">${ch.map(([k, l]) =>
        `<button type="button" role="radio" aria-checked="${k === r.choice}" class="${k === r.choice ? "on" : ""}" data-k="${esc(k)}">${esc(lab(k, l))}</button>`).join("")}</div></div>
      ${note ? `<p class="br-sub" id="br-mn-${p}">${esc(note)}</p>` : ""}`;
  }
  function foot(p) {
    const r = P(p), links = [];
    if (!r.busy && confirmFor !== p) {
      if (r.state.state === "needs_attention" && ["Didn't work", "Can't use plan"].includes(r.state.detail)) links.push(["recheck", "Check again"]);
      const keyed = r.hasKey && (r.how === "key" || (p === "openrouter" && !r.made));
      if (p === "chatgpt_plan" && r.state.state === "needs_attention" && r.state.detail !== "Sign in again") links.push(["remove", "Sign out"]);
      else if (p === "openrouter" && r.hasKey && r.made) links.push(["remove", "Sign out"]);
      else if (keyed) {
        if (signedIn(r) && replacing !== p) links.push(["replace", "Replace key"]);
        links.push(["remove", "Remove key"]);
      }
    }
    return `<p class="br-foot">${esc(PRIVACY[p])}${links.map(([a, t]) => ` <button type="button" class="link" data-a="${a}">${t}</button>`).join("")}</p>`;
  }
  function confirmBox(p) {
    const r = P(p), signOut = p === "chatgpt_plan" || (p === "openrouter" && r.made);
    const q = signOut ? `Sign out of ${r.label}?` : `Remove your ${r.label} key?`;
    const then = D.next ? `${B()} will use ${esc(D.next)} instead.` : `${B()} can't work in Anki until you pick another AI service.`;
    return `<div class="br-confirm" role="group" aria-labelledby="br-cq-${p}"><p id="br-cq-${p}"><b>${esc(q)}</b> ${then}</p>
      <div class="br-act"><button type="button" class="pill danger" data-a="remove-yes">${signOut ? "Sign out" : "Remove"}</button><button type="button" class="pill" data-a="remove-no">Cancel</button></div></div>`;
  }
  function body(p) {
    if (confirmFor === p) return confirmBox(p);
    const r = P(p), field = !r.busy && (!r.hasKey || !signedIn(r) || replacing === p);
    const main = p === "chatgpt_plan" ? planBody() : p === "openrouter" ? orBody() : p === "local" ? localBody() : (field ? keyField(p) : "");
    return line(p) + useFor(p) + main + models(p) + foot(p);
  }
  function rowHTML(p) {
    const isOpen = open === p;
    return `<div class="br-row${isOpen ? " open" : ""}${P(p).chosen ? " chosen" : ""}" data-p="${p}">${head(p)}
      <div class="br-b" id="br-b-${p}" role="region" aria-labelledby="br-h-${p}"${isOpen ? "" : " hidden"}><div class="br-in">${isOpen ? body(p) : ""}</div></div></div>`;
  }

  // ------------------------------------------------------------ the list
  function html() {
    return GROUPS.map((g) => `<div class="group-h sub">${esc(g.title)}</div>${g.lead ? g.lead() : ""}<div class="group br-g">${g.rows.map(rowHTML).join("")}</div>`
      + (g.foot ? `<div class="group-f">${esc(typeof g.foot === "function" ? g.foot() : g.foot)}</div>` : "") + (g.after ? g.after() : "")).join("");
  }
  function focusKey(el) {   // a selector that finds "the same control" after a re-draw
    if (!el || !root.contains(el)) return null;
    if (el.id) return "#" + el.id;
    const row = el.closest(".br-row"), at = row ? `.br-row[data-p="${row.dataset.p}"] ` : "";
    if (el.dataset.a) return `${at}[data-a="${el.dataset.a}"]`;
    if (el.dataset.k && el.closest("[data-model]")) return `[data-model="${el.closest("[data-model]").dataset.model}"] [data-k="${el.dataset.k}"]`;
    return row ? `#br-h-${row.dataset.p}` : null;
  }
  function paint() {
    if (!root || !D) return;
    const a = document.activeElement, fk = focusKey(a), fallback = a && a.closest && a.closest(".br-row");
    const vals = {};
    root.querySelectorAll("input.br-key").forEach((i) => { if (i.value) vals[i.id] = i.value; });
    const next = html();
    if (next !== root._html) { root.innerHTML = next; root._html = next; }
    for (const id in vals) { const i = document.getElementById(id); if (i) i.value = vals[id]; }
    if (fk && document.activeElement !== a) {
      const t = root.querySelector(fk) || (fallback && root.querySelector(`#br-h-${fallback.dataset.p}`));
      if (t) t.focus({ preventScroll: true });
    }
    around();
  }
  function around() {   // the lead, the Test mode capsule and the "keep going" switch
    const lead = document.getElementById("br-lead");
    if (lead) {
      const h = `Pick the AI ${B()} uses. ${B()} already does everyday things without AI, like finding cards, tagging, suspending or making a filtered deck. With AI it <b>understands anything else you ask</b>, in your own words. Every change can be undone.`
        + (D.chosen ? "" : `<span class="br-none">${B()} isn't connected to AI yet. Groq is free and takes about a minute.</span>`);
      if (lead._h !== h) { lead.innerHTML = h; lead._h = h; }
    }
    const t = document.getElementById("br-test"); if (t) t.hidden = !D.testMode;
    const fb = document.getElementById("br-fb-row");
    if (fb) {
      const names = D.fallbackNames || [];
      fb.hidden = !names.length;
      const h = names.length ? `<label for="br-fb">Keep going when ${esc(D.chosenLabel)} is busy<small>${B()} switches to ${esc(join(names))} for a while. Never to your ChatGPT plan or pay-as-you-go keys.</small></label>
        <label class="switch"><input id="br-fb" type="checkbox"><span></span></label>` : "";
      if (fb._h !== h) {
        fb.innerHTML = h; fb._h = h;
        const i = fb.querySelector("input");
        if (i) i.onchange = () => { D.fallback = i.checked; opts.save && opts.save({ brain_fallback: i.checked }); };
      }
      const i = fb.querySelector("input");
      if (i && i.checked !== !!D.fallback) i.checked = !!D.fallback;   // in place: focus stays where it is
    }
    dark();
  }
  function dark() {   // "Continue with ChatGPT" is black on light themes and white on dark ones, whatever the accent
    if (root) root.classList.toggle("dk", getComputedStyle(document.documentElement).colorScheme === "dark");
  }
  function announce(t) {
    const el = document.getElementById("br-live");
    if (el && t) { el.textContent = ""; setTimeout(() => (el.textContent = t), 30); }
  }

  // ------------------------------------------------------------ opening and closing rows
  function animate(b, opening, done) {
    const was = b.hidden, from = was ? 0 : b.getBoundingClientRect().height, op = was ? 0 : +getComputedStyle(b).opacity;
    if (b._a) { b._a.onfinish = null; b._a.cancel(); b._a = null; }
    b.hidden = false;
    const to = opening ? b.scrollHeight : 0;
    const end = () => { b._a = null; b.style.overflow = ""; if (done) done(); };
    if (reduce()) {
      b._a = b.animate([{ opacity: op }, { opacity: opening ? 1 : 0 }], { duration: ms(140), easing: "linear" });
      b._a.onfinish = end; return;
    }
    b.style.overflow = "hidden";
    b._a = b.animate([{ height: from + "px", opacity: op }, { height: to + "px", opacity: opening ? 1 : 0 }],
      { duration: ms(opening ? 300 : 230), easing: EASE });
    b._a.onfinish = end;
  }
  function setOpen(p, focusInside) {
    const prev = open;
    open = open === p ? "" : p;
    confirmFor = "";
    if (prev && prev !== open) {
      const row = root.querySelector(`.br-row[data-p="${prev}"]`);
      if (row) {
        const b = row.querySelector(".br-b"), h = row.querySelector(".br-h");
        row.classList.remove("open"); h.setAttribute("aria-expanded", "false");
        animate(b, false, () => { if (open !== prev) { b.hidden = true; b.firstElementChild.innerHTML = ""; root._html = null; } });
      }
    }
    if (open) {
      if (open === "local") cmd("local:detect");   // look again every time it opens
      const row = root.querySelector(`.br-row[data-p="${open}"]`);
      if (!row) { paint(); return; }
      const b = row.querySelector(".br-b"), h = row.querySelector(".br-h");
      b.firstElementChild.innerHTML = body(open);
      root._html = null;
      row.classList.add("open"); h.setAttribute("aria-expanded", "true");
      animate(b, true, () => row.scrollIntoView({ block: "nearest", behavior: reduce() ? "auto" : "smooth" }));
      if (focusInside) { const f = b.querySelector("input, button:not([disabled])"); if (f) f.focus({ preventScroll: true }); }
      dark();
    }
  }
  function openRow(p, focusInside) {
    if (open !== p) { open = ""; paint(); setOpen(p, focusInside); }
    const h = document.getElementById("br-h-" + p); if (h && !focusInside) h.focus({ preventScroll: true });
  }

  // ------------------------------------------------------------ what you can do
  function submitKey(input) {
    const v = input.value.trim(); if (!v) return;
    input.value = "";
    const p = input.dataset.p, r = P(p);
    replacing = "";
    r.busy = "checking"; r.result = null;
    cmd("key:" + p + ":" + JSON.stringify(v));
    paint();
  }
  function act(p, a) {
    const r = P(p);
    const busy = (b) => { r.busy = b; r.result = null; paint(); };
    switch (a) {
      case "get": return cmd("get:" + p);
      case "signin": busy("opening"); return cmd("signin:" + p);
      case "allow": busy("opening"); return cmd("reconsent:chatgpt_plan");
      case "newacct": busy("opening"); return cmd("new-account:chatgpt_plan");
      case "cancel": return cmd("signin-cancel:" + p);
      case "again": return cmd("open-again");
      case "copy": copiedLink = Date.now() + 1600; cmd("copylink"); paint(); setTimeout(paint, 1700); return;
      case "usage": return cmd("usage");
      case "use": return cmd("choose:" + p);
      case "remove":
        if (r.chosen) { confirmFor = p; paint(); const y = root.querySelector(`.br-row[data-p="${p}"] [data-a="remove-yes"]`); if (y) y.focus(); return; }
        if (p === "chatgpt_plan") busy("removing");
        return cmd("signout:" + p);
      case "remove-yes": confirmFor = ""; if (p === "chatgpt_plan") busy("removing"); return cmd("signout:" + p);
      case "remove-no": { confirmFor = ""; paint(); const h = document.getElementById("br-h-" + p); if (h) h.focus(); return; }
      case "groq": return openRow("groq", true);
      case "replace": {
        replacing = p; paint();
        const k = document.getElementById("br-k-" + p); if (k) k.focus();
        return;
      }
      case "orkey": {
        orKey = !orKey; paint();
        const k = document.getElementById("br-k-openrouter"); if (k) k.focus();
        return;
      }
      case "rescan": return cmd("local:detect");
      case "recheck": busy("checking"); return cmd("check:" + p);
      case "copycmd": copiedCmd = Date.now() + 1600; cmd("copy:ollama"); paint(); setTimeout(paint, 1700); return;
    }
  }
  function wire() {
    root.addEventListener("click", (e) => {
      const h = e.target.closest(".br-h[data-row]");
      if (h) return setOpen(h.dataset.row);
      const go = e.target.closest("[data-go]");
      if (go) return opts.go ? opts.go(go.dataset.go) : cmd("connect:show");
      const s = e.target.closest("[data-model] button");
      if (s) {
        const p = s.closest("[data-model]").dataset.model;
        if (P(p).choice === s.dataset.k) return;
        P(p).choice = s.dataset.k;
        opts.save && opts.save({ brain_model: { p, choice: s.dataset.k } });
        const b = root.querySelector(`#br-b-${p} .br-in`); if (b) { b.innerHTML = body(p); root._html = null; }
        const again = root.querySelector(`[data-model="${p}"] [data-k="${s.dataset.k}"]`); if (again) again.focus({ preventScroll: true });
        return;
      }
      const a = e.target.closest("[data-a]");
      if (a && !a.disabled) act(a.closest(".br-row").dataset.p, a.dataset.a);
    });
    root.addEventListener("keydown", (e) => {
      const k = e.target.closest && e.target.closest(".br-key");
      if (k && e.key === "Enter") { e.preventDefault(); submitKey(k); return; }
      const h = e.target.closest && e.target.closest(".br-h");
      if (h && ["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key)) {
        const all = [...root.querySelectorAll(".br-h")];
        let i = all.indexOf(h);
        i = e.key === "Home" ? 0 : e.key === "End" ? all.length - 1 : (i + (e.key === "ArrowDown" ? 1 : -1) + all.length) % all.length;
        all[i].focus(); e.preventDefault();
      }
      const seg = e.target.closest && e.target.closest("[data-model]");
      if (seg && ["ArrowLeft", "ArrowRight"].includes(e.key)) {   // radio buttons move with the arrows
        const bs = [...seg.querySelectorAll("button")], i = bs.indexOf(e.target);
        const n = bs[(i + (e.key === "ArrowRight" ? 1 : -1) + bs.length) % bs.length];
        e.preventDefault(); n.click();
      }
    });
    root.addEventListener("paste", (e) => { const k = e.target.closest && e.target.closest(".br-key"); if (k) setTimeout(() => submitKey(k), 0); });
    root.addEventListener("change", (e) => { const k = e.target.closest && e.target.closest(".br-key"); if (k) submitKey(k); });
    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape" || !D) return;
      const waiting = Object.keys(D.providers).find((p) => ["opening", "waiting"].includes(P(p).busy));
      // only the sign-in shown here (not one started from the chat or the tour)
      if (waiting && open === waiting) { e.preventDefault(); e.stopPropagation(); cmd("signin-cancel:" + waiting); announce("Sign-in cancelled."); return; }
      if (confirmFor) { e.preventDefault(); e.stopPropagation(); act(confirmFor, "remove-no"); }
    }, true);
    new MutationObserver(dark).observe(document.documentElement, { attributes: true, attributeFilter: ["class", "data-lumen-theme", "style"] });
  }

  window.lumenBrainList = {
    mount(el, data, o) {
      root = el; opts = o || {}; D = data;
      root.classList.add("br-list");
      root.setAttribute("role", "group"); root.setAttribute("aria-label", `${name()}'s AI`);
      if (!document.getElementById("br-live")) document.body.insertAdjacentHTML("beforeend", '<div class="sr" aria-live="polite" id="br-live"></div>');
      for (const p in D.providers) { const r = P(p).result; if (r) seen[p] = r.at; }
      if (!D.chosen && !Object.values(D.providers).some(signedIn)) open = "groq";   // nothing works yet: start with Groq
      root._html = null;
      paint();
      if (!wired) { wired = true; wire(); }
    },
    update(data) {
      if (!root) return;
      const before = D;
      D = data;
      if (open && !P(open)) open = "";
      if (confirmFor && !P(confirmFor).chosen) confirmFor = "";
      for (const p in D.providers) {
        const r = P(p), res = r.result;
        if (res && res.at && res.at !== seen[p]) { seen[p] = res.at; announce(res.text); }
        const was = before && before.providers[p] && before.providers[p].busy;
        if (r.busy && r.busy !== was) {
          const t = { waiting: "Finish signing in in your browser.", checking: `Checking ${r.label}…`, removing: "Signing out…", scanning: "Looking for Ollama and LM Studio…" }[r.busy];
          if (t) announce(t);
        }
      }
      paint();
    },
    rename() { if (root) { root.setAttribute("aria-label", `${name()}'s AI`); root._html = null; paint(); } },
    openRow(p) {   // e.g. "Paste it in Profile" from the chat or the tour: that service, open, its key field focused
      if (!root || !D || !P(p)) return;
      if (P(p).how === "key" && P(p).hasKey) replacing = p;
      if (p === "openrouter" && !P(p).hasKey) orKey = true;
      openRow(p, true);
      const k = document.getElementById("br-k-" + p); if (k) k.focus({ preventScroll: true });
      const r = root.querySelector(`.br-row[data-p="${p}"]`); if (r) r.scrollIntoView({ block: "center", behavior: reduce() ? "auto" : "smooth" });
    },
  };
})();
