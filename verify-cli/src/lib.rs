//! Offline credential verifier; byte-for-byte compatible with `canonical()` and
//! `verify_credential()` in backend/src/sevasetu/engines/ledger.py.

use base64::{engine::general_purpose::URL_SAFE_NO_PAD, Engine};
use ed25519_dalek::{Signature, Verifier, VerifyingKey};
use serde_json::Value;
use sha2::{Digest, Sha256};

/// Python `json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()`.
pub fn canonical(v: &Value) -> Result<Vec<u8>, String> {
    let mut out = String::new();
    write_value(v, &mut out)?;
    Ok(out.into_bytes())
}

fn write_value(v: &Value, out: &mut String) -> Result<(), String> {
    match v {
        Value::Null => out.push_str("null"),
        Value::Bool(b) => out.push_str(if *b { "true" } else { "false" }),
        Value::Number(n) => out.push_str(&number(&n.to_string())?),
        Value::String(s) => write_str(s, out),
        Value::Array(a) => {
            out.push('[');
            for (i, x) in a.iter().enumerate() {
                if i > 0 {
                    out.push(',');
                }
                write_value(x, out)?;
            }
            out.push(']');
        }
        Value::Object(m) => {
            // Sort by Unicode code point (== UTF-8 byte order), like Python's sorted str keys.
            let mut keys: Vec<&String> = m.keys().collect();
            keys.sort();
            out.push('{');
            for (i, k) in keys.iter().enumerate() {
                if i > 0 {
                    out.push(',');
                }
                write_str(k, out);
                out.push(':');
                write_value(&m[k.as_str()], out)?;
            }
            out.push('}');
        }
    }
    Ok(())
}

/// Python escapes only `"`, `\`, and control chars < 0x20 when ensure_ascii=False.
fn write_str(s: &str, out: &mut String) {
    out.push('"');
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            '\u{8}' => out.push_str("\\b"),
            '\u{c}' => out.push_str("\\f"),
            c if (c as u32) < 0x20 => out.push_str(&format!("\\u{:04x}", c as u32)),
            c => out.push(c),
        }
    }
    out.push('"');
}

/// Number text as Python would re-serialise it after `json.loads`: integers verbatim,
/// anything with `.`/`e`/`E` is a float and is written with Python's `repr(float)`.
fn number(text: &str) -> Result<String, String> {
    if !text.contains(['.', 'e', 'E']) {
        // Python ints; "-0" parses to int 0.
        return Ok(if text == "-0" { "0".into() } else { text.to_string() });
    }
    let f: f64 = text.parse().map_err(|_| format!("bad number {text}"))?;
    if !f.is_finite() {
        return Err(format!("number out of range: {text}"));
    }
    Ok(py_float_repr(f))
}

fn py_float_repr(f: f64) -> String {
    if f == 0.0 {
        return if f.is_sign_negative() { "-0.0".into() } else { "0.0".into() };
    }
    // `{:e}` yields the shortest round-trip digits, e.g. "-1.2345e-5".
    let s = format!("{:e}", f);
    let (mant, exp) = s.split_once('e').unwrap();
    let exp: i32 = exp.parse().unwrap();
    let (sign, mant) = match mant.strip_prefix('-') {
        Some(m) => ("-", m),
        None => ("", mant),
    };
    let digits: String = mant.chars().filter(|c| *c != '.').collect();
    let body = if (-4..16).contains(&exp) {
        if exp >= 0 {
            let int_len = exp as usize + 1;
            if digits.len() <= int_len {
                format!("{}{}.0", digits, "0".repeat(int_len - digits.len()))
            } else {
                format!("{}.{}", &digits[..int_len], &digits[int_len..])
            }
        } else {
            format!("0.{}{}", "0".repeat((-exp - 1) as usize), digits)
        }
    } else {
        let m = if digits.len() > 1 { format!("{}.{}", &digits[..1], &digits[1..]) } else { digits.clone() };
        format!("{}e{}{:02}", m, if exp < 0 { '-' } else { '+' }, exp.abs())
    };
    format!("{sign}{body}")
}

pub fn sha256_hex(b: &[u8]) -> String {
    Sha256::digest(b).iter().map(|x| format!("{x:02x}")).collect()
}

fn b64u_dec(s: &str) -> Result<Vec<u8>, String> {
    URL_SAFE_NO_PAD.decode(s.trim_end_matches('=')).map_err(|e| format!("bad base64url: {e}"))
}

/// Mirrors `verify_credential`: claimsHash must match, then the Ed25519 signature over
/// canonical(doc without "proof"). Ok(()) when valid, Err(reason) otherwise.
pub fn verify_credential(doc: &Value, public_key_b64u: &str) -> Result<(), String> {
    let obj = doc.as_object().ok_or("credential is not a JSON object")?;
    let mut body = obj.clone();
    body.remove("proof");
    let body = Value::Object(body);

    let claims = body.pointer("/credentialSubject/claims").ok_or("missing credentialSubject.claims")?;
    let claims_hash = body.get("claimsHash").and_then(Value::as_str).ok_or("missing claimsHash")?;
    if sha256_hex(&canonical(claims)?) != claims_hash {
        return Err("claimsHash does not match the claims (credential was altered)".into());
    }

    let key: [u8; 32] = b64u_dec(public_key_b64u.trim())?.try_into().map_err(|_| "issuer key must be 32 bytes")?;
    let key = VerifyingKey::from_bytes(&key).map_err(|e| format!("bad issuer key: {e}"))?;
    let proof = obj.get("proof").and_then(|p| p.get("proofValue")).and_then(Value::as_str).ok_or("missing proof.proofValue")?;
    let sig: [u8; 64] = b64u_dec(proof)?.try_into().map_err(|_| "signature must be 64 bytes")?;
    key.verify(&canonical(&body)?, &Signature::from_bytes(&sig))
        .map_err(|_| "signature does not match the issuer key".to_string())
}

/// First 8 chars of the key, for display.
pub fn short_key(k: &str) -> String {
    k.trim().chars().take(8).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn float_repr_matches_python() {
        for (t, want) in [
            ("4.0", "4.0"), ("0.1", "0.1"), ("1e-05", "1e-05"), ("1e+16", "1e+16"), ("1E5", "100000.0"),
            ("-2.5e-07", "-2.5e-07"), ("123456789012345.0", "123456789012345.0"),
            ("1234567890123456.0", "1234567890123456.0"), ("12345678901234567.0", "1.2345678901234568e+16"),
            ("0.0001", "0.0001"), ("0.00001", "1e-05"), ("1.5e300", "1.5e+300"), ("-0.0", "-0.0"), ("7", "7"),
        ] {
            assert_eq!(number(t).unwrap(), want, "{t}");
        }
    }
}
