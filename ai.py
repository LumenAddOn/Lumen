"""The card on screen, put into words: its question and full answer, the
"Explain card" prompt built from your Explain settings (Profile), and the
Google query. Used by the Explain sidebar and by your study assistant."""

from __future__ import annotations

import re
from urllib.parse import quote_plus

from aqt import mw

from .util import answer_only, conf, strip

DEFAULT_SOURCE_RULES = (
    "Use accredited sources only: peer-reviewed journals indexed in PubMed (e.g. NEJM, JAMA, The Lancet, Annals of "
    "Internal Medicine), standard medical textbooks (e.g. Harrison's, Robbins, Katzung, Goodman & Gilman, Guyton & Hall, "
    "First Aid) and official guidelines (e.g. CDC, NIH, FDA, WHO, USPSTF, specialty societies such as ACC/AHA, IDSA, ADA); "
    "prefer US sources. Cite the source for key claims (PMID/DOI, or textbook + edition). Never invent a citation; if "
    "you aren't sure, say so and mark it [unverified]. Point out anything outdated, debated, or that conflicts with "
    "current guidelines."
)


def source_rules() -> str:
    """Your source rules (Profile → Explain card) as prompt text."""
    return (conf().get("source_rules") or "").strip() or DEFAULT_SOURCE_RULES


# ------------------------------------------------------------------ the card
def current_card():
    return getattr(mw.reviewer, "card", None) if mw.state == "review" else None


# Fields that hold study-resource links/videos/notes, not the card's content
# (AnKing: First Aid, Sketchy, Pixorize, Bootcamp, OME, Physeo, Pathoma, B&B…).
_RESOURCE_FIELD = re.compile(
    r"first ?aid|sketchy|pixorize|bootcamp|b ?& ?b|boards|\bome\b|onlinemeded|physeo|pathoma|amboss|"
    r"uworld|lecture|missed|resource|occlusion|one by one|personal|textbook|source|image|video|link",
    re.I,
)
_EXTRA_FIELD = re.compile(r"^(back )?extra$|^notes?$|^explanation$", re.I)
_FIELD_REF = re.compile(r"\{\{([^#/^!{}][^{}]*)\}\}")
_CLOZE = re.compile(r"\{\{c(\d+)::(.*?)(?:::(.*?))?\}\}", re.S)


def _template_fields(fmt: str, names: set[str]) -> list[str]:
    """Fields a template shows directly, in order (skips hint:/type: filters,
    Tags, FrontSide and other special fields)."""
    out = []
    for ref in _FIELD_REF.findall(fmt):
        parts = [p.strip() for p in ref.split(":")]
        field, filters = parts[-1], [f.lower() for f in parts[:-1]]
        if field in names and not ({"hint", "type"} & set(filters)) and field not in out:
            out.append(field)
    return out


def _clean(html: str, limit: int) -> str:
    text = strip(html, 100000)
    text = re.sub(r"\S*::\S*", " ", text)  # any stray hierarchical tag
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def card_qa(card) -> tuple[str, str]:
    """(question, answer) taken from the note's own fields, not the rendered
    card, which on decks like AnKing also contains tags, resource buttons and
    repeated text."""
    note = card.note()
    names = set(note.keys())
    tmpl = card.template()
    is_cloze = note.note_type().get("type") == 1

    if is_cloze:
        n = str(card.ord + 1)
        cloze_fields = [f for f in _template_fields(tmpl["qfmt"], names)] or [note.keys()[0]]
        cloze_fields = [f for f in cloze_fields if _CLOZE.search(note[f])] or cloze_fields[:1]
        src = " ".join(note[f] for f in cloze_fields)
        hide = lambda m: (f"[{m.group(3)}]" if m.group(3) else "[...]") if m.group(1) == n else m.group(2)
        question = _clean(_CLOZE.sub(hide, src), 1500)
        answer = _clean(_CLOZE.sub(lambda m: m.group(2), src), 1500)
        extra = [f for f in note.keys() if _EXTRA_FIELD.match(f) and strip(note[f], 5)]
        if extra:
            answer += "\nExtra: " + _clean(note[extra[0]], 800)
        return question, answer

    q_fields = [f for f in _template_fields(tmpl["qfmt"], names) if not _RESOURCE_FIELD.search(f)]
    a_fields = [
        f for f in _template_fields(tmpl["afmt"], names)
        if f not in q_fields and not _RESOURCE_FIELD.search(f) and strip(note[f], 5)
    ][:2]
    if not q_fields:  # unusual template: fall back to the rendered card
        return _clean(card.question(), 1500), _clean(answer_only(card.answer()), 1500)
    question = _clean(" ".join(note[f] for f in q_fields), 1500)
    answer = _clean(" ".join(note[f] for f in a_fields), 1500) if a_fields else _clean(answer_only(card.answer()), 1500)
    return question, answer


