"""Remote buttons in Anki: the glue between your remote and remote_actions.run().

Off until you turn on Remote buttons in the Physical remote window (remote_window.py). Then:
- Keys you taught Lumen are added to Anki's own shortcuts for the review screen and the study page
  (gui_hooks.state_shortcuts_will_change), replacing any shortcut with the same key there, because two
  shortcuts with one key make Qt run neither. Anki's global keys (D, S, B, /, F1...) are never taken.
- While a text field in the main window has focus, the typing and editing keys among them switch off, so
  the key reaches the field exactly as without Lumen (web/remote.js reports the focus).
- While a study game is open, the keys games play with switch off too; Page Up, Page Down, F13 and the
  like still close it.
- Game controllers (opt-in, off with Contanki installed): web/remote.js reads the Gamepad API in the main
  window through web/padread.js (which puts 8BitDo D-input and other layouts into the standard positions) and
  sends "lumen:remote:pad:<button>"; a press counts only while the main window is in front. Anki's finished-deck
  page, loaded by its address, gets the script too. Buttons saved before 1.1.2 (raw numbers) are moved once, the
  first time a controller is seen (remote_keys.migrate_pads).
- Mouse side buttons you bound, and the wheel (opt-in), on the review screen: an event filter on the
  web view's focus proxy. Unbound buttons pass through untouched.
- Learn my remote and Test buttons: a QApplication event filter that exists only while the sheet listens.
- Pause remotes (Tools > Lumen) switches all of it off until you turn it back on.

Settings UI: web/remote_setup.js mounts into <div id="rm"></div> in the Physical remote window
(remote_window.py) and talks to this module with "lumen:remote:*" messages from its own page. Customize > Remote
only shows how each remote is doing and opens its window ("lumen:remote:open:phone|physical").
Only ideas were taken from other remote add-ons (credited in THIRD_PARTY_NOTICES.md); no code.
"""

from __future__ import annotations

import json
import os
import sys
import time

from . import remote_actions as ra
from . import remote_keys as rk

_HERE = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------- state
_s: dict = {
    "raw": None, "cfg": None,          # the config as last read, and its cleaned copy
    "others": None,                    # [(id, note)] other remote add-ons, enabled ones
    "replaced": {},                    # state -> {code: what it did before}
    "also": {},                        # code -> True: another add-on's window-wide key uses it too
    "scan": False,                     # scan for clashes on the next question
    "setup_web": None,                 # the settings page that's talking to us (the Physical remote window)
}
_gate = rk.WheelGate()


def _platform() -> str:
    return "win" if sys.platform.startswith("win") else "mac" if sys.platform == "darwin" else "linux"


def cfg() -> dict:
    """The "remote" config, cleaned (remote_keys.validate). Cached until the config changes."""
    try:
        from .util import conf_get

        raw = conf_get("remote")
    except Exception:
        raw = None
    try:
        key = json.dumps(raw, sort_keys=True)
    except (TypeError, ValueError):
        key = repr(raw)
    if key != _s["raw"] or _s["cfg"] is None:
        _s["raw"], _s["cfg"] = key, rk.validate(raw)
    return _s["cfg"]


def _save(new: dict) -> None:
    from .util import set_conf

    clean = rk.validate(new)
    set_conf(remote=clean)
    _s["raw"] = _s["cfg"] = None
    apply()


def others() -> list:
    if _s["others"] is None:
        _s["others"] = _scan_addons()
    return _s["others"]


def contanki() -> bool:
    return any(oid == "contanki" for oid, _n in others())


def paused() -> bool:
    return ra.flags()["paused"]


def active() -> bool:
    """Remote buttons are on (and not paused)."""
    return bool(cfg()["enabled"]) and not paused()


def pad_active() -> bool:
    return active() and bool(cfg()["gamepad"]) and not contanki()


def wheel_active() -> bool:
    c = cfg()
    return not paused() and (bool(c["wheel"]) or (c["enabled"] and any(b["input"]["kind"] == "wheel"
                                                                       for b in c["bindings"])))


def _phone_on() -> bool:
    try:
        from . import phone_server   # (Phone remote, when it's there)

        fn = getattr(phone_server, "is_running", None) or getattr(phone_server, "running", None)
        return bool(fn()) if callable(fn) else False
    except Exception:
        return False


