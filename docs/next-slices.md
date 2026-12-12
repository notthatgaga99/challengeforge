# Next slices

Written for an executor that has not read the history. Do the slices in order.

Slices 1 through 8, including 6b, are on main.
Each one stayed small, kept the scoring formula, and ended with proof.
The sections below are the record of how they were built.

## What this product is for

Organizers of a local hackathon define a rubric. Participants hand in a
write-up. The app scores it and shows which terms matched and which were
missing.

Growth here means drawing conclusions from data the app already stores, and
showing them to the organizer at the moment they decide something. It does not
mean adding a model, a store, or a service. Three stored sources are the
material:

| Source | Where | What it already holds |
|---|---|---|
| Rubric breakdown | `evaluations.result_metadata` (evaluator `criteria_rubric_v2`, read with `public_criteria` in `application/rubric.py`) | Per submission, per criterion: matched and missing terms |
| Write-up chunks | `document_chunks` (ingestion pipeline, ADR 0010/0011) | Each write-up split into chunks with `content`, `content_sha256`, `line_start`, `line_end` |
| Rubric | `evaluation_criteria` | Criterion name, weight, `match_terms` (the answer key) |

Nothing below re-scores a published submission. Published scores stay tied to
the terms that produced them (ADR 0025).

## Rules for every slice

- Python: `.venv\Scripts\python.exe`. PowerShell: use `;`, not `&&`.
- Tests: `.venv\Scripts\python.exe -m pytest <files> -q`. Tests build the
  schema with `create_all`, not Alembic.
- New column: add it to `persistence/models.py` and add an Alembic revision
  after the latest one in `alembic/versions/`. The laptop database is not
  Alembic-stamped; for a browser check, apply the column with
  `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` from a temp script, then delete
  the script. Never run `alembic upgrade head` or `stamp` against it.
- Browser check: `.venv\Scripts\python.exe scripts\run_dev.py` (port 8000).
  Seeded users: Ada (organizer), Pat and Riley (participants), password `dev`,
  chosen from the sign-in dropdown. Stop the server afterwards.
- Organizer-only reads use the same check as listing a challenge's
  submissions: `require_organizer` plus the hackathon's `organizer_id` must be
  the actor. Participants get 403.
- Do not commit or push unless asked.

## Slice 1: start a submission without typing JSON

Problem: `web/templates/challenge.html` shows a textarea defaulting to
`{"notes":""}` and refuses to continue if it does not parse. The rubric never
reads it.

Do:

1. In `challenge.html`, replace the textarea and Create button with one
   button, "Start submission". On click, POST
   `/api/v1/challenges/{id}/submissions` with body `{"metadata": {}}` and a
   new `Idempotency-Key` (`crypto.randomUUID()`), then go to
   `/submissions/{id}` as the page already does.
2. In `submission.html`, omit the Metadata heading and block when the
   metadata object is empty.

Keep: the API field `metadata` (the load experiments send `workload_class`
through it). Empty hand-ins are still allowed and score 0.

Proof: existing tests pass. Add a test that GET of the challenge page has no
`id="metadata"`. Browser: as Pat, start, attach a file, submit, see a score.

## Slice 2: make the README true

`README.md` says there is no real authentication, identity is `X-User-Id`,
and a score needs `python -m challengeforge.worker`. All three are false now.

Do: rewrite those sentences and the diagram to match `docs/architecture.md`.
Sign-in is a server session (`cf_session`, ADR 0024); seeded users use
password `dev`; one uvicorn process scores submissions (ADR 0028); the worker
command adds capacity. Leave the measured capacity paragraph unchanged.

Proof: no README sentence contradicts `docs/architecture.md`.

## Slice 3: the experiments sign in the way the app requires

The scripts in `scripts/*_experiment.py` and `scripts/interactive_*profile.py`
send `X-User-Id`, which the app ignores unless `auth_allow_user_header` is
true. Each `Settings(...)` passed to `create_app` already sets
`evaluation_embedded_worker=False`.

Do: on those same settings objects add `auth_allow_user_header=True`. Change
nothing else. Do not touch `tests/conftest.py`.

Proof: grep shows every `create_app` settings object in `scripts/` carrying
both flags. Do not re-run capacity experiments.

## Slice 4: name and rank on the challenge page

`GET /api/v1/challenges/{id}/leaderboard` exists (owner organizer any time;
participants only after the hackathon closes). The challenge page never calls
it and lists submissions as raw ids.

Do:

1. Add `display_name` to `LeaderboardEntryView` in
   `application/leaderboards.py` and to `LeaderboardEntryResponse` in
   `api/schemas.py`, loaded from the users table in the same request.
2. In `challenge.html`, for the owning organizer, render rank, name, write-up
   filename, score, each linking to the submission. Submissions without a
   leaderboard row show "not scored yet".

Keep the participant visibility rule.

Proof: API test, organizer sees "Pat Participant" with the score; participant
on an open hackathon gets 403 on the leaderboard.

## Slice 5: which terms the write-ups miss

The first inference: what the cohort did not cover. Every stored breakdown
already lists missing terms; nobody counts them.

Do: add `GET /api/v1/challenges/{id}/term-coverage`, organizer only.

1. Load succeeded evaluations for the challenge with their submissions.
2. Rows whose submission has no `artifact_key` are empty hand-ins. Count them
   as `empty_hand_ins` and leave them out of everything below, or every term
   looks missed.
3. For the rest, parse with `public_criteria(result_metadata)`. For each
   (criterion, term): `scored_count` = write-ups scored, `missing_count` =
   write-ups where the term is in `missing`.
