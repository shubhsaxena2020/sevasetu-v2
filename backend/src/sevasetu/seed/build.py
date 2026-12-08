"""Build the seeded world and (optionally) load it into Postgres.

  uv run python -m sevasetu.seed.build --raw ~/sevasetu/data/raw --people 2000 --load --labels seed_labels.json

Ground-truth labels (scam ids, the demo duplicate cluster) go to the labels file, never into the
tables the product reads, so evaluation stays honest.
"""

import argparse
import json
import statistics
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import date

import numpy as np

from sevasetu.domain.application import Application
from sevasetu.domain.opportunity import Opportunity
from sevasetu.domain.people import Mandate
from sevasetu.domain.ranking import Rubric
from sevasetu.engines.dedup import cluster, content_key
from sevasetu.engines.scam import assess
from sevasetu.sim.world import TYPES, SimConfig, World
from sevasetu.taxonomy import vector

from . import demo, loaders, synth

SIZES = {"naukri": 1500, "hackathons": 800, "coursera": 800, "upwork": 600, "internships": 600}


@dataclass
class Bundle:
    sources: list[dict]
    opps: list[Opportunity]
    people: list[synth.SeedPerson]
    apps: list[tuple[Application, dict]]
    rubrics: list[Rubric]
    mandates: list[Mandate]
    labels: dict = field(default_factory=dict)


def pay_month(o: Opportunity) -> float | None:
    c = o.comp
    vals = [v for v in (c.min, c.max) if v]
    return sum(vals) / len(vals) if vals and c.period == "month" else None


def build(raw: str, n_people: int = 2000, seed: int = 7, sizes: dict | None = None) -> Bundle:
    sizes = {**SIZES, **(sizes or {})}
    man = loaders.manifest(raw)
    opps: list[Opportunity] = []
    for name, fn in [("naukri", loaders.naukri), ("hackathons", loaders.hackathons), ("coursera", loaders.coursera),
                     ("upwork", loaders.upwork), ("internships", loaders.internships)]:
        opps += fn(raw, man, sizes[name], seed)
    native, scam_ids = synth.native_postings(raw, seed)
    opps += native + demo.demo_postings()
    seen, uniq = set(), []
    for o in opps:
        if o.id not in seen:
            seen.add(o.id)
            uniq.append(o)
    opps = uniq

    # Scam Shield with per-type pay benchmarks taken from the data itself (median, n >= 10)
    bench = {}
    for t in TYPES:
        pays = [p for o in opps if o.type.value == t and (p := pay_month(o))]
        bench[t] = statistics.median(pays) if len(pays) >= 10 else None
    opps = [o.model_copy(update={"trust": assess(o, bench[o.type.value])}) for o in opps]

    clusters = cluster(opps)
    opps = [o.model_copy(update={"dedup_cluster_id": clusters[o.id]}) for o in opps]

    people = synth.people(raw, n_people, seed)
    new_people, apps = demo.applicant_pool(people)
    people = [*people, *new_people]
    mandates = [Mandate(person_id=demo.AARTI, types=TYPES, min_fit=0.7, cap_daily=3, cap_weekly=10, **demo.AARTI_MANDATE,
                        expires_at=synth.DEMO_NOW.replace(year=2027), version=1)]

    sources = [{"id": "demo-native", "lane": "native", "url": None, "terms_url": None, "licence": "synthetic demo data",
                "attribution": "Demo postings by fictional organisations (synthetic).",
                "allowed_actions": ["auto_apply", "rank", "coach"], "retrieved_at": None}]
    for sid, (terms, attribution) in loaders.TERMS.items():
        sources.append({"id": sid, "lane": "community", "url": None, "terms_url": terms, "licence": attribution,
                        "attribution": attribution, "allowed_actions": ["link_out"],
                        "retrieved_at": loaders._retrieved(man, loaders.MANIFEST_NAME[sid])})

    demo_cluster = sorted({clusters[i] for i in ("demo-hack", "demo-hack-unstop", "demo-hack-devpost")})
    labels = {
        "scam_ids": scam_ids + ["demo-scam"],
        "demo": {"aarti": demo.AARTI, "gig": demo.GIG, "hidden_text_applicant": demo.HIDDEN_TEXT_APPLICANT,
                 "drive": "demo-drive", "react_trap": "demo-react", "scam": "demo-scam", "injection": demo.INJECT,
                 "hack_copies": ["demo-hack", "demo-hack-unstop", "demo-hack-devpost"], "hack_clusters": demo_cluster},
        "benchmarks_inr_month": bench,
        "counts": {"opportunities": len(opps), "people": len(people), "teens": sum(p.consent is not None for p in people),
                   "applications": len(apps), "by_type": {t: sum(o.type.value == t for o in opps) for t in TYPES},
                   "by_lane": {ln: sum(o.lane.value == ln for o in opps) for ln in ("native", "licensed", "community")},
                   "hidden_by_scam_shield": sum(o.trust.score < 0.5 for o in opps),
                   "dedup_clusters_with_copies": sum(1 for n in Counter(clusters.values()).values() if n > 1)},
    }
    return Bundle(sources, opps, people, apps, [demo.gig_rubric()], mandates, labels)


def age(dob: date, today: date = synth.DEMO_TODAY) -> int:
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def sim_world(b: Bundle, cfg: SimConfig | None = None) -> World:
    """SevaSim grounded in the seeded people and postings (hidden truth drawn around them)."""
    X = np.array([vector(p.skills + p.interests) for p in b.people])
    F = np.array([vector(o.skills + [o.title]) for o in b.opps])
    return World.build(
        X, F, [TYPES.index(o.type.value) for o in b.opps], [o.min_age for o in b.opps],
        [age(p.person.dob) for p in b.people], [p.zone.lower() for p in b.people], cfg,
        user_ids=[p.person.id for p in b.people], opp_ids=[o.id for o in b.opps])


