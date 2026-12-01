"""The Party window: the host's screen for Party mode (quiz games and races on friends' phones on the same Wi-Fi).

It shows the QR code and room code, who joined, the setup (which game, which cards, rounds, pace), then each
question or race (with contests and their votes), the reveal with the leaderboard, and the podium. It is meant
for a TV or projector: Full screen (or F).

Opening the window starts the party (the first time, after a short note about the firewall); closing it ends
the party. The page is web/partyhost.js; it talks to this window through its own bridge
(lumen:partyhost:<verb>[:<arg>]). The game itself lives in party_server (controller and HTTP server) and
party_engine (questions, answers, scores). Nobody's schedule changes.

Entry points: the Games pop-up's Start a party (lumen:party:open), Tools > Lumen > Party mode…, and ⌘K.
"""

from __future__ import annotations

import json
import time

from aqt import gui_hooks, mw
from aqt.qt import QDialog, Qt, QTimer, QVBoxLayout
from aqt.webview import AnkiWebView

from . import party_server

_win = None
PREFIX = "lumen:partyhost:"


class PartyWindow(QDialog):
    def __init__(self, parent) -> None:
        super().__init__(parent)
        from .theme import head_snippet, paint_view
        from .util import WEB

        self._closed = False
        self._ending = False
        self._esc_at = 0.0
        self.setWindowTitle("Party mode")
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        # remote_actions: this window being in front doesn't stop the phone remote (it has no keys to confirm)
        self.setProperty("lumenRemoteOk", True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.web = AnkiWebView(parent=self, title="lumen party")
        paint_view(self.web)
        self.web.set_bridge_command(self.on_bridge, self)
        lay.addWidget(self.web)
        self.setMinimumSize(820, 560)
        w, h = 1100, 720
        try:
            geo = (self.screen() or mw.screen()).availableGeometry()
            w, h = min(w, geo.width() - 40), min(h, geo.height() - 60)
        except Exception:  # noqa: BLE001
            pass
        self.resize(max(820, w), max(560, h))
        self._push_timer = QTimer(self)
        self._push_timer.setSingleShot(True)
        self._push_timer.setInterval(100)   # at most 10 pushes a second
        self._push_timer.timeout.connect(self.push)
        self.web.stdHtml(
            "",
            css=[f"{WEB}/lumen.css", f"{WEB}/partyhost.css"],
            js=[f"{WEB}/lumen.js", f"{WEB}/partyhost.js"],
            head=head_snippet("lumen-page lumen-panel lumen-partyhost"),
            context=self,
        )
        party_server.listen(self.schedule)

    # ------------------------------------------------ to the page
    def schedule(self) -> None:
        if not self._closed and not self._push_timer.isActive():
            self._push_timer.start()

    def push(self) -> None:
        if self._closed:
            return
        try:
            v = party_server.view()
            v["fullscreen"] = self.isFullScreen()
            self.web.eval(f"window.lumenParty && lumenParty.set({json.dumps(v)});")
        except RuntimeError:
            pass

    def _js(self, code: str) -> None:
        try:
            self.web.eval(code)
        except RuntimeError:
            pass

    # ------------------------------------------------ from the page
    def on_bridge(self, cmd: str):
        if not isinstance(cmd, str) or not cmd.startswith(PREFIX):
            return None
        verb, _, arg = cmd[len(PREFIX):].partition(":")
        S = party_server
        if verb == "ready":
            if not S.running() and S.view()["firewall_told"]:
                S.open_party()
            self.push()
        elif verb == "start":   # Start (after the firewall note, the first time), or Try again
            S.set_firewall_told()
            S.open_party()
            self.push()
        elif verb == "cancel":
            self._really_close()
        elif verb == "close":   # the window's own close, Esc, or End party: ask first when people joined
            self._ask_close()
        elif verb == "end":   # End party, confirmed
            self._really_close()
        elif verb == "full":
            self.toggle_full()
        elif verb == "opt":
            name, _, value = arg.partition("=")
            S.set_option(name, value)
        elif verb == "decks":
            self._load_decks()
        elif verb == "begin":
            S.start_game()
        elif verb == "quiz_instead":
            S.quiz_instead()
        elif verb == "thin_cancel":
            S.cancel_thin()
        elif verb == "next":
            S.next_question()
        elif verb == "closevotes":
            S.close_votes()
        elif verb == "count":
            S.count_it(arg)
        elif verb == "remove":
            S.remove(arg)
        elif verb == "approve":
            S.approve(arg)
        elif verb == "deny":
            S.deny(arg)
        elif verb == "again":
            S.play_again()
        elif verb == "save":
            S.save_missed(self)
        elif verb == "net":
            S.choose_address(arg)
            self.push()
        elif verb == "credits":
            from .phone_dialog import open_credits

            open_credits()
        self.schedule()
        return None

    def _load_decks(self) -> None:
        from aqt.operations import QueryOp

        def op(col):
            from .cram import window_tree

            return window_tree(col)

        def done(tree) -> None:
            if not self._closed:
                self._js(f"window.lumenParty && lumenParty.decks({json.dumps(tree)});")

        def failed(err) -> None:
            if not self._closed:
                self._js("window.lumenParty && lumenParty.decks(null);")

        QueryOp(parent=self, op=op, success=done).failure(failed).run_in_background()

    # ------------------------------------------------ full screen and closing
    def toggle_full(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()
        QTimer.singleShot(60, self.push)

    def _joined(self) -> bool:
        g = party_server.game()
        if g is None or not party_server.running():
            return False
        with g.lock:
            return any(p.status in ("in", "pending") for p in g.players.values())

    def _ask_close(self) -> None:
        if self._joined():
            self._js("window.lumenParty && lumenParty.confirmEnd();")
        else:
            self._really_close()

    def _really_close(self) -> None:
        self._ending = True
        self.close()

    def reject(self) -> None:   # Esc (Qt's own); the page sends its Esc too, so one press counts once
        now = time.monotonic()
        if now - self._esc_at < 0.3:
            return
        self._esc_at = now
        if self.isFullScreen():
            self.showNormal()
            QTimer.singleShot(60, self.push)
            return
        self._ask_close()

    def closeEvent(self, evt) -> None:
        if not self._ending and self._joined():
            evt.ignore()
            self._js("window.lumenParty && lumenParty.confirmEnd();")
            return
        self._finish()
        evt.accept()   # (not QDialog's own closeEvent: that calls reject(), which asks again)

    def _finish(self) -> None:
        global _win
        if self._closed:
            return
        self._closed = True
        if _win is self:
            _win = None
        party_server.unlisten(self.schedule)
        try:
            party_server.close_party(toast=True)
        except Exception as e:  # noqa: BLE001
            print(f"Lumen party: ending failed ({type(e).__name__})")
        try:
            if hasattr(self.web, "cleanup"):
                self.web.cleanup()
        except Exception:  # noqa: BLE001
            pass
        self.deleteLater()

    def done(self, r: int) -> None:
        self._finish()
        super().done(r)


def open_window(parent=None) -> None:
    """The Games pop-up, Tools > Lumen > Party mode…, and ⌘K. One window at a time."""
    global _win
    if mw.col is None:
        return
    if _win is not None:
        try:
            if _win.isMinimized():
                _win.showNormal()
            _win.show()
            _win.raise_()
            _win.activateWindow()
            return
        except RuntimeError:
            _win = None
    _win = PartyWindow(parent or mw)
    _win.show()
    _win.raise_()
    _win.activateWindow()
    _win.web.setFocus()


def webviews() -> list:
    try:
        return [_win.web] if _win is not None and not _win._closed else []
    except RuntimeError:
        return []


def _on_js(handled, message: str, context):
    if message == "lumen:party:open":   # the Games pop-up's Start a party
        QTimer.singleShot(0, open_window)
        return (True, None)
    return handled


def _on_profile_close() -> None:
    w = _win
    if w is not None:
        try:
            w._ending = True
            w.close()
        except RuntimeError:
            pass


_set_up = False


def setup() -> None:
    """Hooks only: nothing listens on the network until the Party window opens a party."""
    global _set_up
    if _set_up:
        return
    _set_up = True
    party_server.setup()
    gui_hooks.webview_did_receive_js_message.append(_on_js)
    gui_hooks.profile_will_close.append(_on_profile_close)
