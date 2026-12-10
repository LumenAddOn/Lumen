"""Build dist/lumen.ankiaddon (and its .sha256) from this repository.

    python3 tools/build.py                      build
    python3 tools/build.py --check              run every check below and write nothing
    python3 tools/build.py --check-tag v1.2.0   for a release: manifest.json's version matches the tag, and
                                                updater.py names the repository (the one it runs in, on GitHub)

Only the add-on itself goes in: the Python files at the top level, manifest.json, config.json/config.md,
LICENSE and web/ (including web/phone/, the page the Phone remote serves to your phone). Never your settings
(meta.json), your keys, backgrounds or remembered phones (user_files/), the website, tests or tools.

The build stops if anything private would ship, a file Lumen needs is missing, an import names something that
isn't there, a packaged text file has an em or en dash, pyflakes finds a problem (when it's installed), or the
code uses syntax, library names or library calls newer than Python 3.9 that it knows of (Anki 23.10.1 to 24.11
run 3.9; CI also runs the tests on a real 3.9). It warns, loudly, when updater.py names no repository: copies
built that way can't find a newer version.

A build replaces only dist/lumen.ankiaddon and its .sha256, and dist/lumen-for-claude.mcpb: Lumen's Claude
extension, for the release page (the same file Profile's Add to Claude opens; no secret in it, so an
organisation's admin can add it for everyone). The old files are removed first, so a refused build leaves no
stale package to share by mistake. Everything else in dist/ is left alone.
"""

from __future__ import annotations

import ast
import hashlib
import io
import json
import os
import re
import sys
import tokenize
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
OUT = os.path.join(DIST, "lumen.ankiaddon")
EXT_NAME = "lumen-for-claude.mcpb"


def ext_out() -> str:
    return os.path.join(DIST, EXT_NAME)
TOP_FILES = ("manifest.json", "config.json", "config.md", "LICENSE", "THIRD_PARTY_NOTICES.md")
NEEDED = ("__init__.py", "manifest.json", "config.json", "config.md", "brain.py", "vault.py", "updater.py", "web/lumen.js", "web/bg/pines.jpg",
          "mcp_proto.py", "mcp_tools.py", "mcp_setup.py", "mcp_server.py", "mcp_ask.py", "intent.py",
          "qr.py", "phone_proto.py", "phone_net.py", "phone_server.py", "phone_dialog.py", "web/phone/index.html", "web/phone/phone.js",
          "web/phone/phone.css", "web/phone/manifest.webmanifest", "web/phone/icon-180.png", "web/phone/icon-512.png",
          "web/phonedlg.js", "web/phonedlg.css", "web/phonepill.js",
          "remote_actions.py", "remote_keys.py", "remote_input.py", "web/remote.js", "web/padread.js", "web/remote_setup.js", "web/mcpb/index.js", "web/remote_setup.css",
          "remote_chooser.py", "remote_window.py", "focus.py", "web/remotewin.js", "web/remotewin.css",
          "party_engine.py", "party_proto.py", "party_cards.py", "party_server.py", "party_host.py", "party_games.py", "party_answers.py",
          "web/partyhost.js", "web/partyhost.css", "web/party/index.html", "web/party/party.js", "web/party/party.css", "web/party/arcade.js",
          "web/data/words.txt")
NEVER_SHIP = ("mcp.json",)   # Connect AI apps' store (the key)
SKIP_PARTS = {"__pycache__", ".git", ".github", "dist", "docs", "tools", "tests", "user_files", "node_modules"}
SKIP_SUFFIX = (".pyc", ".pyo", ".log", ".jsonl", ".DS_Store", ".ankiaddon", ".zip", ".orig", ".rej", ".swp")
TEXT_SUFFIX = (".py", ".js", ".mjs", ".cjs", ".css", ".html", ".htm", ".md", ".json", ".txt", ".webmanifest", ".svg", ".xml")
DASHES = {chr(0x2013): "en dash", chr(0x2014): "em dash"}   # (written as code: this file keeps the rule too)


def manifest() -> dict:
    with open(os.path.join(ROOT, "manifest.json"), encoding="utf-8") as f:
        return json.load(f)


def vtuple(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:4])


