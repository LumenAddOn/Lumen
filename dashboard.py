"""Insights: the full stats view. Lives as the "Insights" tab of the Profile
window (there is no separate dashboard window any more)."""

from __future__ import annotations

import json
import re

from aqt import gui_hooks, mw
from aqt.qt import QVBoxLayout, QWidget
from aqt.webview import AnkiWebView

from . import stats
from .theme import broadcast_theme, head_snippet
from .util import THEMES, WEB, conf, conf_get, effective_theme, set_conf

_view: "InsightsView | None" = None


class InsightsView(QWidget):
    def __init__(self, parent) -> None:
        global _view
        super().__init__(parent)
        _view = self
        self.scope = "all"
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.web = AnkiWebView(parent=self, title="lumen insights")
        from .theme import paint_view

        paint_view(self.web)   # no flash of Anki's default colour while it loads
        self.web.set_bridge_command(self.on_bridge, self)
        lay.addWidget(self.web)
        self.web.stdHtml(
            "",
            css=[f"{WEB}/lumen.css", f"{WEB}/ptabs.css", f"{WEB}/dashboard.css"],
            js=[f"{WEB}/lumen.js", f"{WEB}/avatars.js", f"{WEB}/mascot.js", f"{WEB}/ptabs.js", f"{WEB}/dashboard.js"],   # your own assistant, not always Pip
            head=head_snippet("lumen-page lumen-panel lumen-dash lumen-in-profile"),
            context=self,
        )

    def push(self) -> None:
        did = mw.col.decks.current()["id"] if self.scope == "deck" else None
        c = conf()
        payload = stats.dashboard_payload(did, int(c.get("daily_goal", 150)))
        meta = {
            "scope": self.scope,
            "theme": effective_theme(),
            "mascot": True,   # (the decks page keeps your assistant either way)
            "current_deck": mw.col.decks.current()["name"].split("::")[-1],
            "panels": c.get("dash_panels") or {},
        }
        self.web.eval(f"lumenDash.render({json.dumps(payload)}, {json.dumps(meta)});")

    def on_bridge(self, cmd: str):
        if not cmd.startswith("lumen:dash:"):
            return None
        cmd = cmd[len("lumen:dash:"):]
        if cmd == "ready":
            self.push()
        elif cmd.startswith("tab:"):   # the Profile window's tabs, drawn on this page
            from . import profile

            if profile._dlg is not None:
                profile._dlg.show_tab(cmd[4:])
        elif cmd.startswith("scope:"):
            self.scope = cmd[6:]
            self.push()
        elif cmd.startswith("theme:"):
            set_theme(cmd[6:], source=self.web)
        elif cmd.startswith("panels:"):
            set_conf(dash_panels={k: bool(v) for k, v in json.loads(cmd[7:]).items()})
        elif cmd.startswith("pip:"):
            on = cmd.endswith("1")
            set_conf(mascot_enabled=on)
            mw.web.eval(f"window.lumenMascot && lumenMascot.show({json.dumps(on)});")
        return None


def set_theme(theme: str, source=None) -> None:
    if theme not in THEMES:
        return
    from .util import PICTURE_THEMES

    if conf().get("theme") in PICTURE_THEMES and theme not in PICTURE_THEMES:
        # leaving a picture theme: every page drops the picture's colours, as Tools > Lumen > Theme does
        from . import background

        set_conf(theme=theme)
        background.reload_all()
        return
    set_conf(theme=theme)
    broadcast_theme(theme, flourish_on=source)
    from . import sidebar

    sidebar.on_theme_changed()
    from . import browser_skin

    browser_skin.refresh_open_browser()
    from . import pages, popups
    popups.refresh()  # dialogs, menus and toasts follow the new theme
    pages.refresh()   # and Anki's own pages that are open (Import, Deck Options…)
    # The reviewer's Pip celebrates the new look too.
    mw.web.eval("window.lumenMascot && lumenMascot.react('wave');")


def show() -> None:
    """Insights now live in the Profile window."""
    from . import profile

    profile.show("insights")


def webviews():
    return [_view.web] if _view is not None else []


