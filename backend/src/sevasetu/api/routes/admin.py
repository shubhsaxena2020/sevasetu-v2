"""Admin review queue (concept v3): projects held for review, and posters with repeated bad private ratings."""

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from sevasetu.db import models as m
from sevasetu.engines import labour

from ..deps import DB, Caller, log_event, need
from . import opportunities
from .orgs import posters_by_id

router = APIRouter(prefix="/admin", tags=["admin"])
MIN_BAD_ANSWERS = 2
FLAG_TEXT = {"possible_unpaid_labour": "Looks like regular commercial work posted as unpaid."}


def _reasons(o: m.Opportunity, org: m.Org) -> list[str]:
    found = labour.check(o.title, o.description_md, org.kind, o.pay_kind, list(o.skills or []))
    return found or [FLAG_TEXT.get(f, f) for f in (o.review_flags or [])]


@router.get("/review")
def review(db: DB, caller: Caller) -> dict:
    need(caller, "admin")
    held = db.execute(select(m.Opportunity, m.Org).join(m.Org, m.Org.id == m.Opportunity.org_id)
                      .where(func.cardinality(m.Opportunity.review_flags) > 0)
                      .order_by(m.Opportunity.posted_at.nulls_last(), m.Opportunity.id)).all()
    held_out = [{"opportunity": opportunities.detail(o.id, db, caller), "reasons": _reasons(o, org)} for o, org in held]
    rows = db.execute(select(
        m.PosterRating.org_id, func.count(),
        func.count().filter(m.PosterRating.paid_on_time.is_(False)),
        func.count().filter(m.PosterRating.as_described.is_(False)),
        func.count().filter(m.PosterRating.felt_safe.is_(False))).group_by(m.PosterRating.org_id)).all()
    bad = [r for r in rows if r[2] + r[3] + r[4] >= MIN_BAD_ANSWERS]
    people = posters_by_id(db, [r[0] for r in bad])
    notes: dict[str, list[str]] = {}
    for org_id, note in db.execute(select(m.PosterRating.org_id, m.PosterRating.note)
                                   .where(m.PosterRating.note.is_not(None), m.PosterRating.note != "")
                                   .order_by(m.PosterRating.created_at)).all():
        notes.setdefault(org_id, []).append(note)
    posters = [{"poster": people[org_id], "ratings": n, "not_paid_on_time": late, "not_as_described": undescribed,
                "felt_unsafe": unsafe, "notes": notes.get(org_id, [])}
               for org_id, n, late, undescribed, unsafe in sorted(bad, key=lambda r: -(r[2] + r[3] + r[4]))]
    return {"held": held_out, "posters": posters}


class DecideIn(BaseModel):
    action: Literal["approve", "keep_hidden"]
    reason: str | None = Field(None, max_length=500)


@router.post("/review/{opportunity_id}/decide")
def decide(opportunity_id: str, body: DecideIn, db: DB, caller: Caller) -> dict:
    need(caller, "admin")
    o = db.get(m.Opportunity, opportunity_id)
    if o is None:
        raise HTTPException(404, "no such posting")
    if not o.review_flags:
        raise HTTPException(409, {"error": "not_held", "message": "This project is not waiting for review."})
    if body.action == "approve":
        o.review_flags = []
        o.trust_reasons = [*(o.trust_reasons or []), "Reviewed by an admin"]
        status = "approved"
    else:
        status = "kept_hidden"
    log_event(db, "admin", f"review.{body.action}", o.id, payload={"reason": body.reason, "by": caller.sub,
                                                                     "flags": list(o.review_flags or [])})
    db.commit()
    return {"status": status}
