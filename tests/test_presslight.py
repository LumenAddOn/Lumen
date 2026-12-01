"""Show what you pressed (presslight.py, web/presslight.js), without Anki: python3 -I test_presslight.py

Checks the hooks it registers, that they change nothing and only pop on the review screen, proceed False, auto
advance, Anki redrawing the answer and the setting being off (no script, no work), the bar's message (only from
the review bar) and what is kept between messages, the label (never the interval), colour and contrast for every theme in lumen.css, where the bubble starts and rests (zoom, a narrowed
bar, a hidden or missing button), the spring and Reduce motion, and the script itself through node.
"""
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


def near(a, b, eps=0.51):
    return abs(a - b) <= eps


# ---------------------------------------------------------------- a fake Anki, just enough
class Hook(list):
    pass


hooks = types.SimpleNamespace(webview_will_set_content=Hook(), reviewer_will_answer_card=Hook(), card_will_show=Hook(),
                              webview_did_receive_js_message=Hook(), profile_did_open=Hook())


class QPoint:
    def __init__(self, x, y):
        self._x, self._y = x, y

    def x(self):
        return self._x

    def y(self):
        return self._y


class FakeWeb:
    def __init__(self, x=0, y=800, w=1300, h=44):
        self.evals = []
        self.geo = (x, y, w, h)
        self.visible = True
        self.zoom = None   # None: no zoomFactor (place() then uses the view's width over the page's)

    def eval(self, js):
        self.evals.append(js)

    def mapTo(self, _mw, p):
        return QPoint(self.geo[0] + p.x(), self.geo[1] + p.y())

    def width(self):
        return self.geo[2]

    def height(self):
        return self.geo[3]

    def isVisible(self):
        return self.visible

    def zoomFactor(self):
        if self.zoom is None:
            raise AttributeError("zoomFactor")
        return self.zoom


class FakeCard:
    pass


class FakeReviewer:
    def __init__(self):
        self.card = FakeCard()
        self.bottom = types.SimpleNamespace(web=FakeWeb())

    asked = 0

    def _answerButtonList(self):   # (runs other add-ons' hooks in Anki: asked for only when needed)
        FakeReviewer.asked += 1
        return ((1, "Nochmal"), (2, "Schwer"), (3, "Gut"), (4, "Einfach"))


cfg = {"press_glow": True}
mw = types.SimpleNamespace(state="review", reviewer=FakeReviewer(), width=lambda: 1300)
aqt = types.ModuleType("aqt")
aqt.gui_hooks = hooks
aqt.mw = mw
sys.modules["aqt"] = aqt
aqt_qt = types.ModuleType("aqt.qt")
aqt_qt.QPoint = QPoint
sys.modules["aqt.qt"] = aqt_qt
aqt_utils = types.ModuleType("aqt.utils")
aqt_utils.tr = types.SimpleNamespace(studying_show_answer=lambda: "Antwort zeigen")
sys.modules["aqt.utils"] = aqt_utils

pkg = types.ModuleType("lumenpkg")
pkg.__path__ = [ROOT]
sys.modules["lumenpkg"] = pkg
util = types.ModuleType("lumenpkg.util")
util.WEB = "/_addons/1234567/web"
util.conf_get = lambda k, d=None: cfg.get(k, d)


def set_conf(**ch):
    cfg.update(ch)
    return dict(cfg)


util.set_conf = set_conf
sys.modules["lumenpkg.util"] = util

spec = importlib.util.spec_from_file_location("lumenpkg.presslight", os.path.join(ROOT, "presslight.py"))
pl = importlib.util.module_from_spec(spec)
sys.modules["lumenpkg.presslight"] = pl
spec.loader.exec_module(pl)

started = []
pl._start = lambda s: started.append(s)   # the Qt layer is checked in real Anki; here, what it's asked to draw

# ---------------------------------------------------------------- registration
pl.setup()
pl.setup()   # idempotent
check("answer hook", hooks.reviewer_will_answer_card, [pl._will_answer])
check("no Show answer hook: only the four answers pop", hooks.card_will_show, [])
check("script hook", hooks.webview_will_set_content, [pl._on_will_set_content])
check("settings hook", hooks.webview_did_receive_js_message, [pl._on_js])
check("profile open hook (moves the answer filter last)", hooks.profile_did_open, [pl._to_end])
other = lambda t, r, c: t   # noqa: E731  (an add-on loaded after Lumen)
hooks.reviewer_will_answer_card.append(other)
pl._to_end()
pl._to_end()
check("the answer filter runs last once a profile is open", hooks.reviewer_will_answer_card, [other, pl._will_answer])
hooks.reviewer_will_answer_card.remove(other)
init = open(os.path.join(ROOT, "__init__.py"), encoding="utf-8").read()
check("__init__ sets it up", "from . import presslight" in init and "presslight.setup()" in init, True)

