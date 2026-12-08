"""A person's own profile: facts, mandate, consent status. People only ever see their own."""

import uuid
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from sevasetu import clock
from sevasetu.db import models as m
from sevasetu.domain.eligibility import age_on, tier
from sevasetu.domain.people import FactKind, Mandate
from sevasetu.domain.project import Availability, CauseArea, Days, PayPref, TravelRadius
from sevasetu.engines import vault
from sevasetu.engines.guard import scan_text

from .. import convert
from ..deps import DB, Caller, log_event, need

router = APIRouter(prefix="/me", tags=["profile"])


def _me(db, caller) -> m.Person:
    need(caller, "person")
    p = db.get(m.Person, caller.sub)
    if p is None:
        raise HTTPException(404, "no profile")
    return p


def profile_view(p: m.Person) -> dict:
    av = Availability.model_validate(p.availability or {})
    return {"district": p.district, "state": p.state, "interests": list(p.interests or []),
            "availability": {"hours_per_week": av.hours_per_week, "days": av.days.value, "dates": av.dates},
            "travel_radius": p.travel_radius or "district"}


def _me_view(db, p: m.Person) -> dict:
    facts = db.scalars(select(m.Fact).where(m.Fact.person_id == p.id).order_by(m.Fact.id)).all()
    cons = convert.active_consent(db, p)
    t = tier(convert.person(p), clock.today())
    mandate = convert.latest_mandate(db, p.id)
    linked = set(db.scalars(select(m.CredentialRow.id).where(m.CredentialRow.person_id == p.id)).all())
    return {
        "id": p.id, "age": age_on(p.dob, clock.today()), "tier": t.value if t else None, "district": p.district,
        "consent": {"id": cons.id, "status": cons.status.value} if cons else None,
        "can_apply": t is not None and (t.value == "adult" or (cons is not None and cons.status.value == "approved")),
        "facts": [{"id": f.id, "kind": f.kind, "value": f.value, "source": f.source, "evidence_ref": f.evidence_ref,
                   "confidence": f.confidence} for f in facts],
        "credentials": sorted(linked),
        "mandate": mandate.model_dump(mode="json") if mandate else None,
        "profile": profile_view(p),
    }


@router.get("")
def me(db: DB, caller: Caller) -> dict:
    return _me_view(db, _me(db, caller))


class AvailabilityIn(BaseModel):
    hours_per_week: float | None = Field(None, ge=0, le=60)
    days: Days | None = None
    dates: list[date] | None = None


class ProfileIn(BaseModel):
    """Partial update: only the fields you send change."""

    district: str | None = Field(None, max_length=120)
    state: str | None = Field(None, max_length=120)
    interests: list[CauseArea] | None = None
    availability: AvailabilityIn | None = None
    travel_radius: TravelRadius | None = None


@router.put("/profile")
def put_profile(body: ProfileIn, db: DB, caller: Caller) -> dict:
    """What matching uses besides skills (which come from facts). Returns the same body as GET /me."""
    p = _me(db, caller)
    sent = body.model_fields_set
    if "district" in sent:
        p.district = (body.district or "").strip() or None
    if "state" in sent:
        p.state = (body.state or "").strip() or None
    if "interests" in sent and body.interests is not None:
        p.interests = list(dict.fromkeys(i.value for i in body.interests))
    if "travel_radius" in sent and body.travel_radius is not None:
        p.travel_radius = body.travel_radius.value
    if "availability" in sent and body.availability is not None:
        merged = Availability.model_validate(p.availability or {}).model_dump(mode="json")
        for k in body.availability.model_fields_set:
            v = getattr(body.availability, k)
            if v is not None:
                merged[k] = [d.isoformat() for d in v] if k == "dates" else (v.value if k == "days" else v)
        p.availability = Availability.model_validate(merged).model_dump(mode="json")
    log_event(db, "applicant", "profile.updated", p.id, p, {"fields": sorted(sent)})
    db.commit()
    db.refresh(p)
    return _me_view(db, p)


class FactIn(BaseModel):
    kind: FactKind
    value: Annotated[str, Field(min_length=1, max_length=500)]