def files() -> list[str]:
    out = [n for n in os.listdir(ROOT) if n.endswith(".py") and os.path.isfile(os.path.join(ROOT, n))]
    out += [n for n in TOP_FILES if os.path.isfile(os.path.join(ROOT, n))]
    for folder in ("web",):
        for base, dirs, names in os.walk(os.path.join(ROOT, folder)):
            dirs[:] = [d for d in dirs if d not in SKIP_PARTS and not d.startswith(".")]
            for n in names:
                if n.startswith(".") or n.endswith(SKIP_SUFFIX):
                    continue
                out.append(os.path.relpath(os.path.join(base, n), ROOT).replace(os.sep, "/"))
    return sorted(set(out))


def _read(n: str) -> str:
    with open(os.path.join(ROOT, n), encoding="utf-8", errors="replace") as f:
        return f.read()


def problems(names: list[str]) -> list[str]:
    bad = []
    for n in NEEDED:
        if n not in names:
            bad.append(f"missing: {n}")
    for n in names:
        if n == "meta.json" or n.startswith("user_files/") or set(n.split("/")) & SKIP_PARTS:
            bad.append(f"must not ship: {n}")
    with open(os.path.join(ROOT, "config.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    for k, v in cfg.items():
        if ("key" in k.lower() or k in ("gemini_base",)) and v:
            bad.append(f"config.json: {k} must be empty in a release")
    if cfg.get("brain"):
        bad.append("config.json: the \"brain\" setting must be empty in a release (no AI service is chosen until one works)")
    rm, ph = cfg.get("remote") or {}, cfg.get("phone") or {}
    if any(rm.get(k) for k in ("enabled", "preset", "gamepad", "wheel", "finale_games", "bindings")):
        bad.append("config.json: \"remote\" must ship switched off, with no preset and no buttons")
    if ph.get("iface") or ph.get("port") or ph.get("show_card") or ph.get("firewall_told"):
        bad.append("config.json: \"phone\" must ship with no network, no port, show_card off and firewall_told off")
    pt = cfg.get("party") or {}
    if pt.get("iface") or pt.get("port") or pt.get("firewall_told") or pt.get("last_deck"):
        bad.append("config.json: \"party\" must ship with no network, no port, no deck and firewall_told off")
    for n in names:
        if n.split("/")[-1] in NEVER_SHIP:
            bad.append(f"must not ship: {n} (Connect AI apps' key)")
        if n.endswith(".py"):
            src = _read(n)
            for leak in ("print(token", "print(key", "print(access", "print(refresh", "console.log(token", "console.error(token",
                         "print(secret", "print(sid", "print(code", "_log(secret", "_log(sid", "_log(code"):
                if leak in src:
                    bad.append(f"{n}: debug print of a secret ({leak})")
            if re.search(r"\b(sk-[A-Za-z0-9_-]{20,}|gsk_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,}|sk-ant-[A-Za-z0-9_-]{20,})", src):
                bad.append(f"{n}: looks like it contains a real API key")
            bad += py39(n, src)
        if n.startswith(("web/phone/", "web/phonedlg", "web/phonepill")) and n.endswith(".js"):
            if re.search(r"\bconsole\.(log|error|warn|info|debug)\(", _read(n)):
                bad.append(f"{n}: the phone remote never logs (it handles the pairing code and session keys)")
    bad += dashes(names)
    bad += imports({n[:-3]: _read(n) for n in names if n.endswith(".py") and "/" not in n})
    m = manifest()
    if m.get("package") != "lumen" or not m.get("human_version"):
        bad.append("manifest.json needs package \"lumen\" and a human_version")
    return bad


# ------------------------------------------------------------------ house rule: no em or en dashes
def dashes(names: list[str]) -> list[str]:
    """Every packaged text file, code and copy alike (an escape such as \\u2014 in code that reads dashes is fine)."""
    bad = []
    for n in names:
        if not (n.endswith(TEXT_SUFFIX) or "." not in n.split("/")[-1]):
            continue
        hits = [f"{i} ({DASHES[ch]})" for i, line in enumerate(_read(n).splitlines(), 1) for ch in DASHES if ch in line]
        if hits:
            bad.append(f"{n}: dash on line {', '.join(hits[:5])}" + (f" and {len(hits) - 5} more" if len(hits) > 5 else ""))
    return bad


# ------------------------------------------------------------------ Python 3.9 (Anki 23.10.1 to 24.11)
_TYPES = {"int", "str", "float", "bool", "bytes", "bytearray", "complex", "dict", "list", "tuple", "set", "frozenset", "type",
          "object", "Any", "Callable", "Iterable", "Iterator", "Sequence", "Mapping", "List", "Dict", "Tuple", "Set", "Optional"}
_NEWER_ATTRS = {("typing", "TypeAlias"): "3.10", ("typing", "ParamSpec"): "3.10", ("typing", "Concatenate"): "3.10",
                ("typing", "TypeGuard"): "3.10", ("typing", "Self"): "3.11", ("typing", "Never"): "3.11",
                ("typing", "LiteralString"): "3.11", ("typing", "assert_never"): "3.11", ("typing", "reveal_type"): "3.11",
                ("typing", "Required"): "3.11", ("typing", "NotRequired"): "3.11", ("typing", "override"): "3.12",
                ("itertools", "pairwise"): "3.10", ("itertools", "batched"): "3.12", ("enum", "StrEnum"): "3.11",
                ("datetime", "UTC"): "3.11", ("asyncio", "TaskGroup"): "3.11", ("asyncio", "timeout"): "3.11",
                ("contextlib", "chdir"): "3.11", ("contextlib", "aclosing"): "3.10", ("hashlib", "file_digest"): "3.11"}
_NEWER_MODULES = {"tomllib": "3.11"}
_NEWER_BUILTINS = {"aiter": "3.10", "anext": "3.10", "EncodingWarning": "3.10", "ExceptionGroup": "3.11", "BaseExceptionGroup": "3.11"}
# calls whose older form needs more arguments: the arguments Python 3.9 requires, by name, in order
_FULL_ARGS = {("traceback", "format_exception"): ("etype", "value", "tb"), ("traceback", "print_exception"): ("etype", "value", "tb"),
              ("traceback", "format_exception_only"): ("etype", "value")}
_BISECT = {"bisect", "bisect_left", "bisect_right", "insort", "insort_left", "insort_right"}
_RE_FLAGS_AT = {"compile": 1, "match": 2, "search": 2, "fullmatch": 2, "findall": 2, "finditer": 2, "split": 3, "sub": 4, "subn": 4}


def py39(name: str, src: str) -> list[str]:
    """What Python 3.9 can't run: newer syntax, `X | None` evaluated at runtime, newer library names, and the
    library calls known to need more on 3.9 (to_bytes without a byteorder, one-argument format_exception,
    bisect's key=, possessive quantifiers and atomic groups in a regex). Best effort without a 3.9 interpreter;
    CI also compiles everything and runs the tests on a real 3.9."""
    try:
        compile(src, name, "exec", dont_inherit=True)
        tree = ast.parse(src, filename=name, feature_version=(3, 9))
    except SyntaxError as e:
        return [f"{name}:{e.lineno}: {e.msg}"]
    out = [f"{name}:{line}: {why}" for line, why in _fstrings(src)]
    future = any(isinstance(n, ast.ImportFrom) and n.module == "__future__" and any(a.name == "annotations" for a in n.names)
                 for n in tree.body)
    # annotations Python 3.9 never evaluates: all of them with `from __future__ import annotations`, otherwise only
    # local variables' (inside a function)
    quiet = set()
    for fn in ast.walk(tree):
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if future:
                a = fn.args
                quiet.update(id(x.annotation) for x in a.posonlyargs + a.args + a.kwonlyargs + [a.vararg, a.kwarg] if x and x.annotation)
                if fn.returns:
                    quiet.add(id(fn.returns))
            quiet.update(id(s.annotation) for s in ast.walk(fn) if isinstance(s, ast.AnnAssign))
        elif future and isinstance(fn, ast.AnnAssign):
            quiet.add(id(fn.annotation))
    skip = {id(n) for q in ast.walk(tree) if id(q) in quiet for n in ast.walk(q)}

    def typeish(n) -> bool:
        if isinstance(n, ast.Constant) and n.value is None or isinstance(n, ast.Name) and n.id in _TYPES:
            return True
        if isinstance(n, ast.Subscript):
            return typeish(n.value)
        return isinstance(n, ast.BinOp) and isinstance(n.op, ast.BitOr) and (typeish(n.left) or typeish(n.right))

    bound = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load)}
    bound |= {(a.asname or a.name).split(".")[0] for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    bound |= {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    lib = _lib_names(tree)
    for n in ast.walk(tree):
        why = ""
        if id(n) in skip:
            continue
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.BitOr) and (typeish(n.left) or typeish(n.right)):
            why = "`X | Y` type union evaluated at runtime (3.10); use Optional/Union or `from __future__ import annotations`"
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            kw = {k.arg for k in n.keywords}
            if n.func.id in ("isinstance", "issubclass") and len(n.args) > 1 and isinstance(n.args[1], ast.BinOp):
                why = f"{n.func.id}() with an `X | Y` union (3.10); pass a tuple"
            elif n.func.id == "zip" and "strict" in kw:
                why = "zip(strict=...) (3.10)"
            elif n.func.id == "dataclass" and kw & {"slots", "kw_only", "match_args"}:
                why = "dataclass(slots/kw_only/match_args) (3.10)"
        elif isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and (n.value.id, n.attr) in _NEWER_ATTRS:
            why = f"{n.value.id}.{n.attr} ({_NEWER_ATTRS[(n.value.id, n.attr)]})"
        elif isinstance(n, ast.Attribute) and n.attr == "bit_count":
            why = "int.bit_count() (3.10)"
        elif isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Tuple) and any(isinstance(e, ast.Starred) for e in n.slice.elts):
            why = "a[*b] (3.11)"
        elif isinstance(n, ast.ImportFrom) and n.module:
            late = [f"{n.module}.{a.name} ({_NEWER_ATTRS[(n.module, a.name)]})" for a in n.names if (n.module, a.name) in _NEWER_ATTRS]
            late += [f"{n.module} ({_NEWER_MODULES[n.module]})"] if n.module in _NEWER_MODULES else []
            why = ", ".join(late)
        elif isinstance(n, ast.Import):
            why = ", ".join(f"{a.name} ({_NEWER_MODULES[a.name]})" for a in n.names if a.name in _NEWER_MODULES)
        elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in _NEWER_BUILTINS and n.id not in bound:
            why = f"{n.id} ({_NEWER_BUILTINS[n.id]})"
        if not why and isinstance(n, ast.Call):
            why = _call39(n, lib)
        if why:
            out.append(f"{name}:{n.lineno}: needs a Python newer than 3.9: {why}")
    return sorted(set(out), key=lambda s: int(s.split(":")[1]))


