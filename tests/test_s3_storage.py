"""S3 ArtifactStorage adapter — protocol, boto3 mapping, consistency (ADR 0022)."""

from __future__ import annotations

import io
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from challengeforge.application.artifacts import compensate_delete, reconcile_orphans
from challengeforge.config import Settings
from challengeforge.storage.factory import build_artifact_storage
from challengeforge.storage.filesystem import LocalFilesystemStorage
from challengeforge.storage.s3 import Boto3ObjectClient, S3ArtifactStorage


class MemoryObjectClient:
    """In-process object client. Exercises the adapter without AWS."""

    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str, float]] = {}

    def put_object(self, key: str, body: bytes, content_type: str) -> None:
        self.objects[key] = (body, content_type, time.time())

    def get_object(self, key: str) -> bytes:
        if key not in self.objects:
            raise FileNotFoundError(key)
        return self.objects[key][0]

    def head_object(self, key: str) -> float | None:
        item = self.objects.get(key)
        return None if item is None else item[2]

    def delete_object(self, key: str) -> bool:
        if key not in self.objects:
            return False
        del self.objects[key]
        return True

    def list_objects(self, prefix: str):
        for key in list(self.objects):
            if key.startswith(prefix):
                yield key


def _store(tmp_path: Path) -> tuple[S3ArtifactStorage, MemoryObjectClient]:
    client = MemoryObjectClient()
    return S3ArtifactStorage(client, staging_root=tmp_path), client


def test_put_get_roundtrip_and_content_type(tmp_path: Path):
    store, client = _store(tmp_path)
    key = store.put("submissions/a/file.txt", b"hello", "text/plain")
    assert store.exists(key)
    assert store.get(key) == b"hello"
    assert client.objects[key][1] == "text/plain"
    assert store.mtime(key) is not None


def test_missing_get_and_delete(tmp_path: Path):
    store, _client = _store(tmp_path)
    with pytest.raises(FileNotFoundError):
        store.get("submissions/missing.bin")
    assert store.exists("submissions/missing.bin") is False
    assert store.delete("submissions/missing.bin") is False
    assert store.mtime("submissions/missing.bin") is None


def test_rejects_parent_and_absolute_keys(tmp_path: Path):
    store, _client = _store(tmp_path)
    with pytest.raises(ValueError):
        store.put("../escape.txt", b"nope", "text/plain")
    with pytest.raises(ValueError):
        store.put("/abs/key", b"nope", "text/plain")
    with pytest.raises(ValueError):
        store.iter_keys("../")


def test_put_from_path_publishes_then_removes_source(tmp_path: Path):
    store, client = _store(tmp_path)
    source = tmp_path / "staged.bin"
    source.write_bytes(b"payload")
    key = store.put_from_path("submissions/a/staged.bin", source, "application/octet-stream")
    assert store.get(key) == b"payload"
    assert not source.exists()
    assert client.objects[key][1] == "application/octet-stream"


def test_put_from_path_keeps_source_when_put_fails(tmp_path: Path):
    class Boom(MemoryObjectClient):
        def put_object(self, key: str, body: bytes, content_type: str) -> None:
            raise RuntimeError("s3 down")

    store = S3ArtifactStorage(Boom(), staging_root=tmp_path)
    source = tmp_path / "staged.bin"
    source.write_bytes(b"payload")
    with pytest.raises(RuntimeError, match="s3 down"):
        store.put_from_path("submissions/a/staged.bin", source, "application/octet-stream")
    assert source.read_bytes() == b"payload"


def test_list_is_prefix_scoped(tmp_path: Path):
    store, _client = _store(tmp_path)
    store.put("submissions/a/1.txt", b"a", "text/plain")
    store.put("submissions/b/2.txt", b"b", "text/plain")
    store.put("other/3.txt", b"c", "text/plain")
    assert sorted(store.iter_keys("submissions/")) == [
        "submissions/a/1.txt",
        "submissions/b/2.txt",
    ]


def test_incoming_root_stays_on_local_disk(tmp_path: Path):
    store, client = _store(tmp_path)
    root = store.incoming_root()
    assert root.is_dir()
    assert root.parent == tmp_path
    assert client.objects == {}


