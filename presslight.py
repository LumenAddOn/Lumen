"""Show what you pressed: a small bubble pops up out of the answer button you chose (Again, Hard, Good or Easy)
and fades away. Show answer gets none: the answer appearing is feedback enough.

However you answer (a key: 1 to 4, Space, Enter; a Lumen remote, game controller or the mouse wheel; the Phone
remote; or a mouse click on the button), a pill in that button's own colour with just its label ("Good",
"Hard"; never the interval) comes up out of the button, rises just above the bottom bar into the
card area, holds for a moment and fades out while drifting up a few px. The whole thing is 0.8 s at every motion
speed and never takes the mouse. Clicks get it too: the user asked for feedback they can see, and the bar's own
press state is gone the instant Anki swaps the buttons, so a click is no different from a key here.

Why it's drawn natively: the bubble has to rise ABOVE the bottom bar, and the bar's web view is only as tall as
the bar (anything in it would be clipped), while the card's web view is replaced, fitted and narrowed by
Explain all the time. So the bubble is a tiny Qt widget, a child of the main window (no native window of its
own, transparent for the mouse, never takes focus), painted with QPainter from one small picture made when it
starts. A few such widgets are made once and reused.

Where the buttons are: Anki replaces the bottom bar's buttons the instant a card is answered, so the bar's
page (web/presslight.js, on the review screen's bottom bar only) sends their rects, labels and colours to
Python whenever they change ("lumen:presslight:bar:{json}"), at most every 50 ms while they keep moving. A press
then only maps the cached rect (CSS px times the view's zoom) into the main window, which is where the bubble
starts. Buttons the bar isn't showing right now (the answer buttons while Show answer is up) keep their last known
place while the bar is the same width, so a press that comes before the bar has spoken still starts at the right
button. If the button isn't known or is hidden, it comes up from the bar's centre in the ease's colour.

One hook point covers every path, because every path ends in Anki's own reviewer:
gui_hooks.reviewer_will_answer_card, which Reviewer._answerCard runs first for keys, clicks (pycmd "easeN"),
Space/Enter on the answer side, remotes and the phone (remote_actions.perform).
An answer another add-on stops (proceed False) isn't answered, so nothing pops. Anki's own auto advance is not
a press, so it gets no bubble. Reduce motion
(the system setting, as the bar's page sees it): no scale and no rise, a quick fade in and out at the resting
spot. Clock: real time, but a stall of the main thread moves a bubble on by MAX_STEP at most, so it always
finishes its fade instead of vanishing mid-way. Off with "press_glow": false (the key keeps its old name so
existing settings carry over); then the bar gets no script and nothing runs at all. The switch is in two
places, the Physical remote window (More) and Customize > While you study, and both follow every change.
"""

from __future__ import annotations

import json
import math
import sys

CONFIG_KEY = "press_glow"
DEFAULT = True

# what each ease pops, and the colour it uses (the variables lumen.css paints the buttons with)
EASE_KEYS = {1: "again", 2: "hard", 3: "good", 4: "easy"}
EASE_VARS = {1: "--l-again", 2: "--l-hard", 3: "--l-good", 4: "--l-easy", "ans": "--l-accent"}
# without Lumen's look (or before the bar has said anything): Lumen's light and dark palettes
FALLBACK = {
    "light": {1: "#e5484d", 2: "#c27c0e", 3: "#2f9e44", 4: "#0a84ff", "ans": "#0a84ff"},
    "dark": {1: "#ff6369", 2: "#f0b429", 3: "#4cc26b", 4: "#5aa9ff", "ans": "#4c9dff"},
}
LABELS = {1: "Again", 2: "Hard", 3: "Good", 4: "Easy", "ans": "Show Answer"}   # if Anki's own can't be read

MSG = "lumen:presslight:bar:"

# ---- the look (logical px)
PILL_H = 32          # the pill's height
PAD_X = 16           # text inset at each end
FONT_PX = 15         # the label: semibold
MARGIN = 14          # room around the pill for its shadow
MIN_W = 64
MAX_W = 260
INK_DARK = (21, 23, 28)
INK_LIGHT = (255, 255, 255)
MIN_CONTRAST = 4.8   # the label on the fill: WCAG AA (4.5) with room to spare for how the screen renders it
MAX_DARKEN = 0.3     # white ink may darken the fill this much, at most, to reach MIN_CONTRAST

