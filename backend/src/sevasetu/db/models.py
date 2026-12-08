"""Postgres schema. Pydantic models in sevasetu.domain stay the API contract; these are storage.

Enum-like columns are TEXT + CHECK (built from the domain StrEnums) so adding a value is a
one-line migration, not an ALTER TYPE.
"""

from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.dialects.postgresql.base import ischema_names
from sqlalchemy.orm import Mapped, mapped_column

from sevasetu.domain.application import Actor, State
from sevasetu.domain.opportunity import Lane, OppType
from sevasetu.domain.people import ConsentStatus, FactKind, FactSource
from sevasetu.domain.project import Assurance, CauseArea, Mode, PayKind, PosterKind, TravelRadius
from sevasetu.domain.records import LedgerKind

from .base import EMBED_DIM, Base

ischema_names["vector"] = Vector  # so reflection/autogenerate recognise pgvector columns


def _in(col: str, enum) -> str:
    return f"{col} IN ({', '.join(repr(e.value) for e in enum)})"


def _now():
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


# --- sources, orgs, opportunities -------------------------------------------------------


class Source(Base):
    """One row per connector: doubles as the Terms Ledger."""

    __tablename__ = "sources"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    lane: Mapped[str] = mapped_column(String, nullable=False)
    url: Mapped[str | None] = mapped_column(Text)
    terms_url: Mapped[str | None] = mapped_column(Text)
    attribution: Mapped[str | None] = mapped_column(Text)
    allowed_actions: Mapped[list[str]] = mapped_column(ARRAY(String), server_default="{}", nullable=False)
    licence: Mapped[str | None] = mapped_column(Text)
    retrieved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (CheckConstraint(_in("lane", Lane), name="lane"),)


class Org(Base):
    __tablename__ = "orgs"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    domain: Mapped[str | None] = mapped_column(Text)
    verified: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)
    trust_tier: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)
    kind: Mapped[str] = mapped_column(String, server_default="ngo", nullable=False)  # PosterKind
    verified_by: Mapped[str | None] = mapped_column(Text)  # how: ".gov.in domain", "NGO Darpan (mock)", ...
    created_at: Mapped[datetime] = _now()
    __table_args__ = (CheckConstraint("trust_tier BETWEEN 0 AND 3", name="trust_tier"),
                      CheckConstraint(_in("kind", PosterKind), name="kind"))


