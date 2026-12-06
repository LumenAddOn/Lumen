"""Settings and the Tools menu (__init__.py, util.py, profile.py, web/profile.js, web/profile.css), without Anki:
python3 -I tests/test_settings.py

- Tools > Lumen: the groups and their order, the three renamed items, and every check read again as the menu (or
  Theme) opens, after a change made elsewhere, without saying anything back.
- On a Qt5 build of Anki nothing of Lumen loads: a note says to get the standard download, with no error box.
- Shortcuts read as they do on the computer: Ctrl+Shift+L on Windows and Linux, ⇧⌘L on a Mac (sys.platform faked).
- Theme names: one list in util.py, the same in the menu and Cmd+K ("(light/dark)" only in the menu).
- Profile: the window's title follows its tab; Focus is in the payload, its switch and Turn off reach focus.py.
- The page and its styles: Focus in Your study assistant, the notes under what it quiets, the section order, keyboard
  focus on every control, Increase Contrast and forced colours.
- House rules: no em or en dashes, Python 3.9.
"""
import ast
import importlib.util
import json
import os
import re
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


# ---------------------------------------------------------------- just enough of Anki and Qt
class Hooks(list):
    def __call__(self, *a):
        for f in list(self):
            f(*a)


class Signal:
    def __init__(self):
        self.slots = []

    def connect(self, fn):
        self.slots.append(fn)

    def emit(self, *a):   # (like PyQt, a slot that takes fewer arguments gets fewer)
        import inspect

        for f in list(self.slots):
            try:
                n = len(inspect.signature(f).parameters)
            except (TypeError, ValueError):
                n = len(a)
            f(*a[:n])


class QAction:
    def __init__(self, text="", parent=None, checkable=False):
        self.text, self.checkable, self.checked, self.visible = text, checkable, False, True
        self.triggered, self.toggled = Signal(), Signal()
        self.blocked, self.shortcut, self.enabled = False, "", True

    def setChecked(self, on):
        changed = bool(on) != self.checked
        self.checked = bool(on)
        if changed and not self.blocked:
            self.toggled.emit(self.checked)

    def blockSignals(self, on):
        self.blocked = bool(on)

    def setText(self, t):
        self.text = t

    def setVisible(self, on):
        self.visible = bool(on)

    def setShortcut(self, s):
        self.shortcut = s

    def setShortcutVisibleInContextMenu(self, on):
        pass

    def setToolTip(self, t):
        pass

    def setEnabled(self, on):
        self.enabled = bool(on)

    def trigger(self):
        if self.checkable:
            self.setChecked(not self.checked)
        self.triggered.emit(self.checked)


class QMenu:
    def __init__(self, title="", parent=None):
        self.title, self.items, self.aboutToShow = title, [], Signal()

    def addAction(self, a):
        self.items.append(a)
        return a

    def addSeparator(self):
        self.items.append("-")

    def addMenu(self, m):
        sub = m if isinstance(m, QMenu) else QMenu(m)
        self.items.append(sub)
        return sub


class QActionGroup:
    def __init__(self, *_a):
        pass

    def addAction(self, a):
        return a


class AbortAddonImport(Exception):
    pass


class AddonManager:
    def __init__(self):
        self.config = {}
        self.writes = 0

    def addonFromModule(self, module):
        return module.split(".")[0]

    def getConfig(self, module):
        return json.loads(json.dumps(self.config))

    def writeConfig(self, module, c):
        self.writes += 1
        self.config = json.loads(json.dumps(c))

    def addonMeta(self, addon):
        return {"config": self.config}

    def setWebExports(self, *a):
        pass

    def setConfigUpdatedAction(self, *a):
        pass


TOOLS = QMenu("Tools")
mw = types.SimpleNamespace(addonManager=AddonManager(), form=types.SimpleNamespace(menuTools=TOOLS), state="deckBrowser",
                           col=None, pm=types.SimpleNamespace(base="/nonexistent", profile={}),
                           toolbar=types.SimpleNamespace(draw=lambda: None), reset=lambda: None)
gui_hooks = types.SimpleNamespace(**{n: Hooks() for n in (
    "main_window_did_init", "profile_will_close", "profile_did_open", "addons_dialog_will_delete_addons",
    "top_toolbar_will_set_right_tray_content", "webview_did_receive_js_message")})
