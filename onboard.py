"""First-run welcome tour: seven steps that set Lumen up (your assistant's look and name, a theme, your
assistant's AI from every option: free, your ChatGPT plan, on this computer or an API key; the sites Explain
opens, and signing in to them; your name and study resources). The first time, its last step hands over to
your assistant's look around the real screen (coach.py); "Not now" marks that seen. Shown once on the home
screen; start() replays it (Tools → Lumen → Welcome tour, and Welcome tour in the ⌘K bar).

Keys can be pasted right in the tour. The tour lives on the home screen (mw.web), the page that also shows
cards in review. Anki labels a message with the screen it's switching TO, so for a moment a card's script on
the outgoing page can send messages that look like they come from the home screen. So every tour command
(not just keys) must carry this tour's one-time code: a fresh secret minted only when the home page itself is
built with the tour in it (never sent with mw.web.eval, which could land on another page), and cleared as soon
as you leave the home screen or finish the tour. A card's script can't know it. The key never comes back to the
page: only "checking", "works" or "didn't work"."""

from __future__ import annotations

import hmac
import json
import secrets

from aqt import gui_hooks, mw

from .util import script_json, set_conf


_changed: dict = {}
_code = {"v": ""}   # this tour's one-time code (see above); "" = no tour open, no commands taken
_replay = {"on": False, "open": ""}   # Tools → Welcome tour: rebuild the home page with the tour in it
KEY_SERVICES = ("groq", "gemini", "openrouter", "claude", "chatgpt", "grok")   # the ones you paste a key for


def brain_view() -> dict:
    """The tour's AI step: where each service stands. Only states and results, no account names
    (the main window's page can also hold a deck's own scripts)."""
    from . import brain, brainflow

    rows = {}
    for p, r in brainflow.view()["providers"].items():
        st = r.get("state") or {}
        res = r.get("result")
        res = {"ok": res.get("ok"), "text": res.get("text", ""), "kind": res.get("kind", "")} if isinstance(res, dict) else None
        rows[p] = {"busy": r.get("busy"), "result": res, "chosen": r.get("chosen"), "hasKey": bool(r.get("hasKey")),
                   "state": {"state": st.get("state"), "detail": st.get("detail")}}
    ok = brainflow.works(brain.provider())   # a check mark only for a brain that works
    v = {"providers": rows, "chosen": brain.provider(), "ready": ok, "label": brain.label() if ok else "",
         "ollamaPull": brainflow.OLLAMA_PULL}
    if _replay["open"]:   # a key pasted in the wrong box went to its own service: show that row
        v["openRow"], _replay["open"] = _replay["open"], ""
    return v


def sites_view() -> dict:
    """The tour's Explain step: your sites, the main one, and whether you're signed in (yes/no only)."""
    from . import sidebar
    from .util import conf

    v = sidebar.state()
    v["picked"] = isinstance(conf().get("explain_sites"), list)   # (the first time, nothing is picked for you)
    return v


def _eval(js: str) -> None:
    try:
        mw.web.eval(js)
    except Exception:  # noqa: BLE001  (no main window page yet)
        pass


def _push() -> None:
    """A sign-in or key check moved on: the tour's AI step shows it (if the tour is open)."""
    _eval(f"window.lumenOnboardBrain && lumenOnboardBrain({json.dumps(brain_view())});")


def _push_sites() -> None:
    """You signed in to Claude or ChatGPT in the sidebar: the tour's Explain step ticks it."""
    _eval(f"window.lumenOnboardSites && lumenOnboardSites({json.dumps(sites_view())});")


def data() -> dict:
    from . import profile

    p = profile.get()
    return {
        "name": p.get("name", ""),
        "resources": profile.RESOURCES,
        "mine": p.get("resources", []),
        "brain": brain_view(),
        "code": _new_code(),
        "sites": sites_view(),
        "mac": __import__("sys").platform == "darwin",
        "assistant": __import__(__package__ + ".theme", fromlist=["x"]).assistant_info(),
        "looks": looks_view(),
        "dock": _dock(),   # where your picture is in the top bar (the last step says)
        # your assistant shows you around when the tour's last step is done (the first time)
        "coach": None if conf_coached() else __import__(__package__ + ".coach", fromlist=["x"]).data(),
    }


def _dock() -> dict:
    try:
        from . import topbar

        return topbar.dock()
    except Exception:  # noqa: BLE001  (a copy without the top bar's dock)
        return {}


def conf_coached() -> bool:
    from .util import conf

    return bool(conf().get("coached"))


