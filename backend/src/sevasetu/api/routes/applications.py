"""Applicant side: apply, list, withdraw, approve agent picks, Career Agent runs, coach."""

import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from sevasetu import clock
from sevasetu.agents import career, coach
from sevasetu.db import models as m
from sevasetu.domain.application import COACH_STATES, Actor, Application, State, idempotency_key
from sevasetu.domain.eligibility import can_apply
from sevasetu.domain.project import window_open
from sevasetu.engines.policy import MIN_TRUST
from sevasetu.services import fill_if_full, move, new_application

from .. import convert
from ..deps import DB, Caller, log_event, need

router = APIRouter(tags=["applications"])


def _person(db, caller) -> m.Person:
    need(caller, "person")
    p = db.get(m.Person, caller.sub)
    if p is None:
        raise HTTPException(404, "no profile")
    return p


def _own(db, caller, app_id: str, kind: str) -> tuple[m.Person, m.Application, Application]:
    """Load an application the caller owns. Anyone else gets 403, and the attempt is logged."""
    p = _person(db, caller)
    got = convert.load_application(db, app_id)
    if got is None:
        raise HTTPException(404, "no such application")
    row, app = got
    if row.person_id != p.id:
        log_event(db, "applicant", "access_denied", app_id, p, {"what": kind})
        db.commit()
        raise HTTPException(403, "not your application")
    return p, row, app


def view(row: m.Application, opp: m.Opportunity | None = None) -> dict:
    return {"id": row.id, "opportunity_id": row.opportunity_id, "title": opp.title if opp else None,
            "state": row.state, "mode": row.mode, "mandate_version": row.mandate_version,
            "created_at": row.created_at, "updated_at": row.updated_at,
            "coach_available": State(row.state) in COACH_STATES}


class ApplyIn(BaseModel):
    opportunity_id: str


@router.post("/applications", status_code=201)
def apply(body: ApplyIn, db: DB, caller: Caller) -> dict:
    p = _person(db, caller)
    got = convert.load_opp(db, body.opportunity_id)
    if got is None:
        raise HTTPException(404, "no such posting")
    orow, opp = got
    if opp.apply.mode.value != "native":
        raise HTTPException(409, {"error": "external_posting", "apply_url": opp.apply.url,
                                  "message": "this posting takes applications on its own site"})
    ok, why = can_apply(convert.person(p), opp, clock.today(), convert.active_consent(db, p))
    if not ok:
        raise HTTPException(403, {"error": why})
    if "prompt_injection" in opp.trust.reasons or opp.trust.score < MIN_TRUST:
        raise HTTPException(409, {"error": "posting_hidden", "reasons": opp.trust.reasons})
    if not window_open(orow.window_status, orow.valid_through, clock.now()):
        raise HTTPException(409, {"error": "window_closed", "closes_at": orow.valid_through.isoformat() if orow.valid_through else None,
                                  "message": "applications for this project have closed"})
    key = idempotency_key(p.id, opp.id, None)
    existing = db.scalars(select(m.Application).where(m.Application.idempotency_key == key)).first()
    if existing:
        return view(existing, orow)
    facts = db.scalars(select(m.Fact.id).where(m.Fact.person_id == p.id)).all()
    app = Application(id=f"app-{uuid.uuid4().hex[:12]}", person_id=p.id, opportunity_id=opp.id,
                      idempotency_key=key, mode="manual")
    row = new_application(db, app, {"fact_ids": list(facts)})
    move(db, row, app, State.submitted, Actor.applicant, person=p)
    db.commit()
    return view(row, orow)


@router.get("/applications")
def mine(db: DB, caller: Caller) -> list[dict]:
    p = _person(db, caller)
    rows = db.execute(select(m.Application, m.Opportunity).join(m.Opportunity)
                      .where(m.Application.person_id == p.id).order_by(m.Application.created_at.desc())).all()
    return [view(a, o) for a, o in rows]


@router.get("/applications/{app_id}")
def one(app_id: str, db: DB, caller: Caller) -> dict:
    _, row, app = _own(db, caller, app_id, "application")
    out = view(row, db.get(m.Opportunity, row.opportunity_id))
    out["history"] = [t.model_dump(mode="json") for t in app.history]
    out["fact_ids"] = (row.docs or {}).get("fact_ids", [])
    return out


class MoveIn(BaseModel):
    to: State
    reason: str | None = None


