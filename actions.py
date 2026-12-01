"""Everything Pip can change in Anki: previewed, then done as ONE undo step.

Each action runs inside a single collection operation that opens a named undo
entry ("Pip: …") and merges every change it makes into it. So a composite
action (make a deck, then move cards into it) is one step, and Edit → Undo,
Ctrl+Z, or the Undo button in Pip's chat reverses the whole thing.

Previews count only the cards a change really touches (unsuspending already
unlocked cards is nothing to confirm), and say so plainly when there's
nothing to do. That sentence goes back to Pip, so it can tell you.
"""

from __future__ import annotations

import datetime
import itertools
import re

from aqt import mw
from aqt.operations import CollectionOp

from .intent import day_label
from .util import strip

FLAGS = ["no flag", "red", "orange", "green", "blue", "pink", "turquoise", "purple"]
BIG = 1500  # previews of changes this large get a warning line

# Tool specs (Gemini-style; brain.py converts them). One short line each: small models read every word.
Q = {"type": "string", "description": "Anki search"}
_S = {"type": "string"}


def _tool(name, desc, props=None, required=()):
    t = {"name": name, "description": desc}
    if props:   # (a tool with no inputs gets no schema: some services reject an empty object)
        t["parameters"] = {"type": "object", "properties": props}
        if required:
            t["parameters"]["required"] = list(required)
    return t


TOOLS = [
    _tool("move_cards", "Move cards to a deck (created if missing).",
          {"query": Q, "deck": {"type": "string", "description": "full name; A::B = B inside A"}}, ["query", "deck"]),
    _tool("unsuspend_cards", "Unsuspend (unlock) cards.", {"query": Q}, ["query"]),
    _tool("suspend_cards", "Suspend cards (take them out of study).", {"query": Q}, ["query"]),
    _tool("bury_cards", "Hide cards until tomorrow (skip for today, snooze).", {"query": Q}, ["query"]),
    _tool("unbury_cards", "Bring buried cards back today.", {"query": Q}, ["query"]),
    _tool("flag_cards", "Flag cards: 0 none, 1 red, 2 orange, 3 green, 4 blue, 5 pink, 6 turquoise, 7 purple.",
          {"query": Q, "flag": {"type": "integer"}}, ["query", "flag"]),
    _tool("set_due", "Make some cards due on a day (push back, show again later).",
          {"query": Q, "days": {"type": "string", "description": "from today: 0, 1 tomorrow, 7, 1-3 spread"}},
          ["query", "days"]),
    _tool("reset_cards", "Forget cards (make them new).", {"query": Q}, ["query"]),
    _tool("add_tags", "Add tags to the matching notes.", {"query": Q, "tags": {"type": "string", "description": "space-separated"}},
          ["query", "tags"]),
    _tool("remove_tags", "Remove tags (and child tags) from the matching notes.", {"query": Q, "tags": _S}, ["query", "tags"]),
    _tool("rename_tag", "Rename a tag everywhere.", {"old": _S, "new": _S}, ["old", "new"]),
    _tool("create_deck", "Create a deck (A::B = B inside A).", {"name": _S}, ["name"]),
    _tool("rename_deck", "Rename a deck. A bare new name keeps it where it is; a full A::B name moves it inside A.",
          {"deck": _S, "new_name": _S}, ["deck", "new_name"]),
    _tool("delete_deck", "Delete a deck and its cards, unless move_cards_to names a deck for them.",
          {"deck": _S, "move_cards_to": _S}, ["deck"]),
    _tool("create_filtered_deck", "Make a filtered (custom study) deck from a search, and open it.",
          {"name": _S, "query": Q, "limit": {"type": "integer", "description": "default 100"},
           "order": {"type": "string", "enum": ["random", "due", "added", "lapses"]}}, ["name", "query"]),
    _tool("rebuild_filtered_deck", "Refill a filtered deck, or empty it.", {"deck": _S, "empty": {"type": "boolean"}}, ["deck"]),
    _tool("add_cards", "Add front/back cards to a deck (max 50).",
          {"deck": _S, "cards": {"type": "array", "items": {"type": "object", "properties": {"front": _S, "back": _S}, "required": ["front", "back"]}},
           "tags": _S}, ["deck", "cards"]),
    _tool("edit_note", "Set one field of a note (e.g. fix a typo).", {"nid": {"type": "integer"}, "field": _S, "text": _S},
          ["nid", "field", "text"]),
    _tool("set_daily_limit", "Set one deck's own new cards or reviews a day (its preset stays).",
          {"deck": _S, "new_per_day": {"type": "integer"}, "reviews_per_day": {"type": "integer"}, "today_only": {"type": "boolean"}}, ["deck"]),
    _tool("undo_pip_changes", "Undo your recent changes.", {"count": {"type": "integer", "description": "0 = all"}}),
]
NAMES = {t["name"] for t in TOOLS}


