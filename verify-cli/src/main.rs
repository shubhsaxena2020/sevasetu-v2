use std::io::Read;
use std::process::ExitCode;

const USAGE: &str = "usage: sevasetu-verify <credential.json | -> --key <issuer public key b64url | key file>";

fn run() -> Result<String, String> {
    let mut path = None;
    let mut key = None;
    let mut args = std::env::args().skip(1);
    while let Some(a) = args.next() {
        match a.as_str() {
            "--key" | "-k" => key = Some(args.next().ok_or(USAGE)?),
            "-h" | "--help" => return Err(USAGE.into()),
            _ if path.is_none() => path = Some(a),
            _ => return Err(USAGE.into()),
        }
    }
    let (path, key) = (path.ok_or(USAGE)?, key.ok_or(USAGE)?);

    // --key is either the key itself or a path to a file holding it.
    let key = match std::fs::read_to_string(&key) {
        Ok(s) => s.trim().to_string(),
        Err(_) => key.trim().to_string(),
    };

    let text = if path == "-" {
        let mut s = String::new();
        std::io::stdin().read_to_string(&mut s).map_err(|e| format!("cannot read stdin: {e}"))?;
        s
    } else {
        std::fs::read_to_string(&path).map_err(|e| format!("cannot read {path}: {e}"))?
    };
    let doc: serde_json::Value = serde_json::from_str(text.trim_start_matches('\u{feff}')).map_err(|e| format!("not valid JSON: {e}"))?;
    sevasetu_verify::verify_credential(&doc, &key)?;
    Ok(format!("signature matches issuer key {}", sevasetu_verify::short_key(&key)))
}

fn main() -> ExitCode {
    match run() {
        Ok(m) => {
            println!("VALID: {m}");
            ExitCode::SUCCESS
        }
        Err(e) => {
            println!("INVALID: {e}");
            ExitCode::FAILURE
        }
    }
}