# ---- the motion (seconds). Lumen's motion speed only quickens the rise a little: how long the bubble stays up
# (HOLD + FADE, 0.8 s) is the same at every speed, so there is always time to read it
SCALE0 = 0.6         # it comes out of the button at 60% ...
RESPONSE = 0.3       # ... on a critically damped spring (no bounce) ...
EMERGE = 8           # ... from 8 px inside the button's top edge ...
REST_ABOVE = 12      # ... to rest with its bottom 12 px above the bar (its centre 28 px above the bar's top edge)
HOLD = 0.5           # then holds until here,
FADE = 0.3           # fades out over this,
DRIFT = 6            # drifting up a few px more
FIRST_OPACITY = 0.35  # visible from its very first frame, fully there within FADE_IN
FADE_IN = 0.08
REDUCE_IN, REDUCE_HOLD, REDUCE_OUT = 0.12, 0.58, 0.22   # Reduce motion: a fade in and out, in place
SPEED = {"relaxed": 1.0, "standard": 0.7, "snappy": 0.45}   # theme.MOTION
POOL = 5             # bubbles on screen at once, at most (a sixth reuses the oldest): presses 80 ms apart still let
                     # each one finish its fade
MAX_STEP = 0.1       # a frame never moves the bubble on by more than this: after a stall (Anki drawing the next card
                     # on a slow computer) it carries on from where it was instead of vanishing mid-way

# Anki's auto advance (23.12+) shows the answer or answers on a timer: not a press
_AUTO = frozenset(("_on_show_answer_timeout", "_on_show_question_timeout"))
_JS = "presslight.js"


def enabled(cfg: dict | None) -> bool:
    v = (cfg or {}).get(CONFIG_KEY, DEFAULT)
    return v if isinstance(v, bool) else DEFAULT


def _called_from(names, depth: int = 64) -> bool:
    try:
        f = sys._getframe(2)
    except Exception:  # noqa: BLE001
        return False
    while f is not None and depth > 0:
        if f.f_code.co_name in names:
            return True
        f = f.f_back
        depth -= 1
    return False


def from_auto_advance(depth: int = 64) -> bool:
    """True when Anki's auto advance timer is what's showing the answer or answering.
    Looks far enough up the stack to see past other add-ons' wrappers around _showAnswer / _answerCard."""
    return _called_from(_AUTO, depth)


def norm(which) -> str:
    """1..4 (or "1".."4") or "ans" -> "1".."4" / "ans"; anything else -> ""."""
    if which == "ans":
        return "ans"
    if isinstance(which, bool):
        return ""
    if isinstance(which, int) and which in EASE_KEYS:
        return str(which)
    if isinstance(which, str) and which in ("1", "2", "3", "4"):
        return which
    return ""


def _key(k: str):
    return int(k) if k in ("1", "2", "3", "4") else k


# ---------------------------------------------------------------- colour
def parse_colour(s) -> tuple | None:
    """'#rgb', '#rrggbb', 'rgb(1, 2, 3)', 'rgba(1, 2, 3, .5)', 'color(srgb .1 .2 .3)' -> (r, g, b); else None."""
    if isinstance(s, (tuple, list)) and len(s) >= 3:
        try:
            return tuple(max(0, min(255, int(round(float(x))))) for x in s[:3])
        except (TypeError, ValueError):
            return None
    if not isinstance(s, str):
        return None
    t = s.strip().lower()
    if t.startswith("#"):
        h = t[1:]
        if len(h) in (3, 4):
            h = "".join(c * 2 for c in h[:3])
        if len(h) in (6, 8):
            try:
                return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
            except ValueError:
                return None
        return None
    for head, k in (("rgba(", 255.0), ("rgb(", 255.0), ("color(srgb", 1.0)):
        if t.startswith(head):
            body = t[len(head):].rstrip(")").replace(",", " ").replace("/", " ").split()
            try:
                vals = [float(x.rstrip("%")) * (2.55 if x.endswith("%") else 1.0) for x in body[:3]]
            except ValueError:
                return None
            if len(vals) < 3:
                return None
            if k == 1.0:
                vals = [v * 255.0 for v in vals]
            return tuple(max(0, min(255, int(round(v)))) for v in vals)
    return None


