"""Connect AI apps: the small window that asks before a connected app changes anything.

"Claude wants to make a change": what it is, Don't Allow and Allow buttons, and a countdown. It never takes
the keyboard focus and has no default button, so a key pressed during reviews (Space, Return) can never
approve it. Escape means Don't Allow when it does have focus. After 45 seconds with no answer it closes as
Don't Allow. Non-blocking: the main thread never waits on it.
"""

from __future__ import annotations

import sys

from aqt import mw
from aqt.qt import (QCheckBox, QDialog, QHBoxLayout, QLabel, QPropertyAnimation, QPushButton, Qt, QTimer, QVBoxLayout,
                    QWidget)

SECONDS = 45
ARM_MS = 600   # how long Allow waits before it can be clicked
_open: dict = {"sheet": None}


def _title_case(s: str) -> str:
    small = {"a", "an", "and", "as", "at", "but", "by", "for", "in", "of", "on", "or", "the", "to"}
    words = str(s or "").split()
    return " ".join(w if (i and w.lower() in small) else (w[:1].upper() + w[1:]) for i, w in enumerate(words))


class AskSheet(QDialog):
    def __init__(self, app: str, preview: dict, on_done, cancelled=None, parent=None) -> None:
        super().__init__(parent or mw)
        self.on_done, self.cancelled, self.left, self.finished_ = on_done, cancelled, SECONDS, False
        self.setWindowTitle("Lumen")
        self.setObjectName("lumenAskSheet")
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        undo = "⌘Z" if sys.platform == "darwin" else "Ctrl+Z"
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 16)
        lay.setSpacing(6)

        def label(text: str, px: float, weight: int = 400, role: str = "") -> QLabel:
            lab = QLabel(text)
            lab.setWordWrap(True)
            lab.setTextFormat(Qt.TextFormat.PlainText)
            lab.setObjectName(role or "lumenAskText")
            f = lab.font()
            f.setPixelSize(int(round(px)))
            f.setWeight(QFontWeight(weight))
            lab.setFont(f)
            return lab

        lay.addWidget(label(f"{app} wants to make a change", 17, 600, "lumenAskHead"))
        lay.addSpacing(4)
        lay.addWidget(label(str(preview.get("title") or ""), 15, 600, "lumenAskWhat"))
        detail = label(str(preview.get("detail") or ""), 13, 400, "lumenAskDetail")
        detail.setStyleSheet("color: palette(placeholder-text);")
        lay.addWidget(detail)
        undo_line = label(f"One step you can undo with {undo}.", 12, 400, "lumenAskUndo")
        undo_line.setStyleSheet("color: palette(placeholder-text);")
        lay.addWidget(undo_line)
        lay.addSpacing(6)
        self.always = QCheckBox(f"Allow {app}'s changes without asking until Anki closes")
        f = self.always.font()
        f.setPixelSize(13)
        self.always.setFont(f)
        self.always.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        lay.addWidget(self.always)
        lay.addSpacing(8)
        row = QHBoxLayout()
        row.addStretch(1)
        self.no = QPushButton("Don't Allow")
        self.yes = QPushButton(_title_case(str(preview.get("button") or "Allow")))
        for b in (self.no, self.yes):
            b.setAutoDefault(False)
            b.setDefault(False)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)   # Space or Return can't press them
            row.addWidget(b)
        self.yes.setObjectName("lumenAskAllow")
        self.yes.setStyleSheet(_accent())   # the one action that does something: accent, but never the default
        # Allow works only after a moment, so a click meant for the window underneath (the sheet can appear
        # mid-review, under the pointer) never approves a change
        self.yes.setEnabled(False)
        self._arm = QTimer(self)
        self._arm.setSingleShot(True)
        self._arm.timeout.connect(lambda: self.finished_ or self.yes.setEnabled(True))
        self._arm.start(ARM_MS)
        self.no.clicked.connect(lambda: self._finish("deny"))
        self.yes.clicked.connect(lambda: self._finish("allow"))
        lay.addLayout(row)
        self.foot = label("", 11.5, 400, "lumenAskFoot")
        self.foot.setStyleSheet("color: palette(placeholder-text);")
        lay.addWidget(self.foot)
        self.setMinimumWidth(420)
        self.setMaximumWidth(520)
        self._tick()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._second)
        self.timer.start(1000)

    # ------------------------------------------------ countdown
    def _tick(self) -> None:
        self.foot.setText(f"Closes in {self.left} s if you don't answer.")

    def _second(self) -> None:
        if self.cancelled is not None and self.cancelled():
            return self._finish("timeout")   # the app stopped waiting
        self.left -= 1
        if self.left <= 0:
            return self._finish("timeout")
        self._tick()

    # ------------------------------------------------ answering
    def _finish(self, answer: str) -> None:
        if self.finished_:
            return
        self.finished_ = True
        self.timer.stop()
        always = answer == "allow" and self.always.isChecked()
        try:
            self.on_done(answer, always)
        finally:
            _open["sheet"] = None
            self._fade_out()

    def reject(self) -> None:   # Escape, or the window's close button
        if not self.finished_:
            self._finish("deny")
        else:
            super().reject()

    def closeEvent(self, e) -> None:
        if not self.finished_:
            self._finish("deny")
        super().closeEvent(e)

    # ------------------------------------------------ motion (a short fade, no bounce)
    def appear(self) -> None:
        self.setWindowOpacity(0.0)
        self.show()
        anim = QPropertyAnimation(self, b"windowOpacity", self)
        anim.setDuration(_ms(180))
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.start()
        self._anim = anim

    def _fade_out(self) -> None:
        anim = QPropertyAnimation(self, b"windowOpacity", self)
        anim.setDuration(_ms(140))
        anim.setStartValue(self.windowOpacity())
        anim.setEndValue(0.0)
        anim.finished.connect(lambda: QDialog.done(self, 0))
        anim.start()
        self._anim = anim


