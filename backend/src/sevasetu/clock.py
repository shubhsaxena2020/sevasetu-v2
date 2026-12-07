"""One clock for the whole app. SEVASETU_NOW pins it (the seeded demo world is set on 9 Dec 2026, 10:00 IST)."""

import os
from datetime import UTC, date, datetime


def now() -> datetime:
    pinned = os.environ.get("SEVASETU_NOW")
    if pinned:
        dt = datetime.fromisoformat(pinned)
        return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    return datetime.now(UTC)


def today() -> date:
    return now().date()
