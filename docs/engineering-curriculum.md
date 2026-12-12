# ChallengeForge engineering curriculum record

Rolling log of fast-build curriculum milestones.  
**Built ≠ Understood ≠ Can design ≠ Can defend in an interview.**

---

## Write-up chunks in the app (current)

| Field | Entry |
|---|---|
| Decision | **KEEP** the existing ingestion loop inside the app process, and read chunks instead of re-scoring |
| What the user sees | The line a matched term came from, and identical passages shared by two participants |
| Concepts learned | `document_chunks` already has the line and the hash. A short passage and a second hand-in from the same person are not the pattern |
| Alternatives understood | An LLM judge · fuzzy similarity · a penalty the app applies by itself |
| Evidence | ADR 0029, `GET /submissions/{id}/evidence`, `GET /challenges/{id}/shared-text`, tests |
| Unchanged | The stored score stays the score. Shared text is a comparison, not a verdict |

---

## Embedded evaluation worker

| Field | Entry |
|---|---|
| Decision | **KEEP** the existing worker loop inside the app process |
| What the user sees | A submitted write-up reaches a score without a second process |
| Concepts learned | `SKIP LOCKED` already allows the app loop and `python -m challengeforge.worker` to claim different rows. The lifespan must not dispose the engine the API is using |
| Alternatives understood | Score inside the submit request · leave the CLI as the only scorer |
| Evidence | `evaluation_embedded_worker`, lifespan start/stop, API test that waits without `drain` |
| Unchanged | Experiments and the test app keep the flag off so they do not join the measured pool |

---

## Submission write-up

| Field | Entry |
|---|---|
| Decision | **KEEP** the existing artifact upload on the submission page |
| What the user sees | Attach or replace a file before Submit, and the file's name after refresh |
| Concepts learned | The storage key stays a generated id. The name is display only, and it is the basename |
| Alternatives understood | Score an empty submit · put the original filename in the object key |
| Evidence | `submission.html`, `artifact_filename`, `0020_artifact_filename`, API test |
| Unchanged | Submit still queues evaluation. The size cap and upload rate limit stay where they were |

---

## Rubric dry-run

| Field | Entry |
|---|---|
| Decision | **KEEP** a sample score that calls the artifact scorer and stores nothing |
| What the user sees | Paste a write-up on the criterion form and read the same matched and missing terms a submission would get |
| Concepts learned | A preview that can drift from the worker is a second product. The cap is the artifact cap so the sample cannot outgrow a real submission |
| Alternatives understood | Score on save · queue a fake submission · a separate preview model |
| Evidence | `POST /api/v1/organizer/rubric-preview`, `score_sample`, tests |
| Unchanged | Published rubrics stay fixed. The dry-run is not an evaluation |

---

## Authored match terms

| Field | Entry |
|---|---|
| Decision | **KEEP** explicit terms as the answer key, with a whole-word plural fold |
| What the user sees | Terms that count on the challenge, and a draft rubric that can be replaced before publish |
| Concepts learned | The description explains the criterion. It should not be a hidden word list. Published scores stay tied to the terms that produced them |
| Alternatives understood | Prefix match · stem the sentence forever · edit a published rubric · LLM judge |
| Evidence | ADR 0025, `application/rubric.py`, `0019_criterion_match_terms`, tests |
| Unchanged | Weights, the 0–100 coverage formula, v1 breakdowns still render |

---

## Organizer criteria

| Field | Entry |
|---|---|
| Decision | **KEEP** the existing criteria list; the form now sends every row |
| What the user sees | Add and remove weighted criteria, up to 20, names unique ignoring case |
| Concepts learned | A local UI should use the same limits the API enforces, so the cap still holds when another client appears |
| Alternatives understood | One hardcoded criterion · prefix stemming so `retries` matches `retry` |
| Not taken | Prefix matching. It marks unrelated words once write-ups get longer |
| Evidence | `organizer.html`, `MAX_EVALUATION_CRITERIA`, API tests |

---

## Server sessions

| Field | Entry |
|---|---|
| Decision | **KEEP** an httpOnly session cookie after a password check |
| What changed | `X-User-Id` and `cf_user_id` no longer establish identity |
| Concepts learned | The client must not choose the subject of tenancy and rate limits; store a token hash, not the token |
| Alternatives understood | Header identity · JWT in local storage · server session |
| Evidence | ADR 0024, `identity/sessions.py`, tests |
| Dev sign-in | Seeded users, password `dev`. Load experiments may set `AUTH_ALLOW_USER_HEADER=true` |

