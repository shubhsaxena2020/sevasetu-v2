"""Teams, the ingest guard, health, and demo helpers."""

import os
import tempfile
from datetime import date
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select, text

from sevasetu import clock
from sevasetu.db import models as m
from sevasetu.domain.eligibility import age_on
from sevasetu.domain.opportunity import TeamSpec
from sevasetu.engines import aadhaar, guard, policy, ranker, teams
from sevasetu.taxonomy import families_of

from ..auth import demo_auth_enabled, issue
from ..deps import DB, Caller, need

router = APIRouter(tags=["tools"])

ROLE_FAMILIES = {"developer": {"software": 1.0, "data": 0.5}, "designer": {"design": 1.0},
                 "presenter": {"communication": 1.0}, "teacher": {"teaching": 1.0},
                 "organiser": {"community": 1.0, "business": 1.0}}  # family -> how strongly it evidences the role
KIND_WEIGHT = {"project": 1.5, "credential": 1.5, "skill": 1.0}
ROLE_MIN_SCORE = 0.75  # one concrete fact, or two weak ones
MAX_ROLES = 2
MAX_PDF_BYTES = 5 * 1024 * 1024


def infer_roles(facts: list[tuple[str, str]]) -> frozenset[str]:
    """Roles a person can fill, from (kind, text) facts. Each fact counts toward a role by how specifically it maps
    to that role's families (a fact touching many families counts for less), projects and credentials count more,
    "basic ..." counts half, language lines count for nothing. Keep only the top MAX_ROLES that clear the bar."""
    score = dict.fromkeys(ROLE_FAMILIES, 0.0)
    for kind, text in facts:
        if kind not in KIND_WEIGHT or text.lower().startswith("languages:"):
            continue
        fams = families_of(text)
        if not fams:
            continue
        w = KIND_WEIGHT[kind] * (0.5 if text.lower().startswith(("basic", "beginner")) else 1.0)
        for role, fw in ROLE_FAMILIES.items():
            strength = sum(fw.get(f, 0.0) for f in fams) / len(fams)
            score[role] += w * strength
    ranked = sorted((r for r in score if score[r] >= ROLE_MIN_SCORE), key=lambda r: (-score[r], r))
    return frozenset(ranked[:MAX_ROLES])


class TeamsIn(BaseModel):
    """v3 body is just {opportunity_id}: the teams are formed from the project's accepted volunteers.
    The old body (explicit member_ids) still works."""

    opportunity_id: str
    member_ids: list[str] | None = Field(None, min_length=2, max_length=200)
    n_teams: int | None = Field(None, ge=1, le=50)
    organiser_led: bool = False


def _members(db, ids: list[str]) -> list[teams.Member]:
    out = []
    for pid in ids:
        p = db.get(m.Person, pid)
        if p is None:
            raise HTTPException(404, f"no person {pid}")
        facts = db.scalars(select(m.Fact).where(m.Fact.person_id == pid)).all()
        skills = {f.value for f in facts if f.kind in ("skill", "project", "credential")}
        langs = {w.strip().lower() for f in facts if f.value.lower().startswith("languages:")
                 for w in f.value.split(":", 1)[1].split(",")}
        roles = infer_roles([(f.kind, f.value) for f in facts])
        out.append(teams.Member(pid, age_on(p.dob, clock.today()), frozenset(roles), frozenset(skills),
                                frozenset(langs or {"hindi"})))
    return out


@router.post("/teams/form")
def form(body: TeamsIn, db: DB, caller: Caller) -> dict:
    """CP-SAT team formation. Under-18s are only placed with under-18s unless organiser-led.
    Without member_ids (v3): teams come from the project's accepted applications, each member gets a role and it is
    written to their application, and under-18s only mix with adults when the poster is verified."""
    if body.member_ids is None:
        need(caller, "organiser", "poster")
    else:
        need(caller, "organiser")
    o =db.get(m.Opportunity, body.opportunity_id)
    if o is None or o.team is None:
        raise HTTPException(409, "posting has no team spec")
    if o.org_id != caller.org_id:
        raise HTTPException(403, "not your organisation's event")
    if body.member_ids is not None:
        return teams.form_teams(_members(db, body.member_ids), TeamSpec(**o.team), body.n_teams, body.organiser_led)
    return _form_project_teams(db, o, body)


