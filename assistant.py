"""Pip, the assistant: the Ctrl/⌘+K bar and Pip's chat bubbles.

Three parts:
  • Find (no AI): decks, tags, cards and Lumen/Anki actions, instantly.
  • Requests without AI (intent.py): everyday ones ("suspend the cards I keep failing in renal", "how many due
    tmrw", "flag this red and bury it") become the same tool calls the AI would make, matched against your own
    decks and tags. The ⌘K bar shows what it understood as you type.
  • Ask Pip (its AI: Groq, your ChatGPT plan, Gemini, … see brain.py): anything else in plain English. Pip can
    only use the small set of tools below.
Either way, anything that changes your collection is shown to you first and runs only when you press "Do it";
it goes through Anki's normal operations, so Edit → Undo (Ctrl+Z) reverses it.

The UI lives in the main window's page (web/assistant.js), so both the bar
and the bubbles float over whatever screen you're on, frosted glass and all.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

from aqt import gui_hooks, mw
from aqt.qt import QEvent, QKeySequence, QObject, QShortcut, Qt, QWebEngineScript, QWidget

from . import actions as pip_actions
from . import brain, brainflow, intent, knowledge
from .util import LOOK_LABELS, LOOKS, THEME_LABELS, THEMES, TOURS_NEED_LUMEN, conf, key_label, look, lumen_home, set_conf, strip

THEME_NAMES = [t for t in THEMES if t != "custom"]


# ====================================================================== find
_tag_cache: dict[str, Any] = {"mod": None, "tags": []}


_SHOW_AROUND = re.compile(r"(?i)^\s*(?:please\s+)?(?:show me around|give me a tour|(?:show|give) me the tour|how (?:can|do|could) you help(?: me)?|what can you do|what do you do|help me get started|tutorial)\s*[?.!]*\s*$")


def _all_tags() -> list[str]:
    from .util import notes_fingerprint

    mod = notes_fingerprint()   # not col.mod (that moves on every review)
    if _tag_cache["mod"] != mod:
        _tag_cache.update(mod=mod, tags=mw.col.tags.all())
    return _tag_cache["tags"]


def _bonus(s: int, b: int = 50) -> int:
    return s + b if s > 0 else 0


def _score(text: str, q: str) -> int:
    """Higher is better; 0 = no match. Word starts beat substrings beat fuzzy."""
    t = text.lower()
    if not q:
        return 1
    if t == q:
        return 1000
    if t.startswith(q):
        return 800 - len(t)
    i = t.find(q)
    if i >= 0:
        boundary = i == 0 or not t[i - 1].isalnum()
        return (600 if boundary else 400) - len(t)
    # every word appears somewhere
    words = q.split()
    if len(words) > 1 and all(w in t for w in words):
        return 300 - len(t)
    # letters in order (fuzzy), only for short, abbreviation-like queries
    if len(q) > 6:
        return 0
    pos = 0
    for ch in q.replace(" ", ""):
        pos = t.find(ch, pos) + 1
        if not pos:
            return 0
    return 100 - len(t)


_due_cache: dict = {"at": 0.0, "map": {}}


def _due_map() -> dict[int, tuple[int, int, int]]:
    """Due counts per deck (for ⌘K results). Building Anki's deck tree is costly on
    big collections, so it's reused for a short while rather than per keystroke."""
    import time as _t

    if _t.time() - _due_cache["at"] < 20:
        return _due_cache["map"]
    out = {}

    def walk(n):
        out[int(n.deck_id)] = (n.new_count, n.learn_count, n.review_count)
        for k in n.children:
            walk(k)

    try:
        walk(mw.col.sched.deck_due_tree())
    except Exception:
        pass
    _due_cache.update(at=_t.time(), map=out)
    return out


def find(q: str, here: dict | None = None) -> dict:
    """Decks, tags and cards matching what's typed (runs on a background thread). With `here` (the screen, from
    _here() on the main thread), also what the typed words ask for, as the bar's first row ("intent")."""
    col = mw.col
    q = q.strip()
    ql = q.lower()
    out: dict = {"decks": [], "tags": [], "cards": []}
    if not q:
        return out
    if here is not None and len(q) >= 3:
        try:
            out["intent"] = _bar_intent(q, here)
        except Exception:  # noqa: BLE001  (the bar still finds things)
            out["intent"] = None
    due = _due_map()
    decks = []
    try:   # Cram's temporary session deck never shows in the bar
        from .cram import cram_deck_ids

        hidden = set(cram_deck_ids(col))
    except Exception:
        hidden = set()
    for d in col.decks.all_names_and_ids(include_filtered=True, skip_empty_default=True):
        if int(d.id) in hidden:
            continue
        leaf = d.name.split("::")[-1]
        s = max(_bonus(_score(leaf, ql)), _score(d.name.replace("::", " "), ql))
        if s > 0:
            n = due.get(int(d.id), (0, 0, 0))
            decks.append((s, {"id": int(d.id), "name": leaf, "path": d.name.split("::")[:-1], "due": sum(n)}))
    out["decks"] = [d for _, d in sorted(decks, key=lambda x: -x[0])[:5]]
    if len(ql) >= 2:
        tags = []
        for t in _all_tags():
            leaf = t.split("::")[-1]
            s = max(_bonus(_score(leaf.replace("_", " "), ql)), _score(t.replace("::", " ").replace("_", " "), ql))
            if s > 100 or (s > 0 and len(tags) < 40):
                tags.append((s, t))
        out["tags"] = [{"tag": t, "name": t.split("::")[-1].replace("_", " "), "path": t.split("::")[:-1]}
                       for _, t in sorted(tags, key=lambda x: -x[0])[:4]]
    if len(ql) >= 3:
        try:
            search = q if re.search(r"[:\"()]|\bOR\b", q) else " ".join(
                '"' + w.replace('"', "") + '"' for w in q.split())
            cids = list(col.find_cards(search, order=False))[:6]   # unsorted: much faster on big collections
        except Exception:
            cids = []
        if cids:
            rows = col.db.all(
                "select c.id, n.sfld, c.did, c.odid from cards c join notes n on n.id = c.nid where c.id in (%s)"
                % ",".join(str(int(c)) for c in cids)
            )
            for cid, sfld, did, odid in rows:
                out["cards"].append({
                    "id": int(cid), "text": strip(str(sfld), 110),
                    "deck": (col.decks.name_if_exists(odid or did) or "").split("::")[-1],
                })
    return out


# ====================================================================== requests without AI
def _here(origin=None) -> dict:
    """The screen part of intent.parse's world (main thread: it reads the reviewer, Browse and the Add window)."""
    from . import ai, context, focus

    col = mw.col
    where = context._asked_from(origin)
    card = None
    try:
        c = ai.current_card()
        if c is None and where == "Browse":
            b = context._open("Browser")
            c = getattr(b, "card", None) if b else None
        if c is not None:
            card = {"cid": int(c.id), "nid": int(c.nid), "deck": col.decks.name(c.odid or c.did)}
    except Exception:  # noqa: BLE001
        card = None
    add_deck = ""
    a = context._open("AddCards")
    if a is not None:
        try:
            add_deck = col.decks.name(a.deck_chooser.selected_deck_id)
        except Exception:  # noqa: BLE001
            pass
    folder = ""
    if mw.state == "deckBrowser" and lumen_home() and conf().get("decknav_at") and conf().get("decknav_mode", "folders") == "folders":
        folder = context._deck_name(conf().get("decknav_at"))   # (a folder you're in: only on Lumen's home screen)
    cram = {"supported": False, "active": False}
    try:
        from . import cram as _cram

        cram = {"supported": _cram.supported(_cram.anki_version()), "active": _cram.active(col) is not None}
    except Exception:  # noqa: BLE001
        pass
    try:   # Anki's today (it starts at the hour your day starts, 4 AM by default), as a date
        import datetime

        today = datetime.date.fromtimestamp(col.sched.day_cutoff - 86400).isoformat()
    except Exception:  # noqa: BLE001
        today = time.strftime("%Y-%m-%d")
    return {"state": mw.state, "deck": col.decks.current()["name"], "card": card, "selected": len(context._selected_cids()),
            "where": where, "add_deck": add_deck, "folder": folder, "focus": focus.on(), "today": today,
            "goal": int(conf().get("daily_goal", 150) or 150), "name": _me()["name"], "cram": cram, "themes": THEME_NAMES,
            "theme_labels": THEME_LABELS, "look": look(),
            "mascot": bool(conf().get("mascot_enabled", True))}


def _world(here: dict, memory: dict | None = None) -> dict:
    """intent.parse's world: the screen (from _here) plus your decks and tags (any thread)."""
    col = mw.col
    try:
        from .cram import cram_deck_ids

        hidden = set(cram_deck_ids(col))
    except Exception:  # noqa: BLE001
        hidden = set()
    normal = {int(d.id) for d in col.decks.all_names_and_ids(include_filtered=False)}
    decks = [{"id": int(d.id), "name": d.name, "filtered": int(d.id) not in normal}
             for d in col.decks.all_names_and_ids(include_filtered=True) if int(d.id) not in hidden]
    return dict(here, decks=decks, tags=_all_tags(), last=dict(memory or {}))


def _bar_intent(q: str, here: dict) -> dict | None:
    """The ⌘K bar's first row: what the typed words ask for, when they plainly ask for something."""
    plan = intent.parse(q, _world(here, session.memory))
    if plan["kind"] != "do" or not plan.get("title") or plan.get("intent") == "topic":   # (a bare topic: the rows below find it)
        return None
    tools = [s["tool"] for s in plan["steps"]]
    changes = any(t in NEEDS_OK for t in tools)
    sub = "Shows you first, then one Undo puts it back" if changes else ""
    if not changes and tools[0] in ("find_cards", "forecast", "study_overview", "weak_spots", "topic_stats", "list_decks"):
        sub = "Answers in the chat"
    return {"t": plan["title"], "sub": sub, "change": changes, "id": _bar_same(plan["steps"], here)}


def _bar_same(steps: list, here: dict) -> str:
    """The bar's own action a one-step plan amounts to ('' if none): the bar leaves that row out, so the same thing
    isn't listed twice ("Open Customize" and "Customize")."""
    if len(steps) != 1:
        return ""
    tool, a = steps[0]["tool"], steps[0].get("args") or {}
    if tool == "open_screen":
        return SCREENS.get(str(a.get("screen") or ""), "")
    if tool == "run_action":
        aid = str(a.get("id") or "")
        if aid == "pip" and a.get("on") is not None and bool(a["on"]) == bool(here.get("mascot", True)):
            return ""   # (already so: the bar's row would do the opposite)
        return aid
    if tool == "set_focus_mode":   # (the bar's row turns it the other way from now)
        return "focus" if bool(a.get("on")) != bool(here.get("focus")) else ""
    if tool == "set_theme":
        return "theme:" + str(a.get("theme") or "")
    return ""


