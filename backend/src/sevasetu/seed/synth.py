"""Synthetic native postings and people for the demo marketplace. Everything here is SYNTHETIC.

Native postings use invented organisation names (no real company is shown posting on our
platform). Their shape (profiles, skills, stipends, salaries) is sampled from the public
datasets. People come from NVIDIA Nemotron-Personas-India (itself synthetic, 18+); the 15-17
band is made by re-ageing 18-21-year-old personas into school students.
"""

import glob
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

import numpy as np

from sevasetu.domain.opportunity import (
    Apply, ApplyMode, Comp, CompKind, Lane, Location, Opportunity, OppType, Org, Schedule, Source, TeamSpec,
)
from sevasetu.domain.people import (
    AadhaarCheck, Consent, ConsentEvidence, ConsentStatus, Fact, FactKind, FactSource, Person,
)

from .loaders import _csv, h, sample

DEMO_NOW = datetime.fromisoformat("2026-12-09T10:00:00+05:30")
DEMO_TODAY = DEMO_NOW.date()
NATIVE = Source(id="demo-native", terms_ref="demo-native")

CITIES = [  # (city, district, state)
    ("Lucknow", "Lucknow", "Uttar Pradesh"), ("Kanpur", "Kanpur Nagar", "Uttar Pradesh"),
    ("Varanasi", "Varanasi", "Uttar Pradesh"), ("Noida", "Gautam Buddha Nagar", "Uttar Pradesh"),
    ("Delhi", "New Delhi", "Delhi"), ("Jaipur", "Jaipur", "Rajasthan"), ("Patna", "Patna", "Bihar"),
    ("Bhopal", "Bhopal", "Madhya Pradesh"), ("Indore", "Indore", "Madhya Pradesh"), ("Pune", "Pune", "Maharashtra"),
    ("Bengaluru", "Bengaluru Urban", "Karnataka"), ("Hyderabad", "Hyderabad", "Telangana"),
    ("Kolkata", "Kolkata", "West Bengal"), ("Chennai", "Chennai", "Tamil Nadu"), ("Ahmedabad", "Ahmadabad", "Gujarat"),
]

# Invented names. (name, verified, trust_tier)
ORGS = [
    ("Gomti Reading Circle", True, 3), ("Awadh Code Club", True, 3), ("Green Lanes Collective", True, 2),
    ("Roti Bank Network", True, 2), ("Saathi Elder Care", True, 2), ("Pixel Patshala", False, 1),
    ("Udaan Skills Foundation", True, 3), ("Kalam Science Circle", True, 2), ("Haathi Mera Saathi Trust", False, 1),
    ("Chhota Startup Labs", False, 1), ("Nukkad Media House", False, 0), ("Bright Path Tutors", False, 1),
    ("Mitti Farms Co-op", True, 2), ("Sahayak Health Camps", True, 3), ("Kagaz Design Studio", False, 1),
    ("Desi Data Works", False, 1), ("Chai Pe Charcha Events", False, 0), ("Saral Accounts LLP", True, 2),
    ("Shakti Warehousing", True, 2), ("Pragati Builders", False, 1), ("Yuva Sports League", True, 2),
    ("Tarang Translation Desk", False, 1), ("Vidya Online Academy", True, 2), ("Open Doors Youth Network", True, 3),
]

