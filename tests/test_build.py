"""tools/build.py's gate (B8) and its warning when this copy can't find updates (B1). No package is written inside
the repository: the build itself runs against a small tree in a temporary folder."""
import contextlib
import hashlib
import importlib.util
import io
import os
import re
import shutil
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("lumen_build", os.path.join(ROOT, "tools", "build.py"))
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)

count = fails = 0
REAL_DIST = os.path.join(ROOT, "dist")
real_dist = sorted((os.path.join(d, n), os.stat(os.path.join(d, n)).st_mtime_ns) for d, _s, ns in os.walk(REAL_DIST) for n in ns)
EM, EN = chr(0x2014), chr(0x2013)


def check(name, got, want=True):
    global count, fails
    count += 1
    if got != want:
        fails += 1
        print("FAIL", name, "got", repr(got)[:400], "want", repr(want)[:200])


def flagged(src, name="m.py"):
    return b.py39(name, src)


# ------------------------------------------------------------------ the real tree passes everything but pyflakes
names = b.files()
check("NEEDED: the plan's four runtime files", all(n in b.NEEDED for n in ("intent.py", "party_games.py", "party_answers.py", "web/party/arcade.js")))
check("every NEEDED file exists", [n for n in b.NEEDED if n not in names], [])
check("the tree: privacy, NEEDED, dashes, Python 3.9 and imports", b.problems(names), [])
check("tools and tests never ship", [n for n in names if n.startswith(("tools/", "tests/", "docs/", "dist/", "site/"))], [])

# ------------------------------------------------------------------ dashes
tmp = tempfile.mkdtemp(prefix="lumen-build-")


def tree(files):
    """A small add-on tree in tmp/<n>; returns its root."""
    root = tempfile.mkdtemp(dir=tmp)
    for rel, data in files.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
    return root


def use(root):
    b.ROOT, b.DIST, b.OUT = root, os.path.join(root, "dist"), os.path.join(root, "dist", "lumen.ankiaddon")


real = (b.ROOT, b.DIST, b.OUT)
use(tree({"web/a.js": f"// fine\nconst t = 'Back {EM} later';\n", "web/b.css": f"/* 1{EN}2 */\n", "web/c.js": "const d = /\\u2014/;\n",
          "web/pic.png": f"{EM}".encode("utf-8"), "LICENSE": f"MIT {EM}\n", "x.py": "a = 1\n"}))
d = b.dashes(["web/a.js", "web/b.css", "web/c.js", "web/pic.png", "LICENSE", "x.py"])
check("dashes: em dash in a .js", any(s.startswith("web/a.js: dash on line 2 (em dash)") for s in d))
check("dashes: en dash in a .css", any(s.startswith("web/b.css: dash on line 1 (en dash)") for s in d))
check("dashes: a file with no suffix (LICENSE)", any(s.startswith("LICENSE:") for s in d))
check("dashes: an escape in code is fine", any(s.startswith("web/c.js") for s in d), False)
check("dashes: images aren't read", any(s.startswith("web/pic.png") for s in d), False)
check("dashes: clean file", any(s.startswith("x.py") for s in d), False)
b.ROOT, b.DIST, b.OUT = real

