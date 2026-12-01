"""The Explain bubble's geometry and motion (side_geom.py, no Anki needed), and the wiring around it."""
import json
import math
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import side_geom as G  # noqa: E402

n = bad = 0


def check(name, got, want=True):
    global n, bad
    n += 1
    if got != want:
        bad += 1
        print("FAIL", name, "got", got, "want", want)


# where it sits: the header row on the top bar capsule's centre line (46px bar, 36px capsule), 10px in
check("header centre on the bar's centre line", G.TOP + G.HEAD / 2, 46 / 2)
check("concentric controls (30px capsules 3px in)", G.RADIUS, 15 + 3)
check("concentric page corners", G.RADIUS_IN, G.RADIUS - G.RIM)

# widths: room of its own while the card area keeps 440px, floating over the page below that
for W in (1600, 1100, 900, 820, 784, 783, 700, 560, 420):
    w, floating = G.width_for(W, 400)
    lo, hi = G.limits(W)
    check(f"{W}: within limits", lo <= w <= hi)
    if not floating:
        check(f"{W}: card area keeps {G.MAIN_MIN}", W - (G.RIGHT + w + G.GUTTER) >= G.MAIN_MIN)
    else:
        check(f"{W}: a floating bubble stays inside the window", w + 2 * G.RIGHT <= W)
check("1600 is roomy", G.width_for(1600, 400), (400, False))
check("1100 is roomy", G.width_for(1100, 400), (400, False))
check("820 squeezes the bubble, not the card", G.width_for(820, 400), (820 - 10 - 14 - 440, False))
check("700 floats", G.width_for(700, 400)[1], True)
check("a saved width past the max comes back to it", G.width_for(2400, 5000)[0], G.MAX_W)
check("a saved width under the min comes back to it", G.width_for(2400, 10)[0], G.MIN_W)

# dragging the left edge: follows the hand inside the limits, rubber-bands past them, never runs away
check("drag inside follows the hand", G.drag_width(400, 60, 1600), 460)
lo, hi = G.limits(1600)
past = [G.drag_width(400, d, 1600) for d in range(0, 3000, 50)]
check("past the max it keeps going but slows", all(b >= a for a, b in zip(past, past[1:])))
check("rubber band is bounded (dim)", max(past) <= hi + 120 + 1e-6)
check("past the max moves less than the hand", G.drag_width(400, hi - 400 + 100, 1600) - hi < 100)
under = G.drag_width(400, -2000, 1600)
check("past the min is bounded too", lo - 120 - 1e-6 <= under < lo)
check("rubberband(0) is 0", G.rubberband(0), 0.0)
check("rubberband is continuous at the limit", round(G.drag_width(400, hi - 400, 1600), 6), float(hi))

# the spring: arrives, and a critically damped one never overshoots; a lightly damped one does, a little
for resp, damp in ((0.42, 0.86), (0.32, 1.0), (0.2, 1.0), (0.42 * 0.45, 0.86)):
    x, v, t, peak = 0.0, 0.0, 0.0, 0.0
    while not G.at_rest(x, v, 1.0) and t < 5:
        x, v = G.spring_step(x, v, 1.0, 1 / 60, resp, damp)
        t += 1 / 60
        peak = max(peak, x)
    check(f"spring {resp:.2f}/{damp} settles within 2s", t < 2.0)
    check(f"spring {resp:.2f}/{damp} overshoot", peak <= 1.0 + 1e-3 if damp >= 1 else 1.0 < peak < 1.06)
# interruptible: reversing mid-flight keeps the velocity (no jump in position)
x, v = 0.0, 0.0
for _ in range(10):
    x, v = G.spring_step(x, v, 1.0, 1 / 60, 0.42, 0.86)
x2, v2 = G.spring_step(x, v, 0.0, 1 / 60, 0.32, 1.0)
check("reversing mid-flight moves on smoothly", abs(x2 - x) < 0.08 and v2 < v)
# frame-rate independent (sub-steps): one 32ms step ~ two 16ms steps
a = G.spring_step(0.0, 0.0, 1.0, 0.032, 0.42, 0.86)
b = G.spring_step(*G.spring_step(0.0, 0.0, 1.0, 0.016, 0.42, 0.86), 1.0, 0.016, 0.42, 0.86)
check("frame-rate independent", abs(a[0] - b[0]) < 0.01)

