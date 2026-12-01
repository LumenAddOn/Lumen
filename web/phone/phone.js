/* Lumen phone remote: the page your phone opens after scanning the code in Anki.
   No frameworks, no analytics, nothing leaves your network. Plain http on your Wi-Fi is not a
   secure context, so crypto.subtle isn't there: SHA-256 (FIPS 180-4) and HMAC (RFC 2104) are
   written here. Every request after pairing is signed (see phone_proto.py). */
(function (G) {
  "use strict";

  // ------------------------------------------------------------ SHA-256 and HMAC
  var K256 = [
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2];

  function utf8(s) {
    if (s instanceof Uint8Array) return s;
    return new TextEncoder().encode(String(s));
  }

  function sha256(bytes) {
    var msg = utf8(bytes), n = msg.length;
    var total = ((n + 9 + 63) >> 6) << 6;   // message, 0x80, zeros, 64-bit length: a multiple of 64 bytes
    var buf = new Uint8Array(total);
    buf.set(msg);
    buf[n] = 0x80;
    var bits = n * 8, hi = Math.floor(bits / 4294967296), lo = bits >>> 0;
    buf[total - 8] = hi >>> 24; buf[total - 7] = hi >>> 16; buf[total - 6] = hi >>> 8; buf[total - 5] = hi;
    buf[total - 4] = lo >>> 24; buf[total - 3] = lo >>> 16; buf[total - 2] = lo >>> 8; buf[total - 1] = lo;
    var h = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
    var w = new Array(64);
    function rotr(x, k) { return (x >>> k) | (x << (32 - k)); }
    for (var off = 0; off < total; off += 64) {
      for (var t = 0; t < 16; t++) {
        var j = off + t * 4;
        w[t] = ((buf[j] << 24) | (buf[j + 1] << 16) | (buf[j + 2] << 8) | buf[j + 3]) >>> 0;
      }
      for (t = 16; t < 64; t++) {
        var s0 = rotr(w[t - 15], 7) ^ rotr(w[t - 15], 18) ^ (w[t - 15] >>> 3);
        var s1 = rotr(w[t - 2], 17) ^ rotr(w[t - 2], 19) ^ (w[t - 2] >>> 10);
        w[t] = (w[t - 16] + s0 + w[t - 7] + s1) >>> 0;
      }
      var a = h[0], b = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], hh = h[7];
      for (t = 0; t < 64; t++) {
        var S1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
        var ch = (e & f) ^ (~e & g);
        var T1 = (hh + S1 + ch + K256[t] + w[t]) >>> 0;
        var S0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
        var maj = (a & b) ^ (a & c) ^ (b & c);
        var T2 = (S0 + maj) >>> 0;
        hh = g; g = f; f = e; e = (d + T1) >>> 0; d = c; c = b; b = a; a = (T1 + T2) >>> 0;
      }
      h[0] = (h[0] + a) >>> 0; h[1] = (h[1] + b) >>> 0; h[2] = (h[2] + c) >>> 0; h[3] = (h[3] + d) >>> 0;
      h[4] = (h[4] + e) >>> 0; h[5] = (h[5] + f) >>> 0; h[6] = (h[6] + g) >>> 0; h[7] = (h[7] + hh) >>> 0;
    }
    var out = new Uint8Array(32);
    for (var i = 0; i < 8; i++) {
      out[i * 4] = h[i] >>> 24; out[i * 4 + 1] = h[i] >>> 16; out[i * 4 + 2] = h[i] >>> 8; out[i * 4 + 3] = h[i];
    }
    return out;
  }

  function hmac(key, msg) {
    var k = utf8(key);
    if (k.length > 64) k = sha256(k);
    var ipad = new Uint8Array(64), opad = new Uint8Array(64);
    for (var i = 0; i < 64; i++) {
      var b = i < k.length ? k[i] : 0;
      ipad[i] = b ^ 0x36; opad[i] = b ^ 0x5c;
    }
    var m = utf8(msg);
    var inner = new Uint8Array(64 + m.length);
    inner.set(ipad); inner.set(m, 64);
    var ih = sha256(inner);
    var outer = new Uint8Array(96);
    outer.set(opad); outer.set(ih, 64);
    return sha256(outer);
  }

  function hex(bytes) {
    var s = "";
    for (var i = 0; i < bytes.length; i++) s += (bytes[i] < 16 ? "0" : "") + bytes[i].toString(16);
    return s;
  }

  function unhex(s) {
    var out = new Uint8Array(s.length / 2);
    for (var i = 0; i < out.length; i++) out[i] = parseInt(s.substr(i * 2, 2), 16);
    return out;
  }

  G.LumenCrypto = { sha256: sha256, hmac: hmac, hex: hex, unhex: unhex };

  // ------------------------------------------------------------ the page's rules, kept pure (tests/js/phone_ui.test.mjs)
  // The stored options ("lumen.o"). How you answer is "swipe" (the default) or "buttons", never both. Before 1.1.0
  // it was a switch: an old {swipe: false} means buttons, and anything else (on, missing, odd) becomes swipe.
  function migrateOpts(raw) {
    var o = raw && typeof raw === "object" && !Array.isArray(raw) ? raw : {};
    var out = { answer: "swipe", vibrate: true, hand: "right", large: false, awake: true };
    ["vibrate", "large", "awake"].forEach(function (k) { if (typeof o[k] === "boolean") out[k] = o[k]; });
    if (["left", "right", "both"].indexOf(o.hand) >= 0) out.hand = o.hand;
    out.answer = o.answer === "swipe" || o.answer === "buttons" ? o.answer : o.swipe === false ? "buttons" : "swipe";
    return out;
  }

  // the header: the deck's own name, on one line. Its folders are never shown or read out (a long AnKing path is
  // noise on a phone); Anki sends only the name, and an older Anki's full path is cut down to it here.
  function deckHeader(deck) {
    var parts = String(deck || "").split("::").filter(function (x) { return x; });
    var name = parts.length ? parts[parts.length - 1] : "";
    return { name: name, label: name };
  }

  // which controls a state shows. Swipe: the card answers, the swipe map sits where the buttons were (the four
  // buttons stay for screen readers and keyboards only). Buttons: the four buttons, and the card never moves.
  function controlsFor(s, answer) {
    var mode = (s && s.mode) || "elsewhere", side = s && s.side, review = mode === "review", swipe = answer !== "buttons";
    var view = review ? (side === "answer" ? (swipe ? "v-swipe" : "v-answer") : side === "question" ? "v-question" : "") :
      mode === "overview" ? "v-overview" : mode === "finale" ? "v-finale" : mode === "game" ? "v-game" : mode === "off" ? "" : "v-pick";
    var answering = review && side === "answer";
    return { view: view, srAnswers: answering && swipe, swipeable: answering && swipe, buttons: answering && !swipe };
  }

  // the answer side when the card isn't shown on the phone: say how to answer, in the mode you chose
  function answerHint(answer) {
    return answer === "buttons" ? "Press a button." : "Swipe the card: right Good, left Again, up Easy, down Hard.";
  }

  // a deck search result is its name only, unless another result has the same name: then it says which folder it's
  // in, as few folders up as tell them apart ("in Step 1" next to "in Step 2"). paths: each result's path, as names
  // from the top.
  function whereFor(paths) {
    var key = function (p, n) { return p.slice(Math.max(0, p.length - 1 - n)).join("::"); };
    return paths.map(function (p, i) {
      var parents = p.length - 1, n = 0;
      var clash = function (m) { return paths.some(function (q, j) { return j !== i && key(q, m) === key(p, m); }); };
      if (parents < 1 || !clash(0)) return "";
      while (n < parents && clash(n)) n++;
      return "in " + p.slice(p.length - 1 - n, -1).join(" › ");
    });
  }

  // a deck search: every word somewhere on the deck's path, and at least one in its own name (so "anking" finds AnKing,
  // not each deck inside it, while "step 1 cardio" still finds that Cardio)
  function searchHit(path, q) {
    var words = String(q || "").toLowerCase().split(/\s+/).filter(function (w) { return w; });
    if (!words.length) return true;
    var all = path.join(" ").toLowerCase(), own = String(path[path.length - 1] || "").toLowerCase();
    return words.every(function (w) { return all.indexOf(w) >= 0; }) && words.some(function (w) { return own.indexOf(w) >= 0; });
  }

  // the whole card at once: the least squeeze s (0 none, 1 the most) at which fits(s) is true, found in a few halvings;
  // -1 when even the most doesn't fit (the card keeps its full size and scrolls)
  function fitSearch(fits, steps) {
    if (fits(0)) return 0;
    if (!fits(1)) return -1;
    var lo = 0, hi = 1;
    for (var k = 0; k < (steps || 7); k++) { var mid = (lo + hi) / 2; if (fits(mid)) hi = mid; else lo = mid; }
    return hi;
  }

  // the tour's pages for this phone: the way you answer picks Swipe or Press, and the Home Screen page only shows in a
  // browser tab (an icon on the Home Screen is already there)
  function tourPages(answer, standalone) {
    return ["tap", answer === "buttons" ? "buttons" : "swipe", "undo", "top"].concat(standalone ? [] : ["home"]);
  }

  // a phone's first connection: null shows the tour, or the list of what to mark as seen instead. seen: what this
  // phone's storage remembers ({tour, coach, tip})
  function tourSkips(seen, ios, standalone) {
    if (seen.tour) return [];
    // a phone that used the remote before the tour came along knows it already
    if (seen.coach || seen.tip) return ["lumen.tour"];
    // an iPhone's Home Screen icon has storage of its own, so it can't see what Safari saw; but the icon is made from
    // the Safari tab, which showed the tour (and the first-answer guide) when it connected
    if (ios && standalone) return ["lumen.tour", "lumen.coach", "lumen.tip"];
    return null;
  }

  G.LumenPhone = { migrateOpts: migrateOpts, deckHeader: deckHeader, controlsFor: controlsFor, answerHint: answerHint, whereFor: whereFor,
    fitSearch: fitSearch, tourPages: tourPages, tourSkips: tourSkips, searchHit: searchHit };
  if (typeof document === "undefined") return;   // loaded by the tests in node: crypto and the rules only

  // ------------------------------------------------------------ small helpers
  var $ = function (id) { return document.getElementById(id); };
  var reduced = function () { return G.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches; };
  var IOS = /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);

  function store(key, val) {
    try {
      if (val === undefined) return JSON.parse(localStorage.getItem(key) || "null");
      if (val === null) localStorage.removeItem(key);
      else localStorage.setItem(key, JSON.stringify(val));
    } catch (e) { /* private mode: this run only */ }
    return null;
  }

  function rand(n) {
    var b = new Uint8Array(n);
    crypto.getRandomValues(b);
    return hex(b);
  }

  function label() {
    var ua = navigator.userAgent, dev = "";
    if (/iPad/.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1)) dev = "iPad";
    else if (/iPhone/.test(ua)) dev = "iPhone";
    else if (/Android/.test(ua)) dev = "Android";
    if (!dev) return "A phone";
    var br = /SamsungBrowser/.test(ua) ? "Samsung" : /EdgiOS|EdgA|Edg\//.test(ua) ? "Edge" : /FxiOS|Firefox/.test(ua) ? "Firefox"
      : /CriOS|Chrome/.test(ua) ? "Chrome" : /Safari/.test(ua) ? "Safari" : "";
    return br ? dev + " " + br : dev;
  }

  var opts = migrateOpts(store("lumen.o"));
  store("lumen.o", opts);   // (an old {swipe: ...} is written back in the new shape once)
  var sess = store("lumen.s");      // {sid, k}: this run's session
  var rem = store("lumen.r");       // {sid, k}: a remembered phone (only after "Remember")
  var device = store("lumen.d");
  if (!device) { device = rand(16); store("lumen.d", device); }
  var lastSeq = 0;
  var state = null, stateSeq = null;

  // ------------------------------------------------------------ talking to Anki
  function nextSeq() {
    lastSeq = Math.max(Date.now() * 1000, lastSeq + 1);
    return lastSeq;
  }

  function timeoutFetch(url, init, ms) {
    var ctl = typeof AbortController !== "undefined" ? new AbortController() : null;
    if (ctl) init.signal = ctl.signal;
    var timer = setTimeout(function () { if (ctl) ctl.abort(); }, ms);
    return fetch(url, init).then(function (r) { clearTimeout(timer); return r; },
      function (e) { clearTimeout(timer); throw e; });
  }

  // a signed request: the response itself (signedJSON reads it as JSON)
  function signedFetch(method, path, body, ms) {
    if (!sess) return Promise.reject({ status: 401 });
    var raw = body === undefined ? "" : JSON.stringify(body);
    function once() {
      var seq = String(nextSeq());
      var sig = hex(hmac(unhex(sess.k), utf8(method + "|" + path + "|" + seq + "|" + raw)));
      var init = { method: method, cache: "no-store", credentials: "omit",
        headers: { "X-Lumen-Sid": sess.sid, "X-Lumen-Seq": seq, "X-Lumen-Sig": sig } };
      if (method === "POST") { init.body = raw; init.headers["Content-Type"] = "application/json"; }
      return timeoutFetch(path, init, ms || 8000);
    }
    return once().then(function (r) {
      // two requests can arrive out of order: try once more with a fresh number
      return r.status === 401 ? once() : r;
    }).then(function (r) {
      if (!r.ok) throw { status: r.status };
      return r;
    });
  }

  function signed(method, path, body, ms) {
    return signedFetch(method, path, body, ms).then(function (r) { return r.json(); });
  }

  function post(path, body) {
    return timeoutFetch(path, { method: "POST", cache: "no-store", credentials: "omit",
      headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }, 8000)
      .then(function (r) { if (!r.ok) throw { status: r.status }; return r.json(); });
  }

  function hello() {
    return timeoutFetch("/api/hello", { cache: "no-store", credentials: "omit" }, 8000)
      .then(function (r) { if (!r.ok) throw { status: r.status }; return r.json(); })
      .then(function (j) { return j.c; });
  }

  // A phone on the code screen is part way through joining, and the Phone remote window on the computer stays open
  // for it (the code is on it). Anki can tell only from a challenge it was asked for: one when the code screen
  // shows, then one every 25 s while the code is in use (until a minute and a half after the last tap or letter).
  // Pairing uses the latest one, so it costs no extra request.
  var join = { c: "", at: 0, used: 0, timer: 0 };
  function joining() {
    clearTimeout(join.timer);
    join.timer = 0;
    if ($("s-code").hidden || document.hidden || Date.now() - join.used > 90000) return;
    if (!join.c || Date.now() - join.at > 24000) {
      hello().then(function (c) { join.c = c; join.at = Date.now(); }, function () { /* the next round asks again */ });
    }
    join.timer = setTimeout(joining, 25000);
  }
  function codeUsed() {
    join.used = Date.now();
    if (!join.timer) joining();
  }

  function pair(secret) {
    var held = join.c && Date.now() - join.at < 45000 ? join.c : "";   // (Anki keeps a challenge 60 s)
    join.c = "";
    return (held ? Promise.resolve(held) : hello()).then(function (c) {
      return post("/api/pair", { c: c, proof: hex(hmac(secret, "pair|" + c)), device: device, label: label() })
        .then(function (j) {
          sess = { sid: j.sid, k: hex(hmac(secret, "session|" + j.sid + "|" + c)) };
          store("lumen.s", sess);
          return j;
        });
    });
  }

  function resume() {
    if (!rem) return Promise.reject({ status: 401 });
    return hello().then(function (c) {
      var rk = unhex(rem.k);
      return post("/api/resume", { c: c, sid: rem.sid, proof: hex(hmac(rk, "resume|" + c)), device: device, label: label() })
        .then(function (j) {
          sess = { sid: j.sid, k: hex(hmac(rk, "session|" + j.sid + "|" + c)) };
          store("lumen.s", sess);
          return j;
        });
    });
  }

  // ------------------------------------------------------------ screens
  var screens = ["s-connecting", "s-code", "s-lost", "s-remote"];
  function show(id) {
    screens.forEach(function (s) { $(s).hidden = s !== id; });
    document.body.dataset.screen = id;
    if (id === "s-code") { join.used = Date.now(); joining(); }
  }

  function say(text) {
    var el = $("say");
    el.textContent = "";
    setTimeout(function () { el.textContent = text; }, 30);
  }

  function lost(msg, withCode) {
    stopPolling();
    $("lost-msg").textContent = msg;
    $("lost-code").hidden = !withCode;
    show("s-lost");
    setConn("off");
  }

  var conn = "wait";
  function setConn(how) {   // on | wait | off
    conn = how;
    var d = $("dot"), c = $("conn");
    d.classList.toggle("on", how === "on");
    d.classList.toggle("warn", how === "wait");
    c.textContent = how === "on" ? "Connected" : how === "wait" ? "Connecting" : "Offline";
    c.className = how === "on" ? "conn sr" : how === "off" ? "conn off" : "conn";   // connected: the green dot says it
    deckLabel();
  }

  // the deck button's spoken label: the deck's name, the connection, how many left
  var headLabel = "";
  function deckLabel() {
    var btn = $("deck-btn");
    if (!btn) return;
    btn.setAttribute("aria-label", [headLabel || "Lumen remote", $("conn").textContent, $("prog").textContent.replace(" · ", ", ")]
      .filter(function (x) { return x; }).join(". "));
  }
  function online() { return conn === "on"; }

  var bannerTimer = 0;
  function banner(text, ms, action) {
    var b = $("banner");
    if (text) { $("banner-text").textContent = text; $("banner-act").hidden = !action; }
    notice(b, !!text);
    clearTimeout(bannerTimer);
    if (text && ms) bannerTimer = setTimeout(function () { notice(b, false); }, ms);
  }
  function bannerText() { return $("banner").hidden ? "" : $("banner-text").textContent; }

  // a glass message: it materializes when it comes, and goes back the way it came
  function notice(el, on) {
    var shown = !el.hidden && !(el._mat && el._mat.to === 0);
    if (on !== shown) materialize(el, on);
  }

  // ------------------------------------------------------------ the long poll
  var polling = false, failures = 0, lastReply = Date.now(), pollTimer = 0, pollGen = 0;
  var BACKOFF = [500, 1000, 2000, 4000, 10000];

  function stopPolling() {
    polling = false;
    pollGen++;
    clearTimeout(pollTimer);
  }

  function startPolling() {
    stopPolling();
    polling = true;
    poll(pollGen);
  }

  function poll(gen) {
    if (!polling || gen !== pollGen) return;
    var path = "/api/state" + (stateSeq !== null ? "?since=" + stateSeq : "");
    signed("GET", path, undefined, 30000).then(function (j) {
      if (gen !== pollGen) return;
      failures = 0;
      lastReply = Date.now();
      refreshDone();
      if (j.mode === "off") {
        setConn("off");
        render(j);
        banner("Remote turned off in Anki.");
        stateSeq = null;
        pollTimer = setTimeout(function () { poll(gen); }, 10000);
        return;
      }
      setConn("on");
      if (!$("banner-act").hidden || bannerText() === "Remote turned off in Anki.") banner("");
      stateSeq = j.seq;
      render(j);
      poll(gen);
    }, function (e) {
      if (gen !== pollGen) return;
      if (e && e.status === 401) return reconnect();
      failures++;
      if (Date.now() - lastReply > 15000) {
        setConn("off");
        refreshDone();
        banner("Can't reach Anki. Is the remote still on, and are you on the same Wi-Fi?", 0, true);
      } else setConn("wait");
      var base = BACKOFF[Math.min(failures - 1, BACKOFF.length - 1)];
      pollTimer = setTimeout(function () { poll(gen); }, base * (0.75 + Math.random() * 0.5));
    });
  }

  function reconnect() {
    sess = null;
    store("lumen.s", null);
    stopPolling();
    if (rem) {
      return resume().then(function () { setConn("on"); startPolling(); }, function (e) {
        if (e && e.status === 401) { rem = null; store("lumen.r", null); }
        lost(e && e.status === 401 ? "This phone isn't connected anymore. Scan the code in Anki again."
          : "Can't reach Anki. Is the remote still on, and are you on the same Wi-Fi?", true);
        if (!(e && e.status === 401)) pollTimer = setTimeout(reconnect, 10000);
      });
    }
    lost("This phone isn't connected anymore. Scan the code in Anki again.", true);
  }

  // pull to refresh, the Reconnect button, coming back to the tab: ask again now
  var refreshing = false;
  function refresh() {
    if (!sess) return;
    refreshing = true;
    $("ptr").classList.add("spin");
    failures = 0;
    lastReply = Date.now();
    setConn("wait");
    stateSeq = null;
    startPolling();
    if (sheets.decks && sheets.decks.isOpen()) loadDecks();
    setTimeout(refreshDone, 6000);
  }
  function refreshDone() {
    if (!refreshing) return;
    refreshing = false;
    $("ptr").classList.remove("spin");
    settlePtr();
  }

  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "visible" && polling) { failures = 0; startPolling(); }
    if (document.visibilityState === "visible") joining();
    wake();
  });

  // ------------------------------------------------------------ the card's html (cleaned by Anki, checked again here)
  var TAGS = { B: 1, STRONG: 1, I: 1, EM: 1, U: 1, S: 1, SUB: 1, SUP: 1, BR: 1, P: 1, DIV: 1, SPAN: 1, UL: 1, OL: 1, LI: 1,
    TABLE: 1, THEAD: 1, TBODY: 1, TFOOT: 1, TR: 1, TD: 1, TH: 1, HR: 1, BLOCKQUOTE: 1, PRE: 1, CODE: 1, H1: 1, H2: 1, H3: 1,
    H4: 1, SMALL: 1, MARK: 1, RUBY: 1, RT: 1, RP: 1, IMG: 1 };
  var CLASSES = { "cloze": 1, "cloze-inactive": 1 };

  function scrub(node) {
    var kids = Array.prototype.slice.call(node.childNodes);
    kids.forEach(function (k) {
      if (k.nodeType === 3) return;
      if (k.nodeType !== 1 || !TAGS[k.nodeName]) { node.removeChild(k); return; }
      Array.prototype.slice.call(k.attributes).forEach(function (a) {
        var n = a.name.toLowerCase(), keep = false;
        if (n === "class") {
          var cls = a.value.split(/\s+/).filter(function (c) { return CLASSES[c]; });
          if (cls.length) { k.setAttribute("class", cls.join(" ")); keep = true; }
        } else if ((n === "colspan" || n === "rowspan") && /^[0-9]{1,2}$/.test(a.value)) keep = true;
        else if (n === "data-i" && k.nodeName === "IMG" && /^[0-9]{1,2}$/.test(a.value)) keep = true;
        else if (n === "alt" && k.nodeName === "IMG") keep = true;
        if (!keep) k.removeAttribute(a.name);
      });
      scrub(k);
    });
  }

  // a 1 by 1 clear picture: a sized box holds its place with it until the real one comes
  var BLANK = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7";

  // sizes: [w, h] for each picture the card numbers (Anki reads them from the files' first bytes), so each box has
  // its final shape before its picture arrives and the card is fitted once
  function setHTML(el, html, sizes) {
    el.textContent = "";
    if (!html) return;
    // DOMParser makes an inert document: nothing in it runs or loads
    var doc = new DOMParser().parseFromString("<!doctype html><body>" + html, "text/html");
    scrub(doc.body);
    while (doc.body.firstChild) el.appendChild(document.adoptNode(doc.body.firstChild));
    Array.prototype.slice.call(el.querySelectorAll("img")).forEach(function (img) {
      var i = img.getAttribute("data-i");
      var box = document.createElement("span");
      box.className = "pic";
      img.parentNode.replaceChild(box, img);
      box.appendChild(img);
      if (i === null) { box.className = "pic fail"; return; }
      box.dataset.i = i;
      var sz = sizes && sizes[+i];
      if (sz && sz.length === 2 && sz[0] > 0 && sz[1] > 0) {
        box.classList.add("sized");
        img.style.setProperty("--w", Math.min(sz[0], 4000) + "px");
        img.style.setProperty("--ar", (sz[0] / sz[1]).toFixed(5));
        img.src = BLANK;
      }
      queuePic(box);
    });
  }

  // pictures: all of the card's, one at a time in order (the card is meant to be seen whole), each request signed
  var pics = { cid: null, urls: {}, queue: [], busy: false };
  function resetPics(cid) {
    if (pics.cid === cid) return;
    Object.keys(pics.urls).forEach(function (k) { try { URL.revokeObjectURL(pics.urls[k]); } catch (e) { /* ignore */ } });
    pics = { cid: cid, urls: {}, queue: [], busy: false };
  }
  // a picture landed: its box takes the shape the picture really has, and if that changed the card's height the card
  // is fitted again (one that came without a size; or a photo whose size was read before its turn, which the browser
  // makes upright)
  function landed(box) {
    var img = box.querySelector("img"), nw = img.naturalWidth, nh = img.naturalHeight;
    if (!/^blob:/.test(img.src)) return;   // (the clear placeholder, not the picture)
    box.classList.add("done");
    if (!(nw > 0 && nh > 0)) return;
    var ar = nw / nh, was = parseFloat(img.style.getPropertyValue("--ar"));
    if (box.classList.contains("sized") && Math.abs(ar / was - 1) < 0.01) return;
    box.classList.add("sized");
    img.style.setProperty("--w", Math.min(nw, 4000) + "px");
    img.style.setProperty("--ar", ar.toFixed(5));
    refit();
  }
  function queuePic(box) {
    var i = box.dataset.i, img = box.querySelector("img");
    if (pics.urls[i]) { img.onload = function () { landed(box); }; img.src = pics.urls[i]; return; }
    pics.queue.push(box);
    nextPic();
  }
  function nextPic() {
    if (pics.busy || !pics.queue.length) return;
    var box = pics.queue.shift(), cid = pics.cid, i = box.dataset.i;
    if (!cid || !box.isConnected) { nextPic(); return; }
    if (pics.urls[i]) { queuePic(box); nextPic(); return; }
    pics.busy = true;
    signedFetch("GET", "/api/media?c=" + cid + "&i=" + i, undefined, 15000).then(function (r) { return r.blob(); }).then(function (b) {
      pics.busy = false;
      if (pics.cid !== cid) return nextPic();
      var url = URL.createObjectURL(b), img = box.querySelector("img");
      pics.urls[i] = url;
      img.onload = function () { landed(box); };
      img.onerror = function () { box.classList.add("fail"); };
      img.src = url;
      nextPic();
    }, function () {
      pics.busy = false;
      box.classList.add("fail");
      nextPic();
    });
  }

  // ------------------------------------------------------------ drawing the state
  var NAMES = ["Again", "Hard", "Good", "Easy"];
  var KEYS = ["again", "hard", "good", "easy"];
  var UNITS = { s: "seconds", m: "minutes", h: "hours", d: "days", mo: "months", y: "years" };

  function spoken(lbl) {
    var m = /^(<|>)?\s*([\d.,]+)\s*(mo|s|m|h|d|y)$/.exec(lbl || "");
    if (!m) return lbl || "";
    var n = m[2], unit = UNITS[m[3]];
    if (n === "1") unit = unit.replace(/s$/, "");
    return (m[1] === "<" ? "less than " : m[1] === ">" ? "more than " : "") + n + " " + unit;
  }

  // the handle at the bottom shows in portrait; in landscape there's room for a Decks button instead
  function handleShown() { var h = $("handle"); return !!(h && h.offsetParent !== null); }

  function render(s) {
    var prev = state;
    state = s;
    // between two cards Anki has no side for a moment: keep what's on screen until the next card is there
    if (s.mode === "review" && !s.side && prev && prev.mode === "review") return;
    var mode = s.mode || "elsewhere";
    show("s-remote");
    document.body.dataset.mode = mode;
    document.body.dataset.side = s.side || "";
    var review = mode === "review";
    var plan = controlsFor(s, opts.answer);
    ["v-question", "v-answer", "v-swipe", "v-overview", "v-finale", "v-game", "v-pick"].forEach(function (v) {
      $(v).hidden = !(v === plan.view || (v === "v-answer" && plan.srAnswers));
    });
    // the header, where am I: the deck's own name on one line, how many left below it
    var hd = deckHeader(s.deck);
    $("deck-name").textContent = hd.name || "Lumen remote";
    headLabel = hd.label;
    var p = s.progress;
    $("prog").textContent = review && p ? p.left + " left" + (p.done ? " · " + p.done + " done" : "") : "";
    deckLabel();
    // the small buttons beside the big ones
    $("undo").hidden = !(review && s.canUndo);
    $("pause").hidden = !review;
    $("audio").hidden = !(review && s.audio);
    $("decks-side").hidden = !((mode === "overview" || mode === "finale") && !handleShown());
    notice($("modal"), !!s.modal);
    var anySide = ["undo", "pause", "audio", "decks-side"].some(function (id) { return !$(id).hidden; });
    $("controls").classList.toggle("noside", !anySide);
    // the card's own text is on the phone: the answer buttons make room for it (phone.css body.has-card)
    document.body.classList.toggle("has-card", review && !!s.card);
    for (var i = 0; i < 4; i++) {
      var b = $("e" + (i + 1)), lab = s.labels ? s.labels[i] : "";
      b.querySelector(".lbl").textContent = lab || "";
      b.setAttribute("aria-label", NAMES[i] + (lab ? ", " + spoken(lab) : ""));
      $("sm" + (i + 1)).querySelector(".lbl").textContent = lab || "";
    }
    // the card
    var newCard = !prev || prev.cid !== s.cid || prev.mode !== mode;
    drawCard(s, prev);
    var swipeable = plan.swipeable;
    document.body.classList.toggle("swipeable", swipeable);
    size = null;
    checkScroll();
    if (newCard) $("card-body").scrollTop = 0;
    // a card that flew out comes back as the next one
    if (fly.out && (newCard || s.side !== "answer" || !review)) cardEnter();
    else if (!review && (pos.x || pos.y)) resetCard();
    if (swipeable && !store("lumen.coach")) setTimeout(openCoach, 250);
    if (!(review && s.side === "answer")) closeCoach();
    wake();
    // one polite announcement for what changed, never the card text itself
    if (prev) {
      if (prev.mode !== mode) {
        say(review ? "Reviewing" : mode === "overview" ? "Study page" : mode === "finale" ? "Deck finished"
          : mode === "game" ? "Game open" : mode === "off" ? "Remote turned off" : "Not studying");
      } else if (review && prev.cid !== s.cid) say("Next card");
      else if (review && prev.side !== s.side && s.side === "answer") say("Answer shown");
    }
  }

  function setEmpty(kicker, title, sub) {
    $("empty").hidden = false;
    $("empty-kicker").textContent = kicker || "";
    $("empty-title").textContent = title || "";
    $("empty-sub").textContent = sub || "";
  }

  function drawCard(s) {
    var mode = s.mode, card = s.card, review = mode === "review";
    var key = JSON.stringify([s.mode, s.side, s.cid, card || null, s.deck || "", s.due || null, opts.answer]);
    if ($("card").dataset.key === key) return;
    $("card").dataset.key = key;
    $("due").hidden = true;
    $("divider").hidden = true;
    $("face-a").hidden = true;
    $("face-q").hidden = true;
    $("face-q").classList.remove("dim");
    $("empty").hidden = true;
    if (review && card) {
      resetPics(s.cid);
      var solo = s.side === "answer" && card.solo, sizes = Array.isArray(card.sz) ? card.sz : null;
      $("face-q").hidden = solo;
      if (!solo) setHTML($("face-q"), card.q, sizes);
      if (s.side === "answer") {
        $("face-a").hidden = false;
        setHTML($("face-a"), card.a, sizes);
        if (!solo) { $("divider").hidden = false; $("face-q").classList.add("dim"); }
      }
      if (!card.q && !card.a) setEmpty("", "This card has no text", "Look at the computer.");
      fitCard();
      return;
    }
    resetPics(null);
    fitCard();
    var leaf = String(s.deck || "").split("::").pop();
    if (review) {
      if (s.side === "answer") setEmpty("Answer", "How did it go?", answerHint(opts.answer));
      else setEmpty("Question", "Tap to show the answer", "To read cards here, turn on Show the card on my phone in Anki.");
    } else if (mode === "overview") {
      setEmpty("Ready to study", leaf || "This deck", "");
      if (s.due) {
        $("due").hidden = false;
        $("due-new").textContent = s.due[0]; $("due-lrn").textContent = s.due[1]; $("due-rev").textContent = s.due[2];
        if (!s.due[0] && !s.due[1] && !s.due[2]) { $("due").hidden = true; $("empty-sub").textContent = "Nothing due in this deck right now."; }
      }
    } else if (mode === "finale") setEmpty("Done", "Deck finished. Nice work.", "Choose another deck here, or show the deck list in Anki.");
    else if (mode === "game") setEmpty("", "A game is open in Anki.", "");
    else if (mode === "off") setEmpty("", "Remote turned off in Anki.", "Turn it on again in Anki: Tools, Lumen, Phone remote.");
    else setEmpty("", "Open a deck to start", "Choose one here, or open one in Anki.");
  }

  // ------------------------------------------------------------ the whole card at once
  // A card that runs past its box shrinks, text and pictures together, just enough to show whole: the text to 74%
  // of its size at most (14px for a card's text at the usual size, so it stays easy to read; the question above an
  // answer never goes under 13px), each picture down to about a third of the card but never under 74% of its size
  // on an upright phone either (a tall picture, like a screenshot of a table, would be too small to read). It's measured
  // before the card is painted, so nothing visibly resizes. A card too long even then keeps its full size and
  // scrolls. (Not while the card makes room for the first-time guide: that's a moment, and it grows back.)
  var FIT_MIN = 0.74;
  function fitCard() {
    var body = $("card-body"), card = $("card");
    if (lift || morphA) return;
    body.style.removeProperty("--fit");
    body.style.removeProperty("--pic-max");
    card.classList.remove("fitted");
    var room = body.clientHeight;
    if ((($("face-q").hidden && $("face-a").hidden)) || !room) { checkScroll(); return; }
    picFloors();
    var pmin = Math.max(96, room * 0.32);
    function at(sq) {
      if (sq > 0) {
        body.style.setProperty("--fit", (1 - sq * (1 - FIT_MIN)).toFixed(4));
        body.style.setProperty("--pic-max", Math.round(room - sq * (room - pmin)) + "px");
      } else { body.style.removeProperty("--fit"); body.style.removeProperty("--pic-max"); }
      return body.scrollHeight <= room + 1;
    }
    var sq = fitSearch(at);
    if (sq <= 0) at(0);
    else { at(sq); card.classList.add("fitted"); }
    checkScroll();
  }
  // each sized picture's least height while the card is fitted (--pf): 74% of the height it has at full size across
  // an upright phone's card (a phone on its side or a tablet shows it bigger than that, and may shrink it more)
  var PIC_REF = 320;
  function picFloors() {
    Array.prototype.slice.call($("card-body").querySelectorAll(".face:not([hidden]) .pic.sized img")).forEach(function (img) {
      var ar = parseFloat(img.style.getPropertyValue("--ar")), w = parseFloat(img.style.getPropertyValue("--w"));
      var full = Math.min(img.parentNode.clientWidth || w, w, PIC_REF) / ar;
      if (full > 0 && isFinite(full)) img.style.setProperty("--pf", Math.round(full * FIT_MIN) + "px");
    });
  }
  var refitAt = 0;
  function refit() {   // (several pictures landing in a row: one fit, on the next frame)
    if (refitAt) return;
    refitAt = requestAnimationFrame(function () { refitAt = 0; fitCard(); });
  }

  // a card longer than its box scrolls up and down, so its vertical swipes scroll instead
  function checkScroll() {
    var body = $("card-body");
    // (not while it makes room for the guide: up and down stay swipes for the lesson, the rest of the text waits)
    var scrolls = !lift && body.scrollHeight > body.clientHeight + 4;
    $("card").classList.toggle("scrolls", scrolls);
    document.body.classList.toggle("noy", scrolls);
    moreBelow();
  }
  // scroll edges: a soft fade at the top or bottom while there's more card that way
  function moreBelow() {
    var body = $("card-body"), card = $("card");
    card.classList.toggle("more", body.scrollHeight - body.scrollTop - body.clientHeight > 6);
    card.classList.toggle("above", body.scrollTop > 6);
    // a card that scrolls still swipes up and down from its ends: down at the top (Hard), up at the end (Easy)
    document.body.classList.toggle("at-top", body.scrollTop <= 1);
    document.body.classList.toggle("at-end", body.scrollHeight - body.scrollTop - body.clientHeight <= 1);
  }
  function listEdges() {
    var l = $("decks-list");
    l.classList.toggle("above", l.scrollTop > 4);
    l.classList.toggle("more", l.scrollHeight - l.scrollTop - l.clientHeight > 4);
  }
  G.addEventListener("resize", function () {
    viewport();
    if (KB.up) return;   // the keyboard: the remote behind the field keeps its layout (see viewport)
    size = null;
    fitText();
    if (lift && !coachA && !$("coach").hidden && !$("coach")._closing) { lift = null; coachLift($("coach")._y || 0); }   // the guide's room, measured again
    if (state) render(state);
    fitCard();
    tourMeasure();
  });

  // ------------------------------------------------------------ the on-screen keyboard
  // Text fields (the code, deck search) sit in a panel or a sheet. When the keyboard comes up the page stays put and
  // only the visible area (visualViewport) gets shorter: the sheet rides on the keyboard with its field in view, the
  // code panel centres in what's left, and the remote behind keeps the height it had, so nothing reflows or jumps.
  // A browser that shortens the page itself instead (older Android) gives the same numbers, read the same way.
  var KB = { up: false, appH: 0 };
  function isField(el) {
    return !!el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName)) &&
      !/^(checkbox|radio|button|submit|reset|range|color|file)$/.test(el.type || "");
  }
  function viewport() {
    var vv = G.visualViewport, de = document.documentElement;
    var lh = de.clientHeight || innerHeight, h = lh, top = 0;
    if (vv && !(vv.scale > 1.01)) { h = vv.height; top = Math.max(0, vv.offsetTop); }   // (pinched in: not a keyboard)
    var kb = Math.max(0, Math.round(lh - h - top));
    var up = isField(document.activeElement) && (kb > 80 || (KB.appH > 0 && KB.appH - (h + top) > 120));
    if (!up || !KB.appH) {
      // the screen's own size, without a keyboard: what the layout is chosen by (html.sz-*), so a keyboard that
      // shortens the page never flips the remote behind it into another layout
      var w = de.clientWidth || innerWidth, land = w > lh;
      KB.appH = Math.round(lh);
      de.classList.toggle("sz-land", land && lh <= 560);
      de.classList.toggle("sz-short", !land && lh <= 620);
      de.classList.toggle("sz-mid", !land && lh <= 760);
      de.classList.toggle("sz-big", w >= 700 && lh >= 700);
      de.style.setProperty("--app-u", (KB.appH / 100).toFixed(2) + "px");
    }
    de.style.setProperty("--vv-h", Math.round(h) + "px");
    de.style.setProperty("--vv-top", Math.round(top) + "px");
    de.style.setProperty("--kb", (up ? kb : 0) + "px");
    de.style.setProperty("--app-h", KB.appH + "px");
    if (up !== KB.up) { KB.up = up; de.classList.toggle("kb", up); }
    if (up) keepInView(document.activeElement);
  }
  // the focused field stays in sight: its own list or panel scrolls it into the visible area (never the page)
  function keepInView(el) {
    var vv = G.visualViewport, top = vv ? Math.max(0, vv.offsetTop) : 0, bottom = top + (vv ? vv.height : innerHeight);
    var r = el.getBoundingClientRect(), pad = 12, box = el.parentElement;
    while (box && box !== document.body && !(box.scrollHeight > box.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(box).overflowY))) box = box.parentElement;
    if (!box || box === document.body) return;
    if (r.bottom > bottom - pad) box.scrollTop += r.bottom - (bottom - pad);
    else if (r.top < top + pad) box.scrollTop -= (top + pad) - r.top;
  }
  function initViewport() {
    var vv = G.visualViewport;
    if (vv) { vv.addEventListener("resize", viewport); vv.addEventListener("scroll", viewport); }
    document.addEventListener("focusin", function (e) {
      if (!isField(e.target)) return;
      viewport();
      setTimeout(viewport, 350);   // (the keyboard is still on its way up: once more when it's there)
    });
    document.addEventListener("focusout", function () {
      setTimeout(function () {
        viewport();
        // iOS can leave the page scrolled after the keyboard goes: put it back where it belongs
        if (!KB.up && (G.scrollY || document.documentElement.scrollTop)) G.scrollTo(0, 0);
      }, 60);
    });
    viewport();
  }

  // ------------------------------------------------------------ keep the screen on while studying
  var lock = null;
  function wake() {
    var want = opts.awake && state && state.mode === "review" && document.visibilityState === "visible";
    if (!navigator.wakeLock) return;
    if (want && !lock) {
      navigator.wakeLock.request("screen").then(function (l) {
        lock = l;
        l.addEventListener("release", function () { lock = null; });
      }, function () { /* refused: the screen locks as usual */ });
    } else if (!want && lock) {
      lock.release().catch(function () {});
      lock = null;
    }
  }

  // ------------------------------------------------------------ buttons: press on down, send on up
  var lockUntil = 0;

  // haptics only where they mean something: an answer leaving, a swipe arming, a deck chosen, "Not sent"
  function buzz(pattern) {
    if (opts.vibrate && navigator.vibrate) { try { navigator.vibrate(pattern); } catch (e) { /* ignore */ } }
  }

  function flash(btn, ok) {
    requestAnimationFrame(function () {   // the mark and the buzz land on the same frame
      if (ok) {
        btn.classList.remove("ok"); void btn.offsetWidth; btn.classList.add("ok");
        setTimeout(function () { btn.classList.remove("ok"); }, 180);
      } else {
        btn.classList.add("bad");
        buzz([30, 40, 30]);
        setTimeout(function () { btn.classList.remove("bad"); }, 1500);
      }
    });
  }

  // quiet: no glow (an answer's card flying out already said it)
  function command(cmd, extra, btn, quiet) {
    var now = Date.now();
    if (now < lockUntil) return Promise.resolve(null);
    lockUntil = now + 300;
    if (!sess || !polling || !online()) {   // never queue while offline
      if (btn) flash(btn, false);
      return Promise.resolve(null);
    }
    var body = Object.assign({ id: rand(8), cmd: cmd }, extra || {});
    if (state && state.cid && ["show_answer", "answer"].indexOf(cmd) >= 0) body.cid = state.cid;
    return signed("POST", "/api/cmd", body).then(function (j) {
      if (j.ok) {
        if (btn && !quiet) flash(btn, true);
        notice($("modal"), false);
      } else if (j.why === "stale_card") {
        /* the card moved on: the next state shows the new one */
      } else if (j.why === "modal") {
        notice($("modal"), true);
        if (btn) flash(btn, false);
      } else if (btn) flash(btn, false);
      return j;
    }, function (e) {
      if (btn) flash(btn, false);
      if (e && e.status === 401) reconnect();
      return null;
    });
  }

  // the one button being pressed: a sheet that starts to move under the finger cancels it
  var pressing = null;
  function cancelPress() { if (pressing) pressing(); }

  function pressable(btn, fire) {
    var down = null;
    function cancel() { down = null; btn.classList.remove("down"); if (pressing === cancel) pressing = null; }
    btn.addEventListener("pointerdown", function (e) {
      if (e.button !== undefined && e.button !== 0) return;
      down = { x: e.clientX, y: e.clientY, id: e.pointerId };
      pressing = cancel;
      btn.classList.add("down");
      try { btn.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }
    });
    btn.addEventListener("pointermove", function (e) {
      if (!down || e.pointerId !== down.id) return;
      var r = btn.getBoundingClientRect(), slop = 10;
      var inside = e.clientX >= r.left - slop && e.clientX <= r.right + slop && e.clientY >= r.top - slop && e.clientY <= r.bottom + slop;
      btn.classList.toggle("down", inside);   // drag away to cancel, back to take it again
    });
    function end(e, send) {
      if (!down || e.pointerId !== down.id) return;
      var go = send && btn.classList.contains("down");
      cancel();
      if (go) fire(btn);
    }
    btn.addEventListener("pointerup", function (e) { end(e, true); });
    btn.addEventListener("pointercancel", function (e) { end(e, false); });
    btn.addEventListener("click", function (e) {
      if (e.detail === 0) fire(btn);   // keyboard and screen readers
      e.preventDefault();
    });
  }

  function showAnswer(btn) { command("show_answer", null, btn, true); }

  // a button answer gets what a swipe gets: the card leaves its way, one tick, "Good" with Undo
  function answer(ease, btn) {
    if (!state || state.mode !== "review" || state.side !== "answer") return;
    var b = btn || $("e" + ease);
    if (!online()) { flash(b, false); return; }
    if (Date.now() < lockUntil) return;
    closeCoach();
    flyOut(ease, 0, 0);
    command("answer", { ease: ease }, b, true).then(function (j) {
      if (!j || !j.ok) cardBack();
      else toast(NAMES[ease - 1]);
    });
  }

  function undo(btn) {
    hideToast();
    command("undo", null, btn).then(function (j) { if (j && j.ok) toast("Undone", true); });
  }

  // ------------------------------------------------------------ the toast ("Good", with Undo)
  var toastTimer = 0;
  function toast(text, noUndo) {
    $("toast-text").textContent = text;
    $("toast-undo").hidden = !!noUndo;
    materialize($("toast"), true);
    clearTimeout(toastTimer);
    toastTimer = setTimeout(hideToast, noUndo ? 1600 : 3500);
  }
  function hideToast() { clearTimeout(toastTimer); if (!$("toast").hidden) materialize($("toast"), false); }

  // ------------------------------------------------------------ springs (critically damped by default)
  // Apple's two numbers: damping (1 = no overshoot) and response (seconds). Each axis is its own spring, all
  // stepped on one display frame; a spring starts from where the thing is now, with the speed it has now.
  function springs(from, to, v0, damping, response, onFrame, onDone, eps) {
    var k = Math.pow(2 * Math.PI / response, 2), c = 4 * Math.PI * damping / response;
    var x = from.slice(), v = (v0 || []).slice(), n = x.length, last = 0, live = true, tol = eps || 0.3;
    for (var i = 0; i < n; i++) v[i] = v[i] || 0;
    function step(now) {
      if (!live) return;
      var dt = last ? Math.min(0.064, (now - last) / 1000) : 1 / 60;
      last = now;
      var done = true;
      for (var j = 0; j < n; j++) {
        for (var s = 0; s < 8; s++) {   // a few small steps per frame keep it stable
          var a = -k * (x[j] - to[j]) - c * v[j];
          v[j] += a * dt / 8; x[j] += v[j] * dt / 8;
        }
        if (Math.abs(x[j] - to[j]) > tol || Math.abs(v[j]) > tol * 6) done = false;
      }
      if (done) { live = false; onFrame(to.slice(), to.map(function () { return 0; })); if (onDone) onDone(); return; }
      onFrame(x, v);
      requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
    return { stop: function () { live = false; }, value: function () { return x; }, velocity: function () { return v; } };
  }
  function spring(from, to, v0, damping, response, onFrame, onDone, eps) {
    return springs([from], [to], [v0 || 0], damping, response, function (x, v) { onFrame(x[0], v[0]); }, onDone, eps);
  }
  // where a flick is headed (the scroll view's deceleration, as Apple projects it)
  function project(v) { return (v / 1000) * 0.998 / (1 - 0.998); }
  // past a limit, the further it goes the less it follows
  function rubber(over, dim) { var c = 0.55; return (over * dim * c) / (dim + c * Math.abs(over)); }
  function mm(q) { return !!(G.matchMedia && matchMedia(q).matches); }
  function solidGlass() { return mm("(prefers-reduced-transparency: reduce)") || mm("(prefers-contrast: more)"); }

  // speed at release from the last 100 ms, counting the moment the finger lifted: a finger that stopped
  // before it let go has thrown nothing
  function velocity(hist) {
    var n = hist.length;
    if (n < 2) return { x: 0, y: 0 };
    var b = hist[n - 1];
    if (b.t - hist[n - 2].t > 60) return { x: 0, y: 0 };
    var a = hist[n - 2];
    for (var i = n - 2; i >= 0; i--) { if (b.t - hist[i].t > 100) break; a = hist[i]; }
    var dt = Math.max(8, b.t - a.t);
    return { x: (b.x - a.x) / dt * 1000, y: (b.y - a.y) / dt * 1000 };
  }

  // glass arrives as a material: it fades in, grows from 96% and its blur thickens together, on one critically
  // damped spring, and leaves by the same path. Interrupted, it turns around from where it is.
  function materialize(el, on, done) {
    var m = el._mat || (el._mat = { p: el.hidden ? 0 : 1, a: null, to: 1 });
    if (el.hidden) m.p = 0;
    if (m.a) { m.a.stop(); m.a = null; }
    m.to = on ? 1 : 0;
    el.hidden = false;
    var still = reduced(), solid = solidGlass(), B = el.classList.contains("glass-thick") ? 40 : 28;
    function paintM(p) {
      m.p = p;
      var q = Math.max(0, Math.min(1, p));
      el.style.opacity = q.toFixed(3);
      if (!still) el.style.scale = (0.96 + 0.04 * q).toFixed(4);
      if (!still && !solid) el.style.webkitBackdropFilter = el.style.backdropFilter = "blur(" + (B * q).toFixed(1) + "px) saturate(" + (1 + 0.85 * q).toFixed(2) + ")";
    }
    paintM(m.p);
    m.a = spring(m.p, m.to, 0, 1.0, still ? 0.18 : 0.24, paintM, function () {
      m.a = null;
      el.style.webkitBackdropFilter = el.style.backdropFilter = "";
      el.style.scale = ""; el.style.opacity = "";
      if (!on) el.hidden = true;
      if (done) done();
    }, 0.002);
  }

  // ------------------------------------------------------------ the card follows the finger
  // pos: where the card is now (px); fly: what it's doing between cards; size: the card's own box, measured
  // when a touch starts (never its rotated bounding box, and never once per move)
  var pos = { x: 0, y: 0 }, anim = null, enterA = null, fly = { out: null }, size = null;
  var COLORS = { 1: "--again", 2: "--hard", 3: "--good", 4: "--easy" };

  function stopAnim() { if (anim) { anim.stop(); anim = null; } }
  function measure() { var c = $("card"); size = { w: c.offsetWidth || 300, h: c.offsetHeight || 300 }; return size; }
  function stageSize() { return size || measure(); }

  function easeFor(axis, d) {
    if (axis === "x") return d > 0 ? 3 : 1;   // right Good, left Again
    return d < 0 ? 4 : 2;                     // up Easy, down Hard
  }

  // paint the card at (x, y); p: how far toward committing (0 to 1+); ease: which way
  function paint(x, y, ease, p, armed) {
    pos.x = x; pos.y = y;
    var card = $("card"), sz = stageSize();
    if (reduced()) card.style.transform = "";
    else card.style.transform = "translate3d(" + x.toFixed(2) + "px," + y.toFixed(2) + "px,0) rotate(" + (x / sz.w * 7).toFixed(3) + "deg)";
    var tint = $("tint"), stamp = $("stamp");
    if (!ease || p <= 0.02) {
      tint.style.opacity = 0; stamp.style.opacity = 0;
      lightButton(0);
      cues(0, 0);
      return;
    }
    var q = Math.min(1, p);
    tint.style.background = "var(" + COLORS[ease] + ")";
    tint.style.opacity = (q * 0.22).toFixed(3);   // from nothing: a card near home carries no colour
    stamp.className = "stamp s-" + KEYS[ease - 1] + (armed ? " armed" : "");
    stamp.textContent = NAMES[ease - 1];
    stamp.style.opacity = Math.max(0, Math.min(1, (q - 0.1) * 1.35)).toFixed(3);
    // the word grows and leans toward where the card is going
    var dx = ease === 3 ? 1 : ease === 1 ? -1 : 0, dy = ease === 4 ? -1 : ease === 2 ? 1 : 0;
    var sc = reduced() ? 1 : 0.7 + q * 0.4 + (armed ? 0.06 : 0);
    stamp.style.transform = reduced() ? "" : "translate(" + (dx * q * 28).toFixed(1) + "px," + (dy * q * 28).toFixed(1) + "px) scale(" + sc.toFixed(3) + ")";
    lightButton(armed ? ease : 0);
    cues(ease, q);
  }

  // the cue the card heads for grows and brightens; the others step back
  function cues(ease, q) {
    for (var k = 1; k <= 4; k++) {
      var el = $("cue-" + k);
      if (!el) continue;
      var on = k === ease;
      el.style.opacity = ease ? (on ? 0.55 + 0.45 * q : 0.55 - 0.3 * q).toFixed(3) : "";
      el.style.scale = ease && on && !reduced() ? (1 + 0.15 * q).toFixed(3) : "";
    }
  }

  // the answer the card is armed for lights up: its button (Buttons) or its place on the swipe map (Swipe)
  var lit = 0;
  function lightButton(ease) {
    if (lit === ease) return;
    if (lit) { $("e" + lit).classList.remove("lit"); $("sm" + lit).classList.remove("lit"); }
    lit = ease;
    if (lit) { $("e" + lit).classList.add("lit"); $("sm" + lit).classList.add("lit"); }
  }

  function stopEnter() {
    if (!enterA) return;
    enterA.stop(); enterA = null;
    var card = $("card");
    card.style.scale = ""; card.style.transition = "";
  }

  function resetCard() {
    stopAnim(); stopEnter();
    fly.out = null;
    $("card").style.opacity = "";
    paint(0, 0, 0, 0, false);
  }

  // commit: off the stage along the swipe, carrying the finger's speed (an X spring and a Y spring, so a
  // diagonal throw keeps its curve), with the tick on the frame it starts to leave
  function flyOut(ease, vx, vy) {
    stopAnim(); stopEnter();
    fly.out = true;
    fly.ease = ease;
    clearTimeout(fly.timer);
    fly.timer = setTimeout(function () { if (fly.out) cardBack(); }, 5000);   // nothing came back: bring it home
    requestAnimationFrame(function () { buzz(8); });
    var card = $("card");
    if (reduced()) {
      card.style.transition = "opacity 150ms ease";
      card.style.opacity = 0;
      paint(0, 0, ease, 1, true);
      return;
    }
    var sz = measure(), sx = pos.x, sy = pos.y;
    var horiz = ease === 1 || ease === 3;
    function drift(v, lim) { return Math.max(-lim, Math.min(lim, v * 0.12)); }
    var tx = ease === 3 ? sz.w * 1.25 : ease === 1 ? -sz.w * 1.25 : sx + drift(vx, sz.w * 0.4);
    var ty = ease === 4 ? -sz.h * 1.2 : ease === 2 ? sz.h * 1.2 : sy + drift(vy, sz.h * 0.4);
    var span = horiz ? tx - sx : ty - sy;
    anim = springs([sx, sy], [tx, ty], [vx, vy], 1.0, 0.32, function (xy) {
      paint(xy[0], xy[1], ease, 1, true);
      var t = span ? ((horiz ? xy[0] - sx : xy[1] - sy) / span) : 1;
      card.style.opacity = Math.max(0, 1 - Math.max(0, t) * 0.9).toFixed(3);
    }, null, 1);
  }

  // the next card arrives: from the middle, a little small, settling in. It runs on scale and opacity only,
  // which a drag never writes, so grabbing the card while it arrives never freezes it half way.
  function cardEnter() {
    stopAnim(); stopEnter();
    clearTimeout(fly.timer);
    fly.out = null;
    var card = $("card");
    pos.x = pos.y = 0;
    paint(0, 0, 0, 0, false);
    card.style.transform = "";
    if (reduced()) {
      card.style.transition = "opacity 150ms ease";
      card.style.opacity = 1;
      return;
    }
    card.style.transition = "none";
    enterA = spring(0, 1, 0, 1.0, 0.34, function (t) {
      card.style.opacity = t.toFixed(3);
      card.style.scale = (0.94 + 0.06 * t).toFixed(4);
    }, function () { enterA = null; card.style.opacity = ""; card.style.scale = ""; card.style.transition = ""; }, 0.002);
  }

  // not sent (or no new card came): back to the middle, from wherever it is now
  function cardBack() {
    clearTimeout(fly.timer);
    fly.out = null;
    var card = $("card");
    card.style.transition = reduced() ? "opacity 150ms ease" : "";
    card.style.opacity = 1;
    springHome(0, 0);
  }

  // home again: no bounce unless the finger threw it (then a little, damping 0.8)
  function springHome(vx, vy) {
    stopAnim();
    if (reduced()) { paint(0, 0, 0, 0, false); return; }
    var d = Math.hypot(vx, vy) > 300 ? 0.8 : 1.0;
    anim = springs([pos.x, pos.y], [0, 0], [vx, vy], d, 0.3, function (xy) {
      // the colour and the word fade with the distance, so nothing snaps off
      var axis = Math.abs(xy[0]) >= Math.abs(xy[1]) ? "x" : "y", dd = axis === "x" ? xy[0] : xy[1];
      paint(xy[0], xy[1], Math.abs(dd) > 4 ? easeFor(axis, dd) : 0, Math.abs(dd) / threshold(axis) * 0.8, false);
    }, function () { anim = null; });
  }

  // ------------------------------------------------------------ gestures on the card
  // tap: show the answer. Swipe on the answer side: right Good, left Again, up Easy, down Hard.
  // Two fingers tap: Undo. Pull down on the header (or an idle screen): refresh.
  var g = null, touches = {}, two = null;

  // only when you answer with Swipe: with Buttons the card never moves under the finger
  function canSwipe() { return opts.answer === "swipe" && state && state.mode === "review" && state.side === "answer" && !fly.out; }

  // a card that scrolls: its own scroll has up and down, except at its ends. A pull down from the top or a push up
  // from the end is the card's (decided on the first moves, the way a sheet takes over from its list), but only
  // when the card was already resting at that end as the finger came down: a stroke that carries on from a scroll,
  // or comes right after another stroke (flicking again to check for more text), stays a scroll. From the end the
  // card is heavier (EDGE: it follows at 75% and its line is a fixed 132px, so about 176px of finger, whatever the
  // card's height) and only a stroke that reaches the line answers; a flick that doesn't never does.
  var scrolledAt = -1e9, strokeAt = -1e9, REST = 400, EDGE = { follow: 0.75, line: 132 };
  function restingEnds() {
    var body = $("card-body"), quiet = performance.now() - Math.max(scrolledAt, strokeAt) > REST;
    return { top: quiet && body.scrollTop <= 1, end: quiet && body.scrollHeight - body.scrollTop - body.clientHeight <= 1 };
  }
  function edgeHandoff(e) {
    if (!g || g.ptr || g.vert === false || !canSwipe() || !$("card").classList.contains("scrolls")) return;
    if (g.vert) { if (e.cancelable) e.preventDefault(); return; }
    var t = e.touches && e.touches[0];
    if (!t) return;
    var dx = t.clientX - g.sx, dy = t.clientY - g.sy;
    if (Math.abs(dy) < 4 || Math.abs(dy) <= Math.abs(dx)) return;
    var rest = g.rest || {};
    if ((dy > 0 && rest.top) || (dy < 0 && rest.end)) { g.vert = true; if (e.cancelable) e.preventDefault(); }
    else g.vert = false;
  }

  function initCard() {
    var card = $("card");
    card.addEventListener("pointerdown", function (e) {
      if (e.pointerType === "mouse" && e.button !== 0) return;
      touches[e.pointerId] = { x: e.clientX, y: e.clientY, t: e.timeStamp, moved: false };
      var n = Object.keys(touches).length;
      if (n === 2) {
        // a second finger: maybe an Undo tap; whatever the first finger was doing stops
        two = { t: e.timeStamp, ok: true, up: 0 };
        if (g) { var gg = g; g = null; card.classList.remove("press"); if (gg.live && !reduced()) springHome(0, 0); else paint(pos.x, pos.y, 0, 0, false); }
        return;
      }
      if (n > 2) { two = null; return; }
      two = null;
      if (fly.out) return;
      stopAnim();   // grab it mid-flight, from where it is on screen (the entrance keeps going: it never moves it)
      measure();
      var idle = !state || state.mode !== "review";
      g = { id: e.pointerId, sx: e.clientX, sy: e.clientY, ox: e.clientX - pos.x, oy: e.clientY - pos.y, live: false,
        axis: null, armed: 0, hist: [{ x: e.clientX, y: e.clientY, t: e.timeStamp }], ptr: idle, rest: restingEnds() };
      if (state && state.mode === "review" && state.side === "question") card.classList.add("press");   // feedback on touch-down
      try { card.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }
    });
    card.addEventListener("pointermove", function (e) {
      var t = touches[e.pointerId];
      if (t && Math.hypot(e.clientX - t.x, e.clientY - t.y) > 12) { t.moved = true; if (two) two.ok = false; }
      if (!g || e.pointerId !== g.id) return;
      var dx = e.clientX - g.sx, dy = e.clientY - g.sy, len = Math.hypot(dx, dy);
      if (!g.live && len < 10) return;   // hysteresis before anything moves
      if (!g.live) {
        g.live = true;
        card.classList.remove("press");
        // start moving from here: the 10 px of slack is taken off, so the card doesn't jump
        g.ox += dx / len * 10; g.oy += dy / len * 10;
        if (!g.ptr && canSwipe()) closeCoach();   // trying it on the card is the lesson learned
      }
      g.hist.push({ x: e.clientX, y: e.clientY, t: e.timeStamp });
      if (g.hist.length > 8) g.hist.shift();
      if (g.ptr) { pullMove(dy - 10); return; }
      if (!canSwipe()) return;
      drag(e.clientX - g.ox, e.clientY - g.oy);
    });
    function up(e, cancel) {
      var t = touches[e.pointerId];
      delete touches[e.pointerId];
      if (two) {
        two.up++;
        if (two.up >= 2) {
          var fast = e.timeStamp - two.t < 400;
          if (two.ok && fast && !cancel) undo($("undo"));
          two = null;
        }
        return;
      }
      if (!g || e.pointerId !== g.id) return;
      var gg = g;
      g = null;
      card.classList.remove("press");
      if (gg.ptr) { pullEnd(); if (!gg.live && !cancel) tapIdle(); return; }
      if (!gg.live) {
        if (!cancel && t && !t.moved) tap();
        return;
      }
      if (!canSwipe()) { if (pos.x || pos.y) springHome(0, 0); return; }
      gg.hist.push({ x: e.clientX, y: e.clientY, t: e.timeStamp });   // the release itself counts
      release(gg, cancel);
    }
    card.addEventListener("pointerup", function (e) { up(e, false); });
    card.addEventListener("pointercancel", function (e) { up(e, true); });
    card.addEventListener("touchmove", edgeHandoff, { passive: false });
    // a stroke just ended (when the finger lifts, even after the page took it to scroll): the card's ends wait a
    // moment before they take the next one (see edgeHandoff)
    var t0 = null;
    card.addEventListener("touchstart", function (e) { var t = e.touches[0]; t0 = t ? { x: t.clientX, y: t.clientY } : null; }, { passive: true });
    function lifted(e) {
      var t = e.changedTouches && e.changedTouches[0];
      if (t0 && t && Math.hypot(t.clientX - t0.x, t.clientY - t0.y) > 12) strokeAt = performance.now();
      if (!e.touches || !e.touches.length) t0 = null;
    }
    card.addEventListener("touchend", lifted, { passive: true });
    card.addEventListener("touchcancel", lifted, { passive: true });
  }

  function tap() {
    if (!state || state.mode !== "review") return;
    if (state.side === "question") showAnswer($("show"));
    else if (opts.answer === "swipe") nudgeCues();
  }

  function tapIdle() {
    if (!state) return;
    if (state.mode === "decks" || state.mode === "elsewhere" || state.mode === "finale") openDecks();
  }

  // a tap on the answer side: the four cues pulse once, so the swipes are discoverable
  function nudgeCues() {
    if (reduced()) return;
    for (var k = 1; k <= 4; k++) {
      var el = $("cue-" + k);
      if (el && el.animate) el.animate([{ opacity: 0.55, scale: 1 }, { opacity: 1, scale: 1.25 }, { opacity: 0.55, scale: 1 }], { duration: 420, easing: "ease-out", delay: (k - 1) * 40 });
    }
  }

  // a tap on the swipe map: the card leans that way and comes home, so the map shows the swipe (it never answers)
  function lean(ease) {
    if (!canSwipe() || g) return;
    closeCoach();
    var el = $("sm" + ease);
    if (reduced()) {
      el.classList.add("lit");
      setTimeout(function () { if (lit !== ease) el.classList.remove("lit"); }, 600);
      return;
    }
    stopAnim();
    measure();
    var axis = ease === 1 || ease === 3 ? "x" : "y", th = threshold(axis);
    var d = th * 0.45 * (ease === 3 || ease === 2 ? 1 : -1);
    anim = springs([pos.x, pos.y], [axis === "x" ? d : 0, axis === "y" ? d : 0], [0, 0], 1.0, 0.22, function (xy) {
      paint(xy[0], xy[1], ease, Math.abs(axis === "x" ? xy[0] : xy[1]) / th, false);
    }, function () { anim = null; springHome(0, 0); }, 0.5);
  }

  function drag(x, y) {
    var sz = stageSize(), scrolls = $("card").classList.contains("scrolls") && !g.vert;
    if (scrolls) y = 0;
    if (g.vert) { x = 0; y *= EDGE.follow; }   // from a scrolling card's end: heavier, straight up or down
    // soft edges: past 60% it slows before it stops
    var mx = sz.w * 0.6, my = sz.h * 0.5;
    if (Math.abs(x) > mx) x = Math.sign(x) * (mx + rubber(Math.abs(x) - mx, sz.w));
    if (Math.abs(y) > my) y = Math.sign(y) * (my + rubber(Math.abs(y) - my, sz.h));
    // which way: the bigger axis, with a little hysteresis so it doesn't flicker on the diagonal
    var ax = Math.abs(x), ay = Math.abs(y);
    if (g.vert) g.axis = "y";
    else if (!g.axis) g.axis = ax >= ay ? "x" : "y";
    else if (g.axis === "x" && ay > ax * 1.25) g.axis = "y";
    else if (g.axis === "y" && ax > ay * 1.25) g.axis = "x";
    var d = g.axis === "x" ? x : y, th = threshold(g.axis, g.vert);
    var ease = Math.abs(d) > 4 ? easeFor(g.axis, d) : 0, p = Math.abs(d) / th;
    // armed past the line; stays armed until it comes back past 75% of it (hysteresis); a small tick as it arms
    var was = g.armed;
    if (p >= 1) g.armed = ease;
    else if (p < 0.75 || g.armed !== ease) g.armed = 0;
    if (g.armed && g.armed !== was) buzz(5);
    paint(x, y, ease, p, g.armed === ease && ease !== 0);
  }

  function threshold(axis, edge) {
    var sz = stageSize();
    // (capped: with Swipe the card is tall, and an up or down swipe shouldn't have to cross half a screen)
    if (edge) return EDGE.line;
    return axis === "x" ? Math.min(140, Math.max(80, sz.w * 0.3)) : Math.min(110, Math.max(70, sz.h * 0.24));
  }

  function release(gg, cancel) {
    var v = velocity(gg.hist), axis = gg.axis || "x", edge = !!gg.vert;
    var d = axis === "x" ? pos.x : pos.y, va = axis === "x" ? v.x : v.y;
    var proj = d + project(va), th = threshold(axis, edge);
    var ease = easeFor(axis, d);
    var armed = gg.armed && gg.armed === ease;
    // decide by where the flick is going: armed and not thrown back, or projected past the line the same way
    // (from a scrolling card's end, only armed: a flick there is someone reading)
    var commit = !cancel && Math.abs(d) > 16 && (
      (armed && va * Math.sign(d) > -300) ||
      (!edge && Math.abs(proj) >= th && Math.sign(proj) === Math.sign(d) && va * Math.sign(d) > 150));
    if (commit) {
      closeCoach();
      flyOut(ease, v.x, v.y);
      lockUntil = 0;
      command("answer", { ease: ease }, $("e" + ease), true).then(function (j) {
        if (!j || !j.ok) { cardBack(); if (j === null || (j && j.why !== "stale_card")) toast("Not sent", true); }
        else toast(NAMES[ease - 1]);
      });
      return;
    }
    springHome(v.x, v.y);
  }

  // ------------------------------------------------------------ pull down to refresh (the header, idle screens)
  var ptrDrag = null, ptrY = 0, ptrA = null;
  function paintPtr(dy, done) {
    ptrY = dy;
    var el = $("ptr"), p = Math.max(0, Math.min(1, dy / 70));
    if (refreshing && !done) p = 1;
    el.style.opacity = p.toFixed(2);
    el.style.transform = "translateY(" + (-16 + p * 24).toFixed(1) + "px) scale(" + (0.6 + 0.4 * p).toFixed(3) + ")";
    el.querySelector(".ptr-ring").style.transform = refreshing ? "" : "rotate(" + Math.round(dy * 4) + "deg)";
  }
  // let go short of the line (or done refreshing): it eases back up, it doesn't vanish
  function settlePtr() {
    if (ptrA) { ptrA.stop(); ptrA = null; }
    if (reduced() || ptrY <= 0.5) { paintPtr(0, true); return; }
    ptrA = spring(ptrY, 0, 0, 1.0, 0.3, function (v) { paintPtr(v, true); }, function () { ptrA = null; });
  }
  function pullMove(dy) {
    if (ptrA) { ptrA.stop(); ptrA = null; }
    ptrDrag = Math.max(0, dy);
    paintPtr(ptrDrag < 70 ? ptrDrag : 70 + rubber(ptrDrag - 70, 200));
  }
  function pullEnd() {
    var go = (ptrDrag || 0) >= 70;
    ptrDrag = null;
    if (go) { buzz(8); refresh(); paintPtr(70); }
    else settlePtr();
  }
  function initPull() {
    var top = $("top"), pd = null;
    top.addEventListener("pointerdown", function (e) {
      pd = { id: e.pointerId, y: e.clientY, live: false };   // (on its buttons too: a plain tap stays a tap)
    });
    top.addEventListener("pointermove", function (e) {
      if (!pd || e.pointerId !== pd.id) return;
      var dy = e.clientY - pd.y;
      if (!pd.live && dy < 10) return;
      if (!pd.live) { pd.live = true; try { top.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ } }
      pullMove(dy - 10);
    });
    function end(e) {
      if (!pd || e.pointerId !== pd.id) return;
      var was = pd.live;
      pd = null;
      if (was) { pullEnd(); swallowClick = Date.now() + 400; }
    }
    top.addEventListener("pointerup", end);
    top.addEventListener("pointercancel", end);
  }
  var swallowClick = 0, lastOpen = 0;

  // ------------------------------------------------------------ bottom sheets: drag, fling, spring
  // Grab a sheet anywhere: its list scrolls as usual, but a pull down from the top of the list (or anywhere
  // outside it) moves the sheet. A sheet on its way open or closed can be caught and thrown back.
  var sheets = {};
  function Sheet(id, onOpen, onClose) {
    var el = $(id), scrim = $("scrim"), self = this, y = null, a = null, opener = null;
    var scroller = el.querySelector("[data-scroll]");
    function h() { return el.offsetHeight || 400; }
    function paintAt(v) {
      y = v;
      var H = h();
      el.style.transform = "translate3d(0," + v.toFixed(2) + "px,0)";
      scrim.style.opacity = Math.max(0, Math.min(1, 1 - v / H)).toFixed(3);
    }
    function stop() { if (a) { a.stop(); a = null; } }
    function to(open, v0) {
      stop();
      el.hidden = false; scrim.hidden = false;
      scrim.style.pointerEvents = open ? "" : "none";   // closing: what's underneath takes touches at once
      var H = h();
      if (y === null) paintAt(H);
      if (reduced()) {
        el.style.transition = scrim.style.transition = "opacity 180ms ease";
        el.style.transform = "translateY(0)";
        el.style.opacity = open ? 1 : 0; scrim.style.opacity = open ? 1 : 0;
        y = open ? 0 : H;
        setTimeout(function () { if (!open && self.state === "closed") { el.hidden = true; y = null; if (!anyOpen()) scrim.hidden = true; el.style.opacity = ""; } }, 190);
        return;
      }
      el.style.transition = scrim.style.transition = "none";
      el.style.opacity = "";
      // a sheet has a little bounce only when a flick sent it (damping 0.85 with velocity, else 1.0)
      a = spring(y, open ? 0 : H, v0 || 0, v0 ? 0.85 : 1.0, 0.32, function (v) { paintAt(v); }, function () {
        a = null;
        if (!open) { el.hidden = true; y = null; if (!anyOpen()) scrim.hidden = true; }
      });
    }
    function opened() { lastOpen = Date.now(); }
    this.el = el;
    this.isOpen = function () { return self.state === "open"; };
    this.state = "closed";
    this.open = function (v0, from) {
      if (self.state !== "open") { opener = from || document.activeElement; opened(); if (onOpen) onOpen(); }
      self.state = "open";
      to(true, v0);
    };
    this.close = function (v0) {
      if (self.state === "closed") return;
      if (el.contains(document.activeElement) && isField(document.activeElement)) document.activeElement.blur();   // the keyboard goes with it
      self.state = "closed";
      to(false, v0);
      if (onClose) onClose();
      if (opener && opener.focus) { try { opener.focus({ preventScroll: true }); } catch (e) { /* ignore */ } }
    };
    // 1:1 drag with velocity projection: down to close, up to open; past fully open it resists (rubber band)
    this.drag = function (startY) {
      stop();
      el.hidden = false; scrim.hidden = false;
      scrim.style.pointerEvents = "";
      el.style.transition = scrim.style.transition = "none";
      el.style.opacity = "";
      var H = h(), base = y === null ? H : y, hist = [];
      if (y === null) paintAt(H);
      return {
        move: function (cy, t) {
          hist.push({ x: 0, y: cy, t: t }); if (hist.length > 8) hist.shift();
          var v = base + (cy - startY);
          if (v < 0) v = -rubber(-v, H);
          paintAt(Math.min(H, v));
        },
        end: function (cy, t) {
          if (cy !== undefined && t !== undefined) hist.push({ x: 0, y: cy, t: t });
          var vel = velocity(hist).y;
          var land = y + project(vel);
          if (land < H * 0.5) { if (self.state !== "open") { self.state = "open"; opener = document.activeElement; opened(); if (onOpen) onOpen(); } to(true, vel); }
          else { var was = self.state; self.state = "closed"; to(false, vel); if (was === "open" && onClose) onClose(); }
        }
      };
    };
    var d = null;
    el.addEventListener("pointerdown", function (e) {
      if ((d && d.live) || (e.pointerType === "mouse" && e.button !== 0)) return;
      var moving = !!a;
      stop();   // caught mid-flight: it holds where it is under the finger
      d = { id: e.pointerId, x: e.clientX, y: e.clientY, live: null, no: false, caught: moving,
        inScroll: !!(scroller && scroller.contains(e.target)) };
    });
    function settle() { if (y !== null && y !== 0 && self.state === "open") to(true); else if (y !== null && self.state === "closed") to(false); }
    el.addEventListener("pointermove", function (e) {
      if (!d || e.pointerId !== d.id || d.no) return;
      if (!d.live) {
        var dx = e.clientX - d.x, dy = e.clientY - d.y;
        if (Math.hypot(dx, dy) < (d.caught ? 3 : 8)) return;
        var vertical = Math.abs(dy) > Math.abs(dx);
        var mine = vertical && (d.caught || !d.inScroll || (dy > 0 && scroller.scrollTop <= 0));
        if (!mine) { d.no = true; if (d.caught) settle(); return; }
        cancelPress();
        d.live = self.drag(e.clientY);
        try { el.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }
      }
      d.live.move(e.clientY, e.timeStamp);
    });
    function end(e) {
      if (!d || e.pointerId !== d.id) return;
      var dd = d;
      d = null;
      if (dd.live) { dd.live.end(e.clientY, e.timeStamp); swallowClick = Date.now() + 400; }
      else if (dd.caught && !dd.no) settle();   // held, not moved: carry on where it was going
    }
    el.addEventListener("pointerup", end);
    el.addEventListener("pointercancel", end);
    // the list scrolls natively; while a pull on it is (or is about to be) the sheet's, the page mustn't scroll
    el.addEventListener("touchmove", function (e) {
      if (!d || d.no) return;
      if (d.live || d.caught) { if (e.cancelable) e.preventDefault(); return; }
      var t = e.touches && e.touches[0];
      if (d.inScroll && t && scroller.scrollTop <= 0 && t.clientY - d.y > 0 && t.clientY - d.y >= Math.abs(t.clientX - d.x) && e.cancelable) e.preventDefault();
    }, { passive: false });
    if (scroller) scroller.addEventListener("scroll", function () { if (scroller === $("decks-list")) listEdges(); }, { passive: true });
    sheets[id] = this;
  }
  function anyOpen() { return Object.keys(sheets).some(function (k) { return sheets[k].state === "open"; }); }
  function closeAll() { Object.keys(sheets).forEach(function (k) { sheets[k].close(); }); }

  // ------------------------------------------------------------ decks: the tree, search, tap to study
  var decks = { rows: [], current: 0, loading: false, folded: store("lumen.df") || {}, busy: 0 };

  function openDecks(v0) {
    if (!sheets.decks) return;
    closeCoach();
    sheets.decks.open(v0);
  }

  function loadDecks() {
    decks.loading = true;
    signed("GET", "/api/decks", undefined, 10000).then(function (j) {
      decks.loading = false;
      if (!j.ok) { deckMsg(j.why === "busy" ? "Anki is busy. Pull down or try again in a moment." : "Open a profile in Anki first."); drawDecks(); return; }
      decks.rows = j.decks || [];
      decks.current = j.current || 0;
      if (decks.opened) {   // the first load after opening: unfold the way to the deck you're in
        decks.opened = false;
        var path = [];
        var hit = decks.rows.some(function (r) { path[r.d] = r.id; path.length = r.d + 1; return r.id === decks.current; });
        if (hit) path.slice(0, -1).forEach(function (id) { decks.folded[id] = false; });
      }
      deckMsg("");
      drawDecks();
    }, function (e) {
      decks.loading = false;
      if (e && e.status === 401) { reconnect(); return; }
      deckMsg("Can't reach Anki right now.");
      drawDecks();
    });
  }

  function deckMsg(text, info) {
    var m = $("decks-msg");
    m.textContent = text || "";
    m.hidden = !text;
    m.classList.toggle("info", !!info);
  }

  function counts(r) {
    var wrap = document.createElement("span");
    wrap.className = "dc";
    [["n", r["new"], "new"], ["l", r.lrn, "learning"], ["r", r.rev, "to review"]].forEach(function (c) {
      var s = document.createElement("span");
      s.className = c[1] ? c[0] : c[0] + " z";
      s.textContent = c[1];
      s.setAttribute("aria-label", c[1] + " " + c[2]);
      wrap.appendChild(s);
    });
    return wrap;
  }

  // the tree's steps: a full step for the first two levels, then half steps, never more than 4rem, so a deep
  // AnKing deck keeps room for its name on a small phone
  function indent(d) { return Math.min(4, d <= 2 ? d : 2 + (d - 2) * 0.5); }

  function drawDecks() {
    var list = $("decks-list"), q = $("decks-search").value.trim().toLowerCase();
    list.textContent = "";
    list.setAttribute("aria-busy", String(!!decks.loading && !decks.rows.length));
    if (decks.loading && !decks.rows.length) {   // on its way: three quiet rows, not "No decks yet."
      for (var k = 0; k < 3; k++) {
        var sk = document.createElement("li");
        sk.className = "drow skel";
        sk.setAttribute("aria-hidden", "true");
        sk.appendChild(document.createElement("i"));
        sk.appendChild(document.createElement("i"));
        list.appendChild(sk);
      }
      listEdges();
      return;
    }
    var path = [], items = [], hideBelow = -1;
    decks.rows.forEach(function (r) {
      path[r.d] = r.n;
      path.length = r.d + 1;
      var full = path.join("::");
      var folded = Object.prototype.hasOwnProperty.call(decks.folded, r.id) ? decks.folded[r.id] : r.c;
      if (q) {
        if (!searchHit(path, q)) return;
      } else {
        if (hideBelow >= 0 && r.d > hideBelow) return;
        hideBelow = r.k && folded ? r.d : -1;
      }
      items.push({ r: r, full: full, folded: folded, path: path.slice() });
    });
    var where = q ? whereFor(items.map(function (it) { return it.path; })) : [];
    items.forEach(function (it, idx) {
      var r = it.r, full = it.full, folded = it.folded;
      var li = document.createElement("li");
      li.className = "drow" + (r.id === decks.current ? " cur" : "") + (decks.busy === r.id ? " busy" : "");
      li.setAttribute("role", "treeitem");
      li.setAttribute("aria-level", String(r.d + 1));
      li.style.setProperty("--ind", (q ? 0 : indent(r.d)) + "rem");
      var tw = document.createElement("button");
      tw.type = "button";
      tw.className = "dtw" + (r.k && !q ? "" : " none");
      if (r.k && !q) {
        tw.setAttribute("aria-expanded", String(!folded));
        tw.setAttribute("aria-label", (folded ? "Show" : "Hide") + " decks in " + r.n);
        tw.addEventListener("click", function () {
          decks.folded[r.id] = !folded;
          store("lumen.df", decks.folded);
          drawDecks();
        });
        li.setAttribute("aria-expanded", String(!folded));
      } else { tw.tabIndex = -1; tw.setAttribute("aria-hidden", "true"); }
      li.appendChild(tw);
      var go = document.createElement("button");
      go.type = "button";
      go.className = "dgo";
      var nm = document.createElement("span");
      nm.className = "dname";
      var b = document.createElement("b");
      b.textContent = r.n;
      nm.appendChild(b);
      if (q && where[idx]) {   // a search result: the folder it's in, not its whole path (that's in its label)
        var sm = document.createElement("small");
        sm.textContent = where[idx];
        nm.appendChild(sm);
      }
      go.appendChild(nm);
      go.appendChild(counts(r));
      go.setAttribute("aria-label", "Study " + full.split("::").join(", ") + ". " + r["new"] + " new, " + r.lrn + " learning, " + r.rev + " to review");
      pressable(go, function () { chooseDeck(r, full); });
      li.appendChild(go);
      list.appendChild(li);
    });
    if (!items.length) {
      var e = document.createElement("li");
      e.className = "dempty";
      e.textContent = decks.loading ? "" : q ? "No deck matches." : "No decks yet.";
      list.appendChild(e);
    }
    listEdges();
  }

  function chooseDeck(r) {
    if (decks.busy) return;
    if (!online()) { deckMsg("Not connected to Anki."); return; }
    decks.busy = r.id;
    drawDecks();
    signed("POST", "/api/deck", { id: rand(8), did: r.id }, 8000).then(function (j) {
      decks.busy = 0;
      if (j.ok) {
        decks.current = r.id;
        buzz(10);
        sheets.decks.close();
        toast("Studying " + r.n, true);
        if (j.state) { stateSeq = null; render(j.state); }
      } else {
        deckMsg(j.why === "modal" ? "Anki has a window open. Finish it on the computer, then try again."
          : j.why === "busy" ? "Anki is busy. Try again in a moment." : "Lumen couldn't open that deck.");
        drawDecks();
      }
    }, function (e) {
      decks.busy = 0;
      drawDecks();
      if (e && e.status === 401) { reconnect(); return; }
      deckMsg("Not sent. Check the connection and try again.");
    });
  }

  // the handle at the bottom: tap to open, or pull the sheet up with your thumb
  function initHandle() {
    var hd = $("handle"), d = null;
    hd.addEventListener("pointerdown", function (e) {
      d = { id: e.pointerId, y: e.clientY, live: null };
      try { hd.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }
    });
    hd.addEventListener("pointermove", function (e) {
      if (!d || e.pointerId !== d.id) return;
      if (!d.live) {
        if (d.y - e.clientY < 8) return;
        closeCoach();
        d.live = sheets.decks.drag(e.clientY);
      }
      d.live.move(e.clientY, e.timeStamp);
    });
    function end(e, cancel) {
      if (!d || e.pointerId !== d.id) return;
      var live = d.live;
      d = null;
      if (live) { live.end(e.clientY, e.timeStamp); swallowClick = Date.now() + 400; }
      else if (!cancel) openDecks();
    }
    hd.addEventListener("pointerup", function (e) { end(e, false); });
    hd.addEventListener("pointercancel", function (e) { end(e, true); });
    hd.addEventListener("click", function (e) { if (e.detail === 0) openDecks(); e.preventDefault(); });
  }

  // ------------------------------------------------------------ the gesture guide (once)
  // A glass panel rises over the buttons; the live card stays above it. A mini card shows each swipe in turn,
  // and a real swipe on the card closes the guide.
  var coachA = null, coachGen = 0, lift = null;
  // With Swipe the card reaches far down, so the guide would cover it: as the guide rises the card makes room
  // above it, on the guide's own spring (y: how far below its place the guide is now), and grows back as it
  // goes. The card keeps at least LIFT_MIN of height; where the guide sits beside the card (landscape) it stays.
  var LIFT_MIN = 150;
  function coachLift(y) {
    var c = $("coach"), stage = $("stage"), card = $("card");
    if (!lift) {
      stage.style.setProperty("--lift", "0px");
      var cr = c.getBoundingClientRect(), kr = card.getBoundingClientRect(), sr = stage.getBoundingClientRect();
      var top = sr.top + card.offsetTop, bottom = top + card.offsetHeight;
      lift = { at: cr.top - y, bottom: bottom, max: Math.max(0, card.offsetHeight - LIFT_MIN),
        over: cr.left < kr.right - 8 && cr.right > kr.left + 8 };
      checkScroll();
    }
    var px = lift.over ? Math.max(0, Math.min(lift.max, lift.bottom - (lift.at + y - 12))) : 0;
    stage.style.setProperty("--lift", px.toFixed(1) + "px");
    if (!g) size = null;
  }
  function coachUnlift() {
    if (!lift) return;
    lift = null;
    $("stage").style.removeProperty("--lift");
    size = null;
    checkScroll();
  }
  function coachSlide(on, done) {
    var c = $("coach");
    if (coachA) { coachA.stop(); coachA = null; }
    var H = c.offsetHeight || 320;
    if (reduced()) {
      if (on) { lift = null; coachLift(0); } else coachUnlift();
      materialize(c, on, done);
      return;
    }
    c.style.opacity = "";
    var from = c._y === undefined || c._y === null ? H : c._y;
    c.style.transform = "translate3d(0," + from.toFixed(2) + "px,0)";   // from below, on this very frame
    if (on) lift = null;
    coachLift(from);
    coachA = spring(from, on ? 0 : H, 0, 1.0, 0.34, function (v) {
      c._y = v; c.style.transform = "translate3d(0," + v.toFixed(2) + "px,0)"; coachLift(v);
    }, function () { coachA = null; if (!on) coachUnlift(); if (done) done(); });
  }
  function openCoach() {
    if (!state || state.mode !== "review" || state.side !== "answer" || anyOpen() || fly.out || Date.now() < welcomeAt) return;
    if (store("lumen.coach") && !openCoach.force) return;
    openCoach.force = false;
    var c = $("coach");
    if (!c.hidden && !c._closing) return;
    c._closing = false;
    if (c.hidden) { c._y = null; c.hidden = false; }
    // the Home Screen tip would sit on the card's top while the card makes room: it waits for the guide
    if (bannerText() === TIP) { banner(""); tipLater = true; }
    coachSlide(true);
    demo();
    $("coach-ok").focus({ preventScroll: true });
  }
  function closeCoach() {
    var c = $("coach");
    if (c.hidden || c._closing) return;
    store("lumen.coach", 1);
    c._closing = true;
    coachGen++;
    coachSlide(false, function () {
      c.hidden = true; c._closing = false; c._y = null; c.style.transform = "";
      if (tipLater) { tipLater = false; banner(TIP, 7000); }
    });
  }
  // the mini card goes each way in turn: right Good, left Again, up Easy, down Hard
  function demo() {
    var gen = ++coachGen;
    demoPad($("coach"), function () { return gen === coachGen && !$("coach").hidden; });
  }
  // (the tour's swipe page plays the same lesson in its own pad)
  function demoPad(root, alive) {
    var mini = root.querySelector(".c-card"), order = [3, 1, 4, 2], i = 0, a = null;
    var labels = Array.prototype.slice.call(root.querySelectorAll(".c-lb"));
    function light(e) { labels.forEach(function (l) { l.classList.toggle("on", +l.dataset.e === e); }); }
    function step() {
      if (!alive()) { if (a) a.stop(); light(0); mini.style.transform = ""; mini.style.opacity = ""; return; }
      var e = order[i++ % 4];
      light(e);
      if (reduced()) { setTimeout(step, 1300); return; }
      var tx = e === 3 ? 46 : e === 1 ? -46 : 0, ty = e === 4 ? -36 : e === 2 ? 36 : 0;
      a = springs([0, 0], [tx, ty], [0, 0], 1.0, 0.4, function (xy) {
        mini.style.transform = "translate3d(" + xy[0].toFixed(1) + "px," + xy[1].toFixed(1) + "px,0) rotate(" + (xy[0] / 70 * 7).toFixed(2) + "deg)";
        mini.style.opacity = (1 - 0.6 * Math.hypot(xy[0], xy[1]) / 46).toFixed(3);
      }, function () {
        setTimeout(function () {   // back in the middle, fading in, then the next way
          if (!alive()) return step();
          mini.style.transform = ""; mini.style.opacity = "0";
          a = spring(0, 1, 0, 1.0, 0.3, function (o) { mini.style.opacity = o.toFixed(3); }, function () { setTimeout(step, 450); }, 0.002);
        }, 380);
      }, 0.5);
    }
    mini.style.transform = ""; mini.style.opacity = "";
    setTimeout(step, 500);
  }

  // ------------------------------------------------------------ the tour (the first time this phone connects)
  // One idea a page, in the order you meet them: tap, answer (Swipe or Buttons, whichever is on), undo, decks and
  // settings, the Home Screen. The pages follow the finger sideways and settle on a critically damped spring that
  // carries the flick's speed; a pull down on the sheet skips it. Remembered on this phone ("lumen.tour");
  // Settings shows it again.
  var tour = { pages: [], i: 0, x: 0, a: null, w: 0, first: false, saw: {}, gen: 0 }, welcomeAt = 0;
  function standalone() { return mm("(display-mode: standalone)") || navigator.standalone === true; }
  function tourDue() {
    var skip = tourSkips({ tour: store("lumen.tour"), coach: store("lumen.coach"), tip: store("lumen.tip") }, IOS, standalone());
    if (skip) skip.forEach(function (k) { store(k, 1); });
    return !skip;
  }
  // which pages and lines this phone gets: the way you answer, iPhone or not, a browser tab or the Home Screen icon
  function tourFit() {
    var keys = tourPages(opts.answer, standalone()), how = opts.answer === "buttons" ? "buttons" : "swipe", plat = IOS ? "ios" : "other";
    tour.pages = Array.prototype.slice.call(document.querySelectorAll("#tour .tpage")).filter(function (pg) {
      var on = keys.indexOf(pg.dataset.k) >= 0;
      pg.hidden = !on;
      return on;
    });
    Array.prototype.slice.call(document.querySelectorAll("#tour .tpage [data-for]")).forEach(function (el) {
      el.hidden = el.dataset.for !== how && el.dataset.for !== plat;
    });
    var dots = $("tour-dots");
    dots.textContent = "";
    tour.pages.forEach(function () { dots.appendChild(document.createElement("i")); });
  }
  function tourMeasure() {
    if ($("tour").hidden) return;
    tour.w = $("tour-view").clientWidth || 1;
    if (tour.a) { tour.a.stop(); tour.a = null; }
    tourPaint(-tour.i * tour.w);
  }
  function tourPaint(x) {
    tour.x = x;
    $("tour-track").style.transform = "translate3d(" + x.toFixed(2) + "px,0,0)";
  }
  function tourGo(i, v0) {
    var n = tour.pages.length;
    i = Math.max(0, Math.min(n - 1, i));
    var moved = i !== tour.i;
    tour.i = i;
    if (tour.a) { tour.a.stop(); tour.a = null; }
    var to = -i * tour.w;
    if (reduced()) {   // no slide: the next page fades in where it is
      tourPaint(to);
      if (moved && tour.pages[i].animate) tour.pages[i].animate([{ opacity: 0 }, { opacity: 1 }], { duration: 180, easing: "ease-out" });
    } else tour.a = spring(tour.x, to, v0 || 0, 1.0, 0.36, tourPaint, function () { tour.a = null; }, 0.3);
    tourState();
  }
  // the dots, the spoken step, the button's word, the page a screen reader may reach, the page's own lesson
  function tourState() {
    var n = tour.pages.length, i = tour.i, pg = tour.pages[i];
    Array.prototype.slice.call($("tour-dots").children).forEach(function (d, k) { d.classList.toggle("on", k === i); });
    $("tour-count").textContent = "Step " + (i + 1) + " of " + n;
    $("tour-next").textContent = i === n - 1 ? "Done" : "Next";
    tour.pages.forEach(function (p, k) {
      p.classList.toggle("on", k === i);
      p.setAttribute("aria-hidden", String(k !== i));
      if (k !== i) p.setAttribute("inert", ""); else p.removeAttribute("inert");
    });
    tour.saw[pg.dataset.k] = 1;
    var gen = ++tour.gen;
    if (pg.dataset.k === "swipe") demoPad(pg, function () { return gen === tour.gen && !$("tour").hidden; });
  }
  function openTour(first) {
    if (!sheets.tour) return;
    closeCoach();
    tour.first = !!first;
    tour.saw = {};
    tour.i = 0;
    tourFit();
    sheets.tour.open();
    tourMeasure();
    tourState();
    $("tour").focus({ preventScroll: true });   // (the sheet itself: a screen reader starts at its first page, no ring on Next)
  }
  function tourClosed() {
    tour.gen++;
    store("lumen.tour", 1);
    // what it showed isn't shown again on its own: the swipe guide on the first answer, the Home Screen tip
    if (tour.saw.swipe) store("lumen.coach", 1);
    if (tour.saw.home || standalone()) store("lumen.tip", 1);
    if (tour.first) { tour.first = false; setTimeout(afterWelcome, 380); }
  }
  // the first connection: the tour (once per phone), then Remember this phone?
  function welcome() {
    if (tourDue()) openTour(true); else afterWelcome();
  }
  function afterWelcome() {
    if (!sess) return;
    if (!rem) { sheets.ask.open(); $("ask-yes").focus({ preventScroll: true }); }
    else banner("Connected to Anki.", 2500);
  }
  function initTour() {
    var view = $("tour-view"), d = null;
    view.addEventListener("pointerdown", function (e) {
      if (e.pointerType === "mouse" && e.button !== 0) return;
      var caught = !!tour.a;
      if (tour.a) { tour.a.stop(); tour.a = null; }   // caught mid-flight: it holds under the finger
      d = { id: e.pointerId, x: e.clientX, y: e.clientY, live: false, base: tour.x, caught: caught, hist: [{ x: e.clientX, y: 0, t: e.timeStamp }] };
    });
    view.addEventListener("pointermove", function (e) {
      if (!d || e.pointerId !== d.id) return;
      var dx = e.clientX - d.x, dy = e.clientY - d.y;
      if (!d.live) {
        if (Math.hypot(dx, dy) < 8) return;
        if (Math.abs(dy) > Math.abs(dx)) { var dd = d; d = null; if (dd.caught) tourGo(tour.i); return; }   // up or down: the sheet's
        d.live = true;
        cancelPress();
        try { view.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }
      }
      d.hist.push({ x: e.clientX, y: 0, t: e.timeStamp });
      if (d.hist.length > 8) d.hist.shift();
      var w = tour.w, min = -(tour.pages.length - 1) * w, x = d.base + dx;
      if (x > 0) x = rubber(x, w); else if (x < min) x = min - rubber(min - x, w);   // past the first or last page it resists
      tourPaint(x);
    });
    function end(e) {
      if (!d || e.pointerId !== d.id) return;
      var dd = d;
      d = null;
      if (!dd.live) { if (dd.caught) tourGo(tour.i); return; }
      dd.hist.push({ x: e.clientX, y: 0, t: e.timeStamp });
      var v = velocity(dd.hist).x, from = Math.round(-dd.base / tour.w);
      // where the flick is headed decides the page (at most one page from where the finger came down)
      var to = Math.round(-(tour.x + project(v)) / tour.w);
      tourGo(Math.max(from - 1, Math.min(from + 1, to)), v);
      swallowClick = Date.now() + 400;
    }
    view.addEventListener("pointerup", end);
    view.addEventListener("pointercancel", end);
    $("tour-next").addEventListener("click", function () {
      if (Date.now() < swallowClick) return;
      if (tour.i >= tour.pages.length - 1) sheets.tour.close(); else tourGo(tour.i + 1);
    });
    $("tour-skip").addEventListener("click", function () { sheets.tour.close(); });
  }

  // ------------------------------------------------------------ wiring
  function wire() {
    pressable($("show"), function (b) { showAnswer(b); });
    for (var i = 1; i <= 4; i++) {
      (function (n) { pressable($("e" + n), function (b) { answer(n, b); }); })(i);
    }
    pressable($("undo"), function (b) { undo(b); });
    pressable($("pause"), function (b) { command("pause", null, b); });
    pressable($("audio"), function (b) { command("replay_audio", null, b); });
    pressable($("start"), function (b) { command("start", null, b); });
    pressable($("finale-back"), function (b) { command("back", null, b); });
    pressable($("game-close"), function (b) { command("back", null, b); });
    pressable($("pick"), function () { openDecks(); });
    pressable($("decks-side"), function () { openDecks(); });
    $("toast-undo").addEventListener("click", function () { undo($("undo")); });
    $("banner-act").addEventListener("click", function () { banner(""); refresh(); });
    $("code-form").addEventListener("submit", function (e) {
      e.preventDefault();
      var raw = $("code-in").value.toUpperCase().replace(/[\s\-_.]/g, "").replace(/O/g, "0").replace(/[IL]/g, "1");
      if (raw.length !== 12) { codeError("That code didn't work. Check it in Anki and try again."); return; }
      $("code-go").disabled = true;
      connectWith(raw).then(function () { $("code-go").disabled = false; }, function () { $("code-go").disabled = false; });
    });
    $("code-in").addEventListener("focus", codeUsed);
    $("code-in").addEventListener("input", function () {
      codeUsed();
      var el = $("code-in"), v = el.value.toUpperCase();
      if (v !== el.value) el.value = v;
      $("code-err").hidden = true;
      el.removeAttribute("aria-invalid");
    });
    $("lost-code").addEventListener("click", function () { show("s-code"); $("code-in").focus(); });
    new Sheet("decks", function () {
      $("decks-search").value = ""; decks.opened = true; decks.loading = true; deckMsg(""); drawDecks(); loadDecks();
    }, function () { decks.busy = 0; });
    new Sheet("sheet", function () { $("gear").setAttribute("aria-expanded", "true"); },
      function () {
        $("gear").setAttribute("aria-expanded", "false");
        // just chose Swipe on the answer side: the first-time guide comes once the sheet is out of the way
        if (opts.answer === "swipe" && !store("lumen.coach")) setTimeout(openCoach, 380);
      });
    new Sheet("ask", null, tipOnce);
    new Sheet("tour", null, tourClosed);
    $("deck-btn").addEventListener("click", function () { if (Date.now() > swallowClick) openDecks(); });
    $("gear").addEventListener("click", function () { if (Date.now() > swallowClick) { closeCoach(); sheets.sheet.open(); $("sheet-close").focus({ preventScroll: true }); } });
    $("sheet-close").addEventListener("click", function () { sheets.sheet.close(); });
    $("decks-close").addEventListener("click", function () { sheets.decks.close(); });
    $("decks-search").addEventListener("input", drawDecks);
    // the scrim closes only a tap that began on it: the tap that opened a sheet ends where the scrim now is,
    // and its click mustn't close what it just opened
    var scrim = $("scrim");
    document.addEventListener("pointerdown", function (e) { scrim._down = e.target === scrim; }, true);
    scrim.addEventListener("click", function () {
      var ok = scrim._down && Date.now() - lastOpen > 350;
      scrim._down = false;
      if (ok) closeAll();
    });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") { closeAll(); closeCoach(); } });
    $("coach-ok").addEventListener("click", function () { closeCoach(); });
    $("tour-again").addEventListener("click", function () {
      sheets.sheet.close();
      setTimeout(function () { openTour(false); }, 350);
    });
    ["vibrate", "large", "awake"].forEach(function (k) {
      var el = $("o-" + k);
      el.checked = !!opts[k];
      el.addEventListener("change", function () {
        opts[k] = el.checked; store("lumen.o", opts); applyOpts(); if (state) render(state);
      });
    });
    Array.prototype.slice.call(document.querySelectorAll(".seg [data-hand]")).forEach(function (b) {
      b.addEventListener("click", function () {
        opts.hand = b.dataset.hand; store("lumen.o", opts); applyOpts();
        if (state) render(state);
      });
    });
    Array.prototype.slice.call(document.querySelectorAll(".seg [data-answer]")).forEach(function (b) {
      b.addEventListener("click", function () { setAnswer(b.dataset.answer); });
    });
    // the swipe map: touch a place on it and the card leans that way (on the down, the way a press shows)
    Array.prototype.slice.call(document.querySelectorAll("#v-swipe .smi")).forEach(function (el) {
      el.addEventListener("pointerdown", function (e) {
        if (e.pointerType === "mouse" && e.button !== 0) return;
        lean(+el.dataset.e);
      });
    });
    $("o-vibrate-row").hidden = IOS || !navigator.vibrate;
    $("o-awake").disabled = !navigator.wakeLock;
    $("o-awake-note").hidden = !!navigator.wakeLock;
    $("o-awake-row").hidden = !navigator.wakeLock;
    $("forget").addEventListener("click", function () {
      var done = function () {
        rem = null; sess = null; store("lumen.r", null); store("lumen.s", null);
        applyOpts(); closeAll(); lost("This phone is forgotten. Scan the code in Anki to connect again.", true);
      };
      command("forget").then(done, done);
    });
    $("ask-yes").addEventListener("click", function () {
      command("remember").then(function (j) {
        if (j && j.ok) { rem = { sid: sess.sid, k: sess.k }; store("lumen.r", rem); applyOpts(); }
        sheets.ask.close();
      });
    });
    $("ask-no").addEventListener("click", function () { sheets.ask.close(); });
    $("card-body").addEventListener("scroll", function () { scrolledAt = performance.now(); moreBelow(); }, { passive: true });
    initCard();
    initPull();
    initHandle();
    initTour();
    initViewport();
    applyOpts();
  }

  // Swipe or Buttons, from Settings: the controls make way (or room) for the card on one spring, from wherever
  // they are, while the new ones fade in; under reduce motion it simply changes
  var morphA = null;
  function setAnswer(a) {
    if ((a !== "swipe" && a !== "buttons") || a === opts.answer) return;
    morphControls(function () {
      opts.answer = a;
      store("lumen.o", opts);
      if (a === "buttons") { closeCoach(); if (!fly.out && (pos.x || pos.y)) resetCard(); }
      applyOpts();
      if (state) render(state);
    });
    say(a === "swipe" ? "Answer with a swipe" : "Answer with buttons");
  }
  function morphControls(apply) {
    var c = $("controls");
    var from = morphA ? morphA.value()[0] : c.getBoundingClientRect().height;
    if (morphA) { morphA.stop(); morphA = null; }
    c.style.height = ""; c.style.overflow = "";
    apply();
    var to = c.getBoundingClientRect().height;
    fitCard();   // for the card's final room, measured now: it won't resize again when the controls settle
    if (reduced() || $("s-remote").hidden || !from || Math.abs(to - from) < 1 || document.documentElement.classList.contains("sz-land")) return;
    c.style.overflow = "hidden";
    c.style.height = from.toFixed(1) + "px";
    ["main", "side"].forEach(function (id) {
      var el = $(id);
      if (el.animate) el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 240, easing: "ease-out" });
    });
    morphA = spring(from, to, 0, 1.0, 0.36, function (v) { c.style.height = v.toFixed(1) + "px"; size = null; }, function () {
      morphA = null;
      c.style.height = ""; c.style.overflow = "";
      size = null;
      fitCard();
    }, 0.5);
  }

  // very large text (Dynamic Type's accessibility sizes): the 2 by 2 grid and the small buttons in a row, so the card
  // keeps its room (with Swipe too: the overview and the other screens keep that row). Otherwise with Swipe there
  // are no answer buttons to place: the small ones sit in one row at the bottom, for either thumb
  function fitText() {
    var fs = parseFloat(getComputedStyle(document.documentElement).fontSize) || 16;
    var xl = fs >= 22, hand = xl ? "both" : opts.answer === "swipe" ? "swipe" : opts.hand, body = document.body;
    body.classList.toggle("xl", xl);
    if (body.classList.contains("hand-" + hand)) return;
    body.classList.remove("hand-left", "hand-right", "hand-both", "hand-swipe");
    body.classList.add("hand-" + hand);
  }

  function applyOpts() {
    document.documentElement.classList.toggle("large", !!opts.large);
    var swipe = opts.answer === "swipe", body = document.body;
    body.classList.toggle("ans-swipe", swipe);
    body.classList.toggle("ans-buttons", !swipe);
    fitText();
    [["hand", "seg-hand", ["left", "both", "right"], opts.hand], ["answer", "seg-answer", ["swipe", "buttons"], opts.answer]].forEach(function (sg) {
      Array.prototype.slice.call(document.querySelectorAll("#" + sg[1] + " [data-" + sg[0] + "]")).forEach(function (b) {
        b.setAttribute("aria-checked", String(b.dataset[sg[0]] === sg[3]));
      });
      $(sg[1]).style.setProperty("--i", String(Math.max(0, sg[2].indexOf(sg[3]))));
    });
    $("o-answer-note").textContent = swipe ? "Tap the card for the answer, then swipe it: right Good, left Again, up Easy, down Hard."
      : "Tap the card or Show answer, then press Again, Hard, Good or Easy. The card stays still.";
    // the hand only places answer buttons: with Swipe it folds away (and out of reach of Tab and screen readers)
    var fold = $("hand-fold");
    fold.classList.toggle("shut", swipe);
    fold.setAttribute("aria-hidden", String(swipe));
    if (swipe) fold.setAttribute("inert", ""); else fold.removeAttribute("inert");
    $("forget-row").hidden = !rem;
    size = null;
    wake();
    setTimeout(fitCard, 0);   // (Larger text: the card is fitted again at the new size)
  }

  function codeError(text) {
    $("code-err").textContent = text;
    $("code-err").hidden = false;
    $("code-in").setAttribute("aria-invalid", "true");
    say(text);
  }

  function connectWith(secret) {
    show("s-connecting");
    return pair(secret).then(function () {
      setConn("on");
      startPolling();
      say("Connected to Anki");
      welcomeAt = Date.now() + 700;   // (the first-answer guide waits for the welcome)
      setTimeout(welcome, 600);
    }, function (e) {
      show("s-code");
      codeError(e && e.status === 429 ? "Too many tries. Wait a minute, then try again."
        : e && e.status ? "That code didn't work. Check it in Anki and try again."
          : "Can't reach Anki. Is the remote still on, and are you on the same Wi-Fi?");
      throw e;
    });
  }

  var TIP = "Tip: Add this page to your Home Screen for one-tap access next time." +
    (IOS ? " On iPhone, a Home Screen icon needs the code once." : ""), tipLater = false;
  function tipOnce() {
    if (store("lumen.tip") || standalone()) return;   // (already on the Home Screen)
    store("lumen.tip", 1);
    if (!$("coach").hidden) { tipLater = true; return; }   // after the guide, not on top of the card beside it
    banner(TIP, 7000);
  }

  // ------------------------------------------------------------ start
  function boot() {
    wire();
    var m = /^#k=([A-Za-z0-9_-]{16,64})$/.exec(location.hash || "");
    if (location.hash) history.replaceState(null, "", "/");   // the secret leaves the address bar at once
    if (m) { connectWith(m[1]).catch(function () {}); return; }
    if (sess) { show("s-connecting"); setConn("wait"); startPolling(); return; }
    if (rem) { show("s-connecting"); reconnect(); return; }
    show("s-code");
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})(typeof window !== "undefined" ? window : globalThis);
