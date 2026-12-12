# ADR 0026: Dry-run a rubric against a pasted sample

## Status

Accepted.

## Context

Organizers can write the terms that count, and then the only way to see the
score is to publish and wait for a participant. A second scorer, or a queued
fake submission, would either drift from the real score or land on the
leaderboard.

## Decision

1. **KEEP** `POST /api/v1/organizer/rubric-preview`.
2. The body is the criteria currently on the form plus a sample string. The
   sample is capped at 200,000 characters, the same ceiling as artifact text.
3. The handler calls `score_sample`, which decodes the text the way an
   artifact is decoded and then calls `score_rubric`.
4. The response is the score and the matched/missing lines. No challenge,
   submission, or evaluation row is written.
5. Only an organizer may call it. A participant still receives a score only
   after a real submission.
6. Do **not** treat the dry-run as an evaluation, and do **not** let it
   update a published rubric.

## Alternatives

| Option | Why not |
|---|---|
| Save, publish, and submit a sample | The score becomes a real leaderboard row |
| A separate preview formula | It will disagree with the worker |

## Related

ADR 0023 (weighted term rubric), ADR 0025 (authored match terms).
