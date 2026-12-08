from types import SimpleNamespace as NS

from sevasetu.engines.match import person_skill_set, score

AV = {"hours_per_week": 6, "days": "weekends"}


def proj(**kw):
    base = dict(skills=["Canva"], cause_area="education", mode="onsite", district="Lucknow", state="Uttar Pradesh",
                schedule={"hours_per_week": 4, "days": "weekends"})
    return NS(**{**base, **kw})


def sc(opp, skills=("canva",), interests=("education",), av=AV, district="Lucknow", state="Uttar Pradesh",
       radius="district"):
    return score(set(skills), list(interests), av, district, state, radius, opp)


def test_perfect_match_is_100_with_one_plain_sentence():
    m = sc(proj())
    assert m.score == 100 and m.skip_reason is None
    assert (m.parts.skills, m.parts.interests, m.parts.availability, m.parts.location) == (40, 20, 20, 20)
    assert m.reason == ("Matches your Canva skill and your interest in education; weekends fit your availability; "
                        "in Lucknow, your district.")


def test_skills_partial_overlap_and_open_to_anyone():
    two = proj(skills=["Canva", "Writing"])
    assert sc(two).parts.skills == 20
    assert sc(two, skills=()).parts.skills == 0
    none_required = sc(proj(skills=[]), skills=(), interests=("health",))
    assert none_required.parts.skills == 30 and "Open to beginners" in none_required.reason


def test_person_skill_set_is_whole_word_and_case_insensitive():
    got = person_skill_set(["I know JavaScript and canva", "Teaching"], ["Java", "Canva", "Teaching"])
    assert got == {"canva", "teaching"}


def test_interests_full_half_none():
    assert sc(proj(), interests=("health",)).parts.interests == 0
    assert sc(proj(), interests=()).parts.interests == 10
    assert sc(proj(cause_area=None)).parts.interests == 10


def test_days_hard_rule_no_overlap():
    m = sc(proj(schedule={"hours_per_week": 4, "days": "weekdays"}))
    assert m.skip_reason and "does not overlap" in m.skip_reason
    assert sc(proj(schedule={"hours_per_week": 4, "days": "any"})).skip_reason is None
    assert sc(proj(), av={"hours_per_week": 6, "days": "any"}).skip_reason is None


def test_hours_partial_credit_then_hard_skip():
    near = sc(proj(schedule={"hours_per_week": 8, "days": "weekends"}))  # 8 needed, 6 free
    assert near.skip_reason is None and 10 < near.parts.availability < 20
    far = sc(proj(schedule={"hours_per_week": 14, "days": "weekends"}))  # more than twice
    assert far.skip_reason and "14 hours a week" in far.skip_reason


def test_location_rules():
    assert sc(proj(mode="remote", district=None)).parts.location == 20
    assert sc(proj(mode="hybrid", district="Kanpur")).parts.location == 20
    far = sc(proj(district="Kanpur"))  # radius district, different district
    assert far.skip_reason and "travel radius" in far.skip_reason
    ok = sc(proj(district="Kanpur"), radius="state")
    assert ok.skip_reason is None and ok.parts.location == 10 and "in your state" in ok.reason
    other_state = sc(proj(district="Patna", state="Bihar"), radius="state")
    assert other_state.skip_reason
    remote_only = sc(proj(), radius="remote_only")
    assert remote_only.skip_reason and "remote" in remote_only.skip_reason
    assert sc(proj(mode="remote"), radius="remote_only").skip_reason is None


def test_unknown_home_is_neutral_not_a_skip():
    m = sc(proj(), district=None, state=None)
    assert m.skip_reason is None and m.parts.location == 10
