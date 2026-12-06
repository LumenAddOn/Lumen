"""The page's scrollbar and its height, and what sits at the edge of what scrolls (no Anki needed):
python3 tests/test_scrollbars.py

A page scrolls only when what's on it is taller than the window, never by the room Lumen adds around it, and when it
does scroll the bar is Lumen's thin one: on Windows and Linux always, on a Mac only when the Mac shows scroll bars all
the time (a Mac with overlay scrollbars keeps the system's). The review capsule's shadows fade out before the view's
bottom edge (no grey seam over the bottom bar) and follow a theme change on the same card, and Browse's assistant
button covers none of the sidebar's rows."""
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
n = bad = 0


def check(name, ok):
    global n, bad
    n += 1
    if not ok:
        bad += 1
        print("FAIL", name)


def read(p):
    return open(os.path.join(ROOT, p), encoding="utf-8").read()


css, js, pcss, pjs = read("web/lumen.css"), read("web/lumen.js"), read("web/progress.css"), read("web/progress.js")

# every rule that styles the page's own scrollbar leaves a Mac with overlay scrollbars alone
rules = re.findall(r"([^{}]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", css, flags=re.S))
def split_top(sel):   # a selector list split at its own commas (not those inside :is() or :not())
    out, depth, cur = [], 0, ""
    for ch in sel:
        depth += ch == "("
        depth -= ch == ")"
        if ch == "," and depth == 0:
            out.append(cur); cur = ""
        else:
            cur += ch
    return out + [cur]


sels = [s.strip() for sel, _ in rules for s in split_top(sel) if "::-webkit-scrollbar" in s and s.strip().startswith("html")]
check("the page's scrollbar rules were found", len(sels) >= 12)
for s in sels:
    check(f"Mac overlay scrollbars stay native: {s}", ":not(.lumen-mac)" in s or ".lumen-sb-legacy" in s)
check("a Mac showing scroll bars always gets the themed bar", any(".lumen-sb-legacy" in s and s.endswith("::-webkit-scrollbar") for s in sels)
      and any(".lumen-sb-legacy" in s and s.endswith("::-webkit-scrollbar-thumb") for s in sels))
# standard scrollbar-color/width on the page would switch the ::-webkit-scrollbar look off in Chromium 121+
page_std = [sel for sel, body in rules if re.search(r"scrollbar-(color|width)", body) and re.match(r"\s*html(\.lumen)?(\s|$|[.:])", sel)
            and not re.search(r"\s[.#a-z]", sel.strip()[4:].split("::")[0].strip().replace("html", ""))]
check("no scrollbar-color/width on the page itself", not page_std)
check("nothing to scroll: no bar at all", re.search(r"lumen-sb-none[^{]*::-webkit-scrollbar\s*\{\s*width:\s*0", css) is not None)
check("nor before the page's first fit", re.search(r"lumen-sb-wait[^{]*::-webkit-scrollbar\s*\{\s*width:\s*0", css) is not None)

# lumen.js: the legacy-scrollbar probe, the fits and when they run
check("probe: Mac only, a scrolling box wider outside than in", "const mac = /Mac/" in js and "p.offsetWidth - p.clientWidth > 0" in js
      and 'classList.toggle("lumen-sb-legacy", legacy)' in js)
check("probe again on focus and a new window height", 'addEventListener("focus", probeBars)' in js and "probeBars(); fitBody(); fitCard(true);" in js)
check("cards are fitted before they fade in", "const shown = () => { stopGlide(); markFixed(); fitCard(); animateQA(); };" in js)
check("the card hook is added again for every card (Anki empties onShownHook each time)",
      "new MutationObserver(hookShown).observe(qa, { childList: true })" in js and "!h.includes(shown)" in js)
check("late pictures and a narrower window refit, once (not while Explain slides: it fits once itself)",
      "new ResizeObserver(() => { if (!sliding()) { fitBody(); fitCard(true); } })" in js
      and "if (innerHeight === fitHt || sliding()) return;" in js)
