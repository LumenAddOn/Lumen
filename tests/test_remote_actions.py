"""The remote action table (remote_actions.py), without Anki: python3 -I test_remote_actions.py

decide() is checked against a truth table written out by hand from the spec (every action, every
screen, every source); run(), perform() and context() are checked with a fake Anki, including each
version gate with the attribute present and missing.
"""
import importlib.util
import os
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


# ---------------------------------------------------------------- a fake Anki, just enough
class Calls(list):
    def __call__(self, *a):
        self.append(a)


log = Calls()


class FakeWeb:
    def __init__(self):
        self.focused = 0

    def eval(self, js):
        log("eval", js)

    def setFocus(self):
        self.focused += 1
        log("focus")


class FakeCard:
    def __init__(self, cid):
        self.id = cid


class FakeReviewer:
    def __init__(self):
        self.state = "question"
        self.card = FakeCard(111)

    def _linkHandler(self, url):
        log("link", url)

    def _showAnswer(self):
        log("_showAnswer")

    def _answerCard(self, ease):
        log("_answerCard", ease)

    def replayAudio(self):
        log("replay")

    def on_pause_audio(self):
        log("pause_audio")

    def on_seek_backward(self):
        log("seek", -5)

    def on_seek_forward(self):
        log("seek", 5)

    def toggle_mark_on_current_note(self):
        log("mark")

    def set_flag_on_current_card(self, flag):
        log("flag", flag)


class Undo:
    def __init__(self, can):
        self.can_undo = can


class FakeMW:
    def __init__(self):
        self.state = "review"
        self.reviewer = FakeReviewer()
        self.overview = object()
        self.deckBrowser = object()
        self.web = FakeWeb()
        self.can = True

    def undo(self):
        log("undo")

    def undo_actions_info(self):
        return Undo(self.can)

    def moveToState(self, state):
        log("move", state)


class QApp:
    modal = None
    active = None
    focus = None

    @classmethod
    def activeModalWidget(cls):
        return cls.modal

    @classmethod
    def activeWindow(cls):
        return cls.active

    @classmethod
    def focusWidget(cls):
        return cls.focus


mw = FakeMW()
aqt = types.ModuleType("aqt")
aqt.mw = mw
aqt.gui_hooks = None
sys.modules["aqt"] = aqt
sys.modules["aqt.qt"] = types.SimpleNamespace(QApplication=QApp)
sys.modules["aqt.utils"] = types.SimpleNamespace(tooltip=lambda text, **kw: log("tooltip", text))
sys.modules["aqt.sound"] = types.SimpleNamespace(av_player=types.SimpleNamespace(
    toggle_pause=lambda: log("av_toggle"), seek_relative=lambda s: log("av_seek", s)))
sys.modules["aqt.operations"] = types.ModuleType("aqt.operations")
sys.modules["aqt.operations.collection"] = types.SimpleNamespace(undo=lambda parent: log("op_undo"))

pkg = types.ModuleType("lumen")
pkg.__path__ = []
sys.modules["lumen"] = pkg
celebrate = types.SimpleNamespace(_held=set(), _run={"id": 1})
sys.modules["lumen.celebrate"] = celebrate
takebreak = types.SimpleNamespace(_win=None)
sys.modules["lumen.takebreak"] = takebreak
sidebar = types.SimpleNamespace(_dock=None)
sys.modules["lumen.sidebar"] = sidebar


class Pomo:
    focus = False

    def focusing(self):
        return self.focus

    def pause(self):
        log("pomo_pause")


pomodoro = types.SimpleNamespace(pomo=Pomo())
sys.modules["lumen.pomodoro"] = pomodoro
CONF = {}
sys.modules["lumen.util"] = types.SimpleNamespace(conf_get=lambda k, d=None: CONF.get(k, d))

spec = importlib.util.spec_from_file_location("lumen.remote_actions", ROOT + "/remote_actions.py")
ra = importlib.util.module_from_spec(spec)
sys.modules["lumen.remote_actions"] = ra
spec.loader.exec_module(ra)

ALL = list(ra.ACTIONS)
REMOTE = ("key", "pad", "mouse", "wheel")

