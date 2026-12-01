"""Your assistant shows you around: a short, guided look at what Lumen can do, right after the welcome tour.

A spotlight moves over the real home screen while your assistant sits beside a small card and explains each part:
asking your assistant (and ⌘K), Explain, Remote and Focus, your decks, Games and Party mode, Schedule, and what's
behind your picture. Replayed, it starts with a hello card first. The top bar's buttons glow when it's their turn,
and the card points at them where they really are: the bar is its own web view, so coach.py measures the buttons
there and hands their places to the home page (lumenCoachBar). Replay it from Tools → Lumen → Show me around, the
⌘K bar, or by asking your assistant "show me around" / "what can you do?".
"""

from __future__ import annotations

import json
import sys

from aqt import gui_hooks, mw

from .util import conf, script_json, set_conf

_pending = {"on": False}
# what glows in the top bar on a card about it ("left": Remote and Focus, which sit together)
HL = {"explain": ".lumen-tray-btn.chat", "avatar": ".lumen-tray-avatar", "left": ".lumen-tray-btn.remote, .lumen-tray-btn.focus"}
# the buttons whose places the cards point at, and More (where they go when the bar is short of room)
BAR = {"explain": ".lumen-tray-btn.chat", "avatar": ".lumen-tray-avatar", "remote": ".lumen-tray-btn.remote",
       "focus": ".lumen-tray-btn.focus", "more": ".lumen-more"}


def data() -> dict:
    from .theme import assistant_info

    a = assistant_info()
    return {
        "name": a.get("name") or "Pip",
        "mac": sys.platform == "darwin",
        "brain": _brain_ready(),
        "cram": _cram_ok(),   # (Cram needs a newer Anki: not promised where it can't run)
        "pic": _has_picture(),   # Focus also softens a picture behind your cards
    }


def _brain_ready() -> bool:
    try:
        from . import brain

        return bool(brain.available())
    except Exception:  # noqa: BLE001
        return False


def _cram_ok() -> bool:
    try:
        from . import cram

        return bool(cram.supported(cram.anki_version()))
    except Exception:  # noqa: BLE001
        return False


def _has_picture() -> bool:
    try:
        from . import background

        return bool(background.active())
    except Exception:  # noqa: BLE001
        return False


def script() -> str:
    """The <script> that starts the walkthrough on the home page being built (a replay)."""
    return ("<script>(function(){function go(){setTimeout(function(){window.lumenCoach && lumenCoach(" + script_json(data()) + ");},"
            " Math.round(700 * ((window.LUMEN && window.LUMEN.motion) || 1)));}"
            "if (document.readyState === 'complete') go(); else addEventListener('load', go, {once: true});})();</script>")


def pending() -> bool:
    if _pending["on"]:
        _pending["on"] = False
        return True
    return False


def start() -> None:
    """Show me around (again): the home page is rebuilt with the walkthrough in it."""
    from . import home

    _pending["on"] = True
    home.reload_fully()
    if mw.state != "deckBrowser":
        mw.moveToState("deckBrowser")
    else:
        mw.deckBrowser.refresh()


def _highlight(which: str) -> None:
    sel = HL.get(which, "")
    # a button tucked into More (lumen-ovf on it or its box) glows as More instead
    js = ("(function(){document.querySelectorAll('.lumen-coach-hl').forEach(function(e){e.classList.remove('lumen-coach-hl')});"
          + (f"document.querySelectorAll({json.dumps(sel)}).forEach(function(e){{if(e.closest('.lumen-ovf'))"
             f"e=document.querySelector('.lumen-more')||e;e.classList.add('lumen-coach-hl')}});" if sel else "")
          + "})();")
    try:
        mw.toolbar.web.eval(js)
    except Exception:  # noqa: BLE001  (no top bar yet)
        pass


