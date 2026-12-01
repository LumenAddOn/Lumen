"""Anki's own pop-ups in Lumen's design language.

* Dialogs, message boxes, menus, tooltips and Anki's little toasts get Lumen's
  palette, rounded controls and an accent default button. This goes through
  Anki's official `style_did_init` hook, so it's appended to Anki's own style
  and re-applied whenever the theme changes.
* Deck names stop looking like "AnKing::Step1::Cardio": the Choose-deck list
  shows each deck's own name with its path underneath, and the Add window's
  deck button and the Browser's Deck column use "›".
"""

from __future__ import annotations

import sys

from aqt import gui_hooks, mw
from aqt.qt import (QAbstractButton, QAbstractSpinBox, QApplication, QColor, QComboBox, QDialog, QEvent, QFont, QGroupBox, QLabel, QLineEdit,
                    QMenu, QMessageBox, QObject, QPainter, QPainterPath, QPoint, QPropertyAnimation, QRectF, QRegion, QSize, QStyle,
                    QStyledItemDelegate, Qt, QTimer, QWidget)

from .util import conf, conf_get

SEP = " › "


def _on() -> bool:
    return bool(conf_get("restyle_ui", True))


def _p() -> dict:
    from .browser_skin import palette

    return palette()


def _page_dark() -> bool:
    """Is Lumen's own theme dark right now (a dark theme, a dark picture, or Follow Anki in night mode)? Tooltips
    float over Lumen's pages, so they take the page's light or dark, not Anki's (which Anki's windows follow)."""
    try:
        from .util import active_picture, effective_theme

        t = effective_theme()
        if t == "custom":
            return bool(active_picture().get("dark"))
        if t in ("midnight", "forest", "fjord"):
            return True
        if t == "system":
            from aqt.theme import theme_manager

            return bool(theme_manager.night_mode)
        return False
    except Exception:
        return False


def _tip_p() -> dict:
    from .browser_skin import palette

    return palette(night=_page_dark())


# ------------------------------------------------------------------ one stylesheet for every pop-up
def _icon(name: str, body: str) -> str:
    """A small SVG for the stylesheet (QSS can only load images from files)."""
    import os

    folder = os.path.join(mw.addonManager.addonsFolder(__name__.split(".")[0]), "user_files", "qss")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{name}.svg")
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(f'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">{body}</svg>')
    return path.replace("\\", "/")


def _rgba(color: str, a: float) -> str:
    h = color.lstrip("#")
    return f"rgba({int(h[0:2], 16)}, {int(h[2:4], 16)}, {int(h[4:6], 16)}, {a})"