# ------------------------------------------------------------------ Python 3.9
FUT = "from __future__ import annotations\n"
check("3.9: plain code", flagged("import os\nx = os.sep\n"), [])
check("3.9: match", bool(flagged("match x:\n    case 1:\n        pass\n")))
check("3.9: Optional at module level, no future import", bool(flagged("x: int | None = None\n")))
check("3.9: same with the future import", flagged(FUT + "x: int | None = None\n"), [])
check("3.9: argument annotation, no future import", bool(flagged("def f(a: dict | None):\n    pass\n")))
check("3.9: return annotation, no future import", bool(flagged("def f() -> str | None:\n    pass\n")))
check("3.9: annotations with the future import", flagged(FUT + "def f(a: dict | None, *r: int | str, **k: list[int] | None) -> str | None:\n    pass\n"), [])
check("3.9: a local variable's annotation is never evaluated", flagged("def f():\n    y: int | None = 1\n    return y\n"), [])
check("3.9: union alias evaluated even with the future import", bool(flagged(FUT + "Maybe = dict[str, int] | None\n")))
check("3.9: isinstance with a union", bool(flagged(FUT + "def f(v):\n    return isinstance(v, int | float)\n")))
check("3.9: isinstance with a tuple", flagged("def f(v):\n    return isinstance(v, (int, float))\n"), [])
check("3.9: Qt flags and set unions are fine", flagged("from aqt.qt import Qt\nf = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop\nb = {1} | {2}\nc = FLAG_A | FLAG_B\n"), [])
check("3.9: zip(strict=)", bool(flagged("z = zip([1], [2], strict=True)\n")))
check("3.9: dataclass(slots=)", bool(flagged("from dataclasses import dataclass\n@dataclass(slots=True)\nclass A:\n    x: int = 0\n")))
check("3.9: typing.Self", bool(flagged("from typing import Self\n")))
check("3.9: tomllib", bool(flagged("import tomllib\n")))
check("3.9: itertools.pairwise", bool(flagged("import itertools\np = itertools.pairwise([1, 2])\n")))
check("3.9: int.bit_count", bool(flagged("n = (5).bit_count()\n")))
check("3.9: anext builtin", bool(flagged("def f(it):\n    return anext(it)\n")))
check("3.9: a function of our own called anext", flagged("def anext(it):\n    return it\nanext(1)\n"), [])
check("3.9: datetime.UTC", bool(flagged("import datetime\nt = datetime.UTC\n")))
check("3.9: the line number", flagged("a = 1\n\nz = zip([1], [2], strict=True)\n")[0].startswith("m.py:3:"))
check("3.9: f-string reusing its quotes", bool(flagged('d = {"k": 1}\ns = f"{d["k"]}"\n')))
check("3.9: f-string with a backslash inside {...}", bool(flagged("x = ['a']\ns = f\"{'\\\\n'.join(x)}\"\n")))
check("3.9: f-string with other quotes inside", flagged("d = {'k': 1}\ns = f\"{d['k']}\"\nt = f'{d[\"k\"]}'\nu = f\"\"\"{d[\"k\"]}\"\"\"\n"), [])
check("3.9: f-string with a nested format spec", flagged("x, w = 1, 4\ns = f\"{x!r:>{w}}\"\nt = f\"a\\n{x}\"\n"), [])
check("3.9: nested f-string with different quotes", flagged("x = 1\ns = f\"{f'{x}'}\"\n"), [])
check("3.9: syntax error is reported, not raised", bool(flagged("def (:\n")))
# library calls that newer Pythons accept and 3.9 refuses only when the line runs
for src, want, why in (("b = n.to_bytes(4)\n", True, "to_bytes without a byteorder"),
                       ("b = n.to_bytes()\n", True, "to_bytes with nothing"),
                       ("b = n.to_bytes(4, 'big')\nc = n.to_bytes(4, byteorder='big')\nd = n.to_bytes(length=2, byteorder='little')\n", False, "to_bytes in full"),
                       ("i = int.from_bytes(b)\n", True, "from_bytes without a byteorder"),
                       ("i = int.from_bytes(b, 'big')\nj = int.from_bytes(b, byteorder='big')\n", False, "from_bytes in full"),
                       ("b = n.to_bytes(*a)\n", False, "to_bytes(*args): can't tell"),
                       ("import traceback\ns = traceback.format_exception(e)\n", True, "format_exception(e)"),
                       ("import traceback\ntraceback.print_exception(e)\n", True, "print_exception(e)"),
                       ("import traceback\ns = traceback.format_exception_only(e)\n", True, "format_exception_only(e)"),
                       ("import traceback as tb\ns = tb.format_exception(e)\n", True, "format_exception through an alias"),
                       ("from traceback import format_exception\ns = format_exception(e)\n", True, "format_exception imported by name"),
                       ("import traceback\ns = traceback.format_exception(type(e), e, e.__traceback__)\nt = traceback.format_exception_only(type(e), e)\n"
                        "traceback.print_exception(type(e), e, None, limit=2)\nu = traceback.format_exc()\n", False, "traceback in full"),
                       ("def format_exception(e): return str(e)\ns = format_exception(e)\n", False, "someone else's format_exception"),
                       ("import bisect\nbisect.insort(a, x, key=len)\n", True, "bisect.insort(key=)"),
                       ("from bisect import bisect_left\ni = bisect_left(a, x, key=len)\n", True, "bisect_left(key=) imported by name"),
                       ("import bisect\nbisect.insort(a, x)\ni = bisect.bisect_left(a, x, 0, 4)\n", False, "bisect without key"),
                       ("import re\nr = re.compile(r'a*+b')\n", True, "possessive *+"),
                       ("import re\nr = re.search(r'x{2}+', s)\n", True, "possessive {m}+"),
                       ("import re\nr = re.compile(r'(?>ab)c')\n", True, "atomic group"),
                       ("import re\nr = re.sub(rb'(?:a|(?>b))', b'', s)\n", True, "atomic group in bytes, nested"),
                       ("import re\nr = re.compile(r'''\n  a  # an a\n  (?>b)\n''', re.X | re.I)\n", True, "atomic group in a verbose pattern"),
                       ("import re as r\np = r.match(r'a++', s)\n", True, "possessive through an alias"),
                       ("import re\nr = re.compile(r'\\++ [*+]+ a+? (?:x)+ \\d{2,}? [+]{2}')\n", False, "escaped and bracketed plus signs, lazy quantifiers"),
                       ("import re\nr = re.compile(r'a+b', re.I)\ns = re.split(r'[,;]+', t, 2, re.M)\nu = re.sub(r'(?P<x>a)+', 'b', t, 0, re.I)\n", False, "ordinary regexes"),
                       ("import re\nr = re.compile(r'a**')\n", False, "a pattern no Python compiles (not a 3.9 question)"),
                       ("b = a[*c]\n", True, "a[*b]")):
    check(f"3.9: {why}", bool(flagged(src)), want)