def actions() -> list[dict]:
    """Things the bar can do, with labels that fit the moment."""
    from . import pomodoro

    cur = mw.col.decks.current()["name"].split("::")[-1] if mw.col else ""
    a = [
        {"id": "home", "t": "Go to your decks", "k": "home decks main deck list start"},
        {"id": "study", "t": f"Study {cur}", "k": "study review start learn current deck"},
        {"id": "add", "t": "Add a card", "k": "add new card note create write"},
        {"id": "browse", "t": "Browse cards", "k": "browse browser search find cards edit"},
        {"id": "stats", "t": "Anki statistics", "k": "stats statistics graphs numbers"},
        {"id": "insights", "t": "Insights", "k": "insights dashboard heatmap streak retention charts"},
        {"id": "profile", "t": "Profile & Insights", "k": "profile settings preferences name options customize appearance theme background"},
        {"id": "customize", "t": "Customize", "k": "customize appearance look theme background home screen timer progress bar"},
        {"id": "updates", "t": "Updates", "k": "updates update lumen version new version check for updates upgrade latest"},
        {"id": "connect", "t": "Connect AI apps", "k": "connect ai apps claude desktop app code cursor mcp server agent curl key"},
        {"id": "chat", "t": "Open Explain", "k": "explain help chat claude chatgpt google openevidence open evidence sidebar ai why"},
        {"id": "sync", "t": "Sync", "k": "sync ankiweb upload download"},
        {"id": "break", "t": "Schedule", "k": "schedule cram exam test postpone push back delay reviews vacation holiday trip going away take a break overdue behind catch up spread backlog"},
        {"id": "break_away", "t": "Postpone reviews", "k": "postpone push back delay reviews vacation holiday trip going away take a break"},
        {"id": "break_catch", "t": "Catch up on overdue reviews", "k": "catch up overdue behind spread backlog"},
        {"id": "undo", "t": "Undo", "k": "undo revert back"},
        {"id": "coach", "t": "Show me around", "k": "tour tutorial help how what can you do guide show around learn lumen"},
        {"id": "onboard", "t": "Welcome tour", "k": "welcome tour setup set up lumen onboarding ai key theme explain sites start again"},
        {"id": "phone", "t": "Phone remote", "k": "phone remote mobile iphone android qr code review from your phone wifi"},
        {"id": "party", "t": "Start a party", "k": "party game friends together compete quiz multiplayer play with friends phones room code group class"},
        {"id": "games", "t": "Play a study game", "k": "games play clozle glide match snake breakout break fun"},
        {"id": "remote_settings", "t": "Physical remote", "k": "physical remote settings clicker keyboard controller gamepad page turner mouse wheel buttons learn"},
        {"id": "remote_setup", "t": "Set up remote buttons", "k": "set up remote buttons clicker keys learn assign map page turner walkthrough"},
    ]
    try:
        from . import cram

        if mw.col and cram.supported(cram.anki_version()):
            if cram.active(mw.col) is None:
                a.append({"id": "cram", "t": "Cram for an exam", "k": "cram exam test practice before revise study more often"})
            else:
                a.append({"id": "cram_start", "t": "Start cramming", "k": "cram start practice exam test keep cramming"})
                a.append({"id": "cram_end", "t": "End cram", "k": "cram end stop finish exam"})
    except Exception:
        pass
    if mw.state == "review":
        a.insert(0, {"id": "explain", "t": "Explain this card", "k": "explain card why help understand"})
    if pomodoro.pomo:
        running = pomodoro.pomo.state().get("running")
        a.append({"id": "pomo", "t": "Pause study timer" if running else "Start study timer",
                  "k": "pomodoro study timer focus start pause break"})
    from . import focus   # (Focus mode: your assistant stays quiet, no games pop up at the finish)

    a.append({"id": "focus", "t": "Turn off Focus mode" if focus.on() else "Turn on Focus mode",
              "k": "focus mode quiet calm silent do not disturb concentrate no games no chatter assistant buddy pip"})
    a.append({"id": "pip", "t": "Show your assistant only on the decks page" if conf().get("mascot_enabled", True) else "Show your assistant on every screen",
              # (the bar matches what you type as one piece: both of the menu's names, as written, and the plain words)
              "k": "show your assistant on every screen, show your assistant only on the decks page, hide my assistant, "
                   "pip mascot buddy"})
    now = look()
    if now == "lumen":   # (themes are Lumen's look: Anki's own screens show none)
        for t in THEME_NAMES:   # (the names in Tools > Lumen > Theme)
            a.append({"id": "theme:" + t, "t": f"Theme: {THEME_LABELS[t]}", "k": f"theme appearance colour color {t} {THEME_LABELS[t].lower()}"})
    else:   # (the tours show you around Lumen's home screen)
        a = [r for r in a if r["id"] not in ("coach", "onboard")]
    for k in LOOKS:   # (the names in Tools > Lumen > Look; the one that's on isn't offered)
        if k != now:
            a.append({"id": "look:" + k, "t": f"Look: {LOOK_LABELS[k]}",
                      "k": f"look appearance interface design redesign restyle reskin original normal plain classic stock default "
                           f"anki lumen tools {LOOK_LABELS[k].lower()}"})
    from . import sidebar

    sites = sidebar.chosen_sites()
    if mw.state == "review" and len(sites) > 1:   # this card on one of your Explain sites (last: they show when you type)
        for s in sites:
            n = sidebar.SITE_NAMES[s]
            a.append({"id": "explain_with:" + s, "t": f"Explain with {n}", "ic": _SITE_ICON.get(s, "spark"),
                      "k": f"explain card with {n.lower()} {'open evidence ' if s == 'openevidence' else ''}why help understand"})
    return a


_SITE_ICON = {"google": "search", "openevidence": "book"}   # (the bar's icons: Claude and ChatGPT get its spark)


def run_action(aid: str) -> None:
    from . import pomodoro, profile, sidebar

    if aid == "home":
        mw.moveToState("deckBrowser")
    elif aid == "study":
        mw.moveToState("overview")
    elif aid == "add":
        from aqt import dialogs
        dialogs.open("AddCards", mw)
    elif aid == "browse":
        from aqt import dialogs
        dialogs.open("Browser", mw)
    elif aid == "stats":
        mw.onStats()
    elif aid == "insights":
        profile.show("insights")
    elif aid == "profile":
        profile.show()
    elif aid == "customize":
        profile.show("customize")
    elif aid == "updates":   # Profile ▸ Updates (updater.py)
        profile.show(section="updates")
    elif aid == "connect":   # Profile ▸ Connect AI apps (mcp_server.py)
        profile.show(section="connect")
    elif aid == "chat":
        sidebar.toggle()
    elif aid == "explain":
        _explain("")
    elif aid.startswith("explain_with:"):
        _explain(aid.split(":", 1)[1])
    elif aid == "sync":
        mw.on_sync_button_clicked()
    elif aid == "undo":
        mw.undo()
    elif aid == "break":
        from . import takebreak
        takebreak.open_auto()
    elif aid in ("break_away", "break_catch"):
        from . import takebreak
        takebreak.open_window({"kind": "all"}, "catch" if aid == "break_catch" else "away")
    elif aid == "cram":
        from . import takebreak
        takebreak.open_window({"kind": "all"}, "cram")
    elif aid == "cram_start":
        from . import cram
        cram.start_session(mw)
    elif aid == "cram_end":
        from . import cram
        cram.end_cram(mw)
    elif aid == "phone":   # the Phone remote window (Tools, Lumen, Phone remote…)
        from . import remote_input
        remote_input._open_phone()
    elif aid == "party":   # the Party window (Tools, Lumen, Party mode…)
        from . import party_host
        party_host.open_window()
    elif aid == "remote_settings":   # the Physical remote window (Tools, Lumen, Physical remote…)
        from . import remote_window
        remote_window.open_window()
    elif aid == "remote_setup":   # the same window, starting Set up: press each button, one at a time
        from . import remote_window
        remote_window.open_window(setup=True)
    elif aid in ("coach", "onboard") and look() != "lumen":   # (the tours show you around Lumen's home screen)
        from aqt.utils import tooltip

        tooltip(TOURS_NEED_LUMEN)
    elif aid == "coach":
        from . import coach

        coach.start()
    elif aid == "onboard":   # the welcome tour again (Tools > Lumen > Welcome tour): your decks page, rebuilt with the tour in it
        from . import onboard

        onboard.start()
    elif aid == "games":   # every game, as from Tools > Lumen > Play a study game
        from . import celebrate

        celebrate.play(picker=True)
    elif aid == "pomo" and pomodoro.pomo:
        if not pomodoro.enabled():
            pomodoro.set_enabled(True)
        pomodoro.pomo.toggle()
    elif aid == "focus":
        from . import focus

        focus.toggle("cmdk")
    elif aid == "pip":
        from .theme import all_webviews

        on = not conf().get("mascot_enabled", True)
        set_conf(mascot_enabled=on)
        for web in all_webviews():   # every screen, as from Profile and Tools > Lumen
            web.eval(f"window.lumenMascot && lumenMascot.show({json.dumps(on)});")
    elif aid.startswith("theme:"):
        from . import _pick_theme
        _pick_theme(aid[6:])
    elif aid.startswith("look:"):   # (Tools > Lumen > Look: every screen of the main window is drawn again in it)
        from .theme import set_look
        set_look(aid[5:], source="bar")


def _explain(site: str) -> None:
    from . import sidebar

    if not sidebar._dock or not sidebar._dock.isVisible():
        sidebar.toggle()
    dock = sidebar._dock
    if site in sidebar.SITES and dock.tab != site:
        dock.show_tab(site)
    dock.explain()


def open_deck(did: int) -> None:
    mw.col.decks.select(did)
    mw.moveToState("overview")


def browse(search: str) -> None:
    from aqt import dialogs

    b = dialogs.open("Browser", mw)
    b.search_for(search)


# ====================================================================== Pip's AI
# What Pip can do, and what it's told. Kept short and literal: free and local models are small, and every
# line here is read on every turn. Tool specs are Gemini-style (brain.py converts them for each service).
_tool = pip_actions._tool
_STR = {"type": "string"}
SCREENS = {   # open_screen's choices, as the ⌘K bar's actions (run_action)
    "home": "home", "add": "add", "browse": "browse", "stats": "stats", "insights": "insights", "profile": "profile",
    "study_chat": "chat", "sync": "sync", "phone_remote": "phone", "physical_remote": "remote_settings",
    "remote_setup": "remote_setup", "party": "party", "games": "games", "schedule": "break", "tour": "coach",
    "connect_ai_apps": "connect", "customize": "customize", "welcome_tour": "onboard", "updates": "updates",
}
TOOLS = [
    _tool("find_cards", "Count the cards matching a search, with how many are suspended, their decks and examples.",
          {"query": {"type": "string", "description": "Anki search"}}, ["query"]),
    _tool("list_decks", "All decks with today's due counts."),
    _tool("study_overview", "Today's progress, goal, streak and what's due."),
    _tool("open_deck", "Open a deck's study page.", {"deck": _STR}, ["deck"]),
    _tool("browse", "Show a search in the Browse window.", {"query": _STR}, ["query"]),
    _tool("open_screen", "Open a screen or Lumen window (study_chat = the Explain sidebar).",
          {"screen": {"type": "string", "enum": list(SCREENS)}}, ["screen"]),
    _tool("open_deck_options", "Open a deck's options (FSRS, steps: you can't change those).", {"deck": _STR}, ["deck"]),
    _tool("focus_timer", "Start, pause or reset the study timer (minutes = block length).",
          {"action": {"type": "string", "enum": ["start", "pause", "reset"]}, "minutes": {"type": "integer"}}, ["action"]),
    _tool("set_focus_mode", "Focus mode on (you stay quiet) or off.", {"on": {"type": "boolean"}}, ["on"]),
    _tool("set_daily_goal", "Set their daily review goal.", {"reviews": {"type": "integer"}}, ["reviews"]),
    _tool("set_theme", "Change the colour theme.", {"theme": {"type": "string", "enum": THEME_NAMES}}, ["theme"]),
    _tool("ask_explain", "Put a study question in the Explain sidebar (Claude, ChatGPT, Google or OpenEvidence) for the user to send.",
          {"question": {"type": "string", "description": "their question, in their words"}}, ["question"]),
    _tool("explain_current_card", "Explain the card on screen in the Explain sidebar."),   # (on their chosen site)
    _tool("take_a_break", "Open the Schedule window on its Postpone or Catch up tab, filled in: going_away postpones all reviews N days (before time away); "
          "catch_up spreads overdue reviews over N days, most urgent first. The user checks it and presses its button.",
          {"mode": {"type": "string", "enum": ["going_away", "catch_up"]}, "days": {"type": "integer"},
           "deck": {"type": "string", "description": "one deck, or lumen:selected; empty = all decks"}}, ["mode"]),
    _tool("cram_for_exam", "Open Cram (exam prep; decks only) with a deck picked; the user starts it.",
          {"deck": _STR, "exam_in_days": {"type": "integer"}}),
]
TOOLS += knowledge.READ_TOOLS + pip_actions.TOOLS
NEEDS_OK = pip_actions.NAMES  # every change is previewed and becomes one undo step
# names small models sometimes invent for the real tools
_ALIASES = {"unlock_cards": "unsuspend_cards", "unsuspend": "unsuspend_cards", "suspend": "suspend_cards",
            "move_to_deck": "move_cards", "change_deck": "move_cards", "move": "move_cards", "tag_cards": "add_tags",
            "make_deck": "create_deck", "new_deck": "create_deck", "create_filtered": "create_filtered_deck",
            "custom_study": "create_filtered_deck", "filtered_deck": "create_filtered_deck", "reschedule_cards": "set_due",
            "reschedule": "set_due", "set_due_date": "set_due", "search_cards": "find_cards", "search": "find_cards",
            "count_cards": "find_cards", "take_break": "take_a_break", "postpone_reviews": "take_a_break", "vacation": "take_a_break",
            "spread_overdue": "take_a_break", "catch_up": "take_a_break", "postpone": "take_a_break", "bury": "bury_cards",
            "unbury": "unbury_cards", "flag": "flag_cards", "reset": "reset_cards", "forget_cards": "reset_cards",
            "tag": "add_tags", "untag": "remove_tags", "add_card": "add_cards", "add_note": "add_cards", "undo": "undo_pip_changes",
            "set_new_cards_per_day": "set_daily_limit", "daily_limit": "set_daily_limit", "set_limit": "set_daily_limit",
            "set_deck_limit": "set_daily_limit", "focus_mode": "set_focus_mode", "set_focus": "set_focus_mode",
            "set_goal": "set_daily_goal", "daily_goal": "set_daily_goal", "cram": "cram_for_exam", "deck_options": "open_deck_options",
            "due_forecast": "forecast", "reviews_forecast": "forecast"}

