"""The Schedule window: Postpone, Catch up and Cram. This file is Postpone and Catch up (moving review due
dates so time away doesn't end in a wall of overdue cards) and the window itself; Cram lives in cram.py.

Postpone's two modes, two tabs of the Schedule window:
  • Postpone (before time away): every scheduled review in the scope moves N days later, overdue ones
    too (N days from where they are). Optionally each card's interval grows a little, so the next gap
    after the break still makes sense.
  • Catch up (when you're behind): the overdue reviews in the scope are spread over the next N days,
    most urgent first (days late compared with the card's interval), instead of all landing today.

Only review cards (queue 2) and learning cards between days (queue 3) move: never new cards, learning
cards due later today (their due is a time, not a day), suspended or buried ones. A card borrowed by a
filtered deck keeps its place there; its home schedule (odue) moves instead.

Ways in: the home screen's Schedule button and its overdue banner (Catch up), a study page's
Schedule…, Tools → Lumen → Schedule…, a deck's ⚙ menu, Browse's Cards → Postpone selected cards…,
⌘K ("Schedule", "Postpone reviews") and the assistant's take_a_break tool.

Everything is one Anki undo step named "Postpone", so Edit → Undo / Ctrl+Z puts it all back.
The scheduling itself is in plain functions (plan_going_away, plan_catch_up, forecast, describe) that
need no Anki, so they can be tested on their own.
"""

from __future__ import annotations

import json
import math

from aqt import gui_hooks, mw
from aqt.qt import QDialog, Qt, QVBoxLayout
from aqt.webview import AnkiWebView

UNDO_NAME = "Postpone"
MODES = ("away", "catch")            # the move planner's modes
TABS = ("away", "catch", "cram")     # the Schedule window's tabs
DAYS = {"away": (1, 60, 7), "catch": (2, 30, 7)}   # (least, most, default)
CHART_DAYS = 14
MAX_IVL = 36500
DEFAULT_FACTOR = 0.33

# A card, as the planner reads it: (id, queue, due, odue, odid, ivl), straight from the cards table.
_COLS = "id, queue, due, odue, odid, ivl"
QUEUE_REVIEW, QUEUE_DAY_LEARN = 2, 3


# ====================================================================== the plan (no Anki needed)
def clamp_days(mode: str, n) -> int:
    if mode == "catch":
        lo, hi, default = DAYS["catch"]
    elif mode == "away":
        lo, hi, default = DAYS["away"]
    else:   # (anything else reads as Postpone; Cram has its own clamp in cram.py)
        lo, hi, default = DAYS["away"]
    try:
        n = int(n)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, n))


def round_half_up(x: float) -> int:
    """2.5 → 3 (Python's round() would give 2): what people expect from "about a third"."""
    return int(math.floor(x + 0.5))


def day_of(card) -> int | None:
    """The day a card is due on its home schedule, or None if it isn't a card this moves."""
    _cid, queue, due, odue, odid, _ivl = card
    if queue not in (QUEUE_REVIEW, QUEUE_DAY_LEARN):
        return None   # new, learning later today (due is a timestamp), suspended, buried, preview…
    if odid:
        return odue if odue > 0 else None   # in a filtered deck: its home due date, if it has one
    return due


def _moved(card, new_day: int, ivl_add: int) -> tuple[int, int, int]:
    """(due, odue, ivl) after the move. Only cards with an interval stretch it (learning cards have none)."""
    _cid, _queue, due, odue, odid, ivl = card
    new_ivl = min(MAX_IVL, ivl + ivl_add) if ivl > 0 and ivl_add > 0 else ivl
    return (due, new_day, new_ivl) if odid else (new_day, odue, new_ivl)


def plan_going_away(cards, today: int, n: int, factor: float) -> dict:
    """Every card that moves, N days later than it is now. {cid: (due, odue, ivl)}."""
    n = clamp_days("away", n)
    add = round_half_up(n * max(0.0, factor))
    out = {}
    for c in cards:
        day = day_of(c)
        if day is not None:
            out[c[0]] = _moved(c, day + n, add)
    return out


def urgency(card, day: int, today: int) -> float:
    """How late a card is compared with its interval: 6 days late on a 3-day interval beats 6 on 200."""
    return (today - day) / max(1, card[5])


