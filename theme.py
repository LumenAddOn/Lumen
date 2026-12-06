"""Injects Lumen's stylesheet/runtime into Anki's built-in webviews and keeps
every open view in sync when the theme changes."""

from __future__ import annotations

import json

from aqt import gui_hooks, mw

from .util import conf, effective_theme, look, script_json, WEB


def _ctx_class(context) -> str | None:
    """Map an Anki webview context object to a Lumen page class."""
    name = type(context).__name__ if context is not None else ""
    return {
        "Toolbar": "lumen-toolbar",
        "TopToolbar": "lumen-toolbar",
        "DeckBrowser": "lumen-page lumen-decks",
        "Overview": "lumen-page lumen-overview",
        "Reviewer": "lumen-reviewer",
        "ReviewerBottomBar": "lumen-bottom lumen-rvbar",
        "DeckBrowserBottomBar": "lumen-bottom",
        "OverviewBottomBar": "lumen-bottom lumen-ovbar",
        "BottomBar": "lumen-bottom",
    }.get(name)


TINTED_STATES = ("deckBrowser", "overview")
STUDY_STATES = ("deckBrowser", "overview", "review")   # your decks, a deck's page, its cards: frosted in Focus (lumen.css)
# leaving them in Focus, the next screen starts frosted and clears; between them, the frost just stays
_frost = {"out_until": 0.0, "keep_until": 0.0}
# your decks, a deck's page, its cards: going back up that way, the next screen settles in from above (the way the
# one you left went), going in it rises from below (html.lumen-back, lumen.css)
_DEPTH = {"deckBrowser": 0, "overview": 1, "review": 2}
_back = {"until": 0.0}


def _frosted() -> bool:
    """Focus is on and a picture is behind the window: the cards page has the frosted layer."""
    try:
        from . import background, focus

        return bool(focus.on()) and bool(conf().get("restyle_ui", True)) and background.active() is not None
    except Exception:  # noqa: BLE001
        return False


def frost_out_now() -> bool:
    import time

    return time.monotonic() < _frost["out_until"]


def _going_back() -> bool:
    import time

    return time.monotonic() < _back["until"]


def frost_keep_now() -> bool:
    import time

    return time.monotonic() < _frost["keep_until"]


def on_state_will_change(new_state: str, old_state: str) -> None:
    """In Focus, set before Anki builds the next screen: going between your decks, a deck's page and its cards, the
    new page starts frosted, so the frost doesn't fade out and back in. (Leaving them for another screen, the top bar
    frosts out in place: on_state_change.)"""
    import time

    frosted = old_state in STUDY_STATES and _frosted()
    now = time.monotonic()
    back = new_state in _DEPTH and old_state in _DEPTH and _DEPTH[new_state] < _DEPTH[old_state]
    _back["until"] = now + 1.5 if back else 0.0
    _frost["out_until"] = now + 1.5 if frosted and new_state not in STUDY_STATES else 0.0
    _frost["keep_until"] = now + 1.5 if frosted and new_state in STUDY_STATES else 0.0
MOTION = {"relaxed": 1.0, "standard": 0.7, "snappy": 0.45}


def _bg_head(context_name: str | None) -> str:
    from . import background

    return background.head(context_name)


def main_view_offset() -> int:
    """How far below the top toolbar's top edge the main page starts, so both
    views can draw one continuous background tint."""
    try:
        from aqt.qt import QPoint

        tb = mw.toolbar.web
        if not tb.isVisible():
            return 0
        off = mw.web.mapTo(mw, QPoint(0, 0)).y() - tb.mapTo(mw, QPoint(0, 0)).y()
        return off if 0 <= off <= 200 else min(tb.height(), 60)  # mid-resize the numbers can be junk
    except Exception:
        return 0


