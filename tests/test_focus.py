"""Focus (focus.py): your assistant stays quiet and no games pop up at the finish. Without Anki:
python3 -I tests/test_focus.py

- The helper: off by default (config.json too), on and off, saved, and a short note naming your assistant.
- Every way in agrees: the top bar's button, its More menu item, Tools > Lumen > Focus mode and Cmd+K.
- Each path that would speak up unprompted is quiet while it's on and untouched while it's off: the lines every N
  cards, the reactions to answers, runs, streaks, the daily goal and milestones (moments.py), the session note,
  and on the page itself every reaction it starts by itself and the morning yawn (web/mascot.js).
- Finishing a deck opens no celebration or games while it's on (celebrate.py), and does as before while it's off.
- Nothing is saved up: what Focus held back doesn't burst out when it's turned off.
- The top bar's button: right of Remote, its name, aria-pressed, the moon, the More menu, the press spring.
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


# ---------------------------------------------------------------- just enough of Anki
class Hooks(list):
    def __call__(self, *a):
        for f in list(self):
            f(*a)


class Signal:
    def __init__(self):
        self.slots = []

    def connect(self, fn):
        self.slots.append(fn)

    def disconnect(self, fn):
        self.slots.remove(fn)

    def emit(self, *a):
        for f in list(self.slots):
            f(*a)


class Web:
    def __init__(self):
        self.evals = []
        self.loadFinished = Signal()

    def eval(self, js):
        self.evals.append(js)

    def zoomFactor(self):
        return 1.0

    def mapToGlobal(self, p):
        return p


class MW:
    state = "deckBrowser"

    def __init__(self):
        self.col = types.SimpleNamespace(sched=types.SimpleNamespace(_is_finished=lambda: True),
                                         decks=types.SimpleNamespace(get_current_id=lambda: 1))
        self.toolbar = types.SimpleNamespace(web=Web())
        self.web = Web()
        self.bottomWeb = Web()


class QAction:
    def __init__(self, text="", parent=None, checkable=False):
        self.text, self.checkable, self.checked, self.tip = text, checkable, False, ""
        self.triggered, self.toggled = Signal(), Signal()
        self.blocked = False

    def setCheckable(self, on):
        self.checkable = on

    def setChecked(self, on):
        changed = bool(on) != self.checked
        self.checked = bool(on)
        if changed and not self.blocked:
            self.toggled.emit(self.checked)

    def isChecked(self):
        return self.checked

    def setToolTip(self, t):
        self.tip = t

    def blockSignals(self, on):
        self.blocked = bool(on)

    def trigger(self):   # a click on a checkable item flips it, then says so
        if self.checkable:
            self.setChecked(not self.checked)
        self.triggered.emit(self.checked)


class QMenu:
    last = None

    def __init__(self, *_a):
        self.items, self.aboutToShow, self.aboutToHide = [], Signal(), Signal()
        QMenu.last = self

    def addAction(self, a):
        if isinstance(a, str):
            a = QAction(a)
        self.items.append(a)
        return a

    def addSeparator(self):
        self.items.append("sep")

    def sizeHint(self):
        return types.SimpleNamespace(width=lambda: 120)

    def setActiveAction(self, a):
        pass

    def popup(self, pos):
        self.shown = True


class QTimer:
    pending = []

    @staticmethod
    def singleShot(ms, fn):
        QTimer.pending.append(fn)


class AddonManager:   # (util's config action is there first; focus.py keeps it and adds its own after)
    def __init__(self):
        self._configUpdatedActions = {"lumen": lambda new: CONFIG_EDITS.append(dict(new))}

    def addonFromModule(self, module):
        return module.split(".")[0]

    def configUpdatedAction(self, addon):
        return self._configUpdatedActions.get(addon)

    def setConfigUpdatedAction(self, module, fn):
        self._configUpdatedActions[self.addonFromModule(module)] = fn


CONFIG_EDITS = []
mw = MW()
mw.addonManager = AddonManager()
gui_hooks = types.SimpleNamespace(**{n: Hooks() for n in (
    "webview_did_receive_js_message", "webview_will_set_content", "top_toolbar_will_set_left_tray_content",
    "reviewer_did_show_question", "reviewer_did_show_answer", "state_did_change", "reviewer_did_answer_card",
    "overview_did_refresh", "main_window_did_init", "profile_will_close")})
aqt = types.ModuleType("aqt")
aqt.mw, aqt.gui_hooks = mw, gui_hooks
sys.modules["aqt"] = aqt
sys.modules["aqt.qt"] = types.SimpleNamespace(QAction=QAction, QActionGroup=lambda *_a: types.SimpleNamespace(addAction=lambda a: None),
                                              QPoint=lambda x, y: (x, y), QMenu=QMenu, QTimer=QTimer)
TOASTS = []
sys.modules["aqt.utils"] = types.SimpleNamespace(tooltip=lambda text, **k: TOASTS.append(text))


class TopToolbar:
    pass


class Toolbar:
    pass


class Reviewer:
    pass


class Overview:
    pass


class DeckBrowser:
    pass


sys.modules["aqt.toolbar"] = types.SimpleNamespace(Toolbar=Toolbar, TopToolbar=TopToolbar)
sys.modules["aqt.deckbrowser"] = types.SimpleNamespace(DeckBrowser=DeckBrowser)
pkg = types.ModuleType("lumen")
pkg.__path__ = []
sys.modules["lumen"] = pkg
CONF = {"restyle_ui": True, "mascot_enabled": True, "moments": True, "daily_goal": 0, "buddy_talk_every": 1,
        "buddy_personality": "lively", "celebrate_on_finish": True}
def _look(c=None):   # (util.look: Lumen's look, Anki's own look with Lumen's tools, or Anki's own look only)
    c = CONF if c is None else c
    return "lumen" if c.get("restyle_ui", True) else ("tools" if c.get("lumen_tools") is True else "anki")


sys.modules["lumen.util"] = types.SimpleNamespace(conf=lambda: dict(CONF), conf_get=lambda k, d=None: CONF.get(k, d),
                                                  set_conf=lambda **k: CONF.update(k), script_json=json.dumps,
                                                  WEB="/_addons/lumen/web", strip=lambda s, n=0: s, look=_look,
                                                  look_on=lambda: _look() == "lumen", tools_on=lambda: _look() != "anki",
                                                  key_label=lambda k: k)
MASCOT = []   # theme.mascot calls: (kind, line, talk)
EXTRA_VIEWS = [Web(), Web()]   # (Profile, Pip's window...)
sys.modules["lumen.theme"] = types.SimpleNamespace(
    assistant_info=lambda: {"avatar": "drift", "name": "Drift"},
    all_webviews=lambda: [mw.web, mw.toolbar.web, mw.bottomWeb, None] + EXTRA_VIEWS,
    persona=lambda: CONF.get("buddy_personality", "balanced"),
    mascot=lambda kind, line=None, talk=None: MASCOT.append((kind, line, talk)),
    _ctx_class=lambda c: {"Reviewer": "lumen-reviewer", "TopToolbar": "lumen-toolbar", "DeckBrowser": "lumen-page lumen-decks"}.get(type(c).__name__))
sys.modules["lumen.stats"] = types.SimpleNamespace(DAY=86400, _cutoff=lambda: 1_000_000, _credited=lambda a="r.": "",
                                                   streak=lambda d: (5, 5), daily_reviews=lambda *a, **k: {})
sys.modules["lumen.cram"] = types.SimpleNamespace(is_cram_deck=lambda did: False)


def load(name):
    spec = importlib.util.spec_from_file_location("lumen." + name, os.path.join(ROOT, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["lumen." + name] = mod
    setattr(pkg, name, mod)
    spec.loader.exec_module(mod)
    return mod


focus = load("focus")
moments = load("moments")
celebrate = load("celebrate")
remote_chooser = types.SimpleNamespace(state=lambda: {"items": []}, menu_label=lambda r: "", choose=lambda k: None)
sys.modules["lumen.remote_chooser"] = remote_chooser
tb = load("topbar")
focus.setup()


def flags(web):
    return [js for js in web.evals if js.startswith("window.LUMEN_FOCUS=")]


def reset_evals():
    for w in [mw.web, mw.toolbar.web, mw.bottomWeb] + EXTRA_VIEWS:
        w.evals.clear()


# ================================================================ the helper
cfg = json.loads(read("config.json"))
check("config.json: focus_mode is there, off", cfg.get("focus_mode"), False)
check("config.json: keys stay empty", all(cfg[k] == "" for k in cfg if k.endswith("_api_key") or k in ("gemini_key", "brain")), True)
check("default: off (no setting yet)", focus.on(), False)
CONF["focus_mode"] = "yes"
check("only true turns it on", focus.on(), False)
CONF["focus_mode"] = False
check("off", focus.on(), False)

menu = QMenu()
focus.add_menu(menu)
item = menu.items[-1]
check("Tools > Lumen: Focus mode, checkable, unchecked", (item.text, item.checkable, item.checked), ("Focus mode", True, False))
check("Tools > Lumen: rechecked as the menu opens", focus.sync_menu in menu.aboutToShow.slots, True)

reset_evals()
check("set_on(True) says on", focus.set_on(True, "bar"), True)
check("saved", CONF["focus_mode"], True)
check("on() is on", focus.on(), True)
LIVE_ON = "window.LUMEN_FOCUS=true;document.documentElement.classList.toggle('lumen-focus',window.LUMEN_FOCUS);document.documentElement.classList.remove('lumen-frost-keep');"
check("every page hears it (and a page that loaded frosted frosts in and out like any other from now), and frosts from "
      "the same moment as the others (lumenFrostAt, wall time)",
      all(len(flags(w)) == 1 and flags(w)[0].startswith(LIVE_ON) and re.search(r"lumenFrostAt\(\d{13}\);$", flags(w)[0])
          for w in [mw.web, mw.bottomWeb] + EXTRA_VIEWS), True)
bar = [js for js in mw.toolbar.web.evals if "lumenBar" in js]
check("the top bar's button follows", len(bar) == 1 and '"on": true' in bar[0] and "lumenBar.focus(s)" in bar[0], True)
check("the button works without topbar.js too (aria-pressed, lit)", "aria-pressed" in bar[0] and "'lit'" in bar[0], True)
check("the menu item follows", item.checked, True)
check("the note names your assistant", TOASTS[-1], "Focus on: Drift stays quiet, no games at the finish")
check("the note has no dashes", re.search("[\u2013\u2014]", TOASTS[-1]), None)
check("tooltip on", "Drift stays quiet" in focus.state()["tip"] and focus.state()["on"], True)

reset_evals()
focus.toggle("cmdk")
check("toggle: off", (focus.on(), CONF["focus_mode"]), (False, False))
check("toggle: pages hear off (and the frost clears where you are)", [f[:len("window.LUMEN_FOCUS=false;document.documentElement.classList.toggle('lumen-focus',window.LUMEN_FOCUS);")] for f in flags(mw.web)], ["window.LUMEN_FOCUS=false;document.documentElement.classList.toggle('lumen-focus',window.LUMEN_FOCUS);"])
check("toggle: menu unchecked", item.checked, False)
check("toggle: note", TOASTS[-1], "Focus off")
check("tooltip off", focus.state()["on"], False)
soft, focus._soft = focus._soft, lambda: ", and the picture behind your decks goes soft"
check("tooltip on, over a picture: says the picture is soft", "and the picture behind your decks is soft. Click to turn it off" in focus.state(True)["tip"], True)
check("tooltip off, over a picture: says it goes soft", focus.state(False)["tip"].endswith("goes soft"), True)
focus._soft = soft
check("tooltip on, no picture: no picture clause", "picture" in focus.state(True)["tip"], False)
fsrc = read("focus.py")
check("the note stays long enough to read (four words a second, 2.6 s at least)",
      "tooltip(text, period=max(2600, 600 + 250 * len(text.split())), parent=mw)" in fsrc, True)
check("a new theme or picture updates the bar's tip (background.reload_all calls focus.refresh_bar)",
      ("def refresh_bar() -> None:" in fsrc, "focus.refresh_bar()" in read("background.py").split("def reload_all(")[1].split("\ndef ")[0]), (True, True))

# the menu item itself
item.trigger()
check("menu: checking it turns Focus on", (focus.on(), '"on": true' in mw.toolbar.web.evals[-1]), (True, True))
item.trigger()
check("menu: unchecking turns it off", focus.on(), False)

# the bar's messages: only from the top bar
check("bar: handled", focus.on_js((False, None), "lumen:bar:focus:1", TopToolbar()), (True, None))
check("bar: on (and the menu follows)", (focus.on(), item.checked), (True, True))
focus.on_js((False, None), "lumen:bar:focus:1", TopToolbar())
check("bar: saying on twice keeps it on (no flip-flop)", focus.on(), True)
focus.on_js((False, None), "lumen:bar:focus:0", Toolbar())
check("bar: off (older Anki's Toolbar)", focus.on(), False)
focus.on_js((False, None), "lumen:bar:focus", TopToolbar())
check("bar: a plain message toggles", focus.on(), True)
focus.on_js((False, None), "lumen:bar:focus:0", Reviewer())
check("bar: a card's script can't change it", focus.on(), True)
check("bar: others pass", focus.on_js((False, None), "lumen:bar:remote", TopToolbar()), (False, None))
focus.set_on(False, toast=False)

# before the page's scripts: the flag is in the head only while on
wc = types.SimpleNamespace(head="")
focus._on_set_content(wc, Reviewer())
check("head: nothing while off", wc.head, "")
focus.set_on(True, toast=False)
focus._on_set_content(wc, Reviewer())
check("head: the flag while on", wc.head, "<script>window.LUMEN_FOCUS=true;document.documentElement.classList.toggle('lumen-focus',window.LUMEN_FOCUS);</script>")
# (review: with Focus on, every editor on Anki 26 logged a content security policy error: the flag went into every view)
Editor = type("Editor", (), {})
wc2 = types.SimpleNamespace(head="")
focus._on_set_content(wc2, Editor())
focus._on_set_content(wc2, None)
check("head: never in Anki's editors or other add-ons' pages (their CSP refuses inline scripts)", wc2.head, "")
Ours = type("ProfileWindow", (), {"__module__": "lumen.profile"})
focus._on_set_content(wc2, Ours())
check("head: in Lumen's own windows", "LUMEN_FOCUS=true" in wc2.head, True)
focus.set_on(False, toast=False)

# ================================================================ moments: quiet while on, as before while off
moments._reset()
moments._s.update(today=None, day=None, goal_day=None)
moments._today = lambda: 0


def answer(ease=3):
    moments.on_answer(None, None, ease)


def notes():
    return [js for js in mw.web.evals if "lumenMoment" in js]


reset_evals()
MASCOT.clear()
for _ in range(10):
    answer()
check("off: lively, every card: it talks", sum(1 for k, line, t in MASCOT if line and t), 10)   # (9 progress lines, then a run of 10)
check("off: a run of 10 is called out", any(line and "10 in a row" in line for k, line, t in MASCOT), True)

focus.set_on(True, toast=False)
reset_evals()
MASCOT.clear()
for i in range(10):
    answer(1 if i % 3 == 0 else 3)
check("on: no lines, no reactions", MASCOT, [])
check("on: no notes", notes(), [])
check("on: answers are still counted", moments._s["n"], 20)
check("on: nothing saved up to say", moments._s["since"], 0)

# a run, the daily goal and a milestone reached while on are dropped, not announced once it's off
moments._reset()
moments._s.update(today=None, day=None, goal_day=None)
CONF["daily_goal"] = 5
reset_evals()
for _ in range(9):
    answer()
check("on: goal reached quietly", (notes(), MASCOT), ([], []))
check("on: the goal counts as done for today", moments._s["goal_day"], 1_000_000)
moments._s["today"] = 99   # the 100th review of the day comes next
focus.set_on(False, toast=False)
reset_evals()
answer()
check("off again: no late 'Daily goal reached'", any("Daily goal" in js for js in notes()), False)
check("off again: the next event behaves as usual (the 100 milestone)", any("100 reviews today" in js for js in notes()), True)
check("off again: one thing at a time, no burst", len(notes()) + len(MASCOT), 2)   # (the note and its cheer)
CONF["daily_goal"] = 0
MASCOT.clear()
answer()
check("off again: every N cards it talks again", any(line and t for k, line, t in MASCOT), True)

# the session note when you stop reviewing
moments._s.update(n=12, ok=10, best=3, start=1.0, last=700.0)
focus.set_on(True, toast=False)
QTimer.pending.clear()
moments._on_state("deckBrowser", "review")
check("on: no 'Nice session' note", QTimer.pending, [])
moments._s.update(n=12, ok=10, best=3, start=1.0, last=700.0)
focus.set_on(False, toast=False)
mw.col.sched._is_finished = lambda: False
moments._on_state("deckBrowser", "review")
check("off: the session note is on its way", len(QTimer.pending), 1)
focus.set_on(True, toast=False)
reset_evals()
QTimer.pending[0]()
check("turned on before it shows: dropped", notes(), [])
focus.set_on(False, toast=False)
mw.col.sched._is_finished = lambda: True

# ================================================================ the finish: no celebration, no games while on
started = []
celebrate._finale = lambda web, games: started.append(("finale", games))
celebrate.play = lambda web=None, rid=None, picker=False: started.append(("games", picker))
mw.state = "overview"


def finish():
    mw.web = Web()
    celebrate._pending = True
    celebrate._reviewed = 1   # (the deck on screen: the one you were reviewing)
    celebrate._on_overview(None)
    return mw.web


focus.set_on(True, toast=False)
w = finish()
check("on: nothing waits for the finished page", w.loadFinished.slots, [])
check("on: the finish is used up", celebrate._pending, False)
QTimer.pending.clear()
w = finish()
check("on: still nothing", (w.loadFinished.slots, QTimer.pending), ([], []))
focus.set_on(False, toast=False)
QTimer.pending.clear()
w = finish()
check("off: waits for the finished page", len(w.loadFinished.slots), 1)
w.page = lambda: types.SimpleNamespace(runJavaScript=lambda js, cb: cb(True))
w.loadFinished.emit(True)
check("off: celebrates with games, as before", started, [("finale", True)])
started.clear()
w = finish()
w.page = lambda: types.SimpleNamespace(runJavaScript=lambda js, cb: cb(True))
focus.set_on(True, toast=False)   # turned on while the page was loading
w.loadFinished.emit(True)
check("on mid-load: nothing starts", started, [])
focus.set_on(False, toast=False)
CONF["moments"] = False
started.clear()
w = finish()
w.page = lambda: types.SimpleNamespace(runJavaScript=lambda js, cb: cb(True))
w.loadFinished.emit(True)
check("off, moments off: the games alone, as before", started, [("games", False)])
CONF["moments"] = True

# a finish already under way when Focus goes on keeps no games for later
ran = []
rid = celebrate._begin(True, False, finish=True)
celebrate._when_ready(rid, lambda: ran.append("games"))
focus.set_on(True, toast=False)
celebrate.keys_resume = lambda why=None: None
bars_dim0 = celebrate._bars_dim
celebrate._bars_dim = lambda on, hold=False: None
celebrate._handoff(True)
check("on mid-finish: its games are dropped", ran, [])
focus.set_on(False, toast=False)
rid = celebrate._begin(True, True)
celebrate._when_ready(rid, lambda: ran.append("picker"))
check("off: a game you pick opens", ran, ["picker"])
focus.set_on(True, toast=False)
rid = celebrate._begin(True, True)   # Games on the home screen, Tools > Play a study game: always yours to open
celebrate._when_ready(rid, lambda: ran.append("picked in Focus"))
check("on: a game you pick still opens", ran[-1], "picked in Focus")
focus.set_on(False, toast=False)
# a game you picked is still being built (a big collection) when Focus goes on: it opens all the same
rid = celebrate._begin(True, True)
focus.set_on(True, toast=False)
celebrate._when_ready(rid, lambda: ran.append("picked, then Focus"))
check("on while a picked game is built: it still opens", ran[-1], "picked, then Focus")
focus.set_on(False, toast=False)
# a finish whose celebration has handed over but whose games are still being built: Focus drops them
rid = celebrate._begin(True, False, finish=True)
celebrate._handoff(True)
focus.set_on(True, toast=False)
n = len(ran)
celebrate._when_ready(rid, lambda: ran.append("late finish games"))
check("on after the hand-off, before the games are built: none open", len(ran), n)
focus.set_on(False, toast=False)
# the Games button is the home screen's: a card's script can't pop the games up
started.clear()
celebrate._on_js(False, "lumen:game:open", Reviewer())
check("game:open from a card's script: nothing", started, [])
celebrate._on_js(False, "lumen:game:open", DeckBrowser())
check("game:open from the home screen: the picker", started, [("games", True)])
src = read("celebrate.py")
check("celebrate: the one gate is focus.on()", src.count("focus.on()"), 2)

sys.modules["lumen.intro"] = types.SimpleNamespace(_views=lambda main=False: [mw.toolbar.web, mw.bottomWeb])
# a jump from a review to another deck (Ctrl+K, a deck's name) isn't that deck's finish, even an empty one
started.clear()
QTimer.pending.clear()
mw.web = Web()
celebrate._pending, celebrate._reviewed = True, 2   # reviewing deck 2, now on deck 1's page
celebrate._on_overview(None)
check("jump to another deck: no celebration waits", (mw.web.loadFinished.slots, QTimer.pending, celebrate._pending), ([], [], False))
w = finish()
check("the deck you reviewed, finished: it celebrates", len(w.loadFinished.slots), 1)
# a filtered deck (Custom Study's too) gives its cards back as you answer: empty at its finish, and still a finish
mw.col.db = types.SimpleNamespace(scalar=lambda *a, **k: None)   # (no cards left in it)
w = finish()
check("a filtered deck, emptied by your answers: it celebrates", len(w.loadFinished.slots), 1)
del mw.col.db
check("celebrate: no card count gates a finish", "_has_cards" in read("celebrate.py"), False)
mw.col.decks.get_current_id = lambda: 7
celebrate._on_state("review", "overview")
check("a review remembers its deck", celebrate._reviewed, 7)
mw.col.decks.get_current_id = lambda: 1

# the top and bottom bars dim with the page under the finale, the games and the Ctrl+K bar (each its own way), stay
# dimmed while any is up, and a new page lifts it
keys_pause0, celebrate.keys_pause = celebrate.keys_pause, lambda why: None
reset_evals()
celebrate._release()
check("release: the bars' dim goes", [js[js.rindex("})("):] for js in mw.toolbar.web.evals], ["})(false,0,0,false);"])
reset_evals()
celebrate._on_js(False, "lumen:game:focus:1", Overview())
check("games open: both bars dim like the games' scrim", [js[js.rindex("})("):] for js in (mw.toolbar.web.evals + mw.bottomWeb.evals)],
      ["})(true,0.36,6,false);"] * 2)
reset_evals()
celebrate._on_js(False, "lumen:game:focus:1", Overview())
check("said twice: nothing more", mw.toolbar.web.evals, [])
celebrate.bars_dim(True, "bar")
check("the bar over the games: the two stack, as their scrims do on the page", mw.toolbar.web.evals[-1][mw.toolbar.web.evals[-1].rindex("})("):],
      "})(true,0.526,6,false);")
celebrate._on_js(False, "lumen:game:focus:0", Overview())
check("games closed under the bar: still dimmed, as the bar's scrim", mw.toolbar.web.evals[-1][mw.toolbar.web.evals[-1].rindex("})("):], "})(true,0.26,3,false);")
celebrate.bars_dim(False, "bar")
check("bar closed: lifted", mw.toolbar.web.evals[-1][mw.toolbar.web.evals[-1].rindex("})("):], "})(false,0,0,false);")
dim_js = celebrate._DIM_JS
check("the bars' dim: clicks go through, reduced motion and transparency honoured",
      ("pointer-events:none" in dim_js, "prefers-reduced-motion" in dim_js, "prefers-reduced-transparency" in dim_js), (True, True, True))
reset_evals()
celebrate.bars_dim(True, "finale")
celebrate._run.update(open=False, games=True, queue=[lambda: celebrate.bars_dim(True, "game")])
celebrate._bars_dim = bars_dim0
celebrate._handoff(True)
check("finale hands over to games: its dim waits for theirs (no dip)", [js[js.rindex("})("):] for js in mw.toolbar.web.evals],
      ["})(true,0.28,0,false);", "})(false,0,0,true);", "})(true,0.36,6,false);"])
celebrate._release()
celebrate.keys_pause = keys_pause0

# ================================================================ the top bar's button
focus.set_on(False, toast=False)
html_off = tb.focus_html()
check("button: a toggle button named Focus", ('role="button"' in html_off, 'aria-label="Focus"' in html_off,
                                               "<span>Focus</span>" in html_off), (True, True, True))
check("button: off is aria-pressed false, not lit", ('aria-pressed="false"' in html_off, " lit" in html_off), (True, False))
check("button: a moon, outline and fill", ('class="fm-ic"' in html_off, 'class="fm-fill"' in html_off, html_off.count(tb.MOON)), (True, True, 2))
check("button: same family as Remote", 'class="lumen-tray-btn focus' in html_off, True)
check("button: no 'on' class (that keeps a capsule's words)", re.search(r'class="[^"]*\bon\b', html_off), None)
check("button: the click goes to topbar.js, or straight to Lumen", ("lumenBar.focusClick(this,event)" in html_off,
                                                                    "lumenCmd(&#x27;lumen:bar:focus&#x27;)" in html_off), (True, True))
check("button: Space presses it (Enter does on a link)", "event.key===&#x27; &#x27;" in html_off, True)
focus.set_on(True, toast=False)
html_on = tb.focus_html()
check("button: on is aria-pressed true and lit", ('aria-pressed="true"' in html_on, 'lumen-tray-btn focus lit"' in html_on), (True, True))
check("button: on's tooltip names your assistant", "Drift stays quiet" in html_on, True)
focus.set_on(False, toast=False)

tray = ["<a other-addon>"]
tb.on_left_tray(tray, None)
check("left tray: Remote first, Focus right after it", [t.split('"')[1] for t in tray[:2]], ["lumen-tray-btn remote", "lumen-tray-btn focus"])
check("left tray: another add-on's button after them", tray[2], "<a other-addon>")
CONF["restyle_ui"] = False
tray = []
tb.on_left_tray(tray, None)
check("left tray: nothing without the restyle", tray, [])

# Anki's own look, with Lumen's tools: Explain, Remote and Focus among Anki's own top bar links, in its link style
CONF["lumen_tools"] = True
tray = []
tb.on_left_tray(tray, None)
check("Anki's own look, with Lumen's tools: the left tray stays Anki's", tray, [])
links = ["<a decks>", "<a sync>"]
tb.on_links(links, None)
check("Anki's own look, with Lumen's tools: Explain, Remote, Focus and the timer after Anki's links",
      [ln.split('class="')[1].split('"')[0] for ln in links[2:]],
      ["hitem lumen-tray-btn chat", "hitem lumen-tray-btn remote", "hitem lumen-tray-btn focus", "hitem lumen-tray-btn pomo"])
check("the timer's link is there but hidden while the timer is off (turning it on doesn't redraw the bar)",
      ('id="lumen_pomo"' in links[5], 'style="display:none"' in links[5]), (True, True))
check("Anki's own look, with Lumen's tools: Anki's links stay first, untouched", links[:2], ["<a decks>", "<a sync>"])
check("the links do what Lumen's buttons do", ("lumen:chat:toggle" in links[2], "lumen:bar:remote:" in links[3], "lumen:bar:focus" in links[4]),
      (True, True, True))
check("Remote's dot isn't placed absolutely inside the link (Anki would move the whole link out of its bar)",
      links[3].index('class="rm-dot"') > links[3].index("<span>Remote</span>"), True)
check("the links keep their names for screen readers", ('aria-label="Explain"' in links[2], 'aria-label="Remote"' in links[3],
                                                         'aria-label="Focus"' in links[4]), (True, True, True))
wct = types.SimpleNamespace(head="", css=[], js=[])
tb._on_set_content(wct, TopToolbar())
check("Anki's own look, with Lumen's tools: the bar gets ankibar.css and ankibar.js, not Lumen's look",
      (wct.css, wct.js, wct.head), (["/_addons/lumen/web/ankibar.css"], ["/_addons/lumen/web/ankibar.js"], ""))
abj = read("web/ankibar.js")
check("ankibar.js: lumenCmd waits for Anki's bridge, and the timer's link shows its time and opens its menu",
      ("window.lumenCmd = window.lumenCmd ||" in abj, "window.lumenPomoChip = function" in abj, "lumen:pomo:menu:" in abj,
       'lumenCmd("lumen:pomo:ready")' in abj), (True, True, True, True))
CONF["lumen_tools"] = False
links = []
tb.on_links(links, None)
wct = types.SimpleNamespace(head="", css=[], js=[])
tb._on_set_content(wct, TopToolbar())
check("Anki's own look only: nothing added to Anki's bar", (links, wct.css, wct.head), ([], [], ""))
CONF["restyle_ui"] = True
links = []
tb.on_links(links, None)
check("Lumen's look: Anki's links get nothing (Lumen's own bar has the buttons)", links, [])
CONF.pop("lumen_tools", None)

# the More menu: Focus as a checkable item that turns it on and off
tb._open(json.dumps({"l": 0, "r": 30, "y": 40, "w": 800, "kb": False,
                     "items": [{"remote": "phone"}, {"remote": "physical"}, {"focus": True, "label": "Focus", "on": False}], "dock": False}))
m = QMenu.last
fa = [a for a in m.items if a != "sep" and a.text == "Focus"]
check("More: a Focus item", len(fa), 1)
check("More: checkable, unchecked while off", (fa[0].checkable, fa[0].checked), (True, False))
fa[0].trigger()
check("More: choosing it turns Focus on, and Tools > Lumen follows", (focus.on(), item.checked), (True, True))
tb._open(json.dumps({"l": 0, "r": 30, "y": 40, "w": 800, "items": [{"focus": True, "on": False}]}))
fb = [a for a in QMenu.last.items if a != "sep" and a.text == "Focus"][0]
check("More: checked from the setting, not the page's word", fb.checked, True)
fb.trigger()
check("More: and off again", focus.on(), False)

js = read("web/topbar.js")
plan = js[js.index("const late = ["):js.index("if (dock.compact())")]
check("topbar.js: Focus shrinks to its icon with the others (trayicons)", "lumen-bar-trayicons" in js, True)
check("topbar.js: Focus moves into More next to Remote", plan.index("hide(one(focusEl") < plan.index("hide(one(remote"), True)
check("topbar.js: Focus in More is a checkable item", "items.push({ focus: true" in js, True)
check("topbar.js: Python moves the button (lumenBar.focus)", "focus(st) { focusBtn.show(" in js, True)
check("topbar.js: the click sends where it ends up", 'lumenCmd("lumen:bar:focus:" + (on ? 1 : 0))' in js, True)
check("topbar.js: the moon starts on the press", "F.t = on ? 0 : 1; S.t = 0.84" in js, True)
check("topbar.js: a press that doesn't click springs back", "function release()" in js and 'b.addEventListener("pointerleave", release)' in js, True)
check("topbar.js: critically damped", "damping ratio 1" in js[js.index("const focusBtn"):js.index("window.lumenBar = {")], True)
check("topbar.js: reduced motion cross-fades", "reduce.matches" in js[js.index("const focusBtn"):js.index("window.lumenBar = {")], True)
check("topbar.js: parses", js.count("(") == js.count(")") and js.count("{") == js.count("}"), True)
css = read("web/lumen.css")
check("lumen.css: lit on the accent's tint, ink deepened to read on it",
      ".lumen-tray-btn.focus.lit { --fm: 1; color: color-mix(in srgb, var(--l-accent) 55%, var(--l-text)) !important; background: color-mix(in srgb, var(--l-accent) 16%, var(--l-glass));" in css, True)


def _hex(c):
    return [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]


def _mix(a, b, t):
    return [x * t + y * (1 - t) for x, y in zip(a, b)]


def _lum(c):
    f = lambda v: v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4  # noqa: E731
    r, g, b = map(f, c)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a, b):
    hi, lo = sorted([_lum(a), _lum(b)], reverse=True)
    return (hi + 0.05) / (lo + 0.05)


# every built-in theme: the lit label (13 px) reads at 4.5:1 or better on its tint over the bar
low = []
for th, (acc, text, solid, bg) in {"glass": ("#0a84ff", "#1d1d1f", "#ffffff", "#f5f5f7"), "midnight": ("#4c9dff", "#f2f2f7", "#1c1d22", "#0f1013"),
                                   "sakura": ("#d6336c", "#3a1f2b", "#ffffff", "#fdf6f8"), "forest": ("#5fd38d", "#e8f3ea", "#18261e", "#0f1712"),
                                   "fjord": ("#88c0d0", "#eceff4", "#2a303c", "#1b2029"), "ember": ("#e8590c", "#2b1d12", "#ffffff", "#fbf7f2")}.items():
    capsule = _mix(_hex(acc), _mix(_hex(solid), _hex(bg), 0.7), 0.16)
    # (a little darker than measured in Anki, for margin: the glass over a picture or the bar's own shade)
    capsule = [v * (0.93 if _lum(_hex(solid)) > 0.5 else 1) for v in capsule]
    if _contrast(_mix(_hex(acc), _hex(text), 0.55), capsule) < 4.5:
        low.append(th)
check("lumen.css: the lit Focus label reads in every theme", low, [])
check("lumen.css: the fill follows the spring", ".lumen-tray-btn.focus .fm-fill { opacity: var(--fm, 0); }" in css, True)
check("lumen.css: compact dock and reduced motion", ("lumen-dock-compact :is(.left-tray, .right-tray) .lumen-tray-btn.focus.lit" in css,
                                                      "prefers-reduced-motion: reduce) { html.lumen-toolbar .lumen-tray-btn.focus" in css), (True, True))

# ================================================================ the spring the moon fills on (topbar.js's, in Python)
def spring(p, t, r=0.3, frames=200):
    w = 2 * 3.141592653589793 / r
    k, c, v, peak, n = w * w, 2 * w, 0.0, p, 0
    for n in range(frames):
        for _ in range(4):
            h = 1 / 240
            v += (-k * (p - t) - c * v) * h
            p += v * h
        peak = max(peak, p)
        if abs(p - t) < 0.002 and abs(v) < 0.02:
            break
    return p, peak, n


p, peak, n = spring(0.0, 1.0)
check("spring: fills without overshoot", (peak <= 1.0005, round(p, 2)), (True, 1.0))
check("spring: settles in about a third of a second", n < 30, True)

# ================================================================ the page: web/mascot.js
mj = read("web/mascot.js")
react = mj[mj.index("function react(kind, line, o) {"):]
check("mascot.js: one flag", "const focused = () => window.LUMEN_FOCUS === true;" in mj, True)
check("mascot.js: react() holds back what you didn't ask for", react.splitlines()[2].strip(), "if (focused() && !(o && o.asked)) return;")
check("mascot.js: a tap still answers", 'react(pick(["happy", "wave", "think"]), null, { asked: true })' in mj, True)
check("mascot.js: no entrance on a new screen in Focus (simply there: in its corner from the first frame, seated on home)",
      ('const stays = () => reduce || PERSONA === "quiet" || focused() ||' in mj,
       "if (stays()) { place(corner, true); return; }" in mj[mj.index("function arrive()"):mj.index("// stay glued")],
       'if (SCREEN !== "decks") { const p = restXY(corner); pos.x = p.x; pos.y = p.y; render(); }' in mj
       and 'else el.style.visibility = "hidden";' in mj), (True, True, True))
for rel, n in (("web/assistant.js", 2), ("web/coach.js", 2), ("web/onboard.js", 2)):
    check(f"{rel}: its reactions answer you (asked), so they show in Focus", read(rel).count("null, { asked: true })"), n)
check("lumen.js: a new theme's wave is the buddy's own (held back in Focus)", "{ asked: true }" in read("web/lumen.js"), False)
check("mascot.js: no yawns or morning quips", "!focused() && mood === \"waking\"" in mj, True)
check("mascot.js: speak() (answers you asked for) isn't gated", "focused" in mj[mj.index("speak(text) {"):mj.index("busy(on) {")], False)

# run react() itself in node, when there is one: quiet while on, as before while off
node = None
for cand in ("/usr/bin/node", "/usr/local/bin/node"):
    if os.path.exists(cand):
        node = cand
if node:
    import subprocess
    import tempfile

    harness = r"""
