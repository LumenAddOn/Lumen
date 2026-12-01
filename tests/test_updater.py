import os as _os
ROOT = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
import sys, types, datetime, io, json, zipfile, hashlib
# load updater.py without Anki
class _Q:  # stand-in Qt names
    def __getattr__(self, k): return object
qt = types.ModuleType("aqt.qt")
for n in "QDesktopServices QDialog QHBoxLayout QLabel QPushButton QSizePolicy QTextBrowser QTimer QVBoxLayout Qt".split(): setattr(qt, n, object)
sys.modules["aqt"] = types.SimpleNamespace(gui_hooks=None, mw=None); sys.modules["aqt.qt"] = qt
pkg = types.ModuleType("lumen"); pkg.__path__ = []; sys.modules["lumen"] = pkg
CONF = {}
sys.modules["lumen.util"] = types.SimpleNamespace(conf=lambda: CONF, set_conf=lambda **k: CONF.update(k))
src = open(ROOT + "/updater.py").read().replace("from .util import conf, set_conf", "from lumen.util import conf, set_conf").replace("class UpdateDialog(QDialog):", "class UpdateDialog:")
u = types.ModuleType("lumen.updater"); u.__file__ = ROOT + "/updater.py"; exec(compile(src, "updater.py", "exec"), u.__dict__)
bad = 0
def eq(name, got, want):
    global bad
    if got != want: bad += 1; print("FAIL", name, "got", got, "want", want)
D = datetime.date
# 2026-11-21 is a Saturday
eq("is saturday", D(2026, 11, 21).weekday(), 5)
eq("last sat from sat", u.last_saturday(D(2026, 11, 21)), D(2026, 11, 21))
eq("last sat from fri", u.last_saturday(D(2026, 11, 27)), D(2026, 11, 21))
eq("last sat from sun", u.last_saturday(D(2026, 11, 22)), D(2026, 11, 21))
c = lambda last, on=True, since="": {"update_check": on, "update_last_check": last, "update_since": since}
eq("never checked, saturday", u.due(D(2026, 11, 21), c("")), True)
eq("never checked, tuesday", u.due(D(2026, 11, 24), c("")), False)
eq("checked this saturday", u.due(D(2026, 11, 21), c("2026-11-21")), False)
eq("checked this saturday, later in week", u.due(D(2026, 11, 26), c("2026-11-21")), False)
eq("checked last week, now saturday", u.due(D(2026, 11, 28), c("2026-11-21")), True)
eq("checked friday, saturday comes", u.due(D(2026, 11, 21), c("2026-11-20")), True)
eq("missed saturday, opened monday", u.due(D(2026, 11, 30), c("2026-11-21")), True)
eq("installed wednesday, saturday comes", u.due(D(2026, 11, 28), c("", since="2026-11-25")), True)
eq("installed wednesday, thursday", u.due(D(2026, 11, 26), c("", since="2026-11-25")), False)
eq("installed wednesday, missed saturday, monday", u.due(D(2026, 11, 30), c("", since="2026-11-25")), True)
eq("installed on a saturday, same day", u.due(D(2026, 11, 21), c("", since="2026-11-21")), False)
eq("switched off", u.due(D(2026, 11, 28), c("2026-11-21", False)), False)
eq("garbage date, saturday", u.due(D(2026, 11, 28), c("nope")), True)
# versions
eq("newer patch", u.newer("1.0.1", "1.0.0"), True)
eq("newer v-tag", u.newer("v1.10.0", "1.9.9"), True)
eq("same", u.newer("1.0", "1.0.0"), False)
eq("older", u.newer("0.9.9", "1.0.0"), False)
# package checks
u.current_version = lambda: "1.0.0"
def pkgzip(ver="1.0.1", package="lumen", extra=None, init=True):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("manifest.json", json.dumps({"package": package, "name": "Lumen", "human_version": ver}))
        if init: z.writestr("__init__.py", "")
        for n in extra or []: z.writestr(n, "x")
    return b.getvalue()