AVATARS = {"pip": "Pip", "drift": "Drift", "lotus": "Lotus", "ember": "Ember", "dew": "Dew", "orb": "Nova", "pulse": "Echo", "nebula": "Atlas", "mercury": "Mercury", "aura": "Aura", "flux": "Flux"}
# avatars from an earlier version → the closest current one
_RENAMED = {"halo": "aura", "bloom": "mercury", "spark": "flux", "prism": "nebula", "bot": "pip"}
_OLD_NAMES = {"Echo", "Mochi", "Spark", "Prism", "Bit"}


def assistant_info() -> dict:
    """The assistant you picked in Profile: its look and its name."""
    a = conf().get("assistant") or {}
    kind = a.get("avatar")
    name = (a.get("name") or "").strip()[:24]
    if kind in _RENAMED:
        kind = _RENAMED[kind]
        if name in _OLD_NAMES:
            name = ""  # it was the old default name: use the new one
    if kind not in AVATARS:
        kind = "pip"
    name = name or AVATARS[kind]
    return {"avatar": kind, "name": name}


PERSONAS = ("lively", "balanced", "quiet")


def persona() -> str:
    """How lively your assistant is while you study (Profile → Your study assistant)."""
    p = conf().get("buddy_personality") or "balanced"
    if not conf().get("mascot_reacts_to_answers", True):   # an older, hidden setting: no reactions at all
        return "quiet"
    return p if p in PERSONAS else "balanced"


def keep_chat() -> bool:
    return bool(conf().get("pip_keep_chat", False))


def _chat_open() -> bool:
    if not keep_chat():
        return False
    try:
        from .assistant import session

        return bool(session.shown)
    except Exception:  # noqa: BLE001
        return False


def page_globals(c: dict | None = None) -> dict:
    """window.LUMEN on a page: what your assistant and the tools read (whether it shows, how fast things move, who it
    is, its personality, the chat kept open)."""
    c = conf() if c is None else c
    return {'mascot': bool(c.get('mascot_enabled', True)), 'motion': MOTION.get(c.get('motion', 'relaxed'), 1),
            'assistant': assistant_info(), 'persona': persona(), 'keepChat': keep_chat(), 'chatOpen': _chat_open()}


def head_snippet(page_class: str, context_name: str | None = None, sb_wait: bool = False, theme: str | None = None) -> str:
    """Runs before first paint so there's no flash of the old theme. sb_wait: no scrollbar until lumen.js has fitted
    the page (lumen.css lumen-sb-wait; only where lumen.js comes too). theme: another theme than Lumen's own now (the
    Explain bubble's header in Anki's own look: Follow Anki), which brings no picture."""
    c = conf()
    eff = effective_theme()
    theme = theme or eff
    classes = page_class.split()
    top = 0
    if "lumen-toolbar" in classes and mw.state in TINTED_STATES:
        classes.append("lumen-tinted")
    if "lumen-toolbar" in classes and mw.state in STUDY_STATES:
        classes.append("lumen-study")
    frosty = any(k in classes for k in ("lumen-reviewer", "lumen-overview", "lumen-decks", "lumen-bottom"))
    if frost_keep_now() and frosty:
        classes.append("lumen-frost-keep")
    if ("lumen-decks" in classes or "lumen-overview" in classes) and _going_back():
        classes.append("lumen-back")
    if "lumen-decks" in classes or "lumen-overview" in classes:
        top = main_view_offset()
    ww = ""
    if context_name in ("DeckBrowser", "Overview", "Reviewer", "Toolbar", "TopToolbar") or "BottomBar" in (context_name or ""):
        # (the Explain bubble has room of its own, so the main window's views are narrower: the tint stays pinned)
        from . import sidebar

        pin = sidebar.pinned_width()
        ww = f"r.style.setProperty('--l-ww','{pin}px');" if pin else ""
    return (
        "<script>(function(){var r=document.documentElement;"
        f"r.classList.add('lumen',...{script_json(classes + (['lumen-sb-wait'] if sb_wait else []))});"
        f"r.style.setProperty('--l-top','{top}px');" + ww +
        f"r.dataset.lumenTheme={script_json(theme)};"
        f"window.LUMEN={script_json(page_globals(c))};"
        f"r.style.setProperty('--l-motion','{MOTION.get(c.get('motion', 'relaxed'), 1)}');"
        # The same screen rebuilt moments after it was left (a refresh, not a visit): load "quiet":
        # no entrance animations, same scroll position, your assistant stays put.
        f"try{{var k={script_json(' '.join(classes))},L=JSON.parse(sessionStorage.getItem('lumenLeft')||'null');"
        "if(L&&L.k===k&&Date.now()-L.t<3000){r.classList.add('lumen-quiet');window.LUMEN_RESTORE_Y=L.y||0;}"
        # Coming back to a screen you've already seen this session: a short, simple fade-up, not the full entrance.
        "var S='lumenSeen:'+k;if(sessionStorage.getItem(S))r.classList.add('lumen-revisit');else sessionStorage.setItem(S,'1');"
        "addEventListener('pagehide',function(){try{sessionStorage.setItem('lumenLeft',JSON.stringify({k:k,t:Date.now(),y:scrollY}))}catch(e){}});"
        "}catch(e){}"
        "})();</script>"
        + (_bg_head(context_name) if theme == eff else "")
        + (_PANEL_OPENING if "lumen-panel" in classes and _page_dark() else "")
    )


