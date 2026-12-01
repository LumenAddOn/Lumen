"""Motion, flicker and idle work (the release's motion pass). Without Anki: python3 -I tests/test_motion.py

- Page loads keep the screen continuous: the first frame of every main-window page already has the picture's
  placement for Focus's frost (no sharp blink), and the main window's own background under its views is the theme's
  (no light band while the bottom bar changes height).
- Focus's frost is a picture made once (background.make_frost), shown with no live CSS filter once it exists.
- Your assistant is never drawn at the page's corner before it's placed, glides straight on a critically damped spring,
  and its idle clock is slow, stops at rest and in Focus; canvas assistants don't spin a frame loop for nothing.
- Answering with the keyboard lets the page rest (only typing into a field counts as input).
- The card never becomes the frame for its note type's own fixed parts (AnKing's tag bar sat on the text: the copy bug).
- The startup curtain's base colour only while it holds (Focus's frost shows as it lets go).
- House rules: no em or en dashes, Python 3.9.
"""
import ast
import json
import os
import re
import subprocess
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = 0
count = 0


def check(name, got, want):
    global fails, count
    count += 1
    if got != want:
        fails += 1
        print(f"FAIL {name}: got {got!r}, want {want!r}")


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


css, ljs, mjs, ajs = read("web/lumen.css"), read("web/lumen.js"), read("web/mascot.js"), read("web/avatars.js")
bgp, thp, inp, sbp, fop = read("background.py"), read("theme.py"), read("intro.py"), read("sidebar.py"), read("focus.py")

# ---------------------------------------------------------------- background.head: the first frame has everything
class _Img:   # (background.py imports these names; head() never draws)
    pass


qt = types.SimpleNamespace(**{n: _Img for n in ("QApplication", "QBuffer", "QColor", "QEvent", "QFileDialog", "QImage", "QIODevice",
                                                 "QObject", "QPainter", "QPoint", "QRectF", "QTimer")})
qt.Qt = types.SimpleNamespace()
qt.QObject = object
aqt = types.ModuleType("aqt")
aqt.mw = types.SimpleNamespace()
sys.modules["aqt"] = aqt
sys.modules["aqt.qt"] = qt
pkg = types.ModuleType("lumen")
pkg.__path__ = []
sys.modules["lumen"] = pkg
CONF = {"theme": "pines"}
sys.modules["lumen.util"] = types.SimpleNamespace(ADDON="lumen", conf=lambda: dict(CONF), conf_get=lambda k, d=None: CONF.get(k, d),
                                                  set_conf=lambda **k: CONF.update(k))
import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location("lumen.background", os.path.join(ROOT, "background.py"))
background = importlib.util.module_from_spec(spec)
sys.modules["lumen.background"] = background
spec.loader.exec_module(background)
PIC = {"file": "pines.jpg", "builtin": "pines", "w": 2000, "h": 1333, "avg": "#434743", "dark": True, "accent": "#7cc0ff"}
background.active = lambda: PIC
background.frame = lambda: (1400, 881)
background.view_offset = lambda name: (0, 46)
background.tokens_css = lambda bg: "<style id=\"lumen-bg-tokens\"></style>"
background.frost_url = lambda bg: ""
# the picture row by row: light mist at the top, a dark forest at the bottom (pines)
background._rows = lambda bg: [(200, 205, 200)] * 8 + [(90, 95, 90)] * 8 + [(18, 22, 20)] * 8
h = background.head("Reviewer")
check("first frame: the picture's placement for the frost layers (no sharp blink while the page loads)",
      all(k in h for k in ("--lbg-url:url(", "--lbg-size:1400px 933px", "--lbg-x:0px", "--lbg-y:-72px", "--lbg-pos:0px -72px")), True)
