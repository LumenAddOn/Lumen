"""Boot intro: the first time the home screen appears after Anki starts, your
study assistant forms out of light across the whole window and then glides to its
seat as the home screen rises in. Plays once per launch (config `boot_intro`)."""

from __future__ import annotations

import time

from aqt import gui_hooks, mw

from .util import conf, script_json, WEB

# (Focus mode doesn't skip it: Focus keeps your assistant quiet and the games away, and the intro says nothing.
# Skipping it left the window bare at launch: a flat frame, your assistant alone in a dark corner, then home.)
_s = {"played": False, "started": 0.0, "revealed": False, "deferred": False}
CURTAIN = "#06070d"

# (the bars' base colour stays the curtain's until it lifts, for the same reason as the home page's: see head())
_BASE_CSS = f"html:not(.lumen-intro-lift){{background-color:{CURTAIN}!important}}"
_COVER_CSS = (f"<style>html::after{{content:'';position:fixed;inset:0;z-index:2147483647;background:{CURTAIN};"
              "transition:opacity .5s cubic-bezier(.4,0,.2,1);pointer-events:none}"
              "html.lumen-intro-lift::after{opacity:0}html.lumen-ibd-on::after{opacity:0;transition:none}" + _BASE_CSS + "</style>")

# The intro's backdrop (its picture arriving out of the dark under a soft vignette, or the plain glow) is drawn the
# same way by all three of the window's views: the home page under the show, and the top and bottom bars over their
# own slice. Everything is laid out on the window (--lfx/--lfy: the window's corner in this view, --lfw/--lfh: its
# size; lumenIntroFrame keeps them current as the window settles), and every view runs the same animation from the
# same moment (the page's clock, passed on in wall time), so the window is one scene: no band where the bars meet the
# page. The picture layer reaches 64px past the view so its blur never fades at the view's edge.
PAD = 64
_IBD_CSS = (
    ".lumen-ibd{position:fixed;inset:0;pointer-events:none;overflow:hidden;background:" + CURTAIN + "}"
    ".lumen-ibd.ibd-plain{background:radial-gradient(calc(var(--lfw,100vw)*1.2) calc(var(--lfh,100vh)*.9) at "
    "calc(var(--lfx,0px) + var(--lfw,100vw)*.5) calc(var(--lfy,0px) + var(--lfh,100vh)*.45),#10132a 0%,#07080f 55%,#030308 100%)}"
    f".lumen-ibd-pic{{position:absolute;inset:-{PAD}px;opacity:0;background-repeat:no-repeat;background-image:var(--lbg-url);"
    f"background-size:var(--lbg-size);background-position:calc(var(--lbg-x,0px) + {PAD}px) calc(var(--lbg-y,0px) + {PAD}px);"
    f"transform-origin:calc(var(--lfx,0px) + var(--lfw,100vw)*.5 + {PAD}px) calc(var(--lfy,0px) + var(--lfh,100vh)*.45 + {PAD}px);"
    "will-change:transform,filter,opacity}"
    ".lumen-ibd-shade{position:absolute;inset:0;background:radial-gradient(calc(var(--lfw,100vw)*1.2) calc(var(--lfh,100vh)*.9) at "
    "calc(var(--lfx,0px) + var(--lfw,100vw)*.5) calc(var(--lfy,0px) + var(--lfh,100vh)*.45),"
    "rgba(10,12,28,.62) 0%,rgba(4,5,10,.78) 60%,rgba(2,2,6,.9) 100%)}")
# (the picture's arrival and the dissolve at the end, both started from a moment in wall time: a view that hears of it
# a few frames late starts that far in, so every view shows the same frame)
_IBD_JS = (
    "window.lumenIntroFrame=function(W,H,top,left){var s=document.documentElement.style;"
    "s.setProperty('--lfx',(-left)+'px');s.setProperty('--lfy',(-top)+'px');s.setProperty('--lfw',W+'px');s.setProperty('--lfh',H+'px')};"
    "window.lumenIntroPic=function(pic,shade,t0,dur){var d=-Math.max(0,Date.now()-t0);"
    "pic.animate([{opacity:0,filter:'blur(18px) brightness(.7)',transform:'scale(1.08)'},"
    "{opacity:1,filter:'blur(10px) brightness(.8)',transform:'scale(1.05)',offset:.25},"
    "{opacity:1,filter:'blur(0px) brightness(1)',transform:'none'}],{duration:dur,delay:d,easing:'cubic-bezier(.25,.6,.25,1)',fill:'forwards'});"
    "shade.animate([{opacity:1},{opacity:.62}],{duration:dur,delay:d,easing:'ease-out',fill:'forwards'})};"
    "window.lumenIntroFade=function(el,t0,dur,done){var a=el.animate([{opacity:1},{opacity:0}],"
    "{duration:dur,delay:-Math.max(0,Date.now()-t0),easing:'cubic-bezier(.4,0,.2,1)',fill:'forwards'});if(done)a.onfinish=done};")
