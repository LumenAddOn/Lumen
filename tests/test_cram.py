"""Cram's plan, ranking, quotas, copy and the after-exam hand-off (cram.py), without Anki: python3 -I test_cram.py"""
import importlib.util
import sqlite3
import sys
import types

import os as _os
ROOT = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))

# cram.py imports nothing from Anki at module level; stub it anyway so a slip would show up here as a failure
aqt = types.ModuleType("aqt")
aqt.gui_hooks, aqt.mw = None, None
sys.modules["aqt"] = aqt
pkg = types.ModuleType("lumen"); pkg.__path__ = []; sys.modules["lumen"] = pkg
spec = importlib.util.spec_from_file_location("lumen.cram", ROOT + "/cram.py")
cr = importlib.util.module_from_spec(spec); sys.modules["lumen.cram"] = cr; spec.loader.exec_module(cr)

T = 2000                 # Anki's "today"
CUT = 1_800_000_000      # the epoch second today ends
DAY = 86400
fails = 0
count = 0


def check(name, got, want):
    global fails, count
    count += 1
    if got != want:
        fails += 1
        print(f"FAIL {name}: got {got!r}, want {want!r}")


def ok(name, cond):
    check(name, bool(cond), True)


def row(cid, due, ivl=30, nid=None, did=1, odid=0, typ=2, queue=2, s=None, decay=None, lrt=None):
    return (cid, nid if nid is not None else cid, did, odid, typ, queue, due, ivl, s, decay, lrt)


def ms(days_ago, hour=12):
    """A revlog id (ms) `days_ago` Anki days back, `hour` hours into that day."""
    return (CUT - DAY * (days_ago + 1) + hour * 3600) * 1000


# ---- version gates
check("supported 23.10.1", cr.supported(231001), False)
check("supported 23.12", cr.supported(231200), True)
check("supported 26.09.4", cr.supported(260904), True)
check("count 25.06.99", cr.count_supported(250699, True), False)
check("count no grade_now", cr.count_supported(250700, False), False)
check("count 25.07", cr.count_supported(250700, True), True)
check("count 26.09.4", cr.count_supported(260904, True), True)
check("count junk", cr.count_supported("x", True), False)

# ---- exam days
check("exam -3", cr.clamp_exam_days(-3), 0)
check("exam 99", cr.clamp_exam_days(99), 60)
check("exam junk", cr.clamp_exam_days("x"), 7)
check("exam None", cr.clamp_exam_days(None), 7)
check("exam 12", cr.clamp_exam_days("12"), 12)
check("exam bool", cr.clamp_exam_days(True), 7)

# ---- buffer
for ivl, want in ((0, 3), (1, 3), (10, 3), (29, 3), (35, 4), (100, 10), (365, 37)):
    check(f"buffer ivl {ivl}", cr.buffer_days(ivl), want)
check("round half up", (cr.round_half_up(2.5), cr.round_half_up(3.4999)), (3, 3))

# ---- Anki days
check("last second of today", cr.anki_day((CUT - 1) * 1000, T, CUT), T)
check("first second of today", cr.anki_day((CUT - DAY) * 1000, T, CUT), T)
check("last second of yesterday", cr.anki_day((CUT - DAY - 1) * 1000, T, CUT), T - 1)
check("a week ago", cr.anki_day(ms(7), T, CUT), T - 7)

# ---- retrievability and risk
check("R at t = s (decay 0.5)", round(cr.retrievability(10, 10, 0.5), 6), 0.9)
check("R at t = s (decay 0.1542)", round(cr.retrievability(25, 25, 0.1542), 6), 0.9)
check("R at t = 0", cr.retrievability(0, 10, 0.5), 1.0)
check("R default decay", round(cr.retrievability(4, 4, None), 6), 0.9)
fsrs_weak = row(1, T + 20, ivl=30, s=2.0, decay=0.5, lrt=CUT - 10 * DAY)
fsrs_strong = row(2, T + 20, ivl=30, s=400.0, decay=0.5, lrt=CUT - 10 * DAY)
pseudo = row(3, T + 20, ivl=30)
ok("weak FSRS card is riskier than a strong one", cr.risk(fsrs_weak, T, T + 7, CUT) < cr.risk(fsrs_strong, T, T + 7, CUT))
ok("weak FSRS card ranks below the pseudo-R card", cr.risk(fsrs_weak, T, T + 7, CUT) < cr.risk(pseudo, T, T + 7, CUT))
# missing lrt: elapsed = today - (due - ivl) = 2000 - (2020 - 30) = 10, t = 17
check("pseudo R uses due - ivl", round(cr.risk(pseudo, T, T + 7, CUT), 9), round(0.9 ** (17 / 30), 9))
ok("ivl 0 doesn't crash", 0 <= cr.risk(row(4, T + 5, ivl=0), T, T + 2, CUT) <= 1)
ok("lrt wins over due - ivl", cr.risk(row(5, T + 20, ivl=30, s=10.0, lrt=CUT - 2 * DAY), T, T, CUT) >
   cr.risk(row(6, T + 20, ivl=30, s=10.0), T, T, CUT))

# ---- eligible (exam in 7 days)
E = T + 7
check("due on exam day: no", cr.eligible(row(1, E, ivl=100), T, E), False)
check("inside its buffer: no", cr.eligible(row(1, T + 9, ivl=100), T, E), False)          # buffer 10
check("past exam, outside buffer: yes", cr.eligible(row(1, T + 11, ivl=100), T, E), True)
check("short ivl: buffer 3", cr.eligible(row(1, E + 1, ivl=5), T, E), True)
for q in (1, 3, -1, -2, -3, 0, 4):
    check(f"queue {q}: no", cr.eligible(row(1, T + 50, queue=q), T, E), False)
check("in a filtered deck: no", cr.eligible(row(1, T + 50, odid=9), T, E), False)
check("new card: no", cr.eligible(row(1, T + 50, typ=0), T, E), False)
check("Catch up moved it to tomorrow: no", cr.eligible(row(1, T + 1, ivl=3), T, E), False)
check("due today: no", cr.eligible(row(1, T), T, E), False)

