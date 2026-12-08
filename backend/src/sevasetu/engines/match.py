"""Project matching (UC16: skills, interests, location, availability). Pure: no I/O, no clock.

Score 0-100 = skills 40 + interests 20 + availability 20 + location 20. Hard rules (no schedule
overlap, hours far above what the person has, onsite outside the travel radius, remote-only person
and onsite project) do not change the parts; they set `skip_reason`, and callers skip the project.
Every match carries one plain-English sentence saying why.
"""

import re
from typing import Any

from pydantic import BaseModel

SKILLS_MAX, INTERESTS_MAX, AVAIL_MAX, LOCATION_MAX = 40, 20, 20, 20
NO_SKILLS_REQUIRED = 30  # an open-to-anyone project: most of the skills points, not all
HOURS_HARD_FACTOR = 2.0  # needs more than twice the hours the person has: hard skip
_DAYS_WORD = {"weekdays": "weekdays", "weekends": "weekends", "any": "any day"}


class MatchParts(BaseModel):
    skills: int
    interests: int
    availability: int
    location: int


class Match(BaseModel):
    score: int
    parts: MatchParts
    reason: str
    skip_reason: str | None = None


def _has_word(text: str, skill: str) -> bool:
    return re.search(rf"(?<![\w]){re.escape(skill)}(?![\w])", text) is not None


def person_skill_set(fact_values: list[str], required: list[str]) -> set[str]:
    """Which of the project's required skills the person's skill-bearing facts mention (lower case).
    Whole-word match, so 'Java' is not found inside 'JavaScript'."""
    blob = " \n".join(v.lower() for v in fact_values)
    return {s.lower() for s in required if _has_word(blob, s.lower())}


def _get(o: Any, name: str, default=None):
    if isinstance(o, dict):
        return o.get(name, default)
    return getattr(o, name, default)


def _num(x) -> float | None:
    try:
        return float(x) if x is not None else None
    except (TypeError, ValueError):
        return None


def _list_phrase(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def score(person_skills: set[str], interests: list[str], availability: dict, district: str | None,
          state: str | None, travel_radius: str, opp: Any) -> Match:
    """`opp` needs: skills, cause_area, mode, district, state, schedule {hours_per_week, days}.
    `person_skills` is lower case (see person_skill_set)."""
    have = {s.lower() for s in person_skills}
    required = list(_get(opp, "skills") or [])
    cause = _get(opp, "cause_area")
    mode = _get(opp, "mode") or "onsite"
    sched = _get(opp, "schedule") or {}
    o_district, o_state = _get(opp, "district"), _get(opp, "state")
    skip: str | None = None

    # skills (40)
    matched = [s for s in required if s.lower() in have]
    if required:
        p_skills = round(SKILLS_MAX * len(matched) / len(required))
    else:
        p_skills = NO_SKILLS_REQUIRED

    # interests (20)
    cause_label = cause.replace("_", " ") if cause else None
    if cause and cause in interests:
        p_int = INTERESTS_MAX
    elif not interests or not cause:
        p_int = INTERESTS_MAX // 2
    else:
        p_int = 0

    # availability (20): days 10 + hours 10; the hard rules live here too
    p_days_label = None
    need_days = sched.get("days") or "any"
    have_days = (availability or {}).get("days") or "any"
    days_ok = need_days == "any" or have_days == "any" or need_days == have_days
    p_days = 10 if days_ok else 0
    if not days_ok:
        skip = f"Schedule does not overlap: the project is on {_DAYS_WORD.get(need_days, need_days)}, you are free on {_DAYS_WORD.get(have_days, have_days)}"
    else:
        p_days_label = {"weekdays": "weekdays fit your availability", "weekends": "weekends fit your availability",
                        "any": "the schedule is flexible"}.get(need_days, "the schedule fits")
    need_h = _num(sched.get("hours_per_week"))
    have_h = _num((availability or {}).get("hours_per_week"))
    if need_h is None or have_h is None or need_h <= have_h:
        p_hours = 10
    else:
        p_hours = round(10 * have_h / need_h) if need_h > 0 else 10
        if skip is None and need_h > HOURS_HARD_FACTOR * have_h:
            skip = f"Needs about {need_h:g} hours a week; you have {have_h:g}"

    # location (20)
    if mode in ("remote", "hybrid"):
        p_loc = LOCATION_MAX
        loc_label = "can be done remotely" if mode == "remote" else (
            f"hybrid, partly in {o_district}" if o_district else "hybrid")
    else:
        same_district = bool(o_district and district and o_district.lower() == district.lower())
        same_state = bool(o_state and state and o_state.lower() == state.lower()) or (
            same_district and not (o_state and state))
        if travel_radius == "remote_only":
            p_loc, loc_label = 0, None
            skip = skip or "You only take remote projects and this one is on site"
        elif same_district:
            p_loc, loc_label = LOCATION_MAX, f"in {o_district}, your district"
        elif travel_radius == "state" and (same_state or not (o_state and state)):
            p_loc = LOCATION_MAX // 2
            loc_label = f"in {o_district or o_state}, in your state"
        elif not (o_district and district):
            p_loc, loc_label = LOCATION_MAX // 2, None  # place unknown on one side: neutral, not a skip
        else:
            p_loc, loc_label = 0, None
            skip = skip or f"Outside your travel radius: it is in {o_district}, you travel within your {travel_radius}"

    total = p_skills + p_int + p_days + p_hours + p_loc
    parts = MatchParts(skills=p_skills, interests=p_int, availability=p_days + p_hours, location=p_loc)

    # one plain sentence
    bits = []
    lead = []
    if matched:
        lead.append(f"your {_list_phrase(matched[:2])} skill" + ("s" if len(matched[:2]) > 1 else ""))
    if cause and cause in interests:
        lead.append(f"your interest in {cause_label}")
    if lead:
        bits.append("Matches " + " and ".join(lead))
    elif not required:
        bits.append("Open to beginners: no skill is required")
    else:
        bits.append("Not a close skills match yet")
    if skip:
        bits.append(skip[0].lower() + skip[1:])
    else:
        if p_days_label:
            bits.append(p_days_label)
        if loc_label:
            bits.append(loc_label)
    reason = "; ".join(bits)
    reason = reason[0].upper() + reason[1:] + "."
    return Match(score=total, parts=parts, reason=reason, skip_reason=skip)