# One of Lumen's own windows opening (html.lumen-panel) in a dark theme. While a page's root has a dark colour scheme,
# Chromium paints its own dark canvas colour (#121212), not the window's, in the frames it shows before the page is
# drawn: a flash of a second shade as Profile, Schedule or a remote window opened (7 of 10 openings of Profile on Anki
# 23.10). So the root has a light scheme until the page has been up a moment (from its very first style: once it has
# been dark, the flashes stay), and the body, which is all you see, keeps the dark one.
_PANEL_OPENING = (
    "<style>html.lumen-panel.lumen-opening{color-scheme:light !important}"
    "html.lumen-panel.lumen-opening body{color-scheme:dark !important}</style>"
    "<script>(function(){var r=document.documentElement;r.classList.add('lumen-opening');"
    "addEventListener('load',function(){setTimeout(function(){r.classList.remove('lumen-opening')},2000)})})();</script>"
)


def _page_dark() -> bool:
    """Whether Lumen's pages have a dark colour scheme now (lumen.css: the theme's; your picture's own; Follow Anki's
    follows Anki's dark mode)."""
    t = effective_theme()
    if t == "custom":
        from . import background

        bg = background.active()
        return bool(bg and bg.get("dark"))
    if t == "system":
        try:
            from aqt.theme import theme_manager

            return bool(theme_manager.night_mode)
        except Exception:  # noqa: BLE001
            return False
    from .browser_skin import PALETTES

    return bool(PALETTES.get(t, PALETTES["glass"])["dark"])


# Anki's own look, with Lumen's tools: the screens that get the tools, and the class each is known by (mascot.js keeps
# a spot of its own for each, and "Show your assistant on every screen" off keeps it to your decks).
TOOL_PAGES = {"DeckBrowser": "lumen-decks", "Overview": "lumen-overview", "Reviewer": "lumen-reviewer"}


_tools_last = {"cls": None}


def _chat_back(cls: str) -> bool:
    """Anki rebuilds its whole deck list or deck page after many changes (a deck added or renamed by your assistant,
    the Browse window closing). With the chat open on it, the same screen built again brings the chat back, as if
    nothing had happened (Lumen's own home screen updates in place instead)."""
    same = _tools_last["cls"] == cls
    _tools_last["cls"] = cls
    if not same:
        return False
    try:
        from .assistant import session

        return bool(session.shown) and not getattr(session, "in_pipwin", False)
    except Exception:  # noqa: BLE001
        return False


