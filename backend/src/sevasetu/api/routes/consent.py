"""Parent approval for 15-17 year-olds (PLAN E8).

teen: POST /consents                    -> pending consent + one-time parent link
parent: GET  /consents/link/{token}     -> plain-English summary
parent: POST /consents/link/{token}/decide   (Aadhaar QR for parent and teen; approve or decline)
parent: POST /consents/link/{token}/withdraw (as easy as giving consent; freezes applying)

Email sending is not wired: the API returns the link so the demo (or a later mailer) can deliver it.
Only a hash of the link token is stored. Aadhaar: masked number + DOB + verification result only.
"""

import hashlib
import secrets
import uuid
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from sevasetu import clock
from sevasetu.db import models as m
from sevasetu.domain.eligibility import age_on
from sevasetu.domain.records import LedgerKind
from sevasetu.engines import ledger
from sevasetu.engines.aadhaar import QRError, verify_qr

from ..deps import DB, Caller, ledger_append, log_event, need

router = APIRouter(prefix="/consents", tags=["consent"])

CONSENT_TEXT_VERSION = "consent-1"
CONSENT_TEXT = (
    "I am the parent or legal guardian of this young person. I allow them to use the platform with the "
    "same access as an adult: applying (including through their own Career Agent), the coach, teams and "
    "credentials. Hazardous work and postings limited to 18+ stay blocked. Their activity is never used "
    "to train models or for advertising. Payments for paid gigs go to my account. I can withdraw at any "
    "time from this same link.")
CONSENT_TEXT_HASH = hashlib.sha256(CONSENT_TEXT.encode()).hexdigest()
LINK_TTL = timedelta(hours=72)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class RequestIn(BaseModel):
    # EmailStr rejects reserved TLDs (.test) that the demo data uses; a syntactic check is enough here.
    parent_email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s.]+$")


@router.post("", status_code=201)
def request_consent(body: RequestIn, db: DB, caller: Caller) -> dict:
    need(caller, "person")
    p = db.get(m.Person, caller.sub)
    if p is None:
        raise HTTPException(404, "no profile")
    age = age_on(p.dob, clock.today())
    if not 15 <= age <= 17:
        raise HTTPException(409, "parent approval is only for ages 15-17")
    token = secrets.token_urlsafe(32)
    c = m.Consent(id=f"consent-{uuid.uuid4().hex[:12]}", teen_id=p.id, status="pending", requested_at=clock.now(),
                  link_token_hash=_hash(token), link_expires_at=clock.now() + LINK_TTL,
                  evidence={"parent_email": body.parent_email})
    db.add(c)
    log_event(db, "applicant", "consent.requested", c.id, p)
    db.commit()
    return {"consent_id": c.id, "status": "pending", "parent_link": f"/consent/{token}", "token": token,
            "delivery": "not_sent: no mailer configured; hand the link to the parent"}


def _by_token(db, token: str) -> m.Consent:
    c = db.scalars(select(m.Consent).where(m.Consent.link_token_hash == _hash(token))).first()
    if c is None:
        raise HTTPException(404, "link not recognised")
    return c


@router.get("/link/{token}")
def summary(token: str, db: DB) -> dict:
    c = _by_token(db, token)
    teen = db.get(m.Person, c.teen_id)
    return {"consent_id": c.id, "status": c.status, "teen_age": age_on(teen.dob, clock.today()),
            "text": CONSENT_TEXT, "text_version": CONSENT_TEXT_VERSION,
            "expires_at": c.link_expires_at, "needs": ["parent_aadhaar_qr", "teen_aadhaar_qr"],
            "note": "Demo uses test Aadhaar QR data signed with our own key."}


class DecideIn(BaseModel):
    decision: Literal["approve", "decline"]
    parent_qr: str | None = Field(None, max_length=4000)
    teen_qr: str | None = Field(None, max_length=4000)


@router.post("/link/{token}/decide")
def decide(token: str, body: DecideIn, request: Request, db: DB) -> dict:
    c = _by_token(db, token)
    if c.status != "pending":
        raise HTTPException(409, f"already {c.status}")
    if c.link_expires_at and c.link_expires_at < clock.now():
        raise HTTPException(410, "link expired; the teen can send a new one")
    teen = db.get(m.Person, c.teen_id)
    today = clock.today()
    evidence = {**(c.evidence or {}), "ip": request.client.host if request.client else "unknown",
                "user_agent": request.headers.get("user-agent", "")[:300],
                "consent_text_version": CONSENT_TEXT_VERSION, "consent_text_hash": CONSENT_TEXT_HASH,
                "link_token_id": c.link_token_hash[:16], "decided_at": clock.now().isoformat()}
    if body.decision == "decline":
        c.status, c.evidence = "declined", evidence
        log_event(db, "parent", "consent.declined", c.id, teen)
        db.commit()
        return {"consent_id": c.id, "status": "declined"}
    if not body.parent_qr or not body.teen_qr:
        raise HTTPException(422, "approval needs both Aadhaar QRs")
    try:
        parent_check, _ = verify_qr(body.parent_qr)
        teen_check, _ = verify_qr(body.teen_qr)
    except QRError as e:
        raise HTTPException(422, f"Aadhaar QR: {e}") from e
    if age_on(parent_check.dob, today) < 18:
        raise HTTPException(422, "the approving parent must be 18 or older")
    if teen_check.dob != teen.dob:
        raise HTTPException(422, "the teen's Aadhaar date of birth does not match the profile")
    salt = secrets.token_bytes(16)
    evidence["commitment_salt"] = salt.hex()  # lives with the personal data; deleting it shreds the commitment
    commitment = ledger.commit({"consent_id": c.id, "teen_id": c.teen_id, "status": "approved",
                                "text_hash": CONSENT_TEXT_HASH, "parent": parent_check.payload_hash,
                                "teen": teen_check.payload_hash}, salt)
    entry = ledger_append(db, LedgerKind.consent, commitment)
    c.status, c.evidence, c.ledger_seq = "approved", evidence, entry.seq
    c.parent_check, c.teen_check = parent_check.model_dump(mode="json"), teen_check.model_dump(mode="json")
    c.link_expires_at = None  # the link stays usable for withdrawal only
    teen.guardian_consent_id = c.id
    log_event(db, "parent", "consent.approved", c.id, teen, {"ledger_seq": entry.seq})
    db.commit()
    return {"consent_id": c.id, "status": "approved", "ledger_seq": entry.seq,
            "parent_check": {"masked_number": parent_check.masked_number, "test_data": parent_check.test_data},
            "teen_check": {"masked_number": teen_check.masked_number, "test_data": teen_check.test_data}}


