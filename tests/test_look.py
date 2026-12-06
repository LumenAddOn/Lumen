"""The three looks (Tools > Lumen > Look): what Anki's own screens get in each. Lumen's look is covered by the rest of
the tests; here, Anki's own look with Lumen's tools (the Cmd+K bar, your assistant, the colours they're made from, in
Anki's own light and dark mode) and Anki's own look only (nothing of Lumen's on Anki's screens)."""
import json
import os
import re
import sys
import types
import importlib.util

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = {"pass": 0, "fail": 0}


def check(name, got, want):
    ok = got == want
    R["pass" if ok else "fail"] += 1
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}"))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


CONF = {"restyle_ui": False, "lumen_tools": True, "mascot_enabled": True, "motion": "relaxed"}


class MW:
    state = "deckBrowser"
    col = None

    def centralWidget(self):
        return None


mw = MW()
sys.modules["aqt"] = types.SimpleNamespace(mw=mw, gui_hooks=types.SimpleNamespace())


def _look(c=None):
    c = CONF if c is None else c
    return "lumen" if c.get("restyle_ui", True) else ("tools" if c.get("lumen_tools") is True else "anki")


sys.modules["lumen"] = types.ModuleType("lumen")
sys.modules["lumen"].__path__ = []
sys.modules["lumen.util"] = types.SimpleNamespace(conf=lambda: dict(CONF), effective_theme=lambda: "pines", look=_look,
                                                  script_json=lambda v: json.dumps(v).replace("</", "<\\/"), WEB="/_addons/lumen/web")
SESSION = types.SimpleNamespace(shown=False, in_pipwin=False)
sys.modules["lumen.assistant"] = types.SimpleNamespace(session=SESSION)
spec = importlib.util.spec_from_file_location("lumen.theme", os.path.join(ROOT, "theme.py"))
theme = importlib.util.module_from_spec(spec)
sys.modules["lumen.theme"] = theme
spec.loader.exec_module(theme)


def ctx(name):
    return type(name, (), {})()


def content(name):
    wc = types.SimpleNamespace(head="", css=[], js=[])
    theme.on_will_set_content(wc, ctx(name))
    return wc


W = "/_addons/lumen/web/"

# ---------------------------------------------------------------- Anki's own look, with Lumen's tools
for name, cls in (("DeckBrowser", "lumen-decks"), ("Overview", "lumen-overview"), ("Reviewer", "lumen-reviewer")):
    wc = content(name)
    check(f"tools, {name}: the tools' colours and the bar, chat and timer menu (not Lumen's stylesheet)",
          wc.css, [W + "tools.css", W + "assistant.css", W + "timermenu.css"])
    check(f"tools, {name}: the tools' scripts (not Lumen's runtime, which lays out Lumen's look)",
          wc.js, [W + "tools.js", W + "assistant.js", W + "timermenu.js"])
    check(f"tools, {name}: your assistant from the head, after who it is (window.LUMEN)",
          (wc.head.index("window.LUMEN=") < wc.head.index("avatars.js") < wc.head.index("mascot.js")), True)
    m = re.search(r"classList\.add\('lumen-tools',(\"[a-z-]+\")\)", wc.head)
    check(f"tools, {name}: known as Anki's own look with tools, and as its screen", m and json.loads(m.group(1)), cls)
    check(f"tools, {name}: none of Lumen's look (no html.lumen, no theme, no picture)",
          ("'lumen'," in wc.head, "lumenTheme" in wc.head, "LUMEN_BG" in wc.head, "lumen-bgimg" in wc.head), (False, False, False, False))
    g = json.loads(re.search(r"window\.LUMEN=(\{.*?\});\}\)\(\)", wc.head).group(1))
    check(f"tools, {name}: window.LUMEN says who your assistant is and how it behaves",
          sorted(g), ["assistant", "chatBack", "chatOpen", "keepChat", "mascot", "motion", "persona"])

for name in ("TopToolbar", "Toolbar", "ReviewerBottomBar", "DeckBrowserBottomBar", "OverviewBottomBar", "Editor", "CardLayout"):
    wc = content(name)
    check(f"tools, {name}: nothing from theme.py (the top bar's links are topbar.py's; the rest stay Anki's)",
          (wc.head, wc.css, wc.js), ("", [], []))

# the chat that was open comes back when Anki builds the same screen again (it rebuilds its deck list after changes)
SESSION.shown = True
content("DeckBrowser")
again = content("DeckBrowser")
check("tools: the same screen built again with the chat open: it comes back", '"chatBack": true' in again.head, True)
other = content("Overview")
check("tools: another screen: it doesn't (you went somewhere)", '"chatBack": false' in other.head, True)
SESSION.in_pipwin = True
content("Overview")
check("tools: the chat in your assistant's own window: the page doesn't open its own", '"chatBack": false' in content("Overview").head, True)
SESSION.shown = SESSION.in_pipwin = False

