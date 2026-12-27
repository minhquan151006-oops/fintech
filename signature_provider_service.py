"""Dropbox Sign (primary) and DocuSeal (fallback) API adapters for LEASE SMART."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from typing import Any

import requests


class SignatureProviderError(RuntimeError):
    pass


def _truthy_env_test_mode() -> bool:
    return os.getenv("DROPBOX_SIGN_TEST_MODE", "").strip().lower() in {"1", "true", "yes", "on"}


class DropboxSignClient:
    BASE = "https://api.hellosign.com/v3"

    def __init__(self, api_key: str):
        if not api_key:
            raise SignatureProviderError("Set DROPBOX_SIGN_API_KEY in Streamlit Secrets.")
        self.api_key = api_key

    def send_pdf(self, pdf_bytes: bytes, *, lease_id: str, version: int,
                 commitment: str, landlord_name: str, landlord_email: str,
                 tenant_name: str, tenant_email: str) -> dict:
        _validate_pdf_and_signers(pdf_bytes, landlord_email, tenant_email)
        data = {
            "title": f"LEASE SMART lease {lease_id} v{version}",
            "subject": "Please sign your LEASE SMART residential lease",
            "message": "The landlord signs first, followed by the tenant. Please review the complete bilingual lease.",
            "signers[0][email_address]": landlord_email.strip(),
            "signers[0][name]": landlord_name.strip() or "Landlord",
            "signers[0][order]": "0",
            "signers[1][email_address]": tenant_email.strip(),
            "signers[1][name]": tenant_name.strip() or "Tenant",
            "signers[1][order]": "1",
            "metadata[lease_id]": str(lease_id),
            "metadata[lease_version]": str(int(version)),
            "metadata[document_commitment]": str(commitment).removeprefix("0x").lower(),
            "metadata[application]": "LEASE SMART",
            "test_mode": "1" if _truthy_env_test_mode() else "0",
        }
        try:
            response = requests.post(
                f"{self.BASE}/signature_request/send",
                auth=(self.api_key, ""),
                data=data,
                files={"files[0]": (f"LEASE-SMART-{lease_id}-v{version}.pdf", pdf_bytes, "application/pdf")},
                timeout=90,
            )
            response.raise_for_status()
            request_data = (response.json() or {}).get("signature_request") or {}
        except requests.RequestException as exc:
            detail = ""
            if getattr(exc, "response", None) is not None:
                try:
                    detail = str(exc.response.json().get("error", {}).get("error_msg", ""))
                except Exception:
                    detail = ""
            raise SignatureProviderError("Dropbox Sign could not create the signature request. " + detail) from exc
        request_id = str(request_data.get("signature_request_id") or "")
        if not request_id:
            raise SignatureProviderError("Dropbox Sign did not return a signature_request_id.")
        return request_data


class DocuSealClient:
    BASE = "https://api.docuseal.com"

    def __init__(self, api_key: str):
        if not api_key:
            raise SignatureProviderError("Set DOCUSEAL_API_KEY in Streamlit Secrets.")
        self.api_key = api_key

    def send_pdf(self, pdf_bytes: bytes, *, lease_id: str, version: int,
                 commitment: str, landlord_name: str, landlord_email: str,
                 tenant_name: str, tenant_email: str) -> dict:
        _validate_pdf_and_signers(pdf_bytes, landlord_email, tenant_email)
        # Text tags in the frozen PDF define the two signer fields. The PDF is
        # submitted directly, so no separate editable template can alter its contents.
        body = {
            "name": f"LEASE SMART lease {lease_id} v{version}",
            "send_email": True,
            "order": "preserved",
            "documents": [{
                "name": f"LEASE-SMART-{lease_id}-v{version}.pdf",
                "file": base64.b64encode(pdf_bytes).decode("ascii"),
            }],
            "submitters": [
                {"name": landlord_name.strip() or "Landlord", "email": landlord_email.strip(),
                 "role": "Landlord", "order": 0, "external_id": f"{lease_id}:{version}:landlord",
                 "metadata": {"lease_id": str(lease_id), "lease_version": str(int(version)),
                              "document_commitment": str(commitment).removeprefix("0x").lower()}},
                {"name": tenant_name.strip() or "Tenant", "email": tenant_email.strip(),
                 "role": "Tenant", "order": 1, "external_id": f"{lease_id}:{version}:tenant",
                 "metadata": {"lease_id": str(lease_id), "lease_version": str(int(version)),
                              "document_commitment": str(commitment).removeprefix("0x").lower()}},
            ],
            "metadata": {
                "lease_id": str(lease_id),
                "lease_version": str(int(version)),
                "document_commitment": str(commitment).removeprefix("0x").lower(),
                "application": "LEASE SMART",
            },
        }
        try:
            response = requests.post(
                f"{self.BASE}/submissions/pdf",
                headers={"X-Auth-Token": self.api_key},
                json=body,
                timeout=90,
            )
            response.raise_for_status()
            result = response.json()
        except requests.RequestException as exc:
            detail = ""
            if getattr(exc, "response", None) is not None:
                try:
                    detail = str(exc.response.json())
                except Exception:
                    detail = ""
            raise SignatureProviderError("DocuSeal could not create the signing submission. " + detail[:500]) from exc
        if not result.get("id"):
            raise SignatureProviderError("DocuSeal did not return a submission ID.")
        return result


def _validate_pdf_and_signers(pdf_bytes: bytes, landlord_email: str, tenant_email: str) -> None:
    if not pdf_bytes or not pdf_bytes.startswith(b"%PDF"):
        raise ValueError("The frozen lease PDF is missing or invalid.")
    if not landlord_email or "@" not in landlord_email or not tenant_email or "@" not in tenant_email:
        raise ValueError("Enter valid email addresses for both signers.")
    if landlord_email.strip().lower() == tenant_email.strip().lower():
        raise ValueError("Landlord and tenant must use different email addresses.")


def verify_dropbox_sign_event(event: dict, api_key: str) -> bool:
    event_data = event.get("event") or {}
    event_type = str(event_data.get("event_type") or "")
    event_time = str(event_data.get("event_time") or "")
    supplied = str(event_data.get("event_hash") or "")
    if not (api_key and event_type and event_time and supplied):
        return False
    expected = hmac.new(api_key.encode(), f"{event_time}{event_type}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, supplied)


def verify_docuseal_signature(raw_body: bytes, header: str, secret: str, now: int | None = None) -> bool:
    import time
    if not raw_body or not header or not secret:
        return False
    try:
        timestamp, supplied = header.split(".", 1)
        if abs((now or int(time.time())) - int(timestamp)) > 300:
            return False
    except (ValueError, TypeError):
        return False
    expected = hmac.new(secret.encode(), timestamp.encode() + b"." + raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, supplied)
