"""'Explain' for selected text (ai.py's selection prompt builder), without Anki: python3 -I test_explain_selection.py"""
import importlib.util
import sys
import types

import os as _os
ROOT = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))

# load ai.py with Anki stubbed out (only names used later)
aqt = types.ModuleType("aqt")
aqt.mw = None
sys.modules["aqt"] = aqt
pkg = types.ModuleType("lumen"); pkg.__path__ = []; sys.modules["lumen"] = pkg
sys.modules["lumen.util"] = types.SimpleNamespace(answer_only=lambda s: s, conf=lambda: {}, strip=lambda s, n=0: s)
spec = importlib.util.spec_from_file_location("lumen.ai", ROOT + "/ai.py")
ai = importlib.util.module_from_spec(spec); sys.modules["lumen.ai"] = ai; spec.loader.exec_module(ai)

fails = 0
count = 0


def check(name, cond, detail=""):
    global fails, count
    count += 1
    if not cond:
        fails += 1
        print(f"FAIL {name}: {detail}")


CARD = {"q": "The {{c1::Frank-Starling}} law links preload to stroke volume", "a": "Frank-Starling law: more stretch, stronger beat",
        "cloze": True, "deck": "Cardio", "rules": "Cite sources.", "about": "I'm a second year medical student.",
        "depth": "Standard", "depth_text": "Clear and concise.", "resources": ["First Aid", "Boards and Beyond"]}

# ---- the question starts exactly with: What is "<selection>" and how does it work?
p = ai.selection_prompt("Frank-Starling", CARD)
check("starts with the question", p.startswith('What is "Frank-Starling" and how does it work?\n'), p[:80])
check("card is background", "For background, the whole card:" in p and CARD["q"] in p and CARD["a"] in p, p)
check("cloze labels", "Card (cloze): " in p and "Answer (the full statement): " in p, p)
check("focus line", "Focus on the part I selected." in p, p)
check("about after the question", p.index(CARD["about"]) > p.index("how does it work?"), p)
check("depth, resources, rules", "How I'd like it (standard): Clear and concise." in p and "First Aid, Boards and Beyond" in p
      and "Sources: Cite sources." in p, p)
check("no em dashes", chr(0x2014) not in p, p)
check("nothing sent automatically (no trailing newline)", not p.endswith("\n"), repr(p[-5:]))

# ---- selection tidying: whitespace, nbsp, zero-width marks, MathJax private glyphs, its own quotes
p = ai.selection_prompt("  preload\n and​  afterload ", CARD)
check("whitespace collapsed", p.startswith('What is "preload and afterload" and how does it work?'), p[:80])
p = ai.selection_prompt("“stroke volume”", CARD)
check("own quotes dropped", p.startswith('What is "stroke volume" and how does it work?'), p[:80])
check("empty selection", ai.clean_selection(" ​\n ")[0] == "", "")

# ---- a long selection is capped (at a word) with a note
long = " ".join(["ventricular"] * 400)
p = ai.selection_prompt(long, CARD)
first = p.split("\n")[0]
check("long: still the question", first.startswith('What is "ventricular') and first.endswith('…" and how does it work?'), first[-60:])
check("long: capped", len(first) < ai.SELECTION_MAX + 60, len(first))
check("long: note", f"this is its first {ai.SELECTION_MAX} characters" in p, p[:200])
check("long: no mid-word cut", '…"' in first and "ventricular…" in first, first[-40:])
text, cut = ai.clean_selection("short one")
check("short not cut", (text, cut) == ("short one", False), (text, cut))

# ---- no card (the study page): settings only, with the deck when known
extras = {"about": "", "depth": "Brief", "depth_text": "A few lines.", "resources": [], "rules": "", "deck": "Pharm › Autonomics"}
p = ai.selection_prompt("muscarinic antagonist", None, extras)
check("no card: question first", p.startswith('What is "muscarinic antagonist" and how does it work?'), p[:80])
check("no card: deck", "It's from my Anki deck Pharm › Autonomics." in p and "For background" not in p, p)
check("no card: no blank about line", "\n\n\n" not in p, repr(p))

