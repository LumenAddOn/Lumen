"""Remote buttons: the pure part. Key names, Anki's own keys, presets and the rules for what a
remote button may be. No Anki and no Qt here, so every rule has a unit test (tests/test_remotes.py).

A key is stored as Qt's portable text for it ("PgDown", "Shift+V", "Media Next", "Num+1"), the same
string QKeySequence(...).toString(PortableText) gives, so remote_input.py can compare what Anki and
other add-ons register with what you taught Lumen.

Where a remote button is refused or needs a yes first:
- Anki's global keys (D, S, A, B, T, Y, /, F, F1 and the menu keys) work on every screen. A second
  shortcut with the same key makes Qt run neither, so Lumen never takes them.
- Esc and Tab steer the learning sheet itself, so they can't be learned.
- A key Anki uses while you review (E edits, I shows card info) is yours to take, after a plain warning.
- A letter, digit, Space or Enter is something you might type, so it also asks first.
- A key that already does the same thing in Anki (Space shows the answer) needs no setup.

Only ideas were taken from other remote add-ons (credited in THIRD_PARTY_NOTICES.md); no code.
"""

from __future__ import annotations

from .remote_actions import ACTIONS

KINDS = ("key", "pad", "mouse", "wheel")
MAX_BINDINGS = 24
DEFAULTS = {"enabled": False, "preset": "", "gamepad": False, "wheel": False, "finale_games": False, "bindings": [], "pad_v": 0}
# pad_v 2: controller codes are web/padread.js's (by position; 32 and up for a controller Lumen doesn't know).
# Before 1.1.2 (pad_v 0) they were the browser's raw button numbers: migrate_pads moves them, once.
PAD_V = 2

_MOD_ORDER = ("Meta", "Ctrl", "Alt", "Shift")   # Qt's order in portable text
_MOD_ALIASES = {"meta": "Meta", "cmd": "Meta", "win": "Meta", "super": "Meta", "ctrl": "Ctrl", "control": "Ctrl",
                "alt": "Alt", "option": "Alt", "shift": "Shift"}

# Qt's portable names for the keys a remote may send, and other spellings people (or Windows) use
_NAMED = {
    "pgdown": "PgDown", "page down": "PgDown", "pagedown": "PgDown", "next": "PgDown", "page_down": "PgDown",
    "pgup": "PgUp", "page up": "PgUp", "pageup": "PgUp", "prior": "PgUp", "page_up": "PgUp",
    "left": "Left", "right": "Right", "up": "Up", "down": "Down",
    "space": "Space", " ": "Space", "return": "Return", "enter": "Enter",
    "esc": "Esc", "escape": "Esc", "tab": "Tab", "backtab": "Backtab", "backspace": "Backspace",
    "del": "Del", "delete": "Del", "ins": "Ins", "insert": "Ins", "home": "Home", "end": "End",
    "media play": "Media Play", "media pause": "Media Pause", "media stop": "Media Stop",
    "toggle media play/pause": "Toggle Media Play/Pause", "media play/pause": "Toggle Media Play/Pause",
    "media next": "Media Next", "media previous": "Media Previous",
    "volume up": "Volume Up", "volume down": "Volume Down", "volume mute": "Volume Mute",
    "back": "Back", "forward": "Forward", "menu": "Menu",
}
for _n in range(1, 36):
    _NAMED[f"f{_n}"] = f"F{_n}"

# friendly names for the settings list
_LABELS = {
    "PgDown": "Page Down", "PgUp": "Page Up", "Left": "Left arrow", "Right": "Right arrow", "Up": "Up arrow",
    "Down": "Down arrow", "Return": "Enter", "Enter": "Keypad Enter", "Del": "Delete", "Ins": "Insert",
    "Esc": "Esc", "Media Play": "Play", "Media Pause": "Pause", "Toggle Media Play/Pause": "Play/Pause",
    "Media Next": "Next track", "Media Previous": "Previous track", "Media Stop": "Stop",
    "Back": "Back key", "Forward": "Forward key",
}

# keys you might type into a field, or use to move around in one (rule 3 in remote_actions)
_TEXT_NAMED = frozenset(("Space", "Return", "Enter", "Tab", "Backtab", "Backspace", "Del", "Ins", "Left", "Right",
                         "Up", "Down", "Home", "End", "PgUp", "PgDown"))
