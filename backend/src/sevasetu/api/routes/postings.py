"""Poster side: rubric, blind ranking, decisions. Reviewers see aliases (C-XXXXX), never names or ids.

The Ranking Agent only recommends shortlist or hold; a human makes every move, and only a human
can decline (the state machine and a DB CHECK both enforce it).
"""

from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select

from sevasetu.db import models as m
from sevasetu.domain.application import Actor, State
from sevasetu.domain.ranking import Criterion
from sevasetu.engines import calibration, fairness, llm_evidence, ranker
from sevasetu.engines.guard import scan_text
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
