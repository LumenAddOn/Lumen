// The phone page's own rules (web/phone/phone.js, G.LumenPhone), in node: stored options and their migration,
// the leaf-only header, Swipe or Buttons, where a search result is, the whole-card fit, the tour's pages.
// Then, when Playwright is there, the page itself in Chromium on a few phones (a fake Anki answers its requests):
// the tour's pictures inside their box, and the deck search with the keyboard up.
// node tests/js/phone_ui.test.mjs prints one JSON line ("layout": checks run, or why they were skipped).
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const here = fileURLToPath(new URL(".", import.meta.url));
const src = readFileSync(here + "../../web/phone/phone.js", "utf8");
const box = { TextEncoder, Uint8Array, Math, String, Array, parseInt, JSON };
box.globalThis = box;
vm.createContext(box);
vm.runInContext(src, box);
const U = box.LumenPhone;
const fails = [];
const eq = (name, got, want) => { const g = JSON.stringify(got), w = JSON.stringify(want); if (g !== w) fails.push(name + ": got " + g + ", want " + w); };

// ---- migration of "lumen.o": an old {swipe: false} is Buttons, anything else Swipe; the old key goes
const D = { answer: "swipe", vibrate: true, hand: "right", large: false, awake: true };
eq("fresh phone", U.migrateOpts(null), D);
eq("nothing stored (undefined)", U.migrateOpts(undefined), D);
eq("old swipe off", U.migrateOpts({ swipe: false, vibrate: false, hand: "left", large: true, awake: false }),
  { answer: "buttons", vibrate: false, hand: "left", large: true, awake: false });
eq("old swipe on", U.migrateOpts({ swipe: true, hand: "both" }).answer, "swipe");
eq("old swipe odd value", U.migrateOpts({ swipe: "false" }).answer, "swipe");
eq("old swipe 0", U.migrateOpts({ swipe: 0 }).answer, "swipe");
eq("old swipe null", U.migrateOpts({ swipe: null }).answer, "swipe");
eq("new buttons kept", U.migrateOpts({ answer: "buttons" }).answer, "buttons");
eq("new swipe kept (even with an old swipe:false)", U.migrateOpts({ answer: "swipe", swipe: false }).answer, "swipe");
eq("bad answer value", U.migrateOpts({ answer: "both" }).answer, "swipe");
eq("old key dropped", "swipe" in U.migrateOpts({ swipe: false }), false);
eq("bad hand", U.migrateOpts({ hand: "middle" }).hand, "right");
eq("not an object", U.migrateOpts([1, 2]), D);
eq("string", U.migrateOpts("x"), D);
eq("migrating twice is stable", U.migrateOpts(U.migrateOpts({ swipe: false })), U.migrateOpts({ swipe: false }));

// ---- the header: the deck's own name only, shown and spoken (an older Anki's full path is cut down to it)
const LONG = "AnKing Step Deck::AnKing Overhaul::Cardiology::Pharmacology::Antiarrhythmics::Class III";
const h = U.deckHeader(LONG);
eq("leaf name", h.name, "Class III");
eq("no folders in the spoken label either", h.label, "Class III");
eq("top-level deck", U.deckHeader("Default"), { name: "Default", label: "Default" });
eq("no deck", U.deckHeader(""), { name: "", label: "" });
eq("no deck (undefined)", U.deckHeader(undefined).name, "");
eq("empty parts skipped", U.deckHeader("A::::B").name, "B");

// ---- Swipe or Buttons: which controls a state shows
const Q = { mode: "review", side: "question" }, A = { mode: "review", side: "answer" };
eq("swipe, answer side", U.controlsFor(A, "swipe"), { view: "v-swipe", srAnswers: true, swipeable: true, buttons: false });
eq("buttons, answer side", U.controlsFor(A, "buttons"), { view: "v-answer", srAnswers: false, swipeable: false, buttons: true });
eq("swipe, question side", U.controlsFor(Q, "swipe"), { view: "v-question", srAnswers: false, swipeable: false, buttons: false });
eq("buttons, question side", U.controlsFor(Q, "buttons"), { view: "v-question", srAnswers: false, swipeable: false, buttons: false });
eq("between cards", U.controlsFor({ mode: "review" }, "swipe").view, "");
eq("overview", U.controlsFor({ mode: "overview" }, "swipe").view, "v-overview");
eq("finale", U.controlsFor({ mode: "finale" }, "buttons").view, "v-finale");
eq("game", U.controlsFor({ mode: "game" }, "swipe").view, "v-game");
eq("off", U.controlsFor({ mode: "off" }, "swipe").view, "");
eq("deck list", U.controlsFor({ mode: "decks" }, "swipe").view, "v-pick");
eq("no state", U.controlsFor(null, "swipe").view, "v-pick");
eq("never swipeable off the answer side", ["overview", "finale", "decks"].some((m) => U.controlsFor({ mode: m, side: "answer" }, "swipe").swipeable), false);

