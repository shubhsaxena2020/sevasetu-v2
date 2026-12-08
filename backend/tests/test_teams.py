import time

from sevasetu.domain.opportunity import TeamSpec
from sevasetu.engines.teams import Member, form_teams, repair

SPEC = TeamSpec(min=3, max=4, roles=["dev", "design"])


def m(i, age=20, roles=("dev",), skills=("python",), langs=("en",), consent=True):
    return Member(id=i, age=age, roles=frozenset(roles), skills=frozenset(skills), languages=frozenset(langs),
                  hours_per_week=10, consent=consent)


def assert_valid(res, members, spec=SPEC, organiser_led=False):
    idx = {x.id: x for x in members}
    seen = set()
    for team, ex in zip(res["teams"], res["explanations"]):
        assert spec.min <= len(team) <= spec.max
        assert not seen & set(team)
        seen |= set(team)
        for r in spec.roles:
            assert r in idx[ex["roles"][r]].roles and ex["roles"][r] in team
        assert all(ex["language"] in idx[i].languages for i in team)
        if not organiser_led:
            assert len({idx[i].age < 18 for i in team}) == 1, "teens and adults mixed"
        assert all(idx[i].consent for i in team)


def test_roles_sizes_language_consent():
    ms = [m("a"), m("b", roles=("design",), skills=("figma",)), m("c"), m("d", roles=("design",), langs=("hi",)),
          m("e", consent=False, roles=("design",))]
    res = form_teams(ms, SPEC, n_teams=1)
    assert_valid(res, ms)
    assert len(res["teams"]) == 1 and set(res["teams"][0]) == {"a", "b", "c"}  # d shares no language
    assert "e" not in res["unplaced"]  # non-consenting people are never considered


def test_teen_never_with_adult_unless_organiser_led():
    ms = [m("t1", 16), m("t2", 16, roles=("design",)), m("t3", 17), m("a1", 22), m("a2", 22, roles=("design",)),
          m("a3", 30)]
    res = form_teams(ms, SPEC, n_teams=2)
    assert_valid(res, ms)
    assert len(res["teams"]) == 2
    mixed = [m("t1", 16), m("t2", 16, roles=("design",)), m("a1", 22)]
    assert form_teams(mixed, SPEC, n_teams=1)["teams"] == []
    led = form_teams(mixed, SPEC, n_teams=1, organiser_led=True)
    assert_valid(led, mixed, organiser_led=True)
    assert len(led["teams"]) == 1


def test_diversity_prefers_distinct_skills():
    ms = [m("a", skills=("python",)), m("b", roles=("design",), skills=("figma",)), m("c", skills=("python",)),
          m("d", skills=("sql",))]
    res = form_teams(ms, TeamSpec(min=3, max=3, roles=["dev", "design"]), n_teams=1)
    assert "d" in res["teams"][0]  # sql adds a new skill; a second python doesn't


def test_repair_after_dropout_keeps_others():
    ms = [m(f"d{i}", skills=(f"s{i}",)) for i in range(6)] + [
        m(f"g{i}", roles=("design",), skills=("figma",)) for i in range(3)]
    res = form_teams(ms, SPEC, n_teams=2)
    assert_valid(res, ms)
    leaver = res["teams"][0][0]
    fixed = repair(res["teams"], leaver, ms, SPEC)
    assert_valid(fixed, [x for x in ms if x.id != leaver])
    assert leaver not in {i for t in fixed["teams"] for i in t}
    assert any(set(res["teams"][1]) <= set(t) for t in fixed["teams"])


def test_forty_members_fast():
    ms = [m(f"p{i:02d}", age=16 if i < 12 else 21, roles=("design",) if i % 4 == 0 else ("dev",),
            skills=(f"s{i % 9}",), langs=("en", "hi") if i % 3 else ("hi",)) for i in range(40)]
    t0 = time.perf_counter()
    res = form_teams(ms, SPEC)
    assert time.perf_counter() - t0 < 3.0
    assert_valid(res, ms)
    assert len({i for t in res["teams"] for i in t}) >= 30
    leaver = res["teams"][0][0]
    t0 = time.perf_counter()
    fixed = repair(res["teams"], leaver, ms, SPEC)
    assert time.perf_counter() - t0 < 1.5
    assert_valid(fixed, [x for x in ms if x.id != leaver])


def test_unplaced_people_get_a_reason():
    ms = [m("a"), m("b", roles=("design",)), m("c"), m("d"), m("e"), m("f", langs=("hi",))]  # five share a language, max 4
    res = form_teams(ms, SPEC, n_teams=1)
    reasons = res["unplaced_reasons"]
    assert set(reasons) == set(res["unplaced"]) and "f" in reasons
    assert "language" in reasons["f"]
    assert any("full" in r for i, r in reasons.items() if i != "f")
