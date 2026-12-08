"""Generate credential test vectors for the Rust `sevasetu-verify` CLI (verify-cli/tests/vectors).

Uses the real engine (ledger.issue) with a fixed THROWAWAY test key, never the production key.
Run from backend/:  uv run python scripts/make_verify_vectors.py
"""

import copy
import json
from datetime import UTC, datetime
from pathlib import Path

from sevasetu.engines.ledger import canonical, issue, key_from_seed, public_b64u, sha256_hex

OUT = Path(__file__).resolve().parents[2] / "verify-cli" / "tests" / "vectors"
SEED = bytes(range(101, 133))  # test-only key
T0 = datetime(2026, 12, 8, 10, 0, tzinfo=UTC)


def main() -> None:
    key = key_from_seed(SEED)

    def mk(claims, subj):
        return issue(claims, subj, "did:web:sevasetu.example", "VolunteerCredential", key, T0)[1]

    valid = mk({"achievement": "Ran a food drive", "hours": 12, "skills": ["logistics", "outreach"],
                "organiser_org": "org-1"}, "did:sevasetu:person-1")
    uni = mk({"achievement": "सेवा: Café ☃ \U0001F600 \"quoted\" \\ \n tab\t ctl\x01 del\x7f",
              "hours": 4.0, "ratio": 0.1, "tiny": 1e-05, "huge": 1e16, "neg": -2.5e-7, "n": 7,
              "skills": ["ß", "日本語"], "ключ": 1}, "did:sevasetu:person-2")

    tampered = copy.deepcopy(valid)
    tampered["credentialSubject"]["claims"]["achievement"] = "Ran a food drivf"  # one character
    tampered_uni = copy.deepcopy(uni)
    c = tampered_uni["credentialSubject"]["claims"]
    c["achievement"] = c["achievement"].replace("Café", "Cafe")
    # claims changed AND claimsHash recomputed, so only the signature check can catch it
    rehashed = copy.deepcopy(valid)
    rehashed["credentialSubject"]["claims"]["hours"] = 120
    rehashed["claimsHash"] = sha256_hex(canonical(rehashed["credentialSubject"]["claims"]))

    docs = {"valid": (valid, True), "tampered": (tampered, False), "unicode_float": (uni, True),
            "tampered_unicode": (tampered_uni, False), "tampered_rehashed": (rehashed, False)}
    OUT.mkdir(parents=True, exist_ok=True)
    for name, (doc, _) in docs.items():
        (OUT / f"{name}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUT / "issuer_key.txt").write_text(public_b64u(key) + "\n", encoding="utf-8")
    (OUT / "expected.json").write_text(json.dumps({n: ok for n, (_, ok) in docs.items()}, indent=2) + "\n")
    print(f"wrote {len(docs)} vectors to {OUT}")


if __name__ == "__main__":
    main()
