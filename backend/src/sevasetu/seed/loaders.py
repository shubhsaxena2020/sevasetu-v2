"""Raw public datasets -> domain Opportunities (community lane: link out only, never auto-apply).

Every loader samples deterministically and keeps the source URL so the card can link out.
Community postings are a snapshot: we keep no deadline (status must be checked at the source).
"""

import ast
import csv
import glob
import hashlib
import html
import json
import os
import re
from collections.abc import Iterator
from datetime import UTC, datetime

import numpy as np

from sevasetu.domain.opportunity import (
    Apply, ApplyMode, Comp, CompKind, Lane, Location, Opportunity, OppType, Org, Schedule, Source, TeamSpec,
)

USD_INR = 84.0  # fixed snapshot rate, shown on screen
csv.field_size_limit(10**8)
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")


def h(*parts: str, n: int = 10) -> str:
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:n]


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")[:40] or "unknown"


def clean(s: str | None, limit: int = 1500) -> str:
    return _WS.sub(" ", html.unescape(_TAG.sub(" ", s or ""))).strip()[:limit]


def org(name: str) -> Org:
    name = (name or "Unknown organisation").strip()
    return Org(id="org-" + slug(name) + "-" + h(name, n=4), name=name)


def sample(rows: list, n: int, seed: int) -> list:
    if len(rows) <= n:
        return rows
    idx = np.random.default_rng(seed).choice(len(rows), n, replace=False)
    return [rows[i] for i in sorted(idx)]


def manifest(raw: str) -> dict[str, dict]:
    p = os.path.join(os.path.dirname(raw.rstrip("/\\")), "manifest.jsonl")
    out = {}
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            if line.strip():
                d = json.loads(line)
                out[d["name"]] = d
    return out


def _retrieved(man: dict, name: str) -> datetime | None:
    ts = man.get(name, {}).get("retrieved_at")
    return datetime.fromisoformat(ts.replace("Z", "+00:00")) if ts else None


def _csv(path: str) -> Iterator[dict]:
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
        yield from csv.DictReader(f)


# ---- jobs: Naukri (CC BY-NC research scrape) ------------------------------------------------

_LACS = re.compile(r"([\d.]+)\s*-\s*([\d.]+)\s*Lacs", re.I)


def naukri(raw: str, man: dict, n: int, seed: int) -> list[Opportunity]:
    src = Source(id="naukri", url="https://www.naukri.com", terms_ref="naukri", retrieved_at=_retrieved(man, "naukri_jobs"))
    rows = []
    for path in sorted(glob.glob(f"{raw}/naukri_jobs/*.jsonl")):
        for line in open(path, encoding="utf-8"):
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if str(r.get("experience", "")).startswith("0") and r.get("jdURL"):  # entry-level only
                rows.append(r)
    out = []
    for r in sample(rows, n, seed):
        comp = Comp(kind=CompKind.unpaid)
        m = _LACS.search(r.get("salary") or "")
        if m:
            comp = Comp(kind=CompKind.salary, min=float(m[1]) * 1e5 / 12, max=float(m[2]) * 1e5 / 12, period="month")
        city = (r.get("location") or "").split(",")[0].strip() or None
        out.append(Opportunity(
            id="naukri-" + h(r["jdURL"]), type=OppType.job, lane=Lane.community, source=src,
            title=clean(r.get("title"), 200), org=org(r.get("companyName")), description_md=clean(r.get("jobDescription")),
            skills=[s.strip() for s in (r.get("tagsAndSkills") or "").split(",") if s.strip()][:12],
            location=Location(city=city, remote="remote" in (r.get("location") or "").lower()),
            min_age=18, comp=comp, apply=Apply(mode=ApplyMode.external, url=r["jdURL"]),
            posted_at=_dt(r.get("createdDate")),
        ))
    return out


def _dt(s: str | None) -> datetime | None:
    if not s:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%d %H:%M:%S%z", "%Y-%m-%d"):
        try:
            d = datetime.strptime(s, fmt)
            return d if d.tzinfo else d.replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


