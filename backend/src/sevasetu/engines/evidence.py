"""Deterministic evidence extractor: the no-LLM fallback for the Ranking Agent.

For each rubric criterion it looks for facts that mention one of the criterion's keywords
(criterion text split on ',', ' or ', '/'). Best source wins: verified credential > document >
self-claim. A fact in the same skill family counts as partial. Absence of evidence is
'unknown', never 'no': only a fact that explicitly says otherwise could make it 'no'.

Keyword-stuffing guard: a self-claim that only repeats the posting's own words (after dropping
filler such as "expert" or "skilled") says nothing the poster did not already write, so it is not
evidence and never reaches a criterion. Verified credentials and documents are never filtered:
they are checked against their source, not against their wording.
"""

import re

from sevasetu.domain.people import Fact, FactSource
from sevasetu.domain.ranking import Evidence, Met, Rubric
from sevasetu.taxonomy import families_of

RANK = {FactSource.verified_credential: 3, FactSource.document: 2, FactSource.self_claim: 1}
_SPLIT = re.compile(r",|/|\bor\b|\band\b", re.I)
_TOK = re.compile(r"[a-z0-9+#]+")
# words that add no information to a claim
_FILLER = {
    "i", "am", "is", "are", "was", "have", "has", "had", "with", "in", "of", "at", "on", "for", "to", "the", "a", "an",
    "and", "or", "my", "me", "very", "highly", "really", "also", "good", "great", "best", "strong", "expert",
    "excellent", "skilled", "skill", "skills", "proficient", "experienced", "experience", "knowledge", "work", "working",
    "years", "year", "pro", "master", "top", "ninja", "rockstar", "specialist", "professional", "amazing", "perfect",
}


def keywords(text: str) -> list[str]:
    return [k.strip().lower() for k in _SPLIT.split(text) if len(k.strip()) >= 2]


def _stems(text: str) -> set[str]:
    return {t[:5] for t in _TOK.findall(text.lower())}


def echoes(rubric: Rubric, facts: list[Fact]) -> list[Fact]:
    """Self-claims made only of rubric words and filler: the stuffing the score must not reward."""
    vocab = set().union(*(_stems(c.text) for c in rubric.criteria)) | {t[:5] for t in _FILLER}
    return [f for f in facts if f.source is FactSource.self_claim and not (_stems(f.value) - vocab)]


def usable(rubric: Rubric, facts: list[Fact]) -> list[Fact]:
    gone = {f.id for f in echoes(rubric, facts)}
    return [f for f in facts if f.id not in gone]


def extract(rubric: Rubric, facts: list[Fact]) -> list[Evidence]:
    facts = usable(rubric, facts)
    out = []
    for c in rubric.criteria:
        kws = keywords(c.text)
        hits = [f for f in facts if any(k in f.value.lower() for k in kws)]
        if hits:
            best = max(hits, key=lambda f: (RANK[f.source], f.confidence, f.id))
            out.append(Evidence(criterion_id=c.id, met=Met.yes, quote=best.value, source=best.source.value,
                                confidence=best.confidence))
            continue
        fams = {fam for k in kws for fam in families_of(k)}
        near = [f for f in facts if fams & set(families_of(f.value))]
        if near:
            best = max(near, key=lambda f: (RANK[f.source], f.confidence, f.id))
            out.append(Evidence(criterion_id=c.id, met=Met.partial, quote=best.value, source=best.source.value,
                                confidence=best.confidence * 0.8))
        else:
            out.append(Evidence(criterion_id=c.id, met=Met.unknown))
    return out
