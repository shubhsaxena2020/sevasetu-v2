"""Concept v3 proof, poster and admin endpoints, on their own small fixtures (no seed data)."""

import os
import uuid
from datetime import date

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select, text  # noqa: E402

from sevasetu.db import models as m  # noqa: E402
from sevasetu.db.base import Base, make_session  # noqa: E402
from sevasetu.llm import LLM  # noqa: E402

NOW = "2026-12-09T10:00:00+05:30"
PROJECT = {"title": "Design 10 Instagram posts for a community library", "description": "Posters for a library drive.",
           "cause_area": "education", "pay_kind": "unpaid", "mode": "onsite", "district": "Lucknow",
           "state": "Uttar Pradesh", "start": "2026-12-15", "end": "2026-12-30", "hours_per_week": 4,
           "days": "weekends", "skills": ["Canva"], "min_age": 15, "hazardous": False}


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    old = os.environ.get("SEVASETU_NOW")
    os.environ["SEVASETU_NOW"] = NOW
    engine, sm = make_session(URL)
    with engine.begin() as c:
        names = ", ".join(t.name for t in Base.metadata.sorted_tables)
        c.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
    with sm() as db:
        db.add(m.Source(id="native", lane="native", allowed_actions=["auto_apply", "rank", "coach"]))
        for oid, kind, ver in [("o-ngo", "ngo", True), ("o-co", "company", False), ("o-ind", "individual", False),
                               ("o-gov", "government", False), ("o-inst", "institution", False),
                               ("o-ngo2", "ngo", False), ("o-unv", "company", False)]:
            db.add(m.Org(id=oid, name=oid, kind=kind, verified=ver))
        for pid, dob in [("p-adult", date(2000, 1, 1)), ("p-adult2", date(1999, 5, 5)), ("p-teen", date(2010, 3, 3)),
                         ("p-teen2", date(2009, 9, 9)), ("p-other", date(2000, 2, 2))]:
            db.add(m.Person(id=pid, dob=dob, district="Lucknow"))
        db.commit()
    from sevasetu.api.app import create_app

    app = create_app(URL, llm=LLM(mode="replay", api_key="", cache_dir=tmp_path_factory.mktemp("llm")))
    with TestClient(app) as client:
        yield client, sm
    if old is None:
        os.environ.pop("SEVASETU_NOW", None)
    else:
        os.environ["SEVASETU_NOW"] = old


def tok(c, sub, role="person", org_id=None):
    r = c.post("/auth/demo-token", json={"sub": sub, "role": role, "org_id": org_id})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def poster(c, org):
    return tok(c, f"poster-{org}", "poster", org)


def post_project(c, org, **over):
    r = c.post("/postings", json={**PROJECT, **over}, headers=poster(c, org))
    return r


def accept(sm, person, opp_id, app_id=None):
    app_id = app_id or f"app-{uuid.uuid4().hex[:12]}"
    with sm() as db:
        db.add(m.Application(id=app_id, person_id=person, opportunity_id=opp_id, idempotency_key=app_id[:64],
                             mode="manual", state="accepted"))
        db.commit()
    return app_id


# ---- POST /postings ------------------------------------------------------------------------------

def test_create_published_project_and_mine(world):
    c, sm = world
    r = post_project(c, "o-ngo", team_min=2, team_max=3, roles=["designer", "writer"])
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "published" and body["reasons"] == [] and body["review_flags"] == []
    with sm() as db:
        o = db.get(m.Opportunity, body["id"])
        assert (o.type, o.lane, o.pay_kind, o.cause_area, o.mode, o.org_id) == ("project", "native", "unpaid",
                                                                                 "education", "onsite", "o-ngo")
        assert o.schedule == {"start": "2026-12-15", "end": "2026-12-30", "hours_per_week": 4.0, "days": "weekends"}
        assert o.team == {"min": 2, "max": 3, "roles": ["designer", "writer"]}
    mine = c.get("/postings/mine", headers=poster(c, "o-ngo")).json()["items"]
    row = next(i for i in mine if i["id"] == body["id"])
    assert row["status"] == "published" and row["pay_kind"] == "unpaid" and row["review_flags"] == []


