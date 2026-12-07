"""Consent Aadhaar guard: exact masked format, and no 4-4-4 digit run outside hex hashes

Revision ID: 0002
Revises: 0001
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

NEW = "(parent_check IS NULL OR parent_check->>'masked_number' ~ '^XXXX-XXXX-[0-9]{4}$') AND (teen_check IS NULL OR teen_check->>'masked_number' ~ '^XXXX-XXXX-[0-9]{4}$') AND (coalesce(parent_check::text, '') || ' ' || coalesce(teen_check::text, '')) !~ '(^|[^0-9a-fA-F])[0-9]{4}[ -]?[0-9]{4}[ -]?[0-9]{4}([^0-9a-fA-F]|$)'"
OLD = "coalesce(parent_check::text, '') !~ '[0-9]{12}' AND coalesce(teen_check::text, '') !~ '[0-9]{12}'"


def upgrade() -> None:
    op.drop_constraint(op.f("ck_consents_no_full_aadhaar"), "consents", type_="check")
    op.create_check_constraint(op.f("ck_consents_no_full_aadhaar"), "consents", NEW)


def downgrade() -> None:
    op.drop_constraint(op.f("ck_consents_no_full_aadhaar"), "consents", type_="check")
    op.create_check_constraint(op.f("ck_consents_no_full_aadhaar"), "consents", OLD)
