# ADR 0025: Score the terms the organizer wrote

## Status

Accepted.

## Context

ADR 0023 turned the criterion name and description into the answer key.
"Client retries failed calls" required both `retry` and `retries`, so a
write-up that used the natural plural missed a point. A prefix rule would
also mark `article` for `art`. The description is what participants read. It
is not the list of words the score should demand.

## Decision

1. **KEEP** weighted coverage as the product score.
2. Each criterion stores match terms: the words or short phrases that count.
   The description stays explanatory and is not tokenized when terms are set.
3. Criteria saved before this field existed still derive terms from the name
   and description, so those challenges remain scorable.
4. A term matches when its words appear in order as whole tokens. A regular
   plural folds onto the singular (`retries`/`retry`, `logs`/`log`,
   `structured logs`/`structured log`). `article` does not match `art`.
   `retrying` does not match `retry`.
5. A draft rubric can be replaced. A published rubric cannot. Scores already
   given stay tied to the terms that produced them.
6. New evaluations are tagged `criteria_rubric_v2`. Stored v1 breakdowns
   still render.
7. Do **not** add an LLM judge, embeddings, or synonym lists in this slice.

## Alternatives

| Option | Why not |
|---|---|
| Prefix match | `art` marks `article` as soon as write-ups get longer |
| Stem the description forever | The sentence stays a hidden answer key |
| Edit a published rubric | Past scores would no longer mean the terms participants were judged on |

## Related

ADR 0023 (weighted term rubric).
