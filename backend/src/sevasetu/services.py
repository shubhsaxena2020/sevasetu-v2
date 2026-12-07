"""DB-side helpers shared by routes and agents: moving an application through its state machine."""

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