# keys a game plays with (Snake, Breakout, Glide, Clozle)
_GAME_NAMED = frozenset(("Space", "Return", "Enter", "Backspace", "Left", "Right", "Up", "Down"))
_MEDIA = frozenset(("Media Play", "Media Pause", "Media Stop", "Toggle Media Play/Pause", "Media Next", "Media Previous"))
_VOLUME = frozenset(("Volume Up", "Volume Down", "Volume Mute"))

# by where the button sits, not its letter: a Nintendo-style pad (most 8BitDo) has B at the bottom and A on the right
PAD_NAMES = [
    "Bottom button", "Right button", "Left button", "Top button",
    "Left bumper", "Right bumper", "Left trigger", "Right trigger", "Select", "Start",
    "Left stick press", "Right stick press", "D-pad up", "D-pad down", "D-pad left", "D-pad right", "Home button",
]
MOUSE_NAMES = {"back": "Mouse back", "forward": "Mouse forward", "middle": "Middle button"}
WHEEL_NAMES = {"down": "Wheel down", "up": "Wheel up"}


# ====================================================================== key names
def split(code: str) -> tuple:
    """'Ctrl+Shift+A' -> ({'Ctrl', 'Shift'}, 'A', keypad). Handles '+' as a key ('Ctrl++')."""
    code = code or ""
    mods, keypad = set(), False
    rest = code
    while True:
        head, sep, tail = rest.partition("+")
        if not sep or not tail:   # no more '+', or the key itself is '+'
            break
        low = head.strip().lower()
        if low in _MOD_ALIASES:
            mods.add(_MOD_ALIASES[low])
        elif low in ("num", "keypad"):
            keypad = True
        else:
            break
        rest = tail
    return mods, rest, keypad


def normalize(name) -> str:
    """Any spelling of a key as Qt's portable text, or "" when it isn't one: 'page down', 'Next' and
    'PgDown' are all 'PgDown'; 'e' is 'E'; 'shift+v' is 'Shift+V'; 'Num+1' (keypad) stays apart from '1'."""
    if not isinstance(name, str) or not name or len(name) > 40:
        return ""
    if name == " ":
        return "Space"
    mods, key, keypad = split(name)
    if key == " ":
        key = "Space"
    if len(key) == 1:
        if not key.isprintable() or key.isspace():
            return ""
        key = key.upper()
    else:
        key = _NAMED.get(key.strip().lower(), "")
        if not key:
            return ""
    out = [m for m in _MOD_ORDER if m in mods]
    if keypad:
        out.append("Num")
    return "+".join(out + [key])


def label(code: str) -> str:
    """What the settings list shows for a key: 'Page Down', 'Shift+V', 'Keypad 1'."""
    mods, key, keypad = split(code)
    name = _LABELS.get(key, key)
    if keypad:
        name = ("Keypad " + name) if len(key) == 1 else name
    return "+".join([m for m in _MOD_ORDER if m in mods] + [name])


def input_label(inp: dict) -> str:
    kind, code = inp.get("kind"), str(inp.get("code", ""))
    if kind == "key":
        return label(code)
    if kind == "pad":
        try:
            n = int(code)
        except ValueError:
            return f"Controller button {code}"
        if 0 <= n < len(PAD_NAMES):
            return PAD_NAMES[n]
        # 32 and up: a controller Lumen doesn't know the layout of, by its own numbers (web/padread.js)
        return f"Button {n - 31}" if n >= 32 else f"Controller button {n}"
    if kind == "mouse":
        return MOUSE_NAMES.get(code, code)
    if kind == "wheel":
        return WHEEL_NAMES.get(code, code)
    return code


def _plain(code: str):
    """The key with no Ctrl, Alt or Meta, or None."""
    mods, key, _kp = split(code)
    if mods & {"Ctrl", "Alt", "Meta"}:
        return None
    return key


def is_text_key(code: str) -> bool:
    """A key that types or edits in a field: letters, digits, punctuation, Space, Enter, Tab, Backspace,
    Delete, arrows, Home, End, Page Up and Page Down (with or without Shift). F13 to F24, media keys and
    anything with Ctrl, Alt or Meta are not."""
    key = _plain(code)
    if key is None:
        return False
    return len(key) == 1 or key in _TEXT_NAMED


