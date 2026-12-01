"""Study statistics computed straight from the collection's review log.

Everything here is read-only: a few indexed SQL queries over revlog/cards.
The home screen runs its share on a background thread (home.py).
"""

from __future__ import annotations

import time
from typing import Any

from aqt import mw

DAY = 86400


def _cutoff() -> int:
    """Unix time (s) at which the current Anki day ends."""
    sched = mw.col.sched
    for attr in ("day_cutoff", "dayCutoff"):
        val = getattr(sched, attr, None)
        if isinstance(val, int):
            return val
    # Fallback: 4am local tomorrow.
    t = time.localtime()
    midnight = int(time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 4, 0, 0, 0, 0, -1)))
    return midnight + DAY if midnight < time.time() else midnight


def _deck_ids(did: int | None) -> list[int] | None:
    if did is None:
        return None
    try:
        return list(mw.col.decks.deck_and_child_ids(did))
    except Exception:
        return [did]


def _credited(alias: str = "r.") -> str:
    """Leaves out the review rows Cram's after-exam hand-off wrote (they'd count the cram twice)."""
    try:
        from . import cram

        return cram.credited_sql(cram.credited_ranges(mw.col), alias)
    except Exception:
        return ""


def _not_cram(alias: str = "r.") -> str:
    try:
        from . import cram

        return cram.not_cram_sql(alias)
    except Exception:
        return ""


def _did_clause(dids: list[int] | None, col: str = "did") -> str:
    if not dids:
        return ""
    return f" and {col} in ({','.join(str(int(d)) for d in dids)})"


def daily_reviews(days: int = 365, did: int | None = None) -> dict[int, list[int]]:
    """Map day-offset (0 = today, -1 = yesterday, ...) -> [count, seconds]."""
    cutoff = _cutoff()
    start_ms = (cutoff - (days + 1) * DAY) * 1000
    dids = _deck_ids(did)
    where = f"r.id > {start_ms} and r.type != 4" + _credited("r.")  # 4 = manual reschedule; cram answers count
    join = ""
    if dids:
        join = " join cards c on c.id = r.cid"
        where += _did_clause(dids, "c.did")
    # Shift by a large multiple of DAY so integer division floors correctly.
    rows = mw.col.db.all(
        f"select ((r.id/1000) - {cutoff - DAY} + {4000 * DAY}) / {DAY} - 4000,"
        f" count(), sum(r.time) from revlog r{join} where {where} group by 1"
    )
    return {int(d): [int(n), int((ms or 0) / 1000)] for d, n, ms in rows}


def streak(per_day: dict[int, list[int]]) -> tuple[int, int]:
    """(current streak, longest streak) in days. Today not yet studied
    doesn't break the current streak."""
    current = 0
    d = 0 if per_day.get(0) else -1
    while per_day.get(d):
        current += 1
        d -= 1
    longest = run = 0
    if per_day:
        for day in range(min(per_day), 1):
            if per_day.get(day):
                run += 1
                longest = max(longest, run)
            else:
                run = 0
    return current, max(longest, current)


RETENTION_SPANS = (1, 7, 30)   # the home tile's choices: today (this Anki day), 7 days, 30 days


def retention(days: int = 30, did: int | None = None) -> tuple[float | None, int]:
    """True retention of *review* cards (type=1) over the window."""
    cutoff = _cutoff()
    start_ms = (cutoff - days * DAY) * 1000
    dids = _deck_ids(did)
    join, extra = "", ""
    if dids:
        join = " join cards c on c.id = r.cid"
        extra = _did_clause(dids, "c.did")
    row = mw.col.db.first(
        f"select count(), sum(case when r.ease > 1 then 1 else 0 end) from revlog r{join}"
        f" where r.id > {start_ms} and r.type = 1{extra}{_credited('r.')}"
    )
    total, passed = (row or (0, 0))
    total = total or 0
    if not total:
        return None, 0
    return (passed or 0) / total, total


def card_states(did: int | None = None) -> dict[str, int]:
    dids = _deck_ids(did)
    row = mw.col.db.first(
        "select"
        " sum(case when type = 0 then 1 else 0 end),"
        " sum(case when type in (1,3) then 1 else 0 end),"
        " sum(case when type = 2 and ivl < 21 then 1 else 0 end),"
        " sum(case when type = 2 and ivl >= 21 then 1 else 0 end),"
        " sum(case when queue in (-1) then 1 else 0 end),"
        " sum(case when queue in (-2,-3) then 1 else 0 end)"
        f" from cards where 1=1{_did_clause(dids)}"
    ) or (0,) * 6
    new, learning, young, mature, suspended, buried = (int(x or 0) for x in row)
    return {
        "new": new,
        "learning": learning,
        "young": young,
        "mature": mature,
        "suspended": suspended,
        "buried": buried,
    }


