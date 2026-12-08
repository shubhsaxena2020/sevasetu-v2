"""DB-side helpers shared by routes and agents: moving an application through its state machine."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from sevasetu import clock
from sevasetu.api.deps import log_event
from sevasetu.db import models as m
from sevasetu.domain.application import Actor, Application, State, transition


def move(db: Session, row: m.Application, app: Application, to: State, actor: Actor, reason: str | None = None,
         person: m.Person | None = None, **event_cols) -> None:
    """Validate with the domain state machine, then persist the new state, the transition and an event."""
    frm = app.state
    ev = transition(app, to, actor, reason)
    row.state = to.value
    row.updated_at = clock.now()
    db.add(m.ApplicationTransition(application_id=row.id, frm=frm.value, to=to.value, actor=actor.value,
                                   reason=reason, ts=clock.now()))
    log_event(db, actor.value, ev.kind, row.id, person, {"from": frm.value, "to": to.value, "reason": reason},
              **event_cols)


def new_application(db: Session, app: Application, docs: dict) -> m.Application:
    row = m.Application(id=app.id, person_id=app.person_id, opportunity_id=app.opportunity_id,
                        idempotency_key=app.idempotency_key, mandate_version=app.mandate_version, mode=app.mode,
                        state=app.state.value, docs=docs, created_at=clock.now(), updated_at=clock.now())
    db.add(row)
    db.flush()
    return row


# --- volunteer-project window ------------------------------------------------------------

UNSENT = (State.draft, State.queued, State.needs_approval)


def close_window(db: Session, opp: m.Opportunity, why: str = "window_closed") -> dict:
    """Close a project's window: skip every unsent draft, then run screening. Idempotent."""
    from sevasetu.api.convert import load_application
    from sevasetu.engines import screening

    if opp.window_status != "open":
        return {"opportunity_id": opp.id, "status": opp.window_status, "skipped": 0, "ranked": 0}
    opp.window_status = "closed"
    rows = db.scalars(select(m.Application).where(m.Application.opportunity_id == opp.id,
                                                  m.Application.state.in_([s.value for s in UNSENT]))).all()
    for row in rows:
        _, app = load_application(db, row.id)
        move(db, row, app, State.skipped, Actor.system, why, person=db.get(m.Person, row.person_id))
    log_event(db, "system", "project.closed", opp.id, payload={"why": why, "skipped": len(rows)})
    ranked = screening.screen_posting(db, opp)
    opp.window_status, opp.ranked_at = "ranked", clock.now()
    log_event(db, "system", "project.screened", opp.id, payload={"n": ranked, "model": screening.MODEL_VERSION})
    return {"opportunity_id": opp.id, "status": opp.window_status, "skipped": len(rows), "ranked": ranked}


def close_due(db: Session, org_id: str | None = None) -> list[dict]:
    """Close every native project whose window has run out (called lazily by the project routes)."""
    q = select(m.Opportunity).where(m.Opportunity.window_status == "open", m.Opportunity.lane == "native",
                                    m.Opportunity.valid_through.is_not(None),
                                    m.Opportunity.valid_through <= clock.now())
    if org_id:
        q = q.where(m.Opportunity.org_id == org_id)
    return [close_window(db, o) for o in db.scalars(q).all()]


POOLED = (State.submitted, State.viewed, State.held, State.shortlisted, State.advanced)


def fill(db: Session, opp: m.Opportunity, why: str = "project_filled") -> dict:
    """Stop hiring: everyone not hired is closed (their coach opens) and unsent drafts are skipped."""
    from sevasetu.api.convert import load_application

    if opp.window_status == "open":
        close_window(db, opp, why)
    opp.window_status = "filled"
    rows = db.scalars(select(m.Application).where(m.Application.opportunity_id == opp.id,
                                                  m.Application.state.in_([s.value for s in POOLED]))).all()
    for row in rows:
        _, app = load_application(db, row.id)
        move(db, row, app, State.closed, Actor.system, why, person=db.get(m.Person, row.person_id))
    log_event(db, "system", "project.filled", opp.id, payload={"why": why, "closed": len(rows)})
    return {"opportunity_id": opp.id, "status": "filled", "closed": len(rows)}


def accepted_count(db: Session, opp_id: str) -> int:
    return db.scalar(select(func.count()).select_from(m.Application)
                     .where(m.Application.opportunity_id == opp_id, m.Application.state == State.accepted.value)) or 0


def fill_if_full(db: Session, opp: m.Opportunity) -> dict | None:
    """Fill the project once the accepted volunteers reach its slots."""
    if opp.window_status == "filled" or not opp.slots or accepted_count(db, opp.id) < opp.slots:
        return None
    return fill(db, opp)
