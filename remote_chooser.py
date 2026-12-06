"""The Remote button's chooser: Phone remote or Physical remote.

The Remote button sits at the top left of the top bar. Pressing it (a click, or Enter, Space or Down on the keyboard)
opens a small chooser right under it with two rows:

  Phone remote      Review from your phone                            [On / Off]
  Physical remote   A game controller, clicker or Bluetooth remote    [On, 3 buttons / Off]

Phone remote opens the Phone remote window (remote_input._open_phone); Physical remote opens the Physical remote window
(remote_window.py, every remote button setting). In the More menu, when the bar is too narrow for the button, both
rows are menu items of their own (topbar.py).

Why a native pop-up: the top bar is its own short web view, so anything drawn in its page would be cut off at the
bar's bottom edge. A Qt pop-up window floats over everything, closes on an outside click on every platform, and
takes the keyboard. It is drawn like Lumen's other menus (frost.py's glass, a 12 px radius, the theme's palette,
an accent row under the pointer or the keyboard), and it grows out of the button on a critically damped spring,
from the point under the button, and shrinks back into it the same way (a short cross-fade with reduced motion).
The way out is a non-interactive copy (_Ghost), so the pop-up lets go of the mouse and keyboard at once and the
click you closed it with still reaches what you clicked. Reopening it while it shrinks picks it up mid-way.

Keyboard: Up and Down (and Tab) move between the rows, Home and End, Enter or Space chooses, Esc closes and puts
the keyboard back on the Remote button. Screen readers hear each row as a button with its subtitle and status.
The text helpers at the top need no Anki, for tests/test_remote_chooser.py.
"""

from __future__ import annotations

import json
import sys
import time

# ---------------------------------------------------------------- what the rows say (no Anki)
PHONE_SUB = "Review from your phone"
PHYSICAL_SUB = "A game controller, clicker or Bluetooth remote"   # (the same words in Customize > Remote and its window)


def physical_status(cfg: dict, paused: bool = False, contanki: bool = False) -> dict:
    """The Physical remote row's status: {"text", "on"}. "On, 3 buttons", "On, controller", "Mouse wheel on",
    "Paused", "Off". Controller buttons aren't counted as buttons (a controller is one thing)."""
    cfg = cfg or {}
    enabled, wheel = bool(cfg.get("enabled")), bool(cfg.get("wheel"))
    if paused and (enabled or wheel):
        return {"text": "Paused", "on": False}
    if enabled:
        n = len([b for b in cfg.get("bindings") or [] if (b.get("input") or {}).get("kind") != "pad"])
        parts = [f"{n} button{'s' if n != 1 else ''}"] if n else []
        if cfg.get("gamepad") and not contanki:
            parts.append("controller")
        return {"text": "On, " + (", ".join(parts) if parts else "no buttons yet"), "on": True}
    if wheel:
        return {"text": "Mouse wheel on", "on": True}
    return {"text": "Off", "on": False}


def phone_status(on: bool, available: bool = True) -> dict:
    if not available:
        return {"text": "Not in this copy", "on": False}
    return {"text": "On" if on else "Off", "on": bool(on)}


def items(cfg: dict, paused: bool = False, contanki: bool = False, phone_on: bool = False,
          phone_available: bool = True) -> list:
    """The chooser's two rows, in order: id, title, sub (what it is), status, on, and a screen reader's words."""
    rows = [
        dict(id="phone", title="Phone remote", sub=PHONE_SUB, **phone_status(phone_on, phone_available)),
        dict(id="physical", title="Physical remote", sub=PHYSICAL_SUB, **physical_status(cfg, paused, contanki)),
    ]
    for r in rows:
        r["status"] = r.pop("text")
        r["say"] = f"{r['title']}. {r['sub']}. {r['status']}."
    return rows


def menu_label(row: dict) -> str:
    """The More menu's item for a row (when the Remote button itself is tucked away): its name, and its status in
    the menu's right-hand column."""
    name = "Phone remote" if row["id"] == "phone" else "Physical remote"
    return f"{name}…\t{row['status']}"


def state() -> dict:
    """The rows as they are now, and Customize > Remote's one-line summary."""
    from . import remote_input as ri

    c = ri.cfg()
    rows = items(c, ri.paused(), ri.contanki(), _phone_on(), ri._phone_available())
    return {"items": rows, "summary": ri.summary()}


