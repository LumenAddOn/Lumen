"""Where Lumen keeps secrets: API keys and sign-in tokens.

Not in the add-on config. Anki shows that file in Tools → Add-ons → Config (people
screenshot it when asking for help), writes it with ordinary permissions, and puts
the old copy in the Trash on every update. Secrets live in the add-on's user_files
folder instead (kept across updates):
- written atomically and owner-only from the first byte (0600 file, 0700 folder);
- on Windows, also encrypted for your Windows account with DPAPI (chmod means
  little there, and Anki's folder roams with school profiles);
- read back through a copy kept in memory, which is the authority while Anki runs,
  so the interface never waits on a file another thread is writing.
Keys you typed into the add-on config yourself are moved here the next time Anki
starts. Removing Lumen deletes this folder (see __init__: the uninstall hook).
"""

from __future__ import annotations

import base64
import json
import os
import re
import stat
import sys
import tempfile
import threading
import time

_lock = threading.RLock()
_cache: dict[str, dict] = {}
_LOCAL = re.compile(r"^http://(127\.0\.0\.1|localhost):\d{1,5}(/.*)?$")
TEST_VARS = ("LUMEN_TEST_SIWC_ISSUER", "LUMEN_TEST_OPENAI_BASE", "LUMEN_TEST_GROQ_BASE", "LUMEN_TEST_OPENROUTER_BASE",
             "LUMEN_TEST_OPENROUTER_AUTH", "LUMEN_TEST_OLLAMA_BASE", "LUMEN_TEST_LMSTUDIO_BASE", "LUMEN_TEST_GEMINI_BASE")


# ====================================================================== test mode
def test_dir() -> str:
    d = os.environ.get("LUMEN_TEST_STATE_DIR") or ""
    return d if d and os.path.isabs(d) else ""


def test_url(name: str) -> str:
    """A test-only override (a fake server on this computer). Honoured only with a separate test
    state folder, and only for local addresses: a stray environment variable can never send a key
    or token anywhere else, or mix test tokens with real ones."""
    v = (os.environ.get(name) or "").rstrip("/")
    return v if v and test_dir() and _LOCAL.match(v) else ""


def test_mode() -> bool:
    return bool(test_dir()) and any(test_url(n) for n in TEST_VARS)


# ====================================================================== the folder
def secret_dir() -> str:
    return test_dir() or os.path.join(os.path.dirname(os.path.abspath(__file__)), "user_files", "signin")


def _private_dir(path: str) -> None:
    os.makedirs(path, mode=0o700, exist_ok=True)
    if os.name != "nt":
        try:
            os.chmod(path, 0o700)
        except OSError:
            pass


