"""The Lumen home screen (replaces Anki's deck list page content)."""

from __future__ import annotations

import datetime
import json
import time

from aqt import gui_hooks, mw

from . import stats
from .util import conf, script_json, set_conf

DEFAULT_WIDGETS = {
    "today": True, "streak": True, "retention": True, "due": True, "time": False,
    "forecast": True, "heatmap": True,
}
_greeted_this_session = False
_live = {"home": False, "full": False}   # is Lumen's home on screen right now · next refresh must rebuild
_pre: dict = {"data": None, "at": 0.0, "want": None}   # home numbers fetched in the background for the render Anki is about to do


def widgets() -> dict:
    w = dict(DEFAULT_WIDGETS)
    w.update(conf().get("home_widgets") or {})
    return w


def _period(h: int) -> str:
    if 5 <= h < 8:
        return "early"
    if h < 12 and h >= 5:
        return "morning"
    if 12 <= h < 17:
        return "afternoon"
    if 17 <= h < 22:
        return "evening"
    return "night"


# A few ways to say hello for each part of the day. "{n}" is your first name.
PHRASES = {
    "early": ["Rise and shine, {n}", "Up early, {n}", "Good morning, {n}"],
    "morning": ["Good morning, {n}", "Morning, {n}", "Hello, {n}"],
    "afternoon": ["Good afternoon, {n}", "Hey, {n}", "Afternoon, {n}"],
    "evening": ["Good evening, {n}", "Evening, {n}", "Winding down, {n}?"],
    "night": ["Still up, {n}?", "Burning the midnight oil, {n}", "Hello, night owl {n}", "Late one tonight, {n}?"],
}
NO_NAME = {
    "early": ["Rise and shine", "Up early", "Good morning"], "morning": ["Good morning", "Morning", "Hello"],
    "afternoon": ["Good afternoon", "Hey there", "Afternoon"], "evening": ["Good evening", "Evening", "Winding down?"],
    "night": ["Still up?", "Burning the midnight oil", "Hello, night owl", "Late one tonight?"],
}
MOOD = {"early": "waking", "morning": "awake", "afternoon": "awake", "evening": "calm", "night": "sleepy"}


def greeting(consume: bool = True) -> dict:
    """Text + whether to type it out: once per Anki launch, and again
    whenever the part of the day changes. The phrase stays the same within a
    part of the day and varies from day to day. consume=False only looks."""
    global _greeted_this_session
    from . import profile

    now = datetime.datetime.now()
    period = _period(now.hour)
    name = (profile.get().get("name") or "").strip()
    first = name.split()[0] if name else ""
    key = f"{now.date().isoformat()}-{period}"
    options = PHRASES[period] if first else NO_NAME[period]
    text = options[sum(map(ord, key)) % len(options)].replace("{n}", first)
    animate = consume and ((not _greeted_this_session) or conf().get("last_greeting") != key)
    if animate:
        _greeted_this_session = True
        set_conf(last_greeting=key)
    return {
        "text": text,
        "name": first,
        "date": now.strftime("%A, %B ") + str(now.day),
        "period": period,
        "mood": MOOD[period],
        "animate": animate and conf().get("greeting_animation", True),
        "initials": "".join(w[0] for w in name.split()[:2]).upper() if name else "",
    }


