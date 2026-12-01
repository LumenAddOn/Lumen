"""What Pip knows about your collection, and how it finds its way around.

Tags are the map. AnKing (and most shared decks) keep everything in one big
deck and organise it with hierarchical tags, so Pip navigates by tag: it
browses the tree, searches tag names, and always uses exact tag paths,
never guessed ones. This module holds those read-only tools, the question-ID
lookup (qid_search, also behind the `uworld:957` shorthand), and the live
collection map and AnKing hint that go into Pip's instructions.
"""

from __future__ import annotations

import re
import time
from collections import Counter, defaultdict

from aqt import mw

from .util import strip

# ------------------------------------------------------------------ tag index
_cache: dict = {"key": None, "at": 0.0}


def _index() -> dict:
    """Every note's tags, plus counts per tag path (prefix-aware). Cached for a
    few minutes and rebuilt when notes are added/removed or tags change."""
    col = mw.col
    from .util import notes_fingerprint

    key = notes_fingerprint()   # rebuilt only when notes/tags really change
    if _cache["key"] == key and _cache.get("count") is not None:
        return _cache
    notes = col.db.all("select id, tags from notes")
    count: Counter = Counter()           # lowercased path (and every parent) -> notes
    proper: dict[str, str] = {}          # lowercased -> as written
    for _nid, tags in notes:
        seen = set()
        for t in tags.split():
            parts = t.split("::")
            for i in range(1, len(parts) + 1):
                p = "::".join(parts[:i])
                lp = p.lower()
                if lp not in seen:
                    seen.add(lp)
                    count[lp] += 1
                    proper.setdefault(lp, p)
    _cache.update(key=key, at=time.time(), count=count, proper=proper, notes=len(notes))
    return _cache


def _tq(tag: str) -> str:
    """Anki search for a tag and everything under it."""
    return f'"tag:{tag}"'


def _short(tag: str) -> str:
    return re.sub(r"^#?AK_Step\d_v\d+::", "", tag)


def roots() -> list[tuple[str, int]]:
    ix = _index()
    r = [(ix["proper"][k], n) for k, n in ix["count"].items() if "::" not in k]
    return sorted(r, key=lambda x: -x[1])


def children(tag: str) -> list[tuple[str, int]]:
    ix = _index()
    base = tag.lower().rstrip(":")
    depth = base.count("::") + 1 if base else 0
    out = []
    for k, n in ix["count"].items():
        if (k.startswith(base + "::") if base else True) and k.count("::") == depth:
            out.append((ix["proper"][k], n))
    return sorted(out, key=lambda x: (-x[1], x[0]))


def anking_roots() -> list[str]:
    return [t for t, _ in roots() if re.match(r"^#?AK_Step\d", t)]


# ------------------------------------------------------------------ rules + map for the system prompt
def collection_map() -> str:
    """A compact live outline: tag roots, and the main branches of AnKing-style roots."""
    try:
        ix = _index()
    except Exception:
        return ""
    lines = [f"{ix['notes']:,} notes."]
    rs = [r for r in roots() if not r[0].startswith(("!", "leech", "marked"))][:10]
    if rs:
        lines.append("Tag roots (notes): " + ", ".join(f"{t} ({n:,})" for t, n in rs))
    for root in anking_roots()[:3]:
        kids = children(root)[:20]
        if kids:
            lines.append(f"Under {root}: " + ", ".join(f"{_short(t)} ({n:,})" for t, n in kids))
        sysb = next((t for t, _ in kids if t.lower().endswith("::^systems")), None)
        if sysb:
            lines.append(f"Systems in {root}: " + ", ".join(t.split("::")[-1] for t, _ in children(sysb)[:30]))
    lines.append("Decks: " + deck_outline())
    return "\n".join(lines)