# --------------------------------------------------------------- home strip
def _deck_counts() -> dict:
    # every deck's cards and how many are suspended (one query; a card borrowed by a
    # filtered deck still counts for its home deck). Fine on a background thread.
    return {int(did): (int(n or 0), int(s or 0)) for did, n, s in mw.col.db.all(
        "select case when odid then odid else did end, count(), sum(queue = -1) from cards group by 1")}


# ---- deck order. Anki sorts deck names one character at a time, so "10 Renal" lands before
# "9 Anemia". Lumen sorts each level by the deck's own name with numbers compared by value, and
# "Custom order" (deck_sort) lets you arrange decks yourself (deck_order: {"<parent id>" or
# "root": [child ids in order]}). Only Lumen's order changes, never Anki's deck names.
_TOK = re.compile(r"[0-9]+|.", re.S)


def _nat_key(name: str) -> list:
    """Sort key: characters compare as Anki compares them (case-insensitive, by code point, so
    AnKing's "#" and "^" marks keep their places), runs of digits compare by value.
    web/decknav.js has the same comparison (natCmp): keep the two in step."""
    out = []
    for t in _TOK.findall(name):
        if "0" <= t[0] <= "9":
            v = t.lstrip("0")
            out.append((48, len(v), v, len(t)))
        else:
            out.append((ord(t.lower()[0]), 0, "", 0))
    return out


def _sort_mode() -> str:
    return "custom" if conf_get("deck_sort", "name") == "custom" else "name"


def _saved_order() -> dict:
    o = conf_get("deck_order")
    return o if isinstance(o, dict) else {}


def _ranks(saved) -> dict:
    pos: dict = {}
    if isinstance(saved, list):
        for x in saved:
            try:
                pos.setdefault(int(x), len(pos))
            except (TypeError, ValueError):
                continue
    return pos


def _arrange(items: list, saved, name_of, id_of) -> list:
    """Siblings in custom order: the saved ones first (ids no longer here simply drop out),
    then any others (new decks) in name order."""
    nat = sorted(items, key=lambda x: _nat_key(name_of(x)))
    pos = _ranks(saved)
    return sorted(nat, key=lambda x: (0, pos[id_of(x)]) if id_of(x) in pos else (1, 0))


def _deck_tree_from(tree, own: dict) -> list:
    # the deck tree as the home strip wants it, each deck's counts including its subdecks',
    # each level in Lumen's order ("ord": the deck's place in Custom order, so the page can switch)
    custom, order = _sort_mode() == "custom", _saved_order()

    def level(key: str, nodes: list) -> list:
        nat = sorted(nodes, key=lambda d: _nat_key(d["name"]))
        cus = _arrange(nodes, order.get(key), lambda d: d["name"], lambda d: d["id"])
        for i, d in enumerate(cus):
            d["ord"] = i
        return cus if custom else nat

    def conv(n) -> dict:
        kids = level(str(int(n.deck_id)), [conv(k) for k in n.children])
        cards, susp = own.get(int(n.deck_id), (0, 0))
        return {
            "id": int(n.deck_id), "name": n.name, "new": n.new_count, "lrn": n.learn_count,
            "rev": n.review_count, "filtered": bool(n.filtered), "collapsed": bool(n.collapsed),
            "cards": cards + sum(k["cards"] for k in kids), "susp": susp + sum(k["susp"] for k in kids),
            "kids": kids,
        }

    try:   # Cram's temporary session deck never shows in Lumen's deck lists
        from . import cram

        hide = {int(k.deck_id) for k in tree.children if k.filtered and cram.is_cram_deck(int(k.deck_id))}
    except Exception:
        hide = set()
    return level("root", [conv(k) for k in tree.children if int(k.deck_id) not in hide])


def _deck_tree_json(tree=None) -> list:
    # tree: a deck_due_tree() Anki just computed, so it isn't built twice
    return _deck_tree_from(tree if tree is not None else mw.col.sched.deck_due_tree(), _deck_counts())


# The deck list's suspend button carries this code, which only ever travels inside the home page. Anki labels a
# message with the screen it's switching TO, so a card's script on the outgoing page could otherwise pass for it.
import secrets as _secrets  # noqa: E402

DECK_CODE = _secrets.token_urlsafe(18)


