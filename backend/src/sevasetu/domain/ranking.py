from enum import StrEnum

from pydantic import BaseModel, Field


class CriterionKind(StrEnum):
    must = "must"
    nice = "nice"


class Criterion(BaseModel):
    id: str
    text: str
    kind: CriterionKind
    weight: float = Field(gt=0)
    evidence_types: list[str] = []


class Rubric(BaseModel):
    id: str
    opportunity_id: str
    version: int = 1
    criteria: list[Criterion]
    disallowed: list[str] = []  # e.g. "graduation year", "college tier"
    approved_by: str | None = None


class Met(StrEnum):
    yes = "yes"
    partial = "partial"
    no = "no"
    unknown = "unknown"  # unknown is NOT the same as no


class Evidence(BaseModel):
    criterion_id: str
    met: Met
    quote: str | None = None
    source: str | None = None  # verified_credential | document | self_claim
    confidence: float = Field(1.0, ge=0, le=1)


class RankResult(BaseModel):
    application_id: str
    alias: str
    score_raw: float
    qualifying_pct: float = Field(ge=0, le=100)  # calibrated P(shortlisted | this posting)
    ci_low: float = Field(ge=0, le=100)
    ci_high: float = Field(ge=0, le=100)
    n: int = Field(ge=0)
    rank: int = Field(ge=1)
    evidence: list[Evidence]
    gaps: list[str] = []
    guard_flags: list[str] = []
    recommendation: str  # "shortlist" | "hold": a suggestion only, humans act
    model_version: str
    rubric_version: int
    prompt_hash: str | None = None


class ReviewerAction(BaseModel):
    application_id: str
    reviewer_id: str
    action: str  # shortlist | hold | advance | decline
    reason_code: str
    overrode_agent: bool


class WinningProfile(BaseModel):
    mode: str  # aggregate | synthetic
    k: int
    cells: list[dict]  # [{criterion_id, share_with_evidence}] — never row-level


class CoachAction(BaseModel):
    change: str
    cost_days: float
    lift_low: float
    lift_high: float
    links: list[str] = []


class CoachReport(BaseModel):
    application_id: str
    own_gaps: list[Evidence]
    winning_profile: WinningProfile
    actions: list[CoachAction]
    in_holdout: bool = False
