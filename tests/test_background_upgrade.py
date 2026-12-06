"""Your picture from an early 1.0.0, after installing 1.1.0 over it (background.lighten_old, __init__.py), without Anki:
python3 -I tests/test_background_upgrade.py

An early 1.0.0 kept your picture as you chose it (a 24-megapixel photo, a PNG screenshot). 1.1.0 keeps a light copy
instead, made once, and the copy replaces the old file. It used to be made when the main window was ready, after Anki
had drawn the home and the top bar: those pointed at the old file, now gone, and showed no picture until a restart.
Now it's made at add-on load, after your settings are read and before anything is drawn.

- The real background.py against a pretend Qt (sizes only): which pictures get a copy, what the copy is, that the
  old file goes and your picture's colours stay, that it happens once, and that nothing it meets stops Lumen loading.
- The real __init__.py with every other module a stub: the copy is made while Lumen loads, after your settings are
  put back and before Anki is told what to serve; background.setup (when the window is ready) doesn't make it.
"""
import ast
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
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


def read(p):
    return open(os.path.join(ROOT, p), encoding="utf-8").read()


# ================================================================ a pretend Qt: an image is just its size
def _flag(**names):
    return types.SimpleNamespace(**names)


class QImage:
    """A picture file here is a header ("FAKEIMG w h") and padding up to its size on disk."""
    Format = _flag(Format_RGB32=1)

    def __init__(self, *a):
        self.w = self.h = 0
        if len(a) == 1:
            try:
                with open(a[0], "rb") as f:
                    head = f.readline().split()
                if head[:1] == [b"FAKEIMG"]:
                    self.w, self.h = int(head[1]), int(head[2])
            except (OSError, IndexError, ValueError):
                pass
        elif len(a) >= 2:
            self.w, self.h = int(a[0]), int(a[1])

    def isNull(self):
        return not (self.w and self.h)

    def width(self):
        return self.w

    def height(self):
        return self.h

    def fill(self, _c):
        pass

    def rect(self):
        return (0, 0, self.w, self.h)

    def scaled(self, w, h, *_a):
        return QImage(w, h)

    def save(self, buf, fmt, quality):
        buf.out += b"FAKEIMG %d %d %s %d\n" % (self.w, self.h, fmt.encode(), quality)
        return True


class QBuffer:
    def __init__(self):
        self.out = b""

    def open(self, _mode):
        return True

    def data(self):
        return self.out


class QPainter:
    RenderHint = _flag(SmoothPixmapTransform=1)

    def __init__(self, _img):
        pass

    def setRenderHint(self, *_a):
        pass

    def drawImage(self, *_a):
        pass

    def end(self):
        pass


class _Screen:
    def geometry(self):
        return types.SimpleNamespace(width=lambda: 1920, height=lambda: 1200)

    def devicePixelRatio(self):
        return 2.0


class QApplication:
    @staticmethod
    def screens():
        return [_Screen()]


class QObject:
    def __init__(self, *_a):
        pass


QT = types.SimpleNamespace(
    QApplication=QApplication, QBuffer=QBuffer, QColor=lambda c: c, QEvent=_flag(Type=_flag()), QFileDialog=object,
    QImage=QImage, QIODevice=_flag(OpenModeFlag=_flag(WriteOnly=1)), QObject=QObject, QPainter=QPainter, QPoint=object,
    QRectF=object, Qt=_flag(AspectRatioMode=_flag(IgnoreAspectRatio=1), TransformationMode=_flag(SmoothTransformation=1)),
    QTimer=object)

CONF = {}
SETS = []
util = types.SimpleNamespace(ADDON="lumen", conf=lambda: json.loads(json.dumps(CONF)), conf_get=lambda k, d=None: CONF.get(k, d),
                             set_conf=lambda **c: (SETS.append(dict(c)), CONF.update(json.loads(json.dumps(c)))))
aqt = types.ModuleType("aqt")
aqt.mw = types.SimpleNamespace()
sys.modules["aqt"] = aqt
sys.modules["aqt.qt"] = QT
sys.modules["lumen"] = types.ModuleType("lumen")
sys.modules["lumen"].__path__ = [ROOT]
sys.modules["lumen.util"] = util
spec = importlib.util.spec_from_file_location("lumen.background", os.path.join(ROOT, "background.py"))
bg = importlib.util.module_from_spec(spec)
sys.modules["lumen.background"] = bg
spec.loader.exec_module(bg)

TMP = tempfile.mkdtemp(prefix="lumen-bg-")
bg.FOLDER = TMP   # (never the real user_files)
COLOURS = {"dark": True, "accent": "#d79d78", "avg": "#866c5a", "lum": 0.442}


