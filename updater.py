"""Updates: Lumen looks for a new version once a week, on Saturday, and never installs one
until you press Update.

Where it looks depends on where this copy came from:
* AnkiWeb (the add-on's folder is its AnkiWeb number): Anki's own add-on service. The update
  is downloaded and installed by Anki's own code, exactly as Tools ▸ Add-ons ▸ Check for Updates.
* A file (the folder is called "lumen"): the latest release on GitHub, at GITHUB_REPO below.
  The release must carry a lumen.ankiaddon; Lumen downloads only that file, only from that
  repository's releases, checks it (its SHA-256 when the release has a "<file>.sha256" next to
  it; that it is a Lumen package, newer than this one) and then hands it to Anki's installer.
  With no repository set, Profile ▸ Updates says to install the newer file the same way.
* A folder linked in for development (the add-on folder itself is a link, or a git checkout):
  never touched. An Anki folder kept behind a link (iCloud, Dropbox) still updates.

When: on Saturday, or the first time Anki is open after a Saturday that was missed, so no week
goes by unchecked (Profile ▸ Updates can turn this off, and checks any time).
If you're mid-review when one turns up, the question waits until you leave the review screen.
Nothing about you is sent: just a plain "Lumen" user agent and the add-on's id or repository.
"""

from __future__ import annotations

import datetime
import hashlib
import io
import json
import os
import re
import zipfile

from aqt import gui_hooks, mw
from aqt.qt import (QDesktopServices, QDialog, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QTextBrowser, QTimer, QVBoxLayout, Qt)

from .util import conf, set_conf

# The GitHub repository Lumen's releases live in, as "owner/name". tools/set_repo.py fills it in, and
# it is baked into every copy built after that. With it empty, a copy installed from a file never
# checks; Profile ▸ Updates tells you to install the newer file the same way.
GITHUB_REPO = "LumenAddOn/lumen"

PACKAGE = "lumen"                 # manifest.json "package": what a file install is called
MAX_BYTES = 25 * 1024 * 1024      # Lumen is about 2 MB; anything near 25 MB is not Lumen
UA = {"User-Agent": "Lumen-Anki-add-on", "Accept": "application/vnd.github+json"}
_REPO_RE = re.compile(r"^[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}$")
SATURDAY = 5

# what the last check found, for the profile and the prompt
_state: dict = {"checking": False, "found": None, "error": None, "manual": False, "installed": False}
_pending_prompt = False           # found while you were reviewing: ask once you leave
_listeners: list = []             # the Profile window, while it's open
_timer: QTimer | None = None


# ------------------------------------------------------------------ this copy
def here() -> str:
    return mw.addonManager.addonFromModule(__name__)


def folder() -> str:
    return mw.addonManager.addonsFolder(here())


def current_version() -> str:
    try:
        with open(os.path.join(os.path.dirname(__file__), "manifest.json"), encoding="utf8") as f:
            v = json.load(f).get("human_version")
        if v:
            return str(v)
    except Exception:
        pass
    try:
        return str(mw.addonManager.addonMeta(here()).get("human_version") or "") or "1.0.0"
    except Exception:
        return "1.0.0"


def repo() -> str:
    r = (GITHUB_REPO or "").strip().strip("/")
    return r if _REPO_RE.match(r) and r.split("/")[1] not in (".", "..") else ""


def _from_repo(url: str) -> bool:
    """A download from this repository's releases. GitHub ignores the case of owner and repository names and
    answers with its own spelling (JaneDoe/lumen when GITHUB_REPO says janedoe/lumen), so the case doesn't count."""
    r = repo()
    return bool(r) and url.lower().startswith(f"https://github.com/{r}/releases/download/".lower())