# ---------------------------------------------------------------- the bar's message
rv = mw.reviewer
web = rv.bottom.web
RBB = type("ReviewerBottomBar", (), {})
BAR = {"vw": 1300, "vh": 44, "dark": False, "reduce": False,
       "pal": {"1": "rgb(229, 72, 77)", "2": "rgb(194, 124, 14)", "3": "rgb(47, 158, 68)", "4": "rgb(10, 132, 255)", "ans": "rgb(10, 132, 255)"},
       "btn": {"1": {"x": 400, "y": 7, "w": 90, "h": 30, "label": "Again"},
               "2": {"x": 500, "y": 7, "w": 90, "h": 30, "label": "Hard"},
               "3": {"x": 600, "y": 7, "w": 90, "h": 30, "label": "Good"},
               "4": {"x": 700, "y": 7, "w": 90, "h": 30, "label": "Easy"}}}


def bar_msg(d):
    return pl.MSG + json.dumps(d)


check("bar: from a card's script is ignored", (pl._on_js((False, None), bar_msg(BAR), type("Reviewer", (), {})()), pl._state["bar"]),
      ((True, None), None))
check("bar: from the review bar", pl._on_js((False, None), bar_msg(BAR), RBB()), (True, None))
check("bar: stored", sorted(pl._state["bar"]["btn"]), ["1", "2", "3", "4"])
check("bar: colours parsed", pl._state["bar"]["pal"]["3"], (47, 158, 68))
pl._on_js((False, None), pl.MSG + "{not json", RBB())
check("bar: junk keeps what it had", sorted(pl._state["bar"]["btn"]), ["1", "2", "3", "4"])
check("parse_bar: junk", [pl.parse_bar(x) for x in ("", "[]", "{}", '{"vw":0,"vh":4}', None, 5)], [None] * 6)
pb = pl.parse_bar({"vw": 800, "vh": 40, "pal": {"9": "red", "3": "nope", "ans": "#fff"},
                   "btn": {"3": {"x": 1, "y": 2, "w": -5, "h": 3, "label": "  Good\n ", "ivl": " 3d "}, "x": {}, "2": {"x": "a"},
                           "1": {"x": float("nan"), "y": 1, "w": 1, "h": 1}}})
check("parse_bar: cleans (and never keeps an interval)", (pb["pal"], pb["btn"]), ({"ans": (255, 255, 255)}, {"3": {"x": 1.0, "y": 2.0, "w": 0.0, "h": 3.0, "label": "Good"}}))
check("parse_bar: long text is cut", len(pl.parse_bar({"vw": 1, "vh": 1, "btn": {"3": {"x": 0, "y": 0, "w": 1, "h": 1, "label": "x" * 200}}})["btn"]["3"]["label"]), 40)
# Show answer is up: the answer buttons aren't in the bar, but their last place is kept while the bar is the same size
ANS = {"vw": 1300, "vh": 44, "pal": BAR["pal"], "btn": {"ans": {"x": 575, "y": 6, "w": 150, "h": 32, "label": "Show Answer"}}}
pl._on_js((False, None), bar_msg(ANS), RBB())
check("merge: Show answer added, the answer buttons kept", sorted(pl._state["bar"]["btn"]), ["1", "2", "3", "4", "ans"])
check("merge: a new place wins", pl.merge_bar(pl.parse_bar(BAR), pl.parse_bar(dict(BAR, btn={"3": dict(BAR["btn"]["3"], x=610)})))["btn"]["3"]["x"], 610.0)
check("merge: hidden stays hidden", pl.merge_bar(pl.parse_bar(BAR), pl.parse_bar(dict(BAR, btn={"3": dict(BAR["btn"]["3"], w=0)})))["btn"]["3"]["w"], 0.0)
check("merge: another width (Explain, the window, zoom) forgets the rest",
      sorted(pl.merge_bar(pl.parse_bar(BAR), pl.parse_bar(dict(ANS, vw=900)))["btn"]), ["ans"])
check("merge: nothing before", pl.merge_bar(None, pl.parse_bar(ANS))["btn"].keys() == {"ans"}, True)
pl._on_js((False, None), bar_msg(BAR), RBB())

