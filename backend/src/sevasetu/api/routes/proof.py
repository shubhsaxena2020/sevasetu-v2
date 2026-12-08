"""Proof layer: issue and verify credentials, check the ledger chain.

Credentials are Ed25519-signed, VC 2.0 / Open Badges 3.0 shaped and "self-validated" (we are the
issuer; nobody certified us). Verification is public so a judge can scan the QR on their own phone.
The ledger stores commitments only. Rows are append-only in the DB (a trigger refuses UPDATE and
DELETE), so the tamper demo edits an in-memory copy and shows which entry verification flags.
"""

import base64
import json
import os
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select

from sevasetu import clock
from sevasetu.db import models as m
from sevasetu.domain.project import Assurance, assurance, badge
from sevasetu.domain.records import LedgerEntry, LedgerKind
from sevasetu.engines import ledger

from ..deps import DB, Caller, issuer_key, ledger_append, log_event, need
from .hours import COUNTED

router = APIRouter(tags=["proof"])
ISSUER = "did:web:sevasetu.example"
DEFAULT_VERIFY_BASE = "https://volunteer-verify.vercel.app/"


def public_verify_url(doc: dict) -> str:
    """Link to the public static verifier. The whole signed document rides in the URL fragment
    (#c=<base64url of the JSON>), which browsers never send to a server."""
    base = os.environ.get("SEVASETU_VERIFY_BASE", DEFAULT_VERIFY_BASE)
    raw = json.dumps(doc, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return f"{base}#c={base64.urlsafe_b64encode(raw).rstrip(b'=').decode()}"


class IssueIn(BaseModel):
    """Either the old body (person_id + hours, organiser only) or the v3 body (application_id: hours come from the
    poster-confirmed hours log, and the team role from the application)."""

    person_id: str | None = None
    application_id: str | None = None
    type: str = Field("ContributionCredential", pattern=r"^[A-Za-z]{3,60}$")
    achievement: str = Field(min_length=3, max_length=200)
    hours: float | None = Field(None, ge=0, le=500)
    skills: list[str] = Field(default_factory=list, max_length=10)
    team_role: str | None = Field(None, max_length=60)

    @model_validator(mode="after")
    def _one_subject(self) -> "IssueIn":
        if not (self.person_id or self.application_id):
            raise ValueError("give application_id (or person_id)")
        return self


EXTRA = ("confirmed_by", "assurance", "team_role", "hours")  # shown beside the signed document, never inside it


def _extras(doc: dict, kind: str | None, assured: str | None) -> dict:
    """What the API adds next to a credential: who confirmed it and what that is worth."""
    claims = (doc.get("credentialSubject") or {}).get("claims") or {}
    verified = assured == Assurance.verified_poster.value
    return {"confirmed_by": {"kind": kind, "verified": verified, "badge": badge(kind, verified)} if kind else None,
            "assurance": assured, "team_role": claims.get("teamRole"), "hours": claims.get("hours")}


def _resolve(db, body: IssueIn, caller) -> tuple[m.Person, m.Org | None, float | None, str | None, str | None]:
    """-> (person, confirming org, hours, team_role, application_id)."""
    if body.application_id is None:
        need(caller, "organiser")
        p = db.get(m.Person, body.person_id)
        if p is None:
            raise HTTPException(404, "no such person")
        return p, (db.get(m.Org, caller.org_id) if caller.org_id else None), body.hours, body.team_role, None
    need(caller, "poster", "organiser")
    a = db.get(m.Application, body.application_id)
    if a is None:
        raise HTTPException(404, "no such application")
    opp = db.get(m.Opportunity, a.opportunity_id)
    if caller.org_id != opp.org_id:
        raise HTTPException(403, "not your organisation's project")
    total = db.scalar(select(func.coalesce(func.sum(m.HoursLog.confirmed_hours), 0.0)).where(
        m.HoursLog.application_id == a.id, m.HoursLog.status.in_(COUNTED)))
    if not total:
        raise HTTPException(409, {"error": "no_confirmed_hours",
                                  "message": "Confirm some of the volunteer's logged hours before issuing a credential."})
    return (db.get(m.Person, a.person_id), db.get(m.Org, opp.org_id), round(float(total), 2),
            body.team_role or a.team_role, a.id)


@router.post("/credentials", status_code=201)
def issue(body: IssueIn, db: DB, caller: Caller) -> dict:
    """The poster confirms a contribution. The person gets a signed credential, a ledger entry and a fact they can
    link to applications; the fact counts as strong evidence only when a verified poster confirmed it."""
    p, org, hours, team_role, application_id = _resolve(db, body, caller)
    kind = org.kind if org else None
    assured = assurance(kind, org.verified).value if org else None
    key, production_key = issuer_key()
    claims = {"achievement": body.achievement, "hours": hours, "skills": body.skills,
              "organiser_org": caller.org_id}
    if application_id:  # v3: who confirmed it and the volunteer's role, inside the signed claims
        claims["confirmedBy"] = {"kind": kind, "verified": assured == Assurance.verified_poster.value}
        if team_role:
            claims["teamRole"] = team_role
    cred, doc = ledger.issue(claims, f"did:sevasetu:{p.id}", ISSUER, body.type, key, clock.now())
    if (old := db.get(m.CredentialRow, cred.id)) is not None:
        # The same contribution confirmed twice (the demo clock is pinned, so ids repeat): return the original.
        fact = db.scalars(select(m.Fact).where(m.Fact.evidence_ref == old.id)).first()
        return {"id": old.id, "ledger_seq": old.ledger_seq, "fact_id": fact.id if fact else None,
                "verify_url": f"/verify/credential/{old.id}", "issuer_key": ledger.public_b64u(key),
                "production_key": production_key, "already_issued": True,
                "public_verify_url": public_verify_url(old.document),
                **_extras(old.document, old.confirmed_by_kind, old.assurance)}
    entry = ledger_append(db, LedgerKind.credential, ledger.sha256_hex(ledger.canonical(
        {"credential_id": cred.id, "claims_hash": cred.claims_hash})))
    db.add(m.CredentialRow(id=cred.id, subject_did=cred.subject_did, person_id=p.id, issuer=ISSUER, type=body.type,
                           claims_hash=cred.claims_hash, signature=cred.signature, document=doc, ledger_seq=entry.seq,
                           assurance=assured, confirmed_by_kind=kind))
    # The old body keeps its old behaviour (always a verified-credential fact); v3 weighs the poster.
    strong = application_id is None or assured == Assurance.verified_poster.value
    fact_id = f"f-{p.id}-cred-{uuid.uuid4().hex[:6]}"
    label = "verified credential" if strong else "credential from an unverified poster"
    db.add(m.Fact(id=fact_id, person_id=p.id, kind="credential", value=f"{body.achievement} ({label})",
                  source="verified_credential" if strong else "document", evidence_ref=cred.id, confidence=1.0))
    log_event(db, "organiser", "credential.issued", cred.id, p, {"ledger_seq": entry.seq, "assurance": assured})
    db.commit()
    return {"id": cred.id, "ledger_seq": entry.seq, "fact_id": fact_id, "verify_url": f"/verify/credential/{cred.id}",
            "issuer_key": ledger.public_b64u(key), "production_key": production_key,
            "public_verify_url": public_verify_url(doc), **_extras(doc, kind, assured)}


@router.get("/credentials/{cred_id}")
def get_credential(cred_id: str, db: DB) -> dict:
    """The signed document, plus `confirmed_by`, `assurance`, `team_role`, `hours` beside it. Those are not part of
    what was signed: POST /verify/credential ignores them, and /public-url carries the clean document."""
    c = db.get(m.CredentialRow, cred_id)
    if c is None:
        raise HTTPException(404, "no such credential")
    return {**c.document, **_extras(c.document, c.confirmed_by_kind, c.assurance)}


@router.get("/credentials/{cred_id}/public-url")
def get_public_verify_url(cred_id: str, db: DB) -> dict:
    """The clean signed document, base64 in the link: extra fields beside it would not be part of what was signed."""
    c = db.get(m.CredentialRow, cred_id)
    if c is None:
        raise HTTPException(404, "no such credential")
    return {"id": c.id, "public_verify_url": public_verify_url(c.document)}


def _verify(doc: dict, db) -> dict:
    key, production_key = issuer_key()
    ok = ledger.verify_credential(doc, ledger.public_b64u(key))
    row = db.get(m.CredentialRow, doc.get("id", "")) if isinstance(doc.get("id"), str) else None
    return {"valid_signature": ok, "issuer": (doc.get("issuer") or {}).get("id"),
            "known_to_us": row is not None, "revoked": bool(row and row.revoked_at),
            "in_ledger_seq": row.ledger_seq if row else None,
            "assurance": "self-validated by the issuer; not certified by a third party",
            "issuer_key_kind": "production" if production_key else "development"}


@router.get("/verify/credential/{cred_id}")
def verify_by_id(cred_id: str, db: DB) -> dict:
    c = db.get(m.CredentialRow, cred_id)
    if c is None:
        raise HTTPException(404, "no such credential")
    return _verify(c.document, db)


@router.post("/verify/credential")
def verify_document(doc: dict, db: DB) -> dict:
    """Paste any credential document; tampering with one character fails the signature.
    The extra fields GET /credentials/{id} adds beside the document are not signed, so they are ignored."""
    return _verify({k: v for k, v in doc.items() if k not in EXTRA}, db)


@router.get("/ledger/verify")
def verify_ledger(db: DB, tamper_seq: int | None = None) -> dict:
    """Re-hash the whole chain. tamper_seq edits that entry in an in-memory copy (the DB itself
    refuses edits) to show that verification points at exactly that entry."""
    rows = db.scalars(select(m.LedgerEntryRow).order_by(m.LedgerEntryRow.seq)).all()
    entries = [LedgerEntry(seq=r.seq, prev_hash=r.prev_hash, entry_hash=r.entry_hash, kind=LedgerKind(r.kind),
                           commitment=r.commitment, ts=r.ts) for r in rows]
    if tamper_seq is not None:
        for e in entries:
            if e.seq == tamper_seq:
                e.commitment = ledger.sha256_hex(b"tampered" + e.commitment.encode())
    bad = ledger.verify_chain(entries)
    hashes = [e.entry_hash for e in entries]
    return {"length": len(entries), "first_bad_seq": bad, "ok": bad is None,
            "head": hashes[-1] if hashes else ledger.GENESIS,
            "merkle_root": ledger.merkle_root(hashes) if hashes else None,
            "simulated_tamper_seq": tamper_seq,
            "entries": [{"seq": e.seq, "kind": e.kind.value, "entry_hash": e.entry_hash, "ts": e.ts}
                        for e in entries[-50:]]}
