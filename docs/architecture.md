# ChallengeForge architecture (slice 1)

## 1. System context

ChallengeForge is an internal-style platform for running a technical hackathon: organizers publish challenges, participants submit work, and (later) an assistant can help against the specification.

This version is designed around one event on a laptop:

- ~500 registered participants, ~150–200 concurrently active
- ~10–20 requests/sec typical, ~50 requests/sec short bursts
- Challenge browsing, challenge retrieval, submission create, submission status

It is **not** sized as a distributed system. Postgres is the only extra
required store. The API process runs the evaluation loop by default
(ADR 0028) and chunks write-ups in the same process (ADR 0029). Extra
evaluation workers are optional sibling processes of the same modular
monolith (same code, same database)—not microservices.

```text
Browser (minimal UI)
    |
    v
FastAPI process  (/api/v1 + server-rendered pages + evaluation loop)
    |
    +--> PostgreSQL  <--+-- optional extra evaluation worker process(es)
    +--> Local filesystem (artifacts)
```

## 2. Major components

| Component | Responsibility |
|---|---|
| `api` | HTTP adapters, request/response schemas, error mapping, request IDs |
| `web` | Thin Jinja UI that calls the same `/api/v1` contract |
| `application` | Use cases and transaction boundaries |
| `domain` | Entities, roles, submission/evaluation state machines |
| `persistence` | SQLAlchemy models and repositories; maps to domain objects |
| `storage` | `ArtifactStorage` protocol; filesystem default, optional S3 adapter |
| `identity` | Development `CurrentUser` resolution (replaceable) |
| `worker` | Polls/claims/completes evaluation jobs via PostgreSQL |

ORM rows are not API models. Route handlers never return `*Row` objects.

## 3. Domain model

- **User** — organizer or participant
- **Hackathon** — draft / published / closed; owned by the creating organizer
- **Challenge** — belongs to a hackathon; draft / published / closed
- **ChallengeSpecification** — 1:1 text body (future retrieval source)
- **EvaluationCriterion** — named, weighted criteria
- **Submission** — belongs to a participant and a challenge
- **Evaluation** — 1:1 with a submitted submission; async scoring job

Submission state machine (not a workflow engine):

```text
CREATED --> SUBMITTED
CREATED --> CANCELLED
CREATED --> FAILED
```

`SUBMITTED`, `CANCELLED`, and `FAILED` are terminal for the submission itself.
On `SUBMITTED`, an **Evaluation** is created `QUEUED` in the same transaction.
Workers then drive `QUEUED → RUNNING → SUCCEEDED|FAILED`. The legacy product
score is a weighted term rubric over the terms on each criterion and the
artifact text (ADR 0023, ADR 0025). An organizer can dry-run that same
scorer against a pasted sample; the dry-run is not stored (ADR 0026). See [`evaluation-pipeline.md`](evaluation-pipeline.md).

Participants may have **many** submissions per challenge (history). Duplicate *attempts* from retries are a different problem; see idempotency below.

## 4. API boundaries

Versioned under `/api/v1`. Resources:

- Hackathons are the top-level event. Challenges are created under a hackathon so ownership is obvious, and fetched by challenge id because that is the hot browse path.
- Submissions are created under a challenge. Organizers list by challenge; participants list by user.
- Organizers close a published challenge with `POST /challenges/{id}/close`.

Identity is **not** mixed into resource URLs except `GET /users/{id}/submissions`. The actor is a server session (`cf_session`, ADR 0024). Handlers still receive `CurrentUser`. `X-User-Id` is ignored unless `AUTH_ALLOW_USER_HEADER=true` (load experiments).

Idempotency is applied **only** to submission create (`Idempotency-Key`).

Assumption: retries and double-clicks cluster on “submit”, not on “create hackathon”.  
Decision: persist `(participant_id, idempotency_key)` with a partial unique index and replay the original row.  
The key remains participant-wide. A SHA-256 fingerprint of canonical
`challenge_id` plus metadata distinguishes an actual retry from key reuse with
different input; mismatches return 409.  
Trade-off: clients must send a key if they want safe retries; omitting the key always creates a new attempt.
Reconsider if we observe accidental duplicate attempts in the UI despite keys, or if product wants a single submission per participant.

