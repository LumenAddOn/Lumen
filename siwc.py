"""Sign in with ChatGPT: your ChatGPT plan as Pip's AI, with no API key.

OpenAI's official program for open-source apps that run on your own computer
(launched 2026-09-29, still a preview). It works with the Go, Plus and Pro plans,
and Business when the workspace admin allows it; free ChatGPT accounts can't share
their plan with other apps. What Pip uses counts toward your plan's limits, which
ChatGPT shares with Codex and your other connected apps (you can cap each app in
ChatGPT's settings).

How it works:
- Signing in opens your browser at OpenAI. The first time, Lumen registers itself
  under its own name and OpenAI gives it a client id (kept for next time; each
  registration belongs to one ChatGPT account).
- The browser comes back to a one-time listener on 127.0.0.1 (signin.Loopback).
  PKCE, `state` and an OIDC nonce make sure the answer is yours, and the ID token's
  RS256 signature is checked against OpenAI's published keys.
- Tokens stay on this computer: a private file per Anki profile (vault.py: owner-only,
  atomic, and encrypted for your account with DPAPI on Windows). Never in the add-on
  config, which Anki shows, and never logged.
  Access tokens last an hour; the refresh token rotates every time it's used.
- Requests go only to OpenAI's public Responses API (/v1/responses, /v1/models):
  streamed, not stored by OpenAI, Pip's tools grouped in one namespace.

This is Lumen's own client, written from the protocol. (OpenAI's sign-in DevKit is
under a noncommercial licence; nothing here is copied from it.) It must never pose as
another app, call ChatGPT's private backend, run Pip in the background on someone's
plan without them asking, or be put behind a paywall.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
import uuid
from datetime import datetime
from typing import Callable
from urllib.parse import urlencode, urlsplit

import requests
from aqt import mw

from . import vault

APP_NAME = "Lumen"
ISSUER = "https://auth.openai.com"
API = "https://api.openai.com/v1"
RESOURCE = "https://api.openai.com/v1"
SCOPES = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
PLAN_SCOPE = "chatgpt.tokens.use.direct"
CALLBACK_PATH = "/auth/callback"
USAGE_URL = "https://chatgpt.com/settings/usage"
NAMESPACE = "lumen"
MARGIN = 60   # renew the access token when it has under a minute left
_CLIENT_ID = re.compile(r"^[A-Za-z0-9_-]{1,200}$")


def _version() -> str:
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "manifest.json"), encoding="utf-8") as f:
            return str(json.load(f).get("human_version") or "1")
    except (OSError, ValueError):
        return "1"


_http = requests.Session()
_http.headers["User-Agent"] = f"{APP_NAME}/{_version()}"


class SiwcError(Exception):
    """A plain-words message plus what kind of failure it was:
    busy → another service may answer instead; reauth → sign in again;
    code → OpenAI's error code (for deciding, never for showing)."""

    def __init__(self, message: str, code: str = "", busy: bool = False, reauth: bool = False, status: int = 0) -> None:
        super().__init__(message)
        self.code, self.busy, self.reauth, self.status = code, busy, reauth, status


def _issuer() -> str:
    return vault.test_url("LUMEN_TEST_SIWC_ISSUER") or ISSUER


def _api() -> str:
    return vault.test_url("LUMEN_TEST_OPENAI_BASE") or API


# ====================================================================== storage (vault.py: private, atomic, cached)
def _profile_file() -> str:
    """One file per Anki profile (different profiles can be different people)."""
    name = ""
    try:
        name = mw.pm.name or ""
    except Exception:
        pass
    slug = hashlib.sha256(name.encode("utf-8")).hexdigest()[:16] if name else "default"
    return os.path.join(vault.secret_dir(), slug, "chatgpt.json")


def _load() -> dict:
    d = vault.read(_profile_file())
    # tokens belong to the sign-in server that issued them (a test server's never reach OpenAI's)
    if d.get("issuer") and d["issuer"] != _issuer():
        return {}
    return d


def _save(d: dict) -> None:
    d["saved_at"] = int(time.time())
    d["issuer"] = _issuer()
    vault.write(_profile_file(), d)


def _host_id() -> str:
    """A stable, non-secret id for this computer's Lumen (sent as ext_agent_host_id)."""
    path = os.path.join(vault.secret_dir(), "host.json")
    hid = vault.read(path).get("host_id", "")
    if not re.match(r"^urn:uuid:[0-9a-f-]{36}$", hid or ""):
        hid = f"urn:uuid:{uuid.uuid4()}"
        vault.write(path, {"host_id": hid})
    return hid


