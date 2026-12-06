"""Custom background: any image, with a theme derived from it.

Picking an image stores a screen-sized copy in the add-on's user_files (kept across updates;
a 24-megapixel photo would otherwise be decoded and rescaled by every page on every frame),
reads its colours (average brightness → light or dark text; the most vivid
colour → accent) and switches to the "custom" theme. In that theme every
surface is frosted glass so text stays readable over any picture, and the
image is laid out as ONE picture across the top bar, page and bottom bar.
"""

from __future__ import annotations

import colorsys
import hashlib
import json
import math
import os
import shutil

from aqt import mw
from aqt.qt import (QApplication, QBuffer, QColor, QEvent, QFileDialog, QImage, QIODevice, QObject, QPainter, QPoint, QRectF, Qt,
                    QTimer)

from .util import ADDON, conf, conf_get, set_conf

FOLDER = os.path.join(os.path.dirname(__file__), "user_files", "bg")
MAX_SIDE = 2560   # the stored picture's long side, at most (it sits behind frosted glass: more is never seen)


BUILTIN_FOLDER = os.path.join(os.path.dirname(__file__), "web", "bg")
# Pictures that come with Lumen (theme key -> file in web/bg). "pines" is the default for a new install.
BUILTIN = {"pines": "pines.jpg"}
_builtin_meta: dict = {}


def info() -> dict | None:
    """Your own picture (from Customize ▸ Appearance ▸ Your picture), if you've chosen one."""
    bg = conf().get("custom_bg") or None
    if bg and os.path.exists(os.path.join(FOLDER, bg.get("file", ""))):
        return bg
    return None


def builtin(key: str) -> dict | None:
    """One of Lumen's own pictures, with its colours worked out once (accent, average, light or dark)."""
    if key not in BUILTIN:
        return None
    if key not in _builtin_meta:
        path = os.path.join(BUILTIN_FOLDER, BUILTIN[key])
        img = QImage(path)
        if img.isNull():
            return None
        _builtin_meta[key] = dict(_analyse(img), file=BUILTIN[key], builtin=key)
    return _builtin_meta[key]


def active() -> dict | None:
    """The picture on screen now: Lumen's own (a picture theme like Misty pines), or yours; None otherwise."""
    t = conf_get("theme")
    if t in BUILTIN:
        return builtin(t)
    if t == "custom":
        return info() or builtin("pines")   # (your picture is missing, e.g. after a reinstall: Lumen's own instead)
    return None


def path(bg: dict) -> str:
    return os.path.join(BUILTIN_FOLDER if bg.get("builtin") else FOLDER, bg["file"])


def url(bg: dict) -> str:
    if bg.get("builtin"):
        return f"/_addons/{ADDON}/web/bg/{bg['file']}"
    return f"/_addons/{ADDON}/user_files/bg/{bg['file']}"


