"""The one place where remote input turns into something happening in Anki.

Every remote goes through here: a learned key, a game controller button, a mouse button, a wheel step
or a command from the Phone remote. Three layers:

- decide(action, source, ctx, cid) is pure: given a snapshot of the screen it says what to do, and
  never touches Anki. Every rule below has a unit test (tests/test_remote_actions.py).
- context() takes that snapshot (main thread only).
- run(action, source, ...) puts the two together and does the work through Anki's own paths, so an
  answer from a remote is an ordinary review to Anki, its hooks and every other add-on.

Rules, in the order decide() applies them:
1. Paused ("Pause remotes" in the Tools menu): everything is ignored except the phone, which has its
   own on and off.
2. A dialog or another window is open (modal): ignored. Remote input never confirms a dialog.
3. Typing in a field: a text or editing key is ignored, so it reaches the field. Any other input
   first takes the focus out of the field and back to the card, then runs. Back just leaves the field.
4. A phone command for a card that is no longer on screen is refused (stale_card).
5. The finish celebration: Next, Good, Show answer, Again, Hard, Easy, Undo and Back skip to the deck
   list without games. With "Games after a remote finishes a deck" on, Next and Good go on to the games.
6. A game is open: Again, Undo and Back close it. Anything else shows a small hint once per game.
7. A chat or pop-up is open: Back closes it.
8. Reviewing: answers need the answer side; Next and Good on the question side show the answer.
   Study page: Next, Show answer and Start begin studying; Back goes to the deck list.

Only ideas were taken from other remote add-ons (credited in THIRD_PARTY_NOTICES.md); no code.
"""

from __future__ import annotations

import time

# id -> label in settings, in the order the settings list shows them
ACTIONS: dict = {
    "next": "Next",
    "show_answer": "Show answer",
    "again": "Again",
    "hard": "Hard",
    "good": "Good",
    "easy": "Easy",
    "undo": "Undo",
    "back": "Back / Close",
    "replay_audio": "Replay audio",
    "pause_audio": "Pause or resume audio",
    "seek_back": "Back 5 s",
    "seek_forward": "Forward 5 s",
    "scroll_down": "Scroll card down",
    "scroll_up": "Scroll card up",
    "mark": "Mark note",
    "flag": "Flag red",
    "start": "Start studying",
}

SOURCES = ("key", "pad", "mouse", "wheel", "phone")

EASE = {"again": 1, "hard": 2, "good": 3, "easy": 4}

# actions about the card on screen: a phone command carrying a card id is refused when that card is gone
CARD_ACTIONS = frozenset(("next", "show_answer", "again", "hard", "good", "easy", "mark", "flag"))

# reviewing, but between cards (Anki's "transition"): these wait for the next card
_NEEDS_SIDE = frozenset(("next", "show_answer", "again", "hard", "good", "easy", "mark", "flag"))

# review-only helpers: action -> (verb, arg)
_REVIEW_TOOLS = {
    "replay_audio": ("replay_audio", None),
    "pause_audio": ("pause_audio", None),
    "seek_back": ("seek", -5),
    "seek_forward": ("seek", 5),
    "scroll_down": ("scroll", 1),
    "scroll_up": ("scroll", -1),
    "mark": ("mark", None),
    "flag": ("flag", 1),   # red; Anki turns it off when the card is already red
}

# ("hint", id) -> the words shown, once
HINTS = {
    "game_open": "Game open. Press Back, Again or Undo on your remote to close it.",
}

# every reason ("ignore", why) can carry, and what the phone hears for it
REASONS = ("paused", "modal", "typing", "stale_card", "busy", "cant_undo", "not_now", "unknown", "debounce")

# the flags other parts of Lumen report (note()); context() reads them
FLAGS = ("typing", "finale", "game", "popup", "paused")

# The phone's commands (spec 4.6) as actions. "answer" takes an ease from 1 to 4.
PHONE_CMDS = {
    "show_answer": "show_answer",
    "undo": "undo",
    "pause": "back",
    "start": "start",
    "back": "back",
    "replay_audio": "replay_audio",
}


