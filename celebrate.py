"""Finishing a deck: your assistant's congratulations (web/finale.js), then study
games (also from Tools → Lumen → Play a study game).

• Clozle: a letter-by-letter word guessing game with one-word answers from the deck you just finished, today's
  cards first (a small deck is topped up with cards you've reviewed in the last
  two weeks); the card is the clue, hidden until your third guess unless you buy
  it for half points. A deletion inside a word plays as the whole word, and a guess
  must be a real word (the English word list in web/data, or the deck's own words).
• Glide: your assistant flies through a world of its own (Pip's garden, Drift's deep
  sea, Ember's night forest…): tap to rise and slip through the gaps.
• Match: an emoji memory game: a new set and one more pair each level.
• Snake and Breakout: levels that speed up and change shape; in Snake your assistant
  leads the way, with a body, food and walls from its world.
Every game has levels and a score; your best score and level are remembered.
With Focus on (focus.py) a finish is quiet: the "all caught up" page, no celebration and no games. Games on
the home screen and Tools > Lumen > Play a study game still open them whenever you choose.
"""

from __future__ import annotations

import html
import json
import os
import random
import re
from collections import Counter

from aqt import gui_hooks, mw

from . import stats
from .util import WEB, conf, set_conf, strip

GAMES = ["clozle", "glide", "match", "snake", "breakout"]

# What your assistant says when you finish: short and casual. Never the same line twice in a row.
LINES = [
    "All caught up!",
    "That's the deck!",
    "Done! See you tomorrow.",
    "Look at you go!",
    "Clean sweep!",
    "Nothing left. Nice.",
    "We did it!",
    "Okay, that was impressive.",
]

_pending = False
_answered = 0
_reviewed = None   # the deck you were reviewing (the current deck when the review began)
_MIN, _MAX = 4, 9   # how long a Clozle word can be (games.js picks within this range by level)
_WORD = re.compile(rf"[A-Za-z]{{{_MIN},{_MAX}}}")
_BLANK = "_____"


def _short(text: str) -> str:
    """'Vitamin K (+ PCC/FFP if severe)' → 'Vitamin K', when the brackets make an answer long."""
    if len(text) <= 28:
        return text
    return re.sub(r"\s*[(\[][^)\]]*[)\]]", "", text).strip(" ;,.") or text


# endings that make another form of the same word (not "medial" → "medicine": only these)
_ENDINGS = r"(?:s|es|e|ed|ing|al|ic|ics|a|ae|y|ies|er|ers|ism)?"


def _mask(clue: str, answer: str) -> str:
    """The clue must not give the answer away: the word itself, and the forms that share its stem
    ("blockers" also blanks "beta-blocker"; "nodule" also blanks "nodules")."""
    clue = re.sub(rf"(?i)\b{re.escape(answer)}\b", _BLANK, clue)
    stem = re.sub(r"(?i)(es|s|ed|ing|al|ic)$", "", answer)
    if len(stem) >= 4:
        clue = re.sub(rf"(?i)\b{re.escape(stem)}{_ENDINGS}\b", _BLANK, clue)
    return clue


def _on_answer(*_args) -> None:
    global _answered
    _answered += 1


def _colours_js() -> str:
    """On a page without Lumen's look (Anki's own congrats page, or any of Anki's own screens in Anki's own look),
    the colours the celebration and the games are made from, in Anki's own light and dark mode (web/tools.css), so
    they aren't light over Anki's dark mode. A page with Lumen's look, or that already has them, keeps its own."""
    with open(os.path.join(os.path.dirname(__file__), "web", "tools.css"), encoding="utf-8") as f:
        css = f.read()
    return ("(function(r,css){if(r.classList.contains('lumen')||document.getElementById('lumen-tools-css'))return;"
            "var s=document.createElement('style');s.id='lumen-tools-css';s.textContent=css;(document.head||r).appendChild(s);"
            "r.classList.add('lumen-tools');})(document.documentElement," + json.dumps(css) + ");")


