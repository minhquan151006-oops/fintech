"""Provider-neutral signature evidence and two-party on-chain activation workflow.

Provider-specific API calls/webhooks must be implemented and verified before calling
record_verified_provider_event(). A typed name or a UI checkbox is not evidence of
a legally valid electronic signature.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import hmac
import json
import secrets
from uuid import uuid4


class SignatureWorkflowError(RuntimeError):
    pass


def verify_hmac_webhook(raw_body: bytes, signature_header: str, secret: str) -> bool:
    """Verify a generic HMAC-SHA256 bridge signature before parsing webhook data."""
    if not raw_body or not signature_header or not secret:
        return False
    supplied = str(signature_header).strip()
    if supplied.lower().startswith("sha256="):
        supplied = supplied.split("=", 1)[1]
    expected = hmac.new(
        secret.encode("utf-8"),
        raw_body,
        sha256,
    ).hexdigest()
    return secrets.compare_digest(expected, supplied.lower())


def parse_completed_signature_event(raw_body: bytes) -> dict:
    try:
        event = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SignatureWorkflowError("The signature provider webhook is not valid JSON.") from exc

    if event.get("event_type") not in {"signature.completed", "envelope.completed"}:
        raise SignatureWorkflowError("This webhook is not a completed-signature event.")

    role = str(event.get("party_role", "")).strip().lower()
    if role not in {"landlord", "tenant"}:
        raise SignatureWorkflowError("The event must identify the landlord or tenant role.")

    required = (
        "provider",
        "provider_event_id",
        "lease_id",
        "version",
        "document_commitment",
        "signature_evidence_commitment",
        "signed_at",
    )
    missing = [key for key in required if event.get(key) in (None, "")]
    if missing:
        raise SignatureWorkflowError("Missing webhook fields: " + ", ".join(missing))

    if not isinstance(event.get("version"), int) or int(event["version"]) < 1:
        raise SignatureWorkflowError("Version must be a positive integer.")

    return {
        "provider": str(event["provider"]),
        "provider_event_id": str(event["provider_event_id"]),
        "lease_id": str(event["lease_id"]),
        "version": int(event["version"]),
        "party_role": role,
        "document_commitment": _normal_hash(event["document_commitment"]),
        "signature_evidence_commitment": _normal_hash(event["signature_evidence_commitment"]),
        "signed_at": str(event["signed_at"]),
    }


def _normal_hash(value: str) -> str:
    value = str(value or "").lower().removeprefix("0x")
    if len(value) != 64:
        raise SignatureWorkflowError("Commitments must be 32-byte hexadecimal hashes.")
    try:
        bytes.fromhex(value)
    except ValueError as exc:
        raise SignatureWorkflowError("Commitments must be hexadecimal.") from exc
    return value


def create_signature_request(
    store,
    lease_id: str,
    version: int,
    party_role: str,
    signer_email: str,
    provider: str,
) -> dict:
    role = str(party_role).strip().lower()
    if role not in {"landlord", "tenant"}:
        raise ValueError("Party role must be landlord or tenant.")
    if "@" not in str(signer_email):
        raise ValueError("Enter a valid signer email address.")

    version_record = next(
        (
            item for item in store.list_records("lease_versions")
            if item.get("lease_id") == lease_id and int(item.get("version", 0)) == int(version)
        ),
        None,
    )
    if not version_record:
        raise SignatureWorkflowError("The requested immutable lease version was not found.")

    existing = next(
        (
            item for item in store.list_records("signature_requests")
            if item.get("lease_id") == lease_id
            and int(item.get("version", 0)) == int(version)
            and item.get("party_role") == role
            and item.get("status") not in {"Cancelled", "Declined"}
        ),
        None,
    )
    if existing:
        return existing

    request = {
        "id": uuid4().hex,
        "lease_id": lease_id,
        "version": int(version),
        "party_role": role,
        "signer_email": signer_email.strip().lower(),
        "provider": provider.strip() or "Not configured",
        "document_commitment": _normal_hash(version_record["commitment"]),
        "status": "Awaiting provider integration",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    store.save_record("signature_requests", request)
    return request


def record_verified_provider_event(store, event: dict) -> dict:
    """Persist an event only after the calling provider adapter verified its webhook."""
    required = (
        "provider", "provider_event_id", "lease_id", "version",
        "party_role", "document_commitment", "signature_evidence_commitment", "signed_at",
    )
    missing = [key for key in required if event.get(key) in (None, "")]
    if missing:
        raise SignatureWorkflowError("Verified event is incomplete: " + ", ".join(missing))

    role = str(event["party_role"]).strip().lower()
    if role not in {"landlord", "tenant"}:
        raise SignatureWorkflowError("Unknown signer role.")

    commitment = _normal_hash(event["document_commitment"])
    evidence_commitment = _normal_hash(event["signature_evidence_commitment"])
    lease_id = str(event["lease_id"])
    version = int(event["version"])

    version_record = next(
        (
            item for item in store.list_records("lease_versions")
            if item.get("lease_id") == lease_id and int(item.get("version", 0)) == version
        ),
        None,
    )
    if not version_record:
        raise SignatureWorkflowError("Signature refers to an unknown lease version.")
    if _normal_hash(version_record["commitment"]) != commitment:
        raise SignatureWorkflowError("Signed document commitment does not match the frozen lease version.")

    record_id = f"{lease_id}:{version}:{role}"
    prior = next(
        (
            item for item in store.list_records("signature_events")
            if item.get("id") == record_id
        ),
        None,
    )
    if prior:
        if prior.get("signature_evidence_commitment") == evidence_commitment:
            return prior
        raise SignatureWorkflowError("A different signature event is already recorded for this party and version.")

    record = {
        "id": record_id,
        "lease_id": lease_id,
        "version": version,
        "party_role": role,
        "provider": str(event["provider"]),
        "provider_event_id": str(event["provider_event_id"]),
        "document_commitment": commitment,
        "signature_evidence_commitment": evidence_commitment,
        "signed_at": str(event["signed_at"]),
        "evidence_metadata": dict(event.get("evidence_metadata") or {}),
        "status": "Provider verified",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    store.save_record("signature_events", record)

    for request in store.list_records("signature_requests"):
        if (
            request.get("lease_id") == lease_id
            and int(request.get("version", 0)) == version
            and request.get("party_role") == role
            and (
                not event.get("signature_request_id")
                or request.get("id") == event.get("signature_request_id")
            )
        ):
            request["status"] = "Signed and provider verified"
            request["provider_event_id"] = record["provider_event_id"]
            store.save_record("signature_requests", request)

    return record


def activate_version_after_signatures(store, chain_client, lease_id: str, version: int) -> dict:
    """Idempotently attest verified signatures and check the contract's Active state."""
    version_record = next(
        (
            item for item in store.list_records("lease_versions")
            if item.get("lease_id") == lease_id and int(item.get("version", 0)) == int(version)
        ),
        None,
    )
    if not version_record:
        raise SignatureWorkflowError("The lease version was not found.")

    events = [
        item for item in store.list_records("signature_events")
        if item.get("lease_id") == lease_id
        and int(item.get("version", 0)) == int(version)
        and item.get("status") == "Provider verified"
    ]
    by_role = {item.get("party_role"): item for item in events}
    if not {"landlord", "tenant"}.issubset(by_role):
        raise SignatureWorkflowError("Both landlord and tenant must have provider-verified signatures.")

    document_commitment = _normal_hash(version_record["commitment"])
    for role in ("landlord", "tenant"):
        if _normal_hash(by_role[role]["document_commitment"]) != document_commitment:
            raise SignatureWorkflowError("Both signatures must refer to exactly the same frozen document version.")

    chain_version = chain_client.get_version(lease_id, int(version))
    if not chain_version.get("exists"):
        raise SignatureWorkflowError("Anchor this document version on-chain before confirming signatures.")
    if _normal_hash(chain_version["document_commitment"]) != document_commitment:
        raise SignatureWorkflowError("The on-chain commitment does not match the off-chain version.")

    submitted = []
    for role in ("landlord", "tenant"):
        evidence = _normal_hash(by_role[role]["signature_evidence_commitment"])
        field = f"{role}_signature_commitment"
        existing = _normal_hash(chain_version[field])
        if existing == evidence:
            submitted.append({"role": role, "already_confirmed": True})
            continue
        if int(existing, 16) != 0:
            raise SignatureWorkflowError(f"A different {role} evidence commitment is already anchored.")
        receipt = chain_client.confirm_signature(
            lease_id,
            int(version),
            role,
            evidence,
        )
        submitted.append({"role": role, "already_confirmed": False, **receipt})
        chain_version = chain_client.get_version(lease_id, int(version))

    lease_state = chain_client.get_lease(lease_id)
    if lease_state.get("status") != "Active":
        raise SignatureWorkflowError("Signature attestations were submitted, but on-chain activation is not yet confirmed.")

    anchor = {
        "id": f"{lease_id}:{version}:activated",
        "lease_id": lease_id,
        "version": int(version),
        "document_commitment": document_commitment,
        "status": "Active",
        "network": "Ethereum Sepolia",
        "submitted_signature_attestations": submitted,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    store.save_record("blockchain_anchors", anchor)
    return anchor
