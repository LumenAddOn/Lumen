"""The top bar's More menu. When the window is too narrow for everything in the top bar, web/topbar.js tucks
the least important buttons away and shows a "More" button; pressing it opens this menu under it. It is a
native menu, so it is never cut off by the bar's short web view, works with the arrow keys, Enter and Esc and
with screen readers, and takes Lumen's frosted glass like every other menu (popups.py). Choosing an item
presses the tucked-away button itself, so another add-on's link does exactly what it would in the bar.
The same menu (and a right-click anywhere on the bar) holds the dock settings: where the capsule sits, left, centre
or right, and whether the centre is compact too. On a side it is always the compact dock (just the icons, with Timer,
Explain and your picture joined on, and Remote and Focus before them); in the centre it is the full bar unless you choose
compact there as well. You can also drag the capsule to a side. They are saved as bar_position and bar_compact (compact in the centre too) and
change the bar in place, without reloading it.
It also keeps the bar's background the same as the card page's under it while you review, and puts the Remote
button at the bar's top left (its left tray), with a small green dot while the phone remote is on. The button opens
a small chooser under it, Phone or Physical remote (remote_chooser.py); in the More menu both are items of their own.
Right of Remote sits the Focus button (focus.py): one click turns Focus on or off, and in the More menu it is a
checkable item."""

from __future__ import annotations

import json

from aqt import gui_hooks, mw
from aqt.qt import QActionGroup, QPoint, QMenu

from .util import conf, script_json, set_conf

_menu: QMenu | None = None
SIDES = ("left", "centre", "right")


def dock() -> dict:
    """The dock settings: which side of the bar it sits on, and compact (icons only, one capsule) in the centre too."""
    c = conf()
    side = c.get("bar_position")
    return {"compact": bool(c.get("bar_compact", False)), "side": side if side in SIDES else "centre"}


def is_compact(d: dict | None = None) -> bool:
    """Whether the bar shows the compact dock: always on a side, and in the centre when that's chosen too.
    (Settings saved before this, a full bar on a side, become the compact dock there.)"""
    d = d or dock()
    return bool(d["compact"]) or d["side"] != "centre"


def set_dock(compact=None, side=None, source: str = "") -> None:
    """Save a dock change and show it in the bar (which animates there) and in Profile, if it's open."""
    now = dock()
    if isinstance(compact, bool):
        now["compact"] = compact
    if side in SIDES:
        now["side"] = side
    set_conf(bar_compact=now["compact"], bar_position=now["side"])
    if source != "bar":   # (the bar has already moved itself)
        try:
            mw.toolbar.web.eval(f"window.lumenBar && lumenBar.dock({json.dumps(now)});")
        except Exception:  # noqa: BLE001  (the bar is being rebuilt)
            pass
    if source != "profile":
        from . import profile

        web = getattr(profile._dlg, "web", None) if profile._dlg is not None else None
        try:
            if web is not None:
                web.eval(f"window.lumenProfile && lumenProfile.dock && lumenProfile.dock({json.dumps(now)});")
        except RuntimeError:   # (Qt already closed the window)
            pass


def _head() -> str:
    """Before the bar first paints: the dock as you left it (no flash of the full bar)."""
    d = dock()
    cls = (["lumen-dock-compact"] if is_compact(d) else []) + ([f"lumen-dock-{d['side']}"] if d["side"] != "centre" else [])
    cls += ["lumen-dock-cc"] if d["compact"] else []   # (the setting itself, for topbar.js)
    return f"<script>document.documentElement.classList.add(...{script_json(cls)});</script>" if cls else ""


# ---- The Remote button, first on the bar's left ----
# A side capsule like Timer and Explain: the phone glyph and "Remote", just the glyph when space is short (topbar.js),
# and in the compact dock it joins the capsule on its left. A small green dot sits on the phone's corner while the
# phone remote is on (phone_server.py says when it turns on or off). Pressing it (Enter, Space or Down from the
# keyboard) opens the chooser under it (remote_chooser.py), with the button's box so it grows out of the button.
PHONE_SVG = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"'
             ' aria-hidden="true" focusable="false"><rect x="6.5" y="2.8" width="11" height="18.4" rx="2.8"/><path d="M10.6 17.8h2.8"/></svg>')