def _lib_names(tree) -> dict:
    """What the re, traceback and bisect modules and their functions are called in this file: {name: "re"} for
    `import re` (or `import re as r`), {name: "traceback.format_exception"} for `from traceback import ...`."""
    out = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out.update({a.asname or a.name: a.name for a in n.names if a.name in ("re", "traceback", "bisect")})
        elif isinstance(n, ast.ImportFrom) and n.module in ("re", "traceback", "bisect") and not n.level:
            out.update({a.asname or a.name: f"{n.module}.{a.name}" for a in n.names})
    return out


def _call39(n, lib: dict) -> str:
    """A library call that works on newer Pythons but raises on 3.9 (and nothing checks it before it runs)."""
    if any(isinstance(a, ast.Starred) for a in n.args) or any(k.arg is None for k in n.keywords):
        return ""   # (*args or **kw: can't tell)
    f, kw, npos = n.func, {k.arg for k in n.keywords}, len(n.args)
    if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in lib:
        full = f"{lib[f.value.id]}.{f.attr}"
    elif isinstance(f, ast.Name) and "." in lib.get(f.id, ""):
        full = lib[f.id]
    else:
        full = ""
    mod, _, fn = full.partition(".")
    if isinstance(f, ast.Attribute) and f.attr in ("to_bytes", "from_bytes") and not full:
        need = ("length", "byteorder") if f.attr == "to_bytes" else ("bytes", "byteorder")
        missing = [name for i, name in enumerate(need) if i >= npos and name not in kw]
        if missing:
            return f"{f.attr}() without {' or '.join(missing)} (3.11)"
    elif (mod, fn) in _FULL_ARGS:
        need = _FULL_ARGS[(mod, fn)]
        if any(i >= npos and name not in kw for i, name in enumerate(need)):
            return f"traceback.{fn}() with only the exception (3.10); pass {', '.join(need)}"
    elif mod == "bisect" and fn in _BISECT and "key" in kw:
        return f"bisect.{fn}(key=...) (3.10)"
    elif mod == "re" and fn in _RE_FLAGS_AT and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, (str, bytes)):
        at = _RE_FLAGS_AT[fn]
        flag = next((k.value for k in n.keywords if k.arg == "flags"), n.args[at] if len(n.args) > at else None)
        late = _regex39(n.args[0].value, _flags(flag))
        if late:
            return f"a regex with {late} (3.11)"
    return ""


