"""Google Gemini over its REST API (free key from aistudio.google.com).

Used for Pip (the assistant + the Ctrl/⌘+K bar) and for phrasing "Explain
card" prompts. Everything here is blocking; callers run it off the main
thread with `run()`.
"""

from __future__ import annotations

import re
import time
from typing import Any, Callable

import requests
from aqt import mw

from .util import conf

DEFAULT_BASE = "https://generativelanguage.googleapis.com/v1beta"
FALLBACK_MODEL = "gemini-flash-lite-latest"   # fast, and far more free requests a day than Flash

_model_cache: dict[str, str] = {}
_names_cache: dict[str, list[str]] = {}
_cooldown: dict[str, float] = {}       # model -> time it may be tried again (after a 503 / 429)
last_model = ""                        # the model that answered most recently
BUSY = (500, 502, 503, 504)
# what to try when the main model is overloaded, in order (only ones your key can use)
FALLBACKS = ["gemini-flash-lite-latest", "gemini-2.5-flash-lite", "gemini-flash-latest", "gemini-2.5-flash",
             "gemini-2.0-flash", "gemini-2.0-flash-lite"]
_no_thinking_cfg: set[str] = set()  # models that reject thinkingConfig
_level: dict[str, str] = {}         # the lightest thinking level each newer model accepts


class GeminiError(Exception):
    """kind: "busy" (another service may answer), "network" (offline or blocked), "auth" (key or
    sign-in), "refused", or "other". Pip's fallback reads it; the message is what people see."""

    def __init__(self, message: str = "", kind: str = "other") -> None:
        super().__init__(message)
        self.kind = kind


# One shared connection pool: after the first request, calls skip the TLS handshake.
http = requests.Session()


def net_error(e: Exception, who: str) -> str:
    """A plain-English reason for a failed request (instead of a blanket 'are you online?')."""
    if isinstance(e, requests.exceptions.SSLError):
        return f"Couldn't make a secure connection to {who}. A VPN, proxy or school/hospital network may be blocking it."
    if isinstance(e, requests.Timeout):
        return f"{who} took too long to answer. Try again, or pick a faster model in Profile, under my AI."
    if isinstance(e, requests.ConnectionError):
        return f"Couldn't connect to {who}. Check your internet, or whether a VPN/firewall is blocking it."
    return f"Couldn't reach {who} ({type(e).__name__})."


def post(url: str, who: str, **kw) -> requests.Response:
    """POST through the shared pool; a dropped or timed-out connection is retried once."""
    kw.setdefault("timeout", (6, 40))  # (connect, read) seconds
    kw.setdefault("allow_redirects", False)   # a key header never follows a redirect elsewhere
    for attempt in range(2):
        try:
            return http.post(url, **kw)
        except (requests.ConnectionError, requests.Timeout) as e:
            if attempt == 0 and not isinstance(e, requests.exceptions.SSLError):
                time.sleep(0.4)
                continue
            raise GeminiError(net_error(e, who), "network") from e
        except requests.RequestException as e:
            raise GeminiError(net_error(e, who), "network") from e


def key() -> str:
    from . import vault

    return vault.key("gemini_key") or (conf().get("gemini_key") or "").strip()


def base() -> str:
    # A relay that speaks the same API can be used instead (so a shared key
    # never has to ship inside the add-on).
    return (conf().get("gemini_base") or DEFAULT_BASE).rstrip("/")


def available() -> bool:
    return bool(key() or conf().get("gemini_base"))


def _headers() -> dict:
    h = {"content-type": "application/json"}
    if key():
        h["x-goog-api-key"] = key()
    return h


def _kind(resp: requests.Response) -> str:
    if resp.status_code in (401, 403):
        return "auth"
    if resp.status_code == 429 or resp.status_code in BUSY:
        return "busy"
    return "other"


