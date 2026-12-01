import os as _os
ROOT = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
"""Postpone's scheduling (takebreak.py), without Anki: python3 -I test_takebreak.py"""
import importlib.util
import math
import random
import sys
import types

# load takebreak.py with Anki stubbed out (its Anki imports at the top are only names used later)
aqt = types.ModuleType("aqt")
aqt.gui_hooks, aqt.mw = None, None
sys.modules["aqt"] = aqt
sys.modules["aqt.qt"] = types.SimpleNamespace(QDialog=object, Qt=None, QVBoxLayout=None)
sys.modules["aqt.webview"] = types.SimpleNamespace(AnkiWebView=None)
pkg = types.ModuleType("lumen"); pkg.__path__ = []; sys.modules["lumen"] = pkg
spec = importlib.util.spec_from_file_location("lumen.takebreak", ROOT + "/takebreak.py")
tb = importlib.util.module_from_spec(spec); sys.modules["lumen.takebreak"] = tb; spec.loader.exec_module(tb)

T = 1000   # Anki's "today" (days since the collection was made)
F = 0.33
fails = 0
count = 0


def check(name, got, want):
    global fails, count
    count += 1
    if got != want:
        fails += 1
        print(f"FAIL {name}: got {got!r}, want {want!r}")


def card(cid, due, ivl=10, queue=2, odue=0, odid=0):
    return (cid, queue, due, odue, odid, ivl)


# ---- which cards move: queues 2 and 3 only; filtered cards by their odue
cards = [
    card(1, T + 2),                          # review: moves
    card(2, T + 1, ivl=0, queue=3),          # interday learning: moves, no interval to stretch
    card(3, 5, queue=0, ivl=0),              # new: never
    card(4, 1_700_000_000, queue=1, ivl=0),  # intraday learning (due is a timestamp): never
    card(5, T, queue=-1),                    # suspended: never
    card(6, T, queue=-2),                    # buried (by the scheduler): never
    card(7, T, queue=-3),                    # buried (by you): never
    card(8, T, queue=4),                     # preview in a filtered deck: never
    card(9, -100_000, odue=T + 3, odid=77),  # review lent to a filtered deck: its odue moves
    card(10, -100_001, odue=0, odid=77),     # in a filtered deck with no home due date: left alone
]
p = tb.plan_going_away(cards, T, 7, F)
check("queues that move", sorted(p), [1, 2, 9])
check("review +7, ivl +2", p[1], (T + 9, 0, 12))
check("learning +7, no ivl", p[2], (T + 8, 0, 0))
check("filtered: due kept, odue moved", p[9], (-100_000, T + 10, 12))

# ---- postpone: overdue cards move N days from where they are
p = tb.plan_going_away([card(1, T - 20, ivl=30), card(2, T - 3, ivl=5)], T, 7, F)
check("overdue moves by N", (p[1][0], p[2][0]), (T - 13, T + 4))
check("no stretch with factor 0", tb.plan_going_away([card(1, T, ivl=30)], T, 7, 0)[1], (T + 7, 0, 30))
check("interval capped", tb.plan_going_away([card(1, T, ivl=36_499)], T, 60, 1.0)[1][2], 36_500)

# ---- rounding: half up, not Python's banker's rounding
check("7 × 0.33 = 2.31 → 2", tb.round_half_up(7 * 0.33), 2)
check("5 × 0.5 = 2.5 → 3", tb.round_half_up(2.5), 3)
check("0.5 → 1", tb.round_half_up(0.5), 1)
check("4 × 0.33 = 1.32 → 1", tb.plan_going_away([card(1, T, ivl=10)], T, 4, F)[1][2], 11)
check("2 × 0.33 = 0.66 → 1", tb.plan_going_away([card(1, T, ivl=10)], T, 2, F)[1][2], 11)
check("1 × 0.33 = 0.33 → 0", tb.plan_going_away([card(1, T, ivl=10)], T, 1, F)[1][2], 10)