Suggested interview prompts:

1. Why is the session token hashed in the database?  
2. Why does an httpOnly cookie beat a user id in local storage?  
3. What still has to be true before this is production authentication?  
4. Why can a signed-in request ignore `X-User-Id`?

---

## Criteria rubric

| Field | Entry |
|---|---|
| Decision | **KEEP** weighted term coverage as the legacy product score |
| What the user sees | Total 0–100 plus, per criterion, matched terms and missing terms |
| Concepts learned | Use the data the product already stores; keep the experiment hash off the public score |
| Alternatives understood | Hash score · LLM judge · term rubric |
| Evidence | ADR 0023, `docs/criteria-rubric-design.md`, `application/rubric.py`, tests |
| Unchanged | Queue, worker claim, leaderboard snapshot. The snapshot now stores this score |

Suggested interview prompts:

1. Why is the score a coverage ratio instead of a model call?  
2. What should a binary upload score, and why?  
3. Where does the old fingerprint go, and who is allowed to see it?  
4. How does a heavier criterion move the total?

---

## S3-compatible artifact storage

| Field | Entry |
|---|---|
| Decision | **KEEP** `S3ArtifactStorage` on the existing protocol; **HOLD** filesystem as the laptop default |
| Config | `ARTIFACT_BACKEND=filesystem\|s3`; bucket + optional endpoint; boto3 is the `s3` extra |
| Concepts learned | Vendor seam vs use-case code; PutObject is atomic per object; staging stays local; DeleteObject idempotence vs “was removed” |
| Alternatives understood | Filesystem only · boto3 in services · protocol adapter |
| Evidence | ADR 0022, `docs/s3-artifact-storage-design.md`, `storage/s3.py`, tests |
| Unchanged | Blob-then-metadata, compensating delete, orphan grace (ADR 0009) |

Suggested interview prompts:

1. Why does the submission service not import boto3?  
2. Where do bytes live before `PutObject`, and why?  
3. Why is the default still the filesystem?  
4. S3 delete succeeds when the key is already gone. What should `delete` return, and why?

---

## Outbox HTTP Webhook Sink

| Field | Entry |
|---|---|
| Decision | **KEEP** `HttpWebhookNotificationSink` (httpx) behind `NotificationSink` |
| Config | `OUTBOX_WEBHOOK_URL` (empty → logging); optional secret + timeout |
| Delivery | POST JSON + `Idempotency-Key`; non-2xx stays pending |
| Concepts learned | Completing outbox with a real side effect; at-least-once + receiver dedupe; sink vs relay responsibilities |
| Alternatives understood | Sync notify after commit · Kafka fan-out · HTTP webhook sink |
| Evidence | ADR 0021, `docs/outbox-webhook-sink-design.md`, `outbox/sinks.py`, tests |
| Runner | `python -m challengeforge.outbox` |

Suggested interview prompts:

1. Why is HTTP delivery outside the business transaction?  
2. What must a webhook receiver do with duplicate `Idempotency-Key` values?  
3. How does the relay recover from a 500 without a backoff table?  
4. When would you replace HTTP polling with a message bus?

---

## Rate Limits / Abuse Budgets

| Field | Entry |
|---|---|
| Decision | **KEEP** Postgres fixed-window `rate_limit_buckets` per actor+action |
| Actions | `submission_create` · `artifact_upload` · `submission_submit` · `search` |
| HTTP | `429 rate_limited` + `Retry-After` |
| Concepts learned | Fixed vs sliding window; why counters must commit independently of read-only requests; idempotent replay must not burn quota |
| Alternatives understood | In-process counters · Redis token bucket · Postgres buckets |
| Evidence | ADR 0020, `docs/rate-limits-design.md`, `application/rate_limits.py`, tests |
| Kill switch | `RATE_LIMIT_ENABLED=false` |

Suggested interview prompts:

1. Why not keep rate-limit counters only in process memory?  
2. Why commit the counter even when the business request later fails or is read-only?  
3. Should an idempotent create replay consume quota? Why or why not?  
4. When would you graduate from Postgres buckets to Redis?

---

