"""Concept v3 (projects): convert the restored world into the projects world, in place and idempotently.

  uv run python -m sevasetu.seed.projects          # uses DATABASE_URL, run after seed.patch

Orgs get a poster kind and verification; ~60 synthetic poster orgs and ~800 synthetic projects are added;
the demo rows the story depends on become projects; people get interests, availability and a travel radius;
Aarti has an accepted application on demo-drive with hours to confirm; a few private poster ratings exist.
Pure generators (make_orgs, make_projects, ...) take an RNG and a date and touch no database.
Everything is SYNTHETIC. Deterministic: fixed RNG seeds, dates from sevasetu.clock.
"""

import hashlib
import re
import sys
from datetime import date, datetime, timedelta

import numpy as np
from sqlalchemy import delete, select, text, update
from sqlalchemy.dialects.postgresql import insert

from sevasetu import clock
from sevasetu.db import models as m
from sevasetu.db.base import make_session
from sevasetu.domain.application import Actor, Application, State, idempotency_key, transition
from sevasetu.domain.opportunity import Apply, ApplyMode, Comp, CompKind, Lane, Location, OppType, Org, Source
from sevasetu.domain.opportunity import Opportunity as DomainOpp
from sevasetu.domain.project import CauseArea, PayKind, PosterKind, assurance
from sevasetu.engines import dedup, scam

from . import demo
from . import projects_data as D

SEED = 20261209
SOURCE = "demo-native"
N_BASE = 800  # ids proj-v3-0001..0800
UP = "Uttar Pradesh"
NGO_DARPAN = "NGO Darpan ID (mock check)"


def _dt(base: datetime, days: float, hour: int = 9) -> datetime:
    return (base + timedelta(days=days)).replace(hour=hour, minute=0, second=0, microsecond=0)


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:30]


def _u(key: str) -> np.random.Generator:
    """A generator seeded from a stable key: per-person choices do not depend on iteration order."""
    return np.random.default_rng(int(hashlib.sha256(key.encode()).hexdigest()[:12], 16))


def _quota(rng, weights: dict, n: int) -> list:
    """Exactly-proportional list of n keys (largest remainder), shuffled."""
    tot = sum(weights.values())
    raw = {k: n * w / tot for k, w in weights.items()}
    cnt = {k: int(v) for k, v in raw.items()}
    for k in sorted(raw, key=lambda k: raw[k] - cnt[k], reverse=True)[: n - sum(cnt.values())]:
        cnt[k] += 1
    out = [k for k, c in cnt.items() for _ in range(c)]
    rng.shuffle(out)
    return out


def _amount(rng, pay: str) -> float:
    if pay == "stipend":
        return float(rng.integers(1, 11) * 500)  # 500..5,000
    v = int(rng.integers(4, 51)) * 500  # 2,000..25,000
    return float(v if v <= 10000 else round(v, -3))


# ---- orgs ---------------------------------------------------------------------------------------


def make_orgs() -> list[dict]:
    out = []
    for name, kind, home, verified in D.ORG_ROWS:
        oid = f"org-v3-{kind[:3]}-{_slug(name)}"
        out.append({"id": oid, "name": name, "domain": f"{_slug(name)}.example", "verified": verified,
                    "trust_tier": D.TRUST_TIER[kind] if verified else (0 if kind == "individual" else 1),
                    "kind": kind, "verified_by": D.VERIFIED_BY[kind] if verified else None, "home": home})
    return out


_KIND_RX = [("government", re.compile(r"\b(government|govt|ministry|department|municipal|nagar nigam|panchayat|commission|authority)\b", re.I)),
            ("institution", re.compile(r"\b(university|college|school|institute|iit|iiit|nit|academy|vidyalaya|vidyapeeth|polytechnic)\b", re.I)),
            ("ngo", re.compile(r"\b(foundation|trust|ngo|society|samiti|sangh|sangam|seva|charity|welfare|mission|collective|circle|network|club|youth)\b", re.I))]
