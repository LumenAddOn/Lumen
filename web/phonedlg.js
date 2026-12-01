/* The Phone remote window (phone_dialog.py). lumenPhoneDlg.set(view) draws it; buttons send
   lumen:phonedlg:<verb>[:<arg>] to the window's own bridge. */
(function () {
  "use strict";
  var send = function (verb, arg) { if (typeof pycmd === "function") pycmd("lumen:phonedlg:" + verb + (arg !== undefined ? ":" + arg : "")); };
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
  var v = null, root = null, waitSince = 0, helpTimer = 0, moreOpen = false, lastKey = "";

  var FIREWALL = "Your computer may ask if Anki can accept connections. Choose Allow (on Windows, tick Private networks only, not Public). " +
    "It may say Python: that's Anki. Lumen only listens while the phone remote is on.";
  var ANKICONNECT = "AnkiConnect is set to accept connections from other devices. If you allow Anki through the firewall, " +
    "devices on this network can reach AnkiConnect too.";
  var HELP = [
    "Phone and computer on the same Wi-Fi name (not mobile data, not a guest network).",
    "This computer allowed Anki through its firewall.",
    "A VPN on either device is paused, or allows local network access.",
    "Still stuck? Turn on your phone's hotspot and join it from this computer, then scan again.",
    "Some school, work and cafe networks block devices from seeing each other. The hotspot works there."];

  function credit() {
    return '<p class="lumen-credit pd-credit">Ideas from Ankimote, Anki Clicker and Notosaurus. <a href="#" data-do="credits">Credits</a></p>';
  }

  function off() {
    if (!v.firewall_told) {
      return '<h1>Phone remote</h1>' +
        '<p class="pd-lead">Control Anki from your phone’s browser on the same Wi-Fi. No app, no account, nothing leaves your network.</p>' +
        '<div class="pd-note"><p>' + esc(FIREWALL) + '</p>' + (v.ankiconnect ? '<p class="pd-warn">' + esc(ANKICONNECT) + '</p>' : "") + '</div>' +
        '<div class="pd-actions"><button class="pd-btn" data-do="cancel">Cancel</button><button class="pd-btn primary" data-do="on">Turn on</button></div>' + credit();
    }
    if (v.error) {
      return '<h1>Phone remote</h1><p class="pd-err" role="alert">' + esc(v.error) + '</p>' +
        '<div class="pd-actions"><button class="pd-btn" data-do="cancel">Close</button><button class="pd-btn primary" data-do="on">Try again</button></div>' + credit();
    }
    return '<h1>Phone remote</h1><p class="pd-lead">The phone remote is off. Nothing on this computer is listening for it.</p>' +
      (v.ankiconnect ? '<p class="pd-warn">' + esc(ANKICONNECT) + '</p>' : "") +
      '<div class="pd-actions"><button class="pd-btn" data-do="cancel">Close</button><button class="pd-btn primary" data-do="on">Turn on</button></div>' + credit();
  }

  function on() {
    var host = v.url.replace(/^http:\/\//, "");
    var qr = v.qr ? '<div class="pd-qr" aria-describedby="pd-or">' + v.qr + '</div>'
      : '<div class="pd-qr pd-qr-wait" role="status">Making a new code…</div>';
    var phones = v.phones.length
      ? v.phones.map(function (p) {
        return '<div class="pd-phone"><span><b>' + esc(p.label) + '</b> connected</span><button class="pd-link" data-do="drop" data-arg="' + esc(p.h) + '">Disconnect</button></div>';
      }).join("")
      : '<div class="pd-phone pd-waiting"><span class="pd-pulse" aria-hidden="true"></span><span>Waiting for your phone…</span></div>';
    var more = '<div class="pd-row"><label for="pd-stop">Turn off after</label><select id="pd-stop">' +
      [5, 15, 30, 60].map(function (m) { return '<option value="' + m + '"' + (m === v.auto_stop_min ? " selected" : "") + '>' + m + ' minutes without the phone</option>'; }).join("") +
      '</select></div>';
    if (v.cands.length > 1) {
      more += '<div class="pd-row pd-col" id="pd-net"><span class="pd-k">Wrong network?</span>' + v.cands.map(function (c) {
        return '<button class="pd-choice' + (c.ip === v.ip ? " on" : "") + '" data-do="net" data-arg="' + esc(c.ip) + '"' +
          (c.ip === v.ip ? ' aria-current="true"' : "") + '>' + esc(c.label) + '</button>';
      }).join("") + '</div>';
    }
    if (v.remembered) more += '<div class="pd-row"><span>' + (v.remembered === 1 ? "1 phone is" : v.remembered + " phones are") +
      ' remembered.</span><button class="pd-link danger" data-do="forget">Forget all phones</button></div>';
    if (v.ankiconnect) more += '<p class="pd-warn">' + esc(ANKICONNECT) + '</p>';
    var help = '<div class="pd-help" id="pd-help" hidden><h2>Phone not connecting?</h2><ol>' +
      HELP.map(function (t) { return "<li>" + esc(t) + "</li>"; }).join("") + '</ol>' +
      (v.cands.length > 1 ? '<p><a href="#" data-do="more">Choose another network</a> under More.</p>' : "") + '</div>';
    return '<h1>Phone remote</h1>' +
      '<p class="pd-lead">Scan with your phone’s camera. Your phone and this computer need to be on the same Wi-Fi. The first time, your phone shows you how it works.</p>' + qr +
      '<p class="pd-or" id="pd-or">Or open <b class="pd-sel">' + esc(v.url) + '</b> on your phone and type <b class="pd-code pd-sel">' + esc(v.code || "…") + '</b></p>' +
      '<div class="pd-center"><button class="pd-link" data-do="copy" id="pd-copy">Copy address</button></div>' +
      '<div class="pd-status" role="status" aria-live="polite">' + phones + '</div>' +
      '<label class="pd-switch"><span><span class="pd-k">Show the card on my phone</span><small>Off: buttons, deck names and counts. On: the card too, with its pictures (sound plays on this computer). ' +
      'Others on this Wi-Fi could read it, so leave it off on shared networks.</small></span>' +
      '<input type="checkbox" role="switch" id="pd-card"' + (v.show_card ? " checked" : "") + '></label>' +
      help +
      '<div class="pd-actions"><button class="pd-btn danger" data-do="off">Turn off</button></div>' +
      '<button class="pd-more" id="pd-more-btn" aria-expanded="' + moreOpen + '" aria-controls="pd-more">More</button>' +
      '<div class="pd-more-wrap' + (moreOpen ? " open" : "") + '" id="pd-more"><div class="pd-more-in">' + more + '</div></div>' +
      credit();
  }

  function draw() {
    var key = JSON.stringify(v);
    if (key === lastKey) return;
    lastKey = key;
    var focusId = document.activeElement && document.activeElement.id;
    root.innerHTML = v.on ? on() : off();
    if (focusId && document.getElementById(focusId)) document.getElementById(focusId).focus();
    var stop = document.getElementById("pd-stop");
    if (stop) stop.addEventListener("change", function () { send("auto_stop", stop.value); });
    var card = document.getElementById("pd-card");
    if (card) card.addEventListener("change", function () { send("show_card", card.checked ? "1" : "0"); });
    var mb = document.getElementById("pd-more-btn");
    if (mb) mb.addEventListener("click", function () { toggleMore(); });
    help();
    fit();
  }

  function toggleMore(force) {
    moreOpen = force === undefined ? !moreOpen : force;
    var w = document.getElementById("pd-more"), b = document.getElementById("pd-more-btn");
    if (w) w.classList.toggle("open", moreOpen);
    if (b) b.setAttribute("aria-expanded", String(moreOpen));
    // the window makes room before More unfolds into it, and closes up once it has folded away (280 ms)
    var inner = w && w.firstChild;
    if (moreOpen && inner) fit(root.offsetHeight + inner.scrollHeight - inner.offsetHeight);
    setTimeout(fit, 300);
  }

  function help() {
    // after 45 seconds with no phone, the checklist opens by itself
    clearTimeout(helpTimer);
    var el = document.getElementById("pd-help");
    if (!el) return;
    if (v.phones.length) { waitSince = 0; return; }
    if (!waitSince) waitSince = Date.now();
    var left = 45000 - (Date.now() - waitSince);
    if (left <= 0) { el.hidden = false; return; }
    helpTimer = setTimeout(function () { el.hidden = false; fit(); }, left);
  }

  // the window takes the height of what it shows (phone_dialog fit): the page's own block (its layout height: the
  // leave fade scales it), as the document is never shorter than the window (body min-height 100vh); or `want`
  function fit(want) {
    requestAnimationFrame(function () { send("fit", want > 0 ? want : root.offsetHeight); });
  }

  document.addEventListener("click", function (e) {
    var t = e.target.closest("[data-do]");
    if (!t) return;
    e.preventDefault();
    var verb = t.getAttribute("data-do"), arg = t.getAttribute("data-arg");
    if (verb === "more") { toggleMore(true); return; }
    if (verb === "copy") {
      send("copy");
      t.textContent = "Copied";
      setTimeout(function () { if (t.isConnected) t.textContent = "Copy address"; }, 1500);
      return;
    }
    send(verb, arg === null ? undefined : arg);
  });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") send("close"); });
  document.addEventListener("pointerdown", function (e) {
    var b = e.target.closest(".pd-btn, .pd-choice");
    if (b) b.classList.add("down");
  });
  document.addEventListener("pointerup", function () {
    document.querySelectorAll(".down").forEach(function (b) { b.classList.remove("down"); });
  });

  window.lumenPhoneDlg = {
    set: function (view) { v = view; draw(); },
    // a phone started studying: the page settles back and fades while the window does (and returns the same way)
    leave: function (on) { if (root) root.classList.toggle("leaving", !!on); }
  };

  function boot() {
    root = document.createElement("main");
    root.className = "pd";
    document.body.appendChild(root);
    // pycmd only exists once Anki's bridge has connected (just after the page is ready), so wait for it
    var tries = 0;
    (function ready() {
      if (typeof pycmd === "function") send("ready");
      else if (++tries < 200) setTimeout(ready, 50);
    })();
  }
  if (document.body) boot(); else document.addEventListener("DOMContentLoaded", boot);
})();