def controls_qss(p: dict) -> str:
    """Tabs, group boxes, checkboxes, radio buttons, combo boxes, scrollbars, table
    headers and progress bars, in the same language as Lumen's own pages."""
    ink, fg2 = p["ink"].lstrip("#"), p["fg2"].lstrip("#")
    check = _icon(f"check_{ink}", f'<path d="M4 8.4l2.6 2.6L12 5.6" fill="none" stroke="{p["ink"]}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>')
    dash = _icon(f"dash_{ink}", f'<path d="M4.5 8h7" stroke="{p["ink"]}" stroke-width="2" stroke-linecap="round"/>')
    down = _icon(f"down_{fg2}", f'<path d="M4 6l4 4 4-4" fill="none" stroke="{p["fg2"]}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>')
    edge = _rgba(p["fg"], 0.28)
    return f"""
QDialog QTabWidget::pane {{ border: 0; background: transparent; top: 2px; }}
QDialog QTabWidget::tab-bar {{ alignment: center; }}
QDialog QTabBar {{ qproperty-elideMode: ElideNone; }}
QDialog QTabBar::tab, QDialog QTabBar::tab:first, QDialog QTabBar::tab:last, QDialog QTabBar::tab:!first {{
    border-radius: 7px; padding: 5px 13px; margin: 0 1px 4px; min-width: 0; }}
QDialog QTabBar::tab:!selected {{ background: transparent; color: {p['fg2']}; border: 1px solid transparent; }}
QDialog QTabBar::tab:!selected:hover {{ background: {p['hover']}; color: {p['fg']}; }}
QDialog QTabBar::tab:selected, QDialog QTabBar::tab:selected:hover {{ background: {p['surf']}; color: {p['fg']}; border: 1px solid {p['border']}; }}
QDialog QGroupBox {{ background: {p['surf']}; border: 1px solid {p['border']}; border-radius: 12px; margin-top: 1.5em; padding: 10px 8px 6px; }}
QDialog QGroupBox::title {{ subcontrol-origin: margin; subcontrol-position: top left; left: 8px; padding: 0 4px; color: {p['fg']}; }}
QDialog QCheckBox::indicator, QDialog QGroupBox::indicator {{ width: 16px; height: 16px; border-radius: 5px; border: 1px solid {edge}; background: {p['input']}; }}
QDialog QCheckBox::indicator:hover {{ border-color: {p['acc']}; }}
QDialog QCheckBox::indicator:checked, QDialog QGroupBox::indicator:checked {{ background: {p['acc']}; border-color: {p['acc']}; image: url({check}); }}
QDialog QCheckBox::indicator:indeterminate {{ background: {p['acc']}; border-color: {p['acc']}; image: url({dash}); }}
QDialog QCheckBox::indicator:disabled {{ background: {p['hover']}; border-color: {p['border']}; }}
QDialog QRadioButton::indicator {{ width: 16px; height: 16px; border-radius: 9px; border: 1px solid {edge}; background: {p['input']}; }}
QDialog QRadioButton::indicator:hover {{ border-color: {p['acc']}; }}
QDialog QRadioButton::indicator:checked {{ width: 8px; height: 8px; border: 5px solid {p['acc']}; background: {p['ink']}; }}
QDialog QComboBox {{ padding-right: 26px; }}
QDialog QComboBox:!editable, QDialog QComboBox::drop-down:editable {{ background: {p['surf']}; border-bottom: 1px solid {p['border']}; }}
QDialog QComboBox:!editable:hover {{ background: {p['hover']}; }}
QDialog QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; width: 24px; border: 0; background: transparent; }}
QDialog QComboBox::down-arrow {{ image: url({down}); width: 12px; height: 12px; }}
QComboBoxPrivateContainer {{ background: transparent; border: 0; padding: 0; margin: 0; }}
QComboBoxPrivateContainer QAbstractItemView {{ background: transparent; color: {p['fg']}; border: 0; padding: 4px; outline: 0;
    selection-background-color: {p['soft']}; selection-color: {p['fg']}; }}
QComboBoxPrivateContainer QAbstractItemView::item {{ padding: 4px 8px; border-radius: 6px; color: {p['fg']}; }}
QComboBoxPrivateContainer QAbstractItemView::item:hover {{ background: {p['hover']}; }}
QComboBoxPrivateContainer QAbstractItemView::item:selected {{ background: {p['acc']}; color: {p['ink']}; }}
QDialog QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px 1px; }}
QDialog QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 1px 2px; }}
QDialog QScrollBar::handle {{ background: {_rgba(p['fg'], 0.22)}; border-radius: 4px; min-height: 28px; min-width: 28px; }}
QDialog QScrollBar::handle:hover {{ background: {_rgba(p['fg'], 0.34)}; }}
QDialog QScrollBar::add-line, QDialog QScrollBar::sub-line {{ width: 0; height: 0; border: 0; background: transparent; }}
QDialog QScrollBar::add-page, QDialog QScrollBar::sub-page {{ background: transparent; }}
QDialog QHeaderView::section {{ background: {p['bg']}; color: {p['fg2']}; border: 0; border-bottom: 1px solid {p['border']}; padding: 5px 8px; }}
QDialog QTableView, QDialog QTableWidget {{ background: {p['surf']}; color: {p['fg']}; border: 1px solid {p['border']}; border-radius: 10px; gridline-color: {p['border']};
    selection-background-color: {p['soft']}; selection-color: {p['fg']}; }}
QProgressBar {{ background: {p['hover']}; color: {p['fg']}; border: 0; border-radius: 4px; text-align: center; min-height: 8px; }}
QProgressBar::chunk {{ background: {p['acc']}; border-radius: 4px; }}
"""