def luminance(rgb) -> float:
    def lin(c: float) -> float:
        c /= 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast(a, b) -> float:
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def darken(rgb, k: float) -> tuple:
    return tuple(int(round(c * (1 - k))) for c in rgb)


def hue(rgb) -> float:
    r, g, b = (c / 255.0 for c in rgb)
    mx, mn = max(r, g, b), min(r, g, b)
    if mx == mn:
        return 0.0
    d = mx - mn
    if mx == r:
        h = ((g - b) / d) % 6
    elif mx == g:
        h = (b - r) / d + 2
    else:
        h = (r - g) / d + 4
    return h * 60.0


def bubble_colours(fill) -> dict:
    """The pill's fill and ink for a button colour, with the label at least MIN_CONTRAST on the fill.
    Light, bright colours (dark themes' palettes) and ambers and yellows take dark ink; the deeper colours of the
    light themes take white ink, on the colour darkened just enough to read (never more than MAX_DARKEN)."""
    rgb = parse_colour(fill) or parse_colour(FALLBACK["light"][3])
    h = hue(rgb)
    sat = (max(rgb) - min(rgb)) / 255.0
    amber = 30.0 <= h <= 70.0 and sat > 0.35
    dark_ok = contrast(INK_DARK, rgb) >= MIN_CONTRAST
    if contrast(INK_LIGHT, rgb) >= MIN_CONTRAST:
        out, ink = rgb, INK_LIGHT
    elif dark_ok and (luminance(rgb) >= 0.3 or amber):
        out, ink = rgb, INK_DARK
    else:
        k, out = 0.0, rgb
        while contrast(INK_LIGHT, out) < MIN_CONTRAST and k < MAX_DARKEN:
            k = round(k + 0.01, 2)
            out = darken(rgb, k)
        if contrast(INK_LIGHT, out) >= MIN_CONTRAST:
            ink = INK_LIGHT
        else:   # (only a strange colour gets here) whichever ink reads better on the colour itself
            out = rgb
            ink = INK_DARK if contrast(INK_DARK, rgb) >= contrast(INK_LIGHT, rgb) else INK_LIGHT
    return {"fill": out, "ink": ink, "dark_ink": ink == INK_DARK}


# ---------------------------------------------------------------- what the bar's page sent
def _num(v, lo=-1e5, hi=1e5) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return None
    return float(min(hi, max(lo, v)))


def _text(v, n=40) -> str:
    if not isinstance(v, str):
        return ""
    s = " ".join(v.split())
    return s[:n]


def parse_bar(raw) -> dict | None:
    """The bar's page -> {vw, vh, dark, reduce, pal: {k: rgb}, btn: {k: {x, y, w, h, label}}}. None if junk."""
    try:
        d = json.loads(raw) if isinstance(raw, str) else raw
    except (TypeError, ValueError):
        return None
    if not isinstance(d, dict):
        return None
    vw, vh = _num(d.get("vw"), 0, 1e5), _num(d.get("vh"), 0, 1e5)
    if not vw or not vh:
        return None
    out = {"vw": vw, "vh": vh, "dark": d.get("dark") is True, "reduce": d.get("reduce") is True, "pal": {}, "btn": {}}
    pal = d.get("pal") if isinstance(d.get("pal"), dict) else {}
    for k, v in pal.items():
        k2, c = norm(k), parse_colour(v)
        if k2 and c:
            out["pal"][k2] = c
    btn = d.get("btn") if isinstance(d.get("btn"), dict) else {}
    for k, b in btn.items():
        k2 = norm(k)
        if not k2 or not isinstance(b, dict):
            continue
        x, y, w, h = (_num(b.get(n)) for n in ("x", "y", "w", "h"))
        if None in (x, y, w, h):
            continue
        out["btn"][k2] = {"x": x, "y": y, "w": max(0.0, w), "h": max(0.0, h), "label": _text(b.get("label"))}
    return out


def merge_bar(prev: dict | None, new: dict) -> dict:
    """What the bar says now, plus the last known place of the buttons it isn't showing (the answer buttons while
    Show answer is up, and the other way round), while the bar is the same size: a press that comes before the
    bar has spoken (a remote showing the answer and answering at once) still starts at its own button. A button
    the bar says is hidden stays hidden; a different width (Explain, the window, the zoom) forgets the rest."""
    if not prev or prev.get("vw") != new.get("vw") or prev.get("vh") != new.get("vh"):
        return new
    btn = dict(prev.get("btn") or {})
    btn.update(new.get("btn") or {})
    return dict(new, btn=btn)