# the slide: in from just past the window's right edge, out the same way
for W, want in ((1600, 400), (1100, 400), (820, 400)):
    w, floating = G.width_for(W, want)
    check(f"{W}: out of sight when closed", W - G.RIGHT - w + G.slide_offset(0.0, w) >= W + G.GUTTER - 1e-9)
    check(f"{W}: in its place when open", G.slide_offset(1.0, w), 0.0)
check("no room given part of the way any more (the card area isn't resized on the frames of a slide)",
      hasattr(G, "reflow_margin"), False)


def slide(target, x=0.0, v=0.0, w=400, room=424, unheard_steps=0, dt=1 / 60, margin=0):
    """The card area's room on every frame of a slide (sidebar.SidePanel.relayout: room if side_geom.gives_room,
    else 0), from spring position x towards target: (the widths it was given, one per frame; the positions)."""
    open_ = target >= 1
    m, out, xs, n = margin, [], [], 0
    while True:
        x, v = G.spring_step(x, v, target, dt, *G.SLIDE)
        if target >= 1 and x >= 1:
            x, v = 1.0, 0.0
        if target <= 0 and x <= 0:
            x, v = 0.0, 0.0
        rest = G.at_rest(x, v, target)
        if rest:
            x, v = target, 0.0
        m = room if G.gives_room(open_, target, x, w, settled=open_ and rest, unheard=n < unheard_steps, giving=m > 0) else 0
        out.append(m)
        xs.append(x)
        n += 1
        if rest or n > 400:
            return out, xs


def changes(ms, m0=0):
    return sum(1 for a, b in zip([m0] + ms, ms) if a != b)


opening, xs = slide(1.0)
check("coming in: the card area gets its new width once, not on every frame", changes(opening), 1)
first = opening.index(424)
check("...only as the bubble arrives: within ARRIVED_PX of its place", G.slide_offset(xs[first], 400) <= G.ARRIVED_PX + 1e-9
      and G.slide_offset(xs[first - 1], 400) > G.ARRIVED_PX)
check("...and keeps it, at rest", opening[-1], 424)
closing, _ = slide(0.0, x=1.0, unheard_steps=3, margin=424)
check("going out: the room comes back once", changes(closing, 424), 1)
check("...once the pages have heard (so they keep their content where it is), then at once",
      closing[:3] == [424] * 3 and closing[3] == 0)
check("...and never part of it", set(opening + closing) <= {0, 424})
# turned round on its way in, before it arrives: the card area never changes at all
x, v = 0.0, 0.0
for _ in range(9):
    x, v = G.spring_step(x, v, 1.0, 1 / 60, *G.SLIDE)
turned, _ = slide(0.0, x=x, v=v)
check("turned round on its way in: no new width at all", changes(turned, 0), 0)
check("Reduce motion: the room at once (it fades in place, over the bay), and the classic panel",
      G.gives_room(True, 1.0, 0.0, 400, fading=True) and G.gives_room(True, 1.0, 0.0, 400, classic=True))
check("closed: no room", G.gives_room(False, 0.0, 0.0, 400), False)
check("never past its place or back past the edge", (G.slide_offset(1.3, 400), G.slide_offset(-0.2, 400)),
      (0.0, G.travel(400)))
check("slide is critically damped (no bounce: nothing was flicked)", G.SLIDE[1], 1.0)
check("slide response ~0.35s", G.SLIDE[0], 0.35)
x, v, t, peak, xs = 0.0, 0.0, 0.0, 0.0, []
while not G.at_rest(x, v, 1.0) and t < 5:
    x, v = G.spring_step(x, v, 1.0, 1 / 60, *G.SLIDE)
    t += 1 / 60
    peak = max(peak, x)
    xs.append(x)
check("the slide settles well before the first on-screen check (0.7s)", t < 0.62)
check("the slide only ever moves one way", all(b >= a for a, b in zip(xs, xs[1:])) and peak <= 1.0)
x, v = 0.0, 0.0
for _ in range(9):
    x, v = G.spring_step(x, v, 1.0, 1 / 60, *G.SLIDE)
x2, v2 = G.spring_step(x, v, 0.0, 1 / 60, *G.SLIDE)
check("toggling mid-slide turns round from where it is", abs(x2 - x) < 0.1 and v2 < v)
xs = [x2]
while not G.at_rest(x2, v2, 0.0) and len(xs) < 300:
    x2, v2 = G.spring_step(x2, v2, 0.0, 1 / 60, *G.SLIDE)
    xs.append(x2)