class Opportunity(Base):
    __tablename__ = "opportunities"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    type: Mapped[str] = mapped_column(String, nullable=False)
    lane: Mapped[str] = mapped_column(String, nullable=False)
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id"), nullable=False)
    external_id: Mapped[str | None] = mapped_column(Text)
    org_id: Mapped[str] = mapped_column(ForeignKey("orgs.id"), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description_md: Mapped[str] = mapped_column(Text, server_default="", nullable=False)
    skills: Mapped[list[str]] = mapped_column(ARRAY(String), server_default="{}", nullable=False)
    city: Mapped[str | None] = mapped_column(Text)
    district: Mapped[str | None] = mapped_column(Text)
    state: Mapped[str | None] = mapped_column(Text)
    remote: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)
    schedule: Mapped[dict] = mapped_column(JSONB, server_default="{}", nullable=False)
    min_age: Mapped[int] = mapped_column(Integer, server_default="15", nullable=False)
    hazardous: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)
    comp: Mapped[dict] = mapped_column(JSONB, server_default="{}", nullable=False)
    pay_inr_month: Mapped[float | None] = mapped_column(Float)  # normalised for filters/benchmarks
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    valid_through: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    apply: Mapped[dict] = mapped_column(JSONB, nullable=False)
    team: Mapped[dict | None] = mapped_column(JSONB)
    content_hash: Mapped[str | None] = mapped_column(String(64))  # exact-key dedup
    dedup_cluster_id: Mapped[str | None] = mapped_column(String)
    trust_score: Mapped[float] = mapped_column(Float, server_default="1.0", nullable=False)
    trust_reasons: Mapped[list[str]] = mapped_column(ARRAY(String), server_default="{}", nullable=False)
    # projects (concept v3); hours_per_week and days live in `schedule`
    pay_kind: Mapped[str] = mapped_column(String, server_default="unpaid", nullable=False)
    pay_amount_inr: Mapped[float | None] = mapped_column(Float)  # stated up front for stipend/paid
    cause_area: Mapped[str | None] = mapped_column(String)
    mode: Mapped[str] = mapped_column(String, server_default="onsite", nullable=False)
    review_flags: Mapped[list[str]] = mapped_column(ARRAY(String), server_default="{}", nullable=False)
    embedding = mapped_column(Vector(EMBED_DIM))
    search = mapped_column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('english', coalesce(title, '')), 'A') || "
            "setweight(to_tsvector('english', coalesce(description_md, '')), 'B')",
            persisted=True,
        ),
    )
    created_at: Mapped[datetime] = _now()
    __table_args__ = (
        CheckConstraint(_in("type", OppType), name="type"),
        CheckConstraint(_in("lane", Lane), name="lane"),
        CheckConstraint("min_age IN (15, 18)", name="min_age"),
        CheckConstraint("NOT hazardous OR min_age = 18", name="hazardous_18"),
        CheckConstraint("lane = 'native' OR apply->>'mode' = 'external'", name="external_lane_apply"),
        CheckConstraint("trust_score BETWEEN 0 AND 1", name="trust_score"),
        CheckConstraint(_in("pay_kind", PayKind), name="pay_kind"),
        CheckConstraint("pay_kind = 'unpaid' OR pay_amount_inr > 0", name="pay_stated"),
        CheckConstraint(f"cause_area IS NULL OR {_in('cause_area', CauseArea)}", name="cause_area"),
        CheckConstraint(_in("mode", Mode), name="mode"),
        UniqueConstraint("source_id", "external_id", name="uq_opportunities_source_external"),
        Index("ix_opportunities_search", "search", postgresql_using="gin"),
        Index("ix_opportunities_skills", "skills", postgresql_using="gin"),
        Index(
            "ix_opportunities_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        Index("ix_opportunities_type_valid", "type", "valid_through"),
        Index("ix_opportunities_cluster", "dedup_cluster_id"),
        Index("ix_opportunities_content_hash", "content_hash"),
    )


# --- people, identity, consent ----------------------------------------------------------


class Person(Base):
    __tablename__ = "people"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    dob: Mapped[date] = mapped_column(Date, nullable=False)
    guardian_consent_id: Mapped[str | None] = mapped_column(String)
    district: Mapped[str | None] = mapped_column(Text)
    state: Mapped[str | None] = mapped_column(Text)
    interests: Mapped[list[str]] = mapped_column(ARRAY(String), server_default="{}", nullable=False)  # CauseArea
    availability: Mapped[dict] = mapped_column(JSONB, server_default="{}", nullable=False)  # project.Availability
    travel_radius: Mapped[str] = mapped_column(String, server_default="district", nullable=False)
    prefs_vector = mapped_column(Vector(EMBED_DIM))
    synthetic: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)  # SevaSim
    created_at: Mapped[datetime] = _now()
    __table_args__ = (CheckConstraint(_in("travel_radius", TravelRadius), name="travel_radius"),)


class PersonKey(Base):
    """Per-person data key (wrapped). Deleting it crypto-shreds the vault row and all PII."""

    __tablename__ = "person_keys"
    person_id: Mapped[str] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"), primary_key=True)
    wrapped_key: Mapped[bytes | None] = mapped_column(LargeBinary)
    shredded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _now()


class IdentityVault(Base):
    """Name, email, phone, photo, college: encrypted with the person's key, never read by rankers."""

    __tablename__ = "identity_vault"
    person_id: Mapped[str] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"), primary_key=True)
    nonce: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    updated_at: Mapped[datetime] = _now()


class Fact(Base):
    __tablename__ = "facts"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    person_id: Mapped[str] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(String, nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String, nullable=False)
    evidence_ref: Mapped[str | None] = mapped_column(Text)  # credential id or doc#page:bbox
    confidence: Mapped[float] = mapped_column(Float, server_default="1.0", nullable=False)
    created_at: Mapped[datetime] = _now()
    __table_args__ = (
        CheckConstraint(_in("kind", FactKind), name="kind"),
        CheckConstraint(_in("source", FactSource), name="source"),
        Index("ix_facts_person", "person_id"),
    )


class Mandate(Base):
    __tablename__ = "mandates"
    person_id: Mapped[str] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    body: Mapped[dict] = mapped_column(JSONB, nullable=False)  # domain.people.Mandate
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = _now()