def tools_content(web_content, context) -> None:
    """Anki's own look, with Lumen's tools (Tools > Lumen > Look): your decks, a deck's page and the cards exactly as
    Anki draws them, plus the Cmd+K bar, your assistant and its chat. Not Lumen's stylesheet or runtime (they lay
    Lumen's look out), its theme, its home screen or study page: only the tools and the colours they're made from,
    in Anki's own light and dark mode (tools.css). (The top bar's Explain, Remote and Focus: topbar.py.)"""
    cls = TOOL_PAGES.get(type(context).__name__ if context is not None else "")
    if not cls:
        return
    g = page_globals()
    g["chatBack"] = _chat_back(cls)
    # who your assistant is and how it behaves, before mascot.js and avatars.js read it (they boot from the head)
    web_content.head += ("<script>(function(){document.documentElement.classList.add('lumen-tools'," + script_json(cls)
                         + ");window.LUMEN=" + script_json(g) + ";})();</script>")
    web_content.head += f'<script src="{WEB}/avatars.js"></script><script src="{WEB}/mascot.js"></script>'
    web_content.css.append(f"{WEB}/tools.css")
    web_content.css.append(f"{WEB}/assistant.css")
    web_content.css.append(f"{WEB}/timermenu.css")   # (the study timer's menu, from the Timer link in Anki's top bar)
    web_content.js.append(f"{WEB}/tools.js")
    web_content.js.append(f"{WEB}/assistant.js")
    web_content.js.append(f"{WEB}/timermenu.js")


def tools_into_page(web) -> None:
    """Anki's finished-deck page (congrats) is loaded by its address, never through stdHtml, so on_will_set_content
    doesn't see it: with Anki's own look with Lumen's tools, the same tools go into it once Anki has finished setting
    it up (gui_hooks.webview_did_inject_style_into_page), so Cmd+K, your assistant and the timer's menu are there too."""
    if web is not getattr(mw, "web", None) or getattr(mw, "state", "") != "overview" or look() != "tools":
        return
    g = page_globals()
    g["chatBack"] = False
    css = [f"{WEB}/tools.css", f"{WEB}/assistant.css", f"{WEB}/timermenu.css"]
    js = [f"{WEB}/avatars.js", f"{WEB}/mascot.js", f"{WEB}/tools.js", f"{WEB}/assistant.js", f"{WEB}/timermenu.js"]
    try:
        web.eval("(function(r,G,css,js){if(window.__lumenToolsIn)return;window.__lumenToolsIn=1;"
                 "r.classList.add('lumen-tools','lumen-overview');window.LUMEN=G;var h=document.head||r;"
                 # (the finish celebration may have put the tools' colours in already: celebrate._colours_js)
                 "css.forEach(function(u,i){if(i===0&&document.getElementById('lumen-tools-css'))return;var l=document.createElement('link');"
                 "l.rel='stylesheet';l.href=u;if(i===0)l.id='lumen-tools-css';h.appendChild(l)});"
                 "js.forEach(function(u){var s=document.createElement('script');s.src=u;s.async=false;h.appendChild(s)})})"
                 f"(document.documentElement,{script_json(g)},{script_json(css)},{script_json(js)});")
    except Exception:  # noqa: BLE001  (Qt already closed the view)
        pass


