"""Connect AI apps: how each AI app gets to Lumen's server, and the ports Lumen listens on.

Pure (standard library only, no Anki), so the tests use it too.

Three ways in, all to the same server on this computer (127.0.0.1 only, with the key):
- Claude's desktop app: claude_bundle() makes Lumen's Claude extension (.mcpb), which Profile opens so Claude asks
  to install it, and tools/build.py puts on the release page (an organisation's admin can add that file for
  everyone). Claude's chat can't reach this computer by itself (its connectors connect from Anthropic's cloud), so
  the extension carries a small bridge (web/mcpb/index.js, run by the Node that ships with Claude) that passes each
  MCP message to Lumen. It holds no secret and is the same file for everyone: while the server runs, Lumen keeps
  the port and a token made fresh each start in a connection file at a fixed place for this computer user
  (connection_path), and the bridge reads it.
- Claude Code: claude_code_command(), one line for a terminal.
- Any other app that can run commands or make web requests (Cursor and similar): message(), pasted into its
  chat, with the address, the key and how to talk to the server.

Threat model: other programs running as the same computer user can already read the Anki collection, so
they are out of scope. The defences are for web pages (the server refuses web Origins and other Hosts and
never sends CORS headers) and for other users of the same computer (loopback is shared between users, so
every request needs the key, which lives in Lumen's private store and can be replaced with Make a new key).
"""

from __future__ import annotations

import os
import sys

DEFAULT_PORT = 28462
PORTS = tuple(range(28462, 28472))   # 28462, then 28463 to 28471
NEVER = 8765   # AnkiConnect's port: never ours
KEY_MARK = "{KEY}"   # where the key goes in the copy Profile shows (the page only sees the key after Show)
MESSAGE_MAX = 1200   # short enough to paste into any chat


def url(port: int) -> str:
    return f"http://127.0.0.1:{int(port)}/mcp"


EXT_NAME = "lumen"   # the extension's id in Claude: adding it again replaces it
EXT_FILE = "Lumen for Claude.mcpb"
CONNECTION_ENV = "LUMEN_CONNECTION_FILE"   # (tests only: another place for the connection file)


def connection_path(platform: str = "", env=None, home: str = "") -> str:
    """Where Lumen keeps the connection file while the server runs, for this computer user. web/mcpb/index.js works
    out the same path: %APPDATA%\\Lumen on Windows, ~/Library/Application Support/Lumen on macOS, else
    $XDG_CONFIG_HOME/lumen (or ~/.config/lumen)."""
    env = os.environ if env is None else env
    if env.get(CONNECTION_ENV):
        return env[CONNECTION_ENV]
    platform = platform or sys.platform
    home = home or os.path.expanduser("~")
    if platform.startswith("win"):
        return os.path.join(env.get("APPDATA") or os.path.join(home, "AppData", "Roaming"), "Lumen", "connection.json")
    if platform == "darwin":
        return os.path.join(home, "Library", "Application Support", "Lumen", "connection.json")
    return os.path.join(env.get("XDG_CONFIG_HOME") or os.path.join(home, ".config"), "lumen", "connection.json")


def ext_version(lumen_version: str) -> str:
    """Lumen's version as the semver Claude wants (1.1.2), or 1.0.0."""
    v = str(lumen_version or "").strip()
    parts = v.split(".")
    return v if len(parts) == 3 and all(p.isdigit() for p in parts) else "1.0.0"


def _first_sentence(text: str) -> str:
    t = " ".join(str(text or "").split())
    cut = t.find(". ")
    return (t[:cut + 1] if 0 < cut < 160 else t[:160]).strip()


