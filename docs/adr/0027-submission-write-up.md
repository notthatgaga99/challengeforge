# ADR 0027: Attach the write-up before submit

## Status

Accepted.

## Context

The artifact upload route already stores the file the rubric scores. The
submission page only offered Submit and Cancel. A participant who used the
page submitted an empty artifact, and that scores 0. The storage key is a
generated id, so the page cannot recover the name the participant chose.

## Decision

1. **KEEP** `POST /submissions/{id}/artifact` as the only upload path.
2. The submission page, while the submission is still `created` and owned by
   the signed-in participant, offers a file input and Attach / Replace.
3. Store `artifact_filename` as the basename, at most 200 characters. It is
   not used as the object key.
4. Submit still queues evaluation. An empty artifact remains a valid submit
   and still scores 0. The page says so.
5. The size cap and the upload rate limit stay on the existing route.

## Alternatives

| Option | Why not |
|---|---|
| Put the original filename in the object key | Names collide and can carry path segments |
| Block submit until a file exists | The API already accepts an empty artifact and scores it as 0; hiding that would be a second rule |

## Related

ADR 0020 (upload rate limit), ADR 0023 (the rubric reads the artifact).