check("first frame: no frost picture yet, so the live blur (no --lf vars)", "--lf-img" in h, False)
# (review: a 13 px band in the picture's average colour where a view grew between screens, light against the dark
# bottom of the picture or Focus's frost: the page's base colour is now the picture's at the view's bottom edge)
clr, frs = background.base_colours(PIC, 870, 1400, 881)
lum = lambda c: sum(int(c[i:i + 2], 16) for i in (1, 3, 5)) / 3  # noqa: E731
check("base colour at the bottom: the dark bottom of the picture under the overlay, and frosted darker still than the average",
      (lum(clr) < 20, lum(frs) < 25, lum(background.base_colours(PIC, 20, 1400, 881)[0]) > 120), (True, True, True))
check("first frame: the base colours for this view's bottom edge, the body's colour through --l-base", (
      "--l-edge-b:#" in h, "--l-edge-bf:#" in h, "body{background-color:var(--l-base) !important;" in h, '"edge": ["#' in h), (True,) * 4)
check("css: --l-base is the bottom edge, the right edge while it scrolls, frosted in Focus", (
      "html.lumen.lumen-bgimg { --l-base: var(--l-edge-b, transparent); }" in css,
      "html.lumen.lumen-bgimg:not(.lumen-sb-none) { --l-base: var(--l-edge, var(--l-edge-b, transparent)); }" in css,
      "--l-base: var(--l-edge-bf, var(--l-edge-b, transparent)); }" in css,
      'st.setProperty("background-color", "var(--l-base)", "important");' in ljs), (True,) * 4)
background.frost_url = lambda bg: "/_addons/lumen/user_files/bg/frost-abc.png"
h = background.head("Reviewer")
check("first frame: the frost picture once it's made, with no filter and no padding",
      ('--lf-img:url("/_addons/lumen/user_files/bg/frost-abc.png");--lf-filter:none;--lf-pad:0px' in h, '"frost": "/_addons/lumen/user_files/bg/frost-abc.png"' in h),
      (True, True))
check("frost file name: per picture and recipe", (background.frost_name(PIC).startswith("frost-"), background.frost_name(PIC).endswith(".png")), (True, True))
check("a new picture keeps Lumen's own pictures' frost (only the old picture goes)", 'if old != name and not old.startswith("frost-"):' in bgp, True)
check("frost: made once, at about 6px of blur on a small copy, Qt's blur and CSS saturate", (
      "f = max(1.0, sigma / 6.0)" in bgp, "frost = _saturate(_blur(big, 18).copy(pad, pad, sw, sh), FROST_SAT)" in bgp,
      "luma = 0.213 * r + 0.715 * g + 0.072 * b" in bgp), (True, True, True))
check("frost: the picture's edges carried outwards first (no dark rim)", "q.drawImage(QRectF(0, pad, pad, sh), small, QRectF(0, 0, 1, sh))" in bgp, True)
check("frost: never while the startup intro plays; at once when Focus turns on", ("if intro.running():" in bgp, "background.frost_now()" in fop), (True, True))
check("frost: the Explain bay draws the same picture, placed like the pages", ("img = background.frost_image(bg)" in sbp,
      "self._frost_pic = (key, img, QRectF((Wf - bg[\"w\"] * sc) / 2" in sbp), (True, True))


# make_frost with an add-on folder that can't be written to (review: the bay lost its frost, and the blur was made
# again on every repaint of the bay): made once, kept in memory, the bay draws from it; the pages blur live
class _FakeImg:
    saves = True
    n = 0

    def __init__(self, *a):
        _FakeImg.n += 1
        self.key = _FakeImg.n

    def isNull(self):
        return False

    def width(self):
        return 2000

    def height(self):
        return 1333

    def scaled(self, *a):
        return _FakeImg()

    def copy(self, *a):
        return _FakeImg()

    def save(self, path, fmt):
        if _FakeImg.saves:
            open(path, "wb").close()
        return _FakeImg.saves

    def cacheKey(self):
        return self.key


class _FakePainter:
    def __init__(self, *a):
        pass

    def drawImage(self, *a):
        pass

    def end(self):
        pass


_FakeImg.Format = types.SimpleNamespace(Format_RGB32=0)
import tempfile  # noqa: E402