# ---- hackathons + competitions: Devpost/Unstop multi-platform (CC BY-NC-SA) ----------------


def hackathons(raw: str, man: dict, n: int, seed: int) -> list[Opportunity]:
    src = Source(id="hackathons", url="https://unstop.com", terms_ref="hackathons",
                 retrieved_at=_retrieved(man, "hackathons_unstop"))
    rows = [r for p in sorted(glob.glob(f"{raw}/hackathons_unstop/*.csv")) for r in _csv(p)
            if r.get("url") and r.get("is_synthetic", "False") != "True"]
    india, rest = [], []
    for r in rows:
        (india if r.get("platform") == "unstop" or "india" in (r.get("location") or "").lower() else rest).append(r)
    picked = sample(india, int(n * 0.7), seed) + sample(rest, n - min(len(india), int(n * 0.7)), seed + 1)
    out = []
    for r in picked:
        try:
            themes = json.loads(r.get("themes") or "[]")
        except json.JSONDecodeError:
            themes = []
        amt = float(r.get("prize_amount_numeric") or 0)
        inr = amt * (USD_INR if r.get("prize_currency") == "USD" else 1)
        lo, hi = int(float(r.get("min_team_size") or 1)), int(float(r.get("max_team_size") or 1))
        typ = OppType.hackathon if (r.get("subtype") or "hackathon") == "hackathon" else OppType.competition
        out.append(Opportunity(
            id="hack-" + h(r["url"]), type=typ, lane=Lane.community, source=src, title=clean(r.get("name"), 200),
            org=org(r.get("organizer") or r.get("platform")), description_md=clean(", ".join(themes)), skills=themes[:8],
            location=Location(city=None if r.get("is_online") == "True" else clean(r.get("location"), 60),
                              remote=r.get("is_online") == "True"),
            comp=Comp(kind=CompKind.prize, max=inr, period="one_time") if inr else Comp(),
            apply=Apply(mode=ApplyMode.external, url=r["url"]),
            team=TeamSpec(min=max(1, min(lo, hi)), max=max(1, lo, hi)),
            posted_at=_dt((r.get("collected_at") or "")[:19].replace("T", " ")),
        ))
    return out


# ---- learning: Coursera (Apache-2.0 tag, scrape) -------------------------------------------


def coursera(raw: str, man: dict, n: int, seed: int) -> list[Opportunity]:
    src = Source(id="coursera", url="https://www.coursera.org", terms_ref="coursera", retrieved_at=_retrieved(man, "coursera"))
    rows = []
    for r in _csv(f"{raw}/coursera/coursera_course_2024.csv"):
        try:
            skills = [s for s in ast.literal_eval(r.get("Skills") or "[]") if isinstance(s, str)]
        except (ValueError, SyntaxError):
            skills = []
        if skills and r.get("URL"):
            rows.append((r, skills))
    out = []
    for r, skills in sample(rows, n, seed):
        hrs = re.search(r"([\d.]+)\s*hours?\s*a\s*week", r.get("Schedule") or "")
        out.append(Opportunity(
            id="course-" + h(r["URL"]), type=OppType.learning, lane=Lane.community, source=src,
            title=clean(r.get("title"), 200), org=org(r.get("Organization")), description_md=clean(r.get("Description")),
            skills=skills[:12], location=Location(remote=True),
            schedule=Schedule(hours_per_week=float(hrs[1]) if hrs else None),
            apply=Apply(mode=ApplyMode.external, url=r["URL"]),
        ))
    return out


# ---- freelance: Upwork RSS snapshot (ODC-By scrape, US-heavy: say so) ----------------------


