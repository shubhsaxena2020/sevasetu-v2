"""Projects (concept v3, docs/CONCEPT-PROJECTS.md): pay, poster kinds, cause areas, schedule and the
volunteer's interests, availability and travel radius. One listing type: OppType.project."""

from enum import StrEnum

from pydantic import BaseModel, Field


class PayKind(StrEnum):
    unpaid = "unpaid"  # volunteer
    stipend = "stipend"  # honorarium
    paid = "paid"  # fixed amount for the project


class PosterKind(StrEnum):
    government = "government"
    ngo = "ngo"
    institution = "institution"
    company = "company"
    individual = "individual"


class CauseArea(StrEnum):
    education = "education"
    environment = "environment"
    health = "health"
    animal_welfare = "animal_welfare"
    disaster_relief = "disaster_relief"
    digital_inclusion = "digital_inclusion"
    community = "community"
    arts_culture = "arts_culture"
    sports = "sports"


class Mode(StrEnum):
    onsite = "onsite"
    remote = "remote"
    hybrid = "hybrid"


class Days(StrEnum):
    weekdays = "weekdays"
    weekends = "weekends"
    any = "any"


class TravelRadius(StrEnum):
    district = "district"
    state = "state"
    remote_only = "remote_only"


class PayPref(StrEnum):
    unpaid_only = "unpaid_only"
    stipend_ok = "stipend_ok"
    paid_only = "paid_only"
    any = "any"


class Assurance(StrEnum):
    """How much a credential is worth, from who confirmed it."""

    verified_poster = "verified_poster"  # strong evidence
    unverified_poster = "unverified_poster"  # counts like a document


class Availability(BaseModel):
    hours_per_week: float = Field(4, ge=0, le=60)
    days: Days = Days.any
    dates: list[str] = []  # optional ISO dates the person is free


BADGE = {
    (PosterKind.government, True): "Verified government body",
    (PosterKind.ngo, True): "Verified NGO",
    (PosterKind.institution, True): "Verified institution",
    (PosterKind.company, True): "Verified company",
}


def badge(kind: str, verified: bool) -> str:
    if kind == PosterKind.individual:
        return "Individual (not verified)"
    return BADGE.get((PosterKind(kind), verified), f"{PosterKind(kind).value.capitalize()} (not verified)")


def assurance(kind: str, verified: bool) -> Assurance:
    return Assurance.verified_poster if verified and kind != PosterKind.individual else Assurance.unverified_poster
