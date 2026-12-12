# Criteria rubric

**Status:** KEEP — weighted term coverage, legacy evaluator path  
**ADR:** `docs/adr/0023-criteria-rubric.md`

## 1. Problem

A participant sees one score. That score did not read the criteria stored on
the challenge, so the leaderboard could not be explained.

## 2. Decision

1. Terms are the distinct words of length ≥ 2 in the criterion name and
   description, minus a small stopword list.
2. A term matches when it appears in the artifact text. Matching is
   case-insensitive and whole-token.
3. `score = nearest integer of 100 × Σ(coverage × weight) / Σ(weight)`.
4. The breakdown is `criteria[]` on the evaluation response: name, weight,
   matched, missing.
5. Binary blobs (a NUL in the first 1 KiB) and absent artifacts contribute
   no text, so every term is missing and the score is 0.
6. Progressive and synthetic experiment modes keep their own scores.

## 3. How criteria are defined

The organizer form sends the same list the API already stores. Up to 20
criteria, each weight from 1 to 100, names unique ignoring case. The rubric
still matches whole tokens. A prefix rule (`retry` inside `retries`) would
mark unrelated words once write-ups get longer, so it is not used.

## 4. Non-goals

Synonyms, embeddings, partial credit inside a word, human review queues.
