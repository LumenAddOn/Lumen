"""Profile: a few facts about you that Lumen uses as presets, plus the
switches for the home screen and the study timer.

Stored in the add-on config under "profile". Used by:
  • Explain card (ai.py): preferred resources, explanation style
  • Home screen: greeting (and which cards it shows)
  • Tags pane: your resources pinned at the top of the AnKing tree
  • Study sidebar: which site opens first
  • Daily goal ring
"""

from __future__ import annotations

import json

from aqt import mw
from aqt.qt import QApplication, QDialog, QPoint, Qt, QVBoxLayout
from aqt.webview import AnkiWebView

from .theme import assistant_info as theme_assistant, head_snippet
from .util import WEB, conf, set_conf

# What you study from, in Profile and the welcome tour: your assistant looks in these first. "School or my own decks"
# comes first, for people whose cards are mostly their own rather than AnKing's.
SCHOOL = "School or my own decks"
RESOURCES = [
    SCHOOL, "Boards & Beyond", "First Aid", "Pathoma", "Sketchy", "Bootcamp", "AMBOSS",
    "UWorld", "Physeo", "Pixorize", "OnlineMedEd",
]
# How each resource appears in AnKing tags (second level under #AK_Step…).
RESOURCE_TAGS = {
    "Boards & Beyond": ["#B&B"], "First Aid": ["#FirstAid"], "Pathoma": ["#Pathoma"],
    "Sketchy": ["#Sketchy", "#SketchyPath", "#SketchyMicro", "#SketchyPharm"], "Bootcamp": ["#Bootcamp"],
    "AMBOSS": ["#AMBOSS"], "UWorld": ["#UWorld"], "Physeo": ["#Physeo"], "Pixorize": ["#Pixorize"],
    "OnlineMedEd": ["#OME", "#OME_banner", "#OnlineMedEd"],
}
# The Explain-card depth slider: what each stop asks for.
DEPTHS = {
    "simple": ("Big picture", "Give me a broad, simple understanding: the core idea in plain language, why the answer is right, "
                              "and one memory hook. Keep it short."),
    "framework": ("Framework", "Give me a framework: where this fits in the bigger topic (how it's classified, related conditions "
                               "or drugs, how to tell look-alikes apart), why the answer is right, and a memory hook."),
    "mechanistic": ("Mechanistic", "Go deep on the mechanism: step by step from cause to effect (pathophysiology / pharmacology / "
                                   "physiology), why each step leads to the answer, the clinical correlation, and common exam traps."),
}
_LEGACY_DEPTH = {"concise": "simple", "balanced": "framework", "indepth": "mechanistic"}
DEFAULT_ABOUT = "I'm a medical student."

DEFAULT = {
    "name": "",
    "about": DEFAULT_ABOUT,
    "resources": [],
    "depth": "framework",
    "ai_site": "claude",
}


def _remote_view():
    """Customize > Remote: how the phone and the physical remote are doing (remote_chooser.state). Their settings
    live in their own windows (Phone remote, Physical remote), so there is one copy of each."""
    try:
        from . import remote_chooser

        return remote_chooser.state()
    except Exception as e:  # noqa: BLE001
        print(f"Lumen: Remote settings: {e!r}"[:300])
        return None


def get() -> dict:
    p = dict(DEFAULT)
    p.update(conf().get("profile") or {})
    if "depth" not in (conf().get("profile") or {}) and p.get("style") in _LEGACY_DEPTH:
        p["depth"] = _LEGACY_DEPTH[p["style"]]  # carry over the old Concise / Balanced / In-depth choice
    if p.get("depth") not in DEPTHS:
        p["depth"] = "framework"
    return p


def picture(p: dict | None = None) -> str:
    """Your profile picture: the emoji you chose, else the first letter of your name ("" with neither)."""
    p = p or get()
    emoji = str(p.get("emoji") or "").strip()
    if emoji:
        return emoji[:8]
    name = str(p.get("name") or "").strip()
    return name[0].upper() if name else ""


def outside_resources(p: dict | None = None) -> list[str]:
    """The study resources that are outside Anki (for Explain's "where is this covered"): not your own decks."""
    return [r for r in (p or get()).get("resources", []) if r != SCHOOL]


def depth_text(p: dict | None = None) -> str:
    return DEPTHS[(p or get())["depth"]][1]