RULES = """RULES
1. Look before you change. Never guess a tag or deck: find it (search_tags, tag_tree, find_cards) and copy it exactly. Names LOOKED UP below already are.
2. Unclear which cards or which deck? Ask one short question.
3. To change something, just call the tool: the user gets a "Do it" card. Say it's done only after the tool returns "done".
4. Questions about the subject they study (what is…, why does… in medicine or science), not about their cards, decks or stats: don't answer them. Call ask_explain, then say it's waiting in the Explain sidebar.
5. Reply in 1-3 short, warm sentences. Give numbers and short tag names.
6. A change that touched suspended cards (the result says so): ask once whether to unsuspend them; if yes, call unsuspend_cards with the query the result gives.
7. "Make / build / set up a deck of <topic or cards>" means a deck FULL of those cards, ready to study, not an empty one. Do the whole job, one step at a time:
   a) find the cards (search_tags / find_cards; ask if it's unclear which),
   b) move_cards(query, deck): it creates the deck if it's missing, so no separate create_deck,
   c) if any of them are suspended (the move result says so), unsuspend_cards for those too, as part of the same job (say so in one line).
   Only make an empty deck (create_deck) when they ask for an empty deck or a folder.
8. Several requests in one message ("flag this red and bury it"): do each, in order, one tool call each. "It/them/those" = the cards of the step before, or of your last change.
9. Read casual, misspelled or slangy wording for its meaning ("tmrw", "susp", "the ones I keep failing" = leeches). Count days from today's date below.
10. What you can't do (delete cards, change ease or FSRS, export, answer cards): say so in one line, offer the closest thing (suspend, open_deck_options, Browse)."""

COMMANDS = """WORDS → TOOL
- move, put in, file under → move_cards
- unsuspend, unlock, turn on → unsuspend_cards
- suspend, turn off, never show again → suspend_cards; hide until tomorrow, bury, skip today → bury_cards (back: unbury_cards)
- tag, label → add_tags (untag → remove_tags)
- reschedule some cards, push them to a day, show again in N days → set_due
- postpone, push back, vacation, going away, take a break, a trip: all my reviews N days → take_a_break(mode="going_away", days=N)
- catch up, behind, drowning, spread overdue over N days → take_a_break(mode="catch_up", days=N); one tag's: set_due(days="1-N")
- exam on <day>, cram → cram_for_exam (a deck; for a tag offer create_filtered_deck)
- forget, start over → reset_cards; flag → flag_cards
- make an EMPTY deck or a folder → create_deck; make / build a deck OF some cards → rule 7 (find → move_cards → unsuspend_cards); rename or nest one → rename_deck
- filtered, custom study, cram deck, study only / quiz me on <topic> → create_filtered_deck
- N new cards (or reviews) a day for a deck → set_daily_limit; daily goal → set_daily_goal; focus, be quiet → set_focus_mode
- phone remote, controller, party, games, sync, stats, insights, settings, updates or Lumen's version, tour → open_screen
- Lumen's look or Anki's own look (the redesign on or off) → say it's Tools → Lumen → Look; never set_theme or suspend_cards
- make cards → add_cards; fix a typo → card_details, then edit_note; undo → undo_pip_changes
- how many, which cards → find_cards; show them → browse
- what's due tomorrow or this week? → forecast; today's progress → study_overview; weak spots → weak_spots
- explain this card → explain_current_card
EXAMPLES
- "unlock UWorld 957 1043" → unsuspend_cards(query="uworld:957,1043")
- "put these in Cardio::Week 2" → move_cards(query="lumen:selected", deck="Cardio::Week 2")
- "unsuspend everything on beta blockers" → search_tags(text="beta blockers"), then unsuspend_cards(query='tag:"<exact path>"')
- "I'm going on vacation for a week" → take_a_break(mode="going_away", days=7)
- "build me a deck of my beta blocker cards" → search_tags(text="beta blockers"), then move_cards(query='tag:"<exact path>"', deck="Beta blockers"), then (if some were suspended) unsuspend_cards(query='tag:"<exact path>" deck:"Beta blockers" is:suspended')
- "make a deck for UWorld 957 1043" → move_cards(query="uworld:957,1043", deck="UWorld 957 1043"), then unsuspend_cards(query='uworld:957,1043 is:suspended') if any were suspended
- "filtered deck of cardio I missed" → search_tags(text="cardio"), then create_filtered_deck(name="Cardio misses", query='tag:"<exact path>" rated:7:1')
- "suspend the ones I keep failing in renal" → suspend_cards(query='(tag:leech OR prop:lapses>=4) tag:"<renal path>"')
- "push my overdue cardio stuff to next week" → set_due(query='prop:due<0 tag:"<cardio path>"', days="7")"""

SEARCH_HELP = """SEARCH (the query you give tools)
- tag:"Exact::Path" includes child tags; deck:"Full::Name" includes subdecks; words search card text; -x excludes; (a OR b)
- is:suspended is:new is:due is:buried; prop:due<0 = overdue; prop:due=1 = due tomorrow; tag:leech; rated:1:1 = pressed Again today (rated:7:1: in 7 days); prop:lapses>=3; added:7; flag:1 (red); cid:123; nid:123
- Selected cards in Browse: lumen:selected. UWorld/AMBOSS question IDs: uworld:957,1043 or amboss:ID"""

# your assistant's manner, in a few words (it's in every request)
_PERSONA = {
    "pip": "cheerful and a little playful",
    "drift": "calm and unhurried",
    "lotus": "serene and patient",
    "ember": "warm and encouraging",
    "dew": "fresh and simple",
    "orb": "calm and quietly confident",
    "pulse": "attentive and crisp",
    "nebula": "curious and big-picture",
    "mercury": "sleek, exact and brief",
    "aura": "gentle and encouraging",
    "flux": "energetic and analytical",
}


def _me() -> dict:
    from .theme import assistant_info
    return assistant_info()


def _tags_stale() -> bool:
    """The tag map _system uses needs rebuilding."""
    from .util import notes_fingerprint

    try:
        return bool(mw.col) and (knowledge._cache.get("count") is None or knowledge._cache.get("key") != notes_fingerprint())
    except Exception:
        return False


def _system(origin=None) -> str:
    """Pip's instructions: who it is, the rules, what words mean, search syntax, then where you are right now."""
    from . import ai, profile

    me, c, p = _me(), conf(), profile.get()
    search = "\n".join(x for x in (SEARCH_HELP, knowledge.anking_hint()) if x)
    bits = [
        f"You are {me['name']}, the user's study assistant in Anki (the Lumen add-on): {_PERSONA.get(me['avatar'], _PERSONA['pip'])}. "
        "You help them use Anki: find, organise and study cards, plan their day, change settings.",
        RULES, COMMANDS, search,
    ]
    about = [f"Now: {time.strftime('%A %d %B %Y, %H:%M')}."]
    if (p.get("name") or "").strip():
        about.append(f"Their name: {p['name'].strip()}.")
    if (p.get("about") or "").strip():
        about.append(p["about"].strip()[:300])
    res = list(p.get("resources") or [])
    if profile.SCHOOL in res:   # their own cards come first: AnKing (if they have it) is secondary
        about.append("They mostly study their own decks (school or custom), not AnKing: look in their own decks and tags first.")
        res.remove(profile.SCHOOL)
    if res:
        about.append("They study from (look for these tags first): " + ", ".join(res) + ".")
    about.append(f"Daily goal: {c.get('daily_goal', 150)} reviews.")
    bits.append("THE USER\n" + " ".join(about))
    if (p.get("pip_rules") or "").strip():
        bits.append("THEIR OWN RULES FOR YOU (these win over the rules above)\n" + p["pip_rules"].strip()[:1500])
    if mw.col:
        cmap = knowledge.collection_map()
        if cmap:
            bits.append("THIS COLLECTION\n" + cmap)
        from . import context

        bits.append(context.describe(origin))
        looked = _looked_up(origin)
        if looked:
            bits.append(looked)
        card = ai.current_card()
        if card:
            try:
                q = ai.card_qa(card)[0]
            except Exception:  # noqa: BLE001  (an unusual note type: the cid above is enough)
                q = ""
            if q:
                bits.append(f"Its question begins: {strip(q, 140)}")   # (not the answer: Pip doesn't explain, and mustn't spoil it)
    return "\n\n".join(b for b in bits if b)


def _looked_up(origin=None) -> str:
    """Deck and tag names and days in their last message, matched to this collection (intent.hints), so even a small
    model gets "pharm" = deck Pharmacology and "tmrw" = tomorrow right without a look-up first."""
    last = next((p["text"] for c in reversed(session.history) if c.get("role") == "user"
                 for p in c.get("parts", []) if "text" in p), "")
    if not last:
        return ""
    try:
        lines = intent.hints(last, _world(_here(origin), session.memory))
    except Exception:  # noqa: BLE001  (hints only help)
        return ""
    return "LOOKED UP FOR THEIR LAST MESSAGE (this collection's real names)\n- " + "\n- ".join(lines) if lines else ""


def _chips(web) -> list[dict]:
    """Suggestions for the bottom of the chat (see context.chips)."""
    from . import context

    try:
        return context.chips(web)
    except Exception:  # noqa: BLE001  (suggestions are never worth an error)
        return []


def _deck_by_name(name: str):
    col = mw.col
    name = pip_actions.clean_deck_name(name)
    if not name:
        return None
    did = col.decks.id_for_name(name)
    if did:
        return did
    best = None
    for d in col.decks.all_names_and_ids():
        s = max(_bonus(_score(d.name.split("::")[-1], name.lower())), _score(d.name.replace("::", " "), name.lower()))
        if s > 300 and (best is None or s > best[0]):
            best = (s, d.id)
    return best[1] if best else None