def _phone_on() -> bool:
    try:
        from . import phone_server

        return bool(phone_server.running())
    except Exception:  # noqa: BLE001  (a copy of Lumen without the phone remote)
        return False


def remote_state(on: bool) -> dict:
    """What the Remote button says, off or on (its tooltip and its screen-reader label)."""
    if on:
        return {"on": True, "label": "Remote, phone remote on", "tip": "Remote: the phone remote is on. Choose your phone or a physical remote"}
    return {"on": False, "label": "Remote", "tip": "Remote: choose your phone or a physical remote (a game controller, clicker or Bluetooth remote)"}


# the button's box in the bar, whether the keyboard pressed it (a click with no pointer) and reduced motion
_REMOTE_CLICK = ("var r=this.getBoundingClientRect();lumenCmd('lumen:bar:remote:'+JSON.stringify({l:r.left,t:r.top,r:r.right,b:r.bottom,"
                 "kb:event.detail===0,rm:matchMedia('(prefers-reduced-motion: reduce)').matches}));return false")
_REMOTE_KEY = "if(event.key===' '||event.key==='ArrowDown'){event.preventDefault();this.click();}"


def remote_html(native: bool = False) -> str:
    """native: one of Anki's own top bar links (Anki's own look, with Lumen's tools): Anki's link style, the word, and
    the green dot after it (never placed absolutely: Anki moves anything absolutely placed out of its links)."""
    import html

    st = remote_state(_phone_on())
    inner = (f'{PHONE_SVG}<span>Remote</span><i class="rm-dot" aria-hidden="true"></i>' if native
             else f'<i class="rm-ic">{PHONE_SVG}<i class="rm-dot" aria-hidden="true"></i></i><span>Remote</span>')
    return (
        f'<a class="{"hitem " if native else ""}lumen-tray-btn remote{" live" if st["on"] else ""}" href="#" role="button"'
        f' aria-haspopup="menu" aria-expanded="false"'
        f' aria-label="{html.escape(st["label"])}" title="{html.escape(st["tip"])}"'
        f' onclick="{html.escape(_REMOTE_CLICK)}" onkeydown="{html.escape(_REMOTE_KEY)}">{inner}</a>'
    )


# ---- The Focus button, right of Remote ----
# The same side capsule as Remote: a crescent moon and "Focus", just the moon when space is short (topbar.js), and in
# the More menu as a checkable item when there's no room at all. The moon is an outline while Focus is off and
# filled, on the accent's tint, while it's on; aria-pressed says which. One click (or Enter or Space) turns it on
# or off; topbar.js fills the moon as you press and asks Lumen to save it (focus.py), which keeps the Tools menu,
# Cmd+K and this button in step.
MOON = "M20.4 13.1A8.6 8.6 0 1 1 10.9 3.6a6.7 6.7 0 0 0 9.5 9.5z"
MOON_SVG = ('<svg class="fm-ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"'
            f' stroke-linejoin="round" aria-hidden="true" focusable="false"><path class="fm-fill" d="{MOON}" fill="currentColor"'
            f' stroke="none"/><path d="{MOON}"/></svg>')
_FOCUS_CLICK = ("if(window.lumenBar&&lumenBar.focusClick)lumenBar.focusClick(this,event);"
                "else lumenCmd('lumen:bar:focus');return false")
_FOCUS_KEY = "if(event.key===' '){event.preventDefault();this.click();}"


def focus_html(native: bool = False) -> str:
    """native: one of Anki's own top bar links (Anki's own look, with Lumen's tools)."""
    import html

    from . import focus

    st = focus.state()
    return (
        f'<a class="{"hitem " if native else ""}lumen-tray-btn focus{" lit" if st["on"] else ""}" href="#" role="button"'
        f' aria-pressed="{"true" if st["on"] else "false"}" aria-label="Focus" title="{html.escape(st["tip"])}"'
        f' onclick="{html.escape(_FOCUS_CLICK)}" onkeydown="{html.escape(_FOCUS_KEY)}">{MOON_SVG}<span>Focus</span></a>'
    )


def on_left_tray(content: list[str], _toolbar) -> None:
    if conf().get("restyle_ui", True):
        content.insert(0, remote_html())   # (first on the left, before any other add-on's button there)
        content.insert(1, focus_html())    # (and Focus right after it)


