"""Tags, built into the Browse window's sidebar.

The sidebar gets a segmented switch at the top: Browse | Tags. "Browse" is
Anki's own sidebar, untouched. "Tags" is a navigator made for big tag trees
(AnKing etc.): a filter field, folders you click into with a breadcrumb back
out, note counts, and one click on a tag filters the card table. Hovering a
row offers + (narrow the current search) and − (exclude). Nothing here edits
notes or tags; it only builds searches.
"""

from __future__ import annotations

import json

from anki.collection import SearchNode
from aqt import gui_hooks, mw
from aqt.operations import QueryOp
from aqt.qt import (
    QButtonGroup,
    QHBoxLayout,
    QKeySequence,
    QShortcut,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from aqt.webview import AnkiWebView

from .util import WEB, conf, set_conf

_cache: dict = {"mod": None, "data": None}


# ------------------------------------------------------------------ data
def _compute(_col) -> list:
    """[(tag, notes)] for every tag and every parent level (a parent's count
    covers its whole subtree). Shares Pip's tag index, so the collection's
    notes are scanned once, not once per feature."""
    from . import knowledge

    idx = knowledge._index()
    proper = idx["proper"]
    return [(proper.get(low, low), n) for low, n in idx["count"].items()]


def _with_data(cb) -> None:
    from .util import notes_fingerprint

    mod = notes_fingerprint()   # not col.mod: reviewing must not trigger a rescan
    if _cache["mod"] == mod and _cache["data"] is not None:
        cb(_cache["data"])
        return

    def done(data) -> None:
        _cache.update(mod=mod, data=data)
        cb(data)

    QueryOp(parent=mw, op=_compute, success=done).run_in_background()


# ------------------------------------------------------------------ pane
class TagPane:
    def __init__(self, browser) -> None:
        self.browser = browser
        self.web = AnkiWebView(parent=browser, title="lumen tags")
        self.web.set_bridge_command(self.on_bridge, self)
        # Esc in an Anki web view closes the window; here it only clears the filter.
        self.web.onEsc = lambda: self.web.eval("window.lumenTagPane && lumenTagPane.escape();")
        self.web.stdHtml(
            "",
            css=[f"{WEB}/tagpane.css"],
            js=[f"{WEB}/lumen.js", f"{WEB}/tagpane.js"],
            context=self,
        )
        self._ready = False
        self.active: str | None = None

    def refresh(self) -> None:
        if not self._ready:
            return
        from .browser_skin import palette

        p = palette()

        def send(data) -> None:
            from . import profile

            c = conf()
            decks = []
            for did in c.get("fav_decks", []):
                try:
                    name = mw.col.decks.name_if_exists(int(did))
                except Exception:
                    name = None
                if name:
                    decks.append({"did": int(did), "name": name})
            res_roots = [t for r in profile.get()["resources"] for t in profile.RESOURCE_TAGS.get(r, [])]
            payload = {
                "tags": data,
                "favTags": c.get("fav_tags", []),
                "favDecks": decks,
                "resources": res_roots,
                "active": self.active,
                "dark": p["dark"],
                "vars": {k: v for k, v in p.items() if isinstance(v, str)},
            }
            self.web.eval(f"lumenTagPane.load({json.dumps(payload)});")

        _with_data(send)

    def on_bridge(self, cmd: str):
        if not cmd.startswith("lumen:tagpane:"):
            return None
        cmd = cmd[len("lumen:tagpane:"):]
        if cmd == "ready":
            self._ready = True
            self.refresh()
        elif cmd.startswith("go:"):
            req = json.loads(cmd[3:])
            self.go(req["tag"], req.get("mode", "show"))
        elif cmd.startswith("deck:"):
            req = json.loads(cmd[5:])
            self.go_deck(int(req["did"]), req.get("mode", "show"))
        elif cmd.startswith("fav:"):
            req = json.loads(cmd[4:])
            key = "fav_tags" if req["kind"] == "tag" else "fav_decks"
            cur = list(conf().get(key, []))
            val = req["id"] if req["kind"] == "tag" else int(req["id"])
            cur = [x for x in cur if x != val] if val in cur else cur + [val]
            set_conf(**{key: cur})
            self.refresh()
        return None

    def go(self, tag: str, mode: str) -> None:
        col = mw.col
        node = SearchNode(tag=tag)  # also matches the tag's sub-tags
        term = col.build_search_string(SearchNode(negated=node) if mode == "exclude" else node)
        if mode in ("add", "exclude"):
            current = self.browser.form.searchEdit.lineEdit().text().strip()
            term = f"{current} {term}" if current else term
        else:
            self.active = tag
        self.browser.search_for(term)

    def go_deck(self, did: int, mode: str) -> None:
        col = mw.col
        name = col.decks.name_if_exists(did)
        if not name:
            return
        node = SearchNode(deck=name)
        term = col.build_search_string(SearchNode(negated=node) if mode == "exclude" else node)
        if mode in ("add", "exclude"):
            current = self.browser.form.searchEdit.lineEdit().text().strip()
            term = f"{current} {term}" if current else term
        else:
            self.active = "deck:" + str(did)
        self.browser.search_for(term)


# ------------------------------------------------------------------ sidebar switch
def attach(browser) -> None:
    """Wrap the sidebar in a Browse | Tags switch."""
    if getattr(browser, "_lumen_tagpane", None) is not None:
        return
    dock = browser.sidebarDockWidget
    original = dock.widget()

    pane = TagPane(browser)
    browser._lumen_tagpane = pane

    container = QWidget()
    container.setObjectName("lumenSideContainer")
    lay = QVBoxLayout(container)
    lay.setContentsMargins(8, 8, 0, 0)
    lay.setSpacing(6)

    seg = QWidget()
    seg.setObjectName("lumenSeg")
    seg_lay = QHBoxLayout(seg)
    seg_lay.setContentsMargins(2, 2, 2, 2)
    seg_lay.setSpacing(2)
    group = QButtonGroup(seg)
    buttons = []
    for i, label in enumerate(("Browse", "Tags")):
        b = QToolButton()
        b.setText(label)
        b.setCheckable(True)
        b.setObjectName("lumenSegButton")
        b.setSizePolicy(b.sizePolicy().Policy.Expanding, b.sizePolicy().Policy.Fixed)
        group.addButton(b, i)
        seg_lay.addWidget(b)
        buttons.append(b)
    seg_wrap = QHBoxLayout()
    seg_wrap.setContentsMargins(0, 0, 8, 0)
    seg_wrap.addWidget(seg)
    lay.addLayout(seg_wrap)

    stack = QStackedWidget()
    stack.addWidget(original)  # Anki's sidebar, unchanged
    stack.addWidget(pane.web)
    lay.addWidget(stack)
    dock.setWidget(container)

    def show(i: int) -> None:
        stack.setCurrentIndex(i)
        buttons[i].setChecked(True)
        set_conf(sidebar_pane="tags" if i == 1 else "browse")
        if i == 1:
            pane.refresh()
        else:
            # Anki only loads its sidebar while it's visible; it may have been
            # hidden behind the Tags pane, so load / catch up now.
            sb = browser.sidebar
            if sb.model() is None:
                sb.refresh()
            else:
                sb.refresh_if_needed()

    group.idClicked.connect(show)
    show(1 if conf().get("sidebar_pane") == "tags" else 0)

    # Optional: Ctrl+T jumps to the Tags filter (not needed, just a bonus).
    sc = QShortcut(QKeySequence("Ctrl+T"), browser)
    sc.activated.connect(lambda: (show(1), pane.web.setFocus(), pane.web.eval("lumenTagPane.focus();")))
    browser._lumen_tagpane_sc = sc


def _on_ops(changes, handler) -> None:
    """Tags or notes changed (rename, add/remove tags, import…): refresh counts."""
    if getattr(changes, "tag", False) or getattr(changes, "note_text", False):
        from . import util

        util._fp["val"] = None   # re-check the notes now; the scan only reruns if they really changed
        import aqt

        try:
            b = aqt.dialogs._dialogs["Browser"][1]
        except Exception:
            b = None
        if b is not None and getattr(b, "_lumen_tagpane", None) is not None:
            b._lumen_tagpane.refresh()


def setup() -> None:
    gui_hooks.operation_did_execute.append(_on_ops)