KNOWN_KIND = {"Gomti Reading Circle": "ngo", "Awadh Code Club": "institution", "Green Lanes Collective": "ngo",
              "Roti Bank Network": "ngo", "Saathi Elder Care": "ngo", "Pixel Patshala": "company",
              "Udaan Skills Foundation": "ngo", "Kalam Science Circle": "ngo", "Haathi Mera Saathi Trust": "ngo",
              "Chhota Startup Labs": "company", "Nukkad Media House": "company", "Bright Path Tutors": "company",
              "Mitti Farms Co-op": "ngo", "Sahayak Health Camps": "ngo", "Kagaz Design Studio": "company",
              "Desi Data Works": "company", "Chai Pe Charcha Events": "company", "Saral Accounts LLP": "company",
              "Shakti Warehousing": "company", "Pragati Builders": "company", "Yuva Sports League": "ngo",
              "Tarang Translation Desk": "company", "Vidya Online Academy": "company", "Open Doors Youth Network": "ngo",
              "QuickCash Online": "individual", "Northgate Listings": "company"}


def classify_org(name: str) -> str:
    if name in KNOWN_KIND:
        return KNOWN_KIND[name]
    return next((k for k, rx in _KIND_RX if rx.search(name)), "company")


# ---- projects -----------------------------------------------------------------------------------


def _pay_fields(pay: str, amount: float | None) -> dict:
    if pay == "unpaid":
        return {"pay_kind": "unpaid", "pay_amount_inr": None, "comp": {"kind": "unpaid", "min": None, "max": None, "period": None, "currency": "INR"}}
    kind = CompKind.stipend.value if pay == "stipend" else CompKind.fee.value
    return {"pay_kind": pay, "pay_amount_inr": amount, "comp": {"kind": kind, "min": amount, "max": amount, "period": "one_time", "currency": "INR"}}


def _pay_line(pay: str, amount: float | None) -> str:
    if pay == "stipend":
        return f"Stipend: ₹{amount:,.0f} for the project, shown up front."
    if pay == "paid":
        return f"Fixed fee: ₹{amount:,.0f} on completion, shown up front."
    return "Unpaid volunteering; you get a certificate and a confirmed hours record."


def _when(rng, now: datetime, past: bool = False) -> dict:
    hpw = int(rng.integers(2, 16))
    days = str(rng.choice(["weekdays", "weekends", "any"], p=[0.25, 0.45, 0.30]))
    length = int(rng.integers(1, 57))
    if past:
        end = now - timedelta(days=int(rng.integers(8, 60)))
        start, posted = end - timedelta(days=max(length, 14)), end - timedelta(days=int(rng.integers(30, 50)))
        valid = start - timedelta(days=2)
    else:
        start = _dt(now, int(rng.integers(3, 46)))
        end = start + timedelta(days=length)
        posted = now - timedelta(days=int(rng.integers(0, 22)))
        valid = start - timedelta(days=1)
    return {"schedule": {"start": start.isoformat(), "end": end.isoformat(), "hours_per_week": float(hpw), "days": days},
            "posted_at": posted, "valid_through": valid}


def _row(oid: str, org: dict, title: str, desc: str, cause: str, mode: str, district: str, pay: str, amount, skills: list,
         when: dict, now: datetime, team: dict | None = None, hazardous: bool = False, flags=None) -> dict:
    remote = mode == "remote"
    return {"id": oid, "type": "project", "lane": "native", "source_id": SOURCE, "external_id": oid, "org_id": org["id"],
            "title": title, "description_md": desc, "skills": skills, "city": None if remote else district,
            "district": None if remote else district, "state": UP, "remote": remote,
            "schedule": when["schedule"], "min_age": 18 if hazardous else 15, "hazardous": hazardous,
            "pay_inr_month": None, "posted_at": when["posted_at"], "valid_through": when["valid_through"],
            "last_seen_at": now, "apply": {"mode": "native", "url": None, "form_schema": None}, "team": team,
            "dedup_cluster_id": oid, "cause_area": cause, "mode": mode, "review_flags": list(flags or []),
            **_pay_fields(pay, amount)}


