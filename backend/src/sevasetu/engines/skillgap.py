"""Skill-gap ROI: which 1-3 skills would unlock the most extra open postings for one person.

A weighted set cover over the skill-to-posting graph. For each open posting the person may apply to
(age rule, their mandate types) we list the must-have skills their facts do not show
(`fit.skill_match` below MATCHED). A posting is *unlocked* once every one of its missing skills is
chosen; postings missing more than MAX_MISSING skills are too far away to count. Greedy: pick the
skill that unlocks the most weighted postings, then the next given the first, up to MAX_SKILLS.
Pure and deterministic; no database, no model.
"""

import statistics
from collections import Counter
from dataclasses import dataclass

from sevasetu.engines.fit import skill_match

MATCHED = 0.5  # skill_match at or above this counts as "the person has it"
MAX_MISSING = 2
MAX_SKILLS = 3
MAX_POSTING_SKILLS = 8  # same cap fit.overlap uses
JUNK = {"other", "others", "na", "n/a", "none", "various", "misc", "general"}  # feed placeholders, not skills
MIN_N = 10  # a median is shown only when it rests on at least this many postings with a stated pay
PAY_CAP = 100_000.0
PAY_UNIT = 20_000.0  # a posting paying 20k/month counts twice as much as an unpaid one


@dataclass(frozen=True)
class Posting:
    id: str
    cluster: str  # the same posting listed on several sites counts once
    type: str
    title: str
    skills: tuple[str, ...]
    min_age: int
    pay: float | None  # normalised INR per month; None when not stated


def weight(p: Posting) -> float:
    return 1.0 + min(p.pay or 0.0, PAY_CAP) / PAY_UNIT


def _key(s: str) -> str:
    return " ".join(s.lower().split())


def _median(vals: list[float]) -> int | None:
    return round(statistics.median(vals)) if vals else None


def analyse(profile: list[str], age: int, types: list[str] | None, postings: list[Posting], *,
            skip_types: frozenset[str] = frozenset({"learning"})) -> dict:
    seen: set[str] = set()
    eligible = reachable = 0
    reachable_pay: list[float] = []
    cands: list[tuple[Posting, frozenset[str]]] = []
    names: dict[str, Counter] = {}
    for p in postings:
        if p.cluster in seen or p.min_age > age or p.type in skip_types or (types and p.type not in types):
            continue
        sk = [s.strip() for s in p.skills if s.strip() and len(s) <= 40 and _key(s) not in JUNK][:MAX_POSTING_SKILLS]
        if not sk:  # nothing to compare against: not a skill gap either way
            continue
        seen.add(p.cluster)
        eligible += 1
        miss = frozenset(_key(s) for s in sk if skill_match(s, profile) < MATCHED)
        for s in sk:
            names.setdefault(_key(s), Counter())[s] += 1
        if not miss:
            reachable += 1
            if p.pay:
                reachable_pay.append(p.pay)
        elif len(miss) <= MAX_MISSING:
            cands.append((p, miss))

    def show(k: str) -> str:
        return sorted(names[k].items(), key=lambda kv: (-kv[1], kv[0]))[0][0]

    chosen: list[str] = []
    unlocked: set[str] = set()
    picks: list[tuple[str, list[Posting]]] = []
    for _ in range(MAX_SKILLS):
        gain: dict[str, list[float]] = {}  # skill -> [weight unlocked by it alone now, partial credit]
        for p, miss in cands:
            if p.id in unlocked:
                continue
            left = miss - set(chosen)
            for s in left:
                g = gain.setdefault(s, [0.0, 0.0])
                if len(left) == 1:
                    g[0] += weight(p)
                g[1] += weight(p) / len(left)
        if not gain:
            break
        best = max(gain, key=lambda s: (gain[s][0], gain[s][1], s))
        chosen.append(best)
        new = [p for p, miss in cands if p.id not in unlocked and miss <= set(chosen)]
        unlocked |= {p.id for p in new}
        picks.append((best, new))

    base_med = _median(reachable_pay) if len(reachable_pay) >= MIN_N else None
    out_skills = []
    for s, new in picks:
        if not new:  # a pick that only set up a later one
            continue
        pay = [p.pay for p in new if p.pay]
        med = _median(pay) if len(pay) >= MIN_N else None
        out_skills.append({
            "skill": show(s), "unlocks": len(new),
            "unlocks_alone": sum(1 for p, miss in cands if miss == {s}),
            "by_type": dict(sorted(Counter(p.type for p in new).items())),
            "pay_n": len(pay), "median_pay_inr_month": med,
            "median_pay_delta_inr_month": (med - base_med) if med is not None and base_med is not None else None,
            "examples": [p.title for p in sorted(new, key=lambda p: (-weight(p), p.id))[:3]],
        })
    return {
        "eligible_postings": eligible, "reachable_now": reachable, "one_or_two_skills_away": len(cands),
        "reachable_pay_n": len(reachable_pay), "reachable_median_pay_inr_month": base_med,
        "total_unlocked": len(unlocked), "skills": out_skills,
    }
