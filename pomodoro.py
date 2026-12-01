"""Study timer (Pomodoro) + "keep me on track" guard.

• A "Timer" chip in the top-right of the top bar; while it runs, its progress
  ring traces the chip's own outline. Clicking it drops a frosted menu with the
  countdown (ring wrapped round it), Start/Pause, Skip, Reset and quick lengths.
  Block lengths and more are in Profile.
• When a block ends, a small card appears with a soft chime: take the break,
  or start the next study block.
• Keep-on-track guard (during a running study block):
    - quitting Anki or leaving a review asks twice before letting you go
    - switching to another app for a while flashes Anki's taskbar/dock icon,
      and you get a "welcome back" note when you return
"""

from __future__ import annotations

import json
import time

from aqt import gui_hooks, mw
from aqt.qt import QApplication, QDialog, QHBoxLayout, QLabel, QPushButton, Qt, QTimer, QVBoxLayout, QWidget
from aqt.utils import tooltip

from .util import conf_get, set_conf

DEFAULTS = {"work": 25, "short": 5, "long": 15, "every": 4, "auto_breaks": True, "auto_work": False, "guard": True}
LABEL = {"work": "Study", "short": "Short break", "long": "Long break"}


def settings() -> dict:
    s = dict(DEFAULTS)
    s.update(conf_get("pomodoro") or {})
    return s


def enabled() -> bool:
    return bool(conf_get("pomodoro_enabled", False))


