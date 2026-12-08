"""Give the demo ledger a history so the tamper test has a real chain to break.

  uv run python -m sevasetu.seed.ledger_history            (uses DATABASE_URL; idempotent)

Appends one `consent` entry per approved teen consent that has none yet, and one `contribution`
entry per verified-credential fact (first N). Commitments are hashes only; no personal data.
"""

import argparse

from sqlalchemy import func, select

from sevasetu.api.deps import ledger_append
from sevasetu.db import models as m
from sevasetu.db.base import make_session
from sevasetu.domain.records import LedgerKind
from sevasetu.engines import ledger


def run(db, n_contrib: int = 24) -> dict:
    if db.scalar(select(func.count()).select_from(m.LedgerEntryRow)):
        return {"skipped": "ledger already has entries"}
    consents = db.scalars(select(m.Consent).where(m.Consent.status == "approved", m.Consent.ledger_seq.is_(None))
                          .order_by(m.Consent.id)).all()
    for c in consents:
        e = ledger_append(db, LedgerKind.consent, ledger.sha256_hex(ledger.canonical(
            {"consent_id": c.id, "evidence": c.evidence or {}})))
        c.ledger_seq = e.seq
        db.flush()
    facts = db.scalars(select(m.Fact).where(m.Fact.source == "verified_credential").order_by(m.Fact.id)
                       .limit(n_contrib)).all()
    for f in facts:
        ledger_append(db, LedgerKind.contribution, ledger.sha256_hex(ledger.canonical(
            {"fact_id": f.id, "value": f.value, "evidence_ref": f.evidence_ref})))
        db.flush()
    db.commit()
    return {"consent_entries": len(consents), "contribution_entries": len(facts)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--contributions", type=int, default=24)
    a = ap.parse_args(argv)
    engine, sm = make_session()
    with sm() as db:
        print(run(db, a.contributions))
    engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