def _phone_on() -> bool:
    try:
        from . import phone_server

        return bool(phone_server.running())
    except Exception:  # noqa: BLE001  (a copy of Lumen without the phone remote)
        return False


def choose(kind: str) -> None:
    """Open what a row names: the Phone remote window or the Physical remote window."""
    if kind == "phone":
        from . import remote_input

        remote_input._open_phone()
    elif kind == "physical":
        from . import remote_window

        remote_window.open_window()


def changed() -> None:
    """A remote setting or the phone remote changed: the open chooser and Profile's Remote rows follow."""
    if _pop is not None:
        try:
            _pop.refresh()
        except RuntimeError:
            pass
    try:
        from . import profile

        web = getattr(profile._dlg, "web", None) if profile._dlg is not None else None
        if web is not None:
            web.eval(f"window.lumenProfile && lumenProfile.remote && lumenProfile.remote({json.dumps(state())});")
    except Exception:  # noqa: BLE001  (Profile closing, or no collection)
        pass


# ---------------------------------------------------------------- the spring (damping 1: no overshoot)
class Spring:
    """A critically damped spring by default. `response` is roughly how long it takes to get there, in seconds."""

    def __init__(self, x: float = 0.0) -> None:
        self.x, self.v = x, 0.0

    def step(self, to: float, dt: float, response: float = 0.32, damping: float = 1.0) -> bool:
        """Move one frame toward `to`. True once it has settled there."""
        import math

        k = (2 * math.pi / response) ** 2
        c = 4 * math.pi * damping / response
        dt = min(0.032, max(0.0, dt))
        n = 4   # small sub-steps: steady at any frame rate
        for _ in range(n):
            a = -k * (self.x - to) - c * self.v
            self.v += a * dt / n
            self.x += self.v * dt / n
        if abs(self.x - to) < 0.002 and abs(self.v) < 0.02:
            self.x, self.v = to, 0.0
            return True
        return False


# ---------------------------------------------------------------- the pop-up (Qt from here on)
PAD, ROW_H, GAP, ICON, RADIUS = 6, 54, 2, 30, 12.0
_pop = None          # the open chooser
_ghost = None        # the copy that shrinks back into the button after it closes
_closed_at = 0.0     # (the click that closed it, landing on the Remote button, doesn't open it again)
_LINUX = sys.platform.startswith("linux")


def _wayland() -> bool:
    try:
        from aqt.qt import QGuiApplication

        return QGuiApplication.platformName().lower().startswith("wayland")
    except Exception:  # noqa: BLE001
        return False


def _pal() -> dict:
    """Light or dark with Lumen's page under it (like tooltips over Lumen's pages), not with Anki's own windows. With
    Anki's own look it opens under Anki's own top bar, so it's light or dark with Anki."""
    from . import popups
    from .util import look_on

    if not look_on():
        from aqt.theme import theme_manager

        from .browser_skin import palette

        return palette(night=bool(theme_manager.night_mode))
    return popups._tip_p()


def _fonts(base):
    from aqt.qt import QFont

    title = QFont(base)
    title.setPixelSize(13)
    title.setWeight(QFont.Weight.DemiBold)
    sub = QFont(base)
    sub.setPixelSize(12)
    status = QFont(base)
    status.setPixelSize(11)
    status.setWeight(QFont.Weight.DemiBold)
    return title, sub, status


def _width(base, rows: list) -> int:
    from aqt.qt import QFontMetrics

    t, s, st = (QFontMetrics(f) for f in _fonts(base))
    need = 0
    for r in rows:
        line1 = t.horizontalAdvance(r["title"]) + 14 + st.horizontalAdvance(r["status"]) + (12 if r["on"] else 0) + 16
        need = max(need, line1, s.horizontalAdvance(r["sub"]))
    return int(min(400, max(280, PAD * 2 + 10 + ICON + 12 + need + 14)))


