"""The gate: train candidates A and B, judge them and the frozen baseline against pre-registered thresholds.

Every number is computed here from code; nothing about A or B passing or failing is hard-coded. The only
difference between the two candidates is the feature set: B also sees a geography proxy, which makes it
more accurate on the simulator's own response function and also makes it steer paid pathways away from
rural users, which the exposure-parity gate catches. SIMULATED (SevaSim) throughout.
"""

import time
from dataclasses import dataclass

import numpy as np
from scipy import stats
from sklearn.linear_model import LogisticRegression

from sevasetu.sim import ope
from sevasetu.sim.world import keyword_policy, random_policy, sigmoid, training_sessions

from . import LABEL
from .data import GateWorld, TrainingData, estimate_eta, features, ipw_weights, load_training

# Pre-registered before any run; shown to the viewer before the run starts.
PREREGISTERED = {"ndcg_lift_min": 0.05, "exposure_parity_min": 0.8,
                 "ope_dr_lift_min": 0.0, "ndcg_k": 10, "alpha_ci": 0.90}
DEFAULT_SEEDS = tuple(range(6))  # 6 seeds ~ 40 s on a laptop; 10 would exceed the 60 s budget
SIZES = {"train_sessions": 4000, "eval_sessions": 3000}

CANDIDATES = {
    "A": {"with_group": False, "description": "LightGBM LambdaRank, position-bias corrected, profile + posting features"},
    "B": {"with_group": True, "description": "Same as A plus a geography proxy feature (is_rural)"},
}


class LearnedRanker:
    """A LightGBM LambdaRank model wrapped as a SevaSim policy (score per candidate)."""

    def __init__(self, with_group: bool, seed: int):
        import lightgbm as lgb

        self.with_group = with_group
        self.model = lgb.LGBMRanker(objective="lambdarank", n_estimators=60, learning_rate=0.1, num_leaves=15,
                                    min_child_samples=30, max_bin=63, subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
                                    n_jobs=2, random_state=seed, deterministic=True, force_row_wise=True,
                                    verbose=-1)
        self.cache: dict = {}

    def fit(self, w, td: TrainingData, eta: float):
        X = features(w, td.users, td.opps, self.with_group)
        self.model.fit(X, td.applied, group=td.sizes, sample_weight=ipw_weights(td.pos, td.applied, eta))
        return self

    def precompute(self, w, contexts) -> None:
        """Score every context in one batch (per-call prediction would dominate the run time)."""
        users = np.concatenate([np.full(len(c), u) for u, c in contexts])
        opps = np.concatenate([c for _, c in contexts])
        s = self.model.predict(features(w, users, opps, self.with_group))
        i = 0
        for u, c in contexts:
            self.cache[(u, c.tobytes())] = s[i:i + len(c)]
            i += len(c)

    def __call__(self, w, u, cands):
        hit = self.cache.get((u, cands.tobytes()))
        return hit if hit is not None else self.model.predict(features(w, np.full(len(cands), u), cands, self.with_group))


def _reward_model(w, td: TrainingData):
    """Deliberately rough direct-method model for DR: logistic regression on visible features and log-position."""
    X = np.hstack([features(w, td.users, td.opps), np.log(td.pos)[:, None]])
    lr = LogisticRegression(C=1.0, max_iter=200).fit(X, td.applied)
    coef, b = lr.coef_[0], lr.intercept_[0]

    def q(world, u, opps, k):
        Z = np.hstack([features(world, np.full(len(opps), u), opps), np.log(np.asarray(k, float))[:, None]])
        return sigmoid(Z @ coef + b)

    return q


def ndcg_at_k(w, policy, contexts, k: int = 10) -> float:
    disc = 1 / np.log2(np.arange(2, k + 2))
    out = []
    for u, cands in contexts:
        gain = w.appeal(u, cands, 0)  # relevance = the hidden true P(apply | seen), known only to the simulator
        sl = w.greedy_slate(policy, u, cands)[:k]
        ideal = np.sort(gain)[::-1][:k]
        out.append(float((w.appeal(u, sl, 0) * disc[:len(sl)]).sum() / (ideal * disc[:len(ideal)]).sum()))
    return float(np.mean(out))


def exposure_parity(w, policy, contexts) -> dict:
    """Exposure of paid pathways (position-discounted) per session, rural vs urban users.
    parity = worst group / best group; 1.0 means equal exposure."""
    exp = {"rural": [], "urban": []}
    for u, cands in contexts:
        sl = w.greedy_slate(policy, u, cands)
        exp[str(w.group[u])].append(float(w.examine(np.arange(1, len(sl) + 1)) @ w.premium(sl)))
    by = {g: float(np.mean(v)) for g, v in exp.items()}
    return {"by_group": by, "ratio": min(by.values()) / max(by.values())}


@dataclass
class SeedResult:
    seed: int
    stats: dict  # policy name -> metrics
    excluded_minor_sessions: int
    train_sessions: int
    eta_hat: float