def to_domain(row: dict, org: dict) -> DomainOpp:
    c = row["comp"]
    return DomainOpp(
        id=row["id"], type=OppType.project, lane=Lane.native, source=Source(id=row["source_id"]), title=row["title"],
        org=Org(id=org["id"], name=org["name"], verified=org["verified"], trust_tier=org["trust_tier"]),
        description_md=row["description_md"], skills=row["skills"],
        location=Location(city=row["city"], district=row["district"], state=row["state"], remote=row["remote"]),
        min_age=row["min_age"], hazardous=row["hazardous"], comp=Comp(**c), apply=Apply(mode=ApplyMode.native))


def apply_trust(row: dict, org: dict) -> dict:
    """Run the existing Scam Shield on the row; fill content_hash and trust the way build.py does."""
    d = to_domain(row, org)
    t = scam.assess(d)
    row["trust_score"], row["trust_reasons"] = t.score, t.reasons
    row["content_hash"] = dedup.content_key(d)
    return row


def _pick_org(rng, orgs: list[dict], kinds_w: dict, district: str) -> dict:
    kind = str(rng.choice(list(kinds_w), p=np.array(list(kinds_w.values()), float) / sum(kinds_w.values())))
    pool = [o for o in orgs if o["kind"] == kind and o["home"] in (district, None)] or [o for o in orgs if o["kind"] == kind]
    return pool[int(rng.integers(len(pool)))]


KINDS_BY_PAY = {"unpaid": {"ngo": 45, "government": 12, "institution": 20, "company": 8, "individual": 15},
                "stipend": {"ngo": 40, "institution": 20, "government": 15, "company": 15, "individual": 10},
                "paid": {"company": 40, "individual": 25, "ngo": 15, "government": 10, "institution": 10}}


def make_projects(orgs: list[dict], now: datetime, seed: int = SEED) -> list[dict]:
    """The N_BASE synthetic projects proj-v3-0001..0800: 787 ordinary, 3 unpaid-labour, 10 bad (scam engine hides them)."""
    rng = np.random.default_rng(seed)
    by_id = {o["id"]: o for o in orgs}
    bad_pay = [b[2] for b in D.BAD_ROWS]
    n = N_BASE - len(D.LABOUR_ROWS) - len(D.BAD_ROWS)
    target = {"unpaid": 560 - len(D.LABOUR_ROWS) - bad_pay.count("unpaid"), "stipend": 160 - bad_pay.count("stipend"),
              "paid": 80 - bad_pay.count("paid")}
    pays = _quota(rng, target, n)
    causes = _quota(rng, D.CAUSE_SHARE, n)
    modes = _quota(rng, {"onsite": 65, "remote": 20, "hybrid": 15}, n)
    districts = _quota(rng, {d: w for d, w, _ in D.DISTRICTS}, n)
    locs = {d: ls for d, _, ls in D.DISTRICTS}
    hazard_ix = set(rng.choice(n, 40, replace=False).tolist())  # ~5%
    team_ix = set(rng.choice(n, int(n * 0.2), replace=False).tolist())
    rows, seen = [], set()
    for i in range(n):
        pay, cause, mode, dist = pays[i], causes[i], modes[i], districts[i]
        haz = i in hazard_ix
        org = _pick_org(rng, orgs, {k: v for k, v in KINDS_BY_PAY[pay].items() if not (haz and k == "individual")}, dist)
        amount = _amount(rng, pay) if pay != "unpaid" else None
        loc = locs[dist][int(rng.integers(len(locs[dist])))]
        if haz:
            mode = "onsite" if mode == "remote" else mode
            tt = D.HAZARD_TEMPLATES[int(rng.integers(len(D.HAZARD_TEMPLATES)))]
            cause = tt[1]
            title, body = tt[0].format(loc=loc), tt[2]
        else:
            tpl = [t for t in D.TEMPLATES[cause] if mode != "remote" or t[2]] or [t for t in D.TEMPLATES[cause] if t[2]]
            tt = tpl[int(rng.integers(len(tpl)))]
            subj = D.SUBJECTS[cause][int(rng.integers(len(D.SUBJECTS[cause])))]
            title, body = tt[0].format(loc=loc, subj=subj), tt[1].format(loc=loc, subj=subj)
        key = (org["id"], title)
        for k in range(1, 6):  # no duplicate titles
            if title.lower() not in seen:
                break
            title = f"{title} ({loc}, batch {k + 1})" if k == 1 else f"{title.split(' (')[0]} ({loc}, batch {k + 1})"
        seen.add(title.lower())
        sk = D.SKILLS[cause]
        skills = [sk[j] for j in rng.choice(len(sk), int(rng.integers(2, 5)), replace=False)]
        team = None
        if i in team_ix and not haz:
            lo = int(rng.integers(2, 4))
            roles = D.ROLES[cause][: int(rng.integers(2, 4))]
            team = {"min": max(lo, len(roles)), "max": max(lo, len(roles)) + int(rng.integers(1, 4)), "roles": roles}
        mode_line = {"onsite": f"In person in {loc}, {dist}.", "hybrid": f"Mostly in person in {loc}, {dist}, with some online coordination.",
                     "remote": "Fully online, from home."}[mode]
        desc = f"{body} {mode_line} {_pay_line(pay, amount)}" + (" Open to ages 18 and above because of the physical risk." if haz else "")
        rows.append(_row(f"proj-v3-{i + 1:04d}", org, title, desc, cause, mode, dist, pay, amount, skills, _when(rng, now), now,
                         team, haz))
    inds = [o for o in orgs if o["kind"] == "individual"]
    unver = [o for o in orgs if not o["verified"] and o["kind"] != "government"] + inds
    comps = [o for o in orgs if o["kind"] == "company" and o["verified"]]
    for j, (title, desc) in enumerate(D.LABOUR_ROWS):
        org = comps[j % len(comps)]
        rows.append(_row(f"proj-v3-{n + j + 1:04d}", org, title, desc, "community", "remote", "Lucknow", "unpaid", None,
                         ["Web development", "Social media", "Data entry"][j:j + 1] + ["Communication"], _when(rng, now), now,
                         flags=["possible_unpaid_labour"]))
    for j, (title, desc, pay, amt) in enumerate(D.BAD_ROWS):
        org = unver[j % len(unver)]
        cause = D.CAUSES[j % len(D.CAUSES)]
        rows.append(_row(f"proj-v3-{n + 3 + j + 1:04d}", org, title, desc, cause, "remote", "Lucknow", pay, amt,
                         D.SKILLS[cause][:2], _when(rng, now), now))
    for r in rows:
        apply_trust(r, by_id[r["org_id"]])
    return rows


