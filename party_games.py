"""Party mode's other games, with no Anki, no Qt and no network: what each round is made of and its rules.

party_engine.Game plays them; this file only builds rounds and judges moves. Plain Python (3.9), seeded random
numbers (so tests repeat). Tested by tests/test_party_games.py.

- Clozle race: everyone guesses the same word from the deck (a one-word cloze or basic answer) on their own
  phone, Wordle style, with the card as the clue. Guesses are graded here, so the word never reaches a phone.
- Match race: everyone gets the same board of questions and answers from the deck (shuffled differently on
  each phone) and pairs them up; a wrong pair costs a moment.
- Arcade: everyone plays the same arcade game (Snake, Glide or Breakout from Lumen's games) with the same
  seed for the same time, and their phones report their scores; check_score() refuses impossible ones.
- Snake arena: one shared arena on the big screen, one snake per phone, steered from the phone. The arena
  runs here (Arena.step), so every phone sees the same game and nobody can cheat their position.
"""

from __future__ import annotations

import html as _html
import random
import re

# ====================================================================== modes
# cap: how many players a game takes, and why (shown on the host's game picker)
MODES = {
    "quiz": {"name": "Quiz", "cap": 30, "rounds": (10, 20, 30),
             "about": "Multiple choice, true or false and typed answers, mixed.",
             "why": "Up to 30 players."},
    "clozle": {"name": "Clozle race", "cap": 12, "rounds": (3, 5, 8),
               "about": "Everyone guesses the same word from your cards. Fewest guesses, fastest, wins.",
               "why": "Up to 12 players, so every board fits on the big screen."},
    "match": {"name": "Match race", "cap": 16, "rounds": (3, 5, 8),
              "about": "Pair each question with its answer. The first to clear the board wins.",
              "why": "Up to 16 players, so every lane fits on the big screen."},
    "arcade": {"name": "Arcade battle", "cap": 30, "rounds": (1, 3, 5),
               "about": "Everyone plays the same arcade game on their phone at once. Highest score wins.",
               "why": "Up to 30 players."},
    "arena": {"name": "Snake arena", "cap": 8, "rounds": (1, 3, 5),
              "about": "One arena on the big screen, one snake per phone. Eat, grow, and don't crash.",
              "why": "Up to 8 players: more snakes and nobody can move."},
}
MODE_IDS = tuple(MODES)
ARCADE_GAMES = ("snake", "glide", "breakout")
ARCADE_NAMES = {"snake": "Snake", "glide": "Glide", "breakout": "Breakout", "mix": "A different game each round"}


def mode_rounds(mode: str) -> tuple:
    return MODES.get(mode, MODES["quiz"])["rounds"]


# ====================================================================== Clozle race
WORD_MIN, WORD_MAX = 4, 9   # the same range as Clozle (celebrate._MIN, _MAX)
TRIES = 6
_WORD = re.compile(rf"[A-Za-z]{{{WORD_MIN},{WORD_MAX}}}")


def clozle_marks(guess: str, word: str) -> str:
    """Wordle's colours for a guess: g (right place), y (in the word), n (not in it). Repeated letters
    count only as often as the word has them (the same rule as Clozle's grade())."""
    g, a = guess.upper(), word.upper()
    res = ["n"] * len(a)
    left: dict = {}
    for i in range(len(a)):
        if i < len(g) and g[i] == a[i]:
            res[i] = "g"
        else:
            left[a[i]] = left.get(a[i], 0) + 1
    for i in range(min(len(g), len(a))):
        if res[i] != "g" and left.get(g[i], 0) > 0:
            res[i] = "y"
            left[g[i]] -= 1
    return "".join(res)


def clozle_word_ok(guess: str, word: str, known) -> str:
    """"" when the guess can be played, else why not: "length", "letters", "word" (not a real word)."""
    if not isinstance(guess, str) or len(guess) != len(word):
        return "length"
    if not guess.isascii() or not guess.isalpha():
        return "letters"
    lw = guess.lower()
    if lw != word.lower() and known and lw not in known:
        return "word"
    return ""


def clozle_points(n: int, speed: float) -> int:
    """Solved in n guesses: 1,000 for one guess down to 600 for six, a little more when faster."""
    base = 1000 - 80 * (max(1, n) - 1)
    return int(round(base * (0.75 + 0.25 * max(0.0, min(1.0, speed))) / 10.0)) * 10


