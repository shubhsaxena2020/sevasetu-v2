"""volunteer projects: org kind, application window, requirements, skill levels, chat, contact requests

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

ORG_KINDS = "('government', 'psu', 'educational', 'ngo', 'csr', 'private')"
WINDOW = "('open', 'closed', 'ranked', 'filled')"


def upgrade() -> None:
    op.add_column("orgs", sa.Column("kind", sa.String(), server_default="ngo", nullable=False))
    op.add_column("orgs", sa.Column("verified_by", sa.Text(), nullable=True))
    op.add_column("orgs", sa.Column("city", sa.Text(), nullable=True))
    op.add_column("orgs", sa.Column("state", sa.Text(), nullable=True))
    op.create_check_constraint(op.f("ck_orgs_kind"), "orgs", f"kind IN {ORG_KINDS}")

    op.add_column("opportunities", sa.Column("window_status", sa.String(), server_default="open", nullable=False))
    op.add_column("opportunities", sa.Column("requirements", postgresql.JSONB(), server_default="{}", nullable=False))
    op.add_column("opportunities", sa.Column("slots", sa.Integer(), nullable=True))
    op.add_column("opportunities", sa.Column("ranked_at", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint(op.f("ck_opportunities_window_status"), "opportunities", f"window_status IN {WINDOW}")
    op.create_check_constraint(op.f("ck_opportunities_slots"), "opportunities", "slots IS NULL OR slots > 0")
    op.create_index("ix_opportunities_window", "opportunities", ["window_status", "valid_through"])

    op.add_column("people", sa.Column("state", sa.Text(), nullable=True))
    op.add_column("facts", sa.Column("level", sa.Integer(), nullable=True))
    op.create_check_constraint(op.f("ck_facts_level"), "facts", "level IS NULL OR level BETWEEN 1 AND 4")

    op.create_table(
        "messages",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("application_id", sa.String(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sender", sa.String(), nullable=False),
        sa.Column("sender_id", sa.String(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("flags", postgresql.ARRAY(sa.String()), server_default="{}", nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("sender IN ('poster', 'applicant', 'system')", name=op.f("ck_messages_sender")),
    )
    op.create_index("ix_messages_app_ts", "messages", ["application_id", "created_at"])

    op.create_table(
        "contact_requests",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("application_id", sa.String(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requested_by", sa.String(), nullable=False),
        sa.Column("fields", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("status", sa.String(), server_default="pending", nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ledger_seq", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('pending', 'approved', 'declined', 'revoked')",
                           name=op.f("ck_contact_requests_status")),
        sa.CheckConstraint("fields <@ ARRAY['phone', 'email', 'whatsapp']::varchar[]",
                           name=op.f("ck_contact_requests_fields")),
    )
    op.create_index("ix_contact_requests_app", "contact_requests", ["application_id"])


def downgrade() -> None:
    op.drop_table("contact_requests")
    op.drop_table("messages")
    op.drop_constraint(op.f("ck_facts_level"), "facts", type_="check")
    op.drop_column("facts", "level")
    op.drop_column("people", "state")
    op.drop_index("ix_opportunities_window", "opportunities")
    op.drop_constraint(op.f("ck_opportunities_slots"), "opportunities", type_="check")
    op.drop_constraint(op.f("ck_opportunities_window_status"), "opportunities", type_="check")
    for c in ("ranked_at", "slots", "requirements", "window_status"):
        op.drop_column("opportunities", c)
    op.drop_constraint(op.f("ck_orgs_kind"), "orgs", type_="check")
    for c in ("state", "city", "verified_by", "kind"):
        op.drop_column("orgs", c)
