"""S3-compatible ArtifactStorage (ADR 0022).

Domain code never imports boto3. This module adapts a narrow object client
onto the same protocol as the filesystem backend. Staging uploads stay on
local disk; only finalized keys are PutObject.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Protocol

from challengeforge.storage.keys import validate_artifact_key, validate_key_prefix

_MISSING_CODES = frozenset(
    {"NoSuchKey", "404", "NotFound", "NoSuchBucket"}
)


def _is_missing(exc: Exception) -> bool:
    response = getattr(exc, "response", None)
    if not isinstance(response, dict):
        return False
    code = str((response.get("Error") or {}).get("Code") or "")
    status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
    return code in _MISSING_CODES or status == 404


def _epoch(value: Any) -> float | None:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.timestamp()
    return None


class ObjectClient(Protocol):
    """Vendor seam: one complete object per call (not multipart upload)."""

    def put_object(self, key: str, body: bytes, content_type: str) -> None: ...

    def get_object(self, key: str) -> bytes: ...

    def head_object(self, key: str) -> float | None:
        """Last-modified epoch, or None when the key is absent."""

    def delete_object(self, key: str) -> bool:
        """True when an object was removed."""

    def list_objects(self, prefix: str) -> Iterable[str]: ...


class Boto3ObjectClient:
    """boto3 S3 client adapter. Construct via ``build_boto3_object_client``."""

    def __init__(self, client: Any, bucket: str) -> None:
        self._client = client
        self._bucket = bucket

    def put_object(self, key: str, body: bytes, content_type: str) -> None:
        self._client.put_object(
            Bucket=self._bucket,
            Key=key,
            Body=body,
            ContentType=content_type or "application/octet-stream",
        )

    def get_object(self, key: str) -> bytes:
        try:
            response = self._client.get_object(Bucket=self._bucket, Key=key)
        except Exception as exc:
            if _is_missing(exc):
                raise FileNotFoundError(key) from exc
            raise
        return response["Body"].read()

    def head_object(self, key: str) -> float | None:
        try:
            response = self._client.head_object(Bucket=self._bucket, Key=key)
        except Exception as exc:
            if _is_missing(exc):
                return None
            raise
        mtime = _epoch(response.get("LastModified"))
        return 0.0 if mtime is None else mtime

    def delete_object(self, key: str) -> bool:
        # DeleteObject succeeds when the key is already gone. Head first so
        # ArtifactStorage.delete can report whether bytes were removed.
        if self.head_object(key) is None:
            return False
        self._client.delete_object(Bucket=self._bucket, Key=key)
        return True

    def list_objects(self, prefix: str) -> Iterable[str]:
        paginator = self._client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self._bucket, Prefix=prefix):
            for obj in page.get("Contents") or []:
                key = obj.get("Key")
                if key:
                    yield key


class S3ArtifactStorage:
    """Object storage behind ArtifactStorage. Incoming bytes stay local."""

    def __init__(self, client: ObjectClient, staging_root: Path) -> None:
        self._client = client
        self._staging_root = Path(staging_root)
        self._staging_root.mkdir(parents=True, exist_ok=True)

    def put(self, key: str, data: bytes, content_type: str) -> str:
        validate_artifact_key(key)
        self._client.put_object(
            key, data, content_type or "application/octet-stream"
        )
        return key

    def put_from_path(self, key: str, source: Path, content_type: str) -> str:
        """Publish a complete local file. Source is removed only after PutObject."""
        validate_artifact_key(key)
        src = Path(source)
        if not src.is_file():
            raise FileNotFoundError(str(source))
        data = src.read_bytes()
        self._client.put_object(
            key, data, content_type or "application/octet-stream"
        )
        try:
            src.unlink()
        except OSError:
            pass
        return key

    def get(self, key: str) -> bytes:
        validate_artifact_key(key)
        return self._client.get_object(key)

    def exists(self, key: str) -> bool:
        validate_artifact_key(key)
        return self._client.head_object(key) is not None

    def delete(self, key: str) -> bool:
        validate_artifact_key(key)
        return self._client.delete_object(key)

    def iter_keys(self, prefix: str = "") -> Iterable[str]:
        # Validate before the generator starts so a bad prefix fails at the call.
        validate_key_prefix(prefix)
        return self._client.list_objects(prefix)

    def mtime(self, key: str) -> float | None:
        validate_artifact_key(key)
        return self._client.head_object(key)

    def incoming_root(self) -> Path:
        root = self._staging_root / ".incoming"
        root.mkdir(parents=True, exist_ok=True)
        return root


def build_boto3_object_client(settings: Any) -> Boto3ObjectClient:
    """Build a live client. Requires the optional ``s3`` extra and a bucket."""
    bucket = (getattr(settings, "artifact_s3_bucket", None) or "").strip()
    if not bucket:
        raise ValueError(
            "ARTIFACT_S3_BUCKET is required when ARTIFACT_BACKEND=s3."
        )
    try:
        import boto3
    except ImportError as exc:
        raise RuntimeError(
            "S3 artifact backend requires boto3. Install the s3 extra: "
            "pip install 'challengeforge[s3]'."
        ) from exc
    endpoint = (getattr(settings, "artifact_s3_endpoint_url", None) or "").strip() or None
    access_key = (getattr(settings, "artifact_s3_access_key_id", None) or "").strip() or None
    secret = (getattr(settings, "artifact_s3_secret_access_key", None) or "").strip() or None
    client = boto3.client(
        "s3",
        region_name=getattr(settings, "artifact_s3_region", None) or "us-east-1",
        endpoint_url=endpoint,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret,
    )
    return Boto3ObjectClient(client, bucket)
