"""Remote buttons without Anki: python3 -I tests/test_remotes.py

- remote_keys.py (pure): key names, Anki's keys per version, global-key refusal, conflict messages,
  presets, config validation, the wheel gate, other add-ons.
- remote_input.py against a fake Anki: shortcuts hook (same-key replacement, no ambiguous pairs, nothing
  when off or paused, the study page only takes its actions), typing and game keys switching off, the
  bridge (main-window messages vs settings messages), saving settings.
- remote_actions.decide(): every action x screen x source, against an expectation written from the spec.
- web/remote.js (node, when installed): controller edge detection and the stick threshold.
- Every new or changed file: no em or en dashes; Python 3.9 rules.
"""
import importlib.util
import json
import os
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


# ---------------------------------------------------------------- a fake Anki, just enough
log = []


class Hooks(list):
    def __call__(self, *a):
        for f in list(self):
            f(*a)


class GuiHooks:
    def __init__(self):
        for n in ("state_shortcuts_will_change", "webview_will_set_content", "webview_did_receive_js_message",
                  "reviewer_did_show_question", "reviewer_did_show_answer", "state_did_change", "profile_will_close",
                  "main_window_did_init", "webview_did_inject_style_into_page"):
            setattr(self, n, Hooks())


class QKeySequence:
    class SequenceFormat:
        PortableText = 1

    def __init__(self, key):
        self.code = key.code if isinstance(key, QKeySequence) else rk_normalize(key)

    def toString(self, _fmt=None):
        return self.code


class Signal:
    def __init__(self):
        self.slots = []

    def connect(self, f):
        self.slots.append(f)

    def disconnect(self):
        self.slots = []

    def emit(self):
        for f in list(self.slots):
            f()


class QShortcut:
    def __init__(self, key, fn):
        self._key, self._name, self._on = QKeySequence(key), "", True
        self.activated = Signal()
        self.activated.connect(fn)

    def key(self):
        return self._key

    def objectName(self):
        return self._name

    def setObjectName(self, n):
        self._name = n

    def isEnabled(self):
        return self._on

    def setEnabled(self, on):
        self._on = bool(on)


_later = []


class QTimer:
    @staticmethod
    def singleShot(_ms, fn):
        _later.append(fn)   # runs when the event loop gets a turn (flush())


def flush():
    while _later:
        _later.pop(0)()


class Web:
    def __init__(self):
        self.evals = []

    def eval(self, js):
        self.evals.append(js)


class FakeReviewer:
    state = "question"
    card = None

    def _shortcutKeys(self):
        # Anki's own (a few), as tuples of key and callback
        return [("e", lambda: log.append("edit")), (" ", lambda: log.append("space")), ("1", lambda: log.append("ease1")),
                ("u", lambda: log.append("undo")), ("Page Down", lambda: log.append("other-addon-pgdown"))]


class FakeOverview:
    def _shortcutKeys(self):
        return [("o", lambda: log.append("opts")), ("u", lambda: log.append("unbury"))]


class FakePM:
    def spacebar_rates_card(self):
        return True

    def get_answer_key(self, ease):
        return str(ease)


class Mgr:
    rows = [("1898790263", "Contanki")]

    def allAddons(self):
        return [r[0] for r in self.rows] + ["lumen"]

    def isEnabled(self, d):
        return True

    def addonName(self, d):
        return dict(self.rows).get(d, d)


class FakeMW:
    def __init__(self):
        self.state = "review"
        self.reviewer = FakeReviewer()
        self.overview = FakeOverview()
        self.deckBrowser = object()
        self.web = Web()
        self.stateShortcuts = []
        self.pm = FakePM()
        self.addonManager = Mgr()
        self.extra = []   # window-wide shortcuts (other add-ons)

    def setStateShortcuts(self, shortcuts):
        gui_hooks.state_shortcuts_will_change(self.state, shortcuts)
        # Anki's _normalize_shortcuts: one per key, the last one wins
        d = {}
        for k, fn in shortcuts:
            d[QKeySequence(k).toString()] = fn
        self.stateShortcuts = [QShortcut(k, fn) for k, fn in d.items()]
        flush()

    def clearStateShortcuts(self):
        self.stateShortcuts = []

    def findChildren(self, kind):
        return list(self.stateShortcuts) + self.extra if kind is QShortcut else []


gui_hooks = GuiHooks()
mw = FakeMW()
aqt = types.ModuleType("aqt")
aqt.mw, aqt.gui_hooks = mw, gui_hooks
sys.modules["aqt"] = aqt


class QAction:
    pass


ACTIVE = {"w": None}   # QApplication.activeWindow()
sys.modules["aqt.qt"] = types.SimpleNamespace(QKeySequence=QKeySequence, QTimer=QTimer, QShortcut=QShortcut,
                                              QAction=QAction, QApplication=types.SimpleNamespace(
                                                  activeModalWidget=lambda: None, activeWindow=lambda: ACTIVE["w"],
                                                  focusWidget=lambda: None))
sys.modules["aqt.utils"] = types.SimpleNamespace(tooltip=lambda *a, **k: log.append(("tooltip",) + a))
pkg = types.ModuleType("lumen")
pkg.__path__ = []
sys.modules["lumen"] = pkg
CONF = {}


def set_conf(**kw):
    CONF.update(json.loads(json.dumps(kw)))


sys.modules["lumen.util"] = types.SimpleNamespace(conf_get=lambda k, d=None: CONF.get(k, d), set_conf=set_conf,
                                                  WEB="/_addons/lumen/web")
celebrate = types.SimpleNamespace(_held=set(), _run={"id": 1}, paused_for=lambda: frozenset(celebrate._held))
sys.modules["lumen.celebrate"] = celebrate
chooser_changes = []
sys.modules["lumen.remote_chooser"] = types.SimpleNamespace(changed=lambda: chooser_changes.append(1))
anki_utils = types.SimpleNamespace(point_version=lambda: 260904)
sys.modules["anki"] = types.ModuleType("anki")
sys.modules["anki.utils"] = anki_utils