# While the welcome tour or the look around is up, the top and bottom bars (their own web views) dim with the page:
# the same scrim, and nothing in them can be pressed halfway through. On a card about the top bar, a hole in the bar's
# scrim follows the lit button there (the page's spotlight, carried up into the bar) on a critically damped spring.
# lumenCcDim(mode): "" (gone), "tour", "tour see" (the theme step: lifted, like the page's), "coach".
_DIM_CSS = (
    "#lumen-cc-dim{position:fixed;inset:0;z-index:2147483600;pointer-events:none;visibility:hidden;opacity:0;"
    "transition:opacity 260ms ease,visibility 0s linear 260ms,background-color 300ms ease,backdrop-filter 300ms ease}"
    "#lumen-cc-dim.on{visibility:visible;opacity:1;pointer-events:auto;"
    "transition:opacity 320ms ease-out,background-color 300ms ease,backdrop-filter 300ms ease}"
    "#lumen-cc-dim.tour{background:rgba(8,10,18,.32);-webkit-backdrop-filter:blur(4px) saturate(120%);backdrop-filter:blur(4px) saturate(120%)}"
    "#lumen-cc-dim.on.see{opacity:.35;transition:opacity 360ms ease}"
    "#lumen-cc-dim>i{position:fixed;left:50%;top:50%;width:0;height:0;border-radius:999px;opacity:0;transition:opacity 300ms ease;"
    "box-shadow:0 0 0 200vmax rgba(8,10,14,.48)}"
    "#lumen-cc-dim.coach>i{opacity:1}"
    "@media (prefers-reduced-motion:reduce){#lumen-cc-dim,#lumen-cc-dim.on,#lumen-cc-dim.on.see,#lumen-cc-dim>i{transition:none}}"
    "@media (prefers-reduced-transparency:reduce){#lumen-cc-dim.tour{background:rgba(8,10,18,.5);-webkit-backdrop-filter:none;backdrop-filter:none}}"
    "@media (prefers-contrast:more){#lumen-cc-dim>i{box-shadow:0 0 0 200vmax rgba(0,0,0,.7)}}"
)
_DIM_JS = ("window.lumenCcDim||(window.lumenCcDim=function(mode){"
           "var d=document.getElementById('lumen-cc-dim');"
           "if(!d){if(!mode||!document.body)return;var c=document.createElement('style');c.id='lumen-cc-dim-css';c.textContent=__CSS__;"
           "document.head.appendChild(c);d=document.createElement('div');d.id='lumen-cc-dim';d.setAttribute('aria-hidden','true');"
           "d.appendChild(document.createElement('i'));document.body.appendChild(d);void d.offsetWidth;"   # (its first frame is the clear one)
           "d._h={c:null,v:{x:0,y:0,w:0,h:0},raf:0,t:0};}"
           "d.className=mode?'on '+mode:'';"
           "var H=d._h,hole=d.firstChild,K=['x','y','w','h'];"
           # the lit buttons' box (Remote and Focus together), a little bigger so their own glow shows
           "function lit(){var r=null;document.querySelectorAll('.lumen-coach-hl').forEach(function(e){var b=e.getBoundingClientRect();"
           "if(!b.width||!b.height)return;r=r?{l:Math.min(r.l,b.left),t:Math.min(r.t,b.top),r:Math.max(r.r,b.right),b:Math.max(r.b,b.bottom)}"
           ":{l:b.left,t:b.top,r:b.right,b:b.bottom};});return r&&{x:r.l-5,y:r.t-5,w:r.r-r.l+10,h:r.b-r.t+10};}"
           "function put(c){var s=hole.style;if(!c){s.left='50%';s.top='50%';s.width=s.height='0';return;}"
           "s.left=c.x+'px';s.top=c.y+'px';s.width=c.w+'px';s.height=c.h+'px';}"
           # each frame: toward the lit box (it grows from its centre, and closes back into it), from where it is now
           "function step(now){var on=/\\bcoach\\b/.test(d.className),g=on?lit():null;"
           "if(!g&&!H.c){H.raf=0;put(null);return;}"
           "if(!g)g={x:H.c.x+H.c.w/2,y:H.c.y+H.c.h/2,w:0,h:0};"
           "if(!H.c){H.c={x:g.x+g.w/2,y:g.y+g.h/2,w:0,h:0};H.v={x:0,y:0,w:0,h:0};H.t=now;}"
           "var dt=Math.min(1/30,Math.max(0,(now-H.t)/1000)),w=2*Math.PI/0.38,done=true;H.t=now;"
           "var red=matchMedia('(prefers-reduced-motion: reduce)').matches;"
           "K.forEach(function(k){if(red){H.c[k]=g[k];H.v[k]=0;return;}"
           "H.v[k]+=(-2*w*H.v[k]-w*w*(H.c[k]-g[k]))*dt;H.c[k]+=H.v[k]*dt;"
           "if(Math.abs(H.c[k]-g[k])<0.3&&Math.abs(H.v[k])<3){H.c[k]=g[k];H.v[k]=0;}else done=false;});"
           "if(done&&g.w===0){H.c=null;}put(H.c);"
           "H.raf=(on&&g.w)||H.c?requestAnimationFrame(step):0;}"
           "if(!H.raf)H.raf=requestAnimationFrame(function(t){H.t=t;step(t);});});")


