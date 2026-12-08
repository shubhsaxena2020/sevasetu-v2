"""Off-policy estimates of a new ranking policy from logged sessions (item-position model).

Value = expected applications per session. For each position k, a logged session tells us the
reward for the target policy's k-th item only if the logger showed that same item at k; we
re-weight by 1 / propensity. Estimates come with a bootstrap 90% interval over sessions.
"""

from collections.abc import Callable

import numpy as np

from .world import Policy, Session, World

# q(world, user, opps, positions) -> predicted P(apply) per (opp, position); used by DR
RewardModel = Callable[[World, int, np.ndarray, np.ndarray], np.ndarray]


def _per_session(world: World, policy: Policy, sessions: list[Session], q: RewardModel | None):
    """Rows of (match/prop * reward, match/prop, dm, dr) per session, summed over positions."""
    L = world.cfg.slate
    ips = np.zeros((len(sessions), L))
    w = np.zeros((len(sessions), L))
    dm = np.zeros(len(sessions))
    dr = np.zeros(len(sessions))
    for i, s in enumerate(sessions):
        target = world.greedy_slate(policy, s.user, s.cands)
        n = min(len(target), len(s.slate))
        match = target[:n] == s.slate[:n]
        wk = match / s.propensity[:n]
        ips[i, :n] = wk * s.applied[:n]
        w[i, :n] = wk
        if q is not None:
            k = np.arange(1, n + 1)
            q_t = q(world, s.user, target[:n], k)
            dm[i] = q_t.sum()
            dr[i] = q_t.sum() + (wk * (s.applied[:n] - q_t)).sum()
    return ips, w, dm, dr


def _boot(fn, n: int, seed: int = 3, b: int = 300) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    vals = [fn(rng.integers(0, n, n)) for _ in range(b)]
    return float(np.percentile(vals, 5)), float(np.percentile(vals, 95))


def estimate(world: World, policy: Policy, sessions: list[Session], q: RewardModel | None = None, b: int = 300) -> dict:
    ips, w, dm, dr = _per_session(world, policy, sessions, q)
    n = len(sessions)

    def f_ips(idx):
        return ips[idx].sum(1).mean()

    def f_snips(idx):
        den = w[idx].sum(0)
        return float(np.sum(np.where(den > 0, ips[idx].sum(0) / np.where(den > 0, den, 1), 0)))

    out = {"n": n, "ips": float(f_ips(np.arange(n))), "ips_ci": _boot(f_ips, n, b=b),
           "snips": f_snips(np.arange(n)), "snips_ci": _boot(f_snips, n, b=b)}
    if q is not None:
        out |= {"dm": float(dm.mean()), "dr": float(dr.mean()), "dr_ci": _boot(lambda i: dr[i].mean(), n, b=b)}
    return out
