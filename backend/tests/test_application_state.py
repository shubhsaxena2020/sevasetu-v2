import pytest

from sevasetu.domain.application import (
    RULES,
    Actor,
    Application,
    IllegalTransition,
    State,
    idempotency_key,
    transition,
)


def make(state=State.draft):
    return Application(
        id="a1", person_id="p1", opportunity_id="o1",
        idempotency_key=idempotency_key("p1", "o1", 1), mode="auto", state=state,
    )


def test_agent_happy_path_to_offer():
    app = make()
    transition(app, State.queued, Actor.career_agent)
    transition(app, State.submitted, Actor.career_agent)
    transition(app, State.viewed, Actor.poster)
    transition(app, State.shortlisted, Actor.poster)
    transition(app, State.advanced, Actor.poster)
    transition(app, State.offered, Actor.poster)
    ev = transition(app, State.accepted, Actor.applicant)
    assert app.state == State.accepted
    assert ev.kind == "application.accepted" and ev.subject_id == "a1"
    assert [t.to for t in app.history][-1] == State.accepted
    assert len(app.history) == 7


@pytest.mark.parametrize("frm,to", [k for k in RULES if k[1] == State.declined])
def test_only_a_human_poster_can_decline(frm, to):
    for actor in (Actor.career_agent, Actor.applicant, Actor.system):
        with pytest.raises(IllegalTransition):
            transition(make(frm), to, actor, reason="x")
    transition(make(frm), to, Actor.poster, reason="missing_must_have")


def test_no_ai_actor_can_touch_poster_decisions():
    poster_moves = [k for k, actors in RULES.items() if Actor.poster in actors]
    assert poster_moves
    for k in poster_moves:
        assert RULES[k] == frozenset({Actor.poster})


def test_decline_and_skip_need_a_reason():
    with pytest.raises(IllegalTransition):
        transition(make(State.viewed), State.declined, Actor.poster)
    with pytest.raises(IllegalTransition):
        transition(make(State.queued), State.skipped, Actor.career_agent)
    transition(make(State.queued), State.skipped, Actor.career_agent, reason="fit_below_0.70")


def test_illegal_moves_raise_and_leave_state_unchanged():
    app = make()
    with pytest.raises(IllegalTransition):
        transition(app, State.offered, Actor.poster)
    assert app.state == State.draft and app.history == []


@pytest.mark.parametrize("state", [State.accepted, State.declined, State.withdrawn, State.closed, State.skipped])
def test_terminal_states_have_no_exits(state):
    assert not [k for k in RULES if k[0] == state]


def test_coach_only_after_decline_or_close():
    app = make(State.viewed)
    assert not app.coach_available
    transition(app, State.declined, Actor.poster, reason="gap")
    assert app.coach_available
    app2 = make(State.held)
    transition(app2, State.closed, Actor.system)
    assert app2.coach_available


def test_needs_approval_requires_the_human_applicant():
    app = make(State.queued)
    transition(app, State.needs_approval, Actor.career_agent)
    with pytest.raises(IllegalTransition):
        transition(app, State.submitted, Actor.career_agent)
    transition(app, State.submitted, Actor.applicant)


def test_idempotency_key_is_stable_and_distinct():
    assert idempotency_key("p1", "o1", 1) == idempotency_key("p1", "o1", 1)
    assert idempotency_key("p1", "o1", 1) != idempotency_key("p1", "o1", 2)
    assert idempotency_key("p1", "o1", None) != idempotency_key("p1", "o1", 1)
