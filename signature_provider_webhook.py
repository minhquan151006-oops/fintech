"""Provider-neutral Dropbox Sign / DocuSeal webhook listener for LEASE SMART."""
from __future__ import annotations

import hashlib
import json
import os
import secrets
from datetime import datetime, timezone
from urllib.parse import urlparse

import requests
from fastapi import FastAPI, HTTPException, Request
from supabase import create_client

from document_storage import upload_private_file
from lease_admin_store import LeaseAdminStore
from signature_provider_service import verify_dropbox_sign_event, verify_docuseal_signature
from signature_workflow import record_verified_provider_event

app = FastAPI(title="LEASE SMART signature webhooks", docs_url=None, redoc_url=None)
_supabase = None


def _setting(name: str) -> str:
    return str(os.getenv(name, "") or "").strip()


def _get_supabase():
    global _supabase
    if _supabase is None:
        url = _setting("SUPABASE_URL")
        key = _setting("SUPABASE_SECRET_KEY") or _setting("SUPABASE_SERVICE_ROLE_KEY")
        if not url or not key:
            raise RuntimeError("Webhook service requires Supabase URL and server-side secret key.")
        _supabase = create_client(url, key)
    return _supabase


def _store(owner_id: str) -> LeaseAdminStore:
    if not owner_id:
        raise RuntimeError("Signature request is missing owner_id.")
    return LeaseAdminStore(supabase_client=_get_supabase(), owner_id=owner_id)


def _all_signature_requests():
    response = (_get_supabase().table("lease_admin_records").select("payload")
                .eq("record_type", "signature_requests").execute())
    rows = []
    for row in response.data or []:
        item = row.get("payload") or {}
        if isinstance(item, str):
            try:
                item = json.loads(item)
            except json.JSONDecodeError:
                continue
        if isinstance(item, dict):
            rows.append(item)
    return rows


def _matching(provider: str, provider_id: str, id_field: str):
    return [r for r in _all_signature_requests()
            if r.get("provider") == provider and str(r.get(id_field) or "") == str(provider_id)]