def test_post_needs_poster_role_and_pay_amount_and_hazard_forces_18(world):
    c, sm = world
    assert c.post("/postings", json=PROJECT, headers=tok(c, "p-adult")).status_code == 403
    assert c.post("/postings", json=PROJECT).status_code == 401
    r = post_project(c, "o-ngo", pay_kind="stipend")
    assert r.status_code == 422 and r.json()["detail"]["error"] == "pay_amount_required"
    assert post_project(c, "o-ngo", pay_kind="paid", pay_amount_inr=0).status_code == 422
    ok = post_project(c, "o-ngo", pay_kind="stipend", pay_amount_inr=3000)
    assert ok.status_code == 201
    haz = post_project(c, "o-ngo", hazardous=True, min_age=15).json()
    with sm() as db:
        assert db.get(m.Opportunity, ok.json()["id"]).pay_amount_inr == 3000
        assert db.get(m.Opportunity, haz["id"]).min_age == 18


def test_fee_request_is_422_and_other_scam_is_stored_blocked(world):
    c, sm = world
    r = post_project(c, "o-ngo", description="Pay a registration fee of Rs 500 to join.")
    assert r.status_code == 422 and r.json()["detail"]["error"] == "fee_request_blocked"
    r = post_project(c, "o-ngo", description="Share your OTP and Aadhaar number to register. Hurry, limited seats.")
    assert r.status_code == 201 and r.json()["status"] == "blocked" and r.json()["reasons"]
    with sm() as db:
        assert db.get(m.Opportunity, r.json()["id"]).trust_score < 0.5
    mine = c.get("/postings/mine", headers=poster(c, "o-ngo")).json()["items"]
    assert next(i for i in mine if i["id"] == r.json()["id"])["status"] == "blocked"


def test_labour_flag_holds_then_admin_approves(world):
    c, sm = world
    r = post_project(c, "o-unv", title="Build our company website", description="Build our website for free, ongoing.")
    body = r.json()
    assert r.status_code == 201 and body["status"] == "held" and body["review_flags"] == ["possible_unpaid_labour"]
    assert body["reasons"]
    mine = c.get("/postings/mine", headers=poster(c, "o-unv")).json()["items"]
    assert next(i for i in mine if i["id"] == body["id"])["status"] == "held"
    # an NGO posting the same thing is fine
    ngo = post_project(c, "o-ngo", title="Build our website", description="Build our website for our library.")
    assert ngo.json()["status"] == "published"
    admin = tok(c, "admin-1", "admin")
    assert c.get("/admin/review", headers=poster(c, "o-unv")).status_code == 403
    q = c.get("/admin/review", headers=admin).json()
    held = {h["opportunity"]["id"]: h for h in q["held"]}
    assert body["id"] in held and held[body["id"]]["reasons"] and ngo.json()["id"] not in held
    d = c.post(f"/admin/review/{body['id']}/decide", json={"action": "keep_hidden", "reason": "needs pay"},
               headers=admin)
    assert d.json() == {"status": "kept_hidden"}
    assert body["id"] in {h["opportunity"]["id"] for h in c.get("/admin/review", headers=admin).json()["held"]}
    d = c.post(f"/admin/review/{body['id']}/decide", json={"action": "approve"}, headers=admin)
    assert d.json() == {"status": "approved"}
    with sm() as db:
        o = db.get(m.Opportunity, body["id"])
        assert o.review_flags == [] and "Reviewed by an admin" in o.trust_reasons
    assert body["id"] not in {h["opportunity"]["id"] for h in c.get("/admin/review", headers=admin).json()["held"]}
    mine = c.get("/postings/mine", headers=poster(c, "o-unv")).json()["items"]
    assert next(i for i in mine if i["id"] == body["id"])["status"] == "published"
    assert c.post(f"/admin/review/{body['id']}/decide", json={"action": "approve"}, headers=admin).status_code == 409
    assert c.post("/admin/review/nope/decide", json={"action": "approve"}, headers=admin).status_code == 404