def summary() -> str:
    """The Remote section's one line when it's closed."""
    c = cfg()
    if c["gamepad"] and contanki():   # (Contanki has the controller: off in effect, as the Physical remote row says)
        c = dict(c, gamepad=False)
    s = rk.summary(c, _phone_on())
    return f"Paused · {s}" if paused() and s != "Off" else s


# ---------------------------------------------------------------- keys
def _portable(key) -> str:
    from aqt.qt import QKeySequence

    seq = key if isinstance(key, QKeySequence) else QKeySequence(key)
    return seq.toString(QKeySequence.SequenceFormat.PortableText)


def _fire(action: str, source: str, input_id: str, text_key: bool = False) -> dict:
    try:
        return ra.run(action, source, input_id=input_id, text_key=text_key)
    except Exception as e:   # never let a remote press raise into Qt
        print(f"Lumen remote: {action} failed: {e!r}"[:300])
        return {"ok": False, "why": "busy"}


def _key_cb(code: str, action: str):
    text = rk.is_text_key(code)
    return lambda: _fire(action, "key", "key:" + code, text)


def _on_shortcuts(state: str, shortcuts) -> None:
    """Anki is about to make this screen's shortcuts: put yours in, replacing any with the same key."""
    if state not in ("review", "overview") or not isinstance(shortcuts, list):
        return
    try:
        if not active():
            _s["replaced"].pop(state, None)
            return
        binds = rk.key_bindings(cfg(), state)
        if not binds:
            return
        codes = {code for code, _a in binds}
        table = rk.review_keys(_point_version(), _answer_keys()) if state == "review" else rk.overview_keys()
        keep, replaced = [], {}
        for entry in shortcuts:
            try:
                code = _portable(entry[0])
            except Exception:
                code = ""
            if code in codes:
                replaced[code] = table.get(code, "another add-on's key")
            else:
                keep.append(entry)
        shortcuts[:] = keep
        for code, action in binds:
            shortcuts.append((code, _key_cb(code, action)))
        _s["replaced"][state] = replaced
        _s["scan"] = True
        from aqt.qt import QTimer

        QTimer.singleShot(0, lambda: _claim(binds))
    except Exception as e:
        print(f"Lumen remote: couldn't add your remote buttons: {e!r}"[:300])


def _claim(binds: list) -> None:
    """Right after Anki made the shortcuts: name Lumen's (so the celebration, the chat and Pause leave them
    alone) and make sure each key runs Lumen's action, even if an add-on hook after ours added the same key."""
    from aqt import mw

    want = dict(binds)
    for sc in list(getattr(mw, "stateShortcuts", None) or []):
        try:
            code = _portable(sc.key())
            if code not in want:
                continue
            if not sc.objectName().startswith("lumen-remote"):
                try:
                    sc.activated.disconnect()
                except (TypeError, RuntimeError):
                    pass
                sc.activated.connect(_key_cb(code, want[code]))
            sc.setObjectName(f"lumen-remote:{want[code]}")
        except RuntimeError:
            pass
    _apply_enabled()


def _ours():
    from aqt import mw

    for sc in list(getattr(mw, "stateShortcuts", None) or []):
        try:
            if sc.objectName().startswith("lumen-remote"):
                yield sc
        except RuntimeError:
            pass


def _apply_enabled() -> None:
    """Typing keys off while a field has focus; game keys off while a game is open; on the study page,
    the answer keys only while the celebration or a game is up (remote_keys.key_live)."""
    from aqt import mw

    f = ra.flags()
    game, finale = f["game"], f["finale"]
    try:
        from . import celebrate

        held = celebrate.paused_for()
        game, finale = game or "game" in held, finale or "finale" in held
    except Exception:
        pass
    for sc in _ours():
        try:
            action = sc.objectName().split(":", 1)[1]
            sc.setEnabled(rk.key_live(_portable(sc.key()), action, mw.state, f["typing"], game, finale))
        except (RuntimeError, IndexError):
            pass


def _reapply_shortcuts() -> None:
    """Build this screen's shortcuts again (after your buttons changed, or Pause)."""
    from aqt import mw

    obj = {"review": getattr(mw, "reviewer", None), "overview": getattr(mw, "overview", None)}.get(mw.state)
    if obj is None or not hasattr(obj, "_shortcutKeys"):
        return
    try:
        mw.clearStateShortcuts()
        mw.setStateShortcuts(obj._shortcutKeys())
    except Exception as e:
        print(f"Lumen remote: couldn't refresh the shortcuts: {e!r}"[:300])