def test_compensate_and_reconcile_use_the_same_protocol(tmp_path: Path):
    store, _client = _store(tmp_path)
    store.put("submissions/kept.bin", b"keep", "application/octet-stream")
    store.put("submissions/orphan.bin", b"old", "application/octet-stream")
    assert compensate_delete(store, "submissions/orphan.bin") is True
    assert store.exists("submissions/orphan.bin") is False

    store.put("submissions/stale.bin", b"stale", "application/octet-stream")
    report = reconcile_orphans(
        store,
        ["submissions/kept.bin"],
        prefix="submissions/",
        grace_seconds=0,
        now=time.time() + 10,
    )
    assert "submissions/stale.bin" in report.deleted
    assert store.exists("submissions/kept.bin")
    assert sorted(store.iter_keys("submissions/")) == ["submissions/kept.bin"]


def test_filesystem_still_default(tmp_path: Path):
    settings = Settings(
        artifact_root=tmp_path / "artifacts",
        artifact_backend="filesystem",
    )
    store = build_artifact_storage(settings)
    assert isinstance(store, LocalFilesystemStorage)
    store.put("submissions/a.txt", b"x", "text/plain")
    assert store.get("submissions/a.txt") == b"x"


def test_s3_backend_requires_bucket(tmp_path: Path):
    settings = Settings(artifact_root=tmp_path, artifact_backend="s3", artifact_s3_bucket=None)
    with pytest.raises(ValueError, match="ARTIFACT_S3_BUCKET"):
        build_artifact_storage(settings)


class _Missing(Exception):
    def __init__(self) -> None:
        super().__init__("missing")
        self.response = {
            "Error": {"Code": "NoSuchKey"},
            "ResponseMetadata": {"HTTPStatusCode": 404},
        }


class _FakeBoto:
    def __init__(self) -> None:
        self.store: dict[str, dict] = {}

    def put_object(self, **kwargs):
        self.store[kwargs["Key"]] = kwargs

    def get_object(self, **kwargs):
        item = self.store.get(kwargs["Key"])
        if item is None:
            raise _Missing()
        return {"Body": io.BytesIO(item["Body"])}

    def head_object(self, **kwargs):
        item = self.store.get(kwargs["Key"])
        if item is None:
            raise _Missing()
        return {
            "LastModified": datetime.now(timezone.utc),
            "ContentType": item["ContentType"],
        }

    def delete_object(self, **kwargs):
        self.store.pop(kwargs["Key"], None)

    def get_paginator(self, name: str):
        assert name == "list_objects_v2"
        return self

    def paginate(self, **kwargs):
        keys = [key for key in self.store if key.startswith(kwargs["Prefix"])]
        midpoint = 1 if len(keys) > 1 else len(keys)
        pages = [keys[:midpoint], keys[midpoint:]]
        for page_keys in pages:
            if not page_keys:
                continue
            yield {
                "Contents": [
                    {"Key": key, "LastModified": datetime.now(timezone.utc)}
                    for key in page_keys
                ]
            }


def test_boto3_client_maps_put_404_and_paginated_list():
    raw = _FakeBoto()
    client = Boto3ObjectClient(raw, bucket="challengeforge-artifacts")
    client.put_object("submissions/a.bin", b"a", "application/octet-stream")
    client.put_object("submissions/b.bin", b"b", "text/plain")
    assert raw.store["submissions/a.bin"]["Bucket"] == "challengeforge-artifacts"
    assert raw.store["submissions/a.bin"]["ContentType"] == "application/octet-stream"
    assert client.get_object("submissions/a.bin") == b"a"
    with pytest.raises(FileNotFoundError):
        client.get_object("submissions/missing.bin")
    assert client.head_object("submissions/missing.bin") is None
    assert client.delete_object("submissions/missing.bin") is False
    listed = sorted(client.list_objects("submissions/"))
    assert listed == ["submissions/a.bin", "submissions/b.bin"]
    assert client.delete_object("submissions/a.bin") is True
    assert "submissions/a.bin" not in raw.store


def test_boto3_client_reraises_unexpected_errors():
    class Throttled(Exception):
        def __init__(self) -> None:
            super().__init__("slow down")
            self.response = {
                "Error": {"Code": "SlowDown"},
                "ResponseMetadata": {"HTTPStatusCode": 503},
            }

    class Raw:
        def head_object(self, **_kwargs):
            raise Throttled()

    with pytest.raises(Throttled):
        Boto3ObjectClient(Raw(), "bucket").head_object("submissions/a.bin")
