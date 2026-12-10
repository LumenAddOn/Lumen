// web/padread.js in node: every way a controller shows up in Anki's browser, read into the standard positions.
// The layouts come from Chromium (raw HID order, hat switch on axis 9 on Windows and macOS, joydev axes on Linux),
// SDL's controller database and Contanki's recorded 8BitDo layouts. Prints one JSON line: {"ok": bool, "fails": [...]}.
"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const src = fs.readFileSync(path.join(__dirname, "..", "..", "web", "padread.js"), "utf8");
const fails = [];
const check = (name, got, want) => {
  const g = JSON.stringify(got), w = JSON.stringify(want);
  if (g !== w) fails.push(`${name}: got ${g}, want ${w}`);
};

function load(ua) {
  const win = { navigator: { userAgent: ua } };
  win.window = win;
  vm.createContext(win);
  vm.runInContext(src, win);
  return win.lumenPadRead;
}
const WIN = load("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 QtWebEngine/6.11.2 Chrome/140.0 Safari/537.36");
const LNX = load("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 QtWebEngine/6.11.2 Chrome/140.0 Safari/537.36");

const btn = (p) => ({ pressed: p, value: p ? 1 : 0 });
const REST9 = () => [0, 0, 0, 0, 0, 0, 0, 0, 0, 1.2857142857142858];
let n = 0;
function pad(o) {
  const nb = o.buttons || 17;
  return {
    index: o.index || 0, connected: true, mapping: o.mapping == null ? "standard" : o.mapping,
    id: (o.id || "Controller") + " #" + n++,   // (a fresh id each time: hat memory is per controller)
    buttons: Array.from({ length: nb }, (_, i) => btn((o.down || []).includes(i))),
    axes: o.axes || [0, 0, 0, 0],
  };
}
const got = (R, p) => [...R.pressed(p)].sort((a, b) => a - b);
// one controller over time: the same id, so the reader remembers its hat
function seq(R, base, frames) {
  return frames.map((f) => [...R.pressed(Object.assign({}, base, f, {
    buttons: Array.from({ length: base.buttons.length }, (_, i) => btn((f.down || []).includes(i))) }))].sort((a, b) => a - b));
}

// ---- standard: passes through, the left stick is the D-pad too
check("standard: buttons as they are", got(WIN, pad({ down: [0, 1, 16] })), [0, 1, 16]);
check("standard: a half-pulled trigger", got(WIN, Object.assign(pad({}), { buttons: [btn(0), btn(0), btn(0), btn(0), btn(0), btn(0), { pressed: false, value: 0.7 }] })), [6]);
check("standard: stick up", got(WIN, pad({ axes: [0, -0.8, 0, 0] })), [12]);
check("standard: stick right", got(WIN, pad({ axes: [0.8, 0, 0, 0] })), [15]);
check("standard: right stick does nothing", got(WIN, pad({ axes: [0, 0, 1, 1] })), []);
check("standard 8BitDo (Switch or X-input mode) is not remapped", got(WIN, pad({ id: "8BitDo Pro 2 (STANDARD GAMEPAD Vendor: 2dc8 Product: 6003)", down: [0] })), [0]);

