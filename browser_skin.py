"""A cleaner Browse window.

Styling only: Qt style rules that match only a Browse window wearing Lumen's look, a couple of
cosmetic view settings (no grid lines, roomier rows) and a colour override for
the note editor. No widget is removed, moved or replaced, so every menu,
shortcut, column, context-menu action and sidebar item keeps working, and
Anki's own row colours for flagged / marked / suspended cards still show.
"""

from __future__ import annotations

import re

import aqt
from aqt import gui_hooks, mw

from .util import conf, effective_theme

# Full palettes for Qt-drawn UI. Keys:
#   bg      window background        side   sidebar background
#   surf    table / panels           input  text fields
#   fg/fg2  primary / secondary text border hairlines
#   acc     accent                   ink    text on accent
#   hover   row hover                soft   subtle accent fill (sidebar selection)
PALETTES = {
    "glass": dict(bg="#f5f5f7", side="#ececf0", surf="#ffffff", input="#ffffff", fg="#1d1d1f", fg2="#6e6e73",
                  border="#e0e0e5", acc="#0a84ff", ink="#ffffff", hover="#f0f0f3", soft="#e3eefc", dark=False),
    "midnight": dict(bg="#0f1013", side="#16171b", surf="#1a1b20", input="#202127", fg="#f2f2f7", fg2="#a1a1aa",
                     border="#2a2b31", acc="#4c9dff", ink="#06121f", hover="#22232a", soft="#1d2f4a", dark=True),
    "sakura": dict(bg="#fdf6f8", side="#f8ebef", surf="#ffffff", input="#ffffff", fg="#3a1f2b", fg2="#8a6273",
                   border="#efdde3", acc="#d6336c", ink="#ffffff", hover="#fbeff3", soft="#f9d9e4", dark=False),
    "forest": dict(bg="#0f1712", side="#132019", surf="#16241c", input="#1b2b22", fg="#e8f3ea", fg2="#9db5a4",
                   border="#24372b", acc="#5fd38d", ink="#062012", hover="#1d2f24", soft="#1f3d2b", dark=True),
    "fjord": dict(bg="#1b2029", side="#20262f", surf="#242a35", input="#2a303c", fg="#eceff4", fg2="#b4bccc",
                  border="#323a47", acc="#88c0d0", ink="#10202a", hover="#2b323e", soft="#2c4450", dark=True),
    "ember": dict(bg="#fbf7f2", side="#f4ece3", surf="#ffffff", input="#ffffff", fg="#2b1d12", fg2="#85694f",
                  border="#ece3d9", acc="#e8590c", ink="#ffffff", hover="#f7efe6", soft="#fbdcc8", dark=False),
}


def palette(night: bool | None = None) -> dict:
    """The Lumen theme's palette, kept in step with Anki's light/dark mode:
    Anki draws the sidebar icons light or dark to match its own mode, so the
    background must agree or the icons disappear. If they disagree we keep the
    theme's accent on the matching light/dark base. `night` asks for one mode
    explicitly (Anki's pages carry both and switch with Anki)."""
    if night is None:
        try:
            from aqt.theme import theme_manager

            night = bool(theme_manager.night_mode)
        except Exception:
            night = False
    t = effective_theme()
    if t == "system":
        t = "midnight" if night else "glass"
    if t == "custom":
        from .util import active_picture

        bg = active_picture()
        p = dict(PALETTES["midnight" if bg.get("dark") else "glass"])
        p["acc"] = bg.get("accent", p["acc"])
        p["ink"] = "#0b0b10" if p["dark"] else "#ffffff"
    else:
        p = dict(PALETTES.get(t, PALETTES["glass"]))
    if p["dark"] != night:
        base = dict(PALETTES["midnight" if night else "glass"])
        base["acc"] = p["acc"]
        base["ink"] = "#ffffff" if not night else "#0b0b0f"
        p = base
    return p