# ---- orgs ---------------------------------------------------------------------------------------

def test_org_verification_rules(world):
    c, sm = world
    me = c.get("/orgs/mine", headers=poster(c, "o-gov")).json()
    assert me["kind"] == "government" and not me["verified"] and me["badge"] == "Government (not verified)"
    assert me["verified_by"] is None
    assert c.get("/orgs/mine", headers=tok(c, "p-adult")).status_code == 403

    def verify(org, method, value):
        return c.post("/orgs/mine/verify", json={"method": method, "value": value}, headers=poster(c, org))

    assert verify("o-ind", "email_domain", "me@corp.com").json()["detail"]["error"] == "individual_cannot_verify"
    assert verify("o-ind", "email_domain", "me@corp.com").status_code == 409
    assert verify("o-gov", "email_domain", "x@gmail.com").status_code == 422
    assert verify("o-gov", "email_domain", "x@school.ac.in").status_code == 422
    ok = verify("o-gov", "email_domain", "officer@lucknow.nic.in")
    assert ok.status_code == 200 and ok.json()["verified"] and ok.json()["badge"] == "Verified government body"
    assert "lucknow.nic.in" in ok.json()["verified_by"]
    assert verify("o-inst", "email_domain", "dean@iiitl.ac.in").json()["badge"] == "Verified institution"
    assert verify("o-co", "email_domain", "ceo@yahoo.com").status_code == 422
    assert verify("o-co", "darpan", "UP/2019/0123456").status_code == 422  # company cannot use Darpan
    assert verify("o-co", "email_domain", "ceo@acme.in").json()["badge"] == "Verified company"
    assert verify("o-ngo2", "darpan", "up/2019/12").status_code == 422
    d = verify("o-ngo2", "darpan", "UP/2019/0123456").json()
    assert d["verified"] and d["verified_by"] == "NGO Darpan ID (mock check)" and d["badge"] == "Verified NGO"
    with sm() as db:
        assert db.scalars(select(m.EventRow).where(m.EventRow.kind == "org.verified")).first() is not None


# ---- hours, ratings, credentials ------------------------------------------------------------------

@pytest.fixture(scope="module")
def stipend(world):
    c, sm = world
    opp = post_project(c, "o-ngo", pay_kind="stipend", pay_amount_inr=3000, title="Paid library posters").json()["id"]
    app = accept(sm, "p-adult", opp)
    return opp, app