check("...and goes back out without passing the edge", min(xs) >= -1e-3)
src0 = open(os.path.join(ROOT, "sidebar.py"), encoding="utf-8").read()
check("no flight out of the Explain button any more", "_flight_rect" in src0 or "_measure_origin" in src0, False)
check("the on-screen check waits for the slide to rest", "tries < 12" in src0 and "def _check_shown(self, n: int, stage: int, tries: int = 0" in src0)
cs_src = src0[src0.index("    def _check_shown(self"):src0.index("    def _covered(self")]
check("a bubble read a few px outside the window (the bars changing height between screens) is placed and looked at "
      "again before it counts, never a verdict from one reading", "why.startswith(_OUTSIDE) and again < 3" in cs_src
      and cs_src.index("self.relayout()") < cs_src.index("self._fall_back(why)") and "{_OUTSIDE} {W}x{H} window" in src0)
check("the slide respects the motion speed setting", "G.SLIDE[0] * m" in src0)
# slow frames (the card area reflowing every frame) make bigger steps, not a slower slide
x, v, t = 0.0, 0.0, 0.0
while not G.at_rest(x, v, 1.0) and t < 5:
    x, v = G.spring_step(x, v, 1.0, 0.067, *G.SLIDE)
    t += 0.067
check("at 15 fps the slide still lands on time, without overshoot", t < 0.75 and x <= 1.0)
check("each step is real time (a slow frame isn't slow motion)", "dt = min(0.017 if self._first else 0.067" in src0)
# no relayout of the pages on the frames of a slide: the card area's width changes only in relayout, only when the
# room given changes, and a step only moves the bubble
check("the card area's width is set in one place only", src0.count("mw.mainLayout.setContentsMargins") == 1)
rl = src0[src0.index("    def relayout(self) -> None:"):src0.index("    def _check_painted(self)")]
check("...and only when the room given changes", "if margin != self._margin:" in rl
      and rl.index("if margin != self._margin:") < rl.index("mw.mainLayout.setContentsMargins"))
check("...which is side_geom.gives_room (all or nothing)", "give = self._holds_room()" in rl
      and "margin = room if give else 0" in rl and "G.gives_room(" in src0)
check("...given as it arrives only once the pages' glides have come to rest and what Qt shows of them has stopped too "
      "(or READY_MS), so the single new width changes nothing on screen", "not self._pages_ready()" in rl
      and "def _ready_look(self, n: int)" in src0 and "STILL_MS" in src0 and "READY_MS" in src0
      and "idle()" in open(os.path.join(ROOT, "web/lumen.js"), encoding="utf-8").read())
step_src = src0[src0.index("    def _step_once(self)"):src0.index("    def _spring_done(self)")]
check("a step of the slide calls no page and resizes nothing", "setContentsMargins" not in step_src
      and "_tell_pages" not in step_src and "runJavaScript" not in step_src)
check("the per-frame cover machinery is gone", all(k not in src0 for k in (
    "_DRAWN_JS", "_ask_drawn", "COVER_FRAMES", "_recent", "relayout(step=True)", "_dtok", "__lumenDrawn")))
check("going out, the bay covers the room given back until the pages have shown their width (at most HOLD_MS)",
      "self._hold = W - self._margin" in src0 and "def _check_painted(self)" in src0 and "HOLD_MS" in src0
      and "_PAINTED_JS" in src0 and "self._shown.get(k, 0) > self._seen[k]" in src0)
rel_src = src0[src0.index("    def _release_hold(self)"):src0.index("    def _tell_pages(self")]
check("...and only then does what the pages hold in place glide home (nothing glides under the bay)",
      'self._tell_pages("release")' in rel_src)
hide_src = src0[src0.index("    def hide(self)"):src0.index("    def _motion(self)")]
check("going out, the pages are told before their width comes back", "self._go(0.0)" in hide_src
      and hide_src.index("self._go(0.0)") < hide_src.index("self.relayout()") and "narrow=self._margin > 0" in src0
      and 'wait = op == "go" and o.get("narrow")' in src0)
check("the pages glide on the bubble's own spring", '_tell_pages("go", to=target, room=room, resp=self._spring[0]' in src0)
check("told, and no new width to land on: the pages go home", "def _settle_pages(self)" in src0
      and "self._told = False   # (the pages glide on from this new width by themselves)" in src0)
