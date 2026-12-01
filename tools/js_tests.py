"""Run the page tests in tests/js with node, as CI's "JavaScript tests" step does:

    python3 tools/js_tests.py

Each test prints one JSON line last. It passes when that line says {"ok": true, ...}, or has an empty "fails" list
and no "ok", or says {"skipped": why} (the browser tests skip without Playwright, as on GitHub's runner;
tests/test_onboard_flow.py runs that one with its inputs when Playwright is there). A test that exits with an
error, prints no JSON line or reports a failure fails the run.
"""

from __future__ import annotations

import glob
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def verdict(code: int, stdout: str) -> tuple:
    """(passed, what to show) for one test's exit code and output."""
    last = (stdout.strip().splitlines() or [""])[-1]
    try:
        r = json.loads(last)
    except ValueError:
        r = None
    if code != 0 or not isinstance(r, dict):
        return False, f"exit {code}" if code else "no JSON line at the end"
    if r.get("skipped"):
        return True, f"skipped: {r['skipped']}"
    if r.get("ok") is True or ("ok" not in r and r.get("fails") == []):
        return True, ""
    return False, json.dumps(r.get("fails", r))[:2000]


def main() -> int:
    bad = 0
    for f in sorted(glob.glob(os.path.join(ROOT, "tests", "js", "*.test.*"))):
        name = os.path.relpath(f, ROOT).replace(os.sep, "/")
        try:
            p = subprocess.run(["node", f], capture_output=True, text=True, timeout=600, cwd=ROOT)
            ok, why = verdict(p.returncode, p.stdout)
        except subprocess.TimeoutExpired:
            p, ok, why = None, False, "timed out"
        print(("ok   " if ok else "FAIL ") + name + (f" ({why})" if ok and why else ""))
        if not ok:
            bad += 1
            print("  " + why)
            if p is not None:
                print((p.stdout[-1500:] + p.stderr[-1500:]).rstrip())
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
