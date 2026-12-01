"""Clozle's words from cloze cards (celebrate.py), without Anki: python3 -I test_clozle.py"""
import os as _os
ROOT = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
import importlib.util
import sys
import types

# load celebrate.py with Anki stubbed out (its Anki imports at the top are only names used later)
aqt = types.ModuleType("aqt")
aqt.gui_hooks, aqt.mw = None, None
sys.modules["aqt"] = aqt
pkg = types.ModuleType("lumen"); pkg.__path__ = []; sys.modules["lumen"] = pkg
sys.modules["lumen.stats"] = types.ModuleType("lumen.stats")
util = types.ModuleType("lumen.util")
util.WEB, util.conf, util.set_conf, util.strip = "/_addons/lumen/web", (lambda: {}), (lambda **k: None), (lambda t, n=600: t)
sys.modules["lumen.util"] = util
pkg.stats, pkg.util = sys.modules["lumen.stats"], util
spec = importlib.util.spec_from_file_location("lumen.celebrate", ROOT + "/celebrate.py")
cz = importlib.util.module_from_spec(spec); sys.modules["lumen.celebrate"] = cz; spec.loader.exec_module(cz)

fails = 0
count = 0


def check(name, got, want):
    global fails, count
    count += 1
    if got != want:
        fails += 1
        print(f"FAIL {name}: got {got!r}, want {want!r}")


def words(field):
    return [w for w, _ in cz.cloze_words(field)]


def clue(field, i=0):
    return cz.cloze_words(field)[i][1]


# ---- a whole deletion stays as it was
f = "The most common cause of {{c1::anemia}} worldwide is iron deficiency."
check("plain word", words(f), ["ANEMIA"])
check("plain clue", clue(f), "The most common cause of _____ worldwide is iron deficiency.")

# ---- half a word: the answer is the whole word, and the clue blanks all of it
f = "Treat {{c1::hyper}}tension with lifestyle changes first, then medicine."
check("prefix: too long once whole", words(f), [])   # HYPERTENSION is 12 letters, past Clozle's 9
f = "Beta-{{c1::block}}ers slow the heart rate and lower blood pressure."
check("suffix after a hyphen", words(f), ["BLOCKERS"])
check("suffix clue", clue(f), "Beta-_____ slow the heart rate and lower blood pressure.")
f = "A {{c1::tachy}}cardia is a fast heart rate, over 100 a minute."
check("prefix: 11 letters once whole", words(f), [])
f = "The {{c1::thyro}}id makes T3 and T4 under the control of TSH."
check("prefix joins", words(f), ["THYROID"])
check("prefix clue blanks whole word", clue(f), "The _____ makes T3 and T4 under the control of TSH.")
f = "Insulin is made by beta cells in the pan{{c1::creas}}, in the islets."
check("suffix joins", words(f), ["PANCREAS"])
check("no visible half", "pan" in clue(f).split("_____")[0][-4:], False)
f = "Lack of vitamin C causes s{{c1::curv}}y, with bleeding gums and poor healing."
check("both sides", words(f), ["SCURVY"])
check("both sides clue", clue(f), "Lack of vitamin C causes _____, with bleeding gums and poor healing.")

# ---- symbols and digits: the token isn't one word of letters, so it's skipped
check("Na+/K+", words("The {{c1::Na}}+/K+ ATPase pumps three sodium ions out of the cell."), [])
check("digit beside it", words("Interleukin {{c1::IL}}6 is made by macrophages in the acute phase."), [])
check("digits inside", words("Vitamin {{c1::B12}} needs intrinsic factor to be absorbed well."), [])
check("two words", words("The drug of choice is {{c1::vitamin K}} for warfarin reversal."), [])