# ---------------------------------------------------------------- answers
started.clear()
t = (True, 3)
check("answer: tuple unchanged", pl._will_answer(t, rv, rv.card) is t, True)
check("answer: Good pops", [s["k"] for s in started], ["3"])
s3 = started[0]
check("answer: Good's label only, found", (s3["label"], "ivl" in s3, s3["found"]), ("Good", False, True))
check("answer: the bar named it, so Anki's buttons aren't asked for", FakeReviewer.asked, 0)
check("answer: from the button's centre-top", (s3["cx"], s3["start"]), (645.0, 800 + 7 + pl.EMERGE))
check("answer: rests above the bar", s3["rest"], 800 - pl.REST_ABOVE)
check("answer: its centre rests 22 to 28 px above the bar's top edge", 22 <= 800 - (s3["rest"] - pl.PILL_H / 2) <= 28, True)
started.clear()
for e in (1, 2, 4):
    pl._will_answer((True, e), rv, rv.card)
check("answer: each ease", [(s["k"], s["label"]) for s in started], [("1", "Again"), ("2", "Hard"), ("4", "Easy")])
started.clear()
pl._will_answer((False, 2), rv, rv.card)
check("answer: nothing pops when another add-on has stopped it", started, [])
mw.state = "overview"
pl._will_answer((True, 3), rv, rv.card)
check("not outside the reviewer", started, [])
mw.state = "review"
cfg["press_glow"] = False
pl._will_answer((True, 3), rv, rv.card)
check("off: nothing", started, [])
cfg["press_glow"] = "yes"
pl._will_answer((True, 3), rv, rv.card)
check("bad value: the default (on)", len(started), 1)
cfg["press_glow"] = True
started.clear()
cfg["motion"] = "snappy"
pl._will_answer((True, 3), rv, rv.card)
check("Lumen's motion speed is passed on", started[-1]["speed"], 0.45)
cfg.pop("motion")
started.clear()
web.zoom = 1.0
pl._state["bar"] = pl.merge_bar(pl._state["bar"], pl.parse_bar(BAR))
web.geo = (0, 800, 900, 44)   # Explain has just narrowed the bar; the page hasn't re-reported
pl._will_answer((True, 3), rv, rv.card)
check("answer: the view's zoomFactor maps the button (not the stale width ratio)", started[-1]["cx"], 645.0)
web.geo = (0, 800, 1300, 44)
web.zoom = None
started.clear()


def _on_show_question_timeout():   # the name of Anki's auto advance timer
    return pl._will_answer((True, 3), rv, rv.card)


_on_show_question_timeout()
check("auto advance answering: no bubble", started, [])
check("from_auto_advance: plain call", pl.from_auto_advance(), False)


def _wrapped(n):   # other add-ons' anki.hooks.wrap layers around _answerCard (about 2 frames each)
    if n:
        return (lambda: _wrapped(n - 1))()
    return pl._will_answer((True, 3), rv, rv.card)


def _on_show_answer_timeout_deep():
    return _wrapped(12)


_on_show_answer_timeout_deep.__code__ = _on_show_answer_timeout_deep.__code__.replace(co_name="_on_show_answer_timeout")
_on_show_answer_timeout_deep()
check("auto advance through 12 wrappers: still no bubble", started, [])
rv.bottom = None
mw.bottomWeb = None
check("no bottom bar: no error", (pl._will_answer((True, 3), rv, rv.card), started), ((True, 3), []))
rv.bottom = types.SimpleNamespace(web=web)
web.visible = False
pl._will_answer((True, 3), rv, rv.card)
check("hidden bottom bar: nothing", started, [])
web.visible = True

# ---------------------------------------------------------------- Show answer: no bubble
check("Show answer pops nothing (no hook, no function)", (hasattr(pl, "_will_show"), hooks.card_will_show, started), (False, [], []))

