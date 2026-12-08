from datetime import UTC, date, datetime, timedelta

from sevasetu.domain.opportunity import (
    Apply, ApplyMode, Comp, Lane, Location, Opportunity, Org, OppType, Source, Trust,
)
from sevasetu.domain.people import Consent, ConsentStatus, Mandate, Person
from sevasetu.engines.policy import Candidate, Counters, check, run, select_budget

TODAY = date(2026, 12, 8)
NOW = datetime(2026, 12, 8, 12, tzinfo=UTC)
adult = Person(id="a", dob=date(2004, 1, 1))
teen = Person(id="t", dob=date(2010, 6, 1))
ok_consent = Consent(id="c", teen_id="t", status=ConsentStatus.approved, requested_at=NOW)


def mandate(**kw):
    base = dict(person_id="a", types=["internship", "volunteering", "job"], min_fit=0.7,
                cap_daily=3, cap_weekly=10, cap_per_org=1, expires_at=NOW + timedelta(days=7))
    return Mandate(**{**base, **kw})


def opp(i, org="org1", type_=OppType.internship, lane=Lane.native, trust=1.0, min_age=15, **kw):
    mode = ApplyMode.native if lane is Lane.native else ApplyMode.external
    return Opportunity(id=i, type=type_, lane=lane, source=Source(id="s"), title=kw.pop("title", f"t{i}"),
                       org=Org(id=org, name=org, verified=True), apply=Apply(mode=mode), trust=Trust(score=trust),
                       min_age=min_age, skills=kw.pop("skills", []), **kw)


def cand(o, fit=0.9, p=0.5, **kw):
    return Candidate(opp=o, fit=fit, p_response=p, **kw)


def decide(c, person=adult, consent=None, m=None, counters=None):
    return check(person, consent, m or mandate(), c, counters or Counters(), TODAY, NOW)


def test_each_skip_reason():
    assert decide(cand(opp("1")), m=mandate(expires_at=NOW)).reason == "mandate_expired"
    assert decide(cand(opp("1")), person=teen).reason == "waiting_for_parent"
    assert decide(cand(opp("1", min_age=18)), person=teen, consent=ok_consent).reason == "age_18_plus"
    assert decide(cand(opp("1"), cause_area="health"), m=mandate(causes=["education"])).reason == "cause_not_in_mandate"
    assert decide(cand(opp("1"), pay_kind="paid"), m=mandate(pay_pref="unpaid_only")).reason         == "pay_not_in_mandate_unpaid_only"
    assert decide(cand(opp("1")), m=mandate(excluded_orgs=["org1"])).reason == "org_excluded"
    assert decide(cand(opp("1", trust=0.3))).reason == "low_trust_0.30"
    assert decide(cand(opp("1"), duplicate=True)).reason == "duplicate"
    assert decide(cand(opp("1"), fit=0.62)).reason == "fit_0.62_below_0.70"
    assert decide(cand(opp("1", location=Location(city="Pune"))), m=mandate(locations=["Lucknow"])).reason \
        == "location_not_in_mandate"
    assert decide(cand(opp("1")), counters=Counters(today=3)).reason == "cap_daily_reached"
    assert decide(cand(opp("1")), counters=Counters(week=10)).reason == "cap_weekly_reached"
    assert decide(cand(opp("1")), counters=Counters(per_org={"org1": 1})).reason == "cap_per_org_reached"


def test_consented_teen_and_remote_and_external():
    t = decide(cand(opp("1")), person=teen, consent=ok_consent)  # teens only ever get suggestions
    assert (t.action, t.reason) == ("teen_suggested", "teen_clicks_to_apply")
    assert decide(cand(opp("1"), poster_verified=False), person=teen, consent=ok_consent).reason         == "teen_unverified_poster"
    remote = opp("1", location=Location(city="Pune", remote=True))
    assert decide(cand(remote), m=mandate(locations=["Lucknow"])).action == "apply"
    ext = decide(cand(opp("1", lane=Lane.licensed)))
    assert (ext.action, ext.reason) == ("skip", "external_posting")


def test_high_stakes_needs_a_click():
    d = decide(cand(opp("1"), p=0.9, value=5), m=mandate(approval_above=2.0))
    assert d.action == "needs_approval"


