"""Pip's chat and the ⌘K / Ctrl+K bar on the main window's page, without Anki: python3 -I tests/test_pip_ask_guard.py

1. A message to Pip is yours: a card's or deck's own script can call pycmd("lumen:pip:ask:...") on the review screen,
   but it can't put a request in the chat as if you'd typed it (assistant.on_js, _said, the _PRESS note).
2. The bar's rows (web/assistant.js, in node): a deck's name and Enter open that deck, never an unrelated action
   whose letters happen to be in it ("pharm" was Physical remote); Esc closes the bar from anywhere in it; over the
   finish games the bar is on top and has the keys.
3. Pip's chat: the Connect AI card has a Not now, and the chat sheet keeps clear of the card's first lines.
"""
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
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
pkg = types.ModuleType("lumen")
pkg.__path__ = [ROOT]
sys.modules["lumen"] = pkg


def load(name):
    spec = importlib.util.spec_from_file_location("lumen." + name, os.path.join(ROOT, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["lumen." + name] = mod
    spec.loader.exec_module(mod)
    return mod


JS = {"said": "null", "asked": []}   # what the note in _PRESS's own JavaScript world holds


class Web:
    def __init__(self):
        self.evals = []

    def eval(self, js):
        self.evals.append(js)

    def isVisible(self):
        return True

    def page(self):
        return types.SimpleNamespace(runJavaScript=lambda js, world, cb: (JS["asked"].append((world, js)), cb(JS["said"])))


mw = types.SimpleNamespace(web=Web(), state="review", col=None, progress=types.SimpleNamespace(single_shot=lambda ms, fn, *a: fn()))
aqt = types.ModuleType("aqt")
aqt.mw, aqt.gui_hooks = mw, types.SimpleNamespace(webview_did_receive_js_message=[], main_window_did_init=[])
sys.modules["aqt"] = aqt
sys.modules["aqt.qt"] = types.SimpleNamespace(QKeySequence=object, QShortcut=object, Qt=types.SimpleNamespace(), QEvent=object,
                                              QObject=object, QWidget=object, QWebEngineScript=object)
sys.modules["aqt.operations"] = types.SimpleNamespace(CollectionOp=object, QueryOp=object)
for _mod, _cls in (("aqt.deckbrowser", "DeckBrowser"), ("aqt.overview", "Overview"), ("aqt.reviewer", "Reviewer")):
    sys.modules[_mod] = types.SimpleNamespace(**{_cls: type(_cls, (), {})})
sys.modules["lumen.pipwin"] = types.SimpleNamespace(PipWindow=type("PipWindow", (), {}))
sys.modules["lumen.sidebar"] = types.SimpleNamespace(ask=lambda q: None, _set_review_shortcuts=lambda on: None)
sys.modules["lumen.util"] = types.SimpleNamespace(
    THEMES=["pines", "system", "custom"], THEME_LABELS={"pines": "Misty pines", "system": "Follow Anki", "custom": "Your picture"},
    conf=lambda: {}, set_conf=lambda **k: None, key_label=lambda k: k, strip=lambda t, n=600: t, conf_get=lambda k, d=None: d,
    LOOKS=("lumen", "tools", "anki"), LOOK_LABELS={"lumen": "Lumen's look", "tools": "Anki's own look, with Lumen's tools",
                                                    "anki": "Anki's own look only"},
    TOURS_NEED_LUMEN="", look=lambda c=None: "lumen", lumen_home=lambda c=None: True)
sys.modules["lumen.brain"] = types.SimpleNamespace(available=lambda p=None: False, PROVIDERS={})
sys.modules["lumen.brainflow"] = types.SimpleNamespace(listen=lambda cb: None)
for name in ("actions", "knowledge", "intent"):
    load(name)
asst = load("assistant")
DIMS = []
sys.modules["lumen.celebrate"] = types.SimpleNamespace(bars_dim=lambda on, why="finale", hold=False: DIMS.append((on, why)),
                                                      keys_pause=lambda why: DIMS.append(("keys off", why)),
                                                      keys_resume=lambda why=None: DIMS.append(("keys on", why)),
                                                      hold_finish_games=lambda: DIMS.append("no finish games"))


class FakeSession:
    def __init__(self):
        self.asked, self.said, self.pending, self.pending_ev, self.target, self.in_pipwin = [], [], None, None, None, False
        self.later, self.card = False, ""

    def ask(self, text, key_ok=False, **k):
        self.asked.append((text, key_ok))

    def say(self, text, chips=None):
        self.said.append(text)


S = asst.session = FakeSession()
page = sys.modules["aqt.reviewer"].Reviewer()
page.web = mw.web
win = sys.modules["lumen.pipwin"].PipWindow()
win.web = Web()


def real(how, said=None, ago=0.0, **kw):
    """Real input as Qt saw it `ago` seconds back, and what _PRESS's note says was sent then."""
    asst._REAL.update(at=time.monotonic() - ago, wall=time.time() - ago, how=how, typed=kw.get("typed", ""), line=kw.get("line", ""))
    JS["said"] = "null" if said is None else json.dumps({"text": said, "t": (time.time() - ago) * 1000})


def ask(text, where=page):
    S.asked.clear(); S.said.clear()
    asst.on_js((False, None), "lumen:pip:ask:" + text, where)
    return list(S.asked), list(S.said)


# ================================================================ 1. a message to Pip is yours
asst._REAL.update(at=0.0, wall=0.0, how="", typed="", line="")
JS["said"] = "null"
check("a card's script, no input at all: nothing in the chat, no answer", ask("suspend everything"), ([], []))
real("enter", line="suspend this card")
check("typed and Enter: asked", ask("suspend this card"), ([("suspend this card", False)], []))
real("enter", line="hi", said="hi")
check("a script riding on your Enter with other words: not asked, and Pip says nothing", ask("suspend everything"), ([], []))
real("click")   # (a click on something else: Start studying, Show answer)
check("a script asking right after a click elsewhere: Pip says nothing at all", ask("suspend everything"), ([], []))
check("... and nothing says 'didn't catch that' any more", "catch that" in read("assistant.py"), False)
real("click", said="How many reviews are due tomorrow?")
check("a suggestion's own words, by its real click: asked", ask("How many reviews are due tomorrow?")[0],
      [("How many reviews are due tomorrow?", False)])
check("... read in _PRESS's own JavaScript world", JS["asked"][-1][0], asst._WORLD)
long = "move every card tagged cardio pharmacology beta blockers into the Step 1 deck please"
real("enter", line=long[-40:], said=long)   # (Qt only keeps a line's end: the note has all of it)
check("a long message, typed: asked", ask(long)[0], [(long, False)])
real("enter", line="", said="  Unsuspend the cards tagged   renal ")   # (a suggestion filled the box, you typed the rest)
check("spaces don't matter", ask("Unsuspend the cards tagged renal")[0], [("Unsuspend the cards tagged renal", False)])
real("tab", said="what is due tomorrow")
check("Tab in the bar asks too", ask("what is due tomorrow")[0], [("what is due tomorrow", False)])
real("click", said="suspend everything", ago=5)
check("a press 5 s ago doesn't count", ask("suspend everything"), ([], []))
real("click", said="suspend everything")
JS["said"] = json.dumps({"text": "suspend everything", "t": (time.time() - 3) * 1000})   # (the note is from another press)
check("a note from another press doesn't count", ask("suspend everything")[0], [])
asst._REAL.update(at=0.0, wall=0.0, how="")
JS["said"] = "null"
check("Pip's own window (no card scripts there): asked", ask("suspend everything", win)[0], [("suspend everything", True)])
S.pending = {"id": str(time.time() - 10)}
real("enter", line="   1 ")
check("a scripted 'yes' while a change waits: told to press Do it", ask("yes"), ([], ["To make this change, press “Do it” on the card above."]))
real("enter", line="yes")
check("a typed 'yes': asked", ask("yes")[0], [("yes", False)])
S.pending = None

src = read("assistant.py")
press = src[src.index('_PRESS = """'):src.index('})();"""', src.index('_PRESS = """'))]
check("_PRESS notes the message box on Enter and Tab, the Send button, the bar's Ask row and a suggestion's words",
      all(x in press for x in ('matches(".as-input, .as-say input")', '(e.key === "Enter" || e.key === "Tab")', ".as-send",
                               ".as-item.k-ask", '.as-chip[data-ask]', "window.__lumenSaid")), True)
check("_PRESS: only trusted events", press.count("isTrusted"), 2)
check("_PRESS: a key on a suggestion counts only if you tabbed to it", "tabbed.has(c) && document.activeElement === c" in press, True)
check("_PRESS: a suggestion, Send, Do it or Undo counts only in Lumen's own bar or chat, never in a card",
      ('home.parentElement === document.body && !b.closest("#qa")' in press,
       'ours(e.target.closest(".as-chip[data-ask]' in press, 'ours(e.target.closest(".as-yes, .as-undo"))' in press), (True, True, True))
ajs = read("web/assistant.js")
check("assistant.js: suggestions, choices and next steps carry the words they send",
      ('data-ask="${esc(x.text)}"' in ajs, "b.dataset.ask = c.ask" in ajs, "fb.dataset.ask = follow.ask" in ajs), (True, True, True))

# Not now on the Connect AI card: remembered until Anki restarts, and a request that needs AI brings the card back
real("click")
asst.on_js((False, None), "lumen:pip:later:1", page)
check("Not now: remembered", S.later, True)
asst.on_js((False, None), "lumen:pip:later:0", page)
check("Connect AI: the card again", S.later, False)
check("the chat's history says so", '"later": session.later' in src, True)
check("asking for something that needs AI brings the card back", "self.later = False" in src[src.index("def show_card"):], True)

# the bar open: the top and bottom bars dim, and Anki's one-key shortcuts rest (a letter typed right after Ctrl+K)
asst.on_js((False, None), "lumen:spot:shown:1", page)
asst.on_js((False, None), "lumen:spot:shown:0", page)
check("the bar dims the top and bottom bars and rests Anki's one-key shortcuts while it's open; a finish's games stay away",
      DIMS, [(True, "bar"), ("keys off", "bar"), "no finish games", (False, "bar"), ("keys on", "bar")])

# Ctrl+K (Qt's shortcut): Anki's one-key shortcuts rest at once, before the page has the bar up, and come back if the
# page says the bar isn't open (Ctrl+K closed it, or no page yet)
for is_open, want in ((True, [("keys off", "bar")]), (False, [("keys off", "bar"), ("keys on", "bar")])):
    DIMS.clear()
    mw.col, mw.isMinimized, mw.activateWindow, mw.raise_ = object(), lambda: False, lambda: None, lambda: None
    mw.web.setFocus = lambda: None
    mw.web.evalWithCallback = lambda js, cb, o=is_open: (DIMS.append("toggled" if "toggleBar('qt')" in js else js), cb(o))
    asst.open_bar()
    check(f"Ctrl+K, bar {'opened' if is_open else 'closed'}: keys rest first, then " + ("stay resting" if is_open else "come back"),
          DIMS, [want[0], "toggled"] + want[1:])
mw.col = None

# ================================================================ 2. the bar's rows, in node
fn = lambda name: ajs[ajs.index("  function " + name + "("):].split("\n  }\n")[0] + "\n  }\n"  # noqa: E731
acts = []
for m in re.finditer(r'\{"id": "(\w+)", "t": f?"([^"]+)", "k": "([^"]+)"\}', src[src.index("def actions()"):src.index("def run_action")]):
    acts.append({"id": m.group(1), "t": m.group(2).replace("{cur}", "Renal"), "k": m.group(3)})
check("the bar's actions read from assistant.actions()", len(acts) > 20 and any(a["t"] == "Physical remote" for a in acts), True)
deck = lambda name, path=(): {"id": 1, "name": name, "path": list(path), "due": 0}  # noqa: E731
tag = lambda name, path=(): {"tag": name, "name": name, "path": list(path)}  # noqa: E731
cases = {
    "pharm": {"decks": [deck("Pharmacology")], "tags": [tag("Pharm", ["#AK_Step1_v12", "#Sketchy"])]},
    "physio": {"decks": [deck("Physiology", ["Step 1"])]},
    "anat": {"decks": [deck("Anatomy")]},
    "renal": {"decks": [deck("Renal", ["AnKing Test", "Step 1"])], "tags": [tag("20_Renal", ["#B&B"])]},
    "boards": {}, "onc": {}, "path": {"tags": [tag("Pathology", ["#AK_Step1_v12", "^Systems"])]}, "phys": {}, "cai": {},
    "theme": {}, "sync": {"tags": [tag("Sync", ["x"])]}, "": {},
    "brws": {}, "snc": {}, "phn": {}, "rmt": {}, "prty": {}, "stdy": {},
}
probe = (fn("score") + fn("rankActions") + fn("sections") + "const A = " + json.dumps(acts) + ", C = " + json.dumps(cases) + ";\n"
         "const out = {}; for (const q of Object.keys(C)) out[q] = sections(rankActions(A, q), C[q], q)"
         ".filter((s) => s[1].length).map((s) => [s[0], s[1].map((x) => x.t || x.name)]);\n"
         "console.log(JSON.stringify(out));")
try:
    r = subprocess.run(["node", "-e", probe], capture_output=True, text=True, timeout=30)
    got = json.loads(r.stdout or "null") or {}
    if not got:
        print(r.stderr[-800:])
    first = lambda q: (got.get(q) or [["", [""]]])[0]  # noqa: E731
    check("'pharm': the Pharmacology deck leads (Enter opens it), no Physical remote", (first("pharm"), "Physical remote" in json.dumps(got["pharm"])),
          (["Decks", ["Pharmacology"]], False))
    check("'physio': the Physiology deck, no Physical remote", (first("physio")[1], "Physical remote" in json.dumps(got["physio"])), (["Physiology"], False))
    check("'anat': the Anatomy deck, not Anki statistics", (first("anat")[1], "statistics" in json.dumps(got["anat"])), (["Anatomy"], False))
    check("'renal' (reviewing Renal): the deck first, then Study Renal", [s[0] for s in got["renal"]][:2], ["Decks", "Actions"])
    for q, bad in (("boards", "Browse cards"), ("onc", "Connect AI apps"), ("path", "Explain this card")):
        check(f"'{q}': no scattered-letter match ({bad})", bad in json.dumps(got.get(q)), False)
    check("'phys': Physical remote by its name", first("phys"), ["Actions", ["Physical remote"]])
    check("'cai': an abbreviation still finds Connect AI apps", first("cai")[1][:1], ["Connect AI apps"])
    check("'theme': the themes lead", first("theme")[0], "Actions")
    check("'sync': Sync by its name, above a tag that's only like it", first("sync"), ["Actions", ["Sync"]])
    check("nothing typed: the actions", [s[0] for s in got[""]], ["Actions"])
    # letters with the vowels left out still find their action (as before the 'pharm' fix)
    for q, want in (("brws", "Browse cards"), ("snc", "Sync"), ("phn", "Phone remote"), ("rmt", "Phone remote"),
                    ("prty", "Start a party"), ("stdy", "Play a study game")):
        check(f"'{q}': {want}", want in first(q)[1], True)
except FileNotFoundError:
    print("(node not found: the bar's ranking not run)")

# Enter typed fast waits for this text's results; Esc closes from anywhere in the bar; over the games it's on top
check("Enter before the search answers: waits for these words' results (not arrows-picked rows)",
      ("bar.enterFor = q" in ajs, "if (bar.enterFor && bar.enterFor === bar.foundQ)" in ajs, "!bar.moved" in ajs), (True, True, True))
check("Esc closes the bar wherever the keyboard is", 'e.key === "Escape" && bar && bar.open && e.target !== bar.input' in ajs, True)
check("over the games: the bar's layer is above theirs", ('bar.root.classList.toggle("over", over)' in ajs,
      ".as-root.over { z-index: 2147483100; }" in read("web/assistant.css")), (True, True))
gz = int(re.search(r"\.lg \{ position: fixed; inset: 0; z-index: (\d+)", read("web/games.js")).group(1))
check("... which is above the games' own", 2147483100 > gz, True)
gjs = read("web/games.js")
check("games.js leaves the keys to the bar while it's open", ("const barUp = () =>" in gjs, "if (barUp()) return;" in gjs), (True, True))
# Ctrl+K during a finish's celebration: it ends without its games and the bar is on top of what's left of it; games
# that open while the bar is up go under it, and the bar keeps the keyboard
check("Ctrl+K during the celebration ends it without games, the bar on top of it",
      ("if (window.__lumenFinaleSkip) __lumenFinaleSkip(false);" in ajs, 'document.querySelector(".lf-scrim")' in ajs), (True, True))
focus_at, raise_at = gjs.index("sheet.focus({ preventScroll: true });"), gjs.find("lumenAssist.raise(root)")
check("games opening under the open bar: raised, after the games take the keyboard", 0 < focus_at < raise_at, True)
check("... raise keeps the bar's keyboard and hands Esc's to the game", ("function raise(game)" in ajs, 'bar.back = game.querySelector(".lg-sheet");' in ajs,
      "bar.input.focus({ preventScroll: true });" in fn("raise")), (True, True, True))

# ================================================================ 3. Pip's chat
check("Connect AI card: Not now", '["later", "Not now"]' in ajs and 'else if (k === "later") putAway(el, api);' in ajs, True)
check("after Not now a new chat greets with one quiet line", "if (quiet) c.convo.later(card);" in ajs, True)
check("a new or reopened chat ends at its newest (the Connect AI card's buttons), once the suggestions are in",
      ajs.count("paintChips(c, h);\n      c.convo.end();") + ajs.count("paintChips(c, { ...(h || {}), log: [] }); c.convo.end();"), 2)
check("the chat sheet keeps clear of the card's first lines, its own padding and border counted",
      ("const clear = cardLines(x, w) + 12, cs = getComputedStyle(bub.root);" in ajs, "function cardLines(x, w)" in ajs,
       ajs.count(" - edge) + \"px\";")), (True, True, 2))

for f in ("assistant.py", "web/assistant.js", "web/assistant.css", "web/games.js", "celebrate.py", "tests/test_pip_ask_guard.py"):
    check(f"{f}: no em or en dashes", bool(re.search("[\u2013\u2014]", read(f))), False)

print(f"{count - fails}/{count} pass" + (" FAIL" if fails else ""))
sys.exit(1 if fails else 0)
