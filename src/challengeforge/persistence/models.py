from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID as PGUUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class UserRow(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('organizer', 'participant')", name="ck_users_role"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SessionRow(Base):
    """Server-issued sign-in. The cookie holds the token; the row holds its hash."""

    __tablename__ = "sessions"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_sessions_token_hash"),
        Index("ix_sessions_user_id", "user_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class HackathonRow(Base):
    __tablename__ = "hackathons"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'published', 'closed')", name="ck_hackathons_status"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    organizer_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    challenges: Mapped[list[ChallengeRow]] = relationship(back_populates="hackathon")


class ChallengeRow(Base):
    __tablename__ = "challenges"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'published', 'closed')", name="ck_challenges_status"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    hackathon_id: Mapped[UUID] = mapped_column(
        ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    constraints: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    hackathon: Mapped[HackathonRow] = relationship(back_populates="challenges")
    specification: Mapped[ChallengeSpecificationRow] = relationship(
        back_populates="challenge", uselist=False, cascade="all, delete-orphan"
    )
    evaluation_criteria: Mapped[list[EvaluationCriterionRow]] = relationship(
        back_populates="challenge", cascade="all, delete-orphan"
    )


class ChallengeSpecificationRow(Base):
    __tablename__ = "challenge_specifications"

    challenge_id: Mapped[UUID] = mapped_column(
        ForeignKey("challenges.id", ondelete="CASCADE"), primary_key=True
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    challenge: Mapped[ChallengeRow] = relationship(back_populates="specification")


class EvaluationCriterionRow(Base):
    __tablename__ = "evaluation_criteria"
    __table_args__ = (
        CheckConstraint("weight >= 1", name="ck_evaluation_criteria_weight"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    challenge_id: Mapped[UUID] = mapped_column(
        ForeignKey("challenges.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    weight: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # Newline-separated words or phrases the score looks for. Blank keeps the
    # older derivation from name and description.
    match_terms: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")

    challenge: Mapped[ChallengeRow] = relationship(back_populates="evaluation_criteria")


class SubmissionRow(Base):
    __tablename__ = "submissions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('created', 'submitted', 'cancelled', 'failed')",
            name="ck_submissions_status",
        ),
        Index("ix_submissions_participant_created", "participant_id", "created_at"),
        Index("ix_submissions_challenge_created", "challenge_id", "created_at"),
        Index(
            "uq_submissions_participant_idempotency",
            "participant_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        CheckConstraint(
            "("
            "idempotency_key IS NULL AND request_fingerprint IS NULL"
            ") OR ("
            "idempotency_key IS NOT NULL AND request_fingerprint IS NOT NULL"
            ")",
            name="ck_submissions_idempotency_fingerprint",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    challenge_id: Mapped[UUID] = mapped_column(
        ForeignKey("challenges.id", ondelete="CASCADE"), nullable=False
    )
    participant_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    status: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    artifact_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Display name only. The storage key stays a generated id.
    artifact_filename: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    request_fingerprint: Mapped[str | None] = mapped_column(Text, nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    evaluation: Mapped[EvaluationRow | None] = relationship(
        back_populates="submission", uselist=False
    )


class EvaluationRow(Base):
    """One evaluation job per submission (unique submission_id)."""

    __tablename__ = "evaluations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed')",
            name="ck_evaluations_status",
        ),
        CheckConstraint("attempt_count >= 0", name="ck_evaluations_attempt_count"),
        CheckConstraint(
            "score IS NULL OR (score >= 0 AND score <= 100)",
            name="ck_evaluations_score",
        ),
        CheckConstraint(
            "workload_class IN ('light', 'medium', 'heavy')",
            name="ck_evaluations_workload_class",
        ),
        CheckConstraint("current_stage >= 0", name="ck_evaluations_current_stage"),
        CheckConstraint(
            "evaluation_mode IN ("
            "'legacy', 'always_expensive', 'fixed_progressive', "
            "'resource_aware_adaptive', 'synthetic_execution'"
            ")",
            name="ck_evaluations_evaluation_mode",
        ),
        Index("ix_evaluations_status_created", "status", "created_at"),
        Index("ix_evaluations_running_started", "status", "started_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    submission_id: Mapped[UUID] = mapped_column(
        ForeignKey("submissions.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    status: Mapped[str] = mapped_column(Text, nullable=False)
    workload_class: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'light'")
    )
    current_stage: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    evaluation_mode: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'legacy'")
    )
    deadline_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    result_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    worker_id: Mapped[str | None] = mapped_column(Text, nullable=True)

    submission: Mapped[SubmissionRow] = relationship(back_populates="evaluation")


class EvaluationSchedulerStateRow(Base):
    """Singleton row serializing the deliberately small claiming policy."""

    __tablename__ = "evaluation_scheduler_state"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_evaluation_scheduler_state_singleton"),
        CheckConstraint(
            "light_bypass_count >= 0",
            name="ck_evaluation_scheduler_state_bypass_count",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    blocked_heavy_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("evaluations.id", ondelete="SET NULL"), nullable=True
    )
    light_bypass_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    pressure_state: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'normal'")
    )
    adaptive_max_workers: Mapped[int | None] = mapped_column(Integer, nullable=True)
    interactive_p95_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    interactive_sample_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    pool_wait_p95_ms: Mapped[float | None] = mapped_column(Float, nullable=True)


class IngestionJobRow(Base):
    """Durable PARSE→NORMALIZE→READY job for a committed artifact."""

    __tablename__ = "ingestion_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed')",
            name="ck_ingestion_jobs_status",
        ),
        CheckConstraint("attempt_count >= 0", name="ck_ingestion_jobs_attempts"),
        Index("ix_ingestion_jobs_claim", "status", "available_at", "created_at"),
        Index("ix_ingestion_jobs_submission_id", "submission_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    submission_id: Mapped[UUID] = mapped_column(
        ForeignKey("submissions.id", ondelete="CASCADE"), nullable=False
    )
    artifact_key: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    attempt_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    worker_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    error_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class DocumentChunkRow(Base):
    """Durable retrieval chunk produced by a successful ingestion job."""

    __tablename__ = "document_chunks"
    __table_args__ = (
        CheckConstraint("ordinal >= 0", name="ck_document_chunks_ordinal"),
        CheckConstraint(
            "char_start >= 0 AND char_end >= char_start",
            name="ck_document_chunks_chars",
        ),
        CheckConstraint(
            "line_start >= 1 AND line_end >= line_start",
            name="ck_document_chunks_lines",
        ),
        UniqueConstraint(
            "ingestion_job_id",
            "ordinal",
            name="uq_document_chunks_job_ordinal",
        ),
        Index("ix_document_chunks_artifact_key", "artifact_key"),
        Index("ix_document_chunks_job", "ingestion_job_id"),
        Index("ix_document_chunks_versions", "parser_version", "chunker_version"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    ingestion_job_id: Mapped[UUID] = mapped_column(
        ForeignKey("ingestion_jobs.id", ondelete="CASCADE"), nullable=False
    )
    submission_id: Mapped[UUID] = mapped_column(
        ForeignKey("submissions.id", ondelete="CASCADE"), nullable=False
    )
    artifact_key: Mapped[str] = mapped_column(Text, nullable=False)
    parser_version: Mapped[str] = mapped_column(Text, nullable=False)
    chunker_version: Mapped[str] = mapped_column(Text, nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_sha256: Mapped[str] = mapped_column(Text, nullable=False)
    char_start: Mapped[int] = mapped_column(Integer, nullable=False)
    char_end: Mapped[int] = mapped_column(Integer, nullable=False)
    line_start: Mapped[int] = mapped_column(Integer, nullable=False)
    line_end: Mapped[int] = mapped_column(Integer, nullable=False)
    block_type: Mapped[str] = mapped_column(Text, nullable=False)
    heading_path: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    oversized_split: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ChunkEmbeddingRow(Base):
    """Dense embedding for a chunk under a specific embedding_version."""

    __tablename__ = "chunk_embeddings"
    __table_args__ = (Index("ix_chunk_embeddings_version", "embedding_version"),)

    chunk_id: Mapped[UUID] = mapped_column(
        ForeignKey("document_chunks.id", ondelete="CASCADE"), primary_key=True
    )
    embedding_version: Mapped[str] = mapped_column(Text, primary_key=True)
    embedding: Mapped[list[float]] = mapped_column(ARRAY(Float), nullable=False)
    content_sha256: Mapped[str] = mapped_column(Text, nullable=False)
    dimensions: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class LeaderboardEntryRow(Base):
    """Durable rank snapshot written in the same TX as evaluation succeed."""

    __tablename__ = "leaderboard_entries"
    __table_args__ = (
        CheckConstraint(
            "score >= 0 AND score <= 100",
            name="ck_leaderboard_entries_score",
        ),
        Index(
            "ix_leaderboard_entries_rank",
            "challenge_id",
            "score",
            "completed_at",
            "submission_id",
        ),
        Index("ix_leaderboard_entries_hackathon", "hackathon_id"),
    )

    challenge_id: Mapped[UUID] = mapped_column(
        ForeignKey("challenges.id", ondelete="CASCADE"), primary_key=True
    )
    submission_id: Mapped[UUID] = mapped_column(
        ForeignKey("submissions.id", ondelete="CASCADE"), primary_key=True
    )
    hackathon_id: Mapped[UUID] = mapped_column(
        ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False
    )
    participant_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    evaluation_id: Mapped[UUID] = mapped_column(
        ForeignKey("evaluations.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class OutboxEventRow(Base):
    """Transactional outbox — written in the same TX as the business mutation."""

    __tablename__ = "outbox_events"
    __table_args__ = (
        CheckConstraint(
            "attempt_count >= 0",
            name="ck_outbox_events_attempt_count",
        ),
        UniqueConstraint("idempotency_key", name="uq_outbox_events_idempotency"),
        Index(
            "ix_outbox_events_pending",
            "created_at",
            postgresql_where=text("published_at IS NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    aggregate_type: Mapped[str] = mapped_column(Text, nullable=False)
    aggregate_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    idempotency_key: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    attempt_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class RateLimitBucketRow(Base):
    """Fixed-window counter for abuse budgets (ADR 0020)."""

    __tablename__ = "rate_limit_buckets"
    __table_args__ = (
        CheckConstraint("count >= 0", name="ck_rate_limit_buckets_count"),
        Index("ix_rate_limit_buckets_window", "window_started_at"),
    )

    subject_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    action: Mapped[str] = mapped_column(Text, primary_key=True)
    window_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True
    )
    count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