def on_will_set_content(web_content, context) -> None:
    c = conf()
    if type(context).__name__ in ("DeckBrowser", "Overview", "Reviewer"):
        _drawn["look"] = look(c)
    if not c.get("restyle_ui", True):
        paint_window()   # (Anki's own window again, if Lumen's look was just turned off)
        if look(c) == "tools":
            tools_content(web_content, context)
        return
    if type(context).__name__ in ("DeckBrowser", "Overview", "Reviewer", "TopToolbar", "Toolbar") or "BottomBar" in type(context).__name__:
        paint_canvas()   # before the new page paints: the theme's colour, not Anki's (no flash of the default)
    cls = _ctx_class(context)
    if not cls:
        return
    web_content.css.append(f"{WEB}/lumen.css")
    web_content.js.append(f"{WEB}/lumen.js")
    if c.get("hide_other_heatmaps"):
        # The "Review Heatmap" add-on's container.
        web_content.head += "<style>#rh-container,.rh-container{display:none!important}</style>"
    if "lumen-reviewer" in cls and c.get("theme_cards", True):
        cls += " lumen-theme-cards"
    web_content.head += head_snippet(cls, type(context).__name__, sb_wait=True)
    from . import intro
    if "lumen-toolbar" in cls or "lumen-bottom" in cls:
        web_content.head += intro.cover_head(type(context).__name__)  # dark until the boot intro lifts its curtain
    if "lumen-toolbar" in cls:
        web_content.js.append(f"{WEB}/topbar.js")  # the top bar adapts to the window's width (topbar.py)
    if "lumen-decks" in cls and intro.pending():
        web_content.head += intro.head()
        web_content.js.extend(intro.scripts())
    if "lumen-decks" in cls:
        web_content.css.append(f"{WEB}/home.css")
        web_content.js.append(f"{WEB}/decknav.js")
        web_content.js.append(f"{WEB}/home.js")
        web_content.css.append(f"{WEB}/onboard.css")  # first-run welcome tour
        web_content.js.append(f"{WEB}/onboard.js")
        web_content.css.append(f"{WEB}/coach.css")   # and your assistant showing you around after it
        web_content.js.append(f"{WEB}/coach.js")
    if "lumen-reviewer" in cls or "lumen-decks" in cls or "lumen-overview" in cls:
        from . import syncpill  # sync status lives in the corner, not in a popup
        web_content.css.append(f"{WEB}/timermenu.css")  # the top-right Timer chip's menu
        web_content.js.append(f"{WEB}/timermenu.js")
        web_content.head += syncpill.head()
        web_content.js.extend(syncpill.scripts())
    if "lumen-reviewer" in cls or "lumen-decks" in cls or "lumen-overview" in cls:  # Pip travels with you
        # who the assistant is (Pip, Nova, Echo…), and Pip itself: in the head, so it's on the page from the moment the
        # body starts (mascot.js), before the browser draws its first frame. As one of the body's scripts it came
        # after a dozen others, and the new screen showed for a few frames without it (it blinked out between screens)
        web_content.head += f'<script src="{WEB}/avatars.js"></script><script src="{WEB}/mascot.js"></script>'
        web_content.css.append(f"{WEB}/assistant.css")  # ⌘K bar + Pip's chat bubbles
        web_content.js.append(f"{WEB}/assistant.js")


def all_webviews():
    views = [getattr(mw, "web", None), getattr(getattr(mw, "toolbar", None), "web", None), getattr(mw, "bottomWeb", None)]
    from . import dashboard, loader, party_host, phone_dialog, pipwin, profile, remote_window, sidebar, takebreak

    views += sidebar.webviews() + dashboard.webviews() + takebreak.webviews() + phone_dialog.webviews() + party_host.webviews()
    views += remote_window.webviews()   # the Physical remote window
    # Lumen's own windows follow a new theme too (Profile, Pip's window, the loading card)
    for owner in (profile._dlg, pipwin._win, loader._win):
        web = getattr(owner, "web", None) if owner is not None else None
        try:
            if web is not None:
                web.isHidden()   # (raises if Qt has already deleted it)
                views.append(web)
        except RuntimeError:
            pass
    return [v for v in views if v is not None]


_drawn = {"look": None}   # the look the main window was last drawn in (tools_content / on_will_set_content)


def set_look(key: str, source: str = "") -> bool:
    """Choose the look (Tools > Lumen > Look, Customize > Appearance, Look in the Cmd+K bar): Lumen's look, Anki's own
    look with Lumen's tools, or Anki's own look only. Every screen of the main window is drawn again in it, the
    Explain bubble's bay follows, and an open Customize shows the choice (unless it made it). False: no change.
    (Chosen again after the config editor changed it, it's drawn: the screens may still be in the old one.)"""
    from .util import LOOKS, look_settings, set_conf

    if key not in LOOKS or (key == look() and key == (_drawn["look"] or key)):
        return False
    set_conf(**look_settings(key))
    relook(key, source)
    return True


