"""Application lifecycle (PLAN.md §5).

Every move goes through `transition()`. An illegal move or a move by the wrong
actor raises `IllegalTransition`. The AI agents never decline anyone: only a
human poster can, and the Ranking Agent has no transition rights at all (it
writes recommendations into RankResult; humans click).
"""

import hashlib
import uuid
from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel

from .records import Event


class State(StrEnum):
    draft = "draft"
    queued = "queued"
    needs_approval = "needs_approval"
    skipped = "skipped"
    submitted = "submitted"
    viewed = "viewed"
    held = "held"
    shortlisted = "shortlisted"
    advanced = "advanced"
    offered = "offered"
    accepted = "accepted"
    rejected_offer = "rejected_offer"
    declined = "declined"
    withdrawn = "withdrawn"
    closed = "closed"  # posting closed without selecting this applicant


class Actor(StrEnum):
    applicant = "applicant"
    career_agent = "career_agent"
    poster = "poster"  # a human reviewer
    system = "system"


S, A = State, Actor
_WITHDRAWABLE = (S.submitted, S.viewed, S.held, S.shortlisted, S.advanced)

# (from, to) -> actors allowed to make that move
RULES: dict[tuple[State, State], frozenset[Actor]] = {
    (S.draft, S.queued): frozenset({A.career_agent}),
    (S.draft, S.submitted): frozenset({A.applicant}),
    (S.queued, S.needs_approval): frozenset({A.career_agent}),
    (S.queued, S.submitted): frozenset({A.career_agent}),
    (S.queued, S.skipped): frozenset({A.career_agent}),
    (S.needs_approval, S.submitted): frozenset({A.applicant}),
    (S.needs_approval, S.skipped): frozenset({A.applicant}),
    (S.submitted, S.viewed): frozenset({A.poster}),
    (S.viewed, S.shortlisted): frozenset({A.poster}),
    (S.viewed, S.held): frozenset({A.poster}),
    (S.viewed, S.declined): frozenset({A.poster}),
    (S.held, S.shortlisted): frozenset({A.poster}),
    (S.held, S.declined): frozenset({A.poster}),
    (S.shortlisted, S.advanced): frozenset({A.poster}),
    (S.shortlisted, S.declined): frozenset({A.poster}),
    (S.advanced, S.offered): frozenset({A.poster}),
    (S.advanced, S.declined): frozenset({A.poster}),
    (S.offered, S.accepted): frozenset({A.applicant}),
    (S.offered, S.rejected_offer): frozenset({A.applicant}),
    **{(s, S.withdrawn): frozenset({A.applicant}) for s in _WITHDRAWABLE},
    # "hire": the organisation offers the volunteer a place straight from the screened list
    **{(s, S.offered): frozenset({A.poster}) for s in (S.viewed, S.held, S.shortlisted)},
    # the window closed before this draft was sent: nobody can apply any more (reason: window_closed)
    (S.draft, S.skipped): frozenset({A.system}),
    (S.queued, S.skipped): frozenset({A.career_agent, A.system}),
    (S.needs_approval, S.skipped): frozenset({A.applicant, A.system}),
    # the project filled (or was cancelled): everyone not hired is closed and their coach opens
    **{(s, S.closed): frozenset({A.system}) for s in (S.submitted, S.viewed, S.held, S.shortlisted, S.advanced)},
}

TERMINAL = frozenset({S.skipped, S.accepted, S.rejected_offer, S.declined, S.withdrawn, S.closed})
COACH_STATES = frozenset({S.declined, S.closed})
REASON_REQUIRED = frozenset({S.declined, S.skipped})


class IllegalTransition(ValueError):
    pass


class Transition(BaseModel):
    frm: State
    to: State
    actor: Actor
    reason: str | None = None
    ts: datetime


class Application(BaseModel):
    id: str
    person_id: str
    opportunity_id: str
    idempotency_key: str
    mandate_version: int | None = None
    mode: str  # auto | approved | manual
    resume_id: str | None = None
    note_id: str | None = None
    state: State = State.draft
    history: list[Transition] = []

    @property
    def coach_available(self) -> bool:
        return self.state in COACH_STATES


def idempotency_key(person_id: str, opportunity_id: str, mandate_version: int | None) -> str:
    raw = f"{person_id}|{opportunity_id}|{mandate_version if mandate_version is not None else 'manual'}"
    return hashlib.sha256(raw.encode()).hexdigest()


def transition(app: Application, to: State, actor: Actor, reason: str | None = None) -> Event:
    """Apply a move in place and return the Event to append to the log."""
    allowed = RULES.get((app.state, to))
    if allowed is None:
        raise IllegalTransition(f"{app.state} -> {to} is not a legal move")
    if actor not in allowed:
        raise IllegalTransition(f"{actor} may not move {app.state} -> {to}")
    if to in REASON_REQUIRED and not reason:
        raise IllegalTransition(f"moving to {to} needs a reason")
    now = datetime.now(UTC)
    app.history.append(Transition(frm=app.state, to=to, actor=actor, reason=reason, ts=now))
    frm, app.state = app.state, to
    return Event(
        id=uuid.uuid4().hex,
        ts=now,
        actor=actor,
        kind=f"application.{to}",
        subject_id=app.id,
        payload_hash=hashlib.sha256(f"{frm}>{to}|{reason or ''}".encode()).hexdigest(),
    )