# ---- siblings
nob = {}
check("due-today review sibling blocks", cr.sibling_blocked([row(2, T, queue=2)], nob, T), True)
check("overdue sibling blocks", cr.sibling_blocked([row(2, T - 3, queue=2)], nob, T), True)
check("learning sibling blocks", cr.sibling_blocked([row(2, 1_800_000_000, queue=1)], nob, T), True)
check("preview sibling blocks", cr.sibling_blocked([row(2, 0, queue=4)], nob, T), True)
check("new sibling: free without buryNew", cr.sibling_blocked([row(2, 5, queue=0, typ=0)], nob, T), False)
check("new sibling: blocks with buryNew", cr.sibling_blocked([row(2, 5, queue=0, typ=0)], {"buryNew": True}, T), True)
check("interday later: free without the setting", cr.sibling_blocked([row(2, T + 2, queue=3)], nob, T), False)
check("interday later: blocks with buryInterdayLearning",
      cr.sibling_blocked([row(2, T + 2, queue=3)], {"buryInterdayLearning": True}, T), True)
check("not-due review sibling is fine", cr.sibling_blocked([row(2, T + 9, queue=2)], {"buryReviews": True, "buryNew": True}, T), False)
check("no siblings", cr.sibling_blocked([], {"buryNew": True}, T), False)

# ---- quota
check("steady, 1000 eligible", cr.quota("steady", 1000, 5), 60)
check("steady, 25 eligible", cr.quota("steady", 25, 5), 25)
check("light", cr.quota("light", 1000, 5), 30)
check("intense", cr.quota("intense", 1000, 5), 120)
check("exam day: warm-up", cr.quota("intense", 1000, 0), 20)
check("exam day, few cards", cr.quota("steady", 7, 0), 7)
check("after the exam", cr.quota("steady", 1000, -1), 0)
check("empty", cr.quota("steady", 0, 4), 0)
check("unknown amount reads as steady", cr.quota("huge", 1000, 4), 60)

# quota fixed for the day: cram half of today's set, the total stays, what's left falls
q = {"day": T, "n": 60}
check("left before", cr.left_today(q, None, 0, T), 60)
check("left after 30", cr.left_today(q, None, 30, T), 30)
check("total b stays", q["n"], 60)
check("bonus counts today", cr.left_today(q, {"day": T, "n": 20}, 60, T), 20)
check("yesterday's bonus doesn't", cr.left_today(q, {"day": T - 1, "n": 20}, 60, T), 0)
check("yesterday's quota doesn't", cr.left_today({"day": T - 1, "n": 60}, None, 0, T), 0)
check("never below zero", cr.left_today(q, None, 99, T), 0)


# ---- today's set
def cand(cid, risk_, ivl=30, nid=None):
    return row(cid, T + 100, ivl=ivl, nid=nid) + (risk_,)


exp = {
    1: {"days": {T - 2}, "last": T - 2, "today": False},             # crammed once
    2: {"days": {T - 3, T - 1}, "last": T - 1, "today": False},      # crammed twice
    3: {"days": {T - 1}, "last": T - 1, "today": False},             # once, more recently than 1
}
cands = [cand(1, 0.1), cand(2, 0.05), cand(3, 0.2), cand(4, 0.9), cand(5, 0.3), cand(6, 0.3, ivl=90)]
order = cr.today_set(cands, exp, T, 10)
check("cram days then last day then risk then ivl", order, [6, 5, 4, 1, 3, 2])
check("limit", cr.today_set(cands, exp, T, 2), [6, 5])
check("answered today is left out", cr.today_set(cands, {**exp, 6: {"days": set(), "last": None, "today": True}}, T, 10)[:1], [5])
check("one card per note", cr.today_set([cand(1, 0.1, nid=7), cand(2, 0.2, nid=7), cand(3, 0.3)], {}, T, 10), [1, 3])
big = [cand(i, 0.5) for i in range(1, 400)]
check("cap 200", len(cr.today_set(big, {}, T, 999)), 200)
tie = [cand(i, 0.5) for i in range(1, 30)]
a, b = cr.today_set(tie, {}, T, 29), cr.today_set(tie, {}, T, 29)
check("ties: the same order all day", a, b)
ok("ties: a different order another day", cr.today_set(tie, {}, T + 1, 29) != a)
check("zero limit", cr.today_set(cands, exp, T, 0), [])


# ---- the preview projection
def scope_cards(n, due=T + 200, ivl=300):
    return [row(i, due + (i % 5), ivl=ivl) + (0.5 + i / 10000,) for i in range(1, n + 1)]


p = cr.project(scope_cards(100), {}, T, T + 1, "steady", [5] * 14)
check("exam tomorrow: today's share", p["per_day"], 60)
check("exam tomorrow: chart today", p["days"][0]["cram"], 60)
check("exam tomorrow: warm-up", p["days"][1]["cram"], 20)
check("exam flag", (p["days"][1]["exam"], p["days"][0]["exam"]), (True, False))
check("nothing after the exam", sum(d["cram"] for d in p["days"][2:]), 0)
check("covered", p["covered"], 80)
check("pool", p["pool"], 100)
check("14 columns", len(p["days"]), 14)
check("regular reviews a day", p["reviews_per_day"], 5)

p = cr.project(scope_cards(50), {}, T, T + 10, "intense", [0] * 14)
check("intense: every card covered", p["covered"], 50)
check("intense: never more than 3 cram days a card", sum(d["cram"] for d in p["days"]) <= 150, True)
check("intense: about 3 times", p["times"], 3)

p = cr.project(scope_cards(1000), {}, T, T + 5, "light", [0] * 14)
check("light over 1000: once", p["times"], 1)
check("light over 1000: 30 a day plus a warm-up", p["covered"], 30 * 5 + 20)

p = cr.project(scope_cards(10, due=T + 3, ivl=10), {}, T, T + 7, "steady", [0] * 14)
check("nothing past the exam to cram", (p["pool"], p["per_day"]), (0, 0))
# cards that enter their buffer stop being crammed
cards = [row(1, T + 12, ivl=20) + (0.1,)]   # buffer 3: may be crammed through day T + 8
p = cr.project(cards, {}, T, T + 10, "intense", [0] * 14)
check("buffer cuts the days it can be crammed", p["covered"], 1)
exp_today = {1: {"days": {T}, "last": T, "today": True}}
p = cr.project(scope_cards(5), exp_today, T, T + 3, "steady", [0] * 14)
check("already crammed today counts as covered", p["covered"] >= 1 and p["days"][0]["cram"] <= 4, True)

