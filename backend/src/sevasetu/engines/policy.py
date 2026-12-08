"""Career Agent policy engine + Application Budget.

Plain code that the LLM cannot override. Every candidate gets exactly one decision:
  apply               unpaid project from a verified poster, adult, within caps (the only auto-apply)
  interview_suggested stipend/paid project from a verified poster: the volunteer runs the application interview
  needs_approval      anything from an unverified poster (or above the mandate's approval limit)
  teen_suggested      every project for a teen: suggestion only, the teen presses Apply (parent approves paid ones)
  skip(reason)        always with the first rule that failed
"""

import math
import random
import re
from dataclasses import dataclass, field
from datetime import date, datetime

from sevasetu.domain.eligibility import can_apply
from sevasetu.domain.eligibility import tier
from sevasetu.domain.opportunity import Lane, Opportunity
from sevasetu.domain.people import Consent, Mandate, Person, Tier
from sevasetu.domain.project import PayKind, PayPref, PosterKind
from sevasetu.engines.match import Match

POLICY_VERSION = "policy-3"
MIN_TRUST = 0.5


@dataclass
class Candidate:
    opp: Opportunity
    fit: float  # 0-1 from the matcher
    p_response: float  # 0-1 predicted chance of a response
    value: float = 1.0  # user's value for this kind of outcome
    cost: float = 0.1  # effort/attention cost of one application
    duplicate: bool = False  # already applied in this dedup cluster
    pay_kind: str = "unpaid"  # PayKind
    poster_kind: str = "ngo"  # PosterKind
    poster_verified: bool | None = None  # None: take it from opp.org.verified
    cause_area: str | None = None
    match: Match | None = None  # fit is match.score / 100 when the Career Agent sets it

    @property
    def verified(self) -> bool:
        v = self.opp.org.verified if self.poster_verified is None else self.poster_verified
        return bool(v) and self.poster_kind != PosterKind.individual

    @property
    def ev(self) -> float:
        return self.p_response * self.value - self.cost


@dataclass
class Counters:
    today: int = 0
    week: int = 0
    per_org: dict[str, int] = field(default_factory=dict)


@dataclass
class Decision:
    opp_id: str
    action: str  # apply | needs_approval | interview_suggested | teen_suggested | skip
    reason: str
    ev: float = 0.0
    propensity: float | None = None  # logged for off-policy evaluation
    approval_reason: str | None = None  # shown to the volunteer: why the agent asks first


APPROVAL_ACTIONS = ("needs_approval", "interview_suggested", "teen_suggested")


def pay_allowed(pref: PayPref, pay_kind: str) -> bool:
    """unpaid_only: unpaid. stipend_ok: unpaid or stipend. paid_only: money (stipend or paid). any: all."""
    if pref == PayPref.unpaid_only:
        return pay_kind == PayKind.unpaid
    if pref == PayPref.stipend_ok:
        return pay_kind in (PayKind.unpaid, PayKind.stipend)
    if pref == PayPref.paid_only:
        return pay_kind in (PayKind.stipend, PayKind.paid)
    return True


def check(
    person: Person,
    consent: Consent | None,
    mandate: Mandate,
    c: Candidate,
    counters: Counters,
    today: date,
    now: datetime,
) -> Decision:
    """Hard rules, in a fixed order, so the skip reason is always the first rule that failed."""
    o = c.opp

    def skip(reason: str) -> Decision:
        return Decision(o.id, "skip", reason, c.ev)

    if mandate.expires_at <= now:
        return skip("mandate_expired")
    ok, why = can_apply(person, o, today, consent)
    if not ok:
        return skip(why)
    if o.lane is not Lane.native:
        return skip("external_posting")
    if mandate.causes and c.cause_area not in {x.value for x in mandate.causes}:
        return skip("cause_not_in_mandate")
    if not pay_allowed(mandate.pay_pref, c.pay_kind):
        return skip(f"pay_not_in_mandate_{mandate.pay_pref.value}")
    if o.org.id in mandate.excluded_orgs:
        return skip("org_excluded")
    if "prompt_injection" in o.trust.reasons:
        return skip("posting_injection")
    if o.trust.score < MIN_TRUST:
        return skip(f"low_trust_{o.trust.score:.2f}")
    if o.valid_through and o.valid_through <= now:
        return skip("closed")
    if c.duplicate:
        return skip("duplicate")
    if c.match is not None and c.match.skip_reason:
        return skip(c.match.skip_reason)
    if c.fit < mandate.min_fit:
        return skip(f"fit_{c.fit:.2f}_below_{mandate.min_fit:.2f}")
    if mandate.locations and not o.location.remote and c.match is None:
        places = {p.lower() for p in mandate.locations}
        if not {(o.location.city or "").lower(), (o.location.district or "").lower()} & places:
            return skip("location_not_in_mandate")
    is_teen = tier(person, today) is Tier.teen
    if is_teen:
        if not c.verified:
            return skip("teen_unverified_poster")
        why = ("Your parent approves this project and receives the payment" if c.pay_kind != PayKind.unpaid
               else "Teens apply with their own click")
        return Decision(o.id, "teen_suggested", "teen_clicks_to_apply", c.ev, approval_reason=why)
    if not c.verified:
        return Decision(o.id, "needs_approval", "poster_not_verified", c.ev, approval_reason="Poster not verified")
    if c.pay_kind != PayKind.unpaid:
        return Decision(o.id, "interview_suggested", f"{c.pay_kind}_project_interview", c.ev,
                        approval_reason=f"{c.pay_kind.capitalize()} project")
    if counters.today >= mandate.cap_daily:
        return skip("cap_daily_reached")
    if counters.week >= mandate.cap_weekly:
        return skip("cap_weekly_reached")
    if counters.per_org.get(o.org.id, 0) >= mandate.cap_per_org:
        return skip("cap_per_org_reached")
    if mandate.approval_above is not None and c.ev > mandate.approval_above:
        return Decision(o.id, "needs_approval", "high_stakes_needs_click", c.ev,
                        approval_reason="Above your approval limit")
    return Decision(o.id, "apply", "ok", c.ev)


