"""Aadhaar Secure QR check, demo edition.

Real Secure QR data is signed by UIDAI; here the QR payload is signed with our own TEST key and
every result says test_data=True, so nothing can pass for a real Aadhaar check. The full
12-digit number exists only inside the QR the person scans: we keep the last 4 digits (masked),
the date of birth, whether the signature was valid, and a hash of the payload.
"""

import hashlib
import json
from datetime import date

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from sevasetu.domain.people import AadhaarCheck
from sevasetu.engines.ledger import b64u, b64u_dec

TEST_KEY = Ed25519PrivateKey.from_private_bytes(hashlib.sha256(b"sevasetu-TEST-aadhaar-qr-key").digest())


class QRError(ValueError):
    pass


def make_test_qr(name: str, dob: date, number: str, key: Ed25519PrivateKey = TEST_KEY) -> str:
    """Build a mock-signed QR string for demos and tests (clearly labelled test data)."""
    digits = "".join(ch for ch in number if ch.isdigit())
    if len(digits) != 12:
        raise QRError("an Aadhaar number has 12 digits")
    body = json.dumps({"name": name, "dob": dob.isoformat(), "uid": digits, "test": True},
                      sort_keys=True, separators=(",", ":")).encode()
    return f"{b64u(body)}.{b64u(key.sign(body))}"


def verify_qr(qr: str, key: Ed25519PrivateKey = TEST_KEY) -> tuple[AadhaarCheck, str]:
    """Returns (check to store, name for display only). Raises QRError if unreadable or forged."""
    try:
        body_b64, sig_b64 = qr.strip().split(".")
        body = b64u_dec(body_b64)
        key.public_key().verify(b64u_dec(sig_b64), body)
        data = json.loads(body)
        digits, dob = str(data["uid"]), date.fromisoformat(data["dob"])
    except InvalidSignature as e:
        raise QRError("signature does not verify") from e
    except (ValueError, KeyError, TypeError) as e:
        raise QRError("not a readable Aadhaar QR") from e
    if len(digits) != 12 or not digits.isdigit():
        raise QRError("bad Aadhaar number in QR")
    check = AadhaarCheck(masked_number=f"XXXX-XXXX-{digits[-4:]}", dob=dob, signature_valid=True,
                         test_data=bool(data.get("test", True)), payload_hash=hashlib.sha256(body).hexdigest())
    return check, str(data.get("name", ""))
