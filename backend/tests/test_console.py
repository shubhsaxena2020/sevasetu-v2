"""GET /postings/mine: the poster console's list of my organisation's postings."""

from test_api import URL, org_of, tok, world  # noqa: F401  (world is a fixture)

import pytest

from sevasetu.seed import demo

pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")


def test_mine_lists_own_postings_with_counts_and_rubric(world):  # noqa: F811
    b, c, _ = world
    poster = tok(c, "poster-gomti", "poster", org_of(b, demo.GIG))
    r = c.get("/postings/mine", headers=poster)
    assert r.status_code == 200
    items = {i["id"]: i for i in r.json()["items"]}
    gig = items[demo.GIG]
    assert gig["applicants"] > 0
    assert gig["rubric"]["version"] >= 1 and gig["rubric"]["criteria"]
    assert "demo-drive" not in items  # another organisation's posting


def test_mine_needs_poster_or_organiser(world):  # noqa: F811
    _, c, _ = world
    assert c.get("/postings/mine").status_code == 401
    assert c.get("/postings/mine", headers=tok(c, demo.AARTI)).status_code == 403