# ---- Postgres load -------------------------------------------------------------------------

RESET = ["application_transitions", "rank_results", "reviewer_actions", "coach_reports", "applications", "rubrics",
         "mandates", "consents", "facts", "identity_vault", "person_keys", "agent_steps", "agent_runs", "credentials",
         "people", "opportunities", "orgs", "sources"]  # never events / ledger_entries: append-only


def _opp_row(o: Opportunity) -> dict:
    return {"id": o.id, "type": o.type.value, "lane": o.lane.value, "source_id": o.source.id, "external_id": o.id,
            "org_id": o.org.id, "title": o.title, "description_md": o.description_md, "skills": o.skills,
            "city": o.location.city, "district": o.location.district, "state": o.location.state,
            "remote": o.location.remote, "schedule": o.schedule.model_dump(mode="json"), "min_age": o.min_age,
            "hazardous": o.hazardous, "comp": o.comp.model_dump(mode="json"), "pay_inr_month": pay_month(o),
            "posted_at": o.posted_at, "valid_through": o.valid_through, "last_seen_at": o.last_seen_at,
            "apply": o.apply.model_dump(mode="json"), "team": o.team.model_dump(mode="json") if o.team else None,
            "content_hash": content_key(o), "dedup_cluster_id": o.dedup_cluster_id,
            "trust_score": o.trust.score, "trust_reasons": o.trust.reasons}


def load(b: Bundle, url: str | None = None, reset: bool = True) -> dict:
    from sqlalchemy import insert, text

    from sevasetu.db import models as m
    from sevasetu.db.base import make_session

    engine, _ = make_session(url)

    def chunks(rows, n=1000):
        for i in range(0, len(rows), n):
            yield rows[i : i + n]

    with engine.begin() as c:
        if reset:
            c.execute(text("TRUNCATE " + ", ".join(RESET) + " RESTART IDENTITY CASCADE"))
        c.execute(insert(m.Source), b.sources)
        orgs = {o.org.id: o.org for o in b.opps}
        c.execute(insert(m.Org), [{"id": o.id, "name": o.name, "verified": o.verified, "trust_tier": o.trust_tier}
                                  for o in orgs.values()])
        for ch in chunks([_opp_row(o) for o in b.opps]):
            c.execute(insert(m.Opportunity), ch)
        for ch in chunks([{"id": p.person.id, "dob": p.person.dob, "guardian_consent_id": p.person.guardian_consent_id,
                           "district": p.extra.get("district"), "synthetic": True} for p in b.people]):
            c.execute(insert(m.Person), ch)
        facts = [{"id": f.id, "person_id": f.person_id, "kind": f.kind.value, "value": f.value,
                  "source": f.source.value, "evidence_ref": f.evidence_ref, "confidence": f.confidence}
                 for p in b.people for f in p.facts]
        for ch in chunks(facts):
            c.execute(insert(m.Fact), ch)
        consents = [{"id": x.id, "teen_id": x.teen_id, "status": x.status.value, "requested_at": x.requested_at,
                     "parent_check": x.parent_check.model_dump(mode="json") if x.parent_check else None,
                     "teen_check": x.teen_check.model_dump(mode="json") if x.teen_check else None,
                     "evidence": x.evidence.model_dump(mode="json") if x.evidence else None}
                    for p in b.people if (x := p.consent)]
        if consents:
            c.execute(insert(m.Consent), consents)
        c.execute(insert(m.Mandate), [{"person_id": md.person_id, "version": md.version, "expires_at": md.expires_at,
                                       "body": md.model_dump(mode="json")} for md in b.mandates])
        c.execute(insert(m.Rubric), [{"id": r.id, "opportunity_id": r.opportunity_id, "version": r.version,
                                      "criteria": [x.model_dump(mode="json") for x in r.criteria],
                                      "disallowed": r.disallowed, "approved_by": r.approved_by} for r in b.rubrics])
        c.execute(insert(m.Application), [{"id": a.id, "person_id": a.person_id, "opportunity_id": a.opportunity_id,
                                           "idempotency_key": a.idempotency_key, "mode": a.mode, "state": a.state.value,
                                           "docs": docs} for a, docs in b.apps])
        c.execute(insert(m.ApplicationTransition), [
            {"application_id": a.id, "frm": t.frm.value, "to": t.to.value, "actor": t.actor.value, "reason": t.reason,
             "ts": t.ts} for a, _ in b.apps for t in a.history])
        counts = {t: c.execute(text(f"SELECT count(*) FROM {t}")).scalar()
                  for t in ("opportunities", "people", "facts", "consents", "applications", "orgs", "sources")}
    engine.dispose()
    return counts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw", required=True)
    ap.add_argument("--people", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--load", action="store_true")
    ap.add_argument("--labels")
    a = ap.parse_args(argv)
    b = build(a.raw, a.people, a.seed)
    print(json.dumps(b.labels["counts"], indent=1))
    if a.labels:
        with open(a.labels, "w", encoding="utf-8") as f:
            json.dump(b.labels, f, indent=1, default=str)
    if a.load:
        print("loaded:", load(b))
    w = sim_world(b)
    print("sim:", len(w.X), "users,", len(w.F), "postings")
    return 0


if __name__ == "__main__":
    sys.exit(main())
