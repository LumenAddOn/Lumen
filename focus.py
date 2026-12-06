"""Focus: your assistant stays quiet and no games pop up when you finish a deck.

One switch, saved as focus_mode (off by default), with three ways to flip it that always agree: the Focus button
at the top left of the top bar (right of Remote; in the More menu as a checkable item when the bar is short of
room), Tools > Lumen > Focus mode, and Focus mode in the Cmd+K bar. (A change in Tools > Add-ons > Config shows
everywhere at once too.)

While it's on:
  • your assistant never starts talking or reacting on its own: no lines every N cards, no streak or milestone
    chatter, no cheering, quips or yawns, no notes about your session (moments.py, and web/mascot.js for what
    the page does by itself). It stays on screen, still, and answers when you open the chat or ask it something;
    Explain works as always.
  • Lumen opens without the boot intro (your assistant is simply in its seat), when Focus was on at launch.
  • finishing a deck shows the quiet "all caught up" page: no celebration, no games (celebrate.py). Games stays
    one click away on the home screen and in Tools > Lumen whenever you want one.
Everything else (studying, remotes, the press bubble, Explain, the progress bar, Party mode) is unchanged.
What Focus holds back is dropped, never saved up: turning it off brings back the usual behaviour from the next
card, with nothing from the quiet stretch bursting out at once.
"""

from __future__ import annotations

import json
import time

from aqt import gui_hooks, mw
from aqt.qt import QTimer

from .util import conf_get, set_conf

KEY = "focus_mode"
_menu_action = None   # Tools > Lumen > Focus mode (kept in step with the other ways in)
_seen = {"on": False}   # what the pages, the bar and the menu were last told


def on() -> bool:
    """Is Focus on? The one place everything that would speak up unprompted, or pop up a game, asks."""
    return conf_get(KEY, False) is True


def buddy_name() -> str:
    try:
        from .theme import assistant_info

        return assistant_info().get("name") or "Your assistant"
    except Exception:  # noqa: BLE001
        return "Your assistant"


def _picture_on_screen() -> bool:
    """Lumen's look is on with a picture behind your decks: the only time Focus has anything to frost (with Anki's own
    look, Anki's screens show no picture)."""
    try:
        from . import background
        from .util import look_on

        return look_on() and background.active() is not None
    except Exception:  # noqa: BLE001
        return False


def _soft() -> str:
    """The frost only shows with a picture, so only then does the tip mention it."""
    try:
        return ", and the picture behind your decks goes soft" if _picture_on_screen() else ""
    except Exception:  # noqa: BLE001
        return ""


def toast_text(value: bool) -> str:
    return f"Focus on: {buddy_name()} stays quiet, no games at the finish{_soft()}" if value else "Focus off"


def state(value: bool | None = None) -> dict:
    """What the top bar's button says, off or on (its tooltip; its name is always "Focus", aria-pressed says which)."""
    value = on() if value is None else bool(value)
    name = buddy_name()
    if value:
        soft = ", and the picture behind your decks is soft" if _soft() else ""
        return {"on": True, "tip": f"Focus is on: {name} stays quiet and no games pop up when you finish{soft}. Click to turn it off"}
    return {"on": False, "tip": f"Focus: {name} stays quiet and no games pop up when you finish a deck{_soft()}"}


# the page side: window.LUMEN_FOCUS, read by web/mascot.js, and html.lumen-focus, which softens the picture behind
# the card into frosted glass (lumen.css) (both set before the page's scripts run, and live)
_FLAG_JS = "window.LUMEN_FOCUS=%s;document.documentElement.classList.toggle('lumen-focus',window.LUMEN_FOCUS);"


def _views() -> list:
    try:
        from .theme import all_webviews

        return [w for w in all_webviews() if w is not None]
    except Exception:  # noqa: BLE001  (early in startup: the main window's views are enough)
        return [w for w in (getattr(mw, "web", None), getattr(getattr(mw, "toolbar", None), "web", None)) if w is not None]