def looks_view() -> dict:
    from . import background
    from .util import conf

    own = background.info()
    try:
        from .util import THEME_LABELS

        labels = dict(THEME_LABELS)   # (each theme by the name Customize and the Theme menu give it)
    except ImportError:
        labels = {}
    return {
        "theme": conf().get("theme", "pines"),
        "builtin": {k: background.url({"file": f, "builtin": k}) for k, f in background.BUILTIN.items()},
        "own": background.url(own) if own else "",
        "labels": labels,
    }


def _new_code() -> str:
    _code["v"] = secrets.token_urlsafe(24)
    return _code["v"]


def _code_ok(given: str) -> bool:
    return bool(_code["v"]) and hmac.compare_digest(given.encode(), _code["v"].encode())


def script() -> str:
    """The <script> that opens the tour (added to the home page while not yet seen): after the page and your
    assistant have settled, and after the boot intro if it's playing. If the intro never says it's done (a busy
    or broken page), the tour opens anyway after 9 s; go() runs once either way."""
    return ("<script>(function(){var ran=0;function go(){if(ran++)return;setTimeout(function(){window.lumenOnboard && lumenOnboard(" + script_json(data()) + ");}, "
            "Math.round(1100 * ((window.LUMEN && window.LUMEN.motion) || 1)));}"
            "if (window.LUMEN_INTRO) {document.addEventListener('lumen-intro-done', go, {once: true});setTimeout(go, 9000);} else go();})();</script>")


def start() -> None:
    """Replay the tour (from the Tools menu): the home page is rebuilt with the tour in it, so its one-time
    code only ever travels inside the home page Anki itself renders."""
    from . import home

    _replay["on"] = True
    home.reload_fully()
    if mw.state != "deckBrowser":
        mw.moveToState("deckBrowser")
    else:
        mw.deckBrowser.refresh()


def wanted() -> bool:
    """Does the home page being built get the tour? (first run, or a replay asked for)"""
    from .util import conf

    if _replay["on"]:
        _replay["on"] = False
        return True
    return not conf().get("onboarded")