def is_game_key(code: str) -> bool:
    """A key the study games play with: letters, digits, punctuation, Space, Enter, Backspace and arrows.
    Page Up and Page Down are not, so a clicker can still close a game."""
    key = _plain(code)
    if key is None:
        return False
    return len(key) == 1 or key in _GAME_NAMED


def is_media(code: str) -> bool:
    return split(code)[1] in _MEDIA


def is_volume(code: str) -> bool:
    return split(code)[1] in _VOLUME


# ====================================================================== Anki's own keys
# Anki's keys that work on every screen (mw.setupKeys and the main menu). A second shortcut with one of
# these keys makes Qt run neither, so Lumen never takes them.
GLOBAL_KEYS = {
    "D": "show your decks", "S": "start studying", "A": "add cards", "B": "open Browse",
    "T": "open Stats", "Shift+T": "open Stats", "Y": "sync", "/": "open Study Deck",
    "F": "create a filtered deck", "F1": "open the guide", "Ctrl+:": "open the debug console",
    "Ctrl+Q": "quit", "Ctrl+P": "open Preferences", "Ctrl+Z": "undo", "Ctrl+Shift+Z": "redo",
    "Ctrl+Shift+P": "switch profiles", "Ctrl+E": "export", "Ctrl+Shift+I": "import",
    "Ctrl+Shift+N": "manage note types", "Ctrl+Shift+A": "open Add-ons", "Ctrl+0": "reset the zoom",
    "F11": "go full screen",
}
# Lumen's own keys on every screen
LUMEN_KEYS = {"Ctrl+K": "open the command bar"}
# the learning sheet's own keys
RESERVED = {"Esc": "cancels", "Tab": "moves between buttons", "Backtab": "moves between buttons"}

EASE_NAMES = {1: "Again", 2: "Hard", 3: "Good", 4: "Easy"}


def default_answer_keys() -> dict:
    return {1: "1", 2: "2", 3: "3", 4: "4"}


def review_keys(point_version: int = 0, answer_keys: dict | None = None, mac: bool = False) -> dict:
    """Anki's keys while you review, for that Anki version: code -> what it does there.
    Shift+A (auto advance) came in 23.12; 5, 6 and 7 (audio) in 23.10."""
    keys = {
        "E": "edit the card", "Space": "show the answer", "Return": "show the answer", "Enter": "show the answer",
        "M": "open the More menu", "R": "replay the audio", "F5": "replay the audio",
        "*": "mark the note", "=": "bury the note", "-": "bury the card", "!": "suspend the note",
        "@": "suspend the card", "Ctrl+Alt+N": "reset the card", "Ctrl+Alt+E": "copy the note",
        ("Ctrl+Backspace" if mac else "Ctrl+Del"): "delete the note", "Ctrl+Shift+D": "set the due date",
        "V": "replay your recording", "Shift+V": "record your voice", "O": "open the deck options",
        "I": "show card info", "Ctrl+Alt+I": "show the previous card's info", "U": "undo",
    }
    for n in range(1, 8):
        keys[f"Ctrl+{n}"] = "flag the card"
    for ease, key in (answer_keys or default_answer_keys()).items():
        code = normalize(str(key))
        if code:
            keys[code] = f"answer {EASE_NAMES.get(int(ease), 'the card')}"
    if not point_version or point_version >= 231000:
        keys.update({"5": "pause the audio", "6": "go back 5 seconds in the audio",
                     "7": "go forward 5 seconds in the audio"})
    if not point_version or point_version >= 231200:
        keys["Shift+A"] = "turn auto advance on or off"
    return keys


def overview_keys() -> dict:
    """The study page's keys: Anki's, and Lumen's Space and Enter to start."""
    return {"O": "open the deck options", "R": "rebuild the filtered deck", "E": "empty the filtered deck",
            "C": "open Custom Study", "U": "unbury cards", "Space": "start studying", "Return": "start studying"}


