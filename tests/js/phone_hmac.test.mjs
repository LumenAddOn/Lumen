// The phone page's own SHA-256 and HMAC against FIPS 180-4 and RFC 4231 test vectors.
// node --test tests/js/   (or: node tests/js/phone_hmac.test.mjs, which prints one JSON line)
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const here = fileURLToPath(new URL(".", import.meta.url));
const src = readFileSync(here + "../../web/phone/phone.js", "utf8");
const box = { TextEncoder, Uint8Array, Math, String, Array, parseInt };
box.globalThis = box;
vm.createContext(box);
vm.runInContext(src, box);
const C = box.LumenCrypto;
const h = (s) => Uint8Array.from(Buffer.from(s, "hex"));

const sha = [
  ["", "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],
  ["abc", "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"],
  ["abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq", "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1"],
  ["a".repeat(1000000), "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0"],
  ["été ✓", null],
];
const hm = [
  [h("0b".repeat(20)), new TextEncoder().encode("Hi There"), "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7"],
  [new TextEncoder().encode("Jefe"), new TextEncoder().encode("what do ya want for nothing?"), "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843"],
  [h("aa".repeat(20)), h("dd".repeat(50)), "773ea91e36800e46854db8ebd09181a72959098b3ef8c122d9635514ced565fe"],
  [h("0102030405060708090a0b0c0d0e0f10111213141516171819"), h("cd".repeat(50)), "82558a389a443c0ea4cc819899f2083a85f0faa3e578f8077a2e3ff46729665b"],
  [h("aa".repeat(131)), new TextEncoder().encode("Test Using Larger Than Block-Size Key - Hash Key First"), "60e431591ee0b67f0d8a26aacbf5b77f8e0bc6213728c5140546040f0ee37f54"],
  [h("aa".repeat(131)), new TextEncoder().encode("This is a test using a larger than block-size key and a larger than block-size data. The key needs to be hashed before being used by the HMAC algorithm."), "9b09ffa71b942fcb27635fbcd5b0e944bfdc63644f0713938a7f51535c3a35e2"],
];
let fails = [];
for (const [m, want] of sha) {
  const got = C.hex(C.sha256(m));
  const ref = want || (await import("node:crypto")).createHash("sha256").update(m, "utf8").digest("hex");
  if (got !== ref) fails.push("sha256 " + JSON.stringify(m.slice(0, 20)));
}
for (const [k, m, want] of hm) if (C.hex(C.hmac(k, m)) !== want) fails.push("hmac " + want.slice(0, 8));
// lengths around the padding boundary, against node's own
const nc = await import("node:crypto");
for (let n = 0; n < 200; n++) {
  const m = "x".repeat(n);
  if (C.hex(C.sha256(m)) !== nc.createHash("sha256").update(m).digest("hex")) fails.push("len " + n);
  if (C.hex(C.hmac("key" + n, m)) !== nc.createHmac("sha256", "key" + n).update(m).digest("hex")) fails.push("hmac len " + n);
}
// the extra vectors Python sends in argv[2] (as JSON [[keyhex, msghex, mac], ...])
if (process.argv[2]) {
  for (const [k, m, want] of JSON.parse(process.argv[2])) if (C.hex(C.hmac(h(k), h(m))) !== want) fails.push("py " + want.slice(0, 8));
}
console.log(JSON.stringify({ ok: fails.length === 0, fails }));
if (fails.length) process.exitCode = 1;
