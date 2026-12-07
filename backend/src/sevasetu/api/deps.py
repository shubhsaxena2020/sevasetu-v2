"""Shared dependencies: DB session, caller identity, role checks, event logging, ledger appends."""

import hashlib
import json
import os
import uuid
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from sevasetu import clock
from sevasetu.db import models as m
from sevasetu.domain.records import LedgerEntry, LedgerKind
from sevasetu.engines import ledger

from .auth import AuthError, Principal, verify


def get_db(request: Request) -> Iterator[Session]:
    """Routes commit explicitly; anything not committed is rolled back here."""
    db: Session = request.app.state.sessionmaker()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


DB = Annotated[Session, Depends(get_db)]


def _principal(authorization: Annotated[str | None, Header()] = None) -> Principal | None:
    if not authorization:
        return None
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "use: Authorization: Bearer <token>")
    try:
        return verify(token)
    except AuthError as e:
        raise HTTPException(401, str(e)) from e


def current(p: Annotated[Principal | None, Depends(_principal)]) -> Principal:
    if p is None:
        raise HTTPException(401, "sign in first")
    return p


MaybeCaller = Annotated[Principal | None, Depends(_principal)]
Caller = Annotated[Principal, Depends(current)]


def need(p: Principal, *roles: str) -> None:
    if p.role not in roles:
        raise HTTPException(403, f"needs role {' or '.join(roles)}")


def is_minor(person: m.Person) -> bool:
    from sevasetu.domain.eligibility import age_on

    return age_on(person.dob, clock.today()) < 18


def log_event(db: Session, actor: str, kind: str, subject_id: str, person: m.Person | None = None,
              payload: dict | None = None, **cols) -> None:
    """Append to the event log. Rows about under-18s carry minor=true and never reach training."""
    body = payload or {}
    db.add(m.EventRow(id=uuid.uuid4().hex, ts=clock.now(), actor=actor, kind=kind, subject_id=subject_id,
                      person_id=person.id if person else None, minor=bool(person and is_minor(person)),
                      payload=body, payload_hash=hashlib.sha256(json.dumps(body, sort_keys=True,
                                                                           default=str).encode()).hexdigest(),
                      **cols))


def ledger_append(db: Session, kind: LedgerKind, commitment: str) -> LedgerEntry:
    """Append one entry. A transaction-scoped advisory lock serialises writers so seq never forks."""
    db.execute(text("SELECT pg_advisory_xact_lock(724001)"))
    last = db.scalars(select(m.LedgerEntryRow).order_by(m.LedgerEntryRow.seq.desc()).limit(1)).first()
    prev = [LedgerEntry(seq=last.seq, prev_hash=last.prev_hash, entry_hash=last.entry_hash,
                        kind=LedgerKind(last.kind), commitment=last.commitment, ts=last.ts)] if last else []
    e = ledger.append(prev, kind, commitment, clock.now())
    db.add(m.LedgerEntryRow(seq=e.seq, prev_hash=e.prev_hash, entry_hash=e.entry_hash, kind=e.kind.value,
                            commitment=e.commitment, ts=e.ts))
    return e


def issuer_key():
    """Credential signing key. SEVASETU_ISSUER_SEED (64 hex chars) in production; a fixed,
    clearly labelled development key otherwise."""
    seed = os.environ.get("SEVASETU_ISSUER_SEED")
    raw = bytes.fromhex(seed) if seed else hashlib.sha256(b"sevasetu-dev-issuer-key-not-for-production").digest()
    return ledger.key_from_seed(raw), bool(seed)
