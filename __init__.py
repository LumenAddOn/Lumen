"""Lumen: Anki, with AI built in. One add-on that does it all.

* AI built into Anki: ask in plain English to find and open any card, deck or
  tag, get around Anki and get things done (build decks, move, tag, suspend,
  filtered decks, stats), always undoable. Your study assistant lives on your
  screens and chats with you.
* The Explain sidebar: search up answers right inside Anki, with ChatGPT,
  Claude, Google or OpenEvidence beside your cards (the real websites, your own
  login, no key).
* A clean, refreshing interface: every screen redesigned (themes or your own
  photo), a home screen with your goal, streak, retention and forecast, and
  Insights (full stats).
* Study games (Clozle, Glide, Match, Snake, Breakout), Schedule (Postpone,
  Catch up, Cram: push reviews back, catch up on a backlog, or practise before
  an exam without touching your schedule), a study timer, study moments, and
  syncing/loading that never block the screen.
"""

from __future__ import annotations

from aqt import gui_hooks, mw
from aqt.qt import QAction, QActionGroup, QMenu


def _needs_qt6() -> None:
    from aqt.utils import showWarning

    showWarning("Lumen needs Anki's standard download (Qt6). Download Anki from apps.ankiweb.net and Lumen will start.",
                title="Lumen")


try:
    from aqt.qt import qtmajor
except ImportError:  # (every Anki Lumen supports has it: take it as the standard build)
    qtmajor = 6
if qtmajor < 6:   # Lumen is built for Anki's standard download (Qt6). On a Qt5 build only the note above loads.
    from aqt.addons import AbortAddonImport

    gui_hooks.main_window_did_init.append(_needs_qt6)
    raise AbortAddonImport()   # (Anki's own way to stop loading an add-on quietly, with no error box)

from . import util as _util

_util.setup_settings()   # first, so everything below reads your settings (put back after a reinstall)

from . import (assistant, background, browser_skin, browser_speed, celebrate, cram, dashboard, home, intro, loader, moments, onboard,
               pages, pipwin, pomodoro, popups, profile, progress, sidebar, study_page, syncpill, tag_pane, takebreak, theme, updater,
               yields)
from . import coach, focus, mcp_server, topbar
from .util import LOOK_LABELS, LOOKS, THEME_LABELS, THEMES, TOURS_NEED_LUMEN, conf, key_label, look, set_conf

try:   # your picture from an early 1.0.0 gets its light copy now, before Anki draws the first page (background.lighten_old)
    background.lighten_old()
except Exception:  # noqa: BLE001  (one feature failing never stops Lumen)
    pass
mw.addonManager.setWebExports(__name__, r"(web/.*\.(css|js|svg|png|jpg)|web/data/.*\.txt|user_files/bg/.*\.(png|jpe?g|webp|gif|bmp))")


# ---------------------------------------------------------------- toolbar
def on_right_tray(content: list[str], toolbar) -> None:
    """Right side of the top bar: Timer chip (hidden while the timer is off), Explain, your avatar."""
    if not conf().get("restyle_ui", True):
        return
    # always there, so turning the timer on or off doesn't reload the top bar
    hide = "" if pomodoro.enabled() else ' style="display:none"'
    content.append(f'<a id="lumen_pomo" class="lumen-tray-btn" href="#"{hide} aria-label="Study timer" onclick="return lumenPomoMenu(this)"></a>')
    content.append(
        '<a class="lumen-tray-btn chat" href="#" aria-label="Explain" title="Explain: Google, ChatGPT, Claude or OpenEvidence beside your cards,'
        f' with your own account (no API key) · {key_label("Ctrl+Shift+L")}" onclick="return lumenCmd(\'lumen:chat:toggle\'), false">'
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6"/><path d="M10 21h4"/><path d="M12 3a6 6 0 0 0-3.6 10.8c.6.5 1 1.2 1.1 2V16h5v-.2c.1-.8.5-1.5 1.1-2A6 6 0 0 0 12 3z"/></svg><span>Explain</span></a>'
    )
    content.append(avatar_html())


