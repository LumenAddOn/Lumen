"""Where you are right now, in words Pip can act on.

Pip reads this before every reply: which window you're asking from, which
folder you've opened on the home screen, the deck on the study page, the card
you're reviewing, what's selected in the Browser, what you're typing in the
Add window. It also spells out what "here", "this deck" and "these cards"
mean, so "make me a deck" while you're inside a folder makes it in that folder.

Two shorthands Pip can put in any search, swapped for the real thing just
before a tool runs (expand): `lumen:selected` (the cards selected in the
Browser) and `uworld:957,1043` / `amboss:…` / `qid:…` (question-bank IDs).

chips() is the row of suggestions at the bottom of the chat, picked for the
screen you're on.
"""

from __future__ import annotations

import re

from aqt import dialogs, mw

from .util import conf, lumen_home, strip

SELECTED = "lumen:selected"
_QID = re.compile(r"(?i)\b(uworld|amboss|qid):\s*([A-Za-z0-9]+(?:(?:\s*,\s*|\s+(?=\d+(?:\s|,|\)|$)))[A-Za-z0-9]+)*)")


def _short(tag: str) -> str:
    return re.sub(r"^#?AK_Step\d_v\d+::", "", tag)


def _open(name: str):
    """An open Anki dialog (Browser, AddCards…), or None."""
    try:
        inst = dialogs._dialogs.get(name, [None, None])[1]
        return inst if inst is not None and inst.isVisible() else None
    except Exception:
        return None


def _deck_name(did) -> str:
    try:
        return mw.col.decks.name(did) if did else ""
    except Exception:
        return ""


def _selected_cids() -> list[int]:
    b = _open("Browser")
    try:
        return list(b.selected_cards()) if b else []
    except Exception:
        return []


# ------------------------------------------------------------------ per place
def _main() -> tuple[list[str], list[str]]:
    """(facts, how-to-read-'here') for the main window."""
    from . import ai

    col, st = mw.col, mw.state
    facts, here = [], []
    if st == "deckBrowser":
        at = conf().get("decknav_at") if lumen_home() else None   # (folders: Lumen's home screen, not Anki's deck list)
        mode = conf().get("decknav_mode", "folders")
        folder = _deck_name(at) if (at and mode == "folders") else ""
        if folder:
            depth = folder.count("::") + 1
            kids = [n.split("::")[-1] for n, _ in col.decks.children(at) if n.count("::") == depth]
            facts.append(f"Home screen, inside the folder “{folder}”" + (f" (subdecks: {', '.join(kids[:12])})" if kids else "") + ".")
            here.append(f"“here / this folder” = deck {folder}. A new deck with no place given goes inside it: “{folder}::<name>”.")
        else:
            facts.append("Home screen, top level of the deck list.")
    elif st == "overview":
        d = col.decks.current()["name"]
        facts.append(f"Study page of the deck “{d}”.")
        here.append(f"“this deck / here” = {d}. A new deck with no place given goes inside it: “{d}::<name>”.")
    elif st == "review":
        card = ai.current_card()
        if card:
            n = card.note()
            d = _deck_name(card.odid or card.did)
            tags = [_short(t) for t in n.tags if not t.startswith("!")]
            facts.append(f"Reviewing “{_deck_name(col.decks.current()['id'])}”. Card on screen: cid:{card.id} nid:{card.nid}, deck “{d}”"
                         + (f", tags: {', '.join(tags[:6])}" if tags else "") + ".")
            here.append(f"“this card” = cid:{card.id}; its note = nid:{card.nid}; “this deck” = {d}.")
    return facts, here


def _browser() -> tuple[list[str], list[str]]:
    b = _open("Browser")
    if not b:
        return [], []
    facts, here = [], []
    try:
        search = b.current_search()
    except Exception:
        search = ""
    try:
        cids = list(b.selected_cards())
    except Exception:
        cids = []
    facts.append(f"Browse window open, search: {search or '(none)'}; {len(cids):,} card(s) selected.")
    if cids:
        here.append(f"“these / the selected cards” = query {SELECTED} (can be combined, e.g. “{SELECTED} is:suspended”).")
    if search:
        here.append(f"“the cards I'm looking at / this search” = {search}")
    card = getattr(b, "card", None)
    if card is not None:
        try:
            n = card.note()
            facts.append(f"Browse editor shows nid:{n.id} cid:{card.id} “{strip(n.fields[0], 60)}”.")
            here.append(f"“this card / note” in Browse = cid:{card.id} / nid:{n.id}.")
        except Exception:
            pass
    return facts, here


def _add() -> tuple[list[str], list[str]]:
    a = _open("AddCards")
    if not a:
        return [], []
    facts, here = [], []
    try:
        did = a.deck_chooser.selected_deck_id
        nt = mw.col.models.get(a.notetype_chooser.selected_notetype_id)["name"]
        note = a.editor.note
        typed = " | ".join(f"{k}: {strip(v, 50)}" for k, v in (note.items() if note else []) if strip(v, 5))
        facts.append(f"Add window open: deck “{_deck_name(did)}”, note type {nt}" + (f", typed so far: {typed}" if typed else "") + ".")
        here.append(f"Cards they ask you to make now go to {_deck_name(did)} unless they say otherwise.")
    except Exception:
        facts.append("Add window open.")
    return facts, here


