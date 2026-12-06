"""Pip everywhere: a small Pip button in Anki's other windows (Browse, Add,
Stats, Profile & Insights) that opens Pip's chat in a little window of its own.

It's the same conversation as the bubbles and the ⌘K bar in the main window,
so you can start a request in one place and carry on in another. Ctrl/⌘+K
opens it too (except in Browse, where Anki already uses Ctrl+K to mark notes).
"""

from __future__ import annotations

from aqt import gui_hooks
from aqt.qt import (QBoxLayout, QByteArray, QEvent, QGridLayout, QHBoxLayout, QIcon, QKeySequence, QObject, QPixmap,
                    QPoint, QShortcut, QSize, Qt, QToolButton, QVBoxLayout, QWidget)
from aqt.webview import AnkiWebView

from .theme import head_snippet
from .util import WEB, key_label, look, theme_colors, window_theme

PIP_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 124">'
           '<ellipse cx="60" cy="116" rx="30" ry="5" fill="#000" opacity=".14"/>'
           '<path d="M60 36 C60 28 60 22 61 16" stroke="#3fae6a" stroke-width="3.2" stroke-linecap="round" fill="none"/>'
           '<path d="M61 18 C52 8 40 10 38 14 C44 22 54 22 61 18Z" fill="#5fd38d"/><path d="M61 18 C68 6 82 7 84 11 C78 20 68 21 61 18Z" fill="#7be0a3"/>'
           '<path d="M60 34 C88 34 104 54 104 78 C104 102 86 112 60 112 C34 112 16 102 16 78 C16 54 32 34 60 34Z" fill="{accent}"/>'
           '<ellipse cx="38" cy="86" rx="7" ry="4.2" fill="#ff7aa2" opacity=".45"/><ellipse cx="82" cy="86" rx="7" ry="4.2" fill="#ff7aa2" opacity=".45"/>'
           '<ellipse cx="47" cy="74" rx="5" ry="6.5" fill="#15161a"/><ellipse cx="73" cy="74" rx="5" ry="6.5" fill="#15161a"/>'
           '<circle cx="48.8" cy="71.5" r="1.7" fill="#fff"/><circle cx="74.8" cy="71.5" r="1.7" fill="#fff"/>'
           '<path d="M53 88 Q60 95 67 88" stroke="#15161a" stroke-width="2.6" stroke-linecap="round" fill="none"/></svg>')


