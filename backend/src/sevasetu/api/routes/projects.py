"""Organisation side of volunteer projects: post, watch the window, close early, hire, fill.

A project is an Opportunity (type volunteering, lane native). Its application window is
posted_at .. valid_through. Reviewers see aliases (C-XXXXX), never names; the hire route takes the alias.
"""

import uuid
from datetime import timedelta

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select

from sevasetu import clock
from sevasetu.db import models as m
from sevasetu.domain.application import Actor, State
from sevasetu.domain.opportunity import Apply, Lane, Location, Opportunity, OppType, Org, Source
from sevasetu.domain.project import LEVELS, OrgKind, Requirements
from sevasetu.engines import scam
from sevasetu.engines.policy import MIN_TRUST
from sevasetu.services import close_due, close_window, fill, move

from .. import convert
from ..deps import DB, Caller, log_event, need
from .postings import _owned, _pool

router = APIRouter(tags=["projects"])
NATIVE_SOURCE = "native"


class ProjectIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description_md: str = Field("", max_length=8000)
    requirements: Requirements = Requirements()
    slots: int = Field(1, ge=1, le=1000)
    city: str | None = None
    district: str | None = None
    state: str | None = None
    remote: bool = False
    schedule: dict = {}  # e.g. {"hours_per_week": 6, "start": "...", "end": "..."}
    min_age: int = 15
    hazardous: bool = False
    window_hours: int = Field(24, ge=1, le=720)

    @field_validator("min_age")
    @classmethod
    def _age(cls, v: int) -> int:
        if v not in (15, 18):
            raise ValueError("min_age must be 15 or 18")
        return v


def _criteria(req: Requirements) -> list[dict]:
    """Rubric v1: must-have skills count double; weight grows with the level asked for."""
    out = [{"id": f"sk-{i}", "text": f"{s.name} (about {LEVELS[s.level]} level)", "kind": "must" if s.must else "nice",
            "weight": float(s.level) * (2 if s.must else 1), "evidence_types": []} for i, s in enumerate(req.skills, 1)]
    return out or [{"id": "fit", "text": "Relevant experience or motivation for this project", "kind": "nice",
                    "weight": 1.0, "evidence_types": []}]


def _ensure_source(db) -> None:
    if db.get(m.Source, NATIVE_SOURCE) is None:
        db.add(m.Source(id=NATIVE_SOURCE, lane="native", allowed_actions=["auto_apply", "rank", "coach"],
                        licence="posted by the organisation on this platform"))
        db.flush()


@router.post("/projects", status_code=201)
def create(body: ProjectIn, db: DB, caller: Caller) -> dict:
    need(caller, "poster", "organiser")
    org = db.get(m.Org, caller.org_id) if caller.org_id else None
    if org is None:
        raise HTTPException(403, "your token has no organisation")
    now = clock.now()
    window = timedelta(hours=body.window_hours)
    pid = f"proj-{uuid.uuid4().hex[:10]}"
    skills = [s.name for s in body.requirements.skills]
    try:
        dom = Opportunity(id=pid, type=OppType.volunteering, lane=Lane.native, source=Source(id=NATIVE_SOURCE),
                          title=body.title, org=Org(id=org.id, name=org.name, verified=org.verified,
                                                    trust_tier=org.trust_tier, kind=org.kind),
                          description_md=body.description_md, skills=skills, min_age=body.min_age,
                          hazardous=body.hazardous, apply=Apply(mode="native"), location=Location(remote=body.remote))
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    trust = scam.assess(dom)
    if "prompt_injection" in trust.reasons or trust.score < MIN_TRUST:
        raise HTTPException(422, {"error": "posting_rejected", "reasons": trust.reasons,
                                  "message": "this text looks like a scam or contains instructions aimed at AI agents"})
    _ensure_source(db)
    db.add(m.Opportunity(
        id=pid, type="volunteering", lane="native", source_id=NATIVE_SOURCE, org_id=org.id, title=body.title,
        description_md=body.description_md, skills=skills, city=body.city or org.city, district=body.district,
        state=body.state or org.state, remote=body.remote, schedule=body.schedule, min_age=body.min_age,
        hazardous=body.hazardous, comp={"kind": "unpaid"}, posted_at=now, valid_through=now + window,
        last_seen_at=now, apply={"mode": "native"}, trust_score=trust.score, trust_reasons=trust.reasons,
        window_status="open", requirements=body.requirements.model_dump(mode="json"), slots=body.slots))
    db.flush()
    db.add(m.Rubric(id=f"rubric-{pid}-v1", opportunity_id=pid, version=1, criteria=_criteria(body.requirements),
                    disallowed=["college", "graduation year", "age", "gender"], approved_by=caller.sub))
    log_event(db, "poster", "project.created", pid, payload={"org": org.id, "slots": body.slots,
                                                             "window_hours": body.window_hours})
    db.commit()
    return view(db, db.get(m.Opportunity, pid))


def view(db, o: m.Opportunity) -> dict:
    counts = dict(db.execute(select(m.Application.state, func.count()).where(m.Application.opportunity_id == o.id)
                             .group_by(m.Application.state)).all())
    left = int((o.valid_through - clock.now()).total_seconds()) if o.valid_through and o.window_status == "open" else 0
    return {"id": o.id, "title": o.title, "description_md": o.description_md, "org_id": o.org_id,
            "window_status": o.window_status, "posted_at": o.posted_at, "closes_at": o.valid_through,
            "seconds_left": max(left, 0), "slots": o.slots, "hired": counts.get("accepted", 0),
            "offered": counts.get("offered", 0), "applicants": counts, "requirements": o.requirements,
            "city": o.city, "district": o.district, "state": o.state, "remote": o.remote, "schedule": o.schedule,
            "min_age": o.min_age, "hazardous": o.hazardous, "trust": {"score": o.trust_score, "reasons": o.trust_reasons}}


