"""Eval harness: fast, small n. The pitch numbers come from `python -m sevasetu.eval.run_all`, not from here."""

import json

import pytest
from fastapi.testclient import TestClient

from sevasetu.api import auth
from sevasetu.api.app import create_app
from sevasetu.eval import run_all as R


def test_truth_gate_catches_fabrications_without_flagging_faithful_bullets():
    r = R.eval_truth_gate(50, 50)
    assert r["label"] == "synthetic" and r["n"] == 50 and r["n_faithful"] == 50
    assert r["catch_rate"] >= 0.85 and r["false_flag_rate"] <= 0.05
    assert set(r["by_kind"]) == set(R.FAB_KINDS) and all(v["n"] == 10 for v in r["by_kind"].values())
    assert R.eval_truth_gate(50, 50) == r  # deterministic


def test_matching_beats_keyword_and_mandate_applies_less_per_shortlist():
    match, spray = R.eval_matching_and_spray(40, 120, 40)
    assert match["label"] == spray["label"] == "simulated" and match["n"] == 40
    n = match["ndcg_at_10"]
    assert n["ours"]["mean"] > n["keyword"]["mean"] > n["random"]["mean"]
    assert match["precision_at_5"]["ours"]["mean"] > match["precision_at_5"]["random"]["mean"]
    assert spray["mandate"]["applications_per_user"] < spray["spray"]["applications_per_user"]
    assert spray["mandate"]["applications_per_shortlist"] < spray["spray"]["applications_per_shortlist"]


def test_every_sim_skill_maps_to_its_own_family():
    from sevasetu.taxonomy import families_of

    assert all(fam in families_of(s) for fam, ss in R.SKILLS.items() for s in ss)


def test_guard_and_fairness_and_verify():
    g = R.eval_guard(deepset="/nonexistent")
    assert g["planted_pdfs"]["recall"] == 1.0 and g["planted_pdfs"]["fp"] == 0
    assert "skipped" in g["deepset_test"] or "all" in g["deepset_test"]
    f = R.eval_fairness(14)
    assert f["blind_max_rank_delta"] == 0 and f["blind_input_identical"] and f["naive_max_rank_delta"] > 0
    v = R.eval_verify(5, 50)
    assert v["median_ms"] > 0 and v["tampered_credential_rejected"]


def test_cost_estimate_never_calls_a_model_and_reports_tokens(monkeypatch):
    monkeypatch.delenv("SEVASETU_LLM", raising=False)
    c = R.eval_cost(None, 2, 5)
    assert c["mode"] == "estimated" and c["label"] == "synthetic" and c["error"] is None
    assert c["per_tailored_application"]["tokens_mean"] > 0 and c["per_ranked_pool"]["inr"] > 0
    assert c["budget"]["calls"] == 7 and c["per_ranked_pool"]["llm_calls"] == 5
    assert "key" not in json.dumps(c).lower().replace("keyword", "")


def test_run_all_writes_files_and_api_serves_them(tmp_path, monkeypatch):
    monkeypatch.setenv("SEVASETU_EVAL_OUT", str(tmp_path / "api"))
    res = R.run_all(tmp_path / "cli", quick=True)
    assert (tmp_path / "cli" / "results.json").exists() and "| Metric |" in (tmp_path / "cli" / "results.md").read_text(encoding="utf-8")
    assert {"truth_gate", "matching_vs_keyword", "spray_vs_mandate", "guard", "name_swap", "cost",
            "time_to_verify"} <= set(res["metrics"])
    assert all(m.get("label") for m in res["metrics"].values())
    with TestClient(create_app()) as c:
        assert c.get("/eval/latest").status_code == 404
        assert c.post("/eval/run").status_code == 401
        person = {"Authorization": "Bearer " + auth.issue("p-x", "person")}
        assert c.post("/eval/run", headers=person).status_code == 403
        admin = {"Authorization": "Bearer " + auth.issue("admin-x", "admin")}
        run = c.post("/eval/run", headers=admin)
        assert run.status_code == 201 and run.json()["summary"]
        got = c.get("/eval/latest").json()
        assert got["metrics"]["truth_gate"]["n"] == 150 and got["summary"][0]["label"]
