"""Party mode's only contact with the collection: reading cards once when a game starts (read-only, in the
background), and, when the host asks, one filtered deck of the cards nobody got (one undo step).

Nothing here answers cards, writes review history, edits notes or cards, or changes tags or flags: a party
is a game and nobody's schedule changes. tests/test_party.py checks the party files for such calls.
"""

from __future__ import annotations

import datetime
import random
import re

from . import party_engine as E

_CLOZE_REF = re.compile(r"\{\{cloze:(?:[^}:]*:)*([^}]+)\}\}")
_FIELD_REF = re.compile(r"\{\{([^#^/!}][^}]*)\}\}")
_SPECIAL = frozenset(("FrontSide", "Tags", "Deck", "Subdeck", "Card", "Type", "CardFlag", "CardID"))


def _refs(fmt: str) -> list:
    """Field names a template shows, in order ({{text:Front}} and {{type:Back}} count as Front and Back)."""
    out = []
    for m in _FIELD_REF.finditer(fmt or ""):
        name = m.group(1).split(":")[-1].strip()
        if name and name not in _SPECIAL and name not in out:
            out.append(name)
    return out


def _shape(model: dict) -> dict:
    """{"cloze": field index} for a cloze note type, else {"tmpls": {ord: (front index, back index)}}."""
    names = [f.get("name", "") for f in model.get("flds") or []]
    index = {n: i for i, n in enumerate(names)}
    tmpls = model.get("tmpls") or []
    if model.get("type") == 1:
        for t in tmpls:
            m = _CLOZE_REF.search(t.get("qfmt") or "")
            if m and m.group(1).strip() in index:
                return {"cloze": index[m.group(1).strip()]}
        return {"cloze": -1}
    out = {}
    for t in tmpls:
        q = [index[n] for n in _refs(t.get("qfmt")) if n in index]
        a = [index[n] for n in _refs(t.get("afmt")) if n in index and index[n] not in q]
        if q and a:
            out[int(t.get("ord", 0))] = (q[0], a[0])
    return {"tmpls": out}


def deck_name(col, did: int) -> str:
    try:
        return col.decks.name(did) if did else ""
    except Exception:  # noqa: BLE001
        return ""


def search_for(col, name: str, include_new: bool) -> str:
    from anki.collection import SearchNode

    q = col.build_search_string(SearchNode(deck=name))
    return q + " -is:suspended -is:buried" + ("" if include_new else " -is:new")


def _candidates(col, chosen: list, recent: set) -> list:
    """Candidates for these card ids, in their order (one SQL read per 1,000)."""
    from anki.utils import ids2str

    shapes: dict = {}
    names: dict = {}
    out = []
    for k in range(0, len(chosen), 1000):
        chunk = chosen[k:k + 1000]
        rows = col.db.all("select c.id, c.nid, c.ord, c.type, n.mid, n.flds from cards c join notes n on n.id = c.nid "
                          f"where c.id in {ids2str(chunk)}")
        for cid, nid, ord_, ctype, mid, flds in rows:
            if mid not in shapes:
                model = col.models.get(mid) or {}
                shapes[mid] = _shape(model)
                names[mid] = str(model.get("name") or "")
            shape = shapes[mid]
            fields = str(flds or "").split("\x1f")
            if "cloze" in shape:
                idx = shape["cloze"]
                if idx < 0:
                    idx = next((i for i, f in enumerate(fields) if "{{c" in f), -1)
                if idx < 0:
                    continue
                out.append(E.Candidate(int(cid), int(nid), int(ord_), "cloze", names[mid], fields, idx,
                                       int(cid) in recent, int(ctype) == 0))
            else:
                pair = shape["tmpls"].get(int(ord_))
                if pair is None or max(pair) >= len(fields):
                    continue
                out.append(E.Candidate(int(cid), int(nid), int(ord_), "basic", names[mid],
                                       [fields[pair[0]], fields[pair[1]]], 0, int(cid) in recent, int(ctype) == 0))
    order = {c: i for i, c in enumerate(chosen)}
    out.sort(key=lambda c: order.get(c.cid, 0))
    return out


def read_candidates(col, did: int, include_new: bool = False, limit: int = E.MAX_SCAN, rng=None) -> tuple:
    """(candidates, deck name). Background thread (QueryOp). Cards rated in the last 14 days come first;
    at most `limit` cards are read (one SQL read per 1,000)."""
    rng = rng or random.Random()
    name = deck_name(col, did)
    if not name:
        return [], ""
    search = search_for(col, name, include_new)
    cids = list(col.find_cards(search))
    recent = set(col.find_cards(search + " rated:14")) if cids else set()
    first = [c for c in cids if c in recent]
    rest = [c for c in cids if c not in recent]
    rng.shuffle(first)
    rng.shuffle(rest)
    return _candidates(col, (first + rest)[:limit], recent), name


