"""DB-side glue for project matching and the v3 poster/project card fields (engines/match.py stays pure)."""

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from sevasetu.db import models as m
from sevasetu.domain.project import PosterKind, badge
from sevasetu.engines.match import Match, person_skill_set, score

PROFILE_KINDS = {"skill", "project", "experience", "credential"}


@dataclass
class PersonCtx:
    skill_texts: list[str] = field(default_factory=list)
    interests: list[str] = field(default_factory=list)
    availability: dict = field(default_factory=dict)
    district: str | None = None
    state: str | None = None
    travel_radius: str = "district"


def person_ctx(db: Session, p: m.Person) -> PersonCtx:
    vals = db.scalars(select(m.Fact.value).where(m.Fact.person_id == p.id, m.Fact.kind.in_(PROFILE_KINDS))).all()
    return PersonCtx(skill_texts=list(vals), interests=list(p.interests or []), availability=dict(p.availability or {}),
                     district=p.district, state=p.state, travel_radius=p.travel_radius or "district")


def match_for(ctx: PersonCtx, o: m.Opportunity) -> Match:
    skills = person_skill_set(ctx.skill_texts, list(o.skills or []))
    return score(skills, ctx.interests, ctx.availability, ctx.district, ctx.state, ctx.travel_radius, o)


def poster_ok(org: m.Org) -> bool:
    """Verified poster in the sense that matters for under-18s and auto-apply."""
    return bool(org.verified) and org.kind != PosterKind.individual


def poster(org: m.Org) -> dict:
    return {"id": org.id, "name": org.name, "kind": org.kind, "verified": bool(org.verified),
            "badge": badge(org.kind, bool(org.verified))}


def project_info(o: m.Opportunity, show_flags: bool) -> dict:
    s = o.schedule or {}
    return {"pay_kind": o.pay_kind, "pay_amount_inr": o.pay_amount_inr, "cause_area": o.cause_area, "mode": o.mode,
            "schedule": {"start": s.get("start"), "end": s.get("end"), "hours_per_week": s.get("hours_per_week"),
                         "days": s.get("days") or "any"},
            "review_flags": list(o.review_flags or []) if show_flags else []}