@router.post("/applications/{app_id}/move")
def applicant_move(app_id: str, body: MoveIn, db: DB, caller: Caller) -> dict:
    """The applicant's own moves: approve or skip an agent pick, withdraw, accept or refuse an offer."""
    p, row, app = _own(db, caller, app_id, "move")
    opp = db.get(m.Opportunity, row.opportunity_id)
    if body.to == State.accepted and opp.window_status == "filled":
        raise HTTPException(409, {"error": "project_filled", "message": "every place on this project is taken"})
    move(db, row, app, body.to, Actor.applicant, body.reason, person=p)
    if body.to == State.accepted:
        db.flush()
        fill_if_full(db, opp)
    db.commit()
    return view(row)


class LinkIn(BaseModel):
    fact_ids: list[str]


@router.post("/applications/{app_id}/facts")
def link_facts(app_id: str, body: LinkIn, db: DB, caller: Caller) -> dict:
    """Attach more of your own facts (for example a verified credential) to a live application."""
    p, row, app = _own(db, caller, app_id, "link_facts")
    if State(row.state) in {State.declined, State.withdrawn, State.closed, State.skipped, State.accepted}:
        raise HTTPException(409, "this application is finished; use the coach's simulation instead")
    owned = set(db.scalars(select(m.Fact.id).where(m.Fact.person_id == p.id, m.Fact.id.in_(body.fact_ids))).all())
    if owned != set(body.fact_ids):
        raise HTTPException(403, "you can only link your own facts")
    ids = list(dict.fromkeys([*(row.docs or {}).get("fact_ids", []), *body.fact_ids]))
    row.docs = {**(row.docs or {}), "fact_ids": ids}
    log_event(db, "applicant", "application.facts_linked", row.id, p, {"added": body.fact_ids})
    db.commit()
    return {"id": row.id, "fact_ids": ids}


@router.get("/applications/{app_id}/coach")
def coach_report(app_id: str, db: DB, caller: Caller) -> dict:
    p, row, app = _own(db, caller, app_id, "coach")
    if not app.coach_available:
        raise HTTPException(409, {"error": "coach_after_outcome", "state": row.state,
                                  "message": "the coach opens once the poster has made a decision"})
    out = coach.report(db, row)
    log_event(db, "system", "coach.viewed", row.id, p)
    db.commit()
    return out


class SimIn(BaseModel):
    add_fact_ids: list[str]


@router.post("/applications/{app_id}/coach/simulate")
def coach_simulate(app_id: str, body: SimIn, db: DB, caller: Caller) -> dict:
    """Re-run the same ranker on a sandbox copy with extra facts linked. Nothing is saved."""
    p, row, _ = _own(db, caller, app_id, "coach_simulate")
    owned = set(db.scalars(select(m.Fact.id).where(m.Fact.person_id == p.id, m.Fact.id.in_(body.add_fact_ids))).all())
    if owned != set(body.add_fact_ids):
        raise HTTPException(403, "you can only add your own facts")
    if convert.latest_rubric(db, row.opportunity_id) is None:
        raise HTTPException(409, "this posting has no rubric")
    return coach.simulate(db, row, body.add_fact_ids)


@router.post("/agent/run")
def agent_run(db: DB, caller: Caller) -> dict:
    p = _person(db, caller)
    try:
        out = career.run(db, p)
    except career.NoMandate as e:
        raise HTTPException(409, str(e)) from e
    db.commit()
    return out


@router.get("/agent/runs/{run_id}")
def agent_trace(run_id: str, db: DB, caller: Caller) -> dict:
    """The X-ray: every plan, tool, policy and output step of one run."""
    p = _person(db, caller)
    r = db.get(m.AgentRun, run_id)
    if r is None or r.person_id != p.id:
        raise HTTPException(404, "no such run")
    steps = db.scalars(select(m.AgentStep).where(m.AgentStep.run_id == run_id).order_by(m.AgentStep.seq)).all()
    return {"run_id": r.id, "started_at": r.started_at, "finished_at": r.finished_at, "digest": r.digest,
            "steps": [{"seq": s.seq, "kind": s.kind, "name": s.name, "detail": s.detail, "tokens_in": s.tokens_in,
                       "tokens_out": s.tokens_out, "latency_ms": s.latency_ms, "cost_inr": s.cost_inr}
                      for s in steps]}
