/* Game controllers, read one way everywhere: web/remote.js in Anki's main window and web/remote_setup.js in the
   Physical remote window both use lumenPadRead.pressed(pad), so a button you teach is the button you press later.

   pressed(pad) is the set of buttons down right now, numbered by where they sit on the controller (the W3C standard
   layout), whatever is printed on them:
     0 bottom, 1 right, 2 left, 3 top, 4 left bumper, 5 right bumper, 6 left trigger, 7 right trigger,
     8 Select, 9 Start, 10 left stick press, 11 right stick press, 12 to 15 D-pad up, down, left, right, 16 Home.
   A controller in the standard layout passes straight through. Others are put into it when Lumen knows them:
   - "8bitdo": an 8BitDo in D-input mode (vendor 2dc8, not in the standard layout). Its own button order, with the
     pads labelled like Nintendo's (A on the right: SN30, Pro 2, Lite, Micro, Zero, the Receivers) and the ones with
     A at the bottom (the Ultimate family, the SN30 Pro for Xbox or Android, the Wireless Adapters) told apart. On
     Windows and macOS an 8BitDo in X-input or Mac mode is already standard, so an unmapped one is always D-input.
   - "xinput": on Linux only, an Xbox-style pad Chromium has no table for (the xpad driver: 11 buttons and 8 axes,
     triggers on axes resting at -1; or 15 buttons and 6 axes with the D-pad as buttons), and 8BitDo's wired X-input
     ids 3106 to 310f. xpad's D-pad buttons came in a different order before Linux 6.17, and a page can't tell
     which, so they keep their own numbers (Set up can teach them).
   Any other controller ("own") keeps its own numbers from 32 up (its first button is 32), so Lumen never calls a
   button "bottom" when it can't know; Set up teaches them.
   The D-pad is found wherever it is: buttons 12 to 15, a hat switch (an axis that rests outside -1..1, as on
   Windows and macOS), the last two axes going to -1 or 1 (Linux), or the left stick pushed past 0.6.

   about(pad) says what it is, for the Physical remote window: {name, layout: "standard" | "8bitdo" | "xinput" | "own"}. */