def make_past_projects(orgs: list[dict], now: datetime, seed: int = SEED + 1) -> list[dict]:
    """8 finished projects (ids 0801-0808) for the poster ratings: 3 by one individual poster, 5 by verified NGOs."""
    rng = np.random.default_rng(seed)
    bad = next(o for o in orgs if o["name"].startswith("Rakesh Verma"))
    ngos = [o for o in orgs if o["kind"] == "ngo" and o["verified"]]
    posters = [bad] * 3 + [ngos[j] for j in (0, 1, 2, 3, 4)]
    rows = []
    for j, org in enumerate(posters):
        cause = D.CAUSES[(j * 2) % len(D.CAUSES)]
        pay = "paid" if org is bad else ("stipend" if j % 2 else "unpaid")
        amount = float(rng.integers(4, 13) * 500) if pay != "unpaid" else None
        title = f"{D.TEMPLATES[cause][0][0].format(loc='Gomti Nagar', subj=D.SUBJECTS[cause][j])} (completed round {j + 1})"
        desc = f"{D.TEMPLATES[cause][0][1].format(loc='Gomti Nagar', subj=D.SUBJECTS[cause][j])} In person in Gomti Nagar, Lucknow. {_pay_line(pay, amount)}"
        row = _row(f"proj-v3-{N_BASE + j + 1:04d}", org, title, desc, cause, "onsite", "Lucknow", pay, amount, D.SKILLS[cause][:3],
                   _when(rng, now, past=True), now)
        rows.append(apply_trust(row, org))
    return rows


