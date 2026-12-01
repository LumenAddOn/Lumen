/* Lumen party: the player's page. Served by Anki (party_server.py) on the home network while the host's
   Party window is open. Join with the room code (or the QR link's key), then follow the host's game: each
   question with its kind and timer (a typed answer, one of four choices, true or false), or a race (Clozle,
   Match, an arcade game, the Snake arena), the result (with a contest and the others' votes), the podium.

   What this page ever gets: its own view (party_engine.Game.view_for): the current question without its
   answer until the reveal, its own answer and score, the top of the board. Names and text go in as text;
   the question's HTML (already cleaned by Anki) passes a second allowlist here before it is shown.
   No frameworks, no analytics, no requests anywhere but the computer that served it. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var mm = function (q) { return !!(window.matchMedia && matchMedia(q).matches); };
  var reduced = function () { return mm("(prefers-reduced-motion: reduce)"); };
  var STORE = "lumen-party", DEVICE = "lumen-party-device", KEY = "lumen-party-key";
  var SCREENS = ["s-connecting", "s-join", "s-wait", "s-lobby", "s-play", "s-res", "s-final", "s-msg"];

  var S = { party: "", token: "", key: "", seq: null, view: null, gen: 0, fails: 0, ctl: null, qid: 0, sent: {}, sending: false,
    openAt: 0, closeAt: 0, limit: 1, raf: 0, pics: {}, picsQ: 0, resKey: "", finKey: "", buzzed: {}, said: "",
    cz: { qid: 0, typed: "", rows: [], busy: false }, mt: { qid: 0, sel: null, busy: false, waitUntil: 0, found: {} },
    game: null, gameQ: 0, arenaQ: 0, votesAt: 0, voteTimer: 0 };

  // ------------------------------------------------------------ small things
  function load(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function keep(k, v) { try { if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch (e) { /* private mode */ } }
  function sload(k) { try { return sessionStorage.getItem(k) || ""; } catch (e) { return ""; } }
  function skeep(k, v) { try { if (v) sessionStorage.setItem(k, v); else sessionStorage.removeItem(k); } catch (e) { /* ignore */ } }
  function hex(n) {
    var a = new Uint8Array(n);
    (window.crypto || window.msCrypto).getRandomValues(a);
    return Array.prototype.map.call(a, function (b) { return ("0" + b.toString(16)).slice(-2); }).join("");
  }
  function device() {
    var d = load(DEVICE);
    if (!/^[0-9a-f]{32}$/.test(d || "")) { d = hex(16); keep(DEVICE, d); }
    return d;
  }
  function ordinal(n) {
    var t = n % 100;
    if (t >= 10 && t <= 20) return n + "th";
    return n + ({ 1: "st", 2: "nd", 3: "rd" }[n % 10] || "th");
  }
  function fmt(n) { return Math.round(n || 0).toLocaleString("en-US"); }
  function buzz(p) { try { if (navigator.vibrate) navigator.vibrate(p); } catch (e) { /* ignore */ } }
  function say(text) {
    if (!text || text === S.said) return;
    S.said = text;
    var el = $("say");
    el.textContent = "";
    setTimeout(function () { el.textContent = text; }, 40);
  }

  // ------------------------------------------------------------ the network
  function api(method, path, body, ms) {
    var ctl = window.AbortController ? new AbortController() : null;
    var timer = setTimeout(function () { if (ctl) ctl.abort(); }, ms || 15000);
    var headers = {};
    if (S.token) headers["X-Lumen-Party"] = S.token;
    if (body !== undefined) headers["Content-Type"] = "application/json";
    var init = { method: method, headers: headers, cache: "no-store", credentials: "omit", redirect: "error" };
    if (body !== undefined) init.body = JSON.stringify(body);
    if (ctl) init.signal = ctl.signal;
    return fetch(path, init).then(function (r) {
      clearTimeout(timer);
      return r.text().then(function (t) {
        var j = null;
        try { j = t ? JSON.parse(t) : null; } catch (e) { j = null; }
        return { status: r.status, body: j };
      });
    }, function (e) { clearTimeout(timer); throw e; });
  }

  function forget() { keep(STORE, null); S.token = ""; S.seq = null; S.gen++; }

  function connect() {
    S.gen++;
    show("s-connecting");
    api("GET", "/api/hello", undefined, 10000).then(function (r) {
      if (r.status !== 200 || !r.body) throw r;
      S.party = r.body.party;
      var saved = null;
      try { saved = JSON.parse(load(STORE) || "null"); } catch (e) { saved = null; }
      if (saved && saved.party === S.party && saved.token) {
        S.token = saved.token;
        startPolling();
        return;
      }
      forget();
      if (r.body.phase === "ended") return message("ended");
      if (r.body.phase === "playing") return message("started");
      if (r.body.full) return message("full");
      joinScreen();
    }, function (e) {
      if (e && e.status === 429) return message("tries");
      message("lost");
    });
  }

  function startPolling() {
    S.gen++;
    S.fails = 0;
    if (S.ctl) try { S.ctl.abort(); } catch (e) { /* ignore */ }
    poll(S.gen);
  }
  function poll(gen) {
    if (gen !== S.gen || !S.token) return;
    var path = "/api/state" + (S.seq !== null ? "?since=" + S.seq : "");
    api("GET", path, undefined, 32000).then(function (r) {
      if (gen !== S.gen) return;
      if (r.status === 200 && r.body) {
        online();
        S.seq = r.body.seq;
        render(r.body);
        var ph = r.body.phase;
        if (ph === "ended" || ph === "removed" || ph === "denied" || ph === "left") return;
        setTimeout(function () { poll(gen); }, 0);
      } else if (r.status === 401) {   // a new party, or this one forgot us: start again
        forget();
        connect();
      } else if (r.status === 429) {
        setTimeout(function () { poll(gen); }, 1500);
      } else {
        offline(gen);
      }
    }, function () { if (gen === S.gen) offline(gen); });
  }
  function online() {
    S.fails = 0;
    $("recon").hidden = true;
    if (document.body.dataset.screen === "s-msg" && $("s-msg").dataset.kind === "lost") document.body.dataset.screen = "";
  }
  function offline(gen) {
    S.fails++;
    $("recon").hidden = false;
    if (S.fails >= 3 && document.body.dataset.screen !== "s-msg") message("lost", true);
    var wait = Math.min(8000, 1000 * Math.pow(2, S.fails - 1));
    setTimeout(function () { poll(gen); }, wait);
  }
  document.addEventListener("visibilitychange", function () {   // phones pause timers while locked: ask at once
    if (document.visibilityState === "visible" && S.token) startPolling();
  });

  // ------------------------------------------------------------ screens
  function show(id) {
    var was = document.body.dataset.screen;
    if (was === id) return;
    document.body.dataset.screen = id;
    SCREENS.forEach(function (s) { $(s).hidden = s !== id; });
    var el = $(id);
    if (!reduced()) el.animate([{ opacity: 0, transform: "translateY(10px) scale(.99)" }, { opacity: 1, transform: "none" }], { duration: 320, easing: "cubic-bezier(.2,.8,.2,1)" });
    else el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 150 });
    if (id !== "s-play") stopClock();
  }

  var ICONS = {
    check: '<svg viewBox="0 0 24 24"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>',
    half: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5"/><path d="M12 3.5a8.5 8.5 0 0 1 0 17z" class="fillc"/></svg>',
    cross: '<svg viewBox="0 0 24 24"><path d="M7 7l10 10M17 7 7 17"/></svg>',
    clock: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/></svg>',
    party: '<svg viewBox="0 0 24 24"><circle cx="9" cy="8" r="3.2"/><path d="M3 19.5c.6-3.4 3-5.4 6-5.4s5.4 2 6 5.4"/><circle cx="16.8" cy="9" r="2.6"/><path d="M16.5 14.2c2.4.2 4 1.9 4.5 4.8"/></svg>',
    wifi: '<svg viewBox="0 0 24 24"><path d="M2.5 9a14 14 0 0 1 19 0M5.5 12.5a9.5 9.5 0 0 1 13 0M8.6 15.9a5 5 0 0 1 6.8 0"/><path d="M12 19.5h.01"/></svg>',
    stop: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5"/><path d="M6 6l12 12"/></svg>'
  };
  var MESSAGES = {
    ended: { icon: "party", title: "The party’s over. Thanks for playing!", text: "" },
    removed: { icon: "stop", title: "The host removed you from this party.", text: "" },
    denied: { icon: "stop", title: "The host didn’t let you in this time.", text: "", btn: "OK", go: function () { forget(); joinScreen(); } },
    started: { icon: "clock", title: "This game has already started.", text: "Ask the host to play again, then join.", btn: "Try again", go: connect },
    full: { icon: "party", title: "This party is full.", text: "", btn: "Try again", go: connect },
    tries: { icon: "clock", title: "Too many tries. Wait a minute and try again.", text: "", btn: "Try again", go: connect },
    lost: { icon: "wifi", title: "Can’t reach the party.", text: "Make sure you’re on the same Wi-Fi as the host.", btn: "Try again", go: function () { S.token ? startPolling() : connect(); } }
  };
  function message(kind, keepPolling) {
    var m = MESSAGES[kind] || MESSAGES.ended;
    var box = $("s-msg");
    box.dataset.kind = kind;
    $("msg-icon").innerHTML = ICONS[m.icon];
    $("msg-icon").className = "mark" + (kind === "removed" || kind === "denied" ? " bad" : "");
    $("msg-title").textContent = m.title;
    $("msg-text").textContent = m.text;
    $("msg-text").hidden = !m.text;
    var b = $("msg-btn");
    b.hidden = !m.btn;
    b.textContent = m.btn || "";
    b.onclick = m.go || null;
    if (kind === "ended" || kind === "removed") { keep(STORE, null); S.token = ""; S.gen++; }
    if (!keepPolling && kind !== "started") $("recon").hidden = true;
    show("s-msg");
    say(m.title + (m.text ? " " + m.text : ""));
  }

  // ------------------------------------------------------------ joining
  function joinScreen() {
    $("code-box").hidden = !!S.key;
    $("name-err").hidden = true;
    $("code-err").hidden = true;
    $("join-go").disabled = false;
    $("join-go").textContent = "Join";
    show("s-join");
  }
  function cleanName(raw) {
    return String(raw || "").normalize("NFKC").replace(/[\u0000-\u001f\u007f-\u009f­​-‏‪-‮⁠-⁯﻿]/g, "")
      .replace(/\s+/g, " ").trim();
  }
  function nameProblem(raw) {
    var s = cleanName(raw);
    if (!s) return "Type a name";
    if (Array.from(s).length > 16) return "16 characters at most";
    try {
      if (!new RegExp("^[\\p{L}\\p{M}\\p{N} ._'’-]+$", "u").test(s)) return "Use letters, numbers and spaces";
      if (!new RegExp("[\\p{L}\\p{N}]", "u").test(s)) return "Type a name";
    } catch (e) { /* (an old browser without \p: the host checks anyway) */ }
    return "";
  }
  function fieldError(input, errEl, text) {
    errEl.textContent = text || "";
    errEl.hidden = !text;
    input.setAttribute("aria-invalid", text ? "true" : "false");
  }
  $("name-in").addEventListener("input", function () {
    var v = $("name-in").value;
    fieldError($("name-in"), $("name-err"), v ? nameProblem(v) : "");
  });
  $("code-in").addEventListener("input", function () { fieldError($("code-in"), $("code-err"), ""); });
  $("join-form").addEventListener("submit", function (e) {
    e.preventDefault();
    var nameIn = $("name-in"), codeIn = $("code-in");
    var problem = nameProblem(nameIn.value);
    var body = { name: cleanName(nameIn.value), device: device() };
    if (S.key) body.key = S.key;
    else {
      var c = codeIn.value.replace(/[\s\-_.]/g, "");
      if (!/^[0-9]{6}$/.test(c)) { fieldError(codeIn, $("code-err"), "That room code didn’t work. Check the host’s screen."); codeIn.focus(); return; }
      body.code = c;
    }
    if (problem) { fieldError(nameIn, $("name-err"), problem); nameIn.focus(); return; }
    var go = $("join-go");
    go.disabled = true;
    go.textContent = "Joining…";
    api("POST", "/api/join", body, 12000).then(function (r) {
      go.disabled = false;
      go.textContent = "Join";
      var j = r.body || {};
      if ((r.status === 200 || r.status === 202) && j.token) {
        S.token = j.token;
        S.party = j.party || S.party;
        keep(STORE, JSON.stringify({ party: S.party, token: S.token }));
        S.key = "";
        skeep(KEY, "");
        S.seq = null;
        nameIn.blur();
        startPolling();
      } else if (r.status === 401) {
        if (S.key) { S.key = ""; skeep(KEY, ""); $("code-box").hidden = false; }   // (an old QR code: type the room code)
        fieldError(codeIn, $("code-err"), "That room code didn’t work. Check the host’s screen.");
        codeIn.focus();
      } else if (r.status === 409 || r.status === 422) {
        fieldError(nameIn, $("name-err"), j.msg || (r.status === 409 ? "Someone already has that name" : "Pick another name"));
        nameIn.focus();
      } else if (r.status === 403) message("removed");
      else if (r.status === 423) message("started");
      else if (r.status === 410) message("ended");
      else if (r.status === 503) message("full");
      else if (r.status === 429) fieldError(nameIn, $("name-err"), "Too many tries. Wait a minute and try again.");
      else fieldError(nameIn, $("name-err"), "That didn’t work. Try again.");
    }, function () { go.disabled = false; go.textContent = "Join"; message("lost"); });
  });
  function leave() {
    var t = S.token;
    forget();
    if (t) {
      var h = { "Content-Type": "application/json", "X-Lumen-Party": t };
      fetch("/api/leave", { method: "POST", headers: h, body: "{}", cache: "no-store", credentials: "omit" }).catch(function () {});
    }
    joinScreen();
  }
  $("lb-leave").addEventListener("click", leave);
  $("wait-cancel").addEventListener("click", leave);

  // ------------------------------------------------------------ the question's HTML: a second allowlist pass
  var TAGS = { B: 1, STRONG: 1, I: 1, EM: 1, U: 1, S: 1, SUB: 1, SUP: 1, BR: 1, P: 1, DIV: 1, SPAN: 1, UL: 1, OL: 1, LI: 1,
    TABLE: 1, THEAD: 1, TBODY: 1, TFOOT: 1, TR: 1, TD: 1, TH: 1, HR: 1, BLOCKQUOTE: 1, PRE: 1, CODE: 1, H1: 1, H2: 1, H3: 1,
    H4: 1, SMALL: 1, MARK: 1, RUBY: 1, RT: 1, RP: 1, IMG: 1 };
  var CLASSES = { cloze: 1, "cloze-inactive": 1, blank: 1, ctx: 1, ans: 1, claim: 1, claimline: 1, prompt: 1 };
  function scrub(node) {
    Array.prototype.slice.call(node.childNodes).forEach(function (k) {
      if (k.nodeType === 3) return;
      if (k.nodeType !== 1 || !TAGS[k.nodeName]) { node.removeChild(k); return; }
      Array.prototype.slice.call(k.attributes).forEach(function (a) {
        var n = a.name.toLowerCase(), ok = false;
        if (n === "class") {
          var cls = a.value.split(/\s+/).filter(function (c) { return CLASSES[c]; });
          if (cls.length) { k.setAttribute("class", cls.join(" ")); ok = true; }
        } else if ((n === "colspan" || n === "rowspan") && /^[0-9]{1,2}$/.test(a.value)) ok = true;
        else if (n === "data-i" && k.nodeName === "IMG" && /^[0-9]{1,2}$/.test(a.value)) ok = true;
        else if (n === "data-w" && k.nodeName === "SPAN" && /^(4|8|12|16)$/.test(a.value)) ok = true;
        else if (n === "alt" && k.nodeName === "IMG") ok = true;
        if (!ok) k.removeAttribute(a.name);
      });
      scrub(k);
    });
  }
  function setHTML(el, html, qid, maxPics) {
    el.textContent = "";
    if (!html) return;
    var doc = new DOMParser().parseFromString("<!doctype html><body>" + html, "text/html");   // inert: nothing runs or loads
    scrub(doc.body);
    while (doc.body.firstChild) el.appendChild(document.adoptNode(doc.body.firstChild));
    Array.prototype.slice.call(el.querySelectorAll("img")).forEach(function (img) {
      var i = parseInt(img.getAttribute("data-i"), 10);
      var box = document.createElement("span");
      box.className = "pic";
      img.parentNode.replaceChild(box, img);
      if (isNaN(i) || i >= maxPics) { box.remove(); return; }
      img.removeAttribute("data-i");
      box.appendChild(img);
      picture(qid, i, img, box);
    });
  }
  function picture(qid, i, img, box) {
    if (S.picsQ !== qid) {
      Object.keys(S.pics).forEach(function (k) { var u = S.pics[k]; if (typeof u === "string") try { URL.revokeObjectURL(u); } catch (e) { /* ignore */ } });
      S.pics = {};
      S.picsQ = qid;
    }
    var key = String(i);
    var use = function (url) { img.onload = function () { box.classList.add("done"); }; img.src = url; };
    if (typeof S.pics[key] === "string") { use(S.pics[key]); return; }
    var waiting = S.pics[key] || [];
    waiting.push(use);
    S.pics[key] = waiting;
    if (waiting.length > 1) return;
    fetch("/api/media?q=" + qid + "&i=" + i, { headers: { "X-Lumen-Party": S.token }, cache: "no-store", credentials: "omit" })
      .then(function (r) { if (!r.ok) throw r; return r.blob(); })
      .then(function (b) {
        if (S.picsQ !== qid) return;
        var url = URL.createObjectURL(b);
        var fns = S.pics[key];
        S.pics[key] = url;
        (fns || []).forEach(function (f) { f(url); });
      }, function () { if (S.picsQ === qid) delete S.pics[key]; box.classList.add("fail"); });
  }

  // ------------------------------------------------------------ the game
  var SHAPES = [
    '<svg viewBox="0 0 24 24"><path d="M12 4 21 19.5H3z"/></svg>',
    '<svg viewBox="0 0 24 24"><path d="M12 2.8 21.2 12 12 21.2 2.8 12z"/></svg>',
    '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.6"/></svg>',
    '<svg viewBox="0 0 24 24"><rect x="4" y="4" width="16" height="16" rx="2"/></svg>'];
  var LETTERS = ["A", "B", "C", "D"], SHAPE_NAMES = ["triangle", "diamond", "circle", "square"];
  var KEYS = '<rect x="2.5" y="6" width="19" height="12" rx="2.5"/><path d="M6 10h.01M9.5 10h.01M13 10h.01M16.5 10h.01M7.5 14h9"/>';
  var BADGE_ICON = {
    type: '<svg viewBox="0 0 24 24" aria-hidden="true">' + KEYS + "</svg>",
    pick: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3.5" y="3.5" width="7" height="7" rx="1.6"/><rect x="13.5" y="3.5" width="7" height="7" rx="1.6"/><rect x="3.5" y="13.5" width="7" height="7" rx="1.6"/><rect x="13.5" y="13.5" width="7" height="7" rx="1.6"/></svg>',
    tf: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m3.5 12.5 3 3 6-7"/><path d="m14 9 6 6M20 9l-6 6"/></svg>',
    clozle: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="8" width="5" height="8" rx="1.2"/><rect x="9.5" y="8" width="5" height="8" rx="1.2"/><rect x="16" y="8" width="5" height="8" rx="1.2"/></svg>',
    match: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="7" height="6" rx="1.5"/><rect x="14" y="14" width="7" height="6" rx="1.5"/><path d="M10 7h2.5a2 2 0 0 1 2 2v5"/></svg>',
    arcade: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="2.5" y="7" width="19" height="11" rx="5"/><path d="M7.5 10.5v4M5.5 12.5h4"/><path d="M15.5 11.5h.01M17.5 13.5h.01"/></svg>',
    arena: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 17h6a3 3 0 0 0 0-6H8a3 3 0 0 1 0-6h9"/><circle cx="18.5" cy="5" r="1.6"/></svg>'
  };
  BADGE_ICON.words = BADGE_ICON.type;
  var MODES_ALL = ["ready", "type", "choices", "tf", "kb", "pad", "line", "sent"];

  function render(v) {
    var was = S.view;
    S.view = v;
    var ph = v.phase;
    if (ph !== "open" || !v.q || v.q.kind !== "arcade") stopGame(was);
    if (ph === "lobby") lobby(v);
    else if (ph === "pending") show("s-wait");
    else if (ph === "ready" || ph === "open" || ph === "closed") play(v);
    else if (ph === "reveal") result(v);
    else if (ph === "final") finale(v);
    else if (ph === "left") { forget(); joinScreen(); }
    else message(ph);
  }

  function lobby(v) {
    $("lb-av").textContent = v.me.avatar;
    $("lb-hi").textContent = "You’re in, " + v.me.name + "!";
    $("lb-n").textContent = v.players === 1 ? "1 player" : v.players + " players";
    S.finKey = "";
    show("s-lobby");
  }

  // the bottom panel shows one thing at a time ("line" can join another: a note under the keyboard)
  function mode(which, withLine) {
    MODES_ALL.forEach(function (m) { $("ph-" + m).hidden = !(m === which || (m === "line" && withLine)); });
    document.body.dataset.mode = which;
  }
  function stage(kind) {
    var quiz = !/^(match|arcade|arena)$/.test(kind);
    $("ph-card").hidden = !quiz;
    $("ph-board").hidden = kind !== "clozle";
    $("ph-match").hidden = kind !== "match";
    $("ph-game").hidden = kind !== "arcade";
    $("ph-arena").hidden = kind !== "arena";
    document.body.dataset.kind = kind;
  }
  function line(text) { $("ph-line").textContent = text || ""; }

  function play(v) {
    var q = v.q, now = performance.now();
    var fresh = S.qid !== q.id;
    if (fresh) {
      S.qid = q.id;
      S.sending = false;
      $("ph-n").textContent = q.n + "/" + q.of;
      $("ph-badge").innerHTML = (BADGE_ICON[q.kind] || "") + "<span></span>";
      $("ph-badge").querySelector("span").textContent = q.badge;
      $("ph-badge").className = "badge k-" + q.kind;
      stage(q.kind);
      setHTML($("ph-q"), q.html, q.id, q.pictures || 0);
      $("ph-q").classList.toggle("long", !!q.long);
      $("ph-stage").scrollTop = 0;
      var input = $("ans-in");
      input.value = "";
      input.placeholder = q.kind === "words" ? "The key words are enough" : "Type your answer";
      $("ans-label").textContent = q.kind === "words" ? "Your answer. The key words are enough" : "Your answer";
      drawChoices(q);
      $("ph-echo").textContent = "";
      $("ph-tf").querySelectorAll("button").forEach(function (b) { b.disabled = false; b.classList.remove("picked"); });
      if (q.kind === "clozle") czBoard(q, v.mine || {});
      if (q.kind === "match") mtBoard(q, v.mine || {});
      if (q.kind === "arcade") { $("ph-game").textContent = ""; $("ph-game").dataset.game = q.game || ""; }
      $("ph-readyt").textContent = q.kind === "arcade" ? (q.badge + ": get ready") : q.kind === "arena" ? "The snakes are coming out" : "Get ready";
    } else if (q.choices && !$("ph-choices").childElementCount) drawChoices(q);   // (Pick one's choices come when it opens)
    if (q.kind === "match" && q.tiles && !$("ph-match").childElementCount) mtBoard(q, v.mine || {});
    S.openAt = now + (q.opensIn || 0);
    S.closeAt = now + (q.closesIn || 0);
    S.limit = Math.max(1, (q.limit || 1) * 1000);
    var mine = v.mine || {}, local = S.sent[q.id];
    show("s-play");
    if (q.kind === "clozle") playClozle(v, q, mine);
    else if (q.kind === "match") playMatch(v, q, mine);
    else if (q.kind === "arcade") playArcade(v, q, mine);
    else if (q.kind === "arena") playArena(v, q, mine);
    else {
      var sent = mine.sent || !!local;
      if (v.phase === "ready") mode("ready");
      else if (sent) { sentView(q, mine.sent ? mine : local); mode("sent"); }
      else if (v.phase === "open") {
        mode(q.kind === "pick" ? "choices" : q.kind === "tf" ? "tf" : "type");
        $("ans-go").disabled = S.sending;
        $("ph-choices").querySelectorAll("button").forEach(function (b) { b.disabled = S.sending; });
      } else { timesUp(); mode("sent"); }
    }
    if (v.phase === "open") say("Question " + q.n + ". " + q.badge + ". " + q.limit + " seconds.");
    else if (v.phase === "ready") say("Question " + q.n + " of " + q.of + ". " + q.badge + ". Get ready.");
    startClock();
  }

  function drawChoices(q) {
    var box = $("ph-choices");
    box.innerHTML = "";
    if (q.kind !== "pick") return;
    var list = q.choices || [];
    box.classList.toggle("stack", list.some(function (c) { return c.length > 24; }));
    list.forEach(function (c, i) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "choice t" + i;
      b.innerHTML = '<span class="shape" aria-hidden="true">' + SHAPES[i] + "<i>" + LETTERS[i] + '</i></span><span class="ct"></span>';
      b.querySelector(".ct").textContent = c;
      b.setAttribute("aria-label", LETTERS[i] + ", " + SHAPE_NAMES[i] + ": " + c);
      b.addEventListener("click", function () { answer({ choice: i }, b); });
      box.appendChild(b);
    });
  }
  $("ph-tf").addEventListener("click", function (e) {
    var b = e.target.closest("button[data-c]");
    if (b && !b.disabled) answer({ choice: parseInt(b.dataset.c, 10) }, b);
  });

  function sentView(q, m) {
    var echo = $("ph-echo");
    if (q.kind === "pick" && m && m.choice !== undefined && m.choice !== null) {
      echo.innerHTML = '<span class="mini t' + m.choice + '" aria-hidden="true">' + SHAPES[m.choice] + "</span><span></span>";
      echo.lastChild.textContent = LETTERS[m.choice] + ". " + ((q.choices || [])[m.choice] || "");
    } else if (q.kind === "tf" && m && (m.choice === 0 || m.choice === 1)) echo.textContent = m.choice === 0 ? "True" : "False";
    else echo.textContent = m && m.text ? "“" + m.text + "”" : "";
    $("ph-sent").classList.remove("late");
    $("ph-sent").querySelector("b").textContent = "Answer in";
    $("ph-sent").querySelector(".muted").textContent = "Waiting for the others…";
  }
  function timesUp() {
    $("ph-sent").classList.add("late");
    $("ph-sent").querySelector("b").textContent = "Time’s up";
    $("ph-echo").textContent = "";
    $("ph-sent").querySelector(".muted").textContent = "Waiting for the others…";
  }
  function waiting(title, text, late) {
    $("ph-sent").classList.toggle("late", !!late);
    $("ph-sent").querySelector("b").textContent = title;
    $("ph-echo").textContent = text || "";
    $("ph-sent").querySelector(".muted").textContent = "Waiting for the others…";
  }

  function post(path, body) { return api("POST", path, body, 10000); }

  function answer(payload, btn) {
    var v = S.view;
    if (!v || !v.q || v.phase !== "open" || S.sending) return;
    var q = v.q;
    if (payload.text !== undefined && !payload.text.trim()) { $("ans-in").focus(); return; }
    S.sending = true;
    buzz(10);   // on the same frame as the press
    if (btn) btn.classList.add("picked");
    $("ans-go").disabled = true;
    document.querySelectorAll("#ph-choices button, #ph-tf button").forEach(function (b) { b.disabled = true; });
    var body = { q: q.id };
    if (payload.choice !== undefined) body.choice = payload.choice; else body.text = payload.text;
    post("/api/answer", body).then(function (r) {
      S.sending = false;
      var why = r.body && r.body.why;
      if (r.status === 200 || why === "already") {
        S.sent[q.id] = payload;
        if (S.view && S.view.q && S.view.q.id === q.id && S.view.phase === "open") { sentView(q, payload); mode("sent"); $("ans-in").blur(); }
        say("Answer in");
      } else if (why === "closed") {
        if (S.view && S.view.q && S.view.q.id === q.id) { timesUp(); mode("sent"); }
      } else unlock();
    }, function () { S.sending = false; unlock(); });
  }
  function unlock() {
    $("ans-go").disabled = false;
    document.querySelectorAll("#ph-choices button, #ph-tf button").forEach(function (b) { b.disabled = false; b.classList.remove("picked"); });
  }
  $("ph-type").addEventListener("submit", function (e) { e.preventDefault(); answer({ text: $("ans-in").value }); });
  $("ph-bottom").addEventListener("click", function (e) {   // a tap anywhere on the bottom panel opens the keyboard
    if (document.body.dataset.mode === "type" && !e.target.closest("button, input")) $("ans-in").focus();
  });

  // ------------------------------------------------------------ Clozle race: guess the word, Wordle style
  var KB_ROWS = ["QWERTYUIOP", "ASDFGHJKL", "+ZXCVBNM-"];
  function czBoard(q, mine) {
    var n = q.letters || 5, box = $("ph-board");
    S.cz = { qid: q.id, typed: "", rows: [], busy: false, keys: {} };
    box.style.setProperty("--n", n);
    box.innerHTML = Array.apply(null, Array(q.tries || 6)).map(function () {
      return '<div class="czr">' + new Array(n + 1).join('<span class="czt"></span>') + "</div>";
    }).join("");
    S.cz.rows = Array.prototype.slice.call(box.querySelectorAll(".czr"));
    var kb = $("ph-kb");
    kb.innerHTML = KB_ROWS.map(function (r) {
      return '<div class="kbr">' + r.split("").map(function (ch) {
        if (ch === "+") return '<button type="button" class="kk wide" data-k="Enter">Enter</button>';
        if (ch === "-") return '<button type="button" class="kk wide" data-k="Back" aria-label="Delete"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8.5 6H20v12H8.5L3 12z"/><path d="m11.5 9.5 5 5M16.5 9.5l-5 5"/></svg></button>';
        return '<button type="button" class="kk" data-k="' + ch + '">' + ch + "</button>";
      }).join("") + "</div>";
    }).join("");
    kb.querySelectorAll("[data-k]").forEach(function (b) { S.cz.keys[b.dataset.k] = b; });
    (mine.guesses || []).forEach(function (g, i) { paintRow(i, g.w, g.m, false); });
  }
  var RANK = { n: 1, y: 2, g: 3 };
  function paintRow(i, word, marks, animate) {
    var row = S.cz.rows[i];
    if (!row) return;
    var tiles = row.children;
    for (var k = 0; k < tiles.length; k++) {
      (function (t, ch, m, k) {
        var paint = function () {
          t.textContent = ch; t.className = "czt " + m;
          var key = S.cz.keys[ch];
          if (key && (RANK[m] || 0) > (RANK[key.dataset.st] || 0)) { key.dataset.st = m; key.classList.remove("g", "y", "n"); key.classList.add(m); }
        };
        if (!animate || reduced()) { paint(); return; }
        t.textContent = ch;
        setTimeout(function () {
          t.animate([{ transform: "rotateX(0)" }, { transform: "rotateX(90deg)" }], { duration: 130, easing: "ease-in" }).onfinish = function () {
            paint(); t.animate([{ transform: "rotateX(90deg)" }, { transform: "rotateX(0)" }], { duration: 130, easing: "ease-out" });
          };
        }, k * 90);
      })(tiles[k], word[k] || "", marks[k] || "n", k);
    }
    row.dataset.done = "1";
  }
  function czRow() { return S.cz.rows[S.cz.rows.filter(function (r) { return r.dataset.done; }).length]; }
  function czDraw() {
    var row = czRow();
    if (!row) return;
    Array.prototype.forEach.call(row.children, function (t, i) { t.textContent = S.cz.typed[i] || ""; t.classList.toggle("f", i < S.cz.typed.length); });
  }
  function czShake(text) {
    var row = czRow();
    line(text);
    if (!row) return;
    if (reduced()) { row.classList.add("bad"); setTimeout(function () { row.classList.remove("bad"); }, 650); return; }
    row.animate([{ transform: "none" }, { transform: "translateX(-6px)" }, { transform: "translateX(6px)" }, { transform: "translateX(-4px)" }, { transform: "none" }], { duration: 320, easing: "ease-out" });
  }
  function czPress(k) {
    var v = S.view;
    if (!v || !v.q || v.q.kind !== "clozle" || v.phase !== "open" || S.cz.busy || (v.mine && v.mine.done)) return;
    var n = v.q.letters || 5;
    if (k === "Back") S.cz.typed = S.cz.typed.slice(0, -1);
    else if (k === "Enter") return czSend(v.q);
    else if (/^[A-Z]$/.test(k) && S.cz.typed.length < n) S.cz.typed += k;
    line("");
    czDraw();
  }
  function czSend(q) {
    var n = q.letters || 5, g = S.cz.typed;
    if (g.length < n) { czShake("Not enough letters"); return; }
    S.cz.busy = true;
    buzz(10);
    post("/api/answer", { q: q.id, guess: g }).then(function (r) {
      S.cz.busy = false;
      var b = r.body || {};
      if (r.status === 200 && b.marks) {
        var i = S.cz.rows.filter(function (x) { return x.dataset.done; }).length;
        S.cz.typed = "";
        paintRow(i, g, b.marks, true);
        if (b.solved) { line("Solved in " + (i + 1) + "!"); buzz(20); say("Solved in " + (i + 1)); }
        else if (!b.left) line("Out of guesses");
        else line("");
      } else if (b.why === "word") czShake("Not in the word list");
      else if (b.why === "done" || b.why === "closed") line("");
      else czShake("That didn’t send. Try again.");
    }, function () { S.cz.busy = false; czShake("That didn’t send. Try again."); });
  }
  $("ph-kb").addEventListener("click", function (e) { var b = e.target.closest("[data-k]"); if (b) czPress(b.dataset.k); });
  function playClozle(v, q, mine) {
    if (S.cz.qid !== q.id) czBoard(q, mine);
    if (v.phase === "ready") { mode("ready"); return; }
    if (v.phase === "open" && !mine.done) { mode("kb", true); return; }
    if (mine.solved) waiting("Solved in " + (mine.guesses || []).length + "!");
    else if (mine.done) waiting("Out of guesses");
    else timesUp();
    mode("sent");
  }

  // ------------------------------------------------------------ Match race: pair each question with its answer
  function mtBoard(q, mine) {
    var box = $("ph-match");
    S.mt = { qid: q.id, sel: null, busy: false, waitUntil: 0, found: {} };
    (mine.found || []).forEach(function (id) { S.mt.found[id] = 1; });
    if (!q.tiles) { box.innerHTML = ""; return; }
    var col = function (side, label) {
      return '<div class="mcol ' + side + '" role="group" aria-label="' + label + '">' + q.tiles.filter(function (t) { return t.side === side; }).map(function (t) {
        return '<button type="button" class="mtile' + (S.mt.found[t.id] ? " done" : "") + '" data-id="' + t.id + '" data-side="' + side + '"></button>';
      }).join("") + "</div>";
    };
    box.innerHTML = col("q", "Questions") + col("a", "Answers");
    q.tiles.forEach(function (t) { var b = box.querySelector('[data-id="' + t.id + '"]'); if (b) { b.textContent = t.text; if (S.mt.found[t.id]) b.disabled = true; } });
  }
  $("ph-match").addEventListener("click", function (e) {
    var b = e.target.closest(".mtile");
    var v = S.view;
    if (!b || b.disabled || !v || !v.q || v.q.kind !== "match" || v.phase !== "open" || S.mt.busy) return;
    if (performance.now() < S.mt.waitUntil) return;
    var sel = S.mt.sel;
    if (sel && sel.dataset.side === b.dataset.side) { sel.classList.remove("sel"); sel = null; }
    if (!sel) { S.mt.sel = b; b.classList.add("sel"); buzz(5); return; }
    if (sel === b) { b.classList.remove("sel"); S.mt.sel = null; return; }
    S.mt.sel = null;
    S.mt.busy = true;
    b.classList.add("sel");
    var pair = [parseInt(sel.dataset.id, 10), parseInt(b.dataset.id, 10)], q = v.q;
    post("/api/answer", { q: q.id, pair: pair }).then(function (r) {
      S.mt.busy = false;
      var res = r.body || {};
      [sel, b].forEach(function (x) { x.classList.remove("sel"); });
      if (r.status === 200 && res.hit) {
        buzz(15);
        [sel, b].forEach(function (x) { x.disabled = true; S.mt.found[x.dataset.id] = 1; x.classList.add("done"); });
        line(res.done ? "Board cleared!" : res.found + " of " + res.of + " pairs");
      } else if (r.status === 200 || res.why === "wait") {
        var ms = res.waitMs || 1000;
        S.mt.waitUntil = performance.now() + ms;
        [sel, b].forEach(function (x) {
          x.classList.add("miss");
          if (!reduced()) x.animate([{ transform: "none" }, { transform: "translateX(-5px)" }, { transform: "translateX(5px)" }, { transform: "none" }], { duration: 300 });
        });
        $("ph-match").classList.add("wait");
        line("Not a pair. Wait a moment…");
        setTimeout(function () { [sel, b].forEach(function (x) { x.classList.remove("miss"); }); $("ph-match").classList.remove("wait"); line(""); }, ms);
      }
    }, function () { S.mt.busy = false; [sel, b].forEach(function (x) { x.classList.remove("sel"); }); });
  });
  function playMatch(v, q, mine) {
    if (S.mt.qid !== q.id) mtBoard(q, mine);
    if (v.phase === "ready") { mode("ready"); return; }
    var of = q.tiles ? q.tiles.length / 2 : 0, found = (mine.found || []).length / 2;
    if (v.phase === "open" && !mine.done) { mode("line", true); if (!$("ph-line").textContent) line(found + " of " + of + " pairs"); return; }
    if (mine.done) waiting("Board cleared!", (mine.misses ? mine.misses + (mine.misses === 1 ? " wrong pair" : " wrong pairs") : "No wrong pairs"));
    else timesUp();
    mode("sent");
  }

  // ------------------------------------------------------------ Arcade battle: the game on this phone
  function playArcade(v, q, mine) {
    if (v.phase === "ready") { mode("ready"); return; }
    if (v.phase === "open") {
      if (S.gameQ !== q.id && window.LumenArcade) {
        S.gameQ = q.id;
        var base = mine.score || 0;
        S.game = LumenArcade.start($("ph-game"), {
          game: q.game, seed: q.seed || 1, endsAt: S.closeAt, reduced: reduced(),
          onScore: function (score, runs) {
            line(fmt(base + score) + " points");
            post("/api/answer", { q: q.id, score: base + score, runs: runs });
          }
        });
        line(fmt(base) + " points");
      }
      mode("line", true);
      return;
    }
    stopGame(v);
    waiting("Time’s up", fmt(mine.score || 0) + " points", true);
    mode("sent");
  }
  function stopGame() { if (S.game) { try { S.game.stop(); } catch (e) { /* ignore */ } S.game = null; } }

  // ------------------------------------------------------------ Snake arena: steer your snake on the big screen
  function turn(d) {
    var v = S.view;
    if (!v || !v.q || v.q.kind !== "arena" || v.phase !== "open") return;
    buzz(6);
    post("/api/answer", { q: v.q.id, dir: d });
  }
  // an arrow turns on the press and looks pressed ("held") until that finger lifts, wherever it lifts. (Not
  // "down": that class is the Down arrow's own cell in the pad.)
  var held = {};
  function letGo(e) {
    var only = e.type === "blur" ? "" : String(e.pointerId);
    Object.keys(held).forEach(function (id) {
      if (only && id !== only) return;
      held[id].classList.remove("held");
      delete held[id];
    });
  }
  $("ph-pad").addEventListener("pointerdown", function (e) {
    var b = e.target.closest("[data-d]");
    if (!b) return;
    e.preventDefault();
    if (held[e.pointerId]) held[e.pointerId].classList.remove("held");
    held[e.pointerId] = b;
    b.classList.add("held");
    turn(b.dataset.d);
  });
  window.addEventListener("pointerup", letGo, true);
  window.addEventListener("pointercancel", letGo, true);
  window.addEventListener("blur", letGo);   // (a call or the app switcher: no pointerup comes)
  $("ph-pad").addEventListener("click", function (e) { if (e.detail === 0) { var b = e.target.closest("[data-d]"); if (b) turn(b.dataset.d); } });   // (keyboard and switch access)
  (function () {   // a swipe on the stage steers too
    var sx = 0, sy = 0, on = false;
    $("ph-arena").addEventListener("pointerdown", function (e) { sx = e.clientX; sy = e.clientY; on = true; });
    $("ph-arena").addEventListener("pointermove", function (e) {
      if (!on) return;
      var dx = e.clientX - sx, dy = e.clientY - sy;
      if (Math.max(Math.abs(dx), Math.abs(dy)) > 22) { turn(Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? "r" : "l") : (dy > 0 ? "d" : "u")); sx = e.clientX; sy = e.clientY; }
    });
    $("ph-arena").addEventListener("pointerup", function () { on = false; });
  })();
  document.addEventListener("keydown", function (e) {
    var v = S.view;
    if (!v || !v.q || v.phase !== "open" || document.body.dataset.screen !== "s-play") return;
    if (v.q.kind === "arena") {
      var d = { ArrowUp: "u", ArrowDown: "d", ArrowLeft: "l", ArrowRight: "r" }[e.key];
      if (d) { e.preventDefault(); turn(d); }
    } else if (v.q.kind === "clozle" && !e.metaKey && !e.ctrlKey && !e.altKey) {
      var k = e.key.length === 1 ? e.key.toUpperCase() : e.key;
      if (/^[A-Z]$/.test(k)) { e.preventDefault(); czPress(k); } else if (k === "Enter") { e.preventDefault(); czPress("Enter"); } else if (k === "Backspace") { e.preventDefault(); czPress("Back"); }
    }
  });
  function playArena(v, q, mine) {
    $("ar-swatch").style.background = mine.color || "var(--accent)";
    $("ar-you").textContent = mine.colorName ? "You’re the " + mine.colorName + " snake" : "Watch the big screen";
    var stat = !mine.colorName ? "The arena is full, so you’re watching this round." : mine.alive ? "Length " + mine.len + " · " + fmt(mine.score) + " points"
      : "Out! Back in a moment · " + fmt(mine.score) + " points";
    $("ar-stat").textContent = stat;
    $("ph-arena").classList.toggle("out", !mine.alive && !!mine.colorName);
    if (S.arenaQ === q.id && S.arenaAlive && !mine.alive && mine.colorName) buzz([30, 40, 30]);
    S.arenaQ = q.id;
    S.arenaAlive = !!mine.alive;
    if (v.phase === "ready") { mode("ready"); return; }
    if (v.phase === "open" && mine.colorName) { mode("pad"); return; }
    if (v.phase === "open") { waiting("Watch the big screen"); mode("sent"); return; }
    waiting("Time’s up", fmt(mine.score || 0) + " points", true);
    mode("sent");
  }

  // the timer: one frame loop while a question is open (or counting down), stopped otherwise
  function startClock() {
    if (S.raf) return;
    var step = function () {
      S.raf = 0;
      var v = S.view;
      if (!v || !v.q || document.body.dataset.screen !== "s-play") { $("tbar").classList.remove("on"); return; }
      var now = performance.now(), bar = $("tfill");
      if (v.phase === "ready") {
        var n = Math.max(1, Math.ceil((S.openAt - now) / 1000));
        if ($("ph-count").textContent !== String(n)) {
          $("ph-count").textContent = String(n);
          if (!reduced()) $("ph-count").animate([{ transform: "scale(1.3)", opacity: 0.3 }, { transform: "none", opacity: 1 }], { duration: 260, easing: "cubic-bezier(.2,.8,.2,1)" });
        }
        $("ph-secs").textContent = "";
        $("tbar").classList.add("on");
        bar.style.transform = "scaleX(1)";
      } else if (v.phase === "open") {
        var left = Math.max(0, S.closeAt - now), secs = Math.ceil(left / 1000);
        var f = reduced() ? Math.min(1, secs * 1000 / S.limit) : left / S.limit;
        bar.style.transform = "scaleX(" + Math.max(0, Math.min(1, f)) + ")";
        $("tbar").classList.add("on");
        $("tbar").classList.toggle("late", left <= 5000);
        $("ph-secs").textContent = secs + "s";
        $("ph-secs").classList.toggle("late", left <= 5000);
      } else {
        bar.style.transform = "scaleX(0)";
        $("ph-secs").textContent = "";
        return;
      }
      S.raf = requestAnimationFrame(step);
    };
    S.raf = requestAnimationFrame(step);
  }
  function stopClock() { if (S.raf) cancelAnimationFrame(S.raf); S.raf = 0; $("tbar").classList.remove("on", "late"); }

  // ------------------------------------------------------------ the result
  function topList(el, top) {
    el.innerHTML = "";
    (top || []).forEach(function (r) {
      var li = document.createElement("li");
      if (r.me) li.className = "me";
      li.innerHTML = '<span class="rk"></span><span class="av" aria-hidden="true"></span><span class="nm"></span><b class="sc"></b>';
      li.querySelector(".rk").textContent = r.rank;
      li.querySelector(".av").textContent = r.avatar;
      li.querySelector(".nm").textContent = r.name + (r.me ? " (you)" : "");
      li.querySelector(".sc").textContent = fmt(r.score);
      el.appendChild(li);
    });
  }
  function looks(q, r, verdict) {
    var k = q.kind;
    if (k === "clozle") return verdict === "right" ? ["check", "Solved in " + r.tries + "!"] : verdict === "none" ? ["clock", "Time’s up"] : ["cross", "Not this time"];
    if (k === "match") return verdict === "right" ? ["check", "Board cleared!"] : verdict === "partly" ? ["half", r.matched + " of " + r.keys + " pairs"] : verdict === "none" ? ["clock", "Time’s up"] : ["cross", "No pairs this time"];
    if (k === "arcade" || k === "arena") {
      if (!r.score) return ["clock", "No points this round"];
      return [r.place === 1 ? "check" : "half", r.place === 1 ? "Top score!" : ordinal(r.place) + " this round"];
    }
    return ({ right: ["check", "Correct"], partly: ["half", "Partly right"], wrong: ["cross", "Not quite"], none: ["clock", "Time’s up"] }[verdict]) || ["clock", "Time’s up"];
  }
  function result(v) {
    var r = v.result || {}, q = v.q || {}, me = v.me || {};
    var key = JSON.stringify([q.id, r, me.rank, v.top, v.contests]);
    show("s-res");
    if (key === S.resKey) return;
    var first = S.resKey.indexOf("[" + q.id + ",") !== 0;
    S.resKey = key;
    var verdict = r.verdict || "none", look = looks(q, r, verdict);
    var shade = (q.kind === "arcade" || q.kind === "arena") ? (r.place === 1 ? "right" : r.score ? "partly" : "none") : verdict;
    $("rs-line").className = "rline v-" + shade;
    $("rs-icon").innerHTML = ICONS[look[0]];
    $("rs-title").textContent = look[1];
    var pts = r.points || 0;
    var ln = verdict === "partly" && r.keys && q.kind !== "match" ? r.matched + " of " + r.keys + (q.kind === "words" ? " key words" : " parts") + " · +" + fmt(pts) : (pts ? "+" + fmt(pts) : "");
    $("rs-points").textContent = ln;
    $("rs-points").hidden = !ln;
    var race = q.kind === "match" || q.kind === "arcade" || q.kind === "arena";
    $("rs-lbl").textContent = q.kind === "clozle" ? "The word" : q.kind === "tf" ? "The answer was" : race ? "This round" : "The answer";
    $("rs-answer").textContent = race ? (q.kind === "match" ? (r.matched || 0) + " of " + (r.keys || (q.tiles ? q.tiles.length / 2 : 0)) + " pairs"
      : fmt(r.score || 0) + " points" + (r.best && r.best !== r.score ? " · best " + fmt(r.best) : "")) : (r.answer || "");
    $("rs-answer").classList.toggle("plain", race);
    var mine = v.mine || {}, yours = $("rs-yours");
    if (verdict !== "right" && mine.sent && !race && q.kind !== "clozle") {
      yours.hidden = false;
      yours.textContent = q.kind === "pick" && mine.choice !== undefined && mine.choice !== null
        ? "You picked " + LETTERS[mine.choice] + ". " + ((q.choices || [])[mine.choice] || "")
        : q.kind === "tf" ? "You said " + (mine.choice === 0 ? "true" : "false") + " to “" + ((q.html || "").replace(/<[^>]*>/g, "").length ? claimText(q) : "") + "”"
        : "You said “" + (mine.text || "") + "”";
    } else yours.hidden = true;
    contestBox(v, r);
    votes(v);
    var st = $("rs-streak");
    st.hidden = !(r.bonus > 0);
    st.textContent = r.bonus > 0 ? r.streak + " in a row · +" + fmt(r.bonus) : "";
    var place = me.rank ? "You’re " + ordinal(me.rank) : "";
    if (place && q.n > 1) place += r.moved > 0 ? " · up " + r.moved : r.moved < 0 ? " · down " + (-r.moved) : " · same place";
    $("rs-place").textContent = place;
    $("rs-place").dataset.q = String(q.id);
    topList($("rs-top"), v.top);
    if (first) {
      var lineEl = $("rs-line");
      if (reduced()) lineEl.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 150 });
      else lineEl.animate([{ transform: "scale(.86)", opacity: 0 }, { transform: "scale(1.03)", opacity: 1, offset: 0.6 }, { transform: "none", opacity: 1 }],
        { duration: 460, easing: "cubic-bezier(.2,.8,.2,1)" });
      if (verdict === "right" && !S.buzzed[q.id]) { S.buzzed[q.id] = 1; buzz(20); }
      say(look[1] + (ln ? ". " + ln.replace("·", ",") : "") + (r.answer ? ". The answer: " + r.answer : "") + ". " + place + ".");
    }
  }
  function claimText(q) {
    var d = document.createElement("div");
    d.innerHTML = q.html || "";
    var c = d.querySelector(".claim");
    return c ? c.textContent : "";
  }

  // ------------------------------------------------------------ contests: "count mine", and the others vote
  var WHY = { used: "You’ve contested this one already.", already: "Someone with the same answer contested it. See the vote below.",
    busy: "Three votes are going already. Try again in a moment.", nobody: "Nobody else here can vote on this one.",
    limit: "Enough answers were contested on this one already.", closed: "" };
  function contestBox(v, r) {
    var c = r.contest, box = $("rs-contest"), btn = $("rs-cbtn"), note = $("rs-cnote");
    var mine = (v.contests || []).filter(function (x) { return x.mine; })[0];
    if (!c || (!c.can && !WHY[c.why]) || mine) { box.hidden = true; return; }
    box.hidden = false;
    btn.hidden = !c.can;
    btn.disabled = false;
    btn.textContent = "Contest my answer";
    note.textContent = c.can ? "If most of the others agree it should count, you get the points." : WHY[c.why];
  }
  $("rs-cbtn").addEventListener("click", function () {
    var v = S.view, b = $("rs-cbtn");
    if (!v || !v.q || b.disabled) return;
    b.disabled = true;
    b.textContent = "Sending…";
    buzz(10);
    post("/api/contest", { q: v.q.id }).then(function (r) {
      if (r.status === 200) { b.hidden = true; $("rs-cnote").textContent = "Sent. The others are voting…"; say("Contest sent. The others are voting."); }
      else { b.disabled = false; b.textContent = "Contest my answer"; $("rs-cnote").textContent = WHY[(r.body || {}).why] || "That didn’t send. Try again."; }
    }, function () { b.disabled = false; b.textContent = "Contest my answer"; });
  });
  function votes(v) {
    var list = v.contests || [], box = $("rs-votes");
    box.hidden = !list.length;
    box.innerHTML = "";
    var now = performance.now();
    S.votesAt = now;
    list.forEach(function (c) {
      var el = document.createElement("div");
      el.className = "vote s-" + c.state + (c.mine ? " mine" : "");
      el.dataset.ends = String(now + (c.left || 0));
      var who = c.mine ? (c.n > 1 ? "Your answer (and " + (c.n - 1) + " more)" : "Your answer") : c.avatar + " " + c.by + (c.n > 1 ? " and " + (c.n - 1) + " more say" : " says");
      el.innerHTML = '<p class="vq"><span class="vw"></span> <b class="vt"></b></p><p class="vs"></p><div class="vbtns" hidden>' +
        '<button type="button" class="secondary vno" data-v="0">Reject</button><button type="button" class="primary vyes" data-v="1">Approve</button></div>';
      el.querySelector(".vw").textContent = who + (c.mine ? ":" : " this should count:");
      el.querySelector(".vt").textContent = "“" + c.text + "”";
      var s;
      if (c.state === "approved") s = c.mine ? "Approved! +" + fmt(c.gain || 0) : "Approved";
      else if (c.state === "rejected") s = c.mine ? "Not approved this time" : "Not approved";
      else if (c.canVote) s = "Your vote · ";
      else if (c.voted === true || c.voted === false) s = "You voted " + (c.voted ? "approve" : "reject") + " · " + (c.yes + c.no) + " of " + c.of + " voted · ";
      else s = (c.yes + c.no) + " of " + c.of + " voted · ";
      el.querySelector(".vs").textContent = s;
      if (c.state === "open") { var t = document.createElement("span"); t.className = "vleft"; el.querySelector(".vs").appendChild(t); }
      el.querySelector(".vbtns").hidden = !c.canVote;
      el.querySelectorAll(".vbtns button").forEach(function (b) {
        b.addEventListener("click", function () {
          el.querySelectorAll(".vbtns button").forEach(function (x) { x.disabled = true; });
          buzz(10);
          post("/api/vote", { c: c.id, yes: b.dataset.v === "1" });
        });
      });
      box.appendChild(el);
    });
    voteClock();
  }
  function voteClock() {
    clearInterval(S.voteTimer);
    var tick = function () {
      var any = false, now = performance.now();
      document.querySelectorAll("#rs-votes .vleft").forEach(function (t) {
        var ends = parseFloat(t.closest(".vote").dataset.ends) || 0, s = Math.max(0, Math.ceil((ends - now) / 1000));
        t.textContent = s + " s left";
        if (s > 0) any = true;
      });
      if (!any) clearInterval(S.voteTimer);
    };
    tick();
    S.voteTimer = setInterval(tick, 500);
  }

  function finale(v) {
    var me = v.me || {}, rank = me.rank || 0, of = me.of || 0;
    var key = v.party + ":" + rank + ":" + me.score;
    show("s-final");
    if (key === S.finKey) return;
    var first = !S.finKey;
    S.finKey = key;
    $("fn-av").textContent = me.avatar || "";
    $("fn-title").textContent = rank && rank <= 3 ? "You came " + ordinal(rank) + "!" : "You finished " + ordinal(rank) + " of " + of;
    $("fn-score").textContent = fmt(me.score) + " points";
    topList($("fn-top"), v.top);
    $("s-final").classList.toggle("podium", rank > 0 && rank <= 3);
    if (first) {
      say($("fn-title").textContent + " " + $("fn-score").textContent + ". Thanks for playing.");
      if (rank > 0 && rank <= 3 && !reduced()) confetti();
    }
  }
  function confetti() {
    var c = document.createElement("canvas");
    c.className = "confetti";
    c.setAttribute("aria-hidden", "true");
    document.body.appendChild(c);
    var dpr = Math.min(2, window.devicePixelRatio || 1), W = innerWidth, H = innerHeight;
    c.width = W * dpr; c.height = H * dpr;
    var x = c.getContext("2d");
    x.scale(dpr, dpr);
    var cs = getComputedStyle(document.documentElement);
    var cols = ["--accent", "--good", "--hard", "--again", "--easy"].map(function (k) { return cs.getPropertyValue(k).trim() || "#0a84ff"; });
    var bits = [];
    for (var i = 0; i < 60; i++) bits.push({ x: W * Math.random(), y: -10 - Math.random() * 50, vx: (Math.random() - 0.5) * 200, vy: 90 + Math.random() * 200,
      r: Math.random() * 3, vr: (Math.random() - 0.5) * 9, w: 5 + Math.random() * 4, h: 7 + Math.random() * 6, c: cols[i % cols.length] });
    var t0 = 0, last = 0;
    (function step(now) {
      if (!t0) t0 = last = now;
      var dt = Math.min(0.05, (now - last) / 1000), age = (now - t0) / 1000;
      last = now;
      x.clearRect(0, 0, W, H);
      bits.forEach(function (b) {
        b.vy += 420 * dt; b.x += b.vx * dt; b.y += b.vy * dt; b.r += b.vr * dt;
        x.save(); x.translate(b.x, b.y); x.rotate(b.r); x.globalAlpha = Math.max(0, Math.min(1, (2.2 - age) / 0.5));
        x.fillStyle = b.c; x.fillRect(-b.w / 2, -b.h / 2, b.w, b.h * Math.abs(Math.cos(b.r * 1.7)) + 1); x.restore();
      });
      if (age < 2.2) requestAnimationFrame(step); else c.remove();
    })(performance.now());
  }

  // ------------------------------------------------------------ the on-screen keyboard
  // The same approach as the Phone remote (web/phone/phone.js): the page keeps its layout and only the visible area
  // (visualViewport) gets shorter when the keyboard comes up. The play screen sizes itself to that area (--vv-h,
  // --vv-top), so the answer field sits right on the keyboard with the question above it, and html.kb tightens the
  // header and the question; the join form scrolls its field into view. Nothing reflows behind the keyboard.
  var KB = { up: false, appH: 0 };
  function isField(el) {
    return !!el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName)) &&
      !/^(checkbox|radio|button|submit|reset|range|color|file)$/.test(el.type || "");
  }
  function viewport() {
    var vv = window.visualViewport, de = document.documentElement;
    var lh = de.clientHeight || innerHeight, h = lh, top = 0;
    if (vv && !(vv.scale > 1.01)) { h = vv.height; top = Math.max(0, vv.offsetTop); }   // (pinched in: not a keyboard)
    var kb = Math.max(0, Math.round(lh - h - top));
    var up = isField(document.activeElement) && (kb > 80 || (KB.appH > 0 && KB.appH - (h + top) > 120));
    if (!up || !KB.appH) {
      var w = de.clientWidth || innerWidth;
      KB.appH = Math.round(lh);
      de.classList.toggle("sz-land", w > lh && lh <= 560);
      de.classList.toggle("sz-short", w <= lh && lh <= 620);
    }
    de.style.setProperty("--vv-h", Math.round(up ? h : Math.max(h, 1)) + "px");
    de.style.setProperty("--vv-top", Math.round(top) + "px");
    if (up !== KB.up) { KB.up = up; de.classList.toggle("kb", up); }
    if (up) keepInView(document.activeElement);
  }
  // the focused field stays in sight; on the play screen the question scrolls so its blank shows too
  function keepInView(el) {
    if (document.body.dataset.screen === "s-play") {
      var st = $("ph-stage"), blank = st.querySelector(".blank");
      if (blank) {
        var r = blank.getBoundingClientRect(), sr = st.getBoundingClientRect();
        if (r.bottom > sr.bottom - 8 || r.top < sr.top + 8) st.scrollTop += r.top - sr.top - Math.max(8, (sr.height - r.height) / 2);
      }
      return;
    }
    var vv = window.visualViewport, top = vv ? Math.max(0, vv.offsetTop) : 0, bottom = top + (vv ? vv.height : innerHeight);
    var b = el.getBoundingClientRect(), pad = 16;
    if (b.bottom > bottom - pad || b.top < top + pad) {
      var by = b.top + (window.scrollY || 0) - top - Math.max(pad, ((bottom - top) - b.height) / 2);
      window.scrollTo({ top: Math.max(0, by), behavior: reduced() ? "auto" : "smooth" });
    }
  }
  (function () {
    var vv = window.visualViewport;
    if (vv) { vv.addEventListener("resize", viewport); vv.addEventListener("scroll", viewport); }
    window.addEventListener("resize", viewport);
    document.addEventListener("focusin", function (e) {
      if (!isField(e.target)) return;
      viewport();
      setTimeout(viewport, 350);   // (the keyboard is still on its way up: once more when it's there)
    });
    document.addEventListener("focusout", function () {
      setTimeout(function () {
        viewport();
        // iOS can leave the page scrolled after the keyboard goes: put the play screen back where it belongs
        if (!KB.up && document.body.dataset.screen === "s-play" && (window.scrollY || document.documentElement.scrollTop)) window.scrollTo(0, 0);
      }, 60);
    });
    viewport();
  })();

  // ------------------------------------------------------------ start
  function boot() {
    var m = /(?:^|[#&])j=([A-Za-z0-9_-]{16,64})/.exec(location.hash || "");
    if (m) {
      S.key = m[1];
      skeep(KEY, S.key);
      try { history.replaceState(null, "", location.pathname + location.search); } catch (e) { /* ignore */ }   // the key leaves the address bar at once
    } else S.key = sload(KEY);
    connect();
  }
  window.lumenPartyPage = { state: function () { return { screen: document.body.dataset.screen, mode: document.body.dataset.mode || "", qid: S.qid, seq: S.seq }; } };
  boot();
})();
