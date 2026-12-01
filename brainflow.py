"""Connecting AI to your assistant: the steps Profile, the chat and the welcome tour share.

Every setup goes the same way: sign in through the browser, paste a key, or look for a model
on this computer. Then Lumen checks the service with one real request before calling it
done. When the check passes and your assistant has no AI service yet, this one becomes it;
otherwise the current one stays and the screen offers "Use for <assistant>".

There is one browser sign-in at a time, shared by every screen. Screens listen() and
re-draw from view() whenever something changes; that always happens on the main thread.
"""

from __future__ import annotations

import time
from typing import Callable

from . import brain, signin, siwc, vault
from .util import conf, set_conf

# Who takes over when your assistant's AI service is signed out or its key removed: free services
# first, never the ChatGPT plan (that only ever starts with your own sign-in)
ORDER = ("groq", "openrouter", "gemini", "local", "claude", "chatgpt", "grok")
OLLAMA_PULL = "ollama pull qwen3.5:9b"
OLLAMA_GET = "https://ollama.com/download"
_OR_MADE = "openrouter_made_by_lumen"   # the OpenRouter key came from signing in (so it lives in their account)

_busy: dict[str, str] = {}       # service -> "opening" | "waiting" | "checking" | "scanning" | "removing"
_result: dict[str, dict] = {}    # service -> {"ok", "text", "at", ...}: the last thing that happened to it
_link: dict = {"p": "", "url": "", "win": None}   # the browser sign-in in progress
_seq = [0]
_listeners: list[Callable[[], None]] = []


# ------------------------------------------------------------------ listening
def listen(cb: Callable[[], None]) -> None:
    if cb not in _listeners:
        _listeners.append(cb)


def unlisten(cb: Callable[[], None]) -> None:
    if cb in _listeners:
        _listeners.remove(cb)


def _changed() -> None:
    for cb in list(_listeners):
        try:
            cb()
        except RuntimeError:   # its window is gone
            unlisten(cb)


def buddy() -> str:
    from .theme import assistant_info

    return assistant_info()["name"]


def _note(p: str, ok: bool, text: str, **extra) -> None:
    _result[p] = {"ok": ok, "text": text, "at": time.time(), **extra}


def _moved(p: str) -> None:
    """The AI service in use changed: other services' "Ready · … is using …" lines are out of date."""
    for q in [q for q, r in _result.items() if q != p and r.get("ok") and not r.get("info")]:
        _result.pop(q, None)


# ------------------------------------------------------------------ what screens draw
def works(p: str) -> bool:
    """`p` is set up and its last check (if any) passed: what a check mark may claim."""
    return bool(p) and brain.state(p)["state"] in ("ready", "limited")


def busy_any() -> bool:
    return bool(_busy)


def settling() -> bool:
    """A check, sign-out or scan is running (a sign-in only waiting for the browser doesn't count:
    someone may have walked away from it)."""
    return any(s not in ("opening", "waiting") for s in _busy.values())


# which service a pasted key belongs to (longest prefix first); keys with other prefixes go through
KEY_PREFIX = (("sk-or-", "openrouter"), ("sk-ant-", "claude"), ("gsk_", "groq"), ("xai-", "grok"), ("AIza", "gemini"), ("sk-", "chatgpt"))


def key_service(key: str) -> str:
    return next((p for prefix, p in KEY_PREFIX if key.startswith(prefix)), "")


def a_key(p: str) -> str:
    """'a Groq key', 'an OpenRouter key'."""
    name = brain.label(p)
    return ("an " if name[:1].lower() in "aeiou" else "a ") + name + " key"


def next_brain(exclude: str) -> str:
    for p in ORDER:
        if p != exclude and brain.state(p)["state"] in ("ready", "limited"):
            return p
    return ""


def view() -> dict:
    """Everything a screen needs to draw the AI choices. Cheap: no network."""
    chosen = brain.provider()
    rows = {}
    for p, v in brain.PROVIDERS.items():
        rows[p] = {"label": v["label"], "group": v["group"], "how": v["how"], "free": bool(v.get("free")),
                   "state": brain.state(p), "chosen": p == chosen, "choices": brain.CHOICES.get(p, []),
                   "choice": brain.choice(p), "busy": _busy.get(p, ""), "result": _result.get(p),
                   "hasKey": bool(v.get("key")) and bool(brain.key(p))}
    rows["chatgpt_plan"]["names"] = siwc.model_names()
    rows["openrouter"]["made"] = bool(vault.key(_OR_MADE))
    if not rows["openrouter"]["made"] and rows["openrouter"]["state"].get("detail") == "Sign in again":
        rows["openrouter"]["state"] = dict(rows["openrouter"]["state"], detail="Key didn't work")   # your own pasted key
    nxt = next_brain(chosen) if chosen else ""
    return {"chosen": chosen, "chosenLabel": brain.label(chosen) if chosen else "", "providers": rows,
            "next": brain.label(nxt) if nxt else "", "fallback": bool(conf().get("brain_fallback", True)),
            "fallbackNames": brain.fallback_names(chosen) if chosen else [], "linkFor": _link["p"] if _link["url"] else "",
            "buddy": buddy(), "testMode": vault.test_mode(), "ollamaPull": OLLAMA_PULL}


