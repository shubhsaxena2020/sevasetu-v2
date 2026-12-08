"""Browse and search projects (concept v3). One card per dedup cluster; low-trust or held projects hidden by default."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import Select, and_, func, literal, or_, select

from sevasetu import clock
from sevasetu.db import models as m
from sevasetu.domain.eligibility import age_on, can_apply
from sevasetu.engines.policy import MIN_TRUST

from .. import convert, matching
from ..deps import DB, MaybeCaller

router = APIRouter(prefix="/opportunities", tags=["opportunities"])
MATCH_POOL = 2000  # most projects scored per request when sorting a person's feed by match


def _sees_flags(caller, org_id: str) -> bool:
    """Review flags are for the owning poster and admins only."""
    return bool(caller and (caller.role == "admin"
                            or (caller.role in ("poster", "organiser") and caller.org_id == org_id)))


def card(row: m.Opportunity, org: m.Org, src: m.Source | None, copies: int = 1, full: bool = False,
         show_flags: bool = False) -> dict:
    desc = row.description_md or ""
    poster = matching.poster(org)
    return {
        "id": row.id, "type": "project", "lane": row.lane, "title": row.title,
        "org": {"id": org.id, "name": org.name, "verified": org.verified, "trust_tier": org.trust_tier,
                "kind": org.kind, "badge": poster["badge"]},
        "poster": poster, "project": matching.project_info(row, show_flags),
        "description": desc if full or len(desc) <= 280 else desc[:277] + "...",
        "skills": list(row.skills or []),
        "location": {"city": row.city, "district": row.district, "state": row.state, "remote": row.remote},
        "comp": None, "min_age": row.min_age, "hazardous": row.hazardous,
        "posted_at": row.posted_at, "valid_through": row.valid_through,
        "apply": row.apply, "team": row.team,
        "trust": {"score": row.trust_score, "reasons": list(row.trust_reasons or [])},
        "source": {"id": row.source_id, "attribution": src.attribution if src else None,
                   "terms_url": src.terms_url if src else None,
                   "retrieved_at": src.retrieved_at if src else None,
                   "allowed_actions": list(src.allowed_actions or []) if src else []},
        "copies": copies,
    }


def _filtered(q: str | None, city: str | None, remote: bool | None, show_hidden: bool, hidden_only: bool = False,
              pay_kind=None, cause_area=None, mode=None, poster_kind=None, teen: bool = False) -> Select:
    now = clock.now()
    stmt = (select(m.Opportunity.id).join(m.Org, m.Org.id == m.Opportunity.org_id)
            .where(m.Opportunity.type == "project", func.cardinality(m.Opportunity.review_flags) == 0,
                   or_(m.Opportunity.valid_through.is_(None), m.Opportunity.valid_through > now)))
    if hidden_only:
        stmt = stmt.where(m.Opportunity.trust_score < MIN_TRUST)
    elif not show_hidden:
        stmt = stmt.where(m.Opportunity.trust_score >= MIN_TRUST)
    if pay_kind:
        stmt = stmt.where(m.Opportunity.pay_kind.in_(pay_kind))
    if cause_area:
        stmt = stmt.where(m.Opportunity.cause_area.in_(cause_area))
    if mode:
        stmt = stmt.where(m.Opportunity.mode.in_(mode))
    if poster_kind:
        stmt = stmt.where(m.Org.kind.in_(poster_kind))
    if teen:  # under-18s never get projects from unverified posters, nor hazardous ones
        stmt = stmt.where(m.Org.verified.is_(True), m.Org.kind != "individual", m.Opportunity.hazardous.is_(False))
    if city:
        stmt = stmt.where(or_(func.lower(m.Opportunity.city) == city.lower(),
                              func.lower(m.Opportunity.district) == city.lower()))
    if remote is not None:
        stmt = stmt.where(m.Opportunity.remote.is_(remote))
    if q:
        stmt = stmt.where(m.Opportunity.search.op("@@")(func.websearch_to_tsquery("english", q)))
    return stmt


@router.get("")
def search(db: DB, caller: MaybeCaller,
           q: Annotated[str | None, Query(max_length=200)] = None,
           pay_kind: Annotated[list[str] | None, Query()] = None,
           cause_area: Annotated[list[str] | None, Query()] = None,
           mode: Annotated[list[str] | None, Query()] = None,
           poster_kind: Annotated[list[str] | None, Query()] = None,
           city: str | None = None, remote: bool | None = None, show_hidden: bool = False,
           hidden_only: bool = False,
           limit: Annotated[int, Query(ge=1, le=50)] = 20, offset: Annotated[int, Query(ge=0)] = 0) -> dict:
    """Keyword search (weighted title > description) collapsed to one card per dedup cluster. Projects only.
    Signed-in people also get `eligibility` and `match`, best match first; projects that break a hard rule
    (schedule, hours, travel radius) are left out and not counted. Teens never get unverified posters or
    hazardous projects. `hidden_only` returns just what Scam Shield hid, each with its reasons."""
    person = db.get(m.Person, caller.sub) if caller and caller.role == "person" else None
    teen = bool(person and age_on(person.dob, clock.today()) < 18)
    ids = _filtered(q, city, remote, show_hidden, hidden_only, pay_kind, cause_area, mode, poster_kind, teen).subquery()
    cluster = func.coalesce(m.Opportunity.dedup_cluster_id, m.Opportunity.id)
    rank = (func.ts_rank_cd(m.Opportunity.search, func.websearch_to_tsquery("english", q)) if q else literal(0.0))
    ranked = (select(m.Opportunity.id.label("id"), rank.label("rel"),
                     func.row_number().over(partition_by=cluster, order_by=[
                         (m.Opportunity.lane == "native").desc(), m.Opportunity.trust_score.desc(),
                         m.Opportunity.id]).label("rn"),
                     func.count().over(partition_by=cluster).label("copies"),
                     m.Opportunity.posted_at.label("posted"))
              .join(ids, ids.c.id == m.Opportunity.id)).subquery()
    stmt = (select(m.Opportunity, m.Org, m.Source, ranked.c.copies)
            .join(ranked, and_(ranked.c.id == m.Opportunity.id, ranked.c.rn == 1))
            .join(m.Org, m.Org.id == m.Opportunity.org_id).outerjoin(m.Source, m.Source.id == m.Opportunity.source_id)
            .order_by(ranked.c.rel.desc(), ranked.c.posted.desc().nulls_last(), m.Opportunity.id))
    total = db.scalar(select(func.count()).select_from(ranked).where(ranked.c.rn == 1))
    matches: dict[str, matching.Match] = {}
    if person is not None and not hidden_only:
        ctx = matching.person_ctx(db, person)
        scored = []
        for i, (o, org, src, copies) in enumerate(db.execute(stmt.limit(MATCH_POOL)).all()):
            mt = matching.match_for(ctx, o)
            if mt.skip_reason is None:
                scored.append((-mt.score, i, o, org, src, copies, mt))
        scored.sort(key=lambda t: t[:2])
        total = len(scored)
        page = scored[offset:offset + limit]
        rows = [(o, org, src, copies) for _, _, o, org, src, copies, _ in page]
        matches = {o.id: mt for _, _, o, _, _, _, mt in page}
    else:
        rows = db.execute(stmt.limit(limit).offset(offset)).all()
    items = [card(o, org, src, copies, show_flags=_sees_flags(caller, org.id)) for o, org, src, copies in rows]
    if person is not None:
        pers, cons = convert.person(person), convert.active_consent(db, person)
        for it, (o, org, _, _) in zip(items, rows, strict=True):
            ok, why = can_apply(pers, convert.opp(o, org), clock.today(), cons)
            it["eligibility"] = {"ok": ok, "reason": why}
            if o.id in matches:
                it["match"] = matches[o.id].model_dump(mode="json")
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.get("/{opp_id}")
def detail(opp_id: str, db: DB, caller: MaybeCaller) -> dict:
    r = db.execute(select(m.Opportunity, m.Org, m.Source).join(m.Org, m.Org.id == m.Opportunity.org_id)
                   .outerjoin(m.Source, m.Source.id == m.Opportunity.source_id)
                   .where(m.Opportunity.id == opp_id)).first()
    if r is None:
        raise HTTPException(404, "no such posting")
    o, org, src = r
    flags = _sees_flags(caller, org.id)
    if o.review_flags and not flags:
        raise HTTPException(404, "no such posting")  # held for review: only its poster and admins can open it
    person = db.get(m.Person, caller.sub) if caller and caller.role == "person" else None
    if person is not None and age_on(person.dob, clock.today()) < 18 and not matching.poster_ok(org):
        raise HTTPException(403, {"error": "teen_unverified_poster",
                                  "message": "this project is from a poster who is not verified; "
                                             "under-18s can only join verified posters' projects"})
    copies = db.execute(select(m.Opportunity.id, m.Opportunity.source_id, m.Opportunity.apply)
                        .where(m.Opportunity.dedup_cluster_id == o.dedup_cluster_id, m.Opportunity.id != o.id)
                        ).all() if o.dedup_cluster_id else []
    out = card(o, org, src, 1 + len(copies), full=True, show_flags=flags)
    out["also_listed_at"] = [{"id": i, "source": s, "url": (a or {}).get("url")} for i, s, a in copies]
    out["has_rubric"] = db.scalar(select(func.count()).select_from(m.Rubric)
                                  .where(m.Rubric.opportunity_id == o.id)) > 0
    if person is not None:
        ok, why = can_apply(convert.person(person), convert.opp(o, org), clock.today(),
                            convert.active_consent(db, person))
        out["eligibility"] = {"ok": ok, "reason": why}
        out["match"] = matching.match_for(matching.person_ctx(db, person), o).model_dump(mode="json")
    return out