def clozle_words(cands, cz, P) -> list:
    """[{"w", "clue", "cid", "nid"}] from the deck: each cloze deletion that is one word of letters 4 to 9 long
    (Clozle's own rule, celebrate.cloze_words), and basic cards with a one-word answer (the front is the clue)
    or a one-word front (the back is the clue). One word per note, each word once."""
    out, seen_w, seen_n = [], set(), set()
    for c in cands:
        if c.nid in seen_n:
            continue
        got = []
        try:
            if c.kind == "cloze":
                field = c.fields[c.cloze_field] if 0 <= c.cloze_field < len(c.fields) else ""
                got = [(w, clue) for w, clue in cz.cloze_words(field)]
            elif len(c.fields) >= 2:
                front, back = cz._plain(c.fields[0]), cz._short(cz._plain(c.fields[1]))
                for word, clue in ((back, front), (cz._short(front), back)):
                    if _WORD.fullmatch(word or "") and len(clue) >= 6:
                        got.append((word.upper(), cz._mask(clue, word)[:170]))
                        break
        except Exception:   # noqa: BLE001  (an odd card never breaks a party)
            got = []
        for w, clue in got:
            if w in seen_w or "_____" not in clue and c.kind == "cloze":
                continue
            seen_w.add(w)
            seen_n.add(c.nid)
            out.append({"w": w, "clue": clue, "cid": c.cid, "nid": c.nid})
            break
    return out


def clue_html(clue: str, word: str, filled: bool) -> str:
    """The clue as HTML: its blank says how many letters (or, filled, shows the word)."""
    parts = _html.escape(clue or "", quote=False).split("_____")
    if len(parts) == 1:
        parts = [parts[0], ""] if not filled else parts
    if filled:
        hole = f'<span class="ans">{_html.escape(word.lower(), quote=False)}</span>'
    else:
        hole = f'<span class="blank" data-w="{min(16, max(4, (len(word) + 3) // 4 * 4))}">{len(word)} letters</span>'
    if len(parts) == 1:
        return parts[0] + (" " + hole if not filled else "")
    return hole.join(parts)


# ====================================================================== Match race
PAIRS_MAX = 6
PROMPT_MAX = 90
ANSWER_MAX = 34
MATCH_WAIT = 1.0   # a wrong pair: this long before the next try


def match_pairs(cands, cz, P, norm) -> list:
    """[(prompt, answer, cid, nid)]: short questions and answers from the deck, one per note, no two with the
    same answer (that would make two right pairings)."""
    out, seen_a, seen_p, seen_n = [], set(), set(), set()
    for c in cands:
        if c.nid in seen_n:
            continue
        try:
            if c.kind == "cloze":
                field = c.fields[c.cloze_field] if 0 <= c.cloze_field < len(c.fields) else ""
                tree = cz._parse(field.replace(cz._HOLE, ""))
                if not tree:
                    continue
                hidden: list = []
                text = cz._plain(cz._render(tree, c.ord + 1, hidden))
                if len(hidden) != 1 or text.count(cz._HOLE) != 1:
                    continue
                ans = cz._plain(hidden[0]).strip(" ,;.")
                prompt = cz._clue_around(cz._mask(text.replace(cz._HOLE, cz._MARK), ans), PROMPT_MAX)
                prompt = prompt.replace(cz._MARK, "_____")
            elif len(c.fields) >= 2:
                prompt = cz._plain(c.fields[0])
                ans = cz._short(cz._plain(c.fields[1])).strip(" ,;.")
            else:
                continue
        except Exception:   # noqa: BLE001
            continue
        prompt = re.sub(r"\s+", " ", prompt or "").strip()
        if not ans or not re.search(r"[^\W_]", ans) or len(ans) > ANSWER_MAX or len(ans.split()) > 5:
            continue
        if not re.search(r"[^\W_]", prompt.replace("_____", "")) or len(prompt) > PROMPT_MAX + 2:
            continue
        na, np_ = norm(ans), norm(prompt)
        if not na or na in seen_a or np_ in seen_p:
            continue
        seen_a.add(na)
        seen_p.add(np_)
        seen_n.add(c.nid)
        out.append((prompt, ans, c.cid, c.nid))
    return out


def match_board(pairs: list, rng: random.Random) -> list:
    """The tiles of one board: [{"id", "side" ("q" or "a"), "text", "pair"}], ids random so they say nothing
    about which tiles go together."""
    ids = rng.sample(range(64), 2 * len(pairs))
    tiles = []
    for i, (prompt, ans, _cid, _nid) in enumerate(pairs):
        tiles.append({"id": ids[2 * i], "side": "q", "text": prompt, "pair": i})
        tiles.append({"id": ids[2 * i + 1], "side": "a", "text": ans, "pair": i})
    rng.shuffle(tiles)
    return tiles


