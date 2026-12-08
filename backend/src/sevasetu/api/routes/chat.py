"""Chat between an organisation and one applicant, plus the contact-request handshake.

A thread opens when the applicant is shortlisted (or advanced, offered, accepted). Until the volunteer
approves a contact request, phone numbers, emails and UPI ids are masked in every message. The
organisation sees the alias (C-XXXXX), never the name. Contact details come out of the identity vault
only through GET /threads/{id}/contact, and only after approval (plus parental consent for under-18s).
"""

import re
import uuid
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from sevasetu import clock
from sevasetu.db import models as m
from sevasetu.domain.records import LedgerKind
from sevasetu.engines import ledger, vault
from sevasetu.engines.guard import scan_text
from sevasetu.engines.ranker import alias as make_alias
from sevasetu.engines.scam import RULES as SCAM_RULES

from .. import convert
from ..deps import DB, Caller, is_minor, ledger_append, log_event, need

router = APIRouter(tags=["chat"])
OPEN_STATES = ("shortlisted", "advanced", "offered", "accepted")
HIDDEN = "[contact hidden until shared]"
_PHONE = re.compile(r"(?<!\d)(?:(?:\+|00)?91[\s\-]?)?[6-9](?:[\s\-]?\d){9}(?!\d)")
_EMAIL = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")
_UPI = re.compile(r"[\w.\-]{2,}@[A-Za-z][A-Za-z0-9]{1,}(?![\w.])")


def mask_contact(text: str) -> tuple[str, bool]:
    """Replace phone numbers, emails and UPI ids with a placeholder; says whether anything changed."""
    out = text
    for rx in (_EMAIL, _UPI, _PHONE):
        out = rx.sub(HIDDEN, out)
    return out, out != text


def _side(caller) -> str:
    return "applicant" if caller.role == "person" else "poster"


class Thread:
    def __init__(self, row: m.Application, opp: m.Opportunity, side: str):
        self.row, self.opp, self.side = row, opp, side


def _thread(db, caller, app_id: str, need_open: bool = True) -> Thread:
    """Load an application the caller is a party to; anyone else gets 403 (and it is logged)."""
    need(caller, "person", "poster", "organiser")
    row = db.get(m.Application, app_id)
    if row is None:
        raise HTTPException(404, "no such thread")
    opp = db.get(m.Opportunity, row.opportunity_id)
    mine = row.person_id == caller.sub if caller.role == "person" else opp.org_id == caller.org_id
    if not mine:
        log_event(db, _side(caller), "access_denied", app_id, payload={"what": "thread"})
        db.commit()
        raise HTTPException(403, "not your thread")
    if need_open and row.state not in OPEN_STATES:
        raise HTTPException(409, {"error": "chat_not_open", "state": row.state,
                                  "message": "chat opens once the volunteer is shortlisted"})
    return Thread(row, opp, _side(caller))


def _approved(db, app_id: str) -> m.ContactRequest | None:
    return db.scalars(select(m.ContactRequest).where(m.ContactRequest.application_id == app_id,
                                                     m.ContactRequest.status == "approved")
                      .order_by(m.ContactRequest.created_at.desc()).limit(1)).first()


def _system(db, app_id: str, body: str) -> None:
    db.add(m.Message(id=f"msg-{uuid.uuid4().hex[:12]}", application_id=app_id, sender="system", sender_id="system",
                     body=body, flags=[], created_at=clock.now()))


def _person_of(db, row) -> m.Person:
    return db.get(m.Person, row.person_id)


def _alias(db, row) -> str:
    rub = convert.latest_rubric(db, row.opportunity_id)
    return make_alias(row.id, rub.version if rub else 1)


def _msg(msg: m.Message, side: str, shared: bool) -> dict:
    body, hit = (msg.body, False) if shared else mask_contact(msg.body)
    flags = sorted({*msg.flags, *(["contact_masked"] if hit else [])})
    return {"id": msg.id, "sender": msg.sender, "mine": msg.sender == side, "body": body, "flags": flags,
            "created_at": msg.created_at, "read_at": msg.read_at}


# ---- threads and messages --------------------------------------------------------------------