def place(which, state: dict | None, view: tuple, win_w: float, labels: dict | None = None, dark: bool = False,
          zoom: float | None = None) -> dict | None:
    """Where the bubble for `which` starts and rests, in main-window px, and what it says.
    view: the bottom bar's web view in the main window (x, y, w, h). state: parse_bar's, or None.
    zoom: the view's zoomFactor (CSS px -> window px). It holds while the bar changes width (Explain opening, the
    window resized) before the page has said so again; without it, the view's width over the page's.
    A button that's missing or hidden (0 by 0): from the bar's centre, in the ease's colour."""
    k = norm(which)
    if not k:
        return None
    vx, vy, vw, vh = view
    if vw <= 0 or vh <= 0:
        return None
    st = state or {}
    b = (st.get("btn") or {}).get(k)
    z = _num(zoom)
    scale = z if z is not None and 0.05 <= z <= 20 else (vw / st["vw"] if st.get("vw") else 1.0)
    found = bool(b and b["w"] >= 1 and b["h"] >= 1 and b["x"] + b["w"] > 0 and b["x"] < st.get("vw", vw))
    if found:
        cx = vx + (b["x"] + b["w"] / 2) * scale
        top = vy + b["y"] * scale
    else:
        cx = vx + vw / 2
        top = vy + min(6.0, vh / 3)
    label = (b or {}).get("label") or (labels or {}).get(_key(k)) or LABELS[_key(k)]
    fill = (st.get("pal") or {}).get(k) or parse_colour(FALLBACK["dark" if st.get("dark", dark) else "light"][_key(k)])
    col = bubble_colours(fill)
    start = top + EMERGE                 # the pill's bottom edge, as it comes out of the button
    rest = vy - REST_ABOVE               # ... and where it rests, above the bar
    return {"k": k, "cx": cx, "start": start, "rest": rest, "found": found, "label": label,
            "fill": col["fill"], "ink": col["ink"], "reduce": bool(st.get("reduce")), "win_w": win_w}


def clamp_cx(cx: float, pill_w: float, win_w: float, edge: float = 6.0) -> float:
    """Keep the whole pill inside the window."""
    half = pill_w / 2 + edge
    if win_w <= 2 * half:
        return win_w / 2
    return min(max(cx, half), win_w - half)


# ---------------------------------------------------------------- the motion
def spring(t: float, response: float = RESPONSE) -> float:
    """A critically damped spring from 0 to 1 (Apple's damping 1.0, `response` seconds): no overshoot."""
    if t <= 0:
        return 0.0
    w = 2 * math.pi / response
    return 1.0 - (1.0 + w * t) * math.exp(-w * t)


def stretch(speed) -> float:
    """Lumen's motion speed (relaxed 1, standard .7, snappy .45) quickens the rise and the fade-in a little (never
    by half). The time the bubble is up doesn't change: it has to stay long enough to read."""
    s = speed if isinstance(speed, (int, float)) and not isinstance(speed, bool) and speed > 0 else 1.0
    return 0.6 + 0.4 * min(1.5, s)


def fade_at(reduce: bool, speed=1.0) -> float:
    """When the bubble starts to fade out on its own (seconds from its first frame), at every speed."""
    return REDUCE_HOLD if reduce else HOLD


def _smooth(u: float) -> float:
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def _ease_out(u: float) -> float:
    u = min(1.0, max(0.0, u))
    return 1 - (1 - u) ** 3


def frame(t: float, t_out: float | None = None, reduce: bool = False, speed=1.0) -> dict:
    """The bubble at t seconds after its first frame: scale, progress p (0 at the button, 1 at rest), drift (px
    further up), opacity, and done. t_out: when it starts fading (fade_at, or sooner when a newer press takes
    over: the fade then begins from wherever it is, so nothing jumps)."""
    f = stretch(speed)
    if t_out is None:
        t_out = fade_at(reduce, speed)
    t = max(0.0, t)
    if reduce:
        o_in = min(1.0, t / (REDUCE_IN * f))
        u = (t - t_out) / REDUCE_OUT if t >= t_out else 0.0
        return {"scale": 1.0, "p": 1.0, "drift": 0.0, "opacity": o_in * (1 - _smooth(u)), "done": u >= 1.0}
    p = spring(t, RESPONSE * f)
    o_in = min(1.0, FIRST_OPACITY + (1 - FIRST_OPACITY) * t / (FADE_IN * f))
    u = (t - t_out) / FADE if t >= t_out else 0.0
    return {"scale": SCALE0 + (1 - SCALE0) * p, "p": p, "drift": DRIFT * _ease_out(u),
            "opacity": o_in * (1 - _smooth(u)), "done": u >= 1.0}


