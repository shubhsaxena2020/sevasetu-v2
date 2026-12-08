"""Poster verification (concept v3): the badge a poster earns, and how.

email_domain: the domain must fit the kind of poster (government .gov.in/.nic.in, institution .ac.in/.edu.in/.edu,
company or NGO any non-free-mail domain). darpan: a labelled MOCK check of the NGO Darpan ID format only.
Individuals can never be verified.
"""

import re
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from sevasetu.db import models as m
from sevasetu.domain.project import PosterKind, badge

from ..deps import DB, Caller, log_event, need

router = APIRouter(prefix="/orgs", tags=["orgs"])
DARPAN = re.compile(r"^[A-Z]{2}/\d{4}/\d{7}$")
DARPAN_BY = "NGO Darpan ID (mock check)"
FREE_MAIL = {"gmail.com", "googlemail.com", "yahoo.com", "yahoo.in", "yahoo.co.in", "outlook.com", "outlook.in",
             "hotmail.com", "live.com", "rediffmail.com", "ymail.com", "icloud.com", "aol.com", "proton.me",
             "protonmail.com", "mail.com", "zoho.com", "gmx.com"}
SUFFIXES = {PosterKind.government.value: (".gov.in", ".nic.in"),
            PosterKind.institution.value: (".ac.in", ".edu.in", ".edu")}


def poster(o: m.Org) -> dict:
    return {"id": o.id, "name": o.name, "kind": o.kind, "verified": o.verified, "badge": badge(o.kind, o.verified),
            "verified_by": o.verified_by}


def _mine(db, caller) -> m.Org:
    need(caller, "poster", "organiser")
    o = db.get(m.Org, caller.org_id) if caller.org_id else None
    if o is None:
        raise HTTPException(404, "your sign-in is not tied to an organisation")
    return o


@router.get("/mine")
def mine(db: DB, caller: Caller) -> dict:
    return poster(_mine(db, caller))


class VerifyIn(BaseModel):
    method: Literal["email_domain", "darpan"]
    value: str = Field(min_length=3, max_length=120)


def _domain_ok(kind: str, domain: str) -> bool:
    if "." not in domain or domain in FREE_MAIL or not re.fullmatch(r"[a-z0-9.-]+", domain):
        return False
    if kind in SUFFIXES:
        return domain.endswith(SUFFIXES[kind])
    return True  # company, ngo: any domain that is not free mail


@router.post("/mine/verify")
def verify(body: VerifyIn, db: DB, caller: Caller) -> dict:
    org = _mine(db, caller)
    if org.kind == PosterKind.individual.value:
        raise HTTPException(409, {"error": "individual_cannot_verify",
                                  "message": "Individuals cannot be verified; under-18s will not see your projects."})
    if body.method == "darpan":
        if org.kind != PosterKind.ngo.value:
            raise HTTPException(422, {"error": "method_not_allowed",
                                      "message": "NGO Darpan IDs are only for NGOs. Use your official email domain."})
        value = body.value.strip().upper()
        if not DARPAN.fullmatch(value):
            raise HTTPException(422, {"error": "darpan_format",
                                      "message": "A Darpan ID looks like UP/2019/0123456 (mock check in this demo)."})
        org.verified, org.verified_by = True, DARPAN_BY
    else:
        domain = body.value.strip().lower().rsplit("@", 1)[-1]
        if not _domain_ok(org.kind, domain):
            want = {"government": "a .gov.in or .nic.in", "institution": "an .ac.in, .edu.in or .edu"}.get(
                org.kind, "an official (not free-mail) company")
            raise HTTPException(422, {"error": "domain_not_accepted",
                                      "message": f"Use {want} email address for a {org.kind}."})
        org.verified, org.verified_by, org.domain = True, f"Official email domain ({domain})", domain
    log_event(db, "poster", "org.verified", org.id, payload={"method": body.method, "kind": org.kind})
    db.commit()
    return poster(org)


def posters_by_id(db, ids: list[str]) -> dict[str, dict]:
    rows = db.scalars(select(m.Org).where(m.Org.id.in_(ids))).all()
    return {o.id: {k: v for k, v in poster(o).items() if k != "verified_by"} for o in rows}
