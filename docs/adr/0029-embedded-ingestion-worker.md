# ADR 0029: Chunk write-ups in the app process

## Status

Accepted.

## Context

Uploading a write-up queues an ingestion job. The evaluation loop now runs
inside the API process (ADR 0028), but nothing claims the ingestion queue.
Line evidence and shared-text comparisons read `document_chunks`, so on a
laptop those chunks never appear.

## Decision

1. **KEEP** `IngestionWorker.run_forever` as the only chunking loop.
2. The app lifespan starts that loop when `ingestion_enabled` and
   `ingestion_embedded_worker` are both true (the default). Shutdown sets the
   stop event and waits, then disposes the engine.
3. Tests and capacity experiments set `ingestion_embedded_worker` false so
   they do not claim jobs they did not count.
4. The worker still takes an explicit session factory and storage. The helper
   uses the engine and storage the app already opened.

## Alternatives

| Option | Why not |
|---|---|
| Chunk inside the upload request | A large file would hold the request, and a failed request could leave a partial parse |
| Leave ingestion as a second process the operator must remember | The laptop already forgot the evaluation process once |

## Related

ADR 0010 (ingestion), ADR 0028 (the same pattern for evaluation).