def _chevrons(color: str) -> tuple[str, str]:
    """Write right/down chevron SVGs in the given colour; return their paths
    (QSS needs real files). Styling the tree's branch area turns off Qt's
    built-in arrows, so we draw our own."""
    import os

    folder = os.path.join(mw.addonManager.addonsFolder(__name__.split(".")[0]), "user_files", "qss")
    os.makedirs(folder, exist_ok=True)
    tag = color.lstrip("#")
    paths = []
    for name, d in (("right", "M6 4l4 4-4 4"), ("down", "M4 6l4 4 4-4")):
        path = os.path.join(folder, f"chev_{name}_{tag}.svg")
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as f:
                f.write(
                    '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">'
                    f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.8" '
                    'stroke-linecap="round" stroke-linejoin="round"/></svg>'
                )
        paths.append(path.replace("\\", "/"))
    return paths[0], paths[1]


def stylesheet(p: dict) -> str:
    """macOS Mail/Finder-like: one flat content surface, a quiet grey source
    list, hairline separators, compact rows, a filled (borderless) search field."""
    line = (
        "qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 transparent, stop:0.4 transparent,"
        f" stop:0.41 {p['border']}, stop:0.59 {p['border']}, stop:0.6 transparent, stop:1 transparent)"
    )
    vline = line.replace("x2:1,y2:0", "x2:0,y2:1")
    right, down = _chevrons(p["fg2"])
    fill = p["hover"]
    return f"""
QMainWindow, QWidget#centralwidget, QWidget#widget, QWidget#verticalLayoutWidget, QWidget#fieldsArea {{
    background: {p['surf']}; color: {p['fg']};
}}
QWidget {{ font-size: 12.5px; }}

/* menu bar + menus */
QMenuBar {{ background: {p['surf']}; color: {p['fg2']}; border: 0; border-bottom: 1px solid {p['border']}; padding: 1px 6px; }}
QMenuBar::item {{ background: transparent; padding: 4px 9px; border-radius: 5px; }}
QMenuBar::item:selected {{ background: {fill}; color: {p['fg']}; }}
QMenu {{ background: {p['surf']}; color: {p['fg']}; border: 1px solid {p['border']}; border-radius: 9px; padding: 5px; }}
QMenu::item {{ padding: 4px 20px 4px 22px; border-radius: 5px; }}
QMenu::item:selected {{ background: {p['acc']}; color: {p['ink']}; }}
QMenu::item:disabled {{ color: {p['fg2']}; }}
QMenu::separator {{ height: 1px; background: {p['border']}; margin: 4px 6px; }}

/* sidebar: grey source list, compact rows, pill selection */
QDockWidget#Sidebar > QWidget {{ background: {p['side']}; border: 0; }}
QDockWidget#Sidebar QTreeView {{
    background: {p['side']}; border: 0; outline: 0; color: {p['fg']}; padding: 2px 6px;
    show-decoration-selected: 0;
}}
QDockWidget#Sidebar QTreeView::item {{ padding: 3px 4px; border-radius: 6px; min-height: 20px; }}
QDockWidget#Sidebar QTreeView::item:hover {{ background: {p['soft'] if p['dark'] else 'rgba(0,0,0,0.05)'}; }}
QDockWidget#Sidebar QTreeView::item:selected {{ background: {p['soft']}; color: {p['fg']}; }}
QDockWidget#Sidebar QTreeView::branch {{ background: transparent; border: 0; image: none; }}
QDockWidget#Sidebar QTreeView::branch:has-children:closed {{ image: url("{right}"); }}
QDockWidget#Sidebar QTreeView::branch:has-children:open {{ image: url("{down}"); }}
QDockWidget#Sidebar QLineEdit {{ background: {'rgba(255,255,255,0.06)' if p['dark'] else 'rgba(0,0,0,0.05)'}; border: 0; }}

/* search fields: filled, borderless, focus ring only when active */
QLineEdit {{
    background: {fill}; color: {p['fg']}; border: 1px solid transparent; border-radius: 7px;
    padding: 3px 8px; min-height: 18px; selection-background-color: {p['acc']}; selection-color: {p['ink']};
}}
QLineEdit:focus {{ border: 1px solid {p['acc']}; background: {p['input']}; }}
QComboBox#searchEdit {{
    background: {fill}; color: {p['fg']}; border: 1px solid transparent; border-radius: 7px;
    padding: 3px 8px; min-height: 20px;
}}
QComboBox#searchEdit:focus, QComboBox#searchEdit:on {{ border: 1px solid {p['acc']}; background: {p['input']}; }}
QComboBox#searchEdit QLineEdit {{ border: 0; padding: 0; background: transparent; }}
QComboBox#searchEdit::drop-down {{ border: 0; width: 20px; }}
QComboBox QAbstractItemView {{
    background: {p['surf']}; color: {p['fg']}; border: 1px solid {p['border']}; border-radius: 8px;
    selection-background-color: {p['acc']}; selection-color: {p['ink']}; outline: 0; padding: 4px;
}}

QToolButton {{ background: transparent; border: 0; border-radius: 6px; padding: 3px; color: {p['fg2']}; }}
QToolButton:hover {{ background: {fill}; color: {p['fg']}; }}
QToolButton:checked, QToolButton:pressed {{ background: {p['soft']}; color: {p['fg']}; }}
/* sidebar: Browse | Tags segmented switch */
QWidget#lumenSideContainer {{ background: {p['side']}; }}
QWidget#lumenSeg {{ background: {'rgba(255,255,255,0.07)' if p['dark'] else 'rgba(0,0,0,0.06)'}; border-radius: 8px; }}
QToolButton#lumenSegButton {{
    border: 1px solid transparent; border-radius: 6px; padding: 3px 0; color: {p['fg2']}; font-weight: 600; background: transparent;
}}
QToolButton#lumenSegButton:hover {{ color: {p['fg']}; background: transparent; }}
QToolButton#lumenSegButton:checked {{ background: {p['surf'] if not p['dark'] else 'rgba(255,255,255,0.14)'}; color: {p['fg']}; border: 1px solid {p['border']}; }}
QPushButton {{
    background: {p['surf']}; color: {p['fg']}; border: 1px solid {p['border']}; border-radius: 6px; padding: 3px 10px;
}}
QPushButton:hover {{ background: {fill}; }}

/* table: flush with the window, zebra stripes, no grid */
QTableView#tableView {{
    background: {p['surf']}; alternate-background-color: {'rgba(255,255,255,0.025)' if p['dark'] else 'rgba(0,0,0,0.022)'};
    color: {p['fg']}; border: 0; gridline-color: transparent; outline: 0;
    selection-background-color: {p['soft']}; selection-color: {p['fg']};
}}
QTableView#tableView::item {{ padding: 0 6px; border: 0; }}
QTableView#tableView::item:selected, QTableView#tableView::item:selected:!active {{ background: {p['soft']}; color: {p['fg']}; }}
QHeaderView {{ background: {p['surf']}; border: 0; }}
QHeaderView::section {{
    background: {p['surf']}; color: {p['fg2']}; border: 0; border-bottom: 1px solid {p['border']};
    border-right: 1px solid {p['border']}; padding: 3px 6px; font-size: 11.5px; font-weight: 600;
}}
QHeaderView::section:last {{ border-right: 0; }}
QHeaderView::section:hover {{ color: {p['fg']}; }}
QTableCornerButton::section {{ background: {p['surf']}; border: 0; }}

/* panes: 1px hairlines with a wider grab area */
QSplitter::handle {{ image: none; }}
QSplitter::handle:horizontal {{ width: 5px; background: {line}; }}
QSplitter::handle:vertical {{ height: 5px; background: {vline}; }}
QMainWindow::separator {{ width: 1px; height: 1px; background: {p['border']}; }}

/* overlay-style scrollbars */
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 2px; }}
QScrollBar::handle {{ background: {'rgba(255,255,255,0.22)' if p['dark'] else 'rgba(0,0,0,0.22)'}; border-radius: 3px; min-height: 28px; min-width: 28px; }}
QScrollBar::handle:hover {{ background: {'rgba(255,255,255,0.4)' if p['dark'] else 'rgba(0,0,0,0.4)'}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QToolTip {{ background: {p['surf']}; color: {p['fg']}; border: 1px solid {p['border']}; border-radius: 6px; padding: 3px 7px; }}
"""