check("3.9: says what to pass", "pass etype, value, tb" in " ".join(flagged("import traceback\ns = traceback.format_exception(e)\n")))

# ------------------------------------------------------------------ imports between Lumen's own modules
got = b.imports({
    "__init__": "from . import c, ghost\nfrom .b import present as shown\n\n\ndef helper():\n    pass\n",
    "a": "from .b import present, missing\nfrom . import c\nfrom . import helper\nfrom . import nothere\nfrom .zz import q\nfrom . import shown, ghost\n",
    "b": "def present():\n    pass\ntry:\n    import json\n    LATE = 1\nexcept Exception:\n    LATE = 0\n",
    "c": "X = 1\n",
    "d": "from . import b\nb.present()\nb.gone()\nif hasattr(b, 'maybe'):\n    b.maybe()\nb.LATE\n",
    "e": "from . import b\nb.later = 1\n",
    "f": "from . import b\nprint(b.later)\n",
    "g": "def run(b):\n    return b.anything\n",
    "h": "def f():\n    from . import c as cc\n    return cc.X, cc.Y\n",
})
check("imports: a missing name", "a.py:1: b.py has no missing" in got)
check("imports: a missing module", any(s.startswith("a.py:5: imports .zz") for s in got))
check("imports: neither a module nor in __init__", "a.py:4: there's no nothere.py, and __init__.py has no nothere" in got)
check("imports: an attribute that doesn't exist", "d.py:3: b.py has no gone" in got)
check("imports: an alias", "h.py:3: c.py has no Y" in got)
check("imports: __init__ importing a module that isn't there", "__init__.py:1: there's no ghost.py, and __init__.py has no ghost" in got)
check("imports: a name __init__ only imports as a module doesn't count as defined there", "a.py:6: there's no ghost.py, and __init__.py has no ghost" in got)
check("imports: nothing else", len(got), 7)
check("imports: hasattr-guarded, set from another module, try blocks and parameters are fine",
      [s for s in got if any(k in s for k in ("maybe", "later", "LATE", "present", "anything", "helper", "shown"))], [])

