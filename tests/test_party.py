"""Party mode's engine and rules, without Anki or a network: python3 -I tests/test_party.py

party_engine.py (questions, answer checks, scoring, nicknames, the Game state machine and what each phone
receives), party_proto.py (request checks, the room code, parsing, thin-deck text) and file-level guards
(no schedule-changing calls, no em dashes, the phone page's colour tokens match the Phone remote's).
"""
import importlib.util
import json
import os
import random
import re
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# celebrate.py's Anki imports are names used later only: stub them like test_clozle.py does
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


P = load("phone_proto")
load("celebrate")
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


C = E.Candidate


def cloze(cid, nid, text, ord_=0, recent=False, notetype="Cloze", extra=""):
    return C(cid, nid, ord_, "cloze", notetype, [text, extra], 0, recent)


def basic(cid, nid, front, back, recent=False, notetype="Basic"):
    return C(cid, nid, 0, "basic", notetype, [front, back], 0, recent)


# ====================================================================== norm and compact
check("norm case", E.norm("KIDNEY"), "kidney")
check("norm accents", E.norm("Ménière"), "meniere")
check("norm apostrophe", E.norm("Crohn's disease"), "crohns disease")
check("norm Japanese marks kept", E.norm("が"), "が")
check("norm Japanese stays", E.norm("がぎぐ"), "がぎぐ")
check("norm Greek", E.norm("β-blocker"), "beta blocker")
check("norm Greek micro sign", E.compact("5 µg"), "5mug")
check("norm ampersand", E.norm("salt & pepper"), "salt and pepper")
check("norm hyphen", E.norm("beta-blocker"), "beta blocker")
check("compact joins", (E.compact("beta-blocker"), E.compact("beta blocker"), E.compact("Betablocker")),
      ("betablocker",) * 3)
check("norm number words", E.norm("Three"), "3")
check("norm number words in a phrase", E.norm("twelve cranial nerves"), "12 cranial nerves")
check("norm article", E.norm("The liver"), "liver")
check("norm article only word kept", E.norm("the"), "the")
check("norm decimal kept", E.norm("3.5 mg"), "3.5 mg")
check("norm fraction kept", E.norm("1/2"), "1/2")
check("norm time kept", E.norm("10:30"), "10:30")
check("norm thousands", E.norm("1,000 mg"), "1000 mg")
check("norm trailing dot", E.norm("kidney."), "kidney")
check("norm sentence dot not between digits", E.norm("It is 5. Then"), "it is 5 then")

# ====================================================================== close_enough
ce = E.close_enough
check("exact", ce("kidney", "kidney"), 1.0)
check("case and spaces", ce("  KIDNEY ", "kidney"), 1.0)
check("empty typed", ce("   ", "kidney"), 0.0)
check("4 letters: no typo", ce("lunk", "lung"), 0.0)
check("4 letters exact", ce("Lung", "lung"), 1.0)
check("5 letters: 1 typo", ce("livr", "liver"), 1.0)
check("5 letters: 2 typos", ce("lvr", "liver"), 0.0)
check("7 letters: 1 typo", ce("abdomin", "abdomen"), 1.0)
check("7 letters: 2 typos", ce("abdomon", "abdomen") + ce("abdmin", "abdomen"), 1.0 + 0.0)
check("8 letters: 2 typos", ce("pankrease", "pancreas"), 1.0)
check("8 letters: 3 typos", ce("pankreasse", "pancreas"), 0.0)
check("11 letters: 2 typos", ce("angiotensen", "angiotensin") + ce("angiotesnen", "angiotensin"), 2.0)
check("11 letters: 3 typos", ce("angeotesnen", "angiotensin"), 0.0)
check("12 letters: 3 typos", ce("hipothalamos", "hypothalamus"), 1.0)
check("12 letters: 4 typos", ce("hipothalamoz", "hypothalamus") * 0 + ce("hipotalamoz", "hypothalamus"), 0.0)
check("first letter must match", ce("sidney", "kidney"), 0.0)
check("adjacent swap is 1", ce("kindey", "kidney"), 1.0)
check("osa swap", E.osa("ab", "ba", 3), 1)
check("osa early exit", E.osa("aaaaaaaa", "bbbbbbbb", 2), 3)
check("numbers exact", ce("1946", "1945"), 0.0)
check("numbers right", ce("1945", "1945"), 1.0)
check("numbers inside words exact", ce("vitamin b13", "vitamin B12"), 0.0)
check("number word typed", ce("three", "3"), 1.0)
KNOWN = frozenset({"ileum", "ilium", "affect", "effect", "kidney", "kidneys"})
check("real-word guard ileum/ilium", ce("ileum", "ilium", KNOWN), 0.0)
check("without the word list a typo passes", ce("kidnee", "kidney"), 1.0)
check("ileum/ilium even without the word list (a contrast pair)", ce("ileum", "ilium"), 0.0)
check("affect for effect", ce("affect", "effect", KNOWN), 0.0)
check("plural not caught by the guard", ce("kidneys", "kidney", KNOWN), 1.0)
check("alternatives with /", (ce("adrenaline", "epinephrine/adrenaline"), ce("epinephrine", "epinephrine/adrenaline")),
      (1.0, 1.0))
check("A; B is a list, not alternatives", (ce("ACE inhibitor", "ACE inhibitor; ARB"),
                                            E.grade_typed("ACE inhibitor", "ACE inhibitor; ARB")[0]), (0.0, 0.5))
check("no split between digits", E.accepted("1/2"), ["1/2"])
check("short side doesn't split", E.accepted("Na+/K+"), ["Na+/K+"])
check("optional brackets", ce("vitamin k", "Vitamin K (+ PCC)"), 1.0)
check("with brackets too", ce("vitamin k pcc", "Vitamin K (+ PCC)"), 1.0)
check("accents typed or not", ce("meniere", "Ménière"), 1.0)
check("greek typed out", ce("beta blocker", "β-blocker"), 1.0)
check("article ignored", ce("the spleen", "Spleen"), 1.0)
check("typo budget table", [E.typo_budget(n) for n in (1, 4, 5, 7, 8, 11, 12, 15, 16, 30)], [0, 0, 1, 1, 2, 2, 2, 2, 3, 3])

# ====================================================================== key words
check("small words out", E.key_words("the loop of Henle reabsorbs sodium"), ["loop", "henle", "reabsorbs", "sodium"])
check("short words out, numbers kept", E.key_words("it is at 5 mg in an hour"), ["5", "hour"])
gw = E.grade_words
check("partial", gw("loop of henle sodium", "the loop of Henle reabsorbs sodium"), (3, 4))
check("order free", gw("sodium henle loop reabsorbs", "the loop of Henle reabsorbs sodium"), (4, 4))
check("typos per word", gw("lop henle reabsorb sodim", "the loop of Henle reabsorbs sodium"), (3, 4))
check("run together", gw("betablocker heartfailure", "beta blocker for heart failure"), (4, 4))
check("each typed word once", gw("kidney", "kidney and kidneys work together"), (1, 4))
spam = " ".join(["zz"] * 13) + " loop henle reabsorbs sodium"
check("spam cap", gw(spam, "the loop of Henle reabsorbs sodium"), (0, 4))
check("nothing typed", gw("", "the loop of Henle reabsorbs sodium"), (0, 4))

# ====================================================================== classification
check("1 word", E.classify("kidney"), "type")
check("3 words", E.classify("loop of Henle"), "type")
check("4 words", E.classify("loop of Henle reabsorbs"), "words")
check("5 words one key word", E.classify("it is in the liver"), "type")
check("8 words", E.classify("alpha bravo charlie delta echo foxtrot golf hotel"), "words")
check("a quantity with its label or unit is checked whole", [E.classify(a) for a in (
    "12-20 breaths/min", "12 to 20 breaths per minute", "LDL <70 mg/dL", "Increased by more than 50%", "Magnesium 2 g IV",
    "MI within 6 months", "Decreased renal blood flow and GFR", "Two to three weeks after the infection")],
      ["type"] * 6 + ["words"] * 2)
check("9 words", E.classify("a b c d e f g h i".replace(" ", "x ") + "x"), "long")
check("badges", [E.BADGES[k] for k in E.KINDS], ["Type the answer", "Type the key words", "Pick one", "True or false",
                                                 "Clozle race", "Match race", "Arcade battle", "Snake arena"])

# ====================================================================== the opposite, a wrong number, names in a real party
# saying the opposite of a key word earns nothing at all, even hedged; so does a number the card doesn't have
check("key words: the opposite is all wrong", [gw(t, a) for t, a in (
    ("upper motor neuron lesion", "Lower motor neuron lesion"), ("left shift of the curve", "Right shift of the curve"),
    ("vasodilation of efferent arteriole", "Vasoconstriction of efferent arteriole"),
    ("stimulates the Na-K-2Cl cotransporter", "Inhibits the Na-K-2Cl cotransporter"),
    ("hypokalemia and metabolic acidosis", "Hyperkalemia and metabolic acidosis"),
    ("lower or upper motor neuron lesion", "Lower motor neuron lesion"),
    ("increased GFR by 50% in renal failure", "GFR decreased by 50% in renal failure"))],
    [(0, 4), (0, 3), (0, 3), (0, 3), (0, 3), (0, 4), (0, 5)])
check("key words: a wrong number is all wrong, the right one isn't", (
    gw("GFR decreased by 30% in renal failure", "GFR decreased by 50% in renal failure"),
    gw("GFR decreased by 50% in renal failure", "GFR decreased by 50% in renal failure"),
    gw("decreased by 50%", "GFR decreased by 50% in renal failure")), ((0, 5), (5, 5), (2, 5)))
check("key words: right and part right still earn", (gw("lower motor neuron lesion", "Lower motor neuron lesion"),
                                                     gw("right shift", "Right shift of the curve")), ((4, 4), (2, 3)))
