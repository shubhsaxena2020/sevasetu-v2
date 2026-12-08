"""Application interview for stipend and paid projects (deterministic, LLM-free, so replay mode works).

3-5 questions from a small bank, each with a suggested answer taken from the profile or a credential. Questions
the profile already answers fully are skipped and listed. Answers become self-claim facts for this draft only
(never written as profile facts). The draft reuses the tailor's template and the truth gate: every line cites
fact ids and answer ids, and unsupported lines are dropped with a reason.
"""

import math
import re
from datetime import datetime

from sevasetu.agents import tailor
from sevasetu.domain.opportunity import Opportunity
from sevasetu.domain.people import Fact, FactKind, FactSource
from sevasetu.engines.guard import scan_text
from sevasetu.engines.match import person_skill_set
from sevasetu.engines.truth_gate import check_bullet

MAX_QUESTIONS = 5
_DAYS = {"weekdays": "weekdays", "weekends": "weekends", "any": "any day"}


def _weeks(sched: dict) -> int | None:
    try:
        a, b = (datetime.fromisoformat(str(sched[k]).replace("Z", "+00:00")) for k in ("start", "end"))
    except (KeyError, ValueError, TypeError):
        return None
    return max(1, math.ceil((b - a).days / 7)) if b >= a else None


def _money(x: float | None) -> str:
    return f"Rs {x:,.0f}" if x is not None else "an amount to be agreed"


def build(*, facts: list[Fact], opp: Opportunity, pay_kind: str, pay_amount: float | None, schedule: dict,
          availability: dict, is_teen: bool) -> tuple[list[dict], list[dict]]:
    """Return (questions, skipped). A question: {id, text, suggested, source, kind}."""
    questions: list[dict] = []
    skipped: list[dict] = []
    need_h = schedule.get("hours_per_week")
    need_days = schedule.get("days") or "any"
    weeks = _weeks(schedule)

    # 1. schedule fit
    when = _DAYS.get(need_days, need_days)
    text = (f"The project needs about {need_h:g} hrs/week on {when}" if need_h else f"The project runs on {when}")
    text += (f" for {weeks} week{'s' if weeks != 1 else ''}" if weeks else "") + ". Can you fit that?"
    have_h, have_days = availability.get("hours_per_week"), availability.get("days")
    fits = (have_h is not None and have_days is not None and (need_h is None or need_h <= have_h)
            and (need_days == "any" or have_days == "any" or need_days == have_days))
    if fits:
        skipped.append({"id": "schedule", "text": text,
                        "answered_by": f"Your availability: {have_h:g} hrs/week, {_DAYS.get(have_days, have_days)}"})
    else:
        sugg = (f"Yes, I can do about {need_h:g} hours a week on {when}." if need_h else f"Yes, I can work on {when}.")
        questions.append({"id": "schedule", "kind": "schedule", "text": text, "suggested": sugg,
                          "source": "profile" if have_h is not None else "none"})

    # 2. which past work to show: the strongest verified credential fact, else the best project or experience
    ranked = tailor._rank([f for f in facts if f.kind is not FactKind.skill], opp)
    cred = next((f for f in ranked if f.source is FactSource.verified_credential), None)
    other = next((f for f in ranked if f.kind in (FactKind.project, FactKind.experience)), None)
    pick = cred or other
    questions.append({"id": "past_work", "kind": "past_work",
                      "text": "Which of your past work should the poster see first?",
                      "suggested": pick.value if pick else None,
                      "source": "credential" if cred else ("profile" if pick else "none"), "fact_id": pick.id if pick else None})

    # 3. confidence in each required skill the person has (verified skills are already answered)
    have = person_skill_set([f.value for f in facts], list(opp.skills))
    for sk in [s for s in opp.skills if s.lower() in have]:
        fs = [f for f in facts if tailor._has(f.value, sk)]
        verified = next((f for f in fs if f.source is FactSource.verified_credential), None)
        if verified:
            skipped.append({"id": f"skill_{sk.lower()}", "text": f"How confident are you with {sk}?",
                            "answered_by": f"Verified credential: {verified.value}"})
            continue
        best = sorted(fs, key=lambda f: (-tailor.SOURCE_RANK[f.source], f.id))[0]
        questions.append({"id": f"skill_{re.sub(r'[^a-z0-9]+', '_', sk.lower())}", "kind": "skill",
                          "text": f"How confident are you with {sk}?", "suggested": f"I have used {sk} before.",
                          "source": "profile", "fact_id": best.id})

    # 4. the stated pay
    what = (f"a stipend of {_money(pay_amount)}" if pay_kind == "stipend" else f"{_money(pay_amount)} for the whole project")
    questions.append({"id": "pay", "kind": "pay", "text": f"The poster offers {what}. Is that acceptable?",
                      "suggested": "Yes, that is acceptable.", "source": "none"})

    # 5. teens: the payment goes to the parent
    if is_teen:
        questions.append({"id": "parent_pay", "kind": "parent_pay",
                          "text": "Payment goes to your parent's account; is that OK?",
                          "suggested": "Yes, my parent will receive the payment.", "source": "none"})

    # keep 5 at most; drop skill questions first, then the rest of the optional ones
    while len(questions) > MAX_QUESTIONS:
        idx = next((i for i in range(len(questions) - 1, -1, -1) if questions[i]["kind"] == "skill"), None)
        if idx is None:
            break
        skipped.append({"id": questions[idx]["id"], "text": questions[idx]["text"],
                        "answered_by": "Skipped to keep the interview short; your profile lists this skill"})
        questions.pop(idx)
    return questions, skipped


