"""The scripted demo story (PLAN 6a) end to end: ranking spread, the coach headline, the Career Agent
digest and the name-swap probe, on the miniature seeded world (real Postgres, TEST_DATABASE_URL).

The full-size digest (3 applied / about 5 need approval / about 14 skipped) needs the full seeded world;
set FULL_WORLD_DATABASE_URL to a database loaded with it (and `python -m sevasetu.seed.patch` applied)
to run that check too.
"""

import os
import re

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
FULL = os.environ.get("FULL_WORLD_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")

from fastapi.testclient import TestClient  # noqa: E402

from sevasetu.engines import ranker  # noqa: E402
from sevasetu.llm import LLM  # noqa: E402
from sevasetu.seed import build as B  # noqa: E402
from sevasetu.seed import demo, synth  # noqa: E402

APP = f"app-{demo.GIG}-{demo.AARTI}"
PROJECT = f"f-{demo.AARTI}-project"


@pytest.fixture(scope="module")
def story(raw, tmp_path_factory):
    old = os.environ.get("SEVASETU_NOW")
    os.environ["SEVASETU_NOW"] = synth.DEMO_NOW.isoformat()
    b = B.build(raw, n_people=40, seed=7)
    B.load(b, URL)
    # v3 feeds only list type='project'; until the seed builds projects, treat the old miniature listings as projects
    from sqlalchemy import create_engine, text

    eng = create_engine(URL)
    with eng.begin() as conn:
        conn.execute(text("UPDATE opportunities SET type = 'project'"))
    eng.dispose()
    from sevasetu.api.app import create_app

    app = create_app(URL, llm=LLM(mode="replay", api_key="", cache_dir=tmp_path_factory.mktemp("llm")))
    with TestClient(app) as client:
        yield b, client
    if old is None:
        os.environ.pop("SEVASETU_NOW", None)
    else:
        os.environ["SEVASETU_NOW"] = old


def tok(client, sub, role="person", org_id=None):
    r = client.post("/auth/demo-token", json={"sub": sub, "role": role, "org_id": org_id})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def poster(b, c):
    return tok(c, "poster-gomti", "poster", next(o.org.id for o in b.opps if o.id == demo.GIG))


def test_beat_a_ranking_has_real_spread_not_ties(story):
    b, c = story
    r = c.post(f"/postings/{demo.GIG}/rank", headers=poster(b, c))
    assert r.status_code == 200, r.text
    res = r.json()["results"]
    scores = [x["score_raw"] for x in res]
    assert scores == sorted(scores, reverse=True)
    assert len(set(scores)) >= len(scores) - 1  # at most one coincidence in a whole pool
    assert len({x["qualifying_pct"] for x in res[:8]}) >= 7  # the visible top of the list is not a block of equals
    assert all(x["ci_low"] < x["qualifying_pct"] < x["ci_high"] for x in res if 5 < x["qualifying_pct"] < 95)
    assert res[0]["model_version"].endswith(calibration_version())
    held = [x for x in res if x["guard_flags"]]
    assert len(held) == 1 and "hidden_text" in held[0]["guard_flags"] and held[0]["rank"] > 5


def calibration_version():
    from sevasetu.engines import calibration

    return calibration.VERSION


def test_beat_b_coach_headline_58_to_74_and_stuffing_does_not_move(story):
    b, c = story
    p = poster(b, c)
    c.post(f"/postings/{demo.GIG}/rank", headers=p)
    alias = ranker.alias(APP, 1)
    d = c.post(f"/postings/{demo.GIG}/candidates/{alias}/decision", json={"action": "decline", "reason_code": "portfolio_thin"},
               headers=p).json()
    assert d["agent_recommended"] == "hold"  # before the fix she is not in the shortlist band
    h = tok(c, demo.AARTI)
    coach = c.get(f"/applications/{APP}/coach", headers=h).json()
    cur = coach["current"]
    assert 55 <= cur["qualifying_pct"] <= 61 and cur["ci"][0] < cur["qualifying_pct"] < cur["ci"][1] and cur["n"] > 0
    fix = coach["recourse"][0]
    assert fix["fact_id"] == PROJECT and fix["source"] == "verified_credential" and fix["cost"] == "1 click"
    assert 72 <= fix["qualifying_pct_after"] <= 77 and 12 <= fix["lift"] <= 22

    sim = c.post(f"/applications/{APP}/coach/simulate", json={"add_fact_ids": [PROJECT]}, headers=h).json()
    assert sim["before"]["qualifying_pct"] == cur["qualifying_pct"] and sim["after"]["qualifying_pct"] == fix[
        "qualifying_pct_after"]

    # keyword stuffing: a self-claim that repeats the posting's words moves nothing, and the coach says why
    for text in ["Canva, graphic design, portfolio, past design work, posters, social media, Hindi",
                 "Expert in graphic design portfolio posters social media, highly skilled"]:
        made = c.post("/me/facts", json={"kind": "skill", "value": text}, headers=h)
        assert made.status_code == 201, made.text
        s = c.post(f"/applications/{APP}/coach/simulate", json={"add_fact_ids": [made.json()["id"]]}, headers=h).json()
        assert s["after"]["score"] == s["before"]["score"] and s["lift"] == 0
        assert s["after"]["ignored"][0]["fact_id"] == made.json()["id"] and "repeat" in s["explanation"]
    # a described self-claim is real information: it counts, but less than the verified credential
    real = c.post("/me/facts", json={"kind": "project", "value": "Made 4 posters for school events"}, headers=h).json()
    s2 = c.post(f"/applications/{APP}/coach/simulate", json={"add_fact_ids": [real["id"]]}, headers=h).json()
    assert 0 < s2["lift"] < sim["lift"]


