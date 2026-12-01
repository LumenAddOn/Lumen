"""Your study assistant's AI: one interface over every AI service Pip can use.

Free:  Groq (a free key; the fastest), OpenRouter (sign in; free models), Gemini (a free key).
Your ChatGPT plan: Sign in with ChatGPT (Go, Plus, Pro; Business if the admin allows), in siwc.py.
On this computer: Ollama or LM Studio (private, offline).
Paid keys: Claude, OpenAI API, Grok (billed by those companies, separate from any chat plan).

Pip's conversation is kept in one shape (Gemini's: role user/model, parts of text /
functionCall / functionResponse). Each service gets it translated on the way out and its
reply translated back, so you can switch at any time. A service's own raw reply is kept
alongside (`_raw`) and replayed to that same service unchanged (Claude's thinking blocks,
ChatGPT's encrypted reasoning). Every reply carries `_provider` and `_model`: who answered.

Falling back: when the free service you picked is busy or out of free requests, Pip can try
your other FREE cloud services (the switch in Profile). Never your ChatGPT plan, never from
your own computer to the cloud, never into a paid key, never for one-off or background jobs,
and never to hide a bad key or a refusal.

Plain HTTP via `requests`: Anki's bundled Python can't install the official SDKs.
Keys live in vault.py, never in the add-on config.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any
from urllib.parse import urlsplit

import requests

from . import gemini, vault
from .gemini import GeminiError as BrainError  # one error type for the UI (with .kind)
from .util import conf

PROVIDERS = {
    "groq": {"label": "Groq", "group": "free", "how": "key", "key": "groq_api_key", "free": True,
             "get": "https://console.groq.com/keys"},
    "openrouter": {"label": "OpenRouter", "group": "free", "how": "signin", "key": "openrouter_api_key", "free": True,
                   "get": "https://openrouter.ai/settings/keys"},
    "gemini": {"label": "Gemini", "group": "free", "how": "key", "key": "gemini_key", "free": True,
               "get": "https://aistudio.google.com/apikey"},
    "chatgpt_plan": {"label": "ChatGPT", "group": "plan", "how": "signin", "key": None},
    "local": {"label": "On this computer", "group": "local", "how": "local", "key": None, "free": True},
    "claude": {"label": "Claude (Anthropic)", "group": "paid", "how": "key", "key": "anthropic_api_key",
               "get": "https://platform.claude.com/settings/keys"},
    "chatgpt": {"label": "OpenAI API", "group": "paid", "how": "key", "key": "openai_api_key",
                "get": "https://platform.openai.com/api-keys"},
    "grok": {"label": "Grok (xAI)", "group": "paid", "how": "key", "key": "xai_api_key", "get": "https://console.x.ai"},
}
KEY_NAMES = [v["key"] for v in PROVIDERS.values() if v.get("key")]
FREE_CLOUD = ("groq", "openrouter", "gemini")   # the only services Pip falls back between
QUICK = ("groq", "gemini", "claude", "chatgpt", "grok")   # fast enough to word an Explain question in a second
# Model choices shown in Profile, per service
CHOICES = {
    "groq": [("auto", "Smart"), ("fast", "Fast")],
    "openrouter": [("auto", "Best free")],
    "gemini": [("auto", "Fast"), ("flash", "Smart")],
    "chatgpt_plan": [("auto", "Smart"), ("fast", "Fast")],
    "local": [("auto", "Best installed")],
    "claude": [("opus", "Opus 5.5"), ("sonnet", "Sonnet 5.5"), ("haiku", "Haiku 5.5")],
    "chatgpt": [("auto", "Newest GPT"), ("mini", "GPT mini")],
    "grok": [("auto", "Newest Grok"), ("fast", "Grok fast")],
}
CLAUDE_MODELS = {"opus": "claude-opus-5-5", "sonnet": "claude-sonnet-5-5", "haiku": "claude-haiku-5-5"}
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
OPENAI_BASE = "https://api.openai.com/v1"
XAI_BASE = "https://api.x.ai/v1"
GROQ_BASE = "https://api.groq.com/openai/v1"
OPENROUTER_BASE = "https://openrouter.ai/api/v1"
OLLAMA_BASE = "http://127.0.0.1:11434"
LMSTUDIO_BASE = "http://127.0.0.1:1234/v1"
NAMESPACE = "lumen"
TURN_BUDGET = 90.0   # seconds one Pip turn may spend across its service and any fallbacks

last_model = ""
last_provider = ""
_pick_cache: dict[tuple, str] = {}
_cool: dict[str, float] = {}          # service -> time it may be tried again (after busy / out of free requests)
_model_cool: dict[str, float] = {}    # "service:model" -> time that model may be tried again
_blocked: dict[str, float] = {}       # OpenRouter free models that failed recently -> until when


# ------------------------------------------------------------------ settings
def provider() -> str:
    """The service Pip thinks with, or "" when none is chosen yet (nothing is chosen until it works;
    a saved key service with no key, e.g. from an older Lumen that saved the choice first, counts as
    not chosen, so the first service that works can take over)."""
    p = conf().get("brain") or ""
    if p not in PROVIDERS:
        return ""
    if PROVIDERS[p].get("key") and not available(p):   # (key services only: no recursion into provider())
        return ""
    return p


def label(p: str | None = None) -> str:
    p = p if p is not None else provider()
    return PROVIDERS[p]["label"] if p in PROVIDERS else "an AI service"


def key(p: str | None = None) -> str:
    p = p if p is not None else provider()
    name = PROVIDERS.get(p, {}).get("key")
    if not name:
        return ""
    if name == "gemini_key":
        return gemini.key()
    return vault.key(name) or str(conf().get(name) or "").strip()


def choice(p: str | None = None) -> str:
    p = p if p is not None else provider()
    if p not in CHOICES:
        return "auto"
    if p == "gemini":
        return "flash" if (conf().get("gemini_model") or "auto") == "gemini-flash-latest" else "auto"
    c = (conf().get("pip_models") or {}).get(p)
    valid = [k for k, _ in CHOICES[p]]
    return c if c in valid else valid[0]


def available(p: str | None = None) -> bool:
    p = p if p is not None else provider()
    if p not in PROVIDERS:
        return False
    if p == "gemini":
        return gemini.available()
    if p == "chatgpt_plan":
        from . import siwc

        return siwc.ready()
    if p == "local":
        if local_state().get("model"):
            return True
        # chosen but nothing found (yet): each request looks again, and says what's missing if nothing's there
        return provider() == "local"
    return bool(key(p))


def status(p: str) -> dict:
    """What Profile shows for a service (cheap: a cached read, no network, no locks to wait on)."""
    if p == "chatgpt_plan":
        from . import siwc

        s = siwc.status()
        return {"set": s["signed_in"] and s["plan"], "signed_in": s["signed_in"], "plan": s["plan"],
                "account": s["email"] or s["name"], "reauth": s["reauth"], "known": s["known"]}
    if p == "local":
        st = local_state()
        return {"set": bool(st.get("model")), "found": st.get("kind", ""), "model": st.get("model", ""),
                "models": st.get("tool_models", []), "checked": bool(st.get("at")), "hint": st.get("hint", "")}
    if p == "gemini":
        return {"set": gemini.available()}
    return {"set": bool(key(p))}


def missing(p: str | None = None) -> str:
    p = p if p is not None else provider()
    if p not in PROVIDERS:
        return "Connect me to AI first. Groq is free and takes about a minute, or continue with ChatGPT if you pay for it."
    if p == "chatgpt_plan":
        return "Sign in with ChatGPT first, in Profile under my AI (it works with Go, Plus, Pro and Business plans)."
    if p == "local":
        return "Start Ollama or LM Studio with a model installed, then choose it in Profile, under my AI."
    if p == "openrouter":
        return "Sign in with OpenRouter in Profile, under my AI. It's free."
    free = " (free)" if PROVIDERS[p].get("free") else ""
    return f"Add a {label(p)} key{free} in Profile, under my AI. It's what lets me work in Anki for you."


def _fallbacks(primary: str, switch: bool = True) -> list[str]:
    """The free services that may answer when `primary` is busy (switch=False: whether or not
    "Keep going when … is busy" is on, for naming them under that switch)."""
    if primary not in FREE_CLOUD or (switch and not conf().get("brain_fallback", True)):
        return []
    out = []
    for p in FREE_CLOUD:
        if p == primary or not available(p) or state(p)["state"] == "needs_attention":
            continue
        if p == "gemini" and conf().get("gemini_base") and not gemini.key():
            continue   # a relay someone else runs is never a silent backup
        out.append(p)
    return out


def fallback_names(primary: str | None = None) -> list[str]:
    """The backups Profile names under the switch."""
    return [label(p) for p in _fallbacks(primary or provider(), switch=False)]


# ------------------------------------------------------------------ public API
def generate(contents: list[dict], system: str | None = None, tools: list[dict] | None = None,
             temperature: float = 0.4, max_tokens: int = 1200, purpose: str = "chat",
             allow_fallback: bool = True, prefer: str | None = None, on_wait=None, only: str | None = None) -> dict:
    """One model turn: Gemini-shaped content in and out (see module doc).
    purpose: "chat" (Pip), "ask" (one thing you asked for: Explain, Test), "background"
    (nobody asked this moment: never on your ChatGPT plan).
    prefer: a backup that took over earlier in this conversation keeps answering it.
    on_wait(text): called (from this background thread) when Pip waits out a short free-tier limit.
    only: this one service, no fallback (a setup check)."""
    global last_model, last_provider
    primary = only or provider()
    if purpose == "background" and primary == "chatgpt_plan":
        raise BrainError("Lumen doesn't use your ChatGPT plan for things you didn't ask for.", "auth")
    if not available(primary):
        raise BrainError(missing(primary), "auth")
    order = [primary] + (_fallbacks(primary) if allow_fallback and purpose == "chat" and not only else [])
    if prefer in order[1:] and _limit.get(prefer, 0) <= time.time():
        order.remove(prefer)
        order.insert(0, prefer)
    started, now = time.monotonic(), time.time()
    if len(order) > 1:   # still busy, or out for the day: go straight to a backup
        order = [p for p in order if max(_cool.get(p, 0), _limit.get(p, 0)) <= now] + \
                [p for p in order if max(_cool.get(p, 0), _limit.get(p, 0)) > now]
    first: BrainError | None = None
    first_p = ""
    waited = False
    i = 0
    while i < len(order):
        p = order[i]
        if i and time.monotonic() - started > TURN_BUDGET:
            break
        if i and p != primary and max(_cool.get(p, 0), _limit.get(p, 0)) > time.time():
            i += 1
            continue
        try:
            out = _call(p, contents, system, tools, temperature, max_tokens)
        except BrainError as e:
            kind = getattr(e, "kind", "other")
            if first is None or (p == primary and first_p != primary):
                first, first_p = e, p   # the chosen service's own error wins over a backup's
            if kind in ("auth", "other"):   # a setup problem (not a busy moment or a refusal): Profile shows it
                _checked[p] = {"ok": False, "msg": str(e), "kind": kind, "model": "", "at": time.time()}
            if kind == "busy":
                wait = float(getattr(e, "retry_after", 0) or 0)
                if getattr(e, "daily", False):
                    _limit[p] = time.time() + (wait if wait > 0 else _until_reset(p))
                elif 0 < wait <= 20 and not waited and len(order) == 1:   # a per-minute limit: just wait it out
                    waited = True
                    if on_wait:
                        on_wait(f"{label(p)}'s free tier needs a few seconds…")
                    time.sleep(wait + 0.3)
                    continue
                else:
                    _cool[p] = time.time() + (min(wait, 600) if wait > 0 else 60)
                i += 1
                continue
            if p != primary:   # a backup that doesn't work: on to the next one
                i += 1
                continue
            break   # offline, a bad key, a refusal: say so (another service wouldn't fix it, or would hide it)
        out["_provider"] = p
        if p != primary:
            out["_fallback_from"] = primary
        last_provider, last_model = p, out.get("_model", "")
        _cool.pop(p, None)
        return out
    raise first or BrainError(missing(primary), "other")


_limit: dict[str, float] = {}   # service -> when its daily free requests come back


def _until_reset(p: str) -> float:
    """Seconds until a free tier's day starts again: OpenRouter at midnight UTC, Google at
    midnight Pacific; Groq says so itself (Retry-After), else an hour."""
    now = time.time()
    if p == "openrouter":
        return 86400 - now % 86400 + 30
    if p == "gemini":
        return 86400 - (now - 8 * 3600) % 86400 + 30
    return 3600.0


def limited_until(p: str) -> float:
    return _limit.get(p, 0) if _limit.get(p, 0) > time.time() else 0.0


# ------------------------------------------------------------------ setup checks and choosing (Profile, the tour, Pip's chat)
_checked: dict[str, dict] = {}   # service -> {"ok", "msg", "model", "at"} from its last check


def check(p: str) -> dict:
    """Ask one service for a one-word answer (that service only, never a backup). Background
    threads only. Returns {"ok", "msg", "model"} (and "kind" when it failed); brainflow.py decides
    what a pass means (it becomes your assistant's AI service when there's none yet)."""
    try:
        out = generate([{"role": "user", "parts": [{"text": "Reply with just: OK"}]}], None, temperature=0,
                       max_tokens=16, purpose="ask", allow_fallback=False, only=p)
        res = {"ok": True, "msg": "", "model": str(out.get("_model") or "")}
    except BrainError as e:
        res = {"ok": False, "msg": str(e), "kind": getattr(e, "kind", "other"), "model": ""}
    except ValueError:   # (before RequestException: a JSON decode error is both) e.g. a network's sign-in page
        res = {"ok": False, "msg": f"{label(p)} sent back something Lumen couldn't read. If you're on a school or "
                                   "hospital network, it may be blocking it.", "kind": "other", "model": ""}
    except requests.RequestException as e:
        res = {"ok": False, "msg": gemini.net_error(e, label(p)), "kind": "network", "model": ""}
    res["at"] = time.time()
    _checked[p] = res
    return res


def state(p: str) -> dict:
    """What Profile shows for a service: state is not_set_up | ready | needs_attention | limited,
    with a short detail (cheap: cached, no network)."""
    now = time.time()
    chk = _checked.get(p) or {}
    lim = limited_until(p)
    if p == "chatgpt_plan":
        from . import siwc

        s = siwc.status()
        acct = s["email"] or s["name"]
        if s["reauth"]:
            return {"state": "needs_attention", "detail": "Sign in again", "account": acct}
        if not s["signed_in"]:
            return {"state": "not_set_up", "detail": "Not set up", "account": ""}
        if not s["plan"]:
            return {"state": "needs_attention", "detail": "Plan use off", "account": acct}
        if chk and not chk.get("ok") and chk.get("kind") not in ("busy", "network"):
            return {"state": "needs_attention", "detail": "Can't use plan", "account": acct, "msg": chk.get("msg", "")}
        if lim:
            return {"state": "limited", "detail": "Limit reached", "until": lim, "account": acct}
        return {"state": "ready", "detail": "Ready", "account": acct, "model": chk.get("model", "")}
    if p == "local":
        st = local_state()
        if st.get("model"):
            return {"state": "ready", "detail": f"Found {'Ollama' if st['kind'] == 'ollama' else 'LM Studio'} · {st['model']}",
                    "model": st["model"]}
        if st.get("kind"):
            return {"state": "needs_attention", "detail": "No model yet", "msg": st.get("hint", "")}
        return {"state": "not_set_up", "detail": "Not running" if st.get("at") else "Not checked", "msg": st.get("hint", "")}
    if not available(p):
        return {"state": "not_set_up", "detail": "Not set up"}
    if chk and not chk.get("ok") and chk.get("kind") == "auth":
        return {"state": "needs_attention", "detail": "Key didn't work" if PROVIDERS[p]["how"] == "key" else "Sign in again",
                "msg": chk.get("msg", ""), "bad": True}
    if chk and not chk.get("ok") and chk.get("kind") not in ("busy", "network"):   # e.g. a setting on their side
        return {"state": "needs_attention", "detail": "Didn't work", "msg": chk.get("msg", "")}
    if lim:
        return {"state": "limited", "detail": "Limit reached", "until": lim}
    return {"state": "ready", "detail": "Ready", "model": chk.get("model", ""), "checked": bool(chk.get("ok")),
            "when": now - chk.get("at", now)}


def choose(p: str) -> bool:
    """Make `p` Pip's AI service, only when it's ready (the ✓ always marks a service that works)."""
    from .util import set_conf

    if p not in PROVIDERS or state(p)["state"] not in ("ready", "limited"):
        return False
    set_conf(brain=p)
    return True


def ask(prompt: str, system: str | None = None, temperature: float = 0.3, max_tokens: int = 900,
        purpose: str = "ask") -> str:
    """One question, one answer, on the service you picked (no fallback: a one-off ask never
    wanders to another service)."""
    out = generate([{"role": "user", "parts": [{"text": prompt}]}], system, temperature=temperature,
                   max_tokens=max_tokens, purpose=purpose, allow_fallback=False)
    return gemini.text_of(out)


text_of = gemini.text_of
run = gemini.run


def _call(p, contents, system, tools, temperature, max_tokens) -> dict:
    if p == "gemini":
        out = gemini.generate(contents, system, tools, temperature=temperature, max_tokens=max_tokens)
        out.setdefault("_model", gemini.last_model)
        return out
    if p == "claude":
        return _claude(contents, system, tools, max_tokens)
    if p == "chatgpt_plan":
        return _chatgpt_plan(contents, system, tools)
    if p == "local":
        return _local_call(contents, system, tools, temperature, max_tokens)
    return _openai_like(p, contents, system, tools, temperature, max_tokens)


# ------------------------------------------------------------------ history translation
def _turns(contents: list[dict]):
    """Yield ("model", content, call_ids) / ("user", content, answers_for) with
    stable tool-call ids, and every call paired with a result (a declined or
    skipped call gets one too, since Claude and OpenAI both require it)."""
    pending: list[tuple[str, str]] = []
    for n, c in enumerate(contents):
        if c.get("role") == "model":
            calls = []
            for i, p in enumerate(c.get("parts", [])):
                if "functionCall" in p:
                    fc = p["functionCall"]
                    calls.append((fc.get("id") or f"call_{n}_{i}", fc.get("name", ""), fc.get("args") or {}))
            pending = [(cid, name) for cid, name, _a in calls]
            yield "model", c, calls
        else:
            frs = [p["functionResponse"] for p in c.get("parts", []) if "functionResponse" in p]
            answers = []
            for k, (cid, name) in enumerate(pending):
                resp = frs[k].get("response", {}) if k < len(frs) else {"result": "skipped"}
                answers.append((cid, name, resp))
            pending = []
            yield "user", c, answers


def _texts(c: dict) -> list[str]:
    return [p["text"] for p in c.get("parts", []) if p.get("text") and not p.get("thought")]


def _post(url: str, body: dict, headers: dict, who: str, session=None, timeout=(6, 60)) -> requests.Response:
    """POST with one retry when the service is momentarily busy (5xx / 529). A 429 isn't retried
    here: the caller decides (another model, a backup service, or say so)."""
    for attempt in range(2):
        if session is None:
            r = gemini.post(url, who, json=body, headers=headers, timeout=timeout)
        else:
            try:
                r = session.post(url, json=body, headers=headers, timeout=timeout, allow_redirects=False)
            except requests.RequestException as e:
                raise BrainError(gemini.net_error(e, who), "network") from e
        if r.status_code in (500, 502, 503, 504, 529) and attempt == 0:
            time.sleep(1.0)
            continue
        return r
    return r


def _busy(message: str, retry_after: float = 0.0, daily: bool = False) -> BrainError:
    e = BrainError(message, "busy")
    e.retry_after, e.daily = retry_after, daily
    return e


def _http_error(r: requests.Response, who: str) -> BrainError:
    """A plain-words error with its kind (never echoing the service's own text, which can repeat
    what was sent)."""
    s = r.status_code
    if s == 429:
        wait = _retry_after(r, 0)
        text = (r.text or "")[:2000].lower()
        daily = wait > 600 or "per day" in text or "per-day" in text or "perday" in text or "(rpd)" in text or "(tpd)" in text
        if daily:
            return _busy(f"You've used today's free {who} requests. They come back later today.", wait, True)
        return _busy(f"{who}'s free tier is busy. Try again in a minute.", wait)
    if s in (401, 403):
        return BrainError(f"That {who} key didn't work. Check it in Profile, under my AI.", "auth")
    if s == 402:
        return BrainError(f"{who} says this needs credits on your account. Pick a free model or another service.", "other")
    if s == 413:
        return BrainError(f"That was too much for {who}'s free tier in one go.", "busy")
    if s in (500, 502, 503, 504, 529) or s == 408:
        return BrainError(f"{who} is overloaded right now. Try again in a minute, or pick another service in Profile.", "busy")
    if s == 404:
        return BrainError(f"{who} couldn't find that model. Pick another model in Profile.", "other")
    return BrainError(f"{who} couldn't answer that ({s}).", "other")


def _retry_after(r: requests.Response, default: float) -> float:
    for h in ("retry-after", "x-ratelimit-reset-requests", "x-ratelimit-reset-tokens"):
        v = (r.headers.get(h) or "").strip().lower()
        m = re.match(r"^(\d+(?:\.\d+)?)(ms|s|m)?$", v)
        if m:
            n = float(m.group(1))
            return min(86400.0, n / 1000 if m.group(2) == "ms" else n * 60 if m.group(2) == "m" else n)
    return default


# ------------------------------------------------------------------ Claude (Anthropic Messages API)
def _claude(contents, system, tools, max_tokens) -> dict:
    m = CLAUDE_MODELS[choice("claude")]
    msgs: list[dict] = []

    def push(role, blocks):
        if not blocks:
            return
        if msgs and msgs[-1]["role"] == role:
            msgs[-1]["content"].extend(blocks)
        else:
            msgs.append({"role": role, "content": list(blocks)})

    for kind, c, extra in _turns(contents):
        if kind == "model":
            raw = c.get("_raw")
            if raw and raw.get("p") == "claude":
                blocks = raw["content"]  # replay exactly as Claude sent it (thinking blocks included)
            else:
                blocks = [{"type": "text", "text": t} for t in _texts(c)]
                blocks += [{"type": "tool_use", "id": cid, "name": name, "input": args} for cid, name, args in extra]
            push("assistant", blocks or [{"type": "text", "text": "…"}])
        else:
            blocks = [{"type": "tool_result", "tool_use_id": cid, "content": json.dumps(resp)} for cid, _n, resp in extra]
            blocks += [{"type": "text", "text": t} for t in _texts(c)]
            push("user", blocks)

    body: dict[str, Any] = {
        "model": m,
        "max_tokens": max(4000, min(16000, max_tokens * 8)),  # room for adaptive thinking
        "messages": msgs,
        "output_config": {"effort": "low"},  # quick, chat-style answers
    }
    if system:
        body["system"] = system
    if tools:
        body["tools"] = [{"name": t["name"], "description": t.get("description", ""),
                          "input_schema": t.get("parameters") or {"type": "object", "properties": {}}} for t in tools]
    headers = {"x-api-key": key("claude"), "anthropic-version": "2023-06-01", "content-type": "application/json"}
    if m != CLAUDE_MODELS["haiku"]:
        # If a safety check declines, Anthropic re-runs the request on a suitable model.
        headers["anthropic-beta"] = "server-side-fallback-2026-07-01"
        body["fallbacks"] = "default"
    r = _post(ANTHROPIC_URL, body, headers, "Claude")
    if not r.ok:
        raise _http_error(r, "Claude (Anthropic)")
    data = r.json()
    if data.get("stop_reason") == "refusal":
        raise BrainError("Claude declined that request.", "refused")
    blocks = data.get("content") or []
    parts = []
    for b in blocks:
        if b.get("type") == "text" and b.get("text"):
            parts.append({"text": b["text"]})
        elif b.get("type") == "tool_use":
            parts.append({"functionCall": {"name": b["name"], "args": b.get("input") or {}, "id": b["id"]}})
    return {"role": "model", "parts": parts, "_raw": {"p": "claude", "content": blocks}, "_model": data.get("model", m)}


# ------------------------------------------------------------------ OpenAI-compatible (OpenAI API, Grok, Groq, OpenRouter, LM Studio)
def _base(p: str) -> str:
    if p == "chatgpt":
        return OPENAI_BASE
    if p == "grok":
        return XAI_BASE
    if p == "groq":
        return vault.test_url("LUMEN_TEST_GROQ_BASE") or GROQ_BASE
    if p == "openrouter":
        return vault.test_url("LUMEN_TEST_OPENROUTER_BASE") or OPENROUTER_BASE
    return (local_state().get("base") or LMSTUDIO_BASE).rstrip("/")   # local: LM Studio


def _list_models(base: str, k: str, full: bool = False, session=None) -> list:
    try:
        hdr = {"authorization": f"Bearer {k}"} if k else {}
        r = (session or gemini.http).get(f"{base}/models", headers=hdr, timeout=(6, 10), allow_redirects=False)
        if r.ok:
            data = r.json().get("data", [])
            return data if full else [m.get("id", "") for m in data]
    except (requests.RequestException, ValueError):
        pass
    return []


def _ver(name: str, prefix: str) -> float:
    m = re.match(prefix + r"-(\d+(?:\.\d+)?)", name)
    return float(m.group(1)) if m else 0.0


_GROQ = {"auto": ["openai/gpt-oss-120b", "openai/gpt-oss-20b"], "fast": ["openai/gpt-oss-20b", "openai/gpt-oss-120b"]}


def _groq_models() -> list[str]:
    """In order of preference; the per-model free limits mean the second is a real backup."""
    ck = ("groq", "list", choice("groq"))   # per choice: switching Fast/Smart takes effect at once
    if ck not in _pick_cache:
        ids = _list_models(_base("groq"), key("groq"))
        want = _GROQ.get(choice("groq"), _GROQ["auto"])
        have = [m for m in want if not ids or m in ids]
        extra = [i for i in ids if i.startswith("openai/gpt-oss") and i not in have]
        extra += [i for i in ids if i.startswith("qwen/") and i not in have]   # tool-capable; preview models churn
        _pick_cache[ck] = json.dumps((have + extra)[:4] or want)
    return json.loads(_pick_cache[ck])


def _openrouter_models() -> list[str]:
    """Free models that can use tools (never the NVIDIA-hosted ones: they log prompts under trial terms),
    biggest context first; models that just failed sit out for a while."""
    ck = ("openrouter", "list")
    if ck not in _pick_cache:
        rows = _list_models(_base("openrouter"), "", full=True)
        free = [m for m in rows if isinstance(m, dict) and str(m.get("id", "")).endswith(":free")
                and "tools" in (m.get("supported_parameters") or []) and not str(m.get("id", "")).startswith("nvidia/")]
        free.sort(key=lambda m: (-(m.get("context_length") or 0), m.get("id", "")))
        _pick_cache[ck] = json.dumps([m["id"] for m in free][:12])
    now = time.time()
    return [m for m in json.loads(_pick_cache[ck]) if _blocked.get(m, 0) <= now]


def _openai_model(p: str) -> str:
    if p == "groq":
        now = time.time()
        ms = _groq_models()
        return next((m for m in ms if _model_cool.get(f"groq:{m}", 0) <= now), ms[0])
    if p == "openrouter":
        ms = _openrouter_models()
        if not ms:
            raise BrainError("OpenRouter has no free models that can use Pip's tools right now. Try Groq (free).", "busy")
        return ms[0]
    if p == "local":
        return local_state().get("model") or ""
    ch = choice(p)
    ck = (p, ch)
    if ck in _pick_cache:
        return _pick_cache[ck]
    ids = _list_models(_base(p), key(p))
    if p == "chatgpt":
        pat = r"^gpt-\d+(?:\.\d+)?-mini$" if ch == "mini" else r"^gpt-\d+(?:\.\d+)?$"
        cands = [i for i in ids if re.match(pat, i)]
        pick = max(cands, key=lambda i: _ver(i, "gpt")) if cands else ("gpt-5-mini" if ch == "mini" else "gpt-5")
    else:
        usable = [i for i in ids if i.startswith("grok-") and not re.search(r"image|vision|imagine|code|embed|video|audio", i)]
        if ch == "fast":
            cands = [i for i in usable if "fast" in i or "mini" in i]
            cands.sort(key=lambda i: (_ver(i, "grok"), "non-reasoning" in i, -len(i)))
            pick = cands[-1] if cands else "grok-3-mini"
        else:
            cands = sorted(usable, key=lambda i: (_ver(i, "grok"), -len(i)))
            pick = cands[-1] if cands else "grok-4"
    _pick_cache[ck] = pick
    return pick


def _chat_messages(p: str, contents, system) -> list[dict]:
    msgs: list[dict] = [{"role": "system", "content": system}] if system else []
    for kind, c, extra in _turns(contents):
        if kind == "model":
            raw = c.get("_raw")
            if raw and raw.get("p") == p:
                msgs.append(raw["message"])
                continue
            msg: dict[str, Any] = {"role": "assistant", "content": "\n".join(_texts(c)) or None}
            calls = [{"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}
                     for cid, name, args in extra]
            if calls:
                msg["tool_calls"] = calls
            if msg["content"] is None and not calls:
                msg["content"] = "…"
            msgs.append(msg)
        else:
            for cid, _n, resp in extra:
                msgs.append({"role": "tool", "tool_call_id": cid, "content": json.dumps(resp)})
            for t in _texts(c):
                msgs.append({"role": "user", "content": t})
    return msgs


def _openai_like(p, contents, system, tools, temperature, max_tokens) -> dict:
    who = "OpenAI" if p == "chatgpt" else "xAI" if p == "grok" else "LM Studio" if p == "local" else label(p)
    msgs = _chat_messages(p, contents, system)
    tool_defs = [{"type": "function", "function": {"name": t["name"], "description": t.get("description", ""),
                                                   "parameters": t.get("parameters") or {"type": "object", "properties": {}}}}
                 for t in tools] if tools else None
    headers = {"content-type": "application/json"}
    k = key(p) if p != "local" else ""
    if k:
        headers["authorization"] = f"Bearer {k}"
    if p == "openrouter":
        headers["X-OpenRouter-Title"] = "Lumen"
    session = _loop_http if p == "local" else None
    tries = 3 if p in ("groq", "openrouter") else 1
    r = None
    for _ in range(tries):
        m = _openai_model(p)
        body: dict[str, Any] = {"model": m, "messages": msgs}
        if tool_defs:
            body["tools"] = tool_defs
        if p == "chatgpt":
            body["max_completion_tokens"] = max(4000, max_tokens * 6)  # reasoning models think inside this budget
        elif p == "groq":
            # the free tier counts prompt + max_tokens against 8,000 tokens a minute per model
            est = (len(json.dumps(msgs)) + len(json.dumps(tool_defs or []))) // 4
            if est > 7400:
                raise _busy("This conversation is too long for Groq's free tier. Start a new chat with Pip.", 300)
            body["max_tokens"] = max(256, min(1500, 8000 - est - 400))
            body["temperature"] = temperature
            if m.startswith("openai/gpt-oss"):
                body["reasoning_effort"] = "low"
        else:
            body["max_tokens"] = max(2000, max_tokens * 3)
            body["temperature"] = temperature
        r = _post(f"{_base(p)}/chat/completions", body, headers, who, session=session,
                  timeout=(2, 180) if p == "local" else (6, 60))
        if r.ok:
            break
        text = (r.text or "")[:2000].lower()
        if p == "groq" and r.status_code == 429:
            _model_cool[f"groq:{m}"] = time.time() + min(_retry_after(r, 30), 600)   # limits are per model: try the other size
            if all(_model_cool.get(f"groq:{x}", 0) > time.time() for x in _groq_models()):
                break
            continue
        if p == "groq" and r.status_code == 400 and "tool_use_failed" in text:
            continue   # a malformed tool call now and then: once more
        if p == "openrouter" and r.status_code == 404 and ("data policy" in text or "privacy" in text):
            raise BrainError("OpenRouter's privacy settings don't allow its free models (they may log what you send). "
                             "Allow them at openrouter.ai/settings/privacy, or pick Groq (free).", "other")
        if p == "openrouter" and r.status_code == 429:
            if "per-day" in text or "per day" in text or r.headers.get("x-ratelimit-remaining") == "0":
                raise _busy("You've used today's free OpenRouter requests. They come back at midnight UTC.", 0, True)
            _blocked[m] = time.time() + 300   # that model's own provider is busy: try another free model
            continue
        if p == "openrouter" and r.status_code == 404:
            _blocked[m] = time.time() + 3600   # gone, or no endpoint with tools any more
            _pick_cache.pop(("openrouter", "list"), None)
            continue
        break
    if r.status_code == 404 and p in ("chatgpt", "grok"):
        _pick_cache.pop((p, choice(p)), None)  # model gone: pick again next time
    if not r.ok:
        raise _http_error(r, who)
    data = r.json()
    ch = (data.get("choices") or [{}])[0]
    if ch.get("finish_reason") == "content_filter":
        raise BrainError(f"{who} declined that request.", "refused")
    msg = ch.get("message") or {}
    parts = []
    if msg.get("content"):
        parts.append({"text": msg["content"]})
    for tc in msg.get("tool_calls") or []:
        fn = tc.get("function") or {}
        try:
            args = json.loads(fn.get("arguments") or "{}")
        except ValueError:
            args = {}
        parts.append({"functionCall": {"name": fn.get("name", ""), "args": args if isinstance(args, dict) else {}, "id": tc.get("id")}})
    raw = {"role": "assistant", "content": msg.get("content")}
    if msg.get("tool_calls"):
        raw["tool_calls"] = msg["tool_calls"]
    return {"role": "model", "parts": parts, "_raw": {"p": p, "message": raw}, "_model": data.get("model") or body["model"]}


# ------------------------------------------------------------------ on this computer (Ollama / LM Studio)
_loop_http = requests.Session()
_loop_http.trust_env = False   # this computer only: never through a proxy (a school's would see every prompt)
_local: dict = {}
_LOOPBACK = {"127.0.0.1", "localhost", "::1"}
_PREFER = ("qwen3.5", "qwen3", "gemma4", "gemma3", "llama3", "granite", "mistral", "phi")


def _is_loopback(url: str) -> bool:
    try:
        return (urlsplit(url).hostname or "") in _LOOPBACK
    except ValueError:
        return False


def local_state() -> dict:
    return dict(_local)


def detect_local() -> dict:
    """Look for Ollama, then LM Studio, on this computer (network: background threads only)."""
    tried = []
    custom = (conf().get("local_base") or "").strip().rstrip("/")
    if custom and _is_loopback(custom):
        tried.append(custom)
    tried.append(vault.test_url("LUMEN_TEST_OLLAMA_BASE") or OLLAMA_BASE)
    found: dict = {"kind": "", "at": time.time()}
    for base in tried:
        try:
            r = _loop_http.get(f"{base}/api/version", timeout=(1.5, 3), allow_redirects=False)
            if not r.ok:
                continue
            tags = _loop_http.get(f"{base}/api/tags", timeout=(1.5, 5), allow_redirects=False).json().get("models", [])
        except (requests.RequestException, ValueError):
            continue
        names = [t.get("name") or t.get("model") for t in tags if isinstance(t, dict)]
        tool = []
        for n in [x for x in names if x][:16]:
            try:
                info = _loop_http.post(f"{base}/api/show", json={"model": n}, timeout=(1.5, 5), allow_redirects=False).json()
                if "tools" in (info.get("capabilities") or []):
                    tool.append(n)
            except (requests.RequestException, ValueError):
                continue
        want = ((conf().get("pip_models") or {}).get("local_model") or "").strip()
        pick = want if want in tool else next((n for pref in _PREFER for n in tool if n.startswith(pref)), tool[0] if tool else "")
        found.update(kind="ollama", base=base, models=names, tool_models=tool, model=pick,
                     hint="" if pick else ("Ollama is running, but none of its models can use tools. Try `ollama pull qwen3.5:9b`."
                                           if names else "Ollama is running with no models yet. Try `ollama pull qwen3.5:9b`."))
        _local.clear()
        _local.update(found)
        return dict(found)
    lms = vault.test_url("LUMEN_TEST_LMSTUDIO_BASE") or LMSTUDIO_BASE
    for base in ([custom] if custom and _is_loopback(custom) and custom.endswith("/v1") else []) + [lms]:
        ids = [i for i in _list_models(base, "", session=_loop_http) if i and "embed" not in i]
        if ids:
            found.update(kind="lmstudio", base=base, models=ids, tool_models=ids, model=ids[0], hint="")
            break
    else:
        found["hint"] = "Lumen can't find Ollama or LM Studio on this computer. Start one, then check again."
    _local.clear()
    _local.update(found)
    return dict(found)


def _local_call(contents, system, tools, temperature, max_tokens) -> dict:
    st = local_state() if _local.get("model") else detect_local()
    if not st.get("model"):
        raise BrainError(st.get("hint") or missing("local"), "auth")
    if st["kind"] == "lmstudio":
        return _openai_like("local", contents, system, tools, temperature, max_tokens)
    return _ollama(st, contents, system, tools, temperature)


def _ollama(st: dict, contents, system, tools, temperature) -> dict:
    """Ollama's own /api/chat: it honours num_ctx (its OpenAI-style /v1 doesn't, and the 4k default
    would silently cut Pip's prompt), takes tool arguments as objects and answers tools by name."""
    msgs: list[dict] = [{"role": "system", "content": system}] if system else []
    for kind, c, extra in _turns(contents):
        if kind == "model":
            raw = c.get("_raw")
            if raw and raw.get("p") == "local:ollama":
                msgs.append(raw["message"])
                continue
            m: dict[str, Any] = {"role": "assistant", "content": "\n".join(_texts(c))}
            if extra:
                m["tool_calls"] = [{"function": {"name": name, "arguments": args}} for _cid, name, args in extra]
            msgs.append(m)
        else:
            for _cid, name, resp in extra:
                msgs.append({"role": "tool", "content": json.dumps(resp), "tool_name": name})
            for t in _texts(c):
                msgs.append({"role": "user", "content": t})
    body: dict[str, Any] = {"model": st["model"], "messages": msgs, "stream": False, "think": False, "keep_alive": "30m",
                            "options": {"num_ctx": 16384, "temperature": temperature}}
    if tools:
        body["tools"] = [{"type": "function", "function": {"name": t["name"], "description": t.get("description", ""),
                                                           "parameters": t.get("parameters") or {"type": "object", "properties": {}}}}
                         for t in tools]
    url = f"{st['base']}/api/chat"
    r = _post(url, body, {"content-type": "application/json"}, "Ollama", session=_loop_http, timeout=(2, 180))
    if r.status_code == 400 and "think" in (r.text or "").lower():
        body.pop("think")
        r = _post(url, body, {"content-type": "application/json"}, "Ollama", session=_loop_http, timeout=(2, 180))
    if r.status_code == 400 and "tools" in (r.text or "").lower():
        raise BrainError(f"{st['model']} can't use Pip's tools. Pick another model in Profile (e.g. qwen3.5).", "other")
    if not r.ok:
        raise _http_error(r, "Ollama")
    msg = (r.json() or {}).get("message") or {}
    n = len(contents)
    parts = [{"text": msg["content"]}] if msg.get("content") else []
    for i, tc in enumerate(msg.get("tool_calls") or []):
        fn = tc.get("function") or {}
        args = fn.get("arguments") or {}
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                args = {}
        parts.append({"functionCall": {"name": fn.get("name", ""), "args": args if isinstance(args, dict) else {},
                                       "id": tc.get("id") or f"call_{n}_{i}"}})
    raw = {"role": "assistant", "content": msg.get("content") or ""}
    if msg.get("tool_calls"):
        raw["tool_calls"] = msg["tool_calls"]
    return {"role": "model", "parts": parts, "_raw": {"p": "local:ollama", "message": raw}, "_model": st["model"]}