def _flags(node) -> int:
    """re flags written as re.X, re.I | re.M and so on (0 when they can't be read off the code)."""
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and isinstance(getattr(re, node.attr, None), int):
        return int(getattr(re, node.attr))
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return _flags(node.left) | _flags(node.right)
    return 0


def _regex39(pattern, flags: int) -> str:
    """Possessive quantifiers (a*+) and atomic groups ((?>...)), which Python 3.9's re refuses."""
    try:
        from re import _constants as c, _parser as p   # (3.11 and newer: read the parsed pattern)
    except ImportError:
        import sre_parse   # (3.9, 3.10: these patterns don't compile at all)

        try:
            sre_parse.parse(pattern, flags)
        except Exception as e:  # noqa: BLE001
            msg, at = str(e), getattr(e, "pos", None) or 0
            if "multiple repeat" in msg and pattern[at:at + 1] in ("+", b"+"):   # (a** is wrong everywhere)
                return "a possessive quantifier"
            return "an atomic group" if "?>" in msg else ""
        return ""
    try:
        tree = p.parse(pattern, flags)
    except Exception:  # noqa: BLE001  (a pattern no Python compiles: not a 3.9 question)
        return ""
    found = []

    def walk(x) -> None:
        if isinstance(x, p.SubPattern):
            for op, av in x.data:
                if op is c.POSSESSIVE_REPEAT:
                    found.append("a possessive quantifier")
                elif op is c.ATOMIC_GROUP:
                    found.append("an atomic group")
                walk(av)
        elif isinstance(x, (list, tuple)):
            for y in x:
                walk(y)

    walk(tree)
    return found[0] if found else ""


