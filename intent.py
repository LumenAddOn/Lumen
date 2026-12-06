"""How your assistant understands a typed request by itself, with no AI.

parse(text, world) turns everyday wording ("push my overdue cardio stuff to next week", "flag this red
and bury it", "set new cards to 50/day for anking", "how many due tmrw") into the same tool calls the AI
makes (actions.py and assistant.TOOLS), a short question when it can't tell which deck, tag or cards you
mean, or a plain "I can't do that" with the closest thing it can do. Changes still go through the "Do it"
preview and are one undo step each; this module only decides what to propose.

Deck and tag words are matched against your own decks and tags (abbreviations like cardio, pharm and
micro, plurals, small typos), and AnKing-style collections are read the way AnKing is laid out: topics
under ^Systems come before resource branches (#B&B, #Sketchy) unless you name the resource.

Pure: no Anki and no Qt. `world` is a plain snapshot of the collection and the screen (assistant._world
builds it), so the corpus test runs the same code on a made-up collection.
"""

from __future__ import annotations

import datetime
import itertools
import re

# ====================================================================== words
# Short forms and slang, swapped before anything else is read (lowercase, whole words).
_SLANG = {
    "tmrw": "tomorrow", "tmr": "tomorrow", "tmrrw": "tomorrow", "tmw": "tomorrow", "tomoz": "tomorrow", "2moro": "tomorrow",
    "2morrow": "tomorrow", "tommorow": "tomorrow", "tomorow": "tomorrow", "tommorrow": "tomorrow", "tomrrow": "tomorrow",
    "2day": "today", "tdy": "today", "todays": "today's", "tomorrows": "tomorrow's", "tonite": "tonight", "rn": "now",
    "pls": "please", "plz": "please", "plox": "please", "thx": "thanks", "ty": "thanks", "tysm": "thanks",
    "u": "you", "ur": "your", "yr": "your", "r": "are", "n": "and", "b4": "before", "cuz": "because", "bc": "because",
    "abt": "about", "w/": "with", "w/o": "without", "wk": "week", "wks": "weeks", "nxt": "next", "mins": "minutes", "min": "minutes",
    "hr": "hour", "hrs": "hours", "sec": "second",
    "mon": "monday", "tue": "tuesday", "tues": "tuesday", "wed": "wednesday", "thu": "thursday", "thur": "thursday",
    "thurs": "thursday", "fri": "friday", "sat": "saturday", "sun": "sunday",
    "im": "i'm", "ive": "i've", "dont": "don't", "cant": "can't", "wont": "won't", "didnt": "didn't", "doesnt": "doesn't",
    "whats": "what's", "hows": "how's", "lemme": "let me", "gimme": "give me", "wanna": "want to", "gonna": "going to",
    "revs": "reviews", "reviws": "reviews", "reveiws": "reviews", "crads": "cards", "cardz": "cards", "dekc": "deck",
    "dek": "deck", "decs": "decks", "sus": "suspend", "susp": "suspend", "unsus": "unsuspend", "unsusp": "unsuspend",
    "resched": "reschedule", "pomo": "pomodoro", "settngs": "settings", "fltered": "filtered",
    "info": "info", "pic": "picture", "bday": "birthday",
    # "flag 'em all purple": a pronoun (typed "EM" in capitals stays a topic, emergency medicine), "outta my reviews"
    "em": "them", "'em": "them", "outta": "out of", "blu": "blue", "purp": "purple",
    "updtes": "updates", "updats": "updates", "upates": "updates", "udpates": "updates", "updaets": "updates",
}

# Words the typo fixer may correct *to* (things you ask for). Deck and tag words are never "fixed".
_VOCAB = (
    "suspend unsuspend suspended unsuspended bury buried unbury flag flagged unflag flags reschedule postpone postponed filter "
    "reset forget forgotten rename delete remove move create make build filtered custom study review reviews open show "
    "find search count undo revert add card cards deck decks tomorrow today tonight week weeks overdue leech leeches "
    "learning due red orange green blue pink turquoise purple focus timer pomodoro theme phone remote party sync stats "
    "statistics insights settings profile explain goal limit spread catch behind vacation break cram exam everything "
    "selected these those them tagged tags tag untag mark marked unmark failing failed missed wrong again easier "
    "tutorial schedule controller gamepad clicker browser browse highlighted current forecast retention streak weak "
    "progress yesterday monday tuesday wednesday thursday friday saturday sunday new limit daily minutes hours hour "
    "many much which customize update updates "
    "pine pines midnight glass sakura forest fjord ember "   # (themes: "pine" is not a typo of "pink", Sakura's colour)
    "cardiology cardiovascular pharmacology microbiology pathology physiology biochemistry immunology neurology "
    "endocrine respiratory renal hematology oncology gastrointestinal reproductive musculoskeletal psychiatry"
).split()
_VOCAB_SET = set(_VOCAB)

# Ordinary words a typo fixer must leave alone ("rest" is not "reset", "flat" is not "flag").
_COMMON = set((
    "a about above after again against all almost also am an and any anything are around as ask at away back bad be been "
    "before being best better between big both but by can could day days did do does doing done down each easy else "
    "even ever every few for from get gets getting give go goes going good got had has have having he her here him his "
    "how i if in into is it its just keep kind know last later least left less let like little long look looking lot "
    "made many may me mind more most much must my need never next no not now of off ok okay old on once one only or "
    "other our out over own part please put quick quite rather really rest right same say see seem set she should "
    "since so some something soon still such sure take taking tell than thank thanks that the their then there they "
    "thing things think this those though through till time to too try trying two up us use used very want was way we "
    "well were what when where which while who why will with without would yes yet you your mode more move most "
    "mark flat fine kind mind hard slow show snow test text best rest list lost post host most must cost case cast "
    "base bake cake take make made wake fake date data gate late rate fate hate mate note vote code mode node hide "
    "side wide ride bit fit hit kit sit wit bud buddy busy bunny burry fury jury very dear deer beer bear fear hear "
    "near year tear wear clear leach teach reach beach peach each speak reason season lesson person "
    # (one edit from a command word, and words a student types: "times" is not "timer", "read" is not "red",
    # "leaving" is not "learning", "pick" is not "pink", "parts" is not "party", "starts" is not "stats")
    "times timed tier tiger redo read reads reed real respect recover resolve care cared cares cord correct "
    "court counter country county deleted moved removed renamed created earlier falling filling filing filed filler "
    "gain greet leaving leading leaning leaking messed news parts partly pick picks picked pint pipe pipes process "
    "purpose shop shot starts stars state states status stays stream sitting suspect suspense tabs taps unto weed "
    "bread burn cream duck dock member members fund male mask market provide promise updated statin statins "
    # (past tenses: "everything i reviewed today" is not "i review today")
    "reviewed rescheduled"
).split())

_NUMW = {"zero": 0, "no": 0, "none": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
         "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
         "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40,
         "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}

_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
           "november", "december"]

FLAGS = ["no flag", "red", "orange", "green", "blue", "pink", "turquoise", "purple"]
_FLAG_WORDS = {"red": 1, "orange": 2, "yellow": 2, "green": 3, "blue": 4, "pink": 5, "turquoise": 6, "teal": 6,
               "cyan": 6, "purple": 7, "violet": 7}

# Words students use for the same subject or resource: any one of them finds decks and tags named with the others.
_GROUPS = [   # ("_" joins a two-word name)
    "cardio cardiac cardiology cardiovascular heart cv cvs", "renal kidney kidneys nephrology nephro",
    "pulm pulmo pulmonary pulmonology respiratory resp lung lungs", "gi gastro gastrointestinal gastroenterology",
    "heme hematology haematology haem", "hemeonc hematology_oncology", "onc oncology", "neuro neurology neuroscience neurosciences",
    "endo endocrine endocrinology", "repro reproductive reproduction", "msk musculoskeletal", "psych psychiatry behavioral behavioural",
    "immuno immunology", "micro microbiology", "biochem biochemistry", "pharm pharma pharmaco pharmacology", "path patho pathology",
    "phys physio physiology", "derm dermatology", "peds pediatrics paediatrics", "obgyn obstetrics gynecology", "surg surgery",
    "anat anatomy", "histo histology", "embryo embryology", "biostat biostats biostatistics epi epidemiology",
    "abx antibiotics antimicrobials", "hy highyield high_yield", "uw uworld", "fa firstaid", "bb b&b",
]
_SYN: dict = {}
for _g in _GROUPS:
    _ws = [x.replace("_", " ") for x in _g.split()]
    for _w in _ws:
        _SYN[_w] = [x for x in _ws if x != _w]


# resource branches in AnKing-style tags, by the words people use for them
_RESOURCES = {"sketchy": "sketchy", "pathoma": "pathoma", "b&b": "b&b", "boards and beyond": "b&b", "bootcamp": "bootcamp",
              "first aid": "firstaid", "firstaid": "firstaid", "uworld": "uworld", "amboss": "amboss", "pixorize": "pixorize",
              "physeo": "physeo", "ome": "ome", "lolnotacop": "lolnotacop", "costanzo": "costanzo", "kaplan": "kaplan"}


def _dl(a: str, b: str, cap: int = 3) -> int:
    """Edit distance with swapped neighbours counting once (optimal string alignment); `cap` stops early."""
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev2, prev = None, list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if prev2 is not None and i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        if min(cur) > cap:
            return cap + 1
        prev2, prev = prev, cur
    return prev[-1]


def _fix_word(w: str, protect: set) -> str:
    """A command word you mistyped ("suspnd", "resceduel", "tomorow"), or the word as it was."""
    if w in _SLANG:
        return _SLANG[w]
    if len(w) < 4 or w in _VOCAB_SET or w in _COMMON or not w.isalpha():
        return w
    if w in protect or _sing(w) in protect or w + "s" in protect or w + "es" in protect:
        return w
    cap = 1 if len(w) < 7 else 2
    best, bd = w, cap + 1
    for v in _VOCAB:
        if abs(len(v) - len(w)) > cap or (v[0] != w[0] and not (v[0] == w[1] and v[1] == w[0])):
            continue
        d = _dl(w, v, cap)
        if d < bd:
            best, bd = v, d
    return best if bd <= cap else w


_PROTECT_RE = re.compile(r"\"[^\"]*\"|'[^']*'|#?[\w&^.+-]+(?:::[\w&^.#+ -]*[\w&^.#+-])+|#[\w&^.+-]+|\b[A-Z][a-z]+[A-Z]\w*")
# Names you type are yours, never "fixed": a tag ("tag my leeches with redo", "add the redo tag to these") and a name
# after called/named/call it ("a filtered deck called Redo")
_NAME_RE = re.compile(r"(?i)\b(?:tag|tags|tagged|label|labels|labelled|labeled)\b[^,.;]*?\b(?:with|as)\s+(?:the\s+)?(?:tags?\s+)?"
                      r"(?P<a>[^,.;]+?)(?=\s+(?:and then|then|and also)\b|[,.;]|$)|"
                      r"\btag (?:it|this|that|them|these|those)(?: cards?| ones?)?\s+(?!with\b|as\b)(?P<e>[^\s,.;]+)|"
                      r"\btags?\s+(?:called\s+|named\s+)?(?P<b>[^\s,.;]+)|\b(?:add|put|stick|slap) (?:the |a |an )?(?P<c>[^\s,.;]+) tag\b|"
                      r"\b(?:called|named|titled|call it|name it)\s+(?P<d>[^,.;]+?)(?=\s+(?:and then|then)\b|[,.;]|$)")
# Contractions typed without the apostrophe keep their meaning when capitalised mid-sentence ("Pip, Im done"); the
# same word in capitals ("my IM cards") is a name
_CONTRACT = {"im", "ive", "dont", "cant", "wont", "didnt", "doesnt", "whats", "hows"}


def light(text: str) -> str:
    """Curly quotes, dashes, arrows and spacing tidied; nothing else (card text and questions keep your words)."""
    t = str(text or "")
    t = t.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    t = t.replace("\u2014", " - ").replace("\u2013", "-").replace("→", "->").replace("\u00a0", " ")
    return re.sub(r"\s+", " ", t).strip()


def normalize(text: str, protect: set | None = None) -> str:
    """light(), then slang and typos in command words fixed. Case is kept, and capitalised words after the
    first (deck names, drug names) are never "fixed"."""
    t = light(text)
    protect = protect or set()
    keep = [(m.start(), m.end()) for m in _PROTECT_RE.finditer(t)]
    for m in _NAME_RE.finditer(t):
        g = next(x for x in "abcde" if m.group(x) is not None)
        keep.append((m.start(g), m.end(g)))

    def kept(i: int) -> bool:
        return any(a <= i < b for a, b in keep)

    out, pos = [], 0
    for m in re.finditer(r"w/o\b|w/|[A-Za-z0-9']+", t):
        out.append(t[pos:m.start()])
        word = m.group(0)
        if kept(m.start()):
            out.append(word)
        elif m.start() > 0 and word[:1].isupper():
            low = word.lower()
            out.append(_SLANG[low].capitalize() if low in _CONTRACT and not word.isupper() else word)
        else:
            low = word.lower()
            fixed = _fix_word(low, protect)
            out.append(word if fixed == low else fixed)
        pos = m.end()
    out.append(t[pos:])
    return "".join(out)


def _numberize(low: str) -> str:
    """'fifty' -> '50', 'two hundred' -> '200', 'a couple' -> '2', 'twenty-five' -> '25'."""
    low = re.sub(r"\ba couple(?: of)?\b", "2", low)
    low = re.sub(r"\ba few\b", "3", low)
    low = re.sub(r"\ba dozen\b", "12", low)
    low = re.sub(r"\b(?:a|one) hundred\b", "100", low)
    low = re.sub(r"\bhalf an hour\b", "30 minutes", low)
    low = re.sub(r"\ban hour\b", "60 minutes", low)
    words = "|".join(sorted((k for k in _NUMW if k not in ("no", "none")), key=len, reverse=True))

    def tens(m: re.Match) -> str:
        return str(_NUMW[m.group(1)] + _NUMW[m.group(2)])

    low = re.sub(r"\b(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)[ -](one|two|three|four|five|six|seven|eight|nine)\b", tens, low)
    low = re.sub(r"\b(" + words + r") hundred\b", lambda m: str(_NUMW[m.group(1)] * 100), low)
    low = re.sub(r"\b(" + words + r")\b", lambda m: str(_NUMW[m.group(1)]), low)
    low = re.sub(r"\b(\d+) hundred\b", lambda m: str(int(m.group(1)) * 100), low)
    low = re.sub(r"\b(\d+(?:\.\d+)?) ?k\b", lambda m: str(int(round(float(m.group(1)) * 1000))), low)
    return low


def _amount(low: str) -> str:
    """_numberize, and a thousands comma read as one number ('1,000' -> '1000'; '957,1043' stays two)."""
    return _numberize(re.sub(r"\b(\d{1,3}),(?=\d{3}\b)", r"\1", low))


# ====================================================================== dates
def _today(world: dict) -> datetime.date:
    t = world.get("today")
    if isinstance(t, datetime.date):
        return t
    try:
        return datetime.date.fromisoformat(str(t))
    except (TypeError, ValueError):
        return datetime.date.today()


def day_label(today: datetime.date, n: int) -> str:
    if n == 0:
        return "today"
    if n == 1:
        return "tomorrow"
    d = today + datetime.timedelta(days=n)
    return f"{_WEEKDAYS[d.weekday()].capitalize()} {d.day} {_MONTHS[d.month - 1][:3].capitalize()}"


def when(low: str, today: datetime.date) -> dict | None:
    """The day a request names, in days from today: {"days": n, "label": ...}, or a spread {"range": "a-b"}."""
    low = _numberize(low)
    m = re.search(r"\bover (?:the )?(?:next |coming )?(\d{1,3}) (day|week)s?\b", low) or re.search(
        r"\bacross (?:the )?(?:next )?(\d{1,3}) (day|week)s?\b", low)
    if m:
        n = int(m.group(1)) * (7 if m.group(2) == "week" else 1)
        n = max(2, n)
        return {"range": f"1-{n}", "days": n, "label": f"over the next {n} days"}
    m = re.search(r"\bover (?:the )?(?:next |coming )?(week|month)\b", low) or re.search(r"\b(?:over|across|through(?:out)?) (?:the |this )week\b", low)
    if m:
        n = 30 if "month" in m.group(0) else 7
        return {"range": f"1-{n}", "days": n, "label": f"over the next {n} days"}
    m = re.search(r"\bbetween (\d{1,3}) and (\d{1,3}) days\b", low) or re.search(r"\b(\d{1,3}) ?(?:-|to) ?(\d{1,3}) days\b", low)
    if m:
        a, b = sorted((int(m.group(1)), int(m.group(2))))
        return {"range": f"{a}-{b}", "days": b, "label": f"in {a} to {b} days"}
    if re.search(r"\bday after tomorrow\b", low):
        return {"days": 2, "label": day_label(today, 2)}
    if re.search(r"\b(tomorrow|tomorrows)\b", low):
        return {"days": 1, "label": "tomorrow"}
    if re.search(r"\b(today|tonight|now|right away|this evening|this afternoon|later today)\b", low) and not re.search(r"\bfrom now\b", low):
        return {"days": 0, "label": "today"}
    m = re.search(r"\b(?:in |for |after )?(?:a|1) (week|month|fortnight)\b", low)
    if m and not re.search(r"\bnext week\b", low):
        n = {"week": 7, "month": 30, "fortnight": 14}[m.group(1)]
        return {"days": n, "label": f"in {n} days"}
    m = re.search(r"\b(\d{1,3}) ?(day|week|month)s?\b", low)
    if m:
        n = int(m.group(1)) * {"day": 1, "week": 7, "month": 30}[m.group(2)]
        return {"days": n, "label": day_label(today, n) if n < 7 else f"in {n} days"}
    if re.search(r"\bnext week\b", low):
        return {"days": 7, "label": "in 7 days"}
    if re.search(r"\bnext month\b", low):
        return {"days": 30, "label": "in 30 days"}
    m = re.search(r"\b(next |this |the )?weekend\b", low)
    if m:   # (Saturday; "next weekend" is a week later, as "next friday" is)
        n = (5 - today.weekday()) % 7 or 7
        if (m.group(1) or "").strip() == "next" and n < 7:
            n += 7
        return {"days": n, "label": day_label(today, n)}
    m = re.search(r"\b(next |this |on |by |until |till |til )?(" + "|".join(_WEEKDAYS) + r")\b", low)
    if m:
        target = _WEEKDAYS.index(m.group(2))
        n = (target - today.weekday()) % 7 or 7
        if (m.group(1) or "").strip() == "next" and n < 7:
            n += 7
        return {"days": n, "label": day_label(today, n)}
    months = "|".join(x[:3] + r"[a-z]*" for x in _MONTHS)
    m = re.search(r"\b(" + months + r")\.? (\d{1,2})(?:st|nd|rd|th)?\b", low) or re.search(
        r"\b(\d{1,2})(?:st|nd|rd|th)? (?:of )?(" + months + r")\b", low)
    if m:
        a, b = m.group(1), m.group(2)
        mon, dd = (a, b) if not a.isdigit() else (b, a)
        mi = next(i for i, x in enumerate(_MONTHS) if mon.startswith(x[:3])) + 1
        return _date_days(today, mi, int(dd))
    m = re.search(r"\b(?:the |on the |by the )(\d{1,2})(?:st|nd|rd|th)\b(?! (?:day|week|card|review|lecture))", low)
    if m:   # "the 30th": this month's, or next month's once it has passed
        d = int(m.group(1))
        y, mo = today.year, today.month
        if d < today.day:
            y, mo = (y + 1, 1) if mo == 12 else (y, mo + 1)
        try:
            n = (datetime.date(y, mo, d) - today).days
        except ValueError:
            return None
        return {"days": n, "label": day_label(today, n)}
    m = re.search(r"\b(\d{1,2})/(\d{1,2})\b", low)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        if a > 12 >= b:   # 25/12: day first
            a, b = b, a
        out = _date_days(today, a, b)
        alt = _date_days(today, b, a) if a != b and b <= 12 else None
        if out and alt:   # 3/12 is 12 Mar in the US and 3 Dec elsewhere: "alt" is the other, `forms` say each plainly
            out = dict(out, alt=alt, said=m.group(0), forms=(f"{_MONTHS[a - 1][:3]} {b}", f"{_MONTHS[b - 1][:3]} {a}"))
        return out
    return None


def _date_days(today: datetime.date, month: int, day: int) -> dict | None:
    try:
        d = datetime.date(today.year, month, day)
    except ValueError:
        return None
    if d < today:
        try:
            d = datetime.date(today.year + 1, month, day)
        except ValueError:
            return None
    n = (d - today).days
    return {"days": n, "label": day_label(today, n)}


# ====================================================================== your decks and tags
def _comp_words(comp: str) -> str:
    """A deck or tag part as words: '05_Beta_blockers_5' -> 'beta blockers', '^Systems' -> 'systems'."""
    c = comp.lower().lstrip("#^!$")
    if re.match(r"^\d+_[a-z]", c):   # AnKing's numbered parts ("05_Beta_blockers_5"); "Week 4" keeps its number
        c = re.sub(r"_\d+$", "", c[c.index("_") + 1:])
    c = re.sub(r"[_\-./]+", " ", c)
    return re.sub(r"\s+", " ", c).strip()


def _squash(s: str) -> str:
    return re.sub(r"[^a-z0-9&]", "", s.lower())


def _sing(w: str) -> str:
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 3 and w.endswith("es") and w[-3] in "sxz":
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


class _Index:
    """Your decks and tags as paths of words, built once per snapshot (cached on the tag list)."""

    def __init__(self, decks: list, tags: list) -> None:
        self.decks = [(int(d["id"]), str(d["name"]), bool(d.get("filtered"))) for d in decks]
        self.deck_paths = [(name, [_comp_words(p) for p in name.split("::")]) for _did, name, _f in self.decks]
        self.tag_paths = []
        self.words: set[str] = set()
        seen = set()
        for t in tags:
            if t.startswith(("!", "AnkiHub_")):
                continue
            parts = t.split("::")
            comps = []
            for p in parts:
                comps.append(_comp_words(p))
            self.tag_paths.append((t, comps))
            for c in comps:
                if c not in seen:
                    seen.add(c)
                    self.words.update(c.split())
        for _n, comps in self.deck_paths:
            for c in comps:
                self.words.update(c.split())
        # each distinct tag part once, with where it appears: a typed word is compared with a few thousand parts,
        # not every part of every tag (AnKing has tens of thousands of tags)
        self.comp_at: dict = {}
        for pi, (_t, comps) in enumerate(self.tag_paths):
            for pos, c in enumerate(comps):
                self.comp_at.setdefault(c, []).append((pi, pos))
        self.word_comps = [c for c in self.comp_at if c and not c.isdigit()]
        self.exact = {t.lower(): t for t, _c in self.tag_paths}
        self.memo: dict = {}   # topic look-ups already done (a request is read by several rules)


_cache: dict = {"key": None, "ix": None}


def _index(world: dict) -> _Index:
    decks, tags = world.get("decks") or [], world.get("tags") or []
    key = (id(tags), len(tags), tuple((d.get("id"), d.get("name")) for d in decks))
    if _cache["key"] != key:
        _cache.update(key=key, ix=_Index(decks, tags))
    return _cache["ix"]


def _expand(w: str) -> list[str]:
    out = [w] + _SYN.get(w, [])
    s = _sing(w)
    if s != w:
        out += [s] + _SYN.get(s, [])
    return out


def _word_hit(w: str, comp: str, exp: list | None = None) -> int:
    """How well one typed word names one part of a deck or tag path (0 = not at all). `exp`: _expand(w), done once."""
    if not comp:
        return 0
    cw = comp.split()
    sq = _squash(comp)
    best = 0
    for e in exp if exp is not None else _expand(w):
        if comp == e or sq == _squash(e):
            return 100
        if e in cw or _sing(e) in [_sing(x) for x in cw]:
            best = max(best, 90)
        elif len(e) >= 3 and (sq.startswith(_squash(e)) or any(x.startswith(e) for x in cw)):
            best = max(best, 82 if e == w else 78)
    if best:
        return best
    if len(w) >= 5:
        for x in cw:
            if len(x) >= 5 and x[0] == w[0] and _dl(w, x, 2) <= (1 if len(w) < 8 else 2):
                return 60
    return 0


def _match_tags(words: list[str], ix) -> dict:
    """_match over your tags, through the index of distinct tag parts (same result, far fewer comparisons)."""
    per = []
    for w in words:
        exp = _expand(w)
        best: dict = {}
        for comp in (ix.comp_at if w.isdigit() else ix.word_comps):
            sc = _word_hit(w, comp, exp)
            if not sc:
                continue
            for pi, pos in ix.comp_at[comp]:
                old = best.get(pi)
                if old is None or sc > old[0] or (sc == old[0] and pos < old[1]):
                    best[pi] = (sc, pos)
        if not best:
            return {}
        per.append(best)
    out: dict = {}
    for pi in set(per[0]).intersection(*per[1:]):
        full = ix.tag_paths[pi][0]
        total = sum(p[pi][0] for p in per)
        deepest = max(p[pi][1] for p in per)
        node = "::".join(full.split("::")[: deepest + 1])
        score = total / len(words) - 2 * deepest * (0 if len(words) > 1 else 1)
        if score > out.get(node, 0):
            out[node] = score
    return out


def _phrase_words(phrase: str) -> list[str]:
    """Words of a topic phrase, with two-word names kept together ('first aid', 'beta blockers' stays two words)."""
    p = phrase.lower().replace("&", " & ").replace("b & b", "b&b")
    p = re.sub(r"\bboards and beyond\b", "b&b", p)
    p = re.sub(r"\bfirst aid\b", "firstaid", p)
    p = re.sub(r"\bhigh[ -]?yield\b", "highyield", p)
    p = re.sub(r"\bheme[ /-]?onc\b", "hemeonc", p)
    p = re.sub(r"\bob[ /-]?gyn\b", "obgyn", p)
    p = re.sub(r"\bstep (\d)\b", r"step\1", p)
    return [w for w in re.split(r"[^a-z0-9&]+", p) if w and w not in _TOPIC_STOP]


def _match(words: list[str], paths: list) -> dict:
    """{path: score} for paths in which every typed word names a part; the path is cut after the deepest part
    named, so "renal pharm" finds Renal::Pharmacology and "cardio" finds Cardiovascular (with everything under it)."""
    out: dict = {}
    if not words:
        return out
    for full, comps in paths:
        parts = full.split("::")
        deepest, total = -1, 0
        for w in words:
            hit, at = 0, -1
            for i, c in enumerate(comps):
                s = _word_hit(w, c)
                if s > hit:
                    hit, at = s, i
            if not hit:
                break
            total += hit
            deepest = max(deepest, at)
        else:
            node = "::".join(parts[: deepest + 1])
            score = total / len(words) - 2 * deepest * (0 if len(words) > 1 else 1)
            if score > out.get(node, 0):
                out[node] = score
    return out


def _broadest(nodes: dict) -> dict:
    """Drop a match that sits inside another match (the parent already includes it)."""
    keep = {}
    for n in sorted(nodes, key=lambda x: (x.count("::"), x.lower())):
        if not any(n.lower().startswith(k.lower() + "::") for k in keep):
            keep[n] = nodes[n]
    return keep


def _is_anking(tag: str) -> bool:
    return bool(re.match(r"^#?AK_", tag))


def _resource_branch(tag: str) -> str:
    """'#AK_Step1_v12::#Sketchy::Micro' -> 'sketchy' (a resource branch), else ''."""
    parts = tag.split("::")
    if len(parts) > 1 and _is_anking(parts[0]) and parts[1].startswith("#"):
        return _squash(parts[1])
    return ""


def find_topic(phrase: str, world: dict, decks_only: bool = False, tags_only: bool = False) -> dict:
    """Decks and tags a topic phrase names: {"decks": [...], "tags": [...], "words": [...]}."""
    ix = _index(world)
    key = (phrase, decks_only, tags_only)
    if key not in ix.memo:
        if len(ix.memo) > 400:
            ix.memo.clear()
        ix.memo[key] = _find_topic(phrase, world, ix, decks_only, tags_only)
    got = ix.memo[key]
    return {"decks": list(got["decks"]), "tags": list(got["tags"]), "words": list(got["words"])}


def _find_topic(phrase: str, world: dict, ix, decks_only: bool, tags_only: bool) -> dict:
    words = _phrase_words(phrase)
    out = {"decks": [], "tags": [], "words": words}
    if not words:
        return out
    if not tags_only:
        hits = _match(words, [(n, c) for n, c in ix.deck_paths])
        hits = {n: s for n, s in hits.items() if s >= 75}
        if hits:
            top = max(hits.values())
            hits = {n: s for n, s in hits.items() if s >= top - 12}
        out["decks"] = sorted(_broadest(hits), key=lambda n: (-hits[n], n.lower()))
    if not decks_only:
        hits = _match_tags(words, ix)
        hits = {n: s for n, s in hits.items() if s >= 75}
        if hits:
            top = max(hits.values())
            hits = {n: s for n, s in hits.items() if s >= top - 12}
        named_res = {_RESOURCES[w] for w in words if w in _RESOURCES}
        if named_res:   # "sketchy micro": only that resource's branch
            hits = {n: s for n, s in hits.items() if _resource_branch(n) in named_res or not _is_anking(n)}
        elif any("^systems" in n.lower() for n in hits):   # AnKing: topics live in ^Systems, resources are subsets
            hits = {n: s for n, s in hits.items() if not _resource_branch(n)}
        # a match on just the version root ("#AK_Step1_v12" for "step1") only counts when nothing deeper matched
        deep = {n: s for n, s in hits.items() if not (_is_anking(n) and "::" not in n)}
        if deep and len(words) > 1:
            hits = deep
        out["tags"] = sorted(_broadest(hits), key=lambda n: n.lower())
    return out


def find_deck(phrase: str, world: dict, normal_only: bool = False, filtered_only: bool = False) -> dict:
    """The deck a phrase names: {"name": full} when it's clear, {"choices": [...]} when several fit, {} if none."""
    ix = _index(world)
    p = re.sub(r"\s+", " ", phrase.strip().strip("\"'").strip())
    p = re.sub(r"\s*(?:>|›|/)\s*", "::", p) if "::" not in p and re.search(r"\s(?:>|›)\s", p) else p
    decks = [(n, c) for (did, n, f), (_n, c) in zip(ix.decks, ix.deck_paths)
             if not (normal_only and f) and not (filtered_only and not f)]
    if not p:
        return {}
    for n, _c in decks:   # exactly, or a full path
        if n.lower() == p.lower() or n.lower().replace(" ", "") == p.lower().replace(" ", ""):
            return {"name": n, "how": "exact"}
    leaf = [n for n, _c in decks if n.split("::")[-1].lower() == p.lower()]
    if len(leaf) == 1:
        return {"name": leaf[0], "how": "exact"}
    if len(leaf) > 1:
        return {"choices": sorted(leaf, key=lambda n: (n.count("::"), n.lower()))[:4]}
    words = _phrase_words(p)
    hits = _match(words, decks)
    hits = {n: s for n, s in hits.items() if s >= 70}
    if not hits:
        return {}
    top = max(hits.values())
    best = sorted((n for n, s in hits.items() if s >= top - 6), key=lambda n: (n.count("::"), n.lower()))
    # a parent and its own subdeck both fit ("step 1"): the parent
    best = [n for n in best if not any(n.lower().startswith(b.lower() + "::") for b in best if b != n)]
    if len(best) == 1:
        sq = _squash(p)
        parts = best[0].split("::")   # its own name, or its path from any level ("step 1 cardio")
        names = [_squash(x) for x in parts] + [_squash(" ".join(parts[i:])) for i in range(len(parts))]
        how = "prefix" if any(x.startswith(sq) for x in names if x) else "fuzzy"
        return {"name": best[0], "how": how}
    return {"choices": best[:4]}