# ---------------------------------------------------------------- the action list itself
check("17 actions", len(ra.ACTIONS), 17)
check("action ids", ALL, ["next", "show_answer", "again", "hard", "good", "easy", "undo", "back",
                          "replay_audio", "pause_audio", "seek_back", "seek_forward", "scroll_down",
                          "scroll_up", "mark", "flag", "start"])
check("labels", (ra.ACTIONS["back"], ra.ACTIONS["seek_back"], ra.ACTIONS["flag"]), ("Back / Close", "Back 5 s", "Flag red"))
check("sources", ra.SOURCES, ("key", "pad", "mouse", "wheel", "phone"))
for a in ("bury", "suspend", "delete", "edit"):
    check(f"not offered: {a}", a in ra.ACTIONS, False)
for label in list(ra.ACTIONS.values()) + list(ra.HINTS.values()) + [open(ROOT + "/remote_actions.py", encoding="utf-8").read()]:
    if chr(0x2014) in label or chr(0x2013) in label:
        check("no em or en dashes", label[:40], "")


def ctx(**kw):
    c = ra.blank_context()
    c.update(kw)
    return c


# ---------------------------------------------------------------- the truth table, by hand
IGN = lambda why: ("ignore", why)
NOT = IGN("not_now")
TOOLS = {"replay_audio": ("replay_audio", None), "pause_audio": ("pause_audio", None),
         "seek_back": ("seek", -5), "seek_forward": ("seek", 5), "scroll_down": ("scroll", 1),
         "scroll_up": ("scroll", -1), "mark": ("mark", None), "flag": ("flag", 1)}

SCREENS = {
    "review question": ctx(state="review", side="question", cid=111, can_undo=True),
    "review answer": ctx(state="review", side="answer", cid=111, can_undo=True),
    "review between cards": ctx(state="review", side=None, cid=None, can_undo=True),
    "review, nothing to undo": ctx(state="review", side="answer", cid=111, can_undo=False),
    "review, Pomodoro focus": ctx(state="review", side="question", cid=111, focusing=True),
    "study page": ctx(state="overview"),
    "deck list": ctx(state="deckBrowser"),
    "startup": ctx(state="startup"),
    "profile manager": ctx(state="profileManager"),
    "finale": ctx(state="overview", finale=True),
    "finale, games on": ctx(state="overview", finale=True, finale_games=True),
    "game over deck list": ctx(state="deckBrowser", game=True),
    "game over review": ctx(state="review", side="answer", cid=111, game=True),
    "finale and game loading": ctx(state="overview", finale=True, game=True),
    "chat open in review": ctx(state="review", side="answer", cid=111, popup=True),
    "chat open on study page": ctx(state="overview", popup=True),
    "typing in review (not a text key)": ctx(state="review", side="question", cid=111, typing=True),
    "typing on study page": ctx(state="overview", typing=True),
    "modal over review": ctx(state="review", side="answer", cid=111, modal=True),
    "modal over finale": ctx(state="overview", finale=True, modal=True),
}


def expect(screen, action):
    """What the spec says, written out per screen."""
    if screen in ("review question", "review, Pomodoro focus", "typing in review (not a text key)"):
        if action == "back":
            if screen.startswith("typing"):
                return ("back", "typing")
            return ("back", "review_timer" if "Pomodoro" in screen else "review")
        if action in ("next", "show_answer", "good"):
            return ("show_answer", None)
        if action == "undo":
            return ("undo", None)
        if action in TOOLS:
            return TOOLS[action]
        return NOT   # again, hard, easy, start
    if screen in ("review answer", "review, nothing to undo", "chat open in review"):
        if action == "back":
            return ("back", "popup") if screen.startswith("chat") else ("back", "review")
        if action == "undo":
            return IGN("cant_undo") if "nothing" in screen else ("undo", None)
        if action in ("next", "good"):
            return ("answer", 3)
        if action in ("again", "hard", "easy"):
            return ("answer", {"again": 1, "hard": 2, "easy": 4}[action])
        if action in TOOLS:
            return TOOLS[action]
        return NOT   # show_answer, start
    if screen == "review between cards":
        if action in ("next", "show_answer", "again", "hard", "good", "easy", "mark", "flag"):
            return IGN("busy")
        if action == "back":
            return ("back", "review")
        if action == "undo":
            return ("undo", None)
        if action in TOOLS:
            return TOOLS[action]
        return NOT
    if screen in ("study page", "chat open on study page", "typing on study page"):
        if action in ("next", "show_answer", "start"):
            return ("start", None)
        if action == "back":
            return {"study page": ("back", "overview"), "chat open on study page": ("back", "popup"),
                    "typing on study page": ("back", "typing")}[screen]
        return NOT
    if screen in ("deck list", "startup", "profile manager"):
        return NOT
    if screen.startswith("finale"):
        if screen == "finale, games on" and action in ("next", "good"):
            return ("finale", "games")
        if action in ("next", "good", "show_answer", "again", "hard", "easy", "undo", "back"):
            return ("finale", "decks")
        return NOT
    if screen.startswith("game"):
        return ("back", "game") if action in ("again", "undo", "back") else ("hint", "game_open")
    if screen.startswith("modal"):
        return IGN("modal")
    raise AssertionError(screen)