def qss(p: dict) -> str:
    field = f"background: {p['surf']}; color: {p['fg']}; border: 1px solid {p['border']}; border-radius: 8px; padding: 5px 8px; selection-background-color: {p['acc']}; selection-color: {p['ink']};"
    return f"""
QDialog, QMessageBox, QInputDialog {{ background: {p['bg']}; color: {p['fg']}; }}
QDialog QLabel, QMessageBox QLabel {{ color: {p['fg']}; }}
QMessageBox QLabel#qt_msgbox_label {{ font-size: 14px; font-weight: 600; }}
QMessageBox QLabel#qt_msgbox_informativelabel {{ color: {p['fg2']}; }}
QDialog QPushButton, QMessageBox QPushButton {{
    background: {p['surf']}; color: {p['fg']}; border: 1px solid {p['border']}; border-radius: 8px;
    padding: 5px 16px; min-height: 20px; min-width: 64px; font-weight: 500;
}}
QDialog QPushButton:hover, QMessageBox QPushButton:hover {{ background: {p['hover']}; }}
QDialog QPushButton:pressed, QMessageBox QPushButton:pressed {{ background: {p['soft']}; }}
QDialog QPushButton:default, QMessageBox QPushButton:default {{ background: {p['acc']}; color: {p['ink']}; border: 1px solid {p['acc']}; font-weight: 600; }}
QDialog QPushButton:disabled, QMessageBox QPushButton:disabled {{ color: {p['fg2']}; }}
QDialog QLineEdit, QDialog QSpinBox, QDialog QDoubleSpinBox, QDialog QPlainTextEdit, QDialog QTextEdit, QDialog QComboBox {{ {field} }}
QDialog QLineEdit:focus, QDialog QSpinBox:focus, QDialog QPlainTextEdit:focus, QDialog QTextEdit:focus, QDialog QComboBox:focus {{ border: 1px solid {p['acc']}; }}
QDialog QListWidget, QDialog QListView, QDialog QTreeWidget, QDialog QTreeView {{
    background: {p['surf']}; color: {p['fg']}; border: 1px solid {p['border']}; border-radius: 10px; padding: 4px; outline: 0;
}}
QDialog QListWidget::item, QDialog QListView::item {{ padding: 4px 8px; border-radius: 6px; }}
QDialog QListWidget::item:selected, QDialog QListView::item:selected, QDialog QTreeView::item:selected {{ background: {p['soft']}; color: {p['fg']}; }}
QDialog QCheckBox, QDialog QRadioButton, QDialog QGroupBox {{ color: {p['fg']}; }}
QMenu {{ background: transparent; color: {p['fg']}; border: 0; border-radius: 12px; padding: 6px; }}
QMenu::item {{ padding: 5px 24px 5px 12px; border-radius: 6px; }}
QMenu::item:selected {{ background: {p['acc']}; color: {p['ink']}; }}
QMenu::item:disabled {{ color: {p['fg2']}; }}
QMenu::separator {{ height: 1px; background: {p['border']}; margin: 4px 8px; }}
QToolTip {{ background: transparent; color: {_tip_p()['fg']}; border: 0; border-radius: 10px; padding: 5px 10px; }}
CustomLabel {{ background: transparent; color: {p['fg']}; border: 0; font-weight: 600; }}
QDialog#lumenStudyDeck QListWidget {{ padding: 6px; }}
"""


def on_style(buf: str) -> str:
    # (Explain is a floating bubble now, not a dock: the main window has no splitter of Lumen's to restyle.)
    if not _on():
        return buf
    try:
        p = _p()
        out = buf + qss(p)
    except Exception:
        return buf
    try:
        out += controls_qss(p)   # needs the add-on folder for its icons
    except Exception:
        pass
    return out


def refresh() -> None:
    """Re-apply Anki's style (with ours appended) after a Lumen theme change."""
    try:
        from aqt.theme import theme_manager

        # apply_style() returns early unless light/dark changed, so rebuild the
        # stylesheet directly (this still runs Anki's style_did_init hook).
        theme_manager._apply_style(mw.app)
    except Exception:
        try:
            from aqt.theme import theme_manager
            theme_manager.apply_style()
        except Exception:
            pass


# ------------------------------------------------------------------ toasts: rounded, fading
_WATCH = {QEvent.Type.Polish, QEvent.Type.Show, QEvent.Type.Paint, QEvent.Type.Move, QEvent.Type.Hide, QEvent.Type.Resize}
# On Windows a see-through window needs to be frameless as well, or its rounded corners show black
# (and flash when a fade ends). Anki's toasts get their native window before Lumen sees them, too
# late to change, so there they're square glass.
_WIN = sys.platform == "win32"
_MAC = sys.platform == "darwin"
_toast_n = 0


def _mask(widget) -> None:
    """Cut a glass pop-up's window to its rounded shape. Painting round corners only works where the window is
    see-through, and the system adds its own square frame or shadow in places (macOS draws a rectangular shadow
    around a tooltip, Windows can't make a window see-through once it exists), so the window itself is made
    round. Where the window is see-through the cut sits just outside the painted edge, keeping it smooth."""
    try:
        spec = widget.property("lumenGlass")
        if not spec or not widget.isWindow():
            return
        r = float(str(spec).split(",")[0])
        w, h = widget.width(), widget.height()
        if r <= 0 or w < 4 or h < 4:
            widget.clearMask()
            return
        see_through = bool(widget.property("lumenSeeThrough"))
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, w, h), max(1.0, r - (1.0 if see_through else 0.0)), max(1.0, r - (1.0 if see_through else 0.0)))
        widget.setMask(QRegion(path.toFillPolygon().toPolygon()))
    except Exception:
        pass


def _mask_soon(widget) -> None:
    """Again once Qt has finished resizing it (menus and tooltips set their own mask in their resize handling)."""
    def go() -> None:
        try:
            from aqt import sip

            if not sip.isdeleted(widget):
                _mask(widget)
        except Exception:
            pass
    QTimer.singleShot(0, go)