def _find(query: str, notes: bool = False) -> list[int]:
    col = mw.col
    return list(col.find_notes(query) if notes else col.find_cards(query))


class Session:
    """One running conversation shared by the bar and Pip's bubbles."""

    def __init__(self) -> None:
        self.history: list[dict] = []
        self.log: list[dict] = []          # what the UI shows: {"who": "me"|"pip", "text": ...}
        self.busy = False
        self.pending: dict | None = None   # a change waiting for "Do it"
        self.rounds = 0
        self.target = None                 # the web view you're chatting in (main window or Pip's window)
        self.closed_at = 0.0               # when the chat was last closed
        self.active_at = 0.0               # last message either way
        self.waiting: dict | None = None   # asked before Pip had AI: answered as soon as it works
        self.card = ""                     # a "Connect AI to Pip" card is showing: "any", or "plan" (reconnecting ChatGPT)
        self.card_at = 0.0
        self.prefer: str | None = None     # a backup that took over in this conversation keeps answering it
        self.prefer_for = ""               # …while this is still the AI service it stood in for
        self.noted: set[str] = set()       # notes already shown in this conversation (backup answering, your plan)
        self.in_pipwin = False             # replies are going to Pip's own window (the one place a key can be pasted)
        self.shown = False                 # the chat is open in the main window (a kept-open chat comes back on the next screen)
        self.pending_ev: dict | None = None   # the "Do it?" card still waiting, so a chat that comes back shows it again
        self.told = ""                     # the card whose press didn't count, once told how to make the change
        self.memory: dict = {}             # what "them" and "undo that" mean next: the cards Pip last worked on, its last setting change
        self.clarify: dict | None = None   # the choices under Pip's last question, so typing one (or "the first one") picks it
        self.later = False                 # "Not now" on the Connect AI card: chats open with one quiet line instead (until Anki restarts)

    # ------------------------------------------------ UI events
    def emit(self, ev: dict) -> None:
        web = self.target
        try:
            if web is None or not web.isVisible():
                web = mw.web
        except RuntimeError:  # its window was closed
            web = self.target = mw.web
        if isinstance(ev.get("setup"), dict):   # a key field only where no card or deck HTML can reach it
            ev["setup"]["paste"] = web is not mw.web and self.in_pipwin
        web.eval(f"window.lumenAssist && lumenAssist.event({json.dumps(ev)});")
        if web is not mw.web and ev.get("type") in ("thinking", "reply", "idle", "error", "confirm"):
            mw.web.eval(f"window.lumenMascot && lumenMascot.busy({json.dumps(ev['type'] == 'thinking')});")

    def opened(self) -> None:
        """A chat view opened: start fresh if the last chat was closed a while ago."""
        now = time.time()
        forget = float(conf().get("pip_forget_seconds", 60))
        stale = (self.closed_at and now - self.closed_at > forget) or (self.active_at and now - self.active_at > 15 * 60)
        from .theme import keep_chat

        if keep_chat() and self.shown:   # a kept-open chat isn't forgotten while it's on screen
            stale = False
        if stale and not self.busy and not self.pending and self.log:
            self.reset()
        self.closed_at = 0.0

    def say(self, text: str, chips: list | None = None) -> None:
        """A reply; `chips` are buttons under it that send a request when tapped (a question's choices, next steps)."""
        if text:
            self.log.append({"who": "pip", "text": text})
            self.log = self.log[-40:]
            ev = {"type": "reply", "text": text}
            if chips:
                ev["chips"] = [{"label": str(c["label"])[:60], "ask": str(c["ask"])[:300]} for c in chips[:4]]
            self.emit(ev)

    # ------------------------------------------------ flow
    def ask(self, text: str, logged: bool = False, key_ok: bool = False, local: bool = False) -> None:
        """A message to Pip. local: the ⌘K bar's "what it understood" row (done exactly as shown, even with AI)."""
        text = text.strip()
        if not text:
            return
        bare = _unquote(text)
        found = _KEYFIND.search(bare)
        if found:   # an API key in the message: never sent anywhere, never kept in the chat
            if found.group(0) == bare:
                self._pasted_key(bare, key_ok)
            else:
                self.emit({"type": "error", "text": "Your message has an API key in it, so I didn't send it anywhere. Keys go in Profile, under my AI.",
                           "action": {"id": "fix", "label": "Open Profile"}})
            return
        if _SHOW_AROUND.match(bare):   # no AI needed: your assistant shows you around
            from . import coach

            self.log.append({"who": "me", "text": text})
            self.say("Sure! Here's a quick look around.")
            mw.progress.single_shot(600, coach.start, False)
            return
        if self.pending and not self.busy and _YES.match(bare):   # "yes" / "do it" typed instead of pressing the button
            self.log.append({"who": "me", "text": text})
            self.emit({"type": "picked", "id": self.pending["id"], "ok": True})
            self.decide(self.pending["id"], True)
            return
        if self.pending and not self.busy and _NO.match(bare):
            self.log.append({"who": "me", "text": text})
            self.emit({"type": "picked", "id": self.pending["id"], "ok": False})
            self.decide(self.pending["id"], False)
            return
        picked = self._picked(bare)
        if self.busy:
            return
        if local or not brain.available():
            if self._local(picked or text, logged=logged, shown=text if picked else ""):
                return
        if not brain.available():
            if not logged:
                self.log.append({"who": "me", "text": text})
            self.say("I can't do that one on my own yet. Without AI I handle the everyday things (\u201csuspend this card\u201d, "
                     "\u201chow many are due tomorrow?\u201d, \u201cflag these red\u201d); connected to AI, I can do the rest.")
            self.waiting = {"text": text, "at": time.time()}
            self.show_card("any")
            return
        if picked:
            text = picked
        if self.pending:  # typing something new cancels the waiting change
            self._decide(False, quiet=True)
        self.active_at = time.time()
        if not logged:
            self.log.append({"who": "me", "text": text})
        self.history.append({"role": "user", "parts": [{"text": text}]})
        self._trim()
        self.rounds = 0
        self._call()

    def reset(self) -> None:
        # (Pip's past changes stay undoable: they live in Anki's undo history)
        self.history, self.log, self.pending, self.busy, self.pending_ev = [], [], None, False, None
        self.memory, self.clarify = {}, None
        self._gen = getattr(self, "_gen", 0) + 1
        self.closed_at = self.active_at = 0.0
        self.waiting, self.card, self.prefer, self.prefer_for, self.noted = None, "", None, "", set()

    # ------------------------------------------------ requests without AI (intent.py)
    def _picked(self, text: str) -> str:
        """Typing one of the choices under Pip's last question ("Pharmacology", "the 2nd one") picks it."""
        c = self.clarify
        if not c or time.time() - c["at"] > 600:
            return ""
        t = text.lower().strip(" .!?")
        chips = c["chips"]
        order = {"first": 0, "1": 0, "1st": 0, "one": 0, "second": 1, "2": 1, "2nd": 1, "two": 1, "third": 2, "3": 2, "3rd": 2,
                 "three": 2, "fourth": 3, "4": 3, "4th": 3, "last": len(chips) - 1}
        m = re.fullmatch(r"(?:the )?(first|second|third|fourth|last|1st|2nd|3rd|4th|1|2|3|4|one|two|three)(?: one| option| deck)?", t)
        if m and order[m.group(1)] < len(chips):
            return chips[order[m.group(1)]]["ask"]
        if re.fullmatch(r"(?:yes|yeah|yep|sure|ok|okay|do it|that one)", t) and len(chips) >= 1:
            return chips[0]["ask"]
        for ch in chips:
            lab = re.sub(r"[^\w ]", "", ch["label"].lower()).strip()
            if t and (t == lab or (len(t) > 3 and lab.startswith(t))):
                return ch["ask"]
        return ""

    def _local(self, text: str, logged: bool = False, note: str = "", shown: str = "") -> bool:
        """Do a request without AI, if intent.parse understands it. Changes still get a "Do it" card each."""
        if not mw.col:
            return False
        plan = intent.parse(text, _world(_here(self.target), self.memory))
        if plan["kind"] == "none" or (plan.get("needs_ai") and brain.available()):
            return False
        if self.pending:   # typing something new sets the waiting change aside
            self._decide(False, quiet=True)
        if not logged:
            self.log.append({"who": "me", "text": shown or text})
        self.active_at = time.time()
        self.history.append({"role": "user", "parts": [{"text": shown or text}]})
        self._trim()
        if note:
            self.emit({"type": "note", "text": note})
        if plan["kind"] in ("ask", "say"):
            self.clarify = {"chips": plan["chips"], "at": time.time()} if plan["chips"] else None
            self.say(plan["text"], plan["chips"])
            self.history.append({"role": "model", "parts": [{"text": plan["text"]}]})
            self.emit({"type": "idle"})
            if plan.get("needs_ai") and not brain.available():
                self.show_card("any")
            return True
        undo = plan["steps"][0]["tool"] == "undo_pip_changes" and len(plan["steps"]) == 1
        if undo and self.memory.get("last") == "setting" and self.memory.get("setting"):
            return self._undo_setting()
        self.clarify = None
        self.busy = True
        self._work = {"calls": [{"name": st["tool"], "args": dict(st["args"]), "step": st} for st in plan["steps"]],
                      "responses": [], "local": plan, "said": []}
        if plan.get("text"):
            self.say(plan["text"])
        self._next_call()
        return True

    def _local_say(self, text: str, chips: list | None = None) -> None:
        if text:
            self._work["said"].append(text)
            self.say(text, chips)

    def _local_done(self) -> None:
        """A request done without AI is finished: what's next (a question it left, follow-up chips), then idle."""
        w = self._work
        plan = w.get("local") or {}
        after = plan.get("after")
        if after:
            self.clarify = {"chips": after["chips"], "at": time.time()} if after.get("chips") else None
            self._local_say(after["text"], after.get("chips"))
        self.busy = False
        summary = " ".join(w["said"]) or "Done."
        self.history.append({"role": "model", "parts": [{"text": summary[:600]}]})
        w["local"] = None
        self.emit({"type": "idle"})

    def _remember(self, tool: str, args: dict, step: dict | None, result: dict | None = None) -> None:
        """What "them", "those" and "undo that" mean next."""
        if isinstance(args.get("query"), str) and args["query"].strip():
            self.memory.update(query=args["query"], label=(step or {}).get("shown") or "those cards", shown=(step or {}).get("shown"))
        if tool in NEEDS_OK:
            self.memory["last"] = "change"
        if result and result.get("suspended_query"):
            self.memory.update(suspended_query=result["suspended_query"], suspended=result.get("suspended"))

    def _undo_setting(self) -> bool:
        """"Undo that" right after Pip changed a setting (daily goal, Focus, theme): put it back."""
        st = self.memory.pop("setting")
        self.memory["last"] = ""
        key, old = st["key"], st["old"]
        text = ""
        if key == "daily_goal":
            set_conf(daily_goal=old)
            _refresh_home()
            text = f"Your daily goal is back to {old} reviews."
        elif key == "focus":
            from . import focus

            focus.set_on(bool(old), "pip")
            text = "Focus is back " + ("on." if old else "off.")
        elif key == "theme":
            run_action("theme:" + old)
            text = f"The theme is back to {old.capitalize()}."
        self.say(text)
        self.history.append({"role": "model", "parts": [{"text": text or "Done."}]})
        self.emit({"type": "idle"})
        return True

    # ------------------------------------------------ connecting AI to Pip from the chat
    def show_card(self, kind: str) -> None:
        self.card, self.card_at = kind, time.time()
        self.later = False   # (you asked for something that needs AI: the card is back)
        self.emit({"type": "needkey", "only": "plan" if kind == "plan" else "", "setup": setup_view()})

    def _window(self):
        try:
            return self.target.window() if self.target is not None else mw
        except RuntimeError:
            return mw

    def _pasted_key(self, text: str, key_ok: bool) -> None:
        p = brainflow.key_service(text) or "groq"
        name = brain.label(p)
        if not key_ok:   # only Pip's own window takes a key: card templates and deck descriptions run elsewhere
            self.emit({"type": "error", "text": f"That looks like {brainflow.a_key(p)}, so I didn't send it anywhere. Paste it in Profile, under my AI.",
                       "action": {"id": "fix:" + p, "label": "Paste it in Profile"}})
            return
        self.say(f"That looks like {brainflow.a_key(p)}. I didn't send it anywhere: it's saved on this computer, and I'm checking it now.")

        def then(res: dict) -> None:
            if not res.get("ok"):
                self.emit({"type": "error", "text": f"That {name} key didn't work. {res.get('msg') or ''}".strip(),
                           "action": {"id": "fix:" + p, "label": "Fix it"}})
                return
            had_waiting = bool(self.waiting)   # (choosing below answers it, and says so)
            if not brainflow.works(brain.provider()):
                brainflow.choose(p)   # the AI you had isn't working (or there's none): this one takes over
            if brain.provider() == p:
                if not had_waiting:
                    self.say(f"It works! I'm using {name} now.")
            else:
                self.say(f"It works. I'm still using {brain.label()}; you can switch in Profile.")

        brainflow.paste_key(p, text, then=then)

    def _took(self, p: str):
        def then(res: dict) -> None:
            if res.get("ok") and not brainflow.works(brain.provider()):
                brainflow.choose(p)   # the AI you had isn't working: this one takes over
        return then

    def setup_cmd(self, arg: str, key_ok: bool) -> None:
        """The card's buttons: lumen:pip:brain:<verb>[:arg]."""
        from aqt.utils import openLink

        verb, _, rest = arg.partition(":")
        if verb == "key" and not key_ok:
            return   # a key only from Pip's own window (never a page that can hold card or deck HTML)
        if verb in ("signin", "allow"):
            retry = self.card == "plan"
            brainflow.sign_in("chatgpt_plan", reconsent=verb == "allow", win=self._window(),
                              then=self._again if retry else self._took("chatgpt_plan"))
        elif verb == "groq":
            openLink(brain.PROVIDERS["groq"]["get"])
        elif verb == "key":
            try:
                key = json.loads(rest)
            except ValueError:
                return
            if isinstance(key, str):
                brainflow.paste_key("groq", key, then=self._took("groq"))
        elif verb == "cancel":
            brainflow.cancel()
        elif verb == "copy":
            brainflow.copy_link()
        elif verb == "again":
            brainflow.open_again()

    def on_setup(self) -> None:
        """An AI setup moved on (here, in Profile or in the welcome tour)."""
        settled = not brainflow.settling()
        working = settled and brainflow.works(brain.provider())
        if self.card:
            v = setup_view()
            if self.card == "plan":   # reconnecting ChatGPT: done when a fresh check of the plan passed
                r = v["plan"].get("result") or {}
                done = (settled and not v["plan"].get("busy") and r.get("ok") and not r.get("info")
                        and r.get("at", 0) >= self.card_at)
            else:
                done = working
            self.emit({"type": "setup", "setup": v, "done": bool(done), "label": brain.label() if done else ""})
            if done:
                self.card = ""
        if working:
            self._answer_waiting()

    def _answer_waiting(self) -> None:
        """The question asked before Pip had AI: answer it now (if Pip is free and it isn't stale)."""
        if not self.waiting or self.busy:
            return
        w, self.waiting = self.waiting, None
        if time.time() - w["at"] < 15 * 60:
            short = w["text"] if len(w["text"]) <= 60 else w["text"][:59].rstrip() + "…"
            self.say(f"I'm connected! Now, about “{short}”…")
            self.ask(w["text"], logged=True)

    def _again(self, res: dict) -> None:
        """Reconnected to your ChatGPT plan after an error: try the last question again."""
        if res.get("ok") and not self.busy and self.history and self.history[-1]["role"] == "user":
            self.rounds = 0
            self._call()

    def act(self, aid: str) -> None:
        """The button under an error (or a note): lumen:pip:act:<id>."""
        from aqt.utils import openLink

        from . import profile, siwc

        if aid in ("fix", "backup") or aid.startswith("fix:"):
            row = aid[4:] if aid.startswith("fix:") else None
            profile.show(section="brain", row=row if row in brain.PROVIDERS else None)
        elif aid in ("reconnect", "allow"):
            self.show_card("plan")
            brainflow.sign_in("chatgpt_plan", reconsent=aid == "allow", win=self._window(), then=self._again)
        elif aid == "retry":
            self._again({"ok": True})
        elif aid == "usage":
            openLink(siwc.USAGE_URL)

    def _error_event(self, e, err: str | None) -> dict:
        """What Pip says when a request failed, with one thing you can do about it."""
        from . import siwc

        text = str(e) if e is not None else (err or "Something went wrong.")
        kind = getattr(e, "kind", "other") if e is not None else "other"
        p = brain.provider()
        ev: dict = {"type": "error", "text": text}
        if kind == "auth":
            s = siwc.status() if p == "chatgpt_plan" else {}
            if p != "chatgpt_plan":
                ev["action"] = {"id": "fix", "label": "Fix it"}
            elif s.get("reauth") or not s.get("signed_in"):
                ev["action"] = {"id": "reconnect", "label": "Reconnect"}
            elif not s.get("plan"):
                ev["action"] = {"id": "allow", "label": "Allow plan use"}
            else:   # signed in and shared, but ChatGPT won't let apps use this plan: signing in again won't help
                ev["action"] = {"id": "fix", "label": "Choose another AI"}
        elif kind == "busy" and (getattr(e, "daily", False) or brain.limited_until(p)):
            until = brain.limited_until(p)
            if brain.PROVIDERS.get(p, {}).get("free") and until:
                ev["text"] = f"You've used today's free {brain.label(p)} requests. They come back at {_clock(until)}."
            backups = brain.fallback_names(p) if p in brain.FREE_CLOUD else []
            if backups and conf().get("brain_fallback", True):
                ev["action"] = {"id": "retry", "label": "Try again"}
            elif backups:   # there is one, but "Keep going when … is busy" is off
                ev["action"] = {"id": "backup", "label": "Turn on backups"}
            else:
                ev["action"] = {"id": "backup", "label": "Add a free backup" if p in brain.FREE_CLOUD else "Choose another AI"}
        elif kind != "refused":   # busy, offline, or something unexpected: it may work in a moment
            ev["action"] = {"id": "retry", "label": "Try again"}
        return ev

    def _trim(self) -> None:
        # keep the last ~12 user turns; cut only at a plain user message
        starts = [i for i, c in enumerate(self.history)
                  if c["role"] == "user" and any("text" in p for p in c["parts"])]
        if len(starts) > 12:
            self.history = self.history[starts[-12]:]

    def _call(self) -> None:
        self.busy = True
        self.rounds += 1
        self.emit({"type": "thinking", "slow": brain.provider() == "local"})
        if self.prefer and self.prefer_for != brain.provider():   # you chose another AI since a backup stepped in
            self.prefer, self.noted = None, {n for n in self.noted if not n.startswith("fb:")}
        hist, prefer = list(self.history), self.prefer
        gen = self._gen = getattr(self, "_gen", 0) + 1   # a New chat (reset) while the tag map loads drops this call

        def waiting(text: str) -> None:   # (called from the background thread)
            mw.taskman.run_on_main(lambda: self.emit({"type": "wait", "text": text}))

        def go(_=None) -> None:
            if gen != getattr(self, "_gen", 0) or not mw.col:
                return
            system = _system(self.target)

            def work():
                try:
                    return brain.generate(hist, system, TOOLS, temperature=0.5, prefer=prefer, on_wait=waiting)
                except brain.BrainError as e:
                    return {"_error": e}

            brain.run(work, self._got)

        # The instructions include a map of your tags. Rebuilding it (the first message, or after
        # notes change) reads every note, so that part runs in the background, not here.
        if _tags_stale():
            from aqt.operations import QueryOp

            QueryOp(parent=mw, op=lambda col: knowledge._index(), success=go).failure(lambda e: go()).run_in_background()
        else:
            go()

    def _got(self, content: dict | None, err: str | None) -> None:
        e = content.get("_error") if isinstance(content, dict) else None
        if err or e is not None or not isinstance(content, dict):
            self.busy = False
            # drop the unanswered turn so the conversation stays valid
            while self.history and self.history[-1]["role"] != "user":
                self.history.pop()
            if self._fallback(e):
                return
            self.emit(self._error_event(e, err))
            if self.waiting and not brainflow.settling() and brainflow.works(brain.provider()):
                self._answer_waiting()
            return
        by, instead_of = content.get("_provider", ""), content.get("_fallback_from", "")
        self.history.append(content)
        text = brain.text_of(content)
        calls = [p["functionCall"] for p in content["parts"] if "functionCall" in p]
        if text:
            self.say(text)
        if instead_of and by:
            self.prefer, self.prefer_for = by, instead_of   # keep this conversation on the backup that answered
            if "fb:" + by not in self.noted:
                self.noted.add("fb:" + by)
                self.emit({"type": "note", "text": f"{brain.label(instead_of)} is busy, so {brain.label(by)} is answering for now."})
        if by == "chatgpt_plan" and "plan" not in self.noted:
            self.noted.add("plan")
            self.emit({"type": "note", "text": "Answering with your ChatGPT plan.", "link": {"id": "usage", "label": "Manage usage"}})
        if not calls:
            self.busy = False
            self.emit({"type": "idle"})
            if self.waiting and not brainflow.settling() and brainflow.works(brain.provider()):
                self._answer_waiting()
            return
        self._work = {"calls": calls, "responses": []}
        self._next_call()

    def _fallback(self, e) -> bool:
        """The AI service is busy, out of free requests or offline: a request Pip understands by itself is done anyway."""
        kind = getattr(e, "kind", "other") if e is not None else "other"
        if kind not in ("busy", "network") or not self.history or self.history[-1]["role"] != "user":
            return False
        last = next((p["text"] for p in self.history[-1]["parts"] if "text" in p), "")
        if not last or intent.parse(last, _world(_here(self.target), self.memory))["kind"] != "do":
            return False
        self.history.pop()   # (_local writes this turn again, with its answer)
        return self._local(last, logged=True, note=f"{brain.label()} isn't answering right now, so I did this one myself.")

    def _next_call(self) -> None:
        from . import context

        w = self._work
        local = bool(w.get("local"))
        while w["calls"]:
            call = w["calls"].pop(0)
            name, raw = call.get("name", ""), call.get("args") or {}
            raw = raw if isinstance(raw, dict) else {}
            tool = _ALIASES.get(name, name)
            step = call.get("step")
            # “the selected cards” (lumen:selected) and question IDs (uworld:957) become real searches here
            args = {k: (context.expand(v) if k == "query" and isinstance(v, str) else v) for k, v in raw.items()}
            if tool in NEEDS_OK:
                ok, preview = self._preview(tool, args, raw, (step or {}).get("shown"))
                if not ok:  # nothing to do (e.g. no matches): tell Pip, or say so
                    if local:
                        self._local_say(_plain(preview))
                        continue
                    w["responses"].append(self._resp(name, {"error": preview}))
                    continue
                self.pending = {"name": tool, "call": name, "args": args, "id": str(time.time()),
                                "summary": preview.get("summary", "change"), "step": step}
                self.busy = False
                preview = {k: (re.sub(r"#?AK_Step\d_v\d+::", "", v) if isinstance(v, str) else v) for k, v in preview.items()}
                self.pending_ev = {"type": "confirm", "id": self.pending["id"], **preview}
                self.emit(self.pending_ev)
                return
            try:
                result = self._run(tool, args)
            except Exception as e:  # noqa: BLE001
                result = {"error": str(e)}
            if local:
                self._remember(tool, args, step, result)
                last = not w["calls"]
                plan = w["local"]
                self._local_say(intent.phrase(tool, args, result, step, _anki_today()),
                                plan.get("chips") if last and "error" not in result else None)
                if last and plan.get("chips"):
                    self.clarify = {"chips": plan["chips"], "at": time.time()}
                continue
            w["responses"].append(self._resp(name, result))
        if local:
            self._local_done()
            return
        self._send_responses()

    def _send_responses(self) -> None:
        w = self._work
        self.history.append({"role": "user", "parts": w["responses"]})
        if self.rounds >= 12:  # enough for multi-step jobs (look up → check → act → report)
            self.busy = False
            msg = "That took more steps than I can take in one go. Say “keep going” and I'll carry on."
            self.history.append({"role": "model", "parts": [{"text": msg}]})
            self.say(msg)
            self.emit({"type": "idle"})
            return
        self._call()

    @staticmethod
    def _resp(name: str, result: dict) -> dict:
        # (no call ids: services pair answers with calls by order, and an id from one service can't go to a backup)
        return {"functionResponse": {"name": name, "response": result}}

    def decide(self, pid: str, ok: bool) -> None:
        if self.pending and self.pending["id"] == pid:
            self._decide(ok)

    def _decide(self, ok: bool, quiet: bool = False) -> None:
        p, self.pending, self.pending_ev = self.pending, None, None
        w = self._work
        call = p.get("call", p["name"])
        if w.get("local"):
            if not ok:
                w["calls"].clear()
                self.emit({"type": "resolved", "ok": False, **({"id": p["id"]} if quiet else {})})
                if not quiet:
                    self._local_say("Okay, I won't.")
                    self._local_done()
                else:
                    w["local"] = None
                return
            self.busy = True
            self.emit({"type": "resolved", "ok": True})

            def done_local(result: dict) -> None:
                if "error" not in result:
                    self._remember(p["name"], p["args"], p.get("step"), result)
                    self.emit({"type": "changed", "text": result.get("summary", "Done"), "label": result.get("undo_label", ""),
                               "follow": result.pop("follow", None)})
                    w["said"].append(result.get("summary", "Done") + ".")
                    self.log.append({"who": "pip", "text": "\u2713 " + result.get("summary", "Done")})   # (a chat opened again shows it)
                else:
                    self._local_say(_plain(result["error"]))
                    w["calls"].clear()
                self._next_call()

            self.pending_summary = p.get("summary", "change")
            try:
                self._change(p["name"], p["args"], done_local)
            except Exception as e:  # noqa: BLE001
                done_local({"error": str(e)})
            return
        if not ok:
            w["responses"].append(self._resp(call, {"result": "The user chose not to do this."}))
            for c in w["calls"]:   # every call gets an answer (Gemini, Claude and OpenAI all insist)
                w["responses"].append(self._resp(c.get("name", ""), {"result": "Skipped: the user turned down the change before it."}))
            w["calls"].clear()
            if quiet:
                self.emit({"type": "resolved", "ok": False, "id": p["id"]})   # its card stops looking clickable
                self.history.append({"role": "user", "parts": w["responses"]})
                self.history.append({"role": "model", "parts": [{"text": "Okay, I won't."}]})
                return
            self.emit({"type": "resolved", "ok": False})
            self._send_responses()
            return
        self.busy = True
        self.emit({"type": "resolved", "ok": True})

        def finished(result: dict) -> None:
            w["responses"].append(self._resp(call, result))
            if "error" not in result:
                self.emit({"type": "changed", "text": result.get("summary", "Done"), "label": result.get("undo_label", ""),
                           "follow": result.pop("follow", None)})   # e.g. "Unsuspend them too" (suspended cards were moved)
            self._next_call()

        self.pending_summary = p.get("summary", "change")
        try:
            self._change(p["name"], p["args"], finished)
        except Exception as e:  # noqa: BLE001
            finished({"error": str(e)})

    # ------------------------------------------------ tools
    def _preview(self, name: str, a: dict, raw: dict | None = None, described: str | None = None) -> tuple[bool, dict | str]:
        """The "Do it" card for a change. `raw` is the call as Pip wrote it: the card shows its search
        ("the selected cards", "uworld:957") rather than the long one it expands to. `described`: a request
        understood without AI says which cards in words ("Cards you keep failing in Renal (tag Systems › Renal)")."""
        from . import context

        q = (raw or {}).get("query")
        return pip_actions.preview(name, a, described or (context.shown(q) if isinstance(q, str) else None))

    def _change(self, name: str, a: dict, done) -> None:
        pip_actions.apply(name, a, self.pending_summary, done)

    def _run(self, name: str, a: dict) -> dict:
        col = mw.col
        if name in knowledge.READ_NAMES:
            return knowledge.run(name, a)
        if name == "find_cards":
            cids = _find(a["query"])
            out: dict[str, Any] = {"count": len(cids)}
            if cids:
                ids = ",".join(str(int(c)) for c in cids)
                out["suspended"] = col.db.scalar(f"select count() from cards where queue = -1 and id in ({ids})")
                out["decks"] = {col.decks.name_if_exists(d) or "?": n for d, n in col.db.all(
                    f"select (case when odid then odid else did end), count() from cards where id in ({ids}) group by 1 order by 2 desc limit 4")}
                rows = col.db.all(
                    "select n.sfld from cards c join notes n on n.id=c.nid where c.id in (%s)" % ",".join(str(int(c)) for c in cids[:4]))
                out["examples"] = [strip(str(r[0]), 100) for r in rows]
            return out
        if name == "list_decks":
            due = _due_map()
            decks = []
            for d in col.decks.all_names_and_ids(skip_empty_default=True):
                n = due.get(int(d.id), (0, 0, 0))
                decks.append(f"{d.name} (new {n[0]}, learn {n[1]}, review {n[2]})")
            return {"decks": decks[:120]}
        if name == "study_overview":
            from . import stats, pomodoro

            per_day = stats.daily_reviews(30)
            cur, best = stats.streak(per_day)
            ret, _ = stats.retention(30)
            fc = stats.forecast(2)
            today = stats.today_summary(per_day)
            return {"today": today, "daily_goal": conf().get("daily_goal", 150), "streak_days": cur, "best_streak": best,
                    "retention_30d": ret, "due_today": fc[0] if fc else None, "due_tomorrow": fc[1] if len(fc) > 1 else None,
                    "focus_timer": pomodoro.pomo.state() if pomodoro.pomo else None}
        if name == "open_deck":
            did = _deck_by_name(a.get("deck", ""))
            if not did:
                return {"error": f"No deck called {a.get('deck')}"}
            open_deck(did)
            return {"result": f"Opened {col.decks.name(did)}"}
        if name == "browse":
            browse(a.get("query", ""))
            return {"result": "Browser opened"}
        if name == "open_screen":
            aid = SCREENS.get(str(a.get("screen") or ""))
            if not aid:
                return {"error": f"No screen called {a.get('screen')}"}
            if aid in ("coach", "onboard") and look() != "lumen":
                return {"error": TOURS_NEED_LUMEN}
            run_action(aid)
            return {"result": "opened", "id": aid}
        if name == "run_action":   # the ⌘K bar's actions, for requests understood without AI
            aid = str(a.get("id") or "")
            if aid not in _LOCAL_ACTIONS and not aid.startswith("theme:"):
                return {"error": f"Unknown action {aid}"}
            if aid in ("coach", "onboard") and look() != "lumen":
                return {"error": TOURS_NEED_LUMEN}
            if aid == "pip" and a.get("on") is not None and bool(a["on"]) == bool(conf().get("mascot_enabled", True)):
                return {"result": "already", "id": aid, "on": bool(a["on"])}
            if aid in ("cram_start", "cram_end"):
                from . import cram

                if not mw.col or cram.active(mw.col) is None:
                    return {"error": "There's no cram running"}
            run_action(aid)
            return {"result": "done", "id": aid, **({"on": bool(a["on"])} if a.get("on") is not None else {})}
        if name == "set_focus_mode":
            from . import focus

            on = bool(a.get("on"))
            was = focus.on()
            if was != on:
                focus.set_on(on, "pip")
                self.memory.update(setting={"key": "focus", "old": was}, last="setting")
            return {"result": "Focus is on" if on else "Focus is off", "already": was == on}
        if name == "set_daily_goal":
            try:
                n = max(1, min(5000, int(a.get("reviews"))))
            except (TypeError, ValueError):
                return {"error": "reviews must be a number"}
            old = int(conf().get("daily_goal", 150) or 150)
            set_conf(daily_goal=n)
            _refresh_home()
            self.memory.update(setting={"key": "daily_goal", "old": old}, last="setting")
            return {"result": f"Daily goal set to {n} reviews (it was {old})", "goal": n, "was": old}
        if name == "open_deck_options":
            did = _deck_by_name(a.get("deck", ""))
            if not did:
                return {"error": f"No deck called {a.get('deck')}"}
            if col.decks.is_filtered(did):
                return {"error": f"{col.decks.name(did)} is a filtered deck: it has its own search, not daily options"}
            from aqt.deckoptions import display_options_for_deck_id

            display_options_for_deck_id(did)
            return {"result": f"Opened the options for {col.decks.name(did)}", "deck": col.decks.name(did)}
        if name == "cram_for_exam":
            from . import cram, takebreak

            if not cram.supported(cram.anki_version()):
                return {"error": "Cram needs Anki 23.12 or newer. A filtered deck of what the exam covers is the closest thing"}
            preset: dict = {}
            deck = ""
            if a.get("deck"):
                did = _deck_by_name(a["deck"])
                if not did:
                    return {"error": f"No deck called {a['deck']}"}
                preset["did"], deck = int(did), col.decks.name(did)
            if a.get("exam_in_days"):
                try:
                    preset["exam_days"] = cram.clamp_exam_days(int(a["exam_in_days"]))
                except (TypeError, ValueError):
                    pass
            if cram.active(col) is not None:
                preset = {"edit": True}
            takebreak.open_window({"kind": "all"}, "cram", cram=preset)
            return {"result": "Opened Cram in the Schedule window" + (f" with {deck} picked" if deck else "")
                              + ". Nothing changes until they pick the exam day and press its button.", "deck": deck,
                    "exam_in_days": a.get("exam_in_days"), "editing": bool(preset.get("edit"))}
        if name == "focus_timer":
            from . import pomodoro

            if not pomodoro.pomo:
                return {"error": "timer unavailable"}
            if not pomodoro.enabled():
                pomodoro.set_enabled(True)
            if a.get("minutes"):
                pomodoro.pomo.apply_settings({"work": max(1, min(180, int(a["minutes"])))})
            act = a.get("action")
            p = pomodoro.pomo
            if act == "start" and not p.state().get("running"):
                p.start()
            elif act == "pause" and p.state().get("running"):
                p.pause()
            elif act == "reset":
                p.reset()
            p.push()
            return {"result": "ok", "timer": p.state()}
        if name == "set_theme":
            from .util import conf_get

            t = str(a.get("theme") or "system")
            if t not in THEME_NAMES:
                return {"error": f"No theme called {t}"}
            old = str(conf_get("theme", "pines") or "pines")
            run_action("theme:" + t)
            if old != t:
                self.memory.update(setting={"key": "theme", "old": old}, last="setting")
            return {"result": "theme changed", "theme": t}
        if name == "ask_explain":
            from . import sidebar

            q = str(a.get("question") or "").strip()[:2000]
            if not q:
                return {"error": "No question given"}
            site = sidebar.ask(q)
            return {"result": f"Opened Explain on {site}. The question is being typed into its message box (or copied, if the "
                              "site isn't signed in); nothing is sent until the user presses Enter."}
        if name == "take_a_break":
            from . import takebreak

            return takebreak.open_from_pip(a)
        if name == "explain_current_card":
            from . import ai

            if not ai.current_card():
                return {"error": "No card is on screen: they need to be reviewing."}
            _explain("")   # the Explain site they chose (Profile), every time
            return {"result": "Sent to the Explain sidebar"}
        return {"error": f"Unknown tool {name}"}


