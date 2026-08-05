"""complete application tracker

Revision ID: 002_application_tracker
Revises: 001_initial
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "002_application_tracker"
down_revision = "001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for value in (
        "saved", "preparing", "recruiter_contact", "phone_screen",
        "technical_interview", "home_assignment", "final_interview", "closed",
    ):
        op.execute(f"ALTER TYPE applicationstatus ADD VALUE IF NOT EXISTS '{value}'")
    op.add_column("applications", sa.Column("match_score_100", sa.Float(), nullable=True))
    op.add_column("applications", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_applications_deleted_at", "applications", ["deleted_at"])
    op.execute("UPDATE applications SET application_date = created_at::date WHERE application_date IS NULL")
    op.alter_column("applications", "application_date", nullable=False)
    op.execute("UPDATE applications SET match_score_100 = match_score * 10 WHERE match_score IS NOT NULL")
    op.create_table(
        "application_status_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("application_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("previous_status", sa.String(50)),
        sa.Column("new_status", sa.String(50), nullable=False),
        sa.Column("note", sa.Text()),
        sa.Column("changed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_application_status_history_application_id", "application_status_history", ["application_id"])


def downgrade() -> None:
    op.drop_table("application_status_history")
    op.drop_index("ix_applications_deleted_at", table_name="applications")
    op.drop_column("applications", "deleted_at")
    op.drop_column("applications", "match_score_100")
    op.alter_column("applications", "application_date", nullable=True)
