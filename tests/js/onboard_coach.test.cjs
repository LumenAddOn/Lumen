// The welcome tour (web/onboard.js) and the look around (web/coach.js) in a real browser (Playwright's Chromium):
// what the tour hands over, the ⌘K bar opened over either, the deck list card in a small window and with many
// decks, the live region, the last card's button, the theme tiles' labels, the AI step at the size a 1024x640 Anki
// window leaves the page, and the top and bottom bars' scrim (coach.py's lumenCcDim, passed in as DIM_JS).
// node tests/js/onboard_coach.test.cjs prints one JSON line: {"n": checks, "fails": [...]}, or {"skipped": why}.
const fs = require("fs");
const path = require("path");

let chromium;
try { ({ chromium } = require("playwright")); } catch (e) { console.log(JSON.stringify({ skipped: "no playwright" })); process.exit(0); }

const WEB = path.join(__dirname, "..", "..", "web");
const fails = [];
let n = 0;
const ok = (name, cond, info) => { n++; if (!cond) fails.push(name + (info === undefined ? "" : ": " + JSON.stringify(info))); };

// each theme's name, as util.THEME_LABELS gives it (test_onboard_flow.py passes it in)
const LABELS = JSON.parse(process.env.LABELS || '{"pines": "Misty pines", "ember": "Ember", "custom": "Your picture"}');
const TOUR = {
  name: "", resources: ["School or my own decks", "UWorld"], mine: [],
  brain: { providers: {}, chosen: "", ready: false, label: "", ollamaPull: "ollama pull qwen3" }, code: "CODE",
  sites: { sites: [], primary: "", signed: {}, picked: false, own: ["openevidence"] }, mac: false,
  assistant: { avatar: "pip", name: "Pip" }, looks: { theme: "pines", builtin: { pines: "" }, own: "", labels: LABELS },
  dock: { side: "centre", compact: false }, coach: { name: "Pip", mac: false, brain: false, cram: true, pic: true },
};

// the home page, near enough: the greeting, Games and Schedule, the deck list (header + rows), the tiles; with
// o.banner, the overdue banner between the greeting and the deck list (home.js nudge), as tall as Anki's (58 px); with
// o.tall, as much below the list as Anki's home screen has (its tiles), so the page can scroll as far there
const home = (rows, o = {}) => `<!doctype html><html class="lumen"><head><meta charset="utf-8">
<style>:root{--l-text:#1d1d1f;--l-accent:#0a84ff}body{margin:0;background:#cfd8dc;font-family:system-ui}
.h-head{height:110px;display:flex;align-items:flex-end;justify-content:flex-end;gap:12px;padding:0 60px 10px}
.h-decks{margin:10px 76px;background:#fff;border-radius:16px;padding:8px 10px}.h-dh{height:52px}.dn-row{height:36px;display:flex;align-items:center}
.h-tiles{height:${o.banner || o.tall ? 330 : 150}px;margin:20px 76px;background:#fff}.h-nudge{height:46px;margin:0 43px 12px;background:#fff;border-radius:14px}
.lumen-pip{position:fixed;left:172px;top:56px;width:58px;height:58px;z-index:9990;border-radius:50%;background:#5fd38d}</style>
<script>window.LOG=[];window.pycmd=function(c){LOG.push(c)};</script></head><body>
<div class="h-head"><button id="h-games">Games</button><button id="h-postpone">Schedule</button></div>
${o.banner ? `<div class="h-nudge" role="status">84 reviews are overdue. <button>Catch up</button></div>` : ""}<div class="h-card h-decks"><div class="h-dh">All Decks</div>${Array.from({ length: rows }, (_, k) => `<div class="dn-row">Deck ${k + 1}<span class="dn-tools"><button class="dn-b">*</button></span></div>`).join("")}</div>
<section class="h-tiles">tiles</section><div class="lumen-pip"></div>
<input id="chat-in" style="position:fixed;left:240px;top:120px;z-index:9988"></body></html>`;

// your assistant, as far as the tour and the coach use it (lumenMascot): it records where it's docked
const MASCOT = `(() => {
  const el = document.querySelector(".lumen-pip"); let to = null; const calls = [];
  const put = (r) => { el.style.left = r.left + "px"; el.style.top = r.top + "px"; };
  window.lumenMascot = { calls, visible: () => true, rect: () => el.getBoundingClientRect(),
    dock(f) { to = f; calls.push("dock"); put(f()); return true; },
    undock() { if (!to) return; to = null; calls.push("undock"); el.style.left = "172px"; el.style.top = "56px"; },
    follow() { if (to) put(to()); }, react() {}, speak(t) { calls.push("speak:" + t); }, onMove() { return () => {}; },
    dockedTo: () => to };
})();`;
// the ⌘K bar, in the order assistant.js does it: open (class "on", then it takes your assistant), close (gives it
// back, then clicks fall through, then "on" goes once it has left)
const BAR = `window.fakeBar = {
  open() { let b = document.querySelector(".as-root");
    if (!b) { b = document.createElement("div"); b.className = "as-root"; b.innerHTML = '<span class="as-pipslot" style="position:fixed;left:400px;top:80px;width:44px;height:44px"></span><input class="as-input">'; document.body.appendChild(b); }
    b.classList.add("on"); b.style.pointerEvents = ""; lumenMascot.dock(() => b.querySelector(".as-pipslot").getBoundingClientRect()); b.querySelector("input").focus(); },
  close() { const b = document.querySelector(".as-root"); lumenMascot.undock(); b.style.pointerEvents = "none"; b.querySelector("input").blur();
    setTimeout(() => b.classList.remove("on"), 200); } };`;