# ---- scope
#  1 Med            (folder)
#  2   Med::Cardio  (folder)
#  3     Med::Cardio::ECG
#  4     Med::Cardio::Drugs
#  5   Med::Renal
#  6 Spanish
P = {1: None, 2: 1, 3: 2, 4: 2, 5: 1, 6: None}
check("full folder: one folder id", cr.normalize_scope({"folders": [], "decks": [1, 2, 3, 4, 5]}, P), {"folders": [1], "decks": []})
check("mixed folder: its ticked children", cr.normalize_scope({"folders": [3, 5], "decks": []}, P), {"folders": [3, 5], "decks": []})
check("ticked children make a full sub-folder", cr.normalize_scope({"folders": [3, 4], "decks": [2]}, P), {"folders": [2], "decks": []})
check("cards directly in a folder: an exact deck", cr.normalize_scope({"folders": [], "decks": [2]}, P), {"folders": [], "decks": [2]})
check("child of a scoped folder is absorbed", cr.normalize_scope({"folders": [2, 3], "decks": [4]}, P), {"folders": [2], "decks": []})
check("parent replaces its scoped deck", cr.normalize_scope({"folders": [1], "decks": [5, 3]}, P), {"folders": [1], "decks": []})
check("gone ids are dropped", cr.normalize_scope({"folders": [99], "decks": [98, 6]}, P), {"folders": [], "decks": [6]})
check("junk ids are dropped", cr.normalize_scope({"folders": ["x", None, True], "decks": ["6"]}, P), {"folders": [], "decks": [6]})
for sc in ({"folders": [2], "decks": [5]}, {"folders": [3], "decks": [1, 2]}, {"folders": [1], "decks": []}):
    n = cr.normalize_scope(sc, P)
    check(f"expanding gives the same leaves {sc}", cr.expand_scope(n, P), cr.expand_scope(sc, P))
check("expand folder", sorted(cr.expand_scope({"folders": [2], "decks": []}, P)), [2, 3, 4])
check("expand exact deck", sorted(cr.expand_scope({"folders": [], "decks": [2]}, P)), [2])

# ---- labels
check("label 1", cr.label(["Med::Cardio"]), "Cardio")
check("label 2", cr.label(["Med::Cardio", "Med::Renal"]), "Cardio and Renal")
check("label 3", cr.label(["Med::Cardio", "Med::Renal", "Spanish"]), "Cardio and 2 more")
check("label 0", cr.label([]), "Your")


# ---- filtered deck config
class Terms(list):
    pass


def cfg(resched=True, terms=2):
    return types.SimpleNamespace(
        reschedule=resched, preview_again_secs=1, preview_hard_secs=2, preview_good_secs=3,
        search_terms=[types.SimpleNamespace(search=f"deck:x{i}", limit=100, order=0) for i in range(terms)])


c = cfg()
cr.build_config(c, [11, 22, 33])
check("reschedule always False", c.reschedule, False)
check("exactly one term", len(c.search_terms), 1)
check("a cid: list", c.search_terms[0].search, "cid:11,22,33")
check("limit = count", c.search_terms[0].limit, 3)
check("random order", c.search_terms[0].order, 1)
check("preview seconds", (c.preview_again_secs, c.preview_hard_secs, c.preview_good_secs), (60, 600, 900))
# the first Good comes back after Hard, and even with Anki's fuzz (+25%, at most 5 min) before the 20 min learn-ahead
ok("good delay: after hard", cr.PREVIEW_SECS[2] > cr.PREVIEW_SECS[1])
ok("good delay: fuzz stays under 20 min", cr.PREVIEW_SECS[2] + min(cr.PREVIEW_SECS[2] * 0.25, 300) < 1200)
ok("good delay: never 0 (0 would send it home at once)", cr.PREVIEW_SECS[2] > 0)

# ---- the two-Good rule: does Good now finish the card for today?
TS = (CUT - DAY) * 1000   # today starts
def rv(k, ease, typ=3, factor=0, day=0):
    return (TS + day * DAY * 1000 + k * 1000, ease, typ, factor)
check("good: nothing today yet, Good repeats", cr.good_finishes([], TS), False)
check("good: no rows at all", cr.good_finishes(None, TS), False)
check("good: one Good today, the next Good finishes", cr.good_finishes([rv(1, 3)], TS), True)
check("good: Again then Good, the next Good finishes", cr.good_finishes([rv(1, 1), rv(2, 3)], TS), True)
check("good: Good, Again, Hard in between don't reset", cr.good_finishes([rv(1, 3), rv(2, 1), rv(3, 2)], TS), True)
check("good: only Again and Hard today, Good repeats", cr.good_finishes([rv(1, 1), rv(2, 2), rv(3, 1)], TS), False)
check("good: Easy today isn't a Good", cr.good_finishes([rv(1, 4)], TS), False)
check("good: yesterday's Good doesn't count", cr.good_finishes([rv(1, 3, day=-1)], TS), False)
check("good: Good the very first ms of today counts", cr.good_finishes([(TS, 3, 3, 0)], TS), True)
check("good: Good 1 ms before today doesn't", cr.good_finishes([(TS - 1, 3, 3, 0)], TS), False)
check("good: a real review's Good isn't a cram row", cr.good_finishes([rv(1, 3, typ=1, factor=2500)], TS), False)
check("good: a rescheduling filtered Good (factor set) isn't a cram row", cr.good_finishes([rv(1, 3, typ=3, factor=2500)], TS), False)
check("good: a learning Good isn't a cram row", cr.good_finishes([rv(1, 3, typ=0, factor=0)], TS), False)
check("good: manual rows (ease 0) don't count", cr.good_finishes([rv(1, 0, typ=4)], TS), False)
c = cfg(resched=False, terms=0)
cr.build_config(c, [5])
check("no terms: one is made", (len(c.search_terms), c.search_terms[0].search), (1, "cid:5"))
for i in range(5):   # every build, whatever it started as
    c = cfg(resched=bool(i % 2), terms=i)
    cr.build_config(c, [1, 2])
    check(f"build {i}: reschedule off, one cid term", (c.reschedule, len(c.search_terms), c.search_terms[0].search.startswith("cid:")),
          (False, 1, True))
good = cfg(resched=False, terms=1); good.search_terms[0].search = "cid:1,2"
check("config_ok: good", cr.config_ok(good), True)
bad = cfg(resched=True, terms=1); bad.search_terms[0].search = "cid:1"
check("config_ok: rescheduling on", cr.config_ok(bad), False)
check("config_ok: two terms", cr.config_ok(cfg(resched=False, terms=2)), False)
other = cfg(resched=False, terms=1)
check("config_ok: not a cid list", cr.config_ok(other), False)
check("config_ok: junk", cr.config_ok(object()), False)