def test_budget_greedy_prefers_ev_then_diversity_and_logs_propensity():
    a = cand(opp("a", org="o1", skills=["sql"]), p=0.6)
    b = cand(opp("b", org="o1", skills=["sql"]), p=0.6)  # same features as a
    c = cand(opp("c", org="o2", type_=OppType.volunteering, skills=["design"]), p=0.58)
    picked = select_budget([a, b, c], k=2, explore_frac=0)
    assert [x.opp.id for x, _ in picked] == ["a", "c"]  # diversity beats the duplicate-looking b
    assert all(p == 1.0 for _, p in picked)
    # with exploration: one greedy pick, one random pick with propensity 1/|rest|
    picked = select_budget([a, b, c, cand(opp("d", org="o3"), p=0.2)], k=5, explore_frac=0.2)
    assert len(picked) == 4  # pool smaller than k: no exploration needed, all positive-EV taken
    picked = select_budget([cand(opp(str(i), org=f"o{i}"), p=0.5) for i in range(10)], k=5, explore_frac=0.2)
    assert sorted(p for _, p in picked)[0] == 1 / 6


def test_negative_ev_never_picked():
    assert select_budget([cand(opp("x"), p=0.05, cost=0.1)], k=3) == []


def test_run_digest_respects_caps_and_explains_every_skip():
    cands = [cand(opp(f"n{i}", org=f"o{i % 2}"), p=0.5 + i / 100) for i in range(6)]
    cands.append(cand(opp("ext", lane=Lane.licensed)))
    cands.append(cand(opp("low", org="o9"), fit=0.5))
    counters = Counters()
    digest = run(adult, None, mandate(cap_per_org=2), cands, counters, TODAY, NOW)
    assert len(digest["applied"]) == 3  # daily cap
    assert counters.today == 3
    assert [d.opp_id for d in digest["skipped"] if d.reason == "external_posting"] == ["ext"]
    reasons = {d.opp_id: d.reason for d in digest["skipped"]}
    assert reasons["low"].startswith("fit_")
    assert sum(r == "cap_per_org_reached" for r in reasons.values()) == 2  # 3 per org, cap 2
    assert all(r for r in reasons.values())
    total = sum(len(digest[k]) for k in ("applied", "needs_approval", "interview_suggested", "teen_suggested",
                                         "skipped"))
    assert total == len(cands)


def test_near_duplicate_postings_pick_only_the_best():
    a, b = opp("s1", org="o1", title="Design Sprint #1"), opp("s2", org="o2", title="Design Sprint #2")
    other = opp("s3", org="o3", title="Something else")
    cands = [cand(a, p=0.6), cand(b, p=0.5), cand(other, p=0.4)]
    digest = run(adult, None, mandate(), cands, Counters(), TODAY, NOW)
    assert {d.opp_id for d in digest["applied"]} == {"s1", "s3"}
    assert [(d.opp_id, d.reason) for d in digest["skipped"]] == [("s2", "similar_to_one_already_chosen")]


def test_v3_decision_rules_by_pay_and_poster():
    paid = decide(cand(opp("1"), pay_kind="stipend"))
    assert (paid.action, paid.approval_reason) == ("interview_suggested", "Stipend project")
    assert decide(cand(opp("1"), pay_kind="paid")).approval_reason == "Paid project"
    unv = decide(cand(opp("1"), poster_verified=False))
    assert (unv.action, unv.approval_reason) == ("needs_approval", "Poster not verified")
    assert decide(cand(opp("1"), poster_kind="individual", poster_verified=True)).action == "needs_approval"
    free = decide(cand(opp("1")))
    assert (free.action, free.approval_reason) == ("apply", None)


def test_pay_pref_lattice():
    from sevasetu.engines.policy import pay_allowed

    ok = {p: {k for k in ("unpaid", "stipend", "paid") if pay_allowed(p, k)}
          for p in ("unpaid_only", "stipend_ok", "paid_only", "any")}
    assert ok == {"unpaid_only": {"unpaid"}, "stipend_ok": {"unpaid", "stipend"},
                  "paid_only": {"stipend", "paid"}, "any": {"unpaid", "stipend", "paid"}}
