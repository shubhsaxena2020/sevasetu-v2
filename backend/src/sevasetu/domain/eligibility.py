"""Who may apply to what. Enforced in the backend/policy engine, never only in the UI."""

from datetime import date

from .opportunity import Opportunity
from .people import Consent, ConsentStatus, Person, Tier


def age_on(dob: date, today: date) -> int:
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def tier(person: Person, today: date) -> Tier | None:
    """None means under 15: not allowed on the platform."""
    age = age_on(person.dob, today)
    if age < 15:
        return None
    return Tier.teen if age < 18 else Tier.adult


def can_apply(
    person: Person, opp: Opportunity, today: date, consent: Consent | None = None
) -> tuple[bool, str]:
    """Return (allowed, reason). The reason is shown to the user and logged on skips."""
    t = tier(person, today)
    if t is None:
        return False, "under_15"
    if age_on(person.dob, today) < opp.min_age:
        return False, f"age_{opp.min_age}_plus"
    if t is Tier.teen:
        if consent is None or consent.teen_id != person.id or consent.status != ConsentStatus.approved:
            return False, "waiting_for_parent"
    return True, "ok"