blurs = []
saved = {k: getattr(background, k) for k in ("QImage", "QPainter", "QRectF", "Qt", "_blur", "_saturate", "FOLDER", "path", "builtin", "info")}
try:
    background.QImage, background.QPainter, background.QRectF = _FakeImg, _FakePainter, (lambda *a: a)
    background.Qt = types.SimpleNamespace(AspectRatioMode=types.SimpleNamespace(IgnoreAspectRatio=0),
                                          TransformationMode=types.SimpleNamespace(SmoothTransformation=0))
    background._blur = lambda img, r: blurs.append(r) or img
    background._saturate = lambda img, k: img
    background.path = lambda bg: "/nonexistent/pines.jpg"
    background.builtin = lambda k: None
    background.info = lambda: None
    with tempfile.TemporaryDirectory() as td:
        background.FOLDER = td
        _FakeImg.saves = False   # (a folder you can't write to)
        got = [background.make_frost(PIC), background.make_frost(PIC)]
        img = background.frost_image(PIC)
        check("frost, unwritable folder: no file (the pages blur live), made once, the bay still has it",
              (got, len(blurs), img is not None, background.frost_image(PIC) is img, len(blurs)), (["", ""], 1, True, True, 1))
        background._frost_mem.clear(); background._frost_unsaved.clear(); blurs.clear()
        _FakeImg.saves = True
        p1 = background.make_frost(PIC)
        check("frost, writable folder: saved once, the same picture in memory for the bay",
              (p1.endswith(background.frost_name(PIC)), background.make_frost(PIC) == p1, len(blurs), background.frost_image(PIC) is not None, len(blurs)),
              (True, True, 1, True, 1))
finally:
    for k, v in saved.items():
        setattr(background, k, v)
    background._frost_mem.clear(); background._frost_unsaved.clear()

# ---------------------------------------------------------------- the frost layers in CSS and JS
check("css: the frost layers read the made picture, else blur live", (
      "--lf-img: var(--lbg-url); --lf-filter: blur(var(--lf-blur)) saturate(130%);" in css,
      "background-image: var(--l-frost-tint), var(--lf-img);" in css, "filter: var(--lf-filter);" in css,
      bool(re.search(r"(?<!-)filter: blur\(var\(--lf-blur\)\)", css))), (True, True, True, False))
check("lumen.js: placement sets or clears the frost picture; a fresh one is taken in place", (
      'if (bg.frost) { rs.setProperty("--lf-img", `url("${bg.frost}")`); rs.setProperty("--lf-filter", "none"); rs.setProperty("--lf-pad", "0px"); }' in ljs,
      "window.lumenFrostReady = function (u) {" in ljs), (True, True))
check("focus: a page that loaded frosted frosts in and out like any other once you flip Focus",
      "document.documentElement.classList.remove('lumen-frost-keep');" in fop, True)

# ---------------------------------------------------------------- the window behind the views
check("theme: the main window's background under its views is the theme's (picture: its top and bottom colours)", (
      "def paint_window(color: str | None = None) -> None:" in thp, "pal.setBrush(QPalette.ColorRole.Window, brush)" in thp,
      "g.setCoordinateMode(QGradient.CoordinateMode.ObjectMode)" in thp, "    paint_window()" in thp,
      "cw.setAutoFillBackground(False)   # (Anki's own look" in thp), (True,) * 5)
check("intro: the window behind the views is the curtain's colour too", ("paint_window(CURTAIN)" in inp, "paint_window(intro.CURTAIN)" in thp), (True, True))
# (review: at startup the bars showed the lit picture over a page still plain dark for 0.3 to 0.45 s)
ijs = read("web/intro.js")
check("intro: the bars' covers stay plain dark until the page shows the intro's picture, then come up with it", (
      "html.lumen-ibd-on::after{opacity:0;transition:none}" in inp, 'elif cmd.startswith("pic"):' in inp,
      "cmd(`lumen:intro:pic:${picT0}:${Math.round(picDur)}:${PIC ? 1 : 0}`);" in ijs), (True,) * 3)
