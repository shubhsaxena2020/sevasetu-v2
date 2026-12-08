"""Hours and private poster ratings (concept v3).

The volunteer logs hours on an accepted application; the posting org confirms, edits or rejects each entry; only
confirmed (and edited) hours reach a credential. Ratings are private: only admins ever read them.
"""

from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from sevasetu import clock
from sevasetu.db import models as m
from sevasetu.engines import ranker

from .. import convert
from ..deps import DB, Caller, log_event, need

router = APIRouter(tags=["hours"])
COUNTED = ("confirmed", "edited")


def entry(h: m.HoursLog) -> dict:
    return {"id": h.id, "hours": h.hours, "note": h.note, "date": h.work_date, "status": h.status,
            "confirmed_hours": h.confirmed_hours, "reason": h.reason}


def confirmed_total(entries: list[m.HoursLog]) -> float:
    return round(sum(h.confirmed_hours or 0 for h in entries if h.status in COUNTED), 2)


def _entries(db, app_id: str) -> list[m.HoursLog]:
    return list(db.scalars(select(m.HoursLog).where(m.HoursLog.application_id == app_id)
                           .order_by(m.HoursLog.work_date.nulls_last(), m.HoursLog.id)).all())


def _is_posting_org(caller, opp: m.Opportunity) -> bool:
    return caller.role in ("poster", "organiser") and caller.org_id == opp.org_id


def _app_and_opp(db, app_id: str) -> tuple[m.Application, m.Opportunity]:
    row = db.get(m.Application, app_id)
    if row is None:
        raise HTTPException(404, "no such application")
    return row, db.get(m.Opportunity, row.opportunity_id)


@router.get("/applications/{app_id}/hours")
def list_hours(app_id: str, db: DB, caller: Caller) -> dict:
    row, opp = _app_and_opp(db, app_id)
    if not ((caller.role == "person" and caller.sub == row.person_id) or _is_posting_org(caller, opp)):
        raise HTTPException(403, "not your application")
    es = _entries(db, app_id)
    return {"entries": [entry(h) for h in es], "confirmed_total": confirmed_total(es)}


class HoursIn(BaseModel):
    hours: float = Field(gt=0, le=24)
    date: date
    note: str | None = Field(None, max_length=500)


@router.post("/applications/{app_id}/hours", status_code=201)
def log_hours(app_id: str, body: HoursIn, db: DB, caller: Caller) -> dict:
    need(caller, "person")
    row, _ = _app_and_opp(db, app_id)
    if row.person_id != caller.sub:
        raise HTTPException(403, "not your application")
    if row.state != "accepted":
        raise HTTPException(409, {"error": "hours_not_accepted",
                                  "message": "You can log hours once the poster has accepted you."})
    h = m.HoursLog(application_id=app_id, hours=body.hours, work_date=body.date, note=body.note, status="logged",
                   logged_at=clock.now())
    db.add(h)
    db.flush()
    log_event(db, "applicant", "hours.logged", app_id, db.get(m.Person, row.person_id),
              {"hours": body.hours, "log_id": h.id})
    out = entry(h)
    db.commit()
    return out


@router.get("/postings/{opp_id}/hours")
def posting_hours(opp_id: str, db: DB, caller: Caller) -> dict:
    need(caller, "poster", "organiser")
    opp = db.get(m.Opportunity, opp_id)
    if opp is None:
        raise HTTPException(404, "no such posting")
    if opp.org_id != caller.org_id:
        raise HTTPException(403, "not your organisation's posting")
    rubric = convert.latest_rubric(db, opp.id)
    version = rubric.version if rubric else 1  # the alias the ranking screen shows for this posting
    apps = db.scalars(select(m.Application).where(m.Application.opportunity_id == opp.id,
                                                  m.Application.state == "accepted")
                      .order_by(m.Application.created_at, m.Application.id)).all()
    # No API gives posters a volunteer's name (identity stays in the encrypted vault), so name stays null.
    return {"volunteers": [{"application_id": a.id, "alias": ranker.alias(a.id, version), "name": None,
                            "entries": [entry(h) for h in _entries(db, a.id)]} for a in apps]}


class DecideIn(BaseModel):
    action: Literal["confirm", "edit", "reject"]
    hours: float | None = Field(None, gt=0, le=24)
    reason: str | None = Field(None, max_length=500)


@router.post("/hours/{log_id}/decide")
def decide_hours(log_id: int, body: DecideIn, db: DB, caller: Caller) -> dict:
    need(caller, "poster", "organiser")
    h = db.get(m.HoursLog, log_id)
    if h is None:
        raise HTTPException(404, "no such hours entry")
    row, opp = _app_and_opp(db, h.application_id)
    if opp.org_id != caller.org_id:
        raise HTTPException(403, "not your organisation's posting")
    if body.action == "edit" and body.hours is None:
        raise HTTPException(422, {"error": "hours_required", "message": "Say how many hours you are confirming."})
    if body.action == "reject" and not (body.reason or "").strip():
        raise HTTPException(422, {"error": "reason_required", "message": "Give a reason for rejecting these hours."})
    if body.action == "confirm":
        h.status, h.confirmed_hours, h.reason = "confirmed", h.hours, None
    elif body.action == "edit":
        h.status, h.confirmed_hours, h.reason = "edited", body.hours, body.reason
    else:
        h.status, h.confirmed_hours, h.reason = "rejected", None, body.reason
    h.decided_at = clock.now()
    log_event(db, "poster", f"hours.{body.action}", row.id, db.get(m.Person, row.person_id),
              {"log_id": h.id, "logged": h.hours, "confirmed": h.confirmed_hours})
    out = entry(h)
    db.commit()
    return out


class RatingIn(BaseModel):
    paid_on_time: bool | None = None
    as_described: bool
    felt_safe: bool
    note: str | None = Field(None, max_length=1000)


@router.post("/applications/{app_id}/rating")
def rate_poster(app_id: str, body: RatingIn, db: DB, caller: Caller) -> dict:
    """Private. Never shown to the poster; admins see repeated bad answers in the review queue."""
    need(caller, "person")
    row, opp = _app_and_opp(db, app_id)
    if row.person_id != caller.sub:
        raise HTTPException(403, "not your application")
    if row.state != "accepted":
        raise HTTPException(409, {"error": "rating_not_allowed",
                                  "message": "You can rate a poster once you have been accepted onto the project."})
    if db.get(m.PosterRating, app_id) is not None:
        raise HTTPException(409, {"error": "already_rated", "message": "You have already rated this poster."})
    paid = opp.pay_kind != "unpaid"
    if paid and body.paid_on_time is None:
        raise HTTPException(422, {"error": "paid_on_time_required",
                                  "message": "Say whether you were paid on time for this stipend or paid project."})
    if not paid and body.paid_on_time is not None:
        raise HTTPException(422, {"error": "paid_on_time_not_applicable",
                                  "message": "This project was unpaid, so there is nothing to rate on payment."})
    db.add(m.PosterRating(application_id=app_id, org_id=opp.org_id, paid_on_time=body.paid_on_time,
                          as_described=body.as_described, felt_safe=body.felt_safe, note=body.note))
    log_event(db, "applicant", "poster.rated", app_id, db.get(m.Person, row.person_id))
    db.commit()
    return {"ok": True}
