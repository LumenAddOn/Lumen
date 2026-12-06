"""The Explain sidebar: Google / ChatGPT / Claude / OpenEvidence in one glass bubble.

  ╭ header (a clear web view, on the top bar's centre line) ──────────╮
  │ (Google|ChatGPT|Claude|OpenEvidence)      (Explain card) ⋯  ✕    │
  │ ╭──────────────────────────────────────────────────────────────╮ │
  │ │ google.com / chatgpt.com / claude.ai / openevidence.com: the │ │
  │ │ real sites, signed in with your own account. No API key.     │ │
  │ ╰──────────────────────────────────────────────────────────────╯ │
  ╰──────────────────────────────────────────────────────────────────╯
It floats inside the window's right edge (see "the bubble" below): it comes out of the top bar's Explain button,
and you resize it by dragging its left edge.
This is separate from your study assistant (whose AI is set up in Profile).
Nothing is sent automatically: "Explain card" puts a well-phrased question
about the card in the site's message box; you press Enter. Select words on the card and
right-click (or press Ctrl+Shift+L) to ask about just that part.
"""

from __future__ import annotations

import json
import os
import re
import time
import traceback
from urllib.parse import quote_plus

from aqt import gui_hooks, mw
from aqt.qt import (
    QApplication,
    QBrush,
    QColor,
    QElapsedTimer,
    QEvent,
    QImage,
    QLinearGradient,
    QMenu,
    QObject,
    QPainter,
    QPainterPath,
    QPen,
    QPoint,
    QPointF,
    QRadialGradient,
    QRect,
    QRectF,
    QSize,
    QStackedWidget,
    QTimer,
    QTransform,
    Qt,
    QUrl,
    QWidget,
    pyqtSignal,
)
from aqt.utils import openLink, tooltip
from aqt.webview import AnkiWebView

from . import ai, brain
from . import side_geom as G
from .background import _blur
from .theme import head_snippet
from .util import WEB, conf, key_label, set_conf, theme_colors, window_theme


def _colors() -> tuple:
    """The colours of what's beside the bubble: Lumen's theme in Lumen's look, Anki's own light or dark in Anki's
    own look (util.window_theme)."""
    return theme_colors(window_theme())


def _canvas() -> str:
    """The colour under the pages: Lumen's theme's background in Lumen's look, Anki's own window colour in Anki's."""
    from .util import look_on

    if look_on():
        from .theme import canvas_color

        return canvas_color()
    try:
        from aqt import colors
        from aqt.theme import theme_manager

        return theme_manager.var(colors.CANVAS)
    except Exception:  # noqa: BLE001
        return _colors()[0]


def _picture():
    """Lumen's picture behind the pages, or None (none chosen, or Anki's own look, whose screens show none)."""
    from . import background
    from .util import look_on

    return background.active() if look_on() else None

SITES = {   # in this order everywhere (Google first: it needs no sign-in); the first is the main site until you pick one
    "google": "https://www.google.com/",
    "chatgpt": "https://chatgpt.com/",
    "claude": "https://claude.ai/new",
    "openevidence": "https://www.openevidence.com/",
}
SITE_NAMES = {"claude": "Claude", "chatgpt": "ChatGPT", "google": "Google", "openevidence": "OpenEvidence"}
DEFAULT_SITES = ("google", "chatgpt", "claude")   # before you pick (OpenEvidence is for healthcare professionals: you add it)
# OpenEvidence (the idea came from the "Open Evidence" add-on on AnkiWeb; no code from it): no documented link
# carries a question, so Lumen fills in the question box it finds on the page (FILL_JS), and it has no documented
# sign-in cookie, so Lumen doesn't track its sign-in: it's always offered, and the page shows its own sign-in.
OWN_SIGNIN = {"openevidence"}
# Which sites you're signed into, from the sidebar's own cookies: only the names below are looked at
# (never their values), and nothing leaves this computer. Unknown or changed names just mean "show them all".
_SIGNIN = {
    "claude": ("claude.ai", {"sessionKey"}),
    "chatgpt": ("chatgpt.com", {"__Secure-next-auth.session-token", "__Secure-next-auth.session-token.0"}),
    "google": ("google.com", {"SID", "__Secure-1PSID", "__Secure-3PSID"}),
}
# The question box of a page Lumen knows little about: the one you're in, else the biggest visible one (a text
# area, a rich editor, or a search or "ask" field: never a sign-in field). Its text is set the way typing sets it,
# so the page notices; nothing is pressed or sent. Returns false when there's no box (still loading, or signed out).
FILL_JS = r"""(function(t){
function ok(e){if(!e||e.disabled||e.readOnly)return false;var r=e.getBoundingClientRect(),cs=getComputedStyle(e);
 if(r.width<40||r.height<16||cs.visibility==='hidden'||cs.display==='none'||!e.getClientRects().length)return false;
 if(e.tagName==='TEXTAREA'||e.isContentEditable)return true;
 if(e.tagName!=='INPUT')return false;var ty=(e.type||'text').toLowerCase();
 if(ty==='search')return true;
 return ty==='text'&&/ask|question|search|query/i.test([e.placeholder,e.name,e.id,e.getAttribute('aria-label')].join(' '));}
var a=document.activeElement;while(a&&a.shadowRoot&&a.shadowRoot.activeElement)a=a.shadowRoot.activeElement;
if(a&&a.isContentEditable)while(a.parentElement&&a.parentElement.isContentEditable)a=a.parentElement;
var el=ok(a)?a:null;
if(!el){var best=0;[].forEach.call(document.querySelectorAll('textarea,[contenteditable=""],[contenteditable=true],[contenteditable=plaintext-only],input'),function(e){
 if(e.parentElement&&e.parentElement.isContentEditable)return;if(!ok(e))return;
 var r=e.getBoundingClientRect(),s=r.width*r.height;if(s>best){best=s;el=e;}});}
if(!el)return false;
el.focus();
if(el.tagName==='INPUT')t=t.replace(/\s*\n+\s*/g,' ');
if(el.isContentEditable){var cur=el.innerText||'';if(cur.trim())t='\n\n'+t;
 var s=getSelection();s.selectAllChildren(el);s.collapseToEnd();
 if(!document.execCommand('insertText',false,t)){el.textContent=cur+t;el.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:t}));}
 return true;}
var cur=el.value||'';if(cur.trim())t=(el.tagName==='INPUT'?' ':'\n\n')+t;
var proto=el.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;
Object.getOwnPropertyDescriptor(proto,'value').set.call(el,cur+t);
el.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:t}));
el.dispatchEvent(new Event('change',{bubbles:true}));
try{el.setSelectionRange(el.value.length,el.value.length);}catch(e){}
return true;})(%s)"""

_dock: "SideDock | None" = None
LOGIN = {"claude": "https://claude.ai/login", "chatgpt": "https://chatgpt.com/auth/login"}


# ----------------------------------------------------------------- when something goes wrong
# Every problem between the Explain button and the site is written to Anki's console (once of each kind), never
# swallowed in silence. (Not to stderr: Anki turns anything written there into an error window.) If the floating
# bubble itself can't be shown, Explain switches to the classic side panel and remembers it; Profile > Explain >
# Explain panel switches back.
_logged: set = set()


def _is_google(host: str) -> bool:
    """google.com, google.de, www.google.co.uk... (and the test stand-in Lumen's own checks use: ai.GOOGLE's host)"""
    h = host.lower()
    return h == QUrl(ai.GOOGLE).host() or bool(re.match(r"^(www\.)?google\.[a-z.]{2,6}$", h))


def log(where: str, err=None) -> None:
    key = (where, type(err).__name__ if isinstance(err, BaseException) else str(err)[:120])
    if key in _logged:
        return
    _logged.add(key)
    if isinstance(err, BaseException):
        detail = "".join(traceback.format_exception(type(err), err, err.__traceback__)).rstrip()
    else:
        detail = str(err or "")
    try:
        print(f"Lumen Explain: {where}: {detail}", flush=True)
    except Exception:  # noqa: BLE001  (no console at all)
        pass


def panel_mode() -> str:
    """'bubble' (the floating glass bubble: the default) or 'classic' (a plain side panel). Profile > Explain."""
    return "classic" if conf().get("side_panel") == "classic" else "bubble"


def set_panel_mode(mode: str, reason: str = "") -> None:
    """Your choice in Profile, or the switch Lumen makes by itself when the bubble didn't show (`reason`)."""
    mode = "classic" if mode == "classic" else "bubble"
    set_conf(side_panel=mode, side_panel_auto=reason[:300] if mode == "classic" else "")
    if _dock is not None:
        _dock.set_classic(mode == "classic")


# ----------------------------------------------------------------- your sites, and whether you're signed in
# One on-disk browser profile for the sidebar (it keeps you signed in between sessions). It's made shortly
# after Anki starts, so Profile and the welcome tour already know which sites you're signed into.
_web: dict = {"profile": None, "seen": {k: set() for k in SITES}, "listeners": [], "soon": False}


def profile_dir() -> str:
    """Where the sidebar's browser profile lives: next to your Anki profiles, not in Lumen's folder.
    On Windows its files stay open while Anki runs, and inside the add-on folder that made Anki's
    update (which moves user_files aside) fail."""
    return os.path.join(mw.pm.base, "lumen", "webprofile")


def _move_old_profile(path: str) -> None:
    """Older versions kept it in user_files/webprofile: move it once, so you stay signed in."""
    try:
        old = os.path.join(mw.addonManager.addonsFolder(__name__.split(".")[0]), "user_files", "webprofile")
        if os.path.isdir(old) and not os.path.exists(path):
            import shutil

            os.makedirs(os.path.dirname(path), exist_ok=True)
            shutil.move(old, path)
    except Exception:  # noqa: BLE001  (a fresh profile just means signing in again)
        pass


def web_profile():
    if _web["profile"] is None:
        from aqt.qt import QApplication, QWebEngineProfile

        path = profile_dir()
        _move_old_profile(path)
        os.makedirs(path, exist_ok=True)
        p = QWebEngineProfile("lumen-ai-web", QApplication.instance())   # (outlives the pages that use it)
        p.setPersistentStoragePath(path)
        p.setCachePath(os.path.join(path, "cache"))
        p.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)
        # Some sign-in pages refuse anything that says "QtWebEngine".
        p.setHttpUserAgent(re.sub(r"\s*QtWebEngine/\S+", "", p.httpUserAgent()))
        _web["profile"] = p
        store = p.cookieStore()
        store.cookieAdded.connect(lambda c: _cookie(c, True))
        store.cookieRemoved.connect(lambda c: _cookie(c, False))
        store.loadAllCookies()
    return _web["profile"]


def _cookie(c, added: bool) -> None:
    try:
        name, domain = bytes(c.name()).decode("latin-1"), (c.domain() or "").lstrip(".")
    except Exception:  # noqa: BLE001
        return
    for site, (dom, names) in _SIGNIN.items():
        if name in names and (domain == dom or domain.endswith("." + dom)):
            (_web["seen"][site].add if added else _web["seen"][site].discard)(name)
            if not _web["soon"]:   # a sign-in changes a few cookies at once: one update
                _web["soon"] = True
                QTimer.singleShot(250, _signins_changed)


def _tell() -> None:
    for cb in list(_web["listeners"]):
        try:
            cb()
        except RuntimeError:   # its window is gone
            unlisten(cb)


def _signins_changed() -> None:
    _web["soon"] = False
    if _dock is not None:
        _dock.signed_now()
        _dock.push_state()
    _tell()


def listen(cb) -> None:
    if cb not in _web["listeners"]:
        _web["listeners"].append(cb)


def unlisten(cb) -> None:
    if cb in _web["listeners"]:
        _web["listeners"].remove(cb)


def chosen_sites() -> list:
    """The sites you picked (in the welcome tour or Profile → Explain sidebar)."""
    v = conf().get("explain_sites")
    sites = [s for s in SITES if isinstance(v, list) and s in v]
    return sites or list(DEFAULT_SITES)


def primary() -> str:
    """The site Explain opens on, every time (switching tabs in the sidebar doesn't change it)."""
    p, sites = conf().get("side_tab") or "", chosen_sites()
    return p if p in sites else sites[0]


def signed_in(site: str) -> bool:
    """Signed in to this site in the sidebar (Google needs no sign-in; OpenEvidence's isn't tracked)."""
    if site not in LOGIN:
        return True
    return bool(_web["seen"].get(site)) or site in (conf().get("explain_trust") or [])


def state() -> dict:
    """For Profile and the welcome tour."""
    return {"sites": chosen_sites(), "primary": primary(), "signed": {s: signed_in(s) for s in SITES},
            "own": sorted(OWN_SIGNIN)}


def set_sites(sites: list, main: str) -> None:
    sites = [s for s in SITES if s in (sites or [])] or list(DEFAULT_SITES)
    set_conf(explain_sites=sites, side_tab=main if main in sites else sites[0])
    if _dock is not None:
        if _dock.tab not in sites:
            _dock.show_tab(primary())
        _dock.push_state()
    _tell()


def trust(site: str) -> None:
    """"Already signed in?" (in case a site renames the cookie Lumen looks for): take your word for it."""
    if site in LOGIN:
        t = [x for x in (conf().get("explain_trust") or []) if x in LOGIN]
        set_conf(explain_trust=sorted(set(t) | {site}))
        if _dock is not None:
            _dock.signed_now()
            _dock.push_state()
        _tell()


def can_sign_in(site: str) -> bool:
    """A site Profile and the welcome tour can open for you to sign in (Claude, ChatGPT, OpenEvidence)."""
    return site in LOGIN or site in OWN_SIGNIN


def sign_in(site: str) -> None:
    """Open the sidebar on this site's sign-in page (you sign in there, with your own account). OpenEvidence:
    its own page, which shows its sign-in when you need one."""
    if not can_sign_in(site):
        return
    if _dock is None or not _dock.isVisible():
        toggle()
    _dock.show_tab(site)
    if site in LOGIN:   # (OpenEvidence: its page as it is, which shows its sign-in when you need one)
        _dock._site_view(site).setUrl(QUrl(LOGIN[site]))
    _dock.raise_()


# ----------------------------------------------------------------- the bubble
# Explain is a floating glass bubble inside the window's right edge, not a docked rectangle: its top on the top bar
# capsule's top, so its header row shares the bar's centre line, and 10px in from the right edge and the bottom.
# While the window has room the card area gives up the bubble's width (Anki's three views get a right margin and the
# card re-centres in what's left, so nothing you review is ever under it); in a narrow window it floats over the page.
# The strip the card area gave up is one widget (the "bay") that paints what the page would show there (its colour
# and tint, your picture's slice, the bottom bar's hairline), so the page reads as running on under the bubble, then
# the bubble: a soft shadow, the glass (that strip blurred, under the theme's surface at the thick glass weight, the
# same material as the top bar's capsule), a hairline and the light on its top edge. Inside it: the header (a clear
# web view) and the site, inset by a rim of glass and rounded by four small pieces of glass over its corners.
# It slides in from the window's right edge and back out on one spring you can interrupt, over the page: the card
# area gives up its room once, when the bubble has arrived, and takes it back once, as it starts on its way out
# (a new width every frame meant a new layout of all three views every frame: about 25 fps). Meanwhile what the new
# width moves glides inside the pages on the same spring (lumen.js: lumenSlide), and the bubble itself is drawn
# once and moved. You resize it by dragging its left edge. Everything is drawn in window coordinates (x from the
# window's left, y from the top bar's top), so the bay, the glass and the shadow stay put whatever the widget's own
# geometry is.
_TOK_JS = r"""(function(){var b=document.body;if(!b)return null;var cs=getComputedStyle(b),bg=cs.backgroundColor;
(b.getAnimations?b.getAnimations():[]).forEach(function(a){if(a.transitionProperty==='background-color'){
 var k=a.effect.getKeyframes();if(k.length)bg=k[k.length-1].backgroundColor||bg;}});
var r=document.documentElement,v=function(n){return cs.getPropertyValue(n).trim();};
return {bg:bg,img:(cs.backgroundImage||'').indexOf('radial-gradient')>=0,ta:v('--l-tint-a'),tb:v('--l-tint-b'),
surf:v('--l-surface-solid'),border:v('--l-border'),text:v('--l-text'),bt:cs.borderTopWidth,btc:cs.borderTopColor,
pic:r.classList.contains('lumen-bgimg')};})()"""
SHADOW_PAD = 44   # room around the bubble's shadow image
FADE_MS = 400     # a new look under the bubble cross-fades like the pages do (lumen.css: 400ms)
# the pages' side of the slide (lumen.js): what the room moves glides there on the bubble's spring
_SLIDE_JS = "window.lumenSlide&&lumenSlide.%s(%s)"
# how wide a page has shown itself: [width (-1: not yet), 1 when the browser said it presented a frame at it (else
# only drawn a few frames ago)] (-1: not Lumen's page)
_PAINTED_JS = "window.lumenSlide?lumenSlide.drawn():-1"
# coming in: have the pages' glides come to rest where the new width puts everything? (1, or a page that isn't Lumen's)
_IDLE_JS = "window.lumenSlide&&lumenSlide.idle?lumenSlide.idle():1"