def explain_inputs(card=None) -> dict | None:
    """Everything 'Explain card' may use (gathered on the main thread). `card`: another card than the
    one you're reviewing (the Browser's preview, for an explained selection)."""
    card = card or current_card()
    if not card:
        return None
    from . import profile

    q, a = card_qa(card)
    p = profile.get()
    return {
        "q": q, "a": a, "cloze": card.note().note_type().get("type") == 1,
        "deck": mw.col.decks.name(card.odid or card.did).replace("::", " › "),
        "rules": source_rules(), "about": (p.get("about") or "").strip(),
        "depth": profile.DEPTHS[p["depth"]][0], "depth_text": profile.depth_text(p),
        "resources": profile.outside_resources(p),   # (your own decks aren't somewhere to look a topic up)
    }


def question_prompt(question: str) -> str:
    """A study question you asked your assistant, for Claude or ChatGPT: who you are, the question,
    how deep, which sources (your Explain settings). Your assistant doesn't answer these itself."""
    from . import profile

    p = profile.get()
    about = (p.get("about") or "").strip()
    lines = [((about + " ") if about else "") + question.strip(), ""]
    lines.append(f"How I'd like it ({profile.DEPTHS[p['depth']][0].lower()}): {profile.depth_text(p)}")
    if profile.outside_resources(p):
        lines.append(f"Where it helps, tell me where this is covered in {', '.join(profile.outside_resources(p))}.")
    rules = source_rules()
    if rules:
        lines.append(f"Sources: {rules}")
    return "\n".join(lines)


def template_prompt(d: dict) -> str:
    """The preset: who you are, the card (with its full answer), how deep, which sources. Instant."""
    lines = [((d["about"] + " ") if d["about"] else "") + "Please explain this Anki flashcard.", ""]
    lines.append(f"Card{' (cloze)' if d.get('cloze') else ''}: {d['q']}")
    lines.append(f"Answer{' (the full statement)' if d.get('cloze') else ''}: {d['a']}")
    lines.append("")
    lines.append(f"How I'd like it ({d['depth'].lower()}): {d['depth_text']}")
    if d["resources"]:
        lines.append(f"Where it helps, tell me where this is covered in {', '.join(d['resources'])}.")
    if d["rules"]:
        lines.append(f"Sources: {d['rules']}")
    return "\n".join(lines)


# ------------------------------------------------------------------ a part of the card you selected
SELECTION_MAX = 1200   # characters of a selected passage put in the question (the card itself is capped at 1500)
_INVISIBLE = re.compile(r"[\u200b-\u200f\u2060\ufeff\ue000-\uf8ff]")   # zero-width marks, math fonts' private glyphs