def exact_deck(phrase: str, world: dict) -> str | None:
    """The one deck whose full name, or own name, is exactly this phrase (any case, spacing or plural)."""
    want = _squash(phrase)
    if not want:
        return None
    ix = _index(world)
    full = [n for _d, n, _f in ix.decks if _squash(n.replace("::", " ")) == want]
    if len(full) == 1:
        return full[0]
    leaf = [n for _d, n, _f in ix.decks if _squash(n.split("::")[-1]) in (want, _squash(_sing(phrase.lower())))]
    if len(leaf) == 1 and not find_topic(phrase, world, tags_only=True)["tags"]:   # (a subdeck's name that's also a topic: both)
        return leaf[0]
    return None


def find_tag_path(text: str, world: dict) -> dict:
    """A tag written as a path ('#step1::micro', 'step1/renal', 'Pharm::ATP_yield'): {"tag"} or {"choices"}."""
    ix = _index(world)
    t = text.strip().strip("\"'").strip()
    if t.lower() in ix.exact:   # exact (any case) wins
        return {"tag": ix.exact[t.lower()]}
    parts = [p for p in re.split(r"::|/", t) if p.strip()]
    want = [_comp_words(p) for p in parts]
    if not want or not want[-1]:
        return {}
    # only tags with a part like the last one typed can match the whole path
    last = want[-1]
    exp = [_expand(x) for x in (last.split() or [last])]
    cands = sorted({pi for comp in ix.comp_at if comp
                    and (max(_word_hit(x, comp, e) for x, e in zip(last.split() or [last], exp)) >= 75
                         or last.replace(" ", "") in comp.replace(" ", ""))
                    for pi, _pos in ix.comp_at[comp]})
    hits: dict = {}
    for full, comps in (ix.tag_paths[pi] for pi in cands):
        i, at, total = 0, -1, 0
        for w in want:
            found = False
            while i < len(comps):
                s = max(_word_hit(x, comps[i]) for x in (w.split() or [w])) if w else 0
                if w and (s >= 75 or w.replace(" ", "") in comps[i].replace(" ", "")):
                    found, at, total, i = True, i, total + max(s, 80), i + 1
                    break
                i += 1
            if not found:
                break
        else:
            node = "::".join(full.split("::")[: at + 1])
            hits[node] = max(hits.get(node, 0), total / len(want))
    if not hits:
        return {}
    hits = _broadest(hits)
    sysm = {n: s for n, s in hits.items() if "^systems" in n.lower()}
    if sysm and not any(_squash(p) in _RESOURCES.values() for p in parts):
        hits = sysm
    if len(hits) == 1:
        return {"tag": next(iter(hits))}
    top = max(hits.values())
    best = sorted((n for n, s in hits.items() if s >= top - 5), key=lambda n: n.lower())
    return {"tag": best[0]} if len(best) == 1 else {"choices": best[:4]}


def short_tag(tag: str) -> str:
    return re.sub(r"^#?AK_Step\d_v\d+::", "", tag).replace("::", " › ").lstrip("^#").replace("_", " ")


def short_deck(name: str) -> str:
    return name.replace("::", " › ")


def q_tag(tag: str) -> str:
    return '"tag:' + tag.replace('"', '\\"') + '"'


def q_deck(name: str) -> str:
    return '"deck:' + name.replace('"', '\\"') + '"'


def _or(terms: list[str]) -> str:
    terms = [t for t in terms if t]
    if not terms:
        return ""
    return terms[0] if len(terms) == 1 else "(" + " OR ".join(terms) + ")"


def _and(*parts: str) -> str:
    return " ".join(p for p in parts if p)


# ====================================================================== which cards
# Filters that need today's date (_dated). What they got wrong on another day: "the cards i missed on monday", "...this
# month", "...in the last 3 days". Anki finds cards by the day you pressed Again on them (rated:N:1, up to a year back),
# so a day or span it can name is searched; any other ("last month", "on the 3rd", "a while ago") is asked about, never
# read as today. And cards not studied for a time ("haven't studied in 2 weeks"): reviewed cards with no answer since.
_AGAIN_DID = (r"\b(?:failed|missed(?! (?:my |the |all |some |a )?(?:reviews?|reviewing|study|studying|anki|days?|sessions?)\b)|"
              r"(?:got|get) (?:\w+ )?wrong|(?:pressed|hit)\s+(?:again\s+)?on|pressed again|messed up|bombed|blanked on)\b")
_PAST_WHEN = re.compile(
    r"(?<!\bto )(?<!\buntil )(?<!\btill )(?<!\bfor )(?<!\bby )(?<!\bnext )(?<!\bbefore )(?<!\bafter )(?<!\bfrom )(?<!\bdue )(?<!\bagain )"
    r"(?<!\bon )(?<!\blast )(?<!\bthis )(?<!\bpast )(?<!\bthe )(?<!\bmy )"
    r"(?:\b(?:(?P<pre>on|last|this past|this|past) )?(?P<wd>" + "|".join(_WEEKDAYS) + r")\b"
    r"(?:'s (?:study session|review session|session|reviews?|studying)\b|(?!'s| (?:deck|lectures?|class|session|block|quiz|exam|cards?)\b))"
    r"|\b(?P<ago>\d+|an?|one|two|three|four|five|six|seven|eight|nine|ten|a couple of|a few|few|couple of|several) (?P<agou>days?|weeks?|months?) ago\b"
    r"|\b(?:in |over |during |within )?(?P<the>the )?(?P<lp>last|past) (?P<n>\d+ |two |three |four |five |six |seven |eight |nine |ten |few |couple (?:of )?)?"
    r"(?P<unit>days?|weeks?|months?|years?)\b"
    r"|\bthis (?P<this>month|year|weekend|morning|afternoon|evening)\b|\blast (?:weekend|night)\b|\bover the weekend\b|\bthe other day\b"
    r"|\bsince (?:(?P<slast>last )?(?P<swd>" + "|".join(_WEEKDAYS) + r")|(?P<syd>yesterday)|the (?P<snth>\d{1,2})(?:st|nd|rd|th)?)\b"
    r"|\bsince \w+|\bearlier (?:this|last) (?:week|month)\b|\bin (?:a while|ages|a long time)\b"
    r"|\bon the (?P<nth>\d{1,2})(?:st|nd|rd|th)?\b"
    r"|\bin (?P<mon>january|february|march|april|june|july|august|september|october|november|december)\b(?! \d)"
    r"|\b(?:on |in )?(?:january|february|march|april|june|july|august|september|october|november|december)\b(?: \d{1,2}(?:st|nd|rd|th)?)?)")
_NUM_WORDS = r"\d+|an?|one|two|three|four|five|six|seven|eight|nine|ten"
_STALE_FOR = (r"(?: (?:them|it|those|these|any))?(?: (?:in|for)(?: (?:the )?(?:last|past))? (?:a while|ages|forever|a (?:long )?time|days|weeks|"
              r"months|years|" + _NUM_WORDS + r"|few|couple|several|over)| (?:in |for )?(?:while|ages|forever|long time)| (?:lately|recently))\b")
_STALE = re.compile(r"\b(?:haven't|havent|have not|didn't|didnt|did not|not) (?:seen|studied|reviewed|done|touched|looked at)(?=" + _STALE_FOR + r")"
                    r"(?: (?:them|it|those|these|any))?(?: (?:in|for))?(?: (?:the )?(?:last|past))?"
                    r"(?: (?P<n>" + _NUM_WORDS + r") (?P<u>days?|weeks?|months?|years?)\b| (?:a )?(?:while|ages|forever|(?:long )?time)\b|"
                    r" (?:few|couple|several|over)\b(?: \w+)?| (?:days|weeks|months|years)\b| (?:lately|recently)\b)?")
_UNIT_DAYS = {"day": 1, "week": 7, "month": 30, "year": 365}


def _dated(low: str, today: datetime.date) -> list:
    """The filters a phrase names that need today's date: [(search, words, span)]. The search is "?when" ("?stale") for a
    day or span Anki can't search (asked about)."""
    out = []
    a = re.search(_AGAIN_DID, low)
    m = None
    if a:
        # the day of what they got wrong is said with it: "the cards i failed today red so i can look at them on friday" is
        # today's (friday is when they look), as is anything after "so", "to", "with", "and i'll" ("...to study on saturday")
        rest = low[a.end():]
        days = "|".join(_WEEKDAYS) + r"|today|yesterday"
        both = re.match(r"\s+(?:(?:it|them|those|these)\s+)?(?:today|yesterday|tonight)\s*(?:and|or|&|\+|,(?=\s*(?:on )?(?:" + days
                        + r")\b[^.;]*?\b(?:and|or)\b))\s*(?:on |the )?(?:" + days + r"|\d)", rest)
        # ("yesterday and today" is one search; "yesterday and on monday" is two days, asked about)
        if both and re.fullmatch(r"\s+(?:(?:it|them|those|these)\s+)?(?:today\s*(?:and|or|&|\+)\s*yesterday|yesterday\s*(?:and|or|&|\+)\s*today)",
                                 both.group(0)) and not re.match(r"\w", rest[both.end():]):
            out.append(("rated:2:1", "you pressed Again since yesterday", (a.end(), a.end() + both.end())))
        elif both:
            out.append(("?when", "", (a.end(), a.end() + both.end())))
        elif not re.match(r"\s+(?:(?:it|them|those|these)\s+)?(?:today|yesterday|tonight)\b", rest):
            stop = re.search(r"[,;]|\bso (?:that |i\b|we\b|they\b)|\b(?:because|cause|cuz) (?:i'll|i will|i want|i need|i'm going|i have to)\b|"
                             r"\b(?:then|to|until|till)\b|\b(?:and|but) (?:i|i'll|i'd|we|then)\b", rest)
            # ("blanked on friday", "pressed again on monday": the verb's "on" is the day's)
            text = low[:a.start()] + re.sub(r"\S", "x", low[a.start():a.end() - 3]) + low[a.end() - 3:] if low[a.end() - 3:a.end()] == " on" else low
            m = _PAST_WHEN.search(text, a.end() - 2 if text is not low else a.end(), a.end() + stop.start() if stop else len(low))
    if m:
        span = (a.start() if text is not low else m.start(), m.end())   # (the whole "blanked on friday", or "blanked" is left as a topic)
        k = n = None   # (k: one day, k days ago; n: the last n days)
        g = m.groupdict()
        if re.match(r"\s*(?:,|and|or|&|\+)\s*(?:on )?(?:" + "|".join(_WEEKDAYS) + r"|yesterday|today|the \d)", low[m.end():]):
            g = {}   # ("on monday and tuesday": two days, asked about)
        if g.get("wd"):
            back = (today.weekday() - _WEEKDAYS.index(g["wd"])) % 7
            # ("last monday" may be this week's or last week's, and on a Monday "on monday" may be today: asked)
            k = back if back and (g["pre"] or "on") in ("on", "this past", "past") else None
        elif g.get("ago") and g["agou"].startswith("day"):
            k = _NUMW.get(g["ago"], 1 if g["ago"] in ("a", "an") else int(g["ago"]) if g["ago"].isdigit() else None)
        elif g.get("lp"):
            num = (g["n"] or "").strip()
            num = 1 if not num else _NUMW.get(num, int(num) if num.isdigit() else None)
            unit = g["unit"].rstrip("s")
            # ("last month" may be October; "the past month", "the last 2 months", "last week" are counted back from today)
            if num and unit != "year" and not (unit == "month" and g["lp"] == "last" and not g["the"] and not g["n"]):
                n = num * _UNIT_DAYS[unit]
        elif g.get("this") == "month" or (g.get("mon") and _MONTHS.index(g["mon"]) + 1 == today.month):   # ("in november" in November)
            n = today.day
        elif g.get("nth") or g.get("snth"):   # ("on the 20th": this month's, or last month's when it hasn't come yet)
            d = int(g["nth"] or g["snth"])
            y, mo = (today.year, today.month) if d <= today.day else ((today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1))
            try:
                back = (today - datetime.date(y, mo, d)).days
            except ValueError:
                back = None
            k, n = (back, None) if g["nth"] else (None, back + 1 if back is not None else None)
        elif g.get("swd") or g.get("syd"):   # ("since monday": monday to today; "since last monday" may be either monday, asked)
            back = 1 if g["syd"] else (today.weekday() - _WEEKDAYS.index(g["swd"])) % 7
            n = back + 1 if back and not g["slast"] else None
        if k == 0:
            out.append(("rated:1:1", "you pressed Again on today", span))
        elif k and k <= 364:
            out.append((f"rated:{k + 1}:1 -rated:{k}:1", f"you pressed Again on {day_label(today, -k) if k > 1 else 'yesterday'}", span))
        elif n and n <= 365:
            since = g["swd"] or g["syd"] or g["snth"]
            out.append((f"rated:{n}:1", "you pressed Again " + ("this month" if g["this"] or g["mon"] else
                                                                  f"since {day_label(today, 1 - n)}" if since and n > 2 else
                                                                  "since yesterday" if since else f"in the last {n} days"), span))
        else:
            out.append(("?when", "", span))
    st = _STALE.search(low)
    if st:
        n = _NUMW.get(st.group("n") or "", 1 if st.group("n") in ("a", "an") else int(st.group("n")) if (st.group("n") or "").isdigit() else 0)
        days = n * _UNIT_DAYS[st.group("u").rstrip("s")] if n else 0
        out.append((f"-is:new -rated:{days}", f"you haven't studied in {days} days", st.span()) if 0 < days <= 365 else ("?stale", "", st.span()))
    return out


# Filters a request can add, as (pattern, search, words for the preview)
_FILTERS = [
    (r"\bleech(?:es|y)?\b", "tag:leech", "leeches"),
    (r"\b(?:i )?(?:keep|always|constantly|still|repeatedly) (?:fail|failing|miss|missing|forget|forgetting|get(?:ting)? wrong|messing up|screwing up|bombing)\b"
     r"|\b(?:struggl\w*|problem cards?|trouble ?(?:cards?|makers?)|(?:hard|difficult|tough) (?:ones|cards)|toughest|hardest|worst)\b",
     "(tag:leech OR prop:lapses>=4)", "you keep failing"),
    (r"\b(?:got|get|getting|marked|answered|pressed) (?:wrong|again)\b.*\btoday\b|\b(?:wrong|miss|missed|fail|failed|again)\b.*\btoday\b|\btoday'?s? (?:misses|missed|mistakes|fails|wrong)"
     # "everything i failed", "the ones i got wrong" with no day: today's, as "show me what i missed" is
     r"|\b(?:cards?|ones|everything|stuff|things|what|those|all)\s+(?:that\s+)?i(?:'ve| have)?\s+(?:just\s+)?(?:failed|missed|got (?:\w+ )?wrong|"
     r"(?:pressed|hit)\s+(?:again\s+)?on|pressed again|messed up|bombed|blanked on)\b(?!.*\b(?:yesterday|this week|lately|recently|past week)\b)",
     "rated:1:1", "you pressed Again on today"),
    (r"\b(?:got|get|getting) (?:wrong|again)\b.*\byesterday\b|\b(?:wrong|missed|failed)\b.*\byesterday\b", "rated:2:1 -rated:1:1",
     "you pressed Again on yesterday"),
    (r"\b(?:got|get|getting) (?:wrong|again)\b.*\b(?:this week|lately|recently|past week)\b|\b(?:wrong|missed|failed)\b.*\b(?:this week|lately|recently|past week)\b",
     "rated:7:1", "you pressed Again on this week"),
    (r"\boverdue\b|\bbacklog\b|\bpast due\b|\blate (?:cards|reviews)\b", "prop:due<0", "overdue"),
    (r"\bdue tomorrow\b|\btomorrow'?s (?:cards|reviews)\b", "prop:due=1", "due tomorrow"),
    (r"\bdue (?:today|now)\b|\btoday'?s (?:cards|reviews)\b", "is:due", "due today"),
    (r"\b(?:new|unseen|unstudied|unlearned|never (?:seen|studied)|(?:haven't|havent|have not) (?:seen|studied|started|learned)(?: yet)?"
     r"(?!" + _STALE_FOR + r"))\b(?! deck| filtered| folder| tag| name)(?! cards? (?:a|per) day)", "is:new", "new"),
    (r"\b(?:learning|relearning)\b(?! steps)", "is:learn", "learning"),
    (r"\b(?:currently |already )?suspended\b", "is:suspended", "suspended"),
    (r"\bburied\b", "is:buried", "buried"),
    (r"\b(?:red)[ -]?flag(?:ged|s)?\b|\bflagged red\b|\bred ones\b", "flag:1", "red-flagged"),
    (r"\b(?:orange)[ -]?flag(?:ged|s)?\b|\bflagged orange\b|\borange ones\b", "flag:2", "orange-flagged"),
    (r"\b(?:green)[ -]?flag(?:ged|s)?\b|\bflagged green\b|\bgreen ones\b", "flag:3", "green-flagged"),
    (r"\b(?:blue)[ -]?flag(?:ged|s)?\b|\bflagged blue\b|\bblue ones\b", "flag:4", "blue-flagged"),
    (r"\b(?:pink)[ -]?flag(?:ged|s)?\b|\bflagged pink\b|\bpink ones\b", "flag:5", "pink-flagged"),
    (r"\b(?:turquoise)[ -]?flag(?:ged|s)?\b|\bflagged turquoise\b|\bturquoise ones\b", "flag:6", "turquoise-flagged"),
    (r"\b(?:purple)[ -]?flag(?:ged|s)?\b|\bflagged purple\b|\bpurple ones\b", "flag:7", "purple-flagged"),
    (r"\bflagged\b", "-flag:0", "flagged"),
    (r"\bmarked\b(?! as)", "tag:marked", "marked"),
    (r"\bmature\b", "prop:ivl>=21", "mature"),
    (r"\byoung\b", "is:review prop:ivl<21", "young"),
    (r"\badded yesterday\b", "added:2 -added:1", "added yesterday"),
    # ("the cards i added" is today's; "...i added on monday", "...last week", "...3 days ago" is another day it can't
    # read here, so those words are left to ask about, never read as today)
    (r"\badded today\b|\bi (?:just )?added today\b|\b(?:new ones|cards|ones|everything|what) i (?:just )?added\b"
     r"(?!\s+(?:yesterday|this|last|on|since|before|after|during|over|back|recently|earlier|ago|a|an|one|two|three|four|five|six|"
     r"seven|eight|nine|ten|few|couple|several|\d+|in (?:the |a )?(?:last|past|first|\d|week|month|year)|"
     r"(?:mon|tues?|wed(?:nes)?|thu(?:rs)?|fri|sat(?:ur)?|sun)(?:day)?|jan(?:uary)?|feb(?:ruary)?|march|apr(?:il)?|may|june?|"
     r"july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b)",
     "added:1", "added today"),
    (r"\badded (?:this|in the last) week\b", "added:7", "added this week"),
    (r"\badded (?!in the last week)(?:in |over |during )?(?:the )?(?:last|past) (?:week|7 days|seven days)\b", "added:7", "added in the last 7 days"),
    (r"\b(?:reviewed|studied|did) today\b", "rated:1", "you reviewed today"),
]
# words that never name a deck or tag
_TOPIC_STOP = set((
    "a an the my your our all any every everything each some of in on at to into from for about with without by as "
    "and or but card cards note notes stuff things thing ones one questions question items material content topics topic "
    "deck decks tag tags tagged that this these those them it its they their i i'm me you please pls just only also "
    "too really very now right all of section part subject subjects things related relating regarding concerning around "
    "re is are be been being was were do does did done have has had will would can could should may might must shall "
    "what which who whom whose how when where why if then than so such not no yes ok okay cards' entire whole full "
    "bunch lot lots load loads ton tons few couple several many much more most less least other another again "
    "own same new old mine thing's s t reviews rotation showing giving looking bad heavy busy going gonna rest remaining left leftover "
    "progress topics anymore literally cannot can't another seriously honestly haven't havent touched setup "
    "ok yet even instead rather alone untouched anyway subdeck subdecks there "
    # chatter around a request ("could you maybe...", "...tho", "tomorrow evening"): never a topic. ("im" is not here: a
    # typed "im" is already "i'm", so "IM" in capitals is internal medicine, a topic to find or ask about)
    "maybe tho though lol lmao like while evening morning afternoon night basically honestly wait kinda sorta guess "
    "think idk pretty super times containing contain contains mentioning mention mentions saying says i've ive"
).split())
# words in a request that are about what to do, not which cards
_CMD_WORDS = set((
    "suspend suspended unsuspend unsuspended bury buried unbury flag flagged unflag reschedule postpone push pushed "
    "move moved put file send transfer shift drag reset forget forgotten wipe restart tag label untag mark unmark "
    "find search show look pull list open count how many number total see get give display browse study review drill "
    "quiz practice cram do make create build set change switch turn enable disable start stop pause delete remove "
    "rename add take bring hide skip snooze clear keep failing fail miss missing missed wrong got getting again "
    "forgetting struggling struggle overdue due tomorrow today tonight later next week weeks day days month back "
    "out until till til lock unlock activate deactivate release free leeches leech red orange green blue pink "
    "turquoise purple yellow all every filtered custom session want need would like let lets let's can could "
    "can't don't please help me i'm i'd i'll ill id gonna wanna mind kindly quickly asap immediately actually "
    "failed press pressed slap stick throw chuck whack toss dump nuke yeet ditch shelve stash bump chill "
    "reviewed reviewing studied studying rescheduled "
    "basically just hey yo pip so ok okay well um uh hmm also and then after before up away off out down over "
    "into onto later soon anymore any more for good forever permanently temporarily good easy hard "
    "learning learn mature young new unseen marked selected highlighted current these those them it this that "
    "keep always constantly still repeatedly cards card stuff ones things deck decks tagged tags tag about on in "
    "everything everywhere stack pile bunch spread spreading drowning swamped overwhelmed behind backlog piling help never"
).split())


_NUMBERED = {"week", "day", "block", "unit", "chapter", "module", "lecture", "lec", "part", "session", "step", "exam", "test",
             "quiz", "lesson", "topic", "system", "rotation", "phase", "semester", "term", "year", "ms", "m"}


def _strip_topic(phrase: str) -> str:
    """What's left of a phrase once request words and filters are gone: the topic ('cardio', 'beta blockers')."""
    p = phrase.lower()
    for _q, _l, (a, b) in sorted(_dated(p, datetime.date.today()), key=lambda x: -x[2][0]):
        p = p[:a] + " " + p[b:]
    for pat, _q, _l in _FILTERS:
        p = re.sub(pat, " ", p)
    p = re.sub(r"\b(?:i|you) (?:keep|always) \w+\b", " ", p)
    # "3 days", "20 cards" are amounts, but "step 2 cards" and "week 3 reviews" are a step and a week
    p = re.sub(r"\b(\d+)\s*(days?|weeks?|months?|cards?|reviews?|minutes?|mins?)\b",
               lambda m: m.group(1) + " " if m.group(2)[:4] in ("card", "revi") and m.string[:m.start()].split()[-1:]
               and m.string[:m.start()].split()[-1] in _NUMBERED else " ", p)
    p = re.sub(r"\b(?:" + "|".join(_WEEKDAYS) + r")(?:'s)?\b", " ", p)
    words = [w for w in re.split(r"[^a-z0-9&#^:_'-]+", p) if w]
    keep: list[str] = []
    prev = ""
    for i, w in enumerate(words):   # a number right after a name stays with it ("step 1", "week 4", "block 3")
        nxt = words[i + 1] if i + 1 < len(words) else ""
        if w in _NUMBERED and nxt.isdigit() and len(nxt) <= 3:
            keep.append(w)
        elif w.isdigit() and len(w) <= 3 and prev and prev == (keep[-1] if keep else ""):
            keep.append(w)
        elif len(w) == 1 and w.isalpha() and w != "i" and prev and prev == (keep[-1] if keep else "") \
                and (not nxt or nxt in _TOPIC_STOP or nxt in _CMD_WORDS):
            keep.append(w)   # "hepatitis a", "vitamin d", "hep c": the letter is part of the name
        elif w in ("and", "or") and keep and prev == keep[-1] and nxt and nxt not in _CMD_WORDS and nxt not in _TOPIC_STOP:
            keep.append(w)   # "pharm and cardio": two topics (_split_topics), not the one called "pharm cardio"
        elif w not in _CMD_WORDS and w not in _TOPIC_STOP and not w.isdigit():
            keep.append(w)
        prev = w
    return " ".join(keep).strip(" -'")


def _split_topics(topic: str) -> list[str]:
    parts = re.split(r"\s*(?:,|\band\b|\bor\b|\bplus\b|&(?!b)|\+)\s*", topic)
    return [p.strip() for p in parts if p.strip()]


def _topic_query(topic: str, world: dict, text_ok: bool = True, tags_only: bool = False, decks_only: bool = False) -> dict | None:
    """A topic phrase as a search: {"query", "label", "where"} from your decks and tags, else card text."""
    if not topic:
        return None
    pieces, labels, where, missing, texts = [], [], [], [], []
    for t in _split_topics(topic):
        dk = find_deck(t, world) if "::" in t and not t.startswith("#") and not tags_only else {}
        if dk.get("how") == "exact":   # "Pharmacology::Antibiotics" is a deck's own full name: that deck
            pieces.append(q_deck(dk["name"]))
            labels.append(short_deck(dk["name"]))
            where.append("deck " + short_deck(dk["name"]))
            continue
        if "::" in t or t.startswith("#"):
            tp = find_tag_path(t, world)
            if tp.get("tag"):
                pieces.append(q_tag(tp["tag"]))
                labels.append(short_tag(tp["tag"]))
                where.append("tag " + short_tag(tp["tag"]))
                continue
            if tp.get("choices"):
                return {"choices": tp["choices"], "kind": "tag", "phrase": t}
            dk = find_deck(t, world)
            if dk.get("name"):
                pieces.append(q_deck(dk["name"]))
                labels.append(short_deck(dk["name"]))
                where.append("deck " + short_deck(dk["name"]))
                continue
            missing.append(t)
            continue
        exact = None if tags_only else exact_deck(t, world)
        if not exact and decks_only:   # "the antibiotics subdeck": a deck, though a tag has the name too
            exact = find_deck(t, world).get("name")
        if exact:   # they typed a deck's own name: that deck
            pieces.append(q_deck(exact))
            labels.append(short_deck(exact))
            where.append("deck " + short_deck(exact))
            continue
        found = find_topic(t, world, tags_only=tags_only)
        terms = [q_deck(d) for d in found["decks"]] + [q_tag(x) for x in found["tags"]]
        if len(terms) > 16:   # a very common word: a wildcard on it rather than dozens of tags
            terms = [q_deck(d) for d in found["decks"]] + ['"tag:*' + "*".join(found["words"]) + '*"']
        if terms:
            pieces.append(_or(terms))
            labels.append(_nice(t))
            where += ["deck " + short_deck(d) for d in found["decks"]] + ["tag " + short_tag(x) for x in found["tags"]]
        elif text_ok and not tags_only:
            raw = [x for x in re.split(r"[^a-z0-9&'-]+", t.lower()) if x]
            words = [w for w in _phrase_words(t) if len(w) > 1]
            if len(raw) <= 5 and any(len(x) == 1 or x.isdigit() for x in raw) and any(len(x) > 1 and not x.isdigit() for x in raw):
                # "hepatitis b", "week 3", "type 1 diabetes": those words, whole (a wildcard would also find hepatitis A,
                # C and E, or every week)
                term = '"w:' + " ".join(raw) + '"'
            elif words:
                term = " ".join(_text_term(w) for w in words) if len(words) > 1 and not _is_phrase(t) else _text_term(" ".join(words))
            else:
                continue
            pieces.append(term)
            texts.append((t, term))
            labels.append(f"“{t}”")
            where.append("card text with the words " + term.replace('"w:', "\u201c").replace('"', "\u201d", 1) if term.startswith('"w:')
                         else "card text " + term)
        else:
            missing.append(t)
    if missing and not pieces:
        return {"missing": missing}
    if not pieces:
        return None
    return {"query": _or(pieces) if len(pieces) > 1 else pieces[0], "label": " and ".join(labels), "where": where,
            "missing": missing, "text": texts, "found": len(pieces) - len(texts)}


def _is_phrase(t: str) -> bool:
    return len(t.split()) <= 3


def _text_term(words: str) -> str:
    """Card text: 'beta blockers' -> beta*blocker (also finds beta-blocker, betablockers)."""
    w = words.strip().lower()
    parts = [_sing(x) for x in w.split()]
    if len(parts) == 1:
        return parts[0] if len(parts[0]) > 3 else f'"{parts[0]}"'
    return "*".join(parts)


def _nice(t: str) -> str:
    t = t.strip()
    return t[:1].upper() + t[1:] if t.islower() else t


def _filters(low: str, spans: bool = False, today: datetime.date | None = None) -> tuple:
    """The filters a phrase names: (searches, labels), and with `spans` where each was said."""
    qs, labels, at = [], [], []
    seen_flag = False
    dated = _dated(low, today or datetime.date.today())
    said_day = any(d[0].startswith(("rated:", "?when")) for d in dated)
    for pat, q, lab in _FILTERS:
        if said_day and q in ("rated:1:1", "rated:2:1 -rated:1:1", "rated:7:1"):   # (the day they said: "since yesterday" is not yesterday's)
            continue
        m = re.search(pat, low)
        if m:
            if q == "-flag:0" and seen_flag:   # ("red flagged" also says "flagged")
                continue
            if q.startswith("flag:") or q == "-flag:0":
                seen_flag = True
            if q == "is:new" and re.search(r"\bnew (?:deck|filtered|folder|tag|name|card:)", low):
                continue
            if q == "is:suspended" and re.search(r"\bunsuspend", low):
                continue
            qs.append(q)
            labels.append(lab)
            at.append(m.span())
    for q, lab, span in dated:
        if q not in qs:
            qs.append(q)
            labels.append(lab)
            at.append(span)
    # "my red and green flags": each colour in the list is its own set
    for lm in re.finditer(r"\b" + _COLOURS + r"(?:\s*(?:,|and|or|&)\s*" + _COLOURS + r")+(?=[ -]?(?:flagged|flags|ones)\b)|"
                          r"(?<=\bflagged )" + _COLOURS + r"(?:\s*(?:,|and|or|&)\s*" + _COLOURS + r")+", low):   # ("flagged red or blue")
        for cm in re.finditer(_COLOURS, lm.group(0)):
            q = f"flag:{_FLAG_WORDS[cm.group(0)]}"
            if q not in qs:
                qs.append(q)
                labels.append(cm.group(0) + "-flagged")
                at.append((lm.start() + cm.start(), lm.start() + cm.end()))
    # "due tomorrow" also says "due"; "red flags" also says "flagged"
    for drop, when_ in (("is:due", "prop:due=1"), ("(tag:leech OR prop:lapses>=4)", "rated:1:1"), ("rated:1", "rated:1:1"),
                        ("tag:leech", "(tag:leech OR prop:lapses>=4)")):
        if drop in qs and when_ in qs:
            i = qs.index(drop)
            qs.pop(i), labels.pop(i), at.pop(i)
    return (qs, labels, at) if spans else (qs, labels)