def _pic_sig(img) -> list:
    """A picture, small and grey: 96 by 60 averages of it, to tell whether two looks at the window agree. (Made
    small first, then grey, and read in one go: on a high-resolution screen the whole picture made grey first took
    tens of milliseconds, every look, as the bubble arrived.)"""
    try:
        small = img.scaled(96, 60, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation) \
            .convertToFormat(QImage.Format.Format_Grayscale8)
        bpl = small.bytesPerLine()
        b = small.constBits().asstring(small.sizeInBytes())
        return [b[y * bpl + x] for y in range(60) for x in range(96)]
    except Exception:  # noqa: BLE001
        return []


def _sig_same(a: list, b: list, mean: float = 1.5) -> bool:
    """Two looks at the window that show the same thing, a pixel or so apart at most (text drawn a pixel over, Pip
    breathing): little different on average, and nowhere much. A layout a few pixels wider, or text that wrapped
    again, is different in many places."""
    if not a or len(a) != len(b):
        return False
    d = sorted(abs(x - y) for x, y in zip(a, b))
    return sum(d) / len(d) < mean and d[int(len(d) * 0.95)] < 8


def _sig_far(a: list, b: list) -> bool:
    """Plainly a different picture (a layout that changed, not one a frame or two behind): no point looking again."""
    return not a or len(a) != len(b) or sum(abs(x - y) for x, y in zip(a, b)) / len(a) > 3.0
READY_MS = 900   # (the most the room waits for them, after the bubble has arrived: the page already shows its new
# layout by then, at its new width, so the wait shows nothing)
LOOK_MS = 40   # (and, once they say they have, how often what Qt shows of them is looked at until it has stopped too)
STILL_MS = 100   # (unchanged for this long: its frames can stop coming for a while under load, then bring a last one)
STILL_MAX_MS = 400   # (the most that grows to on a machine whose frames come slowly)
SAME_LOOKS = 5   # (the card's new width shown: how many looks, LOOK_MS apart, before what differs dissolves)
HOLD_MS = 900   # the most the bay waits for the pages to show their width back before it goes anyway
HEARD_MS = 300    # going out, the most the room waits for the pages to hear of it (they answer within a frame or two;
#                   only a page that's slow to run anything takes longer, and its width then mustn't come first)
_OUTSIDE = "the bubble is outside the"   # (a verdict looked at again before it counts: _check_shown)
XFADE_MS = 140   # the window's new layout at its single new width dissolves in over what it showed (text that wraps
#                  again can't glide), once all three views have shown it (at most HOLD_MS)
XF_STEP = 0.034   # (the most of the dissolve one frame moves on: under load, still a few frames of it)
FIRST_MS = 400   # a site's first frame, drawn out of sight before it's shown (_bring_in): the most it's waited for
FIRST_ASK = 40   # (and how often the page is asked whether it has made a frame)
FIRST_WAIT = 1600   # (the most a drawn site waits for the bubble's arrival and the card's dissolve to be over)
# (in Lumen's own script world, which the site's scripts can't see: two animation frames = it has made one)
_FRAME_WORLD = 1
_FIRST_FRAME_JS = "requestAnimationFrame(function(){requestAnimationFrame(function(){window.lumenFramed=1})});0"
_FRAMED_JS = "window.lumenFramed===1"


def _qc(css, fallback: str = "#000") -> QColor:
    """A CSS colour from getComputedStyle (rgb()/rgba()/#hex/named) as a QColor."""
    css = (css or "").strip() if isinstance(css, str) else ""
    m = re.match(r"rgba?\(([^)]+)\)", css)
    if m:
        p = [x.strip() for x in m.group(1).replace("/", ",").replace(" ", ",").split(",") if x.strip()]
        try:
            c = QColor(int(float(p[0])), int(float(p[1])), int(float(p[2])))
            if len(p) > 3:
                c.setAlphaF(max(0.0, min(1.0, float(p[3][:-1]) / 100 if p[3].endswith("%") else float(p[3]))))
            return c
        except (ValueError, IndexError):
            pass
    c = QColor(css)
    return c if c.isValid() else QColor(fallback)


def _path(x: float, y: float, w: float, h: float, r: float) -> QPainterPath:
    """A rounded rectangle with continuous corners (side_geom.continuous_rect)."""
    path = QPainterPath()
    for s in G.continuous_rect(x, y, w, h, r):
        if s[0] == "M":
            path.moveTo(s[1], s[2])
        elif s[0] == "L":
            path.lineTo(s[1], s[2])
        elif s[0] == "C":
            path.cubicTo(s[1], s[2], s[3], s[4], s[5], s[6])
        else:
            path.closeSubpath()
    return path


class _Header(AnkiWebView):
    """The bubble's header row: a clear page, so the glass shows through. (Anki paints a web view's background
    in its canvas colour when the theme changes: this one stays clear.)"""

    def on_theme_did_change(self) -> None:
        super().on_theme_did_change()
        self.page().setBackgroundColor(QColor(0, 0, 0, 0))


class _Wait(QWidget):
    """A site that's still loading: the glass shows through, with a quiet word."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.text = ""

    def paintEvent(self, _ev) -> None:
        if not self.text:
            return
        p = QPainter(self)
        c = QColor(_colors()[1])
        c.setAlpha(150)
        p.setPen(c)
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text)
        p.end()


class _Was(QWidget):
    """What the card area showed just before its single new width, held over it until the card has shown that width,
    then fading out: what wraps again (or moves up or down with it) dissolves into its new place instead of jumping
    there. Clicks go through; a key, a click or a scroll fades it at once."""

    def __init__(self) -> None:
        super().__init__(mw)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.img, self.op, self.sig = None, 1.0, None   # (sig: _pic_sig of img, once it's needed)
        QWidget.hide(self)

    def paintEvent(self, _ev) -> None:
        if self.img is None or self.op <= 0.0:
            return
        p = QPainter(self)
        try:
            p.setOpacity(self.op)
            p.drawImage(QRectF(0, 0, self.width(), self.height()), self.img, QRectF(0, 0, self.img.width(), self.img.height()))
        finally:
            p.end()


class _Poke(QObject):
    """While the card's old picture is up: any key, click or scroll in the app fades it at once."""

    def __init__(self, panel: "SidePanel") -> None:
        super().__init__(panel)
        self.panel = panel

    def eventFilter(self, _obj, ev) -> bool:
        if ev.type() in (QEvent.Type.KeyPress, QEvent.Type.MouseButtonPress, QEvent.Type.Wheel):
            self.panel._xf_go()
        return False


class _Corner(QWidget):
    """One corner of the site page: the bubble's glass, cut by the page's rounded corner (antialiased), and the
    page's hairline. A web page can't round its own view, and a mask on the view would be aliased (stair-stepped),
    so the page stays square and four small pieces of glass sit over its corners. Each is a piece of the bubble's
    own picture (SidePanel.sprite), so it moves with it."""

    def __init__(self, panel: "SidePanel", i: int) -> None:
        super().__init__(panel)
        self.panel, self.i = panel, i
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        try:
            img = self.panel.corner_img(self.i)
            if img is not None:
                p.drawImage(0, 0, img)
        finally:
            p.end()