# (the user: the bars looked different from the rest of the window, then it went dark before coming back)
check("intro: one backdrop for the whole window, on one clock, dissolving with the page's", (
      "lumenIntroPic(p,h,t0,dur)" in inp, "lumenIntroPic(picLayer, picShade, picT0, picDur);" in ijs,
      'root.className = "lumen-ibd" + (PIC ? "" : " ibd-plain");' in ijs,
      "cmd(`lumen:intro:release:${t0}:${dur}`);" in ijs, 'elif cmd.startswith("release"):' in inp,
      "for (const el of [cv, nameEl]) el.animate(" in ijs, "root.animate([{ opacity: 1 }, { opacity: 0 }]" in ijs,
      "calc(var(--lfx,0px) + var(--lfw,100vw)*.5)" in inp, "lumenIntroFrame(" in read("background.py")),
      (True,) * 6 + (False, True, True))
# (gate: as Anki settled its bars before the intro showed, a view flashed a frame of black or of Chromium's #121212)
check("intro: a shield in the curtain's colour over the views until the show is up and they've stopped resizing", (
      "gui_hooks.profile_did_open.append(_shield_up)" in inp, "('lumen:intro:up')" in inp, 'elif cmd == "up":' in inp,
      "WA_TransparentForMouseEvents" in inp, "mw.progress.single_shot(4000, _shield_down, False)" in inp,
      "if not force and quiet < 0.3:" in inp, inp.count("    _shield_down()\n")), (True,) * 6 + (2,))
check("intro: the base colour only while it holds", ("{{background-color:{CURTAIN}!important}}" in inp and "html.lumen-intro-hold{{" in inp,
                                                    "html.lumen-intro-hold,html.lumen-intro-out{{background" in inp), (True, False))
# the shield's lifting, with Qt stood in for: not while a view has just changed size (it hasn't drawn yet), then at once
aqt.gui_hooks = types.SimpleNamespace()
sys.modules["lumen.util"].script_json, sys.modules["lumen.util"].WEB = json.dumps, "/_addons/lumen/web"
_later = []
aqt.mw.progress = types.SimpleNamespace(single_shot=lambda ms, f, _c=True: _later.append((ms, f)))
_spec = importlib.util.spec_from_file_location("lumen.intro", os.path.join(ROOT, "intro.py"))
intro = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(intro)


class _Panel:
    gone = False

    def hide(self):
        self.gone = True

    def deleteLater(self):
        pass


_host = types.SimpleNamespace(removeEventFilter=lambda f: None)
aqt.mw.centralWidget = lambda: _host
intro._views = lambda main=False: []
_p = _Panel()
intro._s.update(shield=(_p, object()), resized=intro.time.monotonic())
intro._shield_down(False)
_held = (_p.gone, bool(intro._s["shield"]), len(_later))
intro._s["resized"] = intro.time.monotonic() - 1
_later.pop()[1]()
check("intro: the shield waits while a view has just changed size, then lifts", (_held, _p.gone, intro._s["shield"]), ((False, True, 1), True, None))
_p = _Panel()
intro._s.update(shield=(_p, object()), resized=intro.time.monotonic())
intro._closing()
check("intro: the shield lifts at once when the profile closes", (_p.gone, intro._s["shield"]), (True, None))

# ---------------------------------------------------------------- your assistant
arrive = mjs[mjs.index("function arrive()"):mjs.index("// stay glued")]
check("mascot: never drawn at the corner before it's placed (from the last spot, or above the window, or hidden)", (
      'else el.style.visibility = "hidden";' in mjs, "} else if (from) { pos.x = from.x; pos.y = from.y;" in mjs,
      'el.style.visibility = "";' in arrive), (True, True, True))
check("mascot: a straight critically damped glide to the new spot, no hop or overshoot", (
      "pos.s = spring(0.45 * m, 1);" in arrive, "- 140" in arrive, "spring(0.9 * m, 0.6)" in mjs), (True, False, False))