check("scroll position kept while trying", "keepScroll" in js and "s.scrollTop = y" in js)
check("the glass card's room is only taken back when it alone scrolls",
      js.index('cl.add("lumen-rfit"); if (!over()) return;') < js.index('cl.add("lumen-rfit2"); if (!over()) return;')
      < js.index('cl.remove("lumen-rfit", "lumen-rfit2");'))
check("the capsule's room only for ink under it", "inkBelow(qa, se().clientHeight - ROOM)" in js and 'cl.add("lumen-rnoroom")' in js)
check("pages: breathing room goes only when it alone scrolls", 'root.classList.add("lumen-ptight"); setMv(b);' in js
      and "lumen-ptight body { padding-bottom: 0 !important; margin-bottom: 0 !important; }" in css)
check("rfit drops margins; rfit2 padding and the border's height (sides kept)",
      "lumen-rfit #qa { margin-top: 0; margin-bottom: 0; }" in css and "border-top-width: 0; border-bottom-width: 0;" in css
      and "border-left-width" not in css)
check("capsule room gated", "html.lumen-rbot:not(.lumen-rnoroom) body { padding-bottom: 48px; }" in pcss
      and "html.lumen-rbot body { padding-bottom" not in pcss)
check("capsule coming or going refits", "window.lumenFitCard && window.lumenFitCard()" in pjs)
check("the picture's edge colour fills in under the scrollbar (frosted in Focus)", "function paintEdge(" in js
      and 'st.setProperty("background-color", "var(--l-base)", "important");' in js
      and "html.lumen.lumen-bgimg:not(.lumen-sb-none) { --l-base: var(--l-edge, var(--l-edge-b, transparent)); }" in css)
check("every card only fades in (no rise: a card that just fits never scrolls for a moment)",
      "[{ opacity: 0 }, { opacity: 1 }]" in js[js.index("function animateQA()"):js.index("const markFixed")]
      and "translateY" not in js[js.index("function animateQA()"):js.index("const markFixed")])

# the fit itself, run on a model of the review screen (Anki's hook emptying, template padding, a body that scrolls,
# ink the text walk can't see, one fit per resize, the glide), through node when it's installed
node = shutil.which("node")
if node:
    r = subprocess.run([node, os.path.join(ROOT, "tests", "js", "fitcard.test.mjs")], capture_output=True, text=True, timeout=60)
    try:
        out = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        out = {"ok": False, "fails": [r.stdout[-400:] + r.stderr[-400:]]}
    for f in out.get("fails", []):
        print("  fitcard:", f)
    check("lumen.js fitCard on a model of the review screen (node)", r.returncode == 0 and out.get("ok") is True)
else:
    print("note: node not installed, the fitCard model run is skipped")

# ---------------------------------------------------------------- the capsule's shadows end inside the view
# The view's bottom edge cuts off whatever shadow reaches past it: a hard grey line over the bottom bar. So for each
# part anchored to the bottom (the capsule, its tip, the cram note), in light and in dark, every outer shadow's
# y offset + blur + spread stays within the room under the part.
nocom = re.sub(r"/\*.*?\*/", "", pcss, flags=re.S)
prules = re.findall(r"([^{}]+)\{([^{}]*)\}", nocom)


def body_of(sel):
    return " ".join(b for s_, b in prules if s_.strip() == sel)


def decl(body, prop):
    m = re.search(r"(?:^|;|\s)" + re.escape(prop) + r"\s*:\s*([^;]+)", body)
    return m.group(1).strip() if m else None


def px(v):
    m = re.match(r"\s*(-?[\d.]+)px", v or "")
    return float(m.group(1)) if m else None


def outer_reach(shadow):
    """The farthest any outer (not inset) layer reaches below its box: y + blur + spread."""
    reach = [0.0]
    for layer in re.split(r",(?![^()]*\))", shadow):
        if "inset" in layer:
            continue
        toks = re.sub(r"rgba?\([^)]*\)|#\w+", " ", layer).split()
        lens = [float(t[:-2] if t.endswith("px") else t) for t in toks if re.fullmatch(r"-?[\d.]+(px)?", t)]
        _x, y, blur, spread = (lens + [0.0] * 4)[:4]
        reach.append(y + max(0.0, blur) + max(0.0, spread))
    return max(reach)


