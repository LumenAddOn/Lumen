/* Lumen party: the Arcade battle's games on a phone. Snake, Glide and Breakout with the rules of Lumen's own
   games (web/games.js: Snake's speed-up every 5 bites, Glide's gravity and flap, Breakout's layouts), drawn
   simply so an older phone keeps up: one canvas, no shadows, no pictures, at most 2 device pixels per pixel.

   Fair: everyone's game is made from the same seed (the food, the gates, the bricks and the launch angles
   come in the same order on every phone), and a round lasts the same time for everyone. A crash costs a
   moment and starts a new run; the score keeps adding up, so nobody sits out. The page reports the score
   about once a second (party.js); the server checks it is possible (party_games.check_score).

   Touch first: Snake turns on a swipe, Glide rises on a tap, Breakout's paddle follows your finger (a tap
   launches the ball). Keys work too. It pauses when the page is hidden (another app, the screen locked),
   and with Reduce motion there are no flashes or bursts, only the game itself.

   LumenArcade.start(host, {game, seed, endsAt (performance.now() time), reduced, onScore(score, runs, final)})
   returns {stop()}. */
(function () {
  "use strict";
  function rng(seed) {   // mulberry32: small, fast and the same on every phone
    var a = seed >>> 0;
    return function () {
      a = (a + 0x6D2B79F5) >>> 0;
      var t = a;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function css(name, fallback) {
    var v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    return v || fallback;
  }

  function start(host, o) {
    var cv = document.createElement("canvas");
    cv.className = "gcv";
    cv.setAttribute("role", "img");
    host.textContent = "";
    host.appendChild(cv);
    var note = document.createElement("p");
    note.className = "gnote";
    host.appendChild(note);
    var ctx = cv.getContext("2d");
    var C = { bg: css("--surface", "#fff"), ink: css("--text", "#1d1d1f"), soft: css("--line", "rgba(0,0,0,.1)"),
      accent: css("--accent", "#0a84ff"), good: css("--good", "#2f9e44"), again: css("--again", "#e5484d"),
      hard: css("--hard", "#c27c0e"), easy: css("--easy", "#0a84ff") };
    var W = 360, H = 560, scale = 1, dpr = Math.min(2, window.devicePixelRatio || 1);
    var score = 0, runs = 1, lastSent = -1, sentAt = 0, live = true, paused = false, raf = 0, prev = 0, over = false;
    var game = { snake: snake, glide: glide, breakout: breakout }[o.game] || snake;
    var g = null;

    function size() {
      var r = host.getBoundingClientRect();
      var w = Math.max(200, r.width), h = Math.max(240, r.height - 28);
      W = 360;
      H = Math.round(Math.max(420, Math.min(760, W * h / w)));
      scale = Math.min(w / W, h / H);
      cv.style.width = Math.round(W * scale) + "px";
      cv.style.height = Math.round(H * scale) + "px";
      cv.width = Math.round(W * scale * dpr);
      cv.height = Math.round(H * scale * dpr);
      ctx.setTransform(scale * dpr, 0, 0, scale * dpr, 0, 0);
      if (g && g.resize) g.resize();
    }
    function add(n) { score += n; }
    function say(text) { note.textContent = text || ""; }
    function report(final) {
      var now = performance.now();
      if (final || (score !== lastSent && now - sentAt >= 1000)) {
        lastSent = score;
        sentAt = now;
        try { o.onScore(score, runs, !!final); } catch (e) { /* ignore */ }
      }
    }
    // a crash: a moment's pause, then a new run (the score keeps adding up)
    var down = 0;
    function crash(ms) {
      if (down) return;
      down = performance.now() + (ms || 1100);
      if (navigator.vibrate) try { navigator.vibrate(30); } catch (e) { /* ignore */ }
      say("Ouch! Again in a moment");
    }
    function frame(now) {
      raf = 0;
      if (!live) return;
      var dt = Math.min(0.05, prev ? (now - prev) / 1000 : 0);
      prev = now;
      if (now >= o.endsAt) {
        over = true;
        g.draw(true);
        say("Time’s up");
        report(true);
        live = false;
        return;
      }
      if (down && now >= down) {
        down = 0;
        runs++;
        g.reset();
        say(g.hint);
      }
      if (!paused && !down) g.step(dt);
      g.draw(false);
      report(false);
      raf = requestAnimationFrame(frame);
    }
    function vis() {
      paused = document.visibilityState !== "visible";
      prev = 0;
      if (!paused && live && !raf) raf = requestAnimationFrame(frame);
    }

    // ------------------------------------------------------------ Snake
    function snake() {
      var R = rng(o.seed), COLS = 14, ROWS = 22, cell = W / COLS;
      var body, dir, queue, food, eaten, speed, acc, level;
      function free(x, y) { return !body.some(function (b) { return b[0] === x && b[1] === y; }); }
      function place() {
        for (var k = 0; k < 400; k++) {
          var f = [Math.floor(R() * COLS), Math.floor(R() * ROWS)];
          if (free(f[0], f[1])) return f;
        }
        return [0, 0];
      }
      var self = {
        hint: "Swipe to turn",
        resize: function () { ROWS = Math.max(16, Math.floor(H / cell)); },
        reset: function () {
          var y = Math.floor(ROWS / 2);
          body = [[5, y], [4, y], [3, y]]; dir = [1, 0]; queue = []; eaten = 0; speed = 0.15; acc = 0; level = 1;
          food = place();
        },
        turn: function (d) {
          var last = queue.length ? queue[queue.length - 1] : dir;
          if ((d[0] !== -last[0] || d[1] !== -last[1]) && (d[0] !== last[0] || d[1] !== last[1]) && queue.length < 3) queue.push(d);
        },
        step: function (dt) {
          acc += dt;
          while (acc >= speed && !down) {
            acc -= speed;
            if (queue.length) dir = queue.shift();
            var h = [body[0][0] + dir[0], body[0][1] + dir[1]];
            if (h[0] < 0 || h[1] < 0 || h[0] >= COLS || h[1] >= ROWS || !free(h[0], h[1])) { crash(); return; }
            body.unshift(h);
            if (h[0] === food[0] && h[1] === food[1]) {
              eaten++;
              add(10);
              if (eaten % 5 === 0) { level++; speed = Math.max(0.075, speed - 0.012); }
              food = place();
            } else body.pop();
          }
        },
        draw: function () {
          ctx.fillStyle = C.bg; ctx.fillRect(0, 0, W, H);
          ctx.strokeStyle = C.soft; ctx.lineWidth = 2; ctx.strokeRect(1, 1, W - 2, ROWS * cell - 2);
          ctx.fillStyle = C.again;
          ctx.beginPath(); ctx.arc((food[0] + 0.5) * cell, (food[1] + 0.5) * cell, cell * 0.36, 0, 7); ctx.fill();
          for (var i = body.length - 1; i >= 0; i--) {
            var b = body[i];
            ctx.fillStyle = i === 0 ? C.accent : C.good;
            ctx.globalAlpha = i === 0 ? 1 : Math.max(0.55, 1 - i * 0.02);
            ctx.beginPath();
            if (ctx.roundRect) ctx.roundRect(b[0] * cell + 1.5, b[1] * cell + 1.5, cell - 3, cell - 3, cell * 0.3); else ctx.rect(b[0] * cell + 1.5, b[1] * cell + 1.5, cell - 3, cell - 3);
            ctx.fill();
          }
          ctx.globalAlpha = 1;
          if (down) { ctx.fillStyle = "rgba(0,0,0,.18)"; ctx.fillRect(0, 0, W, H); }
        }
      };
      self.resize();
      self.reset();
      return self;
    }

    // ------------------------------------------------------------ Glide
    function glide() {
      var GRAV = 1250, FLAP = -390, FALL = 540, BX = 90, HIT = 11, GW = 54, STEP = 1 / 120;
      var y, vy, dist, gates, n, acc, speed, passed, started;
      function gateAt(i) {   // the i-th gate is the same on every phone and every run
        var r = rng((o.seed + i * 7919) >>> 0), gap = Math.max(118, 150 - Math.min(10, i) * 3);
        return { i: i, gx: 340 + i * 210, gap: gap, cy: 90 + gap / 2 + r() * (H - 180 - gap), passed: false };
      }
      var self = {
        hint: "Tap to rise",
        reset: function () {
          y = H * 0.42; vy = 0; dist = 0; gates = []; n = 0; acc = 0; speed = 140; passed = 0; started = false;
          while (gates.length < 4) gates.push(gateAt(n++));
        },
        flap: function () { if (down || over) return; started = true; vy = FLAP; },
        step: function (dt) {
          if (!started) return;
          acc += dt;
          while (acc >= STEP && !down) {
            acc -= STEP;
            speed = Math.min(230, 140 + passed * 4);
            dist += speed * STEP;
            vy = Math.min(FALL, vy + GRAV * STEP);
            y += vy * STEP;
            if (y < HIT) { y = HIT; vy = Math.max(0, vy); }
            if (y > H - 24 - HIT) { crash(); return; }
            for (var k = 0; k < gates.length; k++) {
              var gt = gates[k], x = gt.gx - dist;
              if (!gt.passed && x + GW < BX - HIT) { gt.passed = true; passed++; add(10); }
              else if (x < BX + HIT && x + GW > BX - HIT && (y - HIT < gt.cy - gt.gap / 2 || y + HIT > gt.cy + gt.gap / 2)) { crash(); return; }
            }
            if (gates[0].gx - dist < -GW - 20) { gates.shift(); gates.push(gateAt(n++)); }
          }
        },
        draw: function () {
          ctx.fillStyle = C.bg; ctx.fillRect(0, 0, W, H);
          ctx.fillStyle = C.soft; ctx.fillRect(0, H - 24, W, 24);
          ctx.fillStyle = C.good;
          gates.forEach(function (gt) {
            var x = gt.gx - dist;
            if (x > W || x < -GW) return;
            ctx.beginPath();
            if (ctx.roundRect) { ctx.roundRect(x, -12, GW, gt.cy - gt.gap / 2 + 12, 10); ctx.roundRect(x, gt.cy + gt.gap / 2, GW, H - 24 - (gt.cy + gt.gap / 2) + 12, 10); }
            else { ctx.rect(x, 0, GW, gt.cy - gt.gap / 2); ctx.rect(x, gt.cy + gt.gap / 2, GW, H - 24 - (gt.cy + gt.gap / 2)); }
            ctx.fill();
          });
          ctx.fillStyle = C.accent;
          ctx.beginPath(); ctx.arc(BX, y, 15, 0, 7); ctx.fill();
          ctx.fillStyle = "#fff"; ctx.beginPath(); ctx.arc(BX + 5, y - 4, 4, 0, 7); ctx.fill();
          if (!started && !down && !over) {
            ctx.fillStyle = C.ink; ctx.globalAlpha = 0.6; ctx.font = "600 17px -apple-system, system-ui, sans-serif"; ctx.textAlign = "center";
            ctx.fillText("Tap to start", W / 2, H * 0.62); ctx.globalAlpha = 1;
          }
          if (down) { ctx.fillStyle = "rgba(0,0,0,.18)"; ctx.fillRect(0, 0, W, H); }
        }
      };
      self.reset();
      return self;
    }

    // ------------------------------------------------------------ Breakout
    function breakout() {
      var COLS = 8, BW = 40, BH = 16, GAP = 4, X0 = (360 - (COLS * BW + (COLS - 1) * GAP)) / 2, Y0 = 50;
      var COLORS = [C.again, C.hard, "#e6b800", C.good, "#3fb6e6", "#a463e0"];
      var LAYOUTS = [
        function (r) { return r < 4; },
        function (r, c) { return r < 6 && Math.abs(c - 3.5) <= r + 0.5; },
        function (r, c) { return r < 6 && (r + c) % 2 === 0; },
        function (r, c) { return r < 6 && (c < 2 || c > 5 || r === 0 || r === 5); },
        function (r, c) { return r < 6 && Math.abs(c - 3.5) + Math.abs(r - 2.5) <= 3.5; }
      ];
      var R = rng(o.seed), bricks, pad, ball, wall = 0;
      function build() {
        var f = LAYOUTS[wall % LAYOUTS.length];
        bricks = [];
        for (var r = 0; r < 6; r++) for (var c = 0; c < COLS; c++) if (f(r, c)) bricks.push({ x: X0 + c * (BW + GAP), y: Y0 + r * (BH + GAP), c: COLORS[r % COLORS.length], alive: true });
      }
      function speedNow() { return 330 * (1 + Math.min(6, wall) * 0.08); }
      function stuck() { return { x: pad.x + pad.w / 2, y: pad.y - 9, vx: 0, vy: 0, r: 7, stuck: true }; }
      var self = {
        hint: "Slide to move · tap to launch",
        reset: function () {
          if (!pad) pad = { w: 84, h: 12, x: W / 2 - 42, y: H - 46 };
          pad.y = H - 46;
          if (!bricks) build();
          ball = stuck();
        },
        resize: function () { if (pad) pad.y = H - 46; },
        move: function (x) { pad.x = Math.max(0, Math.min(W - pad.w, x - pad.w / 2)); },
        nudge: function (dx) { pad.x = Math.max(0, Math.min(W - pad.w, pad.x + dx)); },
        launch: function () {
          if (!ball || !ball.stuck || down || over) return;
          var a = -Math.PI / 2 + (R() - 0.5) * 0.8;
          ball.stuck = false; ball.vx = Math.cos(a) * speedNow(); ball.vy = Math.sin(a) * speedNow();
        },
        step: function (dt) {
          for (var k = 0; k < 4; k++) {
            var h = dt / 4;
            if (ball.stuck) { ball.x = pad.x + pad.w / 2; ball.y = pad.y - 9; return; }
            ball.x += ball.vx * h; ball.y += ball.vy * h;
            if (ball.x < ball.r || ball.x > W - ball.r) { ball.vx *= -1; ball.x = Math.max(ball.r, Math.min(W - ball.r, ball.x)); }
            if (ball.y < ball.r) ball.vy = Math.abs(ball.vy);
            if (ball.vy > 0 && ball.y + ball.r >= pad.y && ball.y < pad.y + pad.h && ball.x > pad.x - 6 && ball.x < pad.x + pad.w + 6) {
              var hit = (ball.x - (pad.x + pad.w / 2)) / (pad.w / 2), sp = Math.hypot(ball.vx, ball.vy), a = -Math.PI / 2 + hit * 1.05;
              ball.vx = Math.cos(a) * sp; ball.vy = Math.sin(a) * sp;
            }
            for (var i = 0; i < bricks.length; i++) {
              var b = bricks[i];
              if (!b.alive || ball.x + ball.r < b.x || ball.x - ball.r > b.x + BW || ball.y + ball.r < b.y || ball.y - ball.r > b.y + BH) continue;
              b.alive = false; add(10);
              var ox = Math.min(ball.x + ball.r - b.x, b.x + BW - (ball.x - ball.r)), oy = Math.min(ball.y + ball.r - b.y, b.y + BH - (ball.y - ball.r));
              if (ox < oy) ball.vx *= -1; else ball.vy *= -1;
              break;
            }
            if (ball.y > H + 20) { crash(900); return; }
          }
          if (bricks.every(function (b) { return !b.alive; })) { add(100); wall++; build(); ball = stuck(); }
        },
        draw: function () {
          ctx.fillStyle = C.bg; ctx.fillRect(0, 0, W, H);
          bricks.forEach(function (b) {
            if (!b.alive) return;
            ctx.fillStyle = b.c; ctx.beginPath();
            if (ctx.roundRect) ctx.roundRect(b.x, b.y, BW, BH, 5); else ctx.rect(b.x, b.y, BW, BH);
            ctx.fill();
          });
          ctx.fillStyle = C.ink; ctx.beginPath();
          if (ctx.roundRect) ctx.roundRect(pad.x, pad.y, pad.w, pad.h, 6); else ctx.rect(pad.x, pad.y, pad.w, pad.h);
          ctx.fill();
          ctx.fillStyle = C.accent; ctx.beginPath(); ctx.arc(ball.x, ball.y, ball.r, 0, 7); ctx.fill();
          if (down) { ctx.fillStyle = "rgba(0,0,0,.18)"; ctx.fillRect(0, 0, W, H); }
        }
      };
      self.reset();
      return self;
    }

    // ------------------------------------------------------------ input: swipes, taps, a finger, keys
    var sx = 0, sy = 0, tracking = false;
    function local(e) { var r = cv.getBoundingClientRect(); return (e.clientX - r.left) / scale; }
    function onDown(e) {
      sx = e.clientX; sy = e.clientY; tracking = true;
      if (o.game === "glide") { e.preventDefault(); g.flap(); }
      if (o.game === "breakout") { e.preventDefault(); g.move(local(e)); try { cv.setPointerCapture(e.pointerId); } catch (x) { /* ignore */ } }
    }
    function onMove(e) {
      if (o.game === "breakout" && tracking) { e.preventDefault(); g.move(local(e)); }
      if (o.game === "snake" && tracking) {
        var dx = e.clientX - sx, dy = e.clientY - sy;
        if (Math.max(Math.abs(dx), Math.abs(dy)) > 18) {   // a swipe counts as soon as it's clear which way
          g.turn(Math.abs(dx) > Math.abs(dy) ? [dx > 0 ? 1 : -1, 0] : [0, dy > 0 ? 1 : -1]);
          sx = e.clientX; sy = e.clientY;
        }
      }
    }
    function onUp(e) {
      if (o.game === "breakout" && tracking && Math.hypot(e.clientX - sx, e.clientY - sy) < 12) g.launch();
      tracking = false;
    }
    function onKey(e) {
      var k = e.key;
      if (o.game === "snake") {
        var m = { ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] }[k];
        if (m) { e.preventDefault(); g.turn(m); }
      } else if (o.game === "glide" && (k === " " || k === "ArrowUp")) { e.preventDefault(); g.flap(); }
      else if (o.game === "breakout") {
        if (k === "ArrowLeft" || k === "ArrowRight") { e.preventDefault(); g.nudge(k === "ArrowLeft" ? -36 : 36); }
        if (k === " ") { e.preventDefault(); g.launch(); }
      }
    }
    host.addEventListener("pointerdown", onDown, { passive: false });
    host.addEventListener("pointermove", onMove, { passive: false });
    host.addEventListener("pointerup", onUp);
    host.addEventListener("pointercancel", onUp);
    document.addEventListener("keydown", onKey);
    document.addEventListener("visibilitychange", vis);
    window.addEventListener("resize", size);

    g = game();
    size();
    say(g.hint);
    cv.setAttribute("aria-label", { snake: "Snake: swipe to turn", glide: "Glide: tap to rise", breakout: "Breakout: slide to move the paddle, tap to launch" }[o.game] || "Game");
    raf = requestAnimationFrame(frame);
    return {
      stop: function () {
        live = false;
        if (raf) cancelAnimationFrame(raf);
        raf = 0;
        host.removeEventListener("pointerdown", onDown);
        host.removeEventListener("pointermove", onMove);
        host.removeEventListener("pointerup", onUp);
        host.removeEventListener("pointercancel", onUp);
        document.removeEventListener("keydown", onKey);
        document.removeEventListener("visibilitychange", vis);
        window.removeEventListener("resize", size);
      },
      score: function () { return score; }
    };
  }
  window.LumenArcade = { start: start };
})();