def plan_catch_up(cards, today: int, n: int, factor: float) -> dict:
    """Overdue cards, most urgent first, about ceil(backlog / N) a day over the next N days. Day 0's share
    stays as it is (due today, still overdue); the rest move to day 1 … N-1. {cid: (due, odue, ivl)}."""
    n = clamp_days("catch", n)
    late = [(c, d) for c in cards if (d := day_of(c)) is not None and d < today]
    if not late:
        return {}
    late.sort(key=lambda cd: (-urgency(cd[0], cd[1], today), cd[1], cd[0][0]))   # ties: the longer overdue first
    per = math.ceil(len(late) / n)
    factor = max(0.0, factor)
    out = {}
    for i, (c, day) in enumerate(late):
        k = i // per
        new = today + k
        if k == 0 or new < today:
            continue
        out[c[0]] = _moved(c, new, round_half_up((new - day) * factor))
    return out


def days_used(late: int, n: int) -> int:
    """How many days a backlog of `late` cards really fills at ceil(late / N) a day (fewer than N when it's small)."""
    if late <= 0:
        return 0
    per = math.ceil(late / clamp_days("catch", n))
    return math.ceil(late / per)


def backlog(cards, today: int) -> int:
    return sum(1 for c in cards if (d := day_of(c)) is not None and d < today)


def forecast(cards, today: int, days: int = CHART_DAYS, plan: dict | None = None) -> list[int]:
    """Reviews due on each of the next `days` days (anything overdue counts as today), before or after a plan."""
    counts = [0] * days
    for c in cards:
        day = day_of(c)
        if day is None:
            continue
        if plan and c[0] in plan:
            due, odue, _ivl = plan[c[0]]
            day = odue if c[4] else due
        i = max(0, day - today)
        if i < days:
            counts[i] += 1
    return counts


def _pl(n: int, word: str) -> str:
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def _moves(n: int) -> str:
    return f"{_pl(n, 'review')} {'moves' if n == 1 else 'move'}"


ALL_DECKS = "All decks"


def _where(label: str) -> str:
    """The scope inside a sentence: "in any deck", "in Spanish", "in 12 selected cards"."""
    return "in any deck" if label == ALL_DECKS else f"in {label}"


def _share(factor: float) -> str:
    for lo, hi, words in ((0.3, 0.36, "a third"), (0.45, 0.55, "half"), (0.22, 0.28, "a quarter")):
        if lo <= factor <= hi:
            return words
    return f"{round(factor * 100)}%"


def describe(mode: str, n: int, cards, today: int, factor: float, stretch: bool, scope_label: str) -> dict:
    """Everything the window shows for one choice: the plan's size, the chart and plain sentences."""
    n = clamp_days(mode, n)
    f = factor if stretch else 0.0
    plan = plan_catch_up(cards, today, n, f) if mode == "catch" else plan_going_away(cards, today, n, f)
    horizon = max(CHART_DAYS, n + 7)
    before, after = forecast(cards, today, horizon), forecast(cards, today, horizon, plan)
    moved = len(plan)
    late = backlog(cards, today)
    if mode == "catch":
        per = math.ceil(late / n) if late else 0
        used = days_used(late, n)
        if not late:
            line1, line2 = f"Nothing is overdue {_where(scope_label)}.", "You're all caught up."
        elif not moved:
            line1, line2 = f"{_pl(late, 'overdue review')}: few enough to do today.", "Nothing needs spreading out."
        else:
            fit = f"spread over {n} days" if used >= n else f"fit in {used} days"
            line1 = f"{_pl(late, 'overdue review')} {fit}: about {per:,} a day, most urgent first."
            line2 = f"Today: {after[0]:,} instead of {before[0]:,}. {_moves(moved)} to the days after."
        ivl = (f"Each moved card's next interval grows by about {_share(factor)} of how far it moves."
               if factor > 0 else "Turned off in the add-on's settings (break_ivl_factor is 0).")
    else:
        add = round_half_up(n * factor)
        if not moved:
            line1, line2 = f"No reviews to move {_where(scope_label)}.", "New cards and suspended cards stay as they are."
        else:
            # cards more than N days late are still overdue on the day you're back: they wait at index 0..n-1
            left = sum(after[:n])
            back = round(sum(after[n:n + 7]) / 7)
            now = round((sum(before[0:7]) - late) / 7)   # a usual day now, without today's backlog
            line1 = f"{_moves(moved)} {_pl(n, 'day')} later."
            if left:
                rest = f"then about {back:,} a day" if back else "and nothing else due that week"
                line2 = f"You'll come back to {_pl(left, 'overdue review')} waiting, {rest}."
            elif not back:
                line2 = "Nothing is due the week you're back."
            elif abs(back - now) <= max(3, now * 0.15):
                line2 = f"You'll come back to about {back:,} a day, like now."
            else:
                line2 = f"You'll come back to about {back:,} a day (about {now:,} now)."
        ivl = (f"Adds {_pl(add, 'day')} to each interval, so the next gap stays sensible." if add > 0 else
               "A move this short leaves intervals as they are." if factor > 0 else
               "Turned off in the add-on's settings (break_ivl_factor is 0).")
    return {"mode": mode, "days": n, "stretch": bool(stretch), "count": moved, "before": before[:CHART_DAYS],
            "after": after[:CHART_DAYS], "line1": line1, "line2": line2, "ivl": ivl, "plan": plan}


