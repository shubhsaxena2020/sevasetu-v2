"""Rejection Coach (PLAN E4), first cut.

Own gaps against the rubric, what is NOT scored, a privacy-gated winning profile (aggregate when
k >= 5 shortlisted, else a synthetic exemplar from the rubric, never row-level), and recourse:
the applicant's own unlinked facts re-scored on a sandbox copy with the same ranker, ordered by
predicted lift. Every number is an estimate with a range.
"""

from sqlalchemy import select, true
from sqlalchemy.orm import Session

from sevasetu.api import convert
from sevasetu.db import models as m
from sevasetu.domain.ranking import Met, RankResult, Rubric
from sevasetu.engines import calibration, evidence, ranker

K_MIN = 5
SHORTLISTED = ("shortlisted", "advanced", "offered", "accepted")


def latest_result(db: Session, app_id: str) -> RankResult | None:
    row = db.scalars(select(m.RankResultRow).where(m.RankResultRow.application_id == app_id)
                     .order_by(m.RankResultRow.id.desc()).limit(1)).first()
    return RankResult(**row.body) if row else None


def _facts(db: Session, ids) -> list:
    return [convert.fact(f) for f in db.scalars(select(m.Fact).where(m.Fact.id.in_(list(ids)))).all()]


def estimate(rubric: Rubric, facts) -> dict:
    ev = evidence.extract(rubric, facts)
    s = ranker.score(rubric, ev)
    pct, lo, hi = calibration.default().predict(s)
    return {"score": round(s, 3), "qualifying_pct": round(pct, 1), "ci": [round(lo, 1), round(hi, 1)],
            "n": calibration.default().n, "calibrator": f"{calibration.VERSION} (simulated outcomes)",
            "gaps": ranker.gaps(rubric, ev), "evidence": [e.model_dump(mode="json") for e in ev],
            "ignored": [{"fact_id": f.id, "reason": "repeats the posting's own words and adds nothing new"}
                        for f in evidence.echoes(rubric, facts)]}


def winning_profile(db: Session, rubric: Rubric) -> dict:
    apps = db.scalars(select(m.Application.id).where(m.Application.opportunity_id == rubric.opportunity_id,
                                                     m.Application.state.in_(SHORTLISTED))).all()
    if len(apps) < K_MIN:
        return {"mode": "synthetic", "k": len(apps), "k_min": K_MIN,
                "note": f"fewer than {K_MIN} people were shortlisted, so this is built from the rubric, not from people",
                "cells": [{"criterion_id": c.id, "text": c.text,
                           "typical": "verified" if c.kind.value == "must" else "helpful"} for c in rubric.criteria]}
    shares = {c.id: 0 for c in rubric.criteria}
    for a in apps:
        r = latest_result(db, a)
        for e in (r.evidence if r else []):
            if e.met in (Met.yes, Met.partial) and e.criterion_id in shares:
                shares[e.criterion_id] += 1
    return {"mode": "aggregate", "k": len(apps), "k_min": K_MIN,
            "cells": [{"criterion_id": c.id, "text": c.text, "share_with_evidence": round(shares[c.id] / len(apps), 2)}
                      for c in rubric.criteria]}


def report(db: Session, app_row: m.Application) -> dict:
    rubric = convert.latest_rubric(db, app_row.opportunity_id)
    if rubric is None:
        return {"available": False, "reason": "this posting has no rubric, so there is nothing to compare against"}
    attached = list((app_row.docs or {}).get("fact_ids", []))
    current = estimate(rubric, _facts(db, attached))
    unlinked = db.scalars(select(m.Fact).where(m.Fact.person_id == app_row.person_id,
                                               m.Fact.id.not_in(attached) if attached else true())).all()
    recourse = []
    for f in unlinked:
        after = estimate(rubric, _facts(db, attached + [f.id]))
        lift = after["qualifying_pct"] - current["qualifying_pct"]
        if lift > 0:
            recourse.append({"action": "link_fact", "fact_id": f.id, "fact": f.value, "source": f.source,
                             "cost": "1 click" if f.source == "verified_credential" else "add proof",
                             "qualifying_pct_after": after["qualifying_pct"], "lift": round(lift, 1),
                             "ci_after": after["ci"]})
    recourse.sort(key=lambda r: (-r["lift"], r["fact_id"]))
    open_gaps = [g for g in current["gaps"] if not g.startswith("unverified")]
    label = {c.id: c.text for c in rubric.criteria}
    return {
        "available": True, "rubric_version": rubric.version,
        "current": current, "ranked": (lambda r: r.model_dump(mode="json") if r else None)(latest_result(db, app_row.id)),
        "not_scored": rubric.disallowed,
        "winning_profile": winning_profile(db, rubric),
        "recourse": recourse[:5],
        "advice": [f"'{label.get(g.split(':', 1)[1], g.split(':', 1)[1])}' is "
                   f"{'only partly met' if g.startswith('partial') else g.split(':', 1)[0].replace('_', ' ')}: "
                   "add evidence of the kind the rubric accepts." for g in open_gaps],
        "note": "Estimates from the same ranker, re-run on a copy of your application. Not a guarantee.",
    }


def simulate(db: Session, app_row: m.Application, add_fact_ids: list[str]) -> dict:
    rubric = convert.latest_rubric(db, app_row.opportunity_id)
    attached = list((app_row.docs or {}).get("fact_ids", []))
    before = estimate(rubric, _facts(db, attached))
    after = estimate(rubric, _facts(db, attached + [i for i in add_fact_ids if i not in attached]))
    out = {"before": before, "after": after, "lift": round(after["qualifying_pct"] - before["qualifying_pct"], 1)}
    if [i for i in after["ignored"] if i not in before["ignored"]] and after["score"] == before["score"]:
        out["explanation"] = ("Your score did not move: the facts you added only repeat the posting's own words. "
                               "Add proof (a verified credential, a document, or a described project) instead.")
    return out
