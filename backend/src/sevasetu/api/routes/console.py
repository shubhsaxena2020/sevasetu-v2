"""Console helpers for the poster/organiser UI: the postings my organisation owns, with applicant counts
and the current rubric (there is no GET for a rubric elsewhere)."""

from fastapi import APIRouter
from sqlalchemy import func, select

from sevasetu.db import models as m

from ..deps import DB, Caller, need
from .postings import _status

router = APIRouter(prefix="/postings", tags=["console"])
POOL_STATES = ("submitted", "viewed", "held", "shortlisted", "advanced")


@router.get("/mine")
def mine(db: DB, caller: Caller) -> dict:
    need(caller, "poster", "organiser")
    opps = db.scalars(select(m.Opportunity).where(m.Opportunity.org_id == caller.org_id)
                      .order_by(m.Opportunity.posted_at.desc().nullslast(), m.Opportunity.id)).all()
    counts = dict(db.execute(select(m.Application.opportunity_id, func.count())
                             .where(m.Application.opportunity_id.in_([o.id for o in opps]),
                                    m.Application.state.in_(POOL_STATES))
                             .group_by(m.Application.opportunity_id)).all())
    items = []
    for o in opps:
        r = db.scalars(select(m.Rubric).where(m.Rubric.opportunity_id == o.id)
                       .order_by(m.Rubric.version.desc()).limit(1)).first()
        items.append({"id": o.id, "title": o.title, "type": o.type, "applicants": counts.get(o.id, 0),
                      "pay_kind": o.pay_kind, "review_flags": list(o.review_flags or []), "status": _status(o),
                      "rubric": {"version": r.version, "criteria": r.criteria, "disallowed": r.disallowed}
                      if r else None})
    return {"org_id": caller.org_id, "items": items}