## Cross-Encoder Rerank

| Field | Entry |
|---|---|
| Decision | **HOLD promote** rerank; stage implemented as `cf-hybrid-rerank-1` |
| Measured | Hybrid MRR 0.95 > curriculum-overlap rerank 0.81 on same corpus |
| Concepts learned | Candidate gen vs ranking; why a weak reranker can hurt; at-least-measure-before-promote |
| Alternatives understood | Cross-encoder-only · score soup · hybrid→rerank |
| Evidence | ADR 0019, `docs/rerank-bakeoff-results.json`, `retrieval/rerank.py` |
| Live default | Unchanged (`cf-hybrid-rrf-1`, ADR 0018) |

---

## Promote Hybrid Default

| Field | Entry |
|---|---|
| Decision | **KEEP live default `cf-hybrid-rrf-1`** via `Settings.retrieval_default_version` |
| Rollback | `RETRIEVAL_DEFAULT_VERSION=cf-lex-fts-1` |
| Encoder | `retrieval_embedding_provider=curriculum` (default); optional minilm/stub |
| Ingest | Embeddings indexed in same TX as chunk persist |
| Evidence | ADR 0018, `docs/promote-hybrid-default-design.md`, tests |

---

## Transactional Outbox

| Field | Entry |
|---|---|
| Decision | **KEEP Postgres `outbox_events` + poll relay + pluggable sink** |
| Concepts learned | Dual-write problem; same-TX enqueue; at-least-once; sink idempotency; SKIP LOCKED claim |
| Alternatives understood | Sync notify after commit · external queue dual-write · CDC · outbox |
| Evidence in repo | ADR 0017, `docs/transactional-outbox-design.md`, `challengeforge.outbox`, tests |
| Events | `evaluation.succeeded` · `hackathon.closed` |

Suggested interview prompts:

1. What is the dual-write problem between a DB and a webhook?  
2. How does a transactional outbox fix it?  
3. Why is delivery at-least-once, and what must sinks do?  
4. Why prefer SKIP LOCKED over a single locked poller row?

---

## Leaderboard Consistency

| Field | Entry |
|---|---|
| Decision | **KEEP Postgres `leaderboard_entries` snapshot** upserted in same TX as eval succeed |
| Concepts learned | Snapshot vs live query; publish gate; deterministic tie-break; `RANK()` |
| Alternatives understood | Live ORDER BY evaluations · Redis ZSET · TX snapshot |
| Evidence in repo | ADR 0016, `docs/leaderboard-consistency-design.md`, migration `0015` |
| Visibility | Organizer always; participants after hackathon `closed` |

---

## Search Tenancy / Authz

| Field | Entry |
|---|---|
| Decision | **KEEP deny-by-default effective SQL scope** via `resolve_retrieval_scope` |
| Concepts learned | Tenancy in retrieval; client filters cannot widen; join-based enforcement |
| Alternatives understood | App post-filter · Postgres RLS · deny-by-default SQL filters |
| Evidence in repo | ADR 0015, `docs/search-tenancy-design.md`, `retrieval/authz.py`, search API |
| Policy | Organizer = owned hackathon; participant = own submissions only |

---

## MiniLM Bakeoff

| Field | Entry |
|---|---|
| Decision | **KEEP MiniLM as preferred real encoder**; curriculum stays offline/CI demo; **live default still lexical** |
| Concepts learned | Educational encoder ≠ production claim; same-corpus bakeoffs; optional heavy deps (`[embeddings]`) |
| Alternatives understood | Curriculum concept-v1 · MiniLM-L6-v2 · stub hash · (deferred E5/BGE, cross-encoder) |
| Experiment | `scripts/minilm_bakeoff_experiment.py` → `docs/minilm-bakeoff-results.json` |
| Measured | Lex MRR 0.75 / para-zero 2; curriculum hybrid MRR 1.0; MiniLM hybrid MRR 0.9; both dense/hybrid para-zero 0 |
| Evidence proves | Real MiniLM closes paraphrase gap vs lexical; curriculum can outperform MiniLM on a jargon-tuned toy corpus |
| Does not prove | MiniLM ranking quality at scale; that curriculum generalizes; RAG quality |
| Can explain | Why curriculum beating MiniLM here is not a production claim; why live default stays lexical |
| Still cannot explain confidently | When to promote hybrid live; cross-encoder value; E5/BGE vs MiniLM |
| Evidence in repo | ADR 0014, bakeoff results JSON |
| Reconsideration triggers | Larger corpus · promote-hybrid · identifier regressions · stronger local models |