def _point_version() -> int:
    try:
        from anki.utils import point_version

        return int(point_version())
    except Exception:
        return 0


def _answer_keys():
    try:
        from aqt import mw

        pm = mw.pm
        if hasattr(pm, "get_answer_key"):
            return {e: pm.get_answer_key(e) for e in (1, 2, 3, 4) if pm.get_answer_key(e)}
    except Exception:
        pass
    return None


def _live_keys() -> dict:
    """Window-wide keys on this computer that aren't in Lumen's list: menu items and other add-ons'
    shortcuts outside the screen's own (code -> name)."""
    from aqt import mw
    from aqt.qt import QAction, QShortcut

    state = set(id(sc) for sc in (getattr(mw, "stateShortcuts", None) or []))
    out = {}
    try:
        for sc in mw.findChildren(QShortcut):
            if id(sc) in state or sc.objectName().startswith("lumen-remote"):
                continue
            code = _portable(sc.key())
            if code and code not in out:
                out[code] = "a shortcut of Anki's or another add-on's"
        for act in mw.findChildren(QAction):
            for k in act.shortcuts():
                code = _portable(k)
                if code and code not in out:
                    out[code] = (act.text() or "a menu item").replace("&", "").rstrip(".…")
    except RuntimeError:
        pass
    return out


def _scan_clashes() -> None:
    """Another add-on's window-wide key equal to one of yours: shown in settings, nothing done about it."""
    _s["scan"] = False
    codes = {b["input"]["code"] for b in cfg()["bindings"] if b["input"]["kind"] == "key"}
    live = _live_keys() if codes else {}
    _s["also"] = {c: True for c in codes if c in live}


# ---------------------------------------------------------------- mouse buttons and the wheel
_MOUSE = None
_web_filter = None


def _mouse_code(button):
    from aqt.qt import Qt

    global _MOUSE
    if _MOUSE is None:
        _MOUSE = {Qt.MouseButton.BackButton: "back", Qt.MouseButton.ForwardButton: "forward",
                  Qt.MouseButton.MiddleButton: "middle"}
    return _MOUSE.get(button)


def _wheel_event(ev) -> bool:
    """True when the step was used (consumed); otherwise the page scrolls as always."""
    from aqt.qt import Qt

    d = ev.angleDelta().y() or ev.pixelDelta().y()
    if not d:
        return False
    direction = "down" if d < 0 else "up"
    action = rk.lookup(cfg(), "wheel", direction)
    if not action:
        return False
    try:
        momentum = ev.phase() == Qt.ScrollPhase.ScrollMomentum
    except Exception:
        momentum = False
    if not _gate.wheel(direction, momentum):
        return False
    from aqt.qt import QTimer

    QTimer.singleShot(0, lambda: _fire(action, "wheel", "wheel:" + direction))
    return True


def _make_web_filter():
    from aqt.qt import QEvent, QObject

    class WebFilter(QObject):
        """On the main window's web view, while reviewing: bound mouse buttons, and the wheel."""

        def eventFilter(self, obj, ev):   # noqa: N802 (Qt's name)
            try:
                t = ev.type()
                if t in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick):
                    code = _mouse_code(ev.button())
                    if code is None or not active() or not _in_review():
                        return False
                    action = rk.lookup(cfg(), "mouse", code)
                    if not action:
                        return False   # not yours: Anki and the page get it as always
                    if t == QEvent.Type.MouseButtonPress:
                        from aqt.qt import QTimer

                        QTimer.singleShot(0, lambda: _fire(action, "mouse", "mouse:" + code))
                    return True
                if t == QEvent.Type.Wheel and wheel_active() and _in_review():
                    return _wheel_event(ev)
            except Exception as e:
                print(f"Lumen remote: mouse: {e!r}"[:300])
            return False

    return WebFilter()


def _in_review() -> bool:
    from aqt import mw

    return mw.state == "review"


def _watch_web(*_args) -> None:
    """Keep the filter on the web view's current focus proxy (Qt makes a new one now and then)."""
    global _web_filter
    from aqt import mw

    if not (active() or wheel_active()):
        return
    try:
        if _web_filter is None:
            _web_filter = _make_web_filter()
        fp = mw.web.focusProxy()
        for w in (fp, mw.web):
            if w is not None:
                w.installEventFilter(_web_filter)   # (installing twice keeps one)
    except Exception:
        pass