def _glyph(painter, kind: str, rect, color) -> None:
    """The row's icon, drawn on a 24-unit grid: a phone, or a presentation clicker."""
    from aqt.qt import QPainterPath, QPen, QPointF, QRectF, Qt

    s = rect.width() / 24.0
    painter.save()
    painter.translate(rect.topLeft())
    painter.scale(s, s)
    pen = QPen(color, 1.9)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath()
    if kind == "phone":
        path.addRoundedRect(QRectF(6.5, 2.8, 11, 18.4), 2.8, 2.8)
        painter.drawPath(path)
        painter.drawLine(QPointF(10.6, 17.8), QPointF(13.4, 17.8))
    else:
        path.addRoundedRect(QRectF(7, 2.5, 10, 19), 5, 5)
        painter.drawPath(path)
        painter.drawEllipse(QPointF(12, 8.2), 2.3, 2.3)
        painter.drawLine(QPointF(10.2, 14.2), QPointF(13.8, 14.2))
        painter.drawLine(QPointF(10.2, 17.4), QPointF(13.8, 17.4))
    painter.restore()


def _paint(widget, painter, st: dict, x: float, reduce: bool) -> None:
    """One frame: the glass and both rows at full size, grown from st["origin"] by x (0 closed, 1 open)."""
    from aqt.qt import QColor, QPainter, QPainterPath, QPointF, QRectF, Qt

    from . import frost

    x = max(0.0, min(1.0, x))
    pal = st["pal"]
    w, h = st["size"]
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    painter.setOpacity(x if reduce else min(1.0, x * 1.5))
    if not reduce:
        o, k = st["origin"], 0.82 + 0.18 * x
        painter.translate(o)
        painter.scale(k, k)
        painter.translate(-o)
    frost.draw(painter, widget, QRectF(0, 0, w, h), pal, RADIUS, 0.72, True)
    tf, sf, stf = st["fonts"]
    acc, ink, fg, fg2 = QColor(pal["acc"]), QColor(pal["ink"]), QColor(pal["fg"]), QColor(pal["fg2"])
    good = QColor("#3ccf6e" if pal.get("dark") else "#2f9e44")
    for i, r in enumerate(st["items"]):
        rr = QRectF(PAD, PAD + i * (ROW_H + GAP), w - 2 * PAD, ROW_H)
        hot = i == st["sel"]
        if hot or i == st["down"]:
            fill = QColor(acc)
            if i == st["down"]:
                fill = fill.darker(118)   # pressed: at once, a shade deeper
            path = QPainterPath()
            path.addRoundedRect(rr, 8, 8)
            painter.fillPath(path, fill)
        lit = hot or i == st["down"]
        # the icon on its tile
        tile = QRectF(rr.left() + 10, rr.center().y() - ICON / 2, ICON, ICON)
        tp = QPainterPath()
        tp.addRoundedRect(tile, 8, 8)
        tc = QColor(ink if lit else acc)
        tc.setAlphaF(0.2 if lit else 0.13)
        painter.fillPath(tp, tc)
        _glyph(painter, r["id"], tile.adjusted(5, 5, -5, -5), ink if lit else acc)
        tx = tile.right() + 12
        right = rr.right() - 12
        # status, right-aligned on the title's line: a green dot while it's on
        painter.setFont(stf)
        sw = painter.fontMetrics().horizontalAdvance(r["status"])
        top = rr.top() + 9
        line = 18
        sc = QColor(ink if lit else (fg if r["on"] else fg2))
        if not lit and not r["on"]:
            sc.setAlphaF(0.85)
        painter.setPen(sc)
        painter.drawText(QRectF(right - sw, top, sw + 1, line), int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), r["status"])
        if r["on"]:
            painter.setPen(Qt.PenStyle.NoPen)
            if lit:   # a ring in the row's colour keeps the dot readable on the accent
                painter.setBrush(ink)
                painter.drawEllipse(QPointF(right - sw - 8, top + line / 2), 4.6, 4.6)
            painter.setBrush(good)
            painter.drawEllipse(QPointF(right - sw - 8, top + line / 2), 3.5, 3.5)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            sw += 14
        # title and subtitle
        painter.setFont(tf)
        painter.setPen(ink if lit else fg)
        tw = max(10.0, right - sw - 10 - tx)
        painter.drawText(QRectF(tx, top, tw, line), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                         painter.fontMetrics().elidedText(r["title"], Qt.TextElideMode.ElideRight, int(tw)))
        painter.setFont(sf)
        c2 = QColor(ink if lit else fg2)
        if lit:
            c2.setAlphaF(0.86)
        painter.setPen(c2)
        painter.drawText(QRectF(tx, top + line, right - tx, line), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                         painter.fontMetrics().elidedText(r["sub"], Qt.TextElideMode.ElideRight, int(right - tx)))


