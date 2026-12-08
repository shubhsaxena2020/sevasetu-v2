"""Career Agent fit: how well a person's profile matches a posting, 0-1, deterministic.

Two parts. `family` is the cosine of skill-family vectors (coarse: "both are design"). `overlap` is
skill-level: for each skill the posting asks for, the best match anywhere in the profile
(exact phrase 1.0, every word 0.9, some words 0.5, same family only 0.25, nothing 0). Skill overlap
carries more weight, so two design postings no longer tie just because they share a family.
"""

import re
from functools import lru_cache

import numpy as np

from sevasetu.taxonomy import families_of, vector

W_FAMILY, W_OVERLAP = 0.4, 0.6
_TOK = re.compile(r"[a-z0-9+#]+")
_STOP = {"and", "the", "for", "with", "basic", "intern", "junior", "senior", "new", "work", "skills", "skill"}


@lru_cache(maxsize=65536)
def _stems(text: str) -> frozenset[str]:
    return frozenset(t[:5] for t in _TOK.findall(text.lower()) if len(t) >= 3 and t not in _STOP)


def _whole(needle: str, hay: str) -> bool:
    """needle occurs in hay as a whole phrase (no word character on either side); no regex compile."""
    i = hay.find(needle)
    while i != -1:
        j = i + len(needle)
        if (i == 0 or not hay[i - 1].isalnum() and hay[i - 1] != "_") and            (j == len(hay) or not hay[j].isalnum() and hay[j] != "_"):
            return True
        i = hay.find(needle, i + 1)
    return False


def skill_match(skill: str, profile: list[str]) -> float:
    return _skill_match(skill, tuple(profile))


@lru_cache(maxsize=65536)  # an agent run scores thousands of postings against one profile
def _skill_match(skill: str, profile: tuple[str, ...]) -> float:
    needle = skill.lower().strip()
    want, best = _stems(skill), 0.0
    for p in profile:
        if needle and _whole(needle, p.lower()):
            return 1.0
        have = _stems(p)
        if want and want <= have:
            best = max(best, 0.9)
        elif want & have:
            best = max(best, 0.5)
    if best == 0.0:
        mine = {f for p in profile for f in families_of(p)}
        if mine & set(families_of(skill)):
            best = 0.25
    return best


def overlap(profile: list[str], skills: list[str]) -> float:
    skills = [s for s in skills if s.strip()][:8]
    return sum(skill_match(s, profile) for s in skills) / len(skills) if skills else 0.0


def fit(profile: list[str], skills: list[str], title: str) -> float:
    family = float(np.dot(_vec(tuple(profile)), _vec(tuple(skills) + (title,))))
    # postings without a skills list (most licensed feeds) are matched on their title words instead
    return round(W_FAMILY * family + W_OVERLAP * overlap(profile, list(skills) or [title]), 3)


@lru_cache(maxsize=16384)
def _vec(skills: tuple[str, ...]) -> np.ndarray:
    v = vector(list(skills))
    v.flags.writeable = False  # shared across calls
    return v
