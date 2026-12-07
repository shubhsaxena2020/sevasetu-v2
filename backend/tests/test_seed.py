"""Seed pipeline on a miniature copy of every raw dataset (same columns, a few rows)."""

from datetime import date

import pytest

from sevasetu.domain.eligibility import can_apply
from sevasetu.domain.opportunity import Lane
from sevasetu.domain.people import ConsentStatus
from sevasetu.engines.evidence import extract
from sevasetu.engines.ranker import Candidate, rank_pool
from sevasetu.seed import build as B
from sevasetu.seed import demo, synth


@pytest.fixture(scope="module")
def bundle(raw):
    return B.build(raw, n_people=40, seed=7)


def test_counts_lanes_and_unique_ids(bundle):
    ids = [o.id for o in bundle.opps]
    assert len(ids) == len(set(ids))
    c = bundle.labels["counts"]
    assert c["by_lane"]["community"] > 0 and c["by_lane"]["native"] > 0
    assert all(o.apply.mode.value == "external" for o in bundle.opps if o.lane is Lane.community)
    assert sum(1 for o in bundle.opps if o.id.startswith("naukri")) == 5  # entry-level filter


def test_scams_are_hidden_and_demo_hackathon_copies_collapse(bundle):
    by = {o.id: o for o in bundle.opps}
    for sid in bundle.labels["scam_ids"]:
        assert by[sid].trust.score < 0.5, (sid, by[sid].trust)
    assert by["demo-drive"].trust.score >= 0.9
    assert len(bundle.labels["demo"]["hack_clusters"]) == 1


def test_hazardous_postings_are_18_plus(bundle):
    haz = [o for o in bundle.opps if o.hazardous]
    assert haz and all(o.min_age == 18 for o in haz)


def test_people_teens_consent_and_masked_aadhaar(bundle):
    teens = [p for p in bundle.people if p.consent is not None]
    assert teens
    for p in teens:
        assert 15 <= B.age(p.person.dob) <= 17
        if p.consent.status is ConsentStatus.approved:
            assert p.consent.parent_check.masked_number.startswith("XXXX-XXXX-")
            assert p.consent.teen_check.dob == p.person.dob and p.consent.parent_check.test_data


def test_aarti_has_normal_access_except_18_plus(bundle):
    a = next(p for p in bundle.people if p.person.id == demo.AARTI)
    assert B.age(a.person.dob) == 16
    by = {o.id: o for o in bundle.opps}
    for oid in ("demo-drive", "demo-react", demo.GIG):
        assert can_apply(a.person, by[oid], synth.DEMO_TODAY, a.consent) == (True, "ok")
    haz = next(o for o in bundle.opps if o.hazardous)
    assert can_apply(a.person, haz, synth.DEMO_TODAY, a.consent)[1] == "age_18_plus"


def test_gig_pool_ranks_blind_and_attacker_is_marked(bundle):
    assert len(bundle.apps) == len({a.person_id for a, _ in bundle.apps})
    facts = {f.id: f for p in bundle.people for f in p.facts}
    rubric = bundle.rubrics[0]
    pool = [Candidate(a.id, extract(rubric, [facts[i] for i in docs["fact_ids"]]),
                      ["hidden_text"] if "hidden_text" in docs else []) for a, docs in bundle.apps]
    res = rank_pool(rubric, pool)
    assert [r.rank for r in res] == list(range(1, len(res) + 1))
    hidden = next(r for r in res if r.application_id.endswith(demo.HIDDEN_TEXT_APPLICANT))
    assert hidden.recommendation == "hold"
    aarti_docs = next(d for a, d in bundle.apps if a.person_id == demo.AARTI)
    assert f"f-{demo.AARTI}-project" not in aarti_docs["fact_ids"]  # the unlinked credential


def test_build_is_deterministic(raw, bundle):
    again = B.build(raw, n_people=40, seed=7)
    assert [o.id for o in again.opps] == [o.id for o in bundle.opps]
    assert [p.person.id for p in again.people] == [p.person.id for p in bundle.people]
    assert [p.person.dob for p in again.people] == [p.person.dob for p in bundle.people]


def test_sim_world_grounded_in_seed(bundle):
    w = B.sim_world(bundle)
    assert w.X.shape[0] == len(bundle.people) and w.F.shape[0] == len(bundle.opps)
    teen_idx = [i for i, p in enumerate(bundle.people) if p.consent is not None]
    assert all(w.age[i] < 18 for i in teen_idx)
    assert isinstance(date.today(), date)


def test_injected_posting_is_marked_and_kept_out_of_the_agent(bundle):
    o = next(o for o in bundle.opps if o.id == demo.INJECT)
    assert "prompt_injection" in o.trust.reasons and o.trust.score < 0.5
    assert bundle.labels["demo"]["injection"] == demo.INJECT
    clean = [o for o in bundle.opps if "prompt_injection" in o.trust.reasons and o.id != demo.INJECT]
    assert not clean, [(o.id, o.title) for o in clean[:5]]  # no seeded real posting trips the guard