def picture(name, w, h, size):
    """A picture as an early 1.0.0 left it: the file in user_files/bg, its record in the config."""
    for f in os.listdir(TMP):
        os.remove(os.path.join(TMP, f))
    head = b"FAKEIMG %d %d\n" % (w, h)
    with open(os.path.join(TMP, name), "wb") as f:
        f.write(head + b"\0" * max(0, size - len(head)))
    CONF.clear()
    CONF.update(theme="custom", custom_bg=dict(COLOURS, file=name, w=w, h=h))
    SETS.clear()


def files():
    return sorted(os.listdir(TMP))


# ---------------------------------------------------------------- a 24-megapixel photo (what most phones take)
picture("1bddd14325b5.jpg", 6000, 4000, 4_329_228)
with open(os.path.join(TMP, "frost-0123456789ab.png"), "wb") as f:   # (Lumen's own pictures' frost stays)
    f.write(b"x")
bg.lighten_old()
new = CONF["custom_bg"]
check("photo: a light copy is made", len(SETS), 1)
check("photo: the copy is a JPEG with a new name", (new["file"].endswith(".jpg"), new["file"] != "1bddd14325b5.jpg"), (True, True))
check("photo: no bigger than 2560 on its long side, same shape", (new["w"], new["h"]), (2560, 1707))
check("photo: the old file is gone, the copy and the frost stay", files(), sorted([new["file"], "frost-0123456789ab.png"]))
check("photo: your picture's colours are kept", {k: new[k] for k in COLOURS}, COLOURS)
check("photo: still your picture (info() names the copy)", (bg.info() or {}).get("file"), new["file"])
check("photo: the theme stays yours", CONF["theme"], "custom")
bg.lighten_old()
check("photo: made once (the next start leaves it alone)", (len(SETS), CONF["custom_bg"]["file"], files()),
      (1, new["file"], sorted([new["file"], "frost-0123456789ab.png"])))

# ---------------------------------------------------------------- a PNG screenshot: small, but not a JPEG
picture("aa11bb22cc33.png", 1920, 1080, 900_000)
bg.lighten_old()
check("PNG: a JPEG copy is made", (len(SETS), CONF["custom_bg"]["file"].endswith(".jpg")), (1, True))
check("PNG: never made bigger than it was", (CONF["custom_bg"]["w"], CONF["custom_bg"]["h"]), (1920, 1080))
check("PNG: the old file is gone", files(), [CONF["custom_bg"]["file"]])

# ---------------------------------------------------------------- a JPEG that is small enough but heavy (over 2 MB)
picture("dd44ee55ff66.jpg", 2400, 1600, 2_500_000)
bg.lighten_old()
check("heavy JPEG: a copy is made", (len(SETS), CONF["custom_bg"]["file"] != "dd44ee55ff66.jpg"), (1, True))

# ---------------------------------------------------------------- already light (a newer 1.0.0 stored a copy): untouched
picture("ac9a6b6a1d30.jpg", 2560, 1707, 600_000)
bg.lighten_old()
check("light copy already: nothing changes", (SETS, CONF["custom_bg"]["file"], files()), ([], "ac9a6b6a1d30.jpg", ["ac9a6b6a1d30.jpg"]))

# ---------------------------------------------------------------- nothing to do, or nothing it can do: Lumen still loads
picture("1bddd14325b5.jpg", 6000, 4000, 4_329_228)
CONF.pop("custom_bg")
bg.lighten_old()
check("no picture chosen: nothing", (SETS, files()), ([], ["1bddd14325b5.jpg"]))

picture("1bddd14325b5.jpg", 6000, 4000, 4_329_228)
os.remove(os.path.join(TMP, "1bddd14325b5.jpg"))
bg.lighten_old()
check("picture file gone (Lumen's own picture shows instead): nothing", SETS, [])

picture("1bddd14325b5.jpg", 6000, 4000, 4_329_228)
with open(os.path.join(TMP, "1bddd14325b5.jpg"), "wb") as f:
    f.write(b"not a picture" + b"\0" * 3_000_000)
bg.lighten_old()
check("unreadable picture: the old one is kept as it is", (SETS, files()), ([], ["1bddd14325b5.jpg"]))

picture("1bddd14325b5.jpg", 6000, 4000, 4_329_228)
real_store = bg._store


def store_fails(*_a):
    raise OSError("No space left on device")


bg._store = store_fails
try:
    bg.lighten_old()
    raised = None
except Exception as e:  # noqa: BLE001
    raised = e
bg._store = real_store
check("the copy can't be saved: no error (Lumen keeps loading), the old picture stays", (raised, SETS, files()),
      (None, [], ["1bddd14325b5.jpg"]))

real_info = bg.info
bg.info = lambda: 1 / 0
try:
    bg.lighten_old()
    raised = None
except Exception as e:  # noqa: BLE001
    raised = e
bg.info = real_info
check("a broken setting: no error (Lumen keeps loading)", raised, None)
shutil.rmtree(TMP, ignore_errors=True)

# ================================================================ when: while Lumen loads, before anything is drawn
SEQ = []


class Hooks(list):
    pass


class AnyHooks:
    def __getattr__(self, name):
        h = Hooks()
        setattr(self, name, h)
        return h


