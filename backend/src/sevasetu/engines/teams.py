"""Team Agent: CP-SAT team formation and dropout repair.

Hard rules: consent only; size in [min, max]; every required role covered; one shared language;
15-17-year-olds only in all-15-17 teams unless the team is organiser-led; one team per person.
Objective: members placed (x1000), then assignments kept on repair (x10), then distinct skills.
"""

from dataclasses import dataclass, field

from ortools.sat.python import cp_model

from sevasetu.domain.opportunity import TeamSpec


@dataclass(frozen=True)
class Member:
    id: str
    age: int
    roles: frozenset[str] = field(default_factory=frozenset)
    skills: frozenset[str] = field(default_factory=frozenset)
    languages: frozenset[str] = field(default_factory=frozenset)
    hours_per_week: float = 0.0
    consent: bool = True


def _solve(members, spec: TeamSpec, n_teams, organiser_led, prior: dict[str, int] | None, time_s: float):
    ms = sorted((m for m in members if m.consent), key=lambda m: m.id)
    n_teams = n_teams if n_teams is not None else max(1, len(ms) // spec.min)
    T = range(n_teams)
    langs = sorted({lang for m in ms for lang in m.languages})
    skills = sorted({s for m in ms for s in m.skills})
    md = cp_model.CpModel()
    x = {(m.id, t): md.new_bool_var(f"x_{m.id}_{t}") for m in ms for t in T}
    used = [md.new_bool_var(f"used_{t}") for t in T]
    y = {(lang, t): md.new_bool_var(f"y_{lang}_{t}") for lang in langs for t in T}
    for m in ms:
        md.add(sum(x[m.id, t] for t in T) <= 1)
    for t in T:
        size = sum(x[m.id, t] for m in ms)
        md.add(size >= spec.min * used[t])
        md.add(size <= spec.max * used[t])
        for r in spec.roles:
            md.add(sum(x[m.id, t] for m in ms if r in m.roles) >= used[t])
        md.add(sum(y[lang, t] for lang in langs) == used[t])
        for m in ms:
            for lang in langs:
                if lang not in m.languages:
                    md.add(x[m.id, t] + y[lang, t] <= 1)
        if not organiser_led:
            minor_team = md.new_bool_var(f"minor_{t}")
            for m in ms:
                md.add(x[m.id, t] <= (minor_team if m.age < 18 else 1 - minor_team))
        if t + 1 < n_teams:
            md.add(used[t] >= used[t + 1])
    div = []
    for t in T:
        for s in skills:
            v = md.new_bool_var(f"s_{s}_{t}")
            md.add(v <= sum(x[m.id, t] for m in ms if s in m.skills))
            div.append(v)
    kept = []
    if prior:
        for m in ms:
            t = prior.get(m.id)
            if t is not None and t < n_teams:
                kept.append(x[m.id, t])
                md.add_hint(x[m.id, t], 1)
    md.maximize(1000 * sum(x.values()) + 10 * sum(kept) + sum(div))
    solver = cp_model.CpSolver()
    solver.parameters.num_workers = 2
    solver.parameters.random_seed = 7
    solver.parameters.max_time_in_seconds = time_s
    status = solver.solve(md)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return {"teams": [], "explanations": [], "unplaced": [m.id for m in ms], "status": solver.status_name(status)}
    teams, expl = [], []
    by_id = {m.id: m for m in ms}
    for t in T:
        ids = [m.id for m in ms if solver.value(x[m.id, t])]
        if not ids:
            continue
        lang = next(lang for lang in langs if solver.value(y[lang, t]))
        roles = {r: next(i for i in ids if r in by_id[i].roles) for r in spec.roles}
        teams.append(ids)
        expl.append({"roles": roles, "language": lang, "skills": sorted({s for i in ids for s in by_id[i].skills})})
    placed = {i for team in teams for i in team}
    unplaced = [m.id for m in ms if m.id not in placed]
    reasons = {i: _why_unplaced(by_id[i], teams, expl, by_id, spec, organiser_led) for i in unplaced}
    return {"teams": teams, "explanations": expl, "unplaced": unplaced, "unplaced_reasons": reasons,
            "status": solver.status_name(status)}


def _why_unplaced(m: Member, teams, expl, by_id, spec: TeamSpec, organiser_led: bool) -> str:
    """The first rule that stops this person joining any team that was formed."""
    if not teams:
        return "no team could be formed"
    same_lang = [i for i, e in enumerate(expl) if e["language"] in m.languages]
    if not same_lang:
        return "shares no language with any team"
    ok_age = [i for i in same_lang if organiser_led or all((by_id[x].age < 18) == (m.age < 18) for x in teams[i])]
    if not ok_age:
        return "under-18 rule: no team they could join without mixing under-18s and adults"
    if all(len(teams[i]) >= spec.max for i in ok_age):
        return f"the teams they could join are full (max {spec.max})"
    return "no better fit found"


def form_teams(members: list[Member], spec: TeamSpec, n_teams: int | None = None,
               organiser_led: bool = False, time_s: float = 2.0) -> dict:
    return _solve(members, spec, n_teams, organiser_led, None, time_s)


def repair(teams: list[list[str]], leaving_member_id: str, members: list[Member], spec: TeamSpec,
           organiser_led: bool = False, time_s: float = 0.8) -> dict:
    """Re-solve after a dropout, keeping everyone else where they were whenever the rules allow."""
    prior = {mid: t for t, team in enumerate(teams) for mid in team}
    rest = [m for m in members if m.id != leaving_member_id]
    return _solve(rest, spec, len(teams), organiser_led, prior, time_s)


# ---- project roles (concept v3) -------------------------------------------------------------------

def role_fit(role: str, m: Member) -> int:
    """2: the person was inferred to fill this role; 1: one of their skills mentions it; 0: nothing says so."""
    r = role.strip().lower()
    stem = r[:4] if len(r) > 4 else r
    if r in m.roles:
        return 2
    return int(any(stem in s.lower() for s in m.skills))


def assign_roles(team: list[Member], roles: list[str]) -> dict[str, str]:
    """Give every member a role: distinct project roles go to the people who fit them best (exhaustive for the
    small teams we form, greedy above 9); anyone left over takes the role they fit best, else "Team member"."""
    from itertools import permutations

    team = sorted(team, key=lambda x: x.id)
    roles = list(dict.fromkeys(roles))
    k = min(len(roles), len(team))
    chosen: dict[str, str] = {}
    if k:
        if len(team) <= 9:
            best = max(permutations(team, k), key=lambda p: sum(role_fit(roles[i], x) for i, x in enumerate(p)))
            chosen = {x.id: roles[i] for i, x in enumerate(best)}
        else:
            free = list(team)
            for r in roles[:k]:
                x = max(free, key=lambda mm: (role_fit(r, mm), -free.index(mm)))
                chosen[x.id] = r
                free.remove(x)
    out = {}
    for x in team:
        if x.id in chosen:
            out[x.id] = chosen[x.id]
            continue
        top = max(((role_fit(r, x), r) for r in roles), default=(0, ""), key=lambda t: t[0])
        out[x.id] = top[1] if top[0] > 0 else "Team member"
    return out