class Consent(Base):
    __tablename__ = "consents"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    teen_id: Mapped[str] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[str] = mapped_column(String, server_default="pending", nullable=False)
    requested_at: Mapped[datetime] = _now()
    link_token_hash: Mapped[str | None] = mapped_column(String(64))  # one-time link; plain token never stored
    link_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    parent_check: Mapped[dict | None] = mapped_column(JSONB)  # AadhaarCheck: masked number only
    teen_check: Mapped[dict | None] = mapped_column(JSONB)
    evidence: Mapped[dict | None] = mapped_column(JSONB)  # ConsentEvidence
    ledger_seq: Mapped[int | None] = mapped_column(BigInteger)
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint(_in("status", ConsentStatus), name="status"),
        # masked number only, and no Aadhaar-shaped 4-4-4 digit run anywhere in the JSON
        # (hex hashes are excluded so a sha256 can't trip it)
        CheckConstraint(
            "(parent_check IS NULL OR parent_check->>'masked_number' ~ '^XXXX-XXXX-[0-9]{4}$') "
            "AND (teen_check IS NULL OR teen_check->>'masked_number' ~ '^XXXX-XXXX-[0-9]{4}$') "
            "AND (coalesce(parent_check::text, '') || ' ' || coalesce(teen_check::text, '')) "
            "!~ '(^|[^0-9a-fA-F])[0-9]{4}[ -]?[0-9]{4}[ -]?[0-9]{4}([^0-9a-fA-F]|$)'",
            name="no_full_aadhaar",
        ),
        Index("ix_consents_teen", "teen_id"),
    )


# --- applications and ranking -----------------------------------------------------------


class Application(Base):
    __tablename__ = "applications"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    person_id: Mapped[str] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"), nullable=False)
    opportunity_id: Mapped[str] = mapped_column(ForeignKey("opportunities.id"), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    mandate_version: Mapped[int | None] = mapped_column(Integer)
    mode: Mapped[str] = mapped_column(String, nullable=False)
    state: Mapped[str] = mapped_column(String, server_default="draft", nullable=False)
    skip_reason: Mapped[str | None] = mapped_column(Text)
    docs: Mapped[dict] = mapped_column(JSONB, server_default="{}", nullable=False)
    team_role: Mapped[str | None] = mapped_column(String)  # set by the Team Agent
    created_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = _now()
    __table_args__ = (
        CheckConstraint(_in("state", State), name="state"),
        CheckConstraint("mode IN ('auto', 'approved', 'manual')", name="mode"),
        Index("ix_applications_person_state", "person_id", "state"),
        Index("ix_applications_opportunity_state", "opportunity_id", "state"),
    )


class ApplicationTransition(Base):
    __tablename__ = "application_transitions"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), nullable=False)
    frm: Mapped[str] = mapped_column(String, nullable=False)
    to: Mapped[str] = mapped_column(String, nullable=False)
    actor: Mapped[str] = mapped_column(String, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    ts: Mapped[datetime] = _now()
    __table_args__ = (
        CheckConstraint(_in("actor", Actor), name="actor"),
        # belt and braces: the DB also refuses an AI decline
        CheckConstraint("NOT (\"to\" = 'declined' AND actor <> 'poster')", name="human_decline"),
        Index("ix_application_transitions_app", "application_id"),
    )


class Rubric(Base):
    __tablename__ = "rubrics"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    opportunity_id: Mapped[str] = mapped_column(ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    criteria: Mapped[list] = mapped_column(JSONB, nullable=False)
    disallowed: Mapped[list[str]] = mapped_column(ARRAY(String), server_default="{}", nullable=False)
    approved_by: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = _now()
    __table_args__ = (UniqueConstraint("opportunity_id", "version", name="uq_rubrics_opp_version"),)


class RankResultRow(Base):
    __tablename__ = "rank_results"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), nullable=False)
    rubric_version: Mapped[int] = mapped_column(Integer, nullable=False)
    model_version: Mapped[str] = mapped_column(String, nullable=False)
    score_raw: Mapped[float] = mapped_column(Float, nullable=False)
    qualifying_pct: Mapped[float] = mapped_column(Float, nullable=False)
    ci_low: Mapped[float] = mapped_column(Float, nullable=False)
    ci_high: Mapped[float] = mapped_column(Float, nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    recommendation: Mapped[str] = mapped_column(String, nullable=False)
    body: Mapped[dict] = mapped_column(JSONB, nullable=False)  # full RankResult (evidence, gaps, flags)
    created_at: Mapped[datetime] = _now()
    __table_args__ = (
        CheckConstraint("recommendation IN ('shortlist', 'hold')", name="recommendation"),
        Index("ix_rank_results_app", "application_id"),
    )


class ReviewerActionRow(Base):
    __tablename__ = "reviewer_actions"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), nullable=False)
    reviewer_id: Mapped[str] = mapped_column(String, nullable=False)
    action: Mapped[str] = mapped_column(String, nullable=False)
    reason_code: Mapped[str] = mapped_column(String, nullable=False)
    overrode_agent: Mapped[bool] = mapped_column(Boolean, nullable=False)
    ts: Mapped[datetime] = _now()
    __table_args__ = (CheckConstraint("action IN ('shortlist', 'hold', 'advance', 'decline')", name="action"),)