# ====================================================================== status for the UI
def status() -> dict:
    """signed_in: tokens on this computer; plan: ChatGPT allowed plan use; reauth: sign in again."""
    d = _load()
    has = bool(d.get("refresh_token")) and d.get("status") not in ("reauth", "signed_out")
    return {"signed_in": has, "plan": has and PLAN_SCOPE in (d.get("scopes") or []),
            "reauth": d.get("status") == "reauth", "email": d.get("email", ""), "name": d.get("name", ""),
            "known": bool(d.get("client_id"))}


def subject() -> str:
    """The signed-in ChatGPT account's stable id (replayed reasoning only goes back to that account)."""
    return str(_load().get("subject") or "")


def ready() -> bool:
    s = status()
    return s["signed_in"] and s["plan"]


# ====================================================================== discovery and keys
_disc: dict = {}
_jwks: dict = {}


def _discovery() -> dict:
    iss = _issuer()
    if _disc.get("iss") == iss:
        return _disc["doc"]
    r = _http.get(f"{iss}/.well-known/openid-configuration", timeout=(6, 15), allow_redirects=False)
    try:
        doc = r.json() if r.ok else None
    except ValueError:
        doc = None
    origin = "{0.scheme}://{0.netloc}".format(urlsplit(iss))
    good = isinstance(doc, dict) and doc.get("issuer") == iss
    for k in ("authorization_endpoint", "token_endpoint", "jwks_uri", "revocation_endpoint"):
        v = doc.get(k) if good else None
        if k == "revocation_endpoint" and v is None:
            continue
        good = good and isinstance(v, str) and "{0.scheme}://{0.netloc}".format(urlsplit(v)) == origin
    if not good:
        raise SiwcError("Couldn't check ChatGPT's sign-in page. Try again in a moment.", "discovery_failed", busy=True)
    _disc.update(iss=iss, doc=doc)
    return doc


def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _key(kid: str, refetch: bool = False) -> dict | None:
    doc = _discovery()
    if refetch or _jwks.get("uri") != doc["jwks_uri"]:
        r = _http.get(doc["jwks_uri"], timeout=(6, 15), allow_redirects=False)
        try:
            keys = r.json().get("keys") if r.ok else None
        except ValueError:
            keys = None
        if not isinstance(keys, list):
            raise SiwcError("Couldn't check your ChatGPT sign-in right now. Try again in a moment.", "jwks_unavailable", busy=True)
        _jwks.update(uri=doc["jwks_uri"], keys={k.get("kid"): k for k in keys if isinstance(k, dict) and k.get("kty") == "RSA"})
    return _jwks["keys"].get(kid)


# DER prefix of a SHA-256 DigestInfo (RFC 8017, section 9.2, note 1): what PKCS #1 v1.5 puts before the hash.
_DIGEST_INFO_SHA256 = bytes.fromhex("3031300d060960864801650304020105000420")


def _jwk_number(jwk, field: str) -> int:
    """One of a JWK's base64url big-endian numbers ("n", "e"), or 0 if it's missing or malformed."""
    raw = jwk.get(field) if isinstance(jwk, dict) else None
    if not isinstance(raw, str) or not raw:
        return 0
    try:
        return int.from_bytes(_b64d(raw), "big")
    except ValueError:   # (binascii.Error is a ValueError)
        return 0


