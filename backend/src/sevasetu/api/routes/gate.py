"""Gate Room (PLAN E7): candidate rankers are judged against pre-registered gates; a human approves.

POST /gate/run                    admin: train + evaluate candidates A and B on SevaSim (~40 s), store model cards
GET  /gate/preregistered          the thresholds, shown before any run
GET  /gate/runs/{id}              a stored run ("latest" for the newest)
POST /gate/models/{id}/approve    admin: flip a candidate that passed every gate to live; a failing one is 409

Everything here is SIMULATED (SevaSim); every response says so.
"""

import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from sevasetu.db import models as m
from sevasetu.domain.records import LedgerKind
from sevasetu.engines import ledger
from sevasetu.learning import LABEL
from sevasetu.learning.gate import DEFAULT_SEEDS, PREREGISTERED, run_gate

from ..deps import DB, Caller, ledger_append, log_event, need

router = APIRouter(prefix="/gate", tags=["gate"])
TASK = "ranking"
SIM = {"simulated": True, "label": LABEL}


class RunIn(BaseModel):
    seeds: int = Field(len(DEFAULT_SEEDS), ge=1, le=10, description="number of simulator seeds (each ~7 s)")


def _models(cards) -> list[dict]:
    return [{"id": c.id, "candidate": c.body["candidate"], "status": c.status, "approver": c.approver,
             "passed": c.body["report"]["passed"], "failed_gates": c.body["report"]["failed_gates"],
             "report": c.body["report"]} for c in cards]


def _run_view(cards: list[m.ModelCardRow]) -> dict:
    run = cards[0].body["run"]
    return SIM | {"run_id": cards[0].body["run_id"], "created_at": cards[0].created_at.isoformat(),
                  "run": run, "models": _models(sorted(cards, key=lambda c: c.id))}


@router.get("/preregistered")
def preregistered() -> dict:
    return SIM | {"preregistered": PREREGISTERED,
                  "note": "Fixed before any run. A candidate must meet every gate to be approvable."}


@router.post("/run", status_code=201)
def run(body: RunIn, db: DB, caller: Caller) -> dict:
    need(caller, "admin")
    result = run_gate(tuple(range(body.seeds)))
    run_id = f"gr-{uuid.uuid4().hex[:10]}"
    run_info = {k: v for k, v in result.items() if k != "candidates"}
    for name, rep in result["candidates"].items():
        db.add(m.ModelCardRow(
            id=f"mc-{run_id}-{name}", task=TASK, status="shadow" if rep["passed"] else "rejected",
            body={"run_id": run_id, "candidate": name, "report": rep, "run": run_info, "simulated": True,
                  "label": LABEL, "train_window": f"simulator seeds {result['seeds']}, keyword-v0 logging policy"}))
    log_event(db, caller.sub, "gate.run", run_id, payload={
        "seeds": result["seeds"], "passed": {n: r["passed"] for n, r in result["candidates"].items()}})
    db.commit()
    return _run_view(list(db.scalars(select(m.ModelCardRow).where(m.ModelCardRow.body["run_id"].astext == run_id))))


@router.get("/runs/{run_id}")
def get_run(run_id: str, db: DB, caller: Caller) -> dict:
    need(caller, "admin")
    if run_id == "latest":
        last = db.scalars(select(m.ModelCardRow).where(m.ModelCardRow.task == TASK)
                          .order_by(m.ModelCardRow.created_at.desc(), m.ModelCardRow.id).limit(1)).first()
        if last is None:
            raise HTTPException(404, "no gate run yet")
        run_id = last.body["run_id"]
    cards = list(db.scalars(select(m.ModelCardRow).where(m.ModelCardRow.task == TASK,
                                                         m.ModelCardRow.body["run_id"].astext == run_id)))
    if not cards:
        raise HTTPException(404, "no such run")
    return _run_view(cards)


@router.post("/models/{model_id}/approve")
def approve(model_id: str, db: DB, caller: Caller) -> dict:
    need(caller, "admin")
    card = db.get(m.ModelCardRow, model_id)
    if card is None or card.task != TASK:
        raise HTTPException(404, "no such model")
    gates = card.body["report"]["gates"]
    failed = [k for k, g in gates.items() if not g["passed"]]  # re-derived from the stored gate results
    if failed or card.status == "rejected":
        raise HTTPException(409, {"error": "gate_failed", "failed_gates": failed,
                                  "message": "this candidate did not pass every pre-registered gate"})
    if card.status != "live":
        for old in db.scalars(select(m.ModelCardRow).where(m.ModelCardRow.task == TASK,
                                                           m.ModelCardRow.status == "live")):
            old.status = "shadow"
        card.status, card.approver = "live", caller.sub
        ledger_append(db, LedgerKind.decision, ledger.sha256_hex(ledger.canonical(
            {"model_card": card.id, "approver": caller.sub, "gates": {k: g["passed"] for k, g in gates.items()}})))
        log_event(db, caller.sub, "gate.approve", card.id, payload={"candidate": card.body["candidate"]})
        db.commit()
    return SIM | {"model": _models([card])[0]}