# (review: Pip was seated where the header's entrance had it at DOMContentLoaded and stayed there, about 13 px off and
# stranded 122 px away once Explain closed; and a live theme switch left it at the old theme's seat)
check("mascot: rides with its seat while anything around it animates, and lands where it comes to rest", (
      "t.contains(sl) && a.playState === \"running\" && isFinite(a.effect.getComputedTiming().endTime)" in mjs,
      "const ride = () => { if (!on) return; reseat(false);" in mjs, "const stop = performance.now() + 3000;" in mjs,
      "    followSeat();   // (after this placement: the seat may still be on its way in)" in arrive,
      "if (slot() && move) { followSeat(); if (!riding) reseat(!stays()); return; }" in mjs), (True,) * 5)
check("mascot: a new look switched in place seats it again (data-lumen-theme, or a picture on or off)", (
      'r.attributeName === "data-lumen-theme"' in mjs, 'attributeFilter: ["class", "data-lumen-theme"], attributeOldValue: true' in mjs,
      "if (!slot() || dockTo || dragging || staged || sliding() || el.classList.contains(\"hidden\")) return;" in mjs), (True,) * 3)
check("mascot: arrives at DOMContentLoaded, not two frames later", 'document.addEventListener("DOMContentLoaded", () => arrive(), { once: true });' in mjs, True)
check("mascot: idle clock at about half a device pixel a step; still in Focus and at rest; no blinks at rest", (
      "Math.max(slowCap ? 5 : 8, Math.ceil((3.9 * Math.max(0.1, pos.z || 1) * (devicePixelRatio || 1)) / 0.6))" in mjs,
      "const canIdle = () => !reduce && !focused() && !resting();" in mjs,
      'const on = !reduce && mood !== "sleepy" && !resting();' in mjs), (True, True, True))
# (gate: from 05:00 to 09:00 the morning yawn ran at rest every 9 to 16 s, 15 to 40% of a core on a resting page)
yawn = mjs[mjs.index("  function yawn() {"):mjs.index("  setTimeout(yawn, 4000);")]
check("mascot: no morning yawn at rest (or hidden, or in Focus)", ("!resting()" in yawn.split("{")[1], "!focused()" in yawn), (True, True))
# (gate: the bubble is inside the figure, which is scaled to 0.69 in the home screen's seat: its words were 8 px there)
check("mascot: what it says is counter-scaled by its zoom, so it reads at 12 px in the seat too", (
      "font: 600 calc(12px / var(--k))/1.2" in mjs, "padding: calc(7px / var(--k)) calc(11px / var(--k));" in mjs,
      "max-width: calc(240px / var(--k));" in mjs, 'bubble.style.setProperty("--pip-z", String(k));' in mjs,
      "const w = bubble.offsetWidth * bubbleZ, h = bubble.offsetHeight * bubbleZ" in mjs, "if (y - 4 - h < pad)" in mjs,
      "translate(calc(-50% + var(--bx" in mjs), (True,) * 6 + (False,))
# (gate: a new page drew no frame for 170 to 230 ms after its first, and a resize as the bars settled put Pip straight
# into its seat: from the cards back to your decks it was in its corner, then seated, nothing between)
check("mascot: the glide onto a new screen is seen from its start; a resize on the way only re-aims it", (
      "Math.min(newSteps > 0 ? 1 / 30 : 0.25," in mjs, arrive.count("newSteps = 6;"),
      'addEventListener("resize", () => { if (!dragging) place(corner, !raf);' in mjs), (True, 2, True))
check("avatars: canvas assistants idle at 15 fps on a timer, none at rest or in Focus unless needed, no DOM poll", (
      "const gap = !slow && (active || now - lastInput < 3000) ? 0 : 66;" in ajs,
      'if ((root.contains("lumen-still") || root.contains("lumen-focus")) && !active && now > settleTo && !needs()) { last = 0; return; }' in ajs,
      'attributeFilter: ["class"], subtree: true' in ajs,
      "} catch (e) { setInterval(scan, 600); }" in ajs, ajs.count("setInterval(scan, 600)")), (True, True, True, True, 1))