# ---- days are clamped per mode
check("away low", tb.clamp_days("away", 0), 1)
check("away high", tb.clamp_days("away", 999), 60)
check("catch low", tb.clamp_days("catch", 1), 2)
check("catch high", tb.clamp_days("catch", 31), 30)
check("junk → default", tb.clamp_days("away", "lots"), 7)
check("plan clamps too", tb.plan_going_away([card(1, T)], T, 500, 0)[1][0], T + 60)

# ---- catch up: urgency = days late / interval, most urgent stays today
a = card(1, T - 6, ivl=3)     # 6 late on 3 days: urgency 2
b = card(2, T - 6, ivl=200)   # 6 late on 200 days: urgency .03
c = card(3, T - 1, ivl=1)     # 1 late on 1 day: urgency 1
d = card(4, T + 2, ivl=5)     # not overdue: untouched
p = tb.plan_catch_up([b, d, c, a], T, 3, F)
check("most urgent stays today", 1 in p, False)
check("next most urgent → tomorrow", p[3][0], T + 1)
check("least urgent → day 2", p[2][0], T + 2)
check("not overdue untouched", 4 in p, False)
check("ivl grows by a third of the shift", p[2][2], 200 + tb.round_half_up(8 * F))   # T-6 → T+2: 8 days
check("ivl 1, shift 2 → +1", p[3][2], 1 + tb.round_half_up(2 * F))
check("urgency", (tb.urgency(a, T - 6, T), round(tb.urgency(b, T - 6, T), 3)), (2.0, 0.03))
# equal urgency: the longer overdue first
p = tb.plan_catch_up([card(1, T - 2, ivl=2), card(2, T - 4, ivl=4)], T, 2, 0)
check("tie: longer overdue stays today", sorted(p), [1])

# ---- even spread: ceil(backlog / N) a day, in urgency order
random.seed(7)
late = [card(i, T - random.randint(1, 60), ivl=random.randint(1, 120)) for i in range(1, 101)]
p = tb.plan_catch_up(late, T, 7, F)
per = math.ceil(100 / 7)   # 15
after = tb.forecast(late, T, 14, p)
check("spread per day", after[:8], [15, 15, 15, 15, 15, 15, 10, 0])
check("day 0 stays put", len(p), 100 - per)
check("everything lands today or later, within N days", all(T + 1 <= v[0] <= T + 6 for v in p.values()), True)
order = sorted(late, key=lambda c: (-tb.urgency(c, c[2], T), c[2], c[0]))
days_in_order = [p[c[0]][0] if c[0] in p else T for c in order]
check("urgency order is day order", days_in_order == sorted(days_in_order), True)
check("intervals only grow", all(p[c[0]][2] >= c[5] for c in late if c[0] in p), True)

# a backlog smaller than N: one a day, then nothing
p = tb.plan_catch_up([card(1, T - 3, ivl=1), card(2, T - 2, ivl=1), card(3, T - 1, ivl=1)], T, 7, 0)
check("small backlog", {k: v[0] for k, v in p.items()}, {2: T + 1, 3: T + 2})
check("one overdue card stays today", tb.plan_catch_up([card(1, T - 3)], T, 5, F), {})

# filtered and learning cards in catch-up
p = tb.plan_catch_up([card(1, T - 9, ivl=1), card(2, -100_000, odue=T - 2, odid=5, ivl=10),
                      card(3, T - 4, ivl=0, queue=3), card(4, T - 50, queue=-1)], T, 3, F)
# urgency: card 1 = 9, card 3 = 4 (no interval counts as 1), card 2 = 0.2; one a day
check("filtered moves odue only", p.get(2), (-100_000, T + 2, 10 + tb.round_half_up(4 * F)))
check("interday learning moves, no ivl", p.get(3), (T + 1, 0, 0))
check("suspended never", 4 in p, False)

# ---- empty scope
check("away: empty", tb.plan_going_away([], T, 7, F), {})
check("catch: empty", tb.plan_catch_up([], T, 7, F), {})
check("catch: nothing overdue", tb.plan_catch_up([card(1, T), card(2, T + 5)], T, 7, F), {})
check("forecast of nothing", tb.forecast([], T), [0] * 14)

