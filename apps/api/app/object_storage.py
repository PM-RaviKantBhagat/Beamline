"""Private binary storage for ticket evidence and voice recordings.

Local mode is for development and single-node deployments. S3 mode provides shared,
private object storage for multi-instance deployments.
"""
import os
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(os.getenv("BEAMLINE_ATTACHMENT_DIR", "/data/beamline/attachments")).resolve()
OBJECT_PREFIX = os.getenv("BEAMLINE_S3_PREFIX", "beamline").strip("/")


class StorageConfigurationError(RuntimeError):
    """Raised when the selected storage backend is not fully configured."""


def _object_key(namespace: str, key: str) -> str:
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,30}", namespace):
        raise ValueError("Invalid storage namespace")
    if not re.fullmatch(r"[0-9a-f]{32}", key):
        raise ValueError("Invalid storage key")
    return f"{OBJECT_PREFIX}/{namespace}/{key}" if OBJECT_PREFIX else f"{namespace}/{key}"


@lru_cache(maxsize=1)
def _s3_client():
    try:
        import boto3
    except ImportError as exc:
        raise StorageConfigurationError("S3 storage requires boto3; install API requirements") from exc

    bucket = os.getenv("BEAMLINE_S3_BUCKET", "").strip()
    if not bucket:
        raise StorageConfigurationError("BEAMLINE_S3_BUCKET is required when BEAMLINE_STORAGE_BACKEND=s3")
    return boto3.client(
        "s3",
        endpoint_url=os.getenv("BEAMLINE_S3_ENDPOINT_URL") or None,
        region_name=os.getenv("BEAMLINE_S3_REGION", "ap-south-1"),
    )


def store_object(namespace: str, key: str, data: bytes, content_type: str) -> None:
    _object_key(namespace, key)  # Validate identifiers for both local paths and object keys.
    backend = os.getenv("BEAMLINE_STORAGE_BACKEND", "local").lower()
    if backend == "local":
        target = ROOT / namespace / key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return
    if backend == "s3":
        kwargs = {
            "Bucket": os.getenv("BEAMLINE_S3_BUCKET", "").strip(),
            "Key": _object_key(namespace, key),
            "Body": data,
            "ContentType": content_type,
            "CacheControl": "private, no-store",
        }
        encryption = os.getenv("BEAMLINE_S3_SERVER_SIDE_ENCRYPTION", "AES256").strip()
        if encryption:
            kwargs["ServerSideEncryption"] = encryption
        _s3_client().put_object(**kwargs)
        return
    raise StorageConfigurationError("BEAMLINE_STORAGE_BACKEND must be 'local' or 's3'")


def load_object(namespace: str, key: str) -> bytes | None:
    _object_key(namespace, key)
    backend = os.getenv("BEAMLINE_STORAGE_BACKEND", "local").lower()
    if backend == "local":
        target = ROOT / namespace / key
        try:
            return target.read_bytes()
        except FileNotFoundError:
            return None
    if backend == "s3":
        try:
            result = _s3_client().get_object(
                Bucket=os.getenv("BEAMLINE_S3_BUCKET", "").strip(),
                Key=_object_key(namespace, key),
            )
            return result["Body"].read()
        except Exception as exc:
            response = getattr(exc, "response", {})
            code = response.get("Error", {}).get("Code")
            status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if code in {"NoSuchKey", "404", "NotFound"} or status == 404:
                return None
            raise
    raise StorageConfigurationError("BEAMLINE_STORAGE_BACKEND must be 'local' or 's3'")


def delete_object(namespace: str, key: str) -> None:
    _object_key(namespace, key)
    backend = os.getenv("BEAMLINE_STORAGE_BACKEND", "local").lower()
    if backend == "local":
        target = ROOT / namespace / key
        target.unlink(missing_ok=True)
        return
    if backend == "s3":
        _s3_client().delete_object(
            Bucket=os.getenv("BEAMLINE_S3_BUCKET", "").strip(),
            Key=_object_key(namespace, key),
        )
        return
    raise StorageConfigurationError("BEAMLINE_STORAGE_BACKEND must be 'local' or 's3'")