def relook(key: str | None = None, source: str = "") -> None:
    """Draw every screen of the main window, and Lumen's buttons in Anki's open windows, in the look now chosen."""
    key = key or look()
    _drawn["look"] = key
    try:   # (a startup animation still to come or under way has no place now: its curtain comes down)
        from . import intro

        if not intro._s["played"]:
            intro._finish()
    except Exception:  # noqa: BLE001
        pass
    try:
        from . import home

        home.reload_fully()   # (a different page, not an update)
    except Exception:  # noqa: BLE001
        pass
    try:
        mw.toolbar.draw()
        # your decks, a deck's page or the card, and the bottom bar, built again in the new look now (mw.reset waits
        # while another window has the focus, and never rebuilds the card page: the reviewer only swaps the card)
        st = getattr(mw, "state", "")
        if mw.col is None:
            paint_window()
        elif st == "deckBrowser":
            mw.deckBrowser.refresh()
        elif st == "overview":
            mw.overview.refresh()
        elif st == "review":
            mw.reviewer.show()   # (the card's question again, on a page built in the new look)
        else:
            mw.reset()
    except Exception as e:  # noqa: BLE001  (one view failing never stops the rest)
        print(f"Lumen: look: {e!r}"[:300])
    if key != "lumen":   # (behind the pages, Anki's own colour again, not the theme's: theme.paint_view)
        try:
            from aqt import colors
            from aqt.theme import theme_manager

            for web in (mw.toolbar.web, mw.web, mw.bottomWeb):
                web.page().setBackgroundColor(theme_manager.qcolor(colors.CANVAS))
        except Exception:  # noqa: BLE001
            pass
    try:   # Explain's header, its bay and glass: Lumen's theme, or Anki's own light or dark (background.apply_live)
        from . import background

        background.apply_live()
    except Exception:  # noqa: BLE001
        pass
    try:   # your assistant's buttons in Browse, Add and Stats, an open Browse window's skin, Anki's built-in pages
        from . import browser_skin, pages, pipwin

        pipwin.follow_look()
        browser_skin.refresh_open_browser()
        pages.refresh()
    except Exception as e:  # noqa: BLE001
        print(f"Lumen: look: {e!r}"[:300])
    if source != "profile":
        try:
            from . import profile

            web = getattr(profile._dlg, "web", None) if profile._dlg is not None else None
            if web is not None:
                web.eval(f"window.lumenProfile && lumenProfile.look && lumenProfile.look({json.dumps(key)});")
        except RuntimeError:   # (Qt already closed the window)
            pass


def _watch_config_editor() -> None:
    """Tools > Add-ons > Config: restyle_ui or lumen_tools changed there draws the screens in that look at once, as
    choosing it in Tools > Lumen > Look does. (Anki keeps one config action per add-on: the earlier one runs first.)"""
    try:
        from . import util

        am = mw.addonManager
        prev = am.configUpdatedAction(am.addonFromModule(__name__)) or util._config_edited
    except Exception:  # noqa: BLE001
        return

    def edited(new) -> None:
        prev(new)
        if _drawn["look"] is not None and look() != _drawn["look"]:
            relook()

    try:
        am.setConfigUpdatedAction(__name__, edited)
    except Exception:  # noqa: BLE001
        pass


def broadcast_theme(theme: str, flourish_on=None) -> None:
    from . import sidebar
    from .util import window_theme

    side = {id(v) for v in sidebar.webviews()}   # (Explain's header: the window's theme, Follow Anki in Anki's own look)
    for web in all_webviews():
        fl = "{x:50,y:0}" if web is flourish_on else "null"
        t = window_theme() if id(web) in side else theme
        web.eval(f"window.lumenSetTheme && lumenSetTheme({json.dumps(t)}, {fl});")
        paint_view(web)
    paint_canvas()
    from . import pipwin

    pipwin.refresh_buttons()


