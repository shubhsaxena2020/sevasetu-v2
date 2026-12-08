"""Run the Gate Room evaluation once and store its model cards, so the demo opens with results.

  uv run python -m sevasetu.seed.gate_run        (uses DATABASE_URL; ~40-60 s; skips if a run exists)

Same cards the admin's POST /gate/run writes, minus the audit event (there is no caller here).
"""

import uuid

from sqlalchemy import select

from sevasetu.api.routes.gate import TASK
from sevasetu.db import models as m
from sevasetu.db.base import make_session
from sevasetu.learning import LABEL
from sevasetu.learning.gate import DEFAULT_SEEDS, run_gate


def run(url: str | None = None) -> str:
    _, SM = make_session(url)
    with SM.begin() as db:
        if db.scalars(select(m.ModelCardRow.id).where(m.ModelCardRow.task == TASK).limit(1)).first():
            return "exists"
        result = run_gate(tuple(range(len(DEFAULT_SEEDS))))
        run_id = f"gr-{uuid.uuid4().hex[:10]}"
        run_info = {k: v for k, v in result.items() if k != "candidates"}
        for name, rep in result["candidates"].items():
            db.add(m.ModelCardRow(
                id=f"mc-{run_id}-{name}", task=TASK, status="shadow" if rep["passed"] else "rejected",
                body={"run_id": run_id, "candidate": name, "report": rep, "run": run_info, "simulated": True,
                      "label": LABEL, "train_window": f"SevaSim seeds {result['seeds']}, keyword-v0 logging policy"}))
    return run_id


if __name__ == "__main__":
    print("gate run stored:", run())
