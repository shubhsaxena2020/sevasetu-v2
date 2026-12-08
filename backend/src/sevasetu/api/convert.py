"""DB rows -> domain models (the engines only ever see domain models)."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from sevasetu.db import models as m
from sevasetu.domain.application import Application, State, Transition
from sevasetu.domain.opportunity import Opportunity, Org, Source, Trust
from sevasetu.domain.people import AadhaarCheck, Consent, ConsentEvidence, Fact, Mandate, Person
from sevasetu.domain.ranking import Rubric


def opp(row: m.Opportunity, org: m.Org) -> Opportunity:
    return Opportunity(
        id=row.id, type=row.type, lane=row.lane, source=Source(id=row.source_id), title=row.title,
        org=Org(id=org.id, name=org.name, verified=org.verified, trust_tier=org.trust_tier, kind=org.kind),
        description_md=row.description_md, skills=list(row.skills or []),
        location={"city": row.city, "district": row.district, "state": row.state, "remote": row.remote},
        schedule=row.schedule or {}, min_age=row.min_age, hazardous=row.hazardous, comp=row.comp or {},
        posted_at=row.posted_at, valid_through=row.valid_through, last_seen_at=row.last_seen_at, apply=row.apply,
        team=row.team, dedup_cluster_id=row.dedup_cluster_id,
        trust=Trust(score=row.trust_score, reasons=list(row.trust_reasons or [])),
        window_status=row.window_status, requirements=row.requirements or {}, slots=row.slots)


def person(row: m.Person) -> Person:
    return Person(id=row.id, dob=row.dob, guardian_consent_id=row.guardian_consent_id)


def fact(row: m.Fact) -> Fact:
    return Fact(id=row.id, person_id=row.person_id, kind=row.kind, value=row.value, source=row.source,
                evidence_ref=row.evidence_ref, confidence=row.confidence)


def consent(row: m.Consent | None) -> Consent | None:
    if row is None:
        return None
    # a pending consent only has the parent's email so far; full evidence exists once the parent decided
    ev = {k: v for k, v in (row.evidence or {}).items() if k in ConsentEvidence.model_fields}
    full = ev if ConsentEvidence.model_fields.keys() <= ev.keys() else None
    return Consent(id=row.id, teen_id=row.teen_id, status=row.status, requested_at=row.requested_at,
                   parent_check=AadhaarCheck(**row.parent_check) if row.parent_check else None,
                   teen_check=AadhaarCheck(**row.teen_check) if row.teen_check else None,
                   evidence=ConsentEvidence(**full) if full else None,
                   ledger_seq=row.ledger_seq, withdrawn_at=row.withdrawn_at)


def application(row: m.Application, transitions: list[m.ApplicationTransition]) -> Application:
    return Application(id=row.id, person_id=row.person_id, opportunity_id=row.opportunity_id,
                       idempotency_key=row.idempotency_key, mandate_version=row.mandate_version, mode=row.mode,
                       state=State(row.state),
                       history=[Transition(frm=t.frm, to=t.to, actor=t.actor, reason=t.reason, ts=t.ts)
                                for t in transitions])


def rubric(row: m.Rubric) -> Rubric:
    return Rubric(id=row.id, opportunity_id=row.opportunity_id, version=row.version, criteria=row.criteria,
                  disallowed=list(row.disallowed or []), approved_by=row.approved_by)


# ---- loaders ---------------------------------------------------------------------------------

def load_opp(db: Session, opp_id: str) -> tuple[m.Opportunity, Opportunity] | None:
    r = db.execute(select(m.Opportunity, m.Org).join(m.Org, m.Org.id == m.Opportunity.org_id)
                   .where(m.Opportunity.id == opp_id)).first()
    return (r[0], opp(r[0], r[1])) if r else None


def active_consent(db: Session, p: m.Person) -> Consent | None:
    """The consent the person record points at; else the newest one for this teen."""
    row = db.get(m.Consent, p.guardian_consent_id) if p.guardian_consent_id else None
    if row is None:
        row = db.scalars(select(m.Consent).where(m.Consent.teen_id == p.id)
                         .order_by(m.Consent.requested_at.desc()).limit(1)).first()
    return consent(row)


def latest_mandate(db: Session, person_id: str) -> Mandate | None:
    row = db.scalars(select(m.Mandate).where(m.Mandate.person_id == person_id)
                     .order_by(m.Mandate.version.desc()).limit(1)).first()
    return Mandate(**row.body) if row else None


def latest_rubric(db: Session, opp_id: str) -> Rubric | None:
    row = db.scalars(select(m.Rubric).where(m.Rubric.opportunity_id == opp_id)
                     .order_by(m.Rubric.version.desc()).limit(1)).first()
    return rubric(row) if row else None


def load_application(db: Session, app_id: str) -> tuple[m.Application, Application] | None:
    row = db.get(m.Application, app_id)
    if row is None:
        return None
    ts = db.scalars(select(m.ApplicationTransition).where(m.ApplicationTransition.application_id == app_id)
                    .order_by(m.ApplicationTransition.id)).all()
    return row, application(row, list(ts))