## 5. Persistence model

PostgreSQL 16 in [`docker-compose.yml`](../docker-compose.yml) is the intended runtime database. Tests will use that instance when port 5432 is already up; otherwise they start an embedded Postgres (`pgserver`) so a locked Docker Hub login cannot block verification. Embedded Postgres is a test convenience, not a second production architecture.

Indexes that match access:

- `challenges(hackathon_id)`
- `submissions(participant_id, created_at)`
- `submissions(challenge_id, created_at)`
- unique `(participant_id, idempotency_key)` where key is present
- unique `evaluations(submission_id)` — one evaluation per submission
- `evaluations(status, created_at)` — worker claim ordering
- `evaluations(status, started_at)` — stale RUNNING recovery
Check constraints pin role/status vocabularies. Alembic is the schema source for running systems; tests build the same SQLAlchemy metadata.

Connection pool: `pool_size=5`, `max_overflow=5`. That is enough for 10–20 rps of short requests. Reconsider when pool checkout wait or p95 latency rises under the planned load script.

Each use case commits once (challenge + specification + criteria is one transaction).

Concurrency authority:

- terminal submission transitions are conditional database updates requiring
  current status `created`;
- submission acceptance holds a shared challenge-row lock through insert and
  commit;
- challenge close holds the conflicting exclusive row lock.

See [`concurrency-design.md`](concurrency-design.md) and
[`adr/0002-database-authoritative-concurrency.md`](adr/0002-database-authoritative-concurrency.md).

## 6. Artifact-storage boundary

Submission bytes are not stored in PostgreSQL. `ArtifactStorage.put/get/exists/delete`
is the storage API the application uses. The laptop default writes under
`./data/artifacts`. `ARTIFACT_BACKEND=s3` uses the same protocol (ADR 0022);
boto3 stays behind `ObjectClient` and is an optional extra.

**Consistency:** blob-first write order (never a committed key without bytes),
compensating delete when metadata commit fails, previous-key GC on replace, and
grace-aware orphan reconciliation (`docs/artifact-storage-consistency.md`,
ADR 0009).

**Upload:** stream multipart bodies to `.incoming/` then atomic finalize to the
final key (`docs/large-upload-architecture.md`). Streaming ≠ resumability;
optional `X-Content-SHA256` ≠ deduplication. Default size cap remains 5 MiB.

**Ingestion:** committed artifacts enqueue durable Postgres `ingestion_jobs`
(PARSE→NORMALIZE→CHUNK→READY). Canonical text + hybrid chunks persist in
`document_chunks` (see `docs/chunking-and-representation.md` / ADR 0011).

**Retrieval (lexical baseline):** PostgreSQL FTS over succeeded-job chunks
(`docs/lexical-retrieval.md` / ADR 0012). Live default remains lexical.

**Semantic retrieval (measured):** dense + `chunk_embeddings` + hybrid RRF
(`cf-dense-1` / `cf-hybrid-rrf-1`) — `docs/semantic-retrieval-design.md` /
ADR 0013 / results JSON. MiniLM bakeoff: ADR 0014 /
`docs/minilm-bakeoff-results.json` (preferred real encoder; live default still
lexical). No LLM/RAG answers yet.

**Search tenancy:** product search is deny-by-default
(`POST /hackathons/{id}/search`, ADR 0015) — organizers own hackathon scope;
participants see only their own succeeded-job chunks.

**Live retrieval default (ADR 0018):** `cf-hybrid-rrf-1` via settings; roll back with
`RETRIEVAL_DEFAULT_VERSION=cf-lex-fts-1`. Ingest indexes curriculum embeddings by default.
Candidate `cf-hybrid-rerank-1` (ADR 0019) reranks hybrid shortlists; not live default yet.

**Leaderboards:** `leaderboard_entries` snapshot on evaluation succeed (ADR 0016);
`GET /challenges/{id}/leaderboard`; participants only after hackathon `closed`.

**Transactional outbox:** `outbox_events` written in the same TX as eval succeed /
hackathon close (ADR 0017); `OutboxRelay` delivers via pluggable sinks
(at-least-once; sink idempotency required). HTTP webhook sink (ADR 0021) when
`OUTBOX_WEBHOOK_URL` is set; otherwise logging. Run relay with
`python -m challengeforge.outbox`.