# Between two filters, a word that lists them: "my leeches and the new ones", "leeches, red flags": two sets of cards
# (either one), where "red-flagged leeches" or "overdue new cards" is one set (both at once)
_LISTED = re.compile(r",|&|\+|\b(?:and|or|plus|as well as|along with)\b")
_POSTFIX = ("you ", "due ", "added ")


def _filter_set(low: str, today: datetime.date | None = None) -> tuple:
    """The filters a phrase names, as one search and the words for it: ("(tag:leech OR is:new)", "leeches and new cards")."""
    qs, labels, at = _filters(low, spans=True, today=today)
    if not qs:
        return "", ""
    order = sorted(range(len(qs)), key=lambda i: at[i])
    groups: list = []
    both = re.search(r"\b(?:that|which) (?:are|were|is|have been)\b", low)   # ("cards that are new and red-flagged": both)
    for k, i in enumerate(order):
        gap = low[at[order[k - 1]][1]:at[i][0]] if k else ""
        if k and not both and _LISTED.search(gap):
            groups.append([i])
        elif groups:
            groups[-1].append(i)
        else:
            groups.append([i])
    query = _or([_paren(_and(*(qs[i] for i in sorted(g)))) for g in groups]) if len(groups) > 1 else _and(*(qs[i] for i in sorted(groups[0])))
    return query, " and ".join(_group_words([labels[i] for i in sorted(g)]) for g in groups)


def _listed_apart(low: str, topic: str) -> bool:
    """Filters and a topic listed as two sets ("my leeches and cardio", "cardio cards and my leeches"), not one set
    described twice ("my renal leeches", "leeches in cardio")."""
    spans = _filters(low, spans=True)[2]
    ws = topic.split()
    if not spans or not ws or re.search(r"\b(?:that|which) (?:are|were|is)\b", low):
        return False
    first = re.search(r"\b" + re.escape(ws[0]) + r"\b", low)
    last = None
    for last in re.finditer(r"\b" + re.escape(ws[-1]) + r"\b", low):
        pass
    if not first or not last:
        return False
    f0, f1 = min(a for a, _b in spans), max(b for _a, b in spans)
    gap = low[f1:first.start()] if f1 <= first.start() else low[last.end():f0] if last.end() <= f0 else ""
    return bool(_LISTED.search(gap))


def _group_words(labs: list) -> str:
    """One set of cards in words: ["leeches", "red-flagged"] -> "red-flagged leeches", ["new"] -> "new cards"."""
    adj = [x for x in labs if not x.startswith(_POSTFIX) and x not in ("leeches", "you keep failing")]
    post = (["you keep failing"] if "you keep failing" in labs else []) + [x for x in labs if x.startswith(_POSTFIX) and x != "you keep failing"]
    return " ".join(adj + ["leeches" if "leeches" in labs else "cards"] + post)


# Words that leave cards out: "all my leeches except antibiotics", "everything but the leeches", "renal without the new
# ones", "but keep the antibiotics". (A "but" alone is only one after everything/all/cards: "flag it but bury it" is two requests.)
_EXCEPT = re.compile(r"\s*,?\s*\b(?:except(?: for)?|excluding|exclude|other than|apart from|aside from|besides|without(?: the)?|not including|"
                     r"save for|but (?:not|skip|without|except(?: for)?|excluding|exclude|don't touch)|(?:but|and) (?:keep|leave)|"
                     # "the renal cards that aren't new", "micro? not the bacteria ones"
                     r"(?:that|which) (?:aren't|arent|are not|isn't|isnt|is not|weren't|were not)|(?<=[?,.] )not(?= (?:the|my|any|those)\b)|"
                     r"(?<=\bcards )not(?= (?:the|my|any|those)\b)|"
                     r"(?<=\beverything )but|(?<=\ball )but|(?<=\bcards )but(?= (?:the|my|any|those)\b)|(?<=\bones )but(?= (?:the|my|any|those)\b))\b\s*")

# ("that card about digoxin" is one to find, but "this card from pharm" or "that card on renal" is still the one on screen)
_THIS = r"\b(?:this|current) (?:card|one|note|question|flashcard)\b|" \
        r"\bthat (?:card|one|note|question|flashcard)\b(?! (?:about|containing|mentioning|regarding|that (?:says|mentions|is about))\b)|" \
        r"\bthe card (?:i'?m|im|i am) (?:on|looking at|seeing)\b|\bcurrent card\b|" \
        r"\bthe (?:card|note|question|flashcard)\b(?! (?:about|on|with|that|for|containing|mentioning|called|where|which|in|from)\b)"
_SEL = r"\b(?:the |my )?(?:selected|highlighted|chosen|ones i (?:selected|picked|highlighted|chose))(?: cards?| ones| notes?)?\b|\bmy selection\b|\bwhat i (?:selected|picked)\b"
_THESE = r"\b(?:these|those|them|they|it|that|this|the same ones|same cards|these cards|those cards|these ones|those ones)\b"


def target(phrase: str, world: dict, carry: dict | None = None, default_this: bool = False,
           allow_all: bool = False, text_ok: bool = True, strict: bool = False, named: bool = False) -> dict:
    """Which cards a phrase means: {"query", "label", "shown"} or {"ask": ...} or {} (none said).

    carry: the cards an earlier part of this request (or your last change) was about, for "it", "them".
    strict: for a change, card text from leftover words is asked about, not searched (_loose_text).
    named: the request already names cards outside this phrase ("tomorrow's reviews"), as a filter would."""
    low = phrase.lower()
    w = world
    ex = _EXCEPT.search(low)
    if ex:   # "everything but the leeches", "renal but not the new ones": these cards, minus those
        keep = target(low[:ex.start()], w, carry, default_this, allow_all, text_ok, strict, named)
        if not keep.get("query"):
            return keep
        out_words = re.sub(r"\b(?:alone|untouched|out|as (?:it is|they are|is))\b", " ", low[ex.end():]).strip()
        # (a deck or tag it can't find is asked about, not searched for as card text: a typo there would leave
        # nothing out, and change the very cards they wanted left alone)
        out = target(out_words, w, None, text_ok=False) if out_words else {}
        if not out.get("query"):
            return out if out.get("ask") else {"ask": "unknown_topic", "missing": [re.sub(r"\s+", " ", _strip_topic(out_words) or out_words) or "the rest"]}
        lab = _lower(out["label"])
        return _target(_and(_paren(keep["query"]), "-" + _paren(out["query"])), f"{keep['label']} except {lab}",
                       f"{keep['shown']}, except {_lower(out['shown'])}")
    card = w.get("card") or None
    filt, flabels = _filters(low, today=_today(w))
    if "?when" in filt or "?stale" in filt:   # ("the cards i missed last month": a day it can't search, asked about, never today's)
        return {"ask": "when" if "?when" in filt else "stale"}
    fq, fwords = _filter_set(low, _today(w))   # (the same filters as one search: "my leeches and the new ones" is either set)
    topic = _strip_topic(low)
    # UWorld / AMBOSS question IDs
    m = re.search(r"\b(uworld|uw|amboss|qid|question ids?)\b(?:\s+(?:cards?|questions?|ids?|qids?|numbers?|nos?\.?|#))?[\s:#]*((?:\d{2,6}[\s,]*(?:and\s+)?)+)", low) \
        or re.search(r"\b(uworld|uw|amboss)\b[^0-9]{0,40}?[:#-]\s*((?:\d{2,6}[\s,]*(?:and\s+)?)+)$", low)
    if m:
        filt = [f for f in filt if not f.startswith("rated:")]
        bank = {"uw": "uworld", "uworld": "uworld", "amboss": "amboss"}.get(m.group(1), "qid")
        ids = re.findall(r"\d{2,6}", m.group(2))
        q = f"{bank}:{','.join(ids)}"
        label = f"{'UWorld' if bank == 'uworld' else 'AMBOSS' if bank == 'amboss' else 'question'} {', '.join(ids)}"
        return _target(_and(q, *filt), label + _flab(flabels, pre=" · "))
    everything = r"\b(?:everything|all (?:my |of my |the )?(?:cards|reviews|notes)|every card|all of them|whole collection|entire collection)\b"
    # the card on screen, unless the words name other cards: a topic, a filter ("suspend my leeches" while reviewing), or
    # "them" for cards an earlier part named ("find my leeches and suspend them")
    them = carry and carry.get("same") and re.search(r"\b(?:them|those|these|they)\b", low)
    plus = card and re.search(r"\b(?:this|it)(?: card| one| note)?\s*(?:,|&|\+|\band|\bplus|\bas well as|\balong with)\s+(?:also |all )?(?=(?:my|the|all|every)\b)", low)
    if plus and (filt or topic):   # "suspend this and my leeches": the card on screen, and those
        more = target(low[:plus.start()] + " " + low[plus.end():], w, None, False, allow_all, text_ok, strict, named)
        if more.get("query"):
            return _target(_or([f"cid:{card['cid']}", _paren(more["query"])]), "this card and " + _lower(more["label"]))
    # one card said with the deck it lives in ("move the card from pharm to shelf" while reviewing): the one on screen,
    # never every card in that deck
    one = card and re.search(r"\bthe (?:card|note|question|flashcard)\s+(?:from|in)\b", low) and not re.search(_ABOUT, low)
    if re.search(_THIS, low) or one or (default_this and card and not topic and not filt and not them and not re.search(_SEL, low)
                                 and not (allow_all and re.search(everything.replace("|all of them", ""), low))):   # ("suspend everything" on a card)
        if card:
            note = re.search(r"\b(?:this|the|current) note\b", low)
            q = f"nid:{card['nid']}" if note else f"cid:{card['cid']}"
            return _target(q, "this note" if note else "this card")
        if w.get("selected") and re.search(r"\bthis\b", low):
            return _target("lumen:selected", "the selected cards")
        # with no card on screen, "find that card on digoxin" can only be one to look for (a change still asks which one:
        # every card that mentions it is more than "that card")
        if strict or not topic or not re.search(r"\bthat (?:card|one|note|question|flashcard) (?:on|with|about|for|in)\b", low):
            return {"ask": "this_card"}
    if re.search(_SEL, low):
        if w.get("selected"):
            return _target(_and("lumen:selected", fq), "the selected cards" + (" · " + fwords if fwords else ""))
        return {"ask": "selected"}
    bare_pron = re.search(_THESE, re.sub(r"\b(?:this|that|the current) (?:deck|folder)\b", " ", low)) and not topic   # ("this deck" is below)
    if carry and carry.get("same") and not topic and not filt and not re.search(_THIS + "|" + _SEL, low):
        return _target(_paren(carry["query"]), carry.get("label") or "those cards", carry.get("shown"))
    if bare_pron:
        if carry and carry.get("query"):
            return _target(_and(_paren(carry["query"]), fq), carry.get("label") or "those cards", carry.get("shown"))
        if w.get("selected") and re.search(r"\b(?:these|those|them|they)\b", low):
            return _target(_and("lumen:selected", fq), "the selected cards")
        if card and re.search(r"\b(?:it|this|that)\b", low):
            return _target(f"cid:{card['cid']}", "this card")
    deck_m = re.search(r"\b(?:this|current|the current) deck\b|\bthis folder\b|\bin here\b", low)
    if deck_m and (w.get("deck") or w.get("folder")):
        d = w.get("folder") if re.search(r"folder|here", deck_m.group(0)) and w.get("folder") else w.get("deck")
        return _target(_and(q_deck(d), fq), fwords + f" in {short_deck(d)}" if fwords else short_deck(d),
                       None, where=["deck " + short_deck(d)])
    tagged = bool(re.search(r"\btagged\b|\bwith (?:the )?tags?\b|\btags? (?:called|named)\b", low))
    if topic and (tagged or re.search(r"\btag\b", low)):   # "the high yield tag": a tag named exactly that, if there's one
        sq = _squash(topic)
        named = [t for t, _c in _index(w).tag_paths if _squash(t) == sq]
        if len(named) == 1:
            return _target(_and(fq, q_tag(named[0])), (fwords + " tagged " if fwords else "Cards tagged ")
                           + short_tag(named[0]), where=["tag " + short_tag(named[0])])
    if re.search(r"\b(?:cards?|ones|everything|what|stuff|things|notes?) i (?:just )?added\b", low) and not any("added:" in f for f in filt):
        return {}   # ("the cards i added last week", "...on monday": a day it can't read here, so which cards is asked)
    decky = not tagged and re.search(r"\b(?:sub)?decks?\b", low)
    tq = _topic_query(topic, w, text_ok=text_ok, tags_only=tagged, decks_only=bool(decky)) if topic else None
    if tq and tq.get("choices"):
        return {"ask": "tag_choice", "choices": tq["choices"], "phrase": tq["phrase"]}
    if tq and tq.get("missing") and not tq.get("query"):
        return {"ask": "unknown_topic", "missing": tq["missing"]}
    if tq and strict and tq.get("text") and not re.search(_ABOUT, low):
        loose, offer = _loose_text(tq, bool(filt) or named, w)
        if loose:   # (a change to cards that merely contain a leftover word: ask what it is instead)
            return {"ask": "unknown_topic", "missing": loose, "containing": offer}
    if tq and fq and _listed_apart(low, topic):   # "my leeches and cardio": either set
        return _target(_or([_paren(fq), _paren(tq["query"])]), f"{fwords} and {tq['label']} cards", where=tq["where"])
    if tq:
        label = (fwords + " in " + tq["label"]) if fwords else f"{tq['label']} cards"
        return _target(_and(fq, tq["query"]), label, where=tq["where"])
    if filt:
        return _target(fq, fwords)
    if allow_all and re.search(everything, low):
        # ("everything i reviewed": some of them, said in words it can't read, so it asks rather than take all of them)
        if re.search(r"\b(?:everything|cards|reviews|notes|card|them)\s+(?:that\s+)?(?:i|i've|i'd|you)\s+(?!(?:have|own)\b|got\s*$)[a-z]", low):
            return {}
        return _target("deck:*", "all your cards")
    return {}


def _paren(q: str) -> str:
    return q if re.fullmatch(r"\S+", q) or (q.startswith("(") and q.endswith(")")) else f"({q})"


def _flab(labels: list[str], pre: str = "", post: str = "") -> str:
    if not labels:
        return ""
    lab = labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + " and " + labels[-1]
    if lab.startswith(("you ", "due ", "added ")):   # "cards due tomorrow", not "due tomorrow cards"
        return pre + "cards " + lab + post.replace(" cards", "")
    if labels[-1] in ("leeches", "you keep failing"):   # ("leeches cards")
        post = post.replace(" cards", "")
    return pre + lab + post


# Card text they asked for in so many words ("cards about digoxin", "mentioning kussmaul"); other card text in a change is
# a word left over after the decks, tags and filters were read, which may be chatter ("em", "tho", "evening")
_ABOUT = r"\b(?:about|containing|contains?|mentioning|mentions?|saying|says|that say|with the words?|with the term|regarding|on the topic of)\b"


def _loose_text(tq: dict, filtered: bool, world: dict) -> tuple:
    """The leftover words a change would search card text for, when that is a guess: a 1 to 3 letter word ("em"
    is in most cards), words beside cards already named (a filter, a deck or tag), or a phrase with a word that is
    a deck or tag on its own ("renal blu", "heart failure"). ([phrases], whether "cards containing" it is worth
    offering); [] when the card text is the whole of what they named ("suspend my hepatitis b cards", "week 3")."""
    out, offer = [], True
    for part, term in tq["text"]:
        short = term.startswith('"') and not term.startswith('"w:') and len(term) <= 5
        alone = not term.startswith('"w:') and any(
            not x.isdigit() and len(x) > 2 and (find_topic(x, world)["decks"] or find_topic(x, world)["tags"])
            for x in re.split(r"[^a-z0-9&'-]+", part.lower()))
        if short or filtered or tq.get("found") or alone:
            out.append(part)
            offer = offer and not (short or filtered or tq.get("found"))
    return out, offer


def _target(q: str, label: str, shown: str | None = None, where: list | None = None) -> dict:
    label = label.strip()
    label = label[:1].upper() + label[1:] if label and not label.startswith(("the ", "this ")) else label
    if shown is None:
        shown = label
        if where:
            more = len(where) - 3
            shown += " (" + ", ".join(where[:3]) + (f", +{more} more" if more > 0 else "") + ")"
    return {"query": q, "label": label, "shown": shown}


# ====================================================================== the plan
def _step(tool: str, args: dict, shown: str | None = None, title: str = "") -> dict:
    s = {"tool": tool, "args": args}
    if shown:
        s["shown"] = shown
    if title:
        s["title"] = title
    return s


def _do(steps: list, title: str, intent: str, text: str = "", chips: list | None = None) -> dict:
    return {"kind": "do", "steps": steps, "title": title, "intent": intent, "text": text, "chips": chips or []}


def _say(text: str, chips: list | None = None, intent: str = "say", needs_ai: bool = False) -> dict:
    return {"kind": "say", "steps": [], "text": text, "chips": chips or [], "intent": intent, "title": "", "needs_ai": needs_ai}


def _ask(text: str, chips: list, intent: str) -> dict:
    return {"kind": "ask", "steps": [], "text": text, "chips": chips, "intent": intent, "title": ""}


def _none() -> dict:
    return {"kind": "none", "steps": [], "text": "", "chips": [], "intent": "", "title": ""}


def chip(label: str, ask: str | None = None) -> dict:
    return {"label": label, "ask": ask or label}


# "don't suspend my pharm cards", "i don't want to reset this card", "never reset my anking deck": a request NOT to do
# something. Only verbs that change things count, so the ways of asking to suspend ("never show me X again",
# "don't want to see X again", "stop showing me X") and "don't forget to ..." are still read as requests, and
# "but don't touch X" leaves X out (_EXCEPT).
_NEG_VERB = (r"(?:suspend|unsuspend|bury|unbury|flag|unflag|reset|forget(?! to\b)|move|delete|remove|erase|wipe|clear|reschedule|"
             r"postpone|push|delay|defer|tag|untag|label|mark|unmark|rename|change|set|touch|make(?! me\b)|create|add|undo|"
             r"(?:start|begin|open|launch|run)(?! (?:the |any |a )?games?\b)|turn (?:on|off)|put|send|shift|lock|unlock|disable|enable|pause|start over|do (?:it|that|this|anything))\b")
_NEG = re.compile(r"(?<!\bwhy )(?<!\bbut )\b(?:don't|dont|do not|never|no need to|please don't|please do not)\s+"
                  r"(?:(?:you |ever |even )?(?:want|need|wanna)(?: you)?(?: to)?\s+|ever\s+|even\s+|you\s+)?" + _NEG_VERB)


def _neg(c: str) -> bool:
    """A request not to do something (see _NEG)."""
    return bool(_NEG.search(c))


_COLOURS = r"(?:red|orange|green|blue|pink|turquoise|purple)"

# How a reason starts: "i always forget it", "i'm sick of it", "they're due tomorrow". Said beside a request, it says why,
# not what to do, so it is never a request of its own (_parse)
_WHY = (r"(?:i(?:'ve| have)? (?:failed|missed|got|always|never|already|just|hate|can't|cant|been)|i'll|i will|"
        r"i'm (?:done|sick|tired|over|bored|so)|it's|its|they're|theyre|that's|thats|this (?:one )?is|these are)\b")
# a part whose "it" is a feature the part before named: "...try focus mode, turn it on", "the timer is annoying, turn it off"
_FEATURE_IT = (r"(?:(?:can|could|would) you |please )?(?:(?:turn|switch|put) (?:it|that) on|turn on (?:it|that)|"
               r"(?:start|begin|run|set up|try) (?:it|one|that)|(?:enable|activate) (?:it|that)|"
               r"(?:turn|switch|shut|put) (?:it|that) off|(?:turn|switch|shut) off (?:it|that)|"
               r"(?:stop|kill|pause|end|cancel|disable|deactivate|get rid of|mute|silence) (?:it|that))(?: please| for me| now)?")
_FEATURE_OFF = (r"(?:(?:can|could|would) you |please )?(?:(?:turn|switch|shut|put) (?:it|that) off|(?:turn|switch|shut) off (?:it|that)|"
                r"(?:stop|kill|pause|end|cancel|disable|deactivate|get rid of|mute|silence) (?:it|that))(?: please| for me| now)?")
_TIMER_N = r"(?:the|my|this|that) (?:(?:study|pomodoro|focus) )?(?:timer|pomodoro)"
# a complaint about the timer itself ("the timer is annoying", "i'm done with the timer"): said alone, it wants the timer stopped
_TIMER_GRIPE = (r"(?:ugh,? |honestly,? )?(?:" + _TIMER_N + r" (?:is|keeps|'s)(?: so| really| too| super| kinda)? (?:annoying|beeping|ringing|going off|"
                r"distracting|stressing me out|stressful|loud|too much|pointless|useless)(?: me)?|"
                r"i(?:'m| am) (?:so |really )?(?:done with|sick of|tired of|over) " + _TIMER_N + r"|"
                r"i (?:really )?(?:hate|can't stand|cant stand) " + _TIMER_N + r")[.!]*")


_SPLIT = re.compile(
    r"\s*(?:;|\.\s+(?=[a-z])|,?\s+and then\s+|,?\s+then\s+|,\s*and also\s+|\s+and also\s+|,?\s+after that\s+|,?\s+afterwards\s+|"
    r",?\s+plus\s+(?=\w+ (?:it|them|those|these)\b)|,\s+(?=(?:and\s+)?(?:then\s+)?(?:actually,?\s+)?(?:also\s+)?"
    # (", i want to reset the new ones too": a second request, not more cards for the first)
    r"(?:i(?:'d| would)? (?:also |just )?(?:want|need|like|wanna)(?: you)?(?: to)?\s+|(?:can|could) you (?:also )?|please\s+)?"
    r"(?:just\s+|only\s+|instead\s+|rather\s+)?(?:suspend|unsuspend|bury|"
    r"flag|move|tag|reset|open|make|turn|start|add|undo|show|find)\b(?! (?:and|or)\b))|"
    # "suspend my leeches but don't flag them": the part not to do is its own clause (and is left out)
    r",?\s+(?:and\s+|but\s+)?(?=(?:please\s+)?(?:don't|do not|never)\s+(?:want to\s+)?(?!touch\b)" + _NEG_VERB + r")|"
    # "suspend this, i failed it too many times", "ditch the sketchy pharm stuff, i'm done with it": why, not what (_parse)
    r",\s*(?=" + _WHY + r"))\s*", re.I)
_AND_VERB = re.compile(
    r",?\s+(?:and|but)\s+(?!(?<=but\s)skip\b)(?=(?:please )?(?:also )?(?:just )?(?:suspend|unsuspend|bury|unbury|flag|unflag|reschedule|postpone|push|move|reset|forget|tag|"
    r"untag|label|mark|unmark|rename|delete|make|create|build|open|study|set|change|turn|add|undo|hide|skip|snooze|send|file|start|"
    r"pause|stop|show|put|go)\b(?! (?:and|or)\b))", re.I)


def _clauses(text: str) -> list[str]:
    """'Flag this red and bury it, then open stats' -> three requests (case kept)."""
    parts: list = []
    for p in (x for x in _SPLIT.split(text) if x and x.strip()):
        # a reason that says the day stays with the change it dates ("postpone my reviews, it's my birthday tomorrow")
        if parts and re.match(_WHY, p, re.I) and re.search(r"\b" + _DAY_WORD + r"\b", p, re.I) \
                and re.search(_RESCHEDULE_VERBS, parts[-1], re.I) and not re.search(r"\b" + _DAY_WORD + r"\b", parts[-1], re.I):
            parts[-1] += ", " + p
        else:
            parts.append(p)
    out = []
    for p in parts:
        # "flag this red and bury it": split on "and" only when a new request starts after it
        out += [x.strip(" ,.") for x in _AND_VERB.split(p) if x.strip(" ,.")]
    # "flag this blue and my leeches red": two flags, each on its own cards
    two = []
    for c in out:
        # ("flag this purple and my red flags green": the second part names its cards by a flag, and has its own colour;
        # "flag my red and blue flags purple" is one set)
        m = re.fullmatch(r"(?i)(?P<a>(?:flag|mark|colou?r)\b.+?\b(?P<c1>" + _COLOURS + r"))\s*(?:,|\band)\s+(?!(?:also\s+)?(?:flag|mark)\b)"
                         r"(?!(?:the |my )?(?:" + _COLOURS + r")\b(?![ -]?(?:flags|flagged|ones)\b.*\b" + _COLOURS + r"$))(?P<b>.+?\b(?:" + _COLOURS + r"))", c)
        if m and (re.search(r"(?i)(?:\b(?:my|the|and|or)|,)\s*$", c[:m.start("c1")]) or re.fullmatch(r"(?i)(?:flag|mark|colou?r)\s+", c[:m.start("c1")])):
            m = None   # ("flag red and blue flagged cards purple": one set)
        if m and re.search(r"(?i)\b" + m.group("c1") + r"[ -]?(?:flags|flagged|ones)\b", m.group("b")):
            two += ["flag " + m.group("b"), m.group("a")]   # ("my leeches red and my red flags blue": the red ones first)
        else:
            two += [m.group("a"), "flag " + m.group("b")] if m else [c]
    out = two
    # "find and suspend my leeches": a bare look-up verb hands its cards to the next part
    merged: list[str] = []
    for c in out:
        if merged and re.fullmatch(r"(?i)(?:please )?(?:find|search|look up|get|grab)", merged[-1]):
            merged[-1] = c
        else:
            merged.append(c)
    return merged


# "reset this card, no wait, just flag it": what comes after a correction replaces what came before it
_TAKE_BACK = re.compile(r"(?i)(?:[,.;!?]\s*|\s+)(?P<w>no,? wait|wait,? no|no,? actually|actually,? no|no no|"
                        r"(?:scratch|scrap|forget) that(?=\s*(?:[,.;!?]|$)|\s+(?:just|instead|and|i)\b)|"
                        r"never ?mind(?: that)?|nvm|on second thought)\b[,.!]?\s*|[,.;!?]\s*(?P<a>actually)\b,?\s+")


# a part that is only a word around a request
_FILLER = r"(?:actually|also|ok|okay|so|and|but|then|wait|um|uh|hmm|anyway|anyways|well|like|lol|oh|alright|right)"


# a take-back that starts the message takes back nothing said here: "scratch that, suspend my leeches", "scratch that and show
# me my leeches", "forget it, bury it", "oops, flag it blue instead" are that request (and nothing is undone unless they say
# so). ("forget it" alone, reviewing, is Anki's Forget: only a request after it makes it a take-back)
_LEAD_VERBS = (r"(?:just|instead|actually|please|suspend|unsuspend|bury|unbury|flag|unflag|move|tag|untag|reset|show|find|open|make|turn|"
               r"start|stop|pause|add|undo|put|push|reschedule|postpone|mark|unmark|create|rename)\b")
_LEAD_FILL = r"(?:(?:oh|eh|ah|um|uh|hmm|ok|okay|wait|sorry|oops|whoops)[,!.]?\s+)?"
_LEAD_TAKE_BACK = re.compile(r"(?i)^\s*" + _LEAD_FILL + r"(?:(?:scratch|scrap|forget) that|never ?mind(?: that)?|nvm|on second thought)\s*[,.;!?:]+\s*"
                             r"(?:and\s+)?(?=\S)|"
                             r"^\s*" + _LEAD_FILL + r"(?:(?:scratch|scrap|forget) that|never ?mind|nvm)\s+(?:and\s+)?(?=" + _LEAD_VERBS + r")|"
                             r"^\s*on second thought\s+(?=\S)|"
                             r"^\s*" + _LEAD_FILL + r"(?:forget (?:it|about it|what i (?:just )?said)|cancel that|oops|whoops|my bad)"
                             r"(?:\s*[,.;!?:]+\s*(?:and\s+)?|\s+and\s+)(?=" + _LEAD_VERBS + r")")


def _taken_back(t: str) -> tuple:
    """(what they still want, what they took back)."""
    # ("never mind, forget it", "forget it, it's fine": nothing to do, not Anki's Forget)
    if re.fullmatch(r"(?i)\s*(?:(?:never ?mind|nvm|oh well|ok|okay)[,.!]*\s*forget (?:it|about it|that)|forget (?:it|about it|that)[,.!]*\s*"
                    r"(?:never ?mind|nvm|(?:it's|its|that's|thats|it is) (?:fine|ok|okay|all good)|all good|no worries|whatever|i know (?:it|this)|"
                    r"i(?:'ve)? got it))[.!]*\s*", t):
        return "never mind", ""
    t = _LEAD_TAKE_BACK.sub("", t, count=1)
    # ("never mind, i'll do it myself": nothing for Pip to do, not a search for "myself")
    if re.fullmatch(r"(?i)\s*(?:(?:ok|okay|nah|no),?\s+)?i(?:'ll| will) (?:just )?(?:do|handle|fix|sort out|sort|deal with) (?:it|that|this|them|those)"
                    r"(?: (?:myself|manually|on my own|by hand|later|in (?:the )?(?:browser|browse)(?: myself)?))?[.!]*\s*", t):
        return "never mind", ""
    last = None
    for m in _TAKE_BACK.finditer(t):   # ("flag it, actually also bury it": both)
        if m.start() > 0 and not (m.group("a") and re.match(r"[^,.;!?]*\b(?:also|too|as well)\b", t[m.end():], re.I)):
            last = m
    if last is None:
        return t, ""
    after = t[last.end():].strip(" ,.!")
    if after:
        return after, t[:last.start()]
    if re.match(r"(?i)scratch|scrap|forget|never|nvm", last.group("w") or ""):   # ("suspend my leeches, never mind": nothing)
        return "never mind", t[:last.start()]
    return t[:last.start()], ""