# ---- HTML: tags inside or around the deletion, entities, line breaks
f = "<div>The <b>{{c1::<i>thyro</i>}}</b>id sits in the neck&nbsp;below the larynx.</div>"
check("inline tags join", words(f), ["THYROID"])
check("tags gone from clue", clue(f), "The _____ sits in the neck below the larynx.")
f = "Most common site:<br>{{c1::colon}}ic polyps in the sigmoid region of adults."
check("br ends a word on the left", words(f), ["COLONIC"])
f = "Remember the organ {{c1::liver}}<br>always for questions about bilirubin."
check("br ends a word on the right", words(f), ["LIVER"])
f = "The &quot;{{c1::spleen}}&quot; filters old red cells &amp; holds platelets."
check("entities", words(f), ["SPLEEN"])
check("entities clue", clue(f), 'The "_____" filters old red cells & holds platelets.')
f = "The {{c1::<span style=\"color:red\">aorta</span>}} carries blood out of the left ventricle."
check("span inside", words(f), ["AORTA"])

# ---- hints, several deletions, nesting
f = "The {{c1::kidney::organ}} filters blood and the {{c2::bladder}} stores urine."
check("hint and two deletions", words(f), ["KIDNEY", "BLADDER"])
check("hint not shown, other deletion shown", clue(f), "The _____ filters blood and the bladder stores urine.")
check("second clue", clue(f, 1), "The kidney filters blood and the _____ stores urine.")
f = "The {{c1::hyper::prefix}}tension story is long, so the {{c2::heart}} works harder."
check("hint on a half word (too long) and a plain one", words(f), ["HEART"])
check("hint on half word: other deletion shown whole", clue(f), "The hypertension story is long, so the _____ works harder.")
f = "Thiazides cause {{c1::hypo}}{{c2::kalemia}} and other electrolyte problems often."
check("two halves of one word", words(f), [])   # HYPOKALEMIA: too long
f = "A {{c1::brady}}{{c2::pnea}} is slow breathing, seen with opioid overdose."
check("two halves of one word, short", words(f), ["BRADYPNEA", "BRADYPNEA"])   # material() keeps one
check("each half blanks the whole word", clue(f), "A _____ is slow breathing, seen with opioid overdose.")
f = "{{c1::The {{c2::heart}} has four chambers}} and pumps blood all day long."
check("nested: outer is many words, inner is a word", words(f), ["HEART"])
check("nested clue", clue(f), "The _____ has four chambers and pumps blood all day long.")
f = "The {{c1::lung}} and the {{c1::heart}} sit in the chest, well protected."
check("same number twice: no single answer", words(f), [])
check("unclosed deletion", words("The {{c1::lung sits in the chest with the heart beside it."), [])
f = "The {{c1::heart}} pumps blood. Without a heart, nothing moves through the body."
check("answer masked elsewhere in the clue", "heart" in clue(f).lower(), False)
f = "Beta-{{c1::block}}ers like propranolol; a beta-blocker slows the heart rate down."
check("other forms of the answer masked", clue(f), "Beta-_____ like propranolol; a beta-_____ slows the heart rate down.")
check("mask: plural and stem", cz._mask("One nodule, two nodules, a nodular lump", "nodules"), "One _____, two _____, a nodular lump")
check("mask: not unrelated words", cz._mask("medial and medicine", "medial"), "_____ and medicine")
f = ("The heart is a muscle. " * 12) + "In the chest, the {{c1::heart}} pumps blood all day long, every day of your life."
check("long note: trimmed around the deletion, not a repeat", "pumps blood" in clue(f), True)
check("long note: clue length", len(clue(f)) <= 172, True)
check("space inside the deletion kept", clue("The {{c1::iron }}deficiency is common in young women who menstruate."),
      "The _____ deficiency is common in young women who menstruate.")
check("punctuation inside the deletion", words("Most common cause worldwide is {{c1::anemia.}} It is due to low intake."), ["ANEMIA"])
check("punctuation stays outside the blank", clue("Most common cause worldwide is {{c1::anemia.}} It is due to low intake."),
      "Most common cause worldwide is _____. It is due to low intake.")