def _shape_mask(widget, st: dict, x: float, reduce: bool) -> None:
    """Cut the window to the glass's rounded shape (at its current size while it grows, on Linux, where a window
    with nothing composited behind it would show black around the glass)."""
    from aqt.qt import QPainterPath, QRectF, QRegion

    w, h = st["size"]
    k = 1.0 if reduce else 0.82 + 0.18 * max(0.0, min(1.0, x))
    o = st["origin"]
    rect = QRectF(o.x() - o.x() * k, o.y() - o.y() * k, w * k, h * k)
    path = QPainterPath()
    path.addRoundedRect(rect.adjusted(-0.5, -0.5, 0.5, 0.5), RADIUS * k, RADIUS * k)
    try:
        widget.setMask(QRegion(path.toFillPolygon().toPolygon()))
    except Exception:  # noqa: BLE001
        pass


def _bar_js(open_: bool) -> str:
    return ("(function(b){if(!b)return;b.classList.toggle('open',%s);b.setAttribute('aria-expanded','%s');})"
            "(document.querySelector('.lumen-tray-btn.remote'));") % ("true" if open_ else "false", "true" if open_ else "false")


def _bar(js: str) -> None:
    try:
        from aqt import mw

        mw.toolbar.web.eval(js)
    except Exception:  # noqa: BLE001  (the bar is being rebuilt)
        pass


_classes = None