def _polite(t: str, name: str) -> str:
    """'hey pip, can you please suspend this for me' -> 'suspend this' (case kept)."""
    t = t.strip(" .!")
    # (why they ask is not what to do: "...because they're wrecking my retention")
    # ("...the cards i suspended because they were too hard" says which ones: kept)
    t = re.sub(r"(?i)(?<!\bsuspended)[\s,]+(?:(?:because|'cause|cuz|coz) (?:they|they're|theyre|it|it's|its|i|i'm|i've|these|those|that's|thats|this is)|"
               r"since (?:they|they're|theyre|it's|its|these|those|that's|thats))\b.*$", "", t)
    # (nor is what they'll do afterwards: "...so i can redo them on saturday")
    t = re.sub(r"(?i)[\s,]+so (?:that )?(?:i|we) (?:can |could |will |'ll |might )?(?:redo|review|study|look at|see|go over|practice|do|relearn|learn|"
               r"focus on|work on|drill|cram|catch up on)\b(?: (?:them|it|those|these|that))?(?:\s.*)?$", "", t)
    for _ in range(6):
        t0 = t
        t = re.sub(r"(?i)^(?:hey|hi|yo|ok|okay|so|um|uh|hmm|alright|oh|maybe|basically|wait|actually|honestly|like|lol|also|"
                   r"while i'm at it|while you're at it|and|but|anyway|anyways|@\w+)[,!]?\s+", "", t)
        t = re.sub(r"(?i)^(?:" + re.escape(name) + r"|pip)[,:!]?\s+", "", t)
        # ("i'm sick, push tomorrow's reviews to friday": how they feel, then the request)
        t = re.sub(r"(?i)^(?:i'm|i am|i've been|i feel|feeling) (?:so |really |super |kinda |a bit |pretty |very )?"
                   r"(?:sick|ill|unwell|tired|exhausted|busy|stressed|lazy|wiped|wrecked|fried)[,.!]+\s+(?=\S)", "", t)
        t = re.sub(r"(?i)^(?:can|could|would|will|can't|cant) (?:you|u) (?:please |pls |plz |kindly |just |quickly |maybe |possibly )?", "", t)
        t = re.sub(r"(?i)^(?:please|pls|plz|kindly|i want you to|i'd like you to|i need you to|go ahead and|just|quickly|now|maybe|possibly)\s+", "", t)
        # ("i've been meaning to unsuspend my cardio cards": the request; with a second part, "...try focus mode, turn it on",
        # the first part stays a reason)
        t = re.sub(r"(?i)^i(?:'ve| have) been (?:meaning|wanting|planning|hoping) to (?=" + _LEAD_VERBS + r")(?![^,;]*[,;])", "", t)
        if t == t0:
            break
    for _ in range(3):
        t0 = t
        # (not a name: "rename pharm to ok", "tag them with later")
        t = re.sub(r"(?i)(?<!\bas)(?<!\bwith)(?<!\bcalled)(?<!\bnamed)(?<!\btag)(?<!\bto)(?<!\binto)[\s,]+(?:please|pls|plz|thanks|thank you|thx|for me|for me please|asap|real quick|rn|now|tho|though|lol|lmao|"
                   r"maybe|if you can|if possible|ok|okay|(?<!\bsuspended )(?:by accident|by mistake|accidentally))[.!?]*$", "", t)
        if t == t0:
            break
    return t.strip()


def parse(text: str, world: dict) -> dict:
    """What a typed request asks for (see the module doc). Never raises: anything unexpected is "none"."""
    try:
        plan = _parse(text, world)
    except Exception:  # noqa: BLE001  (a request it can't read is one it doesn't understand)
        return _none()
    if plan["kind"] == "ask":   # (a name quoted back as they typed it: "a deck or tag called “IM”", not “im”)
        plan["text"] = re.sub("\u201c([^\u201d]+)\u201d", lambda m: "\u201c" + _as_typed(m.group(1), text) + "\u201d", plan["text"])
    changes = [st for st in plan["steps"] if st["tool"] in _CHANGES]
    if len(changes) > 1:   # its parts are one request, so "undo that" afterwards puts them all back (actions.last_request_size)
        rid = f"r{next(_request_ids)}"
        for st in changes:
            st["args"]["request"] = rid
    return plan


def _as_typed(words: str, text: str) -> str:
    """`words` with the capitals they were typed with, when the request has them (any case) as they are."""
    m = re.search(r"(?i)(?<![\w'])" + re.escape(words) + r"(?![\w'])", text)
    return m.group(0) if m else words


# tools that change the collection (each is one undo step)
_CHANGES = {"suspend_cards", "unsuspend_cards", "bury_cards", "unbury_cards", "flag_cards", "set_due", "reset_cards", "add_tags",
            "remove_tags", "rename_tag", "move_cards", "create_deck", "rename_deck", "delete_deck", "create_filtered_deck",
            "rebuild_filtered_deck", "add_cards", "set_daily_limit"}
_request_ids = itertools.count(1)


def _flag_swap(low: str) -> dict | None:
    """'flag my red flags blue and my blue flags red': a swap. Anki flags by search one change at a time, so the second
    change would find the cards the first just flagged and leave them all one colour: asked, one change at a time."""
    if not re.search(r"\b(?:flag|flags|flagged|mark|colou?r|turn|change|make|switch|swap)\b", low):
        return None
    col = r"(red|orange|green|blue|pink|turquoise|purple)"
    pairs: list = []   # (in the order said, so the question reads the same each time)
    for m in re.finditer(r"\b" + col + r"(?:[ -]?(?:flags|flagged(?: cards| ones)?|ones|cards|flag cards))\s+(?:(?:to|into|as) )?(?:(?:be|become) )?"
                         + col + r"\b(?![ -]?(?:flags|flagged|ones|cards)\b)", low):
        if m.group(1) != m.group(2) and (m.group(1), m.group(2)) not in pairs:
            pairs.append((m.group(1), m.group(2)))
    swap = next(((a, b) for a, b in pairs if (b, a) in pairs), None)
    if swap is None:
        return None
    # (another request in the same message is left to the usual reading, so it isn't lost)
    rest = re.sub(r"\b(?:flag|flags|flagged|ones|cards|my|the|and|to|into|as|turn|change|make|mark|colou?r|then|also|please|"
                  r"red|orange|green|blue|pink|turquoise|purple|be|become)\b|[,.!]", " ", low)
    if re.search(r"\b(?:suspend|unsuspend|bury|unbury|reset|forget|delete|tag|untag|move|push|reschedule|postpone|show|find|open|theme|undo|"
                 r"study|filtered|unflag|remove)\b", low):
        return None
    a, b = swap
    # (only the whole collection's flags are offered as a button: a named deck or card is typed one change at a time)
    chips = [] if rest.strip() else [chip(f"{a.title()} to {b}", f"flag my {a} flags {b}"), chip(f"{b.title()} to {a}", f"flag my {b} flags {a}")]
    return _ask(f"I can't swap {a} and {b} flags in one go: the second change would find the cards the first just flagged, and "
                f"they'd all end up one colour. Which should I change?", chips, "flag_swap")


def _parse(text: str, world: dict) -> dict:
    ix = _index(world)
    name = str(world.get("name") or "Pip")
    fixed = normalize(text, ix.words)
    greet = _greeting(fixed.lower().strip(" .!?"), name)
    if greet is not None:
        return greet
    fixed, dropped = _taken_back(fixed)
    fixed, raw = _polite(fixed, name), _polite(_taken_back(light(text))[0], name)
    low = fixed.lower().strip(" .!?")
    if not low:
        return _none()
    swap = _flag_swap(low)
    if swap is not None:
        return swap
    whole = _whole(low, raw, world)
    if whole is not None:
        return whole
    clauses = _clauses(fixed)
    plans = []
    last = world.get("last") or {}
    carry = {"query": last["query"], "label": last.get("label") or "those cards", "shown": last.get("shown")} if last.get("query") else None
    if dropped:   # (the cards the part taken back named are still "them": "reset my leeches, no wait, just flag them")
        st = next((x for x in _parse(dropped, world)["steps"] if "query" in x["args"]), None)
        if st:
            carry = {"query": st["args"]["query"], "label": st.get("shown") or "those cards", "shown": st.get("shown"), "same": True}
    negated = False
    deck_said = ""   # the deck an earlier part was about, with no cards: "empty the custom study session and then delete it"
    for i, fc in enumerate(clauses):
        c = fc.lower().strip(" .!?")
        if re.fullmatch(_FILLER + r"[,!.]*", c):   # ("suspend my leeches. actually, bury the new ones too": not a part)
            continue
        if i and re.match(r"i(?:'ve| have) been\b", clauses[i - 1].lower().strip()) and \
                re.match(r"(?:(?:can|could|would|will) (?:you|u) |please )(?:please )?(?:show|find|suspend|bury|flag|tag|unsuspend|unbury|reset|"
                         r"move|push|reschedule|postpone|make|put)\b", c):
            # ("i've been failing cardio, can you show them to me": asking politely after the reason, as in a first part)
            c = re.sub(r"^(?:(?:can|could|would|will) (?:you|u) |please )(?:please )?", "", c)
            fc = re.sub(r"(?i)^\s*(?:(?:can|could|would|will) (?:you|u) |please )(?:please )?", "", fc)
        feat = re.search(r"\b(focus mode|focus|pomodoro|(?:study )?timer)\b", clauses[i - 1].lower()) if i else None
        if feat and re.fullmatch(_FEATURE_IT, c):
            # "i've been wanting to try focus mode, turn it on", "the timer is annoying, turn it off": "it" is the feature
            # the part before named, not cards
            fc = c = re.sub(r"\b(?:it|one|that)\b", feat.group(1), c, count=1)
        nxt = clauses[i + 1].lower().strip(" .!?") if i + 1 < len(clauses) else ""
        if nxt and (re.fullmatch(_TIMER_GRIPE, c) or re.search(r"\b(?:focus mode|focus|pomodoro|timer)\b", c) and re.fullmatch(_FEATURE_OFF, nxt)
                    and not re.search(r"\d", c)
                    and not re.match(r"(?:(?:can|could|would) you |please )?(?:turn|switch|start|stop|pause|begin|run|set|put|enable|disable|kill|end|"
                                     r"cancel|open|close|show|hide|resume|reset|make|change|give)\b", c)):
            continue   # ("the timer is annoying, turn it off": the first part only names what "it" is, or why)
        if _neg(c):   # "don't reset this card(, just bury it)": that part is left out
            negated = True
            continue
        if len(clauses) > 1 and re.match(_WHY, c) and not re.search(r"\b(?:want|need|'d like|would like) (?:you )?to\b", c):
            # why they ask ("flag this red, i always forget it") is not a change, but the cards it names are "them"
            # ("i'm done with my leeches, suspend them"); "it" is the card on screen when there is one ("that's a leech,
            # suspend it")
            pron = r"\b(?:those|these|them|they)\b" if world.get("card") else r"\b(?:those|these|them|they|it)\b"
            if i + 1 < len(clauses) and re.search(pron, clauses[i + 1].lower()):
                # ("i've been getting cardio wrong, suspend them": the cardio cards they keep failing, not every cardio card)
                sm = re.fullmatch(r"i(?:'ve| have) been (?:(?:failing|missing|bombing|forgetting|blanking on|messing up|screwing up)\s+(.+?)|"
                                  r"getting\s+(.+?)\s+wrong)(?:\s+(?:a lot|lately|recently|so much|all the time|constantly))?", c)
                topic = target(sm.group(1) or sm.group(2), world, None, strict=True) if sm else {}
                # (only a named deck or tag: "i've been failing these, suspend them" is the selected cards)
                # ("i've been missing pharm, unsuspend it": they miss seeing those cards, so every suspended pharm card)
                miss_back = re.match(r"i(?:'ve| have) been missing\b", c) and i + 2 == len(clauses) and \
                    re.fullmatch(r"(?:(?:can|could|would) you |please )?(?:un-?suspend|unbury|restore|bring back) (?:it|them|those|these)(?: back)?(?: please| for me| now)?",
                                 clauses[i + 1].lower().strip(" .!?"))
                hard = target("struggling with " + (sm.group(1) or sm.group(2)), world, None, strict=True) \
                    if re.search(r"\b(?:deck|tag):", topic.get("query") or "") and not re.search(r"tag:leech|lumen:selected|cid:", topic["query"]) \
                    and not miss_back else {}
                if miss_back and topic.get("query") and not _card_text(topic["query"]):
                    carry = {"query": topic["query"], "label": topic["label"], "shown": topic["shown"], "same": True}
                    continue
                st = None if hard.get("query") else \
                    next((x for x in _clause(c, fc.strip(" .!?"), world, carry).get("steps", []) if "query" in x["args"]), None)
                # ("i've failed my cardio cards a lot, make a filtered deck of them": a deck, tag or filter, never card text)
                said = re.sub(r"^\s*(?:\w+\s+)?(?=(?:my|the|these|those|all|every)\b)", "", c[re.match(_WHY, c).end():])
                named = hard or (target(said, world, None, strict=True) if not st else {})
                if st:
                    carry = {"query": st["args"]["query"], "label": st.get("shown") or "those cards", "shown": st.get("shown"), "same": True}
                elif named.get("query") and not _card_text(named["query"]):
                    carry = {"query": named["query"], "label": named["label"], "shown": named["shown"], "same": True}
                else:   # ("i can't study tomorrow, move those reviews to friday")
                    carry = _day_cards(c, world) or carry
            continue
        dm = re.fullmatch(r"(?i)(delete|remove|get rid of|trash|rename|open|empty|rebuild|refresh|study) (?:it|that|this|that deck|this deck)( .*)?",
                          fc.strip(" .!?"))
        if deck_said and dm:
            verb = dm.group(1).lower()
            fc = f"{verb} the deck {deck_said}{dm.group(2) or ''}"
            c = fc.lower()
        p = _clause(c, fc.strip(" .!?"), world, carry) if not (deck_said and dm and verb in ("open", "study")) else \
            _do([_step("open_deck", {"deck": deck_said})], f"Open {short_deck(deck_said)}", "open_deck")
        if p["kind"] == "none" and len(clauses) > 1:
            continue
        plans.append(p)
        for st in p.get("steps", []):
            if "query" in st["args"]:
                carry = {"query": st["args"]["query"], "label": st.get("shown") or "those cards", "shown": st.get("shown"), "same": True}
            a = st["args"]
            deck_said = a.get("deck") if "deck" in a and "query" not in a else ""
            if st["tool"] == "rename_deck" and a.get("new_name"):   # (a bare new name keeps its place: actions.rename_deck)
                deck_said = a["new_name"] if "::" in a["new_name"] else "::".join(a["deck"].split("::")[:-1] + [a["new_name"]])
        if p["kind"] in ("ask", "say") and len(clauses) > 1:
            break
    if not plans:
        return _say("Okay, I won't.", intent="negated") if negated else _none()
    if len(plans) == 1:
        return plans[0]
    stop = next((p for p in plans if p["kind"] in ("ask", "say")), None)
    plans = [p for p in plans if p["kind"] == "do"]
    steps = [st for p in plans for st in p["steps"]]
    # "not today, bury it": one change said twice is done once
    steps = [st for i, st in enumerate(steps) if not (i and st["tool"] == steps[i - 1]["tool"] and st["args"] == steps[i - 1]["args"])]
    # "find my leeches and suspend them": the look-up was only how they said which cards
    steps = [st for i, st in enumerate(steps) if not (st["tool"] in ("browse", "find_cards") and i + 1 < len(steps)
                                                     and steps[i + 1]["args"].get("query") == st["args"].get("query"))]
    if not steps:
        return stop or _none()
    titles = [p["title"] for p in plans if any(st in steps for st in p["steps"])]
    title = ", then ".join(t[:1].lower() + t[1:] if i else t for i, t in enumerate(titles))
    if len(steps) == 1:
        title = next(p["title"] for p in plans if steps[0] in p["steps"])
    plan = _do(steps, title, "compound" if len(steps) > 1 else next(p["intent"] for p in plans if steps[0] in p["steps"]),
               chips=[ch for p in plans for ch in p.get("chips", [])][:3])
    if stop is not None:   # what it could do, then the question about the rest
        plan["after"] = {"text": stop["text"], "chips": stop["chips"]}
    return plan


def _card_text(q: str) -> list:
    """The words a search looks for in card text, beside its decks, tags, states and ids."""
    return [t for t in re.findall(r'"[^"]*"|[^\s()]+', q) if t not in ("OR", "AND")
            and not re.match(r'-?"?(?:tag|deck|is|prop|rated|flag|cid|nid|uworld|amboss|qid|added|lumen):', t)]


def _day_cards(c: str, world: dict) -> dict | None:
    """The reviews due on the one day a phrase names, as "them" for the next part, or None."""
    w = when(c, _today(world))
    if not w or w.get("range") or not isinstance(w.get("days"), int) or w["days"] > 30:
        return None
    n = w["days"]
    label = "today's reviews" if n == 0 else "tomorrow's reviews" if n == 1 else f"reviews due {w['label']}"
    return {"query": "is:due" if n == 0 else f"prop:due={n}", "label": label, "shown": label, "same": True}


def _greeting(low: str, name: str) -> dict | None:
    n = re.escape(name.lower())
    if re.fullmatch(r"(?:thanks|thank you|thx|ty|tysm|cheers|great|perfect|awesome|nice|cool|ok|okay|got it|love you|you rock|good job|"
                    r"amazing|thanks a lot|thank you so much)[!. ]*(?:" + n + r"|pip|buddy)?[!. ]*", low):
        return _say("Anytime! \U0001f331", intent="thanks")
    if re.fullmatch(r"(?:hi|hello|hey|yo|sup|good (?:morning|afternoon|evening)|hiya|howdy|heya)[!,. ]*(?:" + n + r"|pip|there|buddy)?[!. ]*", low):
        return _say("Hi! Tell me what to do in Anki, like “suspend this card” or “how many are due tomorrow?”",
                    intent="hello")
    return None


# ---------------------------------------------------------------------- whole-message requests
def _whole(low: str, raw: str, world: dict) -> dict | None:
    """Requests read as a whole (not split at "and"): adding a card, a study question. `raw` keeps your exact words."""
    add = _add_card(raw, world)
    if add is not None:
        return add
    about_card = world.get("card") and re.search(r"\b(?:this|that|it)\b|\bthe (?:answer|card|question)\b", low)
    if re.search(r"^(?:what|why|how|explain|describe|define|tell me about|what's|whats|difference between|compare|mnemonic for|mechanism)\b", low) \
            and not _ANKI_WORDS.search(low) and not re.search(r"\b(?:this|the) card\b|\bthis one\b", low) and not about_card:
        q = raw.strip()
        return _do([_step("ask_explain", {"question": q})], f"Ask Explain: {q[:60]}", "ask_explain")
    return None


_ANKI_WORDS = re.compile(
    r"\b(?:cards?|decks?|due|reviews?|review|tags?|tagged|suspend\w*|bury|buried|flag\w*|leech\w*|streak|retention|goal|"
    r"progress|study|studied|weak|forecast|anki|filtered|overdue|new cards|my |i |me |you |lumen|focus|timer|pomodoro|"
    r"theme|redesign|restyle|reskin|remote|phone|party|sync|stats|statistics|insights|settings|profile|limit|schedule|cram|exam|undo|wrong|"
    r"missed|failed|again|tomorrow|today|this week|how many|how much|how am i|how's|hows)\b")


_FRONT = r"(?:front|q|question|side 1|side one)\s*[:=-]?\s*"
_BACK = r"(?:back|a|answer|side 2|side two)\s*[:=-]\s*|(?:back|answer)\s+"


def _add_card(raw: str, world: dict) -> dict | None:
    """'add a card: front X back Y', 'new card: X -> Y', 'make a card Q: X A: Y', 'card: X / Y' (your exact words)."""
    t = raw.strip()
    m = re.match(r"(?i)^(?:please\s+)?(?:(?:add|make|create|write|new)\s+(?:me\s+)?(?:a\s+|an\s+|one\s+)?(?:new\s+)?(?:basic\s+)?(?:flash)?card"
                 r"|(?:new\s+)?(?:flash)?card(?=\s*:))\b(?P<rest>.*)$", t)
    if not m:
        m = re.match(r"(?i)^(?P<rest>(?:q|question|front)\s*:\s*.+)$", t)
        if not m:
            return None
    rest = m.group("rest").strip()
    deck_said = ""
    dm = re.match(r"(?i)^(?:to|in|into|for)\s+(?:the\s+|my\s+)?(?P<d>[^:]+?)(?:\s+deck)?\s*(?::\s*|,\s*|\s+(?=" + _FRONT + r"))(?P<rest>.*)$", rest)
    if dm:
        deck_said, rest = dm.group("d").strip(), dm.group("rest").strip()
    rest = re.sub(r"(?i)^(?::|-|,|that says|saying|with)\s*", "", rest).strip()
    if not rest:
        if deck_said:
            return None
        return _do([_step("run_action", {"id": "add"})], "Open Add", "open_add")
    front = back = None
    pats = [
        r"(?is)^" + _FRONT + r"(?P<f>.+?)\s*[,;/|]?\s+(?:" + _BACK + r")(?P<b>.+)$",
        r"(?is)^(?P<f>.+?)\s+on the front\s*,?\s*(?:and\s+)?(?P<b>.+?)\s+on the back$",
        r"(?is)^(?P<f>.+?)\s*(?:->|=>|==|\|\||\s=\s|\s\|\s|\s/\s|\s::\s)\s*(?P<b>.+)$",
        r"(?is)^(?P<f>[^?]+\?)\s+(?P<b>\S.*)$",
    ]
    for pat in pats:
        mm = re.match(pat, rest)
        if mm:
            front, back = mm.group("f").strip(" \"'"), mm.group("b").strip(" \"'")
            break
    if not front or not back:
        return _ask("What goes on the front and the back? For example: “add a card: front What does furosemide block? "
                    "back NKCC2 in the thick ascending limb”.", [chip("Open Add instead", "open the add window")], "add_cards")
    deck = ""
    dm = re.search(r"(?i)\s+(?:to|in|into)\s+(?:the\s+|my\s+)?(?P<d>[\w :&>-]+?)\s+deck\s*$", back)
    if dm:   # "... back: X to my pharm deck"
        found = find_deck(dm.group("d"), world, normal_only=True)
        if found.get("name"):
            deck, back = found["name"], back[:dm.start()].strip()
    if deck_said and not deck:
        found = find_deck(deck_said, world, normal_only=True)
        if found.get("choices"):
            return _deck_ask(found, f"add a card to {{}}: front {front} back {back}")
        deck = found.get("name") or deck_said
    if not deck:
        deck = world.get("add_deck") or world.get("deck") or "Default"
    if re.search(r"\{\{c\d+::", front + back):
        return _say("I add front-and-back cards. For a cloze, the Add window has the Cloze type.",
                    [chip("Open Add", "open the add window")], "add_cards")
    return _do([_step("add_cards", {"deck": deck, "cards": [{"front": front, "back": back}]})],
               f"Add a card to {short_deck(deck)}", "add_cards")


# ---------------------------------------------------------------------- one request
def _which(kind: str, world: dict, verb: str) -> dict:
    """The short question when it isn't clear which cards."""
    chips = []
    if world.get("card"):
        chips.append(chip("This card", f"{verb} this card"))
    if world.get("selected"):
        chips.append(chip("The selected cards", f"{verb} the selected cards"))
    if world.get("deck") and world.get("state") in ("overview", "review"):
        chips.append(chip(f"All of {short_deck(world['deck']).split(' › ')[-1]}", f"{verb} all cards in this deck"))
    chips.append(chip("My leeches", f"{verb} my leeches"))
    if kind == "when":
        q = (f"Which day? I can find the cards you pressed Again on a day this week, on a date this month, or in the last few "
             f"days (“{verb} the cards I missed on Monday”).")
    elif kind == "stale":
        q = f"For how long? I can find the cards you haven't studied in a number of days or weeks (“{verb} the cards I haven't studied in 3 weeks”)."
    elif kind == "this_card":
        q = "Which card? Open it in review (or select it in Browse) and ask again, or tell me a deck or tag."
    elif kind == "selected":
        q = "No cards are selected in Browse right now. Which cards do you mean? A deck, a tag or a topic works."
    else:
        q = f"Which cards should I {verb}? Name a deck, a tag or a topic (“{verb} my renal leeches”)."
    return _ask(q, chips[:4], "which_cards")


def _tag_choice(t: dict, verb_line: str) -> dict:
    chips = [chip(short_tag(c), verb_line.replace("{}", c)) for c in t["choices"][:4]]
    return _ask(f"A few tags fit “{t['phrase']}”. Which one?", chips, "which_tag")


def _unknown(t: dict, verb_line: str = "") -> dict:
    words = ", ".join(f"“{x}”" for x in t["missing"])
    chips = [chip("Show my decks", "list my decks")]
    if t.get("containing") and verb_line and len(t["missing"]) == 1:   # (card text, if that's what they meant: one tap)
        chips.insert(0, chip(f"Cards containing “{t['missing'][0]}”", verb_line.replace("the cards tagged {}", "cards containing " + t["missing"][0])))
    return _ask(f"I couldn't find a deck or tag called {words}. What's it called in your collection?", chips, "which_cards")


def _cards_or_ask(phrase: str, world: dict, carry, verb: str, verb_line: str, **kw) -> tuple[dict | None, dict | None]:
    t = target(phrase, world, carry, strict=True, **kw)   # (a change: _loose_text)
    if t.get("query"):
        return t, None
    if t.get("ask") in ("this_card", "selected"):
        return None, _which(t["ask"], world, verb)
    if t.get("ask") == "tag_choice":
        return None, _tag_choice(t, verb_line)
    if t.get("ask") == "unknown_topic":
        return None, _unknown(t, verb_line)
    if t.get("ask") in ("when", "stale"):
        return None, _when_ask(t["ask"], world, verb, verb_line.replace("the cards tagged {}", "{}"))
    return None, _which("", world, verb)


def _when_ask(kind: str, world: dict, verb: str, line: str) -> dict:
    """Which day (or how long), with the days it can search one tap away."""
    ask = _which(kind, world, verb)
    days = ((("Today", "the cards i got wrong today"), ("The last 7 days", "the cards i got wrong in the last 7 days")) if kind == "when"
            else (("3 weeks", "the cards i haven't studied in 3 weeks"), ("A month", "the cards i haven't studied in a month")))
    ask["chips"] = [chip(lab, line.replace("{}", said)) for lab, said in days]
    return ask


def _deck_ask(found: dict, line: str) -> dict:
    return _ask("Which deck?", [chip(short_deck(c), line.replace("{}", c)) for c in found["choices"][:4]], "which_deck")


def _clause(c: str, fixed: str, world: dict, carry) -> dict:
    for rule in _RULES:
        out = rule(c, fixed, world, carry)
        if out is not None:
            return out
    return _none()


_RULES: list = []


def rule(fn):
    _RULES.append(fn)
    return fn


# ---- undo, yes/no and small things first
@rule
def _r_add_screen(c, fixed, world, carry):
    if re.fullmatch(r"(?:open |go to )?(?:add|add cards?|add a card|add new cards?|new cards? please|make a card|create a card|add notes?)", c):
        return _do([_step("run_action", {"id": "add"})], "Open Add", "open_add")
    if re.fullmatch(r"(?:open )?(?:the )?(?:browse|browser|card browser)", c):
        return _do([_step("run_action", {"id": "browse"})], "Open Browse", "screen:browse")
    if re.fullmatch(r"(?:study|start studying|let's study|review|start reviewing|let's go|go)", c):
        return _do([_step("run_action", {"id": "study"})], "Study the current deck", "study")
    return None


# Tools > Lumen > Look in their words: a look word with Anki's name or a plain one on it ("anki's own look", "the normal anki
# look", "plain anki"), or Lumen's look and the redesign ("lumen's design", "turn off restyle"). Never "look" alone: "use the
# glass look" is a theme
_LOOK_N = r"(?:look|interface|design|ui|style|appearance|layout|skin|dashboard)\b(?! (?:cards?|notes?|decks?|tags?|at|for)\b)"
_LOOK_PLAIN = (r"\b(?:anki'?s|the anki|original|normal|plain|stock|classic|default|vanilla|old|regular|standard|usual)"
               r"(?: (?:anki(?:'?s)?|own|original|normal|plain|stock|classic|default|vanilla|old|regular|standard|usual))* " + _LOOK_N + r"|"
               r"\banki (?:interface|ui|layout|skin)\b|\banki (?:look|design|style|appearance)$|"
               r"\b(?:plain|vanilla|stock|normal|regular|original|classic|standard|good old) anki\b"
               r"(?! (?:decks?|cards?|notes?|tags?|settings|options|schedul\w*|stats|sync|add-?ons?|version|shortcuts?|keys?|behaviou?r)\b)|"
               r"\blooks? like (?:normal |plain |regular |stock |vanilla |good old |the old |old )?anki\b(?!'?s? decks?\b)|\bold anki (?:back|again)\b|"
               r"\bhow anki (?:normally |usually |used to )?looks?\b|\banki looks? (?:normal|like (?:it used to|it did|before|normal|itself))\b")
_LOOK_OURS = (r"\b(?:redesign(?:ed)?|restyl(?:e|ed|ing)|re-?skin(?:ned)?)\b|"
              r"\b(?:lumen(?:'?s)?|new|fancy)(?: own| new)? (?:look|interface|design|ui|style|appearance|layout|skin)\b"
              r"(?! (?:cards?|notes?|decks?|tags?|at|for)\b)")
# said as what they don't want: just after "turn off", "i don't like", "stop using", "from", "instead of" ...
_LOOK_NOT = (r"\b(?:off|disable|hide|remove|get rid of|(?:undo|revert|reverse)(?! to\b)|stop|stop using|no more|kill|ditch|drop|lose|hate|"
             r"(?:don't|dont|do not) (?:like|love|want|need)|not a fan of|can't stand|cant stand|sick of|tired of|without|instead of|"
             r"rather than|from|than)\b(?: [\w']+){0,3}? $")
# ... or with "off", "is too busy" after it
_LOOK_BAD = (r"(?: [\w']+){0,2}? off\b|"
             r" (?:is|looks|feels|seems)(?: (?:so|too|really|kinda|a bit|super|very|pretty))? (?:ugly|annoying|distracting|confusing|much|"
             r"weird|messy|cluttered|bad|busy|slow)\b")


@rule
def _r_look(c, fixed, world, carry):
    """Tools > Lumen > Look, in any words: "go back to anki's original look", "plain anki", "turn off the redesign", "i don't
    like the new interface", "bring back lumen's design". It says where the look is and doesn't switch it: a new look draws
    every screen again, and Anki's own look only takes this chat off Anki's screens. (Before undo, where "go back" is a
    take-back, and the card verbs, where "turn off the redesign" would suspend cards about "redesign".)"""
    if re.search(r"\b(?:theme|dark\w*|light\w*|night|colou?rs?|wallpaper|background|brows\w*|deck ?list|decks? (?:page|screen)|"
                 r"home ?screen)\b", c):
        return None   # (a theme, the Browse window's switch and Use Anki's original deck list have their own rules)
    if re.search(r"\b(?:cards?|notes?|tagged|tags?)\b", c):
        return None   # ("find cards about the original design": a search, about cards)
    m = re.match(r"(?:study|review|open|go to|show me|start)\s+(?:my\s+|the\s+)?(.+?)(?:\s+deck)?$", c)
    if m and exact_deck(m.group(1), world):
        return None   # (a deck by that name: "study anki interface")
    plain, ours = re.search(_LOOK_PLAIN, c), re.search(_LOOK_OURS, c)
    dash = None if ours else re.search(r"\b(?:lumen(?:'?s)?|new|fancy)(?: own| new)? dashboard\b", c)

    def unwanted(m) -> bool:
        return bool(re.search(_LOOK_NOT, c[:m.start()]) or re.match(_LOOK_BAD, c[m.end():]))

    if dash and unwanted(dash):   # ("turn off the new dashboard"; Lumen's dashboard said alone is Insights: _r_screens)
        ours = dash
    if not ours and re.fullmatch(r"(?:(?:turn|switch|shut) off|disable)(?: the whole| all of)? lumen(?: add-?on)?|(?:turn|switch|shut) lumen off", c):
        ours = re.search(r"\blumen\b", c)   # ("turn off lumen": all of it off Anki's screens, not cards about "lumen")
    if not (plain or ours):
        return None
    if plain and ours:   # ("turn off the redesign and use anki's look", "switch from anki's look to lumen's")
        if unwanted(plain) != unwanted(ours):
            anki = unwanted(ours)
        elif re.search(r"\b(?:restyl\w*|redesign\w*|re-?skin\w*) $", c[:plain.start()]):
            anki = unwanted(ours)   # ("restyle anki's interface": Lumen's look on Anki's screens)
        else:
            anki = plain.start() > ours.start()   # (the one said last is where they want to be)
    else:
        anki = not unwanted(plain) if plain else unwanted(ours)
    now = world.get("look")
    if anki and now == "tools":
        return _say("You're on Anki's own look, with Lumen's tools. For nothing of Lumen's on Anki's screens: "
                    "Tools \u2192 Lumen \u2192 Look \u2192 Anki's own look only.", intent="look")
    if anki and now == "anki":
        return _say("Anki's own look only is on already. For me, the \u2318K / Ctrl+K bar and Explain, Remote and Focus in Anki's top bar: "
                    "Tools \u2192 Lumen \u2192 Look \u2192 Anki's own look, with Lumen's tools.", intent="look")
    if anki:
        return _say("That's Tools \u2192 Lumen \u2192 Look. Anki's own look, with Lumen's tools gives you Anki's screens as they are "
                    "and keeps me, the \u2318K / Ctrl+K bar and Explain, Remote and Focus in Anki's top bar. Anki's own look only "
                    "leaves Anki's screens as Anki has them.", intent="look")
    if now == "lumen":
        return _say("Lumen's look is on already.", intent="look")
    return _say("That's Tools \u2192 Lumen \u2192 Look \u2192 Lumen's look.", intent="look")