@router.get("/threads")
def threads(db: DB, caller: Caller) -> list[dict]:
    need(caller, "person", "poster", "organiser")
    q = select(m.Application, m.Opportunity, m.Org).join(m.Opportunity, m.Opportunity.id == m.Application.opportunity_id) \
        .join(m.Org, m.Org.id == m.Opportunity.org_id).where(m.Application.state.in_(OPEN_STATES))
    q = q.where(m.Application.person_id == caller.sub) if caller.role == "person" else q.where(m.Opportunity.org_id == caller.org_id)
    side, out = _side(caller), []
    for row, opp, org in db.execute(q.order_by(m.Application.updated_at.desc())).all():
        last = db.scalars(select(m.Message).where(m.Message.application_id == row.id)
                          .order_by(m.Message.created_at.desc()).limit(1)).first()
        unread = db.scalar(select(func.count()).select_from(m.Message).where(
            m.Message.application_id == row.id, m.Message.sender != side, m.Message.read_at.is_(None))) or 0
        shared = _approved(db, row.id) is not None
        out.append({"application_id": row.id, "project_id": opp.id, "title": opp.title, "state": row.state,
                    "with": org.name if side == "applicant" else _alias(db, row), "unread": unread,
                    "contact_shared": shared,
                    "last_message": _msg(last, side, shared) if last else None})
    return out


@router.get("/threads/{app_id}/messages")
def messages(app_id: str, db: DB, caller: Caller) -> dict:
    t = _thread(db, caller, app_id)
    shared = _approved(db, app_id) is not None
    rows = db.scalars(select(m.Message).where(m.Message.application_id == app_id)
                      .order_by(m.Message.created_at, m.Message.id)).all()
    for r in rows:
        if r.sender not in (t.side, "system") and r.read_at is None:
            r.read_at = clock.now()
    db.commit()
    return {"application_id": app_id, "title": t.opp.title, "state": t.row.state, "contact_shared": shared,
            "with": _alias(db, t.row) if t.side == "poster" else db.get(m.Org, t.opp.org_id).name,
            "messages": [_msg(r, t.side, shared) for r in rows]}


class MessageIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


def _scan_flags(body: str) -> list[str]:
    """Prompt-injection and scam patterns are stored with the message, never silently dropped."""
    flags = list(scan_text(body, source="chat").hostile_flags)
    flags += [code for code, _, rx in SCAM_RULES if rx.search(body)]
    return sorted(set(flags))


@router.post("/threads/{app_id}/messages", status_code=201)
def send(app_id: str, body: MessageIn, db: DB, caller: Caller) -> dict:
    t = _thread(db, caller, app_id)
    flags = _scan_flags(body.body)
    shared = _approved(db, app_id) is not None
    text, hit = (body.body, False) if shared else mask_contact(body.body)
    if hit:
        flags.append("contact_masked")
    msg = m.Message(id=f"msg-{uuid.uuid4().hex[:12]}", application_id=app_id, sender=t.side, sender_id=caller.sub,
                    body=text, flags=sorted(set(flags)), created_at=clock.now())
    db.add(msg)
    log_event(db, t.side, "chat.message", app_id, _person_of(db, t.row), {"flags": msg.flags, "chars": len(text)})
    db.commit()
    return _msg(msg, t.side, shared)


# ---- contact requests ------------------------------------------------------------------------

class ContactRequestIn(BaseModel):
    fields: list[Literal["phone", "email", "whatsapp"]] = Field(min_length=1, max_length=3)
    note: str | None = Field(None, max_length=300)


def _cr_view(cr: m.ContactRequest, **extra) -> dict:
    return {"id": cr.id, "application_id": cr.application_id, "fields": cr.fields, "note": cr.note,
            "status": cr.status, "created_at": cr.created_at, "decided_at": cr.decided_at, **extra}


@router.post("/threads/{app_id}/contact-request", status_code=201)
def ask_contact(app_id: str, body: ContactRequestIn, db: DB, caller: Caller) -> dict:
    need(caller, "poster", "organiser")
    t = _thread(db, caller, app_id)
    pending = db.scalar(select(func.count()).select_from(m.ContactRequest).where(
        m.ContactRequest.application_id == app_id, m.ContactRequest.status == "pending"))
    if pending:
        raise HTTPException(409, {"error": "request_pending", "message": "wait for the volunteer to answer"})
    fields = sorted(set(body.fields))
    cr = m.ContactRequest(id=f"cr-{uuid.uuid4().hex[:12]}", application_id=app_id, requested_by=caller.sub,
                          fields=fields, note=mask_contact(body.note)[0] if body.note else None,
                          status="pending", created_at=clock.now())
    db.add(cr)
    _system(db, app_id, f"{db.get(m.Org, t.opp.org_id).name} asked for your {', '.join(fields)}. "
                        "Nothing is shared unless you approve.")
    log_event(db, "poster", "contact.requested", cr.id, _person_of(db, t.row), {"fields": fields})
    db.commit()
    return _cr_view(cr)


@router.get("/me/contact-requests")
def my_requests(db: DB, caller: Caller) -> list[dict]:
    need(caller, "person")
    rows = db.execute(select(m.ContactRequest, m.Opportunity, m.Org)
                      .join(m.Application, m.Application.id == m.ContactRequest.application_id)
                      .join(m.Opportunity, m.Opportunity.id == m.Application.opportunity_id)
                      .join(m.Org, m.Org.id == m.Opportunity.org_id)
                      .where(m.Application.person_id == caller.sub).order_by(m.ContactRequest.created_at.desc())).all()
    return [_cr_view(cr, project_id=o.id, title=o.title, org=org.name) for cr, o, org in rows]


