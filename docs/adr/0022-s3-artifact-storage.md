# ADR 0022: S3-compatible artifact storage behind the blob protocol

## Status

Accepted. **KEEP the adapter. HOLD flipping the laptop default off filesystem.**

## Context

ADR 0009 kept blob-first writes on the local filesystem and deferred object
storage until multi-node sharing was a real requirement. The application
already depends on `ArtifactStorage`, not on directory paths. That seam is
the right place to add S3 without reopening submission consistency.

## Decision

1. **KEEP** `S3ArtifactStorage` implementing the existing protocol.
2. Vendor I/O sits behind `ObjectClient`. boto3 is an optional `s3` extra.
3. **HOLD** `ARTIFACT_BACKEND=filesystem` as the default. Select `s3` with
   `ARTIFACT_S3_BUCKET` (and an endpoint for MinIO).
4. HTTP staging stays on local disk (`.incoming`). Only a complete file is
   `PutObject`. The staging file is removed after a successful put.
5. Content-Type is object metadata, not a sidecar file.
6. Compensating delete and orphan reconciliation stay protocol calls.
7. Do **not** add presigned browser uploads, multipart/resumable upload, or
   content-addressed keys.

## Alternatives

| Option | Why not |
|---|---|
| Call boto3 from submission services | Leaks the vendor into use cases |
| Make S3 the default now | No multi-node measurement; laptop path must stay zero-dependency |
| Hand-rolled SigV4 | boto3 already solves signing when the extra is installed |

## Consequences

- A second API process can share finalized artifacts when both use the same bucket.
- Crash window is unchanged: blob then metadata. A failed metadata commit still compensates with `delete`.
- `DeleteObject` is idempotent in S3, so the adapter heads first and reports whether an object was actually removed.

## Related

ADR 0009 (blob-first consistency), ADR 0001 (modular monolith).