# ====================================================================== Windows: DPAPI
def _dpapi(data: bytes, protect: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    fn.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                   ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    fn.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    buf = ctypes.create_string_buffer(data, len(data))
    src = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = Blob()
    # 0x1: CRYPTPROTECT_UI_FORBIDDEN (never show a prompt)
    if not fn(ctypes.byref(src), None, None, None, None, 0x1, ctypes.byref(out)):
        raise OSError("DPAPI failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(out.pbData, ctypes.c_void_p))


_MAGIC = b"LUMEN-DPAPI1:"


def _encode(data: dict) -> bytes:
    raw = json.dumps(data, separators=(",", ":")).encode("utf-8")
    if sys.platform == "win32":
        try:
            return _MAGIC + base64.b64encode(_dpapi(raw, True))
        except Exception:  # noqa: BLE001
            pass   # never lose a just-rotated token over this: fall back to the owner-only file
    return raw


def _decode(blob: bytes) -> dict:
    if blob.startswith(_MAGIC):
        blob = _dpapi(base64.b64decode(blob[len(_MAGIC):]), False)
    d = json.loads(blob.decode("utf-8"))
    return d if isinstance(d, dict) else {}


# ====================================================================== read / write
def read(path: str) -> dict:
    """The saved record (a copy), or {} when there is none or it can't be read safely."""
    with _lock:
        if path in _cache:
            return json.loads(json.dumps(_cache[path]))
        try:
            st = os.lstat(path)
        except OSError:
            return {}
        # never follow a link someone else planted, never read a device or folder
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
            return {}
        if os.name != "nt":
            if hasattr(os, "getuid") and st.st_uid != os.getuid():
                return {}
            if st.st_mode & 0o077:
                try:
                    os.chmod(path, 0o600)   # put loose permissions back (e.g. after a backup restore)
                except OSError:
                    pass
        try:
            with open(path, "rb") as f:
                d = _decode(f.read())
        except Exception:  # noqa: BLE001
            return {}
        _cache[path] = d
        return json.loads(json.dumps(d))


def write(path: str, data: dict) -> None:
    """Atomic, owner-only from the first byte (mkstemp makes the file 0600), fsynced, then
    swapped in. The copy in memory is updated first: it's what Lumen uses even if Windows briefly
    refuses the swap because something else has the file open."""
    with _lock:
        _cache[path] = json.loads(json.dumps(data))
        folder = os.path.dirname(path)
        _private_dir(folder)
        fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=folder)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(_encode(data))
                f.flush()
                os.fsync(f.fileno())
            for attempt in range(6):
                try:
                    os.replace(tmp, path)
                    break
                except PermissionError:
                    if attempt == 5:
                        raise
                    time.sleep(0.05 * (attempt + 1))
            if os.name != "nt":
                try:
                    dfd = os.open(folder, os.O_RDONLY)
                    try:
                        os.fsync(dfd)
                    finally:
                        os.close(dfd)
                except OSError:
                    pass
        finally:
            if os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass


def forget_all() -> None:
    """Remove every saved secret (Lumen is being uninstalled)."""
    import shutil

    with _lock:
        _cache.clear()
        shutil.rmtree(secret_dir(), ignore_errors=True)


# ====================================================================== API keys
def _keys_file() -> str:
    return os.path.join(secret_dir(), "keys.json")


def key(name: str) -> str:
    return str(read(_keys_file()).get(name) or "").strip()


def set_key(name: str, value: str) -> None:
    with _lock:
        d = read(_keys_file())
        value = (value or "").strip()
        if value:
            d[name] = value
        else:
            d.pop(name, None)
        write(_keys_file(), d)
        _backup_keys(d)


# ---- a copy of your API keys outside the add-on folder, so reinstalling Lumen doesn't mean typing them
# again (you asked for this). Same protection as the store itself: written atomically, owner-only, and on
# Windows encrypted for your Windows account. Only API keys: sign-ins (ChatGPT) are a click to redo, and
# end at OpenAI when Lumen is removed. A key you remove in Profile is removed here too. It stays if you
# uninstall Lumen; delete lumen/keys.json in Anki's folder (or remove the keys in Profile first) to erase it.
def backup_file() -> str:
    if test_dir():
        return os.path.join(test_dir(), "keys-backup.json")
    try:
        from aqt import mw

        return os.path.join(mw.pm.base, "lumen", "keys.json")
    except Exception:  # noqa: BLE001
        return ""


def _backup_keys(d: dict) -> None:
    path = backup_file()
    if not path:
        return
    try:
        _private_dir(os.path.dirname(path))
        write(path, dict(d))
    except Exception:  # noqa: BLE001  (never in the way of saving the key itself)
        pass


def restore_keys() -> bool:
    """A fresh install with no keys yet: bring back the ones from the backup. True if any came back."""
    path = backup_file()
    try:
        if not path:
            return False
        if not os.path.exists(path):   # keys saved by a Lumen from before this backup existed: copy them now
            with _lock:
                have = read(_keys_file())
                if have:
                    _backup_keys(have)
            return False
        with _lock:
            have = read(_keys_file())
            if have:   # the store already has keys: it's the authority (and the copy is brought up to date)
                if read(path) != have:
                    _backup_keys(have)
                return False
            saved = {k: v for k, v in read(path).items() if isinstance(v, str) and v.strip()}
            if saved:
                write(_keys_file(), saved)
            return bool(saved)
    except Exception:  # noqa: BLE001
        return False


def migrate(names: list[str]) -> None:
    """Keys typed into the add-on config (now, or by an older Lumen) move here, and the
    config is blanked so they no longer show in Anki's config editor."""
    from .util import conf, set_conf

    c = conf()
    moved = {n: str(c.get(n) or "").strip() for n in names if str(c.get(n) or "").strip()}
    if not moved:
        return
    for n, v in moved.items():
        set_key(n, v)
    set_conf(**{n: "" for n in moved})