WARNINGS, TOASTS = [], []
aqt = types.ModuleType("aqt")
aqt.mw, aqt.gui_hooks = mw, gui_hooks
sys.modules["aqt"] = aqt
QT = types.SimpleNamespace(QAction=QAction, QActionGroup=QActionGroup, QMenu=QMenu, qtmajor=5)
sys.modules["aqt.qt"] = QT
sys.modules["aqt.addons"] = types.SimpleNamespace(AbortAddonImport=AbortAddonImport)
sys.modules["aqt.utils"] = types.SimpleNamespace(showWarning=lambda text, **k: WARNINGS.append((text, k)),
                                                 tooltip=lambda text, **k: TOASTS.append(text))
sys.modules["anki"] = types.ModuleType("anki")
sys.modules["anki.utils"] = types.SimpleNamespace(strip_html=lambda s: s)


def load_package(prepare=lambda: None):
    """Run __init__.py as the package "lumen" (as Anki imports it), from a clean slate."""
    for k in [k for k in sys.modules if k == "lumen" or k.startswith("lumen.")]:
        del sys.modules[k]
    prepare()
    spec = importlib.util.spec_from_file_location("lumen", os.path.join(ROOT, "__init__.py"), submodule_search_locations=[])
    mod = importlib.util.module_from_spec(spec)
    sys.modules["lumen"] = mod
    spec.loader.exec_module(mod)
    return mod


# ================================================================ Qt5: a note, nothing else
try:
    load_package()
    raised = None
except AbortAddonImport as e:
    raised = e
check("Qt5: loading stops quietly (Anki's AbortAddonImport, no error box)", isinstance(raised, AbortAddonImport), True)
check("Qt5: nothing else of Lumen was imported", sorted(k for k in sys.modules if k.startswith("lumen.")), [])
check("Qt5: the note waits for the main window", len(gui_hooks.main_window_did_init), 1)
gui_hooks.main_window_did_init()
check("Qt5: the note says what to get", WARNINGS[-1][0],
      "Lumen needs Anki's standard download (Qt6). Download Anki from apps.ankiweb.net and Lumen will start.")
check("Qt5: titled Lumen", WARNINGS[-1][1].get("title"), "Lumen")
gui_hooks.main_window_did_init.clear()

# ================================================================ Qt6: the real util, every other module a stub
QT.qtmajor = 6
CALLS = []
FOCUS = {"on": False}
PIC = {"info": None}


class Web:
    def __init__(self):
        self.evals = []

    def eval(self, js):
        self.evals.append(js)


VIEWS = [Web(), Web(), Web()]


def stub(name, **attrs):
    m = types.SimpleNamespace(setup=lambda: None, **attrs)
    sys.modules["lumen." + name] = m
    return m


def stubs():
    stub("vault", restore_keys=lambda: None, migrate=lambda names: None)
    stub("brain", KEY_NAMES=[])
    for n in ("assistant", "browser_skin", "browser_speed", "dashboard", "intro", "loader", "moments", "pages", "pipwin",
              "pomodoro", "popups", "progress", "study_page", "syncpill", "tag_pane", "updater", "yields", "mcp_server",
              "topbar", "presslight", "phone_server", "party_host", "brainflow"):
        stub(n)
    stub("background", info=lambda: PIC["info"], BUILTIN={"pines": "pines.jpg"}, reload_all=lambda: CALLS.append("bg reload"),
         choose=lambda *a: CALLS.append("bg choose"))
    stub("celebrate", play=lambda picker=False: CALLS.append("games"))
    stub("cram", supported=lambda v: True, anki_version=lambda: 260904, active=lambda col: None)
    stub("home", reload_fully=lambda: CALLS.append("home reload"))
    stub("onboard", start=lambda: CALLS.append("welcome tour"))
    stub("coach", start=lambda: CALLS.append("show me around"))
    stub("profile", show=lambda tab="profile", section=None: CALLS.append(("profile", tab, section)),
         picture=lambda: "", get=lambda: {})
    stub("sidebar", shortcut=lambda: CALLS.append("explain"), toggle=lambda: None)
    stub("takebreak", open_auto=lambda: CALLS.append("schedule"))
    def set_look(key, source=""):   # (theme.set_look: what choosing a look saves, and that it was asked)
        CALLS.append(("look", key, source))
        sys.modules["lumen.util"].set_conf(**sys.modules["lumen.util"].look_settings(key))

    stub("theme", all_webviews=lambda: VIEWS, set_look=set_look)

    def focus_menu(menu):
        a = QAction("Focus mode", mw, checkable=True)
        menu.addAction(a)

    stub("focus", add_menu=focus_menu, on=lambda: FOCUS["on"],
         set_on=lambda v, src="", toast=True: (FOCUS.update(on=bool(v)), CALLS.append(("focus", bool(v), src, toast))))
    stub("remote_input", add_menu=lambda menu: menu.addAction(QAction("Pause remotes", mw, checkable=True)))


