"""Runs Lumen's unit tests (no Anki needed): python3 tests/run.py"""
import os
import subprocess
import sys

here = os.path.dirname(os.path.abspath(__file__))
failed = []
for name in sorted(f for f in os.listdir(here) if f.startswith("test_") and f.endswith(".py")):
    r = subprocess.run([sys.executable, "-I", os.path.join(here, name)], capture_output=True, text=True)
    last = (r.stdout.strip().splitlines() or [""])[-1]
    ok = r.returncode == 0 and "FAIL" not in r.stdout
    print(f"{'ok  ' if ok else 'FAIL'} {name}: {last}")
    if not ok:
        failed.append(name)
        print(r.stdout[-2000:], r.stderr[-2000:], sep="\n")
sys.exit(1 if failed else 0)