def _features(c: Candidate) -> set[str]:
    o = c.opp
    return {f"type:{c.cause_area or o.type.value}", f"org:{o.org.id}"} | {f"skill:{s.lower()}" for s in o.skills[:5]}


def select_budget(
    cands: list[Candidate],
    k: int,
    diversity: float = 0.05,
    explore_frac: float = 0.2,
    seed: int = 0,
) -> list[tuple[Candidate, float]]:
    """Pick up to k applications.

    Greedy on f(S) = sum EV + diversity * |features covered|: modular + coverage, so f is
    monotone submodular and greedy is within (1 - 1/e) of optimal. floor(explore_frac * k)
    slots go to uniform-random exploration among the rest, with the propensity returned so
    the learning loop can do IPS/SNIPS/DR later. Greedy picks have propensity 1.
    """
    pool = [c for c in cands if c.ev > 0]
    n_explore = math.floor(explore_frac * k) if len(pool) > k else 0
    n_greedy = k - n_explore
    chosen: list[tuple[Candidate, float]] = []
    covered: set[str] = set()
    rest = list(pool)
    while rest and len(chosen) < n_greedy:
        best = min(rest, key=lambda c: (-(c.ev + diversity * len(_features(c) - covered)), c.opp.id))
        chosen.append((best, 1.0))
        covered |= _features(best)
        rest.remove(best)
    rng = random.Random(seed)
    for _ in range(n_explore):
        if not rest:
            break
        pick = rng.choice(sorted(rest, key=lambda c: c.opp.id))
        chosen.append((pick, 1.0 / len(rest)))
        rest.remove(pick)
    return chosen


def run(
    person: Person,
    consent: Consent | None,
    mandate: Mandate,
    cands: list[Candidate],
    counters: Counters,
    today: date,
    now: datetime,
    seed: int = 0,
) -> dict:
    """One agent pass. Returns the digest: applied, needs approval, interview suggested, teen suggested and every skip."""
    passed: list[Candidate] = []
    decisions: dict[str, Decision] = {}
    for c in cands:
        d = check(person, consent, mandate, c, counters, today, now)
        decisions[c.opp.id] = d
        if d.action == "apply":
            passed.append(c)
    # near-duplicate postings (same title once a trailing " #<n>" is dropped): keep only the best one
    seen: set[str] = set()
    for c in sorted(cands, key=lambda c: (-c.ev, c.opp.id)):
        if decisions[c.opp.id].action == "skip":
            continue
        key = re.sub(r"\s*#\d+\s*$", "", c.opp.title).strip().lower()
        if key in seen:
            decisions[c.opp.id] = Decision(c.opp.id, "skip", "similar_to_one_already_chosen", c.ev)
        seen.add(key)
    passed = [c for c in passed if decisions[c.opp.id].action == "apply"]
    # per-org caps inside one run: keep only the best-EV candidates each org still has room for
    left: dict[str, int] = {}
    eligible = []
    for c in sorted(passed, key=lambda c: (-c.ev, c.opp.id)):
        org = c.opp.org.id
        left.setdefault(org, mandate.cap_per_org - counters.per_org.get(org, 0))
        if left[org] > 0:
            left[org] -= 1
            eligible.append(c)
        else:
            decisions[c.opp.id] = Decision(c.opp.id, "skip", "cap_per_org_reached", c.ev)
    room = max(0, min(mandate.cap_daily - counters.today, mandate.cap_weekly - counters.week))
    picked = select_budget(eligible, room, seed=seed)
    picked_ids = set()
    for c, prop in picked:
        counters.per_org[c.opp.org.id] = counters.per_org.get(c.opp.org.id, 0) + 1
        counters.today += 1
        counters.week += 1
        decisions[c.opp.id].propensity = prop
        picked_ids.add(c.opp.id)
    for c in passed:
        if c.opp.id not in picked_ids and decisions[c.opp.id].action == "apply":
            decisions[c.opp.id] = Decision(c.opp.id, "skip", "budget_lower_value", c.ev)
    # suggestions for the human to act on are not auto-applications, so the daily and per-poster caps do not apply;
    # a week's worth at most, best first, so the digest stays readable
    shown = 0
    for c in sorted(cands, key=lambda c: (-c.ev, c.opp.id)):
        if decisions[c.opp.id].action not in APPROVAL_ACTIONS:
            continue
        if shown >= max(mandate.cap_weekly, 1):
            decisions[c.opp.id] = Decision(c.opp.id, "skip", "budget_lower_value", c.ev)
        else:
            shown += 1
    by = lambda a: [d for d in decisions.values() if d.action == a]  # noqa: E731
    return {
        "policy_version": POLICY_VERSION,
        "applied": by("apply"),
        "needs_approval": by("needs_approval"),
        "interview_suggested": by("interview_suggested"),
        "teen_suggested": by("teen_suggested"),
        "skipped": by("skip"),
    }