const src = require('fs').readFileSync(process.argv[2], 'utf8');
const said = [];
// anything the page asks of the DOM: a do-nothing stand-in (only what your assistant says is recorded)
const any = () => new Proxy(function () {}, {
  get(_t, k) {
    if (k === 'textContent') return '';
    if (k === 'className') return 'lumen lumen-reviewer';
    if (k === 'length') return 0;
    if (k === Symbol.iterator) return function* () {};
    if (k === Symbol.toPrimitive) return () => 0;
    if (k === 'contains' || k === 'matches') return () => false;
    if (k === 'querySelectorAll') return () => [];
    if (k === 'getBoundingClientRect') return () => ({ left: 0, top: 0, width: 84, height: 84, right: 84, bottom: 84 });
    if (/^(offset|client|scroll)/.test(k)) return 0;
    return any();
  },
  set(_t, k, v) { if (k === 'textContent') said.push(v); return true; },
  apply() { return any(); },
  construct() { return any(); },
});
const el = () => any();
global.window = global; global.document = any(); global.navigator = any();
global.MutationObserver = global.ResizeObserver = global.IntersectionObserver = class { observe() {} disconnect() {} };
global.matchMedia = () => ({ matches: false, addEventListener() {} }); global.getComputedStyle = () => any();
global.localStorage = { getItem: () => null, setItem() {} };
global.requestAnimationFrame = () => 0; global.cancelAnimationFrame = () => {}; global.addEventListener = () => {};
global.innerWidth = 800; global.innerHeight = 600; global.performance = { now: () => 0 };
global.setInterval = () => 0; global.setTimeout = (f, ms) => 0; global.clearTimeout = () => {};
global.LUMEN = { persona: 'lively' };
try { eval(src); } catch (e) { console.log('BOOT', e.message); }
const m = window.lumenMascot;
const out = {};
window.LUMEN_FOCUS = true; said.length = 0;
m.react('nod', '5 cards · 100% right', { talk: true }); m.react('celebrate', null, { talk: true }); m.react('wave');
out.on = said.length;
m.react('wave', null, { asked: true }); out.asked = said.length;   // (a tap)
window.LUMEN_FOCUS = false; said.length = 0;
m.react('nod', '5 cards · 100% right', { talk: true }); out.off = said.length;
console.log(JSON.stringify(out));
"""
    with tempfile.NamedTemporaryFile("w", suffix=".cjs", delete=False) as f:
        f.write(harness)
    r = subprocess.run([node, f.name, os.path.join(ROOT, "web", "mascot.js")], capture_output=True, text=True, timeout=30)
    os.unlink(f.name)
    line = (r.stdout.strip().splitlines() or ["{}"])[-1]
    if os.environ.get("FOCUS_DEBUG"):
        print(r.stdout[-2000:], r.stderr[-2000:])
    try:
        res = json.loads(line)
    except ValueError:
        res = {"error": r.stdout[-300:] + r.stderr[-300:]}
    check("mascot.js in node: quiet while on", res.get("on"), 0)
    check("mascot.js in node: a tap answers while on", res.get("asked"), 1)
    check("mascot.js in node: talks while off", res.get("off"), 1)

# ================================================================ the other ways in
init = read("__init__.py")
check("Tools > Lumen: the Focus mode item", "focus.add_menu(menu)" in init, True)
check("set up at start", "\nfocus.setup()\n" in init, True)
asrc = read("assistant.py")
check("Cmd+K: a Focus mode action that says what it'll do", '"Turn off Focus mode" if focus.on() else "Turn on Focus mode"' in asrc, True)
check("Cmd+K: it toggles", 'elif aid == "focus":' in asrc and 'focus.toggle("cmdk")' in asrc, True)
check("build: focus.py ships", '"focus.py"' in read("tools/build.py"), True)
check("config.md: documented", "`focus_mode`" in read("config.md"), True)
check("moments: the gate is focus.on()", read("moments.py").count("focus.on()"), 3)

# Tools > Add-ons > Config: a focus_mode changed there reaches the pages, the bar and the menu at once
reset_evals()
CONFIG_EDITS.clear()
CONF["focus_mode"] = True
mw.addonManager.configUpdatedAction("lumen")(dict(CONF))
check("config editor: util's own action still runs", len(CONFIG_EDITS), 1)
check("config editor: on reaches the pages", ([f[:len(LIVE_ON)] for f in flags(mw.web)[-1:]], [f[:len(LIVE_ON)] for f in flags(EXTRA_VIEWS[0])[-1:]]), ([LIVE_ON], [LIVE_ON]))
check("config editor: the bar's button lights", any('"on": true' in js for js in mw.toolbar.web.evals), True)
check("config editor: Tools > Lumen is checked", item.checked, True)
reset_evals()
mw.addonManager.configUpdatedAction("lumen")(dict(CONF, theme="x"))
check("config editor: another setting changed: nothing to tell", flags(mw.web), [])
CONF["focus_mode"] = False
mw.addonManager.configUpdatedAction("lumen")(dict(CONF))
check("config editor: off reaches them too (and the frost clears where you are studying)", ([f[:len("window.LUMEN_FOCUS=false;document.documentElement.classList.toggle('lumen-focus',window.LUMEN_FOCUS);")] for f in flags(mw.web)[-1:]], item.checked, ("setTimeout(function(){r.classList.remove('lumen-frost-out')},1400);})(document.documentElement);" in flags(mw.web)[-1]) == (mw.state in ("overview", "review"))), (["window.LUMEN_FOCUS=false;document.documentElement.classList.toggle('lumen-focus',window.LUMEN_FOCUS);"], False, True))

# with a picture: every main-window view gets ready first (lumenFrostPrep), and they all frost from the same moment
# once all three have said so (or after PREP_MS)
_bg_saved = sys.modules.get("lumen.background")
sys.modules["lumen.background"] = types.SimpleNamespace(active=lambda: {"file": "x.jpg"}, frost_now=lambda: None)
try:
    reset_evals()
    QTimer.pending.clear()
    focus.set_on(True, "bar", toast=False)
    preps = [[js for js in w.evals if "lumenFrostPrep(" in js] for w in (mw.toolbar.web, mw.web, mw.bottomWeb)]
    check("with a picture: the three views get ready first, and nothing frosts yet",
          (all(len(p) == 1 for p in preps), flags(mw.web), len(QTimer.pending) >= 1), (True, [], True))
    n = focus._prep["n"]
    for _ in range(3):
        focus.on_js((False, None), f"lumen:focus:ready:{n}", None)
    check("...once all three are ready, every view frosts from the same moment",
          all(len(flags(w)) == 1 and flags(w)[0].startswith(LIVE_ON) and "lumenFrostAt(" in flags(w)[0]
              for w in [mw.web, mw.bottomWeb] + EXTRA_VIEWS), True)
    reset_evals()
    for fn in list(QTimer.pending):
        fn()
    check("...and the fallback timer doesn't send it twice", flags(mw.web), [])
    reset_evals()
    QTimer.pending.clear()
    focus.set_on(False, "bar", toast=False)
    focus.set_on(True, "bar", toast=False)
    ons = lambda: [f for f in flags(mw.web) if f.startswith(LIVE_ON)]
    check("...turning off goes out at once; turning on again waits for the views", (len(flags(mw.web)), ons()), (1, []))
    for fn in list(QTimer.pending):
        fn()
    check("...but a view that never answers doesn't hold it up for good (PREP_MS)", len(ons()), 1)
    focus.set_on(False, "bar", toast=False)
    # Anki's own look: Anki's screens show no picture, so there's nothing to frost or wait for, and the tip doesn't
    # promise a softer picture
    CONF["restyle_ui"] = False
    reset_evals()
    QTimer.pending.clear()
    focus.set_on(True, "bar", toast=False)
    check("Anki's own look: Focus goes on at once (no waiting for a frost), with no picture in its tip",
          (any("lumenFrostPrep(" in js for js in mw.web.evals), len(ons()), "picture" in focus.state(True)["tip"],
           "picture" in focus.toast_text(True)), (False, 1, False, False))
    check("Anki's own look: no picture of the screen held over it", focus._veil_ok(), False)
    focus.set_on(False, "bar", toast=False)
    CONF["restyle_ui"] = True
finally:
    if _bg_saved is not None:
        sys.modules["lumen.background"] = _bg_saved
    else:
        sys.modules.pop("lumen.background", None)
    QTimer.pending.clear()

# your decks and a deck's page: one picture of the page and the bottom bar, dissolved over their new look (a dozen
# frosted panels re-blurring on every frame of a fade drew it a few frames at a time there)
fsrc2 = read("focus.py")
css2 = read("web/lumen.css")
check("decks and a deck's page: pictured once and dissolved, the views straight to the new look underneath",
      ('getattr(mw, "state", "") not in ("deckBrowser", "overview")' in fsrc2, "r.classList.add('lumen-frost-now')" in fsrc2,
       "html.lumen.lumen-frost-now.lumen-page:is(.lumen-decks, .lumen-overview)::before { transition: none !important; animation: none !important; }" in css2,
       "lumen-frost-keep:is(.lumen-reviewer, .lumen-bottom, .lumen-toolbar.lumen-study) body::after" in css2),
      (True, True, True, True))
check("...the top bar fades by itself from the moment the picture starts to go (its button answers at once), and "
      "still hears if the picture ends early", ("def _veil_tell_bar() -> None:" in fsrc2,
       fsrc2.split("def _veil_end() -> None:")[1].split("\ndef ")[0].count("_veil_tell_bar()") == 1,
       "if web is bar:" in fsrc2), (True, True, True))
check("...it waits until what Qt shows of the page has its new look, and never for nothing (Focus unchanged)",
      ("def _veil_look(n: int) -> None:" in fsrc2, "if was != value and _veil_start(value, n):" in fsrc2), (True, True))

# the More menu only opens for the bar itself (a card's script can't pop it up)
QMenu.last = None
tb.on_js(False, "lumen:bar:more:" + json.dumps({"l": 0, "r": 30, "y": 40, "w": 800, "items": []}), Reviewer())
check("More: not from a card's script", QMenu.last, None)
tb.on_js(False, "lumen:bar:more:" + json.dumps({"l": 0, "r": 30, "y": 40, "w": 800, "items": []}), TopToolbar())
check("More: from the bar", QMenu.last is not None, True)

# the boot intro plays every launch, Focus or not (Focus quiets your assistant; the intro says nothing)
intro = load("intro")
check("intro: plays when Focus is off at launch", intro.enabled(), True)
ih = intro.head()
check("intro: the curtain beats the page's top edge (full window, no strip, no mask)", ("html.lumen.lumen-page.lumen-intro-hold body::before" in ih,
      "inset:0;height:auto;z-index:9988" in ih, "mask-image:none;animation:none;opacity:1" in ih), (True, True, True))
check("intro: dark base colour while it holds (no flash when the bars settle), and not as it lets go (Focus's frost shows at once)",
      ("html.lumen-intro-hold{background-color:#06070d!important}" in ih, "lumen-intro-out{background-color" in ih), (True, False))
check("intro: plain dark until the show is up, the picture behind it after", ("lumen-intro-pic" in read("intro.py"), 'html.classList.add("lumen-intro-pic")' in read("web/intro.js")), (True, True))
check("intro: the curtain dissolves as it lets go", ('html.classList.add("lumen-intro-out");' in read("web/intro.js"), "html.lumen.lumen-page.lumen-intro-out body::before{opacity:0;" in ih), (True, True))
check("intro: the window's first paint is the curtain's colour", ("def upcoming() -> bool:" in read("intro.py"), "if intro.upcoming():" in read("theme.py")), (True, True))
check("intro: plays when Focus is on at launch too", ("focus" in intro._s, "focus" in read("intro.py").split("def enabled")[1].split("def pending")[0]), (False, False))

# ================================================================ house rules
for rel in ("focus.py", "tests/test_focus.py"):
    text = read(rel)
    check(f"{rel}: no em or en dashes", re.search("[\u2013\u2014]", text), None)
    try:
        ast.parse(text, feature_version=(3, 9))
        ok = True
    except SyntaxError:
        ok = False
    check(f"{rel}: Python 3.9", ok, True)

# ---------------------------------------------------------------- the cards page in focus, the bars, the windows
css = read("web/lumen.css")
check("focus: the page flag also sets html.lumen-focus", "classList.toggle('lumen-focus',window.LUMEN_FOCUS)" in read("focus.py"), True)
check("focus: your decks, a deck's page and the cards go frosted, with both bars", all(x in css for x in (
    "html.lumen.lumen-bgimg.lumen-focus:is(.lumen-reviewer, .lumen-bottom, .lumen-toolbar.lumen-study) body::after,",
    "html.lumen.lumen-bgimg.lumen-focus.lumen-page:is(.lumen-decks, .lumen-overview)::before {",
    "filter: blur(var(--lf-blur)) saturate(130%);")), True)
check("focus: frosts in and out, and stays put between those screens", ("animation: lumen-frost-in var(--lf-in) ease var(--lf-delay, 0ms) backwards;" in css,
      "{ animation: lumen-frost-out var(--lf-out) ease var(--lf-delay, 0ms) both; }" in css,
      "html.lumen.lumen-bgimg.lumen-focus.lumen-frost-keep.lumen-page:is(.lumen-decks, .lumen-overview)::before { animation: none; }" in css,
      'STUDY_STATES = ("deckBrowser", "overview", "review")' in read("theme.py")), (True, True, True, True))
check("focus: the soft edges are frosted too, never over the startup curtain", ":not(.lumen-intro-hold):not(.lumen-intro-out) body::before" in css, True)
check("decks page: the list tapers into the bottom bar like it does under the top bar", ("html.lumen.lumen-page:is(.lumen-decks, .lumen-overview) body::after {" in css,
      "animation-range: calc(100% - 28px) 100%;" in css), (True, True))
th = read("theme.py")
sbs = read("sidebar.py")
check("focus: the Explain bubble's bay frosts with the pages (same blur, saturation and tint), cross-fading", (
      "if bg and self._frosted():" in sbs, "img = background.frost_image(bg)" in sbs,
      "tint.setAlphaF(0.55 * 0.55)" in sbs, "self._overlay, self._frosted())" in sbs,
      "sidebar.on_frost_changed()" in read("focus.py")), (True, True, True, True, True))
check("frost keep and out are set before Anki builds the next screen", ("gui_hooks.state_will_change.append(on_state_will_change)" in th,
      'classes.append("lumen-frost-keep")' in th, "r.classList.add('lumen-frost-out')" in th), (True, True, True))
check("lumen.js: the picture's x and y for the frosted layers", 'rs.setProperty("--lbg-x", `${x}px`); rs.setProperty("--lbg-y", `${y}px`);' in read("web/lumen.js"), True)
tb = read("topbar.py")
check("top bar: Anki's background copy is skipped while Lumen styles it", ("def _keep_bar_ours()" in tb, "TopWebView.update_background_image = update_background_image" in tb,
                                                                          "    _keep_bar_ours()\n    gui_hooks.webview_did_receive_js_message.append(on_js)" in tb), (True, True, True))
bgp = read("background.py")
check("windows: a plain backdrop, not the picture", ("def window_color(bg: dict) -> str:" in bgp, ":root.lumen-panel[data-lumen-theme=\"custom\"]" in bgp,
                                                     'rc.contains("lumen-panel")) return;' in read("web/lumen.js")), (True, True, True))

print(f"{count - fails}/{count} passed" + (" FAIL" if fails else ""))
sys.exit(1 if fails else 0)