# ---------------------------------------------------------------- the page side (web/remote.js)
def _pad_old() -> bool:
    """Controller buttons saved before 1.1.2, not moved yet (remote_keys.migrate_pads)."""
    c = cfg()
    return c["pad_v"] < rk.PAD_V and any(b["input"]["kind"] == "pad" for b in c["bindings"])


def _migrate_pads(arg: str) -> None:
    """lumen:remote:padmigrate:{layout, codes} from the first controller a page sees."""
    if not _pad_old():
        return
    try:
        d = json.loads(arg)
    except ValueError:
        return
    if not isinstance(d, dict):
        return
    c = cfg()
    new = rk.migrate_pads(c, d.get("layout"), d.get("codes"))
    if new != c:
        _save(new)


def _page_opts() -> dict:
    return {"on": active() or _phone_on(), "typing": active(), "pad": pad_active(), "scroll": wheel_active(),
            "padOld": pad_active() and _pad_old()}


def _page_wanted() -> bool:
    o = _page_opts()
    return any(o.values())


def _remote_js() -> str:
    out = []
    for name in ("padread.js", "remote.js"):
        with open(os.path.join(_HERE, "web", name), encoding="utf-8") as f:
            out.append(f.read())
        out.append("\n")
    return "".join(out)


def _on_will_set_content(web_content, context) -> None:
    try:
        if type(context).__name__ not in ("Reviewer", "Overview", "DeckBrowser") or not _page_wanted():
            return
        from .util import WEB

        web_content.head += f"<script>window.__lumenRemote={json.dumps(_page_opts())};</script>"
        web_content.js.append(f"{WEB}/padread.js")
        web_content.js.append(f"{WEB}/remote.js")
    except Exception:
        pass


def _push_page() -> None:
    """Settings changed: tell the page that's showing (loading remote.js into it the first time)."""
    from aqt import mw

    web = getattr(mw, "web", None)
    if web is None or mw.state not in ("review", "overview", "deckBrowser"):
        return
    opts = json.dumps(_page_opts())
    if _page_wanted():
        web.eval(f"if(!window.__lumenRemoteSet){{{_remote_js()}\n}}window.__lumenRemoteSet({opts});")
    else:
        web.eval(f"window.__lumenRemoteSet&&window.__lumenRemoteSet({opts});")


def _on_page_styled(web) -> None:
    """Anki's finished-deck page is loaded by its address, never through stdHtml, so _on_will_set_content doesn't see
    it: the controller, the typing report and the wheel's edges go into it here, once Anki has set it up."""
    from aqt import mw

    if web is not getattr(mw, "web", None) or getattr(mw, "state", "") != "overview":
        return
    try:
        _push_page()
    except Exception:
        pass


def _check_typing(*_args) -> None:
    """A new question: is a field focused? (Anki focuses the type-in box itself.)"""
    from aqt import mw

    if not active():
        return
    try:
        mw.web.page().runJavaScript("!!(window.__lumenRemoteTyping&&window.__lumenRemoteTyping())",
                                    lambda on: ra.note("typing", bool(on)))
    except Exception:
        pass


def _on_card(*_args) -> None:
    _gate.card_shown()
    if wheel_active():
        from aqt import mw

        try:
            mw.web.eval("window.__lumenRemoteEdge&&window.__lumenRemoteEdge(true);")
        except Exception:
            pass


def _on_question(*args) -> None:
    _on_card()
    _check_typing()
    _apply_enabled()
    _watch_web()
    if _s["scan"]:
        _scan_clashes()


def _on_state(new_state: str, _old: str) -> None:
    _gate.reset()
    if new_state == "review":
        _watch_web()
    _apply_enabled()


# ---------------------------------------------------------------- learn my remote, test buttons
_listener = None


def _key_input(ev) -> dict | None:
    """A key press as an input, or None for one that can't be a remote button (a lone modifier)."""
    from aqt.qt import QKeyCombination, QKeySequence, Qt

    key = ev.key()
    if key in (Qt.Key.Key_Shift, Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Meta, Qt.Key.Key_AltGr,
               Qt.Key.Key_CapsLock, Qt.Key.Key_NumLock, Qt.Key.Key_ScrollLock, Qt.Key.Key_unknown, 0):
        return None
    mods = ev.modifiers()
    text = ev.text() or ""
    # a symbol typed with Shift ("!") is that symbol: Qt matches its shortcut without the Shift
    if len(text) == 1 and not text.isalnum() and text.isprintable() and not text.isspace():
        mods = mods & ~Qt.KeyboardModifier.ShiftModifier
    try:
        combo = QKeyCombination(mods, Qt.Key(key))
        code = QKeySequence(combo).toString(QKeySequence.SequenceFormat.PortableText)
    except Exception:
        return None
    if not code:
        return None
    inp = {"kind": "key", "code": code}
    inp["label"] = rk.input_label(inp)
    return inp


