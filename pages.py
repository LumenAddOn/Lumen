"""Anki's built-in pages in Lumen's design: Import, Deck Options, Preferences,
Stats, Card Info, Change Notetype, the note editor (Add / Edit / Browse), the
congrats page, and the older About, Empty Cards, Find Duplicates and legacy
Stats pages.

These are Anki's own web pages, so the Qt stylesheet in popups.py can't reach
them. Lumen adds its CSS to the styling Anki injects right before it reveals a
page, so each one opens already in the theme, with no flash of the old look.
Anki's colour variables are pointed at the Lumen palette for light and dark
mode alike (the page switches along with Anki), and the shared pieces get
Lumen's shapes: cards, section titles, buttons, fields, switches, menus and the
frosted top bar. Card previews are never touched; they show your note type's
own styling.
"""

from __future__ import annotations

import weakref

from aqt import gui_hooks

from .util import conf

FONT = '-apple-system, BlinkMacSystemFont, "SF Pro Text", "Inter", "Segoe UI Variable", "Segoe UI", system-ui, sans-serif'
_LEGACY = ("EmptyCardsDialog", "FindDuplicatesDialog", "DeckStats")   # older stdHtml pages in dialogs
_views: "weakref.WeakSet" = weakref.WeakSet()   # legacy pages we styled, for live theme changes


def _on() -> bool:
    return bool(conf().get("restyle_ui", True))


def _rgb(color: str) -> str:
    h = color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return f"{int(h[0:2], 16)}, {int(h[2:4], 16)}, {int(h[4:6], 16)}"


def _vars(p: dict) -> str:
    acc, fg, bg = p["acc"], p["fg"], p["bg"]
    shade = "#000" if not p["dark"] else "#fff"
    return f"""
  --fg: {fg}; --fg-subtle: {p['fg2']}; --fg-disabled: color-mix(in srgb, {p['fg2']} 70%, {bg}); --fg-faint: color-mix(in srgb, {p['fg2']} 55%, {bg}); --fg-link: {acc};
  --canvas: {bg}; --canvas-elevated: {p['surf']}; --canvas-inset: {p['input']}; --canvas-overlay: {p['surf']}; --canvas-code: {p['input']};
  --canvas-glass: color-mix(in srgb, {p['surf']} 72%, transparent);
  --border: {p['border']}; --border-subtle: {p['border']}; --border-strong: color-mix(in srgb, {fg} 30%, {bg}); --border-focus: {acc};
  --button-bg: {p['surf']}; --button-gradient-start: {p['hover']}; --button-gradient-end: {p['hover']};
  --button-hover-border: color-mix(in srgb, {fg} 18%, {p['border']}); --button-disabled: color-mix(in srgb, {fg} 6%, transparent);
  --button-primary-bg: {acc}; --button-primary-gradient-start: {acc}; --button-primary-gradient-end: {acc};
  --button-primary-disabled: color-mix(in srgb, {acc} 45%, {bg});
  --scrollbar-bg: color-mix(in srgb, {fg} 20%, transparent); --scrollbar-bg-hover: color-mix(in srgb, {fg} 30%, transparent);
  --scrollbar-bg-active: color-mix(in srgb, {fg} 38%, transparent);
  --shadow: {p['border']}; --shadow-subtle: {p['border']}; --shadow-inset: {p['border']}; --shadow-focus: {acc};
  --highlight-bg: {p['soft']}; --highlight-fg: {fg}; --selected-bg: {p['soft']}; --selected-fg: {fg};
  --border-radius: 8px; --border-radius-medium: 16px; --border-radius-large: 20px;
  --l-acc: {acc}; --l-ink: {p['ink']}; --l-hover: {p['hover']}; --l-soft: {p['soft']};
  --l-acc-press: color-mix(in srgb, {acc} 86%, {shade});
  --l-lift: {"0 1px 2px rgba(0,0,0,.35), 0 8px 24px rgba(0,0,0,.28)" if p["dark"] else "0 1px 2px rgba(0,0,0,.04), 0 6px 20px rgba(0,0,0,.05)"};
  --bs-body-bg: {bg}; --bs-body-color: {fg}; --bs-emphasis-color: {fg}; --bs-heading-color: {fg};
  --bs-secondary-color: {p['fg2']}; --bs-tertiary-color: {p['fg2']}; --bs-secondary-bg: {p['hover']}; --bs-tertiary-bg: {p['hover']};
  --bs-border-color: {p['border']}; --bs-border-color-translucent: {p['border']};
  --bs-primary: {acc}; --bs-primary-rgb: {_rgb(acc)}; --bs-link-color: {acc}; --bs-link-color-rgb: {_rgb(acc)};
  --bs-link-hover-color: {acc}; --bs-link-hover-color-rgb: {_rgb(acc)};
  --bs-focus-ring-color: color-mix(in srgb, {acc} 28%, transparent);
  --bs-border-radius: 8px; --bs-border-radius-sm: 6px; --bs-border-radius-lg: 12px; --bs-border-radius-xl: 16px;
  --bs-body-font-family: {FONT}; --bs-font-sans-serif: {FONT};"""