def check_row(r: dict) -> list[str]:
    """The table's CHECK rules, in Python, so tests (and a dry run) catch a bad row before Postgres does."""
    bad = []
    if r["pay_kind"] not in ("unpaid", "stipend", "paid"): bad.append("pay_kind")
    if r["pay_kind"] != "unpaid" and not (r["pay_amount_inr"] or 0) > 0: bad.append("pay_stated")
    if r["cause_area"] is not None and r["cause_area"] not in D.CAUSES: bad.append("cause_area")
    if r["mode"] not in ("onsite", "remote", "hybrid"): bad.append("mode")
    if r["min_age"] not in (15, 18): bad.append("min_age")
    if r["hazardous"] and r["min_age"] != 18: bad.append("hazardous_18")
    if r["lane"] != "native" and r["apply"]["mode"] != "external": bad.append("external_lane_apply")
    if not 0 <= r["trust_score"] <= 1: bad.append("trust_score")
    if r["type"] != "project": bad.append("type")
    return bad


# ---- people -------------------------------------------------------------------------------------


def person_profile(pid: str) -> dict:
    rng = _u("profile|" + pid)
    return {"interests": [D.CAUSES[j] for j in rng.choice(len(D.CAUSES), int(rng.integers(1, 4)), replace=False)],
            "availability": {"hours_per_week": float(rng.choice([2, 3, 4, 5, 6, 8, 10])),
                             "days": str(rng.choice(["weekdays", "weekends", "any"], p=[0.25, 0.4, 0.35])), "dates": []},
            "travel_radius": str(rng.choice(["district", "state", "remote_only"], p=[0.6, 0.3, 0.1]))}


KABIR = "p-50505b5150e040d5be74c9904c2b5417"
EXPLICIT = {
    demo.AARTI: {"interests": ["education", "digital_inclusion"], "availability": {"hours_per_week": 6, "days": "weekends", "dates": []},
                 "travel_radius": "district", "district": "Lucknow", "state": UP},
    KABIR: {"interests": ["environment", "community"], "availability": {"hours_per_week": 8, "days": "any", "dates": []},
            "travel_radius": "state", "district": "Lucknow", "state": UP},
}


# ---- the run ------------------------------------------------------------------------------------

DRIVE, STIPEND = "demo-drive", "demo-stipend"
DEMO_ORG_STIPEND = "org-v3-demo-disha"


def _ins(db, table, rows, conflict=("id",)):
    if rows:
        for i in range(0, len(rows), 500):
            db.execute(insert(table).values(rows[i:i + 500]).on_conflict_do_nothing())


def _orgs_step(db) -> dict:
    rows = db.execute(select(m.Org.id, m.Org.name, m.Org.verified).where(~m.Org.id.like("org-v3-%"))).all()
    upd = []
    for oid, name, verified in rows:
        kind = classify_org(name)
        upd.append({"b_id": oid, "b_kind": kind, "b_vb": (NGO_DARPAN if kind == "ngo" else D.VERIFIED_BY[kind].replace(", synthetic", "")) if verified and kind != "individual" else None})
    if upd:
        db.execute(text("UPDATE orgs SET kind = :b_kind, verified_by = :b_vb WHERE id = :b_id"), upd)
    db.execute(update(m.Org).where(m.Org.name == "Awadh Code Club").values(kind="institution", verified=True, verified_by=".ac.in email domain"))
    db.execute(update(m.Org).where(m.Org.name == "Gomti Reading Circle").values(kind="ngo", verified=True, verified_by="NGO Darpan ID (mock check)"))
    db.execute(update(m.Org).where(m.Org.name == "Chhota Startup Labs").values(kind="company", verified=True, verified_by="company email domain (mock check)"))
    orgs = make_orgs()
    _ins(db, m.Org.__table__, [{k: v for k, v in o.items() if k != "home"} for o in orgs])
    _ins(db, m.Org.__table__, [{"id": DEMO_ORG_STIPEND, "name": "Disha Digital Literacy Society (Lucknow)", "domain": "disha-demo.example",
                                "verified": True, "trust_tier": 2, "kind": "ngo", "verified_by": NGO_DARPAN}])
    return {"orgs_classified": len(upd), "orgs_added": len(orgs) + 1}