def _make_listener():
    from aqt.qt import QEvent, QObject, Qt, QTimer

    class Listener(QObject):
        """Installed on the QApplication only while the sheet listens. Inputs are consumed, so nothing in
        Anki reacts; Esc (cancel) and Tab (to the buttons) pass, and so do ordinary clicks."""

        def __init__(self, mode: str, action: str):
            super().__init__()
            self.mode, self.action = mode, action
            self.group: list = []
            self.timer = QTimer(self)
            self.timer.setSingleShot(True)
            self.timer.timeout.connect(self.flush)
            self.until = time.monotonic() + (12 if mode == "learn" else 35)

        def heard(self, inp: dict) -> None:
            if time.monotonic() > self.until:
                stop_listening()
                return
            if self.mode == "test":
                self.until = time.monotonic() + 35
                act = rk.lookup(cfg(), inp["kind"], inp["code"])
                _to_setup("tested", {"input": inp, "action": act, "label": ra.ACTIONS.get(act, "") if act else ""})
                return
            if not any(g["kind"] == inp["kind"] and g["code"] == inp["code"] for g in self.group):
                self.group.append(inp)
            if not self.timer.isActive():
                self.timer.start(300)   # everything within 300 ms of the first press is one group

        def flush(self) -> None:
            group, self.group = self.group, []
            if not group:
                return
            out = []
            for inp in group[:4]:
                v = check(inp, self.action)
                out.append(dict(inp, verdict=v))
            _to_setup("heard", {"inputs": out})

        def eventFilter(self, obj, ev):   # noqa: N802 (Qt's name)
            try:
                t = ev.type()
                K = QEvent.Type
                if t in (K.ShortcutOverride, K.KeyPress, K.KeyRelease):
                    if ev.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
                        return False   # the sheet's own: Esc cancels, Tab moves to its buttons
                    if t == K.ShortcutOverride:
                        ev.accept()    # no shortcut anywhere in Anki takes it
                        return True
                    if t == K.KeyPress and not ev.isAutoRepeat():
                        inp = _key_input(ev)
                        if inp:
                            self.heard(inp)
                    return True
                if t in (K.MouseButtonPress, K.MouseButtonRelease, K.MouseButtonDblClick):
                    code = _mouse_code(ev.button())
                    if code is None:
                        return False   # ordinary clicks work (the sheet's buttons)
                    if t == K.MouseButtonPress:
                        self.heard({"kind": "mouse", "code": code, "label": rk.MOUSE_NAMES[code]})
                    return True
                if t == K.Wheel:
                    try:
                        if ev.phase() == Qt.ScrollPhase.ScrollMomentum:
                            return True
                    except Exception:
                        pass
                    d = ev.angleDelta().y() or ev.pixelDelta().y()
                    if d:
                        code = "down" if d < 0 else "up"
                        self.heard({"kind": "wheel", "code": code, "label": rk.WHEEL_NAMES[code]})
                    return True
            except Exception as e:
                print(f"Lumen remote: listening: {e!r}"[:300])
            return False

    return Listener


def listen(mode: str, action: str = "") -> None:
    """Start the listening window: "learn" (for `action`) or "test"."""
    global _listener
    from aqt.qt import QApplication

    stop_listening()
    _listener = _make_listener()(mode, action)
    QApplication.instance().installEventFilter(_listener)


def stop_listening() -> None:
    global _listener
    if _listener is None:
        return
    from aqt.qt import QApplication

    try:
        QApplication.instance().removeEventFilter(_listener)
        _listener.timer.stop()
    except Exception:
        pass
    _listener = None


def heard_pad(index: str) -> None:
    """A controller button from the settings page while it listens (web/padread.js's numbers: 0 to 16 by
    position, 32 and up for a controller Lumen doesn't know). With Contanki installed it handles controllers."""
    if _listener is None or not str(index).isdigit() or int(index) > 63 or contanki():
        return
    inp = {"kind": "pad", "code": str(int(index))}
    inp["label"] = rk.input_label(inp)
    _listener.heard(inp)


