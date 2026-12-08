"""Career Agent fit: how well a person's profile matches a posting, 0-1, deterministic.

Two parts. `family` is the cosine of skill-family vectors (coarse: "both are design"). `overlap` is
skill-level: for each skill the posting asks for, the best match anywhere in the profile
(exact phrase 1.0, every word 0.9, some words 0.5, same family only 0.25, nothing 0). Skill overlap
carries more weight, so two design postings no longer tie just because they share a family.
"""

import re

import numpy as np

from sevasetu.taxonomy import families_of, vector

W_FAMILY, W_OVERLAP = 0.4, 0.6
_TOK = re.compile(r"[a-z0-9+#]+")
_STOP = {"and", "the", "for", "with", "basic", "intern", "junior", "senior", "new", "work", "skills", "skill"}


def _stems(text: str) -> set[str]:
    return {t[:5] for t in _TOK.findall(text.lower()) if len(t) >= 3 and t not in _STOP}


def skill_match(skill: str, profile: list[str]) -> float:
    s = skill.lower().strip()
    exact = re.compile(rf"(?<!\w){re.escape(s)}(?!\w)")
    want, best = _stems(skill), 0.0
    for p in profile:
        if exact.search(p.lower()):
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
    family = float(np.dot(vector(profile), vector(list(skills) + [title])))
    # postings without a skills list (most licensed feeds) are matched on their title words instead
    return round(W_FAMILY * family + W_OVERLAP * overlap(profile, list(skills) or [title]), 3)