@router.post("/facts", status_code=201)
def add_fact(body: FactIn, db: DB, caller: Caller) -> dict:
    """Self-claims only. Verified facts come from credentials; document facts from parsed files.
    Text carrying instructions for our agents is refused (and logged), never stored."""
    p = _me(db, caller)
    rep = scan_text(body.value, source="fact")
    if rep.hostile:
        log_event(db, "applicant", "guard.refused_fact", p.id, p, {"flags": rep.hostile_flags})
        db.commit()
        raise HTTPException(422, {"error": "instructions_not_allowed", "flags": rep.hostile_flags})
    f = m.Fact(id=f"f-{p.id}-{uuid.uuid4().hex[:8]}", person_id=p.id, kind=body.kind.value,
               value=rep.visible_text.strip(), source="self_claim", confidence=0.6)
    db.add(f)
    log_event(db, "applicant", "profile.fact_added", f.id, p)
    db.commit()
    return {"id": f.id, "kind": f.kind, "value": f.value, "source": f.source}


class MandateIn(BaseModel):
    causes: list[CauseArea] = []  # empty = any cause
    pay_pref: PayPref = PayPref.any
    min_fit: float = Field(0.7, ge=0, le=1)  # minimum match, as a fraction of 100
    cap_daily: int = Field(3, ge=0, le=20)
    cap_weekly: int = Field(10, ge=0, le=60)
    cap_per_org: int = Field(1, ge=0, le=5)  # per poster
    locations: list[str] = []
    excluded_orgs: list[str] = []
    approval_above: float | None = None
    expires_at: datetime


@router.put("/mandate")
def set_mandate(body: MandateIn, db: DB, caller: Caller) -> dict:
    """Each change is a new version; applications record the version they ran under."""
    p = _me(db, caller)
    if body.expires_at <= clock.now():
        raise HTTPException(422, "expires_at must be in the future")
    v = (db.scalar(select(func.max(m.Mandate.version)).where(m.Mandate.person_id == p.id)) or 0) + 1
    md = Mandate(person_id=p.id, version=v, **body.model_dump(mode="json"))
    db.add(m.Mandate(person_id=p.id, version=v, expires_at=md.expires_at, body=md.model_dump(mode="json")))
    log_event(db, "applicant", "mandate.set", f"{p.id}#{v}", p, {"version": v})
    db.commit()
    return md.model_dump(mode="json")


# --- identity vault: name and contact, encrypted per person, erasable by destroying the key ---------


class IdentityIn(BaseModel):
    name: str | None = Field(None, max_length=120)
    email: str | None = Field(None, max_length=200)
    phone: str | None = Field(None, max_length=20)
    college: str | None = Field(None, max_length=200)


@router.get("/identity")
def get_identity(db: DB, caller: Caller) -> dict:
    p = _me(db, caller)
    if vault.shredded(db, p.id):
        return {"erased": True, "fields": {}}
    return {"erased": False, "fields": vault.read(db, p.id)}


@router.put("/identity")
def put_identity(body: IdentityIn, db: DB, caller: Caller) -> dict:
    p = _me(db, caller)
    try:
        on_file = vault.put(db, p.id, body.model_dump())
    except ValueError as e:
        raise HTTPException(409, {"error": "erased", "message": "this account's personal data was erased"}) from e
    log_event(db, "applicant", "identity.updated", p.id, p, {"fields": on_file})  # field names only, never values
    db.commit()
    return {"on_file": on_file}


class EraseIn(BaseModel):
    confirm: str


@router.post("/erase")
def erase(body: EraseIn, db: DB, caller: Caller) -> dict:
    """Crypto-shredding: destroy this person's data key. Their name and contact become unreadable for good.
    Ledger entries hold only hashes, so the chain stays valid and reveals nothing."""
    p = _me(db, caller)
    if body.confirm != "ERASE":
        raise HTTPException(422, "type ERASE to confirm")
    vault.shred(db, p.id)
    log_event(db, "applicant", "identity.erased", p.id, p)
    db.commit()
    return {"erased": True, "at": clock.now()}