def done_message(mode: str, moved: int, late: int, used: int, n: int, undo: str) -> str:
    """The toast after a move: "Postponed 105 reviews 7 days · Undo with Ctrl+Z"."""
    if not moved:
        return "Nothing needed moving"
    if mode == "catch":
        return f"Spread {_pl(late, 'overdue review')} over {_pl(used, 'day')} · Undo with {undo}"
    return f"Postponed {_pl(moved, 'review')} {_pl(n, 'day')} · Undo with {undo}"


NUDGE_MIN = 40      # the home screen suggests Catch up from this many overdue reviews…
NUDGE_TIMES = 1.5   # …and only when that's well above a usual day


def is_backlog(overdue: int, daily_avg: float) -> bool:
    """Enough overdue reviews to be worth spreading out: at least 40, and 1.5 times a usual day."""
    try:
        avg = max(0.0, float(daily_avg or 0))
    except (TypeError, ValueError):
        avg = 0.0
    return int(overdue or 0) >= max(NUDGE_MIN, NUDGE_TIMES * avg)


# ====================================================================== Anki
def factor() -> float:
    """break_ivl_factor from the config: how much of a move goes onto the interval (0 to 1)."""
    from .util import conf_get

    try:
        f = float(conf_get("break_ivl_factor", DEFAULT_FACTOR))
    except (TypeError, ValueError):
        return DEFAULT_FACTOR
    return f if 0.0 <= f <= 1.0 else DEFAULT_FACTOR


def _scope_where(col, scope: dict) -> str:
    """The SQL condition for the cards in an "all" or "deck" scope that could move (queue 2 or 3)."""
    where = "queue in (2, 3)"
    if scope.get("kind") == "deck":
        did = int(scope["did"])
        if col.decks.is_filtered(did):   # a filtered deck: the cards it holds (their home schedule moves)
            where += f" and did = {did}"
        else:   # a deck and its subdecks, by home deck (cards lent to a filtered deck still count)
            ids = ",".join(str(int(x)) for x in col.decks.deck_and_child_ids(did))
            where += f" and (odid in ({ids}) or (odid = 0 and did in ({ids})))"
    return where


def overdue(col, scope: dict | None = None) -> int:
    """How many reviews in a scope (all decks by default) were due before today: one quick count."""
    scope = scope or {"kind": "all"}
    today = int(col.sched.today)
    late = f"((odid = 0 and due < {today}) or (odid != 0 and odue > 0 and odue < {today}))"
    try:
        return int(col.db.scalar(f"select count() from cards where {_scope_where(col, scope)} and {late}") or 0)
    except Exception:  # noqa: BLE001
        return 0


def recent_avg_sql(since_ms: int, ranges: list | None = None) -> str:
    """The count behind recent_daily_avg: every answer since then except manual reschedules, cram answers
    and the rows Cram's after-exam hand-off wrote (so a cram doesn't make Catch up think a usual day is bigger)."""
    from . import cram

    return (f"select count() from revlog where id > {int(since_ms)} and type != 4"
            f"{cram.not_cram_sql()}{cram.credited_sql(ranges or [])}")


def recent_daily_avg(col) -> float:
    """Reviews a day over the last 30 days (as the home screen's "a day lately"): one quick count."""
    try:
        from . import cram

        since = (int(col.sched.day_cutoff) - 30 * 86400) * 1000
        return (col.db.scalar(recent_avg_sql(since, cram.credited_ranges(col))) or 0) / 30
    except Exception:  # noqa: BLE001
        return 0.0


CATCH_MIN_DECK = 10   # one deck opens in Catch up from this many overdue reviews (fewer: Postpone, as labelled)