OUTSIDE = 1200


def read_outside(col, did: int, limit: int = OUTSIDE, rng=None) -> list:
    """Cards from other decks, for distractors only (Pick one's wrong choices, True or false's wrong claims),
    so a small deck still gets multiple choice. Its own top-level folder's decks first, then the rest."""
    from anki.collection import SearchNode

    rng = rng or random.Random()
    name = deck_name(col, did)
    if not name:
        return []
    try:
        mine = col.build_search_string(SearchNode(deck=name))
        top = name.split("::")[0]
        near: list = []
        if top != name:
            near = list(col.find_cards(f"{col.build_search_string(SearchNode(deck=top))} -({mine}) -is:suspended"))
        near_set = set(near)
        far = [c for c in col.find_cards(f"-({mine}) -is:suspended") if c not in near_set]
    except Exception:  # noqa: BLE001
        return []
    rng.shuffle(near)
    rng.shuffle(far)
    return _candidates(col, (near + far)[:limit], set())


def prepare(col, did: int, include_new: bool, rounds: int, seed=None, avoid=frozenset(), mode: str = "quiz",
            game: str = "mix") -> dict:
    """Everything a game needs, read once (background thread): {questions, report, deck, known,
    media_dir}. Nothing from the collection is read again until the next Start or Play again. Arcade battle
    and Snake arena read no cards."""
    from . import celebrate

    rng = random.Random(seed)
    if mode in ("arcade", "arena"):
        qs, report = E.race_rounds(mode, [], rounds, rng, game=game)
        return {"questions": qs, "report": report, "deck": deck_name(col, did), "known": frozenset(), "media_dir": ""}
    cands, name = read_candidates(col, did, include_new, rng=rng)
    dictionary = celebrate._dictionary()
    docfreq = E.doc_freq(cands)
    if mode == "quiz":
        outside = read_outside(col, did, rng=rng) if cands else []
        questions, report = E.pick(cands, rounds, seed=rng.random(), avoid=avoid, dictionary=dictionary,
                                   docfreq=docfreq, outside=outside)
    else:
        questions, report = E.race_rounds(mode, cands, rounds, rng, avoid=avoid)
    try:
        media_dir = col.media.dir()
    except Exception:  # noqa: BLE001
        media_dir = ""
    return {"questions": questions, "report": report, "deck": name, "known": E.vocabulary(dictionary, docfreq),
            "media_dir": media_dir}


# ====================================================================== the filtered deck of missed cards
def missed_deck_name(col, today: datetime.date | None = None) -> str:
    """"Party missed cards, 23 Nov", with ", 2", ", 3"... when that name is taken."""
    d = today or datetime.date.today()
    base = f"Party missed cards, {d.day} {d.strftime('%b')}"
    name, n = base, 1
    while col.decks.id_for_name(name):
        n += 1
        name = f"{base}, {n}"
    return name


def missed_deck(col, cids: list, name: str):
    """A filtered deck for these cards (random order, rescheduling on: from here on it's ordinary study,
    by the host's choice). Returns Anki's FilteredDeckForUpdate for add_or_update_filtered_deck."""
    from anki.decks import DeckId

    ids = [int(c) for c in cids]
    fd = col.sched.get_or_create_filtered_deck(DeckId(0))
    fd.name = name
    cfg = fd.config
    del cfg.search_terms[1:]
    if not len(cfg.search_terms):
        cfg.search_terms.add()
    term = cfg.search_terms[0]
    term.search = "cid:" + ",".join(str(c) for c in ids)
    term.limit = len(ids)
    term.order = 1   # random
    cfg.reschedule = True
    return fd


def save_missed(parent, cids: list, on_done) -> bool:
    """Main thread: make the deck as one undo step (Anki's own "Build Filtered Deck"), then
    on_done({"name", "did", "k" (cards that got in), "n" (cards asked for)}) or on_done({"error": text}).
    Cards already in another filtered deck, suspended or buried can't be added."""
    from aqt import mw
    from aqt.operations.scheduling import add_or_update_filtered_deck

    if not cids or mw.col is None:
        return False
    name = missed_deck_name(mw.col)
    fd = missed_deck(mw.col, cids, name)

    def ok(changes) -> None:
        did = int(getattr(changes, "id", 0) or 0)
        try:
            k = len(mw.col.find_cards(f"did:{did}")) if did else 0
        except Exception:  # noqa: BLE001
            k = 0
        on_done({"name": name, "did": did, "k": k, "n": len(cids)})

    def fail(err) -> None:
        on_done({"error": "None of those cards could go in a filtered deck right now (they're in another "
                          "filtered deck, suspended or buried).", "name": name, "k": 0, "n": len(cids)})

    add_or_update_filtered_deck(parent=parent, deck=fd).success(ok).failure(fail).run_in_background()
    return True