def _suspend_deck(did: int, on: bool) -> None:
    """Suspend (or unsuspend) every card in a deck and its subdecks: one step, undoable like any other."""
    from aqt.operations.scheduling import suspend_cards, unsuspend_cards
    from aqt.utils import tooltip

    col = mw.col
    name = col.decks.name_if_exists(did)
    if not name or col.decks.is_filtered(did):
        return
    ids = ",".join(str(int(x)) for x in col.decks.deck_and_child_ids(did))
    cids = col.db.list(f"select id from cards where (did in ({ids}) or odid in ({ids})) and queue {'!=' if on else '='} -1")
    if not cids:
        return
    undo = "⌘Z" if __import__("sys").platform == "darwin" else "Ctrl+Z"
    short = name.split("::")[-1]
    msg = f"{'Suspended' if on else 'Unsuspended'} {len(cids):,} card{'' if len(cids) == 1 else 's'} in {short} · {undo} undoes it"
    (suspend_cards if on else unsuspend_cards)(parent=mw, card_ids=cids).success(lambda _: tooltip(msg, period=3500)).run_in_background()


class _Decks:
    """Every deck's full name and parent, read once (main thread), for checking order requests."""

    def __init__(self) -> None:
        col = mw.col
        self.names = {int(x.id): x.name for x in col.decks.all_names_and_ids()}
        self.by_name = {n: i for i, n in self.names.items()}

    def parent_key(self, did: int) -> str | None:
        n = self.names.get(did)
        if n is None:
            return None
        if "::" not in n:
            return "root"
        pid = self.by_name.get(n.rsplit("::", 1)[0])
        return str(pid) if pid else None

    def is_parent(self, key: str) -> bool:
        return key == "root" or (key.isdigit() and int(key) in self.names)

    def children(self, key: str) -> list:
        return [i for i in self.names if self.parent_key(i) == key]

    def leaf(self, did: int) -> str:
        return self.names.get(did, "").rsplit("::", 1)[-1]

    def prune(self, order: dict) -> dict:
        """The saved order without deleted decks, or decks that have moved to another parent."""
        out = {}
        for key, ids in order.items():
            if not isinstance(key, str) or not self.is_parent(key) or not isinstance(ids, list):
                continue
            keep = list(dict.fromkeys(i for i in _ranks(ids) if self.parent_key(i) == key))
            if keep:
                out[key] = keep
        return out


def _save_order(req) -> None:
    """Custom order for one level: {"parent": "<deck id>" | "root", "ids": [its decks in order]}.
    Every id must be a deck that's in that parent right now."""
    if not isinstance(req, dict):
        return
    parent, ids = str(req.get("parent", "")), req.get("ids")
    if not isinstance(ids, list) or not 0 < len(ids) <= 5000 or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
        return
    if len(set(ids)) != len(ids):
        return
    decks = _Decks()
    if not decks.is_parent(parent) or any(decks.parent_key(i) != parent for i in ids):
        return
    order = decks.prune(_saved_order())
    order[parent] = ids
    set_conf(deck_order=order)


def _append_order(src: int, target: str) -> None:
    """Custom order, a deck dropped into another: it goes to the end of its new parent's order.
    Sent just before Anki moves it, so it's saved under the new parent now and shows up there
    once the move lands (until then the read-time ordering leaves it out)."""
    if _sort_mode() != "custom":
        return
    decks = _Decks()
    if src not in decks.names or not decks.is_parent(target) or decks.parent_key(src) == target:
        return
    if target != "root":
        tname, sname = decks.names[int(target)], decks.names[src]
        if int(target) == src or tname.startswith(sname + "::") or mw.col.decks.is_filtered(int(target)):
            return
    # Its old place stays saved: read-time ordering only uses the decks that are really at a level, and
    # prune drops the old entry on a later write once the move has landed. If Anki refuses the move, or
    # it's undone, the deck is still where you put it.
    order = decks.prune(_saved_order())
    now = _arrange(decks.children(target), order.get(target), decks.leaf, lambda i: i)
    order[target] = now + [src]
    set_conf(deck_order=order)


def _from_deck_list(context, code: str) -> bool:
    """A message from the home screen's deck list, carrying its code (see DECK_CODE)."""
    import hmac

    from aqt.deckbrowser import DeckBrowser

    return isinstance(context, DeckBrowser) and hmac.compare_digest(code.encode(), DECK_CODE.encode())