def _err(resp: requests.Response) -> str:
    try:
        msg = resp.json().get("error", {}).get("message", "")
    except Exception:
        msg = resp.text[:200]
    if resp.status_code in (401, 403) or "API key not valid" in msg:
        return "That Gemini key didn't work. Check it in Profile, under my AI."
    if resp.status_code == 429:
        return "Gemini's free limit is used up for now. Try again in a minute."
    if resp.status_code in BUSY:
        return "Google's Gemini servers are overloaded right now (that's the 503). I tried the smaller models too. Try again in a minute."
    return f"Gemini error {resp.status_code}: {msg}"[:300]


def _version(name: str) -> float:
    m = re.search(r"gemini-(\d+(?:\.\d+)?)", name)
    return float(m.group(1)) if m else 0.0


def model() -> str:
    """The configured model, or (Auto) the newest stable Flash-Lite."""
    want = (conf().get("gemini_model") or "auto").strip()
    if want and want != "auto":   # an explicit choice (e.g. "gemini-flash-latest" for Smart)
        return want
    b = base()
    if b in _model_cache:
        return _model_cache[b]
    pick = FALLBACK_MODEL
    try:
        r = http.get(f"{b}/models", params={"pageSize": 200}, headers=_headers(), timeout=(6, 10))
        if r.ok:
            names = [
                m["name"].split("/", 1)[-1]
                for m in r.json().get("models", [])
                if "generateContent" in m.get("supportedGenerationMethods", [])
            ]
            _names_cache[b] = names
            # Auto is Flash-Lite: answers fastest, and the free tier allows far more of it a day
            if "gemini-flash-lite-latest" in names:
                pick = "gemini-flash-lite-latest"
            else:
                lite = [n for n in names if "flash-lite" in n and not re.search(r"image|tts|audio|live|thinking|exp|preview|\d{3,}", n)]
                flash = [n for n in names if "flash" in n and not re.search(r"image|tts|audio|live|thinking|exp|preview|\d{3,}", n)]
                cands = lite or flash
                if cands:
                    pick = max(cands, key=lambda n: (_version(n), len(n) * -1))
    except requests.RequestException:
        pass
    _model_cache[b] = pick
    return pick


def candidates() -> list[str]:
    """Main model first, then lighter/other Flash models to fall back on."""
    main = model()
    names = _names_cache.get(base())
    extra = [m for m in FALLBACKS if m != main and (names is None or m in names)]
    if names:  # also any other stable flash / flash-lite your key lists, newest first
        more = sorted((n for n in names if "flash" in n and n not in extra and n != main
                       and not re.search(r"image|tts|audio|live|thinking|exp|preview|\d{3,}", n)),
                      key=lambda n: -_version(n))
        extra += more
    now = time.time()
    order = [main] + extra[:4]
    ready = [m for m in order if _cooldown.get(m, 0) <= now]
    return ready or order[:1]


_SKIP_SIG = "skip_thought_signature_validator"  # Google's documented value for history from another model


def _for_model(contents: list[dict], m: str) -> list[dict]:
    """History as `m` should see it: drop our bookkeeping; thought signatures
    only belong to the model that made them."""
    out = []
    for c in contents:
        made_by = c.get("_model")
        c = {k: v for k, v in c.items() if not k.startswith("_")}  # our bookkeeping (_model, _raw)
        if made_by and made_by != m:
            parts = []
            for p in c.get("parts", []):
                p = dict(p)
                if "functionCall" in p:
                    p["functionCall"] = {k: v for k, v in p["functionCall"].items() if k != "id"}
                    p["thoughtSignature"] = _SKIP_SIG
                else:
                    p.pop("thoughtSignature", None)
                if "functionResponse" in p:
                    p["functionResponse"] = {k: v for k, v in p["functionResponse"].items() if k != "id"}
                parts.append(p)
            c["parts"] = parts
        out.append(c)
    return out