def avatar_html() -> str:
    """Your picture in the top bar: your emoji, or your name's first letter, as in Profile."""
    import html

    pic = profile.picture()
    emoji = bool(str(profile.get().get("emoji") or "").strip())
    face = html.escape(pic) if pic else (
        '<svg viewBox="0 0 24 24" width="15" height="15" fill="currentColor" aria-hidden="true"><circle cx="12" cy="8" r="4.2"/>'
        '<path d="M3.5 21c.9-4.4 4.3-7 8.5-7s7.6 2.6 8.5 7z"/></svg>')
    return (
        f'<a class="lumen-tray-avatar{" emoji" if emoji else ""}" href="#" title="Profile & Insights" aria-label="Profile and Insights"'
        f' onclick="return lumenCmd(\'lumen:profile\'), false">{face}</a>'
    )


def refresh_tray_avatar() -> None:
    """Your name or emoji changed: swap the picture in the top bar, without reloading it."""
    if not conf().get("restyle_ui", True):
        return
    import json

    try:
        mw.toolbar.web.eval(
            "(function(h){var a=document.querySelector('.lumen-tray-avatar'); if(a) a.outerHTML=h;})(%s);" % json.dumps(avatar_html()))
    except Exception:  # noqa: BLE001
        pass


def on_top_js(handled, message: str, context):
    if message == "lumen:chat:toggle":
        sidebar.toggle()
        return (True, None)
    return handled


# ---------------------------------------------------------------- Pip reacts
# ---------------------------------------------------------------- menu
def _open_phone_remote() -> None:
    from . import phone_dialog

    phone_dialog.open_window()


def _open_physical_remote() -> None:
    from . import remote_window

    remote_window.open_window()


def _open_party() -> None:
    from . import party_host

    party_host.open_window()


def _theme_label(key: str) -> str:
    """A theme's name in Tools > Lumen > Theme: Follow Anki says it follows light and dark mode, and Your picture
    ends in "…" while choosing it still opens a file chooser."""
    if key == "system":
        return THEME_LABELS[key] + " (light/dark)"
    if key == "custom" and not background.info():
        return THEME_LABELS[key] + "…"
    return THEME_LABELS[key]