# the answer's own words with the directions swapped, a numbered name with another number: all wrong
check("key words: swapped directions and another type are all wrong", [gw(t, a) for t, a in (
    ("decreased preload, increased afterload", "Increased preload and decreased afterload"),
    ("preload increased and afterload decreased", "Increased preload and decreased afterload"),
    ("increased preload", "Increased preload and decreased afterload"),
    ("increased afterload", "Increased preload and decreased afterload"),
    ("dilation of efferent arteriole", "Vasoconstriction of efferent arteriole"),
    ("type 1 diabetes and obesity", "Type 2 diabetes and obesity"))], [(0, 4), (4, 4), (2, 4), (0, 4), (0, 3), (0, 4)])
check("the same type in other numerals is right", ce("type II diabetes and obesity", "Type 2 diabetes and obesity"), 1.0)
# (a wrong numbered item in a list of them costs that item: "IL-8" is wrong, "TNF-alpha from macrophages" right)
check("a numbered name the answer has, among others", (gw("IL-1 and TNF-alpha from macrophages", "IL-1, IL-6 and TNF-alpha from macrophages"),
                                                       gw("IL-8 and TNF-alpha from macrophages", "IL-1, IL-6 and TNF-alpha from macrophages")),
      ((4, 5), (1, 3)))
check("the question's words", sorted(E.question_words('<p>Nephrotic-range <b>proteinuria</b>?</p> <span class="blank"></span>')),
      ["nephrotic", "proteinuria", "range"])
check("a phrase's quantity or words alone: part of it", (E.grade_typed("3 months", "Anticoagulate for 3 months"),
                                                       E.grade_typed("anticoagulate", "Anticoagulate for 3 months"),
                                                       E.grade_typed("500 mg", "Amoxicillin 500 mg")),
      ((0.5, 1, 2), (0.5, 1, 2), (0.0, None, None)))
WORDS = frozenset(w.strip() for w in open(os.path.join(ROOT, "web", "data", "words.txt"), encoding="utf-8") if w.strip())
V = E.vocabulary(WORDS, {"cushing": 3, "addison": 1, "syndrome": 4})
check("vocabulary keeps the English list apart", ("cushing" in V, "cushing" in V.english, len(V.english) == len(WORDS),
                                                 E.english_of(V), E.english_of(frozenset(V)), E.english_of(V, frozenset({"x"}))),
      (True, False, True, V.english, None, frozenset({"x"})))
check("no word list: the whole set decides names", (E.vocabulary(set(), {"kidney": 1}).english,
                                                    ce("Kidney", "Kidney disease", E.vocabulary(set(), {"kidney": 1}))), (None, 0.0))
# through a real party's Game: Game.start takes the Vocabulary party_cards.prepare builds
gv = E.Game(seed=1, party="pv")
gv.join("Ann", "a" * 32)
PAIRS = (("Cushing", "Cushing syndrome", 1.0), ("Addison", "Addison disease", 1.0), ("Kidney", "Kidney disease", 0.0),
         ("Mitral valve", "Mitral", 1.0), ("2-3", "INR 2-3", 1.0), ("three times a day", "TID", 1.0),
         ("vitamin B1", "Thiamine (vitamin B1)", 1.0), ("upper motor neuron lesion", "Lower motor neuron lesion", 0.0),
         ("20-30 breaths/min", "12-20 breaths/min", 0.0), ("12-20", "12-20 breaths/min", 1.0),
         ("increased renal blood flow and GFR", "Decreased renal blood flow and GFR", 0.0))
gq = []
for i, (_t, a, _w) in enumerate(PAIRS):
    kind = E.classify(a, basic=True)
    gq.append(E.Question(cid=900 + i, nid=900 + i, kind=kind, html="Q", hint="", q_pics=0, media=[], full="F", answer=a,
                         target=a, keys=E.key_words(a) if kind == "words" else []))
gv.start(gq, "normal", E.vocabulary(WORDS, E.doc_freq([basic(900 + i, 900 + i, "Q?", a) for i, (_t, a, _w) in enumerate(PAIRS)])),
         0.0)
check("a real party grades them like a person", [gv._grade(q, {"text": t})[0] for q, (t, _a, _w) in zip(gq, PAIRS)],
      [w for _t, _a, w in PAIRS])
# the question's own words: "Proteinuria" is the question's subject when it asks about proteinuria
QS = (("Nephrotic-range proteinuria?", "Proteinuria >3.5 g/day", ((">3.5 g/day", 1.0), ("more than 3.5 g per day", 1.0),
                                                                  (">3 g/day", 0.0), ("hematuria >3.5 g/day", 0.0))),
      ("Normal adult respiratory rate?", "12-20 breaths/min", (("12-20/min", 1.0), ("12-20 per minute", 1.0), ("20-30/min", 0.0))),
      ("How long to anticoagulate after a provoked DVT?", "Anticoagulate for 3 months", (("3 months", 1.0), ("6 months", 0.0))),
      ("Management of a provoked DVT?", "Anticoagulate for 3 months", (("3 months", 0.5),)),
      ("Torsades treatment?", "Magnesium 2 g IV", (("magnesium 2 g", 1.0), ("2 g", 0.5), ("potassium 2 g", 0.0))),
      ("Effect of X on the heart?", "Increased preload and decreased afterload",
       (("decreased preload, increased afterload", 0.0), ("preload up, afterload down", 1.0), ("increased preload", 0.5))))
gw2 = E.Game(seed=1, party="pq")
gw2.join("Ann", "b" * 32)
qq = []
for i, (front, a, _rows) in enumerate(QS):
    kind = E.classify(a, basic=True)
    qq.append(E.Question(cid=950 + i, nid=950 + i, kind=kind, html="<p>" + front + "</p>", hint="", q_pics=0, media=[], full="F",
                         answer=a, target=a, keys=E.key_words(a) if kind == "words" else []))
gw2.start(qq, "normal", E.vocabulary(WORDS, E.doc_freq([basic(950 + i, 950 + i, f, a) for i, (f, a, _r) in enumerate(QS)])), 0.0)
check("a real party reads the question", [[round(gw2._grade(q, {"text": t})[0], 3) for t, _w in rows] for q, (_f, _a, rows) in zip(qq, QS)],
      [[w for _t, w in rows] for _f, _a, rows in QS])

# a flow or an order the other way round is wrong, whatever the words ("left to right shunt" for "Right-to-left
# shunt" was Correct +1,000); symmetric pairs have no order
check("key words: a flow the other way round is all wrong", [gw(t, a) for t, a in (
    ("left to right shunt", "Right-to-left shunt"), ("L->R shunt", "Right-to-left shunt"), ("shunt from left to right", "Right-to-left shunt"),
    ("right to left shunt", "Right-to-left shunt"), ("R to L shunt", "Right-to-left shunt"), ("shunt from right to left", "Right-to-left shunt"),
    ("low to high concentration", "High to low concentration"), ("pulmonary artery to aorta", "Aorta to pulmonary artery"),
    ("shifts potassium out of cells", "Shifts potassium into cells"), ("converts DHT to testosterone", "Converts testosterone to DHT"),
    ("amiodarone and warfarin interaction", "Warfarin and amiodarone interaction"))],
    [(0, 3), (0, 3), (0, 3), (3, 3), (1, 3), (3, 3), (0, 3), (0, 3), (0, 3), (0, 3), (3, 3)])
check("a flow the other way round, typed", [E.grade_typed(t, a)[0] for t, a in (
    ("conversion of T3 to T4", "Conversion of T4 to T3"), ("AV node to SA node", "SA node to AV node"), ("right-to-left", "Left-to-right"),
    ("angiotensin II to angiotensin I", "Angiotensin I to angiotensin II"), ("from the SA node to the AV node", "SA node to AV node"),
    ("10 mg to 5 mg", "5 mg to 10 mg"))], [0.0, 0.0, 0.0, 0.0, 1.0, 1.0])
# a list of numbered names, item by item: a wrong one costs itself; a wrong number on a thing is still all wrong
check("key words: a wrong numbered item costs that item", [gw(t, a) for t, a in (
    ("IL-1, IL-8 and TNF-alpha", "IL-1, IL-6 and TNF-alpha"), ("IL1, IL8 and TNF-alpha", "IL-1, IL-6 and TNF-alpha"),
    ("IL1 and IL6", "IL-1, IL-6 and TNF-alpha"), ("IL-2", "IL-1, IL-6 and TNF-alpha"), ("factor VIII and factor X", "Factor VIII and factor IX"),
    ("type 1 diabetes and obesity", "Type 2 diabetes and obesity"), ("GFR decreased by 30% in renal failure", "GFR decreased by 50% in renal failure"))],
    [(2, 3), (2, 3), (2, 4), (0, 4), (1, 2), (0, 4), (0, 5)])
check("numbered names", [E.A.numbered_name(x) for x in ("IL-6", "CD4", "Factor VIII", "COX-2", "Type 2 diabetes", "TNF-alpha", "<200 mg")],
      ["il#", "cd#", "factor#", "cox#", "", "", ""])
# a proportion written any way, and a verb that only says it is given
check("proportions and given", [E.grade_typed(t, a)[0] for t, a in (
    ("1 in 4", "25%"), ("one in four", "25%"), ("1/4", "25%"), ("a quarter", "25%"), ("0.25", "25%"), ("1 in 2", "25%"), ("1 in 3", "33%"),
    ("7 days", "Treat for 7 days"), ("7 days of treatment", "Treat for 7 days"), ("treat", "Treat for 7 days"), ("5 days", "Treat for 7 days"))],
    [1.0] * 5 + [0.0, 1.0, 1.0, 1.0, 0.0, 0.0])
# a relation either way round, or a cause said the other way, is no flow turned round (round 3 first read
# "HLA-B27 linked to ankylosing spondylitis" and "Hypokalemia due to vomiting" as flows); a cause turned round is
check("key words: relations and causes either way round", [gw(t, a) for t, a in (
    ("ankylosing spondylitis linked to HLA-B27", "HLA-B27 linked to ankylosing spondylitis"),
    ("specificity equal to sensitivity", "Sensitivity equal to specificity"),
    ("connects the aorta to the pulmonary artery", "Connects the pulmonary artery to the aorta"),
    ("differentiates ulcerative colitis from Crohn disease", "Differentiates Crohn disease from ulcerative colitis"),
    ("vomiting leading to hypokalemia", "Hypokalemia due to vomiting"), ("hypokalemia leading to vomiting", "Hypokalemia due to vomiting"),
    ("arrhythmia secondary to hyperkalemia", "Hyperkalemia leads to arrhythmia"), ("hyperkalemia secondary to arrhythmia", "Hyperkalemia leads to arrhythmia"))],
    [(5, 5), (3, 3), (4, 4), (5, 5), (2, 3), (0, 3), (2, 3), (0, 3)])
