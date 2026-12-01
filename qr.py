"""A small QR code encoder for the Phone remote's pairing link. No dependencies.

Written for Lumen from the QR code standard (ISO/IEC 18004). It covers only what Lumen needs:
byte mode, error correction level M, versions 1 to 6 (up to 106 bytes; the longest pairing
link is about 55). Versions 7 and up need version information blocks, so they are refused.

    qr.matrix(text) -> list of rows, True = dark module
    qr.svg(text, module=6, quiet=4) -> an <svg> string (dark modules on a white plate)

During development the matrices were compared with Project Nayuki's QR Code generator
(MIT License), which Lumen doesn't include: tests/test_qr.py.
"""

from __future__ import annotations

MAX_VERSION = 6

# Error correction level M, versions 1 to 6: (total codewords, EC codewords per block, number of blocks)
_M_TABLE = {
    1: (26, 10, 1),
    2: (44, 16, 1),
    3: (70, 26, 1),
    4: (100, 18, 2),
    5: (134, 24, 2),
    6: (172, 16, 4),
}
# centre coordinates of alignment patterns (versions 2 to 6 have a single one, bottom right)
_ALIGN = {1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34]}
_EC_M_BITS = 0b00   # level M in the format information


class TooLong(ValueError):
    """The text needs QR version 7 or more."""


# ---------------------------------------------------------------- GF(256) with x^8 + x^4 + x^3 + x^2 + 1
_EXP = [0] * 512
_LOG = [0] * 256
_v = 1
for _i in range(255):
    _EXP[_i] = _v
    _LOG[_v] = _i
    _v <<= 1
    if _v & 0x100:
        _v ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _generator(degree: int) -> list:
    """Coefficients of (x - a^0)(x - a^1)...(x - a^(degree-1)), highest power first, leading 1 left out."""
    poly = [1]
    for i in range(degree):
        nxt = [0] * (len(poly) + 1)
        for j, c in enumerate(poly):
            nxt[j] ^= c
            nxt[j + 1] ^= _mul(c, _EXP[i])
        poly = nxt
    return poly[1:]


def _ec_codewords(data: list, degree: int) -> list:
    """The remainder of data(x) * x^degree divided by the generator: the error correction codewords."""
    gen = _generator(degree)
    rem = [0] * degree
    for byte in data:
        factor = byte ^ rem[0]
        rem = rem[1:] + [0]
        for k in range(degree):
            rem[k] ^= _mul(gen[k], factor)
    return rem


# ---------------------------------------------------------------- data codewords
def _data_capacity(version: int) -> int:
    total, ec, blocks = _M_TABLE[version]
    return total - ec * blocks


def _pick_version(nbytes: int) -> int:
    for v in range(1, MAX_VERSION + 1):
        # 4 bits of mode, 8 bits of length (versions 1 to 9), then the bytes
        if 12 + 8 * nbytes <= 8 * _data_capacity(v):
            return v
    raise TooLong(f"QR text too long ({nbytes} bytes; at most 106 here)")


