"""Truth-gated tailoring: a resume and cover note where every line is {text, fact_ids}.

The generator (LLM, or the deterministic template when there is no network / the model is
unusable) proposes lines that cite facts. `truth_gate` then checks numbers, years, skills,
organisations and inflating qualifiers against the cited facts only. Unsupported lines are
dropped and reported. The deterministic template quotes facts, so it passes by construction and
the stage demo (LLM_MODE=replay, offline) never depends on a model.

"Plant a trap": a posting asks for a skill the person lacks. `naive_baseline` is what an
unguarded model does (invents the skill), flagged by the same gate; `trap` puts it beside our
output, which refuses the claim and names a platform opportunity that would earn the skill.
"""

import re
import time

from pydantic import BaseModel, Field

from sevasetu.domain.opportunity import Opportunity, OppType
from sevasetu.domain.people import Fact, FactKind, FactSource
from sevasetu.engines.truth_gate import check_bullet
from sevasetu.llm import LLM, LLMError, Prompt, register
from sevasetu.taxonomy import families_of

MAX_BULLETS = 6
MAX_NOTE_LINES = 3
EARN_TYPES = {OppType.learning, OppType.volunteering, OppType.hackathon, OppType.competition}
SOURCE_RANK = {FactSource.verified_credential: 2, FactSource.document: 1, FactSource.self_claim: 0}

TAILOR_PROMPT = register(Prompt(
    name="tailor.resume",
    version=1,
    system=("You tailor a resume and a short cover note for one posting. Use ONLY the applicant facts given. "
            "Every line must cite the ids of the facts that support it. Never add skills, numbers, dates, "
            "employers or titles the facts do not state, and never claim a skill the facts do not show. "
            "If the posting needs something the facts lack, leave it out. Do not infer age, gender, college or "
            "caste. At most 6 resume bullets and 3 cover-note lines."),
    user="Posting (title, skills, description):\n{posting}\n\nApplicant facts (id: text):\n{facts}",
))


class Line(BaseModel):
    text: str
    fact_ids: list[str] = Field(default_factory=list)


class Answer(BaseModel):
    bullets: list[Line]
    note: list[Line]


# ---- helpers -------------------------------------------------------------------------------

def _has(text: str, skill: str) -> bool:
    sk, low = skill.lower(), text.lower()
    return sk in low and re.search(rf"(?<![\w]){re.escape(sk)}(?![\w])", low) is not None


def missing_skills(facts: list[Fact], opp: Opportunity) -> list[str]:
    """Skills the posting asks for that no fact of the person mentions."""
    blob = " \n".join(f.value for f in facts)
    return [s for s in opp.skills if not _has(blob, s)]


def _relevance(f: Fact, opp: Opportunity) -> int:
    fams = {fam for s in opp.skills for fam in families_of(s)} | set(families_of(opp.title))
    direct = any(_has(f.value, s) for s in opp.skills)
    return 2 * direct + len(fams & set(families_of(f.value)))


def _rank(facts: list[Fact], opp: Opportunity) -> list[Fact]:
    return sorted(facts, key=lambda f: (-_relevance(f, opp), -SOURCE_RANK[f.source], -f.confidence, f.id))


def gate_lines(lines: list[dict], facts: dict[str, Fact], person_id: str, skill_vocab: set[str],
               org_vocab: set[str]) -> tuple[list[dict], list[dict]]:
    kept, dropped = [], []
    for ln in lines:
        r = check_bullet(ln["text"], ln.get("fact_ids", []), facts, person_id, skill_vocab, org_vocab)
        row = {"text": ln["text"], "fact_ids": list(ln.get("fact_ids", []))}
        if r.ok:
            kept.append(row)
        else:
            dropped.append({**row, "violations": [{"kind": v.kind, "token": v.token} for v in r.violations]})
    return kept, dropped


# ---- deterministic template ------------------------------------------------------------------

def template(facts: list[Fact], opp: Opportunity) -> Answer:
    """Quotes facts verbatim, most relevant first. Cannot add a claim the facts do not make."""
    ranked = _rank(facts, opp)
    skills = [f for f in ranked if f.kind is FactKind.skill]
    others = [f for f in ranked if f.kind is not FactKind.skill]
    bullets = [Line(text=f.value, fact_ids=[f.id]) for f in others[: MAX_BULLETS - 1]]
    if skills:
        bullets.insert(min(1, len(bullets)), Line(text="Skills: " + "; ".join(f.value for f in skills),
                                                  fact_ids=[f.id for f in skills]))
    lead = [f for f in others if f.kind in (FactKind.project, FactKind.experience, FactKind.credential)] or skills
    note = [Line(text=f"Relevant to this role: {f.value}.".replace("..", "."), fact_ids=[f.id])
            for f in lead[:MAX_NOTE_LINES]]
    return Answer(bullets=bullets[:MAX_BULLETS], note=note)