def _fstrings(src: str) -> list:
    """Python 3.12 lets an f-string's {...} reuse its quotes and hold backslashes, comments and line breaks;
    3.9 can't read any of that. (Before 3.12 compile() already refuses it.)"""
    if not hasattr(tokenize, "FSTRING_START"):
        return []
    found, stack = [], []   # the quote of each f-string we're inside
    try:
        toks = list(tokenize.generate_tokens(io.StringIO(src).readline))
    except (tokenize.TokenError, SyntaxError):
        return []
    for tok in toks:
        kind, text, line = tok.type, tok.string, tok.start[0]
        if kind == tokenize.FSTRING_END:
            if stack:
                stack.pop()
            continue
        if stack:
            if kind in (tokenize.STRING, tokenize.FSTRING_START):
                body = text.lstrip("rRbBuUfF")
                q = body[:3] if body[:3] in ('"""', "'''") else body[:1]
                if any(q == outer or (len(outer) == 1 and outer in q) for outer in stack):
                    found.append((line, "an f-string reuses its own quotes inside {...} (3.12)"))
            if "\\" in text and (kind == tokenize.STRING or kind == tokenize.FSTRING_MIDDLE and len(stack) > 1):
                found.append((line, "a backslash inside an f-string's {...} (3.12)"))
            if kind == tokenize.COMMENT:
                found.append((line, "a comment inside an f-string's {...} (3.12)"))
            if kind == tokenize.NL and len(stack[-1]) == 1:
                found.append((line, "a line break inside a one-line f-string's {...} (3.12)"))
        if kind == tokenize.FSTRING_START:
            body = text.lstrip("rRbBuUfF")
            stack.append(body[:3] if body[:3] in ('"""', "'''") else body[:1])
    return found