def on_js(handled, message: str, context):
    if not message.startswith("lumen:onboard:"):
        return handled
    cmd, _, rest = message[len("lumen:onboard:"):].partition(":")
    code, _, arg = rest.partition(":")   # lumen:onboard:<cmd>:<this tour's code>:<arg>
    from aqt.deckbrowser import DeckBrowser

    from . import brain, brainflow, profile

    if not isinstance(context, DeckBrowser) or not _code_ok(code):
        # the tour lives on the home screen and every command carries its code: card or deck HTML can't drive it
        if cmd == "key" and isinstance(context, DeckBrowser):   # (a tour left from before: say so, don't spin)
            p = arg.partition(":")[0]
            if p in KEY_SERVICES:
                brainflow._note(p, False, "This tour has expired. Close it and open it again from Tools → Lumen → Welcome tour.")
                _push()
        return (True, None)

    if cmd == "save":
        upd = json.loads(arg)
        changes = {}
        if "name" in upd or "resources" in upd:
            p = profile.get()
            if "name" in upd:
                p["name"] = str(upd["name"])[:60]
            if "resources" in upd:
                p["resources"] = [r for r in upd["resources"] if r in profile.RESOURCES]
            changes["profile"] = p
        if isinstance(upd.get("assistant"), dict):
            from .theme import AVATARS
            a = upd["assistant"]
            kind = a.get("avatar") if a.get("avatar") in AVATARS else "pip"
            changes["assistant"] = {"avatar": kind, "name": str(a.get("name") or "").strip()[:24] or AVATARS[kind]}
            _changed["assistant"] = True
        if changes:
            set_conf(**changes)
    elif cmd == "key":   # key:<code>:<service>:<the key as a JSON string>
        p, _, raw = arg.partition(":")
        if p not in KEY_SERVICES:
            return (True, None)
        try:
            value = json.loads(raw)
        except ValueError:
            return (True, None)
        if isinstance(value, str):
            owner = brainflow.key_service(value.strip())
            if owner in KEY_SERVICES and owner != p:   # pasted in the wrong box: it goes to its own service (only)
                p = _replay["open"] = owner

            def took_key(res: dict, p=p) -> None:
                # a paid key you just added is what you want to use; a second free key is a backup
                if res.get("ok") and (p in ("claude", "chatgpt", "grok") or not brainflow.works(brain.provider())):
                    brainflow.choose(p)
            brainflow.paste_key(p, value, then=took_key)
    elif cmd == "brain":   # the AI step's buttons (keys come through "key", above, never here)
        verb, _, rest = arg.partition(":")

        def took(p: str, always: bool = False):
            def then(res: dict) -> None:
                # you chose it here (your ChatGPT plan), or the old AI service doesn't work any more: this one takes over
                if res.get("ok") and (always or not brainflow.works(brain.provider())):
                    brainflow.choose(p)
            return then

        if verb in ("signin", "allow"):
            brainflow.sign_in("chatgpt_plan", reconsent=verb == "allow", win=mw, then=took("chatgpt_plan", always=True))
        elif verb == "groq":
            from aqt.utils import openLink

            openLink(brain.PROVIDERS["groq"]["get"])
        elif verb == "get" and rest in KEY_SERVICES:   # where to make that service's key, in your browser
            from aqt.utils import openLink

            openLink(brain.PROVIDERS[rest]["get"])
        elif verb == "copypull":   # the command that downloads a model into Ollama
            brainflow.copy_text(brainflow.OLLAMA_PULL)
        elif verb == "orsignin":   # OpenRouter: sign in instead of pasting a key
            brainflow.sign_in("openrouter", win=mw, then=took("openrouter"))
        elif verb == "local":   # look for Ollama / LM Studio; one that's found becomes the AI service if there's none
            def found() -> None:
                if brain.state("local").get("state") == "ready" and not brainflow.works(brain.provider()):
                    brainflow.choose("local")

            brainflow.detect_local(then=found)
        elif verb == "getlocal":
            from aqt.utils import openLink

            openLink(brainflow.OLLAMA_GET)
        elif verb == "cancel":
            brainflow.cancel()
        elif verb == "copy":
            brainflow.copy_link()
        elif verb == "again":
            brainflow.open_again()
    elif cmd == "look":   # look:<theme> or look:upload, applied in place, so the tour stays open
        from . import background
        from .util import THEMES

        if arg == "upload":
            def pick() -> None:
                from aqt.qt import QFileDialog

                path, _ = QFileDialog.getOpenFileName(mw, "Choose a background photo", "", "Images (*.png *.jpg *.jpeg *.webp *.gif *.bmp)")
                ok = bool(path) and background.use_image(path, reload=False)
                if ok:
                    background.apply_live()
                own = background.info()
                _eval(f"window.lumenOnboardLook && lumenOnboardLook({json.dumps({'own': background.url(own) if (ok and own) else ''})});")
            mw.progress.single_shot(0, pick, False)   # (after this message returns: the file chooser is modal)
        elif arg in THEMES and arg != "custom" or (arg == "custom" and background.info()):
            set_conf(theme=arg)
            background.apply_live()
    elif cmd == "sites":   # sites:{"sites": [...], "primary": "claude"}
        from . import sidebar

        try:
            v = json.loads(arg)
            sidebar.set_sites([str(x) for x in v.get("sites") or []], str(v.get("primary") or ""))
        except (ValueError, AttributeError, TypeError):
            pass
    elif cmd == "signin":   # Claude or ChatGPT: its sign-in page opens in the sidebar (OpenEvidence: its page)
        from . import sidebar

        if sidebar.can_sign_in(arg):
            sidebar.sign_in(arg)
    elif cmd == "dim":   # the top and bottom bars dim with the tour's scrim ("see": lifted, on the theme step)
        from . import coach

        coach.dim("tour see" if arg == "see" else "tour")
    elif cmd == "done":
        _code["v"] = ""   # the tour is closed: no more keys through the home screen
        from . import coach

        coach.dim("")   # (Show me around dims them again at once, its own way)
        set_conf(onboarded=True)
        from . import refresh_tray_avatar

        refresh_tray_avatar()   # your picture, if the tour set it (no top bar reload)
        _changed.pop("assistant", None)  # already switched live in the page
    elif cmd == "profile":   # "profile", "profile:brain", "profile:brain:groq" (that key field, ready) or "profile:connect"
        part, _, row = arg.partition(":")
        profile.show(section=part if part in ("brain", "connect") else None, row=row if row in brain.PROVIDERS else None)
    return (True, None)


def setup() -> None:
    from . import brainflow

    from . import sidebar

    gui_hooks.webview_did_receive_js_message.append(on_js)
    # the code lives only as long as the home page that holds it
    gui_hooks.state_did_change.append(lambda new, _old: new == "deckBrowser" or _code.update(v=""))
    gui_hooks.profile_will_close.append(lambda: _code.update(v=""))
    brainflow.listen(_push)
    sidebar.listen(_push_sites)
