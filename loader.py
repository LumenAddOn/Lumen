"""Loading screens with your assistant: every "Processing…", "Loading…",
"Checking database…", import/export progress window in Anki is replaced by a
small frosted-glass card where your assistant plays its own little scene (web/loader.js),
with the task's label and how far along it is. It stays modal like Anki's own
(nothing can be clicked while it works), and Esc still cancels whatever Anki
allows to be cancelled.
(Syncs while the window is open use the corner pill instead; see syncpill.py.)
Config: loader_avatar.

The card is a window of its own, so its shape is the window's job too: the system
draws no frame or shadow around it (macOS drew a rectangular one), the window is cut
to the card's rounded shape (where a window can't be see-through, that cut is the
only thing keeping the corners round), and the page behind the card is always clear.
Its height follows its text: the page measures what it needs and the window grows
around its centre, so a long label wraps instead of being cut off."""

from __future__ import annotations

import json
import sys
import time

from aqt import gui_hooks, mw
from aqt.qt import (QApplication, QBuffer, QColor, QFont, QFontMetrics, QGuiApplication, QImage, QIODevice, QPainter,
                    QPainterPath, QPoint, QPointF, QRect, QRectF, QRegion, QSize, Qt, QTimer, QWidget)
from aqt.webview import AnkiWebView

from .util import conf, script_json, WEB

CARD_W = 284         # the card's width (logical px; the page uses the same numbers)
RADIUS = 24          # its corner radius (loader.css .ld-card)
SHADOW = 32          # room around it for its shadow, where the window can be see-through
FIXED_H = 206        # everything but the label: border, padding, scene, progress line, hint (loader.css)
LINE_H = 18          # one line of the label (14px type; whole pixels, so the card's height is exact)
MAX_LINES = 4        # a longer label ends in "…"
MIN_H = FIXED_H + LINE_H
MAX_H = FIXED_H + LINE_H * MAX_LINES
CLEAR = QColor(0, 0, 0, 0)

def enabled() -> bool:
    return bool(conf().get("loader_avatar", True)) and bool(conf().get("restyle_ui", True))


def _see_through() -> bool:
    """Whether a window's clear parts really show what's behind it, so the card can float with a soft
    shadow around it. macOS always; Linux only with a compositor running (without one, clear pixels are
    black); Windows gets the plain cut-out card: a web view in a see-through window isn't dependable there."""
    if sys.platform == "darwin":
        return True
    if sys.platform == "win32":
        return False
    try:
        name = QGuiApplication.platformName()
    except Exception:
        return False
    if name.startswith("wayland"):
        return True
    if name != "xcb":
        return False
    try:   # a compositing manager owns the _NET_WM_CM_S<screen> selection (EWMH)
        import ctypes
        import ctypes.util

        x = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
        x.XOpenDisplay.restype = ctypes.c_void_p
        x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x.XDefaultScreen.argtypes = [ctypes.c_void_p]
        x.XInternAtom.restype = ctypes.c_ulong
        x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        x.XGetSelectionOwner.restype = ctypes.c_ulong
        x.XGetSelectionOwner.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        x.XCloseDisplay.argtypes = [ctypes.c_void_p]
        dpy = x.XOpenDisplay(None)
        if not dpy:
            return False
        try:
            atom = x.XInternAtom(dpy, f"_NET_WM_CM_S{x.XDefaultScreen(dpy)}".encode(), 0)
            return bool(x.XGetSelectionOwner(dpy, atom))
        finally:
            x.XCloseDisplay(dpy)
    except Exception:
        return False


def _estimate(label: str) -> int:
    """The card's height for a label, before the page has measured it (it then says exactly)."""
    try:
        f = QFont()
        f.setPixelSize(14)
        f.setWeight(QFont.Weight.DemiBold)
        fm = QFontMetrics(f)
        text = " · ".join(x for x in (label or "").replace("...", "…").split("\n") if x.strip()) or "Working…"
        r = fm.boundingRect(QRect(0, 0, CARD_W - 32, 10000), int(Qt.TextFlag.TextWordWrap.value) | int(Qt.AlignmentFlag.AlignHCenter.value), text)
        lines = max(1, min(MAX_LINES, round(r.height() / max(1, fm.lineSpacing()))))
    except Exception:
        lines = 1
    return FIXED_H + LINE_H * lines