# keys that already do an action in Anki: code -> actions (assigning one there needs no setup)
def same_in_anki(answer_keys: dict | None = None) -> dict:
    out = {"Space": {"next", "show_answer", "good"}, "Return": {"next", "show_answer", "good"},
           "Enter": {"next", "show_answer", "good"}, "U": {"undo"}, "R": {"replay_audio"},
           "F5": {"replay_audio"}, "5": {"pause_audio"}, "6": {"seek_back"}, "7": {"seek_forward"},
           "*": {"mark"}, "Ctrl+1": {"flag"}}
    names = {1: "again", 2: "hard", 3: "good", 4: "easy"}
    for ease, key in (answer_keys or default_answer_keys()).items():
        code = normalize(str(key))
        if code and int(ease) in names:
            out.setdefault(code, set()).add(names[int(ease)])
    return out


# ====================================================================== presets
_CLICKER = [("key", "PgDown", "next"), ("key", "PgUp", "again"), ("key", "Right", "next"),
            ("key", "Left", "undo"), ("key", ".", "back")]
_EIGHTBITDO = [("key", "G", "next"), ("key", "J", "again"), ("key", "H", "hard"), ("key", "I", "easy"),
               ("key", "K", "undo"), ("key", "M", "replay_audio"), ("key", "O", "pause_audio")]
_PAD = [("pad", "0", "next"), ("pad", "1", "again"), ("pad", "2", "hard"), ("pad", "3", "easy"),
        ("pad", "4", "undo"), ("pad", "5", "replay_audio"), ("pad", "9", "pause_audio"),
        ("pad", "12", "scroll_up"), ("pad", "13", "scroll_down"), ("pad", "8", "back")]
_MEDIA_SET = [("key", "Toggle Media Play/Pause", "pause_audio"), ("key", "Media Play", "pause_audio"),
              ("key", "Media Next", "next"), ("key", "Media Previous", "undo")]
_MAC_MEDIA = "macOS usually keeps media and volume keys for itself, so they may not reach Anki."

PRESETS = {
    "clicker": {"label": "Clicker or page turner", "bindings": _CLICKER,
                "tip": "Arrow keys also scroll long cards. Leave 'b' (blank screen) unused: Anki opens Browse with it."},
    "shutter": {"label": "Camera shutter button", "bindings": [("key", "Volume Up", "next")], "windows_only": True,
                "tip": "The Android button sends Enter, which Anki already uses. The iPhone button sends Volume Up, "
                       "which only works on Windows and also changes the volume."},
    "8bitdo": {"label": "8BitDo in keyboard mode", "bindings": _EIGHTBITDO, "confirm": True,
               "tip": "While reviewing, these keys stop doing their Anki jobs: I (card info), O (options), M (more). "
                      "Controller mode with Game controllers on avoids this."},
    "gamepad": {"label": "Game controller", "bindings": _PAD, "gamepad": True,
                "tip": "Press any button once so Anki notices the controller."},
    "media": {"label": "Media keys", "bindings": _MEDIA_SET, "tip": _MAC_MEDIA},
    "other": {"label": "Something else", "bindings": [],
              "tip": "Press each button on your remote and choose what it does. Rings that move the mouse pointer "
                     "can't be used yet."},
}
PRESET_ORDER = ("clicker", "shutter", "8bitdo", "gamepad", "media", "other")


def binding(kind: str, code: str, action: str) -> dict:
    inp = {"kind": kind, "code": code}
    inp["label"] = input_label(inp)
    return {"input": inp, "action": action}


def preset_bindings(pid: str, platform: str = "linux") -> list:
    """The preset's buttons as config bindings (the shutter's Volume Up only on Windows)."""
    p = PRESETS.get(pid)
    if not p or (p.get("windows_only") and platform != "win"):
        return []
    return [binding(k, c, a) for k, c, a in p["bindings"]]


def affected_anki_keys(bindings: list, point_version: int = 0, answer_keys: dict | None = None) -> list:
    """The Anki review keys these bindings take over: [(code, what it did)]."""
    table = review_keys(point_version, answer_keys)
    out = []
    for b in bindings or []:
        inp = b.get("input") or {}
        if inp.get("kind") == "key" and inp.get("code") in table:
            out.append((inp["code"], table[inp["code"]]))
    return out