session = Session()

# what "yes" and "no" look like when a "Do it" card is waiting
_YES = re.compile(r"(?i)^(?:y|ya|yes|yep|yup|yeah|yea|sure|ok|okay|k|kk|do it|go|go ahead|go for it|confirm|confirmed|please do|yes please|"
                  r"sounds good|perfect|alright|absolutely|definitely|\U0001f44d)[.! ]*$")
_NO = re.compile(r"(?i)^(?:n|no|nope|nah|cancel|stop|don't|dont|do not|never ?mind|nvm|not now|no thanks|wait)[.! ]*$")
# the ⌘K bar's actions a request understood without AI may run (run_action)
_LOCAL_ACTIONS = {"home", "study", "add", "browse", "stats", "insights", "profile", "customize", "updates", "connect", "chat", "sync", "break",
                  "cram", "cram_start", "cram_end", "phone", "party", "games", "remote_settings", "remote_setup", "coach", "onboard",
                  "focus", "pip", "undo", "pomo"}


def _plain(why) -> str:
    """A preview's "why not" as a sentence for the chat (it's written for the AI: no trailing instructions)."""
    t = str(why or "").strip()
    t = re.sub(r":? ?(?:pick another name, or refill it with rebuild_filtered_deck|Use the full name)$", "", t)
    t = t.replace("rebuild_filtered_deck", "rebuild").replace("move_cards_to", "a deck to keep the cards in")
    return t if t.endswith((".", "!", "?")) else t + "."