rl2 = src0[src0.index("    def relayout(self) -> None:"):src0.index("    # The card's new layout dissolves in.")]
check("the widget covers the bay from the relayout that gives the room, before the card area's new width (no frame "
      "of the window's own background between them)", "if not self._overlay and (margin > 0 or self._hold is not None):" in rl2
      and rl2.index("(margin > 0 or self._hold is not None)") < rl2.index("self.setGeometry(g)")
      < rl2.index("mw.mainLayout.setContentsMargins"))
check("the bay goes only once the browser says the pages have shown their new width (Element Timing), not a few "
      "frames on", "sure and w > 0" in src0 and "PerformanceObserver.supportedEntryTypes" in open(
          os.path.join(ROOT, "web/lumen.js"), encoding="utf-8").read())
check("...and a Lumen page that hasn't shown its new width yet (-1) is never taken for a page that isn't Lumen's",
      "(lumen and abs(w - web.width() / (web.zoomFactor() or 1.0)) <= 2) or (not lumen and late)" in src0)
step2 = src0[src0.index("    def _step_once(self)"):src0.index("    def _spring_done(self)")]
check("the old look's cross-fade can't keep the timer running once the bay is gone (or closed)",
      "if self.classic or not self._bay_shown() or self._fade.elapsed() >= FADE_MS:" in step2
      and "self._old = None   # (nothing left to cross-fade: the timer can stop)" in src0)
check("the card's new layout dissolves in over its old picture (held until shown, then XFADE_MS), only as Explain "
      "comes or goes", "def _xf_take(self" in src0 and "(margin > 0) != (self._margin > 0)" in rl2
      and "XFADE_MS" in src0 and "WA_TransparentForMouseEvents" in src0[src0.index("class _Was"):src0.index("class _Poke")])
check("...a dissolve of several frames even when frames come slowly (each moves it on by at most XF_STEP)",
      "self._xf_p += min(dt, XF_STEP)" in src0 and "self._xf_step(dt)" in step2 and "\nXF_STEP = 0.034" in src0)
xft = src0[src0.index("    def _xf_take(self"):src0.index("    def _xf_step(self")]
check("...turned round while the last picture is still up: what's on screen (that picture over the page) is held, "
      "never the page alone at the other width's layout", "prev = (was.img, was.op" in xft
      and xft.index("prev = (") < xft.index("self._xf_end()") and "self._xf_compose(views, keep, prev)" in xft
      and "p.setOpacity(prev[1])" in src0[src0.index("    def _xf_compose(self"):src0.index("    def _xf_same(self")])
import ast as _ast
_fn = next(n for n in _ast.parse(src0).body if isinstance(n, _ast.FunctionDef) and n.name == "_sig_same")
_ns = {}
exec(compile(_ast.Module(body=[_fn], type_ignores=[]), "sidebar._sig_same", "exec"), _ns)
_same = _ns["_sig_same"]
_a = [40 + (i * 37) % 120 for i in range(96 * 60)]
_local = list(_a)
for _i in range(0, 120, 6):   # (Pip breathing: a few cells, much)
    _local[1000 + _i] = min(255, _local[1000 + _i] + 60)
_shifted = _a[3:] + _a[:3]   # (a layout a few pixels over: everywhere)
check("two looks the same but for a small corner (Pip breathing) count as the same; a layout moved over doesn't",
      _same(_a, list(_a)) and _same(_a, _local) and not _same(_a, _shifted) and not _same(_a, []) and not _same(_a, _a[:10]))
check("...taken once: it starts the frames without laying out again (relayout called it, and is under way)",
      "self._run()" not in xft and "self._tick.start(10)" in xft)
xfs = src0[src0.index("    def _xf_step(self"):src0.index("    def _xf_go(self")]
check("...its wait counts from its first frame, and what's under it is looked at a few times (Qt's frames of the new "
      "width can come a little after the page's) before what differs dissolves; what's the same just goes",
      "self._xf_fresh = False" in xfs and "SAME_LOOKS" in xfs and "self._xf_end()   # (nothing to dissolve" in xfs
      and "_sig_same(now, was.sig)" in src0 and "now = _pic_sig(img)" in src0
      and "(same is None and self._xf_looks >= 2)" in xfs)
check("the card, a deck's page and your decks all narrow with the bubble (the card's words wrap again as it comes)",
      "lumen-(decks|reviewer|overview)" in open(os.path.join(ROOT, "web/lumen.js"), encoding="utf-8").read())