# ====================================================================== may this be a remote button?
def _b(text: str) -> str:
    return f"**{text}**"


def check(inp: dict, action: str, bindings: list, point_version: int = 0, answer_keys: dict | None = None,
          platform: str = "linux", live: dict | None = None) -> dict:
    """What happens if `inp` is assigned to `action`. Returns {"verdict", "msg", "notes", "other"}:
      refuse   never (a global key, or a key the sheet uses)
      same     nothing to do (Anki already does that with it, or it's already this action)
      move     it's another Lumen action's button: move it?
      confirm  Anki uses it while you review (or it's a key you type): use it anyway?
      ok       fine
    `live` (code -> what) adds keys found on this computer at run time: menu shortcuts and other add-ons'
    window-wide keys. **text** in msg is bold."""
    kind, code = inp.get("kind"), str(inp.get("code", ""))
    name, what = _b(input_label(inp)), _b(ACTIONS.get(action, action))
    notes = []
    if kind == "key":
        if code in RESERVED:
            return {"verdict": "refuse", "msg": f"{name} {RESERVED[code]} here, so it can't be a remote button. "
                    "Choose another button.", "notes": notes, "other": None}
        if code in GLOBAL_KEYS:
            return {"verdict": "refuse", "msg": f"Anki uses {name} to {GLOBAL_KEYS[code]} everywhere, so Lumen "
                    "can't use it. Choose another button.", "notes": notes, "other": None}
        if code in LUMEN_KEYS:
            return {"verdict": "refuse", "msg": f"Lumen uses {name} to {LUMEN_KEYS[code]} everywhere, so it "
                    "can't be a remote button. Choose another button.", "notes": notes, "other": None}
        if live and code in live:
            return {"verdict": "refuse", "msg": f"{name} already does something everywhere in Anki "
                    f"({live[code]}), so Lumen can't use it. Choose another button.", "notes": notes, "other": None}
        if is_media(code) or is_volume(code):
            if platform == "mac":
                notes.append(_MAC_MEDIA)
        if is_volume(code):
            notes.append("Your computer's volume will also change.")
    for b in bindings or []:
        bi = b.get("input") or {}
        if bi.get("kind") == kind and str(bi.get("code")) == code:
            if b.get("action") == action:
                return {"verdict": "same", "msg": f"{name} is already {what}.", "notes": notes, "other": action}
            other = b.get("action")
            return {"verdict": "move", "msg": f"{name} is already {_b(ACTIONS.get(other, other))}. "
                    f"Use it for {what} instead?", "notes": notes, "other": other}
    if kind != "key":
        return {"verdict": "ok", "msg": "", "notes": notes, "other": None}
    if action in same_in_anki(answer_keys).get(code, ()):
        return {"verdict": "same", "msg": f"Anki already uses {name} for this, so there's nothing to set up.",
                "notes": notes, "other": None}
    rk = review_keys(point_version, answer_keys, mac=platform == "mac")
    if code in rk:
        return {"verdict": "confirm", "msg": f"Anki uses {name} to {rk[code]} while you review. "
                f"Use it for {what} anyway?", "notes": notes, "other": None}
    ok = overview_keys()
    if code in ok and action in OVERVIEW_ACTIONS:
        return {"verdict": "confirm", "msg": f"Anki uses {name} to {ok[code]} on the study page. "
                f"Use it for {what} anyway?", "notes": notes, "other": None}
    if is_text_key(code) and len(split(code)[1]) == 1:
        return {"verdict": "confirm", "msg": f"{name} is a key you might type. While you review, Lumen will use it "
                f"for {what} instead. Use it anyway?", "notes": notes, "other": None}
    return {"verdict": "ok", "msg": "", "notes": notes, "other": None}


# actions that mean something on the study page; only these take a key there
OVERVIEW_ACTIONS = frozenset(("next", "show_answer", "start", "back"))
# and these too, but only while the finish celebration or a game is up (they skip it or close it), so the
# study page's own keys (arrows, Page Up) work as always the rest of the time
OVERVIEW_WHILE_OPEN = frozenset(("again", "hard", "good", "easy", "undo"))