@router.post("/link/{token}/withdraw")
def withdraw(token: str, db: DB) -> dict:
    c = _by_token(db, token)
    if c.status != "approved":
        raise HTTPException(409, f"nothing to withdraw (status {c.status})")
    c.status, c.withdrawn_at = "withdrawn", clock.now()
    teen = db.get(m.Person, c.teen_id)
    entry = ledger_append(db, LedgerKind.consent, ledger.commit({"consent_id": c.id, "status": "withdrawn"},
                                                                bytes.fromhex(c.evidence["commitment_salt"])))
    log_event(db, "parent", "consent.withdrawn", c.id, teen, {"ledger_seq": entry.seq})
    db.commit()
    return {"consent_id": c.id, "status": "withdrawn", "ledger_seq": entry.seq}


# --- the parent approves one specific paid project (concept v3) ----------------------------------------------


def _pending_projects(db, c: m.Consent):
    rows = db.execute(select(m.Application, m.Opportunity, m.Org)
                      .join(m.Opportunity, m.Opportunity.id == m.Application.opportunity_id)
                      .join(m.Org, m.Org.id == m.Opportunity.org_id)
                      .where(m.Application.person_id == c.teen_id, m.Application.state == "needs_approval")
                      .order_by(m.Application.created_at)).all()
    return [r for r in rows if (r[0].docs or {}).get("parent_pending")]


def _live_link(db, token: str) -> m.Consent:
    c = _by_token(db, token)
    if c.status != "approved":
        raise HTTPException(409, {"error": "consent_not_approved",
                                  "message": "approve your child's account first; then you can approve projects"})
    return c


@router.get("/link/{token}/projects")
def pending_projects(token: str, db: DB) -> dict:
    """Paid and stipend projects the teen has asked to join and that wait for this parent."""
    from .. import matching

    c = _live_link(db, token)
    return {"consent_id": c.id, "projects": [
        {"application_id": a.id, "opportunity_id": o.id, "title": o.title, "poster": matching.poster(org),
         "pay_kind": o.pay_kind, "pay_amount_inr": o.pay_amount_inr,
         "note": "Payment for this project goes to your account."} for a, o, org in _pending_projects(db, c)]}


class ProjectDecideIn(BaseModel):
    approve: bool


@router.post("/link/{token}/projects/{application_id}/decide")
def decide_project(token: str, application_id: str, body: ProjectDecideIn, db: DB) -> dict:
    from sevasetu.domain.application import Actor, State
    from sevasetu.services import move

    from .. import convert

    c = _live_link(db, token)
    got = convert.load_application(db, application_id)
    if got is None or got[0].person_id != c.teen_id or not (got[0].docs or {}).get("parent_pending") \
            or got[0].state != "needs_approval":
        raise HTTPException(404, "no such project waiting for you")
    row, app = got
    teen = db.get(m.Person, c.teen_id)
    salt = secrets.token_bytes(16)
    commitment = ledger.commit({"consent_id": c.id, "application_id": row.id, "decision": body.approve}, salt)
    entry = ledger_append(db, LedgerKind.consent, commitment)
    row.docs = {**(row.docs or {}), "parent_pending": False,
                "parent_decision": {"approved": body.approve, "ledger_seq": entry.seq, "salt": salt.hex(),
                                    "at": clock.now().isoformat()}}
    if body.approve:
        move(db, row, app, State.submitted, Actor.applicant, "approved by parent", person=teen)
    else:
        move(db, row, app, State.skipped, Actor.applicant, "parent declined this project", person=teen)
    iv = db.scalars(select(m.Interview).where(m.Interview.application_id == row.id)).first()
    if iv:
        iv.status = "applied" if body.approve else "abandoned"
    log_event(db, "parent", "consent.project_approved" if body.approve else "consent.project_declined", row.id, teen,
              {"consent_id": c.id, "ledger_seq": entry.seq})
    db.commit()
    return {"application_id": row.id, "state": row.state, "approved": body.approve, "ledger_seq": entry.seq}