class LoaderWindow(QWidget):
    def __init__(self) -> None:
        # No system frame or shadow: macOS drew its shadow as a rectangle around the rounded card.
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)   # (set before the window exists, or it can't be)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
        self.setAutoFillBackground(False)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.margin = SHADOW if _see_through() else 0
        self.card_h = MIN_H
        self.centre: QPoint | None = None
        self.host = None
        # The page is always as big as the tallest card and the window shows as much of it as the card needs:
        # the page never has to redraw at a new size (which showed as a black flash), it's just revealed.
        self.web = AnkiWebView(parent=self, title="lumen loader")
        self._keep_clear()
        self.web.set_bridge_command(self.on_bridge, self)
        self.web.onEsc = self.cancel
        self.kind = None
        self._back = self._back_focus = None   # the window (and widget) that had the keyboard before the card came up
        self._fit()
        self.build()

    def _keep_clear(self) -> None:
        """The page behind the card stays clear. Anki and Lumen both paint every web view's background on a
        theme change (to stop flashes between pages), which turned this window into an opaque rectangle."""
        page = self.web.page()
        real = page.setBackgroundColor
        page.setBackgroundColor = lambda _color, _real=real: _real(CLEAR)
        real(CLEAR)

    def build(self) -> None:
        from .theme import assistant_info, head_snippet

        a = assistant_info()
        self.kind = a["avatar"]
        self.sig = _look()
        self.web.stdHtml(
            f"<script>lumenLoader.init({script_json(a)});</script>",
            css=[f"{WEB}/lumen.css", f"{WEB}/loader.css"],
            js=[f"{WEB}/lumen.js", f"{WEB}/avatars.js", f"{WEB}/loader.js"],
            head=head_snippet("lumen-loader"),
            context=self,
        )
        self.web.page().setBackgroundColor(CLEAR)
        self.web.setZoomFactor(1.0)   # the card is laid out in the window's own pixels

    def on_bridge(self, cmd: str):
        if cmd == "lumen:loader:cancel":
            self.cancel()
        elif cmd == "lumen:loader:drawn":
            self.setWindowOpacity(1.0)
        elif cmd.startswith("lumen:loader:h:"):   # the page measured the card: h:<px>:<1 on opening>
            try:
                _, _, _, h, fresh = cmd.split(":")
                self.need(int(float(h) + 0.99), fresh == "1")
            except Exception:
                pass
        return None

    def cancel(self) -> None:
        win = getattr(mw.progress, "_win", None)
        if win is not None:
            win.wantCancel = True
            self.set(label="Stopping…")

    def keyPressEvent(self, e) -> None:
        if e.key() == Qt.Key.Key_Escape:
            self.cancel()
        else:
            super().keyPressEvent(e)

    # -------------------------------------------------------------- size and shape
    def _fit(self) -> None:
        """Size the window around the card (and its shadow), centred where it belongs, and cut it to shape."""
        m = self.margin
        w, h = CARD_W + 2 * m, self.card_h + 2 * m
        if self.web.size() != (full := QSize(w, MAX_H + 2 * m)):
            self.web.setGeometry(QRect(QPoint(0, 0), full))
        self.setFixedSize(w, h)
        self.web.eval(f"window.lumenLoader && lumenLoader.set({{h: {self.card_h}}});")   # the card fills what it's given
        if self.centre is not None:
            x, y = self.centre.x() - w // 2, self.centre.y() - h // 2
            scr = QGuiApplication.screenAt(self.centre) or QGuiApplication.primaryScreen()
            if scr is not None:   # never past the screen's edge
                g = scr.availableGeometry()
                x = max(g.left(), min(x, g.right() + 1 - w))
                y = max(g.top(), min(y, g.bottom() + 1 - h))
            self.move(x, y)
        self._mask()

    def _mask(self) -> None:
        """The window cut to the card's rounded shape. Where the window is see-through the cut sits around the
        shadow (same centre as the card's corners), so nothing square can ever show; where it isn't, the cut
        is the card's own edge."""
        m, w, h = self.margin, self.width(), self.height()
        path = QPainterPath()
        if m:
            path.addRoundedRect(QRectF(0, 0, w, h), RADIUS + m, RADIUS + m)
        else:
            path.addRoundedRect(QRectF(0, 0, w, h), RADIUS, RADIUS)
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))

    def need(self, h: int, fresh: bool) -> None:
        """The page says how tall the card's content is. On opening the card takes exactly that; while it's up it
        only grows (a label that flips between one and two lines doesn't make it bounce)."""
        h = max(MIN_H, min(MAX_H, h))
        scr = self.screen()
        if scr is not None:
            h = min(h, scr.availableGeometry().height() - 2 * self.margin - 16)
        if h == self.card_h or (not fresh and h < self.card_h):
            return
        self.card_h = h
        self._fit()
        if self.isVisible():
            self.web.eval(f"window.lumenLoader && lumenLoader.set({{bg: {json.dumps(self._frost(self.host))}}});")

    # -------------------------------------------------------------- show / update
    def open(self, parent, label: str, maximum: int, value: int) -> None:
        from .theme import assistant_info

        a = assistant_info()
        if _look() != getattr(self, "sig", None):   # your own picture changed since this was built: its colours too
            self.build()
        elif a["avatar"] != self.kind:   # you picked another look since this was built
            self.kind = a["avatar"]
            self.web.eval(f"lumenLoader.init({json.dumps(a)});")
        host = (parent.window() if parent is not None else None) or (mw if mw.isVisible() else None)
        if host is not None and host.isVisible():
            self.centre = host.frameGeometry().center()
        else:
            scr = QGuiApplication.primaryScreen()
            self.centre = scr.availableGeometry().center() if scr else None
            host = None
        self.host = host
        self.margin = SHADOW if _see_through() else 0   # (a compositor can come and go)
        self.card_h = _estimate(label)   # close enough to open with; the page measures the exact height
        self._fit()
        self.web.eval(f"window.lumenSetTheme && lumenSetTheme({json.dumps(_theme())});")
        self.web.eval(f"window.lumenLoader && lumenLoader.set({{m: {self.margin}, bg: {json.dumps(self._frost(host))}}});")
        self.set(label=label, maximum=maximum, value=value, show=True)
        # Shown clear until the page has drawn this opening (it says "drawn"): its last frame is still the
        # previous card, maybe at another size. The card fades in from nothing anyway, so this costs no time.
        self.setWindowOpacity(0.0)
        aw = QApplication.activeWindow()
        if aw is not None and aw is not self:   # (a card already up keeps the first one's)
            self._back, self._back_focus = aw, QApplication.focusWidget()
        self.show()
        self.raise_()
        QTimer.singleShot(200, lambda: self.isVisible() and self.setWindowOpacity(1.0))   # (never stays clear)

    def _frost(self, host) -> str:
        """The window behind the card, blurred, as a small picture for the glass ("" if none)."""
        from . import frost
        from .browser_skin import palette

        soft = frost.blurred(host) if host is not None else None
        if soft is None:
            return ""
        try:
            m = self.margin
            sx, sy = soft.width() / max(1, host.width()), soft.height() / max(1, host.height())
            tl = host.mapFromGlobal(self.pos() + QPoint(m, m))   # the card's own corner
            out = QImage(max(1, int(CARD_W * sx)), max(1, int(self.card_h * sy)), QImage.Format.Format_RGB32)
            out.fill(QColor(palette()["surf"]))
            p = QPainter(out)
            p.drawImage(QPointF(-tl.x() * sx, -tl.y() * sy), soft)
            p.end()
            buf = QBuffer()
            buf.open(QIODevice.OpenModeFlag.WriteOnly)
            out.save(buf, "PNG")
            return "data:image/png;base64," + bytes(buf.data().toBase64()).decode()
        except Exception:
            return ""

    def set(self, label: str | None = None, maximum: int | None = None, value: int | None = None, show: bool = False) -> None:
        d: dict = {}
        if label is not None:
            d["label"] = label
        if maximum is not None:
            d["max"] = maximum
        if value is not None:
            d["value"] = value
        if show:
            d["show"] = True
        self.web.eval(f"window.lumenLoader && lumenLoader.set({json.dumps(d)});")

    def close_(self) -> None:
        """Always safe to call: the card never outlives Anki's progress."""
        try:
            self.web.eval("window.lumenLoader && lumenLoader.set({hide: true});")
        except Exception:
            pass
        had = self.isActiveWindow()
        self.hide()
        if had or self._back is not None:
            QTimer.singleShot(0, self._give_back)

    def _give_back(self) -> None:
        """The keyboard goes back where it was. The card takes it while it's up (Esc cancels), and on a Mac hiding a
        window like this one can leave no window with the keyboard: Space and every other key did nothing until you
        clicked. Only when no window has it and Anki is still the app in front (never pulled forward from another app),
        so where the system already handed it back (Windows, Linux) this does nothing."""
        if self.isVisible():   # up again meanwhile: its own close gives the keyboard back
            return
        back, focus, self._back, self._back_focus = self._back, self._back_focus, None, None
        try:
            if QApplication.activeWindow() is not None:
                return
            if QGuiApplication.applicationState() != Qt.ApplicationState.ApplicationActive:
                return
            win = back if back is not None and back.isVisible() else (mw if mw.isVisible() else None)
            if win is None:
                return
            win.activateWindow()
            if focus is not None and (focus is win or win.isAncestorOf(focus)) and focus.isVisible():
                focus.setFocus()
            elif win is mw:
                mw.web.setFocus()
        except RuntimeError:   # (a window that has gone since)
            pass


