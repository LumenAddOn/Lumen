"""Smooth scrolling through cards in the Browse window.

Every time the selected row changes, Anki saves the note you were on and loads
the next one into the editor (with a "Processing…" popup if that queues up).
Holding ↓ or flicking through cards does that for every row you pass.

This coalesces rapid changes: a single click or keypress still loads
instantly, but while you're moving quickly only the card you stop on is
loaded, ~0.1 s after you stop. Nothing about saving changes is skipped:
Anki's own handler still runs (and saves first) for the final card.
"""

from __future__ import annotations

import time

from aqt import gui_hooks
from aqt.qt import QTimer

from .util import conf

QUIET_MS = 110      # load once you've paused this long
BURST_S = 0.18      # changes closer together than this count as "moving quickly"
OPEN_S = 0.8        # no deferring this soon after the window opens


def attach(browser) -> None:
    if not conf().get("browser_fast_scroll", True) or getattr(browser, "_lumen_fast", None):
        return
    original = browser.on_all_or_selected_rows_changed   # Anki's (saves the editor first)
    timer = QTimer(browser)
    timer.setSingleShot(True)
    state = {"last": 0.0, "opened": time.monotonic()}

    def flush() -> None:
        if not getattr(browser, "_closeEventHasCleanedUp", False):
            original()

    timer.timeout.connect(flush)

    def changed(*_a) -> None:
        now = time.monotonic()
        if now - state["opened"] < OPEN_S:  # while Browse opens, act exactly as Anki does: its editor isn't ready
            timer.stop()                     # for a deferred load yet (the console said "saveNow is not defined")
            state["last"] = now
            original()
            return
        quick = now - state["last"] < BURST_S
        state["last"] = now
        if not quick and not timer.isActive():
            original()                     # a lone change: load right away, as before
        else:
            timer.start(QUIET_MS)          # a burst: wait until you settle

    browser.on_all_or_selected_rows_changed = changed
    browser._lumen_fast = timer


def setup() -> None:
    gui_hooks.browser_will_show.append(attach)
