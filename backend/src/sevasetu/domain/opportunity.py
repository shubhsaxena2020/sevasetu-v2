from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field, model_validator


class OppType(StrEnum):
    volunteering = "volunteering"
    hackathon = "hackathon"
    competition = "competition"
    learning = "learning"
    freelance = "freelance"
    internship = "internship"
    job = "job"


class Lane(StrEnum):
    native = "native"  # posted on our platform; auto-apply allowed
    licensed = "licensed"  # licensed feed; badge + deep link only
    community = "community"  # deep link only, never scraped


class ApplyMode(StrEnum):
    native = "native"
    external = "external"


class CompKind(StrEnum):
    stipend = "stipend"
    salary = "salary"
    prize = "prize"
    fee = "fee"
    unpaid = "unpaid"


class Source(BaseModel):
    id: str
    url: str | None = None
    terms_ref: str | None = None
    retrieved_at: datetime | None = None


class Org(BaseModel):
    id: str
    name: str
    verified: bool = False
    trust_tier: int = Field(0, ge=0, le=3)
    kind: str = "ngo"  # domain.project.OrgKind


class Location(BaseModel):
    city: str | None = None
    district: str | None = None
    state: str | None = None
    remote: bool = False


class Schedule(BaseModel):
    start: datetime | None = None
    end: datetime | None = None
    hours_per_week: float | None = Field(None, ge=0)


class Comp(BaseModel):
    kind: CompKind = CompKind.unpaid
    min: float | None = Field(None, ge=0)
    max: float | None = Field(None, ge=0)
    currency: str = "INR"
    period: str | None = None  # month | hour | one_time


class Apply(BaseModel):
    mode: ApplyMode
    url: str | None = None
    form_schema: dict | None = None


class TeamSpec(BaseModel):
    min: int = Field(1, ge=1)
    max: int = Field(1, ge=1)
    roles: list[str] = []


class Trust(BaseModel):
    score: float = Field(1.0, ge=0, le=1)
    reasons: list[str] = []


class Opportunity(BaseModel):
    id: str
    type: OppType
    lane: Lane
    source: Source
    title: str
    org: Org
    description_md: str = ""
    skills: list[str] = []
    location: Location = Location()
    schedule: Schedule = Schedule()
    min_age: int = 15  # the poster's own eligibility rule (15 or 18)
    hazardous: bool = False  # Child & Adolescent Labour Act: hazardous work is always 18+
    comp: Comp = Comp()
    posted_at: datetime | None = None
    valid_through: datetime | None = None
    last_seen_at: datetime | None = None
    apply: Apply
    rubric_id: str | None = None
    team: TeamSpec | None = None
    dedup_cluster_id: str | None = None
    trust: Trust = Trust()
    # volunteer projects (domain.project): the window is posted_at .. valid_through
    window_status: str = "open"
    requirements: dict = {}
    slots: int | None = None

    @model_validator(mode="after")
    def _rules(self) -> "Opportunity":
        if self.min_age not in (15, 18):
            raise ValueError("min_age must be 15 or 18")
        if self.hazardous and self.min_age != 18:
            raise ValueError("hazardous work is 18+ only")
        if self.lane != Lane.native and self.apply.mode == ApplyMode.native:
            raise ValueError("only native-lane postings can take native applications")
        return self