def clean_selection(text: str, limit: int = SELECTION_MAX) -> tuple[str, bool]:
    """The selected text as one tidy line, and whether it was cut short (at a word, never mid-word)."""
    text = _INVISIBLE.sub("", text or "").replace("\u00a0", " ")
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > 1 and text[0] in "\"\u201c" and text[-1] in "\"\u201d":   # already in quotes: the prompt adds its own
        text = text[1:-1].strip()
    if len(text) <= limit:
        return text, False
    cut = text[:limit]
    if " " in cut[limit // 2:]:
        cut = cut[: cut.rindex(" ")]
    return cut.rstrip(" ,;:") + "\u2026", True


def selection_label(text: str, n: int = 30) -> str:
    """The menu's short form of a selection: its first ~n characters (whole words when it can)."""
    text = clean_selection(text, 10000)[0]
    if len(text) <= n:
        return text
    cut = text[:n]
    if " " in cut[n // 2:]:
        cut = cut[: cut.rindex(" ")]
    return cut.rstrip(" ,;:.") + "\u2026"


def selection_prompt(selection: str, d: dict | None, extras: dict | None = None) -> str:
    """'Explain' for a part of the card. It starts: What is "<selection>" and how does it work? The whole card
    follows only as background so the site understands it. `d` is explain_inputs() (None: no card, e.g. the
    study page); `extras` (no card) carries your about/depth/resources/rules. Instant, no AI."""
    sel, cut = clean_selection(selection)
    p = d or extras or {}
    about = (p.get("about") or "").strip()
    lines = [f'What is "{sel}" and how does it work?']
    if cut:
        lines.append(f"(I selected a longer passage; this is its first {SELECTION_MAX} characters.)")
    if about:
        lines += ["", about]
    if d:
        lines += ["", "I selected it on this Anki flashcard. For background, the whole card:"]
        lines.append(f"Card{' (cloze)' if d.get('cloze') else ''}: {d['q']}")
        lines.append(f"Answer{' (the full statement)' if d.get('cloze') else ''}: {d['a']}")
        lines += ["", "Focus on the part I selected. Use the rest of the card only to understand it."]
    elif p.get("deck"):
        lines += ["", f"It's from my Anki deck {p['deck']}."]
    lines.append("")
    if p.get("depth"):
        lines.append(f"How I'd like it ({p['depth'].lower()}): {p.get('depth_text', '')}")
    if p.get("resources"):
        lines.append(f"Where it helps, tell me where this is covered in {', '.join(p['resources'])}.")
    if p.get("rules"):
        lines.append(f"Sources: {p['rules']}")
    return "\n".join(lines).rstrip()


def selection_query(selection: str, card=None, mode: str | None = None) -> str:
    """For Google. AI Mode (Profile > Explain > Google): your words, What is "<selection>" and how does it
    work?, then the card it's on (`card`) as context. Search: what is <selection> and how does it work
    (classic Google reads about 32 words, so a long selection is shortened)."""
    if (mode or google_mode()) == "ai":
        sel = clean_selection(selection, GOOGLE_SELECTION_MAX)[0]
        head = f'What is "{sel}" and how does it work?'
        fact = _ai_fact(card) if card is not None else ""
        if not fact:
            return head
        body, cut = _cap(fact, max(300, GOOGLE_MAX - len(head)))
        return f"{head} Context, from my flashcard: {_end(body)}" + (" (The card goes on; this is its first part.)" if cut else "")
    words = clean_selection(selection, 10000)[0].rstrip("\u2026").split()
    if len(words) > 24:
        words = words[:24]
        words[-1] = words[-1].rstrip(",;:.")
    return "what is " + " ".join(words) + " and how does it work"


# ------------------------------------------------------------------ OpenEvidence's question style
# OpenEvidence answers one focused clinical question from the medical literature and cites its sources by
# itself, so its questions are short: who you are, the question, the card and one line on depth. No source
# rules (it already cites) and no study resources (it can't look inside First Aid or Boards and Beyond).
EVIDENCE_MAX = 600   # characters of the card's question and of its answer (they're capped at 1500 elsewhere)
EVIDENCE_DEPTH = {   # your depth (Profile → Explain), in a line
    "Big picture": "Keep it short and simple.",
    "Framework": "Include where it fits in the bigger topic and how to tell look-alikes apart.",
    "Mechanistic": "Go step by step through the mechanism, with the clinical correlation.",
}


def _shorten(text: str, limit: int) -> str:
    """At most `limit` characters, cut at a word (never mid-word)."""
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    if " " in cut[limit // 2:]:
        cut = cut[: cut.rindex(" ")]
    return cut.rstrip(" ,;:") + "\u2026"


def _evidence_tail(p: dict) -> list:
    line = EVIDENCE_DEPTH.get(p.get("depth") or "", "")
    return [line] if line else []


def _evidence_card(d: dict) -> list:
    a = (d.get("a") or "").split("\nExtra:")[0]   # the card's statement; its Extra field is for you, not the question
    return [f"Card{' (cloze)' if d.get('cloze') else ''}: {_shorten(d['q'], EVIDENCE_MAX)}",
            f"Answer{' (the full statement)' if d.get('cloze') else ''}: {_shorten(a, EVIDENCE_MAX)}"]


def evidence_prompt(d: dict) -> str:
    """'Explain card' on OpenEvidence: a short clinical question about the card. Instant, no AI."""
    about = (d.get("about") or "").strip()
    lines = [((about + " ") if about else "") + "Why is this flashcard true, and how does it work?"]
    lines += _evidence_card(d) + _evidence_tail(d)
    return "\n".join(lines)


def evidence_selection_prompt(selection: str, d: dict | None, extras: dict | None = None) -> str:
    """'Explain' for a part of the card, on OpenEvidence: your words first (What is "<selection>" and how does
    it work?), then the card, shortened, as context."""
    sel, cut = clean_selection(selection, EVIDENCE_MAX)
    p = d or extras or {}
    about = (p.get("about") or "").strip()
    lines = [f'What is "{sel}" and how does it work?']
    if cut:
        lines.append(f"(I selected a longer passage; this is its first {EVIDENCE_MAX} characters.)")
    if about:
        lines.append(about)
    if d:
        lines.append("Context, from my flashcard:")
        lines += _evidence_card(d)
    elif p.get("deck"):
        lines.append(f"It's from my {p['deck']} deck.")
    lines += _evidence_tail(p)
    return "\n".join(lines)


def evidence_question(question: str, about: str = "") -> str:
    """A study question you asked your assistant, for OpenEvidence: who you are and the question, nothing more."""
    about = (about or "").strip()
    return ((about + " ") if about else "") + question.strip()


def your_settings() -> dict:
    """Your Explain settings (who you are, depth, resources, source rules), for a selection with no card."""
    from . import profile

    p = profile.get()
    out = {"about": (p.get("about") or "").strip(), "depth": profile.DEPTHS[p["depth"]][0],
           "depth_text": profile.depth_text(p), "resources": profile.outside_resources(p), "rules": source_rules()}
    try:
        if mw.col is not None and mw.state == "overview":
            out["deck"] = mw.col.decks.current()["name"].replace("::", " \u203a ")
    except Exception:  # noqa: BLE001
        pass
    return out


_CRAFT_SYSTEM = (
    "You write the message a student will send to {site} to understand one flashcard. "
    "Write it in the student's first person, ready to paste, with no preamble and no quotes around it. "
    "Include the card's question and answer exactly as given. Then ask for an explanation shaped to this topic: "
    "name the specific concepts worth explaining (e.g. the mechanism, pathway, or clinical picture this card is really about), "
    "the classic confusions or look-alikes, and a memory hook. Follow the student's preferences on length and depth, and ask "
    "where it's covered in their resources if they listed any. If source rules are given, keep their substance in one or two "
    "sentences (cite sources, no invented citations, flag outdated info). Under 170 words. Plain text."
)


def craft_prompt(d: dict, site: str) -> str:
    """Gemini phrases the Explain message for Claude/ChatGPT (falls back to the template)."""
    from . import brain

    brief = (
        f"About the student: {d['about'] or 'a student'}\n"
        f"Deck: {d['deck']}\nQuestion: {d['q']}\nAnswer (full): {d['a']}\n"
        f"Depth they want ({d['depth']}): {d['depth_text']}\n"
        + (f"Their resources: {', '.join(d['resources'])}\n" if d["resources"] else "")
        + (f"Source rules: {d['rules']}\n" if d["rules"] else "")
    )
    name = {"claude": "Claude", "chatgpt": "ChatGPT"}.get(site, "an AI tutor")
    out = brain.ask(brief, _CRAFT_SYSTEM.format(site=name), temperature=0.3, max_tokens=700)
    return out.strip().strip('"') or template_prompt(d)


_DANGLING = {"and", "or", "of", "to", "the", "a", "an", "which", "that", "with", "by", "in", "on", "for", "as", "is", "are", "but"}


def card_fact(card) -> tuple[str, list[str]]:
    """(the card as one statement with every cloze filled in, the answer(s) this card tests)."""
    note = card.note()
    if note.note_type().get("type") == 1:  # cloze
        names = set(note.keys())
        fields = [f for f in _template_fields(card.template()["qfmt"], names)] or [note.keys()[0]]
        fields = [f for f in fields if _CLOZE.search(note[f])] or fields[:1]
        src = " ".join(note[f] for f in fields)
        n = str(card.ord + 1)
        tested = [_clean(m.group(2), 200) for m in _CLOZE.finditer(src) if m.group(1) == n]
        return _clean(_CLOZE.sub(lambda m: m.group(2), src), 4000), [t for t in tested if t]
    q, a = card_qa(card)
    a = a.split("\nExtra:")[0]
    return f"{q} {a}".strip(), []  # question + answer, kept whole


def _focus(text: str, tested: list[str], max_words: int) -> str:
    """The part of the card that matters: the sentence(s) holding the tested answer, trimmed around it."""
    text = re.sub(r"\[[^\]]*\]|[{}<>|]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    low = [t.lower() for t in tested if t]
    sents = re.split(r"(?<=[.!?;])\s+", text)
    keep = [x for x in sents if any(t in x.lower() for t in low)] or sents
    words = " ".join(keep).split()
    if len(words) <= max_words:
        return " ".join(words)
    # centre the window on the first tested answer
    joined = " ".join(words).lower()
    at = next((joined.find(t) for t in low if joined.find(t) >= 0), 0)
    w_at = joined[:at].count(" ")
    start = max(0, min(len(words) - max_words, w_at - max_words // 3))
    cut = words[start:start + max_words]
    while cut and cut[-1].lower().strip(",;:") in _DANGLING:  # don't end on "and", "of", "which"…
        cut.pop()
    return " ".join(cut).rstrip(",;:")


def google_query(why: bool = True, mode: str | None = None) -> str | None:
    """The card with its full answer filled in, + 'why and how does this work'. No AI: instant.
    AI Mode (Profile > Explain > Google, and `why`): the whole card as one statement + 'Why is this true, and
    how does it work?'. Search, or not `why` (PubMed): a short window of words around the answer."""
    card = current_card()
    if not card:
        return None
    if why and (mode or google_mode()) == "ai":
        return google_ai_question(card)
    text, tested = card_fact(card)
    q = _focus(text, tested, 26 if why else 18)  # Google reads ~32 words
    return (q + ", why and how does this work?") if why else q


# ------------------------------------------------------------------ Google: AI Mode or Search
# Classic Google search reads only about 32 words, so Search sends a short window around the answer. Google's
# AI Mode (udm=50) takes a long question in plain words, so it gets the whole card. AI Mode isn't offered in
# every country: there Google shows its usual results for the long question (Profile > Explain > Google: Search).
GOOGLE_MAX = 1500             # characters of the card in an AI Mode question (cut at a word, with a note)
GOOGLE_SELECTION_MAX = 400    # characters of a selected passage in one
GOOGLE_MODES = ("ai", "search")


def google_mode() -> str:
    """'ai' (Google's AI Mode, the whole card: the default) or 'search' (classic search, key words)."""
    return "search" if conf().get("google_mode") == "search" else "ai"


GOOGLE = "https://www.google.com"


def google_url(text: str, mode: str | None = None) -> str:
    """The Google page for `text`: AI Mode, or a classic search."""
    if (mode or google_mode()) == "ai":
        return GOOGLE + "/search?udm=50&q=" + quote_plus(text)
    return GOOGLE + "/search?q=" + quote_plus(text)


# ------------------------------------------------------------------ the deck on the study page
# On the study page there's no card yet, so Explain's button asks about the deck you're on instead.
_DECK_JUNK = re.compile(r"^(default|custom study session|filtered deck \d+)$|^[#_$]", re.I)


def deck_topic(did=None) -> str | None:
    """The deck you're on, as words for a question ("Cardiology › Heart failure"), or None when its name says
    nothing about a topic (Default, a filtered deck, an AnKing-style "#AK_..." part)."""
    try:
        if did is None:
            if mw.state != "overview":
                return None
            did = mw.col.decks.get_current_id()
        name = mw.col.decks.name(did)
    except Exception:  # noqa: BLE001  (no collection, or the deck is gone)
        return None
    parts = [re.sub(r"[_]+", " ", p).strip() for p in (name or "").split("::")]
    parts = [p for p in parts if p and not _DECK_JUNK.search(p) and not re.fullmatch(r"v?\d+(\.\d+)*", p, re.I)]
    return " \u203a ".join(parts[-3:]) or None


def deck_question(topic: str) -> str:
    """A question about a whole deck, for ChatGPT, Claude or OpenEvidence (your Explain settings are added)."""
    return (f"I'm studying {topic}. Give me an overview of its key ideas: how they fit together, and the points "
            "that are easiest to mix up.")


def deck_google(topic: str, mode: str | None = None) -> str:
    """The same for Google: a question for AI Mode, a few words for Search."""
    if (mode or google_mode()) == "ai":
        return f"I'm studying {topic}. Give me an overview of the key ideas and how they fit together."
    return topic.replace(" \u203a ", " ") + " key concepts overview"


def _cap(text: str, limit: int) -> tuple[str, bool]:
    """At most `limit` characters, cut at a word; and whether it was cut."""
    text = re.sub(r"\s+", " ", text or "").strip()
    return (text, False) if len(text) <= limit else (_shorten(text, limit), True)


def _end(text: str) -> str:
    """Ends a sentence, so the question after it reads as a new one."""
    return text if not text or text[-1] in ".?!\u2026" else text + "."


def _ai_fact(card) -> str:
    """The whole card as one statement: a cloze with every blank filled, else its question and answer (no Extra)."""
    if card.note().note_type().get("type") == 1:
        return card_fact(card)[0]
    q, a = card_qa(card)
    q, a = q.strip(), a.split("\nExtra:")[0].strip()
    if not (q and a):
        return q or a
    return f"{q} {a}" if q[-1] in ".?!:" else f"{q}: {a}"


def google_ai_question(card) -> str:
    """'Google card' in AI Mode: the whole card, then 'Why is this true, and how does it work?'."""
    body, cut = _cap(_ai_fact(card), GOOGLE_MAX)
    note = f" (This is the first {GOOGLE_MAX} characters of a longer card.)" if cut else ""
    return f"{_end(body)}{note} Why is this true, and how does it work?"