mw.addonManager.config = {"theme": "pines", "mascot_enabled": True, "celebrate_on_finish": True, "anki_deck_list": False,
                          "restyle_ui": True, "restyle_browser": True}
lumen = load_package(stubs)
util = sys.modules["lumen.util"]
check("Qt6: Lumen sets itself up and builds its menu when the window is ready", gui_hooks.main_window_did_init == [lumen.on_main_window_init], True)
check("Qt6: no note", WARNINGS[1:], [])

# ---------------------------------------------------------------- Tools > Lumen
lumen.build_menu()
menu = TOOLS.items[-1]


def label(x):
    return "-" if x == "-" else (x.title + " >") if isinstance(x, QMenu) else x.text


check("Tools > Lumen: groups and order", [label(x) for x in menu.items], [
    "Profile && Insights", "-",
    "Explain", "Schedule…", "Start cramming", "End cram", "Play a study game", "Party mode…", "Phone remote…",
    "Physical remote…", "Pause remotes", "-",
    "Focus mode", "Theme >", "Look >", "-",
    "Welcome tour", "Show me around", "-",
    "Connect AI apps…", "Games after you finish a deck", "Show your assistant on every screen", "Use Anki's original deck list",
    "Restyle the Browse window"])
item = {label(x): x for x in menu.items if x != "-"}
check("Explain keeps its key", item["Explain"].shortcut, "Ctrl+Shift+L")
item["Explain"].trigger()
item["Welcome tour"].trigger()
item["Connect AI apps…"].trigger()
check("items do what they say", CALLS[-3:], ["explain", "welcome tour", ("profile", "profile", "connect")])
tm = item["Theme >"]
themes = {a.text: a for a in tm.items}
check("Theme: the names (Follow Anki says light/dark; Your picture asks for one)", list(themes),
      ["Misty pines", "Follow Anki (light/dark)", "Glass", "Midnight", "Sakura", "Forest", "Fjord", "Ember", "Your picture…"])
check("Theme: the current one is checked", [a.text for a in tm.items if a.checked], ["Misty pines"])
lm = item["Look >"]
check("Look: the three, by name", [a.text for a in lm.items],
      ["Lumen's look", "Anki's own look, with Lumen's tools", "Anki's own look only"])
check("Look: Lumen's look is checked", [a.text for a in lm.items if a.checked], ["Lumen's look"])
check("Look: Lumen's own switches can be used in Lumen's look",
      (item["Use Anki's original deck list"].enabled, item["Restyle the Browse window"].enabled), (True, True))

# changed elsewhere (Profile, Cmd+K, a game's "Don't show", the config editor): the menu reads it again as it opens
writes = mw.addonManager.writes
mw.addonManager.config.update(theme="midnight", mascot_enabled=False, celebrate_on_finish=False, anki_deck_list=True,
                              restyle_ui=False, restyle_browser=False)
util.invalidate_conf()
PIC["info"] = {"file": "me.jpg"}
VIEWS[0].evals.clear()
menu.aboutToShow.emit()
checks = {k: item[k].checked for k in ("Games after you finish a deck", "Show your assistant on every screen",
                                       "Use Anki's original deck list", "Restyle the Browse window")}
check("menu opens: every switch matches the settings", checks, {
    "Games after you finish a deck": False, "Show your assistant on every screen": False, "Use Anki's original deck list": True,
    "Restyle the Browse window": False})
check("menu opens: the look matches (the restyle off, from before there was a choice: Anki's own look only)",
      [a.text for a in lm.items if a.checked], ["Anki's own look only"])
check("menu opens: Lumen's own deck list and Browse switches are greyed out with Anki's own look",
      (item["Use Anki's original deck list"].enabled, item["Restyle the Browse window"].enabled), (False, False))