def _scope_key(scope: dict) -> str | None:
    """How postpone_caught_up names a scope: "all", a deck's id, or None (selected cards aren't kept)."""
    kind = scope.get("kind")
    if kind == "all":
        return "all"
    if kind == "deck":
        try:
            return str(int(scope["did"]))
        except (KeyError, TypeError, ValueError):
            return None
    return None


def caught_up(scope: dict, today, col=None) -> bool:
    """Whether a move already covered this scope today, directly or through a parent deck (Catch up leaves
    today's share overdue on purpose, so that share shouldn't send you straight back to Catch up)."""
    from .util import conf_get

    c = conf_get("postpone_caught_up")
    if not isinstance(c, dict) or str(c.get("day")) != str(today):
        return False
    keys = c.get("scopes") or []
    if "all" in keys or (_scope_key(scope) or "-") in keys:
        return True
    if col is not None and scope.get("kind") == "deck":
        try:
            return any(str(int(p["id"])) in keys for p in col.decks.parents(int(scope["did"])))
        except Exception:  # noqa: BLE001
            return False
    return False


def _remember_move(scope: dict, today) -> None:
    """After a move for all decks or a deck: the overdue banner rests for the rest of Anki's day, and
    the Postpone buttons open in Postpone (not Catch up again) for what was just moved."""
    from .util import conf_get, set_conf

    key = _scope_key(scope)
    if key is None:
        return
    c = conf_get("postpone_caught_up")
    keys = list(c.get("scopes") or []) if isinstance(c, dict) and str(c.get("day")) == str(today) else []
    if key not in keys:
        keys.append(key)
    set_conf(postpone_caught_up={"day": str(today), "scopes": keys}, postpone_nudge_dismissed=str(today))


def mode_for(col, scope: dict) -> str:
    """Which mode an entry point opens in: Catch up when there's something to catch up on (for all decks,
    a real backlog as the home screen's banner means it; for one deck, at least a few overdue reviews),
    unless a move already covered it today."""
    if caught_up(scope, int(col.sched.today), col):
        return "away"
    if scope.get("kind") == "deck":
        return "catch" if overdue(col, scope) >= CATCH_MIN_DECK else "away"
    return "catch" if is_backlog(overdue(col), recent_daily_avg(col)) else "away"


def _rows(col, scope: dict) -> list[tuple]:
    """The cards in a scope that could move (queue 2 or 3), as planner rows."""
    kind = scope.get("kind")
    where = _scope_where(col, scope)
    if kind == "cards":
        cids = [int(c) for c in scope.get("cids") or []]
        if not cids:
            return []
        out = []
        for i in range(0, len(cids), 5000):
            chunk = ",".join(str(c) for c in cids[i:i + 5000])
            out += [tuple(r) for r in col.db.all(f"select {_COLS} from cards where {where} and id in ({chunk})")]
        return out
    return [tuple(r) for r in col.db.all(f"select {_COLS} from cards where {where}")]


def scope_label(scope: dict) -> str:
    kind = scope.get("kind")
    if kind == "deck":
        name = mw.col.decks.name_if_exists(int(scope["did"])) or "this deck"
        return name.replace("::", " › ")
    if kind == "cards":
        return _pl(len(scope.get("cids") or []), "selected card")
    return ALL_DECKS


def _undo_keys() -> str:
    import sys

    return "⌘Z" if sys.platform == "darwin" else "Ctrl+Z"


def _refresh_screens() -> None:
    """What's on screen shows the new due dates: the home deck list, a study page, an open Browse window."""
    try:
        if mw.state == "deckBrowser":
            mw.deckBrowser.refresh()   # (Lumen's home updates in place)
        elif mw.state == "overview":
            mw.overview.refresh()
    except Exception:  # noqa: BLE001
        pass
    try:
        import aqt

        b = aqt.dialogs._dialogs["Browser"][1]
        if b is not None:
            b.table.redraw_cells()
    except Exception:  # noqa: BLE001
        pass