def advance(t: float, last: float | None, now: float) -> float:
    """The bubble's own clock: real time, but never more than MAX_STEP per frame (0 on its first frame)."""
    if last is None:
        return t
    return t + min(MAX_STEP, max(0.0, now - last))


def duration(reduce: bool = False, speed=1.0) -> float:
    return fade_at(reduce, speed) + (REDUCE_OUT if reduce else FADE)


def bottom_y(spec: dict, fr: dict) -> float:
    """The pill's bottom edge in the main window for one frame."""
    if spec.get("reduce"):
        return spec["rest"]
    return spec["start"] + (spec["rest"] - spec["start"]) * fr["p"] - fr["drift"]


def js_bar(on: bool, web: str = "/_addons/lumen/web") -> str:
    """The eval that starts (loading the script if it isn't there yet) or stops the bar's page."""
    if on:
        return ("if(window.lumenPressBar){lumenPressBar(true)}else{var s=document.createElement('script');"
                f"s.src={json.dumps(web + '/' + _JS)};document.head.appendChild(s)}}")
    return "window.lumenPressBar&&lumenPressBar(false);"


# ---------------------------------------------------------------- Anki glue (imports aqt lazily)
_state: dict = {"bar": None}


def _on() -> bool:
    try:
        from .util import conf_get

        v = conf_get(CONFIG_KEY, DEFAULT)
        return v if isinstance(v, bool) else DEFAULT
    except Exception:  # noqa: BLE001
        return DEFAULT


def _speed() -> float:
    try:
        from .util import conf_get

        return SPEED.get(conf_get("motion", "relaxed"), 1.0)
    except Exception:  # noqa: BLE001
        return 1.0


def _labels(reviewer, k: str) -> dict:
    """Anki's own name (translated) for button k, only when the bar hasn't described it: asking the reviewer for
    its answer buttons runs other add-ons' hooks, so it isn't done on every press."""
    out = {}
    if k == "ans":
        try:
            from aqt.utils import tr

            out["ans"] = tr.studying_show_answer()
        except Exception:  # noqa: BLE001
            pass
        return out
    try:
        for ease, label in reviewer._answerButtonList():
            out[int(ease)] = str(label)
    except Exception:  # noqa: BLE001
        pass
    return out


def _night() -> bool:
    try:
        from aqt.theme import theme_manager

        return bool(theme_manager.night_mode)
    except Exception:  # noqa: BLE001
        return False


def _pop(reviewer, which) -> None:
    """Start the bubble for `which`. Never raises, never waits: the answer is already on its way."""
    try:
        from aqt import mw

        if mw is None or mw.state != "review" or not _on() or from_auto_advance():
            return
        rv = reviewer if reviewer is not None else getattr(mw, "reviewer", None)
        web = getattr(getattr(rv, "bottom", None), "web", None) or getattr(mw, "bottomWeb", None)
        if web is None or not web.isVisible():
            return
        from aqt.qt import QPoint

        o = web.mapTo(mw, QPoint(0, 0))
        k = norm(which)
        known = ((_state["bar"] or {}).get("btn") or {}).get(k) or {}
        labels = None if known.get("label") else _labels(rv, k)
        try:
            zoom = float(web.zoomFactor())
        except Exception:  # noqa: BLE001
            zoom = None
        spec = place(which, _state["bar"], (o.x(), o.y(), web.width(), web.height()), mw.width(), labels, _night(), zoom)
        if spec:
            spec["speed"] = _speed()
            _start(spec)
    except Exception:  # noqa: BLE001  (a bubble is never worth an error)
        pass


def _start(spec: dict) -> None:
    _layer().start(spec)