# The rules live in the app's stylesheet (style_did_init), not on the Browse window itself: a stylesheet set on a
# window that holds a web view made the note editor show a black box for ~3 frames while its page loaded (both Anki
# versions; never without one). They match only a Browse window that wears Lumen's look (the property below, set
# before Qt first styles it), so turning "Restyle the Browse window" off takes effect when you reopen it, and a new
# theme or light/dark mode restyles an open one with the rest of the app.
SKIN_PROP = "lumenSkin"
_SCOPE = f'Browser[{SKIN_PROP}="on"]'


def scoped(qss: str) -> str:
    """The Browse stylesheet as app-wide rules for a Browse window that wears Lumen's look (its QMainWindow rules
    are the window's own; tooltips are windows of their own that popups.py already styles)."""
    out = []
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", qss, flags=re.S)):
        sels = []
        for s in (x.strip() for x in m.group(1).split(",")):
            if not s or s.startswith("QToolTip"):
                continue
            sels.append(_SCOPE + s[len("QMainWindow"):] if s.startswith("QMainWindow") else f"{_SCOPE} {s}")
        if sels:
            out.append(", ".join(sels) + " { " + m.group(2).strip() + " }")
    return "\n".join(out)


def on_style(buf: str) -> str:
    try:
        return buf + "\n" + scoped(stylesheet(palette()))
    except Exception:  # noqa: BLE001  (early or late in Anki's life: Browse looks like Anki's own then)
        return buf