def apply(scope: dict, mode: str, n: int, stretch: bool, parent=None, done=None) -> None:
    """Make the move: one undo step, on Anki's background thread with its progress window. The plan is
    worked out again from the cards as they are now (you may have studied since the preview)."""
    from anki.collection import OpChanges
    from aqt.operations import CollectionOp
    from aqt.utils import tooltip

    mode = mode if mode in MODES else "away"
    n = clamp_days(mode, n)
    f = factor() if stretch else 0.0
    moved = {"n": 0, "late": 0, "used": 0, "today": None}
    try:
        from . import cram

        held = bool(cram.cram_deck_ids(mw.col)) and bool(
            mw.col.db.scalar("select 1 from cards where did in (%s) limit 1" % ",".join(str(i) for i in cram.cram_deck_ids(mw.col))))
    except Exception:  # noqa: BLE001
        held = False
    if held:   # a cram session's cards are on loan: Postpone must not see them
        from aqt.utils import showWarning

        showWarning("Finish or leave your cram first. Its cards are in use right now.", parent=parent or mw)
        if done:
            done(False)
        return

    def op(col):
        rows = _rows(col, scope)
        today = col.sched.today
        moved["today"] = int(today)
        plan = plan_catch_up(rows, today, n, f) if mode == "catch" else plan_going_away(rows, today, n, f)
        if not plan:
            return OpChanges()
        entry = col.add_custom_undo_entry(UNDO_NAME)
        ids = list(plan)
        for i in range(0, len(ids), 1000):
            cards = []
            for cid in ids[i:i + 1000]:
                card = col.get_card(cid)
                card.due, card.odue, card.ivl = plan[cid]
                cards.append(card)
            col.update_cards(cards)
        moved["n"], moved["late"] = len(plan), backlog(rows, today)
        moved["used"] = days_used(moved["late"], n)
        return col.merge_undo_entries(entry)

    def ok(_changes) -> None:
        msg = done_message(mode, moved["n"], moved["late"], moved["used"], n, _undo_keys())
        if moved["n"] and moved["today"] is not None:
            try:
                _remember_move(scope, moved["today"])   # (before the refresh, so the banner stays away)
            except Exception:  # noqa: BLE001
                pass
        _refresh_screens()
        host = parent.parentWidget() if isinstance(parent, BreakWindow) else parent
        tooltip(msg, period=4500, parent=host or mw)
        if done:
            done(True)

    def failed(e: Exception) -> None:
        from aqt.utils import showWarning

        showWarning(f"Postpone didn't work: {e}", parent=parent or mw)
        if done:
            done(False)

    CollectionOp(parent=parent or mw, op=op).success(ok).failure(failed).run_in_background()


# ====================================================================== the window
_win: "BreakWindow | None" = None