// ---- 8BitDo D-input, Nintendo labels (SN30, Pro 2, Lite, Micro, Zero): A 0 right, B 1 bottom, X 3 top, Y 4 left
const PRO2 = "8BitDo Pro 2 (Vendor: 2dc8 Product: 6003)";
const di = (down, extra) => pad(Object.assign({ mapping: "", id: PRO2, buttons: 16, down, axes: [0, 0, 0, 0, 0, 0, 0, 0, 0, 1.2857142857142858] }, extra));
check("D-input: B (raw 1) is the bottom button", got(WIN, di([1])), [0]);
check("D-input: A (raw 0) is the right button", got(WIN, di([0])), [1]);
check("D-input: Y (raw 4) is the left button", got(WIN, di([4])), [2]);
check("D-input: X (raw 3) is the top button", got(WIN, di([3])), [3]);
check("D-input: L1 R1 L2 R2", got(WIN, di([6, 7, 8, 9])), [4, 5, 6, 7]);
check("D-input: Select Start", got(WIN, di([10, 11])), [8, 9]);
check("D-input: Home", got(WIN, di([12])), [16]);
check("D-input: stick presses", got(WIN, di([13, 14])), [10, 11]);
check("D-input: the unused raw 2 and 5 keep their own numbers", got(WIN, di([2, 5])), [34, 37]);
check("D-input: nothing at rest (hat resting at 1.29)", got(WIN, di([])), []);
// ---- the Ultimate family: A 0 bottom, B 1 right, X 3 left, Y 4 top
const ult = (down) => pad({ mapping: "", id: "8BitDo Ultimate Wireless (Vendor: 2dc8 Product: 3012)", buttons: 16, down });
check("Ultimate: raw 0 bottom", got(WIN, ult([0])), [0]);
check("Ultimate: raw 1 right", got(WIN, ult([1])), [1]);
check("Ultimate: raw 3 left", got(WIN, ult([3])), [2]);
check("Ultimate: raw 4 top", got(WIN, ult([4])), [3]);
// macOS spells ids "vendor-product-name"
check("macOS id: vendor and product", WIN.ids({ id: "2dc8-6003-8BitDo Pro 2" }), { vendor: "2dc8", product: "6003" });
check("macOS id: 8BitDo D-input remapped", got(WIN, pad({ mapping: "", id: "2dc8-6003-8BitDo Pro 2", buttons: 16, down: [1] })), [0]);

// ---- the hat switch on Windows and macOS: axis 9, -1 up and clockwise in sevenths, at rest above 1
const H = (k) => -1 + (2 * k) / 7;
const hatPad = di([]);
const frames = [{ axes: hatPad.axes }].concat([0, 1, 2, 3, 4, 5, 6, 7].map((k) => {
  const a = hatPad.axes.slice(); a[9] = H(k); return { axes: a };
}));
check("hat: rest, then up, up-right, right, down-right, down, down-left, left, up-left", seq(WIN, hatPad, frames),
  [[], [12], [12, 15], [15], [13, 15], [13], [13, 14], [14], [12, 14]]);
const hat15 = di([], { axes: [0, 0, 0, 0, 0, 0, 0, 0, 0, 3.2857142857142856] });
check("hat resting at 3.29 (null 15), then left", seq(WIN, hat15, [{ axes: hat15.axes }, { axes: [0, 0, 0, 0, 0, 0, 0, 0, 0, H(6)] }]), [[], [14]]);
check("hat: a stray 0 isn't a direction", seq(WIN, hatPad, [{ axes: hatPad.axes }, { axes: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0] }]), [[], []]);
const low = di([], { axes: [0, 0, 0, 0, 0, 0, 0, 0, 0, -1.2857142857142858] });
check("hat resting below -1 (null 0)", seq(WIN, low, [{ axes: low.axes }, { axes: [0, 0, 0, 0, 0, 0, 0, 0, 0, H(4)] }]), [[], [13]]);
check("hat pressed before it was ever seen resting: not guessed", got(WIN, di([], { axes: [0, 0, 0, 0, 0, 0, 0, 0, 0, H(2)] })), []);
check("hat and a button together", seq(WIN, hatPad, [{ axes: hatPad.axes }, { axes: [0, 0, 0, 0, 0, 0, 0, 0, 0, H(0)], down: [1] }]), [[], [0, 12]]);

// ---- Zero 2 and Micro in D-input: the D-pad is axes 0 and 1 at -1 or 1
const zero = (axes) => pad({ mapping: "", id: "8BitDo Zero 2 gamepad (Vendor: 2dc8 Product: 9018)", buttons: 15, axes });
check("Zero 2: D-pad up", got(WIN, zero([0, -1])), [12]);
check("Zero 2: D-pad right", got(WIN, zero([1, 0])), [15]);
check("Zero 2: rest", got(WIN, zero([0, 0])), []);

// ---- Linux (joydev): the hat is the last two axes, -1 or 1
const lin = (axes) => pad({ mapping: "", id: PRO2, buttons: 15, axes });
check("Linux D-input: hat left", got(LNX, lin([0, 0, 0, 0, -1, -1, -1, 0])), [14]);
check("Linux D-input: hat down", got(LNX, lin([0, 0, 0, 0, -1, -1, 0, 1])), [13]);
check("Linux D-input: triggers resting at -1 aren't the D-pad", got(LNX, lin([0, 0, 0, 0, -1, -1, 0, 0])), []);
check("Windows doesn't read the last two axes that way", got(WIN, lin([0, 0, 0, 0, -1, -1, -1, 0])), []);