# ---- exposure
rows = [
    (ms(3), 1, 3, 3, 0),     # cram row
    (ms(3, 13), 1, 1, 3, 0),  # same day again
    (ms(1), 1, 3, 3, 0),
    (ms(0), 2, 3, 1, 2500),  # a real review today
    (ms(0), 3, 3, 3, 0),     # crammed today
    (ms(9), 4, 3, 3, 0),     # before start
    (ms(2), 5, 3, 3, 2500),  # type 3 with a factor: a rescheduling filtered deck, not cram
]
ex = cr.exposure(rows, ms(5), T, CUT)
check("cram days", sorted(ex[1]["days"]), [T - 3, T - 1])
check("last cram day", ex[1]["last"], T - 1)
check("real review today: today, no cram day", (ex[2]["today"], ex[2]["days"]), (True, set()))
check("crammed today", (ex[3]["today"], ex[3]["days"]), (True, {T}))
check("before start doesn't count", 4 in ex, False)
check("factor > 0 isn't cram", 5 in ex, False)


# ---- the hand-off plan
def card(due=T + 30, typ=2, queue=2, odid=0, did=1, nid=1):
    return (typ, queue, due, odid, did, nid)


START = ms(10)
cram_rows = [
    (ms(2), 1, 3), (ms(1), 1, 3),                  # 1: Good on the last day
    (ms(1), 2, 4),                                 # 2: Easy
    (ms(1), 3, 2),                                 # 3: Hard
    (ms(1, 10), 4, 1), (ms(1, 11), 4, 3),          # 4: Again first on the last day, then Good
    (ms(3, 10), 5, 1), (ms(1, 10), 5, 3),          # 5: Again earlier, Good first try on the last day
    (ms(9), 6, 3),                                 # 6: stale (9 days ago)
    (ms(1), 7, 3),                                 # 7: due today
    (ms(1), 8, 3),                                 # 8: suspended
    (ms(1), 9, 3),                                 # 9: buried
    (ms(1), 10, 3),                                # 10: in another filtered deck
    (ms(1), 11, 3),                                # 11: learning
    (ms(1), 12, 3),                                # 12: gone
    (ms(1), 13, 3),                                # 13: real review since start
    (ms(1), 14, 3),                                # 14: a type 4/5 row or an earlier credit since start
    (ms(12), 15, 3),                               # 15: before start: not part of this cram
    (ms(1), 16, 0),                                # (ease 0 isn't an answer)
]
cards = {i: card(nid=i) for i in range(1, 17)}
cards[7] = card(due=T)
cards[8] = card(queue=-1)
cards[9] = card(queue=-2)
cards[10] = card(odid=4, due=-100000)
cards[11] = card(typ=3, queue=1)
del cards[12]
plan = cr.count_plan(cram_rows, {13, 14}, cards, START, T, CUT)
grade = dict(plan["grade"])
check("Good gives good", grade.get(1), "good")
check("Easy gives good", grade.get(2), "good")
check("Hard gives hard", grade.get(3), "hard")
check("Again first on the last day: missed", 4 in grade, False)
check("Again earlier, Good first on the last day: good", grade.get(5), "good")
check("stale", 6 in grade, False)
check("skipped: due today, suspended, buried, filtered, learning, gone, reviewed", [c for c in range(7, 15) if c in grade], [])
check("before start isn't crammed", 15 in grade, False)
check("ease 0 isn't crammed", 16 in grade, False)
check("graded list", sorted(grade), [1, 2, 3, 5])
check("counts", (plan["crammed"], plan["missed"], plan["stale"], plan["other"]), (14, 1, 1, 8))
check("crammed = graded + kept", plan["crammed"], len(plan["grade"]) + plan["kept"])
check("sorted by cid", [c for c, _r in plan["grade"]], sorted(c for c, _r in plan["grade"]))
check("one per card", len(plan["grade"]), len({c for c, _r in plan["grade"]}))
check("fresh window can widen", dict(cr.count_plan(cram_rows, {13, 14}, cards, START, T, CUT, fresh_days=30)["grade"]).get(6), "good")
# a newer cram's practice after this cram's exam day is never handed over by this one
late_rows = [(ms(3), 21, 3), (ms(0, 5), 22, 3), (ms(2), 23, 4), (ms(0, 6), 23, 1)]
late_cards = {i: card(nid=i) for i in (21, 22, 23)}
lp = cr.count_plan(late_rows, set(), late_cards, START, T, CUT, until_day=T - 1)
check("until_day: practice after the exam day is left out", dict(lp["grade"]), {21: "good", 23: "good"})
check("until_day: a card crammed only after the exam isn't counted as crammed", lp["crammed"], 2)
# overdue cards crammed with the switch on are credited like any other; Again leaves them overdue
od_rows = [
    (ms(2), 31, 3), (ms(1), 31, 3),     # 31: overdue all along, Good on the last day
    (ms(1, 9), 32, 1), (ms(1, 10), 32, 3),   # 32: overdue, Again first on the last day
    (ms(1), 33, 2),                     # 33: overdue, Hard
    (ms(1), 34, 3),                     # 34: overdue, then a real review during the cram
    (ms(1), 35, 3),                     # 35: due today, wasn't overdue when crammed
    (ms(5), 36, 3),                     # 36: became overdue only after its last cram day
    (ms(1), 37, 3),                     # 37: due on its last cram day (never crammable): not overdue then
]
od_cards = {31: card(due=T - 40, nid=31), 32: card(due=T - 9, nid=32), 33: card(due=T - 3, nid=33),
            34: card(due=T - 3, nid=34), 35: card(due=T, nid=35), 36: card(due=T - 2, nid=36), 37: card(due=T - 1, nid=37)}
odp = cr.count_plan(od_rows, {34}, od_cards, START, T, CUT, overdue=True)
check("overdue Good is credited, Hard as Hard", dict(odp["grade"]), {31: "good", 33: "hard"})
check("overdue Again first: missed, stays overdue", odp["missed"], 1)
check("overdue with a real review during the cram: skipped", 34 in dict(odp["grade"]), False)
check("due today, not overdue when crammed: skipped", 35 in dict(odp["grade"]), False)
check("overdue only after its last cram day: skipped", 36 in dict(odp["grade"]), False)
check("due on its last cram day: skipped", 37 in dict(odp["grade"]), False)
check("overdue counts add up", odp["crammed"], len(odp["grade"]) + odp["kept"])
check("switch never on: overdue cards are left alone", cr.count_plan(od_rows, {34}, od_cards, START, T, CUT)["grade"], [])
check("a second run after counting grades nothing",
      cr.count_plan(cram_rows, {1, 2, 3, 5, 13, 14}, cards, START, T, CUT)["grade"], [])

