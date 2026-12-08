"""Career Agent: one pass over the open postings under the person's mandate.

retrieve (mandate types, open) -> fit (skill overlap + family cosine, engines/fit.py) -> policy engine (plain code, every
skip has a reason) -> budget (greedy + exploration with logged propensity) -> act:
apply (native lane) / ask for approval / prepare a pack for external postings.
Every step is written to agent_steps so the X-ray view can replay the run.
"""

import uuid
from datetime import timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from sevasetu import clock
from sevasetu.api import convert
from sevasetu.db import models as m
from sevasetu.domain.application import Actor, Application, State, idempotency_key
from sevasetu.engines import policy
from sevasetu.engines.fit import fit as fit_score
from sevasetu.services import move, new_application

PROFILE_KINDS = {"skill", "project", "experience", "credential"}
POOL_SIZE = 26
# What the person stands to gain from one outcome: a paid role is worth more than a one-off drive, so
# it is the high-stakes kind (and a hackathon, which commits a team) that asks for a click when the mandate sets approval_above.
VALUE = {"job": 2.0, "internship": 1.6, "freelance": 1.4, "hackathon": 1.2}


class NoMandate(Exception):
    pass


def _counters(db: Session, person_id: str) -> policy.Counters:
    now = clock.now()
    rows = db.execute(
        select(m.ApplicationTransition.ts, m.Opportunity.org_id)
        .join(m.Application, m.Application.id == m.ApplicationTransition.application_id)
        .join(m.Opportunity, m.Opportunity.id == m.Application.opportunity_id)
        .where(m.Application.person_id == person_id, m.ApplicationTransition.to == "submitted",
               m.ApplicationTransition.actor.in_(["career_agent", "applicant"]),
               m.Application.mode.in_(["auto", "approved"]),
               m.ApplicationTransition.ts >= now - timedelta(days=7))).all()
    c = policy.Counters()
    for ts, org in rows:
        c.week += 1
        c.today += ts.date() == now.date()
        c.per_org[org] = c.per_org.get(org, 0) + 1
    return c