def _wear(browser) -> None:
    """Lumen's look on this Browse window or not, by the settings now. Set as Anki builds the window
    (browser_menus_did_init: before the note editor exists); the parts Qt has already styled (the table, the search
    box) are styled again."""
    from aqt.qt import QWidget, Qt

    c = conf()
    want = "on" if c.get("restyle_ui", True) and c.get("restyle_browser", True) else ""
    if (browser.property(SKIN_PROP) or "") == want:
        return
    browser.setProperty(SKIN_PROP, want)
    st = browser.style()
    for w in [browser] + browser.findChildren(QWidget):
        if w.testAttribute(Qt.WidgetAttribute.WA_WState_Polished):
            st.unpolish(w)
            st.polish(w)


def editor_css(p: dict) -> str:
    """Point the note editor's own colour variables at the theme, so its
    toolbar, field boxes and tag editor match the window around it."""
    v = {
        "--canvas": p["bg"], "--canvas-elevated": p["surf"], "--canvas-inset": p["input"],
        "--canvas-overlay": p["surf"], "--canvas-glass": p["surf"], "--fg": p["fg"], "--fg-subtle": p["fg2"],
        "--border": p["border"], "--border-subtle": p["border"], "--border-focus": p["acc"],
        "--button-bg": p["surf"], "--button-gradient-start": p["surf"], "--button-gradient-end": p["surf"],
        "--button-hover-border": p["fg2"], "--border-radius": "8px", "--border-radius-medium": "12px",
    }
    decl = "".join(f"{k}:{val} !important;" for k, val in v.items())
    extra = (
        # a cleaner toolbar strip and roomier, softer field boxes
        f".editor-toolbar{{padding:8px 12px 6px !important;background:{p['bg']} !important;border-bottom:1px solid {p['border']};}}"
        ".editor-toolbar .button-toolbar{gap:6px;}"
        ".fields{gap:10px !important;padding:4px 2px;}"
        ".field-container{border-radius:12px !important;}"
        ".tag-editor{border-radius:12px !important;}"
    )
    return f"<style>:root,:root.night-mode,body,body.nightMode{{{decl}}} body{{background:{p['bg']} !important;}}{extra}</style>"