# ------------------------------------------------------------------ the update warning (decision 1)
MAN = '{\n  "package": "lumen",\n  "name": "Lumen",\n  "min_point_version": 231001,\n  "human_version": "1.1.0"\n}\n'
UPD = 'GITHUB_REPO = ""\n'
NEED = ("__init__.py", "manifest.json")
use(tree({"manifest.json": MAN, "updater.py": UPD}))
w = b.repo_warning()
check("warning: loud when no repository", "WARNING" in w and "can't find updates" in w and "python3 tools/set_repo.py OWNER/REPO" in w)
check("warning: push to the repository, set_repo, then commit and push, then build (the release is made from what's pushed)",
      w.index("push this folder") < w.index("set_repo.py") < w.index("commit and push") < w.index("python3 tools/build.py"))
check("warning: points to the step that makes the folder a git repository (it isn't one yet, so a bare git commit fails)",
      "RELEASING.md" in w and "step 1" in w and "git commit" not in w)
check("warning: names the missing homepage", "manifest.json has no homepage" in w)
check("warning: no dashes", EM in w or EN in w, False)
use(tree({"manifest.json": MAN.replace('"1.1.0"', '"1.1.0",\n  "homepage": "https://lumen.example"'), "updater.py": UPD}))
check("warning: still loud with a homepage but no repository", "WARNING" in b.repo_warning() and "homepage" not in b.repo_warning())
use(tree({"manifest.json": MAN.replace('"1.1.0"', '"1.1.0",\n  "homepage": "https://github.com/jdoe/lumen"'), "updater.py": 'GITHUB_REPO = "jdoe/lumen"\n'}))
check("warning: none once set_repo has run", b.repo_warning(), "")
check("updater_repo reads the line", b.updater_repo(), "jdoe/lumen")
use(tree({"manifest.json": MAN, "updater.py": 'GITHUB_REPO = "jdoe/lumen"\n'}))
check("warning: a short note when only the homepage is missing", b.repo_warning().startswith("Note:"))


# ------------------------------------------------------------------ the build itself, in a temporary tree
def run(fn, *a, **k):
    out = io.StringIO()
    code = 0
    with contextlib.redirect_stdout(out):
        try:
            fn(*a, **k)
        except SystemExit as e:
            code = e.code
    return code, out.getvalue()


def snapshot(root):
    got = {}
    for base, _d, ns in os.walk(os.path.join(root, "dist")):
        for n in ns:
            p = os.path.join(base, n)
            with open(p, "rb") as f:
                got[os.path.relpath(p, root)] = hashlib.sha256(f.read()).hexdigest()
    return got


root = tree({"__init__.py": "from . import helper\n\nprint(helper.X)\n", "helper.py": "X = 1\n", "manifest.json": MAN, "config.json": "{}\n",
             "updater.py": UPD, "LICENSE": "MIT\n", "web/x.js": "const a = 1;\n", "web/__pycache__/junk.pyc": b"\0",
             "meta.json": "{}", "user_files/k.txt": "secret", "tests/test_x.py": "", "tools/t.py": "",
             "dist/lumen.ankiaddon": b"old package", "dist/lumen.ankiaddon.sha256": "0" * 64 + "  lumen.ankiaddon\n",
             "dist/lumen.ankiaddon.tmp": b"half", "dist/lumen-source.zip": b"source", "dist/hotfix/lumen.ankiaddon": b"hotfix",
             "dist/preview/shot.png": b"png"})
use(root)
saved_needed = b.NEEDED
b.NEEDED = NEED
keep = {k: v for k, v in snapshot(root).items() if not os.path.basename(k).startswith("lumen.ankiaddon") or "hotfix" in k}
before = snapshot(root)
check("files(): only the add-on", b.files(), ["LICENSE", "__init__.py", "config.json", "helper.py", "manifest.json", "updater.py", "web/x.js"])

code, out = run(b.build, dry=True)
check("--check: passes", code, 0)
check("--check: writes and removes nothing", snapshot(root), before)
check("--check: says so", "Nothing was written" in out)
check("--check: the update warning", "WARNING: this copy of Lumen can't find updates." in out)
check("--check: names the other packages in dist/", "dist/hotfix/lumen.ankiaddon" in out)
check("--check: a package in dist/ that can't be read is named, not shared", "dist/lumen.ankiaddon can't be read: don't share it" in out)