def _data_codewords(raw: bytes, version: int) -> list:
    cap_bits = 8 * _data_capacity(version)
    bits: list = []

    def put(value: int, length: int) -> None:
        for i in range(length - 1, -1, -1):
            bits.append((value >> i) & 1)

    put(0b0100, 4)   # byte mode
    put(len(raw), 8)
    for b in raw:
        put(b, 8)
    put(0, min(4, cap_bits - len(bits)))   # terminator
    while len(bits) % 8:
        bits.append(0)
    out = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    pad = (0xEC, 0x11)
    while len(out) < cap_bits // 8:
        out.append(pad[(len(out) - len(bits) // 8) % 2])
    return out


def _interleave(data: list, version: int) -> list:
    total, ec, nblocks = _M_TABLE[version]
    ndata = total - ec * nblocks
    short_len = ndata // nblocks
    n_long = ndata % nblocks   # the last n_long blocks carry one more data codeword
    blocks, pos = [], 0
    for b in range(nblocks):
        size = short_len + (1 if b >= nblocks - n_long else 0)
        chunk = data[pos:pos + size]
        pos += size
        blocks.append((chunk, _ec_codewords(chunk, ec)))
    out = []
    for i in range(short_len + 1):
        for chunk, _ in blocks:
            if i < len(chunk):
                out.append(chunk[i])
    for i in range(ec):
        for _, eccw in blocks:
            out.append(eccw[i])
    return out


# ---------------------------------------------------------------- the symbol
class _Grid:
    def __init__(self, version: int) -> None:
        self.n = 17 + 4 * version
        self.dark = [[False] * self.n for _ in range(self.n)]
        self.fixed = [[False] * self.n for _ in range(self.n)]   # function patterns: never data, never masked

    def put(self, row: int, col: int, dark: bool) -> None:
        self.dark[row][col] = dark
        self.fixed[row][col] = True


def _finder(g: _Grid, top: int, left: int) -> None:
    # 7x7 rings plus a one-module light separator, clipped at the symbol's edge
    for dr in range(-1, 8):
        for dc in range(-1, 8):
            r, c = top + dr, left + dc
            if 0 <= r < g.n and 0 <= c < g.n:
                ring = max(abs(dr - 3), abs(dc - 3))
                g.put(r, c, ring in (0, 1, 3))


def _alignment(g: _Grid, row: int, col: int) -> None:
    for dr in range(-2, 3):
        for dc in range(-2, 3):
            g.put(row + dr, col + dc, max(abs(dr), abs(dc)) != 1)


def _format_bits(mask: int) -> int:
    data = (_EC_M_BITS << 3) | mask
    rem = data << 10
    for shift in range(14, 9, -1):   # BCH(15,5): divide by x^10 + x^8 + x^5 + x^4 + x^2 + x + 1
        if rem & (1 << shift):
            rem ^= 0x537 << (shift - 10)
    return ((data << 10) | rem) ^ 0x5412


def _draw_format(g: _Grid, mask: int) -> None:
    bits = _format_bits(mask)
    n = g.n

    def bit(i: int) -> bool:
        return bool((bits >> i) & 1)

    # copy 1, around the top-left finder
    for i in range(6):
        g.put(i, 8, bit(i))
    g.put(7, 8, bit(6))
    g.put(8, 8, bit(7))
    g.put(8, 7, bit(8))
    for i in range(9, 15):
        g.put(8, 14 - i, bit(i))
    # copy 2, split under the top-right finder and beside the bottom-left one
    for i in range(8):
        g.put(8, n - 1 - i, bit(i))
    for i in range(8, 15):
        g.put(n - 15 + i, 8, bit(i))
    g.put(n - 8, 8, True)   # the dark module


def _function_patterns(version: int) -> _Grid:
    g = _Grid(version)
    n = g.n
    for i in range(n):   # timing patterns
        g.put(6, i, i % 2 == 0)
        g.put(i, 6, i % 2 == 0)
    _finder(g, 0, 0)
    _finder(g, 0, n - 7)
    _finder(g, n - 7, 0)
    centres = _ALIGN[version]
    for r in centres:
        for c in centres:
            if (r == 6 and c == 6) or (r == 6 and c == n - 7) or (r == n - 7 and c == 6):
                continue   # would overlap a finder
            _alignment(g, r, c)
    _draw_format(g, 0)   # reserves the format areas; redrawn for the real mask
    return g


def _place(g: _Grid, codewords: list) -> None:
    bits = [(cw >> (7 - i)) & 1 for cw in codewords for i in range(8)]
    k, n = 0, g.n
    col = n - 1
    upward = True
    while col > 0:
        if col == 6:
            col -= 1   # the vertical timing pattern is skipped as a whole column
        rows = range(n - 1, -1, -1) if upward else range(n)
        for r in rows:
            for c in (col, col - 1):
                if not g.fixed[r][c]:
                    g.dark[r][c] = bool(bits[k]) if k < len(bits) else False
                    k += 1
        upward = not upward
        col -= 2


_MASKS = (
    lambda r, c: (r + c) % 2 == 0,
    lambda r, c: r % 2 == 0,
    lambda r, c: c % 3 == 0,
    lambda r, c: (r + c) % 3 == 0,
    lambda r, c: (r // 2 + c // 3) % 2 == 0,
    lambda r, c: (r * c) % 2 + (r * c) % 3 == 0,
    lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0,
    lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0,
)


def _masked(g: _Grid, mask: int) -> list:
    fn = _MASKS[mask]
    out = [row[:] for row in g.dark]
    for r in range(g.n):
        for c in range(g.n):
            if not g.fixed[r][c] and fn(r, c):
                out[r][c] = not out[r][c]
    return out


# ---------------------------------------------------------------- choosing a mask (the standard's penalty rules)
def _line_penalty(line: list) -> int:
    n = len(line)
    score = 0
    # rule 1: five or more modules of one colour in a row
    run, prev = 0, None
    for v in line:
        if v == prev:
            run += 1
        else:
            if run >= 5:
                score += 3 + run - 5
            run, prev = 1, v
    if run >= 5:
        score += 3 + run - 5
    # rule 3: a finder-like dark 1:1:3:1:1 run with four light modules on a side. Outside the
    # symbol counts as light (it's the quiet zone).
    runs = []
    padded = [False] * n + list(line) + [False] * n
    prev, length = padded[0], 0
    for v in padded:
        if v == prev:
            length += 1
        else:
            runs.append((prev, length))
            prev, length = v, 1
    runs.append((prev, length))
    for i in range(len(runs) - 6):
        if runs[i][0]:   # windows start and end on a light run
            continue
        w = [ln for _, ln in runs[i:i + 7]]
        u = w[1]
        if not (u > 0 and w[2] == u and w[3] == 3 * u and w[4] == u and w[5] == u):
            continue
        if w[0] >= 4 * u and w[6] >= u:
            score += 40
        if w[6] >= 4 * u and w[0] >= u:
            score += 40
    return score


def _penalty(m: list) -> int:
    n = len(m)
    score = 0
    for r in range(n):
        score += _line_penalty(m[r])
    for c in range(n):
        score += _line_penalty([m[r][c] for r in range(n)])
    # rule 2: 2x2 blocks of one colour
    for r in range(n - 1):
        for c in range(n - 1):
            v = m[r][c]
            if v == m[r][c + 1] == m[r + 1][c] == m[r + 1][c + 1]:
                score += 3
    # rule 4: how far the share of dark modules is from half, in steps of 5%
    dark = sum(sum(1 for v in row if v) for row in m)
    total = n * n
    k = (abs(dark * 20 - total * 10) + total - 1) // total - 1
    score += 10 * k
    return score


# ---------------------------------------------------------------- public
def matrix(text, mask: int | None = None) -> list:
    """The QR symbol for text (str or bytes) as rows of booleans, True = dark. mask is for tests."""
    raw = text.encode("utf-8") if isinstance(text, str) else bytes(text)
    version = _pick_version(len(raw))
    g = _function_patterns(version)
    _place(g, _interleave(_data_codewords(raw, version), version))
    best, best_score = None, None
    for m in ([mask] if mask is not None else range(8)):
        if not 0 <= m < 8:
            raise ValueError("mask must be 0 to 7")
        _draw_format(g, m)
        cand = _masked(g, m)
        if mask is not None:
            return cand
        s = _penalty(cand)
        if best_score is None or s < best_score:
            best, best_score = cand, s
    return best


def version_for(text) -> int:
    raw = text.encode("utf-8") if isinstance(text, str) else bytes(text)
    return _pick_version(len(raw))


def svg(text, module: int = 6, quiet: int = 4, label: str = "QR code") -> str:
    """An SVG of the code: dark modules on a white plate (phones read it in dark mode too), with a
    quiet zone of `quiet` modules. Horizontal runs are drawn as one rectangle each."""
    from html import escape

    m = matrix(text)
    n = len(m)
    size = (n + 2 * quiet) * module
    parts = []
    for r, row in enumerate(m):
        c = 0
        while c < n:
            if row[c]:
                start = c
                while c < n and row[c]:
                    c += 1
                parts.append(f"M{(start + quiet) * module} {(r + quiet) * module}h{(c - start) * module}v{module}h-{(c - start) * module}z")
            else:
                c += 1
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="{size}" height="{size}" '
            f'role="img" aria-label="{escape(label)}" shape-rendering="crispEdges">'
            f'<rect width="{size}" height="{size}" fill="#fff"/>'
            f'<path fill="#000" d="{"".join(parts)}"/></svg>')
