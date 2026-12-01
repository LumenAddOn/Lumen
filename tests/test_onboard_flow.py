"""The welcome tour (onboard.py, web/onboard.js) and the look around after it (coach.py, web/coach.js). Without Anki:
python3 -I tests/test_onboard_flow.py

- Profile links: the tour sends "profile" before "done" (done clears the tour's one-time code, so a command sent
  after it is dropped); Profile opens and the tour counts as seen. In the other order Profile doesn't open.
- Every tour command needs the code and the home screen; "Not now" on the last step marks the look around seen.
- The tour's opener runs once: after the boot intro, or after 9 s if the intro never says it's done.
- The look around: what it's told (no takeBreak; Cram only where it can run; whether a picture is on screen), the
  top bar's buttons measured and moved into the home page's coordinates, both Remote and Focus glowing, a button
  tucked into More glowing as More, no shortcut left that opens Profile from the home page.
- The copy: seven tour steps and seven cards (eight replayed), the hand-off, Remote, Focus and Party mode named, Party's
  games by their current names, no claim that everyday requests need AI, and every example request in quotes is
  one the assistant understands without AI (intent.py). No em or en dashes; Python 3.9.
"""
import ast
import importlib.util
import json
import os
import re
import shutil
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


# ---------------------------------------------------------------- just enough of Anki
class Hooks(list):
    pass


evals = {"toolbar": [], "web": [], "bottom": []}


class Web:
    def __init__(self, name, x=0, zoom=1.0, answer=None):
        self.name, self.x, self.zoom, self.answer = name, x, zoom, answer

    def eval(self, js):
        evals[self.name].append(js)

    def evalWithCallback(self, js, cb):
        evals[self.name].append(js)
        cb(self.answer)

    def isVisible(self):
        return True

    def width(self):
        return 1400

    def zoomFactor(self):
        return self.zoom

    def mapToGlobal(self, p):
        return types.SimpleNamespace(x=lambda: self.x + p.x(), y=lambda: p.y())


class QPoint:
    def __init__(self, x, y):
        self._x, self._y = x, y

    def x(self):
        return self._x

    def y(self):
        return self._y


aqt = types.ModuleType("aqt")
aqt.gui_hooks = types.SimpleNamespace(webview_did_receive_js_message=Hooks(), state_did_change=Hooks(), profile_will_close=Hooks(),
                                      deck_browser_will_render_content=Hooks())
aqt.mw = types.SimpleNamespace(web=Web("web"), toolbar=types.SimpleNamespace(web=Web("toolbar")), bottomWeb=Web("bottom"), state="deckBrowser")
sys.modules["aqt"] = aqt
qt = types.ModuleType("aqt.qt")
qt.QPoint = QPoint
sys.modules["aqt.qt"] = qt
db = types.ModuleType("aqt.deckbrowser")


class DeckBrowser:
    pass


class Reviewer:
    pass


db.DeckBrowser = DeckBrowser
sys.modules["aqt.deckbrowser"] = db

pkg = types.ModuleType("lumen")
pkg.__path__ = [ROOT]
pkg.refresh_tray_avatar = lambda: None
sys.modules["lumen"] = pkg

CONF = {}
util = types.ModuleType("lumen.util")
util.script_json = lambda d: json.dumps(d)
util.set_conf = lambda **k: CONF.update(k)
util.conf = lambda: CONF
sys.modules["lumen.util"] = util