def _anki_today():
    import datetime

    try:
        return datetime.date.fromtimestamp(mw.col.sched.day_cutoff - 86400)
    except Exception:  # noqa: BLE001
        return datetime.date.today()


def _refresh_home() -> None:
    """The home screen's goal ring, after the goal changed."""
    if mw.state == "deckBrowser":
        try:
            mw.deckBrowser.refresh()
        except Exception:  # noqa: BLE001
            pass


# ====================================================================== bridge
_find_state: dict = {"running": False, "next": None}


def _find_async(seq: int, q: str) -> None:
    """One ⌘K search at a time. Keystrokes that arrive meanwhile replace each other,
    and only the newest runs next, so fast typing never queues up a backlog of searches
    that would hold up Anki's own work (the "Processing…" box)."""
    from aqt.operations import QueryOp

    if _find_state["running"]:
        _find_state["next"] = (seq, q)
        return
    _find_state["running"] = True

    def after(res: dict) -> None:
        _find_state["running"] = False
        nxt, _find_state["next"] = _find_state["next"], None
        if nxt:
            return _find_async(*nxt)   # something newer was typed: this result is already stale
        mw.web.eval(f"window.lumenAssist && lumenAssist.results({seq}, {json.dumps(res)});")

    try:
        here = _here()
    except Exception:  # noqa: BLE001  (the bar still finds decks, tags and cards)
        here = None
    QueryOp(parent=mw, op=lambda _col: find(q, here), success=after).failure(
        lambda e: after({"decks": [], "tags": [], "cards": []})).run_in_background()