def _ready_text(p: str, model: str) -> str:
    b, chosen, name = buddy(), brain.provider(), brain.label(p)
    if chosen == p:
        return f"Ready · {b} is using {name}" + (f" ({model})" if model else "")
    if chosen in brain.FREE_CLOUD and p in brain.FREE_CLOUD and conf().get("brain_fallback", True):
        return f"Ready. {b} keeps using {brain.label(chosen)}; {name} steps in when it's busy."
    return f"Ready. {b} still uses {brain.label(chosen)}."


def _raise() -> None:
    win = _link.get("win")
    if win is None:
        return
    try:
        if win.isVisible():
            win.raise_()
            win.activateWindow()
    except RuntimeError:
        pass


# ------------------------------------------------------------------ checking and choosing
def check(p: str, then: Callable[[dict], None] | None = None) -> None:
    """One real request to `p` (that service only), off the main thread. A pass makes `p`
    your assistant's AI service when it has none yet."""
    if p not in brain.PROVIDERS:
        return
    _busy[p] = "checking"
    _result.pop(p, None)
    _changed()

    def done(res, err) -> None:
        if _busy.get(p) == "checking":
            _busy.pop(p, None)
        res = res if isinstance(res, dict) else {"ok": False, "msg": err or "That didn't work. Try again.", "kind": "other"}
        if res.get("ok"):
            took = not brain.provider() and brain.choose(p)
            if took:
                _moved(p)
            _note(p, True, _ready_text(p, res.get("model", "")), chosen=bool(took))
        else:
            _note(p, False, res.get("msg") or "That didn't work. Try again.", kind=res.get("kind", ""))
        if then:   # before the screens re-draw, so they see what `then` decided (e.g. choosing this service)
            try:
                then(res)
            except RuntimeError:   # whoever asked has gone (a closed window)
                pass
        _changed()

    brain.run(lambda: brain.check(p), done)


def choose(p: str) -> bool:
    if not brain.choose(p):
        _note(p, False, f"{brain.label(p)} isn't ready yet.")
        _changed()
        return False
    _moved(p)
    _note(p, True, f"{buddy()} now uses {brain.label(p)}.", chosen=True)
    _changed()
    return True


def paste_key(p: str, key: str, then: Callable[[dict], None] | None = None) -> None:
    """A key pasted into Profile, the chat or the tour: save it privately, then check it."""
    name = brain.PROVIDERS.get(p, {}).get("key")
    if not name:
        return
    key = (key or "").strip()
    if not key or len(key) > 400 or any(c.isspace() for c in key):
        _note(p, False, "That doesn't look like a key. Copy it again and paste it here.")
        _changed()
        return
    owner = key_service(key)
    if owner and owner != p:   # never send one company's key to another
        _note(p, False, f"That looks like {a_key(owner)}, not {a_key(p)}. Paste it under {brain.label(owner)}.")
        _changed()
        return
    old, old_made, old_check = brain.key(p), p == "openrouter" and bool(vault.key(_OR_MADE)), brain._checked.get(p)
    vault.set_key(name, key)
    if p == "openrouter":
        vault.set_key(_OR_MADE, "")   # your own key now, not one Lumen made

    def after(res: dict) -> None:
        # a wrong paste never costs you a key that worked: put the old one back (unless it's known to be bad,
        # or a newer paste has replaced this one meanwhile)
        old_bad = bool(old_check) and not old_check.get("ok") and old_check.get("kind") == "auth"
        if not res.get("ok") and res.get("kind") == "auth" and old and old != key and not old_bad and brain.key(p) == key:
            vault.set_key(name, old)
            if old_made:
                vault.set_key(_OR_MADE, "1")
            if old_check:
                brain._checked[p] = old_check
            else:
                brain._checked.pop(p, None)
            _note(p, False, (res.get("msg") or "That key didn't work.") + " Lumen kept your previous key.", kind="auth", kept=True)
        if then:
            then(res)

    check(p, after)


