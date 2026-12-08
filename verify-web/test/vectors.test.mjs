import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { verifyText, textFromFragment, b64uEncodeText, canonical, parseJson, ISSUERS } from "../verify.js";

const VEC = fileURLToPath(new URL("../../verify-cli/tests/vectors/", import.meta.url));
const expected = JSON.parse(readFileSync(VEC + "expected.json", "utf8"));
const testKey = readFileSync(VEC + "issuer_key.txt", "utf8").trim();

test("page ships the test-vector issuer key", () => {
  assert.ok(ISSUERS["did:web:sevasetu.example"].some((k) => k.key === testKey));
});

for (const [name, ok] of Object.entries(expected)) {
  test(`vector ${name} -> ${ok ? "verified" : "not verified"}`, async () => {
    const text = readFileSync(VEC + `${name}.json`, "utf8");
    const r = await verifyText(text);
    assert.equal(r.status === "verified", ok, r.reason);
    if (!ok) assert.equal(r.status, "tampered");
    // the same document survives the URL-fragment round trip
    const back = textFromFragment("#c=" + b64uEncodeText(text));
    assert.equal((await verifyText(back)).status, r.status);
  });
}

test("wrong key does not verify", async () => {
  const text = readFileSync(VEC + "valid.json", "utf8");
  const r = await verifyText(text, { "did:web:sevasetu.example": [{ key: "11qYAYKxCrfVS_7TyWQHOg7hcvPapiMlrwIaaPcHURo", kind: "x" }] });
  assert.equal(r.status, "tampered");
});

test("unknown issuer and garbage are reported distinctly", async () => {
  const doc = readFileSync(VEC + "valid.json", "utf8").replace("did:web:sevasetu.example", "did:web:other.example");
  assert.equal((await verifyText(doc)).status, "unknown_issuer");
  assert.equal((await verifyText("not json")).status, "invalid");
  assert.equal((await verifyText("[1]")).status, "invalid");
});

test("canonical matches python float/escape rules", () => {
  const c = canonical(parseJson('{"b":4.0,"a":[1e-05,1e+16,0.1,-2.5e-07,12345678901234567.0,-0],"é":"\\u0001\\u007f"}'));
  assert.equal(c, '{"a":[1e-05,1e+16,0.1,-2.5e-07,1.2345678901234568e+16,0],"b":4.0,"é":"\\u0001\x7f"}');
});