def canvas_color() -> str:
    """What a window shows before its page has painted: the theme's background (your picture's
    average colour for your own background)."""
    if effective_theme() == "custom":
        from .util import active_picture

        avg = active_picture().get("avg")
        if isinstance(avg, str) and avg.startswith("#"):
            return avg
    from .util import theme_colors

    return theme_colors()[0]


def _is_window(web) -> bool:
    """One of Lumen's own windows (settings, the remotes, Pip…), not the main window or the loading card."""
    try:
        win = web.window()
        return win is not mw and type(win).__name__ != "LoaderWindow"
    except Exception:  # noqa: BLE001
        return False


def window_canvas() -> str:
    """What one of Lumen's own windows shows before its page has painted: its plain backdrop
    (background.window_color) while a picture theme is on, the theme's background otherwise."""
    if effective_theme() == "custom":
        from . import background

        bg = background.active()
        if bg:
            return background.window_color(bg)
    return canvas_color()


def paint_view(web) -> None:
    """One web view: Lumen's background behind the page, never Anki's default colour (which flashed
    between screens with another theme or your own picture). It is also what shows if a platform
    still bounces at the top or bottom of a page (lumen.css turns overscroll off), so it is always
    the same colour as the page's own background (canvas_color), never black."""
    if web is None:
        return
    if not conf().get("restyle_ui", True) and web in (getattr(mw, "web", None), getattr(getattr(mw, "toolbar", None), "web", None),
                                                      getattr(mw, "bottomWeb", None)):
        return   # (Anki's own look: the main window's views are Anki's; Lumen's own windows keep its theme in every look)
    try:
        from aqt.qt import QColor

        if web.property("lumenClear"):   # (a clear page on glass: the Explain bubble's header)
            return
        web.page().setBackgroundColor(QColor(window_canvas() if _is_window(web) else canvas_color()))
    except Exception:  # noqa: BLE001  (a window Qt already closed)
        pass


def paint_window(color: str | None = None) -> None:
    """The main window's own background, under its three views. Anki's default colour (a light grey in light mode)
    showed through for a frame as a band across the window whenever the views changed height (the bottom bar going
    from a deck's page to its cards, the top bar settling at startup): now it's the theme's background, and with a
    picture the picture's own colours from top to bottom, so a view that hasn't drawn yet doesn't show."""
    try:
        from aqt.qt import QBrush, QColor, QGradient, QLinearGradient, QPalette

        from . import background

        cw = mw.centralWidget()
        if cw is None:
            return
        if not conf().get("restyle_ui", True):
            cw.setAutoFillBackground(False)   # (Anki's own look: its window shows through again)
            return
        bg = background.active() if color is None else None
        if bg:
            top, bottom = background.edge_colours(bg)
            g = QLinearGradient(0, 0, 0, 1)
            g.setCoordinateMode(QGradient.CoordinateMode.ObjectMode)
            g.setColorAt(0, QColor(top))
            g.setColorAt(1, QColor(bottom))
            brush = QBrush(g)
        else:
            brush = QBrush(QColor(color or canvas_color()))
        pal = cw.palette()
        pal.setBrush(QPalette.ColorRole.Window, brush)
        cw.setPalette(pal)
        cw.setAutoFillBackground(True)
    except Exception:  # noqa: BLE001  (early in startup, or Qt has already closed the window)
        pass


def paint_canvas() -> None:
    """The main window's three web views (top bar, page, bottom bar), and the window behind them."""
    from . import intro

    if intro.covering():   # the startup curtain keeps its own colour until the intro hands over
        return
    if intro.upcoming():   # (before the curtain is up, Anki's first pages: already its colour, never the picture's)
        try:
            from aqt.qt import QColor

            for web in (getattr(mw, "web", None), getattr(getattr(mw, "toolbar", None), "web", None), getattr(mw, "bottomWeb", None)):
                if web is not None:
                    web.page().setBackgroundColor(QColor(intro.CURTAIN))
        except Exception:  # noqa: BLE001
            pass
        paint_window(intro.CURTAIN)
        return
    for web in (getattr(mw, "web", None), getattr(getattr(mw, "toolbar", None), "web", None), getattr(mw, "bottomWeb", None)):
        paint_view(web)
    paint_window()