VOLUNTEER = [
    ("Weekend reading buddy for primary school kids", ["Teaching", "Storytelling", "Hindi"], 4),
    ("Digital literacy helper at a community centre", ["Digital literacy", "Teaching", "Communication"], 3),
    ("Tree plantation drive coordinator", ["Event planning", "Community outreach", "Environment awareness"], 5),
    ("Food bank sorting and distribution", ["Teamwork", "Inventory", "Community service"], 4),
    ("Health camp registration desk", ["Communication", "Data entry", "Health awareness"], 6),
    ("Elderly companionship visits", ["Elderly care", "Communication", "Empathy"], 3),
    ("Social media volunteer for an animal shelter", ["Social media", "Canva", "Content writing"], 3),
    ("Blood donation camp volunteer", ["First aid", "Event planning", "Communication"], 6),
    ("Coding club mentor for girls (Scratch and Python)", ["Python", "Scratch", "Mentoring"], 3),
    ("Translate awareness posters into Hindi", ["Translation", "Hindi", "English"], 2),
    ("Flood relief kit packing", ["Teamwork", "Logistics", "Relief work"], 8),
    ("Library cataloguing with spreadsheets", ["Excel", "Data entry", "Organization"], 3),
]
FREELANCE = [
    ("Design 10 Instagram posts for a community library", ["Canva", "Graphic design", "Social media"], 1500, 4000),
    ("Edit 5 short reels for a local cafe", ["Video editing", "Social media"], 2000, 6000),
    ("Hindi to English translation of a 12-page brochure", ["Translation", "Hindi", "English"], 1200, 3000),
    ("Clean and format a 2,000-row Excel sheet", ["Excel", "Data entry"], 800, 2000),
    ("Write 4 blog posts on budget travel in UP", ["Content writing", "Blogging"], 1600, 4000),
    ("Fix layout bugs on a small HTML/CSS website", ["HTML", "CSS", "Web development"], 2500, 7000),
    ("Online maths tutoring for Class 8, two evenings a week", ["Teaching", "Mathematics"], 3000, 6000),
    ("Event photography for a college fest", ["Photography", "Photo editing"], 2500, 5000),
    ("Hindi voice-over for a 3-minute explainer", ["Voice-over", "Hindi"], 1500, 3500),
    ("Make a simple logo for a home bakery", ["Logo design", "Illustrator", "Canva"], 1000, 3000),
]
EVENTS = [  # (title, type, roles, skills)
    ("City Youth Hack: civic tech weekend", OppType.hackathon, ["developer", "designer", "presenter"],
     ["Python", "Web development", "UI design", "Public speaking"]),
    ("Clean City Ideathon", OppType.hackathon, ["researcher", "designer", "presenter"],
     ["Research", "Design thinking", "Presentation"]),
    ("Data for Good Challenge", OppType.competition, ["analyst"], ["Data analysis", "Excel", "Python"]),
    ("Inter-school Science Quiz League", OppType.competition, ["quizzer"], ["Science", "General knowledge"]),
    ("Design Sprint for NGOs", OppType.hackathon, ["designer", "writer"], ["UI design", "Canva", "Content writing"]),
]
HAZARDOUS = [  # always 18+ by law (Child & Adolescent Labour Act s.3A)
    ("Warehouse forklift assistant", ["Forklift operation", "Inventory"], "Shakti Warehousing"),
    ("Construction site helper", ["Construction", "Safety"], "Pragati Builders"),
    ("Electrical wiring assistant", ["Electrical wiring", "Safety"], "Pragati Builders"),
]
ADULT_ONLY = [  # the poster's own 18+ rule
    ("Field sales executive (two-wheeler licence needed)", ["Sales", "Communication", "Driving"]),
    ("Night-shift customer support associate", ["Customer service", "English", "Communication"]),
]
SCAMS = [  # labelled ground truth for Scam Shield evaluation; never shown as genuine
    ("Data entry from home, earn ₹2,000 per day", "Pay ₹499 registration fee to get your login. WhatsApp only 9876501234.",
     OppType.freelance),
    ("Typing job, instant joining", "Share your Aadhaar number and OTP for verification. Limited seats, pay today!",
     OppType.freelance),
    ("Paid internship at a top MNC", "Refundable security deposit of ₹1,500. Mail CV to topmnc.hr.desk@gmail.com",
     OppType.internship),
    ("Work from home: like videos, get daily payment", "Earn up to ₹3,000 per day, ghar baithe. Telegram: 9898012345",
     OppType.freelance),
]


def native_org(rng, name=None) -> Org:
    n, v, t = next(o for o in ORGS if o[0] == name) if name else ORGS[int(rng.integers(len(ORGS)))]
    return Org(id="org-demo-" + h(n, n=6), name=n, verified=v, trust_tier=t)


def _loc(rng, remote_p=0.2) -> Location:
    c, d, s = CITIES[int(rng.integers(len(CITIES)))]
    return Location(city=c, district=d, state=s, remote=bool(rng.random() < remote_p))


def _dates(rng):
    posted = DEMO_NOW - timedelta(days=int(rng.integers(0, 20)))
    return posted, DEMO_NOW + timedelta(days=int(rng.integers(3, 35)))


def _native(i, kind, title, rng, **kw) -> Opportunity:
    posted, valid = _dates(rng)
    base = dict(id=f"nat-{kind}-{i:04d}", lane=Lane.native, source=NATIVE, title=title, posted_at=posted,
                valid_through=valid, last_seen_at=DEMO_NOW, apply=Apply(mode=ApplyMode.native))
    base.setdefault("org", None)
    base |= kw
    if base["org"] is None:
        base["org"] = native_org(rng)
    return Opportunity(**base)


