"""Projects (concept v3): poster kinds, pay, cause areas, volunteer interests/availability, hours, ratings, interviews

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

OLD_TYPES = "'volunteering', 'hackathon', 'competition', 'learning', 'freelance', 'internship', 'job'"
NEW_TYPES = OLD_TYPES + ", 'project'"
CAUSES = ("'education', 'environment', 'health', 'animal_welfare', 'disaster_relief', 'digital_inclusion', "
          "'community', 'arts_culture', 'sports'")


def upgrade() -> None:
    # orgs: who is posting, and how they were verified
    op.add_column("orgs", sa.Column("kind", sa.String(), server_default="ngo", nullable=False))
    op.add_column("orgs", sa.Column("verified_by", sa.Text(), nullable=True))
    op.create_check_constraint(op.f("ck_orgs_kind"), "orgs",
                               "kind IN ('government', 'ngo', 'institution', 'company', 'individual')")

    # opportunities: one listing type, the project
    op.drop_constraint(op.f("ck_opportunities_type"), "opportunities", type_="check")
    op.create_check_constraint(op.f("ck_opportunities_type"), "opportunities", f"type IN ({NEW_TYPES})")
    op.add_column("opportunities", sa.Column("pay_kind", sa.String(), server_default="unpaid", nullable=False))
    op.add_column("opportunities", sa.Column("pay_amount_inr", sa.Float(), nullable=True))
    op.add_column("opportunities", sa.Column("cause_area", sa.String(), nullable=True))
    op.add_column("opportunities", sa.Column("mode", sa.String(), server_default="onsite", nullable=False))
    op.add_column("opportunities", sa.Column("review_flags", postgresql.ARRAY(sa.String()), server_default="{}",
                                             nullable=False))
    op.create_check_constraint(op.f("ck_opportunities_pay_kind"), "opportunities",
                               "pay_kind IN ('unpaid', 'stipend', 'paid')")
    op.create_check_constraint(op.f("ck_opportunities_pay_stated"), "opportunities",
                               "pay_kind = 'unpaid' OR pay_amount_inr > 0")
    op.create_check_constraint(op.f("ck_opportunities_cause_area"), "opportunities",
                               f"cause_area IS NULL OR cause_area IN ({CAUSES})")
    op.create_check_constraint(op.f("ck_opportunities_mode"), "opportunities", "mode IN ('onsite', 'remote', 'hybrid')")

    # people: what matching uses besides skills
    op.add_column("people", sa.Column("state", sa.Text(), nullable=True))
    op.add_column("people", sa.Column("interests", postgresql.ARRAY(sa.String()), server_default="{}", nullable=False))
    op.add_column("people", sa.Column("availability", postgresql.JSONB(astext_type=sa.Text()), server_default="{}",
                                      nullable=False))
    op.add_column("people", sa.Column("travel_radius", sa.String(), server_default="district", nullable=False))
    op.create_check_constraint(op.f("ck_people_travel_radius"), "people",
                               "travel_radius IN ('district', 'state', 'remote_only')")

    op.add_column("applications", sa.Column("team_role", sa.String(), nullable=True))

    op.add_column("credentials", sa.Column("assurance", sa.String(), nullable=True))
    op.add_column("credentials", sa.Column("confirmed_by_kind", sa.String(), nullable=True))
    op.create_check_constraint(op.f("ck_credentials_assurance"), "credentials",
                               "assurance IS NULL OR assurance IN ('verified_poster', 'unverified_poster')")

    op.create_table(
        "hours_logs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("application_id", sa.String(), nullable=False),
        sa.Column("hours", sa.Float(), nullable=False),
        sa.Column("work_date", sa.Date(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("status", sa.String(), server_default="logged", nullable=False),
        sa.Column("confirmed_hours", sa.Float(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("logged_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("hours > 0 AND hours <= 24", name=op.f("ck_hours_logs_hours")),
        sa.CheckConstraint("status IN ('logged', 'confirmed', 'edited', 'rejected')", name=op.f("ck_hours_logs_status")),
        sa.ForeignKeyConstraint(["application_id"], ["applications.id"], name=op.f("fk_hours_logs_application_id_applications"),
                                ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hours_logs")),
    )
    op.create_index("ix_hours_logs_app", "hours_logs", ["application_id"])

    op.create_table(
        "poster_ratings",
        sa.Column("application_id", sa.String(), nullable=False),
        sa.Column("org_id", sa.String(), nullable=False),
        sa.Column("paid_on_time", sa.Boolean(), nullable=True),
        sa.Column("as_described", sa.Boolean(), nullable=False),
        sa.Column("felt_safe", sa.Boolean(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["application_id"], ["applications.id"],
                                name=op.f("fk_poster_ratings_application_id_applications"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["org_id"], ["orgs.id"], name=op.f("fk_poster_ratings_org_id_orgs")),
        sa.PrimaryKeyConstraint("application_id", name=op.f("pk_poster_ratings")),
    )
    op.create_index("ix_poster_ratings_org", "poster_ratings", ["org_id"])

    op.create_table(
        "interviews",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("person_id", sa.String(), nullable=False),
        sa.Column("opportunity_id", sa.String(), nullable=False),
        sa.Column("questions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("answers", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False),
        sa.Column("status", sa.String(), server_default="open", nullable=False),
        sa.Column("draft", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("application_id", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('open', 'drafted', 'applied', 'sent_to_parent', 'abandoned')",
                           name=op.f("ck_interviews_status")),
        sa.ForeignKeyConstraint(["person_id"], ["people.id"], name=op.f("fk_interviews_person_id_people"),
                                ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"],
                                name=op.f("fk_interviews_opportunity_id_opportunities")),
        sa.ForeignKeyConstraint(["application_id"], ["applications.id"],
                                name=op.f("fk_interviews_application_id_applications")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_interviews")),
    )
    op.create_index("ix_interviews_person", "interviews", ["person_id"])


def downgrade() -> None:
    op.drop_index("ix_interviews_person", table_name="interviews")
    op.drop_table("interviews")
    op.drop_index("ix_poster_ratings_org", table_name="poster_ratings")
    op.drop_table("poster_ratings")
    op.drop_index("ix_hours_logs_app", table_name="hours_logs")
    op.drop_table("hours_logs")

    op.drop_constraint(op.f("ck_credentials_assurance"), "credentials", type_="check")
    op.drop_column("credentials", "confirmed_by_kind")
    op.drop_column("credentials", "assurance")
    op.drop_column("applications", "team_role")

    op.drop_constraint(op.f("ck_people_travel_radius"), "people", type_="check")
    for col in ("travel_radius", "availability", "interests", "state"):
        op.drop_column("people", col)

    for ck in ("mode", "cause_area", "pay_stated", "pay_kind"):
        op.drop_constraint(op.f(f"ck_opportunities_{ck}"), "opportunities", type_="check")
    for col in ("review_flags", "mode", "cause_area", "pay_amount_inr", "pay_kind"):
        op.drop_column("opportunities", col)
    op.execute("DELETE FROM opportunities WHERE type = 'project'")
    op.drop_constraint(op.f("ck_opportunities_type"), "opportunities", type_="check")
    op.create_check_constraint(op.f("ck_opportunities_type"), "opportunities", f"type IN ({OLD_TYPES})")

    op.drop_constraint(op.f("ck_orgs_kind"), "orgs", type_="check")
    op.drop_column("orgs", "verified_by")
    op.drop_column("orgs", "kind")