for screen, c in SCREENS.items():
    for action in ALL:
        want = expect(screen, action)
        for source in ra.SOURCES:
            check(f"{screen} / {action} / {source}", ra.decide(action, source, c), want)

# rule 1: paused ignores every remote, never the phone
for screen, c in SCREENS.items():
    p = dict(c, paused=True)
    for action in ALL:
        for source in REMOTE:
            check(f"paused {screen} / {action} / {source}", ra.decide(action, source, p), IGN("paused"))
        want = IGN("modal") if c["modal"] else expect(screen, action)
        check(f"paused {screen} / {action} / phone", ra.decide(action, "phone", p), want)

# rule 2: modal wins over everything but pause, for the phone too
for action in ALL:
    for source in ra.SOURCES:
        check(f"modal + typing / {action} / {source}",
              ra.decide(action, source, ctx(state="review", side="answer", modal=True, typing=True, text_key=True)),
              IGN("modal"))
check("paused before modal", ra.decide("next", "key", ctx(state="review", modal=True, paused=True)), IGN("paused"))

# rule 3: a text key while typing reaches the field; only for keys
for screen in ("review question", "review answer", "study page", "game over review", "finale", "chat open in review"):
    c = dict(SCREENS[screen], typing=True, text_key=True)
    for action in ALL:
        check(f"text key while typing, {screen} / {action}", ra.decide(action, "key", c), IGN("typing"))
        for source in ("pad", "mouse", "wheel", "phone"):
            # text_key only means something for keys
            got = ra.decide(action, source, c)
            check(f"non-key while typing, {screen} / {action} / {source}", got[1] != "typing" or got[0] != "ignore", True)
check("text key but not typing", ra.decide("next", "key", ctx(state="review", side="question", text_key=True)),
      ("show_answer", None))
# Clozle: typing inside an open game; Back from a controller still closes the game, a typed letter doesn't
check("typing in a game: pad back closes it", ra.decide("back", "pad", ctx(state="deckBrowser", game=True, typing=True)), ("back", "game"))
check("typing in a game: text key left alone", ra.decide("again", "key", ctx(state="deckBrowser", game=True, typing=True, text_key=True)), IGN("typing"))
check("typing beats popup for Back", ra.decide("back", "pad", ctx(state="review", side="answer", typing=True, popup=True)), ("back", "typing"))

# rule 4: the phone's card id
R = ctx(state="review", side="answer", cid=111)
check("phone: right card answers", ra.decide("good", "phone", R, 111), ("answer", 3))
check("phone: stale card refused", ra.decide("good", "phone", R, 222), IGN("stale_card"))
check("phone: stale on question side", ra.decide("show_answer", "phone", ctx(state="review", side="question", cid=5), 6), IGN("stale_card"))
check("phone: card gone to study page", ra.decide("again", "phone", ctx(state="overview"), 111), IGN("stale_card"))
check("phone: card gone to finale", ra.decide("good", "phone", ctx(state="overview", finale=True), 111), IGN("stale_card"))
check("phone: game over the card", ra.decide("good", "phone", dict(R, game=True), 111), IGN("stale_card"))
check("phone: between cards", ra.decide("good", "phone", ctx(state="review", side=None, cid=None), 111), IGN("stale_card"))
check("phone: undo has no card check", ra.decide("undo", "phone", R, 222), ("undo", None))
check("phone: back has no card check", ra.decide("back", "phone", R, 222), ("back", "review"))
check("phone: replay has no card check", ra.decide("replay_audio", "phone", R, 222), ("replay_audio", None))
check("phone: cid 0 is a real id", ra.decide("good", "phone", ctx(state="review", side="answer", cid=0), 0), ("answer", 3))
check("modal before stale", ra.decide("good", "phone", dict(R, modal=True), 222), IGN("modal"))
for action in ra.CARD_ACTIONS:
    check(f"stale {action}", ra.decide(action, "phone", R, 999), IGN("stale_card"))