def _will_answer(ease_tuple, reviewer, card):
    """reviewer_will_answer_card: pop the button for the ease that was pressed. Changes nothing.
    It runs last of the filters (_to_end), so proceed and the ease are what Anki will act on: an answer another
    add-on stops (proceed False) isn't answered, so nothing pops."""
    try:
        proceed, ease = ease_tuple
        if proceed:
            _pop(reviewer, int(ease))
    except Exception:  # noqa: BLE001
        pass
    return ease_tuple


def _on_will_set_content(web_content, context) -> None:
    """Only the review screen's bottom bar gets the script, and only while this is on."""
    if type(context).__name__ != "ReviewerBottomBar" or not _on():
        return
    try:
        from .util import WEB

        web_content.js.append(f"{WEB}/{_JS}")
    except Exception:  # noqa: BLE001
        pass


def js_switch(on: bool) -> str:
    """The eval that sets the switch in a settings page that's open (the Physical remote window's "rm-pg",
    Customize's "pressglow"), so both always show the same."""
    v = "true" if on else "false"
    return f'["rm-pg","pressglow"].forEach(function(i){{var x=document.getElementById(i);if(x)x.checked={v}}});'


def _settings_views() -> list:
    """The web views of the settings pages that are open right now."""
    out = []
    try:
        from aqt.qt import QApplication

        for w in QApplication.topLevelWidgets():
            if type(w).__name__ in _SETTINGS_PAGES and w.isVisible():
                web = getattr(w, "web", None)
                if web is not None:
                    out.append(web)
    except Exception:  # noqa: BLE001
        pass
    return out


def _apply(on: bool) -> None:
    """The setting changed: start or stop the review bar's page now, clear what it said, and show the change in
    the other settings page if it's open."""
    _state["bar"] = None
    try:
        from aqt import mw

        if not on:
            _layer(make=False) and _layer().clear()
        from .util import WEB

        web = getattr(getattr(getattr(mw, "reviewer", None), "bottom", None), "web", None)
        if web is not None and mw.state == "review":
            web.eval(js_bar(on, WEB))
    except Exception:  # noqa: BLE001
        pass
    for web in _settings_views():
        try:
            web.eval(js_switch(on))
        except Exception:  # noqa: BLE001
            pass


# the only pages allowed to change the setting: Lumen's Physical remote window (remote_window.py), where the
# toggle lives, and the Profile window. A card's own script can call pycmd in the reviewer, previews and Browse,
# so those may only read it.
_SETTINGS_PAGES = ("PhysicalRemoteWindow", "ProfileWindow")


def _on_js(handled, message, context):
    """lumen:presslight:get / lumen:presslight:set:0|1 from the settings, and lumen:presslight:bar:{...} from the
    review screen's bottom bar (only there: no other page can say where its buttons are)."""
    if not isinstance(message, str) or not message.startswith("lumen:presslight:"):
        return handled
    rest = message[len("lumen:presslight:"):]
    if rest.startswith("bar:"):
        if type(context).__name__ == "ReviewerBottomBar" and _on():
            st = parse_bar(rest[4:])
            if st is not None:
                _state["bar"] = merge_bar(_state["bar"], st)
        return (True, None)
    if rest.startswith("set:") and type(context).__name__ in _SETTINGS_PAGES:
        want = rest[4:] == "1"
        if want != _on():   # no write (and no backup) when nothing changes
            try:
                from .util import set_conf

                set_conf(**{CONFIG_KEY: want})
            except Exception:  # noqa: BLE001
                pass
            _apply(_on())
    return (True, _on())


# ---------------------------------------------------------------- the bubble itself (Qt)
_layer_obj = None


def _layer(make: bool = True):
    global _layer_obj
    if _layer_obj is None and make:
        _layer_obj = _Layer()
    return _layer_obj


