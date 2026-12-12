# Criteria rubric

**Status:** KEEP — weighted term coverage, legacy evaluator path  
**ADR:** `docs/adr/0023-criteria-rubric.md`, amended by `docs/adr/0025-authored-match-terms.md`

## 1. Problem

A participant sees one score. That score did not read the criteria stored on
the challenge, so the leaderboard could not be explained.

## 2. Decision

1. When the organizer writes match terms, those terms are the answer key.
   The description is what participants read and is not tokenized.
2. When match terms are empty, terms are still the distinct words of length
   ≥ 2 in the name and description, minus a small stopword list.
3. A term matches when its words appear in order as whole tokens. A regular
   plural folds onto the singular. `retries` counts for `retry`. `article`
   does not count for `art`.
4. `score = nearest integer of 100 × Σ(coverage × weight) / Σ(weight)`.
5. The breakdown is `criteria[]` on the evaluation response: name, weight,
   matched, missing. Matched and missing show the organizer's terms.
6. Binary blobs (a NUL in the first 1 KiB) and absent artifacts contribute
   no text, so every term is missing and the score is 0.
7. Progressive and synthetic experiment modes keep their own scores.
8. A draft rubric can be replaced. A published rubric stays fixed.
9. An organizer can score a pasted sample against the terms currently on
   the form. That call uses the artifact scorer, stores nothing, and cannot
   change a leaderboard. The sample is capped at the same 200,000 characters
   as an artifact.

## 3. How criteria are defined

The organizer form sends up to 20 criteria. Each weight is from 1 to 100.
Names are unique ignoring case. Each criterion has up to 12 terms, one word
or phrase per line. "Suggest from description" fills those lines from the
same split the fallback scorer uses, and the organizer can edit them before
save. The challenge page lists the terms that count.

## 4. Non-goals

Synonyms, embeddings, prefixes inside a word, human review queues.
