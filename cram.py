"""Cram: practice before an exam without touching your schedule, and, after the exam, let FSRS learn from it.

How it works (the details are in docs/GUIDE.md):
  * You pick folders and decks, the exam day and how much a day. Lumen keeps that plan in the collection
    config ("lumen_cram", small scalars only, so it syncs).
  * Each time you start, Lumen picks today's cards itself: review cards that aren't due yet (and, with
    "Include overdue cards" on, overdue ones, which stay overdue), the ones you're most likely to forget by
    exam day first, spread so each comes up about once, twice or 3 times. The Cram tab says why the other
    cards in the chosen decks sit out (why_not, the same pass the pool uses). They go
    into one temporary filtered deck with rescheduling OFF (Anki's preview mode), filled from an explicit
    cid: list, and the deck is removed as soon as you stop.
  * Answers in a session: Again, Hard and the first Good of the day bring a card back later in the session
    (about 1, 10 and 15 minutes). A second Good that day, or Easy, sends it home for today (good_finishes).
  * In preview mode Anki never changes ivl, due, ease, reps, lapses, last review time or FSRS memory state.
    Each answer is logged as type 3 with factor 0, which Anki's FSRS code (training, memory state, the last
    review lookup, retention) skips. So during the cram FSRS sees nothing.
  * The day after the exam, for FSRS users on Anki 25.07 or newer who left the switch on, Lumen hands the
    practice over: for each card you knew (your first try on the last day you crammed it, within a week),
    Anki's own Grade Now logs one review, inside one undo step named "Count cram practice". A card is only
    graded when Anki's own next state puts it strictly later than its current due date, so nothing ever
    comes back sooner. Again is never sent. No raw SQL writes, ever.

The plan, ranking, quotas and copy are plain functions (the first half of this file) that need no Anki, so
tests/test_cram.py can check them on their own. This file imports nothing from aqt at module level.
"""

from __future__ import annotations

import datetime
import hashlib
import heapq
import json
import math
import time

CONFIG_KEY = "lumen_cram"                 # collection config key (per profile, syncs)
DECK_NAME = "Lumen cram (temporary)"      # reserved top-level name of the session deck
DECK_MARK = "lumen_cram"                  # extra key in the deck's legacy dict; value = the cram id
UNDO_START = "Start cram session"
UNDO_END = "End cram session"
UNDO_END_CRAM = "End cram"
UNDO_COUNT = "Count cram practice"
MIN_VERSION = 231200                      # cram: Anki 23.12 or newer
COUNT_MIN_VERSION = 250700                # hand-off: Anki 25.07 or newer (grade_now)
AMOUNTS = {"light": 30, "steady": 60, "intense": 120}     # cards a day
CEILING = {"light": 1, "steady": 2, "intense": 3}         # most cram days per card in one cram
DEFAULT_AMOUNT = "steady"
EXAM_DAYS = (0, 60, 7)                    # least, most, default
WARMUP = 20                               # exam day batch, and "Cram 20 more"
BATCH_CAP = 200                           # most cards in one session deck
FRESH_DAYS = 7                            # hand-off: only cram days within this many days count
CHART_DAYS = 14
# Preview delays: again, hard, first good. Good is 15 minutes: longer than Hard, and with Anki's learning
# fuzz (up to +25%, at most 5 minutes) it is at most 18.7 minutes, under Anki's default 20 minute learn-ahead,
# so the card shows again at once when nothing else is left. A second Good that day finishes the card
# (good_finishes, _good_rule).
PREVIEW_SECS = (60, 600, 900)
CREDITED_CAP = 50
DAY = 86400

# A snapshot row, straight from the cards table (see _snapshot):
# (id, nid, did, odid, type, queue, due, ivl, s, decay, lrt)
ID, NID, DID, ODID, TYPE, QUEUE, DUE, IVL, S, DECAY, LRT = range(11)
R_RISK = 11   # candidates are snapshot rows with their risk appended

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


# ====================================================================== the plan (no Anki needed)
def supported(v: int) -> bool:
    """Cram needs Anki 23.12 or newer (older preview answers can shorten the next real FSRS interval)."""
    try:
        return int(v) >= MIN_VERSION
    except (TypeError, ValueError):
        return False


def count_supported(v: int, has_grade_now: bool) -> bool:
    """The after-exam hand-off needs Anki 25.07 or newer, with its Grade Now call."""
    try:
        return int(v) >= COUNT_MIN_VERSION and bool(has_grade_now)
    except (TypeError, ValueError):
        return False


def clamp_exam_days(n) -> int:
    lo, hi, default = EXAM_DAYS
    if isinstance(n, bool):
        return default
    try:
        n = int(n)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, n))


def round_half_up(x: float) -> int:
    """2.5 gives 3 (Python's round() would give 2), the same rule as takebreak.round_half_up."""
    return int(math.floor(x + 0.5))


def buffer_days(ivl: int) -> int:
    """How close to its next real review a card may get before Cram leaves it alone."""
    return max(3, round_half_up(0.1 * max(0, int(ivl or 0))))