class BreakWindow(QDialog):
    """The Schedule window: Postpone · Catch up · Cram. Postpone and Catch up have the days, a two-week
    preview and one button; the Cram pane (web/cram.js) talks to cram.py through the cram:* verbs."""

    def __init__(self, parent, scope: dict, mode: str = "away", days=None, cram: dict | None = None) -> None:
        super().__init__(parent)
        from .theme import head_snippet, paint_view
        from .util import WEB

        self.scope = scope
        self.cram = dict(cram or {})
        if scope.get("kind") == "cards":
            self.cram["cards"] = True
        elif scope.get("kind") == "deck" and not self.cram.get("did"):
            self.cram["did"] = scope.get("did")
        self.mode = mode if mode in TABS and not (mode == "cram" and self.cram.get("cards")) else "away"
        self.pmode = self.mode if self.mode in MODES else "away"   # the Postpone tab's mode
        self.days = {m: DAYS[m][2] for m in MODES}
        if days is not None and self.mode in MODES:
            self.days[self.mode] = clamp_days(self.mode, days)
        self._cram_seq = 0
        self.stretch = True
        self.rows: list | None = None
        self.today = 0
        self.busy = False
        self._loading = self._again = self._closed = False
        self.setWindowTitle("Schedule")
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setWindowFlag(Qt.WindowType.WindowFullscreenButtonHint, False)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.web = AnkiWebView(parent=self, title="lumen schedule")
        paint_view(self.web)   # no flash of Anki's default colour while it loads
        # only this window's own page reaches on_bridge (Anki routes each web view's messages to its own handler)
        self.web.set_bridge_command(self.on_bridge, self)
        lay.addWidget(self.web)
        self.resize(540, 640)
        self.web.stdHtml(
            "",
            css=[f"{WEB}/lumen.css", f"{WEB}/profile.css", f"{WEB}/takebreak.css", f"{WEB}/cram.css"],
            js=[f"{WEB}/lumen.js", f"{WEB}/takebreak.js", f"{WEB}/cram.js"],
            head=head_snippet("lumen-page lumen-panel lumen-break"),
            context=self,
        )
        self._load()
        # the window doesn't block Anki: when cards change elsewhere (study, undo, edits, sync), count again
        gui_hooks.operation_did_execute.append(self._on_ops)
        gui_hooks.sync_did_finish.append(self._load)

    # ------------------------------------------------ data
    def _load(self) -> None:
        from aqt.operations import QueryOp

        if self._closed:
            return
        if self._loading:   # one read at a time; changes meanwhile mean one more read after it
            self._again = True
            return
        self._loading, self._again = True, False
        scope = self.scope

        def got(out) -> None:
            self._loading = False
            if self._closed:
                return
            self.rows, self.today = out
            if self._again:
                self._load()
            else:
                self._push()

        def failed(e: Exception) -> None:
            self._loading = False
            self._js("lumenBreak.error", "Couldn't read your cards: " + str(e))

        QueryOp(parent=self, op=lambda col: (_rows(col, scope), col.sched.today), success=got).failure(
            failed).run_in_background()

    def _on_ops(self, changes, _handler) -> None:
        if not self.busy and (getattr(changes, "card", True) or getattr(changes, "study_queues", False)):
            self._load()

    def _stale(self) -> bool:
        """Anki's day rolled over since the cards were read: read them again before trusting the preview."""
        try:
            if self.rows is not None and mw.col and mw.col.sched.today != self.today:
                self._load()
                return True
        except Exception:  # noqa: BLE001
            pass
        return False

    def _js(self, fn: str, data) -> None:
        try:
            self.web.eval(f"window.lumenBreak && {fn}({json.dumps(data)});")
        except RuntimeError:   # the window is already gone
            pass

    def _state(self) -> dict:
        st = {"mode": self.mode, "days": self.days, "stretch": self.stretch, "scope": scope_label(self.scope),
              "limits": {m: DAYS[m][:2] for m in MODES}, "undo": _undo_keys(),
              "tabs": ["away", "catch"] if self.cram.get("cards") else list(TABS)}
        try:
            from . import cram

            st["cram"] = cram.window_state(mw.col, self.cram)
            st["tabs"] = st["cram"]["tabs"]
        except Exception as e:  # noqa: BLE001
            print("Lumen: couldn't set up the Cram tab:", repr(e))
            st["cram"] = None
            st["tabs"] = ["away", "catch"]
        return st

    def _jsc(self, fn: str, data) -> None:
        try:
            self.web.eval(f"window.lumenCram && {fn}({json.dumps(data)});")
        except RuntimeError:
            pass

    def _cram_query(self, op, fn: str) -> None:
        """One Cram read on Anki's background thread; only the newest answer reaches the page."""
        from aqt.operations import QueryOp

        self._cram_seq += 1
        seq = self._cram_seq

        def got(out) -> None:
            if not self._closed and seq == self._cram_seq:
                self._jsc(fn, out)

        def failed(e: Exception) -> None:
            if not self._closed:
                self._jsc("lumenCram.error", "Couldn't read your cards: " + str(e))

        QueryOp(parent=self, op=op, success=got).failure(failed).run_in_background()

    def _on_cram(self, arg: str) -> None:
        from . import cram

        verb, _, rest = arg.partition(":")
        if verb == "tree":
            from aqt.operations import QueryOp

            QueryOp(parent=self, op=cram.window_tree, success=lambda t: self._closed or self._jsc("lumenCram.tree", t)).failure(
                lambda e: self._jsc("lumenCram.error", "Couldn't read your decks: " + str(e))).run_in_background()
        elif verb == "preview":
            spec = self._cram_spec(rest)
            if spec is not None:
                self._cram_query(lambda col: cram.window_preview(col, spec), "lumenCram.preview")
        elif verb == "save" and not self.busy:
            spec = self._cram_spec(rest)
            if spec is None:
                return
            self.busy = True
            self._jsc("lumenCram.busy", True)

            def done(ok: bool) -> None:
                self.busy = False
                if ok:
                    self.accept()
                else:
                    self._jsc("lumenCram.busy", False)

            cram.save(spec, bool(spec.get("start")) and not spec.get("edit"), parent=self, done=done)
        elif verb == "end" and not self.busy:
            host = self.parentWidget() or mw
            self.accept()
            cram.end_cram(parent=host)

    def _cram_spec(self, raw: str) -> dict | None:
        """A Cram choice from the page, checked: ints for decks, a known amount, days in range."""
        from . import cram

        try:
            v = json.loads(raw)
        except ValueError:
            return None
        if not isinstance(v, dict):
            return None
        sc = v.get("scope") if isinstance(v.get("scope"), dict) else {}
        edit = v.get("edit") is True
        return {"scope": {"folders": cram._ints(sc.get("folders")), "decks": cram._ints(sc.get("decks"))},
                "exam_days": cram.clamp_exam_days(v.get("exam_days")),
                "amount": v.get("amount") if v.get("amount") in cram.AMOUNTS else cram.DEFAULT_AMOUNT,
                "count_fsrs": v.get("count_fsrs") is True, "overdue": v.get("overdue") is True,
                "start": v.get("start") is True, "edit": edit}

    def _push(self) -> None:
        if self.rows is None:
            return
        d = describe(self.pmode, self.days[self.pmode], self.rows, self.today, factor(), self.stretch, scope_label(self.scope))
        d.pop("plan", None)
        self._js("lumenBreak.preview", d)

    # ------------------------------------------------ the page's messages (validated: they're only ever trusted this far)
    def _choice(self, raw: str) -> bool:
        try:
            v = json.loads(raw)
        except ValueError:
            return False
        if not isinstance(v, dict) or v.get("mode") not in TABS:
            return False
        if v["mode"] == "cram":   # (the Cram pane has its own verbs; this only remembers the tab)
            self.mode = "cram"
            return True
        self.mode = self.pmode = v["mode"]
        self.days[self.mode] = clamp_days(self.mode, v.get("days"))
        self.stretch = bool(v.get("stretch", True))
        return True

    def on_bridge(self, cmd: str):
        if not isinstance(cmd, str) or not cmd.startswith("lumen:break:"):
            return None
        verb, _, arg = cmd[len("lumen:break:"):].partition(":")
        if verb == "ready":
            self._js("lumenBreak.init", self._state())
            self._push()
        elif verb == "cram":
            self._on_cram(arg)
        elif verb == "set" and self._choice(arg):
            if self.mode != "cram" and not self._stale():   # (a fresh read pushes the preview itself)
                self._push()
        elif verb == "apply" and not self.busy and self.rows is not None and not self._loading and self._choice(arg) \
                and self.mode in MODES:
            if self._stale():   # a new day: show the new preview first instead of applying an old one
                return None
            if self.scope.get("kind") == "deck" and not mw.col.decks.name_if_exists(int(self.scope["did"])):
                self._js("lumenBreak.error", "That deck is gone.")
                return None
            self.busy = True
            self._js("lumenBreak.busy", True)

            def done(ok: bool) -> None:
                self.busy = False
                if ok:
                    self.accept()
                else:
                    self._js("lumenBreak.busy", False)

            apply(self.scope, self.mode, self.days[self.mode], self.stretch, parent=self, done=done)
        elif verb == "cancel":
            self.reject()
        elif verb == "fit":   # the page's height: grow the window to show it all (never past the screen)
            try:
                need = max(400, min(1400, int(json.loads(arg))))
            except (TypeError, ValueError):
                return None
            scr = self.screen().availableGeometry() if self.screen() is not None else None
            cap = (scr.height() - 60) if scr is not None else 900
            h = min(cap, need + 2)
            if h > self.height():
                self.resize(self.width(), h)
                if scr is not None and self.frameGeometry().bottom() > scr.bottom():
                    self.move(self.x(), max(scr.top(), scr.bottom() - self.frameGeometry().height()))
        return None

    def done(self, r: int) -> None:   # (accept and reject both end here)
        global _win
        if _win is self:
            _win = None
        self._closed = True
        for hook, fn in ((gui_hooks.operation_did_execute, self._on_ops), (gui_hooks.sync_did_finish, self._load)):
            try:
                hook.remove(fn)
            except ValueError:
                pass
        super().done(r)
        try:   # a closed window goes for good, web view and all
            if hasattr(self.web, "cleanup"):
                self.web.cleanup()
        except Exception:  # noqa: BLE001
            pass
        self.deleteLater()


