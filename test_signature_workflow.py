import hashlib
import hmac
import json
import unittest

from signature_workflow import (
    activate_version_after_signatures,
    parse_completed_signature_event,
    record_verified_provider_event,
    verify_hmac_webhook,
)


class MemoryStore:
    def __init__(self):
        self.records = {
            "lease_versions": [{
                "id": "lease-1:v1",
                "lease_id": "lease-1",
                "version": 1,
                "commitment": "a" * 64,
            }],
            "signature_requests": [],
            "signature_events": [],
            "blockchain_anchors": [],
        }

    def list_records(self, record_type):
        return list(self.records.get(record_type, []))

    def save_record(self, record_type, record):
        rows = self.records.setdefault(record_type, [])
        existing_index = next((i for i, row in enumerate(rows) if row.get("id") == record["id"]), None)
        if existing_index is None:
            rows.append(dict(record))
        else:
            rows[existing_index] = dict(record)


class FakeChain:
    def __init__(self):
        self.version = {
            "exists": True,
            "document_commitment": "0x" + "a" * 64,
            "landlord_signature_commitment": "0x" + "0" * 64,
            "tenant_signature_commitment": "0x" + "0" * 64,
        }

    def get_version(self, lease_id, version):
        return dict(self.version)

    def confirm_signature(self, lease_id, version, party_role, evidence_commitment):
        self.version[f"{party_role}_signature_commitment"] = "0x" + evidence_commitment
        return {"transaction_hash": party_role + "-tx"}

    def get_lease(self, lease_id):
        active = (
            int(self.version["landlord_signature_commitment"], 16) != 0
            and int(self.version["tenant_signature_commitment"], 16) != 0
        )
        return {"exists": True, "status": "Active" if active else "Pending signatures"}


class SignatureWorkflowTests(unittest.TestCase):
    def make_event(self, role, evidence):
        return {
            "provider": "Test e-sign provider",
            "provider_event_id": "event-" + role,
            "lease_id": "lease-1",
            "version": 1,
            "party_role": role,
            "document_commitment": "a" * 64,
            "signature_evidence_commitment": evidence * 64,
            "signed_at": "2026-12-24T10:00:00+07:00",
        }

    def test_hmac_webhook_verification(self):
        body = b'{"event_type":"signature.completed"}'
        secret = "test-webhook-secret"
        signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        self.assertTrue(verify_hmac_webhook(body, "sha256=" + signature, secret))
        self.assertFalse(verify_hmac_webhook(body, "sha256=" + signature, "wrong-secret"))

    def test_completed_event_parser(self):
        event = self.make_event("landlord", "b")
        raw = json.dumps({"event_type": "signature.completed", **event}).encode()
        parsed = parse_completed_signature_event(raw)
        self.assertEqual(parsed["party_role"], "landlord")
        self.assertEqual(parsed["version"], 1)

    def test_only_matching_two_party_events_activate(self):
        store = MemoryStore()
        record_verified_provider_event(store, self.make_event("landlord", "b"))
        record_verified_provider_event(store, self.make_event("tenant", "c"))
        result = activate_version_after_signatures(store, FakeChain(), "lease-1", 1)
        self.assertEqual(result["status"], "Active")
        self.assertEqual(len(store.list_records("blockchain_anchors")), 1)


if __name__ == "__main__":
    unittest.main()