# ---- forecast: overdue counts as today
fc = tb.forecast([card(1, T - 5), card(2, T), card(3, T + 1), card(4, T + 13), card(5, T + 14), card(6, 3, queue=0)], T)
check("forecast", (fc[0], fc[1], fc[13], sum(fc)), (2, 1, 1, 4))

# ---- the sentences
week = [card(i, T + (i % 7), ivl=20) for i in range(1, 1051)]   # 150 a day
d = tb.describe("away", 7, week, T, F, True, "All decks")
check("away line 1", d["line1"], "1,050 reviews move 7 days later.")
check("away line 2", d["line2"], "You'll come back to about 150 a day, like now.")
check("away ivl note", d["ivl"], "Adds 2 days to each interval, so the next gap stays sensible.")
check("away chart: first week empty after", d["after"][:7], [0] * 7)
check("away chart: second week", d["after"][7:14], [150] * 7)
check("away count", d["count"], 1050)
back = [card(i, T - 1 - (i % 9), ivl=5) for i in range(1, 313)]   # 312 overdue
extra = [card(10_000 + i, T + (i % 7), ivl=20) for i in range(1, 101)]   # 14 of them due today
d = tb.describe("catch", 7, back + extra, T, F, True, "All decks")
check("catch line 1", d["line1"], "312 overdue reviews spread over 7 days: about 45 a day, most urgent first.")
check("catch moves", d["count"], 312 - 45)
check("catch today", (d["before"][0], d["after"][0]), (312 + 14, 45 + 14))
check("catch line 2", d["line2"], "Today: 59 instead of 326. 267 reviews move to the days after.")
d = tb.describe("catch", 7, week, T, F, True, "Pharmacology")
check("catch nothing", (d["line1"], d["count"]), ("Nothing is overdue in Pharmacology.", 0))
d = tb.describe("away", 7, [card(1, 3, queue=0)], T, F, True, "12 selected cards")
check("away nothing", (d["line1"], d["count"]), ("No reviews to move in 12 selected cards.", 0))
d = tb.describe("away", 7, week, T, F, False, "All decks")
check("switch off: no stretch", all(v[2] == 20 for v in d["plan"].values()), True)
check("one day reads singular", tb.describe("away", 1, week[:1], T, F, True, "x")["line1"], "1 review moves 1 day later.")
check("all decks in a sentence", tb.describe("catch", 7, week, T, F, True, "All decks")["line1"], "Nothing is overdue in any deck.")
check("all decks, away", tb.describe("away", 7, [], T, F, True, "All decks")["line1"], "No reviews to move in any deck.")
d = tb.describe("catch", 7, [card(1, T - 9, ivl=1), card(2, T - 4, ivl=1)], T, F, True, "x")
check("catch: one moved reads singular", d["line2"], "Today: 1 instead of 2. 1 review moves to the days after.")

# ---- a small backlog doesn't claim all N days
check("days used", [tb.days_used(k, 7) for k in (0, 1, 2, 3, 8, 14, 100)], [0, 1, 2, 3, 4, 7, 7])
check("days used, 50 over 30", tb.days_used(50, 30), 25)
d = tb.describe("catch", 7, [card(i, T - i, ivl=1) for i in range(1, 4)], T, F, True, "x")
check("3 over 7 fit in 3", d["line1"], "3 overdue reviews fit in 3 days: about 1 a day, most urgent first.")
d = tb.describe("catch", 7, [card(i, T - i, ivl=1) for i in range(1, 9)], T, F, True, "x")
check("8 over 7 fit in 4", d["line1"], "8 overdue reviews fit in 4 days: about 2 a day, most urgent first.")
check("8 over 7 uses days 0-3", max(v[0] for v in d["plan"].values()), T + 3)

# ---- postpone with cards more than N days late: they still wait on the day you're back
d = tb.describe("away", 7, [card(i, T - 30, ivl=20) for i in range(1, 201)], T, F, True, "x")
check("long overdue: line 2", d["line2"], "You'll come back to 200 overdue reviews waiting, and nothing else due that week.")
late30 = [card(5000 + i, T - 30, ivl=20) for i in range(1, 201)]   # ids apart from week's
d = tb.describe("away", 7, late30 + week, T, F, True, "x")
check("long overdue + usual load", d["line2"], "You'll come back to 200 overdue reviews waiting, then about 150 a day.")
d = tb.describe("away", 7, [card(5000 + i, T - 3, ivl=20) for i in range(1, 11)] + week, T, F, True, "x")
check("3 days late, 7 away: still waiting", d["line2"], "You'll come back to 10 overdue reviews waiting, then about 150 a day.")

