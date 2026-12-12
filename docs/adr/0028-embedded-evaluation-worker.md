# ADR 0028: Score submissions in the app process

## Status

Accepted.

## Context

Submitting a write-up queues an evaluation. Nothing in the API process
claims that row. A score appears only after someone starts
`python -m challengeforge.worker`. On a laptop that second process is easy
to forget, so a submitted file stays queued.

The claim is already `SELECT ... FOR UPDATE SKIP LOCKED`. A loop in the app
and a separate worker process can both run.

## Decision

1. **KEEP** `EvaluationWorker.run_forever` as the only scoring loop.
2. The app lifespan starts that loop when `evaluation_embedded_worker` is
   true (the default). Shutdown sets the stop flag and waits, then disposes
   the engine. It does not call `run_worker()`, which would dispose the
   engine the API still uses.
3. Tests and capacity experiments set the flag false so they do not claim
   jobs the measurement assigned to a counted worker.
4. `python -m challengeforge.worker` stays the way to add workers.

## Alternatives

| Option | Why not |
|---|---|
| A second scoring implementation inside the request | Two scorers drift, and the request would wait on the rubric |
| Default the flag off and document the CLI | The page already tells the participant a score is coming |

## Related

ADR 0023 (the rubric), ADR 0027 (the file that gets scored).
