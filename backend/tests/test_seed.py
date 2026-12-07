"""Seed pipeline on a miniature copy of every raw dataset (same columns, a few rows)."""

import csv
import json
from datetime import date

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from sevasetu.domain.eligibility import can_apply
from sevasetu.domain.opportunity import Lane
from sevasetu.domain.people import ConsentStatus
from sevasetu.engines.evidence import extract
from sevasetu.engines.ranker import Candidate, rank_pool
from sevasetu.seed import build as B
from sevasetu.seed import demo, synth


def _csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


@pytest.fixture(scope="module")
def raw(tmp_path_factory):
    r = tmp_path_factory.mktemp("data") / "raw"
    (r / "naukri_jobs").mkdir(parents=True)
    with open(r / "naukri_jobs" / "naukri_x.jsonl", "w", encoding="utf-8") as f:
        for i in range(6):
            f.write(json.dumps({"title": f"Junior analyst {i}", "companyName": "Acme Analytics", "jdURL": f"https://n/{i}",
                                "experience": "0-2 Yrs" if i < 5 else "3-5 Yrs", "salary": "3-4 Lacs PA",
                                "location": "Lucknow, Noida", "tagsAndSkills": "Excel,SQL",
                                "jobDescription": "<p>Clean data</p>", "createdDate": "2024-12-23 06:51:32"}) + "\n")
    _csv(r / "hackathons_unstop" / "h.csv", [
        {"name": f"Hack {i}", "url": f"https://unstop.com/h{i}", "platform": "unstop" if i % 2 else "devpost",
         "organizer": "Org", "location": "Online", "is_online": "True", "prize_amount_numeric": "100",
         "prize_currency": "USD", "min_team_size": "1", "max_team_size": "4", "subtype": "hackathon" if i else "quiz",
         "themes": '["AI", "Web"]', "collected_at": "2026-05-19T18:21:09", "is_synthetic": "False"} for i in range(5)])
    _csv(r / "coursera" / "coursera_course_2024.csv", [
        {"title": f"Course {i}", "Organization": "Uni", "Skills": "['Python', 'Data Analysis']" if i else "[]",
         "Description": "Learn", "Schedule": "10 hours (3 weeks at 3 hours a week)", "URL": f"https://c/{i}"}
        for i in range(4)])
    _csv(r / "upwork_jobs" / "all_upwork_jobs_2024.csv", [
        {"title": f"Logo design {i}", "link": f"https://u/{i}", "published_date": "2024-02-17 09:09:54+00:00",
         "is_hourly": "False", "hourly_low": "", "hourly_high": "", "budget": "50", "country": ""} for i in range(4)])
    _csv(r / "internships_india" / "internship-in-lucknow.csv", [
        {"Date Time": f"2025-09-27 20:12:{i:02d}", "profile": "Graphic Design", "company": "Studio", "Location": "Lucknow",
         "Stipend": "₹ 5,000 /month", "Duration": "2 Months", "Apply by Date": "16 Oct' 25", "Skills": "Canva, Photoshop",
         "Perks": "Certificate"} for i in range(8)])
    _csv(r / "india_salary" / "india_salary_benchmarks_2026_sample.csv", [
        {"job_title": "Support Associate", "role_family": "customer-support", "seniority": "entry", "city": "Pune",
         "salary_min_inr": "240000", "salary_max_inr": "300000"} for _ in range(5)])
    rows = []
    for i in range(40):
        rows.append({"uuid": f"{i:032x}", "persona": f"Person {i}, a curious learner", "age": 18 + i % 10,
                     "sex": "Female", "education_level": "Graduate & above", "education_degree": "B.A.",
                     "occupation": "No Occupation / Retired / Homemaker" if i % 2 else "Shop Attendant",
                     "district": "Lucknow", "state": "Uttar Pradesh", "zone": "Rural" if i % 3 else "Urban",
                     "skills_and_expertise_list": json.dumps(["Canva", "Social media"] if i % 2 else ["Excel"]),
                     "hobbies_and_interests_list": json.dumps(["Drawing"]), "first_language": "Hindi",
                     "second_language": "-"})
    d = r / "nemotron_personas_in" / "data"
    d.mkdir(parents=True)
    pq.write_table(pa.Table.from_pylist(rows), d / "en_IN-00000-of-00011.parquet")
    return str(r)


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