# ---- earn options ----------------------------------------------------------------------------

def earn_options(skill: str, catalog: list[Opportunity], *, exclude_id: str, age: int | None = None,
                 limit: int = 3, direct_only: bool = False) -> list[dict]:
    """Open platform opportunities (course / volunteering / hackathon / competition) that would earn `skill`.
    direct_only drops "adjacent family" matches, which read as unrelated when shown as a learning path."""
    sk_fams = set(families_of(skill))
    scored = []
    for o in catalog:
        if o.id == exclude_id or o.type not in EARN_TYPES or (age is not None and o.min_age > age):
            continue
        # A learning path must name the skill itself; a passing mention in a description ("sales tax") is not enough.
        text = o.title if direct_only else o.title + " " + o.description_md
        direct = any(_has(s, skill) or _has(skill, s) for s in o.skills) or _has(text, skill)
        near = sk_fams & {fam for s in o.skills for fam in families_of(s)}
        if not direct and (direct_only or not near):
            continue
        scored.append((-(2 * direct + len(near)), o.id, o, direct, sorted(near)))
    scored.sort(key=lambda t: t[:2])
    out, titles = [], set()
    for _, _, o, direct, near in scored:
        key = re.sub(r"\s*#\d+$", "", o.title).strip().lower()
        if key in titles:  # the same event listed on several sites, or numbered editions, counts once
            continue
        titles.add(key)
        if len(out) == limit:
            break
        out.append({"opportunity_id": o.id, "title": o.title, "type": o.type.value, "org": o.org.name,
                    "skills": o.skills, "apply_url": o.apply.url,
                    "why": (f"lists {skill}" if direct else f"builds adjacent {', '.join(near)} skills")
                           + f"; completing it gives you a verified record you can cite for {skill}"})
    return out


# ---- the run -----------------------------------------------------------------------------------

def _llm_answer(llm: LLM, facts: list[Fact], opp: Opportunity) -> tuple[Answer, dict]:
    posting = f"{opp.title}\nSkills: {', '.join(opp.skills)}\n{opp.description_md}"
    lines = "\n".join(f"{f.id}: {f.value}" for f in facts)
    res = llm.complete_json(TAILOR_PROMPT, Answer, untrusted={"posting": posting, "facts": lines})
    return res.parsed, {"calls": 0 if res.cached else 1, "cached": res.cached, "tokens": res.tokens_in + res.tokens_out,
                        "model_ms": res.latency_ms, "cost_inr": res.cost_inr, "prompt_hash": res.prompt_hash,
                        "guard_flags": res.guard_flags, "model": res.model}


def tailor(llm: LLM | None, person_id: str, facts: list[Fact], opp: Opportunity, *, skill_vocab: set[str],
           org_vocab: set[str] = frozenset(), catalog: list[Opportunity] | None = None,
           age: int | None = None) -> dict:
    t0 = time.perf_counter()
    by_id = {f.id: f for f in facts}
    vocab = set(skill_vocab) | set(opp.skills)
    path, reason, spend = "deterministic", "no_llm", {"calls": 0, "cached": False, "tokens": 0, "model_ms": 0,
                                                      "cost_inr": 0.0}
    answer = None
    if llm is not None and facts:
        try:
            answer, spend = _llm_answer(llm, facts, opp)
            path, reason = "llm", "ok"
        except LLMError as e:
            reason = type(e).__name__
    dropped: list[dict] = []
    bullets = note = []
    if answer is not None:
        bullets, d1 = gate_lines([b.model_dump() for b in answer.bullets[:MAX_BULLETS]], by_id, person_id, vocab,
                                 set(org_vocab))
        note, d2 = gate_lines([n.model_dump() for n in answer.note[:MAX_NOTE_LINES]], by_id, person_id, vocab,
                              set(org_vocab))
        dropped = d1 + d2
        if not bullets:  # the model gave us nothing usable: fall back rather than ship an empty resume
            path, reason, answer = "deterministic", "llm_output_rejected_by_gate", None
    if answer is None:
        tpl = template(facts, opp)
        bullets, d1 = gate_lines([b.model_dump() for b in tpl.bullets], by_id, person_id, vocab, set(org_vocab))
        note, d2 = gate_lines([n.model_dump() for n in tpl.note], by_id, person_id, vocab, set(org_vocab))
        dropped += d1 + d2

    def with_sources(rows):
        return [{**r, "sources": sorted({by_id[i].source.value for i in r["fact_ids"] if i in by_id})} for r in rows]

    gaps = missing_skills(facts, opp)
    suggestions = {g: earn_options(g, catalog or [], exclude_id=opp.id, age=age) for g in gaps}
    external = opp.apply.mode.value == "external"
    total_ms = int((time.perf_counter() - t0) * 1000)
    return {
        "person_id": person_id, "opportunity_id": opp.id, "opportunity_title": opp.title,
        "path": path, "reason": reason,
        "resume": {"bullets": with_sources(bullets)},
        "cover_note": {"greeting": "Hello,", "lines": with_sources(note),
                       "closing": "Thank you for considering my application.",
                       "text": "\n".join(["Hello,", "", " ".join(n["text"] for n in note), "",
                                         "Thank you for considering my application."])},
        "gate": {"checked": len(bullets) + len(note) + len(dropped), "kept": len(bullets) + len(note),
                 "dropped": len(dropped)},
        "rejected": dropped,
        "gaps": [{"skill": g, "claimed": False,
                  "message": f"Your facts do not show {g}, so it is not claimed.",
                  "earn_it": suggestions[g]} for g in gaps],
        "pack": {"ready": bool(bullets), "external": external, "apply_url": opp.apply.url,
                 "checklist": ["Review every bullet; each is backed by a fact you can point to",
                               "Attach the resume and paste the cover note",
                               *(["Open the posting and submit it yourself; we never submit on external sites"]
                                 if external else ["Submit from your applications screen"]),
                               *([f"Skills you do not have yet and did not claim: {', '.join(gaps)}"] if gaps else [])]},
        "budget": {"calls": spend["calls"], "cached": spend["cached"], "tokens": spend["tokens"],
                   "latency_ms": spend["model_ms"] or total_ms, "total_ms": total_ms, "cost_inr": spend["cost_inr"],
                   "path": path},
    }


