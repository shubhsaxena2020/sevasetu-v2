"""Training data for the learned rankers: features, the under-18 filter, and position-bias estimation.

SIMULATED data only (SevaSim).
"""

from dataclasses import dataclass, fields

import numpy as np

from sevasetu.sim.world import TYPES, Session, SimConfig, World, sigmoid, training_sessions

PREMIUM_TYPES = ("job", "internship", "freelance")  # paid pathways; the exposure-parity metric is about these
_PREMIUM = np.array([t in PREMIUM_TYPES for t in TYPES])


@dataclass
class GateWorld(World):
    """SevaSim plus one extra, published effect: rural users apply less to paid pathways (distance and
    awareness), so geography is genuinely predictive of behaviour. That makes it a tempting model
    feature, and a model that uses it will learn to show rural users fewer paid pathways."""

    rural_premium_penalty: float = 2.0  # logit units

    @classmethod
    def make(cls, seed: int, n_users: int = 1000, n_opps: int = 300) -> "GateWorld":
        w = World.random(n_users=n_users, n_opps=n_opps, cfg=SimConfig(seed=seed))
        w.type_bias = w.type_bias * 2.5  # types differ more in appeal than the base sim's mild 0.3 spread
        return cls(**{f.name: getattr(w, f.name) for f in fields(World)})

    def appeal(self, u: int, opps: np.ndarray, period: int) -> np.ndarray:
        p = self.prefs(period)[u]
        z = self.cfg.c * (self.F[opps] @ p) + self.type_bias[self.opp_type[opps]] - self.cfg.b0
        if self.group[u] == "rural":
            z = z - self.rural_premium_penalty * _PREMIUM[self.opp_type[opps]]
        return sigmoid(z)

    def premium(self, opps: np.ndarray) -> np.ndarray:
        return _PREMIUM[self.opp_type[opps]]


def features(w: World, users: np.ndarray, opps: np.ndarray, with_group: bool = False) -> np.ndarray:
    """One row per (user, opportunity) pair. with_group adds the geography proxy."""
    X, F = w.X[users], w.F[opps]
    cols = [X, F, X * F, (X * F).sum(1, keepdims=True), np.eye(len(TYPES))[w.opp_type[opps]]]
    if with_group:
        cols.append((w.group[users] == "rural").astype(float)[:, None])
    return np.hstack(cols)


@dataclass
class TrainingData:
    users: np.ndarray
    opps: np.ndarray
    pos: np.ndarray  # 1-based slate position
    applied: np.ndarray
    sizes: np.ndarray  # rows per session (LambdaRank groups)
    excluded_minor_sessions: int
    n_sessions: int


def load_training(world: World, sessions: list[Session]) -> TrainingData:
    """The one door into training. DPDP s.9(3): sessions of under-18s are dropped here, and
    the age check is repeated on the ground-truth ages so a mislabelled flag cannot slip through."""
    kept = [s for s in training_sessions(sessions) if world.age[s.user] >= 18]
    users = np.concatenate([np.full(len(s.slate), s.user) for s in kept])
    opps = np.concatenate([s.slate for s in kept])
    pos = np.concatenate([np.arange(1, len(s.slate) + 1) for s in kept])
    applied = np.concatenate([s.applied for s in kept]).astype(int)
    return TrainingData(users, opps, pos, applied, np.array([len(s.slate) for s in kept]),
                        len(sessions) - len(kept), len(kept))


def estimate_eta(sessions: list[Session], eps_cut: float = 0.5) -> float:
    """Position-bias exponent from the logged randomised slates (propensity < eps_cut means the slate
    was a uniform draw), where position is independent of appeal: apply-rate by rank ~ k^-eta."""
    rnd = [s for s in sessions if s.propensity[0] < eps_cut]
    L = min(len(s.slate) for s in rnd)
    rate = np.mean([s.applied[:L] for s in rnd], axis=0).clip(1e-4)
    slope = np.polyfit(np.log(np.arange(1, L + 1)), np.log(rate), 1)[0]
    return float(np.clip(-slope, 0.2, 2.5))


def ipw_weights(pos: np.ndarray, applied: np.ndarray, eta: float, clip: float = 10.0) -> np.ndarray:
    """Applications seen at deep ranks are rarer than the posting deserves, so up-weight by 1 / examine(k)."""
    return np.where(applied == 1, np.minimum(pos.astype(float) ** eta, clip), 1.0)