cap = body_of(".lr")
cap_bottom, cap_h = px(decl(cap, "bottom")), px(decl(cap, "height"))
gap = re.search(r"tip\.style\.top = Math\.round\(c\.top - (\d+) - (\d+)\) \+ \"px\"", pjs)
tip = body_of(".lr-tip")
check("the tip opens its own height and a gap above the capsule (progress.js)", gap is not None
      and float(gap.group(2)) == px(decl(tip, "height")))
note = body_of(".lc-note")
rooms = {".lr": cap_bottom, ".lr-tip": cap_bottom + cap_h + float(gap.group(1)) if gap and cap_h else None,
         ".lc-note": px(decl(note, "bottom"))}
check("the capsule sits 12px up, its tip and the cram note about 50px (as measured in Anki)",
      (rooms[".lr"], rooms[".lr-tip"], rooms[".lc-note"]) == (12.0, 50.0, 52.0))
schemes = {"light": body_of(":root"), "dark": body_of("html.lumen-lr-dk")}
for sel, room in rooms.items():
    sh = decl(body_of(sel), "box-shadow") or ""
    var = re.fullmatch(r"var\((--lr-shadow(?:-lg)?)\)", sh)
    check(f"{sel}: its shadow is one of the capsule's own (not the theme's bigger glass shadow): {sh}", var is not None)
    if not var or room is None:
        continue
    for name, body in schemes.items():
        v = decl(body, var.group(1))
        check(f"{sel} ({name}): {var.group(1)} defined", v is not None)
        if v:
            check(f"{sel} ({name}): the shadow fades out {room:g}px down, before the view's edge (reach {outer_reach(v):g}px)",
                  outer_reach(v) <= room)
# the model itself: the shadow that drew the seam (the theme's glass shadow, 12px up) is caught
check("the old glass shadow would have reached past the edge", outer_reach("inset 0 1px 0 rgba(255,255,255,.55), 0 1px 2px rgba(0,0,0,.06), 0 10px 30px rgba(0,0,0,.14)") > 12
      and outer_reach("inset 0 1px 0 rgba(255,255,255,.5), 0 2px 8px rgba(0,0,0,.08), 0 30px 80px rgba(0,0,0,.26)") > 50)

# ---------------------------------------------------------------- the capsule follows a theme change on the same card
# Light or dark comes from html.lumen-lr-dk, and a theme change restyles the review page in place, card still on
# screen. A class set only when the next card arrived left a light capsule's bright top-edge light on a dark one.
# The real page in Chromium (Playwright, through node): lumen.css, lumen.js, progress.css and progress.js.
watch = pjs[pjs.index("function capsule()"):pjs.index("function part(")]
check("progress.js watches the page's theme (html class and data-lumen-theme, body class) for the capsule's light or dark",
      "new MutationObserver(scheme)" in watch and '"data-lumen-theme"' in watch and "document.body" in watch)
