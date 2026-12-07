"""Deterministic evidence extractor: the no-LLM fallback for the Ranking Agent.

For each rubric criterion it looks for facts that mention one of the criterion's keywords
(criterion text split on ',', ' or ', '/'). Best source wins: verified credential > document >
self-claim. A fact in the same skill family counts as partial. Absence of evidence is
'unknown', never 'no': only a fact that explicitly says otherwise could make it 'no'.
"""

import re

from sevasetu.domain.people import Fact, FactSource
from sevasetu.domain.ranking import Evidence, Met, Rubric
from sevasetu.taxonomy import families_of

RANK = {FactSource.verified_credential: 3, FactSource.document: 2, FactSource.self_claim: 1}
_SPLIT = re.compile(r",|/|\bor\b|\band\b", re.I)


def keywords(text: str) -> list[str]:
    return [k.strip().lower() for k in _SPLIT.split(text) if len(k.strip()) >= 2]


def extract(rubric: Rubric, facts: list[Fact]) -> list[Evidence]:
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