def phone_action(cmd: str, ease=None):
    """A phone command and its ease as an action id, or None when it isn't one."""
    if cmd == "answer":
        if isinstance(ease, bool) or not isinstance(ease, int):
            return None
        return {1: "again", 2: "hard", 3: "good", 4: "easy"}.get(ease)
    return PHONE_CMDS.get(cmd)


def phone_why(why: str) -> str:
    """The reason as one of the phone's four: stale_card, modal, busy, not_now ("" when it worked)."""
    if not why:
        return ""
    return why if why in ("stale_card", "modal", "busy") else "not_now"


# ====================================================================== the decision (pure)
def blank_context() -> dict:
    """A context with every key present: nothing on screen, nothing open. Tests and callers build on it."""
    return {"state": None, "side": None, "cid": None, "typing": False, "finale": False, "game": False,
            "modal": False, "paused": False, "popup": False, "can_undo": None, "focusing": False,
            "finale_games": False, "text_key": False}


def decide(action: str, source: str, ctx: dict, cid=None) -> tuple:
    """PURE. What `action` from `source` means on the screen `ctx` describes.

    Returns (verb, arg):
      ("show_answer", None)        show the answer
      ("answer", 1..4)             answer with that ease
      ("undo", None)               Anki's undo
      ("back", "game")             close the open game
      ("back", "popup")            close the chat or pop-up
      ("back", "typing")           leave the field (and close the chat unless it's kept open)
      ("back", "review")           go to the study page
      ("back", "review_timer")     the same while a Pomodoro focus session runs: pause the timer first,
                                   so leaving needs no confirm dialog (a remote can't answer one)
      ("back", "overview")         go to the deck list
      ("finale", "decks")          skip the finish celebration to the deck list, no games
      ("finale", "games")          end the celebration and go on to the games
      ("start", None)              start studying (the study page's own Start path)
      ("replay_audio", None), ("pause_audio", None), ("seek", -5 | 5), ("scroll", 1 | -1),
      ("mark", None), ("flag", 1)
      ("hint", "<id in HINTS>")    nothing happens; show that hint
      ("ignore", "<reason in REASONS>")
    `cid` (phone only): the card the phone was showing; card actions are refused when it isn't on screen.
    """
    if action not in ACTIONS or source not in SOURCES:
        return ("ignore", "unknown")
    g = ctx.get
    # 1. paused: only the phone, which has its own switch
    if g("paused") and source != "phone":
        return ("ignore", "paused")
    # 2. a dialog or another window: never confirm it
    if g("modal"):
        return ("ignore", "modal")
    # 3. a text or editing key while typing belongs to the field
    if g("typing") and source == "key" and g("text_key"):
        return ("ignore", "typing")
    state, side = g("state"), g("side")
    # 4. the phone's card is gone (answered elsewhere, or the screen moved on)
    if cid is not None and action in CARD_ACTIONS:
        if state != "review" or g("finale") or g("game") or g("cid") != cid:
            return ("ignore", "stale_card")
    # 5. the finish celebration
    if g("finale"):
        if action in ("next", "good") and g("finale_games"):
            return ("finale", "games")
        if action in ("next", "good", "show_answer", "again", "hard", "easy", "undo", "back"):
            return ("finale", "decks")
        return ("ignore", "not_now")
    # 6. a game
    if g("game"):
        if action in ("again", "undo", "back"):
            return ("back", "game")
        return ("hint", "game_open")
    # 3 again, and 7: Back gets out of the innermost thing
    if action == "back":
        if g("typing"):
            return ("back", "typing")
        if g("popup"):
            return ("back", "popup")
    # 8. the screens
    if state == "review":
        return _review(action, side, ctx)
    if state == "overview":
        if action in ("next", "show_answer", "start"):
            return ("start", None)
        if action == "back":
            return ("back", "overview")
        return ("ignore", "not_now")
    return ("ignore", "not_now")


