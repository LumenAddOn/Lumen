from __future__ import annotations

import html
import json
import os
import re

from aqt import mw

try:
    from anki.utils import strip_html as _strip_html
except ImportError:  # very old Anki
    from anki.utils import stripHTML as _strip_html  # type: ignore

ADDON = mw.addonManager.addonFromModule(__name__)
WEB = f"/_addons/{ADDON}/web"

THEMES = ["pines", "system", "glass", "midnight", "sakura", "forest", "fjord", "ember", "custom"]
PICTURE_THEMES = ("pines", "custom")   # drawn over a picture (Lumen's own, or yours)
# Each theme's name, the same in Tools > Lumen > Theme and the Cmd+K bar (the menu adds "(light/dark)" to Follow Anki)
THEME_LABELS = {
    "pines": "Misty pines",
    "system": "Follow Anki",
    "glass": "Glass",
    "midnight": "Midnight",
    "sakura": "Sakura",
    "forest": "Forest",
    "fjord": "Fjord",
    "ember": "Ember",
    "custom": "Your picture",
}

# Qt's Ctrl is the Command key on a Mac; Apple writes modifiers as symbols, in the order Control, Option, Shift,
# Command (Qt's Meta is the Control key there)
_MAC_MODS = (("meta", "⌃"), ("alt", "⌥"), ("shift", "⇧"), ("ctrl", "⌘"))


def key_label(seq: str) -> str:
    """A shortcut as it reads on this computer, from Qt's portable form: "Ctrl+Shift+L" stays as it is on Windows
    and Linux and becomes "⇧⌘L" on a Mac (what the Mac's own menus show for the same key)."""
    import sys

    if sys.platform != "darwin":
        return seq
    parts = [p.strip() for p in seq.split("+")]
    mods, key = {p.lower() for p in parts[:-1]}, parts[-1]
    return "".join(sym for name, sym in _MAC_MODS if name in mods) + key


def script_json(value) -> str:
    """JSON for a <script> inside page HTML: "<", ">" and "&" are escaped, so text such as a deck
    named "</script><script>…" can never end the script early (json.dumps alone doesn't do that)."""
    return json.dumps(value).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


# The add-on config, read once and kept in memory. Anki's getConfig opens and parses two
# files on every call, and some callers run on every Qt event or Browse row. The only
# writers are set_conf below and Anki's own config editor (which tells us through
# setConfigUpdatedAction), so the copy here is never stale. It's also kept as JSON text:
# parsing that is the cheapest way to hand out a fresh copy.
_cfg: tuple | None = None   # (dict, the same as JSON)
import threading as _threading  # noqa: E402

_cfg_lock = _threading.RLock()   # a background read never caches a half-written config


def _remember(c: dict) -> tuple:
    global _cfg
    c = json.loads(json.dumps(c))
    with _cfg_lock:
        _cfg = (c, json.dumps(c))
        return _cfg


def _state() -> tuple:
    c = _cfg
    if c is None:
        with _cfg_lock:
            c = _cfg if _cfg is not None else _remember(mw.addonManager.getConfig(__name__) or {})
    return c


def _load() -> dict:
    return _state()[0]


def conf() -> dict:
    """A copy of the whole config: safe to change (set_conf and others do)."""
    return json.loads(_state()[1])


def conf_get(key: str, default=None):
    """One setting, without copying: read it, don't change what comes back."""
    return _load().get(key, default)


# ---- The look: Lumen's look on Anki's screens, Anki's own look with Lumen's tools, or Anki's own look only
# (Tools > Lumen > Look, Customize > Appearance, Look in the Cmd+K bar). Two settings, not one: restyle_ui keeps its
# meaning everywhere that asks whether Lumen's look is on, and lumen_tools only counts while it's off. So someone who
# had turned the restyle off before there was a choice stays on Anki's own look only (lumen_tools ships false).
LOOKS = ("lumen", "tools", "anki")
LOOK_LABELS = {
    "lumen": "Lumen's look",
    "tools": "Anki's own look, with Lumen's tools",
    "anki": "Anki's own look only",
}


def look(c: dict | None = None) -> str:
    """Which look is on: "lumen", "tools" or "anki" (LOOK_LABELS)."""
    c = _load() if c is None else c
    if c.get("restyle_ui", True):
        return "lumen"
    return "tools" if c.get("lumen_tools", False) is True else "anki"