# junk in
check("unknown action", ra.decide("bury", "key", R), IGN("unknown"))
check("unknown source", ra.decide("next", "keyboard", R), IGN("unknown"))
check("empty context", ra.decide("next", "key", {}), NOT)
check("unknown review side", ra.decide("good", "key", ctx(state="review", side="transition")), IGN("busy"))
check("undo unknown (old Anki) is allowed", ra.decide("undo", "key", ctx(state="review", can_undo=None)), ("undo", None))
check("every reason is listed", all(expect(s, a)[1] in ra.REASONS for s in SCREENS for a in ALL
                                    if expect(s, a)[0] == "ignore"), True)
check("every hint has words", all(expect(s, a)[1] in ra.HINTS for s in SCREENS for a in ALL
                                  if expect(s, a)[0] == "hint"), True)
check("decide leaves ctx alone", (lambda c: (ra.decide("good", "key", c), c)[1])(ctx(state="review")), ctx(state="review"))

# ---------------------------------------------------------------- phone commands
check("phone answer 1", ra.phone_action("answer", 1), "again")
check("phone answer 4", ra.phone_action("answer", 4), "easy")
check("phone answer 0", ra.phone_action("answer", 0), None)
check("phone answer 5", ra.phone_action("answer", 5), None)
check("phone answer True", ra.phone_action("answer", True), None)
check("phone answer '3'", ra.phone_action("answer", "3"), None)
check("phone answer none", ra.phone_action("answer"), None)
check("phone pause is back", ra.phone_action("pause"), "back")
check("phone start", ra.phone_action("start"), "start")
check("phone show", ra.phone_action("show_answer"), "show_answer")
check("phone replay", ra.phone_action("replay_audio"), "replay_audio")
check("phone undo", ra.phone_action("undo"), "undo")
check("phone back", ra.phone_action("back"), "back")
check("phone: nothing else", [ra.phone_action(c) for c in ("mark", "flag", "next", "bury", "settings", "")], [None] * 6)
check("phone actions exist", all(a in ra.ACTIONS for a in ra.PHONE_CMDS.values()), True)
check("phone why", [ra.phone_why(w) for w in ("", "stale_card", "modal", "busy", "paused", "game_open", "cant_undo", "debounce")],
      ["", "stale_card", "modal", "busy", "not_now", "not_now", "not_now", "not_now"])

# ---------------------------------------------------------------- debounce and dedupe
now = [100.0]
clock = lambda: now[0]
d = ra.Debounce(0.25, clock)
check("first press", d.allow("key:PgDown"), True)
now[0] += 0.1
check("double within 250 ms", d.allow("key:PgDown"), False)
check("another input is separate", d.allow("pad:0"), True)
now[0] += 0.149
check("still inside the window (from the first press)", d.allow("key:PgDown"), False)
now[0] += 0.002
check("after 250 ms", d.allow("key:PgDown"), True)
now[0] += 0.25
check("exactly 250 ms later", d.allow("key:PgDown"), True)
for i in range(300):
    d.allow(f"k{i}")
now[0] += 1
check("long-idle inputs forgotten", d.allow("k1") and len(d._last) <= 300, True)

dd = ra.Dedupe(60, clock)
check("new command", dd.get("a"), None)
dd.put("a", {"ok": True})
now[0] += 59
check("repeat within 60 s", dd.get("a"), {"ok": True})
now[0] += 1.5
check("repeat after 60 s", dd.get("a"), None)
dd2 = ra.Dedupe(60, clock, cap=10)
for i in range(30):
    dd2.put(str(i), i)
check("dedupe stays small", len(dd2._seen) <= 10, True)
check("newest kept", dd2.get("29"), 29)