# the top bar's button follows (topbar.js moves the moon on its spring; without it, the button simply changes)
_BAR_JS = ("(function(s){if(window.lumenBar&&lumenBar.focus)return lumenBar.focus(s);"
           "var b=document.querySelector('.lumen-tray-btn.focus');if(!b)return;"
           "b.classList.toggle('lit',s.on);b.setAttribute('aria-pressed',s.on?'true':'false');b.title=s.tip;})(%s);")


# turning Focus off on your decks, a deck's page or its cards: the frost clears gently (lumen.css)
_CLEAR_JS = ("(function(r){if(!r.classList.contains('lumen-bgimg'))return;r.classList.add('lumen-frost-out');"
             "setTimeout(function(){r.classList.remove('lumen-frost-out')},1400);})(document.documentElement);")


# The frost comes and goes in every view of the window from the same moment (t0, wall time: lumen.js lumenFrostAt), so
# the window stays one pane of glass the whole way, the bars and the page together. Turning on, each of the main
# window's views gets ready first (lumenFrostPrep: the frosted picture decoded and its layer drawn once, out of sight):
# a big page's first frame of it can take a while where a bar's is quick, and the bars were frosted before the page
# had begun. They all start once all three have said so, or after PREP_MS.
PREP_MS = 300
LEAD_MS = 40   # (time for the word to reach every view before the moment it names)
_prep = {"n": 0, "want": 0, "got": 0, "value": False, "gone": 0}


def _main_views() -> list:
    return [v for v in (getattr(getattr(mw, "toolbar", None), "web", None), getattr(mw, "web", None),
                        getattr(mw, "bottomWeb", None)) if v is not None]


def _push(value: bool) -> None:
    was = _seen["on"]
    _seen["on"] = value
    pic = False
    if value:
        try:   # the frosted picture, if it isn't made yet (once per picture: background.py)
            from . import background

            pic = _picture_on_screen()
            if pic:
                background.frost_now()
        except Exception:  # noqa: BLE001  (the pages blur live instead)
            pass
    _prep["n"] += 1
    n = _prep["n"]
    _prep.update(value=value, got=0, want=0)
    if was != value and _veil_start(value, n):   # your decks and a deck's page: one picture of the window, faded away
        _prep["gone"] = n
    elif value and pic:
        views = _main_views()
        _prep["want"] = len(views)
        for web in views:
            try:
                web.eval(f"window.lumenFrostPrep?lumenFrostPrep({n}):(window.pycmd&&pycmd('lumen:focus:ready:{n}'));")
            except Exception:  # noqa: BLE001
                _prep["want"] -= 1
        QTimer.singleShot(PREP_MS, lambda: _go(n))
    if _prep["want"] <= 0 and _prep["gone"] != n:
        _go(n)
    try:   # (the button answers at once; the frost follows, with every view together)
        mw.toolbar.web.eval(_BAR_JS % json.dumps(state(value)))
    except Exception:  # noqa: BLE001
        pass
    sync_menu()


def _go(n: int) -> None:
    """Every view frosts or clears from the same moment."""
    if n != _prep["n"] or _prep["gone"] == n:
        return
    _prep["gone"] = n
    value = _prep["value"]
    t0 = int(time.time() * 1000) + LEAD_MS
    # (a page that loaded already frosted, lumen-frost-keep, frosts in and out like any other once you flip Focus on it)
    js = _FLAG_JS % ("true" if value else "false") + "document.documentElement.classList.remove('lumen-frost-keep');"
    if not value and getattr(mw, "state", "") in ("deckBrowser", "overview", "review"):
        js += _CLEAR_JS
    js += f"window.lumenFrostAt&&lumenFrostAt({t0});"   # (after the classes: it pins the fades they start)
    for web in _views():
        try:
            web.eval(js)
        except Exception:  # noqa: BLE001  (a view being rebuilt reads the flag when it loads)
            pass
    try:
        from . import sidebar

        sidebar.on_frost_changed()   # (the Explain bubble's bay frosts with the pages)
    except Exception:  # noqa: BLE001
        pass