def _views(browser):
    yield browser
    if getattr(browser, "editor", None) is not None:
        yield browser.editor


def apply(browser) -> None:
    _wear(browser)
    if not conf().get("restyle_ui", True) or not conf().get("restyle_browser", True):
        return
    p = palette()
    from aqt.qt import QSize, QTreeView

    side = getattr(browser, "sidebar", None) or browser.findChild(QTreeView)
    if side is not None:
        # Anki styles the sidebar tree directly, which outranks the window's
        # stylesheet, so the background goes on the tree itself, after Anki's.
        side.setStyleSheet(
            f"QTreeView {{ padding: 3px; padding-right: 0; border: 0; background: {p['side']}; }}"
            + f"\nQTreeView::item:selected {{ background: {p['soft']}; color: {p['fg']}; }}"
        )
        side.setIndentation(16)
        side.setIconSize(QSize(16, 16))
        side.setAnimated(True)  # folders open and close smoothly
    tv = getattr(browser.form, "tableView", None)
    if tv is not None:
        tv.setShowGrid(False)
        tv.setAlternatingRowColors(True)
        tv.verticalHeader().setDefaultSectionSize(24)
        tv.horizontalHeader().setHighlightSections(False)
    lay = getattr(browser.form, "gridLayout", None)
    if lay is not None:
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setHorizontalSpacing(8)
    from . import tag_pane

    tag_pane.attach(browser)
    if getattr(browser, "editor", None) is not None and browser.editor.web is not None:
        # Live update for an already-open editor (new pages get it via the hook).
        css = editor_css(p).replace("`", "")
        browser.editor.web.eval(
            "(function(){var s=document.getElementById('lumen-editor-vars');"
            "if(!s){s=document.createElement('div');s.id='lumen-editor-vars';document.head.appendChild(s);}"
            f"s.innerHTML=`{css}`;}})();"
        )


def on_will_set_content(web_content, context) -> None:
    if type(context).__name__ != "Editor":
        return
    if not conf().get("restyle_ui", True) or not conf().get("restyle_browser", True):
        return
    web_content.head += f'<div id="lumen-editor-vars">{editor_css(palette())}</div>'


def add_window_css(p: dict) -> str:
    return f"""
QDialog {{ background: {p['bg']}; }}
QWidget#centralwidget {{ background: {p['bg']}; }}
QLabel {{ color: {p['fg2']}; font-size: 12px; font-weight: 600; }}
QPushButton {{
    background: {p['surf']}; color: {p['fg']}; border: 1px solid {p['border']}; border-radius: 8px;
    padding: 5px 14px; min-height: 20px; font-weight: 500;
}}
QPushButton:hover {{ background: {p['hover']}; }}
QPushButton:pressed {{ background: {p['soft']}; }}
QPushButton:disabled {{ color: {p['fg2']}; }}
QWidget#modelArea QPushButton, QWidget#deckArea QPushButton {{ text-align: left; padding-left: 12px; font-weight: 600; }}
QPushButton#lumenAddPrimary {{ background: {p['acc']}; color: {p['ink']}; border: 0; font-weight: 700; padding: 6px 26px; }}
QPushButton#lumenAddPrimary:hover {{ background: {p['acc']}; }}
QToolTip {{ background: {p['surf']}; color: {p['fg']}; border: 1px solid {p['border']}; border-radius: 6px; padding: 3px 7px; }}
"""