def claude_manifest(version: str, tools: list) -> dict:
    """manifest.json of the Claude extension (MCPB manifest 0.2). No secret and nothing about this computer in it."""
    return {
        "manifest_version": "0.2",
        "name": EXT_NAME,
        "display_name": "Lumen for Anki",
        "version": version,
        "description": "Your Anki flashcards in Claude, through the Lumen add-on: find cards, check your stats and weak spots, build decks.",
        "long_description": (
            "Lumen is an Anki add-on. This extension lets Claude use your Anki collection while Anki is open and Connect "
            "AI apps is on in Lumen's Profile. Everything stays on your computer: the extension only talks to Lumen at "
            "127.0.0.1, using the port and token Lumen keeps in its connection file while Connect AI apps is on. It "
            "sends nothing anywhere else. Changes need Let apps make changes in Lumen, and can be shown in Anki first; "
            "each one is a step you can undo."),
        "author": {"name": "Lumen", "url": "https://github.com/LumenAddOn/lumen"},
        "homepage": "https://github.com/LumenAddOn/lumen",
        "support": "https://github.com/LumenAddOn/lumen/issues",
        "icon": "icon.png",
        "server": {
            "type": "node",
            "entry_point": "server/index.js",
            "mcp_config": {"command": "node", "args": ["${__dirname}/server/index.js"]},
        },
        "tools": [{"name": t["name"], "description": _first_sentence(t.get("description") or t.get("title") or "")}
                  for t in tools],
        "keywords": ["anki", "flashcards", "spaced repetition", "study"],
        "license": "MIT",
        "compatibility": {"platforms": ["darwin", "win32"], "runtimes": {"node": ">=16.0.0"}},
    }


def claude_bundle(version: str, tools: list, server_info: dict, instructions: str, versions, bridge_js: bytes,
                  icon_png: bytes) -> bytes:
    """The Claude extension: a zip with manifest.json, server/index.js (the bridge), server/lumen.json (what the bridge
    answers while Anki is closed: the tool list, server info, protocol versions) and icon.png."""
    import io
    import json
    import zipfile

    saved = {"serverInfo": dict(server_info), "instructions": instructions, "versions": list(versions), "tools": tools}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        def put(name: str, data) -> None:
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, data)
        put("manifest.json", json.dumps(claude_manifest(version, tools), indent=2, ensure_ascii=False))
        put("server/index.js", bridge_js)
        put("server/lumen.json", json.dumps(saved, ensure_ascii=False))
        put("icon.png", icon_png)
    return buf.getvalue()


def claude_code_command(port: int, key: str) -> str:
    """One line for a terminal: Claude Code adds Lumen for every project (user scope), over HTTP with the key."""
    return f'claude mcp add --transport http --scope user lumen {url(port)} --header "Authorization: Bearer {key}"'


def message(port: int, key: str) -> str:
    """What Copy puts on the clipboard: a message the user pastes into a chat with their AI app. Holds the key.
    message(port, KEY_MARK) is the same text with a mark where the key goes (what Profile shows)."""
    u = url(port)
    return (
        "Lumen, my Anki add-on, runs an MCP server on this computer so you can use my Anki. Call it over HTTP "
        "with curl or any HTTP client. There's nothing to install.\n\n"
        f"Address: {u}\n"
        f"Key: {key}\n\n"
        "POST JSON-RPC 2.0 to the address with these headers:\n"
        "Content-Type: application/json\n"
        "Accept: application/json, text/event-stream\n"
        f"Authorization: Bearer {key}\n\n"
        "1. initialize, params {\"protocolVersion\":\"2025-11-25\",\"capabilities\":{},"
        "\"clientInfo\":{\"name\":\"<your name>\",\"version\":\"1\"}}\n"
        "2. notifications/initialized (no id)\n"
        "3. tools/list\n"
        "4. tools/call, params {\"name\":\"<tool>\",\"arguments\":{...}}\n"
        "Replies are JSON. A tool's answer is in result.content[0].text.\n\n"
        "Example:\n"
        f"curl -s {u} -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' "
        f"-H 'Authorization: Bearer {key}' -d '{{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"tools/list\"}}'\n\n"
        "If nothing answers, ask me to turn on Connect AI apps in Anki. Changes need \"Let apps "
        "make changes\" on, and I may need to press Allow in Anki. Every change can be undone. Ask me before big changes."
    )
