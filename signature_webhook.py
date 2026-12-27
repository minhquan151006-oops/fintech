"""DocuSign Connect webhook receiver for LEASE SMART.

Deploy this as a separate HTTPS web service. Streamlit is the user interface,
not a public webhook listener. Only HMAC-verified DocuSign events are processed.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Request
from supabase import create_client

from docusign_service import DocuSignClient, DocuSignError, verify_docusign_hmac
from document_storage import upload_private_file
from lease_admin_store import LeaseAdminStore
from signature_workflow import record_verified_provider_event


app = FastAPI(title="LEASE SMART DocuSign Connect", docs_url=None, redoc_url=None)
_supabase_client = None


def _env_settings() -> dict[str, str]:
    return {
        key: os.getenv(key, "").strip()
        for key in (
            "DOCUSIGN_INTEGRATION_KEY",
            "DOCUSIGN_USER_ID",
            "DOCUSIGN_ACCOUNT_ID",
            "DOCUSIGN_RSA_PRIVATE_KEY",
            "DOCUSIGN_OAUTH_HOST",
            "DOCUSIGN_BASE_URI",
            "DOCUSIGN_REDIRECT_URI",
        )
    }


def _get_supabase():
    global _supabase_client
    if _supabase_client is not None:
        return _supabase_client
    url = os.getenv("SUPABASE_URL", "").strip()
    key = (
        os.getenv("SUPABASE_SECRET_KEY", "").strip()
        or os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    )
    if not url or not key:
        raise RuntimeError(
            "Webhook service needs SUPABASE_URL and a server-side SUPABASE_SECRET_KEY or SUPABASE_SERVICE_ROLE_KEY."
        )
    _supabase_client = create_client(url, key)
    return _supabase_client


def _matching_requests(supabase, envelope_id: str) -> list[dict]:
    response = (
        supabase.table("lease_admin_records")
        .select("payload")
        .eq("record_type", "signature_requests")
        .execute()
    )
    matches = []
    for row in response.data or []:
        payload = row.get("payload") or {}
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except json.JSONDecodeError:
                continue
        if isinstance(payload, dict) and payload.get("docusign_envelope_id") == envelope_id:
            matches.append(payload)
    return matches


def _store_for(supabase, owner_id: str) -> LeaseAdminStore:
    if not owner_id:
        raise RuntimeError("Signature request is missing its Supabase owner ID.")
    return LeaseAdminStore(supabase_client=supabase, owner_id=owner_id)


def _set_envelope_status(supabase, requests_for_envelope: list[dict], status: str) -> None:
    for request_record in requests_for_envelope:
        owner_id = str(request_record.get("owner_id") or "")
        store = _store_for(supabase, owner_id)
        updated = dict(request_record)
        updated["status"] = status
        updated["docusign_status"] = status.lower()
        updated["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        store.save_record("signature_requests", updated)


def _custom_fields(envelope: dict) -> dict[str, str]:
    fields = (envelope.get("customFields") or {}).get("textCustomFields") or []
    return {
        str(item.get("name") or "").strip().lower(): str(item.get("value") or "")
        for item in fields
    }


@app.get("/healthz")
async def healthz():
    return {"status": "ok", "service": "leasesmart-docusign-connect"}


@app.post("/webhooks/docusign")
async def docusign_connect(request: Request):
    raw_body = await request.body()
    if len(raw_body) > 2_000_000:
        raise HTTPException(status_code=413, detail="Webhook payload is too large.")

    secret = os.getenv("DOCUSIGN_CONNECT_HMAC_SECRET", "").strip()
    if not secret:
        raise HTTPException(status_code=503, detail="DocuSign Connect HMAC secret is not configured.")
    if not verify_docusign_hmac(raw_body, request.headers, secret):
        raise HTTPException(status_code=401, detail="Invalid DocuSign Connect HMAC signature.")

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail="Webhook body is not valid JSON.") from exc

    event_name = str(payload.get("event") or "").strip().lower()
    data = payload.get("data") or {}
    envelope_summary = data.get("envelopeSummary") or {}
    envelope_id = str(
        data.get("envelopeId")
        or envelope_summary.get("envelopeId")
        or payload.get("envelopeId")
        or ""
    )
    if not envelope_id:
        raise HTTPException(status_code=400, detail="Webhook does not contain an envelope ID.")

    if event_name not in {"envelope-completed", "envelope-declined", "envelope-voided"}:
        return {"received": True, "ignored_event": event_name}

    try:
        supabase = _get_supabase()
        matching = _matching_requests(supabase, envelope_id)
        if not matching:
            # This is an account-level Connect listener; unrelated envelopes are ignored.
            return {"received": True, "ignored": "No LEASE SMART request matches this envelope."}

        owner_ids = {str(item.get("owner_id") or "") for item in matching}
        lease_ids = {str(item.get("lease_id") or "") for item in matching}
        versions = {int(item.get("version", 0)) for item in matching}
        roles = {str(item.get("party_role") or "").lower() for item in matching}
        if len(owner_ids) != 1 or len(lease_ids) != 1 or len(versions) != 1:
            raise RuntimeError("Envelope request metadata is inconsistent.")
        if roles != {"landlord", "tenant"}:
            raise RuntimeError("Envelope must map exactly one landlord and one tenant signer.")

        if event_name == "envelope-declined":
            _set_envelope_status(supabase, matching, "Declined")
            return {"received": True, "status": "declined"}
        if event_name == "envelope-voided":
            _set_envelope_status(supabase, matching, "Voided")
            return {"received": True, "status": "voided"}

        client = DocuSignClient.from_settings(_env_settings())
        envelope = client.get_envelope(envelope_id)
        if str(envelope.get("status") or "").lower() != "completed":
            raise RuntimeError("DocuSign has not confirmed that the envelope is completed.")

        expected_lease = next(iter(lease_ids))
        expected_version = next(iter(versions))
        expected_commitments = {str(item.get("document_commitment") or "").removeprefix("0x").lower() for item in matching}
        if len(expected_commitments) != 1:
            raise RuntimeError("The two signer requests do not refer to the same document commitment.")
        expected_commitment = next(iter(expected_commitments))
        fields = _custom_fields(client.get_custom_fields(envelope_id))
        if (
            fields.get("lease_id") != expected_lease
            or fields.get("lease_version") != str(expected_version)
            or fields.get("document_commitment", "").removeprefix("0x").lower() != expected_commitment
        ):
            raise RuntimeError("DocuSign envelope metadata does not match the frozen LEASE SMART version.")

        recipient_data = client.get_recipients(envelope_id)
        signers = recipient_data.get("signers") or []
        signer_by_id = {str(item.get("recipientId")): item for item in signers}
        for request_record in matching:
            recipient_id = str(request_record.get("docusign_recipient_id") or "")
            signer = signer_by_id.get(recipient_id)
            if not signer or str(signer.get("status") or "").lower() != "completed":
                raise RuntimeError("DocuSign has not confirmed completion for both expected signers.")
            if str(signer.get("email") or "").strip().lower() != str(request_record.get("signer_email") or "").strip().lower():
                raise RuntimeError("A completed DocuSign recipient does not match the expected signer email.")
            if not signer.get("signedDateTime"):
                raise RuntimeError("DocuSign did not provide the signer's completion timestamp.")

        signed_pdf = client.download_document(envelope_id, "combined", certificate=False)
        certificate_pdf = client.download_document(envelope_id, "certificate")
        if not signed_pdf.startswith(b"%PDF") or not certificate_pdf.startswith(b"%PDF"):
            raise RuntimeError("DocuSign did not return the completed PDF and certificate of completion.")

        owner_id = next(iter(owner_ids))
        lease_id = next(iter(lease_ids))
        version = next(iter(versions))
        store = _store_for(supabase, owner_id)
        signed_pdf_sha = hashlib.sha256(signed_pdf).hexdigest()
        certificate_sha = hashlib.sha256(certificate_pdf).hexdigest()
        version_segment = f"v{version}"

        signed_path = upload_private_file(
            supabase, owner_id, "signature-evidence", lease_id, version_segment,
            f"docusign-{envelope_id}-signed.pdf", signed_pdf, "application/pdf",
        )
        certificate_path = upload_private_file(
            supabase, owner_id, "signature-evidence", lease_id, version_segment,
            f"docusign-{envelope_id}-certificate.pdf", certificate_pdf, "application/pdf",
        )
        store.save_record("document_artifacts", {
            "id": f"{lease_id}:v{version}:docusign-signed",
            "lease_id": lease_id,
            "version": version,
            "format": "DocuSign signed PDF",
            "bucket": "signature-evidence",
            "storage_path": signed_path,
            "content_type": "application/pdf",
            "sha256": signed_pdf_sha,
            "provider": "DocuSign",
            "docusign_envelope_id": envelope_id,
            "status": "Privately stored completed document",
        })
        store.save_record("document_artifacts", {
            "id": f"{lease_id}:v{version}:docusign-certificate",
            "lease_id": lease_id,
            "version": version,
            "format": "DocuSign Certificate of Completion",
            "bucket": "signature-evidence",
            "storage_path": certificate_path,
            "content_type": "application/pdf",
            "sha256": certificate_sha,
            "provider": "DocuSign",
            "docusign_envelope_id": envelope_id,
            "status": "Privately stored provider certificate",
        })

        processed = []
        for request_record in matching:
            recipient_id = str(request_record["docusign_recipient_id"])
            signer = signer_by_id[recipient_id]
            role = str(request_record["party_role"]).lower()
            existing_event_id = f"{lease_id}:{version}:{role}"
            if any(item.get("id") == existing_event_id for item in store.list_records("signature_events")):
                processed.append({"role": role, "already_recorded": True})
                continue

            signed_at = str(signer["signedDateTime"])
            evidence_salt = secrets.token_bytes(32)
            evidence_source = json.dumps({
                "provider": "DocuSign",
                "envelope_id": envelope_id,
                "recipient_id": recipient_id,
                "signed_at": signed_at,
                "signed_pdf_sha256": signed_pdf_sha,
                "certificate_sha256": certificate_sha,
            }, sort_keys=True, separators=(",", ":")).encode("utf-8")
            evidence_commitment = hashlib.sha256(evidence_salt + evidence_source).hexdigest()
            record_verified_provider_event(store, {
                "provider": "DocuSign",
                "provider_event_id": f"docusign:{envelope_id}:recipient:{recipient_id}",
                "signature_request_id": request_record["id"],
                "lease_id": lease_id,
                "version": version,
                "party_role": role,
                "document_commitment": expected_commitment,
                "signature_evidence_commitment": evidence_commitment,
                "signed_at": signed_at,
                "evidence_metadata": {
                    "salt_hex": evidence_salt.hex(),
                    "signed_pdf_sha256": signed_pdf_sha,
                    "certificate_sha256": certificate_sha,
                    "signed_pdf_bucket": "signature-evidence",
                    "signed_pdf_storage_path": signed_path,
                    "certificate_bucket": "signature-evidence",
                    "certificate_storage_path": certificate_path,
                    "docusign_envelope_id": envelope_id,
                    "docusign_recipient_id": recipient_id,
                },
            })
            processed.append({"role": role, "already_recorded": False})

        return {
            "received": True,
            "status": "completed",
            "envelope_id": envelope_id,
            "processed_signers": processed,
        }
    except HTTPException:
        raise
    except (DocuSignError, RuntimeError, ValueError, KeyError) as exc:
        # A non-2xx response tells Connect to retry a transient or incomplete delivery.
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Could not process the verified DocuSign event.") from exc