def open_window(scope: dict | None = None, mode: str = "away", days=None, parent=None, cram: dict | None = None) -> None:
    """Show the Schedule window for a scope: {"kind": "all"}, {"kind": "deck", "did": …} or
    {"kind": "cards", "cids": […]}, on a tab ("away", "catch" or "cram"). cram: the Cram tab's preset,
    {"edit": bool, "add_did": int | None}. It only ever opens, pre-filled: nothing moves until you press its button."""
    global _win
    from aqt.utils import tooltip

    if not mw.col:
        return
    scope = dict(scope or {"kind": "all"})
    if scope.get("kind") == "deck":
        try:
            did = int(scope.get("did"))
        except (TypeError, ValueError):
            return
        if not mw.col.decks.name_if_exists(did):
            return
        scope["did"] = did
    elif scope.get("kind") == "cards":
        cids = []
        for c in scope.get("cids") or []:
            try:
                cids.append(int(c))
            except (TypeError, ValueError):
                pass
        if not cids:
            tooltip("Select some cards first", parent=parent or mw)
            return
        scope["cids"] = cids
    else:
        scope = {"kind": "all"}
    old, _win = _win, None
    try:
        if old is not None:   # one at a time: a new request replaces the open window
            old.close()
            old.deleteLater()
    except RuntimeError:
        pass
    _win = BreakWindow(parent or mw, scope, mode, days, cram)
    _win.show()
    _win.raise_()
    _win.activateWindow()
    _win.web.setFocus()


