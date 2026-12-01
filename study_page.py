"""The page between the home screen and the cards (Anki's "overview"). For Cram's session deck it is
calmer: the cram's name, no Schedule… button, and when today's batch is done a quiet finale ("Today's
cram is done", Cram 20 more, Back home) instead of Anki's congratulations."""

from __future__ import annotations

import time

from aqt import gui_hooks, mw

from .util import conf, script_json

# the quiet "Schedule…" button under Start studying (lumen.js draws it; the rest of the page is styled in lumen.css)
_CSS = """<style>
.sp-more { margin-top: 16px; }
.study-pg > :nth-child(8) { animation-delay: calc(500ms * var(--l-motion, 1)); }
.sp-fin-ic { width: 56px; height: 56px; margin: 4px auto 14px; border-radius: 18px; display: grid; place-items: center; color: var(--l-accent); background: var(--l-accent-soft); }
.sp-fin-ic svg { width: 28px; height: 28px; }
.sp-fin .sp-title { font-size: clamp(28px, 4.4vw, 40px); }
.sp-fin .sp-sub { font-variant-numeric: tabular-nums; }
.sp-fin .sp-empty-b { margin-top: 26px; }
html.lumen:not(.lumen-reviewer) .sp-fin .sp-empty-b button { transition: transform 100ms ease-out, filter 160ms ease, background-color 160ms ease; }
html.lumen:not(.lumen-reviewer) .sp-fin .sp-empty-b button:active { transform: scale(.97); }
html.lumen:not(.lumen-reviewer) .sp-fin .sp-empty-b button.pri:hover { filter: brightness(1.06); }
html.lumen:not(.lumen-reviewer) .sp-fin .sp-empty-b button:focus-visible { outline: 2px solid var(--l-accent); outline-offset: 2px; }
.sp-cram-note { margin-top: 18px; font-size: 12.5px; color: var(--l-text-3); }
html.lumen:not(.lumen-reviewer) button.sp-postpone { all: unset; box-sizing: border-box; display: inline-flex; align-items: center; height: 28px;
  padding: 0 12px; border-radius: 999px; font-size: 13px; font-weight: 600; color: var(--l-text-2); cursor: default;
  transition: background-color 160ms ease, color 160ms ease, transform 90ms ease-out; }
html.lumen:not(.lumen-reviewer) button.sp-postpone:hover { background: var(--l-surface-hover); color: var(--l-text); }
html.lumen:not(.lumen-reviewer) button.sp-postpone:active { transform: scale(.97); }
html.lumen:not(.lumen-reviewer) button.sp-postpone:focus-visible { outline: 2px solid var(--l-accent); outline-offset: 2px; }
@media (prefers-contrast: more) { html.lumen:not(.lumen-reviewer) button.sp-postpone { color: var(--l-text); text-decoration: underline; } }
@media (prefers-reduced-motion: reduce) { html.lumen:not(.lumen-reviewer) button.sp-postpone { transition: none; } }
</style>"""


def _avg_seconds(did: int) -> float:
    """Typical seconds per review in this deck (last 30 days), for the time estimate."""
    try:
        dids = ",".join(str(int(d)) for d in mw.col.decks.deck_and_child_ids(did))
        since = (int(time.time()) - 30 * 86400) * 1000
        n = mw.col.db.scalar(f"select count() from cards where did in ({dids})") or 0
        if n > 3000:
            # a big deck: walk the last 30 days of reviews and look each card up, rather than
            # every card's whole history (same rows, so the same average)
            sql = ("select avg(r.time) from revlog r cross join cards c on c.id = r.cid"
                   f" where r.id > {since} and r.time > 0 and c.did in ({dids})")
        else:
            sql = ("select avg(r.time) from revlog r join cards c on c.id = r.cid"
                   f" where c.did in ({dids}) and r.id > {since} and r.time > 0")
        try:   # (Cram's after-exam credits have no time of their own; keep them out anyway)
            from . import cram

            sql += cram.credited_sql(cram.credited_ranges(mw.col), "r.")
        except Exception:
            pass
        row = mw.col.db.first(sql)
        if row and row[0]:
            return max(3.0, min(60.0, row[0] / 1000))
    except Exception:
        pass
    return 9.0


def _overdue(did: int) -> int:
    from . import takebreak

    try:
        return takebreak.overdue(mw.col, {"kind": "deck", "did": did})
    except Exception:
        return 0


def _movable(did: int) -> bool:
    """Whether the deck (with its subdecks) has any reviews Postpone could move (queue 2 or 3)."""
    from . import takebreak

    try:
        where = takebreak._scope_where(mw.col, {"kind": "deck", "did": did})
        return bool(mw.col.db.scalar(f"select 1 from cards where {where} limit 1"))
    except Exception:
        return False