class CoachReportRow(Base):
    __tablename__ = "coach_reports"
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), primary_key=True)
    body: Mapped[dict] = mapped_column(JSONB, nullable=False)
    in_holdout: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)
    created_at: Mapped[datetime] = _now()


# --- projects: hours, poster ratings, application interviews ------------------------------


class HoursLog(Base):
    """The volunteer logs hours; the poster confirms or edits them. Only confirmed hours reach a credential."""

    __tablename__ = "hours_logs"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), nullable=False)
    hours: Mapped[float] = mapped_column(Float, nullable=False)
    work_date: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String, server_default="logged", nullable=False)
    confirmed_hours: Mapped[float | None] = mapped_column(Float)
    reason: Mapped[str | None] = mapped_column(Text)  # poster's reason for an edit or rejection
    logged_at: Mapped[datetime] = _now()
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint("hours > 0 AND hours <= 24", name="hours"),
        CheckConstraint("status IN ('logged', 'confirmed', 'edited', 'rejected')", name="status"),
        Index("ix_hours_logs_app", "application_id"),
    )


class PosterRating(Base):
    """Private: only admins see it. Repeated bad ratings put the poster up for review."""

    __tablename__ = "poster_ratings"
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), primary_key=True)
    org_id: Mapped[str] = mapped_column(ForeignKey("orgs.id"), nullable=False)
    paid_on_time: Mapped[bool | None] = mapped_column(Boolean)  # None for unpaid projects
    as_described: Mapped[bool] = mapped_column(Boolean, nullable=False)
    felt_safe: Mapped[bool] = mapped_column(Boolean, nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _now()
    __table_args__ = (Index("ix_poster_ratings_org", "org_id"),)


class Interview(Base):
    """The Career Agent's application interview for a stipend/paid project (3-5 questions, one at a time)."""

    __tablename__ = "interviews"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    person_id: Mapped[str] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"), nullable=False)
    opportunity_id: Mapped[str] = mapped_column(ForeignKey("opportunities.id"), nullable=False)
    questions: Mapped[list] = mapped_column(JSONB, nullable=False)  # [{id, text, recommended, why, kind}]
    answers: Mapped[dict] = mapped_column(JSONB, server_default="{}", nullable=False)  # {question_id: answer}
    status: Mapped[str] = mapped_column(String, server_default="open", nullable=False)
    draft: Mapped[dict | None] = mapped_column(JSONB)  # truth-gated note, once all questions are answered
    application_id: Mapped[str | None] = mapped_column(ForeignKey("applications.id"))
    created_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = _now()
    __table_args__ = (
        CheckConstraint("status IN ('open', 'drafted', 'applied', 'sent_to_parent', 'abandoned')", name="status"),
        Index("ix_interviews_person", "person_id"),
    )


# --- events, ledger, credentials, models ------------------------------------------------


class EventRow(Base):
    """Append-only (trigger in the migration). `minor` rows never enter training (DPDP s.9(3))."""

    __tablename__ = "events"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    ts: Mapped[datetime] = _now()
    actor: Mapped[str] = mapped_column(String, nullable=False)
    kind: Mapped[str] = mapped_column(String, nullable=False)
    subject_id: Mapped[str] = mapped_column(String, nullable=False)
    person_id: Mapped[str | None] = mapped_column(String)
    minor: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)
    position: Mapped[int | None] = mapped_column(Integer)
    propensity: Mapped[float | None] = mapped_column(Float)
    policy_version: Mapped[str | None] = mapped_column(String)
    model_version: Mapped[str | None] = mapped_column(String)
    payload: Mapped[dict | None] = mapped_column(JSONB)
    payload_hash: Mapped[str | None] = mapped_column(String(64))
    __table_args__ = (
        CheckConstraint("propensity IS NULL OR (propensity > 0 AND propensity <= 1)", name="propensity"),
        Index("ix_events_kind_ts", "kind", "ts"),
        Index("ix_events_subject", "subject_id"),
    )


