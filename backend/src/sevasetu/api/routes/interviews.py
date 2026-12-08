"""Application interview for stipend and paid projects: questions one at a time, a truth-gated draft, then Apply.

POST /interviews {opportunity_id}              409 interview_not_needed for unpaid projects
GET  /interviews/{id}
POST /interviews/{id}/answer {question_id, answer}
POST /interviews/{id}/draft                    409 interview_incomplete until every question has an answer
POST /interviews/{id}/apply                    409 interview_incomplete until drafted
Adults: the application is created as submitted. Teens: it waits in needs_approval for the parent (parent_pending).
Nothing is sent without the volunteer's click on Apply.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from sevasetu import clock
from sevasetu.agents import interview
from sevasetu.db import models as m
from sevasetu.domain.application import Actor, Application, State, idempotency_key
from sevasetu.domain.eligibility import age_on, can_apply
from sevasetu.engines.guard import scan_text
from sevasetu.services import move, new_application

from .. import convert, matching
from ..deps import DB, Caller, log_event, need
from .tailor import _facts, _vocab

router = APIRouter(prefix="/interviews", tags=["interviews"])


def _err(code: int, error: str, message: str) -> HTTPException:
    return HTTPException(code, {"error": error, "message": message})


def _person(db, caller) -> m.Person:
    need(caller, "person")
    p = db.get(m.Person, caller.sub)
    if p is None:
        raise HTTPException(404, "no profile")
    return p


def _mine(db, caller, iid: str) -> tuple[m.Person, m.Interview]:
    p = _person(db, caller)
    row = db.get(m.Interview, iid)
    if row is None or row.person_id != p.id:
        raise HTTPException(404, "no such interview")
    return p, row


def _split(row: m.Interview) -> tuple[list[dict], list[dict]]:
    return ([q for q in row.questions if not q.get("skipped")], [q for q in row.questions if q.get("skipped")])


def _out(row: m.Interview) -> dict:
    asked, skipped = _split(row)
    return interview.view(row, asked, skipped)


def _gate_person(db, p: m.Person, orow: m.Opportunity, org: m.Org) -> None:
    """Teens: verified posters only, and the parent must have approved the account first."""
    teen = age_on(p.dob, clock.today()) < 18
    if teen and not matching.poster_ok(org):
        raise _err(403, "teen_unverified_poster", "under-18s can only join verified posters' projects")
    ok, why = can_apply(convert.person(p), convert.opp(orow, org), clock.today(), convert.active_consent(db, p))
    if not ok:
        if why == "waiting_for_parent":
            raise _err(409, "parent_approval_required", "a parent must approve your account first")
        raise HTTPException(403, {"error": why})


class StartIn(BaseModel):
    opportunity_id: str


@router.post("", status_code=201)
def start(body: StartIn, db: DB, caller: Caller) -> dict:
    p = _person(db, caller)
    r = db.execute(select(m.Opportunity, m.Org).join(m.Org, m.Org.id == m.Opportunity.org_id)
                   .where(m.Opportunity.id == body.opportunity_id)).first()
    if r is None or r[0].type != "project" or r[0].review_flags:
        raise HTTPException(404, "no such project")
    o, org = r
    if o.pay_kind == "unpaid":
        raise _err(409, "interview_not_needed", "unpaid projects take a plain Apply; no interview")
    _gate_person(db, p, o, org)
    live = db.scalars(select(m.Interview).where(m.Interview.person_id == p.id, m.Interview.opportunity_id == o.id,
                                                m.Interview.status.in_(["open", "drafted"]))).first()
    if live:
        return _out(live)
    facts = [convert.fact(f) for f in db.scalars(select(m.Fact).where(m.Fact.person_id == p.id)
                                                 .order_by(m.Fact.id)).all()]
    asked, skipped = interview.build(facts=facts, opp=convert.opp(o, org), pay_kind=o.pay_kind,
                                     pay_amount=o.pay_amount_inr, schedule=o.schedule or {},
                                     availability=p.availability or {}, is_teen=age_on(p.dob, clock.today()) < 18)
    row = m.Interview(id=f"int-{uuid.uuid4().hex[:12]}", person_id=p.id, opportunity_id=o.id,
                      questions=[*asked, *({**s, "skipped": True} for s in skipped)], answers={}, status="open",
                      created_at=clock.now(), updated_at=clock.now())
    db.add(row)
    log_event(db, "career_agent", "interview.started", row.id, p, {"opportunity_id": o.id, "asked": len(asked),
                                                                    "skipped": len(skipped)})
    db.commit()
    return _out(row)


@router.get("/{iid}")
def get(iid: str, db: DB, caller: Caller) -> dict:
    return _out(_mine(db, caller, iid)[1])


class AnswerIn(BaseModel):
    question_id: str
    answer: Annotated[str, Field(min_length=1, max_length=500)]


@router.post("/{iid}/answer")
def answer(iid: str, body: AnswerIn, db: DB, caller: Caller) -> dict:
    p, row = _mine(db, caller, iid)
    if row.status not in ("open", "drafted"):
        raise _err(409, "interview_closed", f"this interview is already {row.status}")
    asked, _ = _split(row)
    if body.question_id not in {q["id"] for q in asked}:
        raise HTTPException(404, "no such question")
    rep = scan_text(body.answer, source="interview_answer")
    if rep.hostile:
        log_event(db, "applicant", "guard.refused_answer", row.id, p, {"flags": rep.hostile_flags})
        db.commit()
        raise HTTPException(422, {"error": "instructions_not_allowed", "flags": rep.hostile_flags})
    row.answers = {**(row.answers or {}), body.question_id: rep.visible_text.strip()}
    row.status, row.draft, row.updated_at = "open", None, clock.now()  # changing an answer voids an old draft
    db.commit()
    return _out(row)


@router.post("/{iid}/draft")
def make_draft(iid: str, db: DB, caller: Caller) -> dict:
    p, row = _mine(db, caller, iid)
    if row.status not in ("open", "drafted"):
        raise _err(409, "interview_closed", f"this interview is already {row.status}")
    asked, _ = _split(row)
    missing = [q["id"] for q in asked if not (row.answers or {}).get(q["id"])]
    if missing:
        raise _err(409, "interview_incomplete", f"answer every question first ({len(missing)} left)")
    o, org = db.get(m.Opportunity, row.opportunity_id), None
    org = db.get(m.Org, o.org_id)
    skills, orgs = _vocab(db)
    row.draft = interview.draft(person_id=p.id, facts=_facts(db, p.id), opp=convert.opp(o, org), questions=asked,
                                answers=row.answers or {}, skill_vocab=skills, org_vocab=orgs)
    row.status, row.updated_at = "drafted", clock.now()
    log_event(db, "career_agent", "interview.drafted", row.id, p,
              {"lines": len(row.draft["lines"]), "dropped": len(row.draft["dropped"])})
    db.commit()
    return _out(row)


@router.post("/{iid}/apply")
def apply(iid: str, db: DB, caller: Caller) -> dict:
    p, row = _mine(db, caller, iid)
    if row.status in ("applied", "sent_to_parent"):
        return _out(row)
    if row.status != "drafted" or not row.draft:
        raise _err(409, "interview_incomplete", "write the draft first (POST /interviews/{id}/draft)")
    o = db.get(m.Opportunity, row.opportunity_id)
    org = db.get(m.Org, o.org_id)
    _gate_person(db, p, o, org)
    if o.valid_through and o.valid_through <= clock.now():
        raise _err(409, "closed", "this project has closed")
    key = idempotency_key(p.id, o.id, None)
    if db.scalars(select(m.Application).where(m.Application.idempotency_key == key)).first():
        raise _err(409, "already_applied", "you already have an application for this project")
    teen = age_on(p.dob, clock.today()) < 18
    fact_ids = list(db.scalars(select(m.Fact.id).where(m.Fact.person_id == p.id)).all())
    docs = {"fact_ids": fact_ids, "interview_id": row.id, "draft": row.draft, "answers": row.answers,
            "parent_pending": teen}
    app = Application(id=f"app-{uuid.uuid4().hex[:12]}", person_id=p.id, opportunity_id=o.id, idempotency_key=key,
                      mode="manual")
    arow = new_application(db, app, docs)
    if teen:  # waits for the parent to approve this specific project (and its payment)
        move(db, arow, app, State.queued, Actor.career_agent, person=p)
        move(db, arow, app, State.needs_approval, Actor.career_agent, "waiting for parent", person=p)
        row.status = "sent_to_parent"
    else:
        move(db, arow, app, State.submitted, Actor.applicant, person=p)
        row.status = "applied"
    row.application_id, row.updated_at = arow.id, clock.now()
    log_event(db, "applicant", "interview.applied", row.id, p, {"application_id": arow.id, "teen": teen})
    db.commit()
    return _out(row)