with open(os.path.join(root, "web", "x.js"), "w", encoding="utf-8") as f:
    f.write(f"const a = 'one {EM} two';\n")
code, out = run(b.build)
check("refused build: exit 1", code, 1)
check("refused build: says why", "web/x.js: dash on line 1 (em dash)" in out and "Not built" in out)
check("refused build: the old package and checksum are gone", [k for k in snapshot(root) if os.path.basename(k).startswith("lumen.ankiaddon") and "hotfix" not in k], [])
check("refused build: everything else in dist/ untouched", snapshot(root), keep)
check("refused build: says what it removed", "Removed the previous dist/lumen.ankiaddon and dist/lumen.ankiaddon.sha256 and dist/lumen.ankiaddon.tmp." in out)
check("refused build: the warning still shows", "WARNING" in out)

with open(os.path.join(root, "web", "x.js"), "w", encoding="utf-8") as f:
    f.write("const a = 'one, two';\n")
os.remove(os.path.join(root, "__init__.py"))
code, out = run(b.build)
check("missing NEEDED file: refused", code == 1 and "missing: __init__.py" in out)
with open(os.path.join(root, "__init__.py"), "w", encoding="utf-8") as f:
    f.write("from . import helper, gone\n\nprint(helper.X, gone)\n")
code, out = run(b.build)
check("an import of a module that isn't there: refused", code == 1 and "there's no gone.py" in out)
with open(os.path.join(root, "__init__.py"), "w", encoding="utf-8") as f:
    f.write("import os\nfrom . import helper\n\nprint(helper.X)\n")
code, out = run(b.build)
if importlib.util.find_spec("pyflakes"):
    check("pyflakes installed: an unused import stops the build", code == 1 and "pyflakes: __init__.py:1:1: 'os' imported but unused" in out)
else:
    check("no pyflakes: a note, and the build goes on", code == 0 and "pyflakes isn't installed" in out)
with open(os.path.join(root, "__init__.py"), "w", encoding="utf-8") as f:
    f.write("from . import helper\n\nprint(helper.X)\n")

code, out = run(b.build)
check("good build: exit 0", code, 0)
out_file = os.path.join(root, "dist", "lumen.ankiaddon")
with open(out_file, "rb") as f:
    data = f.read()
with open(out_file + ".sha256", encoding="utf-8") as f:
    sha = f.read()
check("good build: checksum file", sha, hashlib.sha256(data).hexdigest() + "  lumen.ankiaddon\n")
with zipfile.ZipFile(io.BytesIO(data)) as z:
    check("good build: contents", sorted(z.namelist()), b.files())
check("good build: no .tmp left", os.path.exists(out_file + ".tmp"), False)
check("good build: source zip, hotfix and previews untouched", {k: v for k, v in snapshot(root).items() if k in keep}, keep)
check("good build: says what it built, then the warning last", "Built dist/lumen.ankiaddon: Lumen 1.1.0, 7 files" in out
      and out.rstrip().endswith("!" * 78))
code, out2 = run(b.build)
with open(out_file, "rb") as f:
    check("reproducible: same input, same file", hashlib.sha256(f.read()).hexdigest(), hashlib.sha256(data).hexdigest())

# --check on a tree that changed after the last build: the package in dist/ looks finished but isn't these files
code, out = run(b.build, dry=True)
check("--check right after a build: the package matches, no note", (code, "was built from older files" in out), (0, False))
with open(os.path.join(root, "helper.py"), "w", encoding="utf-8") as f:
    f.write("X = 2\n")
with open(os.path.join(root, "web", "y.js"), "w", encoding="utf-8") as f:
    f.write("const b = 2;\n")
before = snapshot(root)
code, out = run(b.build, dry=True)
check("--check after a change: names the stale package (what differs) and says not to share it",
      "dist/lumen.ankiaddon was built from older files (1 missing, 1 changed): don't share it. python3 tools/build.py replaces it." in out)
