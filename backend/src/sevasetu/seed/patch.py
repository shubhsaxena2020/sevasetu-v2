"""Bring an already-loaded seeded database up to the current demo story, in place and idempotently.

  uv run python -m sevasetu.seed.patch          # uses DATABASE_URL

Same result as a fresh `seed.build --load` for the demo parts, without the raw datasets: the demo
postings' skills, Aarti's mandate approval threshold, the gig pool's evidence facts, and the
hidden-text applicant's fact. Everything else in the world is left alone. Stale rank results for the
gig are cleared so the next /rank run is the one the story shows.
"""

import sys
from pathlib import Path

from sqlalchemy import delete, select, update

from sevasetu.db import models as m
from sevasetu.db.base import make_session

from . import demo, loaders

RAW = Path(__file__).resolve().parents[4] / "data" / "raw"  # only its sibling manifest.jsonl is read


def apply(url: str | None = None) -> dict:
    engine, SM = make_session(url)
    out = {}
    with SM.begin() as db:
        for o in demo.demo_postings():
            db.execute(update(m.Opportunity).where(m.Opportunity.id == o.id)
                       .values(skills=o.skills, description_md=o.description_md))
        mandate = db.scalars(select(m.Mandate).where(m.Mandate.person_id == demo.AARTI)).first()
        if mandate:
            mandate.body = {**mandate.body, **demo.AARTI_MANDATE}
        apps = db.scalars(select(m.Application).where(m.Application.opportunity_id == demo.GIG)).all()
        pool = [a for a in apps if a.person_id not in (demo.AARTI, demo.HIDDEN_TEXT_APPLICANT)]
        for a in pool:
            pid = a.person_id
            db.execute(delete(m.Fact).where(m.Fact.id.in_([f"f-{pid}-{k}" for k in demo.POOL_KEYS])))
            db.add_all(m.Fact(id=f.id, person_id=pid, kind=f.kind.value, value=f.value, source=f.source.value,
                              confidence=f.confidence) for f in demo.pool_facts(pid))
        db.flush()
        for a in pool:
            ids = db.scalars(select(m.Fact.id).where(m.Fact.person_id == a.person_id).order_by(m.Fact.id)).all()
            a.docs = {**(a.docs or {}), "fact_ids": list(ids)}
        hid = db.get(m.Fact, f"f-{demo.HIDDEN_TEXT_APPLICANT}-s")
        if hid:
            hid.value = "Canva: 2 flyers for a local shop"
        man = loaders.manifest(str(RAW))
        for sid, name in loaders.MANIFEST_NAME.items():  # Terms Ledger: retrieval date, where the manifest has it
            ts = loaders._retrieved(man, name)
            if ts:
                db.execute(update(m.Source).where(m.Source.id == sid, m.Source.retrieved_at.is_(None))
                           .values(retrieved_at=ts))
        db.execute(delete(m.RankResultRow).where(m.RankResultRow.application_id.in_([a.id for a in apps])))
        out = {"pool_patched": len(pool), "demo_postings": len(demo.demo_postings()), "mandate": bool(mandate)}
    engine.dispose()
    return out


if __name__ == "__main__":
    print(apply())
    sys.exit(0)