# ---- Anki's own look, with Lumen's tools: Explain, Remote and Focus as links in Anki's own top bar ----
# After Anki's Decks, Add, Browse, Stats and Sync, in Anki's own link style (.hitem), so they look like Anki's own and
# follow everything Anki's bar does (its light and dark mode, its glass while you review, hiding while you study).
# They do what they do in Lumen's look: Explain opens beside your cards, Remote opens its chooser under it, and Focus
# turns on or off (a pressed look in Anki's link colour while it's on). web/ankibar.css styles them; the bar gets
# only that and the little lumenCmd below, not Lumen's look. The phone, moon and bulb show in place of the words
# when the window is narrow.
BULB_SVG = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"'
            ' aria-hidden="true" focusable="false"><path d="M9 18h6"/><path d="M10 21h4"/>'
            '<path d="M12 3a6 6 0 0 0-3.6 10.8c.6.5 1 1.2 1.1 2V16h5v-.2c.1-.8.5-1.5 1.1-2A6 6 0 0 0 12 3z"/></svg>')
STOPWATCH_SVG = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"'
                 ' aria-hidden="true" focusable="false"><circle cx="12" cy="13.5" r="7.5"/><path d="M12 13.5V10"/><path d="M10 2.5h4"/></svg>')


def explain_html() -> str:
    import html

    from .util import key_label

    tip = (f"Explain: Google, ChatGPT, Claude or OpenEvidence beside your cards, with your own account (no API key)"
           f" · {key_label('Ctrl+Shift+L')}")
    return (f'<a class="hitem lumen-tray-btn chat" href="#" role="button" aria-label="Explain" title="{html.escape(tip)}"'
            f' onclick="return lumenCmd(\'lumen:chat:toggle\'), false">{BULB_SVG}<span>Explain</span></a>')


def timer_html() -> str:
    """The study timer, as a link (always there, hidden while the timer is off, so turning it on or off doesn't
    redraw the bar: pomodoro.set_enabled). web/ankibar.js shows its time and opens its menu."""
    try:
        from . import pomodoro

        on = pomodoro.enabled()
    except Exception:  # noqa: BLE001
        on = False
    hide = "" if on else ' style="display:none"'
    return (f'<a id="lumen_pomo" class="hitem lumen-tray-btn pomo" href="#" role="button" aria-label="Study timer"'
            f' title="Study timer: click for options"{hide} onclick="return lumenPomoMenu(this)">{STOPWATCH_SVG}<span>Timer</span></a>')


def on_links(links: list[str], _toolbar) -> None:
    from .util import look

    if look() == "tools":
        links.extend([explain_html(), remote_html(native=True), focus_html(native=True), timer_html()])


_REMOTE_JS = ("(function(s){var b=document.querySelector('.lumen-tray-btn.remote');if(!b)return;"
              "b.classList.toggle('live',s.on);b.setAttribute('aria-label',s.label);b.title=s.tip;})(%s);")


def phone_live(on: bool) -> None:
    """The phone remote turned on or off: the Remote button's dot, tooltip and label follow, without a reload,
    and so do the chooser and Profile's Remote rows if they're open."""
    try:
        mw.toolbar.web.eval(_REMOTE_JS % json.dumps(remote_state(bool(on))))
    except Exception:  # noqa: BLE001  (the bar is being rebuilt: it draws the new state itself)
        pass
    try:
        from . import remote_chooser, remote_input

        remote_input.refresh_setup()   # (the Physical remote window's Phone remote row)
        remote_chooser.changed()
    except Exception:  # noqa: BLE001
        pass


def _from_bar(context) -> bool:
    try:
        from aqt.toolbar import Toolbar, TopToolbar

        return isinstance(context, (Toolbar, TopToolbar))
    except ImportError:
        return type(context).__name__ in ("Toolbar", "TopToolbar")


def _on_set_content(web_content, context) -> None:
    if type(context).__name__ not in ("Toolbar", "TopToolbar"):
        return
    if conf().get("restyle_ui", True):
        web_content.head += _head()
        return
    from .util import WEB, look

    if look() == "tools":   # (Explain, Remote, Focus and the timer among Anki's own links: on_links)
        web_content.css.append(f"{WEB}/ankibar.css")
        web_content.js.append(f"{WEB}/ankibar.js")


