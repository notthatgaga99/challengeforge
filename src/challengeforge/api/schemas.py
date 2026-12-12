from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from challengeforge.domain.models import MAX_EVALUATION_CRITERIA


class HackathonCreateRequest(BaseModel):
    title: str
    description: str


class HackathonResponse(BaseModel):
    id: UUID
    title: str
    description: str
    status: str
    organizer_id: UUID
    created_at: datetime
    updated_at: datetime


class EvaluationCriterionRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=500)
    weight: int = Field(default=1, ge=1, le=100)
    # Empty keeps the older derivation from name and description.
    match_terms: list[str] = Field(default_factory=list, max_length=12)


class ChallengeSpecificationRequest(BaseModel):
    body: str


class ChallengeCreateRequest(BaseModel):
    title: str
    description: str
    constraints: str = ""
    specification: ChallengeSpecificationRequest
    evaluation_criteria: list[EvaluationCriterionRequest] = Field(
        default_factory=list, max_length=MAX_EVALUATION_CRITERIA
    )


class EvaluationCriterionResponse(BaseModel):
    id: UUID
    name: str
    description: str
    weight: int
    match_terms: list[str] = Field(default_factory=list)
    scored_terms: list[str] = Field(default_factory=list)


class ChallengeRubricUpdateRequest(BaseModel):
    specification: ChallengeSpecificationRequest
    evaluation_criteria: list[EvaluationCriterionRequest] = Field(
        min_length=1, max_length=MAX_EVALUATION_CRITERIA
    )


class RubricTermsRequest(BaseModel):
    name: str = ""
    description: str = ""
    match_terms: list[str] = Field(default_factory=list, max_length=12)


class RubricTermsResponse(BaseModel):
    scored_terms: list[str]


class RubricPreviewRequest(BaseModel):
    evaluation_criteria: list[EvaluationCriterionRequest] = Field(
        min_length=1, max_length=MAX_EVALUATION_CRITERIA
    )
    sample: str = Field(default="", max_length=200_000)


class ChallengeSpecificationResponse(BaseModel):
    body: str
    created_at: datetime
    updated_at: datetime


class ChallengeResponse(BaseModel):
    id: UUID
    hackathon_id: UUID
    title: str
    description: str
    constraints: str
    status: str
    specification: ChallengeSpecificationResponse
    evaluation_criteria: list[EvaluationCriterionResponse]
    created_at: datetime
    updated_at: datetime


class SubmissionCreateRequest(BaseModel):
    metadata: dict[str, Any] = Field(default_factory=dict)


class SubmissionUpdateRequest(BaseModel):
    metadata: dict[str, Any]


class SubmissionResponse(BaseModel):
    id: UUID
    challenge_id: UUID
    participant_id: UUID
    status: str
    metadata: dict[str, Any]
    artifact_key: str | None
    artifact_filename: str | None = None
    created_at: datetime
    updated_at: datetime
    failure_reason: str | None = None
    idempotent_replay: bool | None = None
    # Present on successful submit: evaluation is async; score is not yet known.
    evaluation_id: UUID | None = None
    evaluation_status: str | None = None
    evaluation_async: bool | None = None
    evaluation_health: str | None = None
    evaluation_message: str | None = None
    estimated_wait_seconds: float | None = None


class CriterionScoreResponse(BaseModel):
    """One weighted criterion after rubric scoring."""

    name: str
    weight: int
    matched: list[str]
    missing: list[str]


class RubricPreviewResponse(BaseModel):
    """Dry-run breakdown. Not an evaluation and not a leaderboard score."""

    score: int
    criteria: list[CriterionScoreResponse]


class EvaluationResponse(BaseModel):
    """Participant-facing evaluation state."""

    id: UUID
    submission_id: UUID
    status: str
    estimated_jobs_ahead: int | None = None
    estimated_wait_seconds: float | None = None
    estimate_is_approximate: bool = True
    score: int | None = None
    criteria: list[CriterionScoreResponse] = Field(default_factory=list)
    failure_message: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    submission_accepted: bool = True
    message: str = ""


class EvaluationBacklogResponse(BaseModel):
    health: str
    queued_count: int
    running_count: int
    succeeded_count: int
    failed_count: int
    oldest_queue_age_seconds: float | None
    estimated_wait_seconds: float | None
    recent_service_rate_per_second: float | None
    message: str
    submissions_accepted: bool
    estimate_is_approximate: bool = True
    pressure_state: str = "normal"
    adaptive_max_workers: int | None = None
    resource_runtime_enabled: bool = True


class OrganizerEvaluationQueueResponse(EvaluationBacklogResponse):
    light_queued_count: int
    medium_queued_count: int
    heavy_queued_count: int
    worker_capacity: int


class SessionCreateRequest(BaseModel):
    user_id: UUID
    password: str = Field(min_length=1, max_length=200)


class UserResponse(BaseModel):
    id: UUID
    display_name: str
    role: str


class SearchRequest(BaseModel):
    query: str
    top_k: int | None = Field(default=None, ge=1, le=50)
    challenge_id: UUID | None = None
    # None → Settings.retrieval_default_version (ADR 0018 hybrid default).
    retrieval_version: str | None = None


class SearchHitResponse(BaseModel):
    chunk_id: UUID
    submission_id: UUID
    artifact_key: str
    score: float
    content: str
    char_start: int
    char_end: int
    line_start: int
    line_end: int
    block_type: str
    heading_path: list[str]
    retrieval_version: str
    content_sha256: str


class SearchResponse(BaseModel):
    hackathon_id: UUID
    query: str
    retrieval_version: str
    hits: list[SearchHitResponse]


class LeaderboardEntryResponse(BaseModel):
    rank: int
    submission_id: UUID
    participant_id: UUID
    display_name: str
    score: int
    completed_at: datetime
    evaluation_id: UUID


class TermCoverageTermResponse(BaseModel):
    criterion: str
    weight: int
    term: str
    missing_count: int
    scored_count: int
    everyone_matched: bool
    nobody_matched: bool


class EvidenceHitResponse(BaseModel):
    criterion: str
    term: str
    line_start: int
    line_end: int
    excerpt: str


class EvidenceResponse(BaseModel):
    available: bool
    hits: list[EvidenceHitResponse]


class SharedTextPairResponse(BaseModel):
    submission_a: UUID
    submission_b: UUID
    participant_a: str
    participant_b: str
    shared_chunks: int
    shared_chars: int


class SharedTextResponse(BaseModel):
    pairs: list[SharedTextPairResponse]


class TermCoverageResponse(BaseModel):
    empty_hand_ins: int
    scored_count: int
    terms: list[TermCoverageTermResponse]


class LeaderboardResponse(BaseModel):
    challenge_id: UUID
    hackathon_id: UUID
    entries: list[LeaderboardEntryResponse]