def match_points(found: int, total: int, misses: int, speed: float, done: bool) -> int:
    """600 for the whole board (in proportion), up to 400 more for clearing it fast, 30 off per wrong pair."""
    if total <= 0 or found <= 0:
        return 0
    pts = 600.0 * found / total + (400.0 * max(0.0, min(1.0, speed)) if done else 0.0) - 30.0 * misses
    return max(10, int(round(pts / 10.0)) * 10)


def match_rounds(pairs: list, rounds: int, rng: random.Random) -> list:
    """`rounds` boards of up to 6 pairs each (at least 2). A small deck's pairs come back on later boards,
    in a new mix."""
    if len(pairs) < 2:
        return []
    size = min(PAIRS_MAX, len(pairs))
    order = list(pairs)
    rng.shuffle(order)
    boards, k = [], 0
    for _ in range(rounds):
        if k + size > len(order):
            rest = order[k:]
            again = [p for p in pairs if p not in rest]
            rng.shuffle(again)
            order = rest + again
            k = 0
        boards.append(order[k:k + size])
        k += size
    return boards


# ====================================================================== Arcade battle
# The most a game can score in a second, and in one go, with room to spare: the phones run the games, these only
# refuse a number nobody could reach (written for Lumen; web/party/arcade.js scores 10 a bite, gate or brick and
# 100 a cleared wall). Snake: a bite takes 6 to 12 steps of 0.075 to 0.15 s, so even a perfect run is under 14 a
# second (bots made about 4). Glide: gates come every 210 px at 140 to 230 px a second, at most 11 a second.
# Breakout: a ball trapped above the wall breaks about 4 bricks a second at best, and a wall is 420 points.
ARCADE_RATE = {"snake": 16.0, "glide": 12.0, "breakout": 40.0}
ARCADE_BURST = {"snake": 60.0, "glide": 30.0, "breakout": 160.0}
ARCADE_MAX = 999999


def check_score(game: str, score, prev: int, elapsed: float) -> str:
    """"" when a reported score is believable, else why not: "type", "down" (scores only go up in a round),
    "fast" (more than anyone could make in the time)."""
    if isinstance(score, bool) or not isinstance(score, int) or not 0 <= score <= ARCADE_MAX:
        return "type"
    if score < prev:
        return "down"
    rate, burst = ARCADE_RATE.get(game, 40.0), ARCADE_BURST.get(game, 120.0)
    if score > rate * max(0.0, elapsed) + burst:
        return "fast"
    return ""


def arcade_points(score: int, best: int) -> int:
    """The round's best gets 1,000; everyone else 400 to 1,000 by their share of it; nothing scored, 0."""
    if score <= 0 or best <= 0:
        return 0
    return int(round((400 + 600 * min(1.0, score / float(best))) / 10.0)) * 10


# ====================================================================== Snake arena
ARENA_W, ARENA_H = 36, 22
ARENA_STEP = 0.15        # seconds per move
ARENA_RESPAWN = 2.0
ARENA_LEN = 3
COLORS = ("#ff453a", "#0a84ff", "#30d158", "#ff9f0a", "#bf5af2", "#64d2ff", "#ff375f", "#ffd60a")
COLOR_NAMES = ("red", "blue", "green", "orange", "purple", "teal", "pink", "yellow")
DIRS = {"u": (0, -1), "d": (0, 1), "l": (-1, 0), "r": (1, 0)}


class Snake:
    __slots__ = ("pid", "color", "body", "dir", "queue", "alive", "back_at", "score", "food", "kills", "deaths", "best")

    def __init__(self, pid: str, color: int) -> None:
        self.pid, self.color = pid, color
        self.body: list = []
        self.dir = (1, 0)
        self.queue: list = []
        self.alive = False
        self.back_at = 0.0
        self.score = self.food = self.kills = self.deaths = self.best = 0