# the loop itself, in node on a fake page with a hand-driven clock (review: thinking, talking and reactions froze in
# Focus and at rest, and an assistant picked while Focus was on stayed a blank canvas)
try:
    r = subprocess.run(["node", os.path.join(ROOT, "tests", "js", "avatars_loop.test.cjs")], capture_output=True, text=True, timeout=60)
    res = json.loads((r.stdout.strip().splitlines() or ["null"])[-1] or "null") or {"fails": [r.stderr[-300:]]}
    check("avatars loop (node): drawn when needed at rest and in Focus, stops after, 15 fps idle", res.get("fails"), [])
except FileNotFoundError:
    print("(node not found: the avatars loop not run)")
check("resting: answering with the keyboard lets the page rest; typing in a field doesn't", (
      '["pointermove", "pointerdown", "wheel"].forEach((e) => addEventListener(e, poke' in ljs,
      'addEventListener("keydown", (e) => { if (typing(e)) poke(); }' in ljs, '".lumen-pip:not(.busy), .h-pip, .lumen-av"' in ljs),
      (True, True, True))

# ---------------------------------------------------------------- the copy bug: the card never frames the note type's fixed parts
check("css: the card's will-change is opacity only", ("html.lumen-reviewer #qa { will-change: opacity; }" in css,
                                                      "will-change: opacity, transform" in css), (True, False))
check("css: a picture card holding fixed parts has its glass without backdrop blur", (
      "html.lumen-bgimg.lumen-reviewer.lumen-qa-fixed #qa { -webkit-backdrop-filter: none; backdrop-filter: none;" in css,
      'root.classList.toggle("lumen-qa-fixed", !!qa && holdsFixed(qa))' in ljs), (True, True))
anim = ljs[ljs.index("function animateQA()"):ljs.index("const markFixed")]
check("lumen.js: the card fades in by opacity only", ("translateY" in anim, "[{ opacity: 0 }, { opacity: 1 }]" in anim), (False, True))
check("lumen.js: neither the glide nor the slide puts a transform on a box holding fixed parts", (
      "!reduce() && !holdsFixed(qa)) { const now = glideNow();" in ljs,
      "if (rel && !words && depth < 8) { walk(c, depth + 1); continue; }" in ljs), (True, True))
# (review: #qa itself has words of its own on most cards, and was translated while Explain slid: the tag bar jumped
# onto the card for 0.8 s each way. Such a box moves by a relative offset, with no will-change, put back after)
check("lumen.js: a box holding fixed parts with words of its own slides by a relative offset, never a translate", (
      'if (u.rel) u.el.style.left = v ? (u.l0 + x).toFixed(2) + "px" : u.left;' in ljs,
      'if (u.rel) { if (getComputedStyle(u.el).position === "static") u.el.style.position = "relative"; return; }' in ljs,
      "if (u.rel) u.el.style.position = u.pos; else u.el.style.willChange = u.wc || \"\";" in ljs,
      "if (rel && !offsetable(c, cs)) continue;" in ljs), (True,) * 4)

check("lumen.js: no sideways scrollbar while it slides (it took 10px off the window and lifted a fixed bar)", (
      'root.classList.toggle("lumen-slide-nox", !!sx && sx.scrollWidth <= sx.clientWidth);' in ljs,
      "html.lumen-sliding.lumen-slide-nox { overflow-x: hidden; }" in css), (True, True))