def run(db: Session, person_row: m.Person, pool_size: int = POOL_SIZE, seed: int = 0) -> dict:
    now, today = clock.now(), clock.today()
    mandate = convert.latest_mandate(db, person_row.id)
    if mandate is None:
        raise NoMandate("set a mandate first (PUT /me/mandate)")
    person, consent = convert.person(person_row), convert.active_consent(db, person_row)
    run_id = f"run-{uuid.uuid4().hex[:12]}"
    db.add(m.AgentRun(id=run_id, person_id=person_row.id, mandate_version=mandate.version, started_at=now))
    db.flush()
    steps: list[m.AgentStep] = []

    def step(kind: str, name: str, **detail):
        steps.append(m.AgentStep(run_id=run_id, seq=len(steps) + 1, kind=kind, name=name, detail=detail, ts=clock.now()))

    facts = db.scalars(select(m.Fact).where(m.Fact.person_id == person_row.id)).all()
    profile = [f.value for f in facts if f.kind in PROFILE_KINDS]
    step("plan", "mandate", version=mandate.version, types=mandate.types, min_fit=mandate.min_fit,
         caps={"daily": mandate.cap_daily, "weekly": mandate.cap_weekly, "per_org": mandate.cap_per_org})

    rows = db.execute(
        select(m.Opportunity, m.Org).join(m.Org, m.Org.id == m.Opportunity.org_id)
        .where(m.Opportunity.type.in_(mandate.types), m.Opportunity.window_status == "open",
               or_(m.Opportunity.valid_through.is_(None), m.Opportunity.valid_through > now))).all()
    applied = db.execute(select(m.Opportunity.id, func.coalesce(m.Opportunity.dedup_cluster_id, m.Opportunity.id))
                         .join(m.Application, m.Application.opportunity_id == m.Opportunity.id)
                         .where(m.Application.person_id == person_row.id)).all()
    applied_ids = {a for a, _ in applied}
    applied_clusters = {c for _, c in applied}
    scored = []
    for o, org in rows:
        if o.id in applied_ids:
            continue
        scored.append((fit_score(profile, list(o.skills or []), o.title), o.id, o, org))
    # native copy first among equals: the other copies of one posting collapse into it (one stays visible
    # as the skip when she already applied to that posting)
    scored.sort(key=lambda t: (-t[0], t[2].lane != "native", t[1]))
    top, rep, copies = [], {}, {}
    for t in scored:
        cluster = t[2].dedup_cluster_id or t[2].id
        if cluster not in rep:
            rep[cluster] = t[1]
            top.append(t)
        else:
            copies.setdefault(rep[cluster], []).append(t[1])
        if len(top) >= pool_size:
            break
    step("tool", "retrieve", considered=len(rows), already_applied=len(applied_ids), shortlisted_for_policy=len(top),
         copies_collapsed=sum(len(v) for v in copies.values()), collapsed_into=copies,
         fit="0.4 x skill-family cosine + 0.6 x skill-level overlap (profile vs posting skills)")

    cands = []
    for fit, _, o, org in top:
        dom = convert.opp(o, org)
        # prior until the learning loop has enough data; shown as an estimate everywhere
        cands.append(policy.Candidate(dom, fit=round(fit, 3), p_response=round(0.15 + 0.5 * fit, 3),
                                      value=VALUE.get(o.type, 1.0),
                                      duplicate=(o.dedup_cluster_id or o.id) in applied_clusters))
    digest = policy.run(person, consent, mandate, cands, _counters(db, person_row.id), today, now, seed=seed)
    by_id = {c.opp.id: c for c in cands}
    for d in digest["applied"] + digest["needs_approval"] + digest["ready_pack"] + digest["skipped"]:
        step("policy", d.opp_id, action=d.action, reason=d.reason, ev=round(d.ev, 3), fit=by_id[d.opp_id].fit,
             propensity=d.propensity)

    fact_ids = [f.id for f in facts]
    created = []
    for pos, d in enumerate(digest["applied"] + digest["needs_approval"], start=1):
        c = by_id[d.opp_id]
        app = Application(id=f"app-{uuid.uuid4().hex[:12]}", person_id=person_row.id, opportunity_id=d.opp_id,
                          idempotency_key=idempotency_key(person_row.id, d.opp_id, mandate.version),
                          mandate_version=mandate.version, mode="auto" if d.action == "apply" else "approved")
        row = new_application(db, app, {"fact_ids": fact_ids, "fit": c.fit, "ev": round(d.ev, 3)})
        cols = {"position": pos, "propensity": d.propensity, "policy_version": policy.POLICY_VERSION}
        move(db, row, app, State.queued, Actor.career_agent, person=person_row, **cols)
        if d.action == "apply":
            move(db, row, app, State.submitted, Actor.career_agent, person=person_row, **cols)
        else:
            move(db, row, app, State.needs_approval, Actor.career_agent, person=person_row, **cols)
        created.append({"application_id": row.id, "opportunity_id": d.opp_id, "state": row.state})

    def brief(ds):
        return [{"opportunity_id": d.opp_id, "title": by_id[d.opp_id].opp.title, "reason": d.reason,
                 "ev": round(d.ev, 3), "fit": by_id[d.opp_id].fit, "propensity": d.propensity,
                 "apply_url": by_id[d.opp_id].opp.apply.url} for d in ds]

    out = {"run_id": run_id, "policy_version": digest["policy_version"], "mandate_version": mandate.version,
           "applied": brief(digest["applied"]), "needs_approval": brief(digest["needs_approval"]),
           "ready_pack": brief(digest["ready_pack"]), "skipped": brief(digest["skipped"]),
           "applications": created, "estimates_note": "fit and response chance are estimates, not promises"}
    step("output", "digest", applied=len(digest["applied"]), needs_approval=len(digest["needs_approval"]),
         ready_pack=len(digest["ready_pack"]), skipped=len(digest["skipped"]))
    db.add_all(steps)
    run_row = db.get(m.AgentRun, run_id)
    run_row.finished_at, run_row.digest = clock.now(), out
    return out