# ---------------------------------------------------------------- flags
heard = []
ra.subscribe(lambda: heard.append(1))
ra.note("finale", True)
ra.note("finale", True)
check("listener hears changes only", len(heard), 1)
ra.note("paused", True)
ra.reset_page_flags()
check("page reset keeps paused", ra.flags(), {"typing": False, "finale": False, "game": False, "popup": False, "paused": True})
check("reset heard", len(heard), 3)
ra.reset_page_flags()
check("no change, nothing heard", len(heard), 3)


def bad():
    raise RuntimeError("x")


ra.subscribe(bad)
ra.note("paused", False)
check("a bad listener doesn't stop others", len(heard), 4)
ra.unsubscribe(bad)
try:
    ra.note("nonsense", True)
    check("unknown flag raises", False, True)
except ValueError:
    check("unknown flag raises", True, True)

check("js flag message", ra._on_js(False, "lumen:remote:flag:game:1", mw.reviewer), (True, None))
check("js flag set", ra.flags()["game"], True)
ra._on_js(False, "lumen:remote:flag:game:0", mw.overview)
check("js flag cleared", ra.flags()["game"], False)
check("js: paused can't be set from a page", (ra._on_js(False, "lumen:remote:flag:paused:1", mw.reviewer), ra.flags()["paused"]), ((True, None), False))
check("js: other page ignored", (ra._on_js(False, "lumen:remote:flag:game:1", object()), ra.flags()["game"]), ((True, None), False))
check("js: not ours", ra._on_js("prev", "lumen:game:open", mw.reviewer), "prev")

# ---------------------------------------------------------------- context() with a fake Anki
c = ra.context()
check("context review question", (c["state"], c["side"], c["cid"]), ("review", "question", 111))
check("context has every key", set(c) == set(ra.blank_context()), True)
check("context nothing open", (c["typing"], c["finale"], c["game"], c["modal"], c["paused"], c["popup"]), (False,) * 6)
check("context can undo", c["can_undo"], True)
mw.reviewer.state = "transition"
mw.reviewer.card = None
c = ra.context()
check("context between cards", (c["side"], c["cid"]), (None, None))
mw.reviewer.state, mw.reviewer.card = "answer", FakeCard(111)
celebrate._held = {"finale"}
check("finale from celebrate's held keys", ra.context()["finale"], True)
celebrate._held = {"game"}
check("game from celebrate's held keys", (ra.context()["game"], ra.context()["finale"]), (True, False))
celebrate.paused_for = lambda: frozenset({"finale"})
check("paused_for() preferred", (ra.context()["finale"], ra.context()["game"]), (True, False))
del celebrate.paused_for
celebrate._held = set()
QApp.modal = object()
check("modal dialog", ra.context()["modal"], True)
QApp.modal = None
QApp.active = object()
check("another window in front", ra.context()["modal"], True)
QApp.active = mw
check("main window in front", ra.context()["modal"], False)
QApp.active = None
check("Anki in the background is fine", ra.context()["modal"], False)


class Win:
    def __init__(self, vis):
        self.vis = vis

    def isVisible(self):
        return self.vis


takebreak._win = Win(True)
check("Schedule window open", ra.context()["modal"], True)
takebreak._win = Win(False)
check("Schedule window hidden", ra.context()["modal"], False)
takebreak._win = None


class Dock:
    def __init__(self, child):
        self.child = child

    def isVisible(self):
        return True

    def isAncestorOf(self, w):
        return w is self.child


field = object()
sidebar._dock = Dock(field)
QApp.focus = field
check("focus in the side panel is typing", ra.context()["typing"], True)
QApp.focus = object()
check("focus elsewhere", ra.context()["typing"], False)
sidebar._dock, QApp.focus = None, None
mw.can = False
check("nothing to undo", ra.context()["can_undo"], False)
mw.can = True
saved = FakeMW.undo_actions_info
del FakeMW.undo_actions_info
check("old Anki without undo_actions_info", ra.context()["can_undo"], None)
FakeMW.undo_actions_info = saved
pomodoro.pomo.focus = True
check("Pomodoro focus", ra.context()["focusing"], True)
pomodoro.pomo.focus = False
CONF["remote"] = {"finale_games": True}
check("finale_games from config", ra.context()["finale_games"], True)
CONF.clear()
check("finale_games off by default", ra.context()["finale_games"], False)
mw.state = "overview"
c = ra.context()
check("study page has no side or card", (c["state"], c["side"], c["cid"]), ("overview", None, None))
mw.state = "review"


