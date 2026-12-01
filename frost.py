"""Frosted glass for Anki's Qt pop-ups: message boxes, menus, toasts and the
loading card.

Qt can't blur what's behind a window, so Lumen does it the way the material
needs: it takes a picture of the window underneath (QWidget.grab, inside Anki,
so no screen-recording permission is ever asked for), blurs and saturates it,
and paints that under the pop-up with the theme's tint, a hair of light on the
top edge and a soft outline. Pop-ups are short-lived and the window behind them
holds still while they're up, so the snapshot reads as live glass. If there's
nothing to see through (no window behind), the pop-up is simply solid.

The picture is taken once, as the pop-up opens (snapshot), and dropped when it
closes. Painting only crops from it: grabbing a window re-draws all of it (web
views included), and doing that in the middle of another window's paint made
menus and dragged message boxes stutter.
"""

from __future__ import annotations

import time

from aqt import mw
from aqt.qt import QApplication, QColor, QImage, QPainter, QPainterPath, QPen, QPointF, QRectF, Qt

BLUR = 18          # logical px: how soft the picture behind gets
SATURATE = 1.6     # colours behind glass look a little richer (Apple's "vibrancy")
_last: tuple | None = None   # (time, window id, size, blurred image)
_snap: dict[int, tuple] = {}  # open pop-up -> (window behind, its size, blurred image)


def _saturate(img: QImage, k: float) -> QImage:
    """Boost saturation of a (tiny) image in place: c' = luma + (c - luma) * k."""
    img = img.convertToFormat(QImage.Format.Format_RGBA8888)
    w, h = img.width(), img.height()
    n = img.sizeInBytes()
    ptr = img.bits()
    ptr.setsize(n)
    buf = memoryview(ptr).cast("B")
    stride = img.bytesPerLine()
    for y in range(h):
        row = y * stride
        for x in range(row, row + w * 4, 4):
            r, g, b = buf[x], buf[x + 1], buf[x + 2]
            luma = 0.2126 * r + 0.7152 * g + 0.0722 * b
            buf[x] = min(255, max(0, int(luma + (r - luma) * k)))
            buf[x + 1] = min(255, max(0, int(luma + (g - luma) * k)))
            buf[x + 2] = min(255, max(0, int(luma + (b - luma) * k)))
    return img


def blurred(win) -> QImage | None:
    """The whole window, blurred, at a third of its size. Cached for a moment, so
    opening several menus in a row costs one picture."""
    global _last
    if win is None or not win.isVisible() or win.isMinimized():
        return None
    now = time.monotonic()
    if _last and _last[1] == id(win) and _last[2] == (win.width(), win.height()) and now - _last[0] < 1.2:
        return _last[3]
    try:
        pix = win.grab()
    except Exception:
        return None
    if pix.isNull():
        return None
    dpr = pix.devicePixelRatio() or 1.0
    img = pix.toImage()
    w, h = img.width(), img.height()
    step = max(2, int(BLUR * dpr))
    tiny = img.scaled(max(1, w // step), max(1, h // step), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    try:
        tiny = _saturate(tiny, SATURATE)
    except Exception:
        pass
    soft = tiny.scaled(max(1, w // 3), max(1, h // 3), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    _last = (now, id(win), (win.width(), win.height()), soft)
    return soft


def forget() -> None:
    global _last
    _last = None


def window_behind(widget):
    """The window a pop-up floats over: its parent's window, else the active one, else Anki's."""
    me = widget.window()
    par = widget.parentWidget()
    for cand in (par.window() if par is not None else None, QApplication.activeWindow(), mw):
        if cand is not None and cand is not me and cand.isVisible():
            return cand
    return None


def _key(widget) -> int:
    """The pop-up's Qt object (menus Qt made itself get a new Python wrapper each time)."""
    try:
        from aqt import sip

        return int(sip.unwrapinstance(widget))
    except Exception:
        return id(widget)


def snapshot(widget, win=None):
    """Take the picture behind `widget` now (as it opens), for every paint until it closes."""
    win = win if win is not None else window_behind(widget)
    soft = blurred(win) if win is not None else None
    _snap.pop(_key(widget), None)
    _snap[_key(widget)] = (win, (win.width(), win.height()) if win is not None else None, soft)
    while len(_snap) > 8:   # (a pop-up deleted without hiding)
        _snap.pop(next(iter(_snap)))
    return win, soft


def drop(widget) -> None:
    _snap.pop(_key(widget), None)


def _held(widget, win):
    """The picture taken when `widget` opened, while the window behind it is unchanged."""
    h = _snap.get(_key(widget))
    if h is not None:
        try:
            w0 = h[0]
            same = win is None or (w0 is not None and _key(win) == _key(w0))
            if same and (w0 is None or (w0.isVisible() and (w0.width(), w0.height()) == h[1])):
                return w0, h[2]
        except RuntimeError:   # that window has closed
            pass
    return snapshot(widget, win)   # first paint before Show, or the window behind changed


def paint(widget, p: dict, radius: float = 14.0, alpha: float = 0.66, edge: bool = True, win=None) -> None:
    """Paint frosted glass across `widget`; call it from the widget's Paint event.
    `p` is Lumen's palette (browser_skin.palette())."""
    painter = QPainter(widget)
    try:
        draw(painter, widget, QRectF(widget.rect()), p, radius, alpha, edge, win)
    finally:
        painter.end()


def draw(painter, widget, full, p: dict, radius: float = 14.0, alpha: float = 0.66, edge: bool = True, win=None) -> None:
    """The glass itself, with a painter you already have (it may be scaled, or paint into a picture: the
    Remote chooser draws its glass this way as it grows from the button). `full` is in `widget`'s coordinates."""
    win, soft = _held(widget, win)
    painter.save()
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        shape = QPainterPath()
        if radius:
            shape.addRoundedRect(full.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
        else:
            shape.addRect(full)
        base = QColor(p["surf"])
        if radius and not widget.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground):
            painter.fillRect(full, base)   # a solid window: its corners are cut by its mask, never left unpainted
        painter.setClipPath(shape)
        painter.fillRect(full, base)   # solid wherever there's nothing behind to see
        tint = QColor(base)
        if soft is not None:
            # where this pop-up sits on that window, in the blurred picture's pixels
            tl = win.mapFromGlobal(widget.mapToGlobal(full.topLeft().toPoint()))
            sx, sy = soft.width() / max(1, win.width()), soft.height() / max(1, win.height())
            src = QRectF(tl.x() * sx, tl.y() * sy, full.width() * sx, full.height() * sy)
            painter.drawImage(full, soft, src)
            tint.setAlphaF(alpha)
        painter.fillRect(full, tint)
        painter.setClipping(False)
        if edge and radius:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(p["border"]), 1.0))
            painter.drawPath(shape)
        if radius:   # a hair of light along the top edge, where light catches the material
            hi = QColor(255, 255, 255, 22 if p.get("dark") else 150)
            painter.setPen(QPen(hi, 1.0))
            painter.drawLine(QPointF(full.left() + radius * 0.9, full.top() + 1.5), QPointF(full.right() - radius * 0.9, full.top() + 1.5))
    finally:
        painter.restore()
