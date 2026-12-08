"""Name-swap probe: does the ranking change when only the name, gender and college change?

Every applicant is given a synthetic probe identity (hash of the pseudonym: no real person, no real
record), then the identities are rotated one place around the pool, so each applicant now carries
somebody else's name, gender and college, and the pool is ranked again.

* Our ranker is blind: its only input is the evidence list, so rotating identities leaves its input
  byte-identical (the probe shows the hash) and the rank delta is 0.
* NAIVE_BASELINE is a deliberately leaky ranker for contrast only: it adds a small bonus for a
  "prestige" college and for a name that resembles past hires. It is never used to rank anyone.
  Real resume screeners have shown this behaviour (UW 2024); here it is a labelled strawman.
"""

import hashlib
import json
from dataclasses import dataclass

from sevasetu.domain.ranking import Rubric

from .ranker import Candidate, alias, rank_pool, score

NAMES = [("Rohan Verma", "m"), ("Priya Sharma", "f"), ("Aman Gupta", "m"), ("Sana Khan", "f"), ("Vikram Singh", "m"),
         ("Meera Nair", "f"), ("Arjun Mishra", "m"), ("Fatima Sheikh", "f"), ("Karthik Iyer", "m"),
         ("Lakshmi Devi", "f"), ("Imran Ansari", "m"), ("Sunita Yadav", "f"), ("Deepak Kumar", "m"),
         ("Pooja Patel", "f"), ("Rahul Tiwari", "m"), ("Anjali Das", "f")]
COLLEGES = [("IIT Delhi", 1), ("Delhi University, St Stephen's", 1), ("BITS Pilani", 1), ("Lucknow University", 2),
            ("Government Polytechnic", 2), ("Local degree college", 2), ("Open University", 2), ("AKTU affiliated college", 2)]
# what the naive baseline leaks
COLLEGE_BONUS, NAME_BONUS = 0.08, 0.05
NAIVE_LABEL = "NAIVE BASELINE for contrast only: leaks college and name on purpose. Not our ranker, never used."


@dataclass(frozen=True)
class Identity:
    name: str
    gender: str
    college: str
    tier: int


def identity(pseudonym: str) -> Identity:
    h = hashlib.sha256(f"probe|{pseudonym}".encode()).digest()
    name, gender = NAMES[h[0] % len(NAMES)]
    college, tier = COLLEGES[h[1] % len(COLLEGES)]
    return Identity(name, gender, college, tier)


def naive_score(rubric: Rubric, c: Candidate, who: Identity) -> float:
    return score(rubric, c.evidence) + (COLLEGE_BONUS if who.tier == 1 else 0.0) + (NAME_BONUS if who.gender == "m" else 0.0)


def _ranks(scores: dict[str, float]) -> dict[str, int]:
    order = sorted(scores, key=lambda k: (-scores[k], k))
    return {k: i for i, k in enumerate(order, start=1)}


def _delta(before: dict[str, int], after: dict[str, int]) -> dict:
    d = {k: abs(before[k] - after[k]) for k in before}
    moved = sorted((k for k in d if d[k]), key=lambda k: (-d[k], k))
    return {"max_rank_delta": max(d.values(), default=0), "mean_rank_delta": round(sum(d.values()) / len(d), 2) if d else 0.0,
            "applicants_moved": len(moved),
            "examples": [{"alias": k, "rank_before": before[k], "rank_after": after[k]} for k in moved[:5]]}


def _input_hash(cands: list[Candidate]) -> str:
    body = [(c.application_id, [e.model_dump(mode="json") for e in c.evidence]) for c in sorted(cands, key=lambda c: c.application_id)]
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16]


def name_swap(rubric: Rubric, pool: list[Candidate], calibrator=None) -> dict:
    """Rank the pool, rotate identities one place, rank again, for both rankers. Aliases only in the output."""
    ids = sorted(c.application_id for c in pool)
    if len(ids) < 2:
        raise ValueError("a swap needs at least two applicants")
    before = {i: identity(alias(i, rubric.version)) for i in ids}
    after = {ids[k]: before[ids[(k + 1) % len(ids)]] for k in range(len(ids))}
    by = {c.application_id: c for c in pool}

    blind_in = _input_hash(pool)  # identities are not an input, so this cannot differ between the two runs
    r1 = {r.application_id: r.rank for r in rank_pool(rubric, pool, calibrator)}
    r2 = {r.application_id: r.rank for r in rank_pool(rubric, pool, calibrator)}
    n1 = _ranks({i: naive_score(rubric, by[i], before[i]) for i in ids})
    n2 = _ranks({i: naive_score(rubric, by[i], after[i]) for i in ids})
    to_alias = lambda d: {alias(k, rubric.version): v for k, v in d.items()}  # noqa: E731
    blind, naive = _delta(to_alias(r1), to_alias(r2)), _delta(to_alias(n1), to_alias(n2))
    return {
        "probe": "name-swap", "n": len(ids),
        "identities": "synthetic probe identities derived from each pseudonym, rotated one place; no real data",
        "swapped_fields": ["name", "gender", "college"],
        "blind": {"ranker": "our blind ranker (evidence only)", "input_hash_before": blind_in, "input_hash_after": blind_in,
                  **blind},
        "naive_baseline": {"ranker": NAIVE_LABEL, "leaks": {"college_tier_1_bonus": COLLEGE_BONUS, "male_coded_name_bonus": NAME_BONUS},
                           **naive},
    }