def payload(consume_greeting: bool = True, tree=None, later_tree: bool = False) -> dict:
    """Everything the home screen shows. Safe on a background thread.
    tree: a deck_due_tree() Anki already has. later_tree: leave the deck tree
    out and keep just its card counts in "_own" (the render fills it in from Anki's tree)."""
    from . import pomodoro, progress
    from .dashboard import _deck_counts, _deck_tree_from

    c = conf()
    goal = int(c.get("daily_goal", 150))
    p = stats.home_payload(goal)
    data = {
        "greet": greeting(consume_greeting),
        "goal": goal,
        "widgets": widgets(),
        "stats": {k: p[k] for k in ("today", "streak", "best_streak", "retention30", "retention", "forecast", "daily_avg", "heatmap")},
        "ret_span": ret_span(),
        "pomo": {"enabled": pomodoro.enabled()},
        "progress": progress.enabled(),
        "decks": None,
        "pip": True,   # the decks page always has your assistant ("on every screen" off keeps it here only)
        "postpone": postpone_info(p["daily_avg"]),
        "cram": None,
    }
    try:
        from . import cram

        data["cram"] = cram.home_info(mw.col)
        if data["cram"] and data["cram"].get("backlog_in_scope"):
            data["postpone"]["nudge"] = False   # the cram strip offers Catch up itself
    except Exception as e:  # noqa: BLE001
        print("Lumen: cram strip skipped:", repr(e))
        data["cram"] = None
    if not c.get("anki_deck_list", False):
        own = _deck_counts()
        if later_tree:
            data["_own"] = own
        data["decks"] = {
            "decks": None if later_tree else _deck_tree_from(tree if tree is not None else mw.col.sched.deck_due_tree(), own),
            "current": int(mw.col.decks.current()["id"]),
            "favs": [int(x) for x in c.get("fav_decks", [])],
            "code": __import__(__package__ + ".dashboard", fromlist=["x"]).DECK_CODE,   # (the suspend button's)
            "at": c.get("decknav_at"),
            "mode": c.get("decknav_mode", "folders"),
            "sort": c.get("deck_sort", "name"),
            "folders": __import__(__package__ + ".dashboard", fromlist=["x"]).folder_ids_now(),   # empty folders you made
        }
    return data


def postpone_info(daily_avg: float) -> dict:
    """The overdue backlog for the home screen's Postpone banner: how many reviews (all decks) were due
    before today, a usual day lately, and whether to suggest Catch up (a real backlog, not dismissed today)."""
    from . import takebreak

    try:
        n = takebreak.overdue(mw.col)
    except Exception:
        n = 0
    backlog = takebreak.is_backlog(n, daily_avg)
    try:   # (Anki's day, which rolls over at its own hour, not midnight)
        dismissed = str(conf().get("postpone_nudge_dismissed")) == str(mw.col.sched.today)
    except Exception:
        dismissed = False
    return {"overdue": n, "avg": daily_avg, "backlog": backlog, "nudge": backlog and not dismissed}


def _prefetched(deck_browser) -> dict | None:
    """The numbers _renderPage fetched in the background for this render, finished
    off on the main thread (the greeting, and the deck tree from Anki's own copy).
    None if there are none, or anything looks off: then it's done the plain way."""
    data, at = _pre["data"], _pre["at"]
    _pre["data"] = _pre["want"] = None   # (one that turns up after this render is dropped)
    if data is None or time.time() - at > 10:
        return None
    try:
        from .dashboard import _deck_tree_from

        own = data.pop("_own", None)
        if data["decks"] is not None:
            data["decks"]["decks"] = _deck_tree_from(deck_browser._render_data.tree, own)
        data["greet"] = greeting(True)   # (stays here: it remembers when it last typed itself out)
        return data
    except Exception:
        return None


def on_render(deck_browser, content) -> None:
    c = conf()
    if not c.get("restyle_ui", True):
        return
    data = _prefetched(deck_browser) or payload()
    if data["decks"] is not None:
        content.tree = ""  # the home app draws the decks itself
    _live["home"] = True
    # Replace Anki's "studied N cards" line: the tiles cover it.
    content.stats = (
        '<div id="lumen-home-app"></div>'
        f"<script>lumenHomeApp(document.getElementById('lumen-home-app'), {script_json(data)});</script>"
    )
    from . import intro
    if intro.pending():
        content.stats += intro.call()  # first home screen since launch: the boot intro
    from . import coach, onboard
    if onboard.wanted():
        content.stats += onboard.script()  # first run (or a replay): the welcome tour, with its one-time code
    elif coach.pending():
        content.stats += coach.script()  # "Show me around" again


def ret_span() -> int:
    """The Retention tile's span in days: 1 (today), 7 or 30."""
    try:
        n = int(conf().get("retention_span", 30))
    except (TypeError, ValueError):
        n = 30
    return n if n in stats.RETENTION_SPANS else 30


