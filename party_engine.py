"""Party mode's rules, with no Anki, no Qt and no network: turning cards into questions, checking typed
answers, scoring, nicknames, and the game itself (players, phases, timing).

party_server.py runs this on a real socket inside Anki; party_cards.py reads the cards. Everything here is
plain Python (3.9), driven by `now` values passed in (so tests use a fake clock) and by seeded random
numbers (so tests repeat). Tested by tests/test_party.py.

Cloze parsing reuses Clozle's helpers in celebrate.py (imported when first needed). Card HTML goes
through phone_proto.clean_html, the Phone remote's allowlist.

What a phone ever receives is Game.view_for(); Game.host_view() is for the Party window only and is never
sent over the network.
"""

from __future__ import annotations

import hashlib
import html as _html
import math
import random
import re
import secrets
import threading
import time
import unicodedata
from collections import Counter
from functools import lru_cache

from . import party_answers as A
from . import party_games as PG
from . import phone_proto as P

# ====================================================================== constants
KINDS = ("type", "words", "pick", "tf", "clozle", "match", "arcade", "arena")
BADGES = {"type": "Type the answer", "words": "Type the key words", "pick": "Pick one", "tf": "True or false",
          "clozle": "Clozle race", "match": "Match race", "arcade": "Arcade battle", "arena": "Snake arena"}
TYPED = ("type", "words")
CHOICE = ("pick", "tf")
RACES = ("clozle", "match", "arcade", "arena")
PACES = ("quick", "normal", "relaxed")
TIMES = {
    "quick": {"pick": 10, "tf": 8, "type": 15, "words": 20, "clozle": 75, "match": 45, "arcade": 45, "arena": 60},
    "normal": {"pick": 15, "tf": 12, "type": 20, "words": 30, "clozle": 100, "match": 60, "arcade": 60, "arena": 90},
    "relaxed": {"pick": 20, "tf": 16, "type": 30, "words": 45, "clozle": 130, "match": 80, "arcade": 90, "arena": 120},
}
# a free reading window before speed starts to count
FREE = {"pick": 1.0, "tf": 1.0, "type": 2.0, "words": 3.0, "clozle": 8.0, "match": 5.0, "arcade": 0.0, "arena": 0.0}
ROUNDS = (10, 20, 30)
READY = 3.0          # "Get ready" before every question
GRACE = 0.5          # answers this late still count (network delay), their time capped at the limit
SETTLE = 0.5         # closed -> reveal (at least GRACE, so late answers are in before scoring)
EARLY = 0.6          # everyone here answered: close this long after
AWAY = 12.0          # not polled for this long (and no poll open): away, doesn't hold up the early close
MAX_PLAYERS = 30
MAX_PENDING = 10
MAX_ANSWER = 120
MAX_SCAN = 3000
MAX_QUESTION_TEXT = 600
MAX_BASIC_TEXT = 900     # a long front (a vignette) still plays, in smaller type
NAME_MAX = 16
SKIPS = ("io", "picture_only", "picture_answer", "audio_only", "multi", "broken", "too_long", "no_distractors")
MIX = {"pick": 0.40, "tf": 0.22, "typed": 0.38}   # the quiz's mix of question kinds, when the cards allow it
FORMS_PER_CARD = 3       # a thin deck: each card at most this many times, asked a different way each time
VOTE_SECS = 15.0         # a contest's vote
MAX_VOTES_OPEN = 3
MAX_CONTESTS = 6         # contests on one question (each holds Next for up to VOTE_SECS; the host can close them sooner)

AVATARS = ("🐶", "🐱", "🐭", "🐹", "🐰", "🦊", "🐻", "🐼", "🐨", "🐯", "🦁", "🐮", "🐷", "🐸", "🐵", "🐔",
           "🐧", "🐦", "🐤", "🦆", "🦉", "🦇", "🐺", "🐗", "🐴", "🦄", "🐝", "🐛", "🦋", "🐌", "🐞", "🐢",
           "🐍", "🦖", "🐙", "🦑", "🦀", "🐠", "🐬", "🐳")

# function words: never key words (written for Lumen)
SMALL_WORDS = frozenset("""
a an the of in on at to for from by with and or but nor is are was were be been being am it its this that these
those as into onto than then so not no yes if when while which who whom whose what where why how there here
has have had having do does did can could may might must shall should will would also very more most less least
such each every any some all both either neither one ones own same other only just about over under up down out
off per via vs
""".split())

# words that sound important but rarely are the point of a sentence (written for Lumen)
GENERIC_WORDS = frozenset("""
cause causes caused causing increase increases increased decrease decreases decreased important common commonly
usually often patients patient treatment treated associated between during because without within however
therefore although result results resulting called known used using usage include includes including type types
form forms found example many several various different level levels effect effects especially typically
generally major main primary following people person time times first second third large small high higher low
lower normal result
""".split())

_ENDINGS = r"(?:s|es|e|ed|ing|al|ic|ics|a|ae|y|ies|er|ers|ism)?"   # same forms as Clozle's mask
_WORDS = re.compile(r"[^\W_]+")
_HAS_WORD = re.compile(r"[^\W_]")
_DIGITS = re.compile(r"\d+")

# placeholders that survive the sanitiser as text, swapped for markup after it (private use characters)
_BLANK_PH, _CTX_OPEN, _CTX_CLOSE, _ANS_OPEN, _ANS_CLOSE = "", "", "", "", ""
_PH = re.compile("[-]")

_CZ = None


def _cz():
    """celebrate.py (Clozle's cloze parser), imported when first needed."""
    global _CZ
    if _CZ is None:
        from . import celebrate
        _CZ = celebrate
    return _CZ


# ====================================================================== normalising
_GREEK = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "epsilon", "θ": "theta", "κ": "kappa",
          "λ": "lambda", "μ": "mu", "π": "pi", "σ": "sigma", "τ": "tau", "ω": "omega"}
_NUMBER_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty".split())}
_APOSTROPHES = "'’ʼ`´"


def _accents_off(s: str) -> str:
    """Latin accents go ("Ménière" is "meniere"); other scripts keep their marks."""
    d = unicodedata.normalize("NFKD", s)
    return unicodedata.normalize("NFC", "".join(ch for ch in d if not 0x300 <= ord(ch) <= 0x36f))


def norm(s) -> str:
    """An answer as compared: case, accents, Greek letters, "&", punctuation, number words and a leading
    article don't matter. Decimals, fractions and times stay (3.5, 1/2, 10:30); thousands separators go."""
    s = unicodedata.normalize("NFKC", str(s or "")).casefold()
    s = _accents_off(s)
    s = "".join(_GREEK.get(ch, ch) for ch in s).replace("&", " and ")
    out = []
    n = len(s)
    for i, ch in enumerate(s):
        if ch.isalnum() or unicodedata.category(ch).startswith("M"):
            out.append(ch)
        elif ch in ".,/:" and 0 < i < n - 1 and s[i - 1].isdigit() and s[i + 1].isdigit():
            if ch == "," and re.match(r"\d{3}(?!\d)", s[i + 1:]):
                continue   # 1,000 is 1000
            out.append(ch)
        elif ch in _APOSTROPHES:
            continue       # Crohn's is crohns
        else:
            out.append(" ")
    words = "".join(out).split()
    words = [_NUMBER_WORDS.get(w, w) for w in words]
    if len(words) > 1 and words[0] in ("a", "an", "the"):
        words = words[1:]
    return " ".join(words)


def compact(s) -> str:
    """norm() without spaces: "beta-blocker", "beta blocker" and "betablocker" are the same."""
    return norm(s).replace(" ", "")


def _numbers(n: str) -> list:
    return _DIGITS.findall(n)


typo_budget = A.typo_budget   # (one table: party_answers is the checker)
osa = A.osa


def accepted(answer: str) -> list:
    """The answers that count: the answer; each side of a "/" or ";" (when both sides have 2+ letters and
    it isn't between digits); and the answer without a bracketed part ("Vitamin K (+ PCC)")."""
    a = str(answer or "").strip()
    out = [a]
    parts = [p.strip() for p in re.split(r"(?<!\d)[/;](?!\d)|;", a)]
    if len(parts) > 1 and all(len(re.findall(r"[^\W\d_]", p)) >= 2 for p in parts):
        out += parts
    nb = re.sub(r"\s*[(\[][^)\]]*[)\]]", "", a).strip(" ;,.")
    if nb and nb != a:
        out.append(nb)
    seen, res = set(), []
    for x in out:
        k = norm(x)
        if k and k not in seen:
            seen.add(k)
            res.append(x)
    return res


def _plural_pair(a: str, b: str) -> bool:
    return any(x == y + e for x, y in ((a, b), (b, a)) for e in ("s", "es"))


def _close_norm(tn: str, an: str, known=frozenset()) -> bool:
    """Typed and answer, both already norm()'d: right, or a small typo (see close_enough)."""
    if not tn or not an:
        return False
    tc, ac = tn.replace(" ", ""), an.replace(" ", "")
    if tn == an or tc == ac:
        return True
    if _numbers(tn) != _numbers(an):
        return False   # no typos in numbers
    if A.spell(tc) != A.spell(ac) and not A.slip(tc, ac, A.typo_budget(sum(1 for ch in ac if ch.isalpha()))):
        return False   # (not a different syllable or the other half of a contrast: "hypokalemia")
    if " " not in an and tc in known and not _plural_pair(tc, ac):
        return False   # a real, different word: "ileum" for "ilium" (the host can still Count it)
    return True


def close_enough(typed, answer, known=frozenset(), english=None, context=()) -> float:
    """1.0 when `typed` is right (party_answers: units, numbers, synonyms, initials, typos...), else 0.0.
    `known`: the English word list plus the deck's own words (lowercase), for the real-word guard. `english`: the
    word list alone, for telling a person's name from an ordinary word (None: `known`; see english_of). `context`:
    the question's words (question_words), so "<7" is enough for "Hemoglobin <7 g/dL" when the question asks
    about hemoglobin."""
    if not norm(typed):
        return 0.0
    return 1.0 if A.right(typed, answer, known, english_of(known, english), context) else 0.0


def grade_typed(typed, answer, known=frozenset(), english=None, context=()) -> tuple:
    """(credit, matched, total) for a typed answer: a list answer ("A, B and C") gets partial credit, and so does
    a phrase's quantity without what it measures ("3 months" for "Anticoagulate for 3 months": a phrase earns
    credit for its parts, as key words do; "500 mg" for "Amoxicillin 500 mg" is wrong)."""
    if not norm(typed):
        return 0.0, None, None
    c, m, t = A.grade(typed, answer, known, english_of(known, english), context, word_count(answer) > 3)
    if c >= 1:
        return 1.0, None, None
    if 0 < c < 1 and t > 1:
        return c, m, t
    return 0.0, None, None


# ====================================================================== key words (phrases)
def _small(w: str) -> bool:
    return w in SMALL_WORDS or (len(w) < 3 and not w.isdigit())


def key_words(answer) -> list:
    """The answer's words that matter (no small words), deduplicated, in order."""
    out = []
    for w in norm(answer).split():
        if not _small(w) and w not in out:
            out.append(w)
    return out


_HEDGES = frozenset("or maybe possibly probably perhaps either".split())


def _unglue(words: list, keys: list, known) -> list:
    """Words typed run together ("betablocker", "renalbloodflow") as the key words they're made of. A real word,
    or one that isn't all key words, stays whole ("adrenal" has no "renal" in it)."""
    pieces = set(keys) | {k + e for k in keys for e in ("s", "es")} | {w for w in SMALL_WORDS if len(w) >= 2}
    out = []
    for w in words:
        if len(w) < 6 or w in pieces or w in known:
            out.append(w)
            continue
        split: list = [None] * (len(w) + 1)
        split[0] = []
        for i in range(len(w)):
            if split[i] is not None:
                for p in pieces:
                    j = i + len(p)
                    if j <= len(w) and split[j] is None and w.startswith(p, i):
                        split[j] = split[i] + [p]
        parts = split[len(w)]
        out += parts if parts and sum(1 for p in parts if p not in SMALL_WORDS) >= 2 else [w]
    return out


def grade_words(typed, answer, known=frozenset()) -> tuple:
    """(matched, total) key words. Order doesn't matter, each typed word matches one key word, and only
    the first 2 x words + 3 typed words count (no dumping a dictionary). Run-together typing counts. A key word
    earns nothing when it's hedged ("kidney or liver"). An answer that says the opposite of a key word ("increased"
    for "Decreased renal blood flow and GFR", "upper" for "Lower motor neuron lesion", even hedged), gives
    something the other direction with the answer's own words ("decreased preload, increased afterload") or has a
    number the card doesn't ("20-30" for "12-20 breaths/min", "type 1" for "Type 2 diabetes") earns nothing at
    all: its other words are the question's own."""
    keys = key_words(answer)
    pa = A.parse(str(answer or ""))
    if pa.qtys:   # a verb that only says the quantity is given is no key word ("Treat with doxycycline for 7 days")
        keys = [k for k in keys if k not in A._GIVEN] or keys
    if not keys:
        return 0, 0
    words = norm(answer).split()
    limit = 2 * len(words) + 3
    got, rest = _proportion_keys(typed, answer, pa, keys)
    tw = _name_numbers(_unglue(norm(rest).split()[:limit], keys, known), words)
    said = [x for x in tw if not any(A.word_equal(x, w, known) for w in words)]   # (typed, not in the answer)
    if any(A.opposite(x, k) for x in said for k in keys) or A.swapped(typed, answer, known):
        return 0, len(keys)
    if _other_number(typed, answer):
        return 0, len(keys)
    if _wrong_name(typed, answer, known):
        # a list of numbered names, item by item: its key words can't tell "IL-8" from "IL-6" ("6" alone is the key
        # word) and don't have "IX" at all ("Factor VIII and factor IX")
        c, m, t = A.grade(typed, answer, known)
        return (m, t) if 0 < c < 1 else (0, len(keys))
    hedged = {j for i, w in enumerate(tw) if w in _HEDGES and w not in words for j in (i - 1, i + 1)}
    used: set = set()
    matched = len(got)
    for k in keys:
        if k in got:
            continue
        for i, w in enumerate(tw):
            if i not in used and (_close_norm(w, k, known) or A.word_equal(w, k, known)):
                used.add(i)
                matched += i not in hedged
                break
    return matched, len(keys)