@rule
def _r_undo(c, fixed, world, carry):
    if re.match(r"go back to (?:the |my )?(?:anki'?s?|lumen'?s?|original|old|normal|classic|default|plain|stock|vanilla)\b", c) and \
            re.search(r"\b(?:look|interface|design|ui|style|appearance|layout|deck ?list|decks? (?:page|screen)|home ?screen)\b", c):
        return None   # ("go back to anki's original deck list" is a switch: _r_deck_list and _r_look say where)
    # ("scrap that card" is not a take-back: only "scratch that", "never mind (that)" said alone are)
    if not re.search(r"^(?:undo|revert|reverse|take (?:that|it) back|go back|oops|put (?:it|them|that) back|cancel that|unde?o)\b|"
                     r"^(?:nvm|never ?mind(?: that(?: card| one)?)?|scratch that(?: one)?|scrap that|forget (?:about it|that))$|"
                     r"^(?:scratch|scrap|cancel) (?:that |the |your |my )?(?:last )?(?:change|thing you did|edit)\b|"
                     r"\bundo\b|\b(?:revert|reverse) (?:that|it|what you did|the last|your)\b|"
                     r"\bput (?:those|these|the|my|them|it|that)(?: cards| ones)? back\b(?! (?:in|into|to|on)\b)|"
                     r"\b(?:the way|how|as) (?:they|it) (?:were|was)\b", c):
        return None
    if re.search(r"\b(?:my )?(?:last )?(?:answer|review|grade|rating|button press)\b", c) and not re.search(r"\byou\b|\byour\b|\bpip\b", c):
        return _do([_step("run_action", {"id": "undo"})], "Undo your last answer", "anki_undo")
    if re.fullmatch(r"(?:nvm|never ?mind(?: that(?: card| one)?)?|cancel that|scratch that(?: one)?|scrap that|oops|forget (?:about it|that))", c):
        return _say("Okay. If I changed something, say “undo that” and I'll put it back.", intent="nevermind")
    m = re.search(r"\b(?:last |past )?(\d+)\b", _numberize(c))
    if re.search(r"\b(?:everything|all)\b", c):
        return _do([_step("undo_pip_changes", {"count": 0})], "Undo my changes", "undo")
    if m:
        n = int(m.group(1))
        return _do([_step("undo_pip_changes", {"count": n})], "Undo my last change" if n == 1 else f"Undo my last {n} changes", "undo")
    # "undo that": everything the last request changed ("unsuspend my leeches and flag them blue" is two changes)
    return _do([_step("undo_pip_changes", {"count": 1, "last_request": True})], "Undo what I just did", "undo")


@rule
def _r_explain_card(c, fixed, world, carry):
    if re.search(r"\bexplain (?:this|the|that|current) (?:card|one|question|answer)\b|\bexplain (?:it|this)\b$|"
                 r"\bwhy (?:is|was) (?:this|that|it) (?:the )?(?:answer|right|true|correct|wrong)\b|\bwhat does (?:this|that|it) mean\b|"
                 r"\bwhy is the answer\b|\bwhy (?:is|was) (?:the )?(?:answer|card) (?:right|wrong)\b|"
                 r"\bwhy is (?:this|that) (?:the answer|right|true|correct)\b|\bi (?:don't|dont|do not) (?:get|understand) (?:this|it|that)\b|"
                 r"\bwhat does this (?:card|one) mean\b|\bhelp me understand (?:this|it)\b", c):
        if not world.get("card"):
            return _say("Open a card first (start reviewing a deck), then ask me to explain it.", intent="explain_card")
        return _do([_step("explain_current_card", {})], "Explain this card", "explain_card")
    return None


@rule
def _r_card_info(c, fixed, world, carry):
    """One card's history ("how many times have I failed this card", "when's this card due next", "card info"):
    Anki's Card Info window has it, so say where, and offer the card in Browse (which shows its due day too)."""
    if not re.search(r"\bcard info\b|\bcard'?s (?:info|history|stats)\b|"
                     r"\bhow (?:many times|often) (?:have|did|do) i (?:fail|failed|miss|missed|get|got|gotten|forget|forgot|forgotten|review|reviewed|"
                     r"see|seen|answer|answered|press|pressed)\b.*\b(?:this|that|it)\b|"
                     r"\bwhen(?:'s| is| will| does) (?:this|that|it)(?: card| one)? (?:due|coming back|come back|show up|be back)\b|"
                     r"\b(?:this|that) card'?s (?:history|stats|lapses|ease|interval|due date|reviews)\b|"
                     r"\bhow many (?:lapses|reviews) (?:does|has) (?:this|that|it)\b", c):
        return None
    if not world.get("card"):
        return _say("Card Info has that: press I while the card is up, or select it in Browse and choose Cards \u2192 Info.",
                    intent="card_info")
    return _say("Card Info has that (how often you pressed Again, its interval and when it's due next): press I while it's up.",
                [chip("Show this card in Browse", "show this card in browse")], "card_info")


# ---- Lumen and Anki screens, switches and settings
@rule
def _r_assistant_visibility(c, fixed, world, carry):
    """Tools > Lumen > Show your assistant on every screen, in any words: "show your assistant", "hide pip", "turn off
    my assistant", the menu's own name. (Before the screens and the card verbs, where "show", "hide" and "turn off"
    would mean Browse, Bury and Suspend cards about "assistant".)"""
    name = re.escape(str(world.get("name") or "pip").lower())
    who = r"(?:you|yourself|" + name + r"|(?:the|my|your) (?:assistant|buddy|mascot|" + name + r"))"
    m = re.search(r"(?:^|\b(?:to|and|please) )(show|hide|turn on|turn off|switch on|switch off|enable|disable|bring back) " + who +
                  r"(?: (on|from|in) (?:every|all|each) (?:screens?|pages?)| everywhere| (only )?on the (?:decks?|home) (?:page|screen)| back| again)?$", c)
    if not m:
        return None
    on = m.group(1) in ("show", "turn on", "switch on", "enable", "bring back") and not m.group(3)
    return _do([_step("run_action", {"id": "pip", "on": on})],
               "Show your assistant on every screen" if on else "Show your assistant only on the decks page", "pip_visible")


@rule
def _r_deck_list(c, fixed, world, carry):
    """Tools > Lumen > Use Anki's original deck list: a switch that swaps the whole home screen, so it says where it is
    (and doesn't just go to your decks, which "deck list" alone would)."""
    if re.search(r"\b(?:anki'?s |the )?(?:original|old|classic|default|normal|plain|stock) (?:anki )?(?:deck ?list|decks? (?:page|screen)|home ?screen)\b", c):
        return _say("That's a switch: Tools \u2192 Lumen \u2192 Use Anki's original deck list. Turn it off again for Lumen's home screen.",
                    intent="deck_list")
    return None


_SCREENS = [
    (r"\bphone(?: remote)?\b|\b(?:iphone|android|mobile)\b|\bqr code\b|\bremote (?:on|from|with) my phone\b|\breview (?:on|from|with) my phone\b", "phone", "Open the Phone remote"),
    (r"\bset ?up (?:my |the )?(?:remote|clicker|controller|bluetooth) (?:buttons|keys)\b|\b(?:map|assign|learn) (?:my |the )?(?:remote|clicker) (?:buttons|keys)\b|\bremote (?:buttons|button setup)\b", "remote_setup", "Set up remote buttons"),
    (r"\b(?:game ?pad|controller|xbox|playstation|ps[45]|8bitdo|clicker|page turner|bluetooth remote|physical remote|remote settings)\b", "remote_settings", "Open Physical remote"),
    (r"\bparty\b|\bplay with (?:my )?friends\b|\bquiz (?:my )?friends\b|\bmultiplayer\b|\bgroup quiz\b|\bwith my class\b", "party", "Start a party"),
    (r"\b(?:play )?(?:a )?(?:study )?games?\b|\bclozle\b|\bsnake\b|\bbreakout\b|\bglide\b", "games", "Play a study game"),
    (r"\b(?:connect|hook up|link) (?:an? )?(?:ai apps?|claude desktop|claude code|cursor|chatgpt desktop)\b|\bmcp\b|\bconnect ai apps\b", "connect", "Connect AI apps"),
    (r"\b(?:check|look) for (?:an? |any )?(?:lumen )?(?:updates?|new(?:er)? versions?)\b|\bupdates? (?:for )?lumen\b|\blumen(?:'s)? (?:updates?|version)\b|"
     r"\bupgrade lumen\b|\b(?:is there|any|get|install) (?:an? |the )?new(?:er|est)? (?:lumen )?version\b|\bnew(?:er|est)? version of lumen\b|"
     r"\b(?:what|which) version\b(?! of anki)|^(?:lumen )?updates?\?*$|\b(?:open|show|go to) (?:the |lumen )?updates?\b|\bupdates? (?:page|section|settings|tab)\b|"
     r"^(?:are there |is there |got |any )?(?:any |an )?(?:new )?updates?\b(?: (?:for|to) (?:lumen|you|pip|this|the add-?on))?\??$|"
     r"\b(?:is|are) (?:lumen|it|this|the add-?on|pip|you)(?: \w+)? up to date\b|\blatest version\b|"
     r"\b(?:turn off|stop|disable|switch off|pause|no more|don't) (?:checking for |looking for |the )?(?:auto(?:matic)? )?updates?\b",
     "updates", "Open Updates"),   # (Profile > Updates; "update my filtered deck" is _r_filtered's)
    (r"\bsync\b|\bupload to ankiweb\b|\bankiweb\b", "sync", "Sync with AnkiWeb"),
    (r"\bprofile (?:&|and) insights\b", "profile", "Open Profile & Insights"),   # (the menu's name: Profile, not its Insights tab)
    (r"\binsights?\b|\bheat ?map\b|\bdashboard\b", "insights", "Open Insights"),
    (r"\b(?:anki )?(?:stats|statistics|graphs?|charts?)\b", "stats", "Open Anki's statistics"),
    (r"\bcustomi[sz]e\b|\bappearance settings\b", "customize", "Open Customize"),   # ("my appearance to dark" is a theme)
    (r"\b(?:settings|preferences|prefs|profile|options for lumen|lumen settings)\b", "profile", "Open Profile & Insights"),
    (r"\b(?:deck list|decks page|home ?screen|main screen|home|my decks)\b", "home", "Go to your decks"),
    (r"\b(?:the )?(?:add window|add screen|add cards window|card adder)\b", "add", "Open Add"),
    (r"\b(?:the )?(?:browser|browse window|card browser|browse)\b", "browse", "Open Browse"),
    (r"\bexplain (?:sidebar|panel|bubble)\b|\b(?:open|show|pull up|bring up|launch) (?:the )?(?:chatgpt|claude|google|openevidence|explain)\b",
     "chat", "Open Explain"),
    (r"\bwelcome tour\b|\bonboarding\b|\bset ?up lumen\b", "onboard", "Welcome tour"),
    (r"\b(?:tour|tutorial|walkthrough|show me around)\b", "coach", "Show me around"),
    (r"\bschedule (?:window|tab)\b|\bthe schedule\b", "break", "Open Schedule"),
]


@rule
def _r_list_decks(c, fixed, world, carry):
    if re.search(r"\b(?:list|show|what are|what) (?:all )?(?:of )?(?:my |the )?decks\b|\bwhat decks do i have\b|\bwhich decks\b|\bmy decks\?$", c) \
            and not re.search(r"\b(?:open|go to|study)\b", c):
        return _do([_step("list_decks", {})], "List your decks", "list_decks")
    return None


@rule
def _r_screens(c, fixed, world, carry):
    opening = re.search(r"^(?:open|show|launch|start|bring up|pull up|go to|take me to|get me to|switch to|go|let's|lets|i want to|want to|"
                        r"can i|how do i|where is|where's|where are|where do i find|let me see|let me|use|turn on|enable)\b|"
                        r"^(?:my |the )?\w+ (?:window|screen|page)$", c)
    for pat, aid, title in _SCREENS:
        if not re.search(pat, c):
            continue
        if aid in ("browse", "home", "add", "stats", "profile", "chat", "break") and not (opening or len(c.split()) <= 3):
            continue
        if aid == "browse" and target(re.sub(pat, " ", c), world).get("query"):
            continue   # "show my leeches in the browser": a search, below
        if aid in ("profile", "home") and re.search(r"\b(?:settings|options|preferences|prefs)\b", c):
            deck_opts = _options_deck(c, world)   # ("the settings for this deck", "pharm settings": a deck's options)
            if deck_opts is not None:
                return deck_opts
            if aid == "profile" and re.search(r"\bdecks?'?s?\b", c):
                continue
        if aid == "updates" and re.search(r"\b(?:turn off|stop|disable|switch off|pause|no more|don't)\b", c):
            return _say("Lumen looks for a new version every Saturday and asks before installing anything. To stop that, turn off "
                        "Check every Saturday in Profile \u2192 Updates.", [chip("Open Updates", "open updates")], "updates_off")
        if aid == "games" and re.search(r"\b(?:after|when i finish|turn off|stop|don't|disable)\b", c):
            return _say("Games after a deck are a switch in Customize → While you study (or Focus mode keeps them away).",
                        [chip("Turn on Focus", "turn on focus mode")], "games_off")
        if aid == "games" and re.search(r"\b(?:no|without|not|skip) (?:the |any )?(?:study )?games?\b", c):
            continue   # ("focus mode with no timer and no games": what they don't want)
        if aid == "sync" and re.search(r"\bphone\b|\bankimobile\b|\bankidroid\b", c):
            return _do([_step("run_action", {"id": "sync"})], "Sync with AnkiWeb", "sync",
                       "Syncing with AnkiWeb. Your phone gets the changes when AnkiMobile or AnkiDroid syncs too.")
        if aid in ("coach", "onboard") and world.get("look", "lumen") != "lumen":   # (they show you around Lumen's home screen)
            return _say("The tours show you around Lumen's home screen: Tools \u2192 Lumen \u2192 Look \u2192 Lumen's look first.",
                        intent="look")
        return _do([_step("run_action", {"id": aid})], title, "screen:" + aid)
    return None


@rule
def _r_focus(c, fixed, world, carry):
    c = re.sub(r"\bfocus (?=(?:timer|pomodoro)\b)", "", c)   # ("turn the focus timer off": the timer, not Focus)
    quiet = re.search(r"\b(?:be quiet|shut up|stop talking|stop chatting|stop the chatter|quiet mode|do not disturb|dnd|leave me alone|"
                      r"stop (?:popping up|interrupting|bugging me)|no (?:chatter|games)|silence)\b", c)
    if not (re.search(r"\bfocus\b", c) or quiet):
        return None
    if re.search(r"\b(?:what|which|where|should i|to|i need to|i should) focus on\b|\bfocus (?:on|more on) (?!mode)\w", c):
        return None
    rest = re.sub(_NO_TIMER, " ", _numberize(c))   # ("...without a timer", "focus on, timer off": Focus only)
    tw = r"(?:focus(?: mode)?|(?:the |my )?(?:(?:pomodoro|study) )?(?:timer|pomodoro)(?: timer)?)"
    if re.search(r"\b(?:turn|switch|shut) off " + tw + r"\s*(?:and|&|\+)\s*" + tw + r"\b", rest) and re.search(r"\bfocus\b", rest):
        # ("turn off focus and the timer": both off)
        steps = ([_step("set_focus_mode", {"on": False})] if world.get("focus") else []) + [_step("focus_timer", {"action": "pause"})]
        return _do(steps, "Turn off Focus mode, then pause the study timer" if len(steps) > 1 else "Pause the study timer",
                   "compound" if len(steps) > 1 else "timer")
    if re.search(r"\b(?:timer|pomodoro|minutes?)\b", rest):
        return None
    off = re.search(r"\b(?:off|disable|stop|pause|cancel|kill|exit|leave|end|quit|out of|get me out|no more|deactivate|unfocus|done with)\b", rest) and not quiet
    off = off or re.search(r"\byou can (?:talk|chat) again\b", c)
    want = not off
    if world.get("focus") is want:
        return _say("Focus is already " + ("on." if want else "off."), intent="focus")
    return _do([_step("set_focus_mode", {"on": want})], "Turn on Focus mode" if want else "Turn off Focus mode", "focus")


@rule
def _r_theme(c, fixed, world, carry):
    themes = world.get("themes") or ["pines", "system", "glass", "midnight", "sakura", "forest", "fjord", "ember"]
    names = world.get("theme_labels") or {}   # (the menu's names: "Misty pines", "Follow Anki", "Your picture")
    if not re.search(r"\b(?:theme|dark mode|light mode|night mode|dark theme|light theme|appearance|wallpaper|background picture|"
                     r"as (?:the |my )?background)\b", c):
        # a theme by the menu's name or its own, alone or after a switch word: "switch to misty pines", "make it fjord",
        # "follow anki", "use the glass look" (a deck called that still opens: "switch to forest" with a Forest deck)
        said = sorted({x.lower() for t in themes for x in (names.get(t), t) if x}
                      | {"follow anki", "misty pines", "your picture", "my picture", "my own picture", "my photo", "dark", "light"},
                      key=len, reverse=True)
        m = re.fullmatch(r"(?:(?:switch|change|swap|go|set it|turn it)(?: it| the look| the colou?rs?)? (?:to|back to|over to)|use|make it|go with|go|"
                         r"put on|try|apply|i want|i'd like|give me|let's do|lets do|let's go with|can i have|let me have)?\s*(?:the |a )?"
                         r"(?P<n>" + "|".join(re.escape(x) for x in said) + r")(?: (?:theme|look|one|colou?rs?|style|mode))?", c)
        if not m or exact_deck(m.group("n"), world) or (m.group("n") in ("dark", "light") and not m.group(0).startswith(("go ", "make it", "switch", "use"))):
            return None
    if re.search(r"\bflag\b", c):
        return None
    if world.get("look", "lumen") != "lumen":   # (Anki's own look: Anki's screens show no theme of Lumen's)
        return _say("With Anki's own look, your screens follow Anki's own light or dark mode, the theme in Anki's Preferences "
                    "(Appearance). Lumen's themes colour Lumen's own windows; for them on every screen: Tools \u2192 Lumen \u2192 "
                    "Look \u2192 Lumen's look.", intent="theme")

    def label(t: str) -> str:
        return names.get(t) or t.capitalize()

    # Your picture needs a picture first, so it's chosen in Customize (where a new one can be picked), not switched to
    if re.search(r"\b(?:your|my)(?: own)? (?:background )?(?:picture|photo|image|pic)\b|\bpicture of (?:my own|mine)\b", c):
        return _do([_step("run_action", {"id": "customize"})], "Open Customize", "theme",
                   f"{label('custom')} is chosen in Customize, under Appearance.")
    pick = None
    for t in themes:   # the names the menu and the bar show ("follow anki (light/dark)", "misty pines"), then the keys
        name = names.get(t, "").lower()
        if (name and re.search(r"\b" + re.escape(name) + r"\b", c)) or re.search(r"\b" + t + r"\b", c):
            pick = t
    if not pick:
        alias = [(r"\bfollow(?:s|ing)? anki\b|\bmatch(?:es|ing)? anki\b|\banki'?s (?:own )?(?:theme|colou?rs|light|dark)\b", "system"),
                 (r"\b(?:dark|night|black)\b", "midnight"), (r"\b(?:light|white|bright)\b", "glass"), (r"\b(?:pink|cherry|blossom)\b", "sakura"),
                 (r"\b(?:green|woods)\b", "forest"), (r"\b(?:blue|nord|ocean|arctic)\b", "fjord"), (r"\b(?:orange|warm|fire)\b", "ember"),
                 (r"\b(?:pine|trees|mountain|nature)\b", "pines"), (r"\b(?:system|auto|match my (?:os|computer|mac|windows))\b", "system")]
        for pat, t in alias:
            if re.search(pat, c) and t in themes:
                pick = t
                break
    if not pick:
        return _ask("Which theme?", [chip(label(t), f"change the theme to {t}") for t in ("pines", "system", "midnight", "glass")]
                    + [chip(label("custom"), "use my own picture as the theme")], "theme")
    return _do([_step("set_theme", {"theme": pick}, label(pick))], f"Theme: {label(pick)}", "theme")


# a timer they don't want, all of it ("focus mode, no pomodoro timer", "without starting a 25 minute timer", "i don't want a
# timer", "forget the timer", "timer not needed", "the timer can stay off"); what's left may still ask for one ("start a
# timer, no pomodoro")
_NO_TIMER = (r"\b(?:no|without|not|skip|minus|forget|instead of|ditch|(?:i )?(?:don't|dont|do not) (?:want|need|start|run|use|set)(?: up)?)"
             r"(?: (?:starting|running|using|setting(?: up)?|turning on))?(?: an?| the| any| my)?"
             r"(?: (?:\d+|pomodoro|study|focus)(?:[ -]?(?:minutes?|mins?|m))?)* (?:timer|pomodoro)(?: timer)?\b|"
             r"\b(?:(?:the|a|my) )?(?:(?:pomodoro|study) )?(?:timer|pomodoro)(?: timer)?(?: (?:is|can|should|will|stays?)(?: stay| be)?)?"
             r" (?:not needed|isn't needed|unnecessary|not necessary|optional|off)\b|"
             r"\b(?:keep|leave) (?:the |my )?(?:(?:pomodoro|study) )?(?:timer|pomodoro)(?: timer)?(?: (?:running|on|going))?\b")
_TIMER_W = r"(?:(?:the|my|that|this|a|an|your) )?(?:(?:pomodoro|study|focus|\d+[ -]?(?:minutes?|mins?|m)) )*(?:timer|pomodoro)(?: timer)?"
# a timer they want stopped: "turn off the timer", "timer off", "kill the pomodoro", "no more timer"
_TIMER_OFF = (r"\b(?:turn|switch|shut|cut) off " + _TIMER_W + r"\b|\b(?:turn|switch|shut|cut) " + _TIMER_W + r" off\b|"
              r"\b(?:pause|stop|halt|end|hold|cancel|kill|disable|get rid of|ditch|scrap|no more) " + _TIMER_W + r"\b|"
              r"\b(?:timer|pomodoro) off\b")


@rule
def _r_timer(c, fixed, world, carry):
    cn = _numberize(c)
    off = re.search(_TIMER_OFF, cn)
    c = re.sub(_NO_TIMER, " ", cn)
    if not off and not re.search(r"\b(?:timer|pomodoro|study block|study session timer)\b", c):
        return None
    n = re.search(r"\b(\d{1,3}) ?(?:-| )?(?:minutes?|mins?|m)\b", c) or re.search(r"\bpomodoro (?:of |for )?(\d{1,3})\b", c)
    mins = int(n.group(1)) if n and not off else None
    # ("the timer is annoying", "i'm done with the timer": a complaint about the timer itself, said alone, wants it stopped;
    # "i'm done with my break, resume the timer" is not one)
    gripe = re.fullmatch(_TIMER_GRIPE, c.strip())
    # ("the timer, kill it", "the pomodoro is too much, cancel it": "it" is the timer)
    off = off or (re.search(r"\b(?:timer|pomodoro)\b[^.;!?]*?[,.]\s*(?:(?:can|could|would) you |please )?(?:(?:kill|stop|cancel|end|pause|disable|"
                            r"get rid of|ditch|scrap|silence|mute) (?:it|that)|(?:turn|switch|shut) (?:it|that) off|(?:turn|switch|shut) off (?:it|that))\b", cn)
                  and not re.search(r"\b(?:start|begin|run|set up|turn on|switch on|put on)\b", cn))
    if off or gripe or re.search(r"\b(?:pause|stop|halt|end|hold)\b", c):
        act = "pause"
    elif re.search(r"\b(?:reset|restart|clear)\b", c):
        act = "reset"
    else:
        act = "start"
    args = {"action": act}
    if mins:
        args["minutes"] = max(1, min(180, mins))
    title = {"start": "Start the study timer", "pause": "Pause the study timer", "reset": "Reset the study timer"}[act]
    return _do([_step("focus_timer", args)], title + (f" ({mins} min)" if mins and act != "pause" else ""), "timer")


@rule
def _r_goal(c, fixed, world, carry):
    if not re.search(r"\b(?:daily )?goal\b|\breviews? (?:a|per) day goal\b", c):
        return None
    cn = _amount(c)
    n = _set_number(cn)
    goal = int(world.get("goal") or 150)
    if n is None:
        return _say(f"Your daily goal is {goal} reviews. Tell me a number to change it (“make my goal 200”).", intent="goal")
    if re.search(_RELATIVE, cn) and not re.search(r"\bto \d", cn):   # "raise my goal by 50": from what it is now
        down = re.search(r"\b(?:lower|decrease|reduce|cut|drop|subtract|fewer|less)\b", cn)
        n = goal - n if down else goal + n
    if n < 1 or re.search(r"(?:\bto|=)\s*-\s*\d", cn):
        return _say("A daily goal needs at least 1 review.", intent="goal")
    n = min(5000, n)
    return _do([_step("set_daily_goal", {"reviews": n})], f"Daily goal: {n} reviews", "goal")


def _set_number(cn: str, leave_out: str = "") -> int | None:
    """The number a "set X to N" request names: after to/at/=, else right before "a day"/"/day", else before new/reviews,
    else the first one. Numbers in the deck's own name (`leave_out`: "Boards::Step 2 CK") or after a numbered word
    ("lecture 3", "week 4") are never it."""
    t = re.sub(re.escape(leave_out), " ", cn) if leave_out else cn
    for pat in (r"(?:\bto|\bat|\bof|\bis|\bbe|=|:)\s*(\d{1,5})\b", r"\b(\d{1,5})\s*(?:/ ?d(?:ay)?\b|a day\b|per day\b|each day\b|every day\b|daily\b)",
                r"\b(\d{1,5})\s*(?:new|reviews?|cards?)\b", r"\b(\d{1,5})\b"):
        for m in re.finditer(pat, t):
            before = t[:m.start(1)].split()
            if not (before and before[-1] in _NUMBERED and before[-2:-1] not in (["a"], ["per"], ["each"], ["every"])):
                return int(m.group(1))
    return None


_RELATIVE = r"\b(?:raise|lower|increase|decrease|reduce|bump|cut|drop|up|add|subtract|boost)\b.*\bby \d+|\bby \d+ (?:more|less|fewer)\b|" \
            r"\b\d+ (?:more|fewer|less|extra)\b"


@rule
def _r_limits(c, fixed, world, carry):
    cn = _amount(c)
    new = re.search(r"\b(?:new (?:cards?|ones?|notes?)?|new cards? limit)\b", cn)
    rev = re.search(r"\b(?:reviews?|review limit|max(?:imum)? reviews?)\b", cn)
    perday = re.search(r"(?:/ ?day|/d\b|\ba day\b|\bper day\b|\beach day\b|\bdaily\b|\bevery day\b|\blimit\b|\bcap\b|\bmax(?:imum)?\b|\bonly (?:do|show|see)\b|\btoday\b)", cn)
    num = re.search(r"\b(\d{1,5})\b", cn)
    no_new = re.search(r"\bno (?:more )?new cards\b|\bstop (?:giving me |showing me )?new cards\b|\bpause new cards\b|\bzero new\b", cn)
    setto = re.search(r"\b(?:set|change|make|put|bump|lower|raise|drop|up|increase|decrease|reduce)\b.*\b(?:new cards?|new|reviews?)\b.*\bto -?\s*\d+", cn) \
        or re.search(_RELATIVE, cn) or re.search(r"^(?:new cards?|reviews?)\b.*[:=]\s*\d+$", cn)   # ("new cards for X: 40")
    if not ((new or rev) and (perday or no_new or setto) and (num or no_new)):
        return None
    if re.search(r"\b(?:goal)\b", cn) or re.search(r"\bhow many\b", cn):
        return None
    which = "new" if (new or no_new) and not (rev and rev.start() < (new.start() if new else 999)) else "reviews"
    if re.search(r"(?:\bto|\bat|=)\s*-\s*\d|\bminus \d|\bnegative\b", cn):
        return _say("A daily limit can't be below 0 (0 means none).", intent="daily_limit")
    today_only = bool(re.search(r"\b(?:today|tonight|just for today|for today)\b", cn)) and not re.search(r"\bevery day\b", cn)
    # which deck ("for the next 3 days": a deck's limit is every day or just today)
    cn = re.sub(r"\s+(?:for|over) (?:the )?(?:next |coming )?\d+ (?:days?|weeks?)\b|\s+for (?:this|the) week\b", "", cn)
    cn = re.sub(r"\s+(?:till|until|til|before|up to|through) (?!\d)[\w ']+$|\s+for now$", "", cn)   # ("... till my exam": how long, not which deck)
    dm = re.search(r"\b(?:for|in|on|of)\s+(?:the |my )?(?P<d>(?!today\b|tonight\b|each\b|every\b|a day\b|per\b)[\w :&>'-]+?)(?:\s+deck)?(?:\s+(?:to|at|=|is)\s+\d+|\s*[:=]\s*\d+|\s+(?:just )?(?:for )?today|\s*$)", cn)
    dname = dm.group("d").strip() if dm else ""
    if not dname:   # "cap my pharm reviews at 150": the deck before what is limited
        mm = re.search(r"\b(?:my|the) (?P<d>[\w &:'-]+?) (?:reviews?|new cards?)\b", cn)
        if mm and find_deck(mm.group("d"), world, normal_only=True).get("name"):
            dname = mm.group("d").strip()
    n = 0 if no_new else _set_number(cn, dname)
    dname = re.sub(r"\b(?:new cards?|reviews?|limit|per day|a day|daily|cards?)\b", "", dname).strip()
    if n is None:
        return None
    if re.search(_RELATIVE, cn) and not re.search(r"\bto \d", cn):
        # "raise new cards by 10": a deck's limit is set to a number, and it isn't known here what it is now
        dk = world.get("deck") if not dname else find_deck(dname, world, normal_only=True).get("name")
        return _ask("What should the limit be? I set it to a number, like \u201c"
                    + ("set new cards to 30" if which == "new" else "set reviews to 200") + " a day for "
                    + (short_deck(dk).split(" › ")[-1] if dk else "Pharmacology") + "\u201d.",
                    [chip(f"Open {short_deck(dk).split(' › ')[-1]}'s options", f"open the options for {dk}")] if dk else [], "daily_limit")
    if re.search(r"\b(?:this|current) deck\b|\bhere\b", cn) or (not dname and world.get("state") in ("overview", "review")):
        deck = world.get("deck")
    elif dname and dname not in ("all", "all decks", "every deck", "everything"):
        found = find_deck(dname, world, normal_only=True)
        if found.get("choices"):
            return _deck_ask(found, re.sub(r"\b" + re.escape(dname) + r"\b", "{}", c, count=1))
        deck = found.get("name")
        if not deck:
            return _ask(f"I couldn't find a deck called “{dname}”. Which deck?",
                        [chip(short_deck(d["name"]), f"set {'new cards' if which == 'new' else 'reviews'} to {n} a day for {d['name']}")
                         for d in _top_decks(world)[:4]], "which_deck")
    else:
        tops = _top_decks(world)
        return _ask("Which deck? (Each deck has its own limit.)",
                    [chip(short_deck(d["name"]), f"set {'new cards' if which == 'new' else 'reviews'} to {n} a day for {d['name']}"
                          + (" today" if today_only else "")) for d in tops[:4]], "which_deck")
    args = {"deck": deck, ("new_per_day" if which == "new" else "reviews_per_day"): n}
    if today_only:
        args["today_only"] = True
    what = "New cards" if which == "new" else "Reviews"
    return _do([_step("set_daily_limit", args)], f"{what} a day in {short_deck(deck).split(' › ')[-1]}: {n}" + (" (today)" if today_only else ""),
               "daily_limit")