def _make_classes():
    global _classes
    if _classes is not None:
        return _classes
    from aqt.qt import QAbstractButton, QPointF, Qt, QTimer, QWidget

    class Row(QAbstractButton):
        """One row: a real button for the keyboard and screen readers. The chooser draws it (so it can grow)."""

        def __init__(self, chooser, i: int) -> None:
            super().__init__(chooser)
            self.chooser, self.i = chooser, i
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self.setMouseTracking(True)
            self.pressed.connect(lambda: chooser.press(i, True))
            self.released.connect(lambda: chooser.press(i, False))
            self.clicked.connect(lambda: chooser.choose(i))

        def paintEvent(self, _ev) -> None:   # noqa: N802 (drawn by the chooser)
            pass

        def enterEvent(self, ev) -> None:   # noqa: N802
            self.chooser.select(self.i, focus=True)
            super().enterEvent(ev)

        def leaveEvent(self, ev) -> None:   # noqa: N802
            if not self.hasFocus() or not self.chooser.kb:
                # nothing is lit now, so nothing has the keyboard either: Enter or Space can't choose a row you
                # can't see chosen, and Down starts again from the top
                self.chooser.select(-1, focus=False)
                if self.hasFocus():
                    self.chooser.setFocus(Qt.FocusReason.MouseFocusReason)
            super().leaveEvent(ev)

        def focusInEvent(self, ev) -> None:   # noqa: N802 (Tab, or the arrow keys)
            self.chooser.select(self.i, focus=False)
            super().focusInEvent(ev)

        def keyPressEvent(self, ev) -> None:   # noqa: N802 (Space is the button's; the rest go to the chooser)
            if ev.key() == Qt.Key.Key_Space:
                return super().keyPressEvent(ev)
            ev.ignore()

    class Chooser(QWidget):
        def __init__(self, parent, d: dict, start: Spring | None) -> None:
            flags = Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint
            super().__init__(parent, flags)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self.setAccessibleName("Remote")
            self.setAccessibleDescription("Choose a remote: your phone, or a physical remote")
            self.kb, self.reduce, self.reason = bool(d.get("kb")), bool(d.get("rm")), ""
            self.spring = start or Spring()
            self.target, self.last = 1.0, time.monotonic()
            self.st = {"items": state()["items"], "sel": 0 if self.kb else -1, "down": -1, "pal": _pal(),
                       "fonts": _fonts(self.font()), "origin": QPointF(0, 0), "size": (300, 2 * ROW_H + GAP + 2 * PAD)}
            self.rows = [Row(self, i) for i in range(len(self.st["items"]))]
            self.web_, self.d_, self.btn = None, {}, None
            self.timer = QTimer(self)
            self.timer.setInterval(16)
            self.timer.timeout.connect(self.tick)
            self.layout_rows()

        # ---------------------------------------------- shape and place
        def layout_rows(self) -> None:
            w = _width(self.font(), self.st["items"])
            h = 2 * PAD + len(self.st["items"]) * ROW_H + (len(self.st["items"]) - 1) * GAP
            self.st["size"] = (w, h)
            self.setFixedSize(w, h)
            for i, (row, r) in enumerate(zip(self.rows, self.st["items"])):
                row.setGeometry(PAD, PAD + i * (ROW_H + GAP), w - 2 * PAD, ROW_H)
                row.setAccessibleName(r["title"])
                row.setAccessibleDescription(f"{r['sub']}. {r['status']}.")
                row.setToolTip("")

        def place(self, web, d: dict) -> None:
            from aqt.qt import QGuiApplication, QPoint, QRect

            self.web_, self.d_ = web, d
            z = web.zoomFactor() or 1.0
            l, r, b = (float(d.get(k, 0) or 0) for k in ("l", "r", "b"))
            t = float(d.get("t", 0) or 0)
            if r - l < 1:   # (the button is tucked away: under the bar's left end)
                l, r, b, t = 12.0, 40.0, web.height() / z, 0.0
            w, h = self.st["size"]
            top_left = web.mapToGlobal(QPoint(int(l * z) - 2, int(b * z) + 6))
            # the button on screen (a press there that closes the chooser mustn't open it again)
            self.btn = QRect(web.mapToGlobal(QPoint(int(l * z), int(t * z))),
                             web.mapToGlobal(QPoint(int(r * z) - 1, int(b * z) - 1)))
            # the screen the button is on (Anki can span two monitors), not the one holding most of its window
            on = QGuiApplication.screenAt(self.btn.center()) or web.screen()
            scr = on.availableGeometry() if on is not None else None
            gx, gy = top_left.x(), top_left.y()
            if scr is not None:
                gx = max(scr.left() + 6, min(gx, scr.right() - w - 6))
                if gy + h > scr.bottom() - 6:   # (no room below: above the button instead)
                    gy = web.mapToGlobal(QPoint(0, int(t * z) - 6)).y() - h
            self.move(gx, gy)
            centre = web.mapToGlobal(QPoint(int((l + r) / 2 * z), 0)).x() - gx
            self.st["origin"] = QPointF(max(16.0, min(w - 16.0, centre)), -6.0 if gy >= top_left.y() else h + 6.0)

        # ---------------------------------------------- motion
        def tick(self) -> None:
            now = time.monotonic()
            dt, self.last = now - self.last, now
            done = self.spring.step(self.target, dt, response=0.3 if self.reduce else 0.34)
            if _LINUX:
                _shape_mask(self, self.st, self.spring.x, self.reduce)
            self.update()
            if done:
                self.timer.stop()

        def showEvent(self, ev) -> None:   # noqa: N802
            from . import frost

            frost.snapshot(self)
            _shape_mask(self, self.st, 1.0 if not _LINUX else self.spring.x, self.reduce)
            self.last = time.monotonic()
            self.timer.start()
            _bar(_bar_js(True))
            if self.kb:
                self.rows[0].setFocus(Qt.FocusReason.TabFocusReason)
            else:
                self.setFocus(Qt.FocusReason.PopupFocusReason)
            super().showEvent(ev)

        def paintEvent(self, _ev) -> None:   # noqa: N802
            from aqt.qt import QPainter

            p = QPainter(self)
            try:
                _paint(self, p, self.st, self.spring.x, self.reduce)
            finally:
                p.end()

        def hideEvent(self, ev) -> None:   # noqa: N802
            global _pop, _closed_at
            from . import frost

            self.timer.stop()
            if _pop is self:
                _pop = None
            _closed_at = 0.0
            if self.reason == "":   # closed by a click outside: was it on the Remote button?
                _watch_release(self.btn)
            _bar(_bar_js(False))
            frost.drop(self)
            if self.reason == "esc":   # the keyboard goes back to the Remote button
                try:
                    from aqt import mw

                    mw.toolbar.web.setFocus()
                    _bar("(function(b){b&&b.focus();})(document.querySelector('.lumen-tray-btn.remote'));")
                except Exception:  # noqa: BLE001
                    pass
            _shrink(self)
            super().hideEvent(ev)
            self.deleteLater()

        # ---------------------------------------------- rows
        def refresh(self) -> None:
            was = self.st["size"]
            self.st["items"] = state()["items"]
            self.st["pal"] = _pal()
            self.layout_rows()
            if self.st["size"] != was:   # (a longer status: wider, so place it again and cut the new shape)
                if self.web_ is not None:
                    try:
                        self.place(self.web_, self.d_)
                    except RuntimeError:
                        pass
                _shape_mask(self, self.st, self.spring.x if _LINUX else 1.0, self.reduce)
            self.update()

        def select(self, i: int, focus: bool) -> None:
            if self.st["sel"] != i:
                self.st["sel"] = i
                self.update()
            if focus and i >= 0 and not self.rows[i].hasFocus():
                self.rows[i].setFocus(Qt.FocusReason.MouseFocusReason)

        def press(self, i: int, down: bool) -> None:
            self.st["down"] = i if down else -1
            self.update()

        def choose(self, i: int) -> None:
            if not 0 <= i < len(self.st["items"]):
                return
            kind = self.st["items"][i]["id"]
            self.reason = "choice"
            self.close()
            QTimer.singleShot(0, lambda: choose(kind))   # (once the pop-up has let go of the keyboard)

        def keyPressEvent(self, ev) -> None:   # noqa: N802
            k, n = ev.key(), len(self.rows)
            K = Qt.Key
            cur = self.st["sel"]
            if k in (K.Key_Down, K.Key_Up, K.Key_Home, K.Key_End):
                self.kb = True
                j = {K.Key_Home: 0, K.Key_End: n - 1}.get(k)
                if j is None:
                    j = (0 if k == K.Key_Down else n - 1) if cur < 0 else (cur + (1 if k == K.Key_Down else -1)) % n
                self.rows[j].setFocus(Qt.FocusReason.TabFocusReason)
                self.select(j, focus=False)
                return
            if k in (K.Key_Return, K.Key_Enter, K.Key_Space) and cur >= 0:
                self.choose(cur)
                return
            if k == K.Key_Escape:
                self.reason = "esc"
                self.close()
                return
            super().keyPressEvent(ev)

        def focusNextPrevChild(self, nxt: bool) -> bool:   # noqa: N802 (Tab and Shift+Tab go round the two rows)
            cur, n = self.st["sel"], len(self.rows)
            j = (0 if nxt else n - 1) if cur < 0 else (cur + (1 if nxt else -1)) % n
            self.kb = True
            self.rows[j].setFocus(Qt.FocusReason.TabFocusReason)
            self.select(j, focus=False)
            return True

    class Ghost(QWidget):
        """The closed chooser shrinking back into the button: a picture of it that takes no clicks or keys."""

        def __init__(self, src) -> None:
            flags = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint
                     | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus)
            super().__init__(src.parentWidget(), flags)
            for a in (Qt.WidgetAttribute.WA_TranslucentBackground, Qt.WidgetAttribute.WA_ShowWithoutActivating,
                      Qt.WidgetAttribute.WA_TransparentForMouseEvents):
                self.setAttribute(a, True)
            self.st = dict(src.st, sel=src.st["sel"] if src.reason == "choice" else -1, down=-1)
            self.reduce = src.reduce
            self.spring = Spring(src.spring.x)
            self.spring.v = src.spring.v
            self.last = time.monotonic()
            self.setFixedSize(*self.st["size"])
            self.move(src.pos())
            self.timer = QTimer(self)
            self.timer.setInterval(16)
            self.timer.timeout.connect(self.tick)

        def go(self) -> None:
            from . import frost

            frost.snapshot(self)
            _shape_mask(self, self.st, self.spring.x if _LINUX else 1.0, self.reduce)
            self.show()
            self.last = time.monotonic()
            self.timer.start()

        def tick(self) -> None:
            now = time.monotonic()
            dt, self.last = now - self.last, now
            done = self.spring.step(0.0, dt, response=0.26)
            if _LINUX:
                _shape_mask(self, self.st, self.spring.x, self.reduce)
            self.update()
            if done or self.spring.x <= 0.01:
                self.stop()

        def stop(self) -> None:
            global _ghost
            from . import frost

            self.timer.stop()
            if _ghost is self:
                _ghost = None
            frost.drop(self)
            self.hide()
            self.deleteLater()

        def paintEvent(self, _ev) -> None:   # noqa: N802
            from aqt.qt import QPainter

            p = QPainter(self)
            try:
                _paint(self, p, self.st, self.spring.x, self.reduce)
            finally:
                p.end()

    _classes = (Chooser, Ghost)
    return _classes