def look_on() -> bool:
    """Lumen's look is on Anki's screens (its theme, its home screen, its study page)."""
    return look() == "lumen"


def tools_on() -> bool:
    """Lumen's tools are on Anki's screens: the Cmd+K bar, your assistant and its chat, and Explain, Remote and Focus
    in the top bar. With Lumen's look, and with Anki's own look with Lumen's tools."""
    return look() != "anki"


def lumen_home(c: dict | None = None) -> bool:
    """Your decks are Lumen's home screen (Lumen's look, not Anki's original deck list): only then is there a folder
    you're "in" (decknav_at), and the tours have something to show you around."""
    c = _load() if c is None else c
    return look(c) == "lumen" and not c.get("anki_deck_list", False)


TOURS_NEED_LUMEN = "The tours show you around Lumen's home screen: Tools → Lumen → Look → Lumen's look first."


def look_settings(key: str) -> dict:
    """What choosing a look saves."""
    if key == "lumen":
        return {"restyle_ui": True}
    return {"restyle_ui": False, "lumen_tools": key == "tools"}


def invalidate_conf() -> None:
    global _cfg
    _cfg = None


def set_conf(**changes) -> dict:
    with _cfg_lock:   # (the write and the cached copy change together)
        c = conf()
        c.update(changes)
        mw.addonManager.writeConfig(__name__, c)
        _remember(c)
    _backup_soon()
    return c


# ---- your settings survive reinstalling Lumen.
# Updating keeps Anki's copy of the config, but removing Lumen and installing it again (or a
# failed update) starts from the defaults. So every change is also copied, a moment later, to
# a file next to your Anki profiles (outside the add-on folder), and put back on the next start
# if Anki's copy is empty. Keys never go in that file: they live in Lumen's private key store.
_backup = {"pending": False}


def _backup_path() -> str:
    return os.path.join(mw.pm.base, "lumen", "settings.json")


def _secret(key: str) -> bool:
    return "key" in key or key == "gemini_base"


def _write_backup() -> None:
    _backup["pending"] = False
    try:
        data = {k: v for k, v in _load().items() if not _secret(k)}
        path = _backup_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "config": data}, f, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception:  # noqa: BLE001  (a backup must never get in the way)
        pass


def _flush_backup() -> None:
    if _backup["pending"]:
        _write_backup()


def _backup_soon() -> None:
    """Settings often change several at a time (typing in Profile): one write, 1.5 s later."""
    if _backup["pending"]:
        return
    _backup["pending"] = True
    try:
        import threading

        from aqt.qt import QTimer

        def later() -> None:
            QTimer.singleShot(1500, _flush_backup)

        if threading.current_thread() is threading.main_thread():
            later()
        else:
            mw.taskman.run_on_main(later)
    except Exception:  # noqa: BLE001
        _backup["pending"] = False


def _config_edited(_new) -> None:
    """Saved in Tools → Add-ons → Config."""
    invalidate_conf()
    _backup_soon()


def setup_settings() -> None:
    """At add-on load: put your settings back if Anki's copy is gone, and keep the backup current."""
    keep = False
    try:
        meta = mw.addonManager.addonMeta(ADDON)
        path = _backup_path()
        keep = bool(meta.get("config"))
        if not keep and os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                saved = json.load(f).get("config")
            if isinstance(saved, dict) and saved:
                c = mw.addonManager.getConfig(__name__) or {}
                c.update({k: v for k, v in saved.items() if not _secret(k)})
                bg = c.get("custom_bg") or {}
                pic = os.path.join(mw.addonManager.addonsFolder(ADDON), "user_files", "bg", str(bg.get("file") or ""))
                if bg and not os.path.isfile(pic):   # your picture went with the old folder
                    c.pop("custom_bg", None)
                    if c.get("theme") == "custom":
                        c["theme"] = "pines"
                mw.addonManager.writeConfig(__name__, c)
                invalidate_conf()
                keep = True
    except Exception:  # noqa: BLE001  (never stop Lumen from loading over this)
        pass
    if keep:   # once per start too, so the copy exists before you change anything (never defaults over it)
        _backup_soon()
    try:   # your API keys, if this is a fresh install (see vault.backup_file)
        from . import vault

        vault.restore_keys()
    except Exception:  # noqa: BLE001
        pass
    try:
        mw.addonManager.setConfigUpdatedAction(__name__, _config_edited)
    except Exception:  # noqa: BLE001
        pass
    try:
        from aqt import gui_hooks

        gui_hooks.profile_will_close.append(_flush_backup)   # a change made just before closing
    except Exception:  # noqa: BLE001
        pass