def _round_rows(container) -> None:
    """A combo box's rows drawn like a menu's: inset and rounded. Qt's own combo rows ignore the style sheet, so
    plain combo boxes get the standard row painter (one with its own row painter keeps it)."""
    try:
        if container.metaObject().className() != "QComboBoxPrivateContainer":
            return
        combo = container.parentWidget()
        if isinstance(combo, QComboBox) and combo.itemDelegate() is not None \
                and combo.itemDelegate().metaObject().className() == "QComboMenuDelegate":
            combo.setItemDelegate(QStyledItemDelegate(combo))
    except Exception:
        pass


def _popup_list(w) -> bool:
    """A drop-down list: a combo box's list or a search box's suggestions (Qt draws them as plain rectangles)."""
    try:
        if not w.isWindow() or w.windowType() != Qt.WindowType.Popup or isinstance(w, QMenu):
            return False
        name = w.metaObject().className()
        if name == "QComboBoxPrivateContainer":
            return True
        from aqt.qt import QAbstractItemView

        return isinstance(w, QAbstractItemView)
    except Exception:
        return False


def _plain(html_text: str) -> str:
    """A toast's HTML as plain lines (never injected as markup)."""
    import html
    import re

    s = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d)>", "\n", html_text or "")
    s = html.unescape(re.sub(r"<[^>]+>", "", s))
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in s.split("\n")]
    return "\n".join(ln for ln in lines if ln)


def _inpage_ok() -> bool:
    try:
        return (mw.isVisible() and not mw.isMinimized() and mw.state in ("deckBrowser", "overview", "review")
                and mw.web is not None and mw.web.isVisible())
    except Exception:
        return False


def _hide_inpage(tid: int) -> None:
    try:
        mw.web.eval(f"window.lumenToast && lumenToast.hide({tid});")
    except Exception:
        pass


def _glass(widget, radius: float, alpha: float, edge: bool = True) -> None:
    widget.setProperty("lumenGlass", f"{radius},{alpha},{int(edge)}")
    widget.update()


