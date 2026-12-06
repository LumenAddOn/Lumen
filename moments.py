"""Study moments: small, well-timed bits of encouragement while you review.

• Daily goal reached, and review milestones (100 · 250 · 500 · 1,000 today):
  a frosted note drops in at the top for a moment, and your assistant celebrates.
• Runs of correct answers (10 · 25 · 50 · 100 in a row): your assistant calls it out.
• First review of the day: your assistant greets you with your streak.
• Every N cards (Profile → "Talks while you review"; 20 by default) your assistant says how it's
  going. It never talks on the cards in between; how much it moves follows its personality
  (lively · balanced · quiet, theme.persona()). A quiet assistant leaves the big moments to the notes.
• A short session summary when you stop reviewing (cards · minutes · % right ·
  best run). When you finish the deck it goes on your assistant's congratulations
  note instead (celebrate.py, web/finale.js).
Everything is counted in memory as you answer (no extra database work per card).
Your assistant's ordinary reactions to each answer live here too. Config: moments.
With Focus on (focus.py) none of this shows: answers are still counted, but nothing is said, noted or
saved up, so turning Focus off doesn't bring a burst of what it held back.
"""

from __future__ import annotations

import json
import time

from aqt import gui_hooks, mw

from . import focus, stats, theme
from .util import conf

MILESTONES = (100, 250, 500, 1000)
RUNS = (10, 25, 50, 100)
_s: dict = {"n": 0, "ok": 0, "run": 0, "best": 0, "start": 0.0, "last": 0.0, "today": None, "day": None, "goal_day": None,
           "since": 0}   # since: answers since your assistant last said something
_last: dict = {}   # the session that just ended, for the finish celebration to show


def _summary(n: int, ok: int, best: int, start: float, last: float) -> str:
    mins = max(1, round((last - start) / 60 + 0.25))
    return f"{n:,} card{'s' if n != 1 else ''} · {mins} min · {round(100 * ok / n)}% right" + (f" · best run {best}" if best >= 5 else "")


def take_session() -> str:
    """The session you just finished, as one line (once, and only right after it)."""
    s = _last.copy()
    _last.clear()
    if not s or time.time() - s["t"] > 120 or not s["n"]:
        return ""
    return _summary(s["n"], s["ok"], s["best"], s["start"], s["last"])


def enabled() -> bool:
    """Your assistant's moments (and the finish celebration): with Lumen's look, and with Anki's own look with Lumen's
    tools (your assistant is on Anki's screens too)."""
    from .util import look

    c = conf()
    return bool(c.get("moments", True)) and look(c) != "anki"


def _buddy_on() -> bool:
    return bool(conf().get("mascot_enabled", True))


def _today() -> int:
    try:
        return int(mw.col.db.scalar(
            f"select count() from revlog r where r.id > {(stats._cutoff() - stats.DAY) * 1000}{stats._credited('r.')}") or 0)
    except Exception:
        return 0


def _note(title: str, sub: str = "", icon: str = "spark") -> None:
    """The frosted note at the top of the page (with Anki's own look, Anki's own small note: its pages have no
    frosted notes)."""
    if focus.on():
        return
    from .util import look_on

    if not look_on():
        from aqt.utils import tooltip

        tooltip(title + (f": {sub}" if sub else ""), period=3500)
        return
    mw.web.eval(f"window.lumenMoment && lumenMoment({json.dumps({'title': title, 'sub': sub, 'icon': icon})});")


def _say(text: str, kind: str = "happy") -> None:
    if _buddy_on():
        theme.mascot(kind if theme.persona() == "lively" else "nod", line=text, talk=True)
        _s["since"] = 0


def talk_every() -> int:
    """Your assistant speaks at most once every this many answers (0: only for the big moments)."""
    try:
        return max(0, min(500, int(conf().get("buddy_talk_every", 20))))
    except (TypeError, ValueError):
        return 20


