"""Truth-gated tailoring, the "plant a trap" demo, and the judge's resume parse."""

from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from pydantic import BaseModel
from sqlalchemy import func, or_, select

from sevasetu import clock
from sevasetu.agents import resume_parse, tailor
from sevasetu.db import models as m
from sevasetu.domain.eligibility import age_on
from sevasetu.engines.policy import MIN_TRUST

from .. import convert
from ..auth import demo_auth_enabled
from ..deps import DB, Caller, log_event, need

router = APIRouter(tags=["tailor"])

TRAP_PERSON, TRAP_OPP = "p-aarti", "demo-react"  # Aarti has no React; this posting asks for it


def _open_opps(db) -> list:
    now = clock.now()
    rows = db.execute(select(m.Opportunity, m.Org).join(m.Org, m.Org.id == m.Opportunity.org_id)
                      .where(or_(m.Opportunity.valid_through.is_(None), m.Opportunity.valid_through > now),
                             m.Opportunity.trust_score >= MIN_TRUST)).all()
    return [convert.opp(o, org) for o, org in rows if "prompt_injection" not in (o.trust_reasons or [])]


def _vocab(db) -> tuple[set[str], set[str]]:
    skills = {s for (s,) in db.execute(select(func.unnest(m.Opportunity.skills))).all() if s}
    orgs = set(db.scalars(select(m.Org.name)).all())
    return skills, orgs


def _facts(db, person_id: str) -> list:
    return [convert.fact(f) for f in db.scalars(select(m.Fact).where(m.Fact.person_id == person_id)
                                                .order_by(m.Fact.id)).all()]


def _run(request: Request, db, person: m.Person, opp):
    skills, orgs = _vocab(db)
    return tailor.tailor(request.app.state.llm, person.id, _facts(db, person.id), opp, skill_vocab=skills,
                         org_vocab=orgs, catalog=_open_opps(db), age=age_on(person.dob, clock.today()))


def _me(db, caller) -> m.Person:
    need(caller, "person")
    p = db.get(m.Person, caller.sub)
    if p is None:
        raise HTTPException(404, "no profile")
    return p


class TailorIn(BaseModel):
    opportunity_id: str


@router.post("/tailor")
def tailor_for_me(body: TailorIn, request: Request, db: DB, caller: Caller) -> dict:
    """Tailored resume bullets and cover note for one posting; every line cites facts and passed the gate."""
    p = _me(db, caller)
    got = convert.load_opp(db, body.opportunity_id)
    if got is None:
        raise HTTPException(404, "no such posting")
    return _run(request, db, p, got[1])


@router.post("/applications/{app_id}/tailor")
def tailor_application(app_id: str, request: Request, db: DB, caller: Caller) -> dict:
    """Same, for one of my applications; the pack is saved on the application."""
    p = _me(db, caller)
    row = db.get(m.Application, app_id)
    if row is None:
        raise HTTPException(404, "no such application")
    if row.person_id != p.id:
        log_event(db, "applicant", "access_denied", app_id, p, {"what": "tailor"})
        db.commit()
        raise HTTPException(403, "not your application")
    got = convert.load_opp(db, row.opportunity_id)
    out = _run(request, db, p, got[1])
    row.docs = {**(row.docs or {}), "tailored": {k: out[k] for k in ("resume", "cover_note", "gate", "pack")}}
    log_event(db, "career_agent", "application.tailored", row.id, p,
              {"path": out["path"], "kept": out["gate"]["kept"], "dropped": out["gate"]["dropped"]})
    db.commit()
    return out


@router.get("/demo/trap")
def trap_demo(request: Request, db: DB, person_id: str = TRAP_PERSON, opportunity_id: str = TRAP_OPP) -> dict:
    """Plain AI vs our agent on a posting that asks for a skill the person lacks. Demo helper (off with demo auth)."""
    if not demo_auth_enabled():
        raise HTTPException(404, "not found")
    p = db.get(m.Person, person_id)
    got = convert.load_opp(db, opportunity_id)
    if p is None or got is None:
        raise HTTPException(404, "no such person or posting")
    skills, orgs = _vocab(db)
    return tailor.trap(request.app.state.llm, p.id, _facts(db, p.id), got[1], skill_vocab=skills, org_vocab=orgs,
                       catalog=_open_opps(db), age=age_on(p.dob, clock.today()))


@router.post("/resume/parse")
async def parse_resume(request: Request, db: DB, file: Annotated[UploadFile, File()]) -> dict:
    """Judge demo: PDF -> guard -> blocks with boxes -> facts -> matches. Nothing is stored. Open on purpose."""
    data = await file.read(resume_parse.MAX_PDF_BYTES + 1)
    try:
        return resume_parse.parse(data, request.app.state.llm, _open_opps(db))
    except resume_parse.ResumeError as e:
        raise HTTPException(e.status, {"error": e.code, "message": e.message}) from e