check("a look's picture is made small before it's made grey (a high-resolution screen's whole picture made grey first "
      "took tens of milliseconds every look)", ".scaled(96, 60" in src0[src0.index("def _pic_sig"):src0.index("def _sig_same")]
      and src0[src0.index("def _pic_sig"):src0.index("def _sig_same")].index(".scaled(96, 60")
      < src0[src0.index("def _pic_sig"):src0.index("def _sig_same")].index("Format_Grayscale8"))
check("...and any key, click or scroll, a new page, a new window size or the classic panel ends it",
      "QEvent.Type.KeyPress, QEvent.Type.MouseButtonPress, QEvent.Type.Wheel" in src0
      and "mw.web.loadStarted.connect(lambda: self._xf_end())" in src0 and "self._xf_end()   # (a new window size" in src0)

# the bubble is drawn once and moved
check("the bubble's pictures are made once (sprite) and moved on whole pixels", "def sprite(self, part: str)" in src0
      and "round(G.slide_offset(self._p, self._bub.width()))" in src0 and "def _corner_imgs(self)" in src0)
pb = src0[src0.index("    def _paint_bubble(self"):src0.index("    def _sprite_base(self)")]
check("a frame of the slide draws pictures, no glass or shadow afresh", "fill_glass" not in pb and "_blur" not in pb
      and 'self.sprite("all")' in pb)
check("the glass is blurred at a quarter of the size", "pad, k = 60, dpr / 4" in src0 and "rough=True" in src0)
check("the glass is made before the slide (and a moment after a new look while closed)", "self._warm()" in src0
      and "def _warm_soon(self)" in src0)
check("with your picture, the pages' own colour changes don't remake the glass",
      'used = ("bt", "btc", "surf", "border", "text") if bg else None' in src0)
go_src = src0[src0.index("    def _go(self"):src0.index("    def _run(self)")]
check("closed again before the first step: home at once (not a stuck, invisible panel)",
      "if (self._p, self._v) == (target, 0.0):" in go_src and "self._spring_done()" in go_src.split("if (self._p, self._v) == (target, 0.0):")[1])
check("Reduce motion: the style is kept while the spring moves, and known before the first open",
      "self._fading = self._prefs[\"motion\"]" in go_src and "if self._v == 0.0 and self._p in (0.0, 1.0):" in go_src
      and "not self._fading" in src0 and "self._prefs[\"motion\"] and not self._arrived()" not in src0
      and "gui_hooks.state_did_change.append(_read_media)" in src0 and "dict(_media) if _media else" in src0)

# continuous corners: closed, inside the rect, symmetric, and the apex where a circle's would be
steps = G.continuous_rect(10, 20, 400, 900, 18)
pts = [(s[i], s[i + 1]) for s in steps if s[0] != "Z" for i in range(1, len(s), 2)]
check("starts and ends at the same point", (steps[0][1], steps[0][2]) == (steps[-2][-2], steps[-2][-1]))
check("every point inside the rect", all(10 - 1e-9 <= x <= 410 + 1e-9 and 20 - 1e-9 <= y <= 920 + 1e-9 for x, y in pts))
c = steps[2]   # the top-right corner's curve, from (R - a, y) to (R, y + a)
bx = (steps[1][1] + 3 * c[1] + 3 * c[3] + c[5]) / 8
apex_in = 410 - bx
check("apex inset like a circle of radius r", round(apex_in, 2), round(18 * (1 - 1 / math.sqrt(2)), 2))
check("curve starts earlier than a circle", 410 - steps[1][1] > 18)
small = G.continuous_rect(0, 0, 20, 20, 18)
check("tiny rect: corners clamp to half its size", all(0 <= v <= 20 for s in small if s[0] != "Z" for v in s[1:]))

# the wiring: the bubble replaces the dock, keeps every site action, and the pages pin their tint
src = open(os.path.join(ROOT, "sidebar.py"), encoding="utf-8").read()
check("no QDockWidget any more", "QDockWidget" in src, False)
for name in ("show_tab", "_site_view", "explain", "gate", "_deliver", "_type_into_site", "_fill_question_box",
             "new_chat", "open_menu", "search_pubmed", "on_bridge", "push_state", "signed_now"):
    check(f"SidePanel keeps {name}", f"    def {name}(" in src)
