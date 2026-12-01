"""How high-yield a card is, from its tags: a small badge at the top of the review screen.

Made for AnKing (#AK_Step1_v12::^Other::^HighYield::1-HighYield, …::2-RelativelyHighYield) but it
reads anyone's tags, however they're written: "High Yield", high_yield, high-yield, HighYield,
highyield, HIGH.YIELD, "Yield::High", even "HighYeild". Each tag is split at "::" and read from the
deepest part up (so the AnKing folder "^HighYield" doesn't outrank the "2-RelativelyHighYield" inside
it). A card with several such tags shows the highest. Config: yield_badge (on by default).
"""

from __future__ import annotations

import json
import re

from aqt import gui_hooks, mw

from .util import conf

LABELS = {4: "Very high yield", 3: "High yield", 2: "Moderate yield", 1: "Low yield"}

# One part of a tag, squashed: lower case, letters and digits only, a leading "1-"/"02_" order number
# dropped, and the common misspelling "yeild" read as "yield".
def _squash(part: str) -> str:
    s = re.sub(r"[^0-9a-z]+", "", part.lower().replace("yeild", "yield"))
    return re.sub(r"^\d+", "", s)


# Checked in this order: "not high yield" is low (and contains "high yield"); "moderately high yield"
# is moderate (and contains "high yield"), and so on.
_RULES: list[tuple[int, re.Pattern, str | None]] = [
    (1, re.compile(r"(?:not|non|never)(?:very|so|that)?(?:high)?yield|(?:low|lower|lowest|less|least|minimal|little|no)yield|^ly$"), None),
    (4, re.compile(r"(?:very|super|extremely|ultra|really|crazy|insanely|most|mega|hyper)high(?:est)?yield|highestyield|(?:top|max|maximum|peak)yield|^(?:vhy|hhy|xhy)$"), None),
    (2, re.compile(r"(?:relatively|fairly|somewhat|reasonably|pretty)(?:high)?yield"), "Fairly high yield"),
    (2, re.compile(r"(?:moderate|moderately|medium|mid|middle|med|mod|intermediate|average|avg)(?:high)?yield|^(?:mhy|mody|medy)$"), None),
    (3, re.compile(r"(?:high|higher|hi)yield|^hy$"), None),
]
# a level on its own, inside a "yield" folder ("Yield::High", "#HY::Low", "HighYield::Moderate")
_WORDS = {
    "veryhigh": 4, "superhigh": 4, "extremelyhigh": 4, "highest": 4, "top": 4, "max": 4, "must": 4, "mustknow": 4,
    "high": 3, "hi": 3, "yes": 3,
    "moderate": 2, "medium": 2, "mid": 2, "med": 2, "mod": 2, "intermediate": 2, "average": 2, "relativelyhigh": 2, "fairlyhigh": 2,
    "low": 1, "lower": 1, "lowest": 1, "no": 1, "not": 1,
}


def _part_level(sq: str) -> tuple[int, str | None]:
    for lv, rx, label in _RULES:
        if rx.search(sq):
            return lv, label
    return 0, None


def _is_yield_folder(sq: str) -> bool:
    return "yield" in sq or sq in ("hy", "ly")


def tag_level(tag: str) -> tuple[int, str | None]:
    """(level 1 to 4, or 0; a label when the tag says something more precise than the level's name)."""
    parts = [_squash(p) for p in tag.split("::")]
    for i in range(len(parts) - 1, -1, -1):
        sq = parts[i]
        if not sq:
            continue
        lv, label = _part_level(sq)
        if lv:
            return lv, label
        if sq in _WORDS and any(_is_yield_folder(p) for p in parts[:i]):
            return _WORDS[sq], None
        # anything else inside a yield folder (a topic, a number): the folder itself decides, if it says
    return 0, None


def level(tags: list[str]) -> dict | None:
    """The highest yield any of these tags gives: {"level", "label", "tag"}, or None."""
    best = None
    for t in tags or []:
        if "yield" not in t.lower().replace("yeild", "yield") and not re.search(r"(?i)(?:^|::|[^a-z])(?:v|h|x|m)?hy(?:$|::|[^a-z])|(?:^|::)ly(?:$|::)", t):
            continue   # quick skip: most tags say nothing about yield
        lv, label = tag_level(t)
        if lv and (best is None or lv > best["level"]):
            best = {"level": lv, "label": label or LABELS[lv], "tag": t}
    return best


def enabled() -> bool:
    c = conf()
    return bool(c.get("yield_badge", True)) and bool(c.get("restyle_ui", True))


def push(card=None) -> None:
    """After each question: the badge for this card (or none)."""
    try:
        if mw.state != "review":
            return
        card = card or mw.reviewer.card
        y = level(card.note().tags) if (card is not None and enabled()) else None
        mw.web.eval(f"window.lumenYield && lumenYield.set({json.dumps(y)});")
    except Exception:  # noqa: BLE001  (never in the way of reviewing)
        pass


def setup() -> None:
    gui_hooks.reviewer_did_show_question.append(push)