class LedgerEntryRow(Base):
    """Hashes and commitments only. Append-only (trigger)."""

    __tablename__ = "ledger_entries"
    seq: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    prev_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    entry_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    kind: Mapped[str] = mapped_column(String, nullable=False)
    commitment: Mapped[str] = mapped_column(String(64), nullable=False)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    __table_args__ = (CheckConstraint(_in("kind", LedgerKind), name="kind"),)


class MerkleRoot(Base):
    __tablename__ = "merkle_roots"
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    root: Mapped[str] = mapped_column(String(64), nullable=False)
    first_seq: Mapped[int] = mapped_column(BigInteger, nullable=False)
    last_seq: Mapped[int] = mapped_column(BigInteger, nullable=False)


class CredentialRow(Base):
    __tablename__ = "credentials"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    subject_did: Mapped[str] = mapped_column(String, nullable=False)
    person_id: Mapped[str | None] = mapped_column(ForeignKey("people.id", ondelete="SET NULL"))
    issuer: Mapped[str] = mapped_column(String, nullable=False)
    type: Mapped[str] = mapped_column(String, nullable=False)
    claims_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    signature: Mapped[str] = mapped_column(Text, nullable=False)
    document: Mapped[dict] = mapped_column(JSONB, nullable=False)  # the signed VC
    status_ref: Mapped[str | None] = mapped_column(String)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ledger_seq: Mapped[int | None] = mapped_column(BigInteger)
    assurance: Mapped[str | None] = mapped_column(String)  # domain.project.Assurance
    confirmed_by_kind: Mapped[str | None] = mapped_column(String)  # PosterKind of the confirming poster
    created_at: Mapped[datetime] = _now()
    __table_args__ = (CheckConstraint(f"assurance IS NULL OR {_in('assurance', Assurance)}", name="assurance"),)


class ModelCardRow(Base):
    __tablename__ = "model_cards"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    task: Mapped[str] = mapped_column(String, nullable=False)
    body: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    approver: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = _now()
    __table_args__ = (CheckConstraint("status IN ('shadow', 'live', 'rejected')", name="status"),)


# --- agent runs, traces, job queue ------------------------------------------------------


class AgentRun(Base):
    __tablename__ = "agent_runs"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    person_id: Mapped[str] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"), nullable=False)
    mandate_version: Mapped[int | None] = mapped_column(Integer)
    started_at: Mapped[datetime] = _now()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    digest: Mapped[dict | None] = mapped_column(JSONB)  # {applied, needs_approval, skipped:[{opp, reason}]}


class AgentStep(Base):
    """X-ray rows: plan, tool call, policy check, output. Mirrors the OTel spans."""

    __tablename__ = "agent_steps"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    detail: Mapped[dict | None] = mapped_column(JSONB)
    tokens_in: Mapped[int | None] = mapped_column(Integer)
    tokens_out: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    cost_inr: Mapped[float | None] = mapped_column(Float)
    ts: Mapped[datetime] = _now()
    __table_args__ = (
        CheckConstraint("kind IN ('plan', 'tool', 'policy', 'llm', 'output')", name="kind"),
        UniqueConstraint("run_id", "seq", name="uq_agent_steps_run_seq"),
    )


class Job(Base):
    """Postgres job queue: workers take rows with SELECT ... FOR UPDATE SKIP LOCKED."""

    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String, nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, server_default="{}", nullable=False)
    status: Mapped[str] = mapped_column(String, server_default="queued", nullable=False)
    run_after: Mapped[datetime] = _now()
    attempts: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _now()
    __table_args__ = (
        CheckConstraint("status IN ('queued', 'running', 'done', 'failed')", name="status"),
        Index("ix_jobs_ready", "status", "run_after", postgresql_where="status = 'queued'"),
    )
