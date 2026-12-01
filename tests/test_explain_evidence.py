"""OpenEvidence's questions (ai.py's evidence_* builders), without Anki: python3 -I test_explain_evidence.py"""
import importlib.util
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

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


CARD = {"q": "The [...] law links preload to stroke volume", "a": "The Frank-Starling law links preload to stroke volume\nExtra: see FA p. 290",
        "cloze": True, "deck": "Cardio", "rules": ai.DEFAULT_SOURCE_RULES, "about": "I'm a medical student.",
        "depth": "Framework", "depth_text": "Give me a framework: where this fits in the bigger topic.", "resources": ["First Aid", "Boards and Beyond"]}
BASIC = dict(CARD, q="Which law links preload to stroke volume?", a="Frank-Starling", cloze=False, about="", depth="Big picture")

# ---- Explain card: a short clinical question about the card
p = ai.evidence_prompt(CARD)
lines = p.split("\n")
check("card: who you are, then the question", lines[0] == "I'm a medical student. Why is this flashcard true, and how does it work?", lines[0])
check("card: cloze labels", lines[1] == "Card (cloze): " + CARD["q"] and lines[2] == "Answer (the full statement): The Frank-Starling law links preload to stroke volume", lines[1:3])
check("card: Extra left out", "Extra" not in p and "FA p. 290" not in p, p)
check("card: depth in a line", lines[3] == ai.EVIDENCE_DEPTH["Framework"] and len(lines) == 4, lines)
check("card: no source rules (it cites by itself)", "Sources:" not in p and "PubMed" not in p, p)
check("card: no study resources", "First Aid" not in p and "Boards and Beyond" not in p, p)
check("card: shorter than the ChatGPT/Claude preset", len(p) < len(ai.template_prompt(CARD)) / 2, (len(p), len(ai.template_prompt(CARD))))
check("card: no blank lines", "\n\n" not in p, repr(p))
check("card: no em dashes", chr(0x2014) not in p, p)
check("card: not sent (no trailing newline)", not p.endswith("\n"), repr(p[-5:]))
p = ai.evidence_prompt(BASIC)
check("basic card: no about, plain labels", p.startswith("Why is this flashcard true, and how does it work?\nCard: Which law")
      and "\nAnswer: Frank-Starling\n" in p and p.endswith(ai.EVIDENCE_DEPTH["Big picture"]), p)
p = ai.evidence_prompt(dict(BASIC, depth="Something else"))
check("unknown depth: no depth line", p.endswith("Answer: Frank-Starling"), p)

# ---- a long card is shortened at a word
long_q = " ".join(["ventricular"] * 200)
p = ai.evidence_prompt(dict(BASIC, q=long_q, a=long_q))
card_line = p.split("\n")[1]
check("long card: capped", len(card_line) <= len("Card: ") + ai.EVIDENCE_MAX + 1, len(card_line))
check("long card: cut at a word", card_line.endswith("ventricular…"), card_line[-30:])

# ---- a selection: your words first, then the card as context
p = ai.evidence_selection_prompt("Frank-Starling", CARD)
lines = p.split("\n")
check("selection: starts with your wording", lines[0] == 'What is "Frank-Starling" and how does it work?', lines[0])
check("selection: about", lines[1] == "I'm a medical student.", lines[1])
check("selection: card as context", lines[2] == "Context, from my flashcard:" and lines[3].startswith("Card (cloze): ") and lines[4].startswith("Answer (the full statement): "), lines)
check("selection: depth last", lines[-1] == ai.EVIDENCE_DEPTH["Framework"], lines[-1])
check("selection: short (no source rules, no resources)", "Sources:" not in p and "First Aid" not in p, p)
check("selection: shorter than the ChatGPT/Claude one", len(p) < len(ai.selection_prompt("Frank-Starling", CARD)) / 2, "")
p = ai.evidence_selection_prompt("  “stroke  volume” ​", CARD)
check("selection: tidied like the others", p.startswith('What is "stroke volume" and how does it work?\n'), p[:60])
p = ai.evidence_selection_prompt(" ".join(["preload"] * 300), CARD)
first = p.split("\n")[0]
check("long selection: capped, with a note", first.endswith('…" and how does it work?') and len(first) < ai.EVIDENCE_MAX + 60
      and p.split("\n")[1] == f"(I selected a longer passage; this is its first {ai.EVIDENCE_MAX} characters.)", p[:120])

# ---- a selection with no card (a deck's study page)
extras = {"about": "", "depth": "Mechanistic", "depth_text": "", "resources": ["First Aid"], "rules": "Cite.", "deck": "Pharm › Autonomics"}
p = ai.evidence_selection_prompt("muscarinic antagonist", None, extras)
check("no card: question, deck, depth", p == 'What is "muscarinic antagonist" and how does it work?\n'
      "It's from my Pharm › Autonomics deck.\n" + ai.EVIDENCE_DEPTH["Mechanistic"], repr(p))
p = ai.evidence_selection_prompt("muscarinic antagonist", None, {})
check("no card, no settings: just the question", p == 'What is "muscarinic antagonist" and how does it work?', repr(p))

# ---- a question you asked your assistant
check("question: about + question", ai.evidence_question("  first-line treatment for stable angina? ", "I'm a nurse.")
      == "I'm a nurse. first-line treatment for stable angina?", ai.evidence_question("first-line treatment for stable angina?", "I'm a nurse."))
check("question: no about", ai.evidence_question("dose of aspirin in ACS?") == "dose of aspirin in ACS?", "")

print(f"{count - fails}/{count} passed" + (f", {fails} FAILED" if fails else ""))
sys.exit(1 if fails else 0)
