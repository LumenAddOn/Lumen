/* Party mode's host screen (party_host.py). lumenParty.set(view) draws it; buttons send
   lumen:partyhost:<verb>[:<arg>] to the window's own bridge. The view has the answers, so it never leaves
   Anki: phones get their own small view from the server (party_engine.Game.view_for).

   Screens: pre (firewall note or a problem), lobby (QR, players, setup), ready (3-2-1), play (the question,
   then the reveal and the leaderboard in place), final (podium). Motion: critically damped springs by
   default, a little bounce only where things land (podium), FLIP for reordering, transform and opacity
   only, everything interruptible; under reduced motion short cross-fades instead. */
(function () {
  "use strict";
  var send = function (verb, arg) { if (typeof pycmd === "function") pycmd("lumen:partyhost:" + verb + (arg !== undefined ? ":" + arg : "")); };
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
  var mm = function (q) { return !!(window.matchMedia && matchMedia(q).matches); };
  var reduce = function () { return mm("(prefers-reduced-motion: reduce)"); };
  var ms = function (x) { return window.lumenMs ? lumenMs(x) : x; };
  var $ = function (id) { return document.getElementById(id); };

  var v = null, root = null, scr = null, screen = "", sheet = null, lastPhaseKey = "";
  var clock = { qid: 0, phase: "", openAt: 0, closeAt: 0, limit: 0, warned: false, timer: 0 };
  var board = { order: [], scores: {}, qid: 0, shown: false, timer: 0 };   // the leaderboard as last drawn
  var tree = null, treeOpen = {}, treeQuery = "";
  var countedLocal = {};

  // ------------------------------------------------------------ strings (spec section 10)
  var BADGE_ICON = {
    type: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="2.5" y="6" width="19" height="12" rx="2.5"/><path d="M6 10h.01M9.5 10h.01M13 10h.01M16.5 10h.01M7.5 14h9"/></svg>',
    words: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="2.5" y="6" width="19" height="12" rx="2.5"/><path d="M6 10h.01M9.5 10h.01M13 10h.01M16.5 10h.01M7.5 14h9"/></svg>',
    pick: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3.5" y="3.5" width="7" height="7" rx="1.6"/><rect x="13.5" y="3.5" width="7" height="7" rx="1.6"/><rect x="3.5" y="13.5" width="7" height="7" rx="1.6"/><rect x="13.5" y="13.5" width="7" height="7" rx="1.6"/></svg>',
    tf: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m3.5 12.5 3 3 6-7"/><path d="m14 9 6 6M20 9l-6 6"/></svg>',
    clozle: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="8" width="5" height="8" rx="1.2"/><rect x="9.5" y="8" width="5" height="8" rx="1.2"/><rect x="16" y="8" width="5" height="8" rx="1.2"/></svg>',
    match: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="7" height="6" rx="1.5"/><rect x="14" y="14" width="7" height="6" rx="1.5"/><path d="M10 7h2.5a2 2 0 0 1 2 2v5"/></svg>',
    arcade: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="2.5" y="7" width="19" height="11" rx="5"/><path d="M7.5 10.5v4M5.5 12.5h4"/><path d="M15.5 11.5h.01M17.5 13.5h.01"/></svg>',
    arena: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 17h6a3 3 0 0 0 0-6H8a3 3 0 0 1 0-6h9"/><circle cx="18.5" cy="5" r="1.6"/></svg>'
  };
  var SHAPES = [
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4 21 19.5H3z"/></svg>',
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.8 21.2 12 12 21.2 2.8 12z"/></svg>',
    '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8.6"/></svg>',
    '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="4" width="16" height="16" rx="2"/></svg>'];
  var LETTERS = ["A", "B", "C", "D"];
  var MODE_ORDER = ["quiz", "clozle", "match", "arcade", "arena"];
  var MODE_SHORT = { quiz: "Quiz", clozle: "Clozle", match: "Match", arcade: "Arcade", arena: "Arena" };
  var CROSS = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 7l10 10M17 7 7 17"/></svg>';
  var SHAPE_NAMES = ["triangle", "diamond", "circle", "square"];
  var CHECK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>';
  var FLAME = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.5c.6 3.2 4.8 5.6 4.8 10.4a4.8 4.8 0 0 1-9.6 0c0-2.2 1-3.6 2.2-4.8.2 1.6 1 2.6 2 2.9-.6-3 .1-5.9.6-8.5z"/></svg>';
  var PEOPLE = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="9" cy="8" r="3.2"/><path d="M3 19.5c.6-3.4 3-5.4 6-5.4s5.4 2 6 5.4"/><circle cx="16.8" cy="9" r="2.6"/><path d="M16.5 14.2c2.4.2 4 1.9 4.5 4.8"/></svg>';
  var CHEVRON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m9 6 6 6-6 6"/></svg>';
  var FULL_ON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/></svg>';
  var FULL_OFF = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5"/></svg>';

  function ordinal(n) {
    var t = n % 100;
    if (t >= 10 && t <= 20) return n + "th";
    return n + ({ 1: "st", 2: "nd", 3: "rd" }[n % 10] || "th");
  }
  function fmt(n) { return Math.round(n || 0).toLocaleString("en-US"); }
  function plural(n, one, many) { return n + " " + (n === 1 ? one : many); }

  // ------------------------------------------------------------ the question's HTML: an allowlist pass again
  // (the server cleaned it already; names and every other string go in as text)
  var TAGS = { B: 1, STRONG: 1, I: 1, EM: 1, U: 1, S: 1, SUB: 1, SUP: 1, BR: 1, P: 1, DIV: 1, SPAN: 1, UL: 1, OL: 1, LI: 1,
    TABLE: 1, THEAD: 1, TBODY: 1, TFOOT: 1, TR: 1, TD: 1, TH: 1, HR: 1, BLOCKQUOTE: 1, PRE: 1, CODE: 1, H1: 1, H2: 1, H3: 1,
    H4: 1, SMALL: 1, MARK: 1, RUBY: 1, RT: 1, RP: 1, IMG: 1 };
  var CLASSES = { cloze: 1, "cloze-inactive": 1, blank: 1, ctx: 1, ans: 1, claim: 1, claimline: 1, prompt: 1 };
  function scrub(node) {
    Array.prototype.slice.call(node.childNodes).forEach(function (k) {
      if (k.nodeType === 3) return;
      if (k.nodeType !== 1 || !TAGS[k.nodeName]) { node.removeChild(k); return; }
      Array.prototype.slice.call(k.attributes).forEach(function (a) {
        var n = a.name.toLowerCase(), keep = false;
        if (n === "class") {
          var cls = a.value.split(/\s+/).filter(function (c) { return CLASSES[c]; });
          if (cls.length) { k.setAttribute("class", cls.join(" ")); keep = true; }
        } else if ((n === "colspan" || n === "rowspan") && /^[0-9]{1,2}$/.test(a.value)) keep = true;
        else if (n === "data-i" && k.nodeName === "IMG" && /^[0-9]{1,2}$/.test(a.value)) keep = true;
        else if (n === "data-w" && k.nodeName === "SPAN" && /^(4|8|12|16)$/.test(a.value)) keep = true;
        else if (n === "alt" && k.nodeName === "IMG") keep = true;
        if (!keep) k.removeAttribute(a.name);
      });
      scrub(k);
    });
  }
  // fills el with the question's HTML; its pictures go to the side column (wide) or under the text (narrow)
  function setHTML(el, pics, html, media) {
    el.textContent = "";
    if (pics) pics.textContent = "";
    if (!html) return 0;
    var doc = new DOMParser().parseFromString("<!doctype html><body>" + html, "text/html");
    scrub(doc.body);
    while (doc.body.firstChild) el.appendChild(document.adoptNode(doc.body.firstChild));
    var n = 0;
    Array.prototype.slice.call(el.querySelectorAll("img")).forEach(function (img) {
      var i = parseInt(img.getAttribute("data-i"), 10), name = media && media[i];
      img.parentNode.removeChild(img);
      if (!name || !pics || n >= 4) return;
      var box = document.createElement("figure");
      box.className = "pic";
      var im = document.createElement("img");
      im.alt = img.getAttribute("alt") || "";
      im.decoding = "async";
      im.onload = function () { box.classList.add("done"); };
      im.onerror = function () { box.remove(); };
      im.src = encodeURIComponent(name);   // (Anki's own media server, from the collection's media folder)
      box.appendChild(im);
      pics.appendChild(box);
      n++;
    });
    return n;
  }
  function plainLen(html) { return String(html || "").replace(/<[^>]*>/g, "").replace(/&[a-z#0-9]+;/gi, " ").length; }

  // ------------------------------------------------------------ springs (Apple's two numbers: damping, response)
  function springs(from, to, v0, damping, response, onFrame, onDone) {
    var k = Math.pow(2 * Math.PI / response, 2), c = 4 * Math.PI * damping / response;
    var x = from.slice(), vel = (v0 || []).slice(), n = x.length, last = 0, live = true;
    for (var i = 0; i < n; i++) vel[i] = vel[i] || 0;
    function step(now) {
      if (!live) return;
      var dt = last ? Math.min(0.064, (now - last) / 1000) : 1 / 60;
      last = now;
      var done = true;
      for (var j = 0; j < n; j++) {
        for (var s = 0; s < 8; s++) {
          var a = -k * (x[j] - to[j]) - c * vel[j];
          vel[j] += a * dt / 8; x[j] += vel[j] * dt / 8;
        }
        if (Math.abs(x[j] - to[j]) > 0.002 * Math.max(1, Math.abs(from[j] - to[j])) + 0.05 || Math.abs(vel[j]) > 0.4) done = false;
      }
      if (done) { live = false; onFrame(to.slice()); if (onDone) onDone(); return; }
      onFrame(x);
      requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
    return { stop: function () { live = false; }, velocity: function () { return vel.slice(); } };
  }

  // FLIP: where everything is now (in flight or not), change the DOM, then spring each one from there to its
  // new place. A second change mid-flight starts from where the rows are on screen, with their speed.
  function flip(box, sel, change, o) {
    o = o || {};
    var before = {};
    box.querySelectorAll(sel).forEach(function (el) { before[el.dataset.k] = el.getBoundingClientRect(); });
    change();
    var els = box.querySelectorAll(sel), i = 0;
    els.forEach(function (el) {
      var b = before[el.dataset.k], vel = null;
      if (el._sp) { vel = el._sp.velocity(); el._sp.stop(); el._sp = null; }
      el.style.transform = "";
      var a = el.getBoundingClientRect();
      if (!b) { if (o.enter) o.enter(el); return; }
      var dx = b.left - a.left, dy = b.top - a.top;
      if (Math.abs(dx) < 0.5 && Math.abs(dy) < 0.5) return;
      if (reduce()) {
        el.animate([{ opacity: 0.35 }, { opacity: 1 }], { duration: 150, easing: "ease-out" });
        return;
      }
      el.style.transform = "translate(" + dx + "px," + dy + "px)";
      // in flight, a row is solid and lifted: climbers pass in front of the rows they overtake
      el.classList.remove("up", "down");
      el.classList.add("flying", dy > 0 ? "up" : "down");
      var go = function () {
        el._sp = springs([dx, dy], [0, 0], vel, 1, o.response || 0.45, function (p) {
          el.style.transform = (Math.abs(p[0]) < 0.05 && Math.abs(p[1]) < 0.05) ? "" : "translate(" + p[0] + "px," + p[1] + "px)";
        }, function () { el._sp = null; el.style.transform = ""; el.classList.remove("flying", "up", "down"); });
      };
      var d = (o.stagger || 0) * i++;
      if (d) setTimeout(go, d); else go();
    });
  }
  function popIn(el, from, damping, response) {
    if (reduce()) { el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 150 }); return; }
    el.style.opacity = "0";
    springs([from, 0], [1, 1], null, damping || 1, response || 0.3, function (p) {
      el.style.transform = p[0] >= 0.9995 ? "" : "scale(" + p[0] + ")";
      el.style.opacity = String(Math.min(1, Math.max(0, p[1])));
    }, function () { el.style.transform = ""; el.style.opacity = ""; });
  }
  function fadeOut(el, then) {
    el.style.pointerEvents = "none";
    var a = el.animate([{ opacity: 1, transform: "scale(1)" }, { opacity: 0, transform: reduce() ? "scale(1)" : "scale(.92)" }],
      { duration: reduce() ? 150 : ms(180), easing: "ease-in", fill: "forwards" });
    a.onfinish = function () { if (then) then(); };
  }
  // a number that counts up (the game-show moment; not under reduced motion)
  function countTo(el, to) {
    var from = parseInt((el.dataset.n || "0"), 10) || 0;
    el.dataset.n = String(to);
    if (el._cnt) cancelAnimationFrame(el._cnt);
    if (reduce() || from === to) { el.textContent = fmt(to); return; }
    var t0 = 0, dur = ms(500);
    var step = function (now) {
      if (!t0) t0 = now;
      var u = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - u, 3);
      el.textContent = fmt(from + (to - from) * e);
      if (u < 1) el._cnt = requestAnimationFrame(step); else el._cnt = 0;
    };
    el._cnt = requestAnimationFrame(step);
  }

  // ------------------------------------------------------------ screens
  function screenOf(view) {
    var g = view && view.game;
    if (!view || !view.on || !g) return "pre";
    if (g.phase === "lobby" || g.phase === "preparing") return "lobby";
    if (g.phase === "ready") return "ready";
    if (g.phase === "open" || g.phase === "closed" || g.phase === "reveal") return "play";
    if (g.phase === "final") return "final";
    return "pre";
  }
  // a new screen materializes over the old one (scale and opacity together), the old one fades
  function go(name, build) {
    var old = scr;
    scr = document.createElement("section");
    scr.className = "ph-screen ph-" + name;
    build(scr);
    root.insertBefore(scr, $("ph-layer"));
    screen = name;
    if (old) {
      old.setAttribute("aria-hidden", "true");
      old.style.pointerEvents = "none";
      var out = old.animate([{ opacity: 1 }, { opacity: 0, transform: reduce() ? "none" : "scale(1.01)" }],
        { duration: reduce() ? 150 : ms(200), easing: "ease-in", fill: "forwards" });
      out.onfinish = function () { old.remove(); };
      setTimeout(function () { if (old.isConnected) old.remove(); }, 900);
      if (reduce()) scr.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 150 });
      else scr.animate([{ opacity: 0, transform: "scale(.985)", filter: "blur(4px)" }, { opacity: 1, transform: "none", filter: "blur(0)" }],
        { duration: ms(340), easing: "cubic-bezier(.2,.8,.2,1)" });
    }
    var f = scr.querySelector("[data-autofocus]");
    if (f) setTimeout(function () { try { f.focus({ preventScroll: true }); } catch (e) { /* ignore */ } }, 30);
  }

  function say(text) {
    var el = $("ph-say");
    if (!el) return;
    el.textContent = "";
    setTimeout(function () { el.textContent = text; }, 40);
  }

  function fullBtn() {
    var on = v && v.fullscreen;
    return '<button class="b quiet icon" data-do="full" title="' + (on ? "Exit full screen" : "Full screen") + ' (F)">' + (on ? FULL_OFF : FULL_ON) +
      "<span>" + (on ? "Exit full screen" : "Full screen") + "</span></button>";
  }

  // ------------------------------------------------------------ pre: the firewall note, or what went wrong
  function buildPre(el) {
    var body;
    if (v && v.error) {
      body = '<p class="lead err" role="alert">' + esc(v.error) + "</p>" +
        '<div class="acts"><button class="b quiet" data-do="cancel">Close</button><button class="b primary" data-do="start" data-autofocus>Try again</button></div>';
    } else if (v && !v.on && !v.firewall_told) {
      body = '<p class="lead">Play a quiz from your cards, a word or matching race, or an arcade game with friends. They join from their phone’s browser on the same Wi-Fi: no app, no account, and nobody’s cards change.</p>' +
        '<div class="note"><p>' + esc(v.firewall) + "</p></div>" +
        '<div class="acts"><button class="b quiet" data-do="cancel">Cancel</button><button class="b primary" data-do="start" data-autofocus>Start</button></div>';
    } else {
      body = '<p class="lead"><span class="spin" aria-hidden="true"></span>Starting the party…</p>';
    }
    el.innerHTML = '<div class="pre-card glass-thick"><div class="pre-icon" aria-hidden="true">' + PEOPLE + "</div><h1>Party mode</h1>" + body +
      '<p class="credit">Ideas from classroom quiz games and phone party games. <a href="#" data-do="credits">Credits</a></p></div>';
  }

  // ------------------------------------------------------------ lobby: joining on the left, players and setup on the right
  function buildLobby(el) {
    el.innerHTML =
      '<div class="lob">' +
      '<section class="join glass-thick" aria-labelledby="join-h">' +
      '<h1 id="join-h">Party mode</h1><p class="cap">Join on your phone. Same Wi-Fi as this computer.</p>' +
      '<div class="qr" id="qr" role="img" aria-label="QR code to join the party"></div>' +
      '<p class="or">Or open <b id="hostaddr" class="sel"></b> and type</p>' +
      '<div class="code sel" id="code" role="text"></div>' +
      '<div id="net" class="net"></div>' +
      '<p class="priv" id="priv"></p>' +
      "</section>" +
      '<div class="side">' +
      '<section class="card players" aria-labelledby="pl-h">' +
      '<header><h2 id="pl-h">Players</h2><span class="count" id="pcount" aria-label="0 players">0</span></header>' +
      '<div id="pending" class="pending"></div>' +
      '<div id="chips" class="chips" role="list"></div>' +
      '<p id="pempty" class="empty"><span class="pulse" aria-hidden="true"></span>Waiting for players…</p>' +
      '<p id="pfull" class="fullnote" hidden></p>' +
      "</section>" +
      '<section class="card setup" aria-label="Setup">' +
      '<div class="row col gamerow"><div class="rowline"><span class="k" id="mode-k">Game</span><div class="seg" id="mode" role="radiogroup" aria-labelledby="mode-k">' +
      MODE_ORDER.map(function (m) { return '<button role="radio" data-opt="mode" data-val="' + m + '">' + MODE_SHORT[m] + "</button>"; }).join("") +
      '<span class="thumb" aria-hidden="true"></span></div></div><small id="modecap" class="sub"></small></div>' +
      '<div class="row" id="arow"><span class="k" id="agame-k">Arcade game</span><div class="seg" id="agame" role="radiogroup" aria-labelledby="agame-k">' +
      [["snake", "Snake"], ["glide", "Glide"], ["breakout", "Breakout"], ["mix", "Mix"]].map(function (g) { return '<button role="radio" data-opt="game" data-val="' + g[0] + '">' + g[1] + "</button>"; }).join("") +
      '<span class="thumb" aria-hidden="true"></span></div></div>' +
      '<button class="rowbtn" id="deckbtn" aria-haspopup="dialog"><span class="k">Cards from</span><span class="val" id="deckname"></span>' + CHEVRON + "</button>" +
      '<div class="row"><span class="k" id="rounds-k">Rounds</span><div class="seg" id="rounds" role="radiogroup" aria-labelledby="rounds-k"><span class="thumb" aria-hidden="true"></span></div></div>' +
      '<div class="row col"><div class="rowline"><span class="k" id="pace-k">Pace</span><div class="seg" id="pace" role="radiogroup" aria-labelledby="pace-k">' +
      [["quick", "Quick"], ["normal", "Normal"], ["relaxed", "Relaxed"]].map(function (p) { return '<button role="radio" data-opt="pace" data-val="' + p[0] + '">' + p[1] + "</button>"; }).join("") +
      '<span class="thumb" aria-hidden="true"></span></div></div><small id="pacecap" class="sub"></small></div>' +
      '<label class="switch" id="inewrow"><span class="k">Include cards I haven’t studied yet</span><input type="checkbox" role="switch" id="inew"></label>' +
      '<label class="switch"><span class="k">Ask before letting people in</span><input type="checkbox" role="switch" id="appr"></label>' +
      '<div class="startwrap"><button class="b primary big" id="startbtn" data-do="begin">Start the game</button><p class="why" id="why" aria-live="polite"></p></div>' +
      "</section>" +
      '<footer class="foot"><span class="tip">Playing too? Join from your own phone.</span><span class="fbtns">' + '<span id="fullslot"></span>' +
      '<button class="b quiet danger" data-do="close">End party</button></span></footer>' +
      "</div></div>";
    el.querySelector("#inew").addEventListener("change", function (e) { send("opt", "include_new=" + (e.target.checked ? "1" : "0")); });
    el.querySelector("#appr").addEventListener("change", function (e) { send("opt", "approve=" + (e.target.checked ? "1" : "0")); });
    el.querySelector("#deckbtn").addEventListener("click", function (e) { openDecks(e.currentTarget); });
    el.querySelectorAll(".seg").forEach(segKeys);
  }

  function segKeys(seg) {
    seg.addEventListener("keydown", function (e) {
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      var bs = Array.prototype.slice.call(seg.querySelectorAll("button"));
      var i = bs.indexOf(document.activeElement);
      if (i < 0) return;
      e.preventDefault();
      var j = Math.max(0, Math.min(bs.length - 1, i + (e.key === "ArrowRight" ? 1 : -1)));
      bs[j].focus();
      bs[j].click();
    });
  }
  function setSeg(seg, val) {
    var thumb = seg.querySelector(".thumb"), on = null;
    seg.querySelectorAll("button").forEach(function (b) {
      var sel = b.dataset.val === String(val);
      b.setAttribute("aria-checked", sel ? "true" : "false");
      b.tabIndex = sel ? 0 : -1;
      b.classList.toggle("on", sel);
      if (sel) on = b;
    });
    if (on && thumb) {
      var first = !thumb.dataset.set;
      if (first) thumb.style.transition = "none";
      thumb.style.width = on.offsetWidth + "px";
      thumb.style.transform = "translateX(" + on.offsetLeft + "px)";
      if (first) { thumb.dataset.set = "1"; void thumb.offsetWidth; thumb.style.transition = ""; }
    }
  }

  function updateLobby() {
    var g = v.game, s = v.settings;
    var qr = $("qr");
    if (qr && qr.dataset.k !== v.qr) {
      qr.dataset.k = v.qr;
      qr.innerHTML = v.qr || '<span class="qrwait">Making a new code…</span>';
      var svg = qr.querySelector("svg");
      if (svg) { svg.setAttribute("aria-hidden", "true"); svg.removeAttribute("role"); }
    }
    $("hostaddr").textContent = v.host;
    var code = $("code");
    code.textContent = v.code || "…";
    code.setAttribute("aria-label", v.codeLabel || "Room code");
    $("priv").textContent = v.privacy || "";
    var net = $("net");
    var netKey = JSON.stringify(v.cands || []);
    if (net.dataset.k !== netKey) {
      net.dataset.k = netKey;
      net.innerHTML = (v.cands && v.cands.length > 1) ? '<span class="k">Wrong network?</span>' + v.cands.map(function (c) {
        return '<button class="b chip' + (c.on ? " on" : "") + '" data-do="net" data-arg="' + esc(c.ip) + '"' + (c.on ? ' aria-current="true"' : "") + ">" + esc(c.label) + "</button>";
      }).join("") : "";
    }
    // players
    var n = g.count;
    $("pcount").textContent = String(n);
    $("pcount").setAttribute("aria-label", plural(n, "player", "players"));
    $("pempty").hidden = n > 0 || (g.pending || []).length > 0;
    var pf = $("pfull");
    pf.hidden = !g.full;
    pf.textContent = "The room is full (" + v.maxPlayers + " players).";
    drawPending(g.pending || []);
    drawChips(g.players || []);
    // setup
    var mode = s.mode || "quiz", md = (v.modes || {})[mode] || { cap: 30, rounds: [10, 20, 30], about: "", why: "" };
    setSeg($("mode"), mode);
    $("modecap").textContent = md.about + " " + md.why;
    var arcade = mode === "arcade" || mode === "arena", cards = !arcade;
    $("arow").hidden = mode !== "arcade";
    setSeg($("agame"), s.arcade_game || "mix");
    $("deckbtn").hidden = !cards;
    $("inewrow").hidden = !cards;
    $("deckname").textContent = s.deckName || "Pick a deck";
    $("deckbtn").setAttribute("aria-label", "Cards from " + (s.deckName || "no deck yet") + ". Change");
    var rs = $("rounds"), want = md.rounds.join(",");
    if (rs.dataset.vals !== want) {
      rs.dataset.vals = want;
      rs.querySelectorAll("button").forEach(function (b) { b.remove(); });
      md.rounds.forEach(function (n) {
        var b = document.createElement("button");
        b.setAttribute("role", "radio"); b.dataset.opt = "rounds"; b.dataset.val = String(n); b.textContent = String(n);
        rs.insertBefore(b, rs.querySelector(".thumb"));
      });
      delete rs.querySelector(".thumb").dataset.set;
    }
    setSeg(rs, mode === "clozle" || mode === "match" ? s.race_rounds : arcade ? s.arcade_rounds : s.rounds);
    $("rounds-k").textContent = { clozle: "Words", match: "Boards" }[mode] || "Rounds";
    setSeg($("pace"), s.pace);
    var t = (v.times || {})[s.pace] || {};
    $("pacecap").textContent = { quiz: "Pick one: " + t.pick + " s. True or false: " + t.tf + " s. Typed: " + t.type + " to " + t.words + " s.",
      clozle: t.clozle + " s a word.", match: t.match + " s a board.", arcade: t.arcade + " s a round.", arena: t.arena + " s a round." }[mode] || "";
    $("inew").checked = !!s.include_new;
    $("appr").checked = !!s.approve;
    var busy = v.prep === "busy" || g.phase === "preparing";
    var why = n === 0 ? "Waiting for players" : (n > md.cap ? md.name + " is for up to " + md.cap + " players (" + n + " here)." :
      (cards && (!s.deck || !s.deckName) ? "Pick a deck" : ""));
    var sb = $("startbtn");
    sb.disabled = !!why || busy;
    sb.innerHTML = busy ? '<span class="spin light" aria-hidden="true"></span>' + (cards ? "Shuffling cards…" : "Getting ready…") : "Start the game";
    sb.setAttribute("aria-busy", busy ? "true" : "false");
    $("why").textContent = busy ? "" : why;
    $("fullslot").innerHTML = fullBtn();
    thinSheet();
  }

  function drawPending(list) {
    var box = $("pending");
    var key = JSON.stringify(list.map(function (p) { return p.pid + p.name; }));
    if (box.dataset.k === key) return;
    box.dataset.k = key;
    box.innerHTML = list.map(function (p) {
      return '<div class="ask" data-k="' + esc(p.pid) + '"><span class="av" aria-hidden="true">' + esc(p.avatar) + '</span><span class="t"><b>' + esc(p.name) +
        "</b> wants to join</span>" + '<button class="b small primary" data-do="approve" data-arg="' + esc(p.pid) + '">Let in</button>' +
        '<button class="b small quiet" data-do="deny" data-arg="' + esc(p.pid) + '">No</button></div>';
    }).join("");
  }

  function chipEl(p) {
    var el = document.createElement("div");
    el.className = "chip-p";
    el.setAttribute("role", "listitem");
    el.dataset.k = p.pid;
    el.innerHTML = '<span class="av" aria-hidden="true"></span><span class="nm"><b></b><small>away</small></span>' +
      '<button class="x" data-do="remove" aria-label=""><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 7l10 10M17 7 7 17"/></svg></button>';
    return el;
  }
  function fillChip(el, p) {
    el.querySelector(".av").textContent = p.avatar;
    el.querySelector("b").textContent = p.name;
    el.classList.toggle("away", !!p.away);
    var x = el.querySelector(".x");
    x.dataset.arg = p.pid;
    x.setAttribute("aria-label", "Remove " + p.name);
    x.title = "Remove " + p.name;
  }
  function drawChips(list) {
    var box = $("chips");
    var key = list.map(function (p) { return p.pid + (p.away ? "a" : ""); }).join(",");
    if (box.dataset.k === key) { list.forEach(function (p) { var el = box.querySelector('[data-k="' + p.pid + '"]'); if (el) fillChip(el, p); }); return; }
    box.dataset.k = key;
    var want = {}, gone = [];
    list.forEach(function (p) { want[p.pid] = p; });
    box.querySelectorAll(".chip-p").forEach(function (el) { if (!want[el.dataset.k] && !el.classList.contains("leaving")) gone.push(el); });
    flip(box, ".chip-p:not(.leaving)", function () {
      gone.forEach(function (el) {   // out of the flow at once (so the rest move), fading where it was
        var r = el.getBoundingClientRect(), b = box.getBoundingClientRect();
        el.classList.add("leaving");
        el.style.position = "absolute"; el.style.left = (r.left - b.left) + "px"; el.style.top = (r.top - b.top) + "px"; el.style.width = r.width + "px";
        fadeOut(el, function () { el.remove(); });
      });
      list.forEach(function (p) {
        var el = box.querySelector('.chip-p[data-k="' + p.pid + '"]:not(.leaving)');
        if (!el) { el = chipEl(p); el.classList.add("new"); }
        fillChip(el, p);
        box.appendChild(el);
      });
    }, { response: 0.35, enter: function (el) { if (el.classList.contains("new")) { el.classList.remove("new"); popIn(el, 0.92, 1, 0.3); } } });
  }

  // ------------------------------------------------------------ sheets: thin deck, the deck picker, End the party?
  function openSheet(html, o) {
    closeSheet(true);
    var layer = $("ph-layer");
    sheet = document.createElement("div");
    sheet.className = "sheet-wrap" + (o.anchor ? " anchored" : " modal");
    sheet.innerHTML = (o.anchor ? '<div class="scrim clear"></div>' : '<div class="scrim"></div>') +
      '<div class="sheet glass-thick" role="dialog" aria-modal="true" aria-label="' + esc(o.label) + '">' + html + "</div>";
    layer.appendChild(sheet);
    var box = sheet.querySelector(".sheet");
    sheet.dataset.kind = o.kind;
    sheet._back = document.activeElement;
    if (o.anchor) {   // it grows from the button that opened it
      var r = o.anchor.getBoundingClientRect(), W = innerWidth, H = innerHeight;
      var w = Math.min(420, W - 32), top = Math.min(r.bottom + 8, H - 180), left = Math.max(16, Math.min(r.right - w, W - w - 16));
      if (top + 420 > H - 16) top = Math.max(16, r.top - Math.min(460, H - 32) - 8);
      box.style.width = w + "px"; box.style.left = left + "px"; box.style.top = top + "px";
      box.style.maxHeight = Math.min(460, H - top - 16) + "px";
      box.style.transformOrigin = (r.left + r.width / 2 - left) + "px " + (top > r.top ? "0px" : "100%");
    }
    sheet.querySelector(".scrim").addEventListener("click", function () { if (o.dismiss) o.dismiss(); });
    if (reduce()) box.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 150 });
    else {
      sheet.querySelector(".scrim").animate([{ opacity: 0 }, { opacity: 1 }], { duration: ms(220), easing: "ease-out" });
      box.animate([{ opacity: 0, transform: "scale(.94)", filter: "blur(6px)" }, { opacity: 1, transform: "none", filter: "blur(0)" }],
        { duration: ms(300), easing: "cubic-bezier(.2,.8,.2,1)" });
    }
    var f = box.querySelector("[data-autofocus]") || box.querySelector("button, input");
    if (f) setTimeout(function () { f.focus({ preventScroll: true }); }, 20);
    return box;
  }
  function closeSheet(now) {
    if (!sheet) return;
    var s = sheet;
    sheet = null;
    var back = s._back;
    if (now || reduce()) s.remove();
    else {
      s.style.pointerEvents = "none";
      var box = s.querySelector(".sheet");
      s.querySelector(".scrim").animate([{ opacity: 1 }, { opacity: 0 }], { duration: ms(180), fill: "forwards" });
      box.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: "scale(.96)" }], { duration: ms(180), easing: "ease-in", fill: "forwards" }).onfinish = function () { s.remove(); };
    }
    if (back && back.isConnected && back.focus) try { back.focus({ preventScroll: true }); } catch (e) { /* ignore */ }
  }
  function trapTab(e) {
    if (!sheet || e.key !== "Tab") return;
    var f = Array.prototype.slice.call(sheet.querySelectorAll("button:not([disabled]), input, [tabindex='0']")).filter(function (x) { return x.offsetParent !== null; });
    if (!f.length) return;
    var i = f.indexOf(document.activeElement);
    if (e.shiftKey && (i <= 0)) { e.preventDefault(); f[f.length - 1].focus(); }
    else if (!e.shiftKey && i === f.length - 1) { e.preventDefault(); f[0].focus(); }
  }

  function thinSheet() {
    var t = v && v.thin;
    var open = sheet && sheet.dataset.kind === "thin";
    if (!t) { if (open) closeSheet(); return; }
    if (open && sheet.dataset.k === JSON.stringify(t)) return;
    var html = '<h2 class="st">' + esc(t.title) + "</h2>" + (t.details ? '<p class="sd">' + esc(t.details) + "</p>" : "") +
      (t.hint ? '<p class="sd">' + esc(t.hint) + "</p>" : "") +
      '<div class="acts">' + (t.alt
        ? '<button class="b quiet" data-do="thin_cancel">Pick another deck</button><button class="b primary" data-do="quiz_instead" data-autofocus>Play the Quiz instead</button>'
        : '<button class="b primary" data-do="thin_cancel" data-autofocus>OK</button>') + "</div>";
    openSheet(html, { kind: "thin", label: t.title, dismiss: function () { send("thin_cancel"); } });
    sheet.dataset.k = JSON.stringify(t);
  }

  function confirmEnd() {
    if (sheet && sheet.dataset.kind === "end") return;
    var html = '<h2 class="st">End the party?</h2><p class="sd">Everyone’s phone will show that it’s over.</p>' +
      '<div class="acts"><button class="b quiet" data-do="keep" data-autofocus>Keep playing</button><button class="b danger" data-do="end">End party</button></div>';
    openSheet(html, { kind: "end", label: "End the party?", dismiss: function () { closeSheet(); } });
  }

  // the deck picker: one deck or folder (a folder means everything in it), with a search field
  function openDecks(btn) {
    var html = '<div class="dk-head"><input type="search" id="dk-q" placeholder="Search decks" aria-label="Search decks" autocomplete="off" spellcheck="false"></div>' +
      '<div class="dk-body" id="dk-body"><p class="dk-wait"><span class="spin" aria-hidden="true"></span>Loading decks…</p></div>';
    var box = openSheet(html, { kind: "decks", label: "Cards from", anchor: btn, dismiss: function () { closeSheet(); } });
    var q = box.querySelector("#dk-q");
    q.value = treeQuery = "";
    q.addEventListener("input", function () { treeQuery = q.value.trim().toLowerCase(); drawTree(); });
    q.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown") { e.preventDefault(); var f = box.querySelector('[role="treeitem"]'); if (f) f.focus(); }
      if (e.key === "Enter") { var m = box.querySelector('[role="treeitem"]'); if (m && treeQuery) { e.preventDefault(); pickDeck(m.dataset.id); } }
    });
    if (tree) drawTree();
    send("decks");
  }
  function total(n) { return (n.direct || 0) + (n.children || []).reduce(function (a, c) { return a + total(c); }, 0); }
  function matches(n) {
    if (!treeQuery) return true;
    if (String(n.full || n.name).toLowerCase().indexOf(treeQuery) >= 0) return true;
    return (n.children || []).some(matches);
  }
  function drawTree() {
    var body = $("dk-body");
    if (!body || !tree) return;
    var cur = v && v.settings ? v.settings.deck : 0;
    function rows(list, depth) {
      return list.filter(matches).map(function (n) {
        var kids = (n.children || []).length > 0, open = kids && (treeQuery ? true : !!treeOpen[n.id]);
        var sel = String(n.id) === String(cur);
        return '<li role="treeitem" tabindex="-1" data-id="' + n.id + '" aria-level="' + (depth + 1) + '"' + (kids ? ' aria-expanded="' + open + '"' : "") +
          ' aria-selected="' + sel + '"><div class="dk-row" style="--d:' + depth + '">' +
          (kids ? '<span class="dk-tw" data-tw="' + n.id + '" aria-hidden="true">' + CHEVRON + "</span>" : '<span class="dk-tw none"></span>') +
          '<span class="dk-name">' + esc(n.name) + "</span>" + '<span class="dk-n">' + fmt(total(n)) + "</span>" +
          '<span class="dk-check" aria-hidden="true">' + (sel ? CHECK : "") + "</span></div>" +
          (kids && open ? '<ul role="group">' + rows(n.children, depth + 1) + "</ul>" : "") + "</li>";
      }).join("");
    }
    var html = rows(tree.nodes || [], 0);
    body.innerHTML = html ? '<ul role="tree" aria-label="Decks" class="dk-tree">' + html + "</ul>" : '<p class="dk-wait">No decks match.</p>';
    var sel = body.querySelector('[aria-selected="true"]') || body.querySelector('[role="treeitem"]');
    if (sel) sel.tabIndex = 0;
  }
  function pickDeck(id) { send("opt", "deck=" + id); closeSheet(); }
  document.addEventListener("click", function (e) {
    var tw = e.target.closest("[data-tw]");
    if (tw) { e.stopPropagation(); var id = tw.dataset.tw; treeOpen[id] = !treeOpen[id]; drawTree(); var it = document.querySelector('[role="treeitem"][data-id="' + id + '"]'); if (it) it.focus(); return; }
    var row = e.target.closest(".dk-row");
    if (row) pickDeck(row.parentNode.dataset.id);
  }, true);
  document.addEventListener("keydown", function (e) {
    var it = e.target.closest && e.target.closest('[role="treeitem"]');
    if (!it) return;
    var all = Array.prototype.slice.call(document.querySelectorAll('[role="treeitem"]'));
    var i = all.indexOf(it), id = it.dataset.id;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      var j = i + (e.key === "ArrowDown" ? 1 : -1);
      if (j < 0) { var q = $("dk-q"); if (q) q.focus(); return; }
      if (all[j]) { all.forEach(function (x) { x.tabIndex = -1; }); all[j].tabIndex = 0; all[j].focus(); }
    } else if (e.key === "ArrowRight" && it.hasAttribute("aria-expanded") && it.getAttribute("aria-expanded") === "false") {
      e.preventDefault(); treeOpen[id] = true; drawTree(); var a = document.querySelector('[role="treeitem"][data-id="' + id + '"]'); if (a) a.focus();
    } else if (e.key === "ArrowLeft" && it.getAttribute("aria-expanded") === "true") {
      e.preventDefault(); treeOpen[id] = false; drawTree(); var b = document.querySelector('[role="treeitem"][data-id="' + id + '"]'); if (b) b.focus();
    } else if (e.key === "Enter" || e.key === " ") {
      e.preventDefault(); e.stopPropagation(); pickDeck(id);
    }
  });

  // ------------------------------------------------------------ ready: question number, its kind, 3-2-1
  function badge(q) { return '<span class="badge k-' + esc(q.kind) + '">' + (BADGE_ICON[q.kind] || "") + esc(q.badge) + "</span>"; }
  var KICKER = { clozle: "Word", match: "Board", arcade: "Round", arena: "Round" };
  var HOWTO = {
    match: "Pair each question with its answer on your phone. A wrong pair costs a moment. First to clear the board wins.",
    arena: "Steer your snake from your phone. Eat to grow. Crash into a snake and it scores.",
    arcade: { snake: "Everyone plays Snake on their phone: swipe to turn. Highest score wins.",
      glide: "Everyone plays Glide on their phone: tap to rise through the gaps. Highest score wins.",
      breakout: "Everyone plays Breakout on their phone: slide the paddle, tap to launch. Highest score wins." }
  };
  function buildReady(el) {
    var g = v.game, q = g.q;
    var how = q.kind === "arcade" ? HOWTO.arcade[q.game] : HOWTO[q.kind];
    el.innerHTML = '<div class="rdy">' +
      '<p class="kicker">' + (KICKER[q.kind] || "Question") + " " + q.n + " of " + q.of + "</p>" + badge(q) +
      '<div class="ring big" aria-hidden="true"><svg viewBox="0 0 120 120"><circle class="trk" cx="60" cy="60" r="52"/><circle class="arc" id="rd-arc" cx="60" cy="60" r="52" pathLength="100"/></svg><b id="rd-n"></b></div>' +
      (how ? '<article class="qcard glass-thick preview how"><p class="howto"></p></article>' : '<article class="qcard glass-thick preview"><div class="qtext" id="rd-q"></div></article>') +
      (q.kind === "clozle" ? '<p class="sub">' + q.letters + " letters · " + (q.tries || 6) + " guesses each</p>" : "") +
      (g.note && q.n === 1 ? '<p class="thin-note" role="note"></p>' : '<p class="sub" id="rd-sub">Get ready</p>') +
      "</div>";
    if (how) el.querySelector(".howto").textContent = how;
    else {
      var t = el.querySelector("#rd-q");
      setHTML(t, null, q.html, null);
      if (plainLen(q.html) > 220) t.classList.add("long");
    }
    if (g.note && q.n === 1) el.querySelector(".thin-note").textContent = g.note;
    if (!reduce()) {
      el.querySelector(".badge").animate([{ opacity: 0, transform: "translateY(8px) scale(.96)" }, { opacity: 1, transform: "none" }], { duration: ms(360), easing: "cubic-bezier(.2,.8,.2,1)" });
      el.querySelector(".qcard").animate([{ opacity: 0, transform: "translateY(14px)" }, { opacity: 1, transform: "none" }], { duration: ms(520), delay: ms(260), easing: "cubic-bezier(.2,.8,.2,1)", fill: "backwards" });
    }
  }

  // ------------------------------------------------------------ play: the question, then the reveal in place
  function buildPlay(el) {
    el.innerHTML = '<div class="play">' +
      '<header class="bar glass">' +
      '<span class="num" id="pq-num"></span><span id="pq-badge"></span><span class="grow"></span>' +
      '<span class="answered" id="pq-ans"><span class="avs" id="pq-avs" aria-hidden="true"></span><span id="pq-anst"></span></span>' +
      '<span class="ring small" id="pq-ring" aria-hidden="true"><svg viewBox="0 0 48 48"><circle class="trk" cx="24" cy="24" r="20"/><circle class="arc" id="pq-arc" cx="24" cy="24" r="20" pathLength="100"/></svg><b id="pq-secs"></b></span>' +
      "</header>" +
      '<div class="stage">' +
      '<article class="qcard glass-thick" id="pq-card"><div class="qtext" id="pq-text"></div><div class="pics" id="pq-pics"></div></article>' +
      '<div class="choices" id="pq-choices" hidden></div>' +
      '<div class="race" id="pq-race" hidden></div>' +
      '<div class="lower" id="pq-lower" hidden><section class="results" id="pq-res" aria-label="Who got it"></section>' +
      '<section class="board card" id="pq-board" aria-label="Leaderboard" hidden><h2>Leaderboard</h2><ol class="rows" id="pq-rows"></ol><p class="more" id="pq-more"></p></section></div>' +
      "</div>" +
      '<footer class="pfoot"><span id="pq-full"></span><span class="grow"></span><span class="hint" id="pq-hint"></span><button class="b primary big" id="pq-next" data-do="next" hidden>Next</button></footer>' +
      "</div>";
  }

  function raceCard(q) {
    if (q.kind === "match") return "<ul>" + (q.pairs || []).map(function (p) { return "<li>" + esc(p[0]) + ' <span class="ans">' + esc(p[1]) + "</span></li>"; }).join("") + "</ul>";
    return "";
  }
  function drawQuestion(q, revealing) {
    var card = $("pq-card"), text = $("pq-text"), pics = $("pq-pics");
    var key = q.id + (revealing ? ":r" : ":q");
    if (card.dataset.k === key) return false;
    card.dataset.k = key;
    var html = q.kind === "match" ? (revealing ? raceCard(q) : "") : revealing ? q.full : q.html;
    card.classList.toggle("pairs", q.kind === "match");
    var n = setHTML(text, pics, html, q.media);
    card.classList.toggle("has-pics", n > 0);
    text.classList.toggle("long", plainLen(html) > 220 || !!q.long);
    if (revealing) {
      var ans = text.querySelector(".ans");
      if (ans) popIn(ans, 0.9, 1, 0.35);
    }
    return true;
  }

  function drawChoices(q, rv) {
    var box = $("pq-choices");
    box.hidden = q.kind !== "pick" && q.kind !== "tf";
    box.classList.toggle("tf", q.kind === "tf");
    if (box.hidden) return;
    var key = q.id + ":" + (rv ? "r" + JSON.stringify(rv.picks) : "q");
    if (box.dataset.k === key) return;
    var first = box.dataset.q !== String(q.id);
    box.dataset.k = key;
    box.dataset.q = String(q.id);
    var long = (q.choices || []).some(function (c) { return c.length > 48; });
    box.classList.toggle("stack", long);
    var max = rv ? Math.max(1, Math.max.apply(null, rv.picks.concat([0]))) : 1;
    var tf = q.kind === "tf";
    box.innerHTML = (q.choices || []).map(function (c, i) {
      var right = rv && i === q.right, picks = rv ? rv.picks[i] || 0 : 0;
      var shape = tf ? '<span class="shape tfs">' + (i === 0 ? CHECK : CROSS) + "</span>" : '<span class="shape">' + SHAPES[i] + '<i>' + LETTERS[i] + "</i></span>";
      return '<div class="tile ' + (tf ? (i === 0 ? "t3" : "t0") : "t" + i) + (rv ? (right ? " right" : " dim") : "") + '" aria-label="' + (tf ? "" : LETTERS[i] + ", " + SHAPE_NAMES[i] + ": ") + esc(c) + (right ? ". Right answer" : "") + '">' +
        shape + "<span class=\"ct\">" + esc(c) + "</span>" +
        (rv ? '<span class="picks"><span class="pbar"><span class="fill" data-f="' + (picks / max) + '"></span></span><b>' + picks + "</b></span>" : "") +
        (right ? '<span class="ok">' + CHECK + "</span>" : "") + "</div>";
    }).join("");
    if (rv) box.querySelectorAll(".fill").forEach(function (f) {
      var to = parseFloat(f.dataset.f) || 0;
      f.style.transform = "scaleX(" + to + ")";
      if (!reduce()) f.animate([{ transform: "scaleX(0)" }, { transform: "scaleX(" + to + ")" }], { duration: ms(520), easing: "cubic-bezier(.2,.8,.2,1)" });
    });
    if (first && !rv && !reduce()) box.querySelectorAll(".tile").forEach(function (t, i) {
      t.animate([{ opacity: 0, transform: "translateY(12px) scale(.97)" }, { opacity: 1, transform: "none" }], { duration: ms(380), delay: ms(50 * i), easing: "cubic-bezier(.2,.8,.2,1)", fill: "backwards" });
    });
  }

  function drawAnswered(g, q) {
    var by = {};
    (g.players || []).forEach(function (p) { by[p.pid] = p; });
    $("pq-anst").textContent = q.answeredCount + " of " + q.ofPlayers + " " + ({ clozle: "done", match: "cleared", arcade: "playing", arena: "steering" }[q.kind] || "answered");
    var avs = $("pq-avs"), have = {};
    avs.querySelectorAll("span").forEach(function (s) { have[s.dataset.k] = s; });
    (q.answered || []).forEach(function (pid) {
      if (have[pid] || !by[pid]) return;
      var s = document.createElement("span");
      s.dataset.k = pid;
      s.textContent = by[pid].avatar;
      avs.appendChild(s);
      popIn(s, 0.4, 0.7, 0.35);
    });
    Object.keys(have).forEach(function (k) { if ((q.answered || []).indexOf(k) < 0) have[k].remove(); });
    avs.classList.toggle("many", (q.answered || []).length > 10);
  }

  function setClock(q, phase) {
    var now = performance.now();
    var openAt = now + (q.opensIn || 0), closeAt = now + (q.closesIn || 0);
    var fresh = clock.qid !== q.id || clock.phase !== phase;
    var shifted = Math.abs(closeAt - clock.closeAt) > 250;
    clock.openAt = fresh || Math.abs(openAt - clock.openAt) > 250 ? openAt : clock.openAt;
    clock.closeAt = fresh || shifted ? closeAt : clock.closeAt;
    clock.limit = q.limit * 1000;
    if (fresh) clock.warned = false;
    clock.qid = q.id;
    clock.phase = phase;
    return fresh || shifted;
  }
  function ringTo(arc, from, to, dur) {
    if (!arc) return;
    arc.style.transition = "none";
    arc.style.strokeDashoffset = String(from);
    void arc.getBoundingClientRect();
    if (dur > 0) arc.style.transition = "stroke-dashoffset " + Math.round(dur) + "ms linear";
    arc.style.strokeDashoffset = String(to);
  }
  function tickClock() {
    var now = performance.now();
    if (screen === "ready") {
      var left = Math.max(0, clock.openAt - now);
      var n = $("rd-n");
      if (n) { var s = String(Math.max(1, Math.ceil(left / 1000))); if (n.textContent !== s) { n.textContent = s; if (!reduce()) n.animate([{ transform: "scale(1.25)", opacity: 0.4 }, { transform: "scale(1)", opacity: 1 }], { duration: 260, easing: "cubic-bezier(.2,.8,.2,1)" }); } }
    } else if (screen === "play" && clock.phase === "open") {
      var l = Math.max(0, clock.closeAt - now), secs = Math.ceil(l / 1000);
      var el = $("pq-secs");
      if (el && el.textContent !== String(secs)) el.textContent = String(secs);
      var ring = $("pq-ring");
      if (ring) ring.classList.toggle("late", l <= 5000);
      if (l <= 5000 && l > 0 && !clock.warned && clock.limit > 8000) { clock.warned = true; say("5 seconds left"); }
    }
  }

  function tickVotes() {   // a contest's seconds count down between updates
    var now = performance.now();
    document.querySelectorAll(".cs.open[data-ends]").forEach(function (el) {
      var t = el.querySelector(".secs"), sec = String(Math.max(0, Math.ceil((parseFloat(el.dataset.ends) - now) / 1000)));
      if (t && t.textContent !== sec) t.textContent = sec;
    });
  }
  function updateReady() {
    var g = v.game, q = g.q;
    if (setClock(q, "ready")) {
      var total = (v.ready || 3) * 1000, left = Math.max(0, clock.openAt - performance.now());
      ringTo($("rd-arc"), 100 * (1 - left / total), 100, left);
    }
    tickClock();
  }

  var RACE = { clozle: 1, match: 1, arcade: 1, arena: 1 };
  function updatePlay() {
    var g = v.game, q = g.q, rv = g.phase === "reveal" ? g.reveal : null;
    $("pq-num").textContent = (KICKER[q.kind] ? KICKER[q.kind] + " " : "") + q.n + " / " + q.of;
    var bk = q.id + q.kind;
    if ($("pq-badge").dataset.k !== bk) { $("pq-badge").dataset.k = bk; $("pq-badge").innerHTML = badge(q); }
    var noCard = (q.kind === "arcade" || q.kind === "arena") || (q.kind === "match" && !rv);
    $("pq-card").hidden = noCard;
    var changedQ = drawQuestion(q, !!rv);
    drawChoices(q, rv);
    drawAnswered(g, q);
    drawRace(g, q, !!rv);
    scr.querySelector(".play").dataset.kind = q.kind;
    var playKey = q.id + ":" + g.phase;
    if (setClock(q, g.phase === "reveal" ? "reveal" : g.phase)) {
      var arc = $("pq-arc"), left = Math.max(0, clock.closeAt - performance.now());
      if (g.phase === "open") ringTo(arc, 100 * (1 - left / clock.limit), 100, left);
      else ringTo(arc, 100, 100, 0);
    }
    if (g.phase !== "open") { $("pq-secs").textContent = "0"; $("pq-ring").classList.remove("late"); }
    $("pq-ring").hidden = g.phase === "reveal";
    $("pq-ans").hidden = g.phase === "reveal";
    if (playKey !== lastPhaseKey) {
      lastPhaseKey = playKey;
      if (g.phase === "open") say((KICKER[q.kind] || "Question") + " " + q.n + " of " + q.of + ". " + q.badge + ". " + q.limit + " seconds.");
      else if (g.phase === "closed") say("Time's up");
      else if (rv && !RACE[q.kind]) say("Answer: " + (q.kind === "pick" ? (q.choices || [])[q.right] : q.kind === "tf" ? q.answer : q.target) + ". " +
        (rv.got.length ? plural(rv.got.length, "player", "players") + " got it." : "Nobody got this one."));
      else if (rv) say(q.kind === "clozle" ? "The word: " + q.target + "." : "Round over.");
    }
    var next = $("pq-next");
    next.hidden = !rv;
    next.dataset.do = g.voting ? "closevotes" : "next";   // (a vote holds Next; the host can close it sooner)
    next.textContent = g.voting ? "Close the vote" : (q.n >= q.of ? "See the winners" : "Next");
    $("pq-hint").textContent = rv && !g.voting ? "Space" : rv ? "Waiting for the vote" : "";
    $("pq-full").innerHTML = fullBtn();
    var lower = $("pq-lower");
    lower.hidden = !rv;
    scr.querySelector(".play").classList.toggle("revealing", !!rv);
    if (rv) {
      drawResults(q, rv);
      drawBoard(g, q);
      if (changedQ && !reduce()) lower.animate([{ opacity: 0, transform: "translateY(16px)" }, { opacity: 1, transform: "none" }], { duration: ms(420), easing: "cubic-bezier(.2,.8,.2,1)" });
    }
    tickClock();
  }

  // ------------------------------------------------------------ the races on the big screen
  function drawRace(g, q, revealing) {
    var box = $("pq-race");
    var on = RACE[q.kind] && !revealing;
    box.hidden = !on;
    if (!on) { box.dataset.k = ""; return; }
    if (box.dataset.kind !== q.kind + q.id) { box.dataset.kind = q.kind + q.id; box.className = "race r-" + q.kind; box.innerHTML = ""; }
    if (q.kind === "clozle") drawBoards(box, q);
    else if (q.kind === "match") drawLanes(box, q);
    else if (q.kind === "arcade") drawScores(box, q);
    else if (q.kind === "arena") drawArena(box, q);
  }
  // Clozle: everyone's board, colours only (the letters stay on their phones)
  function drawBoards(box, q) {
    var key = JSON.stringify(q.boards);
    if (box.dataset.k === key) return;
    box.dataset.k = key;
    var n = q.letters || 5, tries = q.tries || 6, list = q.boards || [];
    box.style.setProperty("--n", n);
    box.classList.toggle("many", list.length > 8);
    var have = {};
    box.querySelectorAll(".cb").forEach(function (el) { have[el.dataset.k] = el; });
    list.forEach(function (b, i) {
      var el = have[b.pid];
      if (!el) {
        el = document.createElement("div");
        el.className = "cb";
        el.dataset.k = b.pid;
        el.innerHTML = '<header><span class="av" aria-hidden="true"></span><b class="nm"></b><span class="cbn"></span></header><div class="cg"></div>';
        el.querySelector(".cg").innerHTML = new Array(tries * n + 1).join("<i></i>");
        box.appendChild(el);
      }
      el.querySelector(".av").textContent = b.avatar;
      el.querySelector(".nm").textContent = b.name;
      el.querySelector(".cbn").textContent = b.solved ? b.rows.length + "/" + tries : b.done ? "out" : b.rows.length ? b.rows.length + "/" + tries : "";
      el.classList.toggle("solved", b.solved);
      el.classList.toggle("out", b.done && !b.solved);
      var cells = el.querySelectorAll(".cg i");
      b.rows.forEach(function (m, r) {
        for (var k = 0; k < n; k++) {
          var c = cells[r * n + k], want = m[k] || "n";
          if (c && c.className !== want) {
            c.className = want;
            if (!reduce()) c.animate([{ transform: "scale(.6)", opacity: 0.2 }, { transform: "none", opacity: 1 }], { duration: ms(240), delay: k * 40, easing: "cubic-bezier(.2,.8,.2,1)", fill: "backwards" });
          }
        }
      });
      el.setAttribute("aria-label", b.name + (b.solved ? ", solved in " + b.rows.length : b.done ? ", out of guesses" : ", " + b.rows.length + " guesses"));
      delete have[b.pid];
    });
    Object.keys(have).forEach(function (k) { have[k].remove(); });
  }
  // Match: a lane each, a step for every pair found, a place when the board is clear
  function drawLanes(box, q) {
    var key = JSON.stringify(q.lanes);
    if (box.dataset.k === key) return;
    box.dataset.k = key;
    var list = q.lanes || [], have = {};
    box.querySelectorAll(".ln").forEach(function (el) { have[el.dataset.k] = el; });
    list.forEach(function (l) {
      var el = have[l.pid];
      if (!el) {
        el = document.createElement("div");
        el.className = "ln";
        el.dataset.k = l.pid;
        el.innerHTML = '<span class="av" aria-hidden="true"></span><b class="nm"></b><div class="track"><span class="fill"></span><span class="runner" aria-hidden="true"><i></i></span></div><span class="pl"></span>';
        box.appendChild(el);
      }
      el.querySelector(".av").textContent = l.avatar;
      el.querySelector(".runner i").textContent = l.avatar;
      el.querySelector(".nm").textContent = l.name;
      var f = l.of ? l.found / l.of : 0;
      el.querySelector(".track").style.setProperty("--f", f.toFixed(3));
      el.querySelector(".pl").textContent = l.done ? ordinal(l.place) + " · " + l.t + " s" : l.found + "/" + l.of;
      el.classList.toggle("done", l.done);
      el.classList.toggle("first", l.done && l.place === 1);
      el.setAttribute("aria-label", l.name + ", " + l.found + " of " + l.of + " pairs" + (l.done ? ", " + ordinal(l.place) : ""));
      delete have[l.pid];
    });
    Object.keys(have).forEach(function (k) { have[k].remove(); });
  }
  // Arcade: a live board of scores, rows spring to their places
  function drawScores(box, q) {
    var rows = (q.scores || []).slice(0, 12), key = JSON.stringify(rows.map(function (r) { return [r.pid, r.score]; }));
    if (box.dataset.k === key) return;
    box.dataset.k = key;
    if (!box.querySelector(".sl")) box.innerHTML = '<p class="rtitle"></p><ol class="sl"></ol><p class="more"></p>';
    box.querySelector(".rtitle").textContent = (q.badge || "") + " · highest score wins";
    var max = Math.max(1, rows.length ? rows[0].score : 1), list = box.querySelector(".sl");
    flip(list, ".srow", function () {
      var keep = {};
      rows.forEach(function (r) {
        keep[r.pid] = 1;
        var li = list.querySelector('.srow[data-k="' + r.pid + '"]');
        if (!li) {
          li = document.createElement("li");
          li.className = "srow";
          li.dataset.k = r.pid;
          li.innerHTML = '<span class="av" aria-hidden="true"></span><b class="nm"></b><span class="sbar"><span class="fill"></span></span><b class="sc">0</b>';
        }
        li.querySelector(".av").textContent = r.avatar;
        li.querySelector(".nm").textContent = r.name;
        li.querySelector(".fill").style.transform = "scaleX(" + Math.max(0.02, r.score / max).toFixed(3) + ")";
        li.querySelector(".sc").textContent = fmt(r.score);
        li.classList.toggle("idle", !r.playing);
        list.appendChild(li);
      });
      list.querySelectorAll(".srow").forEach(function (li) { if (!keep[li.dataset.k]) li.remove(); });
    }, { response: 0.4 });
    var more = (q.scores || []).length - rows.length;
    box.querySelector(".more").textContent = more > 0 ? "+" + more + " more" : "";
  }
  // Snake arena: the shared arena, drawn on a canvas (redrawn on each update, at most 10 a second)
  function drawArena(box, q) {
    var a = q.arena;
    if (!a) return;
    if (!box.querySelector("canvas")) box.innerHTML = '<div class="aw"><canvas aria-label="The snake arena" role="img"></canvas></div><ol class="al"></ol>';
    var cv = box.querySelector("canvas"), wrap = box.querySelector(".aw");
    var W = wrap.clientWidth || 800, H = wrap.clientHeight || 480, cell = Math.max(4, Math.floor(Math.min(W / a.w, H / a.h)));
    var dpr = Math.min(2, window.devicePixelRatio || 1), cw = cell * a.w, ch = cell * a.h;
    if (cv.width !== Math.round(cw * dpr) || cv.height !== Math.round(ch * dpr)) {
      cv.width = Math.round(cw * dpr); cv.height = Math.round(ch * dpr);
      cv.style.width = cw + "px"; cv.style.height = ch + "px";
    }
    var x = cv.getContext("2d"), cs = getComputedStyle(document.body);
    x.setTransform(dpr, 0, 0, dpr, 0, 0);
    x.fillStyle = cs.getPropertyValue("--l-surface-solid").trim() || "#fff";
    x.fillRect(0, 0, cw, ch);
    x.fillStyle = "rgba(127,127,127,.12)";
    for (var gx = 0; gx < a.w; gx++) for (var gy = 0; gy < a.h; gy++) if ((gx + gy) % 2 === 0) x.fillRect(gx * cell, gy * cell, cell, cell);
    x.fillStyle = cs.getPropertyValue("--l-again").trim() || "#ff453a";
    a.food.forEach(function (f) { x.beginPath(); x.arc((f[0] + 0.5) * cell, (f[1] + 0.5) * cell, cell * 0.3, 0, 7); x.fill(); });
    a.snakes.forEach(function (sn) {
      if (!sn.alive) return;
      x.fillStyle = sn.color;
      sn.body.forEach(function (b, i) {
        var pad = i === 0 ? 0.5 : 1.5;
        x.globalAlpha = i === 0 ? 1 : 0.85;
        x.beginPath();
        if (x.roundRect) x.roundRect(b[0] * cell + pad, b[1] * cell + pad, cell - 2 * pad, cell - 2 * pad, cell * 0.3); else x.rect(b[0] * cell + pad, b[1] * cell + pad, cell - 2 * pad, cell - 2 * pad);
        x.fill();
      });
      x.globalAlpha = 1;
      var h = sn.body[0];
      if (h) { x.font = Math.round(cell * 0.8) + "px sans-serif"; x.textAlign = "center"; x.textBaseline = "middle"; x.fillText(sn.avatar || "", (h[0] + 0.5) * cell, (h[1] + 0.55) * cell); }
    });
    var list = box.querySelector(".al"), key = JSON.stringify(a.snakes.map(function (sn) { return [sn.pid, sn.score, sn.len, sn.alive]; }));
    if (list.dataset.k !== key) {
      list.dataset.k = key;
      list.innerHTML = a.snakes.slice().sort(function (p, r) { return r.score - p.score; }).map(function (sn) {
        return '<li class="' + (sn.alive ? "" : "out") + '"><span class="dot" style="background:' + esc(sn.color) + '"></span><span class="av" aria-hidden="true">' + esc(sn.avatar) +
          '</span><b class="nm">' + esc(sn.name) + '</b><span class="sc">' + fmt(sn.score) + "</span></li>";
      }).join("");
    }
  }

  function person(p, extra) {
    return '<span class="who"><span class="av" aria-hidden="true">' + esc(p.avatar) + "</span><span>" + esc(p.name) + "</span>" + (extra || "") + "</span>";
  }
  function contestRows(q, rv) {
    var list = rv.contests || [];
    if (!list.length) return "";
    return '<div class="grp"><h3><span class="dot vote" aria-hidden="true">?</span>Contests</h3><div class="csts">' + list.map(function (c) {
      var who = (c.who || []).map(function (w) { return esc(w.avatar) + " " + esc(w.name); }).join(", ");
      var state = c.state === "approved" ? '<span class="cs ok">' + CHECK + "Approved</span>" : c.state === "rejected" ? '<span class="cs no">Not approved</span>'
        : '<span class="cs open" data-ends="' + Math.round(performance.now() + (c.left || 0)) + '"><b>' + c.yes + "</b> yes · <b>" + c.no + '</b> no · <span class="secs">' + Math.ceil((c.left || 0) / 1000) + "</span> s</span>";
      return '<div class="cst s-' + c.state + '"><span class="cw">' + who + '</span><span class="cq">“' + esc(c.text) + "”</span>" + state + "</div>";
    }).join("") + "</div></div>";
  }
  function drawResults(q, rv) {
    var box = $("pq-res");
    var key = JSON.stringify([q.id, rv]);
    if (box.dataset.k === key) return;
    box.dataset.k = key;
    var html = contestRows(q, rv);
    var label = { clozle: "Solved", match: "Cleared the board", arcade: "Top score", arena: "Top score" }[q.kind] || "Got it";
    var tag = function (p) {
      if (q.kind === "clozle") return '<em class="tag' + (p.fastest ? "" : " soft") + '">' + p.tries + (p.tries === 1 ? " try" : " tries") + "</em>";
      if (q.kind === "match") return '<em class="tag' + (p.fastest ? "" : " soft") + '">' + p.t + " s</em>";
      if (q.kind === "arcade" || q.kind === "arena") return '<em class="tag">' + fmt(p.score) + "</em>";
      return p.fastest ? '<em class="tag">Fastest</em>' : "";
    };
    if (rv.got.length) {
      html += '<div class="grp"><h3><span class="dot good" aria-hidden="true">' + CHECK + "</span>" + label + '</h3><div class="people">' +
        rv.got.map(function (p) { return person(p, tag(p)); }).join("") + "</div></div>";
    }
    if (rv.partly.length) {
      var plabel = q.kind === "arcade" || q.kind === "arena" ? "Also scored" : q.kind === "match" ? "Part of the board" : "Partly right";
      html += '<div class="grp"><h3><span class="dot half" aria-hidden="true"></span>' + plabel + '</h3><div class="people">' +
        rv.partly.map(function (p) {
          var t = q.kind === "arcade" || q.kind === "arena" ? fmt(p.score) : q.kind === "match" ? (p.found || 0) + " of " + (p.of || 0) : (p.matched || 0) + " of " + (p.keys || 0);
          return person(p, '<em class="tag soft">' + t + "</em>");
        }).join("") + "</div></div>";
    }
    if (rv.nobody) html += '<p class="nobody">' + (q.kind === "clozle" ? "Nobody found the word." : RACE[q.kind] ? "No points this round." : "Nobody got this one.") + "</p>";
    if (q.kind === "type" || q.kind === "words") {
      var wrong = (rv.wrong || []).concat(rv.counted || []);
      if (wrong.length) {
        html += '<div class="grp"><h3 class="quiet">Other answers</h3><div class="wrongs">' + wrong.map(function (w) {
          var counted = w.counted || countedLocal[q.id + "\u0000" + w.norm];
          return '<span class="wa' + (counted ? " counted" : "") + '"><span class="wt">' + esc(w.text) + "</span>" + (w.n > 1 ? '<span class="wn">(' + w.n + ")</span>" : "") +
            (counted ? '<span class="wc">' + CHECK + "Counted</span>" : '<button class="b small quiet" data-do="count" data-arg="' + esc(w.norm) + '" title="Give full credit to everyone who typed this">Count it</button>') + "</span>";
        }).join("") + "</div></div>";
      }
    }
    if (!RACE[q.kind] && !(rv.contests || []).length && (rv.partly.length || (rv.wrong || []).length || rv.got.length < (v.game.count || 0))) {
      html += '<p class="chint">Marked wrong but think you were right? Contest it on your phone; the others vote.</p>';
    }
    box.innerHTML = html;
  }

  function boardRow(r) {
    var li = document.createElement("li");
    li.className = "brow";
    li.dataset.k = r.pid;
    li.innerHTML = '<span class="rk"></span><span class="av" aria-hidden="true"></span><span class="nm"></span><span class="st" hidden></span><span class="gn"></span><b class="sc" data-n="0">0</b>';
    return li;
  }
  function fillRow(li, r, score, gained, showGain) {
    li.querySelector(".rk").textContent = r.rank;
    li.querySelector(".av").textContent = r.avatar;
    li.querySelector(".nm").textContent = r.name;
    var st = li.querySelector(".st");
    st.hidden = !(r.streak >= 3) || !showGain;
    if (!st.hidden) { st.innerHTML = FLAME + "<span></span>"; st.querySelector("span").textContent = r.streak; st.title = r.streak + " in a row"; }
    var gn = li.querySelector(".gn");
    gn.textContent = showGain && gained ? "+" + fmt(gained) : "";
    li.classList.toggle("lead", r.rank === 1 && score > 0);
    countTo(li.querySelector(".sc"), score);
    li.setAttribute("aria-label", ordinal(r.rank) + ", " + r.name + ", " + fmt(score) + " points" + (showGain && gained ? ", plus " + gained : ""));
  }
  // the leaderboard: first in the order it was in before this question, then (1.4 s later) each row
  // springs to its new place and the scores count up
  function drawBoard(g, q) {
    var rows = $("pq-rows"), sec = $("pq-board"), list = g.board || [];
    var top = list.slice(0, 8);
    var more = list.length - top.length;
    $("pq-more").textContent = more > 0 ? "+" + more + " more" : "";
    var key = JSON.stringify(top.map(function (r) { return [r.pid, r.score, r.rank, r.streak]; }));
    if (board.qid !== q.id) {
      board.qid = q.id;
      board.shown = false;
      clearTimeout(board.timer);
      // before: the order and scores after the last question (the first time: who joined first, all 0)
      var prev = board.order.slice();
      var first = list.slice().sort(function (a, b) {
        var ia = prev.indexOf(a.pid), ib = prev.indexOf(b.pid);
        if (ia < 0) ia = 1e6 + (a.order || 0);
        if (ib < 0) ib = 1e6 + (b.order || 0);
        return ia - ib;
      }).slice(0, 8);
      rows.innerHTML = "";
      first.forEach(function (r, i) {
        var li = boardRow(r), was = board.scores[r.pid] || 0;
        li.querySelector(".sc").dataset.n = String(was);
        fillRow(li, { pid: r.pid, rank: (board.ranks && board.ranks[r.pid]) || i + 1, avatar: r.avatar, name: r.name, streak: 0 }, was, 0, false);
        rows.appendChild(li);
      });
      rows.dataset.k = "";
      sec.hidden = false;
      if (!reduce()) sec.animate([{ opacity: 0, transform: "translateY(10px)" }, { opacity: 1, transform: "none" }], { duration: ms(360), easing: "cubic-bezier(.2,.8,.2,1)" });
      board.timer = setTimeout(function () { board.shown = true; if (screen === "play") reorder(board.top || top, true); }, reduce() ? 0 : ms(1400));
    }
    board.top = top;
    if (board.shown && rows.dataset.k !== key) reorder(top, true);
    board.order = list.map(function (r) { return r.pid; });
    board.ranks = {};
    list.forEach(function (r) { board.scores[r.pid] = r.score; board.ranks[r.pid] = r.rank; });
  }
  function reorder(top, gains) {
    var rows = $("pq-rows");
    if (!rows) return;
    rows.dataset.k = JSON.stringify(top.map(function (r) { return [r.pid, r.score, r.rank, r.streak]; }));
    flip(rows, ".brow", function () {
      var keep = {};
      top.forEach(function (r) {
        keep[r.pid] = 1;
        var li = rows.querySelector('.brow[data-k="' + r.pid + '"]') || boardRow(r);
        li.classList.remove("out");
        rows.appendChild(li);
      });
      rows.querySelectorAll(".brow").forEach(function (li) { if (!keep[li.dataset.k]) li.remove(); });
    }, { response: 0.45, stagger: 30, enter: function (el) { popIn(el, 0.96, 1, 0.3); } });
    top.forEach(function (r) {
      var li = rows.querySelector('.brow[data-k="' + r.pid + '"]');
      if (li) fillRow(li, r, r.score, r.gained, gains);
      if (li && r.moved > 0 && !reduce()) li.querySelector(".rk").animate([{ color: "var(--l-good)" }, { color: "inherit" }], { duration: 1400 });
    });
  }

  // ------------------------------------------------------------ final: the podium
  function buildFinal(el) {
    var g = v.game;
    var steps = g.podium || [[], [], []];
    function step(i, cls) {
      var people = steps[i] || [];
      var shown = people.slice(0, 3), extra = people.length - shown.length;
      return '<div class="pstep ' + cls + (people.length ? "" : " empty") + (people.length > 1 ? " many" : "") + '">' +
        '<div class="ppl">' + shown.map(function (p) {
          return '<div class="pp"><span class="av" aria-hidden="true">' + esc(p.avatar) + '</span><b class="pn">' + esc(p.name) + '</b><span class="ps">' + fmt(p.score) + "</span></div>";
        }).join("") + (extra > 0 ? '<div class="pmore">+' + extra + "</div>" : "") + "</div>" +
        '<div class="block"><span class="place">' + (i + 1) + "</span></div></div>";
    }
    var rest = (g.rest || []).map(function (r) {
      return '<li><span class="rk">' + r.rank + '</span><span class="av" aria-hidden="true">' + esc(r.avatar) + '</span><span class="nm">' + esc(r.name) + '</span><b class="sc">' + fmt(r.score) + "</b></li>";
    }).join("");
    var label = steps.map(function (s, i) { return s.length ? ordinal(i + 1) + ": " + s.map(function (p) { return p.name + ", " + fmt(p.score) + " points"; }).join(" and ") : ""; }).filter(Boolean).join(". ");
    el.innerHTML = '<div class="fin">' +
      '<h1>The winners</h1>' +
      '<div class="podium" role="img" aria-label="' + esc(label) + '">' + step(1, "s2") + step(0, "s1") + step(2, "s3") + "</div>" +
      (rest ? '<ol class="rest card">' + rest + "</ol>" : "") +
      '<div class="facts"><div class="acts" id="fn-acts"></div><p class="saved" id="fn-saved" aria-live="polite"></p></div>' +
      '<footer class="pfoot"><span id="fn-full"></span><span class="grow"></span></footer>' +
      "</div>";
    say("The winners. " + label);
    celebrate(el);
  }
  function updateFinal() {
    var g = v.game, s = v.saved, acts = $("fn-acts"), saved = $("fn-saved");
    var key = JSON.stringify([g.missed, s]);
    $("fn-full").innerHTML = fullBtn();
    if (acts.dataset.k === key) return;
    acts.dataset.k = key;
    var save = "";
    if (!g.missed) save = '<span class="nice">Nobody missed a card. Nice.</span>';
    else if (!s) save = '<button class="b quiet" data-do="save">Save missed cards as a filtered deck (' + g.missed + ")</button>";
    else if (s.busy) save = '<button class="b quiet" disabled><span class="spin" aria-hidden="true"></span>Saving…</button>';
    acts.innerHTML = '<button class="b primary big" data-do="again" data-autofocus>Play again</button>' + save + '<button class="b quiet danger" data-do="close">End party</button>';
    if (s && !s.busy) {
      if (s.error) saved.textContent = s.error;
      else if (s.k < s.n) saved.textContent = "Saved " + s.k + " of " + s.n + " cards to " + s.name + ". " + (s.n - s.k) + " are in another filtered deck or suspended. Undo it from Edit > Undo.";
      else saved.textContent = "Saved to " + s.name + ". Undo it from Edit > Undo.";
      saved.classList.toggle("err", !!s.error);
    } else saved.textContent = "";
  }
  // the steps rise, everyone lands on theirs (3rd, 2nd, 1st), then a short burst of confetti
  function celebrate(el) {
    var blocks = el.querySelectorAll(".pstep");
    var order = [2, 0, 1];   // the DOM is 2nd, 1st, 3rd
    var winners = ((v.game.podium || [])[0] || []).length > 0;   // (read now: Play again may change the view before the timers run)
    if (reduce()) { el.querySelector(".s1").classList.add("glow"); return; }
    blocks.forEach(function (b) {
      var blk = b.querySelector(".block");
      blk.style.transform = "scaleY(0)";
      springs([0], [1], null, 1, 0.55, function (p) { blk.style.transform = p[0] >= 0.999 ? "" : "scaleY(" + Math.max(0, p[0]) + ")"; });
      b.querySelectorAll(".pp, .pmore").forEach(function (p) { p.style.opacity = "0"; });
    });
    order.forEach(function (idx, k) {
      setTimeout(function () {
        blocks[idx].querySelectorAll(".pp, .pmore").forEach(function (p, j) {
          setTimeout(function () {
            p.style.opacity = "1";
            springs([-46], [0], [0], 0.75, 0.5, function (x) { p.style.transform = Math.abs(x[0]) < 0.05 ? "" : "translateY(" + x[0] + "px)"; });
          }, j * 60);
        });
        if (idx === 1 && winners && el.isConnected) setTimeout(function () { if (el.isConnected) confetti(el); }, ms(240));
      }, ms(380 + k * 420));
    });
  }
  function confetti(host) {
    var c = document.createElement("canvas");
    c.className = "confetti";
    c.setAttribute("aria-hidden", "true");
    document.body.appendChild(c);
    var dpr = Math.min(2, window.devicePixelRatio || 1), W = innerWidth, H = innerHeight;
    c.width = W * dpr; c.height = H * dpr;
    var x = c.getContext("2d");
    x.scale(dpr, dpr);
    var cs = getComputedStyle(document.body);
    var cols = ["--l-accent", "--l-good", "--l-hard", "--l-again", "--l-easy"].map(function (k) { return cs.getPropertyValue(k).trim() || "#0a84ff"; });
    var bits = [];
    for (var i = 0; i < 90; i++) {
      bits.push({ x: W * (0.2 + 0.6 * Math.random()), y: -10 - Math.random() * 60, vx: (Math.random() - 0.5) * 380, vy: 120 + Math.random() * 260,
        r: Math.random() * Math.PI, vr: (Math.random() - 0.5) * 10, w: 6 + Math.random() * 6, h: 8 + Math.random() * 8, c: cols[i % cols.length] });
    }
    var t0 = 0, last = 0;
    function step(now) {
      if (!t0) { t0 = last = now; }
      var dt = Math.min(0.05, (now - last) / 1000), age = (now - t0) / 1000;
      last = now;
      x.clearRect(0, 0, W, H);
      bits.forEach(function (b) {
        b.vy += 520 * dt; b.vx *= 0.99; b.x += b.vx * dt; b.y += b.vy * dt; b.r += b.vr * dt;
        x.save(); x.translate(b.x, b.y); x.rotate(b.r); x.globalAlpha = Math.max(0, Math.min(1, (2.4 - age) / 0.5));
        x.fillStyle = b.c; x.fillRect(-b.w / 2, -b.h / 2, b.w, b.h * Math.abs(Math.cos(b.r * 1.7)) + 1); x.restore();
      });
      if (age < 2.4 && c.isConnected) requestAnimationFrame(step); else c.remove();
    }
    requestAnimationFrame(step);
  }

  // ------------------------------------------------------------ drawing
  function draw() {
    var name = screenOf(v);
    var g = v.game;
    var key = name;
    if (name === "ready") key += ":" + g.q.id;
    if (name === "pre") key += ":" + (v.error ? "e" : "") + (v.firewall_told ? "t" : "") + (v.on ? "o" : "");
    if (name === "final") key += ":" + g.party;
    if (!scr || scr.dataset.key !== key) {
      if (name !== "play") lastPhaseKey = "";
      if (name === "lobby" && screen !== "lobby") { board.order = []; board.scores = {}; board.ranks = {}; board.qid = 0; countedLocal = {}; }
      if (name !== "lobby" && sheet && sheet.dataset.kind !== "end") closeSheet(true);
      go(name, { pre: buildPre, lobby: buildLobby, ready: buildReady, play: buildPlay, final: buildFinal }[name]);
      scr.dataset.key = key;
    }
    if (name === "lobby") updateLobby();
    else if (name === "ready") updateReady();
    else if (name === "play") updatePlay();
    else if (name === "final") updateFinal();
    var banner = $("ph-banner");
    banner.hidden = !v.netLost;
    banner.textContent = v.netLost || "";
    clearInterval(clock.timer);
    if (name === "ready" || (name === "play" && g.phase === "open")) clock.timer = setInterval(tickClock, 200);
    else if (name === "play" && g.voting) clock.timer = setInterval(tickVotes, 250);
  }

  // ------------------------------------------------------------ input
  document.addEventListener("click", function (e) {
    var t = e.target.closest("[data-do], [data-opt]");
    if (!t || t.disabled) return;
    if (t.tagName === "A") e.preventDefault();
    if (t.dataset.opt) { send("opt", t.dataset.opt + "=" + t.dataset.val); setSeg(t.parentNode, t.dataset.val); return; }
    var verb = t.dataset.do, arg = t.dataset.arg;
    if (verb === "keep") { closeSheet(); return; }
    if (verb === "end") { closeSheet(true); send("end"); return; }
    if (verb === "thin_cancel" || verb === "quiz_instead") closeSheet();
    if (verb === "count") {   // it turns into "Counted" right away; the board catches up on the next push
      var q = v.game && v.game.q;
      if (q) countedLocal[q.id + "\u0000" + arg] = 1;
      var wa = t.closest(".wa");
      if (wa) { wa.classList.add("counted"); t.outerHTML = '<span class="wc">' + CHECK + "Counted</span>"; }
    }
    if (verb === "remove") {
      var chip = t.closest(".chip-p");
      if (chip) chip.classList.add("going");
    }
    send(verb, arg === undefined || arg === null ? undefined : arg);
  });
  document.addEventListener("keydown", function (e) {
    trapTab(e);
    var typing = e.target && (e.target.tagName === "INPUT" && e.target.type !== "checkbox");
    if (e.key === "Escape") {
      e.preventDefault();
      if (sheet) { if (sheet.dataset.kind === "thin") send("thin_cancel"); closeSheet(); return; }
      send("close");
      return;
    }
    if (typing || sheet) return;
    if ((e.key === "f" || e.key === "F") && !e.metaKey && !e.ctrlKey && !e.altKey) { e.preventDefault(); send("full"); return; }
    if ((e.key === " " || e.key === "Enter") && v && v.game && v.game.phase === "reveal") {
      if (e.target && e.target.closest && e.target.closest("button") && e.target.closest("button").id !== "pq-next") return;   // (a focused button presses itself)
      e.preventDefault();
      if (!e.repeat) send(v.game.voting ? "closevotes" : "next");
    }
  });
  document.addEventListener("pointerdown", function (e) { var b = e.target.closest(".b, .seg button, .rowbtn, .tile"); if (b) b.classList.add("down"); });
  var up = function () { document.querySelectorAll(".down").forEach(function (b) { b.classList.remove("down"); }); };
  document.addEventListener("pointerup", up);
  document.addEventListener("pointercancel", up);

  window.lumenParty = {
    set: function (view) { v = view; try { draw(); } catch (err) { if (typeof console !== "undefined") console.error(err); } },
    decks: function (t) { tree = t || { nodes: [] }; (tree.open || []).forEach(function (id) { if (treeOpen[id] === undefined) treeOpen[id] = false; }); drawTree(); },
    confirmEnd: confirmEnd,
    _state: function () { return { screen: screen, board: board.order.slice(), sheet: sheet ? sheet.dataset.kind : "" }; }
  };

  function boot() {
    root = document.createElement("main");
    root.className = "ph";
    root.innerHTML = '<div class="banner glass" id="ph-banner" role="status" hidden></div><div id="ph-layer" class="layer"></div>' +
      '<div id="ph-say" class="sr" role="status" aria-live="polite"></div>';
    document.body.appendChild(root);
    var tries = 0;
    (function ready() {
      if (typeof pycmd === "function") send("ready");
      else if (++tries < 200) setTimeout(ready, 50);
    })();
  }
  if (document.body) boot(); else document.addEventListener("DOMContentLoaded", boot);
})();