# ====================================================================== config
def valid_input(inp) -> dict | None:
    if not isinstance(inp, dict):
        return None
    kind = inp.get("kind")
    if kind not in KINDS:
        return None
    raw = inp.get("code")
    if kind == "key":
        code = normalize(raw) if isinstance(raw, str) else ""
        if not code or code in RESERVED or code in GLOBAL_KEYS or code in LUMEN_KEYS:
            return None
    elif kind == "pad":
        try:
            n = int(raw)
        except (TypeError, ValueError):
            return None
        if isinstance(raw, bool) or not 0 <= n <= 63:
            return None
        code = str(n)
    elif kind == "mouse":
        code = raw if raw in MOUSE_NAMES else ""
    else:
        code = raw if raw in WHEEL_NAMES else ""
    if not code:
        return None
    out = {"kind": kind, "code": code}
    out["label"] = input_label(out)
    return out


def validate(raw) -> dict:
    """The "remote" config, cleaned: defaults filled in, bad kinds and unknown actions dropped, one action
    per input (the first wins), global keys never kept, at most 24 bindings."""
    src = raw if isinstance(raw, dict) else {}
    out = dict(DEFAULTS)
    for k in ("enabled", "gamepad", "wheel", "finale_games"):
        v = src.get(k, DEFAULTS[k])
        out[k] = bool(v) if isinstance(v, (bool, int)) else DEFAULTS[k]
    out["preset"] = src.get("preset") if src.get("preset") in PRESETS else ""
    pv = src.get("pad_v", 0)   # (a later Lumen's bigger number counts as done here)
    out["pad_v"] = pv if isinstance(pv, int) and not isinstance(pv, bool) and pv >= 0 else 0
    raw_b = src.get("bindings")
    seen, bl = set(), []
    for b in raw_b if isinstance(raw_b, list) else []:
        if not isinstance(b, dict) or b.get("action") not in ACTIONS:
            continue
        inp = valid_input(b.get("input"))
        if inp is None or (inp["kind"], inp["code"]) in seen:
            continue
        seen.add((inp["kind"], inp["code"]))
        bl.append({"input": inp, "action": b["action"]})
        if len(bl) >= MAX_BINDINGS:
            break
    out["bindings"] = bl
    return out


# web/padread.js's tables, raw button -> position (here so a page can't send made-up codes to migrate_pads)
_PR_NINTENDO = {0: 1, 1: 0, 3: 3, 4: 2, 6: 4, 7: 5, 8: 6, 9: 7, 10: 8, 11: 9, 12: 16, 13: 10, 14: 11}
_PR_BOTTOM_A = {0: 0, 1: 1, 3: 2, 4: 3, 6: 4, 7: 5, 8: 6, 9: 7, 10: 8, 11: 9, 12: 16, 13: 10, 14: 11}
_PR_XPAD = {0: 0, 1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 8, 7: 9, 8: 16, 9: 10, 10: 11}


def pad_codes(table) -> list:
    """padread's codes() for a table (None: a controller Lumen doesn't know, 32 + i)."""
    return [(table or {}).get(i, 32 + i) for i in range(32)]


PAD_CODES = {"8bitdo": (pad_codes(_PR_NINTENDO), pad_codes(_PR_BOTTOM_A)), "xinput": (pad_codes(_PR_XPAD),),
             "own": (pad_codes(None),)}
# what only turning on Game controller adds (Set up teaches the main five): these mean the preset is the switch's
_SWITCH_ONLY = {("5", "replay_audio"), ("9", "pause_audio"), ("8", "back")}