def style_add_window(addcards) -> None:
    """The Add window: same palette, rounded pickers, a clear primary Add button."""
    if not conf().get("restyle_ui", True) or not conf().get("restyle_browser", True):
        return
    p = palette()
    addcards.setStyleSheet(add_window_css(p))
    f = addcards.form
    for name in ("verticalLayout_3",):
        lay = getattr(f, name, None)
        if lay is not None:
            lay.setContentsMargins(14, 12, 14, 12)
            lay.setSpacing(10)
    if getattr(f, "horizontalLayout", None) is not None:
        f.horizontalLayout.setSpacing(12)
    add_btn = getattr(addcards, "addButton", None)
    if add_btn is None and getattr(f, "buttonBox", None) is not None:
        from aqt.utils import tr

        for b in f.buttonBox.buttons():
            if b.text().replace("&", "") == tr.actions_add().replace("&", ""):
                add_btn = b
    if add_btn is not None:
        add_btn.setObjectName("lumenAddPrimary")
        add_btn.style().unpolish(add_btn)
        add_btn.style().polish(add_btn)


def stats_css(p: dict) -> str:
    """Anki's statistics page in Lumen's design language: frosted cards,
    clean typography, theme colours. Anki's graphs and numbers are untouched."""
    v = {
        "--canvas": p["bg"], "--canvas-elevated": p["surf"], "--canvas-inset": p["input"], "--canvas-overlay": p["surf"],
        "--fg": p["fg"], "--fg-subtle": p["fg2"], "--border": p["border"], "--border-subtle": p["border"],
        "--border-focus": p["acc"], "--button-bg": p["surf"],
    }
    decl = "".join(f"{k}:{val} !important;" for k, val in v.items())
    tint = "rgba(255,255,255,.04)" if p["dark"] else "rgba(0,0,0,.025)"
    return f"""
:root, :root.night-mode, body {{ {decl} }}
html, body {{ background: radial-gradient(1100px 600px at 10% -10%, color-mix(in srgb, {p['acc']} 10%, transparent), transparent 60%), {p['bg']} !important; }}
body {{ font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Inter", "Segoe UI Variable", "Segoe UI", system-ui, sans-serif !important;
  color: {p['fg']} !important; -webkit-font-smoothing: antialiased; }}
.range-box {{ position: sticky; top: 0; z-index: 10; display: flex; flex-wrap: wrap; align-items: center; gap: 10px 18px; padding: 12px 20px !important;
  background: color-mix(in srgb, {p['surf']} 78%, transparent) !important; backdrop-filter: blur(20px) saturate(180%);
  border-bottom: 1px solid {p['border']} !important; box-shadow: none !important; }}
.range-box label {{ display: inline-flex; align-items: center; gap: 5px; padding: 4px 10px; border-radius: 999px; font-size: 13px; font-weight: 500; cursor: default;
  transition: background-color 150ms ease; }}
.range-box label:hover {{ background: {tint}; }}
.range-box label:has(input:checked) {{ background: color-mix(in srgb, {p['acc']} 16%, transparent); color: {p['fg']}; font-weight: 650; }}
.range-box input[type=radio], .graph input[type=radio], input[type=checkbox] {{ accent-color: {p['acc']}; }}
#statisticsSearchText {{ border: 1px solid {p['border']} !important; border-radius: 9px !important; padding: 6px 10px !important; background: {p['input']} !important;
  color: {p['fg']} !important; outline: none; min-width: 220px; }}
#statisticsSearchText:focus {{ border-color: {p['acc']} !important; box-shadow: 0 0 0 3px color-mix(in srgb, {p['acc']} 22%, transparent); }}
.range-box-pad {{ display: none !important; }}
.graphs-container {{ gap: 16px !important; padding: 18px 20px 28px !important; }}
.graphs-container > .container {{
  background: {p['surf']} !important; border: 1px solid {p['border']} !important; border-radius: 18px !important; margin: 0 !important; max-width: none !important;
  padding: 16px 18px 12px !important; box-shadow: 0 1px 2px rgba(0,0,0,{'.3' if p['dark'] else '.04'}), 0 8px 24px rgba(0,0,0,{'.28' if p['dark'] else '.06'}) !important;
  animation: lumen-rise 480ms cubic-bezier(.2,.8,.2,1) backwards;   /* (not "both": a transform left on the card after it lands
     would hold its help window inside the card, under the window's own backdrop) */
}}
.graphs-container > .container:nth-child(2) {{ animation-delay: 40ms; }} .graphs-container > .container:nth-child(3) {{ animation-delay: 80ms; }}
.graphs-container > .container:nth-child(4) {{ animation-delay: 120ms; }} .graphs-container > .container:nth-child(n+5) {{ animation-delay: 160ms; }}
.container h1 {{ font-size: 16px !important; font-weight: 700 !important; letter-spacing: -0.012em; text-align: left !important; margin: 0 0 4px !important; color: {p['fg']}; }}
.container .subtitle {{ font-size: 12.5px !important; color: {p['fg2']} !important; text-align: left !important; margin-bottom: 8px; }}
.container .graph label {{ font-size: 12.5px; margin-right: 10px; }}
.container table {{ font-size: 12.5px; font-variant-numeric: tabular-nums; }}
.container table td {{ padding: 2px 8px !important; }}
.container .legend {{ color: {p['fg2']}; }}
.help-badge > .badge {{ opacity: .55; }}   /* the "?" button only: its help window lives in the same box */
.help-badge > .badge:is(:hover, :focus-visible) {{ opacity: 1; }}
button {{ border-radius: 7px !important; }}
::-webkit-scrollbar {{ width: 10px; height: 10px; }}
::-webkit-scrollbar-thumb {{ background: {'rgba(255,255,255,.2)' if p['dark'] else 'rgba(0,0,0,.2)'}; border-radius: 5px; border: 2px solid transparent; background-clip: padding-box; }}
@keyframes lumen-rise {{ from {{ opacity: 0; transform: translateY(8px); }} to {{ opacity: 1; transform: none; }} }}
@media (prefers-reduced-motion: reduce) {{ .graphs-container > .container {{ animation: none; }} }}
"""