def deck_outline(limit: int = 16) -> str:
    """Every deck when there are few; otherwise the top-level decks with how many subdecks each has
    (list_decks has the rest)."""
    names = [d.name for d in mw.col.decks.all_names_and_ids(skip_empty_default=True)]
    if len(names) <= limit:
        return ", ".join(names)
    subs = Counter(n.split("::")[0] for n in names if "::" in n)
    tops = [n for n in names if "::" not in n]
    out = [f"{t} (+{subs[t]} subdecks)" if subs[t] else t for t in tops[:limit]]
    return ", ".join(out) + (f", +{len(tops) - limit} more" if len(tops) > limit else "") + " (list_decks shows all)"


def resource_branches(resource: str | None = None) -> dict[str, list[str]]:
    """Profile resources -> tag branches that exist in this collection."""
    from . import profile

    want = [resource] if resource else (profile.outside_resources() or list(profile.RESOURCE_TAGS))
    out: dict[str, list[str]] = {}
    for res in want:
        keys = [k for k in profile.RESOURCE_TAGS if k.lower() == (res or "").lower()] or [res]
        marks = [m.lower() for k in keys for m in profile.RESOURCE_TAGS.get(k, [])]
        found = []
        for root in anking_roots() or [t for t, _ in roots()]:
            for t, _n in children(root):
                if t.split("::")[-1].lower() in marks:
                    found.append(t)
        if not found and marks:  # resource branches outside AnKing roots
            found = [t for t, _ in roots() if t.lower() in marks]
        out[res] = found
    return out


def anking_hint() -> str:
    """One line about AnKing's tag layout, only for collections that have it."""
    try:
        roots = anking_roots()
    except Exception:
        return ""
    if not roots:
        return ""
    return (f"- AnKing: one big deck sorted by tags under {' / '.join(roots[:3])}: topics in ::^Systems::<System>, "
            "resources in ::#FirstAid, ::#B&B, ::#Sketchy, ::#UWorld… (prefer theirs). Ignore !AK_UpdateTags.")


# ------------------------------------------------------------------ read tools
def _rt(name, desc, props=None, required=()):
    from .actions import _tool

    return _tool(name, desc, props, required)


_STR = {"type": "string"}
READ_TOOLS = [
    _rt("search_tags", "Find tags by words (e.g. 'beta blockers'); returns exact tag paths.",
        {"text": _STR, "within": {"type": "string", "description": "optional tag branch"}}, ["text"]),
    _rt("tag_tree", "List a tag's child tags (empty = top level).", {"tag": _STR}),
    _rt("find_by_qid", "Check UWorld/AMBOSS question IDs: cards found, suspended, missing.",
        {"ids": {"type": "array", "items": _STR}, "bank": {"type": "string", "enum": ["uworld", "amboss", "any"]}}, ["ids"]),
    _rt("topic_stats", "Stats for a search: cards, suspended, new, due, mature, retention.", {"query": _STR}, ["query"]),
    _rt("weak_spots", "Tags pressed Again most often lately.",
        {"days": {"type": "integer", "description": "default 14"}, "query": {"type": "string", "description": "optional"}}),
    _rt("card_details", "Read up to 8 cards: question, answer, tags, state, ids.", {"query": _STR, "limit": {"type": "integer"}}, ["query"]),
    _rt("forecast", "Reviews due per day ahead.", {"days": {"type": "integer", "description": "default 7"}}),
]
READ_NAMES = {t["name"] for t in READ_TOOLS}
from .actions import FLAGS  # noqa: E402


def _qid_key(s: str) -> str:
    return (s.lstrip("0") or "0") if s.isdigit() else s.lower()