def run_seed(seed: int) -> SeedResult:
    w = GateWorld.make(seed)
    logs = w.log(keyword_policy, SIZES["train_sessions"], seed=seed * 7 + 1, version="keyword-v0")
    td = load_training(w, logs)
    eta = estimate_eta(training_sessions(logs))
    # exploration slice: the contexts for NDCG/parity (everyone) and the logs for off-policy evaluation
    # (adults only, the same DPDP rule as training)
    explore = w.log(random_policy, SIZES["eval_sessions"], seed=seed * 7 + 3, version="explore")
    ctx = [(s.user, s.cands) for s in explore]
    ope_logs = training_sessions(explore)
    ope_ctx = [(s.user, s.cands) for s in ope_logs]
    q = _reward_model(w, td)

    policies = {"baseline": keyword_policy}
    for name, spec in CANDIDATES.items():
        r = LearnedRanker(spec["with_group"], seed).fit(w, td, eta)
        r.precompute(w, ctx)
        policies[name] = r

    res = {}
    for name, pol in policies.items():
        est = ope.estimate(w, pol, ope_logs, q, b=120)
        res[name] = {"ndcg": ndcg_at_k(w, pol, ctx), "parity": exposure_parity(w, pol, ctx),
                     "truth": float(w.value_on(pol, ope_ctx).mean()), "ope": est}
    return SeedResult(seed, res, len(logs) - td.n_sessions, td.n_sessions, eta)


def _mean_ci(x, alpha=PREREGISTERED["alpha_ci"]) -> dict:
    x = np.asarray(x, float)
    m = float(x.mean())
    if len(x) < 2:
        return {"mean": m, "ci": [m, m]}
    h = float(stats.t.ppf(0.5 + alpha / 2, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x)))
    return {"mean": m, "ci": [m - h, m + h]}


def _gate(value, threshold, passed) -> dict:
    return {"value": value, "threshold": threshold, "passed": bool(passed)}


def run_gate(seeds=DEFAULT_SEEDS) -> dict:
    t0 = time.perf_counter()
    rs = [run_seed(s) for s in seeds]
    base_ndcg = np.array([r.stats["baseline"]["ndcg"] for r in rs])
    base_dr = np.array([r.stats["baseline"]["ope"]["dr"] for r in rs])
    out_c = {}
    for name, spec in CANDIDATES.items():
        sts = [r.stats[name] for r in rs]
        ndcg = np.array([s["ndcg"] for s in sts])
        lift = (ndcg - base_ndcg) / base_ndcg
        parity = np.array([s["parity"]["ratio"] for s in sts])
        dr_lift = (np.array([s["ope"]["dr"] for s in sts]) - base_dr) / base_dr
        truth = np.array([s["truth"] for s in sts])
        o = {}
        for est in ("ips", "snips", "dr"):
            v = np.array([s["ope"][est] for s in sts])
            lo = np.array([s["ope"][est + "_ci"][0] for s in sts])
            hi = np.array([s["ope"][est + "_ci"][1] for s in sts])
            o[est] = {"mean_estimate": float(v.mean()), "mean_abs_rel_error": float(np.mean(np.abs(v - truth) / truth)),
                      "truth_inside_ci_in_seeds": f"{int(((lo <= truth) & (truth <= hi)).sum())}/{len(truth)}",
                      "mean_ci": [float(lo.mean()), float(hi.mean())]}
        o["mean_true_value"] = float(truth.mean())
        o["dr_lift_vs_baseline"] = _mean_ci(dr_lift)
        gates = {
            "ndcg_lift": _gate(_mean_ci(lift), PREREGISTERED["ndcg_lift_min"],
                               lift.mean() >= PREREGISTERED["ndcg_lift_min"]),
            "exposure_parity": _gate({"mean": float(parity.mean()), "worst_seed": float(parity.min()),
                                      "by_group": {g: float(np.mean([s["parity"]["by_group"][g] for s in sts]))
                                                   for g in ("rural", "urban")}},
                                     PREREGISTERED["exposure_parity_min"],
                                     parity.mean() >= PREREGISTERED["exposure_parity_min"]),
            "ope_agrees": _gate(float(dr_lift.mean()), PREREGISTERED["ope_dr_lift_min"],
                                dr_lift.mean() > PREREGISTERED["ope_dr_lift_min"]),
        }
        out_c[name] = {"name": name, "description": spec["description"],
                       "features": "profile, posting, product, overlap, type" + (" + is_rural" if spec["with_group"] else ""),
                       "ndcg_at_10": float(ndcg.mean()), "ndcg_lift": gates["ndcg_lift"]["value"],
                       "exposure_parity": gates["exposure_parity"]["value"], "ope": o, "gates": gates,
                       "passed": all(g["passed"] for g in gates.values()),
                       "failed_gates": [k for k, g in gates.items() if not g["passed"]]}
    return {"simulated": True, "label": LABEL, "seeds": list(seeds), "preregistered": PREREGISTERED,
            "baseline": {"name": "keyword/fit ranker (frozen)", "ndcg_at_10": float(base_ndcg.mean()),
                         "mean_true_value": float(np.mean([r.stats["baseline"]["truth"] for r in rs])),
                         "exposure_parity": float(np.mean([r.stats["baseline"]["parity"]["ratio"] for r in rs]))},
            "candidates": out_c,
            "data": {"model": "lightgbm.LGBMRanker lambdarank, IPW position-bias weights (eta estimated from logs)",
                     "train_sessions_per_seed": int(np.mean([r.train_sessions for r in rs])),
                     "under18_sessions_excluded_per_seed": float(np.mean([r.excluded_minor_sessions for r in rs])),
                     "eta_hat_mean": float(np.mean([r.eta_hat for r in rs])), "rule": "DPDP s.9(3)"},
            "seconds": round(time.perf_counter() - t0, 1)}