class Arena:
    """The shared arena: snakes move one cell every ARENA_STEP seconds; a snake that hits a wall or any body
    (its own too) is out for ARENA_RESPAWN seconds and comes back short; the snake it hit scores. Food is
    placed from a seeded random sequence, so tests repeat."""

    def __init__(self, pids: list, seed, now: float) -> None:
        self.rng = random.Random(seed)
        self.w, self.h = ARENA_W, ARENA_H
        self.snakes: dict = {}
        for i, pid in enumerate(pids[:len(COLORS)]):
            self.snakes[pid] = Snake(pid, i)
        self.food: list = []
        self.t = now
        self.acc = 0.0
        self.steps = 0
        for s in self.snakes.values():
            self._spawn(s, now)
        self._feed()

    def _cells(self) -> set:
        out = set()
        for s in self.snakes.values():
            if s.alive:
                out.update(s.body)
        return out

    def _spawn(self, s: Snake, now: float) -> None:
        busy = self._cells() | set(self.food)
        for _ in range(200):
            x = self.rng.randrange(3, self.w - 3)
            y = self.rng.randrange(2, self.h - 2)
            d = self.rng.choice(list(DIRS.values()))
            body = [(x - d[0] * k, y - d[1] * k) for k in range(ARENA_LEN)]
            ahead = [(x + d[0] * k, y + d[1] * k) for k in range(1, 5)]
            if all(0 <= cx < self.w and 0 <= cy < self.h and (cx, cy) not in busy for cx, cy in body + ahead):
                s.body, s.dir, s.queue, s.alive = body, d, [], True
                return
        s.back_at = now + 0.5   # (no room right now: try again shortly)

    def _feed(self) -> None:
        want = max(3, len(self.snakes) + 2)
        busy = self._cells() | set(self.food)
        tries = 0
        while len(self.food) < want and tries < 500:
            tries += 1
            c = (self.rng.randrange(self.w), self.rng.randrange(self.h))
            if c not in busy:
                self.food.append(c)
                busy.add(c)

    def turn(self, pid: str, d: str) -> bool:
        s = self.snakes.get(pid)
        if s is None or d not in DIRS:
            return False
        v = DIRS[d]
        last = s.queue[-1] if s.queue else s.dir
        if (v[0] == -last[0] and v[1] == -last[1]) or v == last or len(s.queue) >= 2:
            return v == last
        s.queue.append(v)
        return True

    def advance(self, now: float) -> bool:
        """Move on to `now`; True when anything moved."""
        dt = max(0.0, min(1.0, now - self.t))
        self.t = now
        self.acc += dt
        moved = False
        while self.acc >= ARENA_STEP:
            self.acc -= ARENA_STEP
            self.step(now)
            moved = True
        for s in self.snakes.values():
            if not s.alive and s.back_at and now >= s.back_at:
                self._spawn(s, now)
                moved = True
        return moved

    def step(self, now: float) -> None:
        self.steps += 1
        live = [s for s in self.snakes.values() if s.alive]
        heads = {}
        for s in live:
            if s.queue:
                s.dir = s.queue.pop(0)
            heads[s.pid] = (s.body[0][0] + s.dir[0], s.body[0][1] + s.dir[1])
        eats = {pid for pid, h in heads.items() if h in self.food}
        # every body after the move (a tail that moves away frees its cell, unless that snake eats)
        bodies = {}
        for s in live:
            b = [heads[s.pid]] + (s.body if s.pid in eats else s.body[:-1])
            bodies[s.pid] = b
        dead = {}
        for s in live:
            h = heads[s.pid]
            if not (0 <= h[0] < self.w and 0 <= h[1] < self.h):
                dead[s.pid] = None
                continue
            for o in live:
                cells = bodies[o.pid][1:] if o.pid == s.pid else bodies[o.pid]
                if h in cells:
                    dead[s.pid] = None if o.pid == s.pid else o.pid
                    break
        for pid in eats:
            if pid in dead:
                continue
            s = self.snakes[pid]
            s.food += 1
            s.score += 10
            self.food.remove(heads[pid])
        for s in live:
            if s.pid in dead:
                s.alive = False
                s.deaths += 1
                s.best = max(s.best, len(s.body))
                s.back_at = now + ARENA_RESPAWN
                killer = dead[s.pid]
                if killer and killer in self.snakes and killer not in dead:
                    self.snakes[killer].kills += 1
                    self.snakes[killer].score += 25
                # what it had eaten turns back into food, so the others can grow on it
                for c in s.body[::3]:
                    if 0 <= c[0] < self.w and 0 <= c[1] < self.h and c not in self.food:
                        self.food.append(c)
                s.body = []
            else:
                s.body = bodies[s.pid]
                s.best = max(s.best, len(s.body))
        self._feed()

    def view(self) -> dict:
        return {"w": self.w, "h": self.h, "food": [list(c) for c in self.food[:80]],
                "snakes": [{"pid": s.pid, "c": s.color, "alive": s.alive, "body": [list(c) for c in s.body],
                            "score": s.score, "len": len(s.body)} for s in self.snakes.values()]}

    def mine(self, pid: str, now: float) -> dict | None:
        s = self.snakes.get(pid)
        if s is None:
            return None
        return {"color": COLORS[s.color], "colorName": COLOR_NAMES[s.color], "alive": s.alive, "len": len(s.body),
                "score": s.score, "kills": s.kills, "deaths": s.deaths,
                "backIn": max(0, int((s.back_at - now) * 1000)) if not s.alive else 0}


def arena_points(score: int, best: int) -> int:
    return arcade_points(score, best)