check("menu opens: the theme matches", [a.text for a in tm.items if a.checked], ["Midnight"])
check("menu opens: Your picture, once you have one, needs no …", tm.items[-1].text, "Your picture")
check("menu opens: nothing is saved or reloaded by reading", (mw.addonManager.writes, VIEWS[0].evals, "home reload" in CALLS),
      (writes, [], False))
check("the signals work again after", [item[k].blocked for k in checks], [False] * 4)
# the tours need Lumen's look (they show you around its home screen): outside it, a note says so
n0 = len(CALLS)
item["Welcome tour"].trigger()
item["Show me around"].trigger()
check("tours outside Lumen's look: no tour", [c for c in CALLS[n0:] if c in ("welcome tour", "show me around")], [])
check("tours outside Lumen's look: a note says why", TOASTS[-1:], ["The tours show you around Lumen's home screen: Tools → Lumen → Look → Lumen's look first."])
# choosing a look saves both settings and asks for every screen in it
lm.items[1].trigger()
check("Look: Anki's own look, with Lumen's tools saves restyle_ui off and lumen_tools on",
      (CALLS[-1], util.conf()["restyle_ui"], util.conf()["lumen_tools"]), (("look", "tools", "menu"), False, True))
lm.aboutToShow.emit()
check("Look opens: the check follows", [a.text for a in lm.items if a.checked], ["Anki's own look, with Lumen's tools"])
lm.items[0].trigger()
check("Look: Lumen's look turns the restyle back on", (CALLS[-1], util.conf()["restyle_ui"]), (("look", "lumen", "menu"), True))
menu.aboutToShow.emit()
check("Lumen's look again: its switches can be used", (item["Use Anki's original deck list"].enabled,
                                                       item["Restyle the Browse window"].enabled), (True, True))
check("util.look: the three settings", [util.look(c) for c in ({"restyle_ui": True, "lumen_tools": True}, {"restyle_ui": False, "lumen_tools": True},
                                                                  {"restyle_ui": False}, {})], ["lumen", "tools", "anki", "lumen"])
mw.addonManager.config.update(restyle_ui=False, lumen_tools=False)
util.invalidate_conf()
# the theme submenu alone (a cancelled file chooser left Your picture checked)
mw.addonManager.config.update(theme="glass")
util.invalidate_conf()
tm.items[-1].checked = True
tm.aboutToShow.emit()
check("Theme opens: the check is put back", [a.text for a in tm.items if a.checked], ["Glass"])
# and a click still does its job
item["Show your assistant on every screen"].trigger()
check("a click still saves and shows your assistant everywhere", (util.conf()["mascot_enabled"], all(
    v.evals[-1:] == ["window.lumenMascot && lumenMascot.show(true);"] for v in VIEWS)), (True, True))

# ---------------------------------------------------------------- shortcuts as the computer shows them
real = sys.platform
mw.addonManager.config.update(restyle_ui=True)
util.invalidate_conf()
sys.modules["lumen.pomodoro"].enabled = lambda: False
try:
    sys.platform = "linux"
    lin = [util.key_label(k) for k in ("Ctrl+Shift+L", "Ctrl+K", "Ctrl+V", "Ctrl+Alt+Shift+X")]
    tray_lin = []
    lumen.on_right_tray(tray_lin, None)
    sys.platform = "win32"
    win = util.key_label("Ctrl+Shift+L")
    sys.platform = "darwin"
    mac = [util.key_label(k) for k in ("Ctrl+Shift+L", "Ctrl+K", "Ctrl+V", "Ctrl+Alt+Shift+X", "Meta+Ctrl+F")]
    tray_mac = []
    lumen.on_right_tray(tray_mac, None)
finally:
    sys.platform = real
check("Linux: Qt's names", lin, ["Ctrl+Shift+L", "Ctrl+K", "Ctrl+V", "Ctrl+Alt+Shift+X"])
check("Windows: Qt's names", win, "Ctrl+Shift+L")
check("Mac: symbols, in Apple's order (Control, Option, Shift, Command)", mac, ["⇧⌘L", "⌘K", "⌘V", "⌥⇧⌘X", "⌃⌘F"])
check("top bar: Explain's tooltip names the key (Linux)", "· Ctrl+Shift+L\"" in tray_lin[1], True)
check("top bar: Explain's tooltip names the key (Mac)", ("· ⇧⌘L\"" in tray_mac[1], "Ctrl" in tray_mac[1]), (True, False))
pw = read("pipwin.py")
check("Pip's button: Ask … (⌘K on a Mac), one space", "(f\" ({key_label('Ctrl+K')})\" if getattr(btn, \"_lumen_key\", False) else \"\")" in pw, True)
check("Pip's button: a ring in the accent while the keyboard is on it (it's a Tab stop in Profile, Browse, Add, Stats)",
      'f"QToolButton#lumenPipButton:focus {{ border: 2px solid {accent}; }}"' in pw, True)
