"""The Physical remote window: a game controller (a switch; it works as it is) or a Bluetooth remote (Set up…: press
each button once), the buttons you set, Test, and a few more under More.

Opened from the Remote button's chooser (remote_chooser.py), Tools > Lumen > Physical remote…, the Cmd+K palette
and Customize > Remote. The page is web/remote_setup.js and .css, mounted by web/remotewin.js. It talks to remote_input.py with "lumen:remote:*"
messages, which is also where Learn listens for your remote's keys, controller buttons, mouse buttons and wheel.
This is the one place those settings live, so there is nothing to keep in step with another copy. The one
exception is "Show what you pressed" (press_glow), which also applies to clicks and so is in Customize > While
you study too: presslight.py sets both switches whenever it changes.
The window follows the theme like Lumen's other windows (theme.all_webviews).
"""

from __future__ import annotations

from aqt import mw
from aqt.qt import QDialog, Qt, QVBoxLayout
from aqt.webview import AnkiWebView

_win = None


class PhysicalRemoteWindow(QDialog):
    def __init__(self, parent) -> None:
        super().__init__(parent)
        from .theme import head_snippet, paint_view
        from .util import WEB

        self._closed = False
        self.setWindowTitle("Physical remote")
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setWindowFlag(Qt.WindowType.WindowFullscreenButtonHint, False)
        # (no lumenRemoteOk: while this window is in front, remotes don't answer cards, so Learn and Test are safe)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.web = AnkiWebView(parent=self, title="lumen physical remote")
        paint_view(self.web)
        self.web.set_bridge_command(self.on_bridge, self)
        lay.addWidget(self.web)
        self.fit_screen()
        self.web.stdHtml(
            "",
            css=[f"{WEB}/lumen.css", f"{WEB}/profile.css", f"{WEB}/remote_setup.css", f"{WEB}/remotewin.css"],
            js=[f"{WEB}/lumen.js", f"{WEB}/padread.js", f"{WEB}/remote_setup.js", f"{WEB}/remotewin.js"],
            head=head_snippet("lumen-page lumen-panel lumen-remotewin"),
            context=self,
        )

    def fit_screen(self) -> None:
        """540 x 680, or less on a short screen (a 768 px laptop at 125 %): never under the taskbar or the Dock."""
        w, h, mw_, mh = 540, 680, 420, 420
        try:
            par = self.parentWidget()
            scr = (par.screen() if par is not None else None) or self.screen()
            if scr is not None:
                a = scr.availableGeometry()
                room_w, room_h = a.width() - 40, a.height() - 60   # (the title bar and a little air)
                w, h = max(320, min(w, room_w)), max(300, min(h, room_h))
                mw_, mh = min(mw_, w), min(mh, h)
        except Exception:  # noqa: BLE001
            pass
        self.setMinimumSize(mw_, mh)
        self.resize(w, h)

    # "lumen:remote:*" (the settings themselves) reach remote_input.py through Anki's message hook first;
    # only the window's own few come here
    def on_bridge(self, cmd: str):
        if not isinstance(cmd, str) or not cmd.startswith("lumen:remotewin:"):
            return None
        verb = cmd[len("lumen:remotewin:"):]
        if verb == "close":
            self.reject()
        return None

    def done(self, r: int) -> None:   # accept and reject both end here
        global _win
        if _win is self:
            _win = None
        self._closed = True
        try:
            from . import remote_input

            remote_input.setup_closed(self.web)   # stop listening for a remote, and stop sending here
        except Exception:  # noqa: BLE001
            pass
        super().done(r)
        try:
            if hasattr(self.web, "cleanup"):
                self.web.cleanup()
        except Exception:  # noqa: BLE001
            pass
        self.deleteLater()


def open_window(parent=None, setup: bool = False) -> None:
    """The chooser, Tools > Lumen > Physical remote…, Cmd+K and Customize > Remote. One window at a time.
    setup=True (Cmd+K's "Set up remote buttons") also starts Set up: press each button, one at a time."""
    global _win
    if mw.col is None:
        return
    go = "window.lumenRemoteSetup&&lumenRemoteSetup.guide();"
    if _win is not None:
        try:
            if _win.isMinimized():
                _win.showNormal()
            _win.show()
            _win.raise_()
            _win.activateWindow()
            if setup:
                _win.web.eval(go)
            return
        except RuntimeError:
            _win = None
    _win = PhysicalRemoteWindow(parent or mw)
    _win.show()
    _win.raise_()
    _win.activateWindow()
    _win.web.setFocus()
    if setup:
        _win.web.eval(go)   # (Anki runs it once the page is ready; the page waits for its settings first)


def webviews() -> list:
    try:
        return [_win.web] if _win is not None and not _win._closed else []
    except RuntimeError:
        return []