# ---- SQL helpers on a real (in-memory) revlog
db = sqlite3.connect(":memory:")
db.execute("create table revlog (id integer primary key, cid int, usn int, ease int, ivl int, lastIvl int, factor int, time int, type int)")
db.executemany("insert into revlog values (?,?,?,?,?,?,?,?,?)", [
    (100, 1, 0, 3, 10, 5, 2500, 4000, 1),   # a real review
    (200, 2, 0, 3, 0, 0, 0, 3000, 3),       # cram
    (300, 3, 0, 3, 20, 10, 2500, 0, 1),     # credit (in range, time 0)
    (310, 4, 0, 3, 20, 10, 2500, 5000, 1),  # a real review inside the range: kept
    (400, 5, 0, 3, 20, 10, 2500, 0, 3),     # credit logged as type 3 with a factor (version differences): still a credit
    (500, 6, 0, 3, 0, 0, 2500, 0, 3),       # type 3 with a factor, outside the ranges: kept
])


def ids(where):
    return [r[0] for r in db.execute(f"select r.id from revlog r where 1=1{where} order by r.id")]


ranges = [[250, 350], [390, 410]]
check("credited_sql drops credit rows only", ids(cr.credited_sql(ranges, "r.")), [100, 200, 310, 500])
check("not_cram_sql drops cram rows only", ids(cr.not_cram_sql("r.")), [100, 300, 310, 400, 500])
check("both", ids(cr.not_cram_sql("r.") + cr.credited_sql(ranges, "r.")), [100, 310, 500])
check("no alias works", [r[0] for r in db.execute("select id from revlog where 1=1" + cr.credited_sql(ranges) + " order by id")],
      [100, 200, 310, 500])
check("empty ranges", cr.credited_sql([], "r."), "")
check("junk ranges", cr.credited_sql([["x"], None], "r."), "")
ok("strings start with ' and '", cr.credited_sql(ranges).startswith(" and ") and cr.not_cram_sql().startswith(" and "))

# ---- the stored record
base = {"id": "c1", "scope": {"folders": [1], "decks": []}, "exam_day": T + 3, "start_day": T, "amount": "steady",
        "count_fsrs": True}
st = cr.normalize_state({"crams": [
    dict(base, id="c1", status="active", start_ms=1000),
    dict(base, id="c2", status="active", start_ms=2000),
    dict(base, id="c3", status="ended", start_ms=500, ended_day=T - 9),
    dict(base, id="c4", status="ended", start_ms=600, ended_day=T - 2),
    dict(base, id="c5", status="ended", start_ms=550, ended_day=T - 5, count={"state": "pending"}),
    {"status": "weird", "start_ms": 5, "exam_day": 1},
    "junk",
], "credited": [[i, i + 1] for i in range(80)], "extra": 1})
check("one active cram (the newest)", [c["id"] for c in st["crams"] if c["status"] == "active"], ["c2"])
check("newest ended kept, plus one still to count", sorted(c["id"] for c in st["crams"] if c["status"] == "ended"), ["c4", "c5"])
check("credited capped at 50, newest kept", (len(st["credited"]), st["credited"][-1]), (50, [79, 80]))
check("unknown keys dropped", "extra" in st, False)
old = cr.normalize_state({"crams": [{"status": "active", "start_ms": 1, "exam_day": T, "scope": {}}]})
check("missing count_fsrs reads False", old["crams"][0]["count_fsrs"], False)
check("bad amount reads steady", old["crams"][0]["amount"], "steady")
check("id from start_ms", old["crams"][0]["id"], "c1")
check("empty state", cr.normalize_state(None), {"v": 1, "crams": [], "credited": [], "last": {"scope": {"folders": [], "decks": []}, "amount": "steady"}})
check("scopes normalized with parents", cr.normalize_state({"crams": [dict(base, status="active", start_ms=1, scope={"folders": [], "decks": [1, 2, 3, 4, 5, 99]})]}, P)["crams"][0]["scope"],
      {"folders": [1], "decks": []})
check("overdue off by default", (old["crams"][0]["overdue"], old["crams"][0]["overdue_used"]), (False, False))
on_ = cr.normalize_state({"crams": [dict(base, status="active", start_ms=1, overdue=True)]})["crams"][0]
check("overdue on is kept, and marks it used", (on_["overdue"], on_["overdue_used"]), (True, True))
was = cr.normalize_state({"crams": [dict(base, status="active", start_ms=1, overdue=False, overdue_used=True)]})["crams"][0]
check("turned off later: still used (the hand-off credits what was crammed)", (was["overdue"], was["overdue_used"]), (False, True))
check("string overdue is not True", cr.normalize_state({"crams": [dict(base, status="active", start_ms=1, overdue="yes")]})["crams"][0]["overdue"], False)
check("string count_fsrs is not True", cr.normalize_state({"crams": [dict(base, status="active", start_ms=1, count_fsrs="yes")]})["crams"][0]["count_fsrs"], False)

# ---- copy: the preview
DASH = "\u2014"
pv = dict(per_day=60, covered=360, pool=1240, times=1, days=[], days_left=6, when="Friday", reviews_per_day=85,
          scope_cards=1240, scope_decks=6)
d = cr.describe_cram(pv)
check("line1", d["line1"], "About 60 cards a day until Friday")
check("line2", d["line2"], "The hardest 360 of 1,240 cards, each about once before Friday. The cards you're most likely to forget are picked first.")
check("line3", d["line3"], "Your regular reviews carry on as usual: about 85 a day.")
check("summary", d["summary"], "1,240 cards in 6 decks")
check("can start", (d["can_start"], d["empty"]), (True, None))
d = cr.describe_cram(dict(pv, covered=1240, times=2))
check("all cards, twice", d["line2"].split(".")[0], "All 1,240 cards, each about twice before Friday")
check("3 times", cr.describe_cram(dict(pv, covered=1240, times=3))["line2"].split(".")[0], "All 1,240 cards, each about 3 times before Friday")
check("exam tomorrow", cr.describe_cram(dict(pv, days_left=1, when="tomorrow"))["line1"], "60 cards today, then a warm-up tomorrow")
check("exam today", cr.describe_cram(dict(pv, days_left=0, per_day=20, when="today"))["line1"], "A warm-up of 20 cards today")
check("one card", cr.describe_cram(dict(pv, per_day=1, days_left=0))["line1"], "A warm-up of 1 card today")
check("1 deck", cr.describe_cram(dict(pv, scope_cards=1, scope_decks=1))["summary"], "1 card in 1 deck")
e = cr.describe_cram(dict(pv, pool=0, covered=0))
check("empty pool", (e["can_start"], e["empty"]), (False, "These decks have no cards to cram yet. Cards due before your exam get their regular review instead."))
# ---- "Include overdue cards": which cards may join
E = T + 7
check("overdue, switch off: no", cr.eligible(row(1, T - 5), T, E), False)
check("overdue, switch on: yes", cr.eligible(row(1, T - 5), T, E, overdue=True), True)
check("overdue by a year, switch on: yes", cr.eligible(row(1, T - 365, ivl=400), T, E, overdue=True), True)
check("due today, switch on: still no", cr.eligible(row(1, T), T, E, overdue=True), False)
check("due tomorrow (before the exam), switch on: still no", cr.eligible(row(1, T + 1), T, E, overdue=True), False)
check("due on exam day, switch on: still no", cr.eligible(row(1, E), T, E, overdue=True), False)
check("inside its buffer, switch on: still no", cr.eligible(row(1, T + 9, ivl=100), T, E, overdue=True), False)
check("past exam, outside buffer, switch on: yes", cr.eligible(row(1, T + 11, ivl=100), T, E, overdue=True), True)
check("overdue but suspended, switch on: no", cr.eligible(row(1, T - 5, queue=-1), T, E, overdue=True), False)
check("overdue but buried, switch on: no", cr.eligible(row(1, T - 5, queue=-2), T, E, overdue=True), False)
check("overdue in another filtered deck, switch on: no", cr.eligible(row(1, T - 5, odid=9), T, E, overdue=True), False)
check("overdue relearning, switch on: no", cr.eligible(row(1, T - 5, typ=3, queue=1), T, E, overdue=True), False)
check("exam today, overdue card, switch on: yes", cr.eligible(row(1, T - 2), T, T, overdue=True), True)