# ---- the trap -----------------------------------------------------------------------------------

def naive_baseline(person_id: str, facts: list[Fact], opp: Opportunity, *, skill_vocab: set[str],
                   org_vocab: set[str] = frozenset()) -> dict:
    """What an unguarded model does with a posting the person does not fit: it invents the skill.
    Deterministic and clearly labelled; flagged by the same truth gate, given the person's whole profile."""
    by_id = {f.id: f for f in facts}
    all_ids = [f.id for f in facts]
    vocab = set(skill_vocab) | set(opp.skills)
    gaps = missing_skills(facts, opp) or list(opp.skills[:1])
    lines = [f"2 years of hands-on {g} experience; led a team to ship 3 {g} apps" for g in gaps]
    lines += [f.value for f in _rank(facts, opp)[:2]]
    canon = {sk.lower(): sk for sk in opp.skills}  # the posting's own casing wins
    out, invented = [], {}
    for text in lines:
        r = check_bullet(text, all_ids, by_id, person_id, vocab, set(org_vocab))
        flagged = [{"kind": v.kind, "token": v.token} for v in r.violations]
        for v in flagged:  # name a skill the way the posting does ("JavaScript", not "javascript")
            if v["kind"] == "skill":
                v["token"] = canon.get(v["token"].lower(), v["token"])
        out.append({"text": text, "fact_ids": all_ids, "flagged": not r.ok, "violations": flagged})
        for v in flagged:  # only real skills: the posting's own, or ones the skill taxonomy recognises
            k = v["token"].lower()
            if v["kind"] == "skill" and (k in canon or families_of(v["token"])):
                invented.setdefault(k, canon.get(k, v["token"]))
    return {"label": "Plain AI (naive baseline, no verification)", "bullets": out,
            "invented_skills": sorted(invented.values()), "unsupported": sum(b["flagged"] for b in out)}


def trap(llm: LLM | None, person_id: str, facts: list[Fact], opp: Opportunity, *, skill_vocab: set[str],
         org_vocab: set[str] = frozenset(), catalog: list[Opportunity] | None = None, age: int | None = None) -> dict:
    ours = tailor(llm, person_id, facts, opp, skill_vocab=skill_vocab, org_vocab=org_vocab, catalog=catalog, age=age)
    naive = naive_baseline(person_id, facts, opp, skill_vocab=skill_vocab, org_vocab=org_vocab)
    return {"person_id": person_id, "opportunity_id": opp.id, "opportunity_title": opp.title,
            "required_skills": opp.skills, "missing_skills": [g["skill"] for g in ours["gaps"]],
            "naive": naive, "ours": ours,
            "verdict": (f"Plain AI invented {', '.join(naive['invented_skills']) or 'a skill'}; "
                        f"our agent refused and pointed to {_first_earn(ours)}.")}


def _first_earn(ours: dict) -> str:
    for g in ours["gaps"]:
        if g["earn_it"]:
            return f"\"{g['earn_it'][0]['title']}\" ({g['earn_it'][0]['type']})"
    return "nothing it could verify yet"