check("Pip's button: a name for a screen reader, the same words; both follow a new name or look",
      ('btn.setAccessibleName(f"Ask {name}")' in pw, pw.count("_label(btn)"), "pipwin.refresh_buttons()" in read("profile.py")), (True, 2, True))

# ---------------------------------------------------------------- theme names, one list
check("util: a name for every theme", list(util.THEME_LABELS), util.THEMES)
check("util: the names", (util.THEME_LABELS["system"], util.THEME_LABELS["custom"], util.THEME_LABELS["pines"]),
      ("Follow Anki", "Your picture", "Misty pines"))
check("__init__ takes them from util", ("THEME_LABELS = {" in read("__init__.py"),
                                     any(ln.startswith("from .util import ") and " THEME_LABELS," in ln for ln in read("__init__.py").splitlines())),
      (False, True))
asrc = read("assistant.py")
check("Cmd+K: Theme: <the menu's name>", 'f"Theme: {THEME_LABELS[t]}"' in asrc, True)

# ---------------------------------------------------------------- Profile: the window's title, Focus
WEBV = []


class QDialog:
    def __init__(self, *a):
        self.title = ""

    def setWindowTitle(self, t):
        self.title = t


QT.QDialog, QT.QApplication, QT.QPoint, QT.QVBoxLayout = QDialog, object, object, object
QT.Qt = types.SimpleNamespace(WindowType=types.SimpleNamespace(WindowFullscreenButtonHint=0))
sys.modules["aqt.webview"] = types.SimpleNamespace(AnkiWebView=object)
sys.modules["lumen.theme"].assistant_info = lambda: {"name": "Pip", "avatar": "pip"}
sys.modules["lumen.theme"].head_snippet = lambda *a: ""
sys.modules["lumen.theme"].persona = lambda: "balanced"
spec = importlib.util.spec_from_file_location("lumen.profile", os.path.join(ROOT, "profile.py"))
profile = importlib.util.module_from_spec(spec)
sys.modules["lumen.profile"] = profile
spec.loader.exec_module(profile)


class Tabs:
    def __init__(self):
        self.on = None

    def button(self, i):
        return types.SimpleNamespace(setChecked=lambda v, i=i: setattr(self, "on", i))


w = object.__new__(profile.ProfileWindow)
QDialog.__init__(w)
w.tabs, w.web, w._loaded, w._view = Tabs(), Web(), True, "profile"
w.stack = types.SimpleNamespace(setCurrentWidget=lambda x: None)
w.insights = types.SimpleNamespace(push=lambda: None)
seen = []
for tab in ("customize", "insights", "profile", 1, 2, 0):
    w.show_tab(tab)
    seen.append(w.title)
check("the window's title follows its tab", seen, ["Customize", "Insights", "Profile", "Customize", "Insights", "Profile"])
w.on_bridge("lumen:profile:view:customize")
check("…and the page's own tabs", (w.title, w.tabs.on), ("Customize", 1))
w.on_bridge("lumen:profile:view:profile")
check("…back to Profile", w.title, "Profile")
del CALLS[:]
w.on_bridge("lumen:profile:focus:1")
w.on_bridge("lumen:profile:focus:0")
w.on_bridge("lumen:profile:focus:x")
check("Focus switch and Turn off: through focus.py (the switch shows it: no toast)", CALLS,
      [("focus", True, "profile", False), ("focus", False, "profile", False)])

# the payload: Focus and the keyboard (every other module it reads, stubbed)
stub("ai", DEFAULT_SOURCE_RULES="rules")
sys.modules["lumen.background"].url = lambda bg: "u"
sys.modules["lumen.brainflow"].view = lambda: {}
sys.modules["lumen.brainflow"].warm = lambda: None
sys.modules["lumen.home"].widgets = lambda: {}
sys.modules["lumen.mcp_server"].view = lambda: {}
sys.modules["lumen.moments"].talk_every = lambda: 20
sys.modules["lumen.pomodoro"].settings = lambda: {}
sys.modules["lumen.presslight"].enabled = lambda c: True
sys.modules["lumen.sidebar"].state = lambda: {}
sys.modules["lumen.sidebar"].panel_mode = lambda: "bubble"
sys.modules["lumen.topbar"].dock = lambda: {}
sys.modules["lumen.updater"].view = lambda: {}
stub("remote_chooser", state=lambda: {"items": []})
FOCUS["on"] = True
w.web.evals.clear()
try:
    sys.platform = "darwin"
    w.on_bridge("lumen:profile:ready")