def forecast(days: int = 14, did: int | None = None) -> list[int]:
    """Review-queue cards due on each of the next `days` days (index 0 = today,
    overdue folded into today). A card lent to a filtered deck counts on its home due
    date (odue), and new cards a preview deck holds in the review queue don't count."""
    today = mw.col.sched.today
    dids = _deck_ids(did)
    day = "(case when odid != 0 then odue else due end)"
    rows = mw.col.db.all(
        f"select max(0, {day} - {today}), count() from cards"
        f" where queue in (2,3) and type != 0 and not (odid != 0 and odue <= 0)"
        f" and {day} < {today + days}{_did_clause(dids, '(case when odid != 0 then odid else did end)')} group by 1"
    )
    out = [0] * days
    for d, n in rows:
        if 0 <= int(d) < days:
            out[int(d)] += int(n)
    return out


def hourly_breakdown(days: int = 90) -> list[list[float]]:
    """[reviews, retention] per hour of day over the window."""
    start_ms = (int(time.time()) - days * DAY) * 1000
    rows = mw.col.db.all(
        "select cast(strftime('%H', id/1000, 'unixepoch', 'localtime') as int), count(),"
        " sum(case when ease > 1 then 1 else 0 end) from revlog"
        f" where id > {start_ms} and type = 1{_credited('')} group by 1"
    )
    out = [[0, 0.0] for _ in range(24)]
    for h, n, ok in rows:
        out[int(h)] = [int(n), (ok or 0) / n if n else 0.0]
    return out


def avg_daily_reviews(days: int = 30, did: int | None = None) -> float:
    """Reviews a day over the last `days` days, without cram answers or the hand-off's rows (so a cram
    doesn't make a usual day look bigger than it is)."""
    try:
        cutoff = _cutoff()
        dids = _deck_ids(did)
        join = " join cards c on c.id = r.cid" if dids else ""
        n = mw.col.db.scalar(
            f"select count() from revlog r{join} where r.id > {(cutoff - days * DAY) * 1000} and r.type != 4"
            f"{_not_cram('r.')}{_credited('r.')}{_did_clause(dids, 'c.did')}") or 0
        return n / max(1, days)
    except Exception:
        return 0.0


def today_summary(per_day: dict[int, list[int]]) -> dict[str, Any]:
    n, secs = per_day.get(0, [0, 0])
    return {"reviews": n, "seconds": secs}


def _history(did: int | None = None) -> tuple[dict[int, list[int]], int, int]:
    """The last year by day, plus (current, longest) streak over ten years.
    One revlog scan: the year is the tail of the ten-year one."""
    all_days = daily_reviews(3650, did)
    per_day = {d: v for d, v in all_days.items() if d >= -365}
    cur, best = streak(all_days) if per_day else (0, 0)
    return per_day, cur, best


def home_payload(goal: int = 150) -> dict[str, Any]:
    """Just what the home screen shows (the same numbers as dashboard_payload),
    without the parts it doesn't use."""
    per_day, cur, best = _history()
    spans = {str(n): list(retention(n)) for n in RETENTION_SPANS}   # [share passed or None, reviews]
    ret30 = spans["30"][0]
    return {
        "goal": goal,
        "today": today_summary(per_day),
        "heatmap": {str(k): v for k, v in per_day.items()},
        "streak": cur,
        "best_streak": best,
        "retention30": ret30,
        "retention": spans,
        "daily_avg": round(avg_daily_reviews(30), 1),
        "forecast": forecast(14),
    }


def dashboard_payload(did: int | None = None, goal: int = 150) -> dict[str, Any]:
    per_day, cur, best = _history(did)
    ret30, n30 = retention(30, did)
    ret7, _ = retention(7, did)
    last30 = [per_day.get(-i, [0, 0])[0] for i in range(29, -1, -1)]
    studied_days = sum(1 for d in range(-364, 1) if per_day.get(d))
    total_secs = sum(v[1] for v in per_day.values())
    deck_name = None
    if did is not None:
        try:
            deck_name = mw.col.decks.name(did)
        except Exception:
            pass
    return {
        "deck": deck_name,
        "goal": goal,
        "today": today_summary(per_day),
        "heatmap": {str(k): v for k, v in per_day.items()},
        "streak": cur,
        "best_streak": best,
        "retention30": ret30,
        "retention7": ret7,
        "reviews30": n30,
        "last30": last30,
        "daily_avg": round(avg_daily_reviews(30, did), 1),
        "days_studied_pct": round(100 * studied_days / 365),
        "hours_year": round(total_secs / 3600, 1),
        "states": card_states(did),
        "forecast": forecast(14, did),
        "hours": hourly_breakdown(),
    }