def load(name):
    spec = importlib.util.spec_from_file_location("lumen." + name, os.path.join(ROOT, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["lumen." + name] = mod
    spec.loader.exec_module(mod)
    return mod


ra = load("remote_actions")
rk = load("remote_keys")
rk_normalize = rk.normalize
ri = load("remote_input")

# ================================================================ remote_keys: names
for a, b in [("PgDown", "PgDown"), ("Page Down", "PgDown"), ("Next", "PgDown"), ("page down", "PgDown"),
             ("PgUp", "PgUp"), ("Prior", "PgUp"), ("e", "E"), ("E", "E"), ("shift+v", "Shift+V"), (" ", "Space"),
             ("Space", "Space"), ("Return", "Return"), ("Enter", "Enter"), ("F13", "F13"), ("f24", "F24"),
             ("Escape", "Esc"), ("Delete", "Del"), ("Ctrl+Delete", "Ctrl+Del"), ("Ctrl+Alt+i", "Ctrl+Alt+I"),
             ("shift+ctrl+meta+alt+x", "Meta+Ctrl+Alt+Shift+X"), ("Num+1", "Num+1"), ("keypad+1", "Num+1"),
             ("Media Play", "Media Play"), ("media next", "Media Next"), ("Volume Up", "Volume Up"),
             ("Toggle Media Play/Pause", "Toggle Media Play/Pause"), (".", "."), ("*", "*"), ("Ctrl++", "Ctrl++"),
             ("/", "/"), ("", ""), (None, ""), ("Bogus Key", ""), ("Ctrl+", ""), ("\t", ""), (7, "")]:
    check(f"normalize {a!r}", rk.normalize(a), b)
check("PgDown, Page Down and Next are one key", len({rk.normalize(x) for x in ("PgDown", "Page Down", "Next")}), 1)
check("keypad 1 is not main 1", rk.normalize("Num+1") != rk.normalize("1"), True)
check("modifiers count", rk.normalize("Ctrl+E") != rk.normalize("E"), True)
for code, lab in [("PgDown", "Page Down"), ("Right", "Right arrow"), ("Return", "Enter"), ("Num+1", "Keypad 1"),
                  ("Shift+V", "Shift+V"), ("Media Next", "Next track"), ("Volume Up", "Volume Up"), ("F13", "F13")]:
    check(f"label {code}", rk.label(code), lab)
check("pad label", rk.input_label({"kind": "pad", "code": "0"}), "Bottom button")
check("pad labels say where, not a letter", [rk.input_label({"kind": "pad", "code": str(i)}) for i in range(4)],
      ["Bottom button", "Right button", "Left button", "Top button"])
check("pad 17", rk.input_label({"kind": "pad", "code": "17"}), "Controller button 17")
check("pad 32 is a controller's own first button", rk.input_label({"kind": "pad", "code": "32"}), "Button 1")
check("pad 63 kept", rk.valid_input({"kind": "pad", "code": "63"}), {"kind": "pad", "code": "63", "label": "Button 32"})
check("pad 64 dropped", rk.valid_input({"kind": "pad", "code": "64"}), None)
check("pad label 12", rk.input_label({"kind": "pad", "code": "12"}), "D-pad up")
check("pad label unknown", rk.input_label({"kind": "pad", "code": "30"}), "Controller button 30")
check("mouse label", rk.input_label({"kind": "mouse", "code": "back"}), "Mouse back")
check("wheel label", rk.input_label({"kind": "wheel", "code": "down"}), "Wheel down")

# typing and game keys
for code, text, game in [("G", True, True), ("1", True, True), (".", True, True), ("Space", True, True),
                         ("Return", True, True), ("Left", True, True), ("PgDown", True, False), ("PgUp", True, False),
                         ("Home", True, False), ("Tab", True, False), ("Backspace", True, True), ("Shift+G", True, True),
                         ("Num+1", True, True), ("F13", False, False), ("F24", False, False), ("Media Next", False, False),
                         ("Volume Up", False, False), ("Ctrl+G", False, False), ("Alt+Left", False, False)]:
    check(f"text key {code}", rk.is_text_key(code), text)
    check(f"game key {code}", rk.is_game_key(code), game)

# ================================================================ Anki's keys
old, new = rk.review_keys(231001), rk.review_keys(260904)
check("Shift+A only on newer Anki", ("Shift+A" in old, "Shift+A" in new), (False, True))
check("5 6 7 on 23.10 and newer", all(k in old and k in new for k in "567"), True)
check("5 6 7 not before 23.10", any(k in rk.review_keys(230600) for k in "567"), False)
check("review: E edits", new["E"], "edit the card")
check("review: answer keys", (new["1"], new["4"]), ("answer Again", "answer Easy"))
custom = rk.review_keys(260904, {1: "j", 2: "k", 3: "l", 4: ";"})
check("custom answer keys", (custom.get("J"), custom.get("L")), ("answer Again", "answer Good"))
check("mac delete", "Ctrl+Backspace" in rk.review_keys(260904, mac=True), True)
for g in ("D", "S", "A", "B", "T", "Shift+T", "Y", "/", "F", "F1"):
    check(f"global key {g}", g in rk.GLOBAL_KEYS, True)
check("no global key is a review key name clash with letters we bind", set(rk.GLOBAL_KEYS) & {"G", "J", "H", "I", "K", "M", "O"}, set())


# ================================================================ may it be a remote button?
def K(code):
    return {"kind": "key", "code": code, "label": rk.label(code)}


def verdict(inp, action, bindings=(), **kw):
    v = rk.check(inp, action, list(bindings), 260904, None, kw.pop("platform", "linux"), kw.pop("live", None))
    return v["verdict"], v["msg"]


check("refuse B", verdict(K("B"), "next"),
      ("refuse", "Anki uses **B** to open Browse everywhere, so Lumen can't use it. Choose another button."))
for g in rk.GLOBAL_KEYS:
    check(f"refuse global {g}", verdict(K(g), "again")[0], "refuse")
check("refuse slash", verdict(K("/"), "next")[1].startswith("Anki uses **/** to open Study Deck"), True)
check("refuse F1", verdict(K("F1"), "next")[1].startswith("Anki uses **F1** to open the guide"), True)
check("refuse Esc", verdict(K("Esc"), "next")[0], "refuse")
check("refuse Tab", verdict(K("Tab"), "next")[0], "refuse")
check("refuse Ctrl+K", verdict(K("Ctrl+K"), "next")[0], "refuse")
check("refuse live", verdict(K("F9"), "next", live={"F9": "Card Fixer"})[1],
      "**F9** already does something everywhere in Anki (Card Fixer), so Lumen can't use it. Choose another button.")
check("same Space next", verdict(K("Space"), "next"),
      ("same", "Anki already uses **Space** for this, so there's nothing to set up."))
check("same Return show_answer", verdict(K("Return"), "show_answer")[0], "same")
check("same 3 good", verdict(K("3"), "good")[0], "same")
check("same U undo", verdict(K("U"), "undo")[0], "same")
check("same R replay", verdict(K("R"), "replay_audio")[0], "same")
check("confirm E", verdict(K("E"), "again"),
      ("confirm", "Anki uses **E** to edit the card while you review. Use it for **Again** anyway?"))
check("confirm 1 for good", verdict(K("1"), "good"),
      ("confirm", "Anki uses **1** to answer Again while you review. Use it for **Good** anyway?"))
check("confirm Space for again", verdict(K("Space"), "again")[0], "confirm")
check("confirm letter G", verdict(K("G"), "next"),
      ("confirm", "**G** is a key you might type. While you review, Lumen will use it for **Next** instead. Use it anyway?"))
check("confirm C on study page", verdict(K("C"), "start")[0], "confirm")
check("C for again: fine (not on the study page)", verdict(K("C"), "again")[0], "confirm")   # (a letter)
check("ok PgDown", verdict(K("PgDown"), "next"), ("ok", ""))
check("ok F13", verdict(K("F13"), "again"), ("ok", ""))
check("ok pad", verdict({"kind": "pad", "code": "0"}, "next"), ("ok", ""))
clicker = rk.preset_bindings("clicker")
check("move", verdict(K("PgDown"), "again", clicker),
      ("move", "**Page Down** is already **Next**. Use it for **Again** instead?"))
check("same binding", verdict(K("PgDown"), "next", clicker)[0], "same")
check("move pad", verdict({"kind": "pad", "code": "0"}, "again", rk.preset_bindings("gamepad"))[0], "move")
v = rk.check(K("Volume Up"), "next", [], 260904, None, "mac")
check("volume notes on mac", v["notes"], ["macOS usually keeps media and volume keys for itself, so they may not reach Anki.",
                                          "Your computer's volume will also change."])
check("volume note elsewhere", rk.check(K("Volume Up"), "next", [], 0, None, "win")["notes"],
      ["Your computer's volume will also change."])
check("media note only on mac", rk.check(K("Media Next"), "next", [], 0, None, "linux")["notes"], [])

# ================================================================ presets
for pid in rk.PRESET_ORDER:
    pb = rk.preset_bindings(pid, "win")
    for b in pb:
        check(f"{pid}: action known", b["action"] in ra.ACTIONS, True)
        if b["input"]["kind"] == "key":
            check(f"{pid}: no global key {b['input']['code']}", b["input"]["code"] in rk.GLOBAL_KEYS, False)
            check(f"{pid}: normalized {b['input']['code']}", rk.normalize(b["input"]["code"]), b["input"]["code"])
    check(f"{pid}: validates unchanged", rk.validate({"bindings": pb})["bindings"], pb)
    check(f"{pid}: one action per input", len({(b['input']['kind'], b['input']['code']) for b in pb}), len(pb))
check("8BitDo takes exactly I, O and M", sorted(k for k, _w in rk.affected_anki_keys(rk.preset_bindings("8bitdo"), 260904)),
      ["I", "M", "O"])
check("8BitDo asks first", rk.PRESETS["8bitdo"].get("confirm"), True)
check("8BitDo has no D-pad keys", {"C", "D"} & {b["input"]["code"] for b in rk.preset_bindings("8bitdo")}, set())
check("clicker", [(b["input"]["code"], b["action"]) for b in clicker],
      [("PgDown", "next"), ("PgUp", "again"), ("Right", "next"), ("Left", "undo"), (".", "back")])
check("clicker takes no Anki review key", rk.affected_anki_keys(clicker, 260904), [])
check("shutter only on Windows", (len(rk.preset_bindings("shutter", "win")), len(rk.preset_bindings("shutter", "mac"))), (1, 0))
check("controller preset turns controllers on", rk.PRESETS["gamepad"].get("gamepad"), True)
check("controller preset", {b["input"]["code"]: b["action"] for b in rk.preset_bindings("gamepad")},
      {"0": "next", "1": "again", "2": "hard", "3": "easy", "4": "undo", "5": "replay_audio", "9": "pause_audio",
       "12": "scroll_up", "13": "scroll_down", "8": "back"})
check("something else is empty", rk.preset_bindings("other"), [])
check("unknown preset", rk.preset_bindings("nope"), [])

# ================================================================ config
check("defaults", rk.validate(None), rk.DEFAULTS)
check("pad_v kept", [rk.validate({"pad_v": v})["pad_v"] for v in (0, 2, 3, -1, True, "2", 1.5)], [0, 2, 3, 0, 0, 0, 0])

# ---- controller buttons saved before 1.1.2 (raw numbers) move once: remote_keys.migrate_pads
PRO2_CODES = [1, 0, 34, 3, 2, 37, 4, 5, 6, 7, 8, 9, 16, 10, 11] + list(range(47, 64))
OWN_CODES = list(range(32, 64))
XPAD_CODES = [0, 1, 2, 3, 4, 5, 8, 9, 16, 10, 11] + list(range(43, 64))
pads_of = lambda c: [(b["input"]["code"], b["action"]) for b in c["bindings"] if b["input"]["kind"] == "pad"]
old = rk.validate({"enabled": True, "gamepad": True, "bindings": rk.preset_bindings("gamepad")})
m = rk.migrate_pads(old, "8bitdo", PRO2_CODES)
check("migrate: the usual buttons, untouched, take their new meaning (8BitDo D-input)", (pads_of(m), m["pad_v"]), (pads_of(old), 2))
taught = rk.validate({"enabled": True, "gamepad": True, "bindings": [
    rk.binding("pad", "1", "next"), rk.binding("pad", "0", "again"), rk.binding("pad", "4", "hard"),
    rk.binding("pad", "3", "easy"), rk.binding("pad", "6", "undo"), rk.binding("key", "PgDown", "next")]})
m = rk.migrate_pads(taught, "8bitdo", PRO2_CODES)
check("migrate: buttons you taught stay on the same physical button (B bottom Next, A right Again, Y left Hard, L1 Undo)",
      pads_of(m), [("0", "next"), ("1", "again"), ("2", "hard"), ("3", "easy"), ("4", "undo")])
guide = rk.validate({"bindings": [rk.binding("pad", c, a) for c, a in (("0", "next"), ("1", "again"), ("4", "hard"), ("3", "easy"), ("6", "undo"))]})
m = rk.migrate_pads(guide, "8bitdo", PRO2_CODES)
check("migrate: 1.1.1's Set up taught A Next and B Again (same numbers as the preset): A stays Next, B stays Again",
      pads_of(m), [("1", "next"), ("0", "again"), ("2", "hard"), ("3", "easy"), ("4", "undo")])
easy_b = rk.validate({"bindings": [b if b["input"]["code"] != "1" else rk.binding("pad", "1", "easy") for b in rk.preset_bindings("gamepad")]})
m = rk.migrate_pads(easy_b, "8bitdo", PRO2_CODES)
check("migrate: B taught Easy takes the bottom; the usual Next it pushed off goes back to A, not away",
      (("0", "easy") in pads_of(m), ("1", "next") in pads_of(m)), (True, True))
check("migrate: made-up codes from a card's script change nothing", rk.migrate_pads(old, "own", [-1] * 32), old)
check("migrate: keys untouched", [b["input"]["code"] for b in rk.migrate_pads(taught, "8bitdo", PRO2_CODES)["bindings"]
                                    if b["input"]["kind"] == "key"], ["PgDown"])
mixed = rk.validate({"bindings": rk.preset_bindings("gamepad") + [rk.binding("pad", "14", "mark")]})
m = rk.migrate_pads(mixed, "8bitdo", PRO2_CODES)
check("migrate: a taught R3 (raw 14) moves to 11; on a clash yours wins", ("11", "mark") in pads_of(m), True)
m = rk.migrate_pads(old, "own", OWN_CODES)
check("migrate: a controller Lumen doesn't know keeps every button where it was",
      pads_of(m), [("32", "next"), ("33", "again"), ("34", "hard"), ("35", "easy"), ("36", "undo"), ("37", "replay_audio"),
                   ("41", "pause_audio"), ("44", "scroll_up"), ("45", "scroll_down"), ("40", "back"), ("12", "scroll_up"), ("13", "scroll_down")])
m = rk.migrate_pads(rk.validate({"bindings": [rk.binding("pad", "7", "pause_audio"), rk.binding("pad", "9", "next")]}), "xinput", XPAD_CODES)
check("migrate: xpad: a taught Start (raw 7) stays on Start (9); a taught L3 (raw 9) on L3 (10)", pads_of(m), [("9", "pause_audio"), ("10", "next")])
m = rk.migrate_pads(taught, "standard", list(range(32)))
check("migrate: standard: nothing moves, marked done", (pads_of(m), m["pad_v"]), (pads_of(taught), 2))
for bad in (("8bitdo", [1, 2]), ("8bitdo", None), ("8bitdo", ["1"] * 32), ("weird", OWN_CODES), ("own", [99] * 32), ("own", [True] * 32)):
    check(f"migrate: bad input {str(bad[0])} {str(bad[1])[:12]} changes nothing", rk.migrate_pads(taught, *bad), taught)
done = dict(taught, pad_v=2)
check("migrate: once only", rk.migrate_pads(done, "8bitdo", PRO2_CODES), rk.validate(done))
check("defaults off", (rk.DEFAULTS["enabled"], rk.DEFAULTS["gamepad"], rk.DEFAULTS["wheel"]), (False, False, False))
bad = {"enabled": "yes", "preset": "bogus", "gamepad": 1, "bindings": [
    {"input": {"kind": "laser", "code": "x"}, "action": "next"},
    {"input": {"kind": "key", "code": "Page Down"}, "action": "nope"},
    {"input": {"kind": "key", "code": "page down"}, "action": "next"},
    {"input": {"kind": "key", "code": "PgDown"}, "action": "again"},   # same input again: the first wins
    {"input": {"kind": "key", "code": "B"}, "action": "again"},        # a global key is never kept
    {"input": {"kind": "key", "code": "Esc"}, "action": "back"},
    {"input": {"kind": "pad", "code": True}, "action": "next"},
    {"input": {"kind": "pad", "code": "3"}, "action": "easy"},
    {"input": {"kind": "pad", "code": "99"}, "action": "easy"},
    {"input": {"kind": "mouse", "code": "left"}, "action": "next"},
    {"input": {"kind": "mouse", "code": "back"}, "action": "undo"},
    {"input": {"kind": "wheel", "code": "up"}, "action": "undo"},
    "junk", {"action": "next"}]}
cl = rk.validate(bad)
check("bad: flags", (cl["enabled"], cl["preset"], cl["gamepad"]), (False, "", True))
check("bad: bindings kept", [(b["input"]["kind"], b["input"]["code"], b["action"]) for b in cl["bindings"]],
      [("key", "PgDown", "next"), ("pad", "3", "easy"), ("mouse", "back", "undo"), ("wheel", "up", "undo")])
check("labels filled", cl["bindings"][0]["input"]["label"], "Page Down")
many = {"bindings": [{"input": {"kind": "key", "code": f"F{n}"}, "action": "next"} for n in range(2, 35)]}
check("at most 24", len(rk.validate(many)["bindings"]), 24)
check("bindings not a list", rk.validate({"bindings": "x"})["bindings"], [])
cfg_c = rk.validate({"enabled": True, "preset": "clicker", "bindings": clicker + rk.preset_bindings("gamepad")})
check("study page takes its actions, and the ones that skip or close", rk.key_bindings(cfg_c, "overview"),
      [("PgDown", "next"), ("PgUp", "again"), ("Right", "next"), ("Left", "undo"), (".", "back")])
check("key_live: study page Again only while open", (rk.key_live("PgUp", "again", "overview"),
      rk.key_live("PgUp", "again", "overview", finale=True), rk.key_live("PgUp", "again", "overview", game=True),
      rk.key_live("PgUp", "again", "review")), (False, True, True, True))
check("key_live: typing", (rk.key_live("PgDown", "next", "review", typing=True), rk.key_live("F13", "next", "review", typing=True)), (False, True))
check("key_live: game", (rk.key_live("Left", "undo", "overview", game=True), rk.key_live("PgUp", "again", "overview", game=True)), (False, True))
check("review takes all keys", len(rk.key_bindings(cfg_c, "review")), 5)
check("lookup pad", rk.lookup(cfg_c, "pad", "1"), "again")
check("lookup wheel off", rk.lookup(cfg_c, "wheel", "down"), None)
check("lookup wheel on: down is Next", rk.lookup(dict(cfg_c, wheel=True), "wheel", "down"), "next")
check("lookup wheel up: nothing by default", rk.lookup(dict(cfg_c, wheel=True), "wheel", "up"), None)
check("lookup wheel up assigned", rk.lookup(rk.validate({"wheel": True, "bindings": [
    {"input": {"kind": "wheel", "code": "up"}, "action": "undo"}]}), "wheel", "up"), "undo")

# summaries
check("summary off", rk.summary(rk.validate(None)), "Off")
check("summary clicker", rk.summary(rk.validate({"enabled": True, "preset": "clicker", "bindings": clicker[:3]})), "Clicker · 3 buttons")
check("summary controller", rk.summary(rk.validate({"enabled": True, "gamepad": True, "preset": "gamepad",
                                                    "bindings": rk.preset_bindings("gamepad")})), "Controller on")
check("summary both", rk.summary(rk.validate({"enabled": True, "gamepad": True, "bindings": clicker[:3]})), "3 buttons · controller")
check("summary phone", rk.summary(rk.validate(None), True), "Phone remote on")
check("summary one", rk.summary(rk.validate({"enabled": True, "bindings": clicker[:1]})), "1 button")

# other add-ons
found = rk.detect([("1898790263", "Contanki"), ("x1", "Review Hotmouse"), ("693153301", "x"), ("y", "Customize Keyboard Shortcuts"),
                   ("149004221", "Ankimote"), ("z", "AnJoy"), ("q", "Something")])
check("detect ids", [i for i, _n in found], ["contanki", "hotmouse", "remote_customize", "cks", "anjoy", "ankimote"])
check("detect none", rk.detect([("q", "Image Occlusion"), ("w", "Remote Decks")]), [])
check("contanki note", found[0][1].startswith("Contanki is installed and handles game controllers"), True)


# ================================================================ the wheel
class Clock:
    t = 100.0

    def __call__(self):
        return self.t


clk = Clock()
g = rk.WheelGate(clock=clk)
g.card_shown()
check("no edge known: nothing", g.wheel("down"), False)
clk.t += 1
g.edge(True, True)        # the card fits: top and bottom at once
clk.t += 1
check("first step at the bottom answers", g.wheel("down"), True)


def spin(gate, clock, seconds, step=0.016, momentum_after=None, direction="down"):
    acts = 0
    t0 = clock.t
    while clock.t - t0 < seconds:
        clock.t += step
        mom = momentum_after is not None and clock.t - t0 > momentum_after
        acts += gate.wheel(direction, mom)
    return acts


# a free-spinning wheel for 2 s with new cards showing at once: one answer
g = rk.WheelGate(clock=clk)
g.edge(True, True)
clk.t += 1
acts = 0
t0 = clk.t
while clk.t - t0 < 2:
    clk.t += 0.02
    if g.wheel("down"):
        acts += 1
        g.card_shown()
        g.edge(True, True)   # the next card fits too
check("2 s free spin: exactly one card", acts, 1)
# a trackpad flick: 0.2 s of finger, then 1.8 s of momentum, cards showing at once
g = rk.WheelGate(clock=clk)
g.edge(True, True)
clk.t += 1
acts = 0
t0 = clk.t
while clk.t - t0 < 2:
    clk.t += 0.016
    if g.wheel("down", clk.t - t0 > 0.2):
        acts += 1
        g.card_shown()
        g.edge(True, True)
check("2 s momentum flick: exactly one card", acts, 1)
# still, then a new step: answers again
clk.t += 0.5
check("after a pause: the next step answers", g.wheel("down"), True)
# a long card: scrolling down into the bottom doesn't answer; a fresh step after a pause does
g = rk.WheelGate(clock=clk)
g.card_shown()
g.edge(True, False)
clk.t += 1
check("long card: scroll", g.wheel("down"), False)
clk.t += 0.05
g.edge(False, True)   # reached the bottom mid-gesture
acts = spin(g, clk, 0.8, step=0.03)
check("running into the bottom doesn't answer", acts, 0)
clk.t += 0.4
check("a fresh step at the bottom answers", g.wheel("down"), True)
check("blocked until the next card", g.wheel("down"), False)
clk.t += 0.5
check("still blocked without a new card", g.wheel("down"), False)
g.card_shown()
g.edge(True, True)
clk.t += 0.1
check("new card but wheel not still yet", g.wheel("down"), False)
clk.t += 0.35
check("new card and still: answers", g.wheel("down"), True)
g = rk.WheelGate(clock=clk)
g.edge(True, False)
clk.t += 1
check("up at the top", g.wheel("up"), True)
check("momentum never acts", rk.WheelGate(clock=clk).wheel("down", True), False)

# ================================================================ remote_input with a fake Anki
ri.setup()
ri.setup()   # idempotent
check("hooks once", len(gui_hooks.state_shortcuts_will_change), 1)


def build(state="review"):
    mw.state = state
    obj = mw.reviewer if state == "review" else mw.overview
    mw.setStateShortcuts(obj._shortcutKeys())
    return {sc.key().toString(): sc for sc in mw.stateShortcuts}


def keys_of():
    return sorted(sc.key().toString() for sc in mw.stateShortcuts)


before = build()
check("off: Anki's shortcuts untouched", sorted(before), ["1", "E", "PgDown", "Space", "U"])
CONF["remote"] = {"enabled": True, "preset": "clicker", "bindings": clicker + [
    {"input": {"kind": "key", "code": "E"}, "action": "again"}, {"input": {"kind": "key", "code": "F13"}, "action": "good"}]}
sc = build()
check("on: one shortcut per key (no ambiguous pairs)", len(keys_of()), len(set(keys_of())))
check("on: keys", keys_of(), sorted(["1", "E", "PgDown", "Space", "U", "PgUp", "Right", "Left", ".", "F13"]))
names = {k: s.objectName() for k, s in sc.items()}
check("named lumen-remote", (names["PgDown"], names["E"], names["F13"], names["1"]),
      ("lumen-remote:next", "lumen-remote:again", "lumen-remote:good", ""))
check("replaced recorded", ri._s["replaced"]["review"], {"PgDown": "another add-on's key", "E": "edit the card"})
check("view shows replaces", [b.get("replaces") for b in ri.view()["bindings"] if b["input"]["code"] in ("E", "PgDown")],
      ["another add-on's key", "edit the card"])
calls = []
ra_run = ra.run
ra.run = lambda action, source, cid=None, **kw: calls.append((action, source, kw)) or {"ok": True}
sc["PgDown"].activated.emit()
sc["E"].activated.emit()
check("a key runs its action", calls, [("next", "key", {"input_id": "key:PgDown", "text_key": True}),
                                         ("again", "key", {"input_id": "key:E", "text_key": True})])
calls.clear()
sc["1"].activated.emit()
check("Anki's own key still Anki's", (calls, log[-1:]), ([], ["ease1"]))

# a hook after ours adds Page Down again: Lumen still wins, and there's one shortcut
late = lambda state, shortcuts: shortcuts.append(("PgDown", lambda: log.append("late-addon")))
gui_hooks.state_shortcuts_will_change.append(late)
sc = build()
check("late add-on: one Page Down", keys_of().count("PgDown"), 1)
calls.clear()
del log[:]
sc["PgDown"].activated.emit()
check("late add-on: Lumen's action runs", (calls[:1], log), ([("next", "key", {"input_id": "key:PgDown", "text_key": True})], []))
gui_hooks.state_shortcuts_will_change.remove(late)

# typing: text keys off, F13 still on; a game: game keys off, Page Down still on
sc = build()
ra.note("typing", True)
check("typing: PgDown off", sc["PgDown"].isEnabled(), False)
check("typing: period off", sc["."].isEnabled(), False)
check("typing: F13 on", sc["F13"].isEnabled(), True)
check("typing: Anki's keys not touched by Lumen", sc["1"].isEnabled(), True)
ra.note("typing", False)
check("typing over: back on", (sc["PgDown"].isEnabled(), sc["."].isEnabled()), (True, True))
celebrate._held.add("game")
ri._apply_enabled()
check("game: arrows off", (sc["Right"].isEnabled(), sc["Left"].isEnabled(), sc["E"].isEnabled()), (False, False, False))
check("game: Page Up and Down on", (sc["PgUp"].isEnabled(), sc["PgDown"].isEnabled(), sc["F13"].isEnabled()), (True, True, True))
celebrate._held.clear()
ra.note("game", True)
check("game flag from the page works too", sc["Right"].isEnabled(), False)
ra.note("game", False)
check("game over: back on", sc["Right"].isEnabled(), True)

# the study page takes only its actions
sc = build("overview")
check("overview keys (E, the study page's own key, isn't taken there)", keys_of(), sorted(["O", "U", "PgDown", "PgUp", "Right", "Left", ".", "F13"]))
check("overview: Page Up (Again) waits for a celebration or game", (sc["PgUp"].isEnabled(), sc["Left"].isEnabled(), sc["PgDown"].isEnabled()),
      (False, False, True))
ra.note("finale", True)
check("overview: celebration up, Page Up skips it", (sc["PgUp"].isEnabled(), sc["Left"].isEnabled()), (True, True))
ra.note("finale", False)
check("overview: celebration over", sc["PgUp"].isEnabled(), False)
mw.state = "review"

# paused: Anki's keys as without Lumen
ri.set_paused(True)
sc = build()
check("paused: nothing of Lumen's", keys_of(), ["1", "E", "PgDown", "Space", "U"])
check("paused: Page Down is the other add-on's again", [s.objectName() for s in mw.stateShortcuts if s.key().toString() == "PgDown"], [""])
check("paused summary", ri.summary().startswith("Paused"), True)
ri.set_paused(False)
sc = build()
check("unpaused: back", "F13" in keys_of(), True)

# off again
CONF["remote"]["enabled"] = False
sc = build()
check("off: untouched", keys_of(), ["1", "E", "PgDown", "Space", "U"])
CONF["remote"]["enabled"] = True


# the bridge
class Ctx:
    def __init__(self, web):
        self.web = web


class PhysicalRemoteWindow(Ctx):   # the settings page (remote_window.py): only it may change settings
    pass


class ProfileWindow(Ctx):          # Customize > Remote: only its Open... rows
    pass


class Previewer(Ctx):              # any other page, card JS included
    pass


main = Ctx(mw.web)
setup_web = Web()
settings = PhysicalRemoteWindow(setup_web)


def js(msg, ctx):
    out = (False, None)
    for f in gui_hooks.webview_did_receive_js_message:
        out = f(out, msg, ctx)
    return out


js("lumen:remote:typing:1", main)
check("typing from the main window", ra.flags()["typing"], True)
js("lumen:remote:typing:0", main)
check("typing off", ra.flags()["typing"], False)
js("lumen:remote:typing:1", settings)
check("typing from another page is not the main window's", ra.flags()["typing"], False)
calls.clear()
CONF["remote"]["gamepad"] = True
CONF["remote"]["bindings"] = rk.preset_bindings("gamepad")
mw.addonManager.rows = []
ri._s["others"] = None
js("lumen:remote:pad:1", main)
check("pad: Anki in the background doesn't answer", calls, [])


class Win:
    def __init__(self, ok=False):
        self.ok = ok

    def property(self, name):
        return self.ok if name == "lumenRemoteOk" else None


ACTIVE["w"] = Win()
js("lumen:remote:pad:1", main)
check("pad: another window in front doesn't answer", calls, [])
ACTIVE["w"] = mw
js("lumen:remote:pad:1", main)
check("pad runs its action", calls, [("again", "pad", {"input_id": "pad:1", "text_key": False})])
calls.clear()
ACTIVE["w"] = Win(ok=True)
js("lumen:remote:pad:1", main)
check("pad: Party mode (lumenRemoteOk, for the phone) in front: the card behind it isn't answered", calls, [])
ACTIVE["w"] = mw
js("lumen:remote:pad:34", main)
check("pad: unbound 34: nothing", calls, [])
CONF["remote"]["bindings"] = rk.preset_bindings("gamepad") + [rk.binding("pad", "34", "flag")]
js("lumen:remote:pad:34", main)
check("pad: a controller's own button (34) runs what it was taught", calls, [("flag", "pad", {"input_id": "pad:34", "text_key": False})])
calls.clear()
CONF["remote"]["bindings"] = rk.preset_bindings("gamepad")
ACTIVE["w"] = mw
js("lumen:remote:pad:1", settings)
check("pad from the settings page doesn't answer", calls, [])
mw.addonManager.rows = [("1898790263", "Contanki")]
ri._s["others"] = None
js("lumen:remote:pad:1", main)
check("Contanki installed: controllers stay off", calls, [])
handled, reply = js("lumen:remote:set:" + json.dumps({"enabled": True}), settings)
check("Contanki: another switch doesn't save the controller off", CONF["remote"]["gamepad"], True)
handled, reply = js("lumen:remote:set:" + json.dumps({"gamepad": True}), settings)
check("Contanki: the controller switch can't turn on", reply["gamepad"], True)
learned = []
ri._listener = types.SimpleNamespace(heard=learned.append)
ri.heard_pad("0")
check("Contanki: Set up doesn't learn controller buttons", learned, [])
CONF["remote"] = {"enabled": True, "gamepad": True, "bindings": []}
check("Contanki installed: the summary doesn't say the controller is on", "ontroller" in ri.summary(), False)
CONF["remote"] = {"enabled": True, "gamepad": True, "bindings": rk.preset_bindings("gamepad")}
check("contanki in view", (ri.view()["contanki"], ri.view()["others"][0][:9]), (True, "Contanki "))
mw.addonManager.rows = []
ri._s["others"] = None
for code in ("0", "16", "34", "63", "64", "x"):
    ri.heard_pad(code)
check("Set up learns controller buttons (0 to 63)", [(x["code"], x["label"]) for x in learned],
      [("0", "Bottom button"), ("16", "Home button"), ("34", "Button 3"), ("63", "Button 32")])
ri._listener = None
handled, reply = js("lumen:remote:set:" + json.dumps({"wheel": True}), settings)
check("set saves", (CONF["remote"]["wheel"], reply["wheel"]), (True, True))
check("set: the chooser and Customize > Remote follow", len(chooser_changes) > 0, True)
check("settings page remembered", ri._s["setup_web"] is setup_web, True)
handled, reply = js("lumen:remote:bindings:" + json.dumps({"bindings": clicker + [
    {"input": {"kind": "key", "code": "B"}, "action": "next"}], "preset": "clicker"}), settings)
check("bindings saved, global key dropped", [b["input"]["code"] for b in CONF["remote"]["bindings"]], ["PgDown", "PgUp", "Right", "Left", "."])
handled, reply = js("lumen:remote:check:" + json.dumps({"input": {"kind": "key", "code": "B"}, "action": "next"}), settings)
check("check from the page", reply["verdict"], "refuse")
handled, reply = js("lumen:remote:set:" + json.dumps({"enabled": True}), main)
check("the main window can't change settings", (handled, reply), (True, None))
other_web = Web()
before = json.dumps(CONF["remote"], sort_keys=True)
for msg in ("set:" + json.dumps({"enabled": False, "wheel": False}), "bindings:" + json.dumps({"bindings": []}),
            "learn:test", "answerkey:3:PgDown", "view", "open:physical"):
    for page in (Previewer(other_web), Ctx(other_web)):
        check(f"{type(page).__name__} can't send {msg[:12]}", js("lumen:remote:" + msg, page), (True, None))
check("other pages: settings unchanged", json.dumps(CONF["remote"], sort_keys=True), before)
check("other pages: not the settings page", ri._s["setup_web"] is setup_web, True)
check("other pages: no listening", ri._listener, None)
prof = ProfileWindow(other_web)
check("Profile can't change settings", js("lumen:remote:set:" + json.dumps({"enabled": False}), prof), (True, None))
check("Profile: settings unchanged", json.dumps(CONF["remote"], sort_keys=True), before)
check("Profile: still not the settings page", ri._s["setup_web"] is setup_web, True)
check("flag messages are remote_actions'", js("lumen:remote:flag:game:1", main), (True, None))
check("game flag", ra.flags()["game"], True)
ra.note("game", False)
check("not ours", js("lumen:other", main), (False, None))
v = ri.view()
for k in ("enabled", "preset", "gamepad", "wheel", "finale_games", "bindings", "actions", "presets", "others",
          "contanki", "phone", "spaceRates", "canSetAnswerKey", "summary", "max", "flatpak"):
    check(f"view has {k}", k in v, True)
check("view presets", [p["id"] for p in v["presets"]], list(rk.PRESET_ORDER))
check("view 8bitdo affected", [a[0] for a in v["presets"][2]["affected"]], ["I", "M", "O"])
check("view json", json.loads(json.dumps(v)) == v, True)
# buttons saved before 1.1.2: the page is told, the first controller it sees sends its codes, and they move once
CONF["remote"] = {"enabled": True, "gamepad": True, "bindings": [rk.binding("pad", "1", "next"), rk.binding("pad", "4", "hard")]}
check("old buttons: the page is told", (ri._page_opts()["padOld"], ri.view()["padOld"]), (True, True))
js("lumen:remote:padmigrate:" + json.dumps({"layout": "8bitdo", "codes": PRO2_CODES}), main)
check("old buttons: moved from the main window's first controller",
      ([(b["input"]["code"], b["action"]) for b in CONF["remote"]["bindings"]], CONF["remote"]["pad_v"]), ([("0", "next"), ("2", "hard")], 2))
check("old buttons: the page isn't told any more", (ri._page_opts()["padOld"], ri.view()["padOld"]), (False, False))
js("lumen:remote:padmigrate:" + json.dumps({"layout": "own", "codes": OWN_CODES}), main)
check("old buttons: only once", [b["input"]["code"] for b in CONF["remote"]["bindings"]], ["0", "2"])
CONF["remote"] = {"enabled": True, "gamepad": True, "bindings": [rk.binding("pad", "1", "next")]}
handled, reply = js("lumen:remote:padmigrate:" + json.dumps({"layout": "own", "codes": OWN_CODES}), settings)
check("old buttons: moved from the Physical remote window too", ([b["input"]["code"] for b in CONF["remote"]["bindings"]], reply["padOld"]), (["33"], False))
CONF["remote"] = {"enabled": True, "gamepad": True, "bindings": [rk.binding("pad", "1", "next")]}
js("lumen:remote:padmigrate:not json", main)
js("lumen:remote:padmigrate:" + json.dumps([1, 2]), main)
check("old buttons: junk changes nothing", (CONF["remote"]["bindings"][0]["input"]["code"], CONF["remote"].get("pad_v", 0)), ("1", 0))
CONF["remote"]["gamepad"] = False
js("lumen:remote:padmigrate:" + json.dumps({"layout": "own", "codes": OWN_CODES}), main)
check("old buttons: not from the card page while the controller is off", CONF["remote"]["bindings"][0]["input"]["code"], "1")
CONF["remote"] = {"enabled": True, "gamepad": False, "bindings": []}
handled, reply = js("lumen:remote:set:" + json.dumps({"gamepad": True}), settings)
check("turning the controller on: the usual buttons, in today's numbers", (CONF["remote"]["pad_v"], reply["padOld"]), (2, False))
CONF["remote"] = {"enabled": True, "gamepad": False, "bindings": []}
handled, reply = js("lumen:remote:bindings:" + json.dumps({"bindings": [rk.binding("pad", "1", "next")], "gamepad": True}), settings)
check("first controller button taught with Set up: today's numbers, never moved", (CONF["remote"]["pad_v"], reply["padOld"]), (2, False))
# More > Controller buttons > Reset: the usual controller buttons back, keys left alone
CONF["remote"]["bindings"] = clicker[:2] + [rk.binding("pad", "1", "next"), rk.binding("pad", "34", "again")]
handled, reply = js("lumen:remote:padreset", settings)
check("reset: keys stay, controller buttons are the usual ones",
      [(b["input"]["kind"], b["input"]["code"], b["action"]) for b in CONF["remote"]["bindings"]],
      [(b["input"]["kind"], b["input"]["code"], b["action"]) for b in clicker[:2] + rk.preset_bindings("gamepad")])
check("reset: in today's numbers", CONF["remote"]["pad_v"], 2)
check("reset: from the main window, nothing", js("lumen:remote:padreset", main), (True, None))
# Anki's finished-deck page (loaded by its address) gets the controller script once Anki has set it up
CONF["remote"].update({"enabled": True, "gamepad": True})
mw.web.evals = []
mw.state = "overview"
gui_hooks.webview_did_inject_style_into_page(mw.web)
check("congrats page: padread.js and remote.js go in", (len(mw.web.evals), "lumenPadRead" in "".join(mw.web.evals),
                                                         "__lumenRemoteSet" in "".join(mw.web.evals)), (1, True, True))
gui_hooks.webview_did_inject_style_into_page(Web())
check("congrats page: other views, nothing", len(mw.web.evals), 1)
mw.state = "review"
# the page gets remote.js only on the main window's screens, only when something is on
wc = types.SimpleNamespace(head="", js=[])


class Reviewer:
    pass


class ReviewerBottomBar:
    pass


gui_hooks.webview_will_set_content(wc, Reviewer())
check("reviewer gets padread.js, then remote.js", wc.js, ["/_addons/lumen/web/padread.js", "/_addons/lumen/web/remote.js"])
wc2 = types.SimpleNamespace(head="", js=[])
gui_hooks.webview_will_set_content(wc2, ReviewerBottomBar())
check("bottom bar doesn't", wc2.js, [])
CONF["remote"] = {}
wc3 = types.SimpleNamespace(head="", js=[])
gui_hooks.webview_will_set_content(wc3, Reviewer())
check("all off: nothing injected", (wc3.js, wc3.head), ([], ""))
ra.run = ra_run

# ================================================================ decide(): every action x screen x source
SCREENS = {
    "question": dict(state="review", side="question"), "answer": dict(state="review", side="answer"),
    "overview": dict(state="overview"), "deckBrowser": dict(state="deckBrowser"),
    "finale": dict(state="overview", finale=True), "game": dict(state="deckBrowser", game=True),
    "typing": dict(state="review", side="question", typing=True), "modal": dict(state="review", side="answer", modal=True),
    "paused": dict(state="review", side="answer", paused=True),
}
EASES = {"again": 1, "hard": 2, "good": 3, "easy": 4}
TOOL = {"replay_audio": ("replay_audio", None), "pause_audio": ("pause_audio", None), "seek_back": ("seek", -5),
        "seek_forward": ("seek", 5), "scroll_down": ("scroll", 1), "scroll_up": ("scroll", -1), "mark": ("mark", None),
        "flag": ("flag", 1)}


def expect(action, source, scr, text_key):
    """The spec's rules, written out again on their own."""
    c = SCREENS[scr]
    if c.get("paused") and source != "phone":
        return ("ignore", "paused")
    if c.get("modal"):
        return ("ignore", "modal")
    if c.get("typing") and source == "key" and text_key:
        return ("ignore", "typing")
    if c.get("finale"):
        if action in ("next", "show_answer", "again", "hard", "good", "easy", "undo", "back"):
            return ("finale", "decks")
        return ("ignore", "not_now")
    if c.get("game"):
        return ("back", "game") if action in ("again", "undo", "back") else ("hint", "game_open")
    if action == "back" and c.get("typing"):
        return ("back", "typing")
    st, side = c["state"], c.get("side")
    if st == "review":
        if action == "back":
            return ("back", "review")
        if action == "undo":
            return ("undo", None)
        if action in TOOL:
            return TOOL[action]
        if side == "question":
            return ("show_answer", None) if action in ("next", "show_answer", "good") else ("ignore", "not_now")
        if action == "next":
            return ("answer", 3)
        if action in EASES:
            return ("answer", EASES[action])
        return ("ignore", "not_now")
    if st == "overview":
        if action in ("next", "show_answer", "start"):
            return ("start", None)
        if action == "back":
            return ("back", "overview")
    return ("ignore", "not_now")


for scr, kw in SCREENS.items():
    for action in ra.ACTIONS:
        for source in ra.SOURCES:
            for tk in (False, True):
                c = ra.blank_context()
                c.update(kw)
                c["text_key"] = tk
                check(f"decide {action} {source} {scr} text={tk}", ra.decide(action, source, c), expect(action, source, scr, tk))
c = ra.blank_context()
c.update(state="overview", finale=True, finale_games=True)
check("finale with games on: Next and Good go on", (ra.decide("next", "key", c), ra.decide("good", "pad", c), ra.decide("hard", "key", c)),
      (("finale", "games"), ("finale", "games"), ("finale", "decks")))

# debounce and dedupe
d = ra.Debounce(0.25, clock=clk)
check("debounce first", d.allow("key:PgDown"), True)
clk.t += 0.1
check("debounce double send", d.allow("key:PgDown"), False)
check("debounce other input", d.allow("pad:0"), True)
clk.t += 0.2
check("debounce window doesn't extend", d.allow("key:PgDown"), True)

# ================================================================ web/remote.js (node)
node = shutil.which("node")
if node:
    test_js = r"""
const fs = require("fs"), vm = require("vm");
const sent = [], L = {};
let pads = [];
const win = { pycmd: (m) => sent.push(m), addEventListener: (t, f) => (L[t] = f), innerHeight: 800,
  navigator: { getGamepads: () => pads, userAgent: "Mozilla/5.0 (Windows NT 10.0) QtWebEngine/6.11 Chrome/140" },
  performance: { now: () => 0 }, KeyboardEvent: function () {} };
const pending = new Set();
let tid = 0;
win.setTimeout = () => { tid += 1; pending.add(tid); return tid; };
win.clearTimeout = (t) => pending.delete(t);
win.window = win;
win.document = { addEventListener: () => {}, visibilityState: "visible", hasFocus: () => true, activeElement: null,
  body: {}, documentElement: { scrollTop: 0, scrollHeight: 800 } };
win.document.scrollingElement = win.document.documentElement;
vm.createContext(win);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), win);
vm.runInContext(fs.readFileSync(process.argv[3], "utf8"), win);
const btn = (p) => ({ pressed: p, value: p ? 1 : 0 });
const pad = (down, axes) => ({ index: 0, connected: true, mapping: "standard", id: "Xbox 360 Controller (XInput STANDARD GAMEPAD)",
  buttons: Array.from({ length: 17 }, (_, i) => btn(down.includes(i))), axes: axes || [0, 0, 0, 0] });
const poll = () => win.__lumenRemotePoll();
const run = (f) => { sent.length = 0; f(); return sent.filter((m) => m.includes(":pad:") || m.includes(":padmigrate:")); };
win.__lumenRemoteSet({ pad: true, scroll: true });
const out = {};
out.edge = run(() => { pads = [pad([0])]; poll(); });
out.held = run(() => poll());
out.two = run(() => { pads = [pad([])]; poll(); pads = [pad([0, 1])]; poll(); });
out.under = run(() => { pads = [pad([], [0, 0.5])]; poll(); });
out.stickDown = run(() => { pads = [pad([], [0, 0.7])]; poll(); });
out.stickLeft = run(() => { pads = [pad([], [-0.9, 0])]; poll(); });
out.stickUp = run(() => { pads = [pad([], [0, -0.9])]; poll(); });
// no keyboard needed: a click in Anki's top bar takes it from this page, and the controller still works
win.document.hasFocus = () => false;
out.noFocus = run(() => { pads = [pad([])]; poll(); pads = [pad([3])]; poll(); });
// a button already down when polling starts (held while the next screen loads) waits for its next press
win.__lumenRemoteSet({ pad: false });
pads = [pad([2])];
out.heldAtStart = run(() => { win.__lumenRemoteSet({ pad: true }); poll(); });
out.heldAgain = run(() => { pads = [pad([])]; poll(); pads = [pad([2])]; poll(); });
// a controller that turns up later (Chromium shows it on its first press): that press counts, at once
out.wake = run(() => { pads = [null, Object.assign(pad([9]), { index: 1 })]; L.gamepadconnected(); });
// hidden: nothing
win.document.visibilityState = "hidden";
out.hidden = run(() => { pads = [pad([5])]; poll(); });
win.document.visibilityState = "visible";
win.__lumenRemoteSet({ pad: true });
// an 8BitDo in D-input mode: its A (raw 0, on the right) is the right button, its B (raw 1) the bottom one
const di = (down, axes) => ({ index: 0, connected: true, mapping: "", id: "8BitDo Pro 2 (Vendor: 2dc8 Product: 6003)",
  buttons: Array.from({ length: 16 }, (_, i) => btn(down.includes(i))), axes: axes || [0, 0, 0, 0, 0, 0, 0, 0, 0, 1.2857142857] });
out.dinput = run(() => { pads = [di([])]; poll(); pads = [di([0])]; poll(); pads = [di([])]; poll(); pads = [di([1])]; poll(); });
out.dhat = run(() => { pads = [di([])]; poll(); const a = di([]).axes; a[9] = 0.1428571; pads = [di([], a)]; poll(); });
// buttons taught before 1.1.2: the first controller seen sends its layout and codes, once, before any press
out.migrate = run(() => { win.__lumenRemoteSet({ pad: true, padOld: true }); pads = [di([])]; poll(); pads = [di([1])]; poll(); pads = [di([])]; poll(); pads = [di([1])]; poll(); })
  .map((m) => m.replace(/codes":\[(\d+),(\d+),.*\]/, "codes\":[$1,$2...]"));
sent.length = 0;
win.__lumenRemoteSet({ padOld: false });
// one polling chain, even when Chromium runs gamepadconnected inside getGamepads()
pending.clear();
let fired = false;
const real = win.navigator.getGamepads;
win.navigator.getGamepads = () => { if (!fired) { fired = true; L.gamepadconnected(); } return [pad([])]; };
poll();
out.chains = pending.size;
win.navigator.getGamepads = real;
win.__lumenRemoteSet({ pad: false });
out.off = run(() => { pads = [pad([3])]; poll(); });
sent.length = 0; win.__lumenRemoteEdge(true); out.edgeReport = sent.slice();
out.back = typeof win.__lumenRemoteBack;
console.log(JSON.stringify(out));
"""
    tmp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_remote_js_test.cjs")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(test_js)
    try:
        r = subprocess.run([node, tmp, os.path.join(ROOT, "web", "padread.js"), os.path.join(ROOT, "web", "remote.js")],
                           capture_output=True, text=True, timeout=30)
        out = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else {"err": r.stderr[-400:]}
    finally:
        os.remove(tmp)
    check("js: a button going down", out.get("edge"), ["lumen:remote:pad:0"])
    check("js: held is not a new press", out.get("held"), [])
    check("js: two buttons", out.get("two"), ["lumen:remote:pad:0", "lumen:remote:pad:1"])
    check("js: stick under 0.6", out.get("under"), [])
    check("js: stick down past 0.6 is D-pad down", out.get("stickDown"), ["lumen:remote:pad:13"])
    check("js: stick left", out.get("stickLeft"), ["lumen:remote:pad:14"])
    check("js: stick up", out.get("stickUp"), ["lumen:remote:pad:12"])
    check("js: works without the keyboard (top bar clicked)", out.get("noFocus"), ["lumen:remote:pad:3"])
    check("js: held when polling starts: not a press", out.get("heldAtStart"), [])
    check("js: ...until it's pressed again", out.get("heldAgain"), ["lumen:remote:pad:2"])
    check("js: the press that wakes a controller counts", out.get("wake"), ["lumen:remote:pad:9"])
    check("js: hidden page: nothing", out.get("hidden"), [])
    check("js: 8BitDo D-input A (right) then B (bottom)", out.get("dinput"), ["lumen:remote:pad:1", "lumen:remote:pad:0"])
    check("js: 8BitDo D-input hat down", out.get("dhat"), ["lumen:remote:pad:13"])
    check("js: buttons from before 1.1.2: layout and codes first, once", out.get("migrate"),
          ['lumen:remote:padmigrate:{"layout":"8bitdo","codes":[1,0...]}', "lumen:remote:pad:0", "lumen:remote:pad:0"])
    check("js: one polling chain when gamepadconnected runs inside getGamepads()", out.get("chains"), 1)
    check("js: controllers off", out.get("off"), [])
    check("js: edge report", out.get("edgeReport"), ["lumen:remote:edge:1:1"])
    check("js: Back helper", out.get("back"), "function")
    # remote_keys keeps copies of padread's tables (so a page can't send made-up codes): they must match
    drift = r"""
const fs = require("fs"), vm = require("vm");
const w = { navigator: { userAgent: "X11; Linux x86_64" } }; w.window = w; vm.createContext(w);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), w);
const mk = (id, nb, na) => ({ index: 0, id, mapping: "", buttons: Array(nb).fill({ pressed: false, value: 0 }), axes: Array(na).fill(0) });
const R = w.lumenPadRead;
console.log(JSON.stringify([R.codes(mk("a (Vendor: 2dc8 Product: 6003)", 16, 10)), R.codes(mk("a (Vendor: 2dc8 Product: 3012)", 16, 10)),
  R.codes(mk("a (Vendor: 2dc8 Product: 310a)", 11, 8)), R.codes(mk("a (Vendor: 0079 Product: 0011)", 10, 2))]));
"""
    r = subprocess.run([node, "-e", drift, os.path.join(ROOT, "web", "padread.js")], capture_output=True, text=True, timeout=30)
    got = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else None
    check("remote_keys' copies of padread's tables match it", got,
          [rk.PAD_CODES["8bitdo"][0], rk.PAD_CODES["8bitdo"][1], rk.PAD_CODES["xinput"][0], rk.PAD_CODES["own"][0]])
    for f in ("remote.js", "padread.js", "remote_setup.js", "finale.js", "games.js", "assistant.js", "takebreak.js"):
        r = subprocess.run([node, "--check", os.path.join(ROOT, "web", f)], capture_output=True, text=True)
        check(f"js syntax {f}", r.returncode, 0)
else:
    print("note: node isn't installed, so web/remote.js's controller test was skipped")

# ================================================================ house rules
FILES = ["remote_keys.py", "remote_input.py", "remote_actions.py", "celebrate.py", "sidebar.py", "web/remote.js", "web/padread.js",
         "web/remote_setup.js", "web/remote_setup.css", "web/finale.js", "web/games.js", "web/assistant.js",
         "web/takebreak.js", "tests/test_remotes.py"]
for f in FILES:
    src = open(os.path.join(ROOT, f), encoding="utf-8").read()
    check(f"no em or en dash in {f}", (chr(0x2014) in src, chr(0x2013) in src), (False, False))
for f in ("remote_keys.py", "remote_input.py"):
    src = open(os.path.join(ROOT, f), encoding="utf-8").read()
    check(f"{f}: future annotations", "from __future__ import annotations" in src, True)
    check(f"{f}: no match statement", any(line.lstrip().startswith("match ") for line in src.splitlines()), False)
    check(f"{f}: no top-level Anki or Qt import", any(line.startswith(("import aqt", "from aqt", "import anki", "from anki",
                                                                        "from PyQt", "import PyQt")) for line in src.splitlines()), False)
    check(f"{f}: no MCP", "mcp" in src.lower(), False)
src = open(os.path.join(ROOT, "celebrate.py"), encoding="utf-8").read()
check("celebrate leaves lumen-remote shortcuts alone", 'objectName().startswith("lumen-remote")' in src, True)
check("celebrate.paused_for", "def paused_for() -> frozenset" in src, True)
src = open(os.path.join(ROOT, "sidebar.py"), encoding="utf-8").read()
check("sidebar skips lumen-remote", 'objectName().startswith("lumen-remote")' in src, True)
src = open(os.path.join(ROOT, "web", "finale.js"), encoding="utf-8").read()
check("finale: 0.8 s", "const grace = t0 + 800;" in src, True)
check("finale: 1 to 4 and U go to decks", "/^[1-4uU]$/" in src, True)
check("finale: skip hook", "window.__lumenFinaleSkip" in src, True)
src = open(os.path.join(ROOT, "web", "takebreak.js"), encoding="utf-8").read()
check("schedule: 600 ms and repeat", "e.repeat || performance.now() - openedAt < 600" in src, True)

print(f"{count - fails}/{count} checks passed" + (f", {fails} FAIL" if fails else ""))
sys.exit(1 if fails else 0)
