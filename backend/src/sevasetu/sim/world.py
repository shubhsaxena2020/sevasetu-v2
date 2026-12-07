"""SevaSim: a seeded simulated marketplace for the learning loop. Everything it produces is SIMULATED.

Published response function (this is the slide):

  examine(k)              = k ** -eta                                   position bias, k = 1..L
  appeal(u, o, t)         = sigmoid(c * <p_u(t), f_o> + type_bias[o] - b0)
  P(apply | o shown at k) = examine(k) * appeal(u, o, t)
  P(shortlist | apply)    = sigmoid(g * (<a_u, f_o> - theta_o))

  p_u(t) = normalise(p_u + shift * [t >= shift_at] * delta)   the deliberate distribution shift

p_u (preference), a_u (ability) and theta_o (the organisation's bar) are hidden. Models only see
x_u, a noisy profile vector, and f_o, the posting's skill-family vector.

The logging policy is epsilon-greedy over whole slates, so the chance that posting o appears at
position k is known exactly: (1 - eps) * [o is k-th in the greedy slate] + eps / m.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from sevasetu.taxonomy import D, FAMILY_NAMES

TYPES = ["volunteering", "hackathon", "competition", "learning", "freelance", "internship", "job"]

# score(world, user_index, candidate_indices) -> one score per candidate (higher = shown earlier)
Policy = Callable[["World", int, np.ndarray], np.ndarray]


@dataclass
class SimConfig:
    eta: float = 1.0
    c: float = 4.0
    b0: float = 2.5
    g: float = 6.0
    slate: int = 10  # L
    pool: int = 30  # m candidates per session
    eps: float = 0.2
    pref_noise: float = 0.6
    shift_at: int | None = None
    shift: float = 0.8
    shift_family: str = "software"
    seed: int = 7


def _norm_rows(a: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(a, axis=1, keepdims=True)
    return a / np.where(n == 0, 1, n)


def sigmoid(z):
    return 1 / (1 + np.exp(-z))


@dataclass
class Session:
    user: int
    period: int
    minor: bool
    cands: np.ndarray  # m candidate opp indices
    slate: np.ndarray  # L opp indices as shown
    propensity: np.ndarray  # P(slate[k] at position k) under the logging policy
    applied: np.ndarray  # bool per position
    shortlisted: np.ndarray  # bool per position (False if not applied)
    policy_version: str = "log"


@dataclass
class World:
    cfg: SimConfig
    X: np.ndarray  # observed user profile vectors (n_users, D)
    P: np.ndarray  # hidden preferences
    A: np.ndarray  # hidden abilities
    F: np.ndarray  # posting family vectors (n_opps, D)
    theta: np.ndarray  # hidden org bar per posting
    opp_type: np.ndarray  # index into TYPES
    min_age: np.ndarray
    age: np.ndarray
    group: np.ndarray  # e.g. "rural" / "urban"
    type_bias: np.ndarray = field(default_factory=lambda: np.zeros(len(TYPES)))
    user_ids: list[str] = field(default_factory=list)
    opp_ids: list[str] = field(default_factory=list)

    # ---- construction -------------------------------------------------------------------

    @classmethod
    def build(cls, X, F, opp_type, min_age, age, group, cfg: SimConfig | None = None, user_ids=None, opp_ids=None):
        """Hidden variables are drawn around the observed vectors, so the world is grounded in real
        profiles and postings but nobody can read the truth off the data."""
        cfg = cfg or SimConfig()
        rng = np.random.default_rng(cfg.seed)
        X, F = np.asarray(X, float), np.asarray(F, float)
        n_u, n_o = len(X), len(F)
        P = _norm_rows(X + cfg.pref_noise * rng.normal(size=(n_u, D)).clip(0))
        A = np.clip(X * rng.uniform(0.5, 1.2, size=(n_u, 1)) + 0.15 * rng.normal(size=(n_u, D)), 0, None)
        theta = np.clip(rng.normal(0.35, 0.12, size=n_o), 0.05, 0.9)
        type_bias = rng.normal(0, 0.3, size=len(TYPES))
        return cls(cfg, X, P, A, F, theta, np.asarray(opp_type), np.asarray(min_age), np.asarray(age),
                   np.asarray(group), type_bias, list(user_ids or range(n_u)), list(opp_ids or range(n_o)))

    @classmethod
    def random(cls, n_users=400, n_opps=300, minors_frac=0.15, cfg: SimConfig | None = None):
        cfg = cfg or SimConfig()
        rng = np.random.default_rng(cfg.seed + 1)
        X = _norm_rows(rng.dirichlet(np.full(D, 0.4), size=n_users) + 0.05 * rng.normal(size=(n_users, D)).clip(0))
        F = _norm_rows(rng.dirichlet(np.full(D, 0.3), size=n_opps))
        age = np.where(rng.random(n_users) < minors_frac, rng.integers(15, 18, n_users), rng.integers(18, 30, n_users))
        opp_type = rng.integers(0, len(TYPES), n_opps)
        min_age = np.where((opp_type == TYPES.index("job")) & (rng.random(n_opps) < 0.5), 18, 15)
        group = np.where(rng.random(n_users) < 0.6, "rural", "urban")
        return cls.build(X, F, opp_type, min_age, age, group, cfg)

    # ---- response function -------------------------------------------------------------

    def prefs(self, period: int) -> np.ndarray:
        if self.cfg.shift_at is None or period < self.cfg.shift_at:
            return self.P
        delta = np.zeros(D)
        delta[FAMILY_NAMES.index(self.cfg.shift_family)] = 1
        return _norm_rows(self.P + self.cfg.shift * delta)

    def examine(self, k: np.ndarray) -> np.ndarray:
        return np.asarray(k, float) ** -self.cfg.eta

    def appeal(self, u: int, opps: np.ndarray, period: int) -> np.ndarray:
        p = self.prefs(period)[u]
        return sigmoid(self.cfg.c * (self.F[opps] @ p) + self.type_bias[self.opp_type[opps]] - self.cfg.b0)

    def p_shortlist(self, u: int, opps: np.ndarray) -> np.ndarray:
        return sigmoid(self.cfg.g * (self.F[opps] @ self.A[u] - self.theta[opps]))

    # ---- sessions ----------------------------------------------------------------------

    def eligible(self, u: int) -> np.ndarray:
        return np.flatnonzero(self.min_age <= self.age[u])

    def draw_contexts(self, n: int, seed: int) -> list[tuple[int, np.ndarray]]:
        """(user, candidate pool) pairs: the session distribution every policy is judged on."""
        rng = np.random.default_rng(seed)
        out = []
        for _ in range(n):
            u = int(rng.integers(len(self.X)))
            el = self.eligible(u)
            out.append((u, rng.choice(el, size=min(self.cfg.pool, len(el)), replace=False)))
        return out

    def greedy_slate(self, policy: Policy, u: int, cands: np.ndarray) -> np.ndarray:
        s = np.asarray(policy(self, u, cands), float)
        order = np.lexsort((cands, -s))  # score desc, then opp index for a stable tie-break
        return cands[order[: self.cfg.slate]]

    def log(self, policy: Policy, n_sessions: int, period: int = 0, seed: int = 0, version: str = "log") -> list[Session]:
        """Run the epsilon-greedy logging policy and record exact propensities."""
        rng = np.random.default_rng(seed + 10_000)
        eps = self.cfg.eps
        out = []
        for u, cands in self.draw_contexts(n_sessions, seed):
            greedy = self.greedy_slate(policy, u, cands)
            L = len(greedy)
            slate = rng.permutation(cands)[:L] if rng.random() < eps else greedy
            prop = (1 - eps) * (slate == greedy) + eps / len(cands)
            k = np.arange(1, L + 1)
            applied = rng.random(L) < self.examine(k) * self.appeal(u, slate, period)
            short = applied & (rng.random(L) < self.p_shortlist(u, slate))
            out.append(Session(u, period, bool(self.age[u] < 18), cands, slate, prop, applied, short, version))
        return out

    # ---- ground truth (only the simulator can compute these) ---------------------------

    def value_on(self, policy: Policy, contexts, period: int = 0) -> np.ndarray:
        """Exact expected applications per context for a deterministic policy."""
        vals = []
        for u, cands in contexts:
            sl = self.greedy_slate(policy, u, cands)
            vals.append(float(self.examine(np.arange(1, len(sl) + 1)) @ self.appeal(u, sl, period)))
        return np.asarray(vals)

    def true_value(self, policy: Policy, n: int = 4000, period: int = 0, seed: int = 99) -> float:
        return float(self.value_on(policy, self.draw_contexts(n, seed), period).mean())

    def parity(self, policy: Policy, n: int = 4000, period: int = 0, seed: int = 99) -> dict:
        """Expected applications per session by group; ratio = worst group / best group."""
        ctx = self.draw_contexts(n, seed)
        v = self.value_on(policy, ctx, period)
        g = np.array([self.group[u] for u, _ in ctx])
        by = {str(k): float(v[g == k].mean()) for k in sorted(set(g))}
        return {"by_group": by, "ratio": min(by.values()) / max(by.values())}


# ---- reference policies ------------------------------------------------------------------


def keyword_policy(w: World, u: int, cands: np.ndarray) -> np.ndarray:
    """Today's baseline: overlap between the visible profile and the posting."""
    return w.F[cands] @ w.X[u]


def random_policy(w: World, u: int, cands: np.ndarray) -> np.ndarray:
    return np.random.default_rng(u * 7919 + int(cands.sum())).random(len(cands))


def oracle_policy(w: World, u: int, cands: np.ndarray, period: int = 0) -> np.ndarray:
    """Upper bound that reads the hidden truth. For charts only, never deployable."""
    return w.appeal(u, cands, period)


def training_sessions(sessions: list[Session]) -> list[Session]:
    """DPDP s.9(3): behaviour of under-18s never enters training data."""
    return [s for s in sessions if not s.minor]
