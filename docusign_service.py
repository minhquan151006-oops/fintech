"""DocuSign eSignature REST API client for LEASE SMART.

Uses JWT Grant for a single server-side DocuSign sender account. The private key
must be stored as a server secret and never committed to the repository.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any
from urllib.parse import urlencode

import jwt
import requests


class DocuSignError(RuntimeError):
    """A safe-to-display DocuSign integration error."""


class DocuSignConfigurationError(DocuSignError):
    """Missing or invalid DocuSign configuration."""


class DocuSignClient:
    def __init__(self, settings: dict[str, str]) -> None:
        self.settings = settings
        self.integration_key = settings["DOCUSIGN_INTEGRATION_KEY"]
        self.user_id = settings["DOCUSIGN_USER_ID"]
        self.account_id = settings["DOCUSIGN_ACCOUNT_ID"]
        self.oauth_host = (
            settings.get("DOCUSIGN_OAUTH_HOST") or "account-d.docusign.com"
        ).replace("https://", "").rstrip("/")
        self.private_key = (
            settings["DOCUSIGN_RSA_PRIVATE_KEY"].replace("\\n", "\n").strip()
        )
        self.base_uri = (settings.get("DOCUSIGN_BASE_URI") or "").rstrip("/")
        self.session = requests.Session()
        self.access_token = ""
        self.token_expires_at = 0.0

    @classmethod
    def from_settings(cls, settings: dict[str, Any]) -> "DocuSignClient":
        normalized = {
            str(key): str(value).strip()
            for key, value in (settings or {}).items()
            if value not in (None, "")
        }
        required = (
            "DOCUSIGN_INTEGRATION_KEY",
            "DOCUSIGN_USER_ID",
            "DOCUSIGN_ACCOUNT_ID",
            "DOCUSIGN_RSA_PRIVATE_KEY",
            "DOCUSIGN_REDIRECT_URI",
        )
        missing = [key for key in required if not normalized.get(key)]
        if missing:
            raise DocuSignConfigurationError(
                "Missing DocuSign settings: " + ", ".join(missing)
            )
        if "-----BEGIN" not in normalized["DOCUSIGN_RSA_PRIVATE_KEY"]:
            raise DocuSignConfigurationError(
                "DOCUSIGN_RSA_PRIVATE_KEY must contain the PEM private key, including its BEGIN/END lines."
            )
        return cls(normalized)

    @staticmethod
    def consent_url(settings: dict[str, Any]) -> str:
        integration_key = str((settings or {}).get("DOCUSIGN_INTEGRATION_KEY") or "").strip()
        redirect_uri = str((settings or {}).get("DOCUSIGN_REDIRECT_URI") or "").strip()
        oauth_host = str((settings or {}).get("DOCUSIGN_OAUTH_HOST") or "account-d.docusign.com")
        oauth_host = oauth_host.replace("https://", "").rstrip("/")
        if not integration_key or not redirect_uri:
            raise DocuSignConfigurationError(
                "Set DOCUSIGN_INTEGRATION_KEY and DOCUSIGN_REDIRECT_URI before granting consent."
            )
        query = urlencode({
            "response_type": "code",
            "scope": "signature impersonation",
            "client_id": integration_key,
            "redirect_uri": redirect_uri,
        })
        return f"https://{oauth_host}/oauth/auth?{query}"

    def _authenticate(self, force: bool = False) -> None:
        if self.access_token and not force and time.time() < self.token_expires_at:
            return

        now = int(time.time())
        claims = {
            "iss": self.integration_key,
            "sub": self.user_id,
            "aud": self.oauth_host,
            "iat": now,
            "exp": now + 3600,
            "scope": "signature impersonation",
        }
        try:
            assertion = jwt.encode(claims, self.private_key, algorithm="RS256")
        except Exception as exc:
            raise DocuSignConfigurationError(
                "Could not read the DocuSign RSA private key. Check that the complete PEM key was saved in Streamlit Secrets."
            ) from exc

        try:
            token_response = self.session.post(
                f"https://{self.oauth_host}/oauth/token",
                data={
                    "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                    "assertion": assertion,
                },
                timeout=30,
            )
        except requests.RequestException as exc:
            raise DocuSignError("Could not connect to the DocuSign authentication service.") from exc

        if not token_response.ok:
            try:
                details = token_response.json()
                error = details.get("error_description") or details.get("error") or "Authentication failed"
            except ValueError:
                error = "Authentication failed"
            if "consent" in str(error).lower():
                raise DocuSignConfigurationError(
                    "DocuSign consent is required. Open the 'Grant DocuSign API consent' link in the app, sign in to the sender account, approve access, and retry."
                )
            raise DocuSignConfigurationError(f"DocuSign OAuth error: {error}")

        token_data = token_response.json()
        self.access_token = str(token_data.get("access_token") or "")
        if not self.access_token:
            raise DocuSignError("DocuSign did not return an access token.")
        self.token_expires_at = time.time() + max(
            60, int(token_data.get("expires_in", 3600)) - 120
        )

        try:
            info_response = self.session.get(
                f"https://{self.oauth_host}/oauth/userinfo",
                headers={"Authorization": f"Bearer {self.access_token}"},
                timeout=30,
            )
            info_response.raise_for_status()
            info = info_response.json()
        except (requests.RequestException, ValueError) as exc:
            raise DocuSignError("Could not retrieve the DocuSign account API URL.") from exc

        accounts = info.get("accounts") or []
        account = next(
            (item for item in accounts if str(item.get("account_id")) == self.account_id),
            None,
        )
        if not account:
            raise DocuSignConfigurationError(
                "DOCUSIGN_ACCOUNT_ID was not found among the accounts available to the configured DocuSign sender."
            )
        if not self.base_uri:
            self.base_uri = str(account.get("base_uri") or "").rstrip("/")
        if not self.base_uri.startswith("https://"):
            raise DocuSignConfigurationError(
                "DocuSign did not provide a valid HTTPS API base URL. Check DOCUSIGN_BASE_URI."
            )

    def _api(self, method: str, path: str, *, json_body=None, params=None):
        self._authenticate()
        url = f"{self.base_uri}/restapi/v2.1/accounts/{self.account_id}{path}"
        accept_header = "application/pdf" if "/documents/" in path else "application/json"
        response = self.session.request(
            method,
            url,
            headers={
                "Authorization": f"Bearer {self.access_token}",
                "Accept": accept_header,
            },
            json=json_body,
            params=params,
            timeout=60,
        )
        if response.status_code == 401:
            self._authenticate(force=True)
            response = self.session.request(
                method,
                url,
                headers={
                    "Authorization": f"Bearer {self.access_token}",
                    "Accept": accept_header,
                },
                json=json_body,
                params=params,
                timeout=60,
            )
        if not response.ok:
            try:
                details = response.json()
                message = details.get("message") or details.get("errorCode") or "Request failed"
            except ValueError:
                message = "Request failed"
            raise DocuSignError(
                f"DocuSign API returned HTTP {response.status_code}: {message}"
            )
        return response

    def create_draft_envelope(
        self,
        pdf_bytes: bytes,
        *,
        lease_id: str,
        version: int,
        document_commitment: str,
        landlord_name: str,
        landlord_email: str,
        tenant_name: str,
        tenant_email: str,
    ) -> str:
        if not pdf_bytes or not pdf_bytes.startswith(b"%PDF"):
            raise ValueError("The frozen lease PDF is missing or is not a valid PDF.")
        if not landlord_email or "@" not in landlord_email or not tenant_email or "@" not in tenant_email:
            raise ValueError("Enter valid email addresses for both signers.")
        if landlord_email.strip().lower() == tenant_email.strip().lower():
            raise ValueError("Landlord and tenant must use different email addresses.")

        def signer(name: str, email: str, recipient_id: str, anchor: str, order: str):
            return {
                "email": email.strip(),
                "name": name.strip(),
                "recipientId": recipient_id,
                "routingOrder": order,
                "tabs": {
                    "signHereTabs": [{
                        "anchorString": anchor,
                        "anchorUnits": "pixels",
                        "anchorXOffset": "0",
                        "anchorYOffset": "0",
                        "documentId": "1",
                    }]
                },
            }

        body = {
            "emailSubject": "Please review and sign your LEASE SMART residential lease",
            "emailBlurb": (
                "Please review the attached bilingual residential lease agreement. "
                "The landlord signs first, followed by the tenant."
            ),
            "documents": [{
                "documentBase64": base64.b64encode(pdf_bytes).decode("ascii"),
                "name": f"LEASE-SMART-{lease_id}-v{int(version)}.pdf",
                "fileExtension": "pdf",
                "documentId": "1",
            }],
            "recipients": {
                "signers": [
                    signer(
                        landlord_name, landlord_email, "1",
                        "LEASE_LANDLORD_SIGN_HERE", "1",
                    ),
                    signer(
                        tenant_name, tenant_email, "2",
                        "LEASE_TENANT_SIGN_HERE", "2",
                    ),
                ]
            },
            "customFields": {
                "textCustomFields": [
                    {"name": "lease_id", "value": str(lease_id), "show": "false"},
                    {"name": "lease_version", "value": str(int(version)), "show": "false"},
                    {"name": "document_commitment", "value": str(document_commitment).removeprefix("0x").lower(), "show": "false"},
                    {"name": "application", "value": "LEASE SMART", "show": "false"},
                ]
            },
            "status": "created",
        }
        response = self._api("POST", "/envelopes", json_body=body)
        envelope_id = str(response.json().get("envelopeId") or "")
        if not envelope_id:
            raise DocuSignError("DocuSign created the draft but did not return an envelope ID.")
        return envelope_id

    def send_envelope(self, envelope_id: str) -> dict:
        response = self._api(
            "PUT",
            f"/envelopes/{envelope_id}",
            json_body={"status": "sent"},
        )
        return response.json()

    def get_envelope(self, envelope_id: str) -> dict:
        return self._api("GET", f"/envelopes/{envelope_id}").json()

    def get_recipients(self, envelope_id: str) -> dict:
        return self._api("GET", f"/envelopes/{envelope_id}/recipients").json()

    def get_custom_fields(self, envelope_id: str) -> dict:
        return self._api("GET", f"/envelopes/{envelope_id}/custom_fields").json()

    def download_document(
        self,
        envelope_id: str,
        document_id: str,
        *,
        certificate: bool | None = None,
    ) -> bytes:
        params = None
        if document_id == "combined" and certificate is not None:
            params = {"certificate": "true" if certificate else "false"}
        response = self._api(
            "GET",
            f"/envelopes/{envelope_id}/documents/{document_id}",
            params=params,
        )
        return response.content


def verify_docusign_hmac(
    raw_body: bytes,
    headers: Any,
    secret: str,
) -> bool:
    """Validate any X-DocuSign-Signature-N header (HMAC-SHA256, Base64)."""
    if not raw_body or not secret:
        return False
    expected = base64.b64encode(
        hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).digest()
    ).decode("ascii")
    try:
        items = headers.items()
    except AttributeError:
        items = dict(headers or {}).items()
    for key, value in items:
        if str(key).lower().startswith("x-docusign-signature-"):
            if hmac.compare_digest(expected, str(value).strip()):
                return True
    return False