# ------------------------------------------------------------------ colours
def _analyse(img: QImage) -> dict:
    w, h = img.width(), img.height()
    small = img.scaled(48, 48, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    tot = [0.0, 0.0, 0.0]
    lum = 0.0
    vivid = []
    n = 0
    for y in range(small.height()):
        for x in range(small.width()):
            c = small.pixelColor(x, y)
            r, g, b = c.redF(), c.greenF(), c.blueF()
            tot[0] += r; tot[1] += g; tot[2] += b
            lum += 0.2126 * r + 0.7152 * g + 0.0722 * b
            hh, ll, ss = colorsys.rgb_to_hls(r, g, b)
            if ss > 0.35 and 0.25 < ll < 0.75:
                vivid.append((ss * (1 - abs(ll - 0.5)), hh, ll, ss))
            n += 1
    lum /= n
    dark = lum < 0.55
    if vivid:
        vivid.sort(reverse=True)
        top = vivid[: max(1, len(vivid) // 6)]
        # average hue on the circle
        sx = sum(math.cos(v[1] * 2 * math.pi) for v in top)
        sy = sum(math.sin(v[1] * 2 * math.pi) for v in top)
        hue = (math.atan2(sy, sx) / (2 * math.pi)) % 1
        sat = min(0.9, max(0.55, sum(v[3] for v in top) / len(top)))
    else:
        hue, sat = 0.58, 0.75  # soft blue when the picture has no strong colour
    # keep the accent readable against the glass
    light = 0.66 if dark else 0.44
    r, g, b = colorsys.hls_to_rgb(hue, light, sat)
    accent = "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255))
    avg = "#%02x%02x%02x" % tuple(int(255 * v / n) for v in tot)
    return {"dark": dark, "accent": accent, "avg": avg, "w": w, "h": h, "lum": round(lum, 3)}


_bands: dict = {}


def edge_colours(bg: dict) -> tuple[str, str]:
    """The picture's colour along the window's top and bottom (with the theme's overlay over it, as the pages show
    it), for what shows for a moment where a view hasn't drawn yet (theme.paint_window)."""
    key = (path(bg), bg.get("dark"))
    if key not in _bands:
        img = QImage(path(bg))
        if img.isNull():
            return (bg.get("avg") or "#808080",) * 2
        tiny = img.scaled(1, 12, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        ov, a0, a1 = ((0, 0, 0), .22, .34) if bg.get("dark") else ((255, 255, 255), .12, .22)   # (--l-overlay)

        def at(y: int, a: float) -> str:
            c = tiny.pixelColor(0, y)
            return "#%02x%02x%02x" % tuple(round(v * (1 - a) + o * a) for v, o in zip((c.red(), c.green(), c.blue()), ov))

        _bands[key] = (at(0, a0), at(11, a1))
    return _bands[key]


# A view's base colour: what Chromium fills a view with where it grows before the page has drawn there (the bottom bar
# getting shorter or taller between screens: a 13 px band for a frame), and what a scrollbar's gutter shows. It was
# the picture's average, a light band over the dark bottom of a picture or Focus's frost. Now it is the picture's
# colour along the view's bottom edge as the page shows it there: with the theme's overlay, or in Focus as the frost
# (blurred, saturate(130%), under its tint). lumen.css picks one by Focus (--l-base); lumen.js keeps them current.
_rows_cache: dict = {}
ROWS = 24


def _rows(bg: dict) -> list:
    """The picture's colour row by row (ROWS bands, top to bottom, each averaged across the picture)."""
    key = path(bg)
    if key not in _rows_cache:
        img = QImage(key)
        if img.isNull():
            return []
        tiny = img.scaled(1, ROWS, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        _rows_cache.clear()
        _rows_cache[key] = [(tiny.pixelColor(0, y).red(), tiny.pixelColor(0, y).green(), tiny.pixelColor(0, y).blue()) for y in range(ROWS)]
    return _rows_cache[key]


def base_colours(bg: dict, y: float, w: float, h: float, rows: list | None = None) -> tuple[str, str]:
    """(clear, frosted): the page's colour at window row y (the picture covering the window, w x h) as shown clear
    (the overlay over the picture) and in Focus (the frost: saturated, under its tint, no overlay)."""
    rows = rows if rows is not None else _rows(bg)
    if not rows:
        avg = bg.get("avg") if isinstance(bg.get("avg"), str) and bg["avg"].startswith("#") else "#808080"
        return avg, avg
    sc = max(w / max(1, bg["w"]), h / max(1, bg["h"]))
    sh = bg["h"] * sc
    f = (y - (h - sh) / 2) / max(1.0, sh)
    r, g, b = rows[min(len(rows) - 1, max(0, int(f * len(rows))))]
    dark = bool(bg.get("dark"))
    ov, a0, a1 = ((0, 0, 0), .22, .34) if dark else ((255, 255, 255), .12, .22)   # (--l-overlay, top to bottom)
    a = a0 + (a1 - a0) * min(1.0, max(0.0, y / max(1.0, h)))
    clear = tuple(round(v * (1 - a) + o * a) for v, o in zip((r, g, b), ov))
    luma = 0.213 * r + 0.715 * g + 0.072 * b   # saturate(130%), as the frost is made (_saturate)
    sat = [min(255.0, max(0.0, luma + (v - luma) * FROST_SAT)) for v in (r, g, b)]
    tint, ta = ((14, 15, 20), .55 * .55) if dark else ((255, 255, 255), .55 * .55)   # (--l-frost-tint: --l-bg at 55%)
    frosted = tuple(round(v * (1 - ta) + t * ta) for v, t in zip(sat, tint))
    return "#%02x%02x%02x" % clear, "#%02x%02x%02x" % frosted


def view_base(bg: dict, context_name: str | None) -> tuple[str, str]:
    """base_colours() along the bottom edge of the view a page is in (where it grows when the bars change height)."""
    w, h = frame()
    try:
        view = _view_for(context_name)
        top = offset_of(view)[1] if view is not None else 0
        y = top + (view.height() if view is not None else h) - 6
    except Exception:  # noqa: BLE001
        y = h - 6
    return base_colours(bg, min(h - 1, max(0, y)), w, h)


def tokens_css(bg: dict) -> str:
    """CSS variables for the custom theme: every surface is frosted glass."""
    a = bg["accent"]
    if bg["dark"]:
        t = {
            "--l-bg": "rgba(14,15,20,.55)", "--l-bg-2": "rgba(20,21,28,.6)",
            "--l-surface": "rgba(20,21,28,.46)", "--l-surface-solid": "rgba(24,25,33,.74)",
            "--l-surface-hover": "rgba(255,255,255,.09)", "--l-border": "rgba(255,255,255,.16)",
            "--l-text": "#ffffff", "--l-text-2": "rgba(255,255,255,.80)", "--l-text-3": "rgba(255,255,255,.60)",
            "--l-accent": a, "--l-accent-ink": "#0b0b10", "--l-accent-soft": f"color-mix(in srgb, {a} 26%, transparent)",
            "--l-new": "#7cc0ff", "--l-learn": "#ffab70", "--l-review": "#6fe08f",
            "--l-again": "#ff7a80", "--l-hard": "#ffd166", "--l-good": "#6fe08f", "--l-easy": "#7cc0ff",
            "--l-shadow": "0 1px 2px rgba(0,0,0,.3), 0 10px 30px rgba(0,0,0,.28)",
            "--l-shadow-lg": "0 2px 6px rgba(0,0,0,.4), 0 20px 50px rgba(0,0,0,.4)",
            "--l-glass-shadow": "inset 0 1px 0 rgba(255,255,255,.08), 0 1px 2px rgba(0,0,0,.3), 0 12px 32px rgba(0,0,0,.42)",
            "--l-glass-shadow-lg": "inset 0 1px 0 rgba(255,255,255,.08), 0 2px 8px rgba(0,0,0,.35), 0 32px 90px rgba(0,0,0,.5)",
            "--l-overlay": "linear-gradient(rgba(0,0,0,.22), rgba(0,0,0,.34))",
        }
    else:
        t = {
            "--l-bg": "rgba(255,255,255,.55)", "--l-bg-2": "rgba(255,255,255,.62)",
            "--l-surface": "rgba(255,255,255,.52)", "--l-surface-solid": "rgba(255,255,255,.80)",
            "--l-surface-hover": "rgba(0,0,0,.05)", "--l-border": "rgba(255,255,255,.6)",
            "--l-text": "#121318", "--l-text-2": "rgba(18,19,24,.75)", "--l-text-3": "rgba(18,19,24,.55)",
            "--l-accent": a, "--l-accent-ink": "#ffffff", "--l-accent-soft": f"color-mix(in srgb, {a} 18%, transparent)",
            "--l-new": "#0a6fd8", "--l-learn": "#c2410c", "--l-review": "#1b7a35",
            "--l-again": "#d6303b", "--l-hard": "#a76200", "--l-good": "#1b7a35", "--l-easy": "#0a6fd8",
            "--l-shadow": "0 1px 2px rgba(0,0,0,.06), 0 10px 30px rgba(0,0,0,.12)",
            "--l-shadow-lg": "0 2px 6px rgba(0,0,0,.08), 0 20px 50px rgba(0,0,0,.18)",
            "--l-overlay": "linear-gradient(rgba(255,255,255,.12), rgba(255,255,255,.22))",
        }
    decl = "".join(f"{k}:{v};" for k, v in t.items())
    scheme = "dark" if bg["dark"] else "light"
    return f'<style id="lumen-bg-tokens">{_tokens_rule(decl, scheme)}{window_rule(bg)}</style>'


def window_color(bg: dict) -> str:
    """Lumen's own windows (settings, the remotes, Pip, Take a break, Party) don't repeat the picture: several
    windows of the same picture look cluttered. They get a plain backdrop instead: a little of the picture's
    average colour in a deep near-black for a dark picture, or in a soft near-white for a light one."""
    avg = bg.get("avg") if isinstance(bg.get("avg"), str) and len(bg["avg"]) == 7 and bg["avg"].startswith("#") else "#808080"
    try:
        a = [int(avg[i:i + 2], 16) for i in (1, 3, 5)]
    except ValueError:
        a = [128, 128, 128]
    base, k = ((17, 18, 22), 0.2) if bg.get("dark") else ((242, 242, 245), 0.14)
    return "#%02x%02x%02x" % tuple(round(b * (1 - k) + x * k) for b, x in zip(base, a))


def window_rule(bg: dict) -> str:
    """The plain backdrop's tokens, for windows only (html.lumen-panel): grouped rows a step lighter than the
    backdrop in dark, white on a soft tint in light, as in system settings. The main window keeps the picture."""
    c = window_color(bg)
    if bg.get("dark"):
        t = {"--l-bg": c, "--l-bg-2": f"color-mix(in srgb, #ffffff 5%, {c})",
             "--l-surface": f"color-mix(in srgb, #ffffff 7%, {c})", "--l-surface-solid": f"color-mix(in srgb, #ffffff 10%, {c})",
             "--l-border": "rgba(255,255,255,.10)", "--l-overlay": "none",
             "--l-tint-a": f"color-mix(in srgb, {bg.get('accent', '#0a84ff')} 9%, transparent)", "--l-tint-b": "transparent"}
    else:
        t = {"--l-bg": c, "--l-bg-2": "#ffffff", "--l-surface": "#ffffff", "--l-surface-solid": "#ffffff",
             "--l-border": "rgba(0,0,0,.08)", "--l-overlay": "none",
             "--l-tint-a": f"color-mix(in srgb, {bg.get('accent', '#0a84ff')} 7%, transparent)", "--l-tint-b": "transparent"}
    decl = "".join(f"{k}:{v};" for k, v in t.items())
    return (f':root.lumen-panel[data-lumen-theme="custom"], :root.lumen-panel[data-lumen-theme="custom"] body {{{decl}}}'
            f':root.lumen-panel[data-lumen-theme="custom"] body {{background-color:{c};background-image:none;}}')


def _tokens_rule(decl: str, scheme: str) -> str:
    return f':root[data-lumen-theme="custom"], :root[data-lumen-theme="custom"] body {{{decl} color-scheme:{scheme};}}'


# ------------------------------------------------------------------ placement
# The picture belongs to the WINDOW, not to any one view: it covers the whole window from the top
# bar's top edge to the bottom bar's bottom edge, and each view (the top bar, the page, the bottom
# bar, the Explain sidebar's header) shows the slice it sits on. So opening or closing Explain,
# which only changes how wide the page is, never moves or rescales the picture; only resizing the
# window itself does, and then every view follows at once.
def _view_for(context_name: str | None):
    if not context_name:
        return None
    if context_name == "SideDock":
        from . import sidebar

        return sidebar._dock.header if sidebar._dock is not None else None
    return {"Toolbar": mw.toolbar.web, "TopToolbar": mw.toolbar.web,
            "DeckBrowser": mw.web, "Overview": mw.web, "Reviewer": mw.web}.get(
        context_name, mw.bottomWeb if "BottomBar" in context_name else None)


def _origin_y() -> int:
    return mw.toolbar.web.mapTo(mw, QPoint(0, 0)).y()


def offset_of(widget) -> tuple[int, int]:
    """Where a view's top-left corner is on the picture (left, top)."""
    try:
        p = widget.mapTo(mw, QPoint(0, 0))
        return max(0, p.x()), max(0, p.y() - _origin_y())
    except Exception:
        return 0, 0


def view_offset(context_name: str) -> tuple[int, int]:
    view = _view_for(context_name)
    return offset_of(view) if view is not None else (0, 0)


def frame() -> tuple[int, int]:
    """Width/height of the area the picture covers: the whole window, top bar to bottom bar."""
    try:
        bottom = mw.bottomWeb.mapTo(mw, QPoint(0, mw.bottomWeb.height())).y()
        return max(200, mw.width()), max(200, bottom - _origin_y())
    except Exception:
        return 1200, 800


def head(context_name: str | None) -> str:
    """Extra <head> for a page while a picture theme is on ('' otherwise)."""
    bg = active()
    if not bg:
        return ""
    data = {"url": url(bg), "iw": bg["w"], "ih": bg["h"], "frost": frost_url(bg)}
    if context_name:  # one of the main-window views: share one picture
        w, h = frame()
        left, top = view_offset(context_name)
        data.update(W=w, H=h, top=top, left=left)
        # the picture from the very first frame (lumenPlaceBg in lumen.js keeps it placed afterwards)
        sc = max(w / max(1, bg["w"]), h / max(1, bg["h"]))
        sw, sh = bg["w"] * sc, bg["h"] * sc
        x, y = (w - sw) / 2 - left, (h - sh) / 2 - top
        clear, frosted = view_base(bg, context_name)
        data["edge"] = [clear, frosted]
        first = (f"html.lumen{{--l-edge-b:{clear};--l-edge-bf:{frosted}}}"
                 "html.lumen.lumen-bgimg body{background-color:var(--l-base) !important;"
                 f"background-image:var(--l-overlay),url(\"{data['url']}\") !important;"
                 f"background-size:{w}px {h}px,{sw:.0f}px {sh:.0f}px !important;background-position:{-left}px {-top}px,{x:.0f}px {y:.0f}px !important;"
                 "background-repeat:no-repeat !important;background-attachment:fixed !important;transition:none !important}"
                 # ...and the same placement for the layers that show the picture themselves (Focus's frost, lumen.css),
                 # so a page that loads in Focus is frosted from its first frame, never the sharp picture until
                 # lumen.js has run (a blink between every two screens)
                 f"html.lumen{{--lbg-url:url(\"{data['url']}\");--lbg-size:{sw:.0f}px {sh:.0f}px;--lbg-pos:{x:.0f}px {y:.0f}px;"
                 f"--lbg-x:{x:.0f}px;--lbg-y:{y:.0f}px{_frost_vars(data['frost'])}}}")
        return (tokens_css(bg) + f"<style id=\"lumen-bg-first\">{first}</style>"
                + f"<script>document.documentElement.classList.add('lumen-bgimg');window.LUMEN_BG={json.dumps(data)};</script>")
    return tokens_css(bg) + f"<script>window.LUMEN_BG={json.dumps(data)};</script>"


def _frost_vars(frost: str) -> str:
    """The frosted picture for the frost layers (lumen.css), with no live blur, once it's made (lumen.js keeps these
    current after the first frame: lumenPlaceBg)."""
    return f';--lf-img:url("{frost}");--lf-filter:none;--lf-pad:0px' if frost else ""


def apply_live(theme: str | None = None) -> None:
    """Switch the look in place: the main window's top bar, page and bottom bar (and Explain's header) take the
    new theme and picture with a soft cross-fade, and Lumen's other open windows follow. No page is rebuilt, so
    whatever is open stays exactly as it is: the welcome tour on the home screen, or the card you're reviewing
    (its side, a typed answer, its timer). Pages built later read the theme as usual."""
    import re

    from . import sidebar
    from .theme import all_webviews, paint_canvas, paint_view
    from .util import effective_theme

    eff = effective_theme()
    bg = active()
    views = [("TopToolbar", mw.toolbar.web), (_main_ctx(), mw.web), ("BottomBar", mw.bottomWeb)]
    if sidebar._dock is not None:
        views.append(("SideDock", sidebar._dock.header))   # (its slice of the window's picture)
    seen = {id(v) for _, v in views}
    others = [v for v in all_webviews() if id(v) not in seen]
    views += [(None, v) for v in others]   # (not part of the main window: each covers itself)
    css = re.sub(r"^<style[^>]*>|</style>$", "", tokens_css(bg)) if bg else ""
    from .util import look_on

    plain = not look_on()   # (Anki's own look: Explain's header follows Anki's light or dark, with no picture)
    for name, view in views:
        if view is None:
            continue
        spec = None
        if plain and name == "SideDock":
            try:
                view.eval("window.lumenApplyBg ? lumenApplyBg(null, 'system') : window.lumenSetTheme && lumenSetTheme('system');")
            except RuntimeError:
                pass
            continue
        if bg:
            data = {"url": url(bg), "iw": bg["w"], "ih": bg["h"], "frost": frost_url(bg)}
            if name:
                w, h = frame()
                left, top = view_offset(name)
                data.update(W=w, H=h, top=top, left=left, edge=list(view_base(bg, name)))
            spec = {"css": css, "data": data}
        try:
            view.eval(f"window.lumenApplyBg ? lumenApplyBg({json.dumps(spec)}, {json.dumps(eff)})"
                      f" : window.lumenSetTheme && lumenSetTheme({json.dumps(eff)});")
        except RuntimeError:   # (a window Qt has just closed)
            continue
    paint_canvas()
    for view in others:
        paint_view(view)
    try:
        from . import popups, topbar

        popups.refresh()
        sidebar.on_theme_changed()
        if sidebar._dock is not None:   # (its painted picture, behind a site that's still loading)
            for w_ in (sidebar._dock.widget(), sidebar._dock._wait):
                w_.update()
        # while reviewing, the top bar matches the card page's own colour: read it again once the fade has settled
        QTimer.singleShot(600, topbar.match_card)
    except Exception:
        pass


def _main_ctx() -> str:
    return {"deckBrowser": "DeckBrowser", "overview": "Overview", "review": "Reviewer"}.get(mw.state, "DeckBrowser")


class _ResizeWatcher(QObject):
    """Keep the picture lined up across views as the window or any view changes size or place
    (a resize, the Explain sidebar opening or closing): placed again right away, once per batch."""

    def __init__(self) -> None:
        super().__init__(mw)
        self.t = QTimer(self)
        self.t.setSingleShot(True)
        self.t.timeout.connect(self.relayout)
        self.watched: set = set()
        self.watch(mw)
        for v in (mw.toolbar.web, mw.web, mw.bottomWeb):
            self.watch(v)

    def watch(self, widget) -> None:
        if widget is not None and id(widget) not in self.watched:
            self.watched.add(id(widget))
            widget.installEventFilter(self)

    def eventFilter(self, obj, ev) -> bool:
        if ev.type() in (QEvent.Type.Resize, QEvent.Type.Move, QEvent.Type.Show) and not self.t.isActive() \
                and (active() or _intro_on()):
            self.t.start(0)   # this event loop turn: no visible lag, one placement for a burst of events
        return False

    def relayout(self) -> None:
        w, h = frame()
        views = [mw.toolbar.web, mw.web, mw.bottomWeb]
        from . import sidebar

        if sidebar._dock is not None and sidebar._dock.isVisible():
            views.append(sidebar._dock.header)
            for w_ in (sidebar._dock.widget(), sidebar._dock._wait):   # (its painted picture follows too)
                w_.update()
        intro_on = _intro_on()
        for view in views:
            left, top = offset_of(view)
            # (the startup intro's backdrop is laid out on the window too, plain theme or picture: intro.py)
            js = f"window.lumenIntroFrame && lumenIntroFrame({w}, {h}, {top}, {left});" if intro_on else ""
            if active():
                js += f"window.lumenPlaceBg && lumenPlaceBg({w}, {h}, {top}, {left});"
            if js:
                view.eval(js)


def _intro_on() -> bool:
    try:
        from . import intro

        return intro.upcoming()
    except Exception:  # noqa: BLE001
        return False


_watcher = None


def _on_js(handled, message: str, context):
    if message == "lumen:bg:place":   # a view just loaded: place the picture with the window's real size now
        if _watcher is not None and active():
            _watcher.t.start(0)
        return (True, None)
    return handled


def setup() -> None:
    global _watcher
    _watcher = _ResizeWatcher()
    from aqt import gui_hooks

    gui_hooks.webview_did_receive_js_message.append(_on_js)
    gui_hooks.profile_did_open.append(lambda: _watcher.t.start(300))   # (the window has its size by now)
    # the frosted picture, once per picture (after that it's on disk): before the first page if Focus is on (it's quick),
    # else in a quiet moment after the startup intro
    try:
        from . import focus

        if focus.on() and active() is not None and not frost_path(active()) and make_frost():
            _hand_frost(frost_url(active()))   # (pages already built take it in place)
    except Exception:  # noqa: BLE001  (the pages blur live instead)
        pass
    frost_soon(4000)
    gui_hooks.profile_did_open.append(lambda: frost_soon(4000))


# ------------------------------------------------------------------ a light copy
def _fit(img: QImage, avg: str) -> QImage:
    """Just enough pixels to cover the biggest screen sharply (never more than MAX_SIDE on the long
    side), flattened onto its own average colour (no transparency, no animation)."""
    tw = th = 0
    for scr in QApplication.screens():
        g, r = scr.geometry(), scr.devicePixelRatio()
        tw, th = max(tw, int(g.width() * r)), max(th, int(g.height() * r))
    tw, th = tw or 1920, th or 1200
    w, h = img.width(), img.height()
    sc = min(1.0, max(tw / w, th / h), MAX_SIDE / max(w, h))
    out = QImage(max(1, round(w * sc)), max(1, round(h * sc)), QImage.Format.Format_RGB32)
    out.fill(QColor(avg))
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    p.drawImage(out.rect(), img.scaled(out.width(), out.height(), Qt.AspectRatioMode.IgnoreAspectRatio,
                                       Qt.TransformationMode.SmoothTransformation) if sc < 1 else img)
    p.end()
    return out


def _store(img: QImage, meta: dict) -> dict:
    """Save the light copy (JPEG) as the one picture in FOLDER; returns `meta` with its file and size."""
    out = _fit(img, meta["avg"])
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    out.save(buf, "JPG", 88)
    data = bytes(buf.data())
    name = hashlib.sha1(data).hexdigest()[:12] + ".jpg"
    os.makedirs(FOLDER, exist_ok=True)
    with open(os.path.join(FOLDER, name), "wb") as f:
        f.write(data)
    for old in os.listdir(FOLDER):  # keep just the current picture (and Lumen's own pictures' frost: make_frost)
        if old != name and not old.startswith("frost-"):
            try:
                os.remove(os.path.join(FOLDER, old))
            except OSError:
                pass
    return dict(meta, file=name, w=out.width(), h=out.height())


def lighten_old() -> None:
    """A picture chosen before Lumen kept a light copy (an early 1.0.0 kept it as chosen: full size, a PNG): make one
    now, once. It runs at add-on load (__init__.py), before Anki draws the first page or bar: the copy replaces the old
    file, so anything drawn before it would point at a file that's gone (no picture until a restart)."""
    try:
        bg = info()
        if not bg or (max(bg.get("w", 0), bg.get("h", 0)) <= MAX_SIDE and bg.get("file", "").endswith(".jpg")
                      and os.path.getsize(os.path.join(FOLDER, bg["file"])) < 2_000_000):
            return
        img = QImage(os.path.join(FOLDER, bg["file"]))
        if img.isNull():
            return
        set_conf(custom_bg=_store(img, bg))
    except Exception:  # noqa: BLE001  (keep the old picture rather than none, and never stop Lumen loading)
        pass


# ------------------------------------------------------------------ Focus's frost, made once as a picture
# Focus frosts the picture behind your decks, a deck's page and its cards (lumen.css: the picture blurred and a
# little more saturated, under a tint of the page colour), and the Explain bubble's bay shows the same picture.
# The pages used to blur the picture live (a CSS filter across the whole window): the costliest thing on screen,
# re-run across the window on every frame anything moved (a card sliding in, your assistant breathing, the frost
# fading in), at four times the pixels on a Retina screen. Now the frost is made here once per picture: small (a
# blur that wide leaves no detail a small picture can't hold) and smooth, kept beside your pictures, and every view
# shows its slice of it like the sharp picture, with no filter at all. (Until it's made, the pages blur live.)
FROST_SIGMA = 31.0        # px: the blur (lumen.css --lf-blur, for the pages' live blur)
FROST_SAT = 1.3           # and a little more colour: saturate(130%)
FROST_REF = (1440, 900)   # a window this size sees the same blur as the live one
FROST_VER = 2             # (a new recipe makes new files)


def _blur(img: QImage, radius: float) -> QImage:
    """A gaussian blur (Qt's own, through a graphics scene: the same in every Qt 6)."""
    from aqt.qt import QGraphicsBlurEffect, QGraphicsPixmapItem, QGraphicsScene, QPixmap

    if radius <= 0:
        return img
    sc = QGraphicsScene()
    it = QGraphicsPixmapItem(QPixmap.fromImage(img))
    fx = QGraphicsBlurEffect()
    fx.setBlurRadius(radius)
    fx.setBlurHints(QGraphicsBlurEffect.BlurHint.QualityHint)
    it.setGraphicsEffect(fx)
    sc.addItem(it)
    out = QImage(img.size(), QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    sc.render(p, QRectF(0, 0, img.width(), img.height()), QRectF(0, 0, img.width(), img.height()))
    p.end()
    return out


def _saturate(img: QImage, k: float) -> QImage:
    """CSS saturate(k) on a small RGB32 image: c' = luma + (c - luma) * k, the filter's own weights."""
    img = img.convertToFormat(QImage.Format.Format_RGB32)
    ptr = img.bits()
    ptr.setsize(img.sizeInBytes())
    buf = memoryview(ptr).cast("B")
    stride, w = img.bytesPerLine(), img.width()
    for y in range(img.height()):
        row = y * stride
        for x in range(row, row + w * 4, 4):   # (little-endian RGB32: blue, green, red, 0xff)
            b, g, r = buf[x], buf[x + 1], buf[x + 2]
            luma = 0.213 * r + 0.715 * g + 0.072 * b
            buf[x] = min(255, max(0, int(luma + (b - luma) * k + 0.5)))
            buf[x + 1] = min(255, max(0, int(luma + (g - luma) * k + 0.5)))
            buf[x + 2] = min(255, max(0, int(luma + (r - luma) * k + 0.5)))
    return img


def frost_name(bg: dict) -> str:
    try:
        st = os.stat(path(bg))
        stamp = f"{st.st_size}:{int(st.st_mtime)}"
    except OSError:
        stamp = ""
    key = f"{bg.get('file')}|{stamp}|{FROST_SIGMA}|{FROST_SAT}|{FROST_REF}|{FROST_VER}"
    return "frost-" + hashlib.sha1(key.encode()).hexdigest()[:12] + ".png"


def frost_path(bg: dict | None) -> str:
    """The frosted picture on disk, once it's made ('' until then)."""
    if not bg:
        return ""
    p = os.path.join(FOLDER, frost_name(bg))
    return p if os.path.exists(p) else ""


def frost_url(bg: dict | None) -> str:
    p = frost_path(bg)
    return f"/_addons/{ADDON}/user_files/bg/{os.path.basename(p)}" if p else ""


# The frost made this session, kept in memory as well (a few small images): the Explain bay draws from it, also when
# it can't be saved (an add-on folder you can't write to: the pages then blur live), and a frost that couldn't be
# saved isn't made again on every repaint of the bay.
_frost_mem: dict = {}    # frost_name -> QImage
_frost_unsaved: set = set()


def _remember_frost(name: str, img: QImage) -> None:
    if len(_frost_mem) >= 3 and name not in _frost_mem:
        _frost_mem.clear()
    _frost_mem[name] = img


def make_frost(bg: dict | None = None) -> str:
    """Make the frosted picture of `bg` (the one on screen by default), once; returns its path ('' if it can't be
    saved: the pages then blur live, and frost_image() still has it). About a tenth of a second, the first time a
    picture is used."""
    bg = bg or active()
    if not bg:
        return ""
    have = frost_path(bg)
    if have:
        return have
    name = frost_name(bg)
    if name in _frost_unsaved:
        return ""
    img = QImage(path(bg))
    if img.isNull():
        return ""
    w, h = img.width(), img.height()
    sigma = FROST_SIGMA / max(FROST_REF[0] / w, FROST_REF[1] / h)   # the blur in the picture's own pixels ("cover")
    f = max(1.0, sigma / 6.0)   # small, with 6px of blur left at this size: smooth when the browser scales it up
    sw, sh = max(8, round(w / f)), max(8, round(h / f))
    small = img.scaled(sw, sh, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    # the picture's own edges carried on outwards first, so the blur near them sees more picture, never a dark rim
    # (the picture often meets the window's edge)
    pad = 24
    big = QImage(sw + 2 * pad, sh + 2 * pad, QImage.Format.Format_RGB32)
    q = QPainter(big)
    q.drawImage(pad, pad, small)
    q.drawImage(QRectF(0, pad, pad, sh), small, QRectF(0, 0, 1, sh))
    q.drawImage(QRectF(pad + sw, pad, pad, sh), small, QRectF(sw - 1, 0, 1, sh))
    q.end()
    top, bottom = big.copy(0, pad, big.width(), 1), big.copy(0, pad + sh - 1, big.width(), 1)
    q = QPainter(big)
    q.drawImage(QRectF(0, 0, big.width(), pad), top)
    q.drawImage(QRectF(0, pad + sh, big.width(), pad), bottom)
    q.end()
    # Qt's blur at radius 18 spreads like a gaussian of about 6px (measured): the pages' blur, at this size
    frost = _saturate(_blur(big, 18).copy(pad, pad, sw, sh), FROST_SAT)
    _remember_frost(name, frost)
    out = os.path.join(FOLDER, name)
    try:
        os.makedirs(FOLDER, exist_ok=True)
        if not frost.save(out + ".tmp", "PNG"):
            _frost_unsaved.add(name)
            return ""
        os.replace(out + ".tmp", out)
    except OSError:
        _frost_unsaved.add(name)
        return ""
    keep = {name} | {frost_name(b) for b in [builtin(k) for k in BUILTIN] + [info()] if b}
    for old in os.listdir(FOLDER):   # (the frost of a picture you no longer have)
        if old.startswith("frost-") and old not in keep:
            try:
                os.remove(os.path.join(FOLDER, old))
            except OSError:
                pass
    return out


def frost_image(bg: dict | None = None):
    """The frosted picture of `bg` as an image (the Explain bay draws it): from memory, else its file, else made
    now. None only when the picture itself can't be read."""
    bg = bg or active()
    if not bg:
        return None
    name = frost_name(bg)
    img = _frost_mem.get(name)
    if img is None:
        made = make_frost(bg)
        img = _frost_mem.get(name)   # (made just now, saved or not)
        if img is None and made:
            img = QImage(made)
            if img.isNull():
                return None
            _remember_frost(name, img)
    return img


_frost_job = {"timer": None}


def frost_soon(ms: int = 400) -> None:
    """Make the frost of the picture on screen in a quiet moment (never while the startup intro plays)."""
    if active() is None or frost_path(active()):
        return
    t = _frost_job["timer"]
    if t is None:
        t = _frost_job["timer"] = QTimer(mw)
        t.setSingleShot(True)
        t.timeout.connect(_frost_quietly)
    t.start(ms)


def _frost_quietly() -> None:
    try:
        from . import intro

        if intro.running():
            frost_soon(1500)
            return
    except Exception:  # noqa: BLE001
        pass
    frost_now()


def frost_now() -> None:
    """The frost of the picture on screen, now if it isn't made yet (Focus turning on), handed to the open views."""
    bg = active()
    if bg is None or frost_path(bg) or not make_frost(bg):
        return
    _hand_frost(frost_url(bg))


def _hand_frost(url: str) -> None:
    """The pages and the bars take a newly made frost in place (lumenFrostReady); the Explain bubble's bay draws it
    on its next paint."""
    from . import sidebar

    views = [mw.toolbar.web, mw.web, mw.bottomWeb] + ([sidebar._dock.header] if sidebar._dock is not None else [])
    for view in views:
        try:
            view.eval(f"window.lumenFrostReady && lumenFrostReady({json.dumps(url)});")
        except Exception:  # noqa: BLE001  (a view being rebuilt reads it when it loads)
            pass


# ------------------------------------------------------------------ actions
def choose(parent=None) -> bool:
    path, _ = QFileDialog.getOpenFileName(parent or mw, "Choose your picture", "", "Images (*.png *.jpg *.jpeg *.webp *.gif *.bmp)")
    if not path:
        return False
    return use_image(path)


def use_image(path: str, reload: bool = True) -> bool:
    from aqt.utils import showWarning

    try:
        img = QImage(path)
        if img.isNull():
            raise ValueError("Couldn't read that image.")
        meta = _store(img, _analyse(img))
    except Exception as e:  # noqa: BLE001
        showWarning(str(e))
        return False
    set_conf(custom_bg=meta, theme="custom")
    if reload:
        reload_all()
    return True


def remove() -> None:
    set_conf(custom_bg=None, **({"theme": "pines"} if conf_get("theme") == "custom" else {}))
    shutil.rmtree(FOLDER, ignore_errors=True)
    reload_all()


def reload_all() -> None:
    """A new theme or picture: every open view takes it in place (apply_live). Rebuilding the pages instead
    (mw.reset) left the card page and the bottom bar in the old look while you review, since the reviewer only
    swaps the card and never rebuilds its page, sent an answer you were reading back to its question, and did
    nothing at all while another window (Profile) had the focus. The home screen is built fresh next time."""
    from . import browser_skin, focus, home, pages, pipwin

    home.reload_fully()
    apply_live()
    frost_soon()
    browser_skin.refresh_open_browser()
    pages.refresh()
    pipwin.refresh_buttons()
    focus.refresh_bar()   # (the Focus tip mentions the picture only while there is one)