def _review(action: str, side, ctx: dict) -> tuple:
    if action == "back":
        return ("back", "review_timer" if ctx.get("focusing") else "review")
    if action == "undo":
        return ("ignore", "cant_undo") if ctx.get("can_undo") is False else ("undo", None)
    if action == "start":
        return ("ignore", "not_now")
    if action in _NEEDS_SIDE and side not in ("question", "answer"):
        return ("ignore", "busy")
    if action in _REVIEW_TOOLS:
        return _REVIEW_TOOLS[action]
    if side == "question":
        if action in ("next", "show_answer", "good"):
            return ("show_answer", None)
        return ("ignore", "not_now")   # again, hard, easy wait for the answer
    # answer side
    if action == "next":
        return ("answer", 3)
    if action in EASE:
        return ("answer", EASE[action])
    return ("ignore", "not_now")   # show_answer: it's already showing


# ====================================================================== debounce and dedupe (pure)
class Debounce:
    """The same input within `window` seconds is ignored (remotes that send key-down twice, double taps).
    Each input has its own clock; a press inside the window doesn't extend it."""

    def __init__(self, window: float = 0.25, clock=time.monotonic) -> None:
        self.window, self.clock = window, clock
        self._last: dict = {}

    def allow(self, input_id: str) -> bool:
        now = self.clock()
        last = self._last.get(input_id)
        if last is not None and now - last < self.window:
            return False
        self._last[input_id] = now
        if len(self._last) > 256:   # forget long-idle inputs
            self._last = {k: t for k, t in self._last.items() if now - t < self.window}
        return True

    def clear(self) -> None:
        self._last.clear()


class Dedupe:
    """Phone commands by their id: a repeat within `ttl` seconds gets the first result back, and nothing runs."""

    def __init__(self, ttl: float = 60.0, clock=time.monotonic, cap: int = 512) -> None:
        self.ttl, self.clock, self.cap = ttl, clock, cap
        self._seen: dict = {}

    def _prune(self, now: float) -> None:
        self._seen = {k: v for k, v in self._seen.items() if now - v[0] < self.ttl}
        while len(self._seen) > self.cap:
            self._seen.pop(next(iter(self._seen)))

    def get(self, cmd_id: str):
        now = self.clock()
        hit = self._seen.get(cmd_id)
        if hit is None or now - hit[0] >= self.ttl:
            return None
        return hit[1]

    def put(self, cmd_id: str, result) -> None:
        now = self.clock()
        self._seen[cmd_id] = (now, result)
        if len(self._seen) > self.cap:
            self._prune(now)

    def clear(self) -> None:
        self._seen.clear()


# ====================================================================== flags other parts report
_flags: dict = {f: False for f in FLAGS}
_listeners: list = []
_debounce = Debounce()
_dedupe = Dedupe()
_hinted: set = set()


def note(flag: str, on: bool) -> None:
    """Report a flag: "typing" (a field in the main window has focus), "finale", "game", "popup" (a chat
    or Lumen pop-up is open) or "paused" (Pause remotes). Listeners hear about real changes only."""
    if flag not in _flags:
        raise ValueError(f"unknown remote flag {flag!r}")
    on = bool(on)
    if _flags[flag] == on:
        return
    _flags[flag] = on
    changed()


def flags() -> dict:
    return dict(_flags)


def reset_page_flags() -> None:
    """A new page or screen: whatever the old page reported is gone (Pause remotes stays)."""
    was = dict(_flags)
    for f in ("typing", "finale", "game", "popup"):
        _flags[f] = False
    if was != _flags:
        changed()


def subscribe(fn) -> None:
    """Call fn() (main thread) whenever a flag changes; the Phone remote uses it to answer its long poll."""
    if fn not in _listeners:
        _listeners.append(fn)


def unsubscribe(fn) -> None:
    if fn in _listeners:
        _listeners.remove(fn)


def changed() -> None:
    for fn in list(_listeners):
        try:
            fn()
        except Exception as e:   # one bad listener never stops the others
            print(f"Lumen remote: a listener failed: {e!r}"[:300])


