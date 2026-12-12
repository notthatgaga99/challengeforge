from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from challengeforge.domain.enums import (
    ChallengeStatus,
    EvaluationStatus,
    HackathonStatus,
    IngestionStatus,
    SubmissionStatus,
    UserRole,
    WorkloadClass,
)


@dataclass(frozen=True)
class User:
    id: UUID
    display_name: str
    role: UserRole
    created_at: datetime


@dataclass(frozen=True)
class Hackathon:
    id: UUID
    title: str
    description: str
    status: HackathonStatus
    organizer_id: UUID
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class ChallengeSpecification:
    body: str
    created_at: datetime
    updated_at: datetime


# Enough for a real rubric, small enough that one create cannot write unbounded rows.
MAX_EVALUATION_CRITERIA = 20
MAX_CRITERION_WEIGHT = 100


@dataclass(frozen=True)
class EvaluationCriterion:
    id: UUID
    name: str
    description: str
    weight: int
    # Empty means the scorer still derives words from the name and description.
    match_terms: tuple[str, ...] = ()


@dataclass(frozen=True)
class Challenge:
    id: UUID
    hackathon_id: UUID
    title: str
    description: str
    constraints: str
    status: ChallengeStatus
    specification: ChallengeSpecification
    evaluation_criteria: list[EvaluationCriterion]
    created_at: datetime
    updated_at: datetime

    def is_publishable(self) -> bool:
        return bool(self.specification.body.strip()) and len(self.evaluation_criteria) > 0


@dataclass(frozen=True)
class Submission:
    id: UUID
    challenge_id: UUID
    participant_id: UUID
    status: SubmissionStatus
    metadata: dict[str, Any]
    artifact_key: str | None
    idempotency_key: str | None
    request_fingerprint: str | None
    created_at: datetime
    updated_at: datetime
    failure_reason: str | None = None
    artifact_filename: str | None = None


@dataclass(frozen=True)
class Evaluation:
    id: UUID
    submission_id: UUID
    status: EvaluationStatus
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    attempt_count: int
    failure_reason: str | None
    score: int | None
    result_metadata: dict[str, Any]
    worker_id: str | None = None
    workload_class: WorkloadClass = WorkloadClass.LIGHT
    current_stage: int = 0
    evaluation_mode: str = "legacy"
    deadline_at: datetime | None = None


@dataclass(frozen=True)
class IngestionJob:
    id: UUID
    submission_id: UUID
    artifact_key: str
    status: IngestionStatus
    attempt_count: int
    available_at: datetime
    created_at: datetime
    updated_at: datetime
    worker_id: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_code: str | None = None
    error_message: str | None = None
    result_key: str | None = None


@dataclass(frozen=True)
class DocumentChunk:
    id: UUID
    ingestion_job_id: UUID
    submission_id: UUID
    artifact_key: str
    parser_version: str
    chunker_version: str
    ordinal: int
    content: str
    content_sha256: str
    char_start: int
    char_end: int
    line_start: int
    line_end: int
    block_type: str
    heading_path: tuple[str, ...]
    oversized_split: bool
    created_at: datetime