# the bars' side: the backdrop over the bar (once the page shows the show), and its dissolve (as the page's goes)
_BARS_JS = (
    "window.lumenIntroBars={el:null,"
    "pic:function(t0,dur,pic){var r=document.documentElement;if(this.el||r.classList.contains('lumen-intro-lift'))return;"
    "var el=document.createElement('div');el.className='lumen-ibd'+(pic?'':' ibd-plain');el.style.zIndex='2147483647';"
    "if(pic){var p=document.createElement('div'),h=document.createElement('div');p.className='lumen-ibd-pic';h.className='lumen-ibd-shade';"
    "el.append(p,h);lumenIntroPic(p,h,t0,dur)}"
    "r.appendChild(el);this.el=el;r.classList.add('lumen-ibd-on')},"
    "lift:function(t0,dur){var r=document.documentElement,el=this.el;if(this.going||r.classList.contains('lumen-intro-lift'))return;this.going=1;"
    "if(!el){r.classList.add('lumen-intro-lift');return}"
    "lumenIntroFade(el,t0,dur,function(){el.remove();r.classList.add('lumen-intro-lift')})}};")


def frame_vars(view) -> str:
    """The window's rect in this view (for the backdrop), as it is now."""
    try:
        from . import background

        w, h = background.frame()
        left, top = background.offset_of(view)
        return f":root{{--lfx:{-left}px;--lfy:{-top}px;--lfw:{w}px;--lfh:{h}px}}"
    except Exception:  # noqa: BLE001
        return ""


def enabled() -> bool:
    c = conf()
    return bool(c.get("boot_intro", True)) and bool(c.get("restyle_ui", True))


def pending() -> bool:
    """Should the home page being built now play the intro? Once per launch;
    if Anki redraws the home screen right as it starts, the intro just restarts."""
    if _s["played"] or not enabled():
        return False
    return not _s["started"]   # the first home page only; redraws while it plays are held back


def head() -> str:
    """For the home page: the curtain is up before first paint, and the intro's settings."""
    from .theme import assistant_info

    _s["started"] = _s["started"] or time.time()   # known here, not from the page (its first message can be dropped)
    data = assistant_info()
    # The curtain the home screen waits behind while the intro plays. With a picture theme it's the same darkened
    # picture as the intro (never a flash of flat dark at the hand-off), and it dissolves rather than vanishing.
    bg = f"linear-gradient(rgba(4,5,10,.62),rgba(4,5,10,.62)),var(--lbg-url,none) var(--lbg-pos,center)/var(--lbg-size,cover) no-repeat,{CURTAIN}" if _picture() else CURTAIN
    # The curtain is the page's body::before, which is also the scroll edge under the top bar (lumen.css): a short
    # strip that is see-through at the top of the page. That rule is the more specific one, so this one has to be
    # more specific still, and undo the strip's height, mask and scroll-linked fade, or the curtain shrank to an 18px
    # strip you couldn't see and the half-built home page flashed through before the intro covered it. Held while
    # the intro plays (lumen-intro-hold), dissolving once it lets go (lumen-intro-out, intro.js), then the edge again.
    # Until the intro is on screen the curtain is plain dark, like the intro's own first moments (the darkened picture
    # showed for a frame, then the intro covered it darker); the picture goes in behind the intro (lumen-intro-pic,
    # intro.js), ready for the hand-off at the end.
    c = "html.lumen.lumen-page.lumen-intro-hold body::before,html.lumen.lumen-page.lumen-intro-out body::before,html.lumen-intro-hold body::before"
    pic = ("html.lumen.lumen-page.lumen-intro-pic.lumen-intro-hold body::before,"
           f"html.lumen.lumen-page.lumen-intro-pic.lumen-intro-out body::before{{background:{bg}}}") if bg != CURTAIN else ""
    # (once the show is on screen, the startup shield over the window's views can go: _shield_up)
    up = ("new MutationObserver(function(r,o){var d=document.documentElement;if(!d.classList.contains('lumen-intro-pic'))return;o.disconnect();"
          "requestAnimationFrame(function(){(window.lumenCmd||function(c){typeof pycmd==='function'&&pycmd(c)})('lumen:intro:up')})})"
          ".observe(document.documentElement,{attributes:true,attributeFilter:['class']});")
    return ("<script>window.LUMEN_INTRO=" + script_json(data) + ";document.documentElement.classList.add('lumen-intro-hold');" + up + _IBD_JS + "</script>"
            "<style>" + _IBD_CSS + frame_vars(getattr(mw, "web", None)) + "</style>"
            f"<style>{c}{{content:'';position:fixed;inset:0;height:auto;z-index:9988;pointer-events:none;background:{CURTAIN};"
            "-webkit-mask-image:none;mask-image:none;animation:none;opacity:1;transition:none}" + pic +
            "html.lumen.lumen-page.lumen-intro-out body::before{opacity:0;transition:opacity .5s cubic-bezier(.4,0,.2,1)}"
            # the page's base colour too: when Anki settles the bars at startup this view is resized, and until the
            # page has drawn itself at its new size the browser fills it with that colour (otherwise the picture's
            # average, a flat grey-green flash across the window just before the intro). Only while it holds: a colour
            # of its own keeps the page's picture from being the window's background, and the picture then covered
            # Focus's frost (painted under it), so the home screen showed sharp until the curtain had fully gone.
            f"html.lumen-intro-hold{{background-color:{CURTAIN}!important}}</style>")


