"""Volunteer projects (the UC16 pivot): who posts, what they need, and the application window.

A project is an Opportunity of type volunteering posted natively by an organisation. Its window is
posted_at .. valid_through (default 24 h). While the window is open volunteers (or their Career
Agent) can apply; once it closes nobody can, unfinished drafts are skipped, and screening runs.
"""

from datetime import datetime, timedelta
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator

DEFAULT_WINDOW = timedelta(hours=24)


class OrgKind(StrEnum):
    government = "government"  # ministry, department, district administration, municipal body
    psu = "psu"  # public-sector undertaking
    educational = "educational"  # school, college, university, NSS / NCC unit
    ngo = "ngo"  # registered NGO / trust / society
    csr = "csr"  # a company's CSR programme
    private = "private"  # any other private institution


class WindowStatus(StrEnum):
    open = "open"  # taking applications
    closed = "closed"  # window over, screening not run yet
    ranked = "ranked"  # screened; the organisation is choosing
    filled = "filled"  # every slot hired; the rest were closed (coach opens for them)


LEVELS = {1: "beginner", 2: "working", 3: "strong", 4: "expert"}


class SkillNeed(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    level: int = Field(2, ge=1, le=4)
    must: bool = False  # a must-have: missing it is shown as a gap, never hidden

    @field_validator("name")
    @classmethod
    def _clean(cls, v: str) -> str:
        return v.strip()


class Requirements(BaseModel):
    """What the organisation is screening for. Never age, gender, college, religion or caste."""

    skills: list[SkillNeed] = Field(default_factory=list, max_length=20)
    min_hours: float = Field(0, ge=0)  # prior volunteering / work hours
    languages: list[str] = Field(default_factory=list, max_length=10)
    keywords: list[str] = Field(default_factory=list, max_length=30)  # extracted or typed
    district: str | None = None  # where the work happens; None + remote = anywhere
    state: str | None = None


def window_open(status: str | None, closes_at: datetime | None, now: datetime) -> bool:
    if status not in (None, WindowStatus.open, WindowStatus.open.value):
        return False
    return closes_at is None or now < closes_at