def on_js(handled, message: str, context):
    if message.startswith("lumen:home:ret:"):
        try:
            n = int(message[len("lumen:home:ret:"):])
        except ValueError:
            return (True, None)
        if n in stats.RETENTION_SPANS:
            set_conf(retention_span=n)   # the tile already shows it; this keeps it for next time
        return (True, None)
    if message.startswith("lumen:home:widgets:"):
        upd = json.loads(message[len("lumen:home:widgets:"):])
        set_conf(home_widgets={k: bool(v) for k, v in upd.items() if k in DEFAULT_WIDGETS})
        return (True, None)
    if message.startswith("lumen:home:cram:"):
        from aqt.deckbrowser import DeckBrowser

        if not isinstance(context, DeckBrowser) or mw.col is None:   # only the home screen's strip
            return (True, None)
        _cram_verb(message[len("lumen:home:cram:"):])
        return (True, None)
    if message.startswith("lumen:home:postpone"):
        from aqt.deckbrowser import DeckBrowser

        if not isinstance(context, DeckBrowser) or mw.col is None:   # only the home screen's button and banner
            return (True, None)
        from . import takebreak

        verb = message[len("lumen:home:postpone"):]
        if verb == "":   # the header's Postpone button: Catch up when there's a backlog
            takebreak.open_auto({"kind": "all"})
        elif verb == ":catch":   # the banner's Catch up
            takebreak.open_window({"kind": "all"}, "catch")
        elif verb == ":dismiss":   # the banner's ×: not again today (the page already hid it)
            set_conf(postpone_nudge_dismissed=str(mw.col.sched.today))
        return (True, None)
    return handled


def _cram_verb(verb: str) -> None:
    """The home strip's Cram buttons (spec 8.7)."""
    from . import cram, takebreak

    if verb in ("start", "anyway"):
        cram.start_session(mw)
    elif verb == "more":
        cram.start_session(mw, "more")
    elif verb == "warmup":
        cram.start_session(mw, "warmup")
    elif verb == "review":
        _review_scope()
    elif verb == "catch":
        takebreak.open_window({"kind": "all"}, "catch")
    elif verb == "edit":
        takebreak.open_window({"kind": "all"}, "cram", cram={"edit": True})
    elif verb == "end":
        cram.end_cram(mw)
    elif verb == "done":
        try:
            st = cram.get_state(mw.col)
            for c in st["crams"]:
                if c["status"] == "ended":
                    c["seen_done"] = True
            cram.set_state(st, mw.col)
        except Exception:  # noqa: BLE001
            pass
    elif verb == "undo":
        cram.undo_count()


def _review_scope() -> None:
    """"Review first": the one deck (or the deepest folder holding all of the cram's decks), else stay home."""
    from . import cram

    act = cram.active(mw.col)
    if act is None:
        return
    ids = list(act["scope"].get("folders") or []) + list(act["scope"].get("decks") or [])
    names = [mw.col.decks.name_if_exists(i) for i in ids]
    names = [n for n in names if n]
    if not names:
        return
    parts = [n.split("::") for n in names]
    common = []
    for level in zip(*parts):
        if len(set(level)) != 1:
            break
        common.append(level[0])
    if not common:
        return
    did = mw.col.decks.id_for_name("::".join(common))
    if did:
        mw.col.decks.select(did)
        mw.moveToState("overview")


# ------------------------------------------------------------------ updating in place

# Anki dims the main page (body opacity 0.3) when a change lands while another window has
# focus (an import, a note added from Browse) and undoes it by reloading the page when you
# come back. The home screen updates in place instead of reloading, so it lifts the dim itself.
_UNFADE = ("(function(){var b=document.body;if(!b||!b.style.opacity)return;var f=getComputedStyle(b).opacity;"
           "b.style.removeProperty('opacity');if(f!=='1'&&!matchMedia('(prefers-reduced-motion: reduce)').matches)"
           "b.animate([{opacity:f},{opacity:1}],{duration:260,easing:'ease-out'});})();")


def unfade() -> None:
    try:
        mw.web.eval(_UNFADE)
    except Exception:
        pass


def reload_fully() -> None:
    """For changes the page has to be rebuilt for (theme, background, layout
    switches): the next refresh rebuilds instead of updating in place."""
    _live["full"] = True


def _can_update() -> bool:
    c = conf()
    return (_live["home"] and not _live["full"] and mw.state == "deckBrowser"
            and bool(c.get("restyle_ui", True)) and not c.get("anki_deck_list", False))


