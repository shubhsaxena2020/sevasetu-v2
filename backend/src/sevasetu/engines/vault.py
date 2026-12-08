"""Identity vault: a person's name and contact details, encrypted with a per-person data key.

The data key is wrapped with a master key derived from SEVASETU_SECRET. `shred` destroys the wrapped key,
so the ciphertext left in identity_vault can never be read again (crypto-shredding). Rankers, the coach and
the agents never call `read`: only the person's own identity endpoint does.
"""

import hashlib
import json
import os
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy.orm import Session

from sevasetu import clock
from sevasetu.db import models as m

_SECRET = (os.environ.get("SEVASETU_SECRET") or secrets.token_hex(32)).encode()
_MASTER = hashlib.sha256(b"sevasetu-vault|" + _SECRET).digest()


def _wrap(key: bytes) -> bytes:
    nonce = secrets.token_bytes(12)
    return nonce + AESGCM(_MASTER).encrypt(nonce, key, b"person-key")


def _unwrap(blob: bytes) -> bytes:
    return AESGCM(_MASTER).decrypt(blob[:12], blob[12:], b"person-key")


def _key(db: Session, person_id: str, create: bool) -> bytes | None:
    row = db.get(m.PersonKey, person_id)
    if row is not None and (row.shredded_at or not row.wrapped_key):
        return None
    if row is None:
        if not create:
            return None
        key = secrets.token_bytes(32)
        db.add(m.PersonKey(person_id=person_id, wrapped_key=_wrap(key), created_at=clock.now()))
        db.flush()
        return key
    return _unwrap(row.wrapped_key)


def read(db: Session, person_id: str) -> dict:
    key, row = _key(db, person_id, False), db.get(m.IdentityVault, person_id)
    if key is None or row is None:
        return {}
    return json.loads(AESGCM(key).decrypt(row.nonce, row.ciphertext, person_id.encode()))


def put(db: Session, person_id: str, fields: dict) -> list[str]:
    """Merge `fields` into the person's vault row; returns the names now on file."""
    key = _key(db, person_id, True)
    if key is None:
        raise ValueError("this person's data was shredded")
    data = {**read(db, person_id), **{k: v for k, v in fields.items() if v}}
    nonce = secrets.token_bytes(12)
    blob = AESGCM(key).encrypt(nonce, json.dumps(data).encode(), person_id.encode())
    row = db.get(m.IdentityVault, person_id)
    if row is None:
        db.add(m.IdentityVault(person_id=person_id, nonce=nonce, ciphertext=blob, updated_at=clock.now()))
    else:
        row.nonce, row.ciphertext, row.updated_at = nonce, blob, clock.now()
    db.flush()
    return sorted(data)


def shredded(db: Session, person_id: str) -> bool:
    row = db.get(m.PersonKey, person_id)
    return row is not None and row.shredded_at is not None


def shred(db: Session, person_id: str) -> None:
    """Destroy the person's data key. The vault ciphertext stays but is unreadable from now on."""
    row = db.get(m.PersonKey, person_id)
    if row is None:
        row = m.PersonKey(person_id=person_id, created_at=clock.now())
        db.add(row)
    row.wrapped_key, row.shredded_at = None, clock.now()
    db.flush()
