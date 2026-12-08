// Credential verification, byte-compatible with backend/src/sevasetu/engines/ledger.py
// (canonical() + verify_credential()) and the Rust verify-cli. No DOM, no network.
import { verifyAsync } from "./vendor/noble-ed25519.js";

// Published issuer keys. PUBLIC keys only.
export const ISSUERS = {
  "did:web:sevasetu.example": [
    { key: "Zv0WWy93tj1FzIbk33oodclWi3d5puJ9hevVy12c44c", kind: "development" },
    { key: "2inpWwLgD_oVZFd1-x0roiKhlDOV7qBrlOLAV7e-adA", kind: "test" },
  ],
};

// ---- JSON parsing that keeps number text (Python distinguishes 4 from 4.0) -------------
class Num { constructor(text) { this.text = text; } }

export function parseJson(src) {
  let i = 0;
  const fail = (m) => { throw new Error(`invalid JSON: ${m} at ${i}`); };
  const ws = () => { while (i < src.length && " \t\n\r".includes(src[i])) i++; };
  const value = () => {
    ws();
    const c = src[i];
    if (c === "{") {
      i++; const m = new Map(); ws();
      if (src[i] === "}") { i++; return m; }
      for (;;) {
        ws(); if (src[i] !== '"') fail("expected key");
        const k = str(); ws();
        if (src[i++] !== ":") fail("expected ':'");
        m.set(k, value()); ws();
        if (src[i] === ",") { i++; continue; }
        if (src[i] === "}") { i++; return m; }
        fail("expected ',' or '}'");
      }
    }
    if (c === "[") {
      i++; const a = []; ws();
      if (src[i] === "]") { i++; return a; }
      for (;;) {
        a.push(value()); ws();
        if (src[i] === ",") { i++; continue; }
        if (src[i] === "]") { i++; return a; }
        fail("expected ',' or ']'");
      }
    }
    if (c === '"') return str();
    for (const [w, v] of [["true", true], ["false", false], ["null", null]]) {
      if (src.startsWith(w, i)) { i += w.length; return v; }
    }
    const mt = /^-?(0|[1-9]\d*)(\.\d+)?([eE][+-]?\d+)?/.exec(src.slice(i, i + 400));
    if (!mt) fail("unexpected token");
    i += mt[0].length;
    return new Num(mt[0]);
  };
  const str = () => {
    i++; let out = "";
    for (;;) {
      const c = src[i++];
      if (c === undefined) fail("unterminated string");
      if (c === '"') return out;
      if (c < " ") fail("control character in string");
      if (c !== "\\") { out += c; continue; }
      const e = src[i++];
      if (e === "u") {
        const h = src.slice(i, i + 4);
        if (!/^[0-9a-fA-F]{4}$/.test(h)) fail("bad \\u escape");
        out += String.fromCharCode(parseInt(h, 16)); i += 4;
      } else {
        const map = { '"': '"', "\\": "\\", "/": "/", b: "\b", f: "\f", n: "\n", r: "\r", t: "\t" };
        if (!(e in map)) fail("bad escape");
        out += map[e];
      }
    }
  };
  const v = value(); ws();
  if (i !== src.length) fail("trailing data");
  return v;
}

// ---- canonical JSON (Python json.dumps sort_keys, (",",":"), ensure_ascii=False) -------
function pyFloat(text) {
  const f = Number(text);
  if (!Number.isFinite(f)) throw new Error(`number out of range: ${text}`);
  if (f === 0) return text.startsWith("-") ? "-0.0" : "0.0";
  const [m, e] = f.toExponential().split("e"); // shortest round-trip digits
  const exp = parseInt(e, 10);
  const sign = m.startsWith("-") ? "-" : "";
  const digits = m.replace("-", "").replace(".", "");
  let body;
  if (exp >= -4 && exp < 16) {
    if (exp >= 0) {
      const il = exp + 1;
      body = digits.length <= il ? digits + "0".repeat(il - digits.length) + ".0" : digits.slice(0, il) + "." + digits.slice(il);
    } else body = "0." + "0".repeat(-exp - 1) + digits;
  } else {
    const mm = digits.length > 1 ? digits[0] + "." + digits.slice(1) : digits;
    body = `${mm}e${exp < 0 ? "-" : "+"}${String(Math.abs(exp)).padStart(2, "0")}`;
  }
  return sign + body;
}

function numberText(text) {
  if (!/[.eE]/.test(text)) return text === "-0" ? "0" : text;
  return pyFloat(text);
}

function writeStr(s) {
  let out = '"';
  for (const ch of s) {
    const c = ch.codePointAt(0);
    if (ch === '"') out += '\\"';
    else if (ch === "\\") out += "\\\\";
    else if (ch === "\n") out += "\\n";
    else if (ch === "\r") out += "\\r";
    else if (ch === "\t") out += "\\t";
    else if (ch === "\b") out += "\\b";
    else if (ch === "\f") out += "\\f";
    else if (c < 0x20) out += "\\u" + c.toString(16).padStart(4, "0");
    else out += ch;
  }
  return out + '"';
}