# ------------------------------------------------------------------ imports between Lumen's own modules
def _top_names(tree) -> set:
    """Names a module defines at its top level (in if/try/with blocks too), plus any it declares global."""
    out = set()

    def block(stmts) -> None:
        for s in stmts:
            if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                out.add(s.name)
            elif isinstance(s, ast.Import) or isinstance(s, ast.ImportFrom) and (s.module or not s.level):
                out.update((a.asname or a.name).split(".")[0] for a in s.names)   # (`from . import x` binds a module: checked as one)
            elif isinstance(s, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                for t in (s.targets if isinstance(s, ast.Assign) else [s.target]):
                    out.update(n.id for n in ast.walk(t) if isinstance(n, ast.Name))
            elif isinstance(s, (ast.If, ast.Try, ast.With, ast.For, ast.While)):
                for part in ("body", "orelse", "finalbody"):
                    block(getattr(s, part, None) or [])
                for h in getattr(s, "handlers", None) or []:
                    block(h.body)

    block(tree.body)
    out.update(g for n in ast.walk(tree) if isinstance(n, ast.Global) for g in n.names)
    return out


def imports(sources: dict) -> list[str]:
    """`from .x import y`, `from . import y` and `x.y` (x one of Lumen's modules) must name something that exists:
    one workstream renaming a function another one imports would otherwise only fail inside Anki."""
    trees = {}
    for m, src in sources.items():
        try:
            trees[m] = ast.parse(src)
        except SyntaxError:
            pass   # (reported by py39)
    tops = {m: _top_names(t) for m, t in trees.items()}
    for t in trees.values():   # `profile.thing = ...` from another module counts as defining it
        for n in ast.walk(t):
            if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store) and isinstance(n.value, ast.Name) and n.value.id in tops:
                tops[n.value.id].add(n.attr)
    bad = []
    for m, t in trees.items():
        alias, local = {}, set()
        for n in ast.walk(t):
            if isinstance(n, ast.ImportFrom) and n.level:
                where = f"{m}.py:{n.lineno}"
                if n.level > 1 or (n.module and n.module.split(".")[0] not in tops):
                    bad.append(f"{where}: imports {'.' * n.level}{n.module or ''}, which isn't one of Lumen's files")
                    continue
                for a in n.names:
                    if n.module:
                        if a.name != "*" and a.name not in tops[n.module.split(".")[0]]:
                            bad.append(f"{where}: {n.module}.py has no {a.name}")
                    elif a.name in tops:
                        alias[a.asname or a.name] = a.name
                    elif a.name not in tops.get("__init__", ()):
                        bad.append(f"{where}: there's no {a.name}.py, and __init__.py has no {a.name}")
            elif isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load):
                local.add(n.id)
            elif isinstance(n, ast.arg):
                local.add(n.arg)
        guarded = {(c.args[0].id, c.args[1].value) for c in ast.walk(t) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)
                   and c.func.id == "hasattr" and len(c.args) == 2 and isinstance(c.args[0], ast.Name) and isinstance(c.args[1], ast.Constant)}
        for n in ast.walk(t):
            if (isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Load) and isinstance(n.value, ast.Name) and n.value.id in alias
                    and n.value.id not in local and n.attr not in tops[alias[n.value.id]] and (n.value.id, n.attr) not in guarded):
                bad.append(f"{m}.py:{n.lineno}: {alias[n.value.id]}.py has no {n.attr}")
    return sorted(set(bad))


# ------------------------------------------------------------------ pyflakes (when it's installed)
def lint(names: list[str]) -> list[str] | None:
    """pyflakes' findings in the packaged Python, or None when pyflakes isn't installed."""
    try:
        from pyflakes import api, reporter
    except ImportError:
        return None
    buf = io.StringIO()
    rep = reporter.Reporter(buf, buf)
    for n in names:
        if n.endswith(".py"):
            api.check(_read(n), n, rep)
    return [line for line in buf.getvalue().splitlines() if line.strip()]