# Your decks and a deck's page carry a dozen frosted-glass panels, and each one blurs what's behind it again on every
# frame while the picture frosts under them: the fade came in a few frames at a time. So there the page and the bottom
# bar are pictured once (one picture), go to Focus's new look at once underneath (their own fades off: lumen.css
# lumen-frost-now), and the picture dissolves away over them: a few cheap frames of one image. The top bar, light,
# fades by itself from the same moment (lumenFrostAt), so its Focus button answers your click at once. (The card
# screen frosts as itself: it's light too.)
FADE_MS = 480   # (lumen.css --lf-in)
SHOWN_MS = 900   # (the most the picture waits for the views to have drawn their new look: the frosted picture
# can take a moment to load the first time; the views say so long before this anywhere but a slow machine)
_VEIL_JS = ("(function(on,n){var r=document.documentElement,b=window.LUMEN_BG,u=on&&b&&(b.frost||b.url);"
            "var say=function(){if(say.done)return;say.done=1;(window.lumenCmd||function(m){window.pycmd&&pycmd(m)})('lumen:focus:shown:'+n)};"
            "var go=function(){r.classList.add('lumen-frost-now');r.classList.remove('lumen-frost-warm','lumen-frost-out');"
            "window.LUMEN_FOCUS=on;r.classList.toggle('lumen-focus',on);r.classList.toggle('lumen-frost-keep',on);"
            "requestAnimationFrame(function(){requestAnimationFrame(say)});setTimeout(say,250)};"
            "if(u&&window.Image){var im=new Image();im.src=u;(im.decode?im.decode():Promise.resolve()).then(go,go)}else go()})(%s,%d);")
_veil = {"w": None, "n": 0, "acks": 0, "fading": False, "timer": None, "clock": None, "poke": None, "ms": FADE_MS,
         "value": False, "told": True, "sig0": None, "looks": 0}
LOOK_MS = 40   # (once they say so, how often what Qt shows of the page is looked at, until it shows the new look)
LOOKS = 12   # (and the most looks: then it goes anyway)


def _veil_views() -> list:
    """The views under the picture: the page and the bottom bar."""
    return [v for v in (getattr(mw, "web", None), getattr(mw, "bottomWeb", None)) if v is not None]


def _veil_ok() -> bool:
    if getattr(mw, "state", "") not in ("deckBrowser", "overview"):
        return False
    if not _picture_on_screen():   # (no picture, or Anki's own look: nothing frosts, and the page doesn't change)
        return False
    views = _veil_views()
    try:
        return len(views) == 2 and all(v.isVisible() for v in views) and mw.isVisible()
    except Exception:  # noqa: BLE001
        return False