def check(inp: dict, action: str) -> dict:
    """remote_keys.check with this computer's facts."""
    try:
        live = _live_keys() if inp.get("kind") == "key" else None
    except Exception:
        live = None
    # Lumen's own screen keys aren't "elsewhere": only keys outside the review and study screens count
    if live:
        for code in list(live):
            if code in rk.review_keys(_point_version(), _answer_keys()) or code in rk.overview_keys():
                live.pop(code, None)
    return rk.check(inp, action, cfg()["bindings"], _point_version(), _answer_keys(), _platform(), live)


# ---------------------------------------------------------------- the settings page
def view() -> dict:
    """Everything the Remote section shows (web/remote_setup.js)."""
    c = cfg()
    replaced = {}
    for st in ("overview", "review"):
        replaced.update(_s["replaced"].get(st, {}))
    bl = []
    for b in c["bindings"]:
        row = {"input": b["input"], "action": b["action"]}
        code = b["input"]["code"]
        if b["input"]["kind"] == "key":
            if code in replaced:
                row["replaces"] = replaced[code]
            if _s["also"].get(code):
                row["also"] = f"Another add-on also uses {b['input']['label']}."
        bl.append(row)
    pv, ak = _point_version(), _answer_keys()
    presets = []
    for pid in rk.PRESET_ORDER:
        p = rk.PRESETS[pid]
        pb = rk.preset_bindings(pid, _platform())
        presets.append({"id": pid, "label": p["label"], "tip": p["tip"], "confirm": bool(p.get("confirm")),
                        "gamepad": bool(p.get("gamepad")), "bindings": pb,
                        "affected": [[k, w] for k, w in rk.affected_anki_keys(pb, pv, ak)]})
    try:
        from aqt import mw

        pm = mw.pm
        space = bool(pm.spacebar_rates_card()) if hasattr(pm, "spacebar_rates_card") else None
        can_key = hasattr(pm, "set_answer_key")
    except Exception:
        space, can_key = None, False
    return {
        "enabled": c["enabled"], "preset": c["preset"], "gamepad": c["gamepad"], "wheel": c["wheel"],
        "finale_games": c["finale_games"], "bindings": bl, "max": rk.MAX_BINDINGS,
        "actions": [[k, v] for k, v in ra.ACTIONS.items()], "presets": presets,
        "others": [n for _i, n in others()], "contanki": contanki(), "paused": paused(),
        "phone": {"available": _phone_available(), "on": _phone_on()},
        "spaceRates": space, "canSetAnswerKey": can_key, "platform": _platform(), "summary": summary(),
        "flatpak": os.path.exists("/.flatpak-info"),   # (Anki from Flathub sees no controllers until it's allowed to)
        "padOld": _pad_old(),
    }


def _phone_available() -> bool:
    return os.path.exists(os.path.join(_HERE, "phone_server.py"))


def _to_setup(fn: str, data) -> None:
    web = _s["setup_web"]
    if web is None:
        return
    try:
        web.eval(f"window.lumenRemoteSetup&&lumenRemoteSetup.{fn}({json.dumps(data)});")
    except RuntimeError:
        _s["setup_web"] = None


def refresh_setup() -> None:
    _to_setup("update", view())


def setup_closed(web) -> None:
    """The Physical remote window closed: stop listening for a remote, and stop sending to its page."""
    stop_listening()
    if _s["setup_web"] is web:
        _s["setup_web"] = None


