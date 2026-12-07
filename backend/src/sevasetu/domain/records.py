from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel


class Event(BaseModel):
    id: str
    ts: datetime
    actor: str
    kind: str
    subject_id: str
    position: int | None = None
    propensity: float | None = None
    policy_version: str | None = None
    model_version: str | None = None
    payload_hash: str | None = None


class LedgerKind(StrEnum):
    contribution = "contribution"
    credential = "credential"
    consent = "consent"
    decision = "decision"


class LedgerEntry(BaseModel):
    """Holds hashes/commitments only — personal data stays off-chain (crypto-shredding)."""

    seq: int
    prev_hash: str
    entry_hash: str
    kind: LedgerKind
    commitment: str
    ts: datetime


class Credential(BaseModel):
    id: str
    subject_did: str
    issuer: str
    type: str
    claims_hash: str
    signature: str  # ed25519, base64url
    status_ref: str | None = None


class ModelCard(BaseModel):
    id: str
    task: str
    train_window: str
    metrics: dict[str, float]
    ope: dict[str, float] = {}
    fairness: dict[str, float] = {}
    status: str  # shadow | live | rejected
    approver: str | None = None