// ---- the empty answer side says how to answer, in the chosen mode only
eq("hint swipe", /^Swipe the card/.test(U.answerHint("swipe")) && !/button/i.test(U.answerHint("swipe")), true);
eq("hint buttons", U.answerHint("buttons"), "Press a button.");

// ---- a deck search result: its name only; folders only to tell two of the same name apart, as few as it takes
const W = U.whereFor;
eq("search: a unique name has no folder", W([["AnKing", "Overhaul", "Cardiology"]]), [""]);
eq("search: a top-level deck has no folder", W([["Default"]]), [""]);
eq("search: two Cardio, one folder each", W([["AnKing Test", "Step 1", "Cardio"], ["AnKing Test", "Step 2", "Cardio"]]), ["in Step 1", "in Step 2"]);
eq("search: same name, same parent, two branches", W([["Step 1", "Pharm", "Cardio"], ["Step 2", "Pharm", "Cardio"]]),
  ["in Step 1 › Pharm", "in Step 2 › Pharm"]);
eq("search: same name, different parents stay short", W([["A", "Pharm", "Cardio"], ["A", "Path", "Cardio"]]), ["in Pharm", "in Path"]);
eq("search: one shorter path", W([["Step 1", "Pharm", "Cardio"], ["Pharm", "Cardio"]]), ["in Step 1 › Pharm", "in Pharm"]);
eq("search: three levels deep", W([["X", "Step", "Pharm", "Cardio"], ["Y", "Step", "Pharm", "Cardio"], ["Z", "Cardio"]]),
  ["in X › Step › Pharm", "in Y › Step › Pharm", "in Z"]);
eq("search: other names don't count", W([["S1", "Pharm", "Cardio"], ["S2", "Pharm", "Renal"]]), ["", ""]);
eq("search: every visible line different", (() => { const p = [["S1", "P", "C"], ["S2", "P", "C"], ["S1", "P"], ["S2", "P"]]; const w = W(p); return new Set(p.map((x, i) => x[x.length - 1] + w[i])).size; })(), 4);
eq("search: no results", W([]), []);

// ---- deck search: the words on the path, one of them in the deck's own name
const H = U.searchHit;
eq("search hit: the deck itself", H(["AnKing Test"], "anking"), true);
eq("search hit: not every deck inside it", H(["AnKing Test", "Step 1"], "anking"), false);
eq("search hit: words across the path", H(["AnKing Test", "Step 1", "Cardio"], "step 1 cardio"), true);
eq("search hit: a word nowhere", H(["AnKing Test", "Step 1", "Cardio"], "renal"), false);
eq("search hit: case and spaces", H(["Pharmacology"], "  PHARM "), true);
eq("search hit: empty matches all", H(["X"], ""), true);

// ---- the whole card at once: the least squeeze that fits, none when it fits already, -1 when nothing does
const F = U.fitSearch;
eq("fit: fits as it is", F(() => true), 0);
eq("fit: never fits (it scrolls at full size)", F(() => false), -1);
const need = 0.4, got = F((s) => s >= need);
eq("fit: just enough squeeze (within a step)", got >= need && got - need < 1 / 64, true);
eq("fit: the most squeeze when only that fits", F((s) => s >= 1), 1);
let calls = 0; F((s) => { calls++; return s > 0.7; });
eq("fit: a handful of measurements", calls <= 9, true);

// ---- the tour's pages: the way you answer picks its page, no Home Screen page from the Home Screen icon
eq("tour: swipe in a tab", U.tourPages("swipe", false), ["tap", "swipe", "undo", "top", "home"]);
eq("tour: buttons in a tab", U.tourPages("buttons", false), ["tap", "buttons", "undo", "top", "home"]);
eq("tour: from the Home Screen icon", U.tourPages("swipe", true), ["tap", "swipe", "undo", "top"]);
eq("tour: an odd answer value is Swipe", U.tourPages(undefined, false)[1], "swipe");