# ------------------------------------------------------------------ helpers
def _cards(q):
    return list(mw.col.find_cards(q))


def _notes(q):
    return list(mw.col.find_notes(q))


def _deck(name: str):
    """The deck: exactly, or the one deck whose name ends with it (several: Ambiguous, so Pip asks);
    only then the best fuzzy match (via the assistant's matcher)."""
    did, _full = _target(name)
    if did:
        return did
    from .assistant import _deck_by_name

    return _deck_by_name(name)


def _renamed(old: str, new: str) -> str:
    """"Step1::Renal" renamed "Kidney" stays inside Step1 (a full A::B name moves it)."""
    return old.rsplit("::", 1)[0] + "::" + new if "::" not in new and "::" in old else new


def clean_deck_name(name) -> str:
    """'"deck:Step 1 :: Cardio"' → 'Step 1::Cardio' (models quote names, add deck:, pad the ::)."""
    n = str(name or "").strip().strip("\"'“”").strip()
    n = re.sub(r"^deck:\s*", "", n, flags=re.I).strip("\"'“”")
    n = re.sub(r"\s*[›»]\s*", "::", n)   # "Step1 › Cardio", as Pip's own summaries write it
    return "::".join(p.strip() for p in n.split("::") if p.strip())


class Ambiguous(Exception):
    pass


def _target(name) -> tuple[int | None, str]:
    """A deck to put cards in: (its id, full name) if it exists (exactly, or as the one deck whose
    name ends with it: "Cardio" → "Step1::Cardio"), else (None, the name to create)."""
    col = mw.col
    name = clean_deck_name(name)
    did = col.decks.id_for_name(name) if name else None
    if did:
        return did, col.decks.name(did)
    tail = "::" + name.lower()
    hits = [d for d in col.decks.all_names_and_ids() if name and ("::" + d.name.lower()).endswith(tail)]
    if len(hits) == 1:
        return int(hits[0].id), hits[0].name
    if hits:
        raise Ambiguous(f"Several decks are called {name}: {', '.join(d.name for d in hits[:6])}. Use the full name")
    if "::" in name:   # "Cardio::Week 2" with Step1::Cardio there: Step1::Cardio::Week 2, not a second Cardio
        head, _, rest = name.rpartition("::")
        pdid, pfull = _target(head)
        if pdid:
            return None, pfull + "::" + rest
    return None, name


def _tags(s) -> list[str]:
    """'cardio, high_yield #FA' → ['cardio', 'high_yield', '#FA']"""
    return [t.strip("\"'") for t in re.split(r"[\s,;]+", str(s or "")) if t.strip("\"'")]


def _tq(tag: str) -> str:
    return f'"tag:{tag}"'


def _days(v) -> str | None:
    """What Anki's set-due-date takes: '0', '1', '3-7', '1!', from '1', 1, 'tomorrow', '3 to 7 days'."""
    s = str(v).strip().lower()
    s = {"today": "0", "now": "0", "tomorrow": "1", "next week": "7", "a week": "7", "in a week": "7"}.get(s, s)
    s = re.sub(r"^in\s+", "", s)
    s = re.sub(r"\s*(days?|d)$", "", s)
    s = re.sub(r"\s*(to|\u2013|\u2014|-)\s*", "-", s).replace(" ", "")
    return s if re.fullmatch(r"\d{1,4}(-\d{1,4})?!?", s) else None


def _when(d: str) -> str:
    """When set-due-date makes cards due, in words: "today", "tomorrow", a day in the next two weeks by name ("on Friday 4
    Dec", as a request for Friday said it), else "in 20 days" or "in 3 to 7 days"."""
    core = d.rstrip("!")
    if core == "0":
        return "today"
    if core == "1":
        return "tomorrow"
    if core.isdigit() and 2 <= int(core) <= 13:
        try:   # (Anki's today, which starts at its next-day hour, as Pip's own day names are)
            today = datetime.date.fromtimestamp(mw.col.sched.day_cutoff - 86400)
        except Exception:  # noqa: BLE001
            today = datetime.date.today()
        return "on " + day_label(today, int(core))
    return f"in {core.replace('-', ' to ')} days"