class _Layer:
    """Up to POOL small widgets on the main window, made once and reused, and one timer that runs only while a
    bubble is on screen."""

    def __init__(self) -> None:
        from aqt.qt import QElapsedTimer, Qt, QTimer

        self.views: list = []
        self.live: list = []          # [view, ...] oldest first
        self.clock = QElapsedTimer()
        self.clock.start()
        self.timer = QTimer()
        self.timer.setInterval(16)
        try:
            self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        except Exception:  # noqa: BLE001
            pass
        self.timer.timeout.connect(self.tick)
        self._cache: dict = {}        # (look) -> picture, a handful at most

    def now(self) -> float:
        return self.clock.elapsed() / 1000.0

    def _view(self):
        from aqt import mw, sip

        self.views = [v for v in self.views if not sip.isdeleted(v)]
        for v in self.views:
            if v not in self.live:
                return v
        if len(self.views) < POOL:
            v = _make_view(mw)
            self.views.append(v)
            return v
        v = self.live.pop(0)   # all in use: the oldest makes way
        v.hide()
        return v

    def picture(self, spec: dict, dpr: float):
        key = (spec["label"], spec["fill"], spec["ink"], round(dpr, 2))
        img = self._cache.get(key)
        if img is None:
            img = _paint_pill(spec, dpr)
            if len(self._cache) > 12:
                self._cache.clear()
            self._cache[key] = img
        return img

    def start(self, spec: dict) -> None:
        from aqt import mw

        for v in self.live:   # a newer press takes over: the older ones start fading now, from where they are
            b = v.bubble
            b["t_out"] = min(b["t_out"], b["t"])
        dpr = mw.devicePixelRatioF() if hasattr(mw, "devicePixelRatioF") else 1.0
        img, pill_w = self.picture(spec, dpr)
        cx = clamp_cx(spec["cx"], pill_w, spec["win_w"])
        iw = img.width() / (img.devicePixelRatio() or 1.0)   # (the pill in its middle, with room for its shadow)
        top = int(math.floor(spec["rest"] - PILL_H - DRIFT - MARGIN))
        bottom = int(math.ceil(max(spec["start"], spec["rest"]) + MARGIN)) + 4
        left = int(math.floor(cx - iw / 2))
        v = self._view()
        v.bubble = {"spec": spec, "img": img, "pill_w": pill_w, "cx": cx - left, "top": top, "last": None, "t": 0.0,
                    "t_out": fade_at(spec["reduce"], spec.get("speed", 1.0)), "fr": None}
        v.setGeometry(left, top, int(math.ceil(iw)) + 1, bottom - top)
        v.bubble["fr"] = frame(0.0, v.bubble["t_out"], spec["reduce"], spec.get("speed", 1.0))
        v.show()
        v.raise_()
        v.update()
        self.live.append(v)
        if not self.timer.isActive():
            self.timer.start()

    def tick(self) -> None:
        try:
            now = self.now()
            for v in list(self.live):
                b = v.bubble
                b["t"] = advance(b["t"], b["last"], now)   # its clock starts at its first frame on screen
                b["last"] = now
                fr = frame(b["t"], b["t_out"], b["spec"]["reduce"], b["spec"].get("speed", 1.0))
                b["fr"] = fr
                if fr["done"]:
                    v.hide()
                    self.live.remove(v)
                else:
                    v.update()
        except Exception:  # noqa: BLE001  (a view already gone, Anki closing: stop, never repeat an error per frame)
            self.clear()
            return
        if not self.live:
            self.timer.stop()

    def clear(self) -> None:
        self.timer.stop()
        live, self.live = self.live, []
        for v in live:
            try:
                v.hide()
            except Exception:  # noqa: BLE001
                pass


def _make_view(parent):
    from aqt.qt import Qt, QWidget

    class _BubbleView(QWidget):
        """One bubble: a child of the main window, see-through, never takes the mouse or focus."""

        def __init__(self, p) -> None:
            super().__init__(p)
            self.bubble = None
            self.setObjectName("LumenPressBubble")
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.setAutoFillBackground(False)
            self.hide()

        def paintEvent(self, _ev) -> None:
            from aqt.qt import QPainter, QPointF

            b = self.bubble
            if not b or not b.get("fr"):
                return
            fr, spec = b["fr"], b["spec"]
            if fr["opacity"] <= 0.001:
                return
            p = QPainter(self)
            try:
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                p.setOpacity(min(1.0, fr["opacity"]))
                y = bottom_y(spec, fr) - b["top"]
                p.translate(QPointF(b["cx"], y))           # the pill's bottom centre: where it grows from
                if fr["scale"] != 1.0:
                    p.scale(fr["scale"], fr["scale"])
                img = b["img"]
                dpr = img.devicePixelRatio() or 1.0
                p.drawImage(QPointF(-img.width() / dpr / 2, -(MARGIN + PILL_H)), img)
            finally:
                p.end()

    return _BubbleView(parent)