def _settings_cmd(cmd: str, context):
    """lumen:remote:<cmd> from the settings page. Returns the reply for pycmd's callback."""
    verb, _, arg = cmd.partition(":")
    web = getattr(context, "web", None)
    if web is not None and verb != "open":   # (Customize > Remote's Open… rows aren't the settings page)
        _s["setup_web"] = web
    c = dict(cfg())
    if verb == "view":
        _s["others"] = None   # look again: you may have added or removed one
        return view()
    if verb == "set":
        upd = json.loads(arg)
        for k in ("enabled", "gamepad", "wheel", "finale_games"):
            if k in upd and not (k == "gamepad" and upd[k] and contanki()):   # (Contanki: not turned on, not saved off)
                c[k] = bool(upd[k])
        # a game controller works as it is: turning it on brings the usual buttons if it has none yet
        if upd.get("gamepad") and c["gamepad"] and not any(b["input"]["kind"] == "pad" for b in c["bindings"]):
            room = max(0, rk.MAX_BINDINGS - len(c["bindings"]))
            c["bindings"] = list(c["bindings"]) + rk.preset_bindings("gamepad", _platform())[:room]
            c["pad_v"] = rk.PAD_V   # (the only controller buttons, and in today's numbers)
        _save(c)
        return view()
    if verb == "bindings":
        upd = json.loads(arg)
        if not any(b["input"]["kind"] == "pad" for b in c["bindings"]):
            c["pad_v"] = rk.PAD_V   # (no controller buttons from before: the new ones are in today's numbers)
        c["bindings"] = upd.get("bindings", [])
        if "preset" in upd:
            c["preset"] = upd["preset"]
        if upd.get("gamepad") and not contanki():
            c["gamepad"] = True
        _save(c)
        return view()
    if verb == "learn":
        what, _, action = arg.partition(":")
        if what == "start" and action in ra.ACTIONS:
            listen("learn", action)
        elif what == "test":
            listen("test")
        else:
            stop_listening()
        return True
    if verb == "learnpad":
        heard_pad(arg)
        return True
    if verb == "padreset":   # More > Controller buttons: back to the usual ones
        keep = [b for b in c["bindings"] if b["input"]["kind"] != "pad"]
        room = max(0, rk.MAX_BINDINGS - len(keep))
        c["bindings"] = keep + rk.preset_bindings("gamepad", _platform())[:room]
        c["pad_v"] = rk.PAD_V
        _save(c)
        return view()
    if verb == "padmigrate":
        _migrate_pads(arg)
        return view()
    if verb == "check":   # {input, action}
        upd = json.loads(arg)
        inp = rk.valid_input(upd.get("input")) or upd.get("input") or {}
        return check(inp, upd.get("action", ""))
    if verb == "spacerates":   # Set up: Anki's "Spacebar (or Enter) also answers card", so Space is Next
        from aqt import mw

        if hasattr(mw.pm, "set_spacebar_rates_card"):
            mw.pm.set_spacebar_rates_card(arg == "1")
        return view()
    if verb == "answerkey":   # Also set this in Anki's preferences
        ease, _, key = arg.partition(":")
        return _set_answer_key(int(ease), key)
    if verb == "phone":
        _open_phone()
        return True
    if verb == "open" and arg in ("phone", "physical"):   # Customize > Remote: the Phone or Physical remote window
        from . import remote_chooser

        remote_chooser.choose(arg)
        return True
    if verb == "credits":
        _open_credits()
        return True
    if verb == "pause":
        set_paused(arg == "1")
        return view()
    return None


def _set_answer_key(ease: int, code: str) -> bool:
    from aqt import mw

    if ease not in (1, 2, 3, 4) or not rk.normalize(code) or not hasattr(mw.pm, "set_answer_key"):
        return False
    mw.pm.set_answer_key(ease, code)
    _reapply_shortcuts()
    return True


def _open_phone() -> None:
    try:
        from . import phone_dialog   # (Phone remote)

        phone_dialog.show()
    except Exception:
        from aqt.utils import tooltip

        tooltip("The phone remote isn't in this copy of Lumen yet.")


def _open_credits() -> None:
    from aqt.qt import QDesktopServices, QUrl
    from aqt.utils import openLink

    try:
        from . import updater

        r = updater.repo()
    except Exception:
        r = ""
    if r:
        openLink(f"https://github.com/{r}/blob/main/docs/GUIDE.md#credits")
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.join(_HERE, "THIRD_PARTY_NOTICES.md")))


# ---------------------------------------------------------------- everything at once
def apply() -> None:
    """Settings or Pause changed: shortcuts, page and filters follow."""
    try:
        _reapply_shortcuts()
        _push_page()
        _watch_web()
        _apply_enabled()
    except Exception as e:
        print(f"Lumen remote: {e!r}"[:300])
    refresh_setup()
    try:   # the Remote button's chooser and Customize > Remote's rows, if they're open
        from . import remote_chooser

        remote_chooser.changed()
    except Exception as e:  # noqa: BLE001
        print(f"Lumen remote: {e!r}"[:300])


def set_paused(on: bool) -> None:
    ra.note("paused", on)
    apply()


