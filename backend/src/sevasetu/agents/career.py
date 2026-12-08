"""Career Agent (concept v3): one pass over the open projects under the person's mandate.

retrieve (projects only, nothing held for review) -> match (engines/match.py: skills 40 + interests 20 +
availability 20 + location 20, plus hard rules) -> policy engine (plain code, every skip has a reason) -> budget
(greedy + exploration with logged propensity) -> act:
  unpaid + verified poster + adult  -> apply by itself, within caps
  stipend / paid                    -> suggest the application interview
  unverified poster                 -> ask for approval ("Poster not verified")
  teen                              -> suggestions only, the teen presses Apply
Every step is written to agent_steps so the X-ray view can replay the run.
"""

import uuid
from datetime import timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from sevasetu import clock
from sevasetu.api import convert, matching
from sevasetu.db import models as m
from sevasetu.domain.application import Actor, Application, State, idempotency_key
from sevasetu.domain.eligibility import tier
from sevasetu.domain.people import Tier
from sevasetu.engines import policy
from sevasetu.services import move, new_application

POOL_SIZE = 26
EXTRA_SKIPPED = 8  # projects that broke a hard rule but are shown in the X-ray with their reason
# What the person stands to gain from one outcome: paid work is worth more than a one-off unpaid drive, so it is
# the high-stakes kind that asks for a click when the mandate sets approval_above.
VALUE = {"paid": 1.6, "stipend": 1.3, "unpaid": 1.0}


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
    ctx = matching.person_ctx(db, person_row)
    step("plan", "mandate", version=mandate.version, causes=[c.value for c in mandate.causes],
         pay_pref=mandate.pay_pref.value, min_match=round(mandate.min_fit * 100),
         caps={"daily": mandate.cap_daily, "weekly": mandate.cap_weekly, "per_poster": mandate.cap_per_org},
         profile={"district": ctx.district, "state": ctx.state, "interests": ctx.interests,
                  "availability": ctx.availability, "travel_radius": ctx.travel_radius})

    rows = db.execute(
        select(m.Opportunity, m.Org).join(m.Org, m.Org.id == m.Opportunity.org_id)
        .where(m.Opportunity.type == "project", func.cardinality(m.Opportunity.review_flags) == 0,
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
        mt = matching.match_for(ctx, o)
        scored.append((mt, o.id, o, org))
    # viable matches first (best score, native copy first among equals), then a few that broke a hard rule so the
    # X-ray shows why; the other copies of one posting collapse into the representative
    scored.sort(key=lambda t: (t[0].skip_reason is not None, -t[0].score, t[2].lane != "native", t[1]))
    top, rep, copies = [], {}, {}
    skipped_in_pool = 0
    for t in scored:
        cluster = t[2].dedup_cluster_id or t[2].id
        if cluster not in rep:
            hard = t[0].skip_reason is not None
            if hard and (skipped_in_pool >= EXTRA_SKIPPED or len(top) >= pool_size + EXTRA_SKIPPED):
                continue
            rep[cluster] = t[1]
            skipped_in_pool += hard
            top.append(t)
        else:
            copies.setdefault(rep[cluster], []).append(t[1])
        if len(top) >= pool_size + EXTRA_SKIPPED:
            break
    step("tool", "retrieve", considered=len(rows), already_applied=len(applied_ids), shortlisted_for_policy=len(top),
         copies_collapsed=sum(len(v) for v in copies.values()), collapsed_into=copies,
         match="skills 40 + interests 20 + availability 20 + location 20; hard rules: schedule overlap, hours, "
               "travel radius, remote-only")

    cands = []
    for mt, _, o, org in top:
        dom = convert.opp(o, org)
        fit = round(mt.score / 100, 3)
        # prior until the learning loop has enough data; shown as an estimate everywhere
        cands.append(policy.Candidate(dom, fit=fit, p_response=round(0.15 + 0.5 * fit, 3),
                                      value=VALUE.get(o.pay_kind, 1.0),
                                      duplicate=(o.dedup_cluster_id or o.id) in applied_clusters,
                                      pay_kind=o.pay_kind, poster_kind=org.kind, poster_verified=bool(org.verified),
                                      cause_area=o.cause_area, match=mt))
    digest = policy.run(person, consent, mandate, cands, _counters(db, person_row.id), today, now, seed=seed)
    by_id = {c.opp.id: c for c in cands}
    groups = ("applied", "needs_approval", "interview_suggested", "teen_suggested", "skipped")
    for d in [d for g in groups for d in digest[g]]:
        step("policy", d.opp_id, action=d.action, reason=d.reason, ev=round(d.ev, 3), fit=by_id[d.opp_id].fit,
             propensity=d.propensity, approval_reason=d.approval_reason,
             match=by_id[d.opp_id].match.model_dump(mode="json") if by_id[d.opp_id].match else None)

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

    org_of = {o.id: org for _, _, o, org in top}

    def brief(ds):
        out = []
        for d in ds:
            c = by_id[d.opp_id]
            out.append({"opportunity_id": d.opp_id, "title": c.opp.title, "reason": d.reason,
                        "ev": round(d.ev, 3), "fit": c.fit, "propensity": d.propensity,
                        "apply_url": c.opp.apply.url, "pay_kind": c.pay_kind,
                        "poster": matching.poster(org_of[d.opp_id]),
                        "match": c.match.model_dump(mode="json") if c.match else None,
                        "approval_reason": d.approval_reason})
        return out

    out = {"run_id": run_id, "policy_version": digest["policy_version"], "mandate_version": mandate.version,
           "applied": brief(digest["applied"]), "needs_approval": brief(digest["needs_approval"]),
           "interview_suggested": brief(digest["interview_suggested"]), "skipped": brief(digest["skipped"]),
           "applications": created, "estimates_note": "match and response chance are estimates, not promises"}
    if tier(person, today) is Tier.teen:
        out["teen_suggested"] = brief(digest["teen_suggested"])
    step("output", "digest", applied=len(digest["applied"]), needs_approval=len(digest["needs_approval"]),
         interview_suggested=len(digest["interview_suggested"]), teen_suggested=len(digest["teen_suggested"]),
         skipped=len(digest["skipped"]))
    db.add_all(steps)
    run_row = db.get(m.AgentRun, run_id)
    run_row.finished_at, run_row.digest = clock.now(), out
    return out