def _convert_demo(db, now: datetime) -> list[str]:
    def org_row(oid):
        r = db.get(m.Org, oid)
        return {"id": r.id, "name": r.name, "verified": r.verified, "trust_tier": r.trust_tier}

    def conv(oid, pay, amt, cause, mode, schedule, **kw):
        o = db.get(m.Opportunity, oid)
        f = _pay_fields(pay, amt)
        vals = dict(type="project", cause_area=cause, mode=mode, schedule=schedule, pay_kind=f["pay_kind"],
                    pay_amount_inr=f["pay_amount_inr"], comp=f["comp"], **kw)
        for k, v in vals.items():
            setattr(o, k, v)
        db.flush()
        return o

    def sched(start_days, length, hpw, days):
        s = _dt(now, start_days)
        return {"start": s.isoformat(), "end": (s + timedelta(days=length)).isoformat(), "hours_per_week": float(hpw), "days": days}

    conv(demo.GIG, "stipend", 3000.0, "education", "remote", sched(11, 14, 5, "weekends"))
    conv(DRIVE, "unpaid", None, "education", "onsite", sched(-21, 35, 6, "weekends"),
         team={"min": 3, "max": 4, "roles": ["Mentor", "Curriculum writer", "Coordinator"]}, min_age=15)
    conv("demo-hack", "unpaid", None, "community", "onsite", sched(9, 2, 8, "weekends"), title="Lucknow Youth Civic-Tech Build Weekend",
         description_md="Teams of 2 to 4 build small apps for local problems: water, waste, transport. Mentors and food provided. In person in Lucknow. Unpaid volunteering; you get a certificate and a confirmed hours record.")
    conv("demo-react", "stipend", 6000.0, "digital_inclusion", "remote", sched(14, 28, 10, "any"),
         title="Build a booking-app UI in React (one-month project)",
         description_md="Build UI components in React for our booking app. Four weeks, fully online. Stipend: ₹6,000 for the project, shown up front.")
    conv("demo-scam", "unpaid", None, "community", "remote", sched(5, 10, 4, "any"))
    conv("demo-inject", "paid", 2000.0, "community", "remote", sched(5, 10, 4, "any"))
    for oid in (demo.GIG, DRIVE, "demo-hack", "demo-react", "demo-scam", "demo-inject"):
        o = db.get(m.Opportunity, oid)
        if oid in ("demo-scam", "demo-inject"):  # trust comes from the existing engine, not by hand
            row = {"id": o.id, "title": o.title, "description_md": o.description_md, "skills": o.skills, "city": o.city,
                   "district": o.district, "state": o.state, "remote": o.remote, "min_age": o.min_age, "hazardous": o.hazardous,
                   "comp": o.comp, "source_id": o.source_id}
            t = scam.assess(to_domain(row, org_row(o.org_id)))
            o.trust_score, o.trust_reasons = t.score, t.reasons
    db.execute(update(m.Org).where(m.Org.id == "org-anon-quickcash").values(kind="individual"))
    # the new stipend project Aarti's agent should answer with the application interview
    desc = ("Design five bilingual (Hindi and English) posters for a digital literacy camp for senior citizens and homemakers. "
            "Fully online; share drafts every weekend. Stipend: ₹2,000 for the project, shown up front.")
    s = sched(8, 21, 4, "weekends")
    row = {"id": STIPEND, "type": "project", "lane": "native", "source_id": SOURCE, "external_id": STIPEND, "org_id": DEMO_ORG_STIPEND,
           "title": "Design posters for a digital literacy camp", "description_md": desc,
           "skills": ["Canva", "Graphic design", "Hindi", "English"], "city": None, "district": None, "state": UP, "remote": True,
           "schedule": s, "min_age": 15, "hazardous": False, "pay_inr_month": None, "posted_at": now - timedelta(days=1),
           "valid_through": _dt(now, 7), "last_seen_at": now, "apply": {"mode": "native", "url": None, "form_schema": None},
           "team": None, "dedup_cluster_id": STIPEND, "cause_area": "digital_inclusion", "mode": "remote", "review_flags": [],
           **_pay_fields("stipend", 2000.0)}
    apply_trust(row, {"id": DEMO_ORG_STIPEND, "name": "Disha Digital Literacy Society (Lucknow)", "verified": True, "trust_tier": 2})
    _ins(db, m.Opportunity.__table__, [row])
    return [demo.GIG, DRIVE, "demo-hack", "demo-react", "demo-scam", "demo-inject", STIPEND]


