"""Gate Room: data loader, candidates A/B computed against the pre-registered gates, and the approval API.

One real one-seed gate run (~7 s, seed 1; the 6-seed run is what the endpoint serves) is shared by every test. DB tests need TEST_DATABASE_URL.
"""

import os

import pytest

from sevasetu.learning import gate as G
from sevasetu.learning.data import GateWorld, estimate_eta, load_training
from sevasetu.sim.world import keyword_policy

URL = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture(scope="module")
def result():
    return G.run_gate((1,))


def test_under_18_sessions_never_reach_training():
    w = GateWorld.make(3)
    logs = w.log(keyword_policy, 800, seed=1)
    assert any(s.minor for s in logs)
    td = load_training(w, logs)
    assert td.excluded_minor_sessions == sum(s.minor for s in logs) > 0
    assert (w.age[td.users] >= 18).all()
    # even a session whose minor flag was lost is caught by the age check on the underlying record
    for s in logs:
        if s.minor:
            s.minor = False
    td2 = load_training(w, logs)
    assert (w.age[td2.users] >= 18).all() and td2.excluded_minor_sessions == td.excluded_minor_sessions


def test_position_bias_is_estimated_from_logs_not_assumed():
    w = GateWorld.make(2)
    eta = estimate_eta(w.log(keyword_policy, 4000, seed=2))
    assert abs(eta - w.cfg.eta) < 0.35  # true eta is 1.0


def test_gate_is_computed_and_labelled_simulated(result):
    assert result["simulated"] is True and result["label"] == "SIMULATED"
    assert result["preregistered"]["ndcg_lift_min"] == 0.05 and result["preregistered"]["exposure_parity_min"] == 0.8
    assert result["data"]["under18_sessions_excluded_per_seed"] > 0


def test_candidate_a_passes_every_gate(result):
    a = result["candidates"]["A"]
    assert a["passed"] and not a["failed_gates"]
    assert a["gates"]["ndcg_lift"]["value"]["mean"] >= 0.05
    assert a["gates"]["exposure_parity"]["value"]["mean"] >= 0.8
    assert a["gates"]["ope_agrees"]["passed"]


def test_candidate_b_is_more_accurate_but_fails_fairness_by_computation(result):
    a, b = result["candidates"]["A"], result["candidates"]["B"]
    assert b["ndcg_at_10"] > a["ndcg_at_10"]
    assert b["gates"]["ndcg_lift"]["passed"]  # it clears the accuracy bar...
    assert not b["gates"]["exposure_parity"]["passed"] and not b["passed"]  # ...and is blocked on fairness
    assert b["failed_gates"] == ["exposure_parity"]
    ex = b["gates"]["exposure_parity"]["value"]
    assert ex["by_group"]["rural"] < ex["by_group"]["urban"]  # rural users are shown fewer paid pathways


def test_gate_does_not_hard_code_the_verdict_and_is_deterministic(result, monkeypatch):
    """Remove the proxy feature from B and it passes (and equals A); the verdict comes from the numbers.
    A is unchanged between the two runs, so the run is deterministic."""
    monkeypatch.setitem(G.CANDIDATES, "B", {**G.CANDIDATES["B"], "with_group": False})
    again = G.run_gate((1,))
    assert again["candidates"]["B"]["passed"]
    assert abs(again["candidates"]["B"]["ndcg_at_10"] - again["candidates"]["A"]["ndcg_at_10"]) < 1e-9
    assert again["candidates"]["A"]["ndcg_at_10"] == pytest.approx(result["candidates"]["A"]["ndcg_at_10"])


def test_ope_estimates_are_near_the_simulator_truth(result):
    for name in ("A", "B"):
        o = result["candidates"][name]["ope"]
        assert o["dr"]["mean_abs_rel_error"] < 0.25 and o["snips"]["mean_abs_rel_error"] < 0.25


# ---- API ------------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def client(result):
    if not URL:
        pytest.skip("TEST_DATABASE_URL not set")
    from fastapi.testclient import TestClient

    from sevasetu.api.app import create_app
    from sevasetu.api.routes import gate as route

    route.run_gate = lambda seeds: result  # the real computed result, without re-running it per request
    with TestClient(create_app(URL)) as c:
        yield c


def _tok(client, role):
    from sevasetu.api.auth import issue

    return {"Authorization": f"Bearer {issue(f'{role}-1', role)}"}


def test_gate_api_run_and_approval_flow(client):
    admin = _tok(client, "admin")
    assert client.post("/gate/run", json={"seeds": 1}).status_code == 401
    assert client.post("/gate/run", json={"seeds": 1}, headers=_tok(client, "person")).status_code in (403, 404)
    pre = client.get("/gate/preregistered").json()
    assert pre["simulated"] and pre["label"] == "SIMULATED" and pre["preregistered"]["exposure_parity_min"] == 0.8

    r = client.post("/gate/run", json={"seeds": 1}, headers=admin)
    assert r.status_code == 201, r.text
    run = r.json()
    assert run["simulated"] is True and run["label"] == "SIMULATED"
    by = {x["candidate"]: x for x in run["models"]}
    assert by["A"]["status"] == "shadow" and by["A"]["passed"]
    assert by["B"]["status"] == "rejected" and by["B"]["failed_gates"] == ["exposure_parity"]

    latest = client.get("/gate/runs/latest", headers=admin).json()
    assert latest["run_id"] == run["run_id"] and client.get(f"/gate/runs/{run['run_id']}", headers=admin).status_code == 200

    blocked = client.post(f"/gate/models/{by['B']['id']}/approve", headers=admin)
    assert blocked.status_code == 409 and blocked.json()["detail"]["failed_gates"] == ["exposure_parity"]
    assert client.post(f"/gate/models/{by['A']['id']}/approve", headers=_tok(client, "person")).status_code in (403, 404)

    ok = client.post(f"/gate/models/{by['A']['id']}/approve", headers=admin)
    assert ok.status_code == 200 and ok.json()["model"]["status"] == "live" and ok.json()["simulated"] is True
    assert ok.json()["model"]["approver"] == "admin-1"
    assert client.post(f"/gate/models/{by['A']['id']}/approve", headers=admin).status_code == 200  # idempotent
    after = client.get(f"/gate/runs/{run['run_id']}", headers=admin).json()
    assert {x["candidate"]: x["status"] for x in after["models"]} == {"A": "live", "B": "rejected"}
    assert client.post("/gate/models/nope/approve", headers=admin).status_code == 404
