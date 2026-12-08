# sevasetu-verify

Offline verifier for SevaSetu credentials. It gives the same answer as
`verify_credential` in `backend/src/sevasetu/engines/ledger.py`, with no server, database or network.

A credential is valid when (1) `claimsHash` equals SHA-256 of the canonical claims, and (2) its
Ed25519 signature (`proof.proofValue`, base64url, no padding) verifies against the issuer key over
`canonical(document without "proof")`. `canonical` is UTF-8 JSON with sorted keys, `(",", ":")`
separators and no ASCII escaping, including Python's float formatting (`4.0`, `1e-05`, `1e+16`).

## Usage

    sevasetu-verify credential.json --key <issuer public key, base64url>
    sevasetu-verify credential.json --key issuer_key.txt     # key file also accepted
    cat credential.json | sevasetu-verify - --key <key>      # '-' reads stdin

Prints `VALID: signature matches issuer key <first 8 chars>` (exit 0) or `INVALID: <reason>` (exit 1).
A credential is self-validated against the key you pass in; it is not certified by a third party.

## Getting the issuer key

`POST` to the credential-issue route in `backend/src/sevasetu/api/routes/proof.py` returns
`issuer_key` (base64url) alongside the credential id. `production_key` says whether it is the real
issuer key or the development one. Fetch the signed document from `GET /credentials/{id}`, save it,
and verify it.

## Build and test

    cargo build --release -j 2     # binary: target/release/sevasetu-verify
    cargo test -j 2

On Windows without the MSVC build tools, use the GNU toolchain
(`rustup toolchain install 1.97.0-x86_64-pc-windows-gnu`, MinGW on PATH, `cargo +<that toolchain> ...`).
Git Bash's `link` shadows the MSVC linker, so build from PowerShell or cmd.

## Test vectors

`tests/vectors/` is produced by the real Python engine with a throwaway test key:
`cd backend && uv run python scripts/make_verify_vectors.py`. `expected.json` says which vectors must
verify (valid, unicode_float) and which must not (a one-character tamper, a unicode tamper, and a tamper
with `claimsHash` recomputed so only the signature catches it). Both `cargo test` and
`backend/tests/test_verify_vectors.py` check the same files.

Not implemented: the ledger chain / Merkle checks (`verify_chain`, `entry_hash`).
