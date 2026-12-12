"""Local and optional S3 document storage adapters."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from uuid import uuid4

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


class StorageError(ValueError):
    """Raised when file validation or storage fails."""


def sanitize_filename(filename: str) -> str:
    """Reject path traversal and return a safe basename."""
    if not filename or not filename.strip():
        raise StorageError("Filename cannot be empty.")
    raw = filename.replace("\\", "/")
    if ".." in raw.split("/"):
        raise StorageError(f"Path traversal detected in filename: '{filename}'")
    base = Path(raw).name
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    if not cleaned:
        raise StorageError(f"Invalid filename after sanitization: '{filename}'")
    return cleaned[:120]


def compute_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


@dataclass(frozen=True)
class StoredObject:
    doc_id: str
    safe_filename: str
    sha256: str
    size_bytes: int
    storage_uri: str


class StorageAdapter(Protocol):
    def save(self, domain: str, workspace: str, filename: str, content: bytes) -> StoredObject: ...

    def read(self, storage_uri: str) -> bytes: ...


class LocalStorageAdapter:
    """Stores uploaded documents safely under a local root directory."""

    def __init__(self, root_dir: Path, max_upload_bytes: int = 10 * 1024 * 1024) -> None:
        self.root_dir = root_dir.resolve()
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self.max_upload_bytes = max_upload_bytes

    def save(self, domain: str, workspace: str, filename: str, content: bytes) -> StoredObject:
        if not content:
            raise StorageError("Uploaded file is empty.")
        if len(content) > self.max_upload_bytes:
            raise StorageError(
                f"File size ({len(content)} bytes) exceeds {self.max_upload_bytes} byte limit."
            )
        safe_name = sanitize_filename(filename)
        safe_domain = sanitize_filename(domain)
        safe_ws = sanitize_filename(workspace)
        doc_id = uuid4().hex
        digest = compute_sha256(content)

        target_dir = (self.root_dir / safe_domain / safe_ws).resolve()
        if not str(target_dir).startswith(str(self.root_dir)):
            raise StorageError("Resolved storage path escapes root directory.")
        target_dir.mkdir(parents=True, exist_ok=True)

        target_path = (target_dir / f"{doc_id}_{safe_name}").resolve()
        if not str(target_path).startswith(str(target_dir)):
            raise StorageError("Resolved file path escapes workspace directory.")
        target_path.write_bytes(content)

        return StoredObject(
            doc_id=doc_id,
            safe_filename=safe_name,
            sha256=digest,
            size_bytes=len(content),
            storage_uri=f"local://{safe_domain}/{safe_ws}/{doc_id}_{safe_name}",
        )

    def read(self, storage_uri: str) -> bytes:
        if not storage_uri.startswith("local://"):
            raise StorageError(f"Unsupported local storage URI: {storage_uri}")
        rel = storage_uri.removeprefix("local://")
        target = (self.root_dir / rel).resolve()
        if not str(target).startswith(str(self.root_dir)):
            raise StorageError("Storage URI escapes root directory.")
        if not target.exists():
            raise StorageError(f"Stored file not found: {storage_uri}")
        return target.read_bytes()


class S3StorageAdapter:
    """Private, server-side encrypted S3 storage adapter (no public ACLs)."""

    def __init__(
        self,
        bucket: str,
        prefix: str = "universal-agent/",
        region: str = "ap-south-1",
        max_upload_bytes: int = 10 * 1024 * 1024,
        s3_client: object | None = None,
    ) -> None:
        if not bucket:
            raise StorageError("S3_BUCKET must be configured when STORAGE_PROVIDER=s3.")
        self.bucket = bucket
        self.prefix = prefix.strip("/")
        self.max_upload_bytes = max_upload_bytes
        if s3_client is not None:
            self.client = s3_client
        else:
            import boto3

            self.client = boto3.client("s3", region_name=region)

    def save(self, domain: str, workspace: str, filename: str, content: bytes) -> StoredObject:
        if not content:
            raise StorageError("Uploaded file is empty.")
        if len(content) > self.max_upload_bytes:
            raise StorageError(
                f"File size ({len(content)} bytes) exceeds {self.max_upload_bytes} byte limit."
            )
        safe_name = sanitize_filename(filename)
        safe_domain = sanitize_filename(domain)
        safe_ws = sanitize_filename(workspace)
        doc_id = uuid4().hex
        digest = compute_sha256(content)
        key = f"{self.prefix}/{safe_domain}/{safe_ws}/{doc_id}_{safe_name}".lstrip("/")

        self.client.put_object(  # type: ignore[attr-defined]
            Bucket=self.bucket,
            Key=key,
            Body=content,
            ServerSideEncryption="AES256",
        )
        return StoredObject(
            doc_id=doc_id,
            safe_filename=safe_name,
            sha256=digest,
            size_bytes=len(content),
            storage_uri=f"s3://{self.bucket}/{key}",
        )

    def read(self, storage_uri: str) -> bytes:
        if not storage_uri.startswith(f"s3://{self.bucket}/"):
            raise StorageError(f"Invalid S3 URI for configured bucket: {storage_uri}")
        key = storage_uri.removeprefix(f"s3://{self.bucket}/")
        resp = self.client.get_object(Bucket=self.bucket, Key=key)  # type: ignore[attr-defined]
        return bytes(resp["Body"].read())