# key words take a proportion however it is written, and a verb that only says a quantity is given is no key word
check("key words: proportions and given", [gw(t, a) for t, a in (
    ("1 in 4 risk per child", "25% risk for each child"), ("one in four for each child", "25% risk for each child"),
    ("0.25 risk for each child", "25% risk for each child"), ("0.5 risk for each child", "25% risk for each child"),
    ("a third chance for each child", "25% risk for each child"),
    ("doxycycline for 7 days", "Treat with doxycycline for 7 days"), ("7 days", "Treat with doxycycline for 7 days"),
    ("treat", "Treat with doxycycline for 7 days"), ("doxycycline for 10 days", "Treat with doxycycline for 7 days"),
    ("metformin for 48 hours", "Stop metformin for 48 hours"))],
    [(3, 3), (2, 3), (3, 3), (0, 3), (0, 3), (3, 3), (2, 3), (0, 3), (0, 3), (3, 4)])
# the round 3 cards through a real party's Game, with their questions
QS3 = (("Shunt direction in tetralogy of Fallot?", "Right-to-left shunt",
        (("left to right shunt", 0.0), ("right to left shunt", 1.0), ("R->L shunt", 1.0), ("L to R shunt", 0.0), ("right to left", 0.667))),
       ("Inheritance risk for each child?", "25% risk for each child",
        (("1 in 4 chance for each child", 1.0), ("one in four chance for each child", 1.0), ("1 in 2 chance for each child", 0.0))),
       ("Cytokines of fever?", "IL-1, IL-6 and TNF-alpha", (("IL-1, IL-8 and TNF-alpha", 0.667), ("IL-1, IL-6 and TNF-alpha", 1.0))),
       ("Duration?", "Treat for 7 days", (("7 days", 1.0), ("treat", 0.0))),
       ("Risk factors?", "Type 2 diabetes and obesity", (("type 1 diabetes and obesity", 0.0),)))
gw3 = E.Game(seed=1, party="p3")
gw3.join("Ann", "c" * 32)
q3 = []
for i, (front, a, _rows) in enumerate(QS3):
    kind = E.classify(a, basic=True)
    q3.append(E.Question(cid=970 + i, nid=970 + i, kind=kind, html="<p>" + front + "</p>", hint="", q_pics=0, media=[], full="F",
                         answer=a, target=a, keys=E.key_words(a) if kind == "words" else []))
gw3.start(q3, "normal", E.vocabulary(WORDS, E.doc_freq([basic(970 + i, 970 + i, f, a) for i, (f, a, _r) in enumerate(QS3)])), 0.0)
check("a real party: flows, proportions, numbered items, given", [[round(gw3._grade(q, {"text": t})[0], 3) for t, _w in rows]
                                                                 for q, (_f, _a, rows) in zip(q3, QS3)],
      [[w for _t, w in rows] for _f, _a, rows in QS3])

# round 3's second pass: a side by its initials, typed with "from" or "->" (the first fix made these right), a
# side named "X of Y", an order in time; a fraction in a phrase keeps its key word ("20/200" for "Visual acuity
# 20/200" lost its part), and a murmur's "1/2" is no "3/6"; a list of numbered names in roman numerals
check("key words: flows by initials, X of Y, order in time", [gw(t, a) for t, a in (
    ("from RV to LV", "Left ventricle to right ventricle"), ("RV -> LV", "From left ventricle to right ventricle"),
    ("from the left ventricle to the right ventricle", "Left ventricle to right ventricle"), ("from PA to aorta", "Aorta to pulmonary artery"),
    ("bundle of His to AV node", "AV node to bundle of His"), ("QRS complex before P wave", "P wave before QRS complex"),
    ("P wave before QRS complex", "P wave before QRS complex"), ("3 Na in and 2 K out", "3 Na out and 2 K in"),
    ("left-right shunt", "Right-to-left shunt"), ("right to left, not left to right", "Right-to-left shunt"),
    ("nose to finger test", "Finger-to-nose test"))],
    [(0, 3), (0, 3), (3, 3), (0, 3), (0, 3), (0, 4), (4, 4), (0, 2), (0, 3), (2, 3), (3, 3)])
check("key words: fractions in a phrase", [gw(t, a) for t, a in (
    ("20/200", "Visual acuity 20/200"), ("acuity 20/200", "Visual acuity 20/200"), ("20/200", "Best corrected acuity 20/200"),
    ("3/6 holosystolic murmur", "Grade 3/6 holosystolic murmur"), ("holosystolic murmur, grade 3 out of 6", "Grade 3/6 holosystolic murmur"),
    ("grade 1/2 holosystolic murmur", "Grade 3/6 holosystolic murmur"), ("4/5", "Right arm strength 4/5"),
    ("right arm strength 4 out of 5", "Right arm strength 4/5"), ("25% chance per child", "One in four chance for each child"),
    ("1 in 2 chance per child", "One in four chance for each child"))],
    [(1, 3), (2, 3), (1, 4), (3, 4), (4, 4), (0, 4), (1, 4), (4, 4), (4, 4), (0, 4)])
check("key words: numbered names in roman numerals", [gw(t, a) for t, a in (
    ("factors II, VII, IX and XI", "Factors II, VII, IX and X"), ("factors II, VII, VIII and X", "Factors II, VII, IX and X"),
    ("factors VIII and X", "Factor VIII and factor IX"))],
    [(3, 4), (3, 4), (1, 2)])
QS4 = (("Flow across a VSD?", "Left ventricle to right ventricle",
        (("from RV to LV", 0.0), ("RV to LV", 0.0), ("LV to RV", 1.0), ("from the left ventricle to the right ventricle", 1.0))),
       ("Flow through a PDA in a newborn?", "Aorta to pulmonary artery", (("from PA to aorta", 0.0), ("aorta to PA", 1.0))),
       ("Path of the impulse?", "AV node to bundle of His", (("bundle of His to AV node", 0.0), ("AV node to bundle of His", 1.0))),
       ("Which comes first on the ECG?", "P wave before QRS complex", (("QRS complex before P wave", 0.0), ("QRS complex after P wave", 0.75))),
       ("Legal blindness?", "Visual acuity 20/200", (("20/200", 0.333), ("acuity 20/200", 0.667), ("visual acuity 20/200", 1.0))),
       ("Murmur of this VSD?", "Grade 3/6 holosystolic murmur",
        (("holosystolic murmur, grade 3 out of 6", 1.0), ("grade 2/6 holosystolic murmur", 0.0), ("grade 1/2 holosystolic murmur", 0.0))),
       ("Vitamin K dependent clotting factors?", "Factors II, VII, IX and X",
        (("factors 2, 7, 9 and 10", 1.0), ("II, VII, IX, X", 1.0), ("factors II, VII, IX and XI", 0.75))))
gw4 = E.Game(seed=1, party="p4")
gw4.join("Ann", "d" * 32)
q4 = []
for i, (front, a, _rows) in enumerate(QS4):
    kind = E.classify(a, basic=True)
    q4.append(E.Question(cid=980 + i, nid=980 + i, kind=kind, html="<p>" + front + "</p>", hint="", q_pics=0, media=[], full="F",
                         answer=a, target=a, keys=E.key_words(a) if kind == "words" else []))
gw4.start(q4, "normal", E.vocabulary(WORDS, E.doc_freq([basic(980 + i, 980 + i, f, a) for i, (f, a, _r) in enumerate(QS4)])), 0.0)
check("a real party: initials, X of Y, order in time, fractions, roman lists", [[round(gw4._grade(q, {"text": t})[0], 3) for t, _w in rows]
                                                                               for q, (_f, _a, rows) in zip(q4, QS4)],
      [[w for _t, w in rows] for _f, _a, rows in QS4])

# ====================================================================== key terms
DICT = frozenset("""the enzyme that breaks down starch in mouth is called war ended after many important years of fighting
and are both made same quiet place every year infections like this most often caused by hospital first drug second act on
receptors main step here with rest fluids for days""".split())
txt = "the enzyme that breaks down starch in the mouth is called amylase"
span = E.key_term(txt, DICT, {})
check("non-dictionary word wins", txt[span[0]:span[1]] if span else None, "amylase")
txt = "the war ended in 1945 after many important years of fighting"
span = E.key_term(txt, DICT, {})
check("a number wins over generic words", txt[span[0]:span[1]] if span else None, "1945")
txt = "fooxa and barxa are both made in the same quiet place every year"
check("a tie gives none", E.key_term(txt, DICT, {}), None)
txt = "infections like this are most often caused by Staphylococcus aureus in the hospital"
span = E.key_term(txt, DICT, {})
check("adjacent specialist words join", txt[span[0]:span[1]] if span else None, "Staphylococcus aureus")
txt = "the first drug is zolpidem and it is associated with the quiet place"
span = E.key_term(txt, DICT, {})
check("generic list demotes", txt[span[0]:span[1]] if span else None, "zolpidem")
txt = "the first drug zolpidem is made in the same quiet place every year"
check("common in this deck: less specific", E.key_term(txt, DICT, {"zolpidem": 1}) is not None, True)
check("nothing to blank", E.key_term("the war ended after many years of the fighting", DICT, {}), None)

# ====================================================================== cards to questions
q, why = E.make_question(cloze(1, 10, "The {{c1::kidney::organ}} filters blood; kidneys make urine."))
check("cloze ok", (why, q.kind, q.badge), ("", "type", "Type the answer"))
check("cloze blank with hint", '<span class="blank" data-w="8">organ</span>' in q.html, True)
check("masking: stem forms elsewhere", "… make urine" in q.html and "kidneys" not in q.html, True)
check("answer and target", (q.answer, q.target), ("kidney", "kidney"))
check("full shows every deletion", q.full, 'The <span class="ans">kidney</span> filters blood; kidneys make urine.')
check("other deletions are context",
      E.make_question(cloze(2, 11, "{{c1::Insulin}} is made by {{c2::beta cells}} in the pancreas.", ord_=1))[0].html,
      'Insulin is made by <span class="blank" data-w="12"></span> in the pancreas.')
