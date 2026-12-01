// The Party player's page (web/party: index.html, party.css, party.js) in a real browser (Playwright's Chromium),
// served from the tree with a stand-in for the party's API (the views come from party_engine.Game.view_for's shape):
// the Snake arena's steering pad (an inverted T before, during and after presses, by touch and mouse, released
// inside or outside the pad, with reduced motion), and the landscape phone screens (the join card fits without
// scrolling, a typed answer's field takes the width under the question, choices stay beside it, the keyboard up).
// node tests/js/party_page.test.cjs prints one JSON line: {"n": checks, "fails": [...]}, or {"skipped": why}.
const fs = require("fs");
const path = require("path");

let chromium;
try { ({ chromium } = require("playwright")); } catch (e) { console.log(JSON.stringify({ skipped: "no playwright" })); process.exit(0); }

const WEB = path.join(__dirname, "..", "..", "web");
const fails = [];
let n = 0;
const ok = (name, cond, info) => { n++; if (!cond) fails.push(name + (info === undefined ? "" : ": " + JSON.stringify(info))); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const ORIGIN = "http://192.168.1.20:28490";
const FILES = { "/": ["party/index.html", "text/html"], "/party.js": ["party/party.js", "text/javascript"], "/party.css": ["party/party.css", "text/css"],
  "/arcade.js": ["party/arcade.js", "text/javascript"], "/icon-180.png": ["phone/icon-180.png", "image/png"] };

const UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1";
const phoneOf = (w, h, extra) => Object.assign({ viewport: { width: w, height: h }, deviceScaleFactor: 2, isMobile: true, hasTouch: true, userAgent: UA }, extra || {});

// one phone: the page plus a party that answers with whatever view the test sets
async function phone(browser, dev, { joined = true, hash = "" } = {}) {
  const ctx = await browser.newContext(dev);
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const party = { seq: 1, view: { seq: 1, party: "p1", phase: "lobby", players: 2, mode: "quiz", me: { name: "Ann", avatar: "🦀", score: 0, streak: 0 } }, sent: [] };
  party.set = (v) => { party.seq++; party.view = Object.assign({ party: "p1", players: 2, mode: "quiz", me: { name: "Ann", avatar: "🦀", score: 0, streak: 0, rank: 1, of: 2 } }, v, { seq: party.seq }); };
  await page.route(ORIGIN + "/**", async (route) => {
    const u = new URL(route.request().url());
    const json = (body, status) => route.fulfill({ status: status || 200, contentType: "application/json", body: JSON.stringify(body) });
    if (FILES[u.pathname] && route.request().method() === "GET") {
      const [f, type] = FILES[u.pathname];
      return route.fulfill({ status: 200, contentType: type, body: fs.readFileSync(path.join(WEB, f)) });
    }
    if (u.pathname === "/api/hello") return json({ party: "p1", phase: "lobby", full: false });
    if (u.pathname === "/api/state") {
      const since = u.searchParams.get("since");
      for (let i = 0; i < 40 && since !== null && Number(since) === party.seq; i++) await sleep(50);   // a long poll, short
      return json(party.view);
    }
    if (u.pathname === "/api/answer") { party.sent.push(JSON.parse(route.request().postData() || "{}")); return json({ ok: true }); }
    if (u.pathname === "/api/join") return json({ token: "t".repeat(43), party: "p1" });
    return json({}, 404);
  });
  if (joined) await page.addInitScript(() => { try { localStorage.setItem("lumen-party", JSON.stringify({ party: "p1", token: "t".repeat(43) })); } catch (e) { /* */ } });
  await page.goto(ORIGIN + "/" + hash);
  return { ctx, page, party, errors };
}
const screen = (p, want, ms = 5000) => p.page.waitForFunction((w) => (document.body.dataset.screen + ":" + (document.body.dataset.mode || "")).startsWith(w), want, { timeout: ms }).then(() => true, () => false);

const Q = {
  type: { id: 11, n: 1, of: 5, kind: "type", badge: "Type the answer", html: "Antidote for heparin?", hint: "", pictures: 0, limit: 20 },
  words: { id: 12, n: 2, of: 5, kind: "words", badge: "Type the key words", html: "What does a loop diuretic do to the kidney's handling of calcium?", hint: "", pictures: 0, limit: 30 },
  pick: { id: 13, n: 3, of: 5, kind: "pick", badge: "Pick one", html: "Drug class of lisinopril?", hint: "", pictures: 0, limit: 20, choices: ["Beta blocker", "ACE inhibitor", "Statin", "Loop diuretic"] },
  arena: { id: 14, n: 1, of: 1, kind: "arena", badge: "Snake arena", html: "", hint: "", pictures: 0, limit: 60, w: 28, h: 18 },
};
const open = (q, mine) => ({ phase: "open", q: Object.assign({ opensIn: 0, closesIn: q.limit * 1000 }, q), mine: mine || {} });
const SNAKE = { color: "#ff453a", colorName: "red", alive: true, len: 3, score: 0 };

// ------------------------------------------------------------ geometry read on the page
const PAD = () => {
  const o = {};
  document.querySelectorAll("#ph-pad [data-d]").forEach((b) => {
    const r = b.getBoundingClientRect(), cs = getComputedStyle(b);
    o[b.dataset.d] = { cx: Math.round(r.left + r.width / 2), cy: Math.round(r.top + r.height / 2), bottom: Math.round(r.bottom), right: Math.round(r.right),
      cls: b.className, bg: cs.backgroundColor, tf: cs.transform, filter: cs.filter };
  });
  o.vw = innerWidth; o.vh = innerHeight;
  return o;
};
const ARROWS = ["u", "d", "l", "r"];
const tShape = (p) => ARROWS.every((k) => p[k]) && p.u.cy < p.d.cy - 20 && Math.abs(p.l.cy - p.d.cy) <= 3 && Math.abs(p.r.cy - p.d.cy) <= 3 &&
  p.l.cx < p.d.cx - 20 && p.d.cx < p.r.cx - 20 && Math.abs(p.u.cx - p.d.cx) <= 3;
const samePlace = (a, b) => ARROWS.every((k) => Math.abs(a[k].cx - b[k].cx) <= 3 && Math.abs(a[k].cy - b[k].cy) <= 3);
const quiet = (p, k) => p[k].bg === p.quietBg && p[k].tf === "none" && !/\bheld\b/.test(p[k].cls);
const allQuiet = (p) => ARROWS.every((k) => quiet(p, k));
async function pad(p, quietBg) { const o = await p.page.evaluate(PAD); o.quietBg = quietBg; return o; }
const TYPEGEO = () => {
  const i = document.getElementById("ans-in"), go = document.getElementById("ans-go"), c = document.getElementById("ph-card").getBoundingClientRect(), s = document.getElementById("ph-stage").getBoundingClientRect();
  const r = i.getBoundingClientRect(), g = go.getBoundingClientRect(), cs = getComputedStyle(i), cx = document.createElement("canvas").getContext("2d");
  cx.font = cs.fontWeight + " " + cs.fontSize + " " + cs.fontFamily;
  const need = cx.measureText(i.placeholder).width + parseFloat(cs.paddingLeft) + parseFloat(cs.paddingRight) + 2;
  return { vw: innerWidth, vh: innerHeight, inL: Math.round(r.left), inW: Math.round(r.width), inT: Math.round(r.top), inB: Math.round(r.bottom), need: Math.ceil(need),
    goR: Math.round(g.right), goB: Math.round(g.bottom), cardT: Math.round(c.top), cardB: Math.round(c.bottom), cardL: Math.round(c.left), cardR: Math.round(c.right), stageH: Math.round(s.height),
    kb: document.documentElement.classList.contains("kb"), land: document.documentElement.classList.contains("sz-land") };
};
const JOINGEO = () => {
  const go = document.getElementById("join-go").getBoundingClientRect(), nm = document.getElementById("name-in").getBoundingClientRect(), f = document.getElementById("join-form").getBoundingClientRect();
  const code = document.getElementById("code-box"), ci = document.getElementById("code-in").getBoundingClientRect();
  return { vw: innerWidth, vh: innerHeight, goB: Math.round(go.bottom), docH: document.documentElement.scrollHeight, code: !code.hidden, formW: Math.round(f.width),
    nameW: Math.round(nm.width), nameT: Math.round(nm.top), codeT: Math.round(ci.top), codeW: Math.round(ci.width), land: document.documentElement.classList.contains("sz-land") };
};

(async () => {
  let browser;
  try { browser = await chromium.launch(); } catch (e) { console.log(JSON.stringify({ skipped: "no browser: " + String(e.message).slice(0, 120) })); return; }
  try {
    // ================================================================ the steering pad (iPhone SE, portrait)
    for (const reduce of [false, true]) {
      const tag = reduce ? " (reduced motion)" : "";
      const p = await phone(browser, phoneOf(375, 667, reduce ? { reducedMotion: "reduce" } : {}));
      await screen(p, "s-lobby");
      p.party.set(open(Q.arena, SNAKE));
      ok("arena: the pad shows" + tag, await screen(p, "s-play:pad"));
      await sleep(250);
      const quietBg = await p.page.evaluate(() => getComputedStyle(document.querySelector('#ph-pad [data-d="l"]')).backgroundColor);
      const b0 = await pad(p, quietBg);
      ok("pad before any press: up on top; left, down, right below" + tag, tShape(b0), b0);
      ok("pad before any press: no arrow looks pressed (Down included)" + tag, allQuiet(b0), b0);
      // a tap on each arrow (touch): it steers, and the pad looks the same after
      for (const d of ARROWS) {
        await p.page.tap(`#ph-pad [data-d="${d}"]`);
        await sleep(400);
        const a = await pad(p, quietBg);
        ok(`pad after a tap on ${d}: same layout, nothing pressed` + tag, samePlace(b0, a) && tShape(a) && allQuiet(a), a);
      }
      await sleep(200);
      ok("each tap steered once, the right way" + tag, JSON.stringify(p.party.sent.map((s) => s.dir)) === JSON.stringify(ARROWS), p.party.sent);
      // a finger holds Down: only Down looks pressed, in its own cell; lifting it clears it
      const cdp = await p.ctx.newCDPSession(p.page);
      await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x: b0.d.cx, y: b0.d.cy, id: 3 }] });
      await sleep(150);
      let h = await pad(p, quietBg);
      ok("holding Down: it looks pressed" + tag, /\bheld\b/.test(h.d.cls) && h.d.bg !== quietBg, h.d);
      ok("holding Down: it stays in its cell, the pad keeps its shape" + tag, samePlace(b0, h) && tShape(h), h);
      ok("holding Down: the other arrows look normal" + tag, ["u", "l", "r"].every((k) => quiet(h, k)), h);
      ok("holding Down, pressed look" + tag, reduce ? h.d.tf === "none" && /brightness/.test(h.d.filter) : h.d.tf !== "none", h.d);
      await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
      await sleep(400);
      let a = await pad(p, quietBg);
      ok("lifting the finger off Down: nothing looks pressed" + tag, allQuiet(a) && samePlace(b0, a), a);
      // two fingers (pointers 4 and 5): Left held, Right pressed and lifted; Left stays pressed until its own finger lifts
      const finger = (type, id, d) => p.page.evaluate(([type, id, d]) => {
        const t = d ? document.querySelector(`#ph-pad [data-d="${d}"]`) : window;
        t.dispatchEvent(new PointerEvent(type, { pointerId: id, pointerType: "touch", isPrimary: id === 4, bubbles: true, cancelable: true }));
      }, [type, id, d]);
      await finger("pointerdown", 4, "l");
      await finger("pointerdown", 5, "r");
      await finger("pointerup", 5, "r");
      await sleep(400);
      h = await pad(p, quietBg);
      ok("two fingers: Right lifted, Left still held" + tag, /\bheld\b/.test(h.l.cls) && quiet(h, "r") && samePlace(b0, h), h);
      await finger("pointerup", 4, "");
      await sleep(400);
      ok("two fingers: both lifted, nothing pressed" + tag, allQuiet(await pad(p, quietBg)));
      // a mouse press on Up, released outside the pad
      await p.page.mouse.move(b0.u.cx, b0.u.cy);
      await p.page.mouse.down();
      await sleep(120);
      h = await pad(p, quietBg);
      ok("mouse on Up: Up looks pressed in its own cell, Down does not" + tag, /\bheld\b/.test(h.u.cls) && quiet(h, "d") && samePlace(b0, h), h);
      await p.page.mouse.move(10, 10, { steps: 3 });
      await p.page.mouse.up();
      await sleep(400);
      a = await pad(p, quietBg);
      ok("mouse released outside the pad: nothing looks pressed" + tag, allQuiet(a) && samePlace(b0, a), a);
      // the page loses focus while a finger is down (a call, the app switcher): no pointerup comes, the look clears
      await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x: b0.r.cx, y: b0.r.cy, id: 6 }] });
      await sleep(100);
      await p.page.evaluate(() => window.dispatchEvent(new Event("blur")));
      await sleep(400);
      ok("the page loses focus mid-press: nothing stays pressed" + tag, allQuiet(await pad(p, quietBg)));
      await cdp.send("Input.dispatchTouchEvent", { type: "touchCancel", touchPoints: [] });
      ok("no page errors (pad)" + tag, p.errors.length === 0, p.errors);
      await p.ctx.close();
    }

    // ================================================================ landscape: iPhone SE (667x375), iPhone 13 (750x342)
    for (const [w, h] of [[667, 375], [750, 342]]) {
      const tag = ` ${w}x${h}`;
      // the join card, with the room code (no link) and from the QR link
      for (const hash of ["", "#j=" + "k".repeat(22)]) {
        const p = await phone(browser, phoneOf(w, h), { joined: false, hash });
        ok("join screen" + tag, await screen(p, "s-join"));
        await sleep(400);
        const j = await p.page.evaluate(JOINGEO);
        const how = j.code ? " (room code)" : " (link)";
        ok("landscape join" + how + ": Join is in view without scrolling" + tag, j.land && j.goB <= j.vh && j.docH <= j.vh + 1, j);
        if (j.code) ok("landscape join (room code): the two fields side by side" + tag, Math.abs(j.codeT - j.nameT) <= 2 && j.codeW >= 160 && j.nameW >= 160, j);
        else ok("landscape join (link): the name field takes the card's width" + tag, j.nameW >= j.formW - 60, j);
        await p.ctx.close();
      }
      const p = await phone(browser, phoneOf(w, h));
      await screen(p, "s-lobby");
      // a typed answer: the field takes the width under the question, its placeholder fits
      for (const q of [Q.type, Q.words]) {
        p.party.set(open(q));
        await screen(p, "s-play:type");
        await sleep(350);
        const t = await p.page.evaluate(TYPEGEO);
        ok(`landscape ${q.kind}: the placeholder fits the field` + tag, t.land && t.inW >= t.need, t);
        ok(`landscape ${q.kind}: the field spans the width under the question, Send on screen` + tag,
          t.inL <= t.cardL + 2 && t.inW >= t.vw * 0.55 && t.cardB <= t.inT && t.goR <= t.vw && t.goB <= t.vh, t);
      }
      // the keyboard comes up (the visible area drops to 190 px): the field and Send sit on it, the question above
      await p.page.click("#ans-in");
      await p.page.setViewportSize({ width: w, height: 190 });
      await sleep(500);
      const k = await p.page.evaluate(TYPEGEO);
      ok("landscape, keyboard up: field and Send in view, the question above them" + tag, k.kb && k.inB <= k.vh && k.goB <= k.vh && k.stageH >= 40 && k.cardT < k.inT, k);
      await p.page.evaluate(() => document.activeElement && document.activeElement.blur());
      await p.page.setViewportSize({ width: w, height: h });
      await sleep(400);
      // choices stay beside the question
      p.party.set(open(Q.pick));
      await screen(p, "s-play:choices");
      await sleep(300);
      const c = await p.page.evaluate(() => { const b = document.getElementById("ph-bottom").getBoundingClientRect(), s = document.getElementById("ph-stage").getBoundingClientRect(); return { vw: innerWidth, botL: Math.round(b.left), stageR: Math.round(s.right) }; });
      ok("landscape pick: the choices stay beside the question" + tag, c.botL >= c.vw * 0.4 && c.stageR <= c.botL + 1, c);
      // the arena's pad, beside the snake's card
      p.party.set(open(Q.arena, SNAKE));
      await screen(p, "s-play:pad");
      await sleep(300);
      const ap = await p.page.evaluate(PAD);
      ok("landscape arena: the pad is an inverted T, on screen" + tag, tShape(ap) && ARROWS.every((d) => ap[d].bottom <= ap.vh && ap[d].right <= ap.vw), ap);
      ok("no page errors (landscape)" + tag, p.errors.length === 0, p.errors);
      await p.ctx.close();
    }

    // ================================================================ portrait (iPhone SE): the typed answer as before
    const pp = await phone(browser, phoneOf(375, 667));
    await screen(pp, "s-lobby");
    pp.party.set(open(Q.type));
    await screen(pp, "s-play:type");
    await sleep(300);
    const t = await pp.page.evaluate(TYPEGEO);
    ok("portrait type: the field spans the width under the question, its placeholder fits", !t.land && t.inW >= t.need && t.inL <= t.cardL + 2 && t.cardB <= t.inT && t.goR <= t.vw, t);
    await pp.ctx.close();
  } catch (e) {
    fails.push("crashed: " + (e && e.stack ? e.stack.slice(0, 600) : String(e)));
  } finally {
    await browser.close();
  }
  console.log(JSON.stringify({ n, fails }));
})();