check("progress.js settles light or dark in one place", pjs.count("lumen-lr-dk") == 2 and "scheme();" in pjs)
THEME_JS = r"""
const fs = require("fs"), path = require("path");
let chromium;
try { ({ chromium } = require("playwright")); } catch (e) { console.log(JSON.stringify({ skipped: "no playwright" })); process.exit(0); }
const ROOT = process.argv[2], rd = (p) => fs.readFileSync(path.join(ROOT, p), "utf8");
(async () => {
  let b;
  try { b = await chromium.launch(); } catch (e) { console.log(JSON.stringify({ skipped: "no browser" })); return; }
  const out = {};
  try {
    const p = await b.newPage();
    await p.setContent('<!doctype html><html class="lumen" data-lumen-theme="system"><head></head><body class="card"><div id="qa">A card</div></body></html>');
    for (const f of ["web/lumen.css", "web/progress.css"]) await p.addStyleTag({ content: rd(f) });
    for (const f of ["web/lumen.js", "web/progress.js"]) await p.addScriptTag({ content: rd(f) });
    const look = () => p.evaluate(() => {
      const c = document.querySelector(".lr"), t = document.querySelector(".lr-tip"), r = document.documentElement;
      return { dk: r.classList.contains("lumen-lr-dk"), cap: c && !c.hidden ? getComputedStyle(c).boxShadow : null,
               tip: t ? getComputedStyle(t).boxShadow : null, lpNew: getComputedStyle(r).getPropertyValue("--lp-new").trim() };
    });
    await p.evaluate(() => { lumenProgress.set({ new: 3, learn: 1, review: 5, done: 2, cur: 0 }); lumenYield.set({ level: 3, label: "High yield", tag: "x" }); });
    out.light = await look();
    await p.evaluate(() => lumenSetTheme("midnight"));
    out.midnight = await look();
    await p.evaluate(() => lumenSetTheme("system"));
    out.back = await look();
    await p.evaluate(() => {   // Anki's own light/dark switch, as Anki's web view does it (Follow Anki)
      document.documentElement.classList.add("night-mode"); document.body.classList.add("night_mode", "nightMode"); });
    out.ankiDark = await look();
    await p.evaluate(() => { document.documentElement.classList.remove("night-mode"); document.body.classList.remove("night_mode", "nightMode"); });
    out.ankiLight = await look();
    // a picture theme: its tokens (background.tokens_css), then lumenSetTheme, as lumenApplyBg does; a second
    // picture keeps data-lumen-theme "custom" and only its tokens change
    const pic = (scheme) => p.evaluate((s) => {
      let tok = document.getElementById("lumen-bg-tokens");
      if (!tok) { tok = document.createElement("style"); tok.id = "lumen-bg-tokens"; document.head.appendChild(tok); }
      tok.textContent = ':root[data-lumen-theme="custom"], :root[data-lumen-theme="custom"] body {color-scheme:' + s + ";}";
      lumenSetTheme("custom");
    }, scheme);
    await pic("dark"); out.picDark = await look();
    await pic("light"); out.picLight = await look();
  } catch (e) { out.error = String(e && e.message || e).slice(0, 300); }
  await b.close();
  console.log(JSON.stringify(out));
})();
"""
if node:
    import tempfile  # noqa: E402

    tmp = tempfile.mkdtemp()
    tjs = os.path.join(tmp, "capsule_theme.cjs")
    with open(tjs, "w", encoding="utf-8") as f:
        f.write(THEME_JS)
    r = subprocess.run([node, tjs, ROOT], capture_output=True, text=True, timeout=120)
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        tout = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        tout = {"error": (r.stdout[-300:] + r.stderr[-300:])}
    if tout.get("skipped"):
        print("note: capsule theme run skipped:", tout["skipped"])
    else:
        check(f"capsule theme run in Chromium: {tout.get('error', 'ran')}", "error" not in tout)
        LIGHT, DARK = "rgba(255, 255, 255, 0.55)", "rgba(255, 255, 255, 0.07)"
        for k, dark in (("light", False), ("midnight", True), ("back", False), ("ankiDark", True), ("ankiLight", False),
                        ("picDark", True), ("picLight", False)):
            s = tout.get(k) or {}
            edge = DARK if dark else LIGHT
            check(f"capsule theme [{k}]: {'dark' if dark else 'light'} at once, same card (class, capsule and tip shadow, bar colour): {s}",
                  s.get("dk") is dark and (s.get("cap") or "").startswith(edge)
                  and (s.get("tip") or "").startswith(DARK if dark else "rgba(255, 255, 255, 0.5)")
                  and s.get("lpNew") == ("#3d8bff" if dark else "#0a6cff"))
else:
    print("note: node not installed, the capsule theme run is skipped")

# ---------------------------------------------------------------- Browse: the assistant button covers no row
# Floating over the sidebar, the round button hid the list's last rows for good (a list can't scroll past its end).
# It now sits in a footer of its own under the sidebar. pipwin.py runs here on a small stand-in for Qt.
import importlib.util  # noqa: E402
import types  # noqa: E402