**Abuse budgets (ADR 0020):** Postgres fixed-window `rate_limit_buckets` per
authenticated subject + action (`submission_create`, `artifact_upload`,
`submission_submit`, `search`). Over budget → `429` + `Retry-After`. Kill switch:
`RATE_LIMIT_ENABLED=false`. Idempotent create replays do not consume quota.
Artifact HTTP uploads check budget before the body is streamed.

Object storage does not change submission use cases. The dual-write problem
stays behind the same protocol: blob (or PutObject) first, metadata commit
second, compensating delete on failure.

## 7. Current capacity assumptions

| Signal | Assumption |
|---|---|
| Concurrent users | 150–200 |
| Sustained interactive rps | ~20–40 on a quiet laptop with isolated load gen |
| Burst rps | ~50 (host-limited) |
| Process | 1 uvicorn process, which also claims evaluation jobs. Extra worker processes are optional |
| Cache | none |
| Queue | PostgreSQL evaluations table |
| Expensive plane | Resource-Aware Runtime v1 (budgets, pressure, adaptive concurrency) |

See [`interactive-isolated-load-profile.md`](interactive-isolated-load-profile.md),
[`resource-aware-runtime.md`](resource-aware-runtime.md),
[`adaptive-evaluation-v2.md`](adaptive-evaluation-v2.md) /
[`adaptive-evaluation-v3-audit.md`](adaptive-evaluation-v3-audit.md), and
[`hard-mix-pressure-results.md`](hard-mix-pressure-results.md)
(progressive synthetic evaluation — opt-in; default `legacy`; safe early-exit
requires `safe_to_terminate`; HTTP+worker hard mixes preserve decision agreement
while compute savings collapse on adversarial work).

Interactive p95 closed-loop feedback exists as an **experimental** control input
(`docs/interactive-feedback-control.md`, ADR 0007). Product defaults keep
`resource_interactive_p95_* = 0` (disabled). Hint publication defaults to
**async** (off the request path). Server wall p95 remains the experimental
controller signal; pool-wait/in-flight are observed only.

Untrusted **execution isolation** is the next control-plane boundary
(`docs/execution-isolation.md`, ADR 0008): synthetic process executor only;
participant code is not executed. Opt-in `synthetic_execution` evaluation mode
orchestrates the executor through the durable queue
(`docs/execution-evaluation-integration.md`) without accepting arbitrary uploads.
Worker-death ownership uses Windows Job Objects where available
(`docs/execution-ownership-recovery.md`). Selective resource budgets
(process/memory/CPU/workspace) are documented in
`docs/execution-resource-governance.md` — ownership ≠ governance ≠ sandbox.
Hostile participant code remains out of scope until a stronger isolation
boundary exists (`docs/execution-isolation-boundary.md`).

## 8. Important failure modes

- Duplicate submit click / lost response → mitigated by `Idempotency-Key` on create; a second *intentional* attempt must use a new key.
- Invalid state transition → `409 invalid_state_transition`.
- Missing/unknown identity → `401`; wrong role → `403`.
- Unique/FK violations → mapped to 409 or 404, not 500, when we catch them; unexpected integrity errors still 500 with a request id.
- Artifact put failure before insert → no submission row (client retries).
- Unexpected exceptions → `500` with `request_id`, no stack trace in the body; JSON logs include the exception.
- Evaluation capacity exhaustion → submissions stay durable QUEUED; backlog/pressure APIs tell the truth; workers shrink expensive concurrency.

## 9. Deliberate non-decisions

Not in this iteration, on purpose:

- Real authentication, sessions, SSO
- Redis, Kafka, Kubernetes, extra app services
- Object storage, CDN
- LLM, retrieval, tools, or an “Agent” type (interfaces reserved via `ExpensiveWorkSpec`)
- Vector database
- Horizontal scaling, read replicas, in-memory caches
- A product-grade SPA

AI later: a Challenge Assistant would be a new expensive-plane capability that
declares cost/concurrency through the resource-aware runtime, and reads
`ChallengeSpecification` plus submission evidence. It must not own the
submission state machine.