def _linked(path: str) -> bool:
    """A folder you develop in, linked into Anki (symlink, Windows junction) or a git checkout: never updated.
    Only the add-on folder itself counts: an Anki2 folder that lives behind a link (moved to iCloud Drive or
    Dropbox) resolves the same way on both sides of the last comparison, so that copy still updates."""
    path = os.path.abspath(path)
    isjunction = getattr(os.path, "isjunction", lambda _p: False)
    return (os.path.islink(path) or isjunction(path) or os.path.exists(os.path.join(path, ".git"))
            or os.path.normcase(os.path.realpath(path))
            != os.path.normcase(os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path))))


def source() -> str:
    """"ankiweb", "github", "dev" (a linked development folder) or "none" (no repository set)."""
    try:
        if _linked(folder()):
            return "dev"
    except Exception:
        return "none"
    if here().isdigit():
        return "ankiweb"
    if here() == PACKAGE and repo():
        return "github"
    return "none"


def vtuple(v: str) -> tuple[int, ...]:
    """'v1.10.2' -> (1, 10, 2). Only the numbers count; missing parts are 0."""
    nums = [int(x) for x in re.findall(r"\d+", str(v or ""))[:4]]
    while len(nums) < 4:
        nums.append(0)
    return tuple(nums)


def newer(a: str, b: str) -> bool:
    """Is version a newer than version b?"""
    return vtuple(a) > vtuple(b)


# ------------------------------------------------------------------ when
def _today() -> datetime.date:
    return datetime.date.today()


def last_saturday(today: datetime.date) -> datetime.date:
    return today - datetime.timedelta(days=(today.weekday() - SATURDAY) % 7)


def due(today: datetime.date | None = None, c: dict | None = None) -> bool:
    """Time for the weekly check: it's Saturday (or a Saturday went by) and this week's hasn't run."""
    today = today or _today()
    c = c if c is not None else conf()
    if not c.get("update_check", True):
        return False
    def day(key):
        try:
            return datetime.date.fromisoformat(str(c.get(key) or ""))
        except ValueError:
            return None
    # the last real check; before the first one, the day Lumen started keeping watch
    last = day("update_last_check") or day("update_since")
    if last is None:
        return today.weekday() == SATURDAY
    return last < last_saturday(today) <= today


def _first_run_mark() -> None:
    # a new copy starts its week today: a missed Saturday only counts once one has gone by since
    c = conf()
    if not c.get("update_last_check") and not c.get("update_since"):
        set_conf(update_since=_today().isoformat())


def _tick() -> None:
    try:
        if mw.col is None or _state["checking"] or source() in ("dev", "none"):
            return
        if due():
            check(manual=False)
    except Exception:
        pass


# ------------------------------------------------------------------ checking
def _github_latest() -> dict:
    import requests

    r = repo()
    resp = requests.get(f"https://api.github.com/repos/{r}/releases/latest", headers=UA, timeout=(6, 20))
    if resp.status_code == 404:
        return {"none": True}
    resp.raise_for_status()
    j = resp.json()
    if j.get("draft") or j.get("prerelease"):
        return {"none": True}
    tag = str(j.get("tag_name") or "")
    assets = j.get("assets") or []
    pkg = next((a for a in assets if str(a.get("name", "")).lower().endswith(".ankiaddon")), None)
    if pkg is None:
        return {"none": True}
    url = str(pkg.get("browser_download_url") or "")
    if not _from_repo(url) or int(pkg.get("size") or 0) > MAX_BYTES:
        raise ValueError("The release's file isn't where Lumen expects it.")
    sha = next((a for a in assets if a.get("name") == f"{pkg['name']}.sha256"), None)
    sha_url = str(sha.get("browser_download_url") or "") if sha else ""
    if sha_url and not _from_repo(sha_url):
        sha_url = ""
    return {
        "version": re.sub(r"^[vV]", "", tag) or tag,
        "notes": str(j.get("body") or "")[:6000],
        "url": url,
        "sha_url": sha_url,
        "page": str(j.get("html_url") or ""),
    }


def _ankiweb_latest() -> dict:
    from aqt.addons import fetch_update_info

    items = fetch_update_info([int(here())])
    return {"items": items}


