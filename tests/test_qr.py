"""Lumen's QR encoder (qr.py), without Anki: python3 -I tests/test_qr.py

Checked against known matrices in tests/data/qr_vectors.json, which were made during development
with Project Nayuki's QR Code generator (MIT License) as an oracle; Lumen doesn't include it. When
that generator (qrcodegen.py) or OpenCV is on hand, set LUMEN_QR_ORACLE to the folder holding them
and this also compares random texts live and decodes the drawn symbol.
"""
import importlib.util
import json
import os
import random
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("qr", os.path.join(ROOT, "qr.py"))
qr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qr)

fails = 0
count = 0


def check(name, got, want):
    global fails, count
    count += 1
    if got != want:
        fails += 1
        print(f"FAIL {name}: got {str(got)[:200]!r}, want {str(want)[:200]!r}")


def rows_hex(m):
    n = len(m)
    return [format(int("".join("1" if v else "0" for v in row), 2), "x").zfill((n + 3) // 4) for row in m]


data = json.load(open(os.path.join(ROOT, "tests", "data", "qr_vectors.json"), encoding="utf-8"))

# ---------------------------------------------------------------- known vectors: 30 texts, versions 1 to 6
versions = set()
for v in data["auto"]:
    m = qr.matrix(v["text"])
    versions.add(v["version"])
    check(f"size {v['text'][:20]!r}", len(m), v["size"])
    check(f"matrix {v['text'][:20]!r} (v{v['version']} mask {v['mask']})", rows_hex(m), v["rows"])
    check(f"version {v['text'][:20]!r}", qr.version_for(v["text"]), v["version"])
check("vectors cover versions 1 to 6", versions, {1, 2, 3, 4, 5, 6})

# every mask, forced
masks = set()
for v in data["masks"]:
    masks.add(v["mask"])
    check(f"mask {v['mask']} {v['text'][:16]!r}", rows_hex(qr.matrix(v["text"], mask=v["mask"])), v["rows"])
check("all 8 masks", masks, set(range(8)))

# ---------------------------------------------------------------- limits
check("106 bytes fit (version 6)", qr.version_for("x" * 106), 6)
try:
    qr.matrix("x" * 107)
    check("107 bytes refused", "no error", "TooLong")
except qr.TooLong:
    check("107 bytes refused", True, True)
check("TooLong is a ValueError", issubclass(qr.TooLong, ValueError), True)
longest = "http://192.168.100.200:28489/#k=" + "A" * 22
check("the longest Lumen link fits", qr.version_for(longest) <= 6, True)
try:
    qr.matrix("x", mask=8)
    check("bad mask refused", "no error", "ValueError")
except ValueError:
    check("bad mask refused", True, True)
check("bytes and str agree", qr.matrix(b"lumen"), qr.matrix("lumen"))

# ---------------------------------------------------------------- the SVG
m = qr.matrix(longest)
n = len(m)
s = qr.svg(longest, module=6, quiet=4)
size = (n + 8) * 6
check("svg viewBox has the quiet zone", f'viewBox="0 0 {size} {size}"' in s, True)
check("svg white plate", '<rect width="%d" height="%d" fill="#fff"/>' % (size, size) in s, True)
coords = [(int(x), int(y)) for x, y in re.findall(r"M(\d+) (\d+)h", s)]
check("no dark module in the quiet zone", all(24 <= x < 24 + n * 6 and 24 <= y < 24 + n * 6 for x, y in coords), True)
# redraw the matrix from the path and compare
redrawn = [[False] * n for _ in range(n)]
for x, y, w in re.findall(r"M(\d+) (\d+)h(\d+)v", s):
    r, c0 = (int(y) - 24) // 6, (int(x) - 24) // 6
    for c in range(c0, c0 + int(w) // 6):
        redrawn[r][c] = True
check("svg path draws the matrix", redrawn, m)
check("svg label escaped", '"&lt;x&gt;"' in qr.svg("a", label="<x>"), True)
check("svg is one path", s.count("<path"), 1)

# ---------------------------------------------------------------- live oracle and decoding (optional)
oracle_dir = os.environ.get("LUMEN_QR_ORACLE", "")
if oracle_dir and os.path.isdir(oracle_dir):
    sys.path.insert(0, oracle_dir)
try:
    import qrcodegen as Q  # noqa: E402
except ImportError:
    Q = None
if Q is not None:
    rnd = random.Random(7)
    for i in range(120):
        t = "".join(rnd.choice("abcXYZ019:/#=-_. é") for _ in range(rnd.randint(0, 50)))
        if len(t.encode()) > 106:
            continue
        c = Q.QrCode.encode_segments([Q.QrSegment.make_bytes(t.encode())], Q.QrCode.Ecc.MEDIUM, 1, 6, -1, False)
        want = [[c.get_module(x, y) for x in range(c.get_size())] for y in range(c.get_size())]
        check(f"live oracle {i}", qr.matrix(t), want)
else:
    print("note: qrcodegen not available, live oracle comparison skipped (set LUMEN_QR_ORACLE)")
try:
    import cv2  # noqa: E402
    import numpy as np  # noqa: E402
except ImportError:
    cv2 = None
if cv2 is not None:
    det = cv2.QRCodeDetector()
    for t in ["http://192.168.1.23:28480/#k=AbCdEfGhIjKlMnOpQrStUv", longest, "lumen", "x" * 100]:
        mm = qr.matrix(t)
        k, q = 8, 4
        img = np.full(((len(mm) + 2 * q) * k,) * 2, 255, dtype=np.uint8)
        for r, row in enumerate(mm):
            for c, v in enumerate(row):
                if v:
                    img[(r + q) * k:(r + q + 1) * k, (c + q) * k:(c + q + 1) * k] = 0
        got, _pts, _ = det.detectAndDecode(img)
        check(f"OpenCV decodes {t[:24]!r}", got, t)
else:
    print("note: OpenCV not available, decode check skipped (set LUMEN_QR_ORACLE)")

# ---------------------------------------------------------------- house rules
src = open(os.path.join(ROOT, "qr.py"), encoding="utf-8").read()
check("future annotations", "from __future__ import annotations" in src, True)
check("no em or en dashes", (chr(0x2014) in src, chr(0x2013) in src), (False, False))
check("no imports beyond the standard library", sorted(set(re.findall(r"^\s*(?:from|import) (\w+)", src, re.M))), ["__future__", "html"])

print(f"{count - fails}/{count} checks passed" + (f", {fails} FAIL" if fails else ""))
sys.exit(1 if fails else 0)
