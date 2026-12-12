# S3-compatible artifact storage

**Status:** KEEP adapter · HOLD default (`filesystem`)  
**ADR:** `docs/adr/0022-s3-artifact-storage.md`  
**Builds on:** ADR 0009 (`ArtifactStorage`, blob-then-metadata)

## 1. Problem

Finalized artifacts must be shareable across API and worker processes without
teaching submission code about buckets. The filesystem backend is correct for
one laptop and wrong as soon as two hosts need the same key.

## 2. Options

| Approach | Verdict |
|---|---|
| Filesystem only | Laptop default; not shared |
| boto3 inside use cases | Reject — vendor leak |
| **Protocol + S3 adapter, filesystem default** | **KEEP adapter / HOLD default** |

## 3. Decision

1. `ARTIFACT_BACKEND=filesystem|s3` (default filesystem).
2. `S3ArtifactStorage` maps `put` / `put_from_path` / `get` / `exists` / `delete` /
   `iter_keys` / `mtime` onto `ObjectClient`.
3. `Boto3ObjectClient` is the production client (ListObjectsV2 paginator,
   `NoSuchKey` → `FileNotFoundError`). Tests drive a fake client and an
   in-memory client; CI does not need MinIO.
4. Staging directory remains `artifact_root/.incoming` on local disk.
   `PutObject` is one complete object — not a resumable multipart upload.
5. Same key rules as the filesystem (`..`, absolute, backslash rejected).
6. Reconciliation grace still applies. S3 `LastModified` is the mtime.

## 4. Non-goals

Presigned uploads, bucket lifecycle, KMS, content-addressed dedup, changing
the 5 MiB cap.
