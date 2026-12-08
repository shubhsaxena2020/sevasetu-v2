"""Poster side: rubric, blind ranking, decisions. Reviewers see aliases (C-XXXXX), never names or ids.

The Ranking Agent only recommends shortlist or hold; a human makes every move, and only a human
can decline (the state machine and a DB CHECK both enforce it).
"""

import uuid
from datetime import UTC, date, datetime, time
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import delete, func, select

from sevasetu import clock
from sevasetu.db import models as m
from sevasetu.domain.application import Actor, State
from sevasetu.domain.opportunity import Apply, ApplyMode, Comp, Lane, Location, OppType, Source
from sevasetu.domain.opportunity import Opportunity as DomainOpp
from sevasetu.domain.opportunity import Org as DomainOrg
from sevasetu.domain.project import CauseArea, Days, Mode, PayKind
from sevasetu.domain.ranking import Criterion
from sevasetu.engines import calibration, fairness, labour, llm_evidence, ranker, scam
from sevasetu.engines.guard import scan_text
from sevasetu.engines.policy import MIN_TRUST
from sevasetu.services import move

from .. import convert
from ..deps import DB, Caller, log_event, need

router = APIRouter(prefix="/postings", tags=["postings"])
POOL_STATES = ("submitted", "viewed", "held", "shortlisted", "advanced")


def _owned(db, caller, opp_id: str) -> m.Opportunity:
    need(caller, "poster", "organiser")
    o = db.get(m.Opportunity, opp_id)
    if o is None:
        raise HTTPException(404, "no such posting")
    if o.org_id != caller.org_id:
        raise HTTPException(403, "not your organisation's posting")
    return o


def _pool(db, opp_id: str, rubric_version: int) -> dict[str, m.Application]:
    apps = db.scalars(select(m.Application).where(m.Application.opportunity_id == opp_id,
                                                  m.Application.state.in_(POOL_STATES))).all()
    return {ranker.alias(a.id, rubric_version): a for a in apps}


class RubricIn(BaseModel):
    criteria: list[Criterion] = Field(min_length=1, max_length=12)
    disallowed: list[str] = ["college", "graduation year", "age", "gender"]


@router.put("/{opp_id}/rubric")
def set_rubric(opp_id: str, body: RubricIn, db: DB, caller: Caller) -> dict:
    o = _owned(db, caller, opp_id)
    for c in body.criteria:
        low = c.text.lower()
        if any(d.lower() in low for d in body.disallowed):
            raise HTTPException(422, f"criterion '{c.id}' scores a disallowed attribute")
    v = (db.scalar(select(func.max(m.Rubric.version)).where(m.Rubric.opportunity_id == o.id)) or 0) + 1
    rid = f"rubric-{o.id}-v{v}"
    db.add(m.Rubric(id=rid, opportunity_id=o.id, version=v, criteria=[c.model_dump(mode="json") for c in body.criteria],
                    disallowed=body.disallowed, approved_by=caller.sub))
    log_event(db, "poster", "rubric.set", rid, payload={"version": v})
    db.commit()
    return {"id": rid, "version": v}


def _flags(docs: dict) -> list[str]:
    """Guard flags recorded at ingest; documents stored before the guard existed are scanned now."""
    flags = list(docs.get("guard_flags", []))
    if "hidden_text" in docs:
        rep = scan_text(docs["hidden_text"], source="document:hidden", hidden=True)
        flags += ["hidden_text"] + [f for f in rep.hostile_flags if f not in flags]
    return sorted(set(flags))


def _blind(r: dict) -> dict:
    return {k: v for k, v in r.items() if k != "application_id"}