def _bg(work, done) -> None:
    """Run work off the main thread, but not on Anki's collection thread (a slow network must never hold up
    answering cards or syncing)."""
    try:
        mw.taskman.run_in_background(work, done, uses_collection=False)
    except TypeError:   # (older Anki)
        mw.taskman.run_in_background(work, done)


def check(manual: bool = True) -> None:
    """Look for a new version in the background; ask (or tell the profile) when it's done."""
    src = source()
    if _state["checking"] or _state.get("installed"):   # (installed: the new version takes over at the next start)
        _changed()
        return
    if src in ("dev", "none"):
        _state.update(found=None, error=None)
        _changed()
        return
    _state.update(checking=True, error=None, manual=manual)
    _changed()

    def work():
        return _github_latest() if src == "github" else _ankiweb_latest()

    def done(fut) -> None:
        _state["checking"] = False
        found, err = None, None
        try:
            res = fut.result()
            if src == "github":
                if not res.get("none") and newer(res["version"], current_version()):
                    found = dict(res, source="github")
            else:
                mgr = mw.addonManager
                items = res["items"]
                mgr.update_supported_versions(items)
                upd = mgr.get_updated_addons(items)
                if upd:
                    found = {"source": "ankiweb", "version": "", "id": int(upd[0].id), "modified": int(upd[0].modified), "notes": ""}
        except Exception as e:  # noqa: BLE001
            err = _plain_error(e)
        _state.update(found=found, error=err)
        if err is None:   # (a failed check, e.g. offline, is tried again within the hour)
            set_conf(update_last_check=_today().isoformat(), update_found=_remembered(found))
        _changed()
        if found and (manual or not _skipped(found)):
            _ask_when_free(manual)
        elif manual and err:
            _message("Couldn't check for updates", err, warn=True)

    _bg(work, done)


def _plain_error(e: Exception) -> str:
    s = str(e)
    if type(e).__name__ == "NetworkError":   # Anki's own (the AnkiWeb check)
        return "No connection to AnkiWeb right now."
    if "ConnectionError" in type(e).__name__ or "Max retries" in s or "Name or service" in s or "getaddrinfo" in s:
        return "No connection to the internet right now."
    if "Timeout" in type(e).__name__:
        return "The update server took too long to answer."
    if "403" in s or "429" in s:
        return "The update server is busy. Try again in a while."
    return "Something went wrong while checking. Try again later."


def _remembered(found: dict | None) -> dict | None:
    """What's kept of a found update until the next check (so Profile still offers it after a restart)."""
    if not found:
        return None
    keep = {k: found.get(k) for k in ("source", "version", "url", "sha_url", "id", "modified")}
    keep["notes"] = str(found.get("notes") or "")[:3000]
    return keep


def _restore_found() -> None:
    f = conf().get("update_found")
    if not isinstance(f, dict) or _state.get("found") or f.get("source") != source():
        return
    if f.get("source") == "github":
        ok = newer(str(f.get("version") or ""), current_version()) and _from_repo(str(f.get("url") or ""))
    else:
        try:
            ok = not mw.addonManager.addon_meta(here()).is_latest(int(f.get("modified") or 0))
        except Exception:
            ok = False
    if ok:
        _state["found"] = dict(f)
    else:
        set_conf(update_found=None)


def _key(found: dict) -> str:
    return found["version"] if found.get("source") == "github" else f"ankiweb:{found.get('modified')}"


def _skipped(found: dict) -> bool:
    return str(conf().get("update_skip") or "") == _key(found)


# ------------------------------------------------------------------ asking
def _calm() -> bool:
    """A moment an unrequested question won't interrupt: a profile open, Anki's main window in front and
    on the home or study screen (not mid-review, not typing in Add or Browse, no other dialog up)."""
    from aqt.qt import QApplication

    return (mw.col is not None and mw.state in ("deckBrowser", "overview") and mw.isActiveWindow()
            and QApplication.activeModalWidget() is None and QApplication.activePopupWidget() is None)


def _ask_when_free(manual: bool) -> None:
    global _pending_prompt
    if manual:
        QTimer.singleShot(0, lambda: ask(manual=True))
        return
    _pending_prompt = True
    _try_pending()