def _open(arg: str) -> None:
    global _menu
    web = mw.toolbar.web
    try:
        d = json.loads(arg)
    except ValueError:
        return
    m = QMenu(web)
    first = None
    rows = None
    for it in d.get("items") or []:
        if it.get("sep"):
            m.addSeparator()
            continue
        if it.get("remote"):   # the Remote button, tucked away: Phone and Physical remote, each an item
            from . import remote_chooser

            if rows is None:
                rows = {r["id"]: r for r in remote_chooser.state()["items"]}
            row = rows.get(it["remote"])
            if row is None:
                continue
            a = m.addAction(remote_chooser.menu_label(row))
            a.setToolTip(row["sub"])
            a.triggered.connect(lambda _=False, k=row["id"]: remote_chooser.choose(k))
            first = first or a
            continue
        if it.get("focus"):   # the Focus button, tucked away: a checkable item
            from . import focus

            a = m.addAction("Focus")
            a.setCheckable(True)
            a.setChecked(focus.on())
            a.setToolTip(focus.state()["tip"])
            a.triggered.connect(lambda on=False: focus.set_on(bool(on), "more"))
            first = first or a
            continue
        a = m.addAction(str(it.get("label") or "")[:80].replace("&", "&&"))   # (a menu reads & as a shortcut mark)
        i = int(it.get("i", -1))
        a.triggered.connect(lambda _=False, i=i: web.eval(f"window.lumenBar && lumenBar.activate({i});"))
        first = first or a
    if d.get("dock"):   # the dock's own settings, last
        if first is not None:
            m.addSeparator()
        now = dock()
        group = QActionGroup(m)
        for side, label in (("left", "Move to the left"), ("centre", "Move to the centre"), ("right", "Move to the right")):
            a = m.addAction(label)
            a.setCheckable(True)
            a.setChecked(now["side"] == side)
            group.addAction(a)
            a.triggered.connect(lambda _=False, side=side: set_dock(side=side))
            first = first or a
        m.addSeparator()
        a = m.addAction("Compact in the centre too")   # (on a side it always is)
        a.setCheckable(True)
        a.setChecked(now["compact"])
        a.triggered.connect(lambda on: set_dock(compact=bool(on)))
    if first is None:
        web.eval("window.lumenBar && lumenBar.closed();")
        return
    m.aboutToHide.connect(lambda: web.eval("window.lumenBar && lumenBar.closed();"))
    # under the More button, its left edge on the button's; right-aligned to it when that would run past the bar
    z = web.zoomFactor() or 1.0
    width = m.sizeHint().width()
    left = float(d.get("l", 0)) * z
    if left + width > float(d.get("w", 0)) * z:
        left = float(d.get("r", 0)) * z - width
    pos = web.mapToGlobal(QPoint(int(max(0, left)), int(float(d.get("y", 0)) * z) + 4))
    if d.get("kb"):
        m.setActiveAction(first)   # opened from the keyboard: the first item is ready for the arrow keys and Enter
    _menu = m   # (kept, or it's gone before it shows)
    m.popup(pos)


# The bar has no strip of its own: it shows what the page under it shows (lumen.css). While you review, that page
# is the card's, and a card whose template sets its own background colour would leave the bar in the theme's
# colour above it, a band. So after each card is shown the bar takes the card page's colour when it differs from
# the theme's (and goes back to the theme's own background when it doesn't, or when you leave the reviewer).
# (A page still fading into its colour is read at the end of its fade.)
_CARD_BG_JS = """(function(){var r=document.documentElement,b=document.body;
if(!b||!r.classList.contains('lumen-reviewer')||r.classList.contains('lumen-bgimg'))return '';
var c=getComputedStyle(b).backgroundColor,p=document.createElement('i');
(b.getAnimations?b.getAnimations():[]).forEach(function(a){if(a.transitionProperty==='background-color'){var k=a.effect.getKeyframes();if(k.length)c=k[k.length-1].backgroundColor||c;}});
p.style.cssText='position:absolute;visibility:hidden;background:var(--l-bg)';b.appendChild(p);
var t=getComputedStyle(p).backgroundColor;p.remove();
return (c===t||/^rgba\\(.*,\\s*0\\)$/.test(c)||c==='transparent')?'':c;})()"""


