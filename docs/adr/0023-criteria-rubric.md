# ADR 0023: Score published criteria with a weighted term rubric

## Status

Accepted. Term source and plural matching are amended by ADR 0025.

## Context

Organizers already save named, weighted criteria. The legacy evaluator stored
a hash of the submission and the page showed only that number. The leaderboard
ranked a fingerprint. A model or a second scoring service would add a system
before the stored criteria were used.

## Decision

1. **KEEP** a weighted term rubric in the legacy evaluation path.
2. Coverage is the share of a criterion's terms (name + description) present
   in the artifact text. The score is the weight-averaged coverage, 0–100.
3. Persist one line per criterion on `result_metadata`. The participant API
   and submission page show matched and missing terms.
4. Missing or binary artifacts score 0. Criteria with no scorable terms add
   weight and no points.
5. The hash remains `workload_score` for the capacity experiment. It is not
   the product score when criteria exist.
6. Do **not** add an LLM judge for this slice.

## Alternatives

| Option | Why not |
|---|---|
| Keep the hash as the product score | Criteria the organizer wrote never affect the rank |
| LLM rubric | Unbounded, harder to test, not required to use the data we have |

## Related

ADR 0003 (async evaluation), ADR 0016 (leaderboard snapshot).