4. Response: `empty_hand_ins`, `scored_count`, and a list of
   `{criterion, weight, term, missing_count}` sorted by `missing_count`
   descending, then weight descending.
5. Organizer challenge page: a "Terms the write-ups missed" card listing each
   term with "missed by N of M".

Proof: two write-ups, both have `retry`, one has `structured log`: the result
is `structured log` 1 of 2, `retry` 0 of 2. A third submission with no file
raises `empty_hand_ins` to 1 and leaves the fractions unchanged. Participant
gets 403.

## Slice 6: terms that do not separate anyone

The second inference, from the same counts. A term every write-up matched
adds the same points to everyone, so it cannot change a rank. A term nobody
matched is either too hard or worded differently from how participants write.
Both are signals about the rubric, not the participants.

Do: in the same response, mark each term `everyone_matched` when
`missing_count == 0` and `scored_count >= 3`, and `nobody_matched` when
`missing_count == scored_count` and `scored_count >= 3`. Below 3 write-ups,
mark nothing: the sample is too small to say anything.

On the card, show those two groups separately with this wording:
"Every write-up matched these, so they do not change the ranking." and
"No write-up matched these. Check the wording before the next challenge."

Do not suggest replacement terms. Do not change the published rubric.

Proof: test with 3 write-ups where one term is in all three and another in
none; check both flags. With 2 write-ups, neither flag is set.

## Slice 6b: produce chunks in the app process

Slices 7 and 8 read `document_chunks`. Submissions already enqueue an
ingestion job when `ingestion_enabled` is true (`application/submissions.py`),
but only `IngestionWorker` (`ingestion/worker.py`) turns a job into chunks,
and nothing starts it in the app process. On a laptop, chunks never appear.

Do the same thing ADR 0028 did for evaluation:

1. Add `ingestion_embedded_worker: bool = True` to `config.py`, next to
   `ingestion_enabled`.
2. In `worker/__init__.py` style, add `start_embedded_ingestion` /
   `stop_embedded_ingestion` (or generalize the existing helpers) that create
   `IngestionWorker(worker_id="app-ingest", session_factory=get_session_factory(),
   storage=<the storage build_artifact_storage returned>, settings=settings)`
   (keyword-only arguments) and run `run_forever()` as an asyncio task, stopped
   with `request_stop()` and awaited with a timeout. Only start when both
   `ingestion_enabled` and `ingestion_embedded_worker` are true.
3. Start it in the `main.py` lifespan after the evaluation loop; stop it
   before `dispose_engine()`. Never dispose the engine from the helper.
4. Set `ingestion_embedded_worker=False` in `tests/conftest.py` and on every
   `Settings(...)` passed to `create_app` in `scripts/`.
5. Short ADR 0029 and one line in `docs/architecture.md`.

Proof: a test that starts the helper on the test app, uploads and submits a
text write-up, and polls until `document_chunks` has rows for that
submission. Browser: after submit, the database has chunks without starting
any other process.

## Slice 7: show where a term matched

The third inference: whether a match is real. A term found only once, in a
heading or a list of keywords, scores the same as one explained in prose. The
organizer should be able to see the line in one click.

Do: add `GET /api/v1/submissions/{id}/evidence`, visible to the owning
organizer and to the submitting participant.

1. Load the challenge's criteria and `scored_terms` for each.
2. Load the submission's `document_chunks` ordered by `ordinal`. If there are
   none (ingestion not finished or disabled), return
   `{"available": false}`.
3. For each matched term from the stored breakdown, find the first chunk
   where `term_matches(term, _canon_tokens(chunk.content))` is true. Return
   `{criterion, term, line_start, line_end, excerpt}`, with `excerpt` the
   chunk content cut to 240 characters.
4. In `submission.html`, under each matched term in the evaluation panel,
   show "line N" with the excerpt on expand.

This is a lookup, not a score. The score shown stays the stored one even if
the lookup disagrees; if a stored match has no chunk hit, say "not located".

Proof: a write-up with `retry` on line 3 returns `line_start` 3 for that term.
A submission without chunks returns `available: false`.

## Slice 8: the same text in two hand-ins

The fourth inference, across submissions. `document_chunks.content_sha256` is
already computed for every chunk. Two submissions to the same challenge
sharing a chunk hash contain identical text.

Do: add `GET /api/v1/challenges/{id}/shared-text`, organizer only.

1. SQL over `document_chunks` joined to `submissions` for this challenge:
   group by `content_sha256` having count of distinct `submission_id` >= 2.
2. Ignore chunks shorter than 200 characters, so headings and boilerplate do
   not flood it.
3. Ignore pairs where both submissions belong to the same participant.
4. Return pairs `{submission_a, submission_b, participant names,
   shared_chunks, shared_chars}` sorted by `shared_chars` descending.
5. Organizer challenge page: a "Shared text" card. Wording:
   "These hand-ins contain identical passages. This is not a verdict; open
   both and compare."

Exact hashes only. No embeddings, no fuzzy matching; the semantic index stays
a search feature.

Proof: two participants upload the same 300-character paragraph inside
different files; the pair appears with `shared_chunks` 1. Same paragraph from
one participant twice does not appear. A 50-character shared heading does not
appear.

## Not in scope

Registration, OAuth, JWT, Redis, Kafka, a neural reranker, an LLM judge,
grounded retrieval as a judge, prefix matching inside a word, synonyms,
S3 as the default store, scoring inside the submit request, editing a
published rubric, automatic penalties from slices 7 or 8.

Each of these was considered and parked, or would turn a signal for the
organizer into a decision the app makes without them.