# ---- the toast after a move
check("toast: postpone", tb.done_message("away", 105, 0, 0, 7, "Ctrl+Z"), "Postponed 105 reviews 7 days · Undo with Ctrl+Z")
check("toast: catch up", tb.done_message("catch", 260, 312, 5, 7, "Ctrl+Z"), "Spread 312 overdue reviews over 5 days · Undo with Ctrl+Z")
check("toast: big numbers", tb.done_message("away", 1240, 0, 0, 1, "⌘Z"), "Postponed 1,240 reviews 1 day · Undo with ⌘Z")
check("toast: one review", tb.done_message("away", 1, 0, 0, 3, "Ctrl+Z"), "Postponed 1 review 3 days · Undo with Ctrl+Z")
check("toast: nothing", (tb.done_message("away", 0, 0, 0, 7, "x"), tb.done_message("catch", 0, 1, 1, 7, "x")), ("Nothing needed moving",) * 2)

# ---- the home screen's overdue banner: at least 40, and 1.5 times a usual day
check("backlog: 40 over a quiet month", tb.is_backlog(40, 0), True)
check("backlog: 39 is not", tb.is_backlog(39, 10), False)
check("backlog: 1.5 × daily average", (tb.is_backlog(224, 150), tb.is_backlog(225, 150)), (False, True))
check("backlog: odd average", (tb.is_backlog(60, None), tb.is_backlog(60, "junk")), (True, True))

# ---- clamp_days: explicit branches for each mode (Cram has its own clamp in cram.py)
check("clamp away", (tb.clamp_days("away", 0), tb.clamp_days("away", 99), tb.clamp_days("away", "x")), (1, 60, 7))
check("clamp catch", (tb.clamp_days("catch", 1), tb.clamp_days("catch", 99), tb.clamp_days("catch", None)), (2, 30, 7))
check("clamp unknown mode reads as away", (tb.clamp_days("cram", 0), tb.clamp_days("zzz", 45)), (1, 45))
check("tabs", tb.TABS, ("away", "catch", "cram"))
check("planner modes unchanged", tb.MODES, ("away", "catch"))

# ---- Catch up's "usual day": no manual reschedules, cram answers or the after-exam hand-off's rows
import sqlite3

cspec = importlib.util.spec_from_file_location("lumen.cram", ROOT + "/cram.py")
cram_mod = importlib.util.module_from_spec(cspec); sys.modules["lumen.cram"] = cram_mod; cspec.loader.exec_module(cram_mod)
db = sqlite3.connect(":memory:")
db.execute("create table revlog (id integer primary key, cid int, ease int, factor int, time int, type int)")
db.executemany("insert into revlog values (?,?,?,?,?,?)", [
    (50, 1, 3, 2500, 4000, 1),      # before the window
    (1000, 1, 3, 2500, 4000, 1),    # review: counts
    (1001, 2, 1, 0, 3000, 2),       # relearn: counts
    (1002, 3, 3, 0, 3000, 3),       # cram (type 3, factor 0): left out
    (1003, 4, 3, 2500, 3000, 3),    # rescheduling filtered deck (type 3, factor > 0): counts
    (1004, 5, 0, 0, 0, 4),          # manual reschedule: left out
    (2000, 6, 3, 2500, 0, 1),       # the hand-off's credit (in range, time 0): left out
    (2001, 7, 3, 2500, 5000, 1),    # a real review inside that range: counts
])
q = tb.recent_avg_sql(100, [[1990, 2010]])
check("recent avg: counts", db.execute(q).fetchone()[0], 4)
check("recent avg: no ranges", db.execute(tb.recent_avg_sql(100, [])).fetchone()[0], 5)

print(f"{count - fails}/{count} pass")
sys.exit(1 if fails else 0)