# ---------------------------------------------------------------- where it goes
V = (0, 800, 1300, 44)
st = pl.parse_bar(BAR)
sp = pl.place(3, st, V, 1300)
check("place: Good at 1x", (sp["cx"], sp["start"], sp["rest"], sp["found"]), (645.0, 815.0, 788.0, True))
z = dict(BAR, vw=650, vh=22, btn={"3": {"x": 300, "y": 3.5, "w": 45, "h": 15, "label": "Good"}})
sp = pl.place(3, pl.parse_bar(z), V, 1300)
check("place: zoom 2x (CSS px times the view's width over the page's)", (sp["cx"], sp["start"]), (645.0, 800 + 7 + pl.EMERGE))
sp = pl.place(3, pl.parse_bar(z), V, 1300, zoom=2.0)
check("place: zoom 2x from the view's zoomFactor", (sp["cx"], sp["start"]), (645.0, 800 + 7 + pl.EMERGE))
# the bar view has just narrowed (Explain opening: lumenSlide keeps the buttons where they were on screen) and the
# page hasn't said so yet: the zoom still maps the last report right, the width ratio would not
sp = pl.place(3, st, (0, 800, 900, 44), 1300, zoom=1.0)
check("place: bar narrowed before the page re-reports: still at the button", sp["cx"], 645.0)
check("place: a junk zoom falls back to the widths", [pl.place(3, pl.parse_bar(z), V, 1300, zoom=x)["cx"] for x in (0, -1, float("nan"), "2", True)], [645.0] * 5)
narrow = dict(BAR, vw=900, btn={"3": {"x": 410, "y": 7, "w": 90, "h": 30, "label": "Good"}})
sp = pl.place(3, pl.parse_bar(narrow), (0, 800, 900, 44), 1300)
check("place: Explain open (the bar 900 wide)", sp["cx"], 455.0)
sp = pl.place(3, pl.parse_bar(narrow), (120, 640, 900, 44), 1300)
check("place: the bar offset in the window", (sp["cx"], sp["start"], sp["rest"]), (575.0, 640 + 7 + pl.EMERGE, 640 - pl.REST_ABOVE))
hid = dict(BAR, btn={"3": {"x": 600, "y": 7, "w": 0, "h": 0, "label": "Good"}})
sp = pl.place(3, pl.parse_bar(hid), V, 1300)
check("place: hidden button: the bar's centre, its label and colour", (sp["found"], sp["cx"], sp["label"], sp["fill"]),
      (False, 650.0, "Good", pl.bubble_colours((47, 158, 68))["fill"]))
cmp_ = dict(BAR, vw=1300, btn={"3": {"x": 1190, "y": 4, "w": 60, "h": 24, "label": "Good"}})
sp = pl.place(3, pl.parse_bar(cmp_), V, 1300)
check("place: compact bar (small buttons at the right)", (sp["cx"], sp["start"]), (1220.0, 800 + 4 + pl.EMERGE))
hd = dict(BAR, vw=2600, vh=88, btn={"3": {"x": 1200, "y": 14, "w": 180, "h": 60, "label": "Good"}})
sp = pl.place(3, pl.parse_bar(hd), V, 1300)
check("place: zoom 0.5 (the page twice as wide in CSS px as the view)", (sp["cx"], sp["start"]), (645.0, 800 + 7 + pl.EMERGE))
off = dict(BAR, btn={"3": {"x": 1400, "y": 7, "w": 90, "h": 30, "label": "Good"}})
check("place: a button outside the bar counts as missing", pl.place(3, pl.parse_bar(off), V, 1300)["found"], False)
sp = pl.place(2, None, V, 1300, {2: "Schwer"})
check("place: nothing known: the bar's centre, Anki's label, the light palette", (sp["cx"], sp["label"], sp["fill"]),
      (650.0, "Schwer", pl.bubble_colours(pl.parse_colour(pl.FALLBACK["light"][2]))["fill"]))
check("place: night mode fallback", pl.place(2, None, V, 1300, dark=True)["fill"], pl.bubble_colours(pl.parse_colour(pl.FALLBACK["dark"][2]))["fill"])
check("place: bar says dark", pl.place(4, {"vw": 1300, "vh": 44, "dark": True, "btn": {}, "pal": {}}, V, 1300)["fill"],
      pl.bubble_colours(pl.parse_colour(pl.FALLBACK["dark"][4]))["fill"])
check("place: English when nothing else (Anki's words)", pl.place("ans", None, V, 1300)["label"], "Show Answer")
check("place: junk", [pl.place(x, st, V, 1300) for x in (0, 5, True, "x", None)] + [pl.place(3, st, (0, 0, 0, 0), 1300)], [None] * 6)
check("place: reduce motion carried", pl.place(3, dict(st, reduce=True), V, 1300)["reduce"], True)
check("clamp: inside the window", (pl.clamp_cx(20, 100, 1300), pl.clamp_cx(1290, 100, 1300), pl.clamp_cx(600, 100, 1300), pl.clamp_cx(50, 300, 200)),
      (56.0, 1244.0, 600, 100.0))

# ---------------------------------------------------------------- colour and contrast, every theme in lumen.css
check("parse_colour", [pl.parse_colour(x) for x in ("#0a84ff", "#fff", "rgb(1, 2, 3)", "rgba(1,2,3,.5)", "color(srgb 1 0 0.5)", "rgb(1 2 3 / 50%)", "red", "", None, "#12")],
      [(10, 132, 255), (255, 255, 255), (1, 2, 3), (1, 2, 3), (255, 0, 128), (1, 2, 3), None, None, None, None])