def migrate_pads(cfg: dict, layout, codes) -> dict:
    """Controller buttons saved before 1.1.2 were the browser's raw numbers; web/padread.js now numbers them by
    position. The first time a controller is seen, its page sends its layout and codes (raw button i -> the new
    number), and this moves the saved buttons once (pad_v 2):
    - a controller in the standard layout: nothing moves (raw was already by position);
    - an 8BitDo in D-input or an xpad pad: buttons you taught yourself stay on the same physical button; the usual
      ones (the Game controller preset, untouched) take their new meaning, which is the fix (bottom button Next);
    - a controller Lumen doesn't know: everything stays on the same physical button, as it worked before, and the
      D-pad's usual scroll stays for its hat or stick too.
    The usual ones count as untouched only if the switch put them there (its Replay, Pause and Back are still
    there); otherwise Set up taught them, and they move like any taught button. A usual one whose new number a
    taught button took moves to its old physical button instead of disappearing.
    Codes that aren't one of padread's tables for that layout change nothing and don't mark the config as moved."""
    out = validate(cfg)
    if out["pad_v"] >= PAD_V:
        return out
    if layout == "standard":
        out["pad_v"] = PAD_V
        return out
    if layout not in PAD_CODES or codes not in [list(c) for c in PAD_CODES[layout]]:
        return out
    pairs = {(b["input"]["code"], b["action"]) for b in out["bindings"] if b["input"]["kind"] == "pad"}
    preset = {(b["input"]["code"], b["action"]) for b in preset_bindings("gamepad")} if _SWITCH_ONLY <= pairs else set()
    moved, kept, extra = [], [], []
    for b in out["bindings"]:
        inp = b["input"]
        n = int(inp["code"]) if inp["kind"] == "pad" else -1
        if not 0 <= n < 32:
            kept.append(b)
            continue
        new = codes[n]
        if layout == "own" or not preset:
            if 12 <= n <= 15:
                extra.append(b)   # the D-pad's own place (a hat or stick reads as 12 to 15)
        elif (inp["code"], b["action"]) in preset:
            kept.append(b)
            continue
        if new >= 0:
            moved.append(binding("pad", str(new), b["action"]))
    taken = {b["input"]["code"] for b in moved}
    for i, b in enumerate(kept):   # a usual button pushed off its new number goes back to its old physical one
        inp = b["input"]
        if inp["kind"] == "pad" and inp["code"] in taken and codes[int(inp["code"])] >= 0:
            kept[i] = binding("pad", str(codes[int(inp["code"])]), b["action"])
    out["bindings"] = moved + kept + extra   # (taught buttons first: on a clash, yours wins)
    out["pad_v"] = PAD_V
    return validate(out)


def key_bindings(cfg: dict, state: str) -> list:
    """[(code, action)] for the keys to register on this screen (review: all; study page: the ones that
    mean something there, and the ones that skip the celebration or close a game, see key_live)."""
    out = []
    for b in cfg.get("bindings", []):
        inp = b["input"]
        if inp["kind"] != "key":
            continue
        if state == "overview":
            if b["action"] not in OVERVIEW_ACTIONS | OVERVIEW_WHILE_OPEN:
                continue
            # a key the study page itself uses (E empties a filtered deck) stays the study page's
            if b["action"] in OVERVIEW_WHILE_OPEN and inp["code"] in overview_keys():
                continue
        out.append((inp["code"], b["action"]))
    return out


def key_live(code: str, action: str, state: str, typing: bool = False, game: bool = False,
             finale: bool = False) -> bool:
    """Is this remote key switched on right now? Off while typing (text and editing keys), off while a
    game is open (the keys games play with), and on the study page Again, Hard, Good, Easy and Undo only
    while the celebration or a game is up."""
    if typing and is_text_key(code):
        return False
    if game and is_game_key(code):
        return False
    if state == "overview" and action in OVERVIEW_WHILE_OPEN and not (finale or game):
        return False
    return True


def lookup(cfg: dict, kind: str, code: str):
    """The action bound to this input, or None. The wheel's Down is Next when wheel answering is on and
    you haven't set it to something else."""
    for b in cfg.get("bindings", []):
        if b["input"]["kind"] == kind and b["input"]["code"] == str(code):
            return b["action"]
    if kind == "wheel" and code == "down" and cfg.get("wheel"):
        return "next"
    return None


def summary(cfg: dict, phone_on: bool = False) -> str:
    """The Remote section's one line: Off / Clicker · 3 buttons / Controller on / 3 buttons · controller /
    Phone remote on."""
    parts = []
    if cfg.get("enabled"):
        keys = [b for b in cfg.get("bindings", []) if b["input"]["kind"] != "pad"]
        n = len(keys)
        name = {"clicker": "Clicker", "shutter": "Shutter button", "8bitdo": "8BitDo", "media": "Media keys"}.get(
            cfg.get("preset", ""))
        if n:
            btn = f"{n} button{'s' if n != 1 else ''}"
            parts.append(f"{name} · {btn}" if name else btn)
        if cfg.get("gamepad"):
            parts.append("controller" if parts else "Controller on")
        if cfg.get("wheel") and not parts:
            parts.append("Mouse wheel on")
        if not parts:
            parts.append("On, no buttons yet")
    if phone_on:
        parts.append("Phone remote on" if not parts else "phone")
    return " · ".join(parts) if parts else "Off"