def _save_status(rows: list[dict], status: str):
    for item in rows:
        updated = dict(item)
        updated["status"] = status
        updated["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        _store(str(updated.get("owner_id") or "")).save_record("signature_requests", updated)


def _download_pdf(url: str) -> bytes:
    parsed = urlparse(url or "")
    if parsed.scheme != "https" or not parsed.netloc:
        raise RuntimeError("Provider returned a non-HTTPS document URL.")
    response = requests.get(url, timeout=60)
    response.raise_for_status()
    data = response.content
    if not data.startswith(b"%PDF"):
        raise RuntimeError("Provider did not return a valid PDF.")
    return data


def _record_completed(provider: str, provider_id: str, rows: list[dict],
                      signed_pdf: bytes, certificate_pdf: bytes | None,
                      signers: list[dict], signed_pdf_name: str):
    if len(rows) != 2:
        raise RuntimeError("A LEASE SMART request must map exactly two signer records.")
    owners = {str(r.get("owner_id") or "") for r in rows}
    leases = {str(r.get("lease_id") or "") for r in rows}
    versions = {int(r.get("version", 0)) for r in rows}
    commitments = {str(r.get("document_commitment") or "").removeprefix("0x").lower() for r in rows}
    roles = {str(r.get("party_role") or "").lower() for r in rows}
    if len(owners) != 1 or len(leases) != 1 or len(versions) != 1 or len(commitments) != 1:
        raise RuntimeError("Provider request metadata does not map to one immutable lease version.")
    if roles != {"landlord", "tenant"}:
        raise RuntimeError("Provider request must map exactly one landlord and one tenant.")
    owner_id, lease_id, version, commitment = next(iter(owners)), next(iter(leases)), next(iter(versions)), next(iter(commitments))
    if len(commitment) != 64:
        raise RuntimeError("Stored document commitment is invalid.")

    signer_by_email = {str(s.get("email") or s.get("signer_email_address") or "").strip().lower(): s for s in signers}
    if len(signer_by_email) < 2:
        raise RuntimeError("Provider has not returned both signer records.")
    pdf_sha = hashlib.sha256(signed_pdf).hexdigest()
    cert_sha = hashlib.sha256(certificate_pdf).hexdigest() if certificate_pdf else ""
    store = _store(owner_id)
    version_segment = f"v{version}"
    signed_path = upload_private_file(
        _get_supabase(), owner_id, "signature-evidence", lease_id, version_segment,
        signed_pdf_name, signed_pdf, "application/pdf",
    )
    certificate_path = None
    if certificate_pdf:
        certificate_path = upload_private_file(
            _get_supabase(), owner_id, "signature-evidence", lease_id, version_segment,
            f"{provider.lower()}-{provider_id}-audit-trail.pdf", certificate_pdf, "application/pdf",
        )

    store.save_record("document_artifacts", {
        "id": f"{lease_id}:v{version}:{provider.lower()}-signed",
        "lease_id": lease_id, "version": version, "format": f"{provider} signed PDF",
        "bucket": "signature-evidence", "storage_path": signed_path,
        "content_type": "application/pdf", "sha256": pdf_sha, "provider": provider,
        "provider_request_id": provider_id, "status": "Privately stored completed document",
    })
    if certificate_path:
        store.save_record("document_artifacts", {
            "id": f"{lease_id}:v{version}:{provider.lower()}-certificate",
            "lease_id": lease_id, "version": version, "format": f"{provider} audit trail",
            "bucket": "signature-evidence", "storage_path": certificate_path,
            "content_type": "application/pdf", "sha256": cert_sha, "provider": provider,
            "provider_request_id": provider_id, "status": "Privately stored provider audit trail",
        })

    for request_record in rows:
        role = str(request_record["party_role"]).lower()
        email = str(request_record.get("signer_email") or "").strip().lower()
        signer = signer_by_email.get(email)
        if not signer:
            raise RuntimeError(f"Provider completion does not include the expected {role} email.")
        signed_at = str(signer.get("signed_at") or signer.get("signedDateTime") or signer.get("completed_at") or "")
        status = str(signer.get("status_code") or signer.get("status") or "").lower()
        if status and status not in {"signed", "completed"}:
            raise RuntimeError(f"Provider has not confirmed the {role} signature.")
        if not signed_at:
            raise RuntimeError(f"Provider did not supply a signed timestamp for {role}.")
        evidence_salt = secrets.token_bytes(32)
        evidence_source = json.dumps({
            "provider": provider, "request_id": provider_id, "email": email,
            "signed_at": signed_at, "signed_pdf_sha256": pdf_sha, "certificate_sha256": cert_sha,
        }, sort_keys=True, separators=(",", ":")).encode()
        evidence_commitment = hashlib.sha256(evidence_salt + evidence_source).hexdigest()
        record_verified_provider_event(store, {
            "provider": provider, "provider_event_id": f"{provider.lower()}:{provider_id}:{role}",
            "signature_request_id": request_record["id"], "lease_id": lease_id,
            "version": version, "party_role": role, "document_commitment": commitment,
            "signature_evidence_commitment": evidence_commitment, "signed_at": signed_at,
            "evidence_metadata": {
                "salt_hex": evidence_salt.hex(), "signed_pdf_sha256": pdf_sha,
                "certificate_sha256": cert_sha, "signed_pdf_bucket": "signature-evidence",
                "signed_pdf_storage_path": signed_path, "certificate_storage_path": certificate_path,
                "provider_request_id": provider_id,
            },
        })


@app.get("/healthz")
async def healthz():
    return {"status": "ok", "service": "leasesmart-signature-webhooks"}


@app.post("/webhooks/dropbox-sign")
async def dropbox_sign_webhook(request: Request):
    form = await request.form()
    raw_event = form.get("json")
    if not raw_event:
        raise HTTPException(status_code=400, detail="Dropbox Sign callback is missing its JSON event.")
    try:
        event = json.loads(str(raw_event))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="Invalid Dropbox Sign event JSON.") from exc
    api_key = _setting("DROPBOX_SIGN_API_KEY")
    if not verify_dropbox_sign_event(event, api_key):
        raise HTTPException(status_code=401, detail="Invalid Dropbox Sign event hash.")
    event_obj = event.get("event") or {}
    event_type = str(event_obj.get("event_type") or "")
    data = event.get("signature_request") or {}
    request_id = str(data.get("signature_request_id") or "")
    if not request_id:
        # Dropbox Sign's dashboard callback test can send a valid event envelope
        # without a signature_request object. The hash has already been verified,
        # so acknowledge the callback without treating it as a lease-signing event.
        return "Hello API Event Received"
    rows = _matching("Dropbox Sign", request_id, "dropbox_sign_request_id")
    if not rows:
        return "Hello API Event Received"
    if event_type == "signature_request_declined":
        _save_status(rows, "Declined")
        return "Hello API Event Received"
    if event_type != "signature_request_downloadable":
        return "Hello API Event Received"

    try:
        response = requests.get(
            f"https://api.hellosign.com/v3/signature_request/{request_id}",
            auth=(api_key, ""), timeout=45,
        )
        response.raise_for_status()
        detail = (response.json() or {}).get("signature_request") or {}
        if not detail.get("is_complete") or detail.get("is_declined"):
            raise RuntimeError("Dropbox Sign has not confirmed completion of all signers.")
        metadata = detail.get("metadata") or {}
        first = rows[0]
        if (str(metadata.get("lease_id")) != str(first.get("lease_id"))
            or str(metadata.get("lease_version")) != str(first.get("version"))
            or str(metadata.get("document_commitment") or "").removeprefix("0x").lower()
               != str(first.get("document_commitment") or "").removeprefix("0x").lower()):
            raise RuntimeError("Dropbox Sign metadata does not match the frozen lease version.")
        signatures = detail.get("signatures") or []
        signers = []
        for sig in signatures:
            if str(sig.get("status_code") or "").lower() != "signed" or not sig.get("signed_at"):
                raise RuntimeError("Dropbox Sign has not confirmed both signatures.")
            signers.append({
                "email": sig.get("signer_email_address"), "signed_at": sig.get("signed_at"),
                "status": sig.get("status_code"),
            })
        pdf_response = requests.get(
            f"https://api.hellosign.com/v3/signature_request/files/{request_id}?file_type=pdf",
            auth=(api_key, ""), timeout=60,
        )
        pdf_response.raise_for_status()
        pdf = pdf_response.content
        if not pdf.startswith(b"%PDF"):
            raise RuntimeError("Dropbox Sign did not return a valid signed PDF.")
        _record_completed("Dropbox Sign", request_id, rows, pdf, None, signers,
                          f"dropbox-sign-{request_id}-signed.pdf")
        _save_status(rows, "Signed and provider verified")
        return "Hello API Event Received"
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/webhooks/docuseal")
async def docuseal_webhook(request: Request):
    raw = await request.body()
    if len(raw) > 2_000_000:
        raise HTTPException(status_code=413, detail="Webhook payload too large.")
    if not verify_docuseal_signature(raw, request.headers.get("X-Docuseal-Signature", ""),
                                     _setting("DOCUSEAL_WEBHOOK_SECRET")):
        raise HTTPException(status_code=401, detail="Invalid DocuSeal webhook signature.")
    try:
        event = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail="Invalid DocuSeal webhook JSON.") from exc
    event_type = str(event.get("event_type") or "")
    data = event.get("data") or {}
    submission_id = str(data.get("submission_id") or data.get("id") or "")
    if not submission_id:
        raise HTTPException(status_code=400, detail="Missing DocuSeal submission ID.")
    rows = _matching("DocuSeal", submission_id, "docuseal_submission_id")
    if not rows:
        return {"received": True, "ignored": "No matching LEASE SMART request."}
    if event_type == "form.declined" or (event_type == "submission.expired"):
        _save_status(rows, "Declined" if "declined" in event_type else "Expired")
        return {"received": True}
    if event_type != "submission.completed":
        return {"received": True, "ignored_event": event_type}
    try:
        api_key = _setting("DOCUSEAL_API_KEY")
        detail_response = requests.get(
            f"https://api.docuseal.com/submissions/{submission_id}",
            headers={"X-Auth-Token": api_key}, timeout=45,
        )
        detail_response.raise_for_status()
        detail = detail_response.json()
        if str(detail.get("status") or "").lower() != "completed":
            raise RuntimeError("DocuSeal API has not confirmed completed submission status.")
        submitters = detail.get("submitters") or data.get("submitters") or []
        first = rows[0]
        expected_lease = str(first.get("lease_id"))
        expected_version = str(first.get("version"))
        expected_commitment = str(first.get("document_commitment") or "").removeprefix("0x").lower()
        signer_metadata = [s.get("metadata") or {} for s in submitters]
        metadata_ok = all(
            str(m.get("lease_id")) == expected_lease
            and str(m.get("lease_version")) == expected_version
            and str(m.get("document_commitment") or "").removeprefix("0x").lower() == expected_commitment
            for m in signer_metadata
        ) and len(signer_metadata) == 2
        if not metadata_ok:
            raise RuntimeError("DocuSeal signer metadata does not match the frozen lease version.")
        signers = []
        for signer in submitters:
            if str(signer.get("status") or "").lower() != "completed" or not signer.get("completed_at"):
                raise RuntimeError("DocuSeal has not confirmed completion for both signers.")
            signers.append({
                "email": signer.get("email"), "completed_at": signer.get("completed_at"),
                "status": signer.get("status"),
            })
        pdf_url = detail.get("combined_document_url") or data.get("combined_document_url")
        if not pdf_url:
            docs = detail.get("documents") or data.get("documents") or []
            pdf_url = (docs[0] or {}).get("url") if docs else ""
        pdf = _download_pdf(str(pdf_url or ""))
        audit_url = detail.get("audit_log_url") or data.get("audit_log_url")
        audit = _download_pdf(str(audit_url)) if audit_url else None
        _record_completed("DocuSeal", submission_id, rows, pdf, audit, signers,
                          f"docuseal-{submission_id}-signed.pdf")
        _save_status(rows, "Signed and provider verified")
        return {"received": True, "status": "completed"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