class Pomodoro:
    def __init__(self) -> None:
        self.phase = "work"
        self.running = False
        self.remaining = settings()["work"] * 60
        self.done_blocks = 0
        self._last = time.monotonic()
        self.timer = QTimer(mw)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick)
        self._away_since: float | None = None
        self._away_timer = QTimer(mw)
        self._away_timer.setSingleShot(True)
        self._away_timer.timeout.connect(self._nudge)

    # ------------------------------------------------------------ state
    def length(self, phase: str | None = None) -> int:
        s = settings()
        return {"work": s["work"], "short": s["short"], "long": s["long"]}[phase or self.phase] * 60

    def state(self) -> dict:
        return {
            "enabled": enabled(),
            "phase": self.phase,
            "label": LABEL[self.phase],
            "running": self.running,
            "remaining": int(self.remaining),
            "total": self.length(),
            "done": self.done_blocks,
            "settings": settings(),
        }

    def focusing(self) -> bool:
        return enabled() and self.running and self.phase == "work" and settings()["guard"]

    # ------------------------------------------------------------ controls
    def toggle(self) -> None:
        self.start() if not self.running else self.pause()

    def start(self) -> None:
        self.running = True
        self._last = time.monotonic()
        self.timer.start()
        self.push()

    def pause(self) -> None:
        self.running = False
        self.timer.stop()
        self.push()

    def reset(self) -> None:
        self.running = False
        self.timer.stop()
        self.phase = "work"
        self.remaining = self.length()
        self.push()

    def skip(self) -> None:
        self._advance(announce=False)

    def apply_settings(self, upd: dict) -> None:
        s = settings()
        s.update(upd)
        set_conf(pomodoro=s)
        if not self.running:
            self.remaining = self.length()
        self.push()

    # ------------------------------------------------------------ clock
    def _tick(self) -> None:
        now = time.monotonic()
        self.remaining -= now - self._last  # wall-clock based: no drift if a tick is late
        self._last = now
        if self.remaining <= 0:
            self._advance(announce=True)
        else:
            self.push()

    def _advance(self, announce: bool) -> None:
        s = settings()
        was = self.phase
        if was == "work":
            self.done_blocks += 1
            self.phase = "long" if self.done_blocks % max(1, s["every"]) == 0 else "short"
            auto = s["auto_breaks"]
        else:
            self.phase = "work"
            auto = s["auto_work"]
        self.remaining = self.length()
        self.running = bool(auto)
        self._last = time.monotonic()
        self.timer.start() if self.running else self.timer.stop()
        self.push()
        if announce:
            self._announce(was)

    def _announce(self, finished: str) -> None:
        """Small card + soft chime in whatever page is showing."""
        if finished == "work":
            title = "Nice study session!"
            body = f"Time for a {self.length() // 60}-minute {'long ' if self.phase == 'long' else ''}break."
            primary, secondary = ("Start break" if not self.running else "Got it"), "Skip break"
        else:
            title = "Break's over"
            body = f"Ready for another {self.length() // 60} minutes?"
            primary, secondary = ("Start studying" if not self.running else "Let's go"), "Not yet"
        payload = {"title": title, "body": body, "primary": primary, "secondary": secondary, "running": self.running}
        QApplication.alert(mw, 0)  # flash the taskbar / bounce the dock if Anki isn't in front
        try:
            import os

            js = open(os.path.join(os.path.dirname(__file__), "web", "pomo_alert.js"), encoding="utf-8").read()
            mw.web.page().runJavaScript(js + f"\nlumenPomoAlert({json.dumps(payload)});")
        except Exception:
            tooltip(f"{title} {body}", period=6000)

    # ------------------------------------------------------------ UI updates
    def push(self) -> None:
        st = json.dumps(self.state())
        try:
            mw.toolbar.web.eval(f"window.lumenPomoChip && lumenPomoChip({st});")
            mw.web.eval(f"window.lumenTimerMenu && lumenTimerMenu.update({st});")
        except Exception:
            pass

    # ------------------------------------------------------------ focus guard: away from Anki
    def on_app_state(self, state) -> None:
        if not self.focusing():
            self._away_since = None
            return
        if state == Qt.ApplicationState.ApplicationActive:
            self._away_timer.stop()
            if self._away_since is not None:
                away = time.monotonic() - self._away_since
                if away > 20:
                    left = max(0, int(self.remaining // 60))
                    tooltip(f"Welcome back! {left} min left in this study session.", period=4000)
            self._away_since = None
        else:
            self._away_since = time.monotonic()
            self._away_timer.start(30_000)

    def _nudge(self) -> None:
        if self.focusing():
            QApplication.alert(mw, 4000)  # gentle: flashes the taskbar / bounces the dock icon


pomo: Pomodoro | None = None


# ------------------------------------------------------------------ "are you sure?" ×2
def _ask(title: str, body: str, stay: str, leave: str) -> bool:
    """Small themed dialog. Returns True if the user chose to leave."""
    from .browser_skin import palette

    p = palette()
    d = QDialog(mw)
    d.setWindowTitle("Timer")
    d.setModal(True)
    d.setStyleSheet(
        f"QDialog {{ background: {p['surf']}; }} QLabel {{ color: {p['fg']}; }}"
        f"QLabel#t {{ font-size: 17px; font-weight: 700; }} QLabel#b {{ color: {p['fg2']}; font-size: 13px; }}"
        f"QPushButton {{ border-radius: 8px; padding: 7px 16px; font-weight: 600; border: 1px solid {p['border']}; background: {p['surf']}; color: {p['fg']}; }}"
        f"QPushButton#stay {{ background: {p['acc']}; color: {p['ink']}; border: 0; }}"
    )
    lay = QVBoxLayout(d)
    lay.setContentsMargins(22, 20, 22, 18)
    lay.setSpacing(8)
    t = QLabel(title)
    t.setObjectName("t")
    b = QLabel(body)
    b.setObjectName("b")
    b.setWordWrap(True)
    lay.addWidget(t)
    lay.addWidget(b)
    row = QHBoxLayout()
    row.addStretch()
    lv = QPushButton(leave)
    st = QPushButton(stay)
    st.setObjectName("stay")
    st.setDefault(True)
    row.addWidget(lv)
    row.addWidget(st)
    w = QWidget()
    w.setLayout(row)
    lay.addSpacing(6)
    lay.addWidget(w)
    out = {"leave": False}
    lv.clicked.connect(lambda: (out.update(leave=True), d.accept()))
    st.clicked.connect(d.reject)
    d.setMinimumWidth(380)
    d.exec()
    return out["leave"]


def confirm_leave(what: str) -> bool:
    """Ask twice. True = really leave."""
    left = max(1, int(pomo.remaining // 60)) if pomo else 0
    if not _ask(
        "Keep studying?",
        f"You're in a study session, {left} min to go. {what}",
        "Keep studying",
        "Leave",
    ):
        return False
    return _ask(
        "Are you sure?",
        "Leaving now breaks your streak of focus. The timer keeps running if you change your mind.",
        "Stay",
        "Yes, leave",
    )


def _guard_close() -> None:
    original = mw.closeEvent

    def closeEvent(evt) -> None:
        if pomo and pomo.focusing() and not confirm_leave("Quit Anki anyway?"):
            evt.ignore()
            return
        original(evt)

    mw.closeEvent = closeEvent


def _guard_review() -> None:
    original = mw.moveToState

    def moveToState(state: str, *args) -> None:
        if (
            pomo and pomo.focusing() and mw.state == "review" and state in ("deckBrowser", "overview")
            and _cards_left() and not confirm_leave("Stop reviewing?")
        ):
            return
        original(state, *args)

    mw.moveToState = moveToState


def _cards_left() -> bool:
    """Don't nag when the deck is simply finished."""
    try:
        return bool(mw.col.sched.get_queued_cards(fetch_limit=1).cards)
    except Exception:
        return True


def _on_bridge(cmd: str):
    if not cmd.startswith("lumen:pomo:"):
        return None
    cmd = cmd[len("lumen:pomo:"):]
    if cmd == "ready":
        pomo.push()
    elif cmd.startswith("menu:"):
        open_menu(cmd[5:])
    elif cmd == "toggle":
        pomo.toggle()
    elif cmd == "reset":
        pomo.reset()
    elif cmd == "skip":
        pomo.skip()
    elif cmd.startswith("set:"):
        pomo.apply_settings(json.loads(cmd[4:]))
    elif cmd.startswith("enable:"):
        set_enabled(cmd.endswith("1"))
    elif cmd == "alert:primary":
        if not pomo.running:
            pomo.start()
    elif cmd == "alert:secondary":
        if pomo.phase != "work":
            pomo.skip()  # skip the break → back to focus (paused until you start it)
        else:
            pomo.pause()
    return None


def open_menu(arg: str) -> None:
    """The Timer chip was clicked: drop the timer menu from it, in the page below.
    The top bar spans the window; the page may be narrower (Explain sidebar), so
    the chip's position is mapped into the page's coordinates."""
    try:
        from aqt.qt import QPoint

        chip_right = int(arg.split(":")[0])
        dx = mw.web.mapToGlobal(QPoint(0, 0)).x() - mw.toolbar.web.mapToGlobal(QPoint(0, 0)).x()
        right = mw.web.width() - (chip_right - dx)
    except Exception:
        right = 12
    st = json.dumps(pomo.state())
    # pages without Lumen's menu (rare): the chip just starts/pauses
    mw.web.eval(f"window.lumenTimerMenu ? lumenTimerMenu.toggle({max(8, right)}, {st}) : (typeof pycmd === 'function' && pycmd('lumen:pomo:toggle'));")


def on_js(handled, message: str, context):
    if message.startswith("lumen:pomo:"):
        _on_bridge(message)
        return (True, None)
    return handled


def set_enabled(on: bool) -> None:
    set_conf(pomodoro_enabled=on)
    if not on and pomo:
        pomo.reset()
    # the Timer chip appears or goes in place (it's always in the top bar, hidden while off)
    if on:
        try:
            mw.toolbar.web.eval("(function(){var e=document.getElementById('lumen_pomo'); if(e) e.style.display='';})();")
        except Exception:
            pass
    if pomo:
        pomo.push()


def setup() -> None:
    global pomo
    pomo = Pomodoro()
    gui_hooks.webview_did_receive_js_message.append(on_js)
    QApplication.instance().applicationStateChanged.connect(pomo.on_app_state)
    _guard_close()
    _guard_review()
    if enabled():
        pomo.push()  # fill in the timer chip (already in the top bar; its "ready" may have come before this hook)