def draft(*, person_id: str, facts: list[Fact], opp: Opportunity, questions: list[dict], answers: dict[str, str],
          skill_vocab: set[str], org_vocab: set[str]) -> dict:
    """Truth-gated application note. Answers act as self-claim facts for this draft only."""
    by_id = {f.id: f for f in facts}
    for q in questions:
        a = answers.get(q["id"])
        if a:
            by_id[f"ans-{q['id']}"] = Fact(id=f"ans-{q['id']}", person_id=person_id, kind=FactKind.experience,
                                           value=a, source=FactSource.self_claim, confidence=0.6)
    vocab = set(skill_vocab) | set(opp.skills)
    candidates: list[dict] = [{"text": ln.text, "fact_ids": list(ln.fact_ids), "answer_ids": []}
                              for ln in tailor.template(facts, opp).note[:2]]
    # a template line that only repeats the past work the volunteer chose is dropped (it would appear twice)
    chosen = {q["fact_id"] for q in questions if q["kind"] == "past_work" and q.get("fact_id") and answers.get(q["id"])}
    candidates = [c for c in candidates if not (c["fact_ids"] and set(c["fact_ids"]) <= chosen)]
    prefix = {"schedule": "Availability", "past_work": "Past work I would like to show", "pay": "On the stated pay",
              "parent_pay": "On payment"}
    for q in questions:
        a = (answers.get(q["id"]) or "").strip()
        if not a:
            continue
        label = prefix.get(q["kind"], "On " + q["text"].replace("How confident are you with ", "").rstrip("?"))
        cite = [q["fact_id"]] if q.get("fact_id") and q["fact_id"] in by_id else []
        candidates.append({"text": f"{label}: {a}", "fact_ids": cite, "answer_ids": [f"ans-{q['id']}"]})
    lines, dropped = [], []
    for c in candidates:
        rep = scan_text(c["text"], source="interview")
        if rep.hostile:
            dropped.append({"text": c["text"], "reason": "contains instructions for an AI, which are not allowed"})
            continue
        cited = c["fact_ids"] + c["answer_ids"]
        r = check_bullet(c["text"], cited, by_id, person_id, vocab, set(org_vocab))
        if r.ok:
            lines.append({"text": c["text"], "fact_ids": c["fact_ids"], "answer_ids": [i.removeprefix("ans-") for i in c["answer_ids"]]})
        else:
            dropped.append({"text": c["text"], "reason": "not supported by your facts or answers: "
                            + ", ".join(f"{v.kind} '{v.token}'" for v in r.violations)})
    return {"lines": lines, "dropped": dropped}


def view(row, questions: list[dict], skipped: list[dict]) -> dict:
    """The Interview shape from the frontend contract."""
    answers = row.answers or {}
    return {"id": row.id, "opportunity_id": row.opportunity_id, "status": row.status,
            "questions": [{"id": q["id"], "text": q["text"], "suggested": q.get("suggested"),
                           "source": q.get("source", "none"), "answer": answers.get(q["id"])} for q in questions],
            "skipped": [{"text": s["text"], "answered_by": s["answered_by"]} for s in skipped],
            "draft": row.draft, "application_id": row.application_id}
