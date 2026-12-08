"""Two analytics views, both computed live from the rows in the database:
  GET /me/skill-gaps       a seeker's best 1-3 skills to learn, with the postings each would unlock
  GET /analytics/coverage  seekers vs open postings per area (organisers and admins; small cells hidden)
"""

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import func, or_, select

from sevasetu import clock
from sevasetu.agents import tailor
from sevasetu.db import models as m
from sevasetu.domain.eligibility import age_on
from sevasetu.engines import coverage, skillgap
from sevasetu.engines.policy import MIN_TRUST

from ..deps import DB, Caller, need
from .tailor import _earn_catalog

router = APIRouter(tags=["analytics"])
LABEL = "Computed from the synthetic demo data in this database, not from real people or postings."


def _open_filter():
    return (or_(m.Opportunity.valid_through.is_(None), m.Opportunity.valid_through > clock.now()),
            m.Opportunity.trust_score >= MIN_TRUST, ~m.Opportunity.trust_reasons.contains(["prompt_injection"]))


@router.get("/me/skill-gaps")
def skill_gaps(db: DB, caller: Caller) -> dict:
    need(caller, "person")
    p = db.get(m.Person, caller.sub)
    if p is None:
        raise HTTPException(404, "no profile")
    age = age_on(p.dob, clock.today())
    profile = list(db.scalars(select(m.Fact.value).where(m.Fact.person_id == p.id)).all())
    mandate = db.scalars(select(m.Mandate).where(m.Mandate.person_id == p.id)
                         .order_by(m.Mandate.version.desc()).limit(1)).first()
    types = list((mandate.body or {}).get("types") or []) if mandate else []
    rows = db.execute(select(m.Opportunity.id, m.Opportunity.dedup_cluster_id, m.Opportunity.type,
                             m.Opportunity.title, m.Opportunity.skills, m.Opportunity.min_age,
                             m.Opportunity.pay_inr_month).where(*_open_filter())).all()
    postings = [skillgap.Posting(id=r.id, cluster=r.dedup_cluster_id or r.id, type=r.type, title=r.title,
                                 skills=tuple(r.skills or ()), min_age=r.min_age, pay=r.pay_inr_month)
                for r in rows]
    out = skillgap.analyse(profile, age, types or None, postings)
    catalog = _earn_catalog(db)
    for s in out["skills"]:
        s["learn_it"] = tailor.earn_options(s["skill"], catalog, exclude_id="", age=age, direct_only=True)
    return {"label": LABEL, "person_id": p.id, "mandate_types": types or "all", "min_n": skillgap.MIN_N,
            "method": ("Weighted set cover: open postings you may apply to and that miss only one or two skills; "
                       "greedy picks the skills that unlock the most postings, weighted up by stated pay."),
            **out}


@router.get("/analytics/coverage")
def coverage_gaps(db: DB, caller: Caller) -> dict:
    need(caller, "admin", "organiser")
    people = dict(db.execute(select(m.Person.district, func.count()).where(m.Person.district.is_not(None))
                             .group_by(m.Person.district)).all())
    places = [(r.city, r.district, r.remote) for r in db.execute(
        select(m.Opportunity.city, m.Opportunity.district, m.Opportunity.remote).where(*_open_filter())).all()]
    interested = dict(db.execute(select(func.unnest(m.Person.interests).label("c"), func.count())
                                 .group_by("c")).all())
    open_by_cause = dict(db.execute(select(m.Opportunity.cause_area, func.count())
                                    .where(*_open_filter(), m.Opportunity.cause_area.is_not(None),
                                           func.cardinality(m.Opportunity.review_flags) == 0)
                                    .group_by(m.Opportunity.cause_area)).all())
    return {"label": LABEL, **coverage.compute(people, places),
            "by_cause": coverage.by_cause(interested, open_by_cause)}