def _top_decks(world: dict) -> list:
    cur = world.get("deck") or ""
    tops = [d for d in world.get("decks") or [] if "::" not in d["name"] and not d.get("filtered") and d["name"] != "Default"]
    tops.sort(key=lambda d: (d["name"] != cur.split("::")[0], d["name"].lower()))
    return tops


# ---- schedule: catch up, time away, cram
_CATCH = (r"\b(?:drowning|swamped|overwhelmed|buried in (?:\w+ ){0,2}?(?:reviews|cards|work|anki|due)|behind|backlog|catch (?:me )?up|catching up|caught up|too many (?:reviews|cards)|"
          r"spread (?:out )?(?:my |the |all |these |those )?(?:[\w&'-]+ ){0,4}?(?:reviews|overdue|backlog|cards|due|load|workload)|spread (?:them|it) out|"
          r"pil(?:e|ing) ?up|piled up|mountain of|so many reviews|reviews are killing me|can't keep up|cant keep up|get back on track|"
          r"even (?:it |them )?out|smooth (?:it |them )?out|(?:\d{2,}|hundreds of|thousands of|so many|tons of|a ton of) (?:overdue|due) (?:cards|reviews)|"
          r"(?:\d{3,}|hundreds of|thousands of|a ton of|tons of) (?:cards|reviews)(?! (?:a|per) day)(?=.*\b(?:help|ugh|what do i do|how|omg|dying|kill|too)\b))\b")


@rule
def _r_catch_up(c, fixed, world, carry):
    if not re.search(_CATCH, c):
        return None
    if re.search(r"\b(?:catch up|caught up) (?:on|with) (?:my )?(?:email|life|sleep|friends)\b", c):
        return None
    if re.search(r"\b(?:un-?)?bury\b", c):   # ("unbury the cards i buried in cardio": _r_bury)
        return None
    w = when(c, _today(world))
    days = w["days"] if w and w.get("days") else None
    # only the catching-up words go: "spread pharm cards due tomorrow" keeps pharm and due tomorrow
    rest = re.sub(r"\b(?:spread|spreading|out|even|smooth|catch(?:ing)?|me|up|caught|drowning|swamped|overwhelmed|buried in|behind|backlog|"
                  r"pil(?:e|ing|ed)|mountain|so many|too many|tons? of|a ton of|hundreds of|thousands of|killing|keep up|can't|cant|"
                  r"get back on track|help|ugh|omg|\d{2,} (?=(?:overdue |due )?(?:cards|reviews)))\b", " ", c)
    # ("catch me up on everything i missed last week": reviews you didn't do, not cards you pressed Again on)
    if re.search(r"\b(?:catch(?:ing)?|caught) (?:me )?up on (?:everything|all|what|stuff|the stuff|my reviews|the reviews) (?:that )?"
                 r"i(?:'ve| have)? (?:just )?(?:missed|skipped)\b", c):
        rest = re.sub(r"\bi(?:'ve| have)? (?:just )?(?:missed|skipped)\b", " ", rest)
    t = target(rest, world, None, text_ok=False)
    q = t.get("query") or ""
    single_deck = re.fullmatch(r'"deck:([^"]+)"', q)
    if not single_deck and _strip_topic(rest):   # a deck named exactly: the Schedule window can take it
        dk = exact_deck(_strip_topic(rest), world)
        if dk:
            single_deck = re.fullmatch(r'"deck:([^"]+)"', q_deck(dk))
    if q and not single_deck and q not in ("prop:due<0", "is:due"):
        # these cards, not a whole deck: spread them here (the Schedule window works on decks)
        span = w["range"] if w and w.get("range") else f"1-{max(2, days or 7)}"
        query = q if re.search(r"prop:due|is:due", q) else _and("prop:due<=0", _paren(q))
        return _do([_step("set_due", {"query": query, "days": span}, t["shown"])],
                   f"Spread {_lower(t['label'])} over {span.split('-')[-1]} days", "spread")
    args = {"mode": "catch_up"}
    if days:
        args["days"] = max(2, min(30, days))
    if single_deck:
        args["deck"] = single_deck.group(1)
    return _do([_step("take_a_break", args)], "Catch up: spread overdue reviews" + (f" over {args['days']} days" if days else "")
               + (f" in {short_deck(args['deck'])}" if single_deck else ""), "catch_up")


@rule
def _r_away(c, fixed, world, carry):
    if not re.search(r"\b(?:vacation|holiday|holidays|trip|going away|away for|be away|away (?:for )?\d+|travel\w*|out of town|day off|days off|week off|time off|taking .{0,20}\boff\b|"
                     r"going home|thanksgiving|christmas|spring break|winter break|summer break|visiting (?:family|my)|(?:i'm|im|i am|i'll be) (?:off|gone|out|away) (?:for|till|until|til|through|next|this|all|on)|"
                     r"won't be (?:around|here|studying)|offline for|"
                     r"(?:take|taking|need) a break|sick|wedding|conference|away from anki|can't study|cant study|won't be able to study|"
                     r"skip (?:the next |a few )?\d* ?days|pause (?:all )?(?:my )?(?:reviews|anki|everything|studying))\b", c):
        if not re.search(r"\b(?:postpone|push|delay|push back|move back|defer)\b.*\b(?:all|everything|every|my) (?:reviews|cards|anki)\b(?!.*\b(?:tagged|about|in|from)\b)", c) \
                and not re.search(r"\b(?:postpone|push back|delay)\b (?:all|everything|my reviews|reviews)$", c):
            return None
    if _EXCEPT.search(c) and re.search(r"\b(?:postpone|push|delay|defer|move|reschedule)\b", c):
        return None   # ("postpone my reviews till monday but not the cardio ones": Schedule can't leave cards out; _r_reschedule can)
    src = _source_day(c)
    if src and re.search(r"\b(?:to|until|till|til|into|for)\b.{0,25}\b" + _MOVE_DATE, c[:src.start()] + " " + c[src.end():]):
        return None   # ("delay my reviews for friday until monday": one day's reviews to another, _r_reschedule)
    w = when(c, _today(world))
    m = re.search(r"\b(?:for|over)\s+(\d{1,3})\s*(day|week)s?\b", _numberize(c))
    days = int(m.group(1)) * (7 if m.group(2) == "week" else 1) if m else (w["days"] if w and w.get("days") else None)
    if not m and re.search(r"\bweekend\b", c):
        days = 2
    args = {"mode": "going_away"}
    if days:
        args["days"] = max(1, min(60, days))
    return _do([_step("take_a_break", args)], "Postpone reviews" + (f" {_pl(args['days'], 'day')}" if days else ""), "going_away")


@rule
def _r_cram(c, fixed, world, carry):
    exam = re.search(r"\b(?:exam|test|shelf|boards?|midterm|final|nbme|comlex|cbse|ckse|block exam)\b", c) or \
        re.search(r"\bstep ?[123]\b(?= (?:is|exam|test)\b)|\b(?:for|before) (?:my |the )?step ?[123]\b", c)
    if re.search(r"^(?:how many|how much|count|what's due|whats due)\b", c) and not re.search(r"\bcram", c):
        return None
    cram = re.search(r"\bcram(?:ming)?\b(?! (?:deck|session))", c)
    if re.search(r"\b(?:filtered|cram deck|cram session|custom study)\b", c) or re.search(r"^(?:move|put|file|send|tag|label|suspend|flag|bury)\b", c):
        return None
    if re.search(r"\b(?:postpone|push|delay|defer|reschedule|bump)\b.*\b(?:till|until|til|to|after)\b", c) and not re.search(r"\bcram", c):
        return None   # ("postpone pharm till after my exam on the 14th": move those reviews, _r_reschedule)
    w = when(c, _today(world))
    prep = re.search(r"\b(?:prep|prepare|study for|get ready|before (?:my|the))\b", c)
    if not cram and not (exam and (w or prep)):
        return None
    if re.search(r"\b(?:end|stop|finish|quit|cancel|done)\b.*\bcram|\bcram\w*\b.*\b(?:off|over|done)\b", c):
        return _do([_step("run_action", {"id": "cram_end"})], "End the cram", "cram_end")
    if re.search(r"\b(?:start|continue|resume|keep) cramming\b|\bstart (?:my|the) cram\b", c) and (world.get("cram") or {}).get("active"):
        return _do([_step("run_action", {"id": "cram_start"})], "Start cramming", "cram_start")
    rest = re.sub(r"\b(?:exam|test|shelf|boards?|midterm|final|cram(?:ming)?|it|on|is|my|for|an?|the|this|next|coming|in|by|prep|prepare|"
                  r"study|get ready|i have|i've got|got|have|there's|there is|help|me|tomorrow|today|day|days|week|weeks|before|until|"
                  r"nbme|block|comlex|cbse|ckse|step ?[123])\b", " ", c)
    rest = re.sub(r"\b(?:" + "|".join(_WEEKDAYS) + r")\b|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\b|\d+(?:st|nd|rd|th)?", " ", rest)
    rest = _strip_topic(re.sub(r"[^\w& :-]", " ", rest))
    if rest and not find_deck(rest, world, normal_only=True):   # a long sentence: the word that names a deck
        for wd in rest.split():
            if len(wd) > 2 and find_deck(wd, world, normal_only=True).get("name"):
                rest = wd
                break
    args: dict = {}
    if w and w.get("days") is not None:
        args["exam_in_days"] = max(1, w["days"])
    label = ""
    if rest:
        found = find_deck(rest, world, normal_only=True)
        if found.get("choices"):
            return _deck_ask(found, re.sub(r"\b" + re.escape(rest) + r"\b", "{}", c, count=1) if rest in c else "cram {}")
        if found.get("name"):
            args["deck"] = found["name"]
            label = short_deck(found["name"])
        else:
            topic = find_topic(rest, world, tags_only=True)
            day = (" before " + w["label"]) if w and w.get("days") else ""
            if topic["tags"]:   # a tag, not a deck: Cram picks decks, so a filtered deck is the closest thing
                return _ask(f"Cram works on decks, and {_nice(rest)} is a tag in your collection. I can open Cram so you pick the "
                            f"decks, or make a filtered deck of {_nice(rest)} to review{day}.",
                            [chip("Open Cram", "open cram"), chip(f"Filtered deck of {_nice(rest)}", f"make a filtered deck of {rest}")],
                            "cram")
    if not (world.get("cram") or {}).get("supported", True):
        return _say("Cram needs Anki 23.12 or newer. I can make a filtered deck of what your exam covers instead.",
                    [chip("Make a filtered deck", "make a filtered deck of ")], "cram")
    title = "Cram for your exam" + (f": {label}" if label else "") + (f", {w['label']}" if w and w.get("days") else "")
    return _do([_step("cram_for_exam", args)], title, "cram")


# ---- reading: due counts, progress, weak spots, counts
@rule
def _r_due_short(c, fixed, world, carry):
    """'due tomorrow?', 'tomorrow's reviews', 'reviews friday': how many are due that day."""
    m = re.fullmatch(r"(?:what's |whats |how many )?(?:cards? |reviews? )?(?:due )?(today|tomorrow|this week|next week|on \w+|"
                     + "|".join(_WEEKDAYS) + r")(?:'s)?(?: reviews| cards| load| count)?", c)
    if not m or not re.search(r"\b(?:due|reviews?|cards?|load|count)\b", c):
        return None
    today = _today(world)
    if "week" in m.group(1):
        return _do([_step("forecast", {"days": 7})], "Reviews due in the next 7 days", "forecast")
    w = when(m.group(1), today)
    day = w["days"] if w else 0
    return _do([_step("forecast", {"days": max(2, day + 1), "day": day})], f"Reviews due {day_label(today, day)}", "forecast")


@rule
def _r_forecast(c, fixed, world, carry):
    if not re.search(r"\b(?:due|reviews?|cards?|forecast|look like|workload|load|how bad|how heavy|how busy|coming up|on the schedule|in store|"
                     r"how many (?:do i have|are there|will i have|have i got))\b", c):
        return None
    asking = re.search(r"^(?:how many|how much|what's|what is|whats|what does|what do|how bad|how heavy|how busy|how's|hows|do i have|will i have|anything|"
                       r"show me|tell me|check|forecast|what's coming|what is coming|anything)\b|\bhow many\b|\?$|\bforecast\b|\bworkload\b", c)
    if not asking or re.search(r"\b(?:suspend|move|flag|tag|delete|reset|bury|push|postpone|reschedule)\b", c):
        return None
    if not re.search(r"\b(?:due|forecast|workload|look like|coming up|how bad|how heavy|how busy|on the schedule|in store|"
                     r"reviews? (?:tomorrow|today|this week|on|friday|monday))\b", c) \
            and not re.search(r"\b(?:tomorrow|this week|next week|" + "|".join(_WEEKDAYS) + r")\b", c):
        return None
    if re.search(r"\b(?:did|done|studied|reviewed)\b.*\btoday\b", c):
        return None
    today = _today(world)
    w = when(c, today)
    week = re.search(r"\b(?:this|next|the|my) week\b|\bweek ahead\b|\bforecast\b|\bnext (\d+) days\b|\bcoming days\b", c)
    rest = re.sub(r"\b(?:how many|how much|cards?|reviews?|due|do|i|have|will|be|is|are|there|for|on|what's|what|whats|look|looks|like|schedule|store|"
                  r"does|forecast|workload|load|coming|up|anything|my|in|the|this|next|week|tomorrow|today|days?|\d+)\b", " ", c)
    rest = re.sub(r"\b(?:" + "|".join(_WEEKDAYS) + r")\b|[^\w& :#-]", " ", rest).strip()
    rest = _strip_topic(rest)
    if rest and len(rest) > 2:
        t = target(rest, world, None, text_ok=False)
        if t.get("query"):
            day = w["days"] if w and "range" not in w else 0
            q = "is:due" if day == 0 else f"prop:due={day}"
            return _do([_step("find_cards", {"query": _and(q, _paren(t["query"]))}, t["shown"],
                              title=f"{t['label']} due {w['label'] if w else 'today'}")],
                       f"Count {t['label']} due {w['label'] if w else 'today'}", "due_count", )
    if week and not (w and w.get("days") in (0, 1) and not re.search(r"\bweek\b", c)):
        n = 7
        m = re.search(r"\bnext (\d+) days\b", _numberize(c))
        if m:
            n = max(2, min(30, int(m.group(1))))
        return _do([_step("forecast", {"days": n})], f"Reviews due in the next {n} days", "forecast")
    day = w["days"] if w and w.get("days") is not None and "range" not in w else 0
    if day > 30:
        return _say("I can see 30 days ahead at most.", intent="forecast")
    return _do([_step("forecast", {"days": max(2, day + 1), "day": day})], f"Reviews due {day_label(today, day)}", "forecast")


@rule
def _r_overview(c, fixed, world, carry):
    if re.search(r"\b(?:wipe|reset|clear|erase|delete|forget)\b", c):
        return None
    if re.search(r"\b(?:how am i doing|how'm i doing|how did i do|my progress|progress today|today's progress|my streak|streak|"
                 r"how many (?:cards |reviews |times )?(?:did i|have i) (?:do|done|study|studied|review|reviewed)|my retention|retention|"
                 r"study (?:summary|overview|stats today)|am i on track|did i hit my goal|how close am i|how much (?:did i|have i) (?:do|done|studied))\b", c):
        topic = re.sub(r"\b(?:how am i doing|how'm i doing|how did i do|my retention|retention|on|in|with|at|for|my|today|this week|lately)\b", " ", c).strip()
        if topic and len(topic) > 2 and not re.search(r"\b(?:streak|progress|goal|track|summary|overview|did i|have i|close)\b", c):
            t = target(topic, world, None, text_ok=False)
            if t.get("query"):
                return _do([_step("topic_stats", {"query": t["query"]}, t["shown"], title=t["label"])], f"How you're doing in {t['label']}", "topic_stats")
        return _do([_step("study_overview", {})], "Today's progress", "overview")
    return None


@rule
def _r_weak(c, fixed, world, carry):
    if not re.search(r"\b(?:weak (?:spots?|areas?|points?|topics?|subjects?)|weakness(?:es)?|weakest|worst at|what am i (?:bad|worst|weak) at|"
                     r"what (?:do|should) i (?:focus|work) on|what (?:do i|am i) (?:keep )?(?:missing|struggling with|failing)|"
                     r"where am i (?:weak|struggling|losing points)|my worst (?:topics?|subjects?|areas?)|what do i keep (?:getting wrong|missing|failing|forgetting))\b", c):
        return None
    if re.search(r"\b(?:suspend|filtered|deck|flag|tag|study|drill|move)\b", c):
        return None
    w = when(c, _today(world))
    days = 14
    if re.search(r"\b(?:today)\b", c):
        days = 1
    elif re.search(r"\b(?:this|past|last) week\b", c):
        days = 7
    elif re.search(r"\b(?:this|past|last) month\b", c):
        days = 30
    elif w and w.get("days") and re.search(r"\b(?:past|last)\b", c):
        days = max(1, min(90, w["days"]))
    return _do([_step("weak_spots", {"days": days})], f"Your weak spots (last {days} days)", "weak_spots")


@rule
def _r_count(c, fixed, world, carry):
    m = re.search(r"\b(?:how many|how much|count|number of|total|do i (?:have|got) any|are there any|any)\b", c)
    if not m:
        return None
    if re.search(r"\b(?:did i|have i) (?:do|done|study|studied|review|reviewed)\b(?!.*\bwrong\b)", c) and not re.search(r"\b(?:wrong|again|miss|fail)", c):
        return None
    if re.search(r"\b(?:suspend|unsuspend|move|flag|tag|delete|reset|bury|make|create)\b", c.split(m.group(0))[0]):
        return None
    rest = c[m.end():] if m.start() == 0 else c
    t = target(rest, world, carry, allow_all=True)
    if not t.get("query"):
        if re.search(r"\bcards?\b", c) and not re.search(r"\b(?:due|new)\b", c):
            return _do([_step("find_cards", {"query": "deck:*"}, "All your cards")], "Count all your cards", "count")
        return None
    return _do([_step("find_cards", {"query": t["query"]}, t["shown"], title=t["label"])], f"Count {t['label'][:1].lower() + t['label'][1:]}", "count")


@rule
def _r_wrong_today(c, fixed, world, carry):
    if re.search(r"\bagain (?:in|on|next|tomorrow|after|later|this|by)\b", c):
        return None
    if re.search(r"^(?:what|which|show|list|tell)\b.*\b(?:wrong|miss|missed|fail|failed|again|forgot)\b", c) or re.search(r"\bmy (?:mistakes|misses)\b", c):
        t = target(c, world, carry)
        if t.get("ask") in ("when", "stale"):
            return _when_ask(t["ask"], world, "show", "show me {}")
        q = t.get("query") if t.get("query") and "rated:" in t.get("query", "") else None
        if not q:
            label = "Cards you pressed Again on today"
            q = "rated:1:1"
            if re.search(r"\b(?:this week|lately|recently)\b", c):
                q, label = "rated:7:1", "Cards you pressed Again on this week"
            elif re.search(r"\byesterday\b", c):
                q, label = "rated:2:1 -rated:1:1", "Cards you pressed Again on yesterday"
            t = _target(q, label)
        if re.search(r"^(?:show|list|pull up|open)\b", c):
            return _do([_step("browse", {"query": t["query"]}, t["shown"])], f"Show {t['label'][:1].lower() + t['label'][1:]}", "browse_wrong")
        return _do([_step("find_cards", {"query": t["query"]}, t["shown"], title=t["label"])], t["label"], "wrong_today",
                   chips=[chip("Show them", "show them in browse"), chip("Make a filtered deck of them", "make a filtered deck of them")])
    return None


# ---- changes to cards
@rule
def _r_cannot(c, fixed, world, carry):
    """Things Anki or Lumen can't do from here: say so, and offer the closest thing."""
    if re.search(r"\b(?:delete|erase|trash|destroy|get rid of|remove|nuke|ditch|yeet|axe|scrap|bin)\b", c) \
            and not re.search(r"\b(?:deck|decks|folder|tags?|flags?|filtered|limit|from|out of)\b", c):
        # ("delete that card on digoxin" with no card on screen is one card, not every card that mentions digoxin: no
        # "suspend them instead" for all of those)
        t = target(re.sub(r"\b(?:delete|erase|trash|destroy|get rid of|remove|nuke|ditch|yeet|axe|scrap|bin|permanently|forever)\b", " ", c),
                   world, carry, default_this=True, strict=bool(re.search(r"\bthat (?:card|one|note|question|flashcard) (?:on|with|about|for|in)\b", c)))
        what = t.get("label", "those cards") if t.get("query") else "cards"
        chips = [chip("Suspend them instead", f"suspend {_ref(t)}"), chip("Show them in Browse", f"show {_ref(t)} in browse")] if t.get("query") \
            else [chip("Open Browse", "open the browser")]
        return _say(f"I can't delete cards. I can suspend {what[:1].lower() + what[1:] if t.get('query') else 'them'} instead (they stop coming up, "
                    "and one Undo brings them back), or show them in Browse, where you can delete them yourself (Notes → Delete).",
                    chips, "cannot_delete")
    if re.search(r"\b(?:ease|interval modifier|easy bonus|starting ease|fsrs|desired retention|learning steps|relearning steps|"
                 r"graduating interval|max(?:imum)? interval|leech threshold|leech action)\b", c) and not re.search(r"\b(?:how|what)\b", c):
        dk = world.get("deck") or ""
        return _say("That's a deck option, and I don't change those. The deck's Options window has it."
                    + (" I can open it for you." if dk else ""),
                    [chip(f"Open {short_deck(dk).split(' › ')[-1]}'s options", f"open the options for {dk}")] if dk else [], "cannot_options")
    if re.search(r"\b(?:export|import|share (?:my |this |the )?deck|download (?:a |the )?deck|install (?:an? )?add-?on|apkg|ankihub|subscribe to)\b", c):
        return _say("I can't do that one from here. Anki's File menu has Import and Export, and Tools → Add-ons installs add-ons.",
                    intent="cannot_file")
    if re.search(r"\b(?:answer|grade|rate) (?:this|the|it|cards?)\b|\bpress (?:good|easy|hard|again) for me\b|\bmark (?:it|this) (?:good|easy|hard)\b", c):
        return _say("I don't answer cards for you: that's the part that makes them stick. Press Again, Hard, Good or Easy (1 to 4).",
                    intent="cannot_answer")
    if re.search(r"\b(?:write|generate|make|create) (?:me )?(?:\d+ |some |a few |a bunch of |more )?(?:new )?(?:flash)?cards? (?:about|on|for|from|covering)\b", c):
        return _say("Writing new cards about a topic needs AI. I can add one you dictate: "
                    "“add a card: front … back …”, or open Add.", [chip("Open Add", "open the add window")], "needs_ai", True)
    if re.search(r"\b(?:make|making) (?:\w+ )?(?:easier|harder|lighter|less (?:heavy|painful)|more manageable)\b|\b(?:easier|lighter) (?:day )?tomorrow\b", c):
        topic = re.sub(r"\b(?:make|making|easier|harder|lighter|less|heavy|painful|more|manageable|tomorrow|today|day|for me|a bit|lil|little)\b", " ", c)
        t = target(topic, world, carry, text_ok=False)
        nm = (t.get("label") or "").replace(" cards", "") if t.get("query") else ""
        phrase = topic.strip() if t.get("query") else ""
        chips = []
        if phrase:
            chips.append(chip(f"Spread tomorrow's {nm} reviews over 3 days", f"spread {phrase} cards due tomorrow over 3 days"))
            chips.append(chip(f"Make a filtered deck of {nm} to get ahead today", f"make a filtered deck of {phrase} cards due tomorrow"))
        else:
            chips.append(chip("Spread my reviews out", "spread out my reviews"))
        chips.append(chip("Fewer new cards tomorrow", "set new cards to 10 a day"))
        return _ask("Anki can't make cards easier, but I can lighten the load. Which would help?", chips, "lighter")
    return None


def _ref(t: dict) -> str:
    q = t.get("query") or ""
    if q.startswith("cid:"):
        return "this card"
    if q.startswith("lumen:selected"):
        return "the selected cards"
    return (t.get("label") or "them").lower() if t.get("label") else "them"


@rule
def _r_unsuspend_follow(c, fixed, world, carry):
    last = world.get("last") or {}
    # ("...them too", not "...because they were too hard": a reason says which cards, and _r_suspend asks)
    if re.search(r"\bunsuspend\b", c) and re.search(r"\b(?:too(?=\s*(?:[,.!?;]|$|\b(?:and|then|please|now)\b))|as well|also|the \d+ suspended|"
                                                 r"those suspended|the suspended ones)\b", c) \
            and last.get("suspended_query") and not re.search(r"\b(?:because|cuz|cause|since)\b", c):
        return _do([_step("unsuspend_cards", {"query": last["suspended_query"]}, f"the {last.get('suspended', '')} suspended cards".replace("  ", " "))],
                   "Unsuspend them too", "unsuspend")
    return None


_SUSPEND = r"\bsuspend\b|\bshelve\b|\b(?:take|pull|remove|get|yeet|kick|boot|toss|throw) (?:\w+ ){0,4}out of (?:my )?(?:rotation|study|studying|reviews|queue)\b|" \
           r"\bstop (?:showing|giving) me\b|" \
           r"\b(?:get rid of|remove|drop|kick) (?:\w+ ){0,4}from (?:my )?(?:reviews|rotation|study|studying|queue)\b|" \
           r"\b(?:never|don't|dont|do not) (?:want to |wanna )?(?:see|show me) (?:\w+ ){0,3}again\b|" \
           r"\b(?:disable|deactivate|lock)\b|\bturn off (?!focus|(?:the |my |all |its |their )?(?:" + _COLOURS + r"[ -])?flags?\b)|\bpause (?!(?:the |my )?(?:timer|pomodoro|all|reviews|anki|everything|new cards))"
_UNSUSPEND = r"\bunsuspend\b|\bun-suspend\b|\bunlock\b|\bre-?enable\b|\breactivate\b|\bactivate\b|\bturn on (?!focus)\b|\bbring back\b|" \
             r"\b(?:add|put) (?:\w+ ){0,4}back (?:in(?:to)?|to) (?:my )?(?:rotation|study|reviews)\b|\brelease\b|\bunpause\b|\bresume\b(?! cram)"


@rule
def _r_suspend(c, fixed, world, carry):
    un = re.search(_UNSUSPEND, c)
    su = re.search(_SUSPEND, c)
    if not (un or su):
        return None
    if re.search(r"\b(?:new cards?|reviews?) (?:a|per) day\b|\btimer\b|\bfocus\b|\bremote\b|\bgames?\b", c):
        return None
    tool = "unsuspend_cards" if un else "suspend_cards"
    verb = "unsuspend" if un else "suspend"
    rest = re.sub(r"\b(?:take|pull|remove|get|yeet|kick|boot|toss|throw|drop)\b(?=(?: \w+){0,4} (?:out of|from) (?:my )?(?:rotation|study|studying|reviews|queue)\b)|"
                  r"\bout of (?:my )?(?:rotation|study|studying|reviews|queue)\b|\bstop (?:showing|giving) me\b|\b(?:un-?)?suspend\w*|\bshelve\b|"
                  r"\bget rid of\b|\bfrom (?:my )?(?:reviews|rotation|study|studying|queue)\b|\b(?:want to |wanna )?(?:see|show me)\b|\bagain\b|"
                  r"\b(?:un)?lock\b|\bre-?enable\b|\b(?:re|de)?activate\b|\bturn (?:on|off)\b|\bbring back\b|\b(?:add|put) back\b|"
                  r"\brelease\b|\bunpause\b|\bresume\b|\bpause\b|\bdisable\b", " ", c)
    # "unsuspend the cards you just suspended", "...i suspended by mistake": some of the suspended cards, and Anki keeps no
    # record of when or why a card was suspended, so it asks (never every suspended card), with "undo that" and your last
    # change's cards one tap away
    if un and re.search(r"\b(?:you|pip)(?:'ve| have)?(?: just| recently| earlier| last| accidentally| mistakenly)? suspended\b|"
                        r"\bi (?:just|recently|earlier|accidentally|mistakenly|wrongly|unintentionally) suspended\b|"
                        r"\bi(?:'ve| have)? suspended\b(?=\s+(?:today|yesterday|this (?:morning|afternoon|evening|week|month)|last|on|since|"
                        r"earlier|recently|before|after|during|over the|in the (?:last|past)|an? |\d|few|couple))|"
                        r"\bsuspended\b.*\b(?:by (?:mistake|accident)|accidentally|because|cuz|cause|since)\b", c):
        last = world.get("last") or {}
        chips = [chip(last.get("label") or "Those cards", "unsuspend them")] if last.get("query") else []
        return _ask("Which cards should I unsuspend? Name them (“unsuspend my renal leeches”), or say “undo that” to put back "
                    "my last change.", chips + [chip("Undo my last change", "undo that")], "which_cards")
    # "unsuspend my suspended cards", "...everything i suspended": the suspended ones, unless a day says which (there is no
    # search for when a card was suspended, so "...i suspended today" is asked about)
    if un and re.search(r"\b(?:currently |already |all |my |the |i |i've |i have |you )(?:just )?suspended\b(?!\s+(?:today|yesterday|this|"
                        r"last|on|since|earlier|recently|before|after|during|over|in the|\d))", c):
        rest += " suspended"
    t, ask = _cards_or_ask(rest, world, carry, verb, f"{verb} the cards tagged {{}}", default_this=bool(world.get("card")), allow_all=True)
    if ask:
        return ask
    if un and re.search(r"(?<![-\w])is:suspended\b", t["query"]):   # ("unsuspend my suspended X": unsuspending finds them)
        t["query"] = re.sub(r"\s*(?<![-\w])is:suspended\b\s*", " ", t["query"]).strip() or "is:suspended"
        if t["query"] == "is:suspended":
            t["label"] = "all suspended cards"
    return _do([_step(tool, {"query": t["query"]}, t["shown"])], f"{verb.capitalize()} {_lower(t['label'])}", verb)