def _font(px: int, weight: str):
    from aqt.qt import QApplication, QFont

    f = QFont(QApplication.font())
    f.setPixelSize(px)
    w = getattr(QFont.Weight, weight, None)
    if w is not None:
        f.setWeight(w)
    try:
        f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    except Exception:  # noqa: BLE001
        pass
    return f


def _paint_pill(spec: dict, dpr: float):
    """The pill and its soft shadow, at the screen's resolution: (image, pill width). Made once per look."""
    from aqt.qt import QColor, QFontMetricsF, QImage, QPainter, QPainterPath, QPen, QPointF, QRectF, Qt

    f1 = _font(FONT_PX, "DemiBold")
    m1 = QFontMetricsF(f1)
    label = spec["label"]
    w1 = m1.horizontalAdvance(label)
    pill_w = max(MIN_W, min(MAX_W, math.ceil(w1 + 2 * PAD_X)))
    iw, ih = pill_w + 2 * MARGIN, PILL_H + 2 * MARGIN
    # the shadow: the pill drawn small and scaled up smoothly (a cheap blur), a little below it. The picture is a
    # whole number of the small one's cells (q device px, about 4 px) and the pill sits in its middle, so the
    # shadow is scaled up by exactly q and comes out the same at both ends, whatever the pill's width or the screen
    q = max(2, int(round(4 * dpr)))
    W = max(q, int(math.ceil(iw * dpr / q)) * q)
    H = max(q, int(math.ceil(ih * dpr / q)) * q)
    fmt = QImage.Format.Format_ARGB32_Premultiplied
    img = QImage(W, H, fmt)
    img.setDevicePixelRatio(dpr)
    img.fill(Qt.GlobalColor.transparent)
    x0 = (W / dpr - pill_w) / 2
    pill = QRectF(x0, MARGIN, pill_w, PILL_H)
    path = QPainterPath()
    path.addRoundedRect(pill, PILL_H / 2, PILL_H / 2)

    sm = QImage(W // q, H // q, fmt)
    sm.fill(Qt.GlobalColor.transparent)
    sp = QPainter(sm)
    sp.setRenderHint(QPainter.RenderHint.Antialiasing)
    sp.scale(dpr / q, dpr / q)
    sp.translate(0, 3)
    sp.fillPath(path, QColor(0, 0, 0, 120))
    sp.end()
    soft = sm.scaled(W, H, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    soft.setDevicePixelRatio(dpr)
    at = QPointF(0, 0)

    p = QPainter(img)
    try:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawImage(at, soft)
        p.drawImage(at, soft)   # twice: a little denser near the pill
        p.fillPath(path, QColor(*spec["fill"]))
        edge = QColor(*spec["ink"])
        edge.setAlpha(34)
        p.setPen(QPen(edge, 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(pill.adjusted(0.5, 0.5, -0.5, -0.5), PILL_H / 2 - 0.5, PILL_H / 2 - 0.5)
        # the label, centred, in semibold (a long translation is cut short with an ellipsis)
        room = pill_w - 2 * PAD_X
        text1 = m1.elidedText(label, Qt.TextElideMode.ElideRight, max(10.0, room)) if w1 > room else label
        x = x0 + (pill_w - m1.horizontalAdvance(text1)) / 2
        base = MARGIN + PILL_H / 2 + (m1.ascent() - m1.descent()) / 2
        p.setPen(QColor(*spec["ink"]))
        p.setFont(f1)
        p.drawText(QPointF(x, base), text1)
    finally:
        p.end()
    return img, pill_w


_set_up = False


def setup() -> None:
    global _set_up
    if _set_up:
        return
    _set_up = True
    from aqt import gui_hooks

    gui_hooks.webview_will_set_content.append(_on_will_set_content)
    gui_hooks.reviewer_will_answer_card.append(_will_answer)
    gui_hooks.webview_did_receive_js_message.append(_on_js)
    # add-ons that load after Lumen add their filters after this one: once they all have (a profile opens), this one
    # moves to the end, so it sees the answer Anki will really act on
    hook = getattr(gui_hooks, "profile_did_open", None)
    if hook is not None:
        hook.append(_to_end)


def _to_end() -> None:
    try:
        from aqt import gui_hooks

        h = gui_hooks.reviewer_will_answer_card
        h.remove(_will_answer)
        h.append(_will_answer)
    except Exception:  # noqa: BLE001
        pass
