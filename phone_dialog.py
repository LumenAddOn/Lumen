"""The Phone remote window: the QR code, the typed code, which phones are connected, and Turn off.

Opening it turns the remote on (the first time, after a short note about the firewall). Closing it
keeps the remote on; the "Phone remote on" pill in the main window opens it again. Once the phone it
was opened for has joined and studying starts (from the phone or on the computer), it fades away by itself
(auto_close; phone_server decides when). It takes the height of what it shows (fit).
The page is web/phonedlg.js; it talks to this window through its own bridge (lumen:phonedlg:*).
"""

from __future__ import annotations

import json
import math
import os

from aqt import mw
from aqt.qt import QDesktopServices, QDialog, QEasingCurve, Qt, QTimer, QUrl, QVariantAnimation, QVBoxLayout
from aqt.webview import AnkiWebView

from . import phone_server

_win = None
MIN_H = 200   # (a guard: the shortest screen, the remote turned off, is about this tall)


def fit_height(need: float, screen_h: int) -> int:
    """The window's height for a page `need` px tall: all of it, so a short screen (the first time's firewall note)
    leaves no empty half under its buttons, but never past the screen (80 px for the title bar and a little air;
    the page scrolls past that)."""
    cap = screen_h - 80 if screen_h > 0 else 900
    return int(max(MIN_H, min(math.ceil(need) + 2, cap)))