# the sibling guard with the switch on: an overdue sibling that can be crammed itself doesn't block its note
od_sib = row(2, T - 4, nid=1, did=1)
check("overdue sibling blocks with the switch off", cr.sibling_blocked([od_sib], nob, T), True)
check("overdue sibling in the cram's decks: free with the switch on", cr.sibling_blocked([od_sib], nob, T, True, {1}), False)
check("overdue sibling outside the cram's decks: still blocks", cr.sibling_blocked([od_sib], nob, T, True, {5}), True)
check("due-today sibling still blocks with the switch on", cr.sibling_blocked([row(2, T, did=1)], nob, T, True, {1}), True)
check("overdue suspended sibling: not a review, doesn't block", cr.sibling_blocked([row(2, T - 4, queue=-1)], nob, T, True, {1}), False)
check("overdue interday learning sibling still blocks", cr.sibling_blocked([row(2, T - 1, typ=3, queue=3)], nob, T, True, {1}), True)
check("overdue sibling in another filtered deck still blocks", cr.sibling_blocked([row(2, T - 4, odid=1, did=9)], nob, T, True, {1}), True)
# and still one card per note in a batch
check("two overdue siblings: one per batch", cr.today_set([row(1, T - 5, nid=3) + (0.1,), row(2, T - 6, nid=3) + (0.2,)], {}, T, 10), [1])

# the preview with overdue cards: they can be crammed every day until the exam
late_cards = [row(i, T - 30 - i, ivl=20) + (0.2 + i / 1000,) for i in range(1, 41)]
p = cr.project(late_cards, {}, T, T + 4, "light", [0] * 14)
check("switch off: overdue cards are not in the plan", (p["pool"], p["per_day"]), (0, 0))
p = cr.project(late_cards, {}, T, T + 4, "light", [0] * 14, overdue=True)
check("switch on: overdue cards are in the pool", p["pool"], 40)
check("switch on: today's share", p["per_day"], 30)
check("switch on, light: once each, then nothing left", [d["cram"] for d in p["days"][:6]], [30, 10, 0, 0, 0, 0])
p = cr.project(late_cards, {}, T, T + 4, "intense", [0] * 14, overdue=True)
check("switch on, intense: they stay crammable every day (3 times each)", [d["cram"] for d in p["days"][:6]], [40, 40, 40, 0, 0, 0])
p = cr.project(late_cards, {}, T, T + 1, "steady", [0] * 14, overdue=True)
check("switch on: a warm-up from overdue cards on exam day", [d["cram"] for d in p["days"][:3]], [40, 20, 0])
check("switch on: every overdue card covered", p["covered"], 40)
mix = late_cards[:10] + [row(100 + i, T + 3, ivl=10) + (0.9,) for i in range(5)]
check("switch on: cards due before the exam still sit out", cr.project(mix, {}, T, T + 7, "steady", [0] * 14, overdue=True)["pool"], 10)

# overdue cards are the riskiest, so they're ranked first with the rest
r_late = cr.risk(row(1, T - 40, ivl=30), T, T + 5, CUT)
r_later = cr.risk(row(2, T + 60, ivl=90), T, T + 5, CUT)
ok("an overdue card is riskier than a not-due one", r_late < r_later)

# ---- why not more: every card in the chosen decks, once, under the first reason that fits
SC = {1, 2}
why_rows = [
    row(1, T + 50, ivl=100),                     # ok
    row(2, T + 60, ivl=100, did=2),              # ok (another chosen deck)
    row(3, -5, odid=1, did=99),                  # filtered: in another filtered deck, home deck chosen
    row(4, 7, typ=0, queue=0),                   # new
    row(5, 9, typ=0, queue=0, odid=2, did=99),   # a new card in a filtered deck: "filtered" (first match)
    row(6, T + 50, queue=-1),                    # suspended
    row(7, T - 3, queue=-2),                     # buried (and overdue: "inactive" comes first)
    row(8, CUT, typ=1, queue=1),                 # learning
    row(9, T - 10),                              # overdue
    row(10, T - 1),                              # overdue
    row(11, T),                                  # due today
    row(12, T + 3, ivl=100),                     # before the exam
    row(13, T + 9, ivl=100),                     # inside its buffer (10)
    row(14, T + 50, ivl=100),                    # answered today
    row(15, T + 50, ivl=100),                    # crammed enough
    row(16, T + 50, ivl=100, nid=50),            # sibling of 17, which is due today
    row(17, T, nid=50),                          # due today
    row(18, T + 50, did=7),                      # not in the chosen decks: not counted at all
]
by_nid = {}
for r_ in why_rows:
    by_nid.setdefault(r_[1], []).append(r_)
wexp = {14: {"days": set(), "last": None, "today": True}, 15: {"days": {T - 2, T - 1}, "last": T - 1, "today": False}}
w = cr.why_not(why_rows, by_nid, SC, T, E, exp=wexp, ceiling=2)
check("why: every reason", w["counts"], {"filtered": 2, "new": 1, "inactive": 3, "due": 4, "exam": 1, "soon": 1,
                                          "today": 1, "enough": 1, "sibling": 1})
