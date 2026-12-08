"""Eval dashboard feed (PLAN E11): the numbers the pitch claims, each with n, method and label.

GET  /eval/latest   the last stored run (aggregate numbers only, no personal data)
POST /eval/run      admin: run the whole suite (about 10 s, single process) and store it

Results live in a file (SEVASETU_EVAL_OUT, default backend/eval_out), never in the database, so running
the eval cannot write to the demo DB. The API never makes live LLM calls: the cost block is estimated here;
run the CLI with SEVASETU_LLM=live for real numbers.
"""

import json
import os
import threading
from pathlib import Path

from fastapi import APIRouter, HTTPException

from sevasetu.eval import run_all

from ..deps import Caller, need

router = APIRouter(prefix="/eval", tags=["eval"])
_lock = threading.Lock()


def out_dir() -> Path:
    return Path(os.environ.get("SEVASETU_EVAL_OUT") or Path(__file__).resolve().parents[4] / "eval_out")


def _with_summary(res: dict) -> dict:
    rows = run_all.summary_rows(res)
    return res | {"summary": [dict(zip(("metric", "value", "n", "label"), r)) for r in rows]}


@router.get("/latest")
def latest() -> dict:
    p = out_dir() / "results.json"
    if not p.exists():
        raise HTTPException(404, "no eval run yet; POST /eval/run as admin or run the CLI")
    return _with_summary(json.loads(p.read_text(encoding="utf-8")))


@router.post("/run", status_code=201)
def run(caller: Caller) -> dict:
    need(caller, "admin")
    if not _lock.acquire(blocking=False):
        raise HTTPException(409, "an eval run is already in progress")
    try:
        res = run_all.run_all(out_dir(), live=False)
    finally:
        _lock.release()
    return _with_summary(res)
