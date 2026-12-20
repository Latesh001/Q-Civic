"""Image storage service supporting local filesystem and optional S3-compatible object storage."""
import os
import uuid
from pathlib import Path
from typing import Tuple

from ..config import settings


def ensure_upload_dir() -> Path:
    path = Path(settings.UPLOAD_DIR)
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_image_bytes(raw_bytes: bytes, extension: str) -> Tuple[str, str]:
    """Saves image bytes to local storage (or S3 if configured) and returns (file_path, public_url)."""
    ext = extension.lower().lstrip(".")
    if ext not in {"jpg", "jpeg", "png", "webp"}:
        ext = "jpg"
    filename = f"{uuid.uuid4().hex}.{ext}"

    if settings.STORAGE_BACKEND == "s3" and settings.S3_BUCKET:
        try:
            import boto3  # type: ignore

            s3 = boto3.client(
                "s3",
                endpoint_url=settings.S3_ENDPOINT_URL or None,
                aws_access_key_id=settings.S3_ACCESS_KEY or None,
                aws_secret_access_key=settings.S3_SECRET_KEY or None,
            )
            key = f"complaints/{filename}"
            s3.put_object(Bucket=settings.S3_BUCKET, Key=key, Body=raw_bytes)
            url = f"{settings.S3_ENDPOINT_URL.rstrip('/')}/{settings.S3_BUCKET}/{key}" if settings.S3_ENDPOINT_URL else f"s3://{settings.S3_BUCKET}/{key}"
            return key, url
        except Exception:
            # Fallback safely to local storage if S3 fails in dev
            pass

    upload_dir = ensure_upload_dir()
    dest = upload_dir / filename
    dest.write_bytes(raw_bytes)
    return str(dest), f"/uploads/{filename}"