def _set_under(color) -> None:
    color = color if isinstance(color, str) and len(color) < 64 and color.startswith("rgb") else ""
    try:
        mw.toolbar.web.eval(f"window.lumenBar && lumenBar.under({json.dumps(color)});")
    except Exception:  # noqa: BLE001  (the bar is being rebuilt)
        pass


def match_card(*_args) -> None:
    if mw.state != "review" or getattr(mw, "web", None) is None:
        return
    try:
        mw.web.evalWithCallback(_CARD_BG_JS, lambda c: _set_under(c) if mw.state == "review" else None)
    except Exception:  # noqa: BLE001
        pass


def _on_state(new_state: str, _old: str) -> None:
    if new_state != "review":
        _set_under("")


def on_js(handled, message: str, context):
    if message == "lumen:bar:remote" or message.startswith("lumen:bar:remote:"):   # the Remote button: the chooser
        if _from_bar(context) and mw.col is not None:   # (only from the top bar)
            from . import remote_chooser

            try:
                d = json.loads(message[len("lumen:bar:remote:"):]) if message.startswith("lumen:bar:remote:") else {}
            except ValueError:
                d = {}
            remote_chooser.open_at(mw.toolbar.web, d if isinstance(d, dict) else {})
        return (True, None)
    if message.startswith("lumen:bar:more:"):
        if _from_bar(context):   # (only the bar's own More button or right-click, never a card's script)
            _open(message[len("lumen:bar:more:"):])
        return (True, None)
    if message.startswith("lumen:bar:dock:"):   # dragged there in the bar
        try:
            d = json.loads(message[len("lumen:bar:dock:"):])
        except ValueError:
            return (True, None)
        if isinstance(d, dict):
            set_dock(compact=d.get("compact"), side=d.get("side"), source="bar")
        return (True, None)
    return handled


def _keep_bar_ours() -> None:
    """Anki copies the card page's background onto the top bar on every card it shows ("updateToolbar" ->
    TopWebView.update_background_image, and again after a theme change), rewriting every size in it to 100vw.
    With Lumen's picture that left the bar part picture and part the picture's dark edge colour: it looked
    black while you review. Lumen already keeps the bar matched itself (the one picture shared across the
    window, and match_card for a card with its own colour), so while Lumen styles Anki the copy is skipped."""
    try:
        from aqt.toolbar import TopWebView
    except Exception:  # noqa: BLE001
        return
    orig = getattr(TopWebView, "update_background_image", None)
    if orig is None or getattr(orig, "_lumen", False):
        return

    def update_background_image(self, *a, **k):
        if conf().get("restyle_ui", True):
            match_card()
            return None
        return orig(self, *a, **k)

    update_background_image._lumen = True
    TopWebView.update_background_image = update_background_image

    # ...and leaving the cards, Anki wipes the bar's background (elevate: removeProperty("background")), which took
    # Lumen's picture with it and showed whatever was under it. With Lumen's look on, only the "flat" class goes,
    # and the picture is placed again across the window.
    orig_elevate = getattr(TopWebView, "elevate", None)
    if orig_elevate is not None and not getattr(orig_elevate, "_lumen", False):
        def elevate(self, *a, **k):
            if conf().get("restyle_ui", True):
                self.eval('document.body.classList.remove("flat");')
                try:
                    from . import background

                    if background._watcher is not None and background.active():
                        background._watcher.t.start(0)
                except Exception:  # noqa: BLE001
                    pass
                return None
            return orig_elevate(self, *a, **k)

        elevate._lumen = True
        TopWebView.elevate = elevate


def setup() -> None:
    _keep_bar_ours()
    gui_hooks.webview_did_receive_js_message.append(on_js)
    gui_hooks.webview_will_set_content.append(_on_set_content)
    gui_hooks.top_toolbar_will_set_left_tray_content.append(on_left_tray)
    gui_hooks.top_toolbar_did_init_links.append(on_links)
    gui_hooks.reviewer_did_show_question.append(match_card)
    gui_hooks.reviewer_did_show_answer.append(match_card)
    gui_hooks.state_did_change.append(_on_state)