def upwork(raw: str, man: dict, n: int, seed: int) -> list[Opportunity]:
    src = Source(id="upwork", url="https://www.upwork.com", terms_ref="upwork", retrieved_at=_retrieved(man, "upwork_jobs"))
    paths = sorted(glob.glob(f"{raw}/upwork_jobs/*.csv"))
    rows = [r for r in _csv(paths[-1]) if r.get("link") and r.get("title")] if paths else []
    out = []
    for r in sample(rows, n, seed):
        hourly = r.get("is_hourly") == "True"
        lo = float(r.get("hourly_low") or 0) if hourly else float(r.get("budget") or 0)
        hi = float(r.get("hourly_high") or 0) if hourly else lo
        comp = Comp(kind=CompKind.fee, min=lo * USD_INR or None, max=hi * USD_INR or None,
                    period="hour" if hourly else "one_time") if lo else Comp()
        out.append(Opportunity(
            id="upwork-" + h(r["link"]), type=OppType.freelance, lane=Lane.community, source=src,
            title=clean(r.get("title"), 200), org=org("Upwork client"), description_md=clean(r.get("title")),
            location=Location(remote=True), comp=comp, apply=Apply(mode=ApplyMode.external, url=r["link"]),
            posted_at=_dt((r.get("published_date") or "")[:19]),
        ))
    return out


# ---- internships: Internshala snapshot (MIT, Kaggle) ---------------------------------------

_STIPEND = re.compile(r"([\d,]+)(?:\s*-\s*([\d,]+))?\s*/\s*month", re.I)


def internships(raw: str, man: dict, n: int, seed: int) -> list[Opportunity]:
    src = Source(id="internshala", url="https://internshala.com", terms_ref="internshala",
                 retrieved_at=_retrieved(man, "internships_india"))
    rows = [r for p in sorted(glob.glob(f"{raw}/internships_india/*.csv")) for r in _csv(p) if r.get("profile")]
    out = []
    for r in sample(rows, n, seed):
        m = _STIPEND.search(r.get("Stipend") or "")
        comp = Comp()
        if m:
            lo = float(m[1].replace(",", ""))
            comp = Comp(kind=CompKind.stipend, min=lo, max=float(m[2].replace(",", "")) if m[2] else lo, period="month")
        city = (r.get("Location") or "").split(",")[0].strip()
        remote = "home" in city.lower() or "remote" in city.lower()
        url = f"https://internshala.com/internships/{slug(r['profile'])}-internship" + (
            "" if remote or not city else f"-in-{slug(city)}")
        out.append(Opportunity(
            id="intern-" + h(r["profile"], r.get("company", ""), city, r.get("Date Time", "")),
            type=OppType.internship, lane=Lane.community, source=src, title=f"{r['profile']} intern",
            org=org(r.get("company")),
            description_md=clean(f"{r['profile']} internship, {r.get('Duration', '')}. Perks: {r.get('Perks', '')}. "
                                 f"Apply by {r.get('Apply by Date', '')} (snapshot; check the source page)."),
            skills=[s.strip() for s in (r.get("Skills") or "").split(",") if s.strip() and s.strip() != "Not Specified"][:12],
            location=Location(city=None if remote else city or None, remote=remote), comp=comp,
            apply=Apply(mode=ApplyMode.external, url=url),
        ))
    return out


# source id -> name of its dataset in data/manifest.jsonl (for the retrieval date)
MANIFEST_NAME = {"naukri": "naukri_jobs", "hackathons": "hackathons_unstop", "coursera": "coursera",
                 "upwork": "upwork_jobs", "internshala": "internships_india"}

# ---- terms ledger rows -----------------------------------------------------------------------

TERMS = {
    "naukri": ("https://www.naukri.com/termsconditions", "Job data: research scrape (muhammetakkurt/naukri-jobs-dataset, CC BY-NC 4.0). Offline, link out only."),
    "hackathons": ("https://unstop.com/terms", "Hackathon listings: alokgorithm/19000-global-hackathons (CC BY-NC-SA 4.0). Link out only."),
    "coursera": ("https://www.coursera.org/about/terms", "Course data: azrai99/coursera-course-dataset. Link out only."),
    "upwork": ("https://www.upwork.com/legal", "Freelance gigs: asaniczka/all-jobs-on-upwork (ODC-By, scrape; US-heavy). Link out only."),
    "internshala": ("https://internshala.com/terms", "Internships: jayaantanaath/internship-opportunities-in-india-2025 (MIT, scrape). Link out only."),
}