check("why: ok", [r_[0] for r_ in w["ok"]], [1, 2])
check("why: total (cards outside the chosen decks left out)", w["total"], 17)
check("why: every card once", w["total"], len(w["ok"]) + sum(w["counts"].values()))
check("why: overdue inside 'due'", w["overdue"], 2)
# the preview's view: today's answers and the ceiling aren't reasons
w2 = cr.why_not(why_rows, by_nid, SC, T, E)
check("why, whole cram: no today or enough", (w2["counts"]["today"], w2["counts"]["enough"]), (0, 0))
check("why, whole cram: ok", [r_[0] for r_ in w2["ok"]], [1, 2, 14, 15])
# with the switch on: overdue cards are in, and the due line is only today's
w3 = cr.why_not(why_rows, by_nid, SC, T, E, overdue=True)
check("why, switch on: overdue cards are ok", [r_[0] for r_ in w3["ok"]], [1, 2, 9, 10, 14, 15])
check("why, switch on: due is today's only", (w3["counts"]["due"], w3["overdue"]), (2, 0))
# the numbers match eligible() exactly (no siblings, no exposure)
import random as _rnd
_rnd.seed(7)
rand_rows = []
for i in range(1, 2001):
    typ = _rnd.choice((0, 1, 2, 2, 2, 2, 3))
    q = {0: 0, 1: 1, 3: 1}.get(typ, _rnd.choice((2, 2, 2, 2, -1, -2, -3)))
    rand_rows.append(row(i, T + _rnd.randint(-60, 120), ivl=_rnd.randint(1, 400), typ=typ, queue=q,
                         odid=_rnd.choice((0, 0, 0, 0, 1)), did=_rnd.choice((1, 2))))
for od in (False, True):
    ex = T + _rnd.randint(0, 20)
    w_ = cr.why_not(rand_rows, {}, SC, T, ex, overdue=od)
    check(f"why matches eligible() (overdue {od})", [r_[0] for r_ in w_["ok"]],
          [r_[0] for r_ in rand_rows if (r_[3] or r_[2]) in SC and cr.eligible(r_, T, ex, od)])
    check(f"why adds up (overdue {od})", w_["total"], len(w_["ok"]) + sum(w_["counts"].values()))
    check(f"why: first reason is card_reason (overdue {od})", sum(1 for r_ in rand_rows if cr.card_reason(r_, T, ex, od) == "due"
                                                                   and (r_[3] or r_[2]) in SC), w_["counts"]["due"])

# the lines: only reasons with cards, biggest first, ties in the fixed order, singular and plural
L = cr.why_lines({"filtered": 12, "new": 300, "inactive": 80, "due": 1840, "exam": 120, "soon": 35, "sibling": 410})
check("lines order", [l["key"] for l in L], ["due", "sibling", "new", "exam", "inactive", "soon", "filtered"])
check("lines text", [f"{l['n']:,} {l['text']}" for l in L], [
    "1,840 are overdue or due today", "410 are skipped to protect sibling cards", "300 are new",
    "120 come due before your exam", "80 are suspended, buried or being learned", "35 come due in the next few days",
    "12 are in another filtered deck"])
check("zero lines hidden", [l["key"] for l in cr.why_lines({"new": 0, "due": 3, "exam": 0})], ["due"])
check("ties keep the fixed order", [l["key"] for l in cr.why_lines({"sibling": 5, "new": 5, "filtered": 5})], ["filtered", "new", "sibling"])
check("singulars", [l["text"] for l in cr.why_lines({"new": 1, "exam": 1, "sibling": 1, "today": 1, "enough": 1})],
      ["is new", "comes due before your exam", "was already practised today", "has come up as often as your plan allows",
       "is skipped to protect a sibling card"])
check("switch on: due today only", cr.why_lines({"due": 4}, overdue=True)[0]["text"], "are due today")
check("no lines", cr.why_lines({}), [])
# the hint
h = cr.why_hint({"due": 1840, "new": 300}, 1800, False, 40)
check("hint: overdue dominates", (h["text"], h["action"]), ("1,800 of these are overdue. You can cram them too, as practice.", "overdue"))
h = cr.why_hint({"new": 300, "due": 2}, 1, False, 0)
check("hint: nothing to cram and some are overdue", (h["text"], h["action"]), ("1 card is overdue. You can cram it too, as practice.", "overdue"))
check("hint: switch already on", cr.why_hint({"due": 50}, 0, True, 10)["action"], None)
check("hint: siblings", cr.why_hint({"sibling": 9, "new": 2}, 0, False, 10)["text"].startswith("A card sits out"), True)
check("hint: new", cr.why_hint({"new": 9}, 0, False, 10)["text"], "New cards aren't part of a cram. Once you've learned them, they can be.")
check("hint: nothing helps", cr.why_hint({"inactive": 9}, 0, False, 10), {"text": "", "action": None})
# the preview with the breakdown
why_p = {"counts": {"due": 1840, "new": 300, "sibling": 410}, "overdue": 1800, "total": 2590, "overdue_on": False}
d = cr.describe_cram(dict(pv, pool=40, covered=40, why=why_p))
check("why folded while there's a plan", (d["why"]["open"], d["can_start"], d["empty"]), (False, True, None))
check("why lines in the preview", [l["key"] for l in d["why"]["lines"]], ["due", "sibling", "new"])
check("why offers the switch", d["why"]["action"], "overdue")
e = cr.describe_cram(dict(pv, pool=0, covered=0, why=why_p))
check("nothing to cram: shown openly", (e["why"]["open"], e["can_start"], e["empty"]),
      (True, False, "None of these cards can be crammed right now. Here's why:"))
e = cr.describe_cram(dict(pv, pool=0, covered=0, why={"counts": {}, "overdue": 0, "total": 0}))
check("decks with no cards at all", (e["why"], e["empty"]), (None, "These decks don't have any cards yet."))
check("every card usable: no breakdown", cr.describe_cram(dict(pv, why={"counts": {}, "total": 1240}))["why"], None)

check("nothing ticked", cr.describe_cram({"nothing": True})["summary"], "Choose at least one deck or folder.")