good = pkgzip()
eq("good", u.verify(good, "1.0.1"), None)
eq("good + checksum", u.verify(good, "v1.0.1", hashlib.sha256(good).hexdigest() + "  lumen.ankiaddon\n"), None)
eq("bad checksum", u.verify(good, "1.0.1", "0" * 64) is not None, True)
eq("checksum file without a hash", u.verify(good, "1.0.1", "hello") is not None, True)
eq("not newer", u.verify(pkgzip("1.0.0"), "1.0.0") is not None, True)
eq("other package", u.verify(pkgzip(package="evil"), "1.0.1") is not None, True)
eq("no __init__", u.verify(pkgzip(init=False), "1.0.1") is not None, True)
eq("version mismatch with release", u.verify(pkgzip("1.0.2"), "1.0.1") is not None, True)
eq("ships meta.json", u.verify(pkgzip(extra=["meta.json"]), "1.0.1") is not None, True)
eq("ships user_files", u.verify(pkgzip(extra=["user_files/x"]), "1.0.1") is not None, True)
eq("path escape", u.verify(pkgzip(extra=["../evil.py"]), "1.0.1") is not None, True)
eq("not a zip", u.verify(b"hello", "1.0.1") is not None, True)
# repo names
u.GITHUB_REPO = "someone/lumen"; eq("repo ok", u.repo(), "someone/lumen")
u.GITHUB_REPO = "someone/lumen/../x"; eq("repo bad", u.repo(), "")
u.GITHUB_REPO = "https://evil.example/x"; eq("repo url rejected", u.repo(), "")
u.GITHUB_REPO = "someone/.."; eq("repo dot-dot name rejected", u.repo(), "")
u.GITHUB_REPO = "someone/."; eq("repo dot name rejected", u.repo(), "")
u.GITHUB_REPO = "some-one/lumen.anki"; eq("repo with a dot in the name", u.repo(), "some-one/lumen.anki")

# which kind of copy this is (F7: only the add-on folder itself being a link makes it a development copy)
import tempfile
tmp = tempfile.mkdtemp(prefix="lumen-upd-")
def mk(*parts):
    p = _os.path.join(tmp, *parts)
    _os.makedirs(p, exist_ok=True)
    return p
plain = mk("plain", "Anki2", "addons21", "lumen")
eq("plain folder: not linked", u._linked(plain), False)
eq("plain folder with a trailing slash: not linked", u._linked(plain + _os.sep), False)
real_anki = mk("cloud", "iCloud Drive", "Anki2")
mk("cloud", "iCloud Drive", "Anki2", "addons21", "lumen")
_os.makedirs(mk("home", "Library", "Application Support"), exist_ok=True)
_os.symlink(real_anki, _os.path.join(tmp, "home", "Library", "Application Support", "Anki2"))
behind_link = _os.path.join(tmp, "home", "Library", "Application Support", "Anki2", "addons21", "lumen")
eq("Anki2 behind a link (iCloud, Dropbox): not linked", u._linked(behind_link), False)
eq("addons21 reached through a relative path with a link above it", u._linked(_os.path.relpath(behind_link)), False)
dev = mk("code", "lumen")
addons = mk("linked", "Anki2", "addons21")
_os.symlink(dev, _os.path.join(addons, "lumen"))
eq("the add-on folder is a symlink: linked", u._linked(_os.path.join(addons, "lumen")), True)
_os.symlink(dev, _os.path.join(real_anki, "addons21", "devcopy"))
eq("a symlinked add-on inside an Anki2 behind a link: linked", u._linked(_os.path.join(_os.path.dirname(behind_link), "devcopy")), True)
git = mk("git", "Anki2", "addons21", "lumen")
mk("git", "Anki2", "addons21", "lumen", ".git")
eq("a git checkout: linked", u._linked(git), True)

class _AM:
    def __init__(self, name, path): self.name, self.path = name, path
    def addonFromModule(self, _m): return self.name
    def addonsFolder(self, _d=None): return self.path
def src(name, path, repo_name=""):
    u.GITHUB_REPO = repo_name
    u.mw = types.SimpleNamespace(addonManager=_AM(name, path))
    return u.source()
eq("source: file install, no repository", src("lumen", plain), "none")
eq("source: file install, repository set", src("lumen", plain, "someone/lumen"), "github")
eq("source: file install behind an iCloud link, repository set", src("lumen", behind_link, "someone/lumen"), "github")
eq("source: AnkiWeb number", src("1234567890", plain), "ankiweb")
eq("source: AnkiWeb number behind an iCloud link", src("1234567890", behind_link), "ankiweb")
eq("source: development link", src("lumen", _os.path.join(addons, "lumen"), "someone/lumen"), "dev")
eq("source: renamed folder", src("lumen-copy", plain, "someone/lumen"), "none")
u.mw = None
eq("source: no add-on manager", u.source(), "none")

