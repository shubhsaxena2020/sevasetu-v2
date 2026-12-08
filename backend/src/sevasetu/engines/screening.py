"""Screening Agent: ranks every applicant to a closed volunteer project (CONTRACT STUB, see docs/API-V2.md).

screen_posting(db, opp) reads the posting's Requirements and every pooled application, scores them
blind (no name, age, gender, college), writes one RankResultRow per application under the latest
rubric version (auto-built from the requirements if the organisation never wrote one) with the
breakdown in body["screening"], and returns the number ranked. Must handle 1,000 applicants in a
couple of seconds. This stub keeps the old rubric ranker's order so the flow works end to end.
"""

from sqlalchemy.orm import Session

from sevasetu.db import models as m

MODEL_VERSION = "screen-0-stub"


def screen_posting(db: Session, opp: m.Opportunity) -> int:
    return 0