# ---- + New: decks and folders. Lumen calls a deck that holds other decks a "folder". Anki keeps an empty
# deck forever (it never removes one for having no subdecks), but its tree can't tell an empty "folder" from
# a plain deck. So a new folder is an ordinary empty deck, and Lumen remembers its id (folder_decks) to draw
# it as a folder until something goes in it. No placeholder subdeck is needed. Other Anki screens and other
# devices simply show it as a deck; once it holds a deck it's a folder everywhere.
def _folder_ids() -> set:
    out = set()
    for x in conf_get("folder_decks") or []:
        try:
            out.add(int(x))
        except (TypeError, ValueError):
            continue
    return out


def folder_ids_now() -> list:
    """The empty folders you made, that still exist (for the deck list)."""
    have = {int(x.id) for x in mw.col.decks.all_names_and_ids()}
    return sorted(i for i in _folder_ids() if i in have)


def _name_parts(name: str) -> list | None:
    """A typed name split at "::" (each "::" makes one more level), with spaces tidied as Anki tidies
    them. None if a level would be empty ("A::", "::B", "A::::B"): Anki would call that one "blank"."""
    if not isinstance(name, str) or not 0 < len(name) <= 400:
        return None
    parts = [" ".join(p.split()) for p in name.split("::")]
    return parts if all(parts) else None


def _create(req) -> None:
    """+ New ▸ New deck / New folder: {"kind": "deck" | "folder", "name": "..", "parent": <deck id> | null}.
    One Anki add-deck step, so Undo takes it away again."""
    from aqt.utils import tooltip

    if not isinstance(req, dict) or req.get("kind") not in ("deck", "folder"):
        return
    parts = _name_parts(req.get("name"))
    if not parts:
        return
    col, parent = mw.col, req.get("parent")
    if parent not in (None, ""):
        if not str(parent).isdigit():
            return
        pname = col.decks.name_if_exists(int(parent))
        if not pname or col.decks.is_filtered(int(parent)):
            return
        parts = pname.split("::") + parts
    full = "::".join(parts)
    if col.decks.id_for_name(full):   # (Anki compares names ignoring case)
        tooltip(f"“{full.replace('::', ' › ')}” already exists")
        return
    for i in range(1, len(parts)):   # a filtered deck can't hold other decks
        did = col.decks.id_for_name("::".join(parts[:i]))
        if did and col.decks.is_filtered(did):
            tooltip(f"“{parts[i - 1]}” is a filtered deck, which can't hold other decks")
            return
    from aqt.operations.deck import add_deck

    folder = req["kind"] == "folder"
    add_deck(parent=mw, name=full).success(lambda out: _after_new(int(out.id), folder)).run_in_background()


def _after_new(new_id: int, folder: bool = False) -> None:
    from . import home

    col = mw.col
    name = col.decks.name_if_exists(new_id)
    if not name:
        return
    if folder:
        set_conf(folder_decks=[i for i in folder_ids_now() if i != new_id] + [new_id])
    # show it where it lives: Folders view opens its folder, List view opens the folders above it
    up, pid = name.split("::")[:-1], None
    if up:
        pid = col.decks.id_for_name("::".join(up))
    set_conf(decknav_at=int(pid) if pid else None)
    if conf_get("decknav_mode", "folders") == "list":
        try:
            from anki.decks import DeckCollapseScope

            for i in range(1, len(up) + 1):   # (not an undo step: Undo still takes away just the new deck)
                did = col.decks.id_for_name("::".join(up[:i]))
                if did and col.decks.get(did).get("collapsed"):
                    col.decks.set_collapsed(did, False, DeckCollapseScope.REVIEWER)
        except Exception:  # noqa: BLE001
            pass
    # drawn in place: the rows glide aside and the new one glows for a moment (no reload, no tooltip)
    if not home.update_in_place(flash=new_id):
        mw.deckBrowser.refresh()