# Shapes and type: everything reads the variables above, so one block serves every theme.
BASE = """
:root:root, :root:root body { font-family: var(--bs-font-sans-serif); }
:root:root body { background: var(--canvas); color: var(--fg); -webkit-font-smoothing: antialiased; }
:root:root :is(button, input, select, textarea) { font-family: inherit; }
:root:root ::selection { background: color-mix(in srgb, var(--l-acc) 28%, transparent); }
:root:root a { color: var(--fg-link); }
:root:root :is(input[type=checkbox], input[type=radio], progress) { accent-color: var(--l-acc); }

/* section titles: one clean size, Lumen's weight and tracking */
:root:root h1 { font-size: 1.15rem; font-weight: 700; letter-spacing: -0.015em; line-height: 1.25; border-bottom: 0; padding-bottom: 0; margin-bottom: .6rem; }
:root:root :is(h2, h3) { font-weight: 650; letter-spacing: -0.01em; }

/* selects: a plain chevron, no divider */
:root:root .chevron { border-left: 0; border-right: 0; }

/* cards */
:root:root :is(.container.light, .container.dark) { border-radius: 16px; border: 1px solid var(--border-subtle); box-shadow: var(--l-lift); }
/* the "?" beside a section title: only its button is dimmed. Anki builds that section's help window
   inside the same .help-badge box, so dimming (or colouring) the box itself would make the window
   see-through and trap it under its own dark backdrop: the page looks frozen. */
:root:root .help-badge > .badge { color: var(--fg-subtle); opacity: .55; transition: opacity .15s ease, color .15s ease; }
:root:root .help-badge > .badge:is(:hover, :focus-visible) { color: var(--l-acc); opacity: 1; }

/* buttons */
:root:root .btn { --bs-btn-border-radius: 8px; --bs-btn-font-weight: 600; }
:root:root .btn-primary {
  --bs-btn-bg: var(--l-acc); --bs-btn-border-color: var(--l-acc); --bs-btn-color: var(--l-ink);
  --bs-btn-hover-bg: var(--l-acc-press); --bs-btn-hover-border-color: var(--l-acc-press); --bs-btn-hover-color: var(--l-ink);
  --bs-btn-active-bg: var(--l-acc-press); --bs-btn-active-border-color: var(--l-acc-press); --bs-btn-active-color: var(--l-ink);
  --bs-btn-disabled-bg: var(--button-primary-disabled); --bs-btn-disabled-border-color: var(--button-primary-disabled); --bs-btn-disabled-color: var(--l-ink);
  --bs-btn-focus-shadow-rgb: var(--bs-primary-rgb);
  background: var(--l-acc); border-color: var(--l-acc); color: var(--l-ink);
}
:root:root .btn-primary:hover { background: var(--l-acc-press); border-color: var(--l-acc-press); }
:root:root button:not(.btn, .btn-close):active { box-shadow: none; filter: brightness(.96); }

/* fields */
:root:root :is(.form-control, .form-select) { background-color: var(--canvas-inset); border-color: var(--border); border-radius: 8px; color: var(--fg); }
:root:root :is(input[type=text], input[type=number], input[type=date], input[type=search], input:not([type]), textarea, select, .form-control, .form-select):focus {
  outline: none; border-color: var(--border-focus); box-shadow: 0 0 0 3px color-mix(in srgb, var(--border-focus) 22%, transparent); }

/* switches, checkboxes and radios in the accent */
:root:root .form-check-input { background-color: var(--canvas-inset); border-color: color-mix(in srgb, var(--fg) 24%, transparent); }
:root:root .form-check-input:checked { background-color: var(--l-acc); border-color: var(--l-acc); }
:root:root .form-check-input:focus { border-color: var(--l-acc); box-shadow: 0 0 0 3px color-mix(in srgb, var(--l-acc) 22%, transparent); }

/* the top bar (file name and Import, preset and Save): a frosted strip that content scrolls under */
:root:root .sticky-container { --sticky-bg: color-mix(in srgb, var(--canvas) 80%, transparent); --sticky-border: var(--border);
  backdrop-filter: blur(20px) saturate(180%); -webkit-backdrop-filter: blur(20px) saturate(180%); }

/* menus, pop-overs, help and tooltips */
:root:root .popover { border-radius: 12px; border: 1px solid var(--border); padding: 5px;
  box-shadow: 0 2px 6px rgba(0,0,0,.06), 0 12px 32px rgba(0,0,0,.14); }
:root:root .popover button { border-radius: 6px; }
:root:root .dropdown-menu { --bs-dropdown-bg: var(--canvas-elevated); --bs-dropdown-border-color: var(--border); --bs-dropdown-border-radius: 12px;
  --bs-dropdown-link-color: var(--fg); --bs-dropdown-link-hover-bg: var(--l-soft); --bs-dropdown-link-active-bg: var(--l-acc); --bs-dropdown-link-active-color: var(--l-ink);
  padding: 5px; box-shadow: 0 2px 6px rgba(0,0,0,.06), 0 12px 32px rgba(0,0,0,.14); }
:root:root .dropdown-item { border-radius: 6px; }
:root:root .modal-content { border-radius: 18px; border: 1px solid var(--border); box-shadow: 0 30px 80px rgba(0,0,0,.25); }
:root:root .tooltip { --bs-tooltip-bg: var(--fg); --bs-tooltip-color: var(--canvas); --bs-tooltip-border-radius: 8px; --bs-tooltip-font-size: 12.5px; }

/* tables (the import preview, card info) */
:root:root table th { font-weight: 650; }
:root:root .table th { background: var(--l-hover); }

/* the import spinner, in the accent */
:root:root .spinner div { border-width: 5px; border-color: var(--l-acc) transparent transparent transparent; }

/* the note editor (Add, Edit, Browse): softer field boxes and a clean toolbar */
:root:root .editor-toolbar { background: var(--canvas); border-bottom: 1px solid var(--border); }
:root:root .field-container { border-radius: 12px; }
:root:root .tag-editor { border-radius: 12px; }

/* slim scrollbars */
:root:root body:not(.isMac)::-webkit-scrollbar, :root:root body:not(.isMac) *::-webkit-scrollbar { width: 10px; height: 10px; background: transparent; }
:root:root body:not(.isMac)::-webkit-scrollbar-thumb, :root:root body:not(.isMac) *::-webkit-scrollbar-thumb {
  background: var(--scrollbar-bg); border-radius: 10px; border: 2px solid transparent; background-clip: padding-box; }
:root:root body:not(.isMac)::-webkit-scrollbar-thumb:hover, :root:root body:not(.isMac) *::-webkit-scrollbar-thumb:hover { background: var(--scrollbar-bg-hover); background-clip: padding-box; }
@media (prefers-reduced-transparency: reduce) { :root:root .sticky-container { --sticky-bg: var(--canvas); backdrop-filter: none; -webkit-backdrop-filter: none; } }
@media (prefers-contrast: more) { :root:root, :root:root.night-mode { --border: color-mix(in srgb, var(--fg) 45%, var(--canvas)); --border-subtle: var(--border); --fg-subtle: color-mix(in srgb, var(--fg) 80%, var(--canvas)); } }
"""