def _on_js(handled, message: str, context):
    # lumen:remote:flag:<finale|game|popup>:<0|1>, sent by Lumen's own pages
    if not message.startswith("lumen:remote:flag:"):
        return handled
    parts = message.split(":")
    if len(parts) == 5 and parts[3] in ("finale", "game", "popup") and parts[4] in ("0", "1"):
        try:
            from aqt import mw

            if getattr(context, "web", None) is mw.web or context in (mw.reviewer, mw.overview, mw.deckBrowser):
                note(parts[3], parts[4] == "1")
        except Exception:
            pass
    return (True, None)


_set_up = False


def setup() -> None:
    """Idempotent: remote_input.setup() and phone_server.setup() both call it."""
    global _set_up
    if _set_up:
        return
    _set_up = True
    from aqt import gui_hooks

    gui_hooks.state_did_change.append(lambda *_a: reset_page_flags())
    gui_hooks.webview_did_receive_js_message.append(_on_js)
    gui_hooks.profile_will_close.append(_on_profile_close)
    if hasattr(gui_hooks, "operation_did_execute"):
        gui_hooks.operation_did_execute.append(_after_op)
    from aqt import mw

    if getattr(mw, "web", None) is not None:   # set up after the main window exists
        _watch_page()
    else:
        gui_hooks.main_window_did_init.append(_watch_page)


# A remote's Undo runs while Anki may be in the background (the phone) or behind another window. Anki
# then only marks the review as needing a refresh and dims it until its window gets focus, so the
# undone card wouldn't come back and the next answer would hit a card that isn't first in the queue.
# After an Undo we asked for, the review refreshes at once instead.
_refresh_after = {"undo": False}


def _after_op(changes, handler) -> None:
    if not _refresh_after["undo"]:
        return
    _refresh_after["undo"] = False

    def go() -> None:   # after Anki's own handler (it may run after this one) has marked the review
        try:
            from aqt import mw

            if mw.state != "review":
                return
            rv = mw.reviewer
            if getattr(rv, "_refresh_needed", None) and hasattr(rv, "refresh_if_needed"):
                rv.refresh_if_needed()
            fade_in = getattr(mw, "fade_in_webview", None)
            if callable(fade_in):
                fade_in()
        except Exception:
            pass

    try:
        from aqt.qt import QTimer

        QTimer.singleShot(0, go)
    except Exception:
        go()


def _on_profile_close() -> None:
    _refresh_after["undo"] = False
    reset_page_flags()
    _debounce.clear()
    _dedupe.clear()
    _hinted.clear()


def _watch_page() -> None:
    try:
        from aqt import mw

        mw.web.loadStarted.connect(reset_page_flags)
    except Exception:
        pass


# ====================================================================== the snapshot (main thread)
def _celebrate_held() -> frozenset:
    try:
        from . import celebrate
    except Exception:
        return frozenset()
    fn = getattr(celebrate, "paused_for", None)
    try:
        return frozenset(fn() if callable(fn) else getattr(celebrate, "_held", ()))
    except Exception:
        return frozenset()


def _modal(mw) -> bool:
    from aqt.qt import QApplication

    if QApplication.activeModalWidget() is not None:
        return True
    try:
        from . import takebreak

        win = getattr(takebreak, "_win", None)
        if win is not None and win.isVisible():   # the Schedule window (Postpone, Catch up, Cram)
            return True
    except Exception:
        pass
    active = QApplication.activeWindow()
    # Anki in the background (no active window) is fine: the phone works while you're on the couch.
    # A Lumen window that has nothing a remote could confirm (the Phone remote window) says so with
    # the lumenRemoteOk property, so scanning the code and then reviewing doesn't count as a dialog.
    if active is not None and active is not mw:
        try:
            if active.property("lumenRemoteOk"):
                return False
        except Exception:
            pass
    return active is not None and active is not mw


def _focus_in_side_panel() -> bool:
    try:
        from aqt.qt import QApplication

        from . import sidebar

        dock, w = getattr(sidebar, "_dock", None), QApplication.focusWidget()
        return dock is not None and w is not None and dock.isVisible() and dock.isAncestorOf(w)
    except Exception:
        return False