def _pl(n, word):
    return f"{n:,} {word}{'' if n == 1 else 's'}"


# Which cards a change really touches (so the count is true, and nothing is changed by accident:
# burying a suspended card would quietly bring it back tomorrow).
_SCOPE = {
    "unsuspend_cards": ("is:suspended", "none of them are suspended"),
    "unbury_cards": ("is:buried", "none of them are buried"),
    "suspend_cards": ("-is:suspended", "they're all suspended already"),
    "bury_cards": ("-is:suspended -is:buried", "they're all suspended or buried already"),
    "reset_cards": ("-is:new", "they're all new already"),
}


def _and(q: str, extra: str) -> str:
    """A search narrowed by more terms (an empty search means every card)."""
    return f"({q}) {extra}" if str(q or "").strip() else extra


def _scoped(name: str, q: str) -> str:
    extra = _SCOPE.get(name, ("", ""))[0]
    return _and(q, extra) if extra else q


def _eligible(q: str) -> str:
    """Cards a filtered deck can take: not suspended, buried or already in another filtered deck."""
    return _and(q, "-is:suspended -is:buried -deck:filtered")


def _basic_notetype(col):
    nt = col.models.by_name("Basic")
    if not nt:   # (named differently in other languages): any plain two-field type
        nt = next((m for m in col.models.all() if m.get("type") == 0 and len(m.get("flds", [])) >= 2), None)
    return nt or col.models.current()


def _field_html(text) -> str:
    return str(text).replace("\r\n", "\n").replace("\n", "<br>")


def _edits(a: dict) -> dict:
    """edit_note's change as {field: text} (also takes the older {fields: {...}} form)."""
    if isinstance(a.get("fields"), dict):
        return {str(k): str(v) for k, v in a["fields"].items()}
    return {str(a.get("field") or ""): str(a.get("text") or "")}