def _proportion_keys(typed, answer, pa, keys: list) -> tuple:
    """(keys met, typed text left): a proportion however it is written meets the answer's, and all of its key words
    ("1 in 4", "one in four" or "0.25" for "25%"; "25%" for "One in four chance": "1" and "4"; "1 in 3" for "33%";
    "3 out of 6" for "Grade 3/6", not "1/2": see party_answers.same_proportion)."""
    typed = str(typed or "")
    if not any(q.unit == "%" for q in pa.qtys):
        return frozenset(), typed
    sa, said = A.proportions(answer)
    st, typed_ps = A.proportions(typed, [x[2] for x in said])
    got: set = set()
    for a0, a1, av, af in said:
        for k, (t0, t1, tv, tf) in enumerate(typed_ps):
            if A.same_proportion(tv, tf, av, af):
                got.update(w for w in norm(sa[a0:a1]).split() if w in keys)
                st = st[:t0] + " " * (t1 - t0) + st[t1:]
                del typed_ps[k]
                break
    return got, st


def _name_numbers(tw: list, words: list) -> list:
    """A numbered name typed as one word where the answer has two, or the other way round ("IL6" for "IL-6", which
    norm() reads "il 6"; "IL 6" for "IL6"), as the answer writes it, so its number meets its key word."""
    aw = set(words)
    out: list = []
    for w in tw:
        m = re.fullmatch(r"([a-z]+)(\d+)", w)
        if m and w not in aw and m.group(1) in aw:
            out += [m.group(1), m.group(2)]
        elif out and w.isdigit() and out[-1].isalpha() and out[-1] not in aw and out[-1] + w in aw:
            out[-1] += w
        else:
            out.append(w)
    return out


def _name_kinds(answer: str) -> set:
    """The kinds of numbered name a list answer's items are ("IL-1, IL-6 and TNF-alpha": {"il#"})."""
    return {A.numbered_name(x) for x in A.list_items(answer)} - {""}


def _wrong_name(typed, answer, known=frozenset()) -> bool:
    """A typed list item is a numbered name of a kind the answer lists but none of the answer's ("IL-8")."""
    typed, answer = str(typed or ""), str(answer or "")
    kinds = _name_kinds(answer)
    if not kinds:
        return False
    items = A.list_items(answer)
    return any(A.numbered_name(x) in kinds and not any(A.right(x, it, known) for it in items)
               for x in A.list_items(typed) or [typed])


def _other_number(typed, answer) -> bool:
    """The typed answer has a number the answer doesn't: a quantity ("20-30" for "12-20 breaths/min") or a
    numbered name ("type 1" for "Type 2 diabetes"). Not a typed list item that is a numbered name of a kind the
    answer's list has: that is one wrong item, which costs only itself (grade_words: "IL-1, IL-8 and TNF-alpha" for
    "IL-1, IL-6 and TNF-alpha"). A wrong quantity, or a wrong number on a thing ("type 1 diabetes and obesity"),
    still makes the whole answer wrong."""
    typed, answer = str(typed or ""), str(answer or "")
    kinds = _name_kinds(answer)
    if kinds:
        typed = ", ".join(x for x in A.list_items(typed) or [typed] if A.numbered_name(x) not in kinds)
    ta, aa = A.parse(typed), A.parse(answer)
    if aa.qtys and any(not any(A.qty_equal(t, a) for a in aa.qtys) for t in ta.qtys):
        return True
    named: dict = {}   # ("type#": {"type2"}, "il#": {"il1", "il6"})
    for w in aa.words:
        if re.search(r"\d", w) and re.search(r"[a-z]", w):
            named.setdefault(re.sub(r"\d+", "#", w), set()).add(w)
    return any(w not in named.get(re.sub(r"\d+", "#", w), {w}) for w in ta.words if re.search(r"\d", w))


@lru_cache(maxsize=64)
def question_words(html: str) -> frozenset:
    """The words of a question's text, for the checker (party_answers.context_words)."""
    return A.context_words(P.plain(html or ""))


# ====================================================================== classification and key terms
def word_count(answer) -> int:
    return len(_WORDS.findall(norm(answer)))


def classify(answer, basic: bool = False) -> str:
    """"type" (1 to 3 words, a phrase that is really one key word, or a quantity with at most its label:
    "12-20 breaths/min", "LDL <70 mg/dL"), "words" (4 to 8), "long" (9+: a key term, or Pick one)."""
    n = word_count(answer)
    if n <= 3:
        return "type"
    if n <= 8:
        return "words" if len(key_words(answer)) >= 2 and not _measure(answer) else "type"
    return "long"


def _measure(answer) -> bool:
    """A quantity and at most one other word, its label or unit (a route doesn't count: "Magnesium 2 g IV"):
    checked whole (as key words its unit or label alone would earn, and a wrong number with them)."""
    p = A.parse(str(answer or ""))
    return bool(p.qtys) and sum(1 for w in p.words if w not in A.FILLER and w not in A._ROUTES) <= 1


def _plural_known(w: str, dictionary) -> bool:
    if w.endswith("ies") and w[:-3] + "y" in dictionary:
        return True
    if w.endswith("es") and w[:-2] in dictionary:
        return True
    return w.endswith("s") and w[:-1] in dictionary


def key_term(text: str, dictionary=frozenset(), docfreq=None):
    """The most specific term in a long answer as (start, end) character offsets in `text`, or None when
    no term is clearly ahead (score 3+, and 1+ more than the next best)."""
    docfreq = docfreq or {}
    toks = [(m.start(), m.end(), m.group()) for m in _WORDS.finditer(text or "")]
    if not toks:
        return None

    def cand(w: str) -> bool:
        lw = w.lower()
        letters = sum(ch.isalpha() for ch in w)
        return (letters >= 4 and lw not in SMALL_WORDS) or sum(ch.isdigit() for ch in w) >= 2

    def in_dict(w: str) -> bool:
        lw = w.lower()
        return lw in dictionary or _plural_known(lw, dictionary)

    terms = []   # [first tok index, last tok index]
    i = 0
    while i < len(toks):
        if not cand(toks[i][2]):
            i += 1
            continue
        j = i
        while (j + 1 < len(toks) and j - i < 2 and cand(toks[j + 1][2]) and not in_dict(toks[j][2])
               and not in_dict(toks[j + 1][2]) and not any(ch.isdigit() for ch in toks[j][2] + toks[j + 1][2])
               and text[toks[j][1]:toks[j + 1][0]].strip() == ""):
            j += 1
        terms.append((i, j))
        i = j + 1
    scored = []
    for a, b in terms:
        ws = [toks[k][2] for k in range(a, b + 1)]
        lws = [w.lower() for w in ws]
        s = 0
        if not any(in_dict(w) for w in ws) and not all(w.isdigit() for w in ws):
            s += 3
        if any(ch.isdigit() for w in ws for ch in w):
            s += 2
            if all(w.isdigit() for w in ws):
                s += 3   # a year or a dose: as specific as a term
        if a > 0 and any(w[:1].isupper() for w in ws):
            s += 2
        if all(docfreq.get(w, 0) <= 2 for w in lws):
            s += 1
        if sum(len(w) for w in ws) >= 9:
            s += 1
        if any(w in GENERIC_WORDS for w in lws):
            s -= 2
        scored.append((s, toks[a][0], toks[b][1]))
    scored.sort(key=lambda x: -x[0])
    best = scored[0]
    second = scored[1][0] if len(scored) > 1 else -99
    if best[0] >= 3 and best[0] - second >= 1:
        return best[1], best[2]
    return None


# ====================================================================== masking
def _mask_text(text: str, target: str) -> str:
    """The answer, and forms sharing its stem, become "…" so the context doesn't give it away."""
    t = (target or "").strip()
    if not t:
        return text
    pat = r"\s+".join(re.escape(x) for x in t.split())
    text = re.sub(rf"(?i)(?<![^\W_]){pat}(?![^\W_])", "…", text)
    if " " not in t:
        stem = re.sub(r"(?i)(es|s|ed|ing|al|ic)$", "", t)
        if len(stem) >= 4:
            text = re.sub(rf"(?i)(?<![^\W_]){re.escape(stem)}{_ENDINGS}(?![^\W_])", "…", text)
    return text


def mask_html(safe_html: str, target: str) -> str:
    """mask on the text between tags only (the HTML came from clean_html, so tags are simple)."""
    parts = re.split(r"(<[^>]*>)", safe_html)
    for i in range(0, len(parts), 2):
        if parts[i]:
            parts[i] = _html.escape(_mask_text(_html.unescape(parts[i]), target), quote=False)
    return "".join(parts)


# ====================================================================== cards to questions
class Candidate:
    """One card, as read by party_cards (the engine never sees the collection)."""

    __slots__ = ("cid", "nid", "ord", "kind", "notetype", "fields", "cloze_field", "recent", "is_new")

    def __init__(self, cid: int, nid: int, ord: int, kind: str, notetype: str, fields: list,
                 cloze_field: int = 0, recent: bool = False, is_new: bool = False) -> None:
        self.cid, self.nid, self.ord, self.kind, self.notetype = cid, nid, ord, kind, notetype
        self.fields, self.cloze_field, self.recent, self.is_new = list(fields), cloze_field, recent, is_new


class Question:
    """A question ready to play. Server side only: phones get pieces of it through Game.view_for."""

    __slots__ = ("cid", "nid", "notetype", "kind", "key_term", "html", "hint", "q_pics", "media", "full",
                 "answer", "target", "keys", "choices", "right", "qid", "pre", "multi", "claim", "truth", "word",
                 "tiles", "pairs", "cids", "game", "seed", "repeat", "long")

    def __init__(self, **kw) -> None:
        for k in self.__slots__:
            setattr(self, k, kw.get(k))
        self.media = self.media or []
        self.keys = self.keys or []
        self.cids = self.cids or ([self.cid] if self.cid is not None else [])

    @property
    def badge(self) -> str:
        if self.kind == "arcade":
            return PG.ARCADE_NAMES.get(self.game or "", "Arcade")
        return BADGES[self.kind]

    def copy(self, **kw) -> "Question":
        q = Question(**{k: getattr(self, k) for k in self.__slots__})
        q.media = list(self.media)
        for k, v in kw.items():
            setattr(q, k, v)
        return q


def _blank(width_of: str, hint: str) -> str:
    n = len(width_of or "")
    w = min(16, max(4, int(math.ceil(n / 4.0)) * 4))
    return f'<span class="blank" data-w="{w}">{_html.escape(hint or "", quote=False)}</span>'


def _has_word(s: str) -> bool:
    return bool(_HAS_WORD.search(_PH.sub("", s or "")))


def _is_io(cand: Candidate) -> bool:
    return "image occlusion" in (cand.notetype or "").lower() or any("image-occlusion:" in (f or "") for f in cand.fields)


def _find_node(nodes: list, n: int):
    for x in nodes:
        if isinstance(x, str):
            continue
        if n in x[0]:
            return x
        got = _find_node(x[1], n)
        if got is not None:
            return got
    return None


def _cloze_parts(cand: Candidate):
    """(tree, rendered with the hole(s), hidden html parts, hint) for the card's deletion, or a skip reason.
    The same number in 2 to 4 places is one question with that many blanks (all of them are the answer)."""
    cz = _cz()
    if not 0 <= cand.cloze_field < len(cand.fields):
        return "broken"
    field = _PH.sub("", (cand.fields[cand.cloze_field] or "").replace(cz._HOLE, ""))
    tree = cz._parse(field)
    if tree is None or not cz._numbers(tree, []):
        return "broken"
    n = cand.ord + 1
    hidden: list = []
    rendered = cz._render(tree, n, hidden)
    if not hidden:
        return "broken"
    if rendered.count(cz._HOLE) != len(hidden):
        return "multi"
    if len(hidden) > 1:
        words = [len(_WORDS.findall(cz._plain(h))) for h in hidden]
        if len(hidden) > 4 or not all(1 <= w <= 4 for w in words):
            return "multi"
    node = _find_node(tree, n)
    hint = ""
    if node is not None and node[2]:
        hint = cz._plain(cz._render(node[2], -1, []))[:40]
    return tree, rendered, hidden, hint


def answer_of(cand: Candidate) -> str:
    """The plain answer of a card (for Pick one's distractors), or "" when it has none worth offering."""
    try:
        if _is_io(cand):
            return ""
        if cand.kind == "cloze":
            got = _cloze_parts(cand)
            if isinstance(got, str) or len(got[2]) != 1:
                return ""
            ans = _cz()._plain(got[2][0])
        else:
            if len(cand.fields) < 2:
                return ""
            ans = _cz()._short(_cz()._plain(cand.fields[1]))
    except Exception:   # noqa: BLE001  (an odd card never breaks a party)
        return ""
    return ans if _has_word(ans) else ""


