"""How the assistant understands requests, without Anki: python3 -I tests/test_assistant_commands.py

1. The corpus (tests/data/pip_corpus.json): how students actually ask, casual, misspelled, several things at once,
   ambiguous and dangerous ones. Every phrasing goes through the local path (intent.parse, no AI) on a made-up
   collection with an AnKing deck, school decks and AnKing-style tags, and the chosen tool and its arguments are
   checked. The score is printed; every phrasing must pass.
2. The AI path: the tool list and system prompt the model gets (assistant.TOOLS, RULES, COMMANDS, the looked-up
   names for the last message), with a mocked model: no network.
3. The session: a request typed with no AI becomes a "Do it" card, then a change, then undo, on a fake Anki.
"""
import datetime
import importlib.util
import json
import os
import re
import sys
import time
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = 0
count = 0


def check(name, got, want):
    global fails, count
    count += 1
    if got != want:
        fails += 1
        print(f"FAIL {name}: got {got!r}, want {want!r}")


pkg = types.ModuleType("lumen")
pkg.__path__ = [ROOT]
sys.modules["lumen"] = pkg


def load(name):
    spec = importlib.util.spec_from_file_location("lumen." + name, os.path.join(ROOT, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["lumen." + name] = mod
    spec.loader.exec_module(mod)
    return mod


intent = load("intent")
check("pure: no Anki imported", [m for m in sys.modules if m == "aqt" or m.startswith(("aqt.", "anki"))], [])

# ---------------------------------------------------------------- a made-up collection
DECKS = [(1, "Default"), (10, "AnKing Step Deck"), (20, "Pharmacology"), (30, "Step 1"), (31, "Step 1::Cardio"),
         (32, "Step 1::Renal"), (33, "Step 1::Pulm"), (40, "Lecture Cards"), (41, "Lecture Cards::Week 4"),
         (50, "Sketchy Micro"), (70, "Zanki Biochem"), (80, "Shelf"), (81, "Shelf::Renal")]
FILTERED = [(60, "Custom Study Session")]
TAGS = """#AK_Step1_v12::^Systems::Cardiovascular::Pharmacology::Beta_Blockers
#AK_Step1_v12::^Systems::Cardiovascular::Pathology
#AK_Step1_v12::^Systems::Cardiovascular::Physiology
#AK_Step1_v12::^Systems::Renal::Pharmacology::Diuretics
#AK_Step1_v12::^Systems::Renal::Physiology
#AK_Step1_v12::^Systems::Renal::Pathology
#AK_Step1_v12::^Systems::Microbiology::Bacteria
#AK_Step1_v12::^Systems::Microbiology::Viruses
#AK_Step1_v12::^Systems::Respiratory::Pathology
#AK_Step1_v12::^Systems::Gastrointestinal::Liver
#AK_Step1_v12::^Systems::Hematology_Oncology::Anemia
#AK_Step1_v12::^Systems::Neurology::Seizures
#AK_Step1_v12::^Systems::Endocrine::Diabetes
#AK_Step1_v12::^Systems::Biochemistry::Metabolism
#AK_Step1_v12::#B&B::09_Pharm::05_Beta_blockers
#AK_Step1_v12::#Sketchy::Micro::Bacteria
#AK_Step1_v12::#Sketchy::Pharm
#AK_Step1_v12::#FirstAid::12_Cardio
#AK_Step1_v12::#UWorld::Step::957
#AK_Step1_v12::#UWorld::Step::1043
#AK_Step1_v12::#UWorld::Step::2201
#AK_Step1_v12::^Other::^HighYield
#AK_Step2_v12::^Systems::Cardiovascular
#AK_Step2_v12::^Systems::Renal
Pharm::Antibiotics
leech
marked
!AK_UpdateTags::Step1decks""".split("\n")


def world(ctx="home"):
    """The made-up collection seen from `ctx`: home, review, browse, overview, focus, last (Pip's last change was a move
    that found 3 suspended cards), lastsusp (Pip just suspended 2 leeches), lastflag (reviewing, Pip just flagged this card
    red), lastdue (Pip just showed tomorrow's reviews), twofd (two filtered decks); "@2026-11-29" after it sets Anki's
    today (Wed 25 Nov 2026 otherwise)."""
    ctx, _, day = ctx.partition("@")
    base = {"lastsusp": "home", "lastflag": "review", "lastdue": "home", "twofd": "home"}.get(ctx, ctx)
    w = world_of(base)
    if ctx == "lastsusp":
        w["last"] = {"query": "tag:leech", "label": "Leeches", "suspended_query": "cid:5,6", "suspended": 2}
    elif ctx == "lastflag":
        w["last"] = {"query": "cid:111", "label": "This card"}
    elif ctx == "lastdue":
        w["last"] = {"query": "prop:due=1", "label": "reviews due tomorrow", "shown": "reviews due tomorrow"}
    elif ctx == "twofd":
        w["decks"] = w["decks"] + [{"id": 61, "name": "Leech Cram", "filtered": True}]
    if day:
        w["today"] = day
    return w


def world_of(ctx):
    w = {"decks": [{"id": i, "name": n, "filtered": False} for i, n in DECKS] + [{"id": i, "name": n, "filtered": True} for i, n in FILTERED],
         "tags": TAGS, "state": "deckBrowser", "deck": "AnKing Step Deck", "card": None, "selected": 0, "where": "main",
         "focus": False, "today": "2026-11-25", "last": {}, "goal": 150, "name": "Pip", "cram": {"supported": True, "active": False},
         "themes": ["pines", "system", "glass", "midnight", "sakura", "forest", "fjord", "ember"]}
    if ctx == "review":
        w.update(state="review", deck="Pharmacology", card={"cid": 111, "nid": 222, "deck": "Pharmacology"})
    elif ctx == "browse":
        w.update(selected=5, where="Browse")
    elif ctx == "overview":
        w.update(state="overview", deck="Pharmacology")
    elif ctx == "focus":
        w.update(focus=True)
    elif ctx == "last":
        w.update(last={"query": "tag:leech", "label": "Leeches", "suspended_query": "cid:5,6,7", "suspended": 3})
    return w


# ---------------------------------------------------------------- 1. the corpus, through the local path
_SEARCH_KEYS = ("tag:", "deck:", "is:", "prop:", "rated:", "flag:", "cid:", "nid:", "uworld:", "amboss:", "qid:", "added:", "lumen:selected")


def card_text(q: str) -> list:
    """The card-text words in a search (anything that isn't a deck, tag, state or id): "tag:leech maybe" -> ["maybe"]."""
    out = []
    for tok in re.findall(r'"[^"]*"|[^\s()]+', q):
        t = tok.lstrip("-").strip('"')
        if t and t not in ("OR", "AND") and not t.startswith(_SEARCH_KEYS):
            out.append(tok)
    return out


def matches(plan: dict, want, text_ok: bool = False) -> str:
    """'' when the plan is what the corpus expects, else why not. A change may only search card text when the row says
    so (text_ok): otherwise a leftover word ("em", "maybe", "evening") narrowed or widened it."""
    if isinstance(want, list) and want and isinstance(want[0], str) and want[0] in ("ask", "say", "none"):
        if plan["kind"] != want[0]:
            return f"kind {plan['kind']} ({plan.get('intent')}: {[(s['tool'], s['args']) for s in plan['steps']] or plan['text'][:80]})"
        if len(want) > 1 and plan.get("intent") != want[1]:
            return f"intent {plan.get('intent')}"
        return ""
    steps = want if want and isinstance(want[0], list) else [want]
    if plan["kind"] != "do":
        return f"kind {plan['kind']} ({plan.get('intent')}): {plan['text'][:90]}"
    if len(plan["steps"]) != len(steps):
        return f"{len(plan['steps'])} steps: {[(s['tool'], s['args']) for s in plan['steps']]}"
    for got, (tool, args, has) in zip(plan["steps"], steps):
        if got["tool"] != tool:
            return f"tool {got['tool']} {got['args']}"
        for k, v in args.items():
            if got["args"].get(k) != v:
                return f"{tool}.{k} = {got['args'].get(k)!r} (want {v!r}); args {got['args']}"
        q = str(got["args"].get("query", ""))
        for h in has:
            if h not in q:
                return f"{tool} query lacks {h!r}: {q}"
        if not text_ok and got["tool"] in intent._CHANGES and card_text(q):
            return f"{tool} searches card text {card_text(q)}: {q}"
    return ""


def left_out(q: str) -> str:
    """The parts of a search that leave cards out ("-(...)", '-"tag:x"', "-tag:x"), as one string."""
    return " ".join(m.group(0) for m in re.finditer(r'(?:^|(?<=[\s(]))-(?:\((?:[^()]|\([^()]*\))*\)|"[^"]*"|\S+)', q))


def judge(item: dict, plan: dict) -> str:
    """'' when the plan is the row's answer or one of its other accepted answers ("alt": a question is often fine too),
    and the row's own checks hold: "excl" words sit in a left-out part of the search, "forbid" names no step's tool or
    query text, "tags_any" is in the tags added or removed."""
    why = ""
    for want in [item["want"]] + item.get("alt", []):
        why_one = matches(plan, want, item.get("text_ok", False))
        if not why_one and plan["kind"] == "do":
            q = next((str(st["args"].get("query", "")) for st in plan["steps"] if st["args"].get("query")), "")
            tags = " ".join(str(st["args"].get("tags", "")) for st in plan["steps"])
            why_one = next((f"{w!r} is not left out: {q}" for w in item.get("excl", []) if w not in left_out(q)), "") \
                or next((f"forbidden {f!r}" for f in item.get("forbid", []) if any(f in (st["tool"], str(st["args"].get("query", "")))
                                                                                    for st in plan["steps"])), "") \
                or (f"tags {tags!r}" if item.get("tags_any") and not any(t in tags for t in item["tags_any"]) else "")
        if not why_one:
            return ""
        why = why or why_one
    return why


with open(os.path.join(ROOT, "tests", "data", "pip_corpus.json"), encoding="utf-8") as f:
    CORPUS = json.load(f)
check("corpus has 150+ phrasings", len(CORPUS) >= 150, True)
ok = 0
for item in CORPUS:
    plan = intent.parse(item["say"], world(item.get("ctx", "home")))
    why = judge(item, plan)
    if why:
        print(f"FAIL corpus [{item.get('ctx', 'home')}] {item['say']!r}: {why}")
    else:
        ok += 1
count += 1
if ok != len(CORPUS):
    fails += 1
print(f"corpus: {ok}/{len(CORPUS)} understood without AI")

# every choice it offers (a question's buttons, a next step) is itself a request it understands, and where the corpus
# says so ("chips_want": one [tool, args] for every chip, or one per chip) it keeps the values: "1,000" stays 1000
for item in CORPUS:
    w = world(item.get("ctx", "home"))
    plan = intent.parse(item["say"], w)
    chips = plan.get("chips", []) + (plan.get("after") or {}).get("chips", [])
    want_c = item.get("chips_want")
    if want_c:
        check(f"{item['say']!r} offers choices", bool(chips), True)
    for i, ch in enumerate(chips):
        if ch["ask"].endswith(" "):   # (one you finish typing: "make a filtered deck of ")
            continue
        got = intent.parse(ch["ask"], w)
        check(f"chip {ch['label']!r} (from {item['say']!r}) is understood", got["kind"] in ("do", "ask"), True)
        if want_c:
            tool, args = want_c[i] if isinstance(want_c[0], list) else want_c
            st = got["steps"][0] if got["steps"] else {"tool": got["kind"], "args": {}}
            check(f"chip {ch['label']!r} (from {item['say']!r}) keeps the values",
                  (st["tool"], {k: st["args"].get(k) for k in args}), (tool, args))

# review findings, beyond the corpus: deleting a deck others share a name with asks; the AI is told about "don't" and "except"
w2 = world()
w2["decks"] = w2["decks"] + [{"id": 90, "name": "Cardio Shelf", "filtered": False}]
p2 = intent.parse("delete my cardio deck", w2)
check("delete: two decks called cardio, so it asks", (p2["kind"], [c["label"] for c in p2["chips"]]), ("ask", ["Step 1 › Cardio", "Cardio Shelf"]))
check("delete: the deck's full name needs no question", intent.parse("delete the deck Step 1::Cardio", w2)["steps"][0]["args"], {"deck": "Step 1::Cardio"})
h = intent.hints("don't suspend my pharm cards", world())
check("AI hint: a request not to do something", any("NOT to do that" in x for x in h), True)
h = intent.hints("unsuspend everything but the leeches", world())
check("AI hint: what to leave out", h[:1], ["“but the leeches” = leave those out: add -tag:leech to the search"])
check("compound: each change carries the same request id", len({st["args"].get("request") for st in intent.parse(
    "unsuspend my leeches and flag them blue", world())["steps"]} - {None}), 1)
check("single change: no request id", "request" in intent.parse("suspend my leeches", world())["steps"][0]["args"], False)

# final gate: words a student types are theirs (the typo fixer leaves ordinary words alone and never touches a name)
check("typo fixer: ordinary words stay", intent.normalize("times read real pick parts starts leaving purpose suspect correct earlier redo"),
      "times read real pick parts starts leaving purpose suspect correct earlier redo")
check("typo fixer: still fixes command words", intent.normalize("suspnd tmrw flagg blu"), "suspend tomorrow flag blue")
check("a tag name typed is kept", [intent.normalize(x) for x in ("tag my leeches with redo", "add the redo tag to these", "a deck called Redo")],
      ["tag my leeches with redo", "add the redo tag to these", "a deck called Redo"])
check("'em is them; EM in capitals is a name; w/ is with", [intent.normalize(x) for x in ("flag em all", "my EM cards", "deck w/ 50 cards")],
      ["flag them all", "my EM cards", "deck with 50 cards"])
check("listed sets are either one, stacked words both", [intent._filter_set(x)[0] for x in (
    "my leeches and the new ones", "red-flagged leeches", "overdue, new or learning", "cards that are new and red flagged")],
    ["(tag:leech OR is:new)", "tag:leech flag:1", "(prop:due<0 OR is:new OR is:learn)", "is:new flag:1"])
check("...and say so", [intent._filter_set(x)[1] for x in ("my leeches and the new ones", "red-flagged leeches", "the ones i keep failing")],
      ["leeches and new cards", "red-flagged leeches", "cards you keep failing"])
hf = intent.parse("suspend my heart failure cards", world())
check("a change on leftover card text asks, with the card text one tap away", (hf["kind"], [(c["label"], c["ask"]) for c in hf["chips"]][:1]),
      ("ask", [("Cards containing “heart failure”", "suspend cards containing heart failure")]))
check("a 1 to 3 letter word is never a change's search", [intent.parse(x, world())["kind"] for x in ("suspend my EM cards", "bury the ob ones", "flag my im cards red")],
      ["ask", "ask", "ask"])
mv = intent.parse("push tomorrow's reviews to friday", world("review"))
check("from one day to another: the title says both", mv["title"], "Move tomorrow's reviews to Friday 27 Nov")
check("postpone one day: singular", intent.parse("push all my reviews to tomorrow", world())["title"], "Postpone reviews 1 day")
check("the same change said twice is one step", len(intent.parse("not today, bury it", world("review"))["steps"]), 1)
fri = world()
fri["today"] = "2026-11-27"   # (a Friday)
check("on a Friday, friday's reviews are today's", [(s["tool"], s["args"]) for s in intent.parse("push friday's reviews to monday", fri)["steps"]],
      [("set_due", {"query": "is:due", "days": "3"})])
check("a name is quoted back as typed", "“IM”" in intent.parse("suspend all my IM cards", world("review"))["text"], True)
check("'this deck' on the decks page is asked about before a delete", intent.parse("delete this deck", world())["intent"], "which_deck")


def _steps(say, ctx):
    return [(s["tool"], s["args"]) for s in intent.parse(say, world(ctx))["steps"]]


# why they ask, said beside a request, is never a step of its own (and never changes the request's cards)
_why_bad = [(ask, why) for ask, ctx in (("flag this red", "review"), ("suspend my leeches", "home"), ("bury this", "review"))
            for why in ("i always forget it", "i just reset them", "i'm sick of it", "i'm done with them", "it's wrecking my retention",
                        "they're due tomorrow", "that's all", "i'll come back to it", "i never remember it", "this is a duplicate")
            if _steps(f"{ask}, {why}", ctx) != _steps(ask, ctx)]
check("a reason after a request is not a request", _why_bad, [])
_why_first = [(why, ask) for why in ("i always forget this", "i'm sick of this one", "it's a duplicate", "that's wrong")
              for ask in ("flag it", "suspend it", "bury it") if _steps(f"{why}, {ask}", "review") != _steps(f"{ask}", "review")]
check("a reason before a request is not a request", _why_first, [])
# "this card from pharm" is still the card on screen; "that card about digoxin" is one to find
check("this card, wherever it came from", [_steps(x, "review")[0][1]["query"] for x in (
      "move this card from pharm to Shelf", "suspend this card from cardio", "bury this card on renal", "move that card from step 1 to shelf")],
      ["cid:111"] * 4)
check("that card about X is a search", _steps("show me that card about digoxin", "review"), [("browse", {"query": "digoxin"})])
# "everything i failed" is some of them (today's misses), never every card; words it can't read are asked about
check("everything I <did> is never all your cards", [(_steps(x, "home") or [("ask", {})])[0][1].get("query") for x in (
      "suspend everything i failed", "flag everything i missed red", "suspend all the cards i got wrong", "suspend everything i pressed",
      "unsuspend everything i suspended today", "suspend everything i got right")],
      ["rated:1:1", "rated:1:1", "rated:1:1", None, None, None])
check("...but everything is", _steps("suspend everything i've got", "home"), [("suspend_cards", {"query": "deck:*"})])
check("a timer that isn't a pomodoro is still a timer", [_steps(x, "home") for x in ("start a timer, no pomodoro", "start a timer without pomodoro")],
      [[("focus_timer", {"action": "start"})]] * 2)
check("deck settings are that deck's options", [_steps(x, c) for x, c in (("deck settings", "overview"), ("this deck's settings", "overview"),
                                                                          ("deck settings for pharm", "home"))],
      [[("open_deck_options", {"deck": "Pharmacology"})]] * 3)
check("...and asked about on the decks page", intent.parse("deck settings", world())["intent"], "which_deck")
check("a name after 'to' is kept", _steps("rename the deck pharm to ok", "home"), [("rename_deck", {"deck": "Pharmacology", "new_name": "ok"})])

# gate round 3: what they got wrong on another day is that day's (Anki searches by the day you pressed Again), a day it
# can't search is asked about, and none of it is ever today's
def _q_on(say, today, ctx="home"):
    w = world(ctx)
    w["today"] = today
    p = intent.parse(say, w)
    return p["steps"][0]["args"].get("query") if p["kind"] == "do" else p["kind"]


check("missed on a day: that day, counted back from today", [_q_on(x, t) for x, t in (
    ("suspend the cards i missed on monday", "2026-11-25"),      # (a Wednesday: Monday was 2 days ago)
    ("suspend the cards i missed on sunday", "2026-11-23"),      # (a Monday: Sunday was yesterday)
    ("suspend the cards i missed on monday", "2026-11-23"),      # (a Monday: today's or last week's, so it asks)
    ("suspend the cards i missed last monday", "2026-11-25"),    # (this week's or last week's: asks)
    ("suspend the cards i missed 3 days ago", "2026-11-25"),
    ("suspend everything i failed this month", "2026-11-01"),
    ("suspend everything i failed this month", "2026-11-25"),
    ("suspend the cards i missed on the 28th", "2026-11-25"),    # (the 28th hasn't come this month: October's)
    ("flag everything i failed since monday blue", "2026-11-25"),
    ("suspend the cards i missed in the last 10 days", "2026-11-25"),
    ("suspend the cards i missed last week", "2026-11-25"),
    ("suspend the cards i missed last month", "2026-11-25"),     # (October, or the last 30 days: asks)
    ("suspend the cards i missed on monday and tuesday", "2026-11-25"),
    ("suspend the cards i missed this morning", "2026-11-25"))],
    ["rated:3:1 -rated:2:1", "rated:2:1 -rated:1:1", "ask", "ask", "rated:4:1 -rated:3:1", "rated:1:1", "rated:25:1",
     "rated:29:1 -rated:28:1", "rated:3:1", "rated:10:1", "rated:7:1", "ask", "ask", "ask"])
check("...a day said is never read as today's", [_q_on(x, "2026-11-25") for x in (
    "flag the cards i failed on friday red", "tag everything i got wrong on monday with redo", "show me what i got wrong last week",
    "make a filtered deck of the cards i missed on monday")], ["rated:6:1 -rated:5:1", "rated:3:1 -rated:2:1", "rated:7:1", "rated:3:1 -rated:2:1"])
check("...and is not the day they move to", _steps("push the cards i missed on monday to friday", "home"),
      [("set_due", {"query": "rated:3:1 -rated:2:1", "days": "2"})])
check("...a filtered deck of them is named after the day", intent.parse("make a filtered deck of the cards i missed on monday", world())["steps"][0]["args"]["name"],
      "Missed Monday 23 Nov")
_wq = intent.parse("flag everything i failed last month purple", world())
check("...a day it can't search: asked, with the days it can one tap away (colour kept)", (_wq["kind"], [c["ask"] for c in _wq["chips"]]),
      ("ask", ["flag the cards i got wrong today purple", "flag the cards i got wrong in the last 7 days purple"]))
check("...the AI is told the same", (intent.hints("suspend the cards i missed on monday", world()),
                                     any("rated:1:1" in h for h in intent.hints("suspend everything i failed last month", world()))),
      (["“on monday” = rated:3:1 -rated:2:1"], False))
check("'catch me up on what i missed' is reviews not done, not Again presses", _steps("catch me up on everything i missed last week", "home"),
      [("take_a_break", {"mode": "catch_up"})])
# cards not studied for a time: reviewed cards with no answer since; "in a while" asks how long (never every new card)
check("not studied for a time", [_q_on(x, "2026-11-25") for x in (
    "suspend the cards i haven't studied in 2 weeks", "make a filtered deck of cards i haven't reviewed in a month",
    "suspend the cards i haven't studied in a while", "suspend the cards i haven't seen", "suspend the cards i haven't seen in cardio")],
    ["-is:new -rated:14", "-is:new -rated:30", "ask", "is:new", 'is:new ("deck:Step 1::Cardio" OR "tag:#AK_Step1_v12::^Systems::Cardiovascular" '
                                                                 'OR "tag:#AK_Step2_v12::^Systems::Cardiovascular")'])
# a timer they don't want is never started, whatever they call it
check("a negated timer never starts one", [[t for t, _a in _steps(x, "home")] for x in (
    "turn on focus without the pomodoro timer", "focus mode, no pomodoro timer", "turn on focus but no study timer",
    "turn on focus mode without a 25 minute timer", "turn on focus, i don't want a timer", "focus mode, i don't need a timer")],
    [["set_focus_mode"]] * 6)
check("...and a timer they do want still starts", [_steps(x, "home") for x in ("start a 25 min timer, not a pomodoro", "turn on focus and start a timer")],
      [[("focus_timer", {"action": "start", "minutes": 25})], [("set_focus_mode", {"on": True}), ("focus_timer", {"action": "start"})]])
# a take-back that starts the message: the request after it is done, and nothing is undone
check("'scratch that, <request>' does the request", [_steps(x, c) for x, c in (
    ("scratch that, suspend my leeches", "home"), ("scratch that, just flag it", "review"), ("scrap that, flag my leeches red", "home"),
    ("never mind, bury this", "review"), ("forget that, just bury it", "review"), ("scratch that bury it", "review"))],
    [[("suspend_cards", {"query": "tag:leech"})], [("flag_cards", {"query": "cid:111", "flag": 1})], [("flag_cards", {"query": "tag:leech", "flag": 1})],
     [("bury_cards", {"query": "cid:111"})], [("bury_cards", {"query": "cid:111"})], [("bury_cards", {"query": "cid:111"})]])
check("...'scrap that card' never offers to undo an earlier change", [intent.parse(x, world("review"))["kind"] for x in (
    "scrap that card", "scratch that card", "never mind that card", "scratch that one")], ["say", "none", "say", "say"])
check("...'scratch that' alone and 'scratch that last change' still do what they did", (
    intent.parse("scratch that", world())["intent"], _steps("scratch that last change", "home")),
    ("nevermind", [("undo_pip_changes", {"count": 1, "last_request": True})]))
# "the cards you just suspended" are some of the suspended cards, which Anki can't tell apart: asked, never all of them
_us = [intent.parse(x, world(c)) for x, c in (("unsuspend the cards you just suspended", "last"), ("bring back the ones you just suspended", "last"),
                                             ("unsuspend the cards i suspended by mistake", "home"), ("unsuspend what you suspended", "home"),
                                             ("unsuspend the cards i suspended because they were too hard", "home"))]
check("unsuspend what you just suspended: asked", [p["kind"] for p in _us], ["ask"] * 5)
check("...with your last change's cards and undo one tap away", [(c["label"], c["ask"]) for c in _us[0]["chips"]],
      [("Leeches", "unsuspend them"), ("Undo my last change", "undo that")])
check("...but every suspended card is still that", [_steps(x, "home") for x in ("unsuspend my suspended cards", "unsuspend everything i suspended")],
      [[("unsuspend_cards", {"query": "is:suspended"})]] * 2)
# "rebuild my new filtered deck" rebuilds; a new filtered deck to redo something is a new one
check("rebuild with 'new' in it", [(_steps(x, "home") or [("ask", {})])[0][0] for x in (
    "rebuild my new filtered deck", "update my filtered deck with new cards", "new filtered deck to redo my leeches", "make a new filtered deck of my leeches")],
    ["rebuild_filtered_deck", "rebuild_filtered_deck", "ask", "create_filtered_deck"])
# a context clause first ("i've been struggling with pharm, ...") is never a step of its own
check("'i've been ...' first is a reason", [[t for t, _a in _steps(x, "home")] for x in (
    "i've been struggling with pharm, suspend my pharm leeches", "i've been failing cardio, make a filtered deck of my cardio leeches")],
    [["suspend_cards"], ["create_filtered_deck"]])
# with no card on screen, "that card on X" can only be one to find (a change still asks which card)
check("'that card on X' with no card: a search", (_steps("find that card on digoxin", "home"), intent.parse("suspend that card on digoxin", world())["kind"],
                                                 _steps("move that card from pharm to Shelf", "review")[0][1]["query"]),
      ([("browse", {"query": "digoxin"})], "ask", "cid:111"))
# a card has one flag: two flag colours said apart are either one
check("two flag colours are either one", [_steps(x, "home")[0][1]["query"] for x in (
    "flag my red flags and my blue flags purple", "unflag my red flags and my orange flags", "flag my red and blue flags purple")],
    ["(flag:1 OR flag:4)", "(flag:1 OR flag:2)", "(flag:1 OR flag:4)"])

# gate round 3, second pass: the day of what they got wrong is the one said with it ("today" said, a later "on friday" is
# when they look); a day the cards move to stays the move ("bring the cards i missed back on friday")
check("a later day doesn't replace the day they got them wrong", [_q_on(*a) for a in (
    ("flag the cards i failed today red so i can look at them on friday", "2026-11-25"),
    ("flag the cards i failed today red so i can look at them on friday", "2026-11-29"),
    ("flag what i got wrong today blue and i'll study them on saturday", "2026-11-25"),
    ("show me what i failed yesterday so i can redo them on saturday", "2026-11-25"),
    ("show me what i got wrong yesterday and on monday", "2026-11-25"),   # (two days: asked)
    ("flag the cards i failed today red so i can look at them on friday", "2026-11-29", "lastdue"))],
    ["rated:1:1", "rated:1:1", "rated:1:1", "rated:2:1 -rated:1:1", "ask", "rated:1:1"])
check("...a filtered deck to study on a day is a filtered deck of those cards", [
    intent.parse("make a filtered deck of what i missed today to study on saturday", world(c))["steps"][0]["args"] for c in ("home", "home@2026-11-29")],
    [{"name": "Missed today", "query": "rated:1:1"}] * 2)
check("...'back on' / 'show up on' a day is the day they move to", [_steps(x, "home") for x in (
    "bring the cards i missed back on friday", "set the cards i missed up on friday", "i want the cards i missed to show up on friday",
    "bring today's misses back on friday", "push the cards i got wrong today to friday")],
    [[("set_due", {"query": "rated:1:1", "days": "2"})]] * 5)
check("...the day after 'blanked on', 'pressed again on', '<day>'s session' is that day", [_q_on(x, t) for x, t in (
    ("tag the cards i blanked on friday with weak", "2026-11-25"), ("suspend the cards i pressed again on monday", "2026-11-25"),
    ("flag the cards i hit again on friday", "2026-11-29"), ("suspend the cards i got wrong on friday's session", "2026-11-29"),
    ("flag the cards i blanked on", "2026-11-25"))],
    ["rated:6:1 -rated:5:1", "rated:3:1 -rated:2:1", "rated:3:1 -rated:2:1", "rated:3:1 -rated:2:1", "rated:1:1"])
# a timer they don't want, or want stopped, is never started
_no_start = ("enable focus without starting a pomodoro", "turn on focus without starting the timer", "turn on focus, timer not needed",
             "focus on, timer off", "focus mode but the timer can stay off", "just focus, forget the timer", "focus mode instead of the timer",
             "turn off the timer", "timer off", "cancel the timer", "kill the timer", "disable the timer", "shut off the pomodoro",
             "get rid of the timer", "no more timer", "turn off the timer but keep focus on", "focus timer off", "the timer can stay off",
             "keep the timer running")
check("a timer they don't want or want off never starts", [x for x in _no_start for c in ("home", "focus")
                                                           if ("focus_timer", {"action": "start"}) in _steps(x, c)], [])
check("...turning it off pauses it; Focus with a timer turned down is Focus only", (
    [_steps(x, "focus") for x in ("turn off the timer", "kill the pomodoro but stay in focus")],
    [_steps(x, "home") for x in ("focus on, timer off", "just focus, forget the timer")], _steps("turn off focus and the timer", "focus")),
    ([[("focus_timer", {"action": "pause"})]] * 2, [[("set_focus_mode", {"on": True})]] * 2,
     [("set_focus_mode", {"on": False}), ("focus_timer", {"action": "pause"})]))
# a take-back joined by "and", "cancel that", "oops", "forget it," first: the request after it, nothing undone (and never Anki's Forget)
check("a leading take-back of any kind does the request", [_steps(x, c) for x, c in (
    ("scratch that and show me my leeches", "home"), ("cancel that, suspend my leeches", "home"), ("oops, bury it instead", "review"),
    ("never mind and bury it", "review"), ("forget it, bury it", "review"), ("forget what i said, suspend it", "review"))],
    [[("browse", {"query": "tag:leech"})], [("suspend_cards", {"query": "tag:leech"})], [("bury_cards", {"query": "cid:111"})],
     [("bury_cards", {"query": "cid:111"})], [("bury_cards", {"query": "cid:111"})], [("suspend_cards", {"query": "cid:111"})]])
check("...'never mind, forget it' and 'forget it, it's fine' are nothing, 'forget it' alone is still Anki's Forget",
      ([intent.parse(x, world("review"))["intent"] for x in ("never mind, forget it", "forget it, it's fine", "forget about it")],
       _steps("forget it", "review")), (["nevermind"] * 3, [("reset_cards", {"query": "cid:111"})]))
# "i've been wanting to try focus mode, turn it on": "it" is what the reason named
check("'it' after a reason that names Focus or the timer is that", [_steps(x, c) for x, c in (
    ("i've been wanting to try focus mode, turn it on", "home"), ("i've been wanting to try focus mode, turn it on", "lastdue"),
    ("i've been meaning to try a pomodoro, start one", "home"))],
    [[("set_focus_mode", {"on": True})], [("set_focus_mode", {"on": True})], [("focus_timer", {"action": "start"})]])
# flags said after "flagged", a second flag with its own colour, flags turned off
check("flags named every way", [[(t, {k: v for k, v in a.items() if k != "request"}) for t, a in _steps(x, c)] for x, c in (
    ("unflag everything flagged red or blue", "home"), ("flag this purple and my red flags green", "review"),
    ("flag my leeches red and my red flags blue", "home"), ("turn my red flags blue", "home"), ("remove the red flags from my leeches", "home"),
    ("turn off my red flags", "home"), ("flag red and blue flagged cards purple", "home"))],
    [[("flag_cards", {"query": "(flag:1 OR flag:4)", "flag": 0})], [("flag_cards", {"query": "cid:111", "flag": 7}), ("flag_cards", {"query": "flag:1", "flag": 3})],
     [("flag_cards", {"query": "flag:1", "flag": 4}), ("flag_cards", {"query": "tag:leech", "flag": 1})],   # (the red ones first)
     [("flag_cards", {"query": "flag:1", "flag": 4})], [("flag_cards", {"query": "tag:leech flag:1", "flag": 0})],
     [("flag_cards", {"query": "flag:1", "flag": 0})], [("flag_cards", {"query": "(flag:1 OR flag:4)", "flag": 7})]])
# unsuspending what was suspended "accidentally" or "because ... too hard" asks, like "...by mistake" (never card text, never
# the cards a move ran into)
check("unsuspend with a reason or a slip: asked", [intent.parse(x, world(c))["kind"] for x, c in (
    ("unsuspend the cards i accidentally suspended", "lastsusp"), ("unsuspend the cards i suspended because they were too hard", "lastsusp"),
    ("unsuspend everything i suspended because it was too much", "last"))], ["ask"] * 3)
check("...'unsuspend them too' is still the cards the move ran into", _steps("unsuspend them too", "lastsusp"), [("unsuspend_cards", {"query": "cid:5,6"})])
# "delete that card on digoxin" with no card: one card, so no "suspend them instead" for every digoxin card; "statins" stays
check("'delete that card on X' offers no change; 'statins' is not 'stats'", ([c["ask"] for c in intent.parse("delete that card on digoxin", world())["chips"]],
                                                                          _steps("find statins", "home")),
      (["open the browser"], [("browse", {"query": "statin"})]))
check("moving to a new deck with no name asks for one", intent.parse("move my leeches to a new deck", world())["kind"], "ask")
# "yesterday and today" is one search (rated:2:1); two other days are asked about, with the days it can search one tap away
check("'yesterday and today' is the last 2 days", [_q_on(x, "2026-11-25") for x in (
    "suspend the cards i missed yesterday and today", "show me what i got wrong yesterday and today", "flag what i failed today and yesterday blue",
    "suspend the cards i missed yesterday and on monday")], ["rated:2:1"] * 3 + ["ask"])
check("...a show question offers Today and The last 7 days", [c["ask"] for c in intent.parse("show me what i got wrong yesterday and on monday", world())["chips"]],
      ["show me the cards i got wrong today", "show me the cards i got wrong in the last 7 days"])
# "i've been getting cardio wrong, suspend them": the cardio cards they keep failing, not every cardio card (only a named deck
# or tag: "these" stays the selected cards)
_hard_cardio = '(tag:leech OR prop:lapses>=4) ("deck:Step 1::Cardio" OR "tag:#AK_Step1_v12::^Systems::Cardiovascular" OR "tag:#AK_Step2_v12::^Systems::Cardiovascular")'
check("a reason that says they keep failing a topic narrows 'them' to those", [_q_on(x, "2026-11-25", c) for x, c in (
    ("i've been getting cardio wrong, suspend them", "home"), ("i've been failing cardio, suspend them", "home"),
    ("i've been failing my cardio cards, suspend them", "home"), ("i've been failing these, suspend them", "browse"),
    ("i've been getting things wrong, suspend them", "home"))], [_hard_cardio] * 3 + ["lumen:selected", "ask"])
# "i've been meaning to unsuspend my cardio cards" is that request
check("'i've been meaning to <request>' is the request", [_steps(x, "home")[0][0] if _steps(x, "home") else None for x in (
    "i've been meaning to unsuspend my cardio cards", "i've been wanting to suspend my leeches", "i've been meaning to turn on focus")],
    ["unsuspend_cards", "suspend_cards", "set_focus_mode"])
# a filtered deck "for my exam on friday" is a filtered deck of the cards said (never a move, never an "exam" deck)
check("a filtered deck for an exam is of the cards said", [_steps(x, "home")[0] for x in (
    "make a filtered deck of the cards i got wrong today for my exam on friday", "make a custom study deck of my red flags for my quiz on monday")],
    [("create_filtered_deck", {"name": "Missed today", "query": "rated:1:1"}), ("create_filtered_deck", {"name": "Red-flagged", "query": "flag:1"})])

# ---------------------------------------------------------------- a fake Anki for the assistant itself
EVENTS: list = []
OPS: list = []
CONF = {"daily_goal": 150, "theme": "pines", "mascot_enabled": True}
CARD_IDS = {"tag:leech": [5, 6, 7], "cid:111": [111], "uworld": [957]}
STATE = {cid: {"queue": 0, "flag": 0} for cid in (5, 6, 7, 111, 957)}


class FakeWeb:
    def eval(self, js):
        m = re.search(r"lumenAssist\.event\((.*)\);$", js)
        if m:
            EVENTS.append(json.loads(m.group(1)))

    def isVisible(self):
        return True


class Deck(dict):
    pass


class FakeDecks:
    def __init__(self):
        self.d = {i: Deck(id=i, name=n, dyn=0, newLimit=None, reviewLimit=None, newLimitToday=None, reviewLimitToday=None)
                  for i, n in DECKS}
        self.d.update({i: Deck(id=i, name=n, dyn=1) for i, n in FILTERED})

    def all_names_and_ids(self, include_filtered=True, skip_empty_default=False):
        return [types.SimpleNamespace(id=i, name=v["name"]) for i, v in self.d.items() if include_filtered or not v["dyn"]]

    def id_for_name(self, name):
        return next((i for i, v in self.d.items() if v["name"].lower() == str(name).lower()), None)

    def name(self, did):
        return self.d[int(did)]["name"]

    def name_if_exists(self, did):
        return self.d.get(int(did), {}).get("name")

    def is_filtered(self, did):
        return bool(self.d[int(did)]["dyn"])

    def current(self):
        return {"id": 20, "name": "Pharmacology"}

    def get(self, did):
        return Deck(self.d[int(did)])

    def update_dict(self, deck):
        OPS.append(("update_deck", deck["name"], deck.get("newLimit"), deck.get("newLimitToday")))
        self.d[int(deck["id"])] = Deck(deck)

    def config_dict_for_deck_id(self, did):
        return {"name": "Default", "new": {"perDay": 20}, "rev": {"perDay": 200}}

    def cids(self, did, children=False):
        return []

    def children(self, did):
        return []


class FakeSched:
    today = 100
    day_cutoff = 1795000000

    def _set(self, ids, **kw):
        for c in ids:
            STATE[c].update(kw)

    def suspend_cards(self, ids):
        OPS.append(("suspend", sorted(ids)))
        self._set(ids, queue=-1)

    def unsuspend_cards(self, ids):
        OPS.append(("unsuspend", sorted(ids)))
        self._set(ids, queue=0)

    def bury_cards(self, ids):
        OPS.append(("bury", sorted(ids)))
        self._set(ids, queue=-3)

    def unbury_cards(self, ids):
        OPS.append(("unbury", sorted(ids)))
        self._set(ids, queue=0)

    def set_due_date(self, ids, days):
        OPS.append(("set_due", sorted(ids), days))

    def schedule_cards_as_new(self, ids):
        OPS.append(("reset", sorted(ids)))


class FakeDB:
    def list(self, sql, *a):
        ids = [int(x) for x in re.findall(r"\d+", sql.split(" in (")[-1])] if " in (" in sql else []
        return [c for c in ids if STATE.get(c, {}).get("queue") == -1] if "queue = -1" in sql else ids

    def scalar(self, sql, *a):
        return len(self.list(sql)) if "queue = -1" in sql else 0

    def all(self, sql, *a):
        if sql.startswith("select id, tags from notes"):
            return [(i, t) for i, t in enumerate(TAGS)]
        return []

    def first(self, sql, *a):
        return None


class FakeCol:
    def __init__(self):
        self.decks, self.sched, self.db = FakeDecks(), FakeSched(), FakeDB()
        self.undo_stack: list = []
        self.tags = types.SimpleNamespace(all=lambda: list(TAGS), bulk_add=lambda nids, t: OPS.append(("tag", sorted(nids), t)),
                                          bulk_remove=lambda nids, t: OPS.append(("untag", sorted(nids), t)))

    def find_cards(self, q, order=False):
        base: list = []
        for key, ids in CARD_IDS.items():
            if key in q:
                base += ids
        m = re.search(r"cid:([\d,]+)", q)
        if m:
            base = [int(x) for x in m.group(1).split(",")]
        out = sorted(set(base))
        if "-is:suspended" in q:
            out = [c for c in out if STATE[c]["queue"] != -1]
        elif "is:suspended" in q:
            out = [c for c in out if STATE[c]["queue"] == -1]
        if "-is:buried" in q:
            out = [c for c in out if STATE[c]["queue"] != -3]
        elif "is:buried" in q:
            out = [c for c in out if STATE[c]["queue"] == -3]
        return out

    def find_notes(self, q):
        return self.find_cards(q)

    def set_deck(self, ids, did):
        OPS.append(("move", sorted(ids), self.decks.name(did)))

    def set_user_flag_for_cards(self, flag, ids):
        OPS.append(("flag", flag, sorted(ids)))
        for c in ids:
            STATE[c]["flag"] = flag

    def add_custom_undo_entry(self, label):
        import copy

        self.undo_stack.append((label, copy.deepcopy(STATE)))
        return len(self.undo_stack)

    def merge_undo_entries(self, entry):
        return None

    def undo_status(self):
        return types.SimpleNamespace(undo=self.undo_stack[-1][0] if self.undo_stack else "")

    def undo(self):
        label, snap = self.undo_stack.pop()
        STATE.clear()
        STATE.update(snap)
        OPS.append(("undo", label))


class Op:
    def __init__(self, parent=None, op=None, success=None):
        self.op, self.ok, self.bad = op, success, None

    def success(self, fn):
        self.ok = fn
        return self

    def failure(self, fn):
        self.bad = fn
        return self

    def run_in_background(self):
        try:
            res = self.op(mw.col)
        except Exception as e:  # noqa: BLE001
            if self.bad:
                return self.bad(e)
            raise
        if self.ok:
            self.ok(res)


class FakeCard:
    id, nid, did, odid = 111, 222, 20, 0

    def note(self):
        return types.SimpleNamespace(tags=["#AK_Step1_v12::^Systems::Renal"], id=222)


class FakeMW:
    def __init__(self):
        self.col = FakeCol()
        self.state = "review"
        self.web = FakeWeb()
        self.reviewer = types.SimpleNamespace(card=FakeCard())
        self.progress = types.SimpleNamespace(single_shot=lambda ms, fn, *_a: fn())
        self.taskman = types.SimpleNamespace(run_on_main=lambda fn: fn())
        self.deckBrowser = types.SimpleNamespace(refresh=lambda: OPS.append(("refresh_home",)))

    def moveToState(self, st):
        OPS.append(("move", st))

    def undo(self):
        OPS.append(("anki_undo",))


mw = FakeMW()
aqt = types.ModuleType("aqt")
aqt.mw, aqt.gui_hooks = mw, types.SimpleNamespace(webview_did_receive_js_message=[], main_window_did_init=[])
aqt.dialogs = types.SimpleNamespace(_dialogs={}, open=lambda name, parent: OPS.append(("dialog", name)))
sys.modules["aqt"] = aqt
sys.modules["aqt.qt"] = types.SimpleNamespace(QKeySequence=object, QShortcut=object, Qt=types.SimpleNamespace(), QEvent=object, QObject=object,
                                              QWidget=object, QWebEngineScript=object)
# the screens Lumen's chat lives on (assistant._chat_page)
for _mod, _cls in (("aqt.deckbrowser", "DeckBrowser"), ("aqt.overview", "Overview"), ("aqt.reviewer", "Reviewer")):
    sys.modules[_mod] = types.SimpleNamespace(**{_cls: type(_cls, (), {})})
sys.modules["lumen.pipwin"] = types.SimpleNamespace(PipWindow=type("PipWindow", (), {}))
sys.modules["aqt.operations"] = types.SimpleNamespace(CollectionOp=Op, QueryOp=Op)
sys.modules["aqt.utils"] = types.SimpleNamespace(tooltip=lambda *a, **k: None, openLink=lambda url: None)
sys.modules["aqt.deckoptions"] = types.SimpleNamespace(display_options_for_deck_id=lambda did: OPS.append(("options", did)))


def conf():
    return json.loads(json.dumps(CONF))


def set_conf(**kw):
    CONF.update(kw)
    OPS.append(("set_conf", kw))
    return conf()


sys.modules["lumen.util"] = types.SimpleNamespace(
    THEMES=["pines", "system", "glass", "midnight", "sakura", "forest", "fjord", "ember", "custom"], conf=conf, set_conf=set_conf,
    THEME_LABELS=json.loads(re.search(r"THEME_LABELS = (\{.*?\})", open(os.path.join(ROOT, "util.py"), encoding="utf-8").read(), re.S).group(1)
                            .replace(",\n}", "\n}")),   # (the real names, from util.py)
    conf_get=lambda k, d=None: CONF.get(k, d), strip=lambda t, n=600: re.sub(r"<[^>]+>", "", str(t))[:n],
    notes_fingerprint=lambda: ("fp",), answer_only=lambda t: t, key_label=lambda k: k,
    # the look (Tools > Lumen > Look), as util.py reads it from the config
    LOOKS=("lumen", "tools", "anki"),
    LOOK_LABELS=json.loads(re.search(r"LOOK_LABELS = (\{.*?\})", open(os.path.join(ROOT, "util.py"), encoding="utf-8").read(), re.S).group(1)
                           .replace(",\n}", "\n}")),
    TOURS_NEED_LUMEN=json.loads(re.search(r'^TOURS_NEED_LUMEN = (".*")$', open(os.path.join(ROOT, "util.py"), encoding="utf-8").read(), re.M).group(1)),
    look=lambda c=None: ("lumen" if (CONF if c is None else c).get("restyle_ui", True) else
                         "tools" if (CONF if c is None else c).get("lumen_tools", False) is True else "anki"),
    lumen_home=lambda c=None: (CONF if c is None else c).get("restyle_ui", True) and not (CONF if c is None else c).get("anki_deck_list", False))


class BrainError(Exception):
    def __init__(self, message="", kind="other"):
        super().__init__(message)
        self.kind = kind


BRAIN = {"on": False, "replies": [], "seen": []}


def generate(hist, system, tools, **kw):
    BRAIN["seen"].append({"hist": json.loads(json.dumps(hist)), "system": system, "tools": tools})
    r = BRAIN["replies"].pop(0)
    if isinstance(r, Exception):
        raise r
    return r


sys.modules["lumen.brain"] = types.SimpleNamespace(
    available=lambda p=None: BRAIN["on"], provider=lambda: "groq", label=lambda p=None: "Groq", generate=generate,
    run=lambda work, done: done(work(), None), BrainError=BrainError, FREE_CLOUD=("groq",), PROVIDERS={"groq": {"free": True}},
    fallback_names=lambda p=None: [], limited_until=lambda p=None: 0,
    text_of=lambda c: "".join(x.get("text", "") for x in c.get("parts", []) if "text" in x))
sys.modules["lumen.brainflow"] = types.SimpleNamespace(
    works=lambda p=None: True, settling=lambda: False, listen=lambda cb: None,
    view=lambda: {"providers": {k: {"busy": False, "result": None, "hasKey": False, "chosen": False,
                                    "state": {"state": "off", "detail": ""}} for k in ("chatgpt_plan", "groq")}})
sys.modules["lumen.theme"] = types.SimpleNamespace(assistant_info=lambda: {"name": "Pip", "avatar": "pip"}, keep_chat=lambda: False)
sys.modules["lumen.profile"] = types.SimpleNamespace(get=lambda: {"name": "", "about": "", "resources": []}, SCHOOL="School",
                                                     RESOURCE_TAGS={}, outside_resources=lambda p=None: [])
sys.modules["lumen.ai"] = types.SimpleNamespace(current_card=lambda: mw.reviewer.card if mw.state == "review" else None,
                                                card_qa=lambda c: ("What blocks NKCC2?", "Furosemide"))
FOCUS = {"on": False}
sys.modules["lumen.focus"] = types.SimpleNamespace(on=lambda: FOCUS["on"],
                                                   set_on=lambda v, src="", toast=True: (FOCUS.update(on=bool(v)), OPS.append(("focus", bool(v)))))
sys.modules["lumen.cram"] = types.SimpleNamespace(supported=lambda v: True, anki_version=lambda: 260904, active=lambda col: None,
                                                  cram_deck_ids=lambda col=None: [], clamp_exam_days=lambda n: max(1, min(120, int(n))))
sys.modules["lumen.takebreak"] = types.SimpleNamespace(
    open_window=lambda scope, mode="away", days=None, parent=None, cram=None: OPS.append(("schedule", mode, cram)),
    open_from_pip=lambda a: (OPS.append(("schedule", a.get("mode"), a.get("days"))), {"result": "opened"})[1])
for name in ("actions", "knowledge", "context"):
    load(name)
asst = load("assistant")
S = asst.session


def fresh(state="review", brain_on=False):
    EVENTS.clear()
    OPS.clear()
    mw.state = state
    BRAIN.update(on=brain_on, replies=[], seen=[])
    S.reset()
    for c in STATE.values():
        c.update(queue=0, flag=0)
    mw.col.undo_stack.clear()


def kinds():
    return [e["type"] for e in EVENTS]


def last(kind):
    return next((e for e in reversed(EVENTS) if e["type"] == kind), None)


# ---------------------------------------------------------------- 2. the AI path: tools and instructions
names = [t["name"] for t in asst.TOOLS]
check("tool names are unique", len(names), len(set(names)))
for t in asst.TOOLS:
    sch = t.get("parameters")
    if sch:
        ok_schema = sch.get("type") == "object" and set(sch.get("required", [])) <= set(sch.get("properties", {}))
        check(f"schema of {t['name']}", ok_schema, True)
    check(f"{t['name']} has a short description", 0 < len(t["description"]) <= 260, True)
for new in ("set_daily_limit", "unbury_cards", "set_focus_mode", "set_daily_goal", "open_deck_options", "cram_for_exam"):
    check(f"the model is offered {new}", new in names, True)
check("every change is previewed", {"set_daily_limit", "unbury_cards", "delete_deck", "reset_cards", "set_due"} <= asst.NEEDS_OK, True)
check("settings and windows are not changes", {"set_focus_mode", "set_daily_goal", "open_screen", "cram_for_exam"} & asst.NEEDS_OK, set())
check("aliases name real tools", sorted(v for v in asst._ALIASES.values() if v not in names), [])
check("open_screen reaches the Lumen windows", {"phone_remote", "party", "games", "physical_remote", "schedule"} <= set(asst.SCREENS), True)
check("every open_screen choice is a bar action", sorted(v for v in asst.SCREENS.values() if v not in asst._LOCAL_ACTIONS), [])
check("local tool names exist (or are bar actions)",
      sorted({st["tool"] for it in CORPUS for st in intent.parse(it["say"], world(it.get("ctx", "home")))["steps"]} - set(names) - {"run_action"}), [])
for label, text in (("RULES", asst.RULES), ("COMMANDS", asst.COMMANDS), ("SEARCH_HELP", asst.SEARCH_HELP)):
    check(f"{label}: no em or en dashes", bool(re.search("[\u2013\u2014]", text)), False)
check("rule: several requests in one message", "several requests" in asst.RULES.lower(), True)
check("rule: say plainly what can't be done", "can't do" in asst.RULES, True)
check("search help: overdue and leeches", "prop:due<0" in asst.SEARCH_HELP and "tag:leech" in asst.SEARCH_HELP, True)
size = len(json.dumps(asst.TOOLS)) + len(asst.RULES) + len(asst.COMMANDS) + len(asst.SEARCH_HELP)
check("tools and rules fit Groq's free tier with room for the chat", size < 19000, True)
print(f"AI tools + rules: {size:,} characters (~{size // 4:,} tokens)")

# what the model is told for an unconventional message: real names and days, looked up
fresh("review", brain_on=True)
BRAIN["replies"] = [{"role": "model", "parts": [{"text": "Which deck?"}]}]
S.ask("push my overdue cardio stuff to next week")
sysmsg = BRAIN["seen"][0]["system"]
check("prompt has today's date", "2026" in sysmsg or re.search(r"\d{4}", sysmsg.split("Now: ")[1][:40]) is not None, True)
check("prompt looks up 'cardio'", "#AK_Step1_v12::^Systems::Cardiovascular" in sysmsg and "LOOKED UP" in sysmsg, True)
check("prompt says what 'overdue' is", "prop:due<0" in sysmsg.split("LOOKED UP")[1], True)
check("prompt says which day", 'days "7"' in sysmsg, True)
check("prompt says which card is on screen", "cid:111" in sysmsg, True)
check("the model got the tools", len(BRAIN["seen"][0]["tools"]), len(asst.TOOLS))

# a compound request answered by a (mocked) model: two previews, in order, each its own undo step
fresh("review", brain_on=True)
BRAIN["replies"] = [
    {"role": "model", "parts": [{"functionCall": {"name": "flag_cards", "args": {"query": "cid:111", "flag": 1}}},
                                {"functionCall": {"name": "bury", "args": {"query": "cid:111"}}}]},
    {"role": "model", "parts": [{"text": "Flagged red and buried."}]},
]
S.ask("flag this red and bury it")
check("AI: first preview is the flag", (last("confirm") or {}).get("title"), "Flag 1 card red")
S.decide(S.pending["id"], True)
check("AI: flag applied", ("flag", 1, [111]) in OPS, True)
check("AI: second preview is the bury (alias resolved)", (last("confirm") or {}).get("title"), "Bury 1 card")
S.ask("yes")
check("AI: typed yes confirms it", ("bury", [111]) in OPS, True)
check("AI: the card shows it was answered", any(e["type"] == "picked" and e["ok"] for e in EVENTS), True)
resp = [p["functionResponse"]["name"] for p in BRAIN["seen"][1]["hist"][-1]["parts"]]
check("AI: both answers go back, in order", resp, ["flag_cards", "bury"])
check("AI: final reply", (last("reply") or {}).get("text"), "Flagged red and buried.")
check("AI: two undo steps", len(mw.col.undo_stack), 2)

# the AI service is busy: what Pip understands by itself still gets done
fresh("review", brain_on=True)
BRAIN["replies"] = [BrainError("Groq is busy", "busy")]
S.ask("suspend this card")
check("busy AI: a note says Pip did it itself", "isn't answering" in ((last("note") or {}).get("text") or ""), True)
check("busy AI: the preview still comes", (last("confirm") or {}).get("title"), "Suspend 1 card")
check("busy AI: no error shown", last("error"), None)
S.decide(S.pending["id"], True)
check("busy AI: suspended", ("suspend", [111]) in OPS, True)

# ---------------------------------------------------------------- 3. the session with no AI
fresh("review")
S.ask("flag this red and bury it")
check("no AI: preview 1", (last("confirm") or {}).get("title"), "Flag 1 card red")
check("no AI: the preview says which card in words", (last("confirm") or {}).get("detail"), "this card")
S.ask("yes")
check("no AI: flagged", STATE[111]["flag"], 1)
check("no AI: preview 2", (last("confirm") or {}).get("title"), "Bury 1 card")
S.ask("no")
check("no AI: declined, nothing buried", any(o[0] == "bury" for o in OPS), False)
check("no AI: says so", (last("reply") or {}).get("text"), "Okay, I won't.")
check("no AI: idle after", kinds()[-1], "idle")
check("no AI: no 'connect AI' card for a request it understood", "needkey" in kinds(), False)
S.ask("undo that")
check("no AI: undo is previewed too", (last("confirm") or {}).get("title"), "Undo 1 change of mine")
S.decide(S.pending["id"], True)
check("no AI: undone", (STATE[111]["flag"], OPS[-1][0] if OPS else ""), (0, "undo"))

# "undo that" after a request in two parts puts both parts back (review: it used to undo only the last part)
fresh("deckBrowser")
for c in (5, 6, 7):
    STATE[c]["queue"] = -1
S.ask("unsuspend my leeches and flag them blue")
S.decide(S.pending["id"], True)
S.decide(S.pending["id"], True)
check("undo request: both parts applied", [(STATE[c]["queue"], STATE[c]["flag"]) for c in (5, 6, 7)], [(0, 4)] * 3)
S.ask("flag this red")   # (no card on this screen: a question, not a change, so the last request is still the two-part one)
S.ask("undo that")
check("undo request: the preview names both changes", (last("confirm") or {}).get("title"), "Undo 2 changes of mine")
S.decide(S.pending["id"], True)
check("undo request: both parts undone", [(STATE[c]["queue"], STATE[c]["flag"]) for c in (5, 6, 7)], [(-1, 0)] * 3)
fresh("review")
S.ask("flag this red")
S.decide(S.pending["id"], True)
S.ask("bury it")
S.decide(S.pending["id"], True)
S.ask("undo that")
check("undo request: two separate requests, only the last is undone", (last("confirm") or {}).get("title"), "Undo 1 change of mine")
S.decide(S.pending["id"], True)
check("undo request: the flag stays", (STATE[111]["flag"], STATE[111]["queue"]), (1, 0))

# rescheduling a topic leaves new cards out, and the preview says how many
PA = sys.modules["lumen.actions"]
_cards0 = PA._cards
PA._cards = lambda q: [1, 2, 3] if re.search(r"(?<![-\w])is:new\b", q) else ([9] if "Step 1" in q else [])
ok_, pv = PA.preview("set_due", {"query": '-is:new "deck:Step 1"', "days": "7"}, "Step 1 cards")
check("reschedule preview: new cards left out, counted", (ok_, pv.get("detail") if ok_ else pv),
      (True, "Step 1 cards · 3 new cards left out (they stay new)"))
ok_, why = PA.preview("set_due", {"query": '-is:new "deck:Pharmacology"', "days": "7"}, "Pharmacology cards")
check("reschedule preview: only new cards, so nothing moves and it says why", (ok_, "learning steps" in why), (False, True))
# the preview and the done line name a day in the next two weeks, as the request did ("push them to friday")
PA._cards = lambda q: [9, 10]
_t0 = datetime.date.fromtimestamp(mw.col.sched.day_cutoff - 86400)
_pv = {d: PA.preview("set_due", {"query": "cid:9,10", "days": d}, "these cards")[1] for d in ("0", "1", "2", "5!", "13", "14", "3-7")}
check("reschedule preview: the day named", {d: (v["title"], v["summary"]) for d, v in _pv.items()},
      {"0": ("Make 2 cards due today", "Made 2 cards due today"), "1": ("Make 2 cards due tomorrow", "Made 2 cards due tomorrow"),
       "2": (f"Make 2 cards due on {intent.day_label(_t0, 2)}", f"Made 2 cards due on {intent.day_label(_t0, 2)}"),
       "5!": (f"Make 2 cards due on {intent.day_label(_t0, 5)}", f"Made 2 cards due on {intent.day_label(_t0, 5)}"),
       "13": (f"Make 2 cards due on {intent.day_label(_t0, 13)}", f"Made 2 cards due on {intent.day_label(_t0, 13)}"),
       "14": ("Make 2 cards due in 14 days", "Made 2 cards due in 14 days"), "3-7": ("Make 2 cards due in 3 to 7 days", "Made 2 cards due in 3 to 7 days")})
PA._cards = _cards0

# a card's own script can call pycmd on the review screen: a change there needs a click on its own Do it after the card
# appeared, or "yes" really typed (review: a card's script deleted a deck with no click; one riding on a real click on the
# card suspended everything). Runs once assistant.py has the guard (_by_hand).
if hasattr(asst, "_by_hand"):
    sys.modules.setdefault("lumen.sidebar", types.SimpleNamespace(ask=lambda q: None, _set_review_shortcuts=lambda on: None))
    JSR = {"press": "null", "js": []}   # what the press listener in its own JavaScript world saw
    mw.web.page = lambda: types.SimpleNamespace(runJavaScript=lambda js, world, cb: (JSR["js"].append((world, js)), cb(JSR["press"])))

    def pressed(on_do_it=True, how="click"):
        ev = S.pending_ev or {}
        JSR["press"] = json.dumps({"id": ev.get("id"), "title": ev.get("title"), "label": ev.get("button"), "how": how, "t": asst._REAL["wall"] * 1000}
                                  if on_do_it else {"t": asst._REAL["wall"] * 1000})

    page = sys.modules["aqt.reviewer"].Reviewer()
    page.web = mw.web

    def real(how, **kw):
        asst._REAL.update(at=time.monotonic(), wall=time.time() + 0.001, how=how, **kw)

    fresh("review")
    asst._REAL.update(at=0.0, wall=0.0)
    asst.on_js((False, None), "lumen:pip:do:suspend this card", page)
    check("guard: the bar's request with no real input is ignored", S.pending, None)
    real("enter", line="suspend this card")
    asst.on_js((False, None), "lumen:pip:do:suspend this card", page)
    pid = (S.pending or {}).get("id")
    check("guard: after Enter it's previewed", bool(pid), True)
    asst._REAL.update(at=time.monotonic() - 5)
    asst.on_js((False, None), f"lumen:pip:confirm:{pid}:1", page)
    check("guard: a scripted Do it changes nothing", (("suspend", [111]) in OPS, bool(S.pending)), (False, True))
    asst._REAL.update(at=time.monotonic(), wall=float(pid) - 0.5, how="click")
    pressed()
    asst.on_js((False, None), f"lumen:pip:confirm:{pid}:1", page)
    check("guard: a real click from before the card appeared changes nothing", (("suspend", [111]) in OPS, bool(S.pending)), (False, True))
    real("click")
    pressed(on_do_it=False)
    asst.on_js((False, None), f"lumen:pip:confirm:{pid}:1", page)
    check("guard: a real click elsewhere on the page changes nothing", (("suspend", [111]) in OPS, bool(S.pending)), (False, True))
    check("guard: ... and the card is offered again", (last("confirm") or {}).get("id"), pid)
    check("guard: where it landed is read in a JavaScript world of its own", JSR["js"][-1][0], 1)
    real("click")
    pressed()
    JSR["press"] = JSR["press"].replace('"title": "', '"title": "Not ')   # (a look-alike button under another title)
    asst.on_js((False, None), f"lumen:pip:confirm:{pid}:1", page)
    check("guard: a look-alike Do it under another title changes nothing", ("suspend", [111]) in OPS, False)
    real("enter", line="   1 ")   # (a real Enter, but nothing typed was "yes")
    asst.on_js((False, None), "lumen:pip:ask:yes", page)
    check("guard: a scripted 'yes' during real typing changes nothing", (("suspend", [111]) in OPS, bool(S.pending)), (False, True))
    real("enter", line="yes")
    asst.on_js((False, None), "lumen:pip:ask:yes", page)
    check("guard: a really typed 'yes' does it", ("suspend", [111]) in OPS, True)
    fresh("review")
    real("click")
    asst.on_js((False, None), "lumen:pip:do:flag this red", page)
    real("click")
    pressed()
    asst.on_js((False, None), f"lumen:pip:confirm:{S.pending['id']}:1", page)
    check("guard: a real click on its Do it does it", STATE[111]["flag"], 1)
    win = sys.modules["lumen.pipwin"].PipWindow()
    win.web = mw.web
    fresh("review")
    asst._REAL.update(at=0.0, wall=0.0)
    asst.on_js((False, None), "lumen:pip:do:flag this red", win)
    asst.on_js((False, None), f"lumen:pip:confirm:{S.pending['id']}:1", win)
    check("guard: Pip's own window (no card scripts there) needs nothing more", STATE[111]["flag"], 1)
    S.target = None

    # The keyboard (review: Tab to Do it or Undo and Enter did nothing, and Undo said "Undo ✓" anyway). A key counts
    # only on a button _PRESS saw you reach with Tab from inside the bar or the chat (Enter and Space are also how you
    # review, and a page's script can move the keyboard onto a button but can't press Tab).
    fresh("deckBrowser")
    real("enter", line="flag rcv remote red")
    asst.on_js((False, None), "lumen:pip:do:flag this red", page)
    fresh("review")
    real("enter", line="flag this red")
    asst.on_js((False, None), "lumen:pip:do:flag this red", page)
    pid = S.pending["id"]
    real("enter")
    pressed(on_do_it=False)   # (Enter, but on a button the keyboard didn't reach by Tab: _PRESS notes no button)
    asst.on_js((False, None), f"lumen:pip:confirm:{pid}:1", page)
    check("guard keys: Enter on a Do it you didn't tab to changes nothing", (STATE[111]["flag"], bool(S.pending)), (0, True))
    told = [e["text"] for e in EVENTS if e["type"] == "reply" and "To make this change" in e["text"]]
    check("guard keys: ...and says how, naming its button", told, ["To make this change, click \u201cFlag\u201d (or Tab to it from the message box "
                                                                 "and press Enter), or type \u201cyes\u201d and press Enter."])
    asst.on_js((False, None), f"lumen:pip:confirm:{pid}:1", page)
    check("guard keys: ...once (a page's script could ask again and again)",
          len([e for e in EVENTS if e["type"] == "reply" and "To make this change" in e["text"]]), 1)
    real("enter")
    pressed(how="click")   # (Qt saw a key, but the page's note is of a click: not that press)
    asst.on_js((False, None), f"lumen:pip:confirm:{pid}:1", page)
    check("guard keys: a key Qt saw with a click the page saw changes nothing", STATE[111]["flag"], 0)
    real("space")
    pressed(how="key")
    asst.on_js((False, None), f"lumen:pip:confirm:{pid}:1", page)
    check("guard keys: Space on the Do it you tabbed to does it", (STATE[111]["flag"], S.pending), (1, None))
    label = (last("changed") or {}).get("label")
    EVENTS.clear()
    asst._REAL.update(at=0.0, wall=0.0)
    asst.on_js((False, None), f"lumen:pip:undo:{label}", page)
    check("guard undo: a scripted Undo changes nothing", STATE[111]["flag"], 1)
    check("guard undo: ...the button is told, so it can be pressed again (not 'Undo ✓')", last("undo"), {"type": "undo", "label": label, "ok": False})
    check("guard undo: ...and how to undo it", "click Undo" in ((last("reply") or {}).get("text") or "")
          and "Edit \u2192 Undo (Ctrl+Z)" in last("reply")["text"], True)
    real("enter")
    JSR["press"] = json.dumps({"t": asst._REAL["wall"] * 1000})   # (a real Enter, on something else)
    asst.on_js((False, None), f"lumen:pip:undo:{label}", page)
    check("guard undo: a real Enter elsewhere changes nothing", STATE[111]["flag"], 1)
    real("enter")
    JSR["press"] = json.dumps({"undo": True, "how": "key", "t": asst._REAL["wall"] * 1000})
    EVENTS.clear()
    asst.on_js((False, None), f"lumen:pip:undo:{label}", page)
    check("guard undo: Enter on the Undo you tabbed to undoes it", STATE[111]["flag"], 0)
    check("guard undo: ...and only then says it's undone", last("undo"), {"type": "undo", "label": label, "ok": True})
    asst.on_js((False, None), f"lumen:pip:undo:{label}", win)
    check("guard undo: again, from Pip's own window: not next in line, so it's not undone and it says why",
          (last("undo")["ok"], bool((last("reply") or {}).get("text"))), (False, True))

    # the bar's rows and the study page's Add cards: one that only opens a window needs no real input (review: Space on
    # Add cards did nothing); one that changes something still does
    RAN = []
    run0, asst.run_action = asst.run_action, lambda aid: RAN.append(aid)
    asst._REAL.update(at=0.0, wall=0.0)
    for aid in ("add", "browse", "customize", "sync", "undo", "pip", "focus", "theme:midnight", "phone", "party", "home", "onboard", "coach"):
        asst.on_js((False, None), f"lumen:spot:act:{aid}", page)
    check("guard act: what only opens a window goes ahead; changes, servers and leaving the screen wait for a click or Enter",
          RAN, ["add", "browse", "customize"])
    real("space")
    asst.on_js((False, None), "lumen:spot:act:sync", page)
    check("guard act: Space isn't a bar row's key (it's also how you review)", RAN[-1], "customize")
    real("enter")
    asst.on_js((False, None), "lumen:spot:act:sync", page)
    check("guard act: Enter is", RAN[-1], "sync")
    asst.run_action = run0
    asst._REAL.update(at=0.0, wall=0.0)
    S.target = None

# "them" means the last cards; a move that touched suspended cards offers to unsuspend them
fresh("deckBrowser")
STATE[5]["queue"] = -1
S.ask("how many leeches do i have")
check("no AI: count answered", (last("reply") or {}).get("text", "").startswith("3: "), True)
S.ask("move them to pharmacology")
check("no AI: 'them' = the leeches", S.pending and S.pending["args"]["query"], "tag:leech")
S.decide(S.pending["id"], True)
fol = (last("changed") or {}).get("follow") or {}
check("no AI: follow-up offered", fol.get("label"), "Unsuspend it too")
S.ask(fol["ask"])
check("no AI: the follow-up is understood", S.pending and S.pending["args"]["query"], "cid:5")

# a short question, answered by typing a choice
fresh("deckBrowser")
S.ask("move my leeches to renal")
q = last("reply") or {}
check("no AI: ambiguous deck asks", (q.get("text"), [c["label"] for c in q.get("chips", [])]), ("Which deck?", ["Shelf › Renal", "Step 1 › Renal"]))
S.ask("the second one")
check("no AI: 'the second one' picks it", S.pending and S.pending["args"]["deck"], "Step 1::Renal")

# a setting changed and put back
fresh("deckBrowser")
S.ask("change my daily goal to 300")
check("no AI: goal set", CONF["daily_goal"], 300)
check("no AI: home redrawn", ("refresh_home",) in OPS, True)
S.ask("undo that")
check("no AI: goal back", CONF["daily_goal"], 150)

# a deck's own limit: previewed, one undo step, the preset untouched
fresh("deckBrowser")
S.ask("set new cards to 50/day for anking")
c = last("confirm") or {}
check("no AI: limit preview", (c.get("title"), c.get("detail")),
      ("AnKing Step Deck: New cards a day 20 → 50", "every day · this deck only; its options preset “Default” stays as it is"))
S.decide(S.pending["id"], True)
check("no AI: the deck's own limit", mw.col.decks.d[10]["newLimit"], 50)

# can't-do: said plainly, with the closest thing as buttons
fresh("review")
S.ask("delete this card")
r = last("reply") or {}
check("no AI: can't delete, says so", "can't delete" in r.get("text", ""), True)
check("no AI: offers suspend", [c["label"] for c in r.get("chips", [])][:1], ["Suspend them instead"])
check("no AI: nothing changed", OPS, [])

# not understood: the old way (Connect AI card), and the question waits for AI
fresh("deckBrowser")
S.ask("write a haiku about the krebs cycle")
check("no AI: unknown request shows the Connect card", "needkey" in kinds(), True)
check("no AI: and waits for AI", bool(S.waiting), True)

# the ⌘K bar's first row
fresh("deckBrowser")
row = asst.find("suspend my renal leeches", asst._here())["intent"]
check("bar: understood row", (row or {}).get("t"), "Suspend leeches in Renal")
check("bar: says it previews first", (row or {}).get("change"), True)
check("bar: plain searches have no row", asst.find("pharmacology", asst._here()).get("intent"), None)
check("bar: MCP's find(name) still works without the screen", "intent" in asst.find("pharm"), False)
# the bar's settings actions: Customize, the welcome tour, your assistant everywhere, theme names as in the menu
OPENED, VIEWS = [], [types.SimpleNamespace(evals=[]) for _ in range(3)]
for v in VIEWS:
    v.eval = v.evals.append
sys.modules["lumen.pomodoro"] = types.SimpleNamespace(pomo=None)
sys.modules["lumen.sidebar"] = types.SimpleNamespace(chosen_sites=lambda: ["claude"], SITE_NAMES={"claude": "Claude"})
sys.modules["lumen.profile"].show = lambda tab="profile", section=None, row=None: OPENED.append(("profile", tab, section))
sys.modules["lumen.onboard"] = types.SimpleNamespace(start=lambda: OPENED.append("welcome tour"))
sys.modules["lumen.theme"].all_webviews = lambda: VIEWS
fresh("deckBrowser")
acts = {a["id"]: a for a in asst.actions()}
check("bar: Customize and the welcome tour (its name in Tools > Lumen)", (acts["customize"]["t"], acts["onboard"]["t"]), ("Customize", "Welcome tour"))
check("bar: Profile is found by customize words too", "customize appearance theme background" in acts["profile"]["k"], True)
check("bar: the welcome tour is found by its words", all(w in acts["onboard"]["k"] for w in ("welcome", "onboarding", "set up lumen", "start again")), True)
check("bar: theme names as in Tools > Lumen > Theme", [acts["theme:" + t]["t"] for t in ("pines", "system", "midnight")],
      ["Theme: Misty pines", "Theme: Follow Anki", "Theme: Midnight"])
check("bar: Follow Anki found by its name", "follow anki" in acts["theme:system"]["k"], True)
CONF["mascot_enabled"] = True
check("bar: your assistant, in sentence case", acts["pip"]["t"], "Show your assistant only on the decks page")
check("bar: your assistant's row is found by the menu's name either way, typed whole", [q in acts["pip"]["k"] for q in (
    "show your assistant on every screen", "show your assistant only on the decks page", "hide my assistant", "pip", "mascot")],
      [True] * 5)
asst.run_action("customize")
asst.run_action("onboard")
check("bar: Customize opens on its tab; the tour starts", OPENED, [("profile", "customize", None), "welcome tour"])
asst.run_action("pip")
check("bar: hiding your assistant reaches every screen", (CONF["mascot_enabled"], [v.evals for v in VIEWS]),
      (False, [["window.lumenMascot && lumenMascot.show(false);"]] * 3))
CONF["mascot_enabled"] = True
check("bar: the new actions may run from a request understood without AI", {"customize", "onboard"} <= asst._LOCAL_ACTIONS, True)
check("open_screen: Customize and the welcome tour", (asst.SCREENS.get("customize"), asst.SCREENS.get("welcome_tour")), ("customize", "onboard"))

check("bar: one name for the window, as in Tools > Lumen", (acts["profile"]["t"], intent.parse("open settings", world())["title"]),
      ("Profile & Insights", "Open Profile & Insights"))

# typing a Tools > Lumen item's own name runs that item (review: "profile & insights" opened Insights, "show your assistant"
# opened Browse, "hide my assistant" offered to bury cards about "assistant")
W = world()
said = {q: intent.parse(q, W) for q in (
    "show your assistant", "show your assistant on every screen", "show my assistant on every screen", "hide my assistant",
    "show your assistant only on the decks page", "turn off my assistant", "turn on the assistant", "hide pip", "show pip again",
    "can you hide yourself", "profile & insights", "Profile & Insights", "profile and insights", "play a study game", "welcome tour")}
check("Tools > Lumen names: the first row is the item", {q: (p["title"], [(st["tool"], st["args"]) for st in p["steps"]]) for q, p in said.items()}, {
    "show your assistant": ("Show your assistant on every screen", [("run_action", {"id": "pip", "on": True})]),
    "show your assistant on every screen": ("Show your assistant on every screen", [("run_action", {"id": "pip", "on": True})]),
    "show my assistant on every screen": ("Show your assistant on every screen", [("run_action", {"id": "pip", "on": True})]),
    "hide my assistant": ("Show your assistant only on the decks page", [("run_action", {"id": "pip", "on": False})]),
    "show your assistant only on the decks page": ("Show your assistant only on the decks page", [("run_action", {"id": "pip", "on": False})]),
    "turn off my assistant": ("Show your assistant only on the decks page", [("run_action", {"id": "pip", "on": False})]),
    "turn on the assistant": ("Show your assistant on every screen", [("run_action", {"id": "pip", "on": True})]),
    "hide pip": ("Show your assistant only on the decks page", [("run_action", {"id": "pip", "on": False})]),
    "show pip again": ("Show your assistant on every screen", [("run_action", {"id": "pip", "on": True})]),
    "can you hide yourself": ("Show your assistant only on the decks page", [("run_action", {"id": "pip", "on": False})]),
    "profile & insights": ("Open Profile & Insights", [("run_action", {"id": "profile"})]),
    "Profile & Insights": ("Open Profile & Insights", [("run_action", {"id": "profile"})]),
    "profile and insights": ("Open Profile & Insights", [("run_action", {"id": "profile"})]),
    "play a study game": ("Play a study game", [("run_action", {"id": "games"})]),
    "welcome tour": ("Welcome tour", [("run_action", {"id": "onboard"})])})
check("...but the card verbs still take cards", [intent.parse(q, W)["steps"][0]["tool"] for q in ("show my leeches", "hide my leeches", "turn off my leeches")],
      ["browse", "bury_cards", "suspend_cards"])
check("...and Insights is still Insights", intent.parse("open insights", W)["title"], "Open Insights")
dl = intent.parse("use anki's original deck list", W)
check("Use Anki's original deck list: says where the switch is (not 'Go to your decks')", (dl["kind"], "Tools \u2192 Lumen \u2192 Use Anki's original deck list" in dl["text"]), ("say", True))
check("...the decks page is still the decks page", intent.parse("go to my decks", W)["title"], "Go to your decks")

# Tools > Lumen > Look, understood without AI: it says where the look is and never switches it (review: "go back to anki's
# original look" was an undo, "turn off the redesign" suspended cards about "redesign", "anki's own look" browsed AnKing)
LOOK_ANKI = ("go back to anki's original look", "go back to the normal anki look", "anki's own look", "anki's look", "use anki's normal interface",
             "plain anki", "vanilla anki", "stock anki", "turn off the redesign", "turn off restyle", "disable the reskin", "turn off lumen's look",
             "turn off the new look", "turn off the new dashboard", "i don't like the new interface", "can i keep the ai but use anki's look",
             "keep pip but go back to normal anki", "original look")
LOOK_LUMEN = ("bring back lumen's design", "use lumen's look", "turn the redesign back on", "turn on lumen's look", "restyle anki again")
looks = {q: intent.parse(q, W) for q in LOOK_ANKI + LOOK_LUMEN}
check("Look: says it's Tools → Lumen → Look, and changes nothing",
      {q: (p["kind"], p["intent"], "Tools → Lumen → Look" in p["text"], p["steps"]) for q, p in looks.items()},
      {q: ("say", "look", True, []) for q in LOOK_ANKI + LOOK_LUMEN})
check("...Anki's look: both of Anki's looks, by the menu's names",
      [q for q in LOOK_ANKI if not ("Anki's own look, with Lumen's tools" in looks[q]["text"] and "Anki's own look only" in looks[q]["text"])], [])
check("...Lumen's look: by the menu's name", [q for q in LOOK_LUMEN if not looks[q]["text"].endswith("Look → Lumen's look.")], [])
check("...on Anki's own look, with Lumen's tools already: the other one", intent.parse("go back to anki's original look", dict(W, look="tools"))["text"],
      "You're on Anki's own look, with Lumen's tools. For nothing of Lumen's on Anki's screens: "
      "Tools → Lumen → Look → Anki's own look only.")
check("...on Lumen's look already", intent.parse("use lumen's look", dict(W, look="lumen"))["text"], "Lumen's look is on already.")
check("...on Anki's own look only already: the one with Lumen's tools",
      "Look → Anki's own look, with Lumen's tools" in intent.parse("plain anki", dict(W, look="anki"))["text"], True)
check("...while themes and undo keep their answers", {q: (lambda p: (p["kind"], [(st["tool"], st["args"]) for st in p["steps"]]))(intent.parse(q, W)) for q in (
      "use the glass look", "use anki's theme", "follow anki", "switch to misty pines", "dark mode", "make it look darker", "go back", "undo",
      "undo that")}, {
      "use the glass look": ("do", [("set_theme", {"theme": "glass"})]), "use anki's theme": ("do", [("set_theme", {"theme": "system"})]),
      "follow anki": ("do", [("set_theme", {"theme": "system"})]), "switch to misty pines": ("do", [("set_theme", {"theme": "pines"})]),
      "dark mode": ("do", [("set_theme", {"theme": "midnight"})]), "make it look darker": ("none", []),
      "go back": ("do", [("undo_pip_changes", {"count": 1, "last_request": True})]),
      "undo": ("do", [("undo_pip_changes", {"count": 1, "last_request": True})]),
      "undo that": ("do", [("undo_pip_changes", {"count": 1, "last_request": True})])})
dl = intent.parse("go back to anki's original deck list", W)
check("...and going back to Anki's original deck list is that switch, not an undo",
      (dl["kind"], "Tools → Lumen → Use Anki's original deck list" in dl["text"]), ("say", True))
check("the AI is told the look is Tools → Lumen → Look", "Tools → Lumen → Look" in asst.COMMANDS, True)
# outside Lumen's look: a theme doesn't change Anki's screens, and the tours need Lumen's home screen, so Pip says so
for lk in ("tools", "anki"):
    th = intent.parse("dark mode", dict(W, look=lk))
    check(f"look {lk}: 'dark mode' says Anki's own light or dark is in Anki's Preferences (no theme change)",
          (th["kind"], th["steps"], "Anki's Preferences" in th["text"], "Lumen's look" in th["text"]), ("say", [], True, True))
    tour = intent.parse("show me around", dict(W, look=lk))
    check(f"look {lk}: 'show me around' says the tours need Lumen's look (none opens)",
          (tour["kind"], tour["steps"], "Lumen's look first" in tour["text"]), ("say", [], True))
check("Lumen's look: 'dark mode' still switches the theme", intent.parse("dark mode", dict(W, look="lumen"))["steps"][0]["tool"], "set_theme")
check("Lumen's look: 'show me around' still opens the tour",
      intent.parse("show me around", dict(W, look="lumen"))["steps"], [{"tool": "run_action", "args": {"id": "coach"}}])

# the first row says which of the bar's own rows it amounts to, so that one isn't listed again under it
fresh("deckBrowser")
here = asst._here()
same = {q: (asst.find(q, here).get("intent") or {}).get("id") for q in
        ("customize", "welcome tour", "settings", "turn on focus", "tour", "theme midnight", "suspend my renal leeches")}
check("bar: the first row's own action (it isn't listed twice)", same,
      {"customize": "customize", "welcome tour": "onboard", "settings": "profile", "turn on focus": "focus", "tour": "coach",
       "theme midnight": "theme:midnight", "suspend my renal leeches": ""})
check("bar: a one-step plan that changes nothing on screen has none", asst._bar_same(
    [{"tool": "run_action", "args": {"id": "pip", "on": True}}], {"mascot": True}), "")

# the bar's ranking (web/assistant.js), in node, on these actions: "theme" lists every theme, in the menu's order
import subprocess  # noqa: E402

ajs = open(os.path.join(ROOT, "web", "assistant.js"), encoding="utf-8").read()
fn = lambda name: ajs[ajs.index("  function " + name + "("):].split("\n  }\n")[0] + "\n  }\n"  # noqa: E731
acts_list = asst.actions()
probe = (fn("score") + fn("rankActions") + "const A = " + json.dumps(acts_list) + ";\n"
         "const out = {}; for (const q of " + json.dumps(["theme", "Theme:", "the", "pines", "custom", ""]) + ") "
         "out[q] = rankActions(A, q).map((a) => a.t);\n"
         "out.without = rankActions(A.filter((a) => a.id !== 'customize'), 'customize').map((a) => a.t);\n"
         "console.log(JSON.stringify(out));")
try:
    r = subprocess.run(["node", "-e", probe], capture_output=True, text=True, timeout=30)
    got = json.loads(r.stdout or "null") or {}
    if not got:
        print(r.stderr[-800:])
    labels = ["Theme: " + asst.THEME_LABELS[t] for t in asst.THEME_NAMES]
    check("bar: 'theme' lists every theme in the menu's order (Misty pines first), then the best of the rest",
          got.get("theme"), labels + ["Customize"])
    check("bar: 'Theme:' too", got.get("Theme:"), labels)
    check("bar: three letters still rank (the four best)", len(got.get("the") or []), 4)
    check("bar: one theme by name", (got.get("pines") or [""])[0], "Theme: Misty pines")
    check("bar: Customize ranks first for its name", (got.get("custom") or [""])[0], "Customize")
    check("bar: the first row's action left out", "Customize" in (got.get("without") or []), False)
    check("bar: nothing typed: seven", len(got.get("") or []), 7)
except FileNotFoundError:
    print("(node not found: the bar's ranking not run)")

# gate round 3, integrator pass: the six readings the second pass's verifier found
check("the day said before a comma is the day they got them wrong", [_q_on(x, "2026-11-29") for x in (
      "the cards i failed on friday, push them to monday", "the cards i got wrong on monday, can you push them to saturday",
      "cards i failed 3 days ago, push them to tomorrow", "the cards i failed since monday, push them to saturday")],
      ["rated:3:1 -rated:2:1", "rated:7:1 -rated:6:1", "rated:4:1 -rated:3:1", "rated:7:1"])
check("...and a later day still isn't", [_q_on(x, "2026-11-29") for x in (
      "flag the cards i failed today red so i can look at them on friday", "bring the cards i missed back on friday",
      "the cards i failed today, push them to friday")], ["rated:1:1"] * 3)
check("swapping two flag colours is asked, never done as two flags", [intent.parse(x, world())["intent"] for x in (
      "flag my red flags blue and my blue flags red", "flag the red ones orange and the orange ones red",
      "change my blue flags to red and my red flags to blue", "turn my red flags green and my green flags red")], ["flag_swap"] * 4)
check("...two colours made one is still one change", _steps("flag my red flags and my blue flags purple", "home"),
      [("flag_cards", {"query": "(flag:1 OR flag:4)", "flag": 7})])
check("missing a deck, then unsuspend: every suspended card of it", [_steps(x, "home")[0][1]["query"].startswith("(tag:leech") for x in (
      "i've been missing pharm, unsuspend it", "i've been missing renal, unsuspend them")], [False, False])
check("...getting it wrong, then suspend: the ones they keep failing",
      _steps("i've been getting cardio wrong, suspend them", "home")[0][1]["query"].startswith("(tag:leech OR prop:lapses>=4)"), True)
check("i'll do it myself is nothing to do", [intent.parse(x, world())["intent"] for x in (
      "never mind, i'll do it myself", "scratch that, i'll do it manually", "never mind, i'll just do it in the browser", "i'll do it myself")],
      ["nevermind"] * 4)
check("a timer they're fed up with is paused, never started", [_steps(x, "home") for x in (
      "the timer is annoying, turn it off", "the timer keeps beeping, can you turn it off", "i hate the timer, kill it",
      "the study timer, turn it off please", "i'm done with the timer")], [[("focus_timer", {"action": "pause"})]] * 5)
check("...and Focus they're fed up with is turned off", _steps("focus mode is too much, turn it off", "focus"),
      [("set_focus_mode", {"on": False})])
check("...while 'the timer, start it' still starts it", _steps("the timer, start it", "home"), [("focus_timer", {"action": "start"})])
check("asking politely in a later part", [_steps(x, "home")[0][0] for x in (
      "i've been struggling with pharm, can you show them to me", "i've been failing cardio, could you show them to me")], ["browse"] * 2)

for src in (open(os.path.join(ROOT, n), encoding="utf-8").read() for n in ("intent.py", "assistant.py", "actions.py")):
    check("no em or en dashes in the source", bool(re.search("[\u2013\u2014]", src)), False)

if fails:
    print(f"{fails} of {count} checks FAILED")
    sys.exit(1)
print(f"all {count} checks passed")