opened = []
profile = types.ModuleType("lumen.profile")
profile.show = lambda section=None, row=None: opened.append((section, row))
profile.get = lambda: {"name": "", "resources": []}
profile.RESOURCES = ["School or my own decks", "UWorld"]
brain = types.ModuleType("lumen.brain")
brain.PROVIDERS = {"groq": {}, "gemini": {}}
brain.available = lambda: False
brain.provider = lambda: ""
brain.label = lambda: ""
brainflow = types.ModuleType("lumen.brainflow")
brainflow.view = lambda: {"providers": {"groq": {"state": {"state": "none"}, "result": None, "hasKey": False}}}
brainflow.works = lambda p: False
brainflow.OLLAMA_PULL = "ollama pull qwen3"
sidebar = types.ModuleType("lumen.sidebar")
sidebar.state = lambda: {"sites": ["google"], "primary": "google", "signed": {}}
topbar = types.ModuleType("lumen.topbar")
topbar.dock = lambda: {"side": "centre", "compact": False}
theme = types.ModuleType("lumen.theme")
theme.assistant_info = lambda: {"name": "Sprout", "avatar": "pip"}
cram = types.ModuleType("lumen.cram")
CRAM = {"v": 260904}
cram.anki_version = lambda: CRAM["v"]
cram.supported = lambda v: int(v) >= 231200
background = types.ModuleType("lumen.background")
BG = {"v": {"file": "pines.jpg", "builtin": "pines"}}
background.active = lambda: BG["v"]
background.info = lambda: None
background.BUILTIN = {"pines": "pines.jpg"}
background.url = lambda bg: "/_addons/lumen/web/bg/" + bg["file"]
for name, mod in (("profile", profile), ("brain", brain), ("brainflow", brainflow), ("theme", theme), ("cram", cram),
                  ("background", background), ("sidebar", sidebar), ("topbar", topbar)):
    sys.modules["lumen." + name] = mod
    setattr(pkg, name, mod)