# what Profile > Updates says when this copy can't check (B1: an honest file-install line, no button)
CONF.clear()
v = src("lumen", plain)
v = u.view()
eq("none: status", v["status"], "Installed from a file. To update, install the newer lumen.ankiaddon the same way; your settings and keys stay.")
eq("none: no check button", v["can"], False)
eq("none: no dashes", any(ch in v["status"] for ch in (chr(0x2013), chr(0x2014))), False)
v = src("lumen", _os.path.join(addons, "lumen"), "someone/lumen")
v = u.view()
eq("dev: status", v["status"].startswith("Linked to a folder"), True)
eq("dev: no check button", v["can"], False)
v = src("lumen", plain, "someone/lumen")
v = u.view()
eq("github: can check", v["can"], True)
eq("github: not checked yet", v["status"], "Not checked yet. Lumen looks every Saturday.")
u.mw = None

# the release check, against a stand-in for GitHub's API: GitHub answers with its own spelling of the names
# (JaneDoe/lumen), whatever case GITHUB_REPO uses (set_repo janedoe/lumen), and both are the same repository
class _Resp:
    def __init__(self, j, code=200): self.j, self.status_code = j, code
    def raise_for_status(self): pass
    def json(self): return self.j
_asked = []
def _release(owner="JaneDoe", name="lumen", size=2_000_000):
    base = f"https://github.com/{owner}/{name}/releases/download/v1.2.0/"
    return {"tag_name": "v1.2.0", "body": "notes", "html_url": "https://github.com/JaneDoe/lumen/releases/tag/v1.2.0",
            "assets": [{"name": "lumen.ankiaddon", "browser_download_url": base + "lumen.ankiaddon", "size": size},
                       {"name": "lumen.ankiaddon.sha256", "browser_download_url": base + "lumen.ankiaddon.sha256", "size": 80}]}
def _gh(reply, repo_name):
    u.GITHUB_REPO = repo_name
    sys.modules["requests"] = types.SimpleNamespace(get=lambda url, **k: (_asked.append(url), _Resp(reply))[1])
    try:
        return u._github_latest()
    except ValueError as e:
        return {"error": str(e)}
got = _gh(_release(), "janedoe/lumen")
eq("github: asks for the repository's latest release", _asked[-1], "https://api.github.com/repos/janedoe/lumen/releases/latest")
eq("github: GitHub's own spelling of the names is the same repository", (got.get("version"), got.get("url"), got.get("sha_url")),
   ("1.2.0", "https://github.com/JaneDoe/lumen/releases/download/v1.2.0/lumen.ankiaddon",
    "https://github.com/JaneDoe/lumen/releases/download/v1.2.0/lumen.ankiaddon.sha256"))
eq("github: same case", _gh(_release(), "JaneDoe/lumen").get("version"), "1.2.0")
eq("github: a file from another repository", "error" in _gh(_release(owner="Mallory"), "janedoe/lumen"), True)
eq("github: a repository whose name only starts the same", "error" in _gh(_release(name="lumen-extras"), "janedoe/lumen"), True)
eq("github: far bigger than Lumen", "error" in _gh(_release(size=u.MAX_BYTES + 1), "janedoe/lumen"), True)
rel = _release(); rel["assets"][1]["browser_download_url"] = "https://evil.example/lumen.ankiaddon.sha256"
eq("github: a checksum from elsewhere is dropped", _gh(rel, "janedoe/lumen").get("sha_url"), "")
eq("github: a draft is not a release", _gh(dict(_release(), draft=True), "janedoe/lumen"), {"none": True})
eq("github: a release without the file", _gh(dict(_release(), assets=[]), "janedoe/lumen"), {"none": True})
u.GITHUB_REPO = "janedoe/lumen"
eq("remembered update from GitHub's spelling", u._from_repo("https://github.com/JaneDoe/Lumen/releases/download/v1.2.0/lumen.ankiaddon"), True)
eq("remembered update from elsewhere", u._from_repo("https://github.com/JaneDoe/lumen-x/releases/download/v1.2.0/lumen.ankiaddon"), False)
u.GITHUB_REPO = ""
eq("no repository: nothing is from it", u._from_repo("https://github.com/janedoe/lumen/releases/download/v1/x"), False)
sys.modules.pop("requests", None)

# the shipped updater.py has no repository baked in until tools/set_repo.py runs (decision 1)
import re as _re
shipped = _re.search(r'^GITHUB_REPO = "(.*)"$', open(ROOT + "/updater.py", encoding="utf-8").read(), _re.M)
eq("GITHUB_REPO line is there for set_repo", bool(shipped), True)
import shutil as _sh
_sh.rmtree(tmp, ignore_errors=True)
print(f"{'OK' if not bad else str(bad) + ' FAILED'}")