# ------------------------------------------------------------------ signing in through the browser
def sign_in(p: str, reconsent: bool = False, new_account: bool = False, win=None,
            then: Callable[[dict], None] | None = None) -> None:
    """Sign in with ChatGPT or OpenRouter. `win` is raised again when the browser comes back."""
    if p not in ("chatgpt_plan", "openrouter"):
        return
    cancel(quiet=True)
    _seq[0] += 1
    me = _seq[0]
    _busy[p] = "opening"
    _result.pop(p, None)
    _link.update(p=p, url="", win=win)
    _changed()

    def live() -> bool:
        return _seq[0] == me

    def on_url(url: str) -> None:
        if live():
            _link["url"] = url
            _busy[p] = "waiting"
            _changed()

    def stopped(text: str) -> None:
        _busy.pop(p, None)
        if text:
            _note(p, False, text)
        _changed()

    if p == "chatgpt_plan":
        def signed_in(ok: bool, msg: str) -> None:
            if not live():
                return
            _raise()
            _link.update(p="", url="", win=None)
            if not ok:
                return stopped(msg)
            if not siwc.status()["plan"]:   # signed in, but the plan wasn't shared: the row says so and offers "Allow plan use"
                return stopped("")
            check(p, then)

        siwc.sign_in(signed_in, reconsent=reconsent, new_account=new_account, on_url=on_url)
    else:
        def got(key: str | None, err: str | None) -> None:
            if not live():
                return
            _raise()
            _link.update(p="", url="", win=None)
            if not key:
                return stopped(err or "")
            vault.set_key(brain.PROVIDERS[p]["key"], key)
            vault.set_key(_OR_MADE, "1")
            check(p, then)

        signin.openrouter_sign_in(got, on_url=on_url)


def cancel(quiet: bool = False) -> None:
    """Stop waiting for the browser."""
    _seq[0] += 1
    p = _link["p"]
    if p and _busy.get(p) in ("opening", "waiting"):
        _busy.pop(p, None)
    _link.update(p="", url="", win=None)
    siwc.cancel()
    signin.openrouter_cancel()
    if not quiet:
        _changed()


def copy_link() -> bool:
    if not _link["url"]:
        return False
    from aqt.qt import QApplication

    QApplication.clipboard().setText(_link["url"])
    return True


def open_again() -> None:
    if _link["url"]:
        signin.open_browser(_link["url"])


def copy_text(text: str) -> None:
    from aqt.qt import QApplication

    QApplication.clipboard().setText(text)


# ------------------------------------------------------------------ this computer
def warm() -> None:
    """Anki started, or Profile opened: if your assistant's AI runs on this computer, look for it now
    (so the check mark and the first answer don't wait)."""
    if brain.provider() == "local" and not brain.local_state().get("model"):
        detect_local()


def detect_local(then: Callable[[], None] | None = None) -> None:
    if _busy.get("local") == "scanning":
        return
    _busy["local"] = "scanning"
    _changed()

    def done(_st, _err) -> None:
        _busy.pop("local", None)
        if then is not None:
            then()
        _changed()

    brain.run(brain.detect_local, done)


# ------------------------------------------------------------------ signing out, removing keys
def remove(p: str) -> None:
    """Sign out of a service or forget its key. If it was your assistant's AI service, the next one that
    works takes over (or none)."""
    if p not in brain.PROVIDERS or p == "local":
        return
    was = brain.provider() == p

    def after(text: str, **extra) -> None:
        _busy.pop(p, None)
        brain._checked.pop(p, None)
        if was and (conf().get("brain") or "") == p:   # (a key service without its key already reads as "no AI")
            nxt = next_brain(p)
            set_conf(brain=nxt)
            _moved(nxt)
            if nxt:   # its own row says so, not an older "Ready. Pip still uses …"
                _note(nxt, True, f"{buddy()} now uses {brain.label(nxt)}.", chosen=True)
        _note(p, True, text, info=True, **extra)
        _changed()

    if p == "chatgpt_plan":
        _busy[p] = "removing"
        _changed()
        siwc.sign_out(after)
        return
    made = p == "openrouter" and bool(vault.key(_OR_MADE))
    name = brain.PROVIDERS[p]["key"]
    vault.set_key(name, "")
    if p == "openrouter":
        vault.set_key(_OR_MADE, "")
    if str(conf().get(name) or "").strip():   # an old key still in the add-on config
        set_conf(**{name: ""})
    if made:
        after("Signed out. The key Lumen made is still in your OpenRouter account.", link="get")
    else:
        after("Key removed from this computer.")


def set_fallback(on: bool) -> None:
    set_conf(brain_fallback=bool(on))
    _changed()