# still pictures of the other assistants (Qt can't run the web animations)
ICONS = {
    "drift": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 124"><defs><radialGradient id="a" cx="50%" cy="30%" r="70%"><stop offset="0" stop-color="#fff" stop-opacity=".9"/><stop offset="1" stop-color="{accent}" stop-opacity=".45"/></radialGradient></defs><path d="M22 58 C22 18 98 18 98 58 Q90 66 82 58 Q74 66 66 58 Q58 66 50 58 Q42 66 34 58 Q28 64 22 58Z" fill="url(#a)"/><g fill="none" stroke="{accent}" stroke-width="3" stroke-linecap="round" opacity=".7"><path d="M34 62 C30 80 40 92 34 112"/><path d="M50 62 C46 82 56 94 50 114"/><path d="M66 62 C70 82 60 94 66 114"/><path d="M82 62 C86 80 76 92 82 112"/></g></svg>',
    "lotus": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 124"><defs><linearGradient id="a" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="{accent}"/><stop offset="1" stop-color="#ffd6ec"/></linearGradient></defs><g fill="url(#a)" stroke="#fff" stroke-opacity=".4"><path d="M60 62 C74 50 72 22 60 12 C48 22 46 50 60 62Z"/><path d="M60 62 C78 58 98 40 102 26 C86 26 64 44 60 62Z"/><path d="M60 62 C42 58 22 40 18 26 C34 26 56 44 60 62Z"/><path d="M60 62 C80 66 100 84 104 98 C88 98 66 80 60 62Z"/><path d="M60 62 C40 66 20 84 16 98 C32 98 54 80 60 62Z"/><path d="M60 62 C72 76 72 102 60 112 C48 102 48 76 60 62Z"/></g><circle cx="60" cy="62" r="10" fill="#ffd38a"/></svg>',
    "ember": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 124"><defs><radialGradient id="a"><stop offset="0" stop-color="#fff"/><stop offset=".3" stop-color="#ffc45a"/><stop offset="1" stop-color="#ffc45a" stop-opacity="0"/></radialGradient></defs><circle cx="60" cy="62" r="52" fill="#ffb84d" opacity=".12"/><circle cx="44" cy="44" r="14" fill="url(#a)"/><circle cx="78" cy="56" r="11" fill="url(#a)"/><circle cx="54" cy="84" r="12" fill="url(#a)"/><circle cx="86" cy="88" r="8" fill="url(#a)"/><circle cx="30" cy="72" r="7" fill="url(#a)"/></svg>',
    "dew": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 124"><defs><radialGradient id="a" cx="60%" cy="65%" r="70%"><stop offset="0" stop-color="#e6fffb"/><stop offset=".55" stop-color="{accent}" stop-opacity=".7"/><stop offset="1" stop-color="#0d2050" stop-opacity=".85"/></radialGradient></defs><path d="M60 10 C66 30 96 48 96 76 C96 98 80 112 60 112 C40 112 24 98 24 76 C24 48 54 30 60 10Z" fill="url(#a)" stroke="#fff" stroke-opacity=".6" stroke-width="2"/><ellipse cx="44" cy="64" rx="8" ry="5" fill="#fff" opacity=".9" transform="rotate(-35 44 64)"/></svg>',
    "orb": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 124"><defs><radialGradient id="a" cx="38%" cy="32%" r="75%"><stop offset="0" stop-color="#fff" stop-opacity=".85"/><stop offset=".25" stop-color="#ff4fd8"/><stop offset=".55" stop-color="{accent}"/><stop offset=".8" stop-color="#38f5d0"/><stop offset="1" stop-color="#070818"/></radialGradient></defs><circle cx="60" cy="62" r="46" fill="url(#a)"/></svg>',
    "pulse": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 124"><circle cx="60" cy="62" r="48" fill="#0e1022"/><path d="M18 62 C30 62 34 40 44 40 C54 40 54 84 64 84 C74 84 76 50 86 50 C94 50 96 62 102 62" fill="none" stroke="{accent}" stroke-width="6" stroke-linecap="round"/><path d="M18 62 C32 62 36 74 46 74 C56 74 58 46 68 46 C78 46 80 70 90 70 C96 70 98 62 102 62" fill="none" stroke="#ff4fd8" stroke-width="4" stroke-linecap="round" opacity=".8"/></svg>',
    "nebula": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 124"><defs><radialGradient id="a"><stop offset="0" stop-color="{accent}" stop-opacity=".55"/><stop offset="1" stop-color="{accent}" stop-opacity="0"/></radialGradient></defs><circle cx="60" cy="62" r="54" fill="url(#a)"/><g fill="#7fe9ff"><circle cx="60" cy="22" r="3"/><circle cx="36" cy="32" r="3.5"/><circle cx="84" cy="32" r="3.5"/><circle cx="24" cy="56" r="4"/><circle cx="96" cy="56" r="4"/><circle cx="28" cy="84" r="3.5"/><circle cx="92" cy="84" r="3.5"/><circle cx="48" cy="100" r="3"/><circle cx="74" cy="100" r="3"/><circle cx="60" cy="62" r="5" fill="#fff"/><circle cx="46" cy="50" r="4.5" fill="#ff4fd8"/><circle cx="76" cy="72" r="4.5" fill="{accent}"/><circle cx="70" cy="44" r="3.5"/><circle cx="44" cy="76" r="3.5"/></g></svg>',
    "mercury": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 124"><defs><linearGradient id="a" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#f7f9ff"/><stop offset=".35" stop-color="#a9b3c9"/><stop offset=".55" stop-color="#2a2f3d"/><stop offset=".75" stop-color="{accent}"/><stop offset="1" stop-color="#dfe6f5"/></linearGradient></defs><path fill="url(#a)" d="M60 16 C88 14 106 38 104 64 C102 92 84 110 58 108 C30 106 14 88 16 60 C18 34 34 18 60 16Z"/><ellipse cx="44" cy="40" rx="14" ry="9" fill="#fff" opacity=".8"/></svg>',
    "aura": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 124"><defs><linearGradient id="a" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{accent}"/><stop offset=".35" stop-color="#8b5cf6"/><stop offset=".65" stop-color="#ff4b6e"/><stop offset="1" stop-color="#ffaa50"/></linearGradient></defs><circle cx="60" cy="62" r="46" fill="#0a0b16"/><circle cx="60" cy="62" r="36" fill="none" stroke="url(#a)" stroke-width="10"/></svg>',
    "flux": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 124"><circle cx="60" cy="62" r="50" fill="#0b0c18"/><g fill="none" stroke-width="5" stroke-linecap="round"><ellipse cx="60" cy="62" rx="36" ry="16" stroke="{accent}" transform="rotate(30 60 62)"/><ellipse cx="60" cy="62" rx="36" ry="16" stroke="#ff4fd8" transform="rotate(-30 60 62)"/><ellipse cx="60" cy="62" rx="36" ry="16" stroke="#38f5d0" transform="rotate(90 60 62)"/></g></svg>',
}


def pip_icon() -> QIcon:
    from .theme import assistant_info

    svg = ICONS.get(assistant_info()["avatar"], PIP_SVG)
    pm = QPixmap()
    pm.loadFromData(QByteArray(svg.replace("{accent}", theme_colors(window_theme())[2]).encode()), "SVG")
    return QIcon(pm)


# ------------------------------------------------------------------ the window
class PipWindow(QWidget):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent, Qt.WindowType.Tool)
        from .theme import assistant_info
        self.setWindowTitle(assistant_info()["name"])
        self.setWindowIcon(pip_icon())
        bg = theme_colors()[0]
        self.setStyleSheet(f"PipWindow {{ background: {bg}; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.web = AnkiWebView(parent=self, title="lumen pip")
        from .theme import paint_view

        paint_view(self.web)   # no flash of Anki's default colour while it loads
        self.web.set_bridge_command(self.on_bridge, self)
        lay.addWidget(self.web)
        self.resize(380, 560)
        self.web.stdHtml(
            "<script>lumenAssist.openPanel();</script>",
            css=[f"{WEB}/lumen.css", f"{WEB}/assistant.css"],
            js=[f"{WEB}/lumen.js", f"{WEB}/avatars.js", f"{WEB}/assistant.js"],
            head=head_snippet("lumen-page lumen-panel lumen-pipwin"),
            context=self,
        )

    def on_bridge(self, cmd: str):
        if cmd == "lumen:pipwin:close":
            self.close()
        return None

    def place_near(self, anchor: QWidget) -> None:
        win = anchor.window()
        g = win.frameGeometry()
        x = g.right() - self.width() - 24
        y = g.bottom() - self.height() - 60
        self.move(max(g.left() + 8, x), max(g.top() + 8, y))


_win: PipWindow | None = None


def open_for(widget: QWidget) -> None:
    """Show Pip's window over the window `widget` belongs to."""
    global _win
    parent = widget.window()
    try:
        if _win is not None and _win.parent() is not parent:
            _win.close()
            _win.deleteLater()
            _win = None
    except RuntimeError:
        _win = None
    if _win is None:
        _win = PipWindow(parent)
        _win.place_near(widget)
    _win.show()
    _win.raise_()
    _win.activateWindow()
    _win.web.setFocus()


# ------------------------------------------------------------------ the button in other windows
class _Corner(QObject):
    """Keeps the floating Pip button in its corner as the window resizes."""

    def __init__(self, host: QWidget, button: QToolButton, right: int, bottom: int, left: bool) -> None:
        super().__init__(host)
        self.host, self.btn, self.right, self.bottom, self.left = host, button, right, bottom, left
        host.installEventFilter(self)
        self.place()

    def eventFilter(self, obj, ev) -> bool:
        if ev.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            self.place()
        return False

    def place(self) -> None:
        s = self.btn.size()
        x = self.right if self.left else self.host.width() - s.width() - self.right
        self.btn.move(QPoint(x, self.host.height() - s.height() - self.bottom))
        self.btn.raise_()


def _button_css() -> str:
    # (it sits in Anki's own Browse, Add and Stats windows: with Anki's own look, in Anki's own light or dark)
    bg, _fg, accent, border = theme_colors(window_theme())
    return (f"QToolButton#lumenPipButton {{ background: {bg}; border: 1px solid {border}; border-radius: 23px; }}"
            f"QToolButton#lumenPipButton:hover {{ border-color: {accent}; }}"
            f"QToolButton#lumenPipButton:pressed {{ background: {border}; }}"
            # with the keyboard on it (Tab; a click doesn't focus it), a ring in the accent, as Lumen's pages draw theirs
            f"QToolButton#lumenPipButton:focus {{ border: 2px solid {accent}; }}")


def _label(btn: QToolButton) -> None:
    """The button's tip and its name for a screen reader (it shows only a picture): your assistant's name now, and the
    key where it has one."""
    from .theme import assistant_info

    name = assistant_info()["name"]
    btn.setToolTip(f"Ask {name}" + (f" ({key_label('Ctrl+K')})" if getattr(btn, "_lumen_key", False) else ""))   # (⌘K on a Mac)
    btn.setAccessibleName(f"Ask {name}")


def follow_look() -> None:
    """The look changed: your assistant's buttons in Browse, Add and Stats windows already open show (and their Ctrl+K
    works) with Lumen's look or Lumen's tools, and hide with Anki's own look only, in the look's colours."""
    from aqt.qt import QApplication

    on = look() != "anki"
    for w in QApplication.topLevelWidgets():
        btn = getattr(w, "_lumen_pip_btn", None)
        if btn is None:
            continue
        try:
            btn.setVisible(on)
            sc = getattr(w, "_lumen_pip_sc", None)
            if sc is not None:
                sc.setEnabled(on)
        except RuntimeError:   # its window is gone
            pass
    refresh_buttons()


def refresh_buttons() -> None:
    """A new theme, picture, assistant look or name: the assistant buttons (Browse, Add, Stats, Profile) and Pip's own
    window follow it at once (they were drawn once, in the colours of the moment)."""
    from aqt.qt import QApplication

    icon = None
    for w in QApplication.topLevelWidgets():
        btn = getattr(w, "_lumen_pip_btn", None)
        if btn is None:
            continue
        try:
            icon = icon or pip_icon()
            btn.setIcon(icon)
            btn.setStyleSheet(_button_css())
            _label(btn)
        except RuntimeError:   # its window is gone
            pass
    if _win is not None:
        try:
            _win.setWindowIcon(icon or pip_icon())
            from .theme import paint_view

            paint_view(_win.web)
        except RuntimeError:
            pass


def _in_sidebar(browser: QWidget, btn: QToolButton) -> bool:
    """Browse: the button gets a footer of its own under the sidebar, in the window's bottom-left corner as before.
    Floating over the sidebar it hid the list's last rows for good (a list can't scroll past its end), and the
    Tags pane's; in the footer it covers nothing, and it hides and comes back with the sidebar. False (it floats, as
    elsewhere) when the sidebar isn't laid out as expected."""
    dock = getattr(browser, "sidebarDockWidget", None)
    box = dock.widget() if dock is not None else None
    lay = box.layout() if box is not None else None
    if not isinstance(lay, (QBoxLayout, QGridLayout)):
        return False
    foot = QWidget(box)
    foot.setObjectName("lumenPipFoot")
    row = QHBoxLayout(foot)
    m = lay.contentsMargins()
    # 14px in from the window's edges, as it sat before; an 8px gap under the list
    row.setContentsMargins(max(0, 14 - m.left()), max(0, 8 - max(0, lay.spacing())), 0, max(0, 14 - m.bottom()))
    row.setSpacing(0)
    row.addWidget(btn)
    row.addStretch(1)
    if isinstance(lay, QGridLayout):
        lay.addWidget(foot, lay.rowCount(), 0, 1, max(1, lay.columnCount()))
    else:
        lay.addWidget(foot)
    return True


def add_button(window: QWidget, right: int = 16, bottom: int = 16, left: bool = False, shortcut: bool = True,
               sidebar: bool = False) -> None:
    if look() == "anki" or getattr(window, "_lumen_pip_btn", None):   # (your assistant: Lumen's look or Lumen's tools)
        return
    btn = QToolButton(window)
    btn.setObjectName("lumenPipButton")
    btn.setIcon(pip_icon())
    btn.setIconSize(QSize(34, 34))
    btn.setFixedSize(46, 46)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn._lumen_key = shortcut
    _label(btn)
    btn.setStyleSheet(_button_css())
    btn.clicked.connect(lambda: open_for(btn))
    btn.show()
    window._lumen_pip_btn = btn
    if not (sidebar and _in_sidebar(window, btn)):
        window._lumen_pip_corner = _Corner(window, btn, right, bottom, left)
    if shortcut:
        sc = QShortcut(QKeySequence("Ctrl+K"), window)
        sc.setContext(Qt.ShortcutContext.WindowShortcut)
        sc.activated.connect(lambda: open_for(btn))
        window._lumen_pip_sc = sc


def setup() -> None:
    # Browse: bottom-left, in a footer under the sidebar (_in_sidebar); Ctrl+K stays Anki's "toggle mark" there
    gui_hooks.browser_will_show.append(lambda b: add_button(b, right=14, bottom=14, left=True, shortcut=False, sidebar=True))
    # Add: clear of the Add / Close buttons
    gui_hooks.add_cards_did_init.append(lambda a: add_button(a, right=16, bottom=62))
    gui_hooks.stats_dialog_will_show.append(lambda d: add_button(d, right=16, bottom=58))