function cmpCodePoints(a, b) {
  const x = Array.from(a, (c) => c.codePointAt(0)), y = Array.from(b, (c) => c.codePointAt(0));
  for (let i = 0; i < Math.min(x.length, y.length); i++) if (x[i] !== y[i]) return x[i] - y[i];
  return x.length - y.length;
}

export function canonical(v) {
  if (v === null) return "null";
  if (v === true) return "true";
  if (v === false) return "false";
  if (v instanceof Num) return numberText(v.text);
  if (typeof v === "string") return writeStr(v);
  if (Array.isArray(v)) return "[" + v.map(canonical).join(",") + "]";
  if (v instanceof Map) {
    const keys = [...v.keys()].sort(cmpCodePoints);
    return "{" + keys.map((k) => writeStr(k) + ":" + canonical(v.get(k))).join(",") + "}";
  }
  throw new Error("unsupported value");
}

// ---- helpers --------------------------------------------------------------------------
const enc = new TextEncoder();
export function b64uDecode(s) {
  const t = s.replace(/-/g, "+").replace(/_/g, "/").replace(/=+$/, "");
  if (!/^[A-Za-z0-9+/]*$/.test(t) || t.length % 4 === 1) throw new Error("bad base64url");
  const bin = atob(t + "=".repeat((4 - (t.length % 4)) % 4));
  return Uint8Array.from(bin, (c) => c.charCodeAt(0));
}
export function b64uEncodeText(text) {
  const bytes = enc.encode(text); let bin = "";
  for (const b of bytes) bin += String.fromCharCode(b);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
export function b64uDecodeText(s) { return new TextDecoder("utf-8", { fatal: true }).decode(b64uDecode(s)); }

async function sha256Hex(bytes) {
  const d = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  return Array.from(d, (b) => b.toString(16).padStart(2, "0")).join("");
}

const get = (m, ...path) => path.reduce((x, k) => (x instanceof Map ? x.get(k) : undefined), m);
const plain = (v) => (v instanceof Num ? Number(v.text) : v instanceof Map ? Object.fromEntries([...v].map(([k, x]) => [k, plain(x)])) : Array.isArray(v) ? v.map(plain) : v);

/**
 * Pure check of one parsed credential (output of parseJson) against a map of issuer keys.
 * Mirrors verify_credential(): claimsHash must match the claims, then the Ed25519 signature
 * must verify over canonical(document without "proof"). Returns {status, reason, keyKind, details}.
 *   status: "verified" | "tampered" | "unknown_issuer" | "invalid"
 */
export async function verifyParsed(doc, issuers = ISSUERS) {
  if (!(doc instanceof Map)) return { status: "invalid", reason: "That is not a credential (expected a JSON object)." };
  const issuer = get(doc, "issuer", "id");
  const claims = get(doc, "credentialSubject", "claims");
  const details = {
    issuer, issuedAt: get(doc, "validFrom"), id: get(doc, "id"), subject: get(doc, "credentialSubject", "id"),
    type: plain(doc.get("type")), claims: claims instanceof Map ? plain(claims) : undefined,
  };
  if (typeof issuer !== "string") return { status: "invalid", reason: "The credential names no issuer.", details };
  const keys = Object.hasOwn(issuers, issuer) ? issuers[issuer] : undefined;
  if (!keys) return { status: "unknown_issuer", reason: `Issuer ${issuer} is not one this page knows, so the signature cannot be checked.`, details };
  try {
    const claimsHash = doc.get("claimsHash"), proof = get(doc, "proof", "proofValue");
    if (claims === undefined || typeof claimsHash !== "string" || typeof proof !== "string") throw new Error("missing fields");
    if (await sha256Hex(enc.encode(canonical(claims))) !== claimsHash)
      return { status: "tampered", reason: "The details do not match the fingerprint the issuer signed. The credential was altered.", details };
    const body = new Map(doc); body.delete("proof");
    const msg = enc.encode(canonical(body)), sig = b64uDecode(proof);
    if (sig.length !== 64) throw new Error("bad signature length");
    for (const { key, kind } of keys) {
      if (await verifyAsync(sig, msg, b64uDecode(key))) return { status: "verified", keyKind: kind, details };
    }
    return { status: "tampered", reason: "The signature does not match the issuer's published key. The credential was altered or was not signed by this issuer.", details };
  } catch {
    return { status: "tampered", reason: "The credential is incomplete or malformed, so its signature cannot be confirmed.", details };
  }
}

/** Verify credential JSON text. */
export async function verifyText(text, issuers = ISSUERS) {
  let doc;
  try { doc = parseJson(text); } catch { return { status: "invalid", reason: "That text is not valid JSON." }; }
  return verifyParsed(doc, issuers);
}

/** Credential JSON text from a URL fragment like "#c=<base64url JSON>", or null if absent. */
export function textFromFragment(hash) {
  const m = /^#?c=([A-Za-z0-9_-]+)$/.exec(hash || "");
  return m ? b64uDecodeText(m[1]) : null;
}