async function page(b, W, H, rows, reduce = true, o = {}) {
  const p = await b.newPage({ viewport: { width: W, height: H } });
  p.on("pageerror", (e) => fails.push("page error: " + e));
  await p.emulateMedia({ reducedMotion: reduce ? "reduce" : "no-preference" });
  await p.setContent(home(rows, o));
  for (const f of ["lumen.css", "onboard.css", "coach.css"]) await p.addStyleTag({ path: path.join(WEB, f) });
  await p.addScriptTag({ content: MASCOT + BAR });
  for (const f of ["avatars.js", "onboard.js", "coach.js"]) await p.addScriptTag({ path: path.join(WEB, f) });
  return p;
}
const wait = (p, ms) => p.waitForTimeout(ms);
const cardInfo = (p) => p.evaluate(() => {
  const r = document.getElementById("cc-root"); if (!r) return null;
  const c = r.querySelector(".cc-card").getBoundingClientRect(), s = r.querySelector(".cc-spot").getBoundingClientRect();
  return { t: r.querySelector("#cc-t").textContent, b: r.querySelector("#cc-b").innerText, next: r.querySelector(".cc-next").textContent,
    card: [c.left, c.top, c.right, c.bottom], spot: [s.left, s.top, s.right, s.bottom], said: r.querySelector(".cc-said").textContent,
    aside: r.classList.contains("aside"), focus: document.activeElement && document.activeElement.className,
    noSeat: r.querySelector(".cc-card").classList.contains("no-seat"), pad: getComputedStyle(r.querySelector(".cc-card")).paddingLeft };
});
const overlap = (a, b) => Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0])) * Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]));
async function toCard(p, title) {
  for (let k = 0; k < 9; k++) {
    const c = await cardInfo(p);
    if (!c) return c;
    if (c.t === title) { await wait(p, 120); return cardInfo(p); }   // (a frame or two to settle, on a busy computer)
    await p.click(".cc-next"); await wait(p, 60);
  }
  return cardInfo(p);
}
// walk the tour to its last step (on the theme step, pick `theme`), then press its main button
async function tourTo(p, theme) {
  for (let k = 0; k < 7; k++) {
    const step = await p.evaluate(() => [...document.querySelectorAll(".ob-dots i")].findIndex((x) => x.classList.contains("on")));
    if (step === 2 && theme) { await p.click(`.ob-look[data-t="${theme}"]`); await wait(p, 40); }
    if (step === 6) break;
    await p.click(".ob-next"); await wait(p, 60);
  }
}