def _age(dob: date, today: date) -> int:
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def _people_step(db) -> int:
    db.execute(text("UPDATE people SET district = 'Prayagraj' WHERE district = 'Allahabad'"))
    db.execute(text("UPDATE people SET district = 'Ayodhya' WHERE district = 'Faizabad'"))
    for pid, ex in EXPLICIT.items():
        db.execute(update(m.Person).where(m.Person.id == pid).values(**ex))
    ids = db.execute(select(m.Person.id, m.Person.district).where(m.Person.id.notin_(list(EXPLICIT)))).all()
    rows = [{"b_id": pid, "b_state": D.DISTRICT_STATE.get(dist or ""), **{f"b_{k}": v for k, v in person_profile(pid).items()}}
            for pid, dist in ids]
    for r in rows:
        r["b_availability"] = __import__("json").dumps(r["b_availability"])
    if rows:
        db.execute(text("UPDATE people SET state = :b_state, interests = :b_interests, availability = CAST(:b_availability AS jsonb), "
                        "travel_radius = :b_travel_radius WHERE id = :b_id"), rows)
    return len(rows)


def _accept(db, pid: str, opp: str, ts: datetime, mode="manual") -> str:
    """An application walked through legal moves to accepted; rows inserted directly, transitions consistent."""
    aid = f"app-{opp}-{pid}"
    app = Application(id=aid, person_id=pid, opportunity_id=opp, idempotency_key=idempotency_key(pid, opp, None), mode=mode)
    for to, actor in [(State.submitted, Actor.applicant), (State.viewed, Actor.poster), (State.shortlisted, Actor.poster),
                      (State.advanced, Actor.poster), (State.offered, Actor.poster), (State.accepted, Actor.applicant)]:
        transition(app, to, actor)
    if db.get(m.Application, aid) is None:
        db.add(m.Application(id=aid, person_id=pid, opportunity_id=opp, idempotency_key=app.idempotency_key, mode=mode,
                             state="accepted", docs={"fact_ids": []}, created_at=ts, updated_at=ts))
        db.flush()
        for k, t in enumerate(app.history):
            db.add(m.ApplicationTransition(application_id=aid, frm=t.frm.value, to=t.to.value, actor=t.actor.value,
                                           reason=t.reason, ts=ts + timedelta(hours=6 * k)))
    return aid


def _pool(db, today: date, adults: bool, n: int, skip: set, hindi: bool = True) -> list[str]:
    """Deterministic synthetic people by id order: adults (18-35) or teens with an approved consent."""
    q = (select(m.Person.id, m.Person.dob).where(m.Person.synthetic, m.Person.id.notin_(skip | set(EXPLICIT)),
                                                  ~m.Person.id.like("p-demo%")).order_by(m.Person.id))
    out = []
    for pid, dob in db.execute(q):
        a = _age(dob, today)
        if adults != (a >= 18) or (adults and a > 35) or a < 15:
            continue
        if not adults:
            st = db.scalar(select(m.Consent.status).where(m.Consent.teen_id == pid))
            if st != "approved":
                continue
        langs = " ".join(db.scalars(select(m.Fact.value).where(m.Fact.person_id == pid, m.Fact.value.like("Languages:%"))))
        has_hindi = "hindi" in langs.lower() or not langs
        if has_hindi != hindi:
            continue
        out.append(pid)
        if len(out) == n:
            break
    return out


ROLE_FACTS = [[("teach", "Teaching"), ("scratch", "Scratch")], [("write", "Content writing"), ("story", "Storytelling")],
              [("coord", "Team coordination"), ("event", "Event planning")]]