check("contrast: black on white", round(pl.contrast((0, 0, 0), (255, 255, 255)), 1), 21.0)
css = open(os.path.join(ROOT, "web", "lumen.css"), encoding="utf-8").read()
colours = set()
for v in ("again", "hard", "good", "easy", "accent"):
    colours |= set(re.findall(r"--l-%s:\s*(#[0-9a-fA-F]{3,8})" % v, css))
check("lumen.css palettes found", len(colours) >= 15, True)
worst = 99.0
for c in sorted(colours | {v for p in pl.FALLBACK.values() for v in p.values()}):
    bc = pl.bubble_colours(c)
    c1 = pl.contrast(bc["ink"], bc["fill"])
    worst = min(worst, c1)
    if c1 < pl.MIN_CONTRAST:
        check(f"label contrast on {c}", round(c1, 2), f">= {pl.MIN_CONTRAST}")
    k = max(abs(a - b) for a, b in zip(bc["fill"], pl.parse_colour(c)))
    if k > 0.3 * 255:
        check(f"{c} stays itself", k, "<= 30%")
print(f"note: worst label contrast {worst:.2f} over {len(colours)} theme colours")
check("contrast: room above WCAG AA (4.5) for how the screen renders it", pl.MIN_CONTRAST >= 4.8 and worst >= 4.8, True)
check("light Good: white on a deeper green", (pl.bubble_colours("#2f9e44")["ink"], pl.bubble_colours("#2f9e44")["fill"] != (47, 158, 68)), ((255, 255, 255), True))
check("Hard (amber) and dark themes' bright colours take dark ink",
      [pl.bubble_colours(c)["dark_ink"] for c in ("#c27c0e", "#f0b429", "#4cc26b", "#5aa9ff", "#fcc419")], [True] * 5)
check("a colour that already reads keeps itself", pl.bubble_colours("#c2255c")["fill"], (194, 37, 92))
check("junk colour: still a pill", pl.bubble_colours("nope")["ink"] in (pl.INK_LIGHT, pl.INK_DARK), True)

# ---------------------------------------------------------------- the motion
f0 = pl.frame(0.0)
check("first frame: out of the button, small, already visible", (f0["scale"], f0["p"], f0["opacity"] >= 0.3, f0["done"]), (0.6, 0.0, True, False))
ts = [i / 100 for i in range(0, 120)]
fr = [pl.frame(x) for x in ts]
check("spring: no overshoot, never goes back down", all(0 <= a["p"] <= 1 and a["p"] <= b["p"] + 1e-12 for a, b in zip(fr, fr[1:])), True)
check("spring: there by the hold", pl.frame(pl.HOLD)["p"] > 0.995 and pl.frame(pl.HOLD)["scale"] > 0.998, True)
check("spring: response about 0.3 s (90% by 0.3 s)", 0.85 < pl.spring(0.3) < 0.99, True)
check("fully opaque while it holds", pl.frame(0.3)["opacity"], 1.0)
check("whole thing 0.8 to 1.0 s", 0.8 <= pl.duration() <= 1.0, True)
check("done at the end, not before", (pl.frame(pl.duration() - 0.02)["done"], pl.frame(pl.duration())["done"]), (False, True))
check("fading: drifts up a few px more", (pl.frame(pl.HOLD)["drift"], round(pl.frame(pl.duration())["drift"], 3)), (0.0, float(pl.DRIFT)))
check("opacity: once fading only goes down", all(a["opacity"] >= b["opacity"] - 1e-12 for a, b in zip(fr[50:], fr[51:])), True)
s3 = pl.place(3, st, V, 1300)
check("bottom: starts in the button, rests above the bar, drifts higher", (pl.bottom_y(s3, pl.frame(0)), pl.bottom_y(s3, pl.frame(0.45)) < 789,
                                                                          round(pl.bottom_y(s3, pl.frame(pl.duration())), 3)), (815.0, True, 782.0))