def _lower(s: str) -> str:
    return s[:1].lower() + s[1:] if s and not s[:2].isupper() and not re.match(r"[A-Z][a-z]+ ?›|[A-Z][a-z]*\d|UWorld|AMBOSS|[A-Z]{2}", s) else s


@rule
def _r_bury(c, fixed, world, carry):
    unb = re.search(r"\bunbury\b|\bun-bury\b|\bbring back (?:my |the )?buried\b", c)
    b = re.search(r"\bbury\b|\bhide (?:\w+ ){0,3}(?:until|till|for) (?:tomorrow|today|the day|later)\b|\bskip (?:this|it|that|these|them)\b(?! days)|"
                  r"\bhide (?!(?:you|yourself|pip|the (?:assistant|buddy|mascot|bar))\b)(?:it|this|that|them|these|those|all|my|the)\b|"
                  r"\bsnooze\b|\bnot today\b|\bdeal with (?:it|this|them) tomorrow\b|\bsee (?:it|this|them) tomorrow\b|"
                  r"\bchill (?:with|on) (?:it|this|that|them|these|those|the|my|all)\b", c)
    if not (unb or b):
        return None
    rest = re.sub(r"\bunbury\b|\bun-bury\b|\bbury\b|\bhide\b|\bskip\b|\bsnooze\b|\bchill\b|\buntil tomorrow\b|\bfor (?:today|the day)\b|\bnot today\b", " ", c)
    verb = "unbury" if unb else "bury"
    if unb and not re.search(r"\b(?:this|these|selected|them|it)\b", rest) and not _strip_topic(rest):
        rest = "buried " + rest
    t, ask = _cards_or_ask(rest, world, carry, verb, f"{verb} the cards tagged {{}}", default_this=bool(world.get("card")), allow_all=bool(unb))
    if ask:
        return ask
    tool = "unbury_cards" if unb else "bury_cards"
    return _do([_step(tool, {"query": t["query"]}, t["shown"])], f"{verb.capitalize()} {_lower(t['label'])}", verb)


@rule
def _r_bare_colour(c, fixed, world, carry):
    """Just "red" (or "flag red") while a card is on screen or cards are selected: flag it."""
    m = re.fullmatch(r"(?:flag )?(red|orange|yellow|green|blue|pink|turquoise|teal|cyan|purple|violet)(?: flag)?", c)
    if not m or not (world.get("card") or world.get("selected")):
        return None
    n = _FLAG_WORDS[m.group(1)]
    q, lab = (f"cid:{world['card']['cid']}", "this card") if world.get("card") else ("lumen:selected", "the selected cards")
    return _do([_step("flag_cards", {"query": q, "flag": n}, lab)], f"Flag {lab} {FLAGS[n]}", "flag")


@rule
def _r_flag(c, fixed, world, carry):
    unf = re.search(r"\bunflag\b|\b(?:remove|clear|take off|delete) (?:the |all |its |their |my )?(?:" + _COLOURS + r"[ -])?flags?\b|\bno flag\b|"
                    r"\b(?:turn|switch|take) (?:the |all |my |its |their )?(?:" + _COLOURS + r"[ -])?flags? off\b|"
                    r"\b(?:turn|switch|take) off (?:the |all |my |its |their )?(?:" + _COLOURS + r"[ -])?flags?\b", c)
    f = re.search(r"\bflag\b|\bflag (?:it|this|them)\b|\bmark (?:\w+ ){0,3}(?:red|orange|green|blue|pink|turquoise|purple)\b|\bcolou?r (?:it|this|them)\b|"
                  r"\b(?:put|set|make|turn|paint) (?:it|this|that|these|those|them|this card|this one|the selected cards) (?:on |to |as )?(?:red|orange|green|blue|pink|turquoise|purple)\b|"
                  r"\b(?:change|turn|switch) (?:\w+ ){0,4}?(?:flagged|flags|ones)\b(?: \w+){0,3}?(?: (?:to|into))? (?:red|orange|green|blue|pink|turquoise|purple)\b", c)
    if not (unf or f):
        return None
    if re.search(r"^(?:show|find|study|make|create|how many|count|open|list)\b|\bfiltered\b", c):
        return None
    # which cards can be named by a flag too ("flag my red flags blue", "flag the red ones blue"): those words say which
    # cards, the other colour is the new flag
    named = r"\b" + _COLOURS + r"(?:\s*(?:,|and|or|&)\s*" + _COLOURS + r")*(?:[ -]?(?:flagged|flags)| ones)\b|" \
            r"\bflagged " + _COLOURS + r"(?:\s*(?:,|and|or|&)\s*" + _COLOURS + r")*\b"   # ("unflag everything flagged red or blue")
    # (a card has one flag, so "my red flags and my blue flags" are either colour: listed, not stacked)
    which = " and ".join(m.group(0) for m in re.finditer(named, c))
    c2 = re.sub(named, " ", c)
    color = 0 if unf else 1
    if not unf:
        for wd, n in _FLAG_WORDS.items():
            if re.search(r"\b" + wd + r"\b", c2):
                color = n
                break
        else:
            which, c2 = "", c   # ("flag my red flags": no other colour, so red is the flag)
            for wd, n in _FLAG_WORDS.items():
                if re.search(r"\b" + wd + r"\b", c):
                    color = n
                    break
        m = re.search(r"\bflag (\d)\b", c)
        if m and 1 <= int(m.group(1)) <= 7:
            color = int(m.group(1))
    rest = re.sub(r"\bunflag\b|\bflags?\b|\bflagged\b|\bmark\b|\bcolou?r\b|\bpaint\b|\b(?:remove|clear|take off|delete) (?:the |all |its |their )?\b|\b(?:red|orange|yellow|green|blue|pink|turquoise|teal|cyan|purple|violet)\b|\bas\b", " ", c2) + " " + which
    t, ask = _cards_or_ask(rest, world, carry, "flag", "flag the cards tagged {} " + FLAGS[color], default_this=bool(world.get("card")),
                           allow_all=True)
    if ask:
        return ask
    title = f"Remove flags from {_lower(t['label'])}" if color == 0 else f"Flag {_lower(t['label'])} {FLAGS[color]}"
    return _do([_step("flag_cards", {"query": t["query"], "flag": color}, t["shown"])], title, "flag")


@rule
def _r_mark(c, fixed, world, carry):
    m = re.search(r"\b(unmark|mark)\b(?! (?:\w+ ){0,3}(?:red|orange|green|blue|pink|turquoise|purple|good|easy|hard|again))", c)
    if not m or re.search(r"\bmark\b.*\bas\b", c):
        return None
    if re.search(r"^(?:show|find|study|how many|count|list)\b|\bfiltered\b|\bmarked\b", c):
        return None
    rest = re.sub(r"\b(?:un)?mark\b", " ", c)
    t, ask = _cards_or_ask(rest, world, carry, m.group(1), m.group(1) + " the cards tagged {}", default_this=bool(world.get("card")))
    if ask:
        return ask
    q = t["query"].replace("cid:", "cid:") if not t["query"].startswith("cid:") else t["query"]
    tool = "remove_tags" if m.group(1) == "unmark" else "add_tags"
    return _do([_step(tool, {"query": q, "tags": "marked"}, t["shown"])], f"{m.group(1).capitalize()} {_lower(t['label'])}", "mark")


@rule
def _r_reset(c, fixed, world, carry):
    if not re.search(r"\b(?:reset|forget|start (?:it |them |these |this )?over|from scratch|(?:wipe|clear|erase) (?:the |my |all |its |their )?(?:progress|history)|"
                     r"make (?:it|them|these|this|\w+ cards?) new again|"
                     r"relearn (?:it|them|these|this) from|back to new|as new|clear (?:the )?(?:progress|history))\b", c):
        return None
    if re.search(r"\b(?:timer|pomodoro|goal|limit|theme|settings)\b", c):
        return None
    rest = re.sub(r"\b(?:reset|forget|start over|from scratch|wipe|erase|progress|history|make|new again|relearn|back to new|as new|clear|to new)\b", " ", c)
    t, ask = _cards_or_ask(rest, world, carry, "reset", "reset the cards tagged {}", default_this=bool(world.get("card")))
    if ask:
        return ask
    return _do([_step("reset_cards", {"query": t["query"]}, t["shown"])], f"Reset {_lower(t['label'])} to new", "reset")


_MOVE_DATE = r"(?:(?:day after tomorrow|the (?:next )?day after|the next day|tomorrow|today|tonight|next weekend|this weekend|weekend|next week|next month|(?:in |for )?(?:a |\d+ |a couple of |a few )(?:days?|weeks?|months?)|" \
             r"(?:next |this |on )?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)|later|" \
             r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d{1,2}(?:st|nd|rd|th)?|\d{1,2}(?:st|nd|rd|th)? (?:of )?(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*|\d{1,2}/\d{1,2}|" \
             r"the \d{1,2}(?:st|nd|rd|th))\b)"


_DAY_WORD = r"(?:today|tonight|tomorrow|" + "|".join(_WEEKDAYS) + r")"
# The day the cards are due now, when a request moves them from one day to another: "tomorrow's reviews", "from friday",
# "the cards due tomorrow" (when a day to move them to is also said)
_FROM_DAY = re.compile(r"(?<!\bto )(?<!\buntil )(?<!\btill )(?<!\bfor )(?<!\bon )(?<!\bby )\b(?P<a>" + _DAY_WORD + r")"
                       r"(?:'?s(?= (?:[\w&-]+ ){0,3}?(?:cards|reviews|load|stack|ones|stuff|pile)\b)|(?= (?:cards|reviews)\b))|"
                       r"\bfrom (?P<b>" + _DAY_WORD + r")\b|"
                       r"\b(?:that are |that's |which are )?(?:due|for|on) (?:on |for )?(?P<c>" + _DAY_WORD + r")\b")
_RESCHEDULE_VERBS = r"\b(?:reschedule|postpone|push|delay|defer|move|shift|bump|make|set|show|bring|see|send)\b"


def _source_day(cn: str):
    """Where a request names the day cards are due now (_FROM_DAY), or None. "Due tomorrow" alone is the day they move to
    ("make my renal cards due tomorrow"), so it counts only when a day to move them to is said too."""
    src = _FROM_DAY.search(cn)
    if src and src.group("c") and not re.search(r"\b(?:to|until|till|til|into|for)\b.{0,25}\b" + _MOVE_DATE, cn[:src.start()] + " " + cn[src.end():]):
        return None
    return src


@rule
def _r_reschedule(c, fixed, world, carry):
    # (what they'll do afterwards is not a day to move cards to: "tag what i missed today with redo so i see them on friday")
    cn = re.sub(r"\s+so (?:that )?(?:i|we)\b.*$", "", _numberize(c))
    today = _today(world)
    # "the cards i missed on monday" says which cards, not the day they move to: kept out of the day, given back for the cards
    said_when = ""
    for _q, _l, (a, b) in sorted(_dated(cn, today), key=lambda x: -x[2][0]):
        if re.search(r"(?<!\bmessed )\b(?:back|up)\s*$", cn[:a]):   # ("bring the cards i missed back on friday": the day they move to)
            continue
        said_when, cn = cn[a:b] + " " + said_when, cn[:a] + " " + cn[b:]
    # (so is "today" in "the cards i got wrong today", "today's misses": never the day they move to)
    for m in reversed(list(re.finditer(_AGAIN_DID + r"\s+(?:(?:it|them|those|these)\s+)?(?P<d>today|yesterday)\b|"
                                       r"\b(?P<e>(?:today|yesterday)'?s (?:misses|missed|mistakes|fails|wrong ones))\b", cn))):
        g = "d" if m.group("d") else "e"
        said_when, cn = m.group(g) + " " + said_when, cn[:m.start(g)] + " " + cn[m.end(g):]
    # ("make a filtered deck of what i missed today to study on saturday": the day they study it, not a day to move cards to)
    if re.search(r"\bfiltered deck\b|\bcustom study\b", cn) and re.search(r"\bto (?:study|review|redo|do|go over|look at|practice|cram)\b|"
                                                                       r"\bfor (?:my |the |an? )?(?:exam|test|quiz|shelf|boards?|midterm|final)\b", cn):
        return None
    verb = re.search(_RESCHEDULE_VERBS, cn)
    if not verb:
        return None
    dated = re.search(r"\b(?:to|until|till|til|for|on|by|in|due|again|back|forward|off)\b.{0,25}\b" + _MOVE_DATE, cn) or \
        re.search(r"\b(?:push|postpone|delay|defer|move|shift|bump)\b.{0,40}\b(?:back|forward|later|off)\b(?: (?:by )?\d+ (?:days?|weeks?))?", cn) or \
        re.search(r"\b(?:push|postpone|delay|defer|move|shift|bump)\b.{0,40}?\b(?:this|next) (?:weekend|week|month|" + "|".join(_WEEKDAYS) + r")\b", cn) or \
        re.search(r"\breschedule\b", cn) or re.search(r"\bdue (?:" + _MOVE_DATE + r")", cn)
    if not dated:
        return None
    if re.search(r"\b(?:new cards?|reviews?) (?:a|per) day\b|\bgoal\b|\btimer\b", cn):
        return None
    if re.search(r"\bmove\b.*\b(?:to|into)\b (?:the |my |a )?(?:new )?(?:deck|folder)\b", cn):
        return None
    # "push tomorrow's reviews to friday": tomorrow says which cards, friday the day they move to
    src = _source_day(cn)
    src_day = None
    if src:
        said = src.group("a") or src.group("b") or src.group("c")
        sw = when(said, today)
        src_day = sw["days"] if sw else None
        if said in _WEEKDAYS and _WEEKDAYS.index(said) == today.weekday():
            src_day = 0   # (on a Friday, "friday's reviews" are today's)
        cn = (cn[:src.start()] + " " + cn[src.end():]).strip()
    w = when(cn, today)
    if src:   # the day after "to" ("i'm away on friday, push friday's reviews to saturday": saturday)
        for tm in reversed(list(re.finditer(r"\b(?:to|until|till|til|into)\b", cn))):
            tw = when(cn[tm.end():], today)
            if tw:
                w = tw
                break
    if src_day is not None and re.search(r"\bthe (?:next )?day after\b(?! tomorrow)|\bthe next day\b", cn):
        w = {"days": src_day + 1, "label": day_label(today, src_day + 1)}
    if w and re.search(r"\b(?:till|until|til) after\b|\bafter (?:my|the) (?:exam|test|shelf|boards?|midterm|final)\b", cn) and w.get("days") is not None \
            and not w.get("range"):   # "till after my exam on the 14th": the day after it
        n = w["days"] + 1
        w = {"days": n, "label": day_label(today, n)}
    back = re.search(r"\b(?:back|later|off) (?:by )?(\d+) (day|week)s?\b|\b(\d+) (day|week)s? (?:back|later)\b", cn)
    if back:
        n = int(back.group(1) or back.group(3)) * (7 if (back.group(2) or back.group(4)) == "week" else 1)
        w = {"days": n, "label": day_label(today, n) if n < 7 else f"in {n} days"}
    if not w:
        if re.search(r"\b(?:push|postpone|delay|defer)\b", cn):
            w = {"days": 1, "label": "tomorrow"} if re.search(r"\b(?:this|it|that)\b", cn) and world.get("card") else None
        if not w:
            return _ask("To which day?", [chip(lab, f"{c} {lab.lower()}") for lab in ("Tomorrow", "In 3 days", "Next week")
                                          if not (src_day == 1 and lab == "Tomorrow")], "which_day")
    if w.get("alt"):   # "3/12": 3 Dec or 12 Mar
        return _ask("Which day do you mean?", [chip(x["label"], c.replace(w["said"], form)) for x, form in ((w, w["forms"][0]), (w["alt"], w["forms"][1]))],
                    "which_day")
    days = w.get("range") or str(w["days"])
    rest = re.sub(_RESCHEDULE_VERBS, " ", cn)
    rest = re.sub(r"\b(?:to|until|till|til|for|on|by|in|due|again|back|forward|off|later|over|the|next|coming|this|after)\b\s*" + _MOVE_DATE + r"?", " ", rest)
    rest = re.sub(r"\bover (?:the )?(?:next )?\d* ?(?:days?|weeks?)\b|\b\d+ ?(?:days?|weeks?)\b", " ", rest)
    rest = re.sub(r"\b(?:my |the |an? )?(?:exam|test|shelf exam|boards?|midterm|final)\b", " ", rest)
    # the day they got them wrong goes back right after the Again verb, where it was said ("the cards i failed on friday,
    # push them to monday": a comma later in the sentence must not cut it off)
    av = re.search(_AGAIN_DID, rest) if said_when.strip() else None
    rest = rest[:av.end()] + " " + said_when + " " + rest[av.end():] if av else rest + " " + said_when
    rest = re.sub(r"\bso (?:that )?(?:they|it|those|these) (?:come|show|pop) up\b|\bso (?:that )?(?:they're|they are|it's|it is) due\b", " ", rest)
    ex = _EXCEPT.search(rest)
    if ex and not _strip_topic(rest[:ex.start()]) and not _filters(rest[:ex.start()])[0]:
        rest = "everything" + rest[ex.start():]   # "my reviews but not the cardio ones": every review, less those
    t = target(rest, world, carry, default_this=bool(world.get("card")) and src_day is None, allow_all=bool(ex), strict=True,
               named=src_day is not None)
    if src_day is not None:   # the day's reviews, of these cards if they named some
        sq = "is:due" if src_day == 0 else f"prop:due={src_day}"
        when_said = "today's" if src_day == 0 else "tomorrow's" if src_day == 1 else _WEEKDAYS[(today + datetime.timedelta(days=src_day)).weekday()].capitalize() + "'s"
        if t.get("query") or not t.get("ask"):
            q = _and(sq, _paren(t["query"])) if t.get("query") else sq
            shown = (t["shown"] + " · " if t.get("query") else "") + f"reviews due {day_label(today, src_day)}"
            return _do([_step("set_due", {"query": q, "days": days}, shown)],
                       f"Move {when_said} reviews" + (f" ({_lower(t['label'])})" if t.get("query") else "")
                       + f" to {w['label'] if w.get('range') or not w['label'].startswith('in ') else day_label(today, w['days'])}", "set_due")
    if not t.get("query"):
        # "push all my reviews to next week": the whole collection is a Postpone, which keeps your reviews in order
        if re.search(r"\b(?:all|everything|every|my)\b.*\b(?:reviews|cards)\b|\beverything\b", rest) and not _strip_topic(rest):
            n = max(1, min(60, w.get("days") or 1))
            return _do([_step("take_a_break", {"mode": "going_away", "days": n})], f"Postpone reviews {_pl(n, 'day')}", "going_away")
        if t.get("ask") == "tag_choice":
            return _tag_choice(t, "reschedule the cards tagged {} " + w["label"])
        if t.get("ask") == "unknown_topic":
            return _unknown(t)
        return _which(t.get("ask", ""), world, "reschedule")
    shown = t["shown"]
    q = t["query"]
    named = re.match(r"(?:cid|nid|uworld|amboss|qid):|lumen:selected\b", q)   # cards picked one by one: exactly those
    which = re.search(r"(?<![-\w])(?:prop:due|is:due|rated:|is:new|is:learn|is:review|prop:ivl)", q)   # they said which ones
    if not named and not which:
        first = int(days.split("-")[0])
        if re.search(r"\b(?:make|set|show|see|bring)\b", verb.group(0)) and not re.search(r"\b(?:back|later)\b", cn) or first == 0:
            # "show me my renal cards tomorrow", "make them due today": all of them, to be seen then. Cards never studied
            # stay out: they would become review cards and skip their learning steps (the preview says how many).
            q = _and("-is:new", q)
        else:
            # moving or pushing a topic to a day: its reviews due sooner than that. One due in two months stays where it
            # is (setting every card's day would pull it forward), and new cards stay new.
            q = _and("is:review", f"prop:due<{first}", q)
            shown += f" · reviews due before {day_label(today, first)}"
    return _do([_step("set_due", {"query": q, "days": days}, shown)], f"Make {_lower(t['label'])} due {w['label']}", "set_due")


_PRON_Q = "(?:" + "|".join(sorted([   # (longest first, so "this card" wins over "this")
    "it", "this", "that", "this card", "this one", "this note", "that card", "these", "those", "them", "these cards", "those cards",
    "these ones", "the selected cards", "the selected ones", "selected", "the selection", "my selection", "everything", "all of them",
    "all of these"], key=len, reverse=True)) + ")"


def _tag_list(t: str) -> list[str]:
    """'high yield, review later and #cardio' -> ['high_yield', 'review_later', '#cardio'] (a tag can't have spaces)."""
    t = t.strip().strip("\"'").strip()
    t = re.sub(r"(?i)\s+(?:please|pls|thanks|for me)$", "", t)
    parts = [x.strip(" \"'") for x in re.split(r"\s*,\s*|\s+and\s+|\s*;\s*", t) if x.strip(" \"'")]
    return [re.sub(r"\s+", "_", x) for x in parts]


@rule
def _r_tags(c, fixed, world, carry):
    rn = re.search(r"(?i)\brename (?:the )?tag (?P<old>\S+) (?:to|as|->|into) (?P<new>\S+)", fixed)
    if rn:
        old = rn.group("old").strip("\"'")
        tp = find_tag_path(old, world)
        old = tp.get("tag") or old
        return _do([_step("rename_tag", {"old": old, "new": rn.group("new").strip("\"'")})], f"Rename tag {short_tag(old)}", "rename_tag")
    f = fixed
    remove = (re.search(r"(?i)\b(?:remove|delete|take off|strip|clear|drop) (?:the )?tags? (?:called |named )?(?P<t>[^\s,]+(?:\s*,\s*[^\s,]+)*) (?:from|off|on) (?P<q>.+)$", f)
              or re.search(r"(?i)\b(?:remove|delete|take|strip|clear|drop) (?:the )?(?P<t>[^\s,]+) tags? (?:from|off(?: of)?|on) (?P<q>.+)$", f)
              or re.search(r"(?i)^untag (?P<q>" + _PRON_Q + r")(?: (?:from|of) (?:the )?(?:tag )?(?P<t>\S+))?$", f)
              or re.search(r"(?i)^untag (?P<t>\S+) (?:from )?(?P<q>.+)$", f)
              or re.search(r"(?i)\b(?:remove|delete|strip|clear|drop) (?:the )?(?:tags? )?(?P<t>[^\s,]+)(?: tags?)? (?P<q>everywhere|from everything|from all(?: of)?(?: my)? (?:cards|notes))$", f))
    if not remove:
        m2 = re.search(r"(?i)\b(?:remove|take|strip|drop) (?:the )?(?P<t>[#\w:&^-]+) (?:off |from )(?P<q>.+)$", f)
        if m2 and m2.group("t").lower() in _index(world).exact:
            remove = m2
    add = None
    if not remove:
        add = (re.search(r"(?i)^(?:tag|label) (?P<q>.+?) (?:with|as) (?:the )?(?:tags? )?(?P<t>.+)$", f)
               or re.search(r"(?i)^(?:tag|label) (?P<q>" + _PRON_Q + r") (?:as )?(?P<t>.+)$", f)
               or re.search(r"(?i)\badd (?:the |a )?tags? (?:called |named )?(?P<t>.+?) (?:to|on) (?P<q>.+)$", f)
               or re.search(r"(?i)\b(?:add|put|stick|slap|throw) (?:the |a |an )?(?P<t>\S+) tag (?:to|on|onto) (?P<q>.+)$", f)
               or re.search(r"(?i)\b(?:put|stick|slap|throw) (?:the |a |an )?tags? (?:called |named )?(?P<t>.+?) (?:on|onto) (?P<q>.+)$", f)
               or re.search(r"(?i)\bgive (?P<q>.+?) (?:the |a )?tags? (?P<t>.+)$", f)
               or re.search(r"(?i)\bmark (?P<q>.+?) as (?P<t>(?!(?:red|orange|green|blue|pink|turquoise|purple|good|easy|hard|again|done|read)\b).+)$", f))
    if not (remove or add):
        if re.search(r"^(?:tag|label|untag)\b|\badd (?:a |the )?tags?\b", c) and not re.search(r"^(?:show|find|how many|count|list)\b", c):
            return _ask("Which tag? (“tag these with high_yield”)", [], "which_tag")
        return None
    m = remove or add
    t_raw = re.sub(r"\s+(?:so (?:that )?(?:i|we)|because|cause|cuz)\b.*$", "", m.group("t") or "")   # ("with redo so i see them on friday")
    if not t_raw:
        return _ask("Which tag should I take off?", [], "which_tag")
    tags = _tag_list(t_raw)
    if [x.lower() for x in tags] in (["high_yield"], ["hy"]) and re.search(r"(?i)high[ _-]?yield", t_raw):
        tags = ["high_yield"]
    qtext = m.group("q").lower()
    if remove:
        found = [find_tag_path(x, world).get("tag") or x for x in tags]
        tags_s = " ".join(found)
        if re.search(r"^(?:everywhere|from everything|from all|everything|all (?:my )?(?:cards|notes))", qtext):
            query = _or([q_tag(x) for x in found])
            return _do([_step("remove_tags", {"query": query, "tags": tags_s}, "every note tagged " + ", ".join(short_tag(x) for x in found))],
                       f"Remove the tag {', '.join(short_tag(x) for x in found)} everywhere", "untag")
        t, ask = _cards_or_ask(qtext, world, carry, "untag", "untag the cards tagged {}", default_this=bool(world.get("card")))
        if ask:
            return ask
        return _do([_step("remove_tags", {"query": t["query"], "tags": tags_s}, t["shown"])],
                   f"Remove tag {', '.join(short_tag(x) for x in found)} from {_lower(t['label'])}", "untag")
    t, ask = _cards_or_ask(qtext, world, carry, "tag", "tag the cards tagged {} with " + " ".join(tags),
                           default_this=bool(world.get("card")), allow_all=True)
    if ask:
        return ask
    return _do([_step("add_tags", {"query": t["query"], "tags": " ".join(tags)}, t["shown"])],
               f"Tag {_lower(t['label'])} {' '.join(tags)}", "tag")


# ---- decks
@rule
def _r_delete_deck(c, fixed, world, carry):
    m = re.search(r"\b(?:delete|remove|get rid of|trash|erase|nuke|ditch|axe|scrap|bin)\b (?:the |my |this )?(?:(?:deck|folder) (?:called |named )?)?(?P<d>.+?)(?: deck| folder)?$", c)
    if not m or not re.search(r"\b(?:deck|folder|filtered)\b", c):
        return None
    if re.search(r"\b(?:tags?|flags?)\b", c):
        return None
    name = m.group("d").strip()
    keep = None
    km = re.search(r"\s+(?:but |and )?(?:keep|move|put|save) (?:the |its |all )?cards? (?:in|to|into) (?P<k>.+)$", name)
    if km:
        keep, name = km.group("k").strip(), name[:km.start()].strip()
    if re.fullmatch(r"(?:this|current|the current)(?: deck)?|it", name) or (name == "deck" and re.search(r"\b(?:this|current) deck\b", c)):
        if world.get("state") not in ("overview", "review"):   # (no one deck is on the decks page: deleting is never a guess)
            return _ask("Delete which deck?", [chip(short_deck(d["name"]), f"delete the deck {d['name']}") for d in _top_decks(world)[:4]],
                        "which_deck")
        deck = world.get("deck")
    else:
        found = find_deck(name, world)
        if found.get("name") and found["name"].lower() != name.lower():
            # deleting: when other decks are also called that ("cardio": M2::Cardio and Cardio Shelf), ask which
            also = [d["name"] for d in world.get("decks") or [] if d["name"] != found["name"]
                    and not d["name"].lower().startswith(found["name"].lower() + "::")
                    and re.search(r"(?<![a-z])" + re.escape(name.lower()) + r"(?![a-z])", d["name"].lower())]
            if also:
                found = {"choices": [found["name"]] + also}
        if found.get("choices"):
            return _deck_ask(found, "delete the deck {}")
        deck = found.get("name")
    if not deck:
        return _say(f"I couldn't find a deck called “{name}”.", [chip("Show my decks", "list my decks")], "delete_deck")
    args = {"deck": deck}
    if keep:
        k = find_deck(keep, world, normal_only=True)
        args["move_cards_to"] = k.get("name") or keep
    return _do([_step("delete_deck", args)], f"Delete the deck {short_deck(deck)}", "delete_deck")


@rule
def _r_rename_deck(c, fixed, world, carry):
    m = re.search(r"(?i)\brename (?:the |my )?(?:deck |folder )?(?P<a>.+?)(?: deck| folder)? (?:to|as|->|into) (?P<b>.+)$", fixed)
    if not m or re.search(r"(?i)\brename (?:the )?tag\b", fixed):
        return None
    a, b = m.group("a").strip().strip("\"'"), m.group("b").strip().strip("\"'")
    if re.fullmatch(r"(?i)(?:this|current|the current)(?: deck)?|it", a):
        deck = world.get("deck")
    else:
        found = find_deck(a, world)
        if found.get("choices"):
            return _deck_ask(found, "rename the deck {} to " + b)
        deck = found.get("name")
    if not deck:
        tp = find_tag_path(a, world)
        if tp.get("tag"):
            return _do([_step("rename_tag", {"old": tp["tag"], "new": b.replace(" ", "_")})], f"Rename tag {short_tag(tp['tag'])}", "rename_tag")
        return _say(f"I couldn't find a deck called “{a}”.", [chip("Show my decks", "list my decks")], "rename_deck")
    return _do([_step("rename_deck", {"deck": deck, "new_name": b})], f"Rename {short_deck(deck)} to {b}", "rename_deck")