def css() -> str:
    """Both palettes: Anki's night-mode class (or the legacy body class) picks one."""
    from .browser_skin import palette

    light, dark = palette(False), palette(True)
    out = (":root:root {" + _vars(light) + "}\n"
           ":root:root.night-mode, :root:root:has(> body.nightMode) {" + _vars(dark) + "}\n" + BASE)
    return out.replace("`", "")   # Anki injects this inside a JS template string


def _is_builtin_page(web) -> bool:
    """Anki's own (SvelteKit/TS) pages, not stdHtml pages like Lumen's home or the reviewer."""
    try:
        return "legacyPageData" not in web.url().toString()
    except Exception:
        return False


# ------------------------------------------------------------------ hooking Anki's own styling
def _patch() -> None:
    from aqt.webview import AnkiWebView

    if getattr(AnkiWebView, "_lumen_pages", False):
        return
    AnkiWebView._lumen_pages = True
    orig_css = AnkiWebView.standard_css

    def wrap(orig):
        def styled_then_show(self, *a, **k):
            self._lumen_dyn = True
            try:
                return orig(self, *a, **k)
            finally:
                self._lumen_dyn = False
        return styled_then_show

    # the method that styles a built-in page and reveals it (renamed across Anki versions)
    for name in ("add_dynamic_styling_and_props_then_show", "inject_dynamic_style_and_show"):
        if hasattr(AnkiWebView, name):
            setattr(AnkiWebView, name, wrap(getattr(AnkiWebView, name)))

    def standard_css(self, *a, **k):
        out = orig_css(self, *a, **k)
        if getattr(self, "_lumen_dyn", False) and _on() and _is_builtin_page(self):
            try:
                out += css()
            except Exception:
                pass
        return out

    AnkiWebView.standard_css = standard_css