def dim(mode: str) -> None:
    """The top and bottom bars' scrim (see above): "" lifts it."""
    js = _DIM_JS.replace("__CSS__", json.dumps(_DIM_CSS)) + f"lumenCcDim({json.dumps(mode)});"
    for view in (getattr(getattr(mw, "toolbar", None), "web", None), getattr(mw, "bottomWeb", None)):
        if view is None:
            continue
        try:
            view.eval(js)
        except Exception:  # noqa: BLE001  (a bar being rebuilt)
            pass


def clear() -> None:
    """No tour and no look around on screen any more: the glow and the bars' scrim go."""
    _highlight("")
    dim("")


# Each button's box in the top bar's page, "more" when it's tucked into More, or null when it isn't showing.
_BAR_JS = ("JSON.stringify((function(s){var o={};for(var k in s){var e=document.querySelector(s[k]),r=e&&e.getBoundingClientRect();"
           "o[k]=!e?null:e.closest('.lumen-ovf')?'more':(r.width>0&&r.height>0&&getComputedStyle(e).visibility!=='hidden')"
           "?[r.left,r.top,r.right,r.bottom]:null;}return o;})(%s))")


def to_page(box, src_zoom: float, dst_zoom: float, src_to_dst_x: float):
    """A box in the top bar's page -> its centre x in the home page's coordinates ("more" and None stay as they are).
    src_to_dst_x: how far right the top bar's left edge is of the home page's, in screen pixels."""
    if not isinstance(box, list) or len(box) != 4:
        return box if box == "more" else None
    cx = (box[0] + box[2]) / 2 * (src_zoom or 1.0)
    return round((cx + src_to_dst_x) / (dst_zoom or 1.0), 1)


def measure_bar() -> None:
    """Hand the home page where the top bar's buttons are (lumenCoachBar), so the cards point at them."""
    from aqt.qt import QPoint

    tb = getattr(getattr(mw, "toolbar", None), "web", None)
    web = mw.web
    if tb is None or web is None:
        return

    def took(raw) -> None:
        try:
            boxes = json.loads(raw) if isinstance(raw, str) else {}
        except ValueError:
            boxes = {}
        try:
            shown = tb.isVisible() and tb.width() > 0
            dx = (tb.mapToGlobal(QPoint(0, 0)).x() - web.mapToGlobal(QPoint(0, 0)).x()) if shown else 0
            zt, zw = tb.zoomFactor(), web.zoomFactor()
        except RuntimeError:  # (a view was deleted meanwhile)
            return
        out = {k: (to_page(boxes.get(k), zt, zw, dx) if shown else None) for k in BAR}
        try:
            web.eval(f"window.lumenCoachBar && lumenCoachBar({json.dumps(out)});")
        except Exception:  # noqa: BLE001
            pass

    try:
        tb.evalWithCallback(_BAR_JS % json.dumps(BAR), took)
    except Exception:  # noqa: BLE001  (the bar is being rebuilt)
        pass


def on_js(handled, message: str, context):
    if not message.startswith("lumen:coach:"):
        return handled
    from aqt.deckbrowser import DeckBrowser

    if not isinstance(context, DeckBrowser):   # only the home screen's walkthrough (it changes nothing but a glow)
        return (True, None)
    cmd, _, arg = message[len("lumen:coach:"):].partition(":")
    if cmd == "hl":
        _highlight(arg if arg in HL else "")
        dim("coach")
    elif cmd == "bar":
        measure_bar()
    elif cmd == "done":   # finished, skipped, or "Not now" on the welcome tour's last step
        clear()
        if not conf().get("coached"):
            set_conf(coached=True)
    return (True, None)


def setup() -> None:
    gui_hooks.webview_did_receive_js_message.append(on_js)
    gui_hooks.state_did_change.append(lambda new, _old: new == "deckBrowser" or clear())
    # a full rebuild of the home page ends a look around or a tour on it without a word (a replay, a theme switch):
    # the bars mustn't keep its glow or its scrim. (In-place updates don't come through here, so a live card keeps
    # its glow; a tour or a look around in the new page lights and dims again itself.)
    gui_hooks.deck_browser_will_render_content.append(lambda *_a: clear())