# ------------------------------------------------------------------ previews
def preview(name: str, a: dict, shown: str | None = None) -> tuple[bool, dict | str]:
    """(ok, {title, detail, button, summary}) or (False, why-not for Pip).
    `shown` is the search as the user should read it (before "the selected cards" was expanded)."""
    col = mw.col
    qs = shown or a.get("query", "")
    try:
        if name in ("add_tags", "remove_tags"):
            tags = _tags(a.get("tags"))
            if not tags:
                return False, "No tags given"
            add = name == "add_tags"
            has = " ".join(_tq(t) for t in tags)
            if add:   # notes still missing at least one of the tags
                n = len(_notes(_and(a["query"], f"-({has})")))
                if not n:
                    return False, (f"Those notes already have {' '.join(tags)}" if _notes(a["query"]) else f"No cards match {qs}")
            else:
                n = len(_notes(_and(a["query"], f"({' OR '.join(_tq(t) for t in tags)})")))
                if not n:
                    return False, f"None of the notes matching {qs} have {' or '.join(tags)}"
            what = " ".join(tags)
            return _p(f"{'Add' if add else 'Remove'} tag{'s' if len(tags) > 1 else ''} {what}",
                      f"{'to' if add else 'from'} {_pl(n, 'note')} · {qs}",
                      "Add tags" if add else "Remove tags", f"{'Tagged' if add else 'Untagged'} {_pl(n, 'note')}", n)
        if name == "rename_tag":
            old = re.sub(r"^tag:", "", str(a.get("old") or "").strip().strip("\"'"))
            new = re.sub(r"^tag:", "", str(a.get("new") or "").strip().strip("\"'"))
            if not old or not new or " " in new:
                return False, "A tag name can't be empty or have spaces"
            n = len(_notes(_tq(old)))
            if not n:
                return False, f"No notes have the tag {old}"
            return _p(f"Rename tag {old} → {new}", f"{_pl(n, 'note')} (child tags move too)", "Rename", f"Renamed tag on {_pl(n, 'note')}", n)
        if name in ("suspend_cards", "unsuspend_cards", "bury_cards", "unbury_cards", "reset_cards"):
            n = len(_cards(_scoped(name, a["query"])))
            if not n:
                total = len(_cards(a["query"]))
                return False, (f"Nothing to do for the {_pl(total, 'card')} matching {qs}: {_SCOPE[name][1]}." if total
                               else f"No cards match {qs}")
            verb = {"suspend_cards": "Suspend", "unsuspend_cards": "Unsuspend", "bury_cards": "Bury", "unbury_cards": "Unbury",
                    "reset_cards": "Reset to new"}[name]
            done = {"suspend_cards": "Suspended", "unsuspend_cards": "Unsuspended", "bury_cards": "Buried", "unbury_cards": "Unburied",
                    "reset_cards": "Reset"}[name]
            extra = " · their review history stays, but they start over as new" if name == "reset_cards" else ""
            return _p(f"{verb} {_pl(n, 'card')}", qs + extra, verb, f"{done} {_pl(n, 'card')}", n)
        if name == "flag_cards":
            n = len(_cards(a["query"]))
            f = max(0, min(7, int(a.get("flag") or 0)))
            if not n:
                return False, f"No cards match {qs}"
            t = f"Remove flags from {_pl(n, 'card')}" if f == 0 else f"Flag {_pl(n, 'card')} {FLAGS[f]}"
            return _p(t, qs, "Flag" if f else "Remove flags", ("Unflagged " if f == 0 else f"Flagged {FLAGS[f]}: ") + _pl(n, "card"), n)
        if name == "set_due":
            d = _days(a.get("days", ""))
            if d is None:
                return False, f"days must be a number like 0 (today), 1 (tomorrow) or 3-7, not “{a.get('days')}”"
            n = len(_cards(a["query"]))
            # a search that leaves out new cards ("-is:new …", as Pip writes it for a topic): say how many stayed new
            kept_new = len(_cards(re.sub(r"(?<![-\w])-is:new\b", "is:new", a["query"], count=1))) \
                if re.search(r"(?<![-\w])-is:new\b", a["query"]) else 0
            if not n:
                if kept_new:
                    return False, (f"The {_pl(kept_new, 'card')} matching {qs} {'is' if kept_new == 1 else 'are'} new (never studied): making "
                                   f"{'it' if kept_new == 1 else 'them'} due would skip the learning steps, so I left "
                                   f"{'it' if kept_new == 1 else 'them'} as {'it is' if kept_new == 1 else 'they are'}")
                return False, f"No cards match {qs}"
            left = f" · {_pl(kept_new, 'new card')} left out (they stay new)" if kept_new else ""
            return _p(f"Make {_pl(n, 'card')} due {_when(d)}", qs + left, "Reschedule", f"Made {_pl(n, 'card')} due {_when(d)}", n)
        if name == "move_cards":
            cids = _cards(a["query"])
            if not cids:
                return False, f"No cards match {qs}"
            did, full = _target(a.get("deck"))
            if not full:
                return False, "No deck given"
            if did and col.decks.is_filtered(did):
                return False, f"{full} is a filtered deck: cards can't be moved into it by hand (rebuild it, or make a new filtered deck)"
            pretty = full.replace("::", " › ")
            if did:
                there = col.db.scalar("select count() from cards where did = ? and odid = 0 and id in (%s)"
                                      % ",".join(str(int(c)) for c in cids), did)
                if there == len(cids):
                    return False, f"{'That card is' if len(cids) == 1 else f'All {len(cids):,} of those cards are'} already in {full}"
            return _p(f"Move {_pl(len(cids), 'card')} to {pretty}", ("new deck · " if not did else "") + qs + _susp_note(cids), "Move",
                      f"Moved {_pl(len(cids), 'card')} to {pretty}", len(cids))
        if name == "create_deck":
            nm = clean_deck_name(a.get("name"))
            if not nm:
                return False, "No deck name given"
            if col.decks.id_for_name(nm):
                return False, f"A deck called {nm} already exists"
            pretty = nm.replace("::", " › ")
            return _p(f"Create deck {pretty}", "inside " + nm.rsplit("::", 1)[0].replace("::", " › ") if "::" in nm else "at the top level",
                      "Create", f"Created {pretty}", 0)
        if name == "rename_deck":
            did = _deck(a["deck"])
            if not did:
                return False, f"There's no deck called {a['deck']}"
            old = col.decks.name(did)
            new = _renamed(old, clean_deck_name(a.get("new_name")))
            if not new:
                return False, "No new name given"
            if col.decks.id_for_name(new):
                return False, f"A deck called {new} already exists"
            return _p(f"Rename {old.replace('::', ' › ')}", f"→ {new.replace('::', ' › ')} (subdecks come along)", "Rename",
                      f"Renamed deck to {new.replace('::', ' › ')}", 0)
        if name == "delete_deck":
            did = _deck(a["deck"])
            if not did:
                return False, f"There's no deck called {a['deck']}"
            dname = col.decks.name(did)
            n = len(col.decks.cids(did, children=True))
            keep = clean_deck_name(a.get("move_cards_to"))
            if keep:
                kid = col.decks.id_for_name(keep)
                if not kid:
                    return False, f"There's no deck called {keep} to keep the cards in"
                kname = col.decks.name(kid)
                if col.decks.is_filtered(kid) or kname.lower() == dname.lower() or kname.lower().startswith(dname.lower() + "::"):
                    return False, f"The cards can't be kept in {kname}: pick a normal deck outside {dname}"
            what = (f"its {_pl(n, 'card')} move to {keep.replace('::', ' › ')}" if keep else
                    (f"⚠︎ its {_pl(n, 'card')} are deleted too" if n else "it's empty"))
            return _p(f"Delete deck {dname.replace('::', ' › ')}", what + " · subdecks included", "Delete", f"Deleted deck {dname.split('::')[-1]}", n)
        if name == "create_filtered_deck":
            nm = clean_deck_name(a.get("name")) or "Pip's deck"
            if col.decks.id_for_name(nm):
                return False, f"A deck called {nm} already exists: pick another name, or refill it with rebuild_filtered_deck"
            total = len(_cards(a["query"]))
            if not total:
                return False, f"No cards match {qs}"
            n = len(_cards(_eligible(a["query"])))
            if not n:
                return False, (f"The {_pl(total, 'card')} matching {qs} {'is' if total == 1 else 'are'} suspended, buried or in another "
                               "filtered deck, and a filtered deck can't take those. Unsuspend them first if that's what they want.")
            lim = max(1, min(9999, int(a.get("limit") or 100)))
            left = f" ({total - n:,} suspended or buried left out)" if total > n else ""
            return _p(f"Make filtered deck “{nm}”", f"{min(n, lim):,} of {n:,} cards{left} · {qs}", "Create deck", f"Made “{nm}”", 0)
        if name == "rebuild_filtered_deck":
            did = _deck(a["deck"])
            if not did or not col.decks.is_filtered(did):
                return False, f"{a['deck']} isn't a filtered deck"
            verb = "Empty" if a.get("empty") else "Rebuild"
            return _p(f"{verb} {col.decks.name(did).replace('::', ' › ')}", "cards go back to their home decks" if a.get("empty") else "refill it from its search",
                      verb, f"{'Emptied' if a.get('empty') else 'Rebuilt'} {col.decks.name(did).split('::')[-1]}", 0)
        if name == "add_cards":
            did, full = _target(a.get("deck"))
            if not full:
                return False, "No deck given"
            if did and col.decks.is_filtered(did):
                return False, f"{full} is a filtered deck: new cards need a normal deck"
            cards = [c for c in (a.get("cards") or []) if isinstance(c, dict) and str(c.get("front") or "").strip()][:50]
            if not cards:
                return False, "No cards given"
            sample = " · ".join(f"{strip(str(c['front']), 40)} → {strip(str(c.get('back', '')), 30)}" for c in cards[:2])
            return _p(f"Add {_pl(len(cards), 'card')} to {full.split('::')[-1]}",
                      ("new deck · " if not did else "") + sample + (f" · +{len(cards) - 2} more" if len(cards) > 2 else "")
                      + (f" · tags: {' '.join(_tags(a['tags']))}" if a.get("tags") else ""),
                      "Add cards", f"Added {_pl(len(cards), 'card')}", 0)
        if name == "edit_note":
            note = col.get_note(int(a["nid"]))
            edits = _edits(a)
            keys = {k.lower(): k for k in note.keys()}
            bad = [f for f in edits if f.lower() not in keys]
            if bad:
                return False, f"That note has no field {', '.join(bad) or '(none given)'} (its fields: {', '.join(note.keys())})"
            f, v = next(iter(edits.items()))
            return _p(f"Edit {', '.join(keys[k.lower()] for k in edits)}", f"{strip(note[keys[f.lower()]], 60)} → {strip(v, 60)}", "Save", "Edited a note", 0)
        if name == "set_daily_limit":
            did = _deck(a.get("deck"))
            if not did:
                return False, f"There's no deck called {a.get('deck')}"
            dname = col.decks.name(did)
            if col.decks.is_filtered(did):
                return False, f"{dname} is a filtered deck: it has no daily limits of its own"
            d, conf = col.decks.get(did), col.decks.config_dict_for_deck_id(did)
            today = bool(a.get("today_only"))
            parts = []
            for key, label, kind in (("new_per_day", "New cards", "new"), ("reviews_per_day", "Reviews", "review")):
                if a.get(key) is None or a.get(key) == "":
                    continue
                n = _limit_arg(a[key])
                if n is None:
                    return False, f"{key} must be a number from 0 to 9999"
                parts.append(f"{label} a day {_limit_now(col, d, conf, kind)} \u2192 {n}")
            if not parts:
                return False, "Say how many: new_per_day or reviews_per_day"
            leaf = dname.split("::")[-1]
            return _p(f"{leaf}: " + ", ".join(parts),
                      ("just for today" if today else "every day") + f" · this deck only; its options preset \u201c{conf.get('name', '')}\u201d stays as it is",
                      "Set limit", f"Set {leaf}'s daily limit" + (" for today" if today else ""), 0)
        if name == "undo_pip_changes":
            steps = pip_steps_on_top()
            if not steps:
                top = mw.col.undo_status().undo
                return False, ("Nothing of mine is at the top of the undo history"
                               + (f": the last change was “{top}”, made outside of me. Undo that first." if top else "."))
            n = (last_request_size() if a.get("last_request") else int(a.get("count") or 0)) or len(steps)
            n = min(n, len(steps))
            return _p(f"Undo {_pl(n, 'change')} of mine", " · ".join(s.split(": ", 1)[-1] for s in steps[:n][:3]) + (" …" if n > 3 else ""),
                      "Undo", f"Undid {_pl(n, 'change')}", 0)
    except Ambiguous as e:
        return False, str(e)
    except Exception as e:  # noqa: BLE001  (e.g. a malformed search)
        return False, f"That didn't work: {e}"
    return False, "Unknown action"