def make_question(cand: Candidate, dictionary=frozenset(), docfreq=None):
    """(Question, "") or (None, skip reason). See the spec, section 4.2."""
    try:
        return _make(cand, dictionary, docfreq)
    except Exception:   # noqa: BLE001
        return None, "broken"


_PROMPT_PIC = '<p class="prompt">What does the picture show?</p>'
_PROMPT_BLANK = '<p class="prompt">Fill in the blank.</p>'


def _trim_around(text: str, limit: int) -> str:
    """Plain text cut to about `limit` characters around its blank (the placeholder), with "…" at a cut."""
    i = text.find(_BLANK_PH)
    if i < 0 or len(text) <= limit:
        return text[:limit]
    a = max(0, min(i - limit // 2, len(text) - limit))
    b = min(len(text), a + limit)
    while a > 0 and not text[a - 1].isspace() and a < i:
        a += 1
    while b < len(text) and not text[b].isspace() and b > i:
        b -= 1
    return ("… " if a else "") + text[a:b].strip() + (" …" if b < len(text) else "")


def _make(cand: Candidate, dictionary, docfreq):
    cz = _cz()
    if _is_io(cand):
        return None, "io"
    media: list = []
    multi = False
    long_ = False
    if cand.kind == "cloze":
        got = _cloze_parts(cand)
        if isinstance(got, str):
            return None, got
        _tree, rendered, hidden, hint = got
        multi = len(hidden) > 1
        parts = [cz._plain(h).strip() for h in hidden]
        if not all(_has_word(x) for x in parts):
            return None, "picture_answer"
        answer = ", ".join(parts) if multi else parts[0]
        cls = "type" if multi else classify(answer)
        target, key = answer, False
        span = None
        if cls == "long":
            span = key_term(answer, dictionary, docfreq)
            if span is not None:
                target, key, kind = answer[span[0]:span[1]], True, "type"
            else:
                kind = "pick"
        else:
            kind = cls
        if key:
            hole = (_CTX_OPEN + _html.escape(answer[:span[0]], quote=False) + _BLANK_PH
                    + _html.escape(answer[span[1]:], quote=False) + _CTX_CLOSE)
        else:
            hole = _BLANK_PH
        q_html = P.clean_html(rendered.replace(cz._HOLE, hole), media)
        need = (_CTX_OPEN, _CTX_CLOSE) if key else ()
        if q_html.count(_BLANK_PH) != len(hidden) or any(q_html.count(ph) != 1 for ph in need):
            return None, "too_long"
        text = P.plain(q_html)
        if len(_PH.sub("", text)) > MAX_QUESTION_TEXT:
            if key or multi:
                return None, "too_long"
            # a long note: the text around the blank, as plain text (its pictures and formatting go)
            media = []
            q_html = _html.escape(_trim_around(cz._plain(rendered.replace(cz._HOLE, _BLANK_PH)), 420), quote=False)
            if q_html.count(_BLANK_PH) != 1:
                return None, "too_long"
            text = P.plain(q_html)
            long_ = True
        if not _has_word(text):
            if "[sound:" in rendered and not media:
                return None, "audio_only"
            if not media:
                return None, "picture_only"
            q_html = _PROMPT_BLANK + q_html   # a picture with a blank: the picture is the question
        q_pics = len(media)
        holes = iter(hidden)
        full = P.clean_html(re.sub(re.escape(cz._HOLE), lambda m: _ANS_OPEN + next(holes, "") + _ANS_CLOSE, rendered), media)
        if full.count(_ANS_OPEN) == len(hidden) and full.count(_ANS_CLOSE) == len(hidden):
            full = full.replace(_ANS_OPEN, '<span class="ans">').replace(_ANS_CLOSE, "</span>")
        else:
            full = _PH.sub("", full)
        if long_:
            full = _html.escape(_trim_around(cz._plain(rendered.replace(cz._HOLE, _BLANK_PH)), 420), quote=False)
            full = full.replace(_BLANK_PH, '<span class="ans">' + _html.escape(answer, quote=False) + "</span>")
    else:
        if len(cand.fields) < 2:
            return None, "broken"
        front, back = cand.fields[0] or "", cand.fields[1] or ""
        q_html = P.clean_html(_PH.sub("", front), media)
        text = P.plain(q_html)
        if not _has_word(text):
            if not media:
                return None, "audio_only" if "[sound:" in front else "picture_only"
            q_html = _PROMPT_PIC + q_html   # a picture alone asks "what is this?"
        answer = cz._short(cz._plain(back)).strip()
        if not _has_word(answer):
            return None, "picture_answer"
        q_pics = len(media)
        # the reveal: the question again with its answer under it (the back's own extras stay on the card)
        full = q_html + '<p class="claimline"><span class="ans">' + _html.escape(answer, quote=False) + "</span></p>"
        cls = classify(answer, basic=True)
        kind = "pick" if cls == "long" else cls
        target, key, hint = answer, False, ""
        if len(_PH.sub("", text)) > MAX_QUESTION_TEXT:
            if len(_PH.sub("", text)) > MAX_BASIC_TEXT:
                plain = P.plain(q_html)   # a vignette: its end (where the question is) is kept
                q_html = _html.escape("… " + plain[-(MAX_BASIC_TEXT - 2):].lstrip(), quote=False)
                media, q_pics = [], 0
                full = q_html + '<p class="claimline"><span class="ans">' + _html.escape(answer, quote=False) + "</span></p>"
            long_ = True
            text = P.plain(q_html)
    q_html = mask_html(q_html, target if kind == "type" else answer)
    if multi:
        for part in answer.split(", "):
            q_html = mask_html(q_html, part)
    pre = q_html.replace(_CTX_OPEN, '<span class="ctx">').replace(_CTX_CLOSE, "</span>")
    q_html = pre.replace(_BLANK_PH, _blank(target if not multi else parts[0], hint))
    q = Question(cid=cand.cid, nid=cand.nid, notetype=cand.notetype, kind=kind, key_term=key, html=q_html,
                 hint=hint, q_pics=q_pics, media=media, full=full, answer=answer, target=target,
                 keys=key_words(answer) if kind == "words" else [], pre=pre, multi=multi, long=long_)
    return q, ""


# ====================================================================== distractors for Pick one
def answer_kind(ans: str) -> str:
    """number, list, name or text."""
    if re.search(r"\d", ans):
        return "number"
    if len([p for p in re.split(r"[,;]", ans) if p.strip()]) >= 3:
        return "list"
    ws = [w for w in _WORDS.findall(ans) if any(ch.isalpha() for ch in w)]
    if ws and sum(1 for w in ws if w[:1].isupper()) * 2 > len(ws):
        return "name"
    return "text"


class _PoolItem:
    __slots__ = ("nid", "text", "n", "c", "keys", "kind", "words", "chars", "notetype", "far")

    def __init__(self, nid: int, text: str, notetype: str, far: bool = False) -> None:
        self.nid, self.text, self.notetype, self.far = nid, text, notetype, far
        self.n = norm(text)
        self.c = self.n.replace(" ", "")
        self.keys = set(key_words(text))
        self.kind = answer_kind(text)
        self.words = max(1, len(self.n.split()))
        self.chars = max(1, len(text))


def option_text(s: str, limit: int = 160) -> str:
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    if len(s) <= limit:
        return s
    cut = s[:limit - 1]
    if " " in cut[limit // 2:]:
        cut = cut[:cut.rfind(" ")]
    return cut.rstrip(" ,;:.") + "…"


def distractors(q: Question, pool: list, rng: random.Random, want: int = 3) -> list:
    """Up to 3 other answers: the same deck's first, then other decks' (pool items marked far); within each,
    the same kind first, then the closest length, then the same note type. Never the answer, never the same
    note, never too alike."""
    me = _PoolItem(q.nid, q.answer, q.notetype)
    picks: list = []
    ranked = []
    for it in pool:
        if it.nid == q.nid or not it.c or it.n == me.n or it.c in me.c or me.c in it.c:
            continue
        if me.keys and len(me.keys & it.keys) / len(me.keys) > 0.6:
            continue
        wr, cr = it.words / me.words, it.chars / me.chars
        if not (0.6 <= wr <= 1.6 and 0.5 <= cr <= 2.0):
            continue
        ranked.append(((0 if it.kind == me.kind else 1, 1 if it.far else 0, abs(math.log(cr)),
                        0 if it.notetype == q.notetype else 1, rng.random()), it))
    ranked.sort(key=lambda x: x[0])
    seen = {me.n}
    for _k, it in ranked:
        if it.n in seen or any(it.c in p.c or p.c in it.c for p in picks):
            continue
        seen.add(it.n)
        picks.append(it)
        if len(picks) >= want:
            break
    return [p.text for p in picks]


# ====================================================================== choosing the cards
def doc_freq(cands) -> Counter:
    """In how many notes each lowercase word appears (for key terms: rare in this deck is specific)."""
    seen_nids: set = set()
    out: Counter = Counter()
    for c in cands:
        if c.nid in seen_nids:
            continue
        seen_nids.add(c.nid)
        text = _cz()._plain(" ".join(c.fields)).lower()
        out.update(set(_WORDS.findall(text)))
    return out


class Vocabulary(frozenset):
    """The real-word guard's words (the English list and the deck's own), carrying the English list alone as
    .english: the deck's words have its eponyms in them ("cushing"), and a name must not count as an ordinary
    word ("Cushing" is enough for "Cushing syndrome"). None without a word list: every capitalised word would
    look like a name ("Kidney" for "Kidney disease"), so the whole set decides then."""

    english = None


def vocabulary(dictionary, docfreq) -> frozenset:
    """The real-word guard's words: the English list and the deck's own (a Vocabulary)."""
    out = Vocabulary(frozenset(dictionary or ()) | frozenset(docfreq or ()))
    out.english = frozenset(dictionary) if dictionary else None
    return out


def english_of(known, english=None):
    """The English word list for telling names from words: `english` when given, else known's own (a
    Vocabulary), else None (party_answers then uses `known`)."""
    if english is not None:
        return english
    return getattr(known, "english", None)


def as_pick(q: Question, ds: list, rng: random.Random) -> Question:
    """Pick one: the answer and its distractors, shuffled."""
    opts = [option_text(q.answer)] + [option_text(d) for d in ds]
    idx = list(range(len(opts)))
    rng.shuffle(idx)
    return q.copy(kind="pick", choices=[opts[i] for i in idx], right=idx.index(0), keys=[])


def as_tf(q: Question, claim: str, truth: bool) -> Question:
    """True or false: the card with a claimed answer in its blank (or under its question)."""
    c = _html.escape(option_text(claim, 140), quote=False)
    if q.pre and q.pre.count(_BLANK_PH) == 1:
        html = q.pre.replace(_BLANK_PH, f'<span class="claim">{c}</span>')
    else:
        html = q.html + f'<p class="claimline"><span class="claim">{c}</span></p>'
    return q.copy(kind="tf", html=html, choices=["True", "False"], right=0 if truth else 1, claim=option_text(claim, 140),
                  truth=truth, keys=[])


def _forms(q: Question, ds: list) -> list:
    """The ways a card can be asked: "typed" (its own typed kind), "pick" (3 distractors), "tf" (1)."""
    out = []
    if q.kind in TYPED:
        out.append("typed")
    if not q.key_term and not q.multi:
        if len(ds) >= 3:
            out.append("pick")
        if ds and len(q.answer) <= 140:
            out.append("tf")
    return out


def pick(cands, rounds: int, seed=None, avoid=frozenset(), dictionary=frozenset(), docfreq=None,
         max_scan: int = MAX_SCAN, outside=()) -> tuple:
    """(questions, report). Recent cards first, then the rest, then cards played earlier this party; one card
    per note while there are enough, then a note's other cards; a mix of Pick one, True or false and typed
    questions (MIX), never 3 of a kind in a row when it can be helped. A deck with fewer cards than rounds
    asks its cards again, each time a different way (at most FORMS_PER_CARD times), spread apart.
    outside: Candidates from other decks, for distractors only.
    report = {usable (cards that work), wanted, rounds, repeats, skipped: {reason: count}}."""
    rng = random.Random(seed)
    cands = list(cands)[:max_scan]
    docfreq = doc_freq(cands) if docfreq is None else docfreq
    avoid = set(avoid or ())
    recent = [c for c in cands if c.recent and c.cid not in avoid]
    rest = [c for c in cands if not c.recent and c.cid not in avoid]
    old = [c for c in cands if c.cid in avoid]
    for part in (recent, rest, old):
        rng.shuffle(part)
    order = recent + rest + old
    pool = []
    pool_nids: set = set()
    for c in order:
        if c.nid in pool_nids:
            continue
        a = answer_of(c)
        if a:
            pool_nids.add(c.nid)
            pool.append(_PoolItem(c.nid, a, c.notetype))
    seen_far: set = set()
    for c in outside or ():
        if c.nid in pool_nids or c.nid in seen_far:
            continue
        a = answer_of(c)
        if a:
            seen_far.add(c.nid)
            pool.append(_PoolItem(c.nid, a, c.notetype, far=True))
    skipped = {k: 0 for k in SKIPS}
    firsts: list = []
    siblings: list = []
    nids: set = set()
    enough = rounds + rounds // 2 + 6
    for c in order:
        if len(firsts) >= enough:
            break
        q, why = make_question(c, dictionary, docfreq)
        if q is None:
            skipped[why] = skipped.get(why, 0) + 1
            continue
        if c.nid in nids:
            siblings.append(q)
        else:
            nids.add(c.nid)
            firsts.append(q)
    ds_of: dict = {}

    def forms_of(q: Question) -> list:
        if q.cid not in ds_of:
            ds_of[q.cid] = distractors(q, pool, rng) if not q.key_term and not q.multi else []
        return _forms(q, ds_of[q.cid])

    bases = [q for q in firsts + siblings if forms_of(q)]
    skipped["no_distractors"] += len(firsts) + len(siblings) - len(bases)
    usable = len(bases)
    slots = []
    for k in range(FORMS_PER_CARD):
        if len(slots) >= rounds:
            break
        for q in (bases if k == 0 else rng.sample(bases, len(bases))):
            if len(slots) >= rounds:
                break
            if k == 0 or len(forms_of(q)) > k:
                slots.append((q, k))
    out: list = []
    used_forms: dict = {}
    counts = {"pick": 0, "tf": 0, "typed": 0}
    kinds: list = []
    for i, (q, k) in enumerate(slots):
        avail = [f for f in forms_of(q) if f not in used_forms.get(q.cid, ())]
        if not avail:
            continue
        total = len(out) + 1

        def want(f: str) -> float:
            kind = q.kind if f == "typed" else f
            w = MIX[f] * total - counts[f]
            if len(kinds) >= 2 and kinds[-1] == kinds[-2] == kind:
                w -= 5
            elif kinds and kinds[-1] == kind:
                w -= 0.3
            return w + rng.random() * 0.01
        f = max(avail, key=want)
        used_forms.setdefault(q.cid, set()).add(f)
        counts[f] += 1
        ds = ds_of.get(q.cid) or []
        if f == "pick":
            nq = as_pick(q, ds[:3], rng)
        elif f == "tf":
            truth = rng.random() < 0.5
            nq = as_tf(q, q.answer if truth else rng.choice(ds), truth)
        else:
            nq = q.copy()
        nq.repeat = k > 0
        kinds.append(nq.kind)
        out.append(nq)
    repeats = sum(1 for q in out if q.repeat)
    return out, {"usable": usable, "wanted": rounds, "rounds": len(out), "repeats": repeats, "skipped": skipped}


def race_rounds(mode: str, cands, rounds: int, rng: random.Random, avoid=frozenset(), game: str = "mix") -> tuple:
    """(questions, report) for Clozle race, Match race, Arcade battle and Snake arena (see party_games).
    A deck with fewer words than rounds plays fewer; Match's pairs come back on later boards."""
    avoid = set(avoid or ())
    cands = sorted(cands, key=lambda c: c.cid in avoid)   # (cards played earlier this party last; stable)
    out: list = []
    usable = 0
    if mode == "clozle":
        words = PG.clozle_words(cands, _cz(), P)
        usable = len(words)
        for w in words[:rounds]:
            out.append(Question(cid=w["cid"], nid=w["nid"], kind="clozle", word=w["w"], target=w["w"].lower(),
                                answer=w["w"].lower(), html=PG.clue_html(w["clue"], w["w"], False),
                                full=PG.clue_html(w["clue"], w["w"], True), q_pics=0, media=[], keys=[]))
    elif mode == "match":
        pairs = PG.match_pairs(cands, _cz(), P, norm)
        usable = len(pairs)
        for board in PG.match_rounds(pairs, rounds, rng):
            out.append(Question(cid=board[0][2], nid=board[0][3], cids=[b[2] for b in board], kind="match", pairs=board,
                                tiles=PG.match_board(board, rng), html="", full="", answer="", target="", q_pics=0,
                                media=[], keys=[]))
    elif mode in ("arcade", "arena"):
        games = list(PG.ARCADE_GAMES)
        rng.shuffle(games)
        for i in range(rounds):
            g = (games[i % len(games)] if game == "mix" else game) if mode == "arcade" else "snake"
            out.append(Question(kind=mode, game=g, seed=rng.randrange(1, 1 << 30), html="", full="", answer="", target="",
                                q_pics=0, media=[], keys=[]))
        usable = len(out)
    uses = sum(len(q.pairs or ()) for q in out) if mode == "match" else len(out)
    return out, {"usable": usable, "wanted": rounds, "rounds": len(out), "repeats": max(0, uses - usable), "skipped": {}}


# ====================================================================== scoring
def _round10(x: float) -> int:
    return int(math.floor(x / 10.0 + 0.5)) * 10


def speed(t: float, limit: float, kind: str) -> float:
    g = FREE.get(kind, 2.0)
    if limit <= g:
        return 1.0
    return max(0.0, min(1.0, 1.0 - (t - g) / (limit - g)))


def score(credit: float, t: float, limit: float, kind: str) -> int:
    """600 to 1,000 for a right answer (faster is more), scaled by partial credit, to the nearest 10."""
    if credit <= 0:
        return 0
    return _round10(credit * (600 + 400 * speed(t, limit, kind)))


def streak_bonus(streak: int) -> int:
    if streak < 3:
        return 0
    return {3: 100, 4: 200}.get(streak, 300)


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        return f"{n}th"
    return f"{n}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th') }"


def rank_rows(rows: list) -> list:
    """rows: dicts with score, right (full-credit answers), rtime (their total time), order (joined).
    Sorted for display, each with "rank": equal scores share a rank (1, 1, 3)."""
    s = sorted(rows, key=lambda r: (-r["score"], -r.get("right", 0), r.get("rtime", 0.0), r.get("order", 0)))
    out = []
    for i, r in enumerate(s):
        r = dict(r)
        r["rank"] = out[-1]["rank"] if i and r["score"] == out[-1]["score"] else i + 1
        out.append(r)
    return out


def podium(ranked: list) -> tuple:
    """([step 1 rows, step 2 rows, step 3 rows], rest): everyone stands on the step of their place, counted the way
    the board and the phones count it (rank_rows): after a tie for 1st, step 2 stays empty and 3rd place stands
    on step 3."""
    steps: list = [[], [], []]
    rest: list = []
    for r in ranked:
        rank = r.get("rank", 99)
        if 1 <= rank <= 3:
            steps[rank - 1].append(r)
        else:
            rest.append(r)
    return steps, rest


# ====================================================================== nicknames
RESERVED = ("host", "lumen", "anki", "admin", "moderator", "everyone", "nobody")
_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"})
_NAME_PUNCT = ".-_'"
NAME_ERRORS = {"empty": "Type a name", "long": "16 characters at most", "chars": "Use letters, numbers and spaces",
               "taken": "Someone already has that name", "blocked": "Pick another name"}

# Slurs and strong profanity, as SHA-256 of their folded form (see fold()), so this file isn't a list of slurs
# to read. "s": also blocked inside a longer name; "w": only as the whole name. Written for Lumen.
BLOCKED = {
    "01cccf00c85370364854bc6155432a5f2aee570e80313fb85c1fc5f70b7aa22c": "w",
    "0508a634445d401652d06013cdcc95183ab78c58e406cfec6dc58a395958ef2b": "w",
    "06a1d8bf7fc210de23d9540ab35744ae9db310afa0afbabe9529333e175a850f": "s",
    "11cf8376a1575fdcbe1c9f16d01460a2d98623c91c44d82dc72da03379849f0e": "w",
    "12e6274e4309293e2d480272b49a6c7c73a6a6b22678ba226b533c67006c17d1": "w",
    "13a465fc6616da8d2afacaf00a8276aa841662820f9337de127f815ee71cc55d": "w",
    "14a40534ce45bcf4a072554d42d1758fb42cf954e151693dd2381701d934e126": "s",
    "158869a97379229b7681efae9d7f9c9214134e836d649ba53477c0c111414d59": "s",
    "17bde8b4064612e266eaa1b5b1dfa054d1e6dd263f66b392159006d2c9a8ae8a": "w",
    "22fc75e65a0e9d34324092a7c6a8dba961853294abca4e5914e60c550f48e0c2": "s",
    "2a6937d721b14cdd7331c1ad1caf6a3cfa37a266650807101d44cdcd0acb132f": "w",
    "2f5f6ce5ae30b54aa5d7ced1ba566982bab34ba2814a51ce1865d2c2d8815cd4": "s",
    "31506a8448a761a448a08aa69d9116ea8a6cb1c6b3f4244b3043051f69c9cc3c": "s",
    "333f7618092958c75b8c5af6f1ec77b42803922a0fc6ff1570a8af3a3aab3b4a": "s",
    "362234c02fd606c43f7d5411590962016ec17372cd17c089bc85d8aeade6bb50": "w",
    "3b1e0d7c5dd45583867e897943e37a940a7e7321022317dd3deea01963ee365e": "w",
    "45fb7c3b72b6856c19294af27110b364b22177ebbae8d7b686378a3daeac678b": "w",
    "517ae3f73216da641d8d3187ca354fec7ffae8fd5f41feb40b3395fb40cb4bef": "w",
    "522788b65f01ccc096a0e2f1147aeca5f4052ddd88059f3ec367ef14ae9f2183": "w",
    "566f532d486c947709d3d0e6b7575af8380248db66dada211d58eb00ad585297": "w",
    "594810adcbee20bd1d6f8e4cee51efdf1a235691e9d08fe96ce944d7fde34fd6": "w",
    "59cc3cb8a42973019cddacdee59e0aa7746ba6c203af78cefb453cb3a1b6610d": "w",
    "63bd9333b1a0b11da8d0b206c4b86cd2a5be63fb5e7b59cc5ac7131f3a257489": "s",
    "6556c1a58444e10f074e59b510fc392d61dd39d04227671272a61617dcecc094": "s",
    "6843ca0984504b23cb440d975015b12cfb3d02d7d7d4ea9900d623dd2ff2875c": "w",
    "6ac3c336e4094835293a3fed8a4b5fedde1b5e2626d9838fed50693bba00af0e": "w",
    "7265d7f970ab526a77f431c1415d6ad4d701842b3c5a69a7faf3c951b7472a36": "s",
    "77d1228a9f021466f4ee061abbfe704332a34e89b754afad2c05397285b16997": "w",
    "796e43a5a8cdb73b92b5f59eb50610cea3efa8ce229cd7f0557983091b2b4552": "w",
    "7c4a5c242b72a23d999bb2801c6544a368f49a3ab869ef578e171079b44a9ad8": "s",
    "81bd7600035dacf4d812583103cdc75e9ccd84228dcba847f2898a3c374e7209": "w",
    "85fc17f7069acd39a5c636cd0a6530651096128da447959f5e250824857dc559": "w",
    "886d51e97ad7931d0d2af8439ca6d9e4887e3c2b469ed247cbd68ceb3649ccde": "w",
    "8a2496b950a93110c9af3bee5ee9e600a578574b09d0ceb7104745db0c22e0dd": "w",
    "8c5c04391361cbf4afd74c5ed8101ea4af881c4ee3b3df1d5b3716a19b1a834d": "w",
    "94a2b576a9f577e9a44f8df953328c8fe5caaa973be11c33276faaeeb6b297ce": "w",
    "98b52c4b6b7d1f48e7477a5ccc10955dd195d0ac5a38c8281bfeb08762634909": "w",
    "9915ba2d822280f22c283df4e76584a40e0119fc58f73c5f84d4fdb04d04fa6f": "w",
    "9ae315a94e428a7ee3b5e48adae6541965d93b86acf10ffa1c45b93b6fe577b4": "s",
    "a76d588d0047e3b043406060ba6170e2313f46f15a084d680464f881f1efeeb9": "w",
    "ae8987487e1fb5d6ef8d1b650f28e879fae719844d26db62e6c3d917cf51ab06": "s",
    "b1106bd2a8594910c2e8e1c5b0e8cc948694f0fdc5235bfbbc41f5ec3e04d25e": "w",
    "b262cd219f7d412268d5db14d28e382bfbdd93efa4ac40a9a5127782a3048fcc": "s",
    "b27c1d7f1e7ff7b34e25ac2db5dc5f2fd75b6f0dfa83622e15122a3d78b24b11": "w",
    "b81c922678e46b0bf233d07a1d5f70b66efc8323c7dc7c25faf8331b4c3b0d03": "w",
    "bb0689e399cca9d90283112d73aa6c899953c4c3cbd39a3c087b63de39f304aa": "w",
    "bb61ef40814ce34c1edf0edb609854be9793198a8f60b67d9fb26643c32281d3": "s",
    "bcd1642bca163da3c9d2903abf3663a79fe3295dd31a8e5b12705c6bd62611db": "s",
    "bdb1cc258d6976aafd3a0c3399dfff42a486e63a6948d8bc2e10e7c36fab7611": "s",
    "c2c3b68b48832afd9a4dbdd474c1b6c81c8baecdb71446f9947dac72dd0fe93d": "w",
    "c3de533e9b7fe63b79f648687a30d2861edd92fe7c3cd1f2c485e0a605367624": "w",
    "d75a838dc758ba17f28bd8dbac605cb70c35465263d5733164521de2f7ef7926": "s",
    "db775d1df73f2886f1bc2efb3573dff3ea0ed075aa18974cbbc361d941bd8cd0": "w",
    "dd92623b0a4b255f87cc4aaee7990ee182d91db49189df6229ce65b5e9d960da": "w",
    "e512a05583448f44790783f986b1f36925c8cfc42338ca0e1caa637755bd15ae": "w",
    "eef3bd091670c3447022d619c06ad15de96da72b5a66f28bb8b75d1b1c12a05f": "s",
    "f01abade17b3337e1bf386075c8bd46c34884867b218aac8841eaff8010d12c1": "w",
    "f6952d6eef555ddd87aca66e56b91530222d6e318414816f3ba7cf5bf694bf0f": "w",
    "f79637f1501ad98c7a4b56522bb64d454823d87fc777e207265bdd01c1ec29fb": "s",
    "f9d0d9b18ae9033a5ea36df19bf279b059e887a9ae785db81117bceaecc95933": "w",
    "fd70ad909b94deb27b460692084d9f2b1dbc9df3c6bcfd3caee571e707031e3f": "s",
}
BLOCKED_SUB_LENGTHS = (5, 6, 7, 8, 9, 10, 11, 12)


def light_fold(s: str) -> str:
    """For telling names apart: case, accents, spaces and punctuation don't count ("Sam", "s.a.m")."""
    s = _accents_off(unicodedata.normalize("NFKC", s).casefold())
    return "".join(ch for ch in s if ch.isalnum())


def fold(s: str) -> str:
    """For the blocklist and reserved names: light_fold, leetspeak read as letters, repeats collapsed."""
    s = _accents_off(unicodedata.normalize("NFKC", s).casefold()).translate(_LEET)
    s = "".join(ch for ch in s if ch.isalnum())
    return re.sub(r"(.)\1+", r"\1", s)


def _h(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def make_blocklist(words: dict) -> tuple:
    """For tests: {"word": "s" | "w"} -> (hashes, substring lengths), the form BLOCKED takes."""
    hashes = {}
    lengths = set()
    for w, mode in words.items():
        f = fold(w)
        hashes[_h(f)] = mode
        if mode == "s" and len(f) >= 5:
            lengths.add(len(f))
    return hashes, tuple(sorted(lengths))


def is_blocked(name: str, blocked=None) -> bool:
    """The name, folded, is a blocked word, or holds one of the "s" words (5+ letters) inside it."""
    hashes, lengths = blocked if blocked is not None else (BLOCKED, BLOCKED_SUB_LENGTHS)
    f = fold(name)
    if not f:
        return False
    if _h(f) in hashes:
        return True
    for n in lengths:
        for i in range(0, len(f) - n + 1):
            if hashes.get(_h(f[i:i + n])) == "s":
                return True
    return False


# letters and marks that draw nothing (Hangul fillers, Khmer inherent vowels): a name of them looks blank
_BLANK_LETTERS = frozenset("\u115f\u1160\u3164\uffa0\u17b4\u17b5")


def clean_name(raw, taken=(), blocked=None) -> tuple:
    """(name, "") or ("", error text). taken: light_fold()s of the names already in the room."""
    s = unicodedata.normalize("NFKC", str(raw or ""))
    s = s.replace("’", "'").replace("ʼ", "'")
    s = "".join(ch for ch in s if (unicodedata.category(ch) not in ("Cc", "Cf", "Co", "Cs", "Cn") or ch in " \t\n")
                and ch not in _BLANK_LETTERS)
    s = re.sub(r"\s+", " ", s).strip()
    if not s:
        return "", NAME_ERRORS["empty"]
    marks = 0
    prev_letter = False
    for ch in unicodedata.normalize("NFD", s):   # (marks counted on the decomposed form: "Zoë" is e + 1 mark)
        cat = unicodedata.category(ch)
        if cat.startswith("L"):
            prev_letter, marks = True, 0
        elif cat.startswith("M"):
            marks += 1
            if not prev_letter or marks > 2:
                return "", NAME_ERRORS["chars"]
        elif cat == "Nd" or ch in _NAME_PUNCT:
            prev_letter, marks = False, 0
        elif ch == " ":
            prev_letter, marks = False, 0
        else:
            return "", NAME_ERRORS["chars"]
    if "  " in s:
        return "", NAME_ERRORS["chars"]
    if len(s) > NAME_MAX:
        return "", NAME_ERRORS["long"]
    if not any(unicodedata.category(ch).startswith(("L", "N")) for ch in s):
        return "", NAME_ERRORS["empty"]
    f = fold(s)
    if f in RESERVED or light_fold(s) in RESERVED:
        return "", NAME_ERRORS["blocked"]
    if is_blocked(s, blocked):
        return "", NAME_ERRORS["blocked"]
    if light_fold(s) in set(taken or ()):
        return "", NAME_ERRORS["taken"]
    return s, ""


# ====================================================================== the game
_IN = "in"
_PLAYING = ("ready", "open", "closed", "reveal")


class Player:
    __slots__ = ("pid", "th", "device", "name", "avatar", "order", "seen", "polls", "status", "hist", "score",
                 "streak", "right", "rtime", "prev_rank", "addr")

    def __init__(self, pid: str, th: str, device: str, name: str, avatar: str, order: int, now: float,
                 status: str, addr: str = "") -> None:
        self.pid, self.th, self.device, self.name, self.avatar, self.order = pid, th, device, name, avatar, order
        self.seen, self.polls, self.status, self.addr = now, 0, status, addr
        self.hist: list = []
        self.score = self.streak = self.right = 0
        self.rtime = 0.0
        self.prev_rank = 0


def token_hash(token: str) -> str:
    return hashlib.sha256(str(token or "").encode("utf-8")).hexdigest()


MAX_MARKS = 3   # combining marks in a row (real scripts need at most this; "Zalgo" text stacks dozens)


def _clean_text(s: str) -> str:
    out, marks = [], 0
    for ch in unicodedata.normalize("NFC", str(s)):
        cat = unicodedata.category(ch)
        if ch != " " and (ord(ch) < 32 or cat in ("Cc", "Cf")):
            continue
        marks = marks + 1 if cat.startswith("M") else 0
        if marks <= MAX_MARKS:
            out.append(ch)
    return re.sub(r"\s+", " ", "".join(out)).strip()[:MAX_ANSWER]


class Game:
    """Players, phases, timing and scores for one party. Every method takes the lock, is short, and
    never raises on bad input. Phases: lobby -> preparing -> ready -> open -> closed -> reveal ->
    (ready | final); final -> lobby (Play again); any -> ended.

    Long polls wait on a Condition per player (all sharing the lock): a change everyone sees (`_bump`)
    wakes every phone; a player's own change (`_bump_one`) wakes only that phone. `hver` goes up on any
    change the host screen shows, so the Party window can redraw when it moves."""

    def __init__(self, seed=None, clock=time.monotonic, party: str = "", approve: bool = False) -> None:
        self.clock = clock
        self.rng = random.Random(seed)
        self.party = party or secrets.token_hex(6)
        self.lock = threading.RLock()
        self._conds: dict = {}
        self.n = int(time.time()) % 100000 * 1000   # a new party never repeats a recent one's numbers
        self.gseq = self.n
        self.pseq: dict = {}
        self.hver = 0
        self.kicks = 0
        self.phase = "lobby"
        self.players: dict = {}
        self.tokens: dict = {}
        self.blocked_devices: set = set()
        self.blocked_addrs: set = set()   # where removed players joined from (a private tab is a new device)
        self.removed_names: set = set()   # light_fold() of removed players' names: not taken again this party
        self.cap = MAX_PLAYERS            # the chosen game's player cap, while its cards are read (prepare)
        self.approve = bool(approve)
        self._order = 0
        self._qn = 0
        self.questions: list = []
        self.idx = -1
        self.pace = "normal"
        self.known: frozenset = frozenset()
        self.english = None         # the English word list alone (names vs words), from a Vocabulary
        self.ready_at = self.open_at = self.close_at = 0.0
        self.early = False
        self.answers: dict = {}     # pid -> what they sent for the current question, in the order received
        self.counted: dict = {}     # question index -> set of norm()'d answers the host counted
        self.played: set = set()    # cids played this party (Play again avoids them)
        self.away: frozenset = frozenset()
        self._qcache: dict = {}
        self.mode = "quiz"
        self.note = ""              # what the host is told about a thin deck (never phones)
        self.awarded: dict = {}     # question index -> answers a contest's vote made right ("t:<norm>", "c:<choice>")
        self.contests: dict = {}    # contest id -> its record (see contest())
        self.contested: dict = {}   # question index -> pids who used their one contest there
        self.votes_closed: set = set()   # question indexes where the host closed the votes (no new contests)
        self._cseq = 0
        self.best: dict = {}        # question index -> the round's best score (Arcade battle, Snake arena)
        self.arena = None           # party_games.Arena while a Snake arena round is on
        self._arena_seen: dict = {}

    # ------------------------------------------------ change notices
    def _cond(self, pid: str):
        c = self._conds.get(pid)
        if c is None:
            c = self._conds[pid] = threading.Condition(self.lock)
        return c

    def _bump(self) -> None:
        self.n += 1
        self.gseq = self.n
        self.hver += 1
        for c in self._conds.values():
            c.notify_all()

    def _bump_one(self, pid: str) -> None:
        self.n += 1
        self.pseq[pid] = self.n
        self.hver += 1
        self._cond(pid).notify_all()

    def seq_for(self, pid: str) -> int:
        with self.lock:
            return max(self.gseq, self.pseq.get(pid, 0))

    def kick(self) -> None:
        """Wake every waiting poll (the party is stopping)."""
        with self.lock:
            self.kicks += 1
            for c in self._conds.values():
                c.notify_all()

    def wait(self, pid: str, since, timeout: float) -> dict | None:
        """A long poll: the player's view (with "seq") at once when it moved past `since`, else when it
        changes, on a kick, or after `timeout` seconds. None when the token's player is gone."""
        end = time.monotonic() + max(0.0, timeout)
        with self.lock:
            kicks = self.kicks
            cond = self._cond(pid)
            while (since is not None and pid in self.players and self.seq_for(pid) == since
                   and self.kicks == kicks and self.phase != "ended"):
                left = end - time.monotonic()
                if left <= 0:
                    break
                cond.wait(left)
            return self.view_for(pid)

    # ------------------------------------------------ players
    def _now(self, now) -> float:
        return self.clock() if now is None else float(now)

    def _in(self) -> list:
        return [p for p in self.players.values() if p.status == _IN]

    def _pending(self) -> list:
        return [p for p in self.players.values() if p.status == "pending"]

    def _is_away(self, p: Player, now: float) -> bool:
        return p.polls <= 0 and now - p.seen > AWAY

    def locked(self) -> bool:
        return self.phase not in ("lobby", "preparing")

    def player_for_token(self, token) -> str | None:
        if not isinstance(token, str) or not 20 <= len(token) <= 64:
            return None
        with self.lock:
            return self.tokens.get(token_hash(token))

    def join(self, name, device: str, now=None, addr: str = "") -> dict:
        """{"ok": True, token, pid, name, avatar, pending} or {"ok": False, "why": started | ended | removed |
        full | name_taken | name_bad, "msg"?}. The room code was already checked by the server. addr: the phone's
        network address (a removed player's address can't join again, unless the host approves each player)."""
        with self.lock:
            now = self._now(now)
            if self.phase == "ended":
                return {"ok": False, "why": "ended"}
            if (device and device in self.blocked_devices) or (addr and addr in self.blocked_addrs and not self.approve):
                return {"ok": False, "why": "removed"}
            if self.locked():
                return {"ok": False, "why": "started"}
            again = [p for p in self.players.values() if device and p.device == device and p.status in (_IN, "pending")]
            others = [p for p in self.players.values() if p.status in (_IN, "pending") and p not in again]
            # (while the cards are read, the chosen game's cap: the big screen has room for that many boards)
            if len(others) >= (min(self.cap, MAX_PLAYERS) if self.phase == "preparing" else MAX_PLAYERS):
                return {"ok": False, "why": "full"}
            if self.approve and len([p for p in others if p.status == "pending"]) >= MAX_PENDING:
                return {"ok": False, "why": "full"}
            clean, err = clean_name(name, {light_fold(p.name) for p in others} | self.removed_names)
            if err:
                return {"ok": False, "why": "name_taken" if err == NAME_ERRORS["taken"] else "name_bad", "msg": err}
            for p in again:   # the same phone joining again (its page lost the token): the old seat goes
                self._drop(p.pid)
            pid = secrets.token_hex(4)
            while pid in self.players:
                pid = secrets.token_hex(4)
            token = secrets.token_urlsafe(32)
            used = {p.avatar for p in others}
            free = [a for a in AVATARS if a not in used] or list(AVATARS)
            self._order += 1
            p = Player(pid, token_hash(token), device, clean, self.rng.choice(free), self._order, now,
                       "pending" if self.approve else _IN, str(addr or ""))
            self.players[pid] = p
            self.tokens[p.th] = pid
            self._bump()
            return {"ok": True, "token": token, "pid": pid, "name": clean, "avatar": p.avatar,
                    "pending": p.status == "pending"}

    def _drop(self, pid: str) -> None:
        p = self.players.pop(pid, None)
        if p is not None:
            self.tokens.pop(p.th, None)
            self.answers.pop(pid, None)
            self._bump_one(pid)   # (its open polls wake and get None; the Condition lives on in them)
            self._conds.pop(pid, None)
            self.pseq.pop(pid, None)

    def set_approve(self, on: bool) -> None:
        with self.lock:
            self.approve = bool(on)
            self.hver += 1

    def approve_player(self, pid: str) -> bool:
        with self.lock:
            p = self.players.get(pid)
            if p is None or p.status != "pending":
                return False
            if self.locked() or len(self._in()) >= (min(self.cap, MAX_PLAYERS) if self.phase == "preparing" else MAX_PLAYERS):
                return False
            p.status = _IN
            self._bump_one(pid)
            self._bump()
            return True

    def deny(self, pid: str) -> bool:
        with self.lock:
            p = self.players.get(pid)
            if p is None or p.status != "pending":
                return False
            p.status = "denied"
            self._bump_one(pid)
            return True

    def remove(self, pid: str) -> bool:
        """The host removes someone: their phone shows it, they can't answer, and for the rest of the party
        that phone, its network address (a private tab is a new device) and its name can't join again."""
        with self.lock:
            p = self.players.get(pid)
            if p is None or p.status not in (_IN, "pending", "left"):
                return False
            p.status = "removed"
            if p.device:
                self.blocked_devices.add(p.device)
            if p.addr:
                self.blocked_addrs.add(p.addr)
            self.removed_names.add(light_fold(p.name))
            self.answers.pop(pid, None)
            self._bump_one(pid)
            self._bump()
            return True

    def leave(self, pid: str) -> bool:
        with self.lock:
            p = self.players.get(pid)
            if p is None:
                return False
            if not self.locked():
                self._drop(pid)
            elif p.status in (_IN, "pending"):
                p.status = "left"
                self.answers.pop(pid, None)
                self._bump_one(pid)
            else:
                return False   # already left, removed or late: nothing changed, so no phone is woken
            self._bump()
            return True

    def begin_poll(self, pid: str, limit: int = 2, now=None) -> bool:
        with self.lock:
            p = self.players.get(pid)
            if p is None or p.polls >= limit:
                return False
            p.polls += 1
            p.seen = self._now(now)
            return True

    def end_poll(self, pid: str, now=None) -> None:
        with self.lock:
            p = self.players.get(pid)
            if p is not None:
                p.polls = max(0, p.polls - 1)
                p.seen = self._now(now)

    def touch(self, pid: str, now=None) -> None:
        with self.lock:
            p = self.players.get(pid)
            if p is not None:
                p.seen = self._now(now)

    # ------------------------------------------------ the game
    def prepare(self, cap: int = MAX_PLAYERS) -> bool:
        """Start pressed: cards are being read (phones still see the lobby, people can still join, up to the
        chosen game's cap). False when there are already more players than the cap."""
        with self.lock:
            if self.phase != "lobby" or len(self._in()) > cap:
                return False
            self.cap = cap
            self.phase = "preparing"
            self.hver += 1
            return True

    def unprepare(self) -> bool:
        with self.lock:
            if self.phase != "preparing":
                return False
            self.phase = "lobby"
            self.hver += 1
            return True

    def start(self, questions: list, pace: str = "normal", known=frozenset(), now=None, mode: str = "quiz",
              note: str = "") -> bool:
        """Lock the room and show the first question's Get ready. Pending players are told it started."""
        with self.lock:
            if self.phase not in ("lobby", "preparing") or not questions or not self._in():
                return False
            now = self._now(now)
            self.pace = pace if pace in TIMES else "normal"
            self.mode = mode if mode in PG.MODES else "quiz"
            self.note = str(note or "")
            self.known = frozenset(known or ())
            self.english = english_of(known)
            self.questions = list(questions)
            for q in self.questions:
                self._qn += 1
                q.qid = self._qn
            self.counted, self.awarded, self.contests, self.contested, self.best = {}, {}, {}, {}, {}
            self.votes_closed = set()
            self._qcache = {}
            for p in list(self.players.values()):
                if p.status == "pending":
                    p.status = "late"
                    self._bump_one(p.pid)
                p.hist = [None] * len(self.questions)
                p.score = p.streak = p.right = 0
                p.rtime = 0.0
                p.prev_rank = 1
            self.idx = 0
            self._arm(now)
            self._bump()
            return True

    def limit(self, q: Question | None = None) -> int:
        q = q or self.current()
        return TIMES[self.pace].get(q.kind, 20) if q is not None else 0

    def current(self) -> Question | None:
        return self.questions[self.idx] if 0 <= self.idx < len(self.questions) else None

    def _arm(self, now: float) -> None:
        q = self.current()
        self.answers = {}
        self.early = False
        self.ready_at = now
        self.open_at = now + READY
        self.close_at = self.open_at + self.limit(q)
        self.phase = "ready"
        self.played.update(c for c in (q.cids or [q.cid]) if c is not None)
        self.arena = None
        self._arena_seen = {}
        if q.kind == "arena":   # the snakes are placed for Get ready; they move once it opens
            self.arena = PG.Arena([p.pid for p in sorted(self._in(), key=lambda x: x.order)], q.seed, self.open_at)

    def _done(self, pid: str) -> bool:
        """This player has nothing left to do in the open round."""
        q = self.current()
        rec = self.answers.get(pid)
        if q is None:
            return False
        if q.kind in ("clozle", "match"):
            return bool(rec and rec.get("done"))
        if q.kind in ("arcade", "arena"):
            return False   # (a timed round: it runs to the end)
        return rec is not None

    def tick(self, now=None) -> bool:
        """Move the clock on: ready -> open -> closed -> reveal, the early close, who's away, the arena, the
        contests' votes. True when anything the host or phones see changed."""
        with self.lock:
            now = self._now(now)
            h0 = self.hver
            away = frozenset(p.pid for p in self._in() if self._is_away(p, now))
            if away != self.away:
                self.away = away
                self.hver += 1
            for _ in range(4):
                if self.phase == "ready" and now >= self.open_at:
                    self.phase = "open"
                    self._bump()
                elif self.phase == "open":
                    if self.arena is not None:
                        self._arena_tick(min(now, self.close_at))
                    present = [p for p in self._in() if p.pid not in self.away]
                    if not self.early and present and all(self._done(p.pid) for p in present):
                        self.early = True
                        self.close_at = min(self.close_at, now + EARLY)
                        self._bump()
                    if now >= self.close_at:
                        self.phase = "closed"
                        self._bump()
                    else:
                        break
                elif self.phase == "closed" and now >= self.close_at + SETTLE:
                    self._reveal()
                    self.phase = "reveal"
                    self._bump()
                else:
                    break
            if self.phase == "reveal":
                for c in list(self.contests.values()):
                    if c["state"] == "open" and now >= c["ends"]:
                        self._resolve(c)
            return self.hver != h0

    def _arena_tick(self, now: float) -> None:
        if not self.arena.advance(now):
            return
        self.hver += 1
        for pid, s in self.arena.snakes.items():   # a phone wakes only when its own snake's story changes
            sig = (s.alive, len(s.body), s.score)
            if self._arena_seen.get(pid) != sig:
                self._arena_seen[pid] = sig
                if pid in self.players:
                    self._bump_one(pid)

    # ------------------------------------------------ what a phone sends
    def answer(self, pid: str, qid, payload, now=None) -> dict:
        """{"ok": True, ...} or {"ok": False, "why": closed | already | bad | gone | word | wait | done}. One
        answer per question; the races take several moves (guesses, pairs, scores, turns)."""
        with self.lock:
            now = self._now(now)
            p = self.players.get(pid)
            if p is None or p.status != _IN:
                return {"ok": False, "why": "gone"}
            q = self.current()
            if q is None or self.phase not in ("ready", "open", "closed") or qid != q.qid:
                return {"ok": False, "why": "closed"}
            if not self.open_at <= now <= self.close_at + GRACE:
                return {"ok": False, "why": "closed"}
            if not isinstance(payload, dict):
                return {"ok": False, "why": "bad"}
            p.seen = now
            if q.kind in RACES:
                return {"clozle": self._guess, "match": self._pair, "arcade": self._score, "arena": self._turn}[q.kind](
                    p, q, payload, now)
            if pid in self.answers:
                return {"ok": False, "why": "already"}
            rec = {"t": min(now - self.open_at, float(self.limit(q))), "text": "", "norm": "", "choice": None}
            if q.kind in CHOICE:
                c = payload.get("choice")
                if isinstance(c, bool) or not isinstance(c, int) or not 0 <= c < len(q.choices or ()):
                    return {"ok": False, "why": "bad"}
                rec["choice"] = c
            else:
                t = payload.get("text")
                if not isinstance(t, str):
                    return {"ok": False, "why": "bad"}
                t = _clean_text(t)
                if not t:
                    return {"ok": False, "why": "bad"}
                rec["text"], rec["norm"] = t, norm(t)
            self.answers[pid] = rec
            self._bump_one(pid)
            if q.kind not in TYPED:
                return {"ok": True}
        # a typed answer is checked now, on the phone's own thread and outside the lock, so the reveal (on Anki's
        # main thread) only adds up points; if the reveal comes first, it checks the answer itself
        g = self._grade(q, rec)
        with self.lock:
            rec.setdefault("g0", g)
        return {"ok": True}

    def _rec(self, pid: str, now: float, **extra) -> dict:
        rec = self.answers.get(pid)
        if rec is None:
            rec = {"t": 0.0, "text": "", "norm": "", "choice": None, "done": False}
            rec.update(extra)
            self.answers[pid] = rec
        return rec

    def _guess(self, p: Player, q: Question, payload: dict, now: float) -> dict:
        g = payload.get("guess")
        if not isinstance(g, str) or len(g) > 20:
            return {"ok": False, "why": "bad"}
        rec = self._rec(p.pid, now, guesses=[], solved=False)
        if rec["done"]:
            return {"ok": False, "why": "done"}
        g = g.strip().upper()
        why = PG.clozle_word_ok(g, q.word, self.known)
        if why:
            return {"ok": False, "why": "word" if why == "word" else "bad"}
        marks = PG.clozle_marks(g, q.word)
        rec["guesses"].append([g, marks])
        rec["t"] = min(now - self.open_at, float(self.limit(q)))
        rec["text"], rec["norm"] = g, g.lower()
        if g == q.word.upper():
            rec["solved"] = rec["done"] = True
        elif len(rec["guesses"]) >= PG.TRIES:
            rec["done"] = True
        self._bump_one(p.pid)
        return {"ok": True, "marks": marks, "solved": rec["solved"], "left": PG.TRIES - len(rec["guesses"])}

    def _pair(self, p: Player, q: Question, payload: dict, now: float) -> dict:
        pr = payload.get("pair")
        if not isinstance(pr, list) or len(pr) != 2 or any(isinstance(x, bool) or not isinstance(x, int) for x in pr):
            return {"ok": False, "why": "bad"}
        tiles = {t["id"]: t for t in q.tiles or []}
        a, b = tiles.get(pr[0]), tiles.get(pr[1])
        if a is None or b is None or a["side"] == b["side"]:
            return {"ok": False, "why": "bad"}
        rec = self._rec(p.pid, now, found=[], misses=0, wait=0.0)
        if rec["done"]:
            return {"ok": False, "why": "done"}
        if a["id"] in rec["found"] or b["id"] in rec["found"]:
            return {"ok": False, "why": "bad"}
        if now < rec["wait"]:
            return {"ok": False, "why": "wait", "waitMs": int((rec["wait"] - now) * 1000)}
        total = len(q.pairs or ())
        rec["t"] = min(now - self.open_at, float(self.limit(q)))
        if a["pair"] == b["pair"]:
            rec["found"] += [a["id"], b["id"]]
            if len(rec["found"]) >= 2 * total:
                rec["done"] = True
            out = {"ok": True, "hit": True, "found": len(rec["found"]) // 2, "of": total, "done": rec["done"]}
        else:
            rec["misses"] += 1
            rec["wait"] = now + PG.MATCH_WAIT
            out = {"ok": True, "hit": False, "found": len(rec["found"]) // 2, "of": total, "waitMs": int(PG.MATCH_WAIT * 1000)}
        rec["text"] = f"{len(rec['found']) // 2}/{total}"
        self._bump_one(p.pid)
        return out

    def _score(self, p: Player, q: Question, payload: dict, now: float) -> dict:
        sc = payload.get("score")
        rec = self._rec(p.pid, now, score=0, runs=0)
        elapsed = min(now, self.close_at + GRACE) - self.open_at
        why = PG.check_score(q.game, sc, rec["score"], elapsed)
        if why:
            return {"ok": False, "why": "bad", "score": rec["score"]}
        runs = payload.get("runs")
        if isinstance(runs, int) and not isinstance(runs, bool) and 0 <= runs <= 999:
            rec["runs"] = max(rec["runs"], runs)
        if sc != rec["score"]:
            rec["score"] = sc
            rec["t"] = min(elapsed, float(self.limit(q)))
            rec["text"] = str(sc)
            self.hver += 1   # (the host's live board; other phones aren't woken for it)
        return {"ok": True, "score": rec["score"]}

    def _turn(self, p: Player, q: Question, payload: dict, now: float) -> dict:
        d = payload.get("dir")
        if not isinstance(d, str) or d not in PG.DIRS or self.arena is None:
            return {"ok": False, "why": "bad"}
        self._rec(p.pid, now)
        return {"ok": True, "turned": self.arena.turn(p.pid, d)}

    # ------------------------------------------------ the reveal and scores
    def _grade(self, q: Question, rec: dict) -> tuple:
        """(credit, matched, keys) before any Count it or contest."""
        if q.kind in CHOICE:
            return (1.0 if rec["choice"] == q.right else 0.0), None, None
        ctx = question_words(q.html or "")
        if q.kind == "words":
            m, k = grade_words(rec["text"], q.answer, self.known)
            if k:
                if m < k and close_enough(rec["text"], q.answer, self.known, self.english, ctx):
                    return 1.0, k, k
                return m / k, m, k
            return close_enough(rec["text"], q.answer, self.known, self.english, ctx), None, None
        return grade_typed(rec["text"], q.target, self.known, self.english, ctx)

    def _reveal(self) -> None:
        q = self.current()
        before = {r["pid"]: r["rank"] for r in self._ranked()}
        for p in self._in():
            p.prev_rank = before.get(p.pid, 1)
        if q.kind == "arena" and self.arena is not None:
            for pid, s in self.arena.snakes.items():
                rec = self.answers.get(pid)
                if rec is None and s.score <= 0:
                    continue
                rec = self._rec(pid, self.close_at)
                rec.update(score=s.score, t=float(self.limit(q)), text=str(s.score), food=s.food, kills=s.kills,
                           best=s.best)
        if q.kind in ("arcade", "arena"):
            self.best[self.idx] = max([r.get("score", 0) for r in self.answers.values()] + [0])
        order = list(self.answers)
        for p in self.players.values():
            if not p.hist or self.idx >= len(p.hist) or p.status not in (_IN, "left"):
                continue
            rec = self.answers.get(p.pid)
            if rec is None:
                p.hist[self.idx] = {"sent": False, "t": 0.0, "credit0": 0.0, "text": "", "norm": "", "choice": None,
                                    "matched": None, "keys": None, "order": 0}
            else:
                h = dict(rec, sent=True, order=order.index(p.pid) + 1, matched=None, keys=None)
                if q.kind in RACES:
                    h["credit0"] = self._race_credit(q, rec)
                    if q.kind == "match":
                        h["matched"], h["keys"] = len(rec.get("found", [])) // 2, len(q.pairs or ())
                else:
                    credit, m, k = rec.get("g0") or self._grade(q, rec)
                    h.update(credit0=credit, matched=m, keys=k)
                h.pop("wait", None)
                h.pop("g0", None)
                p.hist[self.idx] = h
            self._recompute(p)

    def _race_credit(self, q: Question, rec: dict) -> float:
        if q.kind == "clozle":
            return 1.0 if rec.get("solved") else 0.0
        if q.kind == "match":
            total = len(q.pairs or ()) or 1
            return min(1.0, (len(rec.get("found", [])) // 2) / float(total))
        best = self.best.get(self.idx, 0)
        sc = rec.get("score", 0)
        if sc <= 0 or best <= 0:
            return 0.0
        return 1.0 if sc >= best else sc / float(best)

    def _awarded(self, i: int, r: dict) -> bool:
        keys = self.awarded.get(i, ())
        if r.get("choice") is not None:
            return f"c:{r['choice']}" in keys
        return bool(r.get("norm")) and ("t:" + r["norm"] in keys or r["norm"] in self.counted.get(i, ()))

    def _recompute(self, p: Player) -> None:
        """Points, streaks and totals from the per-question records (so Count it and contests can change
        history)."""
        streak = total = right = 0
        rtime = 0.0
        for i, r in enumerate(p.hist):
            if r is None:
                continue
            q = self.questions[i]
            lim = self.limit(q)
            credit = 1.0 if (r["sent"] and self._awarded(i, r)) else r["credit0"]
            r["credit"] = credit
            if not r["sent"]:
                pts = 0
            elif q.kind == "clozle":
                pts = PG.clozle_points(len(r.get("guesses") or []), speed(r["t"], lim, q.kind)) if credit >= 1 else 0
            elif q.kind == "match":
                pts = PG.match_points(r.get("matched") or 0, r.get("keys") or 0, r.get("misses", 0),
                                      speed(r["t"], lim, q.kind), bool(r.get("done")))
            elif q.kind in ("arcade", "arena"):
                pts = PG.arcade_points(r.get("score", 0), self.best.get(i, 0))
            else:
                pts = score(credit, r["t"], lim, q.kind)
            r["points"] = pts
            if credit >= 1:
                streak += 1
                right += 1
                rtime += r["t"]
            else:
                streak = 0
            r["bonus"] = streak_bonus(streak) if credit >= 1 else 0
            r["streak"] = streak
            r["verdict"] = ("right" if credit >= 1 else "partly" if credit > 0 else
                            "wrong" if r["sent"] else "none")
            total += r["points"] + r["bonus"]
        p.score, p.streak, p.right, p.rtime = total, streak, right, rtime

    def count_it(self, norm_text: str) -> int:
        """The host counts a typed answer as right (this question's reveal only): everyone who typed it
        gets full credit with their own time; later streaks are worked out again. Returns how many."""
        with self.lock:
            q = self.current()
            if self.phase != "reveal" or q is None or q.kind not in TYPED or not isinstance(norm_text, str):
                return 0
            who = [p for p in self._in() if p.hist and p.hist[self.idx] and p.hist[self.idx]["sent"]
                   and p.hist[self.idx]["norm"] == norm_text and p.hist[self.idx]["credit"] < 1]
            if not who:
                return 0
            before = {p.pid: p.score for p in self._in()}
            self.counted.setdefault(self.idx, set()).add(norm_text)
            for p in self._in():
                self._recompute(p)
            # a vote on this answer is moot now: the host approved it (so Next needn't wait, and the phone doesn't
            # say "Not approved" under its points)
            for c in self.contests.values():
                if c["state"] == "open" and c["idx"] == self.idx and c["key"] == "t:" + norm_text:
                    c["state"] = "approved"
                    c["gain"] = {pid: self.players[pid].score - b for pid, b in before.items()
                                 if pid in c["who"] and pid in self.players}
            self._bump()
            return len(who)

    # ------------------------------------------------ contests
    def _key(self, q: Question, h: dict) -> str:
        if q.kind in CHOICE:
            return f"c:{h.get('choice')}"
        return "t:" + (h.get("norm") or "")

    def _contestable(self, p: Player, now: float) -> str:
        """"" when this player may contest their answer now, else why not."""
        q = self.current()
        if self.phase != "reveal" or q is None or q.kind not in TYPED + CHOICE:
            return "closed"
        h = p.hist[self.idx] if p.hist and self.idx < len(p.hist) else None
        if not h or not h["sent"] or h["credit"] >= 1:
            return "right" if h and h["sent"] else "none"
        if p.pid in self.contested.get(self.idx, ()):
            return "used"
        if self.idx in self.votes_closed:
            return "closed"
        key = self._key(q, h)
        if any(c["idx"] == self.idx and c["key"] == key for c in self.contests.values()):
            return "already"
        if sum(1 for c in self.contests.values() if c["idx"] == self.idx) >= MAX_CONTESTS:
            return "limit"
        return ""

    def contest(self, pid: str, qid, now=None) -> dict:
        """A player marked wrong asks the others to vote: {"ok": True, "id"} or {"ok": False, "why": closed |
        none | right | used (one contest per question) | already (this answer is being voted on) | limit
        (MAX_CONTESTS on this question) | busy (3 votes open) | nobody (no one else can vote)}. Everyone who gave the same answer is in it and can't vote;
        everyone else can, for VOTE_SECS seconds."""
        with self.lock:
            now = self._now(now)
            p = self.players.get(pid)
            q = self.current()
            if p is None or p.status != _IN or q is None or q.qid != qid:
                return {"ok": False, "why": "closed"}
            why = self._contestable(p, now)
            if why:
                return {"ok": False, "why": why}
            if sum(1 for c in self.contests.values() if c["state"] == "open") >= MAX_VOTES_OPEN:
                return {"ok": False, "why": "busy"}
            h = p.hist[self.idx]
            key = self._key(q, h)
            who = [x.pid for x in self._in() if x.hist and x.hist[self.idx] and x.hist[self.idx]["sent"]
                   and x.hist[self.idx]["credit"] < 1 and self._key(q, x.hist[self.idx]) == key]
            voters = [x.pid for x in self._in() if x.pid not in who]
            if not voters:
                return {"ok": False, "why": "nobody"}
            self._cseq += 1
            text = (q.choices or [""])[h["choice"]] if q.kind in CHOICE and h.get("choice") is not None else h["text"]
            self.contests[self._cseq] = {"id": self._cseq, "idx": self.idx, "key": key, "text": text, "by": pid,
                                         "who": who, "voters": voters, "votes": {}, "at": now, "ends": now + VOTE_SECS,
                                         "state": "open", "gain": {}}
            self.contested.setdefault(self.idx, set()).add(pid)
            self._bump()
            return {"ok": True, "id": self._cseq}

    def vote(self, pid: str, cid, yes, now=None) -> dict:
        """{"ok": True} or {"ok": False, "why": closed | not (can't vote on this one) | already | bad}."""
        with self.lock:
            now = self._now(now)
            if isinstance(cid, bool) or not isinstance(cid, int) or not isinstance(yes, bool):
                return {"ok": False, "why": "bad"}
            c = self.contests.get(cid)
            p = self.players.get(pid)
            if c is None or p is None or p.status != _IN or c["state"] != "open" or c["idx"] != self.idx \
                    or self.phase != "reveal" or now >= c["ends"]:
                return {"ok": False, "why": "closed"}
            if pid not in c["voters"]:
                return {"ok": False, "why": "not"}
            if pid in c["votes"]:
                return {"ok": False, "why": "already"}
            c["votes"][pid] = yes
            here = [v for v in c["voters"] if v in self.players and self.players[v].status == _IN and v not in self.away]
            if all(v in c["votes"] for v in here):
                self._resolve(c)
            else:
                self._bump()
            return {"ok": True}

    def _resolve(self, c: dict) -> None:
        """A vote is decided: approved when more voters said yes than no (a tie, or nobody voting, fails)."""
        yes = sum(1 for v in c["votes"].values() if v)
        no = len(c["votes"]) - yes
        before = {pid: self.players[pid].score for pid in c["who"] if pid in self.players}
        if yes > no:
            c["state"] = "approved"
            self.awarded.setdefault(c["idx"], set()).add(c["key"])
            for p in self._in():
                self._recompute(p)
            c["gain"] = {pid: self.players[pid].score - s for pid, s in before.items() if pid in self.players}
        else:
            c["state"] = "rejected"
        self._bump()

    def voting(self) -> bool:
        return any(c["state"] == "open" for c in self.contests.values())

    def close_votes(self, now=None) -> int:
        """The host's Close the vote: every open vote is decided now with the votes cast so far (a tie or no votes
        fails, as when time runs out), and no new contest starts on this question. Returns how many it decided."""
        with self.lock:
            if self.phase != "reveal":
                return 0
            self.votes_closed.add(self.idx)
            open_ = [c for c in self.contests.values() if c["state"] == "open"]
            for c in open_:
                self._resolve(c)
            self._bump()
            return len(open_)

    def next(self, now=None) -> bool:
        """The host presses Next: the next question's Get ready, or the final standings. Not while a contest's
        vote is open (at most VOTE_SECS)."""
        with self.lock:
            if self.phase != "reveal" or self.voting():
                return False
            if self.idx + 1 < len(self.questions):
                self.idx += 1
                self._arm(self._now(now))
            else:
                self.phase = "final"
                self.arena = None
            self._bump()
            return True

    def play_again(self) -> bool:
        """Back to the lobby with the same players and settings; scores reset, the room opens again."""
        with self.lock:
            if self.phase != "final":
                return False
            for p in list(self.players.values()):
                if p.status in ("left", "late", "denied"):
                    self._drop(p.pid)
                else:
                    p.hist, p.score, p.streak, p.right, p.rtime, p.prev_rank = [], 0, 0, 0, 0.0, 0
            self.questions, self.idx, self.answers, self.counted, self._qcache = [], -1, {}, {}, {}
            self.awarded, self.contests, self.contested, self.best, self.arena, self.note = {}, {}, {}, {}, None, ""
            self.votes_closed = set()
            self.phase = "lobby"
            self._bump()
            return True

    def end(self) -> None:
        with self.lock:
            if self.phase != "ended":
                self.phase = "ended"
                self.arena = None
                self._bump()
            self.kick()

    def missed_cids(self) -> list:
        """Cards nobody got full credit for (after any Count it or contest), among the questions revealed;
        a Clozle word nobody found. The other games aren't about single cards."""
        with self.lock:
            out = []
            done = self.idx + 1 if self.phase in ("reveal", "final") else self.idx
            for i, q in enumerate(self.questions[:max(0, done)]):
                if q.kind not in TYPED + CHOICE + ("clozle",):
                    continue
                if not any(p.hist and i < len(p.hist) and p.hist[i] and p.hist[i]["credit"] >= 1
                           for p in self._in()):
                    if q.cid not in out:
                        out.append(q.cid)
            return out

    # ------------------------------------------------ views
    def _ranked(self) -> list:
        return rank_rows([{"pid": p.pid, "name": p.name, "avatar": p.avatar, "score": p.score, "right": p.right,
                           "rtime": p.rtime, "order": p.order, "streak": p.streak} for p in self._in()])

    def _qbase(self, q: Question) -> dict:
        """The part of a question every phone gets (no answer), built once per question."""
        got = self._qcache.get(q.qid)
        if got is None:
            got = {"id": q.qid, "n": self.idx + 1, "of": len(self.questions), "kind": q.kind, "badge": q.badge,
                   "html": q.html or "", "hint": q.hint or "", "pictures": q.q_pics or 0, "limit": self.limit(q)}
            if q.kind in CHOICE:
                got["choices"] = list(q.choices or [])
            elif q.kind == "clozle":
                got.update(letters=len(q.word or ""), tries=PG.TRIES)
            elif q.kind == "arcade":
                got.update(game=q.game, seed=q.seed)
            if q.long:
                got["long"] = True
            self._qcache[q.qid] = got
        return got

    def _clock(self, now: float) -> dict:
        return {"opensIn": max(0, int((self.open_at - now) * 1000)), "closesIn": max(0, int((self.close_at - now) * 1000))}

    def _tiles_for(self, q: Question, pid: str) -> list:
        """The match board as this phone sees it: its own order (no peeking at a neighbour's), no pairs."""
        tiles = [{"id": t["id"], "side": t["side"], "text": t["text"]} for t in q.tiles or []]
        r = random.Random(int(hashlib.sha256(f"{pid}:{q.qid}".encode()).hexdigest()[:12], 16))
        qs = [t for t in tiles if t["side"] == "q"]
        as_ = [t for t in tiles if t["side"] == "a"]
        r.shuffle(qs)
        r.shuffle(as_)
        return qs + as_

    def _mine(self, q: Question, pid: str, rec, now: float) -> dict:
        m: dict = {"sent": rec is not None}
        if q.kind == "clozle":
            m.update(guesses=[{"w": g[0], "m": g[1]} for g in (rec or {}).get("guesses", [])],
                     solved=bool((rec or {}).get("solved")), done=bool((rec or {}).get("done")))
        elif q.kind == "match":
            r = rec or {}
            m.update(found=list(r.get("found", [])), misses=r.get("misses", 0), done=bool(r.get("done")),
                     waitMs=max(0, int((r.get("wait", 0.0) - now) * 1000)))
        elif q.kind == "arcade":
            m["score"] = (rec or {}).get("score", 0)
        elif q.kind == "arena":
            m.update((self.arena.mine(pid, now) if self.arena is not None else None) or {})
            if self.phase == "reveal" and rec:
                m["score"] = rec.get("score", 0)
        elif rec is not None:
            if q.kind in CHOICE:
                m["choice"] = rec["choice"]
            else:
                m["text"] = rec["text"]
        return m

    def _contest_rows(self, pid, now: float) -> list:
        out = []
        for c in self.contests.values():
            if c["idx"] != self.idx:
                continue
            by = self.players.get(c["by"])
            yes = sum(1 for v in c["votes"].values() if v)
            row = {"id": c["id"], "text": c["text"], "by": by.name if by else "", "avatar": by.avatar if by else "",
                   "n": len(c["who"]), "yes": yes, "no": len(c["votes"]) - yes, "of": len(c["voters"]),
                   "left": max(0, int((c["ends"] - now) * 1000)) if c["state"] == "open" else 0, "state": c["state"]}
            if pid is not None:
                row.update(mine=pid in c["who"], canVote=c["state"] == "open" and pid in c["voters"] and pid not in c["votes"],
                           voted=c["votes"].get(pid), gain=c["gain"].get(pid, 0))
            else:
                row["who"] = [{"name": self.players[x].name, "avatar": self.players[x].avatar,
                               "gain": c["gain"].get(x, 0)} for x in c["who"] if x in self.players]
            out.append(row)
        return out

    def view_for(self, pid: str, now=None) -> dict | None:
        """Everything one phone gets (the only thing a phone ever gets): its own answer and result, the
        current question without its answer until the reveal, counts, the top of the board, and the contests
        being voted on (the contested answer, never anyone else's)."""
        with self.lock:
            p = self.players.get(pid)
            if p is None:
                return None
            now = self._now(now)
            phase = self.phase
            personal = {"pending": "pending", "denied": "denied", "removed": "removed", "left": "left",
                        "late": "started"}
            if phase == "ended":
                shown = "ended"
            elif p.status in personal:
                shown = personal[p.status]
            elif phase in ("lobby", "preparing"):
                shown = "lobby"
            else:
                shown = phase
            out: dict = {"seq": self.seq_for(pid), "party": self.party, "phase": shown,
                         "players": len(self._in()), "mode": self.mode}
            out["me"] = {"name": p.name, "avatar": p.avatar, "score": p.score, "streak": p.streak}
            if shown not in ("ready", "open", "closed", "reveal", "final"):
                return out
            ranked = self._ranked()
            mine = next((r for r in ranked if r["pid"] == pid), None)
            out["me"].update(rank=mine["rank"] if mine else 0, of=len(ranked))
            q = self.current()
            if shown in _PLAYING and q is not None:
                qd = dict(self._qbase(q))
                qd.update(self._clock(now))
                if shown == "ready":
                    qd.pop("choices", None)   # (read early, they'd buy extra seconds with full speed points)
                elif q.kind == "match":
                    qd["tiles"] = self._tiles_for(q, pid)
                if q.kind == "arena" and self.arena is not None:
                    qd.update(w=self.arena.w, h=self.arena.h)
                out["q"] = qd
                rec = self.answers.get(pid)
                if shown == "reveal" and p.hist and p.hist[self.idx] and q.kind not in RACES:
                    rec = p.hist[self.idx] if p.hist[self.idx]["sent"] else None
                out["mine"] = self._mine(q, pid, rec, now)
                if shown == "reveal":
                    h = p.hist[self.idx] if p.hist and self.idx < len(p.hist) else None
                    res = {"credit": 0.0, "points": 0, "bonus": 0, "verdict": "none", "streak": 0}
                    if h:
                        res.update(credit=round(h["credit"], 3), points=h["points"], bonus=h["bonus"],
                                   verdict=h["verdict"], streak=h["streak"])
                        if h.get("keys") and (q.kind in ("words", "type", "match")):
                            res.update(matched=h["matched"], keys=h["keys"])
                        if q.kind == "clozle":
                            res["tries"] = len(h.get("guesses") or [])
                        if q.kind in ("arcade", "arena"):
                            res["score"] = h.get("score", 0)
                    if q.kind in CHOICE:
                        res["answer"] = q.answer if q.kind == "tf" else (q.choices or [""])[q.right or 0]
                        res["right"] = q.right
                    elif q.kind == "clozle":
                        res["answer"] = (q.word or "").lower()
                    elif q.kind in TYPED:
                        res["answer"] = q.target
                    else:
                        res["answer"] = ""
                    if q.kind in ("arcade", "arena"):
                        res["best"] = self.best.get(self.idx, 0)
                        res["place"] = 1 + sum(1 for x in self._in() if x.hist and x.hist[self.idx]
                                               and x.hist[self.idx].get("score", 0) > (h or {}).get("score", 0))
                    res["full"] = q.full or ""
                    res["fullPictures"] = len(q.media)
                    res["moved"] = (p.prev_rank - mine["rank"]) if mine and p.prev_rank else 0
                    if q.kind in TYPED + CHOICE:
                        why = self._contestable(p, now)
                        res["contest"] = {"can": why == "" and not self.voting_full(), "why": why}
                    out["result"] = res
                    out["contests"] = self._contest_rows(pid, now)
            if shown in ("reveal", "final"):
                top = [{"name": r["name"], "avatar": r["avatar"], "score": r["score"], "rank": r["rank"]}
                       for r in ranked[:5]]
                for t, r in zip(top, ranked):
                    if r["pid"] == pid:
                        t["me"] = True
                if mine and all(r["pid"] != pid for r in ranked[:5]):
                    top.append({"name": mine["name"], "avatar": mine["avatar"], "score": mine["score"],
                                "rank": mine["rank"], "me": True})
                out["top"] = top
            return out

    def voting_full(self) -> bool:
        return sum(1 for c in self.contests.values() if c["state"] == "open") >= MAX_VOTES_OPEN

    def host_view(self, now=None) -> dict:
        """What the Party window shows (never sent over the network: it has the answers)."""
        with self.lock:
            now = self._now(now)
            players = []
            for p in self.players.values():
                if p.status not in (_IN, "pending"):
                    continue
                players.append({"pid": p.pid, "name": p.name, "avatar": p.avatar, "status": p.status,
                                "away": p.pid in self.away, "score": p.score, "order": p.order})
            ins = [x for x in players if x["status"] == _IN]
            out: dict = {"party": self.party, "phase": self.phase, "locked": self.locked(), "approve": self.approve,
                         "players": ins, "pending": [x for x in players if x["status"] == "pending"],
                         "count": len(ins), "full": len(players) >= MAX_PLAYERS, "pace": self.pace,
                         "hver": self.hver, "mode": self.mode, "note": self.note}
            q = self.current()
            if self.phase in _PLAYING and q is not None:
                qd = dict(self._qbase(q))
                qd.update(self._clock(now))
                qd.update(answer=q.answer, target=q.target, keyTerm=bool(q.key_term), full=q.full,
                          media=list(q.media), right=q.right, keys=list(q.keys), truth=q.truth, claim=q.claim)
                live = [pid for pid in self.answers if pid in self.players and self.players[pid].status == _IN]
                qd["answered"] = [pid for pid in self.answers if pid in self.players and
                                  (q.kind not in RACES or self._done(pid) or q.kind in ("arcade", "arena"))]
                qd["answeredCount"] = len([pid for pid in live if q.kind not in ("clozle", "match") or self._done(pid)])
                qd["ofPlayers"] = len(ins)
                qd["early"] = self.early
                qd.update(self._race_host(q, ins, now))
                out["q"] = qd
            if self.phase == "reveal" and q is not None:
                out["reveal"] = self._reveal_view(q, now)
                out["voting"] = self.voting()
            if self.phase in ("reveal", "final"):
                board = []
                for r in self._ranked():
                    p = self.players[r["pid"]]
                    h = p.hist[self.idx] if p.hist and 0 <= self.idx < len(p.hist) else None
                    board.append(dict(r, gained=(h["points"] + h["bonus"]) if h else 0,
                                      moved=(p.prev_rank - r["rank"]) if p.prev_rank else 0))
                out["board"] = board
            if self.phase == "final":
                steps, rest = podium(out["board"])
                out["podium"], out["rest"] = steps, rest
                out["missed"] = len(self.missed_cids())
            return out

    def _race_host(self, q: Question, ins: list, now: float) -> dict:
        """The races' live part of the host screen: boards, lanes, scores, the arena."""
        if q.kind == "clozle":
            boards = []
            for x in ins:
                rec = self.answers.get(x["pid"]) or {}
                boards.append({"pid": x["pid"], "name": x["name"], "avatar": x["avatar"],
                               "rows": [g[1] for g in rec.get("guesses", [])], "solved": bool(rec.get("solved")),
                               "done": bool(rec.get("done")), "t": round(rec.get("t", 0.0), 1)})
            return {"word": q.word, "boards": boards}
        if q.kind == "match":
            lanes = []
            total = len(q.pairs or ())
            done = sorted((r["t"], pid) for pid, r in self.answers.items() if r.get("done"))
            place = {pid: i + 1 for i, (_t, pid) in enumerate(done)}
            for x in ins:
                rec = self.answers.get(x["pid"]) or {}
                lanes.append({"pid": x["pid"], "name": x["name"], "avatar": x["avatar"],
                              "found": len(rec.get("found", [])) // 2, "of": total, "misses": rec.get("misses", 0),
                              "done": bool(rec.get("done")), "t": round(rec.get("t", 0.0), 1), "place": place.get(x["pid"], 0)})
            return {"lanes": lanes, "pairs": [[pr[0], pr[1]] for pr in q.pairs or []]}
        if q.kind == "arcade":
            rows = []
            for x in ins:
                rec = self.answers.get(x["pid"]) or {}
                rows.append({"pid": x["pid"], "name": x["name"], "avatar": x["avatar"], "score": rec.get("score", 0),
                             "runs": rec.get("runs", 0), "playing": x["pid"] in self.answers})
            rows.sort(key=lambda r: (-r["score"], r["name"].lower()))
            return {"scores": rows, "game": q.game}
        if q.kind == "arena" and self.arena is not None:
            names = {x["pid"]: x for x in ins}
            v = self.arena.view()
            for s in v["snakes"]:
                x = names.get(s["pid"]) or {}
                s.update(name=x.get("name", ""), avatar=x.get("avatar", ""), color=PG.COLORS[s["c"]])
            return {"arena": v}
        return {}

    def _reveal_view(self, q: Question, now: float) -> dict:
        got, partly, wrong = [], [], {}
        picks = [0] * len(q.choices or [])
        for p in sorted(self._in(), key=lambda x: (x.hist[self.idx] or {}).get("order", 0) if x.hist else 0):
            h = p.hist[self.idx] if p.hist and self.idx < len(p.hist) else None
            if not h or not h["sent"]:
                continue
            if q.kind in CHOICE and h["choice"] is not None and h["choice"] < len(picks):
                picks[h["choice"]] += 1
            row = {"pid": p.pid, "name": p.name, "avatar": p.avatar, "t": round(h["t"], 2), "points": h["points"]}
            if q.kind == "clozle":
                row["tries"] = len(h.get("guesses") or [])
            if q.kind in ("arcade", "arena"):
                row["score"] = h.get("score", 0)
            if q.kind == "match":
                row.update(found=h.get("matched") or 0, of=h.get("keys") or 0, misses=h.get("misses", 0))
            if h["credit"] >= 1:
                got.append(row)
            elif h["credit"] > 0:
                partly.append(dict(row, matched=h.get("matched"), keys=h.get("keys")))
            if q.kind in TYPED and h["credit"] < 1 and h["norm"]:
                w = wrong.setdefault(h["norm"], {"text": h["text"], "norm": h["norm"], "n": 0, "counted": False})
                w["n"] += 1
        if got and q.kind not in ("arcade", "arena"):
            fastest = min(got, key=lambda r: r["t"])
            fastest["fastest"] = True
        if q.kind in ("arcade", "arena"):
            partly.sort(key=lambda r: -r.get("score", 0))
        elif q.kind == "clozle":
            got.sort(key=lambda r: (r.get("tries", 9), r["t"]))
        elif q.kind == "match":
            got.sort(key=lambda r: r["t"])
            partly.sort(key=lambda r: -r.get("found", 0))
        counted = [{"text": n, "norm": n, "n": 0, "counted": True} for n in sorted(self.counted.get(self.idx, ()))]
        for c in counted:
            c["n"] = len([1 for p in self._in() if p.hist and p.hist[self.idx] and p.hist[self.idx]["norm"] == c["norm"]])
            c["text"] = next((p.hist[self.idx]["text"] for p in self._in() if p.hist and p.hist[self.idx]
                              and p.hist[self.idx]["norm"] == c["norm"]), c["norm"])
        approved = {k[2:] for k in self.awarded.get(self.idx, ()) if k.startswith("t:")}
        wl = [w for w in sorted(wrong.values(), key=lambda w: -w["n"]) if w["norm"] not in approved][:6]
        return {"got": got, "partly": partly, "wrong": wl, "counted": counted, "picks": picks,
                "nobody": not got and not partly, "contests": self._contest_rows(None, now)}
