"""Skill-gap ROI and coverage gaps: the pure engines, then the two endpoints."""

from test_api import URL, org_of, tok, world  # noqa: F401  (world is a fixture)

import pytest

from sevasetu.engines import coverage, skillgap
from sevasetu.engines.skillgap import Posting
from sevasetu.seed import demo


# ---- coverage engine --------------------------------------------------------------------------

def test_coverage_suppresses_small_areas_and_ranks_worst_first():
    people = {"Pune": 10, "Sitapur": 14, "Tiny Town": 9, "Ahmadabad": 12}
    places = [("Pune", None, False)] * 5 + [("Ahmedabad", None, False)] * 6 + [(None, None, True)] * 7 \
        + [("offline", None, False)] * 2
    out = coverage.compute(people, places)
    areas = [r["area"] for r in out["rows"]]
    assert "Tiny Town" not in areas and out["areas_suppressed"] == 1 and out["seekers_in_suppressed_areas"] == 9
    assert areas == ["Sitapur", "Ahmadabad", "Pune"]  # worst ratio first (ties: more seekers); spellings join
    assert out["rows"][0] == {"area": "Sitapur", "seekers": 14, "opportunities": 0, "opps_per_100_seekers": 0.0,
                              "flag": "gap"}
    assert out["rows"][1]["opps_per_100_seekers"] == 50.0 and out["rows"][1]["flag"] == "ok"
    assert out["remote_opportunities"] == 7 and out["unplaced_onsite_opportunities"] == 2  # never added to an area


def test_coverage_exactly_ten_is_shown():
    out = coverage.compute({"A": 10, "B": 9}, [])
    assert [r["area"] for r in out["rows"]] == ["A"]


# ---- skill-gap engine -------------------------------------------------------------------------

def _post(i, skills, pay=None, type_="job", min_age=15):
    return Posting(id=f"p{i}", cluster=f"c{i}", type=type_, title=f"Role {i}", skills=tuple(skills), min_age=min_age,
                   pay=pay)


def test_skillgap_picks_the_skill_that_unlocks_most_and_hides_thin_medians():
    profile = ["Canva", "Photoshop"]
    posts = [_post(i, ["Canva", "Zebra Skill"], pay=20_000 + i) for i in range(12)]            # 12 miss Zebra Skill
    posts += [_post(100 + i, ["Canva", "Quokka Skill"], pay=30_000) for i in range(3)]         # 3 miss Quokka Skill
    posts += [_post(200 + i, ["Canva"], pay=10_000 + i) for i in range(10)]                    # already reachable
    posts += [_post(300, ["Zebra Skill"], min_age=18)]                                          # adults only
    out = skillgap.analyse(profile, 17, None, posts)
    assert out["reachable_now"] == 10 and out["eligible_postings"] == 25
    z, q = out["skills"][0], out["skills"][1]
    assert z["skill"] == "Zebra Skill" and z["unlocks"] == 12 and z["pay_n"] == 12
    assert z["median_pay_inr_month"] is not None and z["median_pay_delta_inr_month"] is not None
    assert q["skill"] == "Quokka Skill" and q["unlocks"] == 3 and q["pay_n"] == 3
    assert q["median_pay_inr_month"] is None and q["median_pay_delta_inr_month"] is None  # n < 10: not enough data
    assert out["total_unlocked"] == 15


def test_skillgap_respects_mandate_types_age_and_duplicates():
    posts = [_post(1, ["Zebra Skill"], type_="job"), _post(2, ["Zebra Skill"], type_="internship"),
             _post(3, ["Zebra Skill"], type_="learning")]
    dup = Posting(id="x", cluster="c1", type="job", title="same posting elsewhere", skills=("Zebra Skill",),
                  min_age=15, pay=None)
    out = skillgap.analyse(["Canva"], 17, ["internship"], posts + [dup])
    assert out["skills"][0]["unlocks"] == 1 and out["skills"][0]["by_type"] == {"internship": 1}
    out = skillgap.analyse(["Canva"], 17, None, posts + [dup])
    assert out["skills"][0]["unlocks"] == 2  # learning courses teach skills, they do not require them; dup collapsed


def test_skillgap_two_missing_skills_unlock_together():
    posts = [_post(i, ["Zebra Skill", "Quokka Skill"]) for i in range(4)]
    out = skillgap.analyse(["Canva"], 20, None, posts)
    assert out["total_unlocked"] == 4 and len(out["skills"]) == 1 and out["skills"][0]["unlocks"] == 4


# ---- endpoints --------------------------------------------------------------------------------

needs_db = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")


@needs_db
def test_skill_gaps_endpoint_for_a_seeker(world):  # noqa: F811
    _, c, _ = world
    r = c.get("/me/skill-gaps", headers=tok(c, demo.AARTI))
    assert r.status_code == 200
    d = r.json()
    assert d["person_id"] == demo.AARTI and "synthetic" in d["label"] and "SevaSim" not in str(d)
    assert d["eligible_postings"] >= d["reachable_now"] + d["one_or_two_skills_away"]
    assert 0 < len(d["skills"]) <= 3 and d["total_unlocked"] == sum(s["unlocks"] for s in d["skills"])
    mine = {"canva", "scratch", "python (basic)"}
    for s in d["skills"]:
        assert s["unlocks"] > 0 and s["skill"].lower() not in mine and isinstance(s["learn_it"], list)
        if s["pay_n"] < d["min_n"]:
            assert s["median_pay_inr_month"] is None and s["median_pay_delta_inr_month"] is None


@needs_db
def test_skill_gaps_is_seeker_only(world):  # noqa: F811
    _, c, _ = world
    assert c.get("/me/skill-gaps").status_code == 401
    assert c.get("/me/skill-gaps", headers=tok(c, "admin-1", "admin")).status_code == 403


@needs_db
def test_coverage_endpoint_hides_small_cells(world):  # noqa: F811
    b, c, _ = world
    r = c.get("/analytics/coverage", headers=tok(c, "admin-1", "admin"))
    assert r.status_code == 200
    d = r.json()
    assert "synthetic" in d["label"] and "SevaSim" not in str(d)
    assert all(row["seekers"] >= 10 for row in d["rows"])
    assert d["areas_shown"] + d["areas_suppressed"] == d["areas_total"] == len(d["rows"]) + d["areas_suppressed"]
    assert d["seekers_total"] >= d["seekers_in_suppressed_areas"]
    assert [x["opps_per_100_seekers"] for x in d["rows"]] == sorted(x["opps_per_100_seekers"] for x in d["rows"])
    assert d["remote_opportunities"] >= 0
    assert c.get("/analytics/coverage", headers=tok(c, "org-1", "organiser", org_of(b, demo.GIG))).status_code == 200


@needs_db
def test_coverage_roles(world):  # noqa: F811
    b, c, _ = world
    assert c.get("/analytics/coverage").status_code == 401
    assert c.get("/analytics/coverage", headers=tok(c, demo.AARTI)).status_code == 403
    assert c.get("/analytics/coverage", headers=tok(c, "poster-1", "poster", org_of(b, demo.GIG))).status_code == 403