finally:
    sys.platform = real
sent = json.loads(w.web.evals[-1][len("lumenProfile.load("):-2])
check("payload: Focus and a Mac's keys", (sent["focus"], sent["mac"]), (True, True))


# the window opens at 640x520 at least, and can't be dragged smaller (your assistant's button sat on the switches)
class Box:
    def __init__(self, x, y, w, h):
        self.x_, self.y_, self.w_, self.h_ = x, y, w, h

    def width(self): return self.w_
    def height(self): return self.h_
    def left(self): return self.x_
    def top(self): return self.y_
    def right(self): return self.x_ + self.w_ - 1
    def bottom(self): return self.y_ + self.h_ - 1
    def center(self): return types.SimpleNamespace(x=lambda: self.x_ + self.w_ // 2, y=lambda: self.y_ + self.h_ // 2)


def placed(screen_w, screen_h, saved=None):
    scr = types.SimpleNamespace(availableGeometry=lambda: Box(0, 0, screen_w, screen_h))
    got = {}
    pw = object.__new__(profile.ProfileWindow)
    pw.setWindowState = lambda s: None
    pw.resize = lambda w, h: got.update(size=(w, h))
    pw.move = lambda x, y: None
    pw.setMinimumSize = lambda w, h: got.update(minimum=(w, h))
    keep = profile.mw, profile.QApplication, profile.Qt
    profile.mw = types.SimpleNamespace(pm=types.SimpleNamespace(profile={profile._RECT: saved} if saved else {}),
                                       screen=lambda: scr, frameGeometry=lambda: Box(0, 0, screen_w, screen_h))
    profile.QApplication = types.SimpleNamespace(screenAt=lambda p: scr, primaryScreen=lambda: scr)
    profile.Qt = types.SimpleNamespace(WindowState=types.SimpleNamespace(WindowNoState=0))
    try:
        profile.ProfileWindow._place(pw)
    finally:
        profile.mw, profile.QApplication, profile.Qt = keep
    return got


profile.QPoint = lambda x, y: (x, y)
check("Profile: a minimum size, the one it opens at", placed(1920, 1080), {"size": (1080, 820), "minimum": (640, 520)})
check("Profile: left at 480x480, it comes back at the minimum", placed(1920, 1080, [10, 10, 480, 480]),
      {"size": (640, 520), "minimum": (640, 520)})
check("Profile: a small screen keeps it on screen", placed(800, 500)["minimum"], (640, 476))

# ---------------------------------------------------------------- the page and its styles
pj, pc = read("web/profile.js"), read("web/profile.css")
order = re.findall(r'\$\{SEC\("profile", "(\w+)"', pj)
check("Profile: You, Explain, your assistant, its AI, Connect AI apps, Updates",
      ['you' if 'class="me"' in pj.split('${SEC("profile"')[0] else '?'] + order, ["you", "explain", "buddy", "brain", "connect", "updates"])
buddy = pj.split('${SEC("profile", "buddy"')[1].split("${SEC(")[0]
check("Your study assistant: a Focus switch, in your assistant's name", 'SW("focus", d.focus, "Focus", `<span class="bn"></span> stays quiet' in buddy, True)
check("…and over a picture, it says the picture goes soft", '", and the picture behind your decks goes soft"' in buddy, True)
check("Talks while you review: the note while Focus is on", 'FOCUSED(`<span class="bn"></span> stays quiet`, "talk")' in buddy, True)
study = pj.split('${SEC("customize", "study"')[1].split("${SEC(")[0]
check("While you study: the note under Study moments and Games, naming them", (
    'FOCUSED("study moments and games after a deck stay quiet", "games")' in study,
    study.index('SW("games"') < study.index("FOCUSED(")), (True, True))
check("the Focus switch sits above what it quiets (its note opens below it, so it stays under the pointer)",
      buddy.index('SW("focus"') < buddy.index('id="talk"') < buddy.index("FOCUSED("), True)
check("Turn off names what it turns off", 'data-focus-off="${back}" aria-label="Turn off Focus">Turn off</button>' in pj, True)
check("How it looks: double-click your assistant (not a tile) to chat",
      ("To chat, double-click your assistant or press ${K} anywhere." in pj, "Double-click it to chat" in pj), (True, False))
look = pj.split('if (prev && !reduce()) prev.animate(')[1].split(";")[0] if "if (prev && !reduce()) prev.animate(" in pj else ""
check("choosing a look: a small lift, no overshoot, none with Reduce Motion", ("scale(1.08)" in look, "1.2)" in look, "lumenMs" in look),
      (True, False, True))
th = pj.split("const THEMES = [")[1].split("lumenCmd(\"lumen:profile:theme:\"")[0]
check("theme swatches: named (aria-label), the name shown under them, Follow Anki drawn light and dark", (
    'aria-label="${esc(THEME_NAME[k] || k)}"' in th, '["system", "#f5f5f7", "#1c1c1e", "Follow Anki"]' in th,
    'PHOTO = { pines: "Photo by Kyle Glenn on Unsplash" }' in th, "swName(d.theme);" in th, " title=" in th), (True, True, True, True, False))
check("the Appearance summary says Follow Anki, as the menu does", ('system: "Follow Anki"' in pj, "Follows Anki" in pj), (True, False))
check("the note: what Focus does, and Turn off", "Focus is on, so ${what} until you turn it off." in pj and 'data-focus-off="${back}" aria-label="Turn off Focus">Turn off</button>' in pj, True)
check("Turn off and the switch go to focus.py, not the top bar's message", ('lumenCmd("lumen:profile:focus:0")' in pj,
      'lumenCmd("lumen:profile:focus:" + (v ? 1 : 0))' in pj, "lumen:bar:focus" in pj), (True, True, False))
check("follows Focus from anywhere (html.lumen-focus) and opens the notes in place", (
    'document.documentElement.classList.contains("lumen-focus")' in pj, '.forEach((w) => reveal(w, on))' in pj), (True, True))
check("summaries say Focus on", pj.count('"Focus on"'), 2)
check("copy: the number of looks, and the keys for this computer",
      ("Pick one of ${window.LumenAvatars.list.length} looks" in pj, "press ${K} anywhere" in pj, 'K = d.mac ? "⌘K" : "Ctrl+K"' in pj, "eleven" in pj),
      (True, True, True, False))
check("copy: the dock lists Focus; Remote is in the top bar", ("with Remote, Focus, Timer, Explain and your picture" in pj,
      "under the Remote button in the top bar" in pj, "at the top left" in pj), (True, True, False))
check("copy: one description for the physical remote", ("game controller, clicker or Bluetooth remote" in pj,
      "game controller, clicker or Bluetooth remote" in read("web/remotewin.js"),
      'PHYSICAL_SUB = "A game controller, clicker or Bluetooth remote"' in read("remote_chooser.py")), (True, True, True))
check("copy: Explain's lead no longer says you press Enter", "You press Enter" in pj, False)
check("copy: the custom theme is Your picture here too (as in the menu, the swatch and ⌘K)",
      ("<label>Your picture<small>" in pj, "Your own background" in pj), (True, False))
check("profile.py: the payload carries Focus", '"focus": focus.on(),' in read("profile.py"), True)
th = read("theme.py")
check("Lumen's own windows open in one colour in a dark theme: the root's scheme is light until the page has been up "
      "(Chromium's own dark canvas, #121212, flashed), the body keeps the dark one", (
          '+ (_PANEL_OPENING if "lumen-panel" in classes and _page_dark() else "")' in th,
          "html.lumen-panel.lumen-opening{color-scheme:light !important}" in th,
          "html.lumen-panel.lumen-opening body{color-scheme:dark !important}" in th,
          "addEventListener('load',function(){setTimeout(function(){r.classList.remove('lumen-opening')},2000)})" in th), (True,) * 4)
check("profile.py: the window's colour is its page's canvas (no second shade while it opens)",
      ("{{ background: {window_canvas()}; }}" in read("profile.py"), "{{ background: {p['bg']}; }}" in read("profile.py")),
      (True, False))

check("focus ring: switches (unscoped, so Schedule and the Physical remote window get it)",
      ".switch input:focus-visible + span { outline: 2px solid var(--l-accent); outline-offset: 2px; }" in pc, True)
check("focus ring: chips, assistant tiles, steppers",
      "html.lumen:not(.lumen-reviewer) :is(button.chip, .av-tile, .stepper button):focus-visible { outline: 2px solid var(--l-accent); outline-offset: 2px; }" in pc, True)
check("focus ring: swatches, clear of the chosen ring", "button.swatch:focus-visible { outline: 2px solid var(--l-accent); outline-offset: 5px; }" in pc, True)
check("focus ring: the depth slider's thumb", ".depth input[type=range]:focus-visible::-webkit-slider-thumb" in pc, True)
lc = read("web/lumen.css")
check("button rings: one rule, in lumen.css (every page that loads profile.css loads it first)", (
    "html.lumen button:focus-visible:not(:is(.ptabs-seg, .me-pop, .h-menu, .dn-menu, .dn-newm, .dn-sortm) button)" in lc,
    "outline-style: solid !important" in pc,
    all(read(f).count('f"{WEB}/lumen.css", ') and read(f).index('f"{WEB}/lumen.css"') < read(f).index('f"{WEB}/profile.css"')
        for f in ("profile.py", "remote_window.py", "takebreak.py"))), (True, False, True))
tb = read("web/takebreak.css")
check("takebreak.css: its copies of those rules are gone", (".switch input:focus-visible" in tb, ".stepper button:focus-visible" in tb), (False, False))
check("takebreak loads profile.css first", read("takebreak.py").count('f"{WEB}/profile.css", f"{WEB}/takebreak.css"'), 1)
hc = pc.split("@media (prefers-contrast: more) {\n  .switch span")[1].split("}\n}")[0] if "@media (prefers-contrast: more) {\n  .switch span" in pc else ""
check("Increase Contrast: an edge on the switch, the chosen option and chips",
      ("inset 0 0 0 1.5px" in hc, ".seg button.on { box-shadow: inset 0 0 0 1px" in hc, "button.chip { box-shadow: inset 0 0 0 1px" in hc), (True, True, True))
fc = pc.split("@media (forced-colors: active) {")[1].split("}\n}")[0] if "@media (forced-colors: active) {" in pc else ""
check("forced colours: CanvasText edge, Highlight when on, the chosen option outlined", ("border: 1px solid CanvasText" in fc,
      ".switch input:checked + span { background: Highlight; }" in fc, ".seg button.on { outline: 2px solid Highlight !important;" in fc), (True, True, True))

# ---------------------------------------------------------------- what opens over Profile, and Updates' status
ps = read("profile.py")
check("Profile's canvas rule names only its own window (a bare QDialog rule painted the update question over it dark)",
      ('f"ProfileWindow, QWidget#lumenProfileBar {{ background: {window_canvas()}; }}"' in ps, 'f"QDialog' in ps), (True, False))
check("Updates' status reads at 4.5:1 (on a copy installed from a file it's the only instruction)",
      ".row label small#up-status { color: var(--l-text-2); }" in pc, True)
check("Increase Contrast raises every row's note (its rule comes after the one it overrides)",
      pc.index("@media (prefers-contrast: more) { .row label small { color: var(--l-text-2); } }") > pc.index(".row label small { display: block;"), True)
check("each section's region is named by its title alone, not the whole section",
      ('<span class="sec-t" id="sec-${id}-t">' in pj, 'role="region" aria-labelledby="sec-${id}-t"' in pj, 'aria-labelledby="sec-${id}"' in pj), (True, True, False))

# ---------------------------------------------------------------- house rules
MINE = ("__init__.py", "util.py", "profile.py", "web/profile.js", "web/profile.css", "assistant.py", "remote_chooser.py",
        "web/remotewin.js", "pipwin.py", "web/takebreak.css", "tests/test_settings.py")
check("no em or en dashes", [f for f in MINE if re.search("[" + chr(0x2013) + chr(0x2014) + "]", read(f))], [])
for f in MINE:
    if f.endswith(".py"):
        tree = ast.parse(read(f), f, feature_version=(3, 9))
        check(f"{f}: no match statements (Python 3.9)", [n for n in ast.walk(tree) if type(n).__name__ == "Match"], [])

print(f"{count - fails}/{count} passed" + (" FAIL" if fails else ""))
sys.exit(1 if fails else 0)