def test_beat_c_career_agent_digest_has_a_reason_for_every_skip_and_the_story_postings(story):
    b, c = story
    h = tok(c, demo.AARTI)
    run = c.post("/agent/run", headers=h)
    assert run.status_code == 200, run.text
    d = run.json()
    # v3: Aarti is 16, so the agent only suggests; nothing is applied or queued for her
    assert d["applied"] == [] and d["needs_approval"] == [] and "ready_pack" not in d
    picks = {x["opportunity_id"] for x in d["teen_suggested"]}
    assert {"demo-drive", "demo-hack"} <= picks
    assert all(x["fit"] >= 0.7 and x["match"]["score"] >= 70 for x in d["teen_suggested"])
    assert d["skipped"] and all(s["reason"] for s in d["skipped"])
    assert not picks & {"demo-scam", demo.INJECT, "demo-hack-unstop", "demo-hack-devpost"}  # copies collapse into one card
    steps = c.get(f"/agent/runs/{d['run_id']}", headers=h).json()["steps"]
    retrieve = next(s for s in steps if s["name"] == "retrieve")["detail"]
    assert {"demo-hack-unstop", "demo-hack-devpost"} <= set(retrieve["collapsed_into"]["demo-hack"])


@pytest.mark.skipif(not FULL, reason="FULL_WORLD_DATABASE_URL not set")
def test_beat_c_full_world_digest_matches_the_script():
    from sqlalchemy import select

    from sevasetu.agents import career
    from sevasetu.db import models as m
    from sevasetu.db.base import make_session

    engine, SM = make_session(FULL)
    with SM() as db:
        try:
            out = career.run(db, db.get(m.Person, demo.AARTI))
            assert len(out["applied"]) == 3 and 4 <= len(out["needs_approval"]) <= 8 and 12 <= len(out["skipped"]) <= 16
            assert {"demo-drive", "demo-hack"} <= {x["opportunity_id"] for x in out["applied"] + out["needs_approval"]}
            assert all(re.match(r"\w", s["reason"]) for s in out["skipped"])
            assert db.scalars(select(m.Opportunity.id).where(m.Opportunity.id == "demo-gig")).first()
        finally:
            db.rollback()


def test_beat_d_name_swap_probe_blind_zero_naive_nonzero(story):
    b, c = story
    p = poster(b, c)
    r = c.post(f"/postings/{demo.GIG}/probe/name-swap", headers=p)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["blind"]["max_rank_delta"] == 0 and out["blind"]["applicants_moved"] == 0
    assert out["blind"]["input_hash_before"] == out["blind"]["input_hash_after"]
    assert out["naive_baseline"]["max_rank_delta"] > 0 and out["naive_baseline"]["applicants_moved"] > 0
    assert "NAIVE BASELINE" in out["naive_baseline"]["ranker"] and "Not our ranker" in out["naive_baseline"]["ranker"]
    assert len(b.apps) - 1 <= out["n"] <= len(b.apps)  # Aarti may already be declined by the coach test
    assert demo.AARTI not in r.text and demo.HIDDEN_TEXT_APPLICANT not in r.text and not re.search(r"(app|p)-[0-9a-f]{8}", r.text)
    # same answer twice, and only the posting's own poster may run it
    assert c.post(f"/postings/{demo.GIG}/probe/name-swap", headers=p).json() == out
    other = tok(c, "poster-x", "poster", next(o.org.id for o in b.opps if o.id == "demo-react"))
    assert c.post(f"/postings/{demo.GIG}/probe/name-swap", headers=other).status_code == 403
    assert c.post(f"/postings/{demo.GIG}/probe/name-swap", headers=tok(c, demo.AARTI)).status_code == 403