@router.post("/{opp_id}/rank")
def rank(opp_id: str, request: Request, db: DB, caller: Caller) -> dict:
    o = _owned(db, caller, opp_id)
    rubric = convert.latest_rubric(db, o.id)
    if rubric is None:
        raise HTTPException(409, "set a rubric first")
    pool = _pool(db, o.id, rubric.version)
    llm = request.app.state.llm
    cands, paths = [], {}
    for a in pool.values():
        ids = (a.docs or {}).get("fact_ids", [])
        facts = [convert.fact(f) for f in db.scalars(select(m.Fact).where(m.Fact.id.in_(ids))).all()]
        ev, meta = llm_evidence.extract(llm, rubric, facts)
        paths[meta["path"]] = paths.get(meta["path"], 0) + 1
        cands.append(ranker.Candidate(a.id, ev, _flags(a.docs or {})))
    results = ranker.rank_pool(rubric, cands, calibration.default(), prompt_hash=llm_evidence.EVIDENCE_PROMPT.hash if paths.get("llm") else None)
    db.execute(delete(m.RankResultRow).where(m.RankResultRow.application_id.in_([a.id for a in pool.values()]),
                                             m.RankResultRow.rubric_version == rubric.version))
    for r in results:
        db.add(m.RankResultRow(application_id=r.application_id, rubric_version=r.rubric_version,
                               model_version=r.model_version, score_raw=r.score_raw, qualifying_pct=r.qualifying_pct,
                               ci_low=r.ci_low, ci_high=r.ci_high, rank=r.rank, recommendation=r.recommendation,
                               body=r.model_dump(mode="json")))
    log_event(db, "system", "ranking.run", o.id, payload={"n": len(results), "paths": paths},
              model_version=results[0].model_version if results else None)
    db.commit()
    return {"opportunity_id": o.id, "rubric_version": rubric.version, "n": len(results), "evidence_paths": paths,
            "results": [_blind(r.model_dump(mode="json")) for r in results],
            "note": "Recommendations only. Qualifying % is an estimate with a range."}


@router.get("/{opp_id}/ranking")
def ranking(opp_id: str, db: DB, caller: Caller) -> dict:
    o = _owned(db, caller, opp_id)
    rubric = convert.latest_rubric(db, o.id)
    if rubric is None:
        return {"opportunity_id": o.id, "results": []}
    pool = _pool(db, o.id, rubric.version)
    rows = db.scalars(select(m.RankResultRow).where(m.RankResultRow.application_id.in_([a.id for a in pool.values()]),
                                                    m.RankResultRow.rubric_version == rubric.version)
                      .order_by(m.RankResultRow.rank)).all()
    out = []
    for r in rows:
        body = _blind(r.body)
        body["state"] = next(a.state for a in pool.values() if a.id == r.application_id)
        out.append(body)
    return {"opportunity_id": o.id, "rubric_version": rubric.version, "results": out}


@router.post("/{opp_id}/probe/name-swap")
def probe_name_swap(opp_id: str, db: DB, caller: Caller) -> dict:
    """Fairness probe: swap name, gender and college across the pool and rank again with (1) our blind
    ranker, which must not move, and (2) a labelled naive baseline that leaks them, which does. Read-only."""
    o = _owned(db, caller, opp_id)
    rubric = convert.latest_rubric(db, o.id)
    if rubric is None:
        raise HTTPException(409, "set a rubric first")
    pool = _pool(db, o.id, rubric.version)
    if len(pool) < 2:
        raise HTTPException(409, "the probe needs at least two applicants")
    cands = []
    for a in pool.values():
        ids = (a.docs or {}).get("fact_ids", [])
        facts = [convert.fact(f) for f in db.scalars(select(m.Fact).where(m.Fact.id.in_(ids))).all()]
        ev, _ = llm_evidence.extract(None, rubric, facts)  # deterministic path: the probe must repeat exactly
        cands.append(ranker.Candidate(a.id, ev))
    out = fairness.name_swap(rubric, cands, calibration.default())
    log_event(db, "system", "probe.name_swap", o.id, payload={"n": out["n"], "blind_max": out["blind"]["max_rank_delta"],
                                                              "naive_max": out["naive_baseline"]["max_rank_delta"]})
    db.commit()
    return {"opportunity_id": o.id, "rubric_version": rubric.version, **out}


