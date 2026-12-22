"""Provider-agnostic private object storage abstraction (Neon S3 primary; R2/S3/MinIO/local fallback)."""

from __future__ import annotations

import hashlib
import hmac
import os
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.core.config import Settings


@dataclass(frozen=True)
class StoredObjectRef:
    provider: str
    bucket: str
    storage_key: str
    size_bytes: int
    sha256: str


class ObjectStorageProvider(Protocol):
    """Provider-agnostic interface supporting future migration across S3-compatible providers."""

    provider_name: str
    bucket_name: str

    def put_bytes(self, key: str, data: bytes, content_type: str) -> StoredObjectRef: ...

    def get_bytes(self, key: str) -> bytes: ...

    def promote_from_quarantine(self, quarantine_key: str, clean_key: str) -> None: ...

    def delete_object(self, key: str) -> None: ...

    def generate_presigned_download_url(
        self, key: str, *, filename: str, ttl_seconds: int
    ) -> str | None: ...


class S3CompatibleStorageProvider:
    """S3-compatible storage backend (Neon Object Storage primary; Cloudflare R2 / AWS S3 / MinIO)."""

    def __init__(self, settings: Settings) -> None:
        if not settings.storage_endpoint_url or not settings.storage_bucket:
            raise RuntimeError("S3 storage endpoint URL and bucket must be configured.")
        if not settings.storage_access_key_id or not settings.storage_secret_access_key:
            raise RuntimeError("S3 storage access credentials must be configured.")

        import boto3
        from botocore.config import Config as BotoConfig

        self.provider_name = settings.storage_provider
        self.bucket_name = settings.storage_bucket
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.storage_endpoint_url,
            aws_access_key_id=settings.storage_access_key_id.get_secret_value(),
            aws_secret_access_key=settings.storage_secret_access_key.get_secret_value(),
            region_name=settings.storage_region,
            config=BotoConfig(signature_version="s3v4"),
        )

    def put_bytes(self, key: str, data: bytes, content_type: str) -> StoredObjectRef:
        digest = hashlib.sha256(data).hexdigest()
        self._client.put_object(
            Bucket=self.bucket_name,
            Key=key,
            Body=data,
            ContentType=content_type,
        )
        return StoredObjectRef(
            provider=self.provider_name,
            bucket=self.bucket_name,
            storage_key=key,
            size_bytes=len(data),
            sha256=digest,
        )

    def get_bytes(self, key: str) -> bytes:
        resp = self._client.get_object(Bucket=self.bucket_name, Key=key)
        return bytes(resp["Body"].read())

    def promote_from_quarantine(self, quarantine_key: str, clean_key: str) -> None:
        self._client.copy_object(
            Bucket=self.bucket_name,
            CopySource={"Bucket": self.bucket_name, "Key": quarantine_key},
            Key=clean_key,
        )
        self._client.delete_object(Bucket=self.bucket_name, Key=quarantine_key)

    def delete_object(self, key: str) -> None:
        self._client.delete_object(Bucket=self.bucket_name, Key=key)

    def generate_presigned_download_url(
        self, key: str, *, filename: str, ttl_seconds: int
    ) -> str | None:
        safe_name = filename.replace('"', "").replace("\r", "").replace("\n", "")[:180]
        return str(
            self._client.generate_presigned_url(
                "get_object",
                Params={
                    "Bucket": self.bucket_name,
                    "Key": key,
                    "ResponseContentDisposition": f'attachment; filename="{safe_name}"',
                },
                ExpiresIn=ttl_seconds,
            )
        )


class LocalPrivateVaultProvider:
    """Private local-disk fallback strictly for $0 local development when S3 creds are absent.

    NEVER publicly mounted; enforces path-traversal prevention and HMAC-signed short-lived download tokens.
    """

    def __init__(self, settings: Settings, root_dir: Path | None = None) -> None:
        self.provider_name = settings.storage_provider
        self.bucket_name = settings.storage_bucket or "local-private-vault"
        if root_dir is not None:
            resolved_root = root_dir
        elif os.environ.get("STORAGE_LOCAL_ROOT"):
            resolved_root = Path(os.environ["STORAGE_LOCAL_ROOT"])
        elif os.environ.get("VERCEL"):
            resolved_root = Path(tempfile.gettempdir()) / "comsats_fyp_storage"
        else:
            resolved_root = Path.cwd() / "local_storage"
        self._root = resolved_root.resolve()
        self._root.mkdir(parents=True, exist_ok=True)
        secret = (
            settings.auth_cookie_secret.get_secret_value()
            if settings.auth_cookie_secret
            else "dev-vault-fallback"
        )
        self._signing_key = secret.encode("utf-8")

    def _safe_path(self, key: str) -> Path:
        cleaned = key.lstrip("/").replace("\\", "/")
        if ".." in cleaned.split("/"):
            raise ValueError("Path traversal detected in storage key.")
        target = (self._root / cleaned).resolve()
        if self._root not in target.parents and target != self._root:
            raise ValueError("Storage key escapes private vault root.")
        target.parent.mkdir(parents=True, exist_ok=True)
        return target

    def put_bytes(self, key: str, data: bytes, content_type: str) -> StoredObjectRef:
        digest = hashlib.sha256(data).hexdigest()
        path = self._safe_path(key)
        path.write_bytes(data)
        return StoredObjectRef(
            provider=self.provider_name,
            bucket=self.bucket_name,
            storage_key=key,
            size_bytes=len(data),
            sha256=digest,
        )

    def get_bytes(self, key: str) -> bytes:
        return self._safe_path(key).read_bytes()

    def promote_from_quarantine(self, quarantine_key: str, clean_key: str) -> None:
        src = self._safe_path(quarantine_key)
        dst = self._safe_path(clean_key)
        dst.write_bytes(src.read_bytes())
        src.unlink(missing_ok=True)

    def delete_object(self, key: str) -> None:
        self._safe_path(key).unlink(missing_ok=True)

    def sign_download_token(self, file_id: str, ttl_seconds: int) -> tuple[str, int]:
        exp = int(time.time()) + ttl_seconds
        payload = f"{file_id}:{exp}".encode()
        sig = hmac.new(self._signing_key, payload, hashlib.sha256).hexdigest()
        return sig, exp

    def verify_download_token(self, file_id: str, exp: int, sig: str) -> bool:
        if exp < int(time.time()):
            return False
        expected = hmac.new(
            self._signing_key, f"{file_id}:{exp}".encode(), hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected, sig)

    def generate_presigned_download_url(
        self, key: str, *, filename: str, ttl_seconds: int
    ) -> str | None:
        # Local vault uses signed FastAPI download route rather than direct public URL
        return None


def get_storage_provider(settings: Settings) -> ObjectStorageProvider:
    """Return S3-compatible provider (Neon S3/R2/S3/MinIO) when configured, else private local vault."""
    if (
        settings.storage_endpoint_url
        and "REPLACE_WITH" not in settings.storage_endpoint_url
        and settings.storage_access_key_id
        and "REPLACE_WITH" not in settings.storage_access_key_id.get_secret_value()
        and settings.storage_secret_access_key
    ):
        return S3CompatibleStorageProvider(settings)
    return LocalPrivateVaultProvider(settings)