# ---------------------------------------------------------------- run() and perform() through a fake Anki
def fresh():
    del log[:]
    ra._debounce.clear()
    ra._dedupe.clear()
    ra._hinted.clear()
    for f in ra.FLAGS:
        ra._flags[f] = False


def go(action, source="pad", **kw):
    fresh()
    out = ra.run(action, source, **kw)
    return out, [x for x in log]


mw.state, mw.reviewer.state = "review", "question"
out, calls = go("next")
check("next on question: Anki's Show Answer link", calls, [("link", "ans")])
check("run result", (out["ok"], out["why"], out["verb"]), (True, "", "show_answer"))
check("run returns state", out["state"]["state"], "review")
check("run state has no text_key", "text_key" in out["state"], False)
mw.reviewer.state = "answer"
for action, ease in (("again", 1), ("hard", 2), ("good", 3), ("easy", 4), ("next", 3)):
    out, calls = go(action)
    check(f"{action}: Anki's answer button link", calls, [("link", f"ease{ease}")])

# version gate: no _linkHandler, the private fallbacks
saved = FakeReviewer._linkHandler
del FakeReviewer._linkHandler
mw.reviewer.state = "question"
check("fallback show answer", go("show_answer")[1], [("_showAnswer",)])
mw.reviewer.state = "answer"
check("fallback answer", go("hard")[1], [("_answerCard", 2)])
FakeReviewer._linkHandler = saved

check("undo", go("undo")[1], [("undo",)])
saved = FakeMW.undo
del FakeMW.undo
check("undo fallback", go("undo")[1], [("op_undo",)])
FakeMW.undo = saved
mw.can = False
out, calls = go("undo")
check("nothing to undo: not run", (out["ok"], out["why"], calls), (False, "cant_undo", []))
mw.can = True
check("replay", go("replay_audio")[1], [("replay",)])
check("pause audio", go("pause_audio")[1], [("pause_audio",)])
check("seek back", go("seek_back")[1], [("seek", -5)])
check("seek forward", go("seek_forward")[1], [("seek", 5)])
saved = (FakeReviewer.on_pause_audio, FakeReviewer.on_seek_backward, FakeReviewer.on_seek_forward)
del FakeReviewer.on_pause_audio, FakeReviewer.on_seek_backward, FakeReviewer.on_seek_forward
check("pause audio fallback", go("pause_audio")[1], [("av_toggle",)])
check("seek fallback", go("seek_back")[1], [("av_seek", -5)])
FakeReviewer.on_pause_audio, FakeReviewer.on_seek_backward, FakeReviewer.on_seek_forward = saved
check("mark", go("mark")[1], [("mark",)])
check("flag red", go("flag")[1], [("flag", 1)])
out, calls = go("scroll_down")
check("scroll down", ("scrollBy" in calls[0][1] and "(1);" in calls[0][1] and "reduce" in calls[0][1]), True)
out, calls = go("scroll_up")
check("scroll up", calls[0][1].endswith("(-1);"), True)
check("back from review", go("back")[1], [("move", "overview")])
pomodoro.pomo.focus = True
check("back during a Pomodoro pauses the timer first", go("back")[1], [("pomo_pause",), ("move", "overview")])
pomodoro.pomo.focus = False

mw.state = "overview"
out, calls = go("next")
check("start studying", (out["verb"], "lumenStartStudy" in calls[0][1], "pycmd('study')" in calls[0][1]), ("start", True, True))
check("back from study page", go("back")[1], [("move", "deckBrowser")])
celebrate._held = {"finale"}
out, calls = go("good")
check("finale skip to decks", (calls[0][1].startswith("window.__lumenFinaleSkip"), calls[-1]), (True, ("move", "deckBrowser")))
CONF["remote"] = {"finale_games": True}
out, calls = go("good")
check("finale to games", (out["verb"], "__lumenFinaleSkip(true)" in calls[0][1], len(calls)), ("finale", True, 1))
out, calls = go("again")
check("finale Again still skips to decks with games on", calls[-1], ("move", "deckBrowser"))
CONF.clear()
celebrate._held = set()

