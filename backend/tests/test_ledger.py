"""Ledger, Merkle and credential tests, plus fixed vectors for the Rust verifier.

Regenerate the vector file with:  uv run python tests/test_ledger.py
"""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sevasetu.domain.records import LedgerKind
from sevasetu.engines.ledger import (
    append, commit, issue, key_from_seed, merkle_proof, merkle_root, public_b64u, verify_chain,
    verify_credential, verify_proof,
)

VECTORS = Path(__file__).parent / "vectors" / "ledger_vectors.json"
T0 = datetime(2026, 12, 8, 10, 0, tzinfo=UTC)
SEED = bytes(range(1, 33))


def chain(n):
    entries = []
    for i in range(n):
        append(entries, LedgerKind.contribution, commit({"hours": i + 1}, b"salt%d" % i), T0 + timedelta(minutes=i))
    return entries


def build_vectors() -> dict:
    entries = chain(3)
    hashes = [e.entry_hash for e in entries]
    key = key_from_seed(SEED)
    _, doc = issue({"hours": 12, "skill": "first aid", "org": "Demo NGO"}, "did:example:aarti",
                   "did:web:demo.example", "VolunteerHours", key, issued_at=T0)
    tampered = [e.model_dump(mode="json") for e in chain(3)]
    tampered[1]["commitment"] = "f" * 64
    return {
        "note": "Test data only. Byte layouts are documented in backend/src/sevasetu/engines/ledger.py",
        "chain": [e.model_dump(mode="json") for e in entries],
        "merkle": {"leaves": hashes, "root": merkle_root(hashes), "proof_index": 2, "proof": merkle_proof(hashes, 2)},
        "credential": {"ed25519_seed_hex": SEED.hex(), "public_key_b64u": public_b64u(key), "document": doc},
        "tampered_chain": {"entries": tampered, "first_bad_seq": 2},
    }


def test_valid_chain_and_genesis():
    e = chain(5)
    assert e[0].prev_hash == "0" * 64 and [x.seq for x in e] == [1, 2, 3, 4, 5]
    assert verify_chain(e) is None


def test_tamper_any_field_of_entry_2_flags_exactly_2():
    for field, value in [("commitment", "0" * 64), ("kind", LedgerKind.decision),
                         ("ts", T0 + timedelta(days=1)), ("prev_hash", "1" * 64), ("entry_hash", "2" * 64)]:
        e = chain(5)
        e[1] = e[1].model_copy(update={field: value})
        assert verify_chain(e) == 2, field


def test_reorder_and_drop_detected():
    e = chain(5)
    e[1], e[2] = e[2], e[1]
    assert verify_chain(e) == 3
    e = chain(5)
    del e[2]
    assert verify_chain(e) == 4


def test_commitment_hides_payload_and_depends_on_salt():
    assert commit({"name": "Aarti"}, b"a") != commit({"name": "Aarti"}, b"b")
    assert "Aarti" not in commit({"name": "Aarti"}, b"a")


def test_merkle_proofs_round_trip_for_every_leaf():
    for n in (1, 2, 3, 5, 8):
        hs = [x.entry_hash for x in chain(n)]
        root = merkle_root(hs)
        for i in range(n):
            assert verify_proof(hs[i], merkle_proof(hs, i), root)
        assert not verify_proof("ab" * 32, merkle_proof(hs, 0), root)


def test_credential_verifies_and_tamper_fails():
    key = key_from_seed(SEED)
    row, doc = issue({"hours": 12}, "did:example:a", "did:web:demo.example", "VolunteerHours", key, issued_at=T0)
    pub = public_b64u(key)
    assert verify_credential(doc, pub) and row.signature == doc["proof"]["proofValue"]
    bad = json.loads(json.dumps(doc))
    bad["credentialSubject"]["claims"]["hours"] = 120
    assert not verify_credential(bad, pub)
    bad["claimsHash"] = doc["claimsHash"]
    assert not verify_credential(bad, pub)
    other = public_b64u(key_from_seed(bytes(32)))
    assert not verify_credential(doc, other)


def test_vectors_file_matches_code():
    assert json.loads(VECTORS.read_text(encoding="utf-8")) == json.loads(json.dumps(build_vectors()))


if __name__ == "__main__":
    VECTORS.parent.mkdir(exist_ok=True)
    VECTORS.write_text(json.dumps(build_vectors(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote", VECTORS)