def _own_request(db, caller, cr_id: str) -> tuple[m.ContactRequest, m.Application, m.Person]:
    need(caller, "person")
    cr = db.get(m.ContactRequest, cr_id)
    if cr is None:
        raise HTTPException(404, "no such request")
    row = db.get(m.Application, cr.application_id)
    if row.person_id != caller.sub:
        log_event(db, "applicant", "access_denied", cr.id, payload={"what": "contact_request"})
        db.commit()
        raise HTTPException(403, "not your request")
    return cr, row, db.get(m.Person, row.person_id)


class DecideIn(BaseModel):
    approve: bool


def _commit(cr: m.ContactRequest, status: str) -> str:
    return ledger.commit({"contact_request": cr.id, "application": cr.application_id, "fields": cr.fields,
                          "status": status}, vault.commit_salt(cr.id))


@router.post("/contact-requests/{cr_id}/decide")
def decide(cr_id: str, body: DecideIn, db: DB, caller: Caller) -> dict:
    cr, row, p = _own_request(db, caller, cr_id)
    if cr.status != "pending":
        raise HTTPException(409, {"error": "already_decided", "status": cr.status})
    if body.approve and is_minor(p):
        c = convert.active_consent(db, p)
        if c is None or c.status != "approved" or c.withdrawn_at is not None:
            raise HTTPException(403, {"error": "parent_consent_needed",
                                      "message": "a parent must approve before contact details are shared"})
    cr.status, cr.decided_at = ("approved" if body.approve else "declined"), clock.now()
    if body.approve:
        cr.ledger_seq = ledger_append(db, LedgerKind.consent, _commit(cr, "approved")).seq
        _system(db, row.id, f"The volunteer shared their {', '.join(cr.fields)} with you.")
    else:
        _system(db, row.id, "The volunteer chose not to share contact details for now.")
    log_event(db, "applicant", f"contact.{cr.status}", cr.id, p, {"fields": cr.fields, "ledger_seq": cr.ledger_seq})
    db.commit()
    return _cr_view(cr, ledger_seq=cr.ledger_seq)


@router.post("/contact-requests/{cr_id}/revoke")
def revoke(cr_id: str, db: DB, caller: Caller) -> dict:
    cr, row, p = _own_request(db, caller, cr_id)
    if cr.status != "approved":
        raise HTTPException(409, {"error": "not_approved", "status": cr.status})
    cr.status, cr.decided_at = "revoked", clock.now()
    cr.ledger_seq = ledger_append(db, LedgerKind.consent, _commit(cr, "revoked")).seq
    _system(db, row.id, "The volunteer stopped sharing contact details. Earlier messages are hidden again.")
    log_event(db, "applicant", "contact.revoked", cr.id, p, {"ledger_seq": cr.ledger_seq})
    db.commit()
    return _cr_view(cr, ledger_seq=cr.ledger_seq)


@router.get("/threads/{app_id}/contact")
def contact(app_id: str, db: DB, caller: Caller) -> dict:
    if caller.role not in ("poster", "organiser"):
        raise HTTPException(403, {"error": "contact_not_shared"})
    t = _thread(db, caller, app_id, need_open=False)
    cr = _approved(db, app_id)
    if cr is None:
        raise HTTPException(403, {"error": "contact_not_shared", "message": "the volunteer has not approved"})
    held = vault.read(db, t.row.person_id)
    out = {f: held.get(f) for f in cr.fields}
    log_event(db, "poster", "contact.viewed", cr.id, _person_of(db, t.row), {"fields": cr.fields})
    db.commit()
    return {"request_id": cr.id, "approved_at": cr.decided_at, "fields": out}


# ---- the volunteer keeps their own contact details ------------------------------------------

class ContactIn(BaseModel):
    name: str | None = Field(None, max_length=80)
    phone: str | None = Field(None, max_length=20)
    email: str | None = Field(None, max_length=254)
    whatsapp: str | None = Field(None, max_length=20)


@router.put("/me/contact")
def set_contact(body: ContactIn, db: DB, caller: Caller) -> dict:
    """Stored encrypted. Shared only when you approve a request; the organisation never sees it otherwise."""
    need(caller, "person")
    p = db.get(m.Person, caller.sub)
    if p is None:
        raise HTTPException(404, "no profile")
    on_file = vault.put(db, p.id, body.model_dump())
    log_event(db, "applicant", "vault.updated", p.id, p, {"fields": on_file})
    db.commit()
    return {"on_file": on_file}