def build_menu() -> None:
    """Tools > Lumen, in groups: Profile; what you do (Explain, Schedule, games, Party, the remotes); Focus and Theme;
    the two tours; then setup and switches."""
    menu = QMenu("Lumen", mw)
    mw.form.menuTools.addMenu(menu)

    a = QAction("Profile && Insights", mw)
    a.triggered.connect(lambda: profile.show())
    menu.addAction(a)
    menu.addSeparator()

    a = QAction("Explain", mw)
    a.setShortcut("Ctrl+Shift+L")
    a.setShortcutVisibleInContextMenu(True)
    a.triggered.connect(sidebar.shortcut)   # (its key with words selected on the card: explains just those)
    menu.addAction(a)

    a = QAction("Schedule…", mw)   # Postpone, Catch up or Cram (all decks)
    a.triggered.connect(lambda: takebreak.open_auto())
    menu.addAction(a)
    cram_start = QAction("Start cramming", mw)
    cram_start.triggered.connect(lambda: cram.start_session(mw))
    menu.addAction(cram_start)
    cram_end = QAction("End cram", mw)
    cram_end.triggered.connect(lambda: cram.end_cram(mw))
    menu.addAction(cram_end)

    def cram_items() -> None:   # only while a cram is on
        try:
            on = bool(mw.col) and cram.supported(cram.anki_version()) and cram.active(mw.col) is not None
        except Exception:  # noqa: BLE001
            on = False
        cram_start.setVisible(on)
        cram_end.setVisible(on)

    cram_items()
    menu.aboutToShow.connect(cram_items)

    a = QAction("Play a study game", mw)
    a.triggered.connect(lambda: celebrate.play(picker=True))   # every game, no finished deck needed
    menu.addAction(a)

    a = QAction("Party mode…", mw)   # quizzes and races with friends' phones on the same Wi-Fi (party_host)
    a.triggered.connect(_open_party)
    menu.addAction(a)

    a = QAction("Phone remote…", mw)   # control Anki from a phone's browser on the same Wi-Fi (phone_server)
    a.triggered.connect(_open_phone_remote)
    menu.addAction(a)

    a = QAction("Physical remote…", mw)   # a clicker, keyboard, game controller or mouse (remote_window, remote_input)
    a.triggered.connect(_open_physical_remote)
    menu.addAction(a)

    try:   # Pause remotes: checkable, shown only while remote buttons or the wheel are on (remote_input)
        from . import remote_input

        remote_input.add_menu(menu)
    except Exception as e:  # noqa: BLE001
        print(f"Lumen: Pause remotes menu: {e!r}"[:300])
    menu.addSeparator()

    focus.add_menu(menu)   # Focus mode: your assistant stays quiet, no games pop up at the finish (focus.py)

    tm = menu.addMenu("Theme")
    group = QActionGroup(mw)
    theme_acts = {}
    for key in THEMES:
        act = QAction(_theme_label(key), mw, checkable=True)
        act.setChecked(conf().get("theme", "system") == key)
        act.triggered.connect(lambda _=False, k=key: _pick_theme(k))
        group.addAction(act)
        tm.addAction(act)
        theme_acts[key] = act

    # Look: Lumen's look, Anki's own look with Lumen's tools, or Anki's own look only (util.look, theme.set_look)
    lm = menu.addMenu("Look")
    lgroup = QActionGroup(mw)
    look_acts = {}
    for key in LOOKS:
        act = QAction(LOOK_LABELS[key], mw, checkable=True)
        act.setChecked(look() == key)
        act.triggered.connect(lambda _=False, k=key: _pick_look(k))
        lgroup.addAction(act)
        lm.addAction(act)
        look_acts[key] = act
    menu.addSeparator()

    def tour(start) -> None:
        """The tours show you around Lumen's home screen, so they need Lumen's look."""
        if look() != "lumen":
            from aqt.utils import tooltip

            tooltip(TOURS_NEED_LUMEN)
            return
        start()

    a = QAction("Welcome tour", mw)
    a.triggered.connect(lambda: tour(onboard.start))
    menu.addAction(a)

    a = QAction("Show me around", mw)
    a.triggered.connect(lambda: tour(coach.start))
    menu.addAction(a)
    menu.addSeparator()

    a = QAction("Connect AI apps…", mw)   # any AI app on this computer that can run commands or make web requests (mcp_server)
    a.triggered.connect(lambda: profile.show(section="connect"))
    menu.addAction(a)

    cel = QAction("Games after you finish a deck", mw, checkable=True)
    cel.setChecked(conf().get("celebrate_on_finish", True))
    cel.toggled.connect(lambda on: set_conf(celebrate_on_finish=on))
    menu.addAction(cel)

    pip = QAction("Show your assistant on every screen", mw, checkable=True)
    pip.setChecked(conf().get("mascot_enabled", True))

    def toggle_pip(on: bool) -> None:
        set_conf(mascot_enabled=on)
        for web in theme.all_webviews():
            web.eval(f"window.lumenMascot && lumenMascot.show({'true' if on else 'false'});")

    pip.toggled.connect(toggle_pip)
    menu.addAction(pip)

    dnav = QAction("Use Anki's original deck list", mw, checkable=True)
    dnav.setChecked(conf().get("anki_deck_list", False))

    def toggle_dnav(on: bool) -> None:
        set_conf(anki_deck_list=on)
        home.reload_fully()   # a different page, not an update
        if mw.state == "deckBrowser":
            mw.deckBrowser.refresh()

    dnav.toggled.connect(toggle_dnav)
    menu.addAction(dnav)

    bskin = QAction("Restyle the Browse window", mw, checkable=True)
    bskin.setChecked(conf().get("restyle_browser", True))

    def toggle_bskin(on: bool) -> None:
        set_conf(restyle_browser=on)
        from aqt.utils import tooltip

        tooltip("Reopen the Browse window to see the change.")

    bskin.toggled.connect(toggle_bskin)
    menu.addAction(bskin)

    def sync_checks() -> None:
        """Profile, Customize, the Cmd+K bar, a game's "Don't show" or the config editor may have changed these
        since: each check (and Your picture's "…") is read again as the menu, Theme or Look opens. (Setting a check
        here says nothing back: their signals are held, and the themes and looks only act when chosen.) Lumen's own
        deck list and Browse window switches only mean something in Lumen's look, so they're greyed out in the
        others (each keeps its setting for when Lumen's look comes back)."""
        c = conf()
        for act, on in ((cel, c.get("celebrate_on_finish", True)), (pip, c.get("mascot_enabled", True)),
                        (dnav, c.get("anki_deck_list", False)), (bskin, c.get("restyle_browser", True))):
            act.blockSignals(True)
            act.setChecked(bool(on))
            act.blockSignals(False)
        cur = c.get("theme", "system")
        for k, act in theme_acts.items():   # (also puts the check back after Your picture's chooser was cancelled)
            act.setChecked(k == cur)
        theme_acts["custom"].setText(_theme_label("custom"))
        now = look(c)
        for k, act in look_acts.items():
            act.setChecked(k == now)
        for act in (dnav, bskin):
            act.setEnabled(now == "lumen")

    menu.aboutToShow.connect(sync_checks)
    tm.aboutToShow.connect(sync_checks)
    lm.aboutToShow.connect(sync_checks)
    sync_checks()