def _new_filtered(did: int | None) -> None:
    """+ New ▸ New filtered deck: Anki's own dialog, its search set to the folder you're in (if any)."""
    import aqt

    search = None
    if did:
        name = mw.col.decks.name_if_exists(did)
        if name and not mw.col.decks.is_filtered(did):
            from anki.collection import SearchNode

            search = mw.col.build_search_string(SearchNode(deck=name))
    aqt.dialogs.open("FilteredDeckConfigDialog", mw, search=search)


def on_js_message(handled, message: str, context):
    if message in ("lumen:dashboard", "lumen:insights"):
        show()
        return (True, None)
    if message.startswith("lumen:fav:deck:"):
        did = int(message.rsplit(":", 1)[1])
        favs = [int(x) for x in conf().get("fav_decks", [])]
        set_conf(fav_decks=[x for x in favs if x != did] if did in favs else favs + [did])
        return (True, None)
    if message.startswith("lumen:deck:suspend:"):   # lumen:deck:suspend:<code>:<did>:<1 suspend | 0 unsuspend>
        import hmac

        from aqt.deckbrowser import DeckBrowser

        parts = message.split(":")
        if (isinstance(context, DeckBrowser) and len(parts) == 6 and parts[4].isdigit()
                and hmac.compare_digest(parts[3].encode(), DECK_CODE.encode())):   # the deck list, and only it
            _suspend_deck(int(parts[4]), parts[5] == "1")
        return (True, None)
    if message.startswith("lumen:decknav:new:"):   # lumen:decknav:new:<code>:{"kind": .., "name": .., "parent": ..}
        parts = message.split(":", 4)
        if len(parts) == 5 and _from_deck_list(context, parts[3]):
            try:
                req = json.loads(parts[4])
            except ValueError:
                req = None
            _create(req)
        return (True, None)
    if message.startswith("lumen:decknav:filtered:"):   # lumen:decknav:filtered:<code>:<folder id | empty>
        parts = message.split(":")
        if len(parts) == 5 and (parts[4].isdigit() or not parts[4]) and _from_deck_list(context, parts[3]):
            _new_filtered(int(parts[4]) if parts[4] else None)
        return (True, None)
    if message == "lumen:decknav:getsort":   # (for a page drawn without "sort" in its data)
        return (True, _sort_mode())
    if message.startswith("lumen:decknav:sort:"):   # lumen:decknav:sort:<code>:<name | custom>
        parts = message.split(":")
        if len(parts) == 5 and parts[4] in ("name", "custom") and _from_deck_list(context, parts[3]):
            set_conf(deck_sort=parts[4])
        return (True, None)
    if message.startswith("lumen:decknav:order:"):   # lumen:decknav:order:<code>:{"parent": .., "ids": [..]}
        parts = message.split(":", 4)
        if len(parts) == 5 and _from_deck_list(context, parts[3]):
            try:
                req = json.loads(parts[4])
            except ValueError:
                req = None
            _save_order(req)
        return (True, None)
    if message.startswith("lumen:decknav:append:"):   # lumen:decknav:append:<code>:<deck id>:<new parent id | root>
        parts = message.split(":")
        if len(parts) == 6 and parts[4].isdigit() and _from_deck_list(context, parts[3]):
            _append_order(int(parts[4]), parts[5] or "root")
        return (True, None)
    if message.startswith("lumen:decknav:mode:"):
        set_conf(decknav_mode="list" if message.endswith("list") else "folders")
        return (True, None)
    if message.startswith("lumen:decknav:collapse:"):
        # Same flag Anki's own deck list uses, so both views agree.
        _, _, _, did, flag = message.split(":")
        try:
            from anki.decks import DeckCollapseScope

            mw.col.decks.set_collapsed(int(did), flag == "1", DeckCollapseScope.REVIEWER)
        except Exception:  # noqa: BLE001  (older Anki: the tree just stays as it was)
            pass
        return (True, None)
    if message.startswith("lumen:decknav:at:"):
        v = message.rsplit(":", 1)[1]
        set_conf(decknav_at=int(v) if v else None)
        return (True, None)
    if message in ("lumen:profile", "lumen:customize"):
        from . import profile

        profile.show("customize" if message == "lumen:customize" else "profile")
        return (True, None)
    return handled


def setup() -> None:
    gui_hooks.webview_did_receive_js_message.append(on_js_message)