q, _ = E.make_question(cloze(3, 12, "The {{c1::<b>thyroid</b>}} <script>alert(1)</script><img src=x onerror=alert(1)> sits in the neck."))
check("sanitised: no script, no onerror", ("script" in q.html, "onerror" in q.html, "alert" in q.html), (False, False, False))
check("pictures by index only", ('data-i="0"' in q.html, 'src=' in q.html), (False, False))
q, _ = E.make_question(cloze(4, 13, 'The <img src="heart.png"> pumps {{c1::blood}} round the body.'))
check("picture by index", ('<img data-i="0"' in q.html, q.media, q.q_pics), (True, ["heart.png"], 1))
check("blank width rounds up", [re.search(r'data-w="(\d+)"', E._blank(x, "")).group(1) for x in ("ab", "abcde", "a" * 9, "a" * 40)],
      ["4", "8", "12", "16"])
q, why = E.make_question(cloze(5, 14, "The {{c1::loop of Henle reabsorbs sodium}} in the kidney."))
check("phrase: key words", (q.kind, q.badge, q.keys), ("words", "Type the key words", ["loop", "henle", "reabsorbs", "sodium"]))
q, why = E.make_question(cloze(6, 15, "Toxic shock: {{c1::toxins that are made by zolpidemia growing in the same quiet place every year}}."),
                         DICT | {"toxins", "growing", "toxic", "shock"}, {})
check("long with a key term", (q.kind, q.key_term, q.target), ("type", True, "zolpidemia"))
check("key term: context highlight", '<span class="ctx">toxins that are made by <span class="blank"' in q.html, True)
q, why = E.make_question(cloze(7, 16, "Rule: {{c1::the war ended after many years of the fighting and the quiet}}."), DICT, {})
check("long without a key term is Pick one", (q.kind, q.badge), ("pick", "Pick one"))
q, why = E.make_question(basic(8, 17, "Capital of France?", "Paris"))
check("basic", (why, q.kind, q.answer, q.html, q.full), ("", "type", "Paris", "Capital of France?",
                                                      'Capital of France?<p class="claimline"><span class="ans">Paris</span></p>'))
q, why = E.make_question(basic(9, 18, "Explain it", "one two three four five six seven eight nine ten words here"))
check("basic long is Pick one", q.kind, "pick")

# skips
mq = E.make_question
check("skip io notetype", mq(cloze(20, 30, "{{c1::x}} y z", notetype="Image Occlusion"))[1], "io")
check("skip io markup", mq(cloze(21, 31, "{{c1::image-occlusion:rect:left=.1:top=.2}}"))[1], "io")
q, why = mq(cloze(22, 32, '<img src="a.png"> {{c1::heart}}'))
check("picture with a blank plays as a picture question", (why, q.kind, q.q_pics, "Fill in the blank" in q.html), ("", "type", 1, True))
check("no picture and no words is still skipped", mq(cloze(32, 42, '<br> {{c1::heart}}'))[1], "picture_only")
check("skip picture answer", mq(cloze(23, 33, 'The organ is {{c1::<img src="a.png">}} here.'))[1], "picture_answer")
q, why = mq(cloze(24, 34, "{{c1::red}} and {{c1::blue}} make purple"))
check("the same number twice is one question with two blanks", (why, q.kind, q.answer, q.html.count('class="blank"'), q.multi),
      ("", "type", "red, blue", 2, True))
check("both blanks in any order", E.grade_typed("blue and red", q.target)[0], 1.0)
check("one of two blanks is half", E.grade_typed("red", q.target)[:1], (0.5,))
check("five blanks of one number: skipped", mq(cloze(33, 43, " ".join("{{c1::w%d}}" % i for i in range(5))))[1], "multi")
check("skip unclosed", mq(cloze(25, 35, "The {{c1::kidney filters"))[1], "broken")
check("skip missing deletion", mq(cloze(26, 36, "The {{c1::kidney}} filters", ord_=4))[1], "broken")
check("skip audio-only front", mq(basic(27, 37, "[sound:dog.mp3]", "dog"))[1], "audio_only")
q, why = mq(basic(28, 38, '<img src="dog.jpg">', "dog"))
check("a picture-only front asks what it shows", (why, q.q_pics, "What does the picture show?" in q.html), ("", 1, True))
check("skip picture-only back", mq(basic(29, 39, "What animal?", '<img src="dog.jpg">'))[1], "picture_answer")
q, why = mq(cloze(30, 40, ("word " * 140) + "{{c1::end}} " + ("tail " * 60)))
check("a very long cloze plays, cut around its blank", (why, q.long, len(E.P.plain(q.html)) < 460, 'class="blank"' in q.html),
      ("", True, True, True))
q, why = mq(basic(34, 44, "A 45-year-old man " + ("word " * 220) + "What is the diagnosis?", "Gout"))
check("a long vignette keeps its question", (why, q.long, q.html.rstrip().endswith("What is the diagnosis?")), ("", True, True))
check("odd input never raises", mq(C(31, 41, 0, "cloze", "Cloze", [], 3))[1], "broken")

# ====================================================================== picking
SHORT = ["kidney", "liver", "spleen", "heart", "lung", "brain", "stomach", "colon", "bladder", "uterus", "ovary",
         "thyroid", "adrenal", "pituitary", "pancreas", "gallbladder", "esophagus", "trachea", "larynx", "pharynx"]
cands = [cloze(100 + i, 1000 + i, f"The {{{{c1::{w}}}}} is an organ we study in week {i}.", recent=(i % 3 == 0))
         for i, w in enumerate(SHORT)]
cands.append(cloze(200, 1000, "The {{c2::kidney}} is a sibling card.", ord_=1))
qs, rep = E.pick(cands, 10, seed=7)
check("pick count", (len(qs), rep["usable"], rep["wanted"], rep["rounds"], rep["repeats"]), (10, 21, 10, 10, 0))
check("one card per note", len({q.nid for q in qs}), len(qs))
check("recent first", all(q.cid in {c.cid for c in cands if c.recent} for q in qs[:7]), True)
qs2, _ = E.pick(cands, 10, seed=7)
check("seeded: stable", [q.cid for q in qs], [q.cid for q in qs2])
qs3, _ = E.pick(cands, 21, seed=7, avoid={c.cid for c in cands[1:6]})
check("avoid goes last", {q.cid for q in qs3[-6:]} >= {c.cid for c in cands[1:6]}, True)
mixed = [cloze(300, 3000, '<img src="a.png"> {{c1::heart}}'), cloze(301, 3001, "{{c1::a}} and {{c1::b}} here"),
         cloze(302, 3002, "{{c1::x}} y", notetype="Image Occlusion"), cloze(303, 3003, "The {{c1::kidney}} filters."),
         basic(304, 3004, "[sound:a.mp3]", "dog")]
qs, rep = E.pick(mixed, 10, seed=1)
check("report counts (pictures and repeated blanks now play)", (rep["usable"], rep["skipped"]["picture_only"], rep["skipped"]["multi"],
                                                                  rep["skipped"]["io"], rep["skipped"]["audio_only"]), (3, 0, 0, 1, 1))
check("report has every reason", sorted(rep["skipped"]), sorted(E.SKIPS))
kinds = [cloze(400 + i, 4000 + i, f"Short {{{{c1::{w}}}}} here in the body.") for i, w in enumerate(SHORT[:8])]
kinds += [cloze(500 + i, 5000 + i, f"Phrase: {{{{c1::loop of Henle reabsorbs {w} slowly}}}}.") for i, w in enumerate(SHORT[:4])]
qs, _ = E.pick(kinds, 12, seed=3)
runs = max(len(m.group()) for m in re.finditer(r"(t+|w+|p+)", "".join(q.kind[0] for q in qs)))
check("no 4 of a kind in a row when it can be helped", runs <= 3, True)

# distractors
LONG = ["the war ended after many years of the fighting and the quiet",
        "the treaty was signed after long talks between the two old kings",
        "the city was rebuilt after the great fire burned most of the houses",
        "the river flooded the valley after weeks of rain in the early spring",
        "a small boat carried the letters across the lake every single morning"]
longc = [cloze(600 + i, 6000 + i, f"Story: {{{{c1::{t}}}}}.") for i, t in enumerate(LONG)]
longc.append(cloze(700, 6000, "Same note: {{c2::the war ended after many years of the fighting and the noise}}.", ord_=1))
qs, rep = E.pick(longc, 5, seed=11, dictionary=frozenset(" ".join(LONG).split()) | {"story", "same", "note", "noise"})
check("long answers: pick one or true or false", (len(qs), all(q.kind in ("pick", "tf") for q in qs)), (5, True))
for q in qs:
    if q.kind == "pick":
        check("4 choices", len(q.choices), 4)
        check("right one is the answer", q.choices[q.right], E.option_text(q.answer))
        check("never the answer twice", len({E.norm(c) for c in q.choices}), 4)
    else:
        check("true or false", (q.choices, q.right in (0, 1), q.right == (0 if q.truth else 1)), (["True", "False"], True, True))
        check("a true claim is the answer", (E.option_text(q.claim) == E.option_text(q.answer, 140)) == q.truth, True)
        check("the claim is in the question", '<span class="claim">' in q.html, True)