# a newer press: the older bubble starts fading now, from where it is (nothing jumps)
a, b = pl.frame(0.2), pl.frame(0.2, t_out=0.2)
check("interrupted: no jump at the moment it's told to fade", (a["opacity"], a["p"], a["drift"]) == (b["opacity"], b["p"], b["drift"]), True)
check("interrupted: gone sooner", pl.frame(0.55, t_out=0.2)["done"] and not pl.frame(0.55)["done"], True)
# Reduce motion: a fade in place
r = [pl.frame(x, reduce=True) for x in ts]
check("reduce: never scales or moves", all(x["scale"] == 1 and x["p"] == 1 and x["drift"] == 0 for x in r), True)
check("reduce: fades in quickly", (r[0]["opacity"], pl.frame(0.12, reduce=True)["opacity"]), (0.0, 1.0))
check("reduce: about as long", 0.7 <= pl.duration(True) <= 1.0, True)
sr = pl.place(3, dict(st, reduce=True), V, 1300)
check("reduce: at the resting spot from the start", pl.bottom_y(sr, pl.frame(0, reduce=True)), sr["rest"])
check("clock: first frame at 0, then real time", (pl.advance(0.0, None, 5.0), round(pl.advance(0.1, 5.0, 5.016), 3)), (0.0, 0.116))
check("clock: a long stall moves it on one step at most (it never vanishes mid-way)", round(pl.advance(0.2, 5.0, 5.6), 3), 0.3)
check("clock: never backwards", pl.advance(0.2, 5.0, 4.0), 0.2)
check("speed: the bubble is up 0.8 s at every motion speed", [round(pl.duration(r, sp_), 3) for r in (False, True) for sp_ in (1.0, 0.7, 0.45)], [0.8] * 6)
check("speed: snappy only quickens the rise a little, never by half",
      (pl.frame(0.15, speed=0.45)["p"] > pl.frame(0.15)["p"], 0.6 < pl.stretch(0.45) < 1, pl.stretch(None), pl.stretch(True)), (True, True, 1.0, 1.0))
check("speed: the fade is the same at every speed", round(pl.frame(0.65, speed=0.45)["opacity"], 6), round(pl.frame(0.65)["opacity"], 6))

# ---------------------------------------------------------------- the frame timer stops on an error (a view already gone)
class _T:
    def __init__(self, *a):
        self.active = False
        self.timeout = types.SimpleNamespace(connect=lambda f: None)

    def setInterval(self, *_):
        pass

    def setTimerType(self, *_):
        pass

    def start(self):
        self.active = True

    def stop(self):
        self.active = False

    def isActive(self):
        return self.active

    def elapsed(self):
        return 0


aqt_qt.QElapsedTimer = aqt_qt.QTimer = _T
aqt_qt.Qt = types.SimpleNamespace(TimerType=types.SimpleNamespace(PreciseTimer=0))
lay = pl._Layer()


class _Gone:
    hidden = 0

    def update(self):
        raise RuntimeError("wrapped C/C++ object has been deleted")

    def hide(self):
        _Gone.hidden += 1
        raise RuntimeError("wrapped C/C++ object has been deleted")


g = _Gone()
g.bubble = {"spec": {"reduce": False}, "t": 0.0, "last": None, "t_out": pl.HOLD, "fr": None}
lay.live = [g]
lay.timer.start()
lay.tick()
check("tick: an error stops the timer and drops the bubbles (no error every 16 ms)", (lay.timer.isActive(), lay.live, _Gone.hidden), (False, [], 1))
for n in ("QElapsedTimer", "QTimer", "Qt"):
    delattr(aqt_qt, n)

# ---------------------------------------------------------------- the script goes on the review bar only, and only while on
for name, want in (("ReviewerBottomBar", ["/_addons/1234567/web/presslight.js"]), ("BottomBar", []), ("Reviewer", []),
                   ("DeckBrowserBottomBar", []), ("OverviewBottomBar", [])):
    wc = types.SimpleNamespace(js=[])
    pl._on_will_set_content(wc, type(name, (), {})())
    check(f"script on {name}", wc.js, want)
cfg["press_glow"] = False
wc = types.SimpleNamespace(js=[])
pl._on_will_set_content(wc, RBB())
check("off: no script on the bar at all", wc.js, [])
saved = pl._state["bar"]
pl._state["bar"] = None
pl._on_js((False, None), bar_msg(BAR), RBB())
check("off: the bar's message is ignored", pl._state["bar"], None)
pl._state["bar"] = saved
cfg["press_glow"] = True