def anki_day(id_ms: int, today: int, day_cutoff: int) -> int:
    """The Anki day a revlog id (ms) falls on: today maps to `today`, yesterday to `today - 1`."""
    return int(today) - (int(day_cutoff) - 1 - int(id_ms) // 1000) // DAY


def retrievability(t: float, s: float, decay: float | None) -> float:
    """FSRS's forgetting curve: the chance of recalling a card t days after its last review."""
    d = decay if isinstance(decay, (int, float)) and decay > 0 else 0.5
    if not s or s <= 0:
        return 0.0
    t = max(0.0, float(t))
    f = 0.9 ** (1 / -d) - 1
    return (1 + f * t / s) ** (-d)


def risk(row: tuple, today: int, exam_day: int, day_cutoff: int) -> float:
    """Predicted recall ON EXAM DAY (lower is shown first). FSRS data when the card has it, else an
    interval-based stand-in."""
    due, ivl, s, decay, lrt = row[DUE], row[IVL], row[S], row[DECAY], row[LRT]
    ahead = max(0, int(exam_day) - int(today))
    if isinstance(lrt, (int, float)) and lrt > 0:
        elapsed = max(0, (int(day_cutoff) - int(lrt)) // DAY)
    else:
        elapsed = max(0, int(today) - (int(due) - int(ivl or 0)))
    t = elapsed + ahead
    if isinstance(s, (int, float)) and s > 0:
        return retrievability(t, float(s), decay)
    return 0.9 ** (t / max(int(ivl or 0), 1))


# Why a card can't be crammed, in the order the breakdown checks them: each card is counted once, under the
# first reason that fits. The first six are about the card itself (card_reason), the rest about today
# (an answer today, the plan's ceiling) and its note (siblings).
REASONS = ("filtered", "new", "inactive", "due", "exam", "soon", "today", "enough", "sibling")


def card_reason(row: tuple, today: int, exam_day: int, overdue: bool = False) -> str | None:
    """Why this card can't be crammed, from the card alone, or None when it can. overdue: the cram's
    "Include overdue cards" switch, which lets cards due BEFORE today in (never today's, never ones due
    between tomorrow and exam day). They stay overdue: cramming is practice only."""
    if row[ODID] != 0:
        return "filtered"
    if row[TYPE] == 0:
        return "new"
    if row[TYPE] != 2 or row[QUEUE] != 2:
        return "inactive"   # suspended, buried, or being learned
    due, today = int(row[DUE]), int(today)
    if due <= today:
        return None if overdue and due < today else "due"
    if due <= int(exam_day):
        return "exam"
    if due - today <= buffer_days(row[IVL]):
        return "soon"
    return None


def eligible(row: tuple, today: int, exam_day: int, overdue: bool = False) -> bool:
    """Pool rules that need only the card (scope, exposure and siblings are checked by the caller):
    a review card at home, not due on or before exam day, and still outside its buffer. With the
    overdue switch on, cards due before today are in too."""
    return card_reason(row, today, exam_day, overdue) is None


def sibling_blocked(sibs: list[tuple], bury: dict, today: int, overdue: bool = False, dids=None) -> bool:
    """Leave a note out when cramming one card could bury a sibling that matters today.
    sibs: snapshot rows of the note's OTHER cards. bury: the crammed card's home preset bury settings.
    overdue (the switch) with dids (the cram's decks): an overdue sibling that can be crammed itself doesn't
    block its note (one card per note per batch keeps them apart)."""
    bury = bury or {}
    for r in sibs:
        q = r[QUEUE]
        if q in (2, 3) and int(r[DUE]) <= int(today):
            if (overdue and q == 2 and r[TYPE] == 2 and r[ODID] == 0 and int(r[DUE]) < int(today)
                    and (dids is None or r[DID] in dids)):
                continue
            return True   # due or overdue
        if q in (1, 4):
            return True   # learning right now
        if q == 0 and bury.get("buryNew"):
            return True
        if q == 3 and bury.get("buryInterdayLearning"):
            return True
    return False   # a not-due review sibling is harmless: unburied at rollover, due unchanged


def why_not(rows, by_nid: dict, dids, today: int, exam_day: int, overdue: bool = False, bury_for=None,
            exp: dict | None = None, ceiling: int | None = None) -> dict:
    """Sort every card in the chosen decks (by home deck) into the cards Cram can use and the reasons the
    rest can't be: one pass, the same rules as the pool (it IS the pool: _pool takes "ok" from here).
    bury_for(did) -> the home preset's bury settings. exp and ceiling: today's rules (an answer today, the
    plan's most cram days per card); leave them out for the whole-cram view of the preview.
    Returns {"ok": rows, "counts": {reason: n}, "total": n, "overdue": n (overdue cards inside "due")}."""
    counts = {k: 0 for k in REASONS}
    ok_rows: list[tuple] = []
    total = late = 0
    today, exam_day = int(today), int(exam_day)
    for r in rows:
        if (r[ODID] or r[DID]) not in dids:
            continue
        total += 1
        why = card_reason(r, today, exam_day, overdue)
        if why is None and exp is not None:
            e = exp.get(r[ID])
            if e and e.get("today"):
                why = "today"
            elif e and ceiling is not None and len(e.get("days") or ()) >= ceiling:
                why = "enough"
        if why is None and by_nid:
            sibs = [s for s in by_nid.get(r[NID], ()) if s[ID] != r[ID]]
            if sibs and sibling_blocked(sibs, bury_for(r[DID]) if bury_for else {}, today, overdue, dids):
                why = "sibling"
        if why is None:
            ok_rows.append(r)
            continue
        counts[why] += 1
        if why == "due" and int(r[DUE]) < today:
            late += 1
    return {"ok": ok_rows, "counts": counts, "total": total, "overdue": late}


_WHY = {
    "filtered": ("is in another filtered deck", "are in another filtered deck"),
    "new": ("is new", "are new"),
    "inactive": ("is suspended, buried or being learned", "are suspended, buried or being learned"),
    "due": ("is overdue or due today", "are overdue or due today"),
    "due_on": ("is due today", "are due today"),
    "exam": ("comes due before your exam", "come due before your exam"),
    "soon": ("comes due in the next few days", "come due in the next few days"),
    "today": ("was already practised today", "were already practised today"),
    "enough": ("has come up as often as your plan allows", "have come up as often as your plan allows"),
    "sibling": ("is skipped to protect a sibling card", "are skipped to protect sibling cards"),
}


def why_lines(counts: dict, overdue: bool = False) -> list[dict]:
    """The breakdown's lines: only reasons with cards, biggest first (ties keep the fixed order).
    Each line: {"key", "n", "text"} where text follows the number ("1,840 are overdue or due today")."""
    out = []
    for i, k in enumerate(REASONS):
        n = int((counts or {}).get(k) or 0)
        if n <= 0:
            continue
        one, many = _WHY["due_on" if k == "due" and overdue else k]
        out.append((-n, i, {"key": k, "n": n, "text": one if n == 1 else many}))
    return [x[2] for x in sorted(out)]


def why_hint(counts: dict, late: int, overdue: bool, pool: int) -> dict:
    """One plain hint for the biggest reason, when there's something to do about it. action "overdue":
    the hint offers to turn on "Include overdue cards"."""
    lines = why_lines(counts, overdue)
    if not lines:
        return {"text": "", "action": None}
    top = lines[0]["key"]
    late = int(late or 0)
    if not overdue and late > 0 and (top == "due" or pool <= 0):
        them = "it" if late == 1 else "them"
        lead = "1 card is overdue" if late == 1 else f"{late:,} of these are overdue"
        return {"text": f"{lead}. You can cram {them} too, as practice.", "action": "overdue"}
    text = {
        "sibling": "A card sits out while another card from its note is due or being learned. Doing your due reviews frees it up.",
        "new": "New cards aren't part of a cram. Once you've learned them, they can be.",
        "filtered": "Empty your other filtered decks to bring those cards home.",
        "exam": "They get their regular review before your exam, which is practice too.",
        "soon": "Cram leaves a card alone when its next review is close, so that review stays a fair test.",
        "due": "Today's reviews come first and count for real.",
    }.get(top, "")
    return {"text": text, "action": None}


def quota(amount: str, eligible_count: int, days_left: int) -> int:
    """Cards for one day: the daily amount before exam day, a warm-up on it, nothing after."""
    n = max(0, int(eligible_count or 0))
    if days_left < 0:
        return 0
    if days_left == 0:
        return min(WARMUP, n)
    return min(AMOUNTS.get(amount, AMOUNTS[DEFAULT_AMOUNT]), n)


def left_today(q: dict | None, bonus: dict | None, done_today: int, today: int) -> int:
    """What's left of today's share: the fixed quota, plus "Cram 20 more", less what's done."""
    n = int((q or {}).get("n") or 0) if (q or {}).get("day") == today else 0
    b = int((bonus or {}).get("n") or 0) if (bonus or {}).get("day") == today else 0
    return max(0, n + b - int(done_today or 0))


def stable_hash(cid: int, today: int) -> int:
    return int(hashlib.sha1(f"{cid}:{today}".encode()).hexdigest()[:8], 16)


def _rank(row: tuple, e: dict | None, today: int) -> tuple:
    days = len(e["days"]) if e and e.get("days") else 0
    last = e.get("last") if e else None
    r = row[R_RISK] if len(row) > R_RISK else 1.0
    return (days, -10 ** 9 if last is None else int(last), r, -int(row[IVL] or 0), stable_hash(row[ID], today))


def today_set(cands: list[tuple], exp: dict, today: int, limit: int) -> list[int]:
    """Today's batch: everyone once before anyone twice, never crammed first, then the riskiest, long
    intervals winning ties. One card per note, at most BATCH_CAP. cands: pool rows with risk appended."""
    lim = max(0, min(int(limit or 0), BATCH_CAP))
    out: list[int] = []
    if not lim:
        return out
    notes: set = set()
    for row in sorted(cands, key=lambda r: _rank(r, exp.get(r[ID]), today)):
        if len(out) >= lim:
            break
        e = exp.get(row[ID])
        if e and e.get("today"):
            continue
        if row[NID] in notes:
            continue
        notes.add(row[NID])
        out.append(int(row[ID]))
    return out


def _times_word(n: int) -> str:
    return {1: "once", 2: "twice"}.get(n, f"{n} times")


def project(cards: list[tuple], exp: dict, today: int, exam_day: int, amount: str, reviews: list[int],
            labels: list[str] | None = None, overdue: bool = False) -> dict:
    """Simulate each day from today to exam day with the pool and quota rules (one per note is ignored
    for speed). cards: the scope's rows with risk appended. reviews: the regular forecast per day.
    overdue: the switch is on, so cards due before today can be crammed every day until the exam (practice
    doesn't move them, so they stay overdue)."""
    today, exam_day = int(today), int(exam_day)
    days_left = exam_day - today
    ceiling = CEILING.get(amount, CEILING[DEFAULT_AMOUNT])
    sim: dict[int, list] = {}          # cid -> [cram days, last day]
    for cid, e in (exp or {}).items():
        if e and e.get("days"):
            sim[cid] = [len(e["days"]), e.get("last")]
    done0 = sum(1 for e in (exp or {}).values() if e and today in (e.get("days") or ()))
    in_scope = {int(r[ID]) for r in cards}
    ever = {cid for cid in sim if cid in in_scope}
    # the last day each card may still be crammed (due - buffer - 1), and a static rank (risk, -ivl, hash)
    heap = []
    last_ok: dict[int, int] = {}
    pool = set(ever)
    for r in cards:
        if r[ODID] != 0 or r[TYPE] != 2 or r[QUEUE] != 2:
            continue
        cid = int(r[ID])
        if overdue and int(r[DUE]) < today:
            last_ok[cid] = exam_day
        elif int(r[DUE]) <= exam_day:
            continue
        else:
            last_ok[cid] = int(r[DUE]) - buffer_days(r[IVL]) - 1
        if last_ok[cid] < today:
            continue
        pool.add(cid)
        n, last = sim.get(cid, [0, None])
        if n >= ceiling:
            continue
        static = (r[R_RISK] if len(r) > R_RISK else 1.0, -int(r[IVL] or 0), stable_hash(cid, today))
        heap.append((n, -10 ** 9 if last is None else int(last), static, cid))
    heapq.heapify(heap)
    per_day, counts = 0, []
    for k in range(0, max(-1, days_left) + 1):
        d = today + k
        live = sum(1 for item in heap if last_ok.get(item[3], -1) >= d)
        q = quota(amount, live + (done0 if k == 0 else 0), exam_day - d)
        if k == 0:
            per_day = q
        take = max(0, q - done0) if k == 0 else q
        picked, skipped = [], []
        while heap and len(picked) < take:
            item = heapq.heappop(heap)
            cid = item[3]
            if last_ok.get(cid, -1) < d:
                continue   # inside its buffer from now on: gone for good
            if k == 0 and (exp.get(cid) or {}).get("today"):
                skipped.append(item)
                continue
            picked.append(item)
        for item in skipped:
            heapq.heappush(heap, item)
        for n, _last, static, cid in picked:
            ever.add(cid)
            sim[cid] = [n + 1, d]
            if n + 1 < ceiling:
                heapq.heappush(heap, (n + 1, d, static, cid))
        counts.append(len(picked))
    covered = len(ever)
    tally = sorted(sim[c][0] for c in ever) if ever else []
    times = max(1, min(3, tally[len(tally) // 2])) if tally else 1
    horizon = max(1, min(max(0, days_left) + 1, CHART_DAYS))
    revs = [int(x) for x in (reviews or [])][:CHART_DAYS] + [0] * CHART_DAYS
    out_days = []
    for k in range(CHART_DAYS):
        out_days.append({"label": (labels[k] if labels and k < len(labels) else ""), "reviews": revs[k],
                         "cram": counts[k] if k < len(counts) else 0, "exam": k == days_left})
    return {"per_day": per_day, "covered": covered, "pool": len(pool), "times": times, "days": out_days,
            "reviews_per_day": round_half_up(sum(revs[:horizon]) / horizon), "days_left": days_left}


def _ints(xs) -> list[int]:
    out = []
    for x in xs or []:
        if isinstance(x, bool):
            continue
        try:
            v = int(x)
        except (TypeError, ValueError):
            continue
        if v not in out:
            out.append(v)
    return out


def _subtrees(parents: dict) -> tuple[dict, dict]:
    """children and full subtree (the deck and everything under it) for every deck in `parents`."""
    children: dict[int, list[int]] = {d: [] for d in parents}
    for d, p in parents.items():
        if p is not None and p in children:
            children[p].append(d)
    sub: dict[int, frozenset] = {}

    def walk(d: int) -> frozenset:
        if d not in sub:
            s = {d}
            stack = list(children[d])
            while stack:
                k = stack.pop()
                s.add(k)
                stack.extend(children[k])
            sub[d] = frozenset(s)
        return sub[d]

    for d in parents:
        walk(d)
    return children, sub


def expand_scope(scope: dict, parents: dict) -> set[int]:
    """Every deck whose own cards are in a scope: folders with everything under them, decks exactly."""
    _children, sub = _subtrees(parents)
    out: set[int] = set()
    for f in _ints((scope or {}).get("folders")):
        if f in sub:
            out |= sub[f]
    for d in _ints((scope or {}).get("decks")):
        if d in sub:
            out.add(d)
    return out


def normalize_scope(scope: dict, parents: dict[int, int | None]) -> dict:
    """The shortest way to say the same decks: a folder whose whole tree is in counts as one folder, a
    folder that's partly in keeps its own cards as an exact deck and its ticked children, and ids that
    no longer exist (or are filtered decks, which `parents` leaves out) are dropped."""
    parents = {int(k): (None if v is None else int(v)) for k, v in (parents or {}).items()}
    children, sub = _subtrees(parents)
    covered = expand_scope(scope, parents)
    marked = set(_ints((scope or {}).get("folders")))
    folders, decks = [], []

    def walk(d: int) -> None:
        if children[d]:
            if sub[d] <= covered:
                folders.append(d)
                return
            if d in covered:
                decks.append(d)   # "Cards directly in …"
            for k in children[d]:
                walk(k)
        elif d in covered:
            (folders if d in marked else decks).append(d)

    for d in parents:
        p = parents[d]
        if p is None or p not in parents:
            walk(d)
    return {"folders": sorted(folders), "decks": sorted(decks)}


def label(names: list[str]) -> str:
    """A cram's name from its decks: "Cardio", "Cardio and Renal", "Cardio and 2 more"."""
    leaves = [str(n).split("::")[-1].strip() for n in names or [] if str(n).strip()]
    if not leaves:
        return "Your"
    if len(leaves) == 1:
        return leaves[0]
    if len(leaves) == 2:
        return f"{leaves[0]} and {leaves[1]}"
    return f"{leaves[0]} and {len(leaves) - 1} more"


def _pl(n: int, word: str, many: str | None = None) -> str:
    return f"{n:,} {word if n == 1 else (many or word + 's')}"


def when_word(days_left: int, date: datetime.date | None) -> str:
    """How the exam day reads in a sentence: "today", "tomorrow", "Friday", or "Friday, Dec 4" past a week."""
    if days_left <= 0:
        return "today"
    if days_left == 1:
        return "tomorrow"
    if date is None:
        return f"in {days_left} days"
    wd = WEEKDAYS[date.weekday()]
    return wd if days_left <= 6 else f"{wd}, {MONTHS[date.month - 1]} {date.day}"


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def describe_cram(p: dict) -> dict:
    """Every preview string for the Cram pane (section 9.2 of the spec), from project() plus
    {"when": when_word(...), "scope_cards": N, "scope_decks": D, "nothing": bool}."""
    if p.get("nothing"):
        return {"line1": "", "line2": "", "line3": "", "summary": "Choose at least one deck or folder.",
                "chart": [], "empty": None, "can_start": False}
    when = p.get("when") or "your exam"
    left = int(p.get("days_left") or 0)
    x, c, pool = int(p.get("per_day") or 0), int(p.get("covered") or 0), int(p.get("pool") or 0)
    times = _times_word(int(p.get("times") or 1))
    before = "your exam" if left <= 0 else when
    summary = f"{_pl(int(p.get('scope_cards') or 0), 'card')} in {_pl(int(p.get('scope_decks') or 0), 'deck')}"
    out = {"line1": "", "line2": "", "line3": "", "summary": summary, "chart": p.get("days") or [],
           "empty": None, "can_start": pool > 0, "why": None}
    why = p.get("why")
    if isinstance(why, dict):
        lines = why_lines(why.get("counts") or {}, bool(why.get("overdue_on")))
        if lines:
            hint = why_hint(why.get("counts") or {}, why.get("overdue") or 0, bool(why.get("overdue_on")), pool)
            out["why"] = {"lines": lines, "hint": hint["text"], "action": hint["action"], "open": pool <= 0}
    if pool <= 0:
        if isinstance(why, dict) and not int(why.get("total") or 0):
            out["empty"] = "These decks don't have any cards yet."
        elif out["why"]:
            out["empty"] = "None of these cards can be crammed right now. Here's why:"
        else:
            out["empty"] = ("These decks have no cards to cram yet. Cards due before your exam get their "
                            "regular review instead.")
        return out
    if left <= 0:
        out["line1"] = f"A warm-up of {_pl(x, 'card')} today"
    elif left == 1:
        out["line1"] = f"{_pl(x, 'card')} today, then a warm-up tomorrow"
    else:
        out["line1"] = f"About {_pl(x, 'card')} a day until {when}"
    if pool == 1:
        first = f"1 card, about {times} before {before}."
    elif c < pool:
        first = f"The hardest {c:,} of {pool:,} cards, each about {times} before {before}."
    else:
        first = f"All {pool:,} cards, each about {times} before {before}."
    out["line2"] = first + " The cards you're most likely to forget are picked first."
    out["line3"] = f"Your regular reviews carry on as usual: about {int(p.get('reviews_per_day') or 0):,} a day."
    return out


def strip_copy(info: dict) -> dict:
    """The home strip's words and buttons for an active cram. info: label, when, days_left, done (a),
    quota (b), more (cards left to cram today), due (reviews due in scope), backlog (bool)."""
    lab, when = info.get("label") or "Your", info.get("when") or "soon"
    left, a, b = int(info.get("days_left") or 0), int(info.get("done") or 0), int(info.get("quota") or 0)
    more, due = int(info.get("more") or 0), int(info.get("due") or 0)
    if left <= 0:
        head = "Exam today"
    elif left == 1:
        head = "Exam tomorrow"
    else:
        head = f"Exam {when} · {left} days left"
    primary = secondary = tertiary = None
    line = None
    if b and a >= b:
        detail = f"{head} · Done for today"
        if more:
            primary = {"verb": "more", "text": "Cram 20 more"}
    elif not more:
        detail = f"{head} · Nothing left to cram today"
    else:
        if left <= 0:
            detail = f"{head} · Warm up with {_pl(b, 'card')}" if a == 0 else f"{head} · {a:,} of {b:,} today"
            primary = {"verb": "warmup", "text": "Warm up"}
        else:
            detail = f"{head} · {a:,} of {b:,} today"
            primary = {"verb": "start", "text": "Start cramming" if a == 0 else "Keep cramming"}
    if due > 0 and primary is not None:
        line = f"You have {_pl(due, 'review')} due in these decks."
        secondary = {"verb": "anyway", "text": "Cram anyway"}
        primary = {"verb": "review", "text": "Review first"}
    if info.get("backlog"):
        tertiary = {"verb": "catch", "text": "Catch up"}
    return {"title": f"{lab} cram", "detail": detail, "line": line, "primary": primary,
            "secondary": secondary, "tertiary": tertiary,
            "progress": round(min(1.0, a / b), 3) if b else 0.0}


def finished_copy(rec: dict, undo_available: bool) -> dict:
    """The finished strip for an ended cram (spec 9.3): {"title", "body", "note", "undo"}."""
    lab = rec.get("label") or "Your"
    title = f"{lab} cram is over"
    if rec.get("end_reason") == "gone":
        return {"title": title, "body": f"Your {lab} cram ended because its decks are gone.", "note": "", "undo": False}
    cnt = rec.get("count") or {}
    n, d = int(cnt.get("crammed") or 0), int(cnt.get("days") or 0)
    base = (f"You crammed {_pl(n, 'card')} over {_pl(d, 'day')}." if n else "You didn't get to cram this time.")
    state, reason = cnt.get("state"), cnt.get("reason")
    later, kept = int(cnt.get("later") or 0), int(cnt.get("kept") or 0)
    undo = bool(undo_available) and state == "counted" and later > 0
    if state == "counted" and later > 0:
        verb = "comes" if later == 1 else "come"
        body = (f"{base} FSRS now counts what you knew: {_pl(later, 'card')} {verb} back later than planned.")
        if kept:
            body += f" The other {kept:,} {'keeps its' if kept == 1 else 'keep their'} usual schedule."
    elif state == "counted":
        if reason == "late":
            body = f"{base} It's been a while since you practised, so your schedule carries on as before."
        else:
            body = f"{base} No card needed a change, so your schedule carries on as before."
    elif state == "undone":
        body = f"{base} You undid the FSRS update, so your schedule is just as it was."
    elif state == "pending":
        body = f"{base} After your exam, FSRS learns from what you knew."
    else:
        body = f"{base} Your regular schedule carries on as before."
        extra = {"fsrs_off": "FSRS is off now, so Lumen left it alone.",
                 "old_anki": "Letting FSRS learn from your practice needs Anki 25.07 or newer.",
                 "error": "Lumen couldn't update FSRS, so nothing changed."}.get(reason)
        if state == "skipped" and extra:
            body += " " + extra
    return {"title": title, "body": body, "note": "You can undo this until Anki syncs." if undo else "", "undo": undo}


def config_ok(cfg) -> bool:
    """The session deck is still practice only: rescheduling off, one search, and it's a cid: list."""
    try:
        terms = list(cfg.search_terms)
        return (not cfg.reschedule) and len(terms) == 1 and str(terms[0].search).startswith("cid:")
    except Exception:  # noqa: BLE001
        return False


def build_config(cfg, cids: list[int]) -> None:
    """Fill a filtered deck's config (Anki's proto, or anything shaped like it) for one batch."""
    ids = [int(c) for c in cids]
    del cfg.search_terms[1:]
    if not len(cfg.search_terms):
        try:
            cfg.search_terms.add()
        except AttributeError:   # (a plain list, in the tests)
            import types

            cfg.search_terms.append(types.SimpleNamespace(search="", limit=0, order=0))
    term = cfg.search_terms[0]
    term.search = "cid:" + ",".join(str(c) for c in ids)
    term.limit = len(ids)
    term.order = 1   # RANDOM: the same on every Anki version
    cfg.reschedule = False
    cfg.preview_again_secs, cfg.preview_hard_secs, cfg.preview_good_secs = PREVIEW_SECS


def good_finishes(rows, today_start_ms: int) -> bool:
    """Cram's two-Good rule: does pressing Good now finish this card for today? Yes when it already got a
    Good today in a cram row (type 3, factor 0). Again and Hard in between don't reset it; Easy always
    finishes on its own. rows: (id, ease, type, factor) revlog rows for the card."""
    for rid, ease, typ, factor in rows or ():
        if int(rid) >= int(today_start_ms) and ease == 3 and typ == 3 and factor == 0:
            return True
    return False


def exposure(rows, start_ms: int, today: int, day_cutoff: int) -> dict:
    """Per card: its cram days since start_ms, the last one, and whether it got any answer today.
    rows: (id, cid, ease, type, factor) revlog rows with ease > 0."""
    today_start = (int(day_cutoff) - DAY) * 1000
    exp: dict[int, dict] = {}
    for rid, cid, ease, typ, factor in rows:
        if not ease:
            continue
        e = None
        if rid >= today_start:
            e = exp.setdefault(cid, {"days": set(), "last": None, "today": False})
            e["today"] = True
        if rid >= start_ms and typ == 3 and factor == 0 and 1 <= ease <= 4:
            e = e or exp.setdefault(cid, {"days": set(), "last": None, "today": False})
            d = anki_day(rid, today, day_cutoff)
            e["days"].add(d)
            e["last"] = d if e["last"] is None else max(e["last"], d)
    return exp


def count_plan(cram_rows, other_cids, cards, start_ms, today, day_cutoff, fresh_days=FRESH_DAYS,
               until_day: int | None = None, overdue: bool = False) -> dict:
    """Which cards the hand-off grades, and how. cram_rows: (id, cid, ease) cram rows since start_ms, in
    scope. other_cids: cards with any other revlog row since start_ms. cards: cid -> (type, queue, due,
    odid, did, nid). Each crammed card: its first answer on the LAST day it was crammed decides; Again
    (or anything stale, due, away from home or already reviewed for real) keeps its schedule.
    until_day: the cram's exam day. Practice after it (a newer cram on the same decks, still before its
    own exam) is never handed over here.
    overdue: the cram had "Include overdue cards" on. A card that was already overdue on the last day you
    crammed it (and still hasn't had a real review) is credited like any other: Good or Hard moves it
    later, Again leaves it overdue for its regular review."""
    first: dict[int, dict[int, int]] = {}
    for rid, cid, ease in sorted(cram_rows or []):
        if rid < start_ms or not 1 <= int(ease) <= 4:
            continue
        d = anki_day(rid, today, day_cutoff)
        if until_day is not None and d > int(until_day):
            continue
        days = first.setdefault(int(cid), {})
        if d not in days:
            days[d] = int(ease)
    other_cids = set(other_cids or ())
    grade: list[tuple[int, str]] = []
    missed = stale = other = 0
    for cid in sorted(first):
        c = (cards or {}).get(cid)
        if c is None or not (c[0] == 2 and c[1] == 2 and c[3] == 0):
            other += 1
            continue
        dl = max(first[cid])
        if int(c[2]) <= int(today) and not (overdue and int(c[2]) < dl):
            other += 1
            continue
        if cid in other_cids:
            other += 1
            continue
        if dl < int(today) - int(fresh_days):
            stale += 1
            continue
        e = first[cid][dl]
        if e == 1:
            missed += 1
            continue
        grade.append((cid, "hard" if e == 2 else "good"))
    n = len(first)
    return {"grade": grade, "crammed": n, "kept": n - len(grade), "missed": missed, "stale": stale, "other": other}


_CRAM_KEYS = {"id": str, "status": str, "scope": dict, "label": str, "exam_day": int, "start_day": int,
              "start_ms": int, "ended_day": (int, type(None)), "end_reason": (str, type(None)), "amount": str,
              "count_fsrs": bool, "quota": (dict, type(None)), "bonus": (dict, type(None)),
              "count": (dict, type(None)), "seen_done": bool, "overdue": bool, "overdue_used": bool}
_COUNT_KEYS = ("state", "reason", "day", "lo", "hi", "crammed", "days", "later", "kept")


def _day_n(v) -> dict | None:
    if not isinstance(v, dict):
        return None
    try:
        return {"day": int(v["day"]), "n": max(0, int(v.get("n") or 0))}
    except (KeyError, TypeError, ValueError):
        return None


def _clean_cram(c: dict, parents: dict | None) -> dict | None:
    if not isinstance(c, dict):
        return None
    out: dict = {}
    for k, kind in _CRAM_KEYS.items():
        if k in c and isinstance(c[k], kind) and not (kind is int and isinstance(c[k], bool)):
            out[k] = c[k]
    if out.get("status") not in ("active", "ended") or "start_ms" not in out or "exam_day" not in out:
        return None
    out.setdefault("id", "c" + str(out["start_ms"]))
    sc = out.get("scope") or {}
    out["scope"] = (normalize_scope(sc, parents) if parents is not None
                    else {"folders": _ints(sc.get("folders")), "decks": _ints(sc.get("decks"))})
    out.setdefault("label", "")
    out.setdefault("start_day", out["exam_day"])
    out.setdefault("ended_day", None)
    out.setdefault("end_reason", None)
    if out.get("amount") not in AMOUNTS:
        out["amount"] = DEFAULT_AMOUNT
    out["count_fsrs"] = bool(c.get("count_fsrs") is True)   # missing on old records: never counted
    out["overdue"] = c.get("overdue") is True                 # "Include overdue cards": off unless chosen
    out["overdue_used"] = out["overdue"] or c.get("overdue_used") is True   # (sticky: the hand-off credits them)
    out["quota"], out["bonus"] = _day_n(out.get("quota")), _day_n(out.get("bonus"))
    cnt = out.get("count")
    out["count"] = {k: cnt.get(k) for k in _COUNT_KEYS} if isinstance(cnt, dict) else None
    out.setdefault("seen_done", False)
    return out


def normalize_state(state: dict, parents: dict | None = None) -> dict:
    """The stored record, made safe: known keys only, at most one active cram (the newest), the newest
    ended one (plus any still waiting to count), at most CREDITED_CAP credited ranges."""
    state = state if isinstance(state, dict) else {}
    crams = [c for c in (_clean_cram(x, parents) for x in state.get("crams") or []) if c]
    crams.sort(key=lambda c: c["start_ms"])
    act = [c for c in crams if c["status"] == "active"]
    ended = [c for c in crams if c["status"] == "ended"]
    keep = act[-1:]
    if ended:
        newest = max(ended, key=lambda c: (c.get("ended_day") or 0, c["start_ms"]))
        keep += [c for c in ended if c is newest or (c.get("count") or {}).get("state") == "pending"]
    keep.sort(key=lambda c: c["start_ms"])
    cred = []
    for r in state.get("credited") or []:
        try:
            lo, hi = int(r[0]), int(r[1])
        except (TypeError, ValueError, IndexError, KeyError):
            continue
        if lo <= hi and [lo, hi] not in cred:
            cred.append([lo, hi])
    last = state.get("last") if isinstance(state.get("last"), dict) else {}
    sc = last.get("scope") or {}
    out_last = {"scope": (normalize_scope(sc, parents) if parents is not None else
                          {"folders": _ints(sc.get("folders")), "decks": _ints(sc.get("decks"))}),
                "amount": last.get("amount") if last.get("amount") in AMOUNTS else DEFAULT_AMOUNT}
    if isinstance(last.get("count_fsrs"), bool):
        out_last["count_fsrs"] = last["count_fsrs"]
    return {"v": 1, "crams": keep, "credited": cred[-CREDITED_CAP:], "last": out_last}


def credited_sql(ranges: list[list[int]], alias: str = "") -> str:
    """SQL that keeps the hand-off's own review rows (time 0, inside a stored id range) out of Lumen's numbers."""
    parts = []
    for r in ranges or []:
        try:
            lo, hi = int(r[0]), int(r[1])
        except (TypeError, ValueError, IndexError):
            continue
        parts.append(f"({alias}id between {lo} and {hi})")
    if not parts:
        return ""
    return f" and not (({' or '.join(parts)}) and {alias}time = 0)"


def not_cram_sql(alias: str = "") -> str:
    """SQL that leaves cram answers out (Anki's own is_cramming test: type 3 with factor 0)."""
    return f" and not ({alias}type = 3 and {alias}factor = 0)"


# ====================================================================== Anki
_session = {"did": 0, "prev": 0, "cram": "", "day": -1}   # the live session on this machine
_cache = {"key": None, "rows": None, "exp": None}         # the daily card snapshot
_credit = {"key": None, "ranges": []}
_sync_ready = False
_tick_day = -1
_gen = 0
_busy = {"start": False, "end": False, "count": False, "tick": False}
_timer = None
_pushed_chip = False
_edited = False


def _mw():
    from aqt import mw

    return mw


def _col(col=None):
    return col if col is not None else _mw().col


def anki_version() -> int:
    try:
        from anki.utils import int_version

        return int(int_version())
    except Exception:  # noqa: BLE001
        try:
            from anki.utils import point_version

            v = int(point_version())
            return v if v > 1000 else 0
        except Exception:  # noqa: BLE001
            return 0


def _has_grade_now(col) -> bool:
    return hasattr(getattr(col, "_backend", None), "grade_now")


def _fsrs(col) -> bool:
    try:
        return bool(col.get_config("fsrs", False))
    except Exception:  # noqa: BLE001
        return False


def can_count(col=None) -> bool:
    """Whether the after-exam hand-off is available right now: FSRS on, Anki 25.07 or newer."""
    col = _col(col)
    return bool(col) and supported(anki_version()) and count_supported(anki_version(), _has_grade_now(col)) and _fsrs(col)


def _parents(col) -> tuple[dict, dict]:
    """(parents, names) of every normal deck: did -> parent did (None at the top), did -> full name."""
    names = {int(d.id): d.name for d in col.decks.all_names_and_ids(include_filtered=False)}
    by_name = {n: i for i, n in names.items()}
    parents = {}
    for i, n in names.items():
        parents[i] = by_name.get(n.rsplit("::", 1)[0]) if "::" in n else None
    return parents, names


def _scope_names(scope: dict, names: dict) -> list[str]:
    return [names[i] for i in list(scope.get("folders") or []) + list(scope.get("decks") or []) if i in names]


def get_state(col=None) -> dict:
    col = _col(col)
    try:
        raw = col.get_config(CONFIG_KEY, None) if col else None
    except Exception:  # noqa: BLE001
        raw = None
    return normalize_state(raw or {})


def set_state(state: dict, col=None, undoable: bool = False) -> None:
    col = _col(col)
    try:
        parents, names = _parents(col)
    except Exception:  # noqa: BLE001
        parents, names = None, {}
    st = normalize_state(state, parents)
    for c in st["crams"]:
        if parents is not None and _scope_names(c["scope"], names):
            c["label"] = label(_scope_names(c["scope"], names))
    col.set_config(CONFIG_KEY, st, undoable=undoable)
    _credit["key"] = None


def active(col=None) -> dict | None:
    for c in get_state(col)["crams"]:
        if c["status"] == "active":
            return c
    return None


def _deck(col, did):
    try:
        return col.decks.get(int(did), default=False)
    except TypeError:
        return col.decks.get(int(did))
    except Exception:  # noqa: BLE001
        return None


def is_cram_deck(did: int, col=None) -> bool:
    col = _col(col)
    if not col or not did:
        return False
    d = _deck(col, did)
    if not d or not d.get("dyn"):
        return False
    return bool(d.get(DECK_MARK)) or str(d.get("name", "")).startswith(DECK_NAME)


def cram_deck_ids(col=None) -> list[int]:
    col = _col(col)
    if not col:
        return []
    try:
        normal = {int(d.id) for d in col.decks.all_names_and_ids(include_filtered=False)}
        dyn = [int(d.id) for d in col.decks.all_names_and_ids(include_filtered=True) if int(d.id) not in normal]
    except Exception:  # noqa: BLE001
        return []
    return [d for d in dyn if is_cram_deck(d, col)]


def scope_dids(col, scope: dict) -> list[int]:
    parents, _names = _parents(col)
    return sorted(expand_scope(scope or {}, parents))


def credited_ranges(col=None) -> list[list[int]]:
    """The hand-off's id ranges on this collection (cached), so Lumen's own numbers can leave them out."""
    col = _col(col)
    if not col:
        return []
    key = getattr(col, "path", None)
    if _credit["key"] != key or _credit["key"] is None:
        try:
            _credit["ranges"] = get_state(col)["credited"]
            _credit["key"] = key
        except Exception:  # noqa: BLE001
            return []
    return _credit["ranges"]


def _today(col) -> tuple[int, int]:
    return int(col.sched.today), int(col.sched.day_cutoff)


def _snapshot(col, cram: dict | None, fresh: bool = False) -> dict:
    """Every card once (one SQL pass), the active cram's exposure and the notes index. Cached per
    (collection, day, ops generation)."""
    today, cutoff = _today(col)
    key = (getattr(col, "path", None), today, _gen, (cram or {}).get("start_ms"))
    if not fresh and _cache["key"] == key and _cache["rows"] is not None:
        return _cache["rows"]
    rows = [tuple(r) for r in col.db.all(
        "select id, nid, did, odid, type, queue, due, ivl,"
        " case when data like '{%' then json_extract(data, '$.s') end,"
        " case when data like '{%' then json_extract(data, '$.decay') end,"
        " case when data like '{%' then json_extract(data, '$.lrt') end"
        " from cards")]
    lent = {int(r[0]): (int(r[1]), int(r[2])) for r in col.db.all(
        "select id, odid, odue from cards where odid != 0")}
    mine = set(cram_deck_ids(col)) if lent else set()
    if mine:   # cards on loan to Lumen's own session deck count as at home (their home schedule, untouched)
        held = {int(c) for c in col.db.list("select id from cards where did in (%s)" % ",".join(str(d) for d in mine))}
        rows = [(r[ID], r[NID], lent[r[ID]][0], 0, r[TYPE], 2 if r[TYPE] == 2 else r[QUEUE], lent[r[ID]][1]) + tuple(r[IVL:])
                if r[ID] in held and r[ID] in lent else r for r in rows]
    by_nid: dict[int, list] = {}
    for r in rows:
        by_nid.setdefault(r[NID], []).append(r)
    exp: dict = {}
    if cram:
        since = min(int(cram["start_ms"]), (cutoff - DAY) * 1000)
        exp = exposure(col.db.all("select id, cid, ease, type, factor from revlog where id >= ? and ease > 0", since),
                       int(cram["start_ms"]), today, cutoff)
    else:
        exp = exposure(col.db.all("select id, cid, ease, type, factor from revlog where id >= ? and ease > 0",
                                  (cutoff - DAY) * 1000), 10 ** 15, today, cutoff)
    snap = {"rows": rows, "by_nid": by_nid, "exp": exp, "lent": lent, "today": today, "cutoff": cutoff, "bury": {}}
    _cache.update(key=key, rows=snap, exp=exp)
    return snap


def _bury(col, snap: dict, did: int) -> dict:
    b = snap["bury"].get(did)
    if b is None:
        try:
            c = col.decks.config_dict_for_deck_id(did)
            b = {"buryNew": bool(c.get("buryNew")), "buryReviews": bool(c.get("buryReviews")),
                 "buryInterdayLearning": bool(c.get("buryInterdayLearning"))}
        except Exception:  # noqa: BLE001
            b = {"buryNew": True, "buryReviews": True, "buryInterdayLearning": True}
        snap["bury"][did] = b
    return b


def _pool(col, snap: dict, cram: dict, dids: set) -> list[tuple]:
    """Today's pool: candidates (rows with risk appended) under every rule in spec 5.2. It is why_not's
    "ok" list, so the Cram tab's breakdown always matches what a session takes."""
    today, cutoff = snap["today"], snap["cutoff"]
    exam = int(cram["exam_day"])
    ceiling = CEILING.get(cram.get("amount"), CEILING[DEFAULT_AMOUNT])
    w = why_not(snap["rows"], snap["by_nid"], dids, today, exam, overdue=bool(cram.get("overdue")),
                bury_for=lambda did: _bury(col, snap, did), exp=snap["exp"], ceiling=ceiling)
    return [tuple(r) + (risk(r, today, exam, cutoff),) for r in w["ok"]]


def _done_today(snap: dict, dids: set) -> int:
    today = snap["today"]
    in_scope = {r[ID] for r in snap["rows"] if r[DID] in dids or (r[ODID] and r[ODID] in dids)}
    return sum(1 for cid, e in snap["exp"].items() if today in e["days"] and cid in in_scope)


def _day_date(col, k: int = 0) -> datetime.date:
    _today_n, cutoff = _today(col)
    return datetime.date.fromtimestamp(cutoff - DAY) + datetime.timedelta(days=k)


def _when(col, days_left: int) -> str:
    return when_word(days_left, _day_date(col, days_left))


def _ensure_quota(col, cram: dict, n: int, today: int, on_main: bool = False) -> dict:
    """Fix today's quota the first time it's needed today (so "a of b" never shrinks while you study)."""
    q = cram.get("quota") or {}
    if q.get("day") == today:
        return q
    q = {"day": today, "n": int(n)}
    cid = cram["id"]

    def write() -> None:
        try:
            st = get_state(col)
            for c in st["crams"]:
                if c["id"] == cid and c["status"] == "active" and (c.get("quota") or {}).get("day") != today:
                    c["quota"] = q
                    set_state(st, col)
        except Exception:  # noqa: BLE001
            pass

    if on_main:
        try:
            _mw().taskman.run_on_main(write)
        except Exception:  # noqa: BLE001
            write()
    else:
        write()
    cram["quota"] = q
    return q


def _plan_today(col, cram: dict, fresh: bool = False, on_main: bool = False) -> dict:
    """Today's numbers for a cram: pool, quota, done and left."""
    snap = _snapshot(col, cram, fresh=fresh)
    dids = set(scope_dids(col, cram["scope"]))
    pool = _pool(col, snap, cram, dids)
    today = snap["today"]
    days_left = int(cram["exam_day"]) - today
    done = _done_today(snap, dids)
    q = _ensure_quota(col, cram, quota(cram.get("amount"), len(pool) + done, days_left), today, on_main)
    left = left_today(q, cram.get("bonus"), done, today)
    return {"snap": snap, "dids": dids, "pool": pool, "today": today, "days_left": days_left, "done": done,
            "quota": int(q["n"]) + (int((cram.get("bonus") or {}).get("n") or 0)
                                     if (cram.get("bonus") or {}).get("day") == today else 0),
            "left": left}


def home_info(col=None) -> dict | None:
    """What the home strip shows (spec 8.3). Safe on a background thread. None: nothing to show."""
    col = _col(col)
    if not col or not supported(anki_version()):
        return None
    st = get_state(col)
    act = next((c for c in st["crams"] if c["status"] == "active"), None)
    if act is not None:
        p = _plan_today(col, act, on_main=True)
        today, dids = p["today"], p["dids"]
        if p["days_left"] < 0:
            return None   # the tick ends it at the next chance
        # reviews waiting in these decks ("Review first"). With "Include overdue cards" on, the overdue ones
        # are part of the cram, so only today's count here (the backlog still offers Catch up).
        od = bool(act.get("overdue"))
        due = sum(1 for r in p["snap"]["rows"] if r[DID] in dids and r[ODID] == 0 and r[QUEUE] in (2, 3)
                  and int(r[DUE]) <= today and not (od and r[QUEUE] == 2 and int(r[DUE]) < today))
        backlog = False
        try:
            from . import stats, takebreak

            scope_late = sum(1 for r in p["snap"]["rows"] if r[DID] in dids and r[ODID] == 0
                             and r[QUEUE] in (2, 3) and int(r[DUE]) < today)
            total = takebreak.overdue(col)
            backlog = bool(total) and takebreak.is_backlog(total, stats.avg_daily_reviews(30)) and scope_late * 2 > total
        except Exception:  # noqa: BLE001
            pass
        copy = strip_copy({"label": act.get("label"), "when": _when(col, p["days_left"]), "days_left": p["days_left"],
                           "done": p["done"], "quota": p["quota"], "more": len(p["pool"]), "due": due,
                           "backlog": backlog})
        return {"state": "active", "id": act["id"], "label": act.get("label") or "", "title": copy["title"],
                "detail": copy["detail"], "line": copy["line"], "progress": copy["progress"],
                "exam_today": p["days_left"] == 0, "done_today": p["done"], "quota": p["quota"],
                "left_today": p["left"], "more": bool(p["pool"]), "due_in_scope": due, "backlog_in_scope": backlog,
                "primary": copy["primary"], "secondary": copy["secondary"], "tertiary": copy["tertiary"],
                "count_fsrs": bool(act.get("count_fsrs")), "finished": None}
    ended = [c for c in st["crams"] if c["status"] == "ended" and not c.get("seen_done")]
    if not ended:
        return None
    rec = max(ended, key=lambda c: (c.get("ended_day") or 0, c["start_ms"]))
    try:
        undo_ok = col.undo_status().undo == UNDO_COUNT
    except Exception:  # noqa: BLE001
        undo_ok = False
    f = finished_copy(rec, undo_ok)
    return {"state": "finished", "id": rec["id"], "label": rec.get("label") or "", "title": f["title"],
            "body": f["body"], "note": f["note"], "undo": f["undo"], "finished": f}


# ------------------------------------------------ the window (takebreak.BreakWindow's Cram tab)
def window_state(col, preset: dict | None) -> dict:
    """The Cram pane's starting state (spec 8.4). preset: {"edit": bool, "add_did": int | None,
    "did": int | None (a deck to preselect), "exam_days": int | None (the exam's day to preselect, from Pip),
    "cards": bool (a Browse selection: no Cram tab)}."""
    preset = preset or {}
    v = anki_version()
    ok = supported(v)
    fsrs = _fsrs(col)
    csup = count_supported(v, _has_grade_now(col))
    st = get_state(col)
    act = next((c for c in st["crams"] if c["status"] == "active"), None)
    today = int(col.sched.today)
    parents, names = _parents(col)
    edit = bool(preset.get("edit") or preset.get("add_did")) and act is not None
    if edit:
        scope = dict(act["scope"])
        if preset.get("add_did"):
            try:
                scope = {"folders": list(scope.get("folders") or []) + [int(preset["add_did"])],
                         "decks": list(scope.get("decks") or [])}
            except (TypeError, ValueError):
                pass
        spec = {"scope": normalize_scope(scope, parents), "exam_days": clamp_exam_days(int(act["exam_day"]) - today),
                "amount": act.get("amount") or DEFAULT_AMOUNT, "count_fsrs": bool(act.get("count_fsrs")),
                "overdue": bool(act.get("overdue"))}
        lab = act.get("label") or ""
    else:
        last = st.get("last") or {}
        did = preset.get("did")
        try:
            did = int(did) if did else None
        except (TypeError, ValueError):
            did = None
        scope = {"folders": [did], "decks": []} if did and did in parents else (last.get("scope") or {})
        # (Pip passes the exam day it heard, "exam on renal friday": that day is preselected; else the usual default)
        ex = preset.get("exam_days")
        spec = {"scope": normalize_scope(scope, parents), "exam_days": clamp_exam_days(ex) if ex else EXAM_DAYS[2],
                "amount": last.get("amount") or DEFAULT_AMOUNT,
                "count_fsrs": bool(last.get("count_fsrs", True)), "overdue": False}
        lab = ""
    if not (csup and fsrs):
        spec["count_fsrs"] = False
    base = _day_date(col, 0)
    dates = []
    for k in range(EXAM_DAYS[1] + 1):
        dt = base + datetime.timedelta(days=k)
        rel = "Today" if k == 0 else "Tomorrow" if k == 1 else f"{k} days"
        dates.append({"rel": rel, "date": f"{WEEKDAYS[dt.weekday()][:3]}, {MONTHS[dt.month - 1]} {dt.day}",
                      "weekday": WEEKDAYS[dt.weekday()], "when": when_word(k, dt)})
    tabs = ["away", "catch"] if preset.get("cards") else ["away", "catch", "cram"]
    return {"tabs": tabs, "supported": ok, "fsrs": fsrs, "count_supported": csup, "edit": edit, "label": lab,
            "spec": spec, "dates": dates, "exam_date": (dates[spec["exam_days"]]["date"] if edit else None)}


def window_tree(col) -> dict:
    """The decks as a checkable tree (spec 8.5), filtered decks left out, with each deck's own count of
    cards (by home deck, whatever their state), so the summary under it is every card you ticked and the
    preview's "Why not more?" accounts for the ones Cram can't use."""
    direct = {int(d): int(n) for d, n in col.db.all(
        "select case when odid != 0 then odid else did end, count() from cards group by 1")}
    try:
        from .dashboard import _deck_tree_from

        tree = _deck_tree_from(col.sched.deck_due_tree(), {})
    except Exception:  # noqa: BLE001
        tree = None
    nodes_out: list = []
    opened: list[int] = []

    def conv(n: dict, path: list[str]) -> dict | None:
        if n.get("filtered"):
            return None
        full = path + [n["name"]]
        kids = [k for k in (conv(c, full) for c in n.get("kids") or []) if k]
        return {"id": int(n["id"]), "name": n["name"], "full": " › ".join(full), "direct": direct.get(int(n["id"]), 0),
                "folder": bool(kids), "children": kids}

    if tree is not None:
        for n in tree:
            c = conv(n, [])
            if c:
                nodes_out.append(c)
                if c["folder"]:
                    opened.append(c["id"])
    else:   # (plain fallback: names only)
        parents, names = _parents(col)
        made: dict[int, dict] = {}
        for i in sorted(names, key=lambda i: names[i].lower()):
            made[i] = {"id": i, "name": names[i].split("::")[-1], "full": names[i].replace("::", " › "),
                       "direct": direct.get(i, 0), "folder": False, "children": []}
        for i, node in made.items():
            p = parents.get(i)
            if p in made:
                made[p]["children"].append(node)
                made[p]["folder"] = True
            else:
                nodes_out.append(node)
        opened = [n["id"] for n in nodes_out if n["folder"]]
    return {"nodes": nodes_out, "open": opened}


def _scope_from_spec(col, spec: dict) -> tuple[dict, dict, dict]:
    parents, names = _parents(col)
    sc = (spec or {}).get("scope") or {}
    return normalize_scope({"folders": _ints(sc.get("folders")), "decks": _ints(sc.get("decks"))}, parents), parents, names


def window_preview(col, spec: dict) -> dict:
    """The Cram pane's preview for a choice (spec 8.6)."""
    scope, parents, _names = _scope_from_spec(col, spec)
    dids = expand_scope(scope, parents)
    if not dids:
        return describe_cram({"nothing": True})
    today, cutoff = _today(col)
    days = clamp_exam_days((spec or {}).get("exam_days"))
    exam = today + days
    amount = spec.get("amount") if spec.get("amount") in AMOUNTS else DEFAULT_AMOUNT
    act = active(col)
    edit = bool((spec or {}).get("edit")) and act is not None
    overdue = (spec or {}).get("overdue") is True
    snap = _snapshot(col, act if edit else None)
    exp = snap["exp"] if edit else {cid: e for cid, e in snap["exp"].items() if e.get("today")}
    # the whole cram's view: the card and sibling rules (today's answers and the plan's ceiling are part
    # of the projection below, not reasons to leave a card out)
    w = why_not(snap["rows"], snap["by_nid"], dids, today, exam, overdue=overdue,
                bury_for=lambda did: _bury(col, snap, did))
    cards = [tuple(r) + (risk(r, today, exam, cutoff),) for r in w["ok"]]
    reviews = [0] * CHART_DAYS
    for r in snap["rows"]:
        if r[QUEUE] not in (2, 3) or r[TYPE] == 0:
            continue
        if r[ODID]:
            if r[ODID] not in dids:
                continue
            day = snap["lent"].get(r[ID], (0, 0))[1]
            if day <= 0:
                continue
        else:
            if r[DID] not in dids:
                continue
            day = int(r[DUE])
        i = max(0, day - today)
        if i < CHART_DAYS:
            reviews[i] += 1
    labels = []
    for k in range(CHART_DAYS):
        dt = _day_date(col, k)
        labels.append("Exam" if k == days else WEEKDAYS[dt.weekday()][:3])
    p = project(cards, exp, today, exam, amount, reviews, labels, overdue=overdue)
    p.update(when=_when(col, days), scope_cards=w["total"], scope_decks=len(dids),
             why={"counts": w["counts"], "overdue": w["overdue"], "total": w["total"], "overdue_on": overdue})
    out = describe_cram(p)
    out["per_day"] = p["per_day"]
    return out


def _clean_spec(col, spec: dict) -> dict:
    scope, _p, _n = _scope_from_spec(col, spec)
    out = {"scope": scope, "exam_days": clamp_exam_days((spec or {}).get("exam_days")),
           "amount": spec.get("amount") if spec.get("amount") in AMOUNTS else DEFAULT_AMOUNT,
           "count_fsrs": bool((spec or {}).get("count_fsrs")) and can_count(col),
           "overdue": (spec or {}).get("overdue") is True}
    return out


def save(spec: dict, start: bool, parent=None, done=None) -> None:
    """The window's Start cramming (a new cram, then today's first batch) or Save changes (edit mode)."""
    from aqt.operations import QueryOp

    mw = _mw()
    if not mw.col:
        return
    edit = bool((spec or {}).get("edit"))
    result: dict = {}

    def op(col):
        global _edited
        sp = _clean_spec(col, spec)
        today, _cutoff = _today(col)
        st = get_state(col)
        act = next((c for c in st["crams"] if c["status"] == "active"), None)
        if not sp["scope"]["folders"] and not sp["scope"]["decks"]:
            raise ValueError("Choose at least one deck or folder.")
        if edit and act is not None:
            act.update(scope=sp["scope"], exam_day=today + sp["exam_days"], amount=sp["amount"],
                       count_fsrs=sp["count_fsrs"], overdue=sp["overdue"],
                       overdue_used=bool(act.get("overdue_used")) or sp["overdue"], quota=None)
            rec = act
        else:
            if act is not None:   # (only one at a time: the old one ends as if you'd pressed End cram)
                _end_record(col, act, today, "ended")
            for c in st["crams"]:
                if c["status"] == "ended":
                    c["seen_done"] = True
            now = int(time.time() * 1000)
            rec = {"id": f"c{now}", "status": "active", "scope": sp["scope"], "label": "", "exam_day": today + sp["exam_days"],
                   "start_day": today, "start_ms": now, "ended_day": None, "end_reason": None, "amount": sp["amount"],
                   "count_fsrs": sp["count_fsrs"], "quota": None, "bonus": None, "count": None, "seen_done": False,
                   "overdue": sp["overdue"], "overdue_used": sp["overdue"]}
            st["crams"].append(rec)
        st["last"] = {"scope": sp["scope"], "amount": sp["amount"], "count_fsrs": sp["count_fsrs"]}
        set_state(st, col)
        rec = next(c for c in get_state(col)["crams"] if c["status"] == "active")
        p = _plan_today(col, rec, fresh=True)
        result.update(label=rec.get("label") or "Your", when=_when(col, sp["exam_days"]), per_day=p["quota"],
                      days=sp["exam_days"])
        _edited = True
        return result

    def ok(r) -> None:
        from aqt.utils import tooltip

        x = r["per_day"]
        if edit:
            msg = f"Cram updated · About {_pl(x, 'card')} a day until {r['when']}"
        else:
            msg = f"{r['label']} cram set for {r['when']} · About {_pl(x, 'card')} a day"
        if done:
            done(True)
        tooltip(msg, period=4500, parent=mw)
        _refresh_home()
        if start and not edit:
            start_session(mw)

    def failed(e: Exception) -> None:
        from aqt.utils import tooltip

        tooltip(f"Couldn't save the cram: {e}", period=4500, parent=parent or mw)
        if done:
            done(False)

    QueryOp(parent=parent or mw, op=op, success=ok).failure(failed).run_in_background()


def add_deck(did: int) -> None:
    """A deck's "Add to my cram…": the window in edit mode with that deck added."""
    from . import takebreak

    try:
        did = int(did)
    except (TypeError, ValueError):
        return
    takebreak.open_window({"kind": "all"}, "cram", cram={"edit": True, "add_did": did})


def _refresh_home() -> None:
    mw = _mw()
    try:
        if mw.state == "deckBrowser":
            mw.deckBrowser.refresh()   # (Lumen's home updates in place)
    except Exception:  # noqa: BLE001
        pass


def _tip(msg: str, period: int = 4500) -> None:
    try:
        from aqt.utils import tooltip

        tooltip(msg, period=period, parent=_mw())
    except Exception:  # noqa: BLE001
        pass


def _undo_keys() -> str:
    import sys

    return "⌘Z" if sys.platform == "darwin" else "Ctrl+Z"


# ------------------------------------------------ sessions
def _remove_marked(col) -> int:
    ids = cram_deck_ids(col)
    if ids:
        from anki.decks import DeckId

        col.decks.remove([DeckId(i) for i in ids])
    return len(ids)


def _start_op(col, kind: str, out: dict):
    """The body of start_session's op: today's batch into a fresh session deck (also run by the
    integration script on a real collection)."""
    from anki.collection import OpChanges
    from anki.decks import DeckId

    st = get_state(col)
    cram = next((c for c in st["crams"] if c["status"] == "active"), None)
    if cram is None:
        return OpChanges()
    today, _cutoff = _today(col)
    if kind == "more":
        b = cram.get("bonus") or {}
        n = int(b.get("n") or 0) if b.get("day") == today else 0
        cram["bonus"] = {"day": today, "n": n + WARMUP}
        set_state(st, col)
        cram = next(c for c in get_state(col)["crams"] if c["status"] == "active")
    p = _plan_today(col, cram, fresh=True)
    cids = today_set(p["pool"], p["snap"]["exp"], today, p["left"])
    leftovers = cram_deck_ids(col)
    if not cids and not leftovers:
        return OpChanges()
    pos = col.add_custom_undo_entry(UNDO_START)
    if leftovers:
        col.decks.remove([DeckId(i) for i in leftovers])
    if not cids:
        return col.merge_undo_entries(pos)
    fd = col.sched.get_or_create_filtered_deck(DeckId(0))
    fd.name = DECK_NAME
    build_config(fd.config, cids)
    did = int(col.sched.add_or_update_filtered_deck(fd).id)
    d = col.decks.get(did)
    d[DECK_MARK] = cram["id"]
    col.decks.save(d)
    out.update(did=did, cram=cram["id"], day=today, cids=cids, done0=p["done"], quota=p["quota"],
               count=bool(cram.get("count_fsrs")))
    return col.merge_undo_entries(pos)


def start_session(parent=None, kind: str = "normal") -> None:
    """Build today's batch into the session deck (rescheduling off) and start studying it."""
    from aqt.operations import CollectionOp

    mw = _mw()
    kind = kind if kind in ("normal", "more", "warmup") else "normal"
    if not mw.col or _busy["start"] or not supported(anki_version()):
        return
    if mw.state == "review" and is_cram_deck(mw.col.decks.get_current_id()):
        return
    if active(mw.col) is None:
        return
    try:
        prev = int(mw.col.decks.get_current_id())
        if is_cram_deck(prev):   # (another batch from the finale: keep the deck you first came from)
            prev = int(_session.get("prev") or 0)
    except Exception:  # noqa: BLE001
        prev = 0
    out: dict = {}

    def op(col):
        return _start_op(col, kind, out)

    def ok(_changes) -> None:
        _busy["start"] = False
        if not out.get("did"):
            _tip("Nothing left to cram today")
            _refresh_home()
            return
        _session.update(did=out["did"], prev=prev, cram=out["cram"], day=out["day"],
                        cids=out["cids"], done0=out["done0"], quota=out["quota"], count=out["count"])
        try:
            mw.col.decks.select(out["did"])
        except Exception:  # noqa: BLE001
            pass
        try:   # (started from the Schedule window: the main window takes the focus back, so Anki doesn't dim it)
            mw.activateWindow()
        except Exception:  # noqa: BLE001
            pass
        mw.moveToState("review")

    def failed(e: Exception) -> None:
        _busy["start"] = False
        _tip(f"Couldn't start the cram: {e}")

    _busy["start"] = True
    CollectionOp(parent=parent or mw, op=op).success(ok).failure(failed).run_in_background()


def _back_deck(col, prev: int) -> int:
    try:
        if prev and col.decks.name_if_exists(prev) and not col.decks.is_filtered(prev):
            return int(prev)
        for d in col.decks.all_names_and_ids(include_filtered=False, skip_empty_default=True):
            return int(d.id)
    except Exception:  # noqa: BLE001
        pass
    return 1


def _end_op(c, prev: int):
    """The body of end_session's op: one "End cram session" step that selects the deck you came from
    and removes the session deck (its cards go home with their due dates)."""
    from anki.collection import OpChanges
    from anki.decks import DeckId

    ids = cram_deck_ids(c)
    if not ids:
        return OpChanges()
    pos = c.add_custom_undo_entry(UNDO_END)
    try:
        cur = int(c.decks.get_current_id())
    except Exception:  # noqa: BLE001
        cur = 0
    if not cur or cur in ids:
        c.decks.select(_back_deck(c, prev))
    c.decks.remove([DeckId(i) for i in ids])
    return c.merge_undo_entries(pos)


def end_session(sync: bool = False) -> None:
    """Remove the session deck (its cards go home, due dates restored) and select the deck you came from."""
    mw = _mw()
    col = mw.col
    if not col:
        _session.update(did=0, cram="", day=-1)
        return
    prev = int(_session.get("prev") or 0)
    if sync:
        try:
            ids = cram_deck_ids(col)
            if ids:
                try:
                    col.decks.select(_back_deck(col, prev))
                except Exception:  # noqa: BLE001
                    pass
                from anki.decks import DeckId

                col.decks.remove([DeckId(i) for i in ids])
        except Exception:  # noqa: BLE001
            pass
        _session.update(did=0, prev=0, cram="", day=-1)
        return
    if _busy["end"]:
        return
    try:
        if not cram_deck_ids(col):
            _session.update(did=0, prev=0, cram="", day=-1)
            return
    except Exception:  # noqa: BLE001
        return
    from aqt.operations import CollectionOp

    def op(c):
        return _end_op(c, prev)

    def finish(*_a) -> None:
        _busy["end"] = False

    _session.update(did=0, prev=0, cram="", day=-1)
    _busy["end"] = True
    CollectionOp(parent=mw, op=op).success(finish).failure(lambda e: (finish(), print("Lumen cram: end failed", e))).run_in_background()


def _cram_stats(col, cram: dict) -> tuple[int, int]:
    """(distinct cards crammed, distinct cram days) for a cram, inside its scope."""
    today, cutoff = _today(col)
    dids = set(scope_dids(col, cram["scope"]))
    home = {int(i): int(o or d) for i, d, o in col.db.all("select id, did, odid from cards")} if dids else {}
    cards, days = set(), set()
    exam = int(cram["exam_day"])
    for rid, cid in col.db.all("select id, cid from revlog where id >= ? and type = 3 and factor = 0"
                               " and ease between 1 and 4", int(cram["start_ms"])):
        if home.get(int(cid)) in dids and anki_day(rid, today, cutoff) <= exam:
            cards.add(int(cid))
            days.add(anki_day(rid, today, cutoff))
    return len(cards), len(days)


def _end_record(col, cram: dict, today: int, reason: str) -> None:
    """Mark a cram ended in a state dict (in place) and set up its count block."""
    n, d = (0, 0)
    try:
        n, d = _cram_stats(col, cram)
    except Exception:  # noqa: BLE001
        pass
    cram.update(status="ended", ended_day=today, end_reason=reason, seen_done=False)
    cnt = {k: None for k in _COUNT_KEYS}
    cnt.update(crammed=n, days=d)
    if reason == "gone":
        cnt.update(state="skipped", reason="switch_off")
    elif cram.get("count_fsrs"):
        cnt.update(state="pending")
    elif _fsrs(col):
        cnt.update(state="skipped", reason="switch_off")
    cram["count"] = cnt


def _end_cram_op(col, out: dict):
    """The body of end_cram's op: the session deck goes, the cram is marked ended (undoable, so Ctrl+Z
    brings it back), and its count waits for the day after the exam when the switch is on."""
    from anki.collection import OpChanges

    st = get_state(col)
    cram = next((c for c in st["crams"] if c["status"] == "active"), None)
    if cram is None:
        return OpChanges()
    today, _cutoff = _today(col)
    pos = col.add_custom_undo_entry(UNDO_END_CRAM)
    try:
        cur = int(col.decks.get_current_id())
        if is_cram_deck(cur, col):
            col.decks.select(_back_deck(col, int(_session.get("prev") or 0)))
    except Exception:  # noqa: BLE001
        pass
    _remove_marked(col)
    for c in st["crams"]:
        if c["status"] == "ended":
            c["seen_done"] = True
    _end_record(col, cram, today, "ended")
    out["pending"] = (cram.get("count") or {}).get("state") == "pending"
    set_state(st, col, undoable=True)
    return col.merge_undo_entries(pos)


def end_cram(parent=None) -> None:
    """End the active cram now (one undo step: Ctrl+Z brings it back). With the switch on, FSRS still
    learns from the practice the day after the exam."""
    from aqt.operations import CollectionOp

    mw = _mw()
    if not mw.col or active(mw.col) is None:
        return
    out = {"pending": False}

    def op(col):
        return _end_cram_op(col, out)

    def ok(_c) -> None:
        _session.update(did=0, prev=0, cram="", day=-1)
        if out["pending"]:
            _tip(f"Cram ended. After your exam, FSRS learns from your practice · Undo with {_undo_keys()}")
        else:
            _tip(f"Cram ended. Your schedule is just as it was · Undo with {_undo_keys()}")
        _refresh_home()

    CollectionOp(parent=parent or mw, op=op).success(ok).failure(lambda e: _tip(f"Couldn't end the cram: {e}")).run_in_background()


# ------------------------------------------------ after the exam: let FSRS learn from the practice
def count_now(parent=None, _retry: int = 0) -> None:
    """The hand-off (spec 7.4): one Grade Now per card you knew, inside one undo step, then the deck
    counters and any sibling the grading buried are put back. Never runs while you review."""
    from aqt.operations import CollectionOp

    mw = _mw()
    if not mw.col or _busy["count"] or mw.state == "review":
        return
    try:   # cards on loan to a session deck would be skipped, so wait until they're home
        if cram_deck_ids(mw.col):
            if not _live_session(mw) and _retry < 5:
                end_session()
                from aqt.qt import QTimer

                QTimer.singleShot(2000, lambda: count_now(parent, _retry + 1))
            return   # (a live session: the tick on the way home counts)
    except Exception:  # noqa: BLE001
        return
    out: dict = {}

    def op(col):
        return _count_op(col, out)

    def ok(_c) -> None:
        _busy["count"] = False
        if out.get("later"):
            _tip(f"FSRS now counts your {out.get('label') or 'Your'} cram · {_pl(out['later'], 'card')} "
                 f"{'comes' if out['later'] == 1 else 'come'} back later · Undo with {_undo_keys()}", 6000)
        _refresh_home()
        _refresh_insights()

    def failed(e: Exception) -> None:
        _busy["count"] = False
        print("Lumen cram: counting failed", repr(e))
        try:
            st = get_state(mw.col)
            for c in st["crams"]:
                if (c.get("count") or {}).get("state") == "pending" and c["id"] == out.get("id"):
                    c["count"].update(state="skipped", reason="error")
            set_state(st, mw.col)
        except Exception:  # noqa: BLE001
            pass
        _tip("Couldn't count your cram practice. Your schedule is just as it was.")
        _refresh_home()

    _busy["count"] = True
    CollectionOp(parent=parent or mw, op=op).success(ok).failure(failed).run_in_background()


def _refresh_insights() -> None:
    try:
        from . import profile

        if hasattr(profile, "refresh_insights"):
            profile.refresh_insights()
    except Exception:  # noqa: BLE001
        pass


def _pending(st: dict, today: int) -> dict | None:
    for c in st["crams"]:
        if (c.get("count") or {}).get("state") == "pending" and today > int(c["exam_day"]):
            return c
    return None


def _count_op(col, out: dict):
    """The body of the hand-off op (also run by the integration script with a real collection)."""
    from anki.collection import OpChanges
    from anki.scheduler_pb2 import CardAnswer

    today, cutoff = _today(col)
    st = get_state(col)   # re-read: another device may already have counted (it synced in)
    cram = _pending(st, today)
    if cram is None:
        return OpChanges()
    out.update(id=cram["id"], label=cram.get("label"))
    cnt = cram["count"]
    if not _fsrs(col):
        cnt.update(state="skipped", reason="fsrs_off")
        set_state(st, col)
        return OpChanges()
    if not count_supported(anki_version(), _has_grade_now(col)):
        cnt.update(state="skipped", reason="old_anki")
        set_state(st, col)
        return OpChanges()
    start_ms = int(cram["start_ms"])
    dids = set(scope_dids(col, cram["scope"]))
    raw = col.db.all("select id, cid, ease from revlog where type = 3 and factor = 0 and ease between 1 and 4"
                     " and id >= ? order by id", start_ms)
    cids = sorted({int(r[1]) for r in raw})
    cards: dict[int, tuple] = {}
    for i in range(0, len(cids), 2000):
        chunk = ",".join(str(c) for c in cids[i:i + 2000])
        for r in col.db.all(f"select id, type, queue, due, odid, did, nid from cards where id in ({chunk})"):
            cards[int(r[0])] = (int(r[1]), int(r[2]), int(r[3]), int(r[4]), int(r[5]), int(r[6]))
    in_scope = {cid for cid, c in cards.items() if (c[3] or c[4]) in dids}
    rows = [(int(a), int(b), int(e)) for a, b, e in raw if int(b) in in_scope]
    other = {int(c) for c in col.db.list(
        "select distinct cid from revlog where id >= ? and not (type = 3 and factor = 0 and ease between 1 and 4)",
        start_ms)}
    plan = count_plan(rows, other, cards, start_ms, today, cutoff, until_day=int(cram["exam_day"]),
                      overdue=bool(cram.get("overdue_used") or cram.get("overdue")))
    late = today > int(cram["exam_day"]) + FRESH_DAYS
    if not plan["grade"]:
        cnt.update(state="counted", day=today, later=0, kept=plan["crammed"], reason="late" if late else None)
        if not cnt.get("crammed"):
            cnt["crammed"] = plan["crammed"]
        set_state(st, col)
        out["later"] = 0
        return OpChanges()
    graded = [cid for cid, _r in plan["grade"]]
    homes = {cards[c][4] for c in graded}
    rev_before: dict[int, list] = {}
    for did in homes:
        for dd in [col.decks.get(did)] + list(col.decks.parents(did)):
            if dd and int(dd["id"]) not in rev_before:
                rev_before[int(dd["id"])] = list(dd.get("revToday") or [today, 0])
    nids = sorted({cards[c][5] for c in graded})
    sib_before: dict[int, int] = {}
    for i in range(0, len(nids), 2000):
        chunk = ",".join(str(n) for n in nids[i:i + 2000])
        for cid, q in col.db.all(f"select id, queue from cards where nid in ({chunk})"):
            sib_before[int(cid)] = int(q)
    pos = col.add_custom_undo_entry(UNDO_COUNT)
    # Anki keeps only the last 30 undo steps and every grade_now or deck save is a step of its own, so they
    # are folded into "Count cram practice" every few steps; otherwise the entry would fall off the end and
    # the final merge would fail after the reviews were already written.
    steps = [0]

    def fold() -> None:
        steps[0] += 1
        if steps[0] >= 20:
            col.merge_undo_entries(pos)
            steps[0] = 0

    lo = int(time.time() * 1000)
    later = 0
    done: list[int] = []
    err = None
    for cid, rating in sorted(plan["grade"]):
        try:
            st_ = col._backend.get_scheduling_states(cid)
            new = st_.hard if rating == "hard" else st_.good
            if new.WhichOneof("kind") != "normal" or new.normal.WhichOneof("kind") != "review":
                continue
            days = int(new.normal.review.scheduled_days)
            if today + days <= cards[cid][2]:
                continue   # never sooner: Anki's own next state must land strictly later
            col._backend.grade_now(card_ids=[cid], rating=CardAnswer.HARD if rating == "hard" else CardAnswer.GOOD)
            later += 1
            done.append(cid)
            fold()
        except Exception as e:  # noqa: BLE001
            err = e
            break
    if not done and err is not None:
        col.merge_undo_entries(pos)
        raise err
    hi = int(time.time() * 1000)
    if done:
        chunk = ",".join(str(c) for c in done)
        r = col.db.first(f"select min(id), max(id) from revlog where id >= {lo} and time = 0 and cid in ({chunk})")
        if r and r[0]:
            lo, hi = min(lo, int(r[0])), max(hi, int(r[1]))
    # The reviews are written now, so whatever happens below, the record must say so (with the range,
    # so Lumen's numbers leave the rows out): a failure here is logged, never raised.
    try:
        newly = [int(c) for c, q in col.db.all(
            "select id, queue from cards where id in (%s)" % ",".join(str(c) for c in sib_before))
            if int(q) in (-2, -3) and sib_before.get(int(c)) not in (-2, -3)] if sib_before else []
        if newly:
            col.sched.unbury_cards(newly)
            fold()
    except Exception as e:  # noqa: BLE001
        print("Lumen cram: couldn't unbury siblings", repr(e))
    for did, before in rev_before.items():
        try:
            dd = col.decks.get(did)
            if dd and list(dd.get("revToday") or []) != before:
                dd["revToday"] = before
                col.decks.save(dd)
                fold()
        except Exception as e:  # noqa: BLE001
            print("Lumen cram: couldn't restore a deck's counters", repr(e))
    try:
        changes = col.merge_undo_entries(pos)
    except Exception as e:  # noqa: BLE001
        print("Lumen cram: couldn't merge the undo step", repr(e))
        changes = OpChanges()
    st = get_state(col)
    for c in st["crams"]:
        if c["id"] == cram["id"]:
            c["count"] = {"state": "counted", "reason": "late" if late and not later else None, "day": today,
                          "lo": lo, "hi": hi, "crammed": cnt.get("crammed") or plan["crammed"],
                          "days": cnt.get("days") or 0, "later": later,
                          "kept": max(0, (cnt.get("crammed") or plan["crammed"]) - later)}
    if later:
        st["credited"] = (st["credited"] + [[lo, hi]])[-CREDITED_CAP:]
    set_state(st, col)
    out.update(later=later, lo=lo, hi=hi, plan=plan, error=repr(err) if err else None)
    return changes


def undo_count() -> None:
    """The finished strip's Undo: Anki's own undo, while "Count cram practice" is the last step."""
    mw = _mw()
    try:
        if mw.col and mw.col.undo_status().undo == UNDO_COUNT:
            from aqt.operations.collection import undo

            undo(parent=mw)
    except Exception:  # noqa: BLE001
        pass


def _on_undo(out) -> None:
    """Anki undid a step: keep Lumen's record and screens in step with it."""
    mw = _mw()
    name = getattr(out, "operation", "") or ""
    if not mw.col:
        return
    if name == UNDO_COUNT:
        try:
            st = get_state(mw.col)
            changed = False
            for c in st["crams"]:
                cnt = c.get("count") or {}
                if cnt.get("state") == "counted" and cnt.get("lo") and cnt.get("later"):
                    rng = [int(cnt["lo"]), int(cnt["hi"])]
                    left = mw.col.db.scalar("select count() from revlog where id between ? and ? and time = 0", *rng)
                    if not left:
                        cnt["state"] = "undone"
                        st["credited"] = [r for r in st["credited"] if r != rng]
                        changed = True
            if changed:
                set_state(st, mw.col)
                _tip("Undone. FSRS doesn't count your cram practice.")
        except Exception:  # noqa: BLE001
            pass
        _refresh_home()
    elif name == UNDO_END:
        _tip("That brought back your cram cards. They go back to their decks when you leave this screen.")
    elif name == UNDO_START:
        try:
            if mw.state in ("review", "overview") and not mw.col.decks.name_if_exists(mw.col.decks.get_current_id()):
                mw.moveToState("deckBrowser")
        except Exception:  # noqa: BLE001
            pass
        _session.update(did=0, cram="", day=-1)
        _tip("That undid starting your cram.")
    elif name == UNDO_END_CRAM:
        _refresh_home()


def _redo_check() -> None:
    """A redo of "Count cram practice" brings its rows back: count it again in Lumen's record."""
    mw = _mw()
    try:
        if mw.col.undo_status().undo != UNDO_COUNT:
            return
        st = get_state(mw.col)
        changed = False
        for c in st["crams"]:
            cnt = c.get("count") or {}
            if cnt.get("state") == "undone" and cnt.get("lo"):
                rng = [int(cnt["lo"]), int(cnt["hi"])]
                if mw.col.db.scalar("select count() from revlog where id between ? and ? and time = 0", *rng):
                    cnt["state"] = "counted"
                    if rng not in st["credited"]:
                        st["credited"].append(rng)
                    changed = True
        if changed:
            set_state(st, mw.col)
    except Exception:  # noqa: BLE001
        pass


# ------------------------------------------------ housekeeping
def _live_session(mw) -> bool:
    try:
        return bool(_session.get("did")) and mw.state in ("review", "overview") and \
            int(mw.col.decks.get_current_id()) == int(_session["did"])
    except Exception:  # noqa: BLE001
        return False


def tick(reason: str = "") -> None:
    """Housekeeping (spec 5.10): leftover decks, pruning, ending after the exam, and the hand-off."""
    global _edited
    from aqt.operations import QueryOp

    mw = _mw()
    if not mw.col or mw.state == "review" or _busy["tick"]:
        return
    try:
        if not supported(anki_version()):
            return
    except Exception:  # noqa: BLE001
        return
    if not _live_session(mw) and not _busy["end"]:
        try:
            if cram_deck_ids(mw.col):
                end_session()
        except Exception:  # noqa: BLE001
            pass
    today = int(mw.col.sched.today)
    daily = today != _tick_day or reason == "sync" or _edited
    _edited = False
    msgs: list[str] = []

    def op(col):
        st = get_state(col)
        if not st["crams"]:
            return False
        changed = False
        if daily:
            parents, _names = _parents(col)
            for c in st["crams"]:
                if c["status"] != "active":
                    continue
                c["scope"] = normalize_scope(c["scope"], parents)
                if not c["scope"]["folders"] and not c["scope"]["decks"]:
                    _end_record(col, c, today, "gone")
                    msgs.append("Your cram ended because its decks are gone.")
                    changed = True
                elif today > int(c["exam_day"]):
                    _end_record(col, c, today, "exam_passed")
                    changed = True
        if changed:
            set_state(st, col)
        return _pending(get_state(col), today) is not None

    def ok(pending) -> None:
        global _tick_day
        _busy["tick"] = False
        _tick_day = today
        for m in msgs:
            _tip(m)
        if msgs or daily:
            _refresh_home()
        if pending and _sync_ready and mw.state != "review":
            count_now()

    def failed(e: Exception) -> None:
        _busy["tick"] = False
        print("Lumen cram: housekeeping failed", repr(e))

    _busy["tick"] = True
    QueryOp(parent=mw, op=op, success=ok).failure(failed).run_in_background()


# ------------------------------------------------ hooks
def _on_state(new: str, old: str) -> None:
    mw = _mw()
    if not mw.col or new == "resetRequired":
        return
    try:
        cur = int(mw.col.decks.get_current_id())
        here = is_cram_deck(cur)
    except Exception:  # noqa: BLE001
        return
    if new == "review" and here:
        try:
            cfg = mw.col.sched.get_or_create_filtered_deck(cur).config
            good = config_ok(cfg)
        except Exception:  # noqa: BLE001
            good = False
        if not good:   # someone turned rescheduling on, or changed its search: stop at once
            def stop() -> None:
                if mw.state != "deckBrowser":
                    mw.moveToState("deckBrowser")   # (which ends the session through this hook)
                else:
                    end_session()
                _tip("Cram stopped because its deck was changed. Nothing in your schedule moved.")

            from aqt.qt import QTimer

            QTimer.singleShot(0, stop)
            return
        if not _session.get("did"):
            _session.update(did=cur, cram=str(_deck(mw.col, cur).get(DECK_MARK) or ""), day=int(mw.col.sched.today))
        return
    if new == "overview" and here:
        return
    if new in ("review", "overview", "deckBrowser") or old in ("review", "overview"):
        try:
            if cram_deck_ids(mw.col):
                end_session()
        except Exception:  # noqa: BLE001
            pass
    _chip_off()
    if new == "deckBrowser":
        tick("deckBrowser")


def _chip_off() -> None:
    global _pushed_chip
    _pushed_chip = False


def _on_question(card) -> None:
    """The reviewer's Cram chip and its one-time note, decided by the card's deck on every question."""
    global _pushed_chip
    mw = _mw()
    try:
        from .util import conf

        if not conf().get("restyle_ui", True):
            return
        on = is_cram_deck(card.did)
        if not on and not _pushed_chip:
            return
        data = {"on": on, "done": 0, "quota": 0, "intro": False, "count": False}
        if on:
            done0 = int(_session.get("done0") or 0)
            cids = _session.get("cids") or []
            n = 0
            if cids:
                _t, cutoff = _today(mw.col)
                n = int(mw.col.db.scalar(
                    "select count(distinct cid) from revlog where id >= ? and type = 3 and factor = 0 and cid in (%s)"
                    % ",".join(str(int(c)) for c in cids), (cutoff - DAY) * 1000) or 0)
            data.update(done=done0 + n, quota=int(_session.get("quota") or 0),
                        intro=not conf().get("cram_intro_seen", False), count=bool(_session.get("count")))
        mw.reviewer.web.eval(f"window.lumenProgress && lumenProgress.cram && lumenProgress.cram({json.dumps(data)});")
        _pushed_chip = on
    except Exception:  # noqa: BLE001
        pass


def _finishing_good(card) -> bool:
    """In Lumen's session deck only: would Good finish this card for today (a Good already today)?"""
    col = _mw().col
    if card is None or not col or not is_cram_deck(card.did, col):
        return False
    _t, cutoff = _today(col)
    start = (cutoff - DAY) * 1000
    return good_finishes(col.db.all("select id, ease, type, factor from revlog where cid = ? and id >= ?",
                                    int(card.id), start), start)


def _finish_on_good(reviewer) -> bool:
    """Make this card's Good send it home, exactly like Easy does in preview mode (Anki's own finished
    state: 0 seconds, finished). The answer is still logged as Good. Anki only checks the current state when
    answering (custom scheduling replaces next states the same way), so nothing else changes."""
    try:
        st = reviewer._v3.states
        cur, good, easy = st.current, st.good, st.easy
        for s in (cur, good, easy):
            if s.WhichOneof("kind") != "filtered" or s.filtered.WhichOneof("kind") != "preview":
                return False
        if not easy.filtered.preview.finished:
            return False
        good.filtered.preview.scheduled_secs = 0
        good.filtered.preview.finished = True
        return True
    except Exception:  # noqa: BLE001
        return False


def _good_rule(card) -> None:
    """On each question: in the session deck, a card that already got a Good today shows Good as the end
    (so the button's time reads like Easy's), and Good sends it home."""
    try:
        mw = _mw()
        if mw.reviewer.card is card and _finishing_good(card):
            _finish_on_good(mw.reviewer)
    except Exception:  # noqa: BLE001
        pass


def _will_answer(ease_tuple, reviewer, card):
    """Before Anki answers: the same rule again, so it holds even if custom scheduling replaced the states."""
    try:
        proceed, ease = ease_tuple
        if proceed and ease == 3 and _finishing_good(card):
            _finish_on_good(reviewer)
    except Exception:  # noqa: BLE001
        pass
    return ease_tuple


def _on_js(handled, message: str, context):
    if not isinstance(message, str) or not message.startswith("lumen:cram:"):
        return handled
    try:
        from aqt.reviewer import Reviewer

        if not isinstance(context, Reviewer):
            return (True, None)
    except Exception:  # noqa: BLE001
        return (True, None)
    if message == "lumen:cram:gotit":
        from .util import set_conf

        set_conf(cram_intro_seen=True)
    return (True, None)


def _on_ops(changes, handler) -> None:
    global _gen
    if getattr(changes, "card", True) or getattr(changes, "deck", False):
        _gen += 1
    if getattr(changes, "config", False):
        _credit["key"] = None
    _redo_check()


def _on_sync_start() -> None:
    mw = _mw()
    if mw.state != "review":
        end_session(sync=True)


def _on_sync_done() -> None:
    global _sync_ready, _gen
    _sync_ready = True
    _gen += 1
    _credit["key"] = None
    _cache["key"] = None
    tick("sync")


def _set_ready() -> None:
    global _sync_ready
    if not _sync_ready:
        _sync_ready = True
        tick("ready")


def _on_open() -> None:
    global _sync_ready, _tick_day, _timer
    mw = _mw()
    _sync_ready = False
    _tick_day = -1
    _cache["key"] = None
    _credit["key"] = None
    _session.update(did=0, prev=0, cram="", day=-1)
    try:
        if not getattr(mw.pm, "sync_auth", lambda: None)() or not getattr(mw, "can_auto_sync", lambda: True)():
            _sync_ready = True
    except Exception:  # noqa: BLE001
        _sync_ready = True
    try:
        from aqt.qt import QTimer

        QTimer.singleShot(8000, lambda: tick("open"))
        QTimer.singleShot(120000, _set_ready)
        if _timer is None:
            _timer = QTimer(mw)
            _timer.timeout.connect(lambda: tick("hourly"))
        _timer.start(3600 * 1000)
    except Exception:  # noqa: BLE001
        pass


def _on_close() -> None:
    try:
        if _timer is not None:
            _timer.stop()
    except Exception:  # noqa: BLE001
        pass
    end_session(sync=True)


def _guard_tip() -> None:
    _tip("Lumen manages this deck while you cram.", 2500)


def _bottom_filter(link_handler, links):
    """The study page's bottom bar for the session deck: no Options, Rebuild or Empty."""
    try:
        if not is_cram_deck(_mw().col.decks.get_current_id()):
            return link_handler
    except Exception:  # noqa: BLE001
        return link_handler
    links[:] = [l for l in links if len(l) < 2 or l[1] not in ("opts", "refresh", "empty")]

    def handler(url: str):
        if url in ("opts", "refresh", "empty"):
            _guard_tip()
            return False
        return link_handler(url)

    return handler


def _patch() -> None:
    from aqt import gui_hooks
    from aqt.overview import Overview
    from aqt.reviewer import Reviewer

    if getattr(Overview, "_lumen_cram", False):
        return
    Overview._lumen_cram = True
    if hasattr(gui_hooks, "overview_will_render_bottom"):
        gui_hooks.overview_will_render_bottom.append(_bottom_filter)
    else:
        orig_bottom = Overview._renderBottom

        def _renderBottom(self) -> None:
            if is_cram_deck(self.mw.col.decks.get_current_id()):
                orig_draw = self.bottom.draw

                def draw(buf="", link_handler=None, web_context=None, **kw):
                    import re

                    buf = re.sub(r'<button[^>]*pycmd\("(opts|refresh|empty)"\)[^>]*>.*?</button>', "", buf, flags=re.S)
                    return orig_draw(buf=buf, link_handler=link_handler, web_context=web_context, **kw)

                self.bottom.draw = draw
                try:
                    return orig_bottom(self)
                finally:
                    self.bottom.draw = orig_draw
            return orig_bottom(self)

        Overview._renderBottom = _renderBottom

    orig_link = Overview._linkHandler

    def _linkHandler(self, url: str):
        if url in ("opts", "refresh", "empty") and is_cram_deck(self.mw.col.decks.get_current_id()):
            _guard_tip()
            return False
        return orig_link(self, url)

    Overview._linkHandler = _linkHandler

    for meth in ("rebuild_current_filtered_deck", "empty_current_filtered_deck"):
        orig = getattr(Overview, meth, None)
        if orig is None:
            continue

        def wrapped(self, *a, _orig=orig, **k):
            if is_cram_deck(self.mw.col.decks.get_current_id()):
                _guard_tip()
                return None
            return _orig(self, *a, **k)

        setattr(Overview, meth, wrapped)

    orig_keys = Overview._shortcutKeys

    def _shortcutKeys(self):
        keys = orig_keys(self)
        out = []
        for k in keys:
            if k and k[0] == "o":
                fn = k[1]
                k = ("o", lambda _fn=fn: _guard_tip() if is_cram_deck(self.mw.col.decks.get_current_id()) else _fn()) + tuple(k[2:])
            out.append(k)
        return out

    Overview._shortcutKeys = _shortcutKeys

    orig_opts = Reviewer.onOptions

    def onOptions(self, *a, **k):
        try:
            if self.card is not None and is_cram_deck(self.card.did):
                _guard_tip()
                return None
        except Exception:  # noqa: BLE001
            pass
        return orig_opts(self, *a, **k)

    Reviewer.onOptions = onOptions


def setup() -> None:
    from aqt import gui_hooks

    gui_hooks.state_did_change.append(_on_state)
    gui_hooks.profile_did_open.append(_on_open)
    gui_hooks.profile_will_close.append(_on_close)
    gui_hooks.sync_will_start.append(_on_sync_start)
    gui_hooks.sync_did_finish.append(_on_sync_done)
    gui_hooks.operation_did_execute.append(_on_ops)
    gui_hooks.reviewer_did_show_question.append(_on_question)
    gui_hooks.reviewer_did_show_question.append(_good_rule)
    gui_hooks.reviewer_will_answer_card.append(_will_answer)
    gui_hooks.webview_did_receive_js_message.append(_on_js)
    if hasattr(gui_hooks, "state_did_undo"):
        gui_hooks.state_did_undo.append(_on_undo)
    try:
        _patch()
    except Exception as e:  # noqa: BLE001
        print("Lumen cram: couldn't guard the study screens", repr(e))
