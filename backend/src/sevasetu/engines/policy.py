"""Career Agent policy engine + Application Budget.

Plain code that the LLM cannot override. Every candidate gets exactly one decision:
apply, needs_approval, ready_pack (external posting: the human submits) or skip(reason).
"""

import math
import random
import re
from dataclasses import dataclass, field
from datetime import date, datetime

from sevasetu.domain.eligibility import can_apply
from sevasetu.domain.opportunity import Lane, Opportunity
from sevasetu.domain.people import Consent, Mandate, Person

POLICY_VERSION = "policy-2"
MIN_TRUST = 0.5


@dataclass
class Candidate:
    opp: Opportunity
    fit: float  # 0-1 from the matcher
    p_response: float  # 0-1 predicted chance of a response
    value: float = 1.0  # user's value for this kind of outcome
    cost: float = 0.1  # effort/attention cost of one application
    duplicate: bool = False  # already applied in this dedup cluster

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
    action: str  # apply | needs_approval | ready_pack | skip
    reason: str
    ev: float = 0.0
    propensity: float | None = None  # logged for off-policy evaluation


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
    if mandate.types and o.type.value not in mandate.types:
        return skip("type_not_in_mandate")
    if o.org.id in mandate.excluded_orgs:
        return skip("org_excluded")
    if "prompt_injection" in o.trust.reasons:
        return skip("posting_injection")
    if o.trust.score < MIN_TRUST:
        return skip(f"low_trust_{o.trust.score:.2f}")
    if o.window_status != "open" or (o.valid_through and o.valid_through <= now):
        return skip("window_closed")
    if c.duplicate:
        return skip("duplicate")
    if c.fit < mandate.min_fit:
        return skip(f"fit_{c.fit:.2f}_below_{mandate.min_fit:.2f}")
    if mandate.comp_floor is not None and o.comp.min is not None and o.comp.min < mandate.comp_floor:
        return skip("pay_below_floor")
    if mandate.locations and not o.location.remote:
        places = {p.lower() for p in mandate.locations}
        if not {(o.location.city or "").lower(), (o.location.district or "").lower()} & places:
            return skip("location_not_in_mandate")
    if o.lane is not Lane.native:
        return Decision(o.id, "ready_pack", "external_posting_human_submits", c.ev)
    if counters.today >= mandate.cap_daily:
        return skip("cap_daily_reached")
    if counters.week >= mandate.cap_weekly:
        return skip("cap_weekly_reached")
    if counters.per_org.get(o.org.id, 0) >= mandate.cap_per_org:
        return skip("cap_per_org_reached")
    if mandate.approval_above is not None and c.ev > mandate.approval_above:
        return Decision(o.id, "needs_approval", "high_stakes_needs_click", c.ev)
    return Decision(o.id, "apply", "ok", c.ev)


def _features(c: Candidate) -> set[str]:
    o = c.opp
    return {f"type:{o.type.value}", f"org:{o.org.id}"} | {f"skill:{s.lower()}" for s in o.skills[:5]}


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
    """One agent pass. Returns the digest: applied, needs approval, ready packs and every skip."""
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
        if decisions[c.opp.id].action not in ("apply", "needs_approval"):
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
    by = lambda a: [d for d in decisions.values() if d.action == a]  # noqa: E731
    return {
        "policy_version": POLICY_VERSION,
        "applied": by("apply"),
        "needs_approval": by("needs_approval"),
        "ready_pack": by("ready_pack"),
        "skipped": by("skip"),
    }