def strip(text: str, limit: int = 600) -> str:
    text = re.sub(r"<style.*?</style>|<script.*?</script>", "", text or "", flags=re.S | re.I)
    text = re.sub(r"\[sound:[^\]]+\]", "", text)
    text = html.unescape(_strip_html(text))
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def active_picture() -> dict:
    """The picture theme's picture (Lumen's own, or yours): its colours. {} if none."""
    try:
        from . import background

        return background.active() or {}
    except Exception:
        return {}


def effective_theme() -> str:
    c = _load()
    t = c.get("theme", "pines")
    if t == "pines":
        return "custom"   # a picture theme: drawn exactly like your own picture
    if t == "custom" and not c.get("custom_bg"):
        return "custom"   # your picture is gone (e.g. a fresh install): Lumen's own takes its place
    return t if t in THEMES else "system"


_ANSWER_HR = re.compile(r"<hr[^>]*id=[\"']?answer[\"']?[^>]*>", re.I)


def answer_only(answer_html: str) -> str:
    """Card.answer() usually repeats the front via {{FrontSide}}; keep what's after <hr id=answer>."""
    parts = _ANSWER_HR.split(answer_html or "", maxsplit=1)
    return parts[1] if len(parts) == 2 else answer_html


# (background, text, accent, hairline), mirroring the tokens in web/lumen.css,
# for the few Qt-drawn pieces (sidebar background, splitter, menus).
_QT_COLORS = {
    "glass": ("#f5f5f7", "#1d1d1f", "#0a84ff", "#e0e0e4"),
    "midnight": ("#0f1013", "#f2f2f7", "#4c9dff", "#26272c"),
    "sakura": ("#fdf6f8", "#3a1f2b", "#d6336c", "#efdde3"),
    "forest": ("#0f1712", "#e8f3ea", "#5fd38d", "#223127"),
    "fjord": ("#1b2029", "#eceff4", "#88c0d0", "#2e3440"),
    "ember": ("#fbf7f2", "#2b1d12", "#e8590c", "#ece3d9"),
}


def window_theme() -> str:
    """The theme of what Lumen draws in the main window beside Anki's pages (the Explain bubble): Lumen's theme in
    Lumen's look, and Follow Anki (Anki's own light or dark) in Anki's own look, where Anki's screens show no theme or
    picture. (Lumen's own windows, such as Profile, keep Lumen's theme in every look.)"""
    return effective_theme() if look_on() else "system"


def theme_colors(theme: str | None = None) -> tuple[str, str, str, str]:
    t = theme or effective_theme()
    if t == "custom":
        bg = active_picture()
        base = _QT_COLORS["midnight" if bg.get("dark") else "glass"]
        return (base[0], base[1], bg.get("accent", base[2]), base[3])
    if t == "system":
        try:
            from aqt.theme import theme_manager

            t = "midnight" if theme_manager.night_mode else "glass"
        except Exception:
            t = "glass"
    return _QT_COLORS.get(t, _QT_COLORS["glass"])


# ---- "have tags/notes changed?" without rescanning the collection.
# Caches used to be keyed on col.mod, which moves on every review, so each one was
# rebuilt with a full pass over the notes after every card, work that made Anki's
# own saves wait ("Processing…"). Note count + newest note edit (~7 ms on 30k+
# notes) changes exactly when notes or their tags do.
_fp: dict = {"at": 0.0, "val": None}


def notes_fingerprint():
    import time

    now = time.time()
    if _fp["val"] is None or now - _fp["at"] > 1.5:
        try:
            _fp["val"] = tuple(mw.col.db.first("select count(), max(mod) from notes") or ())
        except Exception:
            _fp["val"] = (now,)
        _fp["at"] = now
    return _fp["val"]