def _limit_arg(v) -> int | None:
    try:
        n = int(str(v).strip())
    except (TypeError, ValueError):
        return None
    return n if 0 <= n <= 9999 else None


def _limit_now(col, d: dict, conf: dict, kind: str) -> int:
    """A deck's new-card or review limit as it stands today: today's own limit, else the deck's own, else its preset's."""
    today = d.get(f"{kind}LimitToday") or {}
    if isinstance(today, dict) and today.get("today") == col.sched.today and today.get("limit") is not None:
        return int(today["limit"])
    if d.get(f"{kind}Limit") is not None:
        return int(d[f"{kind}Limit"])
    return int(conf["new" if kind == "new" else "rev"]["perDay"])


def _p(title, detail, button, summary, n):
    if n > BIG:
        detail = f"Large change ({n:,}) · " + detail
    return True, {"title": title, "detail": detail, "button": button, "summary": summary}


# ------------------------------------------------------------------ doing it (one undo step)
_history: list[str] = []   # labels of the assistant's changes this session (newest last)
_requests: list[str] = []  # the request each of them was part of (same order): "flag them blue and suspend them" is one
_own = itertools.count(1)


def _label(summary: str) -> str:
    """The undo entry Anki shows ("Undo Atlas: add tags…"), named after your assistant."""
    from .theme import assistant_info

    return f"{assistant_info()['name']}: {summary}"