# ---------------------------------------------------------------- changes need your own click or typing
# Card templates, fields and deck descriptions run their own JavaScript in the main window's page, and it can call
# pycmd just as the chat does. So there a change only goes ahead after real input: a press on the change's own Do it
# button after its card appeared, or Enter after really typing "yes". Real input comes from the window system: Qt marks
# it spontaneous and the page marks it trusted, and a page's script can make neither. What a press landed on is noted
# by a listener in a JavaScript world of its own (_PRESS), which the page's scripts can't reach or fake.
# A press is a click, or Enter or Space on a button you reached with Tab from inside the bar or the chat. A page's
# script can move the keyboard onto a button but can't press Tab, and Enter and Space are also how you review, so a
# key only counts on a button the keyboard reached that way (noted in that world too, where the page can't see it).
_REAL = {"at": 0.0, "wall": 0.0, "how": "", "typed": "", "line": ""}
_WORLD = 1   # QWebEngineScript's ApplicationWorld: the page's own scripts run in world 0
_PRESS = """(function(){ if (window.__lumenPress !== undefined) return; window.__lumenPress = null;
  var tabbed = new WeakSet(), tabAt = 0, last = null;
  // only Lumen's own buttons: in the bar or the chat (each one hangs off the page's body), never in a card, whose own
  // elements can wear the same classes
  function ours(b){ var home = b && b.closest(".as-root, .as-bubbles"); return home && home.parentElement === document.body && !b.closest("#qa") ? b : null; }
  function on(e){ return e.target && e.target.closest ? ours(e.target.closest(".as-yes, .as-undo")) : null; }
  function note(b, how){
    if (!b) return {t: Date.now()};
    if (b.classList.contains("as-undo")) return {undo: true, how: how, t: Date.now()};
    var card = b.closest(".as-confirm"), t = card && card.querySelector(".t"), ok = !!t;
    for (var x = b; ok && x && x.nodeType === 1; x = x.parentElement) {
      var st = getComputedStyle(x); if (st.visibility === "hidden" || +st.opacity < 0.9) ok = false;
    }
    return ok ? {id: card.getAttribute("data-id"), title: t.textContent, label: b.textContent, how: how, t: Date.now()} : {t: Date.now()};
  }
  // what a message to Pip said, as a real key or press sent it (window.__lumenSaid): the message box on Enter (or Tab
  // in the bar, which asks too), the Send button and the bar's Ask row (the box's text), or a suggestion's own words
  function said(text){ window.__lumenSaid = {text: String(text == null ? "" : text), t: Date.now()}; }
  function chip(e){ return e.target && e.target.closest ? ours(e.target.closest(".as-chip[data-ask], .as-follow[data-ask], .as-send, .as-item.k-ask")) : null; }
  function sent(b){
    var r = b.closest(".as-root, .as-bubbles"), i = r && r.querySelector(".as-input, .as-say input");
    return b.matches(".as-send, .as-item") ? (i ? i.value : "") : b.getAttribute("data-ask");
  }
  addEventListener("pointerdown", function(e){
    if (!e.isTrusted) return;
    window.__lumenPress = note(on(e), "click");
    var c = chip(e); if (c) said(sent(c));
  }, true);
  addEventListener("keydown", function(e){
    if (!e.isTrusted) return;
    var box = e.target && e.target.matches && e.target.matches(".as-input, .as-say input");
    if (box && (e.key === "Enter" || e.key === "Tab")) said(e.target.value);
    if (e.key === "Tab") { tabAt = Date.now(); return; }
    if (e.key !== "Enter" && e.key !== " ") return;
    var b = on(e), c = chip(e);
    window.__lumenPress = note(b && tabbed.has(b) && document.activeElement === b ? b : null, "key");
    if (c && !box && tabbed.has(c) && document.activeElement === c) said(sent(c));
  }, true);
  addEventListener("focusin", function(e){   // (from: what had the keyboard, even if it was hidden since, like a pressed Do it)
    var b = on(e) || chip(e), from = e.relatedTarget || last; last = e.target;
    if (!b) return;
    var home = b.closest(".as-root, .as-bubbles");
    if (Date.now() - tabAt < 300 && home && from && from !== b && home.contains(from)) tabbed.add(b); else tabbed.delete(b);
  }, true);
})();"""


class _RealInput(QObject):
    def eventFilter(self, obj, ev):  # noqa: N802  (Qt's name)
        try:
            t = ev.type()
            if t == QEvent.Type.ChildAdded and isinstance(ev.child(), QWidget):
                ev.child().installEventFilter(self)   # (QtWebEngine makes its input widget again after a crash)
            elif not ev.spontaneous():
                pass
            elif t in (QEvent.Type.MouseButtonPress, QEvent.Type.TouchBegin, QEvent.Type.TabletPress):
                _REAL.update(at=time.monotonic(), wall=time.time(), how="click")
            elif t == QEvent.Type.KeyPress:
                k = ev.key()
                if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                    _REAL.update(at=time.monotonic(), wall=time.time(), how="enter", line=_REAL["typed"], typed="")
                    return False
                if k == Qt.Key.Key_Space:   # (a key press on a button, see _PRESS; it's also typed)
                    _REAL.update(at=time.monotonic(), wall=time.time(), how="space")
                elif k == Qt.Key.Key_Tab:   # (Tab in the bar asks Pip: see _said)
                    _REAL.update(at=time.monotonic(), wall=time.time(), how="tab")
                if k == Qt.Key.Key_Backspace:
                    _REAL["typed"] = _REAL["typed"][:-1]
                elif ev.text() and ev.text().isprintable():
                    _REAL["typed"] = (_REAL["typed"] + ev.text())[-40:]   # (only the end of a line, only in memory)
        except Exception:  # noqa: BLE001  (never in the way of typing)
            pass
        return False


def _watch_input() -> None:
    f = _RealInput(mw)
    mw._lumen_real_input = f
    for w in [mw.web] + mw.web.findChildren(QWidget):
        w.installEventFilter(f)
    sc = QWebEngineScript()   # every page the main window shows
    sc.setName("lumen-press")
    sc.setWorldId(_WORLD)
    sc.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady)
    sc.setRunsOnSubFrames(False)
    sc.setSourceCode(_PRESS)
    mw.web.page().scripts().insert(sc)
    mw.web.page().runJavaScript(_PRESS, _WORLD)


def _by_hand(how: str, text: str = "", since: float = 0.0) -> bool:
    """Real input in the main window's page in the last second (and after `since`, a time.time()): "click", "key"
    (Enter or Space: only with _PRESS's word on what it pressed), "typed" (Enter, or the Send button, after really
    typing `text`), or "act" (a click or Enter, as the bar's rows take)."""
    if time.monotonic() - _REAL["at"] > 1.0 or _REAL["wall"] <= since:
        return False
    if how == "click":
        return _REAL["how"] == "click"
    if how == "key":
        return _REAL["how"] in ("enter", "space")
    if how == "typed":
        said = re.sub(r"\W+", "", (_REAL["line"] if _REAL["how"] == "enter" else _REAL["typed"]).lower())
        want = re.sub(r"\W+", "", text.lower())
        return bool(want) and said.endswith(want)
    return _REAL["how"] in ("click", "enter")


def _pressed(since: float, then, want) -> None:
    """then(True) when the last real press (a click, or a key on a button you tabbed to), made after `since`, landed
    where want(press) says: _PRESS's note of it, for that same press as Qt saw it."""
    how = "click" if _by_hand("click", since=since) else "key" if _by_hand("key", since=since) else ""
    if not how:
        return then(False)

    def seen(v) -> None:
        try:
            p = json.loads(v) if isinstance(v, str) else None
        except ValueError:
            p = None
        then(isinstance(p, dict) and p.get("how") == how and abs(float(p.get("t") or 0) / 1000 - _REAL["wall"]) < 0.5 and want(p))

    mw.web.page().runJavaScript("JSON.stringify(window.__lumenPress || null)", _WORLD, seen)


