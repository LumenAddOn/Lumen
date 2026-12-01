"""Party mode's other games and contests, without Anki or a network: python3 -I tests/test_party_games.py

party_games.py (Clozle race, Match race, Arcade battle's score checks, the Snake arena) and what
party_engine.Game does with them: rounds made from cards, moves from phones, scores, the host's live view,
true or false questions, and contests with their votes (one per question per player, the contester can't vote,
a tie fails, it works with 2 players).
"""
import importlib.util
import json
import os
import random
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
aqt = types.ModuleType("aqt")
aqt.gui_hooks, aqt.mw = None, None
sys.modules["aqt"] = aqt
pkg = types.ModuleType("lumen")
pkg.__path__ = [ROOT]
sys.modules["lumen"] = pkg
sys.modules["lumen.stats"] = types.ModuleType("lumen.stats")
util = types.ModuleType("lumen.util")
util.WEB, util.conf, util.set_conf, util.strip = "/_addons/lumen/web", (lambda: {}), (lambda **k: None), (lambda t, n=600: t)
sys.modules["lumen.util"] = util
pkg.stats, pkg.util = sys.modules["lumen.stats"], util


def load(name):
    spec = importlib.util.spec_from_file_location("lumen." + name, os.path.join(ROOT, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    mod.__package__ = "lumen"
    sys.modules["lumen." + name] = mod
    spec.loader.exec_module(mod)
    return mod


load("phone_proto")
load("celebrate")
PG = load("party_games")
E = load("party_engine")
PP = load("party_proto")

fails = 0
count = 0


def check(name, got, want):
    global fails, count
    count += 1
    if got != want:
        fails += 1
        print(f"FAIL {name}: got {str(got)[:300]!r}, want {str(want)[:300]!r}")


class Clock:
    def __init__(self, t=100.0):
        self.t = t

    def __call__(self):
        return self.t


C = E.Candidate


def cloze(cid, nid, text, ord_=0):
    return C(cid, nid, ord_, "cloze", "Cloze", [text, ""], 0, False)


def basic(cid, nid, front, back):
    return C(cid, nid, 0, "basic", "Basic", [front, back], 0, False)


# ====================================================================== Clozle race
check("marks", [PG.clozle_marks(g, "KIDNEY") for g in ("KIDNEY", "KNIFED", "ZZZZZZ", "YENDIK")],
      ["gggggg", "gyyngy", "nnnnnn", "yyyyyy"])
check("repeated letters count once each", PG.clozle_marks("LLAMA", "HELLO"), "yynnn")
check("double letter: only as often as the word has it", PG.clozle_marks("EERIE", "THREE"), "yngng")
check("double letter exact", PG.clozle_marks("SPEED", "ABIDE"), "nnyny")
KNOWN = frozenset({"kidney", "knifed", "liver", "spleen"})
check("guess checks", [PG.clozle_word_ok(g, "KIDNEY", KNOWN) for g in ("KIDNEY", "KNIFED", "KIDN", "KIDN3Y", "QQQQQQ")],
      ["", "", "length", "letters", "word"])
check("points", [PG.clozle_points(n, 1.0) for n in range(1, 7)], [1000, 920, 840, 760, 680, 600])
check("points slower", PG.clozle_points(1, 0.0), 750)
cands = [cloze(1, 10, "The {{c1::kidney}} filters the blood and makes the urine."),
         cloze(2, 11, "Insulin is made by {{c1::beta cells}} in the pancreas."),
         cloze(3, 12, "{{c1::Hyper}}tension raises the risk of a stroke in older people."),
         basic(4, 13, "Which organ makes bile for digestion?", "Liver"),
         basic(5, 14, "Spleen", "The organ that filters old red blood cells"),
         cloze(6, 10, "The {{c2::kidney}} again, a sibling card.", 1)]
words = PG.clozle_words(cands, sys.modules["lumen.celebrate"], sys.modules["lumen.phone_proto"])
check("one-word answers only, one per note", sorted(w["w"] for w in words), ["KIDNEY", "LIVER", "SPLEEN"])
check("the clue hides the word", all(w["w"].lower() not in w["clue"].lower() for w in words), True)
qs, rep = E.race_rounds("clozle", cands, 5, random.Random(1))
check("clozle rounds: fewer words than asked", (len(qs), rep["usable"], rep["rounds"], rep["wanted"]), (3, 3, 3, 5))
check("clue html has the letter count", "6 letters" in qs[0].html or "5 letters" in qs[0].html, True)
check("the word isn't in the question", qs[0].word.lower() not in qs[0].html.lower(), True)
check("note", PP.thin_note(rep, "Renal", "clozle"), "Renal has 3 one-word answers for Clozle, so this race has 3 words.")

# ====================================================================== Match race
norm = E.norm
pairs = PG.match_pairs(cands + [basic(7, 15, "Capital of France?", "Paris"), basic(8, 16, "Capital of Peru?", "Paris")],
                       sys.modules["lumen.celebrate"], sys.modules["lumen.phone_proto"], norm)
check("match pairs: short, one per note, no two with one answer", len({p[1].lower() for p in pairs}), len(pairs))
check("match prompts hide their answer", all(p[1].lower() not in p[0].lower() for p in pairs), True)
boards = PG.match_rounds(pairs, 3, random.Random(2))
check("boards", (len(boards), all(2 <= len(b) <= 6 for b in boards)), (3, True))
tiles = PG.match_board(boards[0], random.Random(3))
check("tiles: two per pair, ids unique", (len(tiles), len({t["id"] for t in tiles})), (2 * len(boards[0]), 2 * len(boards[0])))
check("match points", [PG.match_points(6, 6, 0, 1.0, True), PG.match_points(3, 6, 0, 1.0, False), PG.match_points(6, 6, 2, 0.0, True),
                       PG.match_points(0, 6, 0, 1, False)], [1000, 300, 540, 0])
check("match needs 2 pairs", PG.match_rounds(pairs[:1], 3, random.Random(1)), [])

# ====================================================================== Arcade battle: score checks
check("scores", [PG.check_score("snake", s, p, t) for s, p, t in ((100, 0, 10), (50, 60, 10), (10 ** 5, 0, 60), (-1, 0, 1), (True, 0, 1),
                                                                   (2.5, 0, 1), (130, 0, 0.2))],
      ["", "down", "fast", "type", "type", "type", "fast"])
check("glide is slow to score", (PG.check_score("glide", 150, 0, 10), PG.check_score("glide", 200, 0, 10)), ("", "fast"))
# a forged score posted at the end of a quick round (45 s) is refused; what a strong player makes is not
check("forged end-of-round scores are refused", [PG.check_score(g, s, 260, 45.4) for g, s in
                                                 (("breakout", 4300), ("snake", 1900), ("glide", 580))], ["fast", "fast", "fast"])
check("strong honest scores pass", [PG.check_score(g, s, 0, 45.0) for g, s in (("breakout", 900), ("snake", 500), ("glide", 400))],
      ["", "", ""])
check("arcade points", [PG.arcade_points(s, 400) for s in (400, 200, 0, 500)], [1000, 700, 0, 1000])

# ====================================================================== Snake arena
ar = PG.Arena(["a", "b"], 7, 0.0)
check("arena: two snakes placed", [len(s.body) for s in ar.snakes.values()], [3, 3])
check("arena: food out", len(ar.food) >= 3, True)
a, b = ar.snakes["a"], ar.snakes["b"]
check("reverse is refused", ar.turn("a", {(1, 0): "l", (-1, 0): "r", (0, 1): "u", (0, -1): "d"}[a.dir]), False)
# a snake heading for a wall dies, comes back after the pause
a.body, a.dir, a.queue = [(0, 5), (1, 5), (2, 5)], (-1, 0), []
ar.step(1.0)
check("wall: out", (a.alive, a.deaths), (False, 1))
ar.advance(1.0 + PG.ARENA_RESPAWN + 0.01)
check("back after the pause", (a.alive, len(a.body)), (True, PG.ARENA_LEN))
# eating
b.body, b.dir, b.queue = [(10, 10), (9, 10), (8, 10)], (1, 0), []
ar.food = [(11, 10)]
ar.step(5.0)
check("eats: grows and scores", (len(b.body), b.score, b.food), (4, 10, 1))
# crashing into another snake scores for that snake
a.body, a.dir, a.queue, a.alive = [(20, 4), (20, 3), (20, 2)], (0, 1), [], True
b.body, b.dir, b.queue = [(18, 5), (19, 5), (20, 5), (21, 5)], (-1, 0), []
ar.food = []
ar.step(6.0)
check("crash into a body: the other scores", (a.alive, b.kills, b.score), (False, 1, 35))
check("its body turns to food", len(ar.food) >= 1, True)
v = ar.view()
check("arena view", (v["w"], v["h"], len(v["snakes"])), (PG.ARENA_W, PG.ARENA_H, 2))
check("mine", ar.mine("b", 6.0)["colorName"], PG.COLOR_NAMES[1])
check("cap and colours", (PG.MODES["arena"]["cap"], len(PG.COLORS)), (8, 8))


# ====================================================================== the Game: races end to end
def game(n=3, seed=4):
    clk = Clock()
    g = E.Game(seed=seed, clock=clk, party="p")
    pids = [g.join(nm, f"{i:032x}")["pid"] for i, nm in enumerate(("Ann", "Ben", "Cat", "Dee", "Eve")[:n])]
    return g, clk, pids


def open_(g, clk):
    clk.t += E.READY
    g.tick()


def finish(g, clk):
    clk.t = g.close_at + 0.01
    g.tick()
    clk.t += E.SETTLE + 0.01
    for p in list(g.players):   # (everyone's phone is still polling: nobody is away)
        g.touch(p)
    g.tick()


# Clozle
g, clk, (A, B, Cc) = game()
qs, _ = E.race_rounds("clozle", cands, 2, random.Random(1))
g.start(qs, "normal", KNOWN | {"knifed", "kidney", "liver", "spleen", "lever"}, clk(), mode="clozle")
q = g.current()
v = g.view_for(A)
check("clozle view: letters, no word", (v["q"]["letters"], v["q"]["tries"], q.word in json.dumps(v)), (len(q.word), 6, False))
open_(g, clk)
w = q.word
wrong = "KNIFED" if w == "KIDNEY" else ("LEVER" if len(w) == 5 else "KIDNEY")
r = g.answer(A, q.qid, {"guess": wrong}, clk() + 2)
check("a guess gets its colours", (r["ok"], r["marks"] == PG.clozle_marks(wrong, w), r["left"]), (True, True, 5))
check("not a word", g.answer(A, q.qid, {"guess": "Q" * len(w)}, clk() + 3)["why"], "word")
check("wrong length", g.answer(A, q.qid, {"guess": "AB"}, clk() + 3)["why"], "bad")
r = g.answer(A, q.qid, {"guess": w}, clk() + 4)
check("solved", (r["solved"], g.view_for(A)["mine"]["solved"], len(g.view_for(A)["mine"]["guesses"])), (True, True, 2))
check("done: no more guesses", g.answer(A, q.qid, {"guess": w}, clk() + 5)["why"], "done")
check("others don't see A's guesses", w in json.dumps(g.view_for(B)), False)
hv = g.host_view(clk())
check("host boards: colours only", (len(hv["q"]["boards"]), hv["q"]["boards"][0]["rows"][1], hv["q"]["boards"][0]["solved"]),
      (3, "g" * len(w), True))
g.answer(B, q.qid, {"guess": w}, clk() + 9)
for _ in range(6):
    g.answer(Cc, q.qid, {"guess": wrong}, clk() + 10)
clk.t += 10.1
g.tick()
check("everyone done: early close", g.early, True)
finish(g, clk)
va, vb, vc = g.view_for(A), g.view_for(B), g.view_for(Cc)
check("clozle result", (va["result"]["verdict"], va["result"]["tries"], vb["result"]["tries"], vc["result"]["verdict"], va["result"]["answer"]),
      ("right", 2, 1, "wrong", w.lower()))
check("fewer guesses, more points", vb["result"]["points"] > va["result"]["points"], True)
check("missed: not this word", q.cid in g.missed_cids(), False)

# Match
g, clk, (A, B, Cc) = game()
qs, _ = E.race_rounds("match", cands + [basic(7, 15, "Capital of France?", "Paris")], 1, random.Random(5))
g.start(qs, "normal", frozenset(), clk(), mode="match")
q = g.current()
check("ready: no tiles yet", "tiles" in g.view_for(A)["q"], False)
open_(g, clk)
ta, tb = g.view_for(A)["q"]["tiles"], g.view_for(B)["q"]["tiles"]
check("tiles: same set, no pairs", ({t["id"] for t in ta} == {t["id"] for t in tb}, "pair" in json.dumps(ta)), (True, False))
pairs_of = {}
for t in q.tiles:
    pairs_of.setdefault(t["pair"], []).append(t)
good = [[p[0]["id"], p[1]["id"]] for p in pairs_of.values()]
bad = [good[0][0], good[1][1]] if q.tiles[[t["id"] for t in q.tiles].index(good[0][0])]["side"] != q.tiles[[t["id"] for t in q.tiles].index(good[1][1])]["side"] else [good[0][0], good[1][0]]
r = g.answer(A, q.qid, {"pair": bad}, clk() + 1)
check("a wrong pair", (r["ok"], r["hit"], r["waitMs"]), (True, False, 1000)) if r.get("ok") else check("a wrong pair (same side refused)", r["why"], "bad")
check("must wait after a miss", g.answer(A, q.qid, {"pair": good[0]}, clk() + 1.2).get("why"), "wait" if r.get("ok") else None)
for i, pr in enumerate(good):
    r = g.answer(A, q.qid, {"pair": pr}, clk() + 3 + i)
check("board cleared", (r["hit"], r["done"], r["found"], r["of"]), (True, True, len(good), len(good)))
g.answer(B, q.qid, {"pair": good[0]}, clk() + 4)
hv = g.host_view(clk())
lanes = {l["name"]: l for l in hv["q"]["lanes"]}
check("lanes", (lanes["Ann"]["done"], lanes["Ann"]["place"], lanes["Ben"]["found"], lanes["Cat"]["found"]), (True, 1, 1, 0))
finish(g, clk)
check("match result", (g.view_for(A)["result"]["verdict"], g.view_for(B)["result"]["verdict"], g.view_for(Cc)["result"]["verdict"]),
      ("right", "partly", "none"))

# Arcade
g, clk, (A, B, Cc) = game()
qs, _ = E.race_rounds("arcade", [], 3, random.Random(5), game="mix")
check("arcade mix: a different game each round", len({q.game for q in qs}), 3)
g.start(qs, "quick", frozenset(), clk(), mode="arcade")
q = g.current()
check("phones get the game and its seed", (g.view_for(A)["q"]["game"], g.view_for(A)["q"]["seed"]), (q.game, q.seed))
open_(g, clk)
rate = PG.ARCADE_RATE[q.game]
s1 = int(rate * 5)
check("a believable score", g.answer(A, q.qid, {"score": s1, "runs": 1}, clk() + 5)["ok"], True)
check("too much too soon", g.answer(B, q.qid, {"score": 10 ** 5, "runs": 1}, clk() + 1)["why"], "bad")
check("scores don't go down", g.answer(A, q.qid, {"score": s1 - 10, "runs": 1}, clk() + 6)["why"], "bad")
g.answer(B, q.qid, {"score": s1 // 2, "runs": 2}, clk() + 6)
hv = g.host_view(clk())
check("host: live board", [(r["name"], r["score"]) for r in hv["q"]["scores"]], [("Ann", s1), ("Ben", s1 // 2), ("Cat", 0)])
check("no early close in a timed round", (clk.__setattr__("t", clk() + 7), g.tick(), g.early)[2], False)
finish(g, clk)
va, vb = g.view_for(A), g.view_for(B)
check("arcade result", (va["result"]["verdict"], va["result"]["points"], va["result"]["place"], vb["result"]["place"], vb["result"]["points"]),
      ("right", 1000, 1, 2, 700))

# Arena
g, clk, pids = game(n=3)
qs, _ = E.race_rounds("arena", [], 1, random.Random(5))
g.start(qs, "quick", frozenset(), clk(), mode="arena")
check("arena: snakes for Get ready", (g.arena is not None, len(g.arena.snakes)), (True, 3))
v = g.view_for(pids[0])
check("phone: its colour", (v["mine"]["colorName"], v["mine"]["alive"]), (PG.COLOR_NAMES[0], True))
open_(g, clk)
check("turn", g.answer(pids[0], g.current().qid, {"dir": "u"}, clk() + 0.1)["ok"], True)
check("bad turn", g.answer(pids[0], g.current().qid, {"dir": "x"}, clk() + 0.1)["why"], "bad")
steps0 = g.arena.steps
for _ in range(30):
    clk.t += 0.1
    g.tick()
check("the arena moves on the clock", g.arena.steps - steps0 >= 15, True)
check("host sees the arena", len(g.host_view(clk())["q"]["arena"]["snakes"]), 3)
finish(g, clk)
check("arena reveal has scores", all("score" in g.view_for(p)["result"] for p in pids), True)
g.next(clk())
check("arena over after the last round", (g.phase, g.arena), ("final", None))

# ====================================================================== true or false
g, clk, (A, B, Cc) = game()
base = E.Question(cid=1, nid=1, kind="type", html='The <span class="blank" data-w="8"></span> filters.', pre="The  filters.",
                  answer="kidney", target="kidney", full="F", q_pics=0, media=[], keys=[])
base.pre = "The " + E._BLANK_PH + " filters."
tq = E.as_tf(base, "liver", False)
check("tf question", (tq.kind, tq.choices, tq.right, '<span class="claim">liver</span>' in tq.html), ("tf", ["True", "False"], 1, True))
g.start([tq], "normal", frozenset(), clk())
open_(g, clk)
check("tf: two choices only", g.answer(A, tq.qid, {"choice": 2}, clk() + 1)["why"], "bad")
g.answer(A, tq.qid, {"choice": 1}, clk() + 1)
g.answer(B, tq.qid, {"choice": 0}, clk() + 1)
finish(g, clk)
check("tf graded", (g.view_for(A)["result"]["verdict"], g.view_for(B)["result"]["verdict"], g.view_for(A)["result"]["answer"]),
      ("right", "wrong", "kidney"))

# ====================================================================== contests


def typed_round(n, answers, target="<100 g/ml"):
    g, clk, pids = game(n=n)
    q = E.Question(cid=9, nid=9, kind="type", html="Q", answer=target, target=target, full="F", q_pics=0, media=[], keys=[])
    g.start([q, E.Question(cid=10, nid=10, kind="type", html="Q2", answer="x", target="x", full="F", q_pics=0, media=[], keys=[])],
            "normal", frozenset(), clk())
    open_(g, clk)
    for pid, a in zip(pids, answers):
        if a is not None:
            g.answer(pid, q.qid, {"text": a}, clk() + 2)
    finish(g, clk)
    return g, clk, pids, q


g, clk, (A, B, Cc), q = typed_round(3, ["<100", "100 mg", "<100 g/ml"])
check("the checker already takes <100", g.view_for(A)["result"]["verdict"], "right")
check("right answers can't contest", g.contest(A, q.qid, clk())["why"], "right")
check("Ben may contest", g.view_for(B)["result"]["contest"], {"can": True, "why": ""})
r = g.contest(B, q.qid, clk())
check("contest opens", r["ok"], True)
cid = r["id"]
check("one contest per question", g.contest(B, q.qid, clk())["why"], "used")
check("the contester can't vote", g.vote(B, cid, True, clk())["why"], "not")
vc = g.view_for(Cc)
check("others see it with the text", (vc["contests"][0]["text"], vc["contests"][0]["canVote"], vc["contests"][0]["by"]), ("100 mg", True, "Ben"))
check("Next waits for the vote", g.next(clk()), False)
check("a vote", g.vote(A, cid, True, clk()), {"ok": True})
check("one vote each", g.vote(A, cid, False, clk())["why"], "already")
before = g.view_for(B)["me"]["score"]
g.vote(Cc, cid, True, clk())
check("everyone voted: decided at once", g.contests[cid]["state"], "approved")
vb = g.view_for(B)
check("approved: the points", (vb["result"]["verdict"], vb["me"]["score"] > before, vb["contests"][0]["gain"] > 0), ("right", True, True))
check("host sees it", g.host_view(clk())["reveal"]["contests"][0]["state"], "approved")
check("Next once decided", g.next(clk()), True)

g, clk, (A, B, Cc), q = typed_round(3, [">100", "<100 g/ml", "<100 g/ml"])
cid = g.contest(A, q.qid, clk())["id"]
g.vote(B, cid, True, clk())
g.vote(Cc, cid, False, clk())
check("a tie fails", (g.contests[cid]["state"], g.view_for(A)["result"]["verdict"]), ("rejected", "wrong"))

g, clk, (A, B), q = typed_round(2, ["100", "<100"])
cid = g.contest(A, q.qid, clk())["id"]
check("two players: the other decides", g.vote(B, cid, True, clk())["ok"], True)
check("two players: approved", g.contests[cid]["state"], "approved")

g, clk, (A, B), q = typed_round(2, ["100", "<100"])
cid = g.contest(A, q.qid, clk())["id"]
clk.t += E.VOTE_SECS + 0.1
g.tick()
check("nobody votes: fails when time's up", g.contests[cid]["state"], "rejected")

g, clk, (A, B, Cc, D), q = typed_round(4, ["100", "100", "<100", "<100"])
r = g.contest(A, q.qid, clk())
check("same answer: one contest for both", (g.contest(B, q.qid, clk())["why"], sorted(g.contests[r["id"]]["who"]) == sorted([A, B])),
      ("already", True))
check("same answer can't vote", g.vote(B, r["id"], True, clk())["why"], "not")
g.vote(Cc, r["id"], True, clk())
g.vote(D, r["id"], True, clk())
check("both get the points", (g.view_for(A)["result"]["verdict"], g.view_for(B)["result"]["verdict"]), ("right", "right"))

g, clk, (A, B), q = typed_round(2, ["100", "100"])
check("nobody left to vote", g.contest(A, q.qid, clk())["why"], "nobody")

g, clk, (A, B, Cc), q = typed_round(3, [None, "100", "<100"])
check("no answer, no contest", g.contest(A, q.qid, clk())["why"], "none")
g.next(clk())
check("contests only on the reveal", g.contest(B, g.current().qid, clk())["why"], "closed")

# pick: a contest is about a choice
g, clk, (A, B, Cc) = game()
pq = E.Question(cid=5, nid=5, kind="pick", html="Q", answer="Paris", target="Paris", full="F", q_pics=0, media=[], keys=[],
                choices=["Rome", "Paris", "Oslo", "Bern"], right=1)
g.start([pq], "normal", frozenset(), clk())
open_(g, clk)
g.answer(A, pq.qid, {"choice": 0}, clk() + 1)
g.answer(B, pq.qid, {"choice": 1}, clk() + 1)
g.answer(Cc, pq.qid, {"choice": 1}, clk() + 1)
finish(g, clk)
cid = g.contest(A, pq.qid, clk())["id"]
check("a choice contest shows the choice", g.view_for(B)["contests"][0]["text"], "Rome")
g.vote(B, cid, False, clk())
g.vote(Cc, cid, False, clk())
check("rejected", (g.contests[cid]["state"], g.view_for(A)["result"]["verdict"]), ("rejected", "wrong"))

# Count it while that answer's vote is open: the vote is moot, approved with the points, and Next needn't wait
g, clk, (A, B, Cc), q = typed_round(3, ["<100 g/ml", "100 mg", "<100 g/ml"])
cid = g.contest(B, q.qid, clk())["id"]
before = g.view_for(B)["me"]["score"]
check("count it during the vote", g.count_it(E.norm("100 mg")), 1)
vb = g.view_for(B)
check("the vote is approved by it, with the points", (g.contests[cid]["state"], vb["contests"][0]["gain"] == vb["me"]["score"] - before > 0,
                                                      vb["result"]["verdict"]), ("approved", True, "right"))
check("Next doesn't wait for a moot vote", (g.voting(), g.next(clk())), (False, True))

# the host closes the votes: decided with the votes so far, no new contests on that question, Next works
g, clk, (A, B, Cc, D), q = typed_round(4, ["<100 g/ml", "100 mg", "200", "300"])
c1 = g.contest(B, q.qid, clk())["id"]
g.vote(A, c1, True, clk())
c2 = g.contest(Cc, q.qid, clk())["id"]
check("Next waits while votes are open", g.next(clk()), False)
check("close the votes", g.close_votes(clk()), 2)
check("decided with the votes so far (1 yes: approved; none: rejected)", (g.contests[c1]["state"], g.contests[c2]["state"]),
      ("approved", "rejected"))
check("no new contest after the host closed the votes", (g.contest(D, q.qid, clk())["why"], g.view_for(D)["result"]["contest"]["can"]),
      ("closed", False))
check("Next after closing", g.next(clk()), True)
check("closing outside a reveal does nothing", g.close_votes(clk()), 0)

# at most MAX_CONTESTS contests on one question
g, clk, pids, q = typed_round(5, ["1", "2", "3", "4", "5"])
E.MAX_CONTESTS, keep = 2, E.MAX_CONTESTS
got = [g.contest(p, q.qid, clk()).get("why", "ok") for p in pids[:3]]
E.MAX_CONTESTS = keep
check("contests per question are capped", got, ["ok", "ok", "limit"])

# a typed answer is checked when it arrives (the phone's thread), so the reveal only adds up points
g, clk, (A, B) = game(n=2)
q = E.Question(cid=9, nid=9, kind="type", html="Q", answer="Hyperkalemia", target="Hyperkalemia", full="F", q_pics=0, media=[], keys=[])
g.start([q], "normal", frozenset(), clk())
open_(g, clk)
g.answer(A, q.qid, {"text": "hyperkalaemia"}, clk() + 1)
g.answer(B, q.qid, {"text": "hypokalemia"}, clk() + 1)
check("checked on arrival", (g.answers[A].get("g0"), g.answers[B].get("g0")), ((1.0, None, None), (0.0, None, None)))
finish(g, clk)
check("the reveal uses it (and the opposite term is wrong)", (g.view_for(A)["result"]["verdict"], g.view_for(B)["result"]["verdict"]),
      ("right", "wrong"))

# "Type the key words": a hedge earns nothing for that key word, saying the opposite (even hedged) earns nothing at
# all, a longer word doesn't hide one
ans = "Decreased renal blood flow and GFR"
check("key words: right, hedged, opposite, inside a longer word, run together",
      [E.grade_words(t, ans) for t in ("decreased renal blood flow and gfr", "increased or decreased renal blood flow and gfr",
                                       "increased renal blood flow and GFR", "adrenal blood flow gfr decreased", "decreased renalbloodflow gfr",
                                       "kidney or renal blood flow decreased gfr")],
      [(5, 5), (0, 5), (0, 5), (4, 5), (5, 5), (4, 5)])
check("key words: both directions in the answer are fine", E.grade_words("increased preload, decreased afterload",
                                                                        "Increased preload and decreased afterload"), (4, 4))

# a whole round: the flow typed the other way round is wrong on the phone (it was Correct +1,000), and a wrong item in
# a list of numbered names costs only that item
for ans, front, typed, want in (
        ("Right-to-left shunt", "Shunt direction in tetralogy of Fallot?", ("right to left shunt", "left to right shunt", "R->L shunt"),
         (("right", None), ("wrong", None), ("right", None))),
        ("IL-1, IL-6 and TNF-alpha", "Cytokines of fever?", ("IL-1, IL-6 and TNF-alpha", "IL-1, IL-8 and TNF-alpha", "IL-2"),
         (("right", None), ("partly", (2, 3)), ("wrong", None))),
        # a symmetric relation either way round stays right; a cause said the other way is not turned round
        ("HLA-B27 linked to ankylosing spondylitis", "Association?",
         ("ankylosing spondylitis linked to HLA-B27", "HLA-B27 linked to ankylosing spondylitis", "HLA-B27 linked to psoriasis"),
         (("right", None), ("right", None), ("partly", (3, 5)))),
        ("Hypokalemia due to vomiting", "Cause?", ("vomiting leading to hypokalemia", "vomiting due to hypokalemia", "hypokalemia due to vomiting"),
         (("partly", (2, 3)), ("wrong", None), ("right", None))),
        # a flow by its initials, typed with "from" or "->", the other way round is wrong; a fraction alone earns its
        # part; an order in time turned round is wrong
        ("Left ventricle to right ventricle", "Flow across a VSD?", ("from RV to LV", "LV -> RV", "RV -> LV"),
         (("wrong", None), ("right", None), ("wrong", None))),
        ("Visual acuity 20/200", "Legal blindness?", ("20/200", "acuity 20/200", "visual acuity 20/200"),
         (("partly", (1, 3)), ("partly", (2, 3)), ("right", None))),
        ("P wave before QRS complex", "Which comes first on the ECG?", ("QRS complex before P wave", "P wave before QRS complex", "P wave then QRS complex"),
         (("wrong", None), ("right", None), ("partly", (3, 4))))):
    g, clk, pids = game()
    kind = E.classify(ans, basic=True)
    q = E.Question(cid=9, nid=9, kind=kind, html="<p>" + front + "</p>", answer=ans, target=ans, full="F", q_pics=0, media=[],
                   keys=E.key_words(ans) if kind == "words" else [])
    g.start([q], "normal", KNOWN, clk())
    open_(g, clk)
    for pid, t in zip(pids, typed):
        g.answer(pid, q.qid, {"text": t}, clk() + 1)
    finish(g, clk)
    got = []
    for pid in pids:
        r = g.view_for(pid)["result"]
        got.append((r["verdict"], (r["matched"], r["keys"]) if r["verdict"] == "partly" else None))
    check(f"a whole round: {ans}", tuple(got), want)

# removed: the device, the address (a private tab) and the name stay out; Approve lets the host decide
g = E.Game(seed=1, party="p")
r = g.join("Dee", "d" * 32, addr="10.0.0.9")
g.join("Ann", "a" * 32, addr="10.0.0.2")
g.remove(r["pid"])
check("removed: same device, new device from that address, same name elsewhere",
      [g.join(n, d, addr=a).get("why") for n, d, a in (("Dee", "d" * 32, "10.0.0.7"), ("Troll", "e" * 32, "10.0.0.9"),
                                                       ("DEE", "f" * 32, "10.0.0.3"))], ["removed", "removed", "name_taken"])
check("another address and name still join", g.join("Bea", "b" * 32, addr="10.0.0.3")["ok"], True)
g.set_approve(True)
check("with Approve on, the address may ask", g.join("Zed", "c" * 32, addr="10.0.0.9").get("pending"), True)

# the chosen game's cap holds while the cards are read
g = E.Game(seed=1, party="p")
for i in range(8):
    g.join(f"P{i}", f"{i:032x}")
check("prepare with the arena's cap", g.prepare(8), True)
check("a 9th can't join while the cards are read", g.join("Late", "f" * 32).get("why"), "full")
g.unprepare()
check("back in the lobby, they can", g.join("Late", "f" * 32)["ok"], True)
check("prepare refuses when already over the cap", g.prepare(8), False)
g = E.Game(seed=1, party="p", approve=True)
pend = [g.join(f"P{i}", f"{i:032x}")["pid"] for i in range(3)]
for p in pend[:2]:
    g.approve_player(p)
g.prepare(2)
check("approving past the cap while the cards are read is refused", g.approve_player(pend[2]), False)

# ====================================================================== protocol
check("parse guess", PP.parse_answer({"q": 3, "guess": "KIDNEY"}), {"q": 3, "payload": {"guess": "KIDNEY"}})
check("parse pair", PP.parse_answer({"q": 3, "pair": [1, 40]}), {"q": 3, "payload": {"pair": [1, 40]}})
check("parse score", PP.parse_answer({"q": 3, "score": 120, "runs": 2}), {"q": 3, "payload": {"score": 120, "runs": 2}})
check("parse dir", PP.parse_answer({"q": 3, "dir": "u"}), {"q": 3, "payload": {"dir": "u"}})
check("parse junk", [PP.parse_answer(x) for x in ({"q": 3, "pair": [1]}, {"q": 3, "pair": [1, 99]}, {"q": 3, "score": -1},
                                                  {"q": 3, "score": True}, {"q": 3, "dir": "up"}, {"q": 3, "guess": "x" * 21})], [None] * 6)
check("parse contest", (PP.parse_contest({"q": 4}), PP.parse_contest({"q": "4"})), ({"q": 4}, None))
check("parse vote", (PP.parse_vote({"c": 2, "yes": True}), PP.parse_vote({"c": 2, "yes": 1})), ({"c": 2, "yes": True}, None))
for f in ("party_games.py", "party_answers.py", "web/party/arcade.js", "tests/test_party_games.py", "tests/test_party_answers.py"):
    path = os.path.join(ROOT, f)
    if os.path.exists(path):
        txt = open(path, encoding="utf-8").read()
        check(f"{f}: no em or en dash", (chr(0x2014) in txt, chr(0x2013) in txt), (False, False))

print(f"{count - fails}/{count} passed" + (f", {fails} FAILED" if fails else ""))
sys.exit(1 if fails else 0)