def pip_steps_on_top() -> list[str]:
    """Labels of Pip changes that are next in the undo history (newest first).

    Anki only exposes the very next undo step by name, so this is that step
    if it's ours; `undo_pip_changes` then keeps going one step at a time."""
    top = mw.col.undo_status().undo or ""
    if top not in _history:
        return []
    i = len(_history) - 1 - _history[::-1].index(top)
    return list(reversed(_history[: i + 1]))


def last_request_size() -> int:
    """How many of the Pip changes next in the undo history came from the same request ("undo that" after
    "unsuspend my leeches and flag them blue" puts both back). 0 when the next step isn't Pip's."""
    top = mw.col.undo_status().undo or ""
    if top not in _history:
        return 0
    i = len(_history) - 1 - _history[::-1].index(top)
    n = 1
    while i - n >= 0 and _requests[i - n] == _requests[i]:
        n += 1
    return n


def _forget(label: str) -> None:
    """A change was undone: drop it (its newest entry) from the history."""
    if label in _history:
        i = len(_history) - 1 - _history[::-1].index(label)
        del _history[i], _requests[i]


# ------------------------------------------------------------------ suspended cards along the way
def _susp_ids(cids) -> list[int]:
    if not cids:
        return []
    return mw.col.db.list("select id from cards where queue = -1 and id in (%s)" % ",".join(str(int(c)) for c in cids))