def _can_undo(mw):
    fn = getattr(mw, "undo_actions_info", None)
    if fn is None:
        return None   # unknown: Undo is allowed and Anki decides
    try:
        return bool(fn().can_undo)
    except Exception:
        return None


def _focusing() -> bool:
    try:
        from . import pomodoro

        return bool(pomodoro.pomo and pomodoro.pomo.focusing())
    except Exception:
        return False


def _finale_games() -> bool:
    try:
        from .util import conf_get

        return bool((conf_get("remote") or {}).get("finale_games", False))
    except Exception:
        return False


def context() -> dict:
    """A snapshot of the screen for decide(). Main thread only."""
    from aqt import mw

    ctx = blank_context()
    state = getattr(mw, "state", None)
    ctx["state"] = state
    if state == "review":
        rv = getattr(mw, "reviewer", None)
        side = getattr(rv, "state", None)
        ctx["side"] = side if side in ("question", "answer") else None
        card = getattr(rv, "card", None)
        ctx["cid"] = getattr(card, "id", None) if card is not None else None
    held = _celebrate_held()
    ctx["typing"] = _flags["typing"] or _focus_in_side_panel()
    ctx["finale"] = _flags["finale"] or "finale" in held
    ctx["game"] = _flags["game"] or "game" in held
    ctx["popup"] = _flags["popup"]
    ctx["paused"] = _flags["paused"]
    try:
        ctx["modal"] = _modal(mw)
    except Exception:
        ctx["modal"] = False
    ctx["can_undo"] = _can_undo(mw)
    ctx["focusing"] = _focusing()
    ctx["finale_games"] = _finale_games()
    return ctx


# ====================================================================== doing it (main thread)
_BLUR_JS = ("(function(){var a=document.activeElement;"
            "if(a&&a!==document.body&&a!==document.documentElement&&a.blur)a.blur();})();")
# Lumen's pages expose __lumenRemoteBack() (close the chat or pop-up, or leave the field); until then an
# Escape does the same job in every Lumen pop-up
_BACK_JS = ("(function(){if(window.__lumenRemoteBack)return window.__lumenRemoteBack();"
            "var t=document.activeElement||document.body;"
            "t.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',code:'Escape',bubbles:true,cancelable:true}));})();")
_GAME_CLOSE_JS = "window.__lumenGameClose && window.__lumenGameClose();"
_FINALE_GAMES_JS = ("window.__lumenFinaleSkip ? window.__lumenFinaleSkip(true)"
                    " : (window.pycmd && pycmd('lumen:finale:handoff:1'));")
_FINALE_DECKS_JS = "window.__lumenFinaleSkip && window.__lumenFinaleSkip(false);"
_START_JS = "window.lumenStartStudy ? window.lumenStartStudy() : pycmd('study');"
_SCROLL_JS = ("(function(d){var r=window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches;"
              "window.scrollBy({top:d*0.8*innerHeight,behavior:r?'auto':'smooth'});})(%d);")


def _eval(mw, js: str) -> None:
    mw.web.eval(js)


def _blur(mw) -> None:
    try:
        _eval(mw, _BLUR_JS)
        mw.web.setFocus()
    except Exception:
        pass


def _hint(mw, hid: str) -> bool:
    """Show a hint once per game (each game sheet gets a new id in celebrate)."""
    try:
        from . import celebrate

        key = (hid, celebrate._run.get("id"))
    except Exception:
        key = (hid, None)
    if key in _hinted:
        return False
    _hinted.add(key)
    try:
        from aqt.utils import tooltip

        tooltip(HINTS[hid], period=3500, parent=mw)
    except Exception:
        pass
    return True