def _pl(n: int, word: str) -> str:
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def _cram_page(col, did: int, total: int) -> dict:
    """What the study page shows for Cram's session deck (spec 9.5): its name while cards are left, then
    the finale: cards coming back within 20 minutes, or today's cram done with what's next."""
    from . import cram

    act = cram.active(col)
    label = (act or {}).get("label") or "Your"
    out = {"title": f"{label} cram", "back": "Back home", "finale": False, "waiting": 0, "primary": None, "body": ""}
    if total:
        out["sub"] = f"{_pl(total, 'card')} to practise"
        return out
    out["finale"] = True
    waiting = int(col.db.scalar("select count() from cards where did = ? and queue = 4", did) or 0)
    if waiting:
        verb = "comes" if waiting == 1 else "come"
        out.update(waiting=waiting, title=f"{_pl(waiting, 'card')} {verb} back within 20 minutes",
                   body="Your schedule doesn't change while you cram.", primary={"verb": "keep", "text": "Keep going"})
        return out
    out["title"] = "Today's cram is done"
    if act is None:
        return out
    try:
        p = cram._plan_today(col, act)
    except Exception:
        return out
    left = int(p["days_left"])
    tail = "Good luck today." if left <= 0 else "Good luck tomorrow." if left == 1 else f"{left} days to go."
    out["body"] = f"{_pl(int(p['done']), 'card')} today. {tail}"
    if p["pool"]:
        if int(p["left"]) > 0:
            out["primary"] = {"verb": "keep", "text": f"Keep going · {int(p['left']):,} left today"}
        else:
            out["primary"] = {"verb": "more", "text": "Cram 20 more"}
    return out


def _cram_js(verb: str) -> None:
    """The cram finale's buttons: lumen:study:cram:more / keep / home."""
    from . import cram

    if verb == "home":
        mw.moveToState("deckBrowser")   # (leaving the session deck sends its cards home)
    elif verb == "more":
        cram.start_session(mw, "more")
    elif verb == "keep":
        try:
            did = int(mw.col.decks.get_current_id())
            waiting = cram.is_cram_deck(did) and mw.col.db.scalar("select 1 from cards where did = ? and queue = 4 limit 1", did)
        except Exception:
            waiting = False
        if waiting:   # the same batch: its cards come back when they're due
            mw.moveToState("review")
        else:
            cram.start_session(mw, "normal")


def on_js(handled, message: str, context):
    if message.startswith("lumen:study:cram:"):
        from aqt.overview import Overview

        if isinstance(context, Overview) and mw.col is not None:
            _cram_js(message[len("lumen:study:cram:"):])
        return (True, None)
    if message != "lumen:study:postpone":
        return handled
    from aqt.overview import Overview

    if not isinstance(context, Overview) or mw.col is None:   # only the study page's own button
        return (True, None)
    from . import takebreak

    # this deck and its subdecks, in Catch up when it has overdue reviews to spread
    takebreak.open_auto({"kind": "deck", "did": int(mw.col.decks.current()["id"])})
    return (True, None)


def on_render(overview, content) -> None:
    if not conf().get("restyle_ui", True):
        return
    col = mw.col
    deck = col.decks.current()
    did = int(deck["id"])
    new, lrn, rev = col.sched.counts()
    node = col.sched.deck_due_tree(did)
    buried = {}
    if node is not None and col.v3_scheduler():
        buried = {"new": node.new_count - new, "lrn": node.learn_count - lrn, "rev": node.review_count - rev}
    parts = deck["name"].split("::")
    total = new + lrn + rev
    data = {
        "name": parts[-1],
        "path": parts[:-1],
        "counts": {"new": new, "lrn": lrn, "rev": rev},
        "buried": buried,
        "minutes": round(total * _avg_seconds(did) / 60) if total else 0,
        "filtered": bool(deck.get("dyn")),
        "empty": not col.decks.card_count(did, include_subdecks=True),
    }
    # Schedule… for this deck and its subdecks (takebreak.py): only when it has reviews that could move
    data["postpone"] = not data["empty"] and _movable(did)
    data["overdue"] = _overdue(did) if data["postpone"] else 0
    data["cram"] = None
    try:
        from . import cram

        if cram.is_cram_deck(did, col):   # Cram's session deck: no Schedule…, and a calm finale
            data["postpone"] = False
            data["cram"] = _cram_page(col, did, total)
    except Exception as e:
        print("Lumen: cram study page skipped:", repr(e))
    content.deck = ""
    content.table = (
        _CSS + '<div id="lumen-study" class="study-pg"></div>'
        f"<script>lumenStudyPage(document.getElementById('lumen-study'), {script_json(data)});</script>"
    )


def _patch_finished_screen() -> None:
    """Empty or finished decks: show Lumen's study page (with its "nothing to study"
    state) instead of Anki's separate congrats page, so the flow stays on pages Lumen
    renders. Falls back to Anki's page if anything goes wrong."""
    import html

    from aqt.overview import Overview, OverviewContent

    original = Overview._show_finished_screen

    def finished(self) -> None:
        if not conf().get("restyle_ui", True):
            return original(self)
        try:
            deck = self.mw.col.decks.current()
            content = OverviewContent(deck=deck["name"], shareLink="", desc=self._desc(deck), table="")
            gui_hooks.overview_will_render_content(self, content)
            content.deck = html.escape(content.deck)
            self.web.stdHtml(self._body % content.__dict__, css=["css/overview.css"],
                             js=["js/vendor/jquery.min.js"], context=self)
        except Exception:
            original(self)

    Overview._show_finished_screen = finished


def setup() -> None:
    gui_hooks.overview_will_render_content.append(on_render)
    gui_hooks.webview_did_receive_js_message.append(on_js)
    _patch_finished_screen()
