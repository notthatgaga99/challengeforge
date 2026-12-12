from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = (
        "postgresql+asyncpg://challengeforge:challengeforge@localhost:5432/challengeforge"
    )
    artifact_root: Path = Path("./data/artifacts")
    # ADR 0024. Header identity is off unless a load experiment opts in.
    auth_allow_user_header: bool = False
    auth_session_days: int = Field(default=7, ge=1, le=30)
    # ADR 0022: filesystem is the laptop default; s3 is the same protocol.
    artifact_backend: Literal["filesystem", "s3"] = "filesystem"
    artifact_s3_bucket: str | None = None
    artifact_s3_endpoint_url: str | None = None
    artifact_s3_region: str = "us-east-1"
    artifact_s3_access_key_id: str | None = None
    artifact_s3_secret_access_key: str | None = None
    log_level: str = "INFO"
    db_pool_size: int = 5
    db_max_overflow: int = 5
    metadata_max_bytes: int = 32 * 1024
    artifact_max_bytes: int = 5 * 1024 * 1024
    # Evaluation worker (async pipeline)
    evaluation_stale_after_seconds: int = 30
    evaluation_max_attempts: int = 3
    evaluation_poll_interval_seconds: float = 0.25
    # The API process claims jobs so one uvicorn scores submissions.
    # Set false when a separate worker process owns the queue.
    evaluation_embedded_worker: bool = True
    evaluation_fake_work_ms: int = 50
    # Ingestion worker (artifact PARSE→NORMALIZE→READY)
    ingestion_enabled: bool = True
    # The API process chunks write-ups so line evidence and shared text work.
    # Set false when a separate ingestion process owns the queue.
    ingestion_embedded_worker: bool = True
    ingestion_stale_after_seconds: int = 30
    ingestion_max_attempts: int = 3
    ingestion_poll_interval_seconds: float = 0.25
    ingestion_retry_delay_seconds: float = 0.0
    ingestion_chunk_max_chars: int = Field(default=1200, ge=64, le=100_000)
    # ADR 0018: hybrid is the live default; set cf-lex-fts-1 to roll back.
    retrieval_default_version: str = "cf-hybrid-rrf-1"
    retrieval_default_top_k: int = Field(default=10, ge=1, le=100)
    retrieval_embedding_provider: Literal["curriculum", "minilm", "stub"] = "curriculum"
    # Abuse budgets (ADR 0020) — fixed window per authenticated subject.
    rate_limit_enabled: bool = True
    rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)
    rate_limit_submission_create: int = Field(default=30, ge=1)
    rate_limit_artifact_upload: int = Field(default=60, ge=1)
    rate_limit_submission_submit: int = Field(default=30, ge=1)
    rate_limit_search: int = Field(default=60, ge=1)
    # Outbox webhook sink (ADR 0021) — empty URL keeps LoggingNotificationSink.
    outbox_webhook_url: str | None = None
    outbox_webhook_timeout_seconds: float = Field(default=5.0, gt=0)
    outbox_webhook_secret: str | None = None
    outbox_poll_interval_seconds: float = Field(default=1.0, gt=0)
    # Environment-specific operating envelope from the laptop experiment.
    # These are explicit limits, not an auto-scaling or resource prediction model.
    evaluation_max_workers: int = Field(default=1, ge=1)
    evaluation_min_workers: int = Field(default=1, ge=1)
    evaluation_max_concurrent_heavy: int = Field(default=1, ge=1)
    evaluation_light_bypass_limit: int = Field(default=2, ge=0)
    # fifo | bounded_light_bypass | resource_aware (uses bypass + expensive admission)
    evaluation_scheduling_policy: Literal[
        "fifo", "bounded_light_bypass", "resource_aware"
    ] = "bounded_light_bypass"
    # Progressive evaluation (synthetic). Default legacy preserves prior behavior.
    evaluation_progressive_mode: Literal[
        "legacy",
        "always_expensive",
        "fixed_progressive",
        "resource_aware_adaptive",
        "synthetic_execution",
    ] = "legacy"
    # Synthetic execution budgets (opt-in mode only).
    execution_wall_timeout_seconds: float = 5.0
    execution_max_stdout_bytes: int = Field(default=256 * 1024, ge=1024)
    execution_max_stderr_bytes: int = Field(default=256 * 1024, ge=1024)
    # Backlog health thresholds (observability / messaging — not submission rejection)
    evaluation_busy_queue_depth: int = 20
    evaluation_busy_oldest_age_seconds: float = 5.0
    evaluation_saturated_queue_depth: int = 100
    evaluation_saturated_oldest_age_seconds: float = 30.0
    evaluation_critical_queue_depth: int = 500
    evaluation_service_rate_window_seconds: float = 30.0
    # Opt-in interactive-path profiling (X-CF-Profile response header).
    request_profiling_enabled: bool = False
    # Resource-aware runtime for the expensive plane (laptop defaults).
    resource_aware_runtime_enabled: bool = True
    resource_cpu_low_percent: float = 35.0
    resource_cpu_high_percent: float = 75.0
    resource_memory_soft_mb: float = 256.0
    resource_memory_hard_mb: float = 400.0
    resource_adjust_cooldown_seconds: float = 2.0
    # Interactive closed-loop feedback (0 warn/critical disables — product default).
    # Experiments set warn/critical > 0. Signal is server wall-time p95 for
    # designated interactive HTTP paths, published via evaluation_scheduler_state.
    resource_interactive_p95_warn_ms: float = 0.0
    resource_interactive_p95_critical_ms: float = 0.0
    resource_interactive_p95_recovery_ms: float = 0.0  # 0 → 0.8 * warn
    resource_interactive_window_seconds: float = 5.0
    resource_interactive_min_samples: int = Field(default=8, ge=1)
    resource_interactive_sustain_seconds: float = 1.0
    resource_interactive_persist_every_samples: int = Field(default=5, ge=1)
    # sync = persist on request path (legacy experiment A); async = background publisher.
    resource_interactive_publish_mode: Literal["sync", "async"] = "async"
    resource_interactive_publish_interval_ms: float = 250.0
    resource_interactive_publish_min_delta_ms: float = 25.0
    # Mode C: under interactive CRITICAL, hold *all* new evaluation starts
    # (not only HEAVY). Running work is never cancelled.
    resource_interactive_critical_hold_all: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