_dlg: "ProfileWindow | None" = None


def refresh_insights() -> None:
    """Fresh numbers in an open Insights tab (cram.py, after a cram starts, changes or ends)."""
    try:
        ins = getattr(_dlg, "insights", None) if _dlg is not None else None
        if ins is not None:
            ins.push()
    except RuntimeError:   # (the window just closed)
        pass
# what the AI list in the page may ask for (lumen:profile:<verb>:…)
_BRAIN_CMDS = {"key", "choose", "check", "get", "signin", "reconsent", "new-account", "signin-cancel", "signout",
               "copylink", "open-again", "usage", "local", "copy"}


_RECT = "lumenProfileRect"   # where you left the window (its size and place only: never maximised or full screen)
TABS = ("profile", "customize", "insights")
TITLES = {"profile": "Profile", "customize": "Customize", "insights": "Insights"}   # the window's title follows its tab


class ProfileWindow(QDialog):
    """Three tabs: Profile (you, your assistant, its AI, Explain), Customize (the look, home, studying,
    the timer) and Insights (full stats). Profile and Customize are one page with two views."""

    def __init__(self) -> None:
        from aqt.qt import QButtonGroup, QHBoxLayout, QStackedWidget, QToolButton, QWidget

        from .browser_skin import palette
        from .theme import window_canvas

        super().__init__(mw)
        self.setWindowTitle("Profile")
        # a normal window: it never opens in its own full-screen space (macOS does that to windows with the
        # full-screen button while Anki is full screen)
        self.setWindowFlag(Qt.WindowType.WindowFullscreenButtonHint, False)
        self._view = "profile"
        p = palette()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        bar = QWidget()
        bar.setObjectName("lumenProfileBar")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(0, 10, 0, 8)
        seg = QWidget()
        seg.setObjectName("lumenSeg")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(2, 2, 2, 2)
        sl.setSpacing(2)
        self.tabs = QButtonGroup(seg)
        for i, label in enumerate(("Profile", "Customize", "Insights")):
            b = QToolButton()
            b.setText(label)
            b.setCheckable(True)
            b.setObjectName("lumenSegButton")
            b.setMinimumWidth(110)
            self.tabs.addButton(b, i)
            sl.addWidget(b)
        bl.addStretch()
        bl.addWidget(seg)
        bl.addStretch()
        lay.addWidget(bar)
        # The tabs are drawn inside the pages (a glass header that follows the theme, even over a picture); this
        # Qt strip only keeps the state. Shown, it was a band in the wrong colour above dark or picture themes.
        bar.hide()
        # the window's own colour is its page's canvas (paint_view below), so it never shows two shades while it opens.
        # Only this window: a bare QDialog rule reaches every dialog opened over it (the update question, a message
        # box), and their text keeps the colours of Anki's light or dark mode (popups.py).
        self.setStyleSheet(
            f"ProfileWindow, QWidget#lumenProfileBar {{ background: {window_canvas()}; }}"
            f"QWidget#lumenSeg {{ background: {'rgba(255,255,255,0.08)' if p['dark'] else 'rgba(0,0,0,0.06)'}; border-radius: 8px; }}"
            f"QToolButton#lumenSegButton {{ border: 1px solid transparent; border-radius: 6px; padding: 4px 0; color: {p['fg2']}; font-weight: 600; background: transparent; }}"
            f"QToolButton#lumenSegButton:checked {{ background: {p['surf'] if not p['dark'] else 'rgba(255,255,255,0.14)'}; color: {p['fg']}; border: 1px solid {p['border']}; }}"
        )
        self.stack = QStackedWidget()
        lay.addWidget(self.stack)
        self.web = AnkiWebView(parent=self.stack, title="lumen profile")
        from .theme import paint_view

        paint_view(self.web)   # no flash of Anki's default colour while it loads
        self.web.set_bridge_command(self.on_bridge, self)
        from . import brainflow

        brainflow.listen(self._brain_changed)   # sign-ins and checks report back here
        from . import sidebar

        sidebar.listen(self._sites_changed)   # signing in to Claude / ChatGPT in the sidebar
        from . import updater

        updater.on_change(self._updates_changed)   # a check finishing, or an update found
        from . import mcp_server

        mcp_server.listen(self._connect_changed)   # Connect AI apps: started, stopped, last used, new key
        from aqt.qt import QTimer

        self._connect_tick = QTimer(self)   # keeps "Last used by Claude 3 min ago" current while the window is open
        self._connect_tick.setInterval(60_000)
        self._connect_tick.timeout.connect(self._connect_age)
        self._connect_tick.start()
        self.stack.addWidget(self.web)
        self.insights = None
        self.tabs.idClicked.connect(self.show_tab)
        self._place()
        self.load()
        from . import pipwin
        pipwin.add_button(self)  # Pip is reachable from Profile & Insights too

    def _place(self) -> None:
        """The size and place you left it at, kept on screen (Anki's saved geometry could bring back a
        maximised or full-screen window)."""
        r = (mw.pm.profile or {}).get(_RECT)
        try:
            x, y, w, h = (int(v) for v in r)
        except (TypeError, ValueError):
            x = y = None
            w, h = 1080, 820
        scr = (QApplication.screenAt(QPoint(x + w // 2, y + 16)) if x is not None else None) or mw.screen() \
            or QApplication.primaryScreen()
        a = scr.availableGeometry()
        w, h = min(max(w, 640), a.width() - 24), min(max(h, 520), a.height() - 24)
        # ...and no smaller by hand either: narrower, your assistant's button in the corner sat on the switches
        self.setMinimumSize(min(640, a.width() - 24), min(520, a.height() - 24))
        if x is None:   # first time: centred over Anki
            c = mw.frameGeometry().center()
            x, y = c.x() - w // 2, c.y() - h // 2
        x = min(max(x, a.left() + 12), a.right() - w - 12)
        y = min(max(y, a.top() + 12), a.bottom() - h - 12)
        self.setWindowState(Qt.WindowState.WindowNoState)
        self.resize(w, h)
        self.move(x, y)

    def _remember_place(self) -> None:
        try:
            g = self.normalGeometry() if self.windowState() != Qt.WindowState.WindowNoState else self.geometry()
            if g.width() > 0 and mw.pm.profile is not None:
                mw.pm.profile[_RECT] = [g.x(), g.y(), g.width(), g.height()]
        except Exception:  # noqa: BLE001  (closing as Anki quits)
            pass

    def load(self) -> None:
        self._loaded = False
        self.web.stdHtml(
            "",
            css=[f"{WEB}/lumen.css", f"{WEB}/ptabs.css", f"{WEB}/profile.css"],
            js=[f"{WEB}/lumen.js", f"{WEB}/avatars.js", f"{WEB}/brainlist.js", f"{WEB}/ptabs.js", f"{WEB}/profile.js"],
            head=head_snippet("lumen-page lumen-panel lumen-profile"),
            context=self,
        )

    def on_bridge(self, cmd: str):
        if not cmd.startswith("lumen:profile:"):
            return None
        cmd = cmd[len("lumen:profile:"):]
        if cmd == "ready":
            import sys

            from . import ai, background, brainflow, focus, home, mcp_server, moments, pomodoro, presslight, sidebar, topbar, updater
            from .theme import persona as theme_persona
            from .util import look

            c = conf()
            data = {
                "profile": get(),
                "goal": int(c.get("daily_goal", 150)),
                "games": bool(c.get("celebrate_on_finish", True)),
                "progress": bool(c.get("review_progress", False)),
                "yieldBadge": bool(c.get("yield_badge", True)),
                "pressGlow": presslight.enabled(c),   # Show what you pressed (also in the Physical remote window)
                "explain": sidebar.state(),
                "view": self._view,
                "moments": bool(c.get("moments", True)),
                "pip": bool(c.get("mascot_enabled", True)),
                "persona": theme_persona(),
                "talkEvery": moments.talk_every(),
                "keepChat": bool(c.get("pip_keep_chat", False)),
                "focus": focus.on(),   # (the page follows it live: focus.py tells every Lumen page, html.lumen-focus)
                "mac": sys.platform == "darwin",   # shortcuts as your keyboard shows them
                "greet": bool(c.get("greeting_animation", True)),
                "intro": bool(c.get("boot_intro", True)),
                "widgets": home.widgets(),
                "pomo": bool(c.get("pomodoro_enabled", False)),
                "pomoSettings": pomodoro.settings(),
                "resources": RESOURCES,
                "depths": [[k, v[0]] for k, v in DEPTHS.items()],
                "sources": (c.get("source_rules") or "").strip() or ai.DEFAULT_SOURCE_RULES,
                "defaultSources": ai.DEFAULT_SOURCE_RULES,
                "look": look(c),   # Lumen's look, Anki's own look with Lumen's tools, or Anki's own look only (util.LOOKS)
                "theme": c.get("theme", "system"),
                "motion": c.get("motion", "relaxed"),
                "dock": topbar.dock(),
                "assistant": theme_assistant(),
                "brain": brainflow.view(),
                "gphrase": bool(c.get("gemini_phrase", True)),
                "gmode": "search" if c.get("google_mode") == "search" else "ai",   # Explain > Google (ai.google_mode)
                "panel": sidebar.panel_mode(),   # Explain > Explain panel: the floating bubble or the classic panel
                "panelAuto": c.get("side_panel_auto") or "",   # (why Lumen switched to the classic one by itself)
                "bg": background.url(background.info()) if background.info() else None,
                "builtinBgs": {k: background.url({"file": f, "builtin": k}) for k, f in background.BUILTIN.items()},
                "section": getattr(self, "_section", None),
                "row": getattr(self, "_row", None),
                "updates": updater.view(),
                "connect": mcp_server.view(),   # Connect AI apps (never the key)
                "remote": _remote_view(),       # Customize > Remote (remote_chooser.py)
            }
            self._section = self._row = None
            self._loaded = True
            self.web.eval(f"lumenProfile.load({json.dumps(data)});")
            brainflow.warm()   # an AI model on this computer: look for it, so its row is current
        elif cmd == "view:insights":   # the Insights tab, from the page's own tab header
            self.show_tab("insights")
        elif cmd.startswith("view:"):   # the page switched between Profile and Customize
            self._view = "customize" if cmd[5:] == "customize" else "profile"
            self.tabs.button(TABS.index(self._view)).setChecked(True)
            self.setWindowTitle(TITLES[self._view])
        elif cmd in ("focus:0", "focus:1"):   # Your study assistant > Focus, and the "Turn off" under what it quiets
            from . import focus

            focus.set_on(cmd == "focus:1", "profile", toast=False)   # (the switch shows it; every page and the bar follow)
        elif cmd.startswith("explain:"):
            self.explain_cmd(cmd[8:])
        elif cmd.startswith("update:"):   # Profile ▸ Updates: check now, or the update it found (always asks first)
            from . import updater

            what = cmd[7:]
            if what == "check":
                updater.check(manual=True)
            elif what == "open":
                updater.ask()
            elif what in ("auto:0", "auto:1"):
                updater.set_auto(what == "auto:1")
        elif cmd.startswith("connect:"):   # Profile ▸ Connect AI apps (mcp_server.py); the key comes to the page only on Show
            from . import mcp_server

            verb, _, arg = cmd[8:].partition(":")
            res = mcp_server.command(verb, arg, win=self)
            if verb == "reveal" and isinstance(res, dict) and res.get("key"):
                self.web.eval(f"window.lumenProfile && lumenProfile.connectKey && lumenProfile.connectKey({json.dumps(res['key'])});")
            elif verb == "claude":   # Add to Claude: say what happened (opened, or not)
                self.web.eval(f"window.lumenProfile && lumenProfile.connectClaude && lumenProfile.connectClaude({json.dumps(res or {})});")
        elif cmd.partition(":")[0] in _BRAIN_CMDS:
            self.brain_cmd(cmd)
        elif cmd.startswith("theme:") or cmd.startswith("bg:"):
            self.appearance(cmd)
        elif cmd.startswith("save:"):
            upd = json.loads(cmd[5:])
            p = get()
            p.update(upd.get("profile", {}))
            if "emoji" in p:   # one emoji (a few code points at most), or none: your first letter
                p["emoji"] = str(p.get("emoji") or "").strip()[:8]
            changes = {"profile": p}
            if "goal" in upd:
                changes["daily_goal"] = max(1, int(upd["goal"]))
            if "games" in upd:
                changes["celebrate_on_finish"] = bool(upd["games"])
            if "pip" in upd:
                changes["mascot_enabled"] = bool(upd["pip"])
            if upd.get("persona") in ("lively", "balanced", "quiet"):
                changes["buddy_personality"] = upd["persona"]
                changes["mascot_reacts_to_answers"] = True   # (an older hidden switch gives way to the personality)
            if "talk_every" in upd:
                try:
                    changes["buddy_talk_every"] = max(0, min(500, int(upd["talk_every"])))
                except (TypeError, ValueError):
                    pass
            if "keepchat" in upd:
                changes["pip_keep_chat"] = bool(upd["keepchat"])
            if upd.get("motion") in ("relaxed", "standard", "snappy"):
                changes["motion"] = upd["motion"]
            if "intro" in upd:
                changes["boot_intro"] = bool(upd["intro"])
            if "moments" in upd:
                changes["moments"] = bool(upd["moments"])
            if "greet" in upd:
                changes["greeting_animation"] = bool(upd["greet"])
            if isinstance(upd.get("assistant"), dict):
                from .theme import AVATARS
                a = upd["assistant"]
                kind = a.get("avatar") if a.get("avatar") in AVATARS else "pip"
                changes["assistant"] = {"avatar": kind, "name": str(a.get("name") or "").strip()[:24] or AVATARS[kind]}
            if isinstance(upd.get("source_rules"), str):
                from .ai import DEFAULT_SOURCE_RULES
                txt = upd["source_rules"].strip()[:3000]
                changes["source_rules"] = "" if txt == DEFAULT_SOURCE_RULES else txt  # empty = the built-in default
            if "gphrase" in upd:
                changes["gemini_phrase"] = bool(upd["gphrase"])
            if upd.get("gmode") in ("ai", "search"):
                changes["google_mode"] = upd["gmode"]
            if upd.get("panel") in ("bubble", "classic"):
                from . import sidebar

                sidebar.set_panel_mode(upd["panel"])   # (saves it, and switches an open panel at once)
            from . import brain

            # (keys never come through here: they go to brainflow.paste_key and the private store)
            bm = upd.get("brain_model")
            if isinstance(bm, dict) and bm.get("p") in brain.CHOICES and bm.get("choice") in dict(brain.CHOICES[bm["p"]]):
                if bm["p"] == "gemini":
                    changes["gemini_model"] = {"auto": "auto", "flash": "gemini-flash-latest", "lite": "gemini-flash-lite-latest"}[bm["choice"]]
                else:
                    pm = dict(conf().get("pip_models") or {})
                    pm[bm["p"]] = bm["choice"]
                    changes["pip_models"] = pm
            if "widgets" in upd:
                from . import home

                w = home.widgets()
                w.update({k: bool(v) for k, v in upd["widgets"].items() if k in home.DEFAULT_WIDGETS})
                changes["home_widgets"] = w
            set_conf(**changes)
            if {"name", "emoji"} & set(upd.get("profile", {})):
                from . import refresh_tray_avatar

                refresh_tray_avatar()   # your picture in the top bar (after it's saved), in place
            if "progress" in upd:
                from . import progress

                progress.set_enabled(bool(upd["progress"]))
            if "yield" in upd:
                from . import yields

                set_conf(yield_badge=bool(upd["yield"]))
                yields.push()   # the card on screen, if you're reviewing
            if isinstance(upd.get("dock"), dict):   # the top bar's dock: saved, and the bar moves there
                from . import topbar

                topbar.set_dock(compact=upd["dock"].get("compact"), side=upd["dock"].get("side"), source="profile")
            if isinstance(upd.get("brain_fallback"), bool):
                from . import brainflow

                brainflow.set_fallback(upd["brain_fallback"])
            if "motion" in changes:
                from . import home as home_mod

                home_mod.reload_fully()   # pages built later get the new speed in their head
                from .theme import MOTION, all_webviews

                m = MOTION.get(changes["motion"], 1)
                for web in all_webviews():   # pages on screen: everything reads it as it starts moving
                    web.eval(f"document.documentElement.style.setProperty('--l-motion','{m}'); window.LUMEN && (LUMEN.motion={m});")
            if {"mascot_enabled", "buddy_personality", "pip_keep_chat"} & changes.keys():
                from .theme import all_webviews

                for web in all_webviews():   # the assistant on screen changes right away (no reload)
                    if "mascot_enabled" in changes:
                        web.eval(f"window.lumenMascot && lumenMascot.show({json.dumps(changes['mascot_enabled'])});")
                    if "buddy_personality" in changes:
                        web.eval(f"window.lumenMascot && lumenMascot.setPersona && lumenMascot.setPersona({json.dumps(changes['buddy_personality'])});")
                if "pip_keep_chat" in changes:
                    mw.web.eval(f"window.lumenAssist && lumenAssist.setKeep && lumenAssist.setKeep({json.dumps(changes['pip_keep_chat'])});")
            if "assistant" in changes:
                a = changes["assistant"]
                # the assistant on the main window morphs into the new one, no reload
                mw.web.eval(f"window.lumenMascot && lumenMascot.setAvatar && lumenMascot.setAvatar({json.dumps(a['avatar'])}, {json.dumps(a['name'])});")
                from . import pipwin

                pipwin.refresh_buttons()   # (the round button in Profile, Browse, Add and Stats: its look and "Ask <name>")
            if "google_mode" in changes:
                from . import sidebar

                sidebar._web.pop("ai_off", None)   # (you chose again: AI Mode gets another try)
                if sidebar._dock is not None:
                    sidebar._dock.push_state()   # (the Google card button's tip says which)
            from . import pomodoro

            if "pomoSettings" in upd:
                pomodoro.pomo.apply_settings(upd["pomoSettings"])
            if "pomo" in upd:
                pomodoro.set_enabled(bool(upd["pomo"]))
            if upd.get("look") in ("lumen", "tools", "anki"):   # last: it saves the look and draws every screen again
                from .theme import set_look

                set_look(upd["look"], source="profile")   # (the page has shown it already)
        return None

    def _connect_changed(self) -> None:
        if getattr(self, "_loaded", False):
            from . import mcp_server

            self.web.eval(f"window.lumenProfile && lumenProfile.connect && lumenProfile.connect({json.dumps(mcp_server.view())});")

    def _connect_age(self) -> None:
        from . import mcp_server

        if self.isVisible() and mcp_server.running() and mcp_server.view().get("last"):
            self._connect_changed()

    def _updates_changed(self, v: dict) -> None:
        if getattr(self, "_loaded", False):
            self.web.eval(f"window.lumenProfile && lumenProfile.updates && lumenProfile.updates({json.dumps(v)});")

    # ------------------------------------------------------------------ Explain: your sites
    def explain_cmd(self, cmd: str) -> None:
        from . import sidebar

        verb, _, arg = cmd.partition(":")
        if verb == "sites":   # sites:{"sites": [...], "primary": "claude"}
            try:
                v = json.loads(arg)
                sidebar.set_sites([str(x) for x in v.get("sites") or []], str(v.get("primary") or ""))
            except (ValueError, AttributeError, TypeError):
                return
        elif verb == "signin" and sidebar.can_sign_in(arg):
            sidebar.sign_in(arg)

    def _sites_changed(self) -> None:
        if getattr(self, "_loaded", False):
            from . import sidebar

            self.web.eval(f"window.lumenProfile && lumenProfile.explain && lumenProfile.explain({json.dumps(sidebar.state())});")

    # ------------------------------------------------------------------ your assistant's AI
    def brain_cmd(self, cmd: str) -> None:
        from aqt.utils import openLink

        from . import brain, brainflow, siwc

        verb, _, arg = cmd.partition(":")
        if verb == "key":   # key:<service>:<the key as a JSON string>
            p, _, raw = arg.partition(":")
            try:
                value = json.loads(raw)
            except ValueError:
                return
            if p in brain.PROVIDERS and isinstance(value, str) and (brain.PROVIDERS[p]["how"] == "key" or p == "openrouter"):
                brainflow.paste_key(p, value)
        elif verb == "choose" and arg in brain.PROVIDERS:
            brainflow.choose(arg)
        elif verb == "check" and arg in brain.PROVIDERS:
            brainflow.check(arg)
        elif verb == "get":
            url = brainflow.OLLAMA_GET if arg == "local" else brain.PROVIDERS.get(arg, {}).get("get")
            if url:
                openLink(url)
        elif verb == "signin" and arg in ("chatgpt_plan", "openrouter"):
            brainflow.sign_in(arg, win=self)
        elif verb == "reconsent":
            brainflow.sign_in("chatgpt_plan", reconsent=True, win=self)
        elif verb == "new-account":
            brainflow.sign_in("chatgpt_plan", new_account=True, win=self)
        elif verb == "signin-cancel":
            brainflow.cancel()
        elif verb == "signout" and arg in brain.PROVIDERS:
            brainflow.remove(arg)
        elif verb == "copylink":
            brainflow.copy_link()
        elif verb == "open-again":
            brainflow.open_again()
        elif verb == "usage":
            openLink(siwc.USAGE_URL)
        elif verb == "local":
            brainflow.detect_local()
        elif verb == "copy" and arg == "ollama":
            brainflow.copy_text(brainflow.OLLAMA_PULL)

    def _brain_changed(self) -> None:
        if getattr(self, "_loaded", False):
            from . import brainflow

            self.web.eval(f"window.lumenProfile && lumenProfile.brain && lumenProfile.brain({json.dumps(brainflow.view())});")

    def appearance(self, cmd: str) -> None:
        from . import background, dashboard

        from .util import PICTURE_THEMES

        was_custom = conf().get("theme") in PICTURE_THEMES
        if cmd == "bg:choose":
            if background.choose(self):
                self.rebuild()
        elif cmd == "bg:remove":
            background.remove()
            self.rebuild()
        elif cmd.startswith("theme:"):
            t = cmd[6:]
            if t in background.BUILTIN:
                set_conf(theme=t)
                background.reload_all()
                self.rebuild()
            elif t == "custom":
                if background.info():
                    set_conf(theme="custom")
                    background.reload_all()
                    self.rebuild()
                elif background.choose(self):
                    self.rebuild()
            elif was_custom:
                set_conf(theme=t)
                background.reload_all()
                self.rebuild()
            else:
                dashboard.set_theme(t, source=self.web)

    def rebuild(self) -> None:
        """Re-open the pages so the new look applies everywhere in this window."""
        self.load()
        if self.insights is not None:
            self.insights.web.stdHtml("", css=[], js=[])  # dropped; rebuilt on next visit
            self.stack.removeWidget(self.insights)
            self.insights.deleteLater()
            self.insights = None
            from . import dashboard

            dashboard._view = None
        self.show_tab(self._view)

    def show_tab(self, i) -> None:
        if isinstance(i, int):
            i = TABS[i] if 0 <= i < len(TABS) else "profile"
        if i == "insights":
            if self.insights is None:
                from .dashboard import InsightsView

                self.insights = InsightsView(self.stack)
                self.stack.addWidget(self.insights)
            else:
                self.insights.push()  # fresh numbers
            self.stack.setCurrentWidget(self.insights)
            self.tabs.button(2).setChecked(True)
            self.setWindowTitle(TITLES["insights"])
        else:
            self._view = "customize" if i == "customize" else "profile"
            self.stack.setCurrentWidget(self.web)
            self.tabs.button(TABS.index(self._view)).setChecked(True)
            self.setWindowTitle(TITLES[self._view])
            if getattr(self, "_loaded", False):
                self.web.eval(f"window.lumenProfile && lumenProfile.view({json.dumps(self._view)});")

    def reject(self) -> None:
        global _dlg
        from . import dashboard

        from . import brainflow

        from . import sidebar

        dashboard._view = None
        brainflow.unlisten(self._brain_changed)
        sidebar.unlisten(self._sites_changed)
        from . import updater

        updater.off_change(self._updates_changed)
        from . import mcp_server

        mcp_server.unlisten(self._connect_changed)
        self._connect_tick.stop()
        self._remember_place()
        _dlg = None
        super().reject()
        if mw.state == "deckBrowser":
            mw.deckBrowser.refresh()  # greeting / countdown / goal


def show(tab: str = "profile", section: str | None = None, row: str | None = None) -> None:
    """Open Profile (or Customize, or Insights); `section` scrolls to a part of Profile, e.g. "explain"; `row` opens one
    service in your assistant's AI list (e.g. "groq", with its key field ready to paste into)."""
    global _dlg
    if _dlg is None:
        _dlg = ProfileWindow()
    _dlg.show_tab(tab)
    if section or row:
        if getattr(_dlg, "_loaded", False):
            if section:
                _dlg.web.eval(f"window.lumenProfile && lumenProfile.scrollTo({json.dumps(section)});")
            if row:
                _dlg.web.eval(f"window.lumenProfile && lumenProfile.openRow && lumenProfile.openRow({json.dumps(row)});")
        else:
            _dlg._section, _dlg._row = section, row   # picked up when the page says it's ready
    _dlg.show()
    _dlg.raise_()
    _dlg.activateWindow()