def _try_pending() -> None:
    global _pending_prompt
    if not _pending_prompt:
        return
    if _calm():
        _pending_prompt = False
        QTimer.singleShot(0, lambda: ask(manual=False))
    else:
        QTimer.singleShot(20_000, _try_pending)   # look again shortly (cheap)


def _on_state(new_state, _old) -> None:
    if _pending_prompt and new_state in ("deckBrowser", "overview"):
        QTimer.singleShot(1500, _try_pending)   # once you've settled on the new screen


class UpdateDialog(QDialog):
    """Lumen X is ready. [Skip This Version] … [Not Now] [Update]"""

    SKIP, LATER, UPDATE = 2, 0, 1

    def __init__(self, found: dict, parent=None, manual: bool = True) -> None:
        super().__init__(parent or mw)
        self.setWindowTitle("Update Lumen")
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.choice = self.LATER
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(8)
        v = found.get("version")
        title = QLabel(f"Lumen {v} is ready" if v else "A new version of Lumen is ready")
        f = title.font()
        f.setPointSizeF(f.pointSizeF() * 1.3)
        f.setBold(True)
        title.setFont(f)
        lay.addWidget(title)
        where = "AnkiWeb" if found.get("source") == "ankiweb" else "Lumen's release page"
        sub = QLabel(f"You have {current_version()}. It comes from {where}. Nothing changes until you choose Update, "
                     "and your settings, keys and progress stay as they are.")
        sub.setWordWrap(True)
        sub.setObjectName("lumenUpdateSub")
        lay.addWidget(sub)
        notes = re.sub(r"(?i)^\s*#+\s*what['’]?s\s+new\s*\n", "", (found.get("notes") or "").strip()).strip()   # (we title it ourselves)
        if notes:
            lay.addSpacing(4)
            head = QLabel("What's new")
            hf = head.font()
            hf.setBold(True)
            head.setFont(hf)
            lay.addWidget(head)
            box = QTextBrowser()
            box.setOpenLinks(False)   # links open in your browser, and only web (https) ones
            box.anchorClicked.connect(lambda u: u.scheme() == "https" and QDesktopServices.openUrl(u))
            box.setMarkdown(notes)
            box.setMinimumHeight(120)
            box.setMaximumHeight(260)
            box.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            lay.addWidget(box)
        lay.addSpacing(8)
        row = QHBoxLayout()
        skip = QPushButton("Skip This Version")
        later = QPushButton("Not Now")
        go = QPushButton("Update")
        for b in (skip, later, go):
            b.setAutoDefault(False)
        skip.clicked.connect(lambda: self._done(self.SKIP))
        later.clicked.connect(lambda: self._done(self.LATER))
        go.clicked.connect(lambda: self._done(self.UPDATE))
        row.addWidget(skip)
        row.addStretch(1)
        row.addWidget(later)
        row.addWidget(go)
        lay.addLayout(row)
        self.setMinimumWidth(460)
        if manual:   # you asked for it: Update is the default
            go.setDefault(True)
            go.setFocus()
        else:
            # It came to you: a key you were already pressing (Space for the next card, Enter in a field) must
            # never count as Update. Not Now is the default, and Update can be pressed after a moment.
            later.setDefault(True)
            later.setFocus()
            go.setEnabled(False)
            QTimer.singleShot(1200, lambda: go.setEnabled(True))

    def _done(self, choice: int) -> None:
        self.choice = choice
        self.accept()


_open_dialog: UpdateDialog | None = None


