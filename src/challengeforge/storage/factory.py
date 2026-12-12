"""Select the artifact backend from settings (ADR 0022)."""

from __future__ import annotations

from challengeforge.config import Settings
from challengeforge.storage.base import ArtifactStorage
from challengeforge.storage.filesystem import LocalFilesystemStorage


def build_artifact_storage(settings: Settings) -> ArtifactStorage:
    backend = settings.artifact_backend
    if backend == "filesystem":
        return LocalFilesystemStorage(settings.artifact_root)
    if backend == "s3":
        from challengeforge.storage.s3 import S3ArtifactStorage, build_boto3_object_client

        return S3ArtifactStorage(
            build_boto3_object_client(settings),
            staging_root=settings.artifact_root,
        )
    raise ValueError(f"Unknown artifact backend: {backend}")