# ------------------------------------------------------------------ where updates come from
def updater_repo() -> str:
    m = re.search(r'^GITHUB_REPO = "(.*)"$', _read("updater.py"), re.M)
    return m.group(1).strip() if m else ""


def repo_warning() -> str:
    """Decision 1: building before the GitHub repository exists is allowed, but it must be impossible to miss."""
    if updater_repo():
        return "" if manifest().get("homepage") else "Note: manifest.json has no homepage, so Anki's View Add-on Page is greyed out."
    rule = "!" * 78
    home = "" if manifest().get("homepage") else " (and manifest.json has no homepage)"
    return (f"{rule}\n"
            f"  WARNING: this copy of Lumen can't find updates.\n"
            f"  updater.py has no GITHUB_REPO{home}.\n"
            f"  Everyone who installs this file will have to install each newer version\n"
            f"  by hand (Profile > Updates tells them so).\n"
            f"  Before you share it with your class:\n"
            f"    1. create the GitHub repository and push this folder to it\n"
            f"       (docs/RELEASING.md, \"Before you share with your class\", step 1)\n"
            f"    2. python3 tools/set_repo.py OWNER/REPO\n"
            f"    3. commit and push what it changed\n"
            f"    4. python3 tools/build.py\n"
            f"{rule}")


# ------------------------------------------------------------------ dist/
def clear_stale() -> list[str]:
    """Remove the previous package, its checksum and any half-written file: only what this build writes."""
    gone = []
    for p in (OUT, OUT + ".sha256", OUT + ".tmp", ext_out()):
        if os.path.isfile(p):
            os.remove(p)
            gone.append(os.path.relpath(p, ROOT).replace(os.sep, "/"))
    return gone


def other_packages() -> list[str]:
    """Other .ankiaddon files lying in dist/ (an old hotfix, a preview). Never touched; only named."""
    found = []
    for base, _dirs, names in os.walk(DIST):
        for n in names:
            p = os.path.join(base, n)
            if n.endswith(".ankiaddon") and os.path.abspath(p) != os.path.abspath(OUT):
                found.append(os.path.relpath(p, ROOT).replace(os.sep, "/"))
    return sorted(found)


def _raw(n: str) -> bytes:
    with open(os.path.join(ROOT, n), "rb") as f:
        return f.read()


def stale_package(names: list[str]) -> str:
    """--check writes nothing, so it says when the package already in dist/ isn't these files. An old one looks
    finished (its .sha256 matches) and can carry the same version, and then a copy of it is never offered the real one."""
    if not os.path.isfile(OUT):
        return ""
    try:
        with zipfile.ZipFile(OUT) as z:
            old = set(z.namelist())
            changed = [n for n in names if n in old and z.read(n) != _raw(n)]
    except (OSError, zipfile.BadZipFile):
        return "dist/lumen.ankiaddon can't be read: don't share it. python3 tools/build.py replaces it."
    missing, extra = len(set(names) - old), len(old - set(names))
    if not (missing or extra or changed):
        return ""
    detail = ", ".join(f"{k} {w}" for k, w in ((missing, "missing"), (len(changed), "changed"), (extra, "extra")) if k)
    return (f"dist/lumen.ankiaddon was built from older files ({detail}): don't share it. "
            "python3 tools/build.py replaces it.")


def claude_extension():
    """Lumen's Claude extension, as mcp_server.extension_bytes() makes it inside Anki (the pure modules, loaded
    under a stand-in package so Lumen's __init__.py, which needs Anki, never runs). None for a tree without it."""
    import importlib
    import types

    if not all(os.path.isfile(os.path.join(ROOT, n)) for n in ("mcp_setup.py", "mcp_tools.py", "mcp_proto.py",
                                                               "web/mcpb/index.js", "web/phone/icon-512.png")):
        return None
    name = "_lumen_build_pure"   # (its own name: a test may have put a stand-in "lumen" in place)
    pkg = types.ModuleType(name)
    pkg.__path__ = [ROOT]
    sys.modules[name] = pkg
    for sub in ("mcp_setup", "mcp_tools", "mcp_proto"):
        sys.modules.pop(f"{name}.{sub}", None)
    setup = importlib.import_module(name + ".mcp_setup")
    tools = importlib.import_module(name + ".mcp_tools")
    proto = importlib.import_module(name + ".mcp_proto")
    return setup.claude_bundle(setup.ext_version(tools.VERSION), tools.listing(), tools.SERVER_INFO, tools.INSTRUCTIONS,
                               proto.HANDSHAKE_VERSIONS, _raw("web/mcpb/index.js"), _raw("web/phone/icon-512.png"))