def load(name):
    spec = importlib.util.spec_from_file_location("lumen." + name, os.path.join(ROOT, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["lumen." + name] = mod
    spec.loader.exec_module(mod)
    setattr(pkg, name, mod)
    return mod


onboard = load("onboard")
coach = load("coach")
home = DeckBrowser()


def tour(*cmds, ctx=home, code=None):
    c = onboard._new_code() if code is None else code
    for m in cmds:
        cmd, _, arg = m.partition(":")
        onboard.on_js(False, f"lumen:onboard:{cmd}:{c}:{arg}", ctx)
    return c


# ---------------------------------------------------------------- 1. Profile links (B2)
opened.clear(); CONF.clear()
tour("profile:brain", "done")
check("AI step's Profile link: profile then done opens Profile at the AI section", opened, [("brain", None)])
check("... and the tour counts as seen", CONF.get("onboarded"), True)
opened.clear(); CONF.clear()
tour("profile", "done")
check("last step's Profile link opens Profile", opened, [(None, None)])
check("... and the tour counts as seen", CONF.get("onboarded"), True)
opened.clear()
tour("done", "profile:brain")
check("done first clears the code: a Profile command after it is dropped", opened, [])
check("the code is gone after done", onboard._code["v"], "")

js = read("web/onboard.js")
for link, cmd in (("#ob-more", "lumen:onboard:profile:brain"), ("#ob-prof", "lumen:onboard:profile")):
    m = re.search(re.escape(f'page.querySelector("{link}")') + r"[^\n]*", js) or re.search(r'if \(pr\) pr\.onclick[^\n]*', js)
    line = m.group(0) if m else ""
    if link == "#ob-prof":
        m = re.search(r"pr\.onclick = [^\n]*", js)
        line = m.group(0) if m else ""
    check(f"{link}: sends {cmd} before finishing", 0 <= line.find(f'cmd("{cmd}")') < line.find("finish("), True)

# ---------------------------------------------------------------- 2. the code and the home screen
opened.clear()
onboard._new_code()
onboard.on_js(False, "lumen:onboard:profile:wrongcode:brain", home)
check("a wrong code opens nothing", opened, [])
c = onboard._new_code()
onboard.on_js(False, f"lumen:onboard:profile:{c}:brain", Reviewer())
check("another screen's page can't drive the tour", opened, [])
check("other messages pass through", onboard.on_js("x", "lumen:other:thing", home), "x")

CONF.clear()
check("coach: done marks the look around seen (Not now on the tour's last step)", coach.on_js(False, "lumen:coach:done", home), (True, None))
check("... coached saved", CONF.get("coached"), True)
CONF.clear()
coach.on_js(False, "lumen:coach:done", Reviewer())
check("coach: only the home screen's walkthrough is heard", CONF.get("coached"), None)
opened.clear()
coach.on_js(False, "lumen:coach:go:profile", home)
check("coach: the old shortcut that opened Profile is gone", opened, [])
check("Not now sends coach done after finishing the tour", bool(re.search(r'later\.onclick = \(\) => \{ finish\("done"\); send\("lumen:coach:done"\); \}', js)), True)

# ---------------------------------------------------------------- 3. the tour opens once, after the intro or 9 s
s = onboard.script()
check("tour opener: go() runs once", "var ran=0;function go(){if(ran++)return;" in s, True)
check("tour opener: 9 s fallback beside the intro listener", "setTimeout(go, 9000)" in s, True)
check("data says where your picture is (the dock)", "dock" in onboard.data(), True)
if shutil.which("node"):
    body = s[len("<script>"):-len("</script>")]
    harness = r"""
const calls = []; const timers = []; const listeners = {};
global.window = global; global.LUMEN = { motion: 1 };
global.lumenOnboard = (d) => calls.push(d.code ? "tour" : "?");
global.setTimeout = (f, ms) => { timers.push([ms, f]); return timers.length; };
global.document = { addEventListener: (n, f, o) => { listeners[n] = f; } };
const run = (fire) => { calls.length = 0; timers.length = 0; for (const k in listeners) delete listeners[k];
  global.LUMEN_INTRO = fire === "none" ? undefined : {};
  eval(BODY);
  if (fire === "event") listeners["lumen-intro-done"]();
  // run every timer (the 9 s fallback and the 1.1 s settle), twice over, as time passes
  for (let k = 0; k < 4; k++) timers.splice(0).sort((a, b) => a[0] - b[0]).forEach(([, f]) => f());
  return calls.length; };
console.log(JSON.stringify({ intro_event: run("event"), intro_never: run("never"), no_intro: run("none") }));
""".replace("BODY", json.dumps(body))
    r = subprocess.run(["node", "-e", harness], capture_output=True, text=True, timeout=30)
    try:
        got = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        got = r.stderr[-300:]
    check("tour opener in node: once with the intro event (and the fallback), once without it, once with no intro",
          got, {"intro_event": 1, "intro_never": 1, "no_intro": 1})

# ---------------------------------------------------------------- 4. coach.py
d = coach.data()
check("coach data: no takeBreak", "takeBreak" in d, False)
check("coach data: the assistant's name", d["name"], "Sprout")
check("coach data: Cram on a new Anki", d["cram"], True)
check("coach data: a picture on screen", d["pic"], True)
CRAM["v"] = 231001; BG["v"] = None
d = coach.data()
check("coach data: no Cram on 23.10.1", d["cram"], False)
check("coach data: no picture (a flat theme)", d["pic"], False)
cram.supported = lambda v: 1 / 0
background.active = lambda: 1 / 0
d = coach.data()
check("coach data: a failing check is False, not an error", (d["cram"], d["pic"]), (False, False))
check("coach.py has no takebreak helper left", hasattr(coach, "_has_takebreak"), False)

check("HL: Remote and Focus glow together", coach.HL.get("left"), ".lumen-tray-btn.remote, .lumen-tray-btn.focus")
def glow_js():
    return [e for e in evals["toolbar"] if "lumen-coach-hl" in e and "lumenCcDim" not in e]


def dim_js(view):
    return [e for e in evals[view] if "lumenCcDim(" in e]


evals["toolbar"].clear()
coach.on_js(False, "lumen:coach:hl:left", home)
hl = glow_js()[-1] if glow_js() else ""
check("highlight uses querySelectorAll (both buttons)", "querySelectorAll(\".lumen-tray-btn.remote, .lumen-tray-btn.focus\")" in hl, True)
check("a button tucked into More glows as More", "closest('.lumen-ovf')" in hl and ".lumen-more" in hl, True)
check("a card's glow comes with the look around's scrim over the top bar", (dim_js("toolbar") or [""])[-1].endswith('lumenCcDim("coach");'), True)
coach.on_js(False, "lumen:coach:hl:bogus", home)
check("an unknown highlight only clears", "classList.add" in glow_js()[-1], False)
if shutil.which("node"):   # what the top bar is sent must be JavaScript that parses
    for js_ in (hl, glow_js()[-1], coach._BAR_JS % json.dumps(coach.BAR), dim_js("toolbar")[-1]):
        r = subprocess.run(["node", "-e", "new Function(require('fs').readFileSync(0, 'utf8'))"], input=js_, capture_output=True, text=True, timeout=30)
        check("top bar script parses: " + js_[:60], r.returncode, 0)

check("to_page: centre x, same zoom, no offset", coach.to_page([100, 0, 140, 30], 1.0, 1.0, 0), 120)
check("to_page: zoomed bar, offset views", coach.to_page([100, 0, 140, 30], 1.5, 1.25, -30), round((120 * 1.5 - 30) / 1.25, 1))
check("to_page: tucked into More stays 'more'", coach.to_page("more", 1, 1, 0), "more")
check("to_page: not showing is None", coach.to_page(None, 1, 1, 0), None)
check("to_page: junk is None", coach.to_page([1, 2], 1, 1, 0), None)

aqt.mw.toolbar.web = Web("toolbar", x=10, zoom=1.0, answer=json.dumps(
    {"explain": [1200, 4, 1290, 32], "avatar": [1340, 2, 1372, 34], "remote": "more", "focus": None, "more": [1300, 4, 1330, 32]}))
aqt.mw.web = Web("web", x=0, zoom=1.0)
evals["web"].clear()
coach.on_js(False, "lumen:coach:bar", home)
sent = evals["web"][-1] if evals["web"] else ""
m = re.search(r"lumenCoachBar\((\{.*\})\);", sent)
bar = json.loads(m.group(1)) if m else {}
check("bar measured: Explain's centre, moved into the home page", bar.get("explain"), 1255.0)
check("bar measured: your picture", bar.get("avatar"), 1366.0)
check("bar measured: Remote tucked into More", bar.get("remote"), "more")
check("bar measured: Focus not showing", bar.get("focus"), None)
check("bar measured: More", bar.get("more"), 1325.0)
check("the measuring script asks for every button", all(json.dumps(sel)[1:-1] in evals["toolbar"][-1] for sel in coach.BAR.values()), True)

# ---------------------------------------------------------------- 4b. the bars dim with the tour and the look around
for v in evals.values():
    v.clear()
coach.on_js(False, "lumen:coach:hl:none", home)
check("a card with nothing in the bar lit: both bars get the look around's scrim",
      [x[-1].endswith('lumenCcDim("coach");') for x in (dim_js("toolbar"), dim_js("bottom"))], [True, True])
coach.on_js(False, "lumen:coach:done", home)
check("the look around's end lifts both bars' scrim and the glow",
      ([x[-1].endswith('lumenCcDim("");') for x in (dim_js("toolbar"), dim_js("bottom"))], "classList.add" in glow_js()[-1]), ([True, True], False))
for v in evals.values():
    v.clear()
coach.on_js(False, "lumen:coach:hl:none", Reviewer())
check("another screen's page can't dim the bars", dim_js("toolbar") + dim_js("bottom"), [])
tour("dim:on")
check("the tour dims both bars with its own scrim", [x[-1].endswith('lumenCcDim("tour");') for x in (dim_js("toolbar"), dim_js("bottom"))], [True, True])
tour("dim:see")
check("... lifted on the theme step", dim_js("toolbar")[-1].endswith('lumenCcDim("tour see");'), True)
n_dims = len(dim_js("toolbar"))
onboard._new_code()
onboard.on_js(False, "lumen:onboard:dim:wrongcode:on", home)
check("... only with the tour's code", len(dim_js("toolbar")), n_dims)
tour("done")
check("the tour's end lifts it", dim_js("toolbar")[-1].endswith('lumenCcDim("");'), True)
coach.setup()
check("a full rebuild of the home page (a replay, a theme switch) clears the glow and the scrim: hooked",
      len(aqt.gui_hooks.deck_browser_will_render_content), 1)
for v in evals.values():
    v.clear()
aqt.gui_hooks.deck_browser_will_render_content[-1](None, None)
check("... and it does", (bool(glow_js()) and "classList.add" not in glow_js()[-1], dim_js("toolbar")[-1].endswith('lumenCcDim("");')), (True, True))
for v in evals.values():
    v.clear()
aqt.gui_hooks.state_did_change[-1]("overview", "deckBrowser")
check("leaving the home screen clears them too", dim_js("bottom")[-1].endswith('lumenCcDim("");'), True)
aqt.gui_hooks.state_did_change[-1]("deckBrowser", "overview")
check("... coming back to it doesn't", len(dim_js("bottom")), 1)
check("the theme step names each theme as Customize does (no labels: the tour's own)", onboard.looks_view().get("labels"), {})
# the real names (util.py, read without importing it: here util is a stand-in)
LABELS = next(ast.literal_eval(n.value) for n in ast.parse(read("util.py")).body
              if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "THEME_LABELS" for t in n.targets))
util.THEME_LABELS = LABELS
check("... and with them", onboard.looks_view().get("labels"), LABELS)
del util.THEME_LABELS

# in a real browser (Playwright's Chromium, when it's there): the hand-off, the ⌘K bar over either, the deck card (also
# under the overdue banner, where the page glides up for it and back, and stays put when the card shows again), the
# live region, the tiles, the AI step at 1024x506 and the bars' scrim with its hole (tests/js/onboard_coach.test.cjs)
if shutil.which("node"):
    env = dict(os.environ, DIM_JS=coach._DIM_JS.replace("__CSS__", json.dumps(coach._DIM_CSS)) + 'lumenCcDim("coach");',
               LABELS=json.dumps(LABELS))
    r = subprocess.run(["node", os.path.join(ROOT, "tests", "js", "onboard_coach.test.cjs")], capture_output=True, text=True, timeout=240, env=env)
    try:
        got = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        got = {"fails": [r.stdout[-400:] + r.stderr[-400:]]}
    if got.get("skipped"):
        print("browser checks skipped:", got["skipped"])
    else:
        for f in got.get("fails", []):
            check("browser: " + f[:300], False, True)
        check("browser: every check ran", got.get("n", 0) >= 177, True)

# ---------------------------------------------------------------- 5. the copy
cj = read("web/coach.js")
smap = re.search(r"const S = \{([^}]*)\}", js).group(1)
check("tour: seven steps, by name", re.findall(r"(\w+):", smap), ["hello", "buddy", "look", "brain", "sites", "you", "done"])
steps = js[js.index("const STEPS = ["):js.index("    ];", js.index("const STEPS = ["))]
check("tour: seven step pages", len(re.findall(r"^      \(\) => `", steps, re.M)), 7)
check("tour: the Two ways step is gone", "Two ways to get help" in js, False)
check("tour: no Start studying label", "Start studying" in js, False)
check("tour: last button Show me around (first run) or Done", 'last ? (d.coach ? "Show me around" : "Done")' in js, True)
check("tour: names Explain, Remote, Focus and Party mode before the look around",
      "points out Explain, Remote, Focus and Party mode" in js, True)
check("tour: Claude key help says the Claude Console", 'claude: "In the Claude Console, choose Create Key. Billed per use."' in js, True)
check("tour: the old 'You press Enter' line is gone", "You press Enter" in js, False)
check("tour: Skip and Esc point to the replay", "Set up later from Tools → Lumen → Welcome tour, or" in js, True)
check("hand-off: no hello card, the tour's AI state, the docked assistant",
      all(k in js for k in ("skipIntro: true", "brain: !!(st.brain && st.brain.ready) || d.coach.brain", "docked }")), True)
check("hand-off: the coach starts at once (no undock, no celebration first)",
      bool(re.search(r'if \(how === "coach" && d\.coach && window\.lumenCoach\) \{(\s*//[^\n]*\n)+\s*lumenCoach\(', js)), True)
check("hand-off: whether the theme picked in the tour has a picture (not what was on when it opened)",
      'pic: st.theme === "custom" || Object.prototype.hasOwnProperty.call(LK.builtin || {}, st.theme)' in js, True)
check("tour: no height animation (one sheet height)", 'animate([{ height:' in js, False)
check("tour sheet: aria-modal", 'role="dialog" aria-modal="true"' in js, True)

cards = cj[cj.index("const STEPS = ["):cj.index("    ];", cj.index("const STEPS = ["))]
titles = re.findall(r"\bt: `([^`]*)`|\bt: \"([^\"]*)\"", cards)
titles = [a or b for a, b in titles]
check("coach: seven cards plus the hello card on a replay", len(titles), 8)
check("coach: the cards, in order", titles, ["Hi, I'm ${N}!", "Ask me, or press ${keycap(K)}", "Answers without leaving Anki", "Remote and Focus",
                                           "Your decks", "Games and Party mode", "Schedule when life gets busy", "Everything else is behind your picture"])
check("coach: the hello card only when not handed over", "...(d.skipIntro ? [] : [{" in cards, True)
check("coach: Remote and Focus card points at the left buttons", 'top: "left"' in cards, True)
check("the phone's own first-connect tour is pointed to where you connect it (phonedlg.js)",
      "The first time, your phone shows you how it works." in read("web/phonedlg.js"), True)
check("coach: Games card lights #h-games only", 'document.getElementById("h-games")' in cards and ".h-actions" not in cards, True)
check("coach: Schedule always there (no takeBreak)", "takeBreak" in cj, False)
check("coach: Cram sentence only where Cram runs", "(d.cram ?" in cards, True)
check("coach: Focus softens the picture only with a picture", "d.pic ?" in cj, True)
check("coach: old cards gone", any(t in cj for t in ("finds anything", "Your day at a glance", "That's it!")), False)
check("coach: the last card says Done (it opens no deck)", ('s.end ? "Done"' in cj, "Start studying" in cj), (True, False))
check("coach: spotlight follows a scroll or resize 1:1 (no cur = null)", "cur = null; layout" in cj, False)
check("coach: no smooth scroll", 'behavior: "smooth"' in cj, False)
# the overdue banner above the deck list in a small window: a target that fits with the card under it, just not where it
# sits, is scrolled up just far enough (not trimmed to its header and one row), and the page glides there with the light
check("coach: a target that fits once higher up goes up for the card (not trimmed)",
      ('const under = ["end", "scrollMarginBottom", ch + 2 * GAP + 14];' in cj, "else if (!fits()) how = under;" in cj), (True, True))
# ...and when its card shows again (Back then Next, a replay on a page left scrolled) it is already there: the edge rule's
# middle, which leaves the card no room under it, gives way to that same place, so the page doesn't swing back down
check("coach: a target the middle leaves no room for goes where the card fits under it (measured where it landed)",
      'if (how[0] === "center" && !fits()) bring(under);' in cj, True)
check("coach: the page glides on the light's own curve and time",
      ("new KeyframeEffect(null, null, { duration: ms(GLIDE.ms), easing: GLIDE.ease })" in cj,
       "spot.animate([px(from), px(to)], { duration: ms(GLIDE.ms), easing: GLIDE.ease })" in cj), (True, True))
check("coach: placed where the page ends up, then the glide (and a new card stops the last one first)",
      bool(re.search(r"if \(paging\) paging\.stop\(\);\s*const el = target\(s\), moves = [^;]*reveal\(el\) : \[\];\s*layout\(s\);\s*glidePage\(moves\);", cj)), True)
check("coach: reduced motion: the page is simply there", "if (!moves.length || reduce() ||" in cj, True)
check("coach: the student's own scroll takes over a glide", "Math.abs(m.x.scrollTop - m.at) > 1" in cj, True)
check("coach: the light isn't re-aimed by the page's own glide", 'if (paging && e && e.type === "scroll") return;' in cj, True)
check("coach: reads the live spotlight before stopping a glide", "getComputedStyle(spot)" in cj, True)
# a top bar card keeps measuring the bar while it shows (it re-fits on its own), and stops when it's done
fin = cj[cj.index("function finish(all)"):cj.index("function key(e)")]
shw = cj[cj.index("function show(dir)"):cj.index("function go(delta)")]
check("coach: a top bar card keeps measuring the bar", 'poll = setInterval(() => send("lumen:coach:bar")' in shw and "if (s.top) {" in shw, True)
check("coach: the measuring stops on the next card and at the end", ("clearInterval(poll)" in shw, "clearInterval(poll)" in fin), (True, True))
check("coach: an unchanged bar redraws nothing", "JSON.stringify(bar) !== was" in cj, True)
# your assistant settles into its seat when the sheet (or the card) has arrived, not after a fixed delay (on a busy
# computer the first frame can come late: Anki 23.10.1 left it over the tour's title)
check("tour: your assistant follows its seat when the sheet has arrived", ("arrive.finished.then(() => { if (docked) M.follow(); }" in js, "M.follow(), ms(" in js), (True, False))
check("coach: and into the card's seat when the card has arrived", ".finished.then(() => { if (docked && M && root.id) M.follow(); }" in cj, True)
check("coach: and when the card has moved to its next place", 'card.addEventListener("transitionend", (e) => { if (e.target === card && docked && M && root.id) M.follow(); })' in cj, True)

for name, src in (("onboard.js", js), ("coach.js", cj)):
    low = src.lower()
    check(f"{name}: never says AI is needed for everyday requests",
          any(p in low for p in ("connect ai to me in profile and i'll do these", "with ai, ${buddy()} understands what you ask and")), False)

# Party mode, with its games' current names (party_games.MODES)
modes = {}
tree = ast.parse(read("party_games.py"))
for node in tree.body:
    if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "MODES" for t in node.targets):
        modes = {k.value: v for k, v in zip(node.value.keys, node.value.values)}