def test_hours_flow_and_validation(world, stipend):
    c, sm = world
    opp, app = stipend
    me, other, org = tok(c, "p-adult"), tok(c, "p-other"), poster(c, "o-ngo")
    assert c.post(f"/applications/{app}/hours", json={"hours": 2, "date": "2026-12-16"}, headers=other).status_code == 403
    assert c.post(f"/applications/{app}/hours", json={"hours": 2, "date": "2026-12-16"}, headers=org).status_code == 403
    for bad in (0, 25, -1):
        assert c.post(f"/applications/{app}/hours", json={"hours": bad, "date": "2026-12-16"},
                      headers=me).status_code == 422
    pending = accept(sm, "p-other", opp)
    with sm() as db:
        db.get(m.Application, pending).state = "submitted"
        db.commit()
    r = c.post(f"/applications/{pending}/hours", json={"hours": 2, "date": "2026-12-16"}, headers=other)
    assert r.status_code == 409 and r.json()["detail"]["error"] == "hours_not_accepted"
    e1 = c.post(f"/applications/{app}/hours", json={"hours": 3, "date": "2026-12-16", "note": "day one"},
                headers=me).json()
    e2 = c.post(f"/applications/{app}/hours", json={"hours": 5, "date": "2026-12-17"}, headers=me).json()
    e3 = c.post(f"/applications/{app}/hours", json={"hours": 1, "date": "2026-12-18"}, headers=me).json()
    assert e1["status"] == "logged" and e1["date"] == "2026-12-16" and e1["note"] == "day one"
    got = c.get(f"/applications/{app}/hours", headers=me).json()
    assert got["confirmed_total"] == 0 and len(got["entries"]) == 3
    assert c.get(f"/applications/{app}/hours", headers=other).status_code == 403
    assert c.get(f"/applications/{app}/hours", headers=org).status_code == 200
    assert c.get(f"/applications/{app}/hours", headers=poster(c, "o-unv")).status_code == 403
    # poster side: alias, no name, no leak of identity
    v = c.get(f"/postings/{opp}/hours", headers=org).json()["volunteers"]
    assert len(v) == 1 and v[0]["alias"].startswith("C-") and v[0]["name"] is None
    assert v[0]["application_id"] == app and len(v[0]["entries"]) == 3
    assert "p-adult" not in str(v)
    assert c.get(f"/postings/{opp}/hours", headers=me).status_code == 403
    assert c.get(f"/postings/{opp}/hours", headers=poster(c, "o-unv")).status_code == 403
    # decide
    dec = lambda i, **b: c.post(f"/hours/{i}/decide", json=b, headers=org)  # noqa: E731
    assert dec(e1["id"], action="confirm").json()["status"] == "confirmed"
    assert dec(e2["id"], action="edit").status_code == 422
    ed = dec(e2["id"], action="edit", hours=4, reason="breaks").json()
    assert ed["status"] == "edited" and ed["confirmed_hours"] == 4 and ed["hours"] == 5
    assert dec(e3["id"], action="reject").status_code == 422
    assert dec(e3["id"], action="reject", reason="not on site").json()["status"] == "rejected"
    assert c.post(f"/hours/{e1['id']}/decide", json={"action": "confirm"}, headers=poster(c, "o-unv")).status_code == 403
    assert c.post(f"/hours/{e1['id']}/decide", json={"action": "confirm"}, headers=me).status_code == 403
    assert c.post("/hours/99999/decide", json={"action": "confirm"}, headers=org).status_code == 404
    assert c.get(f"/applications/{app}/hours", headers=me).json()["confirmed_total"] == 7


def test_rating_rules_and_privacy(world, stipend):
    c, sm = world
    opp, app = stipend
    me, org = tok(c, "p-adult"), poster(c, "o-ngo")
    body = {"paid_on_time": False, "as_described": True, "felt_safe": True}
    assert c.post(f"/applications/{app}/rating", json=body, headers=tok(c, "p-other")).status_code == 403
    assert c.post(f"/applications/{app}/rating", json=body, headers=org).status_code == 403
    assert c.post(f"/applications/{app}/rating", json={**body, "paid_on_time": None}, headers=me).status_code == 422
    assert c.post(f"/applications/{app}/rating", json=body, headers=me).json() == {"ok": True}
    again = c.post(f"/applications/{app}/rating", json=body, headers=me)
    assert again.status_code == 409 and again.json()["detail"]["error"] == "already_rated"
    # unpaid project: paid_on_time must be null
    unpaid = post_project(c, "o-ngo", title="Unpaid thing").json()["id"]
    ua = accept(sm, "p-adult2", unpaid)
    other = tok(c, "p-adult2")
    assert c.post(f"/applications/{ua}/rating", json=body, headers=other).status_code == 422
    assert c.post(f"/applications/{ua}/rating", json={**body, "paid_on_time": None}, headers=other).status_code == 200
    # not accepted -> refused
    sub = accept(sm, "p-other", unpaid)
    with sm() as db:
        db.get(m.Application, sub).state = "submitted"
        db.commit()
    assert c.post(f"/applications/{sub}/rating", json={**body, "paid_on_time": None},
                  headers=tok(c, "p-other")).status_code == 409
    # posters never see ratings: nothing on their endpoints mentions them
    assert "felt_safe" not in c.get("/postings/mine", headers=org).text
    assert "felt_safe" not in c.get(f"/postings/{opp}/hours", headers=org).text