def open_auto(scope: dict | None = None, parent=None) -> None:
    """Open the window in the mode that fits right now (see mode_for): the home button, the study page."""
    if not mw.col:
        return
    scope = dict(scope or {"kind": "all"})
    try:
        mode = mode_for(mw.col, scope)
    except Exception:  # noqa: BLE001
        mode = "away"
    open_window(scope, mode, parent=parent)


def webviews() -> list:
    try:
        if _win is not None:
            _win.web.isHidden()   # (raises if Qt already deleted it)
            return [_win.web]
    except RuntimeError:
        pass
    return []


# ------------------------------------------------ Pip
def open_from_pip(a: dict) -> dict:
    """Pip's take_a_break tool: opens the window pre-filled (it never moves anything by itself)."""
    from .assistant import _deck_by_name
    from .context import SELECTED, _open, _selected_cids

    mode = "catch" if str(a.get("mode") or "").lower().replace(" ", "_") in ("catch_up", "catching_up", "catch", "spread", "spread_overdue") else "away"
    days = a.get("days")
    deck = str(a.get("deck") or "").strip().strip("\"'")
    parent = None
    if a.get("selected") is True or deck.lower() in (SELECTED, "selected", "the selected cards"):
        cids = _selected_cids()
        if not cids:
            return {"error": "No cards are selected in Browse."}
        scope = {"kind": "cards", "cids": cids}
        parent = _open("Browser")
    elif deck and deck.lower() not in ("all", "all decks", "everything", "collection", "whole collection"):
        did = _deck_by_name(deck)
        if not did:
            return {"error": f"There's no deck called {deck}"}
        scope = {"kind": "deck", "did": int(did)}
    else:
        scope = {"kind": "all"}
    n = clamp_days(mode, days if days is not None else DAYS[mode][2])
    open_window(scope, mode, n, parent=parent)
    what = f"Catch up: overdue reviews spread over {n} days" if mode == "catch" else f"Postpone: reviews move {n} days later"
    tab = "Catch up" if mode == "catch" else "Postpone"
    return {"result": f"Opened the Schedule window on {tab} ({what}, {scope_label(scope)}). Nothing changes until they "
                      "check the preview and press its button; say so in one short sentence."}


# ------------------------------------------------ entry points: the ⚙ deck menu, Browse
def _deck_menu(menu, did) -> None:
    a = menu.addAction("Schedule…")
    a.triggered.connect(lambda _=False, d=int(did): open_auto({"kind": "deck", "did": d}))
    try:
        from . import cram

        if not mw.col or mw.col.decks.is_filtered(int(did)) or not cram.supported(cram.anki_version()):
            return
        if cram.active(mw.col) is None:
            c = menu.addAction("Cram for an exam…")
            c.triggered.connect(lambda _=False, d=int(did): open_window({"kind": "all"}, "cram", cram={"did": d}))
        else:
            c = menu.addAction("Add to my cram…")
            c.triggered.connect(lambda _=False, d=int(did): cram.add_deck(d))
            e = menu.addAction("Edit cram…")
            e.triggered.connect(lambda _=False: open_window({"kind": "all"}, "cram", cram={"edit": True}))
    except Exception:  # noqa: BLE001
        pass


def _browser_menu(browser) -> None:
    from aqt.qt import QAction

    form = getattr(browser, "form", None)
    menu = getattr(form, "menu_Cards", None)
    if menu is None or getattr(browser, "_lumen_break_action", None):
        return
    act = QAction("Postpone selected cards…", browser)
    act.triggered.connect(lambda: open_window({"kind": "cards", "cids": list(browser.selected_cards())}, parent=browser))
    menu.addSeparator()
    menu.addAction(act)
    browser._lumen_break_action = act


def setup() -> None:
    gui_hooks.deck_browser_will_show_options_menu.append(_deck_menu)
    gui_hooks.browser_menus_did_init.append(_browser_menu)
