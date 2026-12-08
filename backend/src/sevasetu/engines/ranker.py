"""Ranking Agent core: deterministic weighted score + isotonic calibration.

No LLM here. The LLM's only job upstream is to fill Evidence (met/partial/no/unknown + quote);
this module turns evidence into a score, a calibrated "qualifying %", a rank and a suggestion.
The ranker never sees names, gender, photo, college or city: its only input is evidence.
"""

import hashlib
from dataclasses import dataclass, field

import numpy as np
from sklearn.isotonic import IsotonicRegression

from sevasetu.domain.ranking import CriterionKind, Evidence, Met, RankResult, Rubric

MODEL_VERSION = "ranker-det-1"

MET_VALUE = {Met.yes: 1.0, Met.partial: 0.5, Met.no: 0.0, Met.unknown: 0.0}
# Verified evidence counts more than a self-claim.
SOURCE_WEIGHT = {"verified_credential": 1.0, "document": 0.85, "self_claim": 0.6, None: 0.6}


def criterion_credit(ev: Evidence) -> float:
    return MET_VALUE[ev.met] * SOURCE_WEIGHT.get(ev.source, 0.6) * ev.confidence


def score(rubric: Rubric, evidence: list[Evidence]) -> float:
    """Weighted credit in [0, 1]. Criteria with no evidence row count as unknown."""
    by_id = {e.criterion_id: e for e in evidence}
    total = sum(c.weight for c in rubric.criteria)
    got = sum(c.weight * criterion_credit(by_id[c.id]) for c in rubric.criteria if c.id in by_id)
    return got / total if total else 0.0


def gaps(rubric: Rubric, evidence: list[Evidence]) -> list[str]:
    """Flags, never exclusions. 'unknown' is reported separately from 'missing'."""
    by_id = {e.criterion_id: e for e in evidence}
    out = []
    for c in rubric.criteria:
        e = by_id.get(c.id)
        met = e.met if e else Met.unknown
        if met is Met.no:
            out.append(f"{'missing_must' if c.kind is CriterionKind.must else 'missing'}:{c.id}")
        elif met is Met.unknown:
            out.append(f"unknown:{c.id}")
        elif met is Met.partial:
            out.append(f"partial:{c.id}")
        elif e.source == "self_claim":
            out.append(f"unverified:{c.id}")
    return out


def why_not_higher(rubric: Rubric, mine: list[Evidence], above: list[Evidence]) -> list[str]:
    """Criterion ids where the applicant ranked just above earned more weighted credit."""
    a = {e.criterion_id: e for e in mine}
    b = {e.criterion_id: e for e in above}
    diffs = []
    for c in rubric.criteria:
        ca = criterion_credit(a[c.id]) if c.id in a else 0.0
        cb = criterion_credit(b[c.id]) if c.id in b else 0.0
        if cb > ca:
            diffs.append((c.weight * (cb - ca), c.id))
    return [cid for _, cid in sorted(diffs, reverse=True)]


@dataclass
class Calibrator:
    """Isotonic map score -> P(shortlisted), with a bootstrap CI precomputed on a grid."""

    grid: np.ndarray = field(default_factory=lambda: np.linspace(0, 1, 101))
    mean: np.ndarray | None = None
    lo: np.ndarray | None = None
    hi: np.ndarray | None = None
    n: int = 0
    version: str = "uncalibrated"

    def fit(self, scores, labels, n_boot: int = 200, seed: int = 7, version: str = "iso-1",
            smooth: float = 0.0) -> "Calibrator":
        x = np.asarray(scores, dtype=float)
        y = np.asarray(labels, dtype=float)
        if len(x) < 2 or len(set(y)) < 2:
            raise ValueError("need at least two labelled examples with both outcomes")
        iso = IsotonicRegression(y_min=0, y_max=1, out_of_bounds="clip").fit(x, y)
        self.mean = iso.predict(self.grid)
        rng = np.random.default_rng(seed)
        boots = []
        for _ in range(n_boot):
            idx = rng.integers(0, len(x), len(x))
            if len(set(y[idx])) < 2:
                continue
            boots.append(IsotonicRegression(y_min=0, y_max=1, out_of_bounds="clip").fit(x[idx], y[idx]).predict(self.grid))
        b = np.vstack(boots) if boots else np.vstack([self.mean])
        self.lo, self.hi = np.percentile(b, 5, axis=0), np.percentile(b, 95, axis=0)
        if smooth:  # a Gaussian blur of a monotone curve is monotone, and it removes the step plateaus
            self.mean, self.lo, self.hi = (self._blur(a, smooth) for a in (self.mean, self.lo, self.hi))
        self.n, self.version = len(x), version
        return self

    def _blur(self, a: np.ndarray, sigma: float) -> np.ndarray:
        step = float(self.grid[1] - self.grid[0])
        k = np.exp(-0.5 * (np.arange(-4 * int(np.ceil(sigma / step)), 4 * int(np.ceil(sigma / step)) + 1) * step / sigma) ** 2)
        k /= k.sum()
        pad = (len(k) - 1) // 2
        return np.convolve(np.pad(a, pad, mode="edge"), k, mode="valid")

    def predict(self, s: float) -> tuple[float, float, float]:
        """(pct, ci_low, ci_high) in 0-100. Uncalibrated falls back to the raw score with a wide CI."""
        if self.mean is None:
            p = 100 * s
            return p, max(0.0, p - 25), min(100.0, p + 25)
        i = int(round(min(max(s, 0.0), 1.0) * (len(self.grid) - 1)))
        return 100 * float(self.mean[i]), 100 * float(self.lo[i]), 100 * float(self.hi[i])


def alias(application_id: str, rubric_version: int) -> str:
    """Stable pseudonym per posting version, so reviewers never see names."""
    return "C-" + hashlib.sha256(f"{application_id}:{rubric_version}".encode()).hexdigest()[:5].upper()


@dataclass
class Candidate:
    application_id: str
    evidence: list[Evidence]
    guard_flags: list[str] = field(default_factory=list)


def rank_pool(
    rubric: Rubric,
    pool: list[Candidate],
    calibrator: Calibrator | None = None,
    shortlist_pct: float = 60.0,
    prompt_hash: str | None = None,
) -> list[RankResult]:
    """Score, calibrate and order a pool. Ties break by alias, so the order is deterministic.

    The recommendation is a suggestion only: shortlist or hold. Decline does not exist here.
    """
    cal = calibrator or Calibrator()
    scored = []
    for c in pool:
        s = score(rubric, c.evidence)
        scored.append((s, alias(c.application_id, rubric.version), c))
    scored.sort(key=lambda t: (-t[0], t[1]))
    out = []
    for rank, (s, al, c) in enumerate(scored, start=1):
        pct, lo, hi = cal.predict(s)
        out.append(
            RankResult(
                application_id=c.application_id,
                alias=al,
                score_raw=round(s, 6),
                qualifying_pct=round(pct, 1),
                ci_low=round(lo, 1),
                ci_high=round(hi, 1),
                n=cal.n,
                rank=rank,
                evidence=c.evidence,
                gaps=gaps(rubric, c.evidence),
                guard_flags=c.guard_flags,
                recommendation="shortlist" if pct >= shortlist_pct and not c.guard_flags else "hold",
                model_version=f"{MODEL_VERSION}+{cal.version}",
                rubric_version=rubric.version,
                prompt_hash=prompt_hash,
            )
        )
    return out