def expand(text: str) -> str:
    """Swap the shorthands in a tool's search for real searches (just before the tool runs)."""
    # models quote them like tag:"…" searches: '"lumen:selected"', '"uworld:957"', 'uworld:"957,1043"'
    text = re.sub(r"(?i)[\"']((?:lumen:selected|(?:uworld|amboss|qid):[^\"']*))[\"']", r"\1", text)
    text = re.sub(r"(?i)\b(uworld|amboss|qid):\"([^\"]*)\"", r"\1:\2", text)
    if SELECTED in text:
        cids = _selected_cids()
        # every selected card (no cap: the Browser can have thousands selected)
        text = text.replace(SELECTED, "(" + ("cid:" + ",".join(str(int(c)) for c in cids) if cids else "cid:0") + ")")
    if ":" in text and _QID.search(text):
        from . import knowledge

        def one(m: re.Match) -> str:
            ids = re.split(r"[\s,]+", m.group(2).strip())
            return knowledge.qid_search(ids, m.group(1).lower() if m.group(1).lower() != "qid" else "any")[0]

        text = _QID.sub(one, text)
    return text


def shown(text: str) -> str:
    """A search as the person should read it on a "Do it" card."""
    return re.sub(r"\s+", " ", text.replace(SELECTED, "the selected cards")).strip()


def _asked_from(origin) -> str:
    try:
        if origin is not None and origin is not mw.web:
            win = origin.window().parentWidget() or origin.window()
            return {"Browser": "Browse", "AddCards": "Add", "NewAddCards": "Add", "ProfileWindow": "Profile",
                    "NewDeckStats": "Stats", "DeckStats": "Stats"}.get(type(win).__name__, type(win).__name__)
    except RuntimeError:
        pass
    return "main"


def describe(origin=None) -> str:
    """The 'WHERE THE USER IS' block for Pip's instructions.

    `origin` is the web view the question came from (main window, or Pip's
    window over Browse / Add / Stats / Profile)."""
    if not mw.col:
        return ""
    where = _asked_from(origin)
    facts = [f"Asking from {'the main window' if where == 'main' else f'the {where} window'}."]
    here: list[str] = []
    order = ([_browser, _add, _main] if where == "Browse" else
             [_add, _browser, _main] if where == "Add" else [_main, _browser, _add])
    for part in order:  # the place they're asking from comes first and wins ties
        f, h = part()
        facts += f
        here += h
    return "WHERE THE USER IS\n- " + "\n- ".join(facts + here)


# ------------------------------------------------------------------ suggestion chips
def _chip(kind: str, label: str, text: str, send: bool = False) -> dict:
    """label: what the chip says; text: what tapping it puts in the message box; send: it's a whole request."""
    return {"kind": kind, "label": label, "text": text, "send": send}


def chips(origin=None) -> list[dict]:
    """Up to 6 suggestions for the bottom of the chat, for the screen the chat is on. Cheap (it runs as the
    chat opens), and no deck or card text in them: the main window's page can also hold a deck's own scripts."""
    if not mw.col:
        return []
    here: list[dict] = []
    qbank = False
    try:
        where = _asked_from(origin)
        if where == "Browse" and _selected_cids():
            here = [_chip("move", "Move selected to…", "Move the selected cards to the deck "),
                    _chip("tag", "Tag selected…", "Tag the selected cards with "),
                    _chip("unsuspend", "Unsuspend selected", "Unsuspend the selected cards", True)]
        elif where == "main" and mw.state == "review":
            here = [_chip("suspend", "Suspend this card", "Suspend this card", True),
                    _chip("explain", "Explain this card", "Explain this card", True)]
        elif where == "main" and mw.state == "overview":
            here = [_chip("filtered", "Filtered deck from this…", "Make a filtered deck from this deck of ")]
        elif where == "main" and mw.state == "deckBrowser" and lumen_home() and conf().get("decknav_at") \
                and conf().get("decknav_mode", "folders") == "folders":
            here = [_chip("deck", "New deck here…", "Make a deck in here called ")]
        qbank = bool(mw.col.db.scalar("select 1 from tags where tag like ? limit 1", "%#uworld::%"))
    except Exception:
        pass
    general = [_chip("unsuspend", "Unlock UWorld IDs…", "Unsuspend UWorld questions ") if qbank
               else _chip("unsuspend", "Unsuspend…", "Unsuspend the cards tagged "),
               _chip("move", "Move cards…", "Move the cards tagged "),
               _chip("filtered", "Filtered deck…", "Make a filtered deck of "),
               _chip("due", "Due tomorrow?", "How many reviews are due tomorrow?", True),
               _chip("weak", "My weak spots", "What are my weak spots this week?", True),
               _chip("deck", "New deck…", "Make a deck called "),
               _chip("tag", "Tag cards…", "Tag the cards about ")]
    taken = {c["kind"] for c in here}
    return (here + [c for c in general if c["kind"] not in taken])[:6]