def _theme() -> str:
    from .util import effective_theme

    return effective_theme()


_win: LoaderWindow | None = None


def _look() -> tuple:
    """What the loading card's colours come from (a custom picture's tokens are built into the page)."""
    from .util import active_picture

    bg = active_picture()
    return (conf().get("theme"), bg.get("file"), bg.get("accent"), bg.get("dark"))


def loader() -> LoaderWindow:
    global _win
    if _win is None:
        _win = LoaderWindow()
    return _win


def _label_of(pm) -> str:
    try:
        return pm._win.form.label.text()
    except Exception:
        return ""


def _patch() -> None:
    from aqt.progress import ProgressManager

    if getattr(ProgressManager, "_lumen_loader", False):
        return
    ProgressManager._lumen_loader = True
    orig_show, orig_update, orig_close = ProgressManager._showWin, ProgressManager.update, ProgressManager._closeWin

    def _showWin(self) -> None:
        from . import syncpill

        if syncpill._taking_over():
            return   # syncs show in the corner pill
        if not enabled():
            return orig_show(self)
        try:
            self._shown = time.monotonic()   # Anki keeps updating/finishing as if its window were up
            parent = self._win.parentWidget() if self._win is not None else None
            loader().open(parent, _label_of(self), int(getattr(self, "_max", 0) or 0), int(getattr(self, "_counter", 0) or 0))
        except Exception:
            orig_show(self)   # never lose progress feedback over a styling problem

    def update(self, label=None, value=None, process=True, maybeShow=True, max=None):
        orig_update(self, label, value, process, maybeShow, max)
        if _win is not None and _win.isVisible():
            _win.set(label=_label_of(self) or label, maximum=int(getattr(self, "_max", 0) or 0), value=int(getattr(self, "_counter", 0) or 0))

    def _closeWin(self) -> None:
        if _win is not None:
            _win.close_()
        orig_close(self)

    ProgressManager._showWin = _showWin
    ProgressManager.update = update
    ProgressManager._closeWin = _closeWin


def _prewarm() -> None:
    """Build the card ahead of time (off the startup path) so it appears instantly."""
    if not enabled():
        return
    QTimer.singleShot(8000, lambda: loader())   # well after startup (and the boot intro)


def _profile_closing() -> None:
    if _win is not None:
        _win.close_()


def setup() -> None:
    _patch()
    gui_hooks.profile_did_open.append(_prewarm)
    gui_hooks.profile_will_close.append(_profile_closing)
