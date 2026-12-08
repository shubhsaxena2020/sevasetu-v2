from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from .project import CauseArea, PayPref


class Tier(StrEnum):
    teen = "teen"  # 15-17
    adult = "adult"  # 18+


class FactKind(StrEnum):
    skill = "skill"
    experience = "experience"
    education = "education"
    project = "project"
    credential = "credential"
    hours = "hours"


class FactSource(StrEnum):
    verified_credential = "verified_credential"
    document = "document"
    self_claim = "self_claim"


class Person(BaseModel):
    id: str
    dob: date
    guardian_consent_id: str | None = None  # required (approved) for teens before applying
    prefs_vector: list[float] = []
    identity_vault_ref: str | None = None  # name, photo, etc. live outside the profile


class Fact(BaseModel):
    id: str
    person_id: str
    kind: FactKind
    value: str
    source: FactSource
    evidence_ref: str | None = None
    confidence: float = Field(1.0, ge=0, le=1)


class Mandate(BaseModel):
    person_id: str
    types: list[str] = []  # legacy (pre-v3 listing types): still read from old bodies, ignored for projects
    causes: list[CauseArea] = []  # cause areas the agent may pick; empty = any
    pay_pref: PayPref = PayPref.any
    min_fit: float = Field(0.7, ge=0, le=1)  # minimum match, as a fraction of 100
    cap_daily: int = Field(3, ge=0)
    cap_weekly: int = Field(10, ge=0)
    cap_per_org: int = Field(1, ge=0)  # per poster
    comp_floor: float | None = None  # legacy: read from old bodies, no longer used
    locations: list[str] = []
    excluded_orgs: list[str] = []
    approval_above: float | None = None  # EV above this needs the user's click
    expires_at: datetime
    version: int = 1


class ConsentStatus(StrEnum):
    pending = "pending"
    approved = "approved"
    declined = "declined"
    withdrawn = "withdrawn"


class AadhaarCheck(BaseModel):
    """Result of verifying an Aadhaar Secure QR / offline e-KYC.

    Never holds the full 12-digit number: masked last 4 + DOB + verification result only.
    """

    masked_number: str = Field(pattern=r"^XXXX-XXXX-\d{4}$")
    dob: date
    signature_valid: bool
    test_data: bool = True  # demo uses mock-signed QR data; must be labelled
    payload_hash: str


class ConsentEvidence(BaseModel):
    parent_email: str
    ip: str
    user_agent: str
    consent_text_version: str
    consent_text_hash: str
    link_token_id: str
    decided_at: datetime


class Consent(BaseModel):
    id: str
    teen_id: str
    status: ConsentStatus = ConsentStatus.pending
    requested_at: datetime
    parent_check: AadhaarCheck | None = None
    teen_check: AadhaarCheck | None = None
    evidence: ConsentEvidence | None = None
    ledger_seq: int | None = None
    withdrawn_at: datetime | None = None
