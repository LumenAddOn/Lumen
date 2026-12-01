"""Sync without the popup: while Anki's window is open, the modal "Syncing…"
dialog (and its busy cursor) is replaced by a small pill in the bottom-right
corner of the main screen, over the startup animation and the home screen
alike. It shows the stage, can be cancelled from there, and turns into
"Up to date ✓" when it's done. Questions that need an answer (full-sync
conflicts, log-in, errors) still come up as dialogs. The sync on quit keeps
Anki's own window, since the main window is closing anyway. Config: sync_pill."""

from __future__ import annotations

import json

from aqt import gui_hooks, mw

from .util import conf, script_json, WEB

_s = {"active": False, "closing": False, "label": "", "done": False, "done_at": 0.0}


def enabled() -> bool:
    return bool(conf().get("sync_pill", True)) and bool(conf().get("restyle_ui", True))


def _taking_over() -> bool:
    return _s["active"] and not _s["closing"]


def state() -> dict:
    import time

    return {"active": _taking_over(), "label": _s["label"], "done": time.time() - _s["done_at"] < 1.0}


def _push(msg: dict) -> None:
    web = getattr(mw, "web", None)
    if web is None:
        return
    try:
        web.eval(f"window.lumenSync && lumenSync({json.dumps(msg)});")
    except Exception:
        pass


# ------------------------------------------------------------------ hooks
def _will_start() -> None:
    if not enabled() or _s["closing"] or not mw.isVisible():
        return
    _s.update(active=True, label="", done=False)
    _push({"state": "syncing", "label": ""})


def _did_finish() -> None:
    if not _s["active"]:
        return
    import time

    _s["active"] = False
    _s["done_at"] = time.time()   # the home screen redraws right after a sync: the new page picks this up
    _push({"state": "done", "label": ""})


def _closing() -> None:
    _s["closing"] = True   # quitting / switching profile: Anki's own window is the right feedback
    if _s["active"]:
        _s["active"] = False
        _push({"state": "hide"})


def _opened() -> None:
    _s["closing"] = False


def on_js(handled, message: str, context):
    if message == "lumen:sync:cancel":
        win = getattr(mw.progress, "_win", None)
        if _taking_over() and win is not None:
            win.wantCancel = True   # Anki's sync checks this and aborts cleanly
            _push({"state": "syncing", "label": "Cancelling…"})
        return (True, None)
    return handled


# ------------------------------------------------------------------ the takeover
def _patch_progress() -> None:
    from aqt.progress import ProgressManager

    if getattr(ProgressManager, "_lumen_sync", False):
        return
    ProgressManager._lumen_sync = True

    orig_show = ProgressManager._showWin
    orig_cursor = ProgressManager._set_busy_cursor
    orig_title = ProgressManager.set_title

    def _showWin(self) -> None:
        if _taking_over():
            return   # no modal window: the pill shows it instead
        orig_show(self)

    def _set_busy_cursor(self) -> None:
        if _taking_over():
            return   # you can keep using the app while it syncs
        orig_cursor(self)

    def set_title(self, title: str) -> None:
        if _taking_over():
            title = (title or "").strip()
            if title and title != _s["label"]:
                _s["label"] = title
                _push({"state": "syncing", "label": title})
            return
        orig_title(self, title)

    ProgressManager._showWin = _showWin
    ProgressManager._set_busy_cursor = _set_busy_cursor
    ProgressManager.set_title = set_title

    # the "Collection sync complete" toast: the pill already says it
    try:
        import aqt.sync as sync_mod
        from aqt.utils import tr

        orig_tip = sync_mod.tooltip

        def tooltip(*a, **k):
            msg = k.get("msg", a[0] if a else "")
            if enabled() and not _s["closing"] and msg == tr.sync_collection_complete():
                return None
            return orig_tip(*a, **k)

        sync_mod.tooltip = tooltip
    except Exception:
        pass


def head() -> str:
    """For main-window pages: carry an in-progress sync across page reloads."""
    if not enabled():
        return ""
    return f"<script>window.LUMEN_SYNC={script_json(state())};</script>"


def scripts() -> list[str]:
    return [f"{WEB}/syncpill.js"]


def setup() -> None:
    _patch_progress()
    gui_hooks.sync_will_start.append(_will_start)
    gui_hooks.sync_did_finish.append(_did_finish)
    gui_hooks.profile_will_close.append(_closing)
    gui_hooks.profile_did_open.append(_opened)
    gui_hooks.webview_did_receive_js_message.append(on_js)