f = "The {{c1::thyroid}} uses {{c2,3::iodine}} to make its hormones T3 and T4."
check("multi-card cloze parsed", sorted(set(words(f))), ["IODINE", "THYROID"])
check("multi-card cloze shown as text in other clues", clue(f), "The _____ uses iodine to make its hormones T3 and T4.")
check("multi-card deck words", sorted(cz.words_in("{{c2,3::iodine}} and {{c1::thyroid}}")), ["iodine", "thyroid"])
check("too short a clue", words("{{c1::heart}} rate"), [])
check("no cloze", words("Just a sentence with no deletions in it at all."), [])

# ---- the deck's own words, for checking guesses
got = cz.words_in("The {{c1::hyper}}tension\x1f<b>beta</b>-blockers&nbsp;and <i>pneumo</i>thorax, IL6, café, a cat")
check("deck words", sorted(got), sorted({"beta", "blockers"}))   # hypertension/pneumothorax are too long; 'the', 'cat' too short
got = cz.words_in("{{c1::thyro::gland}}id and {{c2::aorta}}")
check("deck words skip hint seams", sorted(got), ["aorta", "thyroid"])
check("dictionary loads", len(cz._dictionary()) > 50000, True)
check("dictionary words", {"heart", "crane", "tension"} <= cz._dictionary(), True)
check("dictionary lengths", all(4 <= len(w) <= 9 and w.isalpha() and w.islower() for w in cz._dictionary()), True)

# ---- the deck's vocabulary: the most used words, not the first ones alphabetically
anki = types.ModuleType("anki"); anki.__path__ = []
anki_utils = types.ModuleType("anki.utils"); anki_utils.ids2str = lambda ids: "(" + ",".join(map(str, ids)) + ")"
sys.modules["anki"], sys.modules["anki.utils"] = anki, anki_utils


class _DB:
    def __init__(self, notes):
        self.notes = notes

    def all(self, sql):
        ids = [int(x) for x in sql[sql.index("(") + 1:sql.rindex(")")].split(",")]
        return [(i, self.notes[i]) for i in sorted(ids) if i in self.notes]


class _Col:
    def __init__(self, notes):
        self.db = _DB(notes)


notes = {1: "rituximab binds CD20", 2: "rituximab again", 3: "abciximab blocks platelets", 4: "zzqvtab once"}
check("vocab: most used first, dictionary words left out", cz.vocab(_Col(notes), [4, 3, 2, 1], most=2), ["rituximab", "zzqvtab"])

# ---- which games a deck gets: Clozle from a single word (a 1- or 2-card deck too), and the picker names it only then
one = {"words": [{"w": "PROTAMINE", "clue": "Antidote for _____ overdose?"}], "vocab": []}
check("one word: Clozle is offered", "clozle" in cz.offer(one), True)
check("one word: its words go to the game", cz.offer(one)["clozle"]["words"], one["words"])
check("no words: no Clozle, the other four", sorted(cz.offer({"words": []})), ["breakout", "glide", "match", "snake"])
check("picker with Clozle names it", cz.picker_caption(cz.offer(one)), "Pick a game. Clozle uses your own cards.")
check("picker without Clozle doesn't", cz.picker_caption(cz.offer({"words": []})), "Pick a game.")
src = open(ROOT + "/celebrate.py", encoding="utf-8").read()
check("no three-word minimum left", ">= 3" in src[src.index("def offer"):src.index("def play")], False)
gjs = open(ROOT + "/web/games.js", encoding="utf-8").read()
cl = gjs[gjs.index("function clozle(s)"):gjs.index("/* ================================ MATCH")]
check("games.js: once every word is played the run ends with its score, not the same word again",
      ("used.size >= n" in cl, 's.end("Every word played"' in cl, 'label: all ? "Finish"' in cl), (True, True, True))

print(f"{count - fails}/{count} pass" + (" FAIL" if fails else ""))
sys.exit(1 if fails else 0)
