"""The Remote button's chooser (remote_chooser.py), the Physical remote window and their wiring, without Anki:
python3 -I tests/test_remote_chooser.py

- The rows: titles, subtitles, statuses ("On, 3 buttons", "Off", "Paused"...), the More menu's labels.
- The spring: critically damped (no overshoot), settles, and can be reversed mid-way.
- The top bar's messages: lumen:bar:remote:{box} opens the chooser with the button's box, only from the bar.
- The More menu offers Phone remote and Physical remote as items of their own.
- Customize > Remote's Open… rows ("lumen:remote:open:phone|physical") open the right window and aren't taken
  for the settings page.
- The Physical remote window: registered with the theme, Tools > Lumen, Cmd+K, the build, its page and styles.
- House rules: no em or en dashes, Python 3.9.
"""
import importlib.util
import json
import os
import subprocess
import shutil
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
    def __call__(self, *a):
        for f in list(self):
            f(*a)


class Web:
    def __init__(self):
        self.evals = []

    def eval(self, js):
        self.evals.append(js)


class MW:
    col = object()
    state = "deckBrowser"

    def __init__(self):
        self.toolbar = types.SimpleNamespace(web=Web())
        self.web = Web()


mw = MW()
gui_hooks = types.SimpleNamespace(**{n: Hooks() for n in (
    "webview_did_receive_js_message", "webview_will_set_content", "top_toolbar_will_set_left_tray_content",
    "reviewer_did_show_question", "reviewer_did_show_answer", "state_did_change")})
aqt = types.ModuleType("aqt")
aqt.mw, aqt.gui_hooks = mw, gui_hooks
sys.modules["aqt"] = aqt
sys.modules["aqt.qt"] = types.SimpleNamespace(QActionGroup=object, QPoint=object, QMenu=object)
pkg = types.ModuleType("lumen")
pkg.__path__ = []
sys.modules["lumen"] = pkg
CONF = {"restyle_ui": True}
sys.modules["lumen.util"] = types.SimpleNamespace(conf=lambda: CONF, conf_get=lambda k, d=None: CONF.get(k, d),
                                                  set_conf=lambda **k: CONF.update(k), script_json=json.dumps,
                                                  WEB="/_addons/lumen/web")