# ------------------------------------------------------------------ your ChatGPT plan (Responses API, siwc.py)
def _responses_input(contents, slug: str, sub: str, replay: bool) -> list[dict]:
    items: list[dict] = []
    for kind, c, extra in _turns(contents):
        if kind == "model":
            raw = c.get("_raw")
            ids = [cid for cid, _n, _a in extra]
            if (replay and raw and raw.get("p") == "chatgpt_plan" and raw.get("model") == slug and raw.get("sub") == sub
                    and [i.get("call_id") for i in raw.get("items", []) if i.get("type") == "function_call"] == ids):
                items += raw["items"]   # reasoning (encrypted) carries over between tool steps
                continue
            text = "\n".join(_texts(c))
            if text:
                items.append({"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": text}]})
            for cid, name, args in extra:
                items.append({"type": "function_call", "call_id": cid, "name": name, "namespace": NAMESPACE,
                              "arguments": json.dumps(args)})
        else:
            for cid, _n, resp in extra:
                items.append({"type": "function_call_output", "call_id": cid, "output": json.dumps(resp)})
            for t in _texts(c):
                items.append({"type": "message", "role": "user", "content": [{"type": "input_text", "text": t}]})
    return items


def _chatgpt_plan(contents, system, tools) -> dict:
    from . import siwc

    def kind(e) -> str:
        if e.code == "network":
            return "network"
        if e.busy:
            return "busy"
        if e.reauth or e.code in ("plan_off", "signed_out", "subscription_sharing_user_not_eligible"):
            return "auth"
        return "other"

    try:
        model = siwc.pick_model(choice("chatgpt_plan"))
        sub = siwc.subject()
        body: dict[str, Any] = {"model": model["slug"], "instructions": system or "You are a helpful study assistant.",
                                "input": _responses_input(contents, model["slug"], sub, replay=True),
                                "store": False, "stream": True, "include": ["reasoning.encrypted_content"],
                                "prompt_cache_key": "lumen-pip"}
        effort = siwc.effort_for(model)
        if effort:
            body["reasoning"] = {"effort": effort}
        if tools:   # one namespace; no tools at all when Pip passes none
            body["tools"] = [{"type": "namespace", "name": NAMESPACE,
                              "description": "Lumen's tools for working in the user's Anki collection.",
                              "tools": [{"type": "function", "name": t["name"], "description": t.get("description", ""),
                                         "strict": False, "parameters": t.get("parameters") or {"type": "object", "properties": {}}}
                                        for t in tools]}]
        if len(json.dumps(body["input"])) > 800_000:   # a long chat: drop the replayed reasoning, keep the words
            body["input"] = _responses_input(contents, model["slug"], sub, replay=False)
        try:
            out, answered = siwc.respond(body)
        except siwc.SiwcError as e:
            if e.code != "replay_failed":
                raise
            body["input"] = _responses_input(contents, model["slug"], sub, replay=False)
            out, answered = siwc.respond(body)
    except siwc.SiwcError as e:
        raise BrainError(str(e), kind(e)) from e
    parts, keep = [], []
    for it in out:
        t = it.get("type")
        if t == "reasoning":
            if it.get("encrypted_content"):
                keep.append(it)
            continue
        keep.append(it)
        if t == "message":
            for c in it.get("content") or []:
                if c.get("type") in ("output_text", "text") and c.get("text"):
                    parts.append({"text": c["text"]})
                elif c.get("type") == "refusal" and c.get("refusal"):
                    parts.append({"text": c["refusal"]})
        elif t == "function_call":
            try:
                args = json.loads(it.get("arguments") or "{}")
            except ValueError:
                args = {}
            parts.append({"functionCall": {"name": siwc.bare_name(it.get("name", ""), it.get("namespace")),
                                           "args": args if isinstance(args, dict) else {},
                                           "id": it.get("call_id") or it.get("id")}})
    return {"role": "model", "parts": parts, "_raw": {"p": "chatgpt_plan", "model": answered, "sub": sub, "items": keep},
            "_model": answered}
