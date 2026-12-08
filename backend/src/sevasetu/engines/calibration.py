"""The default calibrator for "qualifying %": isotonic regression of shortlist outcomes on ranker score.

The outcomes are SIMULATED (SevaSim organiser: a noisy, saturating response to the weighted score,
published below). Nothing here is calibrated on real hiring decisions yet, so every screen that
shows the number says "estimate" and shows the range and N. When real labelled outcomes exist,
replace `outcomes()` and keep the rest.
"""

from functools import lru_cache

import numpy as np

from .ranker import Calibrator

VERSION = "iso-sevasim-1"
# P(shortlisted | score) = FLOOR + (CEIL - FLOOR) * logistic((score - CENTRE) / WIDTH)
# A real organiser is noisy: a perfect profile is shortlisted about three times in four, and a
# profile with nothing shown still gets picked now and then.
FLOOR, CEIL, CENTRE, WIDTH = 0.04, 0.76, 0.357, 0.143
N_OUTCOMES = 4000
SMOOTH = 0.05  # score units; blurs isotonic steps so near scores are not shown as identical


def p_shortlist(score):
    return FLOOR + (CEIL - FLOOR) / (1 + np.exp(-(np.asarray(score, dtype=float) - CENTRE) / WIDTH))


def outcomes(n: int = N_OUTCOMES, seed: int = 11) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    # scores spread like a real pool (a few strong, many thin), plus a flat part so both ends have data
    s = np.concatenate([rng.beta(1.3, 1.7, n * 2 // 3), rng.uniform(0, 1, n - n * 2 // 3)])
    s = np.round(s / 0.02) * 0.02  # scores are compared at two decimals, which also steadies both ends
    return s, (rng.random(n) < p_shortlist(s)).astype(float)


@lru_cache(maxsize=1)
def default() -> Calibrator:
    s, y = outcomes()
    return Calibrator().fit(s, y, version=VERSION, smooth=SMOOTH)