def _progress_line() -> str:
    """What your assistant says every N cards: how the session is going, in a few words."""
    n, ok, today = _s["n"], _s["ok"], _s["today"] or 0
    pct = round(100 * ok / n) if n else 0
    goal = int(conf().get("daily_goal", 150) or 0)
    left = goal - today
    if goal and 0 < left <= max(10, goal // 4):
        return f"{left} to go for today's goal"
    lines = [f"{n} cards · {pct}% right", f"{n} down. Nice pace", f"{pct}% right so far"]
    if n >= 10 and pct >= 90:
        lines.append(f"{pct}% right. Sharp!")
    if _s["run"] >= 5:
        lines.append(f"{_s['run']} right in a row")
    return lines[(n // max(1, talk_every())) % len(lines)]


def _reset() -> None:
    _s.update(n=0, ok=0, run=0, best=0, start=0.0, last=0.0, since=0)


# ------------------------------------------------------------------ answering
def on_answer(reviewer, card, ease: int) -> None:
    now = time.time()
    if _s["last"] and now - _s["last"] > 30 * 60:   # back after a long break: a new session
        _reset()
    if not _s["start"]:
        _s["start"] = now
    _s["last"] = now
    _s["n"] += 1
    _s["since"] += 1
    right = ease > 1
    _s["ok"] += right
    _s["run"] = _s["run"] + 1 if right else 0
    _s["best"] = max(_s["best"], _s["run"])

    day = stats._cutoff()
    if _s["day"] != day or _s["today"] is None:   # a new day (or first answer since Anki opened): count once
        _s["day"], _s["today"] = day, _today()
    else:
        _s["today"] += 1
    today = _s["today"]

    goal = int(conf().get("daily_goal", 150) or 0)
    if focus.on():   # Focus: quiet, and what it held back is dropped (a goal reached now isn't announced later)
        _s["since"] = 0
        if goal and today >= goal:
            _s["goal_day"] = day
        return
    buddy = _buddy_on()
    quiet = theme.persona() == "quiet"   # a quiet assistant leaves the big moments to the notes
    if enabled():
        if goal and today >= goal and _s["goal_day"] != day:   # once a day
            _s["goal_day"] = day
            _note("Daily goal reached", f"{today:,} reviews today", "goal")
            if buddy:
                theme.mascot("celebrate", talk=not quiet)
                _s["since"] = 0
            return
        if today in MILESTONES and today != goal:
            _note(f"{today:,} reviews today", "Keep that momentum going", "flame")
            if buddy:
                theme.mascot("celebrate", talk=not quiet)
                _s["since"] = 0
            return
        if right and _s["run"] in RUNS:
            if buddy and not quiet:
                _say(f"{_s['run']} in a row! 🔥")
            else:
                _note(f"{_s['run']} in a row", "Correct answers, back to back", "bolt")
            return
        if today == 1:   # first review of the day
            try:
                # a short window is exact unless the streak reaches its edge (then look further back)
                cur, _best = stats.streak(stats.daily_reviews(45))
                if cur >= 44:
                    cur, _best = stats.streak(stats.daily_reviews(3650))
            except Exception:
                cur = 0
            if cur >= 2:
                _say(f"Day {cur} 🔥", "happy") if buddy and not quiet else _note(f"Day {cur} of your streak", "", "flame")
                return
    if not buddy:
        return
    every = talk_every()
    if every and _s["since"] >= every:   # every N cards: a few words about how it's going
        theme.mascot("nod", line=_progress_line(), talk=True)
        _s["since"] = 0
        return
    if ease == 1:
        theme.mascot("sad", talk=False)
    elif ease >= 3:
        theme.mascot("happy", talk=False)


# ------------------------------------------------------------------ session summary
def _on_state(new: str, old: str) -> None:
    if old != "review" or new == "review":
        return
    n, ok, best, start, last = _s["n"], _s["ok"], _s["best"], _s["start"], _s["last"]
    _reset()
    _last.clear()
    if n:
        _last.update(n=n, ok=ok, best=best, start=start, last=last, t=time.time())
    if not enabled() or n < 10 or focus.on():
        return
    try:   # the deck is finished: your assistant's congratulations carries this summary
        if new == "overview" and mw.col.sched._is_finished():
            return
    except Exception:
        pass
    sub = _summary(n, ok, best, start, last)
    from aqt.qt import QTimer

    QTimer.singleShot(650, lambda: _note("Nice session", sub, "check"))   # once the new page is up


def setup() -> None:
    gui_hooks.reviewer_did_answer_card.append(on_answer)
    gui_hooks.state_did_change.append(_on_state)