def _susp_note(cids) -> str:
    n = len(_susp_ids(cids))
    return f" · {_pl(n, 'card')} {'is' if n == 1 else 'are'} suspended" if n else ""


def _susp_report(col, cids, query: str, after: dict) -> None:
    """Moved, tagged, flagged or rescheduled cards that are suspended: Pip offers to unsuspend them
    (they won't come up in study until they are)."""
    sus = _susp_ids(cids)
    if not sus:
        return
    q = "cid:" + ",".join(str(int(c)) for c in sus) if len(sus) <= 1500 else f"({query}) is:suspended"
    after["report"] = {
        "suspended": len(sus), "suspended_query": q,
        "ask": f"{_pl(len(sus), 'of these card')} {'is' if len(sus) == 1 else 'are'} suspended, so "
               f"{'it' if len(sus) == 1 else 'they'} won't come up in study. Ask in one short sentence whether to unsuspend "
               f"{'it' if len(sus) == 1 else 'them'}; if yes, call unsuspend_cards with query = suspended_query.",
    }
    after["follow"] = {"label": "Unsuspend them too" if len(sus) > 1 else "Unsuspend it too",
                       "ask": f"Yes, unsuspend the {_pl(len(sus), 'suspended card')} too."}


def apply(name: str, a: dict, summary: str, done) -> None:
    if name == "undo_pip_changes":
        return _undo_steps((last_request_size() or 1) if a.get("last_request") else int(a.get("count") or 0), done)
    label = _label(summary)
    after = {}

    def op(col):
        entry = col.add_custom_undo_entry(label)
        _do(col, name, a, after)
        return col.merge_undo_entries(entry)

    def ok(_changes):
        _history.append(label)
        _requests.append(str(a.get("request") or f"one{next(_own)}"))   # (Pip's local path marks a request's parts alike)
        del _history[:-50], _requests[:-50]
        done({"result": "done", "summary": summary, "undo_label": label, **after.get("report", {}),
              **({"follow": after["follow"]} if after.get("follow") else {})})
        if after.get("open"):
            from .assistant import open_deck
            open_deck(after["open"])

    CollectionOp(parent=mw, op=op).success(ok).failure(lambda e: done({"error": str(e)})).run_in_background()


