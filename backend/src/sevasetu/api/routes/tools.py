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

ROLE_FAMILIES = {"developer": {"software", "data"}, "designer": {"design"}, "presenter": {"communication"},
                 "teacher": {"teaching"}, "organiser": {"community", "business"}}
MAX_PDF_BYTES = 5 * 1024 * 1024


class TeamsIn(BaseModel):
    opportunity_id: str
    member_ids: list[str] = Field(min_length=2, max_length=200)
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
        fams = {fam for s in skills for fam in families_of(s)}
        langs = {w.strip().lower() for f in facts if f.value.lower().startswith("languages:")
                 for w in f.value.split(":", 1)[1].split(",")}
        roles = {r for r, need_f in ROLE_FAMILIES.items() if fams & need_f}
        out.append(teams.Member(pid, age_on(p.dob, clock.today()), frozenset(roles), frozenset(skills),
                                frozenset(langs or {"hindi"})))
    return out


@router.post("/teams/form")
def form(body: TeamsIn, db: DB, caller: Caller) -> dict:
    """CP-SAT team formation. Under-18s are only placed with under-18s unless organiser-led."""
    need(caller, "organiser")
    o = db.get(m.Opportunity, body.opportunity_id)
    if o is None or o.team is None:
        raise HTTPException(409, "posting has no team spec")
    if o.org_id != caller.org_id:
        raise HTTPException(403, "not your organisation's event")
    return teams.form_teams(_members(db, body.member_ids), TeamSpec(**o.team), body.n_teams, body.organiser_led)


class RepairIn(TeamsIn):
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