def _said(text: str, then) -> None:
    """then(True) when a message to Pip from the main window's page is your own: the last real Enter, Tab, Space or
    click (in the last 2 seconds) sent exactly this text from Lumen's chat (_PRESS's note: the message box, the Send
    button, the bar's Ask row or a suggestion's words). A card's or deck's own script can call pycmd too, but it can't
    make that note, so it can't put a request in the chat as if you'd typed it."""
    if time.monotonic() - _REAL["at"] > 2.0 or _REAL["how"] not in ("click", "enter", "tab", "space"):
        return then(False)
    want = " ".join(text.split())

    def seen(v) -> None:
        try:
            p = json.loads(v) if isinstance(v, str) else None
        except ValueError:
            p = None
        then(isinstance(p, dict) and abs(float(p.get("t") or 0) / 1000 - _REAL["wall"]) < 0.5
             and " ".join(str(p.get("text") or "").split()) == want)

    mw.web.page().runJavaScript("JSON.stringify(window.__lumenSaid || null)", _WORLD, seen)


def _pressed_do_it(pid: str, then) -> None:
    """then(True) when the last real press, made after this change's card appeared, was on its own Do it button, under
    its own title (so what you pressed said what it does)."""
    ev = session.pending_ev or {}
    try:
        since = float(pid)
    except ValueError:
        return then(False)
    if ev.get("id") != pid:
        return then(False)
    _pressed(since, then, lambda p: p.get("id") == pid and p.get("title") == ev.get("title") and p.get("label") == (ev.get("button") or "Do it"))


def _undo_said(web, label: str, ok: bool) -> None:
    """Tell the chat whether its Undo button's change was undone (it says so only then; otherwise it's pressable again)."""
    try:
        web.eval(f"window.lumenAssist && lumenAssist.event({json.dumps({'type': 'undo', 'label': label, 'ok': ok})});")
    except Exception:  # noqa: BLE001  (its window was closed)
        pass


def _undo(web, label: str) -> None:
    ok, why = pip_actions.undo_label(label)
    _undo_said(web, label, ok)
    if not ok:
        session.say(why)


# What the bar's rows (and the study page's Add cards) do without real input: they only open a window over the screen
# you're on, so a page's script gains nothing by asking. The rest change something (Sync, Undo, Focus, a theme…), take
# you off the screen you're on (your decks, the tours) or start a server on your network (Phone remote, Party), so they
# wait for your own click or Enter.
_JUST_OPENS = {"add", "browse", "stats", "insights", "profile", "customize", "updates", "connect", "games", "break", "break_away",
               "break_catch", "cram", "remote_settings"}


def on_js(handled, message: str, context):
    if not message.startswith(("lumen:spot:", "lumen:pip:")):
        return handled
    from . import sidebar

    if not _chat_page(context):
        return (True, None)   # the Browse previewer, card layout, editor…: card templates run there, Lumen's chat doesn't
    kind, _, rest = message.partition(":")[2].partition(":")
    cmd, _, arg = rest.partition(":")
    web = getattr(context, "web", None)
    key_ok = _key_page(context)
    if kind == "pip" and cmd in ("ask", "do", "history", "confirm", "brain", "act") and web is not None:
        session.target = web  # replies go where you're chatting
        session.in_pipwin = key_ok
    if kind == "spot":
        if cmd == "open":
            session.opened()
            return (True, {"actions": actions(), "ai": brain.available(), "log": session.log[-20:], "busy": session.busy,
                           "pending": bool(session.pending), "setup": setup_view()})
        if cmd == "q":
            seq, _, q = arg.partition(":")
            _find_async(int(seq), q)
        elif cmd == "act":   # (a bar row can be Undo or Sync: on the main window's page it needs your own click or Enter)
            if key_ok or arg in _JUST_OPENS or _by_hand("act"):
                run_action(arg)
        elif cmd == "deck":
            open_deck(int(arg))
        elif cmd == "tag":
            browse(f'"tag:{arg}"')
        elif cmd == "card":
            browse(f"cid:{int(arg)}")
        elif cmd == "search":
            browse(arg)
        elif cmd == "explain" and arg.strip():   # the ⌘K bar's "Explain …": straight to the sidebar, no AI needed
            sidebar.ask(arg.strip()[:2000])
        elif cmd == "shown":   # the bar opened (1) or closed (0)
            from . import celebrate

            # the top and bottom bars dim with the page, and Anki's one-key shortcuts rest meanwhile (open_bar rests
            # them already at Ctrl+K itself; this is for the page's own Ctrl+K). A finish's games still on their way
            # stay away: you've moved on (the bar also ends the celebration, as Esc does there).
            celebrate.bars_dim(arg == "1", "bar")
            if arg == "1":
                celebrate.keys_pause("bar")
                celebrate.hold_finish_games()
            else:
                celebrate.keys_resume("bar")
        return (True, None)
    # pip:*  (on the main window's page a change needs your own click or typing: see _REAL)
    if cmd == "ask":
        if not key_ok and session.pending and _YES.match(_unquote(arg)) and not _by_hand("typed", arg, float(session.pending["id"])):
            session.say("To make this change, press \u201cDo it\u201d on the card above.")
            return (True, None)
        if key_ok or _by_hand("typed", arg):   # (Pip's own window; or every letter of it really typed, then Enter)
            session.ask(arg, key_ok=key_ok)
            return (True, None)
        # (otherwise only what your own last press sent; anything else gets no answer at all, not even a "didn't catch
        # that": a script could time one to your click on something else and make Pip speak)
        _said(arg, lambda ok: ok and session.ask(arg))
    elif cmd == "do":   # the ⌘K bar's first row: the request as understood without AI
        if key_ok or _by_hand("act"):
            session.ask(arg, key_ok=key_ok, local=True)
    elif cmd == "confirm":
        pid, _, yes = arg.rpartition(":")
        if yes == "1" and not key_ok:
            def checked(ok: bool) -> None:
                if ok:
                    session.decide(pid, True)
                elif session.pending_ev and session.pending and session.pending["id"] == pid:
                    session.emit(session.pending_ev)   # (the card stays: its button still works)
                    if session.told != pid:   # (once: a page's script could ask again and again)
                        session.told = pid
                        b = session.pending_ev.get("button") or "Do it"
                        session.say(f"To make this change, click \u201c{b}\u201d (or Tab to it from the message box and press "
                                    "Enter), or type \u201cyes\u201d and press Enter.")
            _pressed_do_it(pid, checked)
            return (True, None)
        session.decide(pid, yes == "1")
    elif cmd == "shown":
        session.shown = True
    elif cmd == "closed":   # closed:user (✕, Escape, a click elsewhere), closed:bar (the ⌘K bar took over), closed:page
        from .theme import keep_chat

        if arg == "user" or not keep_chat():
            session.shown = arg == "bar" and session.shown and keep_chat()
            session.closed_at = time.time()
    elif cmd == "history":
        session.opened()
        ai = brain.available()
        if not ai and not session.card and not session.later:
            session.card, session.card_at = "any", time.time()   # the chat greets you with the card
        v = setup_view()
        v["paste"] = key_ok
        return (True, {"log": session.log[-20:], "ai": ai, "busy": session.busy, "setup": v, "card": session.card, "later": session.later,
                       "pending": session.pending_ev if session.pending else None, "chips": _chips(web)})
    elif cmd == "brain":
        session.setup_cmd(arg, key_ok)
    elif cmd == "act":
        session.act(arg)
    elif cmd == "reset":
        session.reset()
    elif cmd == "later":   # "Not now" on the Connect AI card (later:0 brings it back)
        session.later = arg != "0"
        if session.later and session.card == "any":
            session.card = ""
    elif cmd == "undo":   # the Undo button on a change in the chat
        if key_ok:
            _undo(web, arg)
            return (True, None)

        def checked(ok: bool) -> None:
            if ok:
                return _undo(web, arg)
            _undo_said(web, arg, False)
            session.say(f"To undo it, click Undo (or Tab to it from the message box and press Enter), or use Edit \u2192 Undo "
                        f"({key_label('Ctrl+Z')}).")
        _pressed(0.0, checked, lambda p: p.get("undo") is True)
    elif cmd == "focus":
        if mw.state == "review":
            sidebar._set_review_shortcuts(arg != "1")
    elif cmd == "key":   # "More choices" / "Paste it in Profile" (optionally opening one service's row)
        from . import profile
        profile.show(section="brain", row=arg if arg in brain.PROVIDERS else None)
    return (True, None)


def open_bar() -> None:
    """Ctrl/⌘+K from anywhere: bring the main window forward and drop the bar in."""
    if not mw.col:
        return
    if mw.isMinimized():
        mw.showNormal()
    mw.activateWindow()
    mw.raise_()
    mw.web.setFocus()
    from . import celebrate

    # Anki's one-key shortcuts rest from the key itself: a letter typed right after Ctrl+K reached Anki ("a" opened
    # Add) before the page had opened the bar and given its box the keyboard. The page then says whether the bar is
    # open (Ctrl+K also closes it, and a page still loading has none); its close (lumen:spot:shown:0) lifts it too.
    celebrate.keys_pause("bar")
    mw.web.evalWithCallback("window.lumenAssist ? (lumenAssist.toggleBar('qt'), lumenAssist.barOpen()) : false",
                            lambda is_open: is_open or celebrate.keys_resume("bar"))


def _bind(widget) -> None:
    sc = QShortcut(QKeySequence("Ctrl+K"), widget)  # ⌘K on a Mac
    sc.setContext(Qt.ShortcutContext.WindowShortcut)
    sc.activated.connect(open_bar)
    widget._lumen_bar_shortcut = sc


def setup_view() -> dict:
    """What the chat's "Connect AI to Pip" card shows (from brainflow; cheap). Only states and results:
    no account names, since the main window's page can also hold a deck's own scripts."""
    v = brainflow.view()["providers"]
    out: dict = {}
    for k, p in (("plan", "chatgpt_plan"), ("groq", "groq")):
        r = v[p]
        out[k] = {"busy": r.get("busy"), "result": r.get("result"), "hasKey": r.get("hasKey"), "chosen": r.get("chosen"),
                  "state": {"state": r["state"].get("state"), "detail": r["state"].get("detail")}}
    out["paste"] = False   # emit() and the history reply turn this on for Pip's own window
    return out


# An API key in a message is caught before it goes anywhere (quotes, "Bearer " or NAME= around it don't hide it)
_KEYFIND = re.compile(r"(?<![A-Za-z0-9_-])(?:gsk_|sk-or-|sk-ant-|xai-|AIza|sk-)[A-Za-z0-9_-]{16,}")


def _unquote(text: str) -> str:
    t = text.strip().strip("\"'`").strip()
    return re.sub(r"^(?:export\s+)?[A-Za-z_]*KEY\s*[=:]\s*|^Bearer\s+", "", t).strip().strip("\"'`")


def _chat_page(context) -> bool:
    """Where Lumen's chat and search bar live: the home, study and review screens and Pip's own window."""
    from aqt.deckbrowser import DeckBrowser
    from aqt.overview import Overview
    from aqt.reviewer import Reviewer

    from .pipwin import PipWindow

    return isinstance(context, (DeckBrowser, Overview, Reviewer, PipWindow))


def _key_page(context) -> bool:
    """Pip's own window: the one chat page no card template or deck description can reach (the main
    window's page can hold them, even for a moment while Anki switches screens)."""
    from .pipwin import PipWindow

    return isinstance(context, PipWindow)


def _clock(t: float) -> str:
    """1:00 AM (today), or 1:00 AM tomorrow."""
    import datetime

    d = datetime.datetime.fromtimestamp(t)
    s = d.strftime("%I:%M %p").lstrip("0")
    return s if d.date() == datetime.date.today() else s + " tomorrow"


def setup() -> None:
    gui_hooks.webview_did_receive_js_message.append(on_js)
    brainflow.listen(session.on_setup)
    gui_hooks.main_window_did_init.append(lambda: _bind(mw))
    gui_hooks.main_window_did_init.append(_watch_input)
    # Other windows (Browse, Add, Stats, Profile) get Pip's own window: see pipwin.py