def _picture() -> bool:
    try:
        from . import background

        return background.active() is not None
    except Exception:
        return False


def call() -> str:
    """Starts it (added at the end of the home page's body)."""
    return ("<script>window.lumenIntro && window.LUMEN_INTRO && lumenIntro(Object.assign({}, LUMEN_INTRO, "
            "{motion: (window.LUMEN && LUMEN.motion) || 1}));</script>")


def cover_head(context_name: str | None = None) -> str:
    """The toolbar and bottom bar stay covered until the curtain lifts: plain dark until the page below shows the show,
    then the show's own backdrop over their slice of the window (lumenIntroBars.pic), so the whole window is one scene,
    and it dissolves with the page's at the hand-off (lumenIntroBars.lift)."""
    if not (enabled() and not _s["played"] and not _s["revealed"]):
        return ""
    view = None
    lbg = ""
    try:
        from . import background

        view = background._view_for(context_name) if context_name else None
        bg = background.active()
        if bg and view is not None:   # (the picture's first placement; lumenPlaceBg keeps it current)
            w, h = background.frame()
            left, top = background.offset_of(view)
            sc = max(w / max(1, bg["w"]), h / max(1, bg["h"]))
            sw, sh = bg["w"] * sc, bg["h"] * sc
            x, y = (w - sw) / 2 - left, (h - sh) / 2 - top
            lbg = (f":root{{--lbg-url:url(\"{background.url(bg)}\");--lbg-size:{sw:.0f}px {sh:.0f}px;"
                   f"--lbg-x:{x:.0f}px;--lbg-y:{y:.0f}px}}")
    except Exception:  # noqa: BLE001
        lbg = ""
    return (_COVER_CSS + "<style>" + _IBD_CSS + (frame_vars(view) if view is not None else "") + lbg + "</style>"
            "<script>" + _IBD_JS + _BARS_JS + "</script>")


def _views(main: bool = False) -> list:
    """The main window's web views that still exist (never touch one Qt has already deleted)."""
    try:
        from aqt.qt import sip
    except Exception:
        sip = None
    views = [getattr(mw, "web", None)] if main else []
    views += [getattr(getattr(mw, "toolbar", None), "web", None), getattr(mw, "bottomWeb", None)]
    out = []
    for v in views:
        try:
            if v is not None and not (sip and sip.isdeleted(v)):
                out.append(v)
        except Exception:
            pass
    return out


def _bars(js: str) -> None:
    for web in _views():
        try:
            web.eval(js)
        except Exception:
            pass