// ---- an Xbox-style pad with no table (Linux xpad: 8BitDo X-input 310a/310b on some Chromium versions)
const xp = (down, axes) => pad({ mapping: "", id: "8BitDo Ultimate 2C (Vendor: 2dc8 Product: 310a)", buttons: 11, down, axes: axes || [0, 0, -1, 0, 0, -1, 0, 0] });
check("xpad: A B X Y LB RB", got(LNX, xp([0, 1, 2, 3, 4, 5])), [0, 1, 2, 3, 4, 5]);
check("xpad: Back Start Guide", got(LNX, xp([6, 7, 8])), [8, 9, 16]);
check("xpad: stick presses", got(LNX, xp([9, 10])), [10, 11]);
check("xpad: triggers at rest", got(LNX, xp([])), []);
check("xpad: triggers pulled", got(LNX, xp([], [0, 0, 1, 0, 0, 0.6, 0, 0])), [6, 7]);
check("xpad: hat on axes 6 and 7", got(LNX, xp([], [0, 0, -1, 0, 0, -1, 1, -1])), [12, 15]);
// xpad's D-pad as buttons (dance pads, dpad_to_buttons): their order changed in Linux 6.17, so they keep their own numbers
const dance = (down) => pad({ mapping: "", id: "HSM3 Xbox360 dancepad (Vendor: 0e6f Product: 0105)", buttons: 15, down, axes: [0, 0, -1, 0, 0, -1] });
check("xpad with D-pad buttons: A is still the bottom button", got(LNX, dance([0])), [0]);
check("xpad with D-pad buttons: each D-pad button keeps its own number", [11, 12, 13, 14].map((i) => got(LNX, dance([i]))), [[43], [44], [45], [46]]);
check("xpad shapes are Linux only (Windows: a pad of its own)", WIN.about({ id: "Pad (Vendor: 1234 Product: 5678)", mapping: "", buttons: new Array(11), axes: new Array(8) }).layout, "own");
const gen = pad({ mapping: "", id: "Xbox-ish pad (Vendor: 1234 Product: 5678)", buttons: 11, down: [6], axes: [0, 0, -1, 0, 0, -1, 0, 0] });
check("another maker's xpad-shaped pad: Back is Select", got(LNX, gen), [8]);
check("8BitDo D-input on Linux with 15 buttons and 6 axes stays D-input", got(LNX, pad({ mapping: "", id: PRO2, buttons: 15, down: [1], axes: [0, 0, 0, 0, 0, 0] })), [0]);
check("8BitDo D-input on Linux, 6 axes: hat last", got(LNX, pad({ mapping: "", id: PRO2, buttons: 15, axes: [0, 0, 0, 0, 0, -1] })), [12]);
// 8BitDo X-input pads on Linux that xpad drives under other ids (SN30 Pro 6001, Pro 2 Wired for Xbox 2000...)
for (const [prod, nm] of [["6001", "8BitDo SN30 Pro"], ["2000", "8BitDo Pro 2 Wired Controller for Xbox"]]) {
  const x = (down, axes) => pad({ mapping: "", id: `${nm} (Vendor: 2dc8 Product: ${prod})`, buttons: 11, down, axes: axes || [0, 0, -1, 0, 0, -1, 0, 0] });
  check(`${prod} on Linux xpad: A bottom, LB, Back, Start`, [0, 4, 6, 7].map((i) => got(LNX, x([i]))), [[0], [4], [8], [9]]);
  check(`${prod} on Linux xpad: left trigger`, got(LNX, x([], [0, 0, 1, 0, 0, -1, 0, 0])), [6]);
  check(`${prod} on Linux xpad: read as X-input`, LNX.about(x([])).layout, "xinput");
}
// the Receivers and Adapters (31xx) in D-input: not xpad, and not on Windows at all
const rcv = (prod, down) => pad({ mapping: "", id: `8BitDo Receiver (Vendor: 2dc8 Product: ${prod})`, buttons: 16, down, axes: REST9() });
check("Receiver 3101 on Windows: D-input, Nintendo letters", [1, 0, 4, 3, 6, 10, 11, 12].map((i) => got(WIN, rcv("3101", [i]))), [[0], [1], [2], [3], [4], [8], [9], [16]]);
check("Adapter 3100 on Windows: A at the bottom", [0, 1, 3, 4].map((i) => got(WIN, rcv("3100", [i]))), [[0], [1], [2], [3]]);
check("Ultimate 2C 310a on Windows (Bluetooth): D-input, A at the bottom", [0, 3].map((i) => got(WIN, rcv("310a", [i]))), [[0], [2]]);
check("Receiver 3101 on Linux (hid-generic, hat last): D-input", got(LNX, pad({ mapping: "", id: "8BitDo Receiver (Vendor: 2dc8 Product: 3101)", buttons: 15, down: [1], axes: [0, 0, 0, 0, 0, -1] })), [0, 12]);
check("Receiver 3101 on Linux: its right stick isn't a trigger", got(LNX, pad({ mapping: "", id: "8BitDo Receiver (Vendor: 2dc8 Product: 3101)", buttons: 15, axes: [0, 0, 1, 1, 0, 0] })), []);
// the SN30 Pro for Xbox or Android: A at the bottom
const xsn = (down) => pad({ mapping: "", id: "8BitDo Xbox One SN30 Pro (Vendor: 2dc8 Product: 2101)", buttons: 16, down });
check("Xbox One SN30 Pro: raw 0 bottom, 1 right, 3 left, 4 top", [0, 1, 3, 4].map((i) => got(WIN, xsn([i]))), [[0], [1], [2], [3]]);