Suggested interview prompts:

1. Why might a hand-tuned toy encoder beat MiniLM on a 10-query set?  
2. What does a fair encoder bakeoff hold constant?  
3. Why keep heavy embedding deps optional?  
4. When would you flip the live default to hybrid?

---

## Semantic Retrieval Implementation

| Field | Entry |
|---|---|
| Decision | **KEEP hybrid RRF as candidate default** (`cf-hybrid-rrf-1`); live default still `cf-lex-fts-1` |
| Concepts learned | Bi-encoder geometry; `embedding_version`; cosine on L2-normalized vectors; RRF fusion; lexical vs dense failure split |
| Alternatives understood | Dense-only · hybrid RRF · stub (CI) · curriculum concept encoder · optional MiniLM · dedicated vector DB (deferred) |
| Experiment | `scripts/semantic_retrieval_experiment.py` → `docs/semantic-retrieval-results.json` |
| Measured | Lexical paraphrase zero-hits=2; dense=0; hybrid Recall@5=1.0 / MRR=1.0 on judged queries (curriculum encoder) |
| Evidence proves | Semantic retrieval can recover paraphrase misses lexical fails; hybrid preserves exact/identifier wins |
| Does not prove | Production MiniLM/E5 quality at scale; web-scale ANN; RAG answer quality (partially addressed by ADR 0014 bakeoff) |
| Can explain | Why hybrid beats either alone on this corpus; why stub ≠ semantic proof; why version embeddings |
| Still cannot explain confidently | Best RRF depth in production; when to add cross-encoder rerank |
| Evidence in repo | ADR 0013, design doc, results JSON, `challengeforge.retrieval.dense` / `.embeddings` |
| Reconsideration triggers | Scale · MiniLM comparison (done → ADR 0014) · identifier regressions · ranking-only failures · tenancy |

Suggested interview prompts (design-level; not marked mastered):

1. Bi-encoder vs cross-encoder — when do you use each?  
2. Why keep lexical search after adding embeddings?  
3. What is Reciprocal Rank Fusion and why prefer it over weighted score soup early?  
4. What does `embedding_version` protect you from?  
5. pgvector vs Pinecone — how do you decide?  
6. Why is a hash-stub encoder insufficient as “semantic search”?  
7. How do you compare dense vs lexical fairly?  
8. What failure mode motivated this milestone from the lexical baseline?

---

## Lexical Retrieval Baseline

| Field | Entry |
|---|---|
| Decision | KEEP PostgreSQL lexical FTS baseline (`ts_rank_cd`, not BM25) |
| Evidence in repo | ADR 0012, `docs/lexical-retrieval.md`, results JSON |
| Open hypothesis | Paraphrase / semantic_gap → addressed by semantic design (ADR 0013) |

Suggested interview prompts (lexical):

1. Why isn't exact substring matching enough?  
2. What does an inverted index buy you?  
3. What is TF-IDF?  
4. What problem does BM25 solve?  
5. How does PostgreSQL full-text search tokenize text?  
6. What is `tsvector` / `tsquery`?  
7. Why does lexical retrieval miss paraphrases?  
8. Recall@K vs MRR?  
9. Candidate generation vs ranking?  
10. When does lexical remain valuable after vectors?

---

## Chunking & Representation

| Field | Entry |
|---|---|
| Decision | KEEP hybrid structure-aware chunking + char budget; Postgres `document_chunks` |
| Evidence in repo | ADR 0011, `docs/chunking-and-representation.md` |

---

## Prior milestones (pointers)

| Milestone | Decision | Doc |
|---|---|---|
| Ingestion pipeline reliability | KEEP Postgres durable jobs | `docs/ingestion-pipeline-reliability.md` / ADR 0010 |
| Large uploads | KEEP stream + finalize | `docs/large-upload-architecture.md` |
| Artifact consistency | BLOB-FIRST + compensate + reconcile | `docs/artifact-storage-consistency.md` / ADR 0009 |
| Isolation boundary | KEEP subprocess for trusted synthetic only | `docs/execution-isolation-boundary.md` / ADR 0008 |
