"""Postgres integration tests. Skipped unless DATABASE_URL is set (run on the build box).

They need a migrated database (`alembic upgrade head`) and clean up after themselves.
"""

import json
import os
import uuid
from datetime import date

import pytest

pytestmark = pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="no DATABASE_URL")

sa = pytest.importorskip("sqlalchemy")
from sqlalchemy import text  # noqa: E402
from sqlalchemy.exc import DBAPIError, IntegrityError  # noqa: E402

from sevasetu.db.base import make_session  # noqa: E402


@pytest.fixture()
def db():
    engine, Session = make_session()
    with engine.connect() as conn:
        tx = conn.begin()
        yield conn
        tx.rollback()
    engine.dispose()


def _id():
    return uuid.uuid4().hex[:12]


def seed_opp(conn, **over):
    src, org, oid = _id(), _id(), _id()
    conn.execute(text("INSERT INTO sources (id, lane) VALUES (:i, 'native')"), {"i": src})
    conn.execute(text("INSERT INTO orgs (id, name) VALUES (:i, 'Org')"), {"i": org})
    row = {"id": oid, "type": "job", "lane": "native", "source_id": src, "org_id": org, "title": "Warehouse helper",
           "description_md": "Lift boxes", "min_age": 15, "hazardous": False, "apply": json.dumps({"mode": "native"})}
    row.update(over)
    conn.execute(text(
        "INSERT INTO opportunities (id, type, lane, source_id, org_id, title, description_md, min_age, hazardous, apply) "
        "VALUES (:id, :type, :lane, :source_id, :org_id, :title, :description_md, :min_age, :hazardous, "
        "CAST(:apply AS jsonb))"), row)
    return oid


def expect_reject(conn, fn):
    sp = conn.begin_nested()
    with pytest.raises((IntegrityError, DBAPIError)):
        fn()
    sp.rollback()


def test_hazardous_needs_18_and_external_lanes_link_out(db):
    expect_reject(db, lambda: seed_opp(db, hazardous=True, min_age=15))
    expect_reject(db, lambda: seed_opp(db, lane="licensed"))
    assert seed_opp(db, hazardous=True, min_age=18)


def test_weighted_search_vector_is_generated(db):
    oid = seed_opp(db, title="Python tutor", description_md="Teach basics on weekends")
    hit = db.execute(text("SELECT id FROM opportunities WHERE search @@ plainto_tsquery('english', 'python weekend') "
                          "AND id = :i"), {"i": oid}).scalar()
    assert hit == oid


def test_no_full_aadhaar_and_human_only_decline(db):
    pid = _id()
    db.execute(text("INSERT INTO people (id, dob) VALUES (:i, :d)"), {"i": pid, "d": date(2010, 6, 1)})
    expect_reject(db, lambda: db.execute(text(
        "INSERT INTO consents (id, teen_id, parent_check) VALUES (:c, :p, CAST(:j AS jsonb))"),
        {"c": _id(), "p": pid, "j": json.dumps({"masked_number": "123456789012"})}))
    for bad in ({"masked_number": "XXXX-XXXX-9012", "note": "1234 5678 9012"}, {"masked_number": "1234-5678-9012"},
                {"masked_number": "XXXX-9012"}):
        expect_reject(db, lambda bad=bad: db.execute(text(
            "INSERT INTO consents (id, teen_id, teen_check) VALUES (:c, :p, CAST(:j AS jsonb))"),
            {"c": _id(), "p": pid, "j": json.dumps(bad)}))
    # a sha256 with a long digit run inside it is fine
    db.execute(text("INSERT INTO consents (id, teen_id, parent_check) VALUES (:c, :p, CAST(:j AS jsonb))"),
               {"c": _id(), "p": pid, "j": json.dumps({"masked_number": "XXXX-XXXX-9012", "dob": "1980-01-01",
                                                       "payload_hash": "ab" + "123456789012345" + "cd" * 24})})
    oid, aid = seed_opp(db), _id()
    db.execute(text("INSERT INTO applications (id, person_id, opportunity_id, idempotency_key, mode) "
                    "VALUES (:a, :p, :o, :k, 'auto')"), {"a": aid, "p": pid, "o": oid, "k": uuid.uuid4().hex})
    expect_reject(db, lambda: db.execute(text(
        "INSERT INTO application_transitions (application_id, frm, \"to\", actor) "
        "VALUES (:a, 'viewed', 'declined', 'career_agent')"), {"a": aid}))
    db.execute(text("INSERT INTO application_transitions (application_id, frm, \"to\", actor, reason) "
                    "VALUES (:a, 'viewed', 'declined', 'poster', 'role_filled')"), {"a": aid})
    # the same idempotency key cannot create a second application
    key = db.execute(text("SELECT idempotency_key FROM applications WHERE id = :a"), {"a": aid}).scalar()
    expect_reject(db, lambda: db.execute(text(
        "INSERT INTO applications (id, person_id, opportunity_id, idempotency_key, mode) "
        "VALUES (:a, :p, :o, :k, 'auto')"), {"a": _id(), "p": pid, "o": oid, "k": key}))


def test_ledger_and_events_are_append_only(db):
    seq = db.execute(text("SELECT coalesce(max(seq), 0) + 1 FROM ledger_entries")).scalar()
    db.execute(text("INSERT INTO ledger_entries (seq, prev_hash, entry_hash, kind, commitment, ts) "
                    "VALUES (:s, :p, :h, 'consent', :c, now())"),
               {"s": seq, "p": "0" * 64, "h": uuid.uuid4().hex * 2, "c": "a" * 64})
    expect_reject(db, lambda: db.execute(text("UPDATE ledger_entries SET commitment = :c WHERE seq = :s"),
                                         {"c": "b" * 64, "s": seq}))
    expect_reject(db, lambda: db.execute(text("DELETE FROM ledger_entries WHERE seq = :s"), {"s": seq}))
    eid = _id()
    db.execute(text("INSERT INTO events (id, actor, kind, subject_id) VALUES (:i, 'system', 'test', 'x')"), {"i": eid})
    expect_reject(db, lambda: db.execute(text("DELETE FROM events WHERE id = :i"), {"i": eid}))


def test_models_match_migration():
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    from sevasetu.db import models  # noqa: F401  (registers tables)
    from sevasetu.db.base import Base

    engine, _ = make_session()
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    engine.dispose()
    assert diff == []