def _veil_compose():
    """The page and the bottom bar as one picture: (image, top, width, height), or None."""
    from aqt.qt import QImage, QPainter, QPoint, QRect, QRectF

    views = [v for v in _veil_views() if v.isVisible() and v.width() > 50 and v.height() > 0]
    if mw.web not in views:
        return None
    tops = [v.mapTo(mw, QPoint(0, 0)).y() for v in views]
    top = min(tops)
    bottom = max(t + v.height() for t, v in zip(tops, views))
    keep = min(v.width() for v in views)
    dpr = max(1.0, mw.web.devicePixelRatioF())
    img = QImage(int(keep * dpr), int((bottom - top) * dpr), QImage.Format.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(dpr)
    img.fill(0)
    p = QPainter(img)
    try:
        for t, v in zip(tops, views):
            g = v.grab(QRect(0, 0, keep, v.height())).toImage()
            if not g.isNull():
                p.drawImage(QRectF(0, t - top, keep, v.height()), g, QRectF(g.rect()))
                if v is mw.web:
                    _veil["sig0"] = _page_sig(g)
    finally:
        p.end()
    return img, top, keep, bottom - top


def _page_sig(img) -> list:
    try:
        from .sidebar import _pic_sig

        return _pic_sig(img)
    except Exception:  # noqa: BLE001
        return []


def _veil_widget():
    if _veil["w"] is not None:
        return _veil["w"]
    from aqt.qt import QEvent, QObject, QPainter, QRectF, Qt, QWidget

    class _Veil(QWidget):
        def __init__(self) -> None:
            super().__init__(mw)
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self.img, self.op = None, 1.0
            self.hide()

        def paintEvent(self, _ev) -> None:
            if self.img is None or self.op <= 0.0:
                return
            p = QPainter(self)
            try:
                p.setOpacity(self.op)
                p.drawImage(QRectF(0, 0, self.width(), self.height()), self.img, QRectF(self.img.rect()))
            finally:
                p.end()

    class _Poke(QObject):   # (a key, a click, a scroll or a new window size: the picture goes at once)
        def eventFilter(self, obj, ev) -> bool:
            t = ev.type()
            if t in (QEvent.Type.KeyPress, QEvent.Type.MouseButtonPress, QEvent.Type.Wheel) \
                    or (obj is mw and t == QEvent.Type.Resize):
                _veil_end()
            return False

    _veil["w"], _veil["poke"] = _Veil(), _Poke()
    try:
        mw.web.loadStarted.connect(lambda: _veil_end())   # (a new page: the picture means nothing now)
    except Exception:  # noqa: BLE001
        pass
    return _veil["w"]


def _veil_start(value: bool, n: int) -> bool:
    """Picture the window, show the new look under it, then dissolve the picture. False: not here (the usual fade)."""
    if not _veil_ok():
        return False
    try:
        from aqt.qt import QApplication, QPoint, QRect, QSize

        _veil_end()
        shot = _veil_compose()
        if shot is None:
            return False
        img, top, w, h = shot
        v = _veil_widget()
        v.img, v.op = img, 1.0
        v.setGeometry(QRect(QPoint(0, top), QSize(w, h)))
        v.show()
        try:
            from . import sidebar

            dock = sidebar._dock
            if dock is not None and dock.isVisible():
                v.stackUnder(dock)   # (under Explain's bubble: its bay frosts by itself)
            else:
                v.raise_()
        except Exception:  # noqa: BLE001
            v.raise_()
        _veil.update(n=n, acks=0, fading=False, value=value, told=False, looks=0)
        QApplication.instance().installEventFilter(_veil["poke"])
    except Exception:  # noqa: BLE001  (the usual fade then)
        _veil_end()
        return False
    js = _VEIL_JS % ("true" if value else "false", n)
    flag = _FLAG_JS % ("true" if value else "false") + "document.documentElement.classList.remove('lumen-frost-keep');"
    under, bar = _veil_views(), getattr(getattr(mw, "toolbar", None), "web", None)
    for web in _views():
        if web is bar:
            continue   # (the top bar: as the picture starts to go, _veil_fade)
        try:
            web.eval(js if web in under else flag)
        except Exception:  # noqa: BLE001
            pass
    QTimer.singleShot(SHOWN_MS, lambda: _veil_fade(n))
    return True


def _veil_shown(n: int) -> None:
    if n != _veil["n"]:
        return
    _veil["acks"] += 1
    if _veil["acks"] >= len(_veil_views()):
        _veil_look(n)


def _veil_look(n: int) -> None:
    """The views say they've drawn their new look; has what Qt shows of the page caught up? (A page this heavy can
    take a while to draw its first frosted frame, and a dissolve under way meanwhile showed as a jump.)"""
    if n != _veil["n"] or _veil["fading"]:
        return
    _veil["looks"] += 1
    changed = True
    try:
        from aqt.qt import QRect

        from .sidebar import _sig_same

        if _veil["sig0"] and _veil["looks"] < LOOKS:
            g = mw.web.grab(QRect(0, 0, mw.web.width(), mw.web.height())).toImage()
            changed = not _sig_same(_page_sig(g), _veil["sig0"], 0.6)
    except Exception:  # noqa: BLE001
        changed = True
    if changed:
        _veil_fade(n)
    else:
        QTimer.singleShot(LOOK_MS, lambda: _veil_look(n))


def _veil_fade(n: int) -> None:
    if n != _veil["n"] or _veil["fading"] or _veil["w"] is None or not _veil["w"].isVisible():
        return
    from aqt.qt import QElapsedTimer

    _veil["fading"] = True
    try:
        from .theme import MOTION
        from .util import conf_get as _cg

        _veil["ms"] = max(1.0, FADE_MS * MOTION.get(_cg("motion", "relaxed"), 1.0))
    except Exception:  # noqa: BLE001
        _veil["ms"] = FADE_MS
    _veil["clock"] = QElapsedTimer()
    _veil["clock"].start()
    _veil_tell_bar()
    if _veil["timer"] is None:
        _veil["timer"] = QTimer(mw)
        _veil["timer"].timeout.connect(_veil_step)
    _veil["timer"].start(16)
    try:
        from . import sidebar

        sidebar.on_frost_changed()   # (the Explain bubble's bay frosts with the window, from now)
    except Exception:  # noqa: BLE001
        pass


def _veil_tell_bar() -> None:
    """The top bar takes Focus's new look from now (its own light fade, pinned to this moment)."""
    if _veil["told"]:
        return
    _veil["told"] = True
    value = _veil["value"]
    js = _FLAG_JS % ("true" if value else "false") + "document.documentElement.classList.remove('lumen-frost-keep');"
    if not value:
        js += _CLEAR_JS
    try:
        mw.toolbar.web.eval(js + f"window.lumenFrostAt&&lumenFrostAt({int(time.time() * 1000)});")
    except Exception:  # noqa: BLE001
        pass


def _veil_step() -> None:
    w, c = _veil["w"], _veil["clock"]
    if w is None or c is None:
        return _veil_end()
    t = min(1.0, c.elapsed() / _veil["ms"])
    if t >= 1.0:
        return _veil_end()
    w.op = 1.0 - t * t * (3.0 - 2.0 * t)
    w.update()


def _veil_end() -> None:
    w = _veil["w"]
    if _veil["timer"] is not None:
        _veil["timer"].stop()
    was = w is not None and w.isVisible()
    _veil_tell_bar()   # (ended before it began to go: the top bar still hears)
    _veil["fading"] = False
    _veil["n"] = -1 if was else _veil["n"]
    if w is not None:
        try:
            w.img = None
            w.hide()
        except RuntimeError:
            pass
    try:
        from aqt.qt import QApplication

        if _veil["poke"] is not None:
            QApplication.instance().removeEventFilter(_veil["poke"])
    except Exception:  # noqa: BLE001
        pass
    if was:   # (the views' own fades back for next time; their look is final already)
        for web in _veil_views():
            try:
                web.eval("document.documentElement.classList.remove('lumen-frost-now');")
            except Exception:  # noqa: BLE001
                pass


def _ready(n: int) -> None:
    if n != _prep["n"]:
        return
    _prep["got"] += 1
    if _prep["got"] >= _prep["want"]:
        _go(n)


def refresh_bar() -> None:
    """A new theme or picture (background.reload_all): the bar's tip mentions the picture only while there is one."""
    try:
        mw.toolbar.web.eval(_BAR_JS % json.dumps(state()))
    except Exception:  # noqa: BLE001  (no bar yet: it reads state() when it's drawn)
        pass


def sync_menu() -> None:
    a = _menu_action
    if a is None:
        return
    try:
        a.blockSignals(True)
        a.setChecked(on())
        a.blockSignals(False)
    except RuntimeError:   # (Qt already deleted it)
        pass


def _apply(value: bool) -> None:
    """Act on the new state: a finish under way keeps its celebration but opens no games now (a game you
    picked yourself still opens), and every page, the bar and the menu show it."""
    if value:
        try:
            from . import celebrate

            celebrate.hold_finish_games()
        except Exception:  # noqa: BLE001
            pass
    _push(value)


def set_on(value: bool, source: str = "", toast: bool = True) -> bool:
    """Turn Focus on or off from anywhere: saved, shown everywhere at once, and a short frosted note."""
    value = bool(value)
    if value != on():
        set_conf(**{KEY: value})
    _apply(value)
    if toast:
        try:
            from aqt.utils import tooltip

            text = toast_text(value)
            tooltip(text, period=max(2600, 600 + 250 * len(text.split())), parent=mw)   # (long enough to read: four words a second)
        except Exception:  # noqa: BLE001
            pass
    return value


def toggle(source: str = "") -> bool:
    return set_on(not on(), source)


def add_menu(menu) -> None:
    """Tools > Lumen > Focus mode, checkable."""
    global _menu_action
    from aqt.qt import QAction

    a = QAction("Focus mode", mw, checkable=True)
    a.setChecked(on())
    a.setToolTip("Your assistant stays quiet and no games pop up when you finish a deck")
    a.toggled.connect(lambda v: set_on(bool(v), "menu"))
    menu.addAction(a)
    menu.aboutToShow.connect(sync_menu)
    _menu_action = a


def _ours(context) -> bool:
    """Lumen's pages: the main window's three views and Lumen's own windows. Not Anki's editors (Add, Browse) or other
    add-ons' pages: they don't read the flag, and Anki 26 runs its editors under a content security policy that
    refuses an inline script (an error in the log every time one opened with Focus on)."""
    if context is None:
        return False
    try:
        from .theme import _ctx_class

        if _ctx_class(context):
            return True
    except Exception:  # noqa: BLE001
        pass
    pkg = __name__.rsplit(".", 1)[0]
    mod = type(context).__module__ or ""
    return mod == pkg or mod.startswith(pkg + ".")


def _on_set_content(web_content, context) -> None:
    if on() and _ours(context):   # (off is the page's default: nothing to add)
        web_content.head += "<script>" + _FLAG_JS % "true" + "</script>"


def _from_bar(context) -> bool:
    try:
        from aqt.toolbar import Toolbar, TopToolbar

        return isinstance(context, (Toolbar, TopToolbar))
    except ImportError:
        return type(context).__name__ in ("Toolbar", "TopToolbar")


def on_js(handled, message: str, context):
    if message.startswith("lumen:focus:shown:"):
        tail = message[len("lumen:focus:shown:"):]
        if tail.isdigit():
            _veil_shown(int(tail))
        return (True, None)
    if message.startswith("lumen:focus:ready:"):
        tail = message[len("lumen:focus:ready:"):]
        if tail.isdigit():
            _ready(int(tail))
        return (True, None)
    if message == "lumen:bar:focus" or message.startswith("lumen:bar:focus:"):
        if _from_bar(context):   # (only the top bar's own button)
            want = message[len("lumen:bar:focus:"):] if message.startswith("lumen:bar:focus:") else ""
            set_on(want == "1", "bar") if want in ("0", "1") else toggle("bar")
        return (True, None)
    return handled


def _watch_config_editor() -> None:
    """Tools > Add-ons > Config: a focus_mode changed there shows everywhere at once too, like the button.
    (Anki keeps one config action per add-on; util's is kept and runs first.)"""
    try:
        from . import util

        am = mw.addonManager
        prev = am.configUpdatedAction(am.addonFromModule(__name__)) or util._config_edited
    except Exception:  # noqa: BLE001
        return
    _seen["on"] = on()

    def edited(new) -> None:
        prev(new)
        now = on()
        if now != _seen["on"]:
            _apply(now)

    try:
        am.setConfigUpdatedAction(__name__, edited)
    except Exception:  # noqa: BLE001
        pass


def setup() -> None:
    gui_hooks.webview_did_receive_js_message.append(on_js)
    gui_hooks.webview_will_set_content.append(_on_set_content)
    _watch_config_editor()