# ---------------------------------------------------------------- settings
ProfileWindow = type("ProfileWindow", (), {})
Reviewer = type("Reviewer", (), {})
check("get", pl._on_js((False, None), "lumen:presslight:get", None), (True, True))
check("get from anywhere (read only)", pl._on_js((False, None), "lumen:presslight:get", Reviewer()), (True, True))
writes = []
_sc = util.set_conf
util.set_conf = lambda **ch: (writes.append(ch), _sc(**ch))[1]
check("a card's script can't change it", pl._on_js((False, None), "lumen:presslight:set:0", Reviewer()), (True, True))
check("...or from no page", pl._on_js((False, None), "lumen:presslight:set:0", None), (True, True))
check("...or from the review bar", pl._on_js((False, None), "lumen:presslight:set:0", RBB()), (True, True))
check("...and nothing was written", (cfg["press_glow"], writes), (True, []))
check("set on when already on: no write", (pl._on_js((False, None), "lumen:presslight:set:1", ProfileWindow()), writes), ((True, True), []))
web.evals.clear()
check("set off", pl._on_js((False, None), "lumen:presslight:set:0", ProfileWindow()), (True, False))
check("saved", cfg["press_glow"], False)
check("off: the review bar's page stops and what it said is dropped", (web.evals, pl._state["bar"]), (["window.lumenPressBar&&lumenPressBar(false);"], None))
check("set on", pl._on_js((False, None), "lumen:presslight:set:1", ProfileWindow()), (True, True))
check("on: the review bar's page starts (loading the script if needed)", "lumenPressBar(true)" in web.evals[-1] and '"/_addons/1234567/web/presslight.js"' in web.evals[-1], True)
check("two writes, one each", writes, [{"press_glow": False}, {"press_glow": True}])
util.set_conf = _sc
mw.state = "overview"
web.evals.clear()
cfg["press_glow"] = True
pl._on_js((False, None), "lumen:presslight:set:0", ProfileWindow())
pl._on_js((False, None), "lumen:presslight:set:1", ProfileWindow())
check("not reviewing: nothing evaluated in the bar", web.evals, [])
mw.state = "review"
check("the settings page is the Physical remote window", "class PhysicalRemoteWindow" in open(os.path.join(ROOT, "remote_window.py"), encoding="utf-8").read()
      and "set_bridge_command(self.on_bridge, self)" in open(os.path.join(ROOT, "remote_window.py"), encoding="utf-8").read(), True)
PRW = type("PhysicalRemoteWindow", (), {})
check("...and it may change it", (pl._on_js((False, None), "lumen:presslight:set:0", PRW()), cfg["press_glow"]), ((True, False), False))
check("...and back", (pl._on_js((False, None), "lumen:presslight:set:1", PRW()), cfg["press_glow"]), ((True, True), True))
check("others pass", pl._on_js((False, None), "lumen:remote:view", None), (False, None))
# both switches follow every change: the open settings pages are told
check("js_switch", (pl.js_switch(True).count("checked=true"), '"rm-pg","pressglow"' in pl.js_switch(False), "checked=false" in pl.js_switch(False)), (1, True, True))


class FakeTop:
    def __init__(self):
        self.web = FakeWeb()

    def isVisible(self):
        return True


PW, RW, Other = (type(n, (FakeTop,), {}) for n in ("ProfileWindow", "PhysicalRemoteWindow", "Browser"))
tops = [PW(), RW(), Other()]
aqt_qt.QApplication = types.SimpleNamespace(topLevelWidgets=lambda: tops)
pl._on_js((False, None), "lumen:presslight:set:0", PW())
check("set: both settings pages show it, nothing else is touched", [t.web.evals for t in tops],
      [[pl.js_switch(False)], [pl.js_switch(False)], []])
pl._on_js((False, None), "lumen:presslight:set:1", RW())
check("...and back", [len(t.web.evals) for t in tops], [2, 2, 0])
del aqt_qt.QApplication

# ---------------------------------------------------------------- config and copy
conf_json = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
check("config default on (same key as before)", conf_json.get("press_glow"), True)
check("enabled default", (pl.enabled({}), pl.enabled(None), pl.enabled({"press_glow": False})), (True, True, False))
md = open(os.path.join(ROOT, "config.md"), encoding="utf-8").read()
line = md.split("- `press_glow`:")[1].split("\n")[0] if "- `press_glow`:" in md else ""
check("config.md describes the bubble (label only, both places)", ("bubble" in line, "interval" in line, "While you study" in line, "Physical remote" in line),
      (True, False, True, True))
rs = open(os.path.join(ROOT, "web", "remote_setup.js"), encoding="utf-8").read()
check("toggle in the Physical remote window", ("rm-pg" in rs, "lumen:presslight:get" in rs, "lumen:presslight:set:" in rs), (True, True, True))
check("toggle's words", '"Show what you pressed", "A small bubble pops up from the button.")' in rs, True)
pj = open(os.path.join(ROOT, "web", "profile.js"), encoding="utf-8").read()
study = pj.split('SEC("customize", "study"')[1].split("${SEC(")[0]
check("Customize > While you study: the same switch, the same words",
      'SW("pressglow", d.pressGlow, "Show what you pressed", "A small bubble pops up from the button.")' in study, True)
check("Customize: it sets it through presslight.py (not the profile save)", '"lumen:presslight:set:" + (v ? "1" : "0")' in pj, True)
pp = open(os.path.join(ROOT, "profile.py"), encoding="utf-8").read()
check("profile.py: the page starts with the real value", '"pressGlow": presslight.enabled(c)' in pp, True)
ch = open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read()
check("CHANGELOG: the bubble, not the glow", ("See what you pressed" in ch, "The button you press lights up" in ch), (True, False))