def gate(names: list[str]) -> tuple:
    """(problems that stop the build, notes to show)."""
    bad = problems(names)
    notes = []
    found = lint(names)
    if found is None:
        notes.append("pyflakes isn't installed, so the code wasn't linted (python3 -m pip install pyflakes).")
    else:
        bad += [f"pyflakes: {line}" for line in found]
    return bad, notes


def build(dry: bool = False) -> None:
    names = files()
    gone = [] if dry else clear_stale()
    bad, notes = gate(names)
    warn = repo_warning()
    if gone:
        notes.append("Removed the previous " + " and ".join(gone) + ".")
    stale = stale_package(names) if dry else ""
    if stale:
        notes.append(stale)
    others = other_packages()
    if others:
        notes.append("Left alone in dist/ (older packages; don't share them): " + ", ".join(others))
    for n in notes:
        print(n)
    if bad:
        print(("Checks failed" if dry else "Not built") + f" ({len(bad)}):\n  " + "\n  ".join(bad))
        if warn:
            print(warn)
        sys.exit(1)
    if dry:
        print(f"All checks passed for Lumen {manifest()['human_version']} ({len(names)} files). Nothing was written.")
        if warn:
            print(warn)
        return
    os.makedirs(DIST, exist_ok=True)
    tmp = OUT + ".tmp"
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for n in names:
                info = zipfile.ZipInfo(n, date_time=(2020, 1, 1, 0, 0, 0))   # same input, same file (reproducible)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                z.writestr(info, _raw(n))
        with zipfile.ZipFile(tmp) as z:   # read it back before it counts
            if z.testzip() is not None or sorted(z.namelist()) != names:
                raise RuntimeError("the package didn't read back the way it was written")
        os.replace(tmp, OUT)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    with open(OUT, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    with open(OUT + ".sha256", "w", encoding="utf-8") as f:
        f.write(f"{digest}  lumen.ankiaddon\n")
    size = os.path.getsize(OUT) // 1024
    print(f"Built dist/lumen.ankiaddon: Lumen {manifest()['human_version']}, {len(names)} files, {size} KB\nsha256 {digest}")
    ext = claude_extension()
    if ext is not None:
        with open(ext_out(), "wb") as f:
            f.write(ext)
        print(f"Built dist/{EXT_NAME}: Lumen's Claude extension, {len(ext) // 1024} KB")
    if warn:
        print(warn)


def check_tag(tag: str) -> None:
    v = manifest().get("human_version", "")
    if vtuple(tag) != vtuple(v):
        print(f"The release tag {tag!r} doesn't match manifest.json's human_version {v!r}. Raise the version first.")
        sys.exit(1)
    repo, here = updater_repo(), os.environ.get("GITHUB_REPOSITORY", "")
    if not repo:
        print("updater.py has no GITHUB_REPO, so copies from this release could never find the next one. "
              "Run python3 tools/set_repo.py OWNER/REPO, commit, and publish the release again.")
        sys.exit(1)
    if here and here.lower() != repo.lower():
        print(f"updater.py points at {repo}, but this release is being made in {here}. Run python3 tools/set_repo.py {here} first.")
        sys.exit(1)
    print(f"Version {v} matches tag {tag}; copies will look for updates at github.com/{repo}.")
    if here and here != repo:   # (GitHub ignores the case of these names, and so does updater.py since 1.1.0)
        print(f"Note: GitHub spells it {here}. That works as it is; python3 tools/set_repo.py {here} would match it exactly.")


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == "--check-tag":
        check_tag(args[1])
    elif args in ([], ["--check"]):
        build(dry=bool(args))
    else:
        print(__doc__)
        sys.exit(2)