# ====================================================================== other add-ons
# (folder names on AnkiWeb are the add-on ids)
_OTHERS = [
    ("contanki", ("1898790263",), ("contanki",),
     "Contanki is installed and handles game controllers, so Lumen's controller support stays off to avoid "
     "answering twice."),
    ("hotmouse", (), ("review hotmouse", "hotmouse"),
     "Review Hotmouse is installed. If you also turn on wheel answering here, a scroll may answer twice."),
    ("remote_customize", ("693153301", "406900239"), ("anki remote - customize", "anki remote customize", "modi"),
     "'Anki Remote - Customize' is installed and also listens to number keys. If presses answer twice or the "
     "wrong button, turn one of them off."),
    ("cks", (), ("customize keyboard shortcuts",),
     "Customize Keyboard Shortcuts is installed. Lumen replaces only keys you assign here."),
    ("anjoy", (), ("anjoy",), "AnJoy is installed and also reads game controllers. Use one of them at a time."),
    ("ankimote", ("149004221", "1960305789"), ("ankimote",),
     "Ankimote is installed. Both phone remotes can run, but use one at a time."),
]


def detect(addons: list) -> list:
    """[(id, note)] for the other remote add-ons in `addons` ([(folder, name)], enabled ones only)."""
    found = []
    for oid, ids, names, note in _OTHERS:
        for folder, name in addons or []:
            f, n = str(folder or "").lower(), str(name or "").lower()
            if f in ids or any(x == f or x == n or (len(x) > 5 and x in n) for x in names):
                found.append((oid, note))
                break
    return found


# ====================================================================== the mouse wheel (pure)
class WheelGate:
    """When a wheel step may answer. A trackpad's or a free-spinning wheel's momentum keeps sending
    events for a second or more, so a fixed pause isn't enough:
    - momentum events (QWheelEvent phase ScrollMomentum) never act;
    - only at the card's edge in that direction (the page reports it), and only with a scroll gesture
      that began after the card reached that edge (scrolling down a long card and running into the
      bottom doesn't answer; a fresh step after a pause does);
    - after acting, nothing until the next card (or the answer) is shown and the wheel has been still
      for `quiet` seconds.
    A gesture is a run of wheel events less than `quiet` seconds apart."""

    def __init__(self, quiet: float = 0.3, clock=None) -> None:
        import time as _time

        self.quiet = quiet
        self.clock = clock or _time.monotonic
        self.last = None            # the last wheel event, any kind
        self.gesture = None         # when the current gesture began
        self.blocked = False        # acted: wait for a new card and a still wheel
        self.shown = True           # a card (or the answer) was shown since acting
        self.since = {"down": None, "up": None}   # since when the card has been at that edge

    def edge(self, top: bool, bottom: bool) -> None:
        """The page's report: is the card scrolled to its top, and to its bottom?"""
        now = self.clock()
        for side, at in (("up", top), ("down", bottom)):
            if not at:
                self.since[side] = None
            elif self.since[side] is None:
                self.since[side] = now

    def card_shown(self) -> None:
        """A new question or the answer is on screen: its edges are unknown until the page reports."""
        self.shown = True
        self.since = {"down": None, "up": None}

    def wheel(self, direction: str, momentum: bool = False) -> bool:
        now = self.clock()
        gap = float("inf") if self.last is None else now - self.last
        self.last = now
        if gap >= self.quiet:
            self.gesture = now
        if momentum:
            return False
        if self.blocked:
            if not (self.shown and gap >= self.quiet):
                return False
            self.blocked = False
        since = self.since.get(direction)
        if since is None or self.gesture is None or self.gesture < since:
            return False
        self.blocked, self.shown = True, False
        return True

    def reset(self) -> None:
        self.__init__(self.quiet, self.clock)
