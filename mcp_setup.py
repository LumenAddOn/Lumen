"""Connect AI apps: the message people give their AI app, and the ports Lumen listens on.

Pure (standard library only, no Anki), so the tests use it too.

There is one way to connect: any AI app on this computer that can run commands or make web requests (Claude
Code, Claude's desktop app when it can run commands, Cursor and similar) calls Lumen's server directly over
HTTP. message() is everything it needs: the address, the key and how to talk to the server. Nothing is
installed and no app's settings are changed.

Threat model: other programs running as the same computer user can already read the Anki collection, so
they are out of scope. The defences are for web pages (the server refuses web Origins and other Hosts and
never sends CORS headers) and for other users of the same computer (loopback is shared between users, so
every request needs the key, which lives in Lumen's private store and can be replaced with Make a new key).
"""

from __future__ import annotations

DEFAULT_PORT = 28462
PORTS = tuple(range(28462, 28472))   # 28462, then 28463 to 28471
NEVER = 8765   # AnkiConnect's port: never ours
KEY_MARK = "{KEY}"   # where the key goes in the copy Profile shows (the page only sees the key after Show)
MESSAGE_MAX = 1200   # short enough to paste into any chat


def url(port: int) -> str:
    return f"http://127.0.0.1:{int(port)}/mcp"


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