def perform(verb: str, arg, ctx: dict) -> None:
    """Do what decide() said, through Anki's own paths. Main thread."""
    from aqt import mw

    rv = getattr(mw, "reviewer", None)
    if verb == "show_answer":
        if hasattr(rv, "_linkHandler"):
            rv._linkHandler("ans")   # what clicking Show Answer does (keeps a typed answer)
        else:
            rv._showAnswer()
    elif verb == "answer":
        if hasattr(rv, "_linkHandler"):
            rv._linkHandler(f"ease{int(arg)}")   # what clicking Anki's answer button does
        else:
            rv._answerCard(int(arg))
    elif verb == "undo":
        _refresh_after["undo"] = True
        if hasattr(mw, "undo"):
            mw.undo()
        else:
            from aqt.operations.collection import undo

            undo(parent=mw)
    elif verb == "back":
        if arg == "game":
            _eval(mw, _GAME_CLOSE_JS)
        elif arg in ("popup", "typing"):
            _eval(mw, _BACK_JS)
            if arg == "typing":
                _blur(mw)
        elif arg in ("review", "review_timer"):
            if arg == "review_timer":
                try:
                    from . import pomodoro

                    pomodoro.pomo.pause()
                except Exception:
                    pass
            mw.moveToState("overview")
        elif arg == "overview":
            mw.moveToState("deckBrowser")
    elif verb == "finale":
        if arg == "games":
            _eval(mw, _FINALE_GAMES_JS)
        else:
            try:
                _eval(mw, _FINALE_DECKS_JS)
            except Exception:
                pass
            mw.moveToState("deckBrowser")   # a new screen also ends the celebration and its games
    elif verb == "start":
        _eval(mw, _START_JS)
    elif verb == "replay_audio":
        rv.replayAudio()
    elif verb == "pause_audio":
        if hasattr(rv, "on_pause_audio"):
            rv.on_pause_audio()
        else:
            from aqt.sound import av_player

            av_player.toggle_pause()
    elif verb == "seek":
        name = "on_seek_backward" if arg < 0 else "on_seek_forward"
        if hasattr(rv, name):
            getattr(rv, name)()
        else:
            from aqt.sound import av_player

            av_player.seek_relative(arg)
    elif verb == "scroll":
        _eval(mw, _SCROLL_JS % (1 if arg > 0 else -1))
    elif verb == "mark":
        rv.toggle_mark_on_current_note()
    elif verb == "flag":
        rv.set_flag_on_current_card(int(arg))
    else:
        raise ValueError(f"unknown verb {verb!r}")


def run(action: str, source: str, cid=None, *, input_id: str | None = None, cmd_id: str | None = None,
        text_key: bool = False) -> dict:
    """Main thread. Snapshot, decide, then do it.

    cid: the phone's card id (stale card check). input_id: which physical input (e.g. "key:PgDown",
    "pad:0"): the same one within 250 ms is ignored. cmd_id: the phone's command id: a repeat within
    60 s returns the first result without acting. text_key: the input is a text or editing key (rule 3).
    Returns {"ok": bool, "why": "" or a reason or hint id, "verb": verb, "state": context()}.
    """
    if cmd_id is not None:
        first = _dedupe.get(cmd_id)
        if first is not None:
            return first
    if input_id is not None and not _debounce.allow(input_id):
        return {"ok": False, "why": "debounce", "verb": "ignore", "state": context()}
    ctx = context()
    ctx["text_key"] = bool(text_key)
    verb, arg = decide(action, source, ctx, cid)
    ok, why = False, ""
    if verb == "ignore":
        why = str(arg)
    elif verb == "hint":
        why = str(arg)
        if source != "phone":   # the phone shows its own screen for a game
            from aqt import mw

            _hint(mw, why)
    else:
        try:
            if ctx.get("typing") and verb != "back":
                from aqt import mw

                _blur(mw)   # out of the field and back to the card, then act
            perform(verb, arg, ctx)
            ok = True
        except Exception as e:
            print(f"Lumen remote: {action} from {source} failed: {e!r}"[:300])
            why = "busy"
    after = context()
    after.pop("text_key", None)
    out = {"ok": ok, "why": why, "verb": verb, "state": after}
    if cmd_id is not None:
        _dedupe.put(cmd_id, out)
    return out