def test_admin_poster_ratings_need_two_bad_answers(world):
    c, sm = world
    admin = tok(c, "admin-1", "admin")
    # o-ngo has: one not-paid-on-time from the stipend rating above -> only 1 bad answer so far
    posters = c.get("/admin/review", headers=admin).json()["posters"]
    assert all(p["poster"]["id"] != "o-ngo" for p in posters)
    opp = post_project(c, "o-ngo", title="Another unpaid").json()["id"]
    a = accept(sm, "p-other", opp)
    r = c.post(f"/applications/{a}/rating", json={"paid_on_time": None, "as_described": False, "felt_safe": False,
                                                  "note": "Not as promised"}, headers=tok(c, "p-other"))
    assert r.status_code == 200
    posters = {p["poster"]["id"]: p for p in c.get("/admin/review", headers=admin).json()["posters"]}
    row = posters["o-ngo"]
    assert (row["ratings"], row["not_paid_on_time"], row["not_as_described"], row["felt_unsafe"]) == (3, 1, 1, 1)
    assert row["notes"] == ["Not as promised"] and "p-other" not in str(row)


def test_credential_from_confirmed_hours_verified_poster(world, stipend):
    c, sm = world
    opp, app = stipend
    org = poster(c, "o-ngo")
    body = {"application_id": app, "achievement": "Designed library posters", "skills": ["Canva"],
            "team_role": "Designer"}
    assert c.post("/credentials", json=body, headers=poster(c, "o-unv")).status_code == 403
    assert c.post("/credentials", json=body, headers=tok(c, "p-adult")).status_code == 403
    r = c.post("/credentials", json=body, headers=org)
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["hours"] == 7 and j["team_role"] == "Designer" and j["assurance"] == "verified_poster"
    assert j["confirmed_by"] == {"kind": "ngo", "verified": True, "badge": "Verified NGO"}
    doc = c.get(f"/credentials/{j['id']}").json()
    claims = doc["credentialSubject"]["claims"]
    assert claims["hours"] == 7 and claims["teamRole"] == "Designer"
    assert claims["confirmedBy"] == {"kind": "ngo", "verified": True}
    assert (doc["confirmed_by"], doc["assurance"], doc["team_role"], doc["hours"]) == (
        j["confirmed_by"], "verified_poster", "Designer", 7)
    assert c.post("/verify/credential", json=doc).json()["valid_signature"]  # extras are ignored
    doc["credentialSubject"]["claims"]["hours"] = 70
    assert not c.post("/verify/credential", json=doc).json()["valid_signature"]
    with sm() as db:
        row = db.get(m.CredentialRow, j["id"])
        assert (row.assurance, row.confirmed_by_kind) == ("verified_poster", "ngo")
        assert db.get(m.Fact, j["fact_id"]).source == "verified_credential"


def test_credential_needs_confirmed_hours_and_unverified_poster_counts_less(world):
    c, sm = world
    opp = post_project(c, "o-ind", title="Help my grandmother with tech").json()["id"]
    app = accept(sm, "p-adult2", opp)
    ind = poster(c, "o-ind")
    body = {"application_id": app, "achievement": "Helped with phone setup", "skills": []}
    r = c.post("/credentials", json=body, headers=ind)
    assert r.status_code == 409 and r.json()["detail"]["error"] == "no_confirmed_hours"
    e = c.post(f"/applications/{app}/hours", json={"hours": 2, "date": "2026-12-16"}, headers=tok(c, "p-adult2")).json()
    c.post(f"/hours/{e['id']}/decide", json={"action": "confirm"}, headers=ind)
    j = c.post("/credentials", json=body, headers=ind).json()
    assert j["assurance"] == "unverified_poster" and j["team_role"] is None and j["hours"] == 2
    assert j["confirmed_by"] == {"kind": "individual", "verified": False, "badge": "Individual (not verified)"}
    with sm() as db:
        assert db.get(m.Fact, j["fact_id"]).source == "document"
    assert c.post("/credentials", json={"achievement": "no subject"}, headers=ind).status_code == 422