// ---- a controller Lumen doesn't know: its own numbers, from 32
const own = pad({ mapping: "", id: "USB Gamepad (Vendor: 0079 Product: 0011)", buttons: 10, down: [0, 3], axes: [0, 0, 0, 0, 0, 0, 0, 0, 0, 3.2857142857142856] });
check("unknown controller: its own numbers", got(WIN, own), [32, 35]);
check("unknown controller: its hat is still the D-pad", seq(WIN, Object.assign(own, { buttons: Array.from({ length: 10 }, () => btn(0)) }),
  [{ axes: own.axes }, { axes: [0, 0, 0, 0, 0, 0, 0, 0, 0, H(0)] }]), [[], [12]]);
check("a button past 31 of its own is dropped", got(WIN, pad({ mapping: "", id: "Wheel (Vendor: 046d Product: c24f)", buttons: 40, down: [31, 32] })), [63]);

// ---- about(): the name and how Lumen reads it
check("about: D-input", WIN.about({ id: PRO2, mapping: "", buttons: [], axes: [] }), { name: "8BitDo Pro 2", layout: "8bitdo" });
check("about: XInput", WIN.about({ id: "Xbox 360 Controller (XInput STANDARD GAMEPAD)", mapping: "standard", buttons: [], axes: [] }), { name: "Xbox 360 Controller", layout: "standard" });
check("about: Linux standard", WIN.about({ id: "Microsoft X-Box 360 pad (STANDARD GAMEPAD Vendor: 045e Product: 028e)", mapping: "standard" }), { name: "Microsoft X-Box 360 pad", layout: "standard" });
check("about: no name", WIN.about({ id: "", mapping: "" }), { name: "A controller", layout: "own" });
check("about: macOS", WIN.about({ id: "2dc8-6003-8BitDo Pro 2", mapping: "" }), { name: "8BitDo Pro 2", layout: "8bitdo" });
check("null pad", got(WIN, null), []);

// ---- codes(): raw button -> Lumen's number (for moving buttons taught before 1.1.2)
check("codes: standard is the same", WIN.codes(pad({})).slice(0, 4), [0, 1, 2, 3]);
check("codes: D-input Pro 2", WIN.codes(di([])).slice(0, 15), [1, 0, 34, 3, 2, 37, 4, 5, 6, 7, 8, 9, 16, 10, 11]);
check("codes: a controller Lumen doesn't know", WIN.codes(own).slice(0, 3), [32, 33, 34]);
check("codes: 32 of them, up to 63", [WIN.codes(own).length, WIN.codes(own)[31]], [32, 63]);

process.stdout.write(JSON.stringify({ ok: fails.length === 0, fails }) + "\n");