@rule
def _r_filtered(c, fixed, world, carry):
    explicit = re.search(r"\b(?:filtered|filter deck|custom study|custom deck|study deck|cram deck|cram session|temporary deck|temp deck)\b|"
                         r"\bdeck (?:to|for|so i can) (?:review|study|practice|drill|go over|cram)\b", c)
    study = re.search(r"^(?:(?:can|could|should|may) i |let me |i want to |i wanna |i need to |i'd like to |i would like to |time to |let's |lets |"
                      r"gonna |i'm going to |im going to |i'll )?(?:just |only )?(?:study|drill|quiz me on|review|practice|go over|run through|do|grind)\b(?: only| just)?", c)
    if not explicit and not study:
        return None
    # its name ("called Read Later of my red flags"): the words up to "of my ...", or to the end
    name_m = re.search(r"(?i)\b(?:called|named|titled|call it|name it)\s+(?P<n>.+?)\s*(?=\s(?:of|with|from|for) (?:my|the|all|every)\b|$)", fixed)
    unnamed = re.sub(r"\b(?:called|named|titled|call it|name it)\b.*?(?=\s(?:of|with|from|for) (?:my|the|all|every)\b|$)", " ", c)
    redo = re.search(r"\b(?:rebuild|refresh|refill|empty|update|redo)\b", unnamed)
    # ("rebuild my new filtered deck", "refresh it with the new ones" rebuild; "a new filtered deck to redo my leeches" is a new one)
    if redo and not re.search(r"\b(?:make|create|build)\b", unnamed) and not re.search(r"\bnew\b", unnamed[:redo.start()]):
        m = re.search(r"\b(?:rebuild|refresh|refill|empty|update|redo)\b (?:the |my )?(?:filtered deck )?(?P<d>.*?)(?: filtered)?(?: deck)?$", c)
        name = (m.group("d") if m else "").strip()
        name = re.sub(r"\b(?:the|my|filtered|deck|custom)\b", " ", name).strip() if name in ("filtered", "the filtered", "filtered deck") else name
        mine = [d["name"] for d in world.get("decks") or [] if d.get("filtered")]
        found = find_deck(name, world, filtered_only=True) if name and name not in ("it", "this", "that") else {}
        if not found and (world.get("deck") in mine):
            found = {"name": world["deck"]}
        if not found and len(mine) == 1:
            found = {"name": mine[0]}
        if found.get("choices"):
            return _deck_ask(found, ("empty " if "empty" in c else "rebuild ") + "{}")
        if not found.get("name"):
            return _ask("Which filtered deck?", [chip(short_deck(d["name"]), f"rebuild {d['name']}") for d in world.get("decks") or [] if d.get("filtered")][:4],
                        "which_deck")
        empty = bool(re.search(r"\bempty\b", c))
        return _do([_step("rebuild_filtered_deck", {"deck": found["name"], "empty": empty})],
                   f"{'Empty' if empty else 'Rebuild'} {short_deck(found['name'])}", "rebuild_filtered")
    rest = c[:name_m.start()] + " " + c[name_m.end():] if name_m and len(fixed) == len(c) else c
    # (when they'll study it is not which cards: "of what i missed today to study on saturday", "...so i can redo them on sunday")
    if explicit:   # (nor is what it's for: "...for my exam on friday")
        rest = re.sub(r"\s+(?:to|so (?:that )?i(?: can)?) (?:study|review|redo|do|go over|look at|practice|cram)(?: (?:them|it|those|these))?"
                      r"(?: (?:on|over|this|next|in|before|after|tomorrow|tonight|later)\b(?!').*)?$|"
                      r"\s+for (?:my|the|an?) (?:exam|test|quiz|midterm|final)(?: (?:on|this|next|tomorrow|in)\b(?!').*)?$", " ", rest)
    # (a span stays whole: "...haven't seen in a while", "...for a week")
    rest = re.sub(r"\b(?:make|create|build|set up|give me|i want|i need|start|new(?= (?:filtered|filter|custom|deck|cram|study|session))|"
                  r"an?(?! (?:while|week|month|day|year|long|couple|few)\b)|filtered|filter|"
                  r"custom study|custom|study deck|cram deck|cram|temporary|temp|deck|session|"
                  r"of|with|from|for(?! (?:an? |the )?(?:while|weeks?|months?|days?|years?|ages|long|\d+|couple|few|last|past)\b)|"
                  r"containing|out of|study|drill|quiz me on|review|practice|go over|run through|grind|only|just|let me|i wanna|i want to|"
                  r"i need to|time to|let's|lets|do)\b", " ", rest)
    ids = re.search(r"\b(?:uworld|uw|amboss|qid|question ids?)\b[^0-9]{0,12}(?:\d{2,6}[\s,]*(?:and\s+)?)+", _numberize(c))
    lim = re.search(r"\b(\d{1,4})\b(?= (?:[a-z&]+ ){0,3}(?:cards?|questions|ones)\b| of\b)|\blimit (?:of |to )?(\d{1,4})\b|\b(?:max|up to) (\d{1,4})\b",
                    _numberize(c)[:ids.start()] + "ids " + _numberize(c)[ids.end():] if ids else _numberize(c))   # (a UWorld ID is not a limit)
    limit = int(next(g for g in lim.groups() if g)) if lim else None
    if limit:
        rest = re.sub(r"\b" + str(limit) + r"\b", " ", _numberize(rest))
    if name_m and len(fixed) != len(c):
        rest = re.sub(r"\b(?:called|named|titled|call it|name it)\b.*$", " ", rest)
    # a plain deck to study ("study pharm", "let's do cardio"): open it, no filtered deck needed
    if study and not explicit:
        if re.search(r"\b(?:for|before) (?:my |the |an? )?(?:exam|test|shelf|boards?)\b", c):
            return None
        bare = _strip_topic(rest)
        filt, _l = _filters(rest)
        if bare and not filt:
            found = find_deck(bare, world)
            if found.get("name") and not re.search(r"\bonly\b", c):
                return _do([_step("open_deck", {"deck": found["name"]})], f"Open {short_deck(found['name'])}", "open_deck")
        if not bare and not filt:
            if re.search(r"^(?:study|review|let's study|start studying)$", c):
                return _do([_step("run_action", {"id": "study"})], "Study the current deck", "study")
            return None
    t = target(rest, world, carry, allow_all=False, strict=True)
    if not t.get("query"):
        if t.get("ask") == "tag_choice":
            return _tag_choice(t, "make a filtered deck of the cards tagged {}")
        if t.get("ask") == "unknown_topic":
            return _unknown(t)
        if t.get("ask") in ("when", "stale"):   # (the days it can search, one tap away)
            ask = _which(t["ask"], world, "make a filtered deck of")
            ask["chips"] = [chip(lab, "make a filtered deck of the cards " + said) for lab, said in (
                (("Today", "i got wrong today"), ("The last 7 days", "i got wrong in the last 7 days")) if t["ask"] == "when" else
                (("3 weeks", "i haven't studied in 3 weeks"), ("A month", "i haven't studied in a month")))]
            return ask
        if t.get("ask"):
            return _which(t["ask"], world, "put in a filtered deck")
        if study:
            return None
        return _ask("A filtered deck of which cards?", [chip("My leeches", "make a filtered deck of my leeches"),
                                                        chip("What I got wrong today", "make a filtered deck of cards i got wrong today"),
                                                        chip("Red flags", "make a filtered deck of red flagged cards")], "which_cards")
    name = name_m.group("n").strip(" \"'") if name_m else _deck_name_for(t["label"])
    args = {"name": name, "query": t["query"]}
    if limit:
        args["limit"] = limit
    if "lapses" in t["query"] or "leech" in t["query"]:
        args["order"] = "lapses"
    elif "prop:due" in t["query"] or "is:due" in t["query"]:
        args["order"] = "due"
    return _do([_step("create_filtered_deck", args, t["shown"])], f"Make a filtered deck “{name}”", "filtered")


def _deck_name_for(label: str) -> str:
    n = re.sub(r"\s*\(.*\)$", "", label).strip()
    n = re.sub(r"^(?:the |this )", "", n)
    n = n.replace(" cards", "").replace("Cards ", "")
    n = re.sub(r"\byou pressed Again on today\b", "Missed today", n)
    n = re.sub(r"\byou pressed Again on this week\b", "Missed this week", n)
    n = re.sub(r"\byou pressed Again (?:on )?", "Missed ", n)   # ("Missed Monday 23 Nov", "Missed in the last 7 days")
    n = re.sub(r"\byou haven't studied in\b", "Not studied in", n)
    n = re.sub(r"\byou keep failing\b", "Keep failing", n)
    n = n.strip()
    n = n[:1].upper() + n[1:]
    return (n or "Pip's deck")[:60]


@rule
def _r_move(c, fixed, world, carry):
    m = re.search(r"\b(?:move|put|file|send|transfer|shift|drag|stick|throw|chuck|dump|stash|toss)\b", c)
    if not m or re.match(r"where\b|where'", c):   # ("where did i put my renal cards": a look-up, _r_browse)
        return None
    dest_m = None
    for dm in re.finditer(r"(?i)\b(?:to|into|in|under|inside)\s+(?:the |my |a |an |its own )?(?:new |separate )?(?:(?:deck|folder|subdeck) (?:called |named )?)?(?P<d>[^,]+?)(?:\s+(?:deck|folder|subdeck))?\s*$", fixed[fixed.lower().find(m.group(0)):]):
        dest_m = dm
    if not dest_m:
        return _ask("Move them to which deck?", [chip(short_deck(d["name"]), f"{c} to {d['name']}") for d in _top_decks(world)[:4]], "which_deck")
    dest = dest_m.group("d").strip(" \"'")
    if re.fullmatch(r"(?i)" + _MOVE_DATE, dest):
        return None
    src_part = re.sub(r"(?i)\b(?:to|into|in|under|inside)\s+(?:the |my |a |an |its own )?(?:new |separate )?(?:(?:deck|folder|subdeck) (?:called |named )?)?" + re.escape(dest_m.group("d").lower()) + r".*$", " ", c)
    src_part = re.sub(r"\b(?:move|put|file|send|transfer|shift|drag|stick|throw|chuck|dump|stash|toss)\b", " ", src_part)
    new = bool(re.search(r"\b(?:new|separate|its own) (?:deck|folder|subdeck)\b|\b(?:deck|folder) (?:called|named)\b", c))
    if new and re.fullmatch(r"(?i)(?:deck|folder|subdeck|one)", dest):   # ("move my leeches to a new deck": no name said)
        return _ask("What should I call the new deck? (“move my leeches to a new deck called Leech review”)", [], "which_deck")
    found = {} if new else find_deck(dest, world, normal_only=True)
    if found.get("choices"):
        return _deck_ask(found, re.sub(re.escape(dest_m.group("d").lower()), "{}", c, count=1))
    if found.get("how") == "fuzzy":
        return _ask(f"There's no deck called \u201c{dest}\u201d. Did you mean {short_deck(found['name'])}?",
                    [chip(short_deck(found["name"]), re.sub(re.escape(dest_m.group("d").lower()), found["name"], c, count=1)),
                     chip(f"New deck \u201c{_nice(dest)}\u201d", c.replace(dest_m.group("d").lower(), "a new deck called " + _nice(dest)))],
                    "which_deck")
    if found.get("name"):
        deck, is_new = found["name"], False
    else:
        if re.search(r"(?i)\bthis deck\b|\bhere\b", dest) and world.get("deck"):
            deck, is_new = world["deck"], False
        else:
            deck, is_new = dest, True
            near = sorted({find_deck(x, world, normal_only=True).get("name") for x in dest.split() if len(x) > 2} - {None})
            if not new and (not re.search(r"[A-Z:]", dest) or len(near) == 1) and len(dest.split()) <= 3:
                # an unknown lower-case name, or one with an existing deck's name in it ("the IM shelf deck"): probably
                # that deck, or a typo of one, so ask rather than make one
                tops = [{"name": x} for x in near] + [d for d in _top_decks(world) if d["name"] not in near]
                return _ask(f"There's no deck called “{dest}”. Make a new one, or did you mean another deck?",
                            [chip(f"New deck “{_nice(dest)}”", f"{c.replace(dest_m.group('d').lower(), 'a new deck called ' + _nice(dest))}")]
                            + [chip(short_deck(d["name"]), re.sub(re.escape(dest_m.group("d").lower()), d["name"], c, count=1)) for d in tops[:3]],
                            "which_deck")
    t, ask = _cards_or_ask(src_part, world, carry, "move", "move the cards tagged {} to " + deck, default_this=bool(world.get("card")))
    if ask:
        return ask
    return _do([_step("move_cards", {"query": t["query"], "deck": deck}, t["shown"])],
               f"Move {_lower(t['label'])} to {'new deck ' if is_new else ''}{short_deck(deck)}", "move")


@rule
def _r_create_deck(c, fixed, world, carry):
    m = re.search(r"(?i)\b(?:make|create|add|build|start|set up|new)\b (?:me )?(?:a |an )?(?:new )?(?:empty )?(?:deck|folder|subdeck)\b(?: (?:called|named|for|titled))?\s*(?P<n>.*)$", fixed)
    if not m:
        m2 = re.search(r"(?i)\b(?:make|build|set up|create) (?:me )?(?:a |an )?(?:new )?deck (?:of|with|from|out of) (?P<n>.+)$", fixed)
        if not m2:
            return None
    else:
        m2 = None
    if m2 or re.search(r"(?i)\bdeck (?:of|with|from|out of)\b", fixed):
        what = (m2 or m).group("n")
        what = re.sub(r"(?i)^(?:of|with|from|out of)\s+", "", what.strip())
        t = target(what.lower(), world, carry, strict=True)
        if t.get("query"):
            name = _deck_name_for(t["label"])
            if re.search(r"(?<![-\w])(?:rated:|prop:|is:|flag:|added:|tag:leech)", t["query"]):
                # cards picked by how they went or when they're due ("the ones I got wrong today"): a filtered deck to
                # study them, which leaves each one in its own deck
                return _do([_step("create_filtered_deck", {"name": name, "query": t["query"]}, t["shown"])],
                           f"Make a filtered deck “{name}”", "filtered")
            here = world.get("folder") if world.get("state") == "deckBrowser" else ""
            deck = f"{here}::{name}" if here else name
            return _do([_step("move_cards", {"query": t["query"], "deck": deck}, t["shown"])],
                       f"Make a deck “{short_deck(deck)}” of {_lower(t['label'])}", "deck_of")
        if t.get("ask") == "tag_choice":
            return _tag_choice(t, "make a deck of the cards tagged {}")
    name = (m.group("n") if m else "").strip(" \"'.:-")
    name = re.sub(r"(?i)^(?:called|named|titled)\s+", "", name).strip(" \"'")
    if not name:
        return _ask("What should the new deck be called?", [], "create_deck")
    inside = re.search(r"(?i)\s+(?:in|inside|under)\s+(?:the |my )?(?P<p>.+?)(?: deck| folder)?$", name)
    if inside:
        parent = find_deck(inside.group("p"), world, normal_only=True)
        if parent.get("name"):
            name = parent["name"] + "::" + name[:inside.start()].strip()
    elif re.search(r"\bin here\b|\bhere\b", name.lower()) or (world.get("state") == "deckBrowser" and world.get("folder")):
        base = re.sub(r"(?i)^(?:called|named|titled)\s+", "", re.sub(r"(?i)\s*\b(?:in )?here\b", "", name).strip()).strip(" \"'")
        if world.get("folder"):
            name = world["folder"] + "::" + base
        elif world.get("state") in ("overview", "review") and world.get("deck"):
            name = world["deck"] + "::" + base
        else:
            name = base
    return _do([_step("create_deck", {"name": name})], f"Create the deck {short_deck(name)}", "create_deck")


# Words before "settings" or "options" that mean Anki, Lumen or a part of them, never a deck ("anki settings" is not
# the options of a deck called "AnKing ...")
_APP_SETTINGS = re.compile(r"(?:anki|lumen|pip|app|the app|add-?on|general|global|main|basic|account|profile|study|studying|review|"
                           r"reviews|reviewer|focus|theme|sync|assistant|buddy|ai|explain|remote|phone|party|games?|timer|updates?|"
                           r"notifications?|privacy|keyboard|shortcuts?|all|your|my|default|defaults|advanced|display|font|language)")


# What comes before the deck in "<deck> settings": "where do i change", "show me the", "open my"
_OPTS_LEAD = (r"^(?:(?:can|could) (?:you|i) |please |pls )*(?:open|show(?: me)?|pull up|bring up|go to|take me to|get me to|let me see|lemme see|"
              r"see|what are|where (?:are|is|do i find|can i find|do i change|do i edit)|where's|how do i (?:change|edit|get to|find|open|see)|"
              r"i want to (?:change|edit|see)|change|edit)?\s*(?:me |the |my |me the )*")


def _options_deck(c: str, world: dict) -> dict | None:
    """A deck's options ("pharm settings", "deck settings for renal", "this deck's options", "where are the deck settings"):
    the plan that opens them (or asks which deck), or None when the settings are Anki's or Lumen's ("anki settings",
    "settings": Profile)."""
    m = re.search(r"\b(?:options|settings|preferences|prefs) (?:for|of|on) (?:the |my )?(?P<d>.+?)$|"
                  r"\b(?P<d2>.+?)(?:'s| deck's) (?:options|settings|preferences|prefs)\b|"
                  r"^(?P<d3>.*?)\s*\b(?:options|settings|preferences|prefs)$", c)
    if not m:
        return None
    name = re.sub(_OPTS_LEAD, "", (m.group("d") or m.group("d2") or m.group("d3") or "").strip()).strip()
    name = re.sub(r"(?:^|\s+)(?:deck|decks|deck's)$", "", name).strip()
    if not name or name in ("this", "this one", "current", "the current", "it", "its", "here", "this folder"):
        # the deck on screen: said as "deck", "this deck" or just "options" (Anki's own name for them)
        if not (re.search(r"\bdecks?'?s?\b|\b(?:this|current)\b", c) or re.fullmatch(r"(?:open |show |show me )?(?:the |my )?options", c)):
            return None
        if world.get("state") not in ("overview", "review") or not world.get("deck"):   # (no one deck is on the decks page)
            return _ask("Which deck's options?", [chip(short_deck(d["name"]), f"open the options for {d['name']}") for d in _top_decks(world)[:4]],
                        "which_deck")
        deck = world["deck"]
    elif _APP_SETTINGS.fullmatch(name) or name == str(world.get("name") or "").lower():
        return None
    else:
        found = find_deck(name, world)
        if found.get("choices"):
            return _deck_ask(found, "open the options for {}")
        deck = found.get("name")
        if not deck:
            return None
    whose = short_deck(deck) + ("'" if short_deck(deck).endswith("s") else "'s")   # ("Lecture Cards' options")
    return _do([_step("open_deck_options", {"deck": deck})], f"Open {whose} options", "deck_options")


@rule
def _r_options(c, fixed, world, carry):
    return _options_deck(c, world)


# ---- looking: show / find / open
@rule
def _r_browse(c, fixed, world, carry):
    m = re.search(r"^(?:find|search(?: for)?|look up|look for|lookup|show(?: me)?|pull up|list|display|get|grab|where are|where'd|where did|"
                  r"where have|where're|bring up|see|let me see|"
                  r"(?:which|what) (?:of )?(?:my |the )?(?:cards|ones|notes))\b|\bin (?:the )?(?:browser|browse)\b", c)
    if not m:
        return None
    if re.search(r"\bnext (?:one|card|question)\b", c):   # (Anki shows the next card by itself)
        return None
    rest = re.sub(r"\bin (?:the )?(?:browser|browse(?: window)?)\b", " ", c[m.end():] if m.start() == 0 else c)
    rest = re.sub(r"\b(?:go|gone|went|go to)$", " ", rest.strip())   # ("where'd all my FA cardio cards go")
    t = target(rest, world, carry, allow_all=True)
    if not t.get("query"):
        if t.get("ask") == "tag_choice":
            return _tag_choice(t, "show the cards tagged {}")
        if t.get("ask") in ("when", "stale"):
            return _when_ask(t["ask"], world, "show", "show me {}")
        if t.get("ask") in ("this_card", "selected"):
            return _which(t["ask"], world, "show")
        return None
    return _do([_step("browse", {"query": t["query"]}, t["shown"])], f"Show {_lower(t['label'])} in Browse", "browse")


@rule
def _r_open_deck(c, fixed, world, carry):
    m = re.search(r"^(?:open|go to|go into|take me to|switch to|jump to|start|let's do|lets do|i want to do|time for|launch|enter)\b\s*(?:the |my )?(?P<d>.+?)(?: deck| folder)?$", c)
    if not m:
        return None
    name = re.sub(r"^(?:studying|reviewing|doing|working on|on|with)\s+(?:the |my )?", "", m.group("d").strip())   # ("start studying pharm")
    found = find_deck(name, world)
    if found.get("choices"):
        return _deck_ask(found, "open {}")
    if found.get("name"):
        return _do([_step("open_deck", {"deck": found["name"]})], f"Open {short_deck(found['name'])}", "open_deck")
    t = target(name, world, carry, strict=True)
    if t.get("query") and re.search(r"^(?:start|let's do|lets do|time for)\b", c):
        return _do([_step("create_filtered_deck", {"name": _deck_name_for(t["label"]), "query": t["query"]}, t["shown"])],
                   f"Make a filtered deck “{_deck_name_for(t['label'])}”", "filtered")
    return None


@rule
def _r_topic_only(c, fixed, world, carry):
    """Just a topic ("beta blockers", "my renal leeches"): show them."""
    if len(c.split()) > (7 if _filters(c)[0] else 5) or re.search(r"\b(?:what|why|how|who|when|is|are|can|should|does)\b", c):
        return None
    t = target(c, world, carry, text_ok=False)
    if t.get("query") and not t["query"].startswith(("cid:", "lumen:", "nid:")):
        return _do([_step("browse", {"query": t["query"]}, t["shown"])], f"Show {_lower(t['label'])} in Browse", "topic")
    if t.get("ask") in ("when", "stale"):
        return _which(t["ask"], world, "show")
    return None


# ====================================================================== replies for what it looked up
def _pl(n: int, word: str) -> str:
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def phrase(tool: str, args: dict, result: dict, step: dict | None = None, today: datetime.date | None = None) -> str:
    """A short, plain answer for a look-up done without AI."""
    today = today or datetime.date.today()
    step = step or {}
    if result.get("error"):
        return str(result["error"]).rstrip(".") + "."
    if tool == "find_cards":
        n = int(result.get("count") or 0)
        what = step.get("title") or step.get("shown") or "cards"
        what = what[:1].lower() + what[1:] if what and not what[:2].isupper() else what
        if not n:
            return f"No {what if what.endswith(('cards', 'leeches')) else what + ' cards'} right now." if not what.startswith(("cards", "you")) \
                else f"None: 0 {what}."
        decks = result.get("decks") or {}
        where = ""
        if decks:
            top = sorted(decks.items(), key=lambda x: -x[1])[:3]
            where = " (" + ", ".join(f"{short_deck(d).split(' › ')[-1]} {k:,}" for d, k in top) + ")"
        susp = int(result.get("suspended") or 0)
        extra = f", {susp:,} of them suspended" if susp else ""
        return f"{n:,}: {what}{where}{extra}."
    if tool == "forecast":
        per = list(result.get("due_per_day") or [])
        day = args.get("day")
        if day is not None and per:
            day = int(day)
            n = per[day] if day < len(per) else 0
            return f"{_pl(n, 'review')} due {day_label(today, day)}." + (" Overdue ones are counted in today." if day == 0 and n else "")
        if not per:
            return "Nothing is due in the next few days."
        tot = sum(per)
        days = ", ".join(f"{day_label(today, i) if i < 2 else _WEEKDAYS[(today + datetime.timedelta(days=i)).weekday()][:3].capitalize()} {k:,}"
                         for i, k in enumerate(per[:7]))
        return f"{_pl(tot, 'review')} due in the next {len(per)} days: {days}."
    if tool == "study_overview":
        t = result.get("today") or {}
        done = t.get("reviews", t.get("count", t.get("done", 0))) if isinstance(t, dict) else t
        goal = result.get("daily_goal")
        bits = [f"Today: {done:,} of {goal:,} reviews" if isinstance(done, int) and goal else "Today so far"]
        if result.get("streak_days") is not None:
            bits.append(f"streak {_pl(int(result['streak_days']), 'day')}")
        if result.get("retention_30d") is not None:
            r = result["retention_30d"]
            bits.append(f"30-day retention {round(r * 100) if r <= 1 else round(r)}%")
        if result.get("due_today") is not None:
            bits.append(f"{result['due_today']:,} due today")
        if result.get("due_tomorrow") is not None:
            bits.append(f"{result['due_tomorrow']:,} tomorrow")
        return ", ".join(bits) + "."
    if tool == "weak_spots":
        weak = result.get("weak") or []
        if not weak:
            return result.get("note") or "No weak spots: you haven't pressed Again lately."
        lines = [f"- {w.get('short') or short_tag(w.get('tag', ''))}: {w.get('again', 0)} Again of {w.get('reviews', 0)}" for w in weak[:5]]
        return f"Where you pressed Again most (last {result.get('days', 14)} days):\n" + "\n".join(lines)
    if tool == "topic_stats":
        if not result.get("cards"):
            return "No cards match that."
        bits = [f"{result['cards']:,} cards"]
        if result.get("suspended"):
            bits.append(f"{result['suspended']:,} suspended")
        if result.get("new"):
            bits.append(f"{result['new']:,} new")
        if result.get("due_now"):
            bits.append(f"{result['due_now']:,} due now")
        if result.get("retention_30d") is not None:
            bits.append(f"30-day retention {round(result['retention_30d'] * 100)}%")
        if result.get("again_7d"):
            bits.append(f"{result['again_7d']:,} Again this week")
        return f"{step.get('title') or 'Those cards'}: " + ", ".join(bits) + "."
    if tool == "list_decks":
        decks = result.get("decks") or []
        tops = [d for d in decks if "::" not in d.split(" (")[0]]
        return "Your decks:\n" + "\n".join(f"- {d}" for d in (tops or decks)[:12]) + (f"\n(and {len(decks) - 12} more)" if len(tops or decks) > 12 else "")
    if tool == "run_action":
        aid = result.get("id") or args.get("id")
        if aid == "pip":
            on = result.get("on", args.get("on"))
            if result.get("result") == "already":
                return "I'm already on every screen." if on else "I'm already only on the decks page."
            return "I'll show up on every screen." if on else "I'll stay on the decks page from now on."
        return _ACTION_SAID.get(aid, "Done.")
    if tool == "open_screen":
        return _ACTION_SAID.get(result.get("id"), "Opened.")
    if tool == "open_deck":
        return str(result.get("result") or "Opened.").rstrip(".") + "."
    if tool == "browse":
        return f"Opened Browse with {(step.get('shown') or 'that search')[:1].lower() + (step.get('shown') or 'that search')[1:]}."
    if tool == "set_theme":
        return f"Theme: {(step or {}).get('shown') or str(args.get('theme', '')).capitalize()}."
    if tool == "focus_timer":
        act = args.get("action")
        mins = args.get("minutes")
        return {"start": "Study timer started" + (f" ({mins} minutes)" if mins else "") + ".", "pause": "Study timer paused.",
                "reset": "Study timer reset."}.get(act, "Done.")
    if tool == "set_focus_mode":
        if result.get("already"):
            return "Focus is already " + ("on." if args.get("on") else "off.")
        return ("Focus is on: I'll stay quiet and no games pop up when you finish a deck. Say \u201cturn off focus\u201d to undo it."
                if args.get("on") else "Focus is off.")
    if tool == "set_daily_goal":
        return f"Your daily goal is now {result.get('goal')} reviews (it was {result.get('was')}). Say \u201cundo that\u201d to put it back."
    if tool == "open_deck_options":
        return f"Opened {result.get('deck', 'the deck')}'s options."
    if tool == "cram_for_exam":
        if result.get("editing"):
            return "You're already cramming, so I opened your cram to edit it."
        days = args.get("exam_in_days")
        when_txt = f" Pick {day_label(today, int(days))} as the exam day," if days else " Pick your exam day"
        return ("Opened Cram" + (f" with {result.get('deck')} ticked." if result.get("deck") else ".") + when_txt
                + " then check the preview and press Start. Nothing changes until you do.")
    if tool == "take_a_break":
        tab = "Catch up" if args.get("mode") == "catch_up" else "Postpone"
        return f"Opened Schedule on {tab}. Check the preview and press its button: nothing moves until you do."
    if tool == "ask_explain":
        return "It's in the Explain sidebar, ready to send: press Enter there."
    if tool == "explain_current_card":
        return "Explaining this card in the Explain sidebar."
    return str(result.get("result") or "Done.")


_ACTION_SAID = {"home": "Here are your decks.", "study": "Let's study.", "add": "Opened Add.", "browse": "Opened Browse.",
                "stats": "Opened Anki's statistics.", "insights": "Opened Insights.", "profile": "Opened Profile.",
                "customize": "Opened Customize.", "updates": "Opened Updates in Profile.",
                "connect": "Opened Connect AI apps in Profile.", "chat": "Opened Explain.", "sync": "Syncing with AnkiWeb.",
                "break": "Opened Schedule.", "cram": "Opened Cram.", "cram_start": "Cram time.", "cram_end": "Your cram is over.",
                "phone": "Opened the Phone remote: scan the code with your phone's camera.", "party": "Opened Party mode.",
                "games": "Here are the games.", "remote_settings": "Opened the Physical remote window.",
                "remote_setup": "Let's set up your remote's buttons: press each one when I ask.", "coach": "Here's a quick look around.",
                "undo": "Undid the last step in Anki (as Edit, Undo does).", "pomo": "Done."}


# ====================================================================== for the AI's instructions
def hints(text: str, world: dict, limit: int = 8) -> list[str]:
    """What a message's deck, tag, day and card words mean in this collection, for the AI's instructions (one line
    each): "pharm" = deck Pharmacology, "tmrw" = tomorrow, "the ones I keep failing" = (tag:leech OR prop:lapses>=4)."""
    ix = _index(world)
    today = _today(world)
    fixed = _polite(normalize(text, ix.words), str(world.get("name") or "Pip"))
    out: list[str] = []
    seen: set = set()
    for clause in _clauses(fixed):
        c = clause.lower()
        if _neg(c):
            out.append(f"“{clause.strip()}” = they asked you NOT to do that: no tool call for it")
            continue
        ex = _EXCEPT.search(c)
        if ex:   # (and the topic words after it are listed below too)
            left = target(c[ex.end():], world, None, text_ok=False)
            if left.get("query"):
                out.append(f"“{c[ex.start():].strip(' ,')}” = leave those out: add -{_paren(left['query'])} to the search")
        limits = re.search(r"\bnew cards?\b.*\b(?:day|limit|\d+)\b", c)
        keep = c[:ex.start()] if ex else c
        dated = _dated(keep, today)
        for pat, q, _lab in _FILTERS:
            m = re.search(pat, keep)
            if m and q not in seen and not (q == "is:new" and limits) and not (dated and q in ("rated:1:1", "rated:2:1 -rated:1:1", "rated:7:1")):
                seen.add(q)
                out.append(f"“{m.group(0).strip()}” = {q}")
        for q, _lab, (a, b) in dated:   # ("i missed on monday" = rated:3:1 -rated:2:1)
            if q not in seen:
                seen.add(q)
                out.append(f"“{keep[a:b]}” = " + (q if not q.startswith("?") else "a day Anki's search can't name: ask which days"))
        w = when(keep[:dated[0][2][0]] + " " + keep[dated[0][2][1]:] if dated else c, today)   # (not the day of what they missed)
        if w and ("w", w.get("days"), w.get("range")) not in seen:
            seen.add(("w", w.get("days"), w.get("range")))
            out.append(f"the day they mean = {w['label']} = days \"{w.get('range') or w['days']}\" from today")
        for t in _split_topics(_strip_topic(c)):
            if t in seen or len(t) < 2:
                continue
            seen.add(t)
            if "::" in t or t.startswith("#"):
                tp = find_tag_path(t, world)
                found = {"decks": [], "tags": [tp["tag"]] if tp.get("tag") else tp.get("choices", [])}
            else:
                exact = exact_deck(t, world)
                found = {"decks": [exact], "tags": []} if exact else find_topic(t, world)
            bits = []
            if found["decks"]:
                bits.append("deck " + ", ".join(f"\"{d}\"" for d in found["decks"][:3]))
            if found["tags"]:
                more = len(found["tags"]) - 4
                bits.append("tag " + ", ".join(f"\"{x}\"" for x in found["tags"][:4]) + (f" (+{more} more)" if more > 0 else ""))
            if bits:
                out.append(f"“{t}” = " + " or ".join(bits))
            elif len(t) > 3:
                out.append(f"“{t}”: no deck or tag by that name here (card text, or ask)")
    return out[:limit]