def _rs256(signed: bytes, sig: bytes, jwk: dict) -> bool:
    """Is `sig` a valid RS256 signature of `signed` by this RSA public key (a JWK)? Implements the
    RSASSA-PKCS1-v1_5 check of RFC 8017 (8.2.2 with the EMSA-PKCS1-v1_5 encoding of 9.2) directly,
    since Anki's Python ships without a crypto library."""
    modulus, exponent = _jwk_number(jwk, "n"), _jwk_number(jwk, "e")
    if not modulus or not exponent:
        return False
    width = -(-modulus.bit_length() // 8)   # the key's length in bytes
    if width < 256 or len(sig) != width:    # RSA-2048 or longer only; the signature is exactly key-sized
        return False
    s = int.from_bytes(sig, "big")
    if s >= modulus:                        # RSAVP1: the signature representative must be below n
        return False
    recovered = pow(s, exponent, modulus).to_bytes(width, "big")
    # EM = 0x00 || 0x01 || PS (0xff bytes, at least 8) || 0x00 || DigestInfo(SHA-256(message))
    tail = _DIGEST_INFO_SHA256 + hashlib.sha256(signed).digest()
    pad = width - len(tail) - 3
    if pad < 8:
        return False
    expected = bytes([0, 1]) + bytes([0xFF]) * pad + bytes([0]) + tail
    return hmac.compare_digest(recovered, expected)


def _check_id_token(id_token: str, client_id: str, nonce: str | None) -> dict:
    """Signature (RS256 against OpenAI's keys) and claims: issuer, audience, expiry, issue time, nonce."""
    bad = SiwcError("ChatGPT's sign-in couldn't be verified. Please sign in again (and check that this computer's "
                    "clock is right).", "invalid_id_token")
    try:
        head_b64, body_b64, sig_b64 = id_token.split(".")
        head, claims, sig = json.loads(_b64d(head_b64)), json.loads(_b64d(body_b64)), _b64d(sig_b64)
    except (ValueError, TypeError):
        raise bad from None
    if not isinstance(head, dict) or head.get("alg") != "RS256" or not isinstance(claims, dict):
        raise bad
    kid = str(head.get("kid") or "")
    jwk = _key(kid) or _key(kid, refetch=True)
    if not jwk or not _rs256(f"{head_b64}.{body_b64}".encode("ascii"), sig, jwk):
        raise bad
    aud = claims.get("aud")
    auds = aud if isinstance(aud, list) else [aud]
    now = time.time()
    if (claims.get("iss") != _issuer() or client_id not in auds or not claims.get("sub")
            or ("azp" in claims and claims["azp"] != client_id) or (len(auds) > 1 and claims.get("azp") != client_id)
            or not isinstance(claims.get("exp"), (int, float)) or claims["exp"] < now - 120
            or not isinstance(claims.get("iat"), (int, float)) or claims["iat"] > now + 120
            or (nonce is not None and not hmac.compare_digest(str(claims.get("nonce") or ""), nonce))):
        raise bad
    return claims


# ====================================================================== errors
_DEAD_REFRESH = {"invalid_grant", "invalid_refresh_token", "token_expired", "refresh_token_expired",
                 "refresh_token_invalidated", "refresh_token_reused"}
_LIMIT = {"subscription_sharing_usage_limit_exceeded", "subscription_sharing_workplace_individual_usage_limit_exceeded"}
_RETRYABLE = {"subscription_sharing_usage_unavailable", "subscription_sharing_user_unavailable", "server_error"}
_NO_RETRY = {"subscription_sharing_user_not_eligible", "subscription_sharing_unsupported_capability",
             "subscription_sharing_route_not_supported", "subscription_sharing_invalid_user",
             "subscription_sharing_client_not_enabled", "chatpass_v2_scope_not_authorized",
             "chatpass_v2_invalid_authorization_context"} | _LIMIT


def _code_of(body) -> str:
    """OpenAI's error code wherever it sits: a string `error` (OAuth), `error.code`, or nested
    under error/detail/response (API and stream errors). Never the human text."""
    for _ in range(5):
        if isinstance(body, str):
            return body if re.match(r"^[A-Za-z0-9_.:-]{1,100}$", body) else ""
        if not isinstance(body, dict):
            return ""
        if isinstance(body.get("code"), str) and body["code"]:
            return body["code"]
        if isinstance(body.get("error"), str):
            return body["error"]
        body = body.get("error") or body.get("detail") or body.get("response")
    return ""


def _norm(code: str) -> str:
    return re.sub(r"^subscription_sharing_v2_", "subscription_sharing_", code or "")


def _body_code(r: requests.Response) -> str:
    try:
        return _norm(_code_of(r.json()))
    except ValueError:
        return ""


def _message(code: str, status: int = 0, signing_in: bool = False) -> str:
    """What went wrong, in plain words (never the server's own text, which could echo what was sent)."""
    code = _norm(code)
    refused_at_signin = signing_in and (code in ("invalid_grant", "invalid_request") or (status == 400 and not code))
    if code == "subscription_sharing_user_not_eligible" or refused_at_signin:
        return ("This ChatGPT account or workspace can't share its plan with Lumen. (Free ChatGPT accounts can't, and "
                "some workspaces and countries can't either.) Groq is a free alternative.")
    if code in ("3p_delegated_access_policy_denied", "subscription_sharing_client_not_enabled"):
        return "Your ChatGPT workspace hasn't allowed Lumen. Ask your admin, or use Groq (free) for now."
    if code in _LIMIT:
        return ("You've used what your ChatGPT plan lets Lumen use for now. You can see it, and change the limit "
                "for Lumen, under Usage in ChatGPT's settings.")
    if code in _RETRYABLE or status >= 500:
        return "ChatGPT is busy right now. Try again in a minute."
    if code == "model_not_found":
        return "That ChatGPT model isn't available on your plan. Pick another model in Profile."
    if code == "unsupported_country_region_territory":
        return "ChatGPT plans can't be used in other apps in your country yet."
    if code == "access_denied":
        return ""
    if code in _DEAD_REFRESH or code == "invalid_client":
        return "Your ChatGPT sign-in needs renewing. Sign in again in Profile, under my AI."
    if code in ("chatpass_v2_scope_not_authorized", "chatpass_v2_invalid_authorization_context", "subscription_sharing_invalid_user"):
        return "ChatGPT didn't accept Lumen's permissions for this account. Sign in again and allow plan use."
    if code in ("subscription_sharing_unsupported_capability", "subscription_sharing_route_not_supported"):
        return "ChatGPT plans can't do that kind of request from Lumen."
    if status == 429:
        return "ChatGPT is getting too many requests. Wait a moment and try again."
    if status in (401, 403):
        return "ChatGPT didn't accept that request. Check your plan, or pick another service."
    return f"ChatGPT couldn't answer ({code or status or 'no reply'})."


def _error(code: str, status: int = 0, signing_in: bool = False) -> SiwcError:
    code = _norm(code)
    busy = code in _LIMIT or code in _RETRYABLE or status == 429 or status >= 500
    return SiwcError(_message(code, status, signing_in), code or str(status), busy=busy,
                     reauth=code in _DEAD_REFRESH or code == "invalid_client", status=status)


# ====================================================================== tokens
def _when(v) -> float:
    """earliest_refresh_at: epoch seconds or an ISO time."""
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str) and v:
        try:
            return datetime.fromisoformat(v.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return 0.0
    return 0.0


def _token_request(form: dict) -> dict:
    doc = _discovery()
    r = _http.post(doc["token_endpoint"], data=form, timeout=(6, 30), allow_redirects=False,
                   headers={"accept": "application/json"})
    if not r.ok:
        raise _error(_body_code(r), r.status_code, signing_in=form.get("grant_type") == "authorization_code")
    try:
        data = r.json()
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise SiwcError("ChatGPT sent an unexpected answer. Please sign in again.", "invalid_token_response")
    return data


def _tokens(data: dict, scopes: list[str], refreshing: bool) -> dict:
    """The token fields, checked. On sign-in they're needed only when a token scope was granted;
    a refresh must always return a new access token and a new (rotated) refresh token."""
    need = refreshing or "offline_access" in scopes or PLAN_SCOPE in scopes or bool(data.get("access_token"))
    if not need:
        return {}
    access, kind, life, refresh = data.get("access_token"), data.get("token_type"), data.get("expires_in"), data.get("refresh_token")
    if (not isinstance(access, str) or not access or str(kind).lower() != "bearer" or not isinstance(life, (int, float))
            or life <= 0 or ((refreshing or "offline_access" in scopes) and (not isinstance(refresh, str) or not refresh))):
        raise SiwcError("ChatGPT didn't send complete sign-in details. Please sign in again.", "invalid_token_response")
    out = {"access_token": access, "expires_at": time.time() + float(life), "earliest_refresh_at": _when(data.get("earliest_refresh_at"))}
    if isinstance(refresh, str) and refresh:
        out["refresh_token"] = refresh
    return out


_lock = threading.RLock()   # one renewal at a time: refresh tokens rotate, a second use would be "reused"


def _forget_registration(d: dict) -> None:
    for k in ("client_id", "subject", "access_token", "refresh_token", "expires_at", "earliest_refresh_at", "scopes"):
        d.pop(k, None)
    d["status"] = "reauth"


def access_token(force: bool = False) -> str:
    """A current access token, renewed when it has under a minute left (or when `force`d after a
    401). Background threads only."""
    with _lock:
        d = _load()   # read inside the lock: another thread may have just renewed it
        if not d.get("refresh_token") or d.get("status") in ("reauth", "signed_out"):
            raise SiwcError("Sign in with ChatGPT in Profile, under my AI.", "signed_out", reauth=True)
        if PLAN_SCOPE not in (d.get("scopes") or []):
            raise SiwcError("ChatGPT hasn't allowed Lumen to use your plan. Choose “Allow plan use” in Profile.", "plan_off")
        now = time.time()
        left = float(d.get("expires_at", 0)) - now
        if d.get("access_token") and left > MARGIN and not force:
            return d["access_token"]
        if now < float(d.get("earliest_refresh_at") or 0):   # too early to renew
            if d.get("access_token") and left > 0:
                return d["access_token"]
            raise SiwcError("ChatGPT is busy right now. Try again in a moment.", "refresh_not_ready", busy=True)
        try:
            data = _token_request({"grant_type": "refresh_token", "client_id": d["client_id"],
                                   "refresh_token": d["refresh_token"], "resource": RESOURCE})
        except requests.RequestException as e:   # offline or a blocked network: keep everything as it is
            from .gemini import net_error

            raise SiwcError(net_error(e, "ChatGPT"), "network", busy=True) from e
        except SiwcError as e:
            if e.code == "invalid_client":   # Lumen's registration was removed: start over next sign-in
                _forget_registration(d)
                _save(d)
            elif e.reauth:
                d["status"] = "reauth"
                d.pop("access_token", None)
                _save(d)
            raise
        scope = data.get("scope")
        scopes = scope.split() if isinstance(scope, str) else list(d.get("scopes") or [])
        fields = _tokens(data, scopes, refreshing=True)
        if isinstance(data.get("id_token"), str) and data["id_token"]:
            claims = _check_id_token(data["id_token"], d["client_id"], None)
            if claims["sub"] != d.get("subject"):
                raise SiwcError("ChatGPT renewed a different account. Please sign in again.", "account_mismatch", reauth=True)
        d.update(fields)
        d.update(scopes=scopes, status="connected")
        _save(d)   # the old refresh token is spent: keep the new one before anything else can fail
        return d["access_token"]


# ====================================================================== signing in and out
_flow: dict = {"lb": None, "seq": 0}


def sign_in(done: Callable[[bool, str], None], reconsent: bool = False, new_account: bool = False,
            on_url: Callable[[str], None] | None = None) -> None:
    """Open the browser to sign in; done(ok, message) on the main thread when it's over (a cancelled
    or declined sign-in calls done(False, "")).
    reconsent: ask ChatGPT again whether Lumen may use the plan (after it was declined).
    new_account: sign in with a different ChatGPT account (a fresh registration replaces the old one
    only once it works)."""
    from . import signin

    cancel()
    _flow["seq"] += 1
    seq = _flow["seq"]
    state, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    verifier, challenge = signin.pkce()

    def current() -> bool:
        return _flow["seq"] == seq

    def net(e: Exception) -> str:
        from .gemini import net_error

        return net_error(e, "ChatGPT")

    def prepared(fut) -> None:   # main thread: discovery is done; listen and open the browser
        if not current():
            return
        try:
            doc, saved, host = fut.result()
        except SiwcError as e:
            return done(False, str(e))
        except requests.RequestException as e:
            return done(False, net(e))
        lb = signin.Loopback(CALLBACK_PATH, state=state)
        try:
            redirect = lb.start()
        except OSError:
            return done(False, "Couldn't start signing in on this computer. Try again in a moment.")
        _flow["lb"] = lb
        known = "" if new_account else (saved.get("client_id") or "")
        params = {"client_id": known or "dynamic_agent_client", "response_type": "code", "redirect_uri": redirect,
                  "scope": SCOPES, "resource": RESOURCE, "state": state, "nonce": nonce,
                  "code_challenge_method": "S256", "code_challenge": challenge, "ext_agent_host_id": host}
        if not known:
            params["agent_name_hint"] = APP_NAME   # registers under Lumen's own name
        if saved.get("email") and not new_account:
            params["login_hint"] = saved["email"]
        if reconsent:
            params["prompt"] = "consent"
        lb.wait(lambda q, err: came_back(q, err, redirect, known))
        url = doc["authorization_endpoint"]
        url += ("&" if "?" in url else "?") + urlencode(params)
        if on_url:
            on_url(url)   # "Didn't open? Copy the link"
        signin.open_browser(url)

    def came_back(q: dict | None, err: str | None, redirect: str, known: str) -> None:
        if not current():
            return
        _flow["lb"] = None
        if err == "cancelled":
            return done(False, "")
        if err == "timeout":
            return done(False, "Sign-in timed out. Start again when you're ready.")
        q = q or {}
        if q.get("error"):
            code = _norm(q.get("error", ""))
            if code == "invalid_client" and known:   # the registration was removed in ChatGPT: start over
                def forget() -> None:
                    with _lock:
                        d = _load()
                        _forget_registration(d)
                        _save(d)

                mw.taskman.run_in_background(forget, lambda _f: done(False, "Lumen's ChatGPT connection was reset. Sign in once more."),
                                             uses_collection=False)
                return
            return done(False, _message(code, 400, signing_in=True))
        code, returned = q.get("code", ""), q.get("client_id")
        if known:   # a re-sign-in may leave the client id out; a different one is never accepted
            client_id = returned or known
            bad = bool(returned) and returned != known
        else:       # a first registration must hand back the newly issued id
            client_id = returned or ""
            bad = client_id == "dynamic_agent_client"
        if not code or bad or not _CLIENT_ID.match(client_id or ""):
            return done(False, "ChatGPT didn't finish setting up Lumen. Please try signing in again.")

        def exchange() -> dict:
            if not known and not new_account:
                # keep the issued registration first: if the code exchange fails, the next try reuses it
                with _lock:
                    keep = _load()
                    keep["client_id"] = client_id
                    _save(keep)
            data = _token_request({"grant_type": "authorization_code", "client_id": client_id, "code": code,
                                   "code_verifier": verifier, "redirect_uri": redirect, "resource": RESOURCE})
            if not isinstance(data.get("id_token"), str):
                raise SiwcError("ChatGPT didn't confirm who signed in. Please try again.", "invalid_id_token")
            claims = _check_id_token(data["id_token"], client_id, nonce)
            if not isinstance(data.get("scope"), str):
                raise SiwcError("ChatGPT didn't confirm Lumen's permissions. Please sign in again.", "invalid_token_response")
            scopes = data["scope"].split()
            fields = _tokens(data, scopes, refreshing=False)
            with _lock:
                d = _load()
                if not new_account and d.get("subject") and d["subject"] != claims["sub"]:
                    raise SiwcError("That's a different ChatGPT account from before. Choose “Use a different account” to switch.",
                                    "account_mismatch")
                if new_account:
                    d = {}
                for k in ("access_token", "refresh_token", "expires_at", "earliest_refresh_at"):
                    d.pop(k, None)
                d.update(fields)
                d.update(client_id=client_id, subject=claims["sub"], email=str(claims.get("email") or ""),
                         name=str(claims.get("name") or ""), scopes=scopes, status="connected")
                _save(d)
            return d

        def finished(fut) -> None:
            if not current():
                return
            try:
                d = fut.result()
            except SiwcError as e:
                return done(False, str(e))
            except requests.RequestException as e:
                return done(False, net(e))
            _models.clear()
            who = d.get("email") or d.get("name") or "your ChatGPT account"
            if PLAN_SCOPE not in d.get("scopes", []):
                return done(True, f"Signed in as {who}, but ChatGPT didn't allow Lumen to use your plan. Choose “Allow plan use”.")
            done(True, f"Signed in as {who}")

        mw.taskman.run_in_background(exchange, finished, uses_collection=False)

    def prepare():
        return _discovery(), _load(), _host_id()

    mw.taskman.run_in_background(prepare, prepared, uses_collection=False)


def cancel() -> None:
    lb = _flow.get("lb")
    _flow["seq"] += 1   # anything still on its way back belongs to a sign-in nobody is waiting for
    if lb:
        _flow["lb"] = None
        lb.cancel()


def sign_out(done: Callable[[str], None] | None = None) -> None:
    """Forget the tokens on this computer and ask OpenAI to end the session. The registration,
    account and email stay (signing in again is one click). All of it off the main thread: a
    renewal in progress holds the lock for a moment."""
    _models.clear()

    def revoke() -> bool:
        with _lock:
            d = _load()
            token, client_id = d.get("refresh_token"), d.get("client_id")
            for k in ("access_token", "refresh_token", "expires_at", "earliest_refresh_at", "scopes"):
                d.pop(k, None)
            d["status"] = "signed_out"
            _save(d)
        if not token or not client_id:
            return True
        for attempt in range(2):
            try:
                url = _discovery().get("revocation_endpoint")
                if not url:
                    return False
                r = _http.post(url, data={"token": token, "token_type_hint": "refresh_token", "client_id": client_id},
                               timeout=(6, 10), allow_redirects=False)
                if r.status_code == 200:
                    return True
                if r.status_code < 500:
                    return False
            except Exception:  # noqa: BLE001
                pass
            if attempt == 0:
                time.sleep(0.3)
        return False

    def finished(fut) -> None:
        if done:
            try:
                ok = fut.result()
            except Exception:  # noqa: BLE001
                ok = False
            done("Signed out." if ok else "Signed out on this computer. To be sure, also disconnect Lumen in ChatGPT's settings.")

    mw.taskman.run_in_background(revoke, finished, uses_collection=False)


# ====================================================================== authorised calls
def _send(method: str, path: str, **kw) -> requests.Response:
    """GET/POST with the user's token; a 401 renews the token once and tries again (an access
    token can end early without the sign-in being gone)."""
    base_headers = dict(kw.pop("headers", {}) or {})
    r = None
    for attempt in range(2):
        headers = dict(base_headers, authorization=f"Bearer {access_token(force=attempt > 0)}")
        try:
            r = _http.request(method, f"{_api()}{path}", headers=headers, allow_redirects=False, **kw)
        except requests.RequestException as e:
            from .gemini import net_error

            raise SiwcError(net_error(e, "ChatGPT"), "network", busy=True) from e
        if r.status_code != 401 or attempt == 1 or _body_code(r) in _NO_RETRY:
            return r
        r.close()
    return r


# ====================================================================== models
_models: dict = {}


def models() -> list[dict]:
    """[{slug, name, efforts}] your plan offers to apps, in OpenAI's order. Background threads only."""
    if "list" in _models:
        return _models["list"]
    r = _send("GET", "/models", headers={"accept": "application/json"}, timeout=(6, 15))
    if not r.ok:
        raise _error(_body_code(r), r.status_code)
    try:
        body = r.json()
    except ValueError:
        body = {}
    out = []
    for m in (body.get("models") if isinstance(body, dict) else None) or []:
        if not isinstance(m, dict) or m.get("visibility", "list") != "list" or m.get("supported_in_api") is False:
            continue
        slug = m.get("slug")
        if not isinstance(slug, str) or not slug.strip() or len(slug) > 200:
            continue
        efforts = [str(x.get("effort") if isinstance(x, dict) else x) for x in (m.get("supported_reasoning_levels") or [])]
        out.append({"slug": slug, "name": str(m.get("display_name") or slug)[:200], "efforts": [e for e in efforts if e]})
    _models["list"] = out
    return out


def model_names() -> dict:
    """{"auto": name, "fast": name} for Profile's model control, once the list is known (no network)."""
    if not _models.get("list"):
        return {}
    out = {}
    for c in ("auto", "fast"):
        try:
            out[c] = pick_model(c)["name"]
        except SiwcError:
            pass
    return out


def pick_model(choice: str) -> dict:
    listed = models()
    if not listed:
        raise SiwcError("Your ChatGPT plan didn't list any models Lumen can use.", "no_models")
    if choice == "fast":   # a smaller family (Luna, mini), never a "-fast" serving twin
        for m in listed:
            if re.search(r"luna|mini", m["slug"], re.I) and not m["slug"].endswith("-fast"):
                return m
    return next((m for m in listed if not m["slug"].endswith("-fast")), listed[0])


_ORDER = ["none", "minimal", "low", "medium", "high", "xhigh"]


def effort_for(model: dict) -> str | None:
    """'low' when the model offers it (quick, chat-style), else its lightest level; None when it lists none."""
    efforts = model.get("efforts") or []
    if not efforts:
        return None
    if "low" in efforts:
        return "low"
    return sorted(efforts, key=lambda e: _ORDER.index(e) if e in _ORDER else 99)[0]


# ====================================================================== the Responses API
_dropped: dict = {}   # model -> optional fields this route refused (left out from then on)
_OPTIONAL = ("include", "reasoning", "prompt_cache_key")


def respond(body: dict) -> tuple[list[dict], str]:
    """POST /responses (streamed); returns (output items, model that answered). Background threads only.
    Raises SiwcError; code "replay_failed" means the replayed reasoning was refused (send the history
    without it)."""
    model = str(body.get("model") or "")
    retried_busy = False
    for _attempt in range(len(_OPTIONAL) + 2):
        drop = _dropped.setdefault(model, set())
        send = {k: v for k, v in body.items() if k not in drop}
        raw = json.dumps(send, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        if len(raw) > 950_000:
            raise SiwcError("That conversation got too long for ChatGPT. Start a new chat with Pip.", "too_large")
        r = _send("POST", "/responses", data=raw, stream=True, timeout=(6, 120),
                  headers={"content-type": "application/json", "accept": "text/event-stream"})
        try:
            if r.status_code in (400, 404):
                field, replay = _refusal(r)
                if replay:
                    raise SiwcError("ChatGPT couldn't use the earlier steps' reasoning.", "replay_failed", status=r.status_code)
                if field and field not in drop and field in send:
                    drop.add(field)
                    continue
            if not r.ok:
                raise _error(_body_code(r), r.status_code)
            kind = (r.headers.get("content-type") or "").split(";")[0].strip().lower()
            if kind and kind != "text/event-stream":
                raise SiwcError("ChatGPT didn't answer the way Lumen expected. Try again.", "invalid_stream", busy=True)
            try:
                return _read_stream(r, model)
            except SiwcError as e:
                if e.code in _RETRYABLE and not retried_busy:   # a passing hiccup mid-answer: once more
                    retried_busy = True
                    time.sleep(0.6)
                    continue
                raise
        finally:
            r.close()
    raise SiwcError("ChatGPT couldn't take Pip's request.", "invalid_request")


def _refusal(r: requests.Response) -> tuple[str | None, bool]:
    """(optional field the route refused, whether replayed reasoning was refused)."""
    try:
        body = r.json()
    except ValueError:
        return None, False
    err = body.get("error") if isinstance(body, dict) else None
    err = err if isinstance(err, dict) else {}
    where = f"{err.get('param') or ''} {err.get('message') or ''} {err.get('code') or ''}".lower()
    if "invalid_encrypted_content" in where or ("not found" in where and ("rs_" in where or "item" in where)) or "store" in where:
        return None, True
    for f in _OPTIONAL:
        if f in where or (f == "include" and "encrypted_content" in where) or (f == "reasoning" and "effort" in where):
            return f, False
    return None, False


def _events(r: requests.Response):
    """Server-sent events, read as bytes and split only on newlines (a JSON string may hold
    U+2028, which str.splitlines would cut); multi-line data fields are joined."""
    buf, data = b"", []
    for chunk in r.iter_content(chunk_size=None):
        if not chunk:
            continue
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            line = line.rstrip(b"\r")
            if not line:
                if data:
                    yield b"\n".join(data).decode("utf-8", "replace")
                    data = []
                continue
            if line.startswith(b"data:"):
                data.append(line[5:].lstrip(b" "))
    if buf.startswith(b"data:"):
        data.append(buf[5:].lstrip(b" ").rstrip(b"\r"))
    if data:
        yield b"\n".join(data).decode("utf-8", "replace")


def _read_stream(r: requests.Response, model: str) -> tuple[list[dict], str]:
    items: dict[int, dict] = {}
    text: list[str] = []
    completed, final = False, None
    for payload in _events(r):
        if payload == "[DONE]":
            break
        try:
            ev = json.loads(payload)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        kind = ev.get("type")
        if kind == "response.output_item.done" and isinstance(ev.get("item"), dict):
            idx = ev.get("output_index")
            items[int(idx) if isinstance(idx, int) else len(items)] = ev["item"]
        elif kind == "response.output_text.delta" and isinstance(ev.get("delta"), str):
            text.append(ev["delta"])
        elif kind == "response.completed":
            completed, final = True, ev.get("response") if isinstance(ev.get("response"), dict) else {}
            break
        elif kind in ("response.failed", "error"):
            raise _error(_code_of(ev.get("response") if kind == "response.failed" else ev))
        elif kind == "response.incomplete":
            raise SiwcError("ChatGPT stopped before finishing. Try again.", "response_incomplete", busy=True)
    if not completed:
        raise SiwcError("The answer from ChatGPT was cut off. Try again.", "stream_interrupted", busy=True)
    # the items as they arrived; the final response's own list when the stream didn't carry them
    output = [items[i] for i in sorted(items)] or [o for o in (final or {}).get("output") or [] if isinstance(o, dict)]
    if text and not any(o.get("type") == "message" for o in output):
        output.append({"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "".join(text)}]})
    return output, str((final or {}).get("model") or model)


def bare_name(name: str, namespace: str | None = None) -> str:
    """The tool name Pip registered, from a call ChatGPT sent back. ChatGPT normally reports the namespace in its
    own field, but a model may also write it in front of the name ("lumen.find_cards", "lumen__find_cards")."""
    name = name or ""
    for prefix in sorted({p for p in (namespace, NAMESPACE) if p}, key=len, reverse=True):
        m = _NS_JOIN.match(name[len(prefix):]) if name.startswith(prefix) else None
        if m:
            return m.group(1)
    return name


_NS_JOIN = re.compile(r"^(?:\.|__|/|:)(.+)$")   # how a namespace may be glued on: "ns.tool", "ns__tool", "ns/tool", "ns:tool"