def qid_search(ids, bank: str = "any") -> tuple[str, list[str], list[str]]:
    """UWorld / AMBOSS question IDs → (an exact Anki search, IDs found, IDs missing).
    The IDs are the last part of tags in a #UWorld / #AMBOSS branch (AnKing: …::#UWorld::Step::957)."""
    names = {"uworld": ["uworld"], "amboss": ["amboss"]}.get((bank or "any").lower(), ["uworld", "amboss"])
    want: dict[str, str] = {}
    for i in list(ids)[:300]:
        raw = re.sub(r"[^A-Za-z0-9]", "", str(i))
        if raw:
            want.setdefault(_qid_key(raw), raw)
    found: dict[str, list[str]] = defaultdict(list)
    if want:
        for t in mw.col.tags.all():
            tl = t.lower()
            if not any(tl.startswith(b) or f"#{b}" in tl or f"::{b}" in tl for b in names):
                continue
            leaf = t.split("::")[-1].strip("#_-")
            if re.fullmatch(r"[A-Za-z0-9]+", leaf or "") and _qid_key(leaf) in want:
                found[_qid_key(leaf)].append(t)
    tags = [t for ts in found.values() for t in ts]
    search = "(" + " OR ".join(_tq(t) for t in tags) + ")" if tags else "cid:0"
    return search, [want[k] for k in want if k in found], [want[k] for k in want if k not in found]