def style_stats_window(dialog) -> None:
    if not conf().get("restyle_ui", True):
        return
    import json as _json

    p = palette()
    dialog.setStyleSheet(add_window_css(p).replace("lumenAddPrimary", "lumenStatsPrimary"))
    web = getattr(dialog.form, "web", None)
    if web is None:
        return
    css = stats_css(p)

    def inject(*_args) -> None:
        if getattr(dialog.form, "web", None) is None:
            return
        web.page().runJavaScript(
            "(function(c){var s=document.getElementById('lumen-stats-css');"
            "if(!s){s=document.createElement('style');s.id='lumen-stats-css';document.head.appendChild(s);}"
            "s.textContent=c;})(" + _json.dumps(css) + ")"
        )

    web.loadFinished.connect(inject)


def refresh_open_browser() -> None:
    """Re-skin an open Browse window after a theme change. Deferred one tick so
    it lands after Anki's own sidebar re-style for the same change."""
    from aqt.qt import QTimer

    QTimer.singleShot(0, _refresh_now)


def _refresh_now() -> None:
    try:
        b = aqt.dialogs._dialogs["Browser"][1]
    except Exception:
        b = None
    if b is not None:
        apply(b)


def setup() -> None:
    gui_hooks.style_did_init.append(on_style)
    gui_hooks.browser_menus_did_init.append(_wear)
    gui_hooks.browser_will_show.append(apply)
    gui_hooks.add_cards_did_init.append(style_add_window)
    gui_hooks.stats_dialog_will_show.append(style_stats_window)
    if hasattr(gui_hooks, "theme_did_change"):  # Anki's own light/dark switch
        gui_hooks.theme_did_change.append(refresh_open_browser)
    gui_hooks.webview_will_set_content.append(on_will_set_content)