def _lift(t0: int = 0, dur: int = 500) -> None:
    _s["revealed"] = True
    if t0:   # (on the page's clock: the bars' backdrop dissolves with the page's, frame for frame)
        _bars(f"window.lumenIntroBars?lumenIntroBars.lift({int(t0)},{int(dur)}):document.documentElement.classList.add('lumen-intro-lift');")
    else:
        _bars("window.lumenIntroBars?lumenIntroBars.lift(Date.now(),300):document.documentElement.classList.add('lumen-intro-lift');")


def running() -> bool:
    """The intro is on screen right now (started, not yet handed over)."""
    return bool(_s["started"]) and not _s["played"] and not _s["revealed"]


def _patch_deckbrowser() -> None:
    """A sync finishing at startup redraws the home screen, which would cut the
    intro off mid-flight. While it plays, that redraw waits; it happens right
    after, quietly (no entrance animations replaying)."""
    from aqt.deckbrowser import DeckBrowser

    if getattr(DeckBrowser, "_lumen_intro", False):
        return
    DeckBrowser._lumen_intro = True
    orig = DeckBrowser._renderPage

    def _renderPage(self, *a, **k):
        if running():
            _s["deferred"] = True
            return None
        return orig(self, *a, **k)

    DeckBrowser._renderPage = _renderPage


def _catch_up() -> None:
    if not _s["deferred"]:
        return
    _s["deferred"] = False
    try:
        if mw.state == "deckBrowser":
            mw.deckBrowser.refresh()   # updates the home screen in place
    except Exception:
        pass


def _finish() -> None:
    if _s["played"]:
        return
    _s["played"] = True
    _shield_down()
    try:
        _lift()
        _restore_canvas()
        # if the intro's own page never got to hand over (the safety timer finished it), drop its hold too
        for web in _views(main=True)[:1]:
            web.eval("(function(r){if(!r.classList.contains('lumen-intro-hold'))return;r.classList.add('lumen-intro-out');"
                     "r.classList.remove('lumen-intro-hold');setTimeout(function(){r.classList.remove('lumen-intro-out')},700);})(document.documentElement);")
    except Exception:
        pass


def on_js(handled, message: str, context):
    if not message.startswith("lumen:intro:"):
        return handled
    cmd = message[len("lumen:intro:"):]
    if cmd == "start":
        _s["started"] = _s["started"] or time.time()
    elif cmd.startswith("pic"):   # the page shows the show now: the bars take the same backdrop
        t0, dur, pic = (cmd.split(":") + ["", "", ""])[1:4]
        if t0.isdigit() and dur.isdigit():
            # (from the moment they hear it, not caught up to the page's clock: the page's own frames reach the screen
            # some frames after its clock, more on a slow machine, and bars ahead of the page showed as lit bands over a
            # page still dark; a frame or two behind it is invisible on the picture's slow arrival)
            _bars(f"window.lumenIntroBars&&lumenIntroBars.pic(Date.now(),{dur},{'true' if pic == '1' else 'false'});")
    elif cmd == "up":   # the show is on screen
        _shield_down(False)
    elif cmd.startswith("release"):   # the page's backdrop dissolves into the home screen: the bars' with it
        t0, dur = (cmd.split(":") + ["", ""])[1:3]
        _lift(int(t0) if t0.isdigit() else 0, int(dur) if dur.isdigit() else 500)
    elif cmd == "done":
        _finish()
        from aqt.qt import QTimer
        QTimer.singleShot(3000, _catch_up)   # after the greeting has typed, not in the middle of it
    return (True, None)


def upcoming() -> bool:
    """The intro will play this launch and hasn't handed over yet: the window's first colour is the curtain's."""
    try:
        return enabled() and not _s["played"] and not _s["revealed"]
    except Exception:  # noqa: BLE001  (too early to read the settings)
        return False


def covering() -> bool:
    """The startup curtain is up (the window keeps the curtain colour until the intro hands over)."""
    return bool(_s.get("curtain"))


def _dark_canvas() -> None:
    """Before the home page loads, the window would flash white: paint it the curtain colour."""
    if not enabled() or _s["played"]:
        return
    try:
        from aqt.qt import QColor

        _s["curtain"] = True
        for web in _views(main=True):
            web.page().setBackgroundColor(QColor(CURTAIN))
        from .theme import paint_window

        paint_window(CURTAIN)   # (and the window behind them)
    except Exception:
        pass


