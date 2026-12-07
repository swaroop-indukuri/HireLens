"""Database models.

Tenancy rules:
- Every tenant table has a NOT NULL org_id.
- Child rows reference their parent with a composite foreign key (org_id, parent_id), so a
  row can never point at another organisation's parent, even by mistake.
- Application queries always go through app.scoping, which adds the org_id filter.
- Row level security is enabled in the migration so Supabase's public API cannot read any
  table. The API connects as the table owner and enforces tenancy in code (and tests).
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

JSONType = JSON().with_variant(JSONB(), "postgresql")

ROLES = ("admin", "recruiter", "viewer")
STAGES = ("new", "shortlisted", "interview", "offer", "hired", "rejected")


class Base(DeclarativeBase):
    pass


def _id() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


def _created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def _org_id() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False)


class Organisation(Base):
    __tablename__ = "organisations"
    id: Mapped[uuid.UUID] = _id()
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = _created()


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        CheckConstraint("role in ('admin','recruiter','viewer')", name="ck_users_role"),
    )
    id: Mapped[uuid.UUID] = _id()
    org_id: Mapped[uuid.UUID] = _org_id()
    # Supabase auth.users.id (the token's `sub`). One person belongs to one organisation.
    auth_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, unique=True, nullable=False)
    email: Mapped[str | None] = mapped_column(String(320))
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="viewer")
    created_at: Mapped[datetime] = _created()


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (UniqueConstraint("org_id", "id"),)
    id: Mapped[uuid.UUID] = _id()
    org_id: Mapped[uuid.UUID] = _org_id()
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str | None] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    blind_mode: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    created_at: Mapped[datetime] = _created()


class Criterion(Base):
    __tablename__ = "criteria"
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        ForeignKeyConstraint(["org_id", "job_id"], ["jobs.org_id", "jobs.id"], ondelete="CASCADE"),
        CheckConstraint("weight between 1 and 10", name="ck_criteria_weight"),
        CheckConstraint(
            "type in ('skill','experience','education','licence','language','other')",
            name="ck_criteria_type",
        ),
    )
    id: Mapped[uuid.UUID] = _id()
    org_id: Mapped[uuid.UUID] = _org_id()
    job_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    type: Mapped[str] = mapped_column(String(20), nullable=False, default="skill")
    must_have: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    weight: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Candidate(Base):
    __tablename__ = "candidates"
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        ForeignKeyConstraint(["org_id", "job_id"], ["jobs.org_id", "jobs.id"], ondelete="CASCADE"),
        CheckConstraint(
            "stage in ('new','shortlisted','interview','offer','hired','rejected')",
            name="ck_candidates_stage",
        ),
        CheckConstraint(
            "override_band is null or override_band in "
            "('Strong','Possible','Not yet matched','Review')",
            name="ck_candidates_override_band",
        ),
    )
    id: Mapped[uuid.UUID] = _id()
    org_id: Mapped[uuid.UUID] = _org_id()
    job_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    stage: Mapped[str] = mapped_column(String(20), nullable=False, default="new")
    # Recruiter-only contact details, kept apart from anything the AI sees.
    contact: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    location: Mapped[str | None] = mapped_column(String(200))
    tags: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    # A person's decision about the band. The AI score stays visible next to it; the reason
    # is required and every change is in the audit log.
    override_band: Mapped[str | None] = mapped_column(String(20))
    override_reason: Mapped[str | None] = mapped_column(Text)
    override_by: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    override_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    interview_questions: Mapped[list | None] = mapped_column(JSONType)
    created_at: Mapped[datetime] = _created()


class Resume(Base):
    __tablename__ = "resumes"
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "job_id", "file_hash", name="uq_resumes_org_job_hash"),
        ForeignKeyConstraint(["org_id", "job_id"], ["jobs.org_id", "jobs.id"], ondelete="CASCADE"),
        ForeignKeyConstraint(
            ["org_id", "candidate_id"], ["candidates.org_id", "candidates.id"], ondelete="CASCADE"
        ),
    )
    id: Mapped[uuid.UUID] = _id()
    org_id: Mapped[uuid.UUID] = _org_id()
    job_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    candidate_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_path: Mapped[str | None] = mapped_column(String(500))
    original_filename: Mapped[str] = mapped_column(String(300), nullable=False)
    mime_type: Mapped[str | None] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    text_redacted: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()


class Score(Base):
    __tablename__ = "scores"
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        ForeignKeyConstraint(
            ["org_id", "candidate_id"], ["candidates.org_id", "candidates.id"], ondelete="CASCADE"
        ),
    )
    id: Mapped[uuid.UUID] = _id()
    org_id: Mapped[uuid.UUID] = _org_id()
    candidate_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    ratings: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    profile: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    flags: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    total: Mapped[float | None] = mapped_column()
    band: Mapped[str | None] = mapped_column(String(20))
    prompt_hash: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = _created()


class StageHistory(Base):
    __tablename__ = "stage_history"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "candidate_id"], ["candidates.org_id", "candidates.id"], ondelete="CASCADE"
        ),
    )
    id: Mapped[uuid.UUID] = _id()
    org_id: Mapped[uuid.UUID] = _org_id()
    candidate_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    from_stage: Mapped[str | None] = mapped_column(String(20))
    to_stage: Mapped[str] = mapped_column(String(20), nullable=False)
    changed_by: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()


class Note(Base):
    __tablename__ = "notes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "candidate_id"], ["candidates.org_id", "candidates.id"], ondelete="CASCADE"
        ),
    )
    id: Mapped[uuid.UUID] = _id()
    org_id: Mapped[uuid.UUID] = _org_id()
    candidate_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    author_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = _created()


class ProcessingQueue(Base):
    __tablename__ = "processing_queue"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "resume_id"], ["resumes.org_id", "resumes.id"], ondelete="CASCADE"
        ),
        CheckConstraint(
            "status in ('queued','running','done','failed','needs_attention','paused')",
            name="ck_queue_status",
        ),
    )
    id: Mapped[uuid.UUID] = _id()
    org_id: Mapped[uuid.UUID] = _org_id()
    resume_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(Text)
    run_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[uuid.UUID] = _id()
    org_id: Mapped[uuid.UUID] = _org_id()
    user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(50))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    detail: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    created_at: Mapped[datetime] = _created()


class AiUsage(Base):
    """AI calls made per day (Pacific time, when Gemini's free quota resets). Global counter:
    holds no organisation data, so it has no org_id and is not a tenant model."""

    __tablename__ = "ai_usage"
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    calls: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


# Tables that hold no organisation data.
GLOBAL_TABLES = {"organisations", "ai_usage"}

# Every table that holds one organisation's data.
TENANT_MODELS = [
    User, Job, Criterion, Candidate, Resume, Score, StageHistory, Note, ProcessingQueue, AuditLog,
]  # fmt: skip