def _pick_theme(key: str) -> None:
    from .util import PICTURE_THEMES

    was_custom = conf().get("theme") in PICTURE_THEMES
    if key in background.BUILTIN:
        set_conf(theme=key)
        background.reload_all()
    elif key == "custom":
        if background.info():
            set_conf(theme="custom")
            background.reload_all()
        else:
            background.choose()
    elif was_custom:
        set_conf(theme=key)
        background.reload_all()
    else:
        dashboard.set_theme(key)


def _pick_look(key: str) -> None:
    theme.set_look(key, source="menu")


def on_main_window_init() -> None:
    build_menu()
    background.setup()
    sidebar.setup()
    pomodoro.setup()


def _move_keys() -> None:
    """Keys typed into the add-on config (by you, or an older Lumen) move into vault.py's private store."""
    try:
        from . import brain, vault

        vault.migrate(brain.KEY_NAMES)
    except Exception:  # noqa: BLE001  (never stop Lumen from loading over this)
        pass


def _warm_brain() -> None:
    """If your assistant uses an AI model on this computer, look for it now, in the background."""
    try:
        from . import brainflow

        brainflow.warm()
    except Exception:  # noqa: BLE001
        pass


def _signins_off() -> None:
    """Anki is closing this profile: stop any sign-in, and forget this person's chat and per-account
    answers (ChatGPT sign-ins are per profile; the next profile starts fresh)."""
    try:
        from . import assistant, brain, brainflow, siwc

        brainflow.cancel()
        assistant.session.reset()
        assistant.session.target, assistant.session.in_pipwin = None, False
        siwc._models.clear()
        for d in (brain._checked, brain._limit, brain._cool, brainflow._result):
            d.pop("chatgpt_plan", None)
    except Exception:  # noqa: BLE001
        pass