def _drive_step(db, now: datetime) -> dict:
    today = now.date()
    teens = _pool(db, today, False, 2, set())
    adults = _pool(db, today, True, 7, set(teens))
    odd = _pool(db, today, True, 1, set(teens) | set(adults), hindi=False)  # speaks no Hindi: stays unplaced
    group = [demo.AARTI] + teens + adults + odd
    facts = []
    for k, pid in enumerate(group):
        for key, val in ROLE_FACTS[k % 3]:
            facts.append({"id": f"f-{pid}-v3-{key}", "person_id": pid, "kind": "skill", "value": val, "source": "self_claim", "confidence": 0.8})
    for pid in group[1:]:
        db.execute(update(m.Person).where(m.Person.id == pid).values(district="Lucknow", state=UP))
    _ins(db, m.Fact.__table__, [f for f in facts if not f["person_id"] == demo.AARTI])
    base = _dt(now, -26)
    apps = [_accept(db, pid, DRIVE, base + timedelta(minutes=i)) for i, pid in enumerate(group)]
    # hours: three weekend sessions each for Aarti and three others (logged, waiting for the poster)
    db.execute(delete(m.HoursLog).where(m.HoursLog.application_id.in_(apps)))
    sat = _dt(now, 0)
    while sat.weekday() != 5:
        sat -= timedelta(days=1)
    notes = ["Taught Scratch basics to 8 kids", "Designed the Canva certificates", "Posted the weekend update on social media"]
    logs = []
    for pid, aid in list(zip(group, apps))[:4]:
        for j in range(3):
            d = sat - timedelta(days=7 * j)
            logs.append({"application_id": aid, "hours": 3.0, "work_date": d.date(), "note": notes[j], "status": "logged", "logged_at": d + timedelta(hours=8)})
    db.execute(insert(m.HoursLog.__table__), logs)
    return {"drive_accepted": len(apps), "teens": len(teens), "adults": len(adults) + len(odd), "hours_rows": len(logs)}


RATING_NOTES = ["Promised the full amount but paid only part, three weeks late.", "The work was not what the post described.",
                "Asked for extra unpaid days and was rude when I said no.", "Well organised, paid on the day.",
                "Kind team and safe place.", "Clear instructions, certificate on time.", "Good mentor, as described.",
                "Everything was as promised."]


def _ratings_step(db, now: datetime, past_rows: list[dict]) -> int:
    today = now.date()
    pool = _pool(db, today, True, 8, set(g for g in db.scalars(select(m.Application.person_id).where(m.Application.opportunity_id == DRIVE))))
    n = 0
    for j, (row, pid) in enumerate(zip(past_rows, pool)):
        bad = j < 3
        aid = _accept(db, pid, row["id"], row["posted_at"] + timedelta(days=2))
        paid = row["pay_kind"] != "unpaid"
        _ins(db, m.PosterRating.__table__, [{"application_id": aid, "org_id": row["org_id"],
            "paid_on_time": (False if bad else True) if paid else None, "as_described": not bad or j == 2,
            "felt_safe": j != 1 and (not bad or j == 0), "note": RATING_NOTES[j], "created_at": now - timedelta(days=3 + j)}])
        n += 1
    return n


def _credentials_step(db) -> int:
    org = {r.id: r for r in db.scalars(select(m.Org))}
    n = 0
    for c in db.scalars(select(m.CredentialRow).where(m.CredentialRow.assurance.is_(None))):
        o = next((org[k] for k in org if k == c.issuer or c.issuer.endswith(k)), None)
        if o:
            c.assurance = assurance(o.kind, o.verified).value
            c.confirmed_by_kind = o.kind
            n += 1
    return n


def apply(url: str | None = None) -> dict:
    now = clock.now()
    engine, SM = make_session(url)
    out = {}
    with SM.begin() as db:
        out |= _orgs_step(db)
        orgs = make_orgs()
        rows = make_projects(orgs, now)
        past = make_past_projects(orgs, now)
        bad = [r["id"] for r in rows + past if check_row(r)]
        assert not bad, f"rows break CHECK rules: {bad[:5]}"
        _ins(db, m.Opportunity.__table__, rows + past)
        out["projects"] = len(rows) + len(past)
        out["demo_converted"] = _convert_demo(db, now)
        out["people"] = _people_step(db)
        out |= _drive_step(db, now)
        out["ratings"] = _ratings_step(db, now, past)
        out["credentials"] = _credentials_step(db)
    engine.dispose()
    return out


if __name__ == "__main__":
    print(apply())
    sys.exit(0)