# holdsFixed and offsetable themselves, in node with a tiny fake DOM
js = ljs[ljs.index("  const fixedIn = (el) => {"):ljs.index("  function startGlide(")]
js += ljs[ljs.index("  function offsetable(c, cs) {"):ljs.index("  // (the blocks that move by themselves")]
probe = js + r"""
const mk = (pos, kids = [], op) => { const n = { pos, kids, op, getElementsByTagName() { const out = []; (function w(m) { m.kids.forEach((k) => { out.push(k); w(k); }); })(this); return out; },
  contains(x) { return x === this || this.getElementsByTagName().includes(x); } }; Object.defineProperty(n, "offsetParent", { get() { return n.op === "self" ? n : n.op || null; } }); return n; };
globalThis.getComputedStyle = (e) => ({ position: e.pos });
const card = mk("static", [mk("static", [mk("fixed")]), mk("static")]), plain = mk("static", [mk("absolute"), mk("static")]);
// a long card: 450 spans, then the note type's tag bar (past the old 400-element cap)
const long = mk("static", [...Array.from({ length: 450 }, () => mk("static")), mk("fixed")]);
const inner = mk("relative", [mk("absolute")]); inner.kids[0].op = inner;
const keeps = mk("static", [inner]), leaks = mk("static", [mk("absolute", [], {})]);
console.log(JSON.stringify([holdsFixed(card), holdsFixed(plain), holdsFixed({}), holdsFixed(long), holdsFixed(long, fixedIn(long)),
  holdsFixed(plain, fixedIn(card)), fixedIn(long).length, offsetable(keeps, { position: "static" }), offsetable(leaks, { position: "static" }),
  offsetable(card, { position: "relative" }), offsetable(card, { position: "absolute" })]));"""
try:
    out = subprocess.run(["node", "-e", probe], capture_output=True, text=True, timeout=30).stdout.strip()
    check("holdsFixed: a fixed part anywhere inside, past 400 elements too, and only then; offsetable only if nothing absolute leaves",
          json.loads(out or "null"), [True, False, False, True, True, False, 1, True, False, True, False])
except FileNotFoundError:
    print("(node not found: holdsFixed not run)")

# ---------------------------------------------------------------- review fixes, round 2
thy = read("theme.py")
# (Pip blinked out for 1 to 4 frames between screens: it came in as one of the body's later scripts, and the new screen
# drew some frames before it. Now from the page's head, put on the page the moment the body starts)
check("Pip from the head: avatars.js and mascot.js are head scripts, not body ones (main-window pages)", (
      """web_content.head += f'<script src="{WEB}/avatars.js"></script><script src="{WEB}/mascot.js"></script>'""" in thy,
      'web_content.js.append(f"{WEB}/mascot.js")' in thy), (True, False))
check("Pip: its spot saved as any page goes (a long stay, then Anki's own S or Decks: it carries on, no drop from above)",
      'addEventListener("pagehide", () => { if (!staged) save(); });' in mjs, True)
try:
    r = subprocess.run(["node", os.path.join(ROOT, "tests", "js", "mascot_first_frame.test.cjs")], capture_output=True, text=True, timeout=60)
    res = json.loads((r.stdout.strip().splitlines() or ["null"])[-1] or "null") or {"fails": [r.stderr[-300:]]}
    check("Pip's first frame (node): on the page and placed as the body starts; Focus: drawn when it keeps its corner; "
          "its glide seen from the start, not cut short by a resize; its words counter-scaled in the seat",
          res.get("fails"), [])
except FileNotFoundError:
    print("(node not found: Pip's first frame not run)")
# (Browse: a black box for ~3 frames where the note editor loads. A stylesheet set on the Browse window itself does it,
# on both Anki versions: the rules now live in the app's stylesheet, matched only by a Browse window wearing Lumen's look)
bsk = read("browser_skin.py")
check("Browse: no stylesheet on the window; app-wide rules for a Browse window that wears Lumen's look", (
      "browser.setStyleSheet(" in bsk, "gui_hooks.style_did_init.append(on_style)" in bsk,
      "gui_hooks.browser_menus_did_init.append(_wear)" in bsk, '_SCOPE = f\'Browser[{SKIN_PROP}="on"]\'' in bsk), (False, True, True, True))