def _on_delete(_dialog, ids) -> None:
    """Removing Lumen: Anki sends the add-on folder to the Trash, so take the secrets out first: end every
    Anki profile's ChatGPT sign-in at OpenAI (best effort, in the background), delete the saved tokens and
    keys and the Explain sidebar's site logins, and blank any key left in the config. Your other settings
    are kept (see util.setup_settings)."""
    me = mw.addonManager.addonFromModule(__name__)
    if me not in (ids or []):
        return
    import glob
    import os
    import shutil
    import threading

    try:   # Connect AI apps: stop listening, remove its key
        from . import mcp_server

        mcp_server.forget()
    except Exception:  # noqa: BLE001
        pass
    try:   # Phone remote: stop listening (remembered phones live in user_files, which goes with Lumen)
        from . import phone_server

        phone_server.stop(quiet=True)
    except Exception:  # noqa: BLE001
        pass
    try:
        from . import brain, siwc, vault

        pairs = []
        for path in glob.glob(os.path.join(vault.secret_dir(), "*", "chatgpt.json")):   # every Anki profile
            try:
                d = vault.read(path)
            except Exception:  # noqa: BLE001
                continue
            if d.get("issuer") and d.get("issuer") != siwc._issuer():
                continue
            if d.get("refresh_token") and d.get("client_id"):
                pairs.append((d["refresh_token"], d["client_id"]))
        if pairs:
            def revoke() -> None:
                try:
                    doc = siwc._discovery()
                    for token, client in pairs:
                        if doc.get("revocation_endpoint"):
                            siwc._http.post(doc["revocation_endpoint"], timeout=(4, 6), allow_redirects=False,
                                            data={"token": token, "token_type_hint": "refresh_token", "client_id": client})
                except Exception:  # noqa: BLE001
                    pass

            threading.Thread(target=revoke, daemon=True).start()
        vault.forget_all()
        set_conf(**{k: "" for k in brain.KEY_NAMES})
        try:   # Cram: the open profile's session deck (its cards go home) and Lumen's plan
            if mw.col is not None:
                cram.end_session(sync=True)
        except Exception:  # noqa: BLE001
            pass
        try:
            if mw.col is not None:
                mw.col.remove_config(cram.CONFIG_KEY)
        except Exception:  # noqa: BLE001
            pass
        # the Explain sidebar's own browser profile (your Claude / ChatGPT / Google logins), where it is
        # now (next to your Anki profiles) and where older versions kept it
        shutil.rmtree(sidebar.profile_dir(), ignore_errors=True)
        shutil.rmtree(os.path.join(os.path.dirname(os.path.abspath(__file__)), "user_files", "webprofile"), ignore_errors=True)
        # Your API-key backup (lumen/keys.json, protected like the store) stays on purpose too, so reinstalling
        # doesn't mean typing them again; the guide (docs/GUIDE.md) says how to erase it.
        # Your settings backup (lumen/settings.json beside the web profile) stays on purpose: it holds no
        # keys or sign-ins, and it brings your settings back if you install Lumen again.
    except Exception:  # noqa: BLE001
        pass


_move_keys()
gui_hooks.profile_will_close.append(_signins_off)
gui_hooks.profile_did_open.append(_warm_brain)
gui_hooks.addons_dialog_will_delete_addons.append(_on_delete)
theme.setup()
celebrate.setup()
browser_skin.setup()
tag_pane.setup()
home.setup()
study_page.setup()
dashboard.setup()
assistant.setup()
intro.setup()
syncpill.setup()
loader.setup()
moments.setup()
pipwin.setup()
browser_speed.setup()
onboard.setup()
popups.setup()
pages.setup()
progress.setup()
yields.setup()
takebreak.setup()
cram.setup()
updater.setup()
coach.setup()
focus.setup()
mcp_server.setup()
try:   # A small bubble pops up from the answer button you press (presslight.py)
    from . import presslight

    presslight.setup()
except Exception as _e:  # noqa: BLE001  (one feature failing never stops Lumen)
    print(f"Lumen: the press bubble didn't set up: {_e!r}"[:300])
try:   # Remote buttons, game controllers, mouse wheel (off until turned on in the Physical remote window)
    from . import remote_input

    remote_input.setup()
except Exception as _e:  # noqa: BLE001  (one feature failing never stops Lumen)
    print(f"Lumen: remotes didn't start: {_e!r}"[:300])
try:   # Phone remote: only hooks here; nothing listens until it's turned on in Tools > Lumen > Phone remote…
    from . import phone_server

    phone_server.setup()
except Exception as _e:  # noqa: BLE001  (one feature failing never stops Lumen)
    print(f"Lumen: the phone remote didn't set up: {_e!r}"[:300])
try:   # Party mode: only hooks here; nothing listens until the Party window opens (Tools > Lumen > Party mode…)
    from . import party_host

    party_host.setup()
except Exception as _e:  # noqa: BLE001  (one feature failing never stops Lumen)
    print(f"Lumen: Party mode didn't set up: {_e!r}"[:300])
topbar.setup()
gui_hooks.top_toolbar_will_set_right_tray_content.append(on_right_tray)
gui_hooks.webview_did_receive_js_message.append(on_top_js)
gui_hooks.main_window_did_init.append(on_main_window_init)