class _Sig:
    def __init__(self):
        self.fns = []

    def connect(self, fn):
        self.fns.append(fn)


class _Margins:
    def __init__(self, m):
        self.m = m

    def left(self):
        return self.m[0]

    def top(self):
        return self.m[1]

    def right(self):
        return self.m[2]

    def bottom(self):
        return self.m[3]


class QObject:
    def __init__(self, parent=None, *a):
        self._parent = parent


class QWidget(QObject):
    def __init__(self, parent=None, *a):
        super().__init__(parent)
        self._layout, self._name, self.filters, self.at, self.w, self.h = None, "", [], None, 750, 493

    def setObjectName(self, n):
        self._name = n

    def objectName(self):
        return self._name

    def layout(self):
        return self._layout

    def installEventFilter(self, f):
        self.filters.append(f)

    def width(self):
        return self.w

    def height(self):
        return self.h

    def size(self):
        return types.SimpleNamespace(width=lambda: self.w, height=lambda: self.h)

    def move(self, p):
        self.at = p

    def raise_(self):
        pass


class QToolButton(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.clicked = _Sig()

    def setFixedSize(self, w, h):
        self.w, self.h = w, h

    def _noop(self, *a):
        pass

    setIcon = setIconSize = setCursor = setStyleSheet = show = setToolTip = setAccessibleName = _noop


class _Layout:
    def __init__(self, parent=None):
        self.items, self.m, self.sp = [], (0, 0, 0, 0), 0
        if isinstance(parent, QWidget):
            parent._layout = self

    def setContentsMargins(self, *m):
        self.m = m

    def contentsMargins(self):
        return _Margins(self.m)

    def setSpacing(self, s):
        self.sp = s

    def spacing(self):
        return self.sp

    def addWidget(self, w, *pos):
        self.items.append((w, pos))

    def addStretch(self, n=0):
        self.items.append(("stretch", n))


class QBoxLayout(_Layout):
    pass


class QHBoxLayout(QBoxLayout):
    pass


class QVBoxLayout(QBoxLayout):
    pass


class QGridLayout(_Layout):
    def rowCount(self):
        return 1 + max((p[0] for _, p in self.items if p), default=-1)

    def columnCount(self):
        return 1 + max((p[1] + (p[3] if len(p) > 3 else 1) - 1 for _, p in self.items if p), default=-1)


class QShortcut(QObject):
    def __init__(self, *a):
        super().__init__()
        self.activated = _Sig()

    def setContext(self, c):
        pass


_ns = types.SimpleNamespace
_hooks = _ns(browser_will_show=[], add_cards_did_init=[], stats_dialog_will_show=[])
_qt = types.ModuleType("aqt.qt")
for _k, _v in dict(QBoxLayout=QBoxLayout, QByteArray=lambda b: b, QEvent=_ns(Type=_ns(Resize=1, Show=2)), QGridLayout=QGridLayout,
                   QHBoxLayout=QHBoxLayout, QIcon=lambda pm: pm, QKeySequence=lambda k: k, QObject=QObject,
                   QPixmap=lambda: _ns(loadFromData=lambda *a: True), QPoint=lambda x, y: (x, y), QShortcut=QShortcut,
                   QSize=lambda w, h: (w, h), Qt=_ns(CursorShape=_ns(PointingHandCursor=0), ShortcutContext=_ns(WindowShortcut=0),
                                                     WindowType=_ns(Tool=0)),
                   QToolButton=QToolButton, QVBoxLayout=QVBoxLayout, QWidget=QWidget).items():
    setattr(_qt, _k, _v)
_lumen = types.ModuleType("lumen")
_lumen.__path__ = [ROOT]
sys.modules.update({"aqt": _ns(gui_hooks=_hooks), "aqt.qt": _qt, "aqt.webview": _ns(AnkiWebView=object), "lumen": _lumen,
                    "lumen.theme": _ns(head_snippet=lambda *a: "", assistant_info=lambda: {"name": "Pip", "avatar": "pip"}),
                    "lumen.util": _ns(WEB="", conf=lambda: {}, key_label=lambda k: k, theme_colors=lambda t=None: ("#fff", "#000", "#0a84ff", "#ddd"),
                                     look=lambda c=None: "lumen", window_theme=lambda: "glass")})
_spec = importlib.util.spec_from_file_location("lumen.pipwin", os.path.join(ROOT, "pipwin.py"))
pipwin = importlib.util.module_from_spec(_spec)
sys.modules["lumen.pipwin"] = pipwin
_spec.loader.exec_module(pipwin)


def browser(lay_cls, margins, spacing, rows):
    """A Browse window whose sidebar dock holds a box laid out by lay_cls (Lumen's Browse | Tags container, or Anki's
    own grid when Browse isn't restyled)."""
    br = QWidget()
    box = QWidget()
    lay = lay_cls(box)
    lay.setContentsMargins(*margins)
    lay.setSpacing(spacing)
    for r in range(rows):
        lay.addWidget(QWidget(), *((r, 0, 1, 2) if lay_cls is QGridLayout else ()))
    br.sidebarDockWidget = _ns(widget=lambda: box)
    return br, lay


pipwin.setup()
check("Browse: one hook adds the button", len(_hooks.browser_will_show) == 1)
br, lay = browser(QVBoxLayout, (8, 8, 0, 0), 6, 2)   # tag_pane.attach: Browse | Tags switch, then the stack
_hooks.browser_will_show[0](br)
foot, _pos = lay.items[-1]
fl = foot.layout() if isinstance(foot, QWidget) else None
btn = getattr(br, "_lumen_pip_btn", None)
check("Browse: the button is in a footer under the sidebar (Lumen's sidebar), not floating over its rows",
      fl is not None and foot.objectName() == "lumenPipFoot" and fl.items[0][0] is btn
      and not hasattr(br, "_lumen_pip_corner") and not br.filters)
check("Browse: still 14px in from the window's left and bottom edges, 8px under the list",
      fl is not None and (fl.m[0] + 8, fl.m[3], fl.m[1] + 6) == (14, 14, 8))
check("Browse: once per window", (_hooks.browser_will_show[0](br), len(lay.items))[1] == 3)
br, lay = browser(QGridLayout, (8, 4, 0, 0), 0, 2)   # Anki's own: search row, then the list
lay.items[0] = (lay.items[0][0], (0, 0))
lay.items[1] = (lay.items[1][0], (1, 0, 1, 2))
_hooks.browser_will_show[0](br)
foot, pos = lay.items[-1]
fl = foot.layout() if isinstance(foot, QWidget) else None
check("Browse not restyled (Anki's grid): a new last row across both columns", pos == (2, 0, 1, 2) and fl is not None
      and foot.objectName() == "lumenPipFoot" and not hasattr(br, "_lumen_pip_corner"))
check("Browse not restyled: the same place", fl is not None and (fl.m[0] + 8, fl.m[3], fl.m[1]) == (14, 14, 8))
odd = QWidget()   # no sidebar laid out as expected: it floats in the corner, as before
_hooks.browser_will_show[0](odd)
check("an unexpected Browse: the button floats bottom-left (14, 14)", hasattr(odd, "_lumen_pip_corner")
      and odd._lumen_pip_btn.at == (14, 493 - 46 - 14))
add = QWidget()
_hooks.add_cards_did_init[0](add)
check("Add keeps its floating corner button (no sidebar there)", hasattr(add, "_lumen_pip_corner")
      and add._lumen_pip_btn.at == (750 - 46 - 16, 493 - 46 - 62))

for p in ("web/lumen.js", "web/lumen.css", "web/progress.css", "web/progress.js", "tests/test_scrollbars.py", "tests/js/fitcard.test.mjs",
          "pipwin.py"):
    check(f"no em dashes in {p}", chr(0x2014) not in read(p))

print(f"{n - bad}/{n} pass" + (" FAIL" if bad else ""))
sys.exit(1 if bad else 0)