(async () => {
  const b = await chromium.launch();
  try {
    // ---- 1. the hand-off carries the theme picked in the tour (the Focus sentence)
    for (const [start, pick, want] of [["pines", "midnight", false], ["midnight", "pines", true]]) {
      const p = await page(b, 1400, 836, 6);
      await p.evaluate(({ d, start }) => { const o = window.lumenCoach; window.lumenCoach = (x) => { window.CAPT = x; return o(x); };
        lumenOnboard(Object.assign({}, d, { looks: Object.assign({}, d.looks, { theme: start }), coach: Object.assign({}, d.coach, { pic: start === "pines" }) })); },
        { d: TOUR, start });
      await tourTo(p, pick);
      await p.click(".ob-next"); await wait(p, 80);
      const capt = await p.evaluate(() => window.CAPT || null);
      ok(`hand-off: ${start} then ${pick} in the tour: pic ${want}`, capt && capt.pic === want, capt && capt.pic);
      ok("hand-off: no hello card, still docked", capt && capt.skipIntro === true && capt.docked === true, capt);
      const c = await toCard(p, "Remote and Focus");
      ok(`hand-off: Focus sentence ${want ? "with" : "without"} the picture`, c && /softens the picture/.test(c.b) === want, c && c.b);
      ok("the tour's bars: dimmed while it was open, lifted on the theme step", await p.evaluate(() =>
        LOG.some((x) => /^lumen:onboard:dim:CODE:on$/.test(x)) && LOG.some((x) => /^lumen:onboard:dim:CODE:see$/.test(x))), "");
      await p.close();
    }

    // ---- 2. the look around: no-seat card, live region, Done, the deck card in a small window and with many decks
    for (const [W, H, rows] of [[1024, 506, 6], [1400, 836, 19], [900, 506, 6], [1280, 700, 12]]) {
      const p = await page(b, W, H, rows);
      await p.evaluate(() => lumenCoach({ name: "Pip", pic: true, cram: true }));
      await wait(p, 80);
      let c = await cardInfo(p);
      ok("replay starts on the hello card", c && /^Hi, I'm/.test(c.t), c && c.t);
      await p.click(".cc-next"); await wait(p, 60);
      c = await cardInfo(p);
      ok(`${W}x${H}: the Ask me card has no empty seat column`, c && c.noSeat && c.pad === "16px", c);
      ok(`${W}x${H}: a screen reader hears the new card`, c && /^Card 2 of 8: Ask me, or press Ctrl\+K\. Double-click me/.test(c.said), c && c.said);
      c = await toCard(p, "Your decks");
      const lit = c && [c.spot[0], c.spot[1], c.spot[2], c.spot[3]];
      ok(`${W}x${H}, ${rows} decks: the card doesn't cover the lit deck list`, c && overlap(c.card, lit) === 0, c && { card: c.card, spot: c.spot });
      ok(`${W}x${H}, ${rows} decks: the header and at least two rows are lit`, c && c.spot[3] - c.spot[1] >= 52 + 72, c && c.spot);
      ok(`${W}x${H}: the card is inside the window`, c && c.card[0] >= 0 && c.card[1] >= 0 && c.card[2] <= W && c.card[3] <= H, c && c.card);
      const tools = await p.evaluate(() => { const x = document.querySelector(".h-decks .dn-row.cc-tools .dn-b"); return x ? getComputedStyle(x).opacity : null; });
      ok(`${W}x${H}: the first deck's tools show while the card about them is up`, tools === "1", tools);
      ok("the deck card names its icons for a screen reader", c && /Point at a deck for star to pin it on top and pause to suspend/.test(c.said), c && c.said);
      c = await toCard(p, "Everything else is behind your picture");
      ok("the last card says Done (it opens no deck)", c && c.next === "Done", c && c.next);
      const gone = await p.evaluate(() => !document.querySelector(".cc-tools"));
      ok("the deck tools are back to waiting for the pointer after their card", gone, "");
      await p.click(".cc-next"); await wait(p, 60);
      ok("Done closes the look around and says so", await p.evaluate(() => !document.getElementById("cc-root") && LOG.includes("lumen:coach:done")), "");
      await p.close();
    }

    // ---- 2b. the overdue banner above the deck list in a small window (1024x506, what a 1024x640 Anki window leaves):
    // the list fits with the card under it once higher up, so the page glides up just that far (with the light, on its
    // curve, no jump, no overshoot) and the whole list is lit; Games brings it back; a wheel takes over mid-glide;
    // reduced motion goes straight there. And a long list (19 decks) under the banner glides to its top the same way.
    // (frames: each animation frame's scroll, the list's and the light's rects, from just before Next is pressed)
    const FRAMES = () => { window.FR = []; const f = () => { if (!window.FR) return;
      const r = document.getElementById("cc-root"), bx = (e) => { const x = e.getBoundingClientRect(); return [x.left, x.top, x.right, x.bottom]; };
      FR.push({ t: performance.now(), y: document.scrollingElement.scrollTop, d: bx(document.querySelector(".h-decks")), s: r && bx(r.querySelector(".cc-spot")) });
      requestAnimationFrame(f); }; requestAnimationFrame(f); };
    const frames = (p) => p.evaluate(() => { const x = window.FR; window.FR = null; return x; });
    const steady = (fr, from, to) => {   // the scroll from `from` to `to`: one way, never past `to`, no frame a jump
      const ys = fr.map((x) => x.y), dist = Math.abs(to - from) || 1, sgn = Math.sign(to - from);
      const steps = ys.slice(1).map((y, k) => (y - ys[k]) * sgn);
      // (the biggest step a frame, as a share of the way, per 60th of a second: a frame a busy computer drops isn't a jump)
      const per = steps.map((d, k) => d / dist / Math.max(1, (fr[k + 1].t - fr[k].t) / 16.7));
      const moving = fr.filter((x, k) => k > 0 && Math.abs(x.y - fr[k - 1].y) > 0.25);
      return { oneWay: steps.every((d) => d >= -0.5), past: Math.max(...ys.map((y) => (y - to) * sgn)), big: +Math.max(...per).toFixed(3),
        ms: moving.length ? Math.round(moving[moving.length - 1].t - fr[0].t) : 0, n: moving.length, end: ys[ys.length - 1] };
    };
    const litAll = (c, d) => c && Math.abs(c.spot[1] - (d[1] - 10)) <= 1.5 && Math.abs(c.spot[3] - (d[3] + 10)) <= 1.5;
    const decksRect = (p) => p.evaluate(() => { const x = document.querySelector(".h-decks").getBoundingClientRect(); return [x.left, x.top, x.right, x.bottom]; });
    const scrollY = (p) => p.evaluate(() => document.scrollingElement.scrollTop);
    for (const reduce of [true, false]) {
      const tag = `banner, 1024x506, ${reduce ? "reduced motion" : "springs"}`;
      const p = await page(b, 1024, 506, 5, reduce, { banner: true });
      await p.evaluate(() => lumenCoach({ name: "Pip", skipIntro: true }));
      await wait(p, 80);
      let c = await toCard(p, "Remote and Focus");
      const before = await decksRect(p);
      ok(`${tag}: no room for a card under the deck list or over it where it starts`, before[3] + 10 + 150 + 32 > 506 && before[1] - 10 - 150 - 16 <= 16 && (await scrollY(p)) === 0, before);
      await p.evaluate(FRAMES);
      await p.click(".cc-next"); await wait(p, reduce ? 120 : 900);
      const fr = await frames(p);
      c = await cardInfo(p);
      const d = await decksRect(p), y = await scrollY(p);
      ok(`${tag}: on Your decks, the page went up`, c && c.t === "Your decks" && y > 40, { t: c && c.t, y });
      ok(`${tag}: the whole list is lit (header and every row)`, litAll(c, d), c && { spot: c.spot, decks: d });
      ok(`${tag}: the header and at least two rows are lit`, c && c.spot[3] - c.spot[1] >= 52 + 72, c && c.spot);
      ok(`${tag}: the card sits under the list, not over it`, c && overlap(c.card, c.spot) === 0 && c.card[1] >= c.spot[3], c && { card: c.card, spot: c.spot });
      ok(`${tag}: the card is inside the window`, c && c.card[0] >= 0 && c.card[1] >= 0 && c.card[2] <= 1024 && c.card[3] <= 506, c && c.card);
      ok(`${tag}: just far enough up (the list stays below the window's top, 26 px clear)`, d[1] >= 22 && d[1] <= 80, d);
      const st = steady(fr, 0, y);
      if (reduce) ok(`${tag}: there at once, no glide`, fr.length > 1 && fr.every((x) => x.y === 0 || x.y === y), [...new Set(fr.map((x) => x.y))]);
      else {
        ok(`${tag}: the page glides there (one way, no jump, no overshoot)`, st.oneWay && st.past <= 0.5 && st.big < 0.3 && st.n >= 8, st);
        ok(`${tag}: ... in about the light's time`, st.ms >= 350 && st.ms <= 1000, st.ms);
        const last = fr[fr.length - 1];
        ok(`${tag}: the light ends on the list with it`, Math.abs(last.s[1] - (last.d[1] - 10)) <= 1.5 && Math.abs(last.s[3] - (last.d[3] + 10)) <= 1.5, last);
      }
      await p.evaluate(FRAMES);
      await p.click(".cc-next"); await wait(p, reduce ? 120 : 900);
      const fr2 = await frames(p);
      c = await cardInfo(p);
      const y2 = await scrollY(p), g = await p.evaluate(() => { const x = document.getElementById("h-games").getBoundingClientRect(); return [x.left, x.top, x.right, x.bottom]; });
      ok(`${tag}: Games brings the page back to the top`, c && c.t === "Games and Party mode" && y2 === 0, { t: c && c.t, y2 });
      ok(`${tag}: ... and lights Games`, c && Math.abs(c.spot[1] - (g[1] - 10)) <= 1.5, c && { spot: c.spot, g });
      if (!reduce) {
        const s2 = steady(fr2, y, 0);
        ok(`${tag}: back the same way it went (a glide, one way, no jump)`, s2.oneWay && s2.past <= 0.5 && s2.big < 0.3 && s2.n >= 8, s2);
        // a wheel mid-glide: the student's scroll wins at once, and the light follows the list from there
        await p.click(".cc-back"); await wait(p, 160);
        await p.mouse.move(512, 300); await p.mouse.wheel(0, -60); await wait(p, 1000);
        const y3 = await scrollY(p), d3 = await decksRect(p);
        c = await cardInfo(p);
        ok(`${tag}: a wheel mid-glide takes over (the page doesn't carry on to where it was going)`, c && c.t === "Your decks" && Math.abs(y3 - y) > 20, { y3, y });
        ok(`${tag}: ... and the light follows the list from there`, c && Math.abs(c.spot[1] - (d3[1] - 10)) <= 1.5, c && { spot: c.spot, decks: d3 });
      }
      await p.keyboard.press("Escape"); await wait(p, 40);
      await p.close();
    }
    {   // (19 decks under the banner: taller than the room the card leaves, and starting low)
      const p = await page(b, 1024, 506, 19, false, { banner: true });
      await p.evaluate(() => lumenCoach({ name: "Pip", skipIntro: true }));
      await wait(p, 80);
      await toCard(p, "Remote and Focus");
      await p.evaluate(FRAMES);
      await p.click(".cc-next"); await wait(p, 900);
      const fr = await frames(p), c = await cardInfo(p), d = await decksRect(p), y = await scrollY(p);
      const st = steady(fr, 0, y);
      ok("19 decks under the banner, springs: the long list glides to its top, 26 px clear", c && c.t === "Your decks" && Math.abs(d[1] - 26) <= 1 && st.oneWay && st.past <= 0.5 && st.big < 0.3 && st.n >= 8, { d, st });
      ok("19 decks under the banner, springs: the header and at least two rows are lit, the card clear of them", c && c.spot[3] - c.spot[1] >= 52 + 72 && overlap(c.card, c.spot) === 0, c && { card: c.card, spot: c.spot });
      await p.close();
    }

    // ---- 2c. the deck card again (Back then Next, Back from Games, a replay on a page Skip left scrolled): the list is
    // already where the card fits under it, so the page stays put and the whole list stays lit (it used to swing back
    // down to the middle and trim the light). A list the student scrolled partly above the window comes down to that
    // same place in one glide (not to the middle, where the card can't sit under it). With the banner and without.
    const still = (fr) => fr.length > 1 && fr.every((x) => Math.abs(x.y - fr[0].y) < 0.5);
    const near = (a, z) => !!a && !!z && a.every((v, k) => Math.abs(v - z[k]) <= 1);
    for (const banner of [true, false]) for (const reduce of [false, true]) {
      const tag = `${banner ? "banner" : "no banner"}, 1024x506, ${reduce ? "reduced motion" : "springs"}`, T = reduce ? 120 : 900;
      const p = await page(b, 1024, 506, 5, reduce, { banner, tall: true });
      await p.evaluate(() => lumenCoach({ name: "Pip", skipIntro: true }));
      await wait(p, 80);
      await toCard(p, "Remote and Focus");
      await p.click(".cc-next"); await wait(p, T);
      const c1 = await cardInfo(p), y1 = await scrollY(p), d1 = await decksRect(p);
      ok(`${tag}: Your decks: the page went up, the whole list is lit, the card under it`,
        c1 && c1.t === "Your decks" && y1 > 40 && litAll(c1, d1) && overlap(c1.card, c1.spot) === 0 && c1.card[3] <= 506, { y1, c1, d1 });
      await p.click(".cc-back"); await wait(p, T);
      ok(`${tag}: Back leaves the page where it is`, (await scrollY(p)) === y1, await scrollY(p));
      await p.evaluate(FRAMES);
      await p.click(".cc-next"); await wait(p, T);
      let fr = await frames(p), c = await cardInfo(p), d = await decksRect(p);
      ok(`${tag}: Back then Next: the page doesn't move at all`, c && c.t === "Your decks" && still(fr) && fr[0].y === y1, [...new Set(fr.map((x) => x.y))]);
      ok(`${tag}: Back then Next: the whole list still lit, the card where it was`, litAll(c, d) && near(c.spot, c1.spot) && near(c.card, c1.card),
        c && { spot: c.spot, card: c.card, was: [c1.spot, c1.card] });
      await p.click(".cc-next"); await wait(p, T);
      ok(`${tag}: Games still takes the page home`, (await scrollY(p)) === 0, await scrollY(p));
      await p.click(".cc-back"); await wait(p, T);
      c = await cardInfo(p); d = await decksRect(p);
      ok(`${tag}: Back from Games: the same place, the whole list lit`, c && c.t === "Your decks" && (await scrollY(p)) === y1 && litAll(c, d), c && { spot: c.spot, d });
      await p.click(".cc-skip"); await wait(p, 500);
      ok(`${tag}: Skip closes it where the card had the page`, await p.evaluate(() => !document.getElementById("cc-root")) && (await scrollY(p)) === y1, await scrollY(p));
      await p.evaluate(() => lumenCoach({ name: "Pip", skipIntro: true }));
      await wait(p, 80);
      await toCard(p, "Remote and Focus");
      await p.evaluate(FRAMES);
      await p.click(".cc-next"); await wait(p, T);
      fr = await frames(p); c = await cardInfo(p); d = await decksRect(p);
      ok(`${tag}: a replay on the page Skip left scrolled: it doesn't move`, c && c.t === "Your decks" && still(fr) && fr[0].y === y1, [...new Set(fr.map((x) => x.y))]);
      ok(`${tag}: ... and the whole list is lit, the card under it`, litAll(c, d) && overlap(c.card, c.spot) === 0, c && { spot: c.spot, card: c.card, d });
      await p.keyboard.press("Escape"); await wait(p, 500);
      // (the student scrolls to the bottom of the home screen, then replays the look around)
      await p.evaluate(() => { document.scrollingElement.scrollTop = 1e4; });
      await wait(p, 60);
      const yb = await scrollY(p), db = await decksRect(p);
      ok(`${tag}: (the list starts partly above the window)`, db[1] < 0 && db[3] > 0, { yb, db });
      await p.evaluate(() => lumenCoach({ name: "Pip", skipIntro: true }));
      await wait(p, 80);
      await toCard(p, "Remote and Focus");
      await p.evaluate(FRAMES);
      await p.click(".cc-next"); await wait(p, T);
      fr = await frames(p); c = await cardInfo(p); d = await decksRect(p);
      const y = await scrollY(p);
      ok(`${tag}: from partly above: down to where the card fits under it, the whole list lit`,
        c && c.t === "Your decks" && Math.abs(y - y1) <= 1 && litAll(c, d) && overlap(c.card, c.spot) === 0 && c.card[3] <= 506, { y, y1, spot: c && c.spot, d });
      if (reduce) ok(`${tag}: ... there at once`, fr.every((x) => x.y === yb || x.y === y), [...new Set(fr.map((x) => x.y))]);
      else {
        const st = steady(fr, yb, y);
        ok(`${tag}: ... in one glide (one way, no jump, no overshoot)`, st.oneWay && st.past <= 0.5 && st.big < 0.3 && st.n >= 8, st);
      }
      await p.click(".cc-back"); await wait(p, T);
      await p.click(".cc-next"); await wait(p, T);
      c = await cardInfo(p); d = await decksRect(p);
      ok(`${tag}: ... and Back then Next there leaves it`, (await scrollY(p)) === y && litAll(c, d), { y: await scrollY(p), spot: c && c.spot });
      await p.close();
    }

    // ---- 3. ⌘K over the look around: it steps aside, the bar keeps its keys, it comes back on the same card
    {
      const p = await page(b, 1400, 836, 6);
      await p.evaluate(() => lumenCoach({ name: "Pip", skipIntro: true }));
      await wait(p, 80);
      await p.click(".cc-next"); await wait(p, 60);   // card 2: your assistant sits in the card's seat
      let c = await cardInfo(p);
      ok("cmdk: on the Explain card", c && c.t === "Answers without leaving Anki", c && c.t);
      await p.evaluate(() => fakeBar.open()); await wait(p, 40);
      c = await cardInfo(p);
      ok("cmdk: the look around steps aside while the bar is open", c && c.aside, c);
      await p.keyboard.type("renal"); await p.keyboard.press("Enter"); await p.keyboard.press("ArrowRight"); await wait(p, 40);
      c = await cardInfo(p);
      ok("cmdk: Enter and the arrows in the bar don't move the look around", c && c.t === "Answers without leaving Anki", c && c.t);
      await p.keyboard.press("Escape"); await wait(p, 40);
      ok("cmdk: Esc in the bar doesn't close the look around", !!(await cardInfo(p)), "");
      await p.evaluate(() => fakeBar.close()); await wait(p, 300);
      c = await cardInfo(p);
      ok("cmdk: back on the same card once the bar closes, with the keyboard", c && !c.aside && c.t === "Answers without leaving Anki" && /cc-next/.test(c.focus), c);
      const seat = await p.evaluate(() => { const t = lumenMascot.dockedTo(), s = document.querySelector(".cc-seat").getBoundingClientRect(); return t ? Math.abs(t().left - s.left) + Math.abs(t().top - s.top) : -1; });
      ok("cmdk: your assistant is back in the card's seat", seat === 0, seat);
      // your assistant's chat (above the look around): its keys are its own too
      await p.focus("#chat-in"); await p.keyboard.press("Enter"); await wait(p, 40);
      c = await cardInfo(p);
      ok("chat: Enter in your assistant's chat doesn't move the look around", c && c.t === "Answers without leaving Anki", c && c.t);
      await p.focus(".cc-next"); await p.keyboard.press("Escape"); await wait(p, 40);
      ok("Esc on the card still closes it", !(await cardInfo(p)), "");
      const calls = await p.evaluate(() => lumenMascot.calls.slice(-2));
      ok("closing undocks the assistant it holds", calls[calls.length - 1] === "undock", calls);
      await p.close();
    }

    // ---- 4. ⌘K over the welcome tour: the same
    {
      const p = await page(b, 1400, 836, 6);
      await p.evaluate((d) => lumenOnboard(d), TOUR); await wait(p, 80);
      await p.click(".ob-next"); await wait(p, 60);
      await p.evaluate(() => fakeBar.open()); await wait(p, 40);
      const aside = await p.evaluate(() => document.getElementById("ob-root").classList.contains("aside"));
      ok("tour cmdk: the tour steps aside", aside, aside);
      await p.keyboard.type("renal"); await p.keyboard.press("Enter"); await p.keyboard.press("Escape"); await wait(p, 40);
      const st = await p.evaluate(() => ({ open: !!document.getElementById("ob-root"), h: (document.querySelector(".ob-page h1") || {}).textContent }));
      ok("tour cmdk: Enter and Esc in the bar leave the tour where it was", st.open && st.h === "Choose your assistant", st);
      await p.evaluate(() => fakeBar.close()); await wait(p, 300);
      const back = await p.evaluate(() => ({ aside: document.getElementById("ob-root").classList.contains("aside"),
        seat: (() => { const t = lumenMascot.dockedTo(), s = document.querySelector(".ob-pip").getBoundingClientRect(); return t ? Math.abs(t().left - s.left) : -1; })(),
        inSheet: document.querySelector(".ob-sheet").contains(document.activeElement) }));
      ok("tour cmdk: back, your assistant in the sheet's seat, the keyboard in the sheet", !back.aside && back.seat === 0 && back.inSheet, back);
      await p.close();
    }

    // ---- 5. the tour at the size a 1024x640 Anki window leaves the page (1024x506), and at 1400x836
    for (const [W, H] of [[1024, 506], [1400, 836]]) {
      const p = await page(b, W, H, 6);
      await p.evaluate((d) => lumenOnboard(Object.assign({}, d, { looks: Object.assign({}, d.looks, { own: "data:image/gif;base64,R0lGODlhAQABAAAAACw=" }) })), TOUR);
      await wait(p, 80);
      const over = () => p.evaluate(() => { const x = document.querySelector(".ob-body"); return x.scrollHeight - x.clientHeight; });
      const mid = await p.evaluate(() => { const pg = document.querySelector(".ob-page").getBoundingClientRect(), bd = document.querySelector(".ob-body").getBoundingClientRect();
        return Math.round((pg.top - bd.top) - (bd.bottom - pg.bottom)); });
      ok(`${W}x${H}: the welcome's words sit in the middle of the sheet`, Math.abs(mid) <= 30, mid);
      for (let k = 0; k < 6; k++) {
        const h = await p.evaluate(() => document.querySelector(".ob-page h1").textContent);
        if (k === 2) {
          const cut = await p.evaluate(() => [...document.querySelectorAll(".ob-lkn")].filter((x) => x.scrollWidth > x.clientWidth + 0.5).map((x) => x.textContent));
          ok(`${W}x${H}: every theme tile's name fits`, cut.length === 0, cut);
          const names = await p.evaluate(() => [...document.querySelectorAll(".ob-lkn")].map((x) => x.textContent));
          ok("theme tiles: your own photo by the theme's own name, then New photo", names.includes(LABELS.custom) && names.includes("New photo…")
            && names.includes(LABELS.ember || "Ember"), names);
        }
        if (k === 3) {
          for (const path_ of ["free", "keys", "local", "plan"]) {
            if (await p.$('[data-path=""]')) { await p.click('[data-path=""]'); await wait(p, 30); }
            await p.click(`[data-path="${path_}"]`); await wait(p, 40);
            ok(`${W}x${H}: the AI step's ${path_} path has nothing to scroll`, (await over()) <= 0, await over());
          }
          await p.click('[data-path=""]'); await p.click('[data-path="free"]'); await p.click('[data-c="backup"]'); await wait(p, 200);
          const gap = await p.evaluate(() => { const l = document.querySelector('[data-open="gemini"]'), r = l.closest(".ob-krow"); return Math.round(r.getBoundingClientRect().right - l.getBoundingClientRect().right); });
          ok(`${W}x${H}: "Add a Gemini key" sits at its row's end`, gap >= 0 && gap <= 16, gap);
          const fade = await p.evaluate(() => { const x = document.querySelector(".ob-body"); return [x.scrollHeight > x.clientHeight + 1, x.classList.contains("ob-over")]; });
          ok(`${W}x${H}: a step with more below fades at its edge`, fade[0] === fade[1], fade);
          const labels = await p.evaluate(() => [...document.querySelectorAll("#ob-brainx [data-send], #ob-brainx [data-get]")].map((x) => x.getAttribute("aria-label")));
          ok("each Check and Get a key says which service", labels.length >= 2 && labels.every((x) => /Groq|Gemini|OpenRouter/.test(x || "")), labels);
        } else if (k !== 4) ok(`${W}x${H}: "${h}" has nothing to scroll`, (await over()) <= 0, await over());
        if (k === 4) {
          await p.click('[data-site="claude"]'); await p.click('[data-site="openevidence"]'); await wait(p, 30);
          ok(`${W}x${H}: the Explain step with three sites has nothing to scroll`, (await over()) <= 0, await over());
          const labels = await p.evaluate(() => [...document.querySelectorAll("#ob-sites [data-in], #ob-sites [data-main]")].map((x) => x.getAttribute("aria-label")));
          ok("each Sign in, Open and Make main says which site", labels.length >= 4 && labels.every((x) => /Claude|OpenEvidence|Google/.test(x || "")), labels);
        }
        await p.click(".ob-next"); await wait(p, 60);
      }
      const last = await p.evaluate(() => { const l = document.querySelector(".ob-later"), bk = document.querySelector(".ob-back");
        return { later: getComputedStyle(l).backgroundColor, back: getComputedStyle(bk).backgroundColor, lead: document.querySelector(".ob-page .lead").textContent }; });
      ok("the last step: Not now is text, Back a button", last.later === "rgba(0, 0, 0, 0)" && last.back !== last.later, last);
      ok("the last step: about a minute", /About a minute\./.test(last.lead), last.lead);
      const sub = await p.evaluate(() => document.querySelector(".ob-page .sub").textContent);
      ok("the last step says which picture opens Profile (not the theme of that name)", /^Your picture, the circle at the top right, opens Profile and Customize\./.test(sub), sub);
      await p.keyboard.press("Escape"); await wait(p, 40);
      await p.close();
    }

    // ---- 6. Skip: the hint says how to find the tour in the ⌘K bar
    {
      const p = await page(b, 1400, 836, 6);
      await p.evaluate((d) => lumenOnboard(d), TOUR); await wait(p, 60);
      await p.click(".ob-skip"); await wait(p, 900);
      const said = await p.evaluate(() => lumenMascot.calls.filter((x) => x.startsWith("speak:")));
      ok("Skip: your assistant says where the tour is, and how to find it in the bar", said.length === 1 && /press Ctrl\+K and type “welcome tour”/.test(said[0]), said);
      await p.close();
    }

    // ---- 7. the top and bottom bars' scrim (lumenCcDim from coach.py), in a page like the top bar
    if (process.env.DIM_JS) {
      for (const reduce of [true, false]) {
        const p = await b.newPage({ viewport: { width: 1400, height: 46 } });
        p.on("pageerror", (e) => fails.push("bar page error: " + e));
        await p.emulateMedia({ reducedMotion: reduce ? "reduce" : "no-preference" });
        await p.setContent(`<html class="lumen-toolbar"><body style="margin:0"><div style="display:flex;gap:8px;padding:7px 12px">
          <a class="lumen-tray-btn remote" style="display:inline-block;width:90px;height:32px">Remote</a><a class="lumen-tray-btn focus" style="display:inline-block;width:80px;height:32px">Focus</a>
          <span style="flex:1"></span><a class="lumen-tray-btn chat" style="display:inline-block;width:90px;height:32px">Explain</a></div></body></html>`);
        const dim = (mode) => p.evaluate((js) => eval(js), process.env.DIM_JS.replace(/lumenCcDim\("coach"\);$/, `lumenCcDim(${JSON.stringify(mode)});`));
        const st = () => p.evaluate(() => { const d = document.getElementById("lumen-cc-dim"), i = d && d.firstChild.getBoundingClientRect(), cs = d && getComputedStyle(d);
          return d && { cls: d.className, op: +cs.opacity, vis: cs.visibility, pe: cs.pointerEvents, bg: cs.backgroundColor, hole: [i.left, i.top, i.width, i.height].map(Math.round),
            top: document.elementFromPoint(300, 20) === d }; });
        const T = reduce ? 80 : 1100;
        await dim("tour"); await wait(p, T);
        let s = await st();
        ok(`bars (${reduce ? "reduced motion" : "springs"}): the tour's scrim, and the bar can't be pressed`, s && s.op === 1 && s.bg === "rgba(8, 10, 18, 0.32)" && s.pe === "auto" && s.top, s);
        await dim("tour see"); await wait(p, T);
        s = await st();
        ok("bars: lifted on the theme step", s && Math.abs(s.op - 0.35) < 0.01, s);
        await dim(""); await dim("coach"); await wait(p, T);
        s = await st();
        ok("bars: the look around's scrim, no hole while nothing in the bar is lit", s && s.op === 1 && s.hole[2] === 0 && s.cls === "on coach", s);
        await p.evaluate(() => document.querySelectorAll(".remote, .focus").forEach((e) => e.classList.add("lumen-coach-hl")));
        await dim("coach"); await wait(p, T);
        s = await st();
        ok("bars: the hole is over Remote and Focus (and their glow)", s && Math.abs(s.hole[0] - 7) <= 1 && Math.abs(s.hole[2] - 188) <= 1 && Math.abs(s.hole[3] - 42) <= 1, s && s.hole);
        await p.evaluate(() => { document.querySelectorAll(".lumen-coach-hl").forEach((e) => e.classList.remove("lumen-coach-hl")); document.querySelector(".chat").classList.add("lumen-coach-hl"); });
        await dim("coach"); await wait(p, T);
        s = await st();
        const ex = await p.evaluate(() => Math.round(document.querySelector(".chat").getBoundingClientRect().left));
        ok("bars: and it follows the light to Explain", s && Math.abs(s.hole[0] - (ex - 5)) <= 1 && Math.abs(s.hole[2] - 100) <= 1, { hole: s && s.hole, ex });
        await dim(""); await wait(p, reduce ? 80 : 700);
        s = await st();
        ok("bars: gone at the end, and the bar can be pressed again", s && s.op === 0 && s.vis === "hidden" && s.pe === "none" && !s.top, s);
        await p.close();
      }
    }
  } catch (e) {
    fails.push("error: " + (e && e.stack || e));
  } finally {
    await b.close();
  }
  console.log(JSON.stringify({ n, fails }));
})();