def generate(
    contents: list[dict],
    system: str | None = None,
    tools: list[dict] | None = None,
    temperature: float = 0.4,
    max_tokens: int = 1200,
) -> dict:
    """One generateContent call. Returns the candidate's `content`
    ({"role": "model", "parts": [...]}), parts kept exactly as sent (they may
    carry thought signatures that must go back with the next turn)."""
    global last_model
    if not available():
        raise GeminiError("Add a free Gemini key first, in Profile under my AI.", "auth")
    last_resp = None
    # Overloaded (503) or out of free quota (429)? Retry once, then move on to
    # a lighter Flash model, since each model has its own capacity and limits.
    for m in candidates():
        for attempt in range(2):
            r = _post(m, contents, system, tools, temperature, max_tokens)
            if r.status_code in BUSY and attempt == 0:
                time.sleep(0.8)
                continue
            break
        if r.ok:
            last_model = m
            break
        last_resp = r
        if r.status_code in BUSY or r.status_code == 429:
            _cooldown[m] = time.time() + (60 if r.status_code in BUSY else 120)
            continue
        if r.status_code == 404:
            if conf().get("gemini_model", "auto") in ("", "auto"):
                _model_cache.pop(base(), None)  # model retired: pick again next time
            continue
        raise GeminiError(_err(r), _kind(r))  # a real error (bad key, bad request): don't hide it
    else:
        if last_resp is None:
            raise GeminiError("Gemini didn't answer.", "busy")
        e = GeminiError(_err(last_resp), _kind(last_resp) if last_resp.status_code != 404 else "other")
        if last_resp.status_code == 429 and "perday" in (last_resp.text or "").lower().replace("_", "").replace(" ", ""):
            e.args = ("You've used today's free Gemini requests. They come back after midnight Pacific time.",)
            e.daily = True   # remembered until it resets, instead of retried every minute
        raise e
    data = r.json()
    cands = data.get("candidates") or []
    if not cands:
        reason = (data.get("promptFeedback") or {}).get("blockReason")
        raise GeminiError(f"Gemini didn't answer ({reason})." if reason else "Gemini didn't answer.", "refused" if reason else "busy")
    content = cands[0].get("content") or {"role": "model", "parts": []}
    content.setdefault("role", "model")
    content.setdefault("parts", [])
    content["_model"] = last_model  # which model wrote it (stripped before sending)
    return content


def _post(m: str, contents, system, tools, temperature, max_tokens) -> requests.Response:
    body: dict[str, Any] = {
        "contents": _for_model(contents, m),
        "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
    }
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    if tools:
        body["tools"] = [{"functionDeclarations": tools}]
    gc = body["generationConfig"]
    if m not in _no_thinking_cfg:
        # quick answers: newer models think hard by default, which is what made Pip slow
        if "2.5" in m:
            gc["thinkingConfig"] = {"thinkingBudget": 0}
        elif _version(m) >= 3 or m.endswith("-latest"):
            gc["thinkingConfig"] = {"thinkingLevel": _level.get(m, "minimal")}
    url = f"{base()}/models/{m}:generateContent"
    r = post(url, "Gemini", json=body, headers=_headers())
    for _ in range(2):   # a model that won't think that little: one step up, then leave it to the model
        if not (r.status_code == 400 and "thinking" in r.text.lower() and "thinkingConfig" in gc):
            break
        if gc["thinkingConfig"].get("thinkingLevel") == "minimal":
            _level[m] = "low"
            gc["thinkingConfig"] = {"thinkingLevel": "low"}
        else:
            _no_thinking_cfg.add(m)
            gc.pop("thinkingConfig")
        r = post(url, "Gemini", json=body, headers=_headers())
    return r


def text_of(content: dict) -> str:
    return "".join(p.get("text", "") for p in content.get("parts", []) if not p.get("thought")).strip()


def ask(prompt: str, system: str | None = None, temperature: float = 0.3, max_tokens: int = 900) -> str:
    out = generate([{"role": "user", "parts": [{"text": prompt}]}], system, temperature=temperature, max_tokens=max_tokens)
    return text_of(out)


def run(work: Callable[[], Any], done: Callable[[Any, str | None], None]) -> None:
    """Run `work` in the background, then `done(result, error)` on the main thread."""

    def finished(fut) -> None:
        try:
            done(fut.result(), None)
        except GeminiError as e:
            done(None, str(e))
        except Exception as e:  # noqa: BLE001
            done(None, f"Something went wrong: {e}")

    # network only: off the collection queue, so a slow answer never holds up reviewing or sync
    mw.taskman.run_in_background(work, finished, uses_collection=False)