# ---- the menu label: first ~30 characters, whole words
check("label short", ai.selection_label("ACE inhibitors") == "ACE inhibitors", ai.selection_label("ACE inhibitors"))
lab = ai.selection_label("angiotensin converting enzyme inhibitors cause a dry cough")
check("label cut at a word", lab == "angiotensin converting enzyme…", lab)
check("label empty", ai.selection_label("   ") == "", "")

# ---- Google, Search mode (Profile > Explain > Google: Search): the same question, shortened for a search
check("google short", ai.selection_query("Frank-Starling", mode="search") == "what is Frank-Starling and how does it work",
      ai.selection_query("Frank-Starling", mode="search"))
q = ai.selection_query(" ".join(f"w{i}," for i in range(60)), mode="search")
check("google long", q.startswith("what is w0, w1,") and q.endswith("w23 and how does it work") and len(q.split()) == 31, q)


# ---- Google, AI Mode (the default): the whole card
class Note:
    def __init__(self, fields, cloze):
        self.f, self.cloze = fields, cloze

    def keys(self):
        return list(self.f)

    def __getitem__(self, k):
        return self.f[k]

    def note_type(self):
        return {"type": 1 if self.cloze else 0}


class Card:
    def __init__(self, fields, cloze=False, ord=0):
        self._n, self.ord = Note(fields, cloze), ord
        self._t = {"qfmt": "{{cloze:Text}}", "afmt": "{{cloze:Text}}<br>{{Back Extra}}"} if cloze else \
            {"qfmt": "{{Front}}", "afmt": "{{FrontSide}}<hr id=answer>{{Back}}<br>{{Extra}}"}

    def note(self):
        return self._n

    def template(self):
        return self._t


from urllib.parse import parse_qs, urlparse  # noqa: E402

check("default mode is AI Mode", ai.google_mode() == "ai", ai.google_mode())
ai.conf = lambda: {"google_mode": "search"}   # (ai.py imported conf by name)
check("search mode from config", ai.google_mode() == "search", ai.google_mode())
ai.conf = lambda: {"google_mode": "nonsense"}
check("unknown mode is AI Mode", ai.google_mode() == "ai", ai.google_mode())
ai.conf = lambda: {}

# the URL: udm=50 for AI Mode, encoded; classic search without it
u = ai.google_url('What is "Na+/K+ ATPase" & why? 100% sure', "ai")
qs = parse_qs(urlparse(u).query)
check("ai url", u.startswith("https://www.google.com/search?udm=50&q=") and qs["udm"] == ["50"]
      and qs["q"] == ['What is "Na+/K+ ATPase" & why? 100% sure'], u)
check("ai url encoded", " " not in u and "&why" not in u and "+/K" not in u, u)
u = ai.google_url("frank starling law", "search")
check("search url unchanged", u == "https://www.google.com/search?q=frank+starling+law", u)

# a long cloze card: every word of it, blanks filled, Extra left out, then the question
words = [f"word{i}" for i in range(120)]
text = " ".join(words[:60]) + " {{c1::Frank-Starling}} " + " ".join(words[60:]) + " and {{c2::stroke volume::SV}} rises."
long_cloze = Card({"Text": text, "Back Extra": "EXTRA NOTE"}, cloze=True)
q = ai.google_ai_question(long_cloze)
check("cloze: whole card", all(w in q for w in words) and "Frank-Starling" in q and "stroke volume rises." in q and "{{" not in q, q)
check("cloze: no Extra", "EXTRA" not in q, q)
check("cloze: question last", q.endswith("stroke volume rises. Why is this true, and how does it work?"), q[-80:])
check("cloze: no cut note", "longer card" not in q, q)
ai.current_card = lambda: long_cloze
check("google_query AI Mode", ai.google_query() == q, ai.google_query())
cls = ai.google_query(mode="search")
check("google_query Search unchanged", cls.endswith(", why and how does this work?") and len(cls.split()) <= 32 and "Frank-Starling" in cls, cls)
ai.conf = lambda: {"google_mode": "search"}
check("google_query Search from config", ai.google_query() == cls, ai.google_query())
check("selection Search from config", ai.selection_query("Frank-Starling", long_cloze) == "what is Frank-Starling and how does it work", "")
ai.conf = lambda: {}
check("pubmed words unchanged", len(ai.google_query(why=False).split()) <= 18, ai.google_query(why=False))