def run(name: str, a: dict) -> dict:
    col = mw.col
    if name == "tag_tree":
        tag = (a.get("tag") or "").strip().strip('"')
        kids = children(tag) if tag else roots()
        if tag and not kids:
            ix = _index()
            if tag.lower() not in ix["count"]:
                return {"error": f"No tag {tag}. Use search_tags to find the right one."}
            return {"tag": tag, "children": [], "notes": ix["count"][tag.lower()], "note": "This tag has no children."}
        return {"tag": tag or "(top level)", "children": [{"tag": t, "notes": n} for t, n in kids[:60]],
                "more": max(0, len(kids) - 60)}
    if name == "search_tags":
        ix = _index()
        words = [w for w in re.split(r"[\s_\-]+", (a.get("text") or "").lower()) if w]
        within = (a.get("within") or "").lower().strip('"')
        hits = []
        for k, n in ix["count"].items():
            if within and not k.startswith(within):
                continue
            leaf = k.split("::")[-1].replace("_", " ").replace("-", " ")
            hay = k.replace("_", " ").replace("-", " ")
            if words and all(w in hay for w in words):
                score = (2 if all(w in leaf for w in words) else 1, -k.count("::"), n)
                hits.append((score, ix["proper"][k], n))
        hits.sort(key=lambda x: x[0], reverse=True)
        # drop a hit when its parent is also a hit (keep the broadest match)
        out, keep = [], set()
        for _s, t, n in hits:
            if any(t.lower().startswith(p + "::") for p in keep):
                continue
            keep.add(t.lower())
            out.append({"tag": t, "notes": n})
            if len(out) >= 20:
                break
        return {"matches": out, "total": len(hits)}
    if name == "resource_branches":
        return {"branches": resource_branches(a.get("resource"))}
    if name == "find_by_qid":
        bank = a.get("bank") or "any"
        ids = a.get("ids") or []
        if isinstance(ids, str):
            ids = re.split(r"[\s,;]+", ids)
        search, found, missing = qid_search(ids, bank)
        if not found:
            return {"error": "None of those IDs are tagged in this collection." if ids else "No question IDs given.", "missing": missing[:50]}
        cids = col.find_cards(search)
        susp = len(col.find_cards(f"({search}) is:suspended"))
        short = ("uworld" if bank == "uworld" else "amboss" if bank == "amboss" else "qid") + ":" + ",".join(found)
        return {"found_ids": len(found), "missing_ids": missing[:50], "cards": len(cids), "suspended": susp,
                "query": short, "note": f"Use query {short} in other tools (e.g. unsuspend_cards)."}
    if name == "topic_stats":
        q = a["query"]
        cids = col.find_cards(q)
        if not cids:
            return {"cards": 0}
        ids = ",".join(str(int(c)) for c in cids)
        row = col.db.first(
            f"select count(distinct nid), sum(queue=-1), sum(type=0 and queue>=0), sum(type in (1,3) and queue>=0),"
            f" sum(type=2 and queue>=0), sum(ivl>=21 and queue>=0), avg(lapses) from cards where id in ({ids})")
        due = len(col.find_cards(f"({q}) is:due"))
        cutoff = (int(time.time()) - 30 * 86400) * 1000
        rv = col.db.first(f"select count(*), sum(ease=1) from revlog where cid in ({ids}) and id > ? and type=1", cutoff)
        wk = col.db.scalar(f"select count(*) from revlog where cid in ({ids}) and ease=1 and id > ?",
                           (int(time.time()) - 7 * 86400) * 1000)
        notes, susp, new, lrn, rev, mature, lapses = row
        total = len(cids)
        return {"notes": notes, "cards": total, "suspended": susp or 0, "unlocked": total - (susp or 0),
                "new": new or 0, "learning": lrn or 0, "review": rev or 0, "mature": mature or 0,
                "due_now": due, "avg_lapses": round(lapses or 0, 2),
                "retention_30d": round(1 - (rv[1] or 0) / rv[0], 3) if rv and rv[0] else None,
                "again_7d": wk or 0}
    if name == "weak_spots":
        days = max(1, min(90, int(a.get("days") or 14)))
        cutoff = (int(time.time()) - days * 86400) * 1000
        rows = col.db.all("select c.nid, sum(r.ease=1), count(*) from revlog r join cards c on c.id=r.cid "
                          "where r.id > ? group by c.nid", cutoff)
        if a.get("query"):
            scope = set(col.find_notes(a["query"]))
            rows = [r for r in rows if r[0] in scope]
        if not rows:
            return {"weak": [], "note": f"No reviews in the last {days} days{' for that search' if a.get('query') else ''}."}
        by_nid = {nid: (ag or 0, n) for nid, ag, n in rows}
        tagrows = col.db.all("select id, tags from notes where id in (%s)" % ",".join(str(n) for n in by_nid))
        again, reviews, notes = Counter(), Counter(), Counter()
        for nid, tags in tagrows:
            ag, n = by_nid[nid]
            for t in tags.split():
                parts = t.split("::")
                # topic level: in AnKing's ^Systems use System::Discipline::Topic, else the tag itself (max 4 levels)
                if any(p.lower() == "^systems" for p in parts):
                    i = [p.lower() for p in parts].index("^systems")
                    t = "::".join(parts[: i + 4])
                elif t.startswith(("!", "#AK_Step")) or "uworld" in t.lower() or "amboss" in t.lower():
                    continue
                else:
                    t = "::".join(parts[:4])
                again[t] += ag
                reviews[t] += n
                notes[t] += 1
        top = sorted((t for t in again if again[t] > 0), key=lambda t: (-again[t], -reviews[t]))[:12]
        return {"days": days, "weak": [{"tag": t, "short": _short(t), "again": again[t], "reviews": reviews[t],
                                        "again_rate": round(again[t] / reviews[t], 2), "notes": notes[t]} for t in top]}
    if name == "card_details":
        cids = list(col.find_cards(a["query"]))[: max(1, min(8, int(a.get("limit") or 5)))]
        out = []
        from . import ai

        for cid in cids:
            c = col.get_card(cid)
            try:
                q, ans = ai.card_qa(c)
            except Exception:
                q, ans = strip(c.question(), 300), ""
            n = c.note()
            out.append({"cid": cid, "nid": n.id, "deck": col.decks.name(c.odid or c.did),
                        "question": q[:400], "answer": ans[:400],
                        "tags": [_short(t) for t in n.tags if not t.startswith("!")][:10],
                        "state": ["new", "learning", "review", "relearning"][c.type] if c.queue != -1 else "suspended",
                        "interval_days": c.ivl, "lapses": c.lapses, "flag": FLAGS[c.user_flag()]})
        return {"cards": out, "total": len(col.find_cards(a["query"]))}
    if name == "forecast":
        from . import stats

        days = max(1, min(30, int(a.get("days") or 7)))
        return {"due_per_day": stats.forecast(days)}
    return {"error": f"Unknown tool {name}"}