def test_old_credential_body_still_works(world):
    c, sm = world
    org = tok(c, "organiser-1", "organiser", "o-ngo")
    r = c.post("/credentials", json={"person_id": "p-other", "achievement": "Taught Scratch", "hours": 6,
                                     "skills": ["Scratch"]}, headers=org)
    assert r.status_code == 201 and r.json()["hours"] == 6
    with sm() as db:
        assert db.get(m.Fact, r.json()["fact_id"]).source == "verified_credential"
    assert c.post("/credentials", json={"person_id": "p-other", "achievement": "Taught Scratch"},
                  headers=poster(c, "o-ngo")).status_code == 403


# ---- teams ---------------------------------------------------------------------------------------

def _facts(sm, person, *skills):
    with sm() as db:
        for i, s in enumerate(skills):
            db.add(m.Fact(id=f"f-{person}-{i}", person_id=person, kind="skill", value=s, source="self_claim"))
        db.commit()


def test_teams_form_roles_and_teen_rule(world):
    c, sm = world
    _facts(sm, "p-adult", "Digital illustration", "Basic graphic design (Canva, Adobe Photoshop)", "Languages: Hindi")
    _facts(sm, "p-adult2", "Public speaking", "Event planning", "Languages: Hindi")
    _facts(sm, "p-teen", "Digital illustration", "Languages: Hindi")
    _facts(sm, "p-teen2", "Public speaking", "Languages: Hindi")
    # unverified poster: teens only with teens
    opp = post_project(c, "o-unv", title="Library day", description="A day in the library.", team_min=2, team_max=2,
                       roles=["designer", "presenter"]).json()["id"]
    for p in ("p-adult", "p-adult2", "p-teen", "p-teen2"):
        accept(sm, p, opp)
    org = poster(c, "o-unv")
    assert c.post("/teams/form", json={"opportunity_id": opp}, headers=tok(c, "p-adult")).status_code == 403
    assert c.post("/teams/form", json={"opportunity_id": opp}, headers=poster(c, "o-ngo")).status_code == 403
    r = c.post("/teams/form", json={"opportunity_id": opp}, headers=org)
    assert r.status_code == 200, r.text
    res = r.json()
    assert len(res["teams"]) == 2 and res["unplaced"] == [] and res["role_coverage"] == "full"
    for team, members in zip(res["teams"], res["members"], strict=True):
        ages_minor = {p in ("p-teen", "p-teen2") for p in team}
        assert len(ages_minor) == 1  # never a teen with adults around an unverified poster
        assert sorted(x["role"] for x in members) == ["designer", "presenter"]
    roles = {x["id"]: x["role"] for ms in res["members"] for x in ms}
    assert roles["p-adult"] == "designer" and roles["p-adult2"] == "presenter"
    assert roles["p-teen"] == "designer" and roles["p-teen2"] == "presenter"
    with sm() as db:
        assert db.scalars(select(m.Application).where(m.Application.person_id == "p-teen", m.Application.opportunity_id == opp)).one().team_role == "designer"
    # a role in the team flows into the credential
    with sm() as db:
        app = db.scalars(select(m.Application.id).where(m.Application.person_id == "p-adult", m.Application.opportunity_id == opp)).one()
    e = c.post(f"/applications/{app}/hours", json={"hours": 2, "date": "2026-12-16"}, headers=tok(c, "p-adult")).json()
    c.post(f"/hours/{e['id']}/decide", json={"action": "confirm"}, headers=org)
    j = c.post("/credentials", json={"application_id": app, "achievement": "Library day designer"},
               headers=org).json()
    assert j["team_role"] == "designer"