names = []
for v in modes.values():
    for k, val in zip(v.keys, v.values):
        if getattr(k, "value", "") == "name":
            names.append(val.value)
check("party_games has the five games", len(names), 5)
party = re.search(r'Games and Party mode",\s*b: \(\) => `([^`]*)`', cards)
party = party.group(1).lower() if party else ""
for n in names:
    words = n.lower().split()
    # (a "Clozle or Match race" names both races)
    check(f"coach's Party card names {n}", all(w in party for w in words), True)

# every example request in quotes is one the assistant understands with no AI
intent = load("intent")
asks = sorted(set(re.findall(r"“([^”]+)”", js + cj)))
check("there are example requests to check", len(asks) >= 4, True)
DECKS = [(1, "Default"), (10, "AnKing Step Deck"), (20, "Pharmacology"), (30, "Step 1"), (32, "Step 1::Renal"), (40, "Lecture Cards")]
TAGS = ["#AK_Step1_v12::^Systems::Renal::Physiology", "#AK_Step1_v12::#UWorld::Step::957", "#AK_Step1_v12::#UWorld::Step::1043", "leech"]
world = {"decks": [{"id": i, "name": n, "filtered": False} for i, n in DECKS], "tags": TAGS, "state": "deckBrowser", "deck": "Default",
         "card": None, "selected": 0, "where": "main", "focus": False, "today": "2026-11-25", "last": {}, "goal": 150, "name": "Pip",
         "cram": {"supported": True, "active": False}, "themes": ["pines", "system"]}
for a in asks:
    plan = intent.parse(a, dict(world))
    check(f"understood without AI: {a!r}", (plan.get("kind"), plan.get("needs_ai", False)) in (("do", False), ("ask", False)), True)

# ---------------------------------------------------------------- 6. house rules
for rel in ("onboard.py", "coach.py", "web/onboard.js", "web/onboard.css", "web/coach.js", "web/coach.css", "tests/test_onboard_flow.py"):
    src = read(rel)
    check(f"{rel}: no em or en dash", bool(re.search("[" + chr(0x2013) + chr(0x2014) + "]", src)), False)
for rel in ("onboard.py", "coach.py"):
    try:
        ast.parse(read(rel), feature_version=(3, 9))
        ok = True
    except SyntaxError:
        ok = False
    check(f"{rel}: Python 3.9 syntax", ok, True)

print(f"{count - fails}/{count} passed" + (f", {fails} FAILED" if fails else ""))
sys.exit(1 if fails else 0)