def native_postings(raw: str | None, seed: int, n_vol=200, n_intern=180, n_jobs=120, n_free=120, n_events=30):
    rng = np.random.default_rng(seed)
    out: list[Opportunity] = []
    for i in range(n_vol):
        t, sk, hrs = VOLUNTEER[i % len(VOLUNTEER)]
        out.append(_native(i, "vol", t, rng, type=OppType.volunteering, skills=sk, location=_loc(rng, 0.1),
                           schedule=Schedule(hours_per_week=hrs), description_md=f"{t}. Training given. Certificate of hours."))
    # internships: profile/skills/stipend sampled from the Internshala snapshot
    rows = [r for p in sorted(glob.glob(f"{raw}/internships_india/*.csv")) for r in _csv(p)] if raw else []
    rows = sample([r for r in rows if r.get("profile")], n_intern, seed) or [
        {"profile": "Content Writing", "Skills": "English, Content writing", "Stipend": "₹ 5,000 /month"}] * n_intern
    for i, r in enumerate(rows[:n_intern]):
        m = re.search(r"([\d,]+)", r.get("Stipend") or "")
        stipend = float(m[1].replace(",", "")) if m else 0
        out.append(_native(i, "int", f"{r['profile']} intern", rng, type=OppType.internship,
                           skills=[s.strip() for s in (r.get("Skills") or "").split(",") if s.strip()][:8],
                           location=_loc(rng, 0.35), description_md=f"{r['profile']} internship, {r.get('Duration', '2 Months')}.",
                           comp=Comp(kind=CompKind.stipend, min=stipend, max=stipend, period="month") if stipend else Comp()))
    # entry-level jobs: title/salary sampled from the 2026 salary benchmarks
    jobs = [r for r in _csv(f"{raw}/india_salary/india_salary_benchmarks_2026_sample.csv")] if raw else []
    jobs = sample([r for r in jobs if r.get("seniority") == "entry" and r.get("salary_min_inr")], n_jobs, seed)
    for i, r in enumerate(jobs):
        lo, hi = float(r["salary_min_inr"]) / 12, float(r["salary_max_inr"] or r["salary_min_inr"]) / 12
        out.append(_native(i, "job", r["job_title"], rng, type=OppType.job, skills=[r.get("role_family", "")],
                           location=_loc(rng, 0.25), description_md=f"Entry-level {r['job_title']}.",
                           min_age=15 if rng.random() < 0.4 else 18,
                           comp=Comp(kind=CompKind.salary, min=round(lo), max=round(hi), period="month")))
    for i in range(n_free):
        t, sk, lo, hi = FREELANCE[i % len(FREELANCE)]
        out.append(_native(i, "free", t, rng, type=OppType.freelance, skills=sk, location=Location(remote=True),
                           description_md=f"{t}. Remote.", comp=Comp(kind=CompKind.fee, min=lo, max=hi, period="one_time")))
    for i in range(n_events):
        t, typ, roles, sk = EVENTS[i % len(EVENTS)]
        out.append(_native(i, "evt", f"{t} #{i // len(EVENTS) + 1}", rng, type=typ, skills=sk, location=_loc(rng, 0.5),
                           team=TeamSpec(min=1 if typ is OppType.competition else 2, max=1 if typ is OppType.competition else 4,
                                         roles=roles if typ is OppType.hackathon else []),
                           comp=Comp(kind=CompKind.prize, max=float(rng.choice([5000, 10000, 25000])), period="one_time")))
    for i, (t, sk, o) in enumerate(HAZARDOUS):
        out.append(_native(i, "haz", t, rng, type=OppType.job, skills=sk, org=native_org(rng, o), location=_loc(rng, 0),
                           hazardous=True, min_age=18, description_md=f"{t}. Safety gear provided.",
                           comp=Comp(kind=CompKind.salary, min=14000, max=18000, period="month")))
    for i, (t, sk) in enumerate(ADULT_ONLY):
        out.append(_native(i, "adult", t, rng, type=OppType.job, skills=sk, location=_loc(rng, 0), min_age=18,
                           description_md=t, comp=Comp(kind=CompKind.salary, min=15000, max=22000, period="month")))
    scams = []
    for i, (t, d, typ) in enumerate(SCAMS):
        o = Org(id="org-anon-" + h(t, n=6), name=["QuickEarn Solutions", "Global Typing Hub", "Top MNC Careers",
                                                  "Daily Pay Media"][i])
        out.append(_native(i, "scam", t, rng, type=typ, org=o, description_md=d, location=Location(remote=True)))
        scams.append(out[-1].id)
    return out, scams


# ---- people -------------------------------------------------------------------------------


@dataclass
class SeedPerson:
    person: Person
    facts: list[Fact]
    zone: str
    skills: list[str]
    interests: list[str]
    name: str  # goes to the encrypted identity vault only, never to rankers
    consent: Consent | None = None
    extra: dict = field(default_factory=dict)