class PhoneWindow(QDialog):
    def __init__(self, parent) -> None:
        super().__init__(parent)
        from .theme import head_snippet, paint_view
        from .util import WEB

        self._closed = False
        self._leave = None   # the fade while it steps aside by itself (auto_close), or None
        self._leaving = False
        self._shown = False   # clear until the page has drawn and the window has its height (fit), then it fades in
        self.setWindowOpacity(0.0)
        self.setWindowTitle("Phone remote")
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        # remote_actions: this window being in front doesn't stop the phone (it has no keys to confirm)
        self.setProperty("lumenRemoteOk", True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.web = AnkiWebView(parent=self, title="lumen phone remote")
        paint_view(self.web)
        self.web.set_bridge_command(self.on_bridge, self)
        lay.addWidget(self.web)
        self.resize(420, 600)
        self.web.stdHtml(
            "",
            css=[f"{WEB}/lumen.css", f"{WEB}/phonedlg.css"],
            js=[f"{WEB}/lumen.js", f"{WEB}/phonedlg.js"],
            head=head_snippet("lumen-page lumen-panel lumen-phonedlg"),
            context=self,
        )
        phone_server.dialog_open(True)
        phone_server.listen(self.push)

    # ------------------------------------------------ to the page
    def push(self) -> None:
        if self._closed:
            return
        try:
            self.web.eval(f"window.lumenPhoneDlg && lumenPhoneDlg.set({json.dumps(phone_server.view())});")
        except RuntimeError:
            pass

    # ------------------------------------------------ from the page
    def on_bridge(self, cmd: str):
        if not isinstance(cmd, str) or not cmd.startswith("lumen:phonedlg:"):
            return None
        verb, _, arg = cmd[len("lumen:phonedlg:"):].partition(":")
        if verb == "ready":
            if not phone_server.running() and phone_server.settings()["firewall_told"]:
                phone_server.start()
            self.push()
        elif verb == "on":   # Turn on (after the firewall note, the first time)
            phone_server.set_firewall_told()
            phone_server.start()
            self.push()
        elif verb == "off":
            phone_server.stop()
            self.push()
        elif verb == "cancel" or verb == "close":
            self.reject()
        elif verb == "show_card":
            phone_server.set_show_card(arg == "1")
        elif verb == "auto_stop":
            phone_server.set_auto_stop(arg)
        elif verb == "net":
            phone_server.start(ip=arg)
            self.push()
        elif verb == "forget":
            phone_server.forget_all_phones()
        elif verb == "drop":
            phone_server.disconnect(arg)
        elif verb == "copy":
            url = phone_server.base_url().rstrip("/")
            if url:
                from aqt.qt import QApplication

                QApplication.clipboard().setText(url)   # the address only, never the secret
        elif verb == "credits":
            open_credits()
        elif verb == "fit":
            try:
                need = float(arg)
            except (TypeError, ValueError):
                return None
            if math.isfinite(need) and need > 0:
                self._fit(need * (self.web.zoomFactor() or 1.0))
        return None

    # ------------------------------------------------ its height: what the page shows (phonedlg.js fit)
    def _fit(self, need: float) -> None:
        # the title bar stays where the window opened (a short screen sits high, as a Mac alert does) and a taller
        # one (the QR code after Turn on, More) grows down from it, moving up only to stay on the screen
        scr = self.screen().availableGeometry() if self.screen() is not None else None
        h = fit_height(need, scr.height() if scr is not None else 0)
        if h != self.height():
            self.resize(self.width(), h)
            if scr is not None and self.frameGeometry().bottom() > scr.bottom():
                self.move(self.x(), max(scr.top(), scr.bottom() - self.frameGeometry().height()))
        self.reveal()

    def reveal(self) -> None:
        """Fades in once it has its height (or after a moment whatever happens: it never stays clear)."""
        if self._shown or self._closed or self._leaving:
            return
        self._shown = True
        self._fade(1.0, 160)

    # ------------------------------------------------ stepping aside by itself, and coming back
    # One curve for both ways, always from the opacity it has now: a click on the pill during the fade turns
    # it around where it is. The page fades and settles back a touch with it (only fades, with Reduce motion).
    def _fade(self, to: float, ms: int, done=None) -> None:
        if self._leave is not None:
            self._leave.stop()
        a = QVariantAnimation(self)
        a.setStartValue(float(self.windowOpacity()))
        a.setEndValue(float(to))
        a.setDuration(ms)
        a.setEasingCurve(QEasingCurve.Type.OutCubic)
        a.valueChanged.connect(lambda v: self.setWindowOpacity(float(v)))
        if done is not None:
            a.finished.connect(done)
        a.start()
        self._leave = a

    def leave(self) -> None:
        if self._closed or self._leaving:
            return
        self._leaving = True
        self._js("lumenPhoneDlg.leave(true)")
        self._fade(0.0, 260, lambda: self._leaving and self.done(0))

    def stay(self) -> None:
        if not self._leaving:
            return
        self._leaving = False
        phone_server.dialog_open(True)   # wanted again: it waits for a new phone before it steps aside again
        self._js("lumenPhoneDlg.leave(false)")
        self._fade(1.0, 200)

    def _js(self, code: str) -> None:
        try:
            self.web.eval(f"window.lumenPhoneDlg && {code};")
        except RuntimeError:
            pass

    def done(self, r: int) -> None:   # accept and reject both end here; the remote keeps running
        global _win
        if self._leave is not None:
            self._leave.stop()
            self._leave = None
        if _win is self:
            _win = None
        self._closed = True
        phone_server.unlisten(self.push)
        phone_server.dialog_open(False)
        super().done(r)
        try:
            if hasattr(self.web, "cleanup"):
                self.web.cleanup()
        except Exception:  # noqa: BLE001
            pass
        self.deleteLater()


def open_credits() -> None:
    """The guide's Credits section when the repo is set, else the notices file next to Lumen."""
    try:
        from . import updater

        repo = updater.repo()
    except Exception:  # noqa: BLE001
        repo = ""
    if repo:
        QDesktopServices.openUrl(QUrl(f"https://github.com/{repo}/blob/main/docs/GUIDE.md#credits"))
        return
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "THIRD_PARTY_NOTICES.md")
    QDesktopServices.openUrl(QUrl.fromLocalFile(path))


def open_window(parent=None) -> None:
    """Tools, Lumen, Phone remote… and the pill. One window at a time."""
    global _win
    if mw.col is None:
        return
    if _win is not None:
        try:
            _win.stay()   # (it was stepping aside: it turns around from where it is)
            _win.show()
            _win.raise_()
            _win.activateWindow()
            return
        except RuntimeError:
            _win = None
    _win = PhoneWindow(parent or mw)
    _win.show()
    _win.raise_()
    _win.activateWindow()
    _win.web.setFocus()
    w = _win
    QTimer.singleShot(700, lambda: _reveal_late(w))


def _reveal_late(w) -> None:
    try:
        w.reveal()
    except RuntimeError:   # (closed and gone already)
        pass


show = open_window   # (the name Customize > Remote's Open… calls: remote_input._open_phone)


def auto_close() -> bool:
    """Studying started with the phone it was opened for connected: the window has done its job and fades
    away (the remote stays on). True when it was open and is now going."""
    w = _win
    try:
        if w is None or not w.isVisible() or getattr(w, "_leaving", False):
            return False
        w.leave()
        return True
    except RuntimeError:
        return False


def webviews() -> list:
    try:
        return [_win.web] if _win is not None else []
    except RuntimeError:
        return []