def _accent() -> str:
    try:
        from .popups import _p

        p = _p()
        acc, ink = p["acc"], p["ink"]
    except Exception:  # noqa: BLE001
        acc, ink = "palette(highlight)", "palette(highlighted-text)"
    return (f"QPushButton#lumenAskAllow {{ background: {acc}; color: {ink}; border: 1px solid {acc}; font-weight: 600; }}"
            f"QPushButton#lumenAskAllow:pressed {{ padding-top: 1px; }}")


def QFontWeight(w: int):
    from aqt.qt import QFont

    return QFont.Weight.DemiBold if w >= 600 else QFont.Weight.Normal


def _ms(n: int) -> int:
    """A duration scaled by Lumen's motion setting (Relaxed, Standard, Snappy)."""
    try:
        from .theme import MOTION
        from .util import conf

        return max(1, int(n * MOTION.get(conf().get("motion", "relaxed"), 1.0)))
    except Exception:  # noqa: BLE001
        return n


def ask(app: str, preview: dict, on_done, cancelled=None) -> None:
    """Show the sheet (main thread). on_done(answer, always) with answer "allow", "deny" or "timeout"."""
    old = _open.get("sheet")
    if old is not None:
        try:
            old._finish("deny")
        except Exception:  # noqa: BLE001
            pass
    # over a modal window when one is open (a sheet behind it couldn't be clicked), else the active window
    parent = mw.app.activeModalWidget() or mw.app.activeWindow() or mw
    if not isinstance(parent, QWidget):
        parent = mw
    sheet = AskSheet(app, preview, on_done, cancelled, parent)
    _open["sheet"] = sheet
    sheet.adjustSize()
    try:   # over the middle of the window it belongs to
        g = parent.frameGeometry()
        sheet.move(g.center().x() - sheet.width() // 2, g.top() + max(60, g.height() // 5))
    except Exception:  # noqa: BLE001
        pass
    sheet.appear()


def current():
    """The sheet on screen, or None (for tests)."""
    return _open.get("sheet")