q0 = next(q for q in qs if q.nid == 6000)
check("never the same note", any("noise" in c for c in (q0.choices if q0.kind == "pick" else [q0.claim])), False)
qs_again, _ = E.pick(longc, 5, seed=11, dictionary=frozenset(" ".join(LONG).split()) | {"story", "same", "note", "noise"})
check("options shuffled stably", [q.choices for q in qs], [q.choices for q in qs_again])
qs, rep = E.pick(longc[:3], 5, seed=11, dictionary=frozenset(" ".join(LONG).split()) | {"story"})
check("fewer than 3 distractors: true or false instead", (len(qs), rep["skipped"]["no_distractors"], {q.kind for q in qs}), (3, 0, {"tf"}))
qs, rep = E.pick(longc[:1], 5, seed=11)
check("one long card, no distractors anywhere: skipped", (len(qs), rep["skipped"]["no_distractors"]), (0, 1))
far = [basic(9100 + i, 9200 + i, f"Other deck question {i}?", t) for i, t in enumerate(LONG[1:])]
qs, rep = E.pick(longc[:1], 5, seed=11, outside=far)
check("other decks lend distractors", (len(qs) >= 1, {q.kind for q in qs} <= {"pick", "tf"}), (True, True))
pool = [E._PoolItem(9000 + i, t, "Cloze") for i, t in enumerate(["1945", "the battle of hastings", "Paris", "1066", "1789",
                                                                  "a much longer answer than the others by far here"])]
qd = E.Question(nid=1, answer="1914", notetype="Cloze", kind="pick")
d = E.distractors(qd, pool, random.Random(1))
check("same kind first (numbers)", sorted(d), ["1066", "1789", "1945"])
check("length window", "a much longer answer than the others by far here" in E.distractors(qd, pool, random.Random(1), 9), False)
check("kinds", [E.answer_kind(x) for x in ("1945", "a, b, c", "Charles Darwin", "natural selection")],
      ["number", "list", "name", "text"])
check("option text cut at a word", E.option_text("word " * 50, 30), "word word word word word…")

# ====================================================================== scoring
check("speed before the free window", E.speed(0, 20, "type"), 1.0)
check("speed at the free window", E.speed(2, 20, "type"), 1.0)
check("speed mid", E.speed(11, 20, "type"), 0.5)
check("speed at the limit", E.speed(20, 20, "type"), 0.0)
check("speed past the limit", E.speed(20.4, 20, "type"), 0.0)
check("score range", (E.score(1, 0, 20, "type"), E.score(1, 11, 20, "type"), E.score(1, 20, 20, "type")), (1000, 800, 600))
check("score partial", E.score(0.5, 11, 20, "type"), 400)
check("score wrong", E.score(0, 0, 20, "type"), 0)
check("score rounds to 10", E.score(1, 5, 20, "type"), 930)
check("free window by kind", (E.score(1, 1, 15, "pick"), E.score(1, 3, 30, "words")), (1000, 1000))
check("streak bonus", [E.streak_bonus(n) for n in range(0, 7)], [0, 0, 0, 100, 200, 300, 300])
rows = [{"pid": "a", "score": 900, "right": 1, "rtime": 3, "order": 1}, {"pid": "b", "score": 900, "right": 2, "rtime": 9, "order": 2},
        {"pid": "c", "score": 500, "right": 1, "rtime": 1, "order": 3}, {"pid": "d", "score": 900, "right": 2, "rtime": 4, "order": 4}]
rk = E.rank_rows(rows)
check("ties share a rank", [(r["pid"], r["rank"]) for r in rk], [("d", 1), ("b", 1), ("a", 1), ("c", 4)])
rk = E.rank_rows([{"pid": "a", "score": 9}, {"pid": "b", "score": 9}, {"pid": "c", "score": 5}])
check("1, 1, 3", [r["rank"] for r in rk], [1, 1, 3])
steps, rest = E.podium(E.rank_rows([{"pid": x, "score": s} for x, s in zip("abcdef", (9, 9, 7, 5, 3, 1))]))
check("podium by place: a tie for 1st leaves step 2 empty", ([[r["pid"] for r in st] for st in steps], [r["pid"] for r in rest]),
      ([["a", "b"], [], ["c"]], ["d", "e", "f"]))
steps, rest = E.podium(E.rank_rows([{"pid": x, "score": s} for x, s in zip("abcd", (31, 31, 31, 0))]))
check("podium: a 3-way tie leaves steps 2 and 3 empty, 4th isn't on it", ([[r["pid"] for r in st] for st in steps], [r["pid"] for r in rest]),
      ([["a", "b", "c"], [], []], ["d"]))
steps, rest = E.podium(E.rank_rows([{"pid": x, "score": s} for x, s in zip("abcd", (9, 7, 7, 1))]))
check("podium: a tie for 2nd shares step 2, step 3 stays empty", ([[r["pid"] for r in st] for st in steps], [r["pid"] for r in rest]),
      ([["a"], ["b", "c"], []], ["d"]))