def ask(manual: bool = True) -> None:
    """The one place an update can start: this question, answered with Update."""
    global _open_dialog
    found = _state.get("found")
    if not found or _state.get("installed") or mw.col is None:
        return
    if _open_dialog is not None:
        try:
            from aqt import sip

            if not sip.isdeleted(_open_dialog):
                return _open_dialog.raise_()
        except Exception:
            return
        _open_dialog = None
    parent = mw
    try:
        from . import profile

        if manual and profile._dlg is not None and profile._dlg.isVisible():
            parent = profile._dlg   # from Profile ▸ Updates: over that window
    except Exception:
        pass
    dlg = UpdateDialog(found, parent, manual=manual)
    _open_dialog = dlg

    def finished(_r) -> None:
        global _open_dialog
        _open_dialog = None
        if dlg.choice == UpdateDialog.UPDATE:
            install(found)
        elif dlg.choice == UpdateDialog.SKIP:
            set_conf(update_skip=_key(found))
            _changed()

    dlg.finished.connect(finished)
    dlg.open()


# ------------------------------------------------------------------ installing (only from ask())
def _flush_settings() -> None:
    try:
        from .util import _flush_backup

        _flush_backup()   # (a copy of your settings and keys outside the add-on folder, just in case)
    except Exception:
        pass


def install(found: dict) -> None:
    if source() == "dev":
        return _message("Not updated", "This copy of Lumen is linked to a folder you're working in, so it isn't updated automatically.", warn=True)
    _flush_settings()
    if found.get("source") == "ankiweb":
        return _install_ankiweb(found)
    return _install_github(found)


def _install_ankiweb(found: dict) -> None:
    from aqt.addons import InstallOk, download_addons

    def done(log) -> None:
        ok = any(isinstance(r, InstallOk) for _id, r in log)
        _after_install(ok, None)

    download_addons(mw, mw.addonManager, [int(found["id"])], done)


def _fetch(url: str, limit: int) -> bytes:
    import requests

    with requests.get(url, headers={"User-Agent": UA["User-Agent"]}, timeout=(6, 60), stream=True) as r:
        r.raise_for_status()
        if not r.url.startswith("https://"):
            raise ValueError("insecure download")
        buf = io.BytesIO()
        for chunk in r.iter_content(64 * 1024):
            buf.write(chunk)
            if buf.tell() > limit:
                raise ValueError("The download is far bigger than Lumen; it was stopped.")
        return buf.getvalue()


def verify(data: bytes, version: str, sha_text: str = "") -> str | None:
    """None if this is a sound Lumen package for `version`; else what's wrong (in plain words)."""
    if sha_text:
        m = re.search(r"\b[0-9a-fA-F]{64}\b", sha_text)
        if not m or m.group(0).lower() != hashlib.sha256(data).hexdigest():
            return "The download didn't match its checksum, so it wasn't installed."
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        names = set(z.namelist())
        man = json.loads(z.read("manifest.json"))
    except Exception:
        return "The download isn't a Lumen package."
    if man.get("package") != PACKAGE or "__init__.py" not in names:
        return "The download isn't a Lumen package."
    got = str(man.get("human_version") or "")
    if not newer(got, current_version()):
        return "The download isn't newer than the Lumen you have."
    if version and vtuple(got) != vtuple(version):
        return "The download doesn't match the version on the release page."
    for n in names:
        if n.startswith("/") or ".." in n.split("/") or n == "meta.json" or n.startswith("user_files/"):
            return "The download has files Lumen wouldn't ship, so it wasn't installed."
    return None


def _install_github(found: dict) -> None:
    if here() != PACKAGE:
        return _message("Not updated", "This copy of Lumen isn't installed under its usual name, so it can't be updated from a file.", warn=True)
    mw.progress.start(label="Downloading Lumen…", parent=mw)

    def work():
        data = _fetch(found["url"], MAX_BYTES)
        sha = _fetch(found["sha_url"], 4096).decode("utf8", "replace") if found.get("sha_url") else ""
        return data, sha

    def done(fut) -> None:
        mw.progress.finish()
        try:
            data, sha = fut.result()
        except Exception as e:  # noqa: BLE001
            return _after_install(False, _plain_error(e).replace("checking", "downloading"))
        bad = verify(data, found.get("version") or "", sha)
        if bad:
            return _after_install(False, bad)
        from aqt.addons import InstallOk

        try:
            res = mw.addonManager.install(io.BytesIO(data))
        except Exception:  # noqa: BLE001
            res = None
        _after_install(isinstance(res, InstallOk), None)

    _bg(work, done)