# a long basic card: its question and every answer field the back shows (as card_fact)
basic = Card({"Front": "What does the Frank-Starling law say " + " ".join(words[:50]) + "?",
              "Back": "Stroke volume rises with preload " + " ".join(words[50:]), "Extra": "EXTRA NOTE"})
q = ai.google_ai_question(basic)
check("basic: whole card", all(w in q for w in words) and q.startswith("What does the Frank-Starling law say") and "? Stroke volume" in q, q)
check("basic: question last", q.endswith("word119 EXTRA NOTE. Why is this true, and how does it work?"), q[-80:])
q = ai.google_ai_question(Card({"Front": "Frank-Starling law", "Back": "More stretch, stronger beat"}))
check("short basic", q == "Frank-Starling law: More stretch, stronger beat. Why is this true, and how does it work?", q)

# a very long card: cut at a word near 1500 characters, with a note
huge = Card({"Text": "{{c1::Preload}} " + " ".join(["ventricular"] * 400), "Back Extra": ""}, cloze=True)
q = ai.google_ai_question(huge)
body = q.split(" (This is")[0]
check("huge: capped", len(body) <= ai.GOOGLE_MAX + 1 and body.endswith("ventricular\u2026"), (len(body), body[-30:]))
check("huge: note", f"(This is the first {ai.GOOGLE_MAX} characters of a longer card.) Why is this true, and how does it work?" in q, q[-120:])
check("huge: url fits", len(ai.google_url(q, "ai")) < 4000, len(ai.google_url(q, "ai")))

# a highlighted phrase: your words first, then the card as context
q = ai.selection_query("Frank-Starling", long_cloze, mode="ai")
check("sel ai: your words first", q.startswith('What is "Frank-Starling" and how does it work? Context, from my flashcard: word0 '), q[:120])
check("sel ai: whole card", all(w in q for w in words) and q.endswith("stroke volume rises."), q[-60:])
check("sel ai: no card", ai.selection_query("preload", None, mode="ai") == 'What is "preload" and how does it work?', "")
q = ai.selection_query(" ".join(["afterload"] * 200), huge, mode="ai")
check("sel ai: capped", len(q) < ai.GOOGLE_MAX + 200 and q.endswith("(The card goes on; this is its first part.)"), (len(q), q[-80:]))
check("sel default is AI Mode", ai.selection_query("preload").startswith('What is "preload"'), ai.selection_query("preload"))
check("google: no em dashes", "\u2014" not in ai.google_ai_question(long_cloze) + ai.selection_query("x", basic, mode="ai"), "")

# the study page: a deck's name as a topic (no Default, filtered decks, "#AK_..." parts or version numbers)
class _Decks:
    names = {1: "Default", 2: "USMLE::Cardiology::Heart_failure", 3: "#AK_Step1_v12::#B&B::Cardio", 4: "Filtered Deck 1",
             5: "Med::v12::Renal"}
    def name(self, did): return self.names[did]
ai.mw = types.SimpleNamespace(col=types.SimpleNamespace(decks=_Decks()), state="overview")
check("deck: Default says nothing", ai.deck_topic(1) is None, ai.deck_topic(1))
check("deck: path, underscores", ai.deck_topic(2) == "USMLE \u203a Cardiology \u203a Heart failure", ai.deck_topic(2))
check("deck: AnKing tags skipped", ai.deck_topic(3) == "Cardio", ai.deck_topic(3))
check("deck: filtered", ai.deck_topic(4) is None, ai.deck_topic(4))
check("deck: version numbers skipped", ai.deck_topic(5) == "Med \u203a Renal", ai.deck_topic(5))
check("deck google ai", ai.deck_google("Cardio", "ai").startswith("I'm studying Cardio."), ai.deck_google("Cardio", "ai"))
check("deck google search", ai.deck_google("Med \u203a Renal", "search") == "Med Renal key concepts overview", ai.deck_google("Med \u203a Renal", "search"))
check("deck question", "Cardio" in ai.deck_question("Cardio") and "\u2014" not in ai.deck_question("Cardio"), "")
check("google base is one constant", ai.google_url("x", "ai").startswith(ai.GOOGLE + "/search?udm=50&q="), "")
ai.mw = None

print(f"{count - fails}/{count} passed" + (f", {fails} FAILED" if fails else ""))
sys.exit(1 if fails else 0)