mw.state = "deckBrowser"
celebrate._held = {"game"}
out, calls = go("back")
check("close game", calls, [("eval", "window.__lumenGameClose && window.__lumenGameClose();")])
out, calls = go("next")
check("game hint once", (out["ok"], out["why"], calls[0][0]), (False, "game_open", "tooltip"))
out2 = ra.run("good", "pad")
check("game hint not repeated", len([x for x in log if x[0] == "tooltip"]), 1)
celebrate._run["id"] = 2
ra.run("good", "pad")
check("next game gets the hint again", len([x for x in log if x[0] == "tooltip"]), 2)
out, calls = go("next", "phone")
check("phone gets no tooltip", (out["why"], calls), ("game_open", []))
celebrate._held = set()

# typing: blur first, then act; Back just leaves the field
mw.state, mw.reviewer.state = "review", "question"
fresh()
ra._flags["typing"] = True
ra.run("next", "pad")
check("typing: blur then show answer", [c[0] for c in log], ["eval", "focus", "link"])
check("typing: the blur", "blur()" in log[0][1], True)
fresh()
ra._flags["typing"] = True
ra.run("next", "key", text_key=True)
check("typing: text key does nothing", log, [])
fresh()
ra._flags["typing"] = True
ra.run("back", "pad")
check("typing: back leaves the field", ([c[0] for c in log], "__lumenRemoteBack" in log[0][1], "Escape" in log[0][1]),
      (["eval", "eval", "focus"], True, True))
fresh()
ra._flags["popup"] = True
ra.run("back", "mouse")
check("popup: back closes it", ([c[0] for c in log], "__lumenRemoteBack" in log[0][1]), (["eval"], True))

# paused and modal through run
fresh()
ra._flags["paused"] = True
check("paused remote", (ra.run("next", "key")["why"], log), ("paused", []))
check("paused, phone still works", ra.run("next", "phone")["ok"], True)
fresh()
QApp.modal = object()
check("modal: nothing runs", (ra.run("next", "phone")["why"], log), ("modal", []))
QApp.modal = None

# debounce through run
fresh()
mw.reviewer.state = "question"
a = ra.run("next", "key", input_id="key:PgDown")
b = ra.run("next", "key", input_id="key:PgDown")
check("debounce: second press ignored", (a["ok"], b["ok"], b["why"], len([x for x in log if x[0] == "link"])), (True, False, "debounce", 1))
c2 = ra.run("next", "key", input_id="key:Right")
check("debounce is per input", c2["ok"], True)

# phone dedupe and stale card through run
fresh()
mw.reviewer.state = "answer"
a = ra.run("good", "phone", 111, cmd_id="c1")
b = ra.run("good", "phone", 111, cmd_id="c1")
check("dedupe: one answer", len([x for x in log if x[0] == "link"]), 1)
check("dedupe: same result", b is a, True)
fresh()
out = ra.run("good", "phone", 222, cmd_id="c2")
check("stale card through run", (out["ok"], out["why"], log), (False, "stale_card", []))

# a failure inside Anki is reported, never raised
fresh()


def boom(self, url):
    raise RuntimeError("closed")


FakeReviewer._linkHandler = boom
out = ra.run("good", "pad")
check("Anki error: busy, no raise", (out["ok"], out["why"]), (False, "busy"))
FakeReviewer._linkHandler = saved

# the module imports without Anki and with Python 3.9 syntax rules
src = open(ROOT + "/remote_actions.py", encoding="utf-8").read()
check("future annotations", "from __future__ import annotations" in src, True)
check("no match statement", any(line.lstrip().startswith("match ") for line in src.splitlines()), False)
check("no top-level Anki import", any(line.startswith(("import aqt", "from aqt", "import anki", "from anki"))
                                      for line in src.splitlines()), False)
check("no MCP imports", "mcp" in src.lower(), False)
check("no onMark or setFlag", ("onMark" in src, "setFlag(" in src), (False, False))

print(f"{count - fails}/{count} checks passed" + (f", {fails} FAIL" if fails else ""))
sys.exit(1 if fails else 0)
