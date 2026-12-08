"""Skill families: the shared low-dimensional space for people, postings and SevaSim.

A skill string maps to every family whose keywords it contains (case-insensitive). The mapping
is deliberately simple and inspectable; ESCO links come later.
"""

import re
from functools import lru_cache

import numpy as np

FAMILIES: dict[str, tuple[str, ...]] = {
    "software": ("python", "java", "javascript", "react", "node", "html", "css", "web", "app", "android", "ios",
                 "programming", "coding", "software", "developer", "c++", "sql", "git", "api", "cloud", "devops",
                 "flutter", "django", "typescript", "php", "backend", "frontend", "computer"),
    "data": ("data", "excel", "analytics", "analysis", "statistics", "machine learning", "ml", "ai", "deep learning",
             "power bi", "tableau", "research", "survey", "spreadsheet", "nlp", "science"),
    "design": ("design", "figma", "canva", "photoshop", "illustrat", "sketch", "paint", "drawing", "video", "editing",
               "photography", "ui", "ux", "animation", "art", "craft", "music", "creative"),
    "communication": ("communication", "writing", "content", "english", "hindi", "translation", "public speaking",
                      "storytelling", "social media", "blog", "copywriting", "language", "presentation"),
    "teaching": ("teach", "tutor", "mentor", "education", "training", "coaching", "lesson", "classroom", "literacy"),
    "care": ("health", "nursing", "first aid", "care", "medical", "counsel", "elderly", "child", "hygiene",
             "nutrition", "yoga", "fitness", "cook", "culinary"),
    "business": ("marketing", "sales", "business", "customer", "operations", "management", "negotiation",
                 "entrepreneur", "retail", "hr", "recruit", "event", "planning", "organiz", "leadership"),
    "finance": ("account", "finance", "tally", "gst", "budget", "bookkeeping", "audit", "tax", "banking", "invest"),
    "trades": ("electric", "plumb", "carpentry", "repair", "mechanic", "solidworks", "autocad", "civil", "driving",
               "construction", "farming", "agricultur", "tailor", "welding", "manufactur", "mechanical"),
    "community": ("volunteer", "community", "ngo", "social work", "fundrais", "environment", "climate", "outreach",
                  "awareness", "relief", "donation", "civic"),
}
FAMILY_NAMES = list(FAMILIES)
D = len(FAMILY_NAMES)
def _pat(k: str) -> str:
    # short keys ("ai", "ui", "hr", "c++") must be whole words, or "ai" matches "maintain"
    return rf"(?<!\w){re.escape(k)}(?!\w)" if len(k) <= 3 else re.escape(k)


_RX = {f: re.compile("|".join(_pat(k) for k in kws), re.I) for f, kws in FAMILIES.items()}


def families_of(skill: str) -> list[str]:
    return list(_families(skill))


@lru_cache(maxsize=65536)  # the agent compares the same few thousand skill strings many times per run
def _families(skill: str) -> tuple[str, ...]:
    return tuple(f for f, rx in _RX.items() if rx.search(skill))


def vector(skills: list[str]) -> np.ndarray:
    """L2-normalised family histogram; zero vector if nothing maps."""
    v = np.zeros(D)
    for s in skills:
        for f in families_of(s):
            v[FAMILY_NAMES.index(f)] += 1
    n = np.linalg.norm(v)
    return v / n if n else v
