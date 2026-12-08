import numpy as np

from sevasetu.sim.ope import estimate
from sevasetu.sim.world import (
    TYPES, SimConfig, World, keyword_policy, oracle_policy, random_policy, training_sessions,
)
from sevasetu.taxonomy import families_of, vector


def test_taxonomy_maps_and_avoids_substring_traps():
    assert families_of("Python") == ["software"]
    assert "data" in families_of("Machine Learning")
    assert families_of("Email") == [] and families_of("Maintenance") == []  # "ai" must not match
    assert families_of("AI") == ["data"]
    v = vector(["Excel", "Canva", "Teaching kids"])
    assert abs(np.linalg.norm(v) - 1) < 1e-9 and vector(["Basket weaving"]).sum() == 0


def test_seeded_world_is_reproducible():
    a, b = World.random(cfg=SimConfig(seed=3)), World.random(cfg=SimConfig(seed=3))
    assert np.allclose(a.P, b.P) and np.allclose(a.theta, b.theta)
    la, lb = a.log(keyword_policy, 50, seed=1), b.log(keyword_policy, 50, seed=1)
    assert all((x.slate == y.slate).all() and (x.applied == y.applied).all() for x, y in zip(la, lb))


def test_age_gate_and_minor_events_excluded_from_training():
    w = World.random()
    for s in w.log(keyword_policy, 300, seed=2):
        if w.age[s.user] < 18:
            assert (w.min_age[s.slate] == 15).all()
    logs = w.log(keyword_policy, 300, seed=2)
    assert any(s.minor for s in logs)
    assert not any(s.minor for s in training_sessions(logs))


def test_position_bias_and_policy_ordering():
    w = World.random()
    assert w.examine(np.array([1]))[0] > w.examine(np.array([5]))[0]
    v_rand, v_kw, v_or = (w.true_value(p, n=1500) for p in (random_policy, keyword_policy, oracle_policy))
    assert v_rand < v_kw < v_or  # keyword beats random; the hidden truth beats both


def test_propensities_are_exact_and_ips_recovers_truth():
    w = World.random(cfg=SimConfig(eps=0.3))
    logs = w.log(random_policy, 6000, seed=5)
    assert all(((s.propensity > 0) & (s.propensity <= 1)).all() for s in logs)
    truth = w.true_value(keyword_policy, n=6000, seed=5)
    est = estimate(w, keyword_policy, logs)
    for key in ("ips", "snips"):
        assert abs(est[key] - truth) / truth < 0.15, (key, est[key], truth)
    lo, hi = est["snips_ci"]
    assert lo <= est["snips"] <= hi


def test_doubly_robust_with_a_rough_reward_model():
    w = World.random(cfg=SimConfig(eps=0.3))
    logs = w.log(random_policy, 4000, seed=6)

    def q(world, u, opps, k):  # deliberately imperfect: uses the visible profile, not the truth
        return world.examine(k) * 0.1 * (1 + world.F[opps] @ world.X[u])

    est = estimate(w, keyword_policy, logs, q=q)
    truth = w.true_value(keyword_policy, n=4000, seed=6)
    assert abs(est["dr"] - truth) / truth < 0.15


def test_distribution_shift_changes_truth_and_parity_is_reported():
    w = World.random(cfg=SimConfig(shift_at=5, shift=1.5))
    before, after = w.true_value(keyword_policy, period=0), w.true_value(keyword_policy, period=5)
    assert before != after
    p = w.parity(keyword_policy)
    assert set(p["by_group"]) == {"rural", "urban"} and 0 < p["ratio"] <= 1


def test_types_cover_all_opportunity_types():
    from sevasetu.domain.opportunity import OppType
    # the simulator keeps the original 7 types (Gate Room numbers stay reproducible); "project" is concept v3
    assert TYPES == [t.value for t in OppType if t != OppType.project]
