"""The Explain bubble's geometry and motion, as plain numbers (no Qt), so they can be tested without Anki.

The bubble floats inside the window's right edge: its top on the top bar capsule's top (so its header row shares the
bar's centre line), 10px in from the right edge and the bottom. While the window has room, the card area gives up
the bubble's width (it reflows, once the bubble has arrived: the card is never under the bubble at rest); when it
doesn't, the bubble floats over the page instead. Its width is yours to drag (its left edge), within limits that
rubber-band when you pull past them.
"""
from __future__ import annotations

import math

TOP = 5          # the bubble's top below the top bar's top: the capsule's own top ((46 - 36) / 2)
RIGHT = 10       # from the window's right edge
BOTTOM = 10      # from the window's bottom edge
GUTTER = 14      # room left of the bubble (its shadow falls there, and the edge you drag)
HEAD = 36        # the header row: as tall as the top bar's capsule, on the same centre line
RADIUS = 18.0    # the bubble's corners: its 30px controls sit 3px in (15 + 3), concentric
RIM = 6          # glass between the bubble's edge and the site page
RADIUS_IN = RADIUS - RIM   # the site page's corners (12), concentric with the bubble's
MIN_W, MAX_W = 320, 760
DEF_W, DEF_W4 = 400, 460   # (four sites need a little more room for the site switch)
MAIN_MIN = 440   # the card area never gets narrower than this; below it the bubble floats over the page
FLOAT_MIN = 260  # the narrowest a floating bubble gets (a very small window)
SMOOTH = 1.28    # continuous corners: the curve starts this many radii from the corner (a circle: 1.0)


def rubberband(over: float, dim: float = 120.0, c: float = 0.55) -> float:
    """How far a drag past a limit really moves: less and less the further you pull (UIScrollView's rubber band),
    never more than dim."""
    if over <= 0:
        return 0.0
    return (over * dim * c) / (dim + c * over)


def floats(window_w: int) -> bool:
    """Too narrow to give the bubble its room: it floats over the page."""
    return window_w - RIGHT - GUTTER - MAIN_MIN < MIN_W


def limits(window_w: int) -> tuple[int, int]:
    """The narrowest and widest the bubble may be in a window this wide."""
    if floats(window_w):
        hi = max(FLOAT_MIN, min(MAX_W, window_w - 2 * RIGHT - 40))
        return min(FLOAT_MIN, hi), hi
    return MIN_W, max(MIN_W, min(MAX_W, window_w - RIGHT - GUTTER - MAIN_MIN))


def width_for(window_w: int, want: float) -> tuple[int, bool]:
    """(the bubble's width, whether it floats over the page) for the width you chose."""
    lo, hi = limits(window_w)
    return int(round(max(lo, min(hi, want)))), floats(window_w)


def drag_width(start_w: float, pulled: float, window_w: int) -> float:
    """The width while you drag the left edge `pulled` px to the left (negative: to the right): it follows your hand
    within the limits and rubber-bands past them."""
    lo, hi = limits(window_w)
    raw = start_w + pulled
    if raw < lo:
        return lo - rubberband(lo - raw)
    if raw > hi:
        return hi + rubberband(raw - hi)
    return raw


def spring_step(x: float, v: float, target: float, dt: float, response: float, damping: float) -> tuple[float, float]:
    """One step of a spring described the way designers do (SwiftUI's response and dampingFraction): response is
    roughly how long it takes to get there, damping 1 arrives without overshoot, below 1 bounces a little.
    Semi-implicit Euler in small sub-steps, so it stays stable at any frame time. Returns (position, velocity)."""
    k = (2 * math.pi / response) ** 2
    c = 4 * math.pi * damping / response
    n = max(1, int(math.ceil(dt / 0.004)))
    h = dt / n
    for _ in range(n):
        v += (-k * (x - target) - c * v) * h
        x += v * h
    return x, v


SLIDE = (0.35, 1.0)   # opening and closing: critically damped (no bounce: nothing was flicked), ~0.35s
FADE = (0.2, 1.0)     # Reduce motion: a short cross-fade in place instead
SHADOW_IN = 0.08      # the shadow fades in over the first 8% of the slide (it reaches past the bubble's edge)


def travel(w: float) -> float:
    """How far the bubble slides: from just past the window's right edge to its place, the same distance as the room
    the card area gives up (RIGHT + w + GUTTER), so its shadow, which fades out in the gutter, starts out of sight."""
    return w + RIGHT + GUTTER


def slide_offset(p: float, w: float) -> float:
    """The bubble's distance to the right of its place at spring position p (0 out of sight .. 1 in place)."""
    return (1.0 - max(0.0, min(1.0, p))) * travel(w)


ARRIVED_PX = 3   # coming in, the card area gives up its room once the bubble is this close to its place


def gives_room(open_: bool, target: float, p: float, w: float, settled: bool = False, fading: bool = False,
               classic: bool = False, unheard: bool = False, giving: bool = False) -> bool:
    """Whether the card area has the bubble's room given up: all of it or none, never part of it, so the card area
    gets a new width once as the bubble arrives and once as it leaves, never on the frames of a slide (the pages
    glide what that width moves on their own: lumen.js). Open: once it has arrived (its last ARRIVED_PX still to
    go), at once with Reduce motion (it fades in place) and in the classic panel. Going out: at once, as soon as
    the pages have heard of it (unheard: not yet, while it still has the room: giving)."""
    if not open_:
        return unheard and giving
    if classic or fading or settled:
        return True
    return target >= 1 and slide_offset(p, w) <= ARRIVED_PX


def at_rest(x: float, v: float, target: float, eps: float = 0.002) -> bool:
    return abs(x - target) < eps and abs(v) < eps * 5


def continuous_rect(x: float, y: float, w: float, h: float, r: float) -> list:
    """A rounded rectangle with continuous ("squircle") corners, as path steps: ("M", x, y), ("L", x, y) and
    ("C", c1x, c1y, c2x, c2y, x, y). Each corner's curve starts SMOOTH radii from the corner, so the edge eases
    into it instead of meeting a circle's arc abruptly; its apex sits exactly where a circle of radius r would."""
    a = min(r * SMOOTH, w / 2, h / 2)
    if a <= 0:
        return [("M", x, y), ("L", x + w, y), ("L", x + w, y + h), ("L", x, y + h), ("Z",)]
    # (the apex of the curve: (a + 3d) / 8 from each edge, the same as a circle's r * (1 - 1/sqrt 2))
    d = max(0.0, min(a, (8 * r * (1 - 1 / math.sqrt(2)) - a) / 3)) * (a / (r * SMOOTH) if r > 0 else 1)
    R, B = x + w, y + h
    return [
        ("M", x + a, y), ("L", R - a, y), ("C", R - d, y, R, y + d, R, y + a),
        ("L", R, B - a), ("C", R, B - d, R - d, B, R - a, B),
        ("L", x + a, B), ("C", x + d, B, x, B - d, x, B - a),
        ("L", x, y + a), ("C", x, y + d, x + d, y, x + a, y), ("Z",),
    ]