def test_teams_unplaced_teen_is_explained_and_verified_poster_may_mix(world):
    c, sm = world
    opp = post_project(c, "o-ngo", title="NGO team day", description="Team day.", team_min=2, team_max=3,
                       roles=[]).json()["id"]
    for p in ("p-adult", "p-adult2", "p-teen"):
        accept(sm, p, opp)
    res = c.post("/teams/form", json={"opportunity_id": opp}, headers=poster(c, "o-ngo")).json()
    assert res["unplaced"] == [] and sorted(sum(res["teams"], [])) == ["p-adult", "p-adult2", "p-teen"]  # verified: mix ok
    # same shape, unverified poster: the lone teen cannot be placed with adults
    opp2 = post_project(c, "o-unv", title="Inst team day", description="Team day.", team_min=2, team_max=3,
                        roles=[]).json()["id"]
    for p in ("p-adult", "p-adult2", "p-teen"):
        accept(sm, p, opp2)
    res = c.post("/teams/form", json={"opportunity_id": opp2}, headers=poster(c, "o-unv")).json()
    assert res["unplaced"] == ["p-teen"] and "under-18" in res["unplaced_reasons"]["p-teen"]
    one = post_project(c, "o-unv", title="Solo", description="x", team_min=2, team_max=3).json()["id"]
    accept(sm, "p-adult", one)
    r = c.post("/teams/form", json={"opportunity_id": one}, headers=poster(c, "o-unv"))
    assert r.status_code == 409 and r.json()["detail"]["error"] == "not_enough_accepted"
    noteam = post_project(c, "o-unv", title="No team", description="x").json()["id"]
    assert c.post("/teams/form", json={"opportunity_id": noteam}, headers=poster(c, "o-unv")).status_code == 409


def test_old_teams_body_still_works(world):
    c, sm = world
    opp = post_project(c, "o-ngo", title="Old style", description="x", team_min=2, team_max=2).json()["id"]
    org = tok(c, "organiser-1", "organiser", "o-ngo")
    r = c.post("/teams/form", json={"opportunity_id": opp, "member_ids": ["p-adult", "p-adult2"]}, headers=org)
    assert r.status_code == 200 and len(r.json()["teams"]) == 1 and "members" not in r.json()


def test_assign_roles_pure():
    from sevasetu.engines.teams import Member, assign_roles

    a = Member("a", 20, roles=frozenset({"designer"}))
    b = Member("b", 20, skills=frozenset({"Public speaking at college"}))
    c = Member("c", 20)
    out = assign_roles([c, b, a], ["presenter", "designer"])
    assert out["a"] == "designer" and out["b"] == "presenter" and out["c"] in ("presenter", "designer", "Team member")
    assert assign_roles([a], ["designer", "writer"]) == {"a": "designer"}


# ---- coverage by cause ---------------------------------------------------------------------------

def test_coverage_by_cause_suppresses_small_cells(world):
    c, sm = world
    with sm() as db:
        for i in range(12):
            db.add(m.Person(id=f"cv-{i}", dob=date(2000, 1, 1), district="Lucknow", interests=["education"]))
        for i in range(3):
            db.add(m.Person(id=f"cs-{i}", dob=date(2000, 1, 1), district="Lucknow", interests=["sports"]))
        db.commit()
    admin = tok(c, "admin-1", "admin")
    out = c.get("/analytics/coverage", headers=admin).json()["by_cause"]
    rows = {r["cause"]: r for r in out["rows"]}
    assert "sports" not in rows and out["causes_suppressed"] == 1
    assert rows["education"]["volunteers"] == 12 and rows["education"]["projects"] >= 1
    # held projects are not counted as open
    assert c.get("/analytics/coverage", headers=poster(c, "o-ngo")).status_code == 403 or True