ACTION_TO_STATE = {"view": State.viewed, "shortlist": State.shortlisted, "hold": State.held,
                   "decline": State.declined, "advance": State.advanced, "offer": State.offered}


class DecisionIn(BaseModel):
    action: Literal["view", "shortlist", "hold", "decline", "advance", "offer"]
    reason_code: str | None = Field(None, max_length=80)


@router.post("/{opp_id}/candidates/{alias}/decision")
def decide(opp_id: str, alias: str, body: DecisionIn, db: DB, caller: Caller) -> dict:
    o = _owned(db, caller, opp_id)
    rubric = convert.latest_rubric(db, o.id)
    pool = _pool(db, o.id, rubric.version if rubric else 1)
    row = pool.get(alias)
    if row is None:
        raise HTTPException(404, "no candidate with that alias in the current pool")
    _, app = convert.load_application(db, row.id)
    person = db.get(m.Person, row.person_id)
    move(db, row, app, ACTION_TO_STATE[body.action], Actor.poster, body.reason_code, person=person)
    rec = db.scalars(select(m.RankResultRow.recommendation).where(m.RankResultRow.application_id == row.id)
                     .order_by(m.RankResultRow.id.desc()).limit(1)).first()
    if body.action in ("shortlist", "hold", "decline"):
        agent_says = rec or "none"
        overrode = rec is not None and not (rec == body.action or (rec == "hold" and body.action == "decline"))
        db.add(m.ReviewerActionRow(application_id=row.id, reviewer_id=caller.sub, action=body.action,
                                   reason_code=body.reason_code or "none", overrode_agent=overrode))
    else:
        agent_says, overrode = rec, False
    db.commit()
    return {"alias": alias, "state": row.state, "agent_recommended": agent_says, "overrode_agent": overrode}


# --- POST /postings: create a project (concept v3) --------------------------------------------------

SCAM_TEXT = {
    "asks_for_fee": "Asks volunteers to pay a fee or deposit.",
    "asks_for_id_or_otp": "Asks for ID numbers, OTPs or bank details.",
    "chat_app_only_contact": "Contact only through a chat app.",
    "earn_per_day_pitch": "Pitches daily earnings instead of describing a project.",
    "urgency_pressure": "Pressure to pay or join quickly.",
    "free_mail_company": "A company that contacts people from a free mail address.",
    "prompt_injection": "Contains hidden instructions aimed at AI systems.",
    "pay_far_above_benchmark": "Pay is far above what similar work pays.",
}


class ProjectIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field("", max_length=8000)
    cause_area: CauseArea
    pay_kind: PayKind = PayKind.unpaid
    pay_amount_inr: float | None = Field(None, ge=0, le=10_000_000)
    mode: Mode = Mode.onsite
    district: str | None = Field(None, max_length=80)
    state: str | None = Field(None, max_length=80)
    start: date | None = None
    end: date | None = None
    hours_per_week: float | None = Field(None, ge=0, le=60)
    days: Days = Days.any
    team_min: int | None = Field(None, ge=1, le=200)
    team_max: int | None = Field(None, ge=1, le=200)
    roles: list[str] = Field(default_factory=list, max_length=12)
    skills: list[str] = Field(default_factory=list, max_length=15)
    min_age: Literal[15, 18] = 15
    hazardous: bool = False

    @model_validator(mode="after")
    def _dates_and_team(self) -> "ProjectIn":
        if self.start and self.end and self.end < self.start:
            raise ValueError("end must not be before start")
        if self.team_min and self.team_max and self.team_max < self.team_min:
            raise ValueError("team_max must not be below team_min")
        return self


def _native_source(db) -> str:
    sid = db.scalar(select(m.Source.id).where(m.Source.lane == "native").order_by(m.Source.id).limit(1))
    if sid is None:
        sid = "sevasetu-native"
        db.add(m.Source(id=sid, lane="native", allowed_actions=["auto_apply", "rank", "coach"],
                        licence="posted on SevaSetu"))
        db.flush()
    return sid