check("ordinal", [E.ordinal(n) for n in (1, 2, 3, 4, 11, 12, 13, 21, 22, 101)],
      ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd", "101st"])

# ====================================================================== nicknames
cn = E.clean_name
check("plain", cn("Sam"), ("Sam", ""))
check("trim and collapse", cn("  Sam   Lee  "), ("Sam Lee", ""))
check("zero-width removed", cn("Sa​m"), ("Sam", ""))
check("bidi removed", cn("‮Sam‬"), ("Sam", ""))
check("any script", (cn("Zoë")[0], cn("李雷")[0], cn("Οδυσσέας")[0], cn("José")[0], cn("Nguyễn")[0]),
      ("Zoë", "李雷", "Οδυσσέας", "José", "Nguyễn"))
check("punctuation allowed", cn("O'Neil-Smith_2.0")[0], "O'Neil-Smith_2.0")
check("curly apostrophe", cn("O’Neil")[0], "O'Neil")
check("zalgo refused", cn("Zá̂̃m")[1], "Use letters, numbers and spaces")
check("two marks fine", cn("Zế")[1], "")
check("symbols refused", (cn("Sam<b>")[1], cn("Sam😀")[1]), ("Use letters, numbers and spaces",) * 2)
check("empty", (cn("")[1], cn("   ")[1], cn("...")[1], cn(None)[1]), ("Type a name",) * 4)
check("16 characters", cn("a" * 16), ("a" * 16, ""))
check("17 characters", cn("a" * 17)[1], "16 characters at most")
check("reserved", [cn(x)[1] for x in ("Host", "h o s t", "ANKI", "Lumen.", "every one", "H0st")], ["Pick another name"] * 6)
STUB = E.make_blocklist({"badword": "s", "meanie": "w"})
check("blocklist whole", cn("badword", (), STUB)[1], "Pick another name")
check("blocklist leetspeak", cn("B4dw0rd", (), STUB)[1], "Pick another name")
check("blocklist repeats", cn("baaadwooord", (), STUB)[1], "Pick another name")
check("blocklist spaced", cn("bad word", (), STUB)[1], "Pick another name")
check("blocklist inside", cn("xbadwordx", (), STUB)[1], "Pick another name")
check("whole-only entry", (cn("Meanie", (), STUB)[1], cn("Meanies", (), STUB)[1]), ("Pick another name", ""))
check("blocklist is hashed", all(re.fullmatch(r"[0-9a-f]{64}", k) for k in E.BLOCKED), True)
NAMES = ("Sam", "Anna", "Ana", "Nigel", "Dickens", "Cassandra", "Hancock", "Scunthorpe", "Shitake", "Assunta", "Grape",
         "Therapist", "Penistone", "Sussex", "Cockburn", "Hitchcock", "Spice", "Faggioli", "Kumar", "Arsenal")
check("real list spares ordinary names", [n for n in NAMES if cn(n)[1]], [])
check("duplicates folded", [cn(x, {"sam"})[1] for x in ("Sam", "sam", "S.a.m", "SAM ")], ["Someone already has that name"] * 4)
check("Anna and Ana are different people", cn("Ana", {E.light_fold("Anna")})[1], "")

# ====================================================================== the game
class Clock:
    def __init__(self, t=100.0):
        self.t = t

    def __call__(self):
        return self.t


def qset():
    a = E.Question(cid=11, nid=101, notetype="Cloze", kind="type", html='The <span class="blank" data-w="8"></span> filters.',
                   hint="", q_pics=0, media=[], full="The kidney filters.", answer="kidney", target="kidney", keys=[])
    b = E.Question(cid=12, nid=102, notetype="Cloze", kind="words", html="Q2", hint="", q_pics=1, media=["secret-file.png"],
                   full="F2", answer="the loop of Henle reabsorbs sodium", target="the loop of Henle reabsorbs sodium",
                   keys=["loop", "henle", "reabsorbs", "sodium"])
    c = E.Question(cid=13, nid=103, notetype="Cloze", kind="pick", html="Q3", hint="", q_pics=0, media=[], full="F3",
                   answer="Paris", target="Paris", keys=[], choices=["Rome", "Paris", "Oslo", "Bern"], right=1)
    d = E.Question(cid=14, nid=104, notetype="Cloze", kind="type", html="Q4", hint="", q_pics=0, media=[], full="F4",
                   answer="spleen", target="spleen", keys=[])
    return [a, b, c, d]


clk = Clock()
g = E.Game(seed=5, clock=clk, party="p1")
r1 = g.join("Ann", "a" * 32)
r2 = g.join("Ben", "b" * 32)
r3 = g.join("Cat", "c" * 32)
check("join ok", (r1["ok"], r1["name"], r1["pending"], len(r1["token"]) >= 40), (True, "Ann", False, True))
check("token lookup", g.player_for_token(r1["token"]), r1["pid"])
check("token lookup wrong", g.player_for_token("x" * 43), None)
check("tokens stored hashed", r1["token"] in json.dumps(list(g.tokens)), False)
check("avatars unique", len({r["avatar"] for r in (r1, r2, r3)}), 3)
check("duplicate name", g.join("ann", "d" * 32), {"ok": False, "why": "name_taken", "msg": "Someone already has that name"})
check("bad name", g.join("", "d" * 32)["why"], "name_bad")
A, B, Cc = r1["pid"], r2["pid"], r3["pid"]
v = g.view_for(A)
check("lobby view", (v["phase"], v["players"], v["me"]["name"], "q" in v), ("lobby", 3, "Ann", False))
# the same phone joining again replaces its seat
r1b = g.join("Ann", "a" * 32)
check("same device rejoin replaces", (r1b["ok"], A in g.players, g.player_for_token(r1["token"])), (True, False, None))
A = r1b["pid"]
# approval
g.set_approve(True)
r4 = g.join("Dee", "e" * 32)
check("pending", (r4["pending"], g.view_for(r4["pid"])["phase"]), (True, "pending"))
check("pending isn't a player yet", g.view_for(A)["players"], 3)
check("approve", (g.approve_player(r4["pid"]), g.view_for(r4["pid"])["phase"], g.view_for(A)["players"]), (True, "lobby", 4))
r5 = g.join("Eve", "f" * 32)
check("deny", (g.deny(r5["pid"]), g.view_for(r5["pid"])["phase"]), (True, "denied"))
r6 = g.join("Fay", "9" * 32)
g.set_approve(False)
# remove: blocked device
check("remove", g.remove(r4["pid"]), True)
check("removed view", g.view_for(r4["pid"])["phase"], "removed")
check("removed device can't rejoin", g.join("Dee2", "e" * 32), {"ok": False, "why": "removed"})
# full room
gf = E.Game(seed=1, clock=clk)
for i in range(E.MAX_PLAYERS):
    gf.join(f"P{i}", f"{i:032x}")
check("full", gf.join("Late", "f" * 31 + "e")["why"], "full")
# start: room locks, pending told
check("start needs questions", g.start([], now=clk()), False)
check("start", g.start(qset(), "normal", KNOWN, now=clk()), True)
check("pending at start sees started", g.view_for(r6["pid"])["phase"], "started")
check("room locked", g.join("Gus", "1" * 32)["why"], "started")
v = g.view_for(A)
check("ready view", (v["phase"], v["q"]["n"], v["q"]["of"], v["q"]["kind"], v["q"]["badge"], v["q"]["opensIn"], v["q"]["limit"]),
      ("ready", 1, 4, "type", "Type the answer", 3000, 20))
check("no answer before open", g.answer(A, v["q"]["id"], {"text": "kidney"}, clk())["why"], "closed")
clk.t += 3.0
check("tick opens", (g.tick(), g.phase), (True, "open"))
qid = g.current().qid
check("wrong question id", g.answer(A, qid + 99, {"text": "kidney"}, clk())["why"], "closed")
check("bad payload", g.answer(A, qid, {"choice": 1}, clk())["why"], "bad")
check("empty text", g.answer(A, qid, {"text": "  "}, clk())["why"], "bad")
clk.t += 1.0
check("answer", g.answer(A, qid, {"text": "Kidney"}, clk()), {"ok": True})
check("second answer refused", g.answer(A, qid, {"text": "liver"}, clk())["why"], "already")
check("removed can't answer", g.answer(r4["pid"], qid, {"text": "kidney"}, clk())["why"], "gone")
v = g.view_for(A)
check("mine echoed", v["mine"], {"sent": True, "text": "Kidney"})
check("others' answers never shown", "Kidney" in json.dumps(g.view_for(B)), False)
seq_b = g.seq_for(B)
clk.t += 2.0
g.answer(B, qid, {"text": "kidny"}, clk())
check("an answer doesn't move others' seq", (g.seq_for(Cc) == seq_b, g.seq_for(B) > seq_b), (True, True))
hv = g.host_view(clk())
check("host sees who answered", (hv["q"]["answeredCount"], hv["q"]["ofPlayers"]), (2, 3))
# away players don't hold up the early close
clk.t += 1.0
g.touch(A)
g.touch(B)
g.tick()
check("C not away yet: no early close", g.early, False)
clk.t += 12.5
g.touch(A)
g.touch(B)
check("C away", (g.tick(), Cc in g.away), (True, True))
check("early close when all present answered", (g.early, round(g.close_at - clk(), 2)), (True, 0.6))
clk.t += 0.6
g.tick()
check("closed", g.phase, "closed")
check("late answer within grace", g.answer(Cc, qid, {"text": "kidney"}, clk() + 0.4)["ok"], True)
clk.t += 0.3
g.tick()
check("still closed while settling", g.phase, "closed")
clk.t += 0.3
g.tick()
check("reveal", g.phase, "reveal")
va, vb, vc = g.view_for(A), g.view_for(B), g.view_for(Cc)
check("A right", (va["result"]["verdict"], va["result"]["points"]), ("right", 1000))
check("B typo right", (vb["result"]["verdict"], vb["result"]["points"]), ("right", 980))
check("C late capped at the limit", (vc["result"]["verdict"], vc["result"]["t"] if "t" in vc["result"] else None), ("right", None))
check("answer shown at reveal", va["result"]["answer"], "kidney")
check("top in reveal", [t["name"] for t in va["top"]], ["Ann", "Ben", "Cat"])
check("me marked in top", [t.get("me", False) for t in va["top"]], [True, False, False])
hv = g.host_view()
check("host reveal rows", ([r["name"] for r in hv["reveal"]["got"]], hv["reveal"]["got"][0].get("fastest")), (["Ann", "Ben", "Cat"], True))
check("reveal: next only from reveal", g.next(clk()), True)
check("ready again", g.phase, "ready")
check("count it only on reveal", g.count_it("x"), 0)
# question 2: words, partial credit
clk.t += 3.0
g.tick()
q2 = g.current().qid
check("q2 view has picture count, no file name", (g.view_for(A)["q"]["pictures"], "secret-file" in json.dumps(g.view_for(A))), (1, False))
g.answer(A, q2, {"text": "loop henle reabsorbs sodium"}, clk() + 1)
g.answer(B, q2, {"text": "loop of henle"}, clk() + 1)
g.answer(Cc, q2, {"text": "loop of henley"}, clk() + 1)
clk.t += 2.0
g.touch(Cc)
g.tick()
clk.t += 0.6
g.tick()
clk.t += E.SETTLE
g.tick()
check("q2 reveal", g.phase, "reveal")
vb = g.view_for(B)
check("partial credit", (vb["result"]["verdict"], vb["result"]["matched"], vb["result"]["keys"], vb["result"]["points"]),
      ("partly", 2, 4, 500))
hv = g.host_view()
check("partly row", [r["name"] for r in hv["reveal"]["partly"]], ["Ben", "Cat"])
check("wrong answers grouped", [(w["text"], w["n"]) for w in hv["reveal"]["wrong"]], [("loop of henle", 1), ("loop of henley", 1)])
# Count it: Cat's answer gets full credit, own time
before = g.view_for(Cc)["me"]["score"]
check("count it", g.count_it(E.norm("loop of henley")), 1)
vc = g.view_for(Cc)
check("count it gives full credit", (vc["result"]["verdict"], vc["result"]["points"]), ("right", 1000))
check("count it: score up", vc["me"]["score"] > before, True)
check("counted shows on host", [w["counted"] for w in g.host_view()["reveal"]["counted"]], [True])
check("count it twice: nothing", g.count_it(E.norm("loop of henley")), 0)
g.next(clk())
# question 3: pick one; A gets a streak of 3
clk.t += 3.0
g.tick()
q3 = g.current().qid
v = g.view_for(A)
check("choices sent, right index not", (v["q"]["choices"], "right" in json.dumps(v["q"])), (["Rome", "Paris", "Oslo", "Bern"], False))
check("pick needs a choice", g.answer(A, q3, {"text": "Paris"}, clk())["why"], "bad")
check("choice range", g.answer(A, q3, {"choice": 7}, clk())["why"], "bad")
check("bool isn't a choice", g.answer(A, q3, {"choice": True}, clk())["why"], "bad")
g.answer(A, q3, {"choice": 1}, clk() + 0.5)
g.answer(B, q3, {"choice": 0}, clk() + 0.5)
clk.t += 15.0
g.tick()
clk.t += E.SETTLE + 0.1
g.tick()
check("time's up (Cat didn't answer)", (g.phase, g.view_for(Cc)["result"]["verdict"], g.view_for(Cc)["mine"]), ("reveal", "none", {"sent": False}))
va = g.view_for(A)
check("streak bonus on the 3rd", (va["result"]["streak"], va["result"]["bonus"]), (3, 100))
check("right index at reveal", va["result"]["right"], 1)
check("picks counted", g.host_view()["reveal"]["picks"], [1, 1, 0, 0])
check("cat's count-it streak reset by none", g.view_for(Cc)["me"]["streak"], 0)
g.next(clk())
clk.t += 3.0
g.tick()
q4 = g.current().qid
g.answer(A, q4, {"text": "splen"}, clk() + 1)   # 6 letters, 1 typo: right
g.answer(B, q4, {"text": "spline"}, clk() + 1)  # 2 typos: wrong
g.answer(Cc, q4, {"text": "liver"}, clk() + 1)
clk.t += 1.1
g.tick()
clk.t += 0.6
g.tick()
clk.t += E.SETTLE
g.tick()
check("4th in a row", g.view_for(A)["result"]["bonus"], 200)
check("missed: question 4 nobody? no, Ann got it", g.missed_cids(), [])
check("next to final", (g.next(clk()), g.phase), (True, "final"))
v = g.view_for(B)
check("final view", (v["phase"], "q" in v, v["me"]["rank"], v["me"]["of"]), ("final", False, 3, 3))
hv = g.host_view()
check("podium", [[r["name"] for r in s] for s in hv["podium"]], [["Ann"], ["Cat"], ["Ben"]])
check("host has no tokens", any(r1b["token"] in json.dumps(hv, ensure_ascii=False) for _ in [0]), False)
check("play again", (g.play_again(), g.phase, g.view_for(A)["me"]["score"], g.locked()), (True, "lobby", 0, False))
check("pending-at-start dropped on play again", r6["pid"] in g.players, False)
check("played cards remembered", g.played, {11, 12, 13, 14})
check("removed stays removed", g.view_for(r4["pid"])["phase"], "removed")
g.end()
check("ended for everyone", (g.view_for(A)["phase"], g.view_for(r4["pid"])["phase"]), ("ended", "ended"))
check("no joins after the end", g.join("Hal", "2" * 32)["why"], "ended")

# missed cards and Count it later streaks
clk = Clock()
g = E.Game(seed=2, clock=clk)
a = g.join("Ann", "a" * 32)["pid"]
b = g.join("Ben", "b" * 32)["pid"]
qs = [E.Question(cid=50 + i, nid=500 + i, kind="type", html="Q", full="F", answer=w, target=w, q_pics=0)
      for i, w in enumerate(("kidney", "liver", "spleen", "heart", "brain"))]
g.start(qs, "quick", frozenset(), clk())


def play(answers_a, answers_b):
    if g.phase == "reveal":
        g.next(clk())
    clk.t += E.READY
    g.tick()
    qid = g.current().qid
    if answers_a is not None:
        g.answer(a, qid, {"text": answers_a}, clk() + 1)
    if answers_b is not None:
        g.answer(b, qid, {"text": answers_b}, clk() + 1)
    clk.t += 20
    g.tick()
    clk.t += E.SETTLE
    g.tick()


play("zzz", "kidney")          # Ann wrong (later counted)
play("liver", "liver")
play("spleen", "spleen")
check("Ann's streak before Count it", g.view_for(a)["me"]["streak"], 2)
check("count it on an earlier question isn't possible", g.count_it("zzz"), 0)
play("heart", "x")
play("x", "x")
check("missed (nobody got 5)", g.missed_cids(), [54])
g.next(clk())
check("final", g.phase, "final")
check("view_for unknown pid", g.view_for("nope"), None)

# the long poll wakes on global changes only
import threading
import time as _t
clk = Clock()
g = E.Game(seed=3, clock=clk)
pa = g.join("Ann", "a" * 32)["pid"]
pb = g.join("Ben", "b" * 32)["pid"]
got = {}


def poller(pid, since, key):
    t0 = _t.monotonic()
    v = g.wait(pid, since, 1.5)
    got[key] = (_t.monotonic() - t0, v["seq"])


s_a = g.seq_for(pa)
th = threading.Thread(target=poller, args=(pa, s_a, "a"))
th.start()
_t.sleep(0.15)
with g.lock:
    g._bump_one(pb)    # something only Ben sees
_t.sleep(0.2)
check("other player's change doesn't wake", "a" in got, False)
g.start(qset(), now=clk())
th.join(2)
check("phase change wakes within 100 ms", got["a"][0] < 0.5 and got["a"][1] > s_a, True)
check("poll with no since returns at once", g.wait(pa, None, 5)["phase"], "ready")
check("poll limit", (g.begin_poll(pa), g.begin_poll(pa), g.begin_poll(pa)), (True, True, False))

# ====================================================================== what a phone may ever see
clk = Clock()
g = E.Game(seed=9, clock=clk)
pa = g.join("Ann", "a" * 32)["pid"]
pb = g.join("Ben", "b" * 32)["pid"]
qs = qset()
g.start(qs, now=clk())
FORBIDDEN = {"secret-file.png", "Cloze", "11", "101", "12", "102", "13", "103"}


def walk(x, out):
    if isinstance(x, dict):
        for k, v in x.items():
            out.add(str(k))
            walk(v, out)
    elif isinstance(x, list):
        for v in x:
            walk(v, out)
    else:
        out.add(str(x))
    return out


leaks = []
for step in range(30):
    for who, other in ((pa, pb), (pb, pa)):
        v = g.view_for(who)
        vals = walk(v, set())
        bad = vals & FORBIDDEN
        cur = g.current()
        if bad:
            leaks.append((step, "ids or names", bad))
        if v["phase"] in ("ready", "open", "closed") and ("right" in vals or "result" in v):
            leaks.append((step, "answer early", v["phase"]))
        later = [q.html for q in qs if cur is not None and q is not cur]
        if any(h in json.dumps(v) for h in later if h not in ("Q2", "Q3", "Q4") or h != cur.html):
            if any(json.dumps(h)[1:-1] in json.dumps(v) for h in later):
                leaks.append((step, "another question", v["phase"]))
        if v["phase"] in ("open", "closed", "reveal") and other in g.answers:
            txt = g.answers[other].get("text")
            if txt and txt in json.dumps(v) and txt not in (cur.answer, cur.target):
                leaks.append((step, "other's answer", txt))
    if g.phase == "open" and pa not in g.answers:
        cur = g.current()
        g.answer(pa, cur.qid, {"choice": 2} if cur.kind == "pick" else {"text": "zzzanswer"}, clk() + 0.5)
        g.answer(pb, cur.qid, {"choice": 3} if cur.kind == "pick" else {"text": "yyyanswer"}, clk() + 0.5)
    clk.t += 4
    g.tick()
    if g.phase == "reveal":
        g.next(clk())
check("phones never see ids, file names, others' answers, later questions or the answer early", leaks, [])
check("the walk reached the end", g.phase, "final")
v = g.view_for(pa)
check("view without question html is small", len(json.dumps({k: v[k] for k in v if k != "q"})) < 4096, True)

# ====================================================================== party_proto
class H(dict):
    def get_all(self, name):
        v = self.get(name)
        return None if v is None else (v if isinstance(v, list) else [v])


IP, PORT = "192.168.1.23", 28490
hd = {"Host": f"{IP}:{PORT}"}
cr = PP.check_request
check("static ok", cr("GET", "/", H(hd), IP, PORT), (0, "static:/"))
check("static with query", cr("GET", "/?x=1", H(hd), IP, PORT)[0], 404)
check("wrong Host", cr("GET", "/", H({"Host": "evil:28490"}), IP, PORT)[0], 403)
check("two Hosts", cr("GET", "/", H({"Host": [f"{IP}:{PORT}", f"{IP}:{PORT}"]}), IP, PORT)[0], 403)
check("foreign Origin", cr("GET", "/api/hello", H(dict(hd, Origin="http://evil")), IP, PORT)[0], 403)
check("own Origin", cr("GET", "/api/hello", H(dict(hd, Origin=f"http://{IP}:{PORT}")), IP, PORT), (0, "hello"))
check("mcp 404", cr("POST", "/mcp", H(hd), IP, PORT)[0], 404)
check("phone remote route 404", cr("POST", "/api/cmd", H(hd), IP, PORT)[0], 404)
check("state query", cr("GET", "/api/state?since=12", H(hd), IP, PORT), (0, "state"))
check("state bad query", cr("GET", "/api/state?since=x", H(hd), IP, PORT)[0], 404)
check("media needs query", cr("GET", "/api/media", H(hd), IP, PORT)[0], 404)
check("media query", cr("GET", "/api/media?q=3&i=0", H(hd), IP, PORT), (0, "media"))
check("media no path", cr("GET", "/api/media?q=3&i=../x", H(hd), IP, PORT)[0], 404)
post = dict(hd, **{"Content-Type": "application/json", "Content-Length": "10"})
check("post ok", cr("POST", "/api/join", H(post), IP, PORT), (0, "join"))
check("post not json", cr("POST", "/api/join", H(dict(post, **{"Content-Type": "text/plain"})), IP, PORT)[0], 415)
check("post no length", cr("POST", "/api/join", H({k: v for k, v in post.items() if k != "Content-Length"}), IP, PORT)[0], 411)
check("post too big", cr("POST", "/api/join", H(dict(post, **{"Content-Length": "1025"})), IP, PORT)[0], 413)
check("transfer-encoding", cr("POST", "/api/join", H(dict(post, **{"Transfer-Encoding": "chunked"})), IP, PORT)[0], 400)
check("GET with a body", cr("GET", "/api/hello", H(dict(hd, **{"Content-Length": "3"})), IP, PORT)[0], 400)
check("ports", (PP.PORTS[0], PP.PORTS[-1], set(PP.PORTS) & PP.FORBIDDEN_PORTS), (28490, 28499, set()))
check("never the phone remote's ports", all(p in PP.FORBIDDEN_PORTS for p in range(28480, 28490)), True)
check("ports to try: last first", PP.ports_to_try(28493)[:2], [28493, 28490])
check("ports to try: junk", PP.ports_to_try("x")[0], 28490)
check("parse join key", PP.parse_join({"key": "k" * 22, "name": "Sam", "device": "a" * 32}),
      {"name": "Sam", "device": "a" * 32, "key": "k" * 22, "code": ""})
check("parse join code with spaces", PP.parse_join({"code": "482 913", "name": "Sam", "device": "a" * 32})["code"], "482913")
check("parse join needs key or code", PP.parse_join({"name": "Sam", "device": "a" * 32}), None)
check("parse join bad device", PP.parse_join({"code": "1", "name": "Sam", "device": "A" * 32}), None)
check("parse join bad code", PP.parse_join({"code": "12ab", "name": "Sam", "device": "a" * 32}), None)
check("parse join name type", PP.parse_join({"code": "1", "name": 5, "device": "a" * 32}), None)
check("parse answer text", PP.parse_answer({"q": 3, "text": "kidney"}), {"q": 3, "payload": {"text": "kidney"}})
check("parse answer choice", PP.parse_answer({"q": 3, "choice": 2}), {"q": 3, "payload": {"choice": 2}})
check("parse answer bad", [PP.parse_answer(x) for x in ({"q": True, "text": "x"}, {"q": 0, "text": "x"}, {"q": 3, "choice": "1"},
                                                         {"q": 3}, {"q": 3, "text": "x" * 401}, [])], [None] * 6)
check("media query parse", (PP.parse_media_query("q=3&i=1"), PP.parse_media_query("q=3&i=1&x=2")), ((3, 1), None))
room = PP.Room(clock=lambda: 1000.0)
check("room code is 6 digits", bool(re.fullmatch(r"[0-9]{6}", room.code)), True)
check("room key 128 bits", len(room.key) >= 22, True)
check("format code", (PP.format_code("482913"), PP.spoken_code("482913")), ("482 913", "Room code 4 8 2 9 1 3"))
check("party url", PP.party_url("192.168.1.23", 28490, "KEY"), "http://192.168.1.23:28490/#j=KEY")
check("room right code", room.check(code=room.code)["ok"], True)
check("room right key", room.check(key=room.key)["ok"], True)
old = room.code
res = [room.check(code="000000" if old != "000000" else "111111") for _ in range(19)]
check("19 wrong: same code", (room.code, any(r["burned"] for r in res)), (old, False))
r = room.check(code="nope")
check("20th wrong: new code, toast", (r["burned"], r["toast"], room.code != old or room.key), (True, True, True))
res = [room.check(code="x") for _ in range(20)]
check("toast at most once per 10 minutes", (res[-1]["burned"], res[-1]["toast"]), (True, False))
room.check(code="x")
room.check(code=room.code)
check("a right code resets the count", room.wrong, 0)
check("settings defaults", PP.settings(None), {"rounds": 10, "pace": "normal", "include_new": False, "approve": False,
                                               "iface": "", "port": 0, "firewall_told": False, "last_deck": 0, "mode": "quiz",
                                               "race_rounds": 5, "arcade_rounds": 3, "arcade_game": "mix"})
check("settings junk", PP.settings({"rounds": 7, "pace": "warp", "port": 80, "last_deck": "x", "mode": "golf", "race_rounds": 9,
                                    "arcade_game": "pong"})["rounds"], 10)
check("settings junk modes", [PP.settings({"mode": "golf", "race_rounds": 9, "arcade_game": "pong"})[k] for k in ("mode", "race_rounds", "arcade_game")],
      ["quiz", 5, "mix"])
check("rounds for each game", [PP.rounds_for(PP.settings({"mode": m, "rounds": 20, "race_rounds": 3, "arcade_rounds": 1}))
                               for m in ("quiz", "clozle", "match", "arcade", "arena")], [20, 3, 3, 1, 1])
check("caps", (PP.over_cap("clozle", 12), PP.over_cap("clozle", 13), PP.over_cap("arena", 9), PP.over_cap("quiz", 30)),
      ("", "Clozle race is for up to 12 players (13 here).", "Snake arena is for up to 8 players (9 here).", ""))
check("thin details", PP.thin_details({"picture_only": 12, "io": 3}), "12 picture-only cards and 3 image occlusion cards were left out.")
check("thin details one", PP.thin_details({"multi": 1}), "1 card with the same blank in two places was left out.")
check("thin details three", PP.thin_details({"io": 1, "audio_only": 2, "too_long": 4}),
      "1 image occlusion card, 2 audio-only cards and 4 very long cards were left out.")
check("thin details none", PP.thin_details({}), "")
check("enough cards", PP.thin_report({"usable": 10, "wanted": 10, "rounds": 10, "skipped": {}}, "Cardiology"), None)
check("a small deck still plays", PP.thin_report({"usable": 2, "wanted": 10, "rounds": 6, "repeats": 4, "skipped": {}}, "Cardiology"), None)
check("small deck note", PP.thin_note({"usable": 2, "wanted": 10, "rounds": 6, "repeats": 4}, "Cardiology"),
      "Cardiology has 2 cards that work for a party, so this game has 6 questions, each card asked a few different ways.")
check("small deck note, all rounds", PP.thin_note({"usable": 7, "wanted": 10, "rounds": 10, "repeats": 3}, "Cardiology"),
      "Cardiology has 7 cards that work for a party, so some come up again, asked a different way.")
check("one card", PP.thin_note({"usable": 1, "wanted": 10, "rounds": 3, "repeats": 2}, "Tiny"),
      "Tiny has 1 card that works for a party, so this game has 3 questions, each card asked a few different ways.")
check("no note for a big deck", PP.thin_note({"usable": 40, "wanted": 10, "rounds": 10, "repeats": 0}, "Big"), "")
check("clozle note", PP.thin_note({"usable": 2, "wanted": 5, "rounds": 2}, "Renal", "clozle"),
      "Renal has 2 one-word answers for Clozle, so this race has 2 words.")
t = PP.thin_report({"usable": 0, "wanted": 10, "rounds": 0, "skipped": {"io": 3}}, "Cardiology")
check("zero cards: not playable", (t["playable"], t["title"], t["details"]),
      (False, "No cards in Cardiology work for a party yet.", "3 image occlusion cards were left out."))
t = PP.thin_report({"usable": 0, "wanted": 5, "rounds": 0, "skipped": {}}, "Renal", "clozle")
check("Clozle offers the quiz instead", (t["playable"], t["alt"]), (False, "quiz"))
lim = PP.Limits(clock=lambda: 5.0)
check("join per address", [lim.allow("join", "1.2.3.4") for _ in range(11)].count(True), 10)
check("answers 3 a second", [lim.answer("p") for _ in range(5)].count(True), 3)

# ====================================================================== file guards
PARTY_PY = [f for f in os.listdir(ROOT) if f.startswith("party") and f.endswith(".py")]
check("party files found", [f for f in ("party_cards.py", "party_engine.py", "party_host.py", "party_proto.py", "party_server.py") if f in PARTY_PY],
      ["party_cards.py", "party_engine.py", "party_host.py", "party_proto.py", "party_server.py"])
WRITES = ("answerCard", "answer_card", "update_card", "update_note", "set_due_date", "revlog", "add_tag", "set_user_flag",
          "update_cards", "update_notes", "remove_notes", "add_note", "flush(")
for f in PARTY_PY:
    src = open(os.path.join(ROOT, f), encoding="utf-8").read()
    code = "\n".join(line.split("#", 1)[0] for line in src.splitlines())
    code = re.sub(r'"""[\s\S]*?"""', "", code)
    check(f"{f}: no schedule or note writes", [w for w in WRITES if w in code], [])
    check(f"{f}: future annotations", "from __future__ import annotations" in src, True)
    check(f"{f}: no MCP imports", re.search(r"import .*mcp|from \.mcp|mcp_", src), None)
for f in PARTY_PY + ["tests/test_party.py", "tests/test_party_server.py"]:
    path = os.path.join(ROOT, f)
    if os.path.exists(path):
        check(f"{f}: no em dash", chr(0x2014) in open(path, encoding="utf-8").read(), False)
pdir = os.path.join(ROOT, "web", "party")
if os.path.isdir(pdir):
    for f in os.listdir(pdir):
        if f.endswith((".js", ".css", ".html")):
            check(f"web/party/{f}: no em dash", chr(0x2014) in open(os.path.join(pdir, f), encoding="utf-8").read(), False)
check("engine and proto: no Anki at module level",
      [f for f in ("party_engine.py", "party_proto.py") if re.search(r"^(?:from|import) (?:aqt|anki)", open(os.path.join(ROOT, f)).read(), re.M)], [])
check("server binds the chosen address only", re.findall(r"_Server\(\((.*?),", open(os.path.join(ROOT, "party_server.py")).read()),
      ['pick["ip"]'])

# ---------------------------------------------------------------- security review
check("blank-looking names refused", [E.clean_name(n)[0] for n in ("\u3164", "\uffa0", "\u115f\u1160", "\u3164 \u3164")], ["", "", "", ""])
check("filler letters dropped from a real name", E.clean_name("Ann\u3164")[0], "Ann")
check("filler can't make a second Ann", E.clean_name("Ann\u3164", {E.light_fold("Ann")})[1], E.NAME_ERRORS["taken"])
z = E._clean_text("a" + "\u0336\u0337\u0338\u0300" * 20 + " b")
check("answers: towers of combining marks cut", (len(z) <= 6, z.endswith(" b")), (True, True))
check("answers: ordinary accents kept", (E._clean_text("Me\u0301nie\u0300re"), E._clean_text("Việt Nam")), ("Ménière", "Việt Nam"))
check("answers: bidi and control characters dropped", E._clean_text("ab\u202ecd\x07"), "abcd")
clk = Clock()
g = E.Game(seed=9, clock=clk)
sa = g.join("Ann", "a" * 32)
sb = g.join("Ben", "b" * 32)
pick_q = E.Question(cid=21, nid=201, notetype="Cloze", kind="pick", html="Q", hint="", q_pics=0, media=[], full="F",
                    answer="Paris", target="Paris", keys=[], choices=["Rome", "Paris", "Oslo", "Bern"], right=1)
g.start([pick_q], "normal", frozenset(), now=clk())
v = g.view_for(sa["pid"])
check("Get ready: the question, not yet its choices", (v["phase"], "html" in v["q"], "choices" in v["q"]), ("ready", True, False))
check("the host still has them", g.host_view()["q"]["choices"], ["Rome", "Paris", "Oslo", "Bern"])
clk.t += 3.0
g.tick()
check("open: choices there", g.view_for(sa["pid"])["q"]["choices"], ["Rome", "Paris", "Oslo", "Bern"])
check("leaving during a game", g.leave(sb["pid"]), True)
s0 = g.gseq
check("leaving again changes nothing", (g.leave(sb["pid"]), g.leave(sb["pid"]), g.gseq), (False, False, s0))
g.remove(sa["pid"])
s0 = g.gseq
check("a removed player's leave wakes nobody", (g.leave(sa["pid"]), g.gseq), (False, s0))
g2 = E.Game(seed=2, clock=clk)
for i in range(50):
    g2.join("Sam", "c" * 32)   # the same phone rejoining over and over
check("rejoining doesn't pile up wake-ups", (len(g2.players), len(g2._conds) <= 2, len(g2.pseq) <= 2), (1, True, True))


def root_tokens(css: str) -> str:
    # the colour tokens: the first :root block (light) and the one under prefers-color-scheme: dark
    blocks = re.findall(r":root\s*\{[^}]*\}", css)[:2]
    return "\n".join(re.sub(r"\s+", " ", b) for b in blocks)


pcss = os.path.join(ROOT, "web", "party", "party.css")
if os.path.exists(pcss):
    check("party.css tokens match phone.css", root_tokens(open(pcss, encoding="utf-8").read()),
          root_tokens(open(os.path.join(ROOT, "web", "phone", "phone.css"), encoding="utf-8").read()))
else:
    print("note: web/party/party.css isn't there yet; the token check runs once it is")

# the Party window follows a new theme, picture or animation speed like Lumen's other windows (theme.all_webviews)
th = open(os.path.join(ROOT, "theme.py"), encoding="utf-8").read()
aw = th[th.index("def all_webviews("):th.index("def broadcast_theme(")]
check("theme.all_webviews includes the Party window", "party_host.webviews()" in aw and "party_host" in aw.split("import", 1)[1].split("\n")[0], True)

print(f"{count - fails}/{count} passed" + (f", {fails} FAILED" if fails else ""))
sys.exit(1 if fails else 0)