def add_menu(menu) -> None:
    """Tools > Lumen > Pause remotes: checkable, shown only while remote buttons or controllers are on."""
    from aqt.qt import QAction

    from aqt import mw

    act = QAction("Pause remotes", mw, checkable=True)
    act.toggled.connect(lambda on: on != paused() and set_paused(on))
    menu.addAction(act)

    def sync() -> None:
        c = cfg()
        act.setVisible(bool(c["enabled"] or (c["wheel"])))
        act.blockSignals(True)
        act.setChecked(paused())
        act.blockSignals(False)

    menu.aboutToShow.connect(sync)
    sync()


def _scan_addons() -> list:
    try:
        from aqt import mw

        mgr = mw.addonManager
        rows = []
        for d in mgr.allAddons():
            try:
                if mgr.isEnabled(d) and d != __name__.split(".")[0]:
                    rows.append((d, mgr.addonName(d)))
            except Exception:
                rows.append((d, ""))
        return rk.detect(rows)
    except Exception:
        return []


# ---------------------------------------------------------------- the bridge
# Who may send the settings messages: the Physical remote window, everything (it is the settings page); Profile
# (Customize > Remote), only "open:phone|physical". No other page, so card JS in the Previewer, Card Layout or
# Browse can't rebind keys, change Anki's answer keys, start Learn or Test, or take the settings page's replies.
_SETTINGS_PAGES = {"PhysicalRemoteWindow": "all", "ProfileWindow": "open"}


def settings_page(context) -> str:
    """"all", "open" or "" for the page a lumen:remote:* settings message came from."""
    return _SETTINGS_PAGES.get(type(context).__name__, "")


def _main_in_front() -> bool:
    """The main window is the one in front. web/remote.js reads the controller even while Anki's top or bottom bar
    has the keyboard, so this is what keeps a press in Browse, a dialog, the Physical remote window, Party mode or
    another app from answering a card you can't see. (lumenRemoteOk is for the phone, which shows the card itself.)"""
    try:
        from aqt import mw
        from aqt.qt import QApplication

        return QApplication.activeWindow() is mw
    except Exception:
        return True


def _on_js(handled, message: str, context):
    if not message.startswith("lumen:remote:") or message.startswith("lumen:remote:flag:"):
        return handled
    from aqt import mw

    rest = message[len("lumen:remote:"):]
    from_main = getattr(context, "web", None) is mw.web or context in (
        getattr(mw, "reviewer", None), getattr(mw, "overview", None), getattr(mw, "deckBrowser", None))
    try:
        if from_main:
            verb, _, arg = rest.partition(":")
            if verb == "typing":
                ra.note("typing", arg == "1")
            elif verb == "edge":
                top, _, bottom = arg.partition(":")
                _gate.edge(top == "1", bottom == "1")
            elif verb == "padmigrate" and pad_active():
                _migrate_pads(arg)
            elif verb == "pad" and arg.isdigit() and pad_active() and _main_in_front():
                action = rk.lookup(cfg(), "pad", arg)
                if action:
                    _fire(action, "pad", "pad:" + arg)
            return (True, None)
        page = settings_page(context)
        if page == "all" or (page == "open" and rest.partition(":")[0] == "open"):
            return (True, _settings_cmd(rest, context))
        return (True, None)   # (a card preview, Card Layout, or any other page: no say over remote settings)
    except Exception as e:
        print(f"Lumen remote: {rest[:40]} failed: {e!r}"[:300])
        return (True, None)


def _on_profile_close() -> None:
    stop_listening()
    _gate.reset()
    _s["setup_web"] = None
    if paused():
        ra.note("paused", False)   # a pause lasts for this session only


_set_up = False


def setup() -> None:
    """Idempotent. Registers the hooks; nothing changes in Anki until Remote buttons are on."""
    global _set_up
    if _set_up:
        return
    _set_up = True
    from aqt import gui_hooks

    ra.setup()
    ra.subscribe(_apply_enabled)
    gui_hooks.state_shortcuts_will_change.append(_on_shortcuts)
    gui_hooks.webview_will_set_content.append(_on_will_set_content)
    if hasattr(gui_hooks, "webview_did_inject_style_into_page"):   # (Anki's finished-deck page: _on_page_styled)
        gui_hooks.webview_did_inject_style_into_page.append(_on_page_styled)
    gui_hooks.webview_did_receive_js_message.append(_on_js)
    gui_hooks.reviewer_did_show_question.append(_on_question)
    gui_hooks.reviewer_did_show_answer.append(_on_card)
    gui_hooks.state_did_change.append(_on_state)
    gui_hooks.profile_will_close.append(_on_profile_close)