# ---------------------------------------------------------------- ease -> colour, against lumen.css
for ease, var in ((1, "--l-again"), (2, "--l-hard"), (3, "--l-good"), (4, "--l-easy")):
    m = re.search(r'button\[data-ease="%d"\]\s*\{\s*color:\s*var\((--l-[a-z]+)\)' % ease, css)
    check(f"ease {ease} colour", (pl.EASE_VARS[ease], m and m.group(1)), (var, var))
m = re.search(r"#ansbut[^{]*\{[^}]*background:\s*var\((--l-[a-z]+)\)", css)
check("Show answer colour", (pl.EASE_VARS["ans"], m and m.group(1)), ("--l-accent", "--l-accent"))
for mode in ("light", "dark"):
    for ease, var in ((1, "again"), (2, "hard"), (3, "good"), (4, "easy")):
        check(f"fallback {mode} {var} is Lumen's", pl.FALLBACK[mode][ease].lower() in [x.lower() for x in re.findall(r"--l-%s:\s*(#[0-9a-fA-F]{6})" % var, css)], True)

# ---------------------------------------------------------------- the script, through node
js = open(os.path.join(ROOT, "web", "presslight.js"), encoding="utf-8").read()
check("the old glow is gone (no frozen copy, no halo, no idle copies)", any(x in js for x in ("cloneNode", "lumen-presslight", "requestIdleCallback", "box-shadow")), False)
check("only sends when something changed", "if (s === last) return;" in js, True)
check("at most one message per GAP_MS while the buttons keep moving", "const GAP_MS = 50;" in js, True)
node = shutil.which("node")
if node:
    for f in ("web/presslight.js", "web/remote_setup.js"):
        r = subprocess.run([node, "--check", os.path.join(ROOT, f)], capture_output=True, text=True)
        check(f"node --check {f}", (r.returncode, r.stderr.strip()), (0, ""))
    r = subprocess.run([node, os.path.join(ROOT, "tests", "js", "presslight.test.cjs")], capture_output=True, text=True)
    try:
        out = json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:  # noqa: BLE001
        out = {"ok": False, "fails": [r.stdout[-500:], r.stderr[-500:]], "facts": {}}
    check("presslight.js in node", (out["ok"], out["fails"]), (True, []))
    facts = out.get("facts") or {}
    check("JS colour map = Python's", {str(k): v for k, v in pl.EASE_VARS.items()}, facts.get("vars"))
    check("JS fallback colours = Python's", {m: {str(k): v for k, v in p.items()} for m, p in pl.FALLBACK.items()}, facts.get("fallback"))
    check("JS message prefix = Python's", facts.get("msg"), pl.MSG)
    snap = facts.get("snapshot")
    ps = pl.parse_bar(snap) if snap else None
    check("what the page sends, Python reads", ps and (ps["btn"]["3"]["label"], ps["pal"]["3"]), ("Good", (47, 158, 68)))
    check("...never the interval", "3d" in json.dumps(snap), False)
else:
    print("note: node not installed, presslight.js checks skipped")

# ---------------------------------------------------------------- house rules
for f in ("presslight.py", "web/presslight.js", "tests/js/presslight.test.cjs", "tests/test_presslight.py", "config.md", "web/remote_setup.js",
          "web/profile.js", "profile.py", "CHANGELOG.md"):
    s = open(os.path.join(ROOT, f), encoding="utf-8").read()
    check(f"no em or en dash in {f}", (chr(0x2014) in s, chr(0x2013) in s), (False, False))
src = open(os.path.join(ROOT, "presslight.py"), encoding="utf-8").read()
check("future annotations", "from __future__ import annotations" in src, True)
check("no top-level Anki or Qt import", any(line.startswith(("import aqt", "from aqt", "import anki", "from anki", "from PyQt", "import PyQt"))
                                            for line in src.splitlines()), False)
check("POOL lets quick presses finish their fade (5 at 80 ms apart)", pl.POOL >= 5, True)
check("no native window for the bubble (Mac)", any(x in src for x in ("WA_NativeWindow", "WA_TranslucentBackground", "Qt.WindowType.")), False)
check("the bubble never takes the mouse or focus", ("WA_TransparentForMouseEvents, True" in src, "FocusPolicy.NoFocus" in src), (True, True))

print(f"{count - fails}/{count} checks passed" + (f", {fails} FAIL" if fails else ""))
sys.exit(1 if fails else 0)
