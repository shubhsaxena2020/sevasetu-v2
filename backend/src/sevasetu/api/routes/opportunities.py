"""Browse and search postings. One card per dedup cluster; low-trust postings hidden by default."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import Select, and_, func, literal, or_, select

from sevasetu import clock
from sevasetu.db import models as m
from sevasetu.domain.eligibility import can_apply
from sevasetu.engines.policy import MIN_TRUST

from .. import convert
from ..deps import DB, MaybeCaller

router = APIRouter(prefix="/opportunities", tags=["opportunities"])


def card(row: m.Opportunity, org: m.Org, src: m.Source | None, copies: int = 1, full: bool = False) -> dict:
    desc = row.description_md or ""
    return {
        "id": row.id, "type": row.type, "lane": row.lane, "title": row.title,
        "org": {"id": org.id, "name": org.name, "verified": org.verified, "trust_tier": org.trust_tier},
        "description": desc if full or len(desc) <= 280 else desc[:277] + "...",
        "skills": list(row.skills or []),
        "location": {"city": row.city, "district": row.district, "state": row.state, "remote": row.remote},
        "comp": row.comp, "min_age": row.min_age, "hazardous": row.hazardous,
        "posted_at": row.posted_at, "valid_through": row.valid_through,
        "apply": row.apply, "team": row.team,
        "trust": {"score": row.trust_score, "reasons": list(row.trust_reasons or [])},
        "source": {"id": row.source_id, "attribution": src.attribution if src else None,
                   "terms_url": src.terms_url if src else None,
                   "retrieved_at": src.retrieved_at if src else None,
                   "allowed_actions": list(src.allowed_actions or []) if src else []},
        "copies": copies,
    }


def _filtered(q: str | None, types: list[str] | None, city: str | None, remote: bool | None,
              show_hidden: bool, hidden_only: bool = False) -> Select:
    now = clock.now()
    stmt = select(m.Opportunity.id).where(or_(m.Opportunity.valid_through.is_(None), m.Opportunity.valid_through > now))
    if hidden_only:
        stmt = stmt.where(m.Opportunity.trust_score < MIN_TRUST)
    elif not show_hidden:
        stmt = stmt.where(m.Opportunity.trust_score >= MIN_TRUST)
    if types:
        stmt = stmt.where(m.Opportunity.type.in_(types))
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
           type: Annotated[list[str] | None, Query()] = None,
           city: str | None = None, remote: bool | None = None, show_hidden: bool = False,
           hidden_only: bool = False,
           limit: Annotated[int, Query(ge=1, le=50)] = 20, offset: Annotated[int, Query(ge=0)] = 0) -> dict:
    """Keyword search (weighted title > description) collapsed to one card per dedup cluster.
    Native postings win the cluster, then higher trust. Signed-in people also get `eligibility`.
    `hidden_only` returns just what Scam Shield hid, each with its reasons."""
    ids = _filtered(q, type, city, remote, show_hidden, hidden_only).subquery()
    cluster = func.coalesce(m.Opportunity.dedup_cluster_id, m.Opportunity.id)
    rank = (func.ts_rank_cd(m.Opportunity.search, func.websearch_to_tsquery("english", q)) if q else literal(0.0))
    ranked = (select(m.Opportunity.id.label("id"), rank.label("rel"),
                     func.row_number().over(partition_by=cluster, order_by=[
                         (m.Opportunity.lane == "native").desc(), m.Opportunity.trust_score.desc(),
                         m.Opportunity.id]).label("rn"),
                     func.count().over(partition_by=cluster).label("copies"),
                     m.Opportunity.posted_at.label("posted"))
              .join(ids, ids.c.id == m.Opportunity.id)).subquery()
    total = db.scalar(select(func.count()).select_from(ranked).where(ranked.c.rn == 1))
    rows = db.execute(
        select(m.Opportunity, m.Org, m.Source, ranked.c.copies)
        .join(ranked, and_(ranked.c.id == m.Opportunity.id, ranked.c.rn == 1))
        .join(m.Org, m.Org.id == m.Opportunity.org_id).outerjoin(m.Source, m.Source.id == m.Opportunity.source_id)
        .order_by(ranked.c.rel.desc(), ranked.c.posted.desc().nulls_last(), m.Opportunity.id)
        .limit(limit).offset(offset)).all()
    items = [card(o, org, src, copies) for o, org, src, copies in rows]
    if caller and caller.role == "person":
        prow = db.get(m.Person, caller.sub)
        if prow:
            pers, cons = convert.person(prow), convert.active_consent(db, prow)
            for it, (o, org, _, _) in zip(items, rows, strict=True):
                ok, why = can_apply(pers, convert.opp(o, org), clock.today(), cons)
                it["eligibility"] = {"ok": ok, "reason": why}
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.get("/{opp_id}")
def detail(opp_id: str, db: DB, caller: MaybeCaller) -> dict:
    r = db.execute(select(m.Opportunity, m.Org, m.Source).join(m.Org, m.Org.id == m.Opportunity.org_id)
                   .outerjoin(m.Source, m.Source.id == m.Opportunity.source_id)
                   .where(m.Opportunity.id == opp_id)).first()
    if r is None:
        raise HTTPException(404, "no such posting")
    o, org, src = r
    copies = db.execute(select(m.Opportunity.id, m.Opportunity.source_id, m.Opportunity.apply)
                        .where(m.Opportunity.dedup_cluster_id == o.dedup_cluster_id, m.Opportunity.id != o.id)
                        ).all() if o.dedup_cluster_id else []
    out = card(o, org, src, 1 + len(copies), full=True)
    out["also_listed_at"] = [{"id": i, "source": s, "url": (a or {}).get("url")} for i, s, a in copies]
    out["has_rubric"] = db.scalar(select(func.count()).select_from(m.Rubric)
                                  .where(m.Rubric.opportunity_id == o.id)) > 0
    if caller and caller.role == "person" and (prow := db.get(m.Person, caller.sub)):
        ok, why = can_apply(convert.person(prow), convert.opp(o, org), clock.today(),
                            convert.active_consent(db, prow))
        out["eligibility"] = {"ok": ok, "reason": why}
    return out