def _shrink(chooser) -> None:
    """The chooser just closed: let a copy of it shrink back into the button (not on Wayland, where a window
    can't be placed exactly)."""
    global _ghost
    if _wayland() or chooser.spring.x <= 0.02:
        return
    try:
        _drop_ghost()
        _ghost = _make_classes()[1](chooser)
        _ghost.go()
    except Exception as e:  # noqa: BLE001
        print(f"Lumen: remote chooser: {e!r}"[:300])
        _ghost = None


def _drop_ghost() -> Spring | None:
    """Take the shrinking copy away; returns where it was, so a new chooser carries on from there."""
    global _ghost
    g, _ghost = _ghost, None
    if g is None:
        return None
    try:
        s = Spring(g.spring.x)
        s.v = g.spring.v
        g.timer.stop()
        g.hide()
        g.deleteLater()
        return s
    except RuntimeError:
        return None


_release = None   # waits for the release of the press that closed the chooser on the Remote button


def _watch_release(btn) -> None:
    """The chooser closed on a click outside. If that press is on the Remote button, the click it ends (the bar
    acts on mouse-up) must not open the chooser again, however long it is held: open_at ignores the button for a
    moment after the release. A click anywhere else leaves the button free at once."""
    global _closed_at, _release
    from aqt.qt import QApplication, QCursor, QEvent, QGuiApplication, QObject, Qt, QTimer

    if btn is None or not btn.contains(QCursor.pos()):
        return
    if not QGuiApplication.mouseButtons() & Qt.MouseButton.LeftButton:
        _closed_at = time.monotonic()
        return
    _closed_at = float("inf")   # (until the release)

    class Watch(QObject):
        def eventFilter(self, _obj, ev) -> bool:   # noqa: N802
            if ev.type() == QEvent.Type.MouseButtonRelease:
                self.done()
            return False

        def done(self) -> None:
            global _closed_at, _release
            if _release is self:
                _release = None
                _closed_at = time.monotonic()
            try:
                QApplication.instance().removeEventFilter(self)
            except RuntimeError:
                pass
            self.deleteLater()

    if _release is not None:
        try:
            _release.done()
        except RuntimeError:
            pass
    _release = Watch()
    QApplication.instance().installEventFilter(_release)
    w = _release
    QTimer.singleShot(5000, lambda: _release is w and w.done())   # (a release Lumen never saw)


def is_open() -> bool:
    return _pop is not None


def close() -> None:
    if _pop is not None:
        try:
            _pop.reason = "code"
            _pop.close()
        except RuntimeError:
            pass


def open_at(web, d: dict) -> None:
    """Open the chooser under the Remote button. d: the button's box in the bar (l, t, r, b, in CSS px), kb (opened
    from the keyboard: the first row is ready), rm (reduced motion)."""
    global _pop
    from aqt import mw

    if mw.col is None:
        return
    if _pop is not None:   # pressing the button again closes it
        close()
        return
    if time.monotonic() - _closed_at < 0.35:   # (the press that just closed it was on the button: its click)
        return
    start = _drop_ghost()
    try:
        _pop = _make_classes()[0](web.window(), d if isinstance(d, dict) else {}, start)
        _pop.place(web, d if isinstance(d, dict) else {})
        if not _LINUX:
            _shape_mask(_pop, _pop.st, 1.0, _pop.reduce)
        _pop.show()
    except Exception as e:  # noqa: BLE001  (never leave the button doing nothing)
        print(f"Lumen: remote chooser: {e!r}"[:300])
        _pop = None
        choose("phone")