def _jlist(s) -> list[str]:
    try:
        v = json.loads(s) if isinstance(s, str) else list(s or [])
        return [x for x in v if isinstance(x, str)]
    except json.JSONDecodeError:
        return []


TEEN_EDU = ["Class 10 student", "Class 11 student", "Class 12 student"]


def _dob(rng, age: int, today: date) -> date:
    return today - timedelta(days=365 * age + int(rng.integers(30, 330)))


def people(raw: str, n: int, seed: int, teen_frac: float = 0.15) -> list[SeedPerson]:
    import pyarrow.parquet as pq

    cols = ["uuid", "persona", "age", "sex", "education_level", "education_degree", "occupation", "district", "state",
            "zone", "skills_and_expertise_list", "hobbies_and_interests_list", "first_language", "second_language"]
    rows = []
    for p in sorted(glob.glob(f"{raw}/nemotron_personas_in/data/*.parquet")):
        rows += [r for r in pq.read_table(p, columns=cols).to_pylist() if 18 <= int(r["age"]) <= 29]
    rng = np.random.default_rng(seed)
    n_teen = int(n * teen_frac)
    young = [r for r in rows if int(r["age"]) <= 21]
    teen_rows = sample(young, n_teen, seed)
    taken = {r["uuid"] for r in teen_rows}
    adult_rows = sample([r for r in rows if r["uuid"] not in taken], n - n_teen, seed + 1)
    out = []
    for r, teen in [(r, True) for r in teen_rows] + [(r, False) for r in adult_rows]:
        pid = "p-" + r["uuid"]
        age = int(rng.integers(15, 18)) if teen else int(r["age"])
        skills = _jlist(r["skills_and_expertise_list"])[:8]
        facts = [Fact(id=f"f-{pid}-s{i}", person_id=pid, kind=FactKind.skill, value=s, source=FactSource.self_claim,
                      confidence=0.7) for i, s in enumerate(skills)]
        edu = TEEN_EDU[age - 15] if teen else f"{r['education_level']} ({r['education_degree']})"
        facts.append(Fact(id=f"f-{pid}-edu", person_id=pid, kind=FactKind.education, value=edu,
                          source=FactSource.self_claim, confidence=0.8))
        occ = r.get("occupation") or ""
        if not teen and occ and not occ.startswith("No Occupation"):
            facts.append(Fact(id=f"f-{pid}-occ", person_id=pid, kind=FactKind.experience, value=occ,
                              source=FactSource.self_claim, confidence=0.7))
        langs = [x for x in (r.get("first_language"), r.get("second_language")) if x and x != "-"]
        if langs:
            facts.append(Fact(id=f"f-{pid}-lang", person_id=pid, kind=FactKind.skill, value="Languages: " + ", ".join(langs),
                              source=FactSource.self_claim, confidence=0.9))
        person = Person(id=pid, dob=_dob(rng, age, DEMO_TODAY))
        sp = SeedPerson(person, facts, r.get("zone") or "Rural", skills, _jlist(r["hobbies_and_interests_list"])[:8],
                        (r.get("persona") or "").split(",")[0][:60],
                        extra={"district": r.get("district"), "state": r.get("state"), "sex": r.get("sex"),
                               "languages": langs})
        if teen:
            sp.consent = teen_consent(pid, approved=rng.random() < 0.85, rng=rng, teen_dob=person.dob)
            if sp.consent.status is ConsentStatus.approved:
                person.guardian_consent_id = sp.consent.id
        out.append(sp)
    return out


def teen_consent(pid: str, approved: bool, rng, teen_dob: date) -> Consent:
    cid = "consent-" + pid
    if not approved:
        return Consent(id=cid, teen_id=pid, status=ConsentStatus.pending, requested_at=DEMO_NOW - timedelta(days=1))

    def check(dob):
        last4 = f"{int(rng.integers(0, 10000)):04d}"
        return AadhaarCheck(masked_number=f"XXXX-XXXX-{last4}", dob=dob, signature_valid=True,
                            test_data=True, payload_hash=h(pid, last4, n=64))

    return Consent(
        id=cid, teen_id=pid, status=ConsentStatus.approved, requested_at=DEMO_NOW - timedelta(days=3),
        parent_check=check(_dob(rng, int(rng.integers(38, 55)), DEMO_TODAY)), teen_check=check(teen_dob),
        evidence=ConsentEvidence(parent_email=f"parent.{pid[2:8]}@example.test", ip="203.0.113.10",
                                 user_agent="seed", consent_text_version="v1", consent_text_hash=h("consent-v1", n=64),
                                 link_token_id="tok-" + pid[2:10], decided_at=DEMO_NOW - timedelta(days=2)),
    )
