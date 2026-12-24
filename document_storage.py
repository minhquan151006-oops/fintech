"""Private Supabase Storage helpers for lease documents and evidence."""
from __future__ import annotations

from pathlib import PurePosixPath
import re
from typing import Any


PRIVATE_BUCKETS = {
    "lease-documents",
    "signature-evidence",
    "property-media",
    "handover-evidence",
    "payment-receipts",
}


def _safe_segment(value: str, label: str) -> str:
    value = str(value or "").strip()
    if not value or not re.fullmatch(r"[A-Za-z0-9._-]{1,120}", value):
        raise ValueError(f"Invalid {label} for private storage path.")
    if value in {".", ".."}:
        raise ValueError(f"Invalid {label} for private storage path.")
    return value


def upload_private_file(
    supabase_client,
    owner_id: str,
    bucket: str,
    lease_id: str,
    version: str,
    filename: str,
    content: bytes,
    content_type: str,
) -> str:
    if bucket not in PRIVATE_BUCKETS:
        raise ValueError("Unsupported private storage bucket.")
    if not isinstance(content, bytes) or not content:
        raise ValueError("File content must be a non-empty bytes object.")
    owner = _safe_segment(owner_id, "owner ID")
    lease = _safe_segment(lease_id, "lease ID")
    version_segment = _safe_segment(version, "version")
    safe_filename = PurePosixPath(str(filename)).name
    safe_filename = _safe_segment(safe_filename, "filename")
    path = f"{owner}/{lease}/{version_segment}/{safe_filename}"

    try:
        supabase_client.storage.from_(bucket).upload(
            path=path,
            file=content,
            file_options={
                "content-type": content_type,
                "cache-control": "3600",
                "upsert": "true",
            },
        )
    except Exception as exc:
        raise RuntimeError(
            f"Could not upload to private bucket '{bucket}'. Check the storage migration and RLS policies."
        ) from exc
    return path


def create_private_download_url(
    supabase_client,
    bucket: str,
    path: str,
    expires_in: int = 300,
) -> str:
    if bucket not in PRIVATE_BUCKETS:
        raise ValueError("Unsupported private storage bucket.")
    if not 30 <= int(expires_in) <= 3600:
        raise ValueError("Signed URL expiry must be between 30 and 3600 seconds.")
    parts = PurePosixPath(str(path or "")).parts
    if len(parts) < 4 or any(part in {"", ".", ".."} for part in parts):
        raise ValueError("Invalid private storage path.")
    try:
        result = supabase_client.storage.from_(bucket).create_signed_url(
            str(path),
            int(expires_in),
        )
    except Exception as exc:
        raise RuntimeError("Could not create a private download URL.") from exc

    data: Any = getattr(result, "data", None)
    if data is None and isinstance(result, dict):
        data = result.get("data", result)
    if isinstance(data, dict):
        url = data.get("signedURL") or data.get("signedUrl") or data.get("signed_url")
        if url:
            return str(url)
    raise RuntimeError("Storage did not return a signed download URL.")
