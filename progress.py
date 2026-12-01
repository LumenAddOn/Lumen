"""Study progress bar (optional; config review_progress, off by default).

While you review, a small capsule at the bottom of the review screen (just above the answer buttons) stands in for Anki's "5 + 3 + 15"
under Show Answer: the cards you've answered since you started (grey), then the new (blue), learning
(red) and review (green) cards still to go, each as wide as its share. Point at it for the numbers.
Turned on in Customize.

The capsule lives in the review screen's top row (web/progress.js + progress.css, shared with the
high-yield badge); after every question this module sends it fresh numbers, and the bottom bar hides
Anki's counts. Nothing here may ever get in the way of reviewing: every hook swallows its own errors,
and if anything goes wrong Anki's own counts come back."""

from __future__ import annotations

import json
import time

from aqt import gui_hooks, mw

from .util import WEB, conf, set_conf

# when this study session began (ms, like revlog ids) · whether the bar may be showing
_s = {"start": 0, "on": False}


def enabled() -> bool:
    c = conf()
    return bool(c.get("review_progress", False)) and bool(c.get("restyle_ui", True))


def set_enabled(on: bool) -> None:
    set_conf(review_progress=bool(on))
    apply()


def apply() -> None:
    """The setting changed: the review that's open now (if any) gets the bar, or its counts back."""
    push()


def _clear(web=None) -> None:
    _s["on"] = False
    for w in (getattr(mw, "web", None), getattr(mw, "bottomWeb", None)):
        if w is not None:
            w.eval("window.lumenProgress ? lumenProgress.clear() : document.documentElement.classList.remove('lumen-progress');")


def push(*_args) -> None:
    """Fresh numbers for the bar after each question: Anki's counts (the card on screen included)
    and how many cards you've answered since this session began."""
    web = getattr(mw, "web", None)
    if web is None or mw.state != "review":
        return
    try:
        v3 = getattr(getattr(mw, "reviewer", None), "_v3", None)
        if not enabled() or v3 is None:
            if _s["on"]:
                _clear(web)
            return
        if not _s["start"]:
            _s["start"] = int(time.time() * 1000)
        idx, (new, learn, review) = v3.counts()
        # answers since the start (undo takes one back); ease 0 is a reschedule, not an answer
        done = mw.col.db.scalar("select count() from revlog where id > ? and ease > 0", _s["start"]) or 0
        data = {"new": int(new), "learn": int(learn), "review": int(review), "done": int(done), "cur": int(idx)}
        web.eval(f"window.lumenProgress && lumenProgress.set({json.dumps(data)});")
        mw.bottomWeb.eval("document.documentElement.classList.add('lumen-progress');")   # Anki's counts step aside
        _s["on"] = True
    except Exception:
        try:
            _clear(web)   # Anki's own counts come back
        except Exception:
            pass


# ------------------------------------------------------------------ hooks
def _on_state(new_state: str, old_state: str) -> None:
    # state_will_change, so it's set before the first card is shown (state_did_change comes after it)
    if new_state == "review" and old_state not in ("review", "resetRequired"):
        _s["start"] = int(time.time() * 1000)


def _on_will_set_content(web_content, context) -> None:
    """The review screen gets the top row (the capsule and the high-yield badge); the bottom bar, the rule
    that hides Anki's counts (Lumen's own styling is in there too, so not when Restyle is off)."""
    try:
        name = type(context).__name__
        if name not in ("Reviewer", "ReviewerBottomBar") or not conf().get("restyle_ui", True):
            return
        web_content.css.append(f"{WEB}/progress.css")
        if name == "Reviewer":
            web_content.js.append(f"{WEB}/progress.js")
            return
        _s["on"] = enabled()
        if _s["on"]:   # the counts are hidden from the first paint; the capsule arrives with the first card
            web_content.head += "<script>document.documentElement.classList.add('lumen-progress');</script>"
    except Exception:
        pass


def _on_js(handled, message: str, context):
    if message.startswith("lumen:progress:"):
        if message.startswith("lumen:progress:enable:"):
            try:
                set_enabled(message.endswith("1"))
            except Exception:
                pass
        return (True, None)
    return handled


def setup() -> None:
    gui_hooks.state_will_change.append(_on_state)
    gui_hooks.webview_will_set_content.append(_on_will_set_content)
    gui_hooks.reviewer_did_show_question.append(push)
    gui_hooks.webview_did_receive_js_message.append(_on_js)
