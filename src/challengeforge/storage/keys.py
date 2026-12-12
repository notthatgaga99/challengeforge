"""Shared artifact-key rules for every ArtifactStorage backend."""

from __future__ import annotations

from pathlib import Path


def validate_artifact_key(key: str) -> str:
    """Reject empty, absolute, and parent-segment keys.

    The same rule applies to filesystem paths and object keys so a bad key
    cannot escape the artifact namespace or mean a different object in S3.
    """
    if not isinstance(key, str) or not key or key.startswith(("/", "\\")):
        raise ValueError("Invalid artifact key.")
    if "\\" in key:
        raise ValueError("Invalid artifact key.")
    if ".." in Path(key).parts:
        raise ValueError("Invalid artifact key.")
    return key


def validate_key_prefix(prefix: str) -> str:
    if prefix == "":
        return prefix
    validate_artifact_key(prefix.rstrip("/"))
    return prefix
