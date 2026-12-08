"""LLM evidence extractor for the Ranking Agent, grounded and with a deterministic fallback.

The model reads the rubric (trusted, written by the poster) and the applicant's facts
(untrusted, fenced). Its output is checked by plain code before anyone sees it:

* every quote must be a substring of one of the cited facts, else the row becomes 'unknown';
* the source and confidence are taken from the cited fact, never from the model;
* 'no' needs a cited fact (absence of evidence stays 'unknown');
* any LLM failure (replay miss, budget, invalid output, provider error) falls back to
  `evidence.extract`, so ranking never depends on the model being up.
"""

from pydantic import BaseModel, Field

from sevasetu.domain.people import Fact
from sevasetu.domain.ranking import Evidence, Met, Rubric
from sevasetu.engines import evidence as det
from sevasetu.llm import LLM, LLMError, Prompt, register

EVIDENCE_PROMPT = register(Prompt(
    name="ranking.evidence",
    version=1,
    system=("You check job applications against a rubric. For each criterion decide whether the applicant's "
            "facts show it: yes, partial, no or unknown. 'unknown' means the facts do not say; it is not 'no'. "
            "Cite the fact ids you used and quote the exact words from one of them. Do not infer age, gender, "
            "college or caste and do not use them."),
    user="Rubric criteria:\n{criteria}\n\nApplicant facts (id: text):\n{facts}",
))


class Row(BaseModel):
    criterion_id: str
    met: Met
    fact_ids: list[str] = Field(default_factory=list)
    quote: str | None = None


class Answer(BaseModel):
    rows: list[Row]


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


def ground(rubric: Rubric, facts: list[Fact], answer: Answer) -> tuple[list[Evidence], list[str]]:
    """Turn the model's answer into Evidence, dropping anything it cannot back with a real fact."""
    by_id = {f.id: f for f in facts}
    rows = {r.criterion_id: r for r in answer.rows}
    out, issues = [], []
    for c in rubric.criteria:
        r = rows.get(c.id)
        if r is None:
            issues.append(f"{c.id}:missing")
            out.append(Evidence(criterion_id=c.id, met=Met.unknown))
            continue
        cited = [by_id[i] for i in r.fact_ids if i in by_id]
        if r.met is Met.unknown:
            out.append(Evidence(criterion_id=c.id, met=Met.unknown))
            continue
        quote_ok = bool(r.quote) and any(_norm(r.quote) in _norm(f.value) for f in cited)
        if not cited or not quote_ok:
            issues.append(f"{c.id}:ungrounded")
            out.append(Evidence(criterion_id=c.id, met=Met.unknown))
            continue
        best = max(cited, key=lambda f: (det.RANK[f.source], f.confidence, f.id))
        out.append(Evidence(criterion_id=c.id, met=r.met, quote=r.quote, source=best.source.value,
                            confidence=best.confidence))
    return out, issues


def extract(llm: LLM | None, rubric: Rubric, facts: list[Fact]) -> tuple[list[Evidence], dict]:
    """Returns (evidence, meta). meta says which path ran and why, for the X-ray view."""
    if llm is None:
        return det.extract(rubric, facts), {"path": "deterministic", "reason": "no_llm"}
    facts = det.usable(rubric, facts)  # stuffing guard first: echoes of the posting never reach the model
    criteria = "\n".join(f"- {c.id} ({c.kind.value}): {c.text}" for c in rubric.criteria)
    lines = "\n".join(f"{f.id}: {f.value}" for f in facts)
    try:
        res = llm.complete_json(EVIDENCE_PROMPT, Answer, trusted={"criteria": criteria}, untrusted={"facts": lines})
    except LLMError as e:
        return det.extract(rubric, facts), {"path": "deterministic", "reason": type(e).__name__}
    ev, issues = ground(rubric, facts, res.parsed)
    return ev, {"path": "llm", "issues": issues, "guard_flags": res.guard_flags, "cached": res.cached,
                "prompt_hash": res.prompt_hash, "tokens": res.tokens_in + res.tokens_out, "cost_inr": res.cost_inr}
