"""Concept-v3 project seed: the pure generators (no database, no raw datasets)."""

from collections import Counter
from datetime import datetime

import pytest

from sevasetu.seed import projects as P
from sevasetu.seed import projects_data as D

NOW = datetime.fromisoformat("2026-12-09T10:00:00+05:30")


@pytest.fixture(scope="module")
def world():
    orgs = P.make_orgs()
    return orgs, P.make_projects(orgs, NOW), P.make_past_projects(orgs, NOW)


def test_orgs_mix_and_verification():
    orgs = P.make_orgs()
    assert Counter(o["kind"] for o in orgs) == {"government": 8, "ngo": 22, "institution": 12, "company": 10, "individual": 8}
    assert all(o["id"].startswith("org-v3-") for o in orgs) and len({o["id"] for o in orgs}) == 60
    assert not any(o["verified"] for o in orgs if o["kind"] == "individual")
    non_ind = [o for o in orgs if o["kind"] != "individual"]
    assert 0.75 <= sum(o["verified"] for o in non_ind) / len(non_ind) <= 0.85
    assert all(o["verified_by"] for o in orgs if o["verified"])


def test_pay_mode_and_cause_mix(world):
    _, rows, _ = world
    assert len(rows) == 800 and len({r["id"] for r in rows}) == 800
    n = len(rows)
    pay = Counter(r["pay_kind"] for r in rows)
    assert abs(pay["unpaid"] / n - 0.70) <= 0.05 and abs(pay["stipend"] / n - 0.20) <= 0.05 and abs(pay["paid"] / n - 0.10) <= 0.05
    assert all(500 <= r["pay_amount_inr"] <= 5000 and r["pay_amount_inr"] % 500 == 0 for r in rows if r["pay_kind"] == "stipend")
    assert all(2000 <= r["pay_amount_inr"] <= 25000 and r["pay_amount_inr"] % 500 == 0 for r in rows if r["pay_kind"] == "paid")
    mode = Counter(r["mode"] for r in rows)
    assert abs(mode["onsite"] / n - 0.65) <= 0.05 and abs(mode["remote"] / n - 0.20) <= 0.05
    assert set(Counter(r["cause_area"] for r in rows)) == set(D.CAUSES)


def test_lucknow_heaviest_and_up_only(world):
    _, rows, _ = world
    d = Counter(r["district"] for r in rows if r["district"])
    top = d.most_common()
    assert top[0][0] == "Lucknow" and top[0][1] > 2 * top[1][1]
    assert all(r["state"] == "Uttar Pradesh" for r in rows)
    assert all(r["district"] is None for r in rows if r["mode"] == "remote")


def test_every_row_passes_check_rules_and_titles_unique(world):
    _, rows, past = world
    assert all(not P.check_row(r) for r in rows + past)
    assert len({r["title"].lower() for r in rows}) == 800
    haz = [r for r in rows if r["hazardous"]]
    assert 30 <= len(haz) <= 50 and all(r["min_age"] == 18 and r["mode"] != "remote" for r in haz)
    teams = [r for r in rows if r["team"]]
    assert 0.15 <= len(teams) / 800 <= 0.25 and all(r["team"]["roles"] and r["team"]["min"] <= r["team"]["max"] for r in teams)
    for r in rows:
        s = r["schedule"]
        assert s["days"] in ("weekdays", "weekends", "any") and 2 <= s["hours_per_week"] <= 15 and s["start"] < s["end"]


def test_scam_shield_hides_the_bad_ones_and_flags_labour(world):
    _, rows, _ = world
    low = [r for r in rows if r["trust_score"] < 0.5]
    assert len(low) == 10 and all(r["trust_reasons"] for r in low)
    assert all(r["trust_score"] == 1.0 for r in rows if r["trust_score"] >= 0.5)  # no accidental hits on ordinary text
    flagged = [r for r in rows if r["review_flags"]]
    assert len(flagged) == 3 and all(r["review_flags"] == ["possible_unpaid_labour"] and r["pay_kind"] == "unpaid" for r in flagged)
    assert all(r["trust_score"] == 1.0 for r in flagged)  # held for review, not scam-hidden


def test_past_projects_for_ratings(world):
    orgs, _, past = world
    assert len(past) == 8
    bad = [r for r in past if r["org_id"].startswith("org-v3-ind-")]
    assert len(bad) == 3 and all(r["pay_kind"] == "paid" for r in bad)
    assert all(r["valid_through"] < NOW for r in past)


def test_deterministic(world):
    orgs, rows, past = world
    assert P.make_projects(orgs, NOW) == rows and P.make_past_projects(orgs, NOW) == past


def test_people_profiles_stable_and_explicit_ones():
    assert P.person_profile("p-x") == P.person_profile("p-x")
    pr = P.person_profile("p-y")
    assert 1 <= len(pr["interests"]) <= 3 and set(pr["interests"]) <= set(D.CAUSES)
    assert P.EXPLICIT["p-aarti"]["interests"] == ["education", "digital_inclusion"]
    assert D.DISTRICT_STATE["Lucknow"] == "Uttar Pradesh" and D.DISTRICT_STATE["Kolkata"] == "West Bengal"


def test_classify_org():
    assert P.classify_org("Gomti Reading Circle") == "ngo" and P.classify_org("Awadh Code Club") == "institution"
    assert P.classify_org("Delhi Public School") == "institution" and P.classify_org("Acme Analytics") == "company"