def update_in_place(deck_browser=None, flash: int | None = None) -> bool:
    """Fresh numbers and decks into the home screen that's already showing, with no
    reload, so nothing restarts: scroll, your assistant and the greeting stay put."""
    if not _can_update():
        return False
    from aqt.operations import QueryOp

    db = deck_browser or mw.deckBrowser

    def op(col):
        rd = None
        try:   # keep Anki's own copy current too (its deck menus use it)
            from aqt.deckbrowser import RenderData

            rd = RenderData(tree=col.sched.deck_due_tree(), current_deck_id=col.decks.get_current_id(),
                            studied_today=col.studied_today(), sched_upgrade_required=not col.v3_scheduler())
        except Exception:
            pass
        return payload(consume_greeting=False, tree=rd.tree if rd is not None else None), rd

    def done(out) -> None:
        data, rd = out
        if rd is not None:
            db._render_data = rd
        if flash:
            data["flash"] = int(flash)
        if not _can_update():   # you moved on meanwhile
            return
        mw.web.eval(f"window.lumenHomeApp && lumenHomeApp.update ? lumenHomeApp.update({json.dumps(data)}) : null;")
        unfade()   # fresh numbers, full brightness (as Anki's reload would give)

    def failed(e: Exception) -> None:
        # don't leave the home screen quietly stale (refresh() already counted this as done):
        # say what went wrong in the console and rebuild it the ordinary way instead
        print("Lumen: in-place home update failed, rebuilding:", repr(e))
        unfade()
        reload_fully()
        if mw.state == "deckBrowser":
            db.refresh()

    QueryOp(parent=mw, op=op, success=done).failure(failed).run_in_background()
    return True


def _patch_refresh() -> None:
    from aqt.deckbrowser import DeckBrowser

    if getattr(DeckBrowser, "_lumen_inplace", False):
        return
    DeckBrowser._lumen_inplace = True
    orig = DeckBrowser.refresh

    def refresh(self) -> None:
        if update_in_place(self):
            self._refresh_needed = False
            return
        _live["full"] = False
        orig(self)

    DeckBrowser.refresh = refresh

    # Anki builds the page in two steps: its deck data in a background op, then the page
    # on the main thread, where on_render runs. Fetch the home numbers in a background op
    # queued just before Anki's, so the main thread doesn't stall on them. Collection ops
    # run one at a time in order, so these are ready by the time the page is built.
    orig_rp = DeckBrowser._renderPage

    def _renderPage(self, reuse: bool = False) -> None:
        _pre["data"] = _pre["want"] = None
        try:
            if not reuse and conf().get("restyle_ui", True) and mw.col is not None:
                from aqt.operations import QueryOp

                token = object()

                def keep(d) -> None:
                    if _pre["want"] is token:
                        _pre["data"], _pre["at"] = d, time.time()

                QueryOp(parent=mw, op=lambda col: payload(consume_greeting=False, later_tree=True),
                        success=keep).failure(lambda e: None).run_in_background()
                _pre["want"] = token   # (after: starting an op first finishes callbacks already waiting, an earlier render's too)
        except Exception:
            _pre["data"] = _pre["want"] = None
        orig_rp(self, reuse)

    DeckBrowser._renderPage = _renderPage

    # Dropping a deck onto a folder: the folder's glow says where it went, so skip
    # Anki's "Renamed 1 deck." toast (confusing wording for a move). Still one undo step.
    orig_drop = DeckBrowser._handle_drag_and_drop

    def _handle_drag_and_drop(self, source, target) -> None:
        c = conf()
        if not c.get("restyle_ui", True) or c.get("anki_deck_list", False):
            return orig_drop(self, source, target)
        from aqt.operations import CollectionOp

        CollectionOp(parent=mw, op=lambda col: col.decks.reparent(deck_ids=[source], new_parent=target)).run_in_background()

    DeckBrowser._handle_drag_and_drop = _handle_drag_and_drop


def _left_home(new_state: str, _old: str) -> None:
    if new_state != "deckBrowser":
        _live["home"] = False


def setup() -> None:
    gui_hooks.deck_browser_will_render_content.append(on_render)
    gui_hooks.webview_did_receive_js_message.append(on_js)
    gui_hooks.state_did_change.append(_left_home)
    _patch_refresh()