(function () {
  if (window.lumenPadRead) return;
  const STICK = 0.6, EXTRA = 32;
  // 8BitDo D-input, raw index -> standard: A 0, B 1, X 3, Y 4, L1 6, R1 7, L2 8, R2 9, Select 10, Start 11, Home 12, L3 13, R3 14
  const NINTENDO = { 0: 1, 1: 0, 3: 3, 4: 2, 6: 4, 7: 5, 8: 6, 9: 7, 10: 8, 11: 9, 12: 16, 13: 10, 14: 11 };
  const BOTTOM_A = { 0: 0, 1: 1, 3: 2, 4: 3, 6: 4, 7: 5, 8: 6, 9: 7, 10: 8, 11: 9, 12: 16, 13: 10, 14: 11 };
  // A at the bottom (SDL's controller database maps these a:b0): the Ultimate family, the SN30 Pro for Xbox or
  // Android (2100, 2101), the Wireless Adapters (3100, 3105) and the Ultimate 2C over Bluetooth (310a)
  const BOTTOM_A_IDS = new Set(["2100", "2101", "3011", "3012", "3013", "3014", "3015", "3016", "3017", "301b", "301c", "301d",
    "3100", "3105", "310a", "6011", "6012", "901b"]);
  // xpad: A, B, X, Y, LB, RB, Back, Start, Guide, L3, R3
  const XPAD = { 0: 0, 1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 8, 7: 9, 8: 16, 9: 10, 10: 11 };
  // a hat switch's eight places, -1 (up) then clockwise in sevenths up to 1 (up and left)
  const HAT = [[12], [12, 15], [15], [13, 15], [13], [13, 14], [14], [12, 14]];
  const hats = {};   // "index:id" -> the axes seen resting outside -1..1

  function ids(pad) {
    const s = String((pad && pad.id) || "");
    const m = /Vendor:\s*([0-9a-f]{1,4})\s+Product:\s*([0-9a-f]{1,4})/i.exec(s) || /^([0-9a-f]{4})-([0-9a-f]{4})-/i.exec(s);
    const four = (x) => ("000" + x.toLowerCase()).slice(-4);
    return m ? { vendor: four(m[1]), product: four(m[2]) } : { vendor: "", product: "" };
  }
  function layout(pad) {
    if (pad.mapping === "standard") return "standard";
    const id = ids(pad), nb = (pad.buttons || []).length, na = (pad.axes || []).length;
    const xpad = R.linux() && ((nb === 11 && na === 8) || (id.vendor === "2dc8" ? /^310[6-9a-f]$/.test(id.product) : nb === 15 && na === 6));
    if (xpad) return "xinput";
    return id.vendor === "2dc8" ? "8bitdo" : "own";
  }
  function table(pad, kind) {
    return kind === "xinput" ? XPAD : kind === "8bitdo" ? (BOTTOM_A_IDS.has(ids(pad).product) ? BOTTOM_A : NINTENDO) : null;
  }
  // the number Lumen gives raw button i (a controller Lumen doesn't know, or one a table leaves out: 32 + i)
  function code(tbl, i) {
    if (tbl && tbl[i] != null) return tbl[i];
    return EXTRA + i <= 63 ? EXTRA + i : -1;
  }
  function name(pad) {
    const s = String((pad && pad.id) || "")
      .replace(/\s*\([^()]*\b(?:Vendor|STANDARD GAMEPAD)\b[^()]*\)\s*$/i, "")
      .replace(/^[0-9a-f]{4}-[0-9a-f]{4}-/i, "").trim();
    return (s || "A controller").slice(0, 48);
  }
  const isLinux = () => /Linux/.test(navigator.userAgent || "") && !/Android/.test(navigator.userAgent || "");

  function pressed(pad) {
    const out = new Set();
    if (!pad) return out;
    const bs = pad.buttons || [], ax = pad.axes || [];
    const down = (b) => !!b && (b.pressed === true || (typeof b.value === "number" && b.value > 0.5));
    const dirs = (x, y, t) => {
      if (y < -t) out.add(12); else if (y > t) out.add(13);
      if (x < -t) out.add(14); else if (x > t) out.add(15);
    };
    const kind = layout(pad);
    if (kind === "standard") {
      bs.forEach((b, i) => { if (down(b)) out.add(i); });
      if (ax.length >= 2) dirs(ax[0], ax[1], STICK);
      return out;
    }
    const tbl = table(pad, kind);
    bs.forEach((b, i) => {
      if (!down(b)) return;
      const c = code(tbl, i);
      if (c >= 0) out.add(c);
    });
    // hat switches: remembered once seen resting (Chromium puts "nothing pressed" outside -1..1)
    const key = pad.index + ":" + pad.id, seen = hats[key] || (hats[key] = new Set());
    ax.forEach((v, i) => { if (typeof v === "number" && Math.abs(v) > 1.01) seen.add(i); });
    seen.forEach((i) => {
      const v = ax[i];
      if (typeof v !== "number" || Math.abs(v) > 1.01) return;
      const k = Math.round((v + 1) * 3.5);
      if (k >= 0 && k <= 7 && Math.abs(v - (-1 + (2 * k) / 7)) < 0.06) HAT[k].forEach((d) => out.add(d));
    });
    if (kind === "xinput") {
      if (ax[2] > 0) out.add(6);   // the triggers rest at -1
      if (ax[5] > 0) out.add(7);
      if (ax.length === 8) dirs(ax[6], ax[7], 0.5);
    } else if (ax.length >= 6 && R.linux() && !seen.has(ax.length - 1) && !seen.has(ax.length - 2)) {
      // Linux puts a hat last, as two axes that go to -1 or 1
      dirs(ax[ax.length - 2], ax[ax.length - 1], 0.5);
    }
    if (ax.length >= 2 && !seen.has(0) && !seen.has(1)) dirs(ax[0], ax[1], STICK);   // the left stick, or a D-pad on axes 0 and 1
    return out;
  }

  const R = {
    pressed,
    about: (pad) => ({ name: name(pad), layout: layout(pad) }),
    // raw button i -> Lumen's number, for raw 0 to 31 (remote_input.py moves buttons taught before 1.1.2 with it)
    codes(pad) {
      const kind = layout(pad), tbl = table(pad, kind);
      return Array.from({ length: 32 }, (_, i) => (kind === "standard" ? i : code(tbl, i)));
    },
    ids,
    linux: isLinux,   // (tests replace it)
  };
  window.lumenPadRead = R;
})();