def load(name):
    spec = importlib.util.spec_from_file_location("lumen." + name, os.path.join(ROOT, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["lumen." + name] = mod
    spec.loader.exec_module(mod)
    return mod


rc = load("remote_chooser")
load("remote_actions")
rk = load("remote_keys")


def B(kind, code):
    return {"input": {"kind": kind, "code": code, "label": code}, "action": "good"}


# ================================================================ the rows
ps = rc.physical_status
check("off", ps({}), {"text": "Off", "on": False})
check("off (None)", ps(None), {"text": "Off", "on": False})
check("on, 3 buttons", ps({"enabled": True, "bindings": [B("key", "PgDown"), B("key", "PgUp"), B("key", "B")]}),
      {"text": "On, 3 buttons", "on": True})
check("on, 1 button", ps({"enabled": True, "bindings": [B("key", "PgDown")]})["text"], "On, 1 button")
check("on, no buttons", ps({"enabled": True, "bindings": []})["text"], "On, no buttons yet")
check("controller buttons aren't buttons", ps({"enabled": True, "gamepad": True, "bindings": [B("pad", "0"), B("pad", "1")]})["text"],
      "On, controller")
check("buttons and a controller", ps({"enabled": True, "gamepad": True, "bindings": [B("key", "PgDown"), B("pad", "0")]})["text"],
      "On, 1 button, controller")
check("Contanki has the controller", ps({"enabled": True, "gamepad": True, "bindings": []}, contanki=True)["text"], "On, no buttons yet")
check("wheel only", ps({"enabled": False, "wheel": True}), {"text": "Mouse wheel on", "on": True})
check("paused", ps({"enabled": True, "bindings": [B("key", "PgDown")]}, paused=True), {"text": "Paused", "on": False})
check("paused but off is Off", ps({}, paused=True)["text"], "Off")
check("validated config works", ps(rk.validate({"enabled": True, "preset": "clicker",
                                                "bindings": [{"input": {"kind": "key", "code": "PgDown"}, "action": "good"}]}))["text"],
      "On, 1 button")

check("phone off", rc.phone_status(False), {"text": "Off", "on": False})
check("phone on", rc.phone_status(True), {"text": "On", "on": True})
check("phone missing", rc.phone_status(False, available=False), {"text": "Not in this copy", "on": False})

rows = rc.items({"enabled": True, "bindings": [B("key", "PgDown"), B("key", "PgUp"), B("key", "B")]}, phone_on=True)
check("two rows, phone first", [r["id"] for r in rows], ["phone", "physical"])
check("titles", [r["title"] for r in rows], ["Phone remote", "Physical remote"])
check("subtitles", [r["sub"] for r in rows], ["Review from your phone", "A game controller, clicker or Bluetooth remote"])
check("statuses", [(r["status"], r["on"]) for r in rows], [("On", True), ("On, 3 buttons", True)])
check("screen reader words", (rows[0]["say"], rows[1]["say"]), ("Phone remote. Review from your phone. On.",
                                                       "Physical remote. A game controller, clicker or Bluetooth remote. On, 3 buttons."))
off = rc.items({}, phone_on=False)
check("both off", [(r["status"], r["on"]) for r in off], [("Off", False), ("Off", False)])
check("menu label phone", rc.menu_label(rows[0]), "Phone remote…\tOn")
check("menu label physical", rc.menu_label(rows[1]), "Physical remote…\tOn, 3 buttons")
check("menu label off", rc.menu_label(off[1]), "Physical remote…\tOff")

# ================================================================ the spring
s = rc.Spring(0.0)
peak, frames, done = 0.0, 0, False
while not done and frames < 400:
    done = s.step(1.0, 1 / 60)
    peak = max(peak, s.x)
    frames += 1
check("spring settles", (done, s.x), (True, 1.0))
check("critically damped: no overshoot", peak <= 1.0005, True)
check("settles in well under a second", frames < 50, True)
s = rc.Spring(0.0)
for _ in range(6):
    s.step(1.0, 1 / 60)
mid, v = s.x, s.v
s.step(0.0, 1 / 60)
check("reversed mid-way: carries on from where it is", 0 < mid < 1 and v > 0 and abs(s.x - mid) < 0.1, True)
s = rc.Spring(1.0)
for _ in range(400):
    if s.step(0.0, 1 / 60):
        break
check("closes to 0", s.x, 0.0)
check("a long frame is capped", rc.Spring(0.0).step(1.0, 5.0), False)

# ================================================================ the top bar's messages
opened, chosen = [], []
rc.open_at = lambda web, d: opened.append((web, d))
rc.choose = lambda kind: chosen.append(kind)


class TopToolbar:
    pass


class Reviewer:
    pass


tb = load("topbar")
box = {"l": 10, "t": 4, "r": 96, "b": 32, "kb": True, "rm": False}
check("bar: handled", tb.on_js((False, None), "lumen:bar:remote:" + json.dumps(box), TopToolbar()), (True, None))
check("bar: the chooser opens with the button's box", opened, [(mw.toolbar.web, box)])
opened.clear()
tb.on_js((False, None), "lumen:bar:remote", TopToolbar())
check("bar: an older page's plain message still opens it", opened, [(mw.toolbar.web, {})])
opened.clear()
tb.on_js((False, None), "lumen:bar:remote:{not json", TopToolbar())
check("bar: a bad box opens it anyway", opened, [(mw.toolbar.web, {})])
opened.clear()
check("bar: a card can't open it", (tb.on_js((False, None), "lumen:bar:remote:{}", Reviewer()), opened), ((True, None), []))
mw.col = None
tb.on_js((False, None), "lumen:bar:remote:{}", TopToolbar())
check("bar: not without a collection", opened, [])
mw.col = object()
check("bar: others pass", tb.on_js((False, None), "lumen:other", TopToolbar()), (False, None))

html = tb.remote_html()
check("button: a menu button", ('role="button"' in html, 'aria-haspopup="menu"' in html, 'aria-expanded="false"' in html), (True, True, True))
check("button: says Remote", ('aria-label="Remote"' in html, "<span>Remote</span>" in html), (True, True))
check("button: sends its box", "lumen:bar:remote:" in html and "getBoundingClientRect" in html, True)
check("button: keyboard (detail 0) and reduced motion", ("event.detail===0" in html, "prefers-reduced-motion" in html), (True, True))
check("button: Space and Down open it", "ArrowDown" in html and "event.key===&#x27; &#x27;" in html, True)
check("button: tooltip names both", "phone or a physical remote" in tb.remote_state(False)["tip"], True)
check("button: on says so", (tb.remote_state(True)["on"], "phone remote on" in tb.remote_state(True)["label"]), (True, True))
tb.phone_live(True)
check("phone_live: the dot follows", '"on": true' in mw.toolbar.web.evals[-1], True)

# the More menu: two items, each choosing its window
src = read("topbar.py")
check("more: remote items become two choices", 'if it.get("remote"):' in src and "remote_chooser.menu_label(row)" in src
      and "remote_chooser.choose(k)" in src, True)
js = read("web/topbar.js")
check("more: the page sends both", '{ remote: "phone", label: "Phone remote" }, { remote: "physical", label: "Physical remote" }' in js, True)

# ================================================================ Customize > Remote's rows
ri_src = read("remote_input.py")
check("open rows: routed", 'if verb == "open" and arg in ("phone", "physical"):' in ri_src and "remote_chooser.choose(arg)" in ri_src, True)
check("open rows aren't the settings page", 'if web is not None and verb != "open":' in ri_src, True)
check("settings changes reach the chooser and Profile", "remote_chooser.changed()" in ri_src, True)
check("guard: only the settings pages", '_SETTINGS_PAGES = {"PhysicalRemoteWindow": "all", "ProfileWindow": "open"}' in ri_src
      and 'if page == "all" or (page == "open" and rest.partition(":")[0] == "open"):' in ri_src, True)
_g = {}
exec(ri_src[ri_src.index("_SETTINGS_PAGES = {"):ri_src.index("def _on_js(")], _g)


class PhysicalRemoteWindow:
    pass


class ProfileWindow:
    pass


class Previewer:
    pass


check("guard: who may send what", [_g["settings_page"](c) for c in (PhysicalRemoteWindow(), ProfileWindow(), Previewer(), None)],
      ["all", "open", "", ""])
check("window closing stops listening", "def setup_closed(web)" in ri_src and "stop_listening()" in ri_src, True)
pj = read("web/profile.js")
check("profile: rows, not the settings", ('id="rm-links"' in pj, 'lumenCmd("lumen:remote:open:" + b.dataset.rm)' in pj,
                                          "lumenRemoteSetup" in pj), (True, True, False))
check("profile: live updates keep the focused Open… button", ('have[i].dataset.id === r.id' in pj, 'data-id="${esc(r.id)}"' in pj), (True, True))
pp = read("profile.py")
check("profile: no settings scripts", ("remote_setup.js" in pp, "remote_setup.css" in pp, "remote_chooser.state()" in pp), (False, False, True))

# ================================================================ the Physical remote window
rw = read("remote_window.py")
check("window: its title", 'self.setWindowTitle("Physical remote")' in rw, True)
check("window: the settings UI", all(f in rw for f in ("remote_setup.js", "remote_setup.css", "remotewin.js", "remotewin.css", "profile.css")), True)
check("window: its own bridge, theme head", "set_bridge_command(self.on_bridge, self)" in rw and 'head_snippet("lumen-page lumen-panel lumen-remotewin")' in rw, True)
check("window: one at a time", "def open_window(parent=None, setup: bool = False)" in rw and "_win.raise_()" in rw, True)

# ================================================================ Set up: the main buttons, one at a time
rsj = read("web/remote_setup.js")
check("setup: a Set up… button on the Remote buttons row", ('id="rm-setup"' in rsj, ">Set up…</button>" in rsj, '$("#rm-setup").onclick = (e) => openGuide(e.currentTarget);' in rsj), (True, True, True))
check("setup: the steps, in order", [a for a in ("next", "again", "hard", "easy", "undo") if f'["{a}", ' in rsj.split("const GUIDE = [")[1].split("];")[0]], ["next", "again", "hard", "easy", "undo"])
check("setup: Skip, Back and Done on every listening step", all(k in rsj for k in ('{ k: "gback", t: "Back" }', '{ k: "gskip", t: "Skip" }', '{ k: "gfinish", t: "Done" }')), True)
check("setup: presses reach the guide, not the Add flow", ('if (st.step === "guide") { if (ins.length && guideListening(st)) guideHeard(ins); return; }' in rsj,
                                                          'if (sheet.st.step === "guide") return guideChosen(inp);' in rsj), (True, True))
check("setup: a used or Anki key asks, a forbidden one says why", ('step(Object.assign(st, { phase: v.verdict === "refuse" ? "refuse" : "ask" }));' in rsj), True)
check("setup: the first button turns Remote buttons on", "if (!d.enabled) { st.turnedOn = true; set({ enabled: true }); }" in rsj, True)
check("setup: the beat's timer stops when the sheet closes", "clearTimeout(gTimer);\n    stopListening();" in rsj, True)
check("setup: other pages can start it", "guide() { openGuide(); }" in rsj and "if (wantGuide) { wantGuide = false; openGuide($(\"#rm-setup\")); }" in rsj, True)
check("window: two rows, a controller switch and a remote's Set up", ('id="rm-padsw"' in rsj, ">Game controller<" in rsj, ">Bluetooth remote<" in rsj), (True, True, True))
check("window: no kind tiles, one-button note or second Phone row", [x for x in ("rm-kinds", "choosePreset", "rm-one", "rm-phone", "What do you have") if x in rsj], [])
check("window: a controller switch also turns remotes on", 'set(e.target.checked ? { enabled: true, gamepad: true } : { gamepad: false })' in rsj, True)
check("setup: Space as Next offers Anki's Spacebar preference when it's off", ('d.spaceRates === false) return step(Object.assign(st, { phase: "space" }));' in rsj, 'cmd("lumen:remote:spacerates:1"' in rsj), (True, True))
rij = read("remote_input.py")
check("controller: turning it on brings the usual buttons", 'rk.preset_bindings("gamepad", _platform())[:room]' in rij, True)
check("setup: Spacebar preference verb", 'mw.pm.set_spacebar_rates_card(arg == "1")' in rij, True)
asj = read("assistant.py")
check("setup: Cmd+K's Set up remote buttons", ('"id": "remote_setup", "t": "Set up remote buttons"' in asj, "remote_window.open_window(setup=True)" in asj), (True, True))
check("window: no lumenRemoteOk (remotes wait while it's in front)", 'setProperty("lumenRemoteOk"' in rw, False)
th = read("theme.py")
check("theme: registered", "remote_window.webviews()" in th and "remote_window," in th, True)
init = read("__init__.py")
check("tools menu: after Party mode and Phone remote", init.index('QAction("Party mode…"') < init.index('QAction("Phone remote…"') < init.index('QAction("Physical remote…"'), True)
asst = read("assistant.py")
check("cmd+k: Physical remote", '"t": "Physical remote"' in asst and "remote_window.open_window()" in asst, True)
pl = read("presslight.py")
check("presslight: the window may change it", '_SETTINGS_PAGES = ("PhysicalRemoteWindow", "ProfileWindow")' in pl
      and "class PhysicalRemoteWindow" in rw, True)
bld = read("tools/build.py")
check("build: ships the new files", all(f in bld for f in ('"remote_chooser.py"', '"remote_window.py"', '"web/remotewin.js"', '"web/remotewin.css"')), True)
wj = read("web/remotewin.js")
check("page: mounts the settings", 'lumenRemoteSetup.mount(document.getElementById("rm"), null' in wj, True)

# the window module against a fake Qt: registration and closing
calls = []


class FakeWeb:
    def __init__(self, *a, **k):
        calls.append("web")

    def set_bridge_command(self, fn, ctx):
        self.bridge = (fn, ctx)

    def stdHtml(self, body, css=None, js=None, head="", context=None):
        self.page = (css, js, head)

    def setFocus(self):
        pass

    def eval(self, js):
        calls.append(("eval", js))

    def cleanup(self):
        calls.append("cleanup")


class QDialog:
    def __init__(self, parent=None):
        self._shown = False

    def setWindowTitle(self, t):
        self.title = t

    def setWindowFlag(self, *a):
        pass

    def setMinimumSize(self, *a):
        self.min_size = a

    def resize(self, *a):
        self.size = a

    def parentWidget(self):
        return None

    def screen(self):
        return SCREEN[0]

    def show(self):
        self._shown = True

    def raise_(self):
        pass

    def activateWindow(self):
        pass

    def isMinimized(self):
        return False

    def reject(self):
        self.done(0)

    def done(self, r):
        calls.append(("done", r))

    def deleteLater(self):
        pass


class Layout:
    def __init__(self, *a):
        pass

    def setContentsMargins(self, *a):
        pass

    def addWidget(self, w):
        pass


class Screen:
    def __init__(self, w, h):
        self.geo = types.SimpleNamespace(width=lambda: w, height=lambda: h)

    def availableGeometry(self):
        return self.geo


SCREEN = [Screen(1920, 1040)]
Qt = types.SimpleNamespace(WindowType=types.SimpleNamespace(WindowContextHelpButtonHint=1, WindowFullscreenButtonHint=2))
sys.modules["aqt.qt"] = types.SimpleNamespace(QDialog=QDialog, Qt=Qt, QVBoxLayout=Layout)
sys.modules["aqt.webview"] = types.SimpleNamespace(AnkiWebView=FakeWeb)
sys.modules["lumen.theme"] = types.SimpleNamespace(head_snippet=lambda c: f"<head {c}>", paint_view=lambda w: None)
closed = []
sys.modules["lumen.remote_input"] = types.SimpleNamespace(setup_closed=lambda web: closed.append(web))
win_mod = load("remote_window")
check("window: no views before it opens", win_mod.webviews(), [])
win_mod.open_window()
w = win_mod._win
check("window: opened", (w is not None, w._shown, w.title), (True, True, "Physical remote"))
check("window: its view is registered", win_mod.webviews(), [w.web])
check("window: the page", (w.web.page[1][-1], "lumen-remotewin" in w.web.page[2]), ("/_addons/lumen/web/remotewin.js", True))
win_mod.open_window()
check("window: one at a time", win_mod._win is w and calls.count("web") == 1, True)
GO = "window.lumenRemoteSetup&&lumenRemoteSetup.guide();"
check("window: no Set up unless asked", ("eval", GO) in calls, False)
win_mod.open_window(setup=True)
check("window: Set up on the open window", (win_mod._win is w, calls.count("web"), calls.count(("eval", GO))), (True, 1, 1))
check("window: other messages pass", w.on_bridge("lumen:remote:view"), None)
w.on_bridge("lumen:remotewin:close")
check("window: closed", (win_mod._win, win_mod.webviews(), closed, "cleanup" in calls), (None, [], [w.web], True))
check("window: its size on a big screen", (w.size, w.min_size), ((540, 680), (420, 420)))
SCREEN[0] = Screen(1229, 614)   # a 768 px-high laptop at 125 %
win_mod.open_window()
w2 = win_mod._win
check("window: fits a short screen", (w2.size, w2.min_size), ((540, 554), (420, 420)))
SCREEN[0] = Screen(800, 400)
w2.on_bridge("lumen:remotewin:close")
win_mod.open_window()
w3 = win_mod._win
check("window: never taller than the screen", (w3.size[1] <= 400 - 60, w3.min_size[1] <= w3.size[1]), (True, True))
SCREEN[0] = None
w3.on_bridge("lumen:remotewin:close")
win_mod.open_window()
check("window: no screen known", win_mod._win.size, (540, 680))
win_mod._win.on_bridge("lumen:remotewin:close")
win_mod.open_window(setup=True)
check("window: a new window starts Set up too", (win_mod._win is not None, calls.count(("eval", GO))), (True, 2))
win_mod._win.on_bridge("lumen:remotewin:close")

# ================================================================ house rules
NEW = ["remote_chooser.py", "remote_window.py", "web/remotewin.js", "web/remotewin.css", "topbar.py", "web/topbar.js",
       "profile.py", "web/profile.js", "web/profile.css", "frost.py", "presslight.py", "theme.py", "assistant.py",
       "web/lumen.css", "remote_input.py", "web/remote_setup.js", "web/remote_setup.css", "tests/test_remote_chooser.py"]
for f in NEW:
    src = read(f)
    check(f"no em or en dash in {f}", (chr(0x2014) in src, chr(0x2013) in src), (False, False))
for f in ("remote_chooser.py", "remote_window.py"):
    src = read(f)
    check(f"{f}: future annotations", "from __future__ import annotations" in src, True)
    check(f"{f}: no match statement", any(line.lstrip().startswith("match ") for line in src.splitlines()), False)
src = read("remote_chooser.py")
check("remote_chooser: no top-level Anki or Qt import", any(line.startswith(("import aqt", "from aqt", "from PyQt", "import PyQt"))
                                                           for line in src.splitlines()), False)
node = shutil.which("node")
if node:
    for f in ("web/remotewin.js", "web/topbar.js", "web/profile.js", "web/remote_setup.js"):
        r = subprocess.run([node, "--check", os.path.join(ROOT, f)], capture_output=True, text=True)
        check(f"js syntax {f}", r.returncode, 0)

print(f"{count - fails}/{count} checks passed" + (f", {fails} FAIL" if fails else ""))
sys.exit(1 if fails else 0)