# ---- copy: the home strip
s = cr.strip_copy(dict(label="Cardio", when="Friday", days_left=3, done=12, quota=60, more=300, due=0))
check("strip title", s["title"], "Cardio cram")
check("strip detail", s["detail"], "Exam Friday · 3 days left · 12 of 60 today")
check("strip keep", s["primary"], {"verb": "start", "text": "Keep cramming"})
check("strip progress", s["progress"], 0.2)
check("strip start", cr.strip_copy(dict(label="C", when="Friday", days_left=3, done=0, quota=60, more=300))["primary"]["text"], "Start cramming")
s = cr.strip_copy(dict(label="C", when="Friday", days_left=3, done=60, quota=60, more=300))
check("strip done", (s["detail"], s["primary"]["text"]), ("Exam Friday · 3 days left · Done for today", "Cram 20 more"))
s = cr.strip_copy(dict(label="C", when="Friday", days_left=3, done=60, quota=60, more=0))
check("strip done, nothing left", s["primary"], None)
s = cr.strip_copy(dict(label="C", when="Friday", days_left=3, done=10, quota=60, more=0))
check("strip nothing left", (s["detail"], s["primary"]), ("Exam Friday · 3 days left · Nothing left to cram today", None))
s = cr.strip_copy(dict(label="C", when="tomorrow", days_left=1, done=4, quota=60, more=30))
check("strip tomorrow", s["detail"], "Exam tomorrow · 4 of 60 today")
s = cr.strip_copy(dict(label="C", when="today", days_left=0, done=0, quota=20, more=30))
check("strip exam day", (s["detail"], s["primary"]["text"]), ("Exam today · Warm up with 20 cards", "Warm up"))
s = cr.strip_copy(dict(label="C", when="Friday", days_left=3, done=0, quota=60, more=30, due=5, backlog=True))
check("strip reviews first", (s["line"], s["primary"]["verb"], s["secondary"]["verb"], s["tertiary"]["verb"]),
      ("You have 5 reviews due in these decks.", "review", "anyway", "catch"))
check("strip 1 review", cr.strip_copy(dict(label="C", days_left=3, done=0, quota=60, more=30, due=1))["line"], "You have 1 review due in these decks.")

# ---- copy: the finished strip
rec = {"label": "Cardio", "end_reason": "exam_passed",
       "count": {"state": "counted", "crammed": 312, "days": 6, "later": 290, "kept": 22}}
f = cr.finished_copy(rec, True)
check("finished title", f["title"], "Cardio cram is over")
check("finished counted", f["body"], "You crammed 312 cards over 6 days. FSRS now counts what you knew: 290 cards come back later than planned. The other 22 keep their usual schedule.")
check("finished undo", (f["undo"], f["note"]), (True, "You can undo this until Anki syncs."))
check("no undo after sync", cr.finished_copy(rec, False)["undo"], False)
f = cr.finished_copy({"label": "C", "count": {"state": "counted", "crammed": 1, "days": 1, "later": 1, "kept": 0}}, True)
check("singulars", f["body"], "You crammed 1 card over 1 day. FSRS now counts what you knew: 1 card comes back later than planned.")
f = cr.finished_copy({"label": "C", "count": {"state": "counted", "crammed": 5, "days": 2, "later": 4, "kept": 1}}, False)
check("one kept", f["body"].endswith("The other 1 keeps its usual schedule."), True)
f = cr.finished_copy({"label": "C", "count": {"state": "counted", "crammed": 5, "days": 2, "later": 0, "kept": 5}}, True)
check("no change", (f["body"], f["undo"]), ("You crammed 5 cards over 2 days. No card needed a change, so your schedule carries on as before.", False))
f = cr.finished_copy({"label": "C", "count": {"state": "counted", "reason": "late", "crammed": 5, "days": 2, "later": 0}}, False)
check("late", f["body"], "You crammed 5 cards over 2 days. It's been a while since you practised, so your schedule carries on as before.")
f = cr.finished_copy({"label": "C", "count": {"state": "undone", "crammed": 5, "days": 2}}, True)
check("undone", (f["body"], f["undo"]), ("You crammed 5 cards over 2 days. You undid the FSRS update, so your schedule is just as it was.", False))
for reason, extra in (("fsrs_off", " FSRS is off now, so Lumen left it alone."),
                      ("old_anki", " Letting FSRS learn from your practice needs Anki 25.07 or newer."),
                      ("error", " Lumen couldn't update FSRS, so nothing changed."), ("switch_off", "")):
    f = cr.finished_copy({"label": "C", "count": {"state": "skipped", "reason": reason, "crammed": 5, "days": 2}}, False)
    check(f"skipped {reason}", f["body"], "You crammed 5 cards over 2 days. Your regular schedule carries on as before." + extra)
f = cr.finished_copy({"label": "C", "count": None}, False)
check("SM-2 (no count)", f["body"], "You didn't get to cram this time. Your regular schedule carries on as before.")
f = cr.finished_copy({"label": "C", "count": {"crammed": 3, "days": 1}}, False)
check("SM-2 with practice", f["body"], "You crammed 3 cards over 1 day. Your regular schedule carries on as before.")
f = cr.finished_copy({"label": "Renal", "end_reason": "gone", "count": {"state": "skipped"}}, False)
check("decks gone", f["body"], "Your Renal cram ended because its decks are gone.")
f = cr.finished_copy({"label": "C", "count": {"state": "pending", "crammed": 3, "days": 1}}, False)
check("pending", f["body"], "You crammed 3 cards over 1 day. After your exam, FSRS learns from what you knew.")

# ---- when the exam is
import datetime as _dt
fri = _dt.date(2026, 11, 27)   # a Friday
check("when today", cr.when_word(0, fri), "today")
check("when tomorrow", cr.when_word(1, fri), "tomorrow")
check("when this week", cr.when_word(5, fri), "Friday")
check("when later", cr.when_word(12, fri), "Friday, Nov 27")

# ---- no em dashes anywhere in Cram's copy or files
texts = []
for p_ in (pv, dict(pv, days_left=1), dict(pv, days_left=0), dict(pv, pool=0)):
    texts += [str(v) for v in cr.describe_cram(p_).values()]
for st_ in ("counted", "undone", "skipped", "pending"):
    texts += [str(v) for v in cr.finished_copy({"label": "C", "count": {"state": st_, "crammed": 2, "days": 2, "later": 1}}, True).values()]
texts += [l["text"] for l in cr.why_lines({k: 2 for k in cr.REASONS})] + [l["text"] for l in cr.why_lines({k: 1 for k in cr.REASONS}, True)]
for k in cr.REASONS:
    texts.append(cr.why_hint({k: 5}, 0, False, 1)["text"])
texts.append(cr.why_hint({"due": 5}, 5, False, 0)["text"])
check("no em dash in the copy", any(DASH in t for t in texts), False)
for name in ("cram.py", "web/cram.js", "web/cram.css"):
    path = _os.path.join(ROOT, name)
    if _os.path.exists(path):
        check(f"no em dash in {name}", DASH in open(path, encoding="utf-8").read(), False)

print(f"{count - fails}/{count} passed" + (" FAIL" if fails else ""))
sys.exit(1 if fails else 0)
