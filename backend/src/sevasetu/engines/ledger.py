"""Proof layer: hash-chained ledger, daily Merkle root, Ed25519 credentials.

The ledger holds commitments (salted hashes) only; personal data stays off-chain, so deleting a
person's key and salt crypto-shreds them without breaking the chain.

Byte layouts (the Rust `sevasetu-verify` crate reimplements these exactly; see tests/vectors):

  canonical(obj)  = UTF-8 JSON, keys sorted, separators (",", ":"), ensure_ascii=False
  ts_str(ts)      = ts in UTC, isoformat(timespec="microseconds"), e.g. 2026-12-08T10:00:00.000000+00:00
  entry_hash      = sha256_hex( UTF-8 of f"{prev_hash}|{seq}|{kind}|{commitment}|{ts_str}" )
                    seq is decimal with no padding; genesis prev_hash = "0" * 64; seq starts at 1
  merkle leaf     = sha256( 0x00 || bytes.fromhex(entry_hash) )
  merkle node     = sha256( 0x01 || left || right ); an odd last node is paired with itself
  empty root      = sha256(b"")
  credential sig  = Ed25519 over canonical(document without "proof"), base64url without padding

Credentials are self-validated (anyone can check the signature against our published key);
they are not certified by any third party.
"""

import base64
import hashlib
import json
from datetime import UTC, datetime

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from sevasetu.domain.records import Credential, LedgerEntry, LedgerKind

GENESIS = "0" * 64
CRYPTOSUITE = "sevasetu-ed25519-canonical-json-2026"


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_hex(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def commit(payload: dict, salt: bytes) -> str:
    return sha256_hex(salt + canonical(payload))


def ts_str(ts: datetime) -> str:
    return ts.astimezone(UTC).isoformat(timespec="microseconds")


def entry_hash(prev_hash: str, seq: int, kind: str, commitment: str, ts: datetime) -> str:
    return sha256_hex(f"{prev_hash}|{seq}|{kind}|{commitment}|{ts_str(ts)}".encode())


def append(entries: list[LedgerEntry], kind: LedgerKind, commitment: str, ts: datetime) -> LedgerEntry:
    prev = entries[-1].entry_hash if entries else GENESIS
    seq = entries[-1].seq + 1 if entries else 1
    e = LedgerEntry(seq=seq, prev_hash=prev, entry_hash=entry_hash(prev, seq, kind.value, commitment, ts),
                    kind=kind, commitment=commitment, ts=ts)
    entries.append(e)
    return e


def verify_chain(entries: list[LedgerEntry]) -> int | None:
    """Seq of the first entry that doesn't check out (so the UI can turn exactly it red), else None."""
    prev, expect = GENESIS, 1
    for e in entries:
        if e.seq != expect or e.prev_hash != prev or e.entry_hash != entry_hash(
            e.prev_hash, e.seq, e.kind.value, e.commitment, e.ts
        ):
            return e.seq
        prev, expect = e.entry_hash, expect + 1
    return None


# --- Merkle ---------------------------------------------------------------------------------


def _leaf(h: str) -> bytes:
    return hashlib.sha256(b"\x00" + bytes.fromhex(h)).digest()


def _node(a: bytes, b: bytes) -> bytes:
    return hashlib.sha256(b"\x01" + a + b).digest()


def _levels(hashes: list[str]) -> list[list[bytes]]:
    level = [_leaf(h) for h in hashes]
    levels = [level]
    while len(level) > 1:
        if len(level) % 2:
            level = level + [level[-1]]
            levels[-1] = level
        level = [_node(level[i], level[i + 1]) for i in range(0, len(level), 2)]
        levels.append(level)
    return levels


def merkle_root(hashes: list[str]) -> str:
    if not hashes:
        return sha256_hex(b"")
    return _levels(hashes)[-1][0].hex()


def merkle_proof(hashes: list[str], i: int) -> list[tuple[str, str]]:
    """[(sibling_hex, side)] from leaf to root; side 'R' means the sibling is on the right."""
    proof = []
    for level in _levels(hashes)[:-1]:
        sib = i ^ 1
        proof.append((level[sib].hex(), "R" if sib > i else "L"))
        i //= 2
    return proof


def verify_proof(leaf_entry_hash: str, proof: list[tuple[str, str]], root: str) -> bool:
    h = _leaf(leaf_entry_hash)
    for sib, side in proof:
        s = bytes.fromhex(sib)
        h = _node(h, s) if side == "R" else _node(s, h)
    return h.hex() == root


# --- credentials ----------------------------------------------------------------------------


def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def b64u_dec(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def key_from_seed(seed: bytes) -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(seed)


def public_b64u(key: Ed25519PrivateKey) -> str:
    return b64u(key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))


def generate_issuer_key() -> tuple[bytes, str]:
    k = Ed25519PrivateKey.generate()
    pem = k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    return pem, public_b64u(k)


def issue(
    claims: dict,
    subject_did: str,
    issuer: str,
    type_: str,
    private_key: Ed25519PrivateKey,
    issued_at: datetime | None = None,
) -> tuple[Credential, dict]:
    """Sign a VC-2.0 / Open Badges 3.0 shaped credential. Returns (row, signed document)."""
    claims_hash = sha256_hex(canonical(claims))
    doc = {
        "@context": ["https://www.w3.org/ns/credentials/v2", "https://purl.imsglobal.org/spec/ob/v3p0/context-3.0.3.json"],
        "type": ["VerifiableCredential", "OpenBadgeCredential", type_],
        "issuer": {"id": issuer},
        "validFrom": ts_str(issued_at or datetime.now(UTC)),
        "credentialSubject": {"id": subject_did, "claims": claims},
        "claimsHash": claims_hash,
    }
    doc["id"] = "urn:sevasetu:cred:" + sha256_hex(canonical(doc))[:32]
    sig = b64u(private_key.sign(canonical(doc)))
    signed = {**doc, "proof": {"type": "DataIntegrityProof", "cryptosuite": CRYPTOSUITE,
                               "verificationMethod": f"{issuer}#key-1", "proofValue": sig}}
    row = Credential(id=doc["id"], subject_did=subject_did, issuer=issuer, type=type_,
                     claims_hash=claims_hash, signature=sig)
    return row, signed


def verify_credential(doc: dict, public_key_b64u: str) -> bool:
    body = {k: v for k, v in doc.items() if k != "proof"}
    try:
        if sha256_hex(canonical(body["credentialSubject"]["claims"])) != body["claimsHash"]:
            return False
        pub = Ed25519PublicKey.from_public_bytes(b64u_dec(public_key_b64u))
        pub.verify(b64u_dec(doc["proof"]["proofValue"]), canonical(body))
        return True
    except (InvalidSignature, KeyError, ValueError, TypeError):
        return False