check("OpenEvidence still there", "openevidence" in src and "FILL_JS" in src)
check("Google AI Mode still there", "ai.google_url(" in src and "ai.selection_query(" in src)
check("header reports reduce motion/transparency/contrast", "lumen:side:prefs:" in open(os.path.join(ROOT, "web/side.js")).read())
css = open(os.path.join(ROOT, "web/lumen.css"), encoding="utf-8").read()
check("tint pinned to the window width while the bubble has room", "var(--l-ww, 100vw)" in css)
th = open(os.path.join(ROOT, "theme.py"), encoding="utf-8").read()
check("paint_view leaves the clear header alone", 'web.property("lumenClear")' in th)
check("lumenPlaceBg skips the clear header", "lumen-nobg" in open(os.path.join(ROOT, "web/lumen.js")).read())

# a robust Explain: the classic panel as a fallback, a check that the bubble is really on screen, nothing swallowed
for name in ("set_classic", "_check_shown", "_not_shown", "_covered", "_fall_back", "_paint_classic", "_open_google",
             "_g_loaded", "_g_probe", "_g_fail", "explain_deck"):
    check(f"SidePanel has {name}", f"    def {name}(" in src)
check("errors go to the console, not stderr (Anki turns stderr into an error window)",
      "print(f\"Lumen Explain:" in src and "sys.stderr.write" not in src)
check("the animation's errors fall back instead of repeating", "def _step_once(" in src and "self._fall_back(f\"its animation failed" in src)
check("toggle is guarded", "def _toggle(" in src and "_fall_back(f\"opening it failed" in src)
check("only the main window's own content counts as covering", "mw.centralWidget()" in src)
check("same question twice: Google loads it again", "view.reload()" in src)
gf_src = src[src.index("    def _g_fail("):src.index("    def _type_into_site(")]
check("Google's fallback search doesn't pull Google to the front once you've gone on to another site",
      "if self.tab != \"google\":" in gf_src and gf_src.index("if self.tab != \"google\":") < gf_src.index("self._front(view)"))
check("AI Mode fallback note", "AI Mode isn't available here, so this is a regular search. You can switch in Profile > Explain." in src)
sj = open(os.path.join(ROOT, "web/side.js"), encoding="utf-8").read()
check("the button is never silently disabled outside review", "explain.disabled = !st.hasCard" not in sj and "hint()" in sj)
check("the study page explains the deck", '"Google " : "Explain "' in sj and "st.deck" in sj)
pj = open(os.path.join(ROOT, "web/profile.js"), encoding="utf-8").read()
check("Profile > Explain > Explain panel", '["bubble", "Floating bubble"], ["classic", "Classic side panel"]' in pj)
check("Mac pages keep overlay scrollbars", "html.lumen::-webkit-scrollbar" not in css and "lumen-mac" in css
      and "lumen-mac" in open(os.path.join(ROOT, "web/lumen.js")).read())
check("full pages fit the window, margins included", "lumen-fit body { min-height: calc(100vh - var(--l-body-mv" in css)

# the pages' side of the slide (lumen.js lumenSlide), run on a model of a page through node when it's installed: the
# blocks glide on the bubble's spring, the single new width lands with nothing moving, the way out keeps everything
# where it was, a turn mid-way carries on from where it is at its speed, and the fits wait for the slide
lj = open(os.path.join(ROOT, "web/lumen.js"), encoding="utf-8").read()
check("lumen.js: the fits are held back while Explain slides", "if (!sliding()) { fitBody(); fitCard(true); }" in lj
      and "if (innerHeight === fitHt || sliding()) return;" in lj)
check("lumen.js: the slide moves blocks with a translate (the compositor's work), worked out exactly from the spring",
      "u.el.style.translate = v" in lj and "x(t) = T + (A + B t) e^(-w t)" in lj)
node = shutil.which("node")
if node:
    r = subprocess.run([node, os.path.join(ROOT, "tests", "js", "slide.test.mjs")], capture_output=True, text=True, timeout=60)
    try:
        out = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        out = {"ok": False, "fails": [r.stdout[-400:] + r.stderr[-400:]]}
    for f in out.get("fails", []):
        print("  slide:", f)
    check("lumen.js lumenSlide on a model of a page (node)", r.returncode == 0 and out.get("ok") is True)
else:
    print("note: node not installed, the slide model run is skipped")
for f in ("sidebar.py", "side_geom.py", "web/lumen.js", "web/lumen.css", "tests/test_side_bubble.py", "tests/js/slide.test.mjs"):
    check(f"no em dashes in {f}", chr(0x2014) not in open(os.path.join(ROOT, f), encoding="utf-8").read())

print(f"{n - bad}/{n} pass" + (" FAIL" if bad else ""))
sys.exit(1 if bad else 0)