class SidePanel(QWidget):
    visibilityChanged = pyqtSignal(bool)

    def __init__(self) -> None:
        super().__init__(mw)
        self.setObjectName("LumenSidePanel")
        self.setMouseTracking(True)
        self._views: dict = {}
        self._was_signed = {s: signed_in(s) for s in SITES}
        self._menu_css = ""
        self._open = False
        self._w = float(conf().get("side_w") or (G.DEF_W4 if len(chosen_sites()) > 3 else G.DEF_W))
        self._tok: dict = {}       # what the three views paint (colour, tint, hairline), read from the pages
        self._strip = None         # (key, x0, image): the page's background, replayed for the window's right side
        self._old = None           # the strip before a new look, cross-fading out
        self._glass = None         # (key, image): the strip blurred, under the surface
        self._shadow = None        # (key, image): the bubble's shadow, made for its size
        self._pic = None           # (key, your picture scaled to the window)
        self._src = None           # (path, your picture as it is in its file)
        self._frost_pic = None     # (key, image, rect): your picture frosted as Focus shows it (lumen.css)
        self._snap = None          # (tab, image): what the bubble showed when it last closed (Reduce motion fades it)
        # (read from the main window's page before the first open, _read_media: the header reports only once loaded)
        self._prefs = dict(_media) if _media else {"motion": False, "transparency": False, "contrast": False}
        self._fading = self._prefs["motion"]   # this open or close fades (Reduce motion) or slides: kept until it rests
        self._p, self._v, self._target = 0.0, 0.0, 0.0   # the open/close spring: 0 closed .. 1 open
        self._spring = G.SLIDE
        self._wv, self._wt = 0.0, None                    # the width's spring back after a rubber band
        self._clock = QElapsedTimer()
        self._first = False        # the next spring step is the first since the timer started
        self._fade = QElapsedTimer()
        self._tick = QTimer(self)
        self._tick.setTimerType(Qt.TimerType.PreciseTimer)
        self._tick.timeout.connect(self._step)
        self._overlay = False      # too narrow to reflow: the bubble floats over the page
        self._margin = 0           # the room the card area has given up (all of it, or none: never part of it)
        self._pinned = False       # the pages' tint is pinned to the window's width (from opening until it's gone)
        self._told = False         # the pages are gliding with this slide (lumen.js lumenSlide)
        self._hold = None          # going out: the bay keeps covering from here (window x) until the pages have
        self._hold_t = QElapsedTimer()   # painted their width back (at most HOLD_MS)
        self._asking = self._ask_n = 0   # (answers still to come from the pages about that, and which round)
        self._shown: dict = {}     # (each view: how many times Qt has shown its page; _watch_surface)
        self._unheard = self._waiting = self._ack_n = 0   # (going out: the pages still to hear of it; _tell_pages)
        self._seen: dict = {}      # (each view: that count when its page said it had drawn its new width)
        self._sprites: dict = {}   # what's drawn once and moved: the bubble, its shadow, its corners (see sprite)
        self._warm_t = QTimer(self)
        self._warm_t.setSingleShot(True)
        self._warm_t.timeout.connect(self._warm)
        self._drag = None          # (pointer x at press, width at press)
        self._hover = 0.0          # the edge's grabber (0..1)
        self._header_loaded = False
        self._bub = QRectF()       # the bubble, in window coordinates
        self._bayx = mw.width()
        self._on = False           # the pointer is on the left edge (you can drag it)
        self.classic = panel_mode() == "classic"   # a plain side panel: no slide, no glass corners (Profile > Explain)
        self._watch = 0            # the check that the bubble really is on screen after it opens (_check_shown)
        self._gw = None            # Google: the AI Mode load being watched (_open_google)
        self._was = None           # (the card's picture from before its single new width, dissolving out: _xf_take)
        self._xf = 0               # (0: none, 1: held until the card has shown its new width, 2: fading)
        self._xf_t = QElapsedTimer()
        self._xf_looked = QElapsedTimer()   # (since the held picture was last compared with what's under it)
        self._xf_looks = 0
        self._ready_shot = self._ready_ref = None   # (_ready_look: the last look at the views as the room waits, and
        # the first of the looks since which they haven't changed)
        self._xf_ok = self._xf_asking = False
        self._xf_n = 0
        self._xf_p = 0.0           # (how far the dissolve is: 0..1)
        self._poke = _Poke(self)
        mw.web.loadStarted.connect(lambda: self._xf_end())   # (a new page: its old picture means nothing now)
        QWidget.hide(self)

        self.header = _Header(parent=self, title="lumen side header")
        self.header.resize(int(self._w), G.HEAD)   # (its real size from the start, not 100x30: see _site_view)
        self.header.setProperty("lumenClear", True)   # (theme.paint_view leaves it clear)
        self.header.hide()
        self.header.loadFinished.connect(lambda _ok: QTimer.singleShot(60, self._header_ready))
        self.header.set_bridge_command(self.on_bridge, self)
        self.header.page().setBackgroundColor(QColor(0, 0, 0, 0))
        self.header.stdHtml(
            "",
            css=[f"{WEB}/lumen.css", f"{WEB}/side.css"],
            js=[f"{WEB}/lumen.js", f"{WEB}/side.js"],
            head=head_snippet("lumen-page lumen-side-header lumen-nobg", None, theme=window_theme()),   # (no picture: it's on glass)
            context=self,
        )
        self.stack = QStackedWidget(self)
        self.stack.setStyleSheet("QStackedWidget { background: transparent; border: 0; }")
        self._wait = _Wait(self.stack)
        self.stack.addWidget(self._wait)
        self.corners = [_Corner(self, i) for i in range(4)]
        mw.installEventFilter(self)
        for v in (mw.toolbar.web, mw.web, mw.bottomWeb):
            v.installEventFilter(self)   # (the bars change height between screens: the bay's bands follow)
            v.loadFinished.connect(lambda _ok: self._reread())
        self.apply_theme()
        self.tab = primary()
        self.show_tab(self.tab)

    # ------------------------------------------------------------- what the rest of Lumen asks
    def isVisible(self) -> bool:   # open, or opening (closing counts as closed)
        return self._open

    def widget(self):   # (background.py repaints "the sidebar's painted picture" through this)
        return self

    def _header_ready(self) -> None:
        self._header_loaded = True
        self._place_content()

    def apply_theme(self) -> None:
        """A new theme or picture: the menu, the sites' dark mode, and what the bay and glass show."""
        bg, fg, accent, border = _colors()
        try:
            self.header.page().setBackgroundColor(QColor(0, 0, 0, 0))
        except RuntimeError:
            pass
        for v in self._views.values():
            self._theme_view(v)
        self._menu_css = (
            f"QMenu {{ background: {bg}; color: {fg}; border: 1px solid {border}; border-radius: 10px; padding: 6px; }}"
            f"QMenu::item {{ padding: 7px 14px 7px 26px; border-radius: 6px; }}"
            f"QMenu::item:selected {{ background: {accent}; color: white; }}"
            f"QMenu::separator {{ height: 1px; background: {border}; margin: 5px 8px; }}"
        )
        self._pic = None
        self._reread()

    def _theme_view(self, view) -> None:
        """Websites can't take our CSS, so in dark themes ask the browser to
        render them dark (Chromium's auto dark mode; Qt 6.7+)."""
        bg = _colors()[0]
        view.page().setBackgroundColor(QColor(_canvas()))   # (the picture's colour until the site paints)
        try:
            from aqt.qt import QWebEngineSettings

            dark = QColor(bg).lightness() < 128
            view.settings().setAttribute(QWebEngineSettings.WebAttribute.ForceDarkMode, dark)
        except (ImportError, AttributeError):
            pass

    # ------------------------------------------------------------- what the page shows under the bay
    def _reread(self) -> None:
        """Read the three views' looks now, and again once a page's colour fade has ended (closed too: then the
        bubble's glass is ready before it opens, not made on its way in)."""
        self.read_tokens()
        QTimer.singleShot(450, self.read_tokens)

    def read_tokens(self) -> None:
        for name, view in (("bar", mw.toolbar.web), ("page", mw.web), ("bottom", mw.bottomWeb)):
            try:
                view.page().runJavaScript(_TOK_JS, lambda r, n=name: self._got(n, r))
            except (RuntimeError, AttributeError):
                pass

    def _got(self, name: str, r) -> None:
        if not isinstance(r, dict) or r == self._tok.get(name):
            return
        first = name not in self._tok
        was = self._look_key()
        self._tok[name] = r
        if self._look_key() != was:
            self._new_look(fade=not first)

    def _new_look(self, fade: bool = True) -> None:
        if fade and self._strip is not None and super().isVisible():
            self._old = self._strip
            self._fade.restart()
            self._run()
        self._strip = self._glass = None
        self._sprites.clear()
        self.update()
        for c in self.corners:
            c.update()
        self._warm_soon()

    def _bands(self) -> tuple[int, int, int, int]:
        """(top of the bay in the window, page top, bottom bar top, bay height), the last three from the bay's top."""
        tb, web, bot = mw.toolbar.web, mw.web, mw.bottomWeb
        try:
            top = tb.mapTo(mw, QPoint(0, 0)).y() if (tb.isVisible() and tb.height() > 4) else web.mapTo(mw, QPoint(0, 0)).y()
            y_page = web.mapTo(mw, QPoint(0, 0)).y() - top
            y_bot = bot.mapTo(mw, QPoint(0, 0)).y() - top
            # (never past the window's bottom: between screens Anki gives the bottom bar its new height a moment
            # before it moves it up)
            h = min(bot.mapTo(mw, QPoint(0, bot.height())).y(), mw.height()) - top
            return top, y_page, y_bot, max(100, h)
        except RuntimeError:
            return 0, 46, mw.height() - 60, mw.height()

    def _look_key(self):
        """What the bay and the glass are made from. (With your picture, the pages' own colour and tint aren't
        painted: a page that changes them, as its picture's edge colour comes and goes with its width, doesn't
        make the glass again.)"""
        bg = _picture()
        used = ("bt", "btc", "surf", "border", "text") if bg else None
        tok = {k: sorted((n, x) for n, x in v.items() if used is None or n in used) for k, v in self._tok.items()}
        return (repr(sorted(tok.items())), bg.get("file") if bg else None,
                mw.width(), self._bands(), self.devicePixelRatioF(), self._overlay, self._frosted())

    def _frosted(self) -> bool:
        """Focus has the picture behind this screen frosted (your decks, a deck's page, its cards)."""
        try:
            from . import theme

            return mw.state in theme.STUDY_STATES and theme._frosted()
        except Exception:  # noqa: BLE001
            return False

    def _frost(self, bg, Wf: int, Hf: int):
        """(image, rect): your picture as Focus frosts it (background.make_frost, the picture the pages show) and where
        it goes across the window (Wf x Hf), placed as the pages place it, so the bay continues them exactly."""
        from . import background

        img = background.frost_image(bg)   # (in memory too: also when your add-on folder can't be written to)
        if img is None:
            return None
        key = (img.cacheKey(), Wf, Hf)
        if self._frost_pic is None or self._frost_pic[0] != key:
            sc = max(Wf / max(1, bg["w"]), Hf / max(1, bg["h"]))
            self._frost_pic = (key, img, QRectF((Wf - bg["w"] * sc) / 2, (Hf - bg["h"] * sc) / 2, bg["w"] * sc, bg["h"] * sc))
        return self._frost_pic[1:]

    def _picture(self, bg, Wf: int, Hf: int):
        from . import background

        key = (background.path(bg), Wf, Hf)
        if self._pic is None or self._pic[0] != key:
            src = QImage(background.path(bg))
            if src.isNull():
                return None
            self._pic = (key, src.scaled(Wf, Hf, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                         Qt.TransformationMode.SmoothTransformation))
        return self._pic[1]

    def _source(self, path: str):
        if self._src is None or self._src[0] != path:
            self._src = (path, QImage(path))
        return self._src[1]

    def _paint_under(self, p: QPainter, x0: float, y0: float, w: float, h: float, rough: bool = False) -> None:
        """What the three views paint across the window rect (x0, y0, w, h) (window x, bay y): their colours (a card
        page's own colour while you review), Lumen's soft tint (pinned to the window, as the pages pin it while the
        bubble is open: --l-ww), or your picture's slice with its veil, and the bottom bar's hairline. (rough: for
        the glass, which blurs it: your picture straight from its file, not first scaled to the window.)"""
        from . import background

        canvas = _canvas()
        W = mw.width()
        _top, y_page, y_bot, H = self._bands()
        p.fillRect(QRectF(x0, y0, w, h), QColor(canvas))
        bg = _picture()
        if bg and self._frosted():
            Wf, Hf = W, H
            fr = self._frost(bg, Wf, Hf)
            if fr is not None:
                img, rect = fr
                p.save()
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                p.drawImage(rect, img)
                p.restore()
            tint = QColor(14, 15, 20) if bg.get("dark") else QColor(255, 255, 255)
            tint.setAlphaF(0.55 * 0.55)   # (the pages' --l-frost-tint: the theme's --l-bg, .55, at 55%)
            p.fillRect(QRectF(x0, 0, w, Hf), tint)
        elif bg:
            Wf, Hf = W, H
            if rough:
                img = self._source(background.path(bg))
                if not img.isNull():
                    sc = max(Wf / max(1, img.width()), Hf / max(1, img.height()))
                    p.drawImage(QRectF((Wf - img.width() * sc) / 2, (Hf - img.height() * sc) / 2,
                                       img.width() * sc, img.height() * sc), img)
            else:
                img = self._picture(bg, Wf, Hf)
                if img is not None:
                    p.drawImage(QPointF((Wf - img.width()) / 2, (Hf - img.height()) / 2), img)
            ov = QLinearGradient(QPointF(0, 0), QPointF(0, Hf))   # the pages' --l-overlay, across the whole window
            a, b = ((0, 0, 0, .22), (0, 0, 0, .34)) if bg.get("dark") else ((255, 255, 255, .12), (255, 255, 255, .22))
            ov.setColorAt(0, QColor(a[0], a[1], a[2], int(a[3] * 255)))
            ov.setColorAt(1, QColor(b[0], b[1], b[2], int(b[3] * 255)))
            p.fillRect(QRectF(x0, 0, w, Hf), QBrush(ov))
        else:
            far = 100000
            for name, a, b in (("bar", -far, y_page), ("page", y_page, y_bot), ("bottom", y_bot, far)):
                t = self._tok.get(name) or {}
                band = QRectF(x0, max(y0, a), w, min(y0 + h, b) - max(y0, a))
                if band.height() <= 0:
                    continue
                p.fillRect(band, _qc(t.get("bg"), canvas))
                if not t.get("img"):
                    continue
                p.save()
                p.setClipRect(band)
                for cx, cy, rx, ry, col in ((0.08 * W, -90, 1200, 600, t.get("ta")), (1.05 * W, 40, 900, 500, t.get("tb"))):
                    c = _qc(col, "transparent")
                    if c.alpha() == 0:
                        continue
                    c0 = QColor(c)
                    c0.setAlpha(0)
                    g = QRadialGradient(QPointF(0, 0), 1.0)
                    g.setColorAt(0, c)
                    g.setColorAt(0.6, c0)
                    g.setColorAt(1, c0)
                    p.save()
                    p.setTransform(QTransform().translate(cx, cy).scale(rx, ry), True)
                    p.fillRect(QRectF(-1, -1, 2, 2), QBrush(g))
                    p.restore()
                p.restore()
        t = self._tok.get("bottom") or {}   # the bottom bar's hairline runs on under the bubble, to the window's edge
        try:
            bw = float(str(t.get("bt") or "0px").replace("px", ""))
        except ValueError:
            bw = 0.0
        if bw > 0:
            p.fillRect(QRectF(x0, y_bot, w, bw), _qc(t.get("btc"), "transparent"))

    def _strip_x0(self) -> int:
        return max(0, mw.width() - (G.MAX_W + G.GUTTER + G.RIGHT) - 80)

    def strip(self):
        """(x0, image): the page's background for the window's right side (as wide as the widest bubble needs)."""
        key = self._look_key()
        if self._strip is None or self._strip[0] != key:
            dpr = self.devicePixelRatioF()
            x0, W, H = self._strip_x0(), mw.width(), self._bands()[3]
            img = QImage(int((W - x0) * dpr), int(H * dpr), QImage.Format.Format_ARGB32_Premultiplied)
            img.setDevicePixelRatio(dpr)
            p = QPainter(img)
            p.translate(-x0, 0)
            self._paint_under(p, x0, 0, W - x0, H)
            p.end()
            self._strip = (key, x0, img)
        return self._strip[1], self._strip[2]

    def glass(self):
        """(x0, image): the bubble's material for the same strip: what's under it, blurred and evened out to its one
        average colour, under the theme's surface at the thick glass weight (82%, a big surface reads thicker; the top
        bar's capsule is 70%). With
        Reduce transparency or Increase contrast: the surface itself. (The blur is made at a quarter of the size: a
        40px blur leaves nothing finer, and it is a sixteenth of the work, so a new look is ready at once.)"""
        key = (self._look_key(), self._prefs["transparency"], self._prefs["contrast"])
        if self._glass is None or self._glass[0] != key:
            dpr = self.devicePixelRatioF()
            x0, W, H = self._strip_x0(), mw.width(), self._bands()[3]
            pad, k = 60, dpr / 4
            solid = self._prefs["transparency"] or self._prefs["contrast"]
            img = QImage(int((W - x0) * dpr), int(H * dpr), QImage.Format.Format_ARGB32_Premultiplied)
            img.setDevicePixelRatio(dpr)
            img.fill(Qt.GlobalColor.transparent)
            p = QPainter(img)
            if not solid:
                src = QImage(int((W - x0 + 2 * pad) * k) + 1, int((H + 2 * pad) * k) + 1,
                             QImage.Format.Format_ARGB32_Premultiplied)
                q = QPainter(src)
                q.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                q.scale(k, k)
                q.translate(-x0 + pad, pad)
                self._paint_under(q, x0 - pad, -pad, W - x0 + 2 * pad, H + 2 * pad, rough=True)
                q.end()
                blurred = _blur(src, 40 * k)
                # (one colour, not the picture's light and dark showing through it: the picture along the window's
                # right side, where the bubble can be at any width, averaged, so the glass still takes its tone,
                # evenly, header and all)
                part = blurred.copy(QRect(int(pad * k), int(pad * k), max(1, int((W - x0) * k)), max(1, int(H * k))))
                avg = part.scaled(1, 1, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
                p.fillRect(QRectF(0, 0, W - x0, H), avg.pixelColor(0, 0) if not avg.isNull() else self.surface())
            surf = self.surface()
            surf.setAlphaF(1.0 if solid else 0.82)
            p.fillRect(QRectF(0, 0, W - x0, H), surf)
            p.end()
            self._glass = (key, x0, img)
        return self._glass[1], self._glass[2]

    def surface(self) -> QColor:
        return _qc((self._tok.get("page") or {}).get("surf"), _colors()[0])

    def hairline(self) -> QColor:
        if self._prefs["contrast"]:
            c = _qc((self._tok.get("page") or {}).get("text"), _colors()[1])
            c.setAlphaF(0.45)
            return c
        return _qc((self._tok.get("page") or {}).get("border"), _colors()[3])

    def dark(self) -> bool:
        return self.surface().lightness() < 128

    def fill_glass(self, p: QPainter, path: QPainterPath) -> None:
        """Fill a path (window coordinates) with the glass."""
        x0, img = self.glass()
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        solid = self.surface()   # (where the strip doesn't reach)
        solid.setAlphaF(0.96)
        p.setBrush(solid)
        p.drawPath(path)
        br = QBrush(img)
        dpr = img.devicePixelRatioF()
        br.setTransform(QTransform().translate(x0, 0).scale(1 / dpr, 1 / dpr))
        p.setClipRect(QRectF(x0, 0, mw.width() - x0, img.height() / dpr), Qt.ClipOperation.IntersectClip)
        p.setBrush(br)
        p.drawPath(path)
        p.restore()

    # ------------------------------------------------------------- geometry
    def page_rect(self, b: QRectF | None = None) -> QRectF:
        """The site page, in window coordinates (the header above it, a rim of glass around it), in the bubble b
        (where it is now, by default)."""
        b = self._now() if b is None else b
        return QRectF(b.x() + G.RIM, b.y() + G.HEAD + 3, b.width() - 2 * G.RIM, b.height() - G.HEAD - 3 - G.RIM)

    def page_hairline(self, p: QPainter, pr: QRectF | None = None) -> None:
        """A hairline just outside the site page (a white site on light glass still has an edge)."""
        pr = self.page_rect() if pr is None else pr
        p.save()
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(self.hairline(), 1.0))
        p.drawPath(_path(pr.x() - 0.5, pr.y() - 0.5, pr.width() + 1, pr.height() + 1, G.RADIUS_IN + 0.5))
        p.restore()

    def _want_w(self) -> float:
        return self._w

    def _arrived(self) -> bool:
        """Open, and the open spring has come to rest."""
        if self.classic:
            return self._open
        return self._open and self._target >= 1 and self._p == 1.0 and self._v == 0.0

    def _sliding(self) -> bool:
        """On its way in or out (not Reduce motion, which fades in place, and not the classic panel)."""
        return not self.classic and not self._fading and not self._arrived() and (self._p > 0 or self._open)

    def _now(self) -> QRectF:
        """The bubble where it is now: in its place, or part of the way in from the window's right edge (on whole
        pixels, so its picture is only moved, never resampled)."""
        if not self._sliding():
            return self._bub
        return self._bub.translated(round(G.slide_offset(self._p, self._bub.width())), 0)

    def set_classic(self, on: bool) -> None:
        """The floating bubble, or the classic side panel: at once, open or closed."""
        if on == self.classic:
            return
        self.classic = on
        self._tick.stop()
        self._xf_end()
        self._p = self._target = 1.0 if self._open else 0.0
        self._v, self._snap, self._wt, self._hold = 0.0, None, None, None
        for c in self.corners:
            c.hide()
        self.relayout()
        self._settle_pages()
        if self._open:
            QWidget.show(self)
            self.raise_()
        else:
            QWidget.hide(self)
            self._pin(False)
        self.update()

    def _holds_room(self) -> bool:
        """The card area keeps the bubble's room given up (side_geom.gives_room: all of it or none, given once as it
        arrives and taken back once as it leaves; with Reduce motion and in the classic panel at once)."""
        return G.gives_room(self._open, self._target, self._p, self._bub.width(), settled=self._arrived(),
                            fading=self._fading, classic=self.classic, unheard=bool(self._unheard),
                            giving=self._margin > 0)

    def _place_bubble(self) -> int:
        """Where the bubble is when it's in place, for the window as it is now; the room it needs beside the card
        area (0: it floats over the page)."""
        W, H = mw.width(), self._bands()[3]
        if self.classic:   # always beside the card area (never over it), at your width as far as the window allows
            w, self._overlay = int(max(240, min(self._want_w(), W - G.RIGHT - G.GUTTER - 300))), False
        else:
            w, self._overlay = G.width_for(W, self._want_w()) if self._drag is None and self._wt is None \
                else (int(round(self._want_w())), G.floats(W))
        bx = W - G.RIGHT - w
        self._bub = QRectF(bx, G.TOP, w, H - G.TOP - G.BOTTOM)
        return 0 if self._overlay else W - int(bx - G.GUTTER)

    def _pages_ready(self) -> bool:
        """Coming in: have the three pages' glides come to rest where the new width puts everything (lumen.js
        lumenSlide.idle)? Only then does the room go: the single new width then changes nothing on screen, and the
        picture held over the views while it comes in is exactly what's under it (no double image as it dissolves).
        A page busy for longer than READY_MS doesn't keep it waiting."""
        if getattr(self, "_ready_ok", True):
            return True
        if self._ready_since is None:
            self._ready_since = time.monotonic()
        if (time.monotonic() - self._ready_since) * 1000 > READY_MS:
            self._ready_ok = True
            return True
        if not self._ready_asking:
            views = self._xf_views()
            if not views:
                self._ready_ok = True
                return True
            n, ok = self._ready_n, []
            self._ready_asking = len(views)

            def got(r) -> None:
                if n != self._ready_n:
                    return
                self._ready_asking -= 1
                ok.append(r is None or bool(r))
                if isinstance(r, (int, float)) and r > 1:   # (1 + how far apart its frames of the glide came, ms)
                    self._ready_fi = max(getattr(self, "_ready_fi", 0.0), (r - 1) / 1000.0)
                if not self._ready_asking:
                    if all(ok):
                        self._ready_look(n)
                    else:   # (asked again in a moment)
                        QTimer.singleShot(30, lambda: n == self._ready_n and self._open and self.relayout())
            for v in views:
                try:
                    v.page().runJavaScript(_IDLE_JS, got)
                except (RuntimeError, AttributeError):
                    got(None)
        return False

    def _ready_look(self, n: int) -> None:
        """The pages say their glides have stopped; has what Qt has of them stopped too? Its frames can come some
        way behind the page's own under load, and the picture held over them must be the page as it is now, or it
        jumps as it goes. Looks LOOK_MS apart that agree for STILL_MS (the last is the picture then held), or READY_MS."""
        if n != self._ready_n or not self._open or getattr(self, "_ready_ok", True):
            return
        shot = None
        if (time.monotonic() - self._ready_since) * 1000 <= READY_MS:
            try:
                views = self._xf_views()
                keep = min([v.width() for v in views] + [int(getattr(self, "_ready_keep", 0) or 1 << 20)])
                if views and keep >= 50:
                    img, main, top, bottom = self._xf_compose(views, keep)
                    shot = (img, main, top, bottom, keep, _pic_sig(img), time.monotonic())
            except Exception:  # noqa: BLE001  (can't tell: the room goes now)
                shot = None
        ref = self._ready_ref
        self._ready_shot = shot
        if shot is not None and (ref is None or ref[2:5] != shot[2:5] or not _sig_same(ref[5], shot[5], 0.6)):
            if ref is not None:   # (the longest it has gone between frames that changed something)
                self._ready_gap = max(getattr(self, "_ready_gap", 0.0), shot[6] - ref[6])
            self._ready_ref = ref = shot   # (it changed: unchanged for STILL_MS from this one on)
        # (still for STILL_MS, or longer where its frames come slowly: half as long again as the longest gap seen
        # between them, up to STILL_MAX_MS, or a gap between two frames looks like the end of the glide)
        # (and two and a half of the page's own frame times of its glide, where it drew slowly: what Qt shows of a
        # page comes some frames after the page has drawn it)
        still = max(STILL_MS / 1000.0, min(STILL_MAX_MS / 1000.0, max(1.5 * getattr(self, "_ready_gap", 0.0),
                                                                       2.5 * getattr(self, "_ready_fi", 0.0))))
        if shot is None or shot[6] - ref[6] >= still:
            self._ready_ok, self._ready_ref, self._ready_gap, self._ready_fi = True, None, 0.0, 0.0
            self.relayout()
            return
        QTimer.singleShot(LOOK_MS, lambda: self._ready_look(n))

    def relayout(self) -> None:
        """Place the bubble for the window as it is now, and give the card area's room to it (or not): a new width
        for the card area only when the bubble arrives or leaves (or the window or the bubble's width changes),
        never on the frames of a slide."""
        W = mw.width()
        top, _yp, _yb, H = self._bands()
        room = self._place_bubble()
        give = self._holds_room()
        self._room_wait = False
        self._ready_keep = W - room
        if give and room and not self._margin and self._open and self._target >= 1 and not self.classic \
                and not self._fading and not self._overlay and not self._pages_ready():
            give, self._room_wait = False, True   # (arrived: the room goes once the pages have finished gliding there)
        margin = room if give else 0
        if not margin and self._margin and super().isVisible() and not self._overlay:
            # taking the room back: the bay keeps covering it until the pages have painted their width back
            self._hold = W - self._margin
            self._hold_t.restart()
            self._asking, self._ask_n = 0, self._ask_n + 1
            self._seen = {}
            QTimer.singleShot(0, self._run)   # (the frames ask the pages until they have)
        elif margin:
            self._hold = None
        self._bayx = W - margin if margin else (self._hold if self._hold is not None else W)
        b = self._now()
        if self._overlay:   # floating: the bubble and its shadow only
            gx, gr = int(b.x()) - SHADOW_PAD, int(b.right()) + SHADOW_PAD
        else:   # (its shadow fades out in the gutter: the widget starts there, so at rest it is the bay exactly)
            gx, gr = int(b.x()) - G.GUTTER, int(b.right()) + G.RIGHT
        if not self._overlay and (margin > 0 or self._hold is not None):
            # (the bay as it is from this new width on: the widget covers it before the card area has its new width,
            # never a frame after, or the window's own background shows between them)
            gx, gr = min(gx, int(self._bayx)), max(gr, W)
        g = QRect(gx, top, max(1, gr - gx), H)
        if g != self.geometry():
            self.setGeometry(g)
        self._place_content()
        if margin != self._margin:
            if (margin > 0) != (self._margin > 0) and not self._overlay and (self._open or super().isVisible()):
                self._xf_take(W - margin)   # (as it comes or goes, not a new window size)
            self._margin = margin
            self._told = False   # (the pages glide on from this new width by themselves)
            mw.mainLayout.setContentsMargins(0, 0, margin, 0)
            if margin and not self._xf:
                self._land()   # (no picture held over them: they go on from the new width at once)
        self.update()

    # The card's new layout dissolves in. Its single new width can't glide like the blocks do: text wraps again and
    # what's below it moves up or down. So what the card showed just before is held over it until the card has
    # shown its new width (the browser says when, lumen.js lumenSlide.drawn: under load that's some frames after the
    # width changes, and until then Qt shows the old frame cut off or stretched), then fades out over XFADE_MS.
    def _xf_views(self) -> list:
        """The views whose width changes with the room: the top bar, the card area and the bottom bar."""
        out = []
        for v in (getattr(getattr(mw, "toolbar", None), "web", None), mw.web, getattr(mw, "bottomWeb", None)):
            try:
                if v is not None and v.isVisible() and v.width() > 50 and v.height() > 0:
                    out.append(v)
            except RuntimeError:
                pass
        return out

    def _xf_compose(self, views: list, keep: int, prev=None):
        """The three views as one picture, `keep` px wide: (image, the main view's own grab, top, bottom)."""
        web = mw.web
        tops = [v.mapTo(mw, QPoint(0, 0)).y() for v in views]
        top = min(tops)
        bottom = max(t + v.height() for t, v in zip(tops, views))
        dpr = max(1.0, web.devicePixelRatioF())
        img = QImage(int(keep * dpr), int((bottom - top) * dpr), QImage.Format.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(0)
        main = None
        p = QPainter(img)
        try:
            for t, v in zip(tops, views):
                g = v.grab(QRect(0, 0, keep, v.height())).toImage()
                if g.isNull():
                    continue
                if v is web:
                    main = g
                p.drawImage(QRectF(0, t - top, keep, v.height()), g, QRectF(g.rect()))
            if prev is not None:
                p.setOpacity(prev[1])
                p.drawImage(QRectF(0, 0, prev[2], prev[3]), prev[0], QRectF(prev[0].rect()))
        finally:
            p.end()
        return img, main, top, bottom

    def _xf_same(self):
        """Do the views now show what the held picture shows (everything kept where it was through the new width)?
        True: then it simply goes, as dissolving two pictures a pixel or two apart only blurs the words for a moment.
        None: plainly not (text that wrapped again), so it dissolves once a second look says so too (a busy machine's
        first frame at the new width can be far behind). False: a little different, perhaps a frame behind, so it's
        looked at again."""
        was = self._was
        try:
            views = self._xf_views()
            if was is None or was.img is None or not views:
                return False
            img, _main, top, bottom = self._xf_compose(views, was.width())
            if top != was.y() or bottom - top != was.height() or img.size() != was.img.size():
                return False
            if was.sig is None:
                was.sig = _pic_sig(was.img)
            now = _pic_sig(img)
            return True if _sig_same(now, was.sig) else (None if _sig_far(now, was.sig) else False)
        except Exception:  # noqa: BLE001  (can't tell: it dissolves)
            return None

    def _xf_take(self, new_w: int) -> None:
        # What the window showed just before, all three views of it (the top bar, the card area, the bottom bar), held
        # over them as one picture while their single new width comes in: a web view at a new size shows its old frame
        # stretched or cut off until its page has drawn at the new size, and each of the three gets there at its own
        # time, so the window flickered as a whole. Nothing of it shows now; once every one of them has shown its new
        # width (with everything still where it was on screen, lumen.js lumenSlide), the picture dissolves away.
        # (turned round while the last one is still up: what's on screen is that picture over the views, so that is
        # what's held now, not the views alone, which can be at the other width's layout)
        was = self._was
        prev = (was.img, was.op, was.width(), was.height()) if self._xf and was is not None and was.img is not None \
            and was.isVisible() and was.op > 0.0 else None
        self._xf_end()
        web = mw.web
        try:
            views = self._xf_views()
            if self.classic or web not in views or web.width() < 100 or web.height() < 100:
                return
            keep = min(min(v.width() for v in views), int(new_w))
            shot, self._ready_shot, sig = self._ready_shot, None, None
            if prev is None and shot is not None and shot[4] == keep and time.monotonic() - shot[6] < 0.08:
                img, main, top, bottom = shot[:4]   # (just looked at, and still: _ready_look)
                sig = shot[5]
            else:
                img, main, top, bottom = self._xf_compose(views, keep, prev)
            if main is None or main.width() < 50:
                return
            # (one flat colour: a grab that came back empty, or nothing to dissolve. Looked at on a fine grid: a dark
            # card is mostly one colour, and a few points can all fall between its words)
            gw, gh = main.width() - 1, main.height() - 1
            if prev is None and len({main.pixel(gw * i // 23, gh * j // 23) for i in range(24) for j in range(24)}) < 2:
                return
            w = self._was or _Was()
            self._was = w
            w.img, w.op, w.sig = img, 1.0, sig
            w.setGeometry(QRect(QPoint(0, top), QSize(keep, bottom - top)))
            w.show()
            w.stackUnder(self)   # (over the views, under the bubble and its bay)
        except Exception as e:  # noqa: BLE001  (no dissolve then: the new layout simply shows)
            log("the window's picture before its new width", e)
            self._xf_end()
            return
        self._xf, self._xf_ok, self._xf_asking, self._xf_looks = 1, False, 0, 0
        self._xf_looked.invalidate()
        self._xf_n += 1
        self._xf_t.restart()
        self._xf_fresh = True   # (its wait counts from its first frame: the grab and the new width take a while)
        QApplication.instance().installEventFilter(self._poke)
        if not self._tick.isActive():   # (the frames, without laying out again: that's under way, it called this)
            self._clock.restart()
            self._first = True
            self._tick.start(10)

    def _xf_step(self, dt: float = 0.017) -> None:
        if self._xf == 1 and getattr(self, "_xf_fresh", False):
            self._xf_fresh = False
            self._xf_t.restart()
        if self._xf == 1:
            if self._xf_ok and self._hold is None:
                if self._xf_looked.isValid() and self._xf_looked.elapsed() < LOOK_MS:
                    return
                self._xf_looked.restart()
                self._xf_looks += 1
                same = self._xf_same()
                if same:
                    self._xf_end()   # (nothing to dissolve: it's what's under it)
                elif (same is None and self._xf_looks >= 2) or self._xf_looks >= SAME_LOOKS or self._xf_t.elapsed() > HOLD_MS:
                    self._xf_go()   # (it differs, text wrapped again: it dissolves, soon when that's plain twice over)
                # (else looked at again in a moment: Qt's frames of the new width can come a little after the page's)
            elif self._xf_t.elapsed() > HOLD_MS:
                self._xf_go()   # (going out, it goes with the bay, as everything glides home)
            elif not self._xf_ok and not self._xf_asking:
                # have all three views shown their new width? (each answers once a frame while it's held)
                n, views = self._xf_n, self._xf_views()
                if not views:
                    self._xf_ok = True
                    return
                self._xf_asking = len(views)
                ok = []

                def got(r, web) -> None:
                    if n != self._xf_n:
                        return
                    self._xf_asking -= 1
                    try:
                        lumen = isinstance(r, list) and len(r) == 2
                        w = r[0] if lumen else r
                        ok.append(isinstance(w, (int, float)) and (
                            (lumen and w > 0 and abs(w - web.width() / (web.zoomFactor() or 1.0)) <= 2
                             and (bool(r[1]) or self._xf_t.elapsed() > 120))
                            or (not lumen and self._xf_t.elapsed() > 120)))   # (not Lumen's page: a few frames)
                    except RuntimeError:
                        ok.append(True)
                    if not self._xf_asking and all(ok):
                        self._xf_ok = True
                for v in views:
                    try:
                        v.page().runJavaScript(_PAINTED_JS, lambda r, v=v: got(r, v))
                    except (RuntimeError, AttributeError):
                        got(None, v)
            return
        # (by the frames it gets, each at most XF_STEP of time: a busy frame never skips the dissolve to its end, it
        # stays a dissolve of a few frames at least)
        self._xf_p += min(dt, XF_STEP) * 1000.0 / max(1.0, XFADE_MS * self._motion())
        t = min(1.0, self._xf_p)
        if t >= 1.0 or self._was is None:
            self._xf_end()
            return
        self._was.op = 1.0 - t * t * (3.0 - 2.0 * t)   # (eased both ends: a dissolve, not a cut)
        self._was.update()

    def _xf_go(self) -> None:
        """Fade the card's old picture out now (it has shown its new width, or you did something)."""
        if self._xf == 1:
            self._xf, self._xf_p = 2, 0.0
            self._xf_t.restart()
            self._run()

    def _land(self) -> None:
        """Coming in: the pages' blocks, kept where they were on screen under the held picture, glide on now."""
        if self._open and self._margin > 0:
            self._tell_pages("land")

    def _xf_end(self) -> None:
        if self._xf:
            self._land()   # (the picture has gone, cut or dissolved: the pages go on from exactly what it showed)
        if self._xf or self._was is not None:
            self._xf_n += 1
            self._xf, self._xf_asking = 0, False
            QApplication.instance().removeEventFilter(self._poke)
            if self._was is not None:
                self._was.img = self._was.sig = None
                QWidget.hide(self._was)

    def _check_painted(self) -> None:
        """Going out: have the top bar, the card area and the bottom bar painted their width back? Then the bay
        goes, and the bubble slides on over the live page. (Asked once a frame while it waits, at most HOLD_MS.)"""
        if self._hold is None or self._asking:
            return
        views = [v for v in (getattr(mw.toolbar, "web", None), mw.web, mw.bottomWeb) if v is not None and v.isVisible()]
        if self._hold_t.elapsed() > HOLD_MS or not views:
            self._release_hold()
            return
        self._asking = len(views)
        self._ask_n += 1
        n, edge = self._ask_n, self._hold
        late = self._hold_t.elapsed() > 120   # (a page that isn't Lumen's can't say: a few frames is enough)
        ok = []

        def got(r, web) -> None:
            if n != self._ask_n:   # (a round from an earlier slide)
                return
            self._asking -= 1
            try:   # its new width, past where the bay starts, shown at it (presented, or drawn and Qt has painted since)
                # (Lumen's page answers [width, sure], -1 for the width while it hasn't shown the new one yet; a page
                # that isn't Lumen's answers a bare -1: for it, a few frames is all there is to go by)
                lumen = isinstance(r, list) and len(r) == 2
                sure = lumen and bool(r[1])
                w = r[0] if lumen else r
                drawn = web.mapTo(mw, QPoint(web.width(), 0)).x() > edge + 1 and isinstance(w, (int, float)) \
                    and ((lumen and abs(w - web.width() / (web.zoomFactor() or 1.0)) <= 2) or (not lumen and late))
                k = id(web)
                if drawn and k not in self._seen:
                    self._watch_surface(web)
                    self._seen[k] = self._shown.get(k, 0)
                ok.append(drawn and (sure and w > 0 or self._shown.get(k, 0) > self._seen[k]))
            except RuntimeError:
                ok.append(True)
            if not self._asking and self._hold is not None and all(ok):
                self._release_hold()
        for web in views:
            try:
                web.page().runJavaScript(_PAINTED_JS, lambda r, web=web: got(r, web))
            except (RuntimeError, AttributeError):
                got(None, web)

    def _watch_surface(self, web) -> None:
        """Count the times Qt shows what a page has drawn (the paints of the view's own surface, its child): a
        page can have drawn its new width some frames before that reaches the screen."""
        for ch in web.findChildren(QWidget):
            if not ch.property("lumenSurface"):
                ch.setProperty("lumenSurface", True)
                ch.setProperty("lumenView", id(web))
                ch.installEventFilter(self)

    def _release_hold(self) -> None:
        """The wider pages are on screen (or have had long enough): the bay goes, and what they hold where it was
        on screen glides home now (lumen.js lumenSlide.release: nothing glides under the bay)."""
        self._hold, self._asking = None, 0
        self._tell_pages("release")
        self.relayout()
        if not self._open and self._p <= 0:
            self._gone()

    def _tell_pages(self, op: str, **o) -> None:
        """The pages' side of the slide (lumen.js lumenSlide): op is go (with to, room, resp, narrow), release or
        settle. Going out from its place (narrow), the room comes back only once every page has heard (_heard): a
        page must know where everything is before its width changes, to keep it there."""
        views = (mw.toolbar.web, mw.web, mw.bottomWeb)
        wait = op == "go" and o.get("narrow")
        if wait:
            self._unheard += 1
            self._ack_n += 1
            n = self._ack_n
            QTimer.singleShot(HEARD_MS, lambda: n == self._ack_n and self._heard(n, everyone=True))
        for v in views:
            try:
                arg = dict(o)
                for k in ("room", "full"):   # (in the page's own px)
                    if k in arg:
                        arg[k] = round(arg[k] / (v.zoomFactor() or 1.0), 2)
                js = _SLIDE_JS % (op, json.dumps(arg) if arg else "")
                if wait:
                    self._waiting += 1
                    v.page().runJavaScript(js + ";1", lambda _r, n=n: self._heard(n))
                else:
                    v.page().runJavaScript(js)
            except (RuntimeError, AttributeError):
                if wait:
                    self._heard(n)

    def _heard(self, n: int, everyone: bool = False) -> None:
        if n != self._ack_n or not self._unheard:
            return
        self._waiting = 0 if everyone else self._waiting - 1
        if self._waiting <= 0:
            self._unheard = self._waiting = 0
            self.relayout()

    def _settle_pages(self) -> None:
        if self._told:
            self._told = False
            self._tell_pages("settle")

    def _place_content(self) -> None:
        """The header, the site and the corners: in place once the bubble has arrived, sliding with it on its way in
        and out, and out of sight while Reduce motion fades it (moved, not hidden: a web view that's hidden and shown
        again can paint a blank frame first)."""
        ox = self.x()
        b, pr = self._now(), self.page_rect()
        if not self._arrived() and not self._sliding():   # (at their real size out of sight, so they've painted at it)
            self.header.setGeometry(-20000, int(b.y()), int(b.width()), G.HEAD)
            self.stack.setGeometry(-20000, int(pr.y()), int(pr.width()), int(pr.height()))
            for c in self.corners:
                c.hide()
            return
        self.header.setGeometry(int(b.x() - ox), int(b.y()), int(b.width()), G.HEAD)
        if self._header_loaded and self.header.isHidden():
            self.header.show()
        self.stack.setGeometry(int(pr.x() - ox), int(pr.y()), int(pr.width()), int(pr.height()))
        if self.classic:   # (no glass pieces over the page's corners: nothing layered over a web view)
            for c in self.corners:
                c.hide()
            return
        for c, (x, y) in zip(self.corners, self._corner_spots(pr)):
            r = QRect(int(x - ox), int(y), *([int(G.RADIUS_IN * G.SMOOTH) + 2] * 2))
            if c.geometry() != r:
                c.setGeometry(r)
            if c.isHidden():
                c.show()
                c.raise_()

    @staticmethod
    def _corner_spots(pr: QRectF) -> list:
        s = int(G.RADIUS_IN * G.SMOOTH) + 2
        return [(pr.x(), pr.y()), (pr.right() - s, pr.y()), (pr.x(), pr.bottom() - s), (pr.right() - s, pr.bottom() - s)]

    def _pin(self, on: bool) -> None:
        """While Explain is open (from the moment it starts in until it's gone), the pages' soft tint stays pinned to
        the window, not to their own width, so a new width doesn't move it and the bay can paint its continuation.
        (Pinned to the window's width while they still have it, so pinning changes nothing you see.)"""
        if on == self._pinned and not on:
            return
        self._pinned = on
        js = ("document.documentElement.style.setProperty('--l-ww','%dpx');" % mw.width()) if on \
            else "document.documentElement.style.removeProperty('--l-ww');"
        for v in (mw.toolbar.web, mw.web, mw.bottomWeb):
            try:
                v.eval(js)
            except (RuntimeError, AttributeError):
                pass

    def pinned_width(self) -> int:
        """The window width the pages' tint is pinned to while Explain is open (theme.head_snippet)."""
        return mw.width() if self._pinned else 0

    def eventFilter(self, obj, ev) -> bool:
        if ev.type() == QEvent.Type.Paint and obj.property("lumenSurface"):
            k = obj.property("lumenView")
            self._shown[k] = self._shown.get(k, 0) + 1
            return False
        if obj is mw and ev.type() == QEvent.Type.Resize and self._xf:
            self._xf_end()   # (a new window size: the card's old picture no longer fits it)
        if ev.type() == QEvent.Type.Resize and not super().isVisible():
            self._warm_soon()   # (the window or a bar has a new size: the bubble's pictures too, made in a moment)
        if ev.type() in (QEvent.Type.Resize, QEvent.Type.Move, QEvent.Type.Show, QEvent.Type.Hide) and super().isVisible():
            if obj is mw and ev.type() == QEvent.Type.Resize and self._pinned:
                QTimer.singleShot(0, lambda: self._pinned and self._pin(True))
            if not (self._tick.isActive() and self._sliding()):   # (sliding, each frame's step places everything)
                QTimer.singleShot(0, self.relayout)
        return False

    # ------------------------------------------------------------- painting
    def _bay_shown(self) -> bool:
        return not self._overlay and (self._margin > 0 or self._hold is not None)

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.translate(-self.x(), 0)   # window coordinates
            if self.classic:
                self._paint_classic(p)
                return
            self._paint_bubble(p)
        except Exception as e:  # noqa: BLE001  (never an error window on every frame: the classic panel instead)
            log("painting the bubble", e)
            if not self.classic:
                QTimer.singleShot(0, lambda why=f"painting it failed ({e!r})": self._fall_back(why))
        finally:
            p.end()

    def _paint_classic(self, p: QPainter) -> None:
        """The classic side panel: the page's colours in the bay, a plain panel with a hairline (no blur, no shadow,
        no slide)."""
        W, H = mw.width(), self.height()
        bay = QRectF(self._bayx, 0, W - self._bayx, H)
        try:
            x0, img = self.strip()
            dpr = img.devicePixelRatioF()
            p.drawImage(bay, img, QRectF((self._bayx - x0) * dpr, 0, bay.width() * dpr, H * dpr))
        except Exception as e:  # noqa: BLE001
            log("classic panel: the page's colours", e)
            p.fillRect(bay, QColor(_canvas()))
        if not self._open:
            return
        b = self._bub
        surf = self.surface()
        surf.setAlphaF(1.0)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(surf)
        p.drawPath(_path(b.x(), b.y(), b.width(), b.height(), G.RADIUS))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(self.hairline(), 1.0))
        p.drawPath(_path(b.x() + 0.5, b.y() + 0.5, b.width() - 1, b.height() - 1, G.RADIUS - 0.5))
        self.page_hairline(p)

    def _paint_bubble(self, p: QPainter) -> None:
        W, H = mw.width(), self.height()
        if self._bay_shown():   # the page, running on under the bubble (it is the page: no fade needed)
            x0, img = self.strip()
            dpr = img.devicePixelRatioF()
            bay = QRectF(self._bayx, 0, W - self._bayx, H)
            src = QRectF((self._bayx - x0) * dpr, 0, bay.width() * dpr, H * dpr)
            if self._old is not None:
                t = self._fade.elapsed() / FADE_MS
                if t >= 1:
                    self._old = None
                else:
                    ox0, oimg = self._old[1], self._old[2]
                    p.drawImage(bay, oimg, QRectF((self._bayx - ox0) * dpr, 0, bay.width() * dpr, H * dpr))
                    p.setOpacity(1 - (1 - t) ** 2)
            p.drawImage(bay, img, src)
            p.setOpacity(1.0)
        if self._p <= 0.001 and not self._open:
            return
        rect, pad = self._now(), SHADOW_PAD
        q = max(0.0, min(1.0, self._p))
        at = QPointF(rect.x() - pad, rect.y() - pad)
        if self._drag is not None or self._wt is not None:   # (while you resize: made afresh for each width)
            self._paint_stretched_shadow(p, rect)
            p.drawImage(rect.topLeft(), self.sprite("body"))
        elif self._fading and not self._arrived():   # Reduce motion: in place, fading, with what it showed
            p.setOpacity(q)
            p.drawImage(at, self.sprite("allbare"))
            if self._snap is not None and self._snap[0] == self.tab:
                p.save()
                p.setClipPath(_path(rect.x(), rect.y(), rect.width(), rect.height(), G.RADIUS))
                p.setOpacity(q * max(0.0, min(1.0, (q - 0.35) / 0.55)))
                p.drawImage(rect, self._snap[1])
                p.restore()
            p.setOpacity(1.0)
        else:   # (sliding, the glass is solid all the way: it comes in from past the window's edge; its shadow, which
            # reaches past its edge, fades in over the first few percent)
            sa = min(1.0, q / G.SHADOW_IN)
            if sa >= 1.0:
                p.drawImage(at, self.sprite("all"))
            else:
                p.setOpacity(sa)
                p.drawImage(at, self.sprite("shadow"))
                p.setOpacity(1.0)
                p.drawImage(rect.topLeft(), self.sprite("body"))
        if self._hover > 0.01 and self._arrived():   # the edge you can drag: a small grabber in the gutter
            c = _qc((self._tok.get("page") or {}).get("text"), _colors()[1])
            c.setAlphaF((0.28 + (0.22 if self._drag is not None else 0)) * self._hover)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            cy = rect.center().y()
            p.drawRoundedRect(QRectF(rect.x() - 8, cy - 18, 4, 36), 2, 2)

    # The bubble is drawn once for its size and look, and only moved while it slides: the glass (what's under its
    # place, blurred, under the surface), its edge, the light on its top edge and the site page's hairline (body),
    # its shadow, and four pieces of it for the site page's corners. Moving a picture is all a frame of the slide
    # draws (it was the glass, the shadow, the hairlines and the corners afresh every frame). The glass shows what is
    # under the bubble's place, so it's the same picture there however it got there.
    def _sprite_base(self):
        b = self._bub
        return (int(b.x()), int(b.y()), int(b.width()), int(b.height()), self.devicePixelRatioF(), self._look_key(),
                self._prefs["transparency"], self._prefs["contrast"], self._overlay)

    def _image(self, w: float, h: float) -> QImage:
        dpr = self.devicePixelRatioF()
        img = QImage(int(round(w * dpr)), int(round(h * dpr)), QImage.Format.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(Qt.GlobalColor.transparent)
        return img

    def sprite(self, part: str) -> QImage:
        """part: "body" (at the bubble's top left), "bare" (the body without the site page's hairline: Reduce motion
        fades in what the bubble showed instead), "shadow" (faded out in the gutter beside the card area, or whole
        while the bubble floats over the page) and "all" / "allbare" (the shadow under the body); the last three
        start SHADOW_PAD above and left of the bubble."""
        key = self._sprite_base()
        got = self._sprites.get(part)
        if got is not None and got[0] == key:
            return got[1]
        b, pad, r = self._bub, SHADOW_PAD, G.RADIUS
        if part in ("body", "bare"):
            img = self._image(b.width(), b.height())
            q = QPainter(img)
            q.setRenderHint(QPainter.RenderHint.Antialiasing)
            q.translate(-b.x(), -b.y())   # (window coordinates: the glass is the window's)
            self.fill_glass(q, _path(b.x(), b.y(), b.width(), b.height(), r))
            if part == "body":
                self.page_hairline(q, self.page_rect(b))
            # the hairline, and the light along its top edge (the capsule's inset 0 1px 0)
            q.setBrush(Qt.BrushStyle.NoBrush)
            q.setPen(QPen(self.hairline(), 1.0))
            q.drawPath(_path(b.x() + 0.5, b.y() + 0.5, b.width() - 1, b.height() - 1, r - 0.5))
            lg = QLinearGradient(b.topLeft(), b.topLeft() + QPointF(0, 6))
            lg.setColorAt(0, QColor(255, 255, 255, 18 if self.dark() else 140))
            lg.setColorAt(1, QColor(255, 255, 255, 0))
            q.setPen(QPen(QBrush(lg), 1.0))
            q.drawPath(_path(b.x() + 1, b.y() + 1, b.width() - 2, b.height() - 2, r - 1))
            q.end()
        elif part == "shadow":
            img = self._image(b.width() + 2 * pad, b.height() + 2 * pad)
            q = QPainter(img)
            q.drawImage(QRectF(0, 0, b.width() + 2 * pad, b.height() + 2 * pad), self._shadow_img())
            if not self._overlay:   # (beside the card area it fades out in the gutter, where the bay's left edge is)
                q.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
                fade = QLinearGradient(QPointF(pad - G.GUTTER, 0), QPointF(pad, 0))
                fade.setColorAt(0, QColor(0, 0, 0, 0))
                fade.setColorAt(1, QColor(0, 0, 0, 255))
                q.fillRect(QRectF(0, 0, b.width() + 2 * pad, b.height() + 2 * pad), QBrush(fade))
            q.end()
        else:   # all, allbare
            img = self._image(b.width() + 2 * pad, b.height() + 2 * pad)
            q = QPainter(img)
            q.drawImage(QPointF(0, 0), self.sprite("shadow"))
            q.drawImage(QPointF(pad, pad), self.sprite("bare" if part == "allbare" else "body"))
            q.end()
        self._sprites[part] = (key, img)
        return img

    def corner_img(self, i: int):
        """The piece of the bubble over the site page's corner i (top left, top right, bottom left, bottom right)."""
        if self.classic or not (self._arrived() or self._sliding()):
            return None
        return self._corner_imgs()[i]

    def _corner_imgs(self) -> list:
        key = self._sprite_base()
        got = self._sprites.get("corners")
        if got is None or got[0] != key:
            body, b = self.sprite("body"), self._bub
            pr = self.page_rect(b)
            hole = _path(pr.x(), pr.y(), pr.width(), pr.height(), G.RADIUS_IN)
            s = int(G.RADIUS_IN * G.SMOOTH) + 2
            imgs = []
            for x, y in self._corner_spots(pr):
                img = self._image(s, s)
                q = QPainter(img)
                q.setRenderHint(QPainter.RenderHint.Antialiasing)
                q.translate(-int(x), -int(y))
                q.drawImage(b.topLeft(), body)
                q.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
                q.fillPath(hole, QColor(0, 0, 0))   # (the page shows through, inside its rounded corner)
                q.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
                self.page_hairline(q, pr)
                q.end()
                imgs.append(img)
            got = self._sprites["corners"] = (key, imgs)
        return got[1]

    def _warm(self) -> None:
        """Make what the bubble is drawn from (the bay's strip, the glass, the bubble's pictures) while nothing
        moves: before it starts in, and a moment after a new look while it's closed, so a slide only moves them."""
        if not self._open and self._p <= 0:   # (closed: where it would open, in the window as it is now)
            self._place_bubble()
        try:
            if not self._overlay:
                self.strip()
            if not self.classic:
                self.sprite("all")
                self._corner_imgs()
        except Exception as e:  # noqa: BLE001  (painting it says so too, and falls back)
            log("drawing the bubble", e)

    def _warm_soon(self) -> None:
        if not self._open and self._p <= 0:
            self._warm_t.start(600)

    def _shadow_img(self) -> QImage:
        """A contact shadow and a deeper one below (0 1px 2px, 0 16px 40px -12px), blurred once for the bubble's
        size (while you resize it: the last one, stretched)."""
        dark, dpr = self.dark(), self.devicePixelRatioF()
        full = self._bub
        key = (int(full.width()), int(full.height()), dpr, dark)
        moving = self._drag is not None or self._wt is not None
        if self._shadow is None or (self._shadow[0] != key and not (moving and self._shadow[0][1:] == key[1:])):
            pad = SHADOW_PAD
            w, h = full.width(), full.height()
            size = (int((w + 2 * pad) * dpr), int((h + 2 * pad) * dpr))

            def layer(dx, dy, spread, alpha, blur):
                img = QImage(size[0], size[1], QImage.Format.Format_ARGB32_Premultiplied)
                img.fill(Qt.GlobalColor.transparent)
                q = QPainter(img)
                q.setRenderHint(QPainter.RenderHint.Antialiasing)
                q.scale(dpr, dpr)
                q.setPen(Qt.PenStyle.NoPen)
                q.setBrush(QColor(0, 0, 0, int(alpha * 255)))
                q.drawPath(_path(pad + dx - spread, pad + dy - spread, w + 2 * spread, h + 2 * spread, G.RADIUS + spread))
                q.end()
                return _blur(img, blur * dpr)
            deep = layer(0, 16, -12, .50 if dark else .22, 40)
            contact = layer(0, 1, 0, .30 if dark else .10, 2)
            out = QImage(size[0], size[1], QImage.Format.Format_ARGB32_Premultiplied)
            out.fill(Qt.GlobalColor.transparent)
            q = QPainter(out)
            q.drawImage(0, 0, deep)
            q.drawImage(0, 0, contact)
            q.end()
            out.setDevicePixelRatio(dpr)
            self._shadow = (key, out)
        return self._shadow[1]

    def _paint_stretched_shadow(self, p: QPainter, rect: QRectF) -> None:
        img = self._shadow_img()
        made = self._shadow[0]
        sx, sy = rect.width() / max(1.0, made[0]), rect.height() / max(1.0, made[1])
        pad = SHADOW_PAD
        p.drawImage(QRectF(rect.x() - pad * sx, rect.y() - pad * sy, rect.width() + 2 * pad * sx,
                           rect.height() + 2 * pad * sy), img)

    # ------------------------------------------------------------- open / close
    def show(self) -> None:
        if self._open:
            return
        self._open = True
        self._reread()
        # (the classic panel is just there; the bubble slides in from the window's right edge, or, caught on its way
        # out, turns round where it is)
        self._start_open()

    def _start_open(self) -> None:
        self._ready_ok, self._ready_since, self._ready_asking, self._ready_shot, self._ready_ref = False, None, 0, None, None
        self._ready_gap = self._ready_fi = 0.0
        self._ready_n = getattr(self, "_ready_n", 0) + 1
        self._pin(True)
        self.relayout()   # (sliding, the card area gives up its room once it has arrived; with Reduce motion now)
        if not super().isVisible():
            QWidget.show(self)
        self.raise_()
        self._warm_t.stop()
        self._warm()   # (its pictures made now, before it moves, if they aren't yet: not on its first frames)
        self._go(1.0)
        self.visibilityChanged.emit(True)
        # is it really on screen? (Qt widgets over web views have only been tried on some systems: if the bubble
        # isn't there, isn't on top, or never arrives, the classic panel takes over, and stays; the first look waits
        # for the slide to come to rest)
        self._watch += 1
        n = self._watch
        QTimer.singleShot(700, lambda: self._check_shown(n, 1))
        QTimer.singleShot(1600, lambda: self._check_shown(n, 2))

    # ------------------------------------------------------------- is it really there?
    def _check_shown(self, n: int, stage: int, tries: int = 0, again: int = 0) -> None:
        if n != self._watch or not self._open:
            return
        if stage == 1 and not self.classic and not self._arrived() and self._target >= 1 and self._tick.isActive() \
                and tries < 12:   # (still sliding in: look once it's at rest, not at a bubble on its way)
            QTimer.singleShot(100, lambda: self._check_shown(n, 1, tries + 1))
            return
        if self.classic:   # (nothing to fall back to: just make sure it's on top)
            try:
                why = self._covered(self, "classic panel") if mw.isVisible() and not mw.isMinimized() else None
                if why:
                    log("the classic panel was covered, so it was raised again", why)
                    self.raise_()
            except Exception as e:  # noqa: BLE001
                log("checking the classic panel", e)
            return
        try:
            why = self._not_shown(stage)
        except Exception as e:  # noqa: BLE001
            log("checking the bubble", e)
            why = f"checking it failed ({e!r})"
        if why and why.startswith(_OUTSIDE) and again < 3:
            # (a reading taken while the window's bars change height between screens can be a few px off for a
            # moment: placed again and looked at again before it counts, never a verdict from one reading)
            self.relayout()
            QTimer.singleShot(250, lambda: self._check_shown(n, stage, tries, again + 1))
            return
        if why:
            self._fall_back(why)

    def _covered(self, w: QWidget, name: str) -> str | None:
        """Another widget on top of w's middle (a web view drawn over the bubble), or None."""
        c = w.mapTo(mw, QPoint(max(1, w.width() // 2), max(1, w.height() // 2)))
        hit = mw.childAt(c)
        if hit is None or hit is self or self.isAncestorOf(hit):
            return None
        # (only Anki's own window content counts, its views and the area that holds them: another add-on's overlay
        # above everything isn't the bubble's fault)
        cw = mw.centralWidget()
        if cw is not None and (hit is cw or cw.isAncestorOf(hit)):
            return f"{type(hit).__name__} {hit.objectName()!r} (the main window's content) is on top of the {name} at {c.x()},{c.y()}"
        return None

    def _not_shown(self, stage: int) -> str | None:
        """Why the bubble isn't visibly on screen (None: it is)."""
        W, H = mw.width(), mw.height()
        if not mw.isVisible() or mw.isMinimized():   # (nothing can be on screen: no verdict)
            return None
        if not QWidget.isVisible(self):
            return "the panel isn't visible"
        if self.width() < 40 or self.height() < 100:
            return f"the panel is {self.width()}x{self.height()}"
        b = self._bub.translated(0, self.y())
        if b.width() < 100 or b.left() < -1 or b.right() > W + 1 or (H >= 300 and (b.top() < -1 or b.bottom() > H + 1)):
            return f"{_OUTSIDE} {W}x{H} window: {b.x():.0f},{b.y():.0f} {b.width():.0f}x{b.height():.0f}"
        if stage == 1:
            return self._covered(self, "bubble")
        if not self._arrived():
            if self._target >= 1 and (self._tick.isActive() or self._p > 0):
                # still on its way after a second and a half (a busy or throttled window): put it in place
                log("the bubble was slow to open, so it was put in place", f"p={self._p:.3f} v={self._v:.3f}")
                self._tick.stop()
                self._p, self._v = 1.0, 0.0
                self._spring_done()
            else:
                return f"its opening stopped at {self._p:.2f} (timer {'on' if self._tick.isActive() else 'off'})"
        for name, w in (("header", self.header), ("site", self.stack)):
            g = w.geometry()
            if g.width() < 50 or g.height() < 20:
                return f"the {name} is {g.width()}x{g.height()}"
            if g.right() < 0 or g.left() > self.width() or g.bottom() < 0 or g.top() > self.height():
                return f"the {name} is off screen at {g.x()},{g.y()}"
            if w.isVisible():
                why = self._covered(w, name)
                if why:
                    return why
        return None

    def _fall_back(self, why: str) -> None:
        """The bubble didn't show: the classic side panel instead, now and next time (Profile > Explain switches
        back)."""
        if self.classic:
            return
        log("the floating bubble didn't show, so Explain uses the classic side panel", why)
        set_conf(side_panel="classic", side_panel_auto=why[:300])
        self.set_classic(True)
        self._watch += 1
        n = self._watch
        QTimer.singleShot(300, lambda: self._check_shown(n, 1))
        tooltip("Explain switched to the classic side panel on this computer. You can change this in Profile > Explain.",
                parent=mw, period=6000)

    def hide(self) -> None:
        if not self._open:
            if self._p <= 0:
                QWidget.hide(self)
            return
        self._open = False
        if self._arrived() and super().isVisible() and not self.classic and self._prefs["motion"]:
            # (Reduce motion: what it shows now fades out with it; sliding, the live site goes with it)
            try:
                self._snap = (self.tab, self.grab(QRect(int(self._bub.x() - self.x()), int(self._bub.y()),
                                                        int(self._bub.width()), int(self._bub.height()))).toImage())
            except RuntimeError:
                self._snap = None
        fw = QApplication.focusWidget()
        if fw is not None and self.isAncestorOf(fw):   # back to the card, so Anki's keys work again
            mw.web.setFocus()
        # out: back the way it came, past the window's right edge. The card area takes its room back at once (the
        # bubble and the bay still cover it, until the pages have painted it), and the pages glide home from where
        # they are as it goes (told first: their content stays put when the width comes back)
        self._go(0.0)
        self.relayout()
        self.visibilityChanged.emit(False)

    def _motion(self) -> float:
        from .theme import MOTION

        return MOTION.get(conf().get("motion", "relaxed"), 1.0)

    def _go(self, target: float) -> None:
        self._target = target
        if self.classic:   # no slide: open or closed at once
            self._tick.stop()
            self._p, self._v = target, 0.0
            self._spring_done()
            self.update()
            return
        if self._v == 0.0 and self._p in (0.0, 1.0):   # (from rest; a turn mid-way carries on the way it was going)
            self._fading = self._prefs["motion"]
        m = self._motion()
        if self._fading:   # Reduce motion: a quick cross-fade in place
            self._spring = (G.FADE[0] * m, G.FADE[1])
        else:   # in and out on the same critically damped spring (nothing was flicked, so nothing bounces), from
            # wherever it is now: turning round mid-slide keeps its speed
            self._spring = (G.SLIDE[0] * m, G.SLIDE[1])
        if (self._p, self._v) == (target, 0.0):   # (already there, e.g. closed again before its first step: home now)
            self._spring_done()
            self.update()
            return
        room = 0 if self._overlay else mw.width() - int(self._bub.x() - G.GUTTER)
        if not self._fading and room > 0:   # the pages glide on the same spring (Reduce motion: they change at once)
            self._told = True
            self._tell_pages("go", to=target, room=room, resp=self._spring[0], narrow=self._margin > 0, full=mw.width(),
                             hold=1 if target >= 1 and not self.classic else 0)
        self._run()

    def _run(self) -> None:
        if not self._tick.isActive():
            self._clock.restart()
            self._first = True
            self._tick.start(10)
            self.relayout()

    def _step(self) -> None:
        try:
            self._step_once()
        except Exception as e:  # noqa: BLE001  (never an error window on every frame: the classic panel instead)
            self._tick.stop()
            log("moving the bubble", e)
            self._fall_back(f"its animation failed ({e!r})")

    def _step_once(self) -> None:
        # (real time, so a slow frame while the card area reflows makes a bigger step, not a slower slide; capped
        # for a real stall, and the first step is one frame: the time it took to show isn't distance travelled)
        dt = min(0.017 if self._first else 0.067, max(0.001, self._clock.restart() / 1000.0))
        self._first = False
        busy = False
        if (self._p, self._v) != (self._target, 0.0):
            self._p, self._v = G.spring_step(self._p, self._v, self._target, dt, *self._spring)
            if self._target <= 0 and self._p <= 0:   # (out: never back past the edge)
                self._p, self._v = 0.0, 0.0
            if self._target >= 1 and self._p >= 1:   # (in: never past its place)
                self._p, self._v = 1.0, 0.0
            if G.at_rest(self._p, self._v, self._target):
                self._p, self._v = self._target, 0.0
                self._spring_done()
            else:
                busy = True
                if self._sliding():   # the bubble and its content, a step on (only moved: nothing else changes)
                    self.relayout()
        if self._hold is not None:   # (going out: has the card area painted its width back yet?)
            busy = True
            self._check_painted()
        if self._wt is not None:   # the width springing back from a rubber band
            self._w, self._wv = G.spring_step(self._w, self._wv, self._wt, dt, 0.3 * self._motion(), 1.0)
            if G.at_rest(self._w, self._wv, self._wt, 0.5):
                self._w, self._wv, self._wt = self._wt, 0.0, None
            else:
                busy = True
            self.relayout()
        if self._xf:   # (the card's old picture: held until it has shown its new width, then dissolving)
            busy = True
            self._xf_step(dt)
        if self._old is not None:   # (the old look cross-fading out under the bubble: only while the bay shows it)
            if self.classic or not self._bay_shown() or self._fade.elapsed() >= FADE_MS:
                self._old = None
            else:
                busy = True
        hv = 1.0 if (self._drag is not None or getattr(self, "_on", False)) else 0.0
        if abs(self._hover - hv) > 0.01:
            self._hover += (hv - self._hover) * min(1.0, dt * 14)
            busy = True
        else:
            self._hover = hv
        if not busy:
            self._tick.stop()
        self.update()

    def _spring_done(self) -> None:
        """The bubble has arrived (the card area gives up its room now, once: the pages' content is already where
        the new width puts it) or is home (it goes once the pages have painted their width back)."""
        self._fading = self._prefs["motion"]   # (at rest: a Reduce motion change that came mid-way applies from here)
        self.relayout()
        if not getattr(self, "_room_wait", False):   # (the room is coming, once the pages have glided there)
            self._settle_pages()   # (told, and no new width came to land on: a window too narrow to give room)
        if not self._open and self._p <= 0:
            self._gone()

    def _gone(self) -> None:
        if not self._open and self._p <= 0 and self._hold is None:
            self._old = None   # (nothing left to cross-fade: the timer can stop)
            QWidget.hide(self)
            self._pin(False)

    # ------------------------------------------------------------- resizing by the left edge
    def _on_edge(self, pos) -> bool:
        b = self._bub
        x = pos.x() + self.x()
        return self._open and abs(x - b.left()) <= 5 and b.top() + G.HEAD < pos.y() < b.bottom() - G.RADIUS

    def mouseMoveEvent(self, ev) -> None:
        pos = ev.position().toPoint()
        if self._drag is not None:
            self._w = G.drag_width(self._drag[1], self._drag[0] - ev.globalPosition().x(), mw.width())
            self.relayout()
            return
        on = self._on_edge(pos)
        if on != getattr(self, "_on", False):
            self._on = on
            self.setCursor(Qt.CursorShape.SizeHorCursor if on else Qt.CursorShape.ArrowCursor)
            self._run()

    def leaveEvent(self, _ev) -> None:
        if getattr(self, "_on", False) and self._drag is None:
            self._on = False
            self.unsetCursor()
            self._run()

    def mousePressEvent(self, ev) -> None:
        if ev.button() == Qt.MouseButton.LeftButton and self._on_edge(ev.position().toPoint()):
            self._wt = None
            self._drag = (ev.globalPosition().x(), self._bub.width())
            self._run()

    def mouseDoubleClickEvent(self, ev) -> None:
        if self._on_edge(ev.position().toPoint()):   # back to the usual width
            self._spring_width_to(G.DEF_W4 if len(chosen_sites()) > 3 else G.DEF_W)

    def mouseReleaseEvent(self, _ev) -> None:
        if self._drag is None:
            return
        self._drag = None
        lo, hi = G.limits(mw.width())
        self._spring_width_to(max(lo, min(hi, self._w)))

    def _spring_width_to(self, w: float) -> None:
        set_conf(side_w=int(round(w)))
        if abs(w - self._w) < 0.5:
            self._w = w
            self.relayout()
            return
        self._wt, self._wv = float(w), 0.0
        self._run()

    # ------------------------------------------------------------- tabs
    def show_tab(self, tab: str) -> None:
        self.tab = tab   # (just for now: Explain opens on your main site each time)
        view = self._site_view(tab)
        if getattr(view, "_lumen_loaded", False) and view.property("lumenDrawn"):
            self.stack.setCurrentWidget(view)
        else:   # still loading (or not drawn yet): the backdrop until it has painted something
            self._wait.text = f"Opening {SITE_NAMES.get(tab, tab)}…"
            self._wait.update()
            self.stack.setCurrentWidget(self._wait)
            if getattr(view, "_lumen_loaded", False):
                self._bring_in(view)
        self.push_state()

    def _bring_in(self, view) -> None:
        """A site that has loaded takes the wait card's place. A web view that has never been on screen has drawn
        nothing yet, and Qt showed it black for a frame or two as it first appeared (a dark box in the light themes):
        so it first draws out of sight beside the stack (not its current page, so the stack leaves it there), and takes
        its place once the page has made a frame there (at most FIRST_MS) and the bubble is at rest (_drawn)."""
        if view.property("lumenDrawn"):
            self._drawn(view)
            return
        if view.property("lumenParked"):
            return
        view.setProperty("lumenParked", True)
        st = self.stack.size()
        view.setGeometry(-20000, 0, max(100, st.width()), max(100, st.height()))
        view.show()
        try:
            view.page().runJavaScript(_FIRST_FRAME_JS, _FRAME_WORLD)
        except RuntimeError:
            pass
        self._ask_framed(view, 0)
        QTimer.singleShot(FIRST_MS, lambda: self._drawn(view))

    def _ask_framed(self, view, n: int) -> None:
        """Has the page made a frame out of sight yet? Asked every FIRST_ASK ms while it's parked."""
        def got(r) -> None:
            try:
                if view.property("lumenDrawn"):
                    return
            except RuntimeError:   # (Qt has already deleted it)
                return
            if r:
                QTimer.singleShot(FIRST_ASK, lambda: self._drawn(view))   # (a frame for Qt to have taken it in)
            elif n * FIRST_ASK < FIRST_MS:
                QTimer.singleShot(FIRST_ASK, lambda: self._ask_framed(view, n + 1))
        try:
            view.page().runJavaScript(_FRAMED_JS, _FRAME_WORLD, got)
        except RuntimeError:
            pass

    def _drawn(self, view, n: int = 0) -> None:
        try:
            view.setProperty("lumenDrawn", True)
            if self.stack.currentWidget() is view:
                return
            if next((t for t, v in self._views.items() if v is view), None) == self.tab:
                # (not while the bubble is still sliding in or the card's old picture is over the page: a site first
                # on screen as the window is drawn anew for the card area's new width still came up black for some
                # frames. Those last about a second at most; until then the wait card stays)
                if (self._sliding() or self._xf) and n < FIRST_WAIT // FIRST_ASK:
                    QTimer.singleShot(FIRST_ASK, lambda: self._drawn(view, n + 1))
                    return
                view.setGeometry(self.stack.rect())
                self.stack.setCurrentWidget(view)
            else:
                view.hide()   # (another site was asked for meanwhile: this one waits off the stack like any other)
        except RuntimeError:   # (Qt has already deleted it)
            pass

    def _site_view(self, tab: str):
        if tab in self._views:
            return self._views[tab]
        from aqt.qt import QWebEnginePage, QWebEngineView

        class Page(QWebEnginePage):
            # Links / sign-in pages that open a new window load here instead.
            def createWindow(self, _type):
                return self

        view = QWebEngineView(self.stack)
        # (at the size it will have from the start: a new view is 100x30, and a page laid out that small shows
        # scrollbars, which could flash when the bubble first arrives)
        st = self.stack.size()
        view.resize(st if st.width() > 100 and st.height() > 100 else
                    QSize(int(self._w) - 2 * G.RIM, max(400, mw.height() - 120)))
        page = Page(web_profile(), view)
        view.setPage(page)
        self._theme_view(view)

        def loaded(_ok, t=tab, v=view) -> None:
            if getattr(v, "_lumen_loaded", False):
                return
            v._lumen_loaded = True
            if self.tab == t and self.stack.currentWidget() is self._wait:
                self._bring_in(v)
        view.loadFinished.connect(loaded)
        if tab == "google":
            view.loadStarted.connect(self._g_started)
            view.loadFinished.connect(self._g_loaded)
        view.setUrl(QUrl(SITES[tab] if signed_in(tab) else LOGIN[tab]))   # not signed in yet: its sign-in page
        self.stack.addWidget(view)
        self._views[tab] = view
        return view

    def signed_now(self) -> None:
        """You just signed in to a site: leave its sign-in page for the site itself."""
        for site, was in list(self._was_signed.items()):
            now = signed_in(site)
            if now and not was and site in self._views:
                self._views[site].setUrl(QUrl(SITES[site]))
            self._was_signed[site] = now

    def visible_sites(self) -> list:
        """Your sites (and the one on screen)."""
        sites = chosen_sites()
        return [s for s in SITES if s in sites or s == self.tab]

    def push_state(self) -> None:
        card = ai.current_card()
        deck = None if card is not None else ai.deck_topic()   # the study page: the button asks about the deck
        state = {
            "tab": self.tab,
            "hasCard": card is not None,
            "deck": deck,
            # nothing to explain yet (home, or a deck whose name says nothing): what to do, shown in the header
            "hint": None if (card is not None or deck) else (
                "Start studying to explain the card on screen." if mw.state == "overview"
                else "Start studying a deck to explain its cards."),
            "flipped": card is not None and getattr(mw.reviewer, "state", "") == "answer",
            "buddy": brain.available() and brain.provider() in brain.QUICK and bool(conf().get("gemini_phrase", True))
                     and self.tab not in OWN_SIGNIN,   # (OpenEvidence's short question is always written as is)
            "sites": self.visible_sites(),
            "gate": not signed_in(self.tab),   # sign in first (Claude and ChatGPT)
            "names": SITE_NAMES,
            "gmode": "search" if _web.get("ai_off") else ai.google_mode(),   # Google: AI Mode or Search; Profile > Explain
        }
        self.header.eval(f"window.lumenSide && lumenSide.state({json.dumps(state)});")

    # ------------------------------------------------------------- actions
    def explain(self) -> None:
        d = ai.explain_inputs()
        if not d:
            topic = ai.deck_topic()
            if topic:   # the study page: about the deck you're on
                self.explain_deck(topic)
            else:   # nothing to explain yet: say what to do, right in the header
                self.push_state()
                self.header.eval("window.lumenSide && lumenSide.hint && lumenSide.hint();")
            return
        tab = self.tab
        if not signed_in(tab):   # Claude and ChatGPT need you signed in first (with your own account)
            self.gate(tab)
            return
        if tab == "google":  # instant: the whole card for AI Mode, or key words around its answer for Search
            self._deliver(tab, ai.google_query(), fallback=ai.google_query(mode="search"))
            return
        if tab == "openevidence":   # instant: a short clinical question (ai.evidence_prompt says why)
            self._deliver(tab, ai.evidence_prompt(d))
            return
        # only a quick service words it (it gets about a second): never your ChatGPT plan, a model on this
        # computer, or OpenRouter's few free requests a day
        if not (brain.available() and brain.provider() in brain.QUICK and conf().get("gemini_phrase", True)):
            self._deliver(tab, ai.template_prompt(d))
            return
        # your study assistant phrases it for the site you're on; your preset is the fallback
        self.header.eval("window.lumenSide && lumenSide.busy && lumenSide.busy(true);")
        mw.web.eval("window.lumenMascot && lumenMascot.busy(true);")

        state = {"sent": False}

        def finish(text) -> None:
            if state["sent"]:
                return  # already delivered (the fallback beat the AI, or vice versa)
            state["sent"] = True
            self.header.eval("window.lumenSide && lumenSide.busy && lumenSide.busy(false);")
            mw.web.eval("window.lumenMascot && lumenMascot.busy(false);")
            self._deliver(tab, text or ai.template_prompt(d))

        def done(text, err) -> None:
            finish(None if err else text)  # any problem → the preset, silently

        # Never keep you waiting: if your assistant hasn't phrased it within a second, use your preset.
        QTimer.singleShot(int(float(conf().get("explain_wait_seconds", 1)) * 1000), lambda: finish(None))
        brain.run(lambda: ai.craft_prompt(d, tab), done)

    def explain_deck(self, topic: str) -> None:
        """The study page's 'Explain deck': an overview of the deck you're on (your Explain settings added)."""
        tab = self.tab
        if tab == "google":
            self._deliver(tab, ai.deck_google(topic), fallback=ai.deck_google(topic, "search"))
            return
        if tab == "openevidence":
            from . import profile

            text = ai.evidence_question(ai.deck_question(topic), profile.get().get("about") or "")
        else:
            text = ai.question_prompt(ai.deck_question(topic))
        if not signed_in(tab):
            self.gate(tab, text)
            return
        self._deliver(tab, text)

    def gate(self, tab: str, text: str | None = None) -> None:
        """Not signed in to this site yet: show its sign-in page (your question, if any, is copied)."""
        self.show_tab(tab)
        self._site_view(tab).setUrl(QUrl(LOGIN[tab]))
        if text:
            QApplication.clipboard().setText(text)
        tooltip(f"Sign in to {SITE_NAMES[tab]} here first"
                + (f". Your question was copied, so you can paste it with {key_label('Ctrl+V')}." if text else ", then press Explain again."),
                parent=self, period=5000)

    def _deliver(self, tab: str, text: str | None, fallback: str | None = None) -> None:
        """Put `text` on the site. Google: `fallback` is the short Search query, if AI Mode doesn't load."""
        if not text:
            return
        if tab == "google":
            mode = ai.google_mode()
            if mode == "ai" and fallback and _web.get("ai_off"):   # AI Mode didn't load earlier: straight to Search
                self._open_google(ai.google_url(fallback, "search"))
            else:
                self._open_google(ai.google_url(text), ai.google_url(fallback, "search") if mode == "ai" and fallback else None)
        elif tab in OWN_SIGNIN:
            self._fill_question_box(tab, self._site_view(tab), text)
        else:
            self._type_into_site(self._site_view(tab), text)

    # ------------------------------------------------------------- Google
    # AI Mode (udm=50) isn't offered everywhere, and Google may send an embedded browser somewhere else (a plain
    # search, an error page, nothing at all). Its load is watched: anything but an AI Mode page within a few seconds,
    # and Explain shows a regular search for the card's key words instead, and says so once.
    _G_BAD = re.compile(r"that.s an error|unusual traffic|(isn.t|not) (available|supported) (in your|for your|here)|"
                        r"update your browser|browser (is|isn.t) (no longer )?supported|too large to process|"
                        r"request-uri too large|ai mode (isn.t|is not) available|can.t be reached|\bERR_[A-Z_]{4,}", re.I)

    def _open_google(self, url: str, fallback: str | None = None) -> None:
        view = self._site_view("google")
        self._gw = {"fallback": fallback, "started": False, "done": fallback is None}
        self._navigate(view, url)
        self._front(view)
        if fallback:
            w = self._gw
            QTimer.singleShot(9000, lambda: self._g_timeout(w))

    def _navigate(self, view, url: str) -> None:
        """Load url even when it's already the page on screen (the same question again: ask again)."""
        q = QUrl(url)
        if view.url() == q:
            view.reload()
        else:
            view.load(q)

    def _front(self, view) -> None:
        """The site on screen, with the keyboard (it's loading: the wait card until it has painted)."""
        if getattr(view, "_lumen_loaded", False) and self.stack.currentWidget() is not view:
            self._bring_in(view)
        view.setFocus()

    def _g_started(self) -> None:
        if self._gw is not None:
            self._gw["started"] = True

    def _g_loaded(self, ok: bool) -> None:
        w = self._gw
        view = self._views.get("google")
        if w is None or w["done"] or view is None or not w["started"]:
            return
        u = view.url()
        if u.host().startswith(("consent.", "accounts.")):   # waiting for you: Google's cookie choice, or sign-in
            return
        if ok and "udm=50" not in u.toString() and u.host() and not _is_google(u.host()):
            w["done"] = True   # (you went on to another site from there: nothing more to watch)
            return
        w["loaded"] = w.get("loaded") or ok
        if not ok:   # (or a load cut short by the next one: look again once things have settled)
            QTimer.singleShot(2500, lambda: self._g_probe(w))
        elif "udm=50" not in u.toString():
            self._g_fail(w, f"Google went to {u.toString()[:160]}")
        else:   # an AI Mode page: in a moment, make sure it isn't an error page or blank
            QTimer.singleShot(1500, lambda: self._g_probe(w))

    _G_PROBE = ("(function(){var t=((document.body&&document.body.innerText)||'').trim();"
                "return {n:t.length,t:document.title||'',h:t.slice(0,600)};})()")

    def _g_probe(self, w, final: bool = False) -> None:
        view = self._views.get("google")
        if w is not self._gw or w["done"] or view is None:
            return

        def got(r) -> None:
            if w is not self._gw or w["done"]:
                return
            u = view.url()
            if u.host().startswith(("consent.", "accounts.")):   # waiting for you
                return
            if "udm=50" in u.toString() and isinstance(r, dict) and self._G_BAD.search(r.get("t", "") + " " + r.get("h", "")):
                self._g_fail(w, f"Google said: {(r.get('t') or r.get('h', ''))[:160]!r}")   # (an error page)
            elif not w.get("loaded"):   # no page has come back for the question yet
                if final:
                    self._g_fail(w, "Google didn't answer")
            elif "udm=50" not in u.toString():
                if _is_google(u.host()):
                    self._g_fail(w, f"Google went to {u.toString()[:160]}")
                else:
                    w["done"] = True   # (you've gone on to another site)
            elif not isinstance(r, dict):
                if final:
                    self._g_fail(w, "the page couldn't be read")
            elif self._G_BAD.search(r.get("t", "") + " " + r.get("h", "")):
                self._g_fail(w, f"Google said: {(r.get('t') or r.get('h', ''))[:160]!r}")
            elif r.get("n", 0) < 30:   # nothing on it yet: one more look in a moment
                if final:
                    self._g_fail(w, "the page stayed blank")
                else:
                    QTimer.singleShot(3000, lambda: self._g_probe(w, final=True))
            else:
                w["done"] = True   # AI Mode is there
        view.page().runJavaScript(self._G_PROBE, got)

    def _g_timeout(self, w) -> None:
        """Nine seconds on: still nothing that reads as AI Mode?"""
        if w is self._gw and not w["done"]:
            view = self._views.get("google")
            if view is not None and view.url().host().startswith(("consent.", "accounts.")):
                return   # (it's waiting for you)
            self._g_probe(w, final=True)

    def _g_fail(self, w, why: str) -> None:
        if w["done"] or not w.get("fallback"):
            return
        w["done"] = True
        log("Google AI Mode didn't load, so Explain showed a regular search", why)
        _web["ai_off"] = True   # (for the rest of this session: straight to Search)
        view = self._site_view("google")
        self._navigate(view, w["fallback"])
        if self.tab != "google":   # (you went on to another site meanwhile: it stays in front, the search waits)
            return
        self._front(view)
        self.push_state()
        if not _web.get("ai_note"):
            _web["ai_note"] = True
            tooltip("AI Mode isn't available here, so this is a regular search. You can switch in Profile > Explain.",
                    parent=self, period=7000)

    def _type_into_site(self, view, text: str, tries: int = 0) -> None:
        """Put text in claude.ai / chatgpt.com's message box (after anything
        already typed). It is not sent: you press Enter. A site that's still loading gets a few seconds."""
        js = (
            "(function(t){"
            # the first VISIBLE box, a rich editor first (a site may keep a hidden fallback textarea ahead of it)
            "var c=[].slice.call(document.querySelectorAll('#prompt-textarea, div.ProseMirror[contenteditable=true],"
            " [contenteditable=true], textarea')).filter(function(e){return e.getClientRects().length&&"
            "getComputedStyle(e).visibility!=='hidden'&&!e.disabled&&!e.readOnly;});"
            "var el=c.filter(function(e){return e.isContentEditable;})[0]||c[0];"
            "if(!el)return false;el.focus();"
            "var cur=el.tagName==='TEXTAREA'?el.value:el.innerText;"
            "if(cur.trim())t='\\n\\n'+t;"
            "if(el.tagName==='TEXTAREA'){el.setRangeText(t,el.value.length,el.value.length,'end');"
            "el.dispatchEvent(new Event('input',{bubbles:true}));}"
            "else{var s=getSelection();s.selectAllChildren(el);s.collapseToEnd();"
            "document.execCommand('insertText',false,t);}return true;})(" + json.dumps(text) + ")"
        )

        def done(ok) -> None:
            if ok:
                view.setFocus()
            elif tries < 14:   # still loading (the first time can take a few seconds)
                QTimer.singleShot(600, lambda: self._type_into_site(view, text, tries + 1))
            else:
                QApplication.clipboard().setText(text)
                tooltip(f"Sign in to the site first. Your question was copied, so you can paste it with {key_label('Ctrl+V')}.", parent=self)

        view.page().runJavaScript(js, done)

    def _fill_question_box(self, tab: str, view, text: str, tries: int = 0) -> None:
        """Put text in the question box of a site Lumen knows little about (OpenEvidence): the box you're in,
        else the biggest visible one. It is not sent: you press Enter. No box (signed out, or the page
        changed): the question is copied for you to paste."""
        def done(ok) -> None:
            if ok:
                view.setFocus()
            elif tries < 14:   # still loading (the first time can take a few seconds)
                QTimer.singleShot(600, lambda: self._fill_question_box(tab, view, text, tries + 1))
            else:
                QApplication.clipboard().setText(text)
                tooltip(f"Question copied. Paste it into {SITE_NAMES.get(tab, tab)} with {key_label('Ctrl+V')}.", parent=self, period=6000)

        view.page().runJavaScript(FILL_JS % json.dumps(text), done)

    def new_chat(self) -> None:
        self._site_view(self.tab).setUrl(QUrl(SITES[self.tab]))

    def open_menu(self, x: int, y: int, sites: bool = False) -> None:
        m = QMenu(self)
        m.setStyleSheet(self._menu_css)
        if sites:   # a narrow sidebar shows only the site you're on: the others are here
            for s in self.visible_sites():
                a = m.addAction(SITE_NAMES.get(s, s), lambda s=s: self.show_tab(s))
                a.setCheckable(True)
                a.setChecked(s == self.tab)
            m.addSeparator()
        m.addAction("New question" if self.tab in OWN_SIGNIN else "New chat", self.new_chat)
        m.addAction("Search PubMed for this card", self.search_pubmed)
        if not signed_in(self.tab):   # (in case a site renames the cookie Lumen looks for)
            m.addAction(f"I'm already signed in to {SITE_NAMES[self.tab]}", lambda t=self.tab: trust(t))
        m.addSeparator()
        m.addAction("Choose sites…", _open_explain_settings)   # your sites, main site, depth, sources: in Profile
        self._menu = m
        m.popup(self.header.mapToGlobal(QPoint(x, y)))

    def search_pubmed(self) -> None:
        q = ai.google_query(why=False)
        if not q:
            tooltip("Open a card first", parent=self)
            return
        openLink("https://pubmed.ncbi.nlm.nih.gov/?term=" + quote_plus(q))

    # ------------------------------------------------------------- bridge
    def on_bridge(self, cmd: str):
        try:
            return self._on_bridge(cmd)
        except Exception as e:  # noqa: BLE001  (logged, and said, never silent)
            log(f"the header's {cmd[:40]!r}", e)
            if cmd in ("lumen:side:explain", "lumen:side:signin"):
                tooltip("Explain couldn't do that just now. Anki's console has the details.", parent=self, period=5000)
            return None

    def _on_bridge(self, cmd: str):
        if cmd.startswith("lumen:side:"):
            cmd = cmd[len("lumen:side:"):]
            if cmd == "ready":
                self.push_state()
            elif cmd.startswith("tab:"):
                self.show_tab(cmd[4:])
            elif cmd == "explain":
                self.explain()
            elif cmd == "signin":
                sign_in(self.tab)
            elif cmd.startswith("trust:"):
                trust(cmd[6:])
            elif cmd.startswith("menu:"):
                v = [int(float(n)) for n in cmd[5:].split(",")]
                self.open_menu(v[0], v[1], sites=len(v) > 2 and v[2] == 1)
            elif cmd == "close":
                self.hide()
            elif cmd.startswith("prefs:"):   # Reduce motion / transparency, Increase contrast (from the header page)
                try:
                    v = json.loads(cmd[6:])
                except ValueError:
                    return None
                now = {k: bool(v.get(k)) for k in self._prefs} if isinstance(v, dict) else self._prefs
                global _media
                _media = dict(now)
                if now != self._prefs:
                    self._prefs = now
                    if (self._p, self._v) == (self._target, 0.0):   # (at rest; mid-way, it carries on as it began)
                        self._fading = now["motion"]
                        self.relayout()
                    self._new_look(fade=False)
            return None
        return None


SideDock = SidePanel   # (its old name)


# ----------------------------------------------------------------- helpers


def _set_review_shortcuts(enabled: bool) -> None:
    for sc in getattr(mw, "stateShortcuts", []) or []:
        try:
            if sc.objectName().startswith("lumen-remote"):
                continue   # remote buttons: remote_input.py switches their typing keys off by itself
            sc.setEnabled(enabled)
        except RuntimeError:
            pass


# is a field of your assistant's (the chat, the bar, a key field, a chip) focused in the main window?
_CHAT_FOCUSED_JS = ("(function(){var a=document.activeElement;"
                    "return !!(a&&a!==document.body&&a.closest&&a.closest("
                    "'.as-bubbles,.as-root,.as-chips,.as-key,.as-confirm,.as-panel'));})()")


def _repair_review_shortcuts(*_args) -> None:
    """A new question: if the chat isn't focused, Anki's review keys are on (mends a focus:0 that never
    arrived, for example when the chat's page was replaced while you typed)."""
    try:
        if mw.state != "review" or not any(not sc.isEnabled() for sc in (mw.stateShortcuts or [])
                                           if not sc.objectName().startswith("lumen-remote")):
            return
        mw.web.page().runJavaScript(_CHAT_FOCUSED_JS, lambda busy: busy or _set_review_shortcuts(True))
    except (RuntimeError, AttributeError):
        pass


_MEDIA_JS = ("JSON.stringify({motion:matchMedia('(prefers-reduced-motion: reduce)').matches,"
             "transparency:matchMedia('(prefers-reduced-transparency: reduce)').matches,"
             "contrast:matchMedia('(prefers-contrast: more)').matches})")
_media = None   # Reduce motion, Reduce transparency, Increase contrast, as the pages see them (None: not asked yet)


def _read_media(*_args) -> None:
    """Ask the main window's page for the system's Reduce motion and the rest, before Explain first opens: the
    bubble's header reports them only once it has loaded, partway through its first slide."""
    if _media is not None:
        return

    def got(r) -> None:
        global _media
        try:
            v = json.loads(r) if isinstance(r, str) else None
        except ValueError:
            v = None
        if isinstance(v, dict) and _media is None:
            _media = {k: bool(v.get(k)) for k in ("motion", "transparency", "contrast")}

    try:
        mw.web.page().runJavaScript(_MEDIA_JS, got)
    except (RuntimeError, AttributeError):
        pass


def toggle() -> None:
    """The top bar's Explain button (and More's, the dock's, Tools > Lumen's): open or close."""
    try:
        _toggle()
    except Exception as e:  # noqa: BLE001  (logged; then the classic panel, which has the fewest moving parts)
        log("opening or closing Explain", e)
        if _dock is not None and not _dock.classic:
            _dock._fall_back(f"opening it failed ({e!r})")
            try:
                if not _dock.isVisible():
                    _dock.show()
                _dock.raise_()
                _dock.push_state()
            except Exception as e2:  # noqa: BLE001
                log("opening the classic panel", e2)
        else:
            tooltip("Explain couldn't open just now. Anki's console has the details.", period=5000)


def _toggle() -> None:
    global _dock
    if _dock is None:
        _dock = SidePanel()
        _dock.visibilityChanged.connect(lambda vis: vis or _set_review_shortcuts(True))
        _dock.show()
    elif _dock.isVisible():
        _dock.hide()
        return
    else:
        _dock.show()
        if _dock.tab != primary():   # Explain opens on your main site each time
            _dock.show_tab(primary())
    _dock.raise_()
    _dock.push_state()


def ask(question: str) -> str:
    """Your assistant's ask_explain (and the ⌘K bar's "Explain …"): open the Explain sidebar on your main
    site (or another of your sites you're signed into), with your question written in its message box.
    You press Enter. Not signed in anywhere yet: its sign-in page, with the question copied. Returns the
    site's name."""
    if _dock is None or not _dock.isVisible():
        toggle()
    d = _dock
    sites = chosen_sites()
    tab = next((s for s in [primary()] + sites if signed_in(s)), primary())
    if not signed_in(tab):
        d.gate(tab, ai.question_prompt(question))
        return SITE_NAMES[tab]
    if tab != d.tab:
        d.show_tab(tab)
    if tab == "google":   # (the same words for AI Mode and, if it doesn't load, Search)
        d._deliver(tab, question.strip(), fallback=question.strip())
        return SITE_NAMES[tab]
    if tab == "openevidence":
        from . import profile

        text = ai.evidence_question(question, profile.get().get("about") or "")
    else:
        text = ai.question_prompt(question)
    d._deliver(tab, text)
    return SITE_NAMES[tab]


# ----------------------------------------------------------------- explain what you selected
# Select words on the card, right-click: "Explain “…”" writes a question about just that part (the card is
# background) in your main site's message box. You press Enter. Works in the reviewer, on the study page,
# and in the Browser's card preview and the card template preview.
_SELECTION_VIEWS = {"MAIN", "PREVIEWER", "CARD_LAYOUT"}


def _selection_sites() -> list:
    """Where a selection can go: the site on screen (sidebar open) or your main site, then your other
    sites you're signed into. Not signed in anywhere: your main site (its sign-in page)."""
    sites = chosen_sites()
    first = _dock.tab if (_dock is not None and _dock.isVisible() and _dock.tab in sites) else primary()
    order = [first] + [s for s in sites if s != first]
    return [s for s in order if signed_in(s)] or [first]


def explain_selection(text: str, card=None, site: str | None = None, reviewer: bool = True) -> None:
    """Open the Explain sidebar with a question about `text` (a part of `card`, else the card you're
    reviewing when `reviewer`, else none) in the site's message box. Nothing is sent: you press Enter."""
    if not ai.clean_selection(text)[0]:
        return
    d = ai.explain_inputs(card) if (card is not None or reviewer) else None
    extras = None if d else ai.your_settings()
    tab = site if site in SITES else _selection_sites()[0]
    if tab == "openevidence":   # its own, shorter style (your words first all the same)
        prompt = ai.evidence_selection_prompt(text, d, extras)
    else:
        prompt = ai.selection_prompt(text, d, extras)
    if not mw.isActiveWindow():   # (from the Browser's preview: the sidebar is in the main window)
        mw.raise_()
        mw.activateWindow()
    if _dock is None or not _dock.isVisible():
        toggle()
    dock = _dock
    if not signed_in(tab):
        dock.gate(tab, prompt)
        return
    if tab != dock.tab:
        dock.show_tab(tab)
    if tab == "google":   # AI Mode: your words + the card as context; Search: a short search
        on = card if card is not None else (ai.current_card() if reviewer else None)
        dock._deliver(tab, ai.selection_query(text, on), fallback=ai.selection_query(text, on, "search"))
    else:
        dock._deliver(tab, prompt)
    dock.raise_()


def _card_of(webview):
    """The card a preview window shows (the reviewer's own card is found by explain_inputs)."""
    win = webview.window()
    for name in ("card", "rendered_card"):
        c = getattr(win, name, None)
        try:
            c = c() if callable(c) else c
        except Exception:  # noqa: BLE001
            c = None
        if c is not None and hasattr(c, "note"):
            return c
    return None


def on_context_menu(webview, menu) -> None:
    """Right-click with text selected on a card: Lumen's Explain items below Anki's own. No selection:
    Anki's menu as it was."""
    try:
        kind = getattr(getattr(webview, "kind", None), "name", "")
        if kind not in _SELECTION_VIEWS or (kind == "MAIN" and mw.state not in ("review", "overview")):
            return
        text = webview.selectedText() if webview.hasSelection() else ""
        label = ai.selection_label(text)
    except (RuntimeError, AttributeError):
        return
    if not label:
        return
    main = kind == "MAIN"
    card = None if main else _card_of(webview)
    sites = _selection_sites()
    if menu.actions():
        menu.addSeparator()
    menu.addAction(f"Explain \u201c{label}\u201d", lambda: explain_selection(text, card, sites[0], main))
    if len(sites) > 1:
        sub = menu.addMenu("Explain with")
        for s in sites[1:]:
            sub.addAction(SITE_NAMES.get(s, s), lambda s=s: explain_selection(text, card, s, main))


def _focused_selection() -> str:
    """Text you selected on the card, while the card has the keyboard (else "")."""
    try:
        if mw.state not in ("review", "overview"):
            return ""
        w, fw = mw.web, QApplication.focusWidget()
        if fw is None or not (fw is w or w.isAncestorOf(fw)) or not w.hasSelection():
            return ""
        return w.selectedText()
    except (RuntimeError, AttributeError):
        return ""


def shortcut() -> None:
    """Tools → Lumen → Explain. Its key (Ctrl+Shift+L) with words selected on the card explains
    just those words; otherwise it opens or closes the sidebar (as the menu item always does)."""
    mods = QApplication.keyboardModifiers()
    by_key = bool(mods & Qt.KeyboardModifier.ControlModifier) and bool(mods & Qt.KeyboardModifier.ShiftModifier)
    text = _focused_selection() if by_key else ""
    if ai.clean_selection(text)[0]:
        explain_selection(text)
    else:
        toggle()


def refresh(*_args) -> None:
    if _dock is not None and _dock.isVisible():
        _dock.push_state()
        _dock._reread()   # (a card can bring its own background colour: the bay follows it)


def on_theme_changed() -> None:
    if _dock is not None:
        _dock.apply_theme()


def on_frost_changed() -> None:
    """Focus turned on or off: the bay under the bubble frosts or clears with the pages (a cross-fade)."""
    if _dock is not None:
        try:
            _dock._new_look(fade=True)
        except RuntimeError:
            pass


def webviews():
    return [_dock.header] if _dock is not None else []


def pinned_width() -> int:
    """The window width the main window's pages pin their tint to while the bubble has room of its own (else 0)."""
    try:
        return _dock.pinned_width() if _dock is not None else 0
    except RuntimeError:
        return 0


def _open_explain_settings() -> None:
    from . import profile

    profile.show(section="explain")


def setup() -> None:
    # (Ctrl+Shift+L belongs to the Tools → Lumen menu item: a second binding made the key ambiguous, so Qt ran neither)
    gui_hooks.reviewer_did_show_question.append(refresh)
    gui_hooks.reviewer_did_show_question.append(_repair_review_shortcuts)
    gui_hooks.reviewer_did_show_answer.append(refresh)
    gui_hooks.state_did_change.append(refresh)
    gui_hooks.state_did_change.append(_read_media)
    gui_hooks.webview_will_show_context_menu.append(on_context_menu)   # "Explain “…”" for selected text
    # know which sites you're signed into before you open the sidebar (Profile and the tour show it)
    gui_hooks.profile_did_open.append(lambda: QTimer.singleShot(2500, web_profile))