def _qt_toast(lab) -> None:
    """A toast over some other window: glass, centred along the bottom, fading in."""
    _glass(lab, 14.0, 0.62)   # (on Windows the window is cut round instead: _mask)
    _mask(lab)
    try:
        aw = lab.parentWidget().window() if lab.parentWidget() is not None else None
        if aw is not None and lab.x() == aw.mapToGlobal(QPoint(0, 0)).x():   # Anki's default spot: the left edge
            lab.move(aw.mapToGlobal(QPoint((aw.width() - lab.width()) // 2, 0)).x(), lab.y())
        _snapshot(lab)   # after the move: the picture behind is taken once, here
        lab.setWindowOpacity(0.0)
        a = QPropertyAnimation(lab, b"windowOpacity", lab)
        a.setDuration(180)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        a.start()
    except Exception:
        pass


def _toast(lab) -> None:
    """Anki's toasts (aqt.utils.tooltip's CustomLabel). Over the main window they show
    inside the page as a true glass bubble; Anki's own label stays (invisible, out of the
    way) only to keep time, and the bubble leaves when Anki would have closed it."""
    global _toast_n
    import json

    win = lab.parentWidget().window() if lab.parentWidget() is not None else None
    text = _plain(lab.text())
    if win is not mw or not text or not _inpage_ok():
        return _qt_toast(lab)
    _toast_n += 1
    tid = _toast_n
    lab.setWindowOpacity(0.0)
    lab.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
    home = lab.pos()
    lab.move(-20000, -20000)
    try:
        lab.destroyed.connect(lambda *_: _hide_inpage(tid))
    except Exception:
        pass

    def shown(ok) -> None:
        if ok:
            return
        try:   # this page can't show it: put Anki's label back, as glass
            from aqt import sip

            if not sip.isdeleted(lab):
                lab.move(home)
                lab.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
                _qt_toast(lab)
        except Exception:
            pass

    mw.web.page().runJavaScript(f"window.lumenToast ? (lumenToast({json.dumps(text)}, {tid}), 1) : 0", shown)


def _snapshot(widget) -> None:
    """Take the picture behind a glass pop-up once, as it opens (never while it paints)."""
    try:
        from . import frost

        frost.snapshot(widget)
    except Exception:
        pass


# ------------------------------------------------------------------ no cut-off text
# Lumen's controls are roomier than Qt's defaults (padding, a bold message line), and Anki's
# dialogs were laid out for the defaults: some pin a button's or label's height or width in their
# .ui file, reopen at a size saved earlier, or (a Qt quirk) don't grow for a label that wraps onto
# more lines. On Windows, with its own font sizes and scaling, that's where text gets cut. So once
# a dialog is on screen, anything too small for its own text gets the room it asks for, and the
# window grows to hold it (never past the screen).
_FIT_KINDS = (QLabel, QAbstractButton, QLineEdit, QAbstractSpinBox, QComboBox, QGroupBox)
_SLACK = 220   # px: grow a control by at most this much (more means it was squeezed on purpose)


def _needs(w) -> tuple[int, int]:
    """(width, height) this control needs for its text, or 0 where it already has enough."""
    hint = w.sizeHint()
    if not hint.isValid():
        return 0, 0
    need_w = need_h = 0
    if isinstance(w, QLabel) and w.wordWrap():
        if w.hasHeightForWidth():
            hfw = w.heightForWidth(w.width())
            if hfw > w.height():
                need_h = hfw
        return 0, need_h
    if isinstance(w, QLabel) and (w.pixmap() is not None and not w.pixmap().isNull()):
        return 0, 0
    if hint.width() > w.width() and hint.width() - w.width() <= _SLACK:
        need_w = hint.width()
    if hint.height() > w.height() and hint.height() - w.height() <= _SLACK:
        need_h = hint.height()
    return need_w, need_h


def fit(win) -> bool:
    """Give every label, button and field in this window the room its text needs. True if anything grew."""
    try:
        from aqt import sip

        if win is None or sip.isdeleted(win) or not win.isVisible():
            return False
        grew = False
        for w in win.findChildren(QWidget):
            if not isinstance(w, _FIT_KINDS) or not w.isVisible() or w.window() is not win:
                continue
            need_w, need_h = _needs(w)
            if need_w:
                if w.maximumWidth() < need_w:
                    w.setMaximumWidth(need_w)
                if w.minimumWidth() < need_w:
                    w.setMinimumWidth(need_w)
                grew = True
            if need_h:
                if w.maximumHeight() < need_h:
                    w.setMaximumHeight(need_h)
                if w.minimumHeight() < need_h:
                    w.setMinimumHeight(need_h)
                grew = True
        if not grew:
            return False
        if isinstance(win, QMessageBox):
            win.setText(win.text())   # Qt sizes a message box itself (a fixed size), from its current fonts
            return True
        lay = win.layout()
        if lay is not None:
            lay.invalidate()
            lay.activate()
        want = win.size().expandedTo(win.minimumSizeHint())
        scr = win.screen().availableGeometry() if win.screen() is not None else None
        if scr is not None:
            want = want.boundedTo(scr.size())
        if want != win.size():
            win.resize(want)
            if scr is not None:   # keep it on screen
                g = win.frameGeometry()
                dx = min(0, scr.right() - g.right()) or max(0, scr.left() - g.left())
                dy = min(0, scr.bottom() - g.bottom()) or max(0, scr.top() - g.top())
                if dx or dy:
                    win.move(win.x() + dx, win.y() + dy)
        return True
    except Exception:
        return False


def _fit_soon(win) -> None:
    QTimer.singleShot(0, lambda: fit(win))     # once Qt has laid it out
    QTimer.singleShot(120, lambda: fit(win))   # and again after Anki's own late tweaks (saved sizes, fonts)


def _is_tip(w) -> bool:
    """A hover tooltip: Qt's own QTipLabel window, used for widget tooltips and for the
    title attributes in web views. It's glassed like a menu, with a smaller radius; its
    text and timing stay Qt's (and Anki's)."""
    try:
        return w.metaObject().className() == "QTipLabel"
    except Exception:
        return False


class _Polish(QObject):
    """Anki's pop-ups in Lumen's glass: toasts, menus, tooltips and message boxes get a
    frosted background (frost.py), and toasts over the main window move into the page."""

    def eventFilter(self, obj, ev) -> bool:
        t = ev.type()
        if t not in _WATCH:
            return False
        if t == QEvent.Type.Paint:
            spec = obj.property("lumenGlass") if obj.isWidgetType() else None
            if spec:
                try:
                    from . import frost

                    r, a, e = spec.split(",")
                    frost.paint(obj, _tip_p() if _is_tip(obj) else _p(), float(r), float(a), e == "1")
                except Exception:
                    pass
            return False
        if not obj.isWidgetType():   # (cheap checks first: this sees every event in the app)
            return False
        if t == QEvent.Type.Resize:
            if obj.property("lumenGlass") and obj.isWindow():
                _mask(obj)
                _mask_soon(obj)
            return False
        if t == QEvent.Type.Hide:
            if obj.property("lumenGlass"):
                try:
                    from . import frost

                    frost.drop(obj)   # menus are reused: the next opening takes a new picture
                except Exception:
                    pass
            return False
        if t == QEvent.Type.Show and isinstance(obj, QDialog) and obj.isWindow() and _on():
            _fit_soon(obj)
        toast = type(obj).__name__ == "CustomLabel"
        menu = not toast and t != QEvent.Type.Move and (isinstance(obj, QMenu) or _is_tip(obj) or _popup_list(obj))   # (moves come often)
        box = not toast and not menu and isinstance(obj, QMessageBox) and obj.isWindow()
        if not (toast or menu or box) or not _on():
            return False
        if toast:
            if t == QEvent.Type.Polish:
                if not _WIN:
                    obj.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
                    obj.setProperty("lumenSeeThrough", True)
            elif t == QEvent.Type.Show:
                _toast(obj)
        elif menu:
            if t == QEvent.Type.Polish:
                radius = 10.0 if (_is_tip(obj) or _popup_list(obj)) else 12.0
                _round_rows(obj)
                if not obj.isWindow():
                    return False
                if obj.testAttribute(Qt.WidgetAttribute.WA_WState_Created):
                    _glass(obj, radius, 0.72)   # already on screen natively: solid glass, cut round (_mask)
                    return False
                if _WIN or _MAC:
                    # No system frame or shadow: Windows needs that for a see-through window, and macOS draws its
                    # shadow as a rectangle around a tooltip's rounded glass. The glass's own edge outlines it.
                    f = obj.windowFlags()
                    want = f | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint
                    if want != f:
                        obj.setWindowFlags(want)
                obj.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)  # round corners, glass behind
                obj.setProperty("lumenSeeThrough", True)
                _glass(obj, radius, 0.72)
            elif t == QEvent.Type.Show and obj.property("lumenGlass"):
                _mask(obj)
                _snapshot(obj)
        elif box:
            if t == QEvent.Type.Show:
                _glass(obj, 0.0, 0.76, False)
                _snapshot(obj)
            elif t == QEvent.Type.Move and obj.property("lumenGlass"):
                obj.update()   # the glass shows what's behind its new spot (from the same picture)
        return False


# ------------------------------------------------------------------ deck names
ROLE = Qt.ItemDataRole.UserRole + 7   # per-row tree info: {"depth", "kids", "open", "dim"}
INDENT, CHEV = 16, 14


class DeckDelegate(QStyledItemDelegate):
    """A deck tree row: indented by depth, a chevron on folders, the deck's own name."""

    def __init__(self, view) -> None:
        super().__init__(view)
        self.view = view
        self.p = _p()

    def sizeHint(self, option, index) -> QSize:
        return QSize(option.rect.width(), 32)

    @staticmethod
    def chevron_rect(rect, depth: int) -> QRectF:
        return QRectF(rect.left() + 6 + depth * INDENT, rect.center().y() - CHEV / 2, CHEV, CHEV)

    def paint(self, painter: QPainter, option, index) -> None:
        name = index.data() or ""
        info = index.data(ROLE) or {}
        depth, kids, opened, dim = info.get("depth", 0), info.get("kids", 0), info.get("open", False), info.get("dim", False)
        leaf = name.split("::")[-1]
        p = self.p
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(option.rect).adjusted(2, 1, -2, -1)
        sel = bool(option.state & QStyle.StateFlag.State_Selected)
        hov = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if sel or hov:
            painter.setPen(Qt.PenStyle.NoPen)
            c = QColor(p["acc"] if sel else p["hover"])
            if sel:
                c.setAlpha(46)
            painter.setBrush(c)
            painter.drawRoundedRect(r, 8, 8)
        ch = self.chevron_rect(option.rect, depth)
        fg2 = QColor(p["fg2"])
        from aqt.qt import QPen
        if kids:   # the disclosure chevron: › closed, ⌄ open
            pen = QPen(fg2 if not sel else QColor(p["fg"]))   # a fresh pen: the highlight above turned the pen off
            pen.setWidthF(1.7)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            cx, cy = ch.center().x(), ch.center().y()
            from aqt.qt import QPointF
            if opened:
                painter.drawPolyline([QPointF(cx - 4, cy - 2), QPointF(cx, cy + 2.5), QPointF(cx + 4, cy - 2)])
            else:
                painter.drawPolyline([QPointF(cx - 2, cy - 4), QPointF(cx + 2.5, cy), QPointF(cx - 2, cy + 4)])
        # folder / deck glyph
        g = QRectF(ch.right() + 4, r.center().y() - 7, 14, 14)
        acc = QColor(p["acc"])
        if kids:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(acc)
            painter.drawRoundedRect(QRectF(g.left(), g.top() + 2, 14, 11), 3, 3)
            painter.drawRoundedRect(QRectF(g.left(), g.top(), 7, 4), 1.5, 1.5)
        else:
            pen = QPen(fg2)
            pen.setWidthF(1.5)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(g.left() + 1.5, g.top(), 11, 14), 2.5, 2.5)
        x = g.right() + 9
        f = QFont(option.font)
        f.setWeight(QFont.Weight.DemiBold if (sel or kids) else QFont.Weight.Normal)
        painter.setFont(f)
        painter.setPen(QColor(p["fg2"] if dim else p["fg"]))
        right = r.right() - 8
        if kids and not opened:   # how many subdecks are tucked inside
            small = QFont(option.font)
            small.setPointSizeF(max(7.0, option.font.pointSizeF() - 1.5))
            painter.save()
            painter.setFont(small)
            painter.setPen(fg2)
            painter.drawText(QRectF(right - 40, r.top(), 40, r.height()), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, str(kids))
            painter.restore()
            right -= 46
        el = painter.fontMetrics().elidedText(leaf, Qt.TextElideMode.ElideRight, int(right - x))
        painter.drawText(QRectF(x, r.top(), right - x, r.height()), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, el)
        painter.restore()


class _TreeInput(QObject):
    """Chevron clicks, and → / ← to open and close folders."""

    def __init__(self, dlg) -> None:
        super().__init__(dlg)
        self.dlg = dlg

    def eventFilter(self, obj, ev) -> bool:
        dlg = self.dlg
        lst = dlg.form.list
        if ev.type() == QEvent.Type.MouseButtonPress and obj is lst.viewport():
            idx = lst.indexAt(ev.position().toPoint() if hasattr(ev, "position") else ev.pos())
            info = idx.data(ROLE) if idx.isValid() else None
            if info and info.get("kids"):
                rect = lst.visualRect(idx)
                ch = DeckDelegate.chevron_rect(rect, info["depth"]).adjusted(-6, -8, 6, 8)
                x = ev.position().x() if hasattr(ev, "position") else ev.pos().x()
                if x <= ch.right():
                    _toggle(dlg, idx.data(), None)
                    return True
        if ev.type() == QEvent.Type.KeyPress and ev.key() in (Qt.Key.Key_Right, Qt.Key.Key_Left):
            if obj is dlg.form.filter and dlg.form.filter.text():
                return False   # keys move the text cursor while you type
            item = lst.currentItem()
            if item is not None:
                info = item.data(ROLE) or {}
                name = item.text()
                if ev.key() == Qt.Key.Key_Right and info.get("kids") and not info.get("open"):
                    _toggle(dlg, name, True)
                    return True
                if ev.key() == Qt.Key.Key_Left:
                    if info.get("kids") and info.get("open"):
                        _toggle(dlg, name, False)
                    elif "::" in name:   # jump to the parent folder
                        dlg.redraw(dlg.filt, name.rsplit("::", 1)[0])
                    return True
        return False


def _open_set() -> set:
    return set(conf().get("deck_chooser_open") or [])


def _toggle(dlg, name: str, want_open) -> None:
    opened = dlg._lumen_open
    now = (name not in opened) if want_open is None else bool(want_open)
    (opened.add if now else opened.discard)(name)
    from .util import set_conf
    set_conf(deck_chooser_open=sorted(opened)[:400])   # remember for next time
    dlg.redraw(dlg.filt, name)


def _chooser_key():
    """Choose Deck's order, the same as the home deck list: names compared as Anki compares them with
    numbers by value ("9_anemia" before "10_x"), or your Custom order when that's chosen."""
    from .dashboard import _nat_key, _ranks, _saved_order, _sort_mode

    if _sort_mode() != "custom":
        return lambda n: [_nat_key(p) for p in n.split("::")]
    try:
        ids = {x.name: int(x.id) for x in mw.col.decks.all_names_and_ids()}
    except Exception:  # noqa: BLE001
        ids = {}
    ranks = {k: _ranks(v) for k, v in _saved_order().items()}

    def key(n: str) -> list:   # each level: saved decks first, in your order, then the rest by name
        parts, out, parent = n.split("::"), [], "root"
        for i, p in enumerate(parts):
            did = ids.get("::".join(parts[:i + 1]))
            pos = ranks.get(parent, {})
            out.append((0, pos[did], []) if did in pos else (1, 0, _nat_key(p)))
            parent = str(did) if did else "-"
        return out

    return key


def _tree_redraw(self, filt: str, focus=None) -> None:
    """Replacement for StudyDeck.redraw: the decks as a tree from the top-level folders down."""
    from aqt.qt import QAbstractItemView, QListWidgetItem

    self.filt, self.focus = filt, focus
    from .cram import DECK_NAME   # Cram's temporary session deck isn't offered
    names = [n for n in self.origNames if not n.startswith(DECK_NAME)]
    known = set(names)
    # every folder above an offered deck (even ones not offered themselves), and its direct children
    allnames = set(known)
    for n in names:
        parts = n.split("::")
        allnames.update("::".join(parts[:i]) for i in range(1, len(parts)))
    kids: dict[str, int] = {}
    for n in allnames:
        if "::" in n:
            parent = n.rsplit("::", 1)[0]
            kids[parent] = kids.get(parent, 0) + 1
    full = sorted(allnames, key=_chooser_key())
    if not hasattr(self, "_lumen_open"):
        self._lumen_open = _open_set()
        cur = focus or ""
        parts = cur.split("::")
        self._lumen_open.update("::".join(parts[:i]) for i in range(1, len(parts)))   # path to the current deck
    if filt:
        hits = [n for n in names if self._matches(n, filt)]
        show = set(hits)
        for h in hits:
            parts = h.split("::")
            show.update("::".join(parts[:i]) for i in range(1, len(parts)))
        visible = [n for n in full if n in show]
        opened = lambda n: True
        dim = lambda n: n not in hits
    else:
        def shown(n):
            parts = n.split("::")
            return all("::".join(parts[:i]) in self._lumen_open for i in range(1, len(parts)))
        visible = [n for n in full if shown(n)]
        opened = lambda n: n in self._lumen_open
        dim = lambda n: False
    self.names = visible
    lst = self.form.list
    lst.clear()
    for n in visible:
        it = QListWidgetItem(n)
        it.setData(ROLE, {"depth": n.count("::"), "kids": kids.get(n, 0), "open": opened(n), "dim": dim(n) or n not in known})
        if n not in known:   # a folder you can't pick here (only its decks)
            it.setFlags(Qt.ItemFlag.ItemIsEnabled)
        lst.addItem(it)
    if focus in visible:
        idx = visible.index(focus)
    else:
        idx = next((i for i, n in enumerate(visible) if n in known and (not filt or not dim(n))), 0)
    if visible:
        lst.setCurrentRow(idx)
        lst.scrollToItem(lst.item(idx), QAbstractItemView.ScrollHint.EnsureVisible)


def _patch_study_deck() -> None:
    """The Choose-deck dialog (Add window, Browse → Change Deck, Study Deck…) as a
    collapsible tree. Anki shows it from inside its constructor, so set up on
    the first redraw, which runs before that."""
    from aqt.studydeck import StudyDeck

    original = StudyDeck.redraw

    def redraw(self, filt, focus=None):
        if not _on():
            return original(self, filt, focus)
        if not getattr(self, "_lumen_styled", False):
            self._lumen_styled = True
            try:
                self.setObjectName("lumenStudyDeck")
                lst = self.form.list
                lst.setItemDelegate(DeckDelegate(lst))
                lst.setMouseTracking(True)
                self.form.filter.setPlaceholderText("Search decks…  (→ / ← open and close folders)")
                self._lumen_input = _TreeInput(self)
                lst.viewport().installEventFilter(self._lumen_input)
                lst.installEventFilter(self._lumen_input)
                self.form.filter.installEventFilter(self._lumen_input)
            except Exception:
                return original(self, filt, focus)
        try:
            _tree_redraw(self, filt, focus)
        except Exception:
            original(self, filt, focus)

    StudyDeck.redraw = redraw

    original_accept = StudyDeck.accept

    def accept(self) -> None:
        # a folder that's only there to hold decks can't be chosen: open it instead
        if getattr(self, "_lumen_styled", False):
            row = self.form.list.currentRow()
            if 0 <= row < len(self.names) and self.names[row] not in set(self.origNames):
                _toggle(self, self.names[row], True)
                return
        original_accept(self)

    StudyDeck.accept = accept


def _patch_deck_button() -> None:
    from aqt.deckchooser import DeckChooser

    original = DeckChooser._update_button_label

    def update(self) -> None:
        original(self)
        if _on():
            try:
                self.deck.setText(self.deck.text().replace("::", SEP))
            except Exception:
                pass

    DeckChooser._update_button_label = update


def _deck_column(item_id, is_note, row, columns) -> None:
    if not _on():
        return
    for i, col in enumerate(columns):
        if col in ("deck", "originalPosition") and i < len(row.cells) and "::" in row.cells[i].text:
            row.cells[i].text = row.cells[i].text.replace("::", SEP)


_polish = None


def setup() -> None:
    global _polish
    gui_hooks.style_did_init.append(on_style)
    gui_hooks.browser_did_fetch_row.append(_deck_column)
    _patch_study_deck()
    _patch_deck_button()
    _polish = _Polish()
    QApplication.instance().installEventFilter(_polish)
    if _on():
        # Qt's fade and slide-in for tooltips and menus play a square snapshot of the pop-up in a window of their
        # own, so the rounded glass showed as a rectangle while they ran.
        for eff in ("UI_FadeTooltip", "UI_AnimateTooltip", "UI_FadeMenu", "UI_AnimateMenu", "UI_AnimateCombo"):
            try:
                QApplication.setEffectEnabled(getattr(Qt.UIEffect, eff), False)
            except Exception:
                pass
    gui_hooks.main_window_did_init.append(refresh)  # in case Anki styled itself before we loaded
