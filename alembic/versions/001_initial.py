"""
Initial database schema migration.

Revision ID: 001_initial
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── users ──────────────────────────────────────────────────────────────────
    op.create_table(
        "users",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.Column("hashed_password", sa.String(255), nullable=False),
        sa.Column("is_active", sa.Boolean(), default=True, nullable=False),
        sa.Column("is_superuser", sa.Boolean(), default=False, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), onupdate=sa.func.now()),
    )
    op.create_index("ix_users_email", "users", ["email"])

    # ── resumes ────────────────────────────────────────────────────────────────
    op.create_table(
        "resumes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("filename", sa.String(512), nullable=False),
        sa.Column("file_type", sa.String(10), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("storage_path", sa.String(1024), nullable=False),
        sa.Column("raw_text", sa.Text()),
        sa.Column("ocr_used", sa.Boolean(), default=False),
        sa.Column("parse_status", sa.String(20), default="pending"),
        sa.Column("parse_error", sa.Text()),
        sa.Column("candidate_name", sa.String(255)),
        sa.Column("candidate_email", sa.String(255)),
        sa.Column("candidate_phone", sa.String(50)),
        sa.Column("candidate_location", sa.String(255)),
        sa.Column("candidate_linkedin", sa.String(512)),
        sa.Column("candidate_github", sa.String(512)),
        sa.Column("skills", sa.JSON()),
        sa.Column("experience", sa.JSON()),
        sa.Column("education", sa.JSON()),
        sa.Column("certifications", sa.JSON()),
        sa.Column("languages", sa.JSON()),
        sa.Column("total_experience_months", sa.Integer(), default=0),
        sa.Column("seniority_level", sa.String(50)),
        sa.Column("overall_score", sa.Float()),
        sa.Column("skills_score", sa.Float()),
        sa.Column("experience_score", sa.Float()),
        sa.Column("education_score", sa.Float()),
        sa.Column("format_score", sa.Float()),
        sa.Column("ats_score", sa.Float()),
        sa.Column("score_breakdown", sa.JSON()),
        sa.Column("embedding_id", sa.String(128)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), onupdate=sa.func.now()),
    )
    op.create_index("ix_resumes_owner_id", "resumes", ["owner_id"])

    # ── jobs ───────────────────────────────────────────────────────────────────
    op.create_table(
        "jobs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(512), nullable=False),
        sa.Column("company", sa.String(255)),
        sa.Column("location", sa.String(255)),
        sa.Column("remote", sa.Boolean(), default=False),
        sa.Column("employment_type", sa.String(50)),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("requirements", sa.Text()),
        sa.Column("responsibilities", sa.Text()),
        sa.Column("required_skills", sa.JSON()),
        sa.Column("preferred_skills", sa.JSON()),
        sa.Column("min_experience_years", sa.Float()),
        sa.Column("max_experience_years", sa.Float()),
        sa.Column("education_requirement", sa.String(100)),
        sa.Column("seniority_level", sa.String(50)),
        sa.Column("salary_min", sa.Integer()),
        sa.Column("salary_max", sa.Integer()),
        sa.Column("salary_currency", sa.String(10), default="USD"),
        sa.Column("embedding_id", sa.String(128)),
        sa.Column("is_active", sa.Boolean(), default=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), onupdate=sa.func.now()),
    )
    op.create_index("ix_jobs_owner_id", "jobs", ["owner_id"])
    op.create_index("ix_jobs_title", "jobs", ["title"])

    # ── resume_job_matches ─────────────────────────────────────────────────────
    op.create_table(
        "resume_job_matches",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("resume_id", sa.String(36), sa.ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.String(36), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("overall_similarity", sa.Float(), nullable=False),
        sa.Column("semantic_similarity", sa.Float()),
        sa.Column("skill_overlap_score", sa.Float()),
        sa.Column("experience_match_score", sa.Float()),
        sa.Column("education_match_score", sa.Float()),
        sa.Column("keyword_match_score", sa.Float()),
        sa.Column("matched_skills", sa.JSON()),
        sa.Column("missing_skills", sa.JSON()),
        sa.Column("extra_skills", sa.JSON()),
        sa.Column("match_explanation", sa.Text()),
        sa.Column("score_breakdown", sa.JSON()),
        sa.Column("improvement_suggestions", sa.JSON()),
        sa.Column("learning_recommendations", sa.JSON()),
        sa.Column("interview_questions", sa.JSON()),
        sa.Column("ats_compatibility_score", sa.Float()),
        sa.Column("ats_issues", sa.JSON()),
        sa.Column("ats_suggestions", sa.JSON()),
        sa.Column("rank", sa.Integer()),
        sa.Column("computed_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("resume_id", "job_id", name="uq_resume_job"),
    )
    op.create_index("ix_matches_resume_id", "resume_job_matches", ["resume_id"])
    op.create_index("ix_matches_job_id", "resume_job_matches", ["job_id"])

    # ── skill_taxonomy ─────────────────────────────────────────────────────────
    op.create_table(
        "skill_taxonomy",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(255), unique=True, nullable=False),
        sa.Column("category", sa.String(100)),
        sa.Column("aliases", sa.JSON()),
        sa.Column("related_skills", sa.JSON()),
        sa.Column("market_demand_score", sa.Float(), default=0.5),
        sa.Column("is_technical", sa.Boolean(), default=True),
    )
    op.create_index("ix_skill_taxonomy_name", "skill_taxonomy", ["name"])

    # ── audit_logs ─────────────────────────────────────────────────────────────
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("resource_type", sa.String(50)),
        sa.Column("resource_id", sa.String(128)),
        sa.Column("details", sa.JSON()),
        sa.Column("ip_address", sa.String(45)),
        sa.Column("user_agent", sa.String(512)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_table("skill_taxonomy")
    op.drop_table("resume_job_matches")
    op.drop_table("jobs")
    op.drop_table("resumes")
    op.drop_table("users")