def _on_will_set_content(web_content, context) -> None:
    """The older stdHtml pages that open in their own dialog."""
    if not _on():
        return
    name = type(context).__name__ if context is not None else ""
    about = context is None and "anki-logo" in (web_content.body or "")
    if name not in _LEGACY and not about:
        return
    try:
        web_content.head += f'<style id="lumen-pages">{css()}</style>'
    except Exception:
        return
    web = getattr(context, "form", None)
    for attr in ("webview", "webView", "web"):
        view = getattr(web, attr, None) if web is not None else None
        if view is not None:
            _views.add(view)


def refresh() -> None:
    """After a Lumen theme change: restyle Anki pages that are already open."""
    if not _on():
        return
    try:
        from aqt.qt import QApplication
        from aqt.webview import AnkiWebView
    except Exception:
        return
    sheet = css()
    js = ("(function(){var s=document.getElementById('lumen-pages');"
          "if(!s){s=document.createElement('style');s.id='lumen-pages';document.head.appendChild(s);}"
          f"s.textContent=`{sheet}`;}})();")
    for w in QApplication.allWidgets():
        if not isinstance(w, AnkiWebView):
            continue
        if (getattr(w, "_uses_dynamic_styling", False) and _is_builtin_page(w)) or w in _views:
            try:
                w.eval(js)
            except Exception:
                pass


def setup() -> None:
    _patch()
    gui_hooks.webview_will_set_content.append(_on_will_set_content)