def mascot(kind: str, line: str | None = None, talk: bool | None = None) -> None:
    """Your assistant reacts on the main window. talk: whether it says something (None: its own habit)."""
    if not conf().get("mascot_enabled", True):
        return
    opts = {} if talk is None else {"talk": bool(talk)}
    mw.web.eval(f"window.lumenMascot && lumenMascot.react({json.dumps(kind)}, {json.dumps(line)}, {json.dumps(opts)});")


def on_state_change(new_state: str, _old: str) -> None:
    """The toolbar is tinted only above pages that are (deck list, overview);
    above a card it stays plain so it matches the card page."""
    if not conf().get("restyle_ui", True):
        return
    on = "true" if new_state in TINTED_STATES else "false"
    study = "true" if new_state in STUDY_STATES else "false"
    out = "true" if (_old in STUDY_STATES and new_state not in STUDY_STATES and frost_out_now()) else "false"
    # (the top bar isn't rebuilt: it frosts in and out in place, and lets go of the frost-out class once it has)
    mw.toolbar.web.eval(f"(function(r){{r.classList.toggle('lumen-tinted', {on});r.classList.toggle('lumen-study', {study});"
                        f"if({out}){{r.classList.add('lumen-frost-out');"
                        "setTimeout(function(){r.classList.remove('lumen-frost-out')},1200);}})(document.documentElement);")
    if new_state in TINTED_STATES:
        mw.web.eval(f"document.documentElement.style.setProperty('--l-top','{main_view_offset()}px');")


def _on_app_state(state) -> None:
    """Anki went to the background (or came back): animated study assistants drop
    to a gentle ~15 fps while nobody's looking, so Lumen costs next to nothing."""
    from aqt.qt import Qt

    from . import pipwin, profile

    slow = "false" if state == Qt.ApplicationState.ApplicationActive else "true"
    views = all_webviews()
    for owner in (getattr(pipwin, "_win", None), getattr(profile, "_dlg", None)):
        web = getattr(owner, "web", None)
        if web is not None:
            views.append(web)
    for web in views:
        try:
            web.eval(f"window.LumenAvatars && LumenAvatars.slow({slow});")
        except Exception:
            pass


def setup() -> None:
    from aqt.qt import QApplication

    gui_hooks.webview_will_set_content.append(on_will_set_content)
    gui_hooks.main_window_did_init.append(_watch_config_editor)   # (after util's and focus's own, so it chains them)
    if hasattr(gui_hooks, "webview_did_inject_style_into_page"):   # (Anki's finished-deck page: tools_into_page)
        gui_hooks.webview_did_inject_style_into_page.append(tools_into_page)
    gui_hooks.state_will_change.append(on_state_will_change)
    gui_hooks.state_did_change.append(on_state_change)
    gui_hooks.main_window_did_init.append(paint_canvas)

    def anki_theme_changed() -> None:   # Anki repaints its views in its own colour: put Lumen's back after it
        from aqt.qt import QTimer

        QTimer.singleShot(0, paint_canvas)

        def side() -> None:   # (Explain's bay and glass, the sites' dark mode, your assistant's buttons in Anki's own
            # windows: Anki's own light or dark, where they follow it)
            from . import pipwin, sidebar
            from .util import window_theme

            if window_theme() == "system":
                sidebar.on_theme_changed()
                pipwin.refresh_buttons()

        QTimer.singleShot(0, side)

    gui_hooks.theme_did_change.append(anki_theme_changed)
    QApplication.instance().applicationStateChanged.connect(_on_app_state)