def _shield_up() -> None:
    """Anki settles its bars in the first second after the window shows: each of the main window's web views changes
    height two or three times before the intro is on screen, and a view shows a frame of black (until its page has
    drawn at the new size) or Chromium's own dark grey (#121212) each time, a dark blink before the intro. So a plain
    panel in the curtain's colour lies over the three views until the show is up and they have stopped changing size
    (_shield_down). It lets clicks through (a click still skips the intro) and never stays more than a few seconds."""
    if not upcoming() or _s.get("shield"):
        return
    try:
        from aqt.qt import QColor, QEvent, QObject, QPalette, Qt, QWidget

        host = mw.centralWidget()
        if host is None:
            return
        panel = QWidget(host)
        panel.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        pal = panel.palette()
        pal.setColor(QPalette.ColorRole.Window, QColor(CURTAIN))
        panel.setPalette(pal)
        panel.setAutoFillBackground(True)
        panel.setGeometry(host.rect())

        class _Watch(QObject):
            def eventFilter(self, obj, ev):  # noqa: N802  (Qt's name)
                if ev.type() == QEvent.Type.Resize:
                    _s["resized"] = time.monotonic()
                    if obj is host:
                        panel.setGeometry(host.rect())
                return False

        watch = _Watch(panel)
        for w in [host] + _views(main=True):
            w.installEventFilter(watch)
        panel.raise_()
        panel.show()
        _s["shield"] = (panel, watch)
        _s["resized"] = time.monotonic()
        mw.progress.single_shot(4000, _shield_down, False)
    except Exception:  # noqa: BLE001  (no shield: the views simply show as before)
        _s["shield"] = None


def _shield_down(force: bool = True) -> None:
    """Lift the startup shield: at once (force), or once no view has changed size for 300 ms, so the last one has drawn."""
    sh = _s.get("shield")
    if not sh:
        return
    quiet = time.monotonic() - _s.get("resized", 0.0)
    if not force and quiet < 0.3:
        mw.progress.single_shot(int((0.3 - quiet) * 1000) + 20, lambda: _shield_down(False), False)
        return
    _s["shield"] = None
    panel, watch = sh
    try:
        for w in [mw.centralWidget()] + _views(main=True):
            if w is not None:
                w.removeEventFilter(watch)
        panel.hide()
        panel.deleteLater()
    except Exception:  # noqa: BLE001  (Qt has already closed the window)
        pass


def _restore_canvas() -> None:
    _s["curtain"] = False
    try:
        from .theme import paint_view, paint_window

        for web in _views(main=True):
            paint_view(web)   # the theme's own background (not Anki's default colour, which would flash)
        paint_window()
    except Exception:
        pass


def _closing() -> None:
    """Switching profile / quitting: the intro is over, whatever stage it was at, and
    nothing of it may stay behind (no dark page backgrounds after a profile switch)."""
    _s["played"] = True
    _s["epoch"] = _s.get("epoch", 0) + 1
    _shield_down()
    try:
        _restore_canvas()
        _lift()   # the bars' cover too: Anki doesn't reload the toolbar on the next profile
    except Exception:
        pass


def _safety() -> None:
    """Whatever happens, never leave the bars dark."""
    _s["epoch"] = _s.get("epoch", 0) + 1
    epoch = _s["epoch"]

    def check() -> None:
        if epoch == _s.get("epoch") and not _s["played"]:
            _finish()
            _catch_up()

    # Anki's own timer: it won't fire into a window that has closed or a profile that changed
    mw.progress.single_shot(12000, check, False)


def setup() -> None:
    gui_hooks.webview_did_receive_js_message.append(on_js)
    _patch_deckbrowser()
    gui_hooks.profile_did_open.append(_safety)
    gui_hooks.profile_did_open.append(_dark_canvas)
    gui_hooks.profile_did_open.append(_shield_up)
    gui_hooks.profile_will_close.append(_closing)
    if hasattr(gui_hooks, "theme_did_change"):
        gui_hooks.theme_did_change.append(_dark_canvas)
    gui_hooks.main_window_did_init.append(_dark_canvas)
    gui_hooks.webview_will_set_content.append(_early)


def scripts() -> list[str]:
    return [f"{WEB}/intro.js"]


def _early(web_content, context) -> None:
    """Pages the main window shows while Anki is still opening (before the home
    screen) would flash light: give them the curtain colour too."""
    if not pending() or _s["started"]:
        return
    name = type(context).__name__ if context is not None else ""
    if name in ("", "NoneType"):
        web_content.head += f"<style>html,body{{background:{CURTAIN}!important}}</style>"