# Anki's finished-deck page is loaded by its address, never through stdHtml: the tools go in once Anki has set it up
class Web:
    def __init__(self):
        self.evals = []

    def eval(self, js):
        self.evals.append(js)


mw.web, mw.state = Web(), "overview"
theme.tools_into_page(mw.web)
js = mw.web.evals[-1] if mw.web.evals else ""
check("finished-deck page: the tools go in (classes, who your assistant is, the stylesheets and scripts in order)",
      ("classList.add('lumen-tools','lumen-overview')" in js, "window.LUMEN=G" in js, "s.async=false" in js,
       [x in js for x in ("tools.css", "assistant.css", "timermenu.css", "avatars.js", "mascot.js", "tools.js", "assistant.js", "timermenu.js")]),
      (True, True, True, [True] * 8))
check("finished-deck page: once (Anki can set a page up again), and the finish games' colours aren't put in twice",
      ("if(window.__lumenToolsIn)return" in js, "document.getElementById('lumen-tools-css')" in js), (True, True))
other = Web()
theme.tools_into_page(other)
mw.state = "review"
theme.tools_into_page(mw.web)
check("finished-deck page: only the main window's page, on a deck's page", (other.evals, len(mw.web.evals)), ([], 1))
mw.state = "overview"
CONF["lumen_tools"] = False
theme.tools_into_page(mw.web)
CONF["restyle_ui"] = True
theme.tools_into_page(mw.web)
check("finished-deck page: nothing in Anki's own look only, or in Lumen's look (its own study page replaces it)", len(mw.web.evals), 1)
CONF.update(restyle_ui=False, lumen_tools=True)
mw.state = "deckBrowser"

# ---------------------------------------------------------------- Anki's own look only
CONF["lumen_tools"] = False
for name in ("DeckBrowser", "Overview", "Reviewer", "TopToolbar", "ReviewerBottomBar"):
    wc = content(name)
    check(f"Anki's own look only, {name}: nothing of Lumen's", (wc.head, wc.css, wc.js), ("", [], []))
CONF["lumen_tools"] = True

# ---------------------------------------------------------------- the files themselves
def bare(css):
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


tc = read("web/tools.css")
sels = [x.strip() for x in re.findall(r"(?:^|[{}])\s*([^{}]+?)\s*\{", bare(tc)) if not x.strip().startswith("@")]
check("tools.css: everything scoped to Anki's own look with tools (html.lumen-tools)",
      (bool(sels), all(x.startswith(":root.lumen-tools") for x in sels)), (True, True))
check("tools.css: light and Anki's dark mode (html.night-mode, which Anki sets and changes live)",
      (":root.lumen-tools {" in tc, ":root.lumen-tools.night-mode {" in tc), (True, True))
check("tools.css: no color-scheme of its own (Anki's pages set it)", "color-scheme" in re.sub(r"/\*.*?\*/", "", tc, flags=re.S), False)
check("tools.css: the accent is a plain colour (avatars.js reads it; Anki 26's own colours are rgb percentages)",
      re.findall(r"--l-accent:\s*([^;]+);", tc), ["#0a84ff", "#4c9dff"])
tj = read("web/tools.js")
check("tools.js: lumenMs, lumenCmd and the resting clock, nothing that lays out the page",
      ("window.lumenMs" in tj, "window.lumenCmd" in tj, "lumen-still" in tj, "lumenSlide" in tj, "style.width" in tj),
      (True, True, True, False, False))
check("assistant.css: the chat's text has its own colour (not a card template's, or Anki's dark mode white, on a light sheet)",
      "color: var(--l-text, #1d1d1f);" in read("web/assistant.css").split("\n.as-bubbles { display: none")[1].split("}")[0], True)
ab = read("web/ankibar.css")
check("ankibar.css: only Anki's own colours (light and dark follow Anki live)", re.findall(r"#[0-9a-fA-F]{3,6}\b", bare(ab)), [])
check("ankibar.css: never places anything absolutely (Anki moves such links out of its bar)", "absolute" in bare(ab), False)
check("tools.css: your assistant's hidden speech bubble blurs nothing (as lumen.css has it)",
      ":root.lumen-tools .lumen-pip .pip-bubble:not(.on) { -webkit-backdrop-filter: none !important; backdrop-filter: none !important; }" in tc,
      True)
th = read("theme.py")
check("a theme change keeps Explain's header on the window's theme (Follow Anki in Anki's own look)",
      "t = window_theme() if id(web) in side else theme" in th, True)
check("choosing the look the config editor already set still draws it (the screens may be in the old one)",
      ('(key == look() and key == (_drawn["look"] or key))' in th, "def _watch_config_editor" in th), (True, True))

print(f"{R['pass']}/{R['pass'] + R['fail']} passed" + (" FAIL" if R["fail"] else ""))
sys.exit(1 if R["fail"] else 0)