def _after_install(ok: bool, why: str | None) -> None:
    if ok:
        _state.update(found=None, error=None, installed=True)
        set_conf(update_found=None)
        _changed()
        _message("Lumen is updated", "Restart Anki to start using the new version. Your settings and keys are kept.")
    elif not os.path.exists(os.path.join(mw.addonManager.addonsFolder(here()), "__init__.py")):
        # Anki had already moved the old copy to the trash when installing failed
        _message("Lumen couldn't finish updating", "Install Lumen again (from AnkiWeb or its release page) and restart Anki. "
                 "Your settings and keys come back on their own.", warn=True)
    else:
        _message("Lumen wasn't updated", (why or "The update couldn't be installed.") + " Your current version is unchanged.", warn=True)


def _message(title: str, text: str, warn: bool = False) -> None:
    from aqt.utils import showInfo, showWarning

    (showWarning if warn else showInfo)(text, parent=mw, title=title)


# ------------------------------------------------------------------ for the Profile window
def on_change(fn) -> None:
    if fn not in _listeners:
        _listeners.append(fn)


def off_change(fn) -> None:
    if fn in _listeners:
        _listeners.remove(fn)


def _changed() -> None:
    v = view()
    for fn in list(_listeners):
        try:
            fn(v)
        except Exception:
            pass


def _nice_date(iso: str) -> str:
    try:
        d = datetime.date.fromisoformat(iso)
    except ValueError:
        return ""
    t = _today()
    if d == t:
        return "today"
    if d == t - datetime.timedelta(days=1):
        return "yesterday"
    if (t - d).days < 7:
        return d.strftime("%A")
    return f"{d.strftime('%B')} {d.day}"


def view() -> dict:
    """What Profile ▸ Updates shows."""
    c = conf()
    src = source()
    found = _state.get("found")
    last = _nice_date(str(c.get("update_last_check") or ""))
    if src == "dev":
        status = "Linked to a folder you're working in, so it isn't updated automatically."
    elif src == "none":
        # (no release page baked into this copy: say how to update instead of promising a check)
        status = "Installed from a file. To update, install the newer lumen.ankiaddon the same way; your settings and keys stay."
    elif _state.get("installed"):
        status = "Updated. Restart Anki to start using it."
    elif _state["checking"]:
        status = "Checking…"
    elif found:
        status = (f"Lumen {found['version']} is available." if found.get("version") else "A new version is available.") + " Nothing installs until you choose Update."
    elif _state.get("error"):
        status = _state["error"]
    else:
        status = f"Up to date. Last checked {last}." if last else ("Not checked yet. Lumen looks every Saturday." if c.get("update_check", True) else "Not checked yet.")
    return {
        "version": current_version(),
        "source": src,
        "from": {"ankiweb": "AnkiWeb", "github": "Lumen's release page"}.get(src, ""),
        "auto": bool(c.get("update_check", True)),
        "checking": bool(_state["checking"]),
        "found": bool(found),
        "foundVersion": (found or {}).get("version") or "",
        "status": status,
        "can": src in ("ankiweb", "github") and not _state.get("installed"),
    }


def set_auto(on: bool) -> None:
    set_conf(update_check=bool(on))
    if on:
        _first_run_mark()
    _changed()


# ------------------------------------------------------------------ setup
def _start(*_a) -> None:
    global _timer
    _first_run_mark()
    try:
        _restore_found()
    except Exception:
        pass
    if _timer is None:
        _timer = QTimer(mw)
        _timer.setInterval(60 * 60 * 1000)   # hourly: Anki left open overnight still checks on Saturday
        _timer.timeout.connect(_tick)
        _timer.start()
    QTimer.singleShot(45_000, _tick)   # after startup has settled, never in its way


def setup() -> None:
    gui_hooks.profile_did_open.append(_start)
    gui_hooks.state_did_change.append(_on_state)