_ns = {}
_src = bsk[bsk.index("SKIN_PROP = "):bsk.index("def on_style(")]
exec("import re\n" + _src, _ns)
_q = _ns["scoped"]("QMainWindow, QWidget#centralwidget { background: red; }\n/* note */ QWidget { font-size: 12.5px; }\n"
                   "QMainWindow::separator { width: 1px; }\nQToolTip { color: blue; }\nQDockWidget#Sidebar > QWidget { background: x; }")
check("Browse: rules scoped to the window (its own, descendants, separator; tooltips left to popups.py)", _q.splitlines(), [
      'Browser[lumenSkin="on"], Browser[lumenSkin="on"] QWidget#centralwidget { background: red; }',
      'Browser[lumenSkin="on"] QWidget { font-size: 12.5px; }',
      'Browser[lumenSkin="on"]::separator { width: 1px; }',
      'Browser[lumenSkin="on"] QDockWidget#Sidebar > QWidget { background: x; }'])
# (Explain, first open: the site's page black for a frame or two as it was first shown. It draws a frame out of sight
# first, then takes the wait card's place)
sbs = read("sidebar.py")
check("Explain: a site draws out of sight before it's first shown (a frame of its own, at most FIRST_MS)", (
      "view.setGeometry(-20000, 0," in sbs, "runJavaScript(_FIRST_FRAME_JS, _FRAME_WORLD)" in sbs,
      "QTimer.singleShot(FIRST_MS, lambda: self._drawn(view))" in sbs,
      "self.stack.setCurrentWidget(v)" in sbs[sbs.index("def loaded("):sbs.index("view.loadFinished.connect(loaded)")],
      'and view.property("lumenDrawn"):' in sbs[sbs.index("def show_tab("):sbs.index("def _bring_in(")]), (True, True, True, False, True))

check("cards page: the theme's colours from its first frame (no white flash before Anki's card classes)",
      "html.lumen-reviewer.lumen-theme-cards body { background-color: var(--l-bg) !important; color: var(--l-text) !important; }" in css, True)
check("bottom bar: its table's padding inside its width (centred, nothing past the edge)", "html.lumen-bottom #header { box-sizing: border-box; }" in css, True)
# (review: a full-height scrollbar flashed for a frame or two as you left the cards: the new page painted at its size
# before Lumen fitted it. No scrollbar from the first frame until lumen.js's first fit; only on pages lumen.js comes to)
thy = read("theme.py")
check("scrollbar: none until the page's first fit (lumen-sb-wait from theme.py, dropped by fitAll even if it throws)", (
      "html.lumen:is(.lumen-sb-none, .lumen-sb-wait):not(.lumen-mac) body:not(.isMac)::-webkit-scrollbar," in css,
      'finally { root.classList.remove("lumen-sb-wait"); } };' in ljs,
      "web_content.head += head_snippet(cls, type(context).__name__, sb_wait=True)" in thy,
      "(['lumen-sb-wait'] if sb_wait else [])" in thy), (True,) * 4)
# (review: Anki 23.10 showed the cards page some frames before the first card, its empty glass box a blinking bar)
check("cards page: the card box isn't drawn while it's empty", "html.lumen-reviewer #qa:empty { visibility: hidden; }" in css, True)

# ---------------------------------------------------------------- house rules
for rel in ("background.py", "theme.py", "intro.py", "focus.py", "sidebar.py", "web/lumen.js", "web/lumen.css", "web/mascot.js",
            "web/avatars.js", "tests/test_motion.py", "tests/js/avatars_loop.test.cjs", "browser_skin.py",
            "tests/js/mascot_first_frame.test.cjs"):
    text = read(rel)
    check(f"{rel}: no em or en dashes", re.search("[\u2013\u2014]", text), None)
    if rel.endswith(".py"):
        try:
            ast.parse(text, feature_version=(3, 9))
            ok = True
        except SyntaxError:
            ok = False
        check(f"{rel}: Python 3.9", ok, True)

print(f"{count - fails}/{count} passed" + (" FAIL" if fails else ""))
sys.exit(1 if fails else 0)