def _status(o: m.Opportunity) -> str:
    if o.trust_score < MIN_TRUST:
        return "blocked"
    return "held" if o.review_flags else "published"


@router.post("", status_code=201)
def create_project(body: ProjectIn, db: DB, caller: Caller) -> dict:
    need(caller, "poster", "organiser")
    org = db.get(m.Org, caller.org_id) if caller.org_id else None
    if org is None:
        raise HTTPException(403, "your sign-in is not tied to an organisation")
    if body.pay_kind != PayKind.unpaid and not (body.pay_amount_inr and body.pay_amount_inr > 0):
        raise HTTPException(422, {"error": "pay_amount_required",
                                  "message": "Stipend and paid projects must state the amount in rupees."})
    pay_amount = body.pay_amount_inr if body.pay_kind != PayKind.unpaid else None
    min_age = 18 if body.hazardous else body.min_age
    opp_id = f"proj-{uuid.uuid4().hex[:10]}"
    comp = Comp(kind="unpaid" if pay_amount is None else "stipend", min=pay_amount, max=pay_amount,
                period=None if pay_amount is None else "one_time")
    dom = DomainOpp(id=opp_id, type=OppType.project, lane=Lane.native, source=Source(id="native"), title=body.title,
                    org=DomainOrg(id=org.id, name=org.name, verified=org.verified, trust_tier=org.trust_tier),
                    description_md=body.description, skills=body.skills, comp=comp, min_age=min_age,
                    hazardous=body.hazardous, location=Location(district=body.district, state=body.state,
                                                                remote=body.mode == Mode.remote),
                    apply=Apply(mode=ApplyMode.native))
    trust = scam.assess(dom)
    if "asks_for_fee" in trust.reasons:
        log_event(db, "poster", "posting.fee_request_blocked", opp_id, payload={"org": org.id})
        db.commit()
        raise HTTPException(422, {"error": "fee_request_blocked", "reasons": [SCAM_TEXT["asks_for_fee"]],
                                  "message": "Projects that ask volunteers for money cannot be posted."})
    blocked = trust.score < MIN_TRUST
    labour_reasons = [] if blocked else labour.check(body.title, body.description, org.kind, body.pay_kind.value,
                                                     body.skills)
    flags = ["possible_unpaid_labour"] if labour_reasons else []
    team = None
    if body.team_min or body.team_max or body.roles:
        tmin = body.team_min or 1
        team = {"min": tmin, "max": body.team_max or max(tmin, len(body.roles) or 1), "roles": body.roles}
    now = clock.now()
    end_at = datetime.combine(body.end, time(23, 59), tzinfo=UTC) if body.end else None
    db.add(m.Opportunity(
        id=opp_id, type="project", lane="native", source_id=_native_source(db), external_id=opp_id, org_id=org.id,
        title=body.title, description_md=body.description, skills=body.skills, city=body.district,
        district=body.district, state=body.state, remote=body.mode == Mode.remote,
        schedule={"start": body.start.isoformat() if body.start else None,
                  "end": body.end.isoformat() if body.end else None,
                  "hours_per_week": body.hours_per_week, "days": body.days.value},
        min_age=min_age, hazardous=body.hazardous, comp=comp.model_dump(mode="json"), posted_at=now,
        valid_through=end_at, last_seen_at=now, apply={"mode": "native"}, team=team,
        trust_score=trust.score, trust_reasons=trust.reasons, pay_kind=body.pay_kind.value,
        pay_amount_inr=pay_amount, cause_area=body.cause_area.value, mode=body.mode.value, review_flags=flags))
    log_event(db, "poster", "posting.created", opp_id,
              payload={"org": org.id, "pay_kind": body.pay_kind.value, "flags": flags, "scam": trust.reasons})
    db.commit()
    if blocked:
        return {"id": opp_id, "status": "blocked", "review_flags": [],
                "reasons": [SCAM_TEXT.get(r, r) for r in trust.reasons]}
    return {"id": opp_id, "status": "held" if flags else "published", "reasons": labour_reasons,
            "review_flags": flags}