def _form_project_teams(db, o: m.Opportunity, body: TeamsIn) -> dict:
    spec = TeamSpec(**o.team)
    apps = db.scalars(select(m.Application).where(m.Application.opportunity_id == o.id,
                                                  m.Application.state == "accepted")
                      .order_by(m.Application.id)).all()
    if len(apps) < 2:
        raise HTTPException(409, {"error": "not_enough_accepted",
                                  "message": "Accept at least two volunteers before forming teams."})
    members = _members(db, [a.person_id for a in apps])
    by_id = {mm.id: mm for mm in members}
    verified = bool(db.get(m.Org, o.org_id).verified)
    res = teams.form_teams(members, spec, body.n_teams, organiser_led=verified)
    coverage = "full"
    if not res["teams"]:  # no team can cover every role: form them anyway and say so
        coverage = "partial"
        res = teams.form_teams(members, spec.model_copy(update={"roles": []}), body.n_teams, organiser_led=verified)
    reasons = dict(res.get("unplaced_reasons", {}))
    placed, explanations = [], []
    for team, expl in zip(res["teams"], res["explanations"], strict=True):
        # A teen is never alone with adults the platform has not verified: they need another under-18 beside them.
        if not verified and len(team) == 1 and by_id[team[0]].age < 18:
            reasons[team[0]] = "under-18 rule: no other under-18 to team with, and this poster is not verified"
        else:
            placed.append(team)
            explanations.append(expl)
    unplaced = [mm.id for mm in members if not any(mm.id in t for t in placed)]
    roles = [teams.assign_roles([by_id[i] for i in t], spec.roles) for t in placed]
    explanations = [{**e, "roles": {r: next((i for i in t if rr[i] == r), None) for r in spec.roles}}
                    for t, rr, e in zip(placed, roles, explanations, strict=True)]
    role_of = {pid: r for rr in roles for pid, r in rr.items()}
    for a in apps:
        a.team_role = role_of.get(a.person_id)
    db.commit()
    return {"teams": placed, "explanations": explanations, "unplaced": unplaced,
            "unplaced_reasons": {i: reasons.get(i, "no better fit found") for i in unplaced}, "status": res["status"],
            "members": [[{"id": i, "person_id": i, "role": rr[i]} for i in t] for t, rr in zip(placed, roles,
                                                                                               strict=True)],
            "role_coverage": coverage}


class RepairIn(TeamsIn):
    member_ids: list[str] = Field(min_length=2, max_length=200)
    teams: list[list[str]]
    leaving_id: str


@router.post("/teams/repair")
def repair(body: RepairIn, db: DB, caller: Caller) -> dict:
    need(caller, "organiser")
    o = db.get(m.Opportunity, body.opportunity_id)
    if o is None or o.team is None or o.org_id != caller.org_id:
        raise HTTPException(403, "not your organisation's event")
    return teams.repair(body.teams, body.leaving_id, _members(db, body.member_ids), TeamSpec(**o.team),
                        body.organiser_led)


class TextIn(BaseModel):
    text: str = Field(max_length=50_000)


@router.post("/guard/scan-text")
def scan_text(body: TextIn) -> dict:
    r = guard.scan_text(body.text)
    return {"flags": r.flags, "hostile": r.hostile, "spans": r.spans, "visible_text": r.visible_text}


@router.post("/guard/scan-pdf")
async def scan_pdf(file: Annotated[UploadFile, File()]) -> dict:
    data = await file.read(MAX_PDF_BYTES + 1)
    if len(data) > MAX_PDF_BYTES:
        raise HTTPException(413, "PDF larger than 5 MB")
    if not data.startswith(b"%PDF"):
        raise HTTPException(415, "not a PDF")
    fd, path = tempfile.mkstemp(suffix=".pdf")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        r = guard.scan_pdf(path)
    except Exception as e:  # malformed PDFs: report, never crash the worker
        raise HTTPException(422, f"could not read PDF: {type(e).__name__}") from e
    finally:
        os.unlink(path)
    return {"flags": r.flags, "hostile": r.hostile, "spans": r.spans, "visible_text": r.visible_text[:20_000]}


@router.get("/health")
def health(request: Request, db: DB) -> dict:
    db.execute(text("SELECT 1"))
    llm = request.app.state.llm
    return {"ok": True, "now": clock.now(), "policy_version": policy.POLICY_VERSION,
            "ranker_version": ranker.MODEL_VERSION, "llm": {"mode": llm.mode, "model": llm.model},
            "demo_auth": demo_auth_enabled()}


# ---- demo helpers (off when SEVASETU_DEMO_AUTH=0) -------------------------------------------

class LoginIn(BaseModel):
    sub: str
    role: str = Field(pattern="^(person|poster|organiser|admin)$")
    org_id: str | None = None


@router.post("/auth/demo-token")
def demo_token(body: LoginIn, db: DB) -> dict:
    if not demo_auth_enabled():
        raise HTTPException(404, "not found")
    if body.role == "person" and db.get(m.Person, body.sub) is None:
        raise HTTPException(404, "no such person")
    if body.role in ("poster", "organiser") and (not body.org_id or db.get(m.Org, body.org_id) is None):
        raise HTTPException(404, "poster and organiser tokens need an existing org_id")
    return {"token": issue(body.sub, body.role, body.org_id), "role": body.role}


class QRIn(BaseModel):
    name: str = Field(max_length=80)
    dob: date
    number: str = Field(pattern=r"^\d{4}\s?\d{4}\s?\d{4}$")


@router.post("/demo/aadhaar-qr")
def demo_qr(body: QRIn) -> dict:
    """Make a TEST Aadhaar QR signed with our own key, for rehearsing the parent flow."""
    if not demo_auth_enabled():
        raise HTTPException(404, "not found")
    return {"qr": aadhaar.make_test_qr(body.name, body.dob, body.number), "test_data": True}