class AddonManager:
    def setWebExports(self, *_a):
        SEQ.append("web exports")

    def addonFromModule(self, module):
        return module


class _Menu:
    def __init__(self, *_a):
        pass


def load_package(lighten):
    """Run __init__.py as the package "lumen" (as Anki imports it), every other module a stub."""
    for k in [k for k in sys.modules if k == "lumen" or k.startswith("lumen.")]:
        del sys.modules[k]
    SEQ.clear()
    a = types.ModuleType("aqt")
    a.mw, a.gui_hooks = types.SimpleNamespace(addonManager=AddonManager()), AnyHooks()
    sys.modules["aqt"] = a
    sys.modules["aqt.qt"] = types.SimpleNamespace(QAction=_Menu, QActionGroup=_Menu, QMenu=_Menu, qtmajor=6)

    def stub(name, **attrs):
        m = types.SimpleNamespace(**dict({"setup": lambda: SEQ.append(name + ".setup")}, **attrs))
        sys.modules["lumen." + name] = m
        return m

    stub("util", setup_settings=lambda: SEQ.append("settings put back"), THEME_LABELS={}, THEMES=[], conf=lambda: {},
         key_label=lambda k: k, set_conf=lambda **c: None, LOOKS=("lumen", "tools", "anki"), LOOK_LABELS={},
         TOURS_NEED_LUMEN="", look=lambda c=None: "lumen")
    for n in ("assistant", "browser_skin", "browser_speed", "celebrate", "cram", "dashboard", "home", "intro", "loader",
              "moments", "onboard", "pages", "pipwin", "pomodoro", "popups", "profile", "progress", "sidebar", "study_page",
              "syncpill", "tag_pane", "takebreak", "theme", "updater", "yields", "coach", "focus", "mcp_server", "topbar",
              "presslight", "remote_input", "phone_server", "party_host"):
        stub(n)
    stub("vault", migrate=lambda names: None)
    stub("brain", KEY_NAMES=[])
    stub("background", lighten_old=lighten, setup=lambda: SEQ.append("background.setup"))
    spec = importlib.util.spec_from_file_location("lumen", os.path.join(ROOT, "__init__.py"), submodule_search_locations=[])
    mod = importlib.util.module_from_spec(spec)
    sys.modules["lumen"] = mod
    spec.loader.exec_module(mod)
    return mod, a.gui_hooks


lumen, hooks = load_package(lambda: SEQ.append("light copy"))
check("load: the light copy is made once, while Lumen loads", SEQ.count("light copy"), 1)
check("load: after your settings are put back (they may name your picture), before Anki is told what to serve",
      SEQ[:3], ["settings put back", "light copy", "web exports"])
check("load: before any page is set up", "light copy" in SEQ and SEQ.index("light copy") < SEQ.index("theme.setup"), True)
check("load: the window being ready is still when the rest of background sets up", hooks.main_window_did_init, [lumen.on_main_window_init])


def lighten_breaks():
    SEQ.append("light copy")
    raise RuntimeError("boom")


lumen, hooks = load_package(lighten_breaks)
check("load: if it fails, Lumen still loads", ("web exports" in SEQ, "topbar.setup" in SEQ, hooks.main_window_did_init == [lumen.on_main_window_init]),
      (True, True, True))

# ---------------------------------------------------------------- and not again when the window is ready
src_bg, src_init = read("background.py"), read("__init__.py")


def calls_in(tree, fn_name):
    """Names called inside the function `fn_name` (module level)."""
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == fn_name:
            return {(n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", ""))
                    for n in ast.walk(node) if isinstance(n, ast.Call)}
    return None


t_bg, t_init = ast.parse(src_bg), ast.parse(src_init)
check("background.setup (window ready, pages drawn) doesn't make the copy", "lighten_old" in (calls_in(t_bg, "setup") or {"?"}), False)
check("on_main_window_init doesn't make it either", "lighten_old" in (calls_in(t_init, "on_main_window_init") or {"?"}), False)
check("nothing else in Lumen makes it", sorted(f for f in os.listdir(ROOT) if f.endswith(".py") and "lighten_old(" in read(f)),
      ["__init__.py", "background.py"])
check("background.py only defines it", len(re.findall(r"lighten_old\(", src_bg)), 1)

# ---------------------------------------------------------------- house rules
MINE = ("background.py", "__init__.py", "tests/test_background_upgrade.py")
check("no em or en dashes", [f for f in MINE if re.search("[" + chr(0x2013) + chr(0x2014) + "]", read(f))], [])
for f in MINE:
    tree = ast.parse(read(f), f, feature_version=(3, 9))
    check(f"{f}: no match statements (Python 3.9)", [n for n in ast.walk(tree) if type(n).__name__ == "Match"], [])

print(f"{count - fails}/{count} passed" + (" FAIL" if fails else ""))
sys.exit(1 if fails else 0)
