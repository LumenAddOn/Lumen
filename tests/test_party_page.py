"""The Party player's page (web/party), without Anki: python3 -I tests/test_party_page.py

Checks that the Snake arena's pressed arrow never borrows a class that places an arrow in the pad (the Down arrow's
cell is the class "down"), and runs tests/js/party_page.test.cjs through node, which plays the real page in Chromium
against a stand-in party: the pad before, during and after presses (touch, mouse, two fingers, released outside,
the page losing focus, reduced motion), and the landscape phone screens (the join card fits without scrolling, a
typed answer's field takes the width under the question, choices stay beside it, the keyboard up).
"""
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = 0
count = 0


def check(name, got, want):
    global fails, count
    count += 1
    if got != want:
        fails += 1
        print(f"FAIL {name}: got {str(got)[:600]!r}, want {str(want)[:300]!r}")


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


html, js, css = read("web/party/index.html"), read("web/party/party.js"), read("web/party/party.css")

# ---------------------------------------------------------------- 1. the pad's cells and its pressed look
pad = re.search(r'<div id="ph-pad"[^>]*>(.*?)</div>', html, re.S)
check("index.html has the steering pad", bool(pad), True)
cells = set()
for cls in re.findall(r'class="pk ([a-z ]+)"', pad.group(1) if pad else ""):
    cells.update(cls.split())
check("the pad's four arrows each have a cell class", cells, {"up", "down", "left", "right"})
for c in sorted(cells):
    rules = re.findall(r"([^{}]*\.pk\." + c + r"\b[^{}]*)\{([^}]*)\}", css)
    check(f"party.css places .pk.{c} in the pad", any("grid-column" in body and "grid-row" in body for _sel, body in rules), True)
    check(f"party.css: .pk.{c} only places the arrow (no pressed look on it)",
          [sel.strip() for sel, body in rules if re.search(r"transform|background|filter", body)], [])
    check(f"party.js never adds or removes the cell class {c!r}", re.findall(r"classList\.(?:add|remove|toggle)\(\s*\"" + c + r"\"", js), [])
check("party.js marks a pressed arrow 'held'", 'classList.add("held")' in js, True)
check("party.js lifts 'held' on pointerup and pointercancel anywhere in the window",
      all(re.search(r'window\.addEventListener\("' + t + r'", letGo', js) for t in ("pointerup", "pointercancel")), True)
check("party.css gives .pk.held the pressed look", bool(re.search(r"\.pk\.held, \.pk:active \{ transform: scale\(\.95\); background: var\(--accent-soft\); \}", css)), True)
check("party.css: reduced motion presses .pk.held without the scale",
      bool(re.search(r"prefers-reduced-motion: reduce\) \{[^@]*\.pk\.held, \.pk:active[^{]*\{ transform: none; filter: brightness\(\.92\); \}", css)), True)

# ---------------------------------------------------------------- 2. the page in a real browser
node = shutil.which("node")
if node:
    r = subprocess.run([node, os.path.join(ROOT, "tests", "js", "party_page.test.cjs")], capture_output=True, text=True, timeout=240)
    line = (r.stdout.strip().splitlines() or ["{}"])[-1]
    try:
        out = json.loads(line)
    except ValueError:
        out = {"fails": ["no JSON: " + (r.stdout + r.stderr)[-600:]]}
    if out.get("skipped"):
        print("note: party_page.test.cjs skipped (" + out["skipped"] + ")")
    else:
        check("party_page.test.cjs ran its checks", out.get("n", 0) >= 60, True)
        for f in out.get("fails", []):
            check("party page: " + f[:500], False, True)
else:
    print("note: no node here, the page itself isn't played")

# ---------------------------------------------------------------- 3. house rules
for rel in ("web/party/party.js", "web/party/party.css", "tests/js/party_page.test.cjs", "tests/test_party_page.py"):
    check(f"{rel}: no em or en dash", bool(re.search("[" + chr(0x2013) + chr(0x2014) + "]", read(rel))), False)

print(f"{count - fails}/{count} passed" + (f", {fails} FAILED" if fails else ""))
sys.exit(1 if fails else 0)