// ---- the tour on a first connection: once per phone; an iPhone's Home Screen icon (its own storage) doesn't replay
// what the Safari tab it was made from already showed
const T = U.tourSkips, none = { tour: null, coach: null, tip: null };
eq("tour: a new phone sees it", T(none, false, false), null);
eq("tour: a new iPhone in Safari sees it", T(none, true, false), null);
eq("tour: an Android Home Screen icon (shares Chrome's storage) sees it if Chrome never did", T(none, false, true), null);
eq("tour: an iPhone Home Screen icon skips it, guide and tip too", T(none, true, true), ["lumen.tour", "lumen.coach", "lumen.tip"]);
eq("tour: seen already", T({ tour: 1, coach: null, tip: null }, true, true), []);
eq("tour: a phone that used the remote before", T({ tour: null, coach: 1, tip: null }, false, false), ["lumen.tour"]);

// ---- the page in Chromium (skipped without Playwright, as on GitHub's runner)
async function layout() {
  let pw;
  try { pw = createRequire(import.meta.url)("playwright"); } catch (e) { return "skipped: no playwright"; }
  let browser;
  try { browser = await pw.chromium.launch(); } catch (e) { return "skipped: no browser"; }
  const { devices } = pw;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const PAGE = here + "../../web/phone/";
  const TYPES = { html: "text/html", css: "text/css", js: "text/javascript", png: "image/png", webmanifest: "application/manifest+json" };
  const DECKS = [["Pharmacology", 0], ["Cardio Physiology", 0], ...Array.from({ length: 14 }, (_, i) => ["Deck " + (i + 1), 0])]
    .map(([n, d], i) => ({ id: i + 1, n, d, k: false, c: false, new: i, lrn: 0, rev: 2 }));
  let n = 0;
  const ok = (name, cond, info) => { n++; if (!cond) fails.push("layout: " + name + ": " + JSON.stringify(info)); };
  // a phone that has paired with a fake Anki: it answers the page's requests (signatures aren't checked here)
  async function phone(dn, { fresh = true } = {}) {
    const ctx = await browser.newContext(devices[dn]);
    const page = await ctx.newPage();
    const errs = [];
    page.on("pageerror", (e) => errs.push(e.message));
    if (!fresh) await page.addInitScript(() => { for (const k of ["lumen.tour", "lumen.coach", "lumen.tip"]) localStorage.setItem(k, "1"); });
    let seq = 1;
    await page.route("http://phone.test/**", async (route) => {
      const u = new URL(route.request().url()), p = u.pathname;
      const json = (o) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(o) });
      if (p === "/api/hello") return json({ c: "abcdefghijklmnopqrstuv" });
      if (p === "/api/pair") return json({ sid: "a".repeat(32) });
      if (p === "/api/state") {
        if (u.searchParams.get("since") === String(seq)) return;   // (a long poll that never answers: nothing changes)
        return json({ seq, mode: "overview", deck: "Pharmacology", due: [0, 0, 0] });
      }
      if (p === "/api/decks") return json({ ok: true, why: "", decks: DECKS, current: 1 });
      if (p.startsWith("/api/")) return json({ ok: false, why: "busy" });
      const f = p === "/" ? "index.html" : p.slice(1);
      try { return route.fulfill({ status: 200, contentType: TYPES[f.split(".").pop()] || "application/octet-stream", body: readFileSync(PAGE + f.replace(/[^\w.-]/g, "")) }); }
      catch (e) { return route.fulfill({ status: 404, body: "" }); }
    });
    await page.goto("http://phone.test/#k=" + "a".repeat(22));
    return { ctx, page, errs };
  }
  const box = (page, sel) => page.evaluate((s) => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect(); return { t: r.top, b: r.bottom }; }, sel);
  try {
    // the tour on short screens: every page's picture inside the tour's view (it clips what spills) and clear of its
    // title, a lit chip (scale 1.1) included; the swipe page held sideways cut "Easy" off and ran "Hard" into the title
    for (const dn of ["Pixel 7 landscape", "iPhone SE landscape", "iPhone SE", "iPhone 13"]) {
      const { ctx, page, errs } = await phone(dn);
      await page.waitForSelector("#tour:not([hidden])", { timeout: 15000 });
      await sleep(900);
      for (let i = 0; i < 5; i++) {
        await page.evaluate(() => document.querySelectorAll("#tour .c-lb").forEach((c) => c.classList.add("on")));
        await sleep(250);
        const m = await page.evaluate(() => {
          const g = (e) => { const r = e.getBoundingClientRect(); return { t: r.top, b: r.bottom }; };
          const pg = [...document.querySelectorAll("#tour .tpage")].find((x) => x.classList.contains("on"));
          const parts = [...pg.querySelectorAll(".tart .c-lb, .tart .c-box, .tart .tphone")].map(g);
          return { k: pg.dataset.k, view: g(document.getElementById("tour-view")), h3: g(pg.querySelector("h3")),
            top: Math.min(...parts.map((x) => x.t)), bot: Math.max(...parts.map((x) => x.b)) };
        });
        ok(`${dn}: tour page ${m.k}: picture whole, clear of the title`, m.top >= m.view.t - 0.5 && m.bot <= m.h3.t + 0.5, m);
        const next = await page.$("#tour-next");
        if ((await next.textContent()) === "Done") break;
        await next.click();
        await sleep(700);
      }
      ok(`${dn}: tour: no page errors`, errs.length === 0, errs);
      await ctx.close();
    }
    // the deck search with the keyboard up (the visible area shrunk as a phone's keyboard does): the sheet rides on
    // it, the field and a match are in sight, and the sheet is solid (Chromium stops blurring a raised sheet)
    for (const [dn, kb] of [["Pixel 7 landscape", 190], ["iPhone 13 landscape", 200], ["iPhone 13", 336], ["iPhone SE", 300]]) {
      const { ctx, page, errs } = await phone(dn, { fresh: false });
      await page.waitForSelector("#ask:not([hidden])", { timeout: 15000 });
      await page.click("#ask-no");
      await sleep(600);
      await page.click("#deck-btn");
      await page.waitForFunction(() => document.querySelectorAll("#decks-list .dgo").length > 2, null, { timeout: 8000 });
      await sleep(500);
      const glass = await page.evaluate(() => getComputedStyle(document.getElementById("decks")).backgroundColor);
      await page.focus("#decks-search");
      await page.keyboard.type("pharma");
      const H = await page.evaluate((kb) => {
        const vv = window.visualViewport, H = document.documentElement.clientHeight;
        Object.defineProperty(vv, "height", { configurable: true, get: () => H - kb });
        Object.defineProperty(vv, "offsetTop", { configurable: true, get: () => 0 });
        vv.dispatchEvent(new Event("resize"));
        return H;
      }, kb);
      await sleep(400);
      const vis = H - kb;
      const sh = await box(page, "#decks"), si = await box(page, "#decks-search"), row = await box(page, "#decks-list .dgo");
      const bg = await page.evaluate(() => getComputedStyle(document.getElementById("decks")).backgroundColor);
      ok(`${dn}: keyboard up: the sheet sits on it`, Math.abs(sh.b - vis) <= 1, { sh, vis });
      ok(`${dn}: keyboard up: the field in sight`, si.t >= 0 && si.b <= vis, { si, vis });
      ok(`${dn}: keyboard up: the match in sight`, !!row && row.t >= si.b && row.b <= vis + 0.5, { row, si, vis });
      ok(`${dn}: keyboard up: the sheet is solid`, /^rgb\(/.test(bg) || /\/ 1\)$/.test(bg), bg);
      await page.evaluate(() => {
        document.activeElement.blur();
        const vv = window.visualViewport; delete vv.height; delete vv.offsetTop; vv.dispatchEvent(new Event("resize"));
      });
      await sleep(400);
      const after = await page.evaluate(() => ({ bg: getComputedStyle(document.getElementById("decks")).backgroundColor, kb: document.documentElement.classList.contains("kb"),
        title: document.getElementById("decks-title").getBoundingClientRect().height }));
      ok(`${dn}: keyboard down: the glass and the title are back`, !after.kb && after.bg === glass && after.title > 0 && !/^rgb\(/.test(glass), { after, glass });
      ok(`${dn}: search: no page errors`, errs.length === 0, errs);
      await ctx.close();
    }
  } catch (e) {
    fails.push("layout: " + String((e && e.stack) || e).slice(0, 600));
  } finally {
    await browser.close();
  }
  return n;
}

const lay = await layout();
console.log(JSON.stringify({ ok: fails.length === 0, fails, layout: lay }));
if (fails.length) process.exitCode = 1;