def _do(col, name: str, a: dict, after: dict) -> None:
    if name == "add_tags":
        col.tags.bulk_add(col.find_notes(a["query"]), " ".join(_tags(a["tags"])))
        _susp_report(col, col.find_cards(a["query"]), a["query"], after)
    elif name == "remove_tags":
        col.tags.bulk_remove(col.find_notes(a["query"]), " ".join(_tags(a["tags"])))
    elif name == "rename_tag":
        col.tags.rename(re.sub(r"^tag:", "", str(a["old"]).strip().strip("\"'")), re.sub(r"^tag:", "", str(a["new"]).strip().strip("\"'")))
    elif name == "suspend_cards":
        col.sched.suspend_cards(col.find_cards(_scoped(name, a["query"])))
    elif name == "unsuspend_cards":
        col.sched.unsuspend_cards(col.find_cards(_scoped(name, a["query"])))
    elif name == "bury_cards":
        col.sched.bury_cards(col.find_cards(_scoped(name, a["query"])))
    elif name == "unbury_cards":
        col.sched.unbury_cards(col.find_cards(_scoped(name, a["query"])))
    elif name == "set_daily_limit":
        # the deck's own limit ("This deck" / "Today only" in its options), not its preset, which other decks share
        did = _deck(a["deck"])
        d = col.decks.get(did)
        for key, kind in (("new_per_day", "new"), ("reviews_per_day", "review")):
            n = _limit_arg(a.get(key)) if a.get(key) not in (None, "") else None
            if n is None:
                continue
            if a.get("today_only"):
                d[f"{kind}LimitToday"] = {"limit": n, "today": col.sched.today}
            else:
                d[f"{kind}Limit"] = n
                d.pop(f"{kind}LimitToday", None)   # (an older today-only limit would hide the new one until tomorrow)
        col.decks.update_dict(d)
    elif name == "flag_cards":
        cids = col.find_cards(a["query"])
        col.set_user_flag_for_cards(max(0, min(7, int(a.get("flag") or 0))), cids)
        _susp_report(col, cids, a["query"], after)
    elif name == "set_due":
        cids = col.find_cards(a["query"])
        col.sched.set_due_date(cids, _days(a["days"]) or "0")
        _susp_report(col, cids, a["query"], after)
    elif name == "reset_cards":
        col.sched.schedule_cards_as_new(col.find_cards(_scoped(name, a["query"])))
    elif name == "move_cards":
        cids = col.find_cards(a["query"])
        did, full = _target(a["deck"])
        col.set_deck(cids, did or col.decks.add_normal_deck_with_name(full).id)
        _susp_report(col, cids, a["query"], after)
    elif name == "create_deck":
        col.decks.add_normal_deck_with_name(clean_deck_name(a["name"]))
    elif name == "rename_deck":
        did = _deck(a["deck"])
        col.decks.rename(did, _renamed(col.decks.name(did), clean_deck_name(a["new_name"])))
    elif name == "delete_deck":
        did = _deck(a["deck"])
        keep = clean_deck_name(a.get("move_cards_to"))
        if keep:
            col.set_deck(col.decks.cids(did, children=True), col.decks.id_for_name(keep))
        col.decks.remove([did])
    elif name == "create_filtered_deck":
        from anki.decks import DeckId

        d = col.sched.get_or_create_filtered_deck(deck_id=DeckId(0))
        d.name = clean_deck_name(a.get("name")) or "Pip's deck"
        # Anki's blank filtered deck comes with a second filter ("new cards in the current deck"): only ours
        del d.config.search_terms[1:]
        term = d.config.search_terms[0]
        term.search = a["query"]
        term.limit = max(1, min(9999, int(a.get("limit") or 100)))
        term.order = {"random": 1, "lapses": 4, "added": 5, "due": 6}.get(a.get("order") or "random", 1)
        out = col.sched.add_or_update_filtered_deck(d)
        after["open"] = out.id
        after["report"] = {"cards": len(col.decks.cids(out.id))}
    elif name == "rebuild_filtered_deck":
        did = _deck(a["deck"])
        if a.get("empty"):
            col.sched.empty_filtered_deck(did)
        else:
            col.sched.rebuild_filtered_deck(did)
    elif name == "add_cards":
        did, full = _target(a["deck"])
        did = did or col.decks.add_normal_deck_with_name(full).id
        nt = _basic_notetype(col)
        added = 0
        for c in [c for c in (a.get("cards") or []) if isinstance(c, dict) and str(c.get("front") or "").strip()][:50]:
            note = col.new_note(nt)
            note.fields[0] = _field_html(c["front"])
            if len(note.fields) > 1:
                note.fields[1] = _field_html(c.get("back", ""))
            if a.get("tags"):
                note.tags = _tags(a["tags"])
            col.add_note(note, did)
            added += 1
        after["report"] = {"added": added}
    elif name == "edit_note":
        note = col.get_note(int(a["nid"]))
        keys = {k.lower(): k for k in note.keys()}
        for f, v in _edits(a).items():
            note[keys[f.lower()]] = _field_html(v)
        col.update_note(note)
    else:
        raise ValueError(f"Unknown action {name}")


def _undo_steps(count: int, done) -> None:
    """Undo Pip's changes one Anki undo step at a time, stopping at anything that isn't Pip's."""
    steps = pip_steps_on_top()
    n = min(count or len(steps), len(steps))
    undone: list[str] = []

    def step():
        if len(undone) >= n or not pip_steps_on_top():
            for lab in undone:
                _forget(lab)
            return done({"result": "done", "summary": f"Undid {_pl(len(undone), 'change')}", "undone": undone})
        lab = mw.col.undo_status().undo
        CollectionOp(parent=mw, op=lambda col: col.undo()).success(lambda _o: (undone.append(lab), step())).failure(
            lambda e: done({"error": str(e), "undone": undone})).run_in_background()

    step()


def undo_label(label: str) -> tuple[bool, str]:
    """The Undo button on a change in the chat: undo it if it's next in line."""
    top = mw.col.undo_status().undo or ""
    if top == label:
        CollectionOp(parent=mw, op=lambda col: col.undo()).success(lambda _o: _forget(label)).run_in_background()
        return True, ""
    if label not in _history:
        return False, "That change was already undone."
    return False, (f"Something else happened after it (“{top}”). Undo that first with Edit → Undo, "
                   "or ask me to undo my changes.") if top else "Anki can't undo that far back anymore."