@router.get("/projects/mine")
def mine(db: DB, caller: Caller) -> list[dict]:
    need(caller, "poster", "organiser")
    close_due(db, caller.org_id)
    db.commit()
    rows = db.scalars(select(m.Opportunity).where(m.Opportunity.org_id == caller.org_id, m.Opportunity.lane == "native",
                                                  m.Opportunity.type == "volunteering")
                      .order_by(m.Opportunity.posted_at.desc())).all()
    return [view(db, o) for o in rows]


@router.get("/projects/{opp_id}")
def one(opp_id: str, db: DB, caller: Caller) -> dict:
    o = _owned(db, caller, opp_id)
    close_due(db, o.org_id)
    db.commit()
    return view(db, o)


@router.get("/projects/{opp_id}/candidates")
def candidates(opp_id: str, db: DB, caller: Caller) -> dict:
    """Everyone still in the running, by alias. Names are never shown here."""
    o = _owned(db, caller, opp_id)
    rubric = convert.latest_rubric(db, o.id)
    pool = _pool(db, o.id, rubric.version if rubric else 1)
    ranks = {r.application_id: r for r in db.scalars(select(m.RankResultRow)
                                                     .where(m.RankResultRow.application_id.in_([a.id for a in pool.values()]))).all()}
    out = [{"alias": al, "state": a.state, "rank": getattr(ranks.get(a.id), "rank", None),
            "chat_open": a.state in ("shortlisted", "advanced", "offered", "accepted")} for al, a in pool.items()]
    out.sort(key=lambda r: (r["rank"] is None, r["rank"] or 0, r["alias"]))
    return {"opportunity_id": o.id, "window_status": o.window_status, "candidates": out}


@router.post("/projects/{opp_id}/close")
def close_early(opp_id: str, db: DB, caller: Caller) -> dict:
    o = _owned(db, caller, opp_id)
    if o.window_status != "open":
        raise HTTPException(409, {"error": "not_open", "status": o.window_status})
    out = close_window(db, o, "closed_early")
    db.commit()
    return out


@router.post("/projects/{opp_id}/candidates/{alias}/hire")
def hire(opp_id: str, alias: str, db: DB, caller: Caller) -> dict:
    o = _owned(db, caller, opp_id)
    if o.window_status == "open":
        raise HTTPException(409, {"error": "window_open", "message": "close the application window first"})
    if o.window_status == "filled":
        raise HTTPException(409, {"error": "project_filled"})
    rubric = convert.latest_rubric(db, o.id)
    row = _pool(db, o.id, rubric.version if rubric else 1).get(alias)
    if row is None:
        raise HTTPException(404, "no candidate with that alias in the current pool")
    _, app = convert.load_application(db, row.id)
    person = db.get(m.Person, row.person_id)
    if row.state == State.submitted.value:
        move(db, row, app, State.viewed, Actor.poster, person=person)
    move(db, row, app, State.offered, Actor.poster, "hire", person=person)
    db.add(m.Message(id=f"msg-{uuid.uuid4().hex[:12]}", application_id=row.id, sender="system", sender_id="system",
                     body=f"You have been offered a place on {o.title}", flags=[], created_at=clock.now()))
    db.commit()
    return {"alias": alias, "state": row.state}


@router.post("/projects/{opp_id}/fill")
def fill_now(opp_id: str, db: DB, caller: Caller) -> dict:
    """Stop hiring now: the window closes if needed, and everyone not hired is closed."""
    o = _owned(db, caller, opp_id)
    if o.window_status == "filled":
        raise HTTPException(409, {"error": "project_filled"})
    out = fill(db, o, "filled_by_organisation")
    db.commit()
    return out


# ---- organisation profile ------------------------------------------------------------------

class OrgIn(BaseModel):
    kind: OrgKind | None = None
    city: str | None = Field(None, max_length=80)
    state: str | None = Field(None, max_length=80)


def _org_view(o: m.Org) -> dict:
    return {"id": o.id, "name": o.name, "kind": o.kind, "city": o.city, "state": o.state, "verified": o.verified,
            "verified_by": o.verified_by}


def _my_org(db, caller) -> m.Org:
    need(caller, "poster", "organiser")
    o = db.get(m.Org, caller.org_id) if caller.org_id else None
    if o is None:
        raise HTTPException(404, "no organisation on this token")
    return o


@router.get("/org/me")
def org_me(db: DB, caller: Caller) -> dict:
    return _org_view(_my_org(db, caller))


@router.patch("/org/me")
def org_patch(body: OrgIn, db: DB, caller: Caller) -> dict:
    o = _my_org(db, caller)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(o, k, v.value if isinstance(v, OrgKind) else v)  # verified is admin-only: not settable here
    log_event(db, "poster", "org.profile_updated", o.id, payload=body.model_dump(exclude_none=True, mode="json"))
    db.commit()
    return _org_view(o)


class VerifyIn(BaseModel):
    verified_by: str = Field(min_length=2, max_length=120)  # e.g. "NGO Darpan", ".gov.in domain"


@router.post("/admin/orgs/{org_id}/verify")
def verify_org(org_id: str, body: VerifyIn, db: DB, caller: Caller) -> dict:
    need(caller, "admin")
    o = db.get(m.Org, org_id)
    if o is None:
        raise HTTPException(404, "no such organisation")
    o.verified, o.verified_by = True, body.verified_by
    o.trust_tier = max(o.trust_tier, 2)
    log_event(db, "admin", "org.verified", o.id, payload={"verified_by": body.verified_by})
    db.commit()
    return _org_view(o)
