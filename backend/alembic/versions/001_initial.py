"""Initial CareerPilot schema with pgvector."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    workpref = postgresql.ENUM(
        "remote", "hybrid", "onsite", "any", name="workpreference", create_type=False
    )
    seniority = postgresql.ENUM(
        "intern",
        "junior",
        "mid",
        "senior",
        "lead",
        "principal",
        "executive",
        name="senioritylevel",
        create_type=False,
    )
    resumelang = postgresql.ENUM("en", "he", name="resumelanguage", create_type=False)
    reqstatus = postgresql.ENUM(
        "matched", "unknown", "missing", name="requirementstatus", create_type=False
    )
    appstatus = postgresql.ENUM(
        "draft",
        "applied",
        "screening",
        "interview",
        "offer",
        "rejected",
        "withdrawn",
        "accepted",
        name="applicationstatus",
        create_type=False,
    )
    evidence = postgresql.ENUM(
        "resume", "github", "user_confirmation", name="evidencesource", create_type=False
    )
    interviewtype = postgresql.ENUM(
        "technical", "hr", "behavioral", "follow_up", name="interviewtype", create_type=False
    )
    notiftype = postgresql.ENUM(
        "new_job",
        "interview_reminder",
        "follow_up",
        "confirmation_needed",
        "system",
        name="notificationtype",
        create_type=False,
    )

    for enum in (
        workpref,
        seniority,
        resumelang,
        reqstatus,
        appstatus,
        evidence,
        interviewtype,
        notiftype,
    ):
        enum.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("hashed_password", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(255)),
        sa.Column("is_active", sa.Boolean(), default=True),
        sa.Column("is_verified", sa.Boolean(), default=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "job_sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("provider", sa.String(128), nullable=False),
        sa.Column("base_url", sa.String(1024), nullable=False),
        sa.Column("company_name", sa.String(255)),
        sa.Column("is_active", sa.Boolean(), default=True),
        sa.Column("last_fetched_at", sa.DateTime(timezone=True)),
        sa.Column("config", postgresql.JSONB(), server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_job_sources_provider", "job_sources", ["provider"])

    op.create_table(
        "candidate_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), unique=True),
        sa.Column("github_url", sa.String(512)),
        sa.Column("preferred_job_titles", postgresql.JSONB(), server_default="[]"),
        sa.Column("preferred_locations", postgresql.JSONB(), server_default="[]"),
        sa.Column("work_preference", workpref, server_default="any"),
        sa.Column("seniority", seniority),
        sa.Column("preferred_industries", postgresql.JSONB(), server_default="[]"),
        sa.Column("languages", postgresql.JSONB(), server_default="[]"),
        sa.Column("companies_to_follow", postgresql.JSONB(), server_default="[]"),
        sa.Column("personal_info", postgresql.JSONB(), server_default="{}"),
        sa.Column("summary_en", sa.Text()),
        sa.Column("summary_he", sa.Text()),
        sa.Column("structured_profile", postgresql.JSONB(), server_default="{}"),
        sa.Column("onboarding_completed", sa.Boolean(), server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("job_sources.id", ondelete="SET NULL")),
        sa.Column("external_id", sa.String(512)),
        sa.Column("company", sa.String(255), nullable=False),
        sa.Column("title", sa.String(512), nullable=False),
        sa.Column("location", sa.String(512)),
        sa.Column("url", sa.String(2048), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("responsibilities", postgresql.JSONB(), server_default="[]"),
        sa.Column("required_skills", postgresql.JSONB(), server_default="[]"),
        sa.Column("preferred_skills", postgresql.JSONB(), server_default="[]"),
        sa.Column("seniority", sa.String(64)),
        sa.Column("keywords", postgresql.JSONB(), server_default="[]"),
        sa.Column("technologies", postgresql.JSONB(), server_default="[]"),
        sa.Column("structured_data", postgresql.JSONB(), server_default="{}"),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("source_name", sa.String(128)),
        sa.Column("embedding", Vector(1536)),
        sa.Column("is_active", sa.Boolean(), server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_jobs_company", "jobs", ["company"])
    op.create_index("ix_jobs_title", "jobs", ["title"])
    op.create_index("ix_jobs_external_id", "jobs", ["external_id"])

    op.create_table(
        "resumes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("language", resumelang, nullable=False),
        sa.Column("original_filename", sa.String(512), nullable=False),
        sa.Column("storage_key", sa.String(1024), nullable=False),
        sa.Column("content_type", sa.String(128), nullable=False),
        sa.Column("raw_text", sa.Text()),
        sa.Column("parsed_data", postgresql.JSONB(), server_default="{}"),
        sa.Column("embedding", Vector(1536)),
        sa.Column("is_original", sa.Boolean(), server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "language", "is_original", name="uq_user_original_resume_lang"),
    )
    op.create_index("ix_resumes_user_id", "resumes", ["user_id"])

    op.create_table(
        "github_repositories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("profile_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE")),
        sa.Column("github_id", sa.Integer()),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(512), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("html_url", sa.String(1024), nullable=False),
        sa.Column("language", sa.String(128)),
        sa.Column("languages", postgresql.JSONB(), server_default="{}"),
        sa.Column("topics", postgresql.JSONB(), server_default="[]"),
        sa.Column("frameworks", postgresql.JSONB(), server_default="[]"),
        sa.Column("libraries", postgresql.JSONB(), server_default="[]"),
        sa.Column("technologies", postgresql.JSONB(), server_default="[]"),
        sa.Column("readme_excerpt", sa.Text()),
        sa.Column("stars", sa.Integer(), server_default="0"),
        sa.Column("forks", sa.Integer(), server_default="0"),
        sa.Column("is_fork", sa.Boolean(), server_default="false"),
        sa.Column("analyzed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_github_repositories_profile_id", "github_repositories", ["profile_id"])

    op.create_table(
        "candidate_facts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("profile_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE")),
        sa.Column("category", sa.String(128), nullable=False),
        sa.Column("key", sa.String(255), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("evidence_source", evidence, nullable=False),
        sa.Column("evidence_ref", sa.String(1024)),
        sa.Column("confidence", sa.Float(), server_default="1"),
        sa.Column("user_confirmed", sa.Boolean(), server_default="false"),
        sa.Column("embedding", Vector(1536)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_candidate_facts_profile_id", "candidate_facts", ["profile_id"])
    op.create_index("ix_candidate_facts_category", "candidate_facts", ["category"])

    op.create_table(
        "skills",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("profile_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE")),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("category", sa.String(128)),
        sa.Column("proficiency", sa.String(64)),
        sa.Column("years", sa.Float()),
        sa.Column("evidence_source", evidence, nullable=False),
        sa.Column("evidence_ref", sa.String(1024)),
        sa.Column("user_confirmed", sa.Boolean(), server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("profile_id", "name", name="uq_profile_skill"),
    )
    op.create_index("ix_skills_profile_id", "skills", ["profile_id"])
    op.create_index("ix_skills_name", "skills", ["name"])

    op.create_table(
        "projects",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("profile_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE")),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("technologies", postgresql.JSONB(), server_default="[]"),
        sa.Column("url", sa.String(1024)),
        sa.Column("github_repo_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("github_repositories.id", ondelete="SET NULL")),
        sa.Column("evidence_source", evidence, nullable=False),
        sa.Column("user_confirmed", sa.Boolean(), server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_projects_profile_id", "projects", ["profile_id"])

    op.create_table(
        "resume_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("base_resume_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("resumes.id", ondelete="SET NULL")),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("jobs.id", ondelete="SET NULL")),
        sa.Column("version_label", sa.String(255), nullable=False),
        sa.Column("content", postgresql.JSONB(), server_default="{}"),
        sa.Column("differences", postgresql.JSONB(), server_default="{}"),
        sa.Column("pdf_storage_key", sa.String(1024)),
        sa.Column("docx_storage_key", sa.String(1024)),
        sa.Column("generated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_resume_versions_user_id", "resume_versions", ["user_id"])

    op.create_table(
        "job_requirements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("jobs.id", ondelete="CASCADE")),
        sa.Column("requirement_text", sa.Text(), nullable=False),
        sa.Column("category", sa.String(128), server_default="skill"),
        sa.Column("is_required", sa.Boolean(), server_default="true"),
        sa.Column("status", reqstatus),
        sa.Column("evidence_note", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_job_requirements_job_id", "job_requirements", ["job_id"])

    op.create_table(
        "job_matches",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("jobs.id", ondelete="CASCADE")),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("breakdown", postgresql.JSONB(), server_default="{}"),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("keyword_analysis", postgresql.JSONB(), server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "job_id", name="uq_user_job_match"),
    )
    op.create_index("ix_job_matches_user_id", "job_matches", ["user_id"])
    op.create_index("ix_job_matches_job_id", "job_matches", ["job_id"])

    op.create_table(
        "applications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("jobs.id", ondelete="SET NULL")),
        sa.Column("resume_version_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("resume_versions.id", ondelete="SET NULL")),
        sa.Column("application_date", sa.Date()),
        sa.Column("job_title", sa.String(512), nullable=False),
        sa.Column("company", sa.String(255), nullable=False),
        sa.Column("location", sa.String(512)),
        sa.Column("job_url", sa.String(2048)),
        sa.Column("match_score", sa.Float()),
        sa.Column("notes", sa.Text()),
        sa.Column("status", appstatus, server_default="draft"),
        sa.Column("source", sa.String(128)),
        sa.Column("next_follow_up_date", sa.Date()),
        sa.Column("recruiter_contact", sa.String(512)),
        sa.Column("interview_date", sa.DateTime(timezone=True)),
        sa.Column("result", sa.String(255)),
        sa.Column("published_date", sa.DateTime(timezone=True)),
        sa.Column("first_seen_date", sa.DateTime(timezone=True)),
        sa.Column("sheets_synced_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_applications_user_id", "applications", ["user_id"])

    op.create_table(
        "interview_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("jobs.id", ondelete="SET NULL")),
        sa.Column("interview_type", interviewtype, nullable=False),
        sa.Column("status", sa.String(64), server_default="active"),
        sa.Column("questions", postgresql.JSONB(), server_default="[]"),
        sa.Column("final_report", postgresql.JSONB()),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_interview_sessions_user_id", "interview_sessions", ["user_id"])

    op.create_table(
        "interview_answers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("interview_sessions.id", ondelete="CASCADE")),
        sa.Column("question_index", sa.Integer(), nullable=False),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("answer_text", sa.Text(), nullable=False),
        sa.Column("evaluation", postgresql.JSONB(), server_default="{}"),
        sa.Column("feedback", sa.Text()),
        sa.Column("score", sa.Float()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_interview_answers_session_id", "interview_answers", ["session_id"])

    op.create_table(
        "notifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("type", notiftype, nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("payload", postgresql.JSONB(), server_default="{}"),
        sa.Column("is_read", sa.Boolean(), server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])

    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("entity_type", sa.String(128), nullable=False),
        sa.Column("entity_id", sa.String(64)),
        sa.Column("action", sa.String(128), nullable=False),
        sa.Column("original_text", sa.Text()),
        sa.Column("modified_text", sa.Text()),
        sa.Column("evidence_source", sa.String(128)),
        sa.Column("ai_model", sa.String(128)),
        sa.Column("user_approved", sa.Boolean()),
        sa.Column("metadata", postgresql.JSONB(), server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_audit_logs_entity_type", "audit_logs", ["entity_type"])


def downgrade() -> None:
    for table in [
        "audit_logs",
        "notifications",
        "interview_answers",
        "interview_sessions",
        "applications",
        "job_matches",
        "job_requirements",
        "resume_versions",
        "projects",
        "skills",
        "candidate_facts",
        "github_repositories",
        "resumes",
        "jobs",
        "candidate_profiles",
        "job_sources",
        "users",
    ]:
        op.drop_table(table)

    for name in [
        "notificationtype",
        "interviewtype",
        "evidencesource",
        "applicationstatus",
        "requirementstatus",
        "resumelanguage",
        "senioritylevel",
        "workpreference",
    ]:
        sa.Enum(name=name).drop(op.get_bind(), checkfirst=True)