check("--check after a change: still passes, and leaves the stale package where it is", (code, snapshot(root)), (0, before))
code, out = run(b.build)
code, out = run(b.build, dry=True)
check("a real build replaces it: the note is gone", (code, "older files" in out), (0, False))
b.NEEDED = saved_needed

# ------------------------------------------------------------------ --check-tag (the Release workflow's first step)
env = os.environ.pop("GITHUB_REPOSITORY", None)
use(tree({"manifest.json": MAN, "updater.py": UPD}))
code, out = run(b.check_tag, "v1.1.0")
check("tag: no repository in updater.py stops a release", code == 1 and "set_repo.py" in out)
use(tree({"manifest.json": MAN, "updater.py": 'GITHUB_REPO = "jdoe/lumen"\n'}))
code, out = run(b.check_tag, "v1.1.0")
check("tag: matches", code == 0 and "github.com/jdoe/lumen" in out)
code, out = run(b.check_tag, "v1.2.0")
check("tag: another version stops it", code, 1)
os.environ["GITHUB_REPOSITORY"] = "someone-else/lumen"
code, out = run(b.check_tag, "v1.1.0")
check("tag: a release in another repository (a fork that didn't run set_repo) stops it", code == 1 and "someone-else/lumen" in out)
os.environ["GITHUB_REPOSITORY"] = "JDoe/Lumen"
code, out = run(b.check_tag, "v1.1.0")
check("tag: GitHub names ignore case (updater.py does too), with a note on GitHub's spelling",
      (code, "Note: GitHub spells it JDoe/Lumen" in out), (0, True))
os.environ["GITHUB_REPOSITORY"] = "jdoe/lumen"
code, out = run(b.check_tag, "v1.1.0")
check("tag: same spelling, no note", (code, "Note:" in out), (0, False))
os.environ.pop("GITHUB_REPOSITORY")
if env is not None:
    os.environ["GITHUB_REPOSITORY"] = env

# ------------------------------------------------------------------ tools/js_tests.py (CI's JavaScript tests step)
spec = importlib.util.spec_from_file_location("lumen_js_tests", os.path.join(ROOT, "tools", "js_tests.py"))
jt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(jt)
for code, out, want, why in ((0, 'noise\n{"ok":true,"fails":[]}\n', True, "ok"),
                             (0, '{"n":103,"fails":[]}', True, "an empty fails list and no ok (onboard_coach)"),
                             (0, '{"skipped":"no playwright"}', True, "skipped without Playwright (GitHub's runner)"),
                             (0, '{"ok":false,"fails":["x"]}', False, "ok false"),
                             (0, '{"n":103,"fails":["x"]}', False, "a failure without ok"),
                             (1, '{"ok":true}', False, "a test that exits with an error"),
                             (0, "", False, "no output"), (0, "{not json", False, "no JSON line"), (0, "[]", False, "not an object")):
    check(f"js_tests: {why}", jt.verdict(code, out)[0], want)
CI = open(os.path.join(ROOT, ".github", "workflows", "check.yml"), encoding="utf-8").read()
check("CI runs the JavaScript tests through it", "run: python tools/js_tests.py" in CI)
# setup-python has 3.9 only for Ubuntu 22.04 and 24.04; ubuntu-latest (26.04) would fail the 3.9 leg before it starts.
runners = re.findall(r"(?m)^\s*runs-on:\s*(\S+)", CI)
check("CI: the Python 3.9 leg runs on an Ubuntu that has Python 3.9",
      ('"3.9"' in CI, runners, all(r in ("ubuntu-22.04", "ubuntu-24.04") for r in runners)), (True, ["ubuntu-24.04"], True))

b.ROOT, b.DIST, b.OUT = real
check("the real dist/ was never touched by these tests",
      sorted((os.path.join(d, n), os.stat(os.path.join(d, n)).st_mtime_ns) for d, _s, ns in os.walk(REAL_DIST) for n in ns), real_dist)
shutil.rmtree(tmp, ignore_errors=True)
print(f"{count - fails}/{count} passed")
sys.exit(1 if fails else 0)
