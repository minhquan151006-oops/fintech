"""Immutable contract versions and privacy-preserving SHA-256 commitments."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import secrets
from typing import Any


@dataclass(frozen=True)
class DocumentVersion:
    lease_id: str
    version: int
    created_at: str
    payload_sha256: str
    salt_hex: str
    commitment: str
    previous_commitment: str = ""

    def to_record(self) -> dict[str, Any]:
        return asdict(self)


def canonical_payload_bytes(payload: dict[str, Any]) -> bytes:
    """Canonical JSON serialization used as the stable source for version hashing."""
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")


def create_document_version(
    lease_id: str,
    version: int,
    payload: dict[str, Any],
    previous_commitment: str = "",
) -> DocumentVersion:
    if not str(lease_id).strip():
        raise ValueError("A non-empty opaque lease ID is required.")
    if int(version) < 1:
        raise ValueError("Version number must be positive.")
    if previous_commitment and len(previous_commitment.removeprefix("0x")) != 64:
        raise ValueError("Previous commitment must be a 32-byte hexadecimal value.")

    canonical = canonical_payload_bytes(payload)
    salt = secrets.token_bytes(32)
    payload_hash = sha256(canonical).hexdigest()
    commitment = sha256(salt + canonical).hexdigest()
    return DocumentVersion(
        lease_id=str(lease_id),
        version=int(version),
        created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        payload_sha256=payload_hash,
        salt_hex=salt.hex(),
        commitment=commitment,
        previous_commitment=previous_commitment.removeprefix("0x").lower(),
    )


def verify_document_version(payload: dict[str, Any], version_record: dict[str, Any]) -> bool:
    """Verify a payload against its off-chain salt and recorded commitment."""
    try:
        salt = bytes.fromhex(str(version_record["salt_hex"]))
        expected = str(version_record["commitment"]).removeprefix("0x").lower()
    except (KeyError, TypeError, ValueError):
        return False
    if len(salt) != 32 or len(expected) != 64:
        return False
    actual = sha256(salt + canonical_payload_bytes(payload)).hexdigest()
    return secrets.compare_digest(actual, expected)