def _js() -> str:
    """games.js with web/avatars.js ahead of it: a page without Lumen's assistant (the restyle off, or
    Anki's own congrats page) still gets your assistant in the games; a page that has it keeps its own."""
    out = [_colours_js()]
    for name in ("avatars.js", "games.js"):
        with open(os.path.join(os.path.dirname(__file__), "web", name), encoding="utf-8") as f:
            out.append(f.read())
    return "\n".join(out)


def _pick(key: str, n: int) -> int:
    """Random index that's different from last time."""
    last = conf().get(key, -1)
    i = random.choice([k for k in range(n) if k != last] or [0])
    set_conf(**{key: i})
    return i


# ------------------------------------------------------------------ material from your cards
def _clue_around(text: str, limit: int = 170) -> str:
    """The sentence with the blank, trimmed around the blank. The deletion's own blank is marked
    _MARK (so a masked repeat earlier in the note doesn't win); otherwise the first _____."""
    i = text.find(_MARK)
    if i < 0:
        i = text.find(_BLANK)
    else:
        text = text[:i] + _BLANK + text[i + 1:]
    if i < 0 or len(text) <= limit:
        return text[:limit]
    a = max(0, min(i - limit // 2, len(text) - limit))
    b = min(len(text), a + limit)
    return ("…" if a else "") + text[a:b].strip() + ("…" if b < len(text) else "")


# A cloze deletion can cover part of a word ("{{c1::hyper}}tension"). Clozle's answer is then the
# whole word it sits in, and the clue blanks all of it (the visible half would give it away).
_HOLE = "\x00"   # where the deletion sits while its word is found
_MARK = "\x01"   # the deletion's blank in the clue, until the clue is trimmed around it
_OPEN = re.compile(r"\{\{c(\d+(?:,\d+)*)::")   # {{c1::…}}, and Anki's {{c1,2::…}} (one deletion on several cards)
_BREAK = re.compile(r"(?i)<\s*/?\s*(?:br|div|p|li|ul|ol|tr|td|th|table|thead|tbody|h[1-6]|hr|blockquote|"
                    r"section|article|header|footer|dd|dt|dl|img|figure|figcaption|pre)\b[^>]*>")
_NOISE = re.compile(r"(?is)<!--.*?-->|<style.*?</style>|<script.*?</script>|\[sound:[^\]]*\]")


def _plain(text: str, trim: bool = True) -> str:
    """Field HTML as plain text: tags and entities gone. A line break or block ends a word; inline
    tags (<b>, <i>, <span>, <sup>…) don't, so "<b>hyper</b>tension" is still one word."""
    text = _NOISE.sub(" ", text or "")
    text = _BREAK.sub(" ", text)
    text = re.sub(r"<[^>]*>", "", text)
    text = html.unescape(text).replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip() if trim else text


def _parse(text: str) -> list | None:
    """A cloze field as a tree: plain pieces (str) and deletions [numbers, body, hint], nested ones too.
    None when a deletion is never closed (Anki wouldn't treat it as one either)."""
    root: list = []
    stack: list = []

    def sink() -> list:
        if not stack:
            return root
        top = stack[-1]
        return top[2] if top[2] is not None else top[1]

    i = start = 0
    while i < len(text):
        m = _OPEN.match(text, i)
        if m or (stack and (text.startswith("}}", i) or (stack[-1][2] is None and text.startswith("::", i)))):
            if i > start:
                sink().append(text[start:i])
            if m:
                node = [tuple(int(k) for k in m.group(1).split(",")), [], None]
                sink().append(node)
                stack.append(node)
                i = m.end()
            elif text.startswith("}}", i):
                stack.pop()
                i += 2
            else:   # "::" starts the hint
                stack[-1][2] = []
                i += 2
            start = i
            continue
        i += 1
    if stack:
        return None
    if start < len(text):
        root.append(text[start:])
    return root


def _render(nodes: list, hide: int, hidden: list) -> str:
    """The field with deletion number `hide` swapped for the hole (its text kept in `hidden`) and
    every other deletion shown as its text. Hints never show."""
    out = []
    for x in nodes:
        if isinstance(x, str):
            out.append(x)
        elif hide in x[0]:
            hidden.append(_render(x[1], -1, []))
            out.append(_HOLE)
        else:
            out.append(_render(x[1], hide, hidden))
    return "".join(out)


def _numbers(nodes: list, out: list) -> list:
    for x in nodes:
        if not isinstance(x, str):
            for k in x[0]:
                if k not in out:
                    out.append(k)
            _numbers(x[1], out)
    return out


def cloze_words(field: str) -> list[tuple[str, str]]:
    """(WORD, clue) for each deletion in a cloze field whose whole word suits Clozle. The word is the
    deleted text joined with any letters right beside it ("{{c1::hyper}}tension" is HYPERTENSION),
    it must be one word of letters only, 4 to 9 long, and the clue blanks the whole word."""
    tree = _parse((field or "").replace(_HOLE, "").replace(_MARK, ""))
    if not tree:
        return []
    out = []
    for n in _numbers(tree, []):
        hidden: list = []
        sentence = re.sub(r"_{3,}", "…", _plain(_render(tree, n, hidden)))
        if len(hidden) != 1 or sentence.count(_HOLE) != 1:   # the same number in two places: no single answer
            continue
        # spaces and punctuation at the deletion's edges stay outside the blank ("{{c1::anemia.}}" is
        # ANEMIA, and "{{c1::iron }}deficiency" keeps its space)
        lead, ans, trail = re.fullmatch(r"([^\w]*)(.*?)([^\w]*)", _plain(hidden[0], trim=False), re.S).groups()
        if not ans:
            continue
        i = sentence.index(_HOLE)
        before, after = sentence[:i], sentence[i + 1:]
        # letters (and digits, which then rule the word out) right up against the deletion, on either side
        left = "" if lead else re.search(r"\w*$", before).group()
        right = "" if trail else re.match(r"\w*", after).group()
        word = left + ans + right
        if not _WORD.fullmatch(word):
            continue
        clue = before[:len(before) - len(left)] + lead + _MARK + trail + after[len(right):]
        clue = re.sub(r" {2,}", " ", _mask(clue, word)).strip()
        clue = _clue_around(clue)
        if len(clue) < 20:
            continue
        out.append((word.upper(), clue))
    return out


# ------------------------------------------------------------------ real words only
# A guess must be a real word: in the English word list (web/data/words.txt, from SCOWL) or in the
# deck's own cards, so the medical and science terms you study count too.
_DICT_FILE = os.path.join(os.path.dirname(__file__), "web", "data", "words.txt")
_LETTERS = re.compile(r"[^\W\d_]+")
_ASCII = re.compile(rf"[a-z]{{{_MIN},{_MAX}}}")
_CLOZE_BITS = re.compile(r"::[^{}]*?\}\}|\{\{c\d+(?:,\d+)*::|\}\}")


def _dictionary() -> set:
    """The English word list as a set. Read fresh each time (a few hundredths of a second, in the
    background) rather than kept: it's only needed while the deck's words are gathered."""
    try:
        with open(_DICT_FILE, encoding="utf-8") as f:
            return {w.strip() for w in f if w.strip()}
    except OSError:
        return set()


def words_in(fields: str) -> set:
    """The words of a note's fields that Clozle could take as a guess: letters only, lowercase."""
    text = _CLOZE_BITS.sub("", (fields or "").replace("\x1f", " "))
    return {w for w in _LETTERS.findall(_plain(text).lower()) if _ASCII.fullmatch(w)}


def vocab(col, nids: list, cap: int = 100000, most: int = 20000) -> list[str]:
    """The deck's own words that aren't in the word list already, the most used first (and, among
    equals, those from today's notes, which come first in nids). Quick: one SQL read per 1,000 notes,
    about 0.3 s per 20,000 notes, in the background."""
    from anki.utils import ids2str

    known, found = _dictionary(), Counter()
    ids = list(nids)[:cap]
    for k in range(0, len(ids), 1000):
        chunk = ids[k:k + 1000]
        try:
            rows = dict(col.db.all(f"select id, flds from notes where id in {ids2str(chunk)}"))
        except Exception:
            break
        for nid in chunk:   # in nids' order (SQL's is by id), so ties keep today's notes first
            if nid in rows:
                found.update(w for w in words_in(rows[nid]) if w not in known)
    return [w for w, _ in found.most_common(most)]


def material(did: int | None) -> dict:
    """Words for Clozle, with their clues. Runs in the background.
    The deck's notes, today's first; a small deck is topped up with cards you've reviewed lately."""
    from anki.collection import SearchNode

    col = mw.col
    nids: list[int] = []
    deck = col.decks.name(did) if did else ""
    if deck:
        q = col.build_search_string(SearchNode(deck=deck))
        today = list(col.find_notes(f"{q} rated:1"))
        seen = set(today)
        rest = [n for n in col.find_notes(q) if n not in seen]
        random.shuffle(today)
        random.shuffle(rest)
        nids = today + rest
    if len(nids) < 60:
        have = set(nids)
        more = [n for n in col.find_notes("rated:14") if n not in have]
        random.shuffle(more)
        nids += more
    words: dict[str, dict] = {}
    for nid in nids[:600]:
        try:
            note = col.get_note(nid)
        except Exception:
            continue
        fields = note.fields
        text = next((f for f in fields if "{{c" in f), None)
        if text is not None:   # cloze: the whole word a deletion sits in is a word, its sentence is the clue
            for word, clue in cloze_words(text):
                if word not in words:
                    words[word] = {"w": word, "clue": clue}
        elif len(fields) >= 2:   # basic: the front asks, the back answers
            front, back = strip(fields[0], 400), strip(fields[1], 400)
            if not front or not back:
                continue
            term = _short(back)
            # Clozle: a one-word answer, or a one-word front (vocab) with the back as its clue
            for word, clue in ((term, front), (_short(front), back)):
                if _WORD.fullmatch(word) and word.upper() not in words and len(clue) >= 2:
                    words[word.upper()] = {"w": word.upper(), "clue": _mask(clue, word)[:170]}
                    break
    try:
        deck_words = vocab(col, nids)
    except Exception:
        deck_words = []
    return {"words": list(words.values())[:80], "vocab": deck_words}


# ------------------------------------------------------------------ Anki's one-key shortcuts
# Anki's single-key shortcuts (d, s, a, b, t, y, / and F, plus each screen's own) fire before the
# page sees the key. While your assistant celebrates ("press any key to skip") or a game is open
# (Clozle is typed), they're paused, and put back exactly as they were when that's over: at the
# hand-off, when the game closes, and always when the page or screen changes.
_held: set = set()     # why they're paused right now: "finale", "game"
_paused: list = []     # (QShortcut, None) or (QAction, its key sequences)


def _single(seq) -> bool:
    from aqt.qt import Qt

    try:
        if seq.isEmpty() or seq.count() != 1:
            return False
        mods = seq[0].keyboardModifiers()
        return not (mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier
                            | Qt.KeyboardModifier.MetaModifier))
    except Exception:
        return False


def keys_pause(why: str) -> None:
    from aqt.qt import QAction, QShortcut

    _held.add(why)
    if _paused:
        return
    for sc in mw.findChildren(QShortcut):
        try:
            # remote buttons (remote_input.py) stay on: the remote dispatcher knows the celebration and games
            if sc.objectName().startswith("lumen-remote"):
                continue
            if sc.isEnabled() and _single(sc.key()):
                sc.setEnabled(False)
                _paused.append((sc, None))
        except RuntimeError:
            pass
    for act in mw.findChildren(QAction):   # menu items keep working; only their one-key shortcut rests
        try:
            keys = act.shortcuts()
            if keys and any(_single(k) for k in keys):
                act.setShortcuts([k for k in keys if not _single(k)])
                _paused.append((act, keys))
        except RuntimeError:
            pass


def paused_for() -> frozenset:
    """Why Anki's one-key shortcuts are paused right now: {"finale"}, {"game"}, both or none.
    The remote dispatcher (remote_actions.context) reads it to know a celebration or game is open."""
    return frozenset(_held)


def keys_resume(why: str | None = None) -> None:
    if why is None:
        _held.clear()
    else:
        _held.discard(why)
    if _held:
        return
    while _paused:
        obj, keys = _paused.pop()
        try:
            if keys is None:
                obj.setEnabled(True)
            else:
                obj.setShortcuts(keys)
        except RuntimeError:   # Anki already replaced it (a new screen's shortcuts)
            pass


# ------------------------------------------------------------------ opening the games
# Each finish gets an id. Its games are built in the background while your assistant
# celebrates, and they appear when the celebration hands over (or at once, with
# no celebration). A finish that was skipped with Esc, or left behind by moving
# to another screen, never opens its games late.
_run: dict = {"id": 0, "open": True, "games": True, "queue": [], "finish": False}


def _begin(games: bool, open_now: bool, finish: bool = False) -> int:
    _run.update(id=_run["id"] + 1, open=open_now, games=games, queue=[], finish=finish)
    return _run["id"]


def hold_finish_games() -> None:
    """Focus went on, or the Ctrl+K bar opened (you've moved on): a finish under way opens no games, even ones still
    being built. A game you picked yourself (the home screen's Games, Tools > Lumen) is yours, so it still opens."""
    if _run["finish"]:
        _run.update(games=False, queue=[])


def _when_ready(rid: int, fn) -> None:
    if rid != _run["id"]:
        return
    if not _run["open"]:
        _run["queue"].append(fn)
    elif _run["games"]:
        fn()


def _handoff(games_ok: bool) -> None:
    keys_resume("finale")
    # (games that are ready open now and dim the bars themselves: the finale's dim waits a moment for theirs)
    _bars_dim(False, not _run["open"] and _run["games"] and games_ok and bool(_run["queue"]))
    if _run["open"]:
        return
    queue = _run["queue"]
    _run.update(open=True, queue=[], games=_run["games"] and games_ok)
    if _run["games"]:
        for fn in queue:
            try:
                fn()
            except Exception:
                pass


def offer(mat: dict) -> dict:
    """The games for this deck's words (material()). Clozle plays from a single word: a small deck's few words
    play once each, then the run ends with its score (games.js)."""
    games: dict = {"glide": {}, "match": {}, "snake": {}, "breakout": {}}
    if mat.get("words"):
        games["clozle"] = {"words": mat["words"], "vocab": mat.get("vocab") or [], "dict": f"{WEB}/data/words.txt"}
    return games


def picker_caption(games: dict) -> str:
    """The picker's line under its title: Clozle is named only when its tab is there."""
    return "Pick a game. Clozle uses your own cards." if "clozle" in games else "Pick a game."


def play(web=None, rid: int | None = None, picker: bool = False) -> None:
    """The games sheet. After a finish it celebrates; as a picker (the home screen's Games button, the Tools
    menu) it's simply a break: every game, opening on the one you played last."""
    from aqt.operations import QueryOp

    from .theme import assistant_info

    web = web or mw.web
    if rid is None:   # opened from the menu: nothing to wait for
        rid = _begin(True, True)
    did = mw.col.decks.current()["id"] if mw.col else None
    deck = mw.col.decks.name(did).split("::")[-1] if did else "this deck"
    try:
        n = stats.daily_reviews(1, did).get(0, [0])[0]
    except Exception:
        n = 0
    c = conf()
    buddy = assistant_info()   # Glide and Snake take on your assistant's look; the games' words use its name
    base = {
        "line": "Time for a game" if picker else LINES[_pick("last_celebration_line", len(LINES))],
        "caption": "" if picker else f"{n} card{'s' if n != 1 else ''} in {deck} today" if n else f"{deck} is done for now",
        "best": dict(c.get("game_best") or {}),
        "level": dict(c.get("game_level") or {}),
        "kind": buddy["avatar"],
        "name": buddy["name"],
        "finish": not picker,   # (only a finish's games offer "Don't show games after finishing")
    }

    def done(mat: dict) -> None:
        games = offer(mat)
        if picker:
            base["caption"] = picker_caption(games)
        avail = [g for g in GAMES if g in games]
        last = conf().get("last_game_played")
        if picker and last in avail:
            first = last   # pick up where you left off
        else:
            first = avail[_pick("last_game", len(avail))] if avail else "snake"
        opts = dict(base, games=games, first=first)
        _when_ready(rid, lambda: web.page().runJavaScript(_js() + f"\nlumenGames({json.dumps(opts)});"))

    QueryOp(parent=mw, op=lambda _col: material(did), success=done).failure(
        lambda _e: done({"words": []})).run_in_background()


# ------------------------------------------------------------------ the finish
_celebrated: set = set()   # (deck, day): a second finish of the same deck today gets the lighter version


# The page's dim covers Anki's top and bottom bars too (they're separate web views), so the whole window dims and
# settles back together rather than a dimmed band between two bright ones: under the celebration, the finish games
# (or a game you picked) and the Ctrl+K bar. Each one dims the bars the way it dims the page, and the bars stay dimmed
# while any of them is up; two at once (the bar over the games) stack as their scrims do on the page. Clicks still go
# through to the bars.
_DIMS = {"finale": (0.28, 0), "game": (0.36, 6), "bar": (0.26, 3)}   # why: (scrim alpha, blur px), as on the page
_dimmed: set = set()
_DIM_JS = ("(function(on,a,b,hold){var d=document.getElementById('lumen-dim'),"
           "rm=matchMedia('(prefers-reduced-motion: reduce)').matches,rt=matchMedia('(prefers-reduced-transparency: reduce)').matches,"
           "look=function(){d.style.background='rgba(8,10,18,'+(rt?Math.min(.5,a+.14):a)+')';"
           "var f=rt||!b?'none':'blur('+b+'px) saturate(120%%)';d.style.backdropFilter=f;d.style.webkitBackdropFilter=f;};"
           "if(on){if(d){clearTimeout(d._off);look();return;}d=document.createElement('div');d.id='lumen-dim';"
           "d.style.cssText='position:fixed;inset:0;z-index:2147483646;pointer-events:none;opacity:0;"
           "transition:'+(rm?'none':'opacity .3s ease-out,background-color .3s ease');"
           "look();document.documentElement.appendChild(d);"
           "requestAnimationFrame(function(){requestAnimationFrame(function(){d.style.opacity='1';});});}"
           # (hold: another dimmer takes over in a moment, the finale handing over to the games: no dip between them)
           "else if(d){clearTimeout(d._off);d._off=setTimeout(function(){d.removeAttribute('id');d.style.opacity='0';"
           "setTimeout(function(){d.remove();},rm?0:360);},hold?400:0);}})(%s,%s,%s,%s);")


def bars_dim(on: bool, why: str = "finale", hold: bool = False) -> None:
    """Dim the top and bottom bars for `why` ("finale", "game", "bar"), or lift that reason's dim."""
    if on == (why in _dimmed):
        return
    if on:
        _dimmed.add(why)
    else:
        _dimmed.discard(why)
    _paint_dim(hold)


def _paint_dim(hold: bool = False) -> None:
    clear, b = 1.0, 0
    for w in _dimmed:
        alpha, blur = _DIMS.get(w, _DIMS["finale"])
        clear, b = clear * (1 - alpha), max(b, blur)
    a = round(1 - clear, 3) if _dimmed else 0
    js = _DIM_JS % ("true" if _dimmed else "false", a, b, "true" if hold else "false")
    from .intro import _views

    for web in _views():
        try:
            web.eval(js)
        except Exception:
            pass


def _bars_dim(on: bool, hold: bool = False) -> None:
    bars_dim(on, "finale", hold)


def _release() -> None:
    """Whatever paused the keys or dimmed the bars is gone (a new page, a new screen, another profile)."""
    keys_resume()
    _dimmed.clear()
    _paint_dim()


# is the finished page the one in the view? (Lumen's study page, "all caught up"; or Anki's congrats page)
_READY_JS = ("(function(){var h=document.documentElement;"
             "return h.classList.contains('lumen-sp') ? !!document.querySelector('.sp-empty') : /congrats/.test(location.pathname);})()")


def _finale_js() -> str:
    path = os.path.join(os.path.dirname(__file__), "web", "finale.js")
    with open(path, encoding="utf-8") as f:
        return _colours_js() + "\n" + f.read()


def _finale(web, games: bool) -> None:
    """Your assistant's congratulations (web/finale.js), then the games if they're on."""
    from aqt.qt import QTimer

    from . import moments
    from .theme import assistant_info

    did = mw.col.decks.current()["id"]
    leaf = mw.col.decks.name(did).split("::")[-1] or "Deck"
    try:
        day = mw.col.sched.today
    except Exception:
        day = 0
    compact = (did, day) in _celebrated
    _celebrated.add((did, day))
    sub = moments.take_session()   # what you just did ("84 cards · 18 min · 92% right")
    if not sub:
        try:
            n = stats.daily_reviews(1, did).get(0, [0])[0]
        except Exception:
            n = 0
        sub = f"{n:,} card{'s' if n != 1 else ''} today" if n else ""
    rid = _begin(games, False, finish=True)
    data = {"kind": assistant_info()["avatar"], "title": f"{leaf} complete", "sub": sub, "games": games,
            "compact": compact, "buddy": bool(conf().get("mascot_enabled", True))}
    if not compact:
        keys_pause("finale")   # any key skips ahead, so Anki's one-key shortcuts mustn't take it first
        _bars_dim(True)
    web.page().runJavaScript(_finale_js() + f"\nlumenFinale({json.dumps(data)});")
    if games:
        play(web, rid)

    def still_here() -> bool:   # the same finished deck is still on screen
        try:
            return (mw.state == "overview" and mw.col is not None and mw.col.decks.get_current_id() == did
                    and mw.col.sched._is_finished())
        except Exception:
            return False

    # never hold the games back for good (the hand-off didn't come: the page was rebuilt, or the
    # celebration couldn't run), but only open them over the finished deck they belong to
    QTimer.singleShot(12000, lambda: rid == _run["id"] and _handoff(still_here()))


def _current() -> int | None:
    try:
        return int(mw.col.decks.get_current_id())
    except Exception:
        return None


def _on_state(new_state: str, old_state: str) -> None:
    global _pending, _answered, _reviewed
    # you moved on: whatever was celebrating or loading belongs to the page you left, so no games
    # turn up later (a finish's own celebration begins only after its page is showing)
    _run.update(open=True, queue=[], games=False)
    _release()
    if new_state == "review":
        _answered = 0
        _reviewed = _current()
    # only a real finish counts: you were reviewing AND answered cards (not a bounce off an empty deck)
    _pending = new_state == "overview" and old_state == "review" and _answered > 0


def _on_overview(overview) -> None:
    """Runs after the overview renders. Celebrate only when you *just*
    finished the deck (came from reviewing), not every time you open it."""
    global _pending
    from . import focus, moments

    if focus.on():   # Focus: the quiet "all caught up" page, with no celebration and no games
        _pending = False
        return
    cheer, games = moments.enabled(), bool(conf().get("celebrate_on_finish", True))
    if not _pending or not (cheer or games):
        return
    _pending = False
    try:
        from . import cram

        if cram.is_cram_deck(mw.col.decks.get_current_id()):
            return   # a cram batch ends calmly: its own finale, no confetti or games
    except Exception:
        pass
    # the deck you finished, not another one you jumped to from a review (Ctrl+K, a deck's name): that one's page
    # isn't a finish, even when it's empty and so has nothing left. (The deck itself may be empty now: a filtered deck,
    # Custom Study's too, gives its cards back as you answer them.)
    did = _current()
    if did is None or did != _reviewed:
        return
    try:
        finished = mw.col.sched._is_finished()
    except Exception:
        finished = False
    if not finished:
        return
    from aqt.qt import QTimer

    web = mw.web
    fired = {"done": False, "tries": 0}

    def stop() -> None:
        fired["done"] = True
        try:
            web.loadFinished.disconnect(go)
        except Exception:
            pass

    def check(ready) -> None:
        if fired["done"]:
            return
        if not mw.col or mw.state != "overview":
            return stop()   # you've already moved on
        if not ready:   # still the old page (a slow load): look again shortly
            fired["tries"] += 1
            if fired["tries"] < 16:
                QTimer.singleShot(250, go)
            else:
                stop()
            return
        stop()
        if focus.on():   # (turned on while the page was loading)
            return
        if cheer:
            _finale(web, games)
        else:
            play(web)

    def go(ok=True, *_args) -> None:
        if fired["done"] or ok is False:   # a failed load: the retry below looks again
            return
        if not mw.col or mw.state != "overview":
            return stop()
        web.page().runJavaScript(_READY_JS, check)

    # The finish page loads asynchronously: start once it's the one showing (Lumen's study page in
    # its "all caught up" state, or Anki's own congrats page when Lumen's restyle is off).
    web.loadFinished.connect(go)
    QTimer.singleShot(1500, go)  # in case the load had already finished


OFF_TOAST = "Games won't pop up when you finish a deck. Turn them back on in Customize > While you study."


def games_off() -> None:
    """Stop the games popping up after a finish: the setting, an open Settings window, and a short note."""
    from aqt.utils import tooltip

    set_conf(celebrate_on_finish=False)
    _run["games"] = False   # (anything this finish still had queued stays closed)
    try:
        from . import profile

        dlg = profile._dlg
        if dlg is not None and getattr(dlg, "_loaded", False):
            dlg.web.eval("window.lumenProfile && lumenProfile.games && lumenProfile.games(false);")
    except Exception:
        pass
    tooltip(OFF_TOAST, period=5000, parent=mw)


def _on_js(handled, message: str, context):
    if message.startswith("lumen:finale:handoff:"):
        _handoff(message.endswith("1"))
        return (True, None)
    if message.startswith("lumen:game:best:") or message.startswith("lumen:game:level:"):
        _, _, kind, game, value = message.split(":")
        key = "game_best" if kind == "best" else "game_level"
        saved = dict(conf().get(key) or {})
        if int(value) > int(saved.get(game, 0)):
            saved[game] = int(value)
            set_conf(**{key: saved})
        return (True, None)
    if message == "lumen:game:off":   # "Don't show games after finishing", in the games after a finish
        from aqt.overview import Overview

        if isinstance(context, Overview) and mw.col is not None:   # only the main window's finished deck
            games_off()
        return (True, None)
    if message == "lumen:game:open":   # the Games button: every game, no finished deck needed
        from aqt.deckbrowser import DeckBrowser

        if isinstance(context, DeckBrowser):   # (only the home screen's own button, never a card's script)
            play(picker=True)
        return (True, None)
    if message.startswith("lumen:game:played:"):
        g = message.rsplit(":", 1)[1]
        if g in GAMES and conf().get("last_game_played") != g:
            set_conf(last_game_played=g)
        return (True, None)
    if message.startswith("lumen:game:error:"):   # a game stopped itself after an error: keep a note for fixing it
        _, _, _, game, detail = message.split(":", 4)
        print(f"Lumen: the {game[:20]} game hit an error: {detail[:600]}")
        return (True, None)
    if message.startswith("lumen:game:focus:"):
        # While a game is open, Anki's single-key shortcuts (d, s, b, /…) must not fire: Clozle is typed. And the top
        # and bottom bars dim with the page under it.
        if message.endswith("1"):
            keys_pause("game")
        else:
            keys_resume("game")
        bars_dim(message.endswith("1"), "game")
        return (True, None)
    return handled


def _watch_page() -> None:
    # a new page in the main window replaces any celebration or game that paused the keys
    try:
        mw.web.loadStarted.connect(_release)
    except Exception:
        pass


def setup() -> None:
    gui_hooks.main_window_did_init.append(_watch_page)
    gui_hooks.profile_will_close.append(_release)
    gui_hooks.webview_did_receive_js_message.append(_on_js)
    gui_hooks.state_did_change.append(_on_state)
    gui_hooks.reviewer_did_answer_card.append(_on_answer)
    gui_hooks.overview_did_refresh.append(_on_overview)
